#!/usr/bin/env bash
# lighthouse's `ops issues` (lib/ops_issues.py, docs/pr-desk-2026-12-14.md S13): the desk's issue round on a stand-in
# GitHub, logbook, dispatch and harness, in-process, with a stand-in for the round with no tools. No network; scratch HOME,
# config and log dirs; every login made up.
#   bash modules/lighthouse/tests/ops_issues.sh
set -u
for v in $(env | sed -n 's/^\(CLAUDE[A-Za-z0-9_]*\)=.*/\1/p; s/^\(DISPATCH[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
unset REGATTA_UNATTENDED AUTOFINISH_CALLER_UNATTENDED LIGHTHOUSE_DESK REGATTA_HOME REGATTA_OVERLAY
C="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d) || exit 2
[ -n "$T" ] && [ -d "$T" ] || exit 2
trap 'rm -rf "$T"' EXIT
export HOME="$T/hm" REGATTA_CONFIG="$T/config" GIT_CONFIG_GLOBAL="$T/gitconfig"
mkdir -p "$HOME" "$T/config/regatta" "$T/config/lighthouse" "$T/config/atlas" "$T/logs" "$T/projects/acme-app" \
  "$T/overlay/settings" "$T/hm/.claude/rules" "$T/vault/memory/acme-app" "$T/vault/me"
git config --file "$GIT_CONFIG_GLOBAL" user.name t
git config --file "$GIT_CONFIG_GLOBAL" user.email t@t
git config --file "$GIT_CONFIG_GLOBAL" init.defaultBranch main
printf '%s\n' "$T/logs" > "$T/config/regatta/log-dir"
printf '%s\n' "$T/projects" > "$T/config/regatta/projects"
printf '%s\n' "$T/overlay" > "$T/config/regatta/overlay"
printf '%s\n' "$T/vault" > "$T/config/atlas/vault"
echo acct-owner > "$T/config/regatta/owner"; : > "$T/config/regatta/guarded"; echo zebrahost > "$T/overlay/settings/regatta-private-names.txt"
echo "Never deploy on a Friday because the night shift reads the board late." > "$T/vault/memory/acme-app/note.md"
echo "Always hand the night watch a dated list of what is still owed to the crew." > "$T/hm/.claude/rules/watch.md"
echo '{"role_owners": ["acme"], "trusted": ["acct-friend"], "max_rounds_pass": 9}' > "$T/config/lighthouse/prs.json"
git -C "$T/projects/acme-app" init -q
printf 'the widget config lives in /etc/widget and ~%s; clone under ~%s, ask a zebrahostess\n' /widget.toml /projects > "$T/projects/acme-app/README.md"
git -C "$T/projects/acme-app" add -A && git -C "$T/projects/acme-app" commit -qm seed
cat > "$T/dispatch" <<'SH2'
#!/bin/sh
[ -z "${REFUSE:-}" ] || printf '%s\n' "$REFUSE" >> "$DISPATCH_LOG"
printf '%s\0' "$@" > "$OUT.tmp"; env > "$OUT.env"; pwd > "$OUT.cwd"; mv "$OUT.tmp" "$OUT"
SH2
chmod +x "$T/dispatch"
python3 "$C/tests/ops_issues_cases.py" "$C/bin/ops" "$T"
