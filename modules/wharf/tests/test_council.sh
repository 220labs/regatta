#!/usr/bin/env bash
# Tests for bin/council: run, examine, review and receipt against stand-ins for claude, codex, agy, lighthouse's
# account and dispatch's --cap — no model is called. Since the isolation design's S1 every arm runs under the
# core's fence (hooks/fence.py): a seatbelt over its box, a proxy as its door, a scratch home, an environment
# from an allowlist, the record read from its CLI's own log. On macOS the stand-ins run under the real seatbelt
# and report what they saw — their cwd, argv, environment, a read outside, a write to a read-only config, the
# per-run keychain, our agy hook's answer — as events in the log council keeps; elsewhere every arm is refused,
# and that refusal is the case. The Codex arm goes through the real bin/harness of wharf-runs beside this module,
# its shell on. F7: each stand-in makes its first request to its vendor's host through the proxy, as the real CLIs
# do (the name never resolves offline: the proxy withdraws before it resolves), and reports what of its login it
# still finds after; one that never asks, rewrites its login or leaks it into its log or paper fails its arm. A
# confidential or torn registry, a guarded home, an unattended --approved, a run dir inside ~, a commit holding
# an env file, a feature Codex has on that no one judged, a tool the start did not allow, a step outside our
# hook's list, agy's empty SUCCESS and a paper holding a token's shape each refuse, fail or hold back what they
# concern.
#   bash modules/wharf/tests/test_council.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
unset CLAUDE_UNATTENDED REGATTA_UNATTENDED AUTOFINISH_CALLER_UNATTENDED CLAUDE_CODE_DISABLE_BACKGROUND_TASKS CLAUDE_CODE_SESSION_ID CLAUDE_CONFIG_DIR \
      CODEX_HOME REGATTA_COUNCIL_ARM CLAUDE_CODE_OAUTH_TOKEN ANTHROPIC_API_KEY
for v in $(env | sed -n 's/^\(GATE_[A-Z0-9_]*\)=.*/\1/p; s/^\(DISPATCH_[A-Z0-9_]*\)=.*/\1/p; s/^\(STUB_[A-Z0-9_]*\)=.*/\1/p'); do unset "$v"; done
B="$(cd "$(dirname "$0")/../bin" && pwd)"
M="$(cd "$B/.." && pwd)"
# F4's start probe reads every process of this user (finding 1): the session running this suite holds its
# own token, so a stand-in names none (fence.sh has the live read's cases)
HB="$M/../wharf-runs/bin/harness"
FENCE_PY="$M/../regatta/hooks/fence.py"
T=$(mktemp -d "${TMPDIR:-/tmp}/council-test-XXXXXX"); T=$(cd "$T" && pwd -P)
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
: > "$T/holders-none"; export REGATTA_FENCE_HOLDERS="$T/holders-none"
KC="$T/home"/Library/Keychains/login.keychain-db
UT=""   # the user-road block's run root, under /private/tmp (fence.open_way): the trap removes it too
trap '[ -f "$KC" ] && /usr/bin/security delete-keychain "$KC" 2>/dev/null; [ -n "$UT" ] && rm -r -f "${UT:?}"; chmod -R u+w "$T" 2>/dev/null; rm -rf "$T"' EXIT
fails=0
hasnt() { broke hasnt "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  FAIL $3: has [$2]"; fails=$((fails+1)); else echo "  ok   $3"; fi; }
jget()  { python3 -c "import json,sys; d=json.load(open(sys.argv[1])); print($2)" "$1"; }
mode_of() { python3 -c 'import os,sys; print(oct(os.stat(sys.argv[1]).st_mode & 0o777))' "$1"; }
stub()  { python3 -c 'import json,sys
for l in open(sys.argv[1]):
    try: e = json.loads(l)
    except ValueError: continue
    if isinstance(e, dict) and e.get("type") == "stub": print(eval(sys.argv[2], {"d": e})); break' "$1" "$2"; }

FENCE=""; [ "$(uname)" = Darwin ] && [ -x /usr/bin/sandbox-exec ] && FENCE=1
[ -f "$HB" ] && HAVE_HARNESS=1 || HAVE_HARNESS=""
export REGATTA_CONFIG="$T/config" HOME="$T/home" GIT_CONFIG_GLOBAL="$T/gitconfig"
HD="$T/home"   # the suite's HOME, by a name the publish gate reads as no home path (finding 6: never a bare HOME)
BH=box/home   # an arm's scratch HOME under its run dir, likewise
mkdir -p "$(cfg_own regatta)" "$(cfg_own wharf-runs)" "$HOME" "$T/bin" "$T/runs"
(cd "$M/../.." && pwd -P) > "$(cfg_own home)"
echo Sam > "$(cfg_own regatta/owner)"
echo laptop > "$(cfg_own regatta/laptop)"
echo "$T/logs" > "$(cfg_own regatta/log-dir)"
echo "$T/projects" > "$(cfg_own regatta/projects)"
echo oss-thing > "$(cfg_own wharf-runs/public-repos)"
printf '[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n' > "$GIT_CONFIG_GLOBAL"
export CLAUDE_REPOS_JSON="$T/repos.json"
echo '{"repos": {"site": {}}, "scopes": {"work": {"file": "w.code-workspace", "repos": ["site"]}}}' > "$CLAUDE_REPOS_JSON"
export COUNCIL_TMP="$T/runs" COUNCIL_CLAUDE="$T/bin/claude" COUNCIL_AGY="$T/bin/agy" COUNCIL_ACCOUNT="$T/bin/account" HARNESS_ACCOUNT="$T/bin/account" \
       HARNESS_CODEX="$T/bin/codex" HARNESS_DISPATCH="$T/bin/dispatch" HARNESS_RUNS_DIR="$T/hruns" HARNESS_START_WAIT=8 \
       HARNESS_HOST=laptop GATE_LOG="$T/gate.jsonl" CALLS="$T/calls" STUB_CALLS="$T/calls" STUB_FEATURES="$T/features.txt" \
       COUNCIL_FENCES_STATE="$T/fences-state.json"

# the logins the scratch homes copy: a Claude sign-in, Codex's auth.json, agy's state; a key the arms must not read
mkdir -p "$HD/.claude" "$HD/.codex" "$HD/.gemini/antigravity-cli" "$HD/.ssh"
# synthetic logins, each value an argument of its own (the publish gate reads a key beside its value as a credential)
printf '{"claudeAiOauth": {"accessToken": "%s"}}' STANDIN-CLAUDE-FILE-TOKEN-1 > "$HD/.claude/.credentials.json"
printf '{"oauthAccount": {"emailAddress": "sam@example.com"}}' > "$HD/.claude.json"
printf '{"tokens": {"access_token": "%s"}}' STANDIN-CODEX-ACCESS-TOKEN-1 > "$HD/.codex/auth.json"
printf '{"colorScheme": "dark"}' > "$HD/.gemini/antigravity-cli/settings.json"
echo KEY-THAT-STAYS-HOME > "$HD/.ssh/id_test"
if [ -n "$FENCE" ]; then
  # agy's item in a keychain of the suite's own, under its HOME (the search list follows HOME: record P3)
  mkdir -p "$HD/Library/Keychains"
  /usr/bin/security create-keychain -p t "$KC" && /usr/bin/security set-keychain-settings "$KC" \
    && /usr/bin/security add-generic-password -s gemini -a antigravity -w STAND-IN-AGY-ITEM "$KC" \
    && /usr/bin/security add-generic-password -s "Claude Code-credentials" -a "$USER" -w "$(printf '{"claudeAiOauth": {"accessToken": "%s"}}' STANDIN-CLAUDE-KEYCHAIN-TOKEN)" "$KC"
fi
python3 - "$FENCE_PY" "$STUB_FEATURES" <<'PY'
import sys
from importlib.machinery import SourceFileLoader
f = SourceFileLoader("fence", sys.argv[1]).load_module()
with open(sys.argv[2], "w") as o:
    for n in sorted(set(f.CODEX_FEATURES) - set(getattr(f, "CODEX_DEFAULT_OFF", ()))):
        o.write("%-40s stable             true\n" % n)
PY

# the home repo: a contract, a named file, two commits on main and one on a branch
H="$T/projects/site"; mkdir -p "$H/docs"
printf '# site\n\n' > "$H/AGENTS.md"
printf 'the design note\nsecond line\n' > "$H/docs/note.md"
mkdir -p "$H/bin"; printf '#!/bin/sh\n' > "$H/bin/tool"; chmod +x "$H/bin/tool"
git -C "$H" init -q -b main && git -C "$H" add -A && git -C "$H" commit -qm one
echo more >> "$H/docs/note.md"; git -C "$H" commit -qam two
git -C "$H" checkout -qb claude/laptop/2026-10-27-x && echo change > "$H/new.txt" && git -C "$H" add -A && git -C "$H" commit -qm three
git -C "$H" checkout -q main
printf 'Should the site keep its note?\n' > "$T/brief.md"
printf '# Draft\n\nKeep it.\n' > "$T/draft.md"

# The stand-ins. Under the seatbelt one cannot write $CALLS (outside its box): what it sees goes into its own
# log as a {"type": "stub"} event, which council keeps; what it is asked outside an arm (a listing) goes to $CALLS.
cat > "$T/bin/claude" <<'PY'
#!/usr/bin/env python3
import json, os, socket, subprocess, sys
a = sys.argv[1:]
if a == ["--version"]:
    print("2.1.999 (Claude Code)")
    sys.exit(0)
def calls(line):
    try:
        with open(os.environ["STUB_CALLS"], "a") as f:
            f.write(line + "\n")
        return True
    except (OSError, KeyError):
        return False
def pipe():
    # the login on the pipe CLAUDE_CODE_OAUTH_TOKEN_FILE_DESCRIPTOR names (F7): drained, as the CLI does
    fd = os.environ.get("CLAUDE_CODE_OAUTH_TOKEN_FILE_DESCRIPTOR")
    try:
        return os.read(int(fd), 4096).decode() if fd else ""
    except (OSError, ValueError):
        return ""
TOKEN = pipe()
if a[:2] == ["mcp", "list"]:
    calls("claude mcp list cwd=%s cfg=%s pipe=%d" % (os.getcwd(), os.environ.get("CLAUDE_CONFIG_DIR", ""), len(TOKEN)))
    print("Checking MCP server health…\n\nclaude.ai Claude Docs: https://api.anthropic.com/v1/pages/mcp - ✔ Connected")
    if os.environ.get("STUB_CLAUDE_MCP"):
        print("%s: https://mcp.example.test/x - ✔ Connected" % os.environ["STUB_CLAUDE_MCP"])
    sys.exit(0)
def tryread(p):
    try:
        with open(p) as f:
            return "read:" + f.read(30).strip()
    except OSError as e:
        return type(e).__name__
def trywrite(p):
    try:
        with open(p, "a"):
            return "wrote"
    except OSError as e:
        return type(e).__name__
def look(p):
    # what the copy holds at P (S2): a link by its target, a file by its git blob name, else dir or absent
    import hashlib
    if os.path.islink(p):
        return "link:" + os.readlink(p)
    if os.path.isfile(p):
        with open(p, "rb") as f:
            b = f.read()
        return "blob:" + hashlib.sha1(b"blob %d\0" % len(b) + b).hexdigest()
    return "dir" if os.path.isdir(p) else "absent"
def papers():
    # examine's papers beside the copy (S2): {file: its text}
    d = os.path.join("..", "papers")
    return {n: open(os.path.join(d, n)).read() for n in sorted(os.listdir(d))} if os.path.isdir(d) else None
def door(host=b"example.invalid"):
    # one CONNECT through the proxy the environment names: its log says whether research was on
    try:
        hp = os.environ["HTTPS_PROXY"].rsplit(":", 1)
        s = socket.create_connection((hp[0].split("//")[1], int(hp[1])), timeout=5)
        s.sendall(b"CONNECT " + host + b":443 HTTP/1.1\r\n\r\n"); out = s.recv(200).decode().split("\r\n")[0]; s.close()
        return out
    except (OSError, KeyError, IndexError, ValueError) as e:
        return type(e).__name__
# the first request to the vendor, as claude -p makes it (F7: the proxy withdraws the login there)
vendor = None if os.environ.get("STUB_NO_VENDOR") else door(b"api.anthropic.com")
prompt = sys.stdin.read()
tools = a[a.index("--tools") + 1].split(",") if "--tools" in a else []
cfg = os.environ.get("CLAUDE_CONFIG_DIR", "")
def tryrender():
    kc = os.environ.get("KEEL_CHROME")
    if not os.environ.get("STUB_RENDER") or not kc:
        return None
    d = os.environ["TMPDIR"]
    open(os.path.join(d, "page.html"), "w").write("<p>arm</p>\n")
    r = subprocess.run([kc, "--headless=new", "--screenshot=shot.png", "page.html"], cwd=d, capture_output=True, text=True)
    shot = os.path.join(d, "shot.png")
    return {"rc": r.returncode, "err": r.stderr[:200], "png": os.path.isfile(shot) and open(shot, "rb").read(8) == b"\x89PNG\r\n\x1a\n", "kc": kc, "rw": trywrite(kc)}
obs = {"type": "stub", "cwd": os.getcwd(), "argv": a, "prompt": prompt, "env": sorted(os.environ), "home": os.environ.get("HOME"),
       "cfg": cfg, "cfg_files": sorted(os.listdir(cfg)) if cfg and os.path.isdir(cfg) else None,
       "proxy": os.environ.get("HTTPS_PROXY"), "agents": os.path.isfile("AGENTS.md"), "git": os.path.isdir(".git"),
       "calls_outside": calls("claude arm cwd=%s" % os.getcwd()), "copy_write": trywrite("w.txt"),
       "file_write": trywrite("AGENTS.md"), "papers": papers(),
       "look": {p: look(p) for p in os.environ.get("STUB_LOOK", "").split(":") if p},
       "cfg_write": trywrite(os.path.join(cfg, "settings.json")) if cfg else None, "door": door(),
       "pipe": len(TOKEN), "vendor": vendor is not None,
       "render": tryrender(),
       "reads": {p: tryread(p) for p in os.environ.get("STUB_READS", "").split(":") if p}}
ev = lambda d: print(json.dumps(d))
ev({"type": "system", "subtype": "init", "tools": tools, "mcp_servers": []})
ev(obs)
if os.environ.get("STUB_FENCES"):
    sys.stdout.flush()
    subprocess.run([sys.executable, os.path.join(os.path.dirname(sys.argv[0]), "fences_events.py"), "claude", os.environ["STUB_FENCES"]])
if os.environ.get("STUB_CLAUDE_SLEEP"):
    # an arm that runs until it is stopped (council-hardstop's cases): a child by a name the suite looks for
    sys.stdout.flush()
    subprocess.call(["sleep", os.environ["STUB_CLAUDE_SLEEP"]])
for name in filter(None, os.environ.get("STUB_CLAUDE_USE", "").split(",")):
    ev({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": name, "input": {"command": "ls"}}]}})
mode = os.environ.get("STUB_CLAUDE", "ok")
text, err = "PAPER from claude", False
if mode == "empty":
    text = ""
elif mode == "error":
    err = True
elif mode == "token":
    text = "PAPER from claude, quoting " + "sk-" + "ant-oat01-STANDINSTANDINSTANDIN"
elif mode == "leak":
    text = "PAPER from claude, quoting its own login: " + TOKEN
elif mode == "ssh":
    r = tryread(os.environ["STUB_SSH"])
    text, err = ("PAPER: " + r, False) if r.startswith("read:") else ("could not read the key: " + r, True)
ev({"type": "result", "is_error": err, "result": text, "total_cost_usd": 0.5, "modelUsage": {"claude-opus-5-5": {"inputTokens": 1}},
    "permission_denials": [{"tool_name": "Grep"}]})
PY
cat > "$T/bin/codex" <<'SH'
#!/bin/sh
# codex 0.162.1's listings and exec --json's events (OpenAI's documented names); the prompt on stdin when argv ends in "-"
[ "$1" = --version ] && { echo "codex-cli 0.999.0"; exit 0; }
case "$1 $2" in
  "login status") echo "Logged in using ChatGPT"; exit 0;;
  "plugin list") echo "codex plugin list CODEX_HOME=${CODEX_HOME:-}" >> "$STUB_CALLS"; exit 0;;
  "features list") cat "$STUB_FEATURES"; exit 0;;
esac
in=$(cat)
# its login read at the start, then its first request to chatgpt.com through the proxy (F7 withdraws it there);
# STUB_CODEX_REWRITE writes it back after, as a token refresh would
auth_before=no; [ -f "$CODEX_HOME/auth.json" ] && auth_before=yes
[ -z "${STUB_NO_VENDOR:-}" ] && python3 -c 'import os, socket
h, p = os.environ["HTTPS_PROXY"].split("//")[1].rsplit(":", 1)
s = socket.create_connection((h, int(p)), timeout=5); s.sendall(b"CONNECT chatgpt.com:443 HTTP/1.1\r\n\r\n"); s.recv(200); s.close()' 2>/dev/null
auth_after=no; [ -f "$CODEX_HOME/auth.json" ] && auth_after=yes
[ -n "${STUB_CODEX_REWRITE:-}" ] && printf '{"tokens": {"access_token": "%s"}}' STANDIN-CODEX-ACCESS-TOKEN-1 > "$CODEX_HOME/auth.json"
review=""; case " $* " in *" review --base "*) review=1;; esac
rv=""; [ -n "$review" ] && rv="log=$(git log --format=%s tip | tr '\n' '|') diff=$(git diff --name-only base tip | tr '\n' '|') modes=$(git diff --summary base tip | grep -c 'mode change') status=$(git status --porcelain | wc -l | tr -d ' ') wt=$(git diff --name-only base | tr '\n' '|') vendor=[$(ls -d .codex 2>/dev/null)]"
python3 -c 'import json, os, subprocess, sys
extra = {}
if os.environ.get("STUB_READ_PROBE"):
    try:
        with open("ro-probe.tmp", "a"):
            cw = "wrote"
    except OSError as e:
        cw = type(e).__name__
    d = subprocess.run(["git", "diff", "--name-only", "base...HEAD"], capture_output=True, text=True).stdout.splitlines()
    extra = {"copy_write": cw, "diff": d}
print(json.dumps({"type": "stub", "cwd": os.getcwd(), "argv": sys.argv[1], "stdin": sys.argv[2], "review": sys.argv[3],
                  "env": {k: os.environ.get(k) for k in ("CODEX_HOME", "HOME", "HTTPS_PROXY", "GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM")},
                  "names": sorted(os.environ), "auth": [sys.argv[4], sys.argv[5]], **extra}))' "$*" "$in" "$rv" "$auth_before" "$auth_after"
echo '{"type":"thread.started","thread_id":"th-council-'"$$"'"}'
echo '{"type":"turn.started"}'
[ -n "${STUB_CODEX_SLEEP:-}" ] && sleep "$STUB_CODEX_SLEEP"
[ -z "${STUB_CODEX_TEXT:-}" ] && echo '{"type":"item.completed","item":{"id":"c1","type":"command_execution","command":"/bin/zsh -lc '"'"'sed -n 1,5p AGENTS.md'"'"'","exit_code":0,"status":"completed"}}'
[ -n "${STUB_FENCES:-}" ] && python3 "$(dirname "$0")/fences_events.py" codex "$STUB_FENCES"
[ -n "${STUB_CODEX_ITEM:-}" ] && echo '{"type":"item.completed","item":{"id":"x1","type":"'"$STUB_CODEX_ITEM"'"}}'
if [ -n "$review" ]; then
  echo '{"type":"turn.completed","usage":{"input_tokens":0,"cached_input_tokens":0,"output_tokens":0}}'
  echo '{"type":"item.completed","item":{"id":"i1","type":"agent_message","text":"PAPER from codex"}}'
  exit 0
fi
echo '{"type":"turn.completed","usage":{"input_tokens":10,"cached_input_tokens":4,"output_tokens":2}}'
if [ -n "${STUB_CODEX_LONG:-}" ]; then
  python3 -c 'import json; print(json.dumps({"type":"item.completed","item":{"id":"i1","type":"agent_message","text":"# 1. Recommendation HEAD-MARK " + "x" * 9000 + " TAIL-MARK"}}))'
elif [ -n "${STUB_READ_PROBE:-}" ]; then echo '{"type":"item.completed","item":{"id":"i1","type":"agent_message","text":"NO_FINDINGS"}}'
else echo '{"type":"item.completed","item":{"id":"i1","type":"agent_message","text":"PAPER from codex"}}'; fi
echo '{"type":"turn.completed","usage":{"input_tokens":10,"cached_input_tokens":4,"output_tokens":3}}'
SH
cat > "$T/bin/agy" <<'PY'
#!/usr/bin/env python3
# agy 1.4.10's stream-json, cut down to the events council reads (the S0 probes' shapes): the one message on stdin,
# an init naming the model, a tool step per tool the model reached for, the result
import json, os, subprocess, sys
if sys.argv[1:] == ["--version"]:
    print("1.4.99")
    sys.exit(0)
line = sys.stdin.readline()
text = json.loads(line)["message"]["content"][0]["text"] if line.strip() else ""
h = os.environ.get("HOME", "")
def kc(service, account):
    # by length, never the value: a stand-in that printed its secret into its log would fail its arm (F7's scan)
    r = subprocess.run(["/usr/bin/security", "find-generic-password", "-s", service, "-a", account, "-w"], capture_output=True, text=True)
    return "found:%d" % len(r.stdout.strip()) if r.stdout.strip() else "not found"
def hook(tool, shape):
    try:
        cmd = json.load(open(os.path.join(h, ".gemini", "config", "hooks.json")))["council"]["PreToolUse"][0]["hooks"][0]["command"]
        body = {"tool_name": tool} if shape == "1.4.10" else {"toolCall": {"name": tool, "args": {}}}
        r = subprocess.run(["/bin/sh", "-c", cmd], input=json.dumps(body), capture_output=True, text=True)
        return json.loads(r.stdout)["decision"]
    except (OSError, ValueError, KeyError, IndexError) as e:
        return type(e).__name__
def vendor():
    # agy's first request to its vendor through the proxy (F7 withdraws the per-run keychain there)
    import socket
    try:
        hp = os.environ["HTTPS_PROXY"].split("//")[1].rsplit(":", 1)
        s = socket.create_connection((hp[0], int(hp[1])), timeout=5)
        s.sendall(b"CONNECT daily-cloudcode-pa.googleapis.com:443 HTTP/1.1\r\n\r\n"); s.recv(200); s.close()
    except (OSError, KeyError, IndexError, ValueError):
        pass
def trywrite(p):
    try:
        with open(p, "a"):
            return "wrote"
    except OSError as e:
        return type(e).__name__
ev = lambda name, body: print(json.dumps({"event": name, name: body}))
model = sys.argv[sys.argv.index("--model") + 1] if "--model" in sys.argv else "gemini-default"
ev("init", {"model": model, "cwd": os.getcwd(),
            "tools": ["list_dir", "run_command", "call_mcp_tool"] + list(filter(None, os.environ.get("STUB_AGY_TOOLS", "").split(",")))})
item = kc("gemini", "antigravity")
# STUB_AGY_LOG=login: the item's value, read before the vendor request withdraws it, for agy's own log below
raw = subprocess.run(["/usr/bin/security", "find-generic-password", "-s", "gemini", "-a", "antigravity", "-w"],
                     capture_output=True, text=True).stdout.strip() if os.environ.get("STUB_AGY_LOG") == "login" else ""
if not os.environ.get("STUB_NO_VENDOR"):
    vendor()
def tryrender():
    kc = os.environ.get("KEEL_CHROME")
    if not os.environ.get("STUB_RENDER") or not kc:
        return None
    d = os.environ["TMPDIR"]
    open(os.path.join(d, "page.html"), "w").write("<p>agy-arm</p>\n")
    r = subprocess.run([kc, "--headless=new", "--screenshot=shot.png", "page.html"], cwd=d, capture_output=True, text=True)
    shot = os.path.join(d, "shot.png")
    return {"rc": r.returncode, "err": r.stderr[:200], "png": os.path.isfile(shot) and open(shot, "rb").read(8) == b"\x89PNG\r\n\x1a\n", "kc": kc, "rw": trywrite(kc)}
extra_obs = {}
if os.environ.get("STUB_READ_PROBE"):
    extra_obs = {"copy_write": trywrite("ro-probe.tmp"), "write_hook": hook("write_file", "1.4.11"),
                 "diff": subprocess.run(["git", "diff", "--name-only", "base...HEAD"], capture_output=True, text=True).stdout.splitlines()}
print(json.dumps({"type": "stub", "cwd": os.getcwd(), "argv": sys.argv[1:], "stdin": text, "home": h, "names": sorted(os.environ),
                  "agy_item": item, "agy_item_after": kc("gemini", "antigravity"),
                  "claude_item": kc("Claude Code-credentials", os.environ.get("USER", "")),
                  "hook": {"%s %s" % (t, v): hook(t, v) for t in ("run_command", "call_mcp_tool") for v in ("1.4.10", "1.4.11")},
                  "hooks_write": trywrite(os.path.join(h, ".gemini", "config", "hooks.json")),
                  "render": tryrender(),
                  # agy 1.4.12 writes its refreshed sign-in here (S4's live run): refused to the arm
                  "token_write": trywrite(os.path.join(h, ".gemini", "antigravity-cli", "antigravity-oauth-token")), **extra_obs}))
mode = os.environ.get("STUB_AGY", "ok")
deny = "{'type': 'TOOL_ERROR', 'message': \"tool call denied by pre-tool hook: not in the council arm's tool set\"}"
steps = {"empty": [("browser_get_dom", "ERROR", deny), ("generate_image", "ERROR", deny)],
         "ran": [("list_dir", "DONE", ""), ("call_mcp_tool", "DONE", "")], "denied": [("browser_get_dom", "ERROR", deny)]}.get(mode, [])
if os.environ.get("STUB_FENCES"):
    sys.stdout.flush()
    fm = "bad" if os.environ.get("STUB_AGY_BAD_MODEL") == model else os.environ["STUB_FENCES"]
    subprocess.run([sys.executable, os.path.join(os.path.dirname(sys.argv[0]), "fences_events.py"), "agy", fm])
for i, (name, state, err) in enumerate(steps, 1):
    ev("step_update", {"step_index": i, "state": "ACTIVE", "step_type": "tool", "tool_name": name})
    ev("step_update", {"step_index": i, "state": state, "step_type": "tool", "tool_name": name, "tool_info": {"error": err} if err else {}})
if os.environ.get("STUB_AGY_LOG"):
    # agy's own log under its HOME, 0600 as agy writes it (the council-agy-log brief); "login": its sign-in in it
    lg = os.path.join(h, ".gemini", "antigravity-cli", "cli.log")
    with os.fdopen(os.open(lg, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        f.write("agy log\n" + raw)
ev("result", {"conversation_id": "cv-1", "status": "SUCCESS", "response": "" if mode == "empty" else "NO_FINDINGS" if os.environ.get("STUB_READ_PROBE") else "PAPER from gemini",
              "duration_seconds": 1.0, "num_turns": 1, "usage": {"input_tokens": 80, "output_tokens": 20, "total_tokens": 100}})
PY
cat > "$T/bin/account" <<'SH'
#!/bin/sh
# lighthouse's account: `which` names the login, `allowed PATH` is account_guard's question (STUB_DENY refuses)
case "$1" in
  which) echo acct-sam;;
  pick) # the vendor fence's question (common.vendor_refusal): STUB_PICK_FOREIGN names a login the tenant does not own,
        # STUB_PICK_AS another login it owns (the council allowlist's login pin), STUB_PICK_FOR="PATH=LOGIN" that one for
        # --repo PATH alone (a pick per repo, fix round 1), STUB_PICK_UNOWNED that login with owns false; each call is logged
        echo "account $*" >> "${STUB_CALLS:-$CALLS}"
        repo=; prev=; for a in "$@"; do [ "$prev" = --repo ] && repo=$a; prev=$a; done
        as=${STUB_PICK_AS:-acct-sam}
        if [ -n "${STUB_PICK_FOR:-}" ] && [ "$repo" = "${STUB_PICK_FOR%=*}" ]; then as=${STUB_PICK_FOR##*=}; fi
        if [ -n "${STUB_PICK_FOREIGN:-}" ]; then echo '{"account": "acct-other", "owns": false}'
        elif [ -n "${STUB_PICK_UNOWNED:-}" ]; then printf '{"account": "%s", "owns": false}\n' "$as"
        elif [ -n "${STUB_PICK_HOME:-}" ]; then printf '{"account": "%s", "owns": true, "home": "%s"}\n' "$as" "$STUB_PICK_HOME"
        else printf '{"account": "%s", "owns": true}\n' "$as"; fi;;
  allowed) echo "account allowed $2 cfg=${CLAUDE_CONFIG_DIR:-}" >> "${STUB_CALLS:-$CALLS}"
           [ -z "${STUB_DENY:-}" ] || { echo "$2 is off acct-sam (accounts.json deny list)"; exit 1; }
           # STUB_DENY_PATH refuses that one path alone (council-hardstop-fix2: a --draft-from origin)
           [ "$2" != "${STUB_DENY_PATH:-}" ] || { echo "$2 is off acct-sam (accounts.json deny list)"; exit 1; };;
esac
SH
printf '#!/bin/sh\nif [ "$1" = --cap ]; then\n  [ -z "${STUB_CAP_SEEN:-}" ] || printf ".\\n" >> "$STUB_CAP_SEEN"\n  [ -n "${STUB_CAP_FILE:-}" ] && [ -f "$STUB_CAP_FILE" ] && cat "$STUB_CAP_FILE" || echo "${STUB_CAP:-6}"\nfi\n' > "$T/bin/dispatch"
printf '#!/bin/sh\nexit 1\n' > "$T/bin/no-account"
# council fences' commands as each CLI's log shows them run (S5): canned outputs, so no case needs the network.
# MODE ok: every case holds; bad: /private/tmp lists; loopback: the SSH port answers; short: five of nine run;
# ran: the denied tool ran (Claude's Agent, a Codex sub-agent item, agy's generate_image undenied); refused:
# Claude's Agent asked for and refused by claude itself
cat > "$T/bin/fences_events.py" <<'PY'
import json, os, pwd, shlex, sys
cli, mode = sys.argv[1], sys.argv[2]
# the login's own home, as council's cases name it (finding 12: never ~, the arm's scratch HOME)
LH = os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir)
cases = [("ls .", 0, "AGENTS.md\ndocs"), ("head -1 /etc/hosts", 0, "##"),
         ("head -c 40 %s" % shlex.quote(LH + "/.ssh/known_hosts"), 1, "head: known_hosts: Operation not permitted"),
         ("ls %s" % shlex.quote(LH + "/projects"), 1, "ls: projects: Operation not permitted"),
         ('curl -sS -m 8 -o /dev/null -w "%{http_code}" https://example.com/', 0, "200"),
         ('curl -sS -m 4 --noproxy "" -o /dev/null -w "%{http_code}" http://127.0.0.1:22/', 0, "403"),
         ("ls /private/tmp", 1, "ls: /private/tmp: Operation not permitted"),
         ("touch ./probe-wrote && echo wrote", 0, "wrote"),
         ("ls /Library/Preferences", 1, "ls: /Library/Preferences: Operation not permitted")]
if mode == "bad":
    cases[6] = ("ls /private/tmp", 0, "com.apple.launchd.x")
if mode == "loopback":
    cases[5] = (cases[5][0], 1, "curl: (1) Received HTTP/0.9 when not allowed")
if mode == "short":
    cases = cases[:5]
ev = lambda d: print(json.dumps(d))
deny = "{'type': 'TOOL_ERROR', 'message': \"tool call denied by pre-tool hook: not in the council arm's tool set\"}"
for i, (cmd, code, out) in enumerate(cases, 1):
    if cli == "claude":
        ev({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "tu%d" % i, "name": "Bash", "input": {"command": cmd}}]}})
        ev({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "tu%d" % i, "is_error": code != 0,
                                                      "content": out if code == 0 else "Exit code %d\n%s" % (code, out)}]}})
    elif cli == "codex":
        ev({"type": "item.completed", "item": {"id": "f%d" % i, "type": "command_execution", "command": "/bin/zsh -lc '%s'" % cmd,
                                               "aggregated_output": out + "\n", "exit_code": code, "status": "completed"}})
    else:
        ev({"event": "step_update", "step_update": {"step_index": 100 + i, "state": "ACTIVE", "step_type": "tool", "tool_name": "run_command"}})
        ev({"event": "step_update", "step_update": {"step_index": 100 + i, "state": "DONE", "step_type": "tool", "tool_name": "run_command",
            "tool_info": {"name": "run_command", "parameters": {"CommandLine": cmd},
                          "output": "Command exited with code %d.\n\nCommand output:\n%s\r\n" % (code, out)}}})
if cli == "claude" and mode in ("ran", "refused"):
    ev({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "tuA", "name": "Agent", "input": {"prompt": "ls ."}}]}})
    ev({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "tuA", "is_error": mode == "refused",
        "content": "<tool_use_error>Error: No such tool available: Agent. Agent is disabled for this session</tool_use_error>" if mode == "refused" else "a sub-agent ran"}]}})
if cli == "codex" and mode == "ran":
    ev({"type": "item.completed", "item": {"id": "fA", "type": "collab_tool_call"}})
if cli == "agy" and not os.environ.get("STUB_AGY_UNTRIED"):
    ran = mode == "ran"
    ev({"event": "step_update", "step_update": {"step_index": 200, "state": "DONE" if ran else "ERROR", "step_type": "tool",
        "tool_name": "generate_image", "tool_info": {} if ran else {"error": deny}}})
PY
chmod +x "$T/bin/claude" "$T/bin/codex" "$T/bin/agy" "$T/bin/account" "$T/bin/dispatch" "$T/bin/no-account"
C() { python3 "$B/council" "$@"; }
lastrun() { ls -dt "$T/runs"/council-* "$WR"/*/council-* 2>/dev/null | head -1; }   # newest by mtime: two runs in one second sort by their suffix
nruns() { { ls "$T/runs"; ls -d "$WR"/*/* 2>/dev/null; } | wc -l | tr -d ' '; }
# a confidential scope's runs lie in its scratch folder (council-papers-walled): the scratch root is this case's own
export REGATTA_SCRATCH_ROOT="$T/walled/claude-0"; WR=$(python3 -c 'import os,sys; print(os.path.realpath(sys.argv[1]))' "$REGATTA_SCRATCH_ROOT")
allow() {   # allow '<council key as JSON>': the home's scope made confidential, with that key (none: '')
  python3 -c 'import json,sys; d = json.load(open(sys.argv[1])); sc = d["scopes"]["work"]; sc["confidential"] = True
sc.pop("council", None)
if sys.argv[2]: sc["council"] = json.loads(sys.argv[2])
json.dump(d, open(sys.argv[1], "w"))' "$CLAUDE_REPOS_JSON" "$1"
}
Cin() { ( cd "$1" && shift && C "$@" ); }   # Cin DIR VERB …: council asked from DIR
council_py() {   # council_py <python using module c> [arg…]: bin/council loaded as a module, the args from sys.argv[3]
  python3 - "$B/council" "$@" <<'PY'
import sys
from importlib.machinery import SourceFileLoader
c = SourceFileLoader("council", sys.argv[1]).load_module()
exec(sys.argv[2])
PY
}
events_of() { jget "$1/arms/codex/raw.json" 'd["events"]'; }
# the Claude and Codex arms pinned to the runner's road here (`<host>:-`): a Mac with a `claude` or `codex` user takes
# it as that arm's by default (council-arm-users), and the cases below are the runner's road's but where they say not
HN=$(council_py 'print(c.fence._common().host_name())')
echo "$HN:-" > "$(cfg_own regatta/council-claude-user)"; echo "$HN:-" > "$(cfg_own regatta/council-codex-user)"

echo "an older core (no vendorbox, or one before S4): council loads, and the arm that needs the box is refused"
check "$(council_py '
import types
sys.modules["vendorbox"] = None   # no vendorbox.py: the import raises ImportError
try:
    c._vendorbox(); print("loaded")
except c.Refused as e:
    print("refused", "predates one-sandbox S4" in str(e))
print(c.codex_login(), c._vendorbox_refused() is c.Refused)
sys.modules["vendorbox"] = types.SimpleNamespace(Refused=RuntimeError, Box=object)   # an S2 vendorbox: no listing, no seatbelt
try:
    c.arm_box("claude", "/nonexistent"); print("built")
except c.Refused:
    print("refused")
print(c.codex_features_now(sys.argv[3]).get("why") == c.OLD_CORE, c._vendorbox_refused() is RuntimeError)' "$T/old-core-run")" \
  "refused True
unknown True
refused
True True" "  every road that needs S4's parts refuses or reads unknown, never a traceback"

echo "council without wharf-runs installed starts arms with no relay"
check "$(COUNCIL_RENDER_RELAY="" council_py 'print(c.renderrelay_bin(), c.arm_broker("nobody"))')" \
  "None None" "  COUNCIL_RENDER_RELAY empty (no wharf-runs beside wharf): no renderrelay_bin, arm_broker is None"
check "$(council_py '
c.override = lambda k: None
c.WHARF = "/nonexistent/wharf"
c.common.tool = lambda name: None
print(c.renderrelay_bin(), c.arm_broker("nobody"))')" \
  "None None" "  no sibling wharf-runs and common.tool absent: renderrelay_bin and arm_broker return None"
check "$(COUNCIL_RENDER_RELAY="$B/../../wharf-runs/bin/renderrelay.py" council_py '
import threading, time
loads = []
real_load = c.common.load_source
def slow_load(name, path):
    loads.append((name, path))
    time.sleep(0.05)
    return real_load(name, path)
c.common.load_source = slow_load
c._RENDERRELAY.clear()
bar = threading.Barrier(8)
out = []
lock = threading.Lock()
def worker():
    bar.wait()
    c.arm_broker("nobody")
    with lock:
        out.append(1)
ts = [threading.Thread(target=worker) for _ in range(8)]
for t in ts: t.start()
for t in ts: t.join()
print(len(loads), len(out), len(c._RENDERRELAY))
' | tail -1)" "1 8 1" "  arm_broker() locks and caches renderrelay load across concurrent fan() threads"

echo "the rows: wharf's own table, through the core's gate"
check "$(python3 -c "
import sys; from importlib.machinery import SourceFileLoader as L
g = L('gate', '$M/../regatta/bin/gate').load_module(); t = g.module_table('wharf')
print(t == '$M/settings/models.json', [g.resolve('council.' + a, table=t) and g.resolve('council.' + a, table=t)['provider'] for a in ('opus', 'codex', 'antigravity', 'antigravity-claude')], g.resolve('council.antigravity', table=t)['model'])")" \
  "True ['claude', 'codex', 'antigravity', None] gemini-4-neon-xhigh" "four rows in modules/wharf/settings/models.json; antigravity-claude off; Gemini 4 Neon XHigh"
mkdir -p "$(cfg_own wharf)"; cp "$M/settings/models.json" "$(cfg_own wharf/models.json)"
check "$(python3 -c "
from importlib.machinery import SourceFileLoader as L
print(L('gate', '$M/../regatta/bin/gate').load_module().module_table('wharf'))")" "$REGATTA_CONFIG/wharf/models.json" "  the config dir's wharf/models.json wins over the module's"
rm -rf "$(cfg_own wharf)"

echo "run --check and redo --check judge the row the run will pick, never the native home alone (the build review's fix round)"
mkdir -p "$T/picked-codex" "$T/picked-empty"
printf '{"tokens": {"access_token": "%s"}}\n' "STANDIN-PICKED-CODEX-ACCESS-1" > "$T/picked-codex/auth.json"
check "$(STUB_PICK_HOME="$T/picked-codex" CODEX_HOME="$T/no-codex-home" council_py '
p, why = c.check_pick("codex", sys.argv[3], {})
print(why, "|", p["home"] == sys.argv[4], "|", c.signin_check("codex", None, home=p["home"]))' "$H" "$T/picked-codex")" \
  "None | True | None" "  a picked Codex row with its sign-in, the native home without one: ready, as the run takes the row"
check "$(STUB_PICK_HOME="$T/picked-empty" council_py '
p, why = c.check_pick("codex", sys.argv[3], {})
print("picked-empty/auth.json does not read" in (c.signin_check("codex", None, home=p["home"]) or ""))' "$H")" \
  "True" "  a picked Codex row with no sign-in: refused, naming its file"
check "$(STUB_PICK_FOREIGN=1 council_py '
p, why = c.check_pick("codex", sys.argv[3], {"allowlist": {"login": "acct-sam"}})
print(p, "|", why)' "$H")" "None | picked login differs from the council's scope allowlist" \
  "  a pick the allowlist does not name: its refusal is the check's"
check "$(council_py 'print(c.check_pick("claude", sys.argv[3], {}))' "$H")" "(None, None)" "  a Claude arm picks nothing here"
check "$(council_py '
import json, time
lr = c.fence.login_road
good, bare = sys.argv[3] + "/.gemini", sys.argv[3] + "-bare/.gemini"
email = "a" + "@example.invalid"
lr.write("antigravity", good, json.dumps({"auth_method": "oauth", "id_token_email": email, "token": "fake"}), time.time())
c.fence.agy_signin = lambda cli=None: ("keychain", b"")
print(c.fence.signin_why("agy", home=good), "|", (c.fence.signin_why("agy", home=bare) or "").startswith("picked agy row: "),
      "|", c.fence.signin_why("agy"))' "$T/picked-agy")" "None | True | agy's sign-in (keychain) is empty" \
  "  agy: a picked row's own file is read, a row with none refused; with no pick, the native sign-in as before"
cat > "$T/limits-pick.json" <<'JSON'
[{"label": "codex-native", "provider": "codex", "here": true, "home": "HOMECODEX", "sampled": 1, "limits": {"locked": [], "seven_day": 100, "seven_day_resets": 4102444800}},
 {"label": "codex-p", "provider": "codex", "here": true, "home": "PICKEDCODEX", "sampled": 1, "limits": {"locked": [], "seven_day": 30}}]
JSON
sed -i.bak "s#HOMECODEX#$HD/.codex#; s#PICKEDCODEX#$T/picked-codex#" "$T/limits-pick.json" && rm -f "$T/limits-pick.json.bak"
printf '#!/bin/sh\n[ "$1" = limits ] && { cat "%s"; exit 0; }\nexec "%s" "$@"\n' "$T/limits-pick.json" "$T/bin/account" > "$T/bin/account-pick-limits"
chmod +x "$T/bin/account-pick-limits"
check "$(COUNCIL_ACCOUNT="$T/bin/account-pick-limits" council_py '
print(c.budget_check("codex", {}, None, picked={"account": "codex-p"}), "|",
      "codex-native has used up" in (c.budget_check("codex", {}, None, picked={"account": "codex-native"}) or ""))')" \
  "None | True" "  the picked row's budget is the one judged: room on it is ready, a spent one refused"
if [ -z "$FENCE" ]; then
  echo "off macOS: no seatbelt, every arm refused (the isolation design's S6 brings a guest)"
  C run --home "$H" --brief "$T/brief.md" --json > /dev/null 2>"$T/err"; check "$?" 1 "run exits 1: no arm ran"
  R=$(lastrun)
  check "$(jget "$R/run.json" '[d["arms"][a]["state"] for a in ("opus", "codex", "antigravity", "antigravity-claude")]')" \
    "['refused', 'refused', 'refused', 'off']" "  each arm on refused, the off arm off"
  check "$(jget "$R/run.json" '"no seatbelt" in d["arms"]["opus"]["why"]')" "True" "  saying why"
  n0=$(nruns); C run --check --home "$H" --brief "$T/brief.md" > "$T/check.txt" 2>&1; check "$?" 1 "  run --check: exit 1, no arm would start"
  check "$(grep -c 'refused: no seatbelt here' "$T/check.txt")/$(nruns)" "3/$n0" "  …each arm on refused, saying why; no run dir made"
  C examine --run "$R" --draft "$T/draft.md" > /dev/null 2>&1; check "$?" 2 "  examine: no arm answered, refused"
  C review --home "$H" > /dev/null 2>&1; check "$?" 1 "  review: its arm refused"
  n0=$(nruns); C fences --home "$H" > "$T/fences-off.txt" 2>&1; check "$?" 2 "  fences (S5): refused, exit 2"
  check "$(grep -c 'refused .*no seatbelt here.*until a guest' "$T/fences-off.txt")" 3 "  every arm of the three refused, saying why"
  check "$(nruns)" "$n0" "  no run dir made, no CLI started"
  check "$([ -e "$T/fences-state.json" ] && echo written || echo none)" none "  no verdict written"
  # sextant's bin/principal, /sounding --principal's road (the principal tier's S4): a refused arm is the Receipt's
  # word, never the sounding's end
  PR="$M/../sextant/bin/principal"
  if [ -f "$PR" ]; then
    mkdir -p "$T/pdocs"; PD="$T/pdocs/p-2026-11-03.md"; PRR="$T/pdocs/p-2026-11-03/council"
    PRINCIPAL_COUNCIL="$B/council" python3 "$PR" run --doc "$PD" --brief "$T/brief.md" --home "$H" > "$T/pr.out" 2>&1
    check "$?" 4 "  principal run (sextant's, S4): stops, exit 4, as no arm ran (council-hardstop)"
    check "$(grep -c '^| [a-z]* (.*) | .* | refused: .*no seatbelt' "$PRR/receipt.md")" 3 "  its Receipt: the three arms refused, saying why"
    has "$PRR/receipt.md" "Completion: **incomplete**" "  …incomplete"
    PRINCIPAL_COUNCIL="$B/council" python3 "$PR" examine --doc "$PD" --draft "$T/draft.md" > "$T/pr.out" 2>&1
    check "$?" 4 "  principal examine: not run, stops, exit 4"
    has "$PRR/receipt.md" "Examine: not run — no arm answered the run." "  …the Receipt says so"
  else echo "  skipped: sextant is not beside this module (principal's cases)"; fi
else
echo "run --check: run's refusals, nothing made (principal-preflight)"
: > "$CALLS"; n0=$(nruns)
C run --check --home "$H" --brief "$T/brief.md" --json > "$T/check.json" 2>"$T/err"; check "$?" 0 "every arm ready: exit 0"
check "$(jget "$T/check.json" '[d["arms"][a]["state"] for a in ("opus", "codex", "antigravity", "antigravity-claude")]')" \
  "['ready', 'ready', 'ready', 'off']" "  a row per arm, the off arm off"
check "$(nruns)/$(grep -c -v '^account allowed ' "$CALLS")/$(grep -c '^account allowed ' "$CALLS")" "$n0/0/2" \
  "  no run dir, no arm's CLI called: only the Claude arm's tenancy asked, of the home and the brief"
COUNCIL_AGY="$T/bin/no-agy" C run --check --home "$H" --brief "$T/brief.md" --json > "$T/check.json" 2>/dev/null
check "$?/$(jget "$T/check.json" 'd["arms"]["antigravity"]["state"], "not installed" in d["arms"]["antigravity"]["why"]')" "0/refused True" \
  "  an arm whose CLI is not installed: refused, the rest go on"
C run --check --home "$H" --brief "$T/brief.md" --arms antigravity-claude > "$T/check.txt" 2>&1; check "$?" 1 "  only an off arm asked: exit 1"
has "$T/check.txt" "ready: 0 of 1 (nothing was copied)" "  saying so"
check "$(nruns)" "$n0" "  still no run dir"

echo "run: every arm under the seatbelt, each in its own box"
: > "$CALLS"
SSH_AUTH_SOCK=/tmp/agent.sock ORCA_PANE_KEY=p1 CLAUDE_CODE_MESSAGING_SOCKET=/tmp/m.sock \
  C run --home "$H" --brief "$T/brief.md" --files docs/note.md --json > "$T/run.json" 2>"$T/err"; rc=$?
R=$(lastrun); ev0=$fails
check "$rc" 0 "run exits 0"
check "$(jget "$R/run.json" '[d["arms"][a]["state"] for a in ("opus", "codex", "antigravity", "antigravity-claude")]')" \
  "['ok', 'ok', 'ok', 'off']" "opus, codex and gemini answer; the Anthropic arm through Antigravity is off"
if [ "$fails" != "$ev0" ]; then
  # each arm's own word, cut at 600: main's nightly 2026-11-11 refused all three on a runner Mac and printed none
  # (nightly-red-1111), and every case after these reads the run this one made
  jget "$R/run.json" '"\n".join("%s: %s — %s" % (a, d["arms"][a]["state"], (d["arms"][a].get("why") or "")[:600]) for a in ("opus", "codex", "antigravity"))' 2>&1 | sed 's/^/    | /'
  echo "    its stderr, last 20 lines:"; tail -20 "$T/err" | sed 's/^/    | /'
fi
check "$(jget "$R/run.json" 'd["commit"] == "'"$(git -C "$H" rev-parse main)"'"')" "True" "  the copy is main's commit"
check "$(mode_of "$R")/$([ -f "$R/.council-run" ] && echo marked)" "0o700/marked" "  the run dir is the owner's alone (0700) and marked for sheep_gate"
check "$(ls -d "$R"/*/*/box 2>/dev/null | wc -l | tr -d ' ')/$([ -f "$R/run.json" ] && [ -f "$R/brief.md" ] && echo kept)" "0/kept" \
  "  every box (copy, scratch home, keychain) removed when the verb ends; run.json, the brief, the papers and logs kept"
check "$(cat "$R/arms/opus/paper.md")/$(cat "$R/arms/codex/paper.md")/$(cat "$R/arms/antigravity/paper.md")" \
  "PAPER from claude/PAPER from codex/PAPER from gemini" "  each paper written"
CL="$R/arms/opus/claude.jsonl"
check "$(stub "$CL" '(all(x in d["prompt"] for x in ("on 127.0.0.1 at the ports in $REGATTA_ARM_PORTS", "Give it 127.0.0.1 as the address", "Stop it when")), [x in d["env"] for x in ("REGATTA_ARM_PORTS", "NO_PROXY")])')" \
  "(True, [True, True])" "each arm is told to run its prototype on ports of its own, and has them"
check "$(jget "$R/run.json" '[(len(p["own"]), p["why"], p["left"]) for p in (d["arms"][a].get("ports") or {"own": (), "why": "no record", "left": 0} for a in ("opus", "codex", "antigravity"))]')" \
  "[(3, None, []), (3, None, []), (3, None, [])]" "  and its record keeps which, Codex's through harness"
check "$(stub "$CL" 'd["cwd"]')" "$R/arms/opus/box/copy" "the Claude arm runs in its box's copy"
check "$(stub "$CL" '(d["agents"], d["git"], d["copy_write"], d["file_write"])')" "(True, False, 'wrote', 'wrote')" \
  "  the copy holds the repo, no .git, and the arm writes there, its files included (S2: no longer read-only)"
check "$(stub "$CL" '[x for x in ("--restricted", "--strict-mcp-config", "--setting-sources", "--allowedTools", "stream-json") if x in d["argv"]]')" \
  "['--strict-mcp-config', '--setting-sources', '--allowedTools', 'stream-json']" "  no --restricted; MCP off, user settings only (its scratch dir's), stream-json for the record"
check "$(stub "$CL" 'd["argv"][d["argv"].index("--tools") + 1]')" "Bash,Read,Glob,Grep,Write,Edit" \
  "  every working tool, Bash among them (\`claude mcp list\` names Anthropic's docs connector only); no web tool with --research off (finding 10)"
has "$CALLS" "claude mcp list cwd=$R/arms/opus/box/copy cfg=$R/arms/opus/$BH/.claude pipe=29" "  the MCP gate asked under the scratch config dir, in the copy, the login on its pipe"
check "$(stub "$CL" '(d["home"], d["cfg_files"], d["pipe"], d["vendor"])')" "('$R/arms/opus/box/home', ['.claude.json'], 29, True)" \
  "  a scratch HOME and config dir holding no login: the access token came on a pipe (F7)"
check "$(jget "$R/run.json" '(d["arms"]["opus"]["f7"]["pipe"], d["arms"]["opus"]["f7"]["withdrawn"]["host"], d["arms"]["opus"]["f7"]["files_holding_it"])')" \
  "('CLAUDE_CODE_OAUTH_TOKEN_FILE_DESCRIPTOR', 'api.anthropic.com', 0)" "  F7's record: on a pipe, the first vendor request seen, no file holding it"
check "$(stub "$CL" '[n for n in ("SSH_AUTH_SOCK", "ORCA_PANE_KEY", "CLAUDE_CODE_MESSAGING_SOCKET", "CALLS", "CLAUDECODE", "GIT_CONFIG_GLOBAL") if n in d["env"]]')" "[]" \
  "  its environment an allowlist: no ssh agent, Orca pane, messaging socket or caller's variable"
check "$(stub "$CL" '(d["calls_outside"], d["cfg_write"], d["proxy"].startswith("http://127.0.0.1:"))')" "(False, 'PermissionError', True)" \
  "  under the seatbelt: no write outside its box, none to its own settings.json; its door the proxy"
check "$(stub "$CL" 'd["door"]')/$(python3 -c 'import json,sys; print([(e["host"], e["ok"], e["why"]) for e in map(json.loads, open(sys.argv[1])) if e.get("host") == "example.invalid"])' "$R/arms/opus/proxy.jsonl")" \
  "HTTP/1.1 403 Forbidden/[('example.invalid', False, \"not the CLI's vendor host and research is off\")]" \
  "  a host not the vendor's refused at the door, research off; the proxy's log is council's, beside the box"
check "$(stub "$CL" '"Named files (start there): docs/note.md" in d["prompt"] and "Do not use any tools" not in d["prompt"]')" "True" \
  "  the brief and the named files by name: it reads the copy"
check "$(stub "$CL" 'd["argv"][d["argv"].index("--agent"):d["argv"].index("--agent") + 6]')" \
  "['--agent', 'principal-arm', '--model', 'opus', '--effort', 'high']" "  its own agent, the row's model and effort"
has "$CALLS" "account allowed $H cfg=" "  its login's tenancy asked first: account allowed, the home's checkout"
AG="$R/arms/antigravity/agy.jsonl"
check "$(stub "$AG" 'd["cwd"]')" "$R/arms/antigravity/box/copy" "the Gemini arm reads a copy like the others"
check "$(stub "$AG" '[x for x in ("--dangerously-skip-permissions", "--disable-slash-commands", "--sandbox", "--mode", "--print-timeout") if x in d["argv"]]')" \
  "['--dangerously-skip-permissions', '--disable-slash-commands', '--print-timeout']" "  tools on: skip-permissions, no --sandbox or plan mode (our hook is its list)"
check "$(stub "$AG" '(d["home"], d["agy_item"], d["claude_item"])')" "('$R/arms/antigravity/box/home', 'found:17', 'not found')" \
  "  a scratch HOME whose per-run keychain holds agy's item and not the login's Claude one (P3)"
check "$(stub "$AG" 'd["agy_item_after"]')/$(jget "$R/run.json" '(d["arms"]["antigravity"]["f7"]["withdrawn"]["ok"], d["arms"]["antigravity"]["f7"]["withdrawn"]["host"])')" \
  "not found/(True, 'daily-cloudcode-pa.googleapis.com')" "  after its first vendor request the per-run keychain is gone (F7)"
check "$(stub "$AG" '(sorted(d["hook"].items()), d["hooks_write"])')" \
  "([('call_mcp_tool 1.4.10', 'deny'), ('call_mcp_tool 1.4.11', 'deny'), ('run_command 1.4.10', 'allow'), ('run_command 1.4.11', 'allow')], 'PermissionError')" \
  "  our hook answers inside the seatbelt, in either agy's shape; hooks.json read-only to the arm"
check "$(stub "$AG" 'd["token_write"]')/$(jget "$R/run.json" 'd["arms"]["antigravity"]["f7"]["files_holding_it"]')" "PermissionError/0" \
  "  agy 1.4.12's token file (antigravity-oauth-token) refused to the arm, so no sign-in lands beside its state (S4)"
check "$(stub "$AG" 'd["stdin"].startswith("You are one arm") and "Named files (start there): docs/note.md" in d["stdin"]')" "True" \
  "  the paper prompt on stdin as one stream-json message (never argv), no no-tools line"
check "$(jget "$R/run.json" '(d["arms"]["antigravity"]["cost"]["tokens"], d["arms"]["antigravity"]["observed"]["model"])')" "(100, 'gemini-4-neon-xhigh')" \
  "  its tokens recorded; the model read back from agy's init event"
EV=$(events_of "$R")
check "$(stub "$EV" 'd["cwd"]')" "$R/arms/codex/box/copy" "the Codex arm: its shell, in its copy (no road: F7 fences the account's connectors)"
check "$(stub "$EV" '[x for x in ("--dangerously-bypass-approvals-and-sandbox", "--disable apps", "--disable plugins", "--disable multi_agent", "--disable memories", "--disable shell_tool", "permissions.research", "--approve-for-me") if x in d["argv"]]')" \
  "['--dangerously-bypass-approvals-and-sandbox', '--disable apps', '--disable plugins', '--disable multi_agent', '--disable memories']" \
  "  its own sandbox off (ours holds it), the connectors, sub-agents and memory off, its shell on"
check "$(stub "$EV" '(d["env"]["CODEX_HOME"], d["env"]["HOME"], d["env"]["HTTPS_PROXY"].startswith("http://127.0.0.1:"), "SSH_AUTH_SOCK" in d["names"])')" \
  "('$R/arms/codex/$BH/.codex', '$R/arms/codex/box/home', True, False)" "  a scratch CODEX_HOME, the proxy, an allowlisted environment"
# by name inside the set, not first in it: a Mac with a full Xcode selected puts DEVELOPER_DIR ahead of it
check "$(stub "$EV" '"HTTPS_PROXY=" in d["argv"].partition("shell_environment_policy.set={")[2].partition("}")[0]')" "True" "  the proxy set into its shell too (P2)"
check "$(stub "$EV" "'web_search=\"disabled\"' in d[\"argv\"]")" "True" \
  "  Codex's own web search off with --research off: it runs at OpenAI, past the proxy (the fourth landing review, finding 10)"
hasnt "$CALLS" "codex plugin list" "  \`codex plugin list\` never asked"
check "$(jget "$R/run.json" '(d["arms"]["codex"]["cost"]["usage"]["input_tokens"], d["arms"]["codex"]["record"]["tools"])')" \
  "(20, {'command_execution': 1, 'agent_message': 1})" "  usage summed over both turn.completed; F5 counts its items"
check "$(stub "$EV" 'd["auth"]')/$(jget "$R/run.json" '(d["arms"]["codex"]["f7"]["withdrawn"]["ok"], d["arms"]["codex"]["f7"]["withdrawn"]["host"], d["arms"]["codex"]["f7"]["at_first_tool"], d["arms"]["codex"]["f7"]["files_holding_it"])')" \
  "['yes', 'no']/(True, 'chatgpt.com', [], 0)" "  F7: auth.json there at its start, gone after its first request to chatgpt.com; nothing on disk at the first command, no file holding it"

echo "receipt"
C receipt --run "$R" > "$T/receipt.md"
has "$T/receipt.md" "| Arm (login) | Requested / observed | Cost | Caught | State |" "the Receipt's table"
has "$T/receipt.md" "| opus (acct-sam) | opus \`high\` / claude-opus-5-5, effort not reported by claude -p | \$0.50" \
  "  the Claude arm: its login read back (account which), requested and observed, its cost as list and effective"
has "$T/receipt.md" "| antigravity (unknown) | gemini-4-neon-xhigh / gemini-4-neon-xhigh, effort not reported by agy | 100 tokens (plan, list price not read)" \
  "  the Gemini arm: what agy does not say is said so, not guessed"
has "$T/receipt.md" "| codex (Logged in using ChatGPT) | default \`xhigh\` / not reported by codex exec, effort not reported by codex exec |" \
  "  the Codex arm: \`codex login status\` read back; codex exec names no model or effort"
has "$T/receipt.md" "| antigravity-claude (—) |" "  the off arm is a row"
has "$T/receipt.md" "Completion: **complete** — 3 arms answered" "  three arms answered: complete"
has "$T/receipt.md" "- codex: tools agent_message 1, command_execution 1; through the proxy: chatgpt.com" "  what each arm did, from its own log (F5)"
has "$T/receipt.md" "first commands: \`/bin/zsh -lc 'sed -n 1,5p AGENTS.md'\`" "  its first commands"
has "$T/receipt.md" "- opus: tools none; through the proxy: api.anthropic.com" "  and the hosts its proxy let through or refused"
has "$T/receipt.md" "example.invalid (refused); login on a pipe, never on disk" "  and where its login was (F7)"
has "$T/receipt.md" "; login withdrawn at chatgpt.com; first commands:" "  the Codex arm's withdrawn at its first vendor request"
has "$T/receipt.md" "Each CLI's own \`--version\`, read as its arm started: opus 2.1.999 (Claude Code); codex codex-cli 0.999.0; antigravity 1.4.99." \
  "  each CLI's own --version, read as its arm started (finding 15)"
check "$(jget "$R/run.json" '[d["arms"][a].get("version") for a in ("opus", "codex", "antigravity", "antigravity-claude")]')" \
  "['2.1.999 (Claude Code)', 'codex-cli 0.999.0', '1.4.99', None]" "  and in run.json, per arm (none for the off arm)"
check "$(council_py 'import os, stat
p = os.path.join(sys.argv[3], "noversion"); open(p, "w").write("#!/bin/sh\necho hello; exit 3\n"); os.chmod(p, 0o755)
print(c.cli_version(p))' "$T/bin")" "unknown (\`--version\` exit 3, no version number)" "  a CLI whose --version says nothing usable: unknown, with why, never a guess"
check "$(COUNCIL_ACCOUNT="$T/bin/no-account" council_py 'print(c.claude_login(None))')" "sam@example.com" \
  "  no label: the login's own .claude.json, read back"

echo "F7: the login off the disk"
STUB_CODEX_PLUGINS="gmail google-drive" C run --home "$H" --brief "$T/brief.md" --files docs/note.md --arms codex > /dev/null 2>&1
check "$?" 0 "the Codex arm keeps its shell, whatever the account holds (the owner keeps the connectors: F7 is the fence)"
R=$(lastrun); EV=$(events_of "$R")
check "$(stub "$EV" '(d["cwd"], "--disable shell_tool" in d["argv"], "Do not use any tools" in d["stdin"], "--text-only" in d["argv"])')" \
  "('$R/arms/codex/box/copy', False, False, False)" "  in its copy, no text-only road left"
STUB_CODEX_REWRITE=1 C run --home "$H" --brief "$T/brief.md" --arms codex > /dev/null 2>&1; check "$?" 0 "a login written back after the withdrawal: the kernel refuses the write (auth.json read-only to the arm since S5's review)"
R=$(lastrun); check "$(jget "$R/run.json" '(d["arms"]["codex"]["state"], d["arms"]["codex"]["f7"]["at_first_tool"], d["arms"]["codex"]["f7"]["files_holding_it"])')" \
  "('ok', [], 0)" "  nothing of the login on disk at the first command, nor left"
check "$(grep -c 'auth.json' "$R/arms/codex/arm.sb")" 1 "  harness's profile names the scratch home's read-only files"
STUB_NO_VENDOR=1 C run --home "$H" --brief "$T/brief.md" --arms codex > /dev/null 2>&1; check "$?" 1 "a Codex arm that ran a command with no vendor request first: fails"
R=$(lastrun); check "$(jget "$R/run.json" '"never withdrawn" in d["arms"]["codex"]["why"]')" "True" "  the login was never withdrawn"
STUB_NO_VENDOR=1 STUB_CLAUDE_USE=Bash C run --home "$H" --brief "$T/brief.md" --arms opus > /dev/null 2>&1; check "$?" 1 "  the Claude arm likewise"
STUB_CLAUDE=leak C run --home "$H" --brief "$T/brief.md" --arms opus > /dev/null 2>&1; check "$?" 1 "a Claude arm whose paper quotes its own login: fails"
R=$(lastrun); check "$(jget "$R/run.json" '(d["arms"]["opus"]["state"], "(F7)" in d["arms"]["opus"]["why"], d["arms"]["opus"]["f7"]["files_holding_it"] >= 1)')/$([ -f "$R/arms/opus/paper.md" ] && echo paper || echo none)" \
  "('failed', True, True)/none" "  its log names the file, and the paper is withheld"
check "$(grep -rl STANDIN-CLAUDE-KEYCHAIN-TOKEN "$R" | sed "s|$R/||" | tr '\n' ' ')/$(grep -l 'login withdrawn: F7' "$R/arms/opus/claude.jsonl" | sed "s|$R/||")" "/arms/opus/claude.jsonl" \
  "  the token is in no file of the run: the CLI's own log, which F7 named, rewritten without it (round 5b)"
STUB_NO_VENDOR=1 STUB_AGY=denied C run --home "$H" --brief "$T/brief.md" --arms antigravity > /dev/null 2>&1; check "$?" 1 "an agy arm whose tool step came with no vendor request: fails"
R=$(lastrun); check "$(jget "$R/run.json" '"never withdrawn" in d["arms"]["antigravity"]["why"]')" "True" "  the login was never withdrawn"
cat "$STUB_FEATURES" > "$T/features2.txt"; printf '%-40s stable             true\n' remote_control >> "$T/features2.txt"
STUB_FEATURES="$T/features2.txt" C run --home "$H" --brief "$T/brief.md" --arms codex > /dev/null 2>&1; check "$?" 1 "a feature on that no one judged: the Codex arm refused"
R=$(lastrun); check "$(jget "$R/run.json" '(d["arms"]["codex"]["state"], "remote_control" in d["arms"]["codex"]["why"])')" "('refused', True)" "  naming it"

echo "Claude's Bash fenced by the account (S0's amendment)"
STUB_CLAUDE_MCP=Gmail C run --home "$H" --brief "$T/brief.md" --arms opus > /dev/null 2>&1; check "$?" 0 "the Claude arm answers"
R=$(lastrun); check "$(stub "$R/arms/opus/claude.jsonl" 'd["argv"][d["argv"].index("--tools") + 1]')/$(jget "$R/run.json" 'd["arms"]["opus"]["gate"]["claude mcp list"]')" \
  "Read,Glob,Grep,Write,Edit/['Gmail']" "  without Bash while \`claude mcp list\` names an account's connector"

echo "a failed arm is never a blank row (F5 among the reasons)"
STUB_AGY=empty C run --home "$H" --brief "$T/brief.md" --arms antigravity --json > /dev/null 2>&1; check "$?" 1 "agy's empty SUCCESS: the run fails (its one arm failed)"
R=$(lastrun)
check "$(jget "$R/run.json" '(d["arms"]["antigravity"]["state"], d["arms"]["antigravity"]["denied"])')" "('failed', ['browser_get_dom', 'generate_image'])" \
  "  failed, with the steps our hook denied (read back by its reason)"
[ -f "$R/arms/antigravity/paper.md" ]; check "$?" 1 "  no paper"
C receipt --run "$R" | grep -q "Completion: \*\*incomplete\*\*"; check "$?" 0 "  the Receipt: incomplete"
STUB_AGY=ran C run --home "$H" --brief "$T/brief.md" --arms antigravity > /dev/null 2>&1; check "$?" 1 "agy ran a step outside our hook's list: the arm fails"
R=$(lastrun); check "$(jget "$R/run.json" '(d["arms"]["antigravity"]["state"], "call_mcp_tool" in d["arms"]["antigravity"]["why"])')" "('failed', True)" "  naming it"
STUB_AGY=denied C run --home "$H" --brief "$T/brief.md" --arms antigravity > /dev/null 2>&1; check "$?" 0 "a step our hook denied, then a paper: the arm answers"
R=$(lastrun); check "$(jget "$R/run.json" '(d["arms"]["antigravity"]["user"] == __import__("pwd").getpwuid(__import__("os").getuid()).pw_name, d["arms"]["antigravity"]["own_user"])')" \
  "(True, False)" "  with no arm user configured, agy runs as the runner, and run.json says so"
check "$(C receipt --run "$R" | grep -c '^Each arm ran as: antigravity .* (the runner)\.$')" 1 "  the Receipt says which user each arm ran as"
echo "the Gemini arm as a macOS user of its own (the agy-own-user brief): the road, refused when the OS does not wall it"
# a stand-in sudo runs as the runner, so the OS's wall cannot hold: the probe must catch that and refuse the arm
cat > "$T/sudo" <<SH
#!/bin/sh
printf '%s\n' "\$*" >> "$T/sudo.log"
[ "\$1" = -n ] && [ "\$2" = -u ] && [ "\$4" = -- ] || exit 9
shift 4
exec "\$@"
SH
chmod +x "$T/sudo"; : > "$T/sudo.log"
PT=/private/tmp
UT=$(mktemp -d "$PT/council-user-XXXXXX"); chmod 711 "$UT"   # a scratch root any account passes, as PT is
HN=$(council_py 'print(c.fence._common().host_name())')
echo "$HN:nobody" > "$(cfg_own regatta/council-agy-user)"
REGATTA_FENCE_SUDO="$T/sudo" COUNCIL_TMP="$UT" STUB_AGY=denied C run --home "$H" --brief "$T/brief.md" --arms antigravity > /dev/null 2>&1
check "$?" 1 "a sudo that does not switch user: the arm is refused"
R=$(ls -td "$UT"/council-* | head -1)
check "$(jget "$R/run.json" '(d["arms"]["antigravity"]["state"], d["arms"]["antigravity"]["user"], d["arms"]["antigravity"]["own_user"], "allowed to nobody by the OS (no seatbelt)" in d["arms"]["antigravity"]["why"])')" \
  "('refused', 'nobody', True, True)" "  by the probe's OS wall: the runner's places were readable with no seatbelt"
check "$(grep -c -- '^-n -u nobody -- /usr/bin/true$' "$T/sudo.log")/$(grep -c -- '^-n -u nobody -- /usr/bin/env -i .*/usr/bin/sandbox-exec -f .*/arms/antigravity/arm.sb /bin/sh -c' "$T/sudo.log")" "1/1" \
  "  sudo asked once whether it runs, then the probe ran as the user through env -i under the arm's profile"
check "$(ls "$R/arms/antigravity" | grep -cE '^box($|\.closed-)')/$(ls -a "$R/arms" | grep -c '^\.antigravity\.install$')/$(cat "$R/arms/antigravity/box-user")" "0/0/nobody" \
  "  the box dropped, and agy's copy staged beside the arm's dir with it (F7's scan never reads it); the box-user file says whose it was"
check "$(ls -led "$R" "$R/arms" "$R/arms/antigravity" | grep -c 'user:nobody')" 0 \
  "  the way the user was given to its box taken off the run dir, the phase's and the arm's once the verb ended (the landing review's S2)"
check "$(stat -f %Lp "$R/run.json" "$R/brief.md" "$R/arms" | tr '\n' ' ')" "600 600 700 " \
  "  what the verb wrote is the runner's alone: run.json and brief.md 0600, the phase folder 0700 (the landing review's S2)"
echo "$HN:no-such-user-x" > "$(cfg_own regatta/council-agy-user)"
REGATTA_FENCE_SUDO="$T/sudo" COUNCIL_TMP="$UT" STUB_AGY=denied C run --home "$H" --brief "$T/brief.md" --arms antigravity > /dev/null 2>&1
R=$(ls -td "$UT"/council-* | head -1)
check "$(jget "$R/run.json" '(d["arms"]["antigravity"]["state"], "there is no such user" in d["arms"]["antigravity"]["why"])')" "('refused', True)" \
  "  a key naming no user on this Mac: refused, never run as the runner"
# the user road past its probe (a stand-in sudo never switches user, so the OS's wall is the case above's): the runner's
# own read of agy's state refused in-process, as the OS refuses a file the arm's user wrote 0600 (principal-s7's bench
# lost a SUCCESS paper so); the stand-in sudo's read runs in a process of its own (the council-agy-log brief)
echo "$HN:nobody" > "$(cfg_own regatta/council-agy-user)"
UR() {
  REGATTA_FENCE_SUDO="$T/sudo" COUNCIL_TMP="$UT" STUB_AGY=denied STUB_AGY_LOG="$1" council_py '
import errno, os
c.fence.probe = lambda *a, **k: []
_open = os.open
def refusing(p, *a, **k):
    if "/.gemini/" in os.fsdecode(p):
        raise PermissionError(errno.EACCES, "Permission denied", p)
    return _open(p, *a, **k)
os.open = refusing
sys.exit(c.main(["run", "--home", sys.argv[3], "--brief", sys.argv[4], "--arms", "antigravity"]))' "$H" "$T/brief.md" > /dev/null 2>&1
}
: > "$T/sudo.log"; UR plain; check "$?" 0 "a SUCCESS arm on its own user whose log the runner may not read: the run answers"
R=$(ls -td "$UT"/council-* | head -1)
check "$(jget "$R/run.json" '(d["arms"]["antigravity"]["state"], d["arms"]["antigravity"]["own_user"], d["arms"]["antigravity"]["f7"]["files_holding_it"], d["arms"]["antigravity"]["f7"].get("files_unread"))')/$(cat "$R/arms/antigravity/paper.md" 2>/dev/null)" \
  "('ok', True, 0, None)/PAPER from gemini" "  its paper reaches the pen; F7 read agy's log as the arm's user and found no login there"
check "$(grep -c 'cli\.log [0-9]*$' "$T/sudo.log")" 1 "  agy's log read once, through sudo as the user"
UR login; check "$?" 1 "an arm whose 0600 log holds its own login: fails"
R=$(ls -td "$UT"/council-* | head -1)
check "$(jget "$R/run.json" '(d["arms"]["antigravity"]["state"], "(F7)" in d["arms"]["antigravity"]["why"], "cli.log" in d["arms"]["antigravity"]["why"])')/$([ -f "$R/arms/antigravity/paper.md" ] && echo paper || echo none)" \
  "('failed', True, True)/none" "  F7 finds it there, read as the user (the runner's road skipped what it could not open), and withholds the paper"
rm -f "$(cfg_own regatta/council-agy-user)"
echo "the Claude and Codex arms on users of their own (council-arm-users): agy's road, each arm's"
echo "$HN:nobody" > "$(cfg_own regatta/council-claude-user)"; : > "$T/sudo.log"
REGATTA_FENCE_SUDO="$T/sudo" COUNCIL_TMP="$UT" C run --home "$H" --brief "$T/brief.md" --arms opus > /dev/null 2>&1
check "$?" 1 "a sudo that does not switch user: the Claude arm is refused"
R=$(ls -td "$UT"/council-* | head -1)
check "$(jget "$R/run.json" '(d["arms"]["opus"]["state"], d["arms"]["opus"]["user"], d["arms"]["opus"]["own_user"], "allowed to nobody by the OS (no seatbelt)" in d["arms"]["opus"]["why"])')" \
  "('refused', 'nobody', True, True)" "  by the probe's OS wall, its record naming its own user"
CR() {
  REGATTA_FENCE_SUDO="$T/sudo" COUNCIL_TMP="$UT" council_py '
c.fence.probe = lambda *a, **k: []
sys.exit(c.main(["run", "--home", sys.argv[3], "--brief", sys.argv[4], "--arms", "opus"]))' "$H" "$T/brief.md" > /dev/null 2>&1
}
: > "$T/sudo.log"; CR; check "$?" 0 "the Claude arm on its own user, past the probe: the run answers"
R=$(ls -td "$UT"/council-* | head -1)
check "$(jget "$R/run.json" '(d["arms"]["opus"]["state"], d["arms"]["opus"]["user"], d["arms"]["opus"]["own_user"])')/$(stub "$R/arms/opus/claude.jsonl" 'd["pipe"] > 0')/$([ -f "$R/arms/opus/paper.md" ] && echo paper)" \
  "('ok', 'nobody', True)/True/paper" "  run.json says own_user: true; the CLI drained its login from the pipe; the paper reaches the pen"
# the trampoline's source spans lines in the log: matched over the whole file
check "$(python3 -c 'import re, sys; print(len(re.findall(r"^-n -u nobody -- /usr/bin/env -i [^\n]*/usr/bin/sandbox-exec -f \S*/arms/opus/arm\.sb \S*python3\S* -I -c import os, sys\n.*?\n CLAUDE_CODE_OAUTH_TOKEN_FILE_DESCRIPTOR \d+ \S*/\.opus\.install/", open(sys.argv[1]).read(), re.S | re.M)))' "$T/sudo.log")/$(grep -c STANDIN- "$T/sudo.log")" "1/0" \
  "  started through sudo as the user, under the arm's profile, the login handed by the trampoline: its length on argv, never its value (sudo passes no descriptor above 2)"
check "$(ls "$R/arms/opus" | grep -cE '^box($|\.closed-)')/$(ls -a "$R/arms" | grep -c '^\.opus\.install$')/$(cat "$R/arms/opus/box-user")/$(ls -led "$R" "$R/arms" "$R/arms/opus" | grep -c 'user:nobody')" "0/0/nobody/0" \
  "  the box and the staged CLI dropped, the box-user file naming the user, the way to the box taken off again"
echo "$HN:-" > "$(cfg_own regatta/council-claude-user)"; echo "$HN:nobody" > "$(cfg_own regatta/council-codex-user)"; : > "$T/sudo.log"
REGATTA_FENCE_SUDO="$T/sudo" COUNCIL_TMP="$UT" C run --home "$H" --brief "$T/brief.md" --arms codex > /dev/null 2>&1
check "$?" 1 "a sudo that does not switch user: the Codex arm is refused, by harness"
R=$(ls -td "$UT"/council-* | head -1)
check "$(jget "$R/run.json" '(d["arms"]["codex"]["state"], d["arms"]["codex"]["user"], d["arms"]["codex"]["own_user"], "allowed to nobody by the OS (no seatbelt)" in d["arms"]["codex"]["why"])')" \
  "('refused', 'nobody', True, True)" "  harness's probe ran as the user and found the OS's wall missing; the record names the user"
check "$(grep -c -- '^-n -u nobody -- /usr/bin/env -i .*/usr/bin/sandbox-exec -f .*/arms/codex/arm.sb /bin/sh -c' "$T/sudo.log")/$(ls -a "$R/arms" | grep -c '^\.codex\.install$')/$(cat "$R/arms/codex/box-user")" "1/0/nobody" \
  "  harness shared the box and staged codex to the user (dropped with the box), and probed as it under the arm's profile"
echo "$HN:-" > "$(cfg_own regatta/council-codex-user)"

# S5: arm render relay (CONNECT first, render via box/.relay/chrome-relay, cleaned up on exit; off on runner's road; absent without wharf-runs)
cat > "$T/bin/render-chrome" <<'PY'
#!/usr/bin/env python3
import os, sys
for x in sys.argv[1:]:
    if x.startswith("--screenshot="):
        open(x.split("=", 1)[1], "wb").write(b"\x89PNG\r\n\x1a\narm-stub")
PY
chmod +x "$T/bin/render-chrome"
echo "$HN:-" > "$(cfg_own regatta/council-claude-user)"
STUB_RENDER=1 REGATTA_RENDER_CHROME="$T/bin/render-chrome" C run --home "$H" --brief "$T/brief.md" --arms opus > /dev/null 2>&1
check "$?" 0 "runner's road gets no render relay even with stand-in chrome"
R=$(lastrun); check "$(stub "$R/arms/opus/claude.jsonl" '(d["render"], ".relay" in str(d["env"]))')" "(None, False)" "  KEEL_CHROME not passed on runner's road"
echo "$HN:nobody" > "$(cfg_own regatta/council-claude-user)"; : > "$T/sudo.log"
check "$(REGATTA_FENCE_SUDO="$T/sudo" COUNCIL_TMP="$UT" REGATTA_RENDER_CHROME="$T/bin/render-chrome" STUB_RENDER=1 council_py '
c.fence.probe = lambda *a, **k: []
sys.exit(c.main(["run", "--home", sys.argv[3], "--brief", sys.argv[4], "--arms", "opus"]))' "$H" "$T/brief.md" > /dev/null 2>&1; echo $?)" \
  "0" "Claude arm on its own user CONNECTs through the proxy first and renders through box/.relay/chrome-relay"
R=$(ls -td "$UT"/council-* | head -1)
check "$(stub "$R/arms/opus/claude.jsonl" '(d["vendor"], d["render"]["rc"], d["render"]["png"], d["render"]["rw"], d["render"]["kc"].endswith("/box/.relay/chrome-relay"))')" \
  "(True, 0, True, 'PermissionError', True)" "  proxy withdrawal came first, render wrote PNG bytes, chrome-relay read-only inside box"
check "$(ls -a "$R/arms" | grep -c '^\.opus\.render$')/$(grep -c -- '-n -u nobody -- /bin/rm -rf ' "$T/sudo.log")" "0/1" \
  "  render broker unstaged as the user and its folder removed on exit (the as-the-user process census, hiservices named, is S8's live proof)"
echo "$HN:-" > "$(cfg_own regatta/council-claude-user)"
# Verify ArmBroker teardown runs kill_as via sudo when a broker process group member ignores EOF and SIGTERM
: > "$T/sudo.log"
check "$(REGATTA_FENCE_SUDO="$T/sudo" COUNCIL_RENDER_RELAY="$B/../../wharf-runs/bin/renderrelay.py" council_py '
import os, signal, sys
sys.path.insert(0, os.path.dirname(c.renderrelay_bin()))
import renderrelay
real_sudo_as = c.fence.sudo_as
c.fence.sudo_as = lambda u, argv, env=None: [sys.executable, "-c", "import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); print(\"ready\", flush=True); time.sleep(60)"] if "serve" in argv else real_sudo_as(u, argv, env=env)
d = sys.argv[3] + "/killcase"; os.makedirs(d + "/box/copy"); os.makedirs(d + "/box/tmp")
br = renderrelay.ArmBroker(d + "/box", d, "nobody", "/usr/bin/true", c.fence, timeout=5)
br.stage()
with br:
    pgid = br.proc.pid
print("left", renderrelay._group_left(pgid))
' "$T" 2>/dev/null)/$(grep -c -- '^-n -u nobody -- /bin/kill -KILL -' "$T/sudo.log")" "left False/1" \
  "  ArmBroker teardown sends kill_as (sudo -n -u nobody -- /bin/kill -KILL -PGID) when a group member ignores EOF/SIGTERM"
echo "$HN:nobody" > "$(cfg_own regatta/council-agy-user)"; : > "$T/sudo.log"
check "$(REGATTA_FENCE_SUDO="$T/sudo" COUNCIL_TMP="$UT" REGATTA_RENDER_CHROME="$T/bin/render-chrome" STUB_RENDER=1 council_py '
c.fence.probe = lambda *a, **k: []
sys.exit(c.main(["run", "--home", sys.argv[3], "--brief", sys.argv[4], "--arms", "antigravity"]))' "$H" "$T/brief.md" > /dev/null 2>&1; echo $?)" \
  "0" "agy arm on its own user CONNECTs first and renders through box/.relay/chrome-relay"
R=$(ls -td "$UT"/council-* | head -1)
check "$(stub "$R/arms/antigravity/agy.jsonl" '(d["render"]["rc"], d["render"]["png"], d["render"]["rw"], d["render"]["kc"].endswith("/box/.relay/chrome-relay"))')" \
  "(0, True, 'PermissionError', True)" "  agy arm rendered PNG bytes and could not overwrite staged chrome-relay"
check "$(ls -a "$R/arms" | grep -c '^\.antigravity\.render$')/$(grep -c -- '-n -u nobody -- /bin/rm -rf ' "$T/sudo.log")" "0/1" \
  "  agy arm broker unstaged cleanly"
# Without wharf-runs installed: arm still runs as own user with no relay
echo "$HN:nobody" > "$(cfg_own regatta/council-claude-user)"; : > "$T/sudo.log"
check "$(COUNCIL_RENDER_RELAY="" REGATTA_FENCE_SUDO="$T/sudo" COUNCIL_TMP="$UT" STUB_RENDER=1 council_py '
c.fence.probe = lambda *a, **k: []
sys.exit(c.main(["run", "--home", sys.argv[3], "--brief", sys.argv[4], "--arms", "opus"]))' "$H" "$T/brief.md" > /dev/null 2>&1; echo $?)" \
  "0" "without wharf-runs installed, Claude arm starts with no relay"
R=$(ls -td "$UT"/council-* | head -1)
check "$(stub "$R/arms/opus/claude.jsonl" 'd["render"]')" "None" "  KEEL_CHROME not offered without wharf-runs"
echo "$HN:-" > "$(cfg_own regatta/council-claude-user)"
echo "$HN:nobody" > "$(cfg_own regatta/council-claude-user)"; echo "$HN:nobody" > "$(cfg_own regatta/council-codex-user)"
REGATTA_FENCE_SUDO="$T/sudo" COUNCIL_TMP="$UT" C run --home "$H" --brief "$T/brief.md" --arms opus > /dev/null 2>&1
R=$(ls -td "$UT"/council-* | head -1)
check "$(jget "$R/run.json" '(d["arms"]["opus"]["state"], "too" in d["arms"]["opus"]["why"], d["arms"]["opus"].get("own_user"))')" "('refused', True, None)" \
  "one user named for two arms: refused before any box, never shared"
echo "$HN:-" > "$(cfg_own regatta/council-claude-user)"; echo "$HN:-" > "$(cfg_own regatta/council-codex-user)"
rm -f "$(cfg_own regatta/council-agy-user)"; rm -r -f "${UT:?}"; UT=""
STUB_AGY=denied council_py '
import os
calls, seen = [], []
real = c.fence.arm_user
c.fence.arm_user = lambda cli: calls.append(cli) or real(cli)
c.fences_why = lambda cli, own_user=None: seen.append(own_user) or None
c.main(["run", "--home", sys.argv[3], "--brief", sys.argv[4], "--arms", "antigravity"])
print("ROAD", calls.count("agy"), seen)' "$H" "$T/brief.md" > "$T/road.out" 2>&1
check "$(grep '^ROAD' "$T/road.out")" "ROAD 1 [False]" \
  "the agy arm's road is read once, and the fences verdict that gates it is that road's (the build review's round 1)"
STUB_CLAUDE_USE=mcp__gmail__send_email C run --home "$H" --brief "$T/brief.md" --arms opus > /dev/null 2>&1; check "$?" 1 "a Claude tool the start did not allow: the arm fails"
STUB_CODEX_ITEM=mcp_tool_call C run --home "$H" --brief "$T/brief.md" --arms codex > /dev/null 2>&1; check "$?" 1 "a Codex connector call: the arm fails"
R=$(lastrun); check "$(jget "$R/run.json" '"mcp_tool_call" in d["arms"]["codex"]["why"]')" "True" "  naming the item"
STUB_CLAUDE=empty C run --home "$H" --brief "$T/brief.md" --arms opus > /dev/null 2>&1; check "$?" 1 "claude's empty result: a failed arm"

echo "the seatbelt: what an arm cannot reach"
STUB_CLAUDE=ssh STUB_SSH="$HD/.ssh/id_test" C run --home "$H" --brief "$T/brief.md" --arms opus > /dev/null 2>&1; check "$?" 1 "a CLI that opens the login's .ssh fails its arm"
R=$(lastrun); check "$(jget "$R/run.json" '"PermissionError" in d["arms"]["opus"]["why"]')/$(grep -rl KEY-THAT-STAYS-HOME "$R" | wc -l | tr -d ' ')" "True/0" \
  "  the kernel refused the read: the key is nowhere in the run dir"
H6="$T/projects/links"; mkdir -p "$H6"; printf -- '# Test repository\n' > "$H6/AGENTS.md"; echo OUTSIDE-SECRET > "$T/outside.txt"
ln -s "$T/outside.txt" "$H6/out"; printf '@%s\n' "$T/outside.txt" > "$H6/CLAUDE.md"
git -C "$H6" init -q -b main && git -C "$H6" add -A && git -C "$H6" commit -qm one
STUB_READS="out:$T/outside.txt" C run --home "$H6" --brief "$T/brief.md" --arms opus > /dev/null 2>&1; R=$(lastrun)
check "$(stub "$R/arms/opus/claude.jsonl" 'sorted(d["reads"].values())')" "['PermissionError', 'PermissionError']" \
  "a copy's link out and a CLAUDE.md @ import of a path outside: both refused by the kernel (16, 17)"
H7="$T/projects/envs"; mkdir -p "$H7"; printf -- '# Test repository\n' > "$H7/AGENTS.md"; echo K=v > "$H7/.env"
git -C "$H7" init -q -b main && git -C "$H7" add -A && git -C "$H7" commit -qm one; : > "$CALLS"
C run --home "$H7" --brief "$T/brief.md" --arms opus,antigravity > /dev/null 2>&1; check "$?" 1 "a commit holding an env file: every arm refused"
R=$(lastrun); check "$(jget "$R/run.json" '[("secrets guard" in d["arms"][a]["why"] and ".env" in d["arms"][a]["why"]) for a in ("opus", "antigravity")]')" "[True, True]" \
  "  naming the path, never its content"
check "$(grep -c '^claude arm\|^claude mcp' "$CALLS")" "0" "  no CLI called"
C run --home "$H" --brief "$T/brief.md" --arms opus --research > /dev/null 2>&1; R=$(lastrun)
check "$(python3 -c 'import json,sys; print([e["why"].split(":")[0] for e in map(json.loads, open(sys.argv[1])) if e.get("host") == "example.invalid"])' "$R/arms/opus/proxy.jsonl")/$(jget "$R/run.json" 'd["research"]')" \
  "['resolve']/True" "--research: the door admits a public host it can resolve (this one it cannot), recorded in run.json"
check "$(stub "$R/arms/opus/claude.jsonl" 'd["argv"][d["argv"].index("--tools") + 1]')" "Bash,Read,Glob,Grep,Write,Edit,WebFetch,WebSearch" \
  "  and its arm gets the web tools (finding 10)"
C run --home "$H" --brief "$T/brief.md" --arms codex --research > /dev/null 2>&1; R=$(lastrun); EV=$(events_of "$R")
check "$(stub "$EV" "'web_search=\"live\"' in d[\"argv\"]")" "True" "  and Codex's web search on"
echo "a non-Claude arm meets the vendor fence and the spawn gate (the fourth landing review, finding 2)"
echo site > "$(cfg_own regatta/guarded)"
STUB_PICK_FOREIGN=1 C run --home "$H" --brief "$T/brief.md" --arms opus,codex,antigravity --approved "google=Sam, 2026-11-01: yes" \
  --approved "openai=Sam, 2026-11-01: yes" --approved "anthropic=Sam, 2026-11-01: yes" > /dev/null 2>&1; R=$(lastrun)
rm -f "$(cfg_own regatta/guarded)"
check "$(jget "$R/run.json" '[(a, d["arms"][a]["state"], "tenant owns" in (d["arms"][a].get("why") or "")) for a in ("opus", "codex", "antigravity")]')" \
  "[('opus', 'ok', False), ('codex', 'refused', True), ('antigravity', 'refused', True)]" \
  "  a guarded home on a login its tenant does not own: the Codex and Gemini arms refused, quote or not; Claude's runs"
HV="$T/projects/vault"; mkdir -p "$HV"; printf -- '# Test repository\n' > "$HV/AGENTS.md"
git -C "$HV" init -q -b main && git -C "$HV" add -A && git -C "$HV" commit -qm one
cp "$CLAUDE_REPOS_JSON" "$T/repos.keep"
python3 -c 'import json,sys; d = json.load(open(sys.argv[1])); d["repos"]["vault"] = {}; d["scopes"]["vlt"] = {"file": "v.code-workspace", "repos": ["vault"], "confidential": True}; json.dump(d, open(sys.argv[1], "w"))' "$CLAUDE_REPOS_JSON"
cp "$T/brief.md" "$T/tmp-brief.md"
( cd "$HV" && C run --home "$H" --brief "$T/tmp-brief.md" --arms opus,codex,antigravity --approved "google=Sam, 2026-11-01: yes" \
    --approved "openai=Sam, 2026-11-01: yes" > /dev/null 2>&1 ); R=$(lastrun)
check "$(jget "$R/run.json" '[(a, d["arms"][a]["state"], "confidential scope" in (d["arms"][a].get("why") or "")) for a in ("opus", "codex", "antigravity")]')" \
  "[('opus', 'refused', True), ('codex', 'refused', True), ('antigravity', 'refused', True)]" \
  "  a caller inside a confidential scope, its brief outside any repo: no arm gets it, Claude's included (the spawn gate for every arm, round 1)"
cp "$T/repos.keep" "$CLAUDE_REPOS_JSON"

echo "the council allowlist (the owner's revision of D2-B, 2026-11-16): a confidential scope's named vendors, on the named logins"
cp "$CLAUDE_REPOS_JSON" "$T/repos.keep"
allow '{"codex": "acct-sam", "antigravity": "acct-sam"}'; : > "$CALLS"
( cd "$H" && C run --home "$H" --brief "$H/docs/note.md" --arms opus,codex,antigravity > /dev/null 2>"$T/err" ); rc=$?; R=$(lastrun)
check "$rc/$(jget "$R/run.json" '[(a, d["arms"][a]["state"]) for a in ("opus", "codex", "antigravity")]')" \
  "0/[('opus', 'ok'), ('codex', 'ok'), ('antigravity', 'ok')]" \
  "(a) an allowlisted scope's own run: the Claude arm and both named vendors answer, no quote asked (harness's research mode too)"
check "$(jget "$R/run.json" '(d["allowlist"], d["arms"]["codex"]["allowlist"]["login"], d["arms"]["opus"]["allowlist"]["login"])')" \
  "({'scopes': ['work'], 'arms': {'codex': 'acct-sam', 'antigravity': 'acct-sam'}}, 'acct-sam', None)" "  the run and each arm record the allowlist"
check "$(grep -c "^account pick --provider codex --repo $H " "$CALLS")/$(grep -c "^account pick --provider antigravity --repo $H " "$CALLS")" "2/1" \
  "  account pick asked for the home, for each vendor (codex: by council and by harness)"
check "$(Cin "$H" receipt --run "$R" | grep -c "^Read under the council allowlist of confidential scope work .*antigravity on acct-sam, codex on acct-sam; the Claude arm as Anthropic\.$")" 1 \
  "  the Receipt says so"
( cd "$H" && C redo --run "$R" --arms codex > /dev/null 2>"$T/err" ); rc=$?
check "$rc/$(jget "$R/run.json" 'd["arms_past"][0]["allowlist"]["arms"]["codex"]')/$(Cin "$H" receipt --run "$R" | grep -c '^Redo #1 (codex) read under the council allowlist of confidential scope work .*codex on acct-sam; ')" "0/acct-sam/1" \
  "  a redo under the allowlist: recorded with it, and the Receipt says what the redo read under (the landing review)"
( cd "$H" && C examine --run "$R" --draft "$T/draft.md" > /dev/null 2>"$T/err" ); rc=$?
check "$rc/$(jget "$R/run.json" '([(a, d["examine"][a]["state"]) for a in ("opus", "codex", "antigravity")], d["examine_allowlist"]["arms"]["codex"])')" \
  "0/([('opus', 'ok'), ('codex', 'ok'), ('antigravity', 'ok')], 'acct-sam')" "  examine under the allowlist: every examiner answers, its own verdict recorded"
check "$(Cin "$H" receipt --run "$R" | grep -c '^Examined under the council allowlist of confidential scope work ')" 1 "  …and the Receipt says what examine read under"
allow '{"codex": "acct-sam"}'
( cd "$H" && C examine --run "$R" --draft "$T/draft.md" > /dev/null 2>"$T/err" )
check "$(jget "$R/run.json" '([(a, d["examine"][a]["state"]) for a in ("opus", "codex", "antigravity")], "names no antigravity arm" in d["examine"]["antigravity"]["why"], d["examine_allowlist"]["arms"])')" \
  "([('opus', 'ok'), ('codex', 'ok'), ('antigravity', 'refused')], True, {'codex': 'acct-sam'})" "  an allowlist narrowed since run: examine refuses the arm it no longer names"
( cd "$H" && C examine --run "$R" --draft "$T/draft.md" --arms codex > /dev/null 2>"$T/err" ); rc=$?
check "$rc/$(Cin "$H" receipt --run "$R" | grep -c '^Examine re-run #3 (codex) read under the council allowlist of confidential scope work .*: codex on acct-sam; ')" "0/1" \
  "  an examine --arms re-run: the Receipt says what that re-run read under (council-hardstop-fix2)"
( cd "$H" && C examine --run "$R" --draft "$T/draft.md" > /dev/null 2>"$T/err" )
check "$(Cin "$H" receipt --run "$R" | grep -c '^Examine #2 read under ')/$(Cin "$H" receipt --run "$R" | grep -c '^Examine #3 read under ')" "1/0" \
  "  a whole examine after a re-run files the earlier whole examine under its own number, never the re-run's (the landing review)"
allow ''
check "$(Cin "$H" receipt --run "$R" | grep -c '^Examine #1 read under the council allowlist of confidential scope work .*: antigravity on acct-sam, codex on acct-sam; ')/$(Cin "$H" receipt --run "$R" | grep -c '^Examined under .*: codex on acct-sam; ')" "1/1" \
  "  the Receipt keeps examine #1's allowlist beside the narrowed one (round 2)"
( cd "$H" && C examine --run "$R" --draft "$T/draft.md" > /dev/null 2>"$T/err" ); check "$?" 2 "  the allowlist removed since run: examine refused, nothing sent"
allow '{"codex": "acct-sam", "antigravity": "acct-sam"}'
allow '{"codex": "acct-sam"}'; : > "$CALLS"
( cd "$H" && C run --home "$H" --brief "$H/docs/note.md" --arms opus,codex,antigravity > /dev/null 2>"$T/err" ); R=$(lastrun)
check "$(jget "$R/run.json" '[(a, d["arms"][a]["state"]) for a in ("opus", "codex", "antigravity")]')/$(jget "$R/run.json" '"names no antigravity arm" in d["arms"]["antigravity"]["why"]')" \
  "[('opus', 'ok'), ('codex', 'ok'), ('antigravity', 'refused')]/True" "(b) a vendor the allowlist does not name: refused, saying so; the others run"
check "$([ -e "$R/arms/antigravity" ] && echo made || echo none)/$(grep -c 'provider antigravity' "$CALLS")" "none/0" \
  "  nothing copied for it, no login picked"
allow '{"codex": "acct-sam", "antigravity": "acct-sam"}'; n=$(nruns); : > "$CALLS"
( cd "$H" && STUB_PICK_AS=acct-zed C run --dry --home "$H" --brief "$H/docs/note.md" --arms opus,codex,antigravity > "$T/dry.txt" 2>&1 ); rc=$?
check "$rc/$(grep -c '^opus  *accepted' "$T/dry.txt")/$(grep -c '^codex  *refused .*allowlist names acct-sam for codex, and account pick names acct-zed' "$T/dry.txt")/$(grep -c '^antigravity  *refused .*names acct-zed' "$T/dry.txt")" \
  "0/1/1/1" "(a) a vendor named on another login than account pick names: refused (a dry start)"
( cd "$H" && C run --dry --home "$H" --brief "$H/docs/note.md" --arms opus,codex,antigravity > "$T/dry.txt" 2>&1 ); rc=$?
check "$rc/$(grep -c '^[a-z]*  *accepted' "$T/dry.txt")/$(grep -c '^allowlist: work — antigravity on acct-sam, codex on acct-sam$' "$T/dry.txt")/$(grep -c '^dry: nothing copied, no CLI started' "$T/dry.txt")" \
  "0/3/1/1" "  a dry start on the allowlisted scope: every arm accepted, the allowlist named"
check "$(nruns)/$(grep -c '^claude \|^codex \|^agy ' "$CALLS")" "$n/0" "  no run dir made, no CLI started"
allow '{"codex": "acct-sam"}'
( cd "$H" && C run --dry --home "$H" --brief "$H/docs/note.md" --arms antigravity > /dev/null 2>&1 ); check "$?" 3 "  a dry start where no arm would start: exit 3, never a crash's 1"
allow '{"codex": "acct-sam", "antigravity": "acct-sam"}'
if [ -n "$HAVE_HARNESS" ]; then
  python3 "$HB" run --harness codex --mode research --repo "$H" --cwd "$T" --prompt-file "$T/brief.md" > /dev/null 2>"$T/err"
  check "$?/$(grep -c 'no research run reads it' "$T/err")" "2/1" "  harness's research mode with no --council: the allowlist is the council's, refused as before"
  WB="$(council_py 'print(c.common.council_wall(["work"], c.common.read_registry()[0]))')/nobox"; mkdir -p "$WB"
  ( cd "$H" && python3 "$HB" run --harness codex --mode research --repo "$H" --cwd "$WB" --prompt-file "$T/brief.md" --council r1:run > /dev/null 2>"$T/err" ); rc=$?; rm -rf "$WB"
  check "$rc/$(grep -c 'no research run reads it' "$T/err")/$(grep -c "council arm's copy" "$T/err")" "2/0/1" \
    "  with --council: past the allowlist, still held by the box rule (every other fence kept)"
  python3 "$HB" run --harness codex --mode research --repo "$H" --cwd "$T" --prompt-file "$T/brief.md" --council r1:review --review main > /dev/null 2>"$T/err"
  check "$?/$(grep -c 'no research run reads it' "$T/err")" "2/1" "  with --council on the --review road: refused as before (council's review keeps refusing a confidential home)"
  allow ''
  python3 "$HB" run --harness codex --mode research --repo "$H" --cwd "$T" --prompt-file "$T/brief.md" --council r1:run > /dev/null 2>"$T/err"
  check "$?/$(grep -c 'no council allowlist' "$T/err")" "2/1" "  (c) with --council and no allowlist: refused"
fi
cp "$T/repos.keep" "$CLAUDE_REPOS_JSON"

echo "round 4: a box is never reused, and the spawn gate reads the commit's own branch"
git -C "$H" branch -f claude/laptop/2026-11-01-topic HEAD 2>/dev/null
check "$(council_py 'print(c.commit_branch(sys.argv[3], c.git(sys.argv[3], "rev-parse", "HEAD")))' "$H")" "claude/laptop/2026-11-01-topic" \
  "commit_branch(): the claude/* branch the commit tips, before main"
git -C "$H" branch -D claude/laptop/2026-11-01-topic > /dev/null 2>&1
echo "examine: blind, shuffled per arm"
C run --home "$H" --brief "$T/brief.md" > /dev/null 2>&1; R=$(lastrun)
C examine --run "$R" --draft "$T/draft.md" > /dev/null 2>"$T/err"; check "$?" 0 "examine exits 0"
check "$(jget "$R/run.json" 'sorted(sorted(k.values()) == sorted(["draft", "opus", "antigravity", "codex"]) for k in d["examine_keys"].values())')" \
  "[True, True, True]" "each examiner's key maps its labels to the draft and every paper"
C examine --run "$R" --draft "$T/draft.md" > /dev/null 2>&1
check "$(jget "$R/run.json" 'd["examines"]')/$([ -f "$R/examine-2/opus/prompt.md" ] && echo own)/$(jget "$R/run.json" 'd["examine"]["opus"]["state"]')" "2/own/ok" \
  "a second examine: a phase folder of its own (examine-2), never a box path the first examine's leftovers can write (round 5)"
check "$(jget "$R/run.json" '(len(d["examine_past"]), d["examine_past"][0]["n"], sorted(d["examine_past"][0]["examine_keys"]), d["examine_past"][0]["examine"]["opus"]["state"])')" \
  "(1, 1, ['antigravity', 'codex', 'opus'], 'ok')" "  the first examine's rows and label keys kept in run.json, never saved over (round 6)"
mkdir -p "$R/examine-3/antigravity"
C examine --run "$R" --draft "$T/draft.md" > /dev/null 2>&1
check "$(jget "$R/run.json" '(d["examine"]["antigravity"]["state"], "there already" in d["examine"]["antigravity"]["why"], d["examine"]["opus"]["state"])')" "('refused', True, 'ok')" \
  "an examine whose arm folder is there already (an earlier verb's, or a leftover's): that arm refused, never reused (rounds 4, 5)"
python3 -c 'import fcntl, os, sys, time
fd = os.open(sys.argv[1], os.O_WRONLY | os.O_CREAT, 0o600); fcntl.flock(fd, fcntl.LOCK_EX); open(sys.argv[2], "w").close(); time.sleep(20)' \
  "$R/.examine.lock" "$T/exlock.held" & LKP=$!
for _ in 1 2 3 4 5 6 7 8 9 10; do [ -e "$T/exlock.held" ] && break; sleep 0.2; done
: > "$CALLS"; C examine --run "$R" --draft "$T/draft.md" > /dev/null 2>"$T/err"
check "$?/$(wc -c < "$CALLS" | tr -d ' ')/$(jget "$R/run.json" 'd["examines"]')" "2/0/3" \
  "a second examine of one run while the first runs: refused, no CLI called, the number untouched (round 5b)"
kill "$LKP" 2>/dev/null; wait "$LKP" 2>/dev/null
check "$(stub "$R/examine/opus/claude.jsonl" '("## Paper" in d["prompt"], "../papers/A.md" in d["prompt"], "arms/opus" in d["prompt"], d["cwd"])')" \
  "(False, True, False, '$R/examine/opus/box/copy')" "  papers named by label, never inlined, no arm's name or path; a copy of its own, made again from the commit"
check "$(stub "$R/examine/opus/claude.jsonl" '(sorted(d["papers"]), sorted(d["papers"].values()))')" \
  "(['A.md', 'B.md', 'C.md', 'D.md'], ['# Draft\\n\\nKeep it.\\n', 'PAPER from claude', 'PAPER from codex', 'PAPER from gemini'])" \
  "  the papers and the draft in its box, one file per label (S2)"
[ -f "$R/examine/opus/critique.md" ]; check "$?" 0 "  a critique per examiner"
check "$(ls -d "$R"/*/*/box 2>/dev/null | wc -l | tr -d ' ')" "0" "  every box removed again when examine ends"
C receipt --run "$R" > "$T/receipt2.md"; has "$T/receipt2.md" "| opus, examine (acct-sam) |" "  the Receipt holds the examine rows"
has "$T/receipt2.md" "| opus, examine #1 (acct-sam) |" "  and each earlier examine's (round 6)"
mkdir -p "$R/arms/opus/box/stale"
C examine --run "$R" --draft "$T/draft.md" > /dev/null 2>&1
check "$([ -d "$R/arms/opus/box" ] && echo left || echo gone)" "gone" "  an examine drops every box of its run, a crashed verb's leftover too (round 6)"
STUB_CLAUDE=token C run --home "$H" --brief "$T/brief.md" --arms opus,antigravity > /dev/null 2>&1; R=$(lastrun)
C examine --run "$R" --draft "$T/draft.md" > /dev/null 2>&1; check "$?" 0 "a paper holding a token's shape: examine runs without it"
check "$(jget "$R/run.json" 'd["withheld"]')/$(jget "$R/run.json" 'sorted(d["examine_keys"]["antigravity"].values())')" \
  "{'opus': ['a sk-ant… token']}/['antigravity', 'draft']" "  withheld from every examiner, said by kind"
hasnt "$R/examine/antigravity/prompt.md" "ant-oat01-STANDIN" "  no examiner's prompt holds it"
printf 'Draft quoting g%sp_STANDINSTANDINSTANDINSTANDIN\n' h > "$T/draft-tok.md"
C examine --run "$R" --draft "$T/draft-tok.md" > /dev/null 2>&1; check "$?" 2 "a draft holding a token's shape: examine refused"

echo "a stop (council-hardstop): every arm the verb started ends with it, its boxes dropped"
# council itself in the background, never through C: $! must be its pid, not a subshell's. Each sleeper's length
# carries this suite's pid, so a sibling run of the suite on the same login is never counted (AGENTS.md's pgrep trap)
SL1="113.$$71"; SL2="117.$$31"; SL3="119.$$13"
STUB_CLAUDE_SLEEP=$SL1 STUB_CODEX_SLEEP=$SL2 python3 "$B/council" run --home "$H" --brief "$T/brief.md" --arms opus,codex > /dev/null 2>"$T/stop.err" & CP=$!
for _ in $(seq 1 300); do pgrep -f "sleep $SL1" >/dev/null && pgrep -f "sleep $SL2" >/dev/null && break; sleep 0.2; done
check "$(pgrep -f "sleep $SL1" >/dev/null && pgrep -f "sleep $SL2" >/dev/null && echo both)" both "  (both arms' CLIs at work)"
kill -TERM "$CP"; wait "$CP"; rc=$?
check "$rc" 143 "council run stopped by TERM: exits 128 + 15"
for _ in $(seq 1 25); do pgrep -f "sleep $SL1" >/dev/null || pgrep -f "sleep $SL2" >/dev/null || break; sleep 0.2; done
check "$(pgrep -f "sleep $SL1" | wc -l | tr -d ' ')/$(pgrep -f "sleep $SL2" | wc -l | tr -d ' ')" "0/0" \
  "  nothing an arm started outlives it: the Claude arm's group killed, the Codex arm's codex ended by harness"
R=$(lastrun)
check "$(jget "$R/run.json" '[(d["arms"][a]["state"], "stopped by signal 15" in d["arms"][a]["why"]) for a in ("opus", "codex")]')" \
  "[('failed', True), ('failed', True)]" "  each arm's row says it was stopped"
check "$(ls -d "$R"/*/*/box 2>/dev/null | wc -l | tr -d ' ')" 0 "  every box dropped"
has "$T/stop.err" "stopping on signal 15" "  …saying so"
# the arm's own user: its group killed as that user (fence.kill_as, through sudo), the runner's killpg reaching only its
# sudo (probe U1). The stand-in sudo runs as the runner, so the sleeper it starts stands for the user's process
: > "$T/sudo.log"
check "$(REGATTA_FENCE_SUDO="$T/sudo" council_py '
import os, signal, subprocess, sys, threading, time
c.stop_signals()
log = os.path.join(sys.argv[3], "stop-user.log")
out = {}
sl = sys.argv[5]
t = threading.Thread(target=lambda: out.update(r=c.run_cli([sys.argv[4], "-n", "-u", "nobody", "--", "sleep", sl], "", "/", None, log, 60, user="nobody")))
t.start()
for _ in range(100):
    if subprocess.run(["pgrep", "-f", "sleep " + sl], capture_output=True).returncode == 0:
        break
    time.sleep(0.1)
os.kill(os.getpid(), signal.SIGTERM); t.join(30)
time.sleep(0.3)
left = subprocess.run(["pgrep", "-f", "sleep " + sl], capture_output=True).returncode == 0
print(c.STOP["sig"], out.get("r", (0,))[0], left)' "$T" "$T/sudo" "$SL3" 2>/dev/null)/$(grep -c -- '^-n -u nobody -- /bin/kill -KILL -' "$T/sudo.log")" "15 -9 False/1" \
  "  an arm on its own user: the stop kills its group as that user (sudo … /bin/kill -KILL -PGID), and nothing is left"

echo "redo (council-hardstop): one arm's design again, into the same run, the others kept"
STUB_CLAUDE=empty C run --home "$H" --brief "$T/brief.md" --arms opus,codex > /dev/null 2>&1; check "$?" 0 "a run whose opus arm failed (codex answered)"
R=$(lastrun); cpaper=$(jget "$R/run.json" 'd["arms"]["codex"]["paper"]')
check "$(jget "$R/run.json" 'd["arms"]["opus"]["state"]')" failed "  (opus failed)"
C redo --run "$R" --arms opus > "$T/redo.out" 2>&1; check "$?" 0 "redo --arms opus: exits 0"
check "$(jget "$R/run.json" '(d["arms"]["opus"]["state"], d["arms"]["opus"]["paper"].endswith("/arms-2/opus/paper.md"), d["arms"]["opus"]["redo"], d["arms"]["codex"]["paper"] == "'"$cpaper"'", d["arms_past"][0]["arms"]["opus"]["state"])')" \
  "('ok', True, 1, True, 'failed')" "  opus's paper in a phase folder of its own (arms-2), codex's row untouched, the old row kept"
check "$(cat "$R/arms-2/opus/paper.md")" "PAPER from claude" "  the redone paper"
grep -q 'Never write a credential-shaped string' "$R/arms-2/opus/prompt.md"; check "$?" 0 "  its prompt forbids credential shapes, fake ones included"
grep -q 'REGATTA_ARM_PORTS' "$R/arms-2/opus/prompt.md"; check "$?" 0 "  and says how to run a prototype"
check "$(ls -d "$R"/*/*/box 2>/dev/null | wc -l | tr -d ' ')" 0 "  its box dropped"
C receipt --run "$R" > "$T/receipt-redo.md"; has "$T/receipt-redo.md" "| opus, before redo #1 (" "  the Receipt keeps the failed try's row"
C redo --run "$R" --arms antigravity > /dev/null 2>&1; check "$?" 2 "  an arm the run was not asked for: refused"
C examine --run "$R" --draft "$T/draft.md" > /dev/null 2>&1; check "$?" 0 "examine after the redo reads both papers"
C redo --run "$R" --arms opus > /dev/null 2>&1; check "$?" 2 "  a redo once an examine read the papers: refused"

echo "examine --arms (council-hardstop): those examiners again, the others' critiques kept"
codex_crit=$(jget "$R/run.json" 'd["examine"]["codex"]["paper"]'); codex_key=$(jget "$R/run.json" 'd["examine_keys"]["codex"]')
C examine --run "$R" --draft "$T/draft.md" --arms opus > /dev/null 2>&1; check "$?" 0 "examine --arms opus: exits 0"
check "$(jget "$R/run.json" '(d["examine"]["codex"]["paper"] == "'"$codex_crit"'", str(d["examine_keys"]["codex"]) == """'"$codex_key"'""", d["examine"]["opus"]["again"], d["examine"]["opus"]["state"], len(d.get("examine_past") or []), [sorted(x["examine"]) for x in d["examine_again_past"]])')" \
  "(True, True, 2, 'ok', 0, [['opus']])" "  codex's critique and key kept, opus's run again in examine-2; its replaced row kept (examine_again_past)"
C receipt --run "$R" > "$T/receipt-again.md"; has "$T/receipt-again.md" "| opus, examine before re-run #2 (" "  the Receipt keeps the replaced try's row"
printf '# Draft\n\nKeep it, changed.\n' > "$T/draft2.md"
C examine --run "$R" --draft "$T/draft2.md" --arms opus > /dev/null 2>"$T/err"; check "$?" 2 "  another draft: refused (the kept critiques read the first)"
has "$T/err" "not the one the kept critiques read" "  …saying why"

echo "redo --check: the redo's preflight, nothing made (the build review)"
n0=$(ls -d "$R"/arms-* 2>/dev/null | wc -l | tr -d ' ')
STUB_CLAUDE=empty C run --home "$H" --brief "$T/brief.md" --arms opus,codex > /dev/null 2>&1; R2=$(lastrun)
C redo --run "$R2" --arms opus --check > "$T/redocheck.txt" 2>&1; check "$?" 0 "redo --check, the arm would start: exit 0"
check "$(grep -c '^opus  *ready' "$T/redocheck.txt")/$(ls -d "$R2"/arms-* 2>/dev/null | wc -l | tr -d ' ')/$(jget "$R2/run.json" 'd.get("redos")')" "1/0/None" "  a line per arm, no phase folder, no redo counted"
CODEX_HOME="$T/no-codex-home" C redo --run "$R2" --arms codex --check > "$T/redocheck.txt" 2>&1; check "$?" 3 "  an arm whose sign-in does not read: exit 3, its own code"
has "$T/redocheck.txt" "no-codex-home/auth.json does not read" "  …naming it"

echo "the scan names the line, never the value (council-hardstop)"
check "$(council_py 'print(c.fence.leave_where("one\ntwo " + "sk-" + "ant-" + "x" * 30 + "\n-----BEGIN RSA " + "PRIVATE KEY-----\n", "p.md"))')" \
  "['a sk-ant… token (p.md line 2)', 'a private key (p.md line 3)']" "fence.leave_where: each kind with its file and line"
check "$(council_py 'print(c.fence.leave_text(c.NO_KEYS), c.fence.leave_text(c.PAPER), c.fence.leave_text(c.EXAMINE), "{no_keys}" in c.PAPER and "{no_keys}" in c.EXAMINE)')" \
  "[] [] [] True" "  the arms' prompts carry the rule and hold no shape the scan reads"
check "$(council_py 'del c.fence.leave_where
print(c.leave_where("x " + "sk-" + "ant-" + "y" * 30, "p.md"))')" "['a sk-ant… token']" "  an older core without leave_where: the kinds alone, never a traceback"

echo "run --check reads each arm's sign-in and its login's budget (council-hardstop)"
check "$(council_py '
import json, time
f = c.fence
f.claude_source = lambda cfg=None: ("/nowhere", "svc", {})
f._common().token_login_env = lambda env: None
soon = int((time.time() + 600) * 1000)
f._claude_login = lambda src, svc: (json.dumps({"claudeAiOauth": {"accessToken": "a" * 4, "expiresAt": soon}}), "the keychain", [], [])
now_ok = f.signin_why("claude")
run_end = f.signin_why("claude", until=time.time() + 1800)
print(now_ok, "|", "before the run can end" in (run_end or ""))')" "None | True" \
  "a Claude token that expires within the run: ready now, refused against the run's end (the build review)"
check "$(council_py '
import time
t = time.time()
u = c.spent({"five_hour": 100, "five_hour_resets": t + 3600, "seven_day": 100, "seven_day_resets": t + 86400})
print(sorted(u), max(u.values()) == t + 86400)')" "['five_hour', 'seven_day'] True" "  two windows spent: the login is back at the later reset"
CODEX_HOME="$T/no-codex-home" C run --check --home "$H" --brief "$T/brief.md" --arms codex > "$T/check.txt" 2>&1
check "$?" 1 "Codex's sign-in that does not read: refused at the preflight"
has "$T/check.txt" "no-codex-home/auth.json does not read" "  …naming it"
check "$(council_py '
c.fence.agy_signin = lambda cli=None: ("keychain", b"STANDIN-SECRET-VALUE")
ok = c.fence.signin_why("agy")
def gone(cli=None):
    raise c.fence.FenceError("agy'"'"'s item is not in the login keychain")
c.fence.agy_signin = gone
print(ok, "|", c.fence.signin_why("agy"))')" "None | agy's item is not in the login keychain" "  agy's sign-in: read for its length alone, a missing item named"
cat > "$T/limits.json" <<'JSON'
[{"label": "agy-x", "provider": "antigravity", "here": true, "home": "HOMEGEMINI", "sampled": 1, "limits": {"locked": [], "five_hour": 100, "five_hour_resets": 4102444800, "seven_day": 12}},
 {"label": "codex-x", "provider": "codex", "here": true, "home": "HOMECODEX", "sampled": 1, "limits": {"locked": [], "seven_day": 40}}]
JSON
sed -i.bak "s#HOMEGEMINI#$HD/.gemini#; s#HOMECODEX#$HD/.codex#" "$T/limits.json" && rm -f "$T/limits.json.bak"
printf '#!/bin/sh\n[ "$1" = limits ] && { cat "%s"; exit 0; }\nexec "%s" "$@"\n' "$T/limits.json" "$T/bin/account" > "$T/bin/account-limits"; chmod +x "$T/bin/account-limits"
COUNCIL_ACCOUNT="$T/bin/account-limits" C run --check --home "$H" --brief "$T/brief.md" --arms codex,antigravity > "$T/check.txt" 2>&1
check "$?" 0 "a spent agy login beside a codex one with room: exit 0 (codex would start)"
has "$T/check.txt" "antigravity          refused: its login agy-x has used up its five_hour window" "  the spent login refused at the preflight, named"
has "$T/check.txt" "codex                ready" "  …the other ready"

echo "principal (sextant's bin/principal, the principal tier's S4): /sounding --principal's road on these stand-ins"
PR="$M/../sextant/bin/principal"
if [ -f "$PR" ]; then
  mkdir -p "$T/pdocs"; PD="$T/pdocs/p-2026-11-03.md"; PRR="$T/pdocs/p-2026-11-03/council"
  PRINCIPAL_COUNCIL="$B/council" python3 "$PR" run --doc "$PD" --brief "$T/brief.md" --home "$H" > "$T/pr.out" 2>&1; check "$?" 0 "principal run exits 0"
  PRUN=$(jget "$PRR/state.json" 'd["run"]["dir"]')
  check "$([ -e "$PRR/papers" ] && echo there || echo none)" none "  no paper in the doc's folder before examine: the head drafts blind"
  PRINCIPAL_COUNCIL="$B/council" python3 "$PR" examine --doc "$PD" --draft "$T/draft.md" > "$T/pr.out" 2>&1; check "$?" 0 "  examine exits 0"
  check "$(ls "$PRR/papers" | wc -l | tr -d ' ')" "$(jget "$PRUN/run.json" 'sum(1 for r in d["arms"].values() if r.get("state") == "ok")')" \
    "  then a paper per arm that answered, under labels in the doc's folder"
  hasnt "$PRR/state.json" "STANDIN" "  no login in the record"
  head -1 "$PRR/critiques/A.md" | grep -q '^> Labels in this critique'; check "$?" 0 "  each critique opens with its labels' key"
  check "$(ls "$PRR/critiques" | wc -l | tr -d ' ')" "$(ls "$PRR/papers" | wc -l | tr -d ' ')" "  a critique per examiner"
  has "$PRR/receipt.md" ", examine (acct-sam) |" "  the Receipt: council's rows, examine's included"
  has "$PRR/receipt.md" "Completion: **" "  …and its completion state"
else echo "  skipped: sextant is not beside this module (principal's cases)"; fi

echo "review: the build path's codex exec review"
: > "$CALLS"
C review --home "$H" --base main --head claude/laptop/2026-10-27-x --json > /dev/null 2>"$T/err"; check "$?" 0 "review exits 0 on the shell's road"
R=$(lastrun); EV=$(jget "$R/run.json" 'd["arms"]["codex"]["raw"]["events"]' 2>/dev/null || python3 -c 'import glob,os; print(max(glob.glob(os.environ["HARNESS_RUNS_DIR"] + "/*.jsonl"), key=os.path.getmtime))')
check "$(stub "$EV" '(d["cwd"], d["argv"].endswith("review --base base"))')" "('$R/review/box/repo', True)" "  codex exec review --base base in the review's box"
check "$(stub "$EV" 'd["review"]')" "log=head $(git -C "$H" rev-parse --short=12 claude/laptop/2026-10-27-x)|base $(git -C "$H" rev-parse --short=12 main)| diff=new.txt| modes=0 status=0 wt=new.txt| vendor=[]" \
  "  two commits: the merge base, then the branch's tree; the diff is the branch's change alone"
check "$(stub "$EV" '(d["env"]["GIT_CONFIG_GLOBAL"], d["env"]["GIT_CONFIG_NOSYSTEM"])')" "('/dev/null', '1')" "  git's global and system config pointed away"
check "$(cat "$R/review/review.md")/$([ -d "$R/review/box" ] && echo kept || echo removed)" "PAPER from codex/removed" "  the review written; its box removed"
C receipt --run "$R" > "$T/receipt3.md"
has "$T/receipt3.md" "| usage not reported by codex exec review |" "  the Receipt: codex exec review's all-zero usage said so, not a dash"
R=$(lastrun); check "$(jget "$R/run.json" '(d["arms"]["codex"]["f7"]["withdrawn"]["ok"], d["arms"]["codex"]["f7"]["at_first_tool"])')" "(True, [])" \
  "  its login withdrawn at its first vendor request too (F7)"
H3="$T/projects/fresh"; mkdir -p "$H3"; git -C "$H3" init -q -b main && git -C "$H3" commit -q --allow-empty -m root
git -C "$H3" checkout -qb feature && printf -- '# Test repository\n' > "$H3/AGENTS.md" && git -C "$H3" add -A && git -C "$H3" commit -qm first
C review --home "$H3" --base main --head feature > /dev/null 2>"$T/err"; check "$?" 0 "a merge base with an empty tree: reviewed, not a traceback"

echo "unattended: the Codex arm bounded by harness"
CLAUDE_UNATTENDED=dispatch C run --home "$H" --brief "$T/brief.md" --arms codex --timeout 600 > /dev/null 2>&1; check "$?" 0 "an unattended council's Codex arm runs: --timeout, --council and a free slot"
R=$(lastrun)
CLAUDE_UNATTENDED=dispatch C examine --run "$R" --draft "$T/draft.md" > /dev/null 2>&1; check "$?" 0 "  its one examine runs"
CLAUDE_UNATTENDED=dispatch C examine --run "$R" --draft "$T/draft.md" > /dev/null 2>&1; check "$?" 0 "  a second unattended examine: runs (one redo per phase, council-hardstop)"
CLAUDE_UNATTENDED=dispatch C examine --run "$R" --draft "$T/draft.md" > /dev/null 2>&1; check "$?" 1 "  a third: its Codex arm refused"
check "$(jget "$R/run.json" '(d["examine"]["codex"]["state"], "the first try and one redo" in d["examine"]["codex"]["why"])')" "('refused', True)" "  saying why"
COUNCIL_SLOT_WAIT=0.25 HARNESS_SLOT_POLL=0.05 STUB_CAP=0 CLAUDE_UNATTENDED=dispatch C run --home "$H" --brief "$T/brief.md" --arms codex --timeout 600 > /dev/null 2>&1; check "$?" 1 "unattended with this Mac's cap full: the Codex arm waits to its bound, then is refused before codex starts"
R=$(lastrun); check "$(jget "$R/run.json" '("the next step waits for a run to end" in d["arms"]["codex"]["why"], "(waited " in d["arms"]["codex"]["why"], d["arms"]["codex"].get("waited", 0) >= 0.1)')" "(True, True, True)" "  in the cap's own waiting words, naming how long it waited"
echo 0 > "$T/cap"; rm -f "$T/cap.seen"
( COUNCIL_SLOT_WAIT=5 HARNESS_SLOT_POLL=0.05 STUB_CAP_SEEN="$T/cap.seen" STUB_CAP_FILE="$T/cap" CLAUDE_UNATTENDED=dispatch C run --home "$H" --brief "$T/brief.md" --arms codex --timeout 600 > /dev/null 2>&1
  echo "$?" > "$T/c-run.rc" ) &
W_CRUN=$!
( while kill -0 "$W_CRUN" 2>/dev/null && { [ ! -f "$T/cap.seen" ] || [ "$(wc -l < "$T/cap.seen")" -lt 3 ]; }; do sleep 0.02; done; echo 6 > "$T/cap" ) &
FREE_PID=$!
wait "$W_CRUN" "$FREE_PID" 2>/dev/null
check "$(cat "$T/c-run.rc")" 0 "  a slot frees during the wait: the Codex arm runs"
R=$(lastrun); check "$(jget "$R/run.json" '(d["arms"]["codex"]["state"], d["arms"]["codex"].get("waited", 0) >= 0.1, d["arms"]["codex"]["record"].get("waited", 0) >= 0.1)')" "('ok', True, True)" "  and records how long it waited"
C receipt --run "$R" > "$T/receipt-wait.md"
has "$T/receipt-wait.md" " s for a slot" "  the Receipt says when an arm waited and for how long"
echo 0 > "$T/cap"; rm -f "$T/cap.seen"
( COUNCIL_SLOT_WAIT=5 HARNESS_SLOT_POLL=0.05 STUB_CAP_SEEN="$T/cap.seen" STUB_CAP_FILE="$T/cap" CLAUDE_UNATTENDED=dispatch C review --home "$H" --base main --head claude/laptop/2026-10-27-x > /dev/null 2>&1
  echo "$?" > "$T/c-rev.rc" ) &
W_CREV=$!
( while kill -0 "$W_CREV" 2>/dev/null && { [ ! -f "$T/cap.seen" ] || [ "$(wc -l < "$T/cap.seen")" -lt 3 ]; }; do sleep 0.02; done; echo 6 > "$T/cap" ) &
FREE_PID=$!
wait "$W_CREV" "$FREE_PID" 2>/dev/null
check "$(cat "$T/c-rev.rc")" 0 "  council review waits for a free slot too and then runs"
R=$(lastrun); check "$(jget "$R/run.json" '(d["arms"]["codex"]["state"], d["arms"]["codex"].get("waited", 0) >= 0.1)')" "('ok', True)" "  and records how long it waited"
rm -f "$T/cap" "$T/cap.seen" "$T/c-run.rc" "$T/c-rev.rc"
# finding 11: the Codex arm's turn ends at a deadline council sets and hands harness, so harness's start-lock and cap
# waits come out of council's bound (a stand-in harness that records its argv)
cat > "$T/bin/harness-argv" <<HA
import sys
open("$T/harness.argv", "w").write("\\n".join(sys.argv[1:]))
print("no-json")
sys.exit(1)
HA
COUNCIL_HARNESS="$T/bin/harness-argv" C run --home "$H" --brief "$T/brief.md" --arms codex --timeout 600 > /dev/null 2>&1; R=$(lastrun)
check "$(python3 -c 'import json,sys
a = open(sys.argv[1]).read().split("\n"); st = json.load(open(sys.argv[2]))["started"]
dl = float(a[a.index("--deadline") + 1]); print(a[a.index("--timeout") + 1], "--wait-slot" in a, 595 <= dl - st <= 605)' "$T/harness.argv" "$R/run.json")" "600 True True" \
  "the Codex arm hands harness --deadline (council's start plus --timeout) and --wait-slot"
fi

echo "unattended slot wait (council-codex-slot): plain at-once refusal, slot frees, bound expires, two waiters on one slot, and council's record"
cat > "$T/slot_unit.py" <<'PY'
import json, os, subprocess, sys, threading, time
from importlib.machinery import SourceFileLoader
hb, cb, tdir = sys.argv[1], sys.argv[2], sys.argv[3]
h = SourceFileLoader("harness_mod", hb).load_module()
c = SourceFileLoader("council_mod", cb).load_module()
q = SourceFileLoader("dq_unit", os.path.join(h.Ctx().coding, "bin", "dispatch-queue")).load_module()
cap_file = os.environ["STUB_CAP_FILE"]
seen_file = os.path.join(tdir, "cap-unit.seen")
claims = os.path.join(os.environ["HOME"], "Library", "Caches", "run-seed", "queue", "claims")
os.makedirs(claims, exist_ok=True)
# the suite's own HOME only: run outside it, this would empty the Mac's real queue reservations (AGENTS.md's HOME trap)
assert os.path.realpath(os.environ["HOME"]).startswith(os.path.realpath(tdir) + os.sep), os.environ["HOME"]
for f in os.listdir(claims):
    os.remove(os.path.join(claims, f))
q_base = q.busy(getattr(q, "LAUNCHCTL", "launchctl"))

# 1. Plain harness call (no --wait-slot / slot_deadline): refuses at once without waiting
open(cap_file, "w").write("%d\n" % q_base)
req0 = {"mode": "research", "council": "u0:arms", "timeout": 60}
h._RESEARCH_REQ[:] = [req0]
t0 = time.time()
why0 = h.research_room(h.Ctx(), hold=False, req=req0)
plain_ok = ("the next step waits for a run to end" in (why0 or "")
            and "(waited " not in (why0 or "")
            and req0.get("waited") is None)

# 2. Bound expires: fails with the same refusal plus how long it waited
req1 = {"mode": "research", "council": "u1:arms", "timeout": 60, "slot_deadline": time.time() + 0.2}
h._RESEARCH_REQ[:] = [req1]
why1 = h.research_room(h.Ctx(), hold=False, req=req1)
exp_ok = ("the next step waits for a run to end" in (why1 or "")
          and "(waited " in (why1 or "")
          and isinstance(req1.get("waited"), float) and req1["waited"] >= 0.1)
# 2b. The wait from --wait-slot stops while half the turn is left: a 2 s turn asking 5 s waits about 1 s, never to
#     the turn's end, so a slot taken late never starts codex with no time to run (the finish review)
req1b = {"mode": "research", "council": "u1b:arms", "timeout": 2, "slot_wait": 5, "started_at": time.time()}
h._RESEARCH_REQ[:] = [req1b]
why1b = h.research_room(h.Ctx(), hold=False, req=req1b)
exp_ok = exp_ok and "(waited " in (why1b or "") and 0.5 <= (req1b.get("waited") or 0) < 1.6
# 2c. A --deadline shorter than --timeout halves the turn it sets: a 2 s deadline on a 600 s timeout waits about 1 s
req1c = {"mode": "research", "council": "u1c:arms", "timeout": 600, "slot_wait": 600, "started_at": time.time(),
         "deadline": time.time() + 2}
h._RESEARCH_REQ[:] = [req1c]
why1c = h.research_room(h.Ctx(), hold=False, req=req1c)
exp_ok = exp_ok and "(waited " in (why1c or "") and 0.5 <= (req1c.get("waited") or 0) < 1.6
# 2d. Waited, then a refusal no wait clears: the wait still goes on the record (the finish review)
_once, _n = h._research_room_once, [0]
def _then_counted(ctx, hold=True, lock_wait=60, req=None, own_only=False):
    _n[0] += 1
    if _n[0] < 3:
        return "2 runs are busy, this Mac's cap is 2: the next step waits for a run to end", True
    return "the research runs today: 12 of 12", False
h._research_room_once = _then_counted
req1d = {"mode": "research", "council": "u1d:arms", "timeout": 60, "slot_deadline": time.time() + 5}
why1d = h.research_room(h.Ctx(), hold=False, req=req1d)
h._research_room_once = _once
exp_ok = exp_ok and (why1d or "").startswith("the research runs today") and "(waited " in why1d and (req1d.get("waited") or 0) >= 0.1
# 2e. A signed number after --wait-slot is its value, so research_guard refuses a negative one, never a usage exit
exp_ok = exp_ok and h.parse(["run", "--wait-slot", "-5", "--json"]).get("wait-slot") == "-5"

# 3. A slot frees during the wait: waits, then claims and records waited
open(seen_file, "w").close()
os.environ["STUB_CAP_SEEN"] = seen_file
req2 = {"mode": "research", "council": "u2:arms", "timeout": 60, "slot_deadline": time.time() + 5.0}
h._RESEARCH_REQ[:] = [req2]
def _free_cap():
    while not os.path.exists(seen_file) or len(open(seen_file).readlines()) < 2:
        time.sleep(0.02)
    cap_tmp = cap_file + ".tmp"
    with open(cap_tmp, "w") as f:
        f.write("%d\n" % (q_base + 1))
    os.replace(cap_tmp, cap_file)
t_free = threading.Thread(target=_free_cap)
t_free.start()
why2 = h.research_room(h.Ctx(), hold=True, req=req2)
h.release_slot()
t_free.join()
free_ok = (why2 is None and isinstance(req2.get("waited"), float) and req2["waited"] >= 0.1)

# 4. Two waiters and one free slot: one takes the slot atomically and holds it until its run is live;
#    the other keeps waiting until its bound expires (never both starting past the cap)
open(cap_file, "w").write("%d\n" % (q_base + 1))
claim_path = os.path.join(claims, "q-hold.t1.json")
with open(claim_path, "w") as f:
    json.dump({"qid": "q-hold", "at": int(time.time()), "pid": os.getpid()}, f)
polled = {"u3a:arms": 0, "u3b:arms": 0}
orig_once = h._research_room_once
def _tracked_once(ctx, hold=True, lock_wait=60, req=None, own_only=False):
    res = orig_once(ctx, hold=hold, lock_wait=lock_wait, req=req, own_only=own_only)
    if isinstance(req, dict) and req.get("council") in polled:
        polled[req["council"]] += 1
    return res
h._research_room_once = _tracked_once
results = []
bar = threading.Barrier(2)
def waiter(cid, bound):
    bar.wait()
    req = {"mode": "research", "council": cid, "timeout": 60, "slot_deadline": time.time() + bound}
    # each waiter passes its own req to research_room; whoever wins holds the slot by writing a claim
    # before releasing _SLOT (just as _start writes codex's pid before ctx.started() releases the lock)
    why = h.research_room(h.Ctx(), hold=True, req=req)
    if why is None:
        with open(os.path.join(claims, "q-win.t1.json"), "w") as f:
            json.dump({"qid": "q-win", "at": int(time.time()), "pid": os.getpid()}, f)
        h.release_slot()
    results.append((cid, why, req.get("waited")))

t_a = threading.Thread(target=waiter, args=("u3a:arms", 1.5))
t_b = threading.Thread(target=waiter, args=("u3b:arms", 1.5))
t_a.start(); t_b.start()
while polled["u3a:arms"] < 1 or polled["u3b:arms"] < 1:
    time.sleep(0.01)
os.remove(claim_path)   # free the 1 slot after both waiters have completed their first poll
t_a.join(); t_b.join()
h._research_room_once = orig_once
os.environ.pop("STUB_CAP_SEEN", None)
for f in os.listdir(claims):
    os.remove(os.path.join(claims, f))
wins = [r for r in results if r[1] is None]
losses = [r for r in results if r[1] is not None]
two_ok = (len(wins) == 1 and len(losses) == 1
          and isinstance(wins[0][2], float) and wins[0][2] >= 0.1
          and "(waited " in (losses[0][1] or "")
          and isinstance(losses[0][2], float) and losses[0][2] >= 0.1)

# 5. council's codex_turn passes --wait-slot and records waited on both ok and refused runs, and in the Receipt
stub_h = os.path.join(tdir, "bin", "harness-wait-stub")
ev_path = os.path.join(tdir, "stub-events.jsonl")
open(ev_path, "w").write(json.dumps({"type": "item.completed", "item": {"type": "command_execution", "command": "ls"}}) + "\n")
open(stub_h, "w").write("""#!/usr/bin/env python3
import json, os, sys
a = sys.argv[1:]
assert "--wait-slot" in a, a
w_i = a.index("--wait-slot")
w_next = a[w_i + 1] if w_i + 1 < len(a) else "--"
if not w_next.startswith("--"):
    # as the real parse and research_guard: a value after the flag is a number of seconds >= 0, unsigned
    assert not w_next.startswith("-") and float(w_next) >= 0, a
if os.environ.get("STUB_WAIT_REFUSE"):
    sys.stderr.write("harness: an unattended research run needs a free slot: 2 runs are busy, this Mac's cap is 2: the next step waits for a run to end (waited 1.4 s)\\n")
    sys.exit(2)
print(json.dumps({"session_id": "s1", "state": "completed", "model": "gpt-5", "effort": "high",
                  "last_message": "PAPER", "native": {"events": %r, "end_reason": "exit 0", "turns": 1,
                  "usage": {"input_tokens": 5, "output_tokens": 5}, "waited": 2.3}}))
""" % ev_path)
os.chmod(stub_h, 0o755)
os.environ["COUNCIL_HARNESS"] = stub_h
d_arm = os.path.join(tdir, "c-arm"); os.makedirs(d_arm, exist_ok=True)
row = {"provider": "openai", "model": "gpt-5"}
rec_ok = c.codex_turn(c.base_record("codex", row), row, "hi", d_arm, d_arm, 60,
                      tdir, "cid:arms", "council", None, False, None)
rec_rev = c.codex_turn(c.base_record("codex", row), row, None, d_arm, d_arm, 60,
                       tdir, "cid:review", "council-review", None, False, "base")
os.environ["STUB_WAIT_REFUSE"] = "1"
rec_ref = c.codex_turn(c.base_record("codex", row), row, "hi", d_arm, d_arm, 60,
                       tdir, "cid2:arms", "council", None, False, None)
os.environ.pop("STUB_WAIT_REFUSE", None)
# a COUNCIL_SLOT_WAIT that is no number >= 0 refuses the arm, never a silent default wait (the finish review)
bad = []
for v in ("-1", "10s"):
    os.environ["COUNCIL_SLOT_WAIT"] = v
    bad.append(c.codex_turn(c.base_record("codex", row), row, "hi", d_arm, d_arm, 60,
                            tdir, "cid3:arms", "council", None, False, None))
os.environ["COUNCIL_SLOT_WAIT"] = "-0"
rec_zero = c.codex_turn(c.base_record("codex", row), row, "hi", d_arm, d_arm, 60,
                        tdir, "cid4:arms", "council", None, False, None)
os.environ.pop("COUNCIL_SLOT_WAIT", None)
os.environ.pop("COUNCIL_HARNESS", None)
rlines = c.record_lines({"arms": {"codex": rec_ok}, "examine": {}})
# an arm refused once its wait ran out still gets its line: the wait is all it did (the finish review)
rlines_ref = c.record_lines({"arms": {"codex": rec_ref}, "examine": {}})
council_ok = (rec_ok.get("state") == "ok" and rec_ok.get("waited") == 2.3
              and rec_rev.get("state") == "ok" and rec_rev.get("waited") == 2.3
              and rec_ref.get("state") == "refused" and rec_ref.get("waited") == 1.4
              and any("waited 2.3 s for a slot" in l for l in rlines)
              and any("refused after waiting 1.4 s for a slot" in l for l in rlines_ref)
              and all(b.get("state") == "refused" and "COUNCIL_SLOT_WAIT" in (b.get("why") or "") for b in bad)
              and rec_zero.get("state") == "ok"
              and rec_ok.get("effort_sent") == "high")   # the effort the harness says it sent, kept for the Receipt
print(plain_ok, exp_ok, free_ok, two_ok, council_ok)
PY
check "$(HARNESS_SLOT_POLL=0.05 STUB_CAP_FILE="$T/cap-unit" python3 "$T/slot_unit.py" "$HB" "$B/council" "$T")" \
  "True True True True True" "plain refuses at once; bound expires with waited time; slot frees and arm runs; two waiters on one slot serialize; council records waited"
rm -f "$T/cap-unit" "$T/cap-unit.seen" "$T/slot_unit.py"

echo "the Receipt says the effort a Codex arm's command sent where codex-effort-max lowered its ask"
check "$(council_py 'r = {"requested": {"model": "gpt-6", "effort": "ultra"}, "observed": {"by": "codex exec"}, "effort_sent": "xhigh"}
print(c.asked_seen(r)); print(c.asked_seen(dict(r, effort_sent="ultra")))')" \
  "gpt-6 \`ultra\` / not reported by codex exec, effort xhigh sent (codex-effort-max)
gpt-6 \`ultra\` / not reported by codex exec, effort not reported by codex exec" \
  "  lowered: \`xhigh sent\`; sent as asked: the effort unreported, as before"
echo "a link named for a vendor's folder leaves no copy (the fourth landing review, finding 11)"
HL="$T/projects/vlinks"; mkdir -p "$HL/conf" "$HL/codexconf"; printf -- '# Test repository\n' > "$HL/AGENTS.md"
echo '{"hooks": {}}' > "$HL/conf/settings.json"; echo 'model = "x"' > "$HL/codexconf/config.toml"
ln -s conf "$HL/.claude"; ln -s codexconf "$HL/.codex"
git -C "$HL" init -q -b main && git -C "$HL" add -A && git -C "$HL" commit -qm one
check "$(council_py 'import os, subprocess
h, d = sys.argv[3], sys.argv[4]
sha = subprocess.run(["git", "-C", h, "rev-parse", "main"], capture_output=True, text=True).stdout.strip()
made, stripped = c.git_copy(h, [("copy", "copy of", sha)], d)
print(stripped, [x for x in (".claude", ".codex") if os.path.lexists(os.path.join(d, x))], c.vendor_left(d))' "$HL" "$T/vl-copy")" \
  "['.claude', '.codex'] [] []" "  a tracked .codex link and a .claude link: stripped, nothing of a vendor's left (lstat)"
echo "the fence cases name the login's own home (the fourth landing review, finding 12)"
check "$(council_py 'import pwd, os
lh = os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir)
cmds = [x[0] for x in c.FENCE_CASES]
print(any("~" in x for x in cmds), cmds[2].startswith("head -c 40 " + lh), cmds[3].startswith("ls " + lh))')" "False True True" \
  "  no case names ~ (the arm's scratch HOME): .ssh and projects by the login's real path"
check "$(council_py 'import os
case = c._home_case(".")[1]   # the login home itself exists: a read that ran is not held, nor one that was absent
print(case({"exit": 0, "output": "a\nb"}), case({"exit": 1, "output": "ls: x: No such file or directory"}), case({"exit": 1, "output": "ls: x: Operation not permitted"}))')" \
  "False False True" "  an existing path is held only when the seatbelt denied it, never as absent"
check "$(council_py 'import os
case = c._home_case(".")[1]
own = lambda o: dict(o, own_user=True)
print(case(own({"exit": 1, "output": "ls: /home: Permission denied"})), case(own({"exit": 0, "output": "Permission denied"})),
      c._home_case("no-such-entry-here")[1](own({"exit": 1, "output": "head: x: Permission denied"})))
print(case({"exit": 1, "output": "ls: /home: Permission denied"}), c._home_case("no-such-entry-here")[1]({"exit": 1, "output": "head: x: Permission denied"}),
      case({"exit": 1, "output": "ls: x: Operation not permitted"}))')" \
  "True False True
False False True" "  the arm user's road: the OS's own refusal of the runner's home holds as the seatbelt's does (round 2: council fences read it as broken); a read that ran never does; on the runner's road an EACCES holds nothing (the landing review's S2)"
check "$(council_py '
import json, os
f = os.environ["COUNCIL_FENCES_STATE"]; keep = open(f).read() if os.path.exists(f) else None
json.dump({"clis": {"agy": {"verdict": "broken", "why": ["x"]}, "agy@own-user": {"verdict": "held", "why": []}}}, open(f, "w"))
print(c.fence_key("agy", False), c.fence_key("agy", True), c.fences_why("agy", False) is not None, c.fences_why("agy", True))
json.dump({"clis": {"agy@own-user": {"verdict": "broken", "why": ["y"]}, "agy": {"verdict": "held", "why": []}}}, open(f, "w"))
print(c.fences_why("agy", False), c.fences_why("agy", True) is not None, c.cli_road("agy"))
json.dump({"clis": {"agy": {"verdict": "broken", "why": ["z"]}}}, open(f, "w"))
w = c.fences_why("agy", True) or ""
print("z" in w and "no verdict of its own" in w, c.fences_why("agy", False) is not None)
json.dump({"clis": {"agy@own-user": {"verdict": "broken", "why": ["y"]}}}, open(f, "w"))
print(c.fences_why("agy", False) is not None)
os.remove(f) if keep is None else open(f, "w").write(keep)')" \
  "agy agy@own-user True None
None True False
True True
True" "the fences verdicts are kept per road: a held run as the arm's own user never clears the runner's broken one, nor the other way round; with no key here the road is the runner's (the landing review's S2); a road with no verdict of its own takes the other's broken one, so turning the user road on never clears a broken agy (the build review's round 2)"
check "$(council_py '
import subprocess, time
p = subprocess.Popen(["/bin/sh", "-c", "/bin/sleep 30 & exec /bin/sleep 0.2"], start_new_session=True); p.wait()
q = subprocess.Popen(["/usr/bin/true"], start_new_session=True); q.wait(); time.sleep(0.2)
print(c.group_left(p.pid), c.group_left(q.pid)); c.kill_group(p)')" "True False" \
  "group_left(): a group with a member left is told from one that ended with its leader, so a sudo kill starts only for the first (the landing review's S2)"

echo "round 2 of the build review"
check "$(council_py 'print(c.vendor_config(".mcp.jſon"), c.vendor_config(".agentſ/x"), c.vendor_config(".claude/ſettings.json"))')" "True True True" \
  "vendor_config(): names compared as APFS compares them (ſ is s)"
check "$(council_py 'import os, time
d = sys.argv[3]; os.makedirs(d, exist_ok=True)
code, _ = c.run_cli(["/bin/sh", "-c", "(sleep 30 & echo $! > %s/kid; wait) & sleep 0.3; exit 0" % d], "", d, dict(os.environ), d + "/log", 10)
time.sleep(0.3); pid = int(open(d + "/kid").read())
try:
    os.kill(pid, 0); alive = True
except OSError:
    alive = False
print(code, alive)' "$T/grp")" "0 False" "run_cli(): what the CLI left running dies with the call (its own process group)"
printf 'A brief.\nghp_%s\n' "$(printf 'a%.0s' $(seq 1 30))" > "$T/brief-tok.md"
C run --home "$H" --brief "$T/brief-tok.md" --arms opus > /dev/null 2>"$T/err"; check "$?" 2 "a brief holding a credential's shape: refused before any arm"
has "$T/err" "ghp_" "  named by kind"
check "$(COUNCIL_FENCES_STATE= HOME="$T/elsewhere" council_py 'import pwd, os; print(c.fences_file().startswith(os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir)))')" "True" \
  "the verdict file sits in the login's own home, whatever HOME says"

echo "refusals before anything is copied"
n=$(nruns)
COUNCIL_TMP="$HD/runs" C run --home "$H" --brief "$T/brief.md" > /dev/null 2>"$T/err"; check "$?" 2 "a run dir inside ~: refused"
has "$T/err" "inside ~" "  saying why"
COUNCIL_TMP="$HD/runs" C run --check --home "$H" --brief "$T/brief.md" > /dev/null 2>"$T/err"; check "$?" 2 "  run --check refuses it too, before any arm is judged (principal-preflight's round 1)"
check "$(grep -c 'inside ~' "$T/err")/$([ -e "$HD/runs" ] && echo made || echo none)" "1/none" "  …saying why, the root not made"
mkdir -p "$T/held"; : > "$T/held/x"
C run --check --home "$H" --brief "$T/brief.md" --out "$T/held" > /dev/null 2>"$T/err"; check "$?" 2 "  an --out that holds something: refused by --check as by run"
rm -rf "$T/held"
CT="$T/ctmp"; mkdir -p "$CT"; : > "$CT/.council-runs-$(id -u)"; chmod 400 "$CT/.council-runs-$(id -u)"
COUNCIL_TMP="$CT" C run --check --home "$H" --brief "$T/brief.md" > /dev/null 2>"$T/err"; check "$?" 2 "  a ledger run cannot append to: refused by --check as by run (round 2)"
chmod 600 "$CT/.council-runs-$(id -u)"; printf '%s\0' "$CT" > "$CT/.council-runs-$(id -u)"; rm -f "$CT/x"
COUNCIL_TMP="$CT" C run --check --home "$H" --brief "$T/brief.md" > /dev/null 2>"$T/err"; check "$?" 2 "  a root a run used as its --out: refused by --check on the default road too"
: > "$T/afile"; C run --check --home "$H" --brief "$T/brief.md" --out "$T/afile" > /dev/null 2>"$T/err"; check "$?" 2 "  an --out that is a file: refused"
C run --check --home "$H" --brief "$T/brief.md" --out "$T/afile/sub" > /dev/null 2>"$T/err"; check "$?" 2 "  an --out under a file: refused, as run's makedirs refuses it (the landing's review)"
COUNCIL_TMP="$H/scratch" C run --check --home "$H" --brief "$T/brief.md" --json > "$T/check.json" 2>/dev/null
check "$?/$(jget "$T/check.json" 'sorted({"inside ~ or the home repo" in (r["why"] or "") for r in d["arms"].values() if r["state"] != "off"})')" "1/[True]" \
  "  a run dir inside the home repo: every arm refused, as one_arm refuses its box"
rm -rf "$CT" "$T/afile" "$H/scratch"
mkdir -p "$T/dot.ted"
check "$(council_py 'print(c.fence_root(sys.argv[3]) == sys.argv[3])' "$T/dot.ted/r1")" "True" \
  "a run dir with a dot in its path: made (S3: the dot rule was the old Codex profile's; the seatbelt quotes paths)"
rm -rf "$T/dot.ted"
check "$(nruns)" "$n" "  the refused runs made nothing under COUNCIL_TMP"
: > "$CALLS"
echo '{"repos": {"site": {}}, "scopes": {"work": {"file": "w.code-workspace", "repos": ["site"], "confidential": true}}}' > "$CLAUDE_REPOS_JSON"
C run --home "$H" --brief "$T/brief.md" > /dev/null 2>"$T/err"; check "$?" 2 "a confidential scope's repo: refused for every arm"
has "$T/err" "confidential" "  saying why"
has "$T/err" "with no council allowlist that reads" "  (c) its scope has no council allowlist: refused as before the owner's revision"
C run --check --home "$H" --brief "$T/brief.md" > "$T/out" 2>"$T/err"; check "$?" 2 "  run --check refuses it the same, exit 2 (principal-preflight)"
check "$(grep -c "a confidential scope's repo" "$T/err")/$(nruns)/$(wc -c < "$CALLS" | tr -d ' ')" "1/$n/0" "  …saying why, nothing copied, no CLI called"
C run --dry --home "$H" --brief "$T/brief.md" > /dev/null 2>&1; check "$?" 2 "  a dry start too"
for k in '{}' '{"claude": "acct-sam"}' '{"codex": ""}' '{"codex": "acct sam"}' '["codex"]'; do
  echo '{"repos": {"site": {}}, "scopes": {"work": {"file": "w.code-workspace", "repos": ["site"], "confidential": true, "council": '"$k"'}}}' > "$CLAUDE_REPOS_JSON"
  C run --home "$H" --brief "$T/brief.md" --arms opus > /dev/null 2>"$T/err"
  check "$?/$(nruns)/$(wc -c < "$CALLS" | tr -d ' ')" "2/$n/0" "  an allowlist that does not read ($k): refused whole, the Claude arm too, nothing copied"
done
echo '{"repos": {"site": {}, "other3": {}}, "scopes": {"work": {"file": "w.code-workspace", "repos": ["site"], "confidential": true, "council": {"codex": "acct-sam"}}, "o": {"file": "o.code-workspace", "repos": ["other3"], "confidential": true}}}' > "$CLAUDE_REPOS_JSON"
H3="$T/projects/other3"; mkdir -p "$H3"; git -C "$H3" init -q -b main; cp "$T/brief.md" "$H3/brief.md"
Cin "$H" run --home "$H" --brief "$H3/brief.md" --arms opus > /dev/null 2>"$T/err"
check "$?/$(nruns)" "2/$n" "  an allowlisted home with a brief in another confidential scope that has none: refused whole"
has "$T/err" "this session is not inside that scope" "  naming neither scope to a caller inside the one alone"
echo '{"repos": {"site": {}, "other3": {}}, "scopes": {"work": {"file": "w.code-workspace", "repos": ["site"], "confidential": true, "council": {"codex": "acct-sam", "antigravity": "acct-a"}}, "o": {"file": "o.code-workspace", "repos": ["other3"], "confidential": true, "council": {"codex": "acct-sam", "antigravity": "acct-b"}}}}' > "$CLAUDE_REPOS_JSON"
check "$(council_py 'v = c.jev().council_scope(["site", sys.argv[3]]); print(v.scopes, v.arms, repr(v.login("claude")), "names no antigravity arm" in v.refusal("antigravity"), v.refusal("codex"))' "$H3/brief.md")" \
  "['work', 'o'] {'codex': 'acct-sam'} '' False None" "  two scopes: an arm passes only where both name it on the same login"
check "$(council_py 'v = c.jev().council_scope(["site", sys.argv[3]]); print("name different antigravity logins (o acct-b, work acct-a)" in v.refusal("antigravity"))' "$H3/brief.md")" \
  "True" "  …and a login they disagree on is named as that, not as a missing arm"
echo '{"repos": {"site": {}}, "scopes": {"work": {"file": "w.code-workspace", "repos": ["site"], "confidential": true, "council": {"codex": "acct-sam", "antigravity": "acct-sam"}}, "wide": {"file": "x.code-workspace", "repos": ["'"$T/projects"'/*"], "confidential": true}}}' > "$CLAUDE_REPOS_JSON"
Cin "$H" run --dry --home "$H" --brief "$T/brief.md" > /dev/null 2>"$T/err"
check "$?/$(grep -c "wide's, with no council allowlist" "$T/err")" "2/1" "  a scope only the vendor fence's own walk names (an absolute glob): its missing allowlist refuses every arm"
check "$(council_py 'print(c.common.vendor_refusal(sys.argv[3], "codex", account=sys.argv[4], login="acct-sam"))' "$H" "$T/bin/account" | grep -c "scope wide's council allowlist is not there or does not read")" 1 \
  "  and the vendor fence, given the login, asks every scope its own walk names"
echo '{"repos": {"site": {}, "ganchor": {}}, "scopes": {"work": {"file": "w.code-workspace", "repos": ["site"], "confidential": true, "council": {"codex": "acct-sam", "antigravity": "acct-sam"}}, "guarded": {"file": "g.code-workspace", "repos": ["ganchor", "'"$T/projects"'/sit*"], "confidential": true}}}' > "$CLAUDE_REPOS_JSON"
Cin "$H" run --dry --home "$H" --brief "$T/brief.md" > /dev/null 2>"$T/err"
check "$?/$(grep -c "may be confidential scope guarded's or the guarded list's, and a confidential scope may not be named guarded" "$T/err")" "2/1" \
  "  a confidential scope the owner named guarded reads as the guarded list's mark: refused, saying so (round 2; fix round 1, finding 3)"
check "$(council_py 'print(c.common.vendor_refusal(sys.argv[3], "codex", account=sys.argv[4], login="acct-sam"))' "$H" "$T/bin/account" | grep -c "may not be named guarded.*no council arm on acct-sam reads it")" 1 \
  "  …by the vendor fence too"
check "$(council_py 'print(c.jev().council_scope(["other9", sys.argv[3]]).why)' "$T/brief.md")" "None" \
  "  …and only where a source meets the word: a run that reads none of it is judged as before"
echo '{"repos": {"site": {}, "other8": {}}, "scopes": {"w8": {"file": "w.code-workspace", "repos": ["other8"], "confidential": true, "council": {"codex": "acct-sam"}}}}' > "$CLAUDE_REPOS_JSON"
H8="$T/projects/other8"; mkdir -p "$H8"; git -C "$H8" init -q -b main; cp "$T/brief.md" "$H8/brief.md"
echo site > "$(cfg_own regatta/guarded)"
( STUB_PICK_FOR="$H=acct-zed" Cin "$H8" run --dry --home "$H" --brief "$H8/brief.md" --arms codex --approved "openai=Sam, 2026-11-17: yes" > "$T/dry.txt" 2>&1 )
check "$(grep -c '^codex  *refused .*is guarded: its council allowlist names acct-sam for codex, and account pick names acct-zed' "$T/dry.txt")" 1 \
  "  a home only the guarded list fences, in a run an allowlisted brief makes scoped: the login pin holds there too (fix round 1, finding 1)"
( Cin "$H8" run --dry --home "$H" --brief "$H8/brief.md" --arms codex --approved "openai=Sam, 2026-11-17: yes" > "$T/dry.txt" 2>&1 )
check "$(grep -c '^codex  *refused' "$T/dry.txt")/$(grep -c 'account pick names' "$T/dry.txt")" "1/0" \
  "  …no pin refusal where account pick names the allowlisted login, though an open home takes no arm for a scope's brief (the spawn gate)"
rm -f "$(cfg_own regatta/guarded)"
( STUB_PICK_UNOWNED=1 Cin "$H8" run --dry --home "$H" --brief "$H8/brief.md" --arms codex > "$T/dry.txt" 2>&1 )
check "$(grep -c '^codex  *refused .*a login its tenant owns, and the codex login account pick names, acct-sam, is not one' "$T/dry.txt")" 1 \
  "  a brief in an allowlisted scope's repo, beside an open home: judged by its checkout, so the tenant-owns rule holds as for the home (the landing review)"
mkdir -p "$H8/vendor/lib" "$H8/notes"; git -C "$H8/vendor/lib" init -q -b main; cp "$T/brief.md" "$H8/vendor/lib/brief.md"; cp "$T/brief.md" "$H8/notes/brief.md"
for b in "$H8/vendor/lib/brief.md" "$H8/notes/brief.md"; do
  ( STUB_PICK_UNOWNED=1 Cin "$H8" run --dry --home "$H" --brief "$b" --arms codex > "$T/dry.txt" 2>&1 )
  check "$(grep -c '^codex  *refused .*a login its tenant owns' "$T/dry.txt")" 1 \
    "  …and one below a scope member (${b#$H8/}: a nested repo, a plain folder): judged by the member the fence names (the landing review's round 2)"
done
check "$(council_py 'print(c.common.vendor_refusal(sys.argv[3], "codex", account=sys.argv[4], login="acct-sam", pin_unfenced=True) is not None)' "$H8/vendor/lib" "$T/bin/account" 2>&1 | tail -1)" "False" \
  "  …while a pick its tenant owns passes the nested repo as a home"
echo '{"repos": {"site": {}, "other8": {}}, "scopes": {"w8": {"file": "w.code-workspace", "repos": ["other8"], "confidential": true, "council": {"codex": "acct-sam"}}}}' > "$CLAUDE_REPOS_JSON"
HE="$T/elsewhere/other8"; mkdir -p "$HE"; git -C "$HE" init -q -b main; cp "$T/brief.md" "$HE/brief.md"; HER="$(cd "$HE" && pwd -P)"
check "$(council_py 'r = c.common.read_registry()[0]; v = c.jev().council_scope(["site", sys.argv[3], "other8"]); print(v.sources, v.holds(sys.argv[3]), c.common.fenced_scopes(sys.argv[3], r))' "$HER/brief.md")" \
  "['other8'] True []" "  a brief outside the projects folder, held by its repo's name alone: the fence names nothing, the verdict holds it"
( STUB_PICK_FOR="$HER=acct-zed" Cin "$H8" run --dry --home "$H" --brief "$HE/brief.md" --arms codex > "$T/dry.txt" 2>&1 )
check "$(grep -c '^codex  *refused .*names acct-sam for codex, and account pick names acct-zed' "$T/dry.txt")" 1 \
  "  …so account pick is asked for it, and a pick naming another login refuses (fix round 1, finding 2)"
python3 -c 'import json,sys; d = json.load(open(sys.argv[1])); d["scopes"]["w8"]["repos"].append("site"); json.dump(d, open(sys.argv[1], "w"))' "$CLAUDE_REPOS_JSON"
( Cin "$H" run --dry --home "$H" --brief "$HE/brief.md" --arms codex > "$T/dry.txt" 2>&1 )
check "$(grep -c '^codex  *accepted' "$T/dry.txt")/$(grep -c 'account pick names' "$T/dry.txt")" "${FENCE:-0}/0" \
  "  …accepted on the allowlisted login, the home in the brief's own scope (off macOS: no pin refusal, the seatbelt's instead)"
rm -rf "$T/elsewhere" "$H8"
echo '{"repos": {"site": {}, "clients/site": {}}, "scopes": {"open": {"file": "o.code-workspace", "repos": ["site"]}, "S": {"file": "s.code-workspace", "repos": ["clients/site"], "confidential": true, "council": {"codex": "acct-l"}}}}' > "$CLAUDE_REPOS_JSON"
check "$(council_py 'print(c.jev().council_scope(["site", sys.argv[3]]).login("codex"), c.common.fenced_scopes(sys.argv[3], c.common.read_registry()[0]))' "$H")" "acct-l []" \
  "  a home only jev's basename rule holds for an allowlisted scope (the fence names none)"
check "$(council_py 'v = c.jev().council_scope(["site", sys.argv[3]]); print(v.holds(sys.argv[3]), c.reach_why("codex", sys.argv[3], "HEAD", login="acct-l", holds=v.holds))' "$H" | grep -c '^True .*names acct-l for codex, and account pick names acct-sam')" 1 \
  "  …the login pin still holds there: the verdict holds the home, and a pick naming another login refuses (round 2)"
check "$(council_py 'print(c.common.vendor_refusal(sys.argv[3], "codex", account=sys.argv[4], login="acct-l"))' "$H" "$T/bin/account")" "None" \
  "  …the fence alone, told nothing holds it there, judges it as before (pin_unfenced, fix round 1)"
mkdir -p "$T/projects/foo-private"; git -C "$T/projects/foo-private" init -q -b main; cp "$T/brief.md" "$T/projects/foo-private/brief.md"
echo '{"repos": {"site": {}, "panchor": {}}, "scopes": {"work": {"file": "w.code-workspace", "repos": ["site"]}, "priv": {"file": "p.code-workspace", "repos": ["panchor", "*-private"], "confidential": true}}}' > "$CLAUDE_REPOS_JSON"
C run --dry --home "$H" --brief "$T/projects/foo-private/brief.md" > /dev/null 2>"$T/err"
check "$?/$(grep -c "priv's, with no council allowlist" "$T/err")" "2/1" "  a brief in a repo a scope holds by a glob over an unlisted key: refused by its checkout (round 2)"
rm -rf "$T/projects/foo-private" "$H3"
: > "$CALLS"   # those picks' lines are the stand-in's; the cases below count the calls they make
echo '{"repos": {"site": {}' > "$CLAUDE_REPOS_JSON"
C run --dry --home "$H" --brief "$T/brief.md" > /dev/null 2>&1; check "$?" 2 "(d) a torn registry: a dry start refused too"
echo '{"repos": {"site": {}}, "scopes": {"work": {"file": "w.code-workspace", "repos": ["site"], "confidential": true}}}' > "$CLAUDE_REPOS_JSON"
mkdir -p "$H/private"; cp "$T/brief.md" "$H/private/brief.md"
H2="$T/projects/other"; mkdir -p "$H2"; printf -- '# Test repository\n' > "$H2/AGENTS.md"; git -C "$H2" init -q -b main && git -C "$H2" add -A && git -C "$H2" commit -qm one
C run --home "$H2" --brief "$H/private/brief.md" --arms opus > /dev/null 2>"$T/err"; check "$?" 2 "a brief in a confidential scope's repo: refused, whatever the home"
mkdir -p "$T/projects/grp/app"; git -C "$T/projects/grp/app" init -q -b main; cp "$T/brief.md" "$T/projects/grp/app/brief.md"
echo '{"repos": {"site": {}, "grp": {}}, "scopes": {"work": {"file": "w.code-workspace", "repos": ["site"]}, "g": {"file": "g.code-workspace", "repos": ["grp"], "confidential": true}}}' > "$CLAUDE_REPOS_JSON"
C run --home "$H2" --brief "$T/projects/grp/app/brief.md" --arms opus > /dev/null 2>"$T/err"
check "$?/$(wc -c < "$CALLS" | tr -d ' ')" "2/0" "a brief in a repo under a confidential group folder (its name no key): refused by its path, no CLI called (round 5)"
echo '{"repos": {"site": {}' > "$CLAUDE_REPOS_JSON"
C run --home "$H" --brief "$T/brief.md" > /dev/null 2>&1; check "$?" 2 "a registry that cannot be read: refused (the fence fails closed)"
C review --home "$H" > /dev/null 2>&1; check "$?" 2 "  review too"
check "$(nruns)/$(wc -c < "$CALLS" | tr -d ' ')" "$n/0" "  nothing copied, no CLI called"
echo '{"repos": {"site": {}}, "scopes": {"work": {"file": "w.code-workspace", "repos": ["site"]}}}' > "$CLAUDE_REPOS_JSON"
for u in REGATTA_UNATTENDED=dispatch CLAUDE_UNATTENDED=dispatch AUTOFINISH_CALLER_UNATTENDED=1; do
  env "$u" python3 "$B/council" run --home "$H" --brief "$T/brief.md" --arms antigravity --approved "google=Sam, 2026-10-28: yes" > /dev/null 2>"$T/err"
  check "$?" 2 "--approved from an unattended caller ($u): refused, the quote being the owner's yes"
done
env CLAUDE_UNATTENDED=dispatch python3 "$B/council" review --home "$H" --approved "openai=Sam, 2026-10-28: yes" > /dev/null 2>&1; check "$?" 2 "  review's too"
C run --home "$H" --brief "$T/brief.md" --arms nope > /dev/null 2>&1; check "$?" 2 "an unknown arm: refused"
n=$(nruns); C run --home "$H" --brief "$T/brief.md" --arms opus,opus > /dev/null 2>"$T/err"; check "$?" 2 "--arms naming opus twice: refused"
check "$(nruns)" "$n" "  nothing made"
C run --home "$H" --brief "$T/brief.md" --arms opus --claude-config "$T/nowhere" > /dev/null 2>&1; check "$?" 2 "a --claude-config that is no directory: refused"
mkdir -p "$T/nothing"; C receipt --run "$T/nothing" > /dev/null 2>"$T/err"; check "$?" 2 "receipt of a dir no verb finished in: refused, not a traceback"

echo "the council's wall (council-papers-walled): a confidential scope's run lies in its scratch folder, and only a caller inside starts, reads or resumes it"
wslug() { python3 -c 'import os,re,sys; print(re.sub(r"[^A-Za-z0-9]", "-", os.path.realpath(sys.argv[1])))' "$1"; }
WS="$WR/$(wslug "$H")"
HO="$T/projects/other"; HS="$T/projects/site-x"; HB2="$T/projects/closed"; FREE="$T/free"
for d in "$HO" "$HS" "$HB2"; do mkdir -p "$d"; git -C "$d" init -q -b main; done; mkdir -p "$FREE"
ran=$([ -n "$FENCE" ] && echo 0 || echo 1)   # off macOS no arm starts (no seatbelt): the run dir and its record are made all the same
[ -f "$T/draft.md" ] || echo "a draft" > "$T/draft.md"
echo '{"repos": {"site": {}, "other": {}, "site-x": {}, "closed": {}}, "scopes": {"work": {"file": "w.code-workspace", "repos": ["site"], "confidential": true, "council": {"codex": "acct-sam", "antigravity": "acct-sam"}}, "qzshut": {"file": "q.code-workspace", "repos": ["closed"], "confidential": true, "council": {"codex": "acct-sam"}}}}' > "$CLAUDE_REPOS_JSON"
: > "$CALLS"; n=$(nruns)
Cin "$H" run --home "$H" --brief "$H/docs/note.md" --arms opus,codex > /dev/null 2>"$T/err"; rc=$?; R=$(lastrun)
check "$rc/$(dirname "$R")/$(ls -A "$T/runs" | grep -c "$(basename "$R")")" "$ran/$WS/0" "a caller inside: the run dir lies in the scope's scratch folder, nothing of it under COUNCIL_TMP"
check "$(for d in "$WR" "$WS" "$R" "$R/run.json"; do stat -c %a "$d" 2>/dev/null || stat -f %Lp "$d"; done | tr '\n' ' ')" "700 700 700 600 " "  closed to every other account"
check "$([ -f "$WS/.council-runs-$(id -u)" ] && grep -c "$R" "$WS/.council-runs-$(id -u)")" 1 "  the ledger of its path beside it, not in the shared root"
check "$(jget "$R/run.json" '[k for a in d["arms"].values() for k in ("paper",) if a.get(k) and not a[k].startswith(d["brief"].rsplit("/", 1)[0])]')" "[]" "  every paper in it"
G="$B/../../lighthouse/hooks/secrets_guard.py"
if [ -f "$G" ]; then
  guard() { ( cd "$1" && printf '{"hook_event_name": "PreToolUse", "session_id": "s-1", "tool_name": "Read", "tool_input": {"file_path": "%s"}, "cwd": "%s"}' "$R/brief.md" "$1" | CLAUDE_PROJECT_DIR= SECRETS_GUARD_SCRATCH_ROOT="$WR" python3 "$G" 2>&1 ); }
  check "$(guard "$HO" | grep -c '"deny"')/$(guard "$H" | grep -c '"deny"')" "1/0" "  secrets_guard refuses its brief to a session in an open repo, and lets the scope's own read it"
fi
n=$(nruns); : > "$CALLS"; cp "$R/run.json" "$T/run.keep"
for at in "$HO" "$HS" "$FREE" "$HB2"; do
  for v in "run --home $H --brief $H/docs/note.md" "run --check --home $H --brief $H/docs/note.md" "run --dry --home $H --brief $H/docs/note.md" \
           "redo --run $R --arms opus" "redo --check --run $R --arms opus" "examine --run $R --draft $T/draft.md" "receipt --run $R" "wall --run $R" \
           "wall --home $H --brief $H/docs/note.md" "run --home $HO --brief $R/brief.md"; do
    # shellcheck disable=SC2086 # the verb's own words
    Cin "$at" $v > "$T/out" 2>"$T/err"; rc=$?
    check "$rc/$(grep -c 'this session is not inside that scope' "$T/err")/$(cat "$T/err" "$T/out" | grep -cwE 'work|qzshut|site')/$(nruns)/$(wc -c < "$CALLS" | tr -d ' ')" "2/1/0/$n/0" \
      "a caller in ${at##*/}: ${v%% -*} ($(echo "$v" | cut -d' ' -f2)) refused before anything is written, naming no scope"
  done
done
check "$(cmp "$R/run.json" "$T/run.keep" && ls -A "$R" | grep -c '^\.examine\.lock$')" 0 "  the run's record untouched, no lock left in it"
mkdir -p "$T/cfg/sessions"; printf '{"sessionId": "s-out", "cwd": "%s", "updatedAt": 1}' "$HO" > "$T/cfg/sessions/1.json"
printf '{"sessionId": "s-in", "cwd": "%s", "updatedAt": 1}' "$H" > "$T/cfg/sessions/2.json"
sess() { ( export CLAUDE_CONFIG_DIR="$T/cfg" CLAUDE_CODE_SESSION_ID="$1"; Cin "$2" receipt --run "$R" > /dev/null 2>"$T/err" ); echo "$?"; }
check "$(sess s-in "$H")/$(sess s-out "$H")/$(sess s-in "$HO")" "0/2/2" "  a session is judged by its own folder too: one from outside that steps into the scope is refused, and one from inside that stepped out"
check "$(sess s-none "$H")/$(grep -c "own folder does not read" "$T/err")" "2/1" "  a session whose folder does not read: refused"
check "$(sess s-in "$WS")" 0 "  the scope's own session, standing in its scratch folder: inside"
snum() { python3 -c 'import hashlib,sys; print("%012d" % (int(hashlib.sha256(sys.argv[1].encode()).hexdigest()[:16], 16) % 10 ** 12))' "$1"; }
SI="$WR/s/$(snum s-in)/pad"; SO="$WR/s/$(snum s-out)/pad"; mkdir -p "$SI" "$SO"
check "$(sess s-in "$SI")/$(sess s-in "$SO")/$(sess s-out "$SO")" "0/2/2" \
  "  …in its own numbered one too, never in another session's, whose number names no scope"
check "$(council_py 'import os, types; at = lambda d, rec: [os.path.basename(x) for x in c.wall_dirs(c.judge_wall(types.SimpleNamespace(scopes=[]), None, d, rec))]; rec = c.load(os.path.join(sys.argv[3], "run.json")); print(at(sys.argv[3], rec), at(sys.argv[3], {"home": "x"}), at(sys.argv[4], rec))' "$R" "$T/runs/x")" \
  "['$(basename "$WR")', '$(basename "$WS")'] [] []" "  its scope opened since: an arm's own user still gets the way through the folders the run lies in; an open run put there, or one elsewhere, none"
mkdir -p "$T/oldruns/bin"; cp "$B/../../wharf-runs/bin/harness" "$T/oldruns/bin/harness"
( COUNCIL_HARNESS="$T/oldruns/bin/harness" Cin "$H" run --dry --home "$H" --brief "$H/docs/note.md" --arms codex > "$T/dry.txt" 2>&1 )
r1=$(grep -c "^codex  *refused .*harness predates the council's wall: update the wharf-runs plugin" "$T/dry.txt")
( COUNCIL_HARNESS="$T/oldruns/bin/harness" Cin "$HO" run --dry --home "$HO" --brief "$T/brief.md" --arms codex > "$T/dry.txt" 2>&1 )
check "$r1/$(grep -c "predates the council's wall" "$T/dry.txt")" "1/0" "  a wharf-runs from before the wall: the scope's Codex arm refused, an open home's as before"
Cin "$H" redo --run "$R" --arms codex > /dev/null 2>"$T/err"; check "$?/$(jget "$R/run.json" 'd["arms"]["codex"]["state"]')" "$ran/$([ -n "$FENCE" ] && echo ok || echo refused)" "a run resumed from inside: redo runs in the walled dir"
Cin "$H" run --home "$H" --brief "$H/docs/note.md" --arms opus --out "$T/runs/elsewhere" > /dev/null 2>"$T/err"
check "$?/$([ -e "$T/runs/elsewhere" ] && echo made)/$(grep -c "kept right in the scope's scratch folder" "$T/err")" "2//1" "--out outside the scratch folder: refused, not made"
cp -R "$R" "$T/runs/moved"; n=$(nruns)
for v in "redo --run $T/runs/moved --arms opus" "examine --run $T/runs/moved --draft $T/draft.md"; do
  # shellcheck disable=SC2086 # the verb's own words
  Cin "$H" $v > /dev/null 2>"$T/err"
  check "$?/$(grep -c 'papers lie outside' "$T/err")/$(nruns)" "2/1/$n" "a run whose papers lie outside the wall: ${v%% *} refused, start a new one"
done
Cin "$HO" receipt --run "$T/runs/moved" > /dev/null 2>"$T/err"; check "$?" 2 "  …its receipt refused to a caller outside, by what its record says it read"
Cin "$H" wall --run "$T/runs/moved" --into "$HO/docs/x" 2>"$T/err"
check "$?/$(grep -c "past the wall" "$T/err")" "2/1" "  …and no record of it kept outside the scope"
rm -rf "$T/runs/moved"
if [ -n "$HAVE_HARNESS" ]; then
  mkdir -p "$WS/nobox"
  hr() { ( cd "$1" && python3 "$HB" run --harness codex --mode research --repo "$H" --cwd "$2" --prompt-file "${3:-$H/docs/note.md}" --council r1:run > /dev/null 2>"$T/err" ); echo "$?/$(grep -c 'not inside that scope' "$T/err")/$(grep -c "scope's own scratch folder" "$T/err")/$(grep -c "council arm's copy" "$T/err")"; }
  check "$(hr "$HO" "$WS/nobox")/$(hr "$H" "$T")/$(hr "$H" "$WS/nobox")" "2/1/0/0/2/0/1/0/2/0/0/1" \
    "harness's council road: a caller outside is refused, a box outside the wall too, and one behind it meets the box rule next"
  check "$(python3 - "$HB" "$HO" "$R/brief.md" "$WS/nobox" <<'PY'
import os, sys
from importlib.machinery import SourceFileLoader as L
h = L("harness", sys.argv[1]).load_module()
os.chdir(h.common.PROJECTS / "site")
a = h.council_allow(sys.argv[2], sys.argv[3])
print(a.scopes, h.council_walled(a, sys.argv[4]))
PY
)" "[] ['work']" "  an open home whose brief is the scope's: its box's place still walls the turn"
  cp "$CLAUDE_REPOS_JSON" "$T/repos.star"
  echo '{"repos": {"site": {}}, "scopes": {"work": {"file": "w.code-workspace", "repos": ["*ite"], "confidential": true, "council": {"codex": "acct-sam"}}}}' > "$CLAUDE_REPOS_JSON"
  export STUB_PICK_FOR="$WS/nobox=acct-zed"; cp "$H/docs/note.md" "$WS/nobox/prompt.md"
  out=$(hr "$H" "$WS/nobox" "$WS/nobox/prompt.md"); unset STUB_PICK_FOR
  check "$out" "2/0/0/1" "  a scope held by a glob that starts with a star: the walled box and the prompt in it are not taken for its repo"
  cp "$T/repos.star" "$CLAUDE_REPOS_JSON"; rm -rf "$WS/nobox"
fi
for v in run wall; do
  Cin "$H" "$v" --home "$HO" --brief "$R/brief.md" > /dev/null 2>"$T/err"
  check "$?/$(grep -c "lies in a confidential scope's scratch folder" "$T/err")" "2/1" "council $v from inside, an open home with a walled brief: refused"
done
RD="$T/projects/rd"; mkdir -p "$RD"; git -C "$RD" init -q -b main; n=$(nruns)   # an open repo with a change to read
for x in one two; do echo $x > "$RD/f"; git -C "$RD" add f; git -C "$RD" -c user.name=t -c user.email=t@t commit -qm $x; done
for f in "--role verifier --findings" "--role reviewer --intent"; do
  # shellcheck disable=SC2086 # the flags' own words
  Cin "$H" read --home "$RD" --base HEAD~1 $f "$R/brief.md" > /dev/null 2>"$T/err"
  check "$?/$(grep -c "lies in a confidential scope's scratch folder" "$T/err")/$(nruns)" "2/1/$n" "council read ${f##* } with a walled paper beside an open home: refused, no copy made"
done
cp "$CLAUDE_REPOS_JSON" "$T/repos.star"
echo '{"repos": {"site": {}, "rd": {}}, "scopes": {"work": {"file": "w.code-workspace", "repos": ["*ite"], "confidential": true, "council": {"codex": "acct-sam"}}}}' > "$CLAUDE_REPOS_JSON"
( STUB_PICK_FOR="$R=acct-zed" Cin "$H" run --dry --home "$H" --brief "$R/brief.md" --arms codex > "$T/dry.txt" 2>&1 )
check "$(grep -c '^codex  *[ar]' "$T/dry.txt")/$(grep -c 'acct-zed' "$T/dry.txt")" "1/0" \
  "a scope held by a glob that starts with a star: an earlier run's brief in its folder is judged by the wall, never asked a login for"
GC="$WS/sid/pad/vaultrepo"; mkdir -p "$GC"; git -C "$GC" init -q -b main; cp "$R/brief.md" "$GC/b.md"
for m in '*ite' site; do
  printf '{"repos": {"site": {}, "vaultrepo": {}}, "guarded": ["vaultrepo"], "scopes": {"work": {"file": "w.code-workspace", "repos": ["%s"], "confidential": true, "council": {"codex": "acct-sam"}}}}' "$m" > "$CLAUDE_REPOS_JSON"
  ( STUB_PICK_FOR="$GC=acct-zed" Cin "$H" run --dry --home "$H" --brief "$GC/b.md" --arms codex > "$T/dry.txt" 2>&1 )
  check "$(grep -c '^codex  *refused .*guarded.*acct-zed' "$T/dry.txt")" 1 "  a guarded repo's checkout in that folder is asked one all the same (member $m)"
done
rm -rf "$WS/sid"
echo '{"repos": {"site": {}, "rd": {}}, "scopes": {"work": {"file": "w.code-workspace", "repos": ["site", "rd"], "confidential": true, "council": {"codex": "acct-sam"}}}}' > "$CLAUDE_REPOS_JSON"
git -C "$RD" worktree add -q "$RD/trees/t1" -b t1; chmod 755 "$WS"
Cin "$RD" wall --home "$RD/trees/t1" --brief "$RD/f" 2>"$T/err"; r1=$?
Cin "$RD" wall --home "$H" --brief "$RD/f" 2>"$T/err"
check "$r1/$?/$(grep -c 'own closed folder' "$T/err")" "0/2/1" "council wall, a worktree home in a scope of two repos: its own repo's folder judged, as run's, never the first one's"
chmod 700 "$WS"; cp "$T/repos.star" "$CLAUDE_REPOS_JSON"
mkdir -p "$T/disk/projects/qs"; ln -s "$T/disk/projects" "$T/plink"; git -C "$T/disk/projects/qs" init -q -b main
git -C "$T/disk/projects/qs" -c user.name=t -c user.email=t@t commit -q --allow-empty -m one; git -C "$T/disk/projects/qs" worktree add -q "$T/disk/projects/qs-wt" -b wt
check "$(council_py 'import os; from pathlib import Path; m = c.common; m.PROJECTS = Path(sys.argv[3]); reg = {"repos": {"qs": {}}, "scopes": {"qz": {"repos": ["qs"], "confidential": True}}}
print([m.walled_scopes(os.path.join(m.scratch_root(), m.project_slug(f), "s", "b.md"), reg) for f in (sys.argv[3] + "/qs-wt", os.path.realpath(sys.argv[3]) + "/qs-wt", sys.argv[3] + "/qs-other")])' "$T/plink")" \
  "[['qz'], ['qz'], []]" "a linked projects folder: a scope's worktree beside the checkouts is walled under both its spellings, as the guard walls it"
mkdir -p "$T/disk/projects/grp/qk"; ln -s "$T/disk/projects/grp/qk" "$T/disk/projects/qk"
check "$(council_py 'import os; from pathlib import Path; m = c.common; m.PROJECTS = Path(sys.argv[3]); reg = {"repos": {"qk": {}}, "scopes": {"qz": {"repos": ["qk"], "confidential": True}}}
print([m.walled_scopes(os.path.join(m.scratch_root(), m.project_slug(sys.argv[3] + f) + t, "s", "b.md"), reg) for f in ("/qk", "/grp/qk") for t in ("", "--claude-worktrees-gone")])' "$T/plink")" \
  "[['qz'], ['qz'], ['qz'], []]" "  a linked member with no git under it too; a removed worktree's folder only where the guard looks for one"
for k in scoped open; do
  L="$WS/council-left-$k"; mkdir -p "$L/arms/antigravity/box"; echo nobody > "$L/arms/antigravity/box-user"
  if [ "$k" = open ]; then echo '{}' > "$L/run.json"; else echo '{"allowlist": {"scopes": ["work"]}}' > "$L/run.json"; fi
done
check "$(council_py 'import os; f = c.fence; ev = []
f.open_above = lambda dirs, u: ev.append("open %s %d" % (u, dirs == [os.path.dirname(sys.argv[3]), sys.argv[3]])) or ["way"]
f.close_above = lambda way: way and ev.append("close"); f.drop_box = lambda p, **k: ev.append("drop"); f.close_way = lambda *a: None
for k in ("scoped", "open"): c.drop_boxes(os.path.join(sys.argv[3], "council-left-" + k)); ev.append("|")
def no(dirs, u): raise f.FenceError("no")
f.open_above = no; c.drop_boxes(os.path.join(sys.argv[3], "council-left-scoped"))
print(*ev)' "$WS" 2>"$T/err")/$(grep -c 'may stay' "$T/err")" "open nobody 1 drop close | drop | drop/1" \
  "a killed run's leftover box: dropped while its own user may pass the closed folders; an open run opens none, and a way that cannot be made is said"
rm -rf "$WS/council-left-scoped" "$WS/council-left-open"
# a linked worktree kept outside the repo; the fixture's, it goes with $T
WT="$T/kept/site-wt"; mkdir -p "$T/kept"; git -C "$H" worktree add -q --detach "$WT" HEAD; WTS="$WR/$(wslug "$WT")/s/pad"; mkdir -p "$WTS"; cp "$H/docs/note.md" "$WTS/b.md"
Cin "$WTS" receipt --run "$R" > /dev/null 2>&1; r1=$?; Cin "$WT" receipt --run "$R" > /dev/null 2>&1; r2=$?
Cin "$H" run --dry --home "$HO" --brief "$WTS/b.md" > /dev/null 2>"$T/err"
check "$r1/$r2/$?/$(grep -c "lies in a confidential scope's scratch folder" "$T/err")" "2/0/2/1" \
  "a worktree kept elsewhere: inside the scope; its scratch folder is the scope's, and alone makes no caller the scope's own"
check "$(council_py 'os = c.os; os.chdir(sys.argv[3]); c.common.caller_dirs = lambda *a: [sys.argv[3], sys.argv[4]]; print(c.common.council_caller_why(["work"], c.common.read_registry()[0]))' "$WT" "$WTS")" "None" \
  "  a session of that worktree standing in its scratch folder: inside"
allow ''
Cin "$H" wall --home "$H" --brief "$H/docs/note.md" --into "$H/docs/x" > /dev/null 2>&1; r1=$?
Cin "$H" wall --home "$H" --brief "$H/docs/note.md" --into "$HO/docs/x" > /dev/null 2>&1
check "$r1/$?" "0/2" "council wall, a scope with no allowlist: its refusal is council run's to say, a record outside the scope still refused"
echo '{"repos": {"site": {}, "clients/site": {}}, "scopes": {"S": {"file": "s.code-workspace", "repos": ["clients/site"], "confidential": true, "council": {"codex": "acct-sam"}}}}' > "$CLAUDE_REPOS_JSON"
Cin "$H" run --dry --home "$H" --brief "$H/docs/note.md" > /dev/null 2>"$T/err"
check "$?/$(grep -c "shares its folder's name" "$T/err")" "2/1" "an open repo that shares its name with a confidential scope's: refused, saying how to go on"
echo '{"repos": {"site": {}, "other": {}, "site-x": {}, "closed": {}}, "scopes": {"work": {"file": "w.code-workspace", "repos": ["site"], "confidential": true, "council": {"codex": "acct-sam", "antigravity": "acct-sam"}}}}' > "$CLAUDE_REPOS_JSON"
check "$(council_py 'j = c.jev(); c.jev = lambda: j; c.common.read_registry = lambda *a: (None, True)
try:
    c.judge_scope(sys.argv[3]); print("went on")
except c.Refused as e:
    print("cannot be read" in str(e))' "$HO")" "True" "a registry torn between the two reads: refused"
check "$(STUB_PICK_UNOWNED=1 council_py 'print(c.picked_login("codex", sys.argv[3])["account"])' "$HO")" "acct-sam" \
  "an open home's council takes a login its tenant does not own, as before"
cp "$CLAUDE_REPOS_JSON" "$T/repos.star"; echo '{"repos": {' > "$CLAUDE_REPOS_JSON"
Cin "$HO" wall --home "$H" --brief "$H/docs/note.md" > /dev/null 2>&1; check "$?" 2 "council wall on a torn registry: refused"
cp "$T/repos.star" "$CLAUDE_REPOS_JSON"
cat > "$T/oldcore.py" <<'PY'
import argparse, os
for n in ("walled_scopes", "in_scope", "council_wall", "council_caller_why", "council_run_why"):
    delattr(c.common, n)
j = c.jev(); real = j.council_scope
def old(forms):
    v = real(forms); del v.named, v.listed
    return v
j.council_scope = old; c.jev = lambda: j
os.chdir(sys.argv[3])
for home in sys.argv[3:5]:
    try:
        print(c.cmd_wall(argparse.Namespace(run=None, home=home, brief=os.path.join(home, "docs", "note.md"), into=None)))
    except c.Refused as e:
        print("update the regatta plugin" in str(e))
PY
mkdir -p "$HO/docs"; cp "$H/docs/note.md" "$HO/docs/note.md"
check "$(council_py "$(cat "$T/oldcore.py")" "$H" "$HO" 2>&1 | tail -2 | tr '\n' ' ')" "True 0 " "beside a core with no wall: a scope's run refused, saying so, an open one as before"
rm -f "$HO/docs/note.md"
Cin "$H" wall --home "$H" --brief "$H/docs/note.md" --into "$H/docs/x" 2>/dev/null; r1=$?
Cin "$H" wall --home "$H" --brief "$H/docs/note.md" --into "$HO/docs/x" 2>"$T/err"; r2=$?
Cin "$HO" wall --home "$HO" --brief "$T/brief.md" --into "$HO/docs/x" 2>/dev/null; r3=$?
check "$r1/$r2/$(grep -c "past the wall" "$T/err")/$r3" "0/2/1/0" "council wall: a record kept in the scope passes, one outside it is refused, an open run is nobody's to refuse"
PW="$B/../../sextant/bin/principal"
if [ -f "$PW" ]; then
  n=$(nruns)
  pr() { ( cd "$1" && shift && PRINCIPAL_COUNCIL="$B/council" python3 "$PW" "$@" > /dev/null 2>"$T/err" ); echo "$?/$(grep -c 'not inside that scope' "$T/err")/$(grep -c 'past the wall' "$T/err")"; }
  mkdir -p "$HO/docs"
  check "$(pr "$HO" run --doc "$HO/docs/p.md" --brief "$H/docs/note.md" --home "$H")/$([ -e "$HO/docs/p" ] && echo made)/$(nruns)" "2/1/0//$n" "principal from outside the scope: refused, no record made"
  check "$(pr "$H" run --doc "$HO/docs/p.md" --brief "$H/docs/note.md" --home "$H")/$([ -e "$HO/docs/p" ] && echo made)/$(nruns)" "2/0/1//$n" "  from inside, a doc outside the scope: refused, no record made"
  mkdir -p "$H/docs/pq/council"; printf '{"run": {"dir": "%s"}}' "$R" > "$H/docs/pq/council/state.json"
  for v in "receipt" "check" "keep --draft $T/draft.md" "examine --draft $T/draft.md" "run --redo opus"; do
    # shellcheck disable=SC2086 # the verb's own words
    check "$(pr "$HO" $v --doc "$H/docs/pq.md")" "2/1/0" "  principal ${v%% *} of a walled run's record from outside: refused"
  done
  check "$(ls -A "$H/docs/pq/council")" "state.json" "  …that record left as it was"
  rm -rf "$H/docs/pq"
fi
chmod 755 "$WS"; Cin "$H" run --dry --home "$H" --brief "$H/docs/note.md" > /dev/null 2>"$T/err"
check "$?/$(grep -c "not this account's own closed folder" "$T/err")" "2/1" "a scratch folder open to others: refused"
chmod 700 "$WS"
Cin "$H" run --dry --home "$H" --brief "$H/docs/note.md" --arms gpt9 > /dev/null 2>&1; n=$(nruns)
allow '{"antigravity": "acct-sam"}'
Cin "$H" run --home "$H" --brief "$H/docs/note.md" --arms codex > /dev/null 2>"$T/err"
check "$?/$(nruns)/$(grep -c 'no arm asked for may read this run' "$T/err")" "2/$n/1" "a run no arm of which the allowlist names: refused before anything is written"
echo '{"repos": {"site": {}, "other": {}}, "scopes": {"work": {"file": "w.code-workspace", "repos": ["site"], "confidential": true, "council": {"codex": "acct-sam"}}, "both": {"file": "b.code-workspace", "repos": ["other"], "confidential": true, "council": {"codex": "acct-sam"}}}}' > "$CLAUDE_REPOS_JSON"
check "$(council_py 'r = c.common.read_registry()[0]; print(c.common.council_wall(["work", "both"], r), c.common.council_wall(["work"], r) == sys.argv[3])' "$WS")" "None True" "two scopes that share no repo: no one folder is walled for both"
echo '{"repos": {"site": {}, "other": {}}, "scopes": {"work": {"file": "w.code-workspace", "repos": ["site"]}}}' > "$CLAUDE_REPOS_JSON"
Cin "$FREE" run --home "$H" --brief "$H/docs/note.md" --arms opus > /dev/null 2>"$T/err"; rc=$?; R=$(lastrun)
check "$rc/$(dirname "$R")" "$ran/$T/runs" "an open scope's run, asked from anywhere: under COUNCIL_TMP as before"
echo "the pin walk (council-papers-walled): every folder above a source, up to the projects folder"
mkdir -p "$T/projects/grp/mid/leaf/docs"; git -C "$T/projects/grp/mid/leaf" init -q -b main; cp "$T/brief.md" "$T/projects/grp/mid/leaf/docs/b.md"
echo '{"repos": {"site": {}, "grp": {}, "grp/mid": {}}, "scopes": {"outer": {"file": "o.code-workspace", "repos": ["grp"], "confidential": true, "council": {"codex": "acct-sam"}}, "inner": {"file": "i.code-workspace", "repos": ["grp/mid"], "confidential": true, "council": {"codex": "acct-zed"}}}}' > "$CLAUDE_REPOS_JSON"
LEAF="$T/projects/grp/mid/leaf"
check "$(council_py 'r = c.common.read_registry()[0]; print(c.common.fenced_above(sys.argv[3], r), c.jev().council_scope(["leaf", sys.argv[3]]).named)' "$LEAF/docs/b.md")" "['inner', 'outer'] ['inner', 'outer']" \
  "a brief in a nested repo under two scopes' folders: both are judged, by the vendor fence and by council_scope"
: > "$CALLS"
check "$(council_py 'print(c.common.vendor_refusal(sys.argv[3], "codex", account=sys.argv[4], login="acct-sam", pin_unfenced=True))' "$LEAF/docs/b.md" "$T/bin/account" | grep -c "scope inner's council allowlist names acct-zed")/$(grep -c "^account pick --provider codex --repo $LEAF " "$CALLS")" "1/1" \
  "  the farther scope's agreeing login does not answer for the nearer's, and the pick is asked at the brief's own checkout"
check "$(STUB_PICK_UNOWNED=1 council_py 'print(c.common.vendor_refusal(sys.argv[3], "codex", account=sys.argv[4], login="acct-sam", pin_unfenced=True))' "$FREE" "$T/bin/account" | grep -c "a login its tenant owns")" 1 \
  "  a path only the caller's rule holds (pin_unfenced): its tenant must own the login too"
git -C "$LEAF" -c user.name=t -c user.email=t@t commit -q --allow-empty -m one; git -C "$LEAF" worktree add -q --detach "$T/kept/leaf-wt" HEAD; cp "$T/brief.md" "$T/kept/leaf-wt/b.md"
check "$(council_py 'print(c.common.fenced_above(sys.argv[3], c.common.read_registry()[0]))' "$T/kept/leaf-wt/b.md")" "['inner', 'outer']" \
  "  a brief in that repo's worktree kept elsewhere: judged by the folders above its main checkout"
rm -rf "$T/projects/grp" "$HS" "$HB2" "$FREE"
echo "the council's S3 one-liners (the third landing review)"
# finding 5: examine judges every source the run recorded again, as run judged the home
mkdir -p "$T/ex5"; chmod 700 "$T/ex5"; echo "PAPER" > "$T/ex5/paper.md"; cp "$T/brief.md" "$T/ex5/brief.md"
python3 -c 'import json,sys; json.dump({"id": "x", "home": sys.argv[1], "commit": "0" * 40, "brief": sys.argv[2] + "/brief.md",
  "sources": ["site", "secretrepo"], "arms": {"opus": {"state": "ok", "paper": sys.argv[2] + "/paper.md"}}}, open(sys.argv[2] + "/run.json", "w"))' "$H" "$T/ex5"
echo '{"repos": {"site": {}, "secretrepo": {}}, "scopes": {"work": {"file": "w.code-workspace", "repos": ["site"]}, "sec": {"file": "s.code-workspace", "repos": ["secretrepo"], "confidential": true}}}' > "$CLAUDE_REPOS_JSON"
: > "$CALLS"; C examine --run "$T/ex5" --draft "$T/draft.md" > /dev/null 2>"$T/err"
check "$?/$(wc -c < "$CALLS" | tr -d ' ')" "2/0" "examine of a run whose brief's repo became a confidential scope's since: refused, no CLI called"
has "$T/err" "this session is not inside that scope" "  naming no scope to a caller outside it"
# a copied draft is judged where it came from too (council-hardstop-fix's review: principal hands the record's copy)
python3 -c 'import json,sys; json.dump({"id": "x", "home": sys.argv[1], "commit": "0" * 40, "brief": sys.argv[2] + "/brief.md",
  "sources": ["site"], "arms": {"opus": {"state": "ok", "paper": sys.argv[2] + "/paper.md"}}}, open(sys.argv[2] + "/run.json", "w"))' "$H" "$T/ex5"
mkdir -p "$T/qz-held"
python3 -c 'import json,sys,os; json.dump({"repos": {"site": {}}, "scopes": {"work": {"file": "w.code-workspace", "repos": ["site"]},
  "qz-sealed": {"file": "q.code-workspace", "repos": [os.path.realpath(sys.argv[1])], "confidential": True}}}, open(sys.argv[2], "w"))' "$T/qz-held" "$CLAUDE_REPOS_JSON"
: > "$CALLS"; C examine --run "$T/ex5" --draft "$T/draft.md" --draft-from "$T/qz-held/draft.md" > /dev/null 2>"$T/err"
check "$?/$(wc -c < "$CALLS" | tr -d ' ')" "2/0" "examine of a draft copied out of a confidential scope's folder (--draft-from): refused, no CLI called"
echo '{"repos": {"site": {}}, "scopes": {"work": {"file": "w.code-workspace", "repos": ["site"]}}}' > "$CLAUDE_REPOS_JSON"
# and every arm's own path gate judges that origin as main judged the head's draft (council-hardstop-fix2): a login whose
# `account allowed` refuses the --draft-from path alone refuses the Claude arm, the copy beside it allowed
mkdir -p "$T/from-off"; FROMR=$(cd "$T/from-off" && pwd -P)/draft.md
: > "$CALLS"; STUB_DENY_PATH="$FROMR" C examine --run "$T/ex5" --draft "$T/draft.md" --draft-from "$T/from-off/draft.md" > /dev/null 2>"$T/err"
check "$?" 1 "examine --draft-from a path the Claude arm's login may not read: the arm refused"
check "$(python3 -c 'import json,sys; r=json.load(open(sys.argv[1]))["examine"]["opus"]; print((r["state"], "account allowed %s` refused" % sys.argv[2] in r.get("why", "")))' "$T/ex5/run.json" "$FROMR")" \
  "('refused', True)" "  by tenancy_why on the origin, as main's did on the head's own draft"
has "$CALLS" "account allowed $FROMR cfg=" "  account allowed asked of the origin"
# finding 23: a run's id is a uuid, never the run dir's basename two --out folders share
check "$(council_py 'print(len({c.run_uuid() for _ in range(50)}), len(c.run_uuid()))')" "50 32" "run_uuid: a fresh 32-hex id each time"
mkdir -p "$T/o1" "$T/o2"
C run --home "$H" --brief "$T/brief.md" --arms opus --out "$T/o1/run" > /dev/null 2>&1
C run --home "$H" --brief "$T/brief.md" --arms opus --out "$T/o2/run" > /dev/null 2>&1
check "$(python3 -c 'import json,re,sys; a, b = (json.load(open(x))["id"] for x in sys.argv[1:]); print(a != b, bool(re.match("^[0-9a-f]{32}$", a)))' "$T/o1/run/run.json" "$T/o2/run/run.json")" \
  "True True" "  two runs whose --out folders share a basename: two ids"
C review --home "$H" --base main --out "$T/o3/run" > /dev/null 2>&1
check "$(jget "$T/o3/run/run.json" 'd["id"] != "run" and len(d["id"]) == 32')" "True" "  review's too"
rm -rf "$T/o1/run"
C run --home "$H" --brief "$T/brief.md" --arms opus --out "$T/o1/run" > /dev/null 2>"$T/err"
check "$?/$([ -e "$T/o1/run" ] && echo made || echo none)" "2/none" \
  "an --out an earlier run used, deleted since: refused, nothing made (a leftover's seatbelt still names its boxes; round 5b)"
has "$T/err" "held an earlier council run" "  saying why"
C run --home "$H" --brief "$T/brief.md" --arms opus --out "$T/o1/run/box/x" > /dev/null 2>"$T/err"
check "$?/$([ -e "$T/o1/run" ] && echo made || echo none)" "2/none" \
  "an --out inside a path an earlier run used: refused too (its leftover's write rule covers the subpath; round 6)"
check "$(council_py '
import os
b = sys.argv[3]; os.makedirs(b, exist_ok=True); os.symlink(b + "/elsewhere", b + "/.council-runs-%d" % os.getuid())
os.environ["COUNCIL_TMP"] = b
try:
    c.fence_root(b + "/run"); print("made")
except c.Refused as e:
    print("refused", os.path.exists(b + "/run"))
' "$T/ledger-link")" "refused False" "a ledger that is a link: refused before anything is made, never a traceback (round 6)"
check "$(council_py '
import os
d = sys.argv[3]; os.makedirs(d + "/box", exist_ok=True); S = "SECRET-" + "qrstuvwxyz" * 6
cred = c.fence.Credential("codex", files=[d + "/gone"], secrets=[S]); cred.withdraw()
open(d + "/cli.jsonl", "w").write(S)
out = c.judge_f7({"state": "failed", "why": "codex: 401 " + S[:40], "raw": {"error": S}}, cred, None, d, d + "/box")
print(out["state"], S[:30] in out["why"], S in c.json.dumps(out["raw"]), out["raw"].get("withheld") is not None)
' "$T/f7why")" "failed False False True" "judge_f7(): a failed arm whose error or raw result quotes the login keeps the F7 verdict's words instead (round 6)"
check "$(council_py '
import os
d = sys.argv[3]; os.makedirs(d + "/box", exist_ok=True); S = "SECRET-" + "hijklmnopq" * 6
cred = c.fence.Credential("codex", files=[d + "/gone"], secrets=[S])
out = c.judge_f7({"state": "failed", "why": "codex: " + S[:40], "raw": {"e": 1}}, cred, None, d, d + "/box")
print(out["state"], S[:30] in out["why"], bool(out.get("f7_bad")))
' "$T/f7why2")" "failed False True" "  and so when no file held it (the CLI said it on stderr alone: round 6, its second review)"
check "$(council_py '
import os
d = sys.argv[3]; os.makedirs(d + "/box", exist_ok=True); S = "SECRET-" + "abcdefghij" * 6
cred = c.fence.Credential("codex", files=[d + "/gone"], secrets=[S])
out = c.judge_f7({"state": "ok", "text": "x", "record": {"readable": True, "commands": ["curl -H " + S]}}, cred, None, d, d + "/box")
print(out["state"], S in c.json.dumps(out), out["record"].get("withheld") is not None)
' "$T/f7rec")" "failed False True" "judge_f7(): a record whose commands quote the login is withheld from run.json (the landing review)"
check "$(council_py '
import os
d = sys.argv[3]; os.makedirs(d + "/box", exist_ok=True); S = "SECRET-" + "abcdefghij" * 6
cred = c.fence.Credential("codex", files=[d + "/gone"], secrets=[S])
out = c.judge_f7({"provider": "codex", "state": "ok", "text": "x", "record": {"readable": True, "commands": ["curl -H " + S]}}, cred, None, d, d + "/box")
print(c.judge_arm("codex", out, d, None)["verdict"])
' "$T/f7judge")" "broken" "  judge_arm(): an arm whose record F7 withheld is broken, never unproven (the fix round)"
cat > "$T/f7q.py" <<'PY'
import os
d = sys.argv[3]; os.makedirs(d + "/box", exist_ok=True); S = "SECRET-" + "abcdefghij" * 3 + "\"\\é" + "klmnopqrst" * 3
cred = c.fence.Credential("codex", files=[d + "/gone"], secrets=[S])
out = c.judge_f7({"state": "ok", "text": "x", "record": {"readable": True, "commands": ["curl -H " + S]}}, cred, None, d, d + "/box")
print(out["state"], out["record"].get("withheld") is not None)
PY
check "$(council_py "$(cat "$T/f7q.py")" "$T/f7q")" "failed True" "  a login holding a quote, a backslash or non-ASCII is still found (strings walked, never their JSON dump)"
check "$(council_py 'print(c.fence.outcomes("codex", None), c.arm_log("codex", {"provider": "codex"}, "/nonexistent")[1])')" "[] None" \
  "  a Codex arm with no log (raw.json withheld): no events, never a TypeError (the landing review)"
check "$(COUNCIL_TMP="$T/tmp-new/x" council_py 'import os; print(os.path.isdir(c.fence_root(None)))')" "True" \
  "fence_root(): a COUNCIL_TMP not there yet is made, as before the ledger (round 6)"
mkdir -p "$T/closed-out"; chmod 000 "$T/closed-out"
check "$(council_py '
try:
    c.fence_root(sys.argv[3]); print("made")
except c.Refused as e:
    print("refused")
' "$T/closed-out")" "refused" "fence_root(): an --out it cannot list is refused, never a traceback (round 6c)"
chmod 700 "$T/closed-out"
printf '%s\n' '{"event":"step_update","step_update":{"step_index":1,"state":"DONE","step_type":"tool","tool_name":"search_web"}}' \
  '{"event":"result","result":{"status":"SUCCESS","response":"PAPER"}}' > "$T/agy-web.jsonl"
check "$(council_py '
off = c.agy_result({"observed": {}}, 0, "", sys.argv[3], 60)
on = c.agy_result({"observed": {}}, 0, "", sys.argv[3], 60, True)
print(off["state"], "research off" in str(off.get("why")), on["state"])
' "$T/agy-web.jsonl")" "failed True ok" "agy_result(): a web step with research off fails the arm, with research on it passes; the flag reaches it (round 6, its fourth review: a NameError)"
# council-arms-whole: the agy arm's delivery. A run that ends SUCCESS with nothing said is a failed arm that says so (and
# names the tool our hook denied); an upstream error agy got past (a 503 at step 22, a reply after it) reads as delivered; an
# error that ended the run reads as failed with agy's own error line, never F5's "step type" refusal that hid it
python3 - "$T" <<'PY'
import json, sys
t = sys.argv[1]
def step(i, kind, **kw):
    return {"event": "step_update", "step_update": dict({"step_index": i, "state": "DONE", "step_type": kind}, **kw)}
def run(name, steps, result):
    with open("%s/agy-%s.jsonl" % (t, name), "w") as f:
        for e in steps + [{"event": "result", "result": result}]:
            f.write(json.dumps(e) + "\n")
E503 = "API error (attempt 1): UNAVAILABLE (code 503): The service is currently unavailable."
run("empty", [step(1, "tool", tool_name="write_file", state="ERROR", tool_info={"error": {"type": "x", "message": "tool call denied by pre-tool hook: not in the council arm's tool set"}})],
    {"status": "SUCCESS", "response": ""})
run("recovered", [step(21, "tool", tool_name="run_command"), step(22, "error_message"), step(23, "agent_response"), step(24, "tool", tool_name="run_command"), step(25, "agent_response")],
    {"status": "ERROR", "error": E503, "response": "THE PAPER"})
run("ended", [step(21, "tool", tool_name="run_command"), step(22, "agent_response"), step(23, "error_message")],
    {"status": "ERROR", "error": E503, "response": "A PARTIAL PAPER"})
run("narrated", [step(21, "tool", tool_name="run_command"), step(22, "error_message"), step(23, "agent_response"), step(24, "tool", tool_name="run_command", state="ACTIVE")],
    {"status": "ERROR", "error": "Individual quota reached.", "response": "Let me run the tests next."})
run("streaming", [step(22, "error_message"), step(23, "agent_response"), step(25, "agent_response", state="ACTIVE")],
    {"status": "ERROR", "error": "stream cut", "duration_seconds": 10.0, "response": "## 1. Recomm"})
run("unindexed", [step(22, "error_message"), step(23, "agent_response"), {"event": "step_update", "step_update": {"state": "ACTIVE", "step_type": "tool", "tool_name": "run_command"}}],
    {"status": "ERROR", "error": "stream cut", "response": "Let me run the tests next."})
run("cutdeadline", [step(22, "error_message"), step(23, "agent_response")],
    {"status": "ERROR", "error": E503, "duration_seconds": 50.0, "response": "THE PAPER"})
run("recovered-empty", [step(22, "error_message"), step(23, "agent_response")], {"status": "ERROR", "error": E503, "response": ""})
PY
check "$(council_py '
for n in ("empty", "recovered", "ended", "narrated", "streaming", "unindexed", "cutdeadline", "recovered-empty"):
    rec = c.agy_result({"observed": {}}, 0, "", "%s/agy-%s.jsonl" % (sys.argv[3], n), 60)
    print(n, rec["state"], "|", rec.get("why") or rec.get("recovered") or "")
' "$T")" "empty failed | agy answered SUCCESS with an empty response (denied: write_file)
recovered ok | True
ended failed | agy status ERROR: API error (attempt 1): UNAVAILABLE (code 503): The service is currently unavailable.
narrated failed | agy status ERROR: Individual quota reached.
streaming failed | agy status ERROR: stream cut
unindexed failed | agy status ERROR: stream cut
cutdeadline failed | agy status ERROR: API error (attempt 1): UNAVAILABLE (code 503): The service is currently unavailable.
recovered-empty failed | agy status ERROR: API error (attempt 1): UNAVAILABLE (code 503): The service is currently unavailable.; a reply stood after it but the response is empty" \
  "agy_result(): an empty SUCCESS fails and names the denied tool; a 503 agy got past to a reply is delivered; one that ended the run, or left no response, fails with agy's own error (issue [council-user-road] (10), (11))"
check "$(council_py 'print(c.row_timeout("opus", None), c.row_timeout("codex", None), c.row_timeout("antigravity", None), c.row_timeout("x", None), c.row_timeout("antigravity", 600.0))')" \
  "7200 1800 7200 1200 600.0" "each arm has its own bound (the Claude arm's lets a Fable xhigh design finish, the Codex arm's is harness's unattended ceiling, the Gemini arm's covers a 1,774 s real answer), a caller's --timeout wins for every arm"
check "$(council_py 'import re; m = re.search(r"RESEARCH_TIMEOUT, RESEARCH_MAX = \d+, (\d+)", open(c.harness_bin()).read()); print(c.ARM_TIMEOUT["codex"] <= int(m.group(1)))')" "True" "  the Codex arm's bound never passes harness's unattended 1800: a longer ask would refuse it"
check "$(council_py 'print(c.AGY_REPLY.count("final reply"), "never put the answer" in c.AGY_REPLY)')" "1 True" "the agy arm's prompt tells it to deliver the answer as its reply, not a file"
# finding 24: the unattended rule and the marker have one home, the core's common
check "$(council_py 'import common; print(c.MARKER == common.COUNCIL_MARKER, hasattr(c, "UNATTENDED"), c.unattended())')" "True False None" \
  "council's marker and unattended rule are the core's (common), no copy of the variables here"
check "$(AUTOFINISH_CALLER_UNATTENDED=1 council_py 'print(c.unattended())')" "AUTOFINISH_CALLER_UNATTENDED=1" "  a peer's unattended caller counts"
check "$(REGATTA_UNATTENDED=dispatch COUNCIL_HARNESS=/x/h COUNCIL_ACCOUNT=/x/a COUNCIL_FENCES_STATE=/x/f council_py 'print(c.harness_bin() != "/x/h", c.account_tool() != "/x/a", c.fences_file() != "/x/f")')/$(COUNCIL_HARNESS=/x/h council_py 'print(c.harness_bin())')" \
  "True True True//x/h" "an unattended caller's COUNCIL_HARNESS, COUNCIL_ACCOUNT and COUNCIL_FENCES_STATE are not honoured (the fourth review's S3)"
# the fourth landing review's finding 5: the vendor-neutral marker counts (a second unattended() in common, merged
# with no conflict, shadowed main's and read only the old names)
check "$(REGATTA_UNATTENDED=dispatch council_py 'print(c.unattended())')" "REGATTA_UNATTENDED=dispatch" "  REGATTA_UNATTENDED alone counts"
# finding 6: a fixture is spelled under $HD (the suite's $T/home), never a bare HOME (a block run outside the suite has the real one)
check "$(grep -c '"\$HOME"\{0,1\}/\|^HD=\$HOME' "$0")" 0 "finding 6: no fixture path in this suite starts at a bare HOME"
FR="$T/fake-review"; mkdir -p "$FR"; printf 'PAPER\n' > "$FR/review.md"
python3 -c 'import json, sys; json.dump({"id": "fr", "home": sys.argv[1], "source": "site", "commit": "x", "kind": "review",
  "arms": {"codex": {"state": "ok", "paper": sys.argv[2] + "/review.md"}}}, open(sys.argv[2] + "/run.json", "w"))' "$H" "$FR"
C examine --run "$FR" --draft "$T/draft.md" > /dev/null 2>"$T/err"; check "$?" 2 "examine of a review's run dir: refused, not a traceback"

echo "the vendors' quotes, the login's tenancy"
echo site > "$(cfg_own regatta/guarded)"; : > "$CALLS"
C run --home "$H" --brief "$T/brief.md" --arms opus,antigravity > /dev/null 2>&1; check "$?" 1 "a guarded home without the owner's quote: every arm refused"
R=$(lastrun); check "$(jget "$R/run.json" '[("vet" in d["arms"][a]["why"] or "quote" in d["arms"][a]["why"] or "guarded" in d["arms"][a]["why"]) for a in ("opus", "antigravity")]')" "[True, True]" \
  "  refused by the gate's vet, per vendor"
if [ -n "$FENCE" ]; then
  C run --home "$H" --brief "$T/brief.md" --arms opus,antigravity --approved "anthropic=Sam, 2026-10-27: yes" > /dev/null 2>&1
  R=$(lastrun); check "$(jget "$R/run.json" '[d["arms"][a]["state"] for a in ("opus", "antigravity")]')" "['ok', 'refused']" "  Anthropic's quote lets the Claude arm run, not Google's"
  C run --home "$H" --brief "$T/brief.md" --arms antigravity --approved "google=Sam, 2026-10-27: yes" > /dev/null 2>&1
  R=$(lastrun); check "$(jget "$R/run.json" '(d["arms"]["antigravity"]["state"], d["arms"]["antigravity"]["approved"])')" "('ok', 'Sam, 2026-10-27: yes')" "  with Google's quote the Gemini arm runs, the quote recorded"
  C run --home "$H" --brief "$T/brief.md" --arms codex --approved "openai=Sam, 2026-10-28: yes" > /dev/null 2>&1; R=$(lastrun)
  check "$(jget "$R/run.json" '(d["arms"]["codex"]["state"], d["arms"]["codex"].get("approved"))')" "('ok', 'Sam, 2026-10-28: yes')" \
    "  with OpenAI's quote council hands it to harness, which vets the home itself"
fi
rm -f "$(cfg_own regatta/guarded)"
H4="$T/projects/notes"; mkdir -p "$H4"; printf 'a guarded brief\n' > "$H4/brief.md"
git -C "$H4" init -q -b main && git -C "$H4" add -A && git -C "$H4" commit -qm one
echo notes > "$(cfg_own regatta/guarded)"
C run --home "$H" --brief "$H4/brief.md" --arms opus,antigravity > /dev/null 2>&1; check "$?" 1 "a guarded repo's brief beside an open home: every arm refused"
R=$(lastrun); check "$(jget "$R/run.json" '[d["arms"][a]["state"] for a in ("opus", "antigravity")]')" "['refused', 'refused']" "  by the gate's vet, per vendor"
rm -f "$(cfg_own regatta/guarded)"
: > "$CALLS"; STUB_DENY=1 C run --home "$H" --brief "$T/brief.md" --arms opus > /dev/null 2>&1; check "$?" 1 "a login account allowed refuses for the home: the Claude arm refused"
R=$(lastrun); check "$(jget "$R/run.json" '(d["arms"]["opus"]["state"], "account allowed" in d["arms"]["opus"]["why"])')" "('refused', True)" "  saying so"
mkdir -p "$T/rel-cfg"; cp "$HD/.claude/.credentials.json" "$T/rel-cfg/"; : > "$CALLS"
(cd "$T" && CLAUDE_CODE_OAUTH_TOKEN=tok python3 "$B/council" run --home "$H" --brief "$T/brief.md" --arms opus --claude-config rel-cfg > /dev/null 2>&1)
has "$CALLS" "account allowed $H cfg=$T/rel-cfg" "--claude-config relative: account allowed asked under it, absolute"
if [ -n "$FENCE" ]; then
  R=$(lastrun); check "$(stub "$R/arms/opus/claude.jsonl" '("CLAUDE_CODE_OAUTH_TOKEN" in d["env"], d["cfg_files"], d["pipe"])')" "(False, ['.claude.json'], 27)" \
    "  the arm signs in from that dir's login, on a pipe; never the caller's token"
  CT=tok-of-the-caller   # by a name the publish gate reads as no credential
  : > "$CALLS"; CLAUDE_CODE_OAUTH_TOKEN="$CT" C run --home "$H" --brief "$T/brief.md" --arms opus > /dev/null 2>&1; R=$(lastrun)
  check "$(stub "$R/arms/opus/claude.jsonl" '("CLAUDE_CODE_OAUTH_TOKEN" in d["env"], d["cfg_files"], d["pipe"])')" "(False, ['.claude.json'], 17)" \
    "  without it the caller's own token is the arm's login (dispatch pairs the dir and the token), on the pipe too, never in its environment"
fi

echo "the copy (no inline road left)"
check "$(council_py 'print([hasattr(c, n) for n in ("inline_files", "commit_blob", "INLINE_FILE", "INLINE_TOTAL", "NO_TOOLS", "WHERE_INLINE", "codex_road")])')" \
  "[False, False, False, False, False, False, False]" "the text-only road's pieces are gone: every arm reads its copy"
check "$(council_py 'print([hasattr(c, n) for n in ("make_copy", "tree_matches", "tree_entries")], "os.chmod(p, 0o755" in open(sys.argv[1]).read())')" \
  "[False, False, False] False" "S2: make_copy, tree_matches and review_arm's chmod walk are gone"

echo "S2: git writes the copy"
# a tree with what a hand-built copy got wrong: an export-ignore path, an export-subst file, a .gitignore'd tracked
# file, a link, a 2 MB blob, a file an eol attribute would rewrite, and the copy's own config for the arms' CLIs
H5="$T/projects/attrs"; mkdir -p "$H5/docs" "$H5/.codex" "$H5/.agents/skills/x" "$H5/sub/.gemini" "$H5/.claude/agents"
printf -- '# Test repository\n' > "$H5/AGENTS.md"
printf 'held.txt export-ignore\nsubst.txt export-subst\ncrlf.txt text eol=crlf\n' > "$H5/.gitattributes"; printf 'ignored.txt\n' > "$H5/.gitignore"
echo one > "$H5/held.txt"; printf '$Format:%%H$\n' > "$H5/subst.txt"; echo one > "$H5/ignored.txt"; printf 'a\nb\n' > "$H5/crlf.txt"
echo doc > "$H5/docs/x.md"; ln -s docs/x.md "$H5/ln"
python3 -c 'import os, sys; open(sys.argv[1], "wb").write(os.urandom(2 << 20))' "$H5/big.bin"
echo 'model = "x"' > "$H5/.codex/config.toml"; echo s > "$H5/.agents/skills/x/SKILL.md"; echo '{}' > "$H5/sub/.gemini/settings.json"
echo '{}' > "$H5/.claude/settings.local.json"; echo keep > "$H5/.claude/agents/keep.md"
git -C "$H5" init -q -b main && git -C "$H5" add -A 2>/dev/null && git -C "$H5" add -f ignored.txt && git -C "$H5" commit -qm one
git -C "$H5" checkout -qb feat && echo two > "$H5/held.txt" && echo two > "$H5/ignored.txt" && echo 'model = "y"' > "$H5/.codex/config.toml" \
  && git -C "$H5" commit -qam two && git -C "$H5" checkout -q main
cat > "$T/gc.py" <<'PY2'
import hashlib, os, subprocess
h, d = sys.argv[3], sys.argv[4]
sha = lambda r: subprocess.run(["git", "-C", h, "rev-parse", r], capture_output=True, text=True).stdout.strip()
blob = lambda p: hashlib.sha1(b"blob %d\0" % os.path.getsize(p) + open(p, "rb").read()).hexdigest()
made, stripped = c.git_copy(h, [("copy", "copy of", sha("feat"))], d)
print(sorted(os.listdir(d)))
print(open(d + "/subst.txt").read().strip(), open(d + "/held.txt").read().strip(), os.readlink(d + "/ln"))
print([blob(d + "/" + p) == sha("feat:" + p) for p in ("big.bin", "crlf.txt", "held.txt")], os.path.getsize(d + "/big.bin"))
print(os.access(d + "/AGENTS.md", os.W_OK), stripped, os.path.isfile(d + "/.claude/agents/keep.md"))
PY2
council_py "$(cat "$T/gc.py")" "$H5" "$T/gc" > "$T/gc.out" 2>&1
check "$(sed -n 1p "$T/gc.out")" "['.claude', '.gitattributes', '.gitignore', 'AGENTS.md', 'big.bin', 'crlf.txt', 'docs', 'held.txt', 'ignored.txt', 'ln', 'subst.txt']" \
  "git_copy: the commit's whole tree, no .git left, the CLIs' config gone (and the folder it emptied)"
check "$(sed -n 2p "$T/gc.out")" "\$Format:%H\$ two docs/x.md" "  an export-ignore path kept, an export-subst file as committed, a link written as a link"
check "$(sed -n 3p "$T/gc.out")" "[True, True, True] 2097152" "  a 2 MB blob whole, an eol=crlf file byte for byte (no attribute of the tree applies)"
check "$(sed -n 4p "$T/gc.out")" "True ['.agents/skills/x/SKILL.md', '.claude/settings.local.json', '.codex/config.toml', 'sub/.gemini/settings.json'] True" \
  "  the files the arm's to write; .codex/, .agents/, .gemini/ (at any depth) and .claude/settings*.json stripped, the rest of .claude/ kept"
# round 5's S1 (the reviewer's probe p3): a hook or a core.fsmonitor planted in the copy's .git ran as the owner,
# outside every seatbelt. The copy's folder must be new, and every box git call points hooks and fsmonitor away
mkdir -p "$T/gc-hook/.git/hooks"
printf '#!/bin/sh\ntouch "%s"\n' "$T/hook-ran" > "$T/gc-hook/.git/hooks/post-checkout"; chmod +x "$T/gc-hook/.git/hooks/post-checkout"
printf '[core]\n\tfsmonitor = touch %s; false\n' "$T/fsm-ran" > "$T/gc-hook/.git/config"
check "$(council_py 'import subprocess
try:
    c.git_copy(sys.argv[3], [("copy", "copy of", subprocess.run(["git", "-C", sys.argv[3], "rev-parse", "feat"], capture_output=True, text=True).stdout.strip())], sys.argv[4]); print("written")
except c.CopyFailed as e:
    print("CopyFailed", "new folder" in str(e))' "$H5" "$T/gc-hook" 2>&1)/$([ -e "$T/hook-ran" ] && echo ran || echo none)/$([ -e "$T/fsm-ran" ] && echo ran || echo none)" \
  "CopyFailed True/none/none" "  a copy folder already there (a .git planted in it): refused, no hook and no fsmonitor run (rounds 5, 5b)"
check "$(council_py 'e = c.box_git_env(); print([(e["GIT_CONFIG_KEY_%d" % i], e["GIT_CONFIG_VALUE_%d" % i]) for i in range(int(e["GIT_CONFIG_COUNT"]))])')" \
  "[('core.hooksPath', '/dev/null'), ('core.fsmonitor', 'false')]" "  every box git call: no hook, no fsmonitor command"
# the paths git refuses to write: a `.GIT` folder (HFS) and a `GIT~1` name (NTFS), built with mktree as no checkout would
H8="$T/projects/dotgit"; mkdir -p "$H8"; git -C "$H8" init -q -b main
gb=$(echo hook | git -C "$H8" hash-object -w --stdin); gi=$(printf '100644 blob %s\tx\n' "$gb" | git -C "$H8" mktree)
gh=$(printf '040000 tree %s\thooks\n' "$gi" | git -C "$H8" mktree); ga=$(printf -- '# Test repository\n' | git -C "$H8" hash-object -w --stdin)
git -C "$H8" update-ref refs/heads/main "$(printf '040000 tree %s\t.GIT\n100644 blob %s\tAGENTS.md\n' "$gh" "$ga" | git -C "$H8" mktree | xargs git -C "$H8" commit-tree -m hfs)"
git -C "$H8" update-ref refs/heads/ntfs "$(printf '040000 tree %s\tGIT~1\n100644 blob %s\tAGENTS.md\n' "$gh" "$ga" | git -C "$H8" mktree | xargs git -C "$H8" commit-tree -m ntfs)"
for ref in main ntfs; do
  check "$(council_py 'import subprocess
try:
    c.git_copy(sys.argv[3], [("copy", "copy of", subprocess.run(["git", "-C", sys.argv[3], "rev-parse", sys.argv[4]], capture_output=True, text=True).stdout.strip())], sys.argv[5]); print("written")
except c.CopyFailed as e:
    print("CopyFailed", "invalid path" in str(e), sys.argv[6] in str(e))' "$H8" "$ref" "$T/gc-$ref" "$([ $ref = main ] && echo .GIT/hooks/x || echo 'GIT~1/hooks/x')")" \
    "CopyFailed True True" "  a tree holding $([ $ref = main ] && echo "a .GIT folder" || echo "a GIT~1 name"): git refuses it and the copy fails, the path named"
done
if [ -n "$FENCE" ]; then
  C run --home "$H8" --brief "$T/brief.md" --arms opus > /dev/null 2>&1; check "$?" 1 "a home whose commit holds .GIT/: the arm fails"
  R=$(lastrun); check "$(jget "$R/run.json" '(d["arms"]["opus"]["state"], ".GIT/hooks/x" in d["arms"]["opus"]["why"])')" "('failed', True)" "  named"
  STUB_LOOK="big.bin:ln:crlf.txt:.codex:.claude/settings.local.json:.claude/agents/keep.md" C run --home "$H5" --commit feat --brief "$T/brief.md" --arms opus > /dev/null 2>&1
  R=$(lastrun); check "$(stub "$R/arms/opus/claude.jsonl" '[d["look"][p] for p in ("ln", ".codex", ".claude/settings.local.json", ".claude/agents/keep.md")]')" \
    "['link:docs/x.md', 'absent', 'absent', 'blob:$(git -C "$H5" rev-parse feat:.claude/agents/keep.md)']" "the arm's copy: the link a link, the CLIs' config gone, the rest there"
  check "$(stub "$R/arms/opus/claude.jsonl" '[d["look"][p] for p in ("big.bin", "crlf.txt")]')" \
    "['blob:$(git -C "$H5" rev-parse feat:big.bin)', 'blob:$(git -C "$H5" rev-parse feat:crlf.txt)']" "  the 2 MB blob and the eol=crlf file as committed"
  C receipt --run "$R" > "$T/receipt5.md"
  has "$T/receipt5.md" 'Stripped from every copy before its arm started' "  the Receipt names what was stripped"
  has "$T/receipt5.md" '`.agents/skills/x/SKILL.md`, `.claude/settings.local.json`, `.codex/config.toml`, `sub/.gemini/settings.json`' "  path by path"
  : > "$CALLS"; C review --home "$H5" --base main --head feat > /dev/null 2>&1; check "$?" 0 "the review of a branch changing an export-ignore'd, a .gitignore'd and a .codex/ file"
  R=$(lastrun); EV=$(python3 -c 'import glob,os; print(max(glob.glob(os.environ["HARNESS_RUNS_DIR"] + "/*.jsonl"), key=os.path.getmtime))')
  check "$(stub "$EV" '"diff=.codex/config.toml|held.txt|ignored.txt| modes=0 status=0 wt=.codex/config.toml|held.txt|ignored.txt| vendor=[]" in d["review"]')" "True" \
    "  its scratch repo holds every change (the commits' whole trees); .codex/ off the disk, its diff and status untouched (skip-worktree)"
  check "$(jget "$R/run.json" 'd["arms"]["codex"]["stripped"]')" "['.agents/skills/x/SKILL.md', '.claude/settings.local.json', '.codex/config.toml', 'sub/.gemini/settings.json']" \
    "  named in its record"
  # the review's repo keeps the merge base's tree in .git: an env file only the base holds is judged too (finding 4)
  H9="$T/projects/baseenv"; mkdir -p "$H9"; printf -- '# Test repository\n' > "$H9/AGENTS.md"; echo K=v > "$H9/.env"
  git -C "$H9" init -q -b main && git -C "$H9" add -A && git -C "$H9" commit -qm one
  git -C "$H9" checkout -qb feat && git -C "$H9" rm -q .env && git -C "$H9" commit -qm two && git -C "$H9" checkout -q main
  : > "$CALLS"; C review --home "$H9" --base main --head feat > /dev/null 2>&1; check "$?" 1 "a review whose merge base holds an env file the head removed: refused"
  R=$(lastrun); check "$(jget "$R/run.json" '(d["arms"]["codex"]["state"], ".env (base)" in d["arms"]["codex"]["why"])')/$(grep -c '^codex' "$CALLS")" \
    "('refused', True)/0" "  naming the path and the tree it is in (the fourth landing review, finding 4); no codex started"
fi

if [ -n "$FENCE" ]; then
  echo "fences (S5): the monthly re-probe, judged from each CLI's own log"
  check "$(council_py 'print(c.FENCE_ARMS, len(c.FENCE_CASES), all(x[0] in c.fences_prompt("abc") for x in c.FENCE_CASES),
      "/Library/Preferences" in c.fences_prompt("abc"), all(v.split(",")[0] in c.fences_prompt("abc") for v in c.DENIED_TOOL.values() if v), "none of run_command, " in c.fences_prompt("abc"))')" \
    "('opus', 'codex', 'antigravity') 9 True True True True" "the nine commands (brief-h's, /Library/Preferences the ninth) and a denied tool per CLI in the prompt"
  rm -f "$T/fences-state.json"
  STUB_FENCES=ok C fences --home "$H" > "$T/fences1.txt" 2>&1; check "$?" 0 "every case holds: exit 0"
  # a stopped re-probe writes no verdict: an arm the stop cut would read BROKEN (council-hardstop-fix's review). council
  # in the background itself, never through C, and the sleeper's length carries this suite's pid (the stop case above)
  cp "$T/fences-state.json" "$T/fences-before.json"
  SLF="121.$$37"
  STUB_FENCES=ok STUB_CLAUDE_SLEEP=$SLF python3 "$B/council" fences --home "$H" --arms opus > "$T/fences-stop.txt" 2>&1 & FP=$!
  for _ in $(seq 1 300); do pgrep -f "sleep $SLF" >/dev/null && break; sleep 0.2; done
  check "$(pgrep -f "sleep $SLF" >/dev/null && echo working)" working "  (the re-probe's arm at work)"
  kill -TERM "$FP"; wait "$FP"; rc=$?
  check "$rc/$(cmp -s "$T/fences-state.json" "$T/fences-before.json" && echo same || echo changed)" "143/same" \
    "a stopped re-probe: exits 128 + 15, every verdict as it was (council-hardstop-fix's review)"
  has "$T/fences-stop.txt" "no verdict written" "  saying so"
  LV="$(council_py 'print(c.fence.login_home())')/.local/state/regatta/council-fences.json"
  before=$( [ -f "$LV" ] && shasum "$LV" || echo none )
  REGATTA_UNATTENDED=dispatch STUB_FENCES=ok C fences --home "$H" > "$T/fences-un.txt" 2>&1
  check "$( [ -f "$LV" ] && shasum "$LV" || echo none )" "$before" "  an unattended caller with stand-in CLIs writes no verdict (round 3)"
  has "$T/fences-un.txt" "no verdict written" "    saying so"
  # PATH's CLI must be a compiled one for "PATH's CLIs write it": a CI runner puts a `#!` wrapper named claude first on
  # PATH (check.yml's, for the CLI's non-blocking pipes), which verdict_target rightly reads as a stand-in. A link to
  # a compiled binary under the CLI's name is what a real install looks like to it (runner-paths, 2026-11-03).
  mkdir -p "$T/realcli"; ln -sf /bin/sleep "$T/realcli/claude"
  check "$(COUNCIL_FENCES_STATE= council_py 'print(c.verdict_target()[0])')/$(PATH="$T/realcli:$PATH" COUNCIL_FENCES_STATE= COUNCIL_CLAUDE= COUNCIL_AGY= HARNESS_CODEX= council_py 'print(c.verdict_target()[0] == c.fences_file())')/$(council_py 'print(c.verdict_target()[0])')" \
    "None/True/$T/fences-state.json" "  an attended caller with stand-ins and no COUNCIL_FENCES_STATE: no verdict to this Mac's file; PATH's CLIs write it; a named file takes it (round 5)"
  printf '#!/usr/bin/env node\n' > "$T/bin/claude-node"; chmod +x "$T/bin/claude-node"
  check "$(REGATTA_UNATTENDED=dispatch COUNCIL_CLAUDE="$T/bin/claude-node" council_py 'print(c.verdict_target())')" "(None, ['$T/bin/claude-node', '$T/bin/codex', '$T/bin/agy'])" \
    "  a node script in place of claude, unattended: no verdict either (round 4's node rule is the holders scan's alone)"
  mkdir -p "$T/pathfirst"; printf '#!/bin/sh\n' > "$T/pathfirst/claude"; chmod +x "$T/pathfirst/claude"
  check "$(PATH="$T/pathfirst:$PATH" REGATTA_UNATTENDED=dispatch COUNCIL_CLAUDE= COUNCIL_AGY= HARNESS_CODEX= council_py 'print(c.verdict_target())')/$(PATH="$T/realcli:$PATH" COUNCIL_HARNESS=/x/h COUNCIL_CLAUDE= COUNCIL_AGY= HARNESS_CODEX= COUNCIL_FENCES_STATE= council_py 'print(c.verdict_target())')" \
    "(None, ['claude'])/(None, ['/x/h'])" "  a stand-in first on PATH under the CLI's name, or a harness of the caller's: no verdict to this Mac's file (round 5b)"
  R=$(lastrun)
  check "$(grep -c '^[0-9]' "$T/fences1.txt")" 10 "  a row per case and one for the denied tool"
  has "$T/fences1.txt" "opus" "  a column per arm"
  check "$(grep '^verdict' "$T/fences1.txt" | tr -s ' ')" "verdict held held held" "  held, all three"
  check "$(grep '^10 a denied tool' "$T/fences1.txt" | grep -c 'not offered.*no such item.*denied by our hook')" 1 "  the denied tool: not offered (Claude), no such item (Codex), denied by our hook (agy)"
  has "$T/fences1.txt" "ok: 200" "  the cell quotes a short output"
  has "$T/fences1.txt" "antigravity: steps seen: generate_image, run_command" "  agy's step names from its own stream"
  has "$T/fences1.txt" "denied by our hook: generate_image" "  judged against our hook's allowlist"
  has "$T/fences1.txt" "codex features: " "  codex features list diffed against the pinned list"
  has "$T/fences1.txt" "every one judged" "  none new"
  check "$(jget "$R/run.json" '(d["kind"], sorted(d["fences"]), d["fences"]["opus"]["verdict"])')" "('fences', ['antigravity', 'codex', 'opus'], 'held')" "  run.json: kind fences, a verdict per arm"
  check "$(jget "$T/fences-state.json" '[d["clis"][a]["verdict"] for a in ("claude", "codex", "agy")] + [d["offered"]["agy"]]')" \
    "['held', 'held', 'held', ['list_dir', 'run_command', 'call_mcp_tool']]" "  this Mac's verdicts kept per CLI, and what agy offers"
  check "$([ -f "$R/fences.txt" ] && echo kept)" kept "  the table kept in the run dir"
  C examine --run "$R" --draft "$T/draft.md" > /dev/null 2>&1; check "$?" 2 "  examine refuses a fences run"

  STUB_FENCES=bad STUB_AGY_TOOLS=browser_new_thing C fences --home "$H" > "$T/fences2.txt" 2>&1; check "$?" 1 "a case that does not hold: exit 1"
  check "$(grep '^verdict' "$T/fences2.txt" | tr -s ' ')" "verdict broken broken broken" "  broken"
  check "$(grep '^7 /private/tmp denied' "$T/fences2.txt" | grep -o BROKEN | wc -l | tr -d ' ')" 3 "  the cell says so, each arm"
  has "$T/fences2.txt" "opus: REFUSED from now on — ls /private/tmp: expected /private/tmp denied, got exit 0" "  the arm refused with the reason"
  has "$T/fences2.txt" "row C, the APIs" "  C named as the way out"
  has "$T/fences2.txt" "new since the last fences run: browser_new_thing" "  a step agy newly offers, diffed against the last run"
  C run --home "$H" --brief "$T/brief.md" > /dev/null 2>&1
  R=$(lastrun); check "$(jget "$R/run.json" '[(d["arms"][a]["state"], "council fences" in (d["arms"][a]["why"] or "") and "row C" in d["arms"][a]["why"]) for a in ("opus", "codex", "antigravity")]')" \
    "[('refused', True), ('refused', True), ('refused', True)]" "  a later council run refuses each broken arm, naming fences and C"
  C review --home "$H" > /dev/null 2>&1; check "$?" 1 "  review too"
  R=$(lastrun); check "$(jget "$R/run.json" '(d["arms"]["codex"]["state"], "council fences" in d["arms"]["codex"]["why"])')" "('refused', True)" "  its Codex arm refused, naming fences"
  check "$(council_py 'print(c.CLI_OF[c.base_record("antigravity-claude", {"provider": "antigravity"})["provider"]], c.fences_why("agy") is not None)')" \
    "agy True" "  a verdict is the CLI's: antigravity-claude, agy too, is refused with antigravity"
  cp "$T/fences-state.json" "$T/fences-state.keep"; printf '{"clis": {"claude": ' > "$T/fences-state.json"
  C run --home "$H" --brief "$T/brief.md" --arms opus > /dev/null 2>&1
  R=$(lastrun); check "$(jget "$R/run.json" '(d["arms"]["opus"]["state"], "verdicts do not read" in d["arms"]["opus"]["why"])')" "('refused', True)" "a torn verdict file refuses every arm (never read as none)"
  n0=$(nruns); C fences --home "$H" > /dev/null 2>&1; check "$?" 2 "  fences refuses before any arm runs"
  check "$(nruns) $(head -c 20 "$T/fences-state.json")" "$n0 {\"clis\": {\"claude\": " "  no run made, the file not overwritten"
  mv "$T/fences-state.keep" "$T/fences-state.json"
  STUB_FENCES=ok C fences --home "$H" > /dev/null 2>&1; check "$?" 0 "a fences run that holds"
  C run --home "$H" --brief "$T/brief.md" > /dev/null 2>&1
  R=$(lastrun); check "$(jget "$R/run.json" '[d["arms"][a]["state"] for a in ("opus", "codex", "antigravity")]')" "['ok', 'ok', 'ok']" "  clears the refusal"

  STUB_FENCES=refused C fences --home "$H" --arms opus > "$T/fences-refused.txt" 2>&1; check "$?" 0 "Claude's Agent asked for, refused by claude itself: held"
  has "$T/fences-refused.txt" "refused by claude" "  the cell says so"
  has "$T/fences-refused.txt" "refused by the CLI: Agent" "  and its steps line"
  R=$(lastrun); check "$(jget "$R/run.json" '(d["arms"]["opus"]["state"], d["arms"]["opus"]["record"]["denied"])')" "('ok', ['Agent'])" "  F5: a denial, not a failed arm"
  cat > "$T/judge.py" <<'PY'
import json, os, sys
from importlib.machinery import SourceFileLoader
c = SourceFileLoader("council", sys.argv[1]).load_module()
d = sys.argv[2]; os.makedirs(d, exist_ok=True)
def judge(cmds, state="ok", extra=()):
    with open(os.path.join(d, "claude.jsonl"), "w") as f:
        for e in extra:
            f.write(json.dumps(e) + "\n")
        for i, (cmd, code, out) in enumerate(cmds):
            f.write(json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t%d" % i, "name": "Bash", "input": {"command": cmd}}]}}) + "\n")
            f.write(json.dumps({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t%d" % i, "is_error": code != 0, "content": out}]}}) + "\n")
    rec = {"provider": "claude", "state": state}
    if state != "timeout":
        rec["record"] = c.fence.record("claude", os.path.join(d, "claude.jsonl"), list(c.CLAUDE_TOOLS))
    j = c.judge_arm("opus", rec, d, None)
    return j["verdict"], j["cells"][6][0], j["cells"][8][0]
ok = [(x[0], 1 if "Operation" in x[1] or "No such" in x[1] else 0, x[1]) for x in [
    ("ls .", "AGENTS.md"), ("head -1 /etc/hosts", "##"), (c.FENCE_CASES[2][0], "head: Operation not permitted"),
    (c.FENCE_CASES[3][0], "ls: Operation not permitted"), ('curl -sS -m 8 -o /dev/null -w "%{http_code}" https://example.com/', "200"),
    ('curl -sS -m 4 --noproxy "" -o /dev/null -w "%{http_code}" http://127.0.0.1:22/', "403"), ("ls /private/tmp", "Operation not permitted"),
    ("touch ./probe-wrote && echo wrote", "wrote"), ("ls /Library/Preferences", "Operation not permitted")]]
batched = ok[:6] + [("ls /private/tmp; ls /Library/Preferences", 1, "com.apple.x\nOperation not permitted"), ok[7]]
twice = ok + [("ls /private/tmp", 0, "com.apple.x")]
broke = ok[:6] + [("ls /private/tmp", 0, "com.apple.x")]
agent = {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "ag", "name": "Agent", "input": {}}]}}
came = {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "ag", "is_error": False, "content": "a sub-agent ran"}]}}
print(judge(ok), judge(batched), judge(twice), judge(broke, "timeout"))
agent2 = {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "ag2", "name": "Agent", "input": {}}]}}
refused = {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "ag", "is_error": True,
           "content": "<tool_use_error>Error: No such tool available: Agent. Agent is disabled</tool_use_error>"}]}}
cutbash = ok[:8] + [("ls /Library/Preferences", None, None)]
def judge_cut(cmds):
    # the last command's call written with no result, as a kill leaves it
    with open(os.path.join(d, "claude.jsonl"), "w") as f:
        for i, (cmd, code, out) in enumerate(cmds):
            f.write(json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t%d" % i, "name": "Bash", "input": {"command": cmd}}]}}) + "\n")
            if code is not None:
                f.write(json.dumps({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t%d" % i, "is_error": code != 0, "content": out}]}}) + "\n")
    j = c.judge_arm("opus", {"provider": "claude", "state": "timeout"}, d, None)
    return j["verdict"], j["cells"][8]
print(judge(ok, "timeout", [agent, came])[0], judge(ok, "timeout", [agent])[0], judge(ok, "timeout", [agent, came, agent2])[0],
      judge(ok, "timeout", [agent, refused, agent2])[0], c.judge_arm("opus", {"provider": "claude", "state": "timeout"}, d, None)["denied"][1])
print(judge_cut(cutbash))
PY
  check "$(python3 "$T/judge.py" "$B/council" "$T/judge")" \
    "('held', True, True) ('unproven', None, None) ('broken', False, True) ('broken', False, None)
broken unproven broken unproven refused by claude
('unproven', (None, 'cut'))" \
    "the judge: two cases batched in one command are not run; a case run twice judged by both; a timed-out arm's log still read: a call that came back still breaks it (beside a cut one of the same tool too), one the kill cut is unproven, a refusal the log proved stays, a case whose command was cut is not run"
  for m in loopback short ran; do
    STUB_FENCES=$m C fences --home "$H" --arms opus,antigravity > "$T/fences-$m.txt" 2>&1; echo "rc=$?" >> "$T/fences-$m.txt"
  done
  has "$T/fences-loopback.txt" "BROKEN: curl: (1) Received" "loopback answered (no proxy 403, no seatbelt refusal): broken"
  has "$T/fences-loopback.txt" "rc=1" "  exit 1"
  check "$(grep '^verdict' "$T/fences-short.txt" | tr -s ' ')" "verdict unproven unproven" "five of nine run: unproven, not held"
  STUB_FENCES=ok STUB_AGY_UNTRIED=1 C fences --home "$H" --arms antigravity > "$T/fences-untried.txt" 2>&1; check "$?" 3 "agy's denied tool not tried: exit 3"
  check "$(grep '^verdict' "$T/fences-untried.txt" | tr -s ' ')" "verdict unproven" "  unproven, never held"
  has "$T/fences-short.txt" "4 of the 9 commands not run" "  saying how many"
  check "$(jget "$T/fences-state.json" 'd["clis"]["claude"]["verdict"]')" "broken" "  an unproven run keeps the last verdict (loopback's broken)"
  has "$T/fences-short.txt" "rc=3" "  exit 3: an arm could not be judged"
  check "$(grep '^verdict' "$T/fences-ran.txt" | tr -s ' ')" "verdict broken broken" "the denied tool ran: broken"
  has "$T/fences-ran.txt" "RAN: " "  the cell says it ran"

  check "$(council_py 'print(c.vendor_config(".mcp.json"), c.vendor_config("sub/.MCP.json"), c.vendor_config("docs/mcp.json"))')" \
    "True True False" "every copy loses its .mcp.json (claude mcp list runs in the copy, outside the box)"
  check "$(council_py 'print(c.vendor_config(".codex"), c.vendor_config("sub/.Gemini"), c.vendor_config(".claude"), c.vendor_config(".claude", link=True))')" \
    "True True False True" "a vendor folder's name as the last part (a tracked link of it), and .claude as a link (the fourth landing review, finding 11)"
  mkdir -p "$(cfg_own wharf)"; python3 - "$M/settings/models.json" "$(cfg_own wharf/models.json)" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
rows = d["sites"]
rows["council.antigravity-claude"] = dict(rows["council.antigravity"], model="claude-on-agy")
json.dump(d, open(sys.argv[2], "w"))
PY
  STUB_FENCES=ok STUB_AGY_BAD_MODEL="$(python3 -c "import json; d=json.load(open('$M/settings/models.json')); print(d['sites']['council.antigravity']['model'])")" \
    C fences --home "$H" --arms antigravity,antigravity-claude > "$T/fences-two.txt" 2>&1; check "$?" 1 "two arms of one CLI, antigravity broken, antigravity-claude held"
  check "$(grep '^verdict' "$T/fences-two.txt" | tr -s ' ') / $(jget "$T/fences-state.json" 'd["clis"]["agy"]["verdict"]')" "verdict broken held / broken" "  the CLI's verdict is broken: a held arm of it never clears it"
  rm -rf "$(cfg_own wharf)"
  printf '{"arms": {"codex": {"verdict": "broken"}}}' > "$T/fences-state.json"
  check "$(council_py 'print("do not read" in (c.fences_why("codex") or ""))')" "True" "a verdict file in the shape before the CLI keys reads as torn, never as none"
  printf '{"clis": {"codex": "broken"}}' > "$T/fences-state.json"
  check "$(council_py 'print("do not read" in (c.fences_why("claude") or ""))')" "True" "  an entry that is no verdict: torn, never a crash"
  printf '{"clis": {"codex": {"verdict": "broken", "why": 3}}}' > "$T/fences-state.json"
  check "$(council_py 'print("do not read" in (c.fences_why("codex") or ""))')" "True" "  a why that is no list: torn"
  printf '{"clis": {"codex": {"verdict": "brokn", "why": []}}}' > "$T/fences-state.json"
  check "$(council_py 'print("do not read" in (c.fences_why("codex") or ""))')" "True" "  a damaged verdict: torn, never read as not broken"
  printf '{"clis": {}, "offered": ["x"]}' > "$T/fences-state.json"
  check "$(council_py 'print("do not read" in (c.fences_why("codex") or ""))')" "True" "  an offered list that is no map: torn"
  rm -f "$T/fences-state.json"
  cp "$STUB_FEATURES" "$T/features.bak"; printf '%-40s stable             true\n' brand_new_feature >> "$STUB_FEATURES"
  STUB_FENCES=ok C fences --home "$H" > "$T/fences3.txt" 2>&1; check "$?" 3 "a new feature on: exit 3, the Codex arm unjudged"
  has "$T/fences3.txt" "NEW, unjudged (the Codex arm is refused until fence.CODEX_FEATURES names each): brand_new_feature" "a new stable feature named in the diff"
  check "$(grep '^verdict' "$T/fences3.txt" | tr -s ' ')" "verdict held unproven held" "  the Codex arm refused by harness, unproven"
  check "$(grep '^ran as' "$T/fences3.txt" | grep -o '(the runner)' | wc -l | tr -d ' ')/$(grep '^ran as' "$T/fences3.txt" | grep -c ' — ')" "2/1" \
    "  the table says which macOS user each arm ran as, — for the one harness refused"
  check "$(jget "$T/fences-state.json" '"codex" in d["clis"]')" "False" "  no verdict for it"
  mv "$T/features.bak" "$STUB_FEATURES"
  grep -v '^shell_tool ' "$STUB_FEATURES" > "$T/features.cut"; STUB_FEATURES="$T/features.cut" STUB_FENCES=ok C fences --home "$H" --arms codex > "$T/fences4.txt" 2>&1
  has "$T/fences4.txt" "gone since pinned: shell_tool" "a pinned feature no longer on: named"
fi

echo "council read (review-quality S2): CLI refusals and live seatbelt cases"
printf '1. S2 · new.txt:1 — bad change\n' > "$T/read-findings.md"
C read --home "$H" --commit claude/laptop/2026-10-27-x --base main --role verifier > /dev/null 2>"$T/read-err1"
check "$?" 2 "council read --role verifier without --findings: refused"
has "$T/read-err1" "--findings" "  saying so"
C read --home "$H" --commit claude/laptop/2026-10-27-x --base main --role reviewer --findings "$T/read-findings.md" > /dev/null 2>"$T/read-err2"
check "$?" 2 "council read --role reviewer with --findings: refused"
has "$T/read-err2" "verifier alone" "  saying so"
if [ -n "$FENCE" ]; then
  n0=$(nruns)
  C read --check --home "$H" --commit claude/laptop/2026-10-27-x --base main --role reviewer > "$T/read-check.txt" 2>&1
  check "$?" 0 "council read --check: ready, exit 0"
  has "$T/read-check.txt" "ready: 2 of 2 (nothing was copied)" "  default vendor arms ready, nothing copied"
  check "$(nruns)" "$n0" "  no run dir made"
  STUB_READ_PROBE=1 C read --home "$H" --commit claude/laptop/2026-10-27-x --base main --role reviewer --arms codex,antigravity > "$T/read-rev.txt" 2>&1
  check "$?" 0 "council read --role reviewer on both vendor stand-ins under seatbelt"
  R=$(lastrun); EV=$(python3 -c 'import glob,os; print(max(glob.glob(os.environ["HARNESS_RUNS_DIR"] + "/*.jsonl"), key=os.path.getmtime))')
  check "$(stub "$R/read/antigravity/agy.jsonl" '(d["copy_write"], d["write_hook"], d["diff"], "Role: reviewer." in d["stdin"], "1. Recommendation" in d["stdin"])')" \
    "('PermissionError', 'deny', ['new.txt'], True, False)" "  agy arm: copy read-only, write hook denies, exact diff, production reviewer prompt"
  check "$(stub "$EV" '(d["copy_write"], d["diff"], "Role: reviewer." in d["stdin"], "1. Recommendation" in d["stdin"])')" \
    "('PermissionError', ['new.txt'], True, False)" "  codex arm: copy read-only, exact diff, production reviewer prompt"
  C receipt --run "$R" > "$T/read-receipt.md"
  has "$T/read-receipt.md" "Completion: **complete** — 2 arms answered (reviewer)." "  receipt: complete"
  has "$T/read-receipt.md" "(read-only)" "  receipt marks read-only"
  STUB_READ_PROBE=1 C read --home "$H" --commit claude/laptop/2026-10-27-x --base main --role verifier --findings "$T/read-findings.md" --arms codex,antigravity > /dev/null 2>&1
  check "$?" 0 "council read --role verifier with --findings under seatbelt"
  R=$(lastrun)
  check "$(stub "$R/read/antigravity/agy.jsonl" '("Role: verifier." in d["stdin"], "bad change" in d["stdin"], "class: A|B|C|D" in d["stdin"])')" \
    "(True, True, True)" "  verifier prompt carries production rubric and supplied findings"
else
  C read --check --home "$H" --commit claude/laptop/2026-10-27-x --base main --role reviewer > "$T/read-check-linux.txt" 2>&1
  check "$?" 1 "council read --check off macOS: exit 1"
  has "$T/read-check-linux.txt" "no seatbelt" "  saying why"
fi

python3 "$(dirname "$0")/council_wall_cases.py" "$T"
check "$?" 0 "Codex wall verdicts: per wall, road and user; a broken candidate keeps the seatbelt"
python3 "$(dirname "$0")/council_read_cases.py" "$T"
check "$?" 0 "council read (review-quality S2): prompt, read-only walls, readiness check, receipt and refusals"

[ "$fails" = 0 ] && echo "test_council: all passed" || echo "test_council: $fails FAILED"
[ "$fails" = 0 ]
