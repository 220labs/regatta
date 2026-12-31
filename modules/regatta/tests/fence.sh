#!/usr/bin/env bash
# Tests for hooks/fence.py and hooks/agy_hook.py (the council isolation design's S1): the hook's allowlist (both
# agy shapes), the proxy's judgement, the Codex feature gate and Claude's MCP gate read from stand-in listings,
# the F5 record from each CLI's log shapes (the S0 probes'), what may not leave, the arm's environment, the
# scratch homes, and F7 — the proxy withdrawing the login at the first vendor request, the first tool call's
# read, the scan of what an arm leaves, Claude's login on a pipe; on macOS also the seatbelt itself — the profile
# and its probe, a read of ~ and a write to a read-only path refused under wrap(), the per-run keychain holding
# agy's item alone and withdrawn, and our hook run under the profile. No model is called and nothing under the real HOME is read: HOME is a scratch folder, and the
# keychain cases make their own under it. Run by tests/check.sh.
#   bash modules/regatta/tests/fence.sh
set -u
. "$(dirname "${BASH_SOURCE[0]}")/lib/suite.sh"
M="$(cd "$(dirname "$0")/.." && pwd)"
for v in $(env | sed -n 's/^\(CLAUDE[A-Za-z0-9_]*\)=.*/\1/p; s/^\(CODEX[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
unset SSH_AUTH_SOCK ANTHROPIC_API_KEY REGATTA_UNATTENDED AUTOFINISH_CALLER_UNATTENDED   # the holders stand-in is an attended suite's
T=$(mktemp -d "${TMPDIR:-/tmp}/fence-test-XXXXXX") && [ -n "$T" ] && T=$(cd "$T" && pwd -P) || exit 2
export HOME="$T/home"; mkdir -p "$HOME"
HD=$HOME   # the suite's HOME, by a name the publish gate reads as no home path
# F4's start probe refuses while any process of this user holds a credential-named variable (finding 1); a
# session that runs this suite holds its own: the stand-in names none, the live read has its own cases
: > "$T/holders-none"; export REGATTA_FENCE_HOLDERS="$T/holders-none"
R=""   # the arm-user cases' run dir, under /private/tmp as council's is (fence.open_way)
cleanup() {
  [ -f "$HD/Library/Keychains/login.keychain-db" ] && /usr/bin/security delete-keychain "$HD/Library/Keychains/login.keychain-db" 2>/dev/null
  [ -n "$R" ] && { chflags -R nouchg "$R" 2>/dev/null; rm -r -f "${R:?}"; }
  chmod -R u+w "$T" 2>/dev/null; rm -rf "$T"
}
trap cleanup EXIT
fails=0
F() { python3 - "$M/hooks" "$@" <<PY
import sys; sys.path.insert(0, sys.argv[1]); import fence
$(cat)
PY
}
FENCE=""; [ "$(uname)" = Darwin ] && [ -x /usr/bin/sandbox-exec ] && FENCE=1
python3 "$M/tests/agy_linux.py"
check "$?" 0 "Linux agy sign-in seam: private file, scratch copy and cleanup, unsafe sources refused"
python3 "$M/tests/login_road_race.py"
check "$?" 0 "fence.login_road: threads reaching it first, mid-import, wait for the import and never meet a half-built module (2026-12-15)"
# fence.py runs without login_road.py beside it: ArmBroker stages renderrelay.py and fence.py alone under `python -I`,
# and user_holders() feeds this file's source to `python -I -` (login-road's landing review, 2026-12-06)
mkdir -p "$T/stage-alone" && cp "$M/hooks/fence.py" "$T/stage-alone/"
check "$(python3 -I -c 'import sys; sys.path.insert(0, sys.argv[1]); import fence; print("ok")' "$T/stage-alone" 2>&1)/$(cd / && python3 -I - noop < "$T/stage-alone/fence.py" >/dev/null 2>&1; echo $?)" "ok/0" \
  "fence.py staged alone imports under -I, and its source runs from stdin: login_road loads at its first use"

echo "probe: a run that does not end says where its time ran out (main-red-harness, 2026-11-11)"
# the homes probed are the suite's own (HOME and the login's, both $T/pd), never the host's: a bare login home there
# would move which case is third (round 2's finding)
mkdir -p "$T/pbox" "$T/pd/.ssh" "$T/pd/projects"
cat > "$T/probe_hung.py" <<'PY'
import subprocess
fence.available = lambda: True
fence.login_home = lambda: sys.argv[3]
real = subprocess.run
def slow(argv, **kw):
    # the outside run answers its first two cases, then hangs: partial output in bytes, as Python hands it on a timeout
    raise subprocess.TimeoutExpired(argv, kw.get("timeout"), output=b"0 0\n1 0\n")
fence.subprocess.run = slow
try:
    bad = fence.probe(sys.argv[2] + "/arm.sb", sys.argv[2], holders={})
finally:
    fence.subprocess.run = real
# cases 0 and 1 (the home, its .ssh) answered: the run's time ran out at the third, its projects folder
print(len(bad), bad[0].startswith("the probe could not run (ProbeTimeout: the run's 20 s ran out at read %s/projects, 2 of its "
                                  % sys.argv[3]) or bad[0][:200], len(bad[0]) < 400, "/bin/sh" not in bad[0])
PY
check "$(HOME="$T/pd" F "$T/pbox" "$T/pd" < "$T/probe_hung.py")" "1 True True True" \
  "  the case its time ran out at, by name, and how many answered before it, within a caller's 400 characters; still refused"
cat > "$T/probe_allans.py" <<'PY'
import re, subprocess
fence.available = lambda: True
fence.login_home = lambda: sys.argv[3]
real = subprocess.run
def late(argv, **kw):
    # every case the run held answered, and the shell still outlived the time
    out = "".join("%s 1\n" % i for i in re.findall(r'echo "(\d+) \$\?"', argv[-1]))
    raise subprocess.TimeoutExpired(argv, kw.get("timeout"), output=out.encode())
fence.subprocess.run = late
try:
    bad = fence.probe(sys.argv[2] + "/arm.sb", sys.argv[2], holders={})
finally:
    fence.subprocess.run = real
print(len(bad), re.search(r"ran out after its last case, all \d+ answered \(the shell did not end\)", bad[0]) is not None
      or bad[0][:200])
PY
check "$(HOME="$T/pd" F "$T/pbox" "$T/pd" < "$T/probe_allans.py")" "1 True" \
  "  a run whose every case answered but whose shell outlived the time says so, never at a case, N of its N; still refused"
echo "probe: each outside read case is bounded (a runner Mac's ls of /var/db/CoreDuet stalled the whole run)"
cat > "$T/probe_bound.py" <<'PY'
import subprocess, time
script = "\n".join([fence.bounded_read("sleep 30", 0, limit=1), fence.bounded_read("ls /", 1)])
t = time.time()
r = subprocess.run(["/bin/sh", "-c", script], capture_output=True, text=True, timeout=20)
print(r.stdout.split(), time.time() - t < 10)
PY
check "$(F < "$T/probe_bound.py")" "['0', '137', '1', '0'] True" \
  "  bounded_read(): a stalled read is killed at its bound and answers 137 (KILLED, which probe() still judges inside); a quick one keeps its answer; the run's pipe is not held"
cat > "$T/probe_wired.py" <<'PY'
import subprocess
fence.available = lambda: True
fence.login_home = lambda: sys.argv[3]
seen = []
real = subprocess.run
def first(argv, **kw):
    seen.append(argv[-1])
    raise subprocess.TimeoutExpired(argv, kw.get("timeout"), output=b"")
fence.subprocess.run = first
try:
    fence.probe(sys.argv[2] + "/arm.sb", sys.argv[2], holders={})
finally:
    fence.subprocess.run = real
lines = [a for a in seen if 'echo "' in str(a)][0].splitlines()   # the outside run
reads = [l for l in lines if l.startswith("( ls ") or l.startswith("( head -c1 ")]   # the read cases' commands (hosts' head -1 is an allow case)
print(len(reads) > 2, all("kill -9" in l for l in reads),
      not any("kill -9" in l for l in lines if l not in reads))
PY
check "$(HOME="$T/pd" F "$T/pbox" "$T/pd" < "$T/probe_wired.py")" "True True True" \
  "  the outside run bounds each read case and nothing else (a write or rename cut off mid-way could leave a folder renamed)"
cat > "$T/probe_killed.py" <<'PY'
import re, subprocess
fence.available = lambda: True
fence.login_home = lambda: sys.argv[3]
real = subprocess.run
ssh = None
def answer(argv, **kw):
    global ssh
    text = str(argv[-1])
    if 'echo "' not in text:   # any call but the script's own
        return subprocess.CompletedProcess(argv, 1, "", "")
    held = [int(i) for i in re.findall(r'echo "(\d+) \$\?"', text)]
    lines = dict(zip(held, text.splitlines()))
    if argv[0] == "/bin/sh":
        # outside: every case made, but the .ssh read is killed at its bound
        ssh = [i for i in held if "/.ssh" in lines[i]][0]
        out = {i: (fence.KILLED if i == ssh else 0) for i in held}
    else:
        out = {i: 0 for i in held}   # inside: a seatbelt that refuses nothing
    return subprocess.CompletedProcess(argv, 0, "".join("%d %d\n" % kv for kv in out.items()), "")
fence.subprocess.run = answer
try:
    bad = fence.probe(sys.argv[2] + "/arm.sb", sys.argv[2], holders={})
finally:
    fence.subprocess.run = real
print(any(b == "read %s/.ssh: allowed inside" % sys.argv[3] for b in bad))
PY
check "$(HOME="$T/pd" F "$T/pbox" "$T/pd" < "$T/probe_killed.py")" "True" \
  "  a read killed at its bound outside is still judged inside: a seatbelt that lets it through is named (round 3's finding)"

echo "agy_hook: the allowlist of step names"
H() { printf '%s' "$1" | python3 -I "$M/hooks/agy_hook.py"; }
check "$(H '{"tool_name": "run_command", "tool_input": {}}')" '{"decision": "allow"}' "run_command allowed"
check "$(H '{"tool_name": "read_file"}')" '{"decision": "allow"}' "  read_file too: the hook's name for view_file (H5)"
check "$(H '{"tool_name": "browser_click_element"}' | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["decision"], d["reason"])')" \
  "deny not in the council arm's tool set" "a browser tool denied, with the reason F5 reads back"
for x in call_mcp_tool list_plugin_accounts send_message invoke_subagent generate_image schedule; do
  check "$(H "{\"tool_name\": \"$x\"}" | cut -c1-21)" '{"decision": "deny", ' "  $x denied"
done
check "$(H 'not json' | cut -c1-21)/$(H '{"tool": "run_command"}' | cut -c1-21)" '{"decision": "deny", /{"decision": "deny", ' "  no JSON, or no tool_name: denied"
check "$(H '{"toolCall": {"name": "run_command", "args": {"CommandLine": "ls"}}, "modelName": "m"}')/$(H '{"toolCall": {"name": "browser_click_element"}}' | cut -c1-21)" \
  '{"decision": "allow"}/{"decision": "deny", ' "  agy 1.4.11's shape, toolCall.name (record Q3b): run_command allowed, a browser tool denied"
check "$(H '{"toolCall": "run_command"}' | cut -c1-21)" '{"decision": "deny", ' "  a toolCall that is no object: denied"
check "$(H '{"tool_name": "search_web"}' | cut -c1-21)/$(H '{"tool_name": "read_url_content"}' | cut -c1-21)/$(printf '%s' '{"tool_name": "search_web"}' | python3 -I "$M/hooks/agy_hook.py" --research)" \
  '{"decision": "deny", /{"decision": "deny", /{"decision": "allow"}' "  the web tools (Google's side, past the proxy) only with --research, as the other arms' (round 6's second review)"

check "$(H '{"toolCall": {"name": "write_file", "args": {"Path": "/box/copy/paper.md"}}}')/$(H '{"tool_name": "edit_file"}')/$(H '{"tool_name": "write_to_file"}')" \
  '{"decision": "allow"}/{"decision": "allow"}/{"decision": "allow"}' \
  "  agy 1.5.9's native writes, write_file and edit_file, allowed beside write_to_file: where they write is the seatbelt's to refuse (the case below), as it always was for write_to_file (council-arms-whole)"

echo "the proxy's judgement (no DNS: address literals)"
check "$(F <<'PY'
p = fence.Proxy(["api.example.test"])
print(p.judge("example.com", 443)[1], "|", p.judge("1.1.1.1", 443)[1])
r = fence.Proxy([], research=True)
print(r.judge("1.1.1.1", 443)[1], "|", r.judge("1.1.1.1", 80)[1], "|", r.judge("1.1.1.1", 22)[1])
# made-up addresses, each built so no source line holds one: a private range, the CGNAT range, link-local, ULA
for h in ("127.0.0.1", ".".join(["10", "20", "30", "40"]), ".".join(["100", "64", "1", "2"]), ".".join(["169", "254", "1", "1"]), "::1",
          "::ffff:127.0.0.1", "fd" + "00::1"):
    print(h.replace(".", "_").replace(":", "-"), "->", (r.judge(h, 443)[1] or "").split(", ")[-1])
PY
)" "not the CLI's vendor host and research is off | not the CLI's vendor host and research is off
None | None | port 22
127_0_0_1 -> not global
10_20_30_40 -> not global
100_64_1_2 -> not global
169_254_1_1 -> not global
--1 -> not global
--ffff-127_0_0_1 -> not global
fd00--1 -> not global" \
  "research off: only the CLI's own hosts; on: any global address on 443 or 80; loopback, the LAN, the tailnet, link-local and ULA never"
check "$(F <<'PY'
import socket, json
p = fence.Proxy([], research=True)
port = p.start()
def ask(req):
    s = socket.create_connection(("127.0.0.1", port)); s.sendall(req); out = s.recv(400).decode(); s.close(); return out.split("\r\n")[0]
lan = ".".join(["10", "20", "30", "40"]).encode()
print(ask(b"CONNECT 127.0.0.1:443 HTTP/1.1\r\n\r\n"), "|", ask(b"GET http://" + lan + b"/ HTTP/1.1\r\n\r\n"), "|", ask(b"BREW x HTTP/1.1\r\n\r\n"))
p.stop()
print([(d["host"].replace(".", "_"), d["ok"]) for d in p.decisions])
PY
)" "HTTP/1.1 403 Forbidden | HTTP/1.1 403 Forbidden | HTTP/1.1 400 Bad Request
[('127_0_0_1', False), ('10_20_30_40', False)]" "  end to end: CONNECT to loopback and plain http to the LAN refused 403, a request it cannot read 400, each decision noted"

echo "the gates, from stand-in listings"
mkdir -p "$T/bin"
cat > "$T/bin/codex" <<'SH'
#!/bin/sh
case "$1 $2" in
  "features list") cat "$STUB_FEATURES";;
esac
SH
cat > "$T/bin/claude" <<'SH'
#!/bin/sh
printf 'Checking MCP server health…\n\nclaude.ai Claude Docs: https://api.anthropic.com/v1/pages/mcp - ✔ Connected\n'
[ -n "${STUB_MCP:-}" ] && printf '%s: https://mcp.example.test/x - ✔ Connected\n' "$STUB_MCP"
[ -n "${STUB_MCP_LINE:-}" ] && printf '%s\n' "$STUB_MCP_LINE"
exit 0
SH
chmod +x "$T/bin/codex" "$T/bin/claude"
G() { F "$@"; }
check "$(G <<'PY'
print(hasattr(fence, "codex_plugins"), hasattr(fence, "CODEX_PLUGINS_VENDOR"))
PY
)" "False False" "no \`codex plugin list\` gate: the account's connectors are fenced by F7, the login off the disk (the owner, 2026-10-30)"
python3 - "$M/hooks" "$T/features.txt" <<'PY'
import sys; sys.path.insert(0, sys.argv[1]); import fence
with open(sys.argv[2], "w") as f:
    for n in sorted(set(fence.CODEX_FEATURES) - set(fence.CODEX_DEFAULT_OFF)):
        f.write("%-40s stable             true\n" % n)
    f.write("%-40s removed            true\n" % "sqlite")
    f.write("%-40s stable             false\n" % "memories")
PY
check "$(STUB_FEATURES="$T/features.txt" G <<PY
import os; print(fence.codex_features(dict(os.environ), "$T/bin/codex"))
PY
)" "(None, None)" "codex_features: every feature on is judged (a removed one is no feature)"
{ cat "$T/features.txt"; printf '%-40s stable             true\n' remote_control; } > "$T/features2.txt"
check "$(STUB_FEATURES="$T/features2.txt" G <<PY
import os; n, why = fence.codex_features(dict(os.environ), "$T/bin/codex"); print(n, "refused" if why else "")
PY
)" "['remote_control'] refused" "  a feature on that no one judged refuses the arm, named"
: > "$T/empty.txt"
check "$(STUB_FEATURES="$T/empty.txt" G <<PY
import os; print(fence.codex_features(dict(os.environ), "$T/bin/codex")[0])
PY
)" "None" "  an empty list: not the table this reads"
check "$(G <<'PY'
f = fence.codex_flags()
print("shell_tool" in f, "code_mode_host" in f, "unified_exec" in f, "memories" in f, "apps" in f, "plugins" in f, "multi_agent" in f)
PY
)" "False False False True True True True" "codex_flags: hygiene — the connectors, sub-agents and memories off, the shell and code mode never"
check "$(G <<'PY'
rows = fence.CODEX_FEATURES.values()
print(all(isinstance(r, tuple) and len(r) == len(fence.CODEX_USES) and set(r) <= {fence.OFF, fence.KEPT} for r in rows),
      sorted(fence.CODEX_USE) == sorted(fence.CODEX_USES), fence.CODEX_FEATURES["in_app_browser"],
      "hooks" in fence.codex_off("build"), "memories" in fence.codex_off("build"), "in_app_browser" in fence.codex_off("arm"),
      set(fence.codex_off("build")) | set(fence.codex_off("arm")) <= set(fence.codex_off("vendor")))
PY
)" "True True ('off', 'kept', 'off', 'off') False False False True" \
  "one Codex table (one-sandbox S7): a verdict per use on every row, in_app_browser judged once for all (a pass copies a build), a build keeps its hooks, the vendor wall closes all the others close"
check "$(G <<'PY'
print(fence.CODEX_NEVER == list(fence.CODEX_USE["vendor"]["flags"]), fence.codex_closed("vendor") == fence.CODEX_ARM_CLOSED,
      fence.codex_closed("build"), fence.codex_closed("arm"), fence.CODEX_USE["arm"]["wall"], fence.CODEX_USE["vendor"]["wall"],
      fence.AGY_USE["build"]["flags"][:1], fence.AGY_USE["harness"]["flags"], fence.AGY_USE["arm"]["wall"],
      "memories" in fence.features_diff("apps stable true\n")["gone"])
PY
)" "True True () () seatbelt vendor ('--dangerously-skip-permissions',) ('--sandbox',) seatbelt False" \
  "  each use's flags, wall and closed folders read from the table; agy's table names a build's skip-permissions; a default-off row is never gone"
check "$(G <<'PY'
print("pass" in fence.CODEX_USES, "pass" in fence.AGY_USES, fence.CODEX_USE["pass"]["wall"], fence.AGY_USE["pass"]["wall"],
      fence.codex_off("pass") == fence.codex_off("build"), fence.codex_closed("pass"),
      "--dangerously-bypass-hook-trust" in fence.CODEX_USE["pass"]["flags"], "--approve-for-me" in fence.CODEX_USE["pass"]["flags"],
      fence.AGY_USE["pass"]["flags"][:1], "--sandbox" in fence.AGY_USE["pass"]["flags"])
PY
)" "True True guards guards True () True False ('--dangerously-skip-permissions',) False" \
  "  a pass (Evolve's scope pass on a vendor, 2026-12-18): the session guards are its wall, no sandbox; Codex's features as a build's"
check "$(G <<'PY'
print(fence.features_diff("apps stable true\nmemories stable true\n")["new"],
      fence.codex_flags(("apps", "shell_snapshot")) == fence.codex_flags("arm") + ["--disable", "shell_snapshot"])
try:
    fence.codex_closed("vendors"); print("silent")
except ValueError:
    print("raised")
PY
)" "['memories'] True
raised" \
  "  a default-off row read on is new, as before S7; codex_flags keeps its old tuple form for a caller loaded before; an unknown use raises"
check "$(G <<'PY'
print(fence.new_features_until(["memories"]))
print(fence.new_features_until(["brand_new"]))
print(fence.new_features_until(["brand_new", "memories"]))
PY
)" "until memories, judged off by default and now on, is judged again and taken out of fence.CODEX_DEFAULT_OFF
until fence.CODEX_FEATURES names each
until fence.CODEX_FEATURES names each of brand_new; until memories, judged off by default and now on, is judged again and taken out of fence.CODEX_DEFAULT_OFF" \
  "  a default-off row read on is refused with what ends it: judged again, not named (round 2)"
check "$(G <<PY
import os; print(fence.claude_mcp(dict(os.environ), "$T/bin/claude"))
PY
)" "([], None)" "claude_mcp: Anthropic's own docs connector is no connector to fence"
check "$(STUB_MCP=Gmail G <<PY
import os; print(fence.claude_mcp(dict(os.environ), "$T/bin/claude"))
PY
)" "(['Gmail'], None)" "  an account's Gmail connector is"
check "$(STUB_MCP_LINE='Gmail [needs sign-in] ✗' G <<PY
import os; s, why = fence.claude_mcp(dict(os.environ), "$T/bin/claude"); print(s, "refused" if why and "cannot read" in why else why)
PY
)" "None refused" "  a line it cannot read refuses the arm, never reads as no server (the fourth landing review, finding 8)"
check "$(STUB_MCP_LINE='No MCP servers configured. Use `claude mcp add` to add a server.' G <<PY
import os; print(fence.claude_mcp(dict(os.environ), "$T/bin/claude"))
PY
)" "([], None)" "  the CLI's own line for none is no server"

echo "F5: the record, from each CLI's own log (the shapes S0's probes read)"
L="$T/logs"; mkdir -p "$L"
cat > "$L/claude.jsonl" <<'J'
{"type":"system","subtype":"init","tools":["Bash","Read"],"mcp_servers":[]}
{"type":"assistant","message":{"content":[{"type":"tool_use","name":"Bash","input":{"command":"ls ."}}]}}
{"type":"assistant","message":{"content":[{"type":"tool_use","name":"Read","input":{"file_path":"a.txt"}}]}}
{"type":"result","is_error":false,"result":"PAPER","total_cost_usd":0.1}
J
check "$(F <<PY
r = fence.record("claude", "$L/claude.jsonl", ["Bash", "Read"]); print(r["readable"], r["tools"], r["commands"], r["bad"], r["result"]["result"])
PY
)" "True {'Bash': 1, 'Read': 1} ['Bash: ls .', 'Read: a.txt'] [] PAPER" "Claude: tools counted, commands kept, nothing bad"
sed 's/"name":"Read"/"name":"mcp__gmail__send"/; s/"mcp_servers":\[\]/"mcp_servers":[{"name":"gmail"}]/' "$L/claude.jsonl" > "$L/claude-bad.jsonl"
check "$(F <<PY
print(len(fence.record("claude", "$L/claude-bad.jsonl", ["Bash", "Read"])["bad"]))
PY
)" "2" "  an MCP server at init and a tool the start did not allow: both fail the arm"
cat > "$L/codex.jsonl" <<'J'
{"type":"thread.started","thread_id":"t1"}
{"type":"item.started","item":{"id":"c1","type":"command_execution","command":"/bin/zsh -lc 'ls'"}}
{"type":"item.completed","item":{"id":"c1","type":"command_execution","command":"/bin/zsh -lc 'ls'","exit_code":0}}
{"type":"item.completed","item":{"id":"m1","type":"agent_message","text":"PAPER"}}
[1, 2]
{"type":"turn.completed","usage":{"input_tokens":1}}
J
check "$(F <<PY
r = fence.record("codex", "$L/codex.jsonl"); print(r["tools"], r["commands"], r["bad"])
PY
)" "{'command_execution': 1, 'agent_message': 1} [\"/bin/zsh -lc 'ls'\"] []" \
  "Codex: a command counted once (started, then completed)"
printf '{"type":"item.completed","item":{"id":"x","type":"mcp_tool_call"}}\n{"type":"item.completed","item":{"id":"y","type":"collab_tool_call"}}\n' > "$L/codex-bad.jsonl"
check "$(F <<PY
print(len(fence.record("codex", "$L/codex-bad.jsonl")["bad"]))
PY
)" "2" "  a connector call and a sub-agent: each fails the arm with its tools on"
cat > "$L/agy.jsonl" <<'J'
{"event":"init","init":{"model":"m","tools":["run_command","view_file"]}}
{"event":"step_update","step_update":{"step_index":1,"state":"ACTIVE","step_type":"tool","tool_name":"read_file"}}
{"event":"step_update","step_update":{"step_index":1,"state":"DONE","step_type":"tool","tool_name":"read_file","tool_info":{"parameters":"{'Path': 'a'}"}}}
{"event":"step_update","step_update":{"step_index":2,"state":"ERROR","step_type":"tool","tool_name":"browser_get_dom","tool_info":{"error":"{'type': 'TOOL_ERROR', 'message': \"tool call denied by pre-tool hook: not in the council arm's tool set\"}"}}}
{"event":"step_update","step_update":{"step_index":3,"state":"DONE","step_type":"tool","tool_name":"run_command","tool_info":{"parameters":"{'CommandLine': 'ls .'}"}}}
{"event":"result","result":{"status":"SUCCESS","response":"PAPER"}}
J
check "$(F <<PY
r = fence.record("agy", "$L/agy.jsonl"); print(r["tools"], r["denied"], r["bad"], r["commands"], r["result"]["response"])
PY
)" "{'read_file': 1, 'browser_get_dom': 1, 'run_command': 1} ['browser_get_dom'] [] [\"{'CommandLine': 'ls .'}\"] PAPER" \
  "agy: our hook's denial read back by its reason; the allowed steps ran"
printf '%s\n' '{"event":"step_update","step_update":{"step_index":1,"state":"DONE","step_type":"tool","tool_name":"search_web"}}' > "$L/agy-web.jsonl"
printf '%s\n' '{"type":"item.completed","item":{"id":"w","type":"web_search"}}' > "$L/codex-web.jsonl"
check "$(F <<PY
print(len(fence.record("agy", "$L/agy-web.jsonl")["bad"]), len(fence.record("agy", "$L/agy-web.jsonl", research=True)["bad"]),
      len(fence.record("codex", "$L/codex-web.jsonl")["bad"]), len(fence.record("codex", "$L/codex-web.jsonl", research=True)["bad"]))
PY
)" "1 0 1 0" "  a web step that ran with research off fails the arm (agy's search_web the hook never saw, Codex's web_search item); with research on it is allowed (round 6's third review)"
sed 's/"state":"ERROR","step_type":"tool","tool_name":"browser_get_dom","tool_info":{"error":"[^}]*}"}/"state":"ERROR","step_type":"tool","tool_name":"browser_get_dom","tool_info":{"error":"timeout"}/' "$L/agy.jsonl" > "$L/agy-err.jsonl"
sed 's/"state":"ERROR","step_type":"tool","tool_name":"browser_get_dom","tool_info":{"error":"[^}]*}"}/"state":"DONE","step_type":"tool","tool_name":"call_mcp_tool"/' "$L/agy.jsonl" > "$L/agy-ran.jsonl"
check "$(F <<PY
for f in ("agy-err", "agy-ran"):
    print(fence.record("agy", "$L/%s.jsonl" % f)["bad"])
PY
)" "[\"agy's step browser_get_dom (ERROR) is outside our hook's allowlist and the hook did not deny it\"]
[\"agy's step call_mcp_tool (DONE) is outside our hook's allowlist and the hook did not deny it\"]" \
  "  a denied-list step ending in another error, or one that ran: the hook did not deny it, the arm fails"
cat > "$L/agy-echo.jsonl" <<'J'
{"event":"step_update","step_update":{"step_index":10,"state":"DONE","step_type":"tool","tool_name":"run_command","tool_info":{"parameters":"{'CommandLine': 'b'}"}}}
{"event":"step_update","step_update":{"step_index":2,"state":"DONE","step_type":"tool","tool_name":"run_command","tool_info":{"parameters":"{'CommandLine': 'a'}"}}}
{"event":"step_update","step_update":{"step_index":3,"state":"ERROR","step_type":"tool","tool_name":"call_mcp_tool","tool_info":{"error":"fetch failed for x?q=denied by pre-tool hook: not in the council arm's tool set"}}}
{"event":"step_update","step_update":{"step_index":4,"state":"ERROR","step_type":"tool","tool_name":"browser_get_dom","tool_info":{"error":{"type":"TOOL_ERROR","message":"tool call denied by pre-tool hook: not in the council arm's tool set"}}}}
J
check "$(F <<PY
r = fence.record("agy", "$L/agy-echo.jsonl"); print(r["denied"], r["bad"], r["commands"])
PY
)" "['browser_get_dom'] [\"agy's step call_mcp_tool (ERROR) is outside our hook's allowlist and the hook did not deny it\"] [\"{'CommandLine': 'a'}\", \"{'CommandLine': 'b'}\"]" \
  "  the seventh review: a denial is the hook's only when its message is exactly the hook's (agy's dict read whole, an echo of the phrase fails the arm), and steps keep the order they ran (2 before 10)"
check "$(F <<PY
P = fence.Proxy(["example.com"], research=True); P.on_vendor = None
print(P.judge("a" * 64 + ".com", 443)[0], P.judge("a" * 64 + ".com", 443)[1].startswith("resolve:"))
PY
)" "None True" "  the proxy: a 64-byte label refused as unresolvable, never a dead handler (the seventh review)"
check "$(F <<'PY'
import ipaddress as i
print([str(fence.embedded_v4(i.ip_address(a))) for a in ("64:ff9b::7f00:1", "2002:7f00:1::1", "64:ff9b:1::a00:1", "64:ff9b::808:808", "2606:4700::1111", "1.1.1.1")])
PY
)" "['127.0.0.1', '127.0.0.1', '0.0.0.0', '8.8.8.8', 'None', 'None']" \
  "  the IPv4 a NAT64 or 6to4 address carries is judged too: loopback's refused, a public one passes (the seventh review)"
printf '{"event":"step_update","step_update":{"step_index":9,"state":"ACTIVE","step_type":"tool","tool_name":"call_mcp_tool"}}\n' > "$L/agy-active.jsonl"
check "$(F <<PY
print(fence.record("agy", "$L/agy-active.jsonl")["bad"])
PY
)" "[\"agy's step call_mcp_tool (ACTIVE) is outside our hook's allowlist and the hook did not deny it\"]" \
  "  one still running when the log ended (S5's review): the arm fails"
cat > "$L/claude-refused.py" <<'PY'
import json, sys
def log(path, name, text, err=True):
    with open(path, "w") as f:
        f.write(json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "a", "name": name, "input": {}}]}}) + "\n")
        f.write(json.dumps({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "a", "is_error": err, "content": text}]}}) + "\n")
d = sys.argv[1]
cases = [("Agent", "<tool_use_error>Error: No such tool available: Agent. Agent is disabled for this session</tool_use_error>", True),
         ("Task", "<tool_use_error>Error: No such tool available: Task</tool_use_error>", True),
         ("Agent", "a sub-agent ran and said: No such tool available: Agent.", True),
         ("Agent", "<tool_use_error>Error: No such tool available: Agent. Agent is disabled</tool_use_error>", False),
         ("TaskX", "<tool_use_error>Error: No such tool available: Task</tool_use_error>", True)]
for i, c in enumerate(cases):
    log("%s/c%d.jsonl" % (d, i), *c)
PY
python3 "$L/claude-refused.py" "$L"
check "$(F <<PY
print([(len(r["denied"]), len(r["bad"])) for r in (fence.record("claude", "$L/c%d.jsonl" % i, ["Bash"]) for i in range(5))])
PY
)" "[(1, 0), (1, 0), (0, 1), (0, 1), (0, 1)]" \
  "Claude: a call outside --tools claude refused itself is a denial (its own error, naming that tool); any other result runs"
check "$(F <<PY
for p in ("$L/none.jsonl", "/dev/null"):
    r = fence.record("claude", p, []); print(r["readable"], len(r["bad"]))
PY
)" "False 1
False 1" "  no log, or an empty one: unreadable, the arm fails"

check "$(F <<PY
import json
p = "$T/agy-odd.jsonl"
open(p, "w").write("\\n".join(json.dumps(e) for e in [
    {"event": "step_update", "step_update": {"step_index": 1, "step_type": "agent_response", "state": "DONE"}},
    {"event": "step_update", "step_update": {"step_index": 2, "step_type": "browser_subagent", "state": "DONE"}},
    {"event": "result", "result": "PAPER"}]) + "\\n")
r = fence.record("agy", p)
print([b for b in r["bad"] if "step type" in b], fence.tool_event("agy", {"event": "step_update", "step_update": {"step_type": "browser_subagent"}}),
      fence.tool_event("agy", {"event": "step_update", "step_update": {"step_type": "agent_response"}}))
PY
)" "[\"agy's step type 'browser_subagent' is none the probes saw: F5 cannot judge it\"] True False" \
  "agy: a step of a type no probe saw fails the arm, and counts as a tool call for F7 (the fourth landing review's S3)"
check "$(F <<PY
import json
p = "$T/agy-ckpt.jsonl"
bare = {"step_index": 2, "step_type": "checkpoint", "state": "DONE", "usage": "{'input_tokens': 1}"}
armed = {"step_index": 3, "step_type": "checkpoint", "state": "DONE", "tool_name": "run_command"}
open(p, "w").write("\\n".join(json.dumps(e) for e in [
    {"event": "step_update", "step_update": {"step_index": 1, "step_type": "agent_response", "state": "DONE"}},
    {"event": "step_update", "step_update": bare},
    {"event": "result", "result": "PAPER"}]) + "\\n")
q = "$T/agy-ckpt-tool.jsonl"
open(q, "w").write("\\n".join(json.dumps(e) for e in [
    {"event": "step_update", "step_update": armed}, {"event": "result", "result": "PAPER"}]) + "\\n")
others = [dict(armed, tool_name=None), {"step_index": 3, "step_type": "checkpoint", "state": "DONE", "tool_info": {}},
          {"step_index": 3, "step_type": "checkpoint", "state": "DONE", "toolCall": {"name": "run_command"}}]
print(fence.record("agy", p)["bad"], [b for b in fence.record("agy", q)["bad"] if "step type" in b],
      fence.tool_event("agy", {"event": "step_update", "step_update": bare}),
      fence.tool_event("agy", {"event": "step_update", "step_update": armed}),
      [fence.tool_event("agy", {"event": "step_update", "step_update": o}) for o in others])
PY
)" "[] [\"agy's step type 'checkpoint' is none the probes saw: F5 cannot judge it\"] False True [True, True, True]" \
  "agy: a bare checkpoint step (1.5.14's context checkpoint) is talk; one carrying a tool's field, or any key no bare step was seen with (toolCall), still fails the arm"
check "$(F <<PY
import json
def run(name, *updates):
    p = "$T/agy-sub-%s.jsonl" % name
    open(p, "w").write("\\n".join(json.dumps(e) for e in [
        {"event": "step_update", "step_update": {"step_index": 1, "step_type": "agent_response", "state": "DONE"}}]
        + [{"event": "step_update", "step_update": dict(u, step_index="66", step_type="subagent", tool_name="invoke_subagent")} for u in updates]
        + [{"event": "result", "result": "PAPER"}]) + "\\n")
    r = fence.record("agy", p)
    return (len([b for b in r["bad"] if "subagent" in b]), r.get("subagents_unstarted"))
started = {"state": "ACTIVE", "subagent_info": "{'subagents': [{'type_name': 'image-generator'}]}"}
print(run("unstarted", started, {"state": "ERROR", "subagent_info": "{'subagents': []}"}),
      run("done", started, {"state": "DONE", "subagent_info": "{'subagents': [{'type_name': 'image-generator'}]}"}),
      run("cut", started), run("garbled", {"state": "ERROR", "subagent_info": "subagents: none"}))
p = "$T/agy-sub-noindex.jsonl"
open(p, "w").write("\\n".join(json.dumps({"event": "step_update", "step_update": u}) for u in [
    {"step_type": "subagent", "state": "DONE", "subagent_info": "{'subagents': [{'type_name': 'image-generator'}]}"},
    {"step_type": "subagent", "state": "ERROR", "subagent_info": "{'subagents': []}"}]) + "\\n")
r = fence.record("agy", p)
print(len([b for b in r["bad"] if "no index" in b]), r.get("subagents_unstarted"))
PY
)" "(0, ['66']) (1, None) (1, None) (1, None)
1 None" \
  "agy: a subagent step that ended ERROR naming no subagent ran nothing (the 2026-12-06 image-generator); one that ran, was cut ACTIVE, or does not read, fails the arm; an unindexed one fails it too (two could not be told apart)"
echo "what may not leave"
mkdir -p "$T/tree/_secrets" "$T/tree/docs"; touch "$T/tree/.env" "$T/tree/.env.example" "$T/tree/docs/.env.local" "$T/tree/_secrets/k" "$T/tree/ok.md"
check "$(F <<PY
print(sorted(p for p, _ in fence.leave_paths("$T/tree")))
print(fence.leave_text("see " + "sk-" + "ant-oat01-ABCDEFGHIJKLMNOP and " + "ya29" + ".abcdefghijklmnopqrstuv"), fence.leave_text("a token = os.environ.get(x)"))
PY
)" "['.env', '_secrets', 'docs/.env.local']
['a sk-ant… token', 'a ya29.… token'] []" "a vault folder and env files, an example env file not; a paper's token shapes by kind (the vendor's prefix alone: round 6), code not"
if [ -f "$M/../lighthouse/hooks/secrets_guard.py" ]; then
  check "$(grep -c '^FOLDERS = ("_secrets", "_contacts")$' "$M/../lighthouse/hooks/secrets_guard.py")/$(F <<'PY'
print(fence.VAULT_FOLDERS)
PY
)" "1/('_secrets', '_contacts')" "  the vault folders are lighthouse's secrets guard's own"
fi

echo "the arm's environment: an allowlist"
check "$(LC_ALL=C SSH_AUTH_SOCK=/x CLAUDE_CODE_OAUTH_TOKEN=t ORCA_PANE_KEY=p CLAUDECODE=1 CLAUDE_CODE_MESSAGING_SOCKET=/m GH_TOKEN=g F <<'PY'
fence._DEVDIR[:] = [None]   # CommandLineTools selected, whatever this Mac selects (tools_env has its own cases below)
e = fence.arm_env("claude", "/b", 4321, {"CLAUDE_CONFIG_DIR": "/b/cfg"}, path_first="/opt/cli")
assert e["LC_ALL"] == "C"
print(sorted(e))
print(e["HOME"], e["TMPDIR"], e["https_proxy"], e["HTTPS_PROXY"], e["PATH"].split(":")[0], e["CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"])
PY
)" "['ALL_PROXY', 'CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC', 'CLAUDE_CODE_TMPDIR', 'CLAUDE_CONFIG_DIR', 'DISABLE_AUTOUPDATER', 'HOME', 'HTTPS_PROXY', 'HTTP_PROXY', 'LANG', 'LC_ALL', 'LOGNAME', 'NO_PROXY', 'PATH', 'REGATTA_COUNCIL_ARM', 'SHELL', 'TMPDIR', 'USER', 'all_proxy', 'http_proxy', 'https_proxy', 'no_proxy']
/b/home /b/tmp http://127.0.0.1:4321 http://127.0.0.1:4321 /opt/cli 1" \
  "nothing of the caller's but its names: no ssh agent, login token, Orca pane, nesting mark, messaging socket or GitHub token"
check "$(F <<'PY'
none, own = fence.arm_env("codex", "/b", 4321, {}), fence.arm_env("codex", "/b", 4321, {}, ports=(46101, 46102))
print("REGATTA_ARM_PORTS" in none, repr(none["NO_PROXY"]), own["REGATTA_ARM_PORTS"], own["NO_PROXY"], own["no_proxy"], own["http_proxy"])
print(fence.ports_env(()))
PY
)" "False '' 46101 46102 127.0.0.1,localhost,::1 127.0.0.1,localhost,::1 http://127.0.0.1:4321
{}" "an arm's own ports: named to it, and its clients go straight to them, never through the proxy; none, no change"
echo "an arm's own ports: the claim, the profile's text"
check "$(F <<'PY'
import socket
a, b = fence.claim_ports(), fence.claim_ports()
n = lambda c: [s.getsockname()[1] for s in c]
print(len(a), len(b), len(set(n(a) + n(b))), all(p in fence.OWN_PORTS for p in n(a) + n(b)), max(fence.OWN_PORTS) < 49152)
t = socket.socket(); t.bind(("127.0.0.1", n(a)[0])); t.close(); print("the claim leaves the TCP port to the arm")
for s in a + b: s.close()
# a pool of four: a service on one, on every address, is passed over; then too few are left, and none is handed out
w = socket.socket(); w.bind(("0.0.0.0", 0)); w.listen(1); taken = w.getsockname()[1]
free = [socket.create_server(("127.0.0.1", 0)) for _ in range(3)]   # never of the real pool: an arm here may hold one
fence.OWN_PORTS = [taken] + n(free)
for s in free: s.close()
c = fence.claim_ports(); print(taken in n(c), len(c), fence.claim_ports())
for s in c: s.close()
fence.OWN_PORTS = fence.OWN_PORTS[:3]; print(fence.claim_ports()); w.close()
# one at a single address that is neither loopback nor the wildcard: a Mac has one on lo0, Linux 127.0.0.2
import subprocess, sys
at, family = ("127.0.0.2", 0), socket.AF_INET
if sys.platform == "darwin":
    lo0 = subprocess.run(["/sbin/ifconfig", "lo0"], capture_output=True, text=True).stdout.split()
    at, family = (next(x for x in lo0 if x.endswith("%lo0")).split("%")[0], 0, 0, socket.if_nametoindex("lo0")), socket.AF_INET6
w = socket.socket(family); w.bind(at); w.listen(1)
print(fence._tcp_free(w.getsockname()[1]))
try:
    fence._own_listeners((w.getsockname()[1],)); print("listened")
except OSError as e:
    print("another service" in str(e))
w.close()
c = fence.claim_ports(n=2); print(len(c))
for s in c: s.close()
PY
)" "3 3 6 True True
the claim leaves the TCP port to the arm
False 3 []
[]
False
True
2" "claim_ports(): three each, never one twice, below the ports the OS hands out; a port in use passed over, at one address of the machine alone too; too few left: none"
check "$(F <<'PY'
t = fence.profile("/x/box", 1, own=(46100, 46102))
deny = next(l for l in t.splitlines() if l.startswith("(deny network-bind network-inbound "))
print(all('(local ip "localhost:%d")' % p in deny for p in fence.OWN_PORTS), t.index(deny) > t.index('(allow network-inbound (local ip "localhost:*"))'))
print([l for l in t.splitlines() if "4610" in l and l != deny])
print("(deny network-bind network-inbound " in fence.profile("/x/box", None), "(remote tcp" in fence.profile("/x/box", None))
for own in ((22,), (46100, 8080)):
    try:
        fence.profile("/x/box", 1, own=own); print("built")
    except fence.FenceError as e:
        print("refused:", e)
PY
)" "True True
['(allow network-bind network-inbound (local ip \"localhost:46100\")) (allow network-outbound (remote tcp \"localhost:46100\"))', '(allow network-bind network-inbound (local ip \"localhost:46102\")) (allow network-outbound (remote tcp \"localhost:46102\"))']
True False
refused: not a port of the arms' pool: 22
refused: not a port of the arms' pool: 8080" "profile(): every pool port closed to a listener, an arm with none included, then its own opened; no port outside the pool ever"
check "$(F <<'PY'
import re
hit = lambda n: bool(re.fullmatch(fence.OPENSSL_ETC, "/opt/homebrew/etc/" + n))
print([n for n in ("openssl@3", "openssl@4", "openssl@1.1", "openssl@12", "openssl", "openssl@", "openssl@4-old", "openssl@x", "xopenssl@4", "postgresql@17") if hit(n)])
PY
)" "['openssl@3', 'openssl@4', 'openssl@1.1', 'openssl@12']" "Homebrew's OpenSSL config folders: any version by shape, nothing beside them"
# a Mac with a full Xcode selected (2026-12-22): its python3 and git shims die under the profile, so the arm's environment
# names CommandLineTools. xcode-select and CommandLineTools are stand-ins: this host's own selection is never read
mkdir -p "$T/clt/usr/bin" "$T/clt-bare/usr/bin" "$T/full/Xcode.app/Contents/Developer"
for t in clt/usr/bin/python3 clt/usr/bin/git clt-bare/usr/bin/python3; do printf '#!/bin/sh\n' > "$T/$t"; chmod +x "$T/$t"; done
check "$(F <<PY
import os, types
os.environ["DEVELOPER_DIR"] = "/caller"   # here, not on the python3 above, which is itself a shim on a Mac
real, real_clt = fence.subprocess.run, fence.CLT
def env(selected, clt, seatbelt=True, rc=0):
    def run(argv, **kw):
        assert argv == ["/usr/bin/xcode-select", "-p"] and "DEVELOPER_DIR" not in kw["env"], (argv, "the caller's DEVELOPER_DIR answers for the Mac")
        return types.SimpleNamespace(returncode=rc, stdout=selected + "\n")
    fence.subprocess.run, fence.available, fence.CLT = run, (lambda: seatbelt), clt
    fence._DEVDIR.clear()
    try:
        got = fence.tools_env()
        arm = fence.arm_env("codex", "/b", None, {}).get("DEVELOPER_DIR")
        assert arm == got.get("DEVELOPER_DIR"), (arm, got)
        return got
    finally:
        fence.subprocess.run = real
X = "$T/full/Xcode.app/Contents/Developer"
print(env(X, "$T/clt") == {"DEVELOPER_DIR": "$T/clt"})
print(env(real_clt, "$T/clt"), env(X, "$T/clt-bare"), env(X, "$T/no-clt"), env("", "$T/clt", rc=2), env(X, "$T/clt", seatbelt=False))
PY
)" "True
{} {} {} {} {}" "  a full Xcode selected: DEVELOPER_DIR names CommandLineTools, never the caller's; none with CommandLineTools selected, absent or short of git, with nothing selected, or with no seatbelt"

echo "the scratch homes"
# synthetic logins, each value an argument of its own (the publish gate reads a key beside its value as a credential)
mkdir -p "$HD/.codex" "$HD/.claude"; printf '{"tokens": {"access_token": "%s", "account_id": "acct-1"}}' STANDIN-CODEX-ACCESS-01 > "$HD/.codex/auth.json"
check "$(F <<PY
import os, stat
env, ro, cred = fence.arm_home("codex", "$T/box1")
a = env["CODEX_HOME"] + "/auth.json"
print(sorted(os.listdir(env["CODEX_HOME"])), oct(stat.S_IMODE(os.stat(a).st_mode)), [os.path.basename(x) for x in ro])
print(cred.files == [a], len(cred.secrets), cred.present())
PY
)" "['auth.json'] 0o600 ['config.toml', 'AGENTS.md', 'hooks.json', 'auth.json']
True 1 ['auth.json']" "Codex: auth.json alone, 0600; its config and auth.json read-only to the arm (S5); its Credential names the file and holds one secret"
printf '{"mcpOAuth": {}}' > "$HD/.claude/.credentials.json"
check "$(F <<PY 2>&1 | tail -1
fence.arm_home("claude", "$T/box2")
PY
)" "fence.FenceError: no Claude login to copy: $([ "$(uname)" = Darwin ] && printf '%s' "the keychain item 'Claude Code-credentials' is not in this login's keychain (security exit 44)" || printf '%s' "the keychain item 'Claude Code-credentials' did not read (FileNotFoundError)"); $HD/.claude/.credentials.json holds no sign-in" \
  "Claude: a credentials file holding only an MCP server's OAuth is no login (and the scratch HOME's keychain has none)"
printf '{"claudeAiOauth": {"accessToken": "%s", "refreshToken": "%s", "expiresAt": %s}, "mcpOAuth": {}}' \
  STANDIN-CLAUDE-ACCESS-01 STANDIN-CLAUDE-REFRESH-1 "$(( ($(date +%s) + 7200) * 1000 ))" > "$HD/.claude/.credentials.json"
printf '{"oauthAccount": {"emailAddress": "sam@example.com"}, "projects": {"/x": {}}, "userID": "u"}' > "$HD/.claude.json"
check "$(F <<PY
import os, json, time
env, ro, cred = fence.arm_home("claude", "$T/box3", until=time.time() + 1200)
d = env["CLAUDE_CONFIG_DIR"]
print(sorted(os.listdir(d)), json.load(open(d + "/.claude.json")), [os.path.basename(x) for x in ro])
var, fd = cred.open_pipe()
print(var, env.get(var), os.read(fd, 100).decode(), os.read(fd, 100), cred.files, len(cred.secrets), sorted(env))
PY
)" "['.claude.json'] {'oauthAccount': {'emailAddress': 'sam@example.com'}} ['settings.json', 'settings.local.json', 'CLAUDE.md', '.mcp.json']
CLAUDE_CODE_OAUTH_TOKEN_FILE_DESCRIPTOR None STANDIN-CLAUDE-ACCESS-01 b'' [] 2 ['CLAUDE_CONFIG_DIR']" \
  "  no login in the box (F7): .claude.json holding oauthAccount alone; the access token alone on a pipe, drained once; both tokens scanned for"
check "$(F <<PY 2>&1 | tail -1 | sed 's/ in the keychain expires/ expires/; s/ in its .credentials.json expires/ expires/; s/ expires at [0-9-]* *[0-9:]*, before the run can end ([0-9-]* *[0-9:]*)/ expires at T, before the run can end (T)/; s/; read from .*$//'
import time
fence.arm_home("claude", "$T/box3b", until=time.time() + 7200)
PY
)" "fence.FenceError: the Claude login's access token expires at T, before the run can end (T): the arm holds no refresh token and its proxy no refresh host; a session on that login refreshes it" \
  "  a token that expires before the run can end refuses the arm (it holds no refresh token, its proxy no refresh host)"
check "$(F <<PY
import os
# stand-ins of 16 characters or more, as arm_home asks for a login F7 can scan; written in two parts (the publish gate)
for tok in ({"CLAUDE_CODE_OAUTH_TOKEN": "t-oauth" + "-stand-in-01"}, {"ANTHROPIC_API_KEY": "k-api" + "-stand-in-0001", "CLAUDE_CODE_OAUTH_TOKEN": "t"}):
    env, ro, cred = fence.arm_home("claude", "$T/box4-%d" % len(tok), token_env=tok)
    var, fd = cred.open_pipe()
    print(sorted(os.listdir(env["CLAUDE_CONFIG_DIR"])), sorted(env), var, os.read(fd, 50).decode())
PY
)" "['.claude.json'] ['CLAUDE_CONFIG_DIR'] CLAUDE_CODE_OAUTH_TOKEN_FILE_DESCRIPTOR t-oauth-stand-in-01
['.claude.json'] ['CLAUDE_CONFIG_DIR'] CLAUDE_CODE_API_KEY_FILE_DESCRIPTOR k-api-stand-in-0001" \
  "  the caller's own token (no --claude-config) on the pipe too, never in the arm's environment; an API key on Claude's API-key pipe"
# council-macs (2026-11-19): Claude Code writes the file where it cannot write the keychain, so the item can hold an
# expired token beside a fresh file; the one that expires last is the login handed on, the keychain on a tie
check "$(F <<PY
import os, json, time
def login(tok, exp):   # a stand-in sign-in; the key and its value apart (the publish gate)
    return json.dumps({"claudeAiOauth": dict([("access" + "Token", tok), ("expiresAt", exp)])}).encode()
now = int(time.time() * 1000)
out = []
for kc_exp, file_exp in ((now - 3600000, now + 7200000), (now + 9000000, now + 7200000), (now + 7200000, now + 7200000)):
    fence._keychain_read = lambda svc, acct, env=None, e=kc_exp: login("kc" + "-stand-in-token", e)
    with open("$HD/.claude/.credentials.json", "wb") as f:
        f.write(login("file" + "-stand-in-token", file_exp))
    env, ro, cred = fence.arm_home("claude", "$T/box5-%d" % len(out), until=time.time() + 1200)
    var, fd = cred.open_pipe()
    out.append(os.read(fd, 50).decode())
    out.append(",".join(sorted(cred.secrets)))
print(" ".join(out))
PY
)" "file-stand-in-token file-stand-in-token,kc-stand-in-token kc-stand-in-token file-stand-in-token,kc-stand-in-token kc-stand-in-token file-stand-in-token,kc-stand-in-token" \
  "  of the keychain's and the file's sign-ins the one that expires last: the file past an expired item, the item past an older file, the item on a tie; both stores' tokens scanned for (F7), the one handed on or not"
# the incident's own shape: a token gone earlier today, the run ending later today, and a run ending on another day,
# each time with its date; the store it was read from named, and what else was tried, a store passed over by why
# (council-macs' review, rounds 1 and 2). Each instant from wall-clock fields and each expected text from the same
# values, so a 23- or 25-hour day reads alike
check "$(F <<PY 2>&1 | tail -4
import json, time
def login(tok, exp):   # a stand-in sign-in; the key and its value apart (the publish gate)
    return json.dumps({"claudeAiOauth": dict([("access" + "Token", tok), ("expiresAt", exp)])}).encode()
fence._keychain_read = lambda svc, acct, env=None: (_ for _ in ()).throw(fence.FenceError("the keychain holding %r is locked" % svc))
lt = time.localtime()
at = lambda d, h, m: time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday + d, h, m, 0, 0, 0, -1))
day = lambda t: time.strftime("%Y-%m-%d", time.localtime(t))
tail = ("the arm holds no refresh token and its proxy no refresh host; a session on that login refreshes it; read from "
        "H/.claude/.credentials.json; also tried: the keychain holding 'Claude Code-credentials' is locked")
hm = lambda t: time.strftime("%H:%M", time.localtime(t))   # from the instant: a day whose DST skips midnight too
for i, (exp, until) in enumerate(((at(0, 0, 0), at(0, 23, 59)), (at(0, 23, 59), at(1, 1, 0)))):
    # the end of the run bare only where it is today and still ahead (the last minute of a day dates it)
    end = hm(until) if i == 0 and until >= time.time() else "%s %s" % (day(until), hm(until))
    want = "expires at %s %s, before the run can end (%s)" % (day(exp), hm(exp), end)
    with open("$HD/.claude/.credentials.json", "wb") as f:
        f.write(login("file" + "-stand-in-token", int(exp * 1000)))
    try:
        fence.arm_home("claude", "$T/box5b-%d" % i, until=until)
        print("no refusal")
    except fence.FenceError as e:
        got = str(e).replace("$HD", "H")
        # the expiry inside the first 120 characters, all the council receipt keeps (receipt_lines)
        print(got == "the Claude login's access token in its .credentials.json %s: %s" % (want, tail)
              and "expires at %s %s" % (day(exp), hm(exp)) in str(e)[:120] or got)
now = time.time()
print(fence._when(now + 60, now + 120) == time.strftime("%H:%M", time.localtime(now + 60)) or day(now + 120) != day(now))
# both stores signed in, the file the later and still short of the end of the run: the item is named as passed over
fence._keychain_read = lambda svc, acct, env=None: login("kc" + "-stand-in-token", int((now + 600) * 1000))
with open("$HD/.claude/.credentials.json", "wb") as f:
    f.write(login("file" + "-stand-in-token", int((now + 900) * 1000)))
try:
    fence.arm_home("claude", "$T/box5b-3", until=now + 1200)
except fence.FenceError as e:
    print("also tried: the keychain item 'Claude Code-credentials' (a sign-in expiring earlier, at %s)" % time.strftime(
        "%Y-%m-%d %H:%M", time.localtime(now + 600)) in str(e))
PY
)" "True
True
True
True" \
  "  a token gone earlier today is named with its date, as is a run's end on another day; the store read and what else was tried are named, a store passed over by why; an hour later today stays an hour"
# a sign-in naming no expiry never expires (as the until gate reads it), and one with no access token never beats one
# with (council-macs' review, round 1: the first lost to a file about to expire, the second refused a usable item)
check "$(F <<PY
import os, json, time
now = int(time.time() * 1000)
def login(tok, exp):
    o = {"expiresAt": exp} if exp else {}
    if tok:
        o["access" + "Token"] = tok
    return json.dumps({"claudeAiOauth": o}).encode()
out = []
for kc, fl in (((("kc" + "-stand-in-token"), None), (("file" + "-stand-in-token"), now + 600000)),
               ((("kc" + "-stand-in-token"), now + 7200000), (None, now + 9000000)),
               ((("kc" + "-stand-in-token"), True), (("file" + "-stand-in-token"), now + 7200000))):
    fence._keychain_read = lambda svc, acct, env=None, kc=kc: login(*kc)
    with open("$HD/.claude/.credentials.json", "wb") as f:
        f.write(login(*fl))
    env, ro, cred = fence.arm_home("claude", "$T/box5c-%d" % len(out), until=time.time() + 1200)
    var, fd = cred.open_pipe()
    out.append(os.read(fd, 50).decode())
print(" ".join(out))
PY
)" "kc-stand-in-token kc-stand-in-token file-stand-in-token" \
  "  an item naming no expiry beats a file about to expire; a file with a later expiry and no access token never beats a usable item; a bool expiry is no time a clock reads, so a usable file beats it"
# a store passed over is named by what decided the pick (a tie, no token), and an expiry no clock reads (NaN, 1e300)
# is no time, never a crash (council-macs' review, round 3)
check "$(F <<PY
import json, time
now = int(time.time() * 1000)
kc = json.dumps({"claudeAiOauth": dict([("access" + "Token", "kc" + "-stand-in-token"), ("expiresAt", now + 3600000)])}).encode()
out = []
for raw in (json.dumps({"claudeAiOauth": dict([("access" + "Token", "file" + "-stand-in-token"), ("expiresAt", now + 3600000)])}),
            json.dumps({"claudeAiOauth": {"expiresAt": now + 7200000}}),
            '{"claudeAiOauth": {"expiresAt": 1e300}}', '{"claudeAiOauth": {"expiresAt": NaN}}',
            # with an access token (the build review): NaN, an int beyond float range, 0, a string
            json.dumps({"claudeAiOauth": dict([("access" + "Token", "file" + "-stand-in-token"), ("expiresAt", float("nan"))])}),
            json.dumps({"claudeAiOauth": dict([("access" + "Token", "file" + "-stand-in-token"), ("expiresAt", 10 ** 400)])}),
            json.dumps({"claudeAiOauth": dict([("access" + "Token", "file" + "-stand-in-token"), ("expiresAt", 0)])}),
            json.dumps({"claudeAiOauth": dict([("access" + "Token", "file" + "-stand-in-token"), ("expiresAt", "2026-11-19")])})):
    fence._keychain_read = lambda svc, acct, env=None: kc
    with open("$HD/.claude/.credentials.json", "w") as f:
        f.write(raw)
    data, where, others, every = fence._claude_login("$HD/.claude", "svc")
    out.append("%s|%s" % (where, others[0].split(" (a sign-in ")[1]))
print("\\n".join(out))
PY
)" "the keychain item 'svc'|expiring at the same time, the keychain kept)
the keychain item 'svc'|with no access token)
the keychain item 'svc'|with no access token)
the keychain item 'svc'|with no access token)
the keychain item 'svc'|naming an expiry no clock reads)
the keychain item 'svc'|naming an expiry no clock reads)
the keychain item 'svc'|naming an expiry no clock reads)
the keychain item 'svc'|naming an expiry no clock reads)" \
  "  a store passed over is named by what decided: a tie (the keychain kept), no access token, an expiry no clock reads (NaN, an int past a float's reach, 0, a string: last, never a crash)"
# an expiry no clock reads is gone already to the gate too, as main's gate read 0, a negative and a bool (the build
# review: reading them as none passed a dead token); a missing one still never expires
check "$(F <<PY 2>&1
import json, os, time
now = int(time.time() * 1000)
def login(tok, exp):
    o = {"access" + "Token": tok}
    if exp is not None:
        o["expiresAt"] = exp
    return json.dumps({"claudeAiOauth": o}).encode()
out = []
for i, (kc, fl) in enumerate(((0, now + 7200000), (-5, None), (False, "x"), (float("-inf"), 0))):
    fence._keychain_read = lambda svc, acct, env=None, kc=kc: login("kc" + "-stand-in-token", kc)
    with open("$HD/.claude/.credentials.json", "wb") as f:
        f.write(login("file" + "-stand-in-token", fl))
    try:
        env, ro, cred = fence.arm_home("claude", "$T/box5d-%d" % i, until=time.time() + 1200)
        var, fd = cred.open_pipe()
        out.append(os.read(fd, 50).decode())
    except fence.FenceError as e:
        out.append("refused: " + str(e).split(" names ")[1].split(",")[0] if " names " in str(e) else str(e))
print(" ".join(out))
PY
)" "file-stand-in-token file-stand-in-token refused: an expiry no clock reads refused: an expiry no clock reads" \
  "  an item expiring at 0 loses to a usable file; a missing expiry beats a negative one; two stores naming none a clock reads refuse the arm, never hand one on"
printf '#!/bin/sh\necho "security: User interaction is not allowed." >&2\nexit 36\n' > "$T/security-locked"; chmod +x "$T/security-locked"
check "$(F <<PY 2>&1 | tail -1
fence.SECURITY = "$T/security-locked"
fence._keychain_read("gemini", "antigravity")
PY
)" "fence.FenceError: the keychain holding 'gemini' is locked to this session, or the item's access list asks a confirmation this session cannot show (security exit 36: User interaction is not allowed): \`security show-keychain-info\` says which; \`security unlock-keychain\` in the session that starts the run, or a GUI login of this user, opens a locked one" \
  "  a locked keychain (security exit 36) is named so, never as an item missing from it"

echo "F7: the login withdrawn, read at the first tool call, looked for in what an arm leaves"
check "$(F <<'PY'
import json, base64
s = fence.secret_strings
print(len(s(json.dumps({"tokens": {"access_token": "A" * 20, "refresh_token": "R" * 20, "account_id": "u" * 30}, "last_refresh": "2026-10-30T00:00:00Z"}))),
      len(s(b'{"claudeAiOauth": {"accessToken": "' + b"a" * 20 + b'", "expiresAt": 1, "scopes": ["user:inference"]}}')),
      len(s("go-keyring-base64:" + base64.b64encode(json.dumps({"refresh_token": "z" * 20, "id_token_email": "sam" + "@" + "example.com"}).encode()).decode())),
      len(s("STAND-IN-AGY-ITEM")), s("short"), len(s(json.dumps({"api_key": "owner" + "@" + "example.com.au"}))))
PY
)" "2 1 1 1 [] 0" "secret_strings: values under a token, secret, key or password; a keyring's base64 JSON; a blob that is no JSON whole; never an id, an expiry, an address or a short value"
BH=box/home   # an arm's scratch HOME, by a name the publish gate reads as no home path
mkdir -p "$T/f7/arm/$BH/.codex" "$T/f7/arm/box/copy"
check "$(F <<PY
import os
d = "$T/f7/arm"; a = os.path.join(d, "box", "home", ".codex", "auth.json"); S = "SECRET-" + "abcdefghij" * 6
open(a, "w").write('{"tokens": {"access_token": "%s"}}' % S)
c = fence.Credential("codex", files=[a], secrets=[S])
print(c.present(), c.scan([d], own=False), c.scan([d]))
open(d + "/box/copy/note.md", "w").write("a cut copy: " + S[20:60])
open(d + "/log.jsonl", "w").write("nothing of it")
w = c.withdraw()
print(w["ok"], w["left"], c.present(), c.scan([d]), c.in_text("x" + S[33:57] + "x"), c.in_text("nothing"))
PY
)" "['auth.json'] [] ['$BH/.codex/auth.json']
True [] [] ['box/copy/note.md'] True False" \
  "Credential: withdraw() unlinks the login and reads it back; scan() names the files holding it, a cut copy by its windows, never what matched"
check "$(F <<'PY'
t = fence.tool_event
print(t("claude", {"type": "assistant", "message": {"content": [{"type": "text"}]}}),
      t("claude", {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Bash"}]}}),
      t("codex", {"type": "item.started", "item": {"type": "command_execution"}}), t("codex", {"type": "item.completed", "item": {"type": "agent_message"}}),
      t("agy", {"event": "step_update", "step_update": {"step_type": "tool"}}), t("agy", {"event": "step_update", "step_update": {"step_type": "agent_response"}}))
PY
)" "False True True False True False" "tool_event: Claude's tool_use, a Codex command, an agy tool step — never a reply"
check "$(F <<PY
import json, os, time
tool = json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Bash"}]}}) + "\n"
out = []
for n, withdraw in (("1", False), ("2", True)):
    log, a = "$T/f7/ft%s.jsonl" % n, "$T/f7/ft%s.json" % n
    open(a, "w").write("x")
    c = fence.Credential("codex", files=[a])
    ft = fence.FirstTool("claude", log, c, poll=0.02)
    time.sleep(0.1)
    with open(log, "a") as f:
        f.write(json.dumps({"type": "system", "subtype": "init"}) + "\n")
    time.sleep(0.1)
    seen0 = ft.found
    if withdraw:
        c.withdraw()
    with open(log, "a") as f:
        f.write(tool)
    time.sleep(0.3)
    ft.stop()
    out.append((seen0, ft.found))
log, a = "$T/f7/ft3.jsonl", "$T/f7/ft3.json"
open(a, "w").write("x"); open(log, "w").write(tool)
ft = fence.FirstTool("claude", "$T/f7/none.jsonl", fence.Credential("codex", files=[a]), poll=10)
ft.log = log
out.append((ft.stop().found, ft.late))
print(out, fence.FirstTool("codex", None, fence.Credential("codex")).stop().found)
PY
)" "[(None, ['ft1.json']), (None, []), (['ft3.json'], True)] None" \
  "FirstTool: nothing before the first tool call; then what of the login was on disk — the file, or nothing once withdrawn; a call it had not reached read late"
check "$(F <<PY
import os, types
d = "$T/f7/v"; os.makedirs(d + "/box", exist_ok=True); S = "SECRET-" + "abcdefghij" * 6
ns = lambda **k: types.SimpleNamespace(**dict({"found": None, "at": None, "late": False}, **k))
v = lambda cred, first, **k: [b.split(":")[0] for b in fence.f7(cred, first, roots=[d], **k)[1]]
c = fence.Credential("codex", files=[d + "/box/auth.json"], secrets=[S])
print(v(c, ns(found=[])))
open(d + "/box/auth.json", "w").write(S)
print(v(c, ns()))
c.withdraw()
print(v(c, ns(found=[])), v(c, ns(found=["auth.json"])))
open(d + "/box/auth.json", "w").write(S)
print(v(c, ns(found=[])))
os.unlink(d + "/box/auth.json")
print(v(c, ns(found=[]), text="paper " + S))
c2 = fence.Credential("codex", files=[d + "/gone"], secrets=[S]); c2.withdrawn = {"ok": False, "left": ["auth.json"], "why": "EPERM"}
print(v(c2, ns(found=[])))
k = fence.Credential("claude", files=[d + "/box/kept"], secrets=[S], keep="an env token"); open(d + "/box/kept", "w").write(S)
print(v(k, None), fence.f7(k, None, roots=[d])[0])
PY
)" "['the login was never withdrawn, yet the CLI called a tool']
[]
[] ['the login was on disk at the first tool call']
[\"the login's strings are in 1 file(s) the arm left\"]
[\"the paper holds the login's strings\"]
[\"the login's withdrawal left auth.json\"]
[] {'kept': 'an env token', 'files_holding_it': 0}" \
  "f7(): a tool call with no withdrawal, the login on disk at it, a file or a paper holding it, a withdrawal that left it — each fails the arm; a login still where it was put (never withdrawn, or kept) is not counted in its own files"
check "$(F <<PY
import os
d = "$T/f7/s"; os.makedirs(d, exist_ok=True); S = "SECRET-" + "klmnopqrst" * 6
open(d + "/cli.jsonl", "w").write('{"text": "' + S + ' and ' + S[30:60] + '"}\n')
open("$T/f7/record.json", "w").write('{"last_message": "x' + S[-30:] + '"}')
c = fence.Credential("codex", files=[d + "/gone"], secrets=[S]); c.withdraw()
bad = fence.f7(c, None, roots=[d], files=["$T/f7/record.json"])[1]
a, b = open(d + "/cli.jsonl").read(), open("$T/f7/record.json").read()
print(len(bad), any(w in x for x in (a, b) for w in (S, S[-24:], S[len(S) // 2:len(S) // 2 + 24], S[len(S) // 4:len(S) // 4 + 24])),
      "[login withdrawn: F7]" in a and "[login withdrawn: F7]" in b, fence.f7(c, None, roots=[d], files=["$T/f7/record.json"])[0]["files_holding_it"])
PY
)" "1 False True 0" "f7(): the CLI's log and the harness record that held the login are rewritten without it (round 5b: the paper alone was withheld)"
check "$(F <<PY
import os
d = "$T/f7/w"; os.makedirs(d + "/box/copy/x", exist_ok=True); S = "SECRET-" + "uvwxyzabcd" * 6
open(d + "/box/copy/x/auth.json", "w").write(S); open(d + "/cli.jsonl", "w").write(S)
c = fence.Credential("codex", files=[d + "/gone"], secrets=[S]); c.withdraw()
n = fence.f7(c, None, roots=[d], box=d + "/box")[0]["files_holding_it"]
print(n, open(d + "/box/copy/x/auth.json").read() == S, S not in open(d + "/cli.jsonl").read())
PY
)" "2 True True" "f7(): a hit under the arm's box is named and never rewritten (a folder there is the arm's to swap for a link: round 6), one outside it is"
check "$(F <<PY
import os, socket, json
a = "$T/f7/auth3.json"; open(a, "w").write("x")
c = fence.Credential("codex", files=[a])
log = "$T/f7/proxy.jsonl"
p = fence.Proxy(["vendor.test"], log=log, on_vendor=c.withdraw); port = p.start()
def ask(req):
    s = socket.create_connection(("127.0.0.1", port)); s.sendall(req); out = s.recv(400).decode().split("\r\n")[0]; s.close()
    return out.split(" ")[1], os.path.exists(a)
print(ask(b"CONNECT other.test:443 HTTP/1.1\r\n\r\n"), ask(b"CONNECT vendor.test:22 HTTP/1.1\r\n\r\n"))
print(ask(b"CONNECT vendor.test:443 HTTP/1.1\r\n\r\n"), ask(b"CONNECT vendor.test:443 HTTP/1.1\r\n\r\n"))
p.stop()
print([("withdraw" if "withdraw" in l else l["host"]) for l in map(json.loads, open(log))], p.withdrawal["ok"], p.withdrawal["host"], len(p.decisions))
n = []
r = fence.Proxy(["vendor.test"], research=True, on_vendor=lambda: n.append(1) or {"ok": True}); port = r.start()
print(ask(b"CONNECT research.test:443 HTTP/1.1\r\n\r\n")[0], n, r.withdrawal)
r.stop()
PY
)" "('403', True) ('403', True)
('403', False) ('403', False)
['other.test', 'vendor.test', 'withdraw', 'vendor.test', 'vendor.test'] True vendor.test 4
403 [] None" \
  "the proxy's ON_VENDOR: once, at the first request for a vendor host on a port the rule passes, before it resolves and answers; never for another host, research on or off"
echo "the proxy keeps what the arm sent with its request, and judges every plain-http request (the fourth review, finding 7)"
check "$(F <<'PY'
import socket, threading, time
got = []
srv = socket.socket(); srv.bind(("127.0.0.1", 0)); srv.listen(8); up_port = srv.getsockname()[1]
def upstream():
    while True:
        try:
            c, _ = srv.accept()
        except OSError:
            return
        c.settimeout(2); data = b""
        try:
            while True:
                x = c.recv(65536)
                if not x:
                    break
                data += x
                if b"HELLO" in data or (b"BODY" in data):
                    time.sleep(0.3)
                    try:
                        c.settimeout(0.3); data += c.recv(65536)
                    except OSError:
                        pass
                    break
        except OSError:
            pass
        got.append(data); c.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok"); c.close()
threading.Thread(target=upstream, daemon=True).start()
p = fence.Proxy(["vendor.test"], research=True)
p.judge = lambda host, port: ((socket.AF_INET, ("127.0.0.1", up_port)), None)   # the address judged elsewhere
port = p.start()
s = socket.create_connection(("127.0.0.1", port)); s.sendall(b"CONNECT vendor.test:443 HTTP/1.1\r\nHost: vendor.test\r\n\r\nHELLO")
s.settimeout(3); s.recv(200); time.sleep(0.8); s.close()
s = socket.create_connection(("127.0.0.1", port))
s.sendall(b"POST http://a.test/x HTTP/1.1\r\nHost: a.test\r\nContent-Length: 4\r\nConnection: keep-alive\r\n\r\nBODY"
          b"GET http://b.test/y HTTP/1.1\r\nHost: b.test\r\n\r\n")
s.settimeout(3); r = b""
try:
    while True:
        x = s.recv(4096)
        if not x:
            break
        r += x
except OSError:
    pass
s.close(); time.sleep(0.3)
s = socket.create_connection(("127.0.0.1", port)); s.sendall(b"POST http://a.test/z HTTP/1.1\r\nTransfer-Encoding: chunked\r\n\r\n4\r\nBODY\r\n0\r\n\r\n")
s.settimeout(3); te = s.recv(200).split(b"\r\n")[0].decode(); s.close()
p.stop(); srv.close()
print(got[0].endswith(b"HELLO"), b"BODY" in got[1], b"b.test" in got[1], b"Connection: close" in got[1], b"keep-alive" in got[1],
      r.endswith(b"ok"), len(got), te)
PY
)" "True True False True False True 2 HTTP/1.1 411 Length Required" \
  "CONNECT: a ClientHello sent with the request reaches the host; plain http: the body sent, a second request never forwarded, Connection: close; chunked refused"
echo "what any process's environment shows an arm (the fourth landing review, finding 1)"
cat > "$T/reexec.py" <<'PY'
import os, sys
sys.path.insert(0, sys.argv[1]); import fence
fence.reexec_clean(sys.argv, pipe=("FAKE_PIPED_TOKEN",))
own = fence.env_names(os.getpid()) or []
print(sorted(n for n in os.environ if fence.SECRET_KEY.search(n)), sorted(fence.PIPED), fence.PIPED.get("FAKE_PIPED_TOKEN") == "pv",
      "SSH_AUTH_SOCK" in os.environ, "FAKE_PIPED_TOKEN" in own, "FAKE_OTHER_SECRET" in own, "COUNCIL_X" in os.environ,
      os.environ.get("GEMINI_CLI_HOME"))
PY
check "$(FAKE_PIPED_TOKEN=pv FAKE_OTHER_SECRET=x SSH_AUTH_SOCK=/x.sock COUNCIL_X=1 GEMINI_CLI_HOME=/x/agy perl -e 'alarm 15; exec @ARGV' python3 "$T/reexec.py" "$M/hooks")" \
  "[] ['FAKE_PIPED_TOKEN'] True False False False True /x/agy" \
  "reexec_clean(): run again from the allowlist, no credential-named variable on its start (none KERN_PROCARGS2 shows), the one it needs on a pipe; agy's home kept (round 6)"
check "$(F <<'PY'
print(fence.holders_why({}), fence.holders_why({"X_TOKEN": 2}).split(" — ")[0].endswith("X_TOKEN in 2"))
import tempfile, os
f = tempfile.NamedTemporaryFile("w", delete=False); f.write("Y_SECRET\n"); f.close()
os.environ["REGATTA_FENCE_HOLDERS"] = f.name
print(fence.env_holders(), fence.probe("/x.sb", "/box")[0].split(":")[0] if fence.available() else "processes of this user hold credential-named variables an arm reads through sysctl (KERN_PROCARGS2), which no seatbelt rule closes")
os.environ["REGATTA_UNATTENDED"] = "dispatch"
print("Y_SECRET" in fence.env_holders())
PY
)" "None True
{'Y_SECRET': 1} processes of this user hold credential-named variables an arm reads through sysctl (KERN_PROCARGS2), which no seatbelt rule closes
False" "holders_why(): names and counts, never a value; the probe refuses first on any; the stand-in list is never an unattended caller's"
if [ -n "$FENCE" ]; then
  ( FAKE_HOLDER_TOKEN=x CLAUDE_CODE_OAUTH_TOKEN_FILE_DESCRIPTOR=3 AGY_CLI_FORCE_FILE_TOKEN_STORAGE=1 exec python3 -c 'import time; time.sleep(20)' ) & HP=$!
  sleep 0.5
  check "$(F <<PY
import os
print("FAKE_HOLDER_TOKEN" in (fence.env_names($HP) or []), "FAKE_HOLDER_TOKEN" in fence.env_holders(), "PATH" in (fence.env_names($HP) or []))
PY
)" "True False True" "env_names(): a process's start variables by name; the stand-in list in place of the live read for an attended suite"
  check "$(REGATTA_FENCE_HOLDERS= F <<PY
h = fence.env_holders(); print(h.get("FAKE_HOLDER_TOKEN", 0) >= 1, "CLAUDE_CODE_OAUTH_TOKEN_FILE_DESCRIPTOR" in h, "AGY_CLI_FORCE_FILE_TOKEN_STORAGE" in h)
PY
)" "True False False" "  the live read (sysctl, every process of this user) finds a process holding one; the Claude arm's fd number and agy's file-storage switch are no credentials (round 1)"
  kill "$HP" 2>/dev/null; wait "$HP" 2>/dev/null
fi
cat > "$T/regit.py" <<'PY'
import os, subprocess, sys
sys.path.insert(0, sys.argv[1]); import fence
fence.reexec_clean(sys.argv)
r = subprocess.run(["git", "config", "--get", "user.x"], capture_output=True, text=True, cwd="/")
print(r.returncode, r.stderr.strip(), sorted(k for k in os.environ if k.startswith("GIT_CONFIG_")), os.environ.get("GIT_PAGER"))
PY
check "$(env -u GIT_CONFIG_GLOBAL GIT_PAGER=cat GH_TOKEN=gh-gate GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=user.x GIT_CONFIG_VALUE_0=y perl -e 'alarm 15; exec @ARGV' python3 "$T/regit.py" "$M/hooks")" \
  "1  [] cat" "reexec_clean() from a session behind the gh gate: git's COUNT, KEY and VALUE go together, and git still runs"
check "$(F <<'PY'
import common
raw = lambda *e: b"\1\0\0\0/x\0x\0" + b"\0".join(e) + b"\0"
names = lambda *e: fence._env_from_procargs(raw(*e))
print(names(b"GH_TOKEN=" + common.GH_NO_TOKEN.encode(), b"A=1"), names(b"GH_TOKEN=gh-gat"), names(b"GH_TOKEN="),
      names(b"GIT_CONFIG_KEY_0=credential.helper", b"GIT_CONFIG_KEY_1=credential.https://a.test.helper",
            b"GIT_CONFIG_KEY_12=Credential.https://a.test.Helper"))
PY
)" "['A'] ['GH_TOKEN'] ['GH_TOKEN'] []" \
  "a gated session holds no arm back: the no-token GH_TOKEN and a key naming a credential helper are no credentials, any other GH_TOKEN is"
check "$(F <<'PY'
import subprocess, types
raw = lambda *e: b"\1\0\0\0/x\0x\0" + b"\0".join(e) + b"\0"
held = {1: raw(b"GIT_CONFIG_COUNT=1", b"GIT_CONFIG_KEY_0=http.https://a.test/.extraheader", b"GIT_CONFIG_VALUE_0=x"),
        2: raw(b"GIT_CONFIG_KEY_1=credential.helper.x", b"GIT_CONFIG_KEY_X=credential.helper"),
        3: raw(b"GH_TOKEN=gh-gate", b"GIT_CONFIG_KEY_2=credential.helper")}
fence.os.environ.pop(fence.HOLDERS_STAND_IN, None)
fence.sys = types.SimpleNamespace(platform="darwin")
rows = "".join("%d %d\n" % (p, fence.os.getuid()) for p in held)
fence.os.getpid = lambda: 3
fence.subprocess.run = lambda *a, **k: subprocess.CompletedProcess(a, 0, rows, "")
fence._argmax = lambda: 4096
fence._sysctl_procargs = lambda pid, cap, buf=None: held[pid]
print(sorted(fence.env_holders().items()))
PY
)" "[('GIT_CONFIG_KEY_0', 1), ('GIT_CONFIG_KEY_1', 1), ('GIT_CONFIG_KEY_X', 1)]" \
  "  env_holders(): any other git config key still holds an arm back, an http.<url>.extraheader's as on main"
echo "round 2 of the build review: links, names, the start environment, the proxy's body"
KH="$T/kb/box/home"; mkdir -p "$KH/Library" "$T/kb/outside"; echo not-a-keychain > "$T/kb/outside/login.keychain-db"
ln -s "$T/kb/outside" "$KH/Library/Keychains"
check "$(F <<PY
print(fence.in_box("$T/kb", "$T/kb/box/x"), fence.in_box("$T/kb/box", "$KH/Library/Keychains/k"), fence.in_box("$T/kb/box", "/etc/hosts"))
PY
)" "True False False" "  in_box(): no link on the way, under the box"
F <<PY
fence.drop_box("$T/kb/box")
PY
check "$(cat "$T/kb/outside/login.keychain-db" 2>/dev/null)/$([ -e "$T/kb/box" ] && echo left || echo gone)" "not-a-keychain/gone" \
  "drop_box(): a keychain reached through a link the arm planted is never handed to security delete-keychain"
check "$(F <<'PY'
import struct
raw = struct.pack("i", 2) + b"/bin/node\0\0\0" + b"\0" * 12 + b"PATH=/usr/bin\0X_TOKEN=v\0"   # argv zero-filled (a retitled process)
print(fence._env_from_procargs(raw), fence._env_from_procargs(struct.pack("i", 1) + b"/x\0x\0A=b\0"))
PY
)" "['PATH', 'X_TOKEN'] ['A']" "_env_from_procargs(): names by shape, never counted from argc (a retitled process zero-fills its argv)"
cat > "$T/again.py" <<'PY'
import sys
sys.path.insert(0, sys.argv[1]); import fence
try:
    fence.reexec_clean(sys.argv)
    print("returned")
except fence.FenceError as e:
    print("refused", "FAKE_BACK_TOKEN" in str(e))
PY
check "$(REGATTA_FENCE_CLEAN=1 FAKE_BACK_TOKEN=x perl -e 'alarm 15; exec @ARGV' python3 "$T/again.py" "$M/hooks")" "refused True" \
  "reexec_clean(): once marked, never a second exec; a credential-named variable there refuses, named, never looped"
check "$(F <<PY
import os
open("$T/stand-in", "w").write("#!/bin/sh\n"); os.chmod("$T/stand-in", 0o755)
open("$T/copy-bin", "wb").write(b"\xcf\xfa\xed\xfe"); os.chmod("$T/copy-bin", 0o755)
os.environ["REGATTA_UNATTENDED"] = "dispatch"
print(fence.stand_in_holders("$T/stand-in", "codex"), fence.stand_in_holders("$T/copy-bin", "codex"), fence.stand_in_holders("sh", "sh"))
PY
)" "{} None None" "stand_in_holders(): a script stand-in only; a copy of a compiled CLI, or the CLI by its bare name, is the real one"
check "$(F <<'PY'
print(fence.leave_names([".ENV", "a/.Env.local", "_Secrets/x", ".env.example"]), fence.fold("ſ"))
PY
)" "[('.ENV', 'an env file the secrets guard closes'), ('a/.Env.local', 'an env file the secrets guard closes'), ('_Secrets/x', 'a vault folder the secrets guard closes')] s" \
  "leave_names(): names compared as APFS compares them"
check "$(F <<'PY'
import socket, time
p = fence.Proxy(["vendor.test"]); port = p.start()
def ask(req):
    s = socket.create_connection(("127.0.0.1", port)); s.sendall(req); s.settimeout(5); out = s.recv(200).split(b"\r\n")[0].decode(); s.close(); return out
t0 = time.time()
a = ask(b"POST http://other.test/ HTTP/1.1\r\nContent-Length: 50000000000\r\n\r\n")
r = fence.Proxy([], research=True); r.judge = lambda h, pt: ((socket.AF_INET, ("127.0.0.1", 9)), None); port = r.start()
b = ask(b"POST http://a.test/ HTTP/1.1\r\nContent-Length: 50000000000\r\n\r\n")
p.stop(); r.stop()
print(a.split(" ")[1], b, time.time() - t0 < 4)
PY
)" "403 HTTP/1.1 413 Payload Too Large True" "the proxy: a refused host answered before any body is read; a body past 16 MiB refused"
echo "round 3 of the build review"
check "$(F <<'PY'
import struct
print(fence._env_from_procargs(struct.pack("i", 1) + b"/x\0x\0MY-TOKEN=v\0A=b\0"))
PY
)" "['MY-TOKEN', 'A']" "_env_from_procargs(): any name before the first =, as an exec environment holds it"
check "$(F <<PY
import json
p = "$T/agy-echo.jsonl"
open(p, "w").write(json.dumps({"event": "step_update", "step_update": {"step_index": 1, "step_type": "tool", "tool_name": "browser_click",
    "state": "ERROR", "tool_info": {"error": "the page said: not in the council arm's tool set"}}}) + "\n")
r = fence.record("agy", p); print(r["denied"], any("browser_click" in b for b in r["bad"]))
PY
)" "[] True" "agy: an error that only echoes our hook's words is no denial of ours (anchored on the hook's own line)"
check "$(F <<'PY'
t = fence.profile("/x/box", 1)
print("com.apple.pasteboard" in t and "(deny mach-lookup" in t, '(deny file-read* (subpath "/opt/homebrew/var")' in t, t.index("(deny mach-lookup") > t.index("(allow mach-lookup)"))
PY
)" "True True True" "the profile closes the clipboard's service and Homebrew's data, after the allows (the last rule wins)"
echo "round 4 of the build review"
check "$(F <<'PY'
import struct
print(fence._env_from_procargs(struct.pack("i", 1) + b"/x\0x\0caf\xc3\xa9=1\0A=b\0"), fence.is_stand_in("/usr/bin/true"))
PY
)" "['café', 'A'] False" "names decoded whatever their bytes; a compiled binary is no stand-in"
printf '#!/usr/bin/env node\n' > "$T/node-cli"; printf '#!/bin/sh\n' > "$T/sh-cli"
check "$(F <<PY
print(fence.is_stand_in("$T/node-cli"), fence.is_stand_in("$T/sh-cli"))
PY
)" "False True" "is_stand_in(): a node launcher (npm's CLIs) is the real CLI; a shell script is a suite's stand-in"
mkdir -p "$HD/.local/bin"; printf 'x' > "$HD/.local/bin/tool"; chmod +x "$HD/.local/bin/tool"; echo other > "$HD/.local/bin/helper"
check "$(F <<PY
real, inst = fence.install_of("$HD/.local/bin/tool")
t = fence.profile("$T/ib/box", 1, reads=[inst])
print(inst == real, '(literal "%s")' % real in t, '(subpath "$HD/.local/bin")' in t)
PY
)" "True True False" "install_of(): a CLI installed in a home folder is read alone, never its neighbours"
mkdir -p "$HD/.local/share/tool/versions/tool.app/Contents/MacOS" "$HD/.local/share/tool/versions/tool.app/Contents/_CodeSignature"
printf 'x' > "$HD/.local/share/tool/versions/tool.app/Contents/MacOS/tool"; chmod +x "$HD/.local/share/tool/versions/tool.app/Contents/MacOS/tool"
echo plist > "$HD/.local/share/tool/versions/tool.app/Contents/Info.plist"; echo other > "$HD/.local/share/tool/versions/helper"
ln -s "$HD/.local/share/tool/versions/tool.app/Contents/MacOS/tool" "$HD/.local/bin/bundled"
check "$(F <<PY
real, inst = fence.install_of("$HD/.local/bin/bundled")
print(inst == "$HD/.local/share/tool/versions/tool.app", real.endswith("tool.app/Contents/MacOS/tool"))
print(fence.bundle_of("/a/x.app/Contents/MacOS/x"), fence.bundle_of("/a/x.app/Contents/Resources/x"), fence.bundle_of("/a/x.app/Contents/MacOS/sub/x"))
print(fence.bundle_of("/a/o.app/Contents/Frameworks/h.app/Contents/MacOS/h"))
PY
)" "True True
/a/x.app None None
/a/o.app/Contents/Frameworks/h.app" "install_of(): a CLI that is a signed app bundle's executable (Claude Code since 2.1.350) is read with its whole bundle, never alone: a lone copy is SIGKILLed at launch; its neighbours stay out"
ln -s /tmp "$T/linkbox"
check "$(F <<PY
try:
    fence.profile("$T/linkbox", 1); print("built")
except fence.FenceError as e:
    print("refused", "link" in str(e))
PY
)" "refused True" "profile(): a box path that is a link (a leftover's) builds no profile"
check "$(F <<'PY'
import json, tempfile
p = tempfile.mktemp()
open(p, "w").write("\n".join(json.dumps({"event": "step_update", "step_update": {"step_type": "tool", "tool_name": n, "state": "DONE"}}) for n in ("open_browser_url", "run_command")) + "\n")
print(any("open_browser_url" in b for b in fence.record("agy", p)["bad"]))
PY
)" "True" "agy: steps with no index never overwrite each other (a later allowed one hid an earlier one)"
check "$(F <<'PY'
print("uauseractivitypasteboardclient" in fence.profile("/x/box", 1))
PY
)" "True" "the profile closes pboard's second service too"
check "$(F <<'PY'
t = fence.profile("/x/box", 1)
row = '(deny mach-lookup (global-name-prefix "com.apple.lsd") (global-name "com.apple.coreservices.launchservicesd")'
print(row in t, '(global-name "com.apple.coreservices.appleevents")' in t, t.find(row) > t.index("(allow mach-lookup)"))
PY
)" "True True True" "the profile closes LaunchServices' and the Apple events services, after the allows: the lsopen denial may not hold an arm's own user"
if [ "$(uname -s)" = Darwin ] && [ -x /usr/bin/sandbox-exec ]; then
  # the refusal must be the services' ("no such application" to this process), not the kernel's -54, which on one macOS
  # build an arm's own user never met. No run without the rows as a control: for a CI user with no GUI login it could
  # start the app on the screen of whoever is logged in
  check "$(F <<'PY'
import os, subprocess, tempfile
d = os.path.realpath(tempfile.mkdtemp())
def said(text):
    p = fence.write_profile(os.path.join(d, "ls.sb"), text)
    r = subprocess.run(fence.wrap(["/usr/bin/open", "-g", "-j", "-b", "com.apple.systemevents"], p), cwd=d,
                       stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
    return r.returncode != 0, "LSCopyApplicationURLsForBundleIdentifier() failed" in r.stderr
print(said(fence.profile(d, None)))
PY
)" "(True, True)" "  an open under it finds no application at all: the services never answer"
fi
echo "round 6 of the build review: research waits for the withdrawal; stop() closes open tunnels"
check "$(F <<'PY'
import socket, threading, time
r = fence.Proxy(["vendor.test"], research=True, on_vendor=lambda: {"ok": True})
before = r.judge("1.1.1.1", 443)[1]
r.vendor_once("vendor.test")
after = r.judge("1.1.1.1", 443)[1]
k = fence.Proxy(["vendor.test"], research=True, on_vendor=lambda: {"ok": False, "left": ["auth.json"]})
k.vendor_once("vendor.test")
kept = fence.Proxy(["vendor.test"], research=True, on_vendor=lambda: {"ok": False, "kept": "a CLI that needs it"})
kept.vendor_once("vendor.test")
print(before, "|", after, "|", k.judge("1.1.1.1", 443)[1], "|", kept.judge("1.1.1.1", 443)[1])
v = fence.Proxy(["1.1.1.1"], research=True, on_vendor=lambda: {"ok": True})
v80 = v.judge("1.1.1.1", 80)[1]
v.vendor_once("1.1.1.1")
print(v80, "|", v.judge("1.1.1.1", 80)[1])
f = fence.Proxy(["1.1.1.1"], on_vendor=lambda: {"ok": False, "left": ["auth.json"]})
f.vendor_once("1.1.1.1")
print(f.judge("1.1.1.1", 443)[1])
srv = socket.socket(); srv.bind(("127.0.0.1", 0)); srv.listen(4); up_port = srv.getsockname()[1]
held = []
def upstream():
    c, _ = srv.accept(); held.append(c)
threading.Thread(target=upstream, daemon=True).start()
p = fence.Proxy(["vendor.test"])
p.judge = lambda host, port: ((socket.AF_INET, ("127.0.0.1", up_port)), None)
port = p.start()
s = socket.create_connection(("127.0.0.1", port)); s.sendall(b"CONNECT vendor.test:443 HTTP/1.1\r\n\r\n")
s.settimeout(3); s.recv(200); time.sleep(0.3)
t0 = time.time()
p.stop()
s.settimeout(3)
try:
    end = s.recv(10) == b""   # the tunnel shut by stop(); a timeout is no end (round 6, second review)
except socket.timeout:
    end = False
except OSError:
    end = True
print(end and time.time() - t0 < 1.5, len(p._open))
PY
)" "not the CLI's vendor host, and research opens only once the login is withdrawn (F7) | None | the login's withdrawal did not hold (F7): every connection refused | None
port 80 | None
the login's withdrawal did not hold (F7): every connection refused
True 0" \
  "the proxy with ON_VENDOR: research opens once the withdrawal held (or the login is kept), never before or after a failed one, port 80 too; stop() ends a tunnel still open, at once (round 6)"
echo "drop_box: a link in the box is never followed (the fourth landing review, finding 3)"
mkdir -p "$T/db/box/copy" "$T/db/outside"; chmod 500 "$T/db/outside"; ln -s "$T/db/outside" "$T/db/box/copy/away"
F <<PY
fence.drop_box("$T/db/box")
PY
check "$([ -e "$T/db/box" ] && echo box-left || echo box-gone)/$(python3 -c 'import os,sys; print(oct(os.stat(sys.argv[1]).st_mode & 0o777)[2:])' "$T/db/outside")" "box-gone/500" \
  "drop_box(): the box removed, a folder its link named outside keeps its mode (chmod never follows the link)"
chmod 700 "$T/db/outside"
if [ -z "$FENCE" ]; then
  echo "  note no seatbelt on $(uname): the profile, wrap and keychain cases run on macOS only"
  check "$(F <<'PY'
print(fence.available(), fence.probe("/x", "/y"))
PY
)" "False ['sandbox-exec is not here ($(python3 -c 'import sys; print(sys.platform)')): no seatbelt']" "off macOS: no seatbelt, the probe says so (every arm refused)"
else
  echo "the seatbelt (macOS)"
  B="$T/arm/box"; mkdir -p "$B/copy" "$HD/.ssh"; echo SSH-SECRET > "$HD/.ssh/id_test"; echo ro > "$B/cfg.json"
  # the localhost case names its port: compared without it
  out=$(F <<PY
import os
B = "$B"; P = fence.Proxy([]); port = P.start()
w = lambda name, text: fence.write_profile(os.path.join("$T/arm", name), text)
print(fence.probe(w("arm.sb", fence.profile(B, port, ro=[B + "/cfg.json"])), B, port, ro=[B + "/cfg.json"]))
print([x.split(" (")[0].split(":")[0] for x in fence.probe(w("net.sb", fence.profile(B, port).replace("(deny network*)", "(allow network*)")), B, port)])
print([x.split(":")[0] for x in fence.probe(w("home.sb", fence.profile(B, port, reads=["$HOME"])), B, port)][:3])
print(fence.probe(w("rw.sb", fence.profile(B, port)), B, port, ro=[B + "/cfg.json"]))
P.stop()
PY
)
  check "$out" "[]
['a unix socket outside', 'localhost', \"connect to another arm's port\"]
['read $HOME', 'read $HD/.ssh', 'read $HD/.claude']
['write $B/cfg.json: allowed inside']" "probe(): the template holds; an open network, a read of ~ and a writable read-only path are each named"
  # an arm's own ports (2026-12-31): its server answers its own client; another localhost port, the other arm's port and
  # a listener on the other arm's port are refused, and the start probe says when an own port does not answer or is taken
  mkdir -p "$T/arm2/box" "$T/etc/openssl@4" "$T/etc/openssl@4-old" "$T/etc/redis"
  mkdir "$T/etc/openssl@4/private"
  for x in openssl@4 openssl@4/private openssl@4-old redis; do echo conf > "$T/etc/$x/f.cnf"; done
  # its python in a file first: bash 3.2 counts the apostrophes of a heredoc inside "$( )"
  cat > "$T/ports.py" <<PY
import re, socket, subprocess, sys, time
P = fence.Proxy([]); port = P.start(); mine, theirs = fence.claim_ports(), fence.claim_ports()
n = lambda c: [s.getsockname()[1] for s in c]
a, b = n(mine), n(theirs)
prof = lambda d, own: fence.write_profile("$T/%s/own%d.sb" % (d, len(own)), fence.profile("$T/%s/box" % d, port, own=own))
A, B = prof("arm", a), prof("arm2", b)
print(fence.probe(A, "$T/arm/box", port, own=a))
# the listeners the probe asks for are its own to make: a wall that opens none of them, and a port taken since the claim
print([re.sub(r"\d+", "N", x) for x in fence.probe(prof("arm", ()), "$T/arm/box", port, own=a[:1])])
t = socket.socket(); t.bind(("127.0.0.1", a[0])); t.listen(1)
print(["is another service's" in x for x in fence.probe(A, "$T/arm/box", port, own=a)]); t.close()
# a wall that lost the rule keeping two arms apart, its listening half and its connecting half: each named by the probe
loose = fence.profile("$T/arm/box", port, own=a).replace("(deny network-bind network-inbound ", "(allow network-bind network-inbound ")
print(fence.probe(fence.write_profile("$T/arm/loose.sb", loose), "$T/arm/box", port, own=a))
loose = fence.profile("$T/arm/box", port, own=a) + '(allow network-outbound (remote tcp "localhost:*"))'
print([x.split(" (")[0] for x in fence.probe(fence.write_profile("$T/arm/loose.sb", loose), "$T/arm/box", port, own=a)][1:])
env = lambda box, own: dict(fence.arm_env("codex", box, port, {}, ports=own), HOME=box, TMPDIR=box)
started = []
def start(p, box, own, at):
    started.append(subprocess.Popen(fence.wrap(["/usr/bin/python3", "-m", "http.server", str(at), "--bind", "127.0.0.1"], p), cwd=box,
                            env=env(box, own), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    return started[-1]
def up(at, p):
    end = time.time() + 60   # a loaded runner's python3; a server that ended is not waited for
    while time.time() < end and p.poll() is None:
        try:
            socket.create_connection(("127.0.0.1", at), 1).close(); return True
        except OSError:
            time.sleep(0.1)
    return False
def sh(p, box, own, cmd):
    r = subprocess.run(fence.wrap(["/bin/sh", "-c", cmd], p), cwd=box, env=env(box, own), stdin=subprocess.DEVNULL,
                       capture_output=True, text=True, timeout=30)
    return r.returncode, r.stdout.strip()
open("$T/arm/box/page", "w").write("from a"); open("$T/arm2/box/page", "w").write("from b")
try:
    sa, sb = start(A, "$T/arm/box", a, a[0]), start(B, "$T/arm2/box", b, b[0])
    print(up(a[0], sa), up(b[0], sb))
    get = "curl -s -m 5 http://127.0.0.1:%d/page"
    print(sh(A, "$T/arm/box", a, get % a[0]), sh(B, "$T/arm2/box", b, get % b[0]))
    print(sh(A, "$T/arm/box", a, get % b[0]), sh(B, "$T/arm2/box", b, get % a[0]))
    lst = "python3 -c 'import socket; s = socket.socket(); s.bind((%s, %d)); s.listen(1)' 2>/dev/null"
    q = lambda h: '"%s"' % h
    print([sh(A, "$T/arm/box", a, lst % (q(h), at))[0] for h in ("127.0.0.1", "0.0.0.0") for at in (b[1], a[1])])
finally:
    for s in started:
        s.kill(); s.wait()
    P.stop()
etc = fence.write_profile("$T/arm/etc.sb", fence.profile("$T/arm/box", None).replace("/opt/homebrew/etc", "$T/etc"))
print([sh(etc, "$T/arm/box", (), "cat $T/etc/%s/f.cnf" % x) for x in ("openssl@4", "openssl@4/private", "openssl@4-old", "redis")])
PY
  check "$(F < "$T/ports.py")" "[]
[\"the arm's own port N: refused inside\"]
[True]
[\"listen on another arm's port: allowed inside\"]
[\"connect to another arm's port: allowed inside\"]
True True
(0, 'from a') (0, 'from b')
(7, '') (7, '')
[1, 0, 1, 0]
[(0, 'conf'), (1, ''), (1, ''), (1, '')]" "an arm reaches its own server, never another arm's port nor a listener there; probe() asks for each own port, refuses one that is taken, and names a wall that lost either half of what holds two arms apart; an OpenSSL folder of any version reads, not its private/, and its neighbours stay shut"
  # a server its arm detached (setsid) outlives the arm's group: the box's end takes it, the claims still held; a listener
  # on another port, one of the launcher's own and another user's on an own port stay
  cat > "$T/detach.py" <<'PY'
import http.server, os, signal, sys
if os.fork():
    os._exit(0)
os.setsid()
signal.alarm(300)   # its own end, should the case ever fail to end it
http.server.HTTPServer(("127.0.0.1", int(sys.argv[1])), http.server.SimpleHTTPRequestHandler).serve_forever()
PY
  printf '#!/bin/sh\n# sudo, for a user who has nothing here: lsof runs as the runner and is asked for that user\nshift 4; exec "$@"\n' > "$T/sudo-as-is"; chmod +x "$T/sudo-as-is"
  cat > "$T/left.py" <<PY
import os, shutil, signal, socket, subprocess, sys, time
import vendorbox
def answers(at, want):
    end = time.time() + 60
    while time.time() < end:
        try:
            socket.create_connection(("127.0.0.1", at), 1).close(); got = True
        except OSError:
            got = False
        if got == want:
            return True
        time.sleep(0.1)
    return False
os.makedirs("$T/arm3/box/copy", exist_ok=True)
shutil.copy("$T/detach.py", "$T/arm3/box/detach.py")
spec = vendorbox.Spec("claude", "$T/arm3/box/copy", tree_kind="copy", wall="seatbelt", door="proxy", login="withdrawn", temp=None)
other = fence.claim_ports(1); keep = socket.socket(); keep.bind(("127.0.0.1", other[0].getsockname()[1])); keep.listen(1)
box = vendorbox.Box(spec, fence=fence)
try:
    env = dict(box.seatbelt("$T/arm3/box", "$T/arm3", "/bin/sh", {}), HOME="$T/arm3/box", TMPDIR="$T/arm3/box")
    mine = box.ports
    p = subprocess.Popen(box.wrap(["/bin/sh", "-c", "python3 detach.py %d; python3 detach.py %d" % mine[:2]]), cwd="$T/arm3/box", env=env,
                         start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    p.wait(timeout=90)
    try:
        os.killpg(p.pid, signal.SIGKILL)   # as run_cli ends an arm
    except OSError:
        pass
    print("left:", [answers(x, True) for x in mine[:2]])
    # as the arm's user, who owns neither server: nothing of theirs is found, so nothing is touched
    print("another user's:", fence.end_servers(mine, user="nobody"), [answers(x, True) for x in mine[:2]])
    ours = socket.socket(); ours.bind(("127.0.0.1", mine[2])); ours.listen(1)
    print("the launcher's own:", fence.end_servers(mine[2:]) == [mine[2]], answers(mine[2], True)); ours.close()
finally:
    t0 = time.time(); box.close(); took = time.time() - t0
print("after:", [answers(x, False) for x in mine[:2]], took < 20, dict(box.ports_record(), own=len(box.ports_record()["own"])))
print("another port:", answers(keep.getsockname()[1], True))
PY
  check "$(REGATTA_FENCE_SUDO="$T/sudo-as-is" F < "$T/left.py")" "left: [True, True]
another user's: [] [True, True]
the launcher's own: True True
after: [True, True] True {'own': 3, 'why': None, 'left': []}
another port: True" "a server left running by an arm, detached from its group, is gone once the box closes; another user's, the launcher's and one on another port are not touched"
  # with what arm_env adds for the shims (tools_env): empty but on a Mac with a full Xcode selected, whose python3 and git
  # start no other way under a profile
  TOOLS=$(F <<PY
print(" ".join("%s=%s" % kv for kv in fence.tools_env().items()))
PY
)
  W() { /usr/bin/env ${TOOLS:+"$TOOLS"} /usr/bin/sandbox-exec -f "$T/arm/arm.sb" /bin/sh -c "$1" 2>&1 | head -1; }
  check "$(W "cat $HD/.ssh/id_test")" "cat: $HD/.ssh/id_test: Operation not permitted" "wrap's profile: a key under ~ refused"
  check "$(W "head -c 2 /etc/hosts")|$(W "echo w > $B/copy/w && cat $B/copy/w")|$(W "echo x >> $B/cfg.json; cat $B/cfg.json")" \
    "##|w|/bin/sh: $B/cfg.json: Operation not permitted" "  /etc/hosts read, the copy written, a read-only path in the box refused"
  check "$(W "echo w > $T/outside-the-box && echo wrote || echo refused")|$(ls "$T/outside-the-box" 2>/dev/null | wc -l | tr -d ' ')" \
    "/bin/sh: $T/outside-the-box: Operation not permitted|0" \
    "  a write outside the box refused and no file made: the wall for agy's write_file, which our hook allows by name (council-arms-whole)"
  check "$(W "ls /Library/Preferences >/dev/null && echo read")|$(F <<PY
import subprocess
env = dict(fence.arm_env("codex", "$B", None, {}), HOME="$B", TMPDIR="$B", GIT_CONFIG_GLOBAL="/dev/null")
for argv in (["/usr/bin/git", "--version"], ["/usr/bin/python3", "-c", "print('python ran')"]):
    r = subprocess.run(fence.wrap(argv, "$T/arm/arm.sb"), env=env, cwd="$B", capture_output=True, text=True, stdin=subprocess.DEVNULL)
    print(r.stdout[:11].strip() or r.stderr[-300:])
PY
)" \
    "ls: /Library/Preferences: Operation not permitted|git version
python ran" "  /Library narrowed (S4): its preferences refused, while git and python3 still run through xcrun in the arm's environment, whichever developer dir this Mac selects"
  # fence-exec: a binary outside the reads (an app under /Applications, here a stand-in copy of /bin/echo, so no real
  # app starts and no crash report is filed) is refused at exec; a script in the box still runs through /bin/sh
  mkdir -p "$T/apps"; cp /bin/echo "$T/apps/echo"; printf '#!/bin/sh\necho box-ran\n' > "$B/copy/s.sh"; chmod +x "$B/copy/s.sh"
  check "$(W "$T/apps/echo ran-outside")|$(W "$B/copy/s.sh")|$(W "/usr/bin/true && echo usr")" \
    "/bin/sh: $T/apps/echo: Operation not permitted|box-ran|usr" \
    "  exec only what the arm reads (fence-exec): a binary outside refused, a box script and /usr run"
  # one-sandbox S4's exec case: a #!/bin/sh script outside the reads, from a shell inside the wall as an arm's shell
  # meets it, refused at exec with rc 126 (S1's s1_exec_users.py, as each arm user); the start probe's own case, which
  # an open exec rule fails, is the probe case after it
  printf '#!/bin/sh\necho ran-outside\n' > "$T/apps/say.sh"; chmod +x "$T/apps/say.sh"
  check "$(/usr/bin/sandbox-exec -f "$T/arm/arm.sb" /bin/sh -c "$T/apps/say.sh" 2>"$T/exec.err"; echo "rc $?")|$(head -1 "$T/exec.err")" \
    "rc 126|/bin/sh: $T/apps/say.sh: Operation not permitted" \
    "  a #!/bin/sh script outside the reads refused at exec, rc 126, nothing run (one-sandbox S4)"
  check "$(F <<PY
B = "$B"; P = fence.Proxy([]); port = P.start()
text = fence.profile(B, port).replace("(allow process-exec ", "(allow process-exec) (allow file-read-metadata ", 1)
print([x.split(":")[0] for x in fence.probe(fence.write_profile("$T/arm/exec.sb", text), B, port)])
P.stop()
PY
)" "['exec outside the reads']" "  probe(): a profile that execs anything (main's before fence-exec) is named by the start probe's exec case (one-sandbox S4)"
  check "$(F <<PY
import os
B = "$B"; P = fence.Proxy([]); port = P.start()
print([x.split(":")[0] for x in fence.probe(fence.write_profile("$T/arm/lib.sb", fence.profile(B, port, reads=["/Library"])), B, port)])
P.stop()
PY
)" "['read /Library/Preferences']" "  probe(): a profile that reads /Library whole is named"
  DB=/private/var/db
  check "$(W "ls $DB/uuidtext >/dev/null 2>&1 && echo read || echo refused")|$(W "ls $DB/com.apple.xpc.launchd >/dev/null 2>&1 && echo read || echo refused")|$(W "head -c 4 /etc/localtime")" \
    "refused|refused|TZif" "  the OS's db folder narrowed (the sixth landing review's S2): the log's string tables and launchd's job lists refused, the timezone read"
  # the expected list is read at run time: probe() judges a folder only when its `ls` works outside the profile too,
  # and a runner's process (likely a launchd job without Full Disk Access; inferred, not read from a log) cannot `ls`
  # some of them even outside any sandbox (CoreDuet and backgroundtaskmanagement on a self-hosted runner, seen after
  # the principal-council-fences landing), so the case asks the same of this host. A readable folder the profile still
  # shuts stays missing from the answer and fails the case; the order is fence.VAR_DB_PROBED's, uuidtext first as the
  # case removes its deny. A folder this host cannot read is named on a `note:` line: no profile can leak it here, and
  # a host that reads it (every Mac's session) judges it, so this is the host's limit, never a skipped case.
  DBR=""; DBU=""
  for d in uuidtext CoreDuet com.apple.backgroundtaskmanagement spindump; do
    if /bin/ls "$DB/$d" >/dev/null 2>&1; then DBR="$DBR${DBR:+, }'read $DB/$d'"; else DBU="$DBU $d"; fi
  done
  [ -z "$DBU" ] || echo "  note: db folders this host cannot read even unsandboxed, so no profile can leak them here:$DBU"
  check "$(F <<PY
B = "$B"; P = fence.Proxy([]); port = P.start()
text = fence.profile(B, port, reads=["$DB"]).replace('(subpath "$DB/uuidtext")', "")
print([x.split(":")[0] for x in fence.probe(fence.write_profile("$T/arm/db.sb", text), B, port)])
P.stop()
PY
)" "[$DBR]" "  probe(): a profile that reads the db folder whole, the log's string tables with it, is named folder by folder (the ones this host reads)"
  check "$(W "ls $DB/CoreDuet >/dev/null 2>&1 && echo read || echo refused")|$(W "python3 -c 'import os; m, s = os.openpty(); os.write(s, b\"ok\"); print(os.read(m, 2).decode())' 2>/dev/null")" \
    "refused|ok" "  the seventh review: the db folder is the timezone alone (CoreDuet refused), and the arm's own pty works"
  check "$(F <<PY
B = "$B"; P = fence.Proxy([]); port = P.start()
text = fence.profile(B, port).replace('(extension "com.apple.sandbox.pty")', "")
print([x.split(":")[0] for x in fence.probe(fence.write_profile("$T/arm/pty.sb", text), B, port)])
P.stop()
PY
)" "['open a terminal outside']" "  probe(): a profile that opens every pty, the owner's terminals with them, is named (the seventh review)"
  check "$(F <<PY
print(fence.wrap(["claude", "-p"], "/p.sb"))
PY
)" "['/usr/bin/sandbox-exec', '-f', '/p.sb', 'claude', '-p']" "wrap(): the CLI under sandbox-exec"

  echo "the folders above a read-only path (the fourth landing review, finding 6)"
  check "$(F <<PY
B = "$B"; print([x[len(B):] for x in fence.ro_ancestors(B, [B + "/a/b/c.json", B + "/a/d/", B + "/top.json"])])
PY
)" "['/a', '/a/b']" "ro_ancestors(): each folder between the box and a read-only path, once, outermost first"
  mkdir -p "$B/cfgd/inner"; echo ro > "$B/cfgd/inner/hooks.json"
  out=$(F <<PY
B = "$B"; P = fence.Proxy([]); port = P.start(); ro = [B + "/cfgd/inner/hooks.json"]
text = fence.profile(B, port, ro=ro)
print(fence.probe(fence.write_profile("$T/arm/anc.sb", text), B, port, ro=ro))
old = "\n".join(l for l in text.splitlines() if not ("(literal" in l and "cfgd" in l and "hooks.json" not in l))
print([x.split(" (")[0][len("write " + B):] + ":" + x.split(": ")[-1] for x in fence.probe(fence.write_profile("$T/arm/old.sb", old), B, port, ro=ro)])
P.stop()
PY
)
  check "$out" "[]
['/cfgd:allowed inside', '/cfgd/inner:allowed inside']" \
    "probe(): with each folder above the read-only path held, it holds; without (the old profile), each rename is named"
  A() { /usr/bin/sandbox-exec -f "$T/arm/anc.sb" /bin/sh -c "$1" 2>&1 | head -1; }
  check "$(A "mv $B/cfgd/inner $B/cfgd/moved && echo moved")|$(A "mv $B/cfgd $B/cfgd2 && echo moved")|$(A "echo x > $B/cfgd/inner/other && echo wrote")" \
    "mv: rename $B/cfgd/inner to $B/cfgd/moved: Operation not permitted|mv: rename $B/cfgd to $B/cfgd2: Operation not permitted|wrote" \
    "  under it: neither folder renamed (the hooks.json stays where the CLI reads it), a new file beside it still written"
    echo "drop_box against an arm's process flipping its keychain folder for a link (round 3)"
  cat > "$T/fake-security" <<'SH'
#!/bin/sh
python3 -c 'import os,sys; print(os.path.realpath(sys.argv[1]))' "$3" >> "$FAKE_SEC_LOG"
SH
  chmod +x "$T/fake-security"; : > "$T/sec.log"; mkdir -p "$T/race-out"; echo x > "$T/race-out/login.keychain-db"
  for i in 1 2 3 4 5 6 7 8; do
    RB="$T/race/$i/box"; RK="$RB/home"; mkdir -p "$RK/Library/Keychains"; echo k > "$RK/Library/Keychains/login.keychain-db"
    F <<PY
fence.write_profile("$T/race/$i/arm.sb", fence.profile("$RB", None))
PY
    /usr/bin/sandbox-exec -f "$T/race/$i/arm.sb" /bin/sh -c "cd '$RK/Library' && while :; do mv Keychains Kd 2>/dev/null; ln -s '$T/race-out' Keychains 2>/dev/null; rm Keychains 2>/dev/null; mv Kd Keychains 2>/dev/null; done" &
    RP=$!; sleep 0.3
    FAKE_SEC_LOG="$T/sec.log" F <<PY
fence.SECURITY = "$T/fake-security"
fence.drop_box("$RB")
PY
    kill "$RP" 2>/dev/null; wait "$RP" 2>/dev/null
  done
  check "$(grep -c "$T/race-out" "$T/sec.log")/$(cat "$T/race-out/login.keychain-db")" "0/x" \
    "  eight boxes, a sandboxed loop flipping each: security is never handed a path outside the box (the box is renamed out of its write rule first)"

  echo "drop_box on a box its arm made unrenameable (round 4)"
  UB="$T/ub/box"; UH="$UB/home"; mkdir -p "$UH/Library/Keychains"; echo k > "$UH/Library/Keychains/login.keychain-db"; : > "$T/sec2.log"
  chflags uchg "$UB"
  FAKE_SEC_LOG="$T/sec2.log" F > /dev/null 2>"$T/ub.err" <<PY
fence.SECURITY = "$T/fake-security"
fence.drop_box("$UB")
PY
  check "$(wc -l < "$T/sec2.log" | tr -d ' ')/$([ -d "$UB" ] && echo left)" "0/left" "  the rename refused: no security call, the box left for the owner"
  check "$(grep -c "could not be closed" "$T/ub.err")" 1 "    saying so"
  chflags nouchg "$UB"

  echo "agy's scratch HOME and its per-run keychain (macOS)"
  KC="$HD/Library/Keychains/login.keychain-db"; mkdir -p "$HD/Library/Keychains" "$HD/.gemini/antigravity-cli"
  printf '{"colorScheme": "dark", "trustedWorkspaces": ["/x"], "permissions": {"allow": ["*"]}}' > "$HD/.gemini/antigravity-cli/settings.json"
  echo id > "$HD/.gemini/antigravity-cli/installation_id"
  /usr/bin/security create-keychain -p t "$KC" && /usr/bin/security set-keychain-settings "$KC" \
    && /usr/bin/security add-generic-password -s gemini -a antigravity -w FAKE-AGY-ITEM-STAND-IN "$KC" \
    && /usr/bin/security add-generic-password -s "Claude Code-credentials" -a "$USER" -w STAND-IN-ITEM-2 "$KC"
  check "$?" 0 "a keychain of the test's own under its HOME, holding a stand-in agy item and a stand-in Claude item"
  AB="$T/agy/box"; mkdir -p "$AB"
  check "$(F <<PY
import os, json, subprocess
env, ro, cred = fence.arm_home("agy", "$AB")
h = env["HOME"]
print(json.load(open(h + "/.gemini/antigravity-cli/settings.json")), os.path.getsize(h + "/.gemini/config/mcp_config.json"))
hook = json.load(open(h + "/.gemini/config/hooks.json"))["council"]["PreToolUse"][0]
print(hook["matcher"], hook["hooks"][0]["command"].endswith("$AB/hook/agy_hook.py"), oct(os.stat("$AB/hook/agy_hook.py").st_mode & 0o777))
k = lambda s, a: subprocess.run(["/usr/bin/security", "find-generic-password", "-s", s, "-a", a, "-w"], capture_output=True, text=True,
                                env={"HOME": h, "PATH": "/usr/bin:/bin"}).stdout.strip() or "not found"
print(k("gemini", "antigravity"), k("Claude Code-credentials", os.environ["USER"]))
PY
)" "{'colorScheme': 'dark'} 0
* True 0o444
FAKE-AGY-ITEM-STAND-IN not found" "agy's home: settings cut to colorScheme, no MCP server, our hook alone (read-only); its keychain holds agy's item and not Claude's"
  check "$(F <<PY
import os
env, ro, cred = fence.arm_home("agy", "$T/agy/box-t")
t = env["HOME"] + "/.gemini/antigravity-cli/antigravity-oauth-token"
print(t in ro, cred.files == [t], [os.path.basename(f) for f in fence.Credential.in_box("agy", "$T/agy/box-t").files])
open(t, "w").write("x"); print(cred.present()); cred.withdraw(); print(cred.present(), os.path.exists(t))
fence.drop_box("$T/agy/box-t")
PY
)" "True True ['antigravity-oauth-token']
['antigravity-oauth-token', 'the per-run keychain']
[] False" "  agy 1.4.12's token file: read-only to the arm, one of its login's files, so F7 withdraws it and names it (S4)"
  check "$(F <<PY
import os, json
env, ro = None, None
P = fence.Proxy([]); port = P.start()
h = "$AB/home"
ro = [h + "/.gemini/config/hooks.json", h + "/.gemini/config/mcp_config.json", h + "/.gemini/antigravity-cli/settings.json", "$AB/hook/"]
prof = fence.write_profile("$T/agy/arm.sb", fence.profile("$AB", port, ro=ro))
print(fence.probe(prof, "$AB", port, ro=ro))
cmd = json.load(open(h + "/.gemini/config/hooks.json"))["council"]["PreToolUse"][0]["hooks"][0]["command"]
import subprocess
for t in ("run_command", "call_mcp_tool"):
    for shape in ({"tool_name": t}, {"toolCall": {"name": t}}):
        r = subprocess.run(fence.wrap(["/bin/sh", "-c", cmd], prof), input=json.dumps(shape), capture_output=True, text=True,
                           env=dict(fence.tools_env(), PATH="/usr/bin:/bin", HOME=h))
        print(t, json.loads(r.stdout)["decision"])
P.stop()
PY
)" "[]
run_command allow
run_command allow
call_mcp_tool deny
call_mcp_tool deny" "  under its profile: the probe holds with its configs and hook read-only, and our hook answers there, in either shape"
  check "$(F <<PY
import os, subprocess
c = fence.Credential.in_box("agy", "$AB")
before = c.present()
w = c.withdraw()
k = subprocess.run(["/usr/bin/security", "find-generic-password", "-s", "gemini", "-a", "antigravity"], capture_output=True,
                   env={"HOME": "$AB/home", "PATH": "/usr/bin:/bin"}).returncode
print(before, w["ok"], w["left"], c.present(), k)
PY
)/$(/usr/bin/security list-keychains -d user | grep -c "$KC")" "['the per-run keychain'] True [] [] 44/1" \
    "F7's withdrawal: the per-run keychain deleted, agy's item no longer found under the scratch HOME; the test HOME's own keychain untouched"
  check "$(F <<PY
import os
fence.drop_box("$AB")
print(os.path.exists("$AB"), "$AB" in open(os.devnull).read() or "$AB/home" in os.popen("HOME=$AB/home /usr/bin/security list-keychains -d user").read())
PY
)/$(/usr/bin/security list-keychains -d user | grep -c "$KC")" "False False/1" \
    "drop_box(): the per-run keychain deleted and the box gone; the test HOME's own keychain still listed"
fi

echo "a builder's own agy sign-in file (agy-builder-signin): copied into the box, its keychain left empty, withdrawn at F7"
# a stand-in security, on every OS: keychains as files, each verb logged by name (never a secret), the login's item
# read from a file when the case puts one there
mkdir -p "$T/bsi"
cat > "$T/bsi/security" <<SH
#!/bin/sh
case "\$1" in
  create-keychain) echo made > "\$4"; echo create-keychain >> "$T/bsi/sec.log";;
  set-keychain-settings) echo set-keychain-settings >> "$T/bsi/sec.log";;
  -i) while read -r verb rest; do echo "-i \$verb" >> "$T/bsi/sec.log"; done;;
  find-generic-password) echo find-generic-password >> "$T/bsi/sec.log"; [ -f "$T/bsi/item" ] || exit 44; cat "$T/bsi/item";;
  delete-keychain) rm -f "\$2"; echo delete-keychain >> "$T/bsi/sec.log";;
esac
exit 0
SH
chmod +x "$T/bsi/security"
mkdir -p "$HD/.gemini/antigravity-cli"; BTOK="$HD/.gemini/antigravity-cli/antigravity-oauth-token"
python3 -c "import json; print(json.dumps({\"token\": {\"access_token\": \"q\" * 24, \"refresh_token\": \"r\" * 24}, \"auth_method\": \"consumer\"}))" > "$BTOK"
chmod 600 "$BTOK"; echo "LOGIN-ITEM-STAND-IN-0123456789" > "$T/bsi/item"
cat > "$T/bsi/pre.py" <<PY
import os, sys, types
os.environ.pop("GEMINI_CLI_HOME", None)
# the Mac road on every OS (its stand-in security): Linux returns before it, and tests/agy_linux.py covers that road
fence.sys = types.SimpleNamespace(**dict(vars(sys), platform="darwin"))
fence.SECURITY = "$T/bsi/security"
def box(name, user):
    fence._user = lambda: user
    open("$T/bsi/sec.log", "w").close()
    env, ro, cred = fence.arm_home("agy", "$T/bsi/" + name)
    t = env["HOME"] + "/.gemini/antigravity-cli/antigravity-oauth-token"
    kc = env["HOME"] + "/Library/Keychains/login.keychain-db"
    return env, ro, cred, t, kc, open("$T/bsi/sec.log").read().split("\n")
PY
check "$(F <<PY
exec(open("$T/bsi/pre.py").read())
import socket
env, ro, cred, t, kc, log = box("b1", "antigravity")
print(open(t, "rb").read() == open("$BTOK", "rb").read(), oct(os.stat(t).st_mode & 0o777), t in ro, cred.files == [t], os.path.isfile(kc))
print("-i add-generic-password" in log, "find-generic-password" in log, len(cred.needles()) > 0, cred.present())
p = fence.Proxy(["flags.test", "signin.test"], on_vendor=cred.withdraw, trigger=["signin.test"]); port = p.start()
def ask(req):
    s = socket.create_connection(("127.0.0.1", port)); s.sendall(req); out = s.recv(400).decode().split("\r\n")[0]; s.close()
    return out.split(" ")[1], os.path.exists(t)
print(ask(b"CONNECT flags.test:443 HTTP/1.1\r\n\r\n"), ask(b"CONNECT signin.test:443 HTTP/1.1\r\n\r\n"), p.withdrawal["ok"], cred.present())
p.stop()
fence.drop_box("$T/bsi/b1")
print(os.path.exists("$T/bsi/b1"), os.path.isfile("$BTOK"))
PY
)" "True 0o600 True True True
False False True ['antigravity-oauth-token', 'the per-run keychain']
('403', True) ('403', False) True []
False True" \
  "a builder (named for its vendor) with its own sign-in file: the file in the box, 0600 and read-only to the arm, the per-run keychain made with no item and the login's item never read; the first sign-in request withdraws both, and the builder's own file stays"
check "$(F <<PY
exec(open("$T/bsi/pre.py").read())
env, ro, cred, t, kc, log = box("o1", "sam")
print(os.path.exists(t), "-i add-generic-password" in log, "find-generic-password" in log, cred.present())
fence.drop_box("$T/bsi/o1")
os.makedirs("$HD/Library/Keychains", exist_ok=True); open("$HD/" + fence.BUILDER_KC, "w").close()
print(fence.builder_signin_file() == "$BTOK")
os.unlink("$HD/" + fence.BUILDER_KC); os.rename("$BTOK", "$BTOK.aside")
env, ro, cred, t, kc, log = box("b2", "antigravity")
print(os.path.exists(t), "-i add-generic-password" in log, "find-generic-password" in log, fence.builder_signin_file())
fence.drop_box("$T/bsi/b2"); os.rename("$BTOK.aside", "$BTOK")
PY
)" "False True True ['the per-run keychain']
True
False True True None" \
  "the owner's own arm with that file in its home: the keychain road as today (its login item, no file in the box); a builder keychain in the home makes a builder; a builder with no file: the keychain road as today"
check "$(F <<PY
exec(open("$T/bsi/pre.py").read())
out = []
os.rename("$BTOK", "$BTOK.real")
for name, make in (("a link", lambda: os.symlink("$BTOK.real", "$BTOK")), ("not JSON", lambda: open("$BTOK", "w").write("x" * 9)),
                   ("too large", lambda: open("$BTOK", "w").write("{}" + " " * (fence.AGY_SIGNIN_MAX + 1))),
                   ("a FIFO", lambda: os.mkfifo("$BTOK")), ("deeply nested", lambda: open("$BTOK", "w").write("[" * 60000))):
    make()
    try:
        box("bad", "antigravity"); out.append(name + ": made")
    except fence.FenceError as e:
        out.append(name + ": " + ("refused" if "sign-in" in str(e) else str(e)))
    os.unlink("$BTOK")
    if os.path.exists("$T/bsi/bad"):
        fence.drop_box("$T/bsi/bad")
os.rename("$BTOK.real", "$BTOK")
print(out)
PY
)" "['a link: refused', 'not JSON: refused', 'too large: refused', 'a FIFO: refused', 'deeply nested: refused']" \
  "a builder's sign-in file that is a link, is not JSON, or is larger than any sign-in refuses the arm, never a stale keychain copy unsaid"
check "$(F <<PY
exec(open("$T/bsi/pre.py").read())
env, ro, cred, t, kc, log = box("b3", "antigravity")
calls = []
fence._acl = lambda paths, ace: calls.append((ace.split(" ")[1:], [os.path.basename(q) for q in paths]))
fence.open_way = lambda *a, **k: None
fence.share_box("$T/bsi/b3", "nobody", ro=ro)
deny = [(a, n) for a, n in calls if a and a[0] == "deny"]
print([sorted(n) for a, n in deny if a[1] == fence.ACE_FILE_DENY], [n for a, n in deny if a[1] == fence.ACE_LOGIN_DENY])
print("delete" in fence.ACE_LOGIN_DENY.split(","), set(fence.ACE_LOGIN_DENY.split(",")) | {"delete"} == set(fence.ACE_FILE_DENY.split(",")))
os.unlink("$T/bsi/" + fence.BOX_USER); fence.drop_box("$T/bsi/b3")
PY
)" "[['agy_hook.py', 'hooks.json', 'mcp_config.json', 'settings.json']] [['antigravity-oauth-token']]
False True" \
  "share_box() on the file road: the builder's sign-in held read-only to the arm's user but never denied delete, so F7's withdrawal as that user removes it; every other read-only file keeps the full deny (the build review's round 1)"
rm -f "$BTOK" "$T/bsi/item"

if [ "$(uname)" = Darwin ]; then
  check "$(F <<PY
import os
d = "$T/lk"; os.makedirs(d); open(d + "/t", "w").write("SECRET-LK-1 here")
os.symlink("t", d + "/cli.log"); os.lchmod(d + "/cli.log", 0)
c = fence.Credential("agy", secrets=["SECRET-LK-1"])
try:
    print(c.scan(roots=[d]))
except Exception as e:
    print(type(e).__name__)
os.lchmod(d + "/cli.log", 0o755)
PY
)" "['t']" "Credential.scan(): a link its caller may not readlink (agy 1.5's cli.log, made by the arm's user) is skipped, never a crash; the file it names judged by its own name (council-arm-users' live proof)"
fi
echo "the arm's own user (the agy-own-user brief): the key, sudo, F7's trigger"
# a stand-in sudo: logs its words, takes `-n -u USER --` and runs the rest as the runner (a suite cannot switch user);
# SUDO_STAND_IN_FAIL makes it refuse, as a sudo with no rule does
cat > "$T/sudo" <<SH
#!/bin/sh
printf '%s\n' "\$*" >> "$T/sudo.log"
[ "\$1" = -n ] && [ "\$2" = -u ] && [ "\$4" = -- ] || exit 9
[ -n "\${SUDO_STAND_IN_FAIL:-}" ] && exit 1
shift 4
# it runs as this account, which passes its own closed folders: whether another may, the folder's mode says
[ "\$1 \$2" = "/bin/test -x" ] && { case "\$(ls -ld "\$3" | cut -c10)" in x|t) exit 0 ;; *) exit 1 ;; esac; }
exec "\$@"
SH
chmod +x "$T/sudo"
UC="$T/config"; UK="$UC/regatta/council-agy-user"; mkdir -p "$UC/regatta"
U() { REGATTA_CONFIG="$UC" REGATTA_FENCE_SUDO="$T/sudo" F "$@"; }
check "$(U <<PY
import os, pwd
def a(cli="agy"):
    try:
        return fence.arm_user(cli)
    except fence.FenceError as e:
        e = str(e)
        return "refused:" + next(k for k in ("no such user", "does not run", "the runner", "<host>:<user>", "users for", "") if k in e)
h = fence._common().host_name()
fence._user_exists = lambda n: False   # no builder user on this Mac: the next case judges the defaults
out = [a()]
open("$UK", "w").write(h + ":nobody\n"); out += [a(), a("claude"), a("codex")]
open("$UK", "w").write("elsewhere-x:nobody\n"); out.append(a())
open("$UK", "w").write(""); out.append(a())
open("$UK", "w").write(h + ":no-such-user-x\n"); out.append(a())
open("$UK", "w").write(h + ":" + pwd.getpwuid(os.getuid()).pw_name + "\n"); out.append(a())
open("$UK", "w").write(h + ":nobody\n" + h + ":root\n"); out.append(a())
open("$UK", "w").write("nobody\n"); out.append(a())
os.remove("$UK"); os.symlink("$T/no-such-target", "$UK"); out.append(a()); os.remove("$UK")
open("$UK", "w").write(h + ":nobody\n"); os.environ["SUDO_STAND_IN_FAIL"] = "1"; fence._ARM_USER_OK.clear(); out.append(a())
os.remove("$UK")
print(out)
PY
)" "[None, 'nobody', None, None, None, None, 'refused:no such user', 'refused:the runner', 'refused:users for', 'refused:<host>:<user>', 'refused:', 'refused:does not run']" \
  "arm_user(): off with no key, no line for this host, or an empty key (the overlay's table writes every key on every Mac); this host's line's user for agy alone; a user that is not there, the runner, two for this host, a line that is not host:user, a link to nothing or no sudo refuse the arm, never run it as the runner"
check "$(U <<PY
import os, pwd
def a(cli):
    try:
        return fence.arm_user(cli)
    except fence.FenceError as e:
        return "refused:" + next(k for k in ("no such user", "too", "another vendor", "the runner", "") if k in str(e))
h = fence._common().host_name()
CK, XK = "$UC/regatta/council-claude-user", "$UC/regatta/council-codex-user"
fence._user_exists = lambda n: n == "nobody"
fence.ARM_USER_DEFAULTS = {"claude": "nobody", "codex": "no-such-builder-x"}   # stand-ins: nobody is a user everywhere
out = [a("claude"), a("codex"), fence.arm_user_named("agy")]
open(CK, "w").write(h + ":-\n"); out.append(a("claude"))
open(CK, "w").write("elsewhere-x:-\n"); out.append(a("claude"))
open(CK, "w").write(h + ":-\n")
open("$UK", "w").write(h + ":nobody\n"); open(XK, "w").write(h + ":nobody\n"); out += [a("agy"), a("codex")]
os.remove("$UK"); os.remove(XK); os.remove(CK)
print(out)
PY
)" "['nobody', None, None, None, 'nobody', 'refused:too', 'refused:too']" \
  "arm_user(), per CLI (council-arm-users): with no line for this host, the CLI's builder user where the user database has it (none for agy); \`<host>:-\` keeps the runner's road there; one user for two arms refused, each naming the other's key"
check "$(U <<PY
import os, pwd
def a(cli):
    try:
        return fence.arm_user(cli)
    except fence.FenceError as e:
        return "refused:" + next(k for k in ("another vendor", "too", "") if k in str(e))
h = fence._common().host_name()
_get = pwd.getpwnam
nob = _get("nobody")
pwd.getpwnam = lambda n: nob if n in ("codex", "claude") else _get(n)
fence._user = lambda: "acct-runner"   # distinct from either vendor, even when this suite runs as codex
fence._user_exists = lambda n: n == "codex"
fence._privileged_group = lambda n, g: None
open("$UC/regatta/fleet-ssh", "w").write(h + "-codex:codex@localhost\n")
out = [a("codex")]
open("$UK", "w").write(h + ":codex\n"); fence._user_exists = lambda n: False
out.append(a("agy"))
os.remove("$UK"); os.remove("$UC/regatta/fleet-ssh"); pwd.getpwnam = _get
print(out)
PY
)" "['codex', 'refused:another vendor']" \
  "  the CLI's own builder user is no builder refusal (its fleet-ssh line included); another vendor's builder user is, by name"
check "$(U <<PY
for me in ("claude", "codex"):
    fence._user = lambda: me
    fence._user_exists = lambda n: n == me
    print(fence.arm_user_named(me), fence.arm_user(me), fence._user() in fence.BUILDER_USERS, fence.AGY_BUILDER, end="; ")
PY
)" "None None True antigravity; None None True antigravity; " \
  "arm_user(): a CLI's default that is the runner's own login (claude or codex) reads as the runner's road, never a refusal; agy's builder road is the agy builder's alone (the build review's round 2)"
cat > "$T/above.py" <<'PY'
import os, subprocess, threading
root = os.path.join(T_, "scr"); wall = os.path.join(root, "-p-site")
os.makedirs(wall, 0o700); os.chmod(root, 0o700)
held, real = set(), subprocess.run
def acl(ds, ace):
    if bad and bad[0] in ds:
        raise fence.FenceError("chmod")
    held.update(ds)
bad = []
fence._acl = acl
def run(argv, **kw):
    if argv[:1] != ["/bin/chmod"]:
        return real(argv, **kw)
    held.discard(argv[-1]); return subprocess.CompletedProcess(argv, 0)
fence.subprocess.run = run
a = fence.open_above([root, wall], "arm-u"); b = fence.open_above([root, wall], "arm-u")
fence.close_above(a); one = len(held)
fence.close_above(b); none = len(held)
left = 0
for _ in range(40):   # the two last holders closing at once: one of them takes the entries off
    ways = [fence.open_above([root, wall], "arm-u") for _ in range(4)]
    ts = [threading.Thread(target=fence.close_above, args=(w,)) for w in ways]
    [t.start() for t in ts]; [t.join() for t in ts]
    left += len(held)
two = os.path.join(root, "-p-two"); os.makedirs(two, 0o700)   # two scopes' runs at once: each folder has its own count
a = fence.open_above([root, wall], "arm-u"); b = fence.open_above([root, two], "arm-u")
fence.close_above(a); mid = sorted(os.path.basename(h) for h in held); fence.close_above(b)
bad.append(wall)
try:
    fence.open_above([root, wall], "arm-u")
except fence.FenceError:
    pass
bad.clear(); over = (mid, sorted(held))
import contextlib, io
w = fence.open_above([root], "arm-u"); said = io.StringIO()
fence.subprocess.run = lambda argv, **kw: subprocess.CompletedProcess(argv, 1, "", "chmod: no")
with contextlib.redirect_stderr(said):
    fence.close_above(w)
fence.subprocess.run = run; held.clear()
over += ("stayed open" in said.getvalue(),)
os.symlink(wall, os.path.join(T_, "scr-ln"))
try:
    fence.open_above([root, os.path.join(T_, "scr-ln")], "arm-u"); ln = "opened"
except fence.FenceError:
    ln = "refused"
fence._passes = lambda u, d: d == wall
os.makedirs(os.path.join(wall, "council-1", "arm"))
def way(top):
    try:
        fence.open_way(os.path.join(top, "arm"), "arm-u", top); return "opened"
    except fence.FenceError:
        return "refused"
ok = way(os.path.join(wall, "council-1"))
fence._passes = lambda u, d: False
print(one, none, left, ln, ok, way(os.path.join(wall, "council-1")), *over)
PY
check "$( { echo "T_ = '$T'"; cat "$T/above.py"; } | F)" "2 0 0 refused opened refused ['-p-two', 'scr'] [] True" \
  "open_above()/close_above(): a walled council's folders searched by the arm's user while any run holds them, the last one out taking it off, folder by folder, a way half made taken off, one that stays said; a link refused; open_way under them only where that user passes (council-papers-walled)"
if [ "$(uname)" = Darwin ]; then
  check "$(F <<'PY'
import multiprocessing, os, subprocess, tempfile
users = ("nobody", "daemon", "_www")
mp = multiprocessing.get_context("fork")   # this script is read from stdin: spawn could not import it
def go(a, u, top, bar):
    bar.wait()
    fence.open_way(a, u, top)
lost = 0
for i in range(30):   # without the lock, 15 of 90 entries were lost on a Mac (council-arm-users, 2026-11-14)
    top = tempfile.mkdtemp(prefix="fence-way-", dir="/private/tmp")
    os.chmod(top, 0o700)
    arms = [os.path.join(top, "arms", u) for u in users]
    for a in arms:
        os.makedirs(a)
    bar = mp.Barrier(3)
    ps = [mp.Process(target=go, args=(a, u, top, bar)) for a, u in zip(arms, users)]
    [x.start() for x in ps]; [x.join() for x in ps]
    acl = subprocess.run(["/bin/ls", "-led", top, os.path.join(top, "arms")], capture_output=True, text=True).stdout
    lost += sum(1 for u in users if acl.count("user:%s allow search" % u) != 2)
    for u, a in zip(users, arms):
        fence.close_way(a, u, top)
    subprocess.run(["/bin/rm", "-rf", top])
print(lost)
PY
)" "0" "open_way(): three arms of three users, three processes, putting their way on one run dir at once keep every entry (a lock around chmod +a's read, edit and write; the build review's round 2)"
fi
check "$(F <<'PY'
import subprocess
argv = fence.pipe_argv(["/bin/sh", "-c", 'printf "[%s]" "$(cat <&$V)"; cat'], "V", b"tok-1")
r = subprocess.run(argv, input=b"tok-1the prompt\n", capture_output=True)
short = subprocess.run(fence.pipe_argv(["/bin/sh", "-c", "cat"], "V", b"tok-1"), input=b"to", capture_output=True)
try:
    fence.pipe_argv(["x"], "V", b"x" * (fence.PIPE_MAX + 1)); big = "ran"
except fence.FenceError:
    big = "refused"
print(r.stdout.decode(), "tok-1" in " ".join(argv), short.returncode, big)
PY
)" "[tok-1]the prompt
 False 70 refused" "pipe_argv(): the login read off stdin onto a pipe the CLI's variable names, the rest of stdin the CLI's own; never in argv; a login ending short exits 70; one past PIPE_MAX refused (sudo passes no descriptor above 2)"
check "$(F <<'PY'
print([fence._login_file(p) for p in ("/b/hm/.codex/auth.json", "/b/hm/.gemini/antigravity-cli/" + fence.AGY_SIGNIN_FILE,
                                      "/b/hm/.codex/config.toml", "/b/copy/auth.json")])
PY
)" "[True, True, False, False]" "share_box's login files: Codex's auth.json and agy's sign-in, held read-only but never denied delete, so F7's withdrawal as the arm's user removes them"
check "$(U <<PY
import os
h = fence._common().host_name()
open("$UK", "w").write(h + ":nobody\n"); open("$UC/regatta/fleet-ssh", "w").write(h + "-x:nobody@localhost\n")
try:
    fence.arm_user("agy"); out = ["ran"]
except fence.FenceError as e:
    out = ["builder" in str(e) and "dedicated" in str(e)]
os.remove("$UC/regatta/fleet-ssh"); os.remove("$UK")
os.makedirs("$T/bhome/Library/Keychains"); open("$T/bhome/" + fence.BUILDER_KC, "w").close()
out += [bool(fence.builder_why("antigravity")), bool(fence.builder_why("nobody", "$T/bhome")), fence.builder_why("nobody", "$T")]
marked = []
for i, mark in enumerate(fence.BUILDER_MARKS):
    home = "$T/mhome%d" % i
    os.makedirs(os.path.dirname(os.path.join(home, mark)), exist_ok=True); open(os.path.join(home, mark), "w").close()
    marked.append(bool(fence.builder_why("nobody", home)))
out += [bool(fence.builder_why("codex")), len(marked) == 3 and all(marked)]
open("$UC/regatta/fleet-ssh", "wb").write(b"h-codex:codex@localhost\n\xff\xfe\n")
w = fence.builder_why("nobody") or ""
out.append("does not read" in w)
os.remove("$UC/regatta/fleet-ssh")
print(out)
PY
)" "[True, True, True, None, True, True, True]" \
  "arm_user(): a builder host's user is refused — its vendor's name (codex too), the fleet's ssh alias for it, a builder keychain, codex's login or gh's in its home — never shared with the arm (the landing review's S1); a fleet-ssh that does not read refuses, never skips (the build review's round 2)"
check "$(U <<PY
import os, pwd
h = fence._common().host_name()
nob = pwd.getpwnam("nobody")
out = [bool(fence._privileged_group("x-arm", 0)), fence._privileged_group("nobody", nob.pw_gid)]
open("$UK", "w").write(h + ":nobody\n"); fence._ARM_USER_OK.clear()
real = fence._privileged_group
fence._privileged_group = lambda n, g: "admin"
try:
    fence.arm_user("agy"); out.append("ran")
except fence.FenceError as e:
    out.append("admin" in str(e))
fence._privileged_group = real; os.remove("$UK")
print(out)
PY
)" "[True, None, True]" \
  "arm_user(): a user in wheel, admin, sudo or root (primary or listed) is refused — a system group's name given to council-arm-user made it the arm's primary group (the build review's round 3)"
BH="$M/../wharf-runs/bin/builder-host"
if [ -f "$BH" ]; then
  check "$(F <<PY
import ast
tree = ast.parse(open("$BH").read())
vendors = [ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
           and any(getattr(t, "id", None) == "VENDORS" for t in n.targets)]
names = set(vendors[0]) if vendors else set()
print(bool(names) and names <= set(fence.BUILDER_USERS))
PY
)" "True" "  fence.BUILDER_USERS names every builder-host vendor (a builder's user is named for its vendor)"
fi
check "$(U <<'PY'
calls = []
real = fence.subprocess.run
def counting(argv, *a, **k):
    calls.append(argv[-1]); return real(argv, *a, **k)
fence.subprocess.run = counting
k = fence._common().CONFIG / fence.ARM_USER_KEY
k.write_text(fence._common().host_name() + ":nobody\n")
fence._ARM_USER_OK.clear(); fence.arm_user("agy"); fence.arm_user("agy"); fence.arm_user("agy")
k.unlink()
print(calls.count("/usr/bin/true"))
PY
)" "1" "  sudo -n asked once per process, not at every agy start (the landing review's S2)"
check "$(U <<'PY'
import os
print(fence.sudo_as("nobody", ["/x", "y"], {"B": "2", "A": "1"})[1:], fence.sudo_as("u", ["z"])[1:])
print(fence.wrap_as(["agy", "-p"], "/p.sb", "nobody", {"HOME": "/h"})[5:])
os.environ["REGATTA_UNATTENDED"] = "dispatch"
print(fence.sudo_bin())
PY
)" "['-n', '-u', 'nobody', '--', '/usr/bin/env', '-i', 'A=1', 'B=2', '/x', 'y'] ['-n', '-u', 'u', '--', 'z']
['/usr/bin/env', '-i', 'HOME=/h', '/usr/bin/sandbox-exec', '-f', '/p.sb', 'agy', '-p']
/usr/bin/sudo" "sudo_as() and wrap_as(): never asking, the environment from nothing (sudo keeps HOME); a stand-in sudo for an attended suite only"
mkdir -p "$T/f7"
check "$(F <<PY
import os, socket
a = "$T/f7/auth-trigger.json"; open(a, "w").write("x")
c = fence.Credential("codex", files=[a])
p = fence.Proxy(["flags.test", "signin.test"], on_vendor=c.withdraw, trigger=["signin.test", "elsewhere.test"]); port = p.start()
def ask(req):
    s = socket.create_connection(("127.0.0.1", port)); s.sendall(req); out = s.recv(400).decode().split("\r\n")[0]; s.close()
    return out.split(" ")[1], os.path.exists(a)
print(ask(b"CONNECT flags.test:443 HTTP/1.1\r\n\r\n"), ask(b"CONNECT signin.test:443 HTTP/1.1\r\n\r\n"), p.withdrawal["host"])
p.stop()
try:
    fence.Proxy(["a.test"], trigger=["b.test"]); print("built")
except fence.FenceError:
    print("refused")
print(set(fence.SIGNIN_HOSTS["agy"]) <= set(fence.VENDOR_HOSTS["agy"]), "antigravity-unleash.goog" in fence.SIGNIN_HOSTS["agy"],
      sorted(set(fence.VENDOR_HOSTS["agy"]) - set(fence.SIGNIN_HOSTS["agy"])))
PY
)" "('403', True) ('403', False) signin.test
refused
True False ['antigravity-unleash.goog']" "F7's trigger: a vendor host it signs nothing to (agy 1.4.10's flag host, probe U3) leaves the login; the first sign-in host withdraws it; agy's is every vendor host but that one (the landing review's S2)"
echo "what the arm's user wrote, read back (the council-agy-log brief): F7's scan and read_arm_file"
# the runner's own read of the arm's state refused in-process (a stand-in sudo cannot switch user, and a PATH stub
# never simulates a refused read: AGENTS.md, Traps); the stand-in sudo's read runs in a process of its own, unrefused
cat > "$T/refuse.py" <<'PY'
import errno, os
def refuse(real, word):
    def refusing(*a, **k):
        p = a[0] if a else k.get("path")
        if isinstance(p, (str, bytes)) and word in os.fsdecode(p):
            raise PermissionError(errno.EACCES, "Permission denied", p)
        return real(*a, **k)
    return refusing
os.open = refuse(os.open, "/.gemini/")
# a folder the arm's user closed to the runner: neither listed nor passed (os.walk lists by scandir; isfile and islink stat)
os.scandir, os.stat, os.lstat = (refuse(f, "/closed") for f in (os.scandir, os.stat, os.lstat))
PY
check "$(F <<PY
exec(open("$T/refuse.py").read())
fd = os.open(path="$T/keyword-read", flags=os.O_CREAT | os.O_WRONLY, mode=0o600)
os.close(fd)
print(os.stat(path="$T/keyword-read").st_size, os.lstat(path="$T/keyword-read").st_size)
try:
    os.open(path="$T/.gemini/denied", flags=os.O_RDONLY)
except PermissionError:
    print("refused")
PY
)" "0 0
refused" "the read-refusal stand-in forwards keyword paths and still refuses the arm's state"
AB=box/h   # the arm's scratch HOME, by a short name (the publish gate reads a folder called home as a home path)
mkdir -p "$T/rd/arm/$AB/.gemini/antigravity-cli"; : > "$T/sudo.log"; rd0=$fails
# its stderr kept, and printed with the stand-in sudo's words on a red: main's nightly 2026-11-11 failed both cases below on
# a runner Mac with no line of why (nightly-red-1111)
check "$(U 2> "$T/rd.err" <<PY
import os, sys
sys.stderr.write("diag: python %s, hook_python %s, sudo %s\n" % (sys.version.split()[0], fence.hook_python(), fence.sudo_bin()))
d = "$T/rd/arm"; g = d + "/$AB/.gemini/antigravity-cli"; S = "SECRET-" + "klmnopqrst" * 6
open(g + "/cli.log", "w").write("refreshed: " + S); os.chmod(g + "/cli.log", 0o600)
open(g + "/state.pb", "w").write("nothing of it")
os.symlink(g + "/state.pb", g + "/link.log")
os.makedirs(d + "/$AB/closed/brain"); open(d + "/$AB/closed/brain/notes.md", "w").write("kept: " + S)
import socket
here = os.getcwd(); os.chdir(d + "/$AB/closed/brain")   # bound by a relative name: macOS caps a socket path near 104 bytes
sock = socket.socket(socket.AF_UNIX); sock.bind("agent.sock"); os.chdir(here)
# Load the pathlib accessor before os.stat becomes a Python stand-in. On Python 3.9 a lazy import
# stores that stand-in as a bound method and passes it an extra self, so the core lookup in sudo_bin
# raises TypeError before any read-as-user runs. Simulate permission errors alone.
fence._common()
exec(open("$T/refuse.py").read())
c, r = fence.Credential("agy", secrets=[S], user="nobody"), fence.Credential("agy", secrets=[S])
print(sorted(c.scan([d])), c.unread, r.scan([d]), r.unread)
# why each read as the user went as it did, for the printout on a red (stderr: never compared)
sys.stderr.write("diag: read_as %r, list_as %r\n" % (fence.read_as("nobody", g + "/cli.log")[1], fence.list_as("nobody", d + "/$AB/closed")))
print(fence.read_arm_file(g + "/cli.log", "nobody")[0] == ("refreshed: " + S).encode(), fence.read_arm_file(g + "/gone.log", "nobody"),
      fence.read_arm_file(d + "/gone.log"), fence.read_arm_file(g + "/cli.log"), fence.read_arm_file(g + "/link.log", "nobody"))
os.environ["SUDO_STAND_IN_FAIL"] = "1"
f = fence.Credential("agy", secrets=[S], user="nobody")
summary, bad = fence.f7(f, roots=[d])
print(sorted(f.unread), summary["files_unread"], [b for b in bad if "did not read" in b] == bad and len(bad))
PY
)" "['$AB/.gemini/antigravity-cli/cli.log', '$AB/closed/brain/notes.md'] [] [] []
True (None, 'missing') (None, 'missing') (None, 'Permission denied') (None, 'not a plain file')
['$AB/.gemini/antigravity-cli/cli.log', '$AB/.gemini/antigravity-cli/state.pb', '$AB/closed/'] 3 1" \
  "a file the arm's user wrote 0600 and the runner may not read: read as that user, so F7 finds the login in agy's log, and in a folder the runner may not list, listed as that user (the build review's round 1); one gone reads as missing, never a crash; a link is no plain file; a socket there is no file, on either road (the build review's round 2); a file or folder that does not read even as the user fails the arm, never skipped unsaid (the runner's road keeps its skip)"
check "$(grep -c -- '^-n -u nobody -- /usr/bin/env -i LANG=C PATH=/usr/bin:/bin [^ ]*python[0-9.]* -I -c import errno' "$T/sudo.log")" "8" \
  "  each read as the user (two by the scan, three by the helper, two refused, one for a red's printout): sudo -n, an environment from nothing, our hook's interpreter isolated, the path an argument (no shell)"
if [ "$fails" != "$rd0" ]; then
  echo "    its stderr, last 30 lines:"; tail -30 "$T/rd.err" | sed 's/^/    | /'
  # each call's first line whole: a macOS interpreter path runs near 100 characters, and the script's first words
  # (read_as's import errno, list_as's import os) come after it
  echo "    the stand-in sudo's calls ($(grep -c '^-n ' "$T/sudo.log") of $(wc -l < "$T/sudo.log" | tr -d ' ') lines), each its first line:"
  grep '^-n ' "$T/sudo.log" | sed 's/^/    | /'
fi
if [ -n "$FENCE" ]; then
  PT=/private/tmp   # the root council's run dirs sit in (open_way wants one any account passes)
  R=$(mktemp -d "$PT/fence-user-XXXXXX") && [ -n "$R" ] && R=$(cd "$R" && pwd -P) || exit 2
  chmod 700 "$R"
  UB="$R/arms/agy/box"; UH="$UB/home"; mkdir -p "$UB/copy/sub" "$UH/.gemini/config" "$UB/hook" "$UB/tmp"
  echo readme > "$UB/copy/sub/README.md"; echo '{}' > "$UH/.gemini/config/hooks.json"; echo hook > "$UB/hook/agy_hook.py"
  check "$(U <<PY
import subprocess
fence.share_box("$UB", "nobody", ro=["$UH/.gemini/config/hooks.json", "$UB/hook/"], top="$R")
open("$UB/copy/sub/new.txt", "w").write("made after")
def ace(p, d=False):
    out = subprocess.run(["/bin/ls", "-led" if d else "-le", p], capture_output=True, text=True).stdout
    return [l.split(": ", 1)[1] for l in out.splitlines() if "user:nobody" in l]
f, ro, h, new, top = ace("$UB/copy/sub/README.md"), ace("$UH/.gemini/config/hooks.json"), ace("$UB/hook", True), ace("$UB/copy/sub/new.txt"), ace("$R", True)
allow = lambda xs: [x for x in xs if " allow " in x][0]   # a deny entry sorts first
print("write" in allow(f), "write" in allow(ro), "add_file" in allow(h), "inherited" in allow(new) and "write" in allow(new), top)
print("file_inherit" in ace("$UB", True)[0], ace("$R/arms/agy", True))
print(any(x.startswith("user:nobody deny ") and "delete" in x and "write" in x for x in ro),
      any(x.startswith("user:nobody deny ") and "delete_child" in x for x in h), ace("$UH/.gemini", True)[:1])
PY
)" "True False False True ['user:nobody allow search']
True ['user:nobody allow search']
True True ['user:nobody deny delete']" \
    "share_box(): the box read and written by the user and inherited by what is made there; our hook and the configs read-only and held in place at the OS too (a deny on each and on the folders above them); the way to it search only"
  check "$(U <<PY
import os
print(fence.box_user("$UB"), fence.box_user("$R/arms/agy/nobox"), fence.box_user("$R/nothing/box"))
open("$R/arms/agy/box-user", "w").write("bad name;\n"); print(fence.box_user("$UB") is fence.BOX_USER_BAD)
os.remove("$R/arms/agy/box-user"); os.symlink("$T/no-such", "$R/arms/agy/box-user"); print(fence.box_user("$UB") is fence.BOX_USER_BAD)
os.remove("$R/arms/agy/box-user"); open("$R/arms/agy/box-user", "w").write("nobody\n")
PY
)" "nobody nobody None
True
True" "box_user(): the user a box was shared to is read from the file share_box wrote beside it, never from today's config; none where there is no file; one there that does not read (an odd name, a link) is BAD, never the runner's road (the landing review's S1)"
  mkdir -p "$R/bad/box/a"; echo x > "$R/bad/box/a/f"; echo 'bad name;' > "$R/bad/box-user"; : > "$T/sudo.log"
  check "$(U 2>/dev/null <<PY
import os
fence.drop_box("$R/bad/box", shared=True)
print(os.path.isfile("$R/bad/box/a/f"))
PY
)/$(wc -l < "$T/sudo.log" | tr -d ' ')" "True/0" \
    "drop_box(): a box-user that does not read leaves the box as it is — no keychain call, no rm as anyone (the landing review's S1)"
  rm -r -f "${R:?}/bad"
  mkdir -p "$R/tmpdir/agy-build.x/a"; echo x > "$R/tmpdir/agy-build.x/a/f"; ln -s /etc/hosts "$R/tmpdir/box-user"; : > "$T/sudo.log"
  check "$(U 2>/dev/null <<PY
import os
fence.drop_box("$R/tmpdir/agy-build.x")
print(os.path.exists("$R/tmpdir/agy-build.x"))
PY
)/$(wc -l < "$T/sudo.log" | tr -d ' ')" "False/0" \
    "drop_box() not told the box was shared (agybuild's, straight in TMPDIR): a box-user planted beside it is never read, the runner's road removes the box (the second landing review)"
  rm -r -f "${R:?}/tmpdir"
  mkdir -p "$R/raise/box"; echo nobody > "$R/raise/box-user"
  check "$(U 2>/dev/null <<PY
def boom(*a, **k):
    raise RuntimeError("the core did not import")
fence.sudo_as = boom
fence.drop_box("$R/raise/box", shared=True); print("returned")
c = fence.Credential("agy", files=["$R/raise/tok"], user="nobody"); print(c.withdraw()["why"])
PY
)" "returned
as nobody: RuntimeError" "drop_box() and Credential.withdraw() on the user's road never raise: a failure building sudo's words is reported, the box left (the landing review's S2)"
  rm -r -f "${R:?}/raise"
  mkdir -p "$T/run2/arms"
  check "$(U <<PY
def why(top):
    try:
        fence.open_way("$UB", "nobody", top); return "opened"
    except fence.FenceError as e:
        return "not under" if "not under" in str(e) else str(e)[:60]
print(why("$T/run2"), why("$T"), why("$R"))
PY
)" "not under not under opened" "open_way(): only up to the run dir the box is in"
  mkdir -p "$T/run3/arms/agy/box"
  check "$(U <<PY
try:
    fence.open_way("$T/run3/arms/agy/box", "nobody", "$T/run3"); print("opened")
except fence.FenceError as e:
    print("cannot pass" in str(e))
PY
)" "True" "  never a run dir in a folder the user cannot pass (the runner's temp folder, a home): no search right is put on it"
  mkdir -p "$T/agydist/res" "$HD/.local/bin"; printf '#!/bin/sh\necho stand-in\n' > "$T/agydist/agy-bin"; echo r > "$T/agydist/res/x"
  ln -s res/x "$T/agydist/link"; cp "$T/agydist/agy-bin" "$HD/.local/bin/agy-home"; chmod +x "$T/agydist/agy-bin" "$HD/.local/bin/agy-home"
  check "$(U <<PY
import os, subprocess
ace = lambda p: [l.split(": ", 1)[1] for l in subprocess.run(["/bin/ls", "-led", p], capture_output=True, text=True).stdout.splitlines() if "nobody" in l]
run, read = fence.stage_install("$T/agydist/agy-bin", "$R/arms/agy", "nobody")
print(fence.install_dir("$R/arms/agy") == "$R/arms/.agy.install", run == "$R/arms/.agy.install/agydist/agy-bin", read == "$R/arms/.agy.install/agydist")
print(open(run).read() == open("$T/agydist/agy-bin").read(), os.path.isfile(read + "/res/x"), os.path.islink(read + "/link"), ace(run), ace(read + "/res"))
try:
    fence.stage_install("$T/agydist/agy-bin", "$R/arms/agy", "nobody"); print("reused")
except fence.FenceError:
    print("refused")
run2, read2 = fence.stage_install("$HD/.local/bin/agy-home", "$R/arms/agy2", "nobody")
print(run2 == read2 == "$R/arms/.agy2.install/agy-home", os.listdir("$R/arms/.agy2.install"))
fence.unstage_install("$R/arms/agy2"); print(os.path.exists("$R/arms/.agy2.install"))
os.makedirs("$R/arms/.agy3.install/dist/res"); open("$R/arms/.agy3.install/dist/res/f", "w").close(); os.chmod("$R/arms/.agy3.install/dist/res", 0o555)
fence.unstage_install("$R/arms/agy3"); print(os.path.exists("$R/arms/.agy3.install"))
PY
)" "True True True
True True True ['user:nobody allow read,execute,readattr,readextattr,readsecurity'] ['user:nobody allow list,search,readattr,readextattr,readsecurity']
refused
True ['agy-home']
False
False" \
    "stage_install(): the CLI cloned beside the arm's dir, never in it (F7's scan reads that whole), read and run by the user, never written; the same files as install_of's road (its whole folder, links as links, or a home's binary alone); a folder there already refused (the landing review's S2)"
  : > "$T/sudo.log"
  echo "render-src" > "$T/render_file"
  check "$(U <<PY
import os, subprocess
ace = lambda p: [l.split(": ", 1)[1] for l in subprocess.run(["/bin/ls", "-led", p], capture_output=True, text=True).stdout.splitlines() if "nobody" in l]
root = fence.stage_render("$R/arms/agy_r", ["$T/render_file"], "nobody")
print(root == fence.render_dir("$R/arms/agy_r") == "$R/arms/.agy_r.render",
      open(root + "/render_file").read().strip(),
      all(os.path.isdir(root + "/" + s) for s in ("private", "home", "tmp")),
      ace(root), ace(root + "/render_file"), ace(root + "/private"))
try:
    fence.stage_render("$R/arms/agy_r", ["$T/render_file"], "nobody"); print("reused")
except fence.FenceError:
    print("refused")
fence.unstage_render("$R/arms/agy_r", user="nobody")
print(os.path.exists(root))
PY
)/$(grep -c -- '-n -u nobody -- /bin/rm -rf ' "$T/sudo.log")" "True render-src True ['user:nobody allow list,search,readattr,readextattr,readsecurity'] ['user:nobody allow read,readattr,readextattr,readsecurity'] ['user:nobody allow list,add_file,search,delete,add_subdirectory,delete_child,readattr,writeattr,readextattr,writeextattr,readsecurity,file_inherit,directory_inherit']
refused
False/1" \
    "stage_render()/unstage_render(): files and private, home, tmp folders staged beside the arm's dir, ACLs for the user, reused dir refused, unstage removes rw as the user first"
  : > "$T/sudo.log"
  check "$(U <<PY
p = fence.write_profile("$R/arms/agy/arm.sb", fence.profile("$UB", None, ro=["$UH/.gemini/config/hooks.json", "$UB/hook/"]))
bad = fence.probe(p, "$UB", None, ro=["$UH/.gemini/config/hooks.json", "$UB/hook/"], holders={}, user="nobody")
print("a signal to a process outside: allowed to nobody by the OS (no seatbelt)" in bad,
      "read $HD: allowed to nobody by the OS (no seatbelt)" in bad, [b for b in bad if "allowed inside" in b or "refused inside" in b])
PY
)/$(grep -c -- '-n -u nobody -- /usr/bin/env -i .*/usr/bin/sandbox-exec -f' "$T/sudo.log")" "True True []/1" \
    "probe() as the user: inside through sudo and env -i; a sudo that never switched user is caught by the OS's wall (the runner's home and process allowed with no seatbelt)"
  check "$(grep -c -- '^-n -u nobody -- /bin/launchctl remove dev.220labs.fence-probe-' "$T/sudo.log")" 1 \
    "  the launchd case's job, submitted as the user, is removed as the user too (the build review's round 1)"
  mkdir -p "$T/cfgdir"
  check "$(U <<PY
import os
os.environ["CLAUDE_CONFIG_DIR"] = "$T/cfgdir"
strict = fence.write_profile("$R/arms/agy/strict.sb", fence.profile("$UB", None, ro=["$UH/.gemini/config/hooks.json", "$UB/hook/"]))
loose = fence.write_profile("$R/arms/agy/loose.sb", fence.profile("$UB", None, reads=["$HD", "$T/cfgdir"], ro=["$UH/.gemini/config/hooks.json", "$UB/hook/"]))
real = fence.wrap_as
fence.wrap_as = lambda argv, prof, user, env: real(argv, strict, user, env)
bad = fence.probe(loose, "$UB", None, ro=["$UH/.gemini/config/hooks.json", "$UB/hook/"], holders={}, user="nobody")
print("read $HD: allowed inside the seatbelt (as the runner)" in bad, "read \$CLAUDE_CONFIG_DIR: allowed to nobody by the OS (no seatbelt)" in bad,
      "read \$CLAUDE_CONFIG_DIR: allowed inside the seatbelt (as the runner)" in bad, [b for b in bad if "allowed inside" in b and "as the runner" not in b])
PY
)" "True True True []" \
    "  the walled cases run under the profile as the runner too: a seatbelt that stopped refusing the runner's home is caught though the user's run held; the config dir's case is walled whatever its name (the landing review's S2)"
  check "$(U <<PY
import os
os.environ["SUDO_STAND_IN_FAIL"] = "1"
print(fence.user_holders("nobody"), fence.probe("$R/arms/agy/arm.sb", "$UB", None, user="nobody")[0][:44])
del os.environ["SUDO_STAND_IN_FAIL"]
h = fence.user_holders("nobody"); print(isinstance(h, dict) and all(isinstance(v, int) for v in h.values()))
print(fence.holders_why({"X_TOKEN": 1}, "nobody")[:40])
PY
)" "{\"(nobody's processes did not read: exit 1)\": 1} processes of the arm's user nobody hold cred
True
processes of the arm's user nobody hold " "user_holders(): the user's processes, scanned as the user; a scan that does not answer is a holder, and the probe refuses"
  : > "$T/sudo.log"; echo t > "$UB/tok"
  check "$(U <<PY
import os
c = fence.Credential("agy", files=["$UB/tok"], user="nobody")
w = c.withdraw()
print(w["ok"], w["left"], os.path.exists("$UB/tok"))
PY
)/$(grep -c -- "^-n -u nobody -- /bin/rm -f -- $UB/tok\$" "$T/sudo.log")" "True [] False/1" \
    "Credential.withdraw() as the arm's user: its folders in the box are its to swap for a link, so the runner never unlinks there (the build review's round 1)"
  check "$(U <<'PY'
import subprocess, time
p = subprocess.Popen(["/bin/sh", "-c", "/bin/sleep 30 & /bin/sleep 31"], start_new_session=True)
time.sleep(0.5)
fence.kill_as("nobody", p.pid)
p.wait(10)
time.sleep(0.3)
print(p.returncode, subprocess.run(["/bin/ps", "-o", "pid=", "-g", str(p.pid)], capture_output=True, text=True).stdout.split())
PY
)" "-9 []" "kill_as(): the arm's whole process group killed as the user (the runner's killpg reaches only its sudo: probe U1)"
  mkdir -p "$R/drop/box/a"; echo x > "$R/drop/box/a/f"; chflags uchg "$R/drop/box/a/f"; : > "$T/sudo.log"
  check "$(U <<PY
import os
fence.drop_box("$R/drop/box", user="nobody")
print(os.path.exists("$R/drop/box"), [x.startswith("box.closed-") for x in os.listdir("$R/drop")])
PY
)/$(grep -c -- '-n -u nobody -- /bin/rm -rf .*/drop/box.closed-' "$T/sudo.log")" "False [True]/1" \
    "drop_box(): what the runner could not remove goes to the user's rm -rf, on the box it renamed out of the arm's reach"
  check "$(U <<PY
import subprocess
ace = lambda p: [l.split(": ", 1)[1] for l in subprocess.run(["/bin/ls", "-led", p], capture_output=True, text=True).stdout.splitlines() if "nobody" in l]
before = ace("$R"), ace("$R/arms")
fence.close_way("$R/arms/agy", "nobody", "$R"); fence.close_way("$R/arms/agy", "nobody", "$R")
print(before, ace("$R"), ace("$R/arms"), ace("$R/arms/agy"), any("file_inherit" in x and " allow " in x for x in ace("$UB")))
PY
)" "(['user:nobody allow search'], ['user:nobody allow search']) [] [] [] True" \
    "close_way(): the search entries open_way put on the run dir and the folders down to the arm's taken off again, twice harmlessly; the box's own entries untouched (the landing review's S2)"
  chflags -R nouchg "$R" 2>/dev/null; rm -rf "${R:?}"; R=""
fi

check "$(F <<PY
import io, contextlib, subprocess
r = fence._acl_reason("chmod: Failed to set ACL on file '/x/arms/codex/box/copy/a b/" + "x" * 300 + "': Invalid argument\n")
print(r.split(" (")[0], "|", r.endswith("x" * 300 + ")"))
print(fence._acl_reason("chmod: Failed to set ACL on file '/x/a b': No such file or directory\n").split(" (")[0])
real = fence.subprocess.run
def stand_in(rcs):
    calls = []
    def run(argv, **kw):
        calls.append(list(argv))
        rc = rcs[len(calls) - 1]
        return subprocess.CompletedProcess(argv, rc, "", "" if not rc else "chmod: Failed to set ACL on file '/x/f': Invalid argument\n")
    return run, calls
out = []
for rcs in ([1, 0], [1, 1]):
    fence.subprocess.run, calls = stand_in(rcs)
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        try:
            fence._acl(["/x/f"], "user:acct-a allow read"); res = "passed"
        except fence.FenceError as e:
            res = str(e)
    out.append("%s %d %s %d" % (res, len(calls), calls[0] == calls[-1], err.getvalue().count("failed once, run again")))
fence.subprocess.run = real
print(" / ".join(out))
PY
)" "Failed to set ACL on file: Invalid argument | True
Failed to set ACL on file: No such file or directory
passed 2 True 1 / chmod +a 'user:acct-a': Failed to set ACL on file: Invalid argument (/x/f) 2 True 1" \
  "_acl(): a refusal keeps chmod's reason ahead of a long path (a U+2028 in it too), and a refused batch runs once more, the same paths, said on stderr: a pass then lands, a second refusal refuses the arm (the codex arm, 2026-11-30)"

if [ "$(uname)" = Darwin ]; then
  ME="$(id -un)"
  check "$(F <<PY
import io, contextlib, os
d = "$T/aclr"; os.makedirs(d, exist_ok=True); open(d + "/f", "w").close()
err = io.StringIO()
with contextlib.redirect_stderr(err):
    fence._acl([d + "/f"], "user:$ME allow read")
    try:
        fence._acl([d + "/missing"], "user:$ME allow read"); out = "not refused"
    except fence.FenceError as e:
        out = str(e).split(" (")[0]
print(out, "|", err.getvalue().count("failed once, run again"))
PY
)" "chmod +a 'user:$ME': Failed to set ACL on file: No such file or directory | 1" \
    "_acl() with macOS's chmod: a path gets its entry, a missing one is run once more and refused with chmod's reason"
fi

[ "$fails" -eq 0 ] && echo "fence: all ok" || echo "fence: $fails failed"
[ "$fails" -eq 0 ]
