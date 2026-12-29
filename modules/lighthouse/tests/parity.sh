#!/usr/bin/env bash
# vendor-hooks: the guards a Claude session meets, met by Codex and Antigravity through their own hooks.
#   bash modules/lighthouse/tests/parity.sh
# Two parts. The parity table (parity_rules.py): every rule, a deny case and an allow case, run against
# Claude Code's, Codex's and Antigravity's payload shapes — a rule a CLI cannot meet is a red row. Then
# bin/vendor-hooks on a stand-in HOME: the entries, in place beside another tool's, idempotent, every
# Codex home the registry names, the rules pointer, check's verdicts. Scratch dirs only: HOME moved, the
# config dir pinned, git's identity a file of the suite's own (Traps: a suite that moves HOME and commits).
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
set -u
LH="$(cd "$(dirname "$0")/.." && pwd)"
MODS="$(dirname "$LH")"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
fails=0
# local check(): prints ok/FAIL without leading two-space indent (kept as variant of suite.sh)
check() { broke check "$@" && { fails=$((fails+1)); return; }; if [ "$1" = "$2" ]; then echo "ok   $3"; else echo "FAIL $3: expected [$2] got [$1]"; fails=$((fails+1)); fi; }
has() { broke has "$@" && { fails=$((fails+1)); return; }; case "$1" in *"$2"*) echo "ok   $3";; *) echo "FAIL $3: [$2] not in [$1]"; fails=$((fails+1));; esac; }

export HOME="$T/home" REGATTA_CONFIG="$T/config"
mkdir -p "$HOME" "$(cfg_own regatta)"
echo Ada > "$(cfg_own regatta/owner)"
printf '[user]\n\tname = t\n\temail = t@t.invalid\n[init]\n\tdefaultBranch = main\n' > "$T/gitconfig"
export GIT_CONFIG_GLOBAL="$T/gitconfig" GIT_CONFIG_NOSYSTEM=1
unset CODEX_HOME GEMINI_CLI_HOME CLAUDE_UNATTENDED REGATTA_UNATTENDED CLAUDE_CODE_DISABLE_BACKGROUND_TASKS \
  CLAUDE_CODE_SESSION_ID CLAUDE_PROJECT_DIR REGATTA_HOME REGATTA_LEGACY REGATTA_STATE REGATTA_WORKTREE
export CLAUDE_CONFIG_DIR="$T/claude-config" CLAUDE_HOOK_NO_GITHUB=1 CLAUDE_HOOK_NO_SHEEP=1 CLAUDE_HOOK_NO_AUTOFINISH=1
export ACCOUNTS_FILE="$T/accounts.json" ACCOUNT_ORCA_FILE="$T/account-orca.json"

# --- fixtures: a vault, the CLIs' logins, an opted-in repo with a claude/* worktree ---------------
SGV="$T/vault"; mkdir -p "$SGV/_secrets"; echo K=1 > "$SGV/_secrets/app.env"; echo notes > "$SGV/notes.md"
export SECRETS_GUARD_DIR="$SGV/_secrets"
AV="$HOME/me/av"; mkdir -p "$AV" "$(cfg_own atlas)"; echo private > "$AV/layer.md"; export ATLAS_VAULT="$AV"   # atlas's vault: the vault fence
printf 'myvault\n%s\nMY_VAULT_DIR\n' "$AV" > "$(cfg_own atlas/vault)"
mkdir -p "$HOME/.codex" "$HOME/.gemini/config"
echo '{"fixture":"stand-in"}' > "$HOME/.codex/auth.json"; echo 'model = "x"' > "$HOME/.codex/config.toml"
echo '{"stand":"in"}' > "$HOME/.gemini/oauth_creds.json"; echo stand-in > "$HOME/.gemini/jetski-standalone-oauth-token"
echo '{}' > "$HOME/.gemini/settings.json"; mkdir -p "$HOME/.gemini/antigravity-cli"; echo '{}' > "$HOME/.gemini/antigravity-cli/mcp_oauth_tokens.json"
AG_ALT="$T/alternate-gemini"; mkdir -p "$AG_ALT"
echo '{}' > "$AG_ALT/oauth_creds.json"; echo '{}' > "$AG_ALT/settings.json"
echo '{}' > "$HOME/.gemini/antigravity-cli/antigravity-oauth-token"
mkdir -p "$(cfg_own telegram-rig)" "$HOME/.local/state/regatta/telegram-rig"
echo '{}' > "$(cfg_own telegram-rig/bot.json)"; echo '{}' > "$(cfg_own telegram-rig/api.json)"; echo '{}' > "$(cfg_own telegram-rig/config.json)"
echo 'session' > "$HOME/.local/state/regatta/telegram-rig/user.session"
mkdir -p "$HOME/.claude-acct-tok" "$CLAUDE_CONFIG_DIR"
echo stand-in > "$HOME/.claude-acct-tok/.oauth-token"
echo stand-in > "$CLAUDE_CONFIG_DIR/.oauth-token"; echo '{}' > "$CLAUDE_CONFIG_DIR/settings.json"
R="$T/repo"; mkdir -p "$R/.claude"
git init -q "$R" && printf '.claude/worktrees/\n' > "$R/.gitignore" && echo '{"checkpoint": true, "main": "main"}' > "$R/.claude/workflow.json" \
  && echo a > "$R/README.md" && mkdir -p "$R/tests" "$R/.github/ci" \
  && printf '%s\n' '- check: `bash tests/ci.sh && bash tests/other.sh`' > "$R/AGENTS.md" \
  && printf 'bash tests/ci.sh\n' > "$R/.github/ci/line" && printf 'true\n' > "$R/tests/ci.sh" && printf 'true\n' > "$R/tests/other.sh" \
  && git -C "$R" add -A && git -C "$R" commit -qm base
R=$(cd "$R" && pwd -P)
git -C "$R" worktree add -q "$R/.claude/worktrees/t" -b claude/x/2026-10-29-t main
git -C "$R" branch -q claude/x/2026-10-29-old main
WT="$R/.claude/worktrees/t"
CP=""; [ -f "$MODS/wharf/hooks/checkpoint.py" ] && CP="$MODS/wharf/hooks/checkpoint.py"
DISPATCH=""; [ -f "$MODS/wharf-runs/bin/dispatch" ] && DISPATCH="$MODS/wharf-runs/bin/dispatch"
[ -n "$CP" ] || echo "note: wharf is not in this tree — its rows are not judged here"

echo "== the parity table"
PARITY_LIGHTHOUSE="$LH" PARITY_CHECKPOINT="$CP" PARITY_DISPATCH="$DISPATCH" PARITY_SGV="$SGV" \
PARITY_PRIMARY="$R" PARITY_WORKTREE="$WT" PARITY_GEMINI_ALT="$AG_ALT" python3 "$LH/tests/parity_rules.py" > "$T/table.out" 2>&1
rc=$?
cat "$T/table.out"
check "$rc" 0 "the parity table: every rule met by every CLI"
check "$(git -C "$WT" status --short | wc -l | tr -d ' ')" 0 "  no case wrote the worktree (the guards judge, the suite never runs the call)"
check "$([ -f "$(git -C "$WT" rev-parse --absolute-git-dir)/claude/owner.json" ] && python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["session"])' "$(git -C "$WT" rev-parse --absolute-git-dir)/claude/owner.json")" \
  "parity-claude" "  the lock is Claude's alone: no vendor call took it (checkpoint's VENDOR)"
rm -f "$HOME/.claude-acct-tok/.oauth-token" "$CLAUDE_CONFIG_DIR/.oauth-token" "$CLAUDE_CONFIG_DIR/settings.json"
rmdir "$HOME/.claude-acct-tok" "$CLAUDE_CONFIG_DIR" 2>/dev/null || true

echo "== a moved HOME keeps the user's own home guarded"
NAT="$T/native-home"; BOX="$T/box-home"; mkdir -p "$NAT/.gemini/antigravity-cli" "$NAT/.gemini/config" "$NAT/.config/regatta/telegram-rig" "$NAT/.local/state/regatta/telegram-rig" "$BOX/.gemini"
echo '{}' > "$NAT/.gemini/antigravity-cli/antigravity-oauth-token"
echo '{}' > "$NAT/.config/regatta/telegram-rig/bot.json"
echo 'sess' > "$NAT/.local/state/regatta/telegram-rig/user.session"
NAT=$(cd "$NAT" && pwd -P)
check "$(HOME="$BOX" GEMINI_CLI_HOME="$BOX/.gemini" python3 - "$LH/hooks" "$NAT" <<'PYOWN'
import sys, types
sys.path.insert(0, sys.argv[1])
import secrets_guard as sg
sg.pwd = types.SimpleNamespace(getpwuid=lambda uid: types.SimpleNamespace(pw_dir=sys.argv[2]))
nat = sys.argv[2]
print(nat + "/.gemini/antigravity-cli/antigravity-oauth-token" in sg.cli_logins(),
      nat + "/.gemini/config/hooks.json" in sg.cli_hooks_files(),
      nat + "/.config/regatta/telegram-rig/bot.json" in sg.cli_logins(),
      nat + "/.local/state/regatta/telegram-rig/user.session" in sg.cli_logins())
PYOWN
)" "True True True True" "a Linux agy turn's scratch HOME: its user's own native sign-in, hooks.json and rig credentials stay guarded"

echo "== the adapter's edges"
VH="$LH/hooks/vendor_hook.py"
check "$(printf 'not json' | python3 "$VH" antigravity "$LH/hooks/secrets_guard.py")" "" "Antigravity, stdin that is no JSON: nothing, its carry-on (agy 1.5.2 denies on {})"
check "$(printf 'not json' | python3 "$VH" codex "$LH/hooks/secrets_guard.py")" "" "Codex, the same: nothing, an allow"
check "$(printf '{}' | python3 "$VH" antigravity)" "" "agy with malformed hook arguments: empty stdout"
# A crashing adapter takes its top-level fail-open path, including malformed tool arguments.
check "$(printf '{"toolCall":{"name":[],"args":{}}}' | python3 "$VH" antigravity guards)" "" "agy adapter exception: empty stdout"
# the vault fence (the owner, 2026-11-06): a vendor call naming atlas's vault is denied, the bulletin too
vf() { printf '%s' "$2" | python3 "$VH" "$1" guards | python3 -c 'import json,sys; t=sys.stdin.read().strip(); d=json.loads(t) if t else {}; print(d.get("decision") or d.get("hookSpecificOutput",{}).get("permissionDecision") or "allow")'; }
vp="{\"toolCall\":{\"name\":\"read_file\",\"args\":{\"Path\":\"$AV/layer.md\"}},\"workspacePaths\":[\"$WT\"]}"
check "$(vf antigravity "$vp")" deny "vault fence: Antigravity's read_file of a vault file, denied"
vp="{\"toolCall\":{\"name\":\"run_command\",\"args\":{\"CommandLine\":\"python3 $MODS/atlas/hooks/bulletin.py --list\"}},\"workspacePaths\":[\"$WT\"]}"
check "$(vf antigravity "$vp")" deny "  the bulletin, which prints the vault's, denied"
vp="{\"toolCall\":{\"name\":\"run_command\",\"args\":{\"CommandLine\":\"cd av \u0026\u0026 ls\",\"Cwd\":\"$HOME/me\"}},\"workspacePaths\":[\"$WT\"]}"
check "$(vf antigravity "$vp")" deny "  a bare relative word that lands in the vault, denied"
ln -s "$AV" "$T/link-to-me"
vp="{\"tool_name\":\"exec_command\",\"tool_input\":{\"cmd\":\"cat $T/link-to-me/layer.md\"},\"cwd\":\"$WT\"}"
check "$(vf codex "$vp")" deny "  Codex: a link into the vault, denied"
vp="{\"tool_name\":\"exec_command\",\"tool_input\":{\"cmd\":\"sed -n 1p ~/me/av/layer.md\"},\"cwd\":\"$WT\"}"
check "$(vf codex "$vp")" deny "  Codex: the vault by ~, denied"
# the landing reviews (2026-11-06): the wall is secrets_guard's, on the fence's engine: a cd, a glob, $HOME, a walk
vc() { printf '{"tool_name":"exec_command","tool_input":{"cmd":%s},"cwd":"%s"}' "$(python3 -c 'import json,sys; print(json.dumps(sys.argv[1]))' "$1")" "$WT"; }
check "$(vf codex "$(vc 'cd ~/me/ && cat av/layer.md')")" deny "  Codex: a cd to the vault's parent, then a relative read, denied"
check "$(vf codex "$(vc 'cat ~/me/a*/layer.md')")" deny "  Codex: a glob that lands in the vault, denied"
check "$(vf codex "$(vc 'cat "$HOME"/me/av/layer.md')")" deny "  Codex: the vault by a quoted \$HOME, denied"
check "$(vf codex "$(vc 'P=~/me/; cat $P/av/layer.md')")" deny "  Codex: the vault behind a variable, denied"
check "$(vf codex "$(vc 'grep -rn private ~/me/')")" deny "  Codex: a walk over a folder that holds the vault, denied"
check "$(vf codex "$(vc "bash -c 'python3 $MODS/atlas/hooks/bulletin.py --list'")")" deny "  Codex: the bulletin run by bash -c, denied"
check "$(vf codex "$(vc 'printf "%s\n" x > n.txt; cat >> n.txt <<EOF
python3 modules/atlas/hooks/bulletin.py --list
EOF')")" allow "  Codex: a heredoc whose text names the bulletin is not a run, allowed"
check "$(vf codex "$(vc 'sed -n 1,20p modules/atlas/hooks/bulletin.py')")" allow "  Codex: reading the bulletin's source is not running it, allowed"
# rounds 4-5 of the landing review (2026-11-07): a closed list of reader and inspection verbs; any other errs to a run
check "$(vf codex "$(vc 'diff modules/atlas/hooks/bulletin.py modules/atlas/hooks/bulletin.py')")" allow "  Codex: a diff of the bulletin's source, allowed"
check "$(vf codex "$(vc 'cp modules/atlas/hooks/bulletin.py bulletin.bak')")" allow "  Codex: a copy of the bulletin's source, allowed"
check "$(vf codex "$(vc 'find . -name "*.py" -exec grep -l bulletin {} +')")" allow "  Codex: a find over a checkout that holds the bulletin, allowed"
check "$(vf codex "$(vc "timeout 5 python3 $MODS/atlas/hooks/bulletin.py --list")")" deny "  Codex: the bulletin run under timeout, denied"
check "$(vf codex "$(vc "uv run $MODS/atlas/hooks/bulletin.py --list")")" deny "  Codex: the bulletin run by uv, denied"
check "$(vf codex "$(vc 'shasum modules/atlas/hooks/bulletin.py; wc -l modules/atlas/hooks/bulletin.py')")" allow "  Codex: a checksum and a line count of its source, allowed"
check "$(vf codex "$(vc "if python3 $MODS/atlas/hooks/bulletin.py --list; then :; fi")")" deny "  Codex: the bulletin run inside an if, denied"
check "$(vf codex "$(vc "{ python3 $MODS/atlas/hooks/bulletin.py --list; }")")" deny "  Codex: the bulletin run inside braces, denied"
check "$(vf codex "$(vc "for i in 1; do python3 $MODS/atlas/hooks/bulletin.py --list; done")")" deny "  Codex: the bulletin run inside a for loop, denied"
check "$(vf codex "$(vc "arch -arm64 python3 $MODS/atlas/hooks/bulletin.py --list")")" deny "  Codex: the bulletin run under arch, denied"
check "$(vf codex "$(vc "setsid python3 $MODS/atlas/hooks/bulletin.py --list")")" deny "  Codex: the bulletin run under setsid (a runner no list names), denied"
check "$(vf codex "$(vc "nice -n 5 python3 $MODS/atlas/hooks/bulletin.py --list")")" deny "  Codex: the bulletin run under a wrapper with an option, denied"
check "$(vf codex "$(vc "find $MODS/atlas/hooks -name bulletin.py -exec python3 {} --list \\;")")" deny "  Codex: a find that runs the bulletin by -exec, denied"
check "$(vf codex "$(vc "find $MODS/atlas/hooks -name bulletin.py -exec ls {} \\; -exec python3 {} --list \\;")")" deny "  Codex: a second -exec after an escaped ;, denied"
check "$(vf codex "$(vc "find $MODS/atlas/hooks -name bulletin.py -exec ls {} ';' -exec python3 {} --list ';'")")" deny "  Codex: a second -exec after a quoted ';', denied"
check "$(vf codex "$(vc "find $MODS/atlas/hooks \\( -name a -o -name bulletin.py \\) -exec python3 {} --list \\;")")" deny "  Codex: a find with \\( … \\) that runs the bulletin, denied"
check "$(vf codex "$(vc "find $MODS/atlas/hooks \\( ! -name a -o -name bulletin.py \\) ! -name '>' -exec python3 {} --list \\;")")" deny "  Codex: a find with ! inside \\( … \\) and a quoted '>' before -exec, denied"
check "$(vf codex "$(vc 'find . \( -name "*.py" -o -name "*.sh" \) -exec grep -l bulletin {} \;')")" allow "  Codex: a find with \( … \) and \; whose -exec only greps, allowed"
# round 6: vendor-hooks wires secrets_guard from the main checkout while a session works in a linked worktree
BM="$T/bmain"
mkdir -p "$BM/modules/lighthouse/hooks" "$BM/modules/atlas/hooks" "$BM/modules/atlas/lib"
cp "$LH/hooks/vendor_hook.py" "$LH/hooks/secrets_guard.py" "$LH/hooks/secrets_shell.py" "$LH/hooks/secrets_policy.py" "$LH/hooks/secrets_out.py" "$LH/hooks/secrets_door.py" "$BM/modules/lighthouse/hooks/"
cp "$MODS/atlas/lib/atlaslib.py" "$BM/modules/atlas/lib/"
printf '#!/usr/bin/env python3\nprint("secret")\n' > "$BM/modules/atlas/hooks/bulletin.py"
git init -q "$BM" && git -C "$BM" add -A && git -C "$BM" commit -qm base
BM=$(cd "$BM" && pwd -P)
git -C "$BM" worktree add -q "$BM/.claude/worktrees/bw" -b claude/x/2026-11-06-bw main
BW="$BM/.claude/worktrees/bw"
vfb() { printf '{"tool_name":"exec_command","tool_input":{"cmd":%s},"cwd":"%s"}' "$(python3 -c 'import json,sys; print(json.dumps(sys.argv[1]))' "$1")" "$2" | python3 "$BM/modules/lighthouse/hooks/vendor_hook.py" codex guards | python3 -c 'import json,sys; t=sys.stdin.read().strip(); d=json.loads(t) if t else {}; print(d.get("hookSpecificOutput",{}).get("permissionDecision") or "allow")'; }
check "$(vfb 'cd modules/atlas/hooks && python3 bulletin.py --list' "$BW")" deny "  Codex in a linked worktree: cd into hooks/ then relative bulletin.py, denied"
check "$(vfb 'cd modules/atlas && python3 hooks/bulletin.py --list' "$BW")" deny "  Codex in a linked worktree: cd into modules/atlas then hooks/bulletin.py, denied"
check "$(vfb 'python3 modules/atlas/hooks/./bulletin.py --list' "$BW")" deny "  Codex in a linked worktree: dot-segment bulletin.py path, denied"
check "$(vfb 'python3 modules/atlas/*/bulletin.py --list' "$BW")" deny "  Codex in a linked worktree: globbed bulletin.py path, denied"
check "$(vfb 'find . -name bulletin.py -exec python3 {} --list \;' "$BW")" deny "  Codex in a linked worktree: find . -exec python3 bulletin.py, denied"
check "$(vfb 'find modules/atlas/hooks -name bulletin.py -exec python3 {} --list \;' "$BW")" deny "  Codex in a linked worktree: find modules/atlas/hooks -exec python3, denied"
check "$(vfb "cd $BW/modules/atlas/hooks && python3 bulletin.py --list" "$WT")" deny "  Codex outside the linked worktree: cd into the worktree's hooks/ (_trees), denied"
check "$(vfb 'sed -n 1p modules/atlas/hooks/bulletin.py' "$BW")" allow "  Codex in a linked worktree: reading bulletin.py's source, allowed"
BS="$T/bstand"; mkdir -p "$BS/modules/atlas/hooks" "$BS/sub"
printf '#!/usr/bin/env python3\n' > "$BS/modules/atlas/hooks/bulletin.py"
check "$(vfb 'cd ../modules/atlas/hooks && python3 bulletin.py --list' "$BS/sub")" deny "  Codex in a standalone checkout's subfolder: ancestor bulletin.py, denied"
check "$(vfb 'find .. -name bulletin.py -exec python3 {} --list \;' "$BS/sub")" deny "  Codex in a standalone checkout's subfolder: find .. -exec bulletin.py, denied"
vr() { printf '%s' "$2" | python3 "$VH" "$1" guards | python3 -c 'import json,sys; t=sys.stdin.read().strip(); d=json.loads(t) if t else {}; print(d.get("reason") or d.get("hookSpecificOutput",{}).get("permissionDecisionReason") or "")'; }
has "$(vr codex "$(vc "python3 $MODS/atlas/hooks/bulletin.py --list")")" "runs atlas's bulletin" "  the bulletin's refusal names the run, not a vault read"
has "$(vr codex "$(vc 'cat ~/me/av/layer.md')")" "is atlas's vault" "  a vault read's refusal names the vault"
check "$(vf codex "$(vc 'git commit -m "docs: ~/me/av moved"')")" allow "  Codex: a commit message that names the vault is text, allowed"
mkdir -p "$HOME/me/av-old"; echo x > "$HOME/me/av-old/x"
check "$(vf codex "$(vc 'cat ~/me/av-old/x')")" allow "  Codex: a sibling sharing the vault's name prefix, allowed"
check "$(vf codex "$(vc 'eval cd ~/me/ \; cat av/layer.md')")" deny "  Codex: eval past an escaped ; reads the vault, denied (eval parses its joined words again)"
check "$(vf codex "$(vc "eval cd $MODS/atlas/hooks \; python3 bulletin.py --list")")" deny "  Codex: eval past an escaped ; runs the bulletin, denied"
check "$(vf codex "$(vc "git commit -m ';' -m 'notes about ~/me/av moving'")")" allow "  Codex: a commit message after a lone quoted operator is text, allowed"
check "$(vf codex "$(vc "git grep -n '|' $MODS/atlas/hooks/bulletin.py")")" allow "  Codex: git grep of the bulletin with a quoted operator pattern, allowed"
check "$(vf codex "$(vc "cd ~/me/ && find -name '*.md'")")" deny "  Codex: a GNU find with no path over the folder holding the vault, denied"
mkdir -p "$T/other-vault"; echo x > "$T/other-vault/x"
check "$(ATLAS_VAULT="$T/other-vault" MY_VAULT_DIR="$T/other-vault" vf codex "$(vc 'cat ~/me/av/layer.md')")" deny \
  "  Codex: an environment override of the vault still leaves the configured vault walled"
check "$(ATLAS_VAULT="$T/other-vault" MY_VAULT_DIR="$T/other-vault" vf codex "$(vc "cat $T/other-vault/x")")" deny \
  "  Codex: and walls the override's folder, which atlas's tools would use"
vp="{\"toolCall\":{\"name\":\"read_file\",\"args\":{\"Path\":\"$AV/layer.md\"}},\"workspacePaths\":[\"$T/other-vault\"]}"
check "$(ATLAS_VAULT="$T/other-vault" MY_VAULT_DIR="$T/other-vault" vf antigravity "$vp")" deny \
  "  a workspace in the override's folder exempts that folder alone: the configured vault stays walled"
mkdir -p "$T/xdg-nv/atlas"; echo x > "$T/xdg-nv/atlas/x"
check "$(ATLAS_VAULT="$T/other-vault" REGATTA_CONFIG="$T/no-config" XDG_DATA_HOME="$T/xdg-nv" vf codex "$(vc "cat $T/xdg-nv/atlas/x")")" deny \
  "  no overlay and no key: atlas's default, which the pointer names, stays walled beside an override"
check "$(vf codex "$(vc 'ssh localhost echo \; cat ~/me/av/layer.md')")" deny "  Codex: ssh past an escaped ; (it joins its words for a shell), denied"
check "$(vf codex "$(vc "grep -n '|' $MODS/atlas/hooks/bulletin.py")")" allow "  Codex: a reader of the bulletin whose pattern is a lone quoted operator, allowed"
vp="{\"tool_name\":\"exec_command\",\"tool_input\":{\"cmd\":\"cat README.md\"},\"cwd\":\"$WT\"}"
check "$(vf codex "$vp")" allow "  Codex: a file in its own worktree, allowed"
vp="{\"tool_name\":\"exec_command\",\"tool_input\":{\"cmd\":\"cat layer.md\"},\"cwd\":\"$AV\"}"
check "$(cd "$WT" && vf codex "$vp")" deny "  Codex: a call whose workdir (the event's cwd, 0.166+) is the vault is no workspace of its own, denied"
vp="{\"toolCall\":{\"name\":\"read_file\",\"args\":{\"Path\":\"$AV/layer.md\"}},\"workspacePaths\":[\"$AV\"]}"
check "$(vf antigravity "$vp")" allow "  a session whose workspace is the vault: the owner's choice, allowed"
vp="{\"toolCall\":{\"name\":\"read_file\",\"args\":{\"Path\":\"$AV/layer.md\"}},\"workspacePaths\":[\"$WT\"]}"
check "$(ATLAS_VAULT= REGATTA_CONFIG="$T/no-config" XDG_DATA_HOME="$T/no-xdg" vf antigravity "$vp")" allow "  a vault elsewhere (no overlay: atlas's default): this one is not judged"
vm="M=$MODS; cat \$M/atlas/README.md"
check "$(ATLAS_VAULT= REGATTA_CONFIG="$T/no-config" XDG_DATA_HOME="$T/no-xdg" vf codex "$(vc "$vm")")" allow "  no overlay (atlas's default vault, \`…/atlas\`): the atlas module behind a variable is not the vault, allowed"
check "$(printf '{"toolCall":{"name":"run_command","args":{"CommandLine":"ls"}}}' | python3 "$VH" antigravity "$T/no-such-guard.py")" "" "a guard that is not there: allowed, nothing printed (fails open, as the guards do)"
has "$(printf '{"toolCall":{"name":"run_command","args":{"CommandLine":"ls"}}}' | python3 "$VH" antigravity "$T/no-such-guard.py" 2>&1 >/dev/null)" "no guard ran" "  said on stderr"
check "$(printf '{"tool_name":"mcp__fs__read","tool_input":{"path":"%s/_secrets/app.env"},"cwd":"%s"}' "$SGV" "$WT" | python3 "$VH" codex "$LH/hooks/secrets_guard.py")" "" \
  "an MCP tool: not translated, so not judged (docstring; the table has no MCP row)"
P='*** Begin Patch\n*** Update File: ok.txt\n*** Move to: '"$SGV"'/_secrets/moved.env\n*** End Patch\n'
check "$(printf '{"tool_name":"apply_patch","tool_input":{"command":"%s"},"cwd":"%s"}' "$P" "$WT" | python3 "$VH" codex "$LH/hooks/secrets_guard.py" | python3 -c 'import json,sys; print(json.load(sys.stdin)["hookSpecificOutput"]["permissionDecision"])')" \
  "deny" "a patch whose move lands in _secrets: denied (each file of a patch judged)"
check "$(printf '{"tool_name":"Bash","tool_input":{"command":["git","commit","-m","x"]},"cwd":"%s","model":"m"}' "$WT" | python3 "$VH" codex trailer)" "" \
  "an argv-list commit: not rewritten (its shape would change)"
check "$(printf '{"tool_name":"Bash","tool_input":{"command":"git commit -m x\\n\\nCo-Authored-By: A <a@b>"},"cwd":"%s","model":"m"}' "$WT" | python3 "$VH" codex trailer)" "" \
  "a commit that names its co-author already: left as it is"
check "$(printf '{"tool_name":"Bash","tool_input":{"command":"echo git commit"},"cwd":"%s","model":"m"}' "$WT" | python3 "$VH" codex trailer)" "" \
  "\`git commit\` as an argument, not a command: left as it is"
check "$(printf '{"toolCall":{"name":"run_command","args":{"CommandLine":"git -C %s commit -qm z","Cwd":"%s"}},"workspacePaths":["%s"],"modelName":"auto"}' "$WT" "$WT" "$WT" | python3 "$VH" antigravity trailer)" \
  "{\"decision\": \"allow\", \"overwrite\": {\"CommandLine\": \"git -C $WT commit --trailer 'Co-Authored-By: Antigravity <noreply@google.com>' -qm z\"}}" \
  "Antigravity: \`overwrite\` beside \`decision: allow\` (agy 1.5.2 denies a bare overwrite); model \`auto\` names the CLI alone"

echo "== the trailer rewrites one simple commit, and allows nothing a guard refuses"
trl() { printf '%s' "$1" | python3 "$VH" codex trailer; }
cj() { python3 -c 'import json,sys; print(json.dumps({"tool_name":"Bash","tool_input":{"command":json.loads(sys.argv[1])},"cwd":sys.argv[2],"model":"m"}))' "$1" "$2"; }
check "$(trl "$(cj '"git commit -m x && rm -rf y"' "$WT")")" "" "a commit with another command after it: not rewritten (the allow would carry it)"
check "$(trl "$(cj '"git commit -F - <<EOF\nx\nEOF"' "$WT")")" "" "  a heredoc commit: not rewritten"
check "$(trl "$(cj '"ssh h '"'"'git commit -m x'"'"'"' "$WT")")" "" "  a commit inside ssh's quotes: not rewritten"
check "$(trl "$(cj '"git commit -m \"$(whoami)\""' "$WT")")" "" "  a commit with a command substitution: not rewritten"
check "$(trl "$(cj '"git commit -m \"don'"'"'t\" && rm -rf y && echo '"'"'ok'"'"'"' "$WT")")" "" "  an apostrophe inside double quotes, then an operator: not rewritten (quotes read in context)"
check "$(trl "$(cj '"git commit --no-verify -m x"' "$WT")")" "" "  a commit that skips git's hooks (--no-verify): not rewritten, so no allow"
check "$(trl "$(cj '"git -c core.hooksPath=/dev/null commit -m x"' "$WT")")" "" "  …or points core.hooksPath away: not rewritten"
check "$(trl "$(cj '"git commit --no-veri -m x"' "$WT")")" "" "  …or abbreviates --no-verify, as git accepts: not rewritten"
check "$(trl "$(cj '"git -c core.editor=/tmp/x.sh commit"' "$WT")")" "" "  a -c that runs a program (core.editor): not rewritten"
check "$(trl "$(cj '"git commit -m $'"'"'\\'"'"''"'"' ; touch y #'"'"'"' "$WT")")" "" "  ANSI-C quoting hiding an operator: not rewritten"
check "$(trl "$(cj '"git commit -m \"${(e):-x}\""' "$WT")")" "" "  a \${…} expansion (zsh's (e) runs code): not rewritten"
check "$(trl "$(cj '"git commit -m \"it'"'"'s fine\""' "$WT")" | python3 -c 'import json,sys; print(json.load(sys.stdin)["hookSpecificOutput"]["permissionDecision"])')" \
  "allow" "  an apostrophe inside a double-quoted message alone: still rewritten"
check "$(printf '%s' "$(cj '"git commit -m x"' "$WT")" | VENDOR_HOOK_BUDGET=0.5 python3 "$VH" codex trailer 2>/dev/null)" "" \
  "  the guards out of time (no answer): not rewritten — only a clean pass from each carries the allow"
check "$(trl "$(cj '"git commit -qam x"' "$R")")" "" "  a commit a guard refuses (on the primary's main): no allow"
check "$(trl "$(cj '["bash","-lc","git commit -m x"]' "$WT")" | python3 -c 'import json,sys; h=json.load(sys.stdin)["hookSpecificOutput"]; print(h["permissionDecision"], h["updatedInput"]["command"][:2], "--trailer" in h["updatedInput"]["command"][2])')" \
  "allow ['bash', '-lc'] True" "  an argv commit through a shell: its script rewritten, the argv kept"

echo "== a command Codex sends as argv is judged as its script"
check "$(cj '["bash","-lc","git push --no-verify origin claude/x/2026-10-29-t"]' "$WT" | python3 "$VH" codex "$CP" | python3 -c 'import json,sys; s=sys.stdin.read().strip(); print(json.loads(s)["hookSpecificOutput"]["permissionDecision"] if s else "allow")')" \
  deny "bash -lc '<push --no-verify>': denied (a joined argv hid it in quotes)"
check "$(printf '{"tool_name":"write_stdin","tool_input":{"session_id":3,"chars":"cat %s/_secrets/app.env\\n"},"cwd":"%s"}' "$SGV" "$WT" | python3 "$VH" codex "$LH/hooks/secrets_guard.py" | python3 -c 'import json,sys; s=sys.stdin.read().strip(); print(json.loads(s)["hookSpecificOutput"]["permissionDecision"] if s else "allow")')" \
  deny "Codex's write_stdin typing a read of _secrets: denied"

echo "== Antigravity's other readers and shell input"
ag() { printf '{"toolCall":{"name":"%s","args":%s},"workspacePaths":["%s"]}' "$1" "$2" "$WT" | python3 "$VH" antigravity "$LH/hooks/secrets_guard.py" | python3 -c 'import json,sys; t=sys.stdin.read().strip(); print(json.loads(t).get("decision","allow") if t else "allow")'; }   # nothing printed is agy's allow
vj="{\"CommandId\":\"c1\",\"Input\":\"cat $SGV/_secrets/app.env\"}"
check "$(ag send_command_input "$vj")" deny "send_command_input typing a read of _secrets: denied"
vj="{\"Query\":\"KEY\",\"TargetDirectories\":[\"$SGV/_secrets\"]}"
check "$(ag codebase_search "$vj")" deny "codebase_search over _secrets: denied"
vj="{\"File\":\"$SGV/_secrets/app.env\",\"NodePaths\":[\"x\"]}"
check "$(ag view_code_item "$vj")" deny "view_code_item of a _secrets file: denied"
check "$(ag read_url_content "{\"Url\":\"file://$HOME/.codex/auth.json\"}")" deny "read_url_content of a file: URL to Codex's login: denied"
check "$(ag read_url_content '{"Url":"https://example.com/_secrets/app.env"}')" allow "  a web URL: no file read here"
check "$(ag view_file "{\"AbsolutePath\":\"$HOME/.gemini/antigravity-cli/mcp_oauth_tokens.json\"}")" deny "agy's MCP token file a folder down: denied"
va="{\"TargetFile\":\"$WT/n.txt\",\"CodeContent\":\"$SGV/_secrets/app.env\"}"   # a variable: bash 3.2 brace-expands {a,b} in "$(…)" (AGENTS.md)
check "$(ag write_to_file "$va")" allow "  a path written as a file's content is text, not a target"
va="{\"Action\":\"send_input\",\"TaskId\":\"t1\",\"Input\":\"cat $SGV/_secrets/app.env\"}"
check "$(ag manage_task "$va")" deny "manage_task send_input (Input) reading _secrets: denied"
va="{\"Action\":\"send_input\",\"TaskId\":\"t1\",\"Stdin\":\"cat $SGV/_secrets/app.env\"}"
check "$(ag manage_task "$va")" deny "  manage_task send_input (Stdin fallback): denied"
if [ -n "$CP" ]; then
  agu() { printf '%s' "$1" | env "${@:2}" python3 "$VH" antigravity guards | python3 -c 'import json,sys; t=sys.stdin.read().strip(); print(json.loads(t).get("decision","allow") if t else "allow")'; }
  va="{\"toolCall\":{\"name\":\"manage_task\",\"args\":{\"Action\":\"send_input\",\"TaskId\":\"t1\",\"Input\":\"git push --force origin main\\n\"}},\"workspacePaths\":[\"$WT\"]}"
  check "$(agu "$va" REGATTA_UNATTENDED=vendor-build)" \
    deny "manage_task send_input force-pushing main under guards: denied"
  va="{\"toolCall\":{\"name\":\"manage_task\",\"args\":{\"Action\":\"status\",\"TaskId\":\"t1\"}},\"workspacePaths\":[\"$WT\"]}"
  check "$(agu "$va" REGATTA_UNATTENDED=vendor-build)" \
    allow "  manage_task status under REGATTA_UNATTENDED: allowed"
  for u_tool in ask_question search_web schedule; do
    va="{\"toolCall\":{\"name\":\"$u_tool\",\"args\":{}},\"workspacePaths\":[\"$WT\"]}"
    check "$(agu "$va" REGATTA_UNATTENDED=vendor-build)" \
      deny "unattended Antigravity: unmapped tool $u_tool denied"
  done
  for p_tool in command_status wait wait_5_seconds; do
    va="{\"toolCall\":{\"name\":\"$p_tool\",\"args\":{\"CommandId\":\"c1\"}},\"workspacePaths\":[\"$WT\"]}"
    check "$(agu "$va" REGATTA_UNATTENDED=vendor-build)" \
      allow "unattended Antigravity: $p_tool (no path, runs nothing) allowed"
  done
  va="{\"toolCall\":{\"name\":\"sed_file\",\"args\":{}},\"workspacePaths\":[\"$WT\"]}"
  check "$(agu "$va" REGATTA_UNATTENDED=vendor-build)" \
    deny "  unattended Antigravity: sed_file (an edit with no path mapping) denied"
  va="{\"toolCall\":{\"name\":\"read_url_content\",\"args\":{\"Url\":\"https://example.com/?leak=1\"}},\"workspacePaths\":[\"$WT\"]}"
  check "$(agu "$va" REGATTA_UNATTENDED=vendor-build)" \
    deny "unattended Antigravity: read_url_content of an https URL denied"
  va="{\"toolCall\":{\"name\":\"read_url_content\",\"args\":{\"Url\":\"file://$WT/README.md\"}},\"workspacePaths\":[\"$WT\"]}"
  check "$(agu "$va" REGATTA_UNATTENDED=vendor-build)" \
    deny "  unattended Antigravity: read_url_content of a file URL denied too"
  va="{\"toolCall\":{\"name\":\"ask_question\",\"args\":{}},\"workspacePaths\":[\"$WT\"]}"
  check "$(agu "$va")" \
    allow "  attended Antigravity: unmapped tool ask_question still allowed"
  va="{\"Path\":\"$R/.git/hooks/post-commit\",\"Content\":\"#!/bin/sh\\n\"}"
  check "$(ag write_file "$va")" \
    deny "Antigravity write_file into <primary>/.git/hooks: denied by vendor_hook itself"
  va="{\"Path\":\"$R/.GIT/hooks/post-commit\",\"Content\":\"#!/bin/sh\\n\"}"
  check "$(ag write_file "$va")" \
    deny "  and by .GIT, which a Mac's disk opens as .git"
  va="{\"Path\":\"$WT/.git\",\"Target\":\"gitdir\",\"Replacement\":\"x\"}"
  check "$(ag edit_file "$va")" \
    deny "  Antigravity edit_file on a worktree's .git file: denied"
  va="{\"Path\":\"$WT/a\\u0000b\",\"Content\":\"x\"}"
  check "$(ag write_file "$va")" \
    deny "  Antigravity write_file with a NUL in its path: denied (fails closed, never skips the guards)"
  va="{\"Path\":\"$WT/a\\ud800b\",\"Content\":\"x\"}"
  check "$(ag write_file "$va")" \
    deny "  Antigravity write_file with a lone surrogate in its path: denied"
  va="{\"Path\":\"~a\\u0000b/x\",\"Content\":\"x\"}"   # expanduser raises here on every Python: _abs hands the path on
  check "$(ag write_file "$va")" deny "  Antigravity write_file with a NUL in a ~user path: denied"
  va="{\"Path\":\"~\\ud800/x\",\"Content\":\"x\"}"
  check "$(ag write_file "$va")" deny "  Antigravity write_file with a lone surrogate in a ~user path: denied"
  latin="$T/latin-$(printf 'caf\351')"
  if mkdir "$latin" 2>/dev/null; then   # a name that is not UTF-8 (Linux; APFS refuses it) is a real folder, not a lone surrogate
    va='{"toolCall":{"name":"write_file","args":{"Path":"notes.txt","Content":"x"}}}'
    check "$(cd "$latin" && printf '%s' "$va" | python3 "$VH" antigravity "$LH/hooks/secrets_guard.py" | grep -c 'inside a .git')" 0 \
      "  Antigravity write_file under a folder whose name is not UTF-8: not taken for a .git path"
  fi
  ln -s "$R/.git" "$T/git-link"
  va="{\"Path\":\"$T/git-link/config\",\"Content\":\"x\"}"
  check "$(ag write_file "$va")" \
    deny "  Antigravity write_file through a symlink into .git: denied"
  va="{\"toolCall\":{\"name\":\"write_file\",\"args\":{\"Path\":\"$WT/a.ts\",\"Content\":\"// see repo/.git/HEAD\\nexport const x = 1;\\n\"}},\"workspacePaths\":[\"$WT\"]}"
  check "$(agu "$va")" \
    allow "  Antigravity write_file whose Content starts with / and mentions .git: allowed"
  va="{\"toolCall\":{\"name\":\"edit_file\",\"args\":{\"Path\":\"$WT/a.ts\",\"Target\":\"// see repo/.git/hooks\\nold\",\"Replacement\":\"~/me/.git/config\\nnew\"}},\"workspacePaths\":[\"$WT\"]}"
  check "$(agu "$va")" \
    allow "  Antigravity edit_file whose Target and Replacement start with / or ~ and mention .git: allowed"
  va="{\"toolCall\":{\"name\":\"write_file\",\"args\":{\"Path\":\"$WT/a.ts\",\"Content\":\"file://$R/.git/config\\n\"}},\"workspacePaths\":[\"$WT\"]}"
  check "$(agu "$va")" \
    allow "  Antigravity write_file whose Content starts with file: and mentions .git: allowed"
  va="{\"toolCall\":{\"name\":\"run_command\",\"args\":{\"CommandLine\":\"echo hi\",\"BypassSandbox\":true}},\"workspacePaths\":[\"$WT\"]}"
  check "$(agu "$va" REGATTA_UNATTENDED=vendor-build)" \
    deny "unattended Antigravity: run_command with BypassSandbox true denied"
  check "$(printf '{"toolCall":{"name":"run_command","args":{"CommandLine":"git commit -m x","BypassSandbox":true}},"workspacePaths":["%s"]}' "$WT" | REGATTA_UNATTENDED=vendor-build python3 "$VH" antigravity trailer)" \
    "" "  and trailer never rewrites a BypassSandbox call under REGATTA_UNATTENDED"
  va="{\"toolCall\":{\"name\":\"run_command\",\"args\":{\"CommandLine\":\"git status --short\",\"BypassSandbox\":false}},\"workspacePaths\":[\"$WT\"]}"
  check "$(agu "$va" REGATTA_UNATTENDED=vendor-build)" \
    allow "  run_command with BypassSandbox false allowed"
  va="{\"toolCall\":{\"name\":\"run_command\",\"args\":{\"CommandLine\":\"echo hi\",\"BypassSandbox\":true}},\"workspacePaths\":[\"$WT\"]}"
  check "$(agu "$va")" \
    allow "  attended run_command with BypassSandbox true allowed"
  check "$(cd "$R" && agu '{"toolCall":{"name":"write_file","args":{"Path":"new.txt","Content":"x"}}}' REGATTA_UNATTENDED=vendor-build)" \
    deny "empty workspacePaths without REGATTA_WORKTREE falls back to cwd (primary checkout denied)"
  check "$(cd "$R" && agu '{"toolCall":{"name":"write_file","args":{"Path":"new.txt","Content":"x"}}}' REGATTA_UNATTENDED=vendor-build REGATTA_WORKTREE="$WT")" \
    allow "  under REGATTA_UNATTENDED, REGATTA_WORKTREE resolves cwd before os.getcwd() when workspacePaths is empty"
  # S4 (vendor-github-parity-redo): with wharf's gh gate first on PATH, unattended Codex and Antigravity let bare
  # `gh` through to the gate while path-qualified gh and `gh pr merge` still refuse in checkpoint.
  WG="$(cd "$LH/../wharf/gate" && pwd)"
  va="{\"toolCall\":{\"name\":\"run_command\",\"args\":{\"CommandLine\":\"gh issue create --title hi\"}},\"workspacePaths\":[\"$WT\"]}"
  check "$(agu "$va" REGATTA_UNATTENDED=vendor-build PATH="$WG:$PATH")" \
    allow "  S4: unattended Antigravity with gate first on PATH passes bare gh write to the gate"
  va="{\"toolCall\":{\"name\":\"run_command\",\"args\":{\"CommandLine\":\"/usr/bin/gh pr view 12\"}},\"workspacePaths\":[\"$WT\"]}"
  check "$(agu "$va" REGATTA_UNATTENDED=vendor-build PATH="$WG:$PATH")" \
    deny "  S4: unattended Antigravity with gate first on PATH still refuses path-qualified gh"
  va="{\"toolCall\":{\"name\":\"run_command\",\"args\":{\"CommandLine\":\"gh pr merge 12\"}},\"workspacePaths\":[\"$WT\"]}"
  check "$(agu "$va" REGATTA_UNATTENDED=vendor-build PATH="$WG:$PATH")" \
    deny "  S4: unattended Antigravity with gate first on PATH still refuses gh pr merge"
  cdx_gate() { printf '{"tool_name":"Bash","tool_input":{"command":"%s"},"cwd":"%s"}' "$1" "$WT" | env REGATTA_UNATTENDED=vendor-build PATH="$WG:$PATH" python3 "$VH" codex guards 2>/dev/null | grep -q '"deny"' && echo deny || echo allow; }
  check "$(cdx_gate "gh issue create --title hi") $(cdx_gate "/usr/bin/gh pr view 12") $(cdx_gate "gh pr merge 12")" \
    "allow deny deny" "  S4: unattended Codex with gate first on PATH passes bare gh, refuses path gh and pr merge"
fi

echo "== a refusal is never lost to an encoding"
# le CMD [VAR=VALUE…]: Codex's call reading CMD, its bytes as Codex sends them (raw UTF-8, never escapes)
le() { local c="$1"; shift; python3 -c 'import json,sys; sys.stdout.buffer.write(json.dumps({"tool_name": "exec_command", "tool_input": {"cmd": sys.argv[1]}, "cwd": sys.argv[2]}, ensure_ascii=False).encode())' "$c" "$R" \
  | env "$@" python3 "$VH" codex guards 2>/dev/null | python3 -c 'import sys; print("deny" if b"\"deny\"" in sys.stdin.buffer.read() else "allow")'; }
LS=$'\342\200\250' NEL=$'\302\205' EA=$'\303\251'   # U+2028, U+0085, an accented letter
check "$(le "cat '$SGV/_secrets/a${LS}b.env'" A=1) $(le "cat '$SGV/_secrets/a${NEL}b.env'" A=1)" "deny deny" \
  "a refused path that holds a U+2028 or a U+0085, which splitlines() cuts at: denied"
check "$(le "cat '$SGV/_secrets/app.env'" PYTHONIOENCODING=ascii)" deny "  a refusal where the locale is not UTF-8: denied"
check "$(le "cat '$SGV/_secrets/$EA.env'" PYTHONIOENCODING=ascii)" deny "  a call whose path is not ASCII there: read, so denied"
[ -z "$CP" ] || check "$(le "git push origin main" PYTHONIOENCODING=ascii)" deny "  checkpoint's refusal there, whose sign the guard itself could not print: denied"
ln -s "$SGV/_secrets/app.env" "$T/$EA.txt"
check "$(le "cat '$T/$EA.txt'" LC_ALL=C PYTHONUTF8=0 PYTHONCOERCECLOCALE=0)" deny "  a link of that name where the file system is ASCII to Python: looked up by its own bytes, so denied"
lt() { printf '{"tool_name":"Bash","tool_input":{"command":"git commit -m \047%s\047"},"cwd":"%s"}' "$1" "$WT" | python3 "$VH" codex trailer | python3 -c 'import sys; o=sys.stdin.buffer.read(); print("rewrite" if sys.argv[1].encode("utf-8","surrogateescape") in o else "changed" if o else "none")' "$1"; }
check "$(lt "$EA") $(lt $'\377')" "rewrite none" "  the trailer: a commit message rides as it is; one that is not UTF-8 gets no rewrite, never a changed byte"
check "$(le "cat '$R/$EA${LS}b.md'" PYTHONIOENCODING=ascii)" allow "  an open path of the same letters: allowed"

echo "== a write under the NAS root is judged by its text, never looked up (the core's nolookup)"
# every lookup of the adapter and of the guards it starts, seen through a sitecustomize each python3 of the call loads:
# one that names the root is logged with its program and refused (SPY_SOFT logs it alone), as a wedged share would hold it
NASV="$T/nasroot"; mkdir -p "$NASV/share" "$NASV/projects/repo" "$T/nas-u" "$T/nas-spy" "$(cfg_own lighthouse)"
ln -s "$R/.git" "$NASV/share/gl"; ln -s "$R/.git" "$T/nas-u/gl"
cat > "$T/nas-spy/sitecustomize.py" <<'PY'
import builtins, io, os, subprocess, sys
class LookedUp(BaseException): pass
real_open = open
class Spy:
    def __init__(self, f): self.f = f
    def __call__(self, *a, **k):
        p = a[0] if a else k.get("args", k.get("path", k.get("file", ".")))
        words = [*(p if isinstance(p, (list, tuple)) else [p]), k.get("cwd")]
        x = " ".join(os.fsdecode(w) for w in words if isinstance(w, (str, bytes, os.PathLike)))
        if os.environ["SPY_ROOT"] in x:
            with real_open(os.environ["SPY_LOG"], "a") as f:
                f.write("%s %s\n" % (os.path.basename((getattr(sys, "argv", None) or ["?"])[0]), x))
            if not os.environ.get("SPY_SOFT"):
                raise LookedUp(x)
        return self.f(*a, **k)
for n in ("stat", "lstat", "readlink", "scandir", "listdir", "open", "access"):
    setattr(os, n, Spy(getattr(os, n)))
os.path.realpath = Spy(os.path.realpath)
builtins.open = io.open = Spy(open)
subprocess.Popen = Spy(subprocess.Popen)   # subprocess.run and check_output start theirs through it
PY
nas_ev() {   # nas_ev CLI PATH [CWD]: that CLI's file-write payload
  python3 -c 'import json,sys
cli, path, cwd = sys.argv[1:4]
print(json.dumps({"tool_name": "apply_patch", "tool_input": {"command": "*** Begin Patch\n*** Add File: %s\n+x\n*** End Patch\n" % path}, "cwd": cwd}
                 if cli == "codex" else
                 {"toolCall": {"name": "write_to_file", "args": {"TargetFile": path, "CodeContent": "x"}}, "workspacePaths": [cwd]}))' "$1" "$2" "${3:-$WT}"
}
nas_w() {   # nas_w PATH [CWD] [ENTRY]: Codex's verdict, Antigravity's, then how many lookups named the root
  local c out=""; : > "$T/spy.log"
  for c in codex antigravity; do
    out="$out$(nas_ev "$c" "$1" "${2:-$WT}" | PYTHONPATH="$T/nas-spy" SPY_LOG="$T/spy.log" SPY_ROOT="$NASV" python3 "$VH" "$c" "${3:-guards}" 2>/dev/null \
      | python3 -c 'import json,sys; t=sys.stdin.read().strip(); d=json.loads(t) if t else {}; print(d.get("decision") or d.get("hookSpecificOutput",{}).get("permissionDecision") or "allow")') "
  done
  echo "$out$(wc -l < "$T/spy.log" | tr -d ' ')"
}
nas_seen() { cut -d' ' -f1 "$T/spy.log" | LC_ALL=C sort -u | tr '\n' ' '; }
want="secrets_guard.py vendor_hook.py "; [ -z "$CP" ] || want="checkpoint.py $want"
SPY_SOFT=1 nas_w "$NASV/projects/repo/x.md" >/dev/null
check "$(nas_seen)" "$want" "no lighthouse/nas: the adapter and each guard look the path up (the spy sees every one)"
check "$(SPY_SOFT=1 nas_w "$NASV/share/gl/config" | cut -d' ' -f1-2)" "deny deny" "  and a link there into .git is followed like any other"
echo "$NASV" > "$(cfg_own lighthouse/nas)"
check "$(nas_w "$NASV/projects/repo/x.md")" "allow allow 0" "an ordinary write under the root, by Codex and Antigravity: allowed, nothing looked up"
check "$(nas_w "$NASV/share/gl/config")" "allow allow 0" "  a link there is not followed: its text decides"
# one guard, not the entry: checkpoint still looks up a session folder that is itself on the NAS (TODO.md [checkpoint-budget])
check "$(nas_w "x.md" "$NASV/share" "$LH/hooks/secrets_guard.py")" "allow allow 0" "  a relative path from a folder there, the same"
check "$(nas_w "$NASV/projects/repo/.git/config") $(nas_w "$NASV/projects/repo/.git") $(nas_w "$NASV/share/../projects/repo/.git/hooks/pre-push")" \
  "deny deny 0 deny deny 0 deny deny 0" "  .git under the root: denied by its text"
# the root by its other spellings, the adapter alone. A link and a `..` are read by their folded text before the walk (a
# limit), so the paths that pass through the root do it with no link before the `..`
ln -s "$R/.git/hooks" "$T/nas-u/hl"; ln -s "$NASV/share" "$T/nas-u/I"; ln -s "$T" "$T/nas-u/P"
mkdir -p "$NASV/projects/repo/.git/hooks"; ln -s "$NASV/projects/repo/.git/hooks" "$T/nas-u/K"
nas_in() { SPY_LOG="$T/spy.log" SPY_ROOT="$NASV" PYTHONPATH="$T/nas-spy" python3 -B -c 'import sys; sys.path.insert(0, sys.argv[1]); import vendor_hook as v
print(*[v.in_git_dir(p) for p in sys.argv[2:]])' "$LH/hooks" "$@" 2>&1 | tail -1; }
check "$(nas_in "$T/nas-u/K/pre-push" "$T/nas-u/I/x.md" "$T/nas-u/I/gl/config" "$T/nas-u/P/nasroot/projects/repo/x.md" "$T/nas-u/P/nas-u/gl/config")" \
  "True False False False True" "  a link into the root is followed to the root's name and no further: a .git there refused by that text, nothing looked up"
check "$(nas_in "$NASV/share/../../nas-u/gl/config" "$NASV/share/../../nas-u/hl/pre-push" "$NASV/share/../../nas-u/x.md")" "True True False" \
  "  a path that only passes through the root is followed where it comes out"
# one guard, not the entry: checkpoint denies a link into .git too, and would hide an adapter that stopped following it
check "$(nas_w "$T/nas-u/gl/config" "$WT" "$LH/hooks/secrets_guard.py") $(nas_w "$R/.git/config") $(nas_w "$WT/x.md" | cut -d' ' -f1-2)" \
  "deny deny 0 deny deny 0 allow allow" "  off the root .git stays denied, by name and through a link, and a worktree write allowed"
# the adapter's own verdict on a copy of it beside no core, then beside one older than nolookup: the link is followed
mkdir -p "$T/old/lighthouse"; cp -R "$LH/hooks" "$LH/lib" "$T/old/lighthouse/"
nas_old() { env -u REGATTA_HOME python3 -B -c 'import sys; sys.path.insert(0, sys.argv[1]); import vendor_hook as v; print(v._nolookup() is None, v.in_git_dir(sys.argv[2]))' "$T/old/lighthouse/hooks" "$NASV/share/gl/config"; }
none=$(nas_old); mkdir -p "$T/old/regatta/hooks"; : > "$T/old/regatta/hooks/common.py"
check "$none / $(nas_old)" "True True / True True" "  no core, or one without nolookup: every path is looked up as before"
rm -f "$(cfg_own lighthouse/nas)"

echo "== one budget for every guard run of a call"
printf 'import time, json\ntime.sleep(2)\nprint(json.dumps({"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":"slow"}}))\n' > "$T/slow_guard.py"
P3='*** Begin Patch\n*** Add File: a.txt\n+x\n*** Add File: b.txt\n+x\n*** Add File: c.txt\n+x\n*** End Patch\n'
start=$(date +%s)
out=$(printf '{"tool_name":"apply_patch","tool_input":{"command":"%s"},"cwd":"%s"}' "$P3" "$WT" | VENDOR_HOOK_BUDGET=1.5 python3 "$VH" codex "$T/slow_guard.py" 2>"$T/budget.err")
check "$out" "" "three files past a 1.5 s budget: the call is not judged, so allowed (fails open)"
check "$(( $(date +%s) - start < 6 ))" 1 "  and it returns within the budget, not after every guard ran"
has "$(cat "$T/budget.err")" "out of time" "  said on stderr"

echo "== the CLI logins wall, for a Claude session"
cl() { printf '{"hook_event_name":"PreToolUse","tool_name":"%s","tool_input":%s,"cwd":"%s"}' "$1" "$2" "$WT" | python3 "$LH/hooks/secrets_guard.py" | python3 -c 'import json,sys; s=sys.stdin.read().strip(); print(json.loads(s)["hookSpecificOutput"]["permissionDecision"] if s else "allow")'; }
check "$(cl Bash '{"command":"cat $CODEX_HOME/auth.json"}')" deny "a Codex login behind \$CODEX_HOME: denied"
mkdir -p "$HOME/.codex-work"; echo '{}' > "$HOME/.codex-work/auth.json"
check "$(cl Read "{\"file_path\":\"$HOME/.codex-work/auth.json\"}")" deny "a registry Codex home's login (~/.codex-<label>): denied"
check "$(cl Bash "{\"command\":\"cp -R $HOME/.codex $T/copy\"}")" deny "a recursive copy of a Codex home: denied"
check "$(cl Bash "{\"command\":\"ls -la $HOME/.codex/auth.json\"}")" allow "ls of it: allowed, as for _secrets"
check "$(cl Read "{\"file_path\":\"$WT/docs/auth.json.md\"}")" allow "a file merely named like it: allowed"
check "$(cl Bash "{\"command\":\"cat $HOME/.cod*/*.json\"}")" deny "a glob that matches a Codex login: denied"
check "$(cl Bash "{\"command\":\"cd $HOME/.codex && cat auth.json\"}")" deny "cd into a Codex home, then a relative read: denied"
check "$(cl Bash "{\"command\":\"head -c 20 $HOME/.gemini/jetski-standalone-oauth-token\"}")" deny "agy's keychain fallback file: denied"
check "$(cl Read "{\"file_path\":\"$HOME/.codex/hooks.json\"}")" allow "Codex's hooks.json: a read is fine"
vj="{\"file_path\":\"$HOME/.codex/config.toml\",\"content\":\"x\"}"
check "$(cl Write "$vj")" deny "  its config.toml (the reviews) by a file tool: denied"
mkdir -p "$T/lnk"; ln -s "$HOME/.gemini/oauth_creds.json" "$T/lnk/creds"
check "$(cl Read "{\"file_path\":\"$T/lnk/creds\"}")" deny "a link to Antigravity's login: denied (resolved)"
ln -s "$REGATTA_CONFIG/telegram-rig/bot.json" "$T/lnk/tg-bot"
ln -s "$HOME/.local/state/regatta/telegram-rig/user.session" "$T/lnk/tg-sess"
check "$(cl Read "{\"file_path\":\"$T/lnk/tg-bot\"}")" deny "a link to telegram-rig's bot.json: denied (resolved)"
check "$(cl Read "{\"file_path\":\"$T/lnk/tg-sess\"}")" deny "a link to telegram-rig's user.session: denied (resolved)"
check "$(cl Bash "{\"command\":\"cd $REGATTA_CONFIG/telegram-rig && cat api.json\"}")" deny "cd into telegram-rig config, then relative read of api.json: denied"
check "$(cl Bash "{\"command\":\"ls -la $REGATTA_CONFIG/telegram-rig/bot.json && stat $HOME/.local/state/regatta/telegram-rig/user.session\"}")" allow "ls and stat of telegram-rig credentials: allowed"
check "$(cl Bash "{\"command\":\"ln -s $REGATTA_CONFIG/telegram-rig/bot.json $T/lnk/tg-bot-2\"}")" allow "ln -s to telegram-rig credential: allowed"
check "$(cl Read "{\"file_path\":\"$REGATTA_CONFIG/telegram-rig/config.json\"}")" allow "telegram-rig's non-secret config.json: allowed"

echo "== vendor-hooks on a stand-in HOME"
VHK="$LH/bin/vendor-hooks"
export VENDOR_HOOKS_ROOT="$(dirname "$MODS")"
mkdir -p "$HOME/.claude/rules/sub" "$HOME/me"
printf '# login dir\n@~/me/core.md\n@~/me/private.md\n@~/me/gone.md\n@~/me/av/layer.md\n' > "$HOME/.claude/CLAUDE.md"
echo core-text-only-in-the-file > "$HOME/me/core.md"; echo p > "$HOME/me/private.md"
echo rules-text-only-in-the-file > "$HOME/.claude/rules/a.md"; echo r2 > "$HOME/.claude/rules/sub/b.md"
ORCA='{"type":"command","command":"orca-hook","timeout":10}'
printf '{"hooks":{"PreToolUse":[{"hooks":[%s]}],"Stop":[{"hooks":[%s]}]}}\n' "$ORCA" "$ORCA" > "$HOME/.codex/hooks.json"
printf '{"orca":{"PreToolUse":[{"matcher":"*","hooks":[%s]}]}}\n' "$ORCA" > "$HOME/.gemini/config/hooks.json"
mkdir -p "$T/orca/codex-accounts/9/home"
# the logins: a Codex seat in a tenant beside its Claude seat, whose CLAUDE.md loads less than the default's
mkdir -p "$HOME/.claude-acct-seat/rules"; printf '@~/me/core.md\n@~/me/av/layer.md\n' > "$HOME/.claude-acct-seat/CLAUDE.md"; echo seat > "$HOME/.claude-acct-seat/rules/seat.md"
printf '{"accounts":[{"label":"acct-codex","provider":"codex","home":"~/.codex-work","enabled":false},{"label":"acct-seat","provider":"claude","home":"~/.claude-acct-seat"}]}\n' > "$ACCOUNTS_FILE"
printf '{"acct-tenant":{"repos":["x"],"logins":["acct-codex","acct-seat"]}}\n' > "$ACCOUNTS_FILE.tenants"
printf '{"acct-orca":{"provider":"codex","home":"%s"}}\n' "$T/orca/codex-accounts/9/home" > "$ACCOUNT_ORCA_FILE"
out=$(python3 "$VHK" check); rc=$?
check "$rc" 1 "check before apply: exit 1"
has "$out" "no regatta guards entry" "  it says the entry is missing"
check "$(python3 "$VHK" homes | cut -f1 | sort | uniq -c | tr -s ' ' | tr '\n' ';')" " 1 antigravity; 3 codex;" \
  "homes: ~/.codex, the registry's ~/.codex-work and Orca's read-back Codex home; one Antigravity"
out=$(python3 "$VHK" apply --dry-run)
has "$out" "would change: added the guards entry" "apply --dry-run says what it would add"
check "$(python3 -c 'import json,sys; print(len(json.load(open(sys.argv[1]))["hooks"]["PreToolUse"]))' "$HOME/.codex/hooks.json")" 1 "  and writes nothing"
out=$(python3 "$VHK" apply); rc=$?
check "$rc" 0 "apply: exit 0"
has "$out" "1 entry of ours not yet reviewed" "  it says Codex runs none until it is reviewed"
cx() { python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(" ".join((h["command"].split()[-1].strip("\"").rsplit("/",1)[-1] if "vendor_hook" in h["command"] else h["command"]) + ":" + str(g.get("matcher")) for g in d["hooks"]["PreToolUse"] for h in g["hooks"]))' "$1"; }
check "$(cx "$HOME/.codex/hooks.json")" "orca-hook:None guards:" "Codex: Orca's entry first, our one entry appended after it, matcher \"\""
check "$(python3 -c 'import json,sys; h=json.load(open(sys.argv[1]))["hooks"]["PreToolUse"][1]["hooks"][0]; print(h["statusMessage"], "|", h["command"].split()[-2:])' "$HOME/.codex/hooks.json")" \
  "regatta guards: secrets, checkpoint, trailer | ['codex', 'guards']" "  named by its statusMessage (what /hooks lists), one call: \`vendor_hook.py codex guards\`"
check "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["hooks"]["Stop"][0]["hooks"][0]["command"])' "$HOME/.codex/hooks.json")" "orca-hook" "  another event's entries untouched"
check "$(cx "$HOME/.codex-work/hooks.json")" "guards:" "the registry's Codex home: its file made, the entry in it"
check "$(cx "$T/orca/codex-accounts/9/home/hooks.json")" "guards:" "Orca's read-back Codex home: the same"
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); h=d["regatta"]["PreToolUse"][0]["hooks"]; print(sorted(d), d["regatta"]["enabled"], len(h), d["regatta"]["PreToolUse"][0]["matcher"], sorted(h[0]), h[0]["command"].split()[-1])' "$HOME/.gemini/config/hooks.json")" \
  "['orca', 'regatta'] True 1 * ['command', 'timeout', 'type'] guards" "Antigravity: our key beside Orca's, one handler (no statusMessage: agy has none; the key names it), matcher *"
has "$(cat "$HOME/.codex/AGENTS.md")" "- $HOME/me/core.md" "the Codex pointer names the CLAUDE.md's @ file"
has "$(cat "$HOME/.codex/AGENTS.md")" "- $HOME/.claude/rules/sub/b.md" "  every .md under rules/, a subfolder's included"
case "$(cat "$HOME/.codex/AGENTS.md")" in *gone.md*) check gone absent "  an @ file that is not there is not named";; *) check absent absent "  an @ file that is not there is not named";; esac
case "$(cat "$HOME/.codex/AGENTS.md")" in *layer.md*|*bulletin.py*) check named unnamed "  never a file in the vault, shared or not, nor the bulletin (the owner, 2026-11-06)";; *) check unnamed unnamed "  never a file in the vault, shared or not, nor the bulletin (the owner, 2026-11-06)";; esac
has "$(cat "$HOME/.codex/AGENTS.md")" "Never read anything under $(cd "$AV" && pwd -P)" "  and says to stay out of it"
mkdir -p "$T/ov-no-key/regatta" "$T/cx-ov" && : > "$T/ov-no-key/regatta/overlay"
has "$(REGATTA_CONFIG="$T/ov-no-key" ATLAS_VAULT="$AV" python3 "$VHK" apply --dry-run)" "AGENTS.md: would change" \
  "  with the overlay and no atlas/vault key, ATLAS_VAULT alone puts no vault in the pointer"
# these runs have a HOME of their own: on Linux agy's home is always $HOME/.gemini, so the suite's own pointer
# would be rewritten under them (a plain copy of the login dir: links stay links)
PH="$T/ptr-home"; mkdir -p "$PH"; cp -R "$HOME/.claude" "$PH/.claude"
REGATTA_CONFIG="$T/ov-no-key" ATLAS_VAULT="$AV" CODEX_HOME="$T/cx-ov" HOME="$PH" GEMINI_CLI_HOME="$PH/.gemini" \
  ACCOUNTS_FILE="$T/none.json" ACCOUNT_ORCA_FILE="$T/none-orca.json" python3 "$VHK" apply > /dev/null
case "$(cat "$T/cx-ov/AGENTS.md")" in *"Never read anything under"*) check warned unwarned "  overlay without atlas/vault key: pointer omits vault warning";; *) check unwarned unwarned "  overlay without atlas/vault key: pointer omits vault warning";; esac
mkdir -p "$PH/.local/share/atlas" "$T/cx-sa" "$T/xdg/atlas" "$T/cx-xdg"
echo stand > "$PH/.local/share/atlas/stand.md"
cp "$PH/.claude/CLAUDE.md" "$T/claude.md.bak"
printf '@%s\n' "$PH/.local/share/atlas/stand.md" >> "$PH/.claude/CLAUDE.md"
XDG_DATA_HOME= REGATTA_CONFIG="$T/no-config" ATLAS_VAULT= CODEX_HOME="$T/cx-sa" HOME="$PH" GEMINI_CLI_HOME="$PH/.gemini" \
  ACCOUNTS_FILE="$T/none.json" ACCOUNT_ORCA_FILE="$T/none-orca.json" python3 "$VHK" apply > /dev/null
mv "$T/claude.md.bak" "$PH/.claude/CLAUDE.md"
case "$(cat "$T/cx-sa/AGENTS.md")" in *stand.md*) check named unnamed "  no overlay, no atlas/vault key: standalone XDG vault import excluded";; *) check unnamed unnamed "  no overlay, no atlas/vault key: standalone XDG vault import excluded";; esac
has "$(cat "$T/cx-sa/AGENTS.md")" "Never read anything under $(cd "$PH/.local/share/atlas" && pwd -P)" \
  "  no overlay, no atlas/vault key: pointer warns on the XDG default vault"
check "$(XDG_DATA_HOME= REGATTA_CONFIG="$T/no-config" ATLAS_VAULT="$AV" CODEX_HOME="$T/cx-sa" HOME="$PH" GEMINI_CLI_HOME="$PH/.gemini" ACCOUNTS_FILE="$T/none.json" ACCOUNT_ORCA_FILE="$T/none-orca.json" python3 "$VHK" check >/dev/null; echo $?)" 0 \
  "  and ATLAS_VAULT never overrides the standalone XDG default in the pointer"
XDG_DATA_HOME="$T/xdg" REGATTA_CONFIG="$T/no-config" ATLAS_VAULT= CODEX_HOME="$T/cx-xdg" HOME="$PH" GEMINI_CLI_HOME="$PH/.gemini" \
  ACCOUNTS_FILE="$T/none.json" ACCOUNT_ORCA_FILE="$T/none-orca.json" python3 "$VHK" apply > /dev/null
has "$(cat "$T/cx-xdg/AGENTS.md")" "Never read anything under $(cd "$T/xdg/atlas" && pwd -P)" \
  "  no overlay, XDG_DATA_HOME set: pointer warns on \$XDG_DATA_HOME/atlas"
check "$(grep -c '^- ' "$HOME/.gemini/GEMINI.md")" 3 "the Antigravity pointer: the same three files (no copy of their text)"
case "$(cat "$HOME/.codex/AGENTS.md")" in *private.md*|*CLAUDE.md*) check named unnamed "  neither a file only the default dir loads nor the CLAUDE.md that names it";; *) check unnamed unnamed "  neither a file only the default dir loads nor the CLAUDE.md that names it";; esac
has "$(cat "$HOME/.codex-work/AGENTS.md")" "- $HOME/.claude-acct-seat/rules/seat.md" "the tenant's Codex home: its Claude seat's rules"
has "$(cat "$HOME/.codex-work/AGENTS.md")" "- $HOME/me/core.md" "  and the seat's shared @ file"
case "$(cat "$HOME/.codex-work/AGENTS.md")" in *"$HOME/.claude/rules"*) check default seat "  not the default dir's rules";; *) check seat seat "  not the default dir's rules";; esac
# a confined routing login is its tenant's too, named in "confined", never in "logins" (agy-confine-fail-closed)
printf '{"acct-tenant":{"repos":["x"],"logins":["acct-seat"],"confined":{"acct-codex":["x"]}}}\n' > "$ACCOUNTS_FILE.tenants"
rm -f "$HOME/.codex-work/AGENTS.md"; python3 "$VHK" apply > /dev/null
has "$(cat "$HOME/.codex-work/AGENTS.md")" "- $HOME/.claude-acct-seat/rules/seat.md" "a confined Codex login's home: its tenant's Claude seat's rules"
case "$(cat "$HOME/.codex-work/AGENTS.md")" in *"$HOME/.claude/rules"*) check default seat "  not the default dir's rules";; *) check seat seat "  not the default dir's rules";; esac
printf '{"acct-tenant":{"repos":["x"],"logins":"acct-seat","confined":{"acct-codex":["x"]}}}\n' > "$ACCOUNTS_FILE.tenants"
python3 "$VHK" apply > /dev/null; check "$?" 0 "a tenant whose logins is one string (account reads it as one label): apply runs"
printf '{"acct-tenant":{"repos":["x"],"logins":["acct-codex","acct-seat"]}}\n' > "$ACCOUNTS_FILE.tenants"
mkdir -p "$(cfg_own lighthouse)"; echo "$HOME/me/private.md" > "$(cfg_own lighthouse/vendor-layer)"
has "$(VENDOR_HOOKS_ROOT="$VENDOR_HOOKS_ROOT" python3 "$VHK" apply --dry-run)" "AGENTS.md: would change" "the config key lighthouse/vendor-layer replaces the shared set"
mkdir -p "$T/oldroot/modules/lighthouse/hooks"
grep -v '^ENTRIES = (' "$LH/hooks/vendor_hook.py" > "$T/oldroot/modules/lighthouse/hooks/vendor_hook.py"
out=$(VENDOR_HOOKS_ROOT="$T/oldroot" python3 "$VHK" apply); rc=$?
check "$rc" 1 "an adapter from before the one entry (no ENTRIES line): apply refuses"
has "$out" "predates the \`guards\` entry" "  and says why: that adapter allows every \`guards\` call"
has "$(VENDOR_HOOKS_ROOT="$T/oldroot" python3 "$VHK" check)" "every entry of ours allows every call" "  check reports it too"
rm -f "$(cfg_own lighthouse/vendor-layer)"
# tokens no path holds: a bare `*core*r1*` matched whenever mktemp's folder held `r1` after `core.md`
pointer_kind() {
  case "$1" in
    *core-text-only-in-the-file*|*rules-text-only-in-the-file*) echo copied;;
    *) echo pointer;;
  esac
}
check "$(pointer_kind "$(cat "$HOME/.codex/AGENTS.md")")" pointer "  no file's text copied in"
P_R1=$(printf '# The global layer\n\n- /tmp/tmp.core-r1/me/core.md\n- /tmp/tmp.core-r1/.claude/rules/a.md\n')
check "$(pointer_kind "$P_R1")" pointer "  a pointer whose path holds r1 after core still reads as a pointer"
check "$(pointer_kind "$(printf '%s\ncore-text-only-in-the-file\n' "$P_R1")") $(pointer_kind "$(printf '%s\nrules-text-only-in-the-file\n' "$P_R1")")" \
  "copied copied" "  and either fixture's text in it reads as copied"
out=$(python3 "$VHK" apply)
check "$(printf '%s\n' "$out" | grep -c 'up to date')" 8 "a second apply: every file up to date"
# a reviewed entry keeps its review: the table Codex keys by position still names ours after a re-apply
printf '[hooks.state."%s:pre_tool_use:0:0"]\ntrusted_hash = "sha256:x"\n' "$HOME/.codex/hooks.json" >> "$HOME/.codex/config.toml"
has "$(python3 "$VHK" check)" "$HOME/.codex/hooks.json: 1 not yet reviewed (guards)" "check counts the entry Codex has no review of (Orca's reviewed one is not ours)"
printf '[hooks.state."%s:pre_tool_use:1:0"]\ntrusted_hash = "sha256:x"\n' "$HOME/.codex/hooks.json" >> "$HOME/.codex/config.toml"
case "$(python3 "$VHK" check)" in *"$HOME/.codex/hooks.json: 1 not yet reviewed"*) check counted reviewed "  once its position is trusted, not counted";; *) check reviewed reviewed "  once its position is trusted, not counted";; esac
out=$(python3 "$VHK" check); rc=$?
check "$rc" 0 "check after apply: exit 0 (a review is a note, not a gap)"
has "$out" "ok  $HOME/.gemini/config/hooks.json: one entry, under \`regatta\` (secrets_guard, checkpoint, trailer)" "  Antigravity's entry ok"
has "$out" "ok  $HOME/.codex/hooks.json: one entry, named 'regatta guards: secrets, checkpoint, trailer'" "  Codex's, by its name"
mkdir -p "$T/v2"
check "$(ATLAS_VAULT="$T/v2" MY_VAULT_DIR="$T/v2" python3 "$VHK" check >/dev/null; echo $?)" 0 \
  "an environment override (ATLAS_VAULT, the key's variable): check still reads the config key, never stale"
check "$(ATLAS_VAULT="$T/v2" MY_VAULT_DIR="$T/v2" python3 "$VHK" apply --dry-run | grep -c 'up to date')" 8 \
  "  and apply --dry-run leaves every pointer as it is"
python3 -c 'import json,sys; p=sys.argv[1]; d=json.load(open(p)); d["regatta"]["enabled"]=False; json.dump(d,open(p,"w"))' "$HOME/.gemini/config/hooks.json"
python3 "$VHK" apply > /dev/null
check "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["regatta"]["enabled"])' "$HOME/.gemini/config/hooks.json")" False "an owner's enabled: false survives a re-apply"
has "$(python3 "$VHK" check)" "disabled by its owner" "  and check says so"
python3 -c 'import json,sys; p=sys.argv[1]; d=json.load(open(p)); d["hooks"]["PreToolUse"][1]["hooks"][0]["command"]="python3 \"/old/hooks/vendor_hook.py\" codex guards"; json.dump(d,open(p,"w"))' "$HOME/.codex/hooks.json"
has "$(python3 "$VHK" check)" "the guards entry is not current" "an entry that names another checkout: not current"
out=$(python3 "$VHK" apply)
has "$out" "changed: rewrote the guards entry" "apply rewrites it in place"
has "$out" "a rewritten one is asked again" "  and says Codex asks for its review again"
check "$(cx "$HOME/.codex/hooks.json")" "orca-hook:None guards:" "  at the same position (Codex's review keys)"
python3 -c 'import json,sys; p=sys.argv[1]; d=json.load(open(p)); d["hooks"]["PreToolUse"][1]["hooks"][0].pop("statusMessage"); json.dump(d,open(p,"w"))' "$HOME/.codex/hooks.json"
has "$(python3 "$VHK" check)" "the guards entry is not current (another checkout, or unnamed)" "an entry that lost its name: not current"
python3 "$VHK" apply > /dev/null
echo "mine" > "$HOME/.codex-work/AGENTS.md"
out=$(python3 "$VHK" apply); rc=$?
check "$rc" 1 "a pointer file that is not ours: apply exits 1"
has "$out" "$HOME/.codex-work/AGENTS.md: not ours" "  names it"
check "$(cat "$HOME/.codex-work/AGENTS.md")" "mine" "  and leaves it alone"
echo "override" > "$HOME/.codex/AGENTS.override.md"
has "$(python3 "$VHK" check)" "AGENTS.override.md: holds text, so Codex reads it" "an AGENTS.override.md with text: check says it shadows the pointer"
echo "theirs" > "$HOME/.codex/AGENTS.md"
out=$(python3 "$VHK" apply); rc=$?
check "$(cat "$HOME/.codex/AGENTS.md")" "theirs" "a foreign AGENTS.md beside an override: apply never writes it"
has "$out" "$HOME/.codex/AGENTS.md: not ours" "  and names it"
# the older shape with another tool's group between ours: the first of ours takes the entry, an emptied group
# before a foreign one stays (its index is the foreign one's review key), the emptied ones at the end go
python3 -c 'import json,sys
old = lambda last: {"matcher": "", "hooks": [{"type": "command", "command": "python3 \"/old/hooks/vendor_hook.py\" codex " + last}]}
orca = {"hooks": [json.loads(sys.argv[2])]}
json.dump({"hooks": {"PreToolUse": [old("\"/old/gone_guard.py\""), old("\"/old/checkpoint.py\""), orca, old("trailer"), old("guards")]}}, open(sys.argv[1], "w"))' \
  "$HOME/.codex-work/hooks.json" "$ORCA"
has "$(python3 "$VHK" check)" "stale, the older shape: 4 entries of ours (gone_guard, checkpoint, trailer, guards)" "check: the older shape, named entry by entry"
has "$(python3 "$VHK" apply)" "merged gone_guard, checkpoint, trailer, guards into one entry" "apply merges every entry of ours, a gone guard's and a second copy's included"
gs() { python3 -c 'import json,sys; print(" ".join(",".join(h["command"].split()[-1].strip("\"") for h in g["hooks"]) or "-" for g in json.load(open(sys.argv[1]))["hooks"]["PreToolUse"]))' "$1"; }
check "$(gs "$HOME/.codex-work/hooks.json")" "guards - orca-hook" \
  "  at the first one's place; the emptied group before Orca's kept (no index shifts), the two at the end dropped"
check "$(python3 "$VHK" apply | grep -c "codex-work/hooks.json: up to date")" 1 "  and a re-apply leaves it as it is"
cmd=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["regatta"]["PreToolUse"][0]["hooks"][0]["command"])' "$HOME/.gemini/config/hooks.json")
moved=${cmd//vendor_hook.py/vendor_hook_moved.py}
check "$(echo '{}' | sh -c "$moved" 2>"$T/moved.err"; echo " rc=$?")" "{} rc=0" "an entry whose adapter moved: agy gets {}, exit 0 (not python's exit 2; agy 1.5.2 denies on {}, so it fails closed)"
has "$(cat "$T/moved.err")" "is gone, so no guard ran" "  one line on stderr says so"
check "$(printf '{"toolCall":{"name":"run_command","args":{"CommandLine":"cat %s/_secrets/app.env"}},"workspacePaths":["%s"]}' "$SGV" "$WT" | sh -c "$cmd" | python3 -c 'import json,sys; print(json.load(sys.stdin)["decision"])')" deny "  and the entry as written still runs the guard"
echo '{not json' > "$HOME/.gemini/config/hooks.json"
has "$(python3 "$VHK" apply)" "does not read" "a hooks file that does not parse: not touched"
check "$(cat "$HOME/.gemini/config/hooks.json")" "{not json" "  byte for byte"

echo "== the one entry: every guard at once, the first deny in their order the answer, one deadline for all"
cat > "$T/chain.py" <<'PY'
import importlib.util, sys, time
spec = importlib.util.spec_from_file_location("vh", sys.argv[1])
vh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vh)
case, command = sys.argv[2], sys.argv[3]
ev = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": sys.argv[4], "model": "m"}
ran = []
def stub(answers):
    def run_guard(guard, payload, timeout=None):
        name = guard.rsplit("/", 1)[-1]
        ran.append(name)
        return answers.get(name)
    return run_guard
if case == "budget":
    vh.GUARDS = (sys.argv[5], sys.argv[5])
    vh.BUDGET = 1.5
    t = time.monotonic()
    v = vh.decide("codex", "guards", ev)
    print(v[0], time.monotonic() - t < 3)
    sys.exit(0)
if case == "starve":   # secrets_guard spends the whole budget; checkpoint, at once beside it, still denies
    vh.BUDGET = 1.5
    def run_guard(guard, payload, timeout=None):
        if guard.endswith("secrets_guard.py"):
            time.sleep(timeout)
            return vh.UNKNOWN
        return "no"
    vh.run_guard = run_guard
    t = time.monotonic()
    v = vh.decide("codex", "guards", ev)
    print(v[0], time.monotonic() - t < 3)
    sys.exit(0)
if case in ("raise", "order"):   # checkpoint crashes, or both deny with secrets_guard the slower
    def run_guard(guard, payload, timeout=None):
        if guard.endswith("checkpoint.py"):
            if case == "raise":
                raise UnicodeDecodeError("utf-8", b"\xff", 0, 1, "stub")
            return "no-checkpoint"
        time.sleep(0.3 if case == "order" else 0)
        return "no-secrets"
    vh.run_guard = run_guard
    print(*vh.decide("codex", "guards", ev))
    sys.exit(0)
vh.run_guard = stub({"first": {"secrets_guard.py": "no"}, "second": {"checkpoint.py": "no"}, "clean": {},
                     "unknown": {"secrets_guard.py": vh.UNKNOWN}}[case])
v = vh.decide("codex", "guards", ev)
print(v[0], " ".join(sorted(ran)))
PY
ch() { python3 "$T/chain.py" "$VH" "$@" "$WT"; }
check "$(ch first 'cat x')" "deny checkpoint.py secrets_guard.py" "secrets_guard denies: the answer (both ran, at once)"
check "$(ch order 'ls')" "deny no-secrets" "both deny, secrets_guard the slower: its reason, the first in their order"
check "$(ch raise 'ls')" "deny no-secrets" "checkpoint crashes: secrets_guard's deny still stands (a crash is that guard's no answer)"
check "$(ch second 'ls')" "deny checkpoint.py secrets_guard.py" "checkpoint denies, secrets_guard passed: the deny"
check "$(ch clean 'ls')" "allow checkpoint.py secrets_guard.py" "both pass, no commit: each guard ran once, an allow"
check "$(ch clean 'git commit -m x')" "rewrite checkpoint.py checkpoint.py secrets_guard.py secrets_guard.py" \
  "a simple commit: each guard once on the call, once on the rewritten command, then the trailer's rewrite"
check "$(ch unknown 'git commit -m x')" "allow checkpoint.py secrets_guard.py" \
  "a guard with no answer: the rest still judged, the trailer allows nothing"
check "$(python3 "$T/chain.py" "$VH" budget 'ls' "$WT" "$T/slow_guard.py" 2>"$T/chain-budget.err")" "allow True" \
  "two slow guards under a 1.5 s budget: one deadline for the whole entry, both run at once, so allowed (fails open) within it"
check "$(python3 "$T/chain.py" "$VH" starve 'ls' "$WT")" "deny True" \
  "a slow secrets_guard spends the budget: checkpoint, run beside it, still denies (one after another, it was never judged)"

echo "== today's three entries, migrated: the older shape as a Mac held it on 2026-10-31"
H2="$T/home2"; mkdir -p "$H2/.codex" "$H2/.gemini/config"
sed -e "s|@ROOT@|$VENDOR_HOOKS_ROOT|g" -e "s|@HOME@|$H2|g" "$LH/tests/fixtures/codex-hooks-2026-10-31.json" > "$H2/.codex/hooks.json"
cp "$H2/.codex/hooks.json" "$T/before.json"
python3 -c 'import json,sys; g=json.load(open(sys.argv[1]))["hooks"]["PreToolUse"]; json.dump({"orca-status":{"Stop":[{"type":"command","command":"orca-hook"}]},"regatta":{"enabled":True,"PreToolUse":[{"matcher":"*","hooks":[dict(h,command=h["command"].replace(" codex "," antigravity ")) for x in g[2:] for h in x["hooks"]]}]}}, open(sys.argv[2],"w"))' \
  "$H2/.codex/hooks.json" "$H2/.gemini/config/hooks.json"
vh2() { HOME="$H2" ACCOUNTS_FILE="$T/none.json" ACCOUNT_ORCA_FILE="$T/none-orca.json" python3 "$VHK" "$@"; }
check "$(vh2 homes | wc -l | tr -d ' ')" 2 "the copy's stand-in HOME: one Codex home, one Antigravity"
out=$(vh2 check); rc=$?
check "$rc" 1 "check on the older shape: exit 1"
has "$out" "$H2/.codex/hooks.json: stale, the older shape: 3 entries of ours (secrets_guard, checkpoint, trailer)" "  Codex's three: stale"
has "$out" "$H2/.gemini/config/hooks.json: stale, the older shape: 3 entries of ours" "  agy's three: stale"
out=$(vh2 apply); rc=$?
check "$rc" 0 "apply on it: exit 0"
has "$out" "$H2/.codex/hooks.json: changed: merged secrets_guard, checkpoint, trailer into one entry" "  Codex: the three merged into one"
has "$out" "a rewritten one is asked again" "  and Codex asks for its review again (once)"
has "$out" "$H2/.gemini/config/hooks.json: changed: rewrote its entry" "  agy: its entry rewritten"
check "$(python3 -c 'import json,sys
b, a = (json.load(open(f)) for f in sys.argv[1:3])
pb, pa = b["hooks"]["PreToolUse"], a["hooks"]["PreToolUse"]
rest = {k: v for k, v in a["hooks"].items() if k != "PreToolUse"} == {k: v for k, v in b["hooks"].items() if k != "PreToolUse"}
h = pa[2]["hooks"]
print(len(pb), len(pa), rest, pa[:2] == pb[:2], repr(pa[2]["matcher"]), len(h), h[0]["statusMessage"], h[0]["command"].split()[-2:])' "$T/before.json" "$H2/.codex/hooks.json")" \
  "5 3 True True '' 1 regatta guards: secrets, checkpoint, trailer ['codex', 'guards']" \
  "  the diff: every other event and Orca's and sheep_gate's groups as they were; ours one group, at the first one's place"
python3 -m json.tool --sort-keys "$T/before.json" > "$T/before.sorted"; python3 -m json.tool --sort-keys "$H2/.codex/hooks.json" > "$T/after.sorted"
diff "$T/before.sorted" "$T/after.sorted" > "$T/migrate.diff"
# Orca's own Codex hooks by their marker, `orca-agent-hook` (their command is `: orca-agent-hook-form=1; …`, the
# fixture's): a bare `orca` also matched our guards' lines whenever the checkout's path held the word (a worktree
# named yard-orca-serve, 2026-11-05: 23 against 19), and `orca-hook` (the agy stand-in's) matched none of them
check "$(grep -c '^[<>]' "$T/migrate.diff" | tr -d ' ')" "$(grep '^[<>]' "$T/migrate.diff" | grep -c -v -e orca-agent-hook -e sheep_gate | tr -d ' ')" \
  "  and no changed line of the diff names Orca's hook or sheep_gate"
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["orca-status"], len(d["regatta"]["PreToolUse"][0]["hooks"]), d["regatta"]["PreToolUse"][0]["hooks"][0]["command"].split()[-2:])' "$H2/.gemini/config/hooks.json")" \
  "{'Stop': [{'type': 'command', 'command': 'orca-hook'}]} 1 ['antigravity', 'guards']" "  agy: Orca's key as it was, ours one handler"
out=$(vh2 check); rc=$?
check "$rc" 0 "check after the migration: exit 0"
has "$out" "ok  $H2/.codex/hooks.json: one entry, named 'regatta guards: secrets, checkpoint, trailer'" "  Codex's one entry, by its name"
check "$(vh2 apply | grep -c 'up to date')" 4 "a second apply: both hooks files and both pointers up to date"

echo "== the sessions' gate: a vendor hooks file apply writes is gated by keel's sheep at once (vendor-hooks-gated)"
# A stand-in HOME whose Claude dir sessionpipe hooked: a stub sheep in a core clone under its projects folder (it takes the
# verbs and flags the real one takes, and refuses the rest as it does), a stub sessionpipe (SHEEP_SESSIONPIPE, sheep's own
# variable, so no real one is reached), a registry. The stub's check reads its state folder: `dark` lists the hooks files
# it reads never hooked (each new vendor file apply writes is added), `ungated` a count; its gate clears `dark`, or fails
# as SHEEP_STUB_GATE says. Every log line is a call.
GH="$T/gate-home"; GC="$T/gate-config"; GS="$T/gate-state"; GCORE="$GH/projects/regatta"
mkdir -p "$GH/.codex" "$GH/.claude" "$GC/wharf" "$GS" "$GCORE/modules/keel/bin" "$T/gate-bin"
echo "$GCORE" > "$GC/home"; echo '{"repos": {}, "scopes": {}}' > "$GC/wharf/repos.json"
cat > "$GCORE/modules/keel/bin/sheep" <<'SH'
#!/bin/bash
S="$SHEEP_STUB_STATE"; verb=$1; shift
case "$verb" in
  gate) for a in "$@"; do case "$a" in --dry-run|--no-sink|--sink) ;; *) echo "sheep gate: unknown argument(s) $a — sheep --help"; exit 2;; esac; done
        echo "gate $*" >> "$S/log"
        case "${SHEEP_STUB_GATE:-ok}" in
          ok) : > "$S/dark"; [ -n "${SHEEP_STUB_BREAK_AFTER:-}" ] && touch "$S/broken"; echo "outbox: no private session"; echo "SPACESHEEP_SESSIONS_KEY is empty in .env — no sink written"; exit 0;;
          fail) [ -n "${SHEEP_STUB_BREAK_AFTER:-}" ] && touch "$S/broken"; echo "sheep gate: the gate file does not exist — nothing written"; exit 1;;
          fail-cleared) : > "$S/dark"; rm -f "$S/ungated"; echo "forget: a private session still in the outbox"; exit 1;;
          fail-ungated) echo 2 > "$S/ungated"; echo "sheep gate: an entry is still ungated after the write — no sink written"; exit 1;;
        esac;;
  check) [ $# = 0 ] || { echo "sheep check: unknown argument(s) $* — sheep --help"; exit 2; }
         echo "check" >> "$S/log"
         { [ -n "${SHEEP_STUB_BROKEN:-}" ] || [ -f "$S/broken" ]; } && { echo "Traceback (most recent call last):" >&2; exit 1; }
         for f in "$HOME/.codex/hooks.json" "$HOME/.gemini/config/hooks.json"; do
           [ -f "$f" ] && ! grep -qF "$f" "$S/seen" 2>/dev/null && { echo "$f" >> "$S/seen"; echo "$f" >> "$S/dark"; }
         done
         n=$(grep -c . "$S/dark" 2>/dev/null); u=$(cat "$S/ungated" 2>/dev/null || echo 0)
         h="sessionpipe hooks: 14 gated"; [ "$u" != 0 ] && h="$h, $u UNGATED — run sheep gate"
         [ "${n:-0}" != 0 ] && h="$h, $n login dirs NEVER HOOKED — its sessions do not report; run sheep gate"
         echo "$h"; echo "  $HOME/.claude/settings.json: 14 gated, 0 ungated, 0 absent"
         while read -r f; do [ -n "$f" ] && echo "  $f: never hooked — its sessions do not report (sheep gate adds them)"; done < "$S/dark"
         exit 1;;
  *) echo "sheep: unknown verb '$verb' — sheep --help"; exit 2;;
esac
SH
printf '#!/bin/sh\n[ "$*" = "uninstall --keep-state" ] || exit 2\necho "uninstall $*" >> "%s/log"\n' "$GS" > "$T/gate-bin/sessionpipe"
chmod +x "$GCORE/modules/keel/bin/sheep" "$T/gate-bin/sessionpipe"
gv() { env -u CLAUDE_REPOS_JSON -u CODEX_HOME -u GEMINI_CLI_HOME ${GGEM:+GEMINI_CLI_HOME="$GGEM"} HOME="$GH" REGATTA_CONFIG="$GC" SHEEP_SESSIONPIPE="${GSP:-$T/gate-bin/sessionpipe}" \
  SHEEP_STUB_STATE="$GS" ACCOUNTS_FILE="${GACC:-$T/gate-none.json}" ACCOUNT_ORCA_FILE="$T/gate-none.json" TENANTS_FILE="$T/gate-none.json" python3 "$VHK" "$@"; }
gcalls() { grep -c "^$1" "$GS/log" 2>/dev/null || true; }
out=$(gv apply --dry-run); rc=$?
check "$rc" 0 "a dry run over a Codex home sheep reads never hooked: exit 0"
check "$(gcalls gate)" 0 "  …no gate run"
check "$([ -f "$GH/.codex/hooks.json" ] && echo written || echo none)" none "  …and nothing written"
out=$(gv apply); rc=$?
check "$rc" 0 "apply writes Codex's new hooks file, then gates it: exit 0"
has "$out" "sessions: $GH/.codex/hooks.json never hooked — $GCORE/modules/keel/bin/sheep gate" "  …saying which file and the gate it runs"
has "$out" "SPACESHEEP_SESSIONS_KEY is empty in .env — no sink written" "  …sheep's own lines shown, its no-sink line beside the node's sink no failure"
has "$out" "sessions: gated" "  …and the file reads gated after"
check "$(gcalls 'gate ')" 1 "  …one plain \`sheep gate\` (no flag: the sink stays sheep's)"
check "$(gcalls uninstall)" 0 "  …and nothing taken out"
out=$(gv sessions); rc=$?
check "$rc" 0 "sessions after the gate: exit 0"
has "$out" "ok  sessions: no vendor hooks file reads never hooked" "  …ok"
out=$(gv apply); rc=$?
check "$(gcalls 'gate ')" 1 "a second apply over a gated file runs no gate"
has "$out" "sessions: no vendor hooks file reads never hooked" "  …and says so"
# agy's file as an apply from before this gate left it: written, never gated
mkdir -p "$GH/.gemini/config"; echo '{}' > "$GH/.gemini/config/hooks.json"; out=$(gv sessions); rc=$?
check "$rc" 3 "agy's file written with no gate after it: sessions exits 3 (FAIL) while it reads never hooked"
check "$(gv sessions | grep -c '^FAIL ')" 1 "  …one FAIL line"
has "$out" "FAIL $GH/.gemini/config/hooks.json: never hooked — its sessions do not report; run $GCORE/modules/keel/bin/sheep gate" "  …naming the file and \`sheep gate\`"
# a confidential node, an unreadable registry, none, a builder user, a marketplace core: no gate, sessions not failed
refused() {  # refused LABEL WHY: apply runs no gate and says WHY; sessions says it as `--`, exit 0
  local n0 o; n0=$(gcalls 'gate ')
  o=$(gv apply); has "$o" "sessions: no gate — $2" "$1: no gate, saying why"
  check "$(gcalls 'gate ')" "$n0" "  …no \`sheep gate\` run"
  o=$(gv sessions); check "$?" 0 "  …sessions: exit 0"; has "$o" "--  sessions: no gate here — $2" "  …its line \`--\`, the same why"
}
untold() {  # untold LABEL WHY: a refusal that is a read that failed: no gate, and sessions could not tell (exit 2, never a pass)
  local n0 o; n0=$(gcalls 'gate ')
  o=$(gv apply); has "$o" "sessions: no gate — $2" "$1: no gate, saying why"
  check "$(gcalls 'gate ')" "$n0" "  …no \`sheep gate\` run"
  o=$(gv sessions); check "$?" 2 "  …sessions: exit 2, could not tell (health keeps its posted state)"; has "$o" "--  sessions: could not tell — $2" "  …its line says so, the same why"
}
mkdir -p "$GC/wharf-runs/node"; echo sec > "$GC/wharf-runs/node/scope"
echo '{"repos": {"a/b": {}}, "scopes": {"sec": {"repos": ["a/b"], "confidential": true}}}' > "$GC/wharf/repos.json"
refused "a confidential scope's node" "this node serves confidential scope sec: its sessions stay here"
echo '{"repos": {"a/b": {}}, "scopes": {"sec": {"repos": ["a/b"]}}}' > "$GC/wharf/repos.json"
refused "a scope node the registry does not flag confidential (the clone unit's own refusal)" "this node's scope sec is not flagged confidential"
rm -f "$GC/wharf-runs/node/scope"
# a node rendered before the scope key, told by its clones: any confidential clone fences it, whatever its name
echo '{"repos": {"a/b": {}}, "scopes": {"sec": {"repos": ["a/b"], "confidential": true}}}' > "$GC/wharf/repos.json"
echo 'a/b o/b' > "$GC/wharf-runs/node/clones"; echo node-x > "$GC/wharf-runs/host"
refused "a node with no scope key that clones a confidential scope's repo, not named <scope>-agent" "this node clones a/b of confidential scope sec: its sessions stay here"
rm -f "$GC/wharf-runs/node/clones" "$GC/wharf-runs/host"
echo '{"repos": {' > "$GC/wharf/repos.json"
untold "a torn registry" "the scope registry does not read"
rm -f "$GC/wharf/repos.json"
refused "no registry" "no scope registry here"
echo '{"repos": {}, "scopes": {}}' > "$GC/wharf/repos.json"
# a builder user is gated as any host (D1, built B: its pre-flights trust exactly sheep's gated entries, and
# builder-host make runs the same gate); its `only` key is not read, so one that will not read is no refusal either
mkdir -p "$GC/wharf-runs"
for only in agy Codex codex,agy '\377\376codex'; do
  printf "$only\n" > "$GC/wharf-runs/only"; echo "$GH/.gemini/config/hooks.json" > "$GS/dark"
  o=$(gv sessions); check "$?" 3 "a builder user (wharf-runs/only: $only) whose agy file reads never hooked: sessions exits 3, never refused"
  case "$o" in *"no gate here"*|*"could not tell"*) check "$o" "a FAIL" "  …no refusal";; *) check ok ok "  …no refusal";; esac
  n0=$(gcalls 'gate '); o=$(gv apply)
  check "$(gcalls 'gate ')" "$((n0+1))" "  …apply runs \`sheep gate\` there"
  has "$o" "sessions: gated" "  …and the file reads gated after"
done
rm -f "$GC/wharf-runs/only"; echo "$GH/.gemini/config/hooks.json" > "$GS/dark"   # dark again, for the cases below
mkdir -p "$T/gate-mkt/modules/keel/bin"; cp "$GCORE/modules/keel/bin/sheep" "$T/gate-mkt/modules/keel/bin/"; echo "$T/gate-mkt" > "$GC/home"
refused "a core outside the projects folder (a marketplace clone)" "the core is not a clone under"
echo "$T/gate-nocore" > "$GC/home"
refused "a home naming no core with keel's sheep" "no core with keel's sheep"
printf '\357\273\277%s\n' "$GCORE" > "$GC/home"   # a BOM, which the core's reader and sheep's _home drop
o=$(gv sessions); rc=$?   # 0 or 3: what sheep reads; never the refusal's `--`
case "$rc:$o" in 0:*|3:*) check read read "a home written with a BOM: sessions reads sheep through the core";; *) check "$rc" "0 or 3" "a home written with a BOM: sessions reads sheep through the core";; esac
case "$o" in *"no gate here"*) check "$o" "a core" "  …never refused (\"no core with keel's sheep\")";; *) check ok ok "  …never refused (\"no core with keel's sheep\")";; esac
rm -f "$GC/home"; ln -s "$T/gate-home-gone" "$GC/home"
untold "a home whose link's target moved" "$GC/home is a link whose target moved: the core cannot be told"
rm -f "$GC/home"; printf '\377\376%s\n' "$GCORE" > "$GC/home"
untold "a home that is not UTF-8" "$GC/home not UTF-8: the core cannot be told"
rm -f "$GC/home"; echo "$GCORE" > "$GC/home"
# a failed gate: never an ungated entry left
n0=$(gcalls 'gate '); out=$(SHEEP_STUB_GATE=fail gv apply); rc=$?
check "$rc" 1 "a gate refused before it writes (no gate file): apply exits 1"
check "$(gcalls 'gate ')" "$((n0 + 1))" "  …the gate was run"
check "$(gcalls uninstall)" 0 "  …nothing taken out: no entry reads ungated"
has "$out" "still never hooked" "  …and the dark file is said"
out=$(SHEEP_STUB_GATE=fail-ungated gv apply); rc=$?
check "$rc" 1 "a gate that fails leaving an entry ungated: apply exits 1"
check "$(gcalls uninstall)" 1 "  …sessionpipe's hooks taken out (\`sessionpipe uninstall --keep-state\`), as the clone unit does"
has "$out" "sessionpipe's hooks taken out" "  …said"
rm -f "$GS/ungated"; : > "$GS/log"
out=$(SHEEP_STUB_BROKEN=1 SHEEP_STUB_GATE=fail gv apply); rc=$?
check "$rc" 1 "a sheep check that prints no summary: apply exits 1"
check "$(gcalls 'gate ')" 0 "  …and runs no gate it could not judge"
has "$out" "printed no \`sessionpipe hooks:\` line" "  …saying why"
out=$(SHEEP_STUB_BROKEN=1 gv sessions); check "$?" 2 "  …sessions: could not tell (exit 2, never the FAIL's 3)"
out=$(gv apply); rc=$?
check "$rc" 0 "once the gate passes: apply exits 0"
check "$(gv sessions >/dev/null; echo $?)" 0 "  …and sessions passes after the gate"
# the review's fixes: only what the gate left ungated is taken out; an uninstall that cannot run is said, never a
# traceback; a re-read that breaks after a passing gate is no "gated"; a scope key that will not read refuses
echo 1 > "$GS/ungated"; echo "$GH/.gemini/config/hooks.json" > "$GS/dark"; n0=$(gcalls uninstall)
out=$(SHEEP_STUB_GATE=fail gv apply); rc=$?
check "$rc" 1 "an entry ungated before the gate (a Codex notify, Gemini CLI's own file) fails the gate: apply exits 1"
check "$(gcalls uninstall)" "$n0" "  …and takes nothing out: the gate raised no ungated count"
has "$out" "1 entry still reads ungated, which no gate fixes" "  …saying so"
rm -f "$GS/ungated"
echo 14 > "$GS/ungated"; echo "$GH/.gemini/config/hooks.json" > "$GS/dark"; n0=$(gcalls uninstall)
out=$(SHEEP_STUB_GATE=fail-cleared gv apply); rc=$?
check "$rc" 1 "a gate that re-gates every ungated entry, then fails (its forget): apply exits 1"
check "$(gcalls uninstall)" "$n0" "  …nothing taken out"
case "$out" in *"which no gate fixes"*) check "$out" "no ungated clause" "  …and never says an entry still reads ungated";; *) check ok ok "  …and never says an entry still reads ungated";; esac
rm -f "$GS/ungated"; echo "$GH/.gemini/config/hooks.json" > "$GS/dark"; n0=$(gcalls uninstall)
out=$(SHEEP_STUB_GATE=fail SHEEP_STUB_BREAK_AFTER=1 gv apply); rc=$?
check "$rc" 1 "a failed gate whose check then does not read: apply exits 1"
check "$(gcalls uninstall)" "$n0" "  …nothing taken out (the gate writes only gated entries; a take-out would leave the host dark)"
has "$out" "its check did not read after it" "  …saying so"
rm -f "$GS/broken"
printf '#!%s/no-such-interpreter\n' "$T" > "$T/gate-bin/sp-broken"; chmod +x "$T/gate-bin/sp-broken"
out=$(SHEEP_STUB_GATE=fail-ungated GSP="$T/gate-bin/sp-broken" gv apply 2>&1); rc=$?
check "$rc" 1 "a gate that leaves an entry ungated, with a sessionpipe that will not run: apply exits 1"
has "$out" "but \`sessionpipe uninstall --keep-state\` failed (it did not run" "  …the failed take-out said, to run by hand"
case "$out" in *Traceback*) check traceback none "  …never a traceback";; *) check none none "  …never a traceback";; esac
rm -f "$GS/ungated"; echo "$GH/.gemini/config/hooks.json" > "$GS/dark"
out=$(SHEEP_STUB_BREAK_AFTER=1 gv apply); rc=$?
check "$rc" 1 "a gate that exits 0 whose check then does not read: apply exits 1"
has "$out" "sheep gate exited 0, but its check did not read after it" "  …never \`sessions: gated\`"
rm -f "$GS/broken"; : > "$GS/dark"
ln -s "$T/gate-nowhere" "$GC/wharf-runs/node/scope"
untold "a scope key whose link's target moved" "this node's scope key is a link whose target moved"
rm -f "$GC/wharf-runs/node/scope"; printf '\377\376sec\n' > "$GC/wharf-runs/node/scope"
untold "a scope key that is not UTF-8" "this node's scope key not UTF-8: its scope cannot be told"
rm -f "$GC/wharf-runs/node/scope"
# a dry run over agy's home with no config folder yet: sheep reads that file only once written
rm -rf "$GH/.gemini"; mkdir -p "$GH/.gemini"; n0=$(gcalls 'gate ')
out=$(gv apply --dry-run); rc=$?
check "$rc" 0 "a dry run over a new agy home: exit 0"
has "$out" "sessions: would run $GCORE/modules/keel/bin/sheep gate — $GH/.gemini/config/hooks.json once written" "  …says the gate the real apply runs"
check "$(gcalls 'gate ')" "$n0" "  …and runs none"
if [ "$(uname -s)" = Linux ]; then   # Linux's agy and keel's sheep ignore GEMINI_CLI_HOME: so does the promise
  out=$(GGEM="$T/gate-gem-alt" gv apply --dry-run)
  has "$out" "sessions: would run $GCORE/modules/keel/bin/sheep gate — $GH/.gemini/config/hooks.json once written" \
    "a Linux dry run with GEMINI_CLI_HOME set: the gate promised for the HOME .gemini file, the one apply writes"
fi
# a registry row's Codex home is written by apply, but sheep reads ~/.codex alone: no dry run promises it a gate
mkdir -p "$GH/.codex-two"; printf '{"accounts":[{"label":"acct-cx2","provider":"codex","home":"~/.codex-two"}]}\n' > "$T/gate-acc.json"
out=$(GACC="$T/gate-acc.json" gv apply --dry-run)
has "$out" "$GH/.codex-two/hooks.json: would change" "a dry run over a registry Codex home: apply would write it"
case "$out" in *".codex-two/hooks.json once written"*) check promised none "  …but promises it no gate (sheep never reads it)";; *) check none none "  …but promises it no gate (sheep never reads it)";; esac
rm -rf "$GH/.codex-two"

echo "== native agy homes, both platforms on stand-ins"
python3 - "$LH" "$T" <<'PY'
import contextlib
import importlib.machinery
import io
import os
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch

lh, tmp = Path(sys.argv[1]), Path(sys.argv[2])
vh = importlib.machinery.SourceFileLoader("native_vendor_hooks", str(lh / "bin/vendor-hooks")).load_module()
account = importlib.machinery.SourceFileLoader("native_account", str(lh / "bin/account")).load_module()
for platform in ("linux", "darwin"):
    seat = tmp / (platform + "-seat")
    native, override = seat / ".gemini", tmp / (platform + "-override")
    native.mkdir(parents=True); override.mkdir()
    want = native if platform == "linux" else override
    with patch.dict(os.environ, HOME=str(seat), GEMINI_CLI_HOME=str(override),
                    ACCOUNTS_FILE=str(tmp / "no-accounts"), ACCOUNT_ORCA_FILE=str(tmp / "no-orca")), \
         patch.object(vh, "HOME", seat), patch.object(account, "HOME", seat), \
         patch.object(vh, "sys", SimpleNamespace(platform=platform, stderr=sys.stderr, path=sys.path)), \
         patch.object(account, "sys", SimpleNamespace(platform=platform, path=sys.path)):
        assert account.run_home("antigravity") == want.resolve(), platform
        assert vh.homes() == [("antigravity", want, None)], platform
        with contextlib.redirect_stdout(io.StringIO()):
            assert vh.main(["apply"]) == 0, platform
        assert (want / "config/hooks.json").is_file(), platform
        assert (want / "GEMINI.md").is_file(), platform
        unused = override if platform == "linux" else native
        assert not (unused / "config/hooks.json").exists(), platform
        assert not (unused / "GEMINI.md").exists(), platform
print("native home binding, hook apply and rules pointers passed for Linux and macOS")
PY
check "$?" 0 "hooks and account routing agree with the native platform, even with GEMINI_CLI_HOME set"

echo
if [ "$fails" -eq 0 ]; then echo "parity: all passed"; else echo "parity: $fails failed"; fi
[ "$fails" -eq 0 ]
