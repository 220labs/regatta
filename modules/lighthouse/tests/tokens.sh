#!/usr/bin/env bash
# Tests for the named token store: lib/tokenstore.py and `account tokens` / `account run-with`, against a scratch
# registry and a scratch _secrets folder (SECRETS_DIR). Every value is made up and short; each case also proves the
# value never reaches stdout, stderr or a child's argument list.
#   bash modules/lighthouse/tests/tokens.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
for v in $(env | sed -n 's/^\(CLAUDE[A-Za-z0-9_]*\)=.*/\1/p; s/^\(DISPATCH[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
unset REGATTA_UNATTENDED GH_TOKEN AT_TOKEN
# PATH $1 without wharf's gh gate, wherever it stands: a gated session starts this file with the gate first, and only
# the cases that put a stand-in there want one. The mark is the one tokenstore.gated_gh reads; an empty field is `.`
ungated() { local d l out= rest="$1:"
  while [ -n "$rest" ]; do
    d="${rest%%:*}"; rest="${rest#*:}"; d="${d:-.}"; l=
    if [ -f "$d/gh" ] && [ -r "$d/gh" ]; then { IFS= read -r l; l=; IFS= read -r l; } < "$d/gh"; fi
    case "$l" in "# The gh gate "*) ;; *) out="$out:$d" ;; esac
  done
  printf '%s\n' "${out#:}"; }
PATH="$(ungated "$PATH")"
B="$(cd "$(dirname "$0")/../bin" && pwd)"
L="$(cd "$(dirname "$0")/../lib" && pwd)"
T=$(mktemp -d); trap 'chmod -R u+rwx "$T" 2>/dev/null; rm -rf "$T"' EXIT   # the cases' 000 folders too
fails=0
hasnt() { broke hasnt "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  FAIL $3: found [$2]"; sed 's/^/         | /' "$1" | head -20; fails=$((fails+1)); else echo "  ok   $3"; fi; }
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
export HOME="$T/h" REGATTA_CONFIG="$T/config" SECRETS_DIR="$T/sec" ACCOUNTS_FILE="$T/accounts.json"
mkdir -p "$HOME" "$SECRETS_DIR" "$(cfg_own)"
# the suite's clock: 2026-12-20 (ACCOUNT_NOW, as `account` reads it)
export ACCOUNT_NOW="$(python3 -c 'import datetime as d; print(int(d.datetime(2026, 12, 20, 12, tzinfo=d.timezone.utc).timestamp()))')"
V=vZq7w
# short file and key names throughout: a quoted token_secret of 8 characters or more trips the publish gate
printf '# a shared file of several keys\nRO=%s\nOT=x1\n' "$V" > "$SECRETS_DIR/g"
printf 'BK=ab cd\n' > "$SECRETS_DIR/b"
cat > "$ACCOUNTS_FILE" <<'EOF'
{"accounts": [{"label": "acct-a", "provider": "claude", "token_secret": "g:OT"}],
 "tokens": [
  {"name": "gh-read", "provider": "github", "token_secret": "g:RO", "env": "GH_TOKEN", "scope": "read-only, one org", "expires": "2027-06-01"},
  {"name": "gh-soon", "provider": "github", "token_secret": "g:RO", "expires": "2026-12-28"},
  {"name": "gh-old", "provider": "github", "token_secret": "g:RO", "expires": "2026-12-19"},
  {"name": "gh-off", "provider": "github", "token_secret": "g:RO", "enabled": false},
  {"name": "at-none", "provider": "atlassian", "token_secret": "a:AK"},
  {"name": "gh-nokey", "provider": "github", "token_secret": "g:NO"},
  {"name": "bad-val", "provider": "github", "token_secret": "b:BK"},
  {"name": "bare", "provider": "github", "token_secret": "g"},
  {"name": "off-str", "provider": "github", "token_secret": "g:RO", "enabled": "false"},
  {"name": "off-zero", "provider": "github", "token_secret": "g:RO", "enabled": 0}
 ]}
EOF
A() { python3 "$B/account" "$@" > "$T/out" 2> "$T/err"; echo $?; }
both() { cat "$T/out" "$T/err" > "$T/all"; }

echo "account tokens: the list, never a value"
check "$(A tokens)" 1 "a listing with a malformed entry exits 1"
both
has "$T/out" "ok gh-read: github · ends 2027-06-01 (163 d) · env GH_TOKEN · read-only, one org" "a token's provider, expiry, env and scope"
has "$T/out" "!! gh-old: github · ends 2026-12-19 (-1 d) · expired on 2026-12-19" "an expired token is marked"
has "$T/out" "-- gh-off: github · expiry unknown · disabled" "a disabled token is marked, not failed"
has "$T/out" "ok at-none: atlassian · expiry unknown" "the plain list reads no secret: a missing one still lists ok"
has "$T/out" "!! bare: github · expiry unknown · token_secret is not \`<file>:<KEY>\`" "a token_secret without its key is refused"
hasnt "$T/all" "$V" "no value in the listing"
hasnt "$T/out" "acct-a" "the login rows are not listed"
check "$(A tokens gh-read)" 0 "one named token: exit 0"
check "$(wc -l < "$T/out" | tr -d ' ')" 1 "one named token: one line"
check "$(A tokens nobody)" 1 "an unknown name: exit 1"
has "$T/err" "no token 'nobody' in $ACCOUNTS_FILE" "an unknown name is named with the registry"
check "$(A tokens --json)" 1 "--json: exit 1 with a malformed entry"
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); r={t["name"]: t for t in d["tokens"]}; print(r["gh-read"]["source"], r["gh-read"]["days_left"], r["gh-read"]["ok"], r["gh-read"]["enabled"], r["off-str"]["enabled"], r["off-zero"]["enabled"], "value" in r["gh-read"])' "$T/out")" \
  "g:RO 163 True True False False False" "--json: source, days left, non-boolean enabled is False, no value field"
printf '%s\n' '{"tokens": ["bad-row", {"name": "enull", "provider": "github", "token_secret": "g:RO", "enabled": null}]}' > "$T/en.json"
check "$(ACCOUNTS_FILE="$T/en.json" A tokens --json)" 1 "non-object row and null enabled: exit 1"
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print([(t["enabled"], t["ok"]) for t in d["tokens"]])' "$T/out")" \
  "[(False, False), (False, False)]" "non-object row and null enabled stay enabled=False, ok=False"

echo "account tokens --check: each secret read and dropped"
check "$(A tokens --check)" 1 "--check: exit 1"
both
has "$T/out" "ok gh-read: github · ends 2027-06-01 (163 d) · env GH_TOKEN · read-only, one org · RO in $SECRETS_DIR/g reads" "a readable token says where it reads from"
has "$T/out" "!! at-none: atlassian" "a missing file fails"
has "$T/out" "the owner adds AK=… to $SECRETS_DIR/a by hand" "a missing file names the key and the file for the owner"
has "$T/out" "!! gh-nokey: github" "a missing key fails"
has "$T/out" "NO is missing or empty" "a missing key is named"
has "$T/out" "the owner adds NO=… to $SECRETS_DIR/g by hand" "a missing key names the owner step"
has "$T/out" "!! bad-val: github" "a value with whitespace fails"
hasnt "$T/out" "the owner adds BK=…" "a malformed value does not ask the owner to add it"
hasnt "$T/all" "$V" "no value under --check"
hasnt "$T/all" "ab cd" "no value of a bad entry either"

echo "account run-with: the named tokens in the command's environment"
check "$(A run-with gh-read:X -- sh -c 'test "$X" = "$1" && echo same' sh "$V")" 0 "name:ENV puts the value in ENV"
check "$(cat "$T/out")" same "the child read the value"
check "$(A run-with gh-read -- sh -c 'test "$GH_TOKEN" = "$1" && echo same' sh "$V")" 0 "a bare name fills the entry's env"
check "$(A run-with gh-read:X gh-read:Y -- python3 -c 'import os, sys; print(os.environ["X"] == os.environ["Y"], any(os.environ["X"] in a for a in sys.argv))')" 0 "two tokens at once"
check "$(cat "$T/out")" "True False" "the value is in the environment, never in the child's arguments"
check "$(A run-with gh-soon:X -- true)" 0 "a token ending within 14 days still runs"
has "$T/err" "token 'gh-soon' ends on 2026-12-28 (8 d left)" "and says so on stderr"
check "$(A run-with gh-old:X -- true)" 2 "an expired token is refused (exit 2)"
has "$T/err" "expired on 2026-12-19" "the refusal names the date"
has "$T/err" "RO in $SECRETS_DIR/g" "and the key and file the owner replaces"
check "$(A run-with gh-off:X -- true)" 2 "a disabled token is refused"
check "$(A run-with off-str:X -- true)" 2 "an enabled of \"false\" is refused, never read as on"
has "$T/err" "enabled is not true or false" "and named"
check "$(A run-with off-zero:X -- true)" 2 "an enabled of 0 is refused too"
check "$(A run-with at-none:X -- true)" 2 "a missing secret is refused"
has "$T/err" "the owner adds AK=… to $SECRETS_DIR/a by hand" "naming the key and the file"
check "$(A run-with gh-nokey:X -- true)" 2 "a missing key is refused"
check "$(A run-with nobody:X -- true)" 2 "an unknown token is refused"
check "$(A run-with gh-soon -- true)" 2 "a bare name with no env in its entry is refused"
has "$T/err" "ask for it as \`gh-soon:<ENV>\`" "and says how to ask"
check "$(A run-with gh-read:X gh-soon:X -- true)" 2 "one variable asked twice is refused"
check "$(A run-with gh-read:1X -- true)" 2 "a variable name that is none is refused"
check "$(A run-with gh-read:X -- printenv X)" 2 "a command that only prints its environment is refused"
check "$(A run-with gh-read:X -- /usr/bin/env)" 2 "env by its path too"
check "$(A run-with gh-read:X true)" 2 "no -- is refused"
check "$(A run-with gh-read:X --)" 2 "no command is refused"
check "$(A run-with gh-read:X -- "$T/no-such-tool")" 127 "a command that does not start: exit 127"
check "$(A run-with gh-read:X -- sh -c 'exit 7')" 7 "the command's own exit is the exit"
mkdir -p "$T/gate"; printf '#!/bin/sh\n# The gh gate (a stand-in)\necho ran\n' > "$T/gate/gh"; chmod +x "$T/gate/gh"
check "$(PATH="$T/gate:$PATH" A run-with gh-read -- gh pr list)" 2 "gh behind the gh gate, which would drop the token: refused"
has "$T/err" "the gh gate on this session's PATH drops GH_TOKEN" "and it says why"
check "$(PATH="$T/gate:$PATH" A run-with gh-read:X -- gh pr list)" 0 "a variable the gate leaves alone still runs gh"
check "$(PATH="$T/gate:$PATH" A run-with gh-read -- true)" 0 "another command runs with the token"
has "$T/err" "reaches no gh started by name here" "and is told a gh it starts would not get it"
check "$(A run-with gh-read -- true)$(cat "$T/err")" 0 "no gate on PATH: nothing said"
mkdir -p "$T/plain"; printf '#!/bin/sh\necho gh\n' > "$T/plain/gh"
check "$(cd "$T/plain" && ungated "$T/gate:/a b:$T/plain:$T/gate::/c:")" "/a b:$T/plain:.:/c:." "ungated: the gate goes from every place, any other gh and an empty field stay"
check "$(cd "$T/gate" && ungated ":/a")" "/a" "ungated: an empty field that is the gate's own folder goes too"
cat "$T/out" "$T/err" > "$T/all"; hasnt "$T/all" "$V" "no value in run-with's output"

echo "a torn registry"
cp "$ACCOUNTS_FILE" "$T/good.json"
printf '{"tokens": ' > "$ACCOUNTS_FILE"
check "$(A tokens)" 1 "a registry that does not read: exit 1"
has "$T/err" "does not read" "named"
check "$(A run-with gh-read:X -- true)" 2 "run-with refuses on a torn registry"
printf '{"accounts": []}' > "$ACCOUNTS_FILE"
check "$(A tokens)" 0 "no tokens list: exit 0"
has "$T/out" "no named tokens" "and says so"
printf '{"tokens": [{"name": "a", "provider": "github", "token_secret": "g:RO"}, {"name": "a", "provider": "github", "token_secret": "g:OT"}]}' > "$ACCOUNTS_FILE"
check "$(A run-with a:X -- true)" 2 "two entries of one name: refused"
has "$T/err" "2 entries are named 'a'" "named"
check "$(A tokens; grep -c '^!! a:' "$T/out")" "1
2" "both entries of the name are marked in the listing, the first too"
printf '{"tokens": [{"name": "n1", "provider": "github", "token_secret": "g:RO", "expires": 20270601}, {"name": "n2", "provider": "github", "token_secret": "g:RO", "expires": "20270601"}, {"name": "n3", "provider": "github", "token_secret": "g:RO", "expires": "2027-06-01x"}]}' > "$ACCOUNTS_FILE"
check "$(A tokens)" 1 "an expires that is no YYYY-MM-DD string is refused, on every Python"
check "$(grep -c 'is no ISO date' "$T/out")" 3 "a number, a compact date and a trailing word alike"
cp "$T/good.json" "$ACCOUNTS_FILE"

echo "review fixes: a named --json, reserved variables, a fixture on the live vault, SIGPIPE"
check "$(A tokens gh-off --json)" 0 "one disabled token by name, --json: a document, exit 0"
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print([(t["name"], t["why"]) for t in d["tokens"]])' "$T/out")" "[('gh-off', 'disabled')]" "listing that one entry"
check "$(A tokens bare --json)" 1 "a malformed token by name, --json: exit 1"
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["ok"], d["tokens"][0]["ok"])' "$T/out")" "False False" "with its document"
check "$(A run-with gh-read:HOME -- true)" 2 "HOME is refused as a token's variable"
check "$(A run-with gh-read:GIT_DIR -- true)" 2 "a GIT_ variable too"
check "$(A run-with gh-read:https_proxy -- true)$(A run-with gh-read:HTTPS_PROXY -- true)$(A run-with gh-read:JAVA_TOOL_OPTIONS -- true)" 222 "a proxy or a JVM option variable too: their tools print the value back"
check "$(A run-with gh-read:Https_Proxy -- true)$(A run-with gh-read:ftp_proxy -- true)$(A run-with gh-read:no_proxy -- true)" 222 "every <scheme>_proxy, in any case"
hasnt "$T/err" "$V" "the refusal holds no value"
check "$(env -u SECRETS_DIR python3 "$B/account" run-with gh-read:X -- true > "$T/out" 2> "$T/err"; echo $?)" 2 "a registry of its own with no SECRETS_DIR is refused"
has "$T/err" "SECRETS_DIR is unset" "and says why"
python3 "$B/account" run-with gh-read:X -- yes 2> "$T/err" | head -1 > /dev/null
hasnt "$T/err" "Broken pipe" "a command run-with starts dies quietly of SIGPIPE when its reader goes"
check "$(python3 -c 'import signal, sys; sys.path.insert(0, sys.argv[1]); import tokenstore as t
try:
    t.run_with(["gh-read:X"], [sys.argv[2]])
except OSError:
    print(signal.getsignal(signal.SIGPIPE) == signal.SIG_IGN)' "$B/../lib" "$T/no-such-tool")" True "an exec that fails gives the caller its own SIGPIPE handler back"
printf '{"tokens": [{"name": "h", "provider": "github", "token_secret": "g:RO", "env": "HOME"}]}' > "$ACCOUNTS_FILE"
check "$(A tokens)" 1 "an entry whose env is reserved is marked in the listing, as run-with refuses it"
has "$T/out" "env HOME is a variable a command reads" "named"
cp "$T/good.json" "$ACCOUNTS_FILE"

echo "a token's own variable under a reserved prefix, a pasted value, a trailing newline"
check "$(A run-with gh-read:NODE_AUTH_TOKEN -- sh -c 'test "$NODE_AUTH_TOKEN" = "$1"' sh "$V")" 0 "NODE_AUTH_TOKEN is a token's variable, not a setting"
check "$(A run-with gh-read:NODE_OPTIONS -- true)" 2 "NODE_OPTIONS stays refused"
check "$(A run-with gh-read:GIT_SSL_KEY -- true)$(A run-with gh-read:GIT_PROXY_SSL_KEY -- true)" 22 "git's two key paths are refused, whatever their ending"
check "$(A run-with gh-read:X -- "")" 2 "an empty command name is refused"
hasnt "$T/err" "Traceback" "with no traceback"
check "$(python3 -c 'import signal, sys; sys.path.insert(0, sys.argv[1]); import tokenstore as t
try:
    t.run_with(["gh-read:X"], ["true", "a\0b"])
except ValueError:
    print(signal.getsignal(signal.SIGPIPE) == signal.SIG_IGN)' "$L")" True "an argument no exec takes gives SIGPIPE's handler back too"
printf '{"tokens": [{"name": "p", "provider": "github", "token_secret": "pasted"}, {"name": "q", "provider": "github", "token_secret": "qz:x-y"}]}' > "$ACCOUNTS_FILE"
check "$(A tokens --json)" 1 "a value pasted as token_secret: exit 1"
hasnt "$T/out" "pasted" "and --json never echoes it"
hasnt "$T/out" "qz:x-y" "nor a pair whose key is no variable name"
printf '%s\n' '{"tokens": [{"name": "ghp_n1", "provider": "github", "token_secret": "g:RO"}, {"name": "s1", "provider": "github", "token_secret": "g:RO", "scope": "read (ghp_s2)"}, {"name": "x1", "provider": "github", "token_secret": "g:RO", "expires": "ghp_x3"}, {"name": "p1", "provider": "ghp_p4", "token_secret": "g:RO"}, {"name": "b1", "provider": "github", "token_secret": "g:RO", "enabled": "ghp_b5"}]}' > "$ACCOUNTS_FILE"
check "$(A tokens)" 1 "a token pasted into name, scope, expires, provider or enabled: the listing marks it"
cat "$T/out" "$T/err" > "$T/all"
check "$(A tokens --json)" 1 "and --json"
cat "$T/out" "$T/err" >> "$T/all"
check "$(A run-with x1:X -- true)$(A run-with b1:X -- true)" 22 "run-with refuses them"
cat "$T/out" "$T/err" >> "$T/all"
for p in ghp_n1 ghp_s2 ghp_x3 ghp_p4 ghp_b5; do hasnt "$T/all" "$p" "never echoing $p"; done
printf '%s\n' '{"tokens": [{"name": "GH_TOKEN=ghp_n6", "provider": "github", "token_secret": "g:RO"}, {"name": " ghp_n7", "provider": "github", "token_secret": "g:RO"}, {"name": "p8", "provider": ["ghp_p8"], "token_secret": "g:RO"}, {"name": "p9", "provider": " ghp_p9", "token_secret": "g:RO"}, {"name": "s10", "provider": "github", "token_secret": "g:RO", "scope": "key=ghp_s10"}, {"name": "s11", "provider": "github", "token_secret": "g:RO", "scope": "read token:ghp_s11"}, {"name": "q1", "provider": "github", "token_secret": "pasted", "expires": "2027-06-01 ghp_q1"}, {"name": "q2", "provider": "github", "token_secret": "g", "expires": ["ghp_q2"]}, {"name": "p12", "provider": ["\nghp_p12"], "token_secret": "g:RO"}, {"name": "s13", "provider": "github", "token_secret": "g:RO", "scope": {"k": "\tghp_s13"}}, {"name": "q3", "provider": "github", "token_secret": "g:RO", "env": "HOME", "expires": " ghp_q3"}]}' > "$ACCOUNTS_FILE"
check "$(A tokens)" 1 "a token inside a field, after =, a space, a colon or in a list: the listing marks it"
cat "$T/out" "$T/err" > "$T/all"
check "$(A tokens --json)" 1 "and --json"
cat "$T/out" "$T/err" >> "$T/all"
check "$(A run-with q1:X -- true)$(A run-with s11:X -- true)" 22 "run-with refuses them"
cat "$T/out" "$T/err" >> "$T/all"
for p in ghp_n6 ghp_n7 ghp_p8 ghp_p9 ghp_s10 ghp_s11 ghp_q1 ghp_q2 ghp_q3 ghp_p12 ghp_s13; do hasnt "$T/all" "$p" "never echoing $p, whatever problem is named first"; done
check "$(A run-with p12:X -- true)$(A run-with s13:X -- true)" 22 "a prefix after a newline or a tab inside a list or an object: refused too"
printf '%s\n' '{"tokens": [{"name": "r1", "provider": "github", "token_secret": "g:RO", "scope": "read, risk-free, disk-only, Gdańsk-office"}]}' > "$ACCOUNTS_FILE"
check "$(A tokens)" 0 "a word merely ending in sk- is no token (a letter of any script before it too)"
printf '%s\n' '{"tokens": [{"name": "openai-sk-admin", "provider": "openai", "token_secret": "g:RO", "env": "OA_KEY"}, {"name": "team_ghs_bot", "provider": "github", "token_secret": "g:RO"}, {"name": "pe1", "provider": "GitHub Enterprise", "token_secret": "g:RO"}, {"name": "bad name", "provider": "github", "token_secret": "g:RO"}]}' > "$ACCOUNTS_FILE"
check "$(A run-with openai-sk-admin -- true)$(A run-with team_ghs_bot:X -- true)" 00 "a valid name holding a prefix after - or _ runs: a name is judged by its start"
check "$(A tokens pe1 --json; python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["tokens"][0]["provider"])' "$T/out")" "0
?" "a provider of more than one word is listed as ?, the entry still ok"
check "$(A run-with 'bad name' -- true)" 2 "a name that does not validate is refused"
check "$(grep -c 'its name is missing' "$T/err")$(grep -c 'the owner adds its entry' "$T/err")" 10 "naming its problem, found by the text asked for, not as missing"
check "$(A tokens 'bad name')" 1 "and account tokens NAME alike"
check "$(grep -c 'its name is missing' "$T/err")" 1 "the listing of one names the problem too"
cp "$T/good.json" "$ACCOUNTS_FILE"
check "$(python3 -c 'import sys, traceback; sys.path.insert(0, sys.argv[1]); import tokenstore as t
try:
    t.token_env(["gh-read:X", "nobody:Y"])
except t.Refused as e:
    print(sys.argv[2] in "".join(traceback.TracebackException.from_exception(e, capture_locals=True).format()))' "$L" "$V")" False "a later refusal leaves no earlier value in token_env's frame"
check "$(python3 -c 'import sys, traceback; sys.path.insert(0, sys.argv[1]); import tokenstore as t
try:
    t.run_with(["gh-read:X"], [sys.argv[3]])
except OSError as e:
    print(sys.argv[2] in "".join(traceback.TracebackException.from_exception(e, capture_locals=True).format()))' "$L" "$V" "$T/no-such-tool")" False "a failed exec leaves no value in its frames"
check "$(python3 -c 'import sys, threading; sys.path.insert(0, sys.argv[1]); import tokenstore as t
out = []
def go():
    try:
        t.run_with(["gh-read:X"], [sys.argv[2]])
    except Exception as e:
        out.append(type(e).__name__)
th = threading.Thread(target=go); th.start(); th.join(); print(out)' "$L" "$T/no-such-tool")" "['FileNotFoundError']" "run_with from a worker thread: the exec's own error, never the signal module's"
printf '%s\n' '{"tokens": [{"name": "e1", "provider": "github", "token_secret": "g:RO", "expires": ""}, {"name": "e2", "provider": "github", "token_secret": "g:RO", "expires": null}, {"name": "e3", "provider": "github", "token_secret": "g:RO", "expires": "2027-06-01\n"}, {"name": "e4", "provider": "github", "token_secret": "g:RO", "expires": " 2027-06-01 "}]}' > "$ACCOUNTS_FILE"
check "$(A run-with e1:X -- true)$(A run-with e2:X -- true)$(A run-with e3:X -- true)$(A run-with e4:X -- true)" 2222 "an empty, null or whitespace-padded expires is refused: only an absent key is unknown"
has "$T/err" "is no ISO date" "and named"
cp "$T/good.json" "$ACCOUNTS_FILE"
check "$(A run-with gh-soon:X -- printenv X)" 2 "a refused command on a soon-expiring token exits 2"
hasnt "$T/err" "ends on 2026-12-28" "and emits no expiry warning before refusing"
check "$(python3 -c 'import signal, sys; sys.path.insert(0, sys.argv[1]); import tokenstore as t
rc = t.cli_run_with(["gh-read:X", "--", "true", "a\0b"])
print(rc, signal.getsignal(signal.SIGPIPE) == signal.SIG_IGN)' "$L" 2>/dev/null)" "127 True" "cli_run_with on an unexecable arg exits 127 and restores SIGPIPE"
python3 - "$ACCOUNTS_FILE" <<'PY'
import json, sys
pfxs = ["ghp_", "gho_", "ghu_", "ghs_", "ghr_", "github_pat_", "ATATT", "sk-"]
rows = []
for i, p in enumerate(pfxs):
    rows.append({"name": f"pf{i}", "provider": "github", "token_secret": f"{p}f{i}z:RO"})
    rows.append({"name": f"pk{i}", "provider": "github", "token_secret": f"g:{p}k{i}z"})
rows.append({"name": "pns", "provider": "github", "token_secret": f"sub/{pfxs[0]}n0:RO"})
rows.append({"name": "trv", "provider": "github", "token_secret": "../e:RO"})
rows.append({"name": "dot", "provider": "github", "token_secret": "s/.:RO"})
rows.append({"name": "dbl", "provider": "github", "token_secret": "a//b:RO"})
rows.append({"name": "ebad", "provider": "github", "token_secret": "g:RO", "env": "bad val"})
rows.append({"name": "esk", "provider": "github", "token_secret": "g:RO", "env": "sk-e1z"})
rows.append({"name": "egh", "provider": "github", "token_secret": "g:RO", "env": "ghp_e2z"})
rows.append({"name": "epat", "provider": "github", "token_secret": "g:RO", "env": "github_pat_e3z"})
rows.append({"name": "eat", "provider": "github", "token_secret": "g:RO", "env": "ATATTe4z"})
rows.append({"name": "both", "provider": "github", "token_secret": "g", "env": "not-a-var"})
open(sys.argv[1], "w").write(json.dumps({"tokens": rows}))
PY
check "$(A tokens)" 1 "pasted prefixes and malformed env: plain listing exits 1"
both
check "$(A tokens --json)" 1 "pasted prefixes and malformed env: --json exits 1"
cat "$T/out" "$T/err" >> "$T/all"
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["ok"], all((not t["ok"]) and t["env"] is None and (t["name"].startswith("e") or t["source"] is None) for t in d["tokens"]))' "$T/out")" \
  "False True" "every pasted or malformed entry has ok=False, bad source/env omitted"
check "$(A tokens --check)" 1 "pasted prefixes and malformed env: --check exits 1"
cat "$T/out" "$T/err" >> "$T/all"
for k in pf0 pk0 egh ebad; do
  check "$(A run-with "$k:X" -- true)" 2 "run-with refuses $k"
  cat "$T/out" "$T/err" >> "$T/all"
done
for k in egh ebad; do
  check "$(A run-with "$k" -- true)" 2 "run-with refuses bare $k"
  cat "$T/out" "$T/err" >> "$T/all"
done
hasnt "$T/all" "the owner adds" "a malformed or pasted entry never prints an owner-add line"
for needle in ghp_ gho_ ghu_ ghs_ ghr_ github_pat_ ATATT sk- "../e" "bad val" "not-a-var"; do
  hasnt "$T/all" "$needle" "never echoed anywhere: $needle"
done
cp "$T/good.json" "$ACCOUNTS_FILE"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import tokenstore as t
try:
    t.token_env(["gh-read:X\n"])
except t.Refused:
    print("refused")' "$L")" refused "a variable name ending in a newline is refused, never set"

echo "the environment as it is now, and a vault that does not answer"
mkdir -p "$T/sec2"; printf 'RO=two2\n' > "$T/sec2/g"
check "$(python3 -c 'import os, sys; sys.path.insert(0, sys.argv[1]); import tokenstore as t
one = t.token_env(["gh-read:X"])["X"]
os.environ["SECRETS_DIR"] = sys.argv[2]
print(one == sys.argv[3], t.token_env(["gh-read:X"])["X"])' "$L" "$T/sec2" "$V")" "True two2" "a vault moved after the first call is the one read"
cat > "$T/stall.py" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import tokenstore as t
real, t.READ_SECONDS, t._READER = (t._READER, t.READ_SECONDS), 1, "import time; time.sleep(60)"   # never answers
def ask():
    try:
        return "value" if t.token_env(["gh-read:X"])["X"] == sys.argv[2] else "other"
    except t.Refused as e:
        assert "RO in" in str(e) and "the owner adds" not in str(e), e
        return "waited" if "did not answer in 1 s" in str(e) else "skipped" if "not tried again yet" in str(e) else str(e)
got = [ask()]
t._READER, t.READ_SECONDS = real
got.append(ask())
t.STALL_SECONDS = 0   # the window has passed
print(got + [ask()], t._stalled)
PY
check "$(python3 "$T/stall.py" "$L" "$V" 2>&1)" "['waited', 'skipped', 'value'] {}" "a stalled vault: refused, not tried again for a while, then read"
printf 'RO=\377\n' > "$T/sec2/g"
check "$(SECRETS_DIR="$T/sec2" A run-with gh-read:X -- true)" 2 "a secrets file that is no text is refused"
has "$T/err" "RO in $T/sec2/g could not be read" "as unread, not as a key to add"
has "$T/err" "g is not UTF-8 text" "named as no text"
hasnt "$T/err" "0xff" "never with the decoder's byte of the file"
cat > "$T/threads.py" <<'PY'
import sys, threading, types
sys.path.insert(0, sys.argv[1])
mine = sys.modules["find_core"] = types.ModuleType("find_core")
import tokenstore as t
sys.setswitchinterval(1e-5)
bad = []
for _ in range(5):
    t._load_tokens_tool.cache_clear()
    path, gate = sys.path[:], threading.Barrier(4)
    def one():
        gate.wait()
        try:
            t._tokens_tool()
        except BaseException as e:
            bad.append(repr(e))
    ts = [threading.Thread(target=one) for _ in range(4)]
    [x.start() for x in ts]; [x.join() for x in ts]
    if sys.modules.get("find_core") is not mine or sys.path != path:
        bad.append("the caller's modules or path moved")
print(bad)
PY
check "$(python3 "$T/threads.py" "$L" 2>&1)" "[]" "four threads loading at once: none fails, the caller's find_core and path stay"

echo "lib/tokenstore.py imported by path, as a tool in another repo does"
cat > "$T/tool.py" <<'PY'
import os, subprocess, sys
before = sys.path[:]
sys.path.insert(0, sys.argv[1])
import tokenstore
env = tokenstore.token_env(["gh-read:GH_TOKEN", "gh-read:SECOND"], base={"PATH": "/usr/bin:/bin"})
print(sorted(env), env["GH_TOKEN"] == sys.argv[2])
import common   # the tool's own, beside it: the core's hooks never go ahead of it
print(sys.path == [sys.argv[1]] + before, "login_road" in sys.modules, common.WHO)
print(sorted(tokenstore.token_env("gh-read:ONE", base={})))
r = subprocess.run([sys.executable, "-c", "import os; print(os.environ['GH_TOKEN'] == os.environ['SECOND'])"], env=env,
                   capture_output=True, text=True)
print(r.stdout.strip())
try:
    tokenstore.token_env(["gh-read:GH_TOKEN", "at-none:AT_TOKEN"])
except tokenstore.Refused as e:
    print("refused", "adds AK=… to " + os.environ["SECRETS_DIR"] + "/a by hand" in str(e))
print([t["name"] for t in tokenstore.tokens()][:2], tokenstore.days_left(tokenstore.entry("gh-read")))
PY
echo 'WHO = "tool"' > "$T/common.py"
python3 "$T/tool.py" "$L" "$V" > "$T/out" 2>&1
check "$(sed -n 1p "$T/out")" "['GH_TOKEN', 'PATH', 'SECOND'] True" "token_env: the base plus the tokens"
check "$(sed -n 2p "$T/out")" "True False tool" "the caller's import path and module names are as they were: its own common is its own"
check "$(sed -n 3p "$T/out")" "['ONE']" "one name:ENV handed as a string is one token, not its letters"
check "$(sed -n 4p "$T/out")" True "a child run in that env reads them"
check "$(sed -n 5p "$T/out")" "refused True" "all or nothing: a missing one raises Refused naming its key and file"
check "$(sed -n 6p "$T/out")" "['gh-read', 'gh-soon'] 163" "tokens() and days_left()"

mkdir -p "$T/own"; echo 'WHO = "tool"' > "$T/own/find_core.py"
for first in yes no; do
  cat > "$T/own/t.py" <<'PY'
import sys
sys.path.append(sys.argv[1])
if sys.argv[2] == "yes":
    import find_core
import tokenstore
tokenstore.token_env(["gh-read:X"])
import find_core
print(find_core.WHO)
PY
  check "$(python3 "$T/own/t.py" "$L" "$first" 2>&1)" tool "a tool's own find_core stays its own (imported first: $first)"
done

echo "a registry or vault that cannot be read is a refusal, never a traceback or a command that did not start"
if [ "$(id -u)" = 0 ]; then
  echo "  skip as root: a folder's mode 000 binds no one"
else
  mkdir -p "$T/shut"; cp "$ACCOUNTS_FILE" "$T/shut/accounts.json"; chmod 000 "$T/shut"
  check "$(ACCOUNTS_FILE="$T/shut/accounts.json" A run-with gh-read:X -- true)" 2 "an unreadable registry: run-with exit 2, not 127"
  has "$T/err" "does not read" "named as the registry's"
  check "$(ACCOUNTS_FILE="$T/shut/accounts.json" A tokens)" 1 "an unreadable registry: tokens exit 1"
  hasnt "$T/err" "Traceback" "no traceback"
  mkdir -p "$T/shut-sec"; cp "$SECRETS_DIR/g" "$T/shut-sec/g"; chmod 000 "$T/shut-sec"; SS="$T/shut-sec"; SX="$T/shut-sec/x"
  ln -s "$SS" "$T/shut-ln"; SL="$T/shut-ln"
  check "$(SECRETS_DIR="$SS" A run-with gh-read:X -- true)" 2 "an unsearchable vault directly: run-with exit 2"
  has "$T/err" "RO in $SS/g could not be read" "reported as unread"
  hasnt "$T/err" "the owner adds" "never asks the owner to add on a 000 vault"
  hasnt "$T/err" "is missing" "never says missing on a 000 vault"
  check "$(SECRETS_DIR="$SS" A tokens gh-read --check)" 1 "an unsearchable vault directly: tokens --check exit 1"
  hasnt "$T/out" "the owner adds" "nor in tokens --check"
  hasnt "$T/out" "is missing" "nor missing in tokens --check"
  check "$(SECRETS_DIR="$SL" A run-with gh-read:X -- true)" 2 "a symlinked 000 vault: run-with exit 2"
  hasnt "$T/err" "the owner adds" "never asks the owner to add on a symlinked 000 vault"
  hasnt "$T/err" "is missing" "never says missing on a symlinked 000 vault"
  check "$(SECRETS_DIR="$SX" A run-with gh-read:X -- true)" 2 "an unreadable vault: run-with exit 2, not 127"
  has "$T/err" "RO in $SX/g could not be read" "naming the key and the file"
  hasnt "$T/err" "the owner adds" "never asks the owner to add under a 000 parent"
  check "$(SECRETS_DIR="$SX" A tokens gh-read --check)" 1 "an unreadable vault: tokens --check exit 1"
  hasnt "$T/err" "Traceback" "no traceback"
  chmod 700 "$T/shut" "$T/shut-sec"
  mkdir -p "$T/shut-sub/s"; cp "$SECRETS_DIR/g" "$T/shut-sub/s/g"; chmod 000 "$T/shut-sub/s"; SB="$T/shut-sub"
  printf '%s\n' '{"tokens": [{"name": "sub", "provider": "github", "token_secret": "s/g:RO"}]}' > "$T/sub.json"
  check "$(ACCOUNTS_FILE="$T/sub.json" SECRETS_DIR="$SB" A run-with sub:X -- true)" 2 "an unsearchable subdir: run-with exit 2"
  has "$T/err" "RO in $SB/s/g could not be read" "subdir reported as unread"
  hasnt "$T/err" "the owner adds" "never asks the owner to add on a 000 subdir"
  hasnt "$T/err" "is missing" "never says missing on a 000 subdir"
  chmod 700 "$T/shut-sub/s"
  mkdir -p "$T/shut-file"; cp "$SECRETS_DIR/g" "$T/shut-file/g"; chmod 000 "$T/shut-file/g"; SF="$T/shut-file"
  check "$(SECRETS_DIR="$SF" A run-with gh-read:X -- true)" 2 "an unreadable secret file in a readable vault: run-with exit 2"
  has "$T/err" "RO in $SF/g could not be read" "reported as unread"
  hasnt "$T/err" "the owner adds" "never asks the owner to add an existing unreadable file"
  check "$(SECRETS_DIR="$SF" A tokens gh-read --check)" 1 "an unreadable secret file: tokens --check exit 1"
  hasnt "$T/out" "the owner adds" "nor in tokens --check"
  chmod 600 "$SF/g"
fi
mkdir -p "$T/odd/d"; ln -s lp "$T/odd/lp"; ln -s nope "$T/odd/dn"; printf 'x\n' > "$T/odd/nf"; OD="$T/odd"
printf '%s\n' '{"tokens": [{"name": "dir", "provider": "github", "token_secret": "d:RO"}, {"name": "loop", "provider": "github", "token_secret": "lp:RO"}, {"name": "dang", "provider": "github", "token_secret": "dn:RO"}, {"name": "ndir", "provider": "github", "token_secret": "nf/g:RO"}]}' > "$T/odd.json"
for k in dir loop dang ndir; do
  check "$(ACCOUNTS_FILE="$T/odd.json" SECRETS_DIR="$OD" A run-with "$k:X" -- true)" 2 "odd path $k: run-with exit 2"
  hasnt "$T/err" "the owner adds" "odd path $k never asks the owner to add"
  hasnt "$T/err" "is missing" "odd path $k never says missing"
  check "$(ACCOUNTS_FILE="$T/odd.json" SECRETS_DIR="$OD" A tokens "$k" --check)" 1 "odd path $k: tokens --check exit 1"
  hasnt "$T/out" "the owner adds" "odd path $k --check never asks the owner to add"
  hasnt "$T/out" "is missing" "odd path $k --check never says missing"
done
ACCOUNTS_FILE="$T/odd.json" SECRETS_DIR="$OD" A run-with dir:X -- true >/dev/null
has "$T/err" "not a regular file" "directory reports not a regular file"
ACCOUNTS_FILE="$T/odd.json" SECRETS_DIR="$OD" A run-with dang:X -- true >/dev/null
has "$T/err" "dangling symlink" "dangling symlink reports dangling symlink"

echo "the login readers are untouched by a tokens list"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import tokenstore; print([r["label"] for r in tokenstore._tokens_tool().load_token_rows()])' "$L" 2>/dev/null)" "['acct-a']" \
  "account-tokens' delivery rows are the login rows alone"

echo; [ $fails -eq 0 ] && echo "all passed" || { echo "$fails failed"; exit 1; }
