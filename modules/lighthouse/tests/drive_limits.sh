#!/usr/bin/env bash
# Tests for bin/drive-limits and publish's confidential gate — a stub Google (tests/drive_stub.py) on
# 127.0.0.1, a scratch registry, projects folder, NAS and Drive, a token file for the Keychain. No
# network beyond the loopback, nothing outside a scratch dir.   bash modules/lighthouse/tests/drive_limits.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
B="$(cd "$(dirname "$0")/../bin" && pwd)"
TD="$(cd "$(dirname "$0")" && pwd)"
T=$(mktemp -d); T=$(cd "$T" && pwd -P)
STUB_PID=
trap '[ -n "$STUB_PID" ] && { kill "$STUB_PID" 2>/dev/null; wait "$STUB_PID" 2>/dev/null; }; rm -rf "$T"' EXIT
fails=0
lacks() { broke lacks "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  FAIL $3: found [$2]"; fails=$((fails+1)); else echo "  ok   $3"; fi; }
yes_if() { if [ "$1" "$2" ]; then echo yes; else echo no; fi; }
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }

unset CLAUDE_REPOS_JSON PUBLISH_DRIVE PUBLISH_NAS DRIVE_LIMITS_TOKEN_FILE
export REGATTA_CONFIG="$T/config" PUBLISH_STATE="$T/state" PUBLISH_PROJECTS="$T/projects" HOME="$T/hm"
mkdir -p "$(cfg_own lighthouse)" "$(cfg_own wharf)" "$HOME"
printf 'data:share_d\nvault:share_v\n' > "$(cfg_own lighthouse/shares)"
R="$(cfg_own wharf/repos.json)"   # the config dir's own: ensure reads no other
cat > "$R" <<'JSON'
{"repos": {"sec-a": {}, "grp/sec-b": {}, "pub": {}},
 "scopes": {"secret": {"confidential": true, "repos": ["sec-a", "grp/sec-b"]},
            "open": {"repos": ["pub"]}}}
JSON
cp "$R" "$T/repos.good"

# the stub: one shared drive named share_d, holding the group folder grp
cat > "$T/drive.json" <<'JSON'
{"drives": [{"id": "D1", "name": "share_d"}, {"id": "D2", "name": "share_v"}],
 "files": {"g1": {"name": "grp", "parent": "D1", "limited": false}}, "extra": {}}
JSON
python3 "$TD/drive_stub.py" "$T/drive.json" "$T/port" "$T/requests" &
STUB_PID=$!
for _ in $(seq 1 50); do [ -s "$T/port" ] && break; sleep 0.1; done
PORT=$(cat "$T/port")
# each value through a variable: the publish gate reads `TOKEN…="<8 or more characters>"` as a credential
TU="http://127.0.0.1:$PORT/token" TF="$T/token.json"
export DRIVE_LIMITS_API="http://127.0.0.1:$PORT/drive/v3" DRIVE_LIMITS_TOKEN_URL="$TU"
export DRIVE_LIMITS_AUTH_URL="http://127.0.0.1:$PORT/auth" DRIVE_LIMITS_TOKEN_FILE="$TF"
# gcloud's login is the second source: off unless a case names the stand-in, so the Mac's own never answers
TI="http://127.0.0.1:$PORT/tokeninfo"
export DRIVE_LIMITS_TOKENINFO_URL="$TI" DRIVE_LIMITS_GCLOUD=
G="$T/gcloud"
cat > "$G" <<'SH'
#!/bin/sh
[ "$1 $2 $#" = "auth print-access-token 2" ] || { echo "ERROR: (gcloud) unexpected: $*" >&2; exit 2; }
case "$(cat "$(dirname "$0")/gmode" 2>/dev/null)" in
  reauth) echo "ERROR: (gcloud.auth.print-access-token) Reauthentication failed. cannot prompt during non-interactive execution." >&2; exit 1 ;;
  offline) echo "ERROR: (gcloud.auth.print-access-token) HTTPSConnectionPool: Max retries exceeded" >&2; exit 1 ;;
  record) : > "$(dirname "$0")/../gcalled"; printf '%s\n' at ;;
  *) printf '%s\n' at ;;
esac
SH
chmod +x "$G"
dl() { "$B/drive-limits" "$@" > "$T/out" 2> "$T/err"; echo $?; }
reqs() { [ -f "$T/requests" ] && wc -l < "$T/requests" | tr -d ' ' || echo 0; }
stub() { python3 - "$T/drive.json" "$@" <<'PY'
import json, sys
p = sys.argv[1]; d = json.load(open(p))
sec_a = next((i for i, f in d["files"].items() if f["name"] == "sec-a"), None)   # the id the stub gave it
exec(sys.argv[2]); json.dump(d, open(p, "w"))
PY
[ $? -eq 0 ] || { echo "  FAIL stub: $1"; fails=$((fails+1)); }
}

echo "no Drive destination here"
check "$(dl ensure)" "0" "ensure: nothing publishes to Drive on this host"
check "$(reqs)" "0" "…and asks Google nothing"
check "$(dl apply)" "0" "apply where nothing publishes to Drive: nothing to do"
has "$T/out" "nothing publishes to Drive here" "…saying so"
check "$(dl note)" "0" "note"
check "$(cat "$T/out")" "" "…says nothing"
check "$(dl check)" "0" "check where nothing publishes to Drive: nothing to check"
has "$T/out" "nothing publishes to Drive here" "…saying so"
: > "$(cfg_own lighthouse/drive)"
check "$(dl ensure)" "0" "an empty lighthouse/drive is no destination, as publish reads it"
check "$(reqs)" "0" "…and asks Google nothing"
rm -f "$(cfg_own lighthouse/drive)"

export PUBLISH_DRIVE="$T/drive" PUBLISH_NAS="$T/nas"
mkdir -p "$T/drive/share_d" "$T/drive/share_v" "$T/nas/share_d" "$T/nas/share_v"

echo "no login"
check "$(CLAUDE_REPOS_JSON="$R" "$B/drive-limits" ensure 2> "$T/err"; echo $?)" "2" "ensure under CLAUDE_REPOS_JSON: refused"
has "$T/err" "reads the config dir's registry only" "…saying why"
check "$(dl status)" "1" "status: two folders unverified"
has "$T/out" "login: none on this host" "…no login"
has "$T/out" "share_d/sec-a (secret): not verified" "…names each repo and its scope"
check "$(dl ensure)" "4" "ensure without a login: exit 4"
check "$(dl note)" "0" "note"
has "$T/out" "2 confidential folder(s) not verified" "…counts them"
has "$T/out" "gcloud auth login --enable-gdrive-access" "…names the fix"
has "$T/out" "on this host (grp/sec-b, sec-a), so" "…and names each repo"
drives="share_d share_v $T/drive drive.google.com"
nodrive() { local d; for d in $drives; do lacks "$T/out" "$d" "…no path on the drive ($1): ${d##*/}"; done; }
nodrive "no login"
again() { rm -f "$T/state/drive-limits.note.said"; "$@" > /dev/null; }
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["guarded"] = ["grp"]; json.dump(d, open(sys.argv[1], "w"))' "$R"
again dl note
has "$T/out" "on this host (grp/sec-b, sec-a), so" "a group guard-listed since that ensure: saved names still print in full (names-open S19)"
mv "$R" "$R.away"; again dl note
has "$T/out" "on this host (grp/sec-b, sec-a), so" "a registry gone since that ensure: saved names still render without policy access"
rm -f "$R.away"; cp "$T/repos.good" "$R"
mkdir -p "$T/alone/bin"; cp "$B/drive-limits" "$T/alone/bin/"; cp -R "$TD/../lib" "$T/alone/lib"; rm -f "$T/state/drive-limits.note.said"
python3 "$T/alone/bin/drive-limits" note > "$T/out" 2> "$T/err"
check "$?" "0" "no core beside the tool: the note is still said"
has "$T/out" "on this host (grp/sec-b, sec-a), so" "…and renders its saved names without the core"
HK=$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import find_core; print(find_core.hooks())' "$TD/../lib")
mkdir -p "$(cfg_own regatta)"
lost() { python3 "$TD/policy_lost.py" "$HK" "$(cfg_own regatta/guarded)" "$B/drive-limits" "$1" > "$T/out" 2> "$T/err"; rmdir "$(cfg_own regatta/guarded)"; }
again lost note
has "$T/out" "on this host (grp/sec-b, sec-a), so" "a guard list lost after the note's start: saved names still render"
rm -f "$T/state/drive-limits.note"; lost ensure; again lost note
has "$T/out" "on this host (grp/sec-b, sec-a), so" "…and lost since ensure's start too"
# Old mixed `keys` record (pre-S19): uses available root evidence only (registry or verified non-symlink git root), retaining genuine totals
mkdir -p "$T/projects/root-only/.git" "$T/projects/real-lnk/.git" "$T/projects/sym-git"
ln -s "$T/projects/real-lnk" "$T/projects/sym-repo"
ln -s "$T/projects/real-lnk/.git" "$T/projects/sym-git/.git"
printf '{"text": "⚠ Drive limits: 5 confidential folder(s) ({names})\\n", "keys": ["sec-a", "root-only", "sym-repo", "sym-git", "pub/clients/deal"]}' > "$T/state/drive-limits.note"
again dl note
has "$T/out" "5 confidential folder(s) (root-only, sec-a, 3 unnamed)" "old mixed keys record: names registered/verified git roots and counts links, symlink .git and unlisted folders"
mv "$R" "$R.away"; again dl note
has "$T/out" "5 confidential folder(s) (root-only, 4 unnamed)" "…after policy loss: names verified non-symlink local git root only, keeping total 5"
ln -s "$T/projects" "$T/projects-link"
PUBLISH_PROJECTS="$T/projects-link" again dl note
has "$T/out" "5 confidential folder(s) (root-only, 4 unnamed)" "…with a symlinked projects directory: still names verified local git root and rejects symlinked child"
rm -f "$T/projects-link"
# Legacy mixed keys with NUL entry, symlink-loop projects path, or unexpandable ~user never crash drive-limits note
printf '{"text": "⚠ Drive limits: 2 ({names})\\n", "keys": ["root-only", "a\\u0000b"]}' > "$T/state/drive-limits.note"
rm -f "$T/state/drive-limits.note.said"
check "$(PUBLISH_PROJECTS="$T/projects" dl note)" "0" "…legacy keys with NUL byte exits 0"
has "$T/out" "⚠ Drive limits: 2 (root-only, 1 unnamed)" "…counts NUL-bearing legacy key as unnamed without crashing"
ln -s "$T/loop-b" "$T/loop-a"; ln -s "$T/loop-a" "$T/loop-b"
printf '{"text": "⚠ Drive limits: 1 ({names})\\n", "keys": ["root-only"]}' > "$T/state/drive-limits.note"
rm -f "$T/state/drive-limits.note.said"
check "$(PUBLISH_PROJECTS="$T/loop-a" dl note)" "0" "…legacy keys with symlink-loop PUBLISH_PROJECTS exits 0"
has "$T/out" "⚠ Drive limits: 1 (1 unnamed)" "…counts key as unnamed when projects path loops"
rm -f "$T/state/drive-limits.note.said"
check "$(PUBLISH_PROJECTS="~no_such_user_regatta_99999/proj" dl note)" "0" "…legacy keys with unexpandable ~user PUBLISH_PROJECTS exits 0"
has "$T/out" "⚠ Drive limits: 1 (1 unnamed)" "…counts key as unnamed when ~user cannot expand"
mv "$R.away" "$R"; rm -rf "$T/projects/root-only" "$T/projects/real-lnk" "$T/projects/sym-repo" "$T/projects/sym-git"
# Unrelated open repo registered as a symlink loop or NUL path never crashes drive-limits or publish
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["repos"][sys.argv[2]] = {}; d["repos"]["/srv/a\x00b"] = {}; json.dump(d, open(sys.argv[1], "w"))' "$R" "$T/loop-a"
check "$(dl status)" "1" "unrelated open repo with symlink-loop and NUL path does not crash drive-limits status"
has "$T/out" "sec-a" "…still reports confidential repos"
rm -f "$T/loop-a" "$T/loop-b"
cp "$T/repos.good" "$R"
# An open repo registered by an absolute path is never looked up (its mount may have stopped answering); a confidential
# one keeps its name by its spelling, or by a link into the projects folder that its scope lists
mkdir -p "$T/projects/sec-real"; ln -s "$T/projects/sec-real" "$T/sec-link"
cat > "$T/spy.py" <<'PY'
import importlib.machinery, importlib.util, json, os, sys
sys.dont_write_bytecode = True
ld = importlib.machinery.SourceFileLoader("drive_limits", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("drive_limits", ld)); ld.exec_module(m)
sys.path.insert(0, m.find_core.hooks())
import common
proj, mount, link = sys.argv[2:5]
common.PROJECTS = type(common.PROJECTS)(proj)
reg = {"repos": {"sec-a": {}, mount + "/share/tool": {}, proj + "/sec-abs": {}, link: {}},
       "scopes": {"s": {"confidential": True, "repos": ["sec-a", "sec-abs", link, "sec-loose"]}}}
common.read_registry = lambda *a, **k: (reg, False)
seen = []
for name in ("lstat", "stat", "readlink", "scandir", "listdir"):
    def spy(path=".", *a, _real=getattr(os, name), **k):
        if str(path).startswith(mount):
            seen.append(str(path))
        return _real(path, *a, **k)
    setattr(os, name, spy)
keys, _conf, established = m._confidential_read_full()
m.confidential_read()
print(len(seen), sorted(keys), sorted(established))
PY
check "$(python3 "$T/spy.py" "$B/drive-limits" "$T/projects" "$T/nas-mnt" "$T/sec-link")" \
  "0 ['sec-a', 'sec-abs', 'sec-loose', 'sec-real'] ['sec-a', 'sec-abs', 'sec-real']" \
  "an open repo's absolute path is never looked up; a confidential one registered by path or by a link keeps its name"
rm -rf "$T/projects/sec-real" "$T/sec-link"
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["scopes"]["secret"]["repos"] += ["pub/clients/deal", "glob-*"]; json.dump(d, open(sys.argv[1], "w"))' "$R"
mkdir -p "$T/projects/glob-cand"
printf '%s\n' "$T/projects" > "$(cfg_own regatta/projects)"
dl ensure > /dev/null; dl note > /dev/null
has "$T/out" "4 confidential folder(s) not verified limited on this host (grp/sec-b, sec-a, 2 unnamed), so" "unregistered scope entries and glob-discovered folders are counted separately from established repo names"
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["repos"]["/glob-cand"] = {}; json.dump(d, open(sys.argv[1], "w"))' "$R"
dl ensure > /dev/null; again dl note
has "$T/out" "(grp/sec-b, sec-a, 2 unnamed), so" "…and a registered repo outside the projects folder names no folder inside it"
rm -rf "$T/projects/glob-cand" "$(cfg_own regatta/projects)"
cp "$T/repos.good" "$R"
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["scopes"]["secret"]["repos"] += ["cl/b\udcff"]; json.dump(d, open(sys.argv[1], "w"))' "$R"
check "$(dl ensure)" "4" "a folder whose name is not UTF-8: ensure still saves its note"
again dl note; has "$T/out" "(grp/sec-b, sec-a, 1 unnamed), so" "…and the note counts it"
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["repos"]["cl/b\udcff"] = {}; json.dump(d, open(sys.argv[1], "w"))' "$R"
check "$(dl ensure)" "4" "…registered too: ensure still saves its note"
again dl note; has "$T/out" "(grp/sec-b, sec-a, 1 unnamed), so" "…and the note is said, the registered key a count"
cp "$T/repos.good" "$R"
printf '{"client_id": "c", "refresh_token": "rt"}' > "$TF"
DEAD="http://127.0.0.1:1/token"
check "$(DRIVE_LIMITS_TOKEN_URL="$DEAD" dl ensure)" "1" "Google not answering: exit 1"
rm -f "$TF"; dl note > /dev/null
has "$T/out" "on this host (grp/sec-b, sec-a): Drive or its login did not answer" "…the note names each repo"
nodrive "no answer"
printf '⚠ Drive limits: 2 folder(s), as an older ensure saved it\n' > "$T/state/drive-limits.note"; dl note > /dev/null
check "$(cat "$T/out")" "⚠ Drive limits: 2 folder(s), as an older ensure saved it" "a note saved before the names: said as it is"
printf '{"text": "⚠ {names}", "keys": "sec-a"}' > "$T/state/drive-limits.note"
check "$(dl note) $(cat "$T/out")" "0 " "a record that is not ensure's: not said"
dl ensure > /dev/null; dl note > /dev/null
check "$(dl note)" "0" "note again"
check "$(cat "$T/out")" "" "…says it once"
check "$(dl apply)" "4" "apply without a login: exit 4"

echo "gcloud's login"
check "$(DRIVE_LIMITS_GCLOUD="$G" dl status)" "1" "status with gcloud's login: the folders still unverified"
has "$T/out" "login: gcloud's (acct-owner)" "…names gcloud's account"
n=$(reqs)
check "$(DRIVE_LIMITS_GCLOUD="$G" dl apply --dry-run)" "0" "a dry run on gcloud's token"
check "$(sed -n "$((n+1)),\$p" "$T/requests" | grep -c '^GET /drive/v3/drives$')" "1" "…reads the drives with it"
check "$(yes_if -e "$T/state/drive-limits.json")" "no" "…and writes no record"
echo reauth > "$T/gmode"
check "$(DRIVE_LIMITS_GCLOUD="$G" dl apply)" "4" "gcloud asking to sign in again: exit 4"
has "$T/err" "Reauthentication failed" "…quoting gcloud"
has "$T/err" "gcloud auth login --enable-gdrive-access" "…and naming the fix"
rm -f "$T/gmode"
stub 'd["gscope"] = "https://www.googleapis.com/auth/cloud-platform openid"'
check "$(DRIVE_LIMITS_GCLOUD="$G" dl apply)" "4" "gcloud's token without Drive: exit 4"
has "$T/err" "(acct-owner) has no Drive access" "…saying so"
stub 'd.pop("gscope")'
n=$(reqs)
check "$(DRIVE_LIMITS_GCLOUD="$T/no-gcloud" dl apply)" "4" "a gcloud path that does not run: exit 4"
check "$(reqs)" "$n" "…and Google is asked nothing"
echo offline > "$T/gmode"
check "$(DRIVE_LIMITS_GCLOUD="$G" dl apply)" "1" "gcloud failing offline: a plain failure, exit 1"
lacks "$T/err" "gcloud auth login" "…asking no sign-in"
rm -f "$T/gmode"
mkdir -p "$T/pathbin" && cp "$G" "$T/pathbin/gcloud" && echo record > "$T/pathbin/gmode"
check "$(env -u DRIVE_LIMITS_GCLOUD PATH="$T/pathbin:$PATH" "$B/drive-limits" apply 2> "$T/err" > /dev/null; echo $?)" "4" \
  "a token file named and no stand-in: gcloud on PATH is never run"
check "$(yes_if -e "$T/gcalled")" "no" "…the gcloud on PATH was not called"
rm -f "$T/pathbin/gmode"

echo "login"
cat > "$T/client.json" <<'JSON'
{"installed": {"client_id": "cid", "client_secret": "csec"}}
JSON
cat > "$T/browser.py" <<'PY'
import sys, urllib.parse, urllib.request
q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(sys.argv[1]).query))
assert q["code_challenge_method"] == "S256" and q["access_type"] == "offline", q
urllib.request.urlopen(q["redirect_uri"] + "/?" + urllib.parse.urlencode({"code": "the-code", "state": q["state"]})).read()
PY
export DRIVE_LIMITS_OAUTH_BROWSER="python3 $T/browser.py" DRIVE_LIMITS_LOGIN_WAIT=20
check "$(dl login --client "$T/no-such.json")" "1" "a client file that is not there: refused"
echo '{"web": {"client_id": "x", "client_secret": "y"}}' > "$T/web.json"
check "$(dl login --client "$T/web.json")" "1" "a web client: refused"
has "$T/err" "not a Desktop client" "…saying why"
stub 'd["scope"] = "openid"'
check "$(dl login --client "$T/client.json")" "1" "a consent with Drive unticked: refused"
check "$(yes_if -e "$T/token.json")" "no" "…and nothing kept"
stub 'd.pop("scope")'
check "$(dl login --client "$T/client.json")" "0" "the consent"
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["refresh_token"], d["client_id"])' "$T/token.json")" "rt cid" \
  "…keeps the refresh token with its client"
check "$(stat -c %a "$T/token.json" 2>/dev/null || stat -f %Lp "$T/token.json")" "600" "…readable by its owner alone"

echo reauth > "$T/gmode"
check "$(DRIVE_LIMITS_GCLOUD="$G" dl apply --dry-run)" "0" "its own login comes first: gcloud's lapse does not matter"
rm -f "$T/gmode"

echo "apply: a folder is made only by a publish"
writes() { grep -cE '^(POST|PATCH) /drive' "$T/requests"; }
check "$(dl apply --dry-run)" "0" "a dry run"
has "$T/out" "share_d/sec-a has no folder yet: its first publish --data makes and limits it" "…says a missing folder waits for a publish"
check "$(yes_if -e "$T/state/drive-limits.json")" "no" "…and writes no record"
check "$(dl apply)" "0" "apply with no folder there"
check "$(writes)" "0" "…makes none (a limited folder's name is still every member's to see)"
check "$(python3 -c 'import json,sys; print(sorted(json.load(open(sys.argv[1]))["absent"]))' "$T/state/drive-limits.json")" \
  "['grp/sec-b', 'sec-a']" "…and records both as absent"
check "$(dl check)" "0" "check: absent is settled"
has "$T/out" "0 limited, 2 not made" "…saying so"
before=$(reqs)
check "$(dl ensure)" "0" "ensure with both absent"
check "$(reqs)" "$before" "…asks Google nothing"
stub 'd["files"]["h1"] = {"name": "sec-a", "parent": "D1", "limited": False}'
check "$(dl check --live)" "1" "a folder made by hand: check --live finds it open"
has "$T/out" "sec-a: the folder still inherits the drive's members" "…saying so"
check "$(dl apply)" "0" "apply limits a folder that is there"
has "$T/out" "limited share_d/sec-a" "…saying so"
check "$(writes)" "1" "…one PATCH, no folder made"
check "$(dl apply --create)" "2" "--create without --repo: usage"
check "$(dl apply --repo pub --create)" "2" "--repo of an open repo: exit 2"
check "$(dl apply --repo grp/sec-b --create --dry-run)" "0" "--repo --create, a dry run"
has "$T/out" "would create grp/sec-b and limit it" "…says what it would make"
check "$(writes)" "1" "…and makes nothing"
check "$(dl apply --repo grp/sec-b --create)" "0" "--repo --create: publish's road"
has "$T/out" "created share_d/grp/sec-b" "…makes the folder in its group folder, which is found, not made again"
has "$T/out" "limited share_d/grp/sec-b" "…and limits it"
has "$T/out" "✓ share_d/grp/sec-b is limited to the drive's Managers" "…and reads it back"
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(sorted((n,f["parent"],f["limited"]) for n,f in [(v["name"],v) for v in d["files"].values()]))' "$T/drive.json")" \
  "[('grp', 'D1', False), ('sec-a', 'D1', True), ('sec-b', 'g1', True)]" "the stub holds both, limited; the group folder stays as it was"
check "$(python3 -c 'import json,sys; print(sorted(json.load(open(sys.argv[1]))["absent"]))' "$T/state/drive-limits.json")" \
  "[]" "…neither is absent any more"
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["share"], d["drive"], sorted(d["folders"]))' "$T/state/drive-limits.json")" \
  "share_d D1 ['grp/sec-b', 'sec-a']" "the record names the share, its drive and both folders"
n=$(grep -cE '^(POST|PATCH) /drive' "$T/requests")
check "$(dl apply)" "0" "apply again"
check "$(grep -cE '^(POST|PATCH) /drive' "$T/requests")" "$n" "…changes nothing on Drive"
check "$(dl check)" "0" "check: both verified"
has "$T/out" "2 limited, 0 not made" "…saying so"
before=$(reqs)
check "$(dl ensure)" "0" "ensure with everything verified"
check "$(reqs)" "$before" "…asks Google nothing"
check "$(dl note)" "0" "note"
check "$(cat "$T/out")" "" "…an empty note clears the earlier one, said once as the change"
check "$(dl apply --scope open)" "2" "apply --scope of an open scope: exit 2"
check "$(dl apply --scope)" "2" "apply --scope with no name: usage"
check "$(dl apply --bogus)" "2" "apply with a flag it does not know: usage"

echo "a folder someone shared"
stub 'd["extra"][sec_a] = [{"id": "x1", "type": "anyone", "role": "reader"}]'
check "$(dl check)" "0" "check without --live reads the record only"
check "$(dl check --live)" "1" "check --live finds the share"
has "$T/out" "sec-a: limited, but 1 more can read it: anyone as reader" "…naming it"
check "$(python3 -c 'import json,sys; print(sorted(json.load(open(sys.argv[1]))["folders"]))' "$T/state/drive-limits.json")" \
  "['grp/sec-b']" "…and drops that folder's record"
check "$(dl ensure)" "1" "ensure: the share keeps it unverified"
dl note > /dev/null
has "$T/out" "1 confidential folder(s) could not be limited (sec-a) — " "…the note names it"
nodrive "a share found"
stub 'd["extra"] = {}'
check "$(dl ensure)" "0" "the share removed: ensure verifies it again"
stub 'd["files"][sec_a]["limited"] = False'
check "$(dl check --live)" "1" "a folder unlimited by hand: check --live finds it"
has "$T/out" "sec-a: the folder still inherits the drive's members" "…saying so"
check "$(dl apply)" "0" "apply limits it again"

echo "two folders of one name"
stub 'd["files"]["f9"] = {"name": "sec-a", "parent": "D1", "limited": True}'
rm -f "$T/state/drive-limits.json"
check "$(dl apply)" "1" "apply: refused"
has "$T/out" "two folders named sec-a in one parent" "…saying why"
has "$T/out" "✓ share_d/grp/sec-b" "…the other folder still recorded"
stub 'del d["files"]["f9"]'
check "$(dl apply)" "0" "one again: apply"
stub 'd["files"][sec_a]["name"] = "sec-a-old"; d["files"]["f8"] = {"name": "sec-a", "parent": "D1", "limited": False}'
check "$(dl check --live)" "1" "the verified folder moved and an open one made in its place: check --live"
has "$T/out" "share_d/sec-a: the folder at that path is no longer the one verified limited" "…finds it by path, saying so"
check "$(python3 -c 'import json,sys; print(sorted(json.load(open(sys.argv[1]))["folders"]))' "$T/state/drive-limits.json")" \
  "['grp/sec-b']" "…and drops that folder's record"
stub 'o = next(i for i, f in d["files"].items() if f["name"] == "sec-a-old"); del d["files"]["f8"]; d["files"][o]["name"] = "sec-a"'
check "$(dl apply)" "0" "the folder back: apply"
check "$(dl check --live)" "0" "…and check --live reads it limited"
stub 'd["files"][sec_a]["name"] = "sec-a-old"; d["files"]["f7"] = {"name": "sec-a", "parent": "D1", "limited": True}'
check "$(dl check --live)" "0" "a limited folder made in the moved one's place: check --live"
has "$T/out" "re-verified share_d/sec-a: the folder at that path is a new one, read back limited" "…says it re-verified"
lacks "$T/out" "✗" "…and prints no failure"
stub 'o = next(i for i, f in d["files"].items() if f["name"] == "sec-a-old"); del d["files"]["f7"]; d["files"][o]["name"] = "sec-a"'
check "$(dl check --live)" "0" "the first folder back: check --live re-verifies it"

echo "the registry"
echo '{"repos": {}, "scopes": {"secret": {"confidential": true, "repos": "sec-a"}}}' > "$R"
check "$(dl apply)" "2" "a confidential scope whose repos is no list: exit 2, nothing judged"
echo '{ torn' > "$R"
check "$(dl check)" "2" "a torn registry: exit 2"
check "$(dl ensure)" "2" "…ensure too"
cp "$T/repos.good" "$R"
stub 'd["refresh"] = "bad"'
rm -f "$T/state/drive-limits.json"
check "$(dl apply)" "4" "a login that no longer refreshes: exit 4"
has "$T/err" "no longer refreshes" "…saying so"
stub 'd.pop("refresh")'
check "$(dl apply)" "0" "apply"

echo "publish's gate"
P="$T/projects"
mkdir -p "$P/sec-a/docs" "$P/grp/sec-b" "$P/pub" "$P/sec-ab"
echo s > "$P/sec-a/docs/x.md"; echo b > "$P/grp/sec-b/y.md"; echo p > "$P/pub/z.md"; echo n > "$P/sec-ab/w.md"
pub() { "$B/publish" "$@" > "$T/out" 2> "$T/err"; echo $?; }
# the Drive mount is a plain folder here: a folder made through the API shows in it only once a case says
# Drive for Desktop synced it down (`shown`); publish never makes a confidential repo's own folder itself
shown() { mkdir -p "$T/drive/share_d/$1"
  [ "$(uname)" = Darwin ] || return 0
  local id; id=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["folders"][sys.argv[2]]["id"])' "$T/state/drive-limits.json" "$1")
  xattr -w 'com.google.drivefs.item-id#S' "$id" "$T/drive/share_d/$1"; }
check "$(pub --data "$P/sec-a/docs/x.md")" "1" "a verified folder this host's mount does not show yet"
has "$T/err" "its limited folder is not in this host's Drive mount yet" "…holds the Drive copy, saying why"
check "$(yes_if -e "$T/drive/share_d/sec-a")" "no" "…and makes no folder of that name itself"
shown sec-a
if [ "$(uname)" = Darwin ]; then
  xattr -w 'com.google.drivefs.item-id#S' other-id "$T/drive/share_d/sec-a"
  check "$(pub --data "$P/sec-a/docs/x.md")" "1" "the mount's folder is not the Drive folder verified limited"
  has "$T/err" "is not the one verified limited (Drive id other-id there" "…holds the Drive copy, saying why"
  check "$(yes_if -e "$T/drive/share_d/sec-a/docs")" "no" "…copying nothing into it"
  xattr -d 'com.google.drivefs.item-id#S' "$T/drive/share_d/sec-a"
  check "$(pub --data "$P/sec-a/docs/x.md")" "1" "a mount folder with no Drive id: held as well"
  shown sec-a
fi
mv "$T/drive/share_d" "$T/share_d.aside"
check "$(pub --data "$P/sec-a/docs/x.md")" "1" "a verified folder, the Drive mount's share folder missing"
has "$T/err" "is not there (not mounted, or not running)" "…put's own down miss queues it"
lacks "$T/err" "is not the one verified limited" "…never the id check's hold, on a folder not there to read"
mv "$T/share_d.aside" "$T/drive/share_d"
check "$("$B/publish" --retry > "$T/out" 2> "$T/err"; echo $?)" "0" "the mount back: the retry delivers"
# the Drive share's stat never returns: the gate's look and put's share one probe, so the call waits once
cat > "$T/hung.py" <<'PY'
import contextlib, importlib.machinery, importlib.util, io, pathlib, sys, threading, time
loader = importlib.machinery.SourceFileLoader("publish", sys.argv[1])
pub = importlib.util.module_from_spec(importlib.util.spec_from_loader("publish", loader))
sys.dont_write_bytecode = True   # no __pycache__ beside the tool (a Linux python writes one there)
loader.exec_module(pub)
# Leave healthy probes room to answer on a loaded runner too.
pub.PROBE_TIMEOUT = 2.0
hung, real, never, waits = pathlib.Path(sys.argv[2]), pathlib.Path.is_dir, threading.Event(), []
pathlib.Path.is_dir = lambda self: (waits.append(self), never.wait()) if self == hung else real(self)
out, err = io.StringIO(), io.StringIO()
with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
    rc = pub.main(["--data", sys.argv[3]])
err = err.getvalue()
print("rc", rc, "waits", len(waits), "drive", err.count(f"→ drive queued: {hung} did not answer in 2 s"))
PY
check "$(python3 "$T/hung.py" "$B/publish" "$T/drive/share_d" "$P/sec-a/docs/x.md" 2>&1)" "rc 1 waits 1 drive 1" "a confidential repo's file, the Drive share hung: queued after one wait, the gate's and put's"
check "$("$B/publish" --retry > "$T/out" 2> "$T/err"; echo $?)" "0" "…and the retry delivers once it answers"
check "$(pub --data "$P/sec-a/docs/x.md")" "0" "a verified confidential repo's file"
check "$(cat "$T/drive/share_d/sec-a/docs/x.md")" "s" "…reaches Drive"
check "$(yes_if -e "$T/nas/share_d/sec-a")" "no" "…never the NAS"
has "$T/err" "→ nas refused: sec-a is a confidential scope's repo, and the nas share has no per-folder limit" "…saying why"
check "$(ls "$T/state/queue" 2>/dev/null | grep -c json | tr -d ' ')" "0" "…and the NAS copy is not queued"
check "$(pub --data --strict "$P/sec-a/docs/x.md")" "1" "--strict: one destination is not both"
check "$(pub --data "$P/pub/z.md")" "0" "an open repo's file"
check "$(cat "$T/nas/share_d/pub/z.md")" "p" "…reaches the NAS too"
check "$(pub --data "$P/sec-ab/w.md")" "0" "a repo whose name only starts like a confidential one"
check "$(cat "$T/nas/share_d/sec-ab/w.md")" "n" "…is not gated"
check "$(pub --vault "$P/sec-a/docs/x.md")" "0" "--vault is never gated"
check "$(cat "$T/nas/share_v/sec-a/docs/x.md")" "s" "…the NAS's vault takes it"
python3 - "$T/state/drive-limits.json" <<'PY'
import json, sys
p = sys.argv[1]; d = json.load(open(p)); d["folders"].pop("grp/sec-b"); json.dump(d, open(p, "w"))
PY
stub 'del d["files"][next(i for i, f in d["files"].items() if f["name"] == "sec-b")]'
n=$(writes)
check "$(pub --data --dry-run "$P/grp/sec-b/y.md")" "0" "a repo's first copy, a dry run"
has "$T/out" "(held: grp/sec-b is a confidential scope's repo" "…shows it would be held"
has "$T/out" "its folder is made and limited by this copy" "…until this copy makes the folder"
check "$(writes)" "$n" "…and makes nothing"
check "$(pub --data "$P/grp/sec-b/y.md")" "1" "a repo's first copy"
has "$T/err" "publish: drive-limits: created share_d/grp/sec-b" "…makes its folder"
has "$T/err" "publish: drive-limits: ✓ share_d/grp/sec-b is limited" "…limits it and reads it back"
has "$T/err" "→ drive queued: grp/sec-b is a confidential scope's repo, and its limited folder is not in this host's Drive mount yet" "…and holds the copy until the mount shows it"
check "$(yes_if -e "$T/drive/share_d/grp/sec-b")" "no" "…never making a second folder of that name in the mount"
check "$(( $(writes) - n ))" "2" "…one POST and one PATCH"
shown grp/sec-b
check "$("$B/publish" --retry > "$T/out" 2> "$T/err"; echo $?)" "0" "the mount shows it: the retry copies"
check "$(cat "$T/drive/share_d/grp/sec-b/y.md")" "b" "…into the limited folder"
check "$(( $(writes) - n ))" "2" "…writing nothing more on Drive"
python3 - "$T/state/drive-limits.json" <<'PY'
import json, sys
p = sys.argv[1]; d = json.load(open(p)); d["folders"].pop("grp/sec-b"); json.dump(d, open(p, "w"))
PY
mv "$TF" "$T/token.aside"
check "$(pub --data "$P/grp/sec-b/y.md")" "1" "no login here: the Drive copy is held"
has "$T/err" "→ drive queued: grp/sec-b is a confidential scope's repo, and its folder in share_d is not verified limited on this host (no Drive login" "…saying why"
check "$("$B/publish" --retry > "$T/out" 2> "$T/err"; echo $?)" "1" "a retry still holds it"
mv "$T/token.aside" "$TF"
check "$("$B/publish" --retry > "$T/out" 2> "$T/err"; echo $?)" "0" "the login back: the retry reads the folder limited and delivers"
python3 - "$T/state/drive-limits.json" <<'PY'
import json, sys
p = sys.argv[1]; d = json.load(open(p)); d["share"] = "other"; json.dump(d, open(p, "w"))
PY
check "$(pub --data "$P/sec-a/docs/x.md")" "0" "a record of another share: read again, then copied"
check "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["share"])' "$T/state/drive-limits.json")" "share_d" "…the record rebuilt for this share"
echo '{ torn' > "$R"
check "$(pub --data "$P/pub/z.md")" "1" "a torn registry refuses the whole --data call"
has "$T/err" "nothing copied" "…saying so"
check "$(pub --vault "$P/pub/z.md")" "0" "…and --vault still copies"
cp "$T/repos.good" "$R"

echo "publish's gate: the scopes' own rule, and a Mac's case"
# counted, not named: on a Mac's case-blind disk `-e Sec-A` finds the sec-a an earlier case published
files() { find "$T/nas" "$T/drive" | wc -l | tr -d ' '; }
mkdir -p "$(cfg_own regatta)" "$P/sec-abs" "$P/client-new" "$P/Sec-A"
printf '%s\n' "$P" > "$(cfg_own regatta/projects)"   # the core's projects folder, for an entry by path
echo q > "$P/sec-abs/f.md"; echo c > "$P/client-new/f.md"; echo k > "$P/Sec-A/f.md"
python3 - "$R" "$P" <<'PY'
import json, sys
p, proj = sys.argv[1], sys.argv[2]; d = json.load(open(p))
d["scopes"]["secret"]["repos"] += [proj + "/sec-abs", "client-*", "Vault-*"]   # none listed under repos
json.dump(d, open(p, "w"))
PY
check "$(pub --data --dry-run "$P/sec-abs/f.md")" "0" "a repo a confidential scope names by path, a dry run"
has "$T/out" "(refused: sec-abs is a confidential scope's repo, and the nas share" "…is gated: never the NAS"
has "$T/out" "(held: sec-abs is a confidential scope's repo" "…and Drive holds it"
check "$(pub --data --dry-run "$P/client-new/f.md")" "0" "a repo only a scope's glob takes, the registry not listing it"
has "$T/out" "(refused: client-new is a confidential scope's repo, and the nas share" "…is gated too"
check "$(dl check)" "1" "drive-limits sees the repos a glob and an entry by path take on disk"
has "$T/out" "share_d/client-new (secret): not verified limited" "…the glob's"
has "$T/out" "share_d/sec-abs (secret): not verified limited" "…the entry by path's"
check "$(dl apply --repo client-new --create --dry-run)" "0" "apply --repo takes a repo only a glob names"
check "$(dl apply --repo client-new/ --create --dry-run)" "0" "apply --repo with a trailing slash"
has "$T/out" "would create client-new and limit it" "…names the repo's own folder"
lacks "$T/out" "client-new/ " "…never a nameless folder below it"
check "$(dl apply --repo "$P/client-new" --dry-run)" "0" "apply --repo by its path under the projects folder"
check "$(dl apply --repo client-new/../pub --create --dry-run)" "2" "apply --repo with a .. part: refused"
has "$T/err" "not a repo key under the projects folder" "…saying why"
mkdir -p "$P/grp2/x-deep"
python3 -c 'import json,sys; p=sys.argv[1]; d=json.load(open(p)); d["scopes"]["secret"]["repos"].append("*-deep"); json.dump(d, open(p, "w"))' "$R"
dl check > /dev/null
has "$T/out" "share_d/grp2/x-deep (secret): not verified limited" "…and one a glob's * takes below the top level"
mkdir -p "$P/a1/b/c/d/y-deep"
dl check > /dev/null
has "$T/out" "share_d/a1/b/c/d/y-deep (secret): not verified limited" "…and one five folders down: the walk has no depth cap"
entry() { python3 -c 'import json,sys; p,op,e=sys.argv[1:]; d=json.load(open(p)); r=d["scopes"]["secret"]["repos"]; r.append(e) if op=="+" else r.remove(e); json.dump(d, open(p, "w"))' "$R" "$@"; }
entry + '*projects*'   # a word of the scratch projects folder's own path, which no key holds
dl check > /dev/null
lacks "$T/out" "share_d/pub (secret)" "a relative glob is matched against the key, never the folder's whole path"
check "$(pub --data --dry-run "$P/pub/z.md")" "0" "…an open repo's file, a dry run"
lacks "$T/out" "pub is a confidential scope's repo" "…is not gated by it"
check "$(dl apply --repo pub --dry-run)" "2" "…and apply --repo takes no scope for it"
has "$T/err" "pub is no confidential scope's repo" "…saying so"
entry - '*projects*'
mkdir -p "$T/stale/secretproj" "$T/stale/zz"
cat > "$T/stale.py" <<'PY'
import errno, importlib.machinery, importlib.util, os, sys, types
sys.dont_write_bytecode = True   # the loader would write a cache beside the tool
ld = importlib.machinery.SourceFileLoader("drive_limits", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("drive_limits", ld)); ld.exec_module(m)
sys.path.insert(0, m.find_core.hooks())
import common  # noqa: E402
top = os.path.realpath(sys.argv[2])
class Stale:   # an entry whose every test fails, as a stale NFS handle's does
    name, path = "aaa-stale", os.path.join(top, "aaa-stale")
    def is_symlink(self): raise OSError(errno.ESTALE, "Stale file handle")
    def is_dir(self, follow_symlinks=True): raise OSError(errno.ESTALE, "Stale file handle")
class Ctx:
    def __init__(self, es): self.es = es
    def __enter__(self): return iter(self.es)
    def __exit__(self, *a): return False
class Listing:   # an object, not a function (AGENTS.md's os stand-in trap)
    def __init__(self, real): self.real = real
    def __call__(self, d):
        with self.real(d) as it:
            es = list(it)
        return Ctx(([Stale()] if os.path.realpath(d) == top else []) + es)
os.scandir = Listing(os.scandir)
print(m.disk_taken(types.SimpleNamespace(PROJECTS=m.Path(top), entry_takes=common.entry_takes), ["secret*"]))
PY
check "$(python3 "$T/stale.py" "$B/drive-limits" "$T/stale" 2>&1)" "['secretproj']" "an entry that does not read is skipped alone, never the walk"
check "$(ls "$B/__pycache__" 2>/dev/null | grep -c '^drive-limits')" "0" "…and the probe left no cache of drive-limits beside it"
mkdir -p "$P/archive/sec-l"; ln -s "$P/archive/sec-l" "$P/sec-l"; echo l > "$P/sec-l/f.md"
python3 - "$R" <<'PY2'
import json, sys
p = sys.argv[1]; d = json.load(open(p)); d["repos"]["sec-l"] = {}; d["repos"]["sec-c"] = {}
d["scopes"]["secret"]["repos"] += ["sec-l", "sec-c"]
json.dump(d, open(p, "w"))
PY2
n=$(files)
check "$(pub --data "$P/sec-l/f.md")" "1" "a confidential checkout linked into the projects folder"
has "$T/err" "reached through a link or a worktree outside the repo's own worktrees folder" "…is refused, saying why"
check "$(files)" "$n" "…neither the NAS nor Drive takes anything"
mkdir -p "$P/sec-c"
( cd "$P/sec-c" && git init -q && GIT_AUTHOR_NAME=a GIT_AUTHOR_EMAIL=a GIT_COMMITTER_NAME=a GIT_COMMITTER_EMAIL=a \
    git -c commit.gpgsign=false commit -q --allow-empty -m s && git worktree add -q "$P/sec-c-wt" 2>/dev/null )
echo z > "$P/sec-c-wt/z.md"
check "$(pub --data --dry-run "$P/sec-c-wt/z.md")" "0" "a confidential repo's worktree outside the repo's own worktrees folder, a dry run"
has "$T/out" "reached through a link or a worktree outside the repo's own worktrees folder" "…is refused"
( cd "$P/client-new" && git init -q && GIT_AUTHOR_NAME=a GIT_AUTHOR_EMAIL=a GIT_COMMITTER_NAME=a GIT_COMMITTER_EMAIL=a \
    git -c commit.gpgsign=false commit -q --allow-empty -m s && git worktree add -q "$P/cn-wt" 2>/dev/null )
mkdir -p "$P/cn-wt/d"; echo h > "$P/cn-wt/d/h.md"
check "$(pub --data --dry-run "$P/cn-wt/d/h.md")" "0" "an outside worktree of a repo only a glob takes, a dry run"
has "$T/out" "reached through a link or a worktree outside the repo's own worktrees folder" "…is refused"
mkdir -p "$P/vault-new"; echo v > "$P/vault-new/f.md"
check "$(pub --data "$P/vault-new/f.md")" "1" "a repo a capitalised glob takes, typed in another case"
has "$T/err" "takes the folder vault-new only with case ignored: fix the entry's case in the registry" "…is refused"
check "$(yes_if -e "$T/nas/share_d/vault-new")" "no" "…the NAS takes nothing"
mkdir -p "$P/VAULT-new"; echo w > "$P/VAULT-new/f.md"
check "$(pub --data "$P/VAULT-new/f.md")" "1" "…typed with capitals the glob does not have"
has "$T/err" "takes the folder VAULT-new only with case ignored: fix the entry's case in the registry" "…is refused as well"
check "$(yes_if -e "$T/nas/share_d/VAULT-new")" "no" "…the NAS takes nothing"
mkdir -p "$P/ABS-x"; echo a > "$P/ABS-x/f.md"
python3 - "$R" "$P" <<'PY'
import json, sys
p, proj = sys.argv[1], sys.argv[2]; d = json.load(open(p))
d["scopes"]["secret"]["repos"].append(proj + "/Abs-*")   # an entry by path and glob, the projects path as is
json.dump(d, open(p, "w"))
PY
check "$(pub --data "$P/ABS-x/f.md")" "1" "an entry by path and glob, the repo typed in another case"
has "$T/err" "takes the folder ABS-x only with case ignored: fix the entry's case in the registry" "…is refused"
check "$(yes_if -e "$T/nas/share_d/ABS-x")" "no" "…the NAS takes nothing"
n=$(files)
check "$(pub --data "$P/Sec-A/f.md")" "1" "a confidential repo named in another case"
has "$T/err" "Sec-A/f.md names the confidential repo sec-a in another case" "…is refused, saying why"
check "$(files)" "$n" "…neither the NAS nor Drive takes anything"
check "$(pub --data --delete "$P/sec-a/docs/x.md")" "0" "a move of a confidential repo's file"
has "$T/err" "a confidential repo's file never goes to every destination, and a move needs them all" "…keeps the source, saying why for good"
check "$(yes_if -f "$P/sec-a/docs/x.md")" "yes" "…the source kept"
cp "$T/repos.good" "$R"

echo
if [ "$fails" -eq 0 ]; then echo "drive_limits: all passed"; else echo "drive_limits: $fails failed"; fi
[ "$fails" -eq 0 ]
