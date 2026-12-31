#!/usr/bin/env bash
# Tests for bin/gate — a localhost fake of the TypeSafe API (tests/jev.sh's), a stub `claude`
# on CLAUDE_BIN, scratch tables and logs; no network, no real key, no model call; and the scan that no
# script of a module picks a model on its own. The overlay's test_gate.sh until coding-scope S5
# (2026-12-24); the case over the overlay's own table went to lighthouse's tests/overlay.sh.
#   bash modules/regatta/tests/gate.sh
set -u
. "$(dirname "${BASH_SOURCE[0]}")/lib/suite.sh"
M="$(cd "$(dirname "$0")/.." && pwd)"
ROOT="$(cd "$M/../.." && pwd)"
B="$M/bin"
T=$(mktemp -d) && [ -n "$T" ] && T=$(cd "$T" && pwd -P) || exit 2
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
# the caller's overrides (GATE_*) too
for v in $(env | sed -n 's/^\(REGATTA[A-Za-z0-9_]*\)=.*/\1/p; s/^\(CLAUDE[A-Za-z0-9_]*\)=.*/\1/p; s/^\(GATE_[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
# a config dir of this suite's own: the core is this checkout's, the owner and the guarded sources are made up
export HOME="$T/h" REGATTA_CONFIG="$T/config"; mkdir -p "$HOME" "$(cfg_own)/regatta"
printf '%s\n' "$ROOT" > "$(cfg_own)/home"; echo Sam > "$(cfg_own)/regatta/owner"
printf '%s\n' letters _vault resume > "$(cfg_own)/regatta/guarded"
KEY=sk-test-SECRET123
fails=0
lacks() { broke lacks "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  FAIL $3: found [$2]"; fails=$((fails+1)); else echo "  ok   $3"; fi; }

cat > "$T/fake.py" <<'EOF'
import json, sys, http.server
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        assert self.headers["Authorization"] == "Bearer sk-test-SECRET123"
        qs = body["questions"]
        with open(sys.argv[2], "a") as f:
            f.write(json.dumps({"types": sorted({q["type"] for q in qs.values()}), "n": len(qs),
                                "state": sorted(body["state"])}) + "\n")
        ans = {}
        for k, q in qs.items():
            if q["type"] == "noul":
                ans[k] = {"type": "noul", "noul": 0.9}
            else:
                last = list(q["criteria"])[-1]
                ans[k] = {"type": "choice", "choice": last, "probabilities": {last: 0.7}, "confidence": 0.5}
        out = json.dumps({"model": "jev-1.13.0", "answers": ans, "usage": {"input_tokens": 1000}}).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers()
        self.wfile.write(out)
s = http.server.HTTPServer(("127.0.0.1", 0), H)
open(sys.argv[1], "w").write(str(s.server_address[1]))
s.serve_forever()
EOF
python3 "$T/fake.py" "$T/port" "$T/requests.jsonl" & FAKE=$!
trap 'kill $FAKE 2>/dev/null; wait $FAKE 2>/dev/null; rm -rf "$T"' EXIT
for _ in 1 2 3 4 5 6 7 8 9 10; do [ -s "$T/port" ] && break; sleep 0.2; done

# The stub claude: records its argv, answers per $T/claude.mode — good (structured_output, the
# first label of each id's enum), bad (a label nobody listed, as text), badonce (bad, then good).
cat > "$T/claude" <<'EOF'
#!/usr/bin/env python3
import json, os, sys
T = os.path.dirname(os.path.abspath(__file__))
a = sys.argv[1:]
open(os.path.join(T, "claude.calls"), "a").write(json.dumps(a) + "\n")
sys.stdin.read()
schema = json.loads(a[a.index("--json-schema") + 1])
mode = open(os.path.join(T, "claude.mode")).read().strip()
n = sum(1 for _ in open(os.path.join(T, "claude.calls")))
if mode == "bad" or (mode == "badonce" and n % 2 == 1):
    print(json.dumps({"is_error": False, "result": json.dumps({i: "maybe" for i in schema["properties"]}),
                      "total_cost_usd": 0.01}))
else:
    print(json.dumps({"is_error": False, "result": "ok", "total_cost_usd": 0.02,
                      "structured_output": {i: p["enum"][0] for i, p in schema["properties"].items()}}))
EOF
chmod +x "$T/claude"

export TYPESAFE_BASE_URL="http://127.0.0.1:$(cat "$T/port")" TYPESAFE_API_KEY=$KEY \
       JEV_LOG="$T/jev.jsonl" GATE_LOG="$T/gate.jsonl" GATE_TABLE="$T/t.json" CLAUDE_BIN="$T/claude"
cat > "$T/t.json" <<'EOF'
{
  "defaults": {"claude": {"model": "opus"}, "jev": {"model": "jev-latest", "threshold": 0.5}},
  "sites": {
    "a.gen": {"kind": "generate", "provider": "claude", "effort": "high"},
    "a.small": {"kind": "generate", "provider": "claude", "model": "sonnet"},
    "a.codex": {"kind": "review", "provider": "codex", "model": "gpt-x", "effort": "high"},
    "a.yn": {"kind": "classify", "provider": "jev"},
    "a.yn95": {"kind": "classify", "provider": "jev", "threshold": 0.95},
    "a.batch": {"kind": "classify", "provider": "jev", "batch": 1},
    "a.cl": {"kind": "classify", "provider": "claude", "model": "sonnet", "threshold": 0.3},
    "a.offfail": {"kind": "classify", "provider": "off", "when_off": "fail"},
    "a.offskip": {"kind": "classify", "provider": "off", "when_off": "skip"},
    "a.media": {"kind": "media", "provider": "flow-browser"}
  }
}
EOF
# g 'python' — runs with `gate` loaded; prints what the snippet prints, or the exception's class: message.
g() {
  (cd "$T" && python3 - "$B/gate" "$1" <<'PY'
import sys
from importlib.machinery import SourceFileLoader
gate = SourceFileLoader("gate", sys.argv[1]).load_module()
YN = {"yes": "it is", "no": "it is not"}
try:
    exec(sys.argv[2])
except Exception as e:
    print("%s: %s" % (type(e).__name__, e))
PY
  ) 2>"$T/err"
}
reqs() { wc -l < "$T/requests.jsonl" 2>/dev/null | tr -d ' '; }
: > "$T/requests.jsonl"

echo "resolve and claude_flags"
check "$(g 'r = gate.resolve("a.gen"); print(r["model"], r["effort"], r["site"])')" "opus high a.gen" "defaults fill what the row leaves out"
check "$(g 'print(gate.claude_flags(gate.resolve("a.small")))')" "['--model', 'sonnet']" "a row's model overrides; no effort, no --effort"
check "$(g 'print(gate.claude_flags(gate.resolve("a.gen")))')" "['--model', 'opus', '--effort', 'high']" "flags carry model and effort"
check "$(g 'print(gate.claude_flags(gate.resolve("a.codex")))')" "GateError: a.codex: provider codex has no adapter here — only claude takes claude -p flags" "claude_flags on a codex row raises"
check "$(g 'print(gate.resolve("a.offskip"))')" "None" "off + skip returns None"
check "$(g 'gate.resolve("a.offfail")')" "GateOff: $T/t.json: sites.a.offfail is off (when_off: fail)" "off + fail raises GateOff"
check "$(g 'print(gate.classify("a.offskip", {"x": "y"}, "Q?", YN, source="plain"))')" "None" "classify on off + skip returns None"
check "$(g 'gate.classify("a.offfail", {"x": "y"}, "Q?", YN, source="plain")' | cut -d: -f1)" "GateOff" "classify on off + fail raises GateOff"
check "$(reqs)" "0" "…and neither sends anything"

echo "the Jev adapter"
check "$(g 'r = gate.classify("a.yn", {"s1": "a", "s2": "b"}, "Q?", YN, context="ctx", source="plain"); print(r["items"]["s1"], r["provider"], r["model"])')" \
      "{'label': 'yes', 'p': 0.9} jev jev-1.13.0" "yes/no: 0.9 is yes at threshold 0.5, p kept"
check "$(tail -1 "$T/requests.jsonl")" '{"types": ["noul"], "n": 2, "state": ["context", "items"]}' "…sent as one request of noul questions, state {context, items}"
check "$(g 'r = gate.classify("a.yn95", {"s1": "a"}, "Q?", YN, source="plain"); print(r["items"]["s1"])')" "{'label': 'no', 'p': 0.9}" "…and no at the row's 0.95"
check "$(g 'r = gate.classify("a.yn", {"s1": "a"}, "Q?", {"red": "", "green": "", "blue": "b"}, source="plain"); print(r["items"]["s1"])')" \
      "{'label': 'blue', 'p': 0.7}" "three labels: a choice, the chosen label and its probability"
check "$(tail -1 "$T/requests.jsonl" | python3 -c 'import json,sys; print(json.load(sys.stdin)["types"])')" "['choice']" "…sent as choice"
n0=$(reqs)
check "$(g 'r = gate.classify("a.batch", {"p1": "a", "p2": "b", "p3": "c"}, "Q?", YN, source="plain"); print(len(r["items"]))')" "3" "batch: 1"
check "$(( $(reqs) - n0 ))" "3" "…one request per item"
n0=$(reqs)
check "$(g 'import json; r = gate.classify("a.yn", {"s%d" % i: "w" * 4000 for i in range(30)}, "Q?", YN, source="plain"); print(len(r["items"]))')" "30" "30 items of ~1k tokens each"
check "$(( $(reqs) - n0 ))" "2" "…chunked to fit 80% of Jev's 64k window (item in state and question, ~2k each): 2 requests, each one bin/jev's check passed"

echo "the Claude adapter"
echo good > "$T/claude.mode"; : > "$T/claude.calls"
# The Claude adapter's items carry a `reason` key since regatta 5a2dabd9 (2026-11-19, the gate's classify gives
# a reason on request): None when none was asked or the reply gave none, so a caller of this adapter reads one
# shape either way. Jev's items stay {label, p} (the cases above).
check "$(g 'r = gate.classify("a.cl", {"s1": "a", "s2": "b", "s3": "c"}, "Q?", YN, source="plain"); print(sorted(r["items"].items()), r["provider"], r["model"], r["cost_usd"])')" \
      "[('s1', {'label': 'yes', 'p': None, 'reason': None}), ('s2', {'label': 'yes', 'p': None, 'reason': None}), ('s3', {'label': 'yes', 'p': None, 'reason': None})] claude sonnet 0.02" \
      "n items in one call, p None, reason None unasked, the row's threshold ignored"
check "$(wc -l < "$T/claude.calls" | tr -d ' ')" "1" "…one claude -p"
has "$T/claude.calls" '"--model", "sonnet"' "…on the row's model"
has "$T/claude.calls" '"--setting-sources", ""' "…with review-gate's quiet flags"
echo badonce > "$T/claude.mode"; : > "$T/claude.calls"
check "$(g 'r = gate.classify("a.cl", {"s1": "a"}, "Q?", YN, source="plain"); print(r["items"]["s1"]["label"], r["cost_usd"])')" "yes 0.03" "a bad reply is retried once, both calls costed"
echo bad > "$T/claude.mode"; : > "$T/claude.calls"
check "$(g 'gate.classify("a.cl", {"s1": "a"}, "Q?", YN, source="plain")')" "GateError: a.cl: Claude's reply, twice: no listed label for s1 (got ['maybe'])" "an unknown label twice raises"
check "$(wc -l < "$T/claude.calls" | tr -d ' ')" "2" "…after exactly one retry"
has "$T/gate.jsonl" '"status": "error"' "…and the failure is logged"

echo "guarded sources"
n0=$(reqs)
check "$(g 'gate.classify("a.yn", {"s1": "a"}, "Q?", YN, source="_vault", approved="Sam, 2026-10-04: ok")' | cut -c1-60)" \
      "GateError: a.yn: refused: data from _vault needs Sam's quote" "a string approval is refused"
check "$(g 'gate.classify("a.yn", {"s1": "a"}, "Q?", YN, source="_vault", approved={"anthropic": "Sam: ok"})')" \
      "GateError: a.yn: refused: data from _vault goes to typesafe only with Sam's say-so — approved has no 'typesafe' quote (it has: anthropic)" \
      "a quote for the wrong vendor is refused"
check "$(( $(reqs) - n0 ))" "0" "…and neither reaches TypeSafe"
check "$(g 'r = gate.classify("a.yn", {"s1": "a"}, "Q?", YN, source="_vault", approved={"typesafe": "Sam, 2026-10-04: test"}); print(r["items"]["s1"]["label"])')" "yes" "with the vendor's quote, sent"
check "$(tail -1 "$T/gate.jsonl" | python3 -c 'import json,sys; r=json.load(sys.stdin); print(r["site"], r["source"], r["approved"], r["status"])')" \
      "a.yn _vault Sam, 2026-10-04: test ok" "…and the quote is logged"
lacks "$T/gate.jsonl" '"w' "the items are never logged"

echo "a bad table raises, naming file and row"
bad() { printf '%s' "$2" > "$T/bad.json"; got=$(GATE_TABLE="$T/bad.json" g 'gate.resolve("x")'); check "${got:0:${#3}}" "$3" "$1"; }
bad "malformed JSON" '{"sites": ' "GateError: $T/bad.json: not valid JSON"
bad "a missing row" '{"sites": {"y": {"kind": "generate", "provider": "claude"}}}' "GateError: $T/bad.json: no row for x"
bad "an unknown kind" '{"sites": {"x": {"kind": "chat", "provider": "claude"}}}' "GateError: $T/bad.json: sites.x: kind must be one of"
bad "an unknown provider" '{"sites": {"x": {"kind": "generate", "provider": "gemini"}}}' "GateError: $T/bad.json: sites.x: provider 'gemini' is not one a generate row takes"
bad "a provider wrong for its kind" '{"sites": {"x": {"kind": "generate", "provider": "jev"}}}' "GateError: $T/bad.json: sites.x: provider 'jev' is not one a generate row takes"
bad "a row without a provider" '{"defaults": {"claude": {}}, "sites": {"x": {"kind": "generate"}}}' "GateError: $T/bad.json: sites.x: provider is written on every row"
bad "a misspelt key" '{"sites": {"x": {"kind": "classify", "provider": "jev", "treshold": 0.3}}}' "GateError: $T/bad.json: sites.x: unknown key 'treshold'"
bad "a kind that is a list" '{"sites": {"x": {"kind": ["generate"], "provider": "claude"}}}' "GateError: $T/bad.json: sites.x: kind must be one of"
bad "a provider that is a list" '{"sites": {"x": {"kind": "generate", "provider": ["claude"]}}}' "GateError: $T/bad.json: sites.x: provider ['claude'] is not one"
check "$(g 'import json; print(gate._claude_reply({"result": json.dumps({"s1": ["yes"]})}, ["s1"], YN)[1][:24])')" "no listed label for s1 (" "a label wrapped in a list is a bad reply (retried), not a TypeError"
check "$(g 'gate.resolve("a.media")')" "GateError: $T/t.json: sites.a.media is a media row: a declaration, no adapter calls it" "a media row"
check "$(g 'gate.classify("a.gen", {"s1": "a"}, "Q?", YN, source="plain")')" "GateError: a.gen: a generate row, not classify" "classify on a generate row"

echo "overrides: GATE_<SITE>_<KEY>"
check "$(GATE_A_SMALL_MODEL=haiku g 'print(gate.claude_flags(gate.resolve("a.small")))')" "['--model', 'haiku']" "an override wins over the row's model"
check "$(GATE_A_GEN_MODEL=haiku GATE_A_GEN_EFFORT=low g 'print(gate.claude_flags(gate.resolve("a.gen")))')" "['--model', 'haiku', '--effort', 'low']" "…over the default's, and over the row's effort"
check "$(GATE_A_SMALL_MODEL=none g 'print(gate.resolve("a.small")["model"])')" "opus" "none removes the row's key; the default fills it"
check "$(GATE_A_YN95_THRESHOLD=0.5 g 'r = gate.classify("a.yn95", {"s1": "a"}, "Q?", YN, source="plain"); print(r["items"]["s1"]["label"])')" "yes" "a threshold is read as a number (0.9 is yes at 0.5, no at the row's 0.95)"
check "$(GATE_A_OFFSKIP_PROVIDER=jev g 'r = gate.classify("a.offskip", {"s1": "a"}, "Q?", YN, source="plain"); print(r["items"]["s1"]["label"], r["provider"])')" "yes jev" "an off row turned on for a run"
check "$(GATE_A_GEN_EFFORT=huge g 'gate.resolve("a.gen")')" \
      "GateError: $T/t.json: sites.a.gen: effort is one of low, medium, high, xhigh, max, not 'huge' (from GATE_A_GEN_EFFORT)" \
      "an override that fails validation raises, naming the variable"
check "$(GATE_A_GEN_PROVIDER=jev g 'gate.resolve("a.small")')" \
      "GateError: $T/t.json: sites.a.gen: provider 'jev' is not one a generate row takes (claude, codex, antigravity, off) (from GATE_A_GEN_PROVIDER)" \
      "…checked like a written row, whichever site is asked for"
echo good > "$T/claude.mode"; : > "$T/claude.calls"; n0=$(reqs)
check "$(GATE_A_GEN_MODLE=haiku g 'gate.resolve("a.gen")')" \
      "GateError: GATE_A_GEN_MODLE names no site and key in $T/t.json — GATE_<SITE>_<KEY>, KEY one of PROVIDER, MODEL, EFFORT, THRESHOLD, BATCH, WHEN_OFF for a row, PROVIDER, SHAPES, PREFER, ARMS, WHEN_OFF for a role (did you mean GATE_A_GEN_MODEL?); unset it or fix the name, the table's row is not run in its place" \
      "a misspelt variable raises, with the nearest name"
check "$(GATE_B_GEN_MODEL=haiku g 'gate.classify("a.cl", {"s1": "a"}, "Q?", YN, source="plain")' | cut -c1-49)" "GateError: GATE_B_GEN_MODEL names no site and key" "…so does one for a site the table lacks"
check "$(GATE_A_YN_THRESHHOLD=0.1 g 'gate.classify("a.yn", {"s1": "a"}, "Q?", YN, source="plain")' | cut -c1-48)" "GateError: GATE_A_YN_THRESHHOLD names no site an" "…and a classify call with one"
check "$(wc -l < "$T/claude.calls" | tr -d ' ') $(( $(reqs) - n0 ))" "0 0" "…which reaches no model"
check "$(GATE_A_CL_MODEL=haiku g 'r = gate.classify("a.cl", {"s1": "a"}, "Q?", YN, source="plain"); print(r["model"])')" "haiku" "classify runs the overridden model"
has "$T/claude.calls" '"--model", "haiku"' "…on the command line"
check "$(tail -1 "$T/gate.jsonl" | python3 -c 'import json,sys; r=json.load(sys.stdin); print(r["model"], r["overrides"])')" "haiku {'GATE_A_CL_MODEL': 'haiku'}" "…and logs the override"
check "$(g 'gate.classify("a.cl", {"s1": "a"}, "Q?", YN, source="plain")'; tail -1 "$T/gate.jsonl" | grep -c overrides)" "0" "no override, no overrides field"
out=$(GATE_A_GEN_MODEL=haiku GATE_A_CL_THRESHOLD=0.9 "$B/gate" show 2>&1)
case "$out" in *"a.gen                    generate  claude model=haiku (env) effort=high"*) echo "  ok   show marks an overridden value (env)";; *) echo "  FAIL show (env): $out"; fails=$((fails+1));; esac
case "$out" in *"a.cl                     classify  claude model=sonnet threshold=0.9 (env)"*) echo "  ok   …even one show does not print for its provider";; *) echo "  FAIL show hidden key: $out"; fails=$((fails+1));; esac
case "$out" in *"overridden here: GATE_A_CL_THRESHOLD, GATE_A_GEN_MODEL"*) echo "  ok   …and lists the variables";; *) echo "  FAIL show list: $out"; fails=$((fails+1));; esac
cp "$T/t.json" "$T/before.json"
GATE_A_GEN_MODEL=haiku "$B/gate" set a.gen effort=high >/dev/null 2>&1
check "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["sites"]["a.gen"])' "$T/t.json")" "{'kind': 'generate', 'provider': 'claude', 'effort': 'high'}" "set never writes an override into the table"
cp "$T/before.json" "$T/t.json"
bad "two sites whose variables collide" '{"sites": {"x": {"kind": "generate", "provider": "claude"}, "a.b": {"kind": "generate", "provider": "claude"}, "a-b": {"kind": "generate", "provider": "claude"}}}' \
    "GateError: $T/bad.json: sites.a.b and sites.a-b share their override variables (GATE_A_B_…) — rename one"
check "$(GATE_TABLE="$T/bad.json" "$B/gate" check >/dev/null 2>&1; echo $?)" "1" "…which check refuses"

echo "the CLI"
cp "$T/t.json" "$T/before.json"
out=$("$B/gate" set a.yn threshold=2 2>&1); code=$?
check "$code" "1" "set refuses a bad value"
case "$out" in *"threshold is a number from 0 to 1"*) echo "  ok   …saying why";; *) echo "  FAIL set message: $out"; fails=$((fails+1));; esac
check "$(cmp -s "$T/t.json" "$T/before.json" && echo same)" "same" "…and leaves the file untouched"
check "$("$B/gate" set a.nope provider=claude >/dev/null 2>&1; echo $?)" "1" "set refuses a row that does not exist"
out=$("$B/gate" set a.yn provider=claude 2>&1); code=$?
check "$code" "0" "set flips a row"
case "$out" in *'approved["anthropic"]'*) echo "  ok   …naming the vendor a guarded caller now needs";; *) echo "  FAIL set flip: $out"; fails=$((fails+1));; esac
check "$(g 'print(gate.resolve("a.yn")["provider"])')" "claude" "…and the table reads it back"
check "$("$B/gate" set a.yn provider=jev threshold=none >/dev/null; g 'print(gate.resolve("a.yn")["threshold"])')" "0.5" "none removes a key; the default fills it"
# check validates every module table beside the core's since regatta's module tables (designed 2026-10-27, on main 2026-11-02): its
# first line is this table's, each line after it one module's, read from the live regatta checkout, so
# the module lines are held to their shape, not their count; wharf's (council's rows) anchors them, so a
# lookup that finds no module at all fails. stderr is read apart: check prints a module's error before
# its buffered stdout, so a joined capture would blame the core's line.
gate_ok() {  # $1 the core line expected, $2 label; the gate check command after them
  local want="$1" label="$2"; shift 2
  local out; out=$("$@" 2>"$T/check.err")
  check "$(printf '%s\n' "$out" | head -1)" "$want" "$label"
  check "$(cat "$T/check.err")" "" "  no table fails"
  check "$(printf '%s\n' "$out" | tail -n +2 | grep -vE "^gate: [A-Za-z0-9_.-]+'s .*models\.json validates, [0-9]+ sites$")" "" "  every module table beside it validates"
  check "$(printf '%s\n' "$out" | grep -c "^gate: wharf's ")" "1" "  wharf's among them"
}
gate_ok "gate: $T/t.json validates, 10 sites" "check passes a good table" "$B/gate" check
check "$(GATE_TABLE="$T/bad.json" "$B/gate" check >/dev/null 2>&1; echo $?)" "1" "check fails a bad one"
printf '%s' '{"sites": {"x": {"kind": "generate", "provider": "claude", "effort": "huge"}}}' > "$T/bad.json"
check "$(GATE_X_EFFORT=none GATE_TABLE="$T/bad.json" "$B/gate" check >/dev/null 2>&1; echo $?)" "1" "…even when an override in the shell would hide the bad row"
gate_ok "gate: $T/t.json validates, 10 sites" "…and a stray GATE_* never fails a good file" env GATE_A_GEN_MODLE=haiku "$B/gate" check

# The table is found through the config dir since regatta-modules B1, never beside the gate: a
# scratch one names the core and links regatta/models.json into a repo on main, so the guard
# reads the link's real path (C3) — the overlay's own shape.
mkdir -p "$T/repo/bin" "$T/repo/settings" "$T/cfg/regatta"
cp "$B/gate" "$T/repo/bin/gate"; cp "$T/t.json" "$T/repo/settings/models.json"
# set loads bin/jev beside itself on every write since regatta e3f8865f (2026-10-26: a non-Anthropic row
# names the confidential scopes), and jev its ../hooks/common.py, so the scratch core carries both
cp "$B/jev" "$T/repo/bin/jev"; ln -s "$B/../hooks" "$T/repo/hooks"
python3 -c "import sys; sys.path.insert(0, '$B/../hooks'); import common; print(common.regatta_root())" > "$T/cfg/home"
ln -s "$T/repo/settings/models.json" "$T/cfg/regatta/models.json"
git -C "$T/repo" init -q -b main && git -C "$T/repo" -c user.name=t -c user.email=t@t commit -q --allow-empty -m init
out=$(GATE_TABLE= REGATTA_CONFIG="$T/cfg" "$T/repo/bin/gate" set a.yn threshold=0.4 2>&1); code=$?
check "$code" "1" "set refuses the config dir's table when its real file is on main (the primary: live at save)"
case "$out" in *"flip from a worktree"*) echo "  ok   …saying where to flip instead";; *) echo "  FAIL main refusal: $out"; fails=$((fails+1));; esac
git -C "$T/repo" checkout -q -b claude/x
check "$(GATE_TABLE= REGATTA_CONFIG="$T/cfg" "$T/repo/bin/gate" set a.yn threshold=0.4 >/dev/null 2>&1; echo $?)" "0" "…and writes it on a claude/* branch"
check "$(test -L "$T/cfg/regatta/models.json" && echo link)" "link" "  onto the real file: the link is still a link"
check "$(python3 -c "import json; print(json.load(open('$T/repo/settings/models.json'))['sites']['a.yn']['threshold'])")" "0.4" "  and the real table holds the change"

echo "no script picks a model on its own"
# Every file of a module that holds `--model`, less two lists. ALLOWED passes a model on and picks none:
#   the core's gate and jev (the adapters' own flag) and cost (`tokens --model` names a price table);
#   lighthouse's account (pings a login on haiku), orca-claude (its list of the claude CLI's flags) and hosts
#   (`--model-why`, a text flag it skips); helm's stalls_tick.py, stalls.py, sendlib.py and libexec/helm (a run's recorded or
#   typed model); plumb's asks (an on/off flag that sends the labelling through the gate); aurora's weekly-run (the
#   owner's own config key); wharf's council (the row it read through the gate); wharf-runs' pickup, dispatch,
#   dispatch-rc, dispatch-queue, harness and its orca and agy adapters, blueprintlib.py, clock and wharf (the caller's).
# KNOWN is a real pick outside the gate, printed on every run until the file reads a gate row: never failed, never
# on the first list, so a second pick there passes too.
ALLOWED='modules/regatta/bin/(gate|jev|cost)|modules/lighthouse/bin/(account|orca-claude|hosts)|modules/helm/bin/(stalls_tick\.py|stalls\.py|sendlib\.py)|modules/helm/libexec/helm|modules/plumb/bin/asks|modules/aurora/bin/weekly-run|modules/wharf/bin/council|modules/wharf-runs/bin/(pickup|dispatch|dispatch-rc|dispatch-queue|harness|harness_adapters/(orca|agy)\.py|blueprintlib\.py|clock|wharf)'
KNOWN="modules/helm/bin/skipperlib.py modules/wharf-runs/bin/autofinish-run modules/wharf-runs/bin/buildercoin.py modules/wharf-runs/bin/run-vendor modules/wharf-runs/bin/canary-probe modules/wharf-runs/bin/remedy.py"
grep_check() {  # $1 label, $2 the offending files, $3 the known ones
  local bad="" known="" gone="" f
  for f in $2; do
    case " $3 " in *" $f "*) known="$known $f";; *) bad="$bad $f";; esac
  done
  [ -n "$known" ] && echo "  --   $1: known, no gate row yet:$known"
  check "${bad# }" "" "$1"
  # A known entry the scan no longer finds has moved onto the gate (or been renamed): drop it, or it would quietly
  # excuse the next --model in that file. One this tree does not hold at all (a public copy) is no such entry.
  for f in $3; do
    [ -f "$ROOT/$f" ] || continue
    case " $(echo $2) " in *" $f "*) ;; *) gone="$gone $f";; esac
  done
  check "${gone# }" "" "$1: every known entry is still found"
}
# scan <pattern> <skip list> <root> <folder>…: the files under <root>'s modules that hold it, code folders only
scan() {
  local pat="$1" skip="$2" root="$3" d dirs=""; shift 3
  for d; do dirs="$dirs modules/*/$d"; done
  (cd "$root" && grep -rlE -- "$pat" $dirs 2>/dev/null | grep -v '/__pycache__/' | grep -vxE "$skip" | LC_ALL=C sort)
}
JEV_CALL='jev\.ask\(|SourceFileLoader\("jev"'
grep_check "no bin/jev outside the gate" "$(scan "$JEV_CALL" 'modules/regatta/bin/(jev|gate)' "$ROOT" bin libexec hooks skills agents)" ""
grep_check "no --model outside the gate" "$(scan '--model' "$ALLOWED" "$ROOT" bin libexec hooks)" "$KNOWN"
# the scan sees a new one: a made-up module, one file for each pattern, beside a listed file
mkdir -p "$T/fx/modules/a/bin" "$T/fx/modules/regatta/bin"
echo 'run(["claude", "--model", "opus"])' > "$T/fx/modules/a/bin/tool"; echo 'jev.ask(q)' > "$T/fx/modules/a/bin/asker"
echo '--model' > "$T/fx/modules/regatta/bin/gate"
check "$(scan '--model' "$ALLOWED" "$T/fx" bin) $(scan "$JEV_CALL" 'modules/regatta/bin/(jev|gate)' "$T/fx" bin)" \
  "modules/a/bin/tool modules/a/bin/asker" "a file no list names is found by each scan, a listed one is not"

echo
[ "$fails" -eq 0 ] && echo "gate: all passed" || echo "gate: $fails failed"
[ "$fails" -eq 0 ]
