#!/usr/bin/env bash
# Tests for wharf's bin/ci-provider — scratch git repos and a fake `gh` on PATH; no network, no GitHub.
#   bash modules/wharf/tests/test_ci_provider.sh
#   bash modules/wharf/tests/test_ci_provider.sh --limits   numeric repository limits alone
#   bash modules/wharf/tests/test_ci_provider.sh --slots    --runner slots read-only query alone
#   bash modules/wharf/tests/test_ci_provider.sh --check-linux   trigger, gather and supersede fixtures alone
#   bash modules/wharf/tests/test_ci_provider.sh --ci-line   coverage and ownership regressions alone
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
M="$(cd "$(dirname "$0")/.." && pwd)"
B="$M/bin"
if [ "${1:-}" = --ci-line ]; then exec python3 -B "$M/tests/test_ci_line.py"; fi
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
TPL="$M/templates/code"
fails=0
CP="$B/ci-provider"
# The caller's config dir, before the suite pins its own: only the word-list case reads it, through
# helloworld's lookup (empty or unset: helloworld's default)
CALLER_CONFIG="${REGATTA_CONFIG:-}"
# git reads a global config of the suite's own, and no system one: the caller's ~/.gitconfig (a
# hook path, an init template, a default branch) never reaches a scratch repo (review 2026-10-21, 15)
export GIT_CONFIG_GLOBAL="$T/gitconfig" GIT_CONFIG_NOSYSTEM=1
# the fake gh logs a token call by GH_TOKEN, and ci-provider reads WHARF_READ_TOKEN: neither from the caller
unset GH_TOKEN GITHUB_TOKEN WHARF_READ_TOKEN
# share.sh's pool cases assert its default of 2: never the caller's (check.yml's `whole --scoped` step passes it)
unset CI_SHARE_JOBS
# mac_lacks and Mac install read only the case's stand-in Homebrew prefix, never this machine's /opt/homebrew or /usr/local
export CI_RUNNER_BREW=
: > "$GIT_CONFIG_GLOBAL"
# A scratch config dir of its own, whatever the caller's REGATTA_CONFIG: every key a case reads is
# pinned here, so the suite passes the same on a Mac whose login names real hosts and on a runner
# with none (wharf-runs' suites passed on one Mac only for reading its real config, 2026-10-20).
export REGATTA_CONFIG="$T/config"
mkdir -p "$(cfg_own wharf)"
# the runner Mac's keys, synthetic: the ssh alias, its labels (the first of its own names the
# runner), its user; a case that wants one absent moves it aside and back
printf 'laptop-ci\n' > "$(cfg_own wharf/ci-runner-ssh)"
printf 'self-hosted\nmacOS\nlaptop\n' > "$(cfg_own wharf/ci-runner-labels)"
printf 'ci\n' > "$(cfg_own wharf/ci-runner-user)"

# A fake gh: required checks in $T/gh/rsc.json, commit statuses in $T/gh/status.json; a PATCH
# body is kept in $T/gh/patch.json and becomes the new required checks. Every call is logged in
# $T/gh/calls; the repo's privacy is $T/gh/private (`fail`: unreadable), whether it runs fork PRs'
# workflows $T/gh/forkpr (true, false or `fail`; false by default), its collaborators
# $T/gh/collabs.json, its runners $T/gh/runners.json ($T/gh/runners.fail: unread), its queued check
# runs $T/gh/queued.json, and both runner tokens are $TOKEN. Its
# repository variables are $T/gh/vars/<NAME>.json: a POST or PATCH body becomes one, a GET of
# none is GitHub's 404; with $T/gh/vars/fail a GET fails with no output at all (gh's own failure), with
# $T/gh/vars/<NAME>.unread a GET of that one does, and with $T/gh/vars/<NAME>.refuse GitHub refuses its write;
# with $T/gh/vars/<NAME>.blind a PATCH is taken and every GET of it after fails (a write whose read-back does not).
mkdir -p "$T/bin" "$T/gh"
cat > "$T/bin/gh" <<'EOF'
#!/usr/bin/env bash
D="$FAKE_GH"
args="$*"
echo "$args" >> "$D/calls"
[ -n "${GH_TOKEN:-}" ] && echo "$args" >> "$D/tokcalls"
[ -n "${WHARF_READ_TOKEN:-}" ] && echo "$args" >> "$D/leak"
case "$args" in
  *"/actions/runners/registration-token --jq .token"|*"/actions/runners/remove-token --jq .token") echo "$FAKE_TOKEN" ;;
  # runners_of pages at 100: page 1 is runners.json, page N runners.page<N>.json (absent: an empty page)
  *"/actions/runners?per_page=100&page="*) [ -e "$D/runners.fail" ] && { echo "HTTP 403" >&2; exit 1; }
    [ -e "$D/forkpr.admin" ] && [ "${GH_TOKEN:-}" != "$(cat "$D/forkpr.admin")" ] && { echo "HTTP 404" >&2; exit 1; }
    n=${args##*page=}; n=${n%% *}
    if [ "$n" = 1 ]; then cat "$D/runners.json" 2>/dev/null || echo '{"total_count":0,"runners":[]}'
    else cat "$D/runners.page$n.json" 2>/dev/null || echo '{"total_count":0,"runners":[]}'; fi ;;
  *"/actions/runners") [ -e "$D/runners.fail" ] && { echo "HTTP 403" >&2; exit 1; }
    # with an admin named (forkpr.admin), the runner list is an admin's read too, as on GitHub
    [ -e "$D/forkpr.admin" ] && [ "${GH_TOKEN:-}" != "$(cat "$D/forkpr.admin")" ] && { echo "HTTP 404" >&2; exit 1; }
    cat "$D/runners.json" 2>/dev/null || echo '{"total_count":0,"runners":[]}' ;;
  *"/actions/workflows/check.yml/runs?status=queued&per_page=20") cat "$D/queued.json" 2>/dev/null || echo '{"workflow_runs":[]}' ;;
  *" --jq .private") p=$(cat "$D/private" 2>/dev/null || echo true); [ "$p" = fail ] && { echo "HTTP 404" >&2; exit 1; }; echo "$p" ;;
  *"/actions/permissions/fork-pr-workflows-private-repos") f=$(cat "$D/forkpr" 2>/dev/null || echo false)
    # an admin's token reads it where the login cannot: $D/forkpr.admin names that token
    [ "$f" = fail ] && [ -n "${GH_TOKEN:-}" ] && [ "$GH_TOKEN" = "$(cat "$D/forkpr.admin" 2>/dev/null)" ] && f=false
    [ "$f" = fail ] && { echo "HTTP 404" >&2; exit 1; }
    echo "{\"run_workflows_from_fork_pull_requests\":$f,\"send_write_tokens_to_workflows\":false,\"send_secrets_and_variables\":false,\"require_approval_for_fork_pr_workflows\":false}" ;;
  *"/collaborators?per_page=100") cat "$D/collabs.json" 2>/dev/null || echo '[{"login":"alice","permissions":{"admin":true,"push":true,"pull":true}},{"login":"bob","permissions":{"admin":false,"maintain":false,"push":true,"pull":true}},{"login":"carol","permissions":{"admin":false,"push":false,"pull":true}}]' ;;
  # GitHub answers a PATCH, contexts or checks alike, with both lists (a context's app_id: null here)
  *"-X PATCH"*required_status_checks*) cat > "$D/patch.json"
    python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); ch=d.get("checks")
ctx=[c["context"] for c in ch] if ch is not None else d.get("contexts", [])
ch=[{"context": c["context"], "app_id": c.get("app_id")} for c in ch] if ch is not None else [{"context": c, "app_id": None} for c in ctx]
json.dump({"strict": d.get("strict"), "contexts": ctx, "checks": ch}, open(sys.argv[2], "w"))' "$D/patch.json" "$D/rsc.json"
    cat "$D/rsc.json" ;;
  *required_status_checks*) cat "$D/rsc.json" ;;
  *"/branches/main") [ -e "$D/branch.json" ] || { echo "fake gh: no branch.json" >&2; exit 1; }; cat "$D/branch.json" ;;
  *"/status") cat "$D/status.json" 2>/dev/null || echo '{"statuses":[]}' ;;
  *"/check-runs") cat "$D/checkruns.json" 2>/dev/null || echo '{"check_runs":[]}' ;;
  *"-X POST "*"/actions/variables --input -") mkdir -p "$D/vars"; cat > "$D/vars/post.json"
    n=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["name"])' "$D/vars/post.json")
    [ -e "$D/vars/$n.refuse" ] && { rm -f "$D/vars/post.json"; echo "HTTP 403" >&2; exit 1; }
    [ -e "$D/vars/$n.json" ] && { echo "HTTP 409" >&2; exit 1; }; mv "$D/vars/post.json" "$D/vars/$n.json"
    [ -e "$D/vars/$n.blind" ] && : > "$D/vars/$n.unread"; true ;;
  *"-X PATCH "*"/actions/variables/"*" --input -") n=${args##*/actions/variables/}; n=${n%% *}
    [ -e "$D/vars/$n.refuse" ] && { echo "HTTP 403" >&2; exit 1; }
    [ -e "$D/vars/$n.json" ] || { echo "gh: Not Found (HTTP 404)" >&2; exit 1; }
    [ -e "$D/vars/$n.502-lost" ] && { cat > /dev/null; echo "HTTP 502" >&2; exit 1; }; cat > "$D/vars/$n.json"
    [ -e "$D/vars/$n.delay" ] && : > "$D/vars/$n.slow"
    [ -e "$D/vars/$n.502" ] && { echo "HTTP 502" >&2; exit 1; }
    if [ -e "$D/vars/$n.stall-write" ]; then
      sleep 35 & echo "$!" > "$D/vars/$n.stall.pid"; wait "$!"
    fi
    [ -e "$D/vars/$n.blind" ] && : > "$D/vars/$n.unread"; true ;;
  *"-X DELETE "*"/actions/variables/"*) n=${args##*/}
    [ -e "$D/vars/$n.refuse" ] && { echo "HTTP 403" >&2; exit 1; }
    [ -e "$D/vars/$n.keep" ] || rm -f "$D/vars/$n.json"
    [ -e "$D/vars/$n.delete-blind" ] && : > "$D/vars/$n.unread"; true ;;
  *"/actions/variables/"*) n=${args##*/}
    if [ -f "$D/vars/$n.race" ]; then
      # Return the old snapshot, while another session changes the variable and records its reason.
      python3 - "$D/vars/$n.race" "$D/vars/$n.json" <<'PY'
import json, pathlib, sys
trigger, var = map(pathlib.Path, sys.argv[1:])
old = json.loads(var.read_text()) if var.exists() else None
race = json.loads(trigger.read_text()); trigger.unlink()
var.write_text(json.dumps({"name": var.stem, "value": race["value"]}))
with open(race["history"], "a") as fh:
    fh.write(json.dumps(race["row"]) + "\n")
if old is None:
    print("gh: Not Found (HTTP 404)", file=sys.stderr); sys.exit(1)
print(json.dumps(old))
PY
      exit $?
    fi
    [ -e "$D/vars/$n.crash" ] && kill -9 "$PPID"
    if [ -e "$D/vars/$n.slow" ]; then
      sleep 35 & sleeper=$!; echo "$sleeper" > "$D/vars/$n.slow.pid"; wait "$sleeper"
    fi
    { [ -e "$D/vars/fail" ] || [ -e "$D/vars/$n.unread" ]; } && exit 1
    [ -e "$D/vars/$n.json" ] && cat "$D/vars/$n.json" || { echo '{"message":"Not Found"}'; echo "gh: Not Found (HTTP 404)" >&2; exit 1; } ;;
  # a runner's custom labels set (PUT) or cleared (DELETE) in the page file that lists it, answered as GitHub does
  *"-X PUT "*"/actions/runners/"*"/labels --input -"|*"-X DELETE "*"/actions/runners/"*"/labels")
    [ -e "$D/labels.fail" ] && { echo "HTTP 422" >&2; exit 1; }
    id=${args##*/actions/runners/}; id=${id%%/*}; body='{"labels":[]}'; case "$args" in *PUT*) body=$(cat) ;; esac
    python3 "$D/setlabels.py" "$D" "$id" "$body" ;;
  *) echo "fake gh: unhandled $args" >&2; exit 1 ;;
esac
EOF
cat > "$T/gh/setlabels.py" <<'EOF'
import glob, json, os, sys
D, rid, body = sys.argv[1], int(sys.argv[2]), json.loads(sys.argv[3])
for path in [os.path.join(D, "runners.json")] + sorted(glob.glob(os.path.join(D, "runners.page*.json"))):
    d = json.load(open(path))
    r = next((r for r in d["runners"] if r["id"] == rid), None)
    if r:
        break
else:
    sys.exit("fake gh: no runner %d" % rid)
r["labels"] = [l for l in r["labels"] if l.get("type") != "custom"] + [{"name": n, "type": "custom"} for n in body["labels"]]
json.dump(d, open(path, "w"))
print(json.dumps({"total_count": len(r["labels"]), "labels": r["labels"]}))
EOF
chmod +x "$T/bin/gh"
# A fake ssh: records its argv and stdin in $T/ssh, then runs the remote command here, as the runner Mac
# would, with HOME=$T/ssh/home and $T/ssh/rbin (fake launchctl, curl, stat) first on PATH.
mkdir -p "$T/ssh/home" "$T/ssh/rbin"
export TEST_RUNNER_ADD_LIB="$M/lib/runner_add.py"
# Model the complete host with fixture accounts only; never enumerate this machine's logins.
cat > "$T/ssh/inventory.py" <<'PY'
import json, os, pathlib, runpy, sys
module = runpy.run_path(os.environ["TEST_RUNNER_ADD_LIB"])
scope = {"__name__": "host_fixture"}
exec(module["HOST_INVENTORY_PY"], scope)
base = pathlib.Path(sys.argv[1]) / "home"
accounts = [(1005, str(base))]
guest = os.environ.get("AD_GHOME")
if guest:
    accounts.append((1006, guest))
try:
    data = scope["collect"](accounts, 1005, str(base), str(base / ".config/containers/systemd"))
except (ValueError, OSError) as exc:
    print("fixture inventory unreadable: %s" % exc, file=sys.stderr)
    sys.exit(2)
print("host_inventory " + json.dumps(data))
PY
# The runner script read a size with BSD `stat -f %z` until it learnt Linux (linux-runner): GNU stat's -f is
# the file system's status, so on CI's ubuntu every size read 0. It reads `wc -c` now; this stat stays, so a
# script that went back to the BSD form would still read right here, and fails on any other form.
cat > "$T/ssh/rbin/stat" <<'EOF'
#!/usr/bin/env bash
[ "$1" = -f ] && [ "$2" = %z ] && [ -f "$3" ] && { wc -c < "$3" | tr -d ' '; exit 0; }
echo "fake stat: only -f %z FILE (got: $*)" >&2; exit 1
EOF
cat > "$T/bin/ssh" <<'EOF'
#!/usr/bin/env bash
D="$FAKE_SSH"
printf '%s\n' "$@" >> "$D/argv"
case "${@: -1}" in
  *ci-provider-host-inventory|*ci-provider-lima-inventory) exec python3 "$D/inventory.py" "$D" ;;
esac
tee -a "$D/stdin" | env -u XDG_CONFIG_HOME HOME="$D/home" PATH="$D/rbin:$PATH" bash -c "${@: -1}"
EOF
# scp to the fake host: its last two words a local file and <host>:<path under the fake home>; scp.fail cuts it
cat > "$T/bin/scp" <<'EOF'
#!/usr/bin/env bash
D="$FAKE_SSH"
src="${@: -2:1}"; to="${@: -1}"
echo "scp ${src##*/} $to" >> "$D/scp"
[ -e "$D/scp.fail" ] && { echo "fake scp: connection closed" >&2; exit 1; }
cp "$src" "$D/home/${to#*:}"
EOF
cat > "$T/ssh/rbin/launchctl" <<'EOF'
#!/usr/bin/env bash
case "$1" in list) cat "$FAKE_SSH/loaded" 2>/dev/null; echo "-	0	com.apple.other" ;; *) echo "launchctl $*" >> "$FAKE_SSH/launchctl" ;; esac
EOF
# the runner host's architecture is $FAKE_ARCH's (arm64 unless a case sets it) and its system $FAKE_SYSTEM's
# (Darwin unless a case sets Linux), on any machine the suite runs on
cat > "$T/ssh/rbin/uname" <<'EOF'
#!/usr/bin/env bash
[ "$1" = -m ] && { echo "${FAKE_ARCH:-arm64}"; exit 0; }
[ "$1" = -s ] && { echo "${FAKE_SYSTEM:-Darwin}"; exit 0; }
exec /usr/bin/uname "$@"
EOF
# the runner Mac's python3: the real one, except that `python3 -c 'import yaml'` is answered by the stand-in alone, so
# the probe's mac_lacks reads the case and never the machine the suite runs on: it fails while $FAKE_NO_YAML is set
# (a login with no PyYAML, a runner Mac's `pip3 install --user` not yet run), passes otherwise
cat > "$T/ssh/rbin/python3" <<EOF2
#!/usr/bin/env bash
if [ "\$1" = -c ] && [ "\$2" = 'import yaml' ]; then [ -z "\${FAKE_NO_YAML:-}" ]; exit; fi
exec $(command -v python3) "\$@"
EOF2
# and its gh, which answers `--version` alone: it fails while $FAKE_NO_GH is set
printf '#!/bin/sh\n[ "$*" = --version ] && [ -z "${FAKE_NO_GH:-}" ]\n' > "$T/ssh/rbin/gh"
# and its installed locales $FAKE_LOCALES's (unset: C, en_US.UTF-8, C.UTF-8 and the suite's own LANG),
# written in pieces with a pause and a long tail, as the real one is: a `locale -a | grep -q` reader
# then meets SIGPIPE under pipefail, as on a Mac (497 of 500 there, 2026-10-27), not a single write
cat > "$T/ssh/rbin/locale" <<'EOF'
#!/usr/bin/env bash
if [ "$1" = -a ]; then
  for l in ${FAKE_LOCALES:-C en_US.UTF-8 C.UTF-8 ${LANG:-}}; do printf '%s\n' "$l"; done
  sleep 0.2
  for i in $(seq 1 400); do printf 'zz_%s.UTF-8\n' "$i"; done
  exit 0
fi
exec /usr/bin/locale "$@"
EOF
cat > "$T/ssh/rbin/curl" <<'EOF'
#!/usr/bin/env bash
echo "curl $*" >> "$FAKE_SSH/curl"; exit 22
EOF
chmod +x "$T/bin/ssh" "$T/bin/scp" "$T/ssh/rbin/"*
TOKEN="AAAFAKERUNNERTOKEN0123456789"
# git as it is, bar what reaches origin, which is no network here: $T/gh/fetch.fail, origin unreachable;
# $T/gh/default, its default branch (main; `none`: an origin with no branch yet), the one a fetch finds
REAL_GIT=$(command -v git)
cat > "$T/bin/git" <<'EOF'
#!/usr/bin/env bash
b=$(cat "$FAKE_GH/default" 2>/dev/null || echo main)
case " $* " in
  *" ls-remote --symref origin HEAD "*) [ -e "$FAKE_GH/fetch.fail" ] && { echo "fatal: unable to access origin" >&2; exit 128; }
    [ "$b" = none ] || printf 'ref: refs/heads/%s\tHEAD\n' "$b"; exit 0 ;;
  *" fetch -q origin +refs/heads/$b:"*) [ -e "$FAKE_GH/fetch.fail" ] && exit 128; exit 0 ;;
  # ship_seed's fetch (ci-cache): the fixture's origin/main stands as it is where a case sets seed.ok
  *" fetch -q origin main "*) [ -e "$FAKE_GH/seed.ok" ] && exit 0; echo "fatal: couldn't find remote ref" >&2; exit 128 ;;
  *" fetch -q origin "*) echo "fatal: couldn't find remote ref" >&2; exit 128 ;;
  *" show origin/main:.github/workflows/check.yml "*) [ -e "$FAKE_GH/workflow.fail" ] && { echo "fatal: workflow read failed" >&2; exit 128; } ;;
esac
exec "$REAL_GIT" "$@"
EOF
chmod +x "$T/bin/git"
# The runner probe runs on this host under the fake ssh: give it an empty root and no hypervisor, or a
# runner that is itself a Lima guest reads as a Mac's guest and every R6 verdict refuses (the landing's CI).
mkdir -p "$T/probe-root"
printf '#!/bin/sh\necho none\n' > "$T/bin/systemd-detect-virt"; chmod +x "$T/bin/systemd-detect-virt"
export CI_PROBE_ROOT="$T/probe-root"
export PATH="$T/bin:$PATH" FAKE_GH="$T/gh" FAKE_SSH="$T/ssh" FAKE_TOKEN="$TOKEN" REAL_GIT
echo '{"strict": false, "contexts": ["check"]}' > "$T/gh/rsc.json"

newrepo() { # newrepo <dir>: a repo on a claude/* branch with Actions' check.yml and protection
  local r="$1"
  mkdir -p "$r/.github/workflows"
  git -C "$r" init -q -b main
  git -C "$r" remote add origin https://github.com/acme/demo.git
  sed 's/{{COMMAND}}/sh check.sh/' "$TPL/.github/workflows/check.yml" > "$r/.github/workflows/check.yml"
  cp "$TPL/.github/main-protection.json" "$r/.github/main-protection.json"
  git -C "$r" add -A && git -C "$r" -c user.name=t -c user.email=t@t commit -qm init
  git -C "$r" update-ref refs/remotes/origin/main HEAD
  git -C "$r" checkout -q -b claude/test/2026-10-18-ci
}
ctx() { python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['required_status_checks']['contexts'])" "$1"; }
# yamlread FILE EXPR: EXPR, python over the parsed file as d, printed as one string (a block scalar's
# last newline not doubled). PyYAML, which every host that runs this suite has: ruby is not on all of them
yamlread() { python3 -c 'import sys, yaml
d = yaml.safe_load(open(sys.argv[1]))
s = str(eval(sys.argv[2]))
print(s, end="" if s.endswith("\n") else "\n")' "$1" "$2"; }
yamlok() { yamlread "$1" '",".join(sorted(d["jobs"])) + "|" + ",".join(sorted(d["workflows"]))'; }

numeric_limit_cases() (
echo "CI's numeric repository limits (framework overhead S9)"
fails=0
setvar() { printf '{"name":"%s","value":"%s"}\n' "$1" "$2" > "$T/gh/vars/$1.json"; }
# These cases simulate the owner's session, in a scratch home and config; no real fleet or GitHub calls.
for v in $(env | sed -n 's/^\(CLAUDE[A-Za-z0-9_]*\)=.*/\1/p; s/^\(DISPATCH_[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
unset REGATTA_UNATTENDED AUTOFINISH_CALLER_UNATTENDED CODEX_SESSION_ID
export HOME="$T/limit-state" REGATTA_CONFIG="$T/limit-config" LIMIT_HOST=host-a CODEX_SESSION_ID=ci-limit-a
mkdir -p "$HOME" "$(cfg_own)"
HIST="$T/limit-state/.local/state/regatta/limits.jsonl"
check "$(python3 -c 'import pathlib,runpy,sys; m=runpy.run_path(sys.argv[1]); t=pathlib.Path(sys.argv[2]).read_text(); print(m["ci_limit_consumer"](t,"check-timeout"),m["ci_limit_consumer"](t,"ci-share-jobs"))' "$CP" "$M/../../.github/workflows/check.yml")" \
  'True True' "the real workflow consumes both limits in actual YAML fields"
R="$T/ci-limits"; newrepo "$R"
cat > "$R/.github/workflows/check.yml" <<'EOF'
jobs:
  check:
    timeout-minutes: ${{ fromJSON(vars.CI_CHECK_TIMEOUT || '120') }}
    steps:
      - run: bash .github/ci/share.sh whole
        env:
          CI_SHARE_JOBS: ${{ vars.CI_SHARE_JOBS }}
EOF
L="$M/../regatta/bin/regatta"
rm -rf "$T/gh/vars"; mkdir -p "$T/gh/vars"
lim() { "$L" limit "$@" --repo "$R"; }
field() { python3 -c 'import json,sys; print(json.load(sys.stdin)[sys.argv[1]])' "$1"; }
# In a pid-namespace sandbox whose PID 1 does not reap orphans, a SIGKILLed child stays in Z (`kill -0` still 0).
pid_alive() { [ -n "${1:-}" ] && case "$(ps -o state= -p "$1" 2>/dev/null | tr -d ' ')" in ''|Z*) false ;; *) true ;; esac; }
check "$(lim get check-timeout 2>/dev/null | awk '{print $3}')" 120 "unset timeout reads the workflow default"
check "$(lim get ci-share-jobs 2>/dev/null | awk '{print $3}')" 2 "unset pool size reads the share default"
lim set check-timeout 180 --why 'longer check' > "$T/out" 2>&1; check "$?" 0 "create the timeout variable through regatta limit"
check "$(cat "$T/gh/vars/CI_CHECK_TIMEOUT.json" | field value)" 180 "POST wrote a plain numeric string"
lim set check-timeout 200 --why 'more time' > "$T/out" 2>&1; check "$?" 0 "update the timeout with PATCH and verify it"
check "$(lim get check-timeout 2>/dev/null | awk '{print $3}')" 200 "get reads the live variable"
grep -q 'rollback:' "$T/out"; check "$?" 0 "the writer reports its rollback and new value"
check "$(lim list 2>/dev/null | wc -l | tr -d ' ')" 2 "repository list reads both variables"
lim list --all > "$T/out" 2>&1; check "$?" 2 "repository list rejects fleet targeting too"
lim set ci-share-jobs 3 --why 'three commands' > "$T/out" 2>&1; check "$?" 0 "create the share pool variable"
check "$(cat "$T/gh/vars/CI_SHARE_JOBS.json" | field value)" 3 "share jobs uses its own variable"
for key in check-timeout ci-share-jobs; do
  for value in 0 -1 01 1.5 nope 10000; do
    lim set "$key" "$value" --why invalid > "$T/out" 2>&1; check "$?" 2 "$key refuses $value before a write"
  done
done
check "$(cat "$T/gh/vars/CI_SHARE_JOBS.json" | field value)" 3 "invalid trials left the variable unchanged"
for pair in check-timeout:360 ci-share-jobs:9999; do
  "$CP" --limit trial --key "${pair%:*}" --value "${pair#*:}" > "$T/out" 2>&1
  check "$?" 0 "the inclusive ceiling is accepted: $pair"
done
"$CP" --limit trial --key check-timeout --value 361 > "$T/out" 2>&1
check "$?" 2 "a timeout above the ceiling is refused"
"$CP" "$R" --limit set --key check-timeout --value 220 --dry-run > "$T/out" 2>&1
check "$?" 0 "a dry numeric update previews the write"
check "$(cat "$T/gh/vars/CI_CHECK_TIMEOUT.json" | field value)" 200 "dry-run leaves the variable untouched"
lim get check-timeout --all > "$T/out" 2>&1; check "$?" 2 "repository limits reject fleet targeting"
lim get run-cap > "$T/out" 2>&1; check "$?" 2 "host limits reject repository targeting"
lim set check-timeout 220 > "$T/out" 2>&1; check "$?" 2 "repository writes require a reason"
CODEX_SESSION_ID=ci-limit-b lim set check-timeout 150 --why undo > "$T/out" 2>&1
check "$?" 2 "another session cannot undo a recent increase"
grep -q 'more time' "$T/out"; check "$?" 0 "the refusal quotes the change's reason"
CODEX_SESSION_ID=ci-limit-b lim unset check-timeout --why undo > "$T/out" 2>&1
check "$?" 2 "unset meets the same recent-change guard"
CODEX_SESSION_ID=ci-limit-b lim unset check-timeout --why 'restore default' --over > "$T/out" 2>&1
check "$?" 0 "an explicit override deletes and verifies the variable"
check "$(lim get check-timeout 2>/dev/null | awk '{print $3}')" 120 "unset restores 120 minutes"
lim unset check-timeout --why 'already default' > "$T/out" 2>&1; check "$?" 0 "unsetting an absent variable is harmless"
grep -q '(unchanged)' "$T/out"; check "$?" 0 "a no-op unset says unchanged, not read back"
check "$(python3 -c 'import json,sys; r=[json.loads(l) for l in open(sys.argv[1])]; print(r[-1]["repository"],r[-1]["over"],r[-1]["old"],r[-1]["new"])' "$HIST")" \
  'acme/demo True 200 120' "history keeps repository, override, old and new values"
git -C "$R" remote set-url origin https://github.com/acme/other.git
CODEX_SESSION_ID=ci-limit-b lim set ci-share-jobs 1 --why 'another repo' > "$T/out" 2>&1
check "$?" 0 "a different repository has a separate history"
git -C "$R" remote set-url origin https://github.com/acme/demo.git
for marker in REGATTA_UNATTENDED CLAUDE_UNATTENDED AUTOFINISH_CALLER_UNATTENDED; do
  env "$marker=1" "$L" limit set check-timeout 180 --repo "$R" --why denied --over > "$T/out" 2>&1
  check "$?" 2 "$marker cannot write via regatta limit, even with --over"
  env "$marker=1" "$CP" "$R" --limit set --key check-timeout --value 180 > "$T/out" 2>&1
  check "$?" 2 "$marker cannot bypass the refusal through ci-provider"
done
REGATTA_UNATTENDED=1 lim get check-timeout > "$T/out" 2>&1; check "$?" 0 "unattended get remains read-only"
touch "$T/gh/vars/CI_CHECK_TIMEOUT.unread"
lim set check-timeout 180 --why unread > "$T/out" 2>&1; check "$?" 2 "an unread variable is never treated as absent"
rm -f "$T/gh/vars/CI_CHECK_TIMEOUT.unread"
touch "$T/gh/vars/CI_CHECK_TIMEOUT.refuse"
lim set check-timeout 180 --why refused --over > "$T/out" 2>&1; check "$?" 2 "GitHub refusing a POST fails the write"
rm -f "$T/gh/vars/CI_CHECK_TIMEOUT.refuse"
touch "$T/gh/vars/CI_CHECK_TIMEOUT.blind"
setvar CI_CHECK_TIMEOUT 120
lim set check-timeout 180 --why blind --over > "$T/out" 2>&1; check "$?" 3 "a write whose read-back fails never reports success"
rm -f "$T/gh/vars/CI_CHECK_TIMEOUT.blind" "$T/gh/vars/CI_CHECK_TIMEOUT.unread"
touch "$T/gh/vars/CI_CHECK_TIMEOUT.refuse"
lim unset check-timeout --why refused --over > "$T/out" 2>&1; check "$?" 2 "GitHub refusing DELETE fails the unset"
rm -f "$T/gh/vars/CI_CHECK_TIMEOUT.refuse"
touch "$T/gh/vars/CI_CHECK_TIMEOUT.keep"
lim unset check-timeout --why kept --over > "$T/out" 2>&1; check "$?" 3 "a deletion that did not take is caught by read-back"
rm -f "$T/gh/vars/CI_CHECK_TIMEOUT.keep"

# An acknowledged POST, PATCH or DELETE must leave a receipt even when its read-back fails.
for op in create update delete; do
  git -C "$R" remote set-url origin "https://github.com/acme/failed-$op.git"
  rm -f "$T/gh/vars/CI_SHARE_JOBS.json"
  if [ "$op" = delete ]; then
    setvar CI_SHARE_JOBS 3; touch "$T/gh/vars/CI_SHARE_JOBS.delete-blind"
    lim unset ci-share-jobs --why "failed-$op" > "$T/out" 2>&1; rc=$?
    old=3; new=2; undo_value=3
  else
    [ "$op" = update ] && setvar CI_SHARE_JOBS 2
    touch "$T/gh/vars/CI_SHARE_JOBS.blind"
    lim set ci-share-jobs 3 --why "failed-$op" > "$T/out" 2>&1; rc=$?
    old=2; new=3; undo_value=2
  fi
  check "$rc" 3 "an acknowledged $op with failed read-back exits 3, the write recorded"
  # the row is written at GitHub's acknowledgement, before the read-back (verified None); the failed read-back is
  # the command's exit and its words, with the rollback
  check "$(python3 -c 'import json,sys; r=[json.loads(l) for l in open(sys.argv[1])][-1]; print(r["old"],r["new"],r["why"],r["session"],r["verified"],bool(r["undo"]))' "$HIST")" \
    "$old $new failed-$op ci-limit-a None True" "the failed $op keeps values, reason, session and rollback"
  grep -q 'could not be verified.*rollback: gh api' "$T/out"; check "$?" 0 "the failed $op's read-back is said, with its rollback"
  rm -f "$T/gh/vars/CI_SHARE_JOBS.unread" "$T/gh/vars/CI_SHARE_JOBS.blind" "$T/gh/vars/CI_SHARE_JOBS.delete-blind"
  check "$(lim get ci-share-jobs 2>/dev/null | awk '{print $3}')" "$new" "GitHub kept the $op despite the failed read-back"
  CODEX_SESSION_ID=ci-limit-b lim set ci-share-jobs "$undo_value" --why undo > "$T/out" 2>&1
  check "$?" 2 "another session cannot undo the failed $op without --over"
done

# A value returned as 2 changes to 3 before the core's first guard. The guard sees the new history,
# but must refresh its stale value too before it may write a value that used to be a no-op.
for race in set unset absent over increase; do
  repo="acme/race-$race"; git -C "$R" remote set-url origin "https://github.com/$repo.git"
  setvar CI_SHARE_JOBS 2
  [ "$race" = absent ] && rm -f "$T/gh/vars/CI_SHARE_JOBS.json"
  python3 - "$T/gh/vars/CI_SHARE_JOBS.race" "$HIST" "$repo" <<'PY'
import datetime, json, re, sys
repo = sys.argv[3]
row = {"at": datetime.datetime.now(datetime.timezone.utc).isoformat(), "by": "host-b",
       "host": re.sub(r"[^a-z0-9-]", "-", "repository-" + repo), "repository": repo,
       "key": "wharf/ci-share-jobs", "verb": "set", "word": None, "line": "3",
       "old": "2", "new": "3", "why": "concurrent increase", "session": "ci-limit-b"}
with open(sys.argv[1], "w") as fh:
    json.dump({"history": sys.argv[2], "value": "3", "row": row}, fh)
PY
  : > "$T/gh/calls"
  case "$race" in
    unset) lim unset ci-share-jobs --why racing > "$T/out" 2>&1 ;;
    over) lim set ci-share-jobs 2 --why racing --over > "$T/out" 2>&1 ;;
    increase) lim set ci-share-jobs 4 --why racing > "$T/out" 2>&1 ;;
    *) lim set ci-share-jobs 2 --why racing > "$T/out" 2>&1 ;;
  esac
  rc=$?
  grep -q 'refreshing its value and history' "$T/out"; check "$?" 0 "$race refreshes the guarded snapshot and history after a race"
  case "$race" in
    over|increase)
      check "$rc" 0 "$race is allowed after the refreshed guard"
      expected=2; [ "$race" = increase ] && expected=4
      check "$(cat "$T/gh/vars/CI_SHARE_JOBS.json" | field value)" "$expected" "$race writes the value the refreshed guard approved"
      check "$(python3 -c 'import json,sys; r=[json.loads(l) for l in open(sys.argv[1])][-1]; print(r["old"],r["new"],r.get("over",False))' "$HIST")" \
        "3 $expected $([ "$race" = over ] && echo True || echo False)" "$race records the actual transition and override decision"
      ;;
    *)
      check "$rc" 2 "$race cannot undo the concurrent increase without --over"
      check "$(cat "$T/gh/vars/CI_SHARE_JOBS.json" | field value)" 3 "$race leaves the other session's value unchanged"
      check "$(grep -c -E 'api -X (POST|PATCH|DELETE).*actions/variables' "$T/gh/calls")" 0 "$race makes no stale API mutation"
      check "$(python3 -c 'import json,sys; print(sum(json.loads(l).get("repository")==sys.argv[2] for l in open(sys.argv[1])))' "$HIST" "$repo")" 1 "$race records no mutation of its own"
      ;;
  esac
done

# Use the real 25-second adapter deadline: the acknowledgement must reach history even though
# read-back has produced neither a result nor an error. Stop only this fixture's recorded sleeper.
git -C "$R" remote set-url origin https://github.com/acme/delayed-read-back.git
setvar CI_SHARE_JOBS 2; touch "$T/gh/vars/CI_SHARE_JOBS.delay"
lim set ci-share-jobs 3 --why 'delayed read-back' > "$T/out" 2>&1; rc=$?
if [ -f "$T/gh/vars/CI_SHARE_JOBS.slow.pid" ]; then kill "$(cat "$T/gh/vars/CI_SHARE_JOBS.slow.pid")" 2>/dev/null || true; fi
rm -f "$T/gh/vars/CI_SHARE_JOBS.delay" "$T/gh/vars/CI_SHARE_JOBS.slow" "$T/gh/vars/CI_SHARE_JOBS.slow.pid"
check "$rc" 3 "a read-back past the real deadline exits 3, the write recorded"
grep -q 'timed out after 25 seconds' "$T/out"; check "$?" 0 "the delayed read-back actually reached the adapter deadline"
grep -q 'rollback:.*CI_SHARE_JOBS' "$T/out"; check "$?" 0 "the timeout surfaces the acknowledged mutation's rollback"
check "$(python3 -c 'import json,sys; r=[json.loads(l) for l in open(sys.argv[1])][-1]; print(r["repository"],r["old"],r["new"],r["why"],r["session"],r["verified"],bool(r["undo"]))' "$HIST")" \
  'acme/delayed-read-back 2 3 delayed read-back ci-limit-a None True' "the timed-out read-back retains structured history and rollback"
CODEX_SESSION_ID=ci-limit-b lim set ci-share-jobs 2 --why undo > "$T/out" 2>&1
check "$?" 2 "another session cannot undo the timed-out mutation without --over"
check "$(cat "$T/gh/vars/CI_SHARE_JOBS.json" | field value)" 3 "the refused undo leaves the acknowledged value in GitHub"

# A peer's limits.jsonl that cannot be read holds a repository write: a row lives on the hosts that made it and
# those it reached, so an unread peer may hold the change this write would undo (overhead-s9's landing review).
git -C "$R" remote set-url origin https://github.com/acme/peers.git
setvar CI_SHARE_JOBS 2
mkdir -p "$(cfg_own regatta)" "$T/peer-b"
printf 'peer-b:peer-b-alias\n' > "$(cfg_own regatta/fleet-ssh)"
cat > "$T/bin/limit-ssh-down" <<'EOF'
#!/bin/sh
exit 255
EOF
cat > "$T/bin/limit-ssh-up" <<'EOF'
#!/bin/sh
# a reachable peer: the remote command runs here with the peer's own home
while [ "$1" != "--" ]; do shift; done; shift; shift
HOME="$LIMIT_PEER_HOME" exec sh -c "$1"
EOF
chmod +x "$T/bin/limit-ssh-down" "$T/bin/limit-ssh-up"
REGATTA_SSH="$T/bin/limit-ssh-down" lim set ci-share-jobs 3 --why 'peer unread' > "$T/out" 2>&1
check "$?" 2 "an unread peer's history holds a repository write"
grep -q 'on peer-b could not be read' "$T/out"; check "$?" 0 "the hold names the unread peer"
check "$(cat "$T/gh/vars/CI_SHARE_JOBS.json" | field value)" 2 "the held write leaves the variable"
REGATTA_SSH="$T/bin/limit-ssh-down" lim set ci-share-jobs 3 --why 'peer asleep, owner said so' --over > "$T/out" 2>&1
check "$?" 0 "--over writes past an unread peer"
check "$(python3 -c 'import json,sys; r=[json.loads(l) for l in open(sys.argv[1])][-1]; print(r["repository"],r["new"],r.get("over",False),r.get("blind"))' "$HIST")" \
  "acme/peers 3 False ['peer-b']" "the write past an unread peer records blind, not over"
LIMIT_PEER_HOME="$T/peer-b" REGATTA_SSH="$T/bin/limit-ssh-up" lim set ci-share-jobs 4 --why 'peer reachable' > "$T/out" 2>&1
check "$?" 0 "a reachable peer lets the write go"
check "$(python3 -c 'import json,sys; r=[json.loads(l) for l in open(sys.argv[1])][-1]; print(r["repository"],r["new"])' "$T/peer-b/.local/state/regatta/limits.jsonl" 2>&1)" \
  'acme/peers 4' "the row reaches every reachable peer's own history"
rm -f "$(cfg_own regatta/fleet-ssh)"
# A host lighthouse/hosts names with no road from here holds it the same way (round 2), and when a write would also
# undo another session's recent change, both reasons are named at once and a blind-only override never hides an earlier
# session's change from a later undo (round 3).
mkdir -p "$(cfg_own lighthouse)"; printf 'host-a\nhost-far\n' > "$(cfg_own lighthouse/hosts)"
lim set ci-share-jobs 5 --why 'roadless host' > "$T/out" 2>&1
check "$?" 2 "a roadless host's history holds a repository write"
grep -q 'on host-far could not be read' "$T/out"; check "$?" 0 "the hold names the roadless host"
check "$(cat "$T/gh/vars/CI_SHARE_JOBS.json" | field value)" 4 "the held write leaves the variable"
CODEX_SESSION_ID=ci-limit-b lim set ci-share-jobs 2 --why 'undo while blind' > "$T/out" 2>&1
check "$?" 2 "a roadless undo without --over is refused"
grep -q 'would undo.*peer reachable.*limits.jsonl on host-far could not be read' "$T/out"
check "$?" 0 "the refusal names both the change it would undo and the roadless host"
CODEX_SESSION_ID=ci-limit-b lim set ci-share-jobs 5 --why 'raise while blind' --over > "$T/out" 2>&1
check "$?" 0 "a blind-only increase with --over writes"
check "$(python3 -c 'import json,sys; r=[json.loads(l) for l in open(sys.argv[1])][-1]; print(r["new"],r.get("over",False),r.get("blind"))' "$HIST")" \
  "5 False ['host-far']" "a blind-only override records blind rather than over"
CODEX_SESSION_ID=ci-limit-b lim set ci-share-jobs 2 --why 'undo after blind raise' > "$T/out" 2>&1
check "$?" 2 "a blind-only override does not end the guard's walk for a later undo"
grep -q 'would undo.*peer reachable' "$T/out"; check "$?" 0 "the later undo still names the earlier session's change"
CODEX_SESSION_ID=ci-limit-b lim set ci-share-jobs 2 --why 'undo after blind raise' --over > "$T/out" 2>&1
check "$?" 0 "--over overrides both the undo and the roadless host"
grep -q -- '--over: would undo.*peer reachable' "$T/out"; check "$?" 0 "--over still reports the undo after a blind-only row"
check "$(python3 -c 'import json,sys; r=[json.loads(l) for l in open(sys.argv[1])][-1]; print(r["new"],r.get("over",False),r.get("blind"))' "$HIST")" \
  "2 True ['host-far']" "overriding both records over and blind"
rm -f "$(cfg_own lighthouse/hosts)"

# A variable GitHub will not answer for is "could not tell" (exit 3), never a refusal; an invalid hand-set timeout
# is said as invalid, never as the live value; Ctrl-C during list --repo stops at once (exit 130).
touch "$T/gh/vars/fail"
lim get check-timeout > "$T/out" 2>&1; check "$?" 3 "a get GitHub will not answer exits 3"
lim list > "$T/out" 2>&1; check "$?" 3 "a list GitHub will not answer exits 3"
check "$(grep -c 'could not read' "$T/out")" 2 "list says each key it could not read"
rm -f "$T/gh/vars/fail"
: > "$T/gh/calls"
rm -f "$T/gh/vars/CI_CHECK_TIMEOUT.slow.pid"
touch "$T/gh/vars/CI_CHECK_TIMEOUT.slow"
check "$(python3 - "$L" "$R" "$T/gh/vars/CI_CHECK_TIMEOUT.slow.pid" <<'PY'
import os, pathlib, signal, subprocess, sys, time
lim, repo, pidfile = sys.argv[1], sys.argv[2], pathlib.Path(sys.argv[3])
p = subprocess.Popen([lim, "limit", "list", "--repo", repo], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                     text=True, preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))
deadline = time.monotonic() + 10
while not pidfile.exists() and time.monotonic() < deadline:
    time.sleep(0.05)
time.sleep(0.05)
p.send_signal(signal.SIGINT)
out, _ = p.communicate(timeout=10)
sleeper = int(pidfile.read_text().strip())
state = subprocess.run(["ps", "-o", "state=", "-p", str(sleeper)], capture_output=True, text=True).stdout.strip()
alive = bool(state) and not state.startswith("Z")
print(p.returncode, "regatta limit: interrupted" in out, "ci-share-jobs" in out, alive)
PY
)" '130 True False False' "Ctrl-C during list --repo exits 130, stops the adapter's group and skips the next key"
check "$(grep -c '/actions/variables/' "$T/gh/calls")" 1 "Ctrl-C during list --repo made only the first key's call"
rm -f "$T/gh/vars/CI_CHECK_TIMEOUT.slow" "$T/gh/vars/CI_CHECK_TIMEOUT.slow.pid"
setvar CI_CHECK_TIMEOUT abc
check "$(lim get check-timeout 2>/dev/null | awk '{print $3, $4}')" 'invalid (CI_CHECK_TIMEOUT=abc)' "an invalid timeout is said as invalid"
lim get check-timeout > /dev/null 2>&1; check "$?" 3 "an invalid timeout's get exits 3, a config the reader refuses"
rm -f "$T/gh/vars/CI_CHECK_TIMEOUT.json"

# Round 4 of the landing review (overhead-s9).
r4_origin=$(git -C "$R" remote get-url origin)
# An adapter that dies mid-read could not tell (3), never a refusal (2).
touch "$T/gh/vars/CI_CHECK_TIMEOUT.crash"
lim get check-timeout > "$T/out" 2>&1; check "$?" 3 "an adapter killed during a get exits 3, not 2"
rm -f "$T/gh/vars/CI_CHECK_TIMEOUT.crash"
# One key a checkout refuses never hides the next.
R3="$T/ci-limits-share-only"; newrepo "$R3"; git -C "$R3" remote set-url origin https://github.com/acme/share-only.git
printf 'jobs:\n  check:\n    timeout-minutes: 120\n    steps:\n      - run: bash .github/ci/share.sh whole\n        env:\n          CI_SHARE_JOBS: ${{ vars.CI_SHARE_JOBS }}\n' > "$R3/.github/workflows/check.yml"
"$L" limit list --repo "$R3" > "$T/out" 2>&1; check "$?" 2 "list refused on one key exits 2"
grep -q 'does not read CI_CHECK_TIMEOUT' "$T/out"; check "$?" 0 "list names the refused key"
grep -q '^wharf/ci-share-jobs  acme/share-only  2' "$T/out"; check "$?" 0 "list still reads the next key past a refusal"
# A 5xx on the write is no refusal: the intent stays and a fresh read settles it.
git -C "$R" remote set-url origin https://github.com/acme/write-502.git
setvar CI_SHARE_JOBS 2; touch "$T/gh/vars/CI_SHARE_JOBS.502"
lim set ci-share-jobs 3 --why 'landed behind a 502' > "$T/out" 2>&1; rc=$?
rm -f "$T/gh/vars/CI_SHARE_JOBS.502"
check "$rc" 3 "a write answered 502 that landed exits 3"
grep -q 'the write landed; rollback:' "$T/out"; check "$?" 0 "the fresh read finds the write behind the 502"
check "$(python3 -c 'import json,sys; r=[json.loads(l) for l in open(sys.argv[1])][-1]; print(r["repository"],r["old"],r["new"],r["verified"])' "$HIST")" \
  'acme/write-502 2 3 False' "the write behind a 502 is recorded"
git -C "$R" remote set-url origin https://github.com/acme/write-502-lost.git
setvar CI_SHARE_JOBS 2; touch "$T/gh/vars/CI_SHARE_JOBS.502-lost"
lim set ci-share-jobs 3 --why 'lost behind a 502' > "$T/out" 2>&1; rc=$?
rm -f "$T/gh/vars/CI_SHARE_JOBS.502-lost"
check "$rc" 3 "a write answered 502 that did not land exits 3, its outcome said unknown"
grep -q 'outcome is unknown' "$T/out"; check "$?" 0 "the unknown outcome is said with its rollback"
check "$(python3 -c 'import json,sys; print(sum(json.loads(l).get("repository")=="acme/write-502-lost" for l in open(sys.argv[1])))' "$HIST")" 0 \
  "a write that did not land records no row"
# ci-provider itself: acknowledged but unverified is 3 to a direct caller.
setvar CI_SHARE_JOBS 2; touch "$T/gh/vars/CI_SHARE_JOBS.blind"
"$CP" "$R" --limit set --key ci-share-jobs --value 4 > "$T/out" 2>&1; check "$?" 3 "a direct write acknowledged but unread exits 3"
rm -f "$T/gh/vars/CI_SHARE_JOBS.blind" "$T/gh/vars/CI_SHARE_JOBS.unread"
# The row is written at GitHub's acknowledgement, before the read-back: a second session never meets the new
# value with no row behind it.
git -C "$R" remote set-url origin https://github.com/acme/row-first.git
setvar CI_SHARE_JOBS 2; rm -f "$T/gh/vars/CI_SHARE_JOBS.slow.pid"; touch "$T/gh/vars/CI_SHARE_JOBS.delay"
lim set ci-share-jobs 3 --why 'row first' > "$T/out" 2>&1 &
core=$!; n=0
while [ ! -s "$T/gh/vars/CI_SHARE_JOBS.slow.pid" ] && [ "$n" -lt 200 ]; do sleep 0.05; n=$((n+1)); done
check "$(python3 -c 'import json,sys; r=[json.loads(l) for l in open(sys.argv[1])][-1]; print(r["repository"],r["new"])' "$HIST")" \
  'acme/row-first 3' "the row is written while the read-back is still running"
rm -f "$T/gh/vars/CI_SHARE_JOBS.delay" "$T/gh/vars/CI_SHARE_JOBS.slow"
kill "$(cat "$T/gh/vars/CI_SHARE_JOBS.slow.pid")" 2>/dev/null
wait "$core"; check "$?" 0 "the read-back then confirms the write"
rm -f "$T/gh/vars/CI_SHARE_JOBS.slow.pid"
# A SIGTERM during the write takes the interrupt road: the adapter's group is stopped and the landed write recorded.
git -C "$R" remote set-url origin https://github.com/acme/sigterm-write.git
setvar CI_SHARE_JOBS 2; rm -f "$T/gh/vars/CI_SHARE_JOBS.stall.pid"; touch "$T/gh/vars/CI_SHARE_JOBS.stall-write"
lim set ci-share-jobs 3 --why 'terminated' > "$T/out" 2>&1 &
core=$!; n=0
while [ ! -s "$T/gh/vars/CI_SHARE_JOBS.stall.pid" ] && [ "$n" -lt 200 ]; do sleep 0.05; n=$((n+1)); done
stall=$(cat "$T/gh/vars/CI_SHARE_JOBS.stall.pid" 2>/dev/null)
# the stall's parent is the gh stand-in, its parent the adapter, and the adapter's parent the core
ghp=$(ps -o ppid= -p "$stall" | tr -d ' '); cpp=$(ps -o ppid= -p "$ghp" | tr -d ' '); corepy=$(ps -o ppid= -p "$cpp" | tr -d ' ')
kill -TERM "$corepy"
wait "$core"; rc=$?
alive=0; pid_alive "$stall" && alive=1
[ -n "$stall" ] && kill "$stall" 2>/dev/null
rm -f "$T/gh/vars/CI_SHARE_JOBS.stall-write" "$T/gh/vars/CI_SHARE_JOBS.stall.pid"
check "$rc" 3 "a write stopped by SIGTERM exits 3, the landed write recorded"
grep -q 'stopped by signal 15' "$T/out"; check "$?" 0 "the SIGTERM itself stopped it, not the deadline"
check "$alive" 0 "the SIGTERM stopped the adapter's gh child too"
check "$(python3 -c 'import json,sys; r=[json.loads(l) for l in open(sys.argv[1])][-1]; print(r["repository"],r["new"])' "$HIST")" \
  'acme/sigterm-write 3' "the write stopped by SIGTERM keeps its row"
# A hung-up terminal (round 5): SIGHUP with the core's stdout and stderr on a pty whose master is gone, where every
# print raises EIO; the landed write still gets its row. And under an inherited ignore (nohup) a hang-up cuts nothing.
cat > "$T/hup.py" <<'PY'
import os, pathlib, signal, subprocess, sys, time
lim, repo, pidfile, mode = sys.argv[1], sys.argv[2], pathlib.Path(sys.argv[3]), sys.argv[4]
def ppid(pid):
    return int(subprocess.run(["ps", "-o", "ppid=", "-p", str(pid)], capture_output=True, text=True).stdout)
cmd = [lim, "limit", "set", "ci-share-jobs", "3", "--why", mode, "--repo", repo]
master = stall = None
if mode == "hangup":
    master, slave = os.openpty()
    p = subprocess.Popen(cmd, stdin=slave, stdout=slave, stderr=slave,
                         preexec_fn=lambda: signal.signal(signal.SIGHUP, signal.SIG_DFL))
    os.close(slave)
else:
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         preexec_fn=lambda: signal.signal(signal.SIGHUP, signal.SIG_IGN))
try:
    deadline = time.monotonic() + 15
    while not (pidfile.exists() and pidfile.read_text().strip()) and time.monotonic() < deadline:
        time.sleep(0.05)
    stall = int(pidfile.read_text().strip())
    time.sleep(0.2)
    if mode == "hangup":
        core = ppid(ppid(ppid(stall)))   # the stall, the gh stand-in, the adapter, the core
        os.close(master); master = None
        os.kill(core, signal.SIGHUP)
        print(p.wait(timeout=60))
    else:
        p.send_signal(signal.SIGHUP)
        time.sleep(0.3)
        os.kill(stall, signal.SIGTERM)   # the stalled PATCH then finishes
        out, _ = p.communicate(timeout=60)
        print(p.returncode, "stopped by signal" in out)
finally:
    if master is not None:
        os.close(master)
    for pid in (stall, p.pid):
        if pid is not None:
            try:
                os.kill(pid, signal.SIGKILL)
            except OSError:
                pass
PY
git -C "$R" remote set-url origin https://github.com/acme/sighup-write.git
setvar CI_SHARE_JOBS 2; rm -f "$T/gh/vars/CI_SHARE_JOBS.stall.pid"; touch "$T/gh/vars/CI_SHARE_JOBS.stall-write"
check "$(nohup python3 "$T/hup.py" "$L" "$R" "$T/gh/vars/CI_SHARE_JOBS.stall.pid" hangup 2>/dev/null)" 3 \
  "a write stopped by SIGHUP on a hung-up terminal exits 3 even when the suite runs under nohup"
rm -f "$T/gh/vars/CI_SHARE_JOBS.stall-write" "$T/gh/vars/CI_SHARE_JOBS.stall.pid"
check "$(python3 -c 'import json,sys; r=[json.loads(l) for l in open(sys.argv[1])][-1]; print(r["repository"],r["new"])' "$HIST")" \
  'acme/sighup-write 3' "the write stopped by SIGHUP on a hung-up terminal keeps its row"
git -C "$R" remote set-url origin https://github.com/acme/nohup-write.git
setvar CI_SHARE_JOBS 2; rm -f "$T/gh/vars/CI_SHARE_JOBS.stall.pid"; touch "$T/gh/vars/CI_SHARE_JOBS.stall-write"
check "$(python3 "$T/hup.py" "$L" "$R" "$T/gh/vars/CI_SHARE_JOBS.stall.pid" nohup)" '0 False' \
  "under an inherited ignore (nohup) a hang-up cuts nothing and the write finishes"
rm -f "$T/gh/vars/CI_SHARE_JOBS.stall-write" "$T/gh/vars/CI_SHARE_JOBS.stall.pid"
check "$(python3 -c 'import json,sys; r=[json.loads(l) for l in open(sys.argv[1])][-1]; print(r["repository"],r["new"])' "$HIST")" \
  'acme/nohup-write 3' "the write under nohup keeps its row"

# Fix round from the second landing (2026-11-13): dead stderr with no signal, the three `armed` windows, SIGINT in
# writes_held, and a process-group signal during log_on's peer copy.
cat > "$T/epipe.py" <<'PY'
import os, subprocess, sys
lim, repo = sys.argv[1], sys.argv[2]
r_fd, w_fd = os.pipe()
os.close(r_fd)
p = subprocess.Popen([lim, "limit", "set", "ci-share-jobs", "3", "--why", "closed stderr", "--repo", repo],
                     stdout=subprocess.DEVNULL, stderr=w_fd)
os.close(w_fd)
print(p.wait(timeout=15))
PY
git -C "$R" remote set-url origin https://github.com/acme/closed-stderr.git
setvar CI_SHARE_JOBS 2
check "$(python3 "$T/epipe.py" "$L" "$R")" 0 "a write with stderr a closed pipe and no signal exits 0"
check "$(python3 -c 'import json,sys; r=[json.loads(l) for l in open(sys.argv[1])][-1]; print(r["repository"],r["new"])' "$HIST")" \
  'acme/closed-stderr 3' "the write with stderr a closed pipe keeps its row"

# The third landing's review: a dead stderr silences stderr alone, so stdout's result line still reaches a caller;
# a reader whose adapter cannot run could not tell (3); an empty timeout and a share value that is no count read as
# the workflow default, never credited to the variable.
cat > "$T/epipe_out.py" <<'PY'
import os, subprocess, sys
lim, repo = sys.argv[1], sys.argv[2]
r_fd, w_fd = os.pipe()
os.close(r_fd)
p = subprocess.Popen([lim, "limit", "set", "ci-share-jobs", "4", "--why", "closed stderr, live stdout", "--repo", repo],
                     stdout=subprocess.PIPE, stderr=w_fd, text=True)
os.close(w_fd)
out, _ = p.communicate(timeout=15)
print(p.returncode, "→ 4" in out)
PY
git -C "$R" remote set-url origin https://github.com/acme/closed-stderr-out.git
setvar CI_SHARE_JOBS 2
check "$(python3 "$T/epipe_out.py" "$L" "$R")" '0 True' "a dead stderr leaves stdout's result line"
cat > "$T/noexec.py" <<'PY'
import importlib.machinery, importlib.util, pathlib, sys
l = importlib.machinery.SourceFileLoader("lim_noexec", sys.argv[1])
s = importlib.util.spec_from_loader("lim_noexec", l); m = importlib.util.module_from_spec(s); l.exec_module(m)
m.common.tool = lambda name: pathlib.Path(sys.argv[2])
print(" ".join(str(m.main([verb] + rest + ["--repo", sys.argv[3]]))
               for verb, rest in (("get", ["check-timeout"]), ("list", []))))
PY
cp "$CP" "$T/ci-provider-noexec"; chmod 644 "$T/ci-provider-noexec"
check "$(python3 "$T/noexec.py" "$M/../regatta/libexec/limit" "$T/ci-provider-noexec" "$R" 2>/dev/null)" '3 3' \
  "get and list whose adapter cannot run could not tell (3), never refused (2)"
setvar CI_CHECK_TIMEOUT ""
check "$(lim get check-timeout 2>/dev/null | awk '{print $3, $4, $5}')" '120 workflow default' \
  "an empty timeout variable reads as the workflow default, as check.yml's || does"
setvar CI_SHARE_JOBS abc
lim get ci-share-jobs > "$T/out" 2>/dev/null; check "$?" 0 "a share value that is no count reads as the fallback"
grep -qF '2  workflow default (CI_SHARE_JOBS=abc is no count)' "$T/out"; check "$?" 0 \
  "…said as the workflow default, never credited to the variable"
rm -f "$T/gh/vars/CI_CHECK_TIMEOUT.json"; setvar CI_SHARE_JOBS 2

cat > "$T/write_windows.py" <<'PY'
import importlib.machinery, importlib.util, os, pathlib, signal, subprocess, sys, time

def run_child():
    _, _, limit_py, repo, pidfile_s, mode = sys.argv
    pidfile = pathlib.Path(pidfile_s)
    lines = pathlib.Path(limit_py).read_text(encoding="utf-8").splitlines()
    loader = importlib.machinery.SourceFileLoader("limit_mod", limit_py)
    spec = importlib.util.spec_from_loader("limit_mod", loader)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    fired = False
    if mode == "window-a":
        stalled, deadline = False, mod.TIMEOUT
        def trace(frame, event, _arg):
            nonlocal fired, stalled
            if not fired and event == "line" and frame.f_code.co_name == "repository_call":
                line = lines[frame.f_lineno - 1]
                if not stalled and "proc.communicate(timeout=TIMEOUT)" in line and frame.f_locals.get("verb") == "set":
                    # the write's own deadline, 1 s, starts once the write is in (its intent receipt, then the stalled
                    # PATCH); the reads keep theirs. A 1 s deadline on every call let a loaded runner's adapter start
                    # outrun it: nothing was sent and no row was owed (ci-solid's check-linux run 47677536405)
                    stalled = True
                    end = time.monotonic() + 30
                    while not (pidfile.exists() and pidfile.read_text().strip()) and time.monotonic() < end:
                        time.sleep(0.02)
                    mod.TIMEOUT = 1
                if 'why = "ci-provider timed out' in line:
                    fired = True
                    sys.settrace(None)
                    mod.TIMEOUT = deadline   # the settling read after it keeps its own
                    os.kill(os.getpid(), signal.SIGTERM)
            return trace
        sys.settrace(trace)
    elif mode == "window-b":
        def trace(frame, event, _arg):
            nonlocal fired
            if not fired and event == "line" and frame.f_code.co_name == "repository_call":
                if '_SIGS["armed"] = True' in lines[frame.f_lineno - 1]:
                    fired = True
                    sys.settrace(None)
                    end = time.monotonic() + 30
                    while not (pidfile.exists() and pidfile.read_text().strip()) and time.monotonic() < end:
                        time.sleep(0.02)
                    os.kill(os.getpid(), signal.SIGTERM)
            return trace
        sys.settrace(trace)
    elif mode == "window-c":
        real_signal = signal.signal
        def hooked_signal(sig, handler):
            nonlocal fired
            old = real_signal(sig, handler)
            if not fired and sig == signal.SIGTERM and handler is mod._taken:
                fired = True
                os.kill(os.getpid(), signal.SIGTERM)
            return old
        signal.signal = hooked_signal
    elif mode == "sigint-record":
        def trace(frame, event, _arg):
            nonlocal fired
            if not fired and event == "line" and frame.f_code.co_name == "record":
                if "row = {" in lines[frame.f_lineno - 1]:
                    fired = True
                    sys.settrace(None)
                    os.kill(os.getpid(), signal.SIGINT)
            return trace
        sys.settrace(trace)
    sys.exit(mod.main(["set", "ci-share-jobs", "3", "--why", mode, "--repo", repo]))

if sys.argv[1] == "--child":
    run_child()

limit_py, lim, repo, pidfile_s, mode = sys.argv[1:6]
pidfile = pathlib.Path(pidfile_s)
def reset_sigs():
    for s in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        signal.signal(s, signal.SIG_DFL)
# "At once" is timed from the stall's start (its pid file's mtime), else from the start: never through a loaded runner's
# Python and adapter starts, which alone passed 10 s (ci-solid's check-linux run 47677536405). 20 s stays under the
# 25 s deadline a write that missed its stop would wait out from its adapter's start.
t0 = time.time()
if mode == "sigint-armed":
    p = subprocess.Popen([lim, "limit", "set", "ci-share-jobs", "3", "--why", mode, "--repo", repo],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, preexec_fn=reset_sigs)
    end = time.monotonic() + 30
    while not (pidfile.exists() and pidfile.read_text().strip()) and time.monotonic() < end:
        time.sleep(0.05)
    time.sleep(0.1)
    p.send_signal(signal.SIGINT)
else:
    p = subprocess.Popen([sys.executable, "-B", __file__, "--child", limit_py, repo, pidfile_s, mode],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, preexec_fn=reset_sigs)
try:
    out, _ = p.communicate(timeout=60)
    done = time.time()
    stall = int(pidfile.read_text().strip()) if pidfile.exists() and pidfile.read_text().strip() else None
    elapsed = done - (pidfile.stat().st_mtime if stall is not None else t0)
    alive = False
    if stall is not None:
        state = subprocess.run(["ps", "-o", "state=", "-p", str(stall)], capture_output=True, text=True).stdout.strip()
        alive = bool(state) and not state.startswith("Z")
    print(p.returncode, "Traceback" in out, alive, elapsed < 20)
finally:
    for pid in (
        int(pidfile.read_text().strip()) if pidfile.exists() and pidfile.read_text().strip() else None,
        p.pid,
    ):
        if pid is not None:
            try:
                os.kill(pid, signal.SIGKILL)
            except OSError:
                pass
PY
LIM_PY="$M/../regatta/libexec/limit"
git -C "$R" remote set-url origin https://github.com/acme/window-a.git
setvar CI_SHARE_JOBS 2; rm -f "$T/gh/vars/CI_SHARE_JOBS.stall.pid"; touch "$T/gh/vars/CI_SHARE_JOBS.stall-write"
check "$(python3 "$T/write_windows.py" "$LIM_PY" "$L" "$R" "$T/gh/vars/CI_SHARE_JOBS.stall.pid" window-a)" \
  '-15 False False True' "a SIGTERM in TimeoutExpired is held until the row, stops the adapter and never tracebacks"
rm -f "$T/gh/vars/CI_SHARE_JOBS.stall-write" "$T/gh/vars/CI_SHARE_JOBS.stall.pid"
check "$(python3 -c 'import json,sys; r=[json.loads(l) for l in open(sys.argv[1])][-1]; print(r["repository"],r["new"])' "$HIST")" \
  'acme/window-a 3' "the write signalled in TimeoutExpired keeps its row"

git -C "$R" remote set-url origin https://github.com/acme/window-b.git
setvar CI_SHARE_JOBS 2; rm -f "$T/gh/vars/CI_SHARE_JOBS.stall.pid"; touch "$T/gh/vars/CI_SHARE_JOBS.stall-write"
check "$(python3 "$T/write_windows.py" "$LIM_PY" "$L" "$R" "$T/gh/vars/CI_SHARE_JOBS.stall.pid" window-b)" \
  '3 False False True' "a SIGTERM right before arming stops the stalled adapter at once, without waiting the 25 s deadline"
rm -f "$T/gh/vars/CI_SHARE_JOBS.stall-write" "$T/gh/vars/CI_SHARE_JOBS.stall.pid"
check "$(python3 -c 'import json,sys; r=[json.loads(l) for l in open(sys.argv[1])][-1]; print(r["repository"],r["new"])' "$HIST")" \
  'acme/window-b 3' "the write signalled before arming keeps its row"

git -C "$R" remote set-url origin https://github.com/acme/window-c.git
setvar CI_SHARE_JOBS 2; rm -f "$T/gh/vars/CI_SHARE_JOBS.stall.pid"
check "$(python3 "$T/write_windows.py" "$LIM_PY" "$L" "$R" "$T/gh/vars/CI_SHARE_JOBS.stall.pid" window-c)" \
  '2 False False True' "a SIGTERM during handler install is kept and stops before any write begins"
check "$(cat "$T/gh/vars/CI_SHARE_JOBS.json" | field value)" 2 "the early SIGTERM leaves the variable untouched"

git -C "$R" remote set-url origin https://github.com/acme/sigint-armed.git
setvar CI_SHARE_JOBS 2; rm -f "$T/gh/vars/CI_SHARE_JOBS.stall.pid"; touch "$T/gh/vars/CI_SHARE_JOBS.stall-write"
check "$(python3 "$T/write_windows.py" "$LIM_PY" "$L" "$R" "$T/gh/vars/CI_SHARE_JOBS.stall.pid" sigint-armed)" \
  '3 False False True' "a SIGINT during a stalled write stops the adapter and settles the write"
rm -f "$T/gh/vars/CI_SHARE_JOBS.stall-write" "$T/gh/vars/CI_SHARE_JOBS.stall.pid"
check "$(python3 -c 'import json,sys; r=[json.loads(l) for l in open(sys.argv[1])][-1]; print(r["repository"],r["new"])' "$HIST")" \
  'acme/sigint-armed 3' "the write interrupted while stalled keeps its row"

git -C "$R" remote set-url origin https://github.com/acme/sigint-record.git
setvar CI_SHARE_JOBS 2; rm -rf "$T/peer-b"; mkdir -p "$(cfg_own regatta)" "$T/peer-b"
printf 'peer-b:peer-b-alias\n' > "$(cfg_own regatta/fleet-ssh)"
check "$(LIMIT_PEER_HOME="$T/peer-b" REGATTA_SSH="$T/bin/limit-ssh-up" python3 "$T/write_windows.py" "$LIM_PY" "$L" "$R" "$T/gh/vars/CI_SHARE_JOBS.stall.pid" sigint-record)" \
  '130 False False True' "a SIGINT after acknowledgement is held across record() and exits 130 with no traceback"
check "$(python3 -c 'import json,sys; r=[json.loads(l) for l in open(sys.argv[1])][-1]; print(r["repository"],r["new"])' "$HIST")" \
  'acme/sigint-record 3' "the write interrupted at record() keeps its local row"
check "$(python3 -c 'import json,sys; r=[json.loads(l) for l in open(sys.argv[1])][-1]; print(r["repository"],r["new"])' "$T/peer-b/.local/state/regatta/limits.jsonl")" \
  'acme/sigint-record 3' "the write interrupted at record() copies its row to reachable peers too"

cat > "$T/bin/limit-ssh-slow-copy" <<'EOF'
#!/bin/sh
while [ "$1" != "--" ]; do shift; done; shift; shift
case "$1" in
  *"cat >>"*) : > "$LIMIT_COPY_STARTED"; sleep 1 ;;
esac
HOME="$LIMIT_PEER_HOME" exec sh -c "$1"
EOF
chmod +x "$T/bin/limit-ssh-slow-copy"
cat > "$T/group_sig.py" <<'PY'
import os, pathlib, signal, subprocess, sys, time
lim, repo, started = sys.argv[1], sys.argv[2], pathlib.Path(sys.argv[3])
p = subprocess.Popen(
    [lim, "limit", "set", "ci-share-jobs", "3", "--why", "group-sigterm", "--repo", repo],
    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    preexec_fn=lambda: (os.setsid(), signal.signal(signal.SIGTERM, signal.SIG_DFL)),
)
end = time.monotonic() + 15
while not started.exists() and time.monotonic() < end:
    time.sleep(0.05)
time.sleep(0.05)
os.killpg(p.pid, signal.SIGTERM)
out, _ = p.communicate(timeout=15)
print(p.returncode, "no log row on" in out, "Traceback" in out)
PY
git -C "$R" remote set-url origin https://github.com/acme/group-sigterm.git
setvar CI_SHARE_JOBS 2; rm -rf "$T/peer-b"; mkdir -p "$T/peer-b"; rm -f "$T/copy.started"
check "$(LIMIT_PEER_HOME="$T/peer-b" LIMIT_COPY_STARTED="$T/copy.started" REGATTA_SSH="$T/bin/limit-ssh-slow-copy" python3 "$T/group_sig.py" "$L" "$R" "$T/copy.started")" \
  '-15 False False' "a group SIGTERM during log_on waits out the peer copy in its own session"
check "$(python3 -c 'import json,sys; r=[json.loads(l) for l in open(sys.argv[1])][-1]; print(r["repository"],r["new"])' "$HIST")" \
  'acme/group-sigterm 3' "the group-signalled write keeps its local row"
check "$(python3 -c 'import json,sys; r=[json.loads(l) for l in open(sys.argv[1])][-1]; print(r["repository"],r["new"])' "$T/peer-b/.local/state/regatta/limits.jsonl")" \
  'acme/group-sigterm 3' "the group-signalled write finishes copying its row to the peer"
rm -f "$(cfg_own regatta/fleet-ssh)" "$T/copy.started"
git -C "$R" remote set-url origin "$r4_origin"

# A checkout with no check.yml is refused in one line, never a traceback.
R2="$T/ci-limits-bare"; newrepo "$R2"; rm -f "$R2/.github/workflows/check.yml"
"$CP" "$R2" --limit get --key check-timeout > "$T/out" 2>&1; rc=$?
check "$rc" 2 "a checkout with no check.yml is refused"
grep -q 'no readable .github/workflows/check.yml' "$T/out"; check "$?" 0 "the refusal names the missing workflow"
grep -q 'Traceback' "$T/out"; check "$?" 1 "no traceback for a missing workflow"

# A PATCH that lands and then stalls before GitHub's answer: the deadline stops the adapter's whole group (its gh
# included), and the core reads the variable afresh from the intent receipt rather than assuming either way.
git -C "$R" remote set-url origin https://github.com/acme/stalled-write.git
setvar CI_SHARE_JOBS 2; touch "$T/gh/vars/CI_SHARE_JOBS.stall-write"
lim set ci-share-jobs 3 --why 'stalled write' > "$T/out" 2>&1; rc=$?
stall=$(cat "$T/gh/vars/CI_SHARE_JOBS.stall.pid" 2>/dev/null)
alive=0; pid_alive "$stall" && alive=1
[ -n "$stall" ] && kill "$stall" 2>/dev/null
rm -f "$T/gh/vars/CI_SHARE_JOBS.stall-write" "$T/gh/vars/CI_SHARE_JOBS.stall.pid"
check "$rc" 3 "a write that landed with no answer exits 3, the write recorded"
grep -q 'the write landed; rollback:.*CI_SHARE_JOBS' "$T/out"; check "$?" 0 "the fresh read finds the write and says its rollback"
check "$alive" 0 "the deadline stopped the adapter's gh child too"
check "$(python3 -c 'import json,sys; r=[json.loads(l) for l in open(sys.argv[1])][-1]; print(r["repository"],r["old"],r["new"],r["verified"],bool(r["undo"]))' "$HIST")" \
  'acme/stalled-write 2 3 False True' "the landed write keeps its history and rollback"

# share_jobs falls back to 2 for every one of these raw values. History uses that effective
# value, while rollback must still restore the exact bytes GitHub held before the write.
i=0
for raw in '' nope 01 03 0; do
  i=$((i+1)); git -C "$R" remote set-url origin "https://github.com/acme/invalid-$i.git"
  setvar CI_SHARE_JOBS "$raw"
  check "$(lim get ci-share-jobs 2>/dev/null | awk '{print $3}')" 2 "an invalid share value ($raw) reports the effective default"
  lim set ci-share-jobs 3 --why 'effective increase' > "$T/out" 2>&1
  check "$?" 0 "replace the invalid share value ($raw) with 3"
  check "$(python3 -c 'import json,shlex,sys; r=[json.loads(l) for l in open(sys.argv[1])][-1]; print(r["old"],r["new"],r["raw_old"] == sys.argv[2],shlex.split(r["undo"])[-1] == "value=" + sys.argv[2])' "$HIST" "$raw")" \
    '2 3 True True' "history records the effective increase and preserves raw $raw for rollback"
  CODEX_SESSION_ID=ci-limit-b lim set ci-share-jobs 2 --why undo > "$T/out" 2>&1
  check "$?" 2 "another session cannot hide or undo the effective increase from $raw"
  CODEX_SESSION_ID=ci-limit-b lim set ci-share-jobs 4 --why 'further increase' > "$T/out" 2>&1
  check "$?" 0 "another session may continue the effective increase from $raw to 4"
done

cp "$R/.github/workflows/check.yml" "$T/limit-workflow.yml"
cat > "$R/.github/workflows/check.yml" <<'EOF'
jobs:
  check:
    steps:
      - run: echo unrelated
        env:
          CI_SHARE_JOBS: ${{ vars.CI_SHARE_JOBS }}
      - run: bash .github/ci/share.sh whole
EOF
lim set ci-share-jobs 3 --why 'unrelated binding' --over > "$T/out" 2>&1
check "$?" 2 "a binding on an unrelated echo step never reaches the share"
for binding in '1' ''; do
  cat > "$R/.github/workflows/check.yml" <<EOF
jobs:
  check:
    env:
      CI_SHARE_JOBS: \${{ vars.CI_SHARE_JOBS }}
    steps:
      - run: bash .github/ci/share.sh whole
        env:
          CI_SHARE_JOBS: '$binding'
EOF
  lim set ci-share-jobs 3 --why 'overridden binding' --over > "$T/out" 2>&1
  check "$?" 2 "a share step overriding the job binding with '$binding' refuses"
done
cat > "$R/.github/workflows/check.yml" <<'EOF'
env:
  CI_SHARE_JOBS: ${{ vars.CI_SHARE_JOBS }}
jobs:
  check:
    env:
      CI_SHARE_JOBS: '1'
    steps:
      - run: bash .github/ci/share.sh whole
EOF
lim get ci-share-jobs > "$T/out" 2>&1; check "$?" 2 "the job's override stands over the workflow binding"
cat > "$R/.github/workflows/check.yml" <<'EOF'
env:
  CI_SHARE_JOBS: ${{ vars.CI_SHARE_JOBS }}
jobs:
  check:
    steps:
      - run: exec bash .github/ci/share.sh macos --scoped
      - run: sh .github/ci/share.sh rest
EOF
lim get ci-share-jobs > "$T/out" 2>&1; check "$?" 0 "each share step inherits the workflow binding when it has no override"
cat >> "$R/.github/workflows/check.yml" <<'EOF'
      - run: bash .github/ci/share.sh whole
        env:
          CI_SHARE_JOBS: '1'
EOF
lim get ci-share-jobs > "$T/out" 2>&1; check "$?" 2 "one overridden share step refuses even when other share steps are wired"
cat > "$R/.github/workflows/check.yml" <<'EOF'
jobs:
  check:
    env:
      CI_SHARE_JOBS: '1'
    steps:
      - run: bash .github/ci/share.sh whole
        env:
          CI_SHARE_JOBS: ${{ vars.CI_SHARE_JOBS }}
EOF
lim get ci-share-jobs > "$T/out" 2>&1; check "$?" 0 "the share step's variable binding stands over a static job value"
for header in '|' '>' '|-' '>+' '|2' '>2-'; do
  cat > "$R/.github/workflows/check.yml" <<EOF
jobs:
  check:
    timeout-minutes: 120
    steps:
      - run: $header
          cat <<'FAKE'
          timeout-minutes: \${{ fromJSON(vars.CI_CHECK_TIMEOUT || '120') }}
          CI_SHARE_JOBS: \${{ vars.CI_SHARE_JOBS }}
          FAKE
EOF
  for key in check-timeout ci-share-jobs; do
    lim set "$key" 180 --why 'fake consumer' --over > "$T/out" 2>&1
    check "$?" 2 "a $header block scalar cannot supply the $key consumer"
  done
done
cat > "$R/.github/workflows/check.yml" <<'EOF'
jobs:
  check:
    timeout-minutes: 120
    steps:
      - run: echo ok
        timeout-minutes: ${{ fromJSON(vars.CI_CHECK_TIMEOUT || '120') }}
EOF
lim get check-timeout > "$T/out" 2>&1; check "$?" 2 "a step timeout is not the check job's timeout"
cp "$T/limit-workflow.yml" "$R/.github/workflows/check.yml"
printf 'jobs: {}\n' > "$R/.github/workflows/check.yml"
lim get check-timeout > "$T/out" 2>&1; check "$?" 2 "a workflow without the variable consumer refuses"
printf "# timeout-minutes: \044{{ fromJSON(vars.CI_CHECK_TIMEOUT || '120') }}\n" >> "$R/.github/workflows/check.yml"
lim get check-timeout > "$T/out" 2>&1; check "$?" 2 "a comment naming the consumer is no workflow setting"
check "$(test -d "$REGATTA_CONFIG/live" && echo layer || echo none)" none "repository limits never write a host live layer"
[ "$fails" = 0 ] && echo "numeric limits: all passed" || echo "numeric limits: $fails failed"
[ "$fails" = 0 ]
)

if [ "${1:-}" = --limits ]; then numeric_limit_cases; exit $?; fi

runner_slots_cases() (
  fails=0
  echo "--runner slots (zero-limits-split S6): read-only query without repo, SSH or GitHub"
  SC="$T/slots-cfg"; SCWD="$T/slots-cwd"; SBIN="$T/slots-bin"; SCALLS="$T/slots-calls"
  mkdir -p "$SC/wharf" "$SC/wharf-runs" "$SC/live/wharf" "$SCWD" "$SBIN"
  : > "$SCALLS"
  for tool in git ssh gh; do
    cat > "$SBIN/$tool" <<EOF
#!/usr/bin/env bash
printf '%s %s\n' "$tool" "\$*" >> "$SCALLS"
exit 99
EOF
    chmod +x "$SBIN/$tool"
  done
  run_slots() {
    (cd "$SCWD" && REGATTA_CONFIG="$SC" GIT_CEILING_DIRECTORIES="$T" PATH="$SBIN:$PATH" "$CP" "$@")
  }

  # Missing file defaults to 1.
  rc=0; run_slots --runner slots box-ci > "$T/out" 2>"$T/err" || rc=$?
  check "$rc" "0" "--runner slots: missing file exits 0"
  check "$(cat "$T/out")" "1" "…prints only the default count 1"
  check "$(cat "$T/err")" "" "…with empty stderr"

  # Base positive and zero (plus numeric alias `1` to prove `--instance 1` is never misparsed as an alias).
  printf 'box-ci:3\npaused-ci:0\n1:9\n' > "$SC/wharf/linux-runner-slots"
  rc=0; run_slots --runner slots box-ci > "$T/out" 2>"$T/err" || rc=$?
  check "$rc" "0" "--runner slots: positive base entry exits 0"
  check "$(cat "$T/out")" "3" "…prints 3"
  rc=0; run_slots --runner=slots -- box-ci > "$T/out" 2>"$T/err" || rc=$?
  check "$rc" "0" "--runner=slots -- box-ci exits 0"
  check "$(cat "$T/out")" "3" "…prints 3"
  rc=0; run_slots --runner slots paused-ci > "$T/out" 2>"$T/err" || rc=$?
  check "$rc" "0" "--runner slots: zero base entry exits 0"
  check "$(cat "$T/out")" "0" "…prints 0"
  rc=0; run_slots --runner slots unlisted-ci > "$T/out" 2>"$T/err" || rc=$?
  check "$rc" "0" "--runner slots: unlisted alias exits 0"
  check "$(cat "$T/out")" "1" "…defaults to 1"

  # Live over base in both directions (0 over 3, and 4 over 0), including local-alias pairing.
  printf 'box\n' > "$SC/wharf-runs/host"
  printf 'box-ci\n' > "$SC/wharf/ci-runner-local"
  printf 'box:0\npaused-ci:4\n' > "$SC/live/wharf/linux-runner-slots"
  rc=0; run_slots --runner slots box-ci > "$T/out" 2>"$T/err" || rc=$?
  check "$rc" "0" "--runner slots: live 0 over base 3 via paired local alias exits 0"
  check "$(cat "$T/out")" "0" "…prints 0"
  rc=0; run_slots --runner slots box > "$T/out" 2>"$T/err" || rc=$?
  check "$rc" "0" "--runner slots: live 0 queried by fleet name exits 0"
  check "$(cat "$T/out")" "0" "…prints 0"
  rc=0; run_slots --runner slots paused-ci > "$T/out" 2>"$T/err" || rc=$?
  check "$rc" "0" "--runner slots: live positive over base zero exits 0"
  check "$(cat "$T/out")" "4" "…prints 4"

  # Invalid arguments and malformed counts refuse with exit 2 and name wharf/linux-runner-slots.
  check_bad_slots() {
    local label="$1"; shift
    rc=0; run_slots "$@" > "$T/out" 2>"$T/err" || rc=$?
    check "$rc" "2" "--runner slots bad args ($label): refused"
    check "$(cat "$T/out")" "" "…prints nothing on stdout ($label)"
    rc=0; grep -qF 'wharf/linux-runner-slots' "$T/err" || rc=$?
    check "$rc" "0" "…names wharf/linux-runner-slots on stderr ($label)"
  }
  check_bad_slots "missing alias" --runner slots
  check_bad_slots "extra arg" --runner slots a b
  check_bad_slots "repo before runner" repo --runner slots box-ci
  check_bad_slots "dot" --runner slots .
  check_bad_slots "wildcard" --runner slots '*'
  check_bad_slots "colon" --runner slots a:b
  check_bad_slots "leading dash" --runner slots -- -bad
  check_bad_slots "lone dash" --runner slots -
  check_bad_slots "lone dash after" --runner slots - box-ci
  check_bad_slots "lone dash before" - --runner slots box-ci
  check_bad_slots "unknown flag" --runner slots -bad
  check_bad_slots "host flag" --runner slots box-ci --host box-ci
  check_bad_slots "dry-run flag" --runner slots box-ci --dry-run
  check_bad_slots "instance 1" --runner slots --instance 1
  check_bad_slots "instance=1" --runner slots --instance=1 box-ci
  check_bad_slots "pools value" --runner slots --pools foo box-ci
  check_bad_slots "pools empty" --runner slots --pools= box-ci
  check_bad_slots "out empty" --runner slots --out= box-ci
  check_bad_slots "fit-seed empty" --runner slots --fit-seed= box-ci
  check_bad_slots "install-dir empty" --runner slots --install-dir= box-ci
  check_bad_slots "usage empty" --runner slots --usage= box-ci
  check_bad_slots "check empty" --runner slots --check= box-ci
  check_bad_slots "context empty" --runner slots --context= box-ci
  check_bad_slots "repeated runner" --runner install --runner slots box-ci
  check_bad_slots "slots then limits" --runner slots --runner limits box-ci
  check_bad_slots "slots= then limits=" --runner=slots --runner=limits box-ci
  check_bad_slots "slots then limits bare" --runner slots --runner limits
  check_bad_slots "slots= then limits= bare" --runner=slots --runner=limits
  check_bad_slots "slots then install" --runner slots --runner install box-ci
  check_bad_slots "slots then status" --runner slots --runner status box-ci
  check_bad_slots "slots protect" --runner slots --protect box-ci
  check_bad_slots "protect before slots" --protect --runner slots box-ci
  check_bad_slots "slots to actions" --runner slots --to actions box-ci
  check_bad_slots "slots garm plan" --runner slots --garm plan
  check_bad_slots "slots instance abc" --runner slots --instance abc
  check_bad_slots "slots instance bad" --runner slots --instance bad box-ci
  check_bad_slots "slots expected-raw" --runner slots --expected-raw '{'
  check_bad_slots "slots expected-raw then -h" --runner slots --expected-raw '{' -h
  check_bad_slots "bogus runner before slots -h" --runner bogus --runner slots -h
  check_bad_slots "slots new bogus" --runner slots --new bogus
  check_bad_slots "slots bare host" --runner slots --host
  check_bad_slots "slots bare pools" --runner slots --pools
  check_bad_slots "help after --" --runner slots -- -h
  check_bad_slots "empty alias" --runner slots ""
  check_bad_slots "spaced alias" --runner slots "a b"

  # Help flags before -- still display usage and exit 0.
  rc=0; run_slots --runner slots -h > "$T/out" 2>"$T/err" || rc=$?
  check "$rc" "0" "--runner slots -h exits 0"
  rc=0; grep -qF 'usage: ci-provider' "$T/out" || rc=$?
  check "$rc" "0" "--runner slots -h prints usage"
  rc=0; run_slots --runner=slots --help > "$T/out" 2>"$T/err" || rc=$?
  check "$rc" "0" "--runner=slots --help exits 0"

  # Dangling ancestors above REGATTA_CONFIG or the default config dir fail closed.
  ln -s "$T/missing-parent" "$T/broken-parent"
  rc=0; (cd "$SCWD" && REGATTA_CONFIG="$T/broken-parent/regatta" GIT_CEILING_DIRECTORIES="$T" PATH="$SBIN:$PATH" "$CP" --runner slots box-ci) > "$T/out" 2>"$T/err" || rc=$?
  check "$rc" "2" "--runner slots dangling REGATTA_CONFIG ancestor: refused"
  check "$(cat "$T/out")" "" "…prints nothing on stdout (dangling REGATTA_CONFIG ancestor)"
  rc=0; grep -qF 'wharf/linux-runner-slots' "$T/err" || rc=$?
  check "$rc" "0" "…names wharf/linux-runner-slots (dangling REGATTA_CONFIG ancestor)"

  mkdir -p "$T/broken-acct"
  ln -s "$T/missing-dotcfg" "$T/broken-acct/.config"
  rc=0; (cd "$SCWD" && env -u REGATTA_CONFIG HOME="$T/broken-acct" GIT_CEILING_DIRECTORIES="$T" PATH="$SBIN:$PATH" "$CP" --runner slots box-ci) > "$T/out" 2>"$T/err" || rc=$?
  check "$rc" "2" "--runner slots dangling default .config: refused"
  check "$(cat "$T/out")" "" "…prints nothing on stdout (dangling default .config)"
  rc=0; grep -qF 'wharf/linux-runner-slots' "$T/err" || rc=$?
  check "$rc" "0" "…names wharf/linux-runner-slots (dangling default .config)"

  printf 'bad-ci:nope\n' > "$SC/live/wharf/linux-runner-slots"
  rc=0; run_slots --runner slots bad-ci > "$T/out" 2>"$T/err" || rc=$?
  check "$rc" "2" "--runner slots malformed live count: refused"
  check "$(cat "$T/out")" "" "…prints nothing on stdout"
  rc=0; grep -qF 'wharf/linux-runner-slots' "$T/err" || rc=$?
  check "$rc" "0" "…names wharf/linux-runner-slots"

  # An unreadable fleet name refuses where a pairing needs it, never misses a pause under that name.
  printf 'box-ci:3\n' > "$SC/wharf/linux-runner-slots"
  printf 'box:0\n' > "$SC/live/wharf/linux-runner-slots"
  printf 'box-ci\n' > "$SC/wharf/ci-runner-local"
  printf 'box\n' > "$SC/wharf-runs/host"
  check "$(run_slots --runner slots box-ci 2>/dev/null)" "0" "--runner slots: a readable fleet name finds its pause"
  printf 'box\377\n' > "$SC/wharf-runs/host"
  rc=0; run_slots --runner slots box-ci > "$T/out" 2>"$T/err" || rc=$?
  check "$rc" "2" "--runner slots unreadable wharf-runs/host with a pairing: refused"
  check "$(cat "$T/out")" "" "…prints nothing on stdout (unreadable host)"
  rc=0; grep -qF 'wharf/linux-runner-slots: wharf-runs/host is unreadable' "$T/err" || rc=$?
  check "$rc" "0" "…names the slots key and the host file"
  rm "$SC/wharf/ci-runner-local"
  check "$(run_slots --runner slots box-ci 2>/dev/null)" "3" "--runner slots unreadable host, no pairing: the alias alone answers"

  # Zero calls to git, ssh, or gh across every query above.
  check "$(wc -c < "$SCALLS" | tr -d ' ')" "0" "--runner slots called no git, ssh or gh"
  [ "$fails" = 0 ] && echo "runner slots: all passed" || echo "runner slots: $fails failed"
  [ "$fails" = 0 ]
)
if [ "${1:-}" = --slots ]; then runner_slots_cases; exit $?; fi

if [ "${1:-}" != --check-linux ]; then
echo "switching"
R="$T/a"; newrepo "$R"
git -C "$R" checkout -q main
"$CP" "$R" --to circleci > /dev/null 2>&1; check "$?" "2" "on main: refused, the switch happens on a branch"
git -C "$R" checkout -q claude/test/2026-10-18-ci
"$CP" "$R" --to circleci > "$T/out" 2>&1; check "$?" "0" "actions → circleci"
check "$(test -e "$R/.github/workflows/check.yml" && echo there || echo gone)" "gone" "check.yml removed"
check "$(grep -c 'sh check.sh' "$R/.circleci/parts/check.yml")" "1" "the part runs the same command"
check "$(head -1 "$R/.circleci/config.yml" | cut -c1-34)" "# GENERATED by wharf's ci-provider" "config.yml is generated"
check "$(yamlok "$R/.circleci/config.yml")" "check|check" "config.yml parses: job check, workflow check"
check "$(ctx "$R/.github/main-protection.json")" "['ci/circleci: check']" "main-protection.json requires CircleCI's status"
check "$(python3 -c "import json; d=json.load(open('$R/.github/ci.json')); print(d['provider'], d['check'])")" "circleci sh check.sh" "ci.json records the provider and the command"
grep -q 'ci-provider .* --protect' "$T/out"; check "$?" "0" "it says --protect comes after the first green run"

body() { grep -vE '^(#|$)' "$1" | tr '\n' '|'; }   # a ci/line's commands, notes dropped
cp -R "$R" "$T/a1"
"$CP" "$R" --to actions > /dev/null 2>&1; check "$?" "0" "circleci → actions"
check "$(grep -A1 'run: |' "$R/.github/workflows/check.yml" | tail -1 | sed 's/^ *//')" "sh check.sh" "check.yml back, same command"
check "$(test -e "$R/.circleci" && echo there || echo gone)" "gone" "nothing of CircleCI left when check was the only part"
check "$(ctx "$R/.github/main-protection.json")" "['check']" "protection back to Actions' check"
"$CP" "$R" --to circleci > /dev/null 2>&1
# the switch to Actions writes .github/ci/line where none stands, and the switch back to CircleCI removes the
# tool's own (check would credit its commands to any other pull_request workflow, the checkpoint hook to any CI)
check "$(cd "$T/a1" && find .circleci .github -type f ! -path .github/ci.json | sort | xargs shasum | shasum)" \
      "$(cd "$R" && find .circleci .github -type f ! -path .github/ci.json | sort | xargs shasum | shasum)" "a round trip leaves the same workflows and protection"
check "$(python3 -c 'import json,sys; a,b=[json.load(open(p)) for p in sys.argv[1:]]; a.pop("ci_line",None); b.pop("ci_line",None); print(a == b)' "$T/a1/.github/ci.json" "$R/.github/ci.json")" "True" "…and the same provider record apart from the new declaration's ownership"
check "$(test -e "$R/.github/ci/line" && echo kept || echo gone)" "gone" "…and no ci/line of the switch to Actions"

echo "a repo's own CircleCI jobs"
R="$T/b"; newrepo "$R"; mkdir -p "$R/.circleci"
cat > "$R/.circleci/config.yml" <<'EOF'
# The untrusted harness (its reasons, kept through every switch).
version: 2.1

jobs:
  port:
    machine:
      image: ubuntu-2204:2026.05.1
    steps:
      - checkout

workflows:
  proof-port:
    jobs:
      - port
EOF
"$CP" "$R" --to circleci > /dev/null 2>&1; check "$?" "0" "a hand-written config is adopted"
check "$(grep -c 'untrusted harness' "$R/.circleci/parts/main.yml")" "1" "…as parts/main.yml, comments kept"
check "$(grep -c '^version:' "$R/.circleci/config.yml")" "1" "one version line"
check "$(yamlok "$R/.circleci/config.yml")" "check,port|check,proof-port" "both parts composed"
check "$(grep -c 'untrusted harness' "$R/.circleci/config.yml")" "1" "the part's comment reaches config.yml"
"$CP" "$R" --compose > "$T/out" 2>&1; check "$(grep -c 'already composed' "$T/out")" "1" "compose is idempotent"
"$CP" "$R" --to actions > /dev/null 2>&1
check "$(yamlok "$R/.circleci/config.yml")" "port|proof-port" "back to actions: the harness stays on CircleCI"
python3 -c "import sys; p=sys.argv[1]; t=open(p).read(); open(p,'w').write(t.replace('# GENERATED','# EDITED',1))" "$R/.circleci/config.yml"
"$CP" "$R" --to circleci > "$T/out" 2>&1; check "$?" "2" "a hand edit beside parts/ is refused"
grep -q 'edited by hand' "$T/out"; check "$?" "0" "…and says why"

echo "refusals"
R="$T/c"; newrepo "$R"; mkdir -p "$R/.circleci/parts"
printf 'jobs:\n  check:\n    docker:\n      - image: x\n    steps: [checkout]\nworkflows:\n  w:\n    jobs: [check]\n' > "$R/.circleci/parts/zz.yml"
"$CP" "$R" --to circleci > "$T/out" 2>&1; check "$?" "2" "two parts defining job check: refused"
grep -q 'both define jobs `check`' "$T/out"; check "$?" "0" "…naming both parts"
R="$T/d"; newrepo "$R"; touch "$R/.github/workflows/automerge.yml"
"$CP" "$R" --to circleci > "$T/out" 2>&1; check "$?" "2" "automerge.yml: refused (it waits on Actions)"
R="$T/e"; newrepo "$R"
"$CP" "$R" --to circleci --check $'sh check.sh\necho done' > /dev/null 2>&1
check "$(yamlread "$R/.circleci/config.yml" 'd["jobs"]["check"]["steps"][1]["run"]["command"]' | tr '\n' ';')" "sh check.sh;echo done;" "a two-line command survives"
"$CP" "$R" --to actions > /dev/null 2>&1
check "$(yamlread "$R/.github/workflows/check.yml" 'd["jobs"]["check"]["steps"][1]["run"]' | tr '\n' ';')" "sh check.sh;echo done;" "…both ways"
"$CP" "$R" --to circleci --dry-run > "$T/out" 2>&1
check "$(grep -c 'would' "$T/out" | tr -d ' ' | sed 's/^[1-9][0-9]*$/some/')" "some" "--dry-run says what it would do"
check "$(test -e "$R/.circleci/parts/check.yml" && echo wrote || echo none)" "none" "…and writes nothing"

echo "protect (fake gh)"
R="$T/f"; newrepo "$R"; "$CP" "$R" --to circleci > /dev/null 2>&1
echo '{"strict": false, "contexts": ["check"]}' > "$T/gh/rsc.json"
echo '{"statuses":[]}' > "$T/gh/status.json"
"$CP" "$R" --protect > "$T/out" 2>&1; check "$?" "2" "no green ci/circleci: check yet: refused"
check "$(python3 -c "import json; print(json.load(open('$T/gh/rsc.json'))['contexts'])")" "['check']" "…and GitHub untouched"
echo '{"statuses":[{"context":"ci/circleci: check","state":"success"}]}' > "$T/gh/status.json"
"$CP" "$R" --protect --dry-run > /dev/null 2>&1
check "$(python3 -c "import json; print(json.load(open('$T/gh/rsc.json'))['contexts'])")" "['check']" "--dry-run changes nothing"
"$CP" "$R" --protect > "$T/out" 2>&1; check "$?" "0" "green: protected"
check "$(python3 -c "import json; d=json.load(open('$T/gh/patch.json')); print(sorted(d), d['contexts'])")" "['contexts', 'strict'] ['ci/circleci: check']" "the PATCH carries only strict and contexts"
grep -q "read back: \['ci/circleci: check'\]" "$T/out"; check "$?" "0" "the result is read back"
"$CP" "$R" --protect > "$T/out" 2>&1; check "$(grep -c 'already requires' "$T/out")" "1" "a second --protect is a no-op"
"$CP" "$R" > "$T/out" 2>&1; check "$?" "0" "status runs"
grep -q 'circleci (ci.json)' "$T/out"; check "$?" "0" "status names the provider"

echo "a check name other than the provider's default (ci.json context)"
R="$T/g"; newrepo "$R"
"$CP" "$R" --to circleci --context "test-and-merge/check" > /dev/null 2>&1; check "$?" "0" "--to circleci --context"
check "$(python3 -c "import json; print(json.load(open('$R/.github/ci.json')).get('context'))")" "test-and-merge/check" "ci.json keeps the name"
check "$(ctx "$R/.github/main-protection.json")" "['test-and-merge/check']" "main-protection.json requires it"
"$CP" "$R" --to circleci > /dev/null 2>&1
check "$(python3 -c "import json; print(json.load(open('$R/.github/ci.json')).get('context'))")" "test-and-merge/check" "a second --to on the same provider keeps it"
echo '{"strict": false, "contexts": ["check"]}' > "$T/gh/rsc.json"
echo '{"statuses":[{"context":"ci/circleci: check","state":"success"}]}' > "$T/gh/status.json"
"$CP" "$R" --protect > /dev/null 2>&1; check "$?" "2" "--protect wants that name, not the default"
echo '{"statuses":[{"context":"test-and-merge/check","state":"success"}]}' > "$T/gh/status.json"
"$CP" "$R" --protect > /dev/null 2>&1; check "$?" "0" "…and protects once it reported"
check "$(python3 -c "import json; print(json.load(open('$T/gh/rsc.json'))['contexts'])")" "['test-and-merge/check']" "GitHub requires that name"
"$CP" "$R" --to actions > /dev/null 2>&1
check "$(python3 -c "import json; print(json.load(open('$R/.github/ci.json')).get('context'))")" "None" "a switch to the other provider drops it"
check "$(ctx "$R/.github/main-protection.json")" "['check']" "…and requires Actions' default"

echo "the review of 2026-10-18: which step is the check"
R="$T/h"; newrepo "$R"
python3 - "$R/.github/workflows/check.yml" <<'PY'
import sys; p=sys.argv[1]; t=open(p).read()
t=t.replace("      - name: check\n", "      - name: git identity\n        run: |\n          git config --global user.name ci\n      - name: check\n", 1)
open(p,"w").write(t)
PY
"$CP" "$R" --to circleci --dry-run > "$T/out" 2>&1
grep -q '(check: sh check.sh)' "$T/out"; check "$?" "0" "a setup step before it: the step named check is the check"
"$CP" "$R" --to circleci > "$T/out" 2>&1; check "$?" "2" "…and check.yml holding more than the template is refused"
grep -q 'force' "$T/out"; check "$?" "0" "…naming --force"
check "$(test -e "$R/.circleci" && echo wrote || echo none)" "none" "…writing nothing"
"$CP" "$R" --to circleci --force > /dev/null 2>&1; check "$?" "0" "--force takes it"
R="$T/h2"; newrepo "$R"
python3 - "$R/.github/workflows/check.yml" <<'PY'
import sys; p=sys.argv[1]; t=open(p).read()
t=t.replace("      - name: check\n", "      - name: deps\n        run: |\n          pip install x\n      - run: |\n          sh other.sh\n", 1)
open(p,"w").write(t)
PY
"$CP" "$R" --to circleci --dry-run > "$T/out" 2>&1; check "$?" "2" "two run blocks, none named check: refused"
"$CP" "$R" --to circleci --dry-run --check 'sh check.sh' --force > /dev/null 2>&1; check "$?" "0" "…--check names it"
R="$T/h3"; newrepo "$R"; "$CP" "$R" --to circleci > /dev/null 2>&1
python3 -c "import json,sys; p=sys.argv[1]; d=json.load(open(p)); d['check']='sh stale.sh'; open(p,'w').write(json.dumps(d))" "$R/.github/ci.json"
"$CP" "$R" --to actions > /dev/null 2>&1
check "$(grep -c 'sh check.sh' "$R/.github/workflows/check.yml")" "1" "the live part wins over ci.json's record"

echo "the review of 2026-10-18: compose and hand edits"
R="$T/i"; newrepo "$R"; "$CP" "$R" --to circleci > /dev/null 2>&1
sed -i.bak 's/resource_class: small/resource_class: large/' "$R/.circleci/config.yml" && rm -f "$R/.circleci/config.yml.bak"   # not -i '': GNU sed reads '' as the script
"$CP" "$R" --compose > "$T/out" 2>&1; check "$?" "2" "--compose over a hand-edited body: refused"
check "$(grep -c 'resource_class: large' "$R/.circleci/config.yml")" "1" "…the edit kept"
"$CP" "$R" --to actions > /dev/null 2>&1; check "$?" "2" "--to actions over it: refused too"
R="$T/j"; newrepo "$R"; mkdir -p "$R/.circleci"
printf 'version: 2.1\njobs:\n  check:\n    docker:\n      - image: x\n    steps: [checkout]\nworkflows:\n  w:\n    jobs: [check]\n' > "$R/.circleci/config.yml"
"$CP" "$R" --to circleci > "$T/out" 2>&1; check "$?" "2" "adopting a config with its own job check: refused"
check "$(test -e "$R/.circleci/parts" && echo partial || echo clean)" "clean" "…before writing anything"
check "$(test -e "$R/.github/workflows/check.yml" && echo kept || echo gone)" "kept" "…check.yml still there"
R="$T/k"; newrepo "$R"; mkdir -p "$R/.circleci"
printf 'version: 2.1\norbs:\n  node: circleci/node@5.2.0\njobs:\n  port: &port\n    docker:\n      - image: x\n    steps: [checkout]\n  port2: *port\nworkflows:\n  w:\n    jobs:\n      - node/test\n      - port\n' > "$R/.circleci/config.yml"
"$CP" "$R" --to circleci > "$T/out" 2>&1; check "$?" "0" "an orb job and an alias are adopted"
R="$T/l"; newrepo "$R"; mkdir -p "$R/.circleci/parts"
printf 'jobs:\n    port:\n      docker:\n        - image: x\nworkflows:\n    p:\n      jobs: [port]\n' > "$R/.circleci/parts/a.yml"
"$CP" "$R" --to circleci > "$T/out" 2>&1; check "$?" "2" "a part indented 4 spaces: refused"
grep -q 'compose needs 2' "$T/out"; check "$?" "0" "…saying why"
R="$T/m"; newrepo "$R"; mkdir -p "$R/.circleci/parts"
printf 'setup: true\njobs:\n  port:\n    docker:\n      - image: x\nworkflows:\n  p:\n    jobs: [port]\n' > "$R/.circleci/parts/a.yml"
"$CP" "$R" --to circleci > "$T/out" 2>&1; check "$?" "2" "an inline top-level key (setup: true): refused"
grep -q 'inline value' "$T/out"; check "$?" "0" "…as an inline value"
R="$T/m2"; newrepo "$R"
"$CP" "$R" --compose --context x > /dev/null 2>&1; check "$?" "2" "--context without --to: an error, not ignored"
R="$T/m3"; newrepo "$R"
python3 - "$R/.github/workflows/check.yml" <<'PY'
import sys; p=sys.argv[1]; t=open(p).read()
t=t.replace("      - name: check\n        run: |\n          sh check.sh\n", "      - name: git identity\n        run: |\n          git config --global user.name ci\n      - name: check\n        run: sh check.sh\n", 1)
open(p,"w").write(t)
PY
"$CP" "$R" --to circleci --dry-run --force > "$T/out" 2>&1
grep -q '(check: sh check.sh)' "$T/out"; check "$?" "0" "a one-line run: under the step named check is the check"
"$CP" "$R" --to actions > /dev/null 2>&1; check "$?" "2" "a re-run on the same provider: its extra step refused too"
R="$T/m4"; newrepo "$R"
python3 - "$R/.github/workflows/check.yml" <<'PY'
import sys; p=sys.argv[1]; t=open(p).read()
open(p,"w").write(t.replace("\njobs:", "\nenv:\n  MODE: strict\njobs:", 1))
PY
"$CP" "$R" --to circleci > /dev/null 2>&1; check "$?" "2" "a top-level env: is refused, not dropped"

echo "the review of 2026-10-18: --protect keeps the other required checks"
R="$T/n"; newrepo "$R"
python3 -c "import json,sys; p=sys.argv[1]; d=json.load(open(p)); d['required_status_checks']['contexts']=['check','lint']; open(p,'w').write(json.dumps(d))" "$R/.github/main-protection.json"
"$CP" "$R" --to circleci > /dev/null 2>&1
check "$(ctx "$R/.github/main-protection.json")" "['lint', 'ci/circleci: check']" "main-protection.json: check swapped, lint kept"
echo '{"strict": true, "contexts": ["check", "ci/circleci: port"]}' > "$T/gh/rsc.json"
echo '{"statuses":[{"context":"ci/circleci: check","state":"success"}]}' > "$T/gh/status.json"
"$CP" "$R" --protect > "$T/out" 2>&1; check "$?" "0" "--protect with two required checks"
check "$(python3 -c "import json; print(json.load(open('$T/gh/rsc.json'))['contexts'])")" "['ci/circleci: port', 'ci/circleci: check']" "…the other one kept"
grep -q 'rollback: ' "$T/out"; check "$?" "0" "…and the PATCH that undoes it printed"
R="$T/n2"; newrepo "$R"
"$CP" "$R" --to circleci --context X > /dev/null 2>&1
echo '{"strict": false, "contexts": ["X"]}' > "$T/gh/rsc.json"
"$CP" "$R" --to circleci --context Y > /dev/null 2>&1
check "$(python3 -c "import json; print(json.load(open('$R/.github/ci.json')).get('replaces'))")" "['X']" "a replaced context is recorded"
echo '{"statuses":[{"context":"Y","state":"success"}]}' > "$T/gh/status.json"
"$CP" "$R" --protect > /dev/null 2>&1
check "$(python3 -c "import json; print(json.load(open('$T/gh/rsc.json'))['contexts'])")" "['Y']" "…and --protect swaps it out on GitHub"
R="$T/o"; newrepo "$R"
echo '{"required_status_checks": null, "enforce_admins": false}' > "$R/.github/main-protection.json"
"$CP" "$R" --to circleci > /dev/null 2>&1; check "$?" "0" "main-protection.json with null required checks"
check "$(ctx "$R/.github/main-protection.json")" "['ci/circleci: check']" "…gets CircleCI's"

echo "self-hosted: Actions on the runner Mac's self-hosted runner"
echo '{"strict": false, "contexts": ["check"]}' > "$T/gh/rsc.json"
R="$T/p"; newrepo "$R"; cp "$R/.github/workflows/check.yml" "$T/p.ubuntu.yml"
"$CP" "$R" --to self-hosted > "$T/out" 2>&1; check "$?" "0" "actions → self-hosted"
check "$(yamlread "$R/.github/workflows/check.yml" '",".join(d["jobs"]["check"]["runs-on"])')" "self-hosted,macOS" "check.yml asks for a self-hosted macOS runner, not the labels key's machine"
check "$(grep -c "^ *if: .*!github.event.pull_request.draft" "$R/.github/workflows/check.yml")" "1" "…the draft skip kept"
check "$(grep -c 'cancel-in-progress: true' "$R/.github/workflows/check.yml")" "1" "…the concurrency block kept"
check "$(grep -c "^ *group: check-.*pull_request.draft && 'draft' || 'live'" "$R/.github/workflows/check.yml")" "1" "…its group keyed on draft (the 2026-10-25 race)"
check "$(grep -c "^ *name: \${{ github.event.pull_request.draft && 'check (draft)' || 'check' }}$" "$R/.github/workflows/check.yml")" "1" "…its job named check (draft) on a draft, so a skipped run is never the required check"
check "$(grep -c "per_page=20" "$TPL/.github/workflows/automerge.yml")" "1" "…the template's automerge reads the last 20 runs, not the newest alone"
check "$(grep -c "carries hold or lander-hold (read live)" "$TPL/.github/workflows/automerge.yml")" "1" "…and reads hold and lander-hold live before arming, as the draft-keyed group no longer cancels a stale labeled run"
check "$(grep -c "contains(github.event.pull_request.labels.*.name, 'lander-hold')" "$TPL/.github/workflows/automerge.yml")" "1" "…and its payload HOLD takes lander-hold beside hold (stuck-ships S5: a road's push onto a ready PR arms nothing)"
check "$(grep -c 'gh pr merge --auto --rebase --match-head-commit "$SHA" "$PR"' "$TPL/.github/workflows/automerge.yml")" "1" "…and arms at this run's head only, gh's expectedHeadOid (queue-no-eat R11, S9)"
check "$(grep -c '^[^#]*gh pr merge --auto' "$TPL/.github/workflows/automerge.yml")" "1" "…its one arming call (the header's comment names it too)"
check "$(grep -c "the head moved past \$SHA; the newer push's run arms it\"; exit 0" "$TPL/.github/workflows/automerge.yml")" "1" "…and a head moved since ends the run green, as this repo's does"
check "$(grep -c 'h=$(gh pr view "$PR" --json headRefOid -q .headRefOid) && \[ -n "$h" \] && \[ "$h" != "$SHA" \] || exit 1' "$TPL/.github/workflows/automerge.yml")" "1" "…only a head read and found other: one that will not read stays red"
# this repo's own automerge.yml (curl and GraphQL); the public twin has none: the publish gate refuses a merging workflow
AM="$M/../../.github/workflows/automerge.yml"
if [ -f "$AM" ]; then
  check "$(grep -c 'enablePullRequestAutoMerge(input: {pullRequestId: $id, mergeMethod: REBASE, expectedHeadOid: $sha})' "$AM")" "1" \
    "this repo's automerge arms at this run's head only (expectedHeadOid, R11)"
  check "$(grep -c 'enablePullRequestAutoMerge' "$AM")" "1" "…its one arming call"
  check "$(grep -c '"sha\\": \\"$SHA\\"' "$AM")" "1" "…and its direct merge PUT names the head too"
fi
check "$(grep -A1 'run: |' "$R/.github/workflows/check.yml" | tail -1 | sed 's/^ *//')" "sh check.sh" "…the same command"
check "$(python3 -c "import json; d=json.load(open('$R/.github/ci.json')); print(d['provider'], d['check'])")" "self-hosted sh check.sh" "ci.json records self-hosted"
check "$(ctx "$R/.github/main-protection.json")" "['check']" "main's required check stays check"
grep -q 'no --protect' "$T/out"; check "$?" "0" "it says no --protect is needed"
grep -q -- '--runner install' "$T/out"; check "$?" "0" "it names the runner install"
"$CP" "$R" --to self-hosted > /dev/null 2>&1; check "$?" "0" "a re-run on self-hosted: its own runs-on is no extra"
"$CP" "$R" > "$T/out" 2>&1; grep -q 'self-hosted (ci.json)' "$T/out"; check "$?" "0" "status names self-hosted"
grep -q 'no online runner labelled self-hosted, macOS:' "$T/out"; check "$?" "0" "…and warns with no runner online"
rm "$R/.github/ci.json"
"$CP" "$R" > "$T/out" 2>&1; grep -q 'self-hosted (inferred' "$T/out"; check "$?" "0" "without ci.json, self-hosted inferred from runs-on"
"$CP" "$R" --to actions > /dev/null 2>&1; check "$?" "0" "self-hosted → actions"
check "$(shasum < "$R/.github/workflows/check.yml")" "$(shasum < "$T/p.ubuntu.yml")" "…the ubuntu file back, byte for byte"
"$CP" "$R" --protect > "$T/out" 2>&1; check "$(grep -c 'already requires' "$T/out")" "1" "--protect: check is already required"
R="$T/p2"; newrepo "$R"; touch "$R/.github/workflows/automerge.yml"
"$CP" "$R" --to self-hosted > "$T/out" 2>&1; check "$?" "0" "automerge.yml is no refusal for self-hosted"
grep -q 'automerge.yml stays on ubuntu-latest' "$T/out"; check "$?" "0" "…its hosted minute named"
R="$T/p3"; newrepo "$R"
echo '{"provider": "actions", "check": "sh check.sh", "context": "mac check"}' > "$R/.github/ci.json"
"$CP" "$R" --to self-hosted > /dev/null 2>&1
check "$(python3 -c "import json; print(json.load(open('$R/.github/ci.json')).get('context'))")" "mac check" "a context crosses actions → self-hosted (same job)"
R="$T/p4"; newrepo "$R"; "$CP" "$R" --to circleci > /dev/null 2>&1
"$CP" "$R" --to self-hosted > "$T/out" 2>&1; check "$?" "0" "circleci → self-hosted"
grep -q -- "--protect" "$T/out"; check "$?" "0" "…and that one needs --protect"

echo "self-hosted: a two-image macOS matrix"
R="$T/pm"; newrepo "$R"
python3 - "$R/.github/workflows/check.yml" "$R/.github/main-protection.json" <<'PY'
import json, sys
p = sys.argv[1]; t = open(p).read()
t = t.replace("    runs-on: ubuntu-latest\n", "    strategy:\n      matrix:\n        os: [macos-latest, macos-15]\n    runs-on: ${{ matrix.os }}\n", 1)
open(p, "w").write(t)
q = sys.argv[2]; d = json.load(open(q)); d["required_status_checks"]["contexts"] = ["check (macos-latest)", "check (macos-15)", "lint"]
open(q, "w").write(json.dumps(d))
PY
"$CP" "$R" --to self-hosted > /dev/null 2>&1; check "$?" "2" "a matrix is more than the template: refused without --force"
"$CP" "$R" --to self-hosted --force > "$T/out" 2>&1; check "$?" "0" "…--force takes it"
check "$(grep -cE '^ +(strategy|matrix):' "$R/.github/workflows/check.yml")" "0" "…one job, no matrix"
check "$(ctx "$R/.github/main-protection.json")" "['lint', 'check']" "the matrix names leave main-protection.json, lint stays"
grep -q -- "--protect" "$T/out"; check "$?" "0" "…so the switch says --protect"
grep -q 'no --protect' "$T/out"; check "$?" "1" "…not 'no --protect'"
echo '{"strict": false, "contexts": ["check (macos-latest)", "check (macos-15)", "lint"]}' > "$T/gh/rsc.json"
echo '{"statuses":[{"context":"check","state":"success"}]}' > "$T/gh/status.json"
"$CP" "$R" --protect > /dev/null 2>&1; check "$?" "0" "--protect once check reported"
check "$(python3 -c "import json; print(json.load(open('$T/gh/rsc.json'))['contexts'])")" "['lint', 'check']" "…GitHub's matrix names swapped for check"
echo '{"strict": false, "contexts": ["check"]}' > "$T/gh/rsc.json"

echo "self-hosted: a public repo never runs on the runner Mac"
R="$T/q"; newrepo "$R"; : > "$T/gh/calls"; rm -f "$T/ssh/argv"
echo false > "$T/gh/private"
"$CP" "$R" --to self-hosted > "$T/out" 2>&1; check "$?" "2" "--to self-hosted on a public repo: refused"
grep -q 'is public' "$T/out"; check "$?" "0" "…saying why"
check "$(shasum < "$R/.github/workflows/check.yml")" "$(shasum < "$T/p.ubuntu.yml")" "…check.yml untouched"
"$CP" "$R" --runner install > "$T/out" 2>&1; check "$?" "2" "--runner install on a public repo: refused"
check "$(test -e "$T/ssh/argv" && echo ssh || echo none)" "none" "…no ssh"
check "$(grep -c token "$T/gh/calls")" "0" "…no token asked for"
echo fail > "$T/gh/private"
"$CP" "$R" --to self-hosted > /dev/null 2>&1; check "$?" "2" "privacy unread: refused, not guessed"
echo false > "$T/gh/private"; : > "$T/gh/calls"
"$CP" "$R" --runner token > "$T/tok" 2> "$T/out"; check "$?" "2" "--runner token on a public repo: refused"
check "$(grep -c token "$T/gh/calls")" "0" "…no token asked for"
check "$(cat "$T/tok")" "" "…nothing on stdout"
echo true > "$T/gh/private"
"$CP" "$R" --runner token > "$T/tok" 2> "$T/out"; check "$?" "0" "--runner token on a private repo"
check "$(cat "$T/tok")" "$FAKE_TOKEN" "…the token alone on stdout"
grep -q 'write collaborators' "$T/out"; check "$?" "0" "…the write collaborators named on stderr"
: > "$T/gh/calls"; "$CP" "$R" --runner token --dry-run > "$T/tok" 2> "$T/out"; check "$?" "0" "--runner token --dry-run"
check "$(cat "$T/tok"; grep -c registration-token "$T/gh/calls")" "0" "…no token minted, nothing on stdout"
"$CP" "$R" --runner token --instance 2 > /dev/null 2>&1; check "$?" "2" "--runner token with --instance: refused"

echo "self-hosted: the runner (fake gh, fake ssh)"
R="$T/r"; newrepo "$R"
fakerunner() { # fakerunner <dir> <word>: a runner's svc.sh and config.sh, its status saying <word>
  mkdir -p "$1"
  cat > "$1/svc.sh" <<EOF
#!/usr/bin/env bash
case "\$1" in
  install) echo "\$HOME/Library/LaunchAgents/actions.runner.acme-demo.laptop.plist" > .service ;;
  start) echo "1	0	actions.runner.acme-demo.laptop" > "\$FAKE_SSH/loaded"; echo started >> "\$FAKE_SSH/svc" ;;
  stop) rm -f "\$FAKE_SSH/loaded"; echo stopped >> "\$FAKE_SSH/svc" ;;
  status) echo "status actions.runner.acme-demo.laptop: $2" ;;
  uninstall) rm -f .service "\$FAKE_SSH/loaded" ;;
esac
EOF
  cat > "$1/config.sh" <<'EOF'
#!/usr/bin/env bash
[ "${ACTIONS_RUNNER_INPUT_TOKEN:-}" = "$FAKE_TOKEN" ] && echo "$1" >> "$FAKE_SSH/envtoken"
[ "$1" = remove ] && rm -f .runner
[ "$1" = --unattended ] && echo '{"gitHubUrl": "https://github.com/acme/demo"}' > .runner && printf 'LANG=%s\n' "${LANG:-}" > .env
echo "config.sh $*"
EOF
  chmod +x "$1/svc.sh" "$1/config.sh"
}
RD="$T/ssh/home/actions-runners/acme/demo"; fakerunner "$RD" nested
touch "$RD/.runner"  # configured already: the download is a later case's
echo '{"total_count":1,"runners":[{"id":7,"name":"laptop","os":"macOS","status":"online","busy":false,"labels":[{"name":"self-hosted"},{"name":"macOS"},{"name":"ARM64"},{"name":"laptop"}]}]}' > "$T/gh/runners.json"
"$CP" "$R" --runner install --dry-run > "$T/out" 2>&1; check "$?" "0" "--runner install --dry-run"
check "$(test -e "$T/ssh/argv" && echo ssh || echo none)" "none" "…no ssh"
: > "$T/gh/calls"
"$CP" "$R" --runner install > "$T/out" 2>&1; check "$?" "0" "--runner install"
check "$(cat "$T/ssh/svc" 2>/dev/null)" "started" "…the service installed and started"
grep -q 'runner laptop online' "$T/out"; check "$?" "0" "…read back online from GitHub"
check "$(grep -cx 'laptop-ci' "$T/ssh/argv")" "$(grep -cx 'BatchMode=yes' "$T/ssh/argv")" "…every ssh to the alias the ssh key names"
check "$(grep -c "$TOKEN" "$T/out")" "0" "the token is in none of its output"
check "$(grep -c "$TOKEN" "$T/ssh/argv")" "0" "…nor in ssh's argv"
check "$(grep -c 'registration-token' "$T/gh/calls")" "0" "configured already on the runner Mac: no registration token minted (K)"
check "$(grep -c "$TOKEN" "$T/ssh/stdin" 2>/dev/null)" "0" "…none on ssh's stdin"
check "$(grep -cx 'actions-runners/acme/demo' "$T/ssh/argv")" "$(grep -cx 'install' "$T/ssh/argv")" "one directory per repo, nested owner/repo (J)"
"$CP" "$R" --runner install > "$T/out" 2>&1; check "$?" "0" "a second install: no-op"
check "$(cat "$T/ssh/svc")" "started" "…the loaded service not started twice"
"$CP" "$R" --runner install > "$T/out" 2>&1; grep -q "lacks PyYAML" "$T/out"; check "$?" "1" "a login whose python3 imports yaml: nothing named (mac-share-lane)"
FAKE_NO_YAML=1 "$CP" "$R" --runner install > "$T/out" 2>&1; check "$?" "0" "a login whose python3 cannot import yaml: install goes on"
grep -q "⚠ laptop-ci lacks PyYAML for the login's python3 (pip3 install --user pyyaml)" "$T/out"; check "$?" "0" "…and names it, with the owner's step"
: > "$T/gh/calls"
"$CP" "$R" > "$T/out" 2>&1
check "$(grep -c '/actions/runners' "$T/gh/calls")" "0" "status of an actions repo: no runners API call (K)"
echo '{"provider": "self-hosted", "check": "sh check.sh"}' > "$R/.github/ci.json"
"$CP" "$R" > "$T/out" 2>&1
grep -q 'runner laptop: online, labels self-hosted, macOS, ARM64, laptop' "$T/out"; check "$?" "0" "status of an self-hosted repo lists the runners"
rm "$R/.github/ci.json"
"$CP" "$R" --runner status > "$T/out" 2>&1; check "$?" "0" "--runner status"
grep -q 'status actions.runner.acme-demo.laptop: nested' "$T/out"; check "$?" "0" "…svc.sh's status from the runner Mac"
echo '{"total_count":0,"runners":[]}' > "$T/gh/runners.json"
"$CP" "$R" --runner remove > "$T/out" 2>&1; check "$?" "0" "--runner remove"
check "$(cat "$T/ssh/envtoken")" "remove" "…config.sh got the token in ACTIONS_RUNNER_INPUT_TOKEN"
check "$(test -e "$RD/.runner" && echo kept || echo gone)" "gone" "…and deregistered"
check "$(grep -c "$TOKEN" "$T/out")" "0" "…the token in none of its output"
check "$(grep -c "$TOKEN" "$T/ssh/argv")" "0" "…nor in ssh's argv"
check "$(grep -c "$TOKEN" "$T/ssh/stdin")" "1" "…it went on ssh's stdin"
: > "$T/gh/calls"
"$CP" "$R" --runner remove > "$T/out" 2>&1; check "$?" "0" "a second remove: nothing configured"
check "$(grep -c 'remove-token' "$T/gh/calls")" "0" "…and no remove token minted"
DIST="$T/ssh/home/actions-runners/.dist"; mkdir -p "$DIST"
dd if=/dev/zero of="$DIST/actions-runner-osx-arm64-2.339.1.tar.gz" bs=1 count=0 seek=87173018 2>/dev/null
"$CP" "$R" --runner install > "$T/out" 2>&1; check "$?" "2" "a tarball of the right size, wrong SHA-256: refused"
grep -q 'SHA-256 is not' "$T/out"; check "$?" "0" "…saying so"
check "$(test -e "$DIST/actions-runner-osx-arm64-2.339.1.tar.gz" && echo kept || echo removed)" "removed" "…and removed"
check "$(test -e "$T/ssh/curl" && echo fetched || echo none)" "none" "…with no download"
check "$(grep -c "$TOKEN" "$T/out")" "0" "…the registration token in none of its output"
"$CP" "$R" --runner install > "$T/out" 2>&1; check "$?" "2" "no tarball: fetched from the pinned URL (here it fails)"
check "$(cut -d' ' -f2- "$T/ssh/curl" | grep -c 'releases/download/v2.339.1/actions-runner-osx-arm64-2.339.1.tar.gz')" "1" "…that URL"

echo "the second review of 2026-10-19: a fresh install, end to end (K)"
# the pinned tarball swapped, in-process, for a small one holding the fake config.sh and svc.sh
R="$T/r2"; newrepo "$R"; rm -rf "$T/ssh/home/actions-runners/acme"; : > "$T/ssh/stdin"; rm -f "$T/ssh/envtoken"
fakerunner "$T/tarball" fresh; (cd "$T/tarball" && tar czf "$DIST/fake-runner.tar.gz" svc.sh config.sh)
echo '{"total_count":1,"runners":[{"id":8,"name":"laptop","status":"online","labels":[{"name":"self-hosted"},{"name":"macOS"},{"name":"laptop"}]}]}' > "$T/gh/runners.json"
: > "$T/gh/calls"
cat > "$T/fresh.py" <<'PY'
import hashlib, importlib.machinery, importlib.util, os, sys
loader = importlib.machinery.SourceFileLoader("cp", sys.argv[1])
spec = importlib.util.spec_from_loader("cp", loader); m = importlib.util.module_from_spec(spec); loader.exec_module(m)
tgz = sys.argv[3]
m.RUNNER_URL = "https://example.invalid/fake-runner.tar.gz"
m.RUNNER_SIZE = os.path.getsize(tgz)
m.RUNNER_SHA256 = hashlib.sha256(open(tgz, "rb").read()).hexdigest()
sys.exit(m.main([sys.argv[2], "--runner", "install"]))
PY
python3 "$T/fresh.py" "$CP" "$R" "$DIST/fake-runner.tar.gz" > "$T/out" 2>&1; check "$?" "0" "not configured: a fresh install"
check "$(grep -c 'registration-token' "$T/gh/calls")" "1" "…one registration token minted"
check "$(cat "$T/ssh/envtoken" 2>/dev/null)" "--unattended" "…handed to config.sh in ACTIONS_RUNNER_INPUT_TOKEN"
check "$(grep -c "$TOKEN" "$T/out")" "0" "…in none of its output"
check "$(test -f "$T/ssh/home/actions-runners/acme/demo/.runner" && echo nested || echo elsewhere)" "nested" "…into the nested directory"

echo "the second review of 2026-10-19: runners installed in the flat directory (J)"
FLAT="$T/ssh/home/actions-runners/acme-demo"; rm -rf "$T/ssh/home/actions-runners/acme"
fakerunner "$FLAT" flat
printf '\xef\xbb\xbf{"agentId": 3, "gitHubUrl": "https://github.com/acme/demo", "workFolder": "_work"}' > "$FLAT/.runner"
"$CP" "$R" --runner status > "$T/out" 2>&1; check "$?" "0" "--runner status, a runner installed flat before 2026-10-19"
grep -q 'status actions.runner.acme-demo.laptop: flat' "$T/out"; check "$?" "0" "…found in the flat directory"
R="$T/r3"; newrepo "$R"; git -C "$R" remote set-url origin https://github.com/a-b/c.git
fakerunner "$T/ssh/home/actions-runners/a-b-c" other
printf '{"gitHubUrl": "https://github.com/a/b-c"}' > "$T/ssh/home/actions-runners/a-b-c/.runner"
"$CP" "$R" --runner status > "$T/out" 2>&1
grep -q 'not configured: .*actions-runners/a-b/c' "$T/out"; check "$?" "0" "a-b/c is not a/b-c: another repo's flat a-b-c is not this one's"
grep -q 'status actions.runner' "$T/out"; check "$?" "1" "…its svc.sh never run"
echo '{"total_count":0,"runners":[]}' > "$T/gh/runners.json"

echo "bin/repos reads a CircleCI repo as CI"
git -C "$T/a" -c user.name=t -c user.email=t@t commit -qam circleci 2>/dev/null; git -C "$T/a" add -A; git -C "$T/a" -c user.name=t -c user.email=t@t commit -qm circleci
git -C "$T/a" update-ref refs/remotes/origin/main HEAD
check "$(python3 - "$B" "$T/a" <<'PY'
import importlib.machinery, importlib.util, sys
from pathlib import Path
loader = importlib.machinery.SourceFileLoader("repos", str(Path(sys.argv[1]) / "repos"))
spec = importlib.util.spec_from_loader("repos", loader); m = importlib.util.module_from_spec(spec); loader.exec_module(m)
print(m.ci_state(Path(sys.argv[2]), {}))
PY
)" "ci ok (circleci)" "ci_state: ci ok (circleci)"

commit() { git -C "$1" add -A && git -C "$1" -c user.name=t -c user.email=t@t commit -qm "$2"; }
echo '{"strict": false, "contexts": ["check"]}' > "$T/gh/rsc.json"; echo '{"statuses":[]}' > "$T/gh/status.json"

echo "ci/line: written wherever check.yml is (2026-12-19)"
R="$T/cl1"; newrepo "$R"
"$CP" "$R" --to actions > "$T/out" 2>&1; check "$?" "0" "a switch to Actions on a repo with no ci/line"
check "$(body "$R/.github/ci/line")" "sh check.sh|" "…writes .github/ci/line holding the check command"
grep -q 'wharf-runs' "$R/.github/ci/line"; check "$?" "0" "…with the template's note on who reads it"
grep -q '{{CI_COMMAND}}' "$R/.github/ci/line"; check "$?" "1" "…and no placeholder left"
R="$T/cl2"; newrepo "$R"
cat > "$T/chain.py" <<'PY'
import sys
f = sys.argv[1]
t = open(f).read()
open(f, "w").write(t.replace("sh check.sh", "bash a.sh x && python3 b.py && { [ ! -f c ] || bash c; }"))
PY
python3 "$T/chain.py" "$R/.github/workflows/check.yml"
commit "$R" "a chain"; git -C "$R" update-ref refs/remotes/origin/main HEAD
"$CP" "$R" --to actions > "$T/out" 2>&1; check "$?" "0" "a command that is a && chain"
check "$(body "$R/.github/ci/line")" "bash a.sh x|python3 b.py|{ [ ! -f c ] || bash c; }|" "…one command a line, as check's split reads them"
R="$T/cl3"; newrepo "$R"; mkdir -p "$R/.github/ci"; printf 'sh check.sh\n# the repo own\n' > "$R/.github/ci/line"
commit "$R" "own line"; git -C "$R" update-ref refs/remotes/origin/main HEAD
"$CP" "$R" --to actions > "$T/out" 2>&1; check "$?" "0" "a repo with its own ci/line"
check "$(cat "$R/.github/ci/line")" "$(printf 'sh check.sh\n# the repo own')" "…keeps it as it is"
R="$T/cl4"; newrepo "$R"; mkdir -p "$R/.github/ci"; printf '#!/bin/sh\n' > "$R/.github/ci/share.sh"
commit "$R" "share.sh"; git -C "$R" update-ref refs/remotes/origin/main HEAD
"$CP" "$R" --to actions > "$T/out" 2>&1; check "$?" "0" "a repo with a share.sh"
check "$(test -e "$R/.github/ci/line" && echo wrote || echo none)" "none" "…gets no ci/line: share.sh answers the line"
R="$T/cl5"; newrepo "$R"
"$CP" "$R" --to actions --dry-run > "$T/out" 2>&1; check "$?" "0" "--dry-run"
grep -q 'would write .*/\.github/ci/line' "$T/out"; check "$?" "0" "…says it would write ci/line"
check "$(test -e "$R/.github/ci/line" && echo wrote || echo none)" "none" "…and writes none"
R="$T/cl6"; newrepo "$R"
"$CP" "$R" --to circleci > "$T/out" 2>&1; check "$?" "0" "a switch to CircleCI"
check "$(test -e "$R/.github/ci/line" && echo wrote || echo none)" "none" "…writes no ci/line: check.yml goes"

echo "ci/line: the tool's own file follows the command, the repo's is kept (landing review 2026-12-20)"
R="$T/cl7"; newrepo "$R"
"$CP" "$R" --to actions > /dev/null 2>&1; commit "$R" "switch"; git -C "$R" update-ref refs/remotes/origin/main HEAD
"$CP" "$R" --to actions --check 'sh other.sh' > "$T/out" 2>&1; check "$?" "0" "a second switch with a narrower command"
check "$(body "$R/.github/ci/line")" "sh other.sh|" "…rewrites the ci/line the first switch rendered"
R="$T/cl8"; newrepo "$R"; mkdir -p "$R/.github/ci"; cp "$TPL/.github/ci/line" "$R/.github/ci/line"
commit "$R" "template ci/line"; git -C "$R" update-ref refs/remotes/origin/main HEAD
"$CP" "$R" --to actions > "$T/out" 2>&1; check "$?" "0" "a repo holding the template's unfilled ci/line"
check "$(body "$R/.github/ci/line")" "sh check.sh|" "…gets it filled"
R="$T/cl9"; newrepo "$R"
"$CP" "$R" --to actions --check "$(printf 'if [ -n x ]; then\n  sh mac.sh\nfi')" > "$T/out" 2>&1; check "$?" "0" "a multi-line command"
check "$(test -e "$R/.github/ci/line" && echo wrote || echo none)" "none" "…writes no ci/line"
grep -q 'no .github/ci/line written: the check command has several lines' "$T/out"; check "$?" "0" "…and says why"
R="$T/cl10"; newrepo "$R"; printf -- '- check: `sh check.sh && sh mac.sh`\n' > "$R/AGENTS.md"
"$CP" "$R" --to actions --check 'sh check.sh && make ci' > "$T/out" 2>&1; check "$?" "0" "a command only partly AGENTS.md's"
check "$(body "$R/.github/ci/line")" "sh check.sh|" "…declares only the parts AGENTS.md's line holds"
R="$T/cl11"; newrepo "$R"; printf -- '- check: `make test`\n' > "$R/AGENTS.md"
"$CP" "$R" --to actions --check 'make ci' > "$T/out" 2>&1; check "$?" "0" "a command none of AGENTS.md's"
check "$(test -e "$R/.github/ci/line" && echo wrote || echo none)" "none" "…writes no ci/line"
R="$T/cl12"; newrepo "$R"; mkdir -p "$R/.github/ci"; printf 'sh check.sh\nsh mac.sh\n' > "$R/.github/ci/line"
printf '{"provider": "actions", "check": "sh check.sh && sh mac.sh"}\n' > "$R/.github/ci.json"
commit "$R" "own line"; git -C "$R" update-ref refs/remotes/origin/main HEAD
"$CP" "$R" --to actions > "$T/out" 2>&1; check "$?" "0" "a repo's own ci/line naming a command the switch drops"
check "$(body "$R/.github/ci/line")" "sh check.sh|sh mac.sh|" "…is kept"
grep -q 'lists `sh mac.sh`, no longer named by the check command' "$T/out"; check "$?" "0" "…and the dropped command is said"
for c in 'bash tests/ci.sh' "$(printf 'set -e\nsh check.sh\nsh mac.sh')"; do
  R="$T/cl12w"; rm -rf "$R"; newrepo "$R"; mkdir -p "$R/.github/ci"; printf 'sh check.sh\nsh mac.sh\n' > "$R/.github/ci/line"
  printf '{"provider": "actions", "check": "sh check.sh && sh mac.sh"}\n' > "$R/.github/ci.json"
  commit "$R" "own line"; git -C "$R" update-ref refs/remotes/origin/main HEAD
  "$CP" "$R" --to actions --check "$c" > "$T/out" 2>&1; check "$?" "0" "a repo's own ci/line, a wrapper or multi-line command"
  grep -q 'no longer named' "$T/out"; check "$?" "1" "…says nothing of the lines it does not name"
done
R="$T/cl13"; newrepo "$R"; mkdir -p "$R/.github/ci"; ln -s "$T/cl13-outside" "$R/.github/ci/line"
"$CP" "$R" --to actions > "$T/out" 2>&1; check "$?" "0" "a dangling link at ci/line"
check "$(test -e "$T/cl13-outside" && echo wrote || echo none)" "none" "…is never written through"

echo "ci/line: the previous command without ci.json, CircleCI, links and odd inputs (landing review 2026-12-21)"
R="$T/cl14"; newrepo "$R"; printf -- '- check: `sh check.sh && sh mac.sh`\n' > "$R/AGENTS.md"
sed 's/sh check\.sh$/sh check.sh \&\& sh mac.sh/' "$R/.github/workflows/check.yml" > "$T/cl14.yml" && mv "$T/cl14.yml" "$R/.github/workflows/check.yml"
mkdir -p "$R/.github/ci"; sed 's/^{{CI_COMMAND}}$/sh check.sh\
sh mac.sh/' "$TPL/.github/ci/line" > "$R/.github/ci/line"; rm -f "$R/.github/ci.json"
commit "$R" "filled template, no ci.json"; git -C "$R" update-ref refs/remotes/origin/main HEAD
"$CP" "$R" --to actions --check 'sh check.sh' > "$T/out" 2>&1; check "$?" "0" "no ci.json, a ci/line filled as the skill says, a narrower command"
check "$(body "$R/.github/ci/line")" "sh check.sh|" "…rewrites it from check.yml's previous command"
R="$T/cl15"; newrepo "$R"; mkdir -p "$R/.github/ci"; cp "$TPL/.github/ci/line" "$R/.github/ci/line"
commit "$R" "template ci/line"; git -C "$R" update-ref refs/remotes/origin/main HEAD
"$CP" "$R" --to circleci > "$T/out" 2>&1; check "$?" "0" "a switch to CircleCI beside the template's unfilled ci/line"
grep -q '{{CI_COMMAND}}' "$R/.github/ci/line"; check "$?" "0" "…leaves it unfilled"
R="$T/cl16"; newrepo "$R"; mkdir -p "$T/cl16-outside"; ln -s "$T/cl16-outside" "$R/.github/ci"
"$CP" "$R" --to actions > "$T/out" 2>&1; check "$?" "0" "a link at .github/ci"
check "$(test -e "$T/cl16-outside/line" && echo wrote || echo none)" "none" "…is never written through"
R="$T/cl17"; newrepo "$R"; mkdir -p "$R/.github/ci"; printf 'sh check.sh\n' > "$R/.github/ci/line"
printf '{"provider": "actions", "check": ["sh check.sh"]}\n' > "$R/.github/ci.json"
"$CP" "$R" --to actions > "$T/out" 2>&1; check "$?" "0" "a ci.json check that is no string: no traceback"
R="$T/cl18"; newrepo "$R"; mkdir -p "$R/.github/ci"; printf 'sh check.sh\n# caf\351\n' > "$R/.github/ci/line"
"$CP" "$R" --to actions > "$T/out" 2>&1; check "$?" "0" "a ci/line that is not UTF-8: no traceback"
check "$(tail -1 "$R/.github/ci/line" | od -An -tx1 | tr -d ' \n')" "2320636166e90a" "…and kept as it is"

echo "ci/line: a switch to CircleCI removes the tool's own declaration, a return renders it again (fix review)"
R="$T/cl19"; newrepo "$R"; printf -- '- check: `sh check.sh && sh mac.sh && sh other.sh`\n' > "$R/AGENTS.md"
"$CP" "$R" --to actions --check 'sh check.sh && sh mac.sh' > /dev/null 2>&1
commit "$R" "generated line"; git -C "$R" update-ref refs/remotes/origin/main HEAD
"$CP" "$R" --to circleci --check 'sh check.sh' > "$T/out" 2>&1; check "$?" "0" "a narrower command on the switch to CircleCI"
check "$(test -e "$R/.github/ci/line" && echo kept || echo gone)" "gone" "…leaves no declaration crediting the dropped command"
grep -q 'removed .*/\.github/ci/line' "$T/out"; check "$?" "0" "…and says so"
"$CP" "$R" --to circleci --check 'sh other.sh' > "$T/out" 2>&1; check "$?" "0" "a further CircleCI command change"
check "$(test -e "$R/.github/ci/line" && echo wrote || echo none)" "none" "…writes none"
"$CP" "$R" --to actions > "$T/out" 2>&1; check "$?" "0" "a return to Actions after CircleCI changed commands"
check "$(body "$R/.github/ci/line")" "sh other.sh|" "…declares only the command Actions now runs"
check "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["ci_line"] == open(sys.argv[2]).read())' "$R/.github/ci.json" "$R/.github/ci/line")" "True" "…records ownership of the refreshed declaration"
"$CP" "$R" --to circleci --check "$(printf 'if true; then\n  sh check.sh\nfi')" > "$T/out" 2>&1; check "$?" "0" "a multi-line CircleCI replacement"
check "$(test -e "$R/.github/ci/line" && echo kept || echo gone)" "gone" "…removes the generated line too"
"$CP" "$R" --to actions > "$T/out" 2>&1; check "$?" "0" "a return to Actions with a multi-line command"
check "$(test -e "$R/.github/ci/line" && echo wrote || echo none)" "none" "…writes no declaration"
R="$T/cl20"; newrepo "$R"
"$CP" "$R" --to actions > /dev/null 2>&1; commit "$R" "generated line"; git -C "$R" update-ref refs/remotes/origin/main HEAD
printf '# the repo owns this edit\n' >> "$R/.github/ci/line"; cp "$R/.github/ci/line" "$T/cl20-line"
"$CP" "$R" --to circleci --check 'sh other.sh' > /dev/null 2>&1
cmp -s "$R/.github/ci/line" "$T/cl20-line"; check "$?" "0" "a generated ci/line the repo edited stays on a switch to CircleCI"
"$CP" "$R" --to actions > "$T/out" 2>&1; check "$?" "0" "…and a return to Actions"
cmp -s "$R/.github/ci/line" "$T/cl20-line"; check "$?" "0" "…the saved snapshot never grants ownership of the edited file"
R="$T/cl21"; newrepo "$R"; mkdir -p "$R/.github/ci"; printf '# repo own\nsh check.sh\n' > "$R/.github/ci/line"
cp "$R/.github/ci/line" "$T/cl21-line"; commit "$R" "own line"; git -C "$R" update-ref refs/remotes/origin/main HEAD
"$CP" "$R" --to circleci --check 'sh other.sh' > "$T/out" 2>&1; check "$?" "0" "a custom ci/line on the switch to CircleCI"
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print("ci_line" in d and d["ci_line"] is None)' "$R/.github/ci.json")" "True" "…records relinquished ownership of a custom file"
"$CP" "$R" --to actions > "$T/out" 2>&1; check "$?" "0" "a return to Actions beside that custom file"
cmp -s "$R/.github/ci/line" "$T/cl21-line"; check "$?" "0" "…keeps the custom file throughout"

python3 -B "$M/tests/test_ci_line.py" || fails=$((fails + 1))

echo "the review of 2026-10-19: run from a subdirectory (1)"
R="$T/s1"; newrepo "$R"; mkdir -p "$R/sub/deeper"
(cd "$R/sub/deeper" && "$CP" --to circleci > "$T/out" 2>&1); check "$?" "0" "--to from a subdirectory, REPO defaulted"
check "$(find "$R/sub" -name '.circleci' -o -name '.github' | wc -l | tr -d ' ')" "0" "…writes nothing under the subdirectory"
check "$(test -e "$R/.github/workflows/check.yml" && echo kept || echo gone)" "gone" "…and switches the top level's check.yml"
check "$(test -e "$R/.circleci/parts/check.yml" && echo there || echo none)" "there" "…into the top level's .circleci"
mkdir -p "$R/other"; "$CP" "$R/other" > "$T/out" 2>&1; grep -q 'circleci (ci.json)' "$T/out"; check "$?" "0" "a subdirectory as REPO: its checkout's provider"
mkdir -p "$T/notgit"; "$CP" "$T/notgit" --to actions > "$T/out" 2>&1; check "$?" "2" "outside a git checkout: refused"

echo "the review of 2026-10-19: a switch to Actions and the draft skip (2)"
R="$T/s2"; newrepo "$R"; "$CP" "$R" --to circleci > /dev/null 2>&1; commit "$R" circleci
"$CP" "$R" --to actions > "$T/out" 2>&1; check "$?" "0" "circleci → actions"
grep -q 'gh pr ready' "$T/out"; check "$?" "0" "…it says the PR leaves draft before check reports"
echo '{"strict": false, "contexts": ["ci/circleci: check"]}' > "$T/gh/rsc.json"
echo '{"check_runs":[{"name":"check","status":"completed","conclusion":"skipped"}]}' > "$T/gh/checkruns.json"
"$CP" "$R" --protect > "$T/out" 2>&1; check "$?" "2" "--protect over a skipped check (a draft's head): refused"
grep -q 'gh pr ready' "$T/out"; check "$?" "0" "…naming the way out"
check "$(python3 -c "import json; print(json.load(open('$T/gh/rsc.json'))['contexts'])")" "['ci/circleci: check']" "…GitHub untouched"
echo '{"check_runs":[{"name":"check","status":"completed","conclusion":"success"}]}' > "$T/gh/checkruns.json"
"$CP" "$R" --protect > /dev/null 2>&1; check "$?" "0" "…and protects once the ready PR's run is green"
rm -f "$T/gh/checkruns.json"

echo "the review of 2026-10-19: app_id pins (3)"
R="$T/s3"; newrepo "$R"
echo '{"strict": true, "contexts": ["check", "lint"], "checks": [{"context": "check", "app_id": 15368}, {"context": "lint", "app_id": 42}]}' > "$T/gh/rsc.json"
"$CP" "$R" --to circleci > /dev/null 2>&1
echo '{"statuses":[{"context":"ci/circleci: check","state":"success"}]}' > "$T/gh/status.json"
"$CP" "$R" --protect > "$T/out" 2>&1; check "$?" "0" "--protect over pinned checks"
check "$(python3 -c "import json; d=json.load(open('$T/gh/patch.json')); print(sorted(d), d.get('checks'))")" \
      "['checks', 'strict'] [{'context': 'lint', 'app_id': 42}, {'context': 'ci/circleci: check'}]" "…the PATCH is checks: lint keeps app 42, the new one auto-selects"
grep -q "rollback: .*\"app_id\": 15368" "$T/out"; check "$?" "0" "…and the rollback restores the old pin"
R="$T/s3b"; newrepo "$R"
python3 -c "import json,sys; p=sys.argv[1]; d=json.load(open(p)); d['required_status_checks']={'strict': False, 'checks': [{'context': 'check', 'app_id': 15368}, {'context': 'lint', 'app_id': 42}]}; open(p,'w').write(json.dumps(d))" "$R/.github/main-protection.json"
"$CP" "$R" --to circleci > /dev/null 2>&1
check "$(python3 -c "import json; r=json.load(open('$R/.github/main-protection.json'))['required_status_checks']; print('contexts' in r, r.get('checks'))")" \
      "False [{'context': 'lint', 'app_id': 42}, {'context': 'ci/circleci: check'}]" "main-protection.json in checks form keeps its pins"
echo '{"strict": false, "contexts": ["check"]}' > "$T/gh/rsc.json"

echo "the review of 2026-10-19: an Actions expression in the command (4)"
R="$T/s4"; newrepo "$R"
sed 's/sh check\.sh$/sh check.sh --os ${{ runner.os }}/' "$R/.github/workflows/check.yml" > "$T/s4.yml" && mv "$T/s4.yml" "$R/.github/workflows/check.yml"
"$CP" "$R" --to actions --dry-run > "$T/out" 2>&1; check "$?" "0" "a run: with \${{ }} is the check"
grep -qF '(check: sh check.sh --os ${{ runner.os }})' "$T/out"; check "$?" "0" "…read as is"
R="$T/s4b"; newrepo "$R"; cp "$TPL/.github/workflows/check.yml" "$R/.github/workflows/check.yml"
printf '# x\n\n- check: `make test`\n' > "$R/AGENTS.md"
"$CP" "$R" --to actions --dry-run > "$T/out" 2>&1
grep -qF '(check: make test)' "$T/out"; check "$?" "0" "the bare {{COMMAND}} placeholder is still skipped for AGENTS.md's"

echo "the review of 2026-10-19: name after the key, a leading --- (6)"
R="$T/s6"; newrepo "$R"; "$CP" "$R" --to circleci > /dev/null 2>&1
python3 - "$R/.circleci/parts/check.yml" <<'PY'
import sys; p=sys.argv[1]; t=open(p).read()
old = "      - run:\n          name: check\n          command: |\n            sh check.sh\n"
assert old in t
t = t.replace(old, "      - run:\n          name: deps\n          command: |\n            pip install x\n"
                   "      - run:\n          command: |\n            sh check.sh\n          name: check\n", 1)
open(p, "w").write(t)
PY
"$CP" "$R" --to actions --force --dry-run > "$T/out" 2>&1; check "$?" "0" "CircleCI: name: check after command: is the check"
grep -qF '(check: sh check.sh)' "$T/out"; check "$?" "0" "…its command read"
R="$T/s6a"; newrepo "$R"
python3 - "$R/.github/workflows/check.yml" <<'PY'
import sys; p=sys.argv[1]; t=open(p).read()
old = "      - name: check\n        run: |\n          sh check.sh\n"
assert old in t
t = t.replace(old, "      - run: |\n          git config --global user.name ci\n"
                   "      - run: |\n          sh check.sh\n        name: check\n", 1)
open(p, "w").write(t)
PY
"$CP" "$R" --to circleci --force --dry-run > "$T/out" 2>&1; check "$?" "0" "Actions: name: check after run: is the check"
grep -qF '(check: sh check.sh)' "$T/out"; check "$?" "0" "…its command read"
R="$T/s6b"; newrepo "$R"; mkdir -p "$R/.circleci"
printf -- '---\nversion: 2.1\njobs:\n  port:\n    docker:\n      - image: x\n    steps: [checkout]\nworkflows:\n  w:\n    jobs: [port]\n' > "$R/.circleci/config.yml"
"$CP" "$R" --to circleci > "$T/out" 2>&1; check "$?" "0" "a config.yml starting with --- is adopted"
check "$(yamlok "$R/.circleci/config.yml")" "check,port|check,w" "…and composes"
R="$T/s6c"; newrepo "$R"; mkdir -p "$R/.circleci"
printf 'version: 2.1\nsetup: true\njobs:\n  port:\n    docker:\n      - image: x\nworkflows:\n  w:\n    jobs: [port]\n' > "$R/.circleci/config.yml"
"$CP" "$R" --to circleci > "$T/out" 2>&1; check "$?" "2" "an adopted config compose cannot take: refused"
grep -q '\.circleci/config\.yml' "$T/out"; check "$?" "0" "…naming the file that exists, config.yml"

echo "the review of 2026-10-19: one definition of the provider, here and in bin/repos (5)"
cistate() { python3 - "$B" "$1" <<'PY'
import importlib.machinery, importlib.util, sys
from pathlib import Path
loader = importlib.machinery.SourceFileLoader("repos", str(Path(sys.argv[1]) / "repos"))
spec = importlib.util.spec_from_loader("repos", loader); m = importlib.util.module_from_spec(spec); loader.exec_module(m)
print(m.ci_state(Path(sys.argv[2]), {}))
PY
}
R="$T/s5"; newrepo "$R"; "$CP" "$R" --to circleci > /dev/null 2>&1; rm "$R/.github/ci.json"
commit "$R" "circleci, no ci.json"; git -C "$R" update-ref refs/remotes/origin/main HEAD
"$CP" "$R" > "$T/out" 2>&1; grep -q 'circleci (inferred' "$T/out"; check "$?" "0" "parts/check.yml without ci.json: ci-provider infers circleci"
check "$(cistate "$R")" "ci ok (circleci)" "…and bin/repos agrees"
R="$T/s5b"; newrepo "$R"; cp "$TPL/.github/workflows/automerge.yml" "$R/.github/workflows/automerge.yml"
echo '{"provider": "circleci", "check": "sh check.sh"}' > "$R/.github/ci.json"
commit "$R" "ci.json says circleci, no config"; git -C "$R" update-ref refs/remotes/origin/main HEAD
"$CP" "$R" > "$T/out" 2>&1; grep -q 'circleci (ci.json)' "$T/out"; check "$?" "0" "ci.json circleci beside check.yml: ci-provider says circleci"
check "$(cistate "$R")" "ci ok" "…but check.yml is on main, so bin/repos reads it as the Actions CI that runs (second review, N)"

echo "the review of 2026-10-19: replaces, spent once on main (7)"
echo '{"strict": false, "contexts": ["check"]}' > "$T/gh/rsc.json"
R="$T/s7"; newrepo "$R"
"$CP" "$R" --to circleci --context X > /dev/null 2>&1; "$CP" "$R" --to circleci --context Y > /dev/null 2>&1
check "$(python3 -c "import json; print(json.load(open('$R/.github/ci.json')).get('replaces'))")" "['X']" "on the branch: X recorded"
commit "$R" "context Y"; git -C "$R" checkout -q main; git -C "$R" merge -q --ff-only claude/test/2026-10-18-ci
git -C "$R" checkout -q -b claude/test/2026-10-19-next
echo '{"strict": false, "contexts": ["Y", "X"]}' > "$T/gh/rsc.json"   # X: since reused by another job
echo '{"statuses":[{"context":"Y","state":"success"}]}' > "$T/gh/status.json"
"$CP" "$R" --protect > "$T/out" 2>&1; check "$?" "0" "--protect on a later branch"
check "$(python3 -c "import json; print(json.load(open('$T/gh/rsc.json'))['contexts'])")" "['Y', 'X']" "…keeps X, spent when the switch landed"
"$CP" "$R" --to circleci --context Z > /dev/null 2>&1
check "$(python3 -c "import json; print(json.load(open('$R/.github/ci.json')).get('replaces'))")" "['Y']" "a later switch: replaces holds Y, not the spent X"
echo '{"strict": false, "contexts": ["check"]}' > "$T/gh/rsc.json"; echo '{"statuses":[]}' > "$T/gh/status.json"

echo "the second review of 2026-10-19: who can run code on the runner Mac (A, B)"
R="$T/u1"; newrepo "$R"; touch "$R/.github/workflows/automerge.yml"
"$CP" "$R" --to self-hosted > "$T/out" 2>&1; check "$?" "0" "--to self-hosted"
grep -q 'write collaborators.*: alice, bob$' "$T/out"; check "$?" "0" "…names the write collaborators, push or above, as a warning"
grep -q 'carol' "$T/out"; check "$?" "1" "…not a read-only one"
grep -qi 'studio lacks' "$T/out"; check "$?" "1" "automerge's reason no longer names the old runner Mac's missing gh (B)"
grep -q 'automerge.yml stays on ubuntu-latest.*authenticated' "$T/out"; check "$?" "0" "…it is: no runner-Mac job with a gh it does not need"
grep -q 'write collaborators.*runner Mac as ci, with' "$T/out"; check "$?" "0" "…the user key named in the warning"
check "$(grep -c 'Any write collaborator' "$R/.github/workflows/check.yml")" "1" "check.yml's comment states the trust boundary"
check "$(grep -c 'any write collaborator can run code there' "$TPL/.github/workflows/check.yml")" "1" "…and so does the template's"
"$CP" "$R" --runner install --dry-run > "$T/out" 2>&1
grep -q 'write collaborators.*: alice, bob$' "$T/out"; check "$?" "0" "--runner install names them too"

echo "the second review of 2026-10-19: fork PRs' workflows on a private repo (C)"
R="$T/u2"; newrepo "$R"; rm -f "$T/ssh/argv"; : > "$T/gh/calls"
echo true > "$T/gh/forkpr"
"$CP" "$R" --to self-hosted > "$T/out" 2>&1; check "$?" "2" "--to self-hosted on a repo that runs fork PRs' workflows: refused"
grep -q 'fork' "$T/out"; check "$?" "0" "…saying why"
check "$(shasum < "$R/.github/workflows/check.yml")" "$(shasum < "$T/p.ubuntu.yml")" "…check.yml untouched"
"$CP" "$R" --runner install > "$T/out" 2>&1; check "$?" "2" "--runner install there: refused"
check "$(test -e "$T/ssh/argv" && echo ssh || echo none)" "none" "…no ssh"
check "$(grep -c token "$T/gh/calls")" "0" "…no token asked for"
echo fail > "$T/gh/forkpr"
"$CP" "$R" --to self-hosted > /dev/null 2>&1; check "$?" "2" "the setting unread: refused, not guessed"
echo '{"provider": "self-hosted", "check": "sh check.sh"}' > "$R/.github/ci.json"
echo true > "$T/gh/forkpr"
"$CP" "$R" > "$T/out" 2>&1; grep -q '⚠.*fork' "$T/out"; check "$?" "0" "status warns when a repo on self-hosted runs fork PRs' workflows"
echo false > "$T/gh/private"
"$CP" "$R" > "$T/out" 2>&1; grep -q '⚠.*is public' "$T/out"; check "$?" "0" "…and when it is public"
echo true > "$T/gh/private"; rm -f "$T/gh/forkpr"

echo "the second review of 2026-10-19: a hand-written matrix keeps its names (E)"
R="$T/u3"; newrepo "$R"
python3 - "$R/.github/workflows/check.yml" "$R/.github/main-protection.json" <<'PY'
import json, sys
p = sys.argv[1]; t = open(p).read()
t = t.replace("    runs-on: ubuntu-latest\n", "    strategy:\n      matrix:\n        os: [macos-latest, macos-15]\n    runs-on: ${{ matrix.os }}\n", 1)
open(p, "w").write(t)
q = sys.argv[2]; d = json.load(open(q)); d["required_status_checks"]["contexts"] = ["check (macos-latest)", "check (macos-15)", "lint"]
open(q, "w").write(json.dumps(d))
PY
echo '{"provider": "actions", "check": "sh check.sh", "context": "check (macos-15)"}' > "$R/.github/ci.json"
echo '{"strict": false, "contexts": ["check (macos-latest)", "check (macos-15)", "lint"]}' > "$T/gh/rsc.json"
echo '{"statuses":[{"context":"check (macos-15)","state":"success"}]}' > "$T/gh/status.json"
"$CP" "$R" > "$T/out" 2>&1; grep -q 'protection differs' "$T/out"; check "$?" "1" "status: a matrix on disk reporting its names is no difference"
"$CP" "$R" --protect --force > "$T/out" 2>&1; check "$?" "0" "--protect --force there"
check "$(python3 -c "import json; print(json.load(open('$T/gh/rsc.json'))['contexts'])")" "['check (macos-latest)', 'check (macos-15)', 'lint']" "…leaves the matrix's names required"
"$CP" "$R" --to self-hosted --force > "$T/out" 2>&1; check "$?" "0" "a switch to self-hosted (--force: one job)"
check "$(python3 -c "import json; print(json.load(open('$R/.github/ci.json')).get('context'))")" "None" "…the matrix name in ci.json's context is not carried into the one-job file"
check "$(ctx "$R/.github/main-protection.json")" "['lint', 'check']" "…main-protection.json requires check"
check "$(python3 -c "import json; print('check (macos-15)' in json.load(open('$R/.github/ci.json')).get('replaces', []))")" "True" "…and --protect will swap the old name out"
echo '{"strict": false, "contexts": ["check"]}' > "$T/gh/rsc.json"; echo '{"statuses":[]}' > "$T/gh/status.json"

echo "the second review of 2026-10-19: block scalar headers (F)"
for hdr in '|-' '|+' '|2' '| # the check' '>' '>-'; do
  R="$T/u4"; rm -rf "$R"; newrepo "$R"
  python3 - "$R/.github/workflows/check.yml" "$hdr" <<'PY'
import sys; p, h = sys.argv[1], sys.argv[2]; t = open(p).read()
old = "        run: |\n          sh check.sh\n"
assert old in t
open(p, "w").write(t.replace(old, "        run: %s\n          sh check.sh\n          --fast\n" % h, 1))
PY
  case "$hdr" in '>'*) want='sh check.sh --fast' ;; *) want='sh check.sh; --fast' ;; esac
  "$CP" "$R" --to circleci --dry-run --force > "$T/out" 2>&1
  grep -qF "(check: $want)" "$T/out"; check "$?" "0" "run: $hdr is a block: $want"
done

echo "the second review of 2026-10-19: protection compared as a set (G)"
R="$T/u5"; newrepo "$R"
python3 -c "import json,sys; p=sys.argv[1]; d=json.load(open(p)); d['required_status_checks']['contexts']=['check','lint']; open(p,'w').write(json.dumps(d, indent=2)+'\n')" "$R/.github/main-protection.json"
cp "$R/.github/main-protection.json" "$T/u5.prot"
"$CP" "$R" --to self-hosted > "$T/out" 2>&1; check "$?" "0" "actions → self-hosted with check before lint"
check "$(shasum < "$R/.github/main-protection.json")" "$(shasum < "$T/u5.prot")" "…main-protection.json not rewritten for an order"
grep -q 'no --protect' "$T/out"; check "$?" "0" "…and the next step says no --protect"

echo "the second review of 2026-10-19: several check runs of one name (H)"
R="$T/u6"; newrepo "$R"; "$CP" "$R" --to circleci > /dev/null 2>&1; commit "$R" circleci
"$CP" "$R" --to actions > /dev/null 2>&1
echo '{"strict": false, "contexts": ["ci/circleci: check"]}' > "$T/gh/rsc.json"
echo '{"check_runs":[{"name":"check","status":"completed","conclusion":"skipped","completed_at":"2026-10-19T10:00:00Z"},{"name":"check","status":"completed","conclusion":"success","completed_at":"2026-10-19T09:00:00Z"}]}' > "$T/gh/checkruns.json"
"$CP" "$R" --protect > "$T/out" 2>&1; check "$?" "0" "skipped listed before success (5ad09a8adb's shape): the success counts"
echo '{"check_runs":[{"name":"check","status":"completed","conclusion":"failure","completed_at":"2026-10-19T09:00:00Z"},{"name":"check","status":"completed","conclusion":"cancelled","completed_at":"2026-10-19T10:00:00Z"},{"name":"check","status":"in_progress","conclusion":null}]}' > "$T/gh/checkruns.json"
"$CP" "$R" > "$T/out" 2>&1; grep -q 'reported on HEAD: check=cancelled' "$T/out"; check "$?" "0" "no success: the newest completed run"
rm -f "$T/gh/checkruns.json"; echo '{"strict": false, "contexts": ["check"]}' > "$T/gh/rsc.json"

echo "the second review of 2026-10-19: a malformed ci.json (I)"
R="$T/u7"; newrepo "$R"; echo '{"provider": "actions",' > "$R/.github/ci.json"
"$CP" "$R" --to self-hosted > "$T/out" 2>&1; check "$?" "2" "--to over a malformed ci.json: a refusal"
grep -q 'Traceback' "$T/out"; check "$?" "1" "…not a traceback"
grep -q 'ci.json' "$T/out"; check "$?" "0" "…naming the file"

echo "the second review of 2026-10-19: a broken self-hosted render gates only self-hosted (L)"
R="$T/u8"; newrepo "$R"
sed 's/runs-on: ubuntu-latest/runs-on: macos-latest/' "$TPL/.github/workflows/check.yml" > "$T/u8.tmpl"
sed 's/{{COMMAND}}/sh check.sh/' "$T/u8.tmpl" > "$R/.github/workflows/check.yml"
cat > "$T/u8.py" <<'PY'
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("cp", sys.argv[1])
spec = importlib.util.spec_from_loader("cp", loader); m = importlib.util.module_from_spec(spec); loader.exec_module(m)
m.ACTIONS_TEMPLATE = sys.argv[2]
sys.exit(m.main(sys.argv[3:]))
PY
python3 "$T/u8.py" "$CP" "$T/u8.tmpl" "$R" --to actions --dry-run > "$T/out" 2>&1; check "$?" "0" "a template with no ubuntu runs-on: --to actions still works"
python3 "$T/u8.py" "$CP" "$T/u8.tmpl" "$R" --to circleci --dry-run > "$T/out" 2>&1; check "$?" "0" "…and --to circleci"
python3 "$T/u8.py" "$CP" "$T/u8.tmpl" "$R" --to self-hosted --dry-run > "$T/out" 2>&1; check "$?" "2" "…only --to self-hosted refuses it"

echo "the second review of 2026-10-19: bin/repos ci_state (D, N, M)"
cat > "$T/cistate.py" <<'PY'
import importlib.machinery, importlib.util, sys
from pathlib import Path
loader = importlib.machinery.SourceFileLoader("repos", str(Path(sys.argv[1]) / "repos"))
spec = importlib.util.spec_from_loader("repos", loader); m = importlib.util.module_from_spec(spec); loader.exec_module(m)
mode = sys.argv[3] if len(sys.argv) > 3 else ""
if mode.startswith("peer="):   # repos loads its sibling bin/ci-provider from CI_PROVIDER: the seam patched here
    m.CI_PROVIDER = Path(mode[5:]) / "bin" / "ci-provider"
if mode == "notool":   # common.tool() finds nothing: repos never asks it for its own sibling (review 2026-10-21, 13)
    m.common.tool = lambda name: None
if mode == "count":
    real, n = m.git, []
    def counting(repo, *args):
        n.append(args)
        return real(repo, *args)
    m.git = counting
    m.ci_state(Path(sys.argv[2]), {})
    print(sum(1 for a in n if a == ("show", "origin/main:.github/workflows/check.yml")))
elif mode == "gap":   # bin/repos' report of a pull_request check.yml with no .github/ci/line
    print(m.ci_line_gap(Path(sys.argv[2])))
elif mode == "onpr":   # bin/repos' reading of a workflow's `on:`: argv[2] is the file
    print(m.runs_on_pull_request(Path(sys.argv[2]).read_text()))
elif mode == "doc":
    import re
    src = Path(m.__file__).read_text()   # bin/repos is a source shim since B6: its __file__ is the module's copy
    body = src[src.index("def ci_state"):src.index("\ndef ", src.index("def ci_state") + 1)]
    outs = set(re.findall(r'return f?"((?:ci|NO CI)[^"{]*)', body))
    print(sorted(o.rstrip(" (") for o in outs if o.rstrip(" (") not in m.__doc__))
else:
    print(m.ci_state(Path(sys.argv[2]), {}))
PY
R="$T/s5"   # circleci on origin/main, no check.yml there
mkdir -p "$T/absent/bin"
check "$(python3 "$T/cistate.py" "$B" "$R" "peer=$T/absent")" "ci: ci-provider unloadable (FileNotFoundError: [Errno 2] No such file or directory: '$T/absent/bin/ci-provider')" "ci-provider missing: a line, not a crash (D, 13)"
mkdir -p "$T/raising/bin"; echo 'raise RuntimeError("boom")' > "$T/raising/bin/ci-provider"
check "$(python3 "$T/cistate.py" "$B" "$R" "peer=$T/raising")" "ci: ci-provider unloadable (RuntimeError: boom)" "ci-provider raising on load: the same (D, 13)"
check "$(python3 "$T/cistate.py" "$B" "$R" notool)" "ci ok (circleci)" "common.tool() finding nothing: repos still loads its sibling, never a silent Actions (13)"
R="$T/u9"; newrepo "$R"; git -C "$R" update-ref refs/remotes/origin/main main
check "$(python3 "$T/cistate.py" "$B" "$R" count)" "1" "check.yml read once per repo (D)"
R="$T/u10"; newrepo "$R"
echo '{"provider": "circleci", "check": "sh check.sh"}' > "$R/.github/ci.json"; commit "$R" "ci.json says circleci"
git -C "$R" update-ref refs/remotes/origin/main HEAD
check "$(python3 "$T/cistate.py" "$B" "$R")" "ci lacks automerge.yml" "ci.json circleci, check.yml on main: Actions runs it, read as Actions CI (N)"
git -C "$R" rm -q .github/workflows/check.yml; commit "$R" "no check.yml"; git -C "$R" update-ref refs/remotes/origin/main HEAD
check "$(python3 "$T/cistate.py" "$B" "$R")" "NO CI (circleci, no .circleci/config.yml)" "…nothing runs: NO CI (N)"
check "$(python3 "$T/cistate.py" "$B" "$R" doc)" "[]" "bin/repos' docstring names every ci_state output (M)"
check "$(grep -c '"actions"|"self-hosted"|"circleci"' "$CP")" "1" "ci-provider's header gives ci.json's three providers (M)"

echo "bin/repos flags a pull_request check.yml with no .github/ci/line (2026-12-19)"
GAP="NO .github/ci/line (check runs the local line)"
R="$T/g1"; newrepo "$R"
check "$(python3 "$T/cistate.py" "$B" "$R" gap)" "$GAP" "check.yml on pull_request, no ci/line on origin/main: flagged"
check "$(python3 "$T/cistate.py" "$B" "$R")" "ci lacks automerge.yml" "…beside ci_state's own word, which is unchanged"
mkdir -p "$R/.github/ci"; echo "sh check.sh" > "$R/.github/ci/line"
check "$(python3 "$T/cistate.py" "$B" "$R" gap)" "$GAP" "ci/line only in the checkout: still flagged (GitHub runs origin/main)"
commit "$R" "ci/line"; git -C "$R" update-ref refs/remotes/origin/main HEAD
check "$(python3 "$T/cistate.py" "$B" "$R" gap)" "" "ci/line on origin/main: nothing to say"
R="$T/g2"; newrepo "$R"; mkdir -p "$R/.github/ci"; printf '#!/bin/sh\n' > "$R/.github/ci/share.sh"
commit "$R" "share.sh"; git -C "$R" update-ref refs/remotes/origin/main HEAD
check "$(python3 "$T/cistate.py" "$B" "$R" gap)" "" "a share.sh answers the line: nothing to say"
R="$T/g3"; newrepo "$R"
printf 'name: check\non:\n  push:\n    branches: [main]\njobs:\n  check:\n    if: github.event_name != '"'"'pull_request'"'"'\n    runs-on: ubuntu-latest\n    steps:\n      - run: sh check.sh\n' > "$R/.github/workflows/check.yml"
commit "$R" "push only"; git -C "$R" update-ref refs/remotes/origin/main HEAD
check "$(python3 "$T/cistate.py" "$B" "$R" gap)" "" "a check.yml that does not run on pull_request: nothing to say"
git -C "$R" rm -q .github/workflows/check.yml; commit "$R" "no check.yml"; git -C "$R" update-ref refs/remotes/origin/main HEAD
check "$(python3 "$T/cistate.py" "$B" "$R" gap)" "" "no check.yml (CircleCI or none): nothing to say"
R="$T/g4"; newrepo "$R"; git -C "$R" update-ref -d refs/remotes/origin/main
check "$(python3 "$T/cistate.py" "$B" "$R" gap)" "" "no origin/main: nothing to say"
R="$T/g5"; newrepo "$R"; "$CP" "$R" --to actions > /dev/null 2>&1; commit "$R" "switch"; git -C "$R" update-ref refs/remotes/origin/main HEAD
check "$(python3 "$T/cistate.py" "$B" "$R" gap)" "" "a repo ci-provider switched: carries the file it wrote, so is not flagged"

R="$T/g6"; newrepo "$R"; mkdir -p "$R/.github/ci"; cp "$TPL/.github/ci/line" "$R/.github/ci/line"
commit "$R" "template ci/line"; git -C "$R" update-ref refs/remotes/origin/main HEAD
check "$(python3 "$T/cistate.py" "$B" "$R" gap)" ".github/ci/line UNFILLED (check runs the local line)" "the template's unfilled ci/line: flagged"
printf 'on: [push]  # pull_request later\n' > "$T/w1.yml"
check "$(python3 "$T/cistate.py" "$B" "$T/w1.yml" onpr)" "False" "on:'s trailing comment naming pull_request: not an event"
printf "on:\n  push:\n    paths: ['docs/pull_request.md']\n" > "$T/w2.yml"
check "$(python3 "$T/cistate.py" "$B" "$T/w2.yml" onpr)" "False" "a path named pull_request under push: not an event"
printf 'on: [push, pull_request]\n' > "$T/w3.yml"
check "$(python3 "$T/cistate.py" "$B" "$T/w3.yml" onpr)" "True" "the flat list form"
printf 'on:\n  pull_request_target:\n' > "$T/w4.yml"
check "$(python3 "$T/cistate.py" "$B" "$T/w4.yml" onpr)" "False" "pull_request_target: not pull_request"

echo "the move to wharf: the runner Mac's keys, absent (2026-10-20)"
mkdir -p "$T/aside"; W="$(cfg_own wharf)" && mv "${W:?}"/* "$T/aside/"
R="$T/v1"; newrepo "$R"; cp "$R/.github/workflows/check.yml" "$T/v1.ubuntu.yml"; : > "$T/gh/calls"; rm -f "$T/ssh/argv"
"$CP" "$R" --to self-hosted > "$T/out" 2>&1; check "$?" "2" "--to self-hosted with no labels key: refused"
grep -q "ci-runner-labels" "$T/out"; check "$?" "0" "…naming the file to write"
grep -q 'Traceback' "$T/out"; check "$?" "1" "…not a traceback"
check "$(shasum < "$R/.github/workflows/check.yml")" "$(shasum < "$T/v1.ubuntu.yml")" "…check.yml untouched"
check "$(wc -l < "$T/gh/calls" | tr -d ' ')" "0" "…GitHub not asked"
"$CP" "$R" --runner status > "$T/out" 2>&1; check "$?" "2" "--runner status with no keys: refused"
grep -q "ci-runner-ssh\|ci-runner-labels" "$T/out"; check "$?" "0" "…naming a file to write"
"$CP" "$R" --runner install > /dev/null 2>&1; check "$?" "2" "--runner install: refused"
"$CP" "$R" --runner remove > /dev/null 2>&1; check "$?" "2" "--runner remove: refused"
check "$(test -e "$T/ssh/argv" && echo ssh || echo none)" "none" "…no ssh"
"$CP" "$R" --to circleci > /dev/null 2>&1; check "$?" "0" "--to circleci needs no runner key"
"$CP" "$R" --to actions > /dev/null 2>&1; check "$?" "0" "…nor --to actions"
"$CP" "$R" > /dev/null 2>&1; check "$?" "0" "…nor status"
cp "$T/aside/ci-runner-labels" "$(cfg_own wharf)/"
"$CP" "$R" --to self-hosted > "$T/out" 2>&1; check "$?" "0" "labels without the user key: --to self-hosted works"
grep -q 'runner Mac as the runner.s user' "$T/out"; check "$?" "0" "…the user left unnamed"
printf 'self-hosted\nmacOS\n' > "$(cfg_own wharf/ci-runner-labels)"
"$CP" "$R" --to self-hosted > "$T/out" 2>&1; check "$?" "2" "labels with none of the Mac's own: refused"
mv "$T/aside/"* "$(cfg_own wharf)/"

echo "the move to wharf: what the published file names, and files from before the move"
R="$T/v2"; newrepo "$R"; grep '^ *#' "$R/.github/workflows/check.yml" > "$T/v2.before"
"$CP" "$R" --to self-hosted > /dev/null 2>&1
check "$(grep '^ *#' "$R/.github/workflows/check.yml" | grep -vxF -f "$T/v2.before" | grep -ci 'laptop\|ci-runner\| as ci\b')" "0" "the comment it adds to check.yml names no machine or user: only runs-on does"
python3 - "$R/.github/workflows/check.yml" <<'PY'
import sys; p=sys.argv[1]; t=open(p).read()
open(p,"w").write(t.replace("runs-on: [self-hosted, macOS]", "runs-on: [self-hosted, macOS, othermac]", 1))
PY
"$CP" "$R" > "$T/out" 2>&1; grep -q 'self-hosted (ci.json)' "$T/out"; check "$?" "0" "a file on another Mac's labels is still self-hosted"
grep -q 'no online runner labelled self-hosted, macOS, othermac' "$T/out"; check "$?" "0" "…and status asks for the file's labels, not the key's"
"$CP" "$R" --to self-hosted > /dev/null 2>&1; check "$?" "2" "…but not this config's form: a re-run holds it as a hand edit (review 2026-10-21, 4)"
"$CP" "$R" --to self-hosted --force > /dev/null 2>&1; check "$?" "0" "…--force takes it"
check "$(grep -c 'runs-on: \[self-hosted, macOS\]' "$R/.github/workflows/check.yml")" "1" "…and writes what the repo needs"
rm "$R/.github/ci.json"
"$CP" "$R" > "$T/out" 2>&1; grep -q 'self-hosted (inferred' "$T/out"; check "$?" "0" "this config's literal form, no ci.json: self-hosted inferred"
sed 's/runs-on: \[self-hosted, macOS\]/runs-on: [self-hosted, macOS, oldmac]/' "$R/.github/workflows/check.yml" > "$T/v2.yml" && mv "$T/v2.yml" "$R/.github/workflows/check.yml"
"$CP" "$R" > "$T/out" 2>&1; grep -q 'actions (inferred' "$T/out"; check "$?" "0" "another Mac's labels, no ci.json: not this config's runner, read as actions (review 2026-10-21, 5)"
R="$T/v3"; newrepo "$R"; "$CP" "$R" --to circleci > /dev/null 2>&1
python3 - "$R/.circleci/config.yml" <<'PY'
import sys; p=sys.argv[1]; t=open(p).read()
open(p,"w").write(t.replace("# GENERATED by wharf's ci-provider", "# GENERATED by _overlay bin/ci-provider", 1))
PY
"$CP" "$R" --compose > "$T/out" 2>&1; check "$?" "0" "a config.yml composed before the move reads as generated"
check "$(head -1 "$R/.circleci/config.yml" | cut -c1-34)" "# GENERATED by wharf's ci-provider" "…recomposed under the new marker"

echo "the variable form: runs-on from a repository variable (regatta#53's), 2026-10-20"
echo '{"strict": false, "contexts": ["check"]}' > "$T/gh/rsc.json"; rm -rf "$T/gh/vars"
VARLINE="runs-on: \${{ fromJSON(vars.CI_RUNS_ON || '\"ubuntu-latest\"') }}"
R="$T/w1"; newrepo "$R"; mkdir -p "$R/.helloworld"; cp "$R/.github/workflows/check.yml" "$T/w1.ubuntu.yml"
"$CP" "$R" --to self-hosted > "$T/out" 2>&1; check "$?" "0" "a repo with a public twin (.helloworld/): --to self-hosted"
check "$(grep -cxF "    $VARLINE" "$R/.github/workflows/check.yml")" "1" "…runs-on reads CI_RUNS_ON, ubuntu-latest where unset"
check "$(diff "$T/w1.ubuntu.yml" "$R/.github/workflows/check.yml" | grep '^>' | grep -ci 'laptop\|\[self-hosted\|"self-hosted"')" "0" "…and nothing it writes names the machine or its labels"
check "$(yamlread "$R/.github/workflows/check.yml" 'd["jobs"]["check"]["runs-on"]')" \
      "\${{ fromJSON(vars.CI_RUNS_ON || '\"ubuntu-latest\"') }}" "…a YAML string Actions evaluates"
grep -q 'sets CI_RUNS_ON to \["self-hosted","macOS","laptop"\]' "$T/out"; check "$?" "0" "…the next step names the variable and its value"
grep -q 'runs on ubuntu-latest, hosted' "$T/out"; check "$?" "0" "…and says the check runs hosted until then"
"$CP" "$R" --to self-hosted > /dev/null 2>&1; check "$?" "0" "a re-run: the variable form is no extra"
rm -rf "$R/.helloworld"
"$CP" "$R" --to self-hosted > /dev/null 2>&1
check "$(grep -cxF "    $VARLINE" "$R/.github/workflows/check.yml")" "1" "…and keeps the form without .helloworld/, read from check.yml"
rm "$R/.github/ci.json"; "$CP" "$R" > "$T/out" 2>&1
grep -q 'self-hosted (inferred' "$T/out"; check "$?" "0" "without ci.json, the variable form is inferred self-hosted"
"$CP" "$R" --to actions > /dev/null 2>&1; check "$?" "0" "variable form → actions"
check "$(shasum < "$R/.github/workflows/check.yml")" "$(shasum < "$T/w1.ubuntu.yml")" "…the ubuntu file back, byte for byte"
R="$T/w2"; newrepo "$R"
"$CP" "$R" --to self-hosted --runs-on-var MAC_LABELS > /dev/null 2>&1; check "$?" "0" "--runs-on-var NAME on a private-only repo"
check "$(grep -c 'vars.MAC_LABELS ||' "$R/.github/workflows/check.yml")" "1" "…reads that variable"
R="$T/w3"; newrepo "$R"
"$CP" "$R" --to self-hosted --runs-on-var 'GITHUB_X' > "$T/out" 2>&1; check "$?" "2" "a GITHUB_ variable name: refused"
"$CP" "$R" --to self-hosted --runs-on-var '9x' > /dev/null 2>&1; check "$?" "2" "…and one starting with a digit"
"$CP" "$R" --to actions --runs-on-var X > /dev/null 2>&1; check "$?" "2" "--runs-on-var without --to self-hosted: an error"
"$CP" "$R" --to self-hosted > /dev/null 2>&1
check "$(grep -c 'runs-on: \[self-hosted, macOS\]' "$R/.github/workflows/check.yml")" "1" "no twin, no flag: the literal labels, as before"

echo "the variable form: status and the runner (fake gh, fake ssh)"
R="$T/w4"; newrepo "$R"; mkdir -p "$R/.helloworld"; "$CP" "$R" --to self-hosted > /dev/null 2>&1
echo '{"total_count":1,"runners":[{"id":9,"name":"laptop","status":"online","labels":[{"name":"self-hosted"},{"name":"macOS"},{"name":"laptop"}]}]}' > "$T/gh/runners.json"
"$CP" "$R" > "$T/out" 2>&1; grep -q 'runs-on variable CI_RUNS_ON is unset' "$T/out"; check "$?" "0" "status: the variable unset, said"
: > "$T/gh/calls"
"$CP" "$R" --runner install --dry-run > "$T/out" 2>&1; check "$?" "0" "--runner install --dry-run"
grep -q 'would create variable CI_RUNS_ON: None → \["self-hosted","macOS","laptop"\]' "$T/out"; check "$?" "0" "…says it would create the variable"
check "$(grep -c -- '-X POST\|-X PATCH' "$T/gh/calls")" "0" "…and writes nothing"
"$CP" "$R" --runner install > "$T/out" 2>&1; check "$?" "0" "--runner install"
check "$(python3 -c "import json; d=json.load(open('$T/gh/vars/CI_RUNS_ON.json')); print(d['name'], d['value'])")" 'CI_RUNS_ON ["self-hosted","macOS","laptop"]' "…POSTs the variable: the labels key's labels"
grep -q 'variable CI_RUNS_ON: \["self-hosted","macOS","laptop"\] (read back)' "$T/out"; check "$?" "0" "…and reads it back"
check "$(grep -n 'runner laptop online\|variable CI_RUNS_ON:' "$T/out" | cut -d: -f2 | tr '\n' '|')" "  GitHub|  variable CI_RUNS_ON|" "…only once the runner is online"
: > "$T/gh/calls"; "$CP" "$R" --runner install > "$T/out" 2>&1
grep -q 'variable CI_RUNS_ON already' "$T/out"; check "$?" "0" "a second install: the variable already right"
check "$(grep -c -- '-X POST repos/acme/demo/actions/variables\|-X PATCH' "$T/gh/calls")" "0" "…nothing written"
echo '{"name":"CI_RUNS_ON","value":"[\"self-hosted\",\"macOS\",\"othermac\"]"}' > "$T/gh/vars/CI_RUNS_ON.json"
"$CP" "$R" > "$T/out" 2>&1
grep -q 'runs-on variable CI_RUNS_ON: \["self-hosted","macOS","othermac"\]' "$T/out"; check "$?" "0" "status reads the variable"
grep -q 'no online runner labelled self-hosted, macOS, othermac' "$T/out"; check "$?" "0" "…and asks the runners for its labels"
"$CP" "$R" --runner install > "$T/out" 2>&1; check "$?" "0" "a variable holding other labels"
check "$(grep -c -- '-X PATCH repos/acme/demo/actions/variables/CI_RUNS_ON' "$T/gh/calls")" "1" "…is PATCHed"
grep -q 'rollback: gh api -X PATCH repos/acme/demo/actions/variables/CI_RUNS_ON' "$T/out"; check "$?" "0" "…and the PATCH that undoes it printed"
"$CP" "$R" > "$T/out" 2>&1; grep -q 'no online runner labelled' "$T/out"; check "$?" "1" "status: the variable's labels online, no warning"
cp "$T/gh/vars/CI_RUNS_ON.json" "$T/ci_runs_on.json"; echo '{"name":"CI_RUNS_ON","value":"[]"}' > "$T/gh/vars/CI_RUNS_ON.json"
echo '{"total_count":0,"runners":[]}' > "$T/gh/runners.json"
"$CP" "$R" > "$T/out" 2>&1; grep -q 'runs-on variable CI_RUNS_ON is not a JSON label list' "$T/out"; check "$?" "0" "status: the variable an empty list, said"
grep -q 'no online runner labelled' "$T/out"; check "$?" "1" "…and no warning naming no labels"
mv "$T/ci_runs_on.json" "$T/gh/vars/CI_RUNS_ON.json"
echo '{"total_count":0,"runners":[]}' > "$T/gh/runners.json"; : > "$T/gh/calls"
"$CP" "$R" --runner remove > "$T/out" 2>&1; check "$?" "0" "--runner remove"
grep -q 'gh api -X DELETE repos/acme/demo/actions/variables/CI_RUNS_ON' "$T/out"; check "$?" "0" "…prints the variable's DELETE"
check "$(grep -c -- '-X DELETE' "$T/gh/calls")" "0" "…and never runs it"
check "$(test -e "$T/gh/vars/CI_RUNS_ON.json" && echo kept || echo gone)" "kept" "…the variable kept"
R="$T/w5"; newrepo "$R"; "$CP" "$R" --to self-hosted > /dev/null 2>&1; : > "$T/gh/calls"
"$CP" "$R" --runner install --dry-run > /dev/null 2>&1
check "$(grep -c 'actions/variables' "$T/gh/calls")" "0" "the literal form: no variable read or written"
rm -rf "$T/gh/vars"

echo "a fleet: another runner Mac by --host, an Intel one, a further instance (2026-10-27)"
RH="$T/ssh/home"  # the fake runner Mac's home: one name, so no line reads as a machine path
R="$T/w6"; newrepo "$R"; mkdir -p "$R/.helloworld"; "$CP" "$R" --to self-hosted > /dev/null 2>&1
rm -rf "$T/ssh/home/actions-runners/acme" "$DIST"/actions-runner-osx-*; : > "$T/ssh/argv"; : > "$T/ssh/curl"
mkdir -p "$T/gh/vars"; echo '{"name":"CI_RUNS_ON","value":"[\"self-hosted\",\"macOS\",\"laptop\"]"}' > "$T/gh/vars/CI_RUNS_ON.json"
LAPTOP='{"id":9,"name":"laptop","status":"online","labels":[{"name":"self-hosted"},{"name":"macOS"},{"name":"laptop"}]}'
OLDMAC='{"id":10,"name":"oldmac","status":"online","labels":[{"name":"self-hosted"},{"name":"macOS"},{"name":"X64"},{"name":"fleet"}]}'
echo "{\"total_count\":2,\"runners\":[$LAPTOP,$OLDMAC]}" > "$T/gh/runners.json"
FLEET="--host old-ci --name oldmac --labels self-hosted,macOS,fleet"
FAKE_ARCH=x86_64 "$CP" "$R" --runner install $FLEET > "$T/out" 2>&1; check "$?" "2" "an Intel Mac, not configured, no tarball: fetched (here it fails)"
grep -q 'on the runner Mac as the runner.s user,' "$T/out"; check "$?" "0" "…the trust warning never names the key's user for another Mac"
"$CP" "$R" --runner install --dry-run --host ci@old-ci --name oldmac --labels self-hosted,macOS,fleet > "$T/out" 2>&1
grep -q 'on the runner Mac as ci,' "$T/out"; check "$?" "0" "…and names the user --host logs in as"
check "$(grep -c 'releases/download/v2.339.1/actions-runner-osx-x64-2.339.1.tar.gz' "$T/ssh/curl")" "1" "…the pinned osx-x64 build"
check "$(grep -cx 'old-ci' "$T/ssh/argv")" "2" "…over ssh to --host, probe and install"
check "$(grep -c "oldmac fleet\$" "$T/ssh/argv")" "2" "…each call naming --name and --labels' own"
: > "$T/ssh/curl"; FAKE_ARCH=ppc "$CP" "$R" --runner install $FLEET > "$T/out" 2>&1; check "$?" "2" "an architecture with no pinned build: refused"
grep -q "no runner build is pinned for it" "$T/out"; check "$?" "0" "…saying so"
check "$(wc -l < "$T/ssh/curl" | tr -d ' ')" "0" "…before any download"
fakerunner "$RH/actions-runners/acme/demo" fleet; touch "$RH/actions-runners/acme/demo/.runner"
: > "$T/gh/calls"; FAKE_ARCH=ppc "$CP" "$R" --runner install $FLEET > "$T/out" 2>&1; check "$?" "0" "configured already: no build needed, whatever the architecture"
grep -q 'variable CI_RUNS_ON left at \["self-hosted","macOS","laptop"\]: registered runner laptop carries its labels' "$T/out"; check "$?" "0" "…the variable, served by another online runner, left as it is"
check "$(grep -c -- '-X PATCH\|-X POST repos/acme/demo/actions/variables' "$T/gh/calls")" "0" "…nothing written"
grep -q "value='\[\"self-hosted\",\"macOS\",\"fleet\"\]'" "$T/out"; check "$?" "0" "…and the PATCH that would route it printed"
echo "{\"total_count\":2,\"runners\":[${LAPTOP/online/offline},$OLDMAC]}" > "$T/gh/runners.json"; : > "$T/gh/calls"
"$CP" "$R" --runner install $FLEET > "$T/out" 2>&1; check "$?" "0" "the variable's runner registered but offline (asleep)"
check "$(grep -c -- '-X PATCH' "$T/gh/calls")" "0" "…still the fleet: the variable left (review 2026-10-27)"
python3 - "$CP" > "$T/out" 2>&1 <<'PY'; check "$?" "2" "the runner list unread: the variable is never written on a guess"
import importlib.machinery, importlib.util, sys
l = importlib.machinery.SourceFileLoader("cp", sys.argv[1]); s = importlib.util.spec_from_loader("cp", l)
m = importlib.util.module_from_spec(s); l.exec_module(m)
m.runners_of = lambda s: (None, "HTTP 403")
try:
    m.served("acme/demo", '["self-hosted","macOS","laptop"]', "oldmac")
except m.Refusal as e:
    print(e); sys.exit(2)
PY
grep -q "could not read acme/demo's runners (HTTP 403)" "$T/out"; check "$?" "0" "…and says so"
python3 - "$CP" > "$T/out" 2>&1 <<'PY'; check "$?" "0" "a bare label in the variable (no JSON): fromJSON fails on it, so it routes nowhere"
import importlib.machinery, importlib.util, sys
l = importlib.machinery.SourceFileLoader("cp", sys.argv[1]); s = importlib.util.spec_from_loader("cp", l)
m = importlib.util.module_from_spec(s); l.exec_module(m)
m.variable = lambda s, v: ("box1", None)
m.runners_of = lambda s: ([{"name": "other", "labels": [{"name": "box1"}]}], None)
m.set_variable = lambda s, v, labels, dry: print("set %s %s" % (v, ",".join(labels)))
m.route_variable("acme/demo", "CI_RUNS_ON", m.Target("h", ("self-hosted", "macOS", "box1"), "box1", 1), True)
print("served=%s" % m.served("acme/demo", "box1", "box1"))
print("caps=%s" % sorted(m.variable_labels("box1")))
PY
grep -qF "set CI_RUNS_ON self-hosted,macOS,box1" "$T/out"; check "$?" "0" "…install sets it (landing review 2026-11-01), never 'already routes'"
grep -qF "served=[]" "$T/out"; check "$?" "0" "…no other runner serves it"
grep -qF "caps=['box1']" "$T/out"; check "$?" "0" "…while caps still reads \${{ vars.X }}'s bare label"
python3 - "$CP" > "$T/out" 2>&1 <<'PY'; check "$?" "0" "the host-write scan reads a block list holding self-hosted beside an expression"
import importlib.machinery, importlib.util, sys
l = importlib.machinery.SourceFileLoader("cp", sys.argv[1]); s = importlib.util.spec_from_loader("cp", l)
m = importlib.util.module_from_spec(s); l.exec_module(m)
t = "jobs:\n  a:\n    runs-on:\n      - self-hosted\n      - ${{ matrix.h }}\n    steps: []\n"
print(m.runs_on_runner_mac(t, None), m.runs_on_runner_mac(t.replace("self-hosted", "ubuntu-latest"), None))
PY
check "$(tail -1 "$T/out")" "True False" "…and not one without it (landing review 2026-11-01)"
echo "{\"total_count\":1,\"runners\":[$OLDMAC]}" > "$T/gh/runners.json"
"$CP" "$R" --runner install $FLEET > "$T/out" 2>&1; check "$?" "0" "no other runner registered with the variable's labels"
check "$(python3 -c "import json; print(json.load(open('$T/gh/vars/CI_RUNS_ON.json'))['value'])")" '["self-hosted","macOS","fleet"]' "…routed to this runner's labels"
NEWMAC='{"id":11,"name":"newmac","status":"online","labels":[{"name":"self-hosted"},{"name":"macOS"},{"name":"newmac"},{"name":"fleet"}]}'
echo "{\"total_count\":1,\"runners\":[$NEWMAC]}" > "$T/gh/runners.json"; : > "$T/gh/calls"
"$CP" "$R" --runner install --host old-ci --name newmac --labels self-hosted,macOS,newmac,fleet > "$T/out" 2>&1; check "$?" "0" "a newcomer whose labels cover the variable's"
grep -q 'variable CI_RUNS_ON already routes to \["self-hosted","macOS","fleet"\]: newmac carries its labels' "$T/out"; check "$?" "0" "…joins the fleet the variable names"
check "$(grep -c -- '-X PATCH' "$T/gh/calls")" "0" "…never narrowed to it (review 2026-10-27)"
R2="$T/w7"; newrepo "$R2"; git -C "$R2" remote set-url origin https://github.com/acme/demo-2.git
fakerunner "$RH/actions-runners/acme/demo-2" second; printf '{"gitHubUrl": "https://github.com/acme/demo"}' > "$RH/actions-runners/acme/demo-2/.runner"
"$CP" "$R2" --runner status > "$T/out" 2>&1; check "$?" "2" "acme/demo-2's own folder holding acme/demo's 2nd runner: refused"
grep -q 'status actions.runner' "$T/out"; check "$?" "1" "…its svc.sh never run"
rm -rf "$RH/actions-runners/acme/demo-2"
fakerunner "$RH/actions-runners/acme/demo-2" other; printf '{"gitHubUrl": "https://github.com/acme/demo-2"}' > "$RH/actions-runners/acme/demo-2/.runner"
"$CP" "$R" --runner status --instance 2 > "$T/out" 2>&1; check "$?" "2" "--instance 2 where acme/demo-2's own runner lives: refused"
grep -q "holds another repo's runner" "$T/out"; check "$?" "0" "…saying whose"
grep -q 'status actions.runner' "$T/out"; check "$?" "1" "…its svc.sh never run"
rm -rf "$RH/actions-runners/acme/demo-2"
"$CP" "$R" --runner status --host old-ci > /dev/null 2>&1; check "$?" "2" "--host without --name: an error (two Macs would share a name)"
echo "{\"total_count\":1,\"runners\":[$OLDMAC]}" > "$T/gh/runners.json"
printf 'LANG=C.UTF-8\n' > "$RH/actions-runners/acme/demo/.env"; printf '1\t0\tactions.runner.acme-demo.laptop\n' > "$T/ssh/loaded"; : > "$T/ssh/svc"
FAKE_LOCALES="C en_US.UTF-8" "$CP" "$R" --runner install $FLEET > "$T/out" 2>&1; check "$?" "0" "a runner whose LANG is no locale on its Mac (C.UTF-8 on macOS 12)"
check "$(cat "$RH/actions-runners/acme/demo/.env")" "LANG=en_US.UTF-8" "…takes an installed UTF-8 one (2026-10-27)"
check "$(tr '\n' ' ' < "$T/ssh/svc")" "stopped started " "…and restarts, so the jobs read it"
grep -q 'LANG C.UTF-8 is no locale here: en_US.UTF-8' "$T/out"; check "$?" "0" "…saying so"
: > "$T/ssh/svc"; "$CP" "$R" --runner install $FLEET > /dev/null 2>&1
check "$(cat "$RH/actions-runners/acme/demo/.env"; grep -c stopped "$T/ssh/svc")" "LANG=en_US.UTF-8
0" "an installed LANG: left as it is, no restart"
printf 'OTHER=1\n' > "$RH/actions-runners/acme/demo/.env"; : > "$T/ssh/svc"
FAKE_LOCALES="C en_US.UTF-8" "$CP" "$R" --runner install $FLEET > "$T/out" 2>&1; check "$?" "0" "a runner with no LANG at all (C too)"
check "$(tr '\n' ' ' < "$RH/actions-runners/acme/demo/.env")" "OTHER=1 LANG=en_US.UTF-8 " "…gains an installed UTF-8 one, the rest kept"
printf 'LANG=xx_XX.UTF-8\n' > "$RH/actions-runners/acme/demo/.env"
FAKE_LOCALES="C" "$CP" "$R" --runner install $FLEET > "$T/out" 2>&1; check "$?" "0" "no UTF-8 locale on the Mac at all"
grep -q 'neither en_US.UTF-8 nor C.UTF-8 is installed: jobs run in C' "$T/out"; check "$?" "0" "…said, never silent"
"$CP" "$R" --runner status --instance 2 > "$T/out" 2>&1; check "$?" "0" "--instance 2: status"
grep -q 'not configured: .*actions-runners/acme/demo-2$' "$T/out"; check "$?" "0" "…in <repo>-2"
grep -q "acme/demo's runner laptop-2 " "$T/out"; check "$?" "0" "…named <name>-2"
"$CP" "$R" --host old-ci > /dev/null 2>&1; check "$?" "2" "--host without --runner: an error"
"$CP" "$R" --runner status --instance 0 > /dev/null 2>&1; check "$?" "2" "--instance 0: an error"
"$CP" "$R" --runner status --name -x > /dev/null 2>&1; check "$?" "2" "a --name starting with '-': an error"
"$CP" "$R" --runner status --labels macOS,fleet > "$T/out" 2>&1; check "$?" "2" "--labels without self-hosted: refused"
echo '{"total_count":0,"runners":[]}' > "$T/gh/runners.json"; rm -rf "$T/gh/vars" "$T/ssh/home/actions-runners/acme"

echo "the review of 2026-10-21: what every rendered file names (1, 2)"
# Private words through helloworld's own list and matcher, where one is installed (its own lookup,
# under the caller's config dir): the scan prints counts, never a word. CI has none: said, skipped.
cat > "$T/wordscan.py" <<'PY'
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("hw", sys.argv[1])
spec = importlib.util.spec_from_loader("hw", loader); m = importlib.util.module_from_spec(spec); loader.exec_module(m)
try:
    _, words = m.wordlist()
except m.Refused:
    print("no list"); sys.exit(0)
rx = m.words_regex(words)
print(" ".join(str(len(m.text_hits(open(f, encoding="utf-8").read(), rx, only={"private word"}))) for f in sys.argv[2:]))
PY
R="$T/x1"; newrepo "$R"; mkdir -p "$R/.helloworld"; "$CP" "$R" --to self-hosted > /dev/null 2>&1
R2="$T/x1c"; newrepo "$R2"; "$CP" "$R2" --to circleci > /dev/null 2>&1
HW="$M/../helloworld/bin/helloworld"
SCANNED=("$TPL/.github/workflows/check.yml" "$M/templates/ci/circleci-check.yml" "$R/.github/workflows/check.yml" "$R2/.circleci/parts/check.yml" "$R2/.circleci/config.yml")
if [ -f "$HW" ]; then
  if [ -n "$CALLER_CONFIG" ]; then hits=$(REGATTA_CONFIG="$CALLER_CONFIG" python3 "$T/wordscan.py" "$HW" "${SCANNED[@]}")
  else hits=$(env -u REGATTA_CONFIG python3 "$T/wordscan.py" "$HW" "${SCANNED[@]}"); fi
  if [ "$hits" = "no list" ]; then echo "  skip the private-word scan: no private word list here (helloworld's lookup)"
  else check "$hits" "0 0 0 0 0" "the templates, a variable-form check.yml and a composed CircleCI config hold no private word (1, 2)"; fi
else echo "  skip the private-word scan: helloworld is not in this checkout"; fi
check "$(grep -c "a self-hosted runner on a Mac of one's own" "$TPL/.github/workflows/check.yml")" "1" "the template's header names the runner generically (1)"
check "$(grep -c "^# wharf's templates/ci/circleci-check.yml" "$R2/.circleci/parts/check.yml")" "1" "the CircleCI part names wharf's template (2)"
python3 - "$R2/.circleci/parts/check.yml" <<'PY'
import sys; p = sys.argv[1]; t = open(p).read().split("\n")
t[1] = "# an older header's wording, from wherever the template lived then"
open(p, "w").write("\n".join(t))
PY
"$CP" "$R2" --to actions > /dev/null 2>&1; check "$?" "0" "a part whose header reads otherwise is still the template's: comments are no difference (2)"

echo "the review of 2026-10-21: runs-on is the tool's only in its own two forms (3, 4, 5)"
echo '{"strict": false, "contexts": ["check"]}' > "$T/gh/rsc.json"; echo '{"statuses":[]}' > "$T/gh/status.json"; rm -rf "$T/gh/vars"
echo '{"total_count":0,"runners":[]}' > "$T/gh/runners.json"
setruns() { # setruns <repo> <value>: check.yml's first runs-on line set to value, by hand
  python3 - "$1/.github/workflows/check.yml" "$2" <<'PY'
import re, sys; p, v = sys.argv[1], sys.argv[2]
t = open(p, newline="").read()
open(p, "w", newline="").write(re.sub(r"(?m)^( *)runs-on: [^\r\n]*", lambda m: m.group(1) + "runs-on: " + v, t, count=1))
PY
}
R="$T/x4"; newrepo "$R"; setruns "$R" "[self-hosted, linux, gpu]"; cp "$R/.github/workflows/check.yml" "$T/x4.yml"
"$CP" "$R" > "$T/out" 2>&1; grep -q 'actions (inferred' "$T/out"; check "$?" "0" "a hand-written [self-hosted, linux, gpu]: not self-hosted (4)"
"$CP" "$R" --to self-hosted > "$T/out" 2>&1; check "$?" "2" "…--to self-hosted holds it as a hand edit (4)"
"$CP" "$R" --to actions > /dev/null 2>&1; check "$?" "2" "…and so does --to actions (4)"
check "$(shasum < "$R/.github/workflows/check.yml")" "$(shasum < "$T/x4.yml")" "…check.yml untouched (4)"
"$CP" "$R" --to self-hosted --force > /dev/null 2>&1; check "$?" "0" "…--force replaces it (4)"
R="$T/x3"; newrepo "$R"; setruns "$R" '${{ fromJSON(vars.GPU_POOL) }}'
"$CP" "$R" > "$T/out" 2>&1; grep -q 'actions (inferred' "$T/out"; check "$?" "0" "runs-on reading a variable of the repo's own: not self-hosted (3)"
"$CP" "$R" --to self-hosted > /dev/null 2>&1; check "$?" "2" "…nor the tool's form: --to self-hosted holds it (3)"
setruns "$R" "\${{ fromJSON(vars.CI_RUNS_ON || '\"macos-latest\"') }}"
"$CP" "$R" > "$T/out" 2>&1; grep -q 'actions (inferred' "$T/out"; check "$?" "0" "…a near miss of the tool's shape neither (3)"
setruns "$R" '${{ fromJSON(vars.GPU_POOL) }}'
echo '{"provider": "self-hosted", "check": "sh check.sh"}' > "$R/.github/ci.json"
RD="$T/ssh/home/actions-runners/acme/demo"; rm -rf "$T/ssh/home/actions-runners/acme" "$T/ssh/home/actions-runners/acme-demo"; fakerunner "$RD" x; touch "$RD/.runner"
ONLINE='{"total_count":1,"runners":[{"id":9,"name":"laptop","status":"online","labels":[{"name":"self-hosted"},{"name":"macOS"},{"name":"laptop"}]}]}'
echo "$ONLINE" > "$T/gh/runners.json"; : > "$T/gh/calls"
"$CP" "$R" --runner install > "$T/out" 2>&1; check "$?" "0" "--runner install where runs-on reads GPU_POOL by hand (3)"
check "$(grep -c 'actions/variables' "$T/gh/calls")" "0" "…GPU_POOL never read or written: the tool did not write it (3)"
R="$T/x5"; newrepo "$R"; setruns "$R" "[macOS, laptop]"
"$CP" "$R" > "$T/out" 2>&1; grep -q 'self-hosted (inferred' "$T/out"; check "$?" "0" "[macOS, laptop], no ci.json: self-hosted, by the labels key's own label (5)"
setruns "$R" "laptop"
"$CP" "$R" > "$T/out" 2>&1; grep -q 'self-hosted (inferred' "$T/out"; check "$?" "0" "…the label alone too (5)"
setruns "$R" "[self-hosted, macOS, othermac]"
"$CP" "$R" > "$T/out" 2>&1; grep -q 'actions (inferred' "$T/out"; check "$?" "0" "…a literal naming none of its own labels is not (4, 5)"

echo "the review of 2026-10-21: a re-run keeps the file's form; the variable's next steps (6, 16, 17, 9, 7)"
rm -rf "$T/gh/vars"
R="$T/x6"; newrepo "$R"; "$CP" "$R" --to self-hosted > /dev/null 2>&1; mkdir -p "$R/.helloworld"
"$CP" "$R" --to self-hosted > /dev/null 2>&1; check "$?" "0" "a literal self-hosted file, .helloworld/ added: a re-run (6)"
check "$(grep -c 'runs-on: \[self-hosted, macOS\]' "$R/.github/workflows/check.yml")" "1" "…keeps the literal form (6)"
: > "$T/gh/calls"
"$CP" "$R" --runner install --dry-run > "$T/out" 2>&1
grep -q 'no repository variable set: check.yml.s runs-on names the labels itself' "$T/out"; check "$?" "0" "--runner install --dry-run on it: no variable, and why (16)"
"$CP" "$R" --runner install > "$T/out" 2>&1; check "$?" "0" "--runner install on it"
grep -q 'no repository variable set: check.yml.s runs-on names the labels itself' "$T/out"; check "$?" "0" "…says no variable was set, and why (16)"
check "$(grep -c 'actions/variables' "$T/gh/calls")" "0" "…and asks GitHub for none (16)"
"$CP" "$R" --to self-hosted --runs-on-var CI_RUNS_ON > "$T/out" 2>&1; check "$?" "0" "--runs-on-var switches it to the variable form (6)"
check "$(grep -cxF "    $VARLINE" "$R/.github/workflows/check.yml")" "1" "…runs-on reads CI_RUNS_ON (6)"
grep -q '^next: .*only once CI_RUNS_ON is set' "$T/out"; check "$?" "0" "…the next step: the check reaches the runner Mac only once the variable is set (6)"
"$CP" "$R" --runner install > "$T/out" 2>&1; check "$?" "0" "--runner install creates the variable"
grep -q 'rollback: gh api -X DELETE repos/acme/demo/actions/variables/CI_RUNS_ON$' "$T/out"; check "$?" "0" "…and prints the DELETE that undoes the create (17)"
FULLLINE="runs-on: \${{ fromJSON(github.event_name != 'pull_request' && vars.CI_RUNS_ON_FULL || vars.CI_RUNS_ON || '\"ubuntu-latest\"') }}"
setruns "$R" "${FULLLINE#runs-on: }"
"$CP" "$R" > "$T/out" 2>&1; grep -q 'runs-on variable CI_RUNS_ON' "$T/out"; check "$?" "0" "the split form (whole-line runs on CI_RUNS_ON_FULL): read as the variable form (2026-10-27)"
: > "$T/gh/calls"; "$CP" "$R" --runner install --dry-run > "$T/out" 2>&1; check "$?" "0" "…--runner install reads its variable"
grep -q 'would then route the repository variable CI_RUNS_ON that' "$T/out"; check "$?" "0" "…and would route CI_RUNS_ON, never CI_RUNS_ON_FULL"
"$CP" "$R" --to self-hosted > "$T/out" 2>&1; check "$?" "0" "…a re-run of --to self-hosted"
check "$(grep -cxF "    $FULLLINE" "$R/.github/workflows/check.yml")" "1" "…keeps the split form"
grep -q "# A push, the nightly run and a hand start take CI_RUNS_ON_FULL's labels" "$R/.github/workflows/check.yml"; check "$?" "0" "…and says what it does"
printf '    runs-on: ${{ fromJSON(vars.CI_RUNS_ON || %s) }}\n' "'\"ubuntu-latest\"'" > "$R/.github/workflows/automerge.yml"
"$CP" "$R" > "$T/out" 2>&1; grep -q 'CI_RUNS_ON_AUTOMERGE' "$T/out"; check "$?" "1" "an automerge.yml without its own variable: status names none"
printf '    runs-on: ${{ fromJSON(vars.CI_RUNS_ON_AUTOMERGE || vars.CI_RUNS_ON || %s) }}\n' "'\"ubuntu-latest\"'" > "$R/.github/workflows/automerge.yml"
"$CP" "$R" > "$T/out" 2>&1; grep -q "runs-on variable CI_RUNS_ON_AUTOMERGE is unset: automerge.yml takes CI_RUNS_ON's runners" "$T/out"; check "$?" "0" "automerge.yml reads CI_RUNS_ON_AUTOMERGE, unset: status says it queues with the checks (ci-queue-health)"
mkdir -p "$T/gh/vars"; echo '{"name":"CI_RUNS_ON_AUTOMERGE","value":"\"ubuntu-latest\""}' > "$T/gh/vars/CI_RUNS_ON_AUTOMERGE.json"
"$CP" "$R" > "$T/out" 2>&1; grep -qF 'runs-on variable CI_RUNS_ON_AUTOMERGE (automerge.yml): "ubuntu-latest"' "$T/out"; check "$?" "0" "…set: its value"
rm -f "$T/gh/vars/CI_RUNS_ON_AUTOMERGE.json" "$R/.github/workflows/automerge.yml"
setruns "$R" "\${{ fromJSON(github.event_name != 'pull_request' && vars.OTHER_FULL || vars.CI_RUNS_ON || '\"ubuntu-latest\"') }}"
"$CP" "$R" --runner install --dry-run > "$T/out" 2>&1; check "$?" "0" "a split form whose two names differ: --runner install --dry-run"
grep -q 'route the repository variable' "$T/out"; check "$?" "1" "…the repo's own form, its variable never this tool's"
setruns "$R" "${VARLINE#runs-on: }"
echo '{"total_count":0,"runners":[]}' > "$T/gh/runners.json"
"$CP" "$R" --runner remove > "$T/out" 2>&1; check "$?" "0" "--runner remove with the variable set"
grep -q 'repository variable CI_RUNS_ON holds \["self-hosted","macOS","laptop"\]' "$T/out"; check "$?" "0" "…says what it holds, read (9)"
touch "$RD/.runner"; rm -f "$T/gh/vars/CI_RUNS_ON.json"
"$CP" "$R" --runner remove > "$T/out" 2>&1
grep -q 'repository variable CI_RUNS_ON is unset' "$T/out"; check "$?" "0" "…unset: said so (9)"
grep -q 'still asks for' "$T/out"; check "$?" "1" "…never that it still asks for the labels (9)"
touch "$RD/.runner"; mkdir -p "$T/gh/vars"; touch "$T/gh/vars/fail"
"$CP" "$R" --runner remove > "$T/out" 2>&1
grep -q 'repository variable CI_RUNS_ON: unread' "$T/out"; check "$?" "0" "…unread: said so (9)"
touch "$RD/.runner"; echo "$ONLINE" > "$T/gh/runners.json"; : > "$T/gh/calls"
"$CP" "$R" --runner install > "$T/out" 2>&1; check "$?" "2" "the variable unread (gh failing with no output): --runner install refuses (7)"
check "$(grep -c -- '-X POST repos/acme/demo/actions/variables\|-X PATCH repos/acme/demo/actions/variables' "$T/gh/calls")" "0" "…and writes no variable (7)"
"$CP" "$R" > "$T/out" 2>&1; grep -q 'runs-on variable CI_RUNS_ON: (unread' "$T/out"; check "$?" "0" "…status says unread, not unset (7)"
rm -f "$T/gh/vars/fail"

echo "the review of 2026-10-21: the label list as YAML writes it (8, 10, 11)"
R="$T/x8"; newrepo "$R"; "$CP" "$R" --to self-hosted > /dev/null 2>&1
setruns "$R" "[self-hosted, macOS, laptop]  # the runner Mac"
"$CP" "$R" > "$T/out" 2>&1; grep -q 'no online runner labelled' "$T/out"; check "$?" "1" "a trailing comment on runs-on: its labels online, no warning (8)"
"$CP" "$R" --to self-hosted > /dev/null 2>&1; check "$?" "0" "…and a re-run takes the commented line as the tool's (8)"
setruns "$R" "[self-hosted, macOS, laptop]"
python3 -c "import sys; p=sys.argv[1]; t=open(p).read(); open(p,'w',newline='').write(t.replace('\n','\r\n'))" "$R/.github/workflows/check.yml"
"$CP" "$R" > "$T/out" 2>&1; grep -q 'no online runner labelled' "$T/out"; check "$?" "1" "CRLF line ends: no CR in the last label (8)"
setruns "$R" "['self-hosted', \"macOS\", laptop]"
"$CP" "$R" > "$T/out" 2>&1; grep -q 'no online runner labelled' "$T/out"; check "$?" "1" "quoted labels: unquoted (8)"
R="$T/x10"; newrepo "$R"; mkdir -p "$R/.helloworld"; "$CP" "$R" --to self-hosted > /dev/null 2>&1
mkdir -p "$T/gh/vars"; echo '{"name":"CI_RUNS_ON","value":"\"ubuntu-latest\""}' > "$T/gh/vars/CI_RUNS_ON.json"
echo '{"total_count":0,"runners":[]}' > "$T/gh/runners.json"
"$CP" "$R" > "$T/out" 2>&1; grep -q 'no online runner labelled' "$T/out"; check "$?" "1" "a variable holding a JSON string: hosted, no runner warning (10)"
rm -rf "$T/gh/vars"

echo "a repo's own fromJSON(vars.X || '[labels]') runs-on: status reads its default (ci-provider-fromjson-list)"
# an overlay repo's check.yml since coding-ci-linux: a `suites` job on a variable whose default is a JSON label list,
# and a gather job's literal beside it; the status warning read neither until 2026-11-06
R="$T/xl"; newrepo "$R"; "$CP" "$R" --to self-hosted > /dev/null 2>&1
LD="\${{ fromJSON(vars.CI_LINUX_RUNS_ON || '[\"self-hosted\",\"macOS\",\"box\"]') }}"
printf 'jobs:\n  suites:\n    runs-on: %s\n  check:\n    runs-on: [self-hosted, macos, BOX]   # literal\n' "$LD" > "$R/.github/workflows/check.yml"
BOX='{"total_count":1,"runners":[{"id":5,"name":"box","status":"online","labels":[{"name":"self-hosted"},{"name":"macOS"},{"name":"box"}]}]}'
mkdir -p "$T/gh/vars"; echo '{"total_count":0,"runners":[]}' > "$T/gh/runners.json"
"$CP" "$R" > "$T/out" 2>&1
grep -q 'runs-on variable CI_LINUX_RUNS_ON is unset: its jobs take the default, self-hosted, macOS, box' "$T/out"; check "$?" "0" "the variable unset: its default's labels, said"
check "$(grep -c 'no online runner labelled' "$T/out")" "1" "…warned once, no runner online, for the default and the literal alike (case aside)"
echo "$BOX" > "$T/gh/runners.json"
"$CP" "$R" > "$T/out" 2>&1; grep -q 'no online runner labelled' "$T/out"; check "$?" "1" "…a runner carrying them online: no warning"
echo '{"name":"CI_LINUX_RUNS_ON","value":"[\"self-hosted\",\"Linux\",\"node\"]"}' > "$T/gh/vars/CI_LINUX_RUNS_ON.json"
"$CP" "$R" > "$T/out" 2>&1
grep -q 'runs-on variable CI_LINUX_RUNS_ON: \["self-hosted","Linux","node"\]' "$T/out"; check "$?" "0" "the variable set: read"
grep -q 'no online runner labelled self-hosted, Linux, node:' "$T/out"; check "$?" "0" "…its labels asked of the runners, not the default's"
grep -q 'no online runner labelled self-hosted, macOS, box' "$T/out"; check "$?" "1" "…and the literal's, online, not warned"
echo '{"name":"CI_LINUX_RUNS_ON","value":"\"ubuntu-latest\""}' > "$T/gh/vars/CI_LINUX_RUNS_ON.json"
"$CP" "$R" > "$T/out" 2>&1; grep -q 'no online runner labelled' "$T/out"; check "$?" "1" "…a JSON string: hosted, no warning"
echo '{"name":"CI_LINUX_RUNS_ON","value":"box"}' > "$T/gh/vars/CI_LINUX_RUNS_ON.json"
"$CP" "$R" > "$T/out" 2>&1; grep -q 'runs-on variable CI_LINUX_RUNS_ON is not a JSON label list' "$T/out"; check "$?" "0" "…a bare value: fromJSON fails, said"
touch "$T/gh/vars/CI_LINUX_RUNS_ON.unread"; echo '{"total_count":0,"runners":[]}' > "$T/gh/runners.json"
"$CP" "$R" > "$T/out" 2>&1
grep -q 'runs-on variable CI_LINUX_RUNS_ON: (unread' "$T/out"; check "$?" "0" "…unread: said, never taken for unset"
check "$(grep -c 'no online runner labelled' "$T/out")" "1" "…and only the literal's labels warned"
rm -rf "$T/gh/vars"; mkdir -p "$T/gh/vars"; echo '{"total_count":0,"runners":[]}' > "$T/gh/runners.json"
printf 'jobs:\n  suites:\n    runs-on: %s\n' "$LD" > "$R/.github/workflows/check.yml"
"$CP" "$R" > "$T/out" 2>&1
check "$(grep -c 'no online runner labelled' "$T/out")" "1" "the form alone, no runner online: one warning"
grep -q 'no online runner labelled self-hosted, macOS, box:' "$T/out"; check "$?" "0" "…for the default's labels, never the key's"
printf 'jobs:\n  suites:\n    runs-on: %s\n' "\${{ fromJson(vars.CI_LINUX_RUNS_ON || '[\"self-hosted\",\"macOS\",\"box\"]') }}" > "$R/.github/workflows/check.yml"
"$CP" "$R" > "$T/out" 2>&1; grep -q 'no online runner labelled self-hosted, macOS, box:' "$T/out"; check "$?" "0" "…fromJson in any case: read alike"
printf 'jobs:\n  suites:\n    runs-on: %s\n' "\${{ fromJSON(vars.CI_LINUX_RUNS_ON || '[\"ubuntu-latest\"]') }}" > "$R/.github/workflows/check.yml"
"$CP" "$R" > "$T/out" 2>&1; grep -q 'no online runner labelled' "$T/out"; check "$?" "1" "a hosted image as the default, unset: no runner asked for"
printf 'jobs:\n  suites:\n    runs-on: %s\n' "\${{ fromJSON(vars.CI_LINUX_RUNS_ON || '[\"self-hosted\",]') }}" > "$R/.github/workflows/check.yml"
"$CP" "$R" > "$T/out" 2>&1; grep -q 'no online runner labelled\|CI_LINUX_RUNS_ON' "$T/out"; check "$?" "1" "a default that is no JSON: unread, nothing claimed"
rm -rf "$T/gh/vars"
R="$T/x11"; newrepo "$R"
"$CP" "$R" --to self-hosted --runs-on-var $'X\n' > /dev/null 2>&1; check "$?" "2" "a variable name with a trailing newline: refused (11)"

echo "the review of 2026-10-21: the runner keys, read once per command (12)"
cat > "$T/reads.py" <<'PY'
import collections, contextlib, importlib.machinery, importlib.util, io, sys
loader = importlib.machinery.SourceFileLoader("cp", sys.argv[1])
spec = importlib.util.spec_from_loader("cp", loader); m = importlib.util.module_from_spec(spec); loader.exec_module(m)
n, real = collections.Counter(), m.common.config_read
def counting(name):
    n[name] += 1
    return real(name)
m.common.config_read = counting
with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
    rc = m.main(sys.argv[3:])
open(sys.argv[2], "w").write("%s %d %d" % (rc, n["wharf/ci-runner-labels"], n["wharf/ci-runner-ssh"]))
PY
R="$T/x12"; newrepo "$R"; "$CP" "$R" --to self-hosted > /dev/null 2>&1; touch "$RD/.runner"; echo "$ONLINE" > "$T/gh/runners.json"
python3 "$T/reads.py" "$CP" "$T/reads" "$R" --runner install > /dev/null 2>&1
check "$(cat "$T/reads")" "0 1 1" "--runner install reads the labels and the ssh keys once each (12)"
python3 "$T/reads.py" "$CP" "$T/reads" "$R" --to self-hosted > /dev/null 2>&1
check "$(cut -d' ' -f1-2 "$T/reads")" "0 1" "--to self-hosted reads the labels once (12)"
cp "$REGATTA_CONFIG/wharf/ci-runner-ssh" "$T/ssh.key"; printf -- '-oBatchMode=no\n' > "$(cfg_own wharf/ci-runner-ssh)"; rm -f "$T/ssh/argv"
"$CP" "$R" --runner status > "$T/out" 2>&1; check "$?" "2" "an ssh alias starting with -: refused (12)"
check "$(test -e "$T/ssh/argv" && echo ssh || echo none)" "none" "…ssh never run with it (12)"
grep -q 'ci-runner-ssh' "$T/out"; check "$?" "0" "…naming the file (12)"
mv "$T/ssh.key" "$(cfg_own wharf/ci-runner-ssh)"
echo '{"total_count":0,"runners":[]}' > "$T/gh/runners.json"

echo "a job on the runner Mac keeps out of its login's own (the move of eight repos, 2026-10-21)"
rm -rf "$T/gh/vars"
stepnames() { yamlread "$1" '"|".join(s.get("name") or s["uses"] for s in d["jobs"]["check"]["steps"])'; }
R="$T/gcg1"; newrepo "$R"
"$CP" "$R" --to self-hosted > "$T/out" 2>&1; check "$?" "0" "--to self-hosted"
check "$(stepnames "$R/.github/workflows/check.yml")" "git config --global in this job's own file|actions/checkout@v4|check" \
      "the GIT_CONFIG_GLOBAL step comes first, before the checkout; the file parses"
check "$(grep -cxF '        run: echo "GIT_CONFIG_GLOBAL=$RUNNER_TEMP/gitconfig" >> "$GITHUB_ENV"' "$R/.github/workflows/check.yml")" "1" \
      "…it points git's global config at the job's temp dir"
for w in 'real HOME' 'headless Chrome' '--prefix "$RUNNER_TEMP/npm"' '$GITHUB_PATH' 'one job at a time'; do
  grep -qF -- "$w" "$R/.github/workflows/check.yml"; check "$?" "0" "…its comment names: $w"
done
rm "$R/.github/ci.json"
"$CP" "$R" --to self-hosted > /dev/null 2>&1; check "$?" "0" "a re-run on it, no ci.json"
check "$(python3 -c "import json; print(json.load(open('$R/.github/ci.json'))['check'])")" "sh check.sh" "…reads the check step's command, not the guard's"
"$CP" "$R" --to actions > /dev/null 2>&1; check "$?" "0" "self-hosted → actions"
check "$(grep -c GIT_CONFIG_GLOBAL "$R/.github/workflows/check.yml")" "0" "…the ubuntu file has no guard step"
# an self-hosted file as the tool wrote it before the step: still its own, and a re-run adds the step
R="$T/gcg2"; newrepo "$R"; "$CP" "$R" --to self-hosted > /dev/null 2>&1
python3 - "$R/.github/workflows/check.yml" <<'EOF'
import re, sys
f = sys.argv[1]; s = open(f).read()
s = re.sub(r"(?m)^      # The runner runs as its login.*?\n(?=      - uses: actions/checkout)", "", s, flags=re.S)
open(f, "w").write(s)
EOF
check "$(grep -c GIT_CONFIG_GLOBAL "$R/.github/workflows/check.yml")" "0" "(an self-hosted file without the step)"
"$CP" "$R" > "$T/out" 2>&1; grep -q '⚠ check.yml sets no GIT_CONFIG_GLOBAL' "$T/out"; check "$?" "0" "status warns that it has no GIT_CONFIG_GLOBAL step"
"$CP" "$R" --to self-hosted > /dev/null 2>&1; check "$?" "0" "a re-run takes it as the tool's own, without --force"
check "$(grep -c 'GIT_CONFIG_GLOBAL=' "$R/.github/workflows/check.yml")" "1" "…and adds the step"
"$CP" "$R" > "$T/out" 2>&1; grep -q 'GIT_CONFIG_GLOBAL' "$T/out"; check "$?" "1" "…status says nothing of it then"

echo "a job on the runner Mac: the check command's host writes refused"
R="$T/gcg3"; newrepo "$R"
"$CP" "$R" --to self-hosted --check 'npm install -g some-cli && sh check.sh' > "$T/out" 2>&1; check "$?" "2" "npm install -g in the check command: refused"
grep -q '⚠ the check command:1 runs npm install -g on the runner Mac: .*--prefix "$RUNNER_TEMP/npm"' "$T/out"; check "$?" "0" "…the line and the fix said"
check "$(grep -c GIT_CONFIG_GLOBAL "$R/.github/workflows/check.yml")" "0" "…the checkout as it was"
"$CP" "$R" --to self-hosted --check 'npm i --global some-cli && sh check.sh' > /dev/null 2>&1; check "$?" "2" "npm i --global: refused too"
"$CP" "$R" --to self-hosted --check 'npm install -g --prefix "$RUNNER_TEMP/npm" some-cli && sh check.sh' > "$T/out" 2>&1; check "$?" "0" "npm install -g --prefix: no refusal"
grep -q '⚠ the check command' "$T/out"; check "$?" "1" "(no host-write warning for the command)"
grep -q 'runs npm install -g' "$T/out"; check "$?" "1" "…and no host-write line"
R="$T/gcg4"; newrepo "$R"
"$CP" "$R" --to self-hosted --check 'sudo make install && sh check.sh' > "$T/out" 2>&1; check "$?" "2" "sudo in the check command: refused"
grep -q 'runs sudo on the runner Mac' "$T/out"; check "$?" "0" "…said"
"$CP" "$R" --to self-hosted --check 'apt-get install -y jq && sh check.sh' > /dev/null 2>&1; check "$?" "2" "apt-get unguarded: refused"
"$CP" "$R" --to self-hosted --check 'if command -v apt-get >/dev/null; then apt-get install -y jq; fi; sh check.sh' > /dev/null 2>&1
check "$?" "0" "apt-get behind command -v: no refusal"
"$CP" "$R" --to self-hosted --check 'git config --global user.name CI && sh check.sh' > "$T/out" 2>&1
check "$?" "0" "git config --global in the check command: the guard step covers it"
grep -q 'runs git config --global' "$T/out"; check "$?" "1" "…nothing said"
"$CP" "$R" --to self-hosted --check 'sudo make install && sh check.sh' --force > "$T/out" 2>&1; check "$?" "0" "--force writes it anyway"
grep -q 'runs sudo on the runner Mac' "$T/out"; check "$?" "0" "…and still says the line"
"$CP" "$R" --to actions --check 'sudo make install && sh check.sh' > /dev/null 2>&1; check "$?" "0" "--to actions: nothing refused (a hosted runner is thrown away)"

echo "a job on the runner Mac: what the switch leaves is said, line by line"
R="$T/gcg5"; newrepo "$R"
printf '#!/bin/sh\n# npm install -g in a comment is no command\nnpm i -g left-pad\nsudo true\n' > "$R/check.sh"
"$CP" "$R" --to self-hosted > "$T/out" 2>&1; check "$?" "0" "a script the command names: no refusal"
grep -q '⚠ check.sh:3 runs npm install -g' "$T/out"; check "$?" "0" "…its npm -g said, with file and line"
grep -q '⚠ check.sh:4 runs sudo' "$T/out"; check "$?" "0" "…its sudo said"
grep -q 'check.sh:2' "$T/out"; check "$?" "1" "…a comment is not"

echo "a job on the runner Mac: a document the line names is not read, every other file is (pick-prose-scan)"
R="$T/gcg5b"; newrepo "$R"
printf '#!/bin/sh\ntrue\n' > "$R/check.sh"
printf -- '- [x1] `add`'"'"'s printed post-install line runs `sudo bash` on an empty file\n' > "$R/TODO.md"
printf 'sudo true\n' > "$R/notes.txt"
printf 'grep -q x TODO.md\nsudo bash /dev/null\n' > "$R/lint.sh"
printf '#!/bin/sh\nsudo true\n' > "$R/runme"
printf 'sudo true\n' > "$R/plain"
printf 'ci:\n\tsudo make install\n' > "$R/Makefile"
printf 'require("child_process").execSync("npm install -g left-pad");\n' > "$R/setup.js"
mkdir -p "$R/tools"; printf 'sudo true\n' > "$R/tools/lint"; chmod +x "$R/tools/lint"
printf '#!/bin/sh\nsudo true\n' > "$R/tools/check.txt"; chmod +x "$R/tools/check.txt"; ln -s check.txt "$R/tools/check"
"$CP" "$R" --to self-hosted --check 'sh check.sh && grep -q x TODO.md' > "$T/out" 2>&1; check "$?" "0" "a document the line names: the switch runs"
grep -q 'TODO.md:' "$T/out"; check "$?" "1" "…its prose is no host write"
"$CP" "$R" --to self-hosted --check 'sh check.sh && tools/lint . TODO.md && grep -q bash notes.txt' --force > "$T/out" 2>&1
grep -q -E 'TODO.md:|notes.txt:' "$T/out"; check "$?" "1" "a document after an argument . or bash: not read either"
grep -q '⚠ tools/lint:1 runs sudo' "$T/out"; check "$?" "0" "…the executable beside it still read"
"$CP" "$R" --to self-hosted --check 'sh check.sh && { [ ! -f TODO.md ] || sh lint.sh; } && echo a || sh check.sh TODO.md' --force > "$T/out" 2>&1
grep -q 'TODO.md:' "$T/out"; check "$?" "1" "…nor beside an || (no pipe into a shell) or as a script's argument"
"$CP" "$R" --to self-hosted --check 'sh check.sh && sh lint.sh TODO.md' --force > "$T/out" 2>&1
grep -q '⚠ lint.sh:2 runs sudo' "$T/out"; check "$?" "0" "the same line in a script the check runs: still said"
grep -q 'TODO.md:' "$T/out"; check "$?" "1" "…and the document beside it still not read"
"$CP" "$R" --to self-hosted --check 'sh check.sh && ./runme' --force > "$T/out" 2>&1
grep -q '⚠ runme:2 runs sudo' "$T/out"; check "$?" "0" "no document suffix: read as main read it (runme)"
for c in 'bash plain' 'bash ./plain' 'bash "plain"' 'bash -o pipefail plain' 'sh < plain' 'cat plain | bash' 'grep -q x plain'; do
  "$CP" "$R" --to self-hosted --check "sh check.sh && $c" --force > "$T/out" 2>&1
  grep -q '⚠ plain:1 runs sudo' "$T/out"; check "$?" "0" "a plain file, no extension, no x bit, no #!, as main read it: $c"
done
"$CP" "$R" --to self-hosted --check 'sh check.sh && make -f Makefile ci && node setup.js' --force > "$T/out" 2>&1
grep -q '⚠ Makefile:2 runs sudo' "$T/out"; check "$?" "0" "a Makefile after make -f: still read"
grep -q '⚠ setup.js:1 runs npm install -g' "$T/out"; check "$?" "0" "…and a .js after node"
"$CP" "$R" --to self-hosted --check 'sh check.sh && tools/check' --force > "$T/out" 2>&1
grep -q '⚠ tools/check:2 runs sudo' "$T/out"; check "$?" "0" "a link named as a script, to a .txt: judged by the name on the line"
"$CP" "$R" --to self-hosted --check 'sh check.sh && tools/check.txt' --force > "$T/out" 2>&1
grep -q '⚠ tools/check.txt:2 runs sudo' "$T/out"; check "$?" "0" "an executable #! script named .txt, run by its own name: still read"
printf '#!/bin/sh\nsudo true\n' > "$R/hook.txt"; printf 'sudo true\n' > "$R/tools/run.txt"; chmod +x "$R/tools/run.txt"
"$CP" "$R" --to self-hosted --check 'sh check.sh && perl hook.txt && tools/run.txt' --force > "$T/out" 2>&1
grep -q '⚠ hook.txt:2 runs sudo' "$T/out"; check "$?" "0" "a .txt with a #! line, not executable, in a spelling no interpreter rule reads: still read"
grep -q '⚠ tools/run.txt:1 runs sudo' "$T/out"; check "$?" "0" "an executable .txt with no #! line, run by its name: still read"
"$CP" "$R" --to self-hosted --check 'sh check.sh && node --eval 1 && python3 tests/eval.py && grep -q x TODO.md | sh-lint' --force > "$T/out" 2>&1
grep -q 'TODO.md:' "$T/out"; check "$?" "1" "an eval in a flag or a path, a pipe into sh-lint: no shell fed, the document not read"
words=$(printf '1/env %.0s' $(seq 40)); s0=$SECONDS
"$CP" "$R" --to self-hosted --check "sh check.sh && env ${words}grep -q x notes.txt" --force > "$T/out" 2>&1
check "$(( SECONDS - s0 < 30 ))" "1" "a run of 1/env words: no backtracking (it took minutes before round 3)"
for c in 'bash notes.txt' '/usr/bin/env bash notes.txt' 'if sh notes.txt; then :; fi' '{ true; . notes.txt; }' \
    'bash ./notes.txt' 'bash "notes.txt"' 'sh < notes.txt' 'bash -e notes.txt' 'bash -euo pipefail notes.txt' \
    'CI=1 bash notes.txt' 'env FOO=1 bash notes.txt' 'nice -n 5 bash notes.txt' 'timeout 600 sh notes.txt' \
    'cat notes.txt | sh' 'cat notes.txt |& sh' 'cat notes.txt > >(bash)' 'tee >(sh) < notes.txt' \
    'bash <(cat notes.txt)' 'eval "$(cat notes.txt)"' 'true
sh notes.txt'; do
  "$CP" "$R" --to self-hosted --check "sh check.sh && $c" --force > "$T/out" 2>&1
  grep -q '⚠ notes.txt:1 runs sudo' "$T/out"; check "$?" "0" "a document an interpreter runs: still read: $c"
done
R="$T/gcg6"; newrepo "$R"; W="$R/.github/workflows"
cat > "$W/release.yml" <<'EOF'
name: release
on: push
jobs:
  build:
    runs-on: [self-hosted, macOS, laptop]
    steps:
      - name: identity
        run: git config --global user.name CI
      - name: deps
        run: sudo apt-get install -y jq
      - name: linux only
        if: runner.os == 'Linux'
        run: |
          echo deps
          apt-get install -y zip
EOF
cat > "$W/lint.yml" <<'EOF'
name: lint
on: push
jobs:
  lint:
    runs-on: ubuntu-latest
    steps:
      - run: git config --global user.name CI
      - run: npm install -g eslint
EOF
cat > "$W/node.yml" <<'EOF'
name: node
on: push
jobs:
  node:
    runs-on: ${{ fromJSON(vars.CI_RUNS_ON || '"ubuntu-latest"') }}
    steps:
      - run: echo "GIT_CONFIG_GLOBAL=$RUNNER_TEMP/gitconfig" >> "$GITHUB_ENV"
      - uses: actions/setup-node@v4
        with:
          node-version: 22
      - run: npm install -g some-cli
      - run: git config --global user.name CI
EOF
cat > "$W/am.yml" <<'EOF'
name: am
on: push
jobs:
  am:
    runs-on: ${{ fromJSON(vars.CI_RUNS_ON_AUTOMERGE || vars.CI_RUNS_ON || '"ubuntu-latest"') }}
    steps:
      - run: npm install -g some-cli
EOF
"$CP" "$R" --to self-hosted > "$T/out" 2>&1; check "$?" "0" "other workflows: no refusal"
grep -q '⚠ .github/workflows/release.yml:8 runs git config --global' "$T/out"; check "$?" "0" "…a runner-Mac workflow's git config --global without the guard: said"
grep -q 'release.yml:10 runs sudo' "$T/out"; check "$?" "0" "…its sudo"
grep -q 'release.yml:10 runs apt-get' "$T/out"; check "$?" "0" "…its unguarded apt-get"
grep -q 'release.yml:15' "$T/out"; check "$?" "1" "…not an apt-get in a step that runs on Linux only"
grep -q 'lint.yml' "$T/out"; check "$?" "1" "…nothing of an ubuntu workflow"
grep -q 'node.yml' "$T/out"; check "$?" "1" "…nor of one with the guard and setup-node"
grep -q 'am.yml:7 runs npm install -g' "$T/out"; check "$?" "0" "…an automerge.yml on its own runner variable is scanned as a runner-Mac workflow (ci-queue-health review)"
"$CP" "$R" > "$T/out" 2>&1; grep -q 'release.yml:8 runs git config --global' "$T/out"; check "$?" "0" "status says them too"

echo "a publishing repo's check.yml names no host (twin)"
R="$T/gcg7"; newrepo "$R"; "$CP" "$R" --to self-hosted > /dev/null 2>&1
mkdir -p "$R/.helloworld"; printf '# what goes public\nREADME.md\n' > "$R/.helloworld/allowlist.txt"
"$CP" "$R" --to self-hosted > /dev/null 2>&1
check "$(grep -c 'runs-on: \[self-hosted, macOS\]' "$R/.github/workflows/check.yml")" "1" "an allowlist without .github/: the literal stays"
printf '.github/workflows/check.yml\n' >> "$R/.helloworld/allowlist.txt"
"$CP" "$R" > "$T/out" 2>&1; grep -q '⚠ check.yml is published' "$T/out"; check "$?" "0" "status: a published check.yml naming the labels warned"
"$CP" "$R" --to self-hosted > /dev/null 2>&1; check "$?" "0" "the allowlist lists .github/: a re-run"
check "$(grep -cxF "    $VARLINE" "$R/.github/workflows/check.yml")" "1" "…takes the variable form, over the literal"
check "$(grep -c 'laptop' "$R/.github/workflows/check.yml")" "0" "…and the file names no label of the Mac's own"
"$CP" "$R" > "$T/out" 2>&1; grep -q 'is published' "$T/out"; check "$?" "1" "…status says nothing then"
R="$T/gcg8"; newrepo "$R"; "$CP" "$R" --to self-hosted > /dev/null 2>&1
"$CP" "$R" --to self-hosted --twin > /dev/null 2>&1; check "$?" "0" "--twin on a literal self-hosted file"
check "$(grep -cxF "    $VARLINE" "$R/.github/workflows/check.yml")" "1" "…the variable form"
"$CP" "$R" --to self-hosted --twin --runs-on-var MAC_LABELS > /dev/null 2>&1
check "$(grep -c 'vars.MAC_LABELS' "$R/.github/workflows/check.yml")" "1" "--twin with --runs-on-var: the variable named"
"$CP" "$R" --to actions --twin > /dev/null 2>&1; check "$?" "2" "--twin without --to self-hosted: an error"

echo "the landing review of 2026-10-21: the scan's edges"
R="$T/lr1"; newrepo "$R"
"$CP" "$R" --to self-hosted --check 'npm install --location=global z && sh check.sh' > /dev/null 2>&1; check "$?" "2" "npm --location=global: refused (1)"
"$CP" "$R" --to self-hosted --check 'npm -g install z && sh check.sh' > /dev/null 2>&1; check "$?" "2" "npm -g install: refused (1)"
"$CP" "$R" --to self-hosted --check 'npm install && cc -g -o t t.c && sh check.sh' > /dev/null 2>&1; check "$?" "0" "a -g after the npm command ends: no refusal (1)"
"$CP" "$R" --to self-hosted --check 'npm install --global-style x && sh check.sh' > /dev/null 2>&1; check "$?" "0" "--global-style is not -g (1)"
"$CP" "$R" --to self-hosted --check 'if command -v apt-get >/dev/null; then sudo apt-get install -y jq; fi; sh check.sh' > /dev/null 2>&1
check "$?" "0" "sudo apt-get behind command -v: no refusal (11)"
"$CP" "$R" --to self-hosted --check 'docker build --platform linux/amd64 . && apt-get install -y jq && sh check.sh' > /dev/null 2>&1
check "$?" "2" "a bare linux on the line guards no apt-get (12)"
R="$T/lr2"; newrepo "$R"; W="$R/.github/workflows"
cat > "$W/home.yml" <<'EOF'
name: home
on: push
jobs:
  a:
    runs-on: [self-hosted, macOS]
    steps:
      - run: echo "HOME=$RUNNER_TEMP/home" >> "$GITHUB_ENV"
      - run: git config --global user.name CI
EOF
cat > "$W/jobs.yml" <<'EOF'
name: jobs
on: push
jobs:
  a:
    runs-on: self-hosted
    steps:
      - run: echo "GIT_CONFIG_GLOBAL=$RUNNER_TEMP/gitconfig" >> "$GITHUB_ENV"
  b:
    runs-on: self-hosted
    steps:
      - uses: actions/setup-node@v4
      - run: git config --global user.name CI
      - run: npm install -g some-cli
      - run: apt-get install -y jq
        if: runner.os == 'Linux'
EOF
printf 'name: bad\non: push\njobs:\n  a:\n    runs-on: self-hosted\n    steps:\n      - run: echo caf\351\n' > "$W/latin1.yml"
"$CP" "$R" --to self-hosted > "$T/out" 2>&1; check "$?" "0" "other workflows of other shapes: no refusal, no traceback (13)"
grep -q 'Traceback' "$T/out"; check "$?" "1" "…a non-UTF-8 workflow read (13)"
grep -q 'home.yml' "$T/out"; check "$?" "1" "…a HOME under \$RUNNER_TEMP guards git config --global (7)"
grep -q '⚠ .github/workflows/jobs.yml:12 runs git config --global' "$T/out"; check "$?" "0" "…another job's guard guards nothing, on a bare self-hosted (4, 5)"
grep -q 'jobs.yml:13 runs npm install -g' "$T/out"; check "$?" "0" "…setup-node with no node-version is no guard (6)"
grep -q 'jobs.yml:14' "$T/out"; check "$?" "1" "…an if: after run: guards its apt-get (12)"
R="$T/lr3"; newrepo "$R"
"$CP" "$R" --to self-hosted --check 'sudo make install && sh check.sh' --force > /dev/null 2>&1
"$CP" "$R" > "$T/out" 2>&1; check "$(grep -c 'runs sudo' "$T/out")" "1" "status says a check-step sudo once (9)"
R="$T/lr4"; newrepo "$R"; "$CP" "$R" --to self-hosted > /dev/null 2>&1
sed -i.bak 's/^      - name: check$/      - name: test/' "$R/.github/workflows/check.yml" && rm -f "$R/.github/workflows/check.yml.bak"
check "$(grep -c '^      - name: test$' "$R/.github/workflows/check.yml")" "1" "(a guarded file, its check step renamed)"
"$CP" "$R" --to actions --force > /dev/null 2>&1; check "$?" "0" "…its command still read past the guard step (14)"
R="$T/lr5"; newrepo "$R"
printf '      - run: echo extra\n' >> "$R/.github/workflows/check.yml"
"$CP" "$R" --to self-hosted --check 'sudo make install && sh check.sh' > "$T/out" 2>&1; check "$?" "2" "a hand-edited file and a sudo command: refused"
grep -q 'holds more than its template' "$T/out"; check "$?" "0" "…the holds-more refusal first, before --force is offered (15)"
R="$T/lr6"; newrepo "$R"; "$CP" "$R" --to self-hosted > /dev/null 2>&1
mkdir -p "$R/.helloworld"; printf '.github/dependabot.yml\n' > "$R/.helloworld/allowlist.txt"
"$CP" "$R" --to self-hosted > /dev/null 2>&1
check "$(grep -c 'runs-on: \[self-hosted, macOS\]' "$R/.github/workflows/check.yml")" "1" "another .github/ file published: the literal stays (8)"
R="$T/lr7"; newrepo "$R"; "$CP" "$R" --to self-hosted > /dev/null 2>&1
mkdir -p "$R/.opensource"; printf '.github/workflows/check.yml\n' > "$R/.opensource/allowlist.txt"
"$CP" "$R" --to self-hosted > /dev/null 2>&1
check "$(grep -cxF "    $VARLINE" "$R/.github/workflows/check.yml")" "1" "the old .opensource/ allowlist listing check.yml: the variable form (3)"

echo "the self-hosted kind: its one name, an older one read as an alias (2026-10-31)"
# ci.json files from before the rename name the kind after a runner Mac; wharf/ci-runner-kind lists such names.
printf 'buildbox\n' > "$(cfg_own wharf/ci-runner-kind)"
provider() { python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['provider'])" "$1/.github/ci.json"; }
R="$T/k1"; newrepo "$R"
"$CP" "$R" --to self-hosted > /dev/null 2>&1; check "$?" "0" "the default name, with an alias listed: --to self-hosted"
check "$(provider "$R")" "self-hosted" "…ci.json records the kind's own name"
python3 - "$R/.github/ci.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1])); d["provider"] = "buildbox"; d["context"] = "my-check"
json.dump(d, open(sys.argv[1], "w"))
PY
"$CP" "$R" > "$T/out" 2>&1; check "$?" "0" "a ci.json naming the old kind: status"
grep -q 'self-hosted (ci.json, by its older name buildbox)' "$T/out"; check "$?" "0" "…reads as the kind, and says the old name"
grep -q 'no online runner labelled' "$T/out"; check "$?" "0" "…and judges its runners as the kind's"
cat > "$T/ctx.py" <<'PY'
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("cp", sys.argv[1])
spec = importlib.util.spec_from_loader("cp", loader); m = importlib.util.module_from_spec(spec); loader.exec_module(m)
print(m.required_context(sys.argv[2], m.SELF))
PY
check "$(python3 "$T/ctx.py" "$CP" "$R")" "my-check" "…its context is main's required check"
"$CP" "$R" --to self-hosted > "$T/out" 2>&1; check "$?" "0" "a re-run on the old name"
check "$(provider "$R")" "self-hosted" "…ci.json moves to the kind's own name"
check "$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['context'])" "$R/.github/ci.json")" "my-check" "…its context kept: the same kind, not a switch"
R="$T/k2"; newrepo "$R"
"$CP" "$R" --to buildbox > "$T/out" 2>&1; check "$?" "0" "--to the old name"
check "$(provider "$R")" "self-hosted" "…writes the kind's own name"
"$CP" "$R" --to buildbox --runs-on-var POOL > /dev/null 2>&1; check "$?" "0" "…and takes the kind's flags"
printf 'buildbox\nolderbox\nactions\ncircleci\nself-hosted\n' > "$(cfg_own wharf/ci-runner-kind)"
R="$T/k3"; newrepo "$R"; printf '{"provider": "olderbox", "check": "sh check.sh"}\n' > "$R/.github/ci.json"
"$CP" "$R" > "$T/out" 2>&1; grep -q 'self-hosted (ci.json, by its older name olderbox)' "$T/out"; check "$?" "0" "a second line of the key: an alias too"
printf '{"provider": "actions", "check": "sh check.sh"}\n' > "$R/.github/ci.json"
"$CP" "$R" > "$T/out" 2>&1; grep -q 'actions (ci.json)' "$T/out"; check "$?" "0" "…a provider's own name in the key is no alias"
printf 'buildbox\n' > "$(cfg_own wharf/ci-runner-kind)"
printf '{"provider": ["buildbox"], "check": "sh check.sh"}\n' > "$R/.github/ci.json"
"$CP" "$R" > "$T/out" 2>&1; grep -q 'Traceback' "$T/out"; check "$?" "1" "…a provider that is no string: no traceback"
rm -f "$(cfg_own wharf/ci-runner-kind)"
R="$T/k4"; newrepo "$R"
"$CP" "$R" --to buildbox > "$T/out" 2>&1; check "$?" "2" "the key gone: the old name is no kind"
grep -q 'invalid choice' "$T/out"; check "$?" "0" "…said by the usage error"
printf '{"provider": "buildbox", "check": "sh check.sh"}\n' > "$R/.github/ci.json"
"$CP" "$R" > "$T/out" 2>&1; grep -q 'buildbox (ci.json)' "$T/out"; check "$?" "0" "…a ci.json holding it reads as it says, nothing guessed"
R="$T/k5"; newrepo "$R"; "$CP" "$R" --to self-hosted > /dev/null 2>&1; rm "$R/.github/ci.json"
"$CP" "$R" > "$T/out" 2>&1; grep -q 'self-hosted (inferred' "$T/out"; check "$?" "0" "no ci.json: the same check.yml reads as self-hosted, inferred from runs-on"

echo "the pick: lanes, budgets, the trust refusals (lighthouse-ops S1)"
# lighthouse's keys in the suite's config dir: four lanes (the runner Mac, a Linux guest, hosted ubuntu
# on one account, a CircleCI org), one budget, the log dir, and this host as the ops host. Usage is
# the desk's file, written here by hand as `lighthouse ops usage --write` would.
mkdir -p "$(cfg_own lighthouse)" "$(cfg_own regatta)" "$T/logs"
printf '%s\n' "$T/logs" > "$(cfg_own regatta/log-dir)"
# --apply refuses inside a Claude Code session: the suite stands in for the desk's job
unset CLAUDECODE CLAUDE_CODE_SESSION_ID CLAUDE_UNATTENDED REGATTA_UNATTENDED
LANES="$(cfg_own lighthouse/ci-lanes.json)"; BUDGETS="$(cfg_own lighthouse/ci-budgets.json)"
USAGE="$T/logs/ci-usage.json"; PLOG="$T/logs/ci-pick.jsonl"
"$CP" "$T/a" --pick > "$T/out" 2>&1; check "$?" "2" "no lanes file: refused"
grep -q "no lanes: write $LANES" "$T/out"; check "$?" "0" "…naming the file to write"
cat > "$LANES" <<'EOF'
{"lanes": [
 {"name": "mac", "runs_on": ["self-hosted", "macOS", "laptop"], "runs": ["macos"]},
 {"name": "guest", "runs_on": ["self-hosted", "linux", "guest"], "runs": ["linux"]},
 {"name": "hosted", "runs_on": "ubuntu-latest", "runs": ["linux", "public"], "account": "gh-main"},
 {"name": "circle", "provider": "circleci", "runs": ["linux"], "account": "cci"}]}
EOF
cat > "$BUDGETS" <<'EOF'
{"reserve": 0.2, "accounts": {"gh-main": {"provider": "github", "user": "acme", "month_minutes": 3000, "week_share": 0.5},
 "cci": {"provider": "circleci", "org_slug": "gh/acme", "month_credits": 30000}}}
EOF
python3 -c "import sys; sys.path.insert(0, sys.argv[1]); import common; print(common.host_name())" "$M/../regatta/hooks" \
  > "$(cfg_own lighthouse/ops-host)"
usage() { # usage <state> [month] [net] [age-s]: the desk's file for gh-main
  python3 -c 'import json,sys,time; s,m,n,age=sys.argv[2],float(sys.argv[3]),float(sys.argv[4]),int(sys.argv[5])
row={"state":s,"month_used":m,"week_used":m/2,"net_amount":n,"unit":"minutes"} if s=="ok" else {"state":s,"why":"no GITHUB_TOKEN"}
json.dump({"as_of":int(time.time())-age,"accounts":{"gh-main":row}},open(sys.argv[1],"w"))' "$USAGE" "$1" "${2:-100}" "${3:-0}" "${4:-0}"; }
MACRUN='{"total_count":1,"runners":[{"id":7,"name":"laptop","status":"online","busy":false,"labels":[{"name":"self-hosted"},{"name":"macOS"},{"name":"ARM64"},{"name":"laptop"}]}]}'
pickrepo() { # pickrepo <dir> [needs-json]: a repo in the variable form, its variable unset, private, no fork PRs
  newrepo "$1"; "$CP" "$1" --to self-hosted --runs-on-var CI_RUNS_ON > /dev/null 2>&1
  [ -n "${2:-}" ] && printf '{"provider": "self-hosted", "check": "sh check.sh", "needs": %s}\n' "$2" > "$1/.github/ci.json"
  rm -rf "$T/gh/vars" "$T/gh/runners.fail" "$T/gh/queued.json" "$PLOG" "$T/logs/ops.jsonl"
  echo true > "$T/gh/private"; echo false > "$T/gh/forkpr"; echo "$MACRUN" > "$T/gh/runners.json"; }
varval() { python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["value"])' "$T/gh/vars/CI_RUNS_ON.json" 2>/dev/null || echo unset; }

# before pk1, in the lanes and usage as first written: later cases leave other lanes and state
echo "the pick: a document the check line names is no host write (pick-prose-scan)"
R="$T/pk0"; pickrepo "$R"; usage ok 100
printf -- '- [x1] `add`'"'"'s printed post-install line runs `sudo bash` on an empty file\n' > "$R/TODO.md"
printf 'sudo true\n' > "$R/lint.sh"
sed 's/sh check\.sh/sh check.sh \&\& grep -q x TODO.md/' "$R/.github/workflows/check.yml" > "$T/wf" && cp "$T/wf" "$R/.github/workflows/check.yml"
grep -q 'grep -q x TODO.md' "$R/.github/workflows/check.yml"; check "$?" "0" "(the check line names TODO.md)"
"$CP" "$R" --pick > "$T/out" 2>&1
grep -q 'refused, the check writes' "$T/out"; check "$?" "1" "TODO.md's sudo prose: the self-hosted lane not refused"
grep -q '  pick: mac' "$T/out"; check "$?" "0" "…and picked"
sed 's/grep -q x TODO\.md/sh lint.sh/' "$R/.github/workflows/check.yml" > "$T/wf" && cp "$T/wf" "$R/.github/workflows/check.yml"
"$CP" "$R" --pick > "$T/out" 2>&1
grep -q "lane mac: refused, the check writes the runner login's own: lint.sh:1 sudo" "$T/out"; check "$?" "0" "…a script the check runs with the same sudo: refused, as on main"
R="$T/pk1"; pickrepo "$R"; rm -f "$USAGE"
"$CP" "$R" --pick > "$T/out" 2>&1; check "$?" "0" "a private repo, needs absent, the runner Mac online: picked"
grep -q '  pick: mac (\["self-hosted","macOS","laptop"\])' "$T/out"; check "$?" "0" "…the Mac lane: needs absent reads as macOS"
grep -q 'lane guest: not eligible, the repo needs macos' "$T/out"; check "$?" "0" "…never guessed onto Linux: the guest is not eligible (flipping regatta whole is refused)"
check "$(varval)" "unset" "…without --apply nothing is written"
"$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "0" "--apply on the ops host"
check "$(varval)" '["self-hosted","macOS","laptop"]' "…the variable holds the lane's labels"
check "$(python3 -c 'import json,sys; r=json.loads(open(sys.argv[1]).readline()); print(r["from"], r["to"], r["old"], r["undo"])' "$PLOG")" \
  "hosted mac None gh api -X DELETE repos/acme/demo/actions/variables/CI_RUNS_ON" "…the flip logged: from, to, the old value, the call that undoes it"
"$CP" "$R" --pick --apply > "$T/out" 2>&1; grep -q 'pick: mac, unchanged' "$T/out"; check "$?" "0" "a second pick: unchanged"
check "$(wc -l < "$PLOG" | tr -d ' ')" "1" "…and nothing more logged: --apply writes only when the pick changed"

echo "the pick with no token: every hosted lane over budget"
R="$T/pk2"; pickrepo "$R" '["linux"]'; rm -f "$USAGE"
mkdir -p "$T/gh/vars"; echo '{"name":"CI_RUNS_ON","value":"[\"self-hosted\",\"linux\",\"guest\"]"}' > "$T/gh/vars/CI_RUNS_ON.json"
"$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "3" "a Linux repo, no usage file, the guest offline: exit 3, its current lane fails"
grep -q 'lane hosted: over budget, no usage at' "$T/out"; check "$?" "0" "…the hosted lane is over budget: unread usage is never a zero"
grep -q 'lane guest: refused, no online runner labelled self-hosted, linux, guest' "$T/out"; check "$?" "0" "…a lane with no online runner is refused"
grep -q 'no lane: every eligible lane is refused or over budget' "$T/out"; check "$?" "0" "…no lane: the pick fails closed"
check "$(varval)" '["self-hosted","linux","guest"]' "…and writes nothing: the variable keeps the guest's labels"
usage absent; "$CP" "$R" --pick > "$T/out" 2>&1
grep -q 'lane hosted: over budget, usage of gh-main unread (no GITHUB_TOKEN)' "$T/out"; check "$?" "0" "the desk's row with the token absent: over budget, said"
usage ok 100 0 7200; "$CP" "$R" --pick > "$T/out" 2>&1
grep -q 'over budget, usage at .* is 120 min old' "$T/out"; check "$?" "0" "usage two hours old: over budget"
usage ok 100; "$CP" "$R" --pick --apply > "$T/out" 2>&1
grep -q 'lane hosted: eligible, 2300 of 3000 minutes left above the reserve' "$T/out"; check "$?" "0" "fresh usage under the cap: eligible, what is left said"
check "$(varval)" '"ubuntu-latest"' "…--apply sets the hosted image's name"
usage ok 2500; "$CP" "$R" --pick > "$T/out" 2>&1
grep -q 'over budget, gh-main used 2500 of 3000 minutes, the reserve 20% kept' "$T/out"; check "$?" "0" "the reserve is never spent"
usage ok 100 0.5; "$CP" "$R" --pick > "$T/out" 2>&1
grep -q 'over budget, gh-main pays beyond its plan this month (netAmount 0.50)' "$T/out"; check "$?" "0" "netAmount above zero: over budget"
python3 -c 'import json,sys,time; json.dump({"as_of":int(time.time()),"accounts":{"gh-main":{"state":"ok","month_used":100,"week_used":1600,"net_amount":0}}},open(sys.argv[1],"w"))' "$USAGE"
"$CP" "$R" --pick > "$T/out" 2>&1
grep -q 'gh-main used 1600 minutes this week, its share 1500' "$T/out"; check "$?" "0" "over the week share: over budget"
grep -q 'lane circle: CircleCI, advisory' "$T/out"; check "$?" "0" "a CircleCI lane is reported, never picked"

echo "the pick: the Linux share (CI_LINUX_ELSEWHERE) by the CircleCI lane's budget (ci-budgets)"
cp "$T/gh/rsc.json" "$T/gh/rsc.keep"; R="$T/pk2s"; pickrepo "$R"; echo '      # the share: vars.CI_LINUX_ELSEWHERE' >> "$R/.github/workflows/check.yml"
cusage() { # cusage <credits used this month>: the desk's file for cci, gh-main under budget
  python3 -c 'import json,sys,time; m=float(sys.argv[2])
json.dump({"as_of":int(time.time()),"accounts":{"cci":{"state":"ok","month_used":m,"week_used":0,"net_amount":0,"unit":"credits"},
 "gh-main":{"state":"ok","month_used":100,"week_used":50,"net_amount":0,"unit":"minutes"}}},open(sys.argv[1],"w"))' "$USAGE" "$1"; }
share() { python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["value"])' "$T/gh/vars/CI_LINUX_ELSEWHERE.json" 2>/dev/null || echo unset; }
mkdir -p "$T/gh/vars"; echo '{"name":"CI_LINUX_ELSEWHERE","value":"true"}' > "$T/gh/vars/CI_LINUX_ELSEWHERE.json"
echo '{"strict":false,"contexts":["check","ci/circleci: check-linux"],"checks":[{"context":"check","app_id":null},{"context":"ci/circleci: check-linux","app_id":-1}]}' > "$T/gh/rsc.json"
cusage 1000; "$CP" "$R" --pick > "$T/out" 2>&1
grep -q 'share CI_LINUX_ELSEWHERE: true, stays (lane circle: 22900 of 30000 credits left above the reserve)' "$T/out"; check "$?" "0" "the share on, CircleCI under budget: stays on, the margin counted"
cusage 23000; "$CP" "$R" --pick > "$T/out" 2>&1
grep -q 'share CI_LINUX_ELSEWHERE: true → false (lane circle: cci used 25300 of 30000 credits, the reserve 20% kept)' "$T/out"; check "$?" "0" "CircleCI past its reserve: the share goes off"
check "$(share)" "true" "…without --apply nothing is written"
"$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "0" "--apply on the ops host"
check "$(share)" "false" "…the share off: the runner Mac takes the whole line"
check "$(python3 -c 'import json,sys; r=[json.loads(l) for l in open(sys.argv[1])]; r=[x for x in r if x["variable"]=="CI_LINUX_ELSEWHERE"][0]; print(r["from"], r["to"], r["lane"], r["undo"])' "$PLOG")" \
  "true false circle gh api -X PATCH repos/acme/demo/actions/variables/CI_LINUX_ELSEWHERE -f name=CI_LINUX_ELSEWHERE -f value=true" "…logged with the PATCH that undoes it"
"$CP" "$R" --pick > "$T/out" 2>&1
grep -q 'share CI_LINUX_ELSEWHERE: false, stays (lane circle: cci used 25300' "$T/out"; check "$?" "0" "…and stays off while over budget"
cusage 1000; echo '{"strict":false,"contexts":["check"],"checks":[{"context":"check","app_id":null}]}' > "$T/gh/rsc.json"
"$CP" "$R" --pick --apply > "$T/out" 2>&1
grep -q "share CI_LINUX_ELSEWHERE: false, stays: lane circle is under budget, but main does not require check-linux, so a red Linux run would block nothing" "$T/out"; check "$?" "0" "under budget, check-linux not required: the share stays off (the rollout's order)"
check "$(share)" "false" "…nothing written"
mv "$T/gh/rsc.json" "$T/gh/rsc.away"; "$CP" "$R" --pick --apply > "$T/out" 2>&1
grep -q "share CI_LINUX_ELSEWHERE: false, stays: lane circle is under budget, but main's required checks unread" "$T/out"; check "$?" "0" "…the protection unread: never taken for required"
echo '{"strict":false,"contexts":["check","ci/circleci: check-linux"],"checks":[{"context":"check","app_id":null},{"context":"ci/circleci: check-linux","app_id":-1}]}' > "$T/gh/rsc.json"
"$CP" "$R" --pick --apply > "$T/out" 2>&1
grep -q 'share CI_LINUX_ELSEWHERE: false, stays: lane circle is under budget, but the share went off 0 min ago (on waits 60 min)' "$T/out"; check "$?" "0" "under budget, required, but off moments ago: held (a budget near its line flaps)"
check "$(share)" "false" "…nothing written"
backdate() { python3 -c 'import json,sys; r=[json.loads(l) for l in open(sys.argv[1])]
for x in r: x["at"]-=7200 if x.get("variable")=="CI_LINUX_ELSEWHERE" else 0
open(sys.argv[1],"w").write("".join(json.dumps(x)+"\n" for x in r))' "$PLOG"; }
backdate
CLAUDE_CODE_SESSION_ID=s-1 "$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "2" "the share's --apply inside a Claude Code session: refused"
check "$(share)" "false" "…nothing written"
"$CP" "$R" --pick --apply > "$T/out" 2>&1
grep -q 'share CI_LINUX_ELSEWHERE: false → true' "$T/out"; check "$?" "0" "under budget, check-linux required, off two hours ago: said…"
check "$(share)" "true" "…and the share back on"
echo '{"strict":false,"contexts":["check"],"checks":[{"context":"check","app_id":null}]}' > "$T/gh/rsc.json"
"$CP" "$R" --pick --apply > "$T/out" 2>&1
grep -q 'share CI_LINUX_ELSEWHERE: true → false (lane circle: main does not require check-linux)' "$T/out"; check "$?" "0" "on, under budget, main no longer requires check-linux: said…"
check "$(share)" "false" "…and the share off (a red Linux run would block nothing)"
echo '{"strict":false,"contexts":["check","ci/circleci: check-linux"],"checks":[{"context":"check","app_id":null},{"context":"ci/circleci: check-linux","app_id":-1}]}' > "$T/gh/rsc.json"
echo '{"name":"CI_LINUX_ELSEWHERE","value":"true"}' > "$T/gh/vars/CI_LINUX_ELSEWHERE.json"
rm -f "$USAGE"; "$CP" "$R" --pick --apply > "$T/out" 2>&1
grep -q 'share CI_LINUX_ELSEWHERE: true → false (lane circle: no usage at' "$T/out"; check "$?" "0" "no usage: said…"
check "$(share)" "false" "…and the share goes off (fail closed, as a hosted lane)"
rm -f "$T/gh/vars/CI_LINUX_ELSEWHERE.json" "$T/gh/rsc.away"; mv "$T/gh/rsc.keep" "$T/gh/rsc.json"
check "$(python3 -c 'import importlib.machinery as m, importlib.util as u, os, sys; l=m.SourceFileLoader("cp", sys.argv[1]); c=u.module_from_spec(u.spec_from_loader("cp", l)); l.exec_module(c); os.environ["PATH"]=sys.argv[2]; print(c.gh("repos/acme/demo"))' "$CP" "$T/empty-path")" \
  "(False, 'gh is not on PATH')" "a shell whose PATH lacks gh (a plain ssh shell on the ops host): unread, never a traceback"

echo "the pick: the Linux share moves between two CircleCI orgs (ci-two-orgs)"
cp "$LANES" "$T/lanes.two"; cp "$BUDGETS" "$T/budgets.two"; cp "$T/gh/rsc.json" "$T/gh/rsc.two"
SLUG_O=gh/acme/demo; SLUG_A=circleci/ORG/PROJ
cat > "$LANES" <<'EOF'
{"lanes": [
 {"name": "mac", "runs_on": ["self-hosted", "macOS", "laptop"], "runs": ["macos"]},
 {"name": "oauth", "provider": "circleci", "runs": ["linux"], "account": "cci-o", "projects": {"acme/demo": "gh/acme/demo"}},
 {"name": "app", "provider": "circleci", "runs": ["linux"], "account": "cci-a", "projects": {"acme/demo": "circleci/ORG/PROJ"}}]}
EOF
cat > "$BUDGETS" <<'EOF'
{"reserve": 0.2, "accounts": {"cci-o": {"provider": "circleci", "org_slug": "gh/acme", "month_credits": 30000},
 "cci-a": {"provider": "circleci", "org_slug": "circleci/ORG", "month_credits": 30000}}}
EOF
ousage() { # ousage <oauth's month or `unread`> <app's month or `unread`>: the desk's file for both orgs
  python3 -c 'import json,sys,time
def row(v): return {"state":"unread","why":"no token"} if v=="unread" else {"state":"ok","month_used":float(v),"week_used":0,"net_amount":0,"unit":"credits"}
json.dump({"as_of":int(time.time()),"accounts":{"cci-o":row(sys.argv[2]),"cci-a":row(sys.argv[3])}},open(sys.argv[1],"w"))' "$USAGE" "$1" "$2"; }
# project: the variable's value, `unset` with none
project() { python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["value"])' "$T/gh/vars/CI_LINUX_TARGET.json" 2>/dev/null || echo unset; }
setvar() { printf '{"name":"%s","value":"%s"}\n' "$1" "$2" > "$T/gh/vars/$1.json"; }
tworepo() { # tworepo <dir>: the share on, its trigger reading the variable, the file naming the OAuth project
  pickrepo "$1"; echo '      # the share: vars.CI_LINUX_ELSEWHERE' >> "$1/.github/workflows/check.yml"
  mkdir -p "$1/.circleci" "$T/gh/vars"; printf '# a comment first\n%s\n' "$SLUG_O" > "$1/.circleci/project-slug"
  echo '          PROJECT: ${{ vars.CI_LINUX_TARGET }}' > "$1/.github/workflows/check-linux.yml"
  setvar CI_LINUX_ELSEWHERE true
  echo '{"strict":false,"contexts":["check","ci/circleci: check-linux"],"checks":[{"context":"check","app_id":null},{"context":"ci/circleci: check-linux","app_id":-1}]}' > "$T/gh/rsc.json"; }
backproj() { python3 -c 'import json,sys; r=[json.loads(l) for l in open(sys.argv[1])]
for x in r: x["at"]-=7200
open(sys.argv[1],"w").write("".join(json.dumps(x)+"\n" for x in r))' "$PLOG"; }
logrow() { python3 -c 'import json,sys; r=[json.loads(l) for l in open(sys.argv[1])]; r=[x for x in r if x["variable"]==sys.argv[2]][-1]; print(r["from"], r["to"], r["lane"], r["undo"])' "$PLOG" "$1"; }

R="$T/two"; tworepo "$R"
ousage 1000 2000; "$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "0" "both orgs under budget, the file names the one with more left: exit 0"
grep -q 'share lane oauth: eligible, 22900 of 30000 credits left above the reserve' "$T/out"; check "$?" "0" "…each lane's reading said"
grep -q 'share CI_LINUX_ELSEWHERE: true, stays (lane oauth:' "$T/out"; check "$?" "0" "…the current lane with the most left stays: the variable unset reads as the file's project"
check "$(project)" "unset" "…nothing moved, nothing written"
ousage 23000 1000; "$CP" "$R" --pick > "$T/out" 2>&1; check "$?" "0" "oauth → app: oauth past its reserve, app under"
grep -q 'share lane oauth: not chosen, cci-o used 25300 of 30000 credits, the reserve 20% kept' "$T/out"; check "$?" "0" "…the lane that is out said"
grep -q "share CI_LINUX_TARGET: $SLUG_O → $SLUG_A (lane app: 22900 of 30000 credits left above the reserve)" "$T/out"; check "$?" "0" "…the move said, from the file's project"
check "$(project)" "unset" "…without --apply nothing is written"
CLAUDE_CODE_SESSION_ID=s-1 "$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "2" "the move's --apply inside a Claude Code session: refused"
check "$(project)" "unset" "…nothing written"
"$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "0" "--apply on the ops host"
check "$(project)" "$SLUG_A" "…the project moved to the App org's"
check "$(share)" "true" "…the share stays on: only the org moved"
check "$(logrow CI_LINUX_TARGET)" "$SLUG_O $SLUG_A app gh api -X DELETE repos/acme/demo/actions/variables/CI_LINUX_TARGET" "…logged with the DELETE that sends the trigger back to the file"
"$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$(grep -c CI_LINUX_TARGET "$PLOG")" "1" "a second pass: nothing more logged"
ousage 1000 23000; "$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "0" "app → oauth: app past its reserve, moments after the last move"
check "$(project)" "$SLUG_O" "…moved at once: a lane that is out is left whatever the hold says"
check "$(share)" "true" "…the share still on"
check "$(logrow CI_LINUX_TARGET)" "$SLUG_A $SLUG_O oauth gh api -X PATCH repos/acme/demo/actions/variables/CI_LINUX_TARGET -f name=CI_LINUX_TARGET -f value=$SLUG_A" "…logged with the PATCH that undoes it"
grep -v '"CI_RUNS_ON"' "$PLOG" > "$T/plog.moves"; cp "$T/plog.moves" "$PLOG"   # the Mac lane's own flip aside
check "$(python3 -c 'import importlib.machinery as m, importlib.util as u, sys; l=m.SourceFileLoader("cp", sys.argv[1]); c=u.module_from_spec(u.spec_from_loader("cp", l)); l.exec_module(c); print(c.last_flip("acme/demo"))' "$CP")" \
  "0" "a project move is no runs-on flip: it hides no queued run from stale_lane"
ousage 9000 1000; "$CP" "$R" --pick --apply > "$T/out" 2>&1
grep -q "share CI_LINUX_TARGET: stays on lane oauth: lane app has more left, but the project moved 0 min ago (a move waits 60 min)" "$T/out"; check "$?" "0" "both under, the other has more, moved moments ago: held (two orgs near one reading would swap)"
check "$(project)" "$SLUG_O" "…nothing written"
backproj; "$CP" "$R" --pick --apply > "$T/out" 2>&1
check "$(project)" "$SLUG_A" "…past the hold: the lane with the most month left takes it"
ousage 1000 1000; backproj; "$CP" "$R" --pick --apply > "$T/out" 2>&1
check "$(project)" "$SLUG_A" "a tie stays where it is"

R="$T/two2"; tworepo "$R"
ousage 23000 23000; "$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "0" "both orgs over"
grep -q 'share CI_LINUX_ELSEWHERE: true → false (lane oauth: cci-o used 25300' "$T/out"; check "$?" "0" "…the share goes off, the lane it stands on named"
check "$(share)" "false" "…off: the runner takes the whole line"
check "$(project)" "unset" "…and the project is left as it is"
ousage 23000 1000; "$CP" "$R" --pick --apply > "$T/out" 2>&1
grep -q 'share CI_LINUX_ELSEWHERE: false, stays: lane app is under budget, but the share went off 0 min ago' "$T/out"; check "$?" "0" "one org back under, off moments ago: held"
check "$(project)" "unset" "…and nothing moved: an off share has no use for a project"
backproj; echo '{"strict":false,"contexts":["check"],"checks":[{"context":"check","app_id":null}]}' > "$T/gh/rsc.json"
"$CP" "$R" --pick --apply > "$T/out" 2>&1
grep -q 'share CI_LINUX_ELSEWHERE: false, stays: lane app is under budget, but main does not require check-linux' "$T/out"; check "$?" "0" "one org under, check-linux not required: the share stays off"
check "$(project)" "unset" "…nothing moved"
echo '{"strict":false,"contexts":["check","ci/circleci: check-linux"],"checks":[{"context":"check","app_id":null},{"context":"ci/circleci: check-linux","app_id":-1}]}' > "$T/gh/rsc.json"
touch "$T/gh/vars/CI_LINUX_TARGET.refuse"; "$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "3" "the project's write refused on the way on: exit 3"
grep -q '⚠ share CI_LINUX_TARGET not written: GitHub refused' "$T/out"; check "$?" "0" "…said"
check "$(share)" "false" "…and the share stays off: never on at the org the pick judged out"
rm -f "$T/gh/vars/CI_LINUX_TARGET.refuse"; "$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "0" "the write goes through"
check "$(project)" "$SLUG_A" "…the project written…"
check "$(share)" "true" "…and the share on, at the org under budget"
check "$(python3 -c 'import json,sys; print(" ".join(x["variable"] for x in map(json.loads, open(sys.argv[1]))))' "$PLOG" | sed 's/.* \(CI_LINUX_TARGET CI_LINUX_ELSEWHERE\)$/\1/')" "CI_LINUX_TARGET CI_LINUX_ELSEWHERE" "…in that order"

R="$T/two5"; tworepo "$R"; touch "$T/gh/vars/CI_LINUX_TARGET.refuse"
ousage 23000 1000; "$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "3" "on, its lane out, the move refused: exit 3"
check "$(share)" "false" "…and the share off: it never runs at an org the pick judged out"
grep -q 'share CI_LINUX_ELSEWHERE: true → false (lane oauth: it is out, and the move to lane app was refused)' "$T/out"; check "$?" "0" "…naming the lane it left"
check "$(project)" "unset" "…the project where it was"
setvar CI_LINUX_ELSEWHERE true; ousage 9000 1000; rm -f "$PLOG"; "$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "3" "on, its lane still able, a better one's move refused: exit 3"
check "$(share)" "true" "…and the share stays on, where it can run"
rm -f "$T/gh/vars/CI_LINUX_TARGET.refuse"
echo '{"strict":false,"contexts":["check"],"checks":[{"context":"check","app_id":null}]}' > "$T/gh/rsc.json"
"$CP" "$R" --pick --apply > "$T/out" 2>&1
check "$(project) $(share)" "unset false" "on, a lane with more left, main no longer requiring check-linux: off, and no move"
R="$T/two10"; tworepo "$R"; setvar CI_LINUX_ELSEWHERE false; touch "$T/gh/vars/CI_LINUX_TARGET.refuse"; ousage 9000 1000
"$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "3" "off, its lane able, a better one's move refused on the way on: exit 3"
check "$(project) $(share)" "unset true" "…on where it stands, which can run it"
check "$(logrow CI_LINUX_ELSEWHERE | cut -d' ' -f1-3)" "false true oauth" "…and the log names the lane it came on at, not the refused one"
rm -f "$T/gh/vars/CI_LINUX_TARGET.refuse"
R="$T/two6"; tworepo "$R"; setvar CI_LINUX_TARGET "$SLUG_A"; ousage 23000 23000; "$CP" "$R" --pick > "$T/out" 2>&1
grep -q 'share CI_LINUX_ELSEWHERE: true → false (lane app: cci-a used 25300' "$T/out"; check "$?" "0" "both over, standing on the second lane: that lane named"
setvar CI_LINUX_TARGET "$SLUG_A "; ousage 9000 1000; "$CP" "$R" --pick --apply > "$T/out" 2>&1
check "$(project)" "$SLUG_A" "a padded variable, which the trigger would refuse, reads as no lane's and is rewritten"
printf 'gh/acme/demo \n' > "$R/.circleci/project-slug"; rm -f "$T/gh/vars/CI_LINUX_TARGET.json"; rm -f "$PLOG"; ousage 1000 2000; "$CP" "$R" --pick --apply > "$T/out" 2>&1
check "$(project)" "$SLUG_O" "a file line the trigger would refuse reads as no lane's: the variable takes over"
printf 'gh/acme/demo\r\n' > "$R/.circleci/project-slug"; rm -f "$T/gh/vars/CI_LINUX_TARGET.json" "$PLOG"; "$CP" "$R" --pick --apply > "$T/out" 2>&1
check "$(project)" "$SLUG_O" "…a CR too, which grep keeps: the pick reads the line as the trigger does"
printf '# a comment first\n%s\n' "$SLUG_O" > "$R/.circleci/project-slug"
R="$T/two8"; tworepo "$R"; setvar CI_LINUX_TARGET circleci/ORG/THIRD; touch "$T/gh/vars/CI_LINUX_TARGET.refuse"; ousage 1000 2000
"$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "3" "on a project no lane names, the move refused: exit 3"
check "$(share)" "false" "…off: where it runs is judged by nobody"
grep -q 'true → false (lane oauth: no lane names its project, and the move to lane oauth was refused)' "$T/out"; check "$?" "0" "…saying so, no lane called out"
rm -f "$T/gh/vars/CI_LINUX_TARGET.refuse"
cp "$LANES" "$T/lanes.named"
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); [x.pop("projects",None) for x in d["lanes"]]; json.dump(d,open(sys.argv[1],"w"))' "$LANES"
R="$T/two7"; tworepo "$R"; touch "$T/gh/vars/CI_LINUX_TARGET.unread"; ousage 1000 23000; "$CP" "$R" --pick --apply > "$T/out" 2>&1
check "$(share)" "true" "two lanes, neither naming a project, the variable unread: a healthy share stays on"
setvar CI_LINUX_ELSEWHERE false; rm -f "$PLOG"; "$CP" "$R" --pick --apply > "$T/out" 2>&1
check "$(share)" "false" "…and an off one does not come on: the variable may be one left behind"
setvar CI_LINUX_ELSEWHERE true; rm -f "$T/gh/vars/CI_LINUX_TARGET.unread"; "$CP" "$R" --pick --apply > "$T/out" 2>&1
grep -q 'share CI_LINUX_ELSEWHERE: true, stays (lane oauth:' "$T/out"; check "$?" "0" "two lanes, neither naming a project, the variable unset: the first judged, as before"
setvar CI_LINUX_TARGET "$SLUG_A"; "$CP" "$R" --pick --apply > "$T/out" 2>&1
grep -q "share CI_LINUX_ELSEWHERE: true → false (lane oauth: CI_LINUX_TARGET holds $SLUG_A, which no lane names)" "$T/out"; check "$?" "0" "neither naming one, a variable left behind: the trigger goes where no lane is judged, so off"
check "$(share)" "false" "…off"
"$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "3" "…and every pass says so with exit 3 until someone clears it"
setvar CI_LINUX_ELSEWHERE true; "$CP" "$R" --pick > "$T/out" 2>&1; check "$?" "3" "…a pass without --apply as well"
setvar CI_LINUX_ELSEWHERE true; setvar CI_LINUX_TARGET "$SLUG_O"; "$CP" "$R" --pick --apply > "$T/out" 2>&1
check "$(share)" "true" "neither naming one, the variable equal to the file: nothing left behind"
setvar CI_LINUX_TARGET "$SLUG_A"; : > "$R/.github/workflows/check-linux.yml"; "$CP" "$R" --pick --apply > "$T/out" 2>&1
check "$(share)" "true" "neither naming one, a trigger that ignores the variable: it steers nothing"
cp "$T/lanes.named" "$LANES"
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["lanes"][2].pop("projects"); json.dump(d,open(sys.argv[1],"w"))' "$LANES"
R="$T/two9"; tworepo "$R"; touch "$T/gh/vars/CI_LINUX_TARGET.unread"; ousage 1000 23000
"$CP" "$R" --pick --apply > "$T/out" 2>&1
check "$(share)" "true" "unread, and only a lane that names no project out: the share cannot stand there"
cp "$T/lanes.named" "$LANES"; : > "$R/.github/workflows/check-linux.yml"; ousage 23000 1000; "$CP" "$R" --pick --apply > "$T/out" 2>&1
check "$(share)" "false" "unread, a trigger that ignores it, the file's lane out: where it stands is known, so off"
setvar CI_LINUX_ELSEWHERE true; ousage 1000 23000; "$CP" "$R" --pick --apply > "$T/out" 2>&1
check "$(share)" "true" "…the file's lane able, another out: it stays, on the lane it is known to stand on"
rm -f "$T/gh/vars/CI_LINUX_TARGET.unread"
cp "$T/lanes.named" "$LANES"

R="$T/two3"; tworepo "$R"; setvar CI_LINUX_TARGET "$SLUG_A"
ousage 1000 unread; "$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "0" "one org unread, and the share on it"
grep -q 'share lane app: not chosen, usage of cci-a unread (no token)' "$T/out"; check "$?" "0" "…unread never counts as left"
check "$(project)" "$SLUG_O" "…the project leaves it, at once"
ousage unread 1000; backproj; "$CP" "$R" --pick --apply > "$T/out" 2>&1
check "$(project)" "$SLUG_A" "the other one unread: the same, the other way"
ousage 1000 unread; rm -f "$PLOG"; setvar CI_LINUX_ELSEWHERE false; setvar CI_LINUX_TARGET "$SLUG_A"; "$CP" "$R" --pick --apply > "$T/out" 2>&1
check "$(project) $(share)" "$SLUG_O true" "off, coming on, the project on the unread org: it comes on at the one that reads"
ousage unread unread; "$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$(share)" "false" "both unread: the share goes off (fail closed)"
setvar CI_LINUX_ELSEWHERE true; rm -f "$USAGE"; "$CP" "$R" --pick --apply > "$T/out" 2>&1
grep -q 'share lane oauth: not chosen, no usage at' "$T/out"; check "$?" "0" "no usage file: both lanes not chosen…"
check "$(share)" "false" "…and the share off"

R="$T/two4"; tworepo "$R"; touch "$T/gh/vars/CI_LINUX_TARGET.unread"; ousage 23000 1000
"$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "0" "the project variable unread, a lane out: not a failure"
grep -q 'share CI_LINUX_TARGET: unread' "$T/out"; check "$?" "0" "…said"
grep -q 'share CI_LINUX_ELSEWHERE: true → false (lane oauth: CI_LINUX_TARGET is unread, and a lane it may stand on is out)' "$T/out"; check "$?" "0" "…naming the lane that is out, not the able one"
check "$(project)" "unset" "…nothing moved: what stands is unknown"
check "$(share)" "false" "…and the share off, which needs no project, for it may stand on that lane"
setvar CI_LINUX_ELSEWHERE true
ousage 1000 2000; "$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "0" "unread, every lane able: exit 0"
check "$(share)" "true" "…the share left as it is"
echo '{"strict":false,"contexts":["check"],"checks":[{"context":"check","app_id":null}]}' > "$T/gh/rsc.json"
"$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$(share)" "false" "unread, a lane able, main no longer requiring check-linux: off, which needs no project"
setvar CI_LINUX_ELSEWHERE true
echo '{"strict":false,"contexts":["check","ci/circleci: check-linux"],"checks":[{"context":"check","app_id":null},{"context":"ci/circleci: check-linux","app_id":-1}]}' > "$T/gh/rsc.json"
ousage 23000 23000; "$CP" "$R" --pick --apply > "$T/out" 2>&1
check "$(share)" "false" "unread, and no lane under budget: the share still goes off, which needs no project"
ousage 1000 23000; backproj; "$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "0" "unread, off, a lane under: exit 0"
grep -q 'share CI_LINUX_TARGET: unread' "$T/out"; check "$?" "0" "…said"
check "$(share)" "false" "…and it does not come on: nowhere known to come on at"
setvar CI_LINUX_ELSEWHERE true
rm -f "$T/gh/vars/CI_LINUX_TARGET.unread"
ousage 23000 1000; printf '# the variable, in a comment: CI_LINUX_TARGET\n' > "$R/.github/workflows/check-linux.yml"; "$CP" "$R" --pick --apply > "$T/out" 2>&1
grep -q 'share lane app: not chosen, check-linux.yml reads no CI_LINUX_TARGET, so its project is out of reach' "$T/out"; check "$?" "0" "a trigger that reads no variable: a move there would move nothing"
check "$(project)" "unset" "…nothing written"
check "$(share)" "false" "…and with oauth over, the share goes off"
setvar CI_LINUX_ELSEWHERE true; setvar CI_LINUX_TARGET "$SLUG_A"; rm -f "$PLOG"; ousage 1000 23000; "$CP" "$R" --pick --apply > "$T/out" 2>&1
grep -q 'share CI_LINUX_ELSEWHERE: true, stays (lane oauth:' "$T/out"; check "$?" "0" "the variable on the App org, a trigger that ignores it: the file's org is where the share stands"
check "$(share)" "true" "…so it stays on, judged by that org"
rm -f "$T/gh/vars/CI_LINUX_TARGET.json"
setvar CI_LINUX_ELSEWHERE true; rm -f "$R/.github/workflows/check-linux.yml" "$PLOG"; ousage 1000 2000; "$CP" "$R" --pick --apply > "$T/out" 2>&1
grep -q 'share CI_LINUX_ELSEWHERE: true, stays (lane oauth:' "$T/out"; check "$?" "0" "no check-linux.yml at all: the file's project still stands"
echo '          PROJECT: ${{ vars.CI_LINUX_TARGET }}' > "$R/.github/workflows/check-linux.yml"
sed -i.bak 's/"projects": {"acme\/demo": "circleci\/ORG\/PROJ"}/"projects": {"acme\/other": "circleci\/ORG\/PROJ"}/' "$LANES" && rm -f "$LANES.bak"
ousage 23000 1000; "$CP" "$R" --pick --apply > "$T/out" 2>&1
grep -q 'share lane app: not chosen, names no project for acme/demo' "$T/out"; check "$?" "0" "a lane that names another repo's project only: never this repo's"
check "$(project) $(share)" "unset false" "…nothing moved, and the share off: oauth is over"
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["lanes"][2]["projects"]=["circleci/ORG/PROJ"]; json.dump(d,open(sys.argv[1],"w"))' "$LANES"
"$CP" "$R" --pick > "$T/out" 2>&1; check "$?" "2" "a lane's projects that is no map: refused"
grep -q "lane app's \`projects\` maps" "$T/out"; check "$?" "0" "…naming the lane"
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["lanes"][2]["projects"]={"acme/demo":"not a slug"}; json.dump(d,open(sys.argv[1],"w"))' "$LANES"
"$CP" "$R" --pick > "$T/out" 2>&1; check "$?" "2" "a project that is no slug: refused at the pick, never a held pull request"
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["lanes"][2]["projects"]={"demo":"circleci/ORG/PROJ"}; json.dump(d,open(sys.argv[1],"w"))' "$LANES"
"$CP" "$R" --pick > "$T/out" 2>&1; check "$?" "2" "a key that is no <owner>/<repo>: refused"
cp "$T/lanes.two" "$LANES"; cp "$T/budgets.two" "$BUDGETS"; mv "$T/gh/rsc.two" "$T/gh/rsc.json"; rm -rf "$T/gh/vars"; rm -f "$PLOG"

echo "the pick: the Linux share on GitHub Actions beside the CircleCI orgs (linux-on-actions)"
cp "$LANES" "$T/lanes.gha"; cp "$BUDGETS" "$T/budgets.gha"; cp "$T/gh/rsc.json" "$T/gh/rsc.gha"
cat > "$LANES" <<'EOF'
{"lanes": [
 {"name": "mac", "runs_on": ["self-hosted", "macOS", "laptop"], "runs": ["macos"]},
 {"name": "oauth", "provider": "circleci", "runs": ["linux"], "account": "cci-o", "projects": {"acme/demo": "gh/acme/demo"}},
 {"name": "app", "provider": "circleci", "runs": ["linux"], "account": "cci-a", "projects": {"acme/demo": "circleci/ORG/PROJ"}},
 {"name": "gha", "runs_on": "ubuntu-latest", "runs": ["linux", "public"], "account": "gh-u", "projects": {"acme/demo": "actions"}}]}
EOF
cat > "$BUDGETS" <<'EOF'
{"reserve": 0.2, "accounts": {"cci-o": {"provider": "circleci", "org_slug": "gh/acme", "month_credits": 30000},
 "cci-a": {"provider": "circleci", "org_slug": "circleci/ORG", "month_credits": 30000},
 "gh-u": {"provider": "github", "user": "acme", "month_minutes": 3000}}}
EOF
gusage() { # gusage <oauth credits> <app credits> <github minutes>: the desk's file for all three accounts
  python3 -c 'import json,sys,time
def row(v, u): return {"state":"ok","month_used":float(v),"week_used":0,"net_amount":0,"unit":u}
json.dump({"as_of":int(time.time()),"accounts":{"cci-o":row(sys.argv[2],"credits"),"cci-a":row(sys.argv[3],"credits"),"gh-u":row(sys.argv[4],"minutes")}},open(sys.argv[1],"w"))' "$USAGE" "$1" "$2" "$3"; }
R="$T/gha"; tworepo "$R"; setvar CI_LINUX_ELSEWHERE false; rm -f "$PLOG"
gusage 29443 33299 2; "$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "0" "both CircleCI orgs over, GitHub's minutes under: exit 0"
grep -q 'share CI_LINUX_TARGET: gh/acme/demo → actions (lane gha: 2398 of 3000 minutes left above the reserve)' "$T/out"; check "$?" "0" "…the Actions lane judged by the GitHub minutes"
grep -q 'share lane oauth: not chosen, an Actions lane runs the share for acme/demo' "$T/out"; check "$?" "0" "…the CircleCI lanes read and said, not chosen"
check "$(project) $(share)" "actions true" "…the target moves to actions, then the share comes on"
check "$(logrow CI_LINUX_TARGET)" "gh/acme/demo actions gha gh api -X DELETE repos/acme/demo/actions/variables/CI_LINUX_TARGET" "…the move logged with its undo (created: a DELETE, back to the file's project)"
rm -f "$PLOG"; setvar CI_LINUX_TARGET actions
gusage 10000 33299 100; "$CP" "$R" --pick > "$T/out" 2>&1
grep -q 'share CI_LINUX_ELSEWHERE: true, stays (lane gha:' "$T/out"; check "$?" "0" "13,000 credits left (43%) against 2,300 minutes (77%): the share of the month left decides, never the raw number"
gusage 1000 33299 2500; "$CP" "$R" --pick > "$T/out" 2>&1
grep -q "share lane oauth: not chosen, an Actions lane runs the share for acme/demo" "$T/out"; check "$?" "0" "GitHub's minutes past the reserve, OAuth has credits: CircleCI is read, never chosen once the Actions lane is in the file"
grep -q "actions → gh/acme/demo" "$T/out"; check "$?" "1" "…the target never moves back to CircleCI"
gusage 29443 33299 2500; "$CP" "$R" --pick --apply > "$T/out" 2>&1
check "$(share)" "false" "every lane out: the share off, the Macs take the whole line"
rm -f "$T/gh/rsc.json" "$PLOG"; setvar CI_LINUX_ELSEWHERE false
echo '{"name":"main","protected":true,"protection":{"required_status_checks":{"contexts":["check","ci/circleci: check-linux"],"checks":[{"context":"check","app_id":null},{"context":"ci/circleci: check-linux","app_id":null}]}}}' > "$T/gh/branch.json"
gusage 29443 33299 2; "$CP" "$R" --pick --apply > "$T/out" 2>&1
check "$(share)" "true" "the protection endpoint refused (not an admin), the branch's own read names check-linux: the share comes on (logbook #6)"
rm -f "$T/gh/branch.json"; setvar CI_LINUX_ELSEWHERE false; rm -f "$PLOG"
"$CP" "$R" --pick --apply > "$T/out" 2>&1
grep -q "main's required checks unread" "$T/out"; check "$?" "0" "neither read answers: said unread"
check "$(share)" "false" "…never taken for required, the share stays off"
echo '{"name":"main","protected":true,"protection":{"enabled":false,"required_status_checks":{"enforcement_level":"off","contexts":[],"checks":[]}}}' > "$T/gh/branch.json"
"$CP" "$R" --pick --apply > "$T/out" 2>&1
grep -q "main's required checks unread" "$T/out"; check "$?" "0" "the branch's read lists nothing (a ruleset, or protection it cannot see): the protection endpoint judges, unread here"
check "$(share)" "false" "…never read as \"not required\""
rm -f "$T/gh/branch.json"
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["lanes"][3]["projects"]={"acme/demo":"gh/acme/demo"}; json.dump(d,open(sys.argv[1],"w"))' "$LANES"
"$CP" "$R" --pick > "$T/out" 2>&1; check "$?" "2" "an Actions lane whose target is a CircleCI project: refused"
grep -q "lane gha's \`projects\` maps" "$T/out"; check "$?" "0" "…naming the lane"
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["lanes"][3]["projects"]={"acme/demo":"actions"}; d["lanes"][0]["projects"]={"acme/demo":"actions"}; json.dump(d,open(sys.argv[1],"w"))' "$LANES"
"$CP" "$R" --pick > "$T/out" 2>&1; check "$?" "2" "a self-hosted lane naming the share: refused (GitHub's hosted runners only)"
grep -q "lane gha's" "$T/out"; check "$?" "1" "…and not for the Actions lane, which is valid again"
echo '{"at": 9999999999, "repo": "acme/demo", "variable": "CI_CIRCLECI_PROJECT", "from": "a", "to": "b"}' > "$PLOG"
check "$(python3 -c 'import importlib.machinery as m, importlib.util as u, sys; l=m.SourceFileLoader("cp", sys.argv[1]); c=u.module_from_spec(u.spec_from_loader("cp", l)); l.exec_module(c); print(c.last_flip("acme/demo"))' "$CP")" \
  "0" "a log row under the variable's old name (CI_CIRCLECI_PROJECT) is no runs-on flip either"
cp "$T/lanes.gha" "$LANES"; cp "$T/budgets.gha" "$BUDGETS"; mv "$T/gh/rsc.gha" "$T/gh/rsc.json"; rm -rf "$T/gh/vars"; rm -f "$PLOG"
# share.sh is public since free CI's S2 (.github/ci/, beside its list); a copy without it says skip
SH="$M/../../.github/ci/share.sh"
if [ -f "$SH" ]; then
  bash "$SH" linux-ids > "$T/out" 2>&1 || true
  check "$(python3 -c 'import json,sys; v=json.load(open(sys.argv[1])); print(isinstance(v, list) and "plugin" in v and "helm-ask-old" in v)' "$T/out" 2>&1)" "True" "share.sh linux-ids: the Linux list as one JSON array, the Actions road's matrix"
  bash "$SH" linux-ids HEAD > "$T/out" 2>&1 || true
  check "$(python3 -c 'import json,sys; v=json.load(open(sys.argv[1])); print(isinstance(v, list) and "plugin" in v)' "$T/out" 2>&1)" "True" "share.sh linux-ids BASE: a JSON array of the ids reached (nothing changed: the whole list)"
  # the list is linux-ids beside share.sh; CircleCI's static matrix must hold the same ids, where it is
  S="$T/share"; mkdir -p "$S/.github/ci" "$S/.github/workflows" "$S/.circleci/parts"
  cp "$SH" "$S/.github/ci/share.sh"; cp "$M/../../.github/workflows/check.yml" "$S/.github/workflows/check.yml"
  printf '# a comment, then the ids\nplugin\n\n  helm  # trailing words go\n' > "$S/.github/ci/linux-ids"
  check "$(bash "$S/.github/ci/share.sh" linux-ids 2>&1)" '["plugin", "helm"]' "share.sh reads linux-ids: one id a line, comments and blanks skipped"
  check "$(bash "$S/.github/ci/share.sh" line "$S" | head -1)" "claude plugin validate --strict ." "share.sh line DIR: DIR's check line, its first command"
  # the step's block ends at its own column: a job after check's (the shares' road) is no part of the line
  mkdir -p "$T/share-fx/.github/workflows"
  printf '%s\n' 'jobs:' '  check:' '    steps:' '      - name: check' '        run: |' '          a && { b || c; }' '' '          && d' \
    '  plan:' '    if: >-' '      x && y' '    steps:' '      - run: e' > "$T/share-fx/.github/workflows/check.yml"
  check "$(bash "$S/.github/ci/share.sh" line "$T/share-fx" | tr '\n' '|')" "a|{ b || c; }|d|" "…up to the block's end, never into the job after it"
  printf '              id: [helm, plugin]\n' > "$S/.circleci/parts/check-linux.yml"
  check "$(bash "$S/.github/ci/share.sh" linux-ids 2>&1)" '["plugin", "helm"]' "…a CircleCI matrix of the same ids, in any order: the same list"
  printf '              id: [plugin, helm, keel]\n' > "$S/.circleci/parts/check-linux.yml"
  bash "$S/.github/ci/share.sh" linux-ids > "$T/out" 2>&1; check "$?" "2" "…a CircleCI matrix of other ids: refused, so the shares cannot drift"
  grep -q "is not .github/ci/linux-ids" "$T/out"; check "$?" "0" "…saying which file differs"
  rm -rf "$S/.circleci"; printf 'helm\nplugin # a comment\nhelm\n' > "$S/.github/ci/linux-ids"
  bash "$S/.github/ci/share.sh" linux-ids > "$T/out" 2>&1; check "$?" "2" "a linux-ids naming one id twice: refused, never two legs of one suite"
  grep -q "names helm more than once" "$T/out"; check "$?" "0" "…naming it"
  : > "$S/.github/ci/linux-ids"
  bash "$S/.github/ci/share.sh" linux-ids > /dev/null 2>&1; check "$?" "2" "an empty linux-ids: refused, never an empty matrix"
  # The shares' commands at once, bounded by CI_SHARE_JOBS (mac-share-speed, 2026-11-06): stand-in suites a, b and
  # c in the macOS share, d on the Linux list. a waits for c to start, so it says whether two ran at once; b fails
  # at once and marks its end, so c says whether it waited for b's slot (2 at once: a and b, then c)
  P="$T/pool"; PX="$T/pool-fx"; mkdir -p "$P/.github/ci" "$P/.github/workflows" "$P/modules/wharf-runs/bin"
  cp "$SH" "$P/.github/ci/share.sh"; cp "$M/../wharf-runs/bin/check_scope.py" "$P/modules/wharf-runs/bin/" 2>/dev/null || true
  printf '%s\n' 'jobs:' '  check:' '    steps:' '      - name: check' '        run: |' \
    '          bash modules/a/tests/check.sh && bash modules/b/tests/check.sh && bash modules/c/tests/check.sh && bash modules/d/tests/check.sh' \
    > "$P/.github/workflows/check.yml"
  printf 'd\n' > "$P/.github/ci/linux-ids"
  for x in a b c d; do mkdir -p "$P/modules/$x/tests"; done
  printf '%s\n' 'n=0; while [ ! -f "$PX/c-started" ] && [ "$n" -lt "${WAIT:-120}" ]; do sleep 0.5; n=$((n + 1)); done' \
    '[ -f "$PX/c-started" ] && echo "a saw c" || echo "a alone"; echo a-out' > "$P/modules/a/tests/check.sh"
  printf '%s\n' 'echo b-out; sleep 2; : > "$PX/b-done"; exit 1' > "$P/modules/b/tests/check.sh"
  printf '%s\n' '[ -f "$PX/b-done" ] && echo "c after b" || echo "c before b"; : > "$PX/c-started"; echo c-out' > "$P/modules/c/tests/check.sh"
  printf '%s\n' 'echo d-out' > "$P/modules/d/tests/check.sh"
  pool() { rm -rf "$PX"; mkdir -p "$PX"; PX="$PX" bash "$P/.github/ci/share.sh" "$@" > "$T/out" 2> "$T/err"; }
  seq_of() { grep -E '^(=== (bash|rc=)|SKIP [abcd]:|[abcd]-out$)' "$T/out" | sed -E 's/^=== rc=([0-9]+) .*/rc=\1/; s/^=== bash modules\/(.)\/.*/run \1/; s/^(SKIP .):.*/\1/' | tr '\n' '|'; }
  pool macos; check "$?" "1" "share.sh macos at once: a failing command fails the share"
  check "$(seq_of)" "run a|a-out|rc=0|run b|b-out|rc=1|run c|c-out|rc=0|" "…each command printed whole, in the line's order, though b ended first"
  check "$(grep -c -e '^a saw c$' -e '^c after b$' "$T/out")" "2" "…two at once by default (a saw c start), never three (c waited for b's slot)"
  check "$(grep -c '^=== commands: at most 2 at once' "$T/out")" "1" "…said once"
  check "$(sed -n '/^=== the macOS share/,$p' "$T/out" | sed -E 's/ [0-9]+s / /' | tr '\n' '|')" \
    "=== the macOS share: 1 failed (a LINUX line is check-linux's, which scopes its own)|PASS  a|FAIL  b|PASS  c|LINUX  d|" "…the verdict and the summary as before, in the line's order"
  WAIT=0 CI_SHARE_JOBS=1 pool macos; check "$?" "1" "CI_SHARE_JOBS=1: one after another, the failure kept"
  check "$(seq_of):$(grep -c -e '^a alone$' -e '^c after b$' "$T/out"):$(grep -c '^=== commands:' "$T/out")" \
    "run a|a-out|rc=0|run b|b-out|rc=1|run c|c-out|rc=0|:2:0" "…in the line's order, streamed, no pool"
  CI_SHARE_JOBS=x pool macos; check "$?:$(grep -c 'CI_SHARE_JOBS=x is no count' "$T/err"):$(grep -c '^a saw c$' "$T/out")" "1:1:1" "a CI_SHARE_JOBS that is no count: said, and two at once"
  CI_SHARE_JOBS=0 pool macos; check "$(grep -c 'CI_SHARE_JOBS=0 is no count' "$T/err"):$(grep -c '^=== commands: at most 2' "$T/out")" "1:1" "…0 too: never a share that runs nothing"
  CI_SHARE_JOBS=99999999999999999999 pool macos; check "$?:$(grep -c 'is no count from 1 to 9999' "$T/err"):$(grep -c '^=== commands: at most 2' "$T/out")" "1:1:1" "…a count past bash's integer test too: said, and two at once, never a pool that starts nothing"
  check "$(grep -c '^=== started [abc]$' "$T/out")" "3" "…each command named live as it starts, so a killed step still says what ran"
  # a runner killed before it writes its end (SIGKILL, a failed write): read from its status, a failure, never a hang.
  # c kills share.sh's own child, found by walking up from itself: how many shells sit between depends on the bash
  # (5.1+ execs the last command of a subshell, macOS's 3.2 forks), so never `$PPID`
  cp "$P/modules/c/tests/check.sh" "$T/c.keep"
  printf '%s\n' 'echo c-out; top=$(cat "$PX/share.pid"); p=$$' \
    'while pp=$(ps -o ppid= -p "$p" | tr -d " "); [ -n "$pp" ] && [ "$pp" != 1 ] && [ "$pp" != "$top" ]; do p=$pp; done' \
    '[ "$pp" = "$top" ] && kill -9 "$p"; sleep 5' > "$P/modules/c/tests/check.sh"
  rm -rf "$PX"; mkdir -p "$PX"
  WAIT=0 PX="$PX" bash -c 'echo $$ > "$PX/share.pid"; exec bash "$0" macos' "$P/.github/ci/share.sh" > "$T/out" 2>&1 & sp=$!
  n=0; while kill -0 "$sp" 2>/dev/null && [ "$n" -lt 120 ]; do sleep 0.5; n=$((n + 1)); done
  kill -0 "$sp" 2>/dev/null && { kill "$sp"; echo "share.sh hung" >> "$T/out"; }; wait "$sp"; r=$?
  check "$r:$(grep -c '^=== c ended with no end file' "$T/out"):$(grep -c 'share.sh hung' "$T/out")" "1:1:0" "a pool runner that died with no end file: c failed, the share ended"
  check "$(sed -n '/^=== the macOS share/,$p' "$T/out" | sed -E 's/ [0-9]+s / /' | tr '\n' '|')" \
    "=== the macOS share: 2 failed (a LINUX line is check-linux's, which scopes its own)|PASS  a|FAIL  b|FAIL  c|LINUX  d|" "…in the summary as a failure"
  cp "$T/c.keep" "$P/modules/c/tests/check.sh"
  # a cancel: TERM to share.sh while b runs (its own TERM trap prints) and a, after it in the line, has ended unprinted
  Q="$T/pool-term"; mkdir -p "$Q/.github/ci" "$Q/.github/workflows" "$Q/modules/a/tests" "$Q/modules/b/tests" "$Q/modules/d/tests"
  cp "$SH" "$Q/.github/ci/share.sh"; printf 'd\n' > "$Q/.github/ci/linux-ids"
  printf '%s\n' 'jobs:' '  check:' '    steps:' '      - name: check' '        run: |' \
    '          bash modules/b/tests/check.sh && bash modules/a/tests/check.sh && bash modules/d/tests/check.sh' > "$Q/.github/workflows/check.yml"
  printf '%s\n' 'echo a-out; : > "$PX/a-done"' > "$Q/modules/a/tests/check.sh"
  # b's pid is what the case watches (never a ps grep: another run on this login has a b too), and its loop is bounded
  printf '%s\n' 'trap "echo b-trapped; exit 143" TERM' 'echo b-start; echo $$ > "$PX/b-pid"; : > "$PX/b-live"' \
    'n=0; while [ "$n" -lt 600 ]; do sleep 0.2; n=$((n + 1)); done' > "$Q/modules/b/tests/check.sh"
  printf '%s\n' 'echo d-out' > "$Q/modules/d/tests/check.sh"
  rm -rf "$PX"; mkdir -p "$PX"; PX="$PX" bash "$Q/.github/ci/share.sh" macos > "$T/out" 2>&1 & sp=$!
  n=0; while { [ ! -f "$PX/a-done" ] || [ ! -f "$PX/b-live" ]; } && [ "$n" -lt 120 ]; do sleep 0.5; n=$((n + 1)); done
  sleep 2; kill -TERM "$sp"; wait "$sp"; r=$?
  check "$r:$(grep -E '^(=== [ab] \(|b-start|b-trapped|a-out)' "$T/out" | tr '\n' '|')" "143:=== b (interrupted)|b-start|b-trapped|=== a (ended)|a-out|" \
    "a cancel: the running command stopped and its own trap's lines printed, the ended one after it printed once, in the line's order"
  bp="$(cat "$PX/b-pid" 2>/dev/null)"
  n=0; while [ -n "$bp" ] && kill -0 "$bp" 2>/dev/null && [ "$n" -lt 10 ]; do sleep 0.5; n=$((n + 1)); done
  check "$([ -n "$bp" ] && ! kill -0 "$bp" 2>/dev/null && echo gone)" "gone" "…and no command left running"
  [ -z "$bp" ] || kill -9 "$bp" 2>/dev/null
  # --scoped: the pull request's merge commit changes b's suite alone, so a and c print their SKIP line in their place
  if [ -f "$P/modules/wharf-runs/bin/check_scope.py" ]; then
    g() { git -C "$P" -c user.name=t -c user.email=t@t -c commit.gpgsign=false "$@"; }
    g init -q && g checkout -q -b base && g add -A && g commit -qm base && g checkout -q -b topic \
      && echo note > "$P/modules/b/tests/note" && g add -A && g commit -qm topic && g checkout -q base \
      && g merge -q --no-ff --no-edit topic
    pool macos --scoped; check "$?" "1" "share.sh macos --scoped at once: b runs and fails"
    check "$(seq_of)" "SKIP a|run b|b-out|rc=1|SKIP c|" "…the SKIP lines unchanged, in the line's order"
    check "$(sed -n '/^=== the macOS share/,$p' "$T/out" | sed -E 's/ [0-9]+s / /' | tr '\n' '|')" \
      "=== the macOS share: 1 failed (a LINUX line is check-linux's, which scopes its own)|SKIP  a|FAIL  b|SKIP  c|LINUX  d|" "…and in the summary"
    # a build round (mac-rounds-lighter): ROUND_LEFT's suites are left to the landing check, by the scoped share alone
    g checkout -q topic && echo note > "$P/modules/a/tests/note" && echo note > "$P/modules/c/tests/note" && g add -A && g commit -qm more \
      && g checkout -q base && g reset -q --hard base~1 && g merge -q --no-ff --no-edit topic
    cp "$P/modules/c/tests/check.sh" "$T/c.keep"; echo 'echo "c-out"; echo "c leaves [$TIER_LEFT] and [${ROUND_LEFT-unset}]"' > "$P/modules/c/tests/check.sh"
    rl='{"a": {"whole": false, "lines": "one\tthe landing runs it\n"}, "b": {"whole": true, "lines": "two\tthe landing runs it\n"}, "c": {"whole": false, "lines": "x\twhy\ny\twhy\n"}}'
    WAIT=0 ROUND_LEFT="$rl" pool macos --scoped; check "$?" "0" "a round's share: the failing suite it leaves out does not run"
    check "$(seq_of)" "run a|a-out|rc=0|SKIP b|run c|c-out|rc=0|" "…b is a SKIP line in its place"
    check "$(grep -c '^SKIP b: the landing runs it$' "$T/out"):$(grep -A1 '^c leaves' "$T/out" | tr '\n\t' '|:')" "1:c leaves [x:why|y:why] and [unset]|" \
      "…with its reason, and c's own runner is told what to leave out, the whole round's list to nobody"
    for bad in 'not json' '[]' '{"b": {"whole": "yes", "lines": "two\twhy\n"}}' '{"b": {"whole": true, "lines": ""}}' '{"b": {"whole": true, "lines": "two"}}'; do
      WAIT=0 ROUND_LEFT="$bad" pool macos --scoped
      check "$?:$(seq_of):$(grep -c 'nothing is left out' "$T/err")" "1:run a|a-out|rc=0|run b|b-out|rc=1|run c|c-out|rc=0|:1" "…a list that does not read ($bad): every suite runs"
    done
    WAIT=0 ROUND_LEFT="$rl" pool macos; check "$?:$(seq_of):$(grep -c '^c leaves \[\]' "$T/out")" "1:run a|a-out|rc=0|run b|b-out|rc=1|run c|c-out|rc=0|:1" \
      "the share a push or the nightly runs takes no round's list"
    cp "$T/c.keep" "$P/modules/c/tests/check.sh"
  else
    echo "  skip no wharf-runs check_scope.py beside wharf: the scoped share case"
  fi
  # CI road launcher sentinel (suite-job-guard): share.sh wraps every suite under modules/regatta/tests/lib/suite.sh's
  # sentinel, so an unstubbed launchctl bootstrap fails naming the call and never reaches the launcher behind it.
  if [ -f "$M/../regatta/tests/lib/suite.sh" ]; then
    LS="$T/share-sent"; mkdir -p "$LS/.github/ci" "$LS/.github/workflows" "$LS/modules/regatta/tests/lib" "$LS/modules/leak/tests" "$LS/modules/rd/tests" "$T/sh-behind"
    cp "$SH" "$LS/.github/ci/share.sh"; cp "$M/../regatta/tests/lib/suite.sh" "$LS/modules/regatta/tests/lib/suite.sh"
    printf '%s\n' 'jobs:' '  check:' '    steps:' '      - name: check' '        run: |' \
      '          bash modules/leak/tests/check.sh && bash modules/rd/tests/check.sh' > "$LS/.github/workflows/check.yml"
    printf 'leak\n' > "$LS/.github/ci/linux-ids"
    printf '%s\n' 'launchctl bootstrap gui/501 /tmp/ci-leak.plist || true' > "$LS/modules/leak/tests/check.sh"
    printf '%s\n' 'launchctl print gui/501/ci-probe' > "$LS/modules/rd/tests/check.sh"
    printf '#!/bin/sh\nprintf "%%s\\n" "$*" >> "%s/sh-behind.calls"\necho "standin $*"\n' "$T" > "$T/sh-behind/launchctl"
    chmod +x "$T/sh-behind/launchctl"
    sh_path=""; _oifs="$IFS"; IFS=:
    for _d in $PATH; do [ -n "${_LAUNCHER_SENTINEL:-}" ] && [ "$_d" = "$_LAUNCHER_SENTINEL/bin" ] && continue; sh_path="${sh_path:+$sh_path:}$_d"; done
    IFS="$_oifs"
    rm -f "$T/sh-behind.calls"
    env -u _LAUNCHER_SENTINEL PATH="$T/sh-behind:$sh_path" bash "$LS/.github/ci/share.sh" linux leak > "$T/out" 2>&1; rc=$?
    check "$rc:$([ -f "$T/sh-behind.calls" ] && echo reached || echo clean):$(grep -c 'launchctl bootstrap gui/501 /tmp/ci-leak.plist' "$T/out")" "1:clean:1" \
      "share.sh linux: unstubbed launchctl bootstrap fails naming the call and never reaches the launcher behind the sentinel"
    rm -f "$T/sh-behind.calls"
    printf 'rd\n' > "$LS/.github/ci/linux-ids"
    env -u _LAUNCHER_SENTINEL PATH="$T/sh-behind:$sh_path" bash "$LS/.github/ci/share.sh" macos > "$T/out" 2>&1; rc=$?
    check "$rc:$([ -f "$T/sh-behind.calls" ] && echo reached || echo clean):$(grep -c 'launchctl bootstrap gui/501 /tmp/ci-leak.plist' "$T/out")" "1:clean:1" \
      "share.sh macos: unstubbed launchctl bootstrap fails naming the call and never reaches the launcher behind the sentinel"
    rm -f "$T/sh-behind.calls"
    env -u _LAUNCHER_SENTINEL PATH="$T/sh-behind:$sh_path" bash "$LS/.github/ci/share.sh" linux rd > "$T/out" 2>&1; rc=$?
    check "$rc:$(grep -c '^print gui/501/ci-probe$' "$T/sh-behind.calls" 2>/dev/null || echo 0)" "0:1" \
      "share.sh linux: read verb (launchctl print) still reaches the launcher behind the sentinel"
  fi
  # check.yml's two roads: the shares' jobs only where no runner variable is set, each behind check's own
  # condition, and their verdict under `check` only when every share passed (free CI's S2)
  cat > "$T/roads.py" <<'PY'
import sys, yaml
d = yaml.safe_load(open(sys.argv[1]))
j = d["jobs"]
base = "(github.event_name != 'push' || vars.CI_SKIP_MAIN_PUSH != 'true')"
free = "!vars.CI_RUNS_ON && !vars.CI_RUNS_ON_FULL"
bad = []
if list(j)[0] != "check": bad.append("check is not the first job (ci-provider reads its runs-on first)")
for n in ("plan", "gather"):
    if base not in j[n]["if"] or free not in j[n]["if"] or "draft" not in j[n]["if"]: bad.append(n + "'s if")
if j["suite"]["needs"] != "plan": bad.append("suite needs plan")
if sorted(j["gather"]["needs"]) != ["check", "plan", "suite"]: bad.append("gather's needs")
if not j["gather"]["name"].startswith("${{") or "'check'" not in j["gather"]["name"]: bad.append("gather's name")
if "'check (the rest)'" not in j["check"]["name"]: bad.append("check's name on the shares' road")
steps = {s.get("name"): s.get("if", "") for s in j["check"]["steps"]}
if "share.sh rest" not in [s.get("run", "") for s in j["check"]["steps"] if s.get("name") == "check, the rest"][0]: bad.append("the rest's step")
for n in ("check", "check, the macOS share"):
    if "(vars.CI_RUNS_ON || vars.CI_RUNS_ON_FULL)" not in steps[n]: bad.append(n + " runs on the shares' road too")
if "share.sh linux" not in j["suite"]["steps"][-1]["run"]: bad.append("suite's step")
# the three share steps run their commands CI_SHARE_JOBS at once: the repository variable, passed in (mac-share-speed)
for n in ("check, the macOS share", "check, the rest", "check, the scoped whole line"):
    st = [s for s in j["check"]["steps"] if s.get("name") == n][0]
    if (st.get("env") or {}).get("CI_SHARE_JOBS") != "${{ vars.CI_SHARE_JOBS }}": bad.append(n + " passes no CI_SHARE_JOBS")
# the twin's macOS job (free CI's S4): advisory (gather never needs it, nothing requires it), on the shares' road alone,
# behind plan's private-repo refusal, on no pull request (helloworld's nightly holds on any red or queued check of the
# twin PR), on macos-latest, its share's own timeout inside the job's, and a last step that times it
m = j.get("macos")
if not m: bad.append("no macos job")
else:
    if m["needs"] != "plan": bad.append("macos needs plan")
    if "macos" in j["gather"]["needs"]: bad.append("gather waits on the advisory macos job")
    if m["runs-on"] != "macos-latest": bad.append("macos runs-on")
    if free not in m["if"] or base not in m["if"]: bad.append("macos's if")
    if not m["if"].startswith("github.event_name != 'pull_request' &&"): bad.append("macos runs on the twin PR, which the nightly waits on")
    # a status function drops the implicit success(): a failed plan (a private repo's refusal) would run it, billed
    if any(f in m["if"] for f in ("cancelled()", "always()", "failure()", "success()")): bad.append("macos's if runs past a failed plan")
    if m["name"] == "check" or "'check'" in m["name"]: bad.append("macos is named check")
    if "continue-on-error" in m: bad.append("job-level continue-on-error on macos: its step outcomes are the verdict")
    if not 0 < int(m["timeout-minutes"]) <= 30: bad.append("macos's timeout")
    runs = [st.get("run", "") for st in m["steps"]]
    if not any("share.sh macos" in r and "--scoped" not in r for r in runs): bad.append("macos's share step")
    # green whatever the share does: its verdict is the notice, not the job's colour
    sh = [st for st in m["steps"] if "share.sh macos" in st.get("run", "")]
    su = [st for st in m["steps"] if st.get("id") == "setup"]
    if not sh or sh[0].get("continue-on-error") is not True or sh[0].get("id") != "share": bad.append("macos's share step can turn the job red")
    elif not 0 < int(sh[0].get("timeout-minutes", 0)) < int(m["timeout-minutes"]): bad.append("macos's share outlives the job's timeout, which fails the job")
    if not su or su[0].get("continue-on-error") is not True: bad.append("macos's setup step can turn the job red")
    if "steps.share.outcome" not in str(m["steps"][-1].get("env")): bad.append("macos's minutes step reads no share outcome")
    if (m["steps"][-1].get("env") or {}).get("HEAD_SHA") != "${{ github.sha }}": bad.append("macos's minutes step names no head")
    if "macos-share-minutes" not in m["steps"][-1]["run"] or "always()" not in str(m["steps"][-1].get("if")): bad.append("macos's minutes step")
    if any(st.get("name") == "check" for st in m["steps"]): bad.append("a macos step named check: share.sh reads the line from it")
print(bad or "ok")
PY
  check "$(python3 "$T/roads.py" "$M/../../.github/workflows/check.yml" 2>&1)" "ok" "check.yml: the shares' road beside the runner's, one verdict named check"
else
  echo "  skip no .github/ci/share.sh in this copy"
fi

fi

echo "check-linux.yml's trigger: the project variable, else the file, each org's road (ci-two-orgs)"
# The workflow's own step run under a stand-in curl, against a scratch checkout. .github/workflows/check-linux.yml
# is private (off the allowlist): the twin has none, and says skip.
WF="$M/../../.github/workflows/check-linux.yml"
if [ -f "$WF" ]; then
  W="$T/ciwf"; mkdir -p "$W/bin" "$W/tmp"
  cat > "$W/extract.py" <<'PY'
import sys, yaml
d = yaml.safe_load(open(sys.argv[1], encoding="utf-8"))
step = next(s for s in d["jobs"]["trigger"]["steps"] if s.get("id") == "plan")
open(sys.argv[2], "w", encoding="utf-8").write(step["run"])
PY
  python3 "$W/extract.py" "$WF" "$W/step.sh"
  cat > "$W/bin/curl" <<'PY'
#!/usr/bin/env python3
import os, sys
a = sys.argv[1:]
url = next(x for x in a if x.startswith("https://"))
post = "-X" in a and a[a.index("-X") + 1] == "POST"
if "api.github.com" in url and not post:
    ans, code = (os.environ.get("STATUS_JSON") or '{"statuses":[]}'), "200"
elif post:
    body = "".join(sys.stdin.read().split())
    open(os.environ["CURL_LOG"], "a").write("%s %s\n" % (url, body))
    ans, code = ('{}' if "api.github.com" in url else '{"id":"p-1","number":7}'), "201"
    if os.environ.get("CURL_NO_PIPELINE"):
        ans, code = '{"message":"Ignoring pipeline due to CI skip in the commit"}', "200"
else:
    ans, code = '{"state":"created"}', "200"
if "-o" in a:
    open(a[a.index("-o") + 1], "w").write(ans)
else:
    sys.stdout.write(ans)
if "-w" in a:
    sys.stdout.write(code)
PY
  chmod +x "$W/bin/curl"
  git init -q --bare "$W/origin.git"
  git clone -q "$W/origin.git" "$W/co" 2>/dev/null
  mkdir -p "$W/co/.circleci"
  printf 'parameters:\n  check_linux:\n    type: boolean\n' > "$W/co/.circleci/config.yml"
  printf '# the default\ngh/acme/demo\n' > "$W/co/.circleci/project-slug"
  mkdir -p "$W/co/.github/ci"
  printf 'case "$1" in linux-ids) echo %s ;; *) echo "RUN a stand-in scope" ;; esac\n' "'[\"helm\"]'" > "$W/co/.github/ci/share.sh"
  git -C "$W/co" checkout -q -b b; git -C "$W/co" add -A; git -C "$W/co" -c user.name=t -c user.email=t@t commit -qm x
  git -C "$W/co" push -q origin b 2>/dev/null
  step() { # step <PROJECT>: the workflow's step, as GitHub runs it; prints its exit code
    : > "$W/calls"
    : > "$W/ghout"
    (cd "$W/co" && env PATH="$W/bin:$PATH" CURL_LOG="$W/calls" RUNNER_TEMP="$W/tmp" GH_TOKEN=x CIRCLECI_TOKEN=tok ELSEWHERE=true \
      PROJECT="$1" REPO=acme/demo SHA="$(git rev-parse HEAD)" BRANCH=b BASE=main GITHUB_OUTPUT="$W/ghout" \
      RUN_URL=https://github.com/acme/demo/actions/runs/1 ACTIONS_RUNS=https://github.com/acme/demo/actions/runs/ \
      bash -e "$W/step.sh" > "$W/out" 2>&1); echo "$?"; }
  grep -q 'gather:' "$W/step.sh"; check "$?" "1" "the extracted step stops at the next job"
  bash -n "$W/step.sh"; check "$?" "0" "…and parses as bash"
  check "$(step actions)" "0" "the Actions road"
  check "$(tr '\n' ' ' < "$W/ghout")" 'road=actions ids=["helm"] ' "…its outputs: the road and share.sh's scoped list"
  grep -q '"state":"pending","context":"ci/circleci:check-linux"' "$W/calls"; check "$?" "0" "…check-linux pending on the head first"
  mv "$W/co/.github/ci/share.sh" "$W/co/.circleci/share.sh"
  check "$(step actions)" "0" "a head forked before free CI's S2, share.sh under .circleci/: the same road"
  check "$(tr '\n' ' ' < "$W/ghout")" 'road=actions ids=["helm"] ' "…its outputs read from the old path"
  grep -q '"state":"pending","context":"ci/circleci:check-linux"' "$W/calls"; check "$?" "0" "…check-linux pending there too"
  mv "$W/co/.circleci/share.sh" "$W/co/.github/ci/share.sh"
  check "$(step '')" "0" "the variable unset"
  check "$(cat "$W/calls")" 'https://circleci.com/api/v2/project/gh/acme/demo/pipeline {"branch":"b","parameters":{"check_linux":true}}' "…the file's project, an OAuth project's road"
  check "$(step gh/acme/other)" "0" "the variable on an OAuth project"
  check "$(cat "$W/calls")" 'https://circleci.com/api/v2/project/gh/acme/other/pipeline {"branch":"b","parameters":{"check_linux":true}}' "…takes the variable over the file"
  check "$(step circleci/ORG/PROJ)" "0" "the variable on a GitHub App project"
  check "$(cat "$W/calls")" 'https://circleci.com/api/v2/project/circleci/ORG/PROJ/pipeline/run {"config":{"branch":"b"},"checkout":{"branch":"b"},"parameters":{"check_linux":true}}' "…the Trigger Pipeline road, which alone takes one"
  grep -q 'pipeline p-1 created' "$W/out"; check "$?" "0" "…and the job waits for it as on the OAuth road"
  export CURL_NO_PIPELINE=1; check "$(step circleci/ORG/PROJ)" "1" "a 200 on that road, no pipeline created: the job fails"
  unset CURL_NO_PIPELINE
  grep -q 'CircleCI started no pipeline: Ignoring pipeline due to CI skip' "$W/out"; check "$?" "0" "…saying so, not 'refused'"
  printf '# only a comment\n' > "$W/co/.circleci/project-slug"; git -C "$W/co" add -A; git -C "$W/co" -c user.name=t -c user.email=t@t commit -qm y; git -C "$W/co" push -q origin b 2>/dev/null
  check "$(step '')" "1" "no variable, and a file with no slug: the job fails"
  check "$(cat "$W/calls")" "" "…nothing triggered"
  grep -q "'' is no project slug" "$W/out"; check "$?" "0" "…in one line, not silently"
  check "$(step 'gh/acme')" "1" "a variable that is no project slug: the job fails"
  check "$(cat "$W/calls")" "" "…nothing triggered"
  grep -q "'gh/acme' is no project slug" "$W/out"; check "$?" "0" "…in one line"
  grep -q 'PROJECT: ${{ vars.CI_LINUX_TARGET }}' "$WF"; check "$?" "0" "the step's env takes the repository variable"
  # ci-linux-scope S2: the Linux carry judges scope-silent paths by the base's own list, the judge worktree's share.sh
  grep -q 'cmds="$(bash "$J/.github/ci/share.sh" linux-cmds' "$WF"; check "$?" "0" "the carry reads the base's Linux list (the judge's share.sh linux-cmds)"
  grep -q 'carry "$BEFORE" "$SHA" --base "origin/$BASE" ${scope\[@\]+"${scope\[@\]}"}' "$WF"; check "$?" "0" "…and passes it to the base's pr carry as --scope"
  grep -q -E -- '(--scope |--scope$|linux-cmds)' "$M/../../.github/workflows/check.yml"; check "$?" "1" "…the Macs' carry (check.yml) passes none"
  check "$(grep -cF '^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$' "$WF" "$CP" | cut -d: -f2 | tr '\n' ' ')" "1 1 " "the trigger and the pick read a project slug alike"
  # carry target_url filter (hosted-ci-never-blocks): a PR local-pass status never counts as a prior Linux run;
  # an Actions run URL or CircleCI URL does
  mkdir -p "$W/co/modules/wharf/libexec"
  printf 'print("CARRY same patch")\n' > "$W/co/modules/wharf/libexec/pr"
  git -C "$W/co" add modules/wharf/libexec/pr
  git -C "$W/co" -c user.name=t -c user.email=t@t commit -qm carry-judge
  git -C "$W/co" push -q origin HEAD:refs/heads/main 2>/dev/null
  git -C "$W/co" fetch -q origin main 2>/dev/null
  BEFORE_SHA="$(git -C "$W/co" rev-parse HEAD)"
  echo next > "$W/co/note.md"; git -C "$W/co" add note.md
  git -C "$W/co" -c user.name=t -c user.email=t@t commit -qm next
  git -C "$W/co" push -q origin b 2>/dev/null
  local_url="https://github.com/acme/demo/pull/7#issuecomment-1"
  STATUS_JSON="{\"statuses\":[{\"context\":\"ci/circleci: check-linux\",\"state\":\"success\",\"target_url\":\"$local_url\"}]}" \
    BEFORE="$BEFORE_SHA" step actions > /dev/null
  grep -q '^check-linux: green, carried from' "$W/out"; check "$?" "1" "carry ignores pr merge's local-pass status target_url"
  grep -q '"description":"carriedfrom' "$W/calls"; check "$?" "1" "…never posting carried green from it"
  for run_url in "https://github.com/acme/demo/actions/runs/5" "https://app.circleci.com/pipelines/gh/acme/demo/1"; do
    rm -rf "$W/tmp/carry-judge"; git -C "$W/co" worktree prune
    STATUS_JSON="{\"statuses\":[{\"context\":\"ci/circleci: check-linux\",\"state\":\"success\",\"target_url\":\"$run_url\"}]}" \
      BEFORE="$BEFORE_SHA" step actions > /dev/null
    grep -q '^check-linux: green, carried from' "$W/out"; check "$?" "0" "carry accepts prior Linux run URL ($run_url)"
  done
  # landing-churn: a push whose patch carries waits on the older head's run still going, rather than starting the
  # share again; a run that ended reads as its own head's verdict; no carry, another workflow's run or a CircleCI
  # pipeline runs as before. A map-based stand-in curl: each GET answered by the first key its URL holds.
  mkdir -p "$W/bin2"
  cat > "$W/bin2/curl" <<'PY'
#!/usr/bin/env python3
import json, os, sys
a = sys.argv[1:]
url = next(x for x in a if x.startswith("https://"))
post = "-X" in a and a[a.index("-X") + 1] == "POST"
def nth(key):   # how many times this key was asked before, counted in a file beside the log
    f = os.environ["CURL_LOG"] + ".n." + "".join(c for c in key if c.isalnum())
    n = int(open(f).read()) if os.path.exists(f) else 0
    open(f, "w").write(str(n + 1))
    return n
if post:
    body = "".join(sys.stdin.read().split())
    open(os.environ["CURL_LOG"], "a").write("%s %s\n" % (url, body))
    codes = (os.environ.get("POST_CODES") or "201").split(",")
    ans, code = "{}", codes[min(nth("post"), len(codes) - 1)]
else:
    m = json.load(open(os.environ["GH_MAP"]))
    key = next((k for k in m if k in url), None)
    hit = m.get(key)
    if isinstance(hit, list):   # one answer a read, in turn, the last one kept
        hit = hit[min(nth(key), len(hit) - 1)]
    ans, code = json.dumps(hit if hit is not None else {"statuses": []}), "200"
if "-o" in a:
    open(a[a.index("-o") + 1], "w").write(ans)
else:
    sys.stdout.write(ans)
if "-w" in a:
    sys.stdout.write(code)
PY
  chmod +x "$W/bin2/curl"
  # the base's judge: `pr carry` keeps the patch unless NO_CARRY says otherwise
  printf 'import os, sys\nif os.environ.get("NO_CARRY"):\n    print("RUN its lines differ"); sys.exit(1)\nprint("CARRY same patch")\n' \
    > "$W/co/modules/wharf/libexec/pr"
  git -C "$W/co" add modules/wharf/libexec/pr
  git -C "$W/co" -c user.name=t -c user.email=t@t commit -qm carry-judge-2
  git -C "$W/co" push -q origin HEAD:refs/heads/main 2>/dev/null
  git -C "$W/co" fetch -q origin main 2>/dev/null
  echo again > "$W/co/note.md"; git -C "$W/co" add note.md
  git -C "$W/co" -c user.name=t -c user.email=t@t commit -qm again
  git -C "$W/co" push -q origin b 2>/dev/null
  HEAD_SHA="$(git -C "$W/co" rev-parse HEAD)"
  ROOT=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
  R41=https://github.com/acme/demo/actions/runs/41
  ghmap() { # ghmap <BEFORE state> <BEFORE target> <run 41 status> <run 41 path> <ROOT state[,state…]> [<head state> <head target> [<head description>]]
    # run 41 is PR 7's (RUN_PR another: a PR that shares the commit)
    python3 - "$@" > "$W/map.json" <<'PY'
import json, os, sys
a = sys.argv[1:] + ["", "", ""]
# a pending of this file's own Actions road carries the forward's mark; ROOT_OLD=1 is a run of the file before it
mark = "" if os.environ.get("ROOT_OLD") else "the Linux suites run on GitHub Actions; its gather forwards"
st = lambda s, u, d="": {"statuses": [{"context": "ci/circleci: check-linux", "state": s, "target_url": u, "description": d}] if s else []}
root = [st(x, os.environ["R41"], mark if x == "pending" else "") for x in a[4].split(",")]   # "pending,failure": in turn
m = {"/commits/%s/status" % os.environ["BEFORE_SHA"]: st(a[0], a[1]),
     "/commits/%s/status" % os.environ["ROOT"]: root if len(root) > 1 else root[0],
     "/commits/%s/status" % os.environ["HEAD_SHA"]: st(a[5], a[6], a[7]),
     "/actions/runs/41": {"status": a[2], "head_sha": os.environ["ROOT"], "path": a[3],
                          "pull_requests": [{"number": int(os.environ.get("RUN_PR") or 7)}]}}
print(json.dumps(m))
PY
  }
  export BEFORE_SHA ROOT R41 HEAD_SHA
  step2() { # step2 [env…]: the trigger's step on the map stand-in, the previous head BEFORE_SHA; prints its exit code
    : > "$W/calls"; : > "$W/ghout"; rm -f "$W"/calls.n.*
    rm -rf "$W/tmp/carry-judge"; git -C "$W/co" worktree prune
    (cd "$W/co" && env PATH="$W/bin2:$PATH" GH_MAP="$W/map.json" CURL_LOG="$W/calls" RUNNER_TEMP="$W/tmp" GH_TOKEN=x \
      CIRCLECI_TOKEN=tok ELSEWHERE=true PROJECT=actions REPO=acme/demo SHA="$HEAD_SHA" BRANCH=b BASE=main PR=7 \
      GITHUB_OUTPUT="$W/ghout" RUN_URL=https://github.com/acme/demo/actions/runs/1 \
      ACTIONS_RUNS=https://github.com/acme/demo/actions/runs/ "$@" bash -e "$W/step.sh" > "$W/out" 2>&1); echo "$?"; }
  states() { grep -o '"state":"[a-z]*","context":"ci/circleci:check-linux","description":"[^"]*","target_url":"[^"]*"' "$W/calls" \
               | sed -E 's/"state":"([a-z]*)".*"description":"([^"]{0,13})[^"]*","target_url":"[^"]*\/([0-9]+)"/\1:\2:\3/' | tr '\n' ' '; }
  WCL=check-linux.yml
  ghmap pending "$R41" in_progress ".github/workflows/$WCL" pending
  check "$(step2 BEFORE="$BEFORE_SHA")" "0" "the wait: the previous head pending on a run still going, the patch carried"
  check "$(states)" "pending:run1waitsonru:41 " "…posts pending on the head, the run waited on its target, and nothing else"
  grep -q '"description":"run1waitsonrun41(aaaaaaaa):' "$W/calls"; check "$?" "0" "…records this exact waiting trigger before the carry text (S13)"
  check "$(tr '\n' ' ' < "$W/ghout")" "waits=true " "…its output says it waits: no road, no suites, supersede leaves that run going"
  grep -q 'waits on run 41 on aaaaaaaa, still going' "$W/out"; check "$?" "0" "…saying the run's gather forwards the verdict"
  ghmap pending "$R41" in_progress ".github/workflows/$WCL" pending,success
  check "$(step2 BEFORE="$BEFORE_SHA")" "0" "the run ended as the head began to wait (its gather saw no waiter)"
  check "$(states)" "pending:run1waitsonru:41 success:carriedfromaa:41 " "…its verdict is read from its own head and posted here"
  check "$(step2 BEFORE="$BEFORE_SHA" POST_CODES=201,500,201)" "1" "…and when that green is refused"
  check "$(states)" "pending:run1waitsonru:41 success:carriedfromaa:41 error:thetriggersto:1 " \
    "…an error naming this run replaces the wait, never a pending for an ended run (round 3 of the build review)"
  ghmap pending "$R41" in_progress ".github/workflows/$WCL" pending,failure
  step2 BEFORE="$BEFORE_SHA" > /dev/null
  check "$(states)" "pending:run1waitsonru:41 pending:theLinuxsuite:1 " "…a red is no verdict here (that run saw an older main): this head runs its own share"
  check "$(tr '\n' ' ' < "$W/ghout")" 'road=actions ids=["helm"] ' "…its outputs say so, no waits"
  check "$(step2 BEFORE="$BEFORE_SHA" POST_CODES=201,500,201)" "1" "…and when the share's pending is then refused"
  check "$(states)" "pending:run1waitsonru:41 pending:theLinuxsuite:1 error:therunitwaite:1 " \
    "…the wait's pending is replaced by an error naming this run, never a pending for an ended run (round 2 of the build review)"
  ghmap pending "$R41" in_progress ".github/workflows/$WCL" success
  check "$(step2 BEFORE="$BEFORE_SHA")" "0" "the run's gather posted green on its own head while GitHub still reads it going"
  check "$(states)" "success:carriedfrom$(printf %.2s "$BEFORE_SHA"):1 " "…its green carries at once, no wait"
  ROOT_OLD=1 ghmap pending "$R41" in_progress ".github/workflows/$WCL" pending
  check "$(step2 BEFORE="$BEFORE_SHA")" "0" "a run going under the file before the wait (its pending has no forward's mark)"
  check "$(states)" "pending:theLinuxsuite:1 " "…is never waited on: its gather has no forward; this head runs its own share (round 2 of the build review)"
  ghmap pending "$R41" completed ".github/workflows/$WCL" success
  check "$(step2 BEFORE="$BEFORE_SHA")" "0" "the previous head still pending, its run already ended green"
  check "$(states)" "success:carriedfrom$(printf %.2s "$BEFORE_SHA"):1 " "…the plain carry from its verdict, no wait"
  check "$(cat "$W/ghout")" "" "…and no waits output"
  ghmap pending "$R41" completed ".github/workflows/$WCL" failure
  step2 BEFORE="$BEFORE_SHA" > /dev/null
  check "$(states)" "pending:theLinuxsuite:1 " "…its run ended red: nothing carried, the share runs"
  ghmap pending "$R41" in_progress ".github/workflows/$WCL" pending
  check "$(step2 BEFORE="$BEFORE_SHA" NO_CARRY=1)" "0" "the previous head's run going, the patch not carried"
  check "$(states)" "pending:theLinuxsuite:1 " "…the share runs on this head, as before"
  check "$(tr '\n' ' ' < "$W/ghout")" 'road=actions ids=["helm"] ' "…no waits output: supersede stops the older run"
  grep -q 'nothing carried from .*waiting on run 41, RUN its lines differ' "$W/out"; check "$?" "0" "…saying why"
  ghmap pending "$R41" in_progress ".github/workflows/check.yml" pending
  step2 BEFORE="$BEFORE_SHA" > /dev/null
  check "$(states)" "pending:theLinuxsuite:1 " "a pending that names another workflow's run: never waited on"
  RUN_PR=8 ghmap pending "$R41" in_progress ".github/workflows/$WCL" pending
  step2 BEFORE="$BEFORE_SHA" > /dev/null
  check "$(states)" "pending:theLinuxsuite:1 " "a run of another PR at the same commit: never waited on, its gather forwards to that PR's head (round 3 of the build review)"
  check "$(tr '\n' ' ' < "$W/ghout")" 'road=actions ids=["helm"] ' "…no waits output"
  RUN_PR=8 ghmap "" "" in_progress ".github/workflows/$WCL" pending pending "$R41"
  step2 > /dev/null
  check "$(states)" "pending:theLinuxsuite:1 " "…nor kept waiting on by a reopen"
  ghmap pending https://app.circleci.com/pipelines/gh/acme/demo/9 in_progress ".github/workflows/$WCL" pending
  step2 BEFORE="$BEFORE_SHA" > /dev/null
  check "$(states)" "pending:theLinuxsuite:1 " "a pending CircleCI pipeline: never waited on (it posts to its own head)"
  ghmap "" "" in_progress ".github/workflows/$WCL" pending pending "$R41"
  check "$(step2)" "0" "a head that already waits (a reopen, a draft toggle): no BEFORE"
  check "$(cat "$W/calls")" "" "…posts nothing"
  check "$(tr '\n' ' ' < "$W/ghout")" "waits=true " "…and says it waits, so supersede leaves the run going"
  ghmap "" "" completed ".github/workflows/$WCL" pending pending "$R41"
  step2 > /dev/null
  check "$(states)" "pending:theLinuxsuite:1 " "…a waited run that ended (its forward missed): the head runs its own share"
  ghmap "" "" in_progress ".github/workflows/$WCL" failure pending "$R41"
  check "$(step2)" "0" "rerun from inside the waited run's gather: GitHub still reads it going, its red already on its own head"
  check "$(states)" "pending:theLinuxsuite:1 " "…no second wait: the head runs its own share (round 2 of the build review)"
  ghmap "" "" in_progress ".github/workflows/$WCL" failure pending "$R41" "waits on run 41 (aaaaaaaa): same patch"
  check "$(step2 POST_CODES=500,201)" "1" "…and when its share's pending is then refused"
  check "$(states)" "pending:theLinuxsuite:1 error:therunitwaite:1 " "…the wait it still holds is replaced by an error naming this run (round 3 of the build review)"
  ghmap "" "" in_progress ".github/workflows/$WCL" failure pending https://github.com/acme/demo/actions/runs/1
  check "$(step2 POST_CODES=500,201)" "1" "a head's own pending refused where it held no wait"
  check "$(states)" "pending:theLinuxsuite:1 " "…no error posted: nothing stale to replace"
  # ci-linux-scope S5 / ci-solid S13: held PR's push skips unless ci-asked is on; labeled/unlabeled roads; automerge skips ci-asked
  cat > "$W/s5_shape.py" <<'PY'
import sys, yaml
cl = yaml.safe_load(open(sys.argv[1], encoding="utf-8"))
am = yaml.safe_load(open(sys.argv[2], encoding="utf-8"))
am_tpl = yaml.safe_load(open(sys.argv[3], encoding="utf-8"))
types = cl[True]["pull_request"]["types"] if True in cl else cl["on"]["pull_request"]["types"]
print("types", "labeled" in types, "unlabeled" in types)
clg = cl["concurrency"]["group"]
print("cl-group", "-label" in clg, "label.name != 'ci-asked'" in clg, "label.name != 'hold'" in clg and "label.name != 'lander-hold'" in clg)
tif = " ".join(cl["jobs"]["trigger"]["if"].split())
print("cl-if", "ci-asked" in tif, "hold" in tif, "lander-hold" in tif)
for name, doc in (("am", am), ("am-tpl", am_tpl)):
    g = doc["concurrency"]["group"]
    aif = " ".join(doc["jobs"]["automerge"]["if"].split())
    print(name, "-asked" in g and "ci-asked" in g, "label.name != 'ci-asked'" in aif)
PY
  python3 "$W/s5_shape.py" "$WF" "$M/../../.github/workflows/automerge.yml" "$M/templates/code/.github/workflows/automerge.yml" > "$W/s5.shape" 2>&1
  check "$(sed -n 1p "$W/s5.shape")" "types True True" "check-linux.yml triggers on labeled and unlabeled (ci-linux-scope S5)"
  check "$(sed -n 2p "$W/s5.shape")" "cl-group True True True" "…only skipped label events get -label (active ci-asked and hold/lander-hold lifts serialize on the head's group)"
  check "$(sed -n 3p "$W/s5.shape")" "cl-if True True True" "…trigger if admits only ci-asked on labeled and hold/lander-hold on unlabeled"
  check "$(sed -n 4p "$W/s5.shape")" "am True True" "automerge.yml skips ci-asked events in its if and isolates them in -asked group"
  check "$(sed -n 5p "$W/s5.shape")" "am-tpl True True" "…and the automerge.yml template carries the same skip and group"
  mkdir -p "$W/bin3"
  cat > "$W/bin3/curl" <<'PY'
#!/usr/bin/env python3
import json, os, sys
a = sys.argv[1:]
url = next(x for x in a if x.startswith("https://"))
post = "-X" in a and a[a.index("-X") + 1] == "POST"
if post:
    body = "".join(sys.stdin.read().split())
    open(os.environ["CURL_LOG"], "a").write("%s %s\n" % (url, body))
    ans, code = "{}", "201"
elif "/labels" in url:
    ans, code = os.environ.get("LABELS_JSON", "[]"), os.environ.get("LABELS_CODE", "200")
elif "/pulls/" in url:
    code = os.environ.get("LABELS_CODE", "200")
    if "PR_JSON" in os.environ:
        ans = os.environ["PR_JSON"]
    elif os.environ.get("PULL_JSON"):
        ans, code = os.environ["PULL_JSON"], "200"
    elif code != "200":
        ans = os.environ.get("LABELS_JSON", "[]")
    else:
        labels = json.loads(os.environ.get("LABELS_JSON", "[]"))
        body = None if os.environ.get("BODY_NULL") else os.environ.get("BODY_TEXT", "")
        ans = json.dumps({"labels": labels, "body": body})
elif "/actions/runs/" in url:
    ans, code = os.environ.get("RUN_JSON", '{"status":"completed","head_sha":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","path":".github/workflows/check-linux.yml","pull_requests":[{"number":7}]}'), "200"
else:
    smap = json.loads(os.environ["STATUS_MAP"]) if os.environ.get("STATUS_MAP") else {}
    hit = next((v for k, v in smap.items() if k in url), None)
    ans, code = (json.dumps(hit) if hit is not None else os.environ.get("STATUS_JSON", '{"statuses":[]}')), "200"
if "-o" in a:
    open(a[a.index("-o") + 1], "w").write(ans)
else:
    sys.stdout.write(ans)
if "-w" in a:
    sys.stdout.write(code)
PY
  chmod +x "$W/bin3/curl"
  # the skip waits for the askers on the base (ci-solid S13's build review): the cases' origin/main carries check_ci.py's
  # marker, made by plumbing so branch b and the remote stay as they are
  NOASK_MAIN="$(git -C "$W/co" rev-parse refs/remotes/origin/main)"
  GIT_INDEX_FILE="$W/askidx" git -C "$W/co" read-tree "$NOASK_MAIN"
  askblob="$(printf 'CI_ASKED = "ci-asked"\n' | git -C "$W/co" hash-object -w --stdin)"
  GIT_INDEX_FILE="$W/askidx" git -C "$W/co" update-index --add --cacheinfo "100644,$askblob,modules/wharf-runs/bin/check_ci.py"
  ASK_MAIN="$(GIT_COMMITTER_DATE="@$(( $(date +%s) - 20000 )) +0000" git -C "$W/co" -c user.name=t -c user.email=t@t commit-tree "$(GIT_INDEX_FILE="$W/askidx" git -C "$W/co" write-tree)" \
    -p "$NOASK_MAIN" -m asker)"
  git -C "$W/co" update-ref refs/remotes/origin/main "$ASK_MAIN"
  step3() { # step3 <ACTION> [env…]: S5 trigger cases on HEAD_SHA; prints exit code
    local act="$1"; shift
    : > "$W/calls"; : > "$W/ghout"
    (cd "$W/co" && env PATH="$W/bin3:$PATH" CURL_LOG="$W/calls" RUNNER_TEMP="$W/tmp" GH_TOKEN=x CIRCLECI_TOKEN=tok \
      ELSEWHERE=true PROJECT=actions REPO=acme/demo SHA="$HEAD_SHA" BRANCH=b BASE=main PR=7 ACTION="$act" \
      GITHUB_OUTPUT="$W/ghout" RUN_URL=https://github.com/acme/demo/actions/runs/1 \
      ACTIONS_RUNS=https://github.com/acme/demo/actions/runs/ "$@" bash -e "$W/step.sh" > "$W/out" 2>&1); echo "$?"; }
  check "$(step3 synchronize LABELS_JSON='[{"name":"hold"}]')" "0" "S5 synchronize: held without ci-asked exits 0"
  check "$(cat "$W/calls")" "" "…posts no status"
  check "$(tr '\n' ' ' < "$W/ghout")" "waits=true " "…outputs waits=true (no suites, no supersede)"
  grep -q 'check-linux: skipped — held, no check asked' "$W/out"; check "$?" "0" "…logs skipped — held, no check asked"
  git -C "$W/co" update-ref refs/remotes/origin/main "$NOASK_MAIN"
  check "$(step3 synchronize LABELS_JSON='[{"name":"hold"}]')" "0" "S5 synchronize: held and unasked, but the base has no asker yet"
  check "$(tr '\n' ' ' < "$W/ghout")" 'road=actions ids=["helm"] ' "…runs as before (a host's askers come from its main checkout)"
  grep -q 'has not carried an asker for 3 h yet: runs as before' "$W/out"; check "$?" "0" "…saying why"
  git -C "$W/co" update-ref refs/remotes/origin/main "$ASK_MAIN"
  check "$(step3 synchronize LABELS_JSON='[{"name":"hold"}]' ASKER_GRACE_S=99999999)" "0" "S5 synchronize: an asker newer than the grace on the base"
  check "$(tr '\n' ' ' < "$W/ghout")" 'road=actions ids=["helm"] ' "…runs as before (a check started before the landing never asks)"
  # revert + recent re-land: git log -1 reads the re-landing commit's timestamp, never the pre-revert one
  REVERT_MAIN="$(GIT_COMMITTER_DATE="@$(( $(date +%s) - 10000 )) +0000" git -C "$W/co" -c user.name=t -c user.email=t@t commit-tree "$(git -C "$W/co" rev-parse "$NOASK_MAIN^{tree}")" -p "$ASK_MAIN" -m revert-asker)"
  RELAND_MAIN="$(GIT_COMMITTER_DATE="@$(date +%s) +0000" git -C "$W/co" -c user.name=t -c user.email=t@t commit-tree "$(git -C "$W/co" rev-parse "$ASK_MAIN^{tree}")" -p "$REVERT_MAIN" -m reland-asker)"
  git -C "$W/co" update-ref refs/remotes/origin/main "$RELAND_MAIN"
  check "$(step3 synchronize LABELS_JSON='[{"name":"hold"}]')" "0" "S5 synchronize: reverted and recently re-landed asker restarts the 3 h grace"
  check "$(tr '\n' ' ' < "$W/ghout")" 'road=actions ids=["helm"] ' "…runs as before instead of taking the pre-revert timestamp"
  git -C "$W/co" update-ref refs/remotes/origin/main "$ASK_MAIN"
  check "$(step3 synchronize LABELS_JSON='[{"name":"lander-hold"}]')" "0" "S5 synchronize: lander-hold without ci-asked skips too"
  check "$(cat "$W/calls")" "" "…posts no status"
  check "$(step3 synchronize LABELS_JSON='[{"name":"hold"},{"name":"ci-asked"}]')" "0" "S5 synchronize: held with ci-asked runs"
  check "$(tr '\n' ' ' < "$W/ghout")" 'road=actions ids=["helm"] ' "…starts the Actions matrix"
  check "$(step3 synchronize LABELS_JSON='[]')" "0" "S5 synchronize: unheld PR runs"
  check "$(tr '\n' ' ' < "$W/ghout")" 'road=actions ids=["helm"] ' "…starts the Actions matrix"
  check "$(step3 synchronize LABELS_JSON='<html>502</html>' LABELS_CODE=502)" "0" "S5 synchronize: failed label read fails open"
  check "$(tr '\n' ' ' < "$W/ghout")" 'road=actions ids=["helm"] ' "…and runs the head"
  check "$(step3 labeled SHA="$BEFORE_SHA")" "0" "S5 labeled: moved tip steps aside"
  check "$(cat "$W/calls")" "" "…posts no status"
  check "$(tr '\n' ' ' < "$W/ghout")" "waits=true " "…outputs waits=true"
  grep -q 'its own run judges it' "$W/out"; check "$?" "0" "…saying its own run judges it"
  check "$(step3 labeled)" "0" "S5 labeled: current tip runs"
  check "$(tr '\n' ' ' < "$W/ghout")" 'road=actions ids=["helm"] ' "…starts the Actions matrix"
  check "$(step3 labeled LABELS_JSON='[{"name":"hold"}]')" "0" "S5 labeled: queued run after ci-asked was already removed skips"
  check "$(cat "$W/calls")" "" "…posts no status"
  check "$(tr '\n' ' ' < "$W/ghout")" "waits=true " "…outputs waits=true"
  check "$(step3 labeled LABELS_JSON='[{"name":"hold"},{"name":"ci-asked"}]' STATUS_JSON='{"statuses":[{"context":"ci/circleci: check-linux","state":"failure","target_url":"https://github.com/acme/demo/actions/runs/10"}]}')" \
    "0" "S5 labeled: head already judged failure spends nothing (never overwrites failure with pending)"
  check "$(cat "$W/calls")" "" "…posts no status"
  check "$(tr '\n' ' ' < "$W/ghout")" "waits=true " "…and starts no suites"
  check "$(step3 unlabeled LABELS_JSON='[]')" "0" "S5 unlabeled (hold lifted): unposted head runs"
  check "$(tr '\n' ' ' < "$W/ghout")" 'road=actions ids=["helm"] ' "…starts the Actions matrix"
  check "$(step3 unlabeled LABELS_JSON='[]' STATUS_JSON='{"statuses":[{"context":"ci/circleci: check-linux","state":"success","target_url":"https://github.com/acme/demo/actions/runs/9"}]}')" \
    "0" "S5 unlabeled: head already judged green spends nothing"
  check "$(cat "$W/calls")" "" "…posts no status"
  check "$(tr '\n' ' ' < "$W/ghout")" "waits=true " "…and starts no suites"
  check "$(step3 unlabeled LABELS_JSON='[{"name":"hold"}]')" "0" "S5 unlabeled (lander-hold lifted while owner hold stays): still held, skips"
  check "$(cat "$W/calls")" "" "…posts no status"
  check "$(step3 synchronize LABELS_JSON='[{"name":"hold"}]' STATUS_JSON='{"statuses":[{"context":"ci/circleci: check-linux","state":"pending","description":"waits on run 41 (aaaaaaaa): same patch","target_url":"https://github.com/acme/demo/actions/runs/41"}]}')" \
    "0" "S5 synchronize: gather rerun of a waiting head on a held PR after ci-asked left bypasses skip"
  check "$(tr '\n' ' ' < "$W/ghout")" 'road=actions ids=["helm"] ' "…and runs its own share rather than leaving waits-on-run pending forever"
  grep -q '"state":"pending"' "$W/calls"; check "$?" "0" "…replacing the orphaned wait with its own pending"
  # ci-churn S1: the round road. A PR labelled ci-round runs what round.py plans and posts `check-linux: round` only;
  # the scratch checkout has no round.py, so the plan does not read and the round's whole scope runs
  RP='{"labels":[{"name":"hold"},{"name":"ci-asked"},{"name":"ci-round"}],"body":"<!-- wharf-runs check --ci -->"}'
  check "$(step3 synchronize LABELS_JSON='[{"name":"hold"},{"name":"ci-asked"}]' PULL_JSON="$RP")" "0" "S1 a ci-round PR: the round road"
  check "$(tr '\n' ' ' < "$W/ghout")" 'road=actions ids=["helm"] round=true ' "…its scope, as a round"
  grep -q '"state":"pending","context":"check-linux:round"' "$W/calls"; check "$?" "0" "…pending under check-linux: round"
  grep -q 'ci/circleci:check-linux' "$W/calls"; check "$?" "1" "…and never the required context"
  grep -q "the earlier heads' verdicts did not read: the round's whole scope runs" "$W/out"; check "$?" "0" "…an unread plan runs the scope, said"
  printf 'print("[]"); print("carried 1 of 1: helm from aaaaaaaa")\n' > "$W/co/.github/ci/round.py"
  check "$(step3 synchronize LABELS_JSON='[{"name":"hold"},{"name":"ci-asked"}]' PULL_JSON="$RP")" "0" "S1 a round whose suites all carry"
  grep -q '"state":"success","context":"check-linux:round","description":"round:carried1of1:helmfromaaaaaaaa"' "$W/calls"
  check "$?" "0" "…posts its round green at once"
  grep -q 'road=' "$W/ghout"; check "$?" "1" "…and starts no suites"
  check "$(step3 synchronize LABELS_JSON='[{"name":"hold"},{"name":"ci-asked"}]' PULL_JSON='{"labels":[{"name":"ci-round"}],"body":"curated by `/finish`"}')" \
    "0" "S1 a ci-round label on a PR /finish curated"
  check "$(tr '\n' ' ' < "$W/ghout")" 'road=actions ids=["helm"] ' "…takes the full road"
  grep -q 'check-linux:round' "$W/calls"; check "$?" "1" "…posting no round status"
  check "$(step3 labeled LABELS_JSON='[{"name":"hold"},{"name":"ci-asked"}]' PULL_JSON="$RP" \
    STATUS_JSON='{"statuses":[{"context":"check-linux: round","state":"success","target_url":"https://github.com/acme/demo/actions/runs/9"}]}')" \
    "0" "S1 a label event on a head a round already judged"
  check "$(cat "$W/calls") $(tr '\n' ' ' < "$W/ghout")" " waits=true " "…spends nothing"
  # a round whose change no Linux suite reaches (docs alone) is green at once, as the full road's NONE (the S1 review)
  cp "$W/co/.github/ci/share.sh" "$W/share.keep"
  printf 'case "$1" in linux-ids) echo %s ;; scope) echo "NONE docs alone: no Linux suite reached" ;; esac\n' "'[\"helm\"]'" \
    > "$W/co/.github/ci/share.sh"
  check "$(step3 synchronize LABELS_JSON='[{"name":"hold"},{"name":"ci-asked"}]' PULL_JSON="$RP")" "0" "S1 a docs-only round"
  grep -q '"state":"success","context":"check-linux:round","description":"round:docsalone:noLinuxsuitereached"' "$W/calls"
  check "$?" "0" "…posts its round green at once, running nothing"
  check "$(grep -c 'road=actions' "$W/ghout")" "0" "…and starts no suite"
  cp "$W/share.keep" "$W/co/.github/ci/share.sh"
  rm -f "$W/co/.github/ci/round.py"
  # ci-ask-pin: pin ci-asked to the asked head in the PR body, gated on pin_asker_on_base (3 h grace on both askers)
  PIN_CHECK_BLOB="$(printf 'CI_ASKED = "ci-asked"\nCI_ASKED_PIN = "<!-- ci-asked: %%s -->"\n' | git -C "$W/co" hash-object -w --stdin)"
  PIN_PR_BLOB="$(printf 'import os, sys\nCI_ASKED_PIN = "<!-- ci-asked: %%s -->"\nif os.environ.get("NO_CARRY"):\n    print("RUN its lines differ"); sys.exit(1)\nprint("CARRY same patch")\n' | git -C "$W/co" hash-object -w --stdin)"
  GIT_INDEX_FILE="$W/pinidx" git -C "$W/co" read-tree "$ASK_MAIN"
  GIT_INDEX_FILE="$W/pinidx" git -C "$W/co" update-index --add --cacheinfo "100644,$PIN_CHECK_BLOB,modules/wharf-runs/bin/check_ci.py"
  PIN_HALF_MAIN="$(GIT_COMMITTER_DATE="@$(( $(date +%s) - 20000 )) +0000" git -C "$W/co" -c user.name=t -c user.email=t@t commit-tree "$(GIT_INDEX_FILE="$W/pinidx" git -C "$W/co" write-tree)" -p "$ASK_MAIN" -m pin-half)"
  GIT_INDEX_FILE="$W/pinidx" git -C "$W/co" update-index --add --cacheinfo "100644,$PIN_PR_BLOB,modules/wharf/libexec/pr"
  PIN_MAIN="$(GIT_COMMITTER_DATE="@$(( $(date +%s) - 20000 )) +0000" git -C "$W/co" -c user.name=t -c user.email=t@t commit-tree "$(GIT_INDEX_FILE="$W/pinidx" git -C "$W/co" write-tree)" -p "$ASK_MAIN" -m pin-asker)"
  HEAD_A="$BEFORE_SHA"
  PIN_A="WIP\n\n<!-- ci-asked: $HEAD_A -->"
  PIN_B="WIP\n\n<!-- ci-asked: $HEAD_SHA -->"
  # rollout grace: base lacks CI_ASKED_PIN -> fails open even when body pin mismatches
  git -C "$W/co" update-ref refs/remotes/origin/main "$ASK_MAIN"
  check "$(step3 synchronize LABELS_JSON='[{"name":"hold"},{"name":"ci-asked"}]' BODY_TEXT="$(printf "$PIN_A")")" \
    "0" "ci-ask-pin: base has no pinned asker yet -> pin mismatch fails open"
  check "$(tr '\n' ' ' < "$W/ghout")" 'road=actions ids=["helm"] ' "…runs as before"
  grep -q 'has not carried a pinned asker for 3 h yet: runs as before' "$W/out"; check "$?" "0" "…saying why"
  # base has pin only in check_ci.py (missing in pr) -> still fails open
  git -C "$W/co" update-ref refs/remotes/origin/main "$PIN_HALF_MAIN"
  check "$(step3 synchronize LABELS_JSON='[{"name":"hold"},{"name":"ci-asked"}]' BODY_TEXT="$(printf "$PIN_A")")" \
    "0" "ci-ask-pin: base carries pin only in check_ci.py (missing in pr) -> fails open"
  check "$(tr '\n' ' ' < "$W/ghout")" 'road=actions ids=["helm"] ' "…runs until both askers are on base"
  # base carries both pinned askers, newer than ASKER_GRACE_S -> fails open
  git -C "$W/co" update-ref refs/remotes/origin/main "$PIN_MAIN"
  check "$(step3 synchronize LABELS_JSON='[{"name":"hold"},{"name":"ci-asked"}]' BODY_TEXT="$(printf "$PIN_A")" ASKER_GRACE_S=99999999)" \
    "0" "ci-ask-pin: pinned askers newer than grace on base -> fails open"
  check "$(tr '\n' ' ' < "$W/ghout")" 'road=actions ids=["helm"] ' "…runs as before"
  # revert + recent re-land restarts the 3 h grace
  PIN_REVERT="$(GIT_COMMITTER_DATE="@$(( $(date +%s) - 10000 )) +0000" git -C "$W/co" -c user.name=t -c user.email=t@t commit-tree "$(git -C "$W/co" rev-parse "$ASK_MAIN^{tree}")" -p "$PIN_MAIN" -m revert-pin)"
  PIN_RELAND="$(GIT_COMMITTER_DATE="@$(date +%s) +0000" git -C "$W/co" -c user.name=t -c user.email=t@t commit-tree "$(git -C "$W/co" rev-parse "$PIN_MAIN^{tree}")" -p "$PIN_REVERT" -m reland-pin)"
  git -C "$W/co" update-ref refs/remotes/origin/main "$PIN_RELAND"
  check "$(step3 synchronize LABELS_JSON='[{"name":"hold"},{"name":"ci-asked"}]' BODY_TEXT="$(printf "$PIN_A")")" \
    "0" "ci-ask-pin: reverted and re-landed pinned asker restarts 3 h grace"
  check "$(tr '\n' ' ' < "$W/ghout")" 'road=actions ids=["helm"] ' "…runs as before instead of taking pre-revert timestamp"
  # aged pinned askers on base: checkpoint push B while ask is pinned to A skips and leaves A's run going
  git -C "$W/co" update-ref refs/remotes/origin/main "$PIN_MAIN"
  check "$(step3 synchronize LABELS_JSON='[{"name":"hold"},{"name":"ci-asked"}]' BODY_TEXT="$(printf "$PIN_A")")" \
    "0" "ci-ask-pin synchronize: held PR asked for A, push of B (no ask for B) skips"
  check "$(cat "$W/calls")" "" "…posts no status on B"
  check "$(tr '\n' ' ' < "$W/ghout")" "waits=true " "…outputs waits=true (no suites, no supersede: A's run keeps going)"
  grep -q "check-linux: skipped — held, ask is pinned to ${HEAD_A:0:12}, not ${HEAD_SHA:0:12}" "$W/out"; check "$?" "0" "…naming both pinned and pushed heads"
  check "$(step3 synchronize LABELS_JSON='[{"name":"lander-hold"},{"name":"ci-asked"}]' BODY_TEXT="$(printf "$PIN_A")")" \
    "0" "ci-ask-pin synchronize: lander-hold with ask pinned to A skips B too"
  check "$(tr '\n' ' ' < "$W/ghout")" "waits=true " "…outputs waits=true"
  # asking for B (re-pinned to B, labeled event on already-pushed B) runs B and supersedes A (no waits=true)
  check "$(step3 labeled LABELS_JSON='[{"name":"hold"},{"name":"ci-asked"}]' BODY_TEXT="$(printf "$PIN_B")")" \
    "0" "ci-ask-pin labeled: asking for already-pushed B runs B"
  check "$(tr '\n' ' ' < "$W/ghout")" 'road=actions ids=["helm"] ' "…starts B's suites without waits=true so supersede cancels A"
  # synchronize when ask is pinned to B runs B (including CRLF body from GitHub UI and two pins where B is last)
  check "$(step3 synchronize LABELS_JSON='[{"name":"hold"},{"name":"ci-asked"}]' BODY_TEXT="$(printf 'WIP\r\n\r\n<!-- ci-asked: %s -->\r\n' "$HEAD_SHA")")" \
    "0" "ci-ask-pin synchronize: pinned to B with CRLF body runs B"
  check "$(tr '\n' ' ' < "$W/ghout")" 'road=actions ids=["helm"] ' "…starts B's suites"
  check "$(step3 synchronize LABELS_JSON='[{"name":"hold"},{"name":"ci-asked"}]' BODY_TEXT="$(printf '<!-- ci-asked: %s -->\n\n<!-- ci-asked: %s -->' "$HEAD_A" "$HEAD_SHA")")" \
    "0" "ci-ask-pin synchronize: newest pin (last line) wins"
  check "$(tr '\n' ' ' < "$W/ghout")" 'road=actions ids=["helm"] ' "…runs B when B is the newest pin"
  # queued labeled event on old head A after pin moved to B skips with waits=true
  check "$(step3 labeled SHA="$HEAD_A" LABELS_JSON='[{"name":"hold"},{"name":"ci-asked"}]' BODY_TEXT="$(printf "$PIN_B")")" \
    "0" "ci-ask-pin labeled: stale labeled on A after pin moved to B skips"
  check "$(cat "$W/calls")" "" "…posts no status"
  check "$(tr '\n' ' ' < "$W/ghout")" "waits=true " "…outputs waits=true"
  # held PR with unpinned ci-asked (null body, empty body, or inline prose) fails open
  check "$(step3 synchronize LABELS_JSON='[{"name":"hold"},{"name":"ci-asked"}]' BODY_NULL=1)" \
    "0" "ci-ask-pin synchronize: null PR body with ci-asked fails open"
  check "$(tr '\n' ' ' < "$W/ghout")" 'road=actions ids=["helm"] ' "…runs as before"
  check "$(step3 synchronize LABELS_JSON='[{"name":"hold"},{"name":"ci-asked"}]' BODY_TEXT="inline \`<!-- ci-asked: $HEAD_A -->\` prose")" \
    "0" "ci-ask-pin synchronize: inline prose pin is ignored (unpinned ask fails open)"
  check "$(tr '\n' ' ' < "$W/ghout")" 'road=actions ids=["helm"] ' "…runs as before"
  # malformed PR JSON fails open
  check "$(step3 synchronize PR_JSON='{"message":"not a pr"}')" \
    "0" "ci-ask-pin synchronize: malformed /pulls JSON without labels array fails open"
  check "$(tr '\n' ' ' < "$W/ghout")" 'road=actions ids=["helm"] ' "…runs as before"
  # unheld (landing) PR behaves exactly as today even with a stale body pin to A
  check "$(step3 synchronize LABELS_JSON='[]' BODY_TEXT="$(printf "$PIN_A")")" \
    "0" "ci-ask-pin synchronize: unheld PR with stale pin to A behaves as today"
  check "$(tr '\n' ' ' < "$W/ghout")" 'road=actions ids=["helm"] ' "…starts B's suites without waits=true"
  # rebase/merge-main whose patch carries keeps today's wait-and-take-verdict road on a held PR asked for B
  CARRY_MAP="$(python3 -c 'import json, sys; a, root, r41 = sys.argv[1:4]; print(json.dumps({
    "/commits/" + a + "/status": {"statuses": [{"context": "ci/circleci: check-linux", "state": "pending", "target_url": r41, "description": "the Linux suites run on GitHub Actions; its gather forwards"}]},
    "/commits/" + root + "/status": {"statuses": [{"context": "ci/circleci: check-linux", "state": "pending", "target_url": r41, "description": "the Linux suites run on GitHub Actions; its gather forwards"}]}
  }))' "$HEAD_A" "$ROOT" "$R41")"
  rm -rf "$W/tmp/carry-judge"; git -C "$W/co" worktree prune
  check "$(step3 synchronize BEFORE="$HEAD_A" LABELS_JSON='[{"name":"hold"},{"name":"ci-asked"}]' BODY_TEXT="$(printf "$PIN_B")" \
    STATUS_MAP="$CARRY_MAP" RUN_JSON='{"status":"in_progress","head_sha":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","path":".github/workflows/check-linux.yml","pull_requests":[{"number":7}]}')" \
    "0" "ci-ask-pin synchronize: held PR rebase/merge-main asked for B whose patch carries from live A waits on A"
  check "$(tr '\n' ' ' < "$W/ghout")" "waits=true " "…outputs waits=true so A's run keeps going and gather forwards its verdict"
  grep -q '"description":"run1waitsonrun41(aaaaaaaa):' "$W/calls"; check "$?" "0" "…posts pending waiting on run 41"
  # the same carrying push nobody asked for (the pin still names A): it still waits on A's run, as under S13
  rm -rf "$W/tmp/carry-judge"; git -C "$W/co" worktree prune
  check "$(step3 synchronize BEFORE="$HEAD_A" LABELS_JSON='[{"name":"hold"},{"name":"ci-asked"}]' BODY_TEXT="$(printf "$PIN_A")" \
    STATUS_MAP="$CARRY_MAP" RUN_JSON='{"status":"in_progress","head_sha":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","path":".github/workflows/check-linux.yml","pull_requests":[{"number":7}]}')" \
    "0" "ci-ask-pin synchronize: an unasked push (pin on A) whose patch carries from live A waits on A"
  check "$(tr '\n' ' ' < "$W/ghout")" "waits=true " "…outputs waits=true, no suites"
  grep -q '"description":"run1waitsonrun41(aaaaaaaa):' "$W/calls"; check "$?" "0" "…posts pending waiting on run 41"
  grep -q 'only a carry from' "$W/out"; check "$?" "0" "…saying the pinned skip only lets the carry act"
  # an unasked push whose patch does not carry: the pinned skip, no share, nothing posted
  rm -rf "$W/tmp/carry-judge"; git -C "$W/co" worktree prune
  check "$(step3 synchronize BEFORE="$HEAD_A" NO_CARRY=1 LABELS_JSON='[{"name":"hold"},{"name":"ci-asked"}]' BODY_TEXT="$(printf "$PIN_A")" \
    STATUS_MAP="$CARRY_MAP" RUN_JSON='{"status":"in_progress","head_sha":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","path":".github/workflows/check-linux.yml","pull_requests":[{"number":7}]}')" \
    "0" "ci-ask-pin synchronize: an unasked push (pin on A) that carries nothing skips"
  check "$(tr '\n' ' ' < "$W/ghout")" "waits=true " "…outputs waits=true (no suites, no supersede: A's run keeps going)"
  check "$(cat "$W/calls")" "" "…posts no status on B"
  grep -q "check-linux: skipped — held, ask is pinned to ${HEAD_A:0:12}, not ${HEAD_SHA:0:12}" "$W/out"; check "$?" "0" "…naming both heads"
  # `ci-asked` added is an ask whatever pin the body holds: a hand re-add after a hand removal left pin A runs B
  check "$(step3 labeled LABEL=ci-asked LABELS_JSON='[{"name":"hold"},{"name":"ci-asked"}]' BODY_TEXT="$(printf "$PIN_A")")" \
    "0" "ci-ask-pin labeled: ci-asked added with a stale pin on A runs B"
  check "$(tr '\n' ' ' < "$W/ghout")" 'road=actions ids=["helm"] ' "…starts B's suites"
  # …and a queued one for a head the branch moved past still steps aside
  check "$(step3 labeled LABEL=ci-asked SHA="$HEAD_A" LABELS_JSON='[{"name":"hold"},{"name":"ci-asked"}]' BODY_TEXT="$(printf "$PIN_B")")" \
    "0" "ci-ask-pin labeled: ci-asked added, queued for old head A, steps aside"
  check "$(tr '\n' ' ' < "$W/ghout")" "waits=true " "…outputs waits=true"
  grep -q 'its own run judges it' "$W/out"; check "$?" "0" "…for the branch's newer head"
  git -C "$W/co" update-ref refs/remotes/origin/main "$ASK_MAIN"
else
  echo "  skip the twin has no check-linux.yml"
fi

echo "check-linux.yml's gather: a cancelled run on a superseded head posts nothing (ci-linux-scope S9)"
# gather's own step under a stand-in curl, as the trigger's above. The cancelled road reads /pulls/$PR, which a private
# repo's token reads only with `pull-requests: read` on the job: runs 42953733460 and 42928423789 posted a red on a
# superseded head without it. Private file, so the twin says skip.
WF="$M/../../.github/workflows/check-linux.yml"
if [ -f "$WF" ]; then
  G="$T/cigather"; mkdir -p "$G/bin" "$G/tmp"
  cat > "$G/perms.py" <<'PY'
import sys, yaml
d = yaml.safe_load(open(sys.argv[1], encoding="utf-8"))
j = d["jobs"]
print("workflow", sorted((d.get("permissions") or {}).items()))
for n in ("trigger", "suite", "gather"):
    print(n, sorted((j[n].get("permissions") or {}).items()))
print("gather env", sorted(j["gather"]["steps"][0].get("env") or {}))
open(sys.argv[2], "w").write(j["gather"]["steps"][0]["run"])
PY
  python3 "$G/perms.py" "$WF" "$G/step.sh" > "$G/perms" 2>&1
  check "$(sed -n 1p "$G/perms")" "workflow [('contents', 'read'), ('statuses', 'write')]" "the workflow's own permissions: no pull-requests read there"
  check "$(sed -n 2p "$G/perms")" "trigger [('actions', 'read'), ('contents', 'read'), ('pull-requests', 'read'), ('statuses', 'write')]" "…the trigger reads pull requests and runs (the wait), keeps its status write"
  check "$(sed -n 3p "$G/perms")" "suite [('contents', 'read')]" "…the suite, where the PR's own code runs, reads contents only"
  check "$(sed -n 4p "$G/perms")" "gather [('actions', 'write'), ('contents', 'read'), ('pull-requests', 'read'), ('statuses', 'write')]" "…gather reads pull requests, keeps its status write, reruns a waiting head's own run"
  check "$(sed -n 5p "$G/perms")" "gather env ['COUNT', 'GH_TOKEN', 'PR', 'REPO', 'RESULT', 'ROUND', 'SHA', 'URL']" "…its step's env names what the step reads, the PR's number among them"
  bash -n "$G/step.sh"; check "$?" "0" "gather's step parses as bash"
  cat > "$G/bin/curl" <<'PY'
#!/usr/bin/env python3
import json, os, sys
a = sys.argv[1:]
url = next(x for x in a if x.startswith("https://"))
post = "-X" in a and a[a.index("-X") + 1] == "POST"
if post and url.endswith("/rerun"):
    open(os.environ["CURL_LOG"], "a").write("RERUN %s\n" % url)
    ans, code = "{}", os.environ.get("RERUN_CODE", "201")
elif post:
    body = "".join(sys.stdin.read().split())
    open(os.environ["CURL_LOG"], "a").write("%s %s\n" % (url, body))
    ans, code = "{}", os.environ.get("POST_CODE", "201")
elif "/actions/workflows/" in url or "/actions/runs/" in url:
    listing = "/actions/workflows/" in url
    run_id = url.rsplit("/", 1)[-1]
    open(os.environ["CURL_LOG"], "a").write(("RUNS %s\n" % " ".join(x for x in a if x.startswith("head_sha=")))
                                         if listing else "RUN %s\n" % run_id)
    seq = (os.environ.get("HEAD_RUNS") or '{"workflow_runs":[{"id":76,"run_number":3,"status":"completed"},{"id":77,"run_number":4,"status":"completed"}]}').split("|")
    k = os.environ["CURL_LOG"] + ".runs"
    n = int(open(k).read()) if os.path.exists(k) else 0
    open(k, "w").write(str(n + 1))
    ans, code = seq[min(n, len(seq) - 1)], "200"
    if not listing:
        try:
            runs = json.loads(ans)["workflow_runs"]
        except (ValueError, KeyError):
            pass   # return the refused or non-JSON response to the workflow unchanged
        else:
            row = next((r for r in runs if str(r["id"]) == run_id), None)
            detail = dict(head_sha="bbb2", event="pull_request", path=".github/workflows/check-linux.yml",
                          pull_requests=[dict(number=7)])
            detail.update(row or {})
            ans = json.dumps(detail) if row else '{}'
elif "/pulls/" in url:
    open(os.environ["CURL_LOG"], "a").write("GET %s\n" % url)
    pull = os.environ.get("PULL", "")
    if "," in pull:   # one head a read, in turn: the PR moving between gather's reads
        n = int(open(os.environ["CURL_LOG"] + ".n").read() or 0) if os.path.exists(os.environ["CURL_LOG"] + ".n") else 0
        open(os.environ["CURL_LOG"] + ".n", "w").write(str(n + 1))
        pull = pull.split(",")[min(n, pull.count(","))]
    if pull == "refused":
        ans = '{"message":"Resource not accessible by integration","status":"403"}'
    elif pull == "html":
        ans = "<html>unicorn</html>"
    else:
        ans = '{"number":7,"state":"%s","head":{"sha":"%s"}}' % (os.environ.get("PR_STATE", "open"), pull)
    code = "200"
elif "/status" in url:
    k = os.environ["CURL_LOG"] + ".status"
    n = int(open(k).read()) if os.path.exists(k) else 0
    open(k, "w").write(str(n + 1))
    targets = (os.environ.get("HEAD_TARGETS") or os.environ.get("HEAD_TARGET") or "").split("|")   # one a read, in turn
    target = targets[min(n, len(targets) - 1)]
    if n < int(os.environ.get("STATUS_BAD") or 0):   # the first reads answer a 502 page
        ans, code = "<html>502 Bad Gateway</html>", "502"
    elif target:
        description = os.environ.get("HEAD_DESCRIPTION", "run %s waits on run 9 (aaa1): same patch" % os.environ.get("HEAD_RUN_ID", "77"))
        ans, code = json.dumps(dict(statuses=[dict(context="ci/circleci: check-linux",
            state=os.environ.get("HEAD_STATE", "pending"), target_url=target, description=description)])), "200"
    else:
        ans, code = '{"statuses":[]}', "200"
else:
    ans, code = "{}", "404"
if "-o" in a:
    open(a[a.index("-o") + 1], "w").write(ans)
else:
    sys.stdout.write(ans)
if "-w" in a:
    sys.stdout.write(code)
PY
  chmod +x "$G/bin/curl"
  gather() { # gather <result> <PR head|refused|html|h1,h2…>: gather's step as GitHub runs it on head aaa1; prints its exit code
    : > "$G/calls"; rm -f "$G/calls.n" "$G/calls.runs" "$G/calls.status"
    (cd "$G" && env PATH="$G/bin:$PATH" CURL_LOG="$G/calls" RUNNER_TEMP="$G/tmp" GH_TOKEN=x REPO=acme/demo SHA=aaa1 \
      RESULT="$1" PULL="$2" URL=https://github.com/acme/demo/actions/runs/9 PR=7 GATHER_RETRY_S=0 \
      bash -e "$G/step.sh" > "$G/out" 2>&1); echo "$?"; }
  posted() { grep -o '"state":"[a-z]*","context":"ci/circleci:check-linux"' "$G/calls" | cut -d'"' -f4 | tr '\n' ' '; }
  check "$(gather cancelled bbb2)" "0" "cancelled, and the PR has moved on: the job passes"
  check "$(posted)" "" "…and posts no status: the newer head's run reports"
  check "$(grep -c '^GET https://api.github.com/repos/acme/demo/pulls/7$' "$G/calls")" "1" "…having read the PR's head"
  grep -q 'the PR is at bbb2 now: its own run judges it' "$G/out"; check "$?" "0" "…saying so"
  check "$(gather cancelled aaa1)" "0" "cancelled on the PR's live head: the job exits 0 once GitHub took the failure status"
  check "$(posted)" "failure " "…and posts check-linux failure, as before"
  grep -q '"description":"theLinuxsuiteswerecancelledortimedoutonGitHubActions"' "$G/calls"; check "$?" "0" "…saying cancelled or timed out"
  check "$(gather cancelled refused)" "0" "cancelled, the PR read refused (no pull-requests read): failure status posted, job exits 0"
  check "$(posted)" "failure " "…fail closed: check-linux failure, never a quiet step aside"
  grep -q "could not read PR 7's head" "$G/out"; check "$?" "0" "…naming the unread head"
  check "$(gather cancelled html)" "0" "cancelled, an answer that is no JSON: failure status posted, job exits 0"
  check "$(posted)" "failure " "…still posting failure, never a pending left for good"
  check "$(gather success bbb2)" "0" "every suite passed: green"
  check "$(posted)" "success " "…posted"
  check "$(grep -c '/pulls/' "$G/calls")" "1" "…then reading the PR's head once, for a head that waits on this run (landing-churn)"
  check "$(gather failure bbb2)" "0" "a suite failed: failure status posted, job exits 0"
  check "$(posted)" "failure " "…posted"
  check "$(POST_CODE=500 gather failure bbb2)" "1" "status POST refused: the job still fails"
  # ci-churn S1: a round's gather posts the round context alone (no rule requires it), never the required one.
  check "$(ROUND=true gather success aaa1)" "0" "a round: every reached suite passed"
  check "$(posted)" "" "…no check-linux status: a round green never lands a PR"
  grep -q 'statuses/aaa1 {"state":"success","context":"check-linux:round","description":"round:' "$G/calls"
  check "$?" "0" "…the round context, its description saying round"
  check "$(ROUND=true HEAD_TARGET=https://github.com/acme/demo/actions/runs/9 gather success bbb2)" "0" "a round, a newer head waiting on this run"
  check "$(grep -c 'statuses/bbb2' "$G/calls")" "0" "…forwards nothing: a round's verdict stays on its own head"
  # landing-churn: the forward. A PR head whose check-linux status names this run (the trigger's wait) gets this run's
  # verdict too, this run its target; a head that does not wait on it gets nothing.
  on() { grep -o "statuses/[a-z0-9]* {\"state\":\"[a-z]*\"" "$G/calls" | sed -E 's/statuses\/([a-z0-9]*) \{"state":"([a-z]*)"/\1:\2/' | tr '\n' ' '; }
  export HEAD_TARGET=https://github.com/acme/demo/actions/runs/9
  check "$(gather success bbb2)" "0" "the forward: every suite passed, the PR's head waits on this run"
  check "$(on)" "aaa1:success bbb2:success " "…green on this run's head, then on the head that waits"
  grep -q 'statuses/bbb2 {"state":"success","context":"ci/circleci:check-linux","description":"carriedfromaaa1:everyLinuxsuitepassedonGitHubActions","target_url":"https://github.com/acme/demo/actions/runs/9"}' "$G/calls"
  check "$?" "0" "…saying carried, this run its target (a later push carries from it, a rerun forwards again)"
  check "$(gather failure bbb2)" "0" "a suite failed, the head waits on this run"
  check "$(on)" "aaa1:failure " "…the red on this run's head only: it tested an older main, no verdict on the head that waits"
  check "$(grep '^RUN\|^RERUN' "$G/calls" | tr '\n' ' ')" "RUN 77 RERUN https://api.github.com/repos/acme/demo/actions/runs/77/rerun " \
    "…the exact trigger recorded in that head's pending status reruns its own share"
  check "$(gather cancelled bbb2)" "0" "cancelled (by hand, a timeout) while the head waits on this run"
  check "$(on)" "aaa1:failure " "…failure on this run's head, where a head that begins to wait reads it"
  grep -q 'RERUN .*runs/77/rerun' "$G/calls"; check "$?" "0" "…and the waiting head's own run reruns, never a pending left for good"
  check "$(HEAD_RUNS='{"workflow_runs":[]}' gather failure bbb2)" "0" "a red, the waiting head's own run not found"
  check "$(on)" "aaa1:failure bbb2:failure " "…the failure goes there, never a pending left for good"
  check "$(RERUN_CODE=403 gather failure bbb2)" "0" "a red, the rerun refused"
  check "$(on)" "aaa1:failure bbb2:failure " "…the failure goes there too"
  check "$(POST_CODE=500 gather success bbb2)" "1" "a status GitHub refuses: the job fails"
  grep -q 'statuses/bbb2 ' "$G/calls"; check "$?" "0" "…after trying the forward all the same (the waiting head is the live one)"
  ending='{"workflow_runs":[{"id":77,"run_number":4,"status":"in_progress"},{"id":78,"run_number":5,"status":"completed"}]}'
  ended='{"workflow_runs":[{"id":77,"run_number":4,"status":"completed"},{"id":78,"run_number":5,"status":"completed"}]}'
  check "$(HEAD_RUNS="$ending|$ended" gather failure bbb2)" "0" "a red, the waiting head's own run still ending (its trigger posted the wait seconds ago)"
  check "$(grep '^RERUN' "$G/calls")" "RERUN https://api.github.com/repos/acme/demo/actions/runs/77/rerun" "…waited for, then the recorded run reruns, ignoring newer completed run 78"
  check "$(on)" "aaa1:failure " "…and no red goes to the waiting head"
  check "$(HEAD_RUNS="$ending" gather failure bbb2)" "0" "a red, the waiting head's own run never ends within the tries"
  check "$(grep -c '^RUN ' "$G/calls") $(on)" "6 aaa1:failure bbb2:failure " "…six reads of the recorded run, then the failure goes there"
  with_skip='{"workflow_runs":[{"id":50,"run_number":4,"status":"completed","conclusion":"success"},{"id":51,"run_number":5,"status":"completed","conclusion":"skipped"}]}'
  check "$(HEAD_RUN_ID=50 HEAD_RUNS="$with_skip" gather failure bbb2)" "0" "a red, a skipped label-event run newer than the waiting head's own run (S13)"
  check "$(grep '^RERUN' "$G/calls") $(on)" "RERUN https://api.github.com/repos/acme/demo/actions/runs/50/rerun aaa1:failure " \
    "…the recorded run 50 reruns instead of skipped run 51"
  with_cancel='{"workflow_runs":[{"id":50,"run_number":4,"status":"completed","conclusion":"success"},{"id":51,"run_number":5,"status":"completed","conclusion":"cancelled"}]}'
  check "$(HEAD_RUN_ID=50 HEAD_RUNS="$with_cancel" gather failure bbb2)" "0" "a red, a cancelled label-only run newer than the waiting trigger (S13 review)"
  check "$(grep '^RERUN' "$G/calls") $(on)" "RERUN https://api.github.com/repos/acme/demo/actions/runs/50/rerun aaa1:failure " \
    "…recovers exact run 50, never cancelled label-only run 51, without posting an unearned red"
  check "$(grep -c '^RUNS' "$G/calls")" "0" "…no listing from which a newer event could be selected"
  cancelled_own='{"workflow_runs":[{"id":50,"run_number":4,"status":"completed","conclusion":"cancelled"},{"id":51,"run_number":5,"status":"completed","conclusion":"cancelled"}]}'
  check "$(HEAD_RUN_ID=50 HEAD_RUNS="$cancelled_own" gather cancelled bbb2)" "0" "a genuinely cancelled waiting trigger remains recoverable"
  check "$(grep '^RERUN' "$G/calls") $(on)" "RERUN https://api.github.com/repos/acme/demo/actions/runs/50/rerun aaa1:failure " \
    "…cancelled is accepted for recorded run 50, while unrelated cancelled run 51 stays untouched"
  check "$(HEAD_DESCRIPTION='waits on run 9 (aaa1): same patch' gather failure bbb2)" "0" "a legacy wait without its own trigger id takes the failure fallback"
  check "$(grep -c '^RUN\|^RERUN' "$G/calls") $(on)" "0 aaa1:failure bbb2:failure " "…no guessed run, and the waiting head is never left pending indefinitely"
  for bad_run in \
    '{"workflow_runs":[{"id":77,"status":"completed","head_sha":"ccc3"}]}' \
    '{"workflow_runs":[{"id":77,"status":"completed","path":".github/workflows/other.yml"}]}' \
    '{"workflow_runs":[{"id":77,"status":"completed","pull_requests":[{"number":99}]}]}'; do
    check "$(HEAD_RUNS="$bad_run" gather failure bbb2)" "0" "a recorded id whose head, workflow or PR does not match takes the failure fallback"
    check "$(grep -c '^RERUN' "$G/calls") $(on)" "0 aaa1:failure bbb2:failure " "…no unrelated run is rerun, and no pending is left behind"
  done
  check "$(STATUS_BAD=1 gather success bbb2)" "0" "a green, the waiting head's status read failing once (round 3 of the build review)"
  check "$(on)" "aaa1:success bbb2:success " "…read again, and the green forwarded"
  check "$(STATUS_BAD=9 gather success bbb2)" "1" "a green, the waiting head's status never reading"
  check "$(on)" "aaa1:success " "…the green on this run's head alone"
  grep -q "status did not read in three tries: a head that waits on this run is not told; rerun this job" "$G/out"
  check "$?" "0" "…and the job fails saying so, never a quiet exit that leaves the head pending for good"
  check "$(STATUS_BAD=9 gather cancelled bbb2)" "1" "cancelled, the PR's head status never reading"
  check "$(on)" "aaa1:failure " "…judged as a head that may wait: the failure on this run's head, never the moved-on exit"
  grep -q 'its own run judges it' "$G/out"; check "$?" "1" "…which would have posted nothing"
  check "$(HEAD_RUNS="<html>502</html>|$ended" gather failure bbb2)" "0" "a red, the recorded waiting run's read failing once"
  check "$(grep '^RERUN' "$G/calls") $(on)" "RERUN https://api.github.com/repos/acme/demo/actions/runs/77/rerun aaa1:failure " \
    "…read again and rerun, never an unearned red (round 3 of the build review)"
  check "$(HEAD_TARGETS="https://github.com/acme/demo/actions/runs/9|https://github.com/acme/demo/actions/runs/12" HEAD_RUNS="$ending" gather failure bbb2)" "0" \
    "a red, the waiting head's own share started meanwhile (its run still going)"
  check "$(on)" "aaa1:failure " "…no red over that share's pending (round 3 of the build review)"
  grep -q 'no longer waits on this run' "$G/out"; check "$?" "0" "…saying so"
  check "$(gather failure bbb2,ccc3)" "0" "a red, the PR moving on while the waiting head's run is listed"
  check "$(grep -c '^RERUN' "$G/calls") $(on)" "0 aaa1:failure " "…nothing rerun on the head pushed over, nothing posted there (round 3 of the build review)"
  check "$(PR_STATE=closed gather failure bbb2)" "0" "a red, the PR closed while its head waited"
  check "$(on)$(grep -c '^RUN\|^RERUN' "$G/calls")" "aaa1:failure 0" "…nothing rerun on a closed PR, nothing posted there (round 2 of the build review)"
  check "$(PR_STATE=closed gather success bbb2)" "0" "a green, the PR closed"
  check "$(on)" "aaa1:success " "…posted on this run's head alone"
  check "$(HEAD_STATE=success gather failure bbb2)" "0" "a red on a rerun of a run whose green the head already took"
  check "$(on)$(grep -c '^RUN\|^RERUN' "$G/calls")" "aaa1:failure 0" "…the head's green stands: no rerun, no failure there (round 2 of the build review)"
  check "$(gather cancelled aaa1,bbb2)" "0" "cancelled, the PR moving to a waiting head between gather's reads"
  check "$(on)" "aaa1:failure " "…the failure on this run's head first"
  grep -q 'RERUN .*runs/77/rerun' "$G/calls"; check "$?" "0" "…then the head read again: the one that began to wait has its own run rerun"
  check "$(gather success aaa1)" "0" "the PR's head is this run's own"
  check "$(on)" "aaa1:success " "…posted once"
  export HEAD_TARGET=https://github.com/acme/demo/actions/runs/12
  check "$(gather success bbb2)" "0" "the head runs its own share (another run named)"
  check "$(on)" "aaa1:success " "…nothing forwarded"
  check "$(gather cancelled bbb2)" "0" "cancelled, superseded by a head that runs its own share"
  check "$(on)" "" "…posts nothing, as before"
  unset HEAD_TARGET
  # ci-ask-pin: unasked checkpoint head B has no check-linux status; A's uncancelled run still posts A's verdict on A alone
  HEAD_TARGET="" check "$(HEAD_STATE="" HEAD_TARGET="" gather success bbb2)" "0" "ci-ask-pin gather: green on A after unasked checkpoint push B (no status on B)"
  check "$(on)" "aaa1:success " "…posts A's green on A and nothing on unasked B"
  check "$(HEAD_STATE="" HEAD_TARGET="" gather failure bbb2)" "0" "ci-ask-pin gather: red on A after unasked checkpoint push B (no status on B)"
  check "$(on)" "aaa1:failure " "…posts A's red on A and nothing on unasked B"
  check "$(gather success refused)" "0" "the PR will not read after a green"
  check "$(on)" "aaa1:success " "…the green stands on this run's head"
  grep -q "no head that waits on this run is told" "$G/out"; check "$?" "0" "…saying no waiting head was told"
  check "$(grep -c '^GET https://api.github.com/repos/acme/demo/pulls/7$' "$G/calls")" "3" "…after three tries"
else
  echo "  skip the twin has no check-linux.yml"
fi

echo "check-linux.yml's supersede: a head that runs on its own stops the older heads' runs (landing-churn)"
WF="$M/../../.github/workflows/check-linux.yml"
if [ -f "$WF" ]; then
  P="$T/cisup"; mkdir -p "$P/bin"
  cat > "$P/shape.py" <<'PY'
import sys, yaml
d = yaml.safe_load(open(sys.argv[1], encoding="utf-8"))
c, j = d["concurrency"], d["jobs"]["supersede"]
print("group", "pull_request.head.sha" in c["group"], "draft" in c["group"])
print("cancel", c["cancel-in-progress"])
print("perms", sorted((j.get("permissions") or {}).items()))
print("needs", j.get("needs"), "waits" in j["if"], "closed" in j["if"], "head.repo.full_name" in j["if"],
      j["if"].lstrip().startswith("!cancelled()"), "always()" in j["if"])
print("steps", [s.get("uses", "run") for s in j["steps"]])
print("trigger outputs", sorted(d["jobs"]["trigger"]["outputs"]))
open(sys.argv[2], "w").write(j["steps"][0]["run"])
PY
  python3 "$P/shape.py" "$WF" "$P/step.sh" > "$P/shape" 2>&1
  check "$(sed -n 1p "$P/shape")" "group True True" "the concurrency group is per head (and per draft): a push no longer cancels an older head's run"
  check "$(sed -n 2p "$P/shape")" "cancel \${{ github.event.action == 'closed' }}" "…closed still cancels; a second event for one head queues behind its run"
  check "$(sed -n 3p "$P/shape")" "perms [('actions', 'write')]" "supersede holds actions: write alone"
  check "$(sed -n 4p "$P/shape")" "needs trigger True True True True False" "…after the trigger, skipped when it waits, on closed too, never for a fork, never in a cancelled run"
  check "$(sed -n 5p "$P/shape")" "steps ['run']" "…one step, no checkout: no PR code beside that token"
  check "$(sed -n 6p "$P/shape")" "trigger outputs ['count', 'ids', 'left', 'road', 'round', 'routing', 'waits']" "the trigger says whether it waits"
  bash -n "$P/step.sh"; check "$?" "0" "supersede's step parses as bash"
  cat > "$P/bin/curl" <<'PY'
#!/usr/bin/env python3
import os, sys
a = sys.argv[1:]
url = next(x for x in a if x.startswith("https://"))
if "-X" in a and a[a.index("-X") + 1] == "POST":
    open(os.environ["CURL_LOG"], "a").write("POST %s\n" % url)
    sys.stdout.write("202")
    sys.exit(0)
listing = os.environ.get("LISTING", "")
if listing == "refused":
    sys.stdout.write('{"message":"Not Found"}')
elif "status=in_progress" in a:
    sys.stdout.write(listing)
else:
    sys.stdout.write('{"workflow_runs":[]}')
PY
  chmod +x "$P/bin/curl"
  sup() { # sup <closed true|false> <listing>: the step on head ccc3, this run 9 (run number 20) of PR 7; prints its exit code
    : > "$P/calls"
    (cd "$P" && env PATH="$P/bin:$PATH" CURL_LOG="$P/calls" GH_TOKEN=x REPO=acme/demo SHA=ccc3 BRANCH=claude/t/b RUN_ID=9 \
      RUN_NUMBER=20 PR=7 CLOSED="$1" LISTING="$2" bash -e "$P/step.sh" > "$P/out" 2>&1); echo "$?"; }
  stopped() { sed -E 's/.*runs\/([0-9]+)\/cancel/\1/' "$P/calls" | tr '\n' ' '; }
  pr7='"pull_requests":[{"number":7}],"head_repository":{"full_name":"acme/demo"}'
  RUNS='{"workflow_runs":[{"id":5,"run_number":10,"head_sha":"aaa1",'"$pr7"'},{"id":9,"run_number":20,"head_sha":"ccc3",'"$pr7"'},
    {"id":6,"run_number":15,"head_sha":"ccc3",'"$pr7"'},{"id":7,"run_number":30,"head_sha":"bbb2",'"$pr7"'},
    {"id":8,"run_number":12,"head_sha":"ddd4","pull_requests":[{"number":99}],"head_repository":{"full_name":"acme/demo"}},
    {"id":4,"run_number":11,"head_sha":"fff6","pull_requests":[{"number":7}],"head_repository":{"full_name":"fork/demo"}},
    {"id":10,"run_number":13,"head_sha":"eee5","pull_requests":[]}]}'
  check "$(sup false "$RUNS")" "0" "a new head that runs its own share"
  check "$(stopped)" "10 5 " "…stops the older heads' runs of this PR (a run GitHub lists with no PR included), never its own head's or this run"
  check "$(sup true "$RUNS")" "0" "closed"
  check "$(stopped)" "10 5 6 " "…stops this PR's other older runs"
  check "$(grep -c 'runs/7/cancel' "$P/calls")" "0" "a newer head's run is never stopped, by a late supersede or on closed (round 1 of the build review)"
  check "$(grep -c 'runs/8/cancel\|runs/4/cancel' "$P/calls")" "0" "…nor another PR's run from the same branch, nor a fork's"
  check "$(sup false refused)" "0" "the runs will not read: the job still passes (a run left going costs time, no verdict)"
  check "$(stopped)" "" "…stopping nothing"
  grep -q 'the in_progress runs of claude/t/b did not read: left going' "$P/out"; check "$?" "0" "…saying so"
else
  echo "  skip the twin has no check-linux.yml"
fi

if [ "${1:-}" = --check-linux ]; then
  if [ "$fails" = 0 ]; then echo "check-linux: all ok"; exit 0; fi
  echo "check-linux: $fails FAILED"; exit 1
fi

echo "the pick's trust refusals: every flip to a self-hosted lane"
R="$T/pk3"; pickrepo "$R"; usage ok 100
echo true > "$T/gh/forkpr"; "$CP" "$R" --pick --apply > "$T/out" 2>&1
grep -q 'lane mac: refused, acme/demo runs fork pull requests' "$T/out"; check "$?" "0" "a private repo running fork PRs' workflows: the Mac lane refused"
check "$(varval)" "unset" "…a macOS repo then has no lane, and nothing is written"
echo fail > "$T/gh/forkpr"; "$CP" "$R" --pick > "$T/out" 2>&1
grep -q 'lane mac: refused, could not read whether acme/demo runs fork' "$T/out"; check "$?" "0" "fork PRs' setting unread: refused"
echo adm1n > "$T/gh/forkpr.admin"; rm -f "$T/gh/tokcalls"
WHARF_READ_TOKEN=wrong "$CP" "$R" --pick > "$T/out" 2>&1
grep -q "lane mac: refused, could not read whether acme/demo runs fork pull requests' workflows (HTTP 404; WHARF_READ_TOKEN: HTTP 404)" "$T/out"; check "$?" "0" "…a read token that cannot read it either: still refused, both answers said"
WHARF_READ_TOKEN=adm1n "$CP" "$R" --pick > "$T/out" 2>&1
grep -q 'lane mac: eligible' "$T/out"; check "$?" "0" "the login cannot read it, the desk's read token can (the 404 on every pass, 2026-11-02): the Mac lane eligible"
check "$(sort -u "$T/gh/tokcalls")" "api repos/acme/demo/actions/permissions/fork-pr-workflows-private-repos
api repos/acme/demo/actions/runners?per_page=100&page=1" "…the token used for the two admin reads (the setting, the runner list), never for another call"
check "$([ -e "$T/gh/leak" ] && echo leaked || echo none)" "none" "…and WHARF_READ_TOKEN reaches no child: ci-provider pops it at its start"
echo false > "$T/gh/forkpr"; rm -f "$T/gh/tokcalls"
WHARF_READ_TOKEN=adm1n "$CP" "$R" --pick > "$T/out" 2>&1
check "$(cat "$T/gh/tokcalls" 2>/dev/null)" "api repos/acme/demo/actions/runners?per_page=100&page=1" "…a login that reads the setting itself: the token only where the login could not"
rm -f "$T/gh/forkpr.admin" "$T/gh/tokcalls" "$T/gh/leak"
echo false > "$T/gh/forkpr"; echo fail > "$T/gh/private"; "$CP" "$R" --pick > "$T/out" 2>&1; check "$?" "2" "privacy unread: the whole pick refused"
grep -q 'could not read whether acme/demo is private' "$T/out"; check "$?" "0" "…saying so"
echo false > "$T/gh/private"; printf '{"provider": "self-hosted", "check": "sh check.sh", "needs": []}\n' > "$R/.github/ci.json"
rm -f "$USAGE"; "$CP" "$R" --pick > "$T/out" 2>&1
grep -q 'lane mac: not eligible, the repo needs public' "$T/out"; check "$?" "0" "a public repo: no self-hosted lane is eligible"
grep -q 'lane hosted: eligible, a public repo.s hosted minutes are free' "$T/out"; check "$?" "0" "…the hosted lane is, free, with no usage at all"
echo true > "$T/gh/private"; touch "$T/gh/runners.fail"; "$CP" "$R" --pick > "$T/out" 2>&1
grep -q "lane mac: refused, the repo's runners are unread" "$T/out"; check "$?" "0" "runners unread: refused"
rm -f "$T/gh/runners.fail"; echo '{"total_count":1,"runners":[{"id":7,"name":"laptop","status":"offline","labels":[{"name":"self-hosted"},{"name":"macOS"},{"name":"laptop"}]}]}' > "$T/gh/runners.json"
"$CP" "$R" --pick > "$T/out" 2>&1
grep -q 'lane mac: refused, no online runner labelled' "$T/out"; check "$?" "0" "the runner offline: refused"
cp "$LANES" "$T/lanes.keep"
sed 's/"runs": \["macos"\]}/"runs": ["macos", "public"]}/' "$T/lanes.keep" > "$LANES"
"$CP" "$R" --pick > "$T/out" 2>&1; check "$?" "2" "a self-hosted lane listing public: the lanes file refused"
grep -q 'lane mac is self-hosted and lists `public`' "$T/out"; check "$?" "0" "…saying why"
cp "$T/lanes.keep" "$LANES"

echo "the pick: queue, staleness, the ops host, a repo not migrated"
R="$T/pk4"; pickrepo "$R" '[]'; usage ok 100
python3 -c 'import json,sys,time; print(json.dumps({"as_of":int(time.time()),"ci":{"lanes":{"mac":{"queued_s_p50":900}}}}))' > "$T/logs/ops.jsonl"
"$CP" "$R" --pick > "$T/out" 2>&1
grep -q 'lane mac: eligible, queue 900s' "$T/out" && grep -q '  pick: hosted' "$T/out"; check "$?" "0" "the Mac's queue over the max: the hosted lane, under budget"
rm -f "$USAGE"; "$CP" "$R" --pick > "$T/out" 2>&1
grep -q '  pick: mac' "$T/out"; check "$?" "0" "…over budget: back to the shortest self-hosted queue"
rm -f "$T/logs/ops.jsonl"; usage ok 100
mkdir -p "$T/gh/vars"; echo '{"name":"CI_RUNS_ON","value":"[\"self-hosted\",\"macOS\",\"laptop\"]"}' > "$T/gh/vars/CI_RUNS_ON.json"
python3 -c 'import json,time; print(json.dumps({"workflow_runs":[{"id":1,"created_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime(time.time()-2400))}]}))' > "$T/gh/queued.json"
"$CP" "$R" --pick > "$T/out" 2>&1
grep -q 'lane mac: skipped, a check sat queued 40 min on it' "$T/out" && grep -q '  pick: hosted' "$T/out"; check "$?" "0" "a check queued 40 min on its lane: that lane skipped (D2-A)"
cp "$T/gh/queued.json" "$T/queued.40"
python3 -c 'import json,sys,time; p=sys.argv[1]; d=json.load(open(p)); d["workflow_runs"][0].update(run_attempt=2,run_started_at=time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())); json.dump(d,open(p,"w"))' "$T/gh/queued.json"
"$CP" "$R" --pick > "$T/out" 2>&1
grep -q '  pick: mac, unchanged' "$T/out"; check "$?" "0" "…a rerun is aged from its own start, not its first attempt's"
mv "$T/queued.40" "$T/gh/queued.json"
printf '{"at":%d,"repo":"acme/demo"}\n' "$(($(date +%s) - 1200))" > "$PLOG"
"$CP" "$R" --pick > "$T/out" 2>&1
grep -q '  pick: mac, unchanged' "$T/out"; check "$?" "0" "…but a run queued before the pick's last flip never makes the new lane stale (landing review)"
rm -f "$PLOG"
CLAUDE_CODE_SESSION_ID=s-1 "$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "2" "--apply inside a Claude Code session: refused, the desk's job applies"
echo other-host > "$(cfg_own lighthouse/ops-host)"
"$CP" "$R" --pick --apply --dry-run > "$T/out" 2>&1; check "$?" "0" "--apply --dry-run off the ops host: runs, writes nothing"
grep -q 'would update variable CI_RUNS_ON' "$T/out"; check "$?" "0" "…saying what it would write"
"$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "2" "--apply off the ops host: refused"
grep -q "not lighthouse/ops-host's other-host" "$T/out"; check "$?" "0" "…naming the host it writes on"
HERE_="$(python3 -c "import sys; sys.path.insert(0, sys.argv[1]); import common; print(common.host_name())" "$M/../regatta/hooks")"
echo "$HERE_" > "$(cfg_own lighthouse/ops-host)"; printf '{"repos": {}, "roles": {"desk": ["other-host", "%s"]}}\n' "$HERE_" > "$T/roles.json"
CLAUDE_REPOS_JSON="$T/roles.json" "$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "2" "--apply where lighthouse/ops-host names this host and the registry's role desk another: refused"
grep -q "not roles.desk's other-host" "$T/out"; check "$?" "0" "…naming the line"
rm -f "$(cfg_own lighthouse/ops-host)"; "$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "2" "…no ops host at all: refused, the desk is off"
check "$(varval)" '["self-hosted","macOS","laptop"]' "…and the variable untouched"
python3 -c "import sys; sys.path.insert(0, sys.argv[1]); import common; print(common.host_name())" "$M/../regatta/hooks" \
  > "$(cfg_own lighthouse/ops-host)"
R="$T/pk5"; newrepo "$R"; "$CP" "$R" --to self-hosted > /dev/null 2>&1; usage ok 100
printf '{"provider": "self-hosted", "check": "sh check.sh", "needs": []}\n' > "$R/.github/ci.json"
python3 -c 'import json,sys,time; print(json.dumps({"as_of":int(time.time()),"ci":{"lanes":{"mac":{"queued_s_p50":900}}}}))' > "$T/logs/ops.jsonl"
rm -f "$T/gh/queued.json"; "$CP" "$R" --pick > "$T/out" 2>&1; check "$?" "0" "a literal runs-on: the pick reports"
grep -q 'check.yml reads no runs-on variable' "$T/out"; check "$?" "0" "…says it is not migrated"
"$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "2" "…and --apply is refused: never written"
rm -f "$T/logs/ops.jsonl"
echo "the pick: the landing review's cases"
R="$T/pk7"; pickrepo "$R"; usage ok 100; echo true > "$T/gh/forkpr"
mkdir -p "$T/gh/vars"; echo '{"name":"CI_RUNS_ON","value":"[\"self-hosted\",\"macOS\",\"laptop\"]"}' > "$T/gh/vars/CI_RUNS_ON.json"
"$CP" "$R" --pick > "$T/out" 2>&1; check "$?" "3" "the repo's current lane refused (fork PRs on) and no other: exit 3, for the desk to card"
grep -q '⚠ current lane mac fails: acme/demo runs fork pull requests' "$T/out"; check "$?" "0" "…naming why"
echo false > "$T/gh/forkpr"; grep -v 'GIT_CONFIG_GLOBAL=' "$R/.github/workflows/check.yml" > "$T/wf" && cp "$T/wf" "$R/.github/workflows/check.yml"
"$CP" "$R" --pick > "$T/out" 2>&1
grep -q 'lane mac: refused, check.yml lacks the GIT_CONFIG_GLOBAL step' "$T/out"; check "$?" "0" "a check.yml without the guard step: the self-hosted lane refused, as --to self-hosted would"
sed 's/"runs_on": \["self-hosted", "macOS", "laptop"\]/"runs_on": ["macOS", "laptop"]/' "$T/lanes.keep" > "$LANES"
R="$T/pk8"; pickrepo "$R"; usage ok 100; echo true > "$T/gh/forkpr"
"$CP" "$R" --pick > "$T/out" 2>&1
grep -q 'lane mac: refused, acme/demo runs fork pull requests' "$T/out"; check "$?" "0" "a label list without self-hosted is a runner's lane: the trust refusals run (landing review)"
sed 's/"runs_on": \["self-hosted", "macOS", "laptop"\]/"runs_on": "self-hosted"/' "$T/lanes.keep" > "$LANES"
"$CP" "$R" --pick > "$T/out" 2>&1; check "$?" "2" "a string runs_on naming a self-hosted runner: the lanes file refused"
sed 's/"runs_on": \["self-hosted", "macOS", "laptop"\]/"runs_on": "macOS"/' "$T/lanes.keep" > "$LANES"
"$CP" "$R" --pick > "$T/out" 2>&1; check "$?" "2" "a string runs_on that is an automatic label (macOS): refused, no hosted image's name (the second landing review)"
cp "$T/lanes.keep" "$LANES"
echo "the pick: the second landing review's cases"
setmac() { mkdir -p "$T/gh/vars"; echo '{"name":"CI_RUNS_ON","value":"[\"self-hosted\",\"macOS\",\"laptop\"]"}' > "$T/gh/vars/CI_RUNS_ON.json"; }
echo false > "$T/gh/forkpr"   # pickrepo's --to reads the last case's fork PRs
R="$T/pk9"; pickrepo "$R"; usage ok 100; setmac; echo false > "$T/gh/private"
"$CP" "$R" --pick > "$T/out" 2>&1; check "$?" "3" "a public repo still on the runner Mac, no lane takes it: exit 3, not 0"
grep -q '⚠ current lane mac fails: the repo needs public' "$T/out"; check "$?" "0" "…naming why"
R="$T/pk10"; pickrepo "$R"; usage ok 100; setmac; touch "$T/gh/runners.fail"
"$CP" "$R" --pick > "$T/out" 2>&1; check "$?" "3" "the current lane's runners unread and no other lane: exit 3"
R="$T/pk11"; pickrepo "$R"; usage ok 100; printf '{"at": 1, "repo": "acme/de\n' > "$PLOG"; echo '{"at": 5, "repo": "acme/demo"}' >> "$PLOG"
check "$(python3 -c 'import importlib.machinery as m, importlib.util as u, sys; l=m.SourceFileLoader("cp", sys.argv[1]); o=u.module_from_spec(u.spec_from_loader("cp", l)); l.exec_module(o); print(o.last_flip("acme/demo"))' "$CP")" "5" "a torn line in ci-pick.jsonl costs that line only"
cp "$T/lanes.keep" "$LANES"
R="$T/pk20"; pickrepo "$R" '["macos", "browser"]'; usage ok 100
"$CP" "$R" --pick > "$T/out" 2>&1; check "$?" "3" "a capability no lane names: no lane takes the repo"
grep -q 'lane mac: not eligible, the repo needs browser, the lane runs macos' "$T/out"; check "$?" "0" "…the Mac lane lacks it"
grep -q 'lane hosted: not eligible, the repo needs browser, macos' "$T/out"; check "$?" "0" "…a hosted image carries no capability"
sed 's/"macOS", "laptop"/"macOS", "browser"/' "$T/lanes.keep" > "$LANES"
echo '{"total_count":1,"runners":[{"id":7,"name":"laptop","status":"online","labels":[{"name":"self-hosted"},{"name":"macOS"},{"name":"browser"}]}]}' > "$T/gh/runners.json"
"$CP" "$R" --pick > "$T/out" 2>&1; check "$?" "0" "a lane whose label list names the capability"
grep -q '  pick: mac (\["self-hosted","macOS","browser"\])' "$T/out"; check "$?" "0" "…takes the repo"
R="$T/pk21"; pickrepo "$R" '["macos", "BROWSER"]'; usage ok 100
echo '{"total_count":1,"runners":[{"id":7,"name":"laptop","status":"online","labels":[{"name":"self-hosted"},{"name":"macOS"},{"name":"browser"}]}]}' > "$T/gh/runners.json"
"$CP" "$R" --pick > "$T/out" 2>&1; check "$?" "0" "…in any case, as GitHub compares labels"
R="$T/pk22"; pickrepo "$R" '["linux", "macOS"]'; usage ok 100
sed 's/"runs": \["macos"\]/"runs": ["macos", "linux"]/' "$T/lanes.keep" > "$LANES"
"$CP" "$R" --pick > "$T/out" 2>&1
grep -q 'lane mac: eligible' "$T/out"; check "$?" "0" "a lane word in a capital reads as the lane word, never a capability"
R="$T/pk23"; pickrepo "$R" '["macos", "guest"]'; usage ok 100; cp "$T/lanes.keep" "$LANES"
"$CP" "$R" --pick > "$T/out" 2>&1
grep -q 'lane mac: not eligible, the repo needs guest' "$T/out"; check "$?" "0" "a label of another lane's list is no capability of this one"
cp "$T/lanes.keep" "$LANES"
R="$T/pk25"; pickrepo "$R" '["linux"]'; usage ok 100
"$CP" "$R" --pick > "$T/out" 2>&1
grep -q 'lane mac: not eligible, the repo needs linux' "$T/out"; check "$?" "0" "an OS the lane's list names and its runs does not: not met by the list"
R="$T/pk24"; newrepo "$R"; "$CP" "$R" --to self-hosted > /dev/null 2>&1; usage ok 100
rm -rf "$T/gh/vars" "$T/gh/queued.json" "$PLOG" "$T/logs/ops.jsonl"; echo true > "$T/gh/private"; echo true > "$T/gh/forkpr"; echo "$MACRUN" > "$T/gh/runners.json"
"$CP" "$R" --pick > "$T/out" 2>&1; check "$?" "3" "the literal form, [self-hosted, macOS], fork PRs on: exit 3"
grep -q '⚠ current lane mac fails' "$T/out"; check "$?" "0" "…its lane is the one whose list holds it, so the desk still cards it"
sed 's/"macOS", "laptop"/"macOS", "browser"/' "$T/lanes.keep" > "$LANES"
sed 's/runs-on: .*/runs-on: [self-hosted, macOS, browser]/' "$R/.github/workflows/check.yml" > "$T/pk.yml"; cp "$T/pk.yml" "$R/.github/workflows/check.yml"
printf '{"provider": "self-hosted", "check": "sh check.sh", "needs": ["macos", "browser"]}\n' > "$R/.github/ci.json"
"$CP" "$R" --pick > "$T/out" 2>&1; check "$?" "3" "a literal of capabilities: exit 3 too"
echo false > "$T/gh/forkpr"; cp "$T/lanes.keep" "$LANES"
R="$T/pk26"; newrepo "$R"; "$CP" "$R" --to self-hosted > /dev/null 2>&1; usage ok 100
sed 's/"macOS", "laptop"/"macOS", "browser"/' "$T/lanes.keep" > "$LANES"; echo "$MACRUN" > "$T/gh/runners.json"
"$CP" "$R" --pick > "$T/out" 2>&1; check "$?" "0" "a literal served by a runner the lane's list asks more of: no card"
grep -q 'current lane' "$T/out"; check "$?" "1" "…the lane not called failing"
cp "$T/lanes.keep" "$LANES"
echo '{"total_count":1,"runners":[{"id":7,"name":"laptop","status":"offline","labels":[{"name":"self-hosted"},{"name":"macOS"}]}]}' > "$T/gh/runners.json"
"$CP" "$R" --pick > "$T/out" 2>&1; check "$?" "3" "…and with no runner serving the literal, the card stands"
sed 's/"self-hosted", "linux", "guest"/"self-hosted", "browser", "guest"/' "$T/lanes.keep" > "$LANES"
python3 - "$LANES" <<'PY'
import json, sys
d = json.load(open(sys.argv[1])); d["lanes"][0], d["lanes"][1] = d["lanes"][1], d["lanes"][0]
d["lanes"][1]["runs_on"] = ["self-hosted", "macOS", "browser"]
json.dump(d, open(sys.argv[1], "w"))
PY
R="$T/pk27"; newrepo "$R"; printf '{"provider": "actions", "check": "sh check.sh", "needs": ["macos", "browser"]}\n' > "$R/.github/ci.json"
"$CP" "$R" --to self-hosted > /dev/null 2>&1; usage ok 100
sed 's/runs-on: .*/runs-on: [self-hosted, browser]/' "$R/.github/workflows/check.yml" > "$T/pk.yml"; cp "$T/pk.yml" "$R/.github/workflows/check.yml"
echo '{"total_count":1,"runners":[{"id":7,"name":"laptop","status":"online","labels":[{"name":"self-hosted"},{"name":"macOS"},{"name":"browser"}]}]}' > "$T/gh/runners.json"
"$CP" "$R" --pick > "$T/out" 2>&1; check "$?" "0" "a literal two lanes hold, a Linux one first: no false card"
grep -q 'lane mac$\|: lane mac' "$T/out"; check "$?" "0" "…it sits on the lane the repo fits"
cp "$T/lanes.keep" "$LANES"
R="$T/pk6"; newrepo "$R"; "$CP" "$R" --to circleci > /dev/null 2>&1
"$CP" "$R" --pick > "$T/out" 2>&1; check "$?" "2" "a repo on circleci: refused, the pick moves an Actions check only"
"$CP" "$R" --apply > /dev/null 2>&1; check "$?" "2" "--apply without --pick: a usage error"

echo "capabilities: a runner's custom labels from wharf/ci-runner-caps.json (2026-10-31)"
CAPS="$(cfg_own wharf/ci-runner-caps.json)"
R="$T/cap1"; newrepo "$R"; mkdir -p "$R/.helloworld"; "$CP" "$R" --to self-hosted > /dev/null 2>&1
printf 'jobs:\n  merge:\n    runs-on: ${{ fromJSON(vars.CI_RUNS_ON_AUTOMERGE || vars.CI_RUNS_ON) }}\n' > "$R/.github/workflows/automerge.yml"
rm -rf "$T/gh/runners.fail" "$T/gh/vars"; mkdir -p "$T/gh/vars"
RO='{"name":"self-hosted","type":"read-only"},{"name":"macOS","type":"read-only"}'
cat > "$T/gh/runners.json" <<EOF
{"total_count":3,"runners":[{"id":21,"name":"fast","status":"online","labels":[$RO,{"name":"box1","type":"custom"}]},{"id":22,"name":"slow","status":"offline","labels":[$RO,{"name":"old-check","type":"custom"}]},{"id":23,"name":"spare","status":"online","labels":[$RO,{"name":"keep-me","type":"custom"}]}]}
EOF
echo '{"name":"CI_RUNS_ON","value":"[\"self-hosted\",\"macOS\",\"box1\"]"}' > "$T/gh/vars/CI_RUNS_ON.json"
cat > "$T/customs.py" <<'EOF'
import json, sys
d = json.load(open(sys.argv[1]))
print(" ".join("%s=%s" % (r["name"], ",".join(l["name"] for l in r["labels"] if l.get("type") == "custom")) for r in d["runners"]))
EOF
customs() { python3 "$T/customs.py" "$T/gh/runners.json"; }
rm -f "$CAPS"
"$CP" "$R" --runner caps > "$T/out" 2>&1; check "$?" "2" "no ci-runner-caps.json: refused"
grep -q 'no capabilities: write .*ci-runner-caps.json' "$T/out"; check "$?" "0" "…naming the file"
echo '{"fast": ["macOS"]}' > "$CAPS"
"$CP" "$R" --runner caps > /dev/null 2>&1; check "$?" "2" "an automatic label in the table: refused"
echo '{"fast": ["bad label"]}' > "$CAPS"
"$CP" "$R" --runner caps > /dev/null 2>&1; check "$?" "2" "a capability that is no label: refused"
echo '{"fast": "browser"}' > "$CAPS"
"$CP" "$R" --runner caps > /dev/null 2>&1; check "$?" "2" "a runner's capabilities not a list: refused"
echo '{"fast": ["browser", "whole-line"], "slow": []}' > "$CAPS"; : > "$T/gh/calls"
"$CP" "$R" --runner caps > "$T/out" 2>&1; check "$?" "2" "dropping the label a variable routes on: refused"
grep -q 'variable CI_RUNS_ON asks for .*box1.*which fast carries now and no runner would after' "$T/out"; check "$?" "0" "…naming the variable and the runner"
check "$(grep -c -- '-X PUT\|-X DELETE' "$T/gh/calls")" "0" "…before any write"
echo '{"fast": ["box1", "browser", "whole-line"], "slow": [], "gone": ["x"]}' > "$CAPS"; : > "$T/gh/calls"
"$CP" "$R" --runner caps --dry-run > "$T/out" 2>&1; check "$?" "0" "the old label kept beside the new: --dry-run"
grep -qF "would set runner fast's capabilities: box1 → box1, browser, whole-line" "$T/out"; check "$?" "0" "…says the change"
check "$(grep -c -- '-X PUT\|-X DELETE' "$T/gh/calls")" "0" "…and writes nothing"
"$CP" "$R" --runner caps > "$T/out" 2>&1; check "$?" "0" "--runner caps"
check "$(customs)" "fast=box1,browser,whole-line slow= spare=keep-me" "…fast PUT, slow cleared, spare untouched"
grep -q 'runner spare: not in ci-runner-caps.json, left at keep-me' "$T/out"; check "$?" "0" "…an unlisted runner said, left"
grep -q 'ci-runner-caps.json lists gone: acme/demo has no runner of that name' "$T/out"; check "$?" "0" "…a listed name with no runner said"
grep -q 'variable CI_RUNS_ON_AUTOMERGE' "$T/out"; check "$?" "1" "…an unset variable judged by nothing"
grep -qF "rollback: echo '{\"labels\": [\"box1\"]}' | gh api -X PUT repos/acme/demo/actions/runners/21/labels --input -" "$T/out"; check "$?" "0" "…the PUT that undoes it printed"
check "$(grep -c -- '-X DELETE repos/acme/demo/actions/runners/22/labels' "$T/gh/calls")" "1" "…an empty list is GitHub's DELETE"
echo '{"name":"CI_RUNS_ON","value":"[\"self-hosted\",\"macOS\",\"browser\"]"}' > "$T/gh/vars/CI_RUNS_ON.json"
echo '{"fast": ["browser", "whole-line"], "slow": []}' > "$CAPS"
"$CP" "$R" --runner caps > "$T/out" 2>&1; check "$?" "0" "the variable moved to a capability: the old label dropped"
check "$(customs)" "fast=browser,whole-line slow= spare=keep-me" "…fast carries its capabilities alone"
grep -qF 'variable CI_RUNS_ON (["self-hosted","macOS","browser"]): fast' "$T/out"; check "$?" "0" "…the variable served by fast, said"
: > "$T/gh/calls"; "$CP" "$R" --runner caps > "$T/out" 2>&1; check "$?" "0" "a second run"
check "$(grep -c -- '-X PUT\|-X DELETE' "$T/gh/calls")" "0" "…writes nothing"
grep -q 'runner fast: already browser, whole-line' "$T/out"; check "$?" "0" "…says each runner already right"
# a runner past GitHub's first page (32 runners, 30 a page: two were "no runner", 2026-11-11) is read, not "no runner"
cp "$T/gh/runners.json" "$T/runners.p1"
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["total_count"]=len(d["runners"])+1; json.dump(d,open(sys.argv[1],"w"))' "$T/gh/runners.json"
echo '{"total_count":4,"runners":[{"id":24,"name":"late","status":"online","labels":[]}]}' > "$T/gh/runners.page2.json"
echo '{"fast": ["browser", "whole-line"], "slow": [], "late": ["browser"]}' > "$CAPS"; : > "$T/gh/calls"
"$CP" "$R" --runner caps > "$T/out" 2>&1; check "$?" "0" "a runner on the list's second page"
grep -q 'lists late: acme/demo has no runner of that name' "$T/out"; check "$?" "1" "…is found, not called absent"
check "$(grep -c -- '-X PUT repos/acme/demo/actions/runners/24/labels' "$T/gh/calls")" "1" "…and gets its capabilities"
grep -q 'runner late: browser (read back)' "$T/out"; check "$?" "0" "…read back from the page that lists it"
cp "$T/runners.p1" "$T/gh/runners.json"; rm -f "$T/gh/runners.page2.json"
echo '{"fast": ["gpu"], "spare": []}' > "$CAPS"
"$CP" "$R" --runner caps --name spare > "$T/out" 2>&1; check "$?" "0" "--name: one runner only"
check "$(customs)" "fast=browser,whole-line slow= spare=" "…spare cleared, fast left though the table differs"
touch "$T/gh/labels.fail"; echo '{"fast": ["browser"]}' > "$CAPS"
"$CP" "$R" --runner caps > /dev/null 2>&1; check "$?" "2" "GitHub refusing the PUT: exit 2"
rm -f "$T/gh/labels.fail"
"$CP" "$R" --runner caps --host x --name fast > "$T/out" 2>&1; check "$?" "2" "--runner caps with --host: a usage error"
grep -q 'do not go with it' "$T/out"; check "$?" "0" "…caps' own guard, not --host's"
"$CP" "$R" --runner caps --name nosuch > "$T/out" 2>&1; check "$?" "2" "--name naming no runner: refused"
grep -q 'has no runner named nosuch: nothing written' "$T/out"; check "$?" "0" "…saying so"
echo '{"fast": ["Browser", "browser", "whole-line"]}' > "$CAPS"; : > "$T/gh/calls"
"$CP" "$R" --runner caps --name fast > "$T/out" 2>&1; check "$?" "0" "a capability spelt twice in two cases"
check "$(grep -c -- '-X PUT\|-X DELETE' "$T/gh/calls")" "0" "…one label, as GitHub keeps it: nothing written"
echo '{"laptop": ["browser", "whole-line"]}' > "$CAPS"
"$CP" "$R" --runner install --dry-run > "$T/out" 2>&1; check "$?" "0" "install with the runner in the table"
grep -q 'config.sh --name laptop --labels browser,whole-line;' "$T/out"; check "$?" "0" "…registers its capabilities, not the Mac's own label"
echo '{"laptop": []}' > "$CAPS"
"$CP" "$R" --runner install --dry-run > /dev/null 2>&1; check "$?" "2" "install of a runner listed with no capabilities: refused"
R2="$T/cap2"; newrepo "$R2"; mkdir -p "$R2/.github/workflows"
printf 'jobs:\n  check:\n    runs-on: [self-hosted, macOS, browser]\n' > "$R2/.github/workflows/check.yml"
echo '{"fast": ["whole-line"]}' > "$CAPS"; : > "$T/gh/calls"
"$CP" "$R2" --runner caps > "$T/out" 2>&1; check "$?" "2" "dropping the label a literal runs-on routes on: refused"
grep -q "check.yml's runs-on asks for .*browser.*which fast carries now and no runner would after" "$T/out"; check "$?" "0" "…naming the file and the runner"
check "$(grep -c -- '-X PUT\|-X DELETE' "$T/gh/calls")" "0" "…before any write"
echo '{"laptop": ["browser", "whole-line"]}' > "$CAPS"
"$CP" "$R2" --runner install --dry-run > "$T/out" 2>&1; check "$?" "0" "install on a literal runs-on of capabilities, the runner in the table"
grep -q 'config.sh --name laptop --labels browser,whole-line;' "$T/out"; check "$?" "0" "…registers them: the table carries what the literal asks for"
grep -q 'would not carry' "$T/out"; check "$?" "1" "…with nothing to warn of"
printf 'jobs:\n  check:\n    runs-on: [self-hosted, macOS, laptop]\n' > "$R2/.github/workflows/check.yml"
"$CP" "$R2" --runner install --dry-run > "$T/out" 2>&1; check "$?" "0" "install on a literal naming the labels key's label"
grep -q 'config.sh --name laptop --labels browser,whole-line,laptop;' "$T/out"; check "$?" "0" "…keeps the key's label beside the capabilities, never instead of them"
grep -q 'laptop keeps laptop beside its capabilities' "$T/out"; check "$?" "0" "…said"
echo '{}' > "$CAPS"; printf 'jobs:\n  check:\n    runs-on: [self-hosted, macOS, browser]\n' > "$R2/.github/workflows/check.yml"
"$CP" "$R2" --runner install --dry-run > "$T/out" 2>&1; check "$?" "0" "install of a runner the table lacks, a literal of capabilities"
grep -q "⚠ a runs-on asks for browser, which runner laptop would not carry" "$T/out"; check "$?" "0" "…warns that the job would queue"

echo "capabilities: a literal runs-on judged like a variable, whatever its shape (2026-10-31)"
# a runner named after its Mac, and that name its one custom label: the shape caps would strip
RO='{"name":"self-hosted","type":"read-only"},{"name":"macOS","type":"read-only"}'
echo "{\"total_count\":1,\"runners\":[{\"id\":31,\"name\":\"box1\",\"status\":\"online\",\"labels\":[$RO,{\"name\":\"box1\",\"type\":\"custom\"}]}]}" > "$T/gh/runners.json"
keep_runners=$(cat "$T/gh/runners.json")
echo '{"box1": ["browser", "whole-line"]}' > "$CAPS"
R3="$T/cap3"; newrepo "$R3"; mkdir -p "$R3/.github/workflows"; WF3="$R3/.github/workflows/check.yml"; rm -f "$R3/.github/workflows/automerge.yml"
stranded() { # stranded <label> <the job's runs-on, as the file's lines>: refused, by name, and no write
  : > "$T/gh/calls"; printf 'jobs:\n  check:\n%b\n' "$2" > "$WF3"
  "$CP" "$R3" --runner caps --dry-run > "$T/out" 2>&1; check "$?" "2" "$1: refused, in a dry run too"
  grep -q "check.yml's runs-on asks for .*box1.*which box1 carries now and no runner would after: nothing written" "$T/out"; check "$?" "0" "…naming the runs-on and the runner"
  "$CP" "$R3" --runner caps > /dev/null 2>&1; check "$?" "2" "…and for real"
  check "$(grep -c -- '-X PUT\|-X DELETE' "$T/gh/calls")" "0" "…before any write"; }
stranded "[self-hosted, macOS, <the runner's name>]" '    runs-on: [self-hosted, macOS, box1]'
stranded "with no self-hosted in it, [macOS, <the name>]" '    runs-on: [macOS, box1]'
stranded "the label alone" '    runs-on: box1'
stranded "quoted, and a comment after it" "    runs-on: ['self-hosted', \"box1\"]  # the Mac"
stranded "a block list" '    runs-on:\n      - self-hosted\n      - macOS\n      - box1\n    steps: []'
stranded "a block list at the key's own indent" '    runs-on:\n    - self-hosted\n    # the Mac\n    - box1'
printf 'jobs:\n  check:\n    runs-on: [self-hosted, macOS, browser]\n' > "$WF3"; : > "$T/gh/calls"
"$CP" "$R3" --runner caps --dry-run > "$T/out" 2>&1; check "$?" "0" "the same runner once check.yml asks for a capability: --dry-run passes"
grep -qF "would set runner box1's capabilities: box1 → browser, whole-line" "$T/out"; check "$?" "0" "…says the change"
grep -qF "check.yml's runs-on ([self-hosted, macOS, browser]): box1" "$T/out"; check "$?" "0" "…and who serves the runs-on after it"
"$CP" "$R3" --runner caps > "$T/out" 2>&1; check "$?" "0" "…and the write"
check "$(customs)" "box1=browser,whole-line" "…the runner carries its capabilities alone"
echo "$keep_runners" > "$T/gh/runners.json"; : > "$T/gh/calls"
printf 'jobs:\n  check:\n    runs-on: ubuntu-latest\n  mac:\n    runs-on: macos-14\n' > "$WF3"
"$CP" "$R3" --runner caps > "$T/out" 2>&1; check "$?" "0" "hosted images in runs-on: nothing to strand"
grep -q 'ubuntu-latest\|macos-14' "$T/out"; check "$?" "1" "…and nothing said of them"
echo "$keep_runners" > "$T/gh/runners.json"
printf 'jobs:\n  check:\n    runs-on: ${{ matrix.os }}\n  two:\n    runs-on: { group: g }\n  three:\n    runs-on:\n      group: g\n    steps: []\n' > "$WF3"
"$CP" "$R3" --runner caps --dry-run > "$T/out" 2>&1; check "$?" "0" "shapes no reader here can judge, naming no label going: not refused"
check "$(grep -c "⚠ check.yml's runs-on .*not judged" "$T/out")" "3" "…each said, not passed in silence"

echo "the literal form from ci.json's needs: capabilities, never a host name (2026-10-31)"
needs() { printf '{"provider": "self-hosted", "check": "sh check.sh", "needs": %s}\n' "$2" > "$1/.github/ci.json"; }
runson() { grep '^ *runs-on:' "$1/.github/workflows/check.yml" | sed 's/^ *//'; }
echo '{"total_count":0,"runners":[]}' > "$T/gh/runners.json"; rm -f "$CAPS"
R="$T/n1"; newrepo "$R"; "$CP" "$R" --to self-hosted > /dev/null 2>&1; check "$?" "0" "no needs: --to self-hosted"
check "$(runson "$R")" "runs-on: [self-hosted, macOS]" "…macOS alone, as an absent needs reads everywhere"
check "$(grep -ci laptop "$R/.github/workflows/check.yml")" "0" "…and no line of the file names the labels key's machine"
needs "$R" '["macos", "browser", "git-2.43"]'
"$CP" "$R" --to self-hosted > "$T/out" 2>&1; check "$?" "0" "a capability added to needs: the re-run is the tool's own, no --force"
grep -q 'any runner carrying these takes the job' "$T/out"; check "$?" "1" "…a change that narrows the job says nothing of widening"
check "$(runson "$R")" "runs-on: [self-hosted, macOS, browser, git-2.43]" "…each capability asked for"
grep -q 'until one labelled self-hosted, macOS, browser, git-2.43 is online' "$T/out"; check "$?" "0" "…and the next step names them"
check "$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['needs'])" "$R/.github/ci.json")" "['macos', 'browser', 'git-2.43']" "…ci.json keeps needs"
"$CP" "$R" --to self-hosted > /dev/null 2>&1; check "$?" "0" "…a further re-run"
check "$(runson "$R")" "runs-on: [self-hosted, macOS, browser, git-2.43]" "…holds"
"$CP" "$R" --to actions > /dev/null 2>&1; check "$?" "0" "away to actions"
check "$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['needs'])" "$R/.github/ci.json")" "['macos', 'browser', 'git-2.43']" "…needs crosses a switch: it is the repo's"
"$CP" "$R" --to self-hosted > /dev/null 2>&1
check "$(runson "$R")" "runs-on: [self-hosted, macOS, browser, git-2.43]" "…and back asks for the same"
needs "$R" '["browser", "macOS", "public", "Browser", "BROWSER"]'
"$CP" "$R" --to self-hosted --force > /dev/null 2>&1; check "$?" "0" "needs in any order, with public and a repeat"
check "$(runson "$R")" "runs-on: [self-hosted, macOS, browser]" "…the OS first, each label once, public no label"
for os in '["macos", "linux"]' '["linux"]' '["windows", "browser"]'; do
  needs "$R" "$os"; "$CP" "$R" --to self-hosted --force > "$T/out" 2>&1; check "$?" "2" "needs $os: refused in the literal form, a Mac's"
  grep -q 'the literal form asks for a runner Mac' "$T/out"; check "$?" "0" "…saying why"
  check "$(runson "$R")" "runs-on: [self-hosted, macOS, browser]" "…nothing written"
done
needs "$R" '["macos", "linux"]'
"$CP" "$R" --to self-hosted --force --runs-on-var POOL > /dev/null 2>&1; check "$?" "0" "…the variable form takes them: a lane decides"
for bad in '"macos"' '["bad label"]' '["evil]\nrun: x"]' '[1]' '["-x"]'; do
  R="$T/n2"; rm -rf "$R"; newrepo "$R"; printf '{"provider": "actions", "check": "sh check.sh", "needs": %s}\n' "$bad" > "$R/.github/ci.json"; cp "$R/.github/workflows/check.yml" "$T/n2.yml"
  "$CP" "$R" --to self-hosted > "$T/out" 2>&1; check "$?" "2" "needs $bad: refused"
  grep -q "must list some of" "$T/out"; check "$?" "0" "…saying what it may hold"
  check "$(cmp -s "$T/n2.yml" "$R/.github/workflows/check.yml" && echo same)" "same" "…check.yml untouched"
done
R="$T/n3"; newrepo "$R"; "$CP" "$R" --to self-hosted > /dev/null 2>&1; needs "$R" '["macos", "browser"]'
sed 's/runs-on: \[self-hosted, macOS\]/runs-on: [self-hosted, macOS, laptop]/' "$R/.github/workflows/check.yml" > "$T/n3.yml" && mv "$T/n3.yml" "$R/.github/workflows/check.yml"
"$CP" "$R" --to self-hosted > "$T/out" 2>&1; check "$?" "0" "a literal as this tool wrote it before: the labels key's labels, no --force"
check "$(runson "$R")" "runs-on: [self-hosted, macOS, browser]" "…a re-run moves it to capabilities"
sed 's/runs-on: \[self-hosted, macOS, browser\]/runs-on: [self-hosted, macOS, gpu]/' "$R/.github/workflows/check.yml" > "$T/n3.yml" && mv "$T/n3.yml" "$R/.github/workflows/check.yml"
"$CP" "$R" --to self-hosted > "$T/out" 2>&1; check "$?" "2" "a label neither needs nor the key names: a hand edit, held"
grep -q "its runs-on, \[self-hosted, macOS, gpu\], is not this tool's: that is .self-hosted., the OS" "$T/out"; check "$?" "0" "…saying what it may name"
R="$T/n4"; newrepo "$R"; "$CP" "$R" --to self-hosted > /dev/null 2>&1; needs "$R" '["macos", "browser"]'; "$CP" "$R" --to self-hosted > /dev/null 2>&1
mkdir -p "$R/.helloworld"
"$CP" "$R" --to self-hosted > /dev/null 2>&1; check "$?" "0" "a literal of capabilities, .helloworld/ added: a re-run"
check "$(runson "$R")" "runs-on: [self-hosted, macOS, browser]" "…keeps the literal form, as a literal on the runner Mac did"
: > "$T/gh/calls"; "$CP" "$R" --runner install --dry-run > "$T/out" 2>&1
grep -q "names the labels itself (the literal form)" "$T/out"; check "$?" "0" "…--runner install says why it sets no variable"

echo "the landing review of 2026-11-01: what still routes, and what stays a hand edit"
# a change caps judges on what GitHub runs, not only on this checkout
R="$T/rv1"; newrepo "$R"; WF="$R/.github/workflows/check.yml"
printf 'jobs:\n  check:\n    runs-on: [self-hosted, macOS, box1]\n' > "$WF"
git -C "$R" add -A; git -C "$R" -c user.name=t -c user.email=t@t commit -qm main; git -C "$R" update-ref refs/remotes/origin/main HEAD
printf 'jobs:\n  check:\n    runs-on: [self-hosted, macOS, browser]\n' > "$WF"
echo "$keep_runners" > "$T/gh/runners.json"; echo '{"box1": ["browser"]}' > "$CAPS"; : > "$T/gh/calls"
"$CP" "$R" --runner caps > "$T/out" 2>&1; check "$?" "2" "a branch that moved its literal, main still naming the label: refused"
grep -q "origin/main:check.yml's runs-on asks for .*box1.*which box1 carries now" "$T/out"; check "$?" "0" "…naming main's file"
check "$(grep -c -- '-X PUT\|-X DELETE' "$T/gh/calls")" "0" "…before any write"
git -C "$R" add -A; git -C "$R" -c user.name=t -c user.email=t@t commit -qm moved; git -C "$R" update-ref refs/remotes/origin/main HEAD
"$CP" "$R" --runner caps --dry-run > "$T/out" 2>&1; check "$?" "0" "the move on main: the label may go"
git -C "$R" update-ref -d refs/remotes/origin/main; : > "$T/gh/calls"
"$CP" "$R" --runner caps > "$T/out" 2>&1; check "$?" "2" "origin/main unreadable: refused, a write would follow"
grep -q "could not read origin/main's workflows" "$T/out"; check "$?" "0" "…saying so"
check "$(grep -c -- '-X PUT\|-X DELETE' "$T/gh/calls")" "0" "…before any write"
git -C "$R" update-ref refs/remotes/origin/main HEAD; touch "$T/gh/fetch.fail"
"$CP" "$R" --runner caps > "$T/out" 2>&1; check "$?" "2" "origin unreachable: refused"
grep -q 'could not reach origin' "$T/out"; check "$?" "0" "…saying so"
rm -f "$T/gh/fetch.fail"
echo master > "$T/gh/default"; git -C "$R" update-ref refs/remotes/origin/master HEAD
"$CP" "$R" --runner caps --dry-run > /dev/null 2>&1; check "$?" "0" "a default branch of another name: fetched by the name origin gives"
printf 'jobs:\n  check:\n    runs-on: [self-hosted, box1]\n' > "$R/.github/workflows/old.yml"
git -C "$R" add -A; git -C "$R" -c user.name=t -c user.email=t@t commit -qm old; git -C "$R" update-ref refs/remotes/origin/master HEAD
rm "$R/.github/workflows/old.yml"; "$CP" "$R" --runner caps --dry-run > "$T/out" 2>&1; check "$?" "2" "…and judged"
grep -q "origin/master:old.yml's runs-on asks for" "$T/out"; check "$?" "0" "…by that name"
echo none > "$T/gh/default"
"$CP" "$R" --runner caps --dry-run > "$T/out" 2>&1; check "$?" "0" "an origin with no branch yet: it runs nothing"
grep -q 'origin has no default branch yet' "$T/out"; check "$?" "0" "…said"
rm -f "$T/gh/default"; git -C "$R" update-ref refs/remotes/origin/main HEAD
printf 'jobs:\n  check:\n    runs-on: [self-hosted, box1]\n' > "$R/.github/workflows/nächtlich.yml"
git -C "$R" add -A; git -C "$R" -c user.name=t -c user.email=t@t commit -qm umlaut; git -C "$R" update-ref refs/remotes/origin/main HEAD
rm "$R/.github/workflows/nächtlich.yml"; "$CP" "$R" --runner caps --dry-run > "$T/out" 2>&1; check "$?" "2" "a workflow on origin with a name git quotes: read, and judged"
git -C "$R" checkout -q -- .github/workflows; rm "$R/.github/workflows/nächtlich.yml"
git -C "$R" add -A; git -C "$R" -c user.name=t -c user.email=t@t commit -qm gone; git -C "$R" update-ref refs/remotes/origin/main HEAD
# Inject the failing read at git's boundary. Moving one loose object is not a reliable failure when
# git can find the blob in another object store; the refusal under test is show's nonzero exit.
touch "$T/gh/workflow.fail"; : > "$T/gh/calls"
"$CP" "$R" --runner caps > "$T/out" 2>&1; check "$?" "2" "a workflow on origin/main that cannot be read: refused, never read as empty"
grep -q 'could not read origin/main:.github/workflows/check.yml' "$T/out"; check "$?" "0" "…the failed read is named"
check "$(grep -c -- '-X PUT\|-X DELETE' "$T/gh/calls")" "0" "…before any write"
rm -f "$T/gh/workflow.fail"
# a runs-on no reader here can judge
unjudged() { # unjudged <label> <rc> <the job's lines>
  printf 'jobs:\n  check:\n%b\n' "$3" > "$WF3"; echo "$keep_runners" > "$T/gh/runners.json"; : > "$T/gh/calls"
  "$CP" "$R3" --runner caps > "$T/out" 2>&1; check "$?" "$2" "$1"
  [ "$2" = 0 ] || check "$(grep -c -- '-X PUT\|-X DELETE' "$T/gh/calls")" "0" "…before any write"; }
unjudged "a runner group's mapping naming the label going: refused" 2 '    runs-on: { group: g, labels: [box1] }'
unjudged "a block mapping naming it: refused" 2 '    runs-on:\n      group: g\n      labels: [box1]'
unjudged "a matrix over it: refused" 2 '    strategy:\n      matrix:\n        os: [box1]\n    runs-on: ${{ matrix.os }}'
unjudged "a quoted expression: refused" 2 '    strategy:\n      matrix:\n        os: [box1]\n    runs-on: "${{ matrix.os }}"'
unjudged "an expression in a flow list: refused" 2 '    strategy:\n      matrix:\n        h: [box1]\n    runs-on: [self-hosted, "${{ matrix.h }}"]'
unjudged "a quoted expression in a block list: refused" 2 '    strategy:\n      matrix:\n        h: [box1]\n    runs-on:\n      - self-hosted\n      - "${{ matrix.h }}"'
unjudged "an anchor: refused" 2 '    runs-on: &mac [self-hosted, box1]'
unjudged "a space before the colon: refused" 2 '    runs-on : box1'
unjudged "a block scalar: refused" 2 '    runs-on: >-\n      box1'
unjudged "a YAML tag: refused" 2 '    runs-on: !!seq [box1]'
unjudged "a label that only starts alike is no mention" 0 '    strategy:\n      matrix:\n        os: [box10, my-box1]\n    runs-on: ${{ matrix.os }}'
grep -q "⚠ check.yml's runs-on .*not judged" "$T/out"; check "$?" "0" "…said, not judged"
echo "{\"total_count\":1,\"runners\":[{\"id\":32,\"name\":\"arm\",\"status\":\"online\",\"labels\":[$RO,{\"name\":\"macos-arm\",\"type\":\"custom\"}]}]}" > "$T/gh/runners.json"
echo '{"arm": ["browser"]}' > "$CAPS"; printf 'jobs:\n  check:\n    runs-on: macos-arm\n' > "$WF3"
"$CP" "$R3" --runner caps --dry-run > "$T/out" 2>&1; check "$?" "2" "a runner's label shaped like a hosted image: judged, refused"
printf 'jobs:\n  check:\n    runs-on: [self-hosted, caf\xe9-box]\n' > "$WF3"
"$CP" "$R3" --runner caps --dry-run > "$T/out" 2>&1; grep -q 'Traceback' "$T/out"; check "$?" "1" "a workflow byte that is not UTF-8: no traceback"
# --runner install asks the same judge as caps
R2="$T/cap6"; newrepo "$R2"; WF2="$R2/.github/workflows/check.yml"; echo '{"laptop": ["browser", "whole-line"]}' > "$CAPS"
installs() { # installs <label> <the --labels it should register> <check.yml's job> [nightly.yml's job]
  printf 'jobs:\n  check:\n%b\n' "$3" > "$WF2"; rm -f "$R2/.github/workflows/nightly.yml"
  [ -z "${4:-}" ] || printf 'jobs:\n  n:\n%b\n' "$4" > "$R2/.github/workflows/nightly.yml"
  "$CP" "$R2" --runner install --dry-run > "$T/out" 2>&1; check "$?" "0" "$1"
  grep -q "config.sh --name laptop --labels $2;" "$T/out"; check "$?" "0" "…registers $2"; }
KEPT=browser,whole-line,laptop
installs "a block list naming the key's label" "$KEPT" '    runs-on:\n      - self-hosted\n      - laptop'
installs "another workflow naming it" "$KEPT" '    runs-on: [self-hosted, macOS]' '    runs-on: [self-hosted, macOS, laptop]'
installs "a second job naming it" "$KEPT" '    runs-on: [self-hosted, macOS, browser]\n  two:\n    runs-on: [self-hosted, macOS, laptop]'
installs "a file it cannot read naming it" "$KEPT" '    strategy:\n      matrix:\n        os: [laptop]\n    runs-on: ${{ matrix.os }}'
installs "a literal only another runner serves: no reason to keep the key's label" browser,whole-line '    runs-on: [macOS, gpu]'
grep -q "⚠ a runs-on asks for gpu, which runner laptop would not carry" "$T/out"; check "$?" "0" "…warned"
installs "a matrix naming no label of the key's" browser,whole-line '    runs-on: ${{ matrix.os }}'
grep -q "⚠ check.yml's runs-on .*not judged" "$T/out"; check "$?" "0" "…said, not judged"
installs "hosted images: nothing asked" browser,whole-line '    runs-on: ubuntu-latest'
grep -q 'would not carry' "$T/out"; check "$?" "1" "…nothing warned of"
echo '{"laptop": []}' > "$CAPS"; printf 'jobs:\n  check:\n    runs-on: [self-hosted, macOS, browser]\n' > "$WF2"
"$CP" "$R2" --runner install --dry-run > /dev/null 2>&1; check "$?" "2" "a table row with no capabilities: refused whatever the workflows say"
printf 'self-hosted\nmacOS\nmacos-arm\n' > "$T/rv.labels"; cp "$REGATTA_CONFIG/wharf/ci-runner-labels" "$T/rv.labels.keep"; cp "$T/rv.labels" "$(cfg_own wharf/ci-runner-labels)"
echo '{"macos-arm": ["browser"]}' > "$CAPS"; printf 'jobs:\n  check:\n    runs-on: macos-arm\n' > "$WF2"
"$CP" "$R2" --runner install --dry-run > "$T/out" 2>&1
grep -q 'config.sh --name macos-arm --labels browser,macos-arm;' "$T/out"; check "$?" "0" "the key's label shaped like a hosted image: kept, as caps judges it"
cp "$T/rv.labels.keep" "$(cfg_own wharf/ci-runner-labels)"
rm -f "$R2/.github/workflows/nightly.yml"
# the variable form beside what caps cannot read: capabilities registered, the variable left on them
echo '{"laptop": ["browser", "whole-line"]}' > "$CAPS"; rm -rf "$T/gh/vars"; mkdir -p "$T/gh/vars"
echo '{"name":"CI_RUNS_ON","value":"[\"self-hosted\",\"macOS\",\"browser\"]"}' > "$T/gh/vars/CI_RUNS_ON.json"
VARON="\${{ fromJSON(vars.CI_RUNS_ON || '\"ubuntu-latest\"') }}"
printf 'jobs:\n  check:\n    runs-on: %s\n' "$VARON" > "$WF2"; printf 'jobs:\n  n:\n    runs-on: ${{ matrix.os }}\n' > "$R2/.github/workflows/nightly.yml"
"$CP" "$R2" --runner install --dry-run > "$T/out" 2>&1
grep -q 'config.sh --name laptop --labels browser,whole-line;' "$T/out"; check "$?" "0" "the variable form, a hosted matrix beside it: capabilities registered"
grep -q 'already routes to .*laptop carries its labels' "$T/out"; check "$?" "0" "…the variable left on them"
printf 'jobs:\n  n:\n    runs-on: [self-hosted, laptop]\n' > "$R2/.github/workflows/nightly.yml"; rm -f "$T/gh/vars/CI_RUNS_ON.json"
"$CP" "$R2" --runner install --dry-run > "$T/out" 2>&1
grep -q 'config.sh --name laptop --labels browser,whole-line,laptop;' "$T/out"; check "$?" "0" "the variable form, a literal naming the key's label: kept"
grep -q 'would create variable CI_RUNS_ON: None → \["self-hosted","macOS","browser","whole-line"\]' "$T/out"; check "$?" "0" "…the kept label never reaches the variable"
# a variable beside the one install moves: read, as a fresh registration meets no other judge
echo '{"laptop": ["browser", "whole-line"]}' > "$CAPS"; rm -rf "$T/gh/vars"; mkdir -p "$T/gh/vars"
echo '{"name":"CI_RUNS_ON","value":"[\"self-hosted\",\"macOS\",\"browser\"]"}' > "$T/gh/vars/CI_RUNS_ON.json"
echo '{"name":"CI_RUNS_ON_FULL","value":"[\"self-hosted\",\"macOS\",\"laptop\"]"}' > "$T/gh/vars/CI_RUNS_ON_FULL.json"
printf 'jobs:\n  check:\n    runs-on: %s\n' "\${{ fromJSON(github.event_name != 'pull_request' && vars.CI_RUNS_ON_FULL || vars.CI_RUNS_ON || '\"ubuntu-latest\"') }}" > "$WF2"; rm -f "$R2/.github/workflows/nightly.yml"
"$CP" "$R2" --runner install --dry-run > "$T/out" 2>&1
grep -q 'config.sh --name laptop --labels browser,whole-line,laptop;' "$T/out"; check "$?" "0" "a split form's _FULL naming the key's label: kept"
printf 'jobs:\n  check:\n    runs-on: [self-hosted, macOS]\n' > "$WF2"
printf 'jobs:\n  m:\n    runs-on: %s\n' "\${{ fromJSON(vars.CI_RUNS_ON_AUTOMERGE || vars.CI_RUNS_ON || '\"ubuntu-latest\"') }}" > "$R2/.github/workflows/automerge.yml"
rm -rf "$T/gh/vars"; mkdir -p "$T/gh/vars"; echo '{"name":"CI_RUNS_ON_AUTOMERGE","value":"[\"self-hosted\",\"macOS\",\"laptop\"]"}' > "$T/gh/vars/CI_RUNS_ON_AUTOMERGE.json"
"$CP" "$R2" --runner install --dry-run > "$T/out" 2>&1
grep -q 'config.sh --name laptop --labels browser,whole-line,laptop;' "$T/out"; check "$?" "0" "a literal check.yml, automerge's variable naming it: kept"
echo '{"name":"CI_RUNS_ON_AUTOMERGE","value":"[\"self-hosted\",\"macOS\",\"gpu\"]"}' > "$T/gh/vars/CI_RUNS_ON_AUTOMERGE.json"
"$CP" "$R2" --runner install --dry-run > "$T/out" 2>&1
grep -q "⚠ a runs-on asks for gpu, which runner laptop would not carry" "$T/out"; check "$?" "0" "…one it would not carry: warned"
echo '{"name":"CI_RUNS_ON_AUTOMERGE","value":"{\"group\":\"g\",\"labels\":[\"laptop\"]}"}' > "$T/gh/vars/CI_RUNS_ON_AUTOMERGE.json"
"$CP" "$R2" --runner install --dry-run > "$T/out" 2>&1
grep -q 'config.sh --name laptop --labels browser,whole-line,laptop;' "$T/out"; check "$?" "0" "a variable holding a mapping that names the key's label: kept"
rm -rf "$T/gh/vars"; rm -f "$R2/.github/workflows/automerge.yml"
# no table, or --labels: no write rests on origin's workflows, so an unreachable origin stops nothing
rm -f "$CAPS"; touch "$T/gh/fetch.fail"
"$CP" "$R2" --runner install --dry-run > "$T/out" 2>&1; check "$?" "0" "no table, origin unreachable: an install is not stopped"
"$CP" "$R2" --runner install --dry-run --host h2 --name box2 --labels self-hosted,macOS,shared > /dev/null 2>&1; check "$?" "0" "…nor a fleet Mac's, by --labels"
echo '{"laptop": ["browser"]}' > "$CAPS"
"$CP" "$R2" --runner install --dry-run > "$T/out" 2>&1; check "$?" "2" "a listed runner, origin unreachable: refused, a write rests on it"
rm -f "$T/gh/fetch.fail"
echo '{"laptop": ["browser", "whole-line"]}' > "$CAPS"
printf 'jobs:\n  check:\n    runs-on: [self-hosted, macOS, laptop]\n' > "$WF2"; printf '{"provider": "self-hosted", "check": "sh check.sh"}\n' > "$R2/.github/ci.json"
"$CP" "$R2" --runner install --dry-run > "$T/out" 2>&1
grep -q "names the labels itself (the literal form)" "$T/out"; check "$?" "0" "the old literal on a capped runner: still read as the literal form"
rm -f "$R2/.github/ci.json"
# a real install on a configured runner: its labels PUT, and the wait for them met
LCFG='{"total_count":1,"runners":[{"id":41,"name":"laptop","status":"online","labels":[{"name":"self-hosted","type":"read-only"},{"name":"macOS","type":"read-only"},{"name":"laptop","type":"custom"}]}]}'
fakerunner "$RD" nested; touch "$RD/.runner"; echo "$LCFG" > "$T/gh/runners.json"; rm -f "$R2/.github/workflows/nightly.yml"
printf 'jobs:\n  check:\n    runs-on: [self-hosted, macOS, laptop]\n' > "$WF2"
"$CP" "$R2" --runner install > "$T/out" 2>&1; check "$?" "0" "a real install, configured, a literal naming the key's label"
check "$(customs)" "laptop=browser,whole-line,laptop" "…capabilities PUT beside the label the literal asks for"
printf 'jobs:\n  check:\n    runs-on: [self-hosted, macOS, browser]\n' > "$WF2"; echo "$LCFG" > "$T/gh/runners.json"
"$CP" "$R2" --runner install > "$T/out" 2>&1; check "$?" "0" "a real install, configured, a literal of capabilities"
check "$(customs)" "laptop=browser,whole-line" "…the runner carries its capabilities alone"
printf 'jobs:\n  check:\n    runs-on: %s\n' "$VARON" > "$WF2"; echo "$LCFG" > "$T/gh/runners.json"; mkdir -p "$T/gh/vars"
echo '{"name":"CI_RUNS_ON","value":"[\"self-hosted\",\"macOS\",\"laptop\"]"}' > "$T/gh/vars/CI_RUNS_ON.json"
"$CP" "$R2" --runner install > "$T/out" 2>&1; check "$?" "0" "a real install, configured, the variable naming the key's label"
check "$(customs)" "laptop=browser,whole-line,laptop" "…the label stays until the variable has moved"
check "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["value"])' "$T/gh/vars/CI_RUNS_ON.json")" '["self-hosted","macOS","browser","whole-line"]' "…which it then has"
"$CP" "$R2" --runner caps > "$T/out" 2>&1; check "$?" "0" "…and --runner caps drops it"
check "$(customs)" "laptop=browser,whole-line" "…leaving the capabilities"
rm -rf "$T/gh/vars"
printf 'self-hosted\nmacOS\nlaptop\n' > "$(cfg_own wharf/ci-runner-labels)"
printf 'jobs:\n  check:\n    runs-on: [self-hosted, macOS, browser]\n' > "$WF2"
printf 'buildbox\n' > "$(cfg_own wharf/ci-runner-kind)"; printf '{"provider": "buildbox", "check": "sh check.sh"}\n' > "$R2/.github/ci.json"
"$CP" "$R2" --runner install --dry-run > "$T/out" 2>&1
grep -q 'no repository variable set' "$T/out"; check "$?" "0" "install on a ci.json naming the old kind: read as the kind"
rm -f "$(cfg_own wharf/ci-runner-kind)" "$R2/.github/ci.json"
# a variable holding one label: a fleet's, read as caps reads it
echo '{"laptop": ["browser"]}' > "$CAPS"; rm -rf "$T/gh/vars"; mkdir -p "$T/gh/vars"; printf 'jobs:\n  check:\n    runs-on: %s\n' "$VARON" > "$WF2"
echo '{"name":"CI_RUNS_ON","value":"\"shared\""}' > "$T/gh/vars/CI_RUNS_ON.json"
echo '{"total_count":1,"runners":[{"id":42,"name":"box1","status":"online","labels":[{"name":"self-hosted","type":"read-only"},{"name":"macOS","type":"read-only"},{"name":"shared","type":"custom"}]}]}' > "$T/gh/runners.json"
"$CP" "$R2" --runner install --dry-run > "$T/out" 2>&1
grep -q 'variable CI_RUNS_ON left at "shared": registered runner box1 carries its labels' "$T/out"; check "$?" "0" "a variable of one label another runner carries: never re-routed to the newcomer"
# a variable caps cannot read
rm -rf "$T/gh/vars"; mkdir -p "$T/gh/vars"; echo '{"box1": ["browser"]}' > "$CAPS"
echo '{"name":"RUNNER","value":"box1"}' > "$T/gh/vars/RUNNER.json"
unjudged "a variable holding one plain label: refused" 2 '    runs-on: ${{ vars.RUNNER }}'
grep -q "variable RUNNER asks for box1, which box1 carries now" "$T/out"; check "$?" "0" "…naming the variable"
unjudged "the same in another case: GitHub's contexts ignore it" 2 '    runs-on: ${{ VARS.RUNNER }}'
unjudged "a variable in a block list: refused" 2 '    runs-on:\n      - self-hosted\n      - ${{ vars.RUNNER }}'
unjudged "a quoted key: refused" 2 '    "runs-on": [self-hosted, box1]'
echo '{"name":"RUNNER","value":"\"ubuntu-latest\""}' > "$T/gh/vars/RUNNER.json"
unjudged "a variable holding a hosted image: nothing to judge" 0 '    runs-on: ${{ vars.RUNNER }}'
grep -q "not judged\|no registered runner carries it" "$T/out"; check "$?" "1" "…nothing said"
echo "{\"total_count\":1,\"runners\":[{\"id\":33,\"name\":\"arm\",\"status\":\"online\",\"labels\":[$RO,{\"name\":\"macos-arm\",\"type\":\"custom\"}]}]}" > "$T/gh/runners.json"
echo '{"name":"RUNNER","value":"\"macos-arm\""}' > "$T/gh/vars/RUNNER.json"; echo '{"arm": ["browser"]}' > "$CAPS"
printf 'jobs:\n  check:\n    runs-on: ${{ fromJSON(vars.RUNNER) }}\n' > "$WF3"
"$CP" "$R3" --runner caps --dry-run > "$T/out" 2>&1; check "$?" "2" "a variable holding a runner's label shaped like a hosted image: judged, refused"
echo '{"box1": ["browser"]}' > "$CAPS"
# a label moving between runners leaves the fleet no poorer
echo "{\"total_count\":2,\"runners\":[{\"id\":34,\"name\":\"box1\",\"status\":\"online\",\"labels\":[$RO,{\"name\":\"gpu\",\"type\":\"custom\"}]},{\"id\":35,\"name\":\"box2\",\"status\":\"online\",\"labels\":[$RO,{\"name\":\"gpu\",\"type\":\"custom\"}]}]}" > "$T/gh/runners.json"
printf 'jobs:\n  check:\n    strategy:\n      matrix:\n        os: [gpu]\n    runs-on: ${{ matrix.os }}\n' > "$WF3"
"$CP" "$R3" --runner caps --dry-run > "$T/out" 2>&1; check "$?" "0" "a label a matrix names leaving one runner of two: not refused"
echo '{"box1": ["browser"], "box2": ["browser"]}' > "$CAPS"
"$CP" "$R3" --runner caps --dry-run > "$T/out" 2>&1; check "$?" "2" "…leaving both: refused"
grep -q "takes off every runner" "$T/out"; check "$?" "0" "…saying so"
echo '{"box1": ["browser"]}' > "$CAPS"
echo '{"name":"RUNNER","value":"{\"group\":\"g\",\"labels\":[\"self-hosted\",\"box1\"]}"}' > "$T/gh/vars/RUNNER.json"
unjudged "a variable holding a runner group's mapping: refused, by what it names" 2 '    runs-on: ${{ fromJSON(vars.RUNNER) }}'
grep -q "variable RUNNER's runs-on .* is no label list or variable this tool reads" "$T/out"; check "$?" "0" "…naming the variable"
echo '{"name":"RUNNER","value":"box1"}' > "$T/gh/vars/RUNNER.json"
unjudged "a variable's name in lower case: GitHub's is upper" 2 '    runs-on: ${{ vars.runner }}'
unjudged "a variable mixed with a label: refused" 2 '    runs-on: [self-hosted, box1, "${{ vars.EXTRA }}"]'
unjudged "a label as an unset variable's default: refused" 2 "    runs-on: \${{ vars.UNSET || 'box1' }}"
unjudged "a fromJSON default naming it: refused" 2 "    runs-on: \${{ fromJSON(vars.POOL || '[\"self-hosted\",\"box1\"]') }}"
unjudged "an expression choosing it: refused" 2 "    runs-on: \${{ github.event_name == 'push' && 'box1' || vars.CI_RUNS_ON }}"
unjudged "a chain of variables to a hosted image: routed_vars' alone" 0 "    runs-on: \${{ fromJSON(vars.A_AUTOMERGE || vars.A || '\"ubuntu-latest\"') }}"
grep -q "not judged" "$T/out"; check "$?" "1" "…nothing said"
rm -rf "$T/gh/vars"; mkdir -p "$T/gh/vars"
# what stays a hand edit, and what `needs` says
rm -f "$CAPS"
R="$T/rvA"; newrepo "$R"; printf '{"check": "sh check.sh", "needs": ["macos", "browser"]}\n' > "$R/.github/ci.json"; "$CP" "$R" --to self-hosted > /dev/null 2>&1
printf '{"check": "sh check.sh", "needs": ["macos", "browser"]}\n' > "$R/.github/ci.json"
"$CP" "$R" > "$T/out" 2>&1; grep -q 'self-hosted (inferred' "$T/out"; check "$?" "0" "a capability literal, ci.json with needs and no provider: self-hosted, inferred"
R="$T/rvD"; newrepo "$R"; printf '{"provider": "self-hosted", "check": "sh check.sh"}\n' > "$R/.github/ci.json"
printf 'jobs:\n  check:\n    runs-on: [macOS, browser]\n' > "$R/.github/workflows/check.yml"
echo '{"total_count":1,"runners":[{"id":7,"name":"box","status":"online","labels":[{"name":"self-hosted"},{"name":"macOS"},{"name":"browser"}]}]}' > "$T/gh/runners.json"
"$CP" "$R" > "$T/out" 2>&1; grep -q 'no online runner labelled' "$T/out"; check "$?" "1" "status on a literal with no self-hosted, a runner carrying it: no false alarm"
printf 'jobs:\n  check:\n    runs-on:\n      - self-hosted\n      - browser\n' > "$R/.github/workflows/check.yml"
"$CP" "$R" > "$T/out" 2>&1; grep -q 'no online runner labelled' "$T/out"; check "$?" "1" "…nor on a block list"
printf 'jobs:\n  check:\n    runs-on: ${{ matrix.os }}\n' > "$R/.github/workflows/check.yml"
"$CP" "$R" > "$T/out" 2>&1; grep -q 'no online runner labelled' "$T/out"; check "$?" "1" "…nor on one it cannot read: nothing claimed"
for shape in '${{ vars.RUNNER }}' '${{ fromJSON(vars.A || vars.B) }}' '[self-hosted, macOS, "${{ matrix.pool }}"]'; do
  printf 'jobs:\n  check:\n    runs-on: %s\n' "$shape" > "$R/.github/workflows/check.yml"
  "$CP" "$R" > "$T/out" 2>&1; grep -q 'no online runner labelled' "$T/out"; check "$?" "1" "status on $shape: nothing claimed"
done
printf 'jobs:\n  n:\n    runs-on: [macOS, browser]\n    steps:\n      - run: sudo make\n' > "$R/.github/workflows/nightly.yml"
"$CP" "$R" > "$T/out" 2>&1; grep -q 'nightly.yml:.* runs sudo on the runner Mac' "$T/out"; check "$?" "0" "the host-write scan reads a capability literal with no self-hosted in it"
printf 'jobs:\n  n:\n    runs-on:\n      - macOS\n      - browser\n    steps:\n      - run: sudo make\n' > "$R/.github/workflows/nightly.yml"
"$CP" "$R" > "$T/out" 2>&1; grep -q 'nightly.yml:.* runs sudo on the runner Mac' "$T/out"; check "$?" "0" "…and a block list"
echo '{"total_count":0,"runners":[]}' > "$T/gh/runners.json"
for empty in '[]' '["public"]'; do
  R="$T/rvB"; rm -rf "$R"; newrepo "$R"; printf '{"provider": "actions", "check": "sh check.sh", "needs": %s}\n' "$empty" > "$R/.github/ci.json"
  "$CP" "$R" --to self-hosted > /dev/null 2>&1; check "$?" "0" "needs $empty"
  check "$(runson "$R")" "runs-on: [self-hosted, macOS]" "…macOS, never a bare [self-hosted] a Linux runner would take"
  "$CP" "$R" --to self-hosted > /dev/null 2>&1; check "$?" "0" "…a re-run is its own"
done
echo '{"laptop": ["browser"]}' > "$CAPS"; R="$T/rvC"; newrepo "$R"; printf '{"provider": "actions", "check": "sh check.sh", "needs": ["linx"]}\n' > "$R/.github/ci.json"
"$CP" "$R" --to self-hosted --runs-on-var POOL > "$T/out" 2>&1; check "$?" "0" "a mistyped word, the variable form"
grep -q "⚠ no runner in ci-runner-caps.json lists linx" "$T/out"; check "$?" "0" "…warned there too"
rm -f "$CAPS"; R="$T/rv2"; newrepo "$R"; "$CP" "$R" --to self-hosted > /dev/null 2>&1
for lit in '[self-hosted, linux]' '[self-hosted, Linux]' '[self-hosted, windows]' '[self-hosted]' 'self-hosted'; do
  sed "s/runs-on: .*/runs-on: $lit/" "$R/.github/workflows/check.yml" > "$T/rv.yml"; cp "$T/rv.yml" "$R/.github/workflows/check.yml"
  "$CP" "$R" --to self-hosted > /dev/null 2>&1; check "$?" "2" "$lit, ci.json needing macOS: held as a hand edit, as on main"
  "$CP" "$R" --to actions > /dev/null 2>&1; check "$?" "2" "…by --to actions too"
done
"$CP" "$R" --to self-hosted --force > /dev/null 2>&1; needs "$R" '["linux"]'
sed "s/runs-on: .*/runs-on: [self-hosted, Linux]/" "$R/.github/workflows/check.yml" > "$T/rv.yml"; cp "$T/rv.yml" "$R/.github/workflows/check.yml"
"$CP" "$R" --to actions > /dev/null 2>&1; check "$?" "0" "[self-hosted, Linux] where needs says linux: the tool's own, --to actions takes it"
"$CP" "$R" --to self-hosted --runs-on-var POOL > /dev/null 2>&1; check "$?" "0" "…and the variable form carries a Linux need"
R="$T/rv2b"; newrepo "$R"; needs "$R" '["macos", "browser"]'; "$CP" "$R" --to self-hosted > /dev/null 2>&1; needs "$R" '["macos"]'
"$CP" "$R" --to self-hosted > "$T/out" 2>&1; check "$?" "2" "a capability dropped from needs: held"
grep -q "a label just dropped from .needs. leaves the line to edit by hand" "$T/out"; check "$?" "0" "…saying how to go on"
R="$T/rv3"; newrepo "$R"; setruns "$R" "[self-hosted, linux]"
"$CP" "$R" > "$T/out" 2>&1; grep -q 'actions (inferred' "$T/out"; check "$?" "0" "[self-hosted, linux], no ci.json: not the runner Mac, as on main"
R="$T/rv4"; newrepo "$R"; printf '{"provider": "actions", "check": "sh check.sh", "needs": ["browser"]}\n' > "$R/.github/ci.json"
"$CP" "$R" --to self-hosted > /dev/null 2>&1; check "$?" "0" "a capability with no OS beside it"
check "$(runson "$R")" "runs-on: [self-hosted, macOS, browser]" "…reads as macOS, as an absent needs does"
R="$T/rv5"; newrepo "$R"; "$CP" "$R" --to self-hosted > /dev/null 2>&1
sed "s/runs-on: .*/runs-on: [self-hosted, macOS, laptop]/" "$R/.github/workflows/check.yml" > "$T/rv.yml"; cp "$T/rv.yml" "$R/.github/workflows/check.yml"
"$CP" "$R" --to self-hosted > "$T/out" 2>&1; check "$?" "0" "a re-run off the labels key's literal"
grep -qF 'runs-on [self-hosted, macOS, laptop] → [self-hosted, macOS]' "$T/out"; check "$?" "0" "…says what it widens"
R="$T/rv6"; newrepo "$R"; echo '{"laptop": ["browser"]}' > "$CAPS"; printf '{"provider": "actions", "check": "sh check.sh", "needs": ["macos", "browsr"]}\n' > "$R/.github/ci.json"
"$CP" "$R" --to self-hosted > "$T/out" 2>&1; check "$?" "0" "a mistyped capability"
grep -q "⚠ no runner in ci-runner-caps.json lists browsr" "$T/out"; check "$?" "0" "…warned, as needs is open to any label"
R="$T/rv7"; newrepo "$R"
"$CP" "$R" --to self-hosted --runs-on-var CI_RUNS_ON > "$T/out" 2>&1
grep -q 'sets CI_RUNS_ON to \["self-hosted","macOS","browser"\]' "$T/out"; check "$?" "0" "the variable form's next step: what install will set, not the labels key's"
rm -f "$CAPS"; R="$T/rv8"; newrepo "$R"; printf '{"provider": ["x"], "check": "sh check.sh"}\n' > "$R/.github/ci.json"
"$CP" "$R" --to actions > "$T/out" 2>&1; grep -q 'Traceback' "$T/out"; check "$?" "1" "a provider that is no string, on --to: no traceback"

rm -f "$CAPS"; rm -rf "$T/gh/vars"; echo '{"total_count":0,"runners":[]}' > "$T/gh/runners.json"

echo "a Linux host's runner: the Linux share's suites, by capabilities (linux-runner, 2026-11-04)"
# The fake host as Linux (D1-C, a rootless container): FAKE_SYSTEM=Linux for its uname; a podman that keeps
# images, volumes and the build context under $T/ssh and runs the real entry script over a fresh copy of the
# image's runner for every `run` (its paths moved under $T/ssh), refusing with $T/ssh/nopodman, nouserns or
# nosubuids; a systemctl that knows --user only and starts a unit by running its Image, Volume and Exec through
# that podman; a loginctl whose linger is off with $T/ssh/nolinger; and a sudo that is never to be called
cat > "$T/ssh/rbin/sudo" <<'EOF'
#!/usr/bin/env bash
echo "sudo $*" >> "$FAKE_SSH/sudo"; exit 1
EOF
cat > "$T/ssh/rbin/podman" <<'EOF'
#!/usr/bin/env bash
D="$FAKE_SSH"
echo "podman $*" >> "$D/podman"
key() { printf '%s' "$1" | tr '/:' '__'; }
case "$1" in
  --version) [ -e "$D/nopodman" ] && exit 127; echo "podman version $(cat "$D/podmanver" 2>/dev/null || echo 4.9.3)" ;;
  unshare) [ -e "$D/nopodman" ] && exit 127; [ -e "$D/nouserns" ] && exit 1
    if [ "$2" = test ]; then shift; exec "$@"; fi
    echo "         0       1000          1"
    case "$3" in */uid_map) [ -e "$D/nosubuids" ] || echo "         1     100000      65536" ;;
                 *) [ -e "$D/nosubgids" ] || echo "         1     100000      65536" ;; esac ;;
  build) ctx="${@: -1}"; tag=; stage=; prev=; for a in "$@"; do [ "$prev" = -t ] && tag=$a; [ "$prev" = --target ] && stage=$a; prev=$a; done
    # the reference grammar podman's containers/image applies: lower case, separators between letters and digits
    [ -n "$stage" ] || printf '%s' "${tag#localhost/}" | grep -Eqx '[a-z0-9]+(([._]|__|-+)[a-z0-9]+)*' || { echo "fake podman: invalid reference format: $tag" >&2; exit 125; }
    # every file the Containerfile COPYs or binds, as a real build fails on a missing one (the checkout seed's too, ci-download)
    # and the lockfiles' tar (ci-cache); a context written before it (an old install's Containerfile) names none
    need="Containerfile entry.sh runner.tar.gz seed.bundle"; ! grep -qE '^(COPY locks[.]tar|RUN --mount=type=bind,source=locks[.]tar)' "$ctx/Containerfile" || need="$need locks.tar"
    for f in $need; do [ -f "$ctx/$f" ] || { echo "fake podman: no $f in the context" >&2; exit 1; }; done
    # its temp is the script's own folder, there while it builds; a build the case fails ("<stage>" or "last"), and one stopped midway
    [ -d "${TMPDIR:-/none}" ] && echo "$TMPDIR" >> "$D/buildtmp"
    [ -z "$stage" ] || grep -q "^FROM .* AS $stage\$" "$ctx/Containerfile" || { echo "fake podman: no stage $stage" >&2; exit 125; }
    echo "$PPID" > "$D/builder"; [ "$(cat "$D/buildfail" 2>/dev/null)" != "${stage:-last}" ] || { echo "fake podman: no space left on device" >&2; exit 125; }
    [ -z "$stage" ] || exit 0
    rm -rf "$D/img/$(key "$tag")"; mkdir -p "$D/img/$(key "$tag")"; for f in $need; do cp "$ctx/$f" "$D/img/$(key "$tag")/"; done ;;
  image) case "$2" in exists) [ -d "$D/img/$(key "$3")" ] ;; prune) echo "pruned $*" >> "$D/prune"
        [ ! -e "$D/prunefail" ] || { rm -f "$D/prunefail"; echo "fake podman: locating item named manifest" >&2; exit 125; } ;;
      # an image's id is its key here, so `exists` and `tag` take it back
      inspect) r="${@: -1}"
        case "$*" in *Labels*) [ ! -e "$D/labelfail" ] || { echo "fake podman: image not readable" >&2; exit 125; }; case $r in ours*) echo true ;; *) echo ;; esac; exit 0 ;; esac
        [ -d "$D/img/$(key "$r")" ] || exit 125
        case "$*" in *Size*) echo 1048576 ;; *) key "$r"; echo ;; esac ;;
      *) exit 125 ;; esac ;;
  # what a killed build left: `<id> <status> <name> <image id>` a line, the case's, and what fails or signals as it is read:
  # psfail a list podman gives up on, psstopped one a stop's TERM ended at exit 0 with nothing listed, stopagain a stop's second TERM to the script, rmfail a container that does not go
  ps) case "$*" in *--no-trunc*'{{.ID}} {{.Status}} {{.Names}} {{.ImageID}}'*) ;; *) echo "fake podman: ps $*" >&2; exit 125 ;; esac
    [ ! -e "$D/stopagain" ] || kill -TERM "$(cat "$D/builder")"
    [ ! -e "$D/psstopped" ] || exit 0
    cat "$D/external" 2>/dev/null; [ ! -e "$D/psfail" ] || { echo "fake podman: slice bounds out of range" >&2; exit 125; } ;;
  rm) [ ! -e "$D/rmfail" ] || { echo "fake podman: container in use" >&2; exit 125; }; echo "${@: -1}" >> "$D/removed" ;;
  tag) s="$D/img/$(key "$2")" t="$D/img/$(key "$3")"; [ -d "$s" ] || exit 125; [ "$s" = "$t" ] || { rm -rf "$t"; cp -R "$s" "$t"; } ;;
  info) ;;
  # one line of JSON, as podman 4.9.3 prints it, newest first; the largest layer what the case wrote (1 MB), and a base
  # of 3 GB under the first LABEL, which is on the disk already
  history) [ -d "$D/img/$(key "${@: -1}")" ] || exit 125
    echo "[{\"id\":\"a\",\"size\":4608,\"comment\":\"x\"},{\"id\":\"b\",\"size\":$(cat "$D/layerbytes" 2>/dev/null || echo 1048576)},{\"id\":\"c\",\"CreatedBy\":\"/bin/sh -c #(nop) LABEL ci-provider.runner=true ci-provider.fresh=2026-01.5\",\"size\":0,\"Created\":\"x\"},{\"id\":\"d\",\"size\":3221225472}]" ;;
  rmi) rm -rf "$D/img/$(key "$2")" ;;
  volume) case "$2" in create) mkdir -p "$D/vol/${@: -1}" ;; rm) [ -d "$D/vol/$3" ] && rm -rf "$D/vol/$3" ;;
            inspect) [ -d "$D/vol/${@: -1}" ] && echo "$D/vol/${@: -1}" ;; exists) [ -d "$D/vol/$3" ] ;; esac ;;
  run) shift; vol= ent=
    while [ $# -gt 0 ]; do case "$1" in --rm|-i) shift ;; -v) vol=$2; shift 2 ;; --entrypoint) ent=$2; shift 2 ;;
      --cap-drop=*|--cap-add=*|--security-opt=*|--network=*|--cpus=*|--memory=*|--memory-swap=*) echo "$1" >> "$D/runopts"; shift ;;
      --tmpfs|-e) echo "$1 $2" >> "$D/runopts"; shift 2 ;; *) break ;; esac; done
    img="$D/img/$(key "$1")"; shift
    [ -d "$img" ] || { echo "fake podman: no image" >&2; exit 125; }
    # --runner check's cases (free CI S6): their argv kept, their output and exit what the case wrote
    if [ "$ent" = python3 ]; then [ "$1" = -c ] && { printf '%s' "$2" > "$D/checkpy"; shift 2; }; printf '%s\n' "$@" > "$D/checkargs"; cat "$D/checkout" 2>/dev/null; exit "$(cat "$D/checkrc" 2>/dev/null || echo 0)"; fi
    V="$D/vol/${vol%%:*}"; mkdir -p "$V"
    [ "${vol#*:}" = /state:ro ] || [ "${vol#*:}" = /state:U ] || { echo "fake podman: a mount other than the state volume: $vol" >&2; exit 125; }
    if [ "$ent" = cat ]; then
      [ -e "$D/copy.fail" ] && { echo "fake podman: registration copy failed" >&2; exit 23; }
      cat "$V/${1#/state/}"; exit
    fi
    R="$D/ctr"; rm -rf "$R"; mkdir -p "$R"; tar xzf "$img/runner.tar.gz" -C "$R"
    sed -e "s#/runner/actions-runner#$R#g" -e "s#/state#$V#g" "$img/entry.sh" > "$D/entry.run"
    sum() { find "$V" -type f -exec cksum {} + 2>/dev/null | sort; }
    before=$(sum); rc=0; sh "$D/entry.run" "$@" || rc=$?
    if [ "${vol#*:}" = /state:ro ] && [ "$(sum)" != "$before" ]; then echo "fake podman: a write to a read-only volume" >&2; exit 125; fi
    exit $rc ;;
esac
EOF
cat > "$T/ssh/rbin/df" <<'EOF'
#!/bin/sh
echo "Filesystem 1024-blocks Used Available Capacity Mounted on"
echo "fake 10485760 0 $(cat "$FAKE_SSH/dfree" 2>/dev/null || echo 10485760) 0% /"
EOF
cat > "$T/ssh/rbin/systemctl" <<'EOF'
#!/usr/bin/env bash
D="$FAKE_SSH"
[ "$1" = --user ] || { echo "system $*" >> "$D/systemctl"; echo "fake systemctl: --user only" >&2; exit 1; }
shift
u="$(cd ~ && pwd)/.config/containers/systemd/${2%.service}.container"
case "$1" in
  show-environment) [ -e "$D/nousersd" ] && exit 1; echo "HOME=$HOME" ;;
  daemon-reload) echo daemon-reload >> "$D/systemctl" ;;
  reset-failed) echo "reset-failed $2" >> "$D/systemctl" ;;
  is-active) case "${@: -1}" in *-rebuild.*) [ -e "$D/rebuilding" ] ;; *) [ -e "$D/active" ] ;; esac ;;
  start) echo "start $2" >> "$D/systemctl"
    rc=0; podman run --rm -v "$(sed -n 's/^Volume=//p' "$u")" "$(sed -n 's/^Image=//p' "$u")" $(sed -n 's/^Exec=//p' "$u") < /dev/null || rc=$?
    echo "exit $rc" >> "$D/systemctl"; [ "$rc" = 0 ] && touch "$D/active"; true ;;
  # each unit named its own line; only the runner's own unit is the one "active" stands for (the rebuild's are not)
  stop) shift; for n in "$@"; do echo "stop $n" >> "$D/systemctl"; case $n in *-rebuild.*) ;; *) rm -f "$D/active" ;; esac; done ;;
  enable|disable) echo "$*" >> "$D/systemctl" ;;
  --no-pager) echo "systemctl status $3"; [ -e "$D/active" ] || exit 3 ;;
esac
EOF
cat > "$T/ssh/rbin/loginctl" <<'EOF'
#!/usr/bin/env bash
[ -e "$FAKE_SSH/nolinger" ] && echo no || echo yes
EOF
# newuidmap, newgidmap and slirp4netns stand-ins, so the probe finds them on any machine the suite runs on
for c in newuidmap newgidmap slirp4netns; do printf '#!/bin/sh\nexit 0\n' > "$T/ssh/rbin/$c"; done
# the host's cores ($FAKE_NPROC, 4 unless a case sets it), and its addresses and listeners for --runner check:
# an eth0 and a tailscale0 address, loopback, a wildcard sshd on both families, a listener on the Tailscale
# address alone, and resolved's stub on loopback, in iproute2's one-line forms
printf '#!/bin/sh\necho "${FAKE_NPROC:-4}"\n' > "$T/ssh/rbin/nproc"
cat > "$T/ssh/rbin/lscpu" <<'EOF'
#!/bin/sh
p=${FAKE_PHYS_CORES:-${FAKE_NPROC:-4}}
if [ "${1:-}" = "-p=CORE,SOCKET" ]; then
  i=0
  while [ "$i" -lt "$p" ]; do
    echo "$i,0"
    i=$((i + 1))
  done
  exit 0
fi
printf 'Core(s) per socket: %s\nSocket(s): 1\n' "$p"
EOF
cat > "$T/ssh/rbin/free" <<'EOF'
#!/bin/sh
echo "               total        used        free"
echo "Mem:     ${FAKE_RAM_BYTES:-34359738368}  1000000000  33359738368"
EOF
cat > "$T/ssh/rbin/ip" <<'EOF'
#!/bin/sh
[ "$1 $2 $3" = "-o addr show" ] || exit 1
printf '%s\n' '1: lo    inet 127.0.0.1/8 scope host lo\       valid_lft forever preferred_lft forever' \
  '1: lo    inet6 ::1/128 scope host noprefixroute \       valid_lft forever preferred_lft forever' \
  '2: eth0    inet 192.0.2.12/24 metric 100 brd 192.0.2.255 scope global dynamic eth0\       valid_lft 86000sec' \
  '2: eth0    inet6 fe80::17ff:fe00:1/64 scope link \       valid_lft forever preferred_lft forever' \
  '3: tailscale0    inet 198.51.100.7/32 scope global tailscale0\       valid_lft forever preferred_lft forever'
EOF
cat > "$T/ssh/rbin/ss" <<'EOF'
#!/bin/sh
[ "$1" = -Hltn ] || exit 1
printf '%s\n' 'LISTEN 0      4096   127.0.0.53%lo:53        0.0.0.0:*' 'LISTEN 0      4096         0.0.0.0:22        0.0.0.0:*' \
  'LISTEN 0      511    198.51.100.7:7400      0.0.0.0:*' 'LISTEN 0      4096            [::]:22           [::]:*'
EOF
chmod +x "$T/ssh/rbin/nproc" "$T/ssh/rbin/lscpu" "$T/ssh/rbin/free" "$T/ssh/rbin/ip" "$T/ssh/rbin/ss"
chmod +x "$T/ssh/rbin/sudo" "$T/ssh/rbin/podman" "$T/ssh/rbin/df" "$T/ssh/rbin/systemctl" "$T/ssh/rbin/loginctl" "$T/ssh/rbin/newuidmap" "$T/ssh/rbin/newgidmap" "$T/ssh/rbin/slirp4netns"
fakelinux() { # fakelinux <dir>: the Linux build's config.sh and run.sh, as the image holds them
  mkdir -p "$1/bin"
  cat > "$1/config.sh" <<'EOF'
#!/usr/bin/env bash
[ "${ACTIONS_RUNNER_INPUT_TOKEN:-}" = "$FAKE_TOKEN" ] && echo "$1" >> "$FAKE_SSH/envtoken"
echo "config.sh $*" >> "$FAKE_SSH/config"
if [ "$1" = remove ]; then rm -f .runner .credentials; fi
if [ "$1" = --unattended ]; then
  [ -e "$FAKE_SSH/configure.fail" ] && { echo "fake config: registration failed" >&2; exit 23; }
  while [ $# -gt 0 ]; do [ "$1" = --url ] && url=$2; [ "$1" = --name ] && nm=$2; shift; done
  printf '{"agentName": "%s", "gitHubUrl": "%s"}\n' "$nm" "$url" > .runner; echo cred > .credentials; printf 'LANG=%s\n' "${LANG:-}" > .env
fi
EOF
  cat > "$1/bin/Runner.Listener" <<'EOF'
#!/usr/bin/env bash
echo "Runner.Listener $* $(test -f .runner && test -f .credentials && echo registered || echo bare)" >> "$FAKE_SSH/runsh"
exit "$(cat "$FAKE_SSH/listener" 2>/dev/null || echo 0)"
EOF
  chmod +x "$1/config.sh" "$1/bin/Runner.Listener"
}
CAPS="$(cfg_own wharf/ci-runner-caps.json)"
UNITS="$RH/.config/containers/systemd"
echo true > "$T/gh/private"; echo false > "$T/gh/forkpr"; rm -f "$T/gh/fetch.fail" "$T/gh/default" "$T/gh/runners.fail"
R="$T/lx"; newrepo "$R"; mkdir -p "$R/.helloworld"; "$CP" "$R" --to self-hosted > /dev/null 2>&1
# the fake host holds no runner of the earlier cases (a-b-c, flat ones): one runner a Linux host
rm -rf "$RH/actions-runners/"* "$T/gh/vars" "$UNITS"; rm -f "$CAPS"
: > "$T/ssh/argv"; : > "$T/ssh/curl"; : > "$T/gh/calls"; : > "$T/ssh/stdin"; rm -f "$T/ssh/envtoken"
LX="--host node-ci --name lnx1 --labels self-hosted,Linux"
"$CP" "$R" --runner install --dry-run $LX > "$T/out" 2>&1; check "$?" "2" "a Linux runner the capabilities file does not list: refused"
grep -q "a Linux runner registers by its capabilities, never a label of the host's own: list lnx1 in" "$T/out"; check "$?" "0" "…naming the file to list it in"
"$CP" "$R" --runner install --dry-run --host node-ci --labels self-hosted,Linux > "$T/out" 2>&1; check "$?" "2" "--host without --name: refused, as before"
echo '{"lnx1": ["linux-share"]}' > "$CAPS"
"$CP" "$R" --runner install --dry-run $LX --instance 2 > "$T/out" 2>&1; check "$?" "2" "a second instance on a Linux host: refused"
grep -q "one runner a Linux host" "$T/out"; check "$?" "0" "…one job at a time beside its sessions"
"$CP" "$R" --runner install --dry-run --host node-ci --name 'lnx/1' --labels self-hosted,Linux > "$T/out" 2>&1; check "$?" "2" "a Linux runner's name that cannot name a unit: refused"
grep -q "\-\-name: letters, digits" "$T/out"; check "$?" "0" "…saying why"
for bad in Lnx1 lnx1- lnx..1; do
  "$CP" "$R" --runner install --dry-run --host node-ci --name "$bad" --labels self-hosted,Linux > "$T/out" 2>&1; check "$?" "2" "a Linux runner's name no image reference takes ($bad): refused before any ssh"
  grep -q "names a Linux runner's image, unit and volume: lower-case letters and digits" "$T/out"; check "$?" "0" "…saying what it takes"
done
"$CP" "$R" --runner install --dry-run --host node-ci --name lnx1 --labels self-hosted,macOS > "$T/out" 2>&1; check "$?" "2" "Mac labels with no label of its own and --name: refused, as before"
"$CP" "$R" --runner install --dry-run $LX > "$T/out" 2>&1; check "$?" "0" "--runner install --dry-run, a Linux host: the plan"
check "$(test -s "$T/ssh/argv" && echo ssh || echo none)" "none" "…no ssh"
grep -q 'uname -s. (Linux, or refused)' "$T/out"; check "$?" "0" "…the probe's system must say Linux"
grep -q "whether it lacks what a rootless container needs (podman, a user namespace with subordinate uids, a network helper, linger, the user instance: refused, naming each)" "$T/out"; check "$?" "0" "…and what a rootless container needs"
grep -qF "x86_64 https://github.com/actions/runner/releases/download/v2.339.1/actions-runner-linux-x64-2.339.1.tar.gz (142750439 bytes, SHA-256 54f810059f43)" "$T/out"; check "$?" "0" "…the pinned linux-x64 build, its size and digest"
grep -qF "aarch64 https://github.com/actions/runner/releases/download/v2.339.1/actions-runner-linux-arm64-2.339.1.tar.gz (93126792 bytes, SHA-256 e281e58381a0)" "$T/out"; check "$?" "0" "…and linux-arm64's for an aarch64 host"
grep -q "osx-" "$T/out"; check "$?" "1" "…no macOS build in a Linux plan"
grep -qF "build the image localhost/ci-runner-lnx1 from it over docker.io/library/ubuntu@sha256:6a06111c3b0a8600feadb270aec771dc239bf407b25625f93f44ab00e11f4d3c (no sudo in it)" "$T/out"; check "$?" "0" "…the image over the pinned base"
grep -q "config.sh --name lnx1 --labels linux-share in a container of it, the token on its stdin" "$T/out"; check "$?" "0" "…registered with its capabilities, never the host's name, the token on stdin"
grep -q "a rootless container a job (the listener's --once), no host mount, socket or credential, in the login's app.slice at CPUWeight=20 beside the sessions' 100, Nice=10" "$T/out"; check "$?" "0" "…the service: a rootless container a job, below the host's sessions"
grep -q -E 'sudo -n|svc\.sh' "$T/out"; check "$?" "1" "…and no sudo or svc.sh in it"
grep -q "no runs-on variable routed: a Linux runner takes acme/demo's Linux share" "$T/out"; check "$?" "0" "…check.yml's variable never routed to it"
check "$(grep -c 'actions/variables' "$T/gh/calls")" "0" "…nor read"
"$CP" "$R" --runner remove --dry-run $LX > "$T/out" 2>&1; check "$?" "0" "--runner remove --dry-run, a Linux host"
grep -q "stop and remove the unit ci-runner-lnx1.service, config.sh remove in a container of its image, then its volume and image" "$T/out"; check "$?" "0" "…the container's road, not svc.sh's"

DIST="$RH/actions-runners/.dist"; mkdir -p "$DIST"
fakelinux "$T/lxtar"; (cd "$T/lxtar" && tar czf "$DIST/fake-linux.tar.gz" config.sh bin)
LXRUN='{"id":40,"name":"lnx1","os":"Linux","status":"online","busy":false,"labels":[{"name":"self-hosted","type":"read-only"},{"name":"Linux","type":"read-only"},{"name":"X64","type":"read-only"},{"name":"linux-share","type":"custom"}]}'
echo "{\"total_count\":1,\"runners\":[$LXRUN]}" > "$T/gh/runners.json"
cat > "$T/freshlx.py" <<'PY'
import hashlib, importlib.machinery, importlib.util, os, sys
loader = importlib.machinery.SourceFileLoader("cp", sys.argv[1])
spec = importlib.util.spec_from_loader("cp", loader); m = importlib.util.module_from_spec(spec); loader.exec_module(m)
tgz = sys.argv[4]
m.RUNNER_LINUX_X64_URL = "https://example.invalid/fake-linux.tar.gz"
m.RUNNER_LINUX_X64_SIZE = os.path.getsize(tgz)
m.RUNNER_LINUX_X64_SHA256 = hashlib.sha256(open(tgz, "rb").read()).hexdigest()
sys.exit(m.main([sys.argv[2], "--runner", sys.argv[3]] + sys.argv[5:]))
PY
lx() { FAKE_SYSTEM=Linux FAKE_ARCH=x86_64 python3 "$T/freshlx.py" "$CP" "$R" "$1" "$DIST/fake-linux.tar.gz" $LX; }
export RUNNER_RETRY_PAUSE=0   # the entry's pause before a retried container, 30 s in the image: none in the fakes
: > "$T/gh/calls"; rm -rf "$T/ssh/sudo" "$T/ssh/podman" "$T/ssh/config" "$T/ssh/active" "$T/ssh/systemctl" "$T/ssh/runsh" "$T/ssh/img" "$T/ssh/vol"
lx install > "$T/out" 2>&1; check "$?" "0" "a fresh install on a Linux host"
check "$(grep -c 'registration-token' "$T/gh/calls")" "1" "…one registration token minted"
check "$(cat "$T/ssh/envtoken" 2>/dev/null)" "--unattended" "…handed to config.sh in ACTIONS_RUNNER_INPUT_TOKEN, inside the container"
check "$(grep -c "$TOKEN" "$T/out")" "0" "…in none of its output"
check "$(grep -c "$TOKEN" "$T/ssh/argv")" "0" "…nor in ssh's argv"
check "$(grep -c "$TOKEN" "$T/ssh/podman")" "0" "…nor in any podman argv"
check "$(grep -c "$TOKEN" "$UNITS/ci-runner-lnx1.container")" "0" "…nor in the unit"
check "$(grep -c -- "--unattended --replace --disableupdate --url https://github.com/acme/demo --name lnx1 --labels linux-share --work _work" "$T/ssh/config")" "1" "…config.sh: its name, its capabilities as labels, no self-update (the image holds the pin)"
b=$(grep -n '^podman build -q -t ' "$T/ssh/podman" | tail -1 | cut -d: -f1); c=$(grep -n '^podman untag localhost/yard-ci-cache$' "$T/ssh/podman" | cut -d: -f1)
check "$([ -n "$b" ] && [ -n "$c" ] && [ "$b" -lt "$c" ] && echo after)" "after" "…a machine image's baked cache loses its tag once the image is built over it"
b=$(grep -n '^podman build' "$T/ssh/podman" | head -1 | cut -d: -f1); c=$(grep -n ' configure ' "$T/ssh/podman" | head -1 | cut -d: -f1)
check "$([ -n "$b" ] && [ -n "$c" ] && [ "$b" -lt "$c" ] && echo before || echo "b=$b c=$c")" "before" "…the image built before anything is registered"
grep -q 'websockets-15.0.1-py3-none-any.whl' "$T/ssh/img/localhost_ci-runner-lnx1/Containerfile"; check "$?" "0" "…the image carries websockets, which linux-tools.sh's hosted road installs with sudo"
grep -qF "FROM docker.io/library/ubuntu@sha256:6a06111c3b0a8600feadb270aec771dc239bf407b25625f93f44ab00e11f4d3c" "$T/ssh/img/localhost_ci-runner-lnx1/Containerfile"; check "$?" "0" "…over the pinned base"
check "$(cmp -s "$T/ssh/img/localhost_ci-runner-lnx1/runner.tar.gz" "$DIST/fake-linux.tar.gz" && echo same || echo differs)" "same" "…from the tarball verified on the host"
grep -q '^USER runner$' "$T/ssh/img/localhost_ci-runner-lnx1/Containerfile"; check "$?" "0" "…its jobs as an unprivileged user"
# ci-download (2026-11-30): the per-job tools baked at check.yml's and tools.json's pins, where REGATTA_LINUX_CACHE names
PIN="$(grep -Eo '@anthropic-ai/claude-code@[0-9]+(\.[0-9]+)*' "$M/../../.github/workflows/check.yml" | head -1)"
grep -qF "v=\"${PIN##*@}\"; if [ -n \"\$v\" ]" "$T/ssh/img/localhost_ci-runner-lnx1/Containerfile"; check "$?" "0" "…the image bakes the CLI at check.yml's pin (${PIN##*@})"
grep -qF "$(/usr/bin/python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["tools"]["ruff"]["assets"]["linux-x86_64"]["sha256"])' "$M/settings/tools.json")" "$T/ssh/img/localhost_ci-runner-lnx1/Containerfile"; check "$?" "0" "…and ruff at tools.json's sum"
grep -q '^ENV REGATTA_LINUX_CACHE=/opt/regatta-linux$' "$T/ssh/img/localhost_ci-runner-lnx1/Containerfile"; check "$?" "0" "…named to linux-tools.sh by REGATTA_LINUX_CACHE"
check "$(test -f "$T/ssh/img/localhost_ci-runner-lnx1/seed.bundle" && echo there || echo none)" "there" "…and a checkout seed in the context, empty where none was sent"
# check-linux's suite job checks out from the image's seed (ci-download, ci-checkout): the workflow's own step, run
# against a scratch origin, fetches only the PR head and main over a seed behind main, and any failure leaves the
# workspace empty for actions/checkout. .github/workflows/check-linux.yml is private (off the allowlist): the twin
# has none, and says skip.
CL="$M/../../.github/workflows/check-linux.yml"
if [ -f "$CL" ]; then
  K="$T/seedstep"; mkdir -p "$K"
  python3 - "$CL" "$K/step.sh" <<'PY'
import sys
L = open(sys.argv[1], encoding="utf-8").read().splitlines()
i = next(n for n, l in enumerate(L) if l.strip() == "- name: seed the checkout")
r = next(n for n in range(i, len(L)) if L[n].strip() == "run: |")
pad = len(L[r + 1]) - len(L[r + 1].lstrip())
e = next(n for n in range(r + 1, len(L)) if L[n].startswith(" " * (pad - 4) + "- "))
open(sys.argv[2], "w").write("\n".join(l[pad:] for l in L[r + 1:e]) + "\n")
PY
  grep -q 'if: steps.seed.outputs.done != .true.' "$CL"; check "$?" "0" "check-linux's actions/checkout runs only where the seed step did not check out"
  # origin: main three commits on from the seed's, and a PR head off main that no branch of the seed holds
  git init -q --bare -b main "$K/origin.git"; git -C "$K/origin.git" config uploadpack.allowAnySHA1InWant true
  git init -q -b main "$K/src"
  # the suite's global config is empty, and a runner's hostname gives git no address to guess: each commit names its own
  sc() { git -C "$K/src" -c user.name=t -c user.email=t@t commit "$@"; }
  for n in 1 2 3; do echo "$n" > "$K/src/f"; git -C "$K/src" add f; sc -qm "c$n"; done
  git clone -q --bare "$K/src" "$K/seed.git"
  for n in 4 5 6; do echo "$n" > "$K/src/f"; sc -qam "c$n"; done
  git -C "$K/src" checkout -q -b pr; echo pr > "$K/src/g"; git -C "$K/src" add g; sc -qm pr
  git -C "$K/src" push -q "$K/origin.git" main pr
  head="$(git -C "$K/src" rev-parse pr)"; main="$(git -C "$K/src" rev-parse main)"
  git -C "$K/origin.git" update-ref -d refs/heads/pr   # the head reachable by its sha alone, as a PR's is
  seedrun() {  # $1 workspace, $2 head; prints the step's output and its GITHUB_OUTPUT
    mkdir -p "$1"; : > "$1.out"
    mkdir -p "$1.rt"   # the runner's temp folder, where the step's first line copies the interface counters (ci-cache)
    ( cd "$1" && env CI_CHECKOUT_SEED="${SEED:-$K/seed.git}" TOKEN=t HEAD_SHA="$2" URL="file://$K/origin.git" GITHUB_OUTPUT="$1.out" \
        RUNNER_TEMP="$1.rt" \
        bash -e -o pipefail "$K/step.sh" ) > "$1.log" 2>&1; echo "rc=$? $(cat "$1.out")"
  }
  check "$(seedrun "$K/ws" "$head")" "rc=0 done=true" "…the seed step checks the PR head out over a seed behind main"
  check "$(git -C "$K/ws" rev-parse HEAD) $(git -C "$K/ws" rev-parse origin/main)" "$head $main" "…HEAD the head, origin/main origin's main, not the seed's"
  check "$(git -C "$K/ws" for-each-ref refs/heads | wc -l | tr -d ' ') $(git -C "$K/ws" status --porcelain | wc -l | tr -d ' ')" "0 0" "…no local branch left (actions/checkout leaves none), the tree clean"
  check "$(grep -ci authorization "$K/ws/.git/config")" "0" "…and no token written to .git/config"
  # the counters are Linux's /proc/net/dev: a Mac has none, and the step goes on without them
  check "$(test -s "$K/ws.rt/fetch-meter/start" && echo read || echo none)" "$([ -r /proc/net/dev ] && echo read || echo none)" "…and the interface counters read first where the host has them, for the job's download report (ci-cache)"
  check "$(seedrun "$K/bad" 0123456789abcdef0123456789abcdef01234567) $(ls -A "$K/bad" | wc -l | tr -d ' ')" "rc=0  0" "…a head origin lacks: no output, the workspace empty for actions/checkout"
  mkdir -p "$K/full"; : > "$K/full/x"
  check "$(seedrun "$K/full" "$head") $(ls -A "$K/full")" "rc=0  x" "…a workspace not empty: left as it is"
  check "$(SEED="$K/none" seedrun "$K/noseed" "$head")" "rc=0 " "…and no seed: nothing done"
else
  echo "  skip the twin has no check-linux.yml"
fi
grep -v '^#' "$T/ssh/img/localhost_ci-runner-lnx1/Containerfile" | grep -qw sudo; check "$?" "1" "…with no sudo in the image"
check "$(cat "$RH/actions-runners/acme/demo/.runner" 2>/dev/null)" '{"agentName": "lnx1", "gitHubUrl": "https://github.com/acme/demo"}' "…the registration's .runner copied out of the volume to the host"
check "$(ls -A "$T/ssh/vol/ci-runner-lnx1-state" | tr '\n' ' ')" ".credentials .env .runner " "…the registration itself in the state volume"
for want in 'Image=localhost/ci-runner-lnx1' 'Exec=run' 'Volume=ci-runner-lnx1-state:/state:ro' 'DropCapability=ALL' 'NoNewPrivileges=true' 'Restart=always' 'CPUWeight=20' 'Nice=10'; do
  grep -qxF "$want" "$UNITS/ci-runner-lnx1.container"; check "$?" "0" "…the quadlet unit: $want"
done
check "$(grep -c -E '^(Volume|Mount)=' "$UNITS/ci-runner-lnx1.container")" "1" "…no mount but the state volume"
grep -q -i -E 'sock|PublishPort|Network=host|Secret=|Environment=' "$UNITS/ci-runner-lnx1.container"; check "$?" "1" "…no socket, host network, secret or environment"
check "$(grep -c 'start ci-runner-lnx1.service' "$T/ssh/systemctl")" "1" "…started as a user unit"
check "$(cat "$T/ssh/runsh" 2>/dev/null)" "Runner.Listener run --once registered" "…its container takes one job, its registration loaded from the volume"
grep -q 'chown runner:runner /state' "$T/ssh/img/localhost_ci-runner-lnx1/Containerfile"; check "$?" "0" "…the image's /state the runner's, so a fresh volume is too (podman 4.9 copies its owner after :U)"
check "$(grep -c '^pruned' "$T/ssh/prune" 2>/dev/null)" "2" "…dangling images pruned before the build and after it, as rebuild.sh does (one a container still uses goes at a later install)"
grep -q -- '--filter label=ci-provider.runner' "$T/ssh/prune"; check "$?" "0" "…the runner's own alone, by the label the image carries"
grep -qxF 'RestartPreventExitStatus=3' "$UNITS/ci-runner-lnx1.container"; check "$?" "0" "…the unit stops on the entry's exit 3, a runner that can take no job"
check "$(test -e "$T/ssh/sudo" && cat "$T/ssh/sudo" || echo none)" "none" "…and no sudo run"
grep -q "system " "$T/ssh/systemctl"; check "$?" "1" "…nor the system's systemctl"
grep -q 'systemctl status ci-runner-lnx1.service' "$T/out"; check "$?" "0" "…its status from systemd"
grep -q 'runner lnx1 online, labels self-hosted, Linux, X64, linux-share' "$T/out"; check "$?" "0" "…read back online from GitHub, its capabilities among its labels"
grep -q "no runs-on variable routed" "$T/out"; check "$?" "0" "…the Linux share's runs-on left to the pick"
check "$(grep -c 'actions/variables' "$T/gh/calls")" "0" "…no repository variable read or written"
: > "$T/gh/calls"; lx install > "$T/out" 2>&1; check "$?" "0" "a second install on the Linux host"
check "$(grep -c 'token' "$T/gh/calls")" "0" "…no token minted"
check "$(grep -c '^podman build -q -t ' "$T/ssh/podman")" "2" "…the image rebuilt, so a reinstall takes a changed one"
check "$(grep -c ' configure ' "$T/ssh/podman")" "1" "…never registered twice"
check "$(grep -c 'start ci-runner-lnx1.service' "$T/ssh/systemctl")" "1" "…the active unit not started again (its next job takes the new image)"
check "$(grep -cxE 'stop ci-runner-lnx1-rebuild\.(timer|service)' "$T/ssh/systemctl")" "4" "…each of the two installs stopped a weekly rebuild under way before its image is built (its tarball would race the install's)"
: > "$T/gh/calls"; FAKE_SYSTEM=Linux "$CP" "$R" --runner remove --host node-ci --name other1 --labels self-hosted,Linux > "$T/out" 2>&1; check "$?" "2" "remove under a name the host's runner does not have: refused"
grep -q "node-ci holds another runner (.*ci-runner-lnx1.container), not other1: nothing removed" "$T/out"; check "$?" "0" "…naming the runner it holds"
check "$(test -e "$RH/actions-runners/acme/demo/.runner" && echo kept || echo gone)" "kept" "…the real runner's .runner kept"
check "$(grep -c 'remove-token' "$T/gh/calls")" "0" "…and no token minted"
mv "$UNITS/ci-runner-lnx1.container" "$T/unit.keep"
FAKE_SYSTEM=Linux "$CP" "$R" --runner remove --host node-ci --name other1 --labels self-hosted,Linux > "$T/out" 2>&1; check "$?" "0" "…with the real runner's unit file gone, nothing to refuse on: remove goes on"
check "$(test -e "$RH/actions-runners/acme/demo/.runner" && echo kept || echo gone)" "kept" "…and keeps the .runner another name holds (its agentName)"
grep -q "the Linux share: nothing deregistered from here" "$T/out"; check "$?" "0" "…claiming no deregistration"
mv "$T/unit.keep" "$UNITS/ci-runner-lnx1.container"
touch "$T/gh/runners.fail"; : > "$T/gh/calls"; lx install > /dev/null 2>&1
check "$(grep -c 'registration-token' "$T/gh/calls")" "0" "a configured runner, GitHub's list unread: no token, the volume's registration kept"
rm -f "$T/gh/runners.fail"
keep=$(cat "$T/gh/runners.json"); echo '{"total_count":31,"runners":[]}' > "$T/gh/runners.json"; : > "$T/gh/calls"; lx install > /dev/null 2>&1
check "$(grep -c 'registration-token' "$T/gh/calls")" "0" "a configured runner, GitHub's list one page of more: no token (only a whole list says none)"
echo '{"runners":[]}' > "$T/gh/runners.json"; : > "$T/gh/calls"; lx install > /dev/null 2>&1
check "$(grep -c 'registration-token' "$T/gh/calls")" "0" "…nor where the list carries no total_count"
printf '%s\n' "$keep" > "$T/gh/runners.json"
for code in 0 2 134; do
  echo "$code" > "$T/ssh/listener"; rm -f "$T/ssh/active"; : > "$T/ssh/systemctl"; lx install > "$T/out" 2>&1
  [ "$code" = 0 ] && { grep -q "the listener exited 0 within 30 s: a fresh container after a pause" "$T/out"; check "$?" "0" "a listener that exits 0 at once (a revoked credential's Shutting down): paused like a failure"; }
  check "$(grep '^exit' "$T/ssh/systemctl")" "exit 0" "the listener's exit $code (its job done, retryable, a crash): the container ends for a fresh one"
done
for code in 1:"GitHub refused its registration" 5:"a session conflict" 7:"a version GitHub retired: bump ci-provider's Linux pin"; do
  echo "${code%%:*}" > "$T/ssh/listener"; rm -f "$T/ssh/active"; : > "$T/ssh/systemctl"; lx install > "$T/out" 2>&1
  check "$(grep '^exit' "$T/ssh/systemctl")" "exit 3" "the listener's exit ${code%%:*}: exit 3, which stops the unit"
  grep -qF "the listener exited ${code%%:*}, ${code#*:}" "$T/out"; check "$?" "0" "…saying its remedy"
  grep -q "reset-failed ci-runner-lnx1.service" "$T/ssh/systemctl"; check "$?" "0" "…and the next install resets it before its start"
done
# a stop while the listener runs: the entry passes TERM on and exits 0 at once, never into its 30 s pause
E="$T/termrun"; rm -rf "$E"; mkdir -p "$E/root/bin" "$E/state"; echo x > "$E/state/.runner"
printf '#!/bin/sh\ntrap "exit 143" TERM\n: > "%s/live"\ni=0; while [ $i -lt 60 ]; do sleep 1; i=$((i+1)); done\n' "$E" > "$E/root/bin/Runner.Listener"; chmod +x "$E/root/bin/Runner.Listener"
sed -e "s#/runner/actions-runner#$E/root#g" -e "s#/state#$E/state#g" "$T/ssh/img/localhost_ci-runner-lnx1/entry.sh" > "$E/entry"
RUNNER_RETRY_PAUSE=30 sh "$E/entry" run > "$E/out" 2>&1 & epid=$!
n=0; while [ ! -e "$E/live" ] && [ $n -lt 50 ]; do sleep 0.1; n=$((n+1)); done
sleep 0.2; t0=$(date +%s); kill -TERM "$epid"; rc=0; wait "$epid" || rc=$?; t1=$(date +%s)
check "$rc" "0" "a TERM while the listener runs: the entry exits 0"
check "$([ $((t1 - t0)) -le 4 ] && echo prompt || echo "$((t1 - t0)) s")" "prompt" "…within seconds, never into the pause"
grep -q "after a pause" "$E/out"; check "$?" "1" "…and says no pause"
rm -rf "$E"
rm -f "$T/ssh/listener"; lx install > /dev/null 2>&1
FAKE_SYSTEM=Linux "$CP" "$R" --runner status $LX > "$T/out" 2>&1; check "$?" "0" "--runner status on the Linux host"
grep -q 'systemctl status ci-runner-lnx1.service' "$T/out"; check "$?" "0" "…the user unit's status"
mv "$T/ssh/active" "$T/ssh/active.keep"; FAKE_SYSTEM=Linux "$CP" "$R" --runner status $LX > "$T/out" 2>&1; check "$?" "0" "--runner status of a stopped unit: reported, not a failed read"
grep -q "the unit is not active (systemctl status exit 3)" "$T/out"; check "$?" "0" "…saying so"
mv "$T/ssh/active.keep" "$T/ssh/active"
: > "$T/gh/calls"; FAKE_SYSTEM=Darwin "$CP" "$R" --runner remove $LX > "$T/out" 2>&1; check "$?" "2" "remove with Linux labels, the host a Mac: refused"
grep -q "node-ci is Darwin, and the runner's labels name Linux: nothing removed" "$T/out"; check "$?" "0" "…saying both"
check "$(grep -c 'remove-token' "$T/gh/calls")" "0" "…before any token"
: > "$T/gh/calls"; FAKE_SYSTEM=Darwin "$CP" "$R" --runner install $LX > "$T/out" 2>&1; check "$?" "2" "Linux labels, the host a Mac: refused"
grep -q "node-ci is Darwin, and the runner's labels name Linux" "$T/out"; check "$?" "0" "…saying both"
check "$(grep -c 'token' "$T/gh/calls")" "0" "…before any token"
FAKE_SYSTEM=Linux "$CP" "$R" --runner install > "$T/out" 2>&1; check "$?" "2" "Mac labels (the keys'), the host Linux: refused"
grep -q "laptop-ci is Linux, and the runner's labels do not name Linux" "$T/out"; check "$?" "0" "…saying both"
rm -rf "$T/ssh/img/localhost_ci-runner-lnx1"; : > "$T/ssh/stdin"
: > "$T/gh/calls"; FAKE_SYSTEM=Linux "$CP" "$R" --runner remove --host node-ci --name lnx1 > "$T/out" 2>&1; check "$?" "2" "--runner remove with the runner's image gone: refused"
check "$(grep -c 'remove-token' "$T/gh/calls")" "0" "…found by the probe: no token minted"
grep -q "the image localhost/ci-runner-lnx1 is gone: --runner install rebuilds it" "$T/out"; check "$?" "0" "…naming the way back"
check "$(test -e "$RH/actions-runners/acme/demo/.runner" && echo kept || echo gone)" "kept" "…the registration kept"
lx install > "$T/out" 2>&1; check "$?" "0" "…install rebuilds the image, the registration kept"
check "$(grep -c ' configure ' "$T/ssh/podman")" "1" "…still registered once"
check "$(grep -c '^stop ci-runner-lnx1.service$' "$T/ssh/systemctl")" "0" "…the refused remove left the unit running"
check "$(test -e "$UNITS/ci-runner-lnx1.container" && echo kept || echo gone)" "kept" "…and its unit file"
mv "$T/ssh/vol/ci-runner-lnx1-state" "$T/ssh/vol.keep"; : > "$T/gh/calls"
FAKE_SYSTEM=Linux "$CP" "$R" --runner status $LX > "$T/out" 2>&1
grep -q "the state volume ci-runner-lnx1-state holds no registration" "$T/out"; check "$?" "0" "a lost state volume: status says so"
lx install > "$T/out" 2>&1; check "$?" "0" "…and an install registers again"
check "$(grep -c 'registration-token' "$T/gh/calls")" "1" "…a token minted for it, the host's .runner copy not taken for a registration"
check "$(grep -c ' configure ' "$T/ssh/podman")" "2" "…configured a second time"
echo '{"total_count":0,"runners":[]}' > "$T/gh/runners.json"; : > "$T/gh/calls"; : > "$T/ssh/systemctl"; rm -f "$T/ssh/active"
lx install > "$T/out" 2>&1
check "$(grep -c '^stop ci-runner-lnx1.service' "$T/ssh/systemctl")" "1" "…its unit stopped before the registration is replaced, even one is-active reads as down (waiting out RestartSec)"
grep -q "GitHub lists no runner lnx1: registering it again" "$T/out"; check "$?" "0" "a registration GitHub no longer lists (a runner it deleted): registered again"
check "$(grep -c 'registration-token' "$T/gh/calls")" "1" "…a token minted though the volume holds a registration"
check "$(grep -c ' configure ' "$T/ssh/podman")" "3" "…configured again (config.sh --replace)"
: > "$T/ssh/stdin"; : > "$T/ssh/systemctl"; rm -f "$T/ssh/envtoken"; rm -rf "$T/ssh/vol.keep"
FAKE_SYSTEM=Linux "$CP" "$R" --runner remove --host node-ci --name lnx1 > "$T/out" 2>&1; check "$?" "0" "--runner remove on the Linux host, the keys' Mac labels given"
check "$(head -1 "$T/ssh/systemctl")" "stop ci-runner-lnx1.service" "…the user unit stopped"
check "$(test -e "$UNITS/ci-runner-lnx1.container" && echo kept || echo gone)" "gone" "…and its unit file removed"
check "$(cat "$T/ssh/envtoken" 2>/dev/null)" "remove" "…config.sh remove in a container, the token in ACTIONS_RUNNER_INPUT_TOKEN"
check "$(test -e "$RH/actions-runners/acme/demo/.runner" && echo kept || echo gone)" "gone" "…and deregistered"
check "$(test -d "$T/ssh/vol/ci-runner-lnx1-state" && echo kept || echo gone)" "gone" "…its volume removed"
check "$(test -d "$T/ssh/img/localhost_ci-runner-lnx1" && echo kept || echo gone)" "gone" "…and its image"
check "$(grep -c "$TOKEN" "$T/ssh/stdin")" "1" "…the remove token on ssh's stdin"
grep -q "the Linux share: deregistered, no runner carries its lane's labels" "$T/out"; check "$?" "0" "…and says where the share goes, not check.yml's variable (the host's uname -s, not the labels)"
lx install > /dev/null 2>&1; touch "$T/gh/runners.fail"
FAKE_SYSTEM=Linux "$CP" "$R" --runner remove --host node-ci --name lnx1 > "$T/out" 2>&1; check "$?" "0" "remove with GitHub's runner list unread"
grep -q "GitHub's runner list unread (HTTP 403): whether lnx1 is gone is not known here" "$T/out"; check "$?" "0" "…saying so, never that no runner is left"
grep -q "the Linux share: deregistered from here; GitHub's list unread" "$T/out"; check "$?" "0" "…nor that no runner carries the lane's labels"
rm -f "$T/gh/runners.fail"
echo "{\"total_count\":1,\"runners\":[$LXRUN]}" > "$T/gh/runners.json"
lx install > "$T/out" 2>&1; check "$?" "0" "an install again, for the lost volume's case"
mv "$T/ssh/vol/ci-runner-lnx1-state" "$T/vol.keep"
FAKE_SYSTEM=Linux "$CP" "$R" --runner remove --host node-ci --name lnx1 > "$T/out" 2>&1; check "$?" "0" "remove with the state volume lost"
grep -q "the state volume holds no registration: nothing deregistered from here" "$T/out"; check "$?" "0" "…saying nothing was deregistered from the host"
grep -q "GitHub still lists lnx1 (online): gh api -X DELETE repos/acme/demo/actions/runners/40" "$T/out"; check "$?" "0" "…and the DELETE that clears GitHub's record"
grep -q "the Linux share: nothing deregistered from here, so it stays where the pick put it" "$T/out"; check "$?" "0" "…never that the share was deregistered"
echo '{"total_count":0,"runners":[]}' > "$T/gh/runners.json"
check "$(test -e "$RH/actions-runners/acme/demo/.runner" && echo kept || echo gone)" "gone" "…and its own .runner removed (its agentName)"
rm -rf "$T/vol.keep"
mkdir -p "$RH/actions-runners/other/repo"; echo '{"gitHubUrl": "https://github.com/other/repo"}' > "$RH/actions-runners/other/repo/.runner"
: > "$T/gh/calls"; FAKE_SYSTEM=Linux FAKE_ARCH=x86_64 "$CP" "$R" --runner install $LX > "$T/out" 2>&1; check "$?" "2" "another repo's runner on the Linux host: refused"
grep -q "node-ci holds a runner already (.*actions-runners/other/repo): one runner a Linux host" "$T/out"; check "$?" "0" "…naming it"
check "$(grep -c 'registration-token' "$T/gh/calls")" "0" "…nothing minted"
rm -rf "$RH/actions-runners/other"; mkdir -p "$UNITS"; printf 'PodmanArgs=--memory=12g\n' > "$UNITS/ci-runner-lnx9.container"; : > "$T/gh/calls"
FAKE_SYSTEM=Linux FAKE_ARCH=x86_64 "$CP" "$R" --runner install $LX > "$T/out" 2>&1; check "$?" "2" "another runner's unit on the Linux host: refused"
grep -q "node-ci holds a runner already (.*ci-runner-lnx9.container)" "$T/out"; check "$?" "0" "…naming it"
# a dedicated runner host may hold more (wharf/linux-runner-slots, 2026-11-05): the probe passes the count, and
# the probe's `room` lets install past the other-runner check; podman marked missing stops each case right after that check, so no state moves
SLOTS="$(cfg_own wharf/linux-runner-slots)"; echo 'node-ci:2' > "$SLOTS"; cp "$CAPS" "$T/caps.keep"
echo '{"lnx1": ["linux-share"], "lnx1-2": ["linux-share"], "lnx1-3": ["linux-share"]}' > "$CAPS"
"$CP" "$R" --runner install --dry-run $LX --instance 2 > "$T/out" 2>&1; check "$?" "0" "a second instance where linux-runner-slots says 2 (lnx1-2, listed): planned"
"$CP" "$R" --runner install --dry-run $LX --instance 3 > "$T/out" 2>&1; check "$?" "2" "…a third: refused"
grep -q "node-ci:<N>" "$T/out"; check "$?" "0" "…naming the key that would allow it"
touch "$T/ssh/nopodman"; : > "$T/ssh/argv"
FAKE_SYSTEM=Linux FAKE_ARCH=x86_64 "$CP" "$R" --runner install $LX > "$T/out" 2>&1; check "$?" "2" "one other runner's unit under 2 slots: past the other-runner check"
grep -q "holds a runner already" "$T/out"; check "$?" "1" "…never refused for it"
grep -q "lacks what a rootless runner container needs" "$T/out"; check "$?" "0" "…stopped at the next check, the case's missing podman"
grep -q "^CI_RUNNER_SLOTS=2 bash -c " "$T/ssh/argv"; check "$?" "0" "…the count handed to the host's script"
printf 'PodmanArgs=--memory=12g\n' > "$UNITS/ci-runner-lnx8.container"
FAKE_SYSTEM=Linux FAKE_ARCH=x86_64 "$CP" "$R" --runner install $LX > "$T/out" 2>&1; check "$?" "2" "two others under 2 slots: refused"
grep -q "node-ci holds a runner already (.*): 2 runners a host its wharf/linux-runner-slots names" "$T/out"; check "$?" "0" "…naming the count"
rm -f "$UNITS/ci-runner-lnx8.container"; mkdir -p "$RH/actions-runners/other/repo"; echo '{"agentName": "lnx7"}' > "$RH/actions-runners/other/repo/.runner"
FAKE_SYSTEM=Linux FAKE_ARCH=x86_64 "$CP" "$R" --runner install $LX > "$T/out" 2>&1; check "$?" "2" "one unit and another runner's registration under 2 slots: two names, refused"
grep -q "node-ci holds a runner already (.*): 2 runners a host its wharf/linux-runner-slots names" "$T/out"; check "$?" "0" "…each a slot (a lone registration still reserves one)"
echo '{"agentName": "lnx9"}' > "$RH/actions-runners/other/repo/.runner"
FAKE_SYSTEM=Linux FAKE_ARCH=x86_64 "$CP" "$R" --runner install $LX > "$T/out" 2>&1; check "$?" "2" "a unit and the registration of the same name under 2 slots: one runner, past the other-runner check"
grep -q "holds a runner already" "$T/out"; check "$?" "1" "…never refused for it"
grep -q "lacks what a rootless runner container needs" "$T/out"; check "$?" "0" "…stopped at the case's missing podman"
mv "$UNITS/ci-runner-lnx9.container" "$T/lnx9.keep"
FAKE_SYSTEM=Linux FAKE_ARCH=x86_64 "$CP" "$R" --runner install $LX > "$T/out" 2>&1; check "$?" "2" "another repo's registration alone under 2 slots: past the other-runner check"
grep -q "holds a runner already" "$T/out"; check "$?" "1" "…never refused for it"
rm -rf "$RH/actions-runners/other"; mv "$T/lnx9.keep" "$UNITS/ci-runner-lnx9.container"; rm -f "$T/ssh/nopodman"
FAKE_SYSTEM=Linux "$CP" "$R" --runner remove --host node-ci --name other1 --labels self-hosted,Linux > "$T/out" 2>&1; check "$?" "2" "remove under 2 slots, a name the host does not hold: refused"
grep -q "node-ci holds another runner (.*ci-runner-lnx9.container), not other1: nothing removed" "$T/out"; check "$?" "0" "…as with one slot: the slots let only install past"
check "$(test -e "$UNITS/ci-runner-lnx9.container" && echo kept || echo gone)" "kept" "…the unit it holds kept"
# the repo's directory registered under another name: never room for a second name, which would orphan the first
D="$RH/actions-runners/acme/demo"; mkdir -p "$D"; rm -f "$T/demo.keep"; [ ! -e "$D/.runner" ] || mv "$D/.runner" "$T/demo.keep"
echo '{"agentName": "lnx1-3", "gitHubUrl": "https://github.com/acme/demo"}' > "$D/.runner"; printf 'PodmanArgs=--memory=12g\n' > "$UNITS/ci-runner-lnx1-3.container"
cksum "$D/.runner" "$UNITS/ci-runner-lnx1-3.container" > "$T/own.before"; : > "$T/gh/calls"; : > "$T/ssh/systemctl"
FAKE_SYSTEM=Linux FAKE_ARCH=x86_64 "$CP" "$R" --runner install $LX > "$T/out" 2>&1; check "$?" "2" "under 2 slots, the repo's directory registered as lnx1-3: an install as lnx1 refused"
grep -q "node-ci: this repo's runner there is lnx1-3, not lnx1: --runner remove --name lnx1-3 first" "$T/out"; check "$?" "0" "…naming the runner to remove first"
check "$(grep -c 'registration-token' "$T/gh/calls")" "0" "…nothing minted"
cat > "$T/own.py" <<'PY2'
import hashlib, importlib.machinery, importlib.util, os, sys
loader = importlib.machinery.SourceFileLoader("cp", sys.argv[1])
spec = importlib.util.spec_from_loader("cp", loader); m = importlib.util.module_from_spec(spec); loader.exec_module(m)
target = m.Target("node-ci", ("self-hosted", "Linux", "linux-share"), "lnx1", 1)
target.slots = 2
tgz = sys.argv[2]
asset = ("https://example.invalid/fake-linux.tar.gz", os.path.getsize(tgz), hashlib.sha256(open(tgz, "rb").read()).hexdigest())
sys.exit(m.ssh_runner("install", "acme/demo", target, token=os.environ["FAKE_TOKEN"], asset=asset,
                     files=m.linux_files("acme/demo", target.name, m.DEFAULT_LIMITS)))
PY2
FAKE_SYSTEM=Linux FAKE_ARCH=x86_64 python3 "$T/own.py" "$CP" "$DIST/fake-linux.tar.gz" > "$T/out" 2>&1; check "$?" "7" "…and the host's install itself refuses it, without relying on the probe"
grep -q "is runner lnx1-3's: --runner remove --name lnx1-3 first" "$T/out"; check "$?" "0" "…saying whose the directory is"
check "$(cksum "$D/.runner" "$UNITS/ci-runner-lnx1-3.container")" "$(cat "$T/own.before")" "…the directory's registration and the first runner's unit unchanged"
check "$(test -s "$T/ssh/systemctl" && echo changed || echo untouched)" "untouched" "…no service stopped or reloaded"
rm -f "$D/.runner" "$UNITS/ci-runner-lnx1-3.container"; [ ! -e "$T/demo.keep" ] || mv "$T/demo.keep" "$D/.runner"
# a name another repo's runner holds is never room, slots or not: its unit, image and volume are the name's
echo 'node-ci:3' > "$SLOTS"; echo '{"lnx1": ["linux-share"], "lnx9-2": ["linux-share"]}' > "$CAPS"
mv "$UNITS/ci-runner-lnx9.container" "$T/lnx9.keep"; printf 'PodmanArgs=--memory=12g\n' > "$UNITS/ci-runner-lnx9-2.container"; touch "$T/ssh/nopodman"
mkdir -p "$RH/actions-runners/other/repo"; echo '{"agentName": "lnx9-2"}' > "$RH/actions-runners/other/repo/.runner"; : > "$T/gh/calls"
FAKE_SYSTEM=Linux FAKE_ARCH=x86_64 "$CP" "$R" --runner install --host node-ci --name lnx9 --labels self-hosted,Linux --instance 2 > "$T/out" 2>&1; check "$?" "2" "under 3 slots, a name another repo's runner holds: refused"
grep -q "node-ci holds runner name lnx9-2 for another registration: nothing minted" "$T/out"; check "$?" "0" "…naming it"
check "$(grep -c 'registration-token' "$T/gh/calls")" "0" "…nothing minted"
# A directory of this repo's under a different name must not claim the sibling's volume as configured.
OWN="$RH/actions-runners/acme/demo-2"; VOL="$T/ssh/vol/ci-runner-lnx9-2-state"; IMG="$T/ssh/img/localhost_ci-runner-lnx9-2"
mkdir -p "$OWN" "$VOL" "$IMG"
echo '{"agentName": "lnx1-2", "gitHubUrl": "https://github.com/acme/demo"}' > "$OWN/.runner"
echo '{"agentName": "lnx9-2", "gitHubUrl": "https://github.com/other/repo"}' > "$VOL/.runner"
echo 'original unit' > "$UNITS/ci-runner-lnx9-2.container"; echo 'original image' > "$IMG/kept"
rm -f "$T/ssh/nopodman"; before=$(cksum "$OWN/.runner" "$VOL/.runner" "$UNITS/ci-runner-lnx9-2.container" "$IMG/kept")
: > "$T/gh/calls"; : > "$T/ssh/systemctl"
FAKE_SYSTEM=Linux FAKE_ARCH=x86_64 "$CP" "$R" --runner install --host node-ci --name lnx9 --labels self-hosted,Linux --instance 2 > "$T/out" 2>&1; check "$?" "2" "a configured repo installing under a sibling's name: refused"
grep -q "holds runner name lnx9-2 for another registration: nothing minted" "$T/out"; check "$?" "0" "…even though both the repo directory and the named volume hold registrations"
check "$(grep -c 'registration-token' "$T/gh/calls")" "0" "…before any token"
FAKE_SYSTEM=Linux "$CP" "$R" --runner remove --host node-ci --name lnx9 --labels self-hosted,Linux --instance 2 > "$T/out" 2>&1; check "$?" "2" "a configured repo removing a sibling's name: refused"
grep -q "holds runner name lnx9-2 for another registration: nothing removed" "$T/out"; check "$?" "0" "…the same ownership check protects remove"
check "$(grep -c 'remove-token' "$T/gh/calls")" "0" "…before a remove token"
# and --runner seed (ci-cache's build review, round 1): this repo's directory would have built the sibling's image
: > "$T/ssh/scp"
(unset CLAUDE_UNATTENDED REGATTA_UNATTENDED AUTOFINISH_CALLER_UNATTENDED
 FAKE_SYSTEM=Linux "$CP" "$R" --runner seed --host node-ci --name lnx9 --labels self-hosted,Linux --instance 2) > "$T/out" 2>&1
check "$?" "2" "a configured repo seeding a sibling's name: refused"
grep -q "holds runner name lnx9-2 for another registration: nothing sent" "$T/out"; check "$?:$(wc -c < "$T/ssh/scp" | tr -d ' ')" "0:0" "…before any copy"
check "$(cksum "$IMG/kept")" "$(printf '%s\n' "$before" | grep "$IMG/kept")" "…the sibling's image untouched"
# Recheck on the host, too: a name can be claimed after the caller's probe, before its install.
cat > "$T/nameheld.py" <<'PY'
import hashlib, importlib.machinery, importlib.util, os, sys
loader = importlib.machinery.SourceFileLoader("cp", sys.argv[1])
spec = importlib.util.spec_from_loader("cp", loader); m = importlib.util.module_from_spec(spec); loader.exec_module(m)
name, instance, slug = ("lnx1", 1, "other/repo") if len(sys.argv) > 4 else ("lnx9", 2, "acme/demo")
target = m.Target("node-ci", ("self-hosted", "Linux", "linux-share"), name, instance)
target.slots = 3
tgz = sys.argv[2]
asset = ("https://example.invalid/fake-linux.tar.gz", os.path.getsize(tgz), hashlib.sha256(open(tgz, "rb").read()).hexdigest())
sys.exit(m.ssh_runner(sys.argv[3], slug, target, token=os.environ["FAKE_TOKEN"], asset=asset,
                     files=m.linux_files(slug, target.name, m.DEFAULT_LIMITS)))
PY
for verb in install remove; do
  FAKE_SYSTEM=Linux FAKE_ARCH=x86_64 python3 "$T/nameheld.py" "$CP" "$DIST/fake-linux.tar.gz" "$verb" > "$T/out" 2>&1; check "$?" "7" "the host $verb itself refuses the held name, without relying on the probe"
done
check "$(cksum "$OWN/.runner" "$VOL/.runner" "$UNITS/ci-runner-lnx9-2.container" "$IMG/kept")" "$before" "…both registrations, the unit and the image unchanged"
check "$(test -s "$T/ssh/systemctl" && echo changed || echo untouched)" "untouched" "…no service stopped or reloaded"
# A lone unit or volume has no `other` line: the name's refusal must stand alone.
rm -rf "$RH/actions-runners/other" "$VOL" "$IMG"; rm -f "$UNITS/ci-runner-lnx9-2.container"
for held in unit volume; do
  if [ "$held" = unit ]; then printf 'PodmanArgs=--memory=12g\n' > "$UNITS/ci-runner-lnx9-2.container"; else mkdir -p "$VOL"; fi
  : > "$T/gh/calls"
  FAKE_SYSTEM=Linux FAKE_ARCH=x86_64 "$CP" "$R" --runner install --host node-ci --name lnx9 --labels self-hosted,Linux --instance 2 > "$T/out" 2>&1; check "$?" "2" "a held name's $held alone, with no other runner directory: refused"
  grep -q "holds runner name lnx9-2 for another registration: nothing minted" "$T/out"; check "$?" "0" "…the name guard stands without an other-runner line"
  check "$(grep -c 'registration-token' "$T/gh/calls")" "0" "…nothing minted"
  rm -rf "$VOL"; rm -f "$UNITS/ci-runner-lnx9-2.container"
done
rm -rf "$OWN"
rm -rf "$RH/actions-runners/other" "$UNITS/ci-runner-lnx9-2.container" "$T/ssh/nopodman"; mv "$T/lnx9.keep" "$UNITS/ci-runner-lnx9.container"
echo '{"lnx1": ["linux-share"], "lnx1-2": ["linux-share"], "lnx1-3": ["linux-share"]}' > "$CAPS"
rm -f "$SLOTS"
"$CP" "$R" --runner remove --dry-run $LX --instance 2 > "$T/out" 2>&1; check "$?" "0" "remove of instance 2 once the slots line is gone: planned, never refused"
"$CP" "$R" --runner install --dry-run $LX --instance 2 > "$T/out" 2>&1; check "$?" "2" "…while its install is refused"
: > "$T/ssh/argv"
FAKE_SYSTEM=Linux FAKE_ARCH=x86_64 "$CP" "$R" --runner install $LX > /dev/null 2>&1
grep -q "^CI_RUNNER_SLOTS=" "$T/ssh/argv"; check "$?" "1" "no slots line: the probe's command as before"; mv "$T/caps.keep" "$CAPS"
rm -f "$UNITS/ci-runner-lnx9.container"
# A failed first registration owns its partial state. Test retry and remove both before configure succeeds
# and after it writes the volume's registration but copying .runner to the host fails.
PENDING="$RH/actions-runners/acme/demo/.runner-pending"; VOL="$T/ssh/vol/ci-runner-lnx1-state"
OTHER="$T/lx-other"; newrepo "$OTHER"; git -C "$OTHER" remote set-url origin https://github.com/other/repo.git
cp "$CAPS" "$T/caps.partial.keep"; echo '{"lnx1": ["linux-share"], "lnx2": ["linux-share"]}' > "$CAPS"
echo "{\"total_count\":1,\"runners\":[$LXRUN]}" > "$T/gh/runners.json"
for failure in configure copy; do
  for recovery in install remove; do
    touch "$T/ssh/$failure.fail"; : > "$T/gh/calls"; : > "$T/ssh/podman"
    lx install > "$T/out" 2>&1; check "$?" "2" "$failure fails on a first install before $recovery: reported"
    grep -q "fake .*failed" "$T/out"; check "$?" "0" "…reached the injected failure"
    check "$(cat "$PENDING" 2>/dev/null)" "$(printf 'acme/demo\nlnx1')" "…the repo and runner name reserved before registration"
    check "$(test -d "$VOL" && echo exists || echo absent)" "exists" "…the partial volume exists"
    check "$(test -f "$RH/actions-runners/acme/demo/.runner" && echo exists || echo absent)" "absent" "…no .runner copied to the host"
    check "$(test -f "$UNITS/ci-runner-lnx1.container" && echo exists || echo absent)" "absent" "…no unit installed"
    # The reservation protects the name even with slots available, from a different repo or name alike.
    echo 'node-ci:2' > "$SLOTS"; : > "$T/gh/calls"; : > "$T/ssh/systemctl"
    before=$(cksum "$PENDING")
    for verb in install remove; do
      FAKE_SYSTEM=Linux "$CP" "$OTHER" --runner "$verb" $LX > "$T/out" 2>&1; check "$?" "2" "…another repo cannot $verb the pending name"
      grep -q 'holds runner name lnx1 for another registration' "$T/out"; check "$?" "0" "…refused by ownership"
      FAKE_SYSTEM=Linux "$CP" "$R" --runner "$verb" --host node-ci --name lnx2 --labels self-hosted,Linux > "$T/out" 2>&1; check "$?" "2" "…the owning repo cannot $verb under a different name"
      grep -q 'holds runner name lnx2 for another registration' "$T/out"; check "$?" "0" "…the reservation checks the runner name as well as the repo"
      FAKE_SYSTEM=Linux FAKE_ARCH=x86_64 python3 "$T/nameheld.py" "$CP" "$DIST/fake-linux.tar.gz" "$verb" pending > "$T/out" 2>&1; check "$?" "7" "…the host $verb itself refuses another repo's pending name"
    done
    check "$(grep -c -E 'registration-token|remove-token' "$T/gh/calls")" "0" "…neither refusal mints a token"
    check "$(cksum "$PENDING")" "$before" "…the reservation unchanged"
    check "$(test -s "$T/ssh/systemctl" && echo changed || echo untouched)" "untouched" "…no service changed by the refusals"
    # A partial install also occupies the default host's one slot.
    rm -f "$SLOTS"; FAKE_SYSTEM=Linux "$CP" "$OTHER" --runner install --host node-ci --name lnx2 --labels self-hosted,Linux > "$T/out" 2>&1; check "$?" "2" "…a pending registration occupies the default host's one slot"
    grep -q 'holds a runner already' "$T/out"; check "$?" "0" "…another name is refused by capacity"
    echo 'node-ci:2' > "$SLOTS"; printf 'PodmanArgs=--memory=12g\n' > "$UNITS/ci-runner-lnx9.container"
    mkdir -p "$RH/actions-runners/sibling/repo"
    echo '{"agentName": "lnx9", "gitHubUrl": "https://github.com/sibling/repo"}' > "$RH/actions-runners/sibling/repo/.runner"
    FAKE_SYSTEM=Linux "$CP" "$OTHER" --runner install --host node-ci --name lnx2 --labels self-hosted,Linux > "$T/out" 2>&1; check "$?" "2" "…a pending registration and sibling fill two slots"
    grep -q 'holds a runner already' "$T/out"; check "$?" "0" "…the pending directory counted toward the slots limit"
    # A sibling cannot prevent the owner recovering its reserved slot, including remove (which reads no slots key).
    rm -f "$T/ssh/$failure.fail"; : > "$T/gh/calls"; : > "$T/ssh/podman"
    lx "$recovery" > "$T/out" 2>&1; check "$?" "0" "…the owner can $recovery after $failure fails, beside a sibling"
    check "$(test -f "$PENDING" && echo kept || echo gone)" "gone" "…the pending reservation cleared"
    mint=0; [ "$failure:$recovery" = configure:install ] && mint=1
    check "$(grep -c 'registration-token' "$T/gh/calls")" "$mint" "…registration token only for an unfinished configure"
    mint=0; [ "$failure:$recovery" = copy:remove ] && mint=1
    check "$(grep -c 'remove-token' "$T/gh/calls")" "$mint" "…remove token only when the volume holds a registration"
    if [ "$recovery" = install ]; then
      check "$(test -f "$RH/actions-runners/acme/demo/.runner" && test -f "$UNITS/ci-runner-lnx1.container" && echo configured || echo absent)" "configured" "…the retry finishes installing"
      mint=0; [ "$failure" = configure ] && mint=1
      check "$(grep -c ' configure ' "$T/ssh/podman")" "$mint" "…a registration already in the volume is kept"
      lx remove > "$T/out" 2>&1; check "$?" "0" "…the recovered runner removes normally"
    fi
    check "$(test -d "$VOL" && echo kept || echo gone)" "gone" "…the partial volume cleaned up"
    check "$(test -d "$T/ssh/img/localhost_ci-runner-lnx1" && echo kept || echo gone)" "gone" "…its image cleaned up"
    check "$(test -f "$UNITS/ci-runner-lnx9.container" && echo kept || echo gone)" "kept" "…the sibling's unit kept"
    rm -f "$UNITS/ci-runner-lnx9.container" "$SLOTS"
    rm -rf "$RH/actions-runners/sibling"
  done
done
mv "$T/caps.partial.keep" "$CAPS"
for lack in nopodman nouserns nosubuids nosubgids nolinger nousersd; do
  touch "$T/ssh/$lack"; : > "$T/gh/calls"
  FAKE_SYSTEM=Linux FAKE_ARCH=x86_64 "$CP" "$R" --runner install $LX > "$T/out" 2>&1; check "$?" "2" "a Linux host that lacks one thing ($lack): refused"
  check "$(grep -c 'registration-token' "$T/gh/calls")" "0" "…found by the probe: nothing minted"
  rm -f "$T/ssh/$lack"
done
touch "$T/ssh/nosubuids" "$T/ssh/nolinger"; FAKE_SYSTEM=Linux FAKE_ARCH=x86_64 "$CP" "$R" --runner install $LX > "$T/out" 2>&1
# the refusal names runner-user only where it is in the checkout: the public twin, which lacks it until its publish
# review, reads every remedy in full (round 2 of the node-runner-user review)
RU=0; [ -f "$B/runner-user" ] && RU=1
if [ "$RU" = 1 ]; then
  grep -q "node-ci lacks what a rootless runner container needs (subuids, linger), the owner's to give with sudo first: wharf's runner-user gives the login all of it" "$T/out"; check "$?" "0" "…all of them at once, named as the owner's step"
  q=$(python3 -c 'import shlex, sys; print(shlex.quote(sys.argv[1]))' "$(cd "$B" && pwd -P)/runner-user")   # as the refusal quotes it
  grep -qF "scp $q <node>: && ssh -t <node> sudo bash runner-user --node-user <the node's login> --login <node-ci's login> (<node> the node's own login's alias, which has sudo; the key node-ci already logs in with is kept; the runner login is its own, never the node's); nothing minted" "$T/out"; check "$?" "0" "…by runner-user's one line, its path this checkout's"
else
  grep -q "node-ci lacks what a rootless runner container needs, the owner's to give with sudo first: a subordinate uid and gid range for the login" "$T/out"; check "$?" "0" "…each lack named as the owner's step (no runner-user here)"
  grep -q "linger for the login (loginctl enable-linger <login>)" "$T/out"; check "$?" "0" "…all of them at once"
fi
check "$(grep -c 'which it does not give' "$T/out")" "0" "…nothing left over for what the script gives"
touch "$T/ssh/nopodman"; FAKE_SYSTEM=Linux FAKE_ARCH=x86_64 "$CP" "$R" --runner install $LX > "$T/out" 2>&1
if [ "$RU" = 1 ]; then w="needs (podman, "; else w="podman (apt-get install podman)"; fi
grep -qF "$w" "$T/out"; check "$?" "0" "…podman's absence among them"
check "$(test -e "$RH/actions-runners/acme/demo/.runner" && echo configured || echo absent)" "absent" "…nothing configured"
# newuidmap and slirp4netns hidden: what the probe says then depends on this machine's own, so the expectation is read
# from the same fact (a stand-in's absence cannot hide a real one on PATH)
rm -f "$T/ssh/nopodman" "$T/ssh/nosubuids" "$T/ssh/nolinger"
touch "$T/ssh/nouserns"; mv "$T/ssh/rbin/newuidmap" "$T/ssh/rbin/newuidmap.off"; mv "$T/ssh/rbin/slirp4netns" "$T/ssh/rbin/slirp4netns.off"
want=userns; command -v newuidmap > /dev/null 2>&1 || want=uidmap
net=0; command -v slirp4netns > /dev/null 2>&1 || net=1
FAKE_SYSTEM=Linux FAKE_ARCH=x86_64 "$CP" "$R" --runner install $LX > "$T/out" 2>&1
case $want$RU in uidmap1) w="needs (uidmap" ;; uidmap0) w="the uidmap package (newuidmap and newgidmap" ;; *) w="an unprivileged user namespace for podman (Ubuntu's apparmor package ships the profile" ;; esac
grep -qF "$w" "$T/out"; check "$?" "0" "a namespace podman cannot make: named by newuidmap's presence ($want)"
if [ "$RU" = 1 ]; then w="needs (.*network)"; else w="slirp4netns, podman 4.9's rootless network"; fi
check "$(grep -c "$w" "$T/out")" "$net" "…and the network helper's absence named where it is absent"
mv "$T/ssh/rbin/newuidmap.off" "$T/ssh/rbin/newuidmap"; mv "$T/ssh/rbin/slirp4netns.off" "$T/ssh/rbin/slirp4netns"; rm -f "$T/ssh/nouserns"
check "$(test -e "$T/ssh/sudo" && echo ran || echo none)" "none" "no sudo on any Linux road"
cat > "$T/lacks.py" <<'PY'
import importlib.machinery, importlib.util, sys
l = importlib.machinery.SourceFileLoader("cp", sys.argv[1]); s = importlib.util.spec_from_loader("cp", l)
m = importlib.util.module_from_spec(s); l.exec_module(m)
try:
    m.refuse_lacks(m.Probe(False, "x86_64", "Linux", None, ["uidmap", "network", "subuids"]), "node-ci")
except m.Refusal as e:
    print(e)
for lacks in (["userns"], ["userns", "linger"], ["user-systemd"], ["podman", "linger"]):
    try:
        m.refuse_lacks(m.Probe(False, "x86_64", "Linux", None, lacks), "node-ci")
    except m.Refusal as e:
        print(e)
isfile = m.os.path.isfile
m.os.path.isfile = lambda p: False if p.endswith("/runner-user") else isfile(p)   # the twin: no runner-user beside it
try:
    m.refuse_lacks(m.Probe(False, "x86_64", "Linux", None, ["uidmap", "subuids"]), "node-ci")
except m.Refusal as e:
    print("twin: %s" % e)
m.os.path.isfile = isfile
m.refuse_lacks(m.Probe(False, "arm64", "Darwin", None, ["podman"]), "mac")
print("a Mac: nothing")
PY
python3 "$T/lacks.py" "$CP" > "$T/out" 2>&1; check "$?" "0" "each lacks word's remedy, as the owner reads it"
if [ "$RU" = 1 ]; then
  grep -qF "needs (uidmap, network, subuids), the owner's to give with sudo first: wharf's runner-user" "$T/out"; check "$?" "0" "…uidmap's, the network helper's and the ranges', runner-user's to give"
  grep -qF "sudo bash runner-user --node-user" "$T/out"; check "$?" "0" "…with its one line, the copy in the node user's home"
  grep -qF "runner-user gives the login what it can, one line from this Mac" "$T/out"; check "$?" "0" "…with a lack it does not give beside one it does: what it can, the rest named"
  grep -qF "needs (podman, linger), the owner's to give with sudo first: wharf's runner-user gives the login what it can" "$T/out"; check "$?" "0" "…podman missing: what it can, never all of it"
  grep -qF "unread until podman is there: an unprivileged user namespace for podman" "$T/out"; check "$?" "0" "…the user namespace named as unread"
else
  grep -qF "the uidmap package (newuidmap and newgidmap" "$T/out"; check "$?" "0" "…uidmap's (no runner-user here: in full)"
  grep -qF "slirp4netns, podman 4.9's rootless network (apt-get install slirp4netns)" "$T/out"; check "$?" "0" "…the network helper's"
  grep -qF "a subordinate uid and gid range for the login (its lines in /etc/subuid and /etc/subgid)" "$T/out"; check "$?" "0" "…the ranges'"
fi
grep -qF "node-ci lacks what a rootless runner container needs, the owner's to give with sudo first: an unprivileged user namespace for podman" "$T/out"; check "$?" "0" "…a user namespace alone, which it does not give: the remedy in full, no script"
grep -qF "twin: node-ci lacks what a rootless runner container needs, the owner's to give with sudo first: the uidmap package" "$T/out"; check "$?" "0" "…and where runner-user is not in the checkout (the twin), every remedy in full"
grep -qF "node-ci lacks what a rootless runner container needs, the owner's to give with sudo first: the login's systemd user instance" "$T/out"; check "$?" "0" "…the user instance alone, with linger there: in full, as runner-user would not mend it"
grep -qx "a Mac: nothing" "$T/out"; check "$?" "0" "…and a Mac's probe never refused for them"
echo "a Linux runner's berth parts: ubuntu 26.04, the live cap, the weekly rebuild, --runner check (free CI S6)"
rm -rf "$RH/actions-runners/acme" "$UNITS" "$RH/.config/systemd" "$T/ssh/img" "$T/ssh/vol"
rm -f "$T/ssh/active" "$T/ssh/runopts" "$T/ssh/checkargs" "$T/ssh/checkpy" "$T/ssh/checkout" "$T/ssh/checkrc" "$T/ssh/nopodman" \
  "$T/ssh/nosubuids" "$T/ssh/nosubgids" "$T/ssh/nolinger" "$T/ssh/nouserns" "$T/ssh/nousersd" "$T/ssh/listener" \
  "$(cfg_own wharf/ci-runner-limits)"
echo '{"lnx1": ["linux-share"]}' > "$CAPS"
echo "{\"total_count\":1,\"runners\":[$LXRUN]}" > "$T/gh/runners.json"
U2="$RH/.config/systemd/user"; RD="$RH/actions-runners/acme/demo"; CF="$T/ssh/img/localhost_ci-runner-lnx1/Containerfile"
: > "$T/ssh/systemctl"
"$CP" "$R" --runner install --dry-run $LX > "$T/out" 2>&1; check "$?" "0" "the plan, with the berth's parts"
grep -qF "capped at --cpus 3 --memory 12g (wharf/ci-runner-limits, at most the host's cores)" "$T/out"; check "$?" "0" "…the container capped at the live limit's default, 3 cores and 12 GB"
grep -qF "its weekly rebuild, the user timer ci-runner-lnx1-rebuild.timer" "$T/out"; check "$?" "0" "…and rebuilt weekly"
lx install > "$T/out" 2>&1; check "$?" "0" "a fresh install with the berth's parts"
grep -qxF 'PodmanArgs=--cpus=3 --memory=12g --memory-swap=12g' "$UNITS/ci-runner-lnx1.container"; check "$?" "0" "…the unit caps its container: 3 cores, 12 GB, no swap past it"
grep -qF 'FROM docker.io/library/ubuntu@sha256:6a06111c3b0a8600feadb270aec771dc239bf407b25625f93f44ab00e11f4d3c' "$CF"; check "$?" "0" "…the image over ubuntu:26.04's digest, hosted ubuntu-latest's release"
grep -q 'apt-get upgrade -y' "$CF"; check "$?" "0" "…its packages upgraded at every build"
grep -q 'tzdata procps lsof' "$CF"; check "$?" "0" "…procps (ps, pgrep) and lsof (pickup's window probe) among them, which hosted ubuntu ships"
grep -q 'useradd -m -u 1001 -d /runner' "$CF"; check "$?" "0" "…the runner at uid 1001, so an earlier install's volume stays its own"
grep -q 'userdel -r ubuntu' "$CF"; check "$?" "0" "…the base's own login gone, so a job sees no /home"
grep -qxF 'OnCalendar=weekly' "$U2/ci-runner-lnx1-rebuild.timer"; check "$?" "0" "…a weekly user timer"
grep -qxF 'Persistent=true' "$U2/ci-runner-lnx1-rebuild.timer"; check "$?" "0" "…that catches up a week the host was off"
grep -qF "ExecStart=/bin/sh $RD/rebuild.sh ci-runner-lnx1 $DIST/fake-linux.tar.gz $(wc -c < "$DIST/fake-linux.tar.gz" | tr -d ' ') " "$U2/ci-runner-lnx1-rebuild.service"; check "$?" "0" "…its service: rebuild.sh with the pin"
grep -qxF 'CPUWeight=20' "$U2/ci-runner-lnx1-rebuild.service"; check "$?" "0" "…at the runner's weight"
grep -qF 'enable --now ci-runner-lnx1-rebuild.timer' "$T/ssh/systemctl"; check "$?" "0" "…enabled"
check "$(test -x "$RD/rebuild.sh" && echo yes || echo no)" "yes" "…rebuild.sh beside the image's context"
# parsed whole first: its EXIT trap's rm sets the status after a syntax error, so a script that dies at its last line
# still exits 0 (an apostrophe inside ${…} did, ci-cache's merge, 2026-12-02)
sh -n "$RD/rebuild.sh" > "$T/out" 2>&1; check "$?:$(cat "$T/out")" "0:" "…and it parses under sh"
read -r rbsh rbscript rbargs < <(sed -n 's/^ExecStart=//p' "$U2/ci-runner-lnx1-rebuild.service")
rb() { env HOME="$RH" PATH="$T/ssh/rbin:$PATH" sh "$rbscript" $rbargs; }
STAMP="$DIST/rebuilt-fresh"
: > "$T/ssh/podman"; rm -f "$T/ssh/prune" "$STAMP" "$T/ssh/dfree"; rb > "$T/out" 2>&1; check "$?" "0" "the weekly rebuild, run as its timer runs it"
grep -q '^podman build -q --no-cache --target packages image$' "$T/ssh/podman" && grep -q '^podman build -q -t localhost/ci-runner-lnx1 image$' "$T/ssh/podman"; check "$?" "0" "…the same context, no cache"
grep -q -- '--filter label=ci-provider.runner' "$T/ssh/prune" 2>/dev/null; check "$?" "0" "…the runner's old images pruned"
check "$(grep -c . "$T/ssh/prune")" "2" "…before the build (last week's image, so the room is read without it) and after"
check "$(test -e "$RD/image/runner.tar.gz" && echo kept || echo gone)" "gone" "…the tarball's copy gone from the context after"
check "$(cut -d' ' -f3 "$STAMP" 2>/dev/null)" "localhost_ci-runner-lnx1" "…the host's stamp names the image it built (ci-runner-disk)"
# ci-runner-disk (2026-12-21): a host's runners rebuilt each with no cache, each a new 1.7 GB image, and filled the disk
grep -qF 'exec flock "$(dirname "${2:-$0}")/rebuild.lock" /bin/sh "$0" "$@"' "$RD/rebuild.sh"; check "$?" "0" "rebuild.sh holds the host's lock, the tarball's folder, every runner's"
: > "$T/ssh/podman"; rb > "$T/out" 2>&1; check "$?" "0" "a second rebuild within the week, the same inputs"
check "$(grep -c '^podman build' "$T/ssh/podman")" "0" "…builds nothing"
grep -qxF 'podman tag localhost_ci-runner-lnx1 localhost/ci-runner-lnx1' "$T/ssh/podman"; check "$?" "0" "…it takes the week's image by tag"
grep -q 'this week.s image, by tag' "$T/out"; check "$?" "0" "…saying so"
GEN=$(cut -d' ' -f1 "$STAMP"); WEEK=$(date +%G-%V)
check "${GEN%%.*}" "$WEEK" "…the stamp's generation begins with the ISO week"
check "$(grep -cxF "LABEL ci-provider.runner=true ci-provider.fresh=$GEN" "$CF")" "1" "…and the image's first LABEL names it, before apt's layer"
# a second runner of the host with the same inputs, and a third with others (another repo's, an older tool pin)
rbn() { local d="$RH/actions-runners/acme/$1" n=$2; shift 2; set -- $rbargs "$@"; shift
  env HOME="$RH" PATH="$T/ssh/rbin:$PATH" sh "$d/rebuild.sh" "$n" "$@"; }
for n in same other; do mkdir -p "$RH/actions-runners/acme/$n"; cp -R "$RD/image" "$RD/rebuild.sh" "$RH/actions-runners/acme/$n/"; done
echo '# another tool pin' >> "$RH/actions-runners/acme/other/image/Containerfile"
: > "$T/ssh/podman"; rbn same ci-runner-lnx2 > "$T/out" 2>&1; check "$?" "0" "a second runner's rebuild that week, the same inputs"
check "$(grep -c '^podman build' "$T/ssh/podman"):$(grep -cxF 'podman tag localhost_ci-runner-lnx1 localhost/ci-runner-lnx2' "$T/ssh/podman")" "0:1" "…it takes the first one's image by tag, nothing built"
: > "$T/ssh/podman"; rbn other ci-runner-lnx3 > "$T/out" 2>&1; check "$?" "0" "a third's, from other inputs"
check "$(grep -c -- '--no-cache' "$T/ssh/podman"):$(grep -c '^podman build -q -t localhost/ci-runner-lnx3 image$' "$T/ssh/podman")" "0:1" "…builds over the cache, never a second image of its own"
check "$(grep -cxF "LABEL ci-provider.runner=true ci-provider.fresh=$GEN" "$T/ssh/img/localhost_ci-runner-lnx3/Containerfile")" "1" "…under this week's generation, so over this week's apt layer and never its own old one"
grep -q 'this host built without cache this week, from other inputs' "$T/out"; check "$?" "0" "…saying so"
check "$(cat "$STAMP" | cut -d' ' -f1)" "$GEN" "…the stamp as it was"
rm -rf "$RH/actions-runners/acme/same" "$RH/actions-runners/acme/other"
sed 's/ [^ ]*$/ gone/' "$STAMP" > "$T/stamp.gone"; cp "$T/stamp.gone" "$STAMP"; : > "$T/ssh/podman"; rb > "$T/out" 2>&1; check "$?" "0" "a stamp whose image is gone from the store"
check "$(grep -c '^podman tag' "$T/ssh/podman"):$(grep -c '^podman build -q -t localhost/ci-runner-lnx1 image$' "$T/ssh/podman")" "0:1" "…builds over the cache"
# last week's stamp is days old or a day old: the ISO week decides, never an age (a VM that caught up on a Wednesday)
echo "2020-01.5 stale gone" > "$STAMP"; echo 100 > "$T/ssh/dfree"; : > "$T/ssh/podman"; rb > "$T/out" 2>&1; check "$?" "0" "another week's stamp, but no room on the disk"
check "$(grep -c -- '--no-cache' "$T/ssh/podman"):$(grep -c '^podman build -q -t localhost/ci-runner-lnx1 image$' "$T/ssh/podman")" "0:1" "…builds over the cache"
grep -q 'no room to build without cache: 0 MB free, 1028 MB wanted' "$T/out"; check "$?" "0" "…naming the room it had and wanted (the 1 MB layer four times and the jobs' reserve, never the base's 3 GB)"
check "$(cat "$STAMP")" "2020-01.5 stale gone" "…the stamp left for a later timer"
touch -t 202001010000 "$STAMP"; : > "$T/ssh/podman"; rb > "$T/out" 2>&1; check "$?" "1" "no room for over 14 days: the unit fails"
check "$(grep -c '^podman build -q -t localhost/ci-runner-lnx1 image$' "$T/ssh/podman"):$(grep -c 'no build without cache here for over 14 days' "$T/out")" "1:1" "…the image still built over the cache, and the reason said"
check "$(test -s "$DIST/rebuild-since" && echo yes || echo no)" "yes" "the install dated the host's wait for its first build without cache"
rm -f "$STAMP"; rb > "$T/out" 2>&1; check "$?" "0" "no stamp and no room, just installed"
touch -t 202001010000 "$DIST/rebuild-since"; rb > "$T/out" 2>&1; check "$?" "1" "…and over 14 days after the first install: failed too"
lx install > "$T/out" 2>&1; check "$?" "0" "…a reinstall"
rb > "$T/out" 2>&1; check "$?" "1" "…which does not start the count again"
FAKE_SYSTEM=Linux "$CP" "$R" --runner check $LX > "$T/out" 2>&1; check "$?" "2" "…and --runner check fails with it"
grep -q "^FAIL this host had a build without cache within 14 days: none since .*rebuild-since was written" "$T/out"; check "$?" "0" "…naming the marker"
grep -qF "or the host had no build without cache within 14 days (its rebuild's journal says why)" "$T/out"; check "$?" "0" "…its refusal naming the host's build, never this runner's image"
rm -f "$DIST/rebuild-since"; rb > "$T/out" 2>&1; check "$?:$(test -s "$DIST/rebuild-since" && echo yes)" "0:yes" "a host with neither: the count starts at that rebuild"
FAKE_SYSTEM=Linux "$CP" "$R" --runner check $LX > "$T/out" 2>&1; check "$?" "0" "--runner check while it waits for its first one"
grep -qx "ok   no build without cache on record yet, waiting since $(date +%F)" "$T/out"; check "$?" "0" "…saying so, never that the image had one"
# --runner check's no-seed remedy: rebuild-wanted, and the stamp kept, so a host with no room keeps its generation
echo "$WEEK.5 stale gone" > "$STAMP"; touch "$DIST/rebuild-wanted"; : > "$T/ssh/podman"; rb > "$T/out" 2>&1; check "$?" "0" "a build without cache asked for in a week that had one, but no room"
check "$(grep -c -- '--no-cache' "$T/ssh/podman"):$(grep -cxF "LABEL ci-provider.runner=true ci-provider.fresh=$WEEK.5" "$CF"):$(test -e "$DIST/rebuild-wanted" && echo kept):$(cat "$STAMP")" "0:1:kept:$WEEK.5 stale gone" "…over the cache, under the stamp's generation, the stamp and the request kept for a later timer"
rm -f "$T/ssh/dfree"; : > "$T/ssh/podman"; rb > "$T/out" 2>&1; check "$?" "0" "…and with room"
check "$(grep -c -- '--no-cache' "$T/ssh/podman"):$(test -e "$DIST/rebuild-wanted" && echo kept || echo gone)" "1:gone" "…it builds without cache, and the request goes"
echo "2020-01.5 stale gone" > "$STAMP"
echo 734003200 > "$T/ssh/layerbytes"; echo 1052672 > "$T/ssh/dfree"; : > "$T/ssh/podman"; rb > "$T/out" 2>&1; check "$?" "0" "room for the largest layer once and the reserve, but not for committing it"
check "$(grep -c -- '--no-cache' "$T/ssh/podman"):$(grep -c 'no room to build without cache: 1028 MB free, 3964 MB wanted' "$T/out")" "0:1" "…builds over the cache, the layer's four copies counted, and a twentieth"
rm -f "$T/ssh/layerbytes"
echo 1052672 > "$T/ssh/dfree"; : > "$T/ssh/podman"; rb > "$T/out" 2>&1; check "$?" "0" "another week's stamp written today, and room for its largest layer's copies and the reserve"
grep -q '^podman build -q --no-cache --target packages image$' "$T/ssh/podman" && grep -q '^podman build -q -t localhost/ci-runner-lnx1 image$' "$T/ssh/podman"; check "$?" "0" "…builds without cache"
check "$(cut -d. -f1 "$STAMP")" "$WEEK" "…and stamps this week"
# a build cut midway can leave an image record every prune fails on: the build still runs
echo "2020-01.5 stale gone" > "$STAMP"; touch "$T/ssh/prunefail"; : > "$T/ssh/podman"; rb > "$T/out" 2>&1; check "$?" "0" "the prune before the build fails"
check "$(test -e "$T/ssh/prunefail" && echo unmet):$(grep -c '^podman build -q --no-cache --target packages image$' "$T/ssh/podman"):$(cut -d. -f1 "$STAMP")" ":1:$WEEK" "…and the image is built and stamped all the same"
grep -q 'the prune before the build failed: building without it' "$T/out"; check "$?" "0" "…saying so"
rm -f "$T/ssh/dfree"
echo "the rebuild's peak: a stage a build, inputs bound, what a cut build held given back (runner-image-shrink, 2026-12-28)"
STAGES=$(sed -n 's/^FROM .* AS \([a-z0-9-]*\)$/\1/p' "$CF" | tr '\n' ' ')
check "$STAGES" "packages tools cli runner-node24 runner-node20 runner-alpine24 runner-alpine20 runner-rest runner-deps locks seed " "the image is a chain of stages"
check "$(awk '/^FROM / { want = "FROM " prev " AS "; if (n++ && index($0, want) != 1 && $0 != "FROM " prev) print; prev = $4 }' "$CF")" "" "…each over the one before it"
echo "2020-01.5 stale gone" > "$STAMP"; : > "$T/ssh/podman"; rm -f "$T/ssh/buildtmp"; rb > "$T/out" 2>&1; check "$?" "0" "a build without cache"
check "$(sed -n 's/^podman build -q .*--target \([^ ]*\) image$/\1/p' "$T/ssh/podman" | tr '\n' ' ')" "$STAGES" "…builds each stage by a build of its own, in order"
check "$(grep -c -- '--no-cache' "$T/ssh/podman"):$(grep -c '^podman build' "$T/ssh/podman"):$(grep '^podman build' "$T/ssh/podman" | tail -1)" "1:$(($(echo "$STAGES" | wc -w) + 1)):podman build -q -t localhost/ci-runner-lnx1 image" "…the first alone without cache, the tagged image last"
check "$(sort -u "$T/ssh/buildtmp"):$(test -e "$DIST/build-tmp" && echo kept || echo gone)" "$(cd "$DIST" && pwd)/build-tmp:gone" "…their temp in a folder of the script's own, gone after"
check "$(grep -cE '^COPY (runner|seed|locks)' "$CF")" "0" "no input is copied into a layer"
check "$(grep -cxF "LABEL ci-provider.input.runner=$(echo $rbargs | cut -d' ' -f4)" "$CF"):$(grep -cE '^LABEL ci-provider[.]input[.](locks|seed)=[0-9a-f]{64}$' "$CF")" "1:2" "…each named by its digest before the RUN that binds it, as podman's cache reads no bound file"
# a release without one of the four folders: tar given an empty list unpacks everything, 652 MB in that one layer
PT="$T/parts"; mkdir -p "$PT/out" "$PT/src/bin"; for f in node24 node24_alpine node20_alpine; do mkdir -p "$PT/src/externals/$f"; echo "$f" > "$PT/src/externals/$f/node"; done
echo listener > "$PT/src/bin/listener"; (cd "$PT/src" && tar czf "$PT/r.tgz" .)
part() {   # the stage's own RUN line on the case's tarball and folder, its chown left out; prints every file there after it
  awk -v s="$1" '/^FROM / { on = ($4 == s); next } on && !/^LABEL/ { sub(/^RUN --mount=[^ ]* /, ""); print }' "$CF" |
    sed -e "s#/mnt/runner.tar.gz#$PT/r.tgz#g" -e "s#d=/runner/actions-runner#d=$PT/out#" -e 's/-exec chown -h runner:runner/-exec true/' > "$PT/$1.sh"
  sh "$PT/$1.sh" || echo "exit $?"; (cd "$PT/out" && find . -type f | LC_ALL=C sort | tr '\n' ' ')
}
check "$(part runner-node24)" "./externals/node24/node " "a runner layer unpacks its own folder alone"
check "$(part runner-node20)" "./externals/node24/node " "…and nothing where the release has no such folder"
check "$(part runner-alpine24)$(part runner-alpine20 | wc -w | tr -d ' ')" "./externals/node24/node ./externals/node24_alpine/node 3" "…the ones after it still theirs"
if tar --version 2>/dev/null | grep GNU >/dev/null; then   # --skip-old-files, as the image's tar
  check "$(part runner-rest)" "./bin/listener ./externals/node20_alpine/node ./externals/node24/node ./externals/node24_alpine/node " "…and the last layer whatever is not there yet"
fi
KEEP=$(cat "$T/ssh/img/localhost_ci-runner-lnx1/Containerfile" | cksum)
for f in cli last; do
  echo "2020-01.5 stale gone" > "$STAMP"; echo "$f" > "$T/ssh/buildfail"; : > "$T/ssh/prune"; rm -rf "$T/ssh/removed" "$DIST/build-tmp"
  printf '%s\n' 'c1 Storage ci-runner-lnx1-working-container ours1' 'c2 Storage theirs-working-container theirs' 'c3 Up 3 minutes ci-runner-lnx1 ours2' \
    'c4 Created ci-runner-lnx2 ours3' 'c5 Storage ci-runner-lnx3 ours4' > "$T/ssh/external"
  rb > "$T/out" 2>&1; rc=$?; check "$([ "$rc" != 0 ] && echo failed)" "failed" "a build that fails at $f: the unit fails"
  check "$(cksum < "$T/ssh/img/localhost_ci-runner-lnx1/Containerfile"):$(cat "$STAMP")" "$KEEP:2020-01.5 stale gone" "…the runner keeps the image it has, and the stamp stays"
  check "$(cat "$T/ssh/removed" 2>/dev/null):$(grep -c . "$T/ssh/prune")" "c1:2" "…its build container and layers go at once, never another image's, a stopped one, or a runner's, one just starting included"
  check "$(ls "$RD/image" | tr '\n' ' '):$(ls "$DIST/build-tmp" 2>&1 | wc -l | tr -d ' ')" "Containerfile entry.sh :0" "…with its temp and the context's inputs, the folder left empty as the mark"
done
rm -f "$T/ssh/buildfail" "$T/ssh/removed"; rmdir "$DIST/build-tmp"
rb > "$T/out" 2>&1; check "$?:$(test -e "$T/ssh/removed" && echo swept)" "0:" "with nothing left behind, a rebuild removes no container"
mkdir -p "$DIST/build-tmp/storage1"; echo "2020-01.5 stale gone" > "$STAMP"
rb > "$T/out" 2>&1; check "$?:$(cat "$T/ssh/removed" 2>/dev/null):$(test -e "$DIST/build-tmp" && echo kept || echo gone)" "0:c1:gone" "a build a stopped VM cut: the next one clears its container and temp first"
for f in psfail rmfail labelfail; do
  mkdir -p "$DIST/build-tmp/storage1"; touch "$T/ssh/$f"; echo "2020-01.5 stale gone" > "$STAMP"
  rb > "$T/out" 2>&1; check "$?:$(test -d "$DIST/build-tmp" && ls "$DIST/build-tmp" | wc -l | tr -d ' ')" "0:0" "$f: the rebuild goes on, and the empty folder stays as the mark"
  grep -q 'what a cut build left here is not all gone: the next rebuild tries again' "$T/out"; check "$?" "0" "…saying so"
  rm -f "$T/ssh/$f" "$T/ssh/removed"; rb > "$T/out" 2>&1; check "$?:$(cat "$T/ssh/removed" 2>/dev/null):$(test -e "$DIST/build-tmp" && echo kept || echo gone)" "0:c1:gone" "…and the next one clears it"
done
rm -f "$T/ssh/removed"; echo cli > "$T/ssh/buildfail"; touch "$T/ssh/stopagain"; echo "2020-01.5 stale gone" > "$STAMP"
rb > "$T/out" 2>&1; rc=$?; check "$([ "$rc" != 0 ] && echo failed):$(cat "$T/ssh/removed" 2>/dev/null):$(test -e "$DIST/build-tmp" && echo kept || echo gone)" "failed:c1:kept" "a second signal while it clears up cuts nothing short"
rm -f "$T/ssh/stopagain" "$T/ssh/removed"; touch "$T/ssh/psstopped"
rb > "$T/out" 2>&1; rc=$?; check "$([ "$rc" != 0 ] && echo failed):$(test -e "$T/ssh/removed" && echo swept):$(test -e "$DIST/build-tmp" && echo kept || echo gone)" "failed::kept" "a stop that ends podman's own list at exit 0: the mark stays"
rm -f "$T/ssh/psstopped" "$T/ssh/buildfail"; echo "2020-01.5 stale gone" > "$STAMP"
rb > "$T/out" 2>&1; check "$?:$(cat "$T/ssh/removed" 2>/dev/null):$(test -e "$DIST/build-tmp" && echo kept || echo gone)" "0:c1:gone" "…and the next rebuild clears what it left"
rm -f "$T/ssh/external" "$T/ssh/removed"; echo "2020-01.5 stale gone" > "$STAMP"
rb > "$T/out" 2>&1; check "$?:$(cut -d. -f1 "$STAMP")" "0:$WEEK" "…and the next rebuild builds without cache and stamps the week"
if command -v flock > /dev/null 2>&1; then
  # the host's lock held elsewhere: the rebuild calls no podman until it is let go
  : > "$T/ssh/podman"; rm -f "$T/held" "$T/letgo"
  flock "$DIST/rebuild.lock" sh -c 'touch "$1"; i=0; while [ ! -e "$2" ] && [ $i -lt 300 ]; do sleep 0.1; i=$((i + 1)); done' sh "$T/held" "$T/letgo" & lockpid=$!
  i=0; while [ ! -e "$T/held" ] && [ $i -lt 100 ]; do sleep 0.1; i=$((i + 1)); done
  rb > "$T/out" 2>&1 & rbpid=$!
  sleep 1; check "$(grep -c . "$T/ssh/podman")" "0" "a rebuild beside another runner's waits for the host's lock"
  touch "$T/letgo"; wait "$lockpid"; wait "$rbpid"; check "$?:$(grep -c '^podman tag' "$T/ssh/podman")" "0:1" "…and runs once it is let go"
else echo "--   no flock here: the host's rebuild lock is not exercised"; fi
grep -qxF 'ExecStartPre=-flock -n %h/actions-runners/.dist/rebuild.lock podman image prune -f --filter label=ci-provider.runner' "$UNITS/ci-runner-lnx1.container"; check "$?" "0" "the unit prunes an image no runner holds at each start, never beside a build"
cp "$DIST/fake-linux.tar.gz" "$T/tgz.keep"; printf x >> "$DIST/fake-linux.tar.gz"
: > "$T/ssh/podman"; rb > "$T/out" 2>&1; check "$?" "1" "a kept tarball that is not the pinned one: no rebuild"
grep -q "is not the pinned build: --runner install fetches it again" "$T/out"; check "$?" "0" "…saying what to do"
check "$(grep -c '^podman build' "$T/ssh/podman")" "0" "…and nothing built"
cp "$T/tgz.keep" "$DIST/fake-linux.tar.gz"

echo "ci-cache (2026-12-02): the lockfiles' npm cache, one seed a host, --runner seed"
SEEDS="$DIST/seed/acme/demo"
grep -q '^RUN --mount=type=bind,source=locks.tar,target=/mnt/locks.tar ' "$CF"; check "$?" "0" "the image binds the lockfiles' tar"
grep -qF 'npm ci --ignore-scripts --no-audit --no-fund --cache "$c"' "$CF"; check "$?" "0" "…and fills an npm cache from each lockfile, no install script run"
grep -q '^ENV NPM_CONFIG_CACHE=/opt/regatta-linux/npm-cache$' "$CF"; check "$?" "0" "…named to every job's npm by NPM_CONFIG_CACHE"
check "$([ "$(grep -n 'source=locks.tar' "$CF" | cut -d: -f1)" -lt "$(grep -n 'source=seed.bundle' "$CF" | cut -d: -f1)" ] && echo before)" "before" "…before the seed, so a new seed rebuilds the seed's layer alone"
check "$(test -f "$T/ssh/img/localhost_ci-runner-lnx1/locks.tar" && echo there || echo none)" "there" "…an empty tar in the context where none was sent"
grep -qF " $SEEDS' " "$U2/ci-runner-lnx1-rebuild.service" || grep -qF " $SEEDS" "$U2/ci-runner-lnx1-rebuild.service"; check "$?" "0" "the weekly rebuild is given the host's seed folder"
# origin/main with a lockfile: its package.json beside it; one inside a node_modules and one with no package.json are left out
mkdir -p "$R/ext/node_modules/dep" "$R/lone"
echo '{"name":"ext"}' > "$R/ext/package.json"; echo '{"lockfileVersion":3}' > "$R/ext/package-lock.json"
echo '{}' > "$R/ext/node_modules/dep/package.json"; echo '{}' > "$R/ext/node_modules/dep/package-lock.json"; echo '{}' > "$R/lone/package-lock.json"
git -C "$R" add -A -f && git -C "$R" -c user.name=t -c user.email=t@t commit -qm locks && git -C "$R" update-ref refs/remotes/origin/main HEAD
TIP=$(git -C "$R" rev-parse HEAD)
touch "$T/gh/seed.ok"; : > "$T/ssh/scp"; : > "$T/ssh/podman"; : > "$T/ssh/systemctl"; : > "$T/gh/calls"; : > "$T/ssh/argv"
(unset REGATTA_UNATTENDED AUTOFINISH_CALLER_UNATTENDED; export CLAUDE_UNATTENDED=1; lx seed > "$T/out" 2>&1); check "$?" "2" "--runner seed from an unattended run: refused (a live write to the host)"
grep -q "an unattended caller is refused it (CLAUDE_UNATTENDED=1); --dry-run says what it would do" "$T/out"; check "$?" "0" "…saying who, and the dry run"
check "$(wc -c < "$T/ssh/argv" | tr -d ' '):$(wc -c < "$T/ssh/scp" | tr -d ' ')" "0:0" "…before any ssh or copy"
# the cases below are a person's calls: the markers a dispatched run of this suite carries are dropped for them
lxseed() { (unset CLAUDE_UNATTENDED REGATTA_UNATTENDED AUTOFINISH_CALLER_UNATTENDED; "$@"); }
lxseed lx seed > "$T/out" 2>&1; rc=$?; check "$rc" "0" "--runner seed on an installed Linux runner"; [ "$rc" = 0 ] || tail -20 "$T/out" | sed 's/^/    | /'
check "$(cat "$SEEDS/seed.tip" 2>/dev/null)" "$TIP" "…the host's seed folder names origin/main's tip"
check "$(git bundle list-heads "$SEEDS/seed.bundle" 2>/dev/null | cut -d' ' -f1)" "$TIP" "…beside its bundle"
check "$(tar -tf "$SEEDS/locks.tar" 2>/dev/null | tr '\n' ' ')" "ext/package.json ext/package-lock.json " "…and the lockfiles' tar: the lockfile with its package.json, none from a node_modules, none alone"
check "$(ls "$SEEDS" | tr '\n' ' ')" "locks.tar seed.bundle seed.tip " "…nothing left aside"
grep -q '^podman build -q -t localhost/ci-runner-lnx1 image$' "$T/ssh/podman"; check "$?" "0" "…the image built again with the build's cache"
check "$(grep -c -- '--no-cache' "$T/ssh/podman")" "0" "…never the weekly rebuild's no cache"
check "$(cmp -s "$T/ssh/img/localhost_ci-runner-lnx1/seed.bundle" "$SEEDS/seed.bundle" && echo same || echo differs)" "same" "…from the folder's seed"
check "$(cmp -s "$T/ssh/img/localhost_ci-runner-lnx1/locks.tar" "$SEEDS/locks.tar" && echo same || echo differs)" "same" "…and its lockfiles"
check "$(ls "$RD/image" | tr '\n' ' ')" "Containerfile entry.sh " "…the context left with neither copy"
check "$(grep -c 'token' "$T/gh/calls")" "0" "…nothing minted"
check "$(grep -c '^stop \|^start ' "$T/ssh/systemctl")" "0" "…and no unit touched: the job after the next takes the image"
grep -qF "the checkout seed: origin/main at ${TIP:0:8}, 0 MB, sent" "$T/out"; check "$?" "0" "…the seed's commit said"
grep -qF "the lockfiles: 1 package-lock.json on origin/main, sent for the image's npm cache" "$T/out"; check "$?" "0" "…and the lockfiles counted"
grep -qF "rebuilt localhost/ci-runner-lnx1 (the build's cache kept): the job after the next takes it" "$T/out"; check "$?" "0" "…and when a job takes it"
cp "$SEEDS/locks.tar" "$T/locks.1"; : > "$T/ssh/scp"
lxseed lx seed > "$T/out" 2>&1; check "$?" "0" "--runner seed again, origin/main where it was"
check "$(grep -c 'seed.bundle' "$T/ssh/scp")" "0" "…no bundle sent: the host holds origin/main's tip (ten runners a host, one copy)"
grep -qF "the host holds origin/main at ${TIP:0:8} already, no bundle sent" "$T/out"; check "$?" "0" "…said"
check "$(grep -c 'locks.tar' "$T/ssh/scp")" "1" "…the lockfiles sent all the same"
check "$(cmp -s "$SEEDS/locks.tar" "$T/locks.1" && echo same || echo differs)" "same" "…byte for byte the tar sent before, so the image's npm layer stays cached"
git -C "$R" -c user.name=t -c user.email=t@t commit -q --allow-empty -m later && git -C "$R" update-ref refs/remotes/origin/main HEAD
TIP2=$(git -C "$R" rev-parse HEAD); touch "$T/ssh/scp.fail"; : > "$T/ssh/podman"
lxseed lx seed > "$T/out" 2>&1; check "$?" "2" "a copy to the host that fails: refused"
grep -q "the checkout seed was not sent (scp -q -o" "$T/out" && grep -q "the seed was not sent (above): the image is as it was" "$T/out"; check "$?" "0" "…saying so"
check "$(cat "$SEEDS/seed.tip"):$(ls "$SEEDS" | grep -c '\.new')" "$TIP:0" "…the host's seed as it was, no part left aside"
check "$(grep -c '^podman build' "$T/ssh/podman")" "0" "…and nothing built"
rm -f "$T/ssh/scp.fail"
# the seed's rebuild takes the runner's pin from its weekly unit, never this tool's (the build review, round 1): with
# this tool's pin moved past the install's (another tarball), it builds from the unit's and fetches nothing
printf 'a newer runner\n' > "$T/newer.tar.gz"; cp "$U2/ci-runner-lnx1-rebuild.service" "$T/unit.keep"
(unset CLAUDE_UNATTENDED REGATTA_UNATTENDED AUTOFINISH_CALLER_UNATTENDED
 FAKE_SYSTEM=Linux FAKE_ARCH=x86_64 python3 "$T/freshlx.py" "$CP" "$R" seed "$T/newer.tar.gz" $LX) > "$T/out" 2>&1; rc=$?
check "$rc:$(cat "$SEEDS/seed.tip")" "0:$TIP2" "--runner seed with this tool's pin past the install's: built, the new seed in the folder"
check "$(grep -c '^podman build -q -t localhost/ci-runner-lnx1 image$' "$T/ssh/podman")" "1" "…with the build's cache"
check "$(cmp -s "$T/ssh/img/localhost_ci-runner-lnx1/runner.tar.gz" "$DIST/fake-linux.tar.gz" && echo same || echo differs)" "same" "…from the tarball the install pinned"
printf '[Service]\n' > "$U2/ci-runner-lnx1-rebuild.service"; : > "$T/ssh/podman"
lxseed lx seed > "$T/out" 2>&1; check "$?" "2" "a runner with no weekly unit to read its pin from: refused"
grep -q "no weekly rebuild unit of ci-runner-lnx1 to read its pin from: --runner install first" "$T/out"; check "$?:$(grep -c '^podman build' "$T/ssh/podman")" "0:0" "…saying so, nothing built"
# the unit deleted by hand: the same refusal, never a silent stop under pipefail (the landing review)
rm -f "$U2/ci-runner-lnx1-rebuild.service"; : > "$T/ssh/podman"
lxseed lx seed > "$T/out" 2>&1; check "$?" "2" "a runner whose weekly unit is gone: refused"
grep -q "no weekly rebuild unit of ci-runner-lnx1 to read its pin from: --runner install first" "$T/out"; check "$?:$(grep -c '^podman build' "$T/ssh/podman")" "0:0" "…saying so, nothing built"
cp "$T/unit.keep" "$U2/ci-runner-lnx1-rebuild.service"
# a weekly rebuild and a seed's rebuild queue on one lock (flock, where the host has it)
grep -qF 'exec flock "$(dirname "${2:-$0}")/rebuild.lock' "$RD/rebuild.sh"; check "$?" "0" "rebuild.sh holds the host's rebuild lock"
read -r rbsh rbscript rbargs < <(sed -n 's/^ExecStart=//p' "$U2/ci-runner-lnx1-rebuild.service")
rm -f "$STAMP"; : > "$T/ssh/podman"; rb > "$T/out" 2>&1; check "$?" "0" "the weekly rebuild after it, the week's first"
grep -q '^podman build -q --no-cache --target packages image$' "$T/ssh/podman" && grep -q '^podman build -q -t localhost/ci-runner-lnx1 image$' "$T/ssh/podman"; check "$?" "0" "…no cache, as before"
check "$(cmp -s "$T/ssh/img/localhost_ci-runner-lnx1/seed.bundle" "$SEEDS/seed.bundle" && echo same || echo differs)" "same" "…with the folder's newest seed"
cp "$RD/rebuild.sh" "$T/rb.keep"; printf '#!/bin/sh\necho old\n' > "$RD/rebuild.sh"
lxseed lx seed > "$T/out" 2>&1; check "$?" "2" "--runner seed on a runner installed before the seed folder: refused"
grep -q "no image context in .* that takes a seed folder: --runner install first" "$T/out"; check "$?" "0" "…naming the install it needs"
cp "$T/rb.keep" "$RD/rebuild.sh"; chmod 755 "$RD/rebuild.sh"
echo old > "$RD/seed.bundle"
lx install > "$T/out" 2>&1; check "$?" "0" "an install over a seed kept beside the runner (before ci-cache)"
check "$(grep -cxF "LABEL ci-provider.runner=true ci-provider.fresh=$(cut -d' ' -f1 "$STAMP")" "$CF")" "1" "…the image under the generation the host's stamp names"
check "$(test -e "$RD/seed.bundle" && echo kept || echo gone)" "gone" "…that copy goes once the host's folder holds one"
check "$(cmp -s "$T/ssh/img/localhost_ci-runner-lnx1/seed.bundle" "$SEEDS/seed.bundle" && echo same || echo differs)" "same" "…and the image is built from the folder's"
"$CP" "$R" --runner seed --dry-run $LX > "$T/out" 2>&1; check "$?" "0" "--runner seed --dry-run"
grep -q "would: fetch origin/main here; ask node-ci which commit its seed holds" "$T/out" && grep -q "actions-runners/.dist/seed/acme/demo/seed.tip) and send the bundle where that is not origin/main's tip" "$T/out"; check "$?" "0" "…the plan, with the host's folder"
: > "$T/ssh/argv"
lxseed "$CP" "$R" --runner seed --host node-ci --name mac1 --labels self-hosted,macOS,mac1 > "$T/out" 2>&1; check "$?" "2" "--runner seed with a Mac's labels: refused"
grep -q "a runner Mac keeps its workspace and has no image" "$T/out"; check "$?" "0" "…saying why"
check "$(wc -c < "$T/ssh/argv" | tr -d ' ')" "0" "…before any ssh"
FAKE_SYSTEM=Linux FAKE_ARCH=x86_64 lxseed python3 "$T/freshlx.py" "$CP" "$R" seed "$DIST/fake-linux.tar.gz" --host node-ci --name lnx9 --labels self-hosted,Linux > "$T/out" 2>&1
check "$?" "2" "--runner seed for a runner the host does not hold: refused"
grep -q "node-ci holds no runner lnx9 of acme/demo: --runner install first; nothing sent" "$T/out"; check "$?" "0" "…before anything is sent"
rm -f "$T/gh/seed.ok"

echo 'cpus=2,memory=8g' > "$(cfg_own wharf/ci-runner-limits)"
check "$("$CP" --runner limits 2>&1)" "cpus=2,memory=8g" "--runner limits: the live limit's value, as install reads it"
check "$(cd "$(dirname "$CP")/.." && bin/ci-provider --runner limits 2>&1)" "cpus=2,memory=8g" "…the limits file's trial read, from the module's folder"
lx install > "$T/out" 2>&1; check "$?" "0" "a reinstall with a new cap"
grep -qxF 'PodmanArgs=--cpus=2 --memory=8g --memory-swap=8g' "$UNITS/ci-runner-lnx1.container"; check "$?" "0" "…the unit rewritten with it"
for bad in 'cpus=3 memory=12g' 'cpus=0,memory=12g' 'cpus=3,memory=100m' 'cpus=3,memory=12G' 'memory=12g,cpus=3'; do
  printf '%s\n' "$bad" > "$(cfg_own wharf/ci-runner-limits)"
  "$CP" --runner limits > "$T/out" 2>&1; check "$?" "2" "a cap it cannot read ($bad): refused, never the default"
done
grep -q "want one line \`cpus=<cores>,memory=<n>g\`" "$T/out"; check "$?" "0" "…saying the shape"
: > "$T/ssh/argv"; : > "$T/gh/calls"
"$CP" "$R" --runner install $LX > "$T/out" 2>&1; check "$?" "2" "install with that cap: refused"
check "$(wc -c < "$T/ssh/argv" | tr -d ' '):$(wc -c < "$T/gh/calls" | tr -d ' ')" "0:0" "…before any ssh or GitHub call"
rm -f "$(cfg_own wharf/ci-runner-limits)"
mkdir -p "$(cfg_own live/wharf)"
printf '%s\n' 'cpus=2,memory=8g' > "$(cfg_own live/wharf/ci-runner-limits)"
check "$("$CP" --runner limits 2>&1)" "cpus=2,memory=8g" "--runner limits: the live layer's value (what regatta limit set writes)"
printf '%s\n' 'cpus=3,memory=12G' > "$(cfg_own live/wharf/ci-runner-limits)"
"$CP" --runner limits > "$T/out" 2>&1; check "$?" "2" "a live-layer cap it cannot read: refused"
grep -qF "$REGATTA_CONFIG/live/wharf/ci-runner-limits is" "$T/out"; check "$?" "0" "…naming the live layer's file, where the value came from"
rm -rf "$(cfg_own live/wharf)"
check "$("$CP" --runner limits 2>&1)" "cpus=3,memory=12g" "no live value: the default"
"$CP" --runner limits --host node-ci --name lnx1 > "$T/out" 2>&1; check "$?" "2" "--runner limits with a runner named: refused (it reads the key alone)"
FAKE_NPROC=2 lx install > "$T/out" 2>&1; check "$?" "0" "a 2-core host"
grep -qF "the cap's 3 cores are more than the host's 2: 2" "$T/out"; check "$?" "0" "…the cap fitted to it, said"
grep -qxF 'PodmanArgs=--cpus=2 --memory=12g --memory-swap=12g' "$UNITS/ci-runner-lnx1.container"; check "$?" "0" "…and written"
lx install > /dev/null 2>&1

printf 'ok   cpu.max reads 3 cores\nall cases passed\n' > "$T/ssh/checkout"; echo 0 > "$T/ssh/checkrc"; : > "$T/ssh/runopts"
FAKE_SYSTEM=Linux "$CP" "$R" --runner check $LX > "$T/out" 2>&1; check "$?" "0" "--runner check: the cases, in a container of the runner's image"
grep -q 'all cases passed' "$T/out"; check "$?" "0" "…their lines printed"
grep -q 'cpu.max reads %s cores' "$T/ssh/checkpy"; check "$?" "0" "…the cases' python handed to the container"
check "$(tr '\n' ' ' < "$T/ssh/checkargs" | sed 's/ -- [a-z-]*=.*$/ /')" "3 12g 169.254.169.254:80 192.0.2.12:22 198.51.100.7:22 198.51.100.7:7400 -- github.com:443 " \
  "…the unit's cap, then every listener on each of the host's addresses (wildcard ones on each, loopback and link-local skipped) and the metadata service, then github.com"
check "$(tr '\n' ' ' < "$T/ssh/checkargs" | grep -c -E ' -- github.com:443 -- (cli=[0-9.]+ )?ruff=[0-9.]+ shellcheck=[0-9.]+ seed-days=14 main-at=[0-9]+ $')" "1" \
  "…and after a second --, the bake's words: the pins this repo reads, the seed's limit, origin/main's commit time here (ci-cache)"
check "$(tr '\n' ' ' < "$T/ssh/runopts")" "--cap-drop=ALL --security-opt=no-new-privileges --cpus=3 --memory=12g --memory-swap=12g " "…with the unit's own options"
grep -q 'ci-runner-lnx1-state:/state:ro' "$T/ssh/podman"; check "$?" "0" "…and its state volume, read-only"
grep -qx "ok   this host had a build without cache within 14 days" "$T/out"; check "$?" "0" "…and the host's build without cache is recent (ci-runner-disk)"
cp -p "$DIST/rebuilt-fresh" "$T/stamp.keep"; touch -t 202001010000 "$DIST/rebuilt-fresh"
FAKE_SYSTEM=Linux "$CP" "$R" --runner check $LX > "$T/out" 2>&1; check "$?" "2" "a host whose last build without cache is over 14 days old: the check fails"
grep -q "^FAIL this host had a build without cache within 14 days: none since .*rebuilt-fresh was written" "$T/out"; check "$?" "0" "…naming the stamp"
cp -p "$T/stamp.keep" "$DIST/rebuilt-fresh"; : > "$T/ssh/runopts"
# the options are the unit's, never the check's own: a unit that lost one is checked without it, and a key the check
# cannot replay refuses it
cp "$UNITS/ci-runner-lnx1.container" "$T/unit.keep"
sed -e '/^NoNewPrivileges=/d' -e 's/^DropCapability=ALL$/AddCapability=NET_RAW/' "$T/unit.keep" > "$UNITS/ci-runner-lnx1.container"; : > "$T/ssh/runopts"
FAKE_SYSTEM=Linux "$CP" "$R" --runner check $LX > "$T/out" 2>&1; check "$?" "0" "a unit without NoNewPrivileges, adding a capability"
check "$(tr '\n' ' ' < "$T/ssh/runopts")" "--cap-add=NET_RAW --cpus=3 --memory=12g --memory-swap=12g " "…checked with its own options, not the check's"
awk '{ print } /^NoNewPrivileges=/ { print "Mount=type=bind,source=/home,destination=/devel" }' "$T/unit.keep" > "$UNITS/ci-runner-lnx1.container"; : > "$T/ssh/checkargs"
FAKE_SYSTEM=Linux "$CP" "$R" --runner check $LX > "$T/out" 2>&1; check "$?" "2" "a unit with a key the check cannot replay: refused"
grep -q "sets Mount, which --runner check cannot replay" "$T/out"; check "$?" "0" "…naming it"
check "$(wc -c < "$T/ssh/checkargs" | tr -d ' ')" "0" "…and no container run"
# a host policy's `,work=` writes a Tmpfs= key (the job work dir in RAM): replayed as podman's --tmpfs, exec and all
awk '{ print } /^PodmanArgs=/ { print "Tmpfs=/runner/actions-runner/_work:rw,exec,nosuid,nodev,size=4g,mode=1777" }' "$T/unit.keep" > "$UNITS/ci-runner-lnx1.container"; : > "$T/ssh/runopts"
FAKE_SYSTEM=Linux "$CP" "$R" --runner check $LX > "$T/out" 2>&1; check "$?" "0" "a unit with its job work dir in RAM (Tmpfs=)"
check "$(tr '\n' ' ' < "$T/ssh/runopts")" "--cap-drop=ALL --security-opt=no-new-privileges --cpus=3 --memory=12g --memory-swap=12g --tmpfs /runner/actions-runner/_work:rw,exec,nosuid,nodev,size=4g,mode=1777 -e RUNNER_CHECK_WORK=4194304 " \
  "…checked with the same tmpfs, as podman's --tmpfs, its size in KiB passed to the mount case"
awk '{ print } /^PodmanArgs=/ { print "Tmpfs=/runner/actions-runner/_work:rw,exec,nosuid,nodev,size=512m,mode=1777" }' "$T/unit.keep" > "$UNITS/ci-runner-lnx1.container"; : > "$T/ssh/runopts"
FAKE_SYSTEM=Linux "$CP" "$R" --runner check $LX > "$T/out" 2>&1; check "$?" "0" "a unit with a 512m work dir in RAM"
grep -qx -- '-e RUNNER_CHECK_WORK=524288' "$T/ssh/runopts"; check "$?" "0" "…its size passed as 524288 KiB"
awk '{ print } /^PodmanArgs=/ { print "Tmpfs=/runner/scratch:rw,size=4g" }' "$T/unit.keep" > "$UNITS/ci-runner-lnx1.container"; : > "$T/ssh/runopts"
FAKE_SYSTEM=Linux "$CP" "$R" --runner check $LX > "$T/out" 2>&1; check "$?" "0" "a unit with a tmpfs elsewhere"
grep -q -- '^-e ' "$T/ssh/runopts"; check "$?" "1" "…passes no work size: only the work dir's Tmpfs= declares one"
cp "$T/unit.keep" "$UNITS/ci-runner-lnx1.container"
echo 8 > "$T/ssh/checkrc"; printf 'FAIL none of the host'"'"'s 4 listeners and addresses, nor the metadata service, reached: 198.51.100.7:7400\n' > "$T/ssh/checkout"
FAKE_SYSTEM=Linux "$CP" "$R" --runner check $LX > "$T/out" 2>&1; check "$?" "2" "a failed case: exit 2"
grep -q "a case failed above: a job on node-ci sees or reaches what it must not" "$T/out"; check "$?" "0" "…saying so, after the case's line"
echo 1 > "$T/ssh/checkrc"; printf 'Traceback (most recent call last):\n' > "$T/ssh/checkout"
FAKE_SYSTEM=Linux "$CP" "$R" --runner check $LX > "$T/out" 2>&1; check "$?" "2" "the cases crashed (exit 1): refused"
check "$(grep -c 'a case failed above' "$T/out"):$(grep -c 'could not tell' "$T/out")" "0:1" "…as could not tell, never as a failed case"
"$CP" "$R" --runner check --dry-run $LX > "$T/out" 2>&1; check "$?" "0" "--runner check --dry-run"
grep -q "nothing written, nothing minted" "$T/out"; check "$?" "0" "…says what it would read"
FAKE_SYSTEM=Linux "$CP" "$R" --runner check > "$T/out" 2>&1; check "$?" "2" "--runner check with a Mac's labels on a Linux host: refused"
"$CP" "$R" --runner check > "$T/out" 2>&1; check "$?" "0" "--runner check, a runner Mac whose python3 imports yaml: passes"
grep -q "python3 imports yaml" "$T/out"; check "$?" "0" "…said"
FAKE_NO_YAML=1 "$CP" "$R" --runner check > "$T/out" 2>&1; check "$?" "2" "…its python3 unable to import yaml: refused"
grep -q "✗ laptop-ci lacks PyYAML for the login's python3 (pip3 install --user pyyaml)" "$T/out"; check "$?" "0" "…naming the missing tool and the owner's step"
FAKE_NO_GH=1 "$CP" "$R" --runner check > "$T/out" 2>&1; check "$?" "2" "…its jobs without a gh that runs: refused"
grep -q "✗ laptop-ci lacks gh on the jobs' PATH" "$T/out"; check "$?" "0" "…and named"
mkdir -p "$T/ssh/pbin" "$T/ssh/brew/bin"
printf '#!/bin/sh\nexit 1\n' > "$T/ssh/pbin/python3"
printf '#!/bin/sh\nexit 0\n' > "$T/ssh/brew/bin/brew"
printf '#!/bin/sh\nexit 0\n' > "$T/ssh/brew/bin/python3"
chmod +x "$T/ssh/pbin/python3" "$T/ssh/brew/bin/brew" "$T/ssh/brew/bin/python3"
printf '%s\n' "$T/ssh/pbin:$PATH" > "$RD/.path"
"$CP" "$R" --runner check > "$T/out" 2>&1; check "$?" "2" "…a configured runner reads the job's frozen .path, not ssh's PATH"
mv "$RD/.runner" "$T/runner.keep"
CI_RUNNER_BREW="$T/ssh/brew" FAKE_NO_YAML=1 "$CP" "$R" --runner check > "$T/out" 2>&1
check "$?" "0" "…before install (or after remove), stale .path ignored and Homebrew's prefix read ahead of ssh's PATH"
mv "$T/runner.keep" "$RD/.runner"; rm -rf "$RD/.path" "$T/ssh/pbin" "$T/ssh/brew"
"$CP" "$R" --runner check --dry-run > "$T/out" 2>&1; check "$?" "0" "--runner check --dry-run with a Mac's labels"
grep -q "ask whether the login's python3 imports yaml" "$T/out"; check "$?" "0" "…says what it would read"
mv "$T/ssh/rbin/ss" "$T/ssh/rbin/ss.off"; printf '#!/bin/sh\nexit 0\n' > "$T/ssh/rbin/ss"; chmod +x "$T/ssh/rbin/ss"; : > "$T/ssh/checkargs"
FAKE_SYSTEM=Linux "$CP" "$R" --runner check $LX > "$T/out" 2>&1; check "$?" "2" "--runner check on a host whose ss lists no listener: refused, never a vacuous pass"
grep -q "read no address or no listener" "$T/out"; check "$?" "0" "…saying so"
check "$(wc -c < "$T/ssh/checkargs" | tr -d ' ')" "0" "…and no container run"
mv "$T/ssh/rbin/ss.off" "$T/ssh/rbin/ss"
rm -f "$T/ssh/checkout" "$T/ssh/checkrc"
: > "$T/ssh/systemctl"
lx remove > "$T/out" 2>&1; check "$?" "0" "remove with the berth's parts"
grep -qF 'disable --now ci-runner-lnx1-rebuild.timer' "$T/ssh/systemctl"; check "$?" "0" "…the rebuild timer disabled"
grep -qxF 'stop ci-runner-lnx1-rebuild.service' "$T/ssh/systemctl"; check "$?" "0" "…and a rebuild under way stopped"
check "$(ls "$U2" 2>/dev/null | grep -c rebuild):$(test -e "$RD/rebuild.sh" && echo kept || echo gone)" "0:gone" "…its units and rebuild.sh gone"
check "$(ls "$DIST" | grep -c -e '^rebuilt-fresh$' -e '^rebuild-since$' -e '^rebuild-wanted$')" "0" "…and the host's rebuild record, with its last runner"
FAKE_SYSTEM=Linux "$CP" "$R" --runner check $LX > "$T/out" 2>&1; check "$?" "2" "--runner check with no unit installed: refused"
grep -q "no unit .*ci-runner-lnx1.container: --runner install first" "$T/out"; check "$?" "0" "…saying so"
# a host refilled later starts its 14 days at the new install, never from the old record
lx install > "$T/out" 2>&1; check "$?" "0" "the host's runner installed again"
touch -t 202001010000 "$DIST/rebuild-since"; echo "2020-01.5 stale gone" > "$STAMP"; touch -t 202001010000 "$STAMP"; : > "$UNITS/ci-runner-peer.container"
if command -v flock > /dev/null 2>&1; then
  # another runner's rebuild holds the host's lock: the image goes only once it is let go
  : > "$T/ssh/podman"; : > "$T/ssh/systemctl"; rm -f "$T/held" "$T/letgo"
  flock "$DIST/rebuild.lock" sh -c 'touch "$1"; i=0; while [ ! -e "$2" ] && [ $i -lt 600 ]; do sleep 0.1; i=$((i + 1)); done' sh "$T/held" "$T/letgo" & lockpid=$!
  i=0; while [ ! -e "$T/held" ] && [ $i -lt 100 ]; do sleep 0.1; i=$((i + 1)); done
  lx remove > "$T/out" 2>&1 & rmpid=$!
  i=0; while ! grep -q '^podman volume rm ci-runner-lnx1-state' "$T/ssh/podman" && [ $i -lt 300 ]; do sleep 0.1; i=$((i + 1)); done
  sleep 1; check "$(grep -c '^podman volume rm ci-runner-lnx1-state' "$T/ssh/podman"):$(grep -c '^podman rmi' "$T/ssh/podman")" "1:0" "a remove beside another runner's rebuild waits for the host's lock before its rmi"
  touch "$T/letgo"; wait "$lockpid"; wait "$rmpid"; check "$?:$(grep -c '^podman rmi localhost/ci-runner-lnx1$' "$T/ssh/podman")" "0:1" "…removed beside another runner of the login"
else : > "$T/ssh/systemctl"; lx remove > "$T/out" 2>&1; check "$?" "0" "…removed beside another runner of the login"; fi
check "$(ls "$DIST" | grep -c -e '^rebuilt-fresh$' -e '^rebuild-since$')" "2" "…which keeps the host's rebuild record"
rm -f "$UNITS/ci-runner-peer.container"
lx install > "$T/out" 2>&1; check "$?" "0" "…installed again"
: > "$T/ssh/systemctl"; lx remove > "$T/out" 2>&1; check "$?:$(ls "$DIST" | grep -c -e '^rebuilt-fresh$' -e '^rebuild-since$')" "0:0" "…removed as the last one: the record goes"

# the cases themselves, on this machine: what is readable everywhere (a stand-in cgroup, stand-in roots, a listener here).
# Each run's crash or timeout is printed with the run's name and the rest still run, each broken run's report again
# at the end, and on a failure the output's last 40 lines are printed: a runner job's log is the only place the cause
# shows (cgroup-case-red, 2026-11-10: main's nightly crashed here on two runner Macs, and the log said only rc 1)
mkdir -p "$T/cg" "$T/cg2"; echo "300000 100000" > "$T/cg/cpu.max"; echo $((12 << 30)) > "$T/cg/memory.max"
cat > "$T/cases.py" <<'PY'
import importlib.machinery, importlib.util, os, socket, subprocess, sys, traceback
l = importlib.machinery.SourceFileLoader("cp", sys.argv[1]); s = importlib.util.spec_from_loader("cp", l)
m = importlib.util.module_from_spec(s); l.exec_module(m)
srv = socket.socket(); srv.bind(("127.0.0.1", 0)); srv.listen(); port = srv.getsockname()[1]
shut = socket.socket(); shut.bind(("127.0.0.1", 0)); gone = shut.getsockname()[1]; shut.close()
# the socket walk's roots stood in: this Mac's own /tmp is no container's, and a link there into a folder that never
# answers held every run to its timeout (nightly-red-1110, main's nightly 2026-11-10)
roots = os.path.join(sys.argv[2], "roots"); os.makedirs(roots)
# and /home stood in too: a Mac's is an autofs mount, which a launchd runner job's listing met with EINTR (main's
# nightly 2026-11-11), and a Linux host's holds its logins
logins = os.path.join(sys.argv[2], "logins"); os.makedirs(logins)
env = dict(os.environ, RUNNER_CHECK_CGROUP=sys.argv[2], RUNNER_CHECK_HOME=logins,
           RUNNER_CHECK_ROOTS=roots + ":" + os.path.join(sys.argv[2], "no-such-root"))
broke = []
def text(b):
    return (b or b"").decode(errors="replace") if not isinstance(b, str) else b
def run(what, args, env, pre=""):
    """One run of the cases; a crash (an exit other than the cases' 0 or 8) or a timeout is printed, named, and the
    next run still goes. Unbuffered (-u), so a run killed at its timeout has printed the cases it passed: where it hung.
    PRE: python run before the cases, in their process (a stand-in for what the OS does)"""
    try:
        r = subprocess.run([sys.executable, "-u", "-c", pre + m.RUNNER_CHECK_PY] + args, env=env, capture_output=True,
                           text=True, errors="replace", timeout=120)
    except subprocess.TimeoutExpired as e:   # its message is the whole script: name the run instead
        broke.append("BROKE %s: no end in %ss; it printed:\n%s%s" % (what, e.timeout, text(e.stdout), text(e.stderr)))
    except Exception:
        broke.append("BROKE %s:\n%s" % (what, traceback.format_exc()))
    else:
        if r.returncode in (0, 8):
            return r
        # its traceback, or where a signal stopped it (no traceback): the last cases it printed
        last = "it printed, last:\n" + "\n".join(r.stdout.splitlines()[-5:]) + "\n"
        broke.append("BROKE %s: rc %d\n%s" % (what, r.returncode, r.stderr or last))
    print(broke[-1])
    return subprocess.CompletedProcess(args, -1, "", "")
# a capability stand-in: a non-root process's status with the bounding set a unit without DropCapability leaves
st = os.path.join(sys.argv[2], "status")
z = "0000000000000000"
open(st, "w").write("NoNewPrivs:\t1\nCapInh:\t%s\nCapPrm:\t%s\nCapEff:\t%s\nCapBnd:\t00000000a80425fb\nCapAmb:\t%s\n" % (z, z, z, z))
r = run("a bounding set left", ["3", "12g", "--"], dict(env, RUNNER_CHECK_STATUS=st))
print(r.stdout)
open(st, "w").write("NoNewPrivs:\t1\nCapInh:\t%s\nCapPrm:\t%s\nCapEff:\t%s\nCapBnd:\t%s\nCapAmb:\t%s\n" % (z, z, z, z, z))
r = run("every set empty", ["3", "12g", "--"], dict(env, RUNNER_CHECK_STATUS=st))
print(r.stdout)
r = run("the listeners", ["3", "12g", "127.0.0.1:%d" % port, "127.0.0.1:%d" % gone, "--", "127.0.0.1:%d" % port], env)
print("rc", r.returncode); print(r.stdout.replace(str(port), "PORT"))
open(os.path.join(sys.argv[2], "cpu.max"), "w").write("max 100000\n")
r = run("an uncapped cgroup", ["3", "12g", "--"], env)
print(r.stdout)
# sockets: one three folders down (read), one four down (past the walk's reach), and links the walk must pass by: one
# to a folder holding a socket, one to a socket, one to a folder that does not exist
def sock(d, n):
    os.makedirs(d, exist_ok=True); here = os.getcwd(); os.chdir(d)   # a relative bind: AF_UNIX paths are short
    u = socket.socket(socket.AF_UNIX); u.bind(n); u.close(); os.chdir(here)
sock(os.path.join(roots, "a", "b", "c"), "found.sock")
sock(os.path.join(roots, "a", "b", "c", "d"), "deep.sock")
sock(os.path.join(sys.argv[2], "elsewhere"), "linked.sock")
os.symlink(os.path.join(sys.argv[2], "elsewhere"), os.path.join(roots, "to-dir"))
os.symlink(os.path.join(sys.argv[2], "elsewhere", "linked.sock"), os.path.join(roots, "to-sock"))
os.symlink(os.path.join(sys.argv[2], "never"), os.path.join(roots, "dangling"))
r = run("the sockets", ["3", "12g", "--"], env)
print(r.stdout.replace(roots, "ROOTS"))
# a stat that never returns cannot be made here, so the walk's source is read: os.walk would stat each link's target
print("walk uses os.walk:", "os.walk(" in m.RUNNER_CHECK_PY)
# the FAIL line names five: a root's own socket before its subfolders' (os.walk's top-down order), so an engine's
# /run/docker.sock is never crowded out by five under /run/user
for i in range(5):
    sock(os.path.join(roots, "a"), "s%d.sock" % i)
sock(roots, "top.sock")
r = run("the sockets' order", ["3", "12g", "--"], env)
print("order:", [l for l in r.stdout.replace(roots, "ROOTS").splitlines() if "no socket" in l])
# a listing the OS interrupts or refuses: a stand-in scandir in the cases' own process (a real autofs /home cannot be
# made here). eintr-once is interrupted once, then lists; eintr always; closed is refused
pre = """import errno, os
_real, _met = os.scandir, set()
def _scandir(p=".", _real=_real):
    s = os.fsdecode(p)
    if s.endswith("/eintr-once") and s not in _met:
        _met.add(s); raise InterruptedError(errno.EINTR, "Interrupted system call", s)
    if s.endswith("/eintr"):
        raise InterruptedError(errno.EINTR, "Interrupted system call", s)
    if s.endswith("/closed"):
        raise PermissionError(errno.EACCES, "Permission denied", s)
    return _real(p)
os.scandir = _scandir
"""
for n in ("eintr-once", "eintr", "closed", "h/eintr-once"):
    os.makedirs(os.path.join(sys.argv[2], n))
cg = sys.argv[2]
# the home and the walk each meet an interruption of their own (two paths: the stand-in interrupts each once)
r = run("a listing interrupted once", ["3", "12g", "--"], dict(
    env, RUNNER_CHECK_HOME=os.path.join(cg, "h", "eintr-once"),
    RUNNER_CHECK_ROOTS=":".join(os.path.join(cg, n) for n in ("eintr-once", "eintr", "closed", "no-such-root"))), pre)
print("listing:", [l.replace(cg, "CG") for l in r.stdout.splitlines() if "no /home" in l or "no socket" in l or "could not list" in l])
for n in ("eintr", "closed"):
    r = run("a home that does not list (%s)" % n, ["3", "12g", "--"], dict(env, RUNNER_CHECK_HOME=os.path.join(cg, n)), pre)
    print("home %s:" % n, [l for l in r.stdout.splitlines() if "no /home" in l])
# the mounts (RUNNER_CHECK_MOUNTINFO, a rootless container's own set): a host policy's `work=` puts a tmpfs at the job
# work dir, which is the container's own when the unit declares it (RUNNER_CHECK_WORK, its size in KiB) and the
# mount reads that size; a bind of the host's disk there, a host tmpfs's root bound there, or a tmpfs anywhere else,
# is not
mi = os.path.join(cg, "mountinfo")
base = ("1028 1000 0:60 / / rw,relatime - overlay overlay rw,lowerdir=/l,upperdir=/u,workdir=/w\n"
        "1029 1028 0:62 / /proc rw,nosuid,nodev,noexec,relatime - proc proc rw\n"
        "1030 1028 0:63 / /dev rw,nosuid - tmpfs tmpfs rw,size=65536k,mode=755\n"
        "1031 1028 253:1 /vol/state /state ro,relatime master:1 - ext4 /dev/vda1 rw\n")
fresh = "1041 1028 0:69 / /runner/actions-runner/_work rw,nosuid,nodev,relatime - tmpfs tmpfs rw,size=4194304k,mode=1777\n"
shm = "1041 1028 0:26 / /runner/actions-runner/_work rw,nosuid,nodev - tmpfs shm rw,size=8126536k\n"
for what, extra, kib in (("tmpfs at work", fresh, "4194304"),
                         ("tmpfs at work, none declared", fresh, None),
                         ("tmpfs at work, another size", fresh, "524288"),
                         ("host shm root at work", shm, None),
                         ("host shm root at work, a size declared", shm, "4194304"),
                         ("bind at work", "1041 1028 253:1 /home/ci/w /runner/actions-runner/_work rw,relatime - ext4 /dev/vda1 rw\n", "4194304"),
                         ("tmpfs elsewhere", "1041 1028 0:69 / /runner/scratch rw,nosuid,nodev,relatime - tmpfs tmpfs rw,size=4194304k\n", "4194304")):
    open(mi, "w").write(base + extra)
    e = dict(env, RUNNER_CHECK_MOUNTINFO=mi)
    e.pop("RUNNER_CHECK_WORK", None)
    if kib:
        e["RUNNER_CHECK_WORK"] = kib
    r = run("mounts: " + what, ["3", "12g", "--"], e)
    print("mounts %s:" % what, [l for l in r.stdout.splitlines() if "no mount but" in l])
if broke:   # again, last: the failure printout is the output's tail, and a first run's report would sit above it
    print("\n".join(broke))
sys.exit(3 if broke else 0)
PY
python3 "$T/cases.py" "$CP" "$T/cg" > "$T/out" 2>&1; rc=$?; check "$rc" "0" "the cases' python, run here"; [ "$rc" = 0 ] || tail -40 "$T/out" | sed 's/^/    | /'
grep -qx 'rc 8' "$T/out"; check "$?" "0" "…a reached target fails it, with the cases' own code"
grep -qx 'ok   cpu.max reads 3 cores' "$T/out"; check "$?" "0" "…cpu.max read as cores"
grep -qx 'ok   memory.max reads 12g' "$T/out"; check "$?" "0" "…memory.max as the cap"
grep -qx "FAIL none of the host's 2 listeners and addresses, nor the metadata service, reached: 127.0.0.1:PORT" "$T/out"; check "$?" "0" "…the reached one named, the closed one not"
grep -qx 'ok   127.0.0.1:PORT reached (the positive case: the network works)' "$T/out"; check "$?" "0" "…the positive case"
grep -qx 'FAIL cpu.max reads 3 cores: max 100000' "$T/out"; check "$?" "0" "…an uncapped cgroup fails"
grep -qx 'FAIL no capability: CapBnd 00000000a80425fb' "$T/out"; check "$?" "0" "…a bounding set left whole fails it, though CapEff is 0"
grep -qx 'ok   no capability' "$T/out"; check "$?" "0" "…every set empty passes it"
check "$(grep -c '^ok   no socket: no container engine' "$T/out")" "4" "…no socket under the stand-in roots: passes, in each run before the sockets"
grep -qx "FAIL no socket: no container engine's, no agent's: ROOTS/a/b/c/found.sock" "$T/out"; check "$?" "0" \
  "…a socket three folders down named alone: the one four down past the walk, a link to a socket or to its folder never followed"
grep -qx 'walk uses os.walk: False' "$T/out"; check "$?" "0" "…by a walk that never reads a link's target (no os.walk, whose is_dir() does)"
grep -q "^order: \[\"FAIL no socket: no container engine's, no agent's: ROOTS/top.sock, " "$T/out"; check "$?" "0" \
  "…a root's own socket named before its subfolders' (top-down, as os.walk was)"
grep -qxF "listing: [\"ok   no /home: no login's files\", \"ok   no socket: no container engine's, no agent's\", 'note 2 folder(s) the walk could not list: CG/eintr (Interrupted system call), CG/closed (Permission denied)']" "$T/out"; check "$?" "0" \
  "…a listing interrupted once is tried again and lists (an autofs /home, main's nightly 2026-11-11); a root interrupted twice or refused is named, never a crash"
grep -qxF "home eintr: [\"FAIL no /home: no login's files: it does not list (Interrupted system call)\"]" "$T/out"; check "$?" "0" \
  "…a /home that does not list fails its case, saying why (an unread /home may hold a login's files)"
grep -qxF "home closed: [\"FAIL no /home: no login's files: it does not list (Permission denied)\"]" "$T/out"; check "$?" "0" "…a refused one too"
grep -qxF "mounts tmpfs at work: [\"ok   no mount but the registration's volume\"]" "$T/out"; check "$?" "0" \
  "…a tmpfs at the job work dir (a host policy's work=) is the container's own mount"
for w in "tmpfs at work, none declared" "tmpfs at work, another size" "host shm root at work" "host shm root at work, a size declared"; do
  grep -qxF "mounts $w: [\"FAIL no mount but the registration's volume: /runner/actions-runner/_work\"]" "$T/out"; check "$?" "0" \
    "…$w: the host's, as on main before work= (a host tmpfs's root bound there reads root /)"
done
grep -qxF "mounts bind at work: [\"FAIL no mount but the registration's volume: /runner/actions-runner/_work\"]" "$T/out"; check "$?" "0" \
  "…a bind of the host's disk at the work dir is still the host's"
grep -qxF "mounts tmpfs elsewhere: [\"FAIL no mount but the registration's volume: /runner/scratch\"]" "$T/out"; check "$?" "0" \
  "…and a tmpfs at any other path too"
# the bake's cases (ci-cache, 2026-12-02), over a stand-in of the image's folder (RUNNER_CHECK_BAKE): Node, the CLI and
# the quality tools at the pins the caller names, a seed judged against the caller's origin/main, each lockfile on the
# seed's main installed by the image's npm with the network refused
BK="$T/bake"; mkdir -p "$BK/node-v22.9.0-linux-x64/bin" "$BK/claude-code-1.2.3" "$BK/quality-tools/ruff-0.1" "$BK/src/ext"
touch "$BK/node-v22.9.0-linux-x64/.complete" "$BK/claude-code-1.2.3/.complete" "$BK/quality-tools/ruff-0.1/.complete"
printf '#!/bin/sh\necho "npm $*" >> "%s/npm.log"\n[ -e "%s/npm.ok" ] || { echo "npm error code ENOTCACHED" >&2; exit 1; }\n' "$BK" "$BK" > "$BK/node-v22.9.0-linux-x64/bin/npm"
chmod +x "$BK/node-v22.9.0-linux-x64/bin/npm"
echo '{"name":"ext"}' > "$BK/src/ext/package.json"; echo '{"lockfileVersion":3}' > "$BK/src/ext/package-lock.json"
git -C "$BK/src" init -q -b main && git -C "$BK/src" add -A \
  && GIT_AUTHOR_DATE="@1796000000 +0000" GIT_COMMITTER_DATE="@1796000000 +0000" git -C "$BK/src" -c user.name=t -c user.email=t@t commit -qm seed \
  && git clone -q --bare "$BK/src" "$BK/seed.git"
bk() { # bk <words…>: the cases with the bake's words, the isolation ones stood in as above
  RUNNER_CHECK_BAKE="$BK" RUNNER_CHECK_CGROUP="$T/cg" RUNNER_CHECK_HOME="$T/cg/logins" RUNNER_CHECK_ROOTS="$T/cg/no-such-root" \
    python3 -c "$(python3 -c 'import importlib.machinery as M, importlib.util as U, sys
l = M.SourceFileLoader("cp", sys.argv[1]); s = U.spec_from_loader("cp", l); m = U.module_from_spec(s); l.exec_module(m); print(m.RUNNER_CHECK_PY)' "$CP")" 3 12g -- "$@" 2>&1; }
echo "300000 100000" > "$T/cg/cpu.max"; touch "$BK/npm.ok"
bk -- cli=1.2.3 ruff=0.1 seed-days=14 main-at=$((1796000000 + 3 * 86400)) > "$T/out"
grep -qx 'ok   the image bakes Node 22' "$T/out"; check "$?" "0" "the bake's cases: Node 22 in the image"
grep -qx "ok   the image bakes the claude CLI 1.2.3, check.yml's pin" "$T/out"; check "$?" "0" "…the CLI at the pin the caller names"
grep -qx "ok   the image bakes ruff 0.1, tools.json's pin" "$T/out"; check "$?" "0" "…a quality tool at its pin"
check "$(grep -c 'shellcheck' "$T/out")" "0" "…a tool the caller names no pin for is not judged"
grep -qx "ok   the checkout seed's main is 3 day(s) behind origin/main" "$T/out"; check "$?" "0" "…the seed judged against the caller's origin/main, by commit time"
grep -qx "ok   the npm cache holds ext/package-lock.json's packages (npm ci --offline)" "$T/out"; check "$?" "0" "…and the seed's lockfile installed from the npm cache"
grep -qx 'npm ci --offline --ignore-scripts --no-audit --no-fund' "$BK/npm.log"; check "$?" "0" "…by the image's own npm, the network refused, no install script"
rm -f "$BK/npm.ok"
bk -- cli=1.2.4 ruff=0.1 shellcheck=0.2 seed-days=14 main-at=$((1796000000 + 15 * 86400)) > "$T/out"; check "$?" "8" "an image behind the repo's pins: the check fails"
grep -q "^FAIL the image bakes the claude CLI 1.2.4, check.yml's pin: not under .*: each job installs it until --runner install bakes it" "$T/out"; check "$?" "0" "…a CLI pin past the image, with what bakes it"
grep -q "^FAIL the image bakes shellcheck 0.2, tools.json's pin: " "$T/out"; check "$?" "0" "…a quality tool the image lacks"
grep -qx "FAIL the checkout seed's main is 15 day(s) behind origin/main: more than 14: each checkout fetches the rest; --runner seed sends origin/main" "$T/out"; check "$?" "0" "…a seed more than the limit behind"
grep -q "^FAIL the npm cache holds ext/package-lock.json's packages (npm ci --offline): npm error code ENOTCACHED: its job downloads them" "$T/out"; check "$?" "0" "…a lockfile the cache does not hold, in npm's words"
mv "$BK/seed.git" "$BK/seed.keep"
bk -- seed-days=14 > "$T/out"; check "$?" "8" "an image with no seed"
grep -q "^FAIL the checkout seed holds main: no seed under .*: --runner seed sends origin/main" "$T/out"; check "$?" "0" "…fails its case, naming the verb"
grep -qF "(touch actions-runners/.dist/rebuild-wanted once in the runner login's home, then systemctl --user start one runner's <its container>-rebuild.service, and after it every other runner's, which take its image by tag)" "$T/out"; check "$?:$(grep -c rebuilt-fresh "$T/out")" "0:0" "…its remedy asks the host for one build without cache, the others taking it by tag, never the stamp removed"
bk > "$T/out"; check "$(grep -c 'bakes\|seed\|npm' "$T/out")" "0" "no second -- : the bake is not judged (a caller before ci-cache)"
: > "$T/ssh/runopts"; : > "$T/ssh/podman"
echo "three 100000" > "$T/cg2/cpu.max"; echo $((12 << 30)) > "$T/cg2/memory.max"
python3 "$T/cases.py" "$CP" "$T/cg2" > "$T/out" 2>&1; rc=$?; check "$rc" "3" "a run of the cases that crashes: the block fails"; [ "$rc" = 3 ] || tail -40 "$T/out" | sed 's/^/    | /'
check "$(grep -c '^BROKE .*: rc 1$' "$T/out")" "6" "…each crashed run named, with its exit, and again at the end"
check "$(tail -40 "$T/out" | grep -c '^BROKE a bounding set left: rc 1$' | sed 's/^[1-9][0-9]*$/in/')" "in" "…the first one inside the printout's 40 lines"
grep -q "^ValueError: invalid literal for int" "$T/out"; check "$?" "0" "…and its traceback printed"
grep -qx 'FAIL cpu.max reads 3 cores: max 100000' "$T/out"; check "$?" "0" "…and the run after them still goes"
rm -f "$T/ssh/nopodman" "$T/ssh/nosubuids" "$T/ssh/nolinger" "$CAPS"; rm -rf "$RH/actions-runners/acme" "$T/lxtar" "$UNITS" "$T/ssh/img" "$T/ssh/vol"
echo '{"total_count":0,"runners":[]}' > "$T/gh/runners.json"
FAKE_SYSTEM=Darwin FAKE_ARCH=arm64 python3 - "$CP" > "$T/out" 2>&1 <<'PY'; check "$?" "0" "the pinned builds by system and architecture"
import importlib.machinery, importlib.util, sys
l = importlib.machinery.SourceFileLoader("cp", sys.argv[1]); s = importlib.util.spec_from_loader("cp", l)
m = importlib.util.module_from_spec(s); l.exec_module(m)
print(" ".join(m.runner_asset(a, o)[0].rsplit("/", 1)[1].rsplit("-", 1)[0] for o, a in
               [("Darwin", "arm64"), ("Darwin", "x86_64"), ("Linux", "x86_64"), ("Linux", "aarch64"), ("Linux", "arm64")]))
for o, a in [("Linux", "ppc64le"), ("FreeBSD", "x86_64")]:
    try:
        m.runner_asset(a, o); print("no refusal")
    except m.Refusal as e:
        print("refused:", o, a)
PY
check "$(sed -n 1p "$T/out")" "actions-runner-osx-arm64 actions-runner-osx-x64 actions-runner-linux-x64 actions-runner-linux-arm64 actions-runner-linux-arm64" "…macOS's two, Linux's two (aarch64 and arm64 alike)"
check "$(sed -n 2,3p "$T/out" | tr '\n' '|')" "refused: Linux ppc64le|refused: FreeBSD x86_64|" "…another architecture or system: refused"

echo "fetch-meter.sh: what a job downloads at job time, by phase and by package manager (ci-cache)"
FM="$M/../../.github/ci/fetch-meter.sh"
if [ ! -f "$FM" ]; then
  echo "  skip no .github/ci/fetch-meter.sh here"
else
  F="$T/fm"; mkdir -p "$F/st" "$F/real" "$F/sum"
  netf() { # netf <rx> <tx>: the stand-in /proc/net/dev, one interface beside lo (whose bytes never count)
    printf '%s\n' 'Inter-|   Receive                                                |  Transmit' \
      ' face |bytes    packets errs drop fifo frame compressed multicast|bytes    packets errs drop fifo colls carrier compressed' \
      '    lo: 999999999 5 0 0 0 0 0 0 999999999 5 0 0 0 0 0 0' "  eth0: $1 9 0 0 0 0 0 0 $2 9 0 0 0 0 0 0" > "$F/net"; }
  # the bake and the job's summary are a case's own words (BAKED, SUMMARY), never the runner's: a job that runs this
  # suite in a baked image carries both, and its summary is not this suite's to write
  fm() { env REGATTA_LINUX_CACHE="${BAKED:-}" GITHUB_STEP_SUMMARY="${SUMMARY:-}" FETCH_METER_DIR="$F/st" FETCH_METER_NET="$F/net" \
           PATH="$F/real:$PATH" bash "$FM" "$@"; }
  # a package manager that "downloads": it adds its first argument's bytes to the interface, says its words, exits 7
  cat > "$F/real/npm" <<'EOS'
#!/usr/bin/env bash
rx=$(awk '$1 == "eth0:" {print $2}' "$FM_NET"); tx=$(awk '$1 == "eth0:" {print $10}' "$FM_NET")
sed -i.bak "s/^  eth0: $rx /  eth0: $((rx + $1)) /" "$FM_NET" && rm -f "$FM_NET.bak"
echo "real npm $* <$(cat)>"; exit 7
EOS
  chmod +x "$F/real/npm"; export FM_NET="$F/net"
  netf 700000 1000; cp "$F/net" "$F/st/start"
  netf 1000000 2000; fm mark checkout; check "$?" "0" "a mark after the checkout"
  bin="$(fm shims)"; check "$bin" "$F/st/bin" "shims: the wrappers' folder, under the job's state"
  check "$(ls "$bin" | grep -c -x -e npm)" "1" "…a wrapper of a package manager this PATH holds"
  check "$(test -e "$bin/uv" && echo wrapped || echo none)" "$(command -v uv > /dev/null && echo wrapped || echo none)" "…and none of one it lacks: a suite's command -v reads as before"
  netf 1000000 2000; fm mark tools
  out="$(echo piped | env -i PATH="$bin:$F/real:/usr/bin:/bin" FM_NET="$F/net" FETCH_METER_NET="$F/net" npm 3000000 ci --prefix "a b")"; check "$?" "7" "a wrapped call, the environment cleared: the real tool's exit"
  check "$out" "real npm 3000000 ci --prefix a b <piped>" "…its arguments whole, its stdin the caller's"
  out="$(env PATH="$bin:$F/real:/usr/bin:/bin" FETCH_METER_NET="$F/net" npm 0 view x < /dev/null)"; check "$out" "real npm 0 view x <>" "a second call that downloads nothing"
  check "$(cut -f1,2 "$F/st/named" | tr '\t\n' ' ,')" "npm 3000000,npm 0," "…each recorded with the bytes that arrived while it ran"
  rx=$(awk '$1 == "eth0:" {print $2}' "$F/net"); netf $((rx + 5000000)) 9000; fm mark suite
  fm report demo > "$F/out" 2>&1; check "$?" "0" "the report, on a runner whose image bakes nothing"
  grep -qx 'fetch-meter: demo — checkout 0.3 MB, tools 0, suite 7.6 MB down; 0.0 MB up' "$F/out"; check "$?" "0" "…the phases by the interface's bytes, lo left out"
  grep -qx '  npm 3000000 ci --prefix a b: 2.9 MB (downloaded at job time)' "$F/out"; check "$?" "0" "…a named call that downloaded"
  grep -qx '  npm 0 view x: 0 (nothing downloaded: a cache hit, or no fetch)' "$F/out"; check "$?" "0" "…and one that did not"
  grep -qx 'fetch-meter: id=demo checkout=300000 tools=0 suite=8000000 named=3000000 up=8000 flags=0' "$F/out"; check "$?" "0" "…the line a reader parses"
  check "$(grep -c '^::warning' "$F/out")" "0" "…no flag where the image bakes nothing (a hosted runner downloads by design)"
  BAKED=/opt/x SUMMARY="$F/sum/md" fm report demo > "$F/out" 2>&1; check "$?" "0" "the report on a runner whose image bakes"
  grep -q '^fetch-meter: demo — setup 0.7 MB, checkout 0.3 MB' "$F/out"; check "$?" "0" "…the runner's own setup first: a fresh container's counters start at zero"
  grep -q '^::warning title=job-time install (demo)::npm 3000000 ci --prefix a b downloaded 2.9 MB in this job: the runner image should hold it' "$F/out"; check "$?" "0" "…a named install flagged"
  grep -q '^::warning title=job-time download (demo)::the suite downloaded 4.8 MB through no package manager the meter wraps' "$F/out"; check "$?" "0" "…the suite's unnamed bytes flagged"
  check "$(grep -c '^::warning' "$F/out"):$(grep -o 'flags=[0-9]*' "$F/out")" "2:flags=2" "…nothing else: a call under the floor is a hit"
  grep -q '^\*\*fetch-meter\*\* `demo`: .* 2 flagged$' "$F/sum/md" && grep -q '^- npm 3000000 ci' "$F/sum/md"; check "$?" "0" "…and the job's summary row"
  netf 1000000 2000; : > "$F/st/marks"; fm mark checkout; netf 30000000 2000; : > "$F/st/named"
  { echo "checkout 30000000 2000"; echo "tools 31000000 2000"; echo "suite 31000000 2000"; } > "$F/st/marks"
  BAKED=/opt/x fm report demo > "$F/out" 2>&1
  grep -q '^::warning title=stale checkout seed (demo)::the checkout fetched 27.9 MB: .* ci-provider --runner seed refreshes it' "$F/out"; check "$?" "0" "a checkout past the seed's limit: flagged, naming the verb"
  grep -q '^::warning title=job-time install (demo)::linux-tools.sh downloaded 1.0 MB on a runner whose image bakes its tools' "$F/out"; check "$?" "0" "…and a tools step that downloaded"
  rm -rf "$F/st"; fm report demo > "$F/out" 2>&1; check "$?:$(cat "$F/out")" "0:fetch-meter: demo — no reading (this head's linux-tools.sh marks none)" "no marks (a head before the meter): one line, never a failure"
  env -u RUNNER_TEMP -u FETCH_METER_DIR bash "$FM" mark x > /dev/null 2>&1; check "$?" "2" "a mark with no state folder: refused, never written at the root"
  # a TERM sent to the wrapper alone reaches the tool it waits on
  printf '#!/bin/sh\ntrap "echo got-term > %s/term; exit 0" TERM\necho $$ > %s/pid\nsleep 30 &\nwait\n' "$F" "$F" > "$F/real/pip"; chmod +x "$F/real/pip"
  mkdir -p "$F/st"; fm shims > /dev/null
  (env PATH="$F/st/bin:$F/real:/usr/bin:/bin" FETCH_METER_NET="$F/net" pip install x > /dev/null 2>&1 & echo $! > "$F/wpid"; wait) &
  for _ in $(seq 50); do [ -s "$F/pid" ] && break; sleep 0.1; done
  kill -TERM "$(cat "$F/wpid")" 2>/dev/null; wait
  check "$(cat "$F/term" 2>/dev/null)" "got-term" "a TERM to a wrapper reaches the tool it waits on"
  # a background child starts with INT ignored, which a Python tool keeps: the wrapper puts it back (perl), so a
  # forwarded INT reaches it (the build review, round 1)
  printf '#!/usr/bin/env python3\nimport signal\nprint(signal.getsignal(signal.SIGINT) is signal.default_int_handler)\n' > "$F/real/pip3"
  chmod +x "$F/real/pip3"; fm shims > /dev/null
  check "$(env PATH="$F/st/bin:$F/real:/usr/bin:/bin" FETCH_METER_NET="$F/net" pip3 < /dev/null)" "$(command -v perl > /dev/null && echo True || echo False)" "…and an INT reaches a Python tool, its handler its own"
  # the walk to the real tool passes over any meter's wrapper: its own folder spelt with a trailing slash, and a
  # nested run's folder of the same tool (the build review, round 1: either looped wrapper to wrapper)
  check "$(env PATH="$F/st/bin/:$F/real:/usr/bin:/bin" FETCH_METER_NET="$F/net" npm 0 x < /dev/null)" "real npm 0 x <>" "a wrapper on its folder spelt another way: the real tool, never itself"
  mkdir -p "$F/st2"; inner="$(env FETCH_METER_DIR="$F/st2" PATH="$F/st/bin:$F/real:/usr/bin:/bin" bash "$FM" shims)"
  # bounded from outside (a Mac has no timeout): a loop would fork until the limit
  check "$(python3 -c 'import subprocess, sys
try:
    r = subprocess.run(sys.argv[1:], timeout=20, capture_output=True, text=True, stdin=subprocess.DEVNULL); print(r.stdout, end="")
except subprocess.TimeoutExpired:
    print("timed out")' env PATH="$inner:$F/st/bin:$F/real:/usr/bin:/bin" FETCH_METER_NET="$F/net" npm 0 y)" "real npm 0 y <>" "…and under a nested run's wrappers of the same tool: the real tool once"
  # the report takes from the suite's bytes only its own outermost calls: a tools-step install is flagged once, by
  # the tools step's line, and a nested call is its caller's (the build review, round 1)
  netf 1000000 2000; cp "$F/net" "$F/st/start"; : > "$F/st/named"
  { echo "checkout 1000000 2000"; echo "tools 51000000 2000"; echo "suite 81000000 2000"; } > "$F/st/marks"
  printf 'npm\t50000000\tinstall -g --prefix /c/claude-code-9.9.9\t1\t1\nnpm\t4000000\trun check\t2\t1\nnpm\t4000000\trun compile\t2\t2\n' > "$F/st/named"
  BAKED=/opt/x fm report demo > "$F/out" 2>&1
  check "$(grep -o 'named=[0-9]*' "$F/out"):$(grep -c '^::warning' "$F/out")" "named=4000000:3" "a tools-step install and a nested call: the suite's own outermost call alone taken, three flags"
  grep -q '^::warning title=job-time install (demo)::linux-tools.sh downloaded 47.7 MB' "$F/out"; check "$?" "0" "…the install flagged once, by the tools step"
  check "$(grep -c '::npm install -g' "$F/out")" "0" "…never again by its call"
  grep -q '^::warning title=job-time download (demo)::the suite downloaded 24.8 MB through no package manager' "$F/out"; check "$?" "0" "…the suite's own unnamed bytes still flagged"
  grep -qx '    npm run compile: 3.8 MB (downloaded at job time)' "$F/out"; check "$?" "0" "…and the nested call listed under its caller"
  WFL="$M/../../.github/workflows/check-linux.yml"
  if [ -f "$WFL" ]; then
    grep -qF 'cat /proc/net/dev > "$RUNNER_TEMP/fetch-meter/start"' "$WFL"; check "$?" "0" "check-linux.yml reads the counters before any checkout"
    grep -qF 'bash "$d/fetch-meter.sh" report "${{ matrix.id }}"' "$WFL"; check "$?" "0" "…and reports after the suite, whatever its verdict"
  else echo "  skip the twin has no check-linux.yml"; fi
  # the suite's exit is the step's, in both workflows: the share.sh line keeps its code, the meter's two lines follow
  # it and never fail the step, and the step ends on that code (the landing review: a grep of `exit "$rc"` alone
  # matched gather's last line, and the nightly had no case)
  cat > "$F/exitshape.py" <<'PY'
import sys, yaml
import os
for path, job in ((sys.argv[1], "suite"), (sys.argv[2], "nightly-linux")):
    if not os.path.exists(path):   # the twin publishes check.yml, never check-linux.yml
        print(job, "skip"); continue
    run = yaml.safe_load(open(path))["jobs"][job]["steps"][-1]["run"]
    ls = [x.strip() for x in run.strip().splitlines() if x.strip() and not x.strip().startswith("#")]
    i = next((k for k, x in enumerate(ls) if "share.sh" in x and "linux" in x), -1)
    ok = (i >= 0 and ls[i].startswith("rc=0;") and ls[i].endswith("|| rc=$?") and ls[-1] == 'exit "$rc"'
          and any("fetch-meter.sh" in x and "mark suite || true" in x for x in ls[i + 1:-1])
          and any("fetch-meter.sh" in x and "report" in x and x.endswith("|| true") for x in ls[i + 1:-1]))
    print(job, "ok" if ok else "bad")
PY
  check "$(python3 "$F/exitshape.py" "$WFL" "$(dirname "$WFL")/check.yml" 2>&1 | tr '\n' ' ')" "$([ -f "$WFL" ] && echo "suite ok" || echo "suite skip") nightly-linux ok " "…the suite's own exit the step's, in check-linux.yml and the nightly"
fi

echo "check-linux.yml: the suites' runs-on from CI_LINUX_RUNS_ON, ubuntu-latest by default (linux-runner)"
WF="$M/../../.github/workflows/check-linux.yml"
if [ -f "$WF" ]; then
  python3 - "$WF" > "$T/out" 2>&1 <<'PY'
import json, re, sys, yaml
d = yaml.safe_load(open(sys.argv[1]))
ro = d["jobs"]["suite"]["runs-on"]
print(ro)
m = re.fullmatch(r"\$\{\{ fromJSON\(matrix\.runs_on \|\| vars\.(\w+) \|\| '(.*)'\) \}\}", ro)
name, default = m.group(1), m.group(2)
# GitHub's `||` takes the variable unless it is unset or empty, and fromJSON parses what it gets
for v in ({}, {name: ""}, {name: '["self-hosted","Linux","linux-share"]'}):
    print(json.dumps(json.loads(v.get(name) or default)))
PY
  check "$(sed -n 1p "$T/out")" "\${{ fromJSON(matrix.runs_on || vars.CI_LINUX_RUNS_ON || '\"ubuntu-latest\"') }}" "the suite job's runs-on reads the temporary override, then the repository variable"
  check "$(sed -n 2,4p "$T/out" | tr '\n' '|')" '"ubuntu-latest"|"ubuntu-latest"|["self-hosted", "Linux", "linux-share"]|' "…unset or empty: GitHub's hosted ubuntu-latest; set: the runner's labels"
  # heavy-suites-fast: a matrix value ahead of the variable is still a variable route to the tool, so caps judges
  # the Linux jobs by CI_LINUX_RUNS_ON as before; the matrix-led form is also listed unread (its rows may name any
  # label), and it is the only unread runs-on of this repo's workflows
  check "$(python3 -c 'import importlib.machinery as m, importlib.util as u, sys; l=m.SourceFileLoader("cp", sys.argv[1]); c=u.module_from_spec(u.spec_from_loader("cp", l)); l.exec_module(c); import glob; t=[(f, open(f).read()) for f in sorted(glob.glob(sys.argv[2] + "/.github/workflows/*.yml"))]; print(c.by_variable("${{ fromJSON(matrix.runs_on || vars.CI_LINUX_RUNS_ON || '"'"'\"ubuntu-latest\"'"'"') }}"), c.by_variable("${{ fromJSON(matrix.runs_on) }}"), c.by_variable("${{ fromJSON(matrix.box || vars.CI_RUNS_ON) }}"), c.by_variable("${{ matrix.runs_on || vars.CI_RUNS_ON }}"), sorted({v.startswith("${{ fromJSON(matrix.runs_on || vars.") for _, v, labels, _ in c.literal_runs_on(t) if labels is None}))' "$CP" "$M/../..")" \
    "True False False False [True]" "…matrix.runs_on ahead of the variable reads as the variable's route; alone, another key or outside fromJSON it does not; only the matrix-led form is unread"
  # …so a matrix-led runs-on whose rows name gpu keeps caps' refusal to take gpu off its only runner (main's guard)
  cat > "$T/gpu.py" <<'PY'
import importlib.machinery as m, importlib.util as u, sys
l = m.SourceFileLoader("cp", sys.argv[1]); c = u.module_from_spec(u.spec_from_loader("cp", l)); l.exec_module(c)
wf = ("jobs:\n  t:\n    runs-on: ${{ fromJSON(matrix.runs_on || vars.CI_RUNS_ON) }}\n    strategy:\n      matrix:\n"
      "        id: [a, b]\n        include:\n          - id: b\n            runs_on: '[\"self-hosted\",\"gpu\"]'\n")
c.load_caps = lambda: {"box1": ["linux-share"]}
c.slug = lambda repo: "o/r"
lab = lambda n, t="custom": {"name": n, "type": t}
c.runners_of = lambda s: ([{"id": 1, "name": "box1", "labels": [lab("self-hosted", "read-only"), lab("Linux", "read-only"),
                                                                 lab("gpu"), lab("linux-share")]}], None)
c.variable = lambda s, name, timeout=None: ('["self-hosted","linux-share"]', None)
try:
    c.caps(".", True, texts=[("gpu.yml", wf)])
    print("written")
except c.Refusal as e:
    print("refused" if "names gpu" in str(e) else "refused otherwise: %s" % e)
PY
  check "$(python3 "$T/gpu.py" "$CP" 2>&1 | tail -1)" "refused" "…a matrix-led runs-on whose rows name gpu: caps refuses to take gpu off its only runner"
  # ci-solid S3 (heavy-routing-left 1, 4): matrix-led runs-on scans only that job's strategy.matrix (not comments
  # elsewhere in check.yml/check-linux.yml), caps protects linux-fast.json's active capability, and ShareCtx.left
  # checks every routed pool (lane+labels and lane+rest_labels).
  cat > "$T/s3_matrix.py" <<'PY'
import datetime, glob, importlib.machinery as m, importlib.util as u, json, os, pathlib, subprocess, sys, tempfile
l = m.SourceFileLoader("cp", sys.argv[1]); c = u.module_from_spec(u.spec_from_loader("cp", l)); l.exec_module(c)
root = sys.argv[2]
texts = [(os.path.basename(f), open(f).read()) for f in sorted(glob.glob(root + "/.github/workflows/*.yml"))]
scans = [scan for _, _, labels, scan in c.literal_runs_on(texts) if labels is None]
assert scans and all(not c.names_label(s, "browser") and not c.names_label(s, "whole-line") for s in scans), scans

# Non-JSON PyYAML values (dates, mixed bool/str keys) in runs-on or strategy.matrix fail closed to full text.
for wf_bad, parsed_bad in (
    ("jobs:\n  t:\n    runs-on: ${{ matrix.os }}\n    strategy:\n      matrix:\n        release: [2026-12-01]\n",
     {"jobs": {"t": {"runs-on": "${{ matrix.os }}", "strategy": {"matrix": {"release": [datetime.date(2026, 12, 1)]}}}}}),
    ("jobs:\n  t:\n    runs-on: [self-hosted, 2026-12-01, '${{ matrix.pool }}']\n",
     {"jobs": {"t": {"runs-on": ["self-hosted", datetime.date(2026, 12, 1), "${{ matrix.pool }}"]}}}),
    ("jobs:\n  t:\n    runs-on: ${{ matrix.os }}\n    strategy:\n      matrix:\n        true: yes\n        os: [self-hosted, gpu]\n",
     {"jobs": {"t": {"runs-on": "${{ matrix.os }}", "strategy": {"matrix": {True: True, "os": ["self-hosted", "gpu"]}}}}}),
):
    m_ro = c.RUNS_ON_LINE.search(wf_bad)
    assert c.matrix_scan_text(wf_bad, m_ro, parsed_bad) == wf_bad
    rows_bad = c.literal_runs_on([("bad.yml", wf_bad)])
    assert len(rows_bad) == 1 and rows_bad[0][2] is None and rows_bad[0][3] == wf_bad, rows_bad

# Retiring browser and whole-line succeeds despite comments outside strategy.matrix.
wf_retire = (
    "# comment naming browser and whole-line\n"
    "jobs:\n"
    "  suite:\n"
    "    runs-on: ${{ fromJSON(matrix.runs_on || vars.CI_LINUX_RUNS_ON || '\"ubuntu-latest\"') }}\n"
    "    strategy:\n"
    "      matrix:\n"
    "        id: ${{ fromJSON(needs.trigger.outputs.ids) }}\n"
    "        include: ${{ fromJSON(needs.trigger.outputs.routing || '[]') }}\n"
    "    steps:\n"
    "      - run: echo browser whole-line\n"
)
lab = lambda n, t="custom": {"name": n, "type": t}
c.slug = lambda repo: "o/r"
with tempfile.TemporaryDirectory() as td:
    ci = pathlib.Path(td) / ".github/ci"
    ci.mkdir(parents=True)
    (ci / "linux-ids").write_text("wharf\natlas\n")
    (ci / "linux-capabilities").write_text("linux-heavy\n")
    (ci / "linux-fast.json").write_text(json.dumps({"enabled": True, "suites": ["wharf"], "labels": ["linux-heavy"], "rest_labels": []}))
    c.load_caps = lambda: {"box1": ["linux-share", "linux-heavy"]}
    c.runners_of = lambda s: ([{"id": 1, "name": "box1", "status": "online", "labels": [
        lab("self-hosted", "read-only"), lab("Linux", "read-only"),
        lab("linux-share"), lab("linux-heavy"), lab("browser"), lab("whole-line")]}], None)
    vars_map = {"CI_LINUX_RUNS_ON": '["self-hosted","Linux","linux-share"]', "CI_LINUX_ROUTING": None}
    c.variable = lambda s, name, timeout=None: (vars_map.get(name), None)
    c.caps(td, True, texts=[("check-linux.yml", wf_retire)])
    # Dropping linux-heavy while linux-fast.json asks for it is refused.
    c.load_caps = lambda: {"box1": ["linux-share"]}
    try:
        c.caps(td, True, texts=[("check-linux.yml", wf_retire)])
        raise AssertionError("dropping active linux-heavy should be refused")
    except c.Refusal as e:
        assert "linux-fast.json" in str(e), str(e)
    # Setting CI_LINUX_ROUTING=off allows dropping linux-heavy.
    vars_map["CI_LINUX_ROUTING"] = "off"
    c.caps(td, True, texts=[("check-linux.yml", wf_retire)])

    # When workflows match origin/main and only linux-fast.json differs (disabled locally, enabled on origin/main),
    # caps and install's caps(..., texts=texts) still refuse dropping origin/main's active capability.
    orig = pathlib.Path(td) / "orig"
    work = pathlib.Path(td) / "work"
    (orig / ".github/workflows").mkdir(parents=True)
    (orig / ".github/ci").mkdir(parents=True)
    (orig / ".github/workflows/check-linux.yml").write_text(wf_retire)
    (orig / ".github/ci/linux-ids").write_text("wharf\natlas\n")
    (orig / ".github/ci/linux-capabilities").write_text("linux-heavy\n")
    (orig / ".github/ci/linux-fast.json").write_text(json.dumps({"enabled": True, "suites": ["wharf"], "labels": ["linux-heavy"], "rest_labels": []}))
    git_id = ["-c", "user.name=Test", "-c", "user.email=t@t"]
    subprocess.run(["git", "-C", str(orig), *git_id, "init", "-q", "-b", "main"], check=True, timeout=15)
    subprocess.run(["git", "-C", str(orig), *git_id, "add", "."], check=True, timeout=15)
    subprocess.run(["git", "-C", str(orig), *git_id, "commit", "-q", "-m", "init"], check=True, timeout=15)
    subprocess.run(["git", "clone", "-q", str(orig), str(work)], check=True, timeout=15)
    (work / ".github/ci/linux-fast.json").write_text(json.dumps({"enabled": False, "suites": ["wharf"], "labels": ["linux-heavy"], "rest_labels": []}))
    vars_map["CI_LINUX_ROUTING"] = None
    wfs = c.workflows(str(work), remote=True)
    assert [f for f, _ in wfs] == ["check-linux.yml"] and wfs.remote_ref == "origin/main", (wfs, getattr(wfs, "remote_ref", None))
    for call_texts in (None, wfs):
        try:
            c.caps(str(work), True, texts=call_texts)
            raise AssertionError("dropping origin/main active linux-heavy should be refused")
        except c.Refusal as e:
            assert "linux-fast.json (origin/main)" in str(e), str(e)

    # caps fails closed (Refusal) when git show or git ls-tree errors on origin/main's .github/ci/,
    # or when local linux-fast.json raises OSError, while genuinely absent .github/ci/ on origin/main passes.
    orig_sub_run = c.subprocess.run
    def fail_show(cmd, *a, **kw):
        if len(cmd) >= 4 and cmd[3] == "show" and "linux-fast.json" in cmd[4]:
            return subprocess.CompletedProcess(cmd, 128, "", "fatal: unable to read blob object")
        return orig_sub_run(cmd, *a, **kw)
    c.subprocess.run = fail_show
    try:
        try:
            c.caps(str(work), True, texts=wfs)
            raise AssertionError("git show read error on origin/main linux-fast.json must raise Refusal")
        except c.Refusal as e:
            assert "origin/main:.github/ci/linux-fast.json" in str(e), str(e)
    finally:
        c.subprocess.run = orig_sub_run

    def fail_lstree(cmd, *a, **kw):
        if len(cmd) >= 4 and cmd[3] == "ls-tree":
            return subprocess.CompletedProcess(cmd, 128, "", "fatal: bad object origin/main")
        return orig_sub_run(cmd, *a, **kw)
    c.subprocess.run = fail_lstree
    try:
        try:
            c.caps(str(work), True, texts=wfs)
            raise AssertionError("git ls-tree read error on origin/main .github/ci/ must raise Refusal")
        except c.Refusal as e:
            assert "origin/main's .github/ci/" in str(e), str(e)
    finally:
        c.subprocess.run = orig_sub_run

    # Dangling local symlink for linux-fast.json raises Refusal under strict caps, while R19 non-strict returns None.
    bad_local = pathlib.Path(td) / "bad_local"
    (bad_local / ".github/ci").mkdir(parents=True)
    os.symlink(str(bad_local / "missing-target"), str(bad_local / ".github/ci/linux-fast.json"))
    assert c.load_linux_routing(str(bad_local)) is None
    try:
        c.caps(str(bad_local), True, texts=[("check-linux.yml", wf_retire)])
        raise AssertionError("unreadable local linux-fast.json must raise Refusal in caps")
    except c.Refusal as e:
        assert "linux-fast.json" in str(e), str(e)

    # A dangling or looping .github/ci link, or an unreadable .github/ci folder, is no absent policy: strict caps
    # refuses (ci-solid S3's fix round), while a plain repo with no .github/ci still reads as absent.
    def strict_refuses(repo, why):
        try:
            c.caps(str(repo), True, texts=[("check-linux.yml", wf_retire)])
            raise AssertionError(why)
        except c.Refusal as e:
            assert "linux-fast.json" in str(e), str(e)
    dang_ci = pathlib.Path(td) / "dang_ci"
    (dang_ci / ".github").mkdir(parents=True)
    os.symlink(str(dang_ci / "nowhere"), str(dang_ci / ".github/ci"))
    assert c.load_linux_routing(str(dang_ci)) is None
    strict_refuses(dang_ci, "a dangling .github/ci link must raise Refusal in caps")
    loop_ci = pathlib.Path(td) / "loop_ci"
    (loop_ci / ".github").mkdir(parents=True)
    os.symlink(str(loop_ci / ".github/ci"), str(loop_ci / ".github/ci"))
    strict_refuses(loop_ci, "a looping .github/ci link must raise Refusal in caps")
    if os.geteuid() != 0:
        shut_ci = pathlib.Path(td) / "shut_ci"
        (shut_ci / ".github/ci").mkdir(parents=True)
        (shut_ci / ".github/ci/linux-fast.json").write_text("{}")
        os.chmod(str(shut_ci / ".github/ci"), 0)
        try:
            strict_refuses(shut_ci, "an unreadable .github/ci folder must raise Refusal in caps")
        finally:
            os.chmod(str(shut_ci / ".github/ci"), 0o755)
    no_ci = pathlib.Path(td) / "no_ci"
    no_ci.mkdir()
    assert c._read_ci_blob(str(no_ci), "linux-fast.json", strict=True) == (None, False)
    (no_ci / ".github").write_text("a file where the folder belongs")
    assert c._read_ci_blob(str(no_ci), "linux-fast.json", strict=True) == (None, False)

    # Genuinely absent .github/ci/ on origin/main is not an error in caps.
    no_ci_orig = pathlib.Path(td) / "no_ci_orig"
    no_ci_work = pathlib.Path(td) / "no_ci_work"
    (no_ci_orig / ".github/workflows").mkdir(parents=True)
    (no_ci_orig / ".github/workflows/check-linux.yml").write_text(wf_retire)
    subprocess.run(["git", "-C", str(no_ci_orig), *git_id, "init", "-q", "-b", "main"], check=True, timeout=15)
    subprocess.run(["git", "-C", str(no_ci_orig), *git_id, "add", "."], check=True, timeout=15)
    subprocess.run(["git", "-C", str(no_ci_orig), *git_id, "commit", "-q", "-m", "init"], check=True, timeout=15)
    subprocess.run(["git", "clone", "-q", str(no_ci_orig), str(no_ci_work)], check=True, timeout=15)
    c.caps(str(no_ci_work), True, texts=c.workflows(str(no_ci_work), remote=True))

    # ShareCtx.left checks lane+labels and lane+rest_labels (heavy-routing-left 4).
    (pathlib.Path(td) / ".github/workflows").mkdir(parents=True, exist_ok=True)
    (pathlib.Path(td) / ".github/workflows/check-linux.yml").write_text(wf_retire)
    lane = {"name": "lx", "self_hosted": True, "runs_on": ["self-hosted", "Linux", "linux-share"]}
    mk = lambda name, status, extra: {"id": 1, "name": name, "status": status, "busy": False,
                                      "labels": [lab("self-hosted", "read-only"), lab("Linux", "read-only"),
                                                 lab("linux-share")] + [lab(x) for x in extra]}
    c.refuse_forks = lambda s, why: None

    # (a) ARM64 heavy + X64 rest_labels: ARM64 alone fails; both online passes; X64 offline refused.
    (ci / "linux-fast.json").write_text(json.dumps({"enabled": True, "suites": ["wharf"], "labels": ["ARM64"], "rest_labels": ["X64"]}))
    vars_map["CI_LINUX_ROUTING"] = None
    c.runners_of = lambda s: ([mk("r-arm", "online", ["ARM64"])], None)
    left, why = c.ShareCtx(td, "o/r", {}, {}, None, 1000.0).left(lane)
    assert left is None and "X64" in why, (left, why)
    c.runners_of = lambda s: ([mk("r-arm", "online", ["ARM64"]), mk("r-x64", "online", ["X64"])], None)
    left, why = c.ShareCtx(td, "o/r", {}, {}, None, 1000.0).left(lane)
    assert left == c.RUNNER_LEFT and "ARM64" in why and "X64" in why, (left, why)
    c.runners_of = lambda s: ([mk("r-arm", "online", ["ARM64"]), mk("r-x64", "offline", ["X64"])], None)
    left, why = c.ShareCtx(td, "o/r", {}, {}, None, 1000.0).left(lane)
    assert left is None and "X64" in why and "offline" in why, (left, why)

    # (b) linux-heavy capability: bare runner alone fails; linux-heavy runner passes; CI_LINUX_ROUTING=off passes on bare.
    (ci / "linux-fast.json").write_text(json.dumps({"enabled": True, "suites": ["wharf"], "labels": ["linux-heavy"], "rest_labels": []}))
    c.runners_of = lambda s: ([mk("r-bare", "online", [])], None)
    left, why = c.ShareCtx(td, "o/r", {}, {}, None, 1000.0).left(lane)
    assert left is None and "linux-heavy" in why, (left, why)
    c.runners_of = lambda s: ([mk("r-heavy", "online", ["linux-heavy"])], None)
    left, why = c.ShareCtx(td, "o/r", {}, {}, None, 1000.0).left(lane)
    assert left == c.RUNNER_LEFT and "linux-heavy" in why, (left, why)
    vars_map["CI_LINUX_ROUTING"] = "off"
    c.runners_of = lambda s: ([mk("r-bare", "online", [])], None)
    left, why = c.ShareCtx(td, "o/r", {}, {}, None, 1000.0).left(lane)
    assert left == c.RUNNER_LEFT, (left, why)

    # Non-CI_LINUX_RUNS_ON dynamic matrix (needs.*.outputs) fails closed to whole workflow so producer-job labels stay guarded.
    wf_dyn = (
        "jobs:\n"
        "  plan:\n"
        "    runs-on: ubuntu-latest\n"
        "    steps:\n"
        '      - run: echo \'rows=[{"id":"a","os":["self-hosted","gpu"]}]\'\n'
        "  work:\n"
        "    needs: plan\n"
        "    runs-on: ${{ matrix.os }}\n"
        "    strategy:\n"
        "      matrix:\n"
        "        include: ${{ fromJSON(needs.plan.outputs.rows) }}\n"
        "    steps:\n"
        "      - run: echo ok\n"
    )
    c.load_caps = lambda: {"box1": ["linux-share"]}
    c.runners_of = lambda s: ([{"id": 1, "name": "box1", "status": "online", "labels": [
        lab("self-hosted", "read-only"), lab("Linux", "read-only"), lab("linux-share"), lab("gpu")]}], None)
    try:
        c.caps(td, True, texts=[("dyn.yml", wf_dyn)])
        raise AssertionError("dropping gpu referenced by dynamic needs.*.outputs matrix producer should be refused")
    except c.Refusal as e:
        assert "names gpu" in str(e), str(e)

    # (c) broken policy (R19 fallback) falls back to bare lane in ShareCtx.left too.
    vars_map["CI_LINUX_ROUTING"] = None
    (ci / "linux-fast.json").write_text("{broken")
    left, why = c.ShareCtx(td, "o/r", {}, {}, None, 1000.0).left(lane)
    assert left == c.RUNNER_LEFT, (left, why)

    # (d) unread CI_LINUX_ROUTING: skipped when online runners cover routed pools; otherwise preserves offline grace
    # and stops pick_share_on from flipping off or moving a running lane.
    (ci / "linux-fast.json").write_text(json.dumps({"enabled": True, "suites": ["wharf"], "labels": ["linux-heavy"], "rest_labels": []}))
    routing_reads = []
    def var_unread(s, name, timeout=None):
        if name == "CI_LINUX_ROUTING":
            routing_reads.append(name)
            return None, "HTTP 502 Bad Gateway"
        return vars_map.get(name), None
    c.variable = var_unread
    c.runners_of = lambda s: ([mk("r-heavy", "online", ["linux-heavy"])], None)
    ctx_ok = c.ShareCtx(td, "o/r", {}, {}, None, 1000.0)
    left, why = ctx_ok.left(lane)
    assert left == c.RUNNER_LEFT and not routing_reads, (left, why, routing_reads)

    c.runners_of = lambda s: ([mk("r-bare", "online", [])], None)
    ctx_err = c.ShareCtx(td, "o/r", {}, {}, None, 1000.0)
    ctx_err.offline = {"lx": 900.0}
    left, why = ctx_err.left(lane)
    assert left is None and "CI_LINUX_ROUTING" in why and "HTTP 502" in why, (left, why)
    assert ctx_err.offline == {"lx": 900.0} and not ctx_err.changed and "lx" in ctx_err.routing_unread, (
        ctx_err.offline, ctx_err.changed, ctx_err.routing_unread)

    # pick_share_on leaves an active self-hosted lane alone (neither flips CI_LINUX_ELSEWHERE off nor moves to hosted).
    (pathlib.Path(td) / ".github/workflows/check-linux.yml").write_text(
        "# PROJECT: ${{ vars.CI_LINUX_TARGET }}\n" + wf_retire)
    vars_map["CI_LINUX_ELSEWHERE"] = "true"
    vars_map["CI_LINUX_TARGET"] = "actions"
    vars_map["CI_LINUX_RUNS_ON"] = json.dumps(lane["runs_on"])
    lx_row = {"name": "lx", "provider": "actions", "self_hosted": True, "runs": ["linux"],
              "projects": {"o/r": "actions"}, "runs_on": lane["runs_on"], "account": "lx"}
    gh_row = {"name": "gh", "provider": "actions", "self_hosted": False, "runs": ["linux"],
              "projects": {"o/r": "actions"}, "runs_on": "ubuntu-latest", "account": "gh"}
    orig_req, orig_move = c.requires_share, c.share_move
    moves = []
    c.requires_share = lambda s, b: (True, "")
    c.share_move = lambda *a, **kw: (moves.append(a), False)[1]
    gh_budget = {"gh": {"cap": 2000, "reserve": 0.1, "margin": 0.0, "unit": "min", "week_share": 0}}
    gh_usage = {"gh": {"state": "ok", "month_used": 100, "week_used": 100, "net_amount": 0}}
    try:
        for test_rows in ([lx_row], [lx_row, gh_row]):
            ctx_pick = c.ShareCtx(td, "o/r", gh_budget, gh_usage, None, 1000.0)
            ctx_pick.offline = {"lx": 900.0}
            bad = c.pick_share_on(td, "o/r", "CI_LINUX_ELSEWHERE", test_rows, ctx_pick, False, False, 1000.0)
            assert bad is False and ctx_pick.after is True and ctx_pick.offline == {"lx": 900.0} and not moves, (
                bad, ctx_pick.after, ctx_pick.offline, moves)
        # Also when CI_LINUX_TARGET is unread (perr) beside unread CI_LINUX_ROUTING: nothing flips off.
        c.variable = lambda s, name, timeout=None: (
            (None, "HTTP 502 Bad Gateway") if name in ("CI_LINUX_ROUTING", "CI_LINUX_TARGET")
            else (vars_map.get(name), None))
        for test_rows in ([lx_row], [lx_row, gh_row]):
            ctx_pick = c.ShareCtx(td, "o/r", gh_budget, gh_usage, None, 1000.0)
            ctx_pick.offline = {"lx": 900.0}
            bad = c.pick_share_on(td, "o/r", "CI_LINUX_ELSEWHERE", test_rows, ctx_pick, False, False, 1000.0)
            assert bad is False and ctx_pick.after is True and ctx_pick.offline == {"lx": 900.0} and not moves, (
                bad, ctx_pick.after, ctx_pick.offline, moves)

        # Bare lane non-viable (no runner registered, or offline past SHARE_GRACE): never queries CI_LINUX_ROUTING,
        # never marks routing_unread, and pick_share_on moves to eligible hosted gh (or flips off alone).
        c.variable = var_unread
        for runners_case, init_off, expect_substr in (
            ([], {"lx": 900.0}, "no runner labelled"),
            ([mk("r-bare", "offline", [])], {"lx": 1000.0 - 33 * 60}, "offline 33 min: gone"),
        ):
            routing_reads.clear()
            moves.clear()
            c.runners_of = lambda s, r=runners_case: (r, None)
            ctx_dead = c.ShareCtx(td, "o/r", gh_budget, gh_usage, None, 1000.0)
            ctx_dead.offline = dict(init_off)
            left, why = ctx_dead.left(lane)
            assert left is None and expect_substr in why and not routing_reads and not ctx_dead.routing_unread, (
                left, why, routing_reads, ctx_dead.routing_unread)
            # With hosted gh eligible, pick_share_on moves off the dead self-hosted lane onto gh.
            ctx_move = c.ShareCtx(td, "o/r", gh_budget, gh_usage, None, 1000.0)
            ctx_move.offline = dict(init_off)
            bad = c.pick_share_on(td, "o/r", "CI_LINUX_ELSEWHERE", [lx_row, gh_row], ctx_move, False, False, 1000.0)
            assert bad is False and ctx_move.after is True and len(moves) == 1 and moves[0][1]["name"] == "gh" and not routing_reads, (
                bad, ctx_move.after, moves, routing_reads)
            # Alone, pick_share_on flips CI_LINUX_ELSEWHERE off.
            moves.clear()
            ctx_off = c.ShareCtx(td, "o/r", gh_budget, gh_usage, None, 1000.0)
            ctx_off.offline = dict(init_off)
            bad = c.pick_share_on(td, "o/r", "CI_LINUX_ELSEWHERE", [lx_row], ctx_off, False, False, 1000.0)
            assert bad is False and ctx_off.after is False and not routing_reads and not ctx_off.routing_unread, (
                bad, ctx_off.after, routing_reads, ctx_off.routing_unread)

        # Bare and heavy runners both registered & offline within grace on the running lane: returns RUNNER_LEFT
        # directly without querying CI_LINUX_ROUTING.
        routing_reads.clear()
        c.runners_of = lambda s: ([mk("r-heavy", "offline", ["linux-heavy"])], None)
        ctx_grace = c.ShareCtx(td, "o/r", gh_budget, gh_usage, None, 1000.0)
        ctx_grace.on, ctx_grace.at = True, lambda l: l["name"] == "lx"
        ctx_grace.offline = {"lx": 1000.0 - 5 * 60}
        left, why = ctx_grace.left(lane)
        assert left == c.RUNNER_LEFT and "offline 5 min" in why and not routing_reads, (left, why, routing_reads)
    finally:
        c.requires_share, c.share_move = orig_req, orig_move
print("s3-ok")
PY
  check "$(python3 "$T/s3_matrix.py" "$CP" "$M/../.." 2>&1 | tail -1)" "s3-ok" "…matrix-led scan skips comments, caps guards linux-heavy, ShareCtx.left checks routed pools"
  check "$(grep -c 'export HOME="$RUNNER_TEMP/home" TMPDIR="$RUNNER_TEMP/tmp"' "$WF")" "1" "…a self-hosted job's suite step keeps to the job's own HOME and TMPDIR"
  check "$(python3 -c 'import importlib.machinery as m, importlib.util as u, sys; l=m.SourceFileLoader("cp", sys.argv[1]); c=u.module_from_spec(u.spec_from_loader("cp", l)); l.exec_module(c); print(c.LINUX_RUNS_VAR, c.trigger_reads_runs_on(sys.argv[2]))' "$CP" "$M/../..")" \
    "CI_LINUX_RUNS_ON True" "…the variable the pick moves, which it reads this checkout's workflow for"
else
  echo "  skip the twin has no check-linux.yml"
fi

echo "linux-tools.sh on a persistent runner: no sudo, the job's own HOME, Node and the CLI kept (linux-runner)"
LTS="$M/../../.github/ci/linux-tools.sh"
if [ ! -f "$LTS" ]; then
  echo "  skip no .github/ci/linux-tools.sh here"
elif [ "$(uname -s)" != Linux ] || ! command -v xz > /dev/null || ! /usr/bin/python3 -c 'import yaml' 2> /dev/null; then
  echo "  skip linux-tools.sh runs on Linux, with xz and the system python3's PyYAML"
else
  # a runner whose image bakes the tools (ci-download) exports their cache and seed to every job, this suite's too:
  # these cases build their own cache, so the runner's would answer in its place (nine cases red in the image, 2026-11-30)
  unset REGATTA_LINUX_CACHE CI_CHECKOUT_SEED
  LT="$T/lt"; LH="$LT/hm"; JH1="$LT/job1/home"; JH2="$LT/job2/home"   # the login's HOME, two jobs' own
  mkdir -p "$LT/stub" "$LT/srv" "$LH" "$LT/cache" "$LT/pkg/node-v22.99.0-linux-a/bin"
  case "$(uname -m)" in aarch64|arm64) NA=arm64 ;; *) NA=x64 ;; esac
  NODE="node-v22.99.0-linux-$NA"; mv "$LT/pkg/node-v22.99.0-linux-a" "$LT/pkg/$NODE"
  printf '#!/bin/sh\necho v22.99.0\n' > "$LT/pkg/$NODE/bin/node"
  # npm as the Node build ships it, first on the script's PATH once Node is in: an install into --prefix
  cat > "$LT/pkg/$NODE/bin/npm" <<'EOF'
#!/usr/bin/env bash
echo "npm $*" >> "$LT_LOG/npm"
prefix=""; while [ $# -gt 0 ]; do [ "$1" = --prefix ] && prefix=$2; shift; done
[ -n "$prefix" ] || prefix="$(dirname "$(dirname "$0")")"
mkdir -p "$prefix/bin"; printf '#!/bin/sh\necho "9.9.9 (Claude Code)"\n' > "$prefix/bin/claude"; chmod +x "$prefix/bin/claude"
EOF
  chmod +x "$LT/pkg/$NODE/bin/node" "$LT/pkg/$NODE/bin/npm"
  (cd "$LT/pkg" && tar -cJf "$LT/srv/$NODE.tar.xz" "$NODE")
  (cd "$LT/srv" && sha256sum "$NODE.tar.xz" > SHASUMS256.txt && echo "0000  node-v22.99.0-win-x64.zip" >> SHASUMS256.txt)
  cat > "$LT/stub/curl" <<'EOF'
#!/usr/bin/env bash
echo "curl $*" >> "$LT_LOG/curl"
out=""; url=""; here=""
while [ $# -gt 0 ]; do case "$1" in -o) out=$2; shift ;; -fsSLO) here=1 ;; http*) url=$1 ;; esac; shift; done
[ -n "$here" ] && out=${url##*/}
cp "$LT_LOG/srv/${url##*/}" "$out"
EOF
  printf '#!/usr/bin/env bash\necho "sudo $*" >> "$LT_LOG/sudo"; exit 1\n' > "$LT/stub/sudo"
  # the quality gate's two binaries (code-quality S3): stand-in archives the stub curl serves, pinned by sum in a
  # table of the case's own (QUALITY_TOOLS_JSON), never the real release
  /usr/bin/python3 - "$LT" <<'PY'
import hashlib, io, json, os, sys, tarfile
lt = sys.argv[1]
tools = {}
for name, version in (("ruff", "1.0"), ("shellcheck", "2.0")):
    path = os.path.join(lt, "srv", "%s-stand-in.tar.gz" % name)
    with tarfile.open(path, "w:gz") as tf:
        data = ("#!/bin/sh\necho %s stand-in\n" % name).encode()
        info = tarfile.TarInfo("%s-x/%s" % (name, name))
        info.size, info.mode = len(data), 0o755
        tf.addfile(info, io.BytesIO(data))
    sha = hashlib.sha256(open(path, "rb").read()).hexdigest()
    asset = {"url": "https://releases.invalid/%s-stand-in.tar.gz" % name, "sha256": sha}
    tools[name] = {"version": version, "sync": [], "assets": {k: asset for k in ("linux-x86_64", "linux-arm64")}}
json.dump({"tools": tools}, open(os.path.join(lt, "tools.json"), "w"))
PY
  # the runner image's websockets, for the system python3 these cases run: a stand-in, unset by the case that lacks it
  mkdir -p "$LT/py/websockets/sync"; echo 'version = "15.0.1"' > "$LT/py/websockets/version.py"
  : > "$LT/py/websockets/__init__.py"; : > "$LT/py/websockets/sync/__init__.py"; echo 'connect = None' > "$LT/py/websockets/sync/client.py"
  export PYTHONPATH="$LT/py"
  for c in jq ruby sqlite3 lsof ps pgrep; do printf '#!/bin/sh\nexit 0\n' > "$LT/stub/$c"; done
  chmod +x "$LT/stub/"*
  ltrun() { # ltrun <job>: linux-tools.sh as job <job> of a self-hosted runner, its own RUNNER_TEMP, one tool cache
    mkdir -p "$LT/job$1"
    (env HOME="$LH" PATH="$LT/stub:$PATH" LT_LOG="$LT" RUNNER_ENVIRONMENT=self-hosted RUNNER_TEMP="$LT/job$1" \
       RUNNER_TOOL_CACHE="$LT/cache" GIT_CONFIG_GLOBAL="$LH/.gitconfig-login" QUALITY_TOOLS_JSON="$LT/tools.json" \
       bash "$LTS" > "$LT/out$1" 2>&1); echo "$?"; }
  LT_LOG="$LT"; export LT_LOG
  check "$(ltrun 1)" "0" "the first job on a persistent runner"
  check "$(grep -c "$NODE.tar.xz" "$LT/curl")" "1" "…Node fetched once, checked against nodejs.org's sums"
  check "$(grep -c 'npm install -g --prefix' "$LT/npm")" "1" "…the CLI installed into a prefix of its own"
  check "$(test -e "$LT/sudo" && echo sudo || echo none)" "none" "…no sudo"
  CLIV="$(grep -Eo '@anthropic-ai/claude-code@[0-9]+(\.[0-9]+)*' "$M/../../.github/workflows/check.yml" | head -1)"; CLIV="${CLIV##*@}"
  check "$(cut -d: -f2,5 "$JH1/.linux-path")" "$LT/cache/regatta-linux/claude-code-$CLIV/bin:$LT/cache/regatta-linux/$NODE/bin" "…the PATH, in the job's own HOME: the kept CLI, then the kept Node"
  check "$(cut -d: -f1 "$JH1/.linux-path")" "$LT/job1/fetch-meter/bin" "…before them the meter's wrappers, the job's own (ci-cache)"
  check "$(ls "$LT/job1/fetch-meter/bin" | grep -c -x npm)" "1" "…npm's among them"
  check "$(cut -d' ' -f1 "$LT/job1/fetch-meter/marks" | tr '\n' ' ')" "checkout tools " "…and the job's phases marked: the checkout's end, the tools step's"
  check "$(cut -f1,3 "$LT/job1/fetch-meter/named" | grep -c "^npm	install -g --prefix")" "1" "…the CLI's install into an image that bakes none named by the meter"
  check "$(cut -d: -f3-4 "$JH1/.linux-path")" "$LT/cache/regatta-linux/quality-tools/ruff-1.0:$LT/cache/regatta-linux/quality-tools/shellcheck-2.0" "…between them the quality gate's ruff and shellcheck, fetched by sum into the tool cache"
  grep -q 'ruff stand-in' "$LT/out1"; check "$?" "0" "…and they run"
  check "$(git config --file "$JH1/.gitconfig" user.name)" "CI" "…git config --global in the job's own file"
  check "$(ls -A "$LH" | tr '\n' ' ')" "" "…the runner login's HOME untouched"
  grep -q '9.9.9 (Claude Code)' "$LT/out1"; check "$?" "0" "…and the CLI runs"
  check "$(ltrun 2)" "0" "the next job on the same runner"
  check "$(grep -c "$NODE.tar.xz" "$LT/curl")" "1" "…Node kept, not fetched again"
  check "$(grep -c 'stand-in.tar.gz' "$LT/curl")" "2" "…nor the quality gate's tools (one fetch each, job 1's)"
  check "$(grep -c 'npm install' "$LT/npm")" "1" "…nor the CLI installed again"
  check "$(grep -c 'kept (' "$LT/out2")" "3" "…each said: Node, the quality tools and the CLI"
  check "$(test -s "$JH2/.linux-path" && echo own || echo none)" "own" "…the PATH in this job's own HOME"
  # the runner image's bake (ci-download, 2026-11-30): REGATTA_LINUX_CACHE names a cache that is already whole, as
  # RUNNER_CONTAINERFILE leaves /opt/regatta-linux, so a fresh container's job downloads and installs nothing
  cp -R "$LT/cache/regatta-linux" "$LT/baked"; : > "$LT/curl"; : > "$LT/npm"; mkdir -p "$LT/jobb"
  (env HOME="$LH" PATH="$LT/stub:$PATH" LT_LOG="$LT" RUNNER_ENVIRONMENT=self-hosted RUNNER_TEMP="$LT/jobb" \
     RUNNER_TOOL_CACHE="$LT/empty-cache" REGATTA_LINUX_CACHE="$LT/baked" GIT_CONFIG_GLOBAL="$LH/.gitconfig-login" \
     QUALITY_TOOLS_JSON="$LT/tools.json" bash "$LTS" > "$LT/outb" 2>&1); check "$?" "0" "a job on an image that bakes the tools"
  check "$(cat "$LT/curl" "$LT/npm" | wc -l | tr -d ' ')" "0" "…downloads and installs nothing: no curl, no npm, not even nodejs.org's sums"
  check "$(grep -c 'kept (' "$LT/outb")" "3" "…Node, the quality tools and the CLI each said kept"
  check "$(test -e "$LT/empty-cache" && echo made || echo none)" "none" "…and the runner's own tool cache untouched"
  if ! env -u PYTHONPATH /usr/bin/python3 -c 'import websockets' 2> /dev/null; then
    mkdir -p "$LT/job4"
    (env -u PYTHONPATH HOME="$LH" PATH="$LT/stub:$PATH" LT_LOG="$LT" RUNNER_ENVIRONMENT=self-hosted RUNNER_TEMP="$LT/job4" \
       RUNNER_TOOL_CACHE="$LT/cache" bash "$LTS" > "$LT/out4" 2>&1); check "$?" "1" "an image without websockets: the job fails"
    grep -q "this runner lacks websockets 14+" "$LT/out4"; check "$?" "0" "…naming it, never a quiet skip of the kick socket's cases"
    check "$(test -e "$LT/sudo" && echo sudo || echo none)" "none" "…and never runs sudo"
  fi
  # lsof and ps/pgrep, which pickup's window probe and the process suites need: an image without either fails at setup
  # (runner-lsof). The script runs on a PATH of its own tools (links to what it calls before and around its `need` check)
  # and the stubs, so a host that ships lsof and ps in /usr/bin still has the case run
  mkdir -p "$LT/min"
  for t in bash dirname mkdir readlink ls head cat env sh tr; do ln -sf "$(command -v $t)" "$LT/min/$t"; done
  for c in lsof ps; do
    rm -f "$LT/stub/$c"
    mkdir -p "$LT/job$c"
    (env HOME="$LH" PATH="$LT/stub:$LT/min" LT_LOG="$LT" RUNNER_ENVIRONMENT=self-hosted RUNNER_TEMP="$LT/job$c" \
       RUNNER_TOOL_CACHE="$LT/cache" /bin/bash "$LTS" > "$LT/out$c" 2>&1); check "$?" "1" "an image without $c: the job fails"
    pkg=$c; [ "$c" != ps ] || pkg=procps
    grep -q "this runner lacks.* $pkg\b.*: add it to the image (ci-provider's RUNNER_CONTAINERFILE) and run --runner install again" "$LT/out$c"; check "$?" "0" "…naming $pkg, and the image it belongs in"
    check "$(test -e "$LT/sudo" && echo sudo || echo none)" "none" "…and never runs sudo or apt-get"
    printf '#!/bin/sh\nexit 0\n' > "$LT/stub/$c"; chmod +x "$LT/stub/$c"
  done
  rm -f "$LT/stub/ruby"
  if env PATH="$LT/stub:/usr/bin:/bin" bash -c 'command -v ruby' > /dev/null; then
    echo "  skip this host has ruby on /usr/bin: the missing-package case needs a host without it"
  else
    mkdir -p "$LT/job3"
    (env HOME="$LH" PATH="$LT/stub:/usr/bin:/bin" LT_LOG="$LT" RUNNER_ENVIRONMENT=self-hosted RUNNER_TEMP="$LT/job3" \
       RUNNER_TOOL_CACHE="$LT/cache" bash "$LTS" > "$LT/out3" 2>&1); check "$?" "1" "a package the runner lacks: the job fails"
    grep -q "this runner lacks ruby: add it to the image (ci-provider's RUNNER_CONTAINERFILE) and run --runner install again" "$LT/out3"; check "$?" "0" "…naming it, and the image it belongs in"
    check "$(test -e "$LT/sudo" && echo sudo || echo none)" "none" "…and never runs sudo or apt-get"
  fi
  unset PYTHONPATH LT_LOG   # the stand-in websockets and the log are this block's: no later case inherits them
fi

echo "the pick: the Linux share on a self-hosted Linux lane (linux-runner, 2026-11-04)"
cp "$LANES" "$T/lanes.lx"; cp "$BUDGETS" "$T/budgets.lx"; cp "$T/gh/rsc.json" "$T/gh/rsc.lx"
cat > "$LANES" <<'EOF'
{"lanes": [
 {"name": "mac", "runs_on": ["self-hosted", "macOS", "laptop"], "runs": ["macos"]},
 {"name": "oauth", "provider": "circleci", "runs": ["linux"], "account": "cci-o", "projects": {"acme/demo": "gh/acme/demo"}},
 {"name": "gha", "runs_on": "ubuntu-latest", "runs": ["linux", "public"], "account": "gh-u", "projects": {"acme/demo": "actions"}},
 {"name": "node", "runs_on": ["self-hosted", "Linux", "linux-share"], "runs": ["linux"], "projects": {"acme/demo": "actions"}}]}
EOF
cat > "$BUDGETS" <<'EOF'
{"reserve": 0.2, "accounts": {"cci-o": {"provider": "circleci", "org_slug": "gh/acme", "month_credits": 30000},
 "cci-a": {"provider": "circleci", "org_slug": "circleci/ORG", "month_credits": 30000},
 "gh-u": {"provider": "github", "user": "acme", "month_minutes": 3000}}}
EOF
STATE="$T/logs/ci-share-runners.json"
MACR='{"id":7,"name":"laptop","status":"online","busy":false,"labels":[{"name":"self-hosted"},{"name":"macOS"},{"name":"ARM64"},{"name":"laptop"}]}'
lxrunners() { # lxrunners online|offline|none: the runner list, the Mac's and the Linux host's runner in that state
  case "$1" in none) echo "{\"total_count\":1,\"runners\":[$MACR]}" ;;
    *) echo "{\"total_count\":2,\"runners\":[$MACR,${LXRUN/online/$1}]}" ;; esac > "$T/gh/runners.json"; }
runs() { python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["value"])' "$T/gh/vars/CI_LINUX_RUNS_ON.json" 2>/dev/null || echo unset; }
lxrepo() { # lxrepo <dir>: tworepo's, its check-linux.yml routing the suites by CI_LINUX_RUNS_ON, the share off,
  # check.yml already on the Mac lane (so the runs-on half writes nothing beside the share)
  tworepo "$1"; printf '    runs-on: ${{ fromJSON(vars.CI_LINUX_RUNS_ON) }}\n' >> "$1/.github/workflows/check-linux.yml"
  echo '{"name":"CI_RUNS_ON","value":"[\"self-hosted\",\"macOS\",\"laptop\"]"}' > "$T/gh/vars/CI_RUNS_ON.json"
  setvar CI_LINUX_ELSEWHERE false; rm -f "$PLOG" "$STATE"; }
NODEL='["self-hosted","Linux","linux-share"]'
R="$T/lxp"; lxrepo "$R"; lxrunners online
gusage 29443 33299 100; "$CP" "$R" --pick > "$T/out" 2>&1; check "$?" "0" "the Linux host's runner online, GitHub's minutes under budget too"
grep -q "share lane node: eligible, a runner labelled self-hosted, Linux, linux-share is online" "$T/out"; check "$?" "0" "…the self-hosted lane judged by its runner, no budget"
grep -qF "share CI_LINUX_RUNS_ON: unset → $NODEL (lane node:" "$T/out"; check "$?" "0" "…taken before the hosted lane: it bills nothing"
grep -q -- "--apply sets CI_LINUX_RUNS_ON to it" "$T/out"; check "$?" "0" "…said, and without --apply nothing written"
check "$(project) $(runs) $(share)" "unset unset false" "…nothing written"
check "$(test -e "$STATE" && echo kept || echo none)" "none" "…nor any sighting kept"
"$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "0" "--apply"
check "$(project) $(runs) $(share)" "actions $NODEL true" "…CI_LINUX_TARGET actions, CI_LINUX_RUNS_ON the lane's labels, CI_LINUX_ELSEWHERE true"
check "$(python3 -c 'import json,sys; print(" ".join(json.loads(l)["variable"] for l in open(sys.argv[1])))' "$PLOG")" \
  "CI_LINUX_TARGET CI_LINUX_RUNS_ON CI_LINUX_ELSEWHERE" "…in that order, the share last, each logged"
check "$(logrow CI_LINUX_RUNS_ON)" "None $NODEL node gh api -X DELETE repos/acme/demo/actions/variables/CI_LINUX_RUNS_ON" "…the runs-on with the DELETE that sends the suites back to ubuntu-latest"
"$CP" "$R" --pick --apply > "$T/out" 2>&1
grep -q "share CI_LINUX_ELSEWHERE: true, stays (lane node: a runner labelled" "$T/out"; check "$?" "0" "a second pick: it stays"
check "$(wc -l < "$PLOG" | tr -d ' ')" "3" "…nothing more written"
check "$(python3 -c 'import importlib.machinery as m, importlib.util as u, sys; l=m.SourceFileLoader("cp", sys.argv[1]); c=u.module_from_spec(u.spec_from_loader("cp", l)); l.exec_module(c); print(c.last_flip("acme/demo"))' "$CP")" \
  "0" "…a runs-on flip of the share is no flip of check.yml's runs-on (stale_lane)"
lxrunners offline; "$CP" "$R" --pick > "$T/out" 2>&1
grep -q "share CI_LINUX_ELSEWHERE: true, stays (lane node: its runner is offline 0 min, held a sweep before the share leaves it)" "$T/out"; check "$?" "0" "its runner offline: the share stays a sweep"
check "$(test -e "$STATE" && echo kept || echo none)" "none" "…a report keeps no sighting"
"$CP" "$R" --pick --apply > "$T/out" 2>&1
check "$(python3 -c 'import json,sys; print(sorted(json.load(open(sys.argv[1]))["acme/demo"]))' "$STATE")" "['node']" "…--apply keeps when it first saw it offline"
check "$(runs) $(share)" "$NODEL true" "…nothing moves"
mv "$STATE" "$T/state.keep"; CLAUDE_CODE_SESSION_ID=s-1 "$CP" "$R" --pick --apply > /dev/null 2>&1
check "$(test -e "$STATE" && echo kept || echo none)" "none" "…a session's --apply keeps no sighting: only the desk's job writes it"
mv "$T/state.keep" "$STATE"
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["acme/demo"]["node"]-=16*60; json.dump(d,open(sys.argv[1],"w"))' "$STATE"
"$CP" "$R" --pick --apply > "$T/out" 2>&1
grep -q "stays (lane node: its runner is offline 16 min, held a sweep before the share leaves it)" "$T/out"; check "$?" "0" "a second offline reading a sweep on: held, as a one-job runner may be between containers"
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["acme/demo"]["node"]-=5*60; json.dump(d,open(sys.argv[1],"w"))' "$STATE"
"$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "0" "offline past a sweep"
grep -q "share lane node: not chosen, its runner labelled self-hosted, Linux, linux-share has been offline 21 min: gone" "$T/out"; check "$?" "0" "…the lane counts as gone"
check "$(project) $(runs) $(share)" 'actions "ubuntu-latest" true' "…the share on the hosted lane, CI_LINUX_RUNS_ON back to its image at once"
lxrunners online; "$CP" "$R" --pick --apply > "$T/out" 2>&1
grep -q "stays on lane gha: lane node has more left, but the project moved 0 min ago" "$T/out"; check "$?" "0" "the runner back: the move back waits an hour"
check "$(runs)" '"ubuntu-latest"' "…held there"
check "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["acme/demo"])' "$STATE")" "{}" "…the sighting cleared"
python3 -c 'import json,sys,time; r=[json.loads(l) for l in open(sys.argv[1])]
for x in r: x["at"]-=7200
open(sys.argv[1],"w").write("".join(json.dumps(x)+"\n" for x in r))' "$PLOG"
"$CP" "$R" --pick --apply > "$T/out" 2>&1
check "$(runs) $(share)" "$NODEL true" "…and back on the Linux host's runner an hour later"
lxrunners none; gusage 29443 33299 2500; "$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "0" "no runner carries the lane's labels, GitHub's minutes past the reserve"
grep -q "share CI_LINUX_ELSEWHERE: true → false (lane node: no runner labelled self-hosted, Linux, linux-share)" "$T/out"; check "$?" "0" "…the lane gone at once: the share off, the Macs take the whole line"
check "$(share)" "false" "…written"
setvar CI_LINUX_ELSEWHERE true; lxrunners online; rm -f "$PLOG"
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["lanes"]=d["lanes"][:3]; json.dump(d,open(sys.argv[1],"w"))' "$LANES"
"$CP" "$R" --pick --apply > "$T/out" 2>&1
check "$(share)" "false" "the lane gone from the lanes file, the hosted one past its reserve: the share off"
cat > "$LANES" <<'EOF'
{"lanes": [
 {"name": "gha", "runs_on": "ubuntu-latest", "runs": ["linux", "public"], "account": "gh-u", "projects": {"acme/demo": "actions"}},
 {"name": "node", "runs_on": ["self-hosted", "Linux", "linux-share"], "runs": ["linux"], "projects": {"acme/demo": "actions"}}]}
EOF
R="$T/lxq"; tworepo "$R"; setvar CI_LINUX_ELSEWHERE false; rm -f "$PLOG" "$STATE"; lxrunners online; gusage 29443 33299 100
"$CP" "$R" --pick --apply > "$T/out" 2>&1
grep -q "share lane node: not chosen, check-linux.yml reads no CI_LINUX_RUNS_ON, so its suites would run on GitHub's hosted runners" "$T/out"; check "$?" "0" "a check-linux.yml that reads no CI_LINUX_RUNS_ON: the self-hosted lane is never chosen"
check "$(project) $(runs) $(share)" "actions unset true" "…the hosted lane takes the share, the runs-on variable untouched"
R="$T/lxr"; lxrepo "$R"; lxrunners online; echo false > "$T/gh/private"
"$CP" "$R" --pick --apply > "$T/out" 2>&1
grep -q "share lane node: not chosen, acme/demo is public: the Linux share on a self-hosted lane would let a fork" "$T/out"; check "$?" "0" "a public repo: never on the self-hosted lane"
check "$(runs)" "unset" "…its runs-on never moved there"
echo true > "$T/gh/private"; echo true > "$T/gh/forkpr"; rm -f "$T/gh/vars/CI_LINUX_TARGET.json"; setvar CI_LINUX_ELSEWHERE false
"$CP" "$R" --pick > "$T/out" 2>&1
grep -q "share lane node: not chosen, acme/demo runs fork pull requests' workflows" "$T/out"; check "$?" "0" "…nor a private one that runs fork PRs' workflows"
echo false > "$T/gh/forkpr"; touch "$T/gh/vars/CI_LINUX_RUNS_ON.unread"
"$CP" "$R" --pick --apply > "$T/out" 2>&1
grep -q "share CI_LINUX_TARGET: unread (CI_LINUX_RUNS_ON: " "$T/out"; check "$?" "0" "CI_LINUX_RUNS_ON unread: where the share stands is unknown, said"
check "$(share)" "false" "…nothing comes on"
rm -f "$T/gh/vars/CI_LINUX_RUNS_ON.unread"
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["lanes"][1]["runs_on"]=["self-hosted","macOS","Linux"]; json.dump(d,open(sys.argv[1],"w"))' "$LANES"
"$CP" "$R" --pick > "$T/out" 2>&1; check "$?" "2" "a self-hosted share lane naming macOS: refused"
grep -q "lane node is self-hosted: the Linux share runs on GitHub's hosted runners, or on a self-hosted Linux lane" "$T/out"; check "$?" "0" "…naming the lane"
cat > "$LANES" <<'EOF'
{"lanes": [
 {"name": "gha", "runs_on": "ubuntu-latest", "runs": ["linux", "public"], "account": "gh-u", "projects": {"acme/demo": "actions"}}]}
EOF
R="$T/lxs"; lxrepo "$R"; lxrunners online; setvar CI_LINUX_ELSEWHERE true; setvar CI_LINUX_TARGET actions
setvar CI_LINUX_RUNS_ON ubuntu-latest; gusage 29443 33299 100; "$CP" "$R" --pick --apply > "$T/out" 2>&1
check "$(runs)" '"ubuntu-latest"' "CI_LINUX_RUNS_ON a bare word, which fromJSON refuses: stands on no lane, rewritten as the hosted lane's JSON"
python3 - "$CP" > "$T/out" 2>&1 <<'PY2'
import importlib.machinery, importlib.util, sys
l = importlib.machinery.SourceFileLoader("cp", sys.argv[1]); s = importlib.util.spec_from_loader("cp", l)
m = importlib.util.module_from_spec(s); l.exec_module(m)
print(" ".join(str(m.runs_value(v) is m.BAD_RUNS) for v in (None, "", '"ubuntu-latest"', '["a"]', "ubuntu-latest", "[]", "3", '[1]')))
PY2
check "$(cat "$T/out")" "False False False False True True True True" "…unset, empty, a JSON image or label list read; a bare word, [], a number or a non-string list stand nowhere"
cat > "$LANES" <<'EOF'
{"lanes": [
 {"name": "node", "runs_on": ["self-hosted", "Linux", "linux-share"], "runs": ["linux"], "projects": {"acme/demo": "actions"}}]}
EOF
R="$T/lxt"; lxrepo "$R"; printf '{"provider": "self-hosted", "check": "sh check.sh", "needs": ["linux"]}\n' > "$R/.github/ci.json"
lxrunners online; "$CP" "$R" --pick > "$T/out" 2>&1
grep -q "lane node: a share lane, the Linux share's suites only" "$T/out"; check "$?" "0" "a repo that needs linux: the share lane is never check.yml's"
grep -q "  pick: node" "$T/out"; check "$?" "1" "…never picked for CI_RUNS_ON"
echo "{\"name\":\"CI_RUNS_ON\",\"value\":\"[\\\"self-hosted\\\",\\\"Linux\\\",\\\"linux-share\\\"]\"}" > "$T/gh/vars/CI_RUNS_ON.json"
"$CP" "$R" --pick > "$T/out" 2>&1; check "$?" "3" "check.yml set on the share lane by hand, no other lane: exit 3, for the desk to card"
grep -q "⚠ current lane node fails: a share lane, the Linux share's suites only" "$T/out"; check "$?" "0" "…saying why"
mkdir -p "$T/ro"; chmod 555 "$T/ro"
python3 - "$CP" "$T/ro" > "$T/out" 2>&1 <<'PY2'
import importlib.machinery, importlib.util, pathlib, sys
l = importlib.machinery.SourceFileLoader("cp", sys.argv[1]); s = importlib.util.spec_from_loader("cp", l)
m = importlib.util.module_from_spec(s); l.exec_module(m)
m.common.LOG_DIR = pathlib.Path(sys.argv[2]) / "logs"
c = m.ShareCtx(".", "acme/demo", {}, {}, None, 1000.0)
c.seen("node", 1000.0); c.save(True, False); print("returned")
PY2
check "$(tail -1 "$T/out")" "returned" "the sightings' log dir unwritable: said, never a raise out of the pick"
grep -q "⚠ share runners not recorded at" "$T/out"; check "$?" "0" "…in one line"
chmod 755 "$T/ro"
cp "$T/lanes.lx" "$LANES"; cp "$T/budgets.lx" "$BUDGETS"; mv "$T/gh/rsc.lx" "$T/gh/rsc.json"; rm -rf "$T/gh/vars"; rm -f "$PLOG" "$STATE"
echo '{"total_count":0,"runners":[]}' > "$T/gh/runners.json"

echo "the pick: a lane's share_runs_on, CI_RUNS_ON moving with the Linux share (mac-share-lane, 2026-11-06)"
cp "$LANES" "$T/lanes.ms"; cp "$BUDGETS" "$T/budgets.ms"; cp "$T/gh/rsc.json" "$T/gh/rsc.ms"
MSFULL='["self-hosted","macOS","laptop","browser"]'; MSSHARE='["self-hosted","macOS","mac-share"]'
cat > "$LANES" <<'EOF'
{"lanes": [
 {"name": "mac", "runs_on": ["self-hosted", "macOS", "laptop", "browser"], "share_runs_on": ["self-hosted", "macOS", "mac-share"], "runs": ["macos"]},
 {"name": "oauth", "provider": "circleci", "runs": ["linux"], "account": "cci-o", "projects": {"acme/demo": "gh/acme/demo"}}]}
EOF
cat > "$BUDGETS" <<'EOF'
{"reserve": 0.2, "accounts": {"cci-o": {"provider": "circleci", "org_slug": "gh/acme", "month_credits": 30000}}}
EOF
FULLR='{"id":7,"name":"laptop","status":"online","busy":false,"labels":[{"name":"self-hosted"},{"name":"macOS"},{"name":"ARM64"},{"name":"laptop"},{"name":"browser"}]}'
SHARER='{"id":8,"name":"laptop-ci","status":"online","busy":false,"labels":[{"name":"self-hosted"},{"name":"macOS"},{"name":"ARM64"},{"name":"mac-share"}]}'
msrunners() { # msrunners both|full: the full-line runner (browser) beside the share runner (mac-share), or alone
  case "$1" in full) echo "{\"total_count\":1,\"runners\":[$FULLR]}" ;; *) echo "{\"total_count\":2,\"runners\":[$FULLR,$SHARER]}" ;; esac > "$T/gh/runners.json"; }
msrow() { python3 -c 'import json,sys; r=[json.loads(l) for l in open(sys.argv[1])]; r=[x for x in r if x["variable"]=="CI_RUNS_ON"]; print(len(r), json.dumps(r[-1]["new"], separators=(",", ":")), r[-1].get("share"), r[-1]["undo"])' "$PLOG"; }
R="$T/ms"; tworepo "$R"; msrunners both; ousage 1000 1000
"$CP" "$R" --pick > "$T/out" 2>&1; check "$?" "0" "the share on, a plain-form check.yml: picked (the landing review)"
grep -qF "pick: mac ($MSFULL)" "$T/out"; check "$?" "0" "…runs_on, never the share labels: a push would take them too"
grep -q "not the split form" "$T/out"; check "$?" "0" "…saying why"
python3 - "$R/.github/workflows/check.yml" "$FULLLINE" <<'PYS'
import re, sys
p, line = sys.argv[1], sys.argv[2]
t = open(p).read()
open(p, "w").write(re.sub(r"runs-on: \$\{\{ fromJSON\(vars\.CI_RUNS_ON \|\| [^\n]*", lambda m: line, t, count=1))
PYS
grep -qF "vars.CI_RUNS_ON_FULL" "$R/.github/workflows/check.yml"; check "$?" "0" "…the fixture now the split form"
"$CP" "$R" --pick > "$T/out" 2>&1; grep -qF "pick: mac ($MSFULL)" "$T/out"; check "$?" "0" "the split form, CI_RUNS_ON_FULL unset: runs_on still"
grep -q "CI_RUNS_ON_FULL holds no label list" "$T/out"; check "$?" "0" "…saying why"
python3 -c 'import json,sys; json.dump({"name": "CI_RUNS_ON_FULL", "value": sys.argv[2]}, open(sys.argv[1], "w"))' "$T/gh/vars/CI_RUNS_ON_FULL.json" "$MSFULL"
"$CP" "$R" --pick > "$T/out" 2>&1; check "$?" "0" "the share on, the lane with a share_runs_on, both runners online: picked"
grep -qF "pick: mac ($MSSHARE)" "$T/out"; check "$?" "0" "…the lane's share labels, the PR check running only the macOS share"
grep -q 'share CI_LINUX_ELSEWHERE: true, stays' "$T/out"; check "$?" "0" "…the share itself stays on"
check "$(varval)" "unset" "…without --apply nothing is written"
"$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "0" "--apply"
check "$(varval)" "$MSSHARE" "…CI_RUNS_ON holds the share labels, the browser runner not asked"
check "$(msrow)" "1 $MSSHARE True gh api -X DELETE repos/acme/demo/actions/variables/CI_RUNS_ON" "…logged as every flip is: the new labels, share on, the call that undoes it"
"$CP" "$R" --pick --apply > "$T/out" 2>&1; grep -q 'pick: mac, unchanged' "$T/out"; check "$?" "0" "a second pick: unchanged, the lane's share labels matching it"
check "$(msrow | cut -d' ' -f1)" "1" "…and nothing more logged"
msrunners full; "$CP" "$R" --pick > "$T/out" 2>&1; check "$?" "3" "the share on, no online runner with the share labels: exit 3, the current lane failing"
grep -q 'lane mac: refused, no online runner labelled self-hosted, macOS, mac-share' "$T/out"; check "$?" "0" "…the lane judged as having no runner by the share labels, though the browser runner is online"
grep -q 'no lane: every eligible lane is refused or over budget' "$T/out"; check "$?" "0" "…no lane: CI_RUNS_ON stays"
check "$(varval)" "$MSSHARE" "…unchanged"
msrunners both
ousage 23000 1000; "$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "0" "the Linux lane's org past its reserve: the share goes off"
grep -q 'share CI_LINUX_ELSEWHERE: true → false' "$T/out"; check "$?" "0" "…said"
check "$(share) $(varval)" "false $MSFULL" "…and CI_RUNS_ON moved back in the same pass, the browser labels again"
check "$(msrow)" "2 $MSFULL False gh api -X PATCH repos/acme/demo/actions/variables/CI_RUNS_ON -f name=CI_RUNS_ON -f value='$MSSHARE'" "…logged: share off, the PATCH that restores the share labels"
msrunners full; "$CP" "$R" --pick > "$T/out" 2>&1; check "$?" "0" "the share off, only the browser runner online: eligible by runs_on"
grep -q 'pick: mac, unchanged' "$T/out"; check "$?" "0" "…unchanged: the share labels play no part while it is off"
msrunners both; ousage 1000 1000; "$CP" "$R" --pick --apply > "$T/out" 2>&1
grep -q 'the share went off 0 min ago' "$T/out"; check "$?" "0" "back under budget, off moments ago: the share held off"
check "$(share) $(varval)" "false $MSFULL" "…and CI_RUNS_ON with it"
backproj; "$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "0" "off two hours ago: the share comes on"
check "$(share) $(varval)" "true $MSSHARE" "…and CI_RUNS_ON moves to the share labels in the same pass"
check "$(msrow)" "3 $MSSHARE True gh api -X PATCH repos/acme/demo/actions/variables/CI_RUNS_ON -f name=CI_RUNS_ON -f value='$MSFULL'" "…logged: share on, the PATCH that restores the full labels"
touch "$T/gh/vars/CI_LINUX_ELSEWHERE.unread"; "$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "0" "the share's variable unread, CI_RUNS_ON on the share labels (the landing review)"
grep -q 'pick: mac, unchanged' "$T/out"; check "$?" "0" "…the list in force kept: nothing moves on one read error"
check "$(varval) $(msrow | cut -d' ' -f1)" "$MSSHARE 3" "…nothing written, nothing logged"
echo "{\"total_count\":1,\"runners\":[$SHARER]}" > "$T/gh/runners.json"
"$CP" "$R" --pick > "$T/out" 2>&1; check "$?" "0" "…only the share runner online: the lane judged by the list in force, no card"
rm -f "$T/gh/vars/CI_LINUX_ELSEWHERE.unread"; msrunners both
touch "$T/gh/vars/CI_RUNS_ON.refuse"; ousage 23000 1000; "$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "3" "the share going off, CI_RUNS_ON's move off the share labels refused: exit 3"
grep -q 'share CI_LINUX_ELSEWHERE left on: CI_RUNS_ON not moved off lane mac' "$T/out"; check "$?" "0" "…said"
check "$(share) $(varval)" "true $MSSHARE" "…the share left on, so no pull request runs the whole line on the share runner"
rm -f "$T/gh/vars/CI_RUNS_ON.refuse"
echo "{\"total_count\":1,\"runners\":[$SHARER]}" > "$T/gh/runners.json"
"$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "3" "the share going off with the browser runner offline: the lane refused, exit 3"
check "$(share) $(varval)" "false $MSFULL" "…CI_RUNS_ON moved to runs_on first all the same, before the share went off"
check "$(msrow)" "4 $MSFULL False gh api -X PATCH repos/acme/demo/actions/variables/CI_RUNS_ON -f name=CI_RUNS_ON -f value='$MSSHARE'" "…logged as its own row, share off"
msrunners both; ousage 1000 1000; backproj; "$CP" "$R" --pick --apply > "$T/out" 2>&1
check "$(share) $(varval)" "true $MSSHARE" "back on: the share labels again"
cp "$R/.github/ci.json" "$T/ci.ms"; printf '{"provider": "self-hosted", "check": "sh check.sh", "needs": ["macos", "browser"]}\n' > "$R/.github/ci.json"
"$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "0" "a repo whose needs name browser, the share on"
check "$(varval)" "$MSFULL" "…runs_on, as the share labels lack browser"
cp "$T/ci.ms" "$R/.github/ci.json"
"$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$(share) $(varval)" "true $MSSHARE" "needs back to macos: the share labels again"
ousage 23000 1000; "$CP" "$R" --pick --apply --dry-run > "$T/out" 2>&1; check "$?" "0" "a dry run of the share going off"
check "$(grep -c 'would update variable CI_RUNS_ON:' "$T/out")" "1" "…one move of CI_RUNS_ON said, as the real run makes"
grep -q 'pick: mac, unchanged' "$T/out"; check "$?" "0" "…the lanes judged after it"
python3 -c 'import json,time; print(json.dumps({"workflow_runs":[{"id":1,"created_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime(time.time()-2400))}]}))' > "$T/gh/queued.json"
"$CP" "$R" --pick > "$T/out" 2>&1; check "$?" "0" "a report of the share going off, a run queued 40 min on the share labels (the landing review)"
grep -q 'pick: mac, unchanged' "$T/out"; check "$?" "0" "…the lane kept, as --apply keeps it: the move off the share labels is a flip"
check "$(grep -c 'a check sat queued' "$T/out")" "0" "…the run queued before it never makes the lane stale"
rm -f "$T/gh/queued.json"
touch "$T/gh/vars/CI_LINUX_ELSEWHERE.blind"; "$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "3" "the share's write taken, its read-back failing: exit 3"
rm -f "$T/gh/vars/CI_LINUX_ELSEWHERE.blind" "$T/gh/vars/CI_LINUX_ELSEWHERE.unread"
check "$(share) $(varval)" "false $MSFULL" "…CI_RUNS_ON stays on runs_on, never moved back to the share labels"
setvar CI_LINUX_ELSEWHERE true; touch "$T/gh/vars/CI_LINUX_ELSEWHERE.blind"; "$CP" "$R" --pick --apply > "$T/out" 2>&1
check "$?" "3" "the same with CI_RUNS_ON already on runs_on (the share runner offline when the share came on): exit 3"
rm -f "$T/gh/vars/CI_LINUX_ELSEWHERE.blind" "$T/gh/vars/CI_LINUX_ELSEWHERE.unread"
check "$(share) $(varval)" "false $MSFULL" "…CI_RUNS_ON never moved onto the share labels"
setvar CI_LINUX_ELSEWHERE true; ousage 1000 1000; rm -f "$PLOG"
python3 -c 'import json,time; print(json.dumps({"workflow_runs":[{"id":2,"created_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime(time.time()-2400))}]}))' > "$T/gh/queued.json"
"$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "0" "a run queued 40 min on runs_on while the share wants share_runs_on: not skipped as stale"
check "$(varval)" "$MSSHARE" "…CI_RUNS_ON moves onto the online share runner"
rm -f "$PLOG"; echo "{\"total_count\":1,\"runners\":[$SHARER]}" > "$T/gh/runners.json"
python3 -c 'import json,time; print(json.dumps({"workflow_runs":[{"id":99,"event":"schedule","created_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime(time.time()-2400))}]}))' > "$T/gh/queued.json"
"$CP" "$R" --pick > "$T/out" 2>&1; check "$?" "0" "a schedule run queued 40 min on CI_RUNS_ON_FULL while CI_RUNS_ON holds share_runs_on: not stale"
grep -q 'pick: mac, unchanged' "$T/out"; check "$?" "0" "…lane mac kept"
check "$(grep -c 'a check sat queued' "$T/out")" "0" "…not counted against CI_RUNS_ON"
python3 -c 'import json,time; print(json.dumps({"workflow_runs":[{"id":100,"event":"pull_request","created_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime(time.time()-2400))}]}))' > "$T/gh/queued.json"
"$CP" "$R" --pick > "$T/out" 2>&1; check "$?" "3" "a pull_request run queued 40 min on share_runs_on: stale, exit 3 with no fallback lane"
grep -q 'lane mac: skipped, a check sat queued 40 min on it' "$T/out"; check "$?" "0" "…lane mac skipped"
rm -f "$T/gh/queued.json"; msrunners both
touch "$T/gh/vars/CI_RUNS_ON_FULL.unread"
"$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "0" "CI_RUNS_ON_FULL unread while the share is on: exit 0"
check "$(varval)" "$MSSHARE" "…the list in force stays"
setvar CI_LINUX_ELSEWHERE false; ousage 23000 1000
"$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "0" "CI_RUNS_ON_FULL unread while the share is off: never read as SHARE_UNREAD"
check "$(varval)" "$MSFULL" "…CI_RUNS_ON moves off the share labels onto runs_on"
rm -f "$T/gh/vars/CI_RUNS_ON_FULL.unread"
setvar CI_LINUX_ELSEWHERE true; ousage 1000 1000
python3 -c 'import json,sys; json.dump({"name":"CI_RUNS_ON_FULL","value":"[\"\"]"},open(sys.argv[1],"w"))' "$T/gh/vars/CI_RUNS_ON_FULL.json"
"$CP" "$R" --pick > "$T/out" 2>&1; grep -q "CI_RUNS_ON_FULL holds no label list" "$T/out"; check "$?" "0" "CI_RUNS_ON_FULL with a blank label: rejected"
python3 -c 'import json,sys; json.dump({"name":"CI_RUNS_ON_FULL","value":sys.argv[2]},open(sys.argv[1],"w"))' "$T/gh/vars/CI_RUNS_ON_FULL.json" "$MSFULL"
"$CP" "$R" --pick --apply > /dev/null 2>&1
echo true > "$T/gh/forkpr"; ousage 23000 1000
"$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "3" "the share going off on a repo with fork PR workflows on: exit 3"
grep -q "share CI_LINUX_ELSEWHERE left on: CI_RUNS_ON not moved off lane mac" "$T/out"; check "$?" "0" "…refuses to move CI_RUNS_ON onto self-hosted runs_on"
check "$(share) $(varval)" "true $MSSHARE" "…neither self-hosted runs_on nor false written"
echo false > "$T/gh/forkpr"; ousage 1000 1000
cat > "$LANES" <<'EOF'
{"lanes": [
 {"name": "mac", "runs_on": ["self-hosted", "macOS", "laptop", "browser"], "share_runs_on": ["mac-share"], "runs": ["macos"]},
 {"name": "oauth", "provider": "circleci", "runs": ["linux"], "account": "cci-o", "projects": {"acme/demo": "gh/acme/demo"}}]}
EOF
python3 -c 'import json,sys; json.dump({"name":"CI_RUNS_ON","value":"[\"mac-share\"]"},open(sys.argv[1],"w"))' "$T/gh/vars/CI_RUNS_ON.json"
rm -f "$PLOG"
"$CP" "$R" --pick > "$T/out" 2>&1; check "$?" "0" "a 1-label share_runs_on: resolved to its lane"
grep -q 'pick: mac, unchanged' "$T/out"; check "$?" "0" "…unchanged, not (none of the lanes)"
python3 -c 'import json,time; print(json.dumps({"workflow_runs":[{"id":3,"event":"pull_request","created_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime(time.time()-2400))}]}))' > "$T/gh/queued.json"
"$CP" "$R" --pick > "$T/out" 2>&1; check "$?" "3" "…a queued pull_request run marks the 1-label share_runs_on lane stale"
grep -q 'lane mac: skipped, a check sat queued 40 min on it' "$T/out"; check "$?" "0" "…skipped by stale_lane"
rm -f "$T/gh/queued.json"; msrunners full
"$CP" "$R" --pick > "$T/out" 2>&1; check "$?" "3" "…and with its runner offline, exit 3 on cur_lane"
cat > "$LANES" <<'EOF'
{"lanes": [{"name": "mac", "runs_on": ["self-hosted", "macOS", "laptop", "browser"], "share_runs_on": ["self-hosted", "macOS", "mac-share"], "runs": ["macos"]}]}
EOF
python3 -c 'import json,sys; json.dump({"name":"CI_RUNS_ON","value":sys.argv[2]},open(sys.argv[1],"w"))' "$T/gh/vars/CI_RUNS_ON.json" "$MSSHARE"
echo "{\"total_count\":1,\"runners\":[$SHARER]}" > "$T/gh/runners.json"
"$CP" "$R" --pick > "$T/out" 2>&1; check "$?" "0" "no Linux share lane while CI_LINUX_ELSEWHERE is true: judged by share_runs_on"
grep -q 'no lane runs the Linux share; left as it is' "$T/out" && grep -q 'pick: mac, unchanged' "$T/out"; check "$?" "0" "…left as it is, share_on kept true"
msrunners both; "$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "0" "…--apply with both runners online"
check "$(share) $(varval)" "true $MSSHARE" "…CI_RUNS_ON stays on share_runs_on while CI_LINUX_ELSEWHERE stays true"
cat > "$LANES" <<'EOF'
{"lanes": [
 {"name": "mac", "runs_on": ["self-hosted", "macOS", "laptop", "browser"], "share_runs_on": ["self-hosted", "macOS", "mac-share"], "runs": ["macos"]},
 {"name": "gha", "runs_on": "ubuntu-latest", "runs": ["linux", "public"], "account": "gh-u", "projects": {"acme/other": "actions"}}]}
EOF
echo "{\"total_count\":1,\"runners\":[$SHARER]}" > "$T/gh/runners.json"
"$CP" "$R" --pick > "$T/out" 2>&1; check "$?" "0" "no Linux share lane for this repo while CI_LINUX_ELSEWHERE is true: judged by share_runs_on"
grep -q 'no lane runs the Linux share for acme/demo; left as it is' "$T/out" && grep -q 'pick: mac, unchanged' "$T/out"; check "$?" "0" "…left as it is, share_on kept true"
msrunners both; "$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "0" "…--apply with both runners online"
check "$(share) $(varval)" "true $MSSHARE" "…CI_RUNS_ON stays on share_runs_on"
R2="$T/msplain"; newrepo "$R2"; "$CP" "$R2" --to self-hosted --runs-on-var CI_RUNS_ON > /dev/null 2>&1
"$CP" "$R2" --pick > "$T/out" 2>&1; check "$(grep -c 'share labels:' "$T/out")" "0" "a repo without CI_LINUX_ELSEWHERE: no share-labels gate warning"
cat > "$LANES" <<'EOF'
{"lanes": [
 {"name": "mac", "runs_on": ["self-hosted", "macOS", "laptop", "browser"], "runs": ["macos"]},
 {"name": "oauth", "provider": "circleci", "runs": ["linux"], "account": "cci-o", "projects": {"acme/demo": "gh/acme/demo"}}]}
EOF
rm -f "$T/gh/vars/CI_RUNS_ON.json" "$PLOG"; "$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "0" "a lane with no share_runs_on, the share on"
check "$(varval)" "$MSFULL" "…CI_RUNS_ON is runs_on, as before"
check "$(msrow | cut -d' ' -f1-3)" "1 $MSFULL None" "…the log row carries no share field"
"$CP" "$R" --pick --apply > "$T/out" 2>&1; grep -q 'pick: mac, unchanged' "$T/out"; check "$?" "0" "…a second pick: unchanged"
for bad in '"mac", "runs_on": ["self-hosted", "macOS"], "share_runs_on": "mac-share", "runs": ["macos"]' \
           '"mac", "runs_on": ["self-hosted", "macOS"], "share_runs_on": [], "runs": ["macos"]' \
           '"mac", "runs_on": ["self-hosted", "macOS"], "share_runs_on": ["self-hosted", "macos"], "runs": ["macos"]' \
           '"mac", "runs_on": "macos-latest", "share_runs_on": ["self-hosted", "macOS"], "runs": ["macos"]' \
           '"mac", "runs_on": ["self-hosted", "Linux", "n"], "share_runs_on": ["self-hosted", "Linux"], "runs": ["linux"], "projects": {"acme/demo": "actions"}' \
           '"mac", "provider": "circleci", "share_runs_on": ["self-hosted", "macOS"], "runs": ["linux"], "account": "cci-o"'; do
  printf '{"lanes": [{"name": %s}]}\n' "$bad" > "$LANES"
  "$CP" "$R" --pick > "$T/out" 2>&1; check "$?" "2" "a share_runs_on that is no label list, or on a lane that cannot carry one: refused ($(printf '%s' "$bad" | cut -c1-70))"
  grep -q 'lane mac' "$T/out"; check "$?" "0" "…naming the lane"
done
cat > "$LANES" <<'EOF'
{"lanes": [
 {"name": "mac", "runs_on": ["self-hosted", "macOS", "laptop", "browser"], "share_runs_on": ["self-hosted", "macOS", "mac-share"], "runs": ["macos"]},
 {"name": "oauth", "provider": "circleci", "runs": ["linux"], "account": "cci-o", "projects": {"acme/demo": "gh/acme/demo"}}]}
EOF
R="$T/mslit"; newrepo "$R"; "$CP" "$R" --to self-hosted > /dev/null 2>&1
echo '      # the share: vars.CI_LINUX_ELSEWHERE' >> "$R/.github/workflows/check.yml"
mkdir -p "$R/.circleci"; printf '%s\n' "$SLUG_O" > "$R/.circleci/project-slug"
echo '          PROJECT: ${{ vars.CI_LINUX_TARGET }}' > "$R/.github/workflows/check-linux.yml"
rm -rf "$T/gh/vars"; mkdir -p "$T/gh/vars"; setvar CI_LINUX_ELSEWHERE true; rm -f "$PLOG"
echo '{"strict":false,"contexts":["check","ci/circleci: check-linux"],"checks":[{"context":"check","app_id":null},{"context":"ci/circleci: check-linux","app_id":-1}]}' > "$T/gh/rsc.json"
echo true > "$T/gh/private"; echo false > "$T/gh/forkpr"; ousage 1000 1000; msrunners full
"$CP" "$R" --pick --apply > "$T/out" 2>&1; check "$?" "0" "a literal runs-on, the share on: no variable routes the share labels"
grep -q 'pick: mac, unchanged' "$T/out"; check "$?" "0" "…the lane judged by runs_on, as before"
cp "$T/lanes.ms" "$LANES"; cp "$T/budgets.ms" "$BUDGETS"; cp "$T/gh/rsc.ms" "$T/gh/rsc.json"; rm -rf "$T/gh/vars"; rm -f "$PLOG" "$USAGE"
echo '{"total_count":0,"runners":[]}' > "$T/gh/runners.json"

numeric_limit_cases || fails=$((fails+1))

echo "ci-provider --runner add, R6/R9, --new mac|linux, and shared-VM help (runner-add)"
runner_add_cases() {
  local AD
  AD="$T/runner_add"
  mkdir -p "$AD/bin" "$AD/macbin" "$AD/linbin" "$AD/dl" "$AD/ssh" "$AD/guest_etc/systemd/system/user@.service.d" "$AD/guest_home/ci/.ssh"
  echo '{"total_count":0,"runners":[]}' > "$T/gh/runners.json"
  rm -rf "$RH/actions-runners" "$UNITS" "$T/ssh/podman" "$T/ssh/vol" "$T/ssh/img" "$T/ssh/config" "$T/ssh/calls"
  mkdir -p "$RH/actions-runners/.dist" "$UNITS"
  : > "$SLOTS"
  rm -f "$CAPS"

  # Make fake config.sh also update $T/gh/runners.json so wait_online sees added runners immediately.
  cat > "$AD/config.sh" <<'EOF'
#!/usr/bin/env bash
[ "${ACTIONS_RUNNER_INPUT_TOKEN:-}" = "$FAKE_TOKEN" ] && echo "$1" >> "$FAKE_SSH/envtoken"
echo "config.sh $*" >> "$FAKE_SSH/config"
if [ "$1" = remove ]; then rm -f .runner .credentials; exit 0; fi
if [ "$1" = --unattended ]; then
  [ -e "$FAKE_SSH/configure.fail" ] && { echo "fake config: registration failed" >&2; exit 23; }
  url=""; nm=""; lbl=""
  while [ $# -gt 0 ]; do
    case "$1" in
      --url) url=$2; shift 2 ;;
      --name) nm=$2; shift 2 ;;
      --labels) lbl=$2; shift 2 ;;
      *) shift ;;
    esac
  done
  printf '{"agentName": "%s", "gitHubUrl": "%s"}\n' "$nm" "$url" > .runner
  echo cred > .credentials
  printf 'LANG=en_US.UTF-8\n' > .env
  python3 - "$T_GH_RUNNERS" "$nm" "$lbl" <<'PY'
import json, sys
p, name, raw = sys.argv[1], sys.argv[2], sys.argv[3]
d = json.load(open(p))
labels = [{"name": "self-hosted", "type": "read-only"}, {"name": "Linux", "type": "read-only"}, {"name": "X64", "type": "read-only"}]
for l in [x.strip() for x in raw.split(",") if x.strip()]:
    labels.append({"name": l, "type": "custom"})
runners = [r for r in d.get("runners") or [] if r.get("name") != name]
runners.append({"id": 100 + len(runners), "name": name, "os": "Linux", "status": "online", "busy": False, "labels": labels})
json.dump({"total_count": len(runners), "runners": runners}, open(p, "w"))
PY
fi
EOF
  chmod +x "$AD/config.sh"
  mkdir -p "$AD/lxtar/bin"
  cp "$AD/config.sh" "$AD/lxtar/config.sh"
  printf '#!/bin/sh\nexit 0\n' > "$AD/lxtar/bin/Runner.Listener"
  chmod +x "$AD/lxtar/bin/Runner.Listener"
  tar czf "$AD/fake-linux.tar.gz" -C "$AD/lxtar" config.sh bin
  cp "$AD/fake-linux.tar.gz" "$RH/actions-runners/.dist/fake-linux.tar.gz"

  # Fake Lima v2.3.0 arm64 + x86_64 tarballs + SHA256SUMS
  mkdir -p "$AD/lima_pkg/bin"
  cat > "$AD/lima_pkg/bin/limactl" <<'EOF'
#!/usr/bin/env bash
echo "TARBALL_LIMACTL $*" >> "$AD_LOG/limactl"
case "$1" in
  list)
    if [ -e "$AD_LOG/vm_running" ]; then
      case "$*" in *SSHLocalPort*) printf 'ci:%s\n' "${AD_VM_PORT:-60022}" ;; *) printf 'ci:Running\n' ;; esac
    fi ;;
  create) echo "$*" > "$AD_LOG/lima_create" ;;
  start) touch "$AD_LOG/vm_running" ;;
  shell)
    shift 2
    case "$*" in *ci-provider-host-inventory*) exec python3 "$FAKE_SSH/inventory.py" "$FAKE_SSH" ;; esac
    if [ "$1" = bash ] && [ "$2" = -c ]; then
      body=${3//\/home\/ci/$AD_GHOME}; shift 3
      PATH="$AD_LINBIN:$PATH" bash -c "$body" "$@"; exit $?
    fi
    PATH="$AD_LINBIN:$PATH" "$@"
    ;;
esac
EOF
  chmod +x "$AD/lima_pkg/bin/limactl"
  tar czf "$AD/dl/lima-2.3.0-Darwin-arm64.tar.gz" -C "$AD/lima_pkg" .
  tar czf "$AD/dl/lima-2.3.0-Darwin-x86_64.tar.gz" -C "$AD/lima_pkg" .
  local LIMA_SHA LIMA_X86_SHA
  LIMA_SHA=$(shasum -a 256 "$AD/dl/lima-2.3.0-Darwin-arm64.tar.gz" | awk '{print $1}')
  LIMA_X86_SHA=$(shasum -a 256 "$AD/dl/lima-2.3.0-Darwin-x86_64.tar.gz" | awk '{print $1}')
  printf '%s  lima-2.3.0-Darwin-arm64.tar.gz\n%s  lima-2.3.0-Darwin-x86_64.tar.gz\n' "$LIMA_SHA" "$LIMA_X86_SHA" > "$AD/dl/SHA256SUMS"

  # Fake drydock balloon limactl
  cat > "$AD/balloon_limactl" <<'EOF'
#!/usr/bin/env bash
echo "BALLOON_LIMACTL $*" >> "$AD_LOG/limactl"
case "$1" in
  list)
    if [ -e "$AD_LOG/vm_running" ]; then
      case "$*" in *SSHLocalPort*) printf 'ci:%s\n' "${AD_VM_PORT:-60022}" ;; *) printf 'ci:Running\n' ;; esac
    fi ;;
  create) echo "$*" > "$AD_LOG/lima_create" ;;
  start) touch "$AD_LOG/vm_running" ;;
  shell)
    shift 2
    case "$*" in *ci-provider-host-inventory*) exec python3 "$FAKE_SSH/inventory.py" "$FAKE_SSH" ;; esac
    if [ "$1" = bash ] && [ "$2" = -c ]; then
      body=${3//\/home\/ci/$AD_GHOME}; shift 3
      PATH="$AD_LINBIN:$PATH" bash -c "$body" "$@"; exit $?
    fi
    PATH="$AD_LINBIN:$PATH" "$@"
    ;;
esac
EOF
  chmod +x "$AD/balloon_limactl"

  # Mac target stubs (sysctl, uname, id, curl, tar, shasum, sudo forbidden!)
  cat > "$AD/macbin/uname" <<'EOF'
#!/bin/sh
[ "$1" = -m ] && { echo "${AD_MAC_ARCH:-arm64}"; exit 0; }
[ "$1" = -s ] && { echo Darwin; exit 0; }
exec /usr/bin/uname "$@"
EOF
  cat > "$AD/macbin/sysctl" <<'EOF'
#!/bin/sh
case "$2" in
  hw.physicalcpu) echo "${AD_MAC_CORES:-8}" ;;
  hw.memsize) echo "${AD_MAC_MEM:-68719476736}" ;;
  *) echo 0 ;;
esac
EOF
  cat > "$AD/macbin/id" <<'EOF'
#!/bin/sh
[ "$1" = "-un" ] && { echo "hostowner"; exit 0; }
exec /usr/bin/id "$@"
EOF
  cat > "$AD/macbin/curl" <<'EOF'
#!/usr/bin/env bash
out=""
while [ $# -gt 0 ]; do
  case "$1" in
    -o) out=$2; shift 2 ;;
    -fsSL|--retry) [ "$1" = "--retry" ] && shift 2 || shift ;;
    -*) shift ;;
    *) url=$1; shift ;;
  esac
done
echo "curl $url" >> "$AD_LOG/mac_curl"
case "$url" in
  */SHA256SUMS)
    [ -e "$AD_LOG/bad_sha" ] && printf '0000000000000000000000000000000000000000000000000000000000000000  lima-2.3.0-Darwin-arm64.tar.gz\n' > "$out" || cp "$AD_DL/SHA256SUMS" "$out" ;;
  *lima-2.3.0-Darwin-arm64.tar.gz)
    if [ -e "$AD_LOG/bad_sha" ]; then echo "corrupt" > "$out"; else cp "$AD_DL/lima-2.3.0-Darwin-arm64.tar.gz" "$out"; fi ;;
  *lima-2.3.0-Darwin-x86_64.tar.gz)
    if [ -e "$AD_LOG/bad_sha" ]; then echo "corrupt" > "$out"; else cp "$AD_DL/lima-2.3.0-Darwin-x86_64.tar.gz" "$out"; fi ;;
  *) exit 22 ;;
esac
EOF
  cat > "$AD/macbin/sudo" <<'EOF'
#!/bin/sh
echo "MAC_SUDO_CALLED $*" >> "$AD_LOG/mac_sudo"
exit 99
EOF
  cat > "$AD/macbin/brew" <<'EOF'
#!/bin/sh
echo "MAC_BREW_CALLED $*" >> "$AD_LOG/mac_brew"
exit 99
EOF
  chmod +x "$AD/macbin/"*

  # Linux guest/host provisioning stubs (uname, id, apt-get, dpkg-query, groupadd, useradd, loginctl, systemctl, nft, install, chmod, chown, touch)
  cp "$T/ssh/rbin/"* "$AD/linbin/"
  cat > "$AD/linbin/uname" <<'EOF'
#!/bin/sh
[ "$1" = -m ] && { echo "${FAKE_ARCH:-x86_64}"; exit 0; }
[ "$1" = -s ] && { echo Linux; exit 0; }
exec /usr/bin/uname "$@"
EOF
  cat > "$AD/linbin/id" <<'EOF'
#!/bin/sh
case "$*" in
  "-u") echo 0 ;;
  "-nG ci") echo ci ;;
  "-u ci") echo 1005 ;;
  "ci") [ -e "$AD_LOG/ci_user" ] && { echo 'uid=1005(ci) gid=1005(ci)'; exit 0; }; exit 1 ;;
  *) exec /usr/bin/id "$@" ;;
esac
EOF
  cat > "$AD/linbin/sudo" <<'EOF'
#!/bin/sh
exec "$@"
EOF
  cat > "$AD/linbin/dpkg-query" <<'EOF'
#!/bin/sh
grep -qx "$3" "$AD_LOG/installed_pkgs" 2>/dev/null && printf 'install ok installed' && exit 0
exit 1
EOF
  cat > "$AD/linbin/apt-get" <<'EOF'
#!/usr/bin/env bash
echo "apt-get $*" >> "$AD_LOG/guest_apt"
if echo "$*" | grep -q "install"; then
  for a in "$@"; do
    case "$a" in podman|uidmap|slirp4netns|passt|nftables|lsof) echo "$a" >> "$AD_LOG/installed_pkgs" ;; esac
  done
fi
EOF
  cat > "$AD/linbin/getent" <<'EOF'
#!/bin/sh
[ "$1" = group ] && [ "$2" = ci ] && [ -e "$AD_LOG/ci_group" ] && echo "ci:x:1005:" && exit 0
[ "$1" = passwd ] && [ "$2" = ci ] && [ -e "$AD_LOG/ci_user" ] && echo "ci:x:1005:1005::/home/ci:/bin/bash" && exit 0
exit 2
EOF
  cat > "$AD/linbin/groupadd" <<'EOF'
#!/bin/sh
touch "$AD_LOG/ci_group"
EOF
  cat > "$AD/linbin/useradd" <<'EOF'
#!/bin/sh
touch "$AD_LOG/ci_user"
EOF
  cat > "$AD/linbin/loginctl" <<'EOF'
#!/bin/sh
case "$1" in
  enable-linger) echo "linger $2" >> "$AD_LOG/guest_calls" ;;
  show-user) [ -e "$FAKE_SSH/nolinger" ] && echo no || echo yes ;;
esac
EOF
  cat > "$AD/linbin/nft" <<'EOF'
#!/usr/bin/env bash
echo "nft $*" >> "$AD_LOG/guest_calls"
case " $* " in *" -c "*) exit 0 ;; esac
for source; do :; done
if grep -q '^include ' "$source"; then source="$AD_GETC/cifence.nft"; fi
cp "$source" "$AD_LOG/applied_cifence.nft"
EOF
  # Rewrite guest-provision.sh in AD/linbin tests? Even better: provide fake /etc and /home/ci via PATH wrappers only when needed, OR check guest-provision.sh args/stdin via stubbed bash wrapper in $AD/linbin/bash? Wait: no, real guest-provision.sh writes /etc/cifence.nft unless ROOT or chroot.
  # Instead, keep a thin testable PATH stub ONLY for sudo inside MAC/LINUX new-host test OR stub coreutils (mkdir/chmod/chown/touch/cat? no!). Wait: look how clean `sudo` stub in $AD/linbin/sudo is: if `-c` runs `guest-provision`, redirect `/etc/` and `/home/ci/` paths in a copy in `$AD` into `$AD/guest_etc/` and `$AD/guest_home/ci/` before executing REAL `guest-provision.sh`!
  cat > "$AD/linbin/sudo" <<'EOF'
#!/usr/bin/env bash
if [ "$1" = "bash" ] && [ "$2" = "-c" ] && [ "$4" = "guest-provision" ]; then
  sc="$AD_LOG/prov_under_test.sh"
  printf '%s' "$3" | sed -e "s#/home/ci#$AD_GHOME#g" -e "s#/etc/subuid#$AD_GETC/subuid#g" \
    -e "s#/etc/subgid#$AD_GETC/subgid#g" -e "s#/etc/cifence.nft#$AD_GETC/cifence.nft#g" \
    -e "s#/etc/nftables.conf#$AD_GETC/nftables.conf#g" \
    -e "s#/etc/systemd/system#$AD_GETC/systemd/system#g" > "$sc"
  echo "guest_provision pubkey=$5" >> "$AD_LOG/guest_calls"
  exec /bin/bash "$sc" "$5"
fi
exec "$@"
EOF
  cat > "$AD/linbin/chown" <<'EOF'
#!/bin/sh
exit 0
EOF
  # ci's key is written as ci (runner-add's landing review): runuser runs it as this login, stat says ci owns it
  cat > "$AD/linbin/runuser" <<'EOF'
#!/bin/sh
[ "$1 $2 $3" = "-u ci --" ] || exit 9
shift 3
exec "$@"
EOF
  cat > "$AD/linbin/stat" <<'EOF'
#!/bin/sh
[ "$1 $2" = "-c %U" ] && { echo ci; exit 0; }
[ "$1" = -f ] && [ "$2" = %z ] && [ -f "$3" ] && { wc -c < "$3" | tr -d ' '; exit 0; }
echo "fake stat: only -f %z FILE or -c %U (got: $*)" >&2; exit 1
EOF
  cat > "$AD/linbin/find" <<'EOF'
#!/bin/sh
if [ "${AD_GUEST_FIND_FAIL:-0}" = 1 ]; then
  case "$1" in "$AD_GHOME"/*) exit 1 ;; esac
fi
exec /usr/bin/find "$@"
EOF
  cat > "$AD/linbin/systemctl" <<'EOF'
#!/usr/bin/env bash
if [ "$1" = "--user" ]; then exec "$AD_USER_SYSTEMCTL" "$@"; fi
echo "sys_systemctl $*" >> "$AD_LOG/guest_calls"
# cifence.service's ExecStart, as systemd would run it (the unit names /etc/cifence.nft, rewritten here)
if [ "$*" = "reload-or-restart cifence.service" ]; then exec nft -f "$AD_GETC/cifence.nft"; fi
exit 0
EOF
  cat > "$AD/linbin/install" <<'EOF'
#!/usr/bin/env bash
args=()
for a in "$@"; do
  case "$a" in -o|-g) skip=1 ;; *) if [ "${skip:-0}" = 1 ]; then skip=0; else args+=("$a"); fi ;; esac
done
exec /usr/bin/install "${args[@]}"
EOF
  chmod +x "$AD/linbin/"*

  # Host-aware ssh & ssh -G wrapper in $AD/bin
  cat > "$AD/bin/ssh" <<'EOF'
#!/usr/bin/env bash
if [ "$1" = "-G" ]; then
  if [ "${2:-}" = "-F" ]; then exec /usr/bin/ssh "$@"; fi
  printf 'hostname 198.51.100.20\nport 2222\nproxyjump none\nidentityfile ~/.ssh/id_ed25519\n'
  [ -n "${AD_SSH_IDENTITY_FILE:-}" ] && printf 'identityfile %s\n' "$AD_SSH_IDENTITY_FILE"
  exit 0
fi
D="$FAKE_SSH"
printf '%s\n' "$@" >> "$D/argv"
host="${@: -2:1}"
cmd="${@: -1}"
case "$cmd" in
  *ci-provider-host-inventory|*ci-provider-lima-inventory) exec python3 "$D/inventory.py" "$D" ;;
esac
if [[ "$cmd" == *ci-provider-guest-probe ]]; then
  if [ "${AD_GUEST_INCOMPLETE:-0}" = 1 ]; then
    printf 'guest_phys_cpus 4\nguest_mem_bytes 68719476736\n'
    exit 0
  fi
  # Read the separate ci login, while the admin login's runner tree stays empty.
  cmd=${cmd//\/home\/ci/$AD_GHOME}
fi
case "$host" in
  mac-host)
    [ -e "$AD_LOG/mac_unreachable" ] && { echo "ssh: connect to mac-host failed" >&2; exit 255; }
    tee -a "$D/stdin" | env HOME="$AD_MACHOME" PATH="$AD_MACBIN:$PATH" bash -c "$cmd"
    ;;
  mac-host-ci|box-a|box-b|lin-host|lin-host-ci)
    [ -e "$AD_LOG/unreachable_$host" ] && { echo "ssh: unreachable $host" >&2; exit 255; }
    tee -a "$D/stdin" | env -u XDG_CONFIG_HOME HOME="$D/home" PATH="$AD_LINBIN:$PATH" bash -c "$cmd"
    ;;
  *)
    tee -a "$D/stdin" | env -u XDG_CONFIG_HOME HOME="$D/home" PATH="$D/rbin:$PATH" bash -c "$cmd"
    ;;
esac
EOF
  chmod +x "$AD/bin/ssh"

  # Fresh test helper that pins our fake runner tarballs for x86_64 and arm64
  cat > "$AD/runadd.py" <<'PY'
import hashlib, importlib.machinery, importlib.util, os, sys
loader = importlib.machinery.SourceFileLoader("cp", sys.argv[1])
spec = importlib.util.spec_from_loader("cp", loader); m = importlib.util.module_from_spec(spec); loader.exec_module(m)
tgz = sys.argv[2]
sha = hashlib.sha256(open(tgz, "rb").read()).hexdigest()
sz = os.path.getsize(tgz)
m.RUNNER_LINUX_X64_URL = m.RUNNER_LINUX_ARM64_URL = "https://example.invalid/fake-linux.tar.gz"
m.RUNNER_LINUX_X64_SIZE = m.RUNNER_LINUX_ARM64_SIZE = sz
m.RUNNER_LINUX_X64_SHA256 = m.RUNNER_LINUX_ARM64_SHA256 = sha
sys.exit(m.main(sys.argv[3:]))
PY

  export T_GH_RUNNERS="$T/gh/runners.json" AD_LOG="$AD" AD_DL="$AD/dl" AD_MACBIN="$AD/macbin"
  export AD_LINBIN="$AD/linbin" AD_GHOME="$AD/guest_home/ci" AD_GETC="$AD/guest_etc"
  export AD_MACHOME="$AD/machome" AD_USER_SYSTEMCTL="$T/ssh/rbin/systemctl"
  export REGATTA_SSH_CONFIG="$AD/ssh/config"
  mkdir -p "$AD/machome/.ssh" "$AD/clienthome/.ssh"
  printf 'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIFakeAddTestKey00000000000000000000000 test@mac\n' > "$AD/clienthome/.ssh/id_ed25519.pub"
  export REGATTA_CI_SSH_KEY="$AD/clienthome/.ssh/id_ed25519.pub"

  # 1. --runner help names hosts from wharf/linux-runner-slots (never hard-coded) and the container rule
  printf 'box-a:2\nbox-b:4\n' > "$SLOTS"
  rc=0; "$CP" --help > "$T/out" 2>&1 || rc=$?
  check "$rc" "0" "--help exits 0"
  tr '\n' ' ' < "$T/out" | tr -s ' ' | grep -qF 'a runner is a container in one shared Linux VM or host, never a VM per runner'
  check "$?" "0" "--help states shared-VM container rule"
  grep -q 'box-a, box-b' "$T/out"
  check "$?" "0" "--help names hosts dynamically from wharf/linux-runner-slots"

  # 2. R6 refusal on --runner install (physical cores < vCPUs; RAM - 2 GB < memory)
  # --new's guest aliases have rows too: an add registers by capabilities (runner-add's landing review)
  echo '{"box-a": ["linux-share"], "box-a-2": ["linux-share"], "box-a-3": ["linux-share"], "box-a-4": ["linux-share"], "mac-host-ci": ["linux-share"], "lin-host-ci": ["linux-share"]}' > "$CAPS"
  : > "$T/gh/calls"
  rc=0; FAKE_NPROC=8 FAKE_PHYS_CORES=1 FAKE_RAM_BYTES=34359738368 \
    PATH="$AD/bin:$PATH" python3 "$AD/runadd.py" "$CP" "$AD/fake-linux.tar.gz" "$R" --runner install --host box-a --name box-a --labels self-hosted,Linux > "$T/out" 2>&1 || rc=$?
  check "$rc" "0" "R6: 1 unit fits on 1 physical core (with 8 vCPUs)"
  : > "$T/gh/calls"
  rc=0; FAKE_NPROC=8 FAKE_PHYS_CORES=1 FAKE_RAM_BYTES=34359738368 \
    PATH="$AD/bin:$PATH" python3 "$AD/runadd.py" "$CP" "$AD/fake-linux.tar.gz" "$R" --runner install --host box-a --name box-a --labels self-hosted,Linux --instance 2 > "$T/out" 2>&1 || rc=$?
  check "$rc" "2" "R6: 2nd unit refused on 1 physical core even with 8 vCPUs"
  grep -q "R6 limit on box-a: 2 runner units exceed its 1 physical core(s)" "$T/out"; check "$?" "0" "…names physical core R6 limit"
  check "$(grep -c 'registration-token' "$T/gh/calls")" "0" "…no registration token minted on R6 core refusal"
  : > "$T/gh/calls"
  rc=0; FAKE_NPROC=8 FAKE_PHYS_CORES=8 FAKE_RAM_BYTES=15032385536 \
    PATH="$AD/bin:$PATH" python3 "$AD/runadd.py" "$CP" "$AD/fake-linux.tar.gz" "$R" --runner install --host box-a --name box-a --labels self-hosted,Linux --instance 2 > "$T/out" 2>&1 || rc=$?
  check "$rc" "2" "R6: 2nd unit (24g) refused on 14 GB RAM host (12 GB usable after 2 GB reserve)"
  grep -q "12 GB installed + 1 × 12g exceeds RAM less 2 GB" "$T/out"; check "$?" "0" "…names RAM-less-2GB R6 limit"
  check "$(grep -c 'registration-token' "$T/gh/calls")" "0" "…no registration token minted on R6 RAM refusal"

  # 3. --runner add N (no --host): read-only fleet listing + recommended command
  printf 'box-a:1\nbox-b:4\n' > "$SLOTS"
  rc=0; FAKE_NPROC=8 FAKE_PHYS_CORES=4 FAKE_RAM_BYTES=68719476736 \
    PATH="$AD/bin:$PATH" "$CP" "$R" --runner add 2 > "$T/out" 2>&1 || rc=$?
  check "$rc" "0" "--runner add 2 (no --host) succeeds read-only"
  tr '\n' ' ' < "$T/out" | tr -s ' ' | grep -qF 'a runner is a container in one shared Linux VM or host, never a VM per runner'; check "$?" "0" "…states shared-VM rule"
  grep -q 'box-a: units=1 slots=1 cores=4 ram=64 GB .*free=3 cap=4' "$T/out"; check "$?" "0" "…lists box-a units, slots, physical cores, RAM, and R6 room"
  grep -q 'box-b: units=1 slots=4 cores=4 ram=64 GB .*free=3 cap=4' "$T/out"; check "$?" "0" "…lists box-b too"
  RP="$(cd "$R" && pwd -P)"
  grep -qF "next: ci-provider $RP --runner add 2 --host box-a" "$T/out"; check "$?" "0" "…prints single command where 2 fit"

  # 4. --runner add N --host <alias>: dry-run, R6 refusal, live raise of slots + R9 label output
  rc=0; "$CP" "$R" --runner add 2 --host box-a --dry-run > "$T/out" 2>&1 || rc=$?
  check "$rc" "0" "--runner add 2 --host box-a --dry-run exits 0"
  grep -q 'would: add 2 runner instance(s) on box-a' "$T/out"; check "$?" "0" "…prints dry-run plan"
  check "$(cat "$SLOTS")" "$(printf 'box-a:1\nbox-b:4')" "…dry-run leaves wharf/linux-runner-slots untouched"

  # Refuses past R6 physical cores without raising slots
  : > "$T/gh/calls"
  rc=0; FAKE_NPROC=8 FAKE_PHYS_CORES=2 FAKE_RAM_BYTES=68719476736 \
    PATH="$AD/bin:$PATH" python3 "$AD/runadd.py" "$CP" "$AD/fake-linux.tar.gz" "$R" --runner add 2 --host box-a > "$T/out" 2>&1 || rc=$?
  check "$rc" "2" "R6: --runner add 2 --host box-a refused (1+2=3 > 2 physical cores)"
  grep -q "R6 limit on box-a: 3 runner units exceed its 2 physical core(s)" "$T/out"; check "$?" "0" "…names R6 physical core limit"
  check "$(cat "$SLOTS")" "$(printf 'box-a:1\nbox-b:4')" "…slots unchanged on R6 refusal"
  check "$(grep -c 'registration-token' "$T/gh/calls")" "0" "…no token minted on R6 refusal"

  # Refuses past R6 RAM without raising slots
  rc=0; FAKE_NPROC=8 FAKE_PHYS_CORES=8 FAKE_RAM_BYTES=30064771072 \
    PATH="$AD/bin:$PATH" python3 "$AD/runadd.py" "$CP" "$AD/fake-linux.tar.gz" "$R" --runner add 2 --host box-a > "$T/out" 2>&1 || rc=$?
  check "$rc" "2" "R6: --runner add 2 --host box-a refused on 28 GB RAM (26 GB usable < 36g)"
  grep -q "12 GB installed + 2 × 12g exceeds RAM less 2 GB" "$T/out"; check "$?" "0" "…names R6 RAM limit"
  check "$(cat "$SLOTS")" "$(printf 'box-a:1\nbox-b:4')" "…slots still unchanged"

  # Succeeds within R6, raises slots from 1 -> 3, installs instances 2 & 3, prints labels, keeps box-a labels untouched (R9)
  python3 - "$T/gh/runners.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
for r in d["runners"]:
    if r["name"] == "box-a":
        r["labels"].append({"name": "keep-existing", "type": "custom"})
json.dump(d, open(sys.argv[1], "w"))
PY
  rc=0; FAKE_NPROC=8 FAKE_PHYS_CORES=4 FAKE_RAM_BYTES=68719476736 \
    PATH="$AD/bin:$PATH" python3 "$AD/runadd.py" "$CP" "$AD/fake-linux.tar.gz" "$R" --runner add 2 --host box-a > "$T/out" 2>&1 || rc=$?
  check "$rc" "0" "--runner add 2 --host box-a succeeds within R6"
  grep -qxF "box-a:3" "$SLOTS"; check "$?" "0" "…raised box-a slots to 3 (within R6)"
  grep -q "added box-a-2 on box-a (instance 2, labels: self-hosted, Linux, linux-share)" "$T/out"; check "$?" "0" "…prints labels for instance 2 (R9)"
  grep -q "added box-a-3 on box-a (instance 3, labels: self-hosted, Linux, linux-share)" "$T/out"; check "$?" "0" "…prints labels for instance 3 (R9)"
  rc=0; test -f "$UNITS/ci-runner-box-a-2.container" && test -f "$UNITS/ci-runner-box-a-3.container" && test ! -e "$UNITS/ci-runner-box-a-2-2.container" && test ! -e "$UNITS/ci-runner-box-a-3-3.container" || rc=$?
  check "$rc" "0" "…created exact unit filenames box-a-2 and box-a-3 (never double suffix)"
  python3 - "$T/gh/runners.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
names = {r["name"] for r in d["runners"]}
assert "box-a-2" in names and "box-a-3" in names, names
assert "box-a-2-2" not in names and "box-a-3-3" not in names, names
b1 = [r for r in d["runners"] if r["name"] == "box-a"][0]
assert any(l["name"] == "keep-existing" for l in b1["labels"]), b1
PY
  check "$?" "0" "R9: existing runner box-a labels untouched and agentName matches box-a-2/3"

  # 4a. Failed _install_linux_unit leaves wharf/linux-runner-slots unmutated; unread phys_cpus/RAM fail closed
  printf 'box-a:1\nbox-b:4\n' > "$SLOTS"
  : > "$T/gh/calls"
  rc=0; FAKE_NPROC=8 FAKE_PHYS_CORES=0 FAKE_RAM_BYTES=68719476736 \
    PATH="$AD/bin:$PATH" "$CP" "$R" --runner add 1 --host box-a > "$T/out" 2>&1 || rc=$?
  check "$rc" "2" "R6 fail-closed: unreadable physical cores refused even with 8 vCPUs"
  grep -q "physical CPU core count unreadable" "$T/out"; check "$?" "0" "…names unreadable physical cores"
  check "$(cat "$SLOTS")" "$(printf 'box-a:1\nbox-b:4')" "…slots unchanged on fail-closed refusal"
  rc=0; FAKE_NPROC=8 FAKE_PHYS_CORES=8 FAKE_RAM_BYTES=0 \
    PATH="$AD/bin:$PATH" "$CP" "$R" --runner add 1 --host box-a > "$T/out" 2>&1 || rc=$?
  check "$rc" "2" "R6 fail-closed: unreadable RAM size refused"
  grep -q "RAM size unreadable" "$T/out"; check "$?" "0" "…names unreadable RAM"
  touch "$T/ssh/configure.fail"
  rc=0; FAKE_NPROC=4 FAKE_PHYS_CORES=4 FAKE_RAM_BYTES=68719476736 \
    PATH="$AD/bin:$PATH" python3 "$AD/runadd.py" "$CP" "$AD/fake-linux.tar.gz" "$R" --runner add 1 --host box-a > "$T/out" 2>&1 || rc=$?
  rm -f "$T/ssh/configure.fail"
  check "$rc" "2" "--runner add fails cleanly when install fails"
  check "$(cat "$SLOTS")" "$(printf 'box-a:1\nbox-b:4')" "…failed install leaves wharf/linux-runner-slots untouched"

  # 4b. Trust boundary & CLI positional placement before --runner add
  echo false > "$T/gh/private"
  rc=0; PATH="$AD/bin:$PATH" "$CP" "$R" --runner add 1 --host box-a > "$T/out" 2>&1 || rc=$?
  check "$rc" "2" "refuse_forks rejects public repo on --runner add --host"
  grep -q "is public" "$T/out"; check "$?" "0" "…says repo is public"
  rc=0; PATH="$AD/bin:$PATH" "$CP" "$R" --runner add 1 --new mac mac-host > "$T/out" 2>&1 || rc=$?
  check "$rc" "2" "refuse_forks rejects public repo on --runner add --new mac"
  echo true > "$T/gh/private"
  rc=0; (cd "$R" && "$CP" --new mac mac-host --runner add 2 --dry-run) > "$T/out" 2>&1 || rc=$?
  check "$rc" "0" "--new mac <alias> before --runner add parses cleanly without REPO"
  grep -q "ProxyJump mac-host" "$T/out"; check "$?" "0" "…kept mac-host as alias, not repo"
  rc=0; "$CP" --new mac --host extra --runner add 2 --dry-run > "$T/out" 2>&1 || rc=$?
  check "$rc" "2" "--new mac --host without <alias> refused"
  grep -q "requires a host alias" "$T/out"; check "$?" "0" "…says --new requires a host alias"

  # 5. --runner add N --new mac <alias>
  rc=0; "$CP" "$R" --runner add 2 --new mac mac-host --dry-run > "$T/out" 2>&1 || rc=$?
  check "$rc" "0" "--new mac --dry-run exits 0"
  rc=0; grep -q "would: use the balloon limactl" "$T/out" && grep -q "the owner's own Mac hardening step" "$T/out" || rc=$?
  check "$rc" "0" "…dry-run names balloon/tarball Lima and the owner's hardening step"
  check "$(test -e "$AD/ssh/config" && echo wrote || echo clean)" "clean" "…dry-run writes no ssh config"

  # 5a. Pre-flight R6 refusal on Mac with too little RAM or unreadable cores
  rc=0; AD_MAC_CORES=0 AD_MAC_MEM=68719476736 PATH="$AD/bin:$PATH" \
    "$CP" "$R" --runner add 1 --new mac mac-host > "$T/out" 2>&1 || rc=$?
  check "$rc" "2" "R6 fail-closed: --new mac refused when Mac physical cores unreadable (0)"
  grep -q "physical CPU core count unreadable" "$T/out"; check "$?" "0" "…names unreadable Mac physical cores"
  rc=0; AD_MAC_CORES=8 AD_MAC_MEM=17179869184 PATH="$AD/bin:$PATH" \
    "$CP" "$R" --runner add 2 --new mac mac-host > "$T/out" 2>&1 || rc=$?
  check "$rc" "2" "R6: --new mac refused on 16 GB Mac for 2×12g runners"
  grep -q "R6 limit on mac-host" "$T/out"; check "$?" "0" "…names R6 limit"
  check "$(test -e "$AD/ssh/config" && echo wrote || echo clean)" "clean" "…no ssh config written on refusal"

  # 5b. With balloon limactl present (even alongside ~/.local/lima/bin/limactl): skips tarball download, provisions VM + HostKeyAlias
  rm -rf "$AD/limactl" "$AD/mac_curl" "$AD/mac_sudo" "$AD/mac_brew" "$AD/guest_apt" "$AD/guest_calls" "$AD/vm_running" \
         "$AD/ssh/config" "$AD/ssh/known_hosts" "$AD/installed_pkgs" "$AD/ci_group" "$AD/ci_user"
  mkdir -p "$AD/machome/.local/bin" "$AD/machome/.local/lima/bin" "$AD/guest_home/ci/.ssh" "$AD/guest_etc/systemd/system/user@.service.d"
  cp "$AD/balloon_limactl" "$AD/machome/.local/bin/limactl"
  shasum -a 256 "$AD/machome/.local/bin/limactl" | awk '{print $1}' > "$(cfg_own wharf/ci-lima-balloon-sha256)"
  cp "$AD/lima_pkg/bin/limactl" "$AD/machome/.local/lima/bin/limactl"
  rm -rf "$RH/actions-runners/acme/demo"* "$UNITS"/*.container "$T/ssh/vol"/* "$T/ssh/img"/*
  echo '{"total_count":0,"runners":[]}' > "$T/gh/runners.json"
  rc=0; AD_MAC_CORES=8 AD_MAC_MEM=68719476736 FAKE_NPROC=8 FAKE_PHYS_CORES=8 FAKE_RAM_BYTES=68719476736 \
    PATH="$AD/bin:$PATH" python3 "$AD/runadd.py" "$CP" "$AD/fake-linux.tar.gz" "$R" --runner add 2 --new mac mac-host --ssh-port 60122 > "$T/out" 2>&1 || rc=$?
  check "$rc" "0" "--new mac with balloon limactl succeeds"
  python3 - "$(cfg_own wharf/ci-runner-hosts.json)" <<'PY'
import json, sys
route = json.load(open(sys.argv[1]))["mac-host-ci"]
assert route["kind"] == "lima" and route["host"] == "mac-host" and route["user"] == "ci", route
PY
  check "$?" "0" "…retained the Mac parent and admin inventory route for later commands"
  check "$(test -e "$AD/mac_curl" && echo curled || echo none)" "none" "…skipped Lima download when balloon limactl installed"
  grep -q 'BALLOON_LIMACTL create' "$AD/limactl" && ! grep -q 'TARBALL_LIMACTL' "$AD/limactl"
  check "$?" "0" "…preferred drydock balloon ~/.local/bin/limactl over ~/.local/lima/bin/limactl"
  check "$(test -e "$AD/mac_sudo" && echo sudo || echo clean)" "clean" "…never ran sudo on the Mac"
  check "$(test -e "$AD/mac_brew" && echo brew || echo clean)" "clean" "…never ran brew on the Mac"
  grep -q 'BALLOON_LIMACTL create --name=ci --tty=false template://ubuntu-26.04 --vm-type=vz .*--set .*\.ssh\.localPort = 60122' "$AD/limactl"; check "$?" "0" "…created Lima VM using template vz/--set with parameterized ssh port"
  grep -q "apt-get -o DPkg::Lock::Timeout=300 install -y -q podman uidmap slirp4netns passt nftables lsof" "$AD/guest_apt"; check "$?" "0" "…installed guest packages"
  rc=0; grep -q "linger ci" "$AD/guest_calls" && grep -q "nft -f " "$AD/guest_calls" || rc=$?; check "$rc" "0" "…enabled linger and applied cifence"
  rc=0; grep -q '100.64.0.0/10' "$AD/applied_cifence.nft" && grep -q 'fc00::/7' "$AD/applied_cifence.nft" && grep -q 'meta oifname "lo" counter drop' "$AD/applied_cifence.nft" || rc=$?; check "$rc" "0" "…cifence blocks tailnet CGNAT, ULA (the tailnet's range inside it) and the host's own addresses"
  grep -q 'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIFakeAddTestKey' "$AD/guest_home/ci/.ssh/authorized_keys"; check "$?" "0" "…installed pubkey in /home/ci/.ssh/authorized_keys"
  rc=0; grep -q 'Host mac-host-ci' "$AD/ssh/config" && grep -q 'Port 60122' "$AD/ssh/config" && grep -q 'ProxyJump mac-host' "$AD/ssh/config" && grep -q 'HostKeyAlias mac-host-ci' "$AD/ssh/config" || rc=$?; check "$rc" "0" "…wrote ssh alias mac-host-ci with HostKeyAlias"
  grep -qxF 'mac-host-ci:2' "$SLOTS"; check "$?" "0" "…wrote mac-host-ci:2 in wharf/linux-runner-slots"
  rc=0; grep -q "added mac-host-ci on mac-host-ci (instance 1" "$T/out" && grep -q "added mac-host-ci-2 on mac-host-ci (instance 2" "$T/out" || rc=$?; check "$rc" "0" "…installed 2 runners and printed labels"
  grep -q "the owner's own Mac hardening step" "$T/out"; check "$?" "0" "…ended by naming the owner's hardening step"

  # 5c. Without limactl installed: downloads pinned Lima release tarball checked against SHA256SUMS into ~/.local/lima
  # First verify existing Running VM port conflict and guest R6 headroom fail BEFORE provisioning or mutating ssh config
  : > "$AD/limactl"
  rc=0; AD_MAC_CORES=8 AD_MAC_MEM=68719476736 FAKE_NPROC=8 FAKE_PHYS_CORES=8 FAKE_RAM_BYTES=68719476736 \
    PATH="$AD/bin:$PATH" "$CP" "$R" --runner add 1 --new mac mac-host --ssh-port 60123 > "$T/out" 2>&1 || rc=$?
  check "$rc" "2" "--new mac refuses conflicting --ssh-port 60123 against existing ssh alias Port 60122"
  grep -q "conflicts with Port 60123" "$T/out"; check "$?" "0" "…names port conflict before provisioning"
  check "$(wc -l < "$AD/limactl" | tr -d ' ')" "0" "…did not invoke limactl provision on ssh port conflict"
  rm -f "$AD/guest_calls" "$AD/limactl"
  touch "$AD/vm_running"
  rc=0; AD_MAC_CORES=8 AD_MAC_MEM=68719476736 AD_VM_PORT=60122 FAKE_NPROC=8 FAKE_PHYS_CORES=2 FAKE_RAM_BYTES=68719476736 \
    PATH="$AD/bin:$PATH" "$CP" "$R" --runner add 1 --new mac mac-host --ssh-port 60122 > "$T/out" 2>&1 || rc=$?
  check "$rc" "2" "--new mac checks existing Running VM headroom (2 existing + 1 > 2 cores) before provisioning"
  grep -q "3 runner units exceed its 2 physical core(s)" "$T/out"; check "$?" "0" "…names existing VM R6 refusal"
  check "$(test -e "$AD/guest_calls" && echo ran || echo clean)" "clean" "…no provisioning on existing VM R6 refusal"

  rm -rf "$AD/machome/.local" "$AD/limactl" "$AD/mac_curl" "$AD/vm_running" "$AD/ssh/config"
  mkdir -p "$AD/machome/.ssh"
  cat > "$AD/wrap_lima_sha.py" <<'PY'
import hashlib, importlib.machinery, importlib.util, os, sys
import runner_add
orig = runner_add.load_lima_template
arm_sha, x86_sha = sys.argv[2], sys.argv[3]
def patched(ssh_port=60022, cpus=8, memory_gb=32, disk_gb=80):
    d = orig(ssh_port=ssh_port, cpus=cpus, memory_gb=memory_gb, disk_gb=disk_gb)
    d["sha256"]["arm64"] = arm_sha
    d["sha256"]["x86_64"] = x86_sha
    return d
runner_add.load_lima_template = patched
loader = importlib.machinery.SourceFileLoader("cp", sys.argv[1])
spec = importlib.util.spec_from_loader("cp", loader); m = importlib.util.module_from_spec(spec); loader.exec_module(m)
tgz = sys.argv[4]
m.RUNNER_LINUX_X64_URL = m.RUNNER_LINUX_ARM64_URL = "https://example.invalid/fake-linux.tar.gz"
m.RUNNER_LINUX_X64_SIZE = m.RUNNER_LINUX_ARM64_SIZE = os.path.getsize(tgz)
m.RUNNER_LINUX_X64_SHA256 = m.RUNNER_LINUX_ARM64_SHA256 = hashlib.sha256(open(tgz, "rb").read()).hexdigest()
sys.exit(m.main(sys.argv[5:]))
PY
  rm -rf "$RH/actions-runners/acme/demo"* "$UNITS"/*.container "$T/ssh/vol"/* "$T/ssh/img"/*
  echo '{"total_count":0,"runners":[]}' > "$T/gh/runners.json"
  rc=0; AD_MAC_CORES=8 AD_MAC_MEM=68719476736 FAKE_NPROC=8 FAKE_PHYS_CORES=8 FAKE_RAM_BYTES=68719476736 \
    PYTHONPATH="$M/lib" PATH="$AD/bin:$PATH" python3 "$AD/wrap_lima_sha.py" "$CP" "$LIMA_SHA" "$LIMA_X86_SHA" "$AD/fake-linux.tar.gz" \
    "$R" --runner add 1 --new mac mac-host > "$T/out" 2>&1 || rc=$?
  check "$rc" "0" "--new mac without balloon limactl installs pinned Lima into ~/.local/lima"
  check "$(test -x "$AD/machome/.local/lima/bin/limactl" && echo yes || echo no)" "yes" "…unpacked into ~/.local/lima"
  rc=0; grep -q 'SHA256SUMS' "$AD/mac_curl" && grep -q 'lima-2.3.0-Darwin-arm64.tar.gz' "$AD/mac_curl" || rc=$?; check "$rc" "0" "…fetched SHA256SUMS and tarball"
  grep -q 'TARBALL_LIMACTL create' "$AD/limactl"; check "$?" "0" "…used ~/.local/lima/bin/limactl"

  # 5d. Intel Mac (x86_64): loads @lima-sha256-darwin-x86_64 and downloads x86_64 Lima tarball
  rm -rf "$AD/machome/.local" "$AD/limactl" "$AD/mac_curl" "$AD/vm_running" "$AD/ssh/config" \
         "$RH/actions-runners/acme/demo"* "$UNITS"/*.container "$T/ssh/vol"/* "$T/ssh/img"/*
  echo '{"total_count":0,"runners":[]}' > "$T/gh/runners.json"
  rc=0; AD_MAC_ARCH=x86_64 AD_MAC_CORES=8 AD_MAC_MEM=68719476736 FAKE_NPROC=8 FAKE_PHYS_CORES=8 FAKE_RAM_BYTES=68719476736 \
    PYTHONPATH="$M/lib" PATH="$AD/bin:$PATH" python3 "$AD/wrap_lima_sha.py" "$CP" "$LIMA_SHA" "$LIMA_X86_SHA" "$AD/fake-linux.tar.gz" \
    "$R" --runner add 1 --new mac mac-host > "$T/out" 2>&1 || rc=$?
  check "$rc" "0" "--new mac on x86_64 Mac succeeds"
  grep -q 'lima-2.3.0-Darwin-x86_64.tar.gz' "$AD/mac_curl"; check "$?" "0" "…fetched x86_64 Lima tarball"

  # 6. --runner add N --new linux <alias>: dry-run, invalid caps preflight, live provisioning + IdentityFile preservation
  rc=0; "$CP" "$R" --runner add 2 --new linux lin-host --dry-run > "$T/out" 2>&1 || rc=$?
  check "$rc" "0" "--new linux --dry-run exits 0"
  grep -q "would: run guest provisioning over ssh sudo on lin-host" "$T/out"; check "$?" "0" "…prints Linux provision dry-run steps"
  rm -rf "$AD/ssh/config" "$AD/guest_calls" "$AD/guest_apt" "$AD/installed_pkgs" "$AD/ci_group" "$AD/ci_user" \
         "$AD/applied_cifence.nft" "$RH/actions-runners/acme/demo"* "$UNITS"/*.container "$T/ssh/vol"/* "$T/ssh/img"/*
  echo '{bad json' > "$CAPS"
  rc=0; FAKE_NPROC=4 FAKE_PHYS_CORES=4 FAKE_RAM_BYTES=68719476736 \
    PATH="$AD/bin:$PATH" "$CP" "$R" --runner add 1 --new linux lin-host > "$T/out" 2>&1 || rc=$?
  check "$rc" "2" "--new linux refuses invalid ci-runner-caps.json before provisioning"
  check "$(test -e "$AD/guest_calls" && echo ran || echo clean)" "clean" "…did not provision on invalid caps"
  check "$(test -e "$AD/ssh/config" && echo wrote || echo clean)" "clean" "…did not write ssh config on invalid caps"
  echo '{"box-a": ["linux-share"], "lin-host-ci": ["linux-share"], "mac-host-ci": ["linux-share"]}' > "$CAPS"
  echo '{"total_count":0,"runners":[]}' > "$T/gh/runners.json"
  touch "$AD/ci_user"
  mkdir -p "$AD/guest_home/ci/.config/containers/systemd"
  for n in 1 2 3 4; do
    printf 'PodmanArgs=--memory=12g\n' > "$AD/guest_home/ci/.config/containers/systemd/ci-runner-existing-$n.container"
  done
  rc=0; FAKE_PHYS_CORES=4 FAKE_RAM_BYTES=68719476736 PATH="$AD/bin:$PATH" \
    "$CP" "$R" --runner add 1 --new linux lin-host > "$T/out" 2>&1 || rc=$?
  check "$rc" "2" "--new linux counts existing ci units before provisioning through an admin login"
  grep -q '5 runner units exceed its 4 physical core(s)' "$T/out"; check "$?" "0" "…names the actual ci login's R6 limit"
  check "$(test -e "$AD/guest_calls" && echo ran || echo clean)" "clean" "…no provisioning on ci capacity refusal"
  check "$(test -e "$AD/ssh/config" && echo wrote || echo clean)" "clean" "…no ssh config on ci capacity refusal"
  rm -f "$AD/guest_home/ci/.config/containers/systemd/ci-runner-existing-4.container"
  printf 'PodmanArgs=--memory=12g\n' > "$UNITS/ci-runner-admin.container"
  rc=0; FAKE_PHYS_CORES=4 FAKE_RAM_BYTES=68719476736 PATH="$AD/bin:$PATH" \
    "$CP" "$R" --runner add 1 --new linux lin-host > "$T/out" 2>&1 || rc=$?
  check "$rc" "2" "--new linux counts runners in both the admin and ci logins"
  grep -q '5 runner units exceed its 4 physical core(s)' "$T/out"; check "$?" "0" "…separate logins' unit counts are added"
  rm -f "$UNITS/ci-runner-admin.container"
  rc=0; AD_GUEST_FIND_FAIL=1 FAKE_PHYS_CORES=4 FAKE_RAM_BYTES=68719476736 PATH="$AD/bin:$PATH" \
    "$CP" "$R" --runner add 1 --new linux lin-host > "$T/out" 2>&1 || rc=$?
  check "$rc" "2" "--new linux refuses a ci runner directory scan that fails"
  grep -q 'R6 refused fail-closed' "$T/out"; check "$?" "0" "…failed find never becomes zero units"
  check "$(test -e "$AD/guest_calls" && echo ran || echo clean)" "clean" "…no provisioning after failed ci scan"
  rm -f "$AD/guest_home/ci/.config/containers/systemd/"*.container "$AD/ci_user"
  rc=0; AD_GUEST_INCOMPLETE=1 FAKE_PHYS_CORES=4 FAKE_RAM_BYTES=68719476736 PATH="$AD/bin:$PATH" \
    "$CP" "$R" --runner add 1 --new linux lin-host > "$T/out" 2>&1 || rc=$?
  check "$rc" "2" "--new linux refuses an incomplete ci unit reading"
  grep -q 'R6 refused fail-closed' "$T/out"; check "$?" "0" "…missing unit count never means zero"
  check "$(test -e "$AD/guest_calls" && echo ran || echo clean)" "clean" "…no provisioning on incomplete reading"
  : > "$AD/guest_home/ci/.ssh/authorized_keys"
  rc=0; AD_SSH_IDENTITY_FILE='~/.ssh/special_key' FAKE_NPROC=4 FAKE_PHYS_CORES=4 FAKE_RAM_BYTES=68719476736 \
    PATH="$AD/bin:$PATH" python3 "$AD/runadd.py" "$CP" "$AD/fake-linux.tar.gz" "$R" --runner add 2 --new linux lin-host > "$T/out" 2>&1 || rc=$?
  check "$rc" "0" "--new linux provisions Linux host and adds 2 runners"
  python3 - "$(cfg_own wharf/ci-runner-hosts.json)" <<'PY'
import json, sys
assert json.load(open(sys.argv[1]))["lin-host-ci"] == {"kind": "linux", "host": "lin-host", "user": "ci"}
PY
  check "$?" "0" "…retained the Linux admin inventory route for later commands"
  grep -q 'guest_provision pubkey=ssh-ed25519' "$AD/guest_calls"; check "$?" "0" "…ran guest-provision over ssh sudo"
  grep -q 'nft -f ' "$AD/guest_calls"; check "$?" "0" "…applied cifence on Linux host"
  rc=0; grep -q 'Host lin-host-ci' "$AD/ssh/config" && grep -q 'Port 2222' "$AD/ssh/config" && grep -q 'IdentityFile ~/.ssh/special_key' "$AD/ssh/config" || rc=$?; check "$rc" "0" "…wrote ssh alias lin-host-ci preserving non-default IdentityFile"
  grep -q 'IdentityFile ~/.ssh/id_ed25519' "$AD/ssh/config"; check "$?" "1" "…did not emit default OpenSSH IdentityFile"
  grep -qxF 'lin-host-ci:2' "$SLOTS"; check "$?" "0" "…wrote lin-host-ci:2 in slots"
  rc=0; grep -q 'added lin-host-ci on lin-host-ci (instance 1' "$T/out" && grep -q 'added lin-host-ci-2 on lin-host-ci (instance 2' "$T/out" || rc=$?; check "$rc" "0" "…installed 2 runners on lin-host-ci"

  # 5e. Size above R6's 50 GB for four runners so guest boot reservations leave usable RAM.
  rm -rf "$AD/machome/.local" "$AD/limactl" "$AD/lima_create" "$AD/vm_running" "$AD/ssh/config" "$AD/ssh/known_hosts" \
         "$AD/guest_calls" "$AD/installed_pkgs" "$AD/ci_group" "$AD/ci_user" \
         "$RH/actions-runners/acme/demo"* "$UNITS"/*.container "$T/ssh/vol"/* "$T/ssh/img"/*
  mkdir -p "$AD/machome/.local/bin" "$AD/guest_home/ci/.ssh" "$AD/guest_etc/systemd/system/user@.service.d"
  cat > "$AD/machome/.local/bin/limactl" <<'EOF'
#!/usr/bin/env bash
if [ "$1" = "shell" ] && [ "$2" = "ci" ] && echo "$*" | grep -q "HOSTKEY"; then
  printf 'HOSTKEY ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIGuestHostKey0000000000000000000000000\n'
  exit 0
fi
exec "$AD_LOG/balloon_limactl" "$@"
EOF
  chmod +x "$AD/machome/.local/bin/limactl"
  shasum -a 256 "$AD/machome/.local/bin/limactl" | awk '{print $1}' >> "$(cfg_own wharf/ci-lima-balloon-sha256)"
  echo '{"total_count":0,"runners":[]}' > "$T/gh/runners.json"
  rc=0; AD_MAC_CORES=8 AD_MAC_MEM=68719476736 FAKE_NPROC=8 FAKE_PHYS_CORES=8 FAKE_RAM_BYTES=68719476736 \
    PATH="$AD/bin:$PATH" python3 "$AD/runadd.py" "$CP" "$AD/fake-linux.tar.gz" "$R" --runner add 4 --new mac mac-host > "$T/out" 2>&1 || rc=$?
  check "$rc" "0" "--new mac on 64 GB Mac scales VM RAM for 4 runners"
  grep -q -- '--memory=53' "$AD/lima_create"; check "$?" "0" "…sized Lima VM memory to 53 GB for 4x12g + 2g and guest boot reservations"
  grep -q '^mac-host-ci ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIGuestHostKey' "$AD/ssh/known_hosts"; check "$?" "0" "…seeded known_hosts under HostKeyAlias mac-host-ci"

  # 5f. Existing Running VM whose /home/ci units cannot be read refuses fail-closed when guest ssh alias absent
  rm -rf "$AD/ssh/config" "$AD/guest_calls"
  touch "$AD/vm_running"
  cat > "$AD/machome/.local/bin/limactl" <<'EOF'
#!/usr/bin/env bash
if [ "$1" = "shell" ] && [ "$2" = "ci" ]; then
  printf 'guest_phys_cpus 8\nguest_mem_bytes 68719476736\n'
  [ "${AD_GUEST_INCOMPLETE:-0}" = 1 ] || printf 'guest_units_unread 1\n'
  exit 0
fi
exec "$AD_LOG/balloon_limactl" "$@"
EOF
  chmod +x "$AD/machome/.local/bin/limactl"
  rc=0; AD_MAC_CORES=8 AD_MAC_MEM=68719476736 PATH="$AD/bin:$PATH" \
    "$CP" "$R" --runner add 1 --new mac mac-host > "$T/out" 2>&1 || rc=$?
  check "$rc" "2" "--new mac refuses fail-closed on guest_units_unread"
  grep -q 'R6 refused fail-closed' "$T/out"; check "$?" "0" "…explains fail-closed /home/ci read refusal"
  check "$(test -e "$AD/guest_calls" && echo ran || echo clean)" "clean" "…did not provision on unreadable guest units"
  rc=0; AD_GUEST_INCOMPLETE=1 PATH="$AD/bin:$PATH" \
    "$CP" "$R" --runner add 1 --new mac mac-host > "$T/out" 2>&1 || rc=$?
  check "$rc" "2" "--new mac refuses a running VM whose guest probe omits the unit count"
  grep -q 'R6 refused fail-closed' "$T/out"; check "$?" "0" "…incomplete VM probe never becomes zero units"
  check "$(test -e "$AD/guest_calls" && echo ran || echo clean)" "clean" "…no provisioning after incomplete VM probe"

  # 7. Empty slots still prints live GitHub Linux runners; /bin/bash -n parses all embedded runner scripts
  : > "$SLOTS"
  python3 - "$T/gh/runners.json" <<'PY'
import json, sys
json.dump({"total_count": 1, "runners": [{"id": 999, "name": "orphan-lin", "os": "Linux", "status": "online", "busy": False, "labels": [{"name": "self-hosted", "type": "read-only"}, {"name": "Linux", "type": "read-only"}]}]}, open(sys.argv[1], "w"))
PY
  rc=0; "$CP" "$R" --runner add 2 > "$T/out" 2>&1 || rc=$?
  check "$rc" "0" "--runner add 2 with empty slots exits 0"
  rc=0; grep -q 'other GitHub Linux runners: orphan-lin(online)' "$T/out" && grep -q 'no Linux runner hosts configured' "$T/out" || rc=$?
  check "$rc" "0" "…empty slots still surfaces unmatched live GitHub Linux runners"
  python3 - "$M" "$CP" <<'PY'
import importlib.machinery, importlib.util, subprocess, sys
mod_dir, cp_path = sys.argv[1], sys.argv[2]
sys.path.insert(0, mod_dir + "/lib")
import runner_add
loader = importlib.machinery.SourceFileLoader("cp_chk", cp_path)
spec = importlib.util.spec_from_loader("cp_chk", loader); cp_mod = importlib.util.module_from_spec(spec); loader.exec_module(cp_mod)
tpl = runner_add.load_lima_template()
from unittest.mock import patch
with patch.object(runner_add, "ssh_alias_conflict", return_value=None), patch.object(
    runner_add, "ssh_probe_mac", return_value={"system": "Darwin", "phys_cpus": 8, "mem_bytes": 64 * runner_add.GB}
):
    _, _, planned_gb = cp_mod._preflight_new_mac("acme/demo", "mac-host", "mac-host-ci", 4, 60022, ("3", "12g"))
assert planned_gb == 53, planned_gb
assert runner_add.r6_check("mac-host-ci", 4, 8, (planned_gb - 1) * runner_add.GB, "12g")[1] is None
scripts = [
    ("RUNNER_SH", cp_mod.RUNNER_SH),
    ("_GUEST_PROBE_SH", runner_add._GUEST_PROBE_SH),
    ("_MAC_PROBE_SH", runner_add._MAC_PROBE_SH),
    ("HOST_INVENTORY_SH", runner_add.HOST_INVENTORY_SH),
    ("remote_lima_install_script", runner_add.remote_lima_install_script("arm64", tpl, None)),
    ("remote_lima_create_script", runner_add.remote_lima_create_script(tpl, 8, 32)),
    ("guest-provision.sh", runner_add.read_template_file("guest-provision.sh")),
]
for name, src in scripts:
    r = subprocess.run(["/bin/bash", "-n", "-s"], input=src, text=True, capture_output=True)
    assert r.returncode == 0, f"/bin/bash -n failed for {name}: {r.stderr}"
PY
  check "$?" "0" "/bin/bash -n accepts RUNNER_SH and every embedded runner_add shell script"

  # 8. A dedicated host's explicit policy supplies both capacity and the written container caps.
  rm -rf "$RH/actions-runners" "$UNITS" "$T/ssh/podman" "$T/ssh/vol" "$T/ssh/img" "$AD_GHOME/actions-runners" "$AD_GHOME/.config/containers"
  rm -f "$(cfg_own wharf/ci-runner-hosts.json)"
  mkdir -p "$RH/actions-runners/.dist" "$UNITS"
  cp "$AD/fake-linux.tar.gz" "$RH/actions-runners/.dist/fake-linux.tar.gz"
  echo '{"total_count":0,"runners":[]}' > "$T/gh/runners.json"
  echo '{"box-a": ["linux-share"]}' > "$CAPS"
  printf 'box-a:12\n' > "$SLOTS"
  printf 'box-a:units=12,cpus=2,memory=1g\n' > "$(cfg_own wharf/ci-runner-host-limits)"
  rc=0; PATH="$AD/bin:$PATH" "$CP" "$R" --runner install --host box-a --name box-a --labels self-hosted,Linux --instance 2 --dry-run > "$T/out" 2>&1 || rc=$?
  check "$rc" "0" "host policy: second instance dry-run passes"
  grep -qF 'capped at --cpus 2 --memory 1g (wharf/ci-runner-host-limits' "$T/out"; check "$?" "0" "…dry-run names the host policy's caps"
  for instance in 1 2; do
    rc=0; FAKE_NPROC=12 FAKE_PHYS_CORES=1 FAKE_RAM_BYTES=25232932864 \
      PATH="$AD/bin:$PATH" python3 "$AD/runadd.py" "$CP" "$AD/fake-linux.tar.gz" "$R" --runner install --host box-a --name box-a --labels self-hosted,Linux --instance "$instance" > "$T/out" 2>&1 || rc=$?
    check "$rc" "0" "host policy: instance $instance installs past the physical-core ceiling"
  done
  grep -qxF 'PodmanArgs=--cpus=2 --memory=1g --memory-swap=1g' "$UNITS/ci-runner-box-a-2.container"
  check "$?" "0" "…actual quadlet uses host CPU, memory and swap caps"
  rm -f "$(cfg_own wharf/ci-runner-host-limits)"
  : > "$T/gh/calls"
  rc=0; FAKE_NPROC=12 FAKE_PHYS_CORES=1 FAKE_RAM_BYTES=25232932864 \
    PATH="$AD/bin:$PATH" python3 "$AD/runadd.py" "$CP" "$AD/fake-linux.tar.gz" "$R" --runner install --host box-a --name box-a --labels self-hosted,Linux --instance 3 > "$T/out" 2>&1 || rc=$?
  check "$rc" "2" "without host policy: R6 still refuses past physical cores"
  grep -qF '3 runner units exceed its 1 physical core(s)' "$T/out"; check "$?" "0" "…unchanged R6 refusal"
  check "$(grep -c 'registration-token' "$T/gh/calls")" "0" "…no token minted on refusal"
  for bad in 'box-a:units=0,cpus=2,memory=1g' 'box-a:units=12,cpus=0,memory=1g' 'box-a:units=12,cpus=2,memory=511m' \
      'box-a:units=12,cpus=2,memory=1g,work=1g' 'box-a:units=12,cpus=2,memory=1g,work=255m' 'box-a:units=12,cpus=2,memory=1g,work=1G'; do
    printf '%s\n' "$bad" > "$(cfg_own wharf/ci-runner-host-limits)"
    rc=0; PATH="$AD/bin:$PATH" "$CP" "$R" --runner install --host box-a --name box-a --labels self-hosted,Linux --instance 3 > "$T/out" 2>&1 || rc=$?
    check "$rc" "2" "malformed host policy refuses install: $bad"
    grep -qF 'ci-runner-host-limits:' "$T/out"; check "$?" "0" "…names malformed policy"
  done
  check "$(grep -c 'registration-token' "$T/gh/calls")" "0" "…malformed policies mint nothing"
  # 9. A policy ending `,work=` keeps the job work dir in a tmpfs of that size: one Tmpfs= line in the unit, said at install
  printf 'box-a:units=12,cpus=2,memory=1g,work=512m\n' > "$(cfg_own wharf/ci-runner-host-limits)"
  rc=0; PATH="$AD/bin:$PATH" "$CP" "$R" --runner install --host box-a --name box-a --labels self-hosted,Linux --instance 3 --dry-run > "$T/out" 2>&1 || rc=$?
  check "$rc" "0" "host policy with work=: dry-run passes"
  grep -qF "capped at --cpus 2 --memory 1g (wharf/ci-runner-host-limits, at most the host's cores), the job work dir (/runner/actions-runner/_work) a 512m tmpfs in RAM" "$T/out"
  check "$?" "0" "…naming the work dir's tmpfs beside the caps"
  rc=0; FAKE_NPROC=12 FAKE_PHYS_CORES=1 FAKE_RAM_BYTES=25232932864 \
    PATH="$AD/bin:$PATH" python3 "$AD/runadd.py" "$CP" "$AD/fake-linux.tar.gz" "$R" --runner install --host box-a --name box-a --labels self-hosted,Linux --instance 3 > "$T/out" 2>&1 || rc=$?
  check "$rc" "0" "host policy with work=: instance 3 installs"
  grep -qxF 'Tmpfs=/runner/actions-runner/_work:rw,exec,nosuid,nodev,size=512m,mode=1777' "$UNITS/ci-runner-box-a-3.container"
  check "$?" "0" "…its quadlet keeps the job work dir in a 512m tmpfs"
  check "$(grep -c '^Tmpfs=' "$UNITS/ci-runner-box-a-2.container")" "0" "…one installed under a policy without work= has none"
  # a podman below 4.5 has no Tmpfs= key (its generator drops the unit): work= refused there before a token
  echo 4.4.1 > "$T/ssh/podmanver"; : > "$T/gh/calls"
  rc=0; FAKE_NPROC=12 FAKE_PHYS_CORES=1 FAKE_RAM_BYTES=25232932864 \
    PATH="$AD/bin:$PATH" python3 "$AD/runadd.py" "$CP" "$AD/fake-linux.tar.gz" "$R" --runner install --host box-a --name box-a --labels self-hosted,Linux --instance 4 > "$T/out" 2>&1 || rc=$?
  check "$rc" "2" "host policy with work= on podman 4.4: refused"
  grep -qF "box-a's podman is below 4.5, and its policy's work=512m" "$T/out"; check "$?" "0" "…naming the podman floor and the policy's work="
  check "$(grep -c 'registration-token' "$T/gh/calls")" "0" "…before any token"
  check "$(test -f "$UNITS/ci-runner-box-a-4.container" && echo written || echo none)" "none" "…and no unit written"
  rm -f "$T/ssh/podmanver"
  rm -f "$(cfg_own wharf/ci-runner-host-limits)"

  unset T_GH_RUNNERS AD_LOG AD_DL AD_MACBIN AD_LINBIN AD_GHOME AD_GETC AD_MACHOME AD_USER_SYSTEMCTL REGATTA_SSH_CONFIG REGATTA_CI_SSH_KEY
}
runner_add_cases
runner_slots_cases || fails=$((fails+1))

echo "the review of 2026-10-21: the suite's own git config (15)"
check "$(git config --global --list 2>/dev/null | wc -l | tr -d ' ')" "0" "git reads the suite's global config, not the caller's (15)"

echo
if [ "$fails" = 0 ]; then echo "test_ci_provider: all ok"; else echo "test_ci_provider: $fails FAILED"; exit 1; fi
