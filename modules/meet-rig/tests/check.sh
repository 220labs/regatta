#!/usr/bin/env bash
# meet-rig's check: offline suite for the recording-source interface (API 1), Meet's caption and
# Gemini notes readers, untrusted-data handling, and `bin/meet-rig check`; then the Drive calls against a
# stand-in over HTTP byte streams. Scratch paths only; no Google, no real token or file; macOS and Linux.
#   bash modules/meet-rig/tests/check.sh
set -eu
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; [ -n "$_SL" ] && [ -f "$_SL" ] && . "$_SL" || exit 2
type launcher_sentinel_wrap >/dev/null 2>&1 && launcher_sentinel_wrap "meet-rig's check" "$0" ${1+"$@"} || exit 2
for v in $(env | sed -n 's/^\(CLAUDE[A-Za-z0-9_]*\)=.*/\1/p; s/^\(DISPATCH[A-Za-z0-9_]*\)=.*/\1/p; s/^\(REGATTA_[A-Za-z0-9_]*\)=.*/\1/p'); do
  unset "$v"
done
unset REGATTA_UNATTENDED AUTOFINISH_CALLER_UNATTENDED CLAUDE_CODE_SESSION_ATTENDED \
  CLAUDE_CODE_DISABLE_BACKGROUND_TASKS CLAUDE_CODE_SESSION_ID CLAUDE_CONFIG_DIR MEET_RIG_DRIVE_API || true

D="$(cd "$(dirname "$0")" && pwd)"
t_base="${TMPDIR:-/tmp}"; t_base="${t_base%/}"
T="$(mktemp -d "${t_base:-/}/meet-rig-check.XXXXXX")" && T="$(cd "$T" && pwd -P)" && [ -n "$T" ] \
  || { echo "meet-rig: no temp root" >&2; exit 2; }
trap 'rm -rf "$T"' EXIT

cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }

export REGATTA_CONFIG="$T/cfg"
export HOME="$T/u"
export PYTHONPYCACHEPREFIX="$T/pycache"
mkdir -p "$HOME" "$(cfg_own)"
echo "== meet-rig"
python3 -B "$D/meet.py" "$T"
python3 -B "$D/meet_drive.py" "$T"
