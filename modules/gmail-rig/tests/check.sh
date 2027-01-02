#!/usr/bin/env bash
# gmail-rig check: custody, PKCE loopback OAuth2 flow, users.getProfile check,
# token refresh/expiry/invalid_grant, berths/placement, seam guards, and R22 comms API gate.
#   bash modules/gmail-rig/tests/check.sh
set -eu
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; [ -n "$_SL" ] && [ -f "$_SL" ] && . "$_SL" || exit 2
type launcher_sentinel_wrap >/dev/null 2>&1 && launcher_sentinel_wrap "gmail-rig's check" "$0" ${1+"$@"} || exit 2
for v in $(env | sed -n 's/^\(CLAUDE[A-Za-z0-9_]*\)=.*/\1/p; s/^\(DISPATCH[A-Za-z0-9_]*\)=.*/\1/p; s/^\(REGATTA_[A-Za-z0-9_]*\)=.*/\1/p; s/^\(GMAIL_RIG_[A-Za-z0-9_]*\)=.*/\1/p'); do
  unset "$v"
done
unset REGATTA_UNATTENDED AUTOFINISH_CALLER_UNATTENDED CLAUDE_CODE_SESSION_ATTENDED \
  CLAUDE_CODE_DISABLE_BACKGROUND_TASKS CLAUDE_CODE_SESSION_ID CLAUDE_CONFIG_DIR \
  HTTP_PROXY HTTPS_PROXY http_proxy https_proxy ALL_PROXY all_proxy RIPGREP_CONFIG_PATH || true

D="$(cd "$(dirname "$0")" && pwd)"
t_base="${TMPDIR:-/tmp}"; t_base="${t_base%/}"
T="$(mktemp -d "${t_base:-/}/gmail-rig-check.XXXXXX")" && T="$(cd "$T" && pwd -P)" && [ -n "$T" ] \
  || { echo "gmail-rig: no temp root" >&2; exit 2; }
trap 'rm -rf "$T"' EXIT

cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }

export REGATTA_CONFIG="$T/cfg"
export REGATTA_STATE="$T/st"
export HOME="$T/u"
export PYTHONPYCACHEPREFIX="$T/pycache"
unset SSH_CONNECTION SSH_CLIENT SSH_TTY PYTHONDONTWRITEBYTECODE
mkdir -p "$HOME" "$(cfg_own)" "$REGATTA_STATE"
printf '[user]\n\tname = Test\n\temail = test\100example.com\n[init]\n\tdefaultBranch = main\n' > "$T/gitconfig"
export GIT_CONFIG_GLOBAL="$T/gitconfig"
python3 "$D/http_redirects.py"
python3 "$D/security.py" "$T"
python3 "$D/reading.py" "$T"
python3 "$D/sending.py" "$T" </dev/null
python3 "$D/watching.py" "$T" </dev/null
python3 "$D/gmail.py" "$T"
