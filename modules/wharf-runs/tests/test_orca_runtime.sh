#!/usr/bin/env bash
# Tests for the Orca adapter's road to Orca per OS, run where a node's yard runs (bin/harness_adapters/orca.py's
# _bin, _app_up and not_running_hint; docs/yard-orca-serve-2026-11-05.md). On a Mac the app's process by pgrep;
# on Linux a process table read for `orca-ide` (the app, or its headless `serve`) and the CLI `orca-ide` alone.
# Each road through the adapter (its refusals' whole words: harness run's through run(), wharf apply's through
# not_running_hint("apply"), which apply prints), then through bin/wharf's own callers, each in its whole words:
# `status --orphans`, whose `_app_up()` the apply's gate shares, the tick's per-pass reads (`orca_reads`) and
# `wharf apply` on a one-block blueprint (orca-hint-rest, 2026-11-09). test_harness.sh holds the argv shapes (the app, the server, a CLI call in flight, the
# launcher's bash step, GNOME's orca) and runs on a Mac only; this suite runs on Linux too. Stand-ins for pgrep,
# orca, orca-ide and /proc (HARNESS_ORCA_PROC); HARNESS_ORCA_PLATFORM stands in for sys.platform. Scratch HOME
# and config dir; no Orca, no network.
#   bash modules/wharf-runs/tests/test_orca_runtime.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
unset HARNESS_ORCA HARNESS_ORCA_PLATFORM HARNESS_ORCA_PROC CLAUDE_UNATTENDED REGATTA_UNATTENDED CLAUDE_CODE_SESSION_ID
unset $(compgen -v | grep '^DISPATCH_')   # every DISPATCH_* a run carries (AGENTS.md: a fixed list goes stale)
B="$(cd "$(dirname "$0")/../bin" && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
. "$(cd "$(dirname "$0")" && pwd)/config_fixture.sh"; WHARF_RUNS_CACHED_START=off; fixture_config "$T/config"   # its filled cache is the __pycache__ PYTHONDONTWRITEBYTECODE below keeps out
fails=0
has() { broke has "$@" && { fails=$((fails+1)); return; }; case "$1" in *"$2"*) echo "  ok   $3";; *) echo "  FAIL $3: [$2] not in [${1:0:300}]"; fails=$((fails+1));; esac; }
export PYTHONUSERBASE="${PYTHONUSERBASE:-$(python3 -m site --user-base)}"
export PYTHONDONTWRITEBYTECODE=1   # no __pycache__ beside the modules it loads, nor a child's (orca-host.sh's reason)
PY=$(command -v python3)
export HOME="$T/home"; mkdir -p "$HOME"

# The stand-ins log their argv and whether ELECTRON_RUN_AS_NODE reached them to $STUB_CALLS. orca-ide (and
# orca, the Mac's name for it: a copy) answers wharf's orphans reads with empty lists. pgrep exits
# $STUB_PGREP_RC.
S="$T/stubs"; mkdir -p "$S"
cat > "$S/orca-ide" <<'SH'
#!/bin/sh
printf '%s %s ERAN=%s\n' "$(basename "$0")" "$*" "${ELECTRON_RUN_AS_NODE-unset}" >> "$STUB_CALLS"
case "$1" in
  orchestration) printf '%s\n' '{"ok": true, "result": {"runs": []}}' ;;
  repo) printf '%s\n' '{"ok": true, "result": {"repos": []}}' ;;
  *) printf '%s\n' '{"ok": false, "error": {"code": "unknown", "message": "stub"}}'; exit 1 ;;
esac
SH
cat > "$S/pgrep" <<'SH'
#!/bin/sh
printf 'pgrep %s\n' "$*" >> "$STUB_CALLS"
exit "${STUB_PGREP_RC:-1}"
SH
cp "$S/orca-ide" "$S/orca"
chmod +x "$S"/*
export STUB_CALLS="$T/calls"
# procs <dir> <argv>…: a process table of the case's own, one pid per argument (its words split on spaces),
# plus a non-pid entry the reader skips
procs() {
  local root=$1 n=100 line; shift
  mkdir -p "$root/self"
  for line in "$@"; do
    mkdir -p "$root/$n"; printf '%s' "$line" | tr ' ' '\0' > "$root/$n/cmdline"; printf '\0' >> "$root/$n/cmdline"; n=$((n+1))
  done
}
SRV="/opt/Orca/orca-ide /opt/Orca/resources/app.asar.unpacked/out/cli/index.js"
UP="$T/proc-up"; procs "$UP" "/sbin/init" "$SRV serve --pairing-address 192.0.2.7"
DOWN="$T/proc-down"; procs "$DOWN" "/sbin/init" "/bin/bash /opt/Orca/resources/bin/orca-ide serve" "$SRV status --json"
# ask <platform> <PATH> <proc> <expr>: the adapter loaded fresh, EXPR printed (ELECTRON_RUN_AS_NODE set, as
# a session in VS Code has it)
ask() {
  : > "$STUB_CALLS"
  env HARNESS_ORCA_PLATFORM="$1" PATH="$2" HARNESS_ORCA_PROC="$3" ELECTRON_RUN_AS_NODE=1 "$PY" -c '
import importlib.util, sys
s = importlib.util.spec_from_file_location("orca_adapter_case", sys.argv[1])
m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
print(eval(sys.argv[2]))' "$B/harness_adapters/orca.py" "$4" 2>&1
}
calls() { tr '\n' ';' < "$STUB_CALLS"; }
# runfail <platform> <PATH> <proc>: what the adapter's run() (harness run) refuses with, through a ctx whose
# fail() prints the message (a file of its own: no heredoc inside a substitution, AGENTS.md's bash 3.2 traps)
cat > "$T/runfail.py" <<'PY'
import importlib.util, sys
s = importlib.util.spec_from_file_location("orca_adapter_run", sys.argv[1])
m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
class Ctx:
    machine = "testhost"
    def fail(self, msg, code=1):
        print("%s (exit %d)" % (msg, code)); sys.exit(0)
m.run(Ctx(), {"name": "probe", "prompt": "p", "repo": "/nowhere", "agent": "claude"})
print("no refusal")
PY
runfail() { : > "$STUB_CALLS"; env HARNESS_ORCA_PLATFORM="$1" PATH="$2" HARNESS_ORCA_PROC="$3" "$PY" "$T/runfail.py" "$B/harness_adapters/orca.py" 2>&1; }
LINUX_HINT='no orca-ide app or `orca-ide serve` process: start the server (`systemctl --user start orca-serve`); installing it is the owner'"'"'s, from their own terminal (`modules/wharf-runs/bin/orca-serve-agent here`)'
LINUX_HINT_ON='no orca-ide app or `orca-ide serve` process on node1: start the server (`systemctl --user start orca-serve`); installing it is the owner'"'"'s, from their own terminal on node1 (`modules/wharf-runs/bin/orca-serve-agent here`)'
LINUX_HINT_TESTHOST='no orca-ide app or `orca-ide serve` process on testhost: start the server (`systemctl --user start orca-serve`); installing it is the owner'"'"'s, from their own terminal on testhost (`modules/wharf-runs/bin/orca-serve-agent here`)'
MAC_RUN='open the app, with ELECTRON_RUN_AS_NODE cleared from a VS Code session'
P="$S:/usr/bin:/bin"
E="$T/empty"; mkdir -p "$E"

echo "== Linux: orca-ide, and the server's process"
check "$(ask linux "$P" "$UP" 'm._bin()')" "$S/orca-ide" "the CLI is orca-ide, never a bare orca beside it (the screen reader, serve's shim)"
check "$(ask linux "$P" "$UP" 'm._app_up()')" "True" "orca-ide serve in the process table: up"
check "$(calls)" "" "  read from the table alone: no pgrep, no CLI call"
check "$(ask linux "$P" "$DOWN" 'm._app_up()')" "False" "only the launcher's bash step and a CLI call in flight: not up"
check "$(ask linux "$P" "$T/no-proc" 'm._app_up()')" "False" "a process table that will not list: not up"
check "$(ask linux "$E" "$UP" 'm._bin()')" "None" "no orca-ide on PATH: no CLI"
has "$(ask linux "$E" "$UP" 'm._call(None, ["repo", "list"])[1]')" "no orca CLI (HARNESS_ORCA, orca-ide on PATH)" "  the error names orca-ide"
check "$(ask linux "$P" "$DOWN" 'm.not_running_hint()')" "$LINUX_HINT" "the refusal names the headless server: its unit, and its installer"
check "$(ask linux "$P" "$DOWN" 'm.not_running_hint("apply")')" "$LINUX_HINT" "  the same words for wharf apply"
check "$(ask linux "$P" "$DOWN" 'm.not_running_hint("apply", "node1")')" "$LINUX_HINT_ON" "  named for its host, as helm send streams it to the sending Mac"
check "$(runfail linux "$P" "$DOWN")" "Orca is not running here ($LINUX_HINT_TESTHOST) (exit 2)" "harness run, no server: refused with them, its host named"
check "$(runfail linux "$E" "$UP")" "no orca CLI here (HARNESS_ORCA, orca-ide on PATH) (exit 2)" "harness run, a server up and no orca-ide on PATH: the CLI is what is missing"

echo "== a Mac: the app's process, by pgrep"
export STUB_PGREP_RC=0
check "$(ask darwin "$P" "$DOWN" 'm._app_up()')" "True" "the app's process found: up"
has "$(calls)" "pgrep -f ^[^ ]*/Orca\.app/Contents/MacOS/Orca( |$);" "  by pgrep, main's anchored pattern"
export STUB_PGREP_RC=1
check "$(ask darwin "$P" "$UP" 'm._app_up()')" "False" "no app process: not up, whatever a process table holds"
check "$(ask darwin "$P" "$UP" 'm._bin()')" "$S/orca" "the CLI is orca on PATH"
check "$(ask darwin "$P" "$UP" 'm.not_running_hint()')" "$MAC_RUN" "harness run's Mac words, as before"
check "$(ask darwin "$P" "$UP" 'm.not_running_hint("apply")')" "open the app; a session in VS Code clears ELECTRON_RUN_AS_NODE" "wharf apply's Mac words, as before"
check "$(ask darwin "$P" "$UP" 'm.not_running_hint("apply", "node1")')" "open the app; a session in VS Code clears ELECTRON_RUN_AS_NODE" "  a host given changes no Mac word"
check "$(runfail darwin "$P" "$UP")" "Orca is not running here ($MAC_RUN) (exit 2)" "harness run with no app: refused in the Mac's words"
check "$(runfail darwin "$E" "$UP")" "Orca is not running here ($MAC_RUN) (exit 2)" "  and with no CLI either, as before"
unset STUB_PGREP_RC

echo "== a stub (HARNESS_ORCA) stands in for the app on both"
for plat in linux darwin; do
  check "$(HARNESS_ORCA="$S/orca" ask $plat "$P" "$DOWN" '(m._app_up(), m._bin())')" "(True, '$S/orca')" "$plat: up, and the stub is the CLI"
  check "$(calls)" "" "  $plat: no pgrep"
done

echo "== bin/wharf's gate on each road (status --orphans: the read the apply's gate shares)"
export PLANS_DIR="$T/plans" PLAN_HOST=testhost PLAN_NO_RENDER=1; mkdir -p "$PLANS_DIR"
export CLAUDE_REPOS_JSON="$T/repos.json"; echo '{"repos": {}}' > "$CLAUDE_REPOS_JSON"
export HARNESS_HOST=testhost   # bin/wharf names its host by harness's machine(), as the apply's gate does
wh() { : > "$STUB_CALLS"; env HARNESS_ORCA_PLATFORM="$1" HARNESS_ORCA_PROC="$2" PATH="$P" ELECTRON_RUN_AS_NODE=1 "$PY" "$B/wharf" status --orphans --json 2>&1; }   # $PY: PYTHONUSERBASE's own
MAC_READS="the app's runtime answers the CLI"
out=$(wh linux "$UP"); rc=$?
check "$rc" "0" "Linux, orca-ide serve running: the gate passes"
check "$out" '{"repos": [], "runs": []}' "  and Orca's lists are read"
has "$(calls)" "orca-ide orchestration run-list --limit 100 --json ERAN=unset" "  through orca-ide, ELECTRON_RUN_AS_NODE dropped"
out=$(wh linux "$DOWN"); rc=$?
check "$rc" "3" "Linux, no server: refused"
check "$out" "wharf status: Orca is not running here ($LINUX_HINT_TESTHOST)" "  naming the headless server and its host, never the Mac's app (orca-hint-rest)"
check "$(calls)" "" "  and no CLI call"
export STUB_PGREP_RC=1
out=$(wh darwin "$UP"); rc=$?
check "$rc" "3" "a Mac with no app process: refused"
check "$out" "wharf status: Orca is not running here ($MAC_READS)" "  in the Mac's words, as before"
export STUB_PGREP_RC=0
out=$(wh darwin "$DOWN"); rc=$?
check "$rc" "0" "a Mac with the app: the gate passes"
has "$(calls)" "orca orchestration run-list" "  through orca"
unset STUB_PGREP_RC

echo "== the tick's per-pass reads (orca_reads), Orca down"
# reads <platform> <proc>: bin/wharf loaded as a module, orca_reads' answer printed (a file of its own, as runfail's)
cat > "$T/reads.py" <<'PY'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("wharf_case", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("wharf_case", ld)); ld.exec_module(m)
res, why = m.orca_reads("run_x")
print("%s | %s" % (res, why))
PY
reads() { : > "$STUB_CALLS"; env HARNESS_ORCA_PLATFORM="$1" HARNESS_ORCA_PROC="$2" PATH="$P" ELECTRON_RUN_AS_NODE=1 "$PY" "$T/reads.py" "$B/wharf" 2>&1; }
check "$(reads linux "$DOWN")" "None | Orca is not running here ($LINUX_HINT_TESTHOST)" "Linux, no server: the reads name the headless server and the host"
check "$(calls)" "" "  and make no CLI call"
export STUB_PGREP_RC=1
check "$(reads darwin "$UP")" "None | Orca is not running here ($MAC_READS)" "a Mac with no app: the Mac's words, as before"
unset STUB_PGREP_RC

echo "== wharf apply's gate, Orca down (no suite ran its line before; the finish review, 2026-11-06)"
AR="$T/arepo"; mkdir -p "$AR/docs/blueprints"
printf -- '---\nship: solo\nrepo: %s\ncreated: 2026-11-09\nblocks:\n  - id: solo\n    provider: shell\n    command: "true"\n---\n' "$AR" > "$AR/docs/blueprints/2026-11-09-solo.md"
git -C "$AR" init -q -b main && git -C "$AR" add -A && git -C "$AR" -c user.name=t -c user.email=t@t commit -qm init
mkdir -p "$PLANS_DIR/ap"; echo '{"id": "ap", "tasks": {}}' > "$PLANS_DIR/ap/plan.json"   # the ship, as test_wharf.sh writes one
ap() { : > "$STUB_CALLS"; env HARNESS_ORCA_PLATFORM="$1" HARNESS_ORCA_PROC="$2" PATH="$P" ELECTRON_RUN_AS_NODE=1 "$PY" "$B/wharf" apply "$AR/docs/blueprints/2026-11-09-solo.md" --plan ap 2>&1; }
out=$(ap linux "$DOWN"); rc=$?
check "$rc" "3" "Linux, no server: wharf apply refused"
has "$out" "wharf apply: Orca is not running here ($LINUX_HINT_TESTHOST)" "  naming the headless server and its host"
check "$(calls)" "" "  and no CLI call"
export STUB_PGREP_RC=1
out=$(ap darwin "$UP"); rc=$?
check "$rc" "3" "a Mac with no app: wharf apply refused"
has "$out" "wharf apply: Orca is not running here (open the app; a session in VS Code clears ELECTRON_RUN_AS_NODE)" "  in the Mac's words, as before"
unset STUB_PGREP_RC

echo "== Orca Codex terminal render relay (S5)"
cat > "$T/render-chrome" <<'PY'
#!/usr/bin/env python3
import sys
for x in sys.argv[1:]:
    if x.startswith("--screenshot="):
        open(x.split("=", 1)[1], "wb").write(b"\x89PNG\r\n\x1a\norca-stub")
PY
chmod +x "$T/render-chrome"
mkdir -p "$T/config/wharf-runs"; echo "on" > "$T/config/wharf-runs/linux-relay"
cat > "$T/orca_relay_check.py" <<'PY'
import importlib.util, os, subprocess, sys, types
from unittest.mock import patch
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(sys.argv[1])))), "lib"))
import core_path; core_path.add()
os.makedirs(os.environ["HARNESS_CODEX_SCRATCH"], exist_ok=True)
s = importlib.util.spec_from_file_location("orca_relay", sys.argv[1])
m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
wt, cli_script = sys.argv[2], sys.argv[3]
captured = []
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(sys.argv[1]))))   # harness normally supplies bin/
github = types.SimpleNamespace(start=lambda *a, **k: {}, stage=lambda box, env, *a: (env, None), shell_args=lambda env: [])
from ghgate import shell_args
github.shell_args = shell_args   # serialize the real tool-shell policy, with GitHub staging isolated
class Ctx:
    def adapter(self, name):
        return types.SimpleNamespace(
            _lib=lambda name: github if name == "ghgate" else sys.exit("unexpected lib " + name),
            caller_unattended=lambda: None,
            # the adapter's surface orca reads: the fence through _build_flags, the child's env from child_env
            _build_flags=lambda p, tmp: [],
            child_env=lambda tmp: {"PATH": os.environ["PATH"], "TMPDIR": tmp},
            _home=lambda: os.environ["HOME"], effort_capped=lambda e: e,
            _bin=lambda: cli_script,
            # codex.use_argv/off_argv: the core table's build column, the only one a worker may ask for
            use_argv=lambda use: ["--approve-for-me"] if use == "build" else sys.exit("use_argv(%r)" % use),
            off_argv=lambda use: [] if use == "build" else sys.exit("off_argv(%r)" % use),
        )
    def fail(self, msg, code=1):
        raise SystemExit("%d: %s" % (code, msg))
def fake_must(ctx, argv, timeout=60):
    captured.append(argv[argv.index("--command") + 1])
    return {"handle": "term_1"}
with patch.object(m, "_must", fake_must), patch.object(m, "_own"):
    m._codex_terminal(Ctx(), "ws1", wt, "n1", {})
cmd_on = captured[-1]
if sys.platform != "darwin":   # off a Mac the Codex terminal gets no relay, linux-relay on or not (the S5 landing review)
    print("no relay", "KEEL_CHROME=" in cmd_on, "renderrelay.py" in cmd_on)
    sys.exit(0)
assert "KEEL_CHROME=" in cmd_on and "/chrome-relay " in cmd_on and "renderrelay.py" in cmd_on, cmd_on
p = subprocess.run(["/bin/sh", "-c", "exec " + cmd_on], capture_output=True, text=True, timeout=30)
assert p.returncode == 0, p.stderr
print("ran", os.path.isfile(os.path.join(wt, "orca-shot.png")), open(os.path.join(wt, "orca-shot.png"), "rb").read(8) == b"\x89PNG\r\n\x1a\n")
os.environ["REGATTA_RENDER_CHROME"] = "/nonexistent-chrome"
with patch.object(m, "_must", fake_must), patch.object(m, "_own"):
    m._codex_terminal(Ctx(), "ws1", wt, "n2", {})
cmd_off = captured[-1]
print("off", "KEEL_CHROME=" in cmd_off, "renderrelay.py" in cmd_off)
PY
cat > "$T/orca_cli.py" <<'PY'
#!/usr/bin/env python3
import json, os, subprocess, sys
sets = [a.split("=", 1)[1] for a in sys.argv[1:] if a.startswith("shell_environment_policy.set=")]
shell = {k: os.environ[k] for k in ("HOME", "PATH") if k in os.environ}
shell.update(json.loads(sets[-1].replace('"=', '":')))
assert shell["KEEL_CHROME"] == shell["CHROME"]
assert shell["REGATTA_RENDER_DIR"] and shell["REGATTA_RENDER_WAIT"]
open("orca-page.html", "w").write("<p>orca</p>\n")
r = subprocess.run(["/bin/sh", "-c", '"$KEEL_CHROME" --headless=new --screenshot=orca-shot.png orca-page.html'],
                   env=shell, capture_output=True, text=True)
assert r.returncode == 0, r.stderr
assert os.path.realpath(os.environ["KEEL_CHROME"]).startswith(os.path.realpath(os.environ["TMPDIR"]) + os.sep)
PY
chmod +x "$T/orca_cli.py"
check "$(HARNESS_CODEX_SCRATCH="$T/scratch" REGATTA_RENDER_CHROME="$T/render-chrome" "$PY" "$T/orca_relay_check.py" "$B/harness_adapters/orca.py" "$AR" "$T/orca_cli.py" 2>&1)" \
  "$( [ "$(uname)" = Darwin ] && printf 'ran True True\noff False False' || echo "no relay False False")" "Orca Codex terminal starts renderrelay serve, stages chrome-relay in scratch, renders PNG, and leaves relay off when Chrome is absent (off a Mac: none for Codex)"

[ "$fails" = 0 ] && echo "  all passed" || echo "  $fails failed"
[ "$fails" = 0 ]
