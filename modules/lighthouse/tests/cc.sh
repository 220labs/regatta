#!/usr/bin/env bash
# Tests for shell/cc.zsh and `account run` — a scratch HOME and config dir, a fixture registry, a
# stub claude. zsh and Apple clang (the fall-through case): macOS only.
#   bash modules/lighthouse/tests/cc.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
if [ "$(uname)" != Darwin ] || ! command -v zsh >/dev/null; then echo "  skip: cc.zsh needs zsh and Apple clang (macOS)"; exit 0; fi
unset REGATTA_HOME REGATTA_LEGACY
M="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
export REGATTA_CONFIG="$T/config"; mkdir -p "$(cfg_own lighthouse)"; echo seat- > "$(cfg_own lighthouse/cc-prefix)"
fails=0

# HOME is the scratch dir: bin/account's Path.home() and cc.zsh's $HOME both read it, so the
# default dir is $T/.claude.
mkdir -p "$T/projects/privy/sub" "$T/projects/other" "$T/bin" "$T/.claude-w" "$T/.claude-acct-t" "$T/a b"
printf 'standin-oat-seat-t\n' > "$T/.claude-acct-t/.oauth-token"; chmod 600 "$T/.claude-acct-t/.oauth-token"
cat > "$T/accounts.json" <<'EOF'
{"accounts": [
  {"label": "seat-w", "provider": "claude", "home": "~/.claude-w"},
  {"label": "seat-t", "provider": "claude", "home": "~/.claude-acct-t", "token_secret": "SEAT_T"},
  {"label": "seat-s", "provider": "claude", "home": "~/a b"},
  {"label": "seat-f", "provider": "claude", "home": "~/.claude-f", "enabled": false},
  {"label": "seat-p", "provider": "claude", "home": "~/.claude", "primary": true, "tenant": "owner"}],
 "tenants": {"owner": {"repos": ["privy"]}}, "capabilities": {}}
EOF
printf '#!/bin/sh\necho "dir=[${CLAUDE_CONFIG_DIR-unset}] tok=[${CLAUDE_CODE_OAUTH_TOKEN-unset}] n=$# args=[$*]"\n' > "$T/bin/claude"
chmod +x "$T/bin/claude"

run() {  # run <cwd> <cc args…>: an interactive-free zsh with only cc.zsh sourced
  local cwd="$1"; shift
  (cd "$cwd" && HOME="$T" ACCOUNTS_FILE="$T/accounts.json" PATH="$T/bin:$PATH" \
     CLAUDE_CONFIG_DIR=/inherited CLAUDE_CODE_OAUTH_TOKEN=leak \
     zsh -fc '. "$1"; shift; cc "$@"' cc "$M/shell/cc.zsh" "$@" 2>&1)
}

check "$(run "$T/projects/other" w --continue 'b c' '')" "dir=[$T/.claude-w] tok=[unset] n=3 args=[--continue b c ]" \
  "cc w: seat-w's dir (the cc-prefix key), args intact, the inherited token dropped"
check "$(run "$T/projects/other" p -p hi)" "dir=[unset] tok=[unset] n=2 args=[-p hi]" \
  "cc p: the default dir runs with CLAUDE_CONFIG_DIR unset"
check "$(run "$T/projects/other" s)" "dir=[$T/a b] tok=[unset] n=0 args=[]" \
  "cc s: a home with a space reaches claude whole"
check "$(run "$T/projects/other" t -p ok)" "dir=[$T/.claude-acct-t] tok=[standin-oat-seat-t] n=2 args=[-p ok]" \
  "cc t: a token row reads CLAUDE_CODE_OAUTH_TOKEN from <home>/.oauth-token, replacing any caller token"
check "$(run "$T/projects/other" t --remote-control x; echo "rc=$?")" "account: seat-t is a setup-token login (inference-only): cannot serve Remote Control
rc=1" \
  "cc t --remote-control: refused up front on a token login"
check "$(run "$T/projects/other" t --chrome; echo "rc=$?")" "account: seat-t is a setup-token login (inference-only): cannot serve Claude in Chrome
rc=1" \
  "cc t --chrome: refused up front on a token login"
out=$(run "$T/projects/privy/sub" w); rc=$?
check "$rc $(echo "$out" | grep -c "^account: privy is off seat-w: it is owner's, which runs on seat-p only .* or \`cc p\` in a Terminal$")" "1 1" \
  "cc w inside another tenant's repo: refused, claude never starts, the tenant's way in named"
check "$(run "$T/projects/privy/sub" p x | cut -c1-11)" "dir=[unset]" \
  "cc p inside the same repo: the tenant's own login runs"
check "$(run "$T/projects/other" q; echo "rc=$?")" "account: no account 'seat-q' in $T/accounts.json
rc=1" \
  "cc q: an unknown label names the registry and fails"
check "$(run "$T/projects/other" f; echo "rc=$?")" "account: seat-f is disabled in $T/accounts.json
rc=1" \
  "cc f: a disabled row is refused, claude never starts"
rm "$(cfg_own lighthouse/cc-prefix)"
check "$(run "$T/projects/other" q; echo "rc=$?")" "account: no account 'q' in $T/accounts.json
rc=1" \
  "no cc-prefix key: the letter is the label"
check "$(run "$T/projects/other" --version | head -1 | grep -c clang)" 1 \
  "cc --version: falls through to the C compiler"

[ "$fails" -eq 0 ] && echo "all ok" || { echo "$fails failed"; exit 1; }
