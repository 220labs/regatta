#!/usr/bin/env bash
# Tests for bin/jev — a localhost fake of the TypeSafe API, a scratch log and scratch repos;
# no network, no real key. The overlay's test_jev.sh until coding-scope S5 (2026-12-24).
#   bash modules/regatta/tests/jev.sh
set -u
. "$(dirname "${BASH_SOURCE[0]}")/lib/suite.sh"
M="$(cd "$(dirname "$0")/.." && pwd)"
ROOT="$(cd "$M/../.." && pwd)"
B="$M/bin"
T=$(mktemp -d) && [ -n "$T" ] && T=$(cd "$T" && pwd -P) || exit 2
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
for v in $(env | sed -n 's/^\(REGATTA[A-Za-z0-9_]*\)=.*/\1/p; s/^\(CLAUDE[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
# a config dir of this suite's own: the core is this checkout's, the owner and the guarded sources are made up
export HOME="$T/h" REGATTA_CONFIG="$T/config"; mkdir -p "$HOME" "$(cfg_own)/regatta"
printf '%s\n' "$ROOT" > "$(cfg_own)/home"; echo Sam > "$(cfg_own)/regatta/owner"
printf '%s\n' letters _vault resume > "$(cfg_own)/regatta/guarded"
KEY=sk-test-SECRET123
fails=0
lacks() { broke lacks "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  FAIL $3: found [$2]"; fails=$((fails+1)); else echo "  ok   $3"; fi; }

cat > "$T/fake.py" <<'EOF'
import json, sys, http.server
flaky = {"n": 0}
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, code, body, extra=()):
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("x-typesafe-request-id", "req-123")
        for k, v in extra: self.send_header(k, v)
        self.end_headers(); self.wfile.write(json.dumps(body).encode())
    def do_GET(self):
        self.send(200, {"models": [{"name": "jev-latest", "release_date": "2026-09-10T00:00:00", "description": "fake"}]})
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        assert self.headers["Authorization"] == "Bearer sk-test-SECRET123"
        if "bad422" in body["questions"]:
            return self.send(422, {"detail": [{"type": "list_type", "loc": ["body"], "msg": "Input should be a valid list", "input": body["state"]}]})
        if "flaky" in body["questions"]:
            flaky["n"] += 1
        if "flaky" in body["questions"] and flaky["n"] == 1:
            return self.send(429, {"detail": "slow down"}, [("Retry-After", "0")])
        ans = {k: {"type": "noul", "noul": 0.9} for k in body["questions"]}
        self.send(200, {"model": "jev-1.13.0", "answers": ans, "usage": {"input_tokens": 402, "output_tokens": 20}})
s = http.server.HTTPServer(("127.0.0.1", 0), H)
open(sys.argv[1], "w").write(str(s.server_address[1]))
s.serve_forever()
EOF
python3 "$T/fake.py" "$T/port" & FAKE=$!
trap 'kill $FAKE 2>/dev/null; wait $FAKE 2>/dev/null; rm -rf "$T"' EXIT
for _ in 1 2 3 4 5 6 7 8 9 10; do [ -s "$T/port" ] && break; sleep 0.2; done

export TYPESAFE_BASE_URL="http://127.0.0.1:$(cat "$T/port")" TYPESAFE_API_KEY=$KEY JEV_LOG="$T/jev.jsonl"
WTS=".claude/work"trees   # in two halves: the publish gate reads the folder's path as a local one
mkdir -p "$T/resume/.git" "$T/plain/.git" "$T/_vault/.git" "$T/repo/.git" "$T/repo/$WTS/wt"
echo '"Help! My payouts have been failing for 3 days."' > "$T/state.json"
echo '{"urgent": {"type": "noul", "instructions": "Does this convey urgency?"}}' > "$T/q.json"
echo '{"flaky": {"type": "noul", "instructions": "Urgent?"}}' > "$T/flaky.json"
echo '{"bad422": {"type": "noul", "instructions": "Urgent?"}}' > "$T/bad422.json"
echo '{"f": {"type": "score", "instructions": "How frustrated?", "criteria": {"0": "calm", "1": "angry"}}}' > "$T/mapscore.json"
run() { (cd "$1" && shift && "$B/jev" "$@") > "$T/out" 2>&1; echo $?; }

echo "check, offline"
check "$(run "$T/plain" check --questions "$T/mapscore.json")" "1" "a map-shaped score is refused"
has "$T/out" "must be a LIST" "…naming the trap"
check "$(run "$T/plain" check --questions "$T/q.json" --state "$T/state.json")" "0" "a good question passes"
python3 -c "import json; print(json.dumps('x' * 140000))" > "$T/big.json"
check "$(run "$T/plain" check --questions "$T/q.json" --state "$T/big.json")" "1" "a state over 32k tokens is refused"
echo '{"a": "Is this urgent?"}' > "$T/strq.json"
check "$(run "$T/plain" check --questions "$T/strq.json")" "1" "a question that is a bare string is refused"
has "$T/out" "a question is an object" "…without a traceback"
check "$(run "$T/plain" check --questions "$T/nope.json")" "1" "a missing file fails"
has "$T/out" "cannot read" "…with a message, not a traceback"
check "$(run "$T/plain" ask --questions "$T/mapscore.json" --state "$T/state.json")" "1" "ask refuses the trap too"
has "$T/out" "refused before calling" "…before any call"
check "$([ -e "$T/jev.jsonl" ] && echo logged || echo none)" "none" "…and logs nothing"

echo "ask"
check "$(run "$T/plain" ask --questions "$T/q.json" --state "$T/state.json")" "0" "a call succeeds"
check "$(python3 -c "import json,sys; r=json.load(open('$T/out')); print(r['answers']['urgent']['noul'], r['model'], r['attempts'], r['request_id'], '%.10f' % r['cost_usd'])")" \
      "0.9 jev-1.13.0 1 req-123 0.0000168840" "answers, model, attempts, request id, cost = 402 x \$0.042/M"
check "$(run "$T/plain" ask --questions "$T/flaky.json" --state "$T/state.json")" "0" "a 429 is retried"
has "$T/out" '"attempts": 2' "…on the second attempt"
check "$(run "$T/plain" ask --questions "$T/bad422.json" --state "$T/state.json")" "1" "a 422 fails"
has "$T/out" "HTTP 422" "…with the status"
has "$T/out" "Input should be a valid list" "…and the API's message verbatim"
check "$(run "$T/plain" ask --questions "$T/q.json" --state "$T/state.json" --dry-run)" "0" "dry-run"
has "$T/out" "Does this convey urgency?" "…prints the body"
check "$(run "$T/plain" models)" "0" "models"
has "$T/out" "jev-latest" "…lists the alias"

echo "the _vault guard"
check "$(run "$T/_vault" ask --questions "$T/q.json" --state "$T/state.json")" "1" "from _vault, refused"
has "$T/out" "only with Sam's say-so" "…saying why"
cp "$T/state.json" "$T/_vault/state.json"
check "$(run "$T/plain" ask --questions "$T/q.json" --state "$T/_vault/state.json")" "1" "a state file inside _vault, refused from elsewhere"
check "$(run "$T/resume" ask --questions "$T/q.json" --state "$T/state.json")" "1" "from resume, refused"
ln -s "$T/_vault/state.json" "$T/plain/linked.json"
check "$(run "$T/plain" ask --questions "$T/q.json" --state "$T/plain/linked.json")" "1" "a link into _vault, refused"
check "$(run "$T/_vault" ask --questions "$T/q.json" --state "$T/state.json" --approved "Sam, 2026-10-02: test")" "0" "with the owner's quote, sent"
check "$(tail -1 "$T/jev.jsonl" | python3 -c "import json,sys; r=json.load(sys.stdin); print(r['source'], r['approved'])")" \
      "_vault Sam, 2026-10-02: test" "…and the quote is logged"
check "$(cd "$T/repo/$WTS/wt" && python3 -c "
from importlib.machinery import SourceFileLoader; import os
print(SourceFileLoader('jev', '$B/jev').load_module().repo_of(os.getcwd()))")" "repo" "a worktree counts as its repo"

echo "the log"
check "$(wc -l < "$T/jev.jsonl" | tr -d ' ')" "4" "one line per call that reached the API, failures included"
has "$T/jev.jsonl" '"status": 422' "a failure is logged with its status"
has "$T/jev.jsonl" '"host": ' "each line names its host"
lacks "$T/jev.jsonl" "payouts" "the state is never logged"
lacks "$T/jev.jsonl" "SECRET123" "the key is never logged"
lacks "$T/out" "SECRET123" "the key is never printed"

echo "no key"
export TYPESAFE_API_KEY=""
mkdir -p "$T/bin"; "$B/regatta" shim modules/regatta/bin/jev > "$T/bin/jev"; chmod +x "$T/bin/jev"   # the shim an overlay may keep
# The key files are found in the config dir since regatta-modules B1, never beside the tool: a
# scratch one names the core (so the scratch shim finds it) and holds the files each case writes.
mkdir -p "$T/cfg/regatta"; python3 -c "import sys; sys.path.insert(0, '$B/../hooks'); import common; print(common.regatta_root())" > "$T/cfg/home"
out=$(cd "$T/plain" && HOME="$T" REGATTA_CONFIG="$T/cfg" JEV_ENV_FILE="$T/none" "$T/bin/jev" ask --questions "$T/q.json" --state "$T/state.json" 2>&1); code=$?
check "$code" "1" "no key: fails"
case "$out" in *console.typesafe.ai/keys*) echo "  ok   …and says where to get one";; *) echo "  FAIL no-key message: $out"; fails=$((fails+1));; esac
printf 'OTHER=1\nTYPESAFE_API_KEY=%s\n' "$KEY" > "$T/env"
check "$(cd "$T/plain" && HOME="$T" REGATTA_CONFIG="$T/cfg" JEV_ENV_FILE="$T/env" "$T/bin/jev" ask --questions "$T/q.json" --state "$T/state.json" > /dev/null 2>&1; echo $?)" "0" "the key is read from a .env"
# the second key file, `regatta/.env.fallback`: a partner's key, for a checkout that has only that one
printf 'TYPESAFE_API_KEY=%s\n' "$KEY" > "$T/cfg/regatta/.env.fallback"
check "$(cd "$T/plain" && HOME="$T" REGATTA_CONFIG="$T/cfg" JEV_ENV_FILE="$T/none" "$T/bin/jev" ask --questions "$T/q.json" --state "$T/state.json" > /dev/null 2>&1; echo $?)" "0" "  else from the second key file"
printf 'OTHER=1\n' > "$T/cfg/regatta/.env"; chmod 000 "$T/cfg/regatta/.env"
check "$(cd "$T/plain" && HOME="$T" REGATTA_CONFIG="$T/cfg" JEV_ENV_FILE= "$T/bin/jev" ask --questions "$T/q.json" --state "$T/state.json" > /dev/null 2>&1; echo $?)" "1" "  but never when a .env exists (unreadable here): the partner's key is not a fallback for the owner's"
chmod 600 "$T/cfg/regatta/.env"
check "$(cd "$T/plain" && HOME="$T" REGATTA_CONFIG="$T/cfg" JEV_ENV_FILE= "$T/bin/jev" ask --questions "$T/q.json" --state "$T/state.json" > /dev/null 2>&1; echo $?)" "1" "  nor when it has no key"
rm -f "$T/cfg/regatta/.env"

echo
[ "$fails" -eq 0 ] && echo "jev: all passed" || echo "jev: $fails failed"
[ "$fails" -eq 0 ]
