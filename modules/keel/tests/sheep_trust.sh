#!/usr/bin/env bash
# Tests for keel's sheep: Codex's review of regatta's hook entries, recorded through Codex (`sheep trust`,
# codex_trust), and the session start's hooks heal (hooks_heal, which wharf's sync.py runs): a login dir never
# hooked gated, regatta's Codex entries trusted, nothing written where vendor-hooks' rule refuses (hooks-everywhere,
# 2026-11-28). Codex is a stub app-server (codex_app_server_stub.py); a scratch HOME, config and state. No network.
#   bash modules/keel/tests/sheep_trust.sh
set -u
D="$(cd "$(dirname "$0")" && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
unset CLAUDE_CONFIG_DIR CODEX_HOME GEMINI_CLI_HOME CLAUDE_REPOS_JSON CLAUDE_PROJECT_DIR REGATTA_HOME SHEEP_POLICY_HOME
unset SESSIONPIPE_STATE SESSIONPIPE_CONFIG SESSIONPIPE_SOCKET STUB_REFUSE STUB_IGNORE
unset REGATTA_UNATTENDED CLAUDE_UNATTENDED CLAUDE_CODE_DISABLE_BACKGROUND_TASKS
unset BASH_ENV
mkdir -p "$T/home" "$T/config" "$T/state"
export HOME="$T/home" REGATTA_CONFIG="$T/config" XDG_STATE_HOME="$T/state" XDG_CONFIG_HOME="$T/xdg-config"
export SESSIONPIPE_STATE="$T/state/sessionpipe" ACCOUNTS_FILE="$T/none.json" STUB_LOG="$T/stub.log"
export SHEEP_GATE="$D/../hooks/sheep_gate.py" SHEEP_CODEX="$D/codex_app_server_stub.py"
chmod +x "$D/codex_app_server_stub.py" 2>/dev/null || true
python3 "$D/sheep_trust.py" && echo "sheep_trust: all ok" || { echo "sheep_trust: failing"; exit 1; }
