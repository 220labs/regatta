#!/usr/bin/env bash
# Tests for modules/atlas/bin/layer-check (coding-scope S1):
# closed set, ratchet, docs/ freeze, config freeze + s10-carry exemption (CLI, env, commit trailer,
# PR merge commit), --overlay mode, --vault mode, --no-transitional (post-S11), --config-frozen probe,
# rules/ (<=250) and me/ (<=100) budgets on a branch's own files, and invocation directly, via
# $REGATTA_HOME/modules/atlas/bin/layer-check, and via `regatta layer-check`.
# Scratch paths only; no network.
#   bash modules/atlas/tests/layer-check.sh
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
set -u
M="$(cd "$(dirname "$0")/.." && pwd)"
ROOT="$(cd "$M/../.." && pwd)"
LC="$M/bin/layer-check"
RG="$ROOT/modules/regatta/bin/regatta"
T=$(mktemp -d) || exit 2
[ -n "$T" ] && [ -d "$T" ] || exit 2
T=$(cd "$T" && pwd -P) || exit 2
trap 'rm -rf "$T"' EXIT
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
for v in $(env | sed -n 's/^\(REGATTA[A-Za-z0-9_]*\)=.*/\1/p; s/^\(CLAUDE[A-Za-z0-9_]*\)=.*/\1/p; s/^\(ATLAS[A-Za-z0-9_]*\)=.*/\1/p; s/^\(GITHUB_[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
unset CLAUDE_UNATTENDED REGATTA_UNATTENDED AUTOFINISH_CALLER_UNATTENDED CLAUDE_CODE_DISABLE_BACKGROUND_TASKS
export HOME="$T/u" REGATTA_CONFIG="$T/cfg"
mkdir -p "$HOME" "$(cfg_own)"
export GIT_CONFIG_GLOBAL="$T/gitconfig"
printf '[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n' > "$GIT_CONFIG_GLOBAL"
export GIT_CONFIG_COUNT=2 GIT_CONFIG_KEY_0=maintenance.auto GIT_CONFIG_VALUE_0=false GIT_CONFIG_KEY_1=gc.auto GIT_CONFIG_VALUE_1=0
fails=0
assert_eq() { if [ "$1" = "$2" ]; then echo "  ok   $3"; else echo "  FAIL $3: expected [$2] got [$1]"; fails=$((fails+1)); fi; }
assert_has() { broke assert_has "$@" && { fails=$((fails+1)); return; }; if printf '%s\n' "$1" | grep -qF -- "$2"; then echo "  ok   $3"; else echo "  FAIL $3: missing [$2] in [$1]"; fails=$((fails+1)); fi; }

# Helper: create a realistic knowledge-layer repo with closed-set, transitional, and legacy files.
make_layer() {
  local d=$1
  mkdir -p "$d/rules" "$d/lessons" "$d/sextant" "$d/skills/voice" "$d/.claude" "$d/.github/workflows" \
           "$d/bin" "$d/docs/record" "$d/settings" "$d/organizations" "$d/hooks" "$d/bench"
  printf '# rules\nline 2\n' > "$d/rules/engineering.md"
  printf '# lesson\n' > "$d/lessons/claude-code.md"
  printf '# sextant\n' > "$d/sextant/2026-12-01.md"
  printf '# voice\n' > "$d/skills/voice/SKILL.md"
  printf '# design\n' > "$d/DESIGN.md"
  printf '# log\n' > "$d/log.md"
  printf '# agents\n' > "$d/AGENTS.md"
  printf '@AGENTS.md\n' > "$d/CLAUDE.md"
  printf '# readme\n' > "$d/README.md"
  printf '# todo\n' > "$d/TODO.md"
  printf '*.tmp\n' > "$d/.gitignore"
  printf 'TODO.md merge=union\n' > "$d/.gitattributes"
  printf '{"checkpoint": true, "main": "main"}\n' > "$d/.claude/workflow.json"
  printf 'name: check\n' > "$d/.github/workflows/check.yml"
  for s in autofinish dispatch dispatch-rc rc-hosts sparks usage-report weekly-run; do
    printf '#!/usr/bin/env bash\n' > "$d/bin/$s"
  done
  printf '#!/usr/bin/env bash\n' > "$d/bootstrap.sh"
  # Transitional files
  printf '# record\n' > "$d/docs/record/old-2026-10-01.md"
  printf '# doc\n' > "$d/docs/overview.md"
  printf '{"repos": {}}\n' > "$d/repos.json"
  printf '{"a": 1}\n' > "$d/settings/accounts.json"
  printf '# org\n' > "$d/organizations/acme.md"
  printf 'KEY=1\n' > "$d/.env.example"
  # Legacy files (outside closed set and outside transitional)
  printf '#!/usr/bin/env bash\n' > "$d/hooks/test_hooks.sh"
  printf '#!/usr/bin/env bash\n' > "$d/bench/old.sh"
  git -C "$d" init -q -b main
  git -C "$d" add -A
  git -C "$d" commit -qm base
}

echo "invocation roads: direct python3, executable \$REGATTA_HOME path, and regatta layer-check"
L1="$T/l1"; make_layer "$L1"
out=$(python3 "$LC" "$L1" 2>&1); rc=$?
assert_eq "$rc" 0 "python3 layer-check on baseline repo passes"
assert_has "$out" "outside closed set: 8 (6 transitional, 2 remaining)" "  counts transitional and remaining outside closed set"
assert_has "$out" "ok   rules/ budget: 2/250 lines" "  checks rules/ budget"
out=$(cd "$L1" && REGATTA_HOME="$ROOT" && "$REGATTA_HOME/modules/atlas/bin/layer-check" . 2>&1); rc=$?
assert_eq "$rc" 0 "direct executable \$REGATTA_HOME/modules/atlas/bin/layer-check . (check.yml command road) passes"
out=$("$RG" layer-check "$L1" 2>&1); rc=$?
assert_eq "$rc" 0 "regatta layer-check <checkout> reaches atlas's tool"
assert_has "$out" "ok   layer-check: clean" "  and reports clean"

echo "unreadable comparison history refuses instead of skipping the ratchet or freeze"
NM="$T/no-main"; make_layer "$NM"
git -C "$NM" branch -m topic
out=$(python3 "$LC" "$NM" 2>&1); rc=$?
assert_eq "$rc" 2 "a checkout without a base ref cannot pass the ratchet"
assert_has "$out" "no comparison base for ratchet" "  explains the missing comparison"
out=$(python3 "$LC" --overlay --freeze-config "$NM" 2>&1); rc=$?
assert_eq "$rc" 2 "an active overlay freeze without a base ref cannot pass"
assert_has "$out" "no comparison base for config freeze" "  explains the missing freeze comparison"
out=$(python3 "$LC" --overlay "$NM" 2>&1); rc=$?
assert_eq "$rc" 2 "overlay mode refuses missing history before declaring the freeze off"
assert_has "$out" "no comparison base for config freeze" "  refuses unknown freeze policy without explicit flags"
git -C "$NM" checkout -q --detach
out=$(python3 "$LC" --overlay "$NM" 2>&1); rc=$?
assert_eq "$rc" 2 "a detached overlay without comparison history refuses"
out=$(python3 "$LC" --overlay --base topic "$NM" 2>&1); rc=$?
assert_eq "$rc" 0 "a detached overlay with an explicit readable base passes"
git -C "$NM" checkout -q topic
out=$(python3 "$LC" --config-frozen "$NM" 2>&1); rc=$?
assert_eq "$rc" 0 "the config-frozen probe with no trunk reads HEAD's committed policy (none: not frozen)"
out=$(python3 "$LC" --base HEAD "$NM" 2>&1); rc=$?
assert_eq "$rc" 0 "a caller can supply an explicit base in a single-ref checkout"
git -C "$NM" branch main
git -C "$NM" checkout -q --orphan unrelated
git -C "$NM" commit -qm "unrelated base"
git -C "$NM" update-ref refs/remotes/origin/main HEAD
git -C "$NM" checkout -q topic
out=$(python3 "$LC" "$NM" 2>&1); rc=$?
assert_eq "$rc" 2 "an unreadable origin/main merge-base never falls back to local main"
assert_has "$out" "no merge-base between 'origin/main' and HEAD" "  identifies incomplete or unrelated history"

echo "a registry repo whose trunk is not main: the probe answers, never refuses"
MR="$T/master-registry"; mkdir -p "$MR"; git -C "$MR" init -q -b master
printf '[]\n' > "$MR/repos.json"; git -C "$MR" add -A; git -C "$MR" commit -qm init
out=$(python3 "$LC" --config-frozen "$MR" 2>&1); rc=$?
assert_eq "$rc" 0 "a master-only repo with no workflow.json is not frozen"
mkdir -p "$MR/.claude"; printf '{"main": "master", "config_freeze": true}\n' > "$MR/.claude/workflow.json"
git -C "$MR" add -A; git -C "$MR" commit -qm freeze
git -C "$MR" checkout -qb claude/topic
out=$(python3 "$LC" --config-frozen "$MR" 2>&1); rc=$?
assert_eq "$rc" 3 "the workflow's main key names the trunk the freeze is read from"
printf '{"main": "master", "config_freeze": false}\n' > "$MR/.claude/workflow.json"
git -C "$MR" commit -qam "branch lifts its own freeze"
out=$(python3 "$LC" --config-frozen "$MR" 2>&1); rc=$?
assert_eq "$rc" 3 "  a branch's own edit never lifts the trunk's freeze"
assert_has "$out" "master:.claude/workflow.json" "  reads master's file, not HEAD's"
printf '{"main": "claude/topic", "config_freeze": false}\n' > "$MR/.claude/workflow.json"
git -C "$MR" commit -qam "branch names itself the trunk"
out=$(python3 "$LC" --config-frozen "$MR" 2>&1); rc=$?
assert_eq "$rc" 3 "  a branch naming itself the trunk still reads master's freeze"

echo "a branch cannot name its own trunk where main resolves"
NT="$T/named-trunk"; mkdir -p "$NT/.claude"; git -C "$NT" init -q -b main
printf '{"config_freeze": true}\n' > "$NT/.claude/workflow.json"; printf '[]\n' > "$NT/repos.json"
git -C "$NT" add -A; git -C "$NT" commit -qm frozen
git -C "$NT" branch old
git -C "$NT" checkout -qb claude/x
printf '{"main": "claude/x", "config_freeze": false}\n' > "$NT/.claude/workflow.json"
printf '["x"]\n' > "$NT/repos.json"
git -C "$NT" commit -qam "names itself"
out=$(python3 "$LC" --config-frozen "$NT" 2>&1); rc=$?
assert_eq "$rc" 3 "  --config-frozen still reads main's freeze"
out=$(python3 "$LC" --overlay "$NT" 2>&1); rc=$?
assert_eq "$rc" 1 "  --overlay still fails the frozen edit"
printf '{"main": "old", "config_freeze": false}\n' > "$NT/.claude/workflow.json"
git -C "$NT" commit -qam "names an older branch"
out=$(python3 "$LC" --config-frozen "$NT" 2>&1); rc=$?
assert_eq "$rc" 3 "  naming an older branch the trunk lifts nothing"

echo "a worktree whose repository is gone is a discovery failure, never a non-repository"
GL="$T/gitlink"; mkdir -p "$GL/.claude"; printf 'gitdir: %s\n' "$T/no-such-gitdir" > "$GL/.git"
printf '{"config_freeze": false}\n' > "$GL/.claude/workflow.json"
out=$(GIT_CEILING_DIRECTORIES="$T" python3 "$LC" --config-frozen "$GL" 2>&1); rc=$?
assert_eq "$rc" 2 "  a dangling gitlink exits 2"

echo "Git discovery errors never select a mutable local freeze policy"
python3 - "$LC" "$L1" <<'PY' || fails=$((fails+1))
import contextlib
import importlib.machinery
import importlib.util
import io
import subprocess
import sys
from unittest.mock import patch

loader = importlib.machinery.SourceFileLoader("layer_discovery", sys.argv[1])
lc = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(lc)
real_run = lc.subprocess.run
outcomes = [(128, b"", b"permission denied"), (128, b"", b""), (1, b"", b""),
            (0, b"", b""), (0, b"false\n", b""),
            subprocess.TimeoutExpired("git", 60), OSError("discovery unavailable")]
for outcome in outcomes:
    def discovery_error(args, **kwargs):
        if args[-1] == "--is-inside-work-tree":
            if isinstance(outcome, Exception):
                raise outcome
            return subprocess.CompletedProcess(args, *outcome)
        return real_run(args, **kwargs)
    err = io.StringIO()
    with patch.object(lc.subprocess, "run", side_effect=discovery_error), \
            patch.object(lc, "read_local_workflow_config_freeze") as local_policy, \
            contextlib.redirect_stderr(err):
        rc = lc.main(["--config-frozen", sys.argv[2]])
    assert rc == 2 and "layer-check:" in err.getvalue(), (outcome, rc, err.getvalue())
    local_policy.assert_not_called()
print("  ok   discovery exits, invalid answers, timeouts and OS errors refuse without local fallback")
mount = (b"fatal: not a git repository (or any parent up to mount point /Volumes)\n"
         b"Stopping at filesystem boundary (GIT_DISCOVERY_ACROSS_FILESYSTEM not set).\n")
def at_mount(args, **kwargs):
    if args[-1] == "--is-inside-work-tree":
        return subprocess.CompletedProcess(args, 128, b"", mount)
    return real_run(args, **kwargs)
with patch.object(lc.subprocess, "run", side_effect=at_mount), \
        patch.object(lc, "read_local_workflow_config_freeze", return_value=False) as local_policy:
    rc = lc.main(["--config-frozen", sys.argv[2]])
assert rc == 0, rc
local_policy.assert_called_once()
print("  ok   git's mount-point form of 'not a git repository' is a confirmed non-repository")
PY
plain="$T/non-repository"; mkdir -p "$plain/.claude"
printf '{"config_freeze": false}\n' > "$plain/.claude/workflow.json"
out=$(python3 "$LC" --config-frozen "$plain" 2>&1); rc=$?
assert_eq "$rc" 0 "a confirmed non-repository can read an unfrozen local policy"
printf '{"config_freeze": true}\n' > "$plain/.claude/workflow.json"
out=$(python3 "$LC" --config-frozen "$plain" 2>&1); rc=$?
assert_eq "$rc" 3 "a confirmed non-repository preserves its local freeze"

echo "ratchet and closed set: allowed additions, renames, deletions, and refusals"
git -C "$L1" checkout -qb br-closed
printf '# new rule\n' > "$L1/rules/new.md"
git -C "$L1" mv lessons/claude-code.md lessons/renamed.md
mkdir -p "$L1/docs/handoff" "$L1/docs/blueprints"
printf '# brief\n' > "$L1/docs/handoff/2026-12-08-a.md"
printf 'ok\n' > "$L1/docs/handoff/2026-12-08-a.md.review"
printf '# bp\n' > "$L1/docs/blueprints/2026-12-08-a.md"
git -C "$L1" add -A && git -C "$L1" commit -qm "closed set changes"
out=$(python3 "$LC" "$L1" 2>&1); rc=$?
assert_eq "$rc" 0 "adding closed-set paths, seed paths, and renaming inside the closed set passes"

git -C "$L1" checkout -qb br-del main
git -C "$L1" rm -q bench/old.sh && git -C "$L1" commit -qm "drop bench"
out=$(python3 "$LC" "$L1" 2>&1); rc=$?
assert_eq "$rc" 0 "deleting a legacy file passes"
assert_has "$out" "outside closed set: 7 (6 transitional, 1 remaining)" "  and the outside-set count falls"

git -C "$L1" checkout -qb br-add-bad main
git -C "$L1" rm -q bench/old.sh
printf '#!/usr/bin/env bash\n' > "$L1/bin/unlisted-tool"
git -C "$L1" add -A && git -C "$L1" commit -qm "add unlisted beside deletion"
out=$(python3 "$LC" "$L1" 2>&1); rc=$?
assert_eq "$rc" 1 "adding a non-closed path fails even beside a deletion (R3 ratchet)"
assert_has "$out" "FAIL ratchet: bin/unlisted-tool" "  names the offending path"

git -C "$L1" checkout -qb br-rename-bad main
git -C "$L1" mv hooks/test_hooks.sh hooks/renamed_hooks.sh && git -C "$L1" commit -qm "rename outside set"
out=$(python3 "$LC" "$L1" 2>&1); rc=$?
assert_eq "$rc" 1 "renaming a legacy path outside the closed set fails"
assert_has "$out" "FAIL ratchet: hooks/renamed_hooks.sh" "  names the new path"

git -C "$L1" checkout -qb br-mod-legacy main
printf '# touch\n' >> "$L1/hooks/test_hooks.sh" && git -C "$L1" commit -qam "modify existing legacy"
out=$(python3 "$LC" "$L1" 2>&1); rc=$?
assert_eq "$rc" 0 "modifying an existing legacy path already in merge-base passes under ratchet"

git -C "$L1" checkout -qb br-trans-add main
printf 'k v\n' > "$L1/values"; printf 'a b\n' > "$L1/links"; printf 'pk\n' > "$L1/board-keys"
printf '# new doc\n' > "$L1/docs/new-note.md"
git -C "$L1" add -A && git -C "$L1" commit -qm "add transitional files"
out=$(python3 "$LC" "$L1" 2>&1); rc=$?
assert_eq "$rc" 0 "before freezes: adding S3 values/links/board-keys and docs/ passes (transitional)"

echo "docs/ freeze: new or modified docs/ fails, deletion and whole-folder deletion pass, seed paths pass"
git -C "$L1" checkout -qb br-docs-add main
printf '# drift\n' > "$L1/docs/drift.md" && git -C "$L1" add -A && git -C "$L1" commit -qm "add doc"
out=$(python3 "$LC" --freeze-docs "$L1" 2>&1); rc=$?
assert_eq "$rc" 1 "under --freeze-docs: adding a new docs/ file fails"
assert_has "$out" "FAIL docs-freeze: docs/drift.md" "  names the added docs/ file"

git -C "$L1" checkout -qb br-docs-mod main
printf 'edited\n' >> "$L1/docs/overview.md" && git -C "$L1" commit -qam "edit doc"
out=$(python3 "$LC" --freeze-docs "$L1" 2>&1); rc=$?
assert_eq "$rc" 1 "under --freeze-docs: modifying an existing docs/ file fails"
assert_has "$out" "FAIL docs-freeze: docs/overview.md" "  names the modified docs/ file"

git -C "$L1" checkout -qb br-docs-del main
git -C "$L1" rm -q docs/overview.md && git -C "$L1" commit -qm "delete one doc"
out=$(python3 "$LC" --freeze-docs "$L1" 2>&1); rc=$?
assert_eq "$rc" 0 "under --freeze-docs: deleting a docs/ file passes"

git -C "$L1" checkout -qb br-docs-del-all main
git -C "$L1" rm -rq docs && git -C "$L1" commit -qm "delete whole docs folder"
out=$(python3 "$LC" --freeze-docs "$L1" 2>&1); rc=$?
assert_eq "$rc" 0 "under --freeze-docs: deleting the whole docs/ folder passes"

git -C "$L1" checkout -qb br-docs-seed main
mkdir -p "$L1/docs/handoff" "$L1/docs/blueprints"
printf '# seed\n' > "$L1/docs/handoff/2026-12-08-s.md"
printf 'ok\n' > "$L1/docs/handoff/2026-12-08-s.md.review"
printf '# bp\n' > "$L1/docs/blueprints/2026-12-08-s.md"
git -C "$L1" add -A && git -C "$L1" commit -qm "seed brief"
out=$(python3 "$LC" --freeze-docs "$L1" 2>&1); rc=$?
assert_eq "$rc" 0 "under --freeze-docs: adding docs/handoff/ brief, .review, and docs/blueprints/ passes"

# Tamper check: docs_freeze in base .claude/workflow.json cannot be loosened by branch edit
LDF="$T/ldf"; make_layer "$LDF"
printf '{"checkpoint": true, "main": "main", "docs_freeze": true}\n' > "$LDF/.claude/workflow.json"
git -C "$LDF" commit -qam "enable docs_freeze"
git -C "$LDF" checkout -qb br-unfreeze
printf '{"checkpoint": true, "main": "main", "docs_freeze": false}\n' > "$LDF/.claude/workflow.json"
printf '# sneak\n' > "$LDF/docs/sneak.md"
git -C "$LDF" add -A && git -C "$LDF" commit -qm "try unfreeze"
out=$(python3 "$LC" "$LDF" 2>&1); rc=$?
assert_eq "$rc" 1 "base docs_freeze=true cannot be disabled by editing .claude/workflow.json on the branch"
assert_has "$out" "FAIL docs-freeze: docs/sneak.md" "  still refuses docs/sneak.md"

echo "config freeze: layer mode, --overlay mode, --config-frozen probe, and s10-carry exemption"
LCF="$T/lcf"; make_layer "$LCF"
printf '{"checkpoint": true, "main": "main", "config_freeze": true}\n' > "$LCF/.claude/workflow.json"
git -C "$LCF" commit -qam "enable config_freeze"
out=$(python3 "$LC" --config-frozen "$LCF" 2>&1); rc=$?
assert_eq "$rc" 3 "--config-frozen exits 3 when base .claude/workflow.json has config_freeze=true"
out=$(python3 "$LC" --config-frozen "$L1" 2>&1); rc=$?
assert_eq "$rc" 0 "--config-frozen exits 0 when config freeze is off"

git -C "$LCF" checkout -qb br-cfg-mod
printf '{"repos": {"a": {}}}\n' > "$LCF/repos.json"
printf '{"a": 2}\n' > "$LCF/settings/accounts.json"
git -C "$LCF" commit -qam "modify config"
out=$(python3 "$LC" "$LCF" 2>&1); rc=$?
assert_eq "$rc" 1 "config freeze in layer mode: modifying repos.json and settings/ fails"
assert_has "$out" "FAIL config-freeze: repos.json" "  names repos.json"
assert_has "$out" "FAIL config-freeze: settings/accounts.json" "  names settings/accounts.json"
out=$(python3 "$LC" --overlay "$LCF" 2>&1); rc=$?
assert_eq "$rc" 1 "config freeze in --overlay mode: modifying config fails"
out=$(python3 "$LC" --config-freeze-exempt s10-carry "$LCF" 2>&1); rc=$?
assert_eq "$rc" 0 "  --config-freeze-exempt s10-carry lets S10's carry pass"
assert_has "$out" "WAIVER config-freeze (s10-carry):" "  prints a WAIVER line"
out=$(REGATTA_CONFIG_FREEZE_EXEMPT=s10-carry python3 "$LC" --overlay "$LCF" 2>&1); rc=$?
assert_eq "$rc" 0 "  REGATTA_CONFIG_FREEZE_EXEMPT=s10-carry works in --overlay mode too"
out=$(python3 "$LC" --config-freeze-exempt bogus "$LCF" 2>&1); rc=$?
assert_eq "$rc" 2 "  unknown CLI exemption name exits 2"
for marker in REGATTA_UNATTENDED CLAUDE_UNATTENDED AUTOFINISH_CALLER_UNATTENDED; do
  out=$(env "$marker=dispatch" python3 "$LC" --config-freeze-exempt s10-carry "$LCF" 2>&1); rc=$?
  assert_eq "$rc" 2 "  $marker: the CLI exemption is refused to an unattended caller"
  assert_has "$out" "never an unattended run's" "    says why"
  out=$(env "$marker=dispatch" REGATTA_CONFIG_FREEZE_EXEMPT=s10-carry python3 "$LC" --overlay "$LCF" 2>&1); rc=$?
  assert_eq "$rc" 2 "  $marker: the env exemption is refused to an unattended caller"
done
out=$(REGATTA_UNATTENDED=dispatch python3 "$LC" --overlay "$LCF" 2>&1); rc=$?
assert_eq "$rc" 1 "  an unattended caller asking no exemption still meets the freeze"

# A symlink or submodule is tracked at the bare directory name, without a trailing slash.
git -C "$LCF" checkout -qb br-cfg-directory-entry main
git -C "$LCF" rm -rq settings organizations
mkdir -p "$T/config-target"
ln -s "$T/config-target" "$LCF/settings"
ln -s "$T/config-target" "$LCF/organizations"
git -C "$LCF" add -A && git -C "$LCF" commit -qm "replace config directories with links"
out=$(python3 "$LC" "$LCF" 2>&1); rc=$?
assert_eq "$rc" 1 "config freeze refuses replacing directories with tracked links"
assert_has "$out" "FAIL config-freeze: settings modified" "  catches the bare settings entry"
assert_has "$out" "FAIL config-freeze: organizations modified" "  catches the bare organizations entry"
out=$(python3 "$LC" --overlay "$LCF" 2>&1); rc=$?
assert_eq "$rc" 1 "the overlay freeze also refuses bare directory entries"

# Tamper check: branch editing workflow.json to unset config_freeze still fails
git -C "$LCF" checkout -qb br-cfg-tamper main
printf '{"checkpoint": true, "main": "main", "config_freeze": false}\n' > "$LCF/.claude/workflow.json"
printf 'v\n' > "$LCF/values"
git -C "$LCF" add -A && git -C "$LCF" commit -qm "try unfreeze config"
out=$(python3 "$LC" "$LCF" 2>&1); rc=$?
assert_eq "$rc" 1 "base config_freeze=true cannot be disabled by editing .claude/workflow.json on the branch"
assert_has "$out" "FAIL config-freeze: values" "  still refuses values"

# Deletion passes under config freeze (S11 deletes config paths while layer's freeze is still on)
git -C "$LCF" checkout -qb br-cfg-del main
git -C "$LCF" rm -rq repos.json settings organizations .env.example && git -C "$LCF" commit -qm "delete config"
out=$(python3 "$LC" "$LCF" 2>&1); rc=$?
assert_eq "$rc" 0 "under config freeze: deleting transitional config paths passes"

# Commit trailer exemption (works in CI and on PR merge commits)
git -C "$LCF" checkout -qb br-carry main
printf '{"repos": {"carried": {}}}\n' > "$LCF/repos.json"
git -C "$LCF" commit -qa -m "S10 carry" -m "Config-Freeze-Exempt: s10-carry"
out=$(python3 "$LC" "$LCF" 2>&1); rc=$?
assert_eq "$rc" 0 "commit trailer Config-Freeze-Exempt: s10-carry passes in layer mode"
assert_has "$out" "WAIVER config-freeze (s10-carry trailer): repos.json" "  prints trailer WAIVER"
out=$(python3 "$LC" --overlay "$LCF" 2>&1); rc=$?
assert_eq "$rc" 0 "  and in --overlay mode"
# Simulate GitHub Actions PR merge commit (HEAD^1 = main, HEAD^2 = br-carry)
git -C "$LCF" checkout -qb pr-merge main
git -C "$LCF" merge -q --no-ff br-carry -m "Merge br-carry into main"
sha=$(git -C "$LCF" rev-parse HEAD)
out=$(GITHUB_EVENT_NAME=pull_request GITHUB_SHA="$sha" python3 "$LC" --overlay "$LCF" 2>&1); rc=$?
assert_eq "$rc" 0 "  and on a GitHub Actions PR merge commit (HEAD^1 base)"

# Mixed commits: one unexempted commit touching repos.json + one exempted commit -> still fails
git -C "$LCF" checkout -qb br-mixed main
printf '{"repos": {"x": {}}}\n' > "$LCF/repos.json"
git -C "$LCF" commit -qam "unexempted edit"
printf '{"repos": {"y": {}}}\n' > "$LCF/repos.json"
git -C "$LCF" commit -qa -m "exempted second edit" -m "Config-Freeze-Exempt: s10-carry"
out=$(python3 "$LC" "$LCF" 2>&1); rc=$?
assert_eq "$rc" 1 "an earlier unexempted commit touching repos.json is not cleared by a later trailer"

# Uncommitted edit to frozen config path is not exempted by an earlier commit's trailer
git -C "$LCF" checkout -q br-carry
printf '{"repos": {"dirty": {}}}\n' > "$LCF/repos.json"
out=$(python3 "$LC" "$LCF" 2>&1); rc=$?
assert_eq "$rc" 1 "uncommitted edit to repos.json fails even when commit carries trailer"
git -C "$LCF" checkout -q -- repos.json

# Exemption never clears non-closed ratchet violations
git -C "$LCF" checkout -qb br-carry-sneak main
printf '{"repos": {"z": {}}}\n' > "$LCF/repos.json"
printf 'bad\n' > "$LCF/sneaky.txt"
git -C "$LCF" add -A && git -C "$LCF" commit -q -m "sneak" -m "Config-Freeze-Exempt: s10-carry"
out=$(python3 "$LC" "$LCF" 2>&1); rc=$?
assert_eq "$rc" 1 "s10-carry exemption never clears a non-closed path outside transitional config"
assert_has "$out" "FAIL ratchet: sneaky.txt" "  fails on sneaky.txt"

# --overlay mode ignores layer's closed set and rules/ budget, checks config freeze only
OV="$T/overlay"; mkdir -p "$OV/.claude" "$OV/settings"
printf '{"config_freeze": false}\n' > "$OV/.claude/workflow.json"
printf '{"repos": {}}\n' > "$OV/repos.json"
printf 'k v\n' > "$OV/values"
printf '# overlay\n' > "$OV/README.md"
git -C "$OV" init -q -b main && git -C "$OV" add -A && git -C "$OV" commit -qm base
# Branch forked BEFORE config_freeze turned on on main must still be frozen once main turns it on
git -C "$OV" checkout -qb br-prefreeze
printf '{"repos": {"early": {}}}\n' > "$OV/repos.json"
git -C "$OV" commit -qam "early edit"
git -C "$OV" checkout -q main
printf '{"config_freeze": true}\n' > "$OV/.claude/workflow.json"
git -C "$OV" commit -qam "turn on freeze on main"
git -C "$OV" checkout -q br-prefreeze
out=$(python3 "$LC" --overlay "$OV" 2>&1); rc=$?
assert_eq "$rc" 1 "a branch forked before main enabled config_freeze is still frozen once main enables it"
git -C "$OV" checkout -qb br-ov-readme main
printf 'more\n' >> "$OV/README.md" && git -C "$OV" commit -qam "readme"
out=$(python3 "$LC" --overlay "$OV" 2>&1); rc=$?
assert_eq "$rc" 0 "--overlay mode allows non-config changes while config freeze is active"

echo "post-S11 closed set (--no-transitional): re-adding repos.json or settings/ fails, seed paths pass"
LP="$T/post-s11"; mkdir -p "$LP/rules" "$LP/lessons" "$LP/.claude" "$LP/bin"
printf '# r\n' > "$LP/rules/a.md"
printf '# l\n' > "$LP/lessons/a.md"
printf '{}\n' > "$LP/.claude/workflow.json"
printf '#!/usr/bin/env bash\n' > "$LP/bootstrap.sh"
printf '#!/usr/bin/env bash\n' > "$LP/bin/dispatch"
git -C "$LP" init -q -b main && git -C "$LP" add -A && git -C "$LP" commit -qm base
out=$(python3 "$LC" --no-transitional "$LP" 2>&1); rc=$?
assert_eq "$rc" 0 "post-S11 clean layer passes"
assert_has "$out" "outside closed set: 0" "  reads 0 outside the set (G1)"
git -C "$LP" checkout -qb br-seed
mkdir -p "$LP/docs/handoff"
printf '# brief\n' > "$LP/docs/handoff/2026-12-08-b.md"
printf 'clean\n' > "$LP/docs/handoff/2026-12-08-b.md.review"
git -C "$LP" add -A && git -C "$LP" commit -qm "seed"
out=$(python3 "$LC" --no-transitional "$LP" 2>&1); rc=$?
assert_eq "$rc" 0 "post-S11: added docs/handoff/ brief and .review pass"
git -C "$LP" checkout -qb br-readd main
printf '{}\n' > "$LP/repos.json"
mkdir -p "$LP/settings"; printf '{}\n' > "$LP/settings/foo.json"
git -C "$LP" add -A && git -C "$LP" commit -qm "re-add config"
out=$(python3 "$LC" --no-transitional "$LP" 2>&1); rc=$?
assert_eq "$rc" 1 "post-S11: re-adding repos.json or settings/foo.json fails"
assert_has "$out" "FAIL closed-set: repos.json" "  names repos.json"
assert_has "$out" "FAIL closed-set: settings/foo.json" "  names settings/foo.json"

echo "budgets on a branch's own files: rules/ <= 250 and vault --vault me/ <= 100"
LB="$T/budgets"; make_layer "$LB"
git -C "$LB" checkout -qb br-budget
python3 - "$LB/rules/engineering.md" 250 <<'PY'
import sys; open(sys.argv[1], "w").write("x\n" * int(sys.argv[2]))
PY
git -C "$LB" commit -qam "250 lines"
out=$(python3 "$LC" "$LB" 2>&1); rc=$?
assert_eq "$rc" 0 "rules/ at exactly 250 lines passes"
assert_has "$out" "ok   rules/ budget: 250/250 lines" "  prints 250/250"
printf 'one more\n' >> "$LB/rules/engineering.md"
out=$(python3 "$LC" "$LB" 2>&1); rc=$?
assert_eq "$rc" 1 "rules/ at 251 lines (uncommitted branch file) fails"
assert_has "$out" "FAIL rules/ budget: 251/250 lines" "  prints 251/250"
git -C "$LB" commit -qam "251 lines"
out=$(python3 "$LC" "$LB" 2>&1); rc=$?
assert_eq "$rc" 1 "rules/ at 251 lines (committed branch file) fails"

V="$T/vault"; mkdir -p "$V/me" "$V/memory" "$V/dreams"
printf 'note\n' > "$V/memory/proj.md"
printf 'dream\n' > "$V/dreams/2026-12-08.md"
printf 'bulletin\n' > "$V/bulletin.md"
python3 - "$V/me/core.md" 60 "$V/me/about.md" 40 <<'PY'
import sys
for i in range(1, len(sys.argv), 2):
    open(sys.argv[i], "w").write("m\n" * int(sys.argv[i + 1]))
PY
git -C "$V" init -q -b main && git -C "$V" add -A && git -C "$V" commit -qm base
out=$(python3 "$LC" --vault "$V" 2>&1); rc=$?
assert_eq "$rc" 0 "vault mode (--vault): me/ at 100 lines passes, layer closed set never judged"
assert_has "$out" "ok   me/ budget: 100/100 lines" "  prints 100/100"
git -C "$V" checkout -qb br-me-over
printf 'extra\n' >> "$V/me/about.md"
out=$(python3 "$LC" --vault "$V" 2>&1); rc=$?
assert_eq "$rc" 1 "vault mode: me/ at 101 lines on branch's own files fails"
assert_has "$out" "FAIL me/ budget: 101/100 lines" "  prints 101/100"
git -C "$V" commit -qam "101 lines"
out=$(python3 "$LC" --vault "$V" 2>&1); rc=$?
assert_eq "$rc" 1 "vault mode: me/ at 101 lines committed fails"

echo "tracked budget-directory links cannot erase the line count"
for sub in rules me; do
  linked="$T/linked-$sub"; mkdir -p "$linked" "$T/budget-target-$sub"
  python3 - "$T/budget-target-$sub/over.md" <<'PY'
import sys
from pathlib import Path
Path(sys.argv[1]).write_text("line\n" * 251)
PY
  ln -s "$T/budget-target-$sub" "$linked/$sub"
  git -C "$linked" init -q -b main && git -C "$linked" add -A && git -C "$linked" commit -qm "linked budget"
  mode=(); [ "$sub" != me ] || mode=(--vault)
  out=$(python3 "$LC" ${mode[@]+"${mode[@]}"} "$linked" 2>&1); rc=$?
  assert_eq "$rc" 2 "a tracked $sub/ directory symlink is refused"
  assert_has "$out" "$sub/ is a symlink" "  names the linked budget directory"
done

[ "$fails" -eq 0 ] && echo "layer-check: all ok" || { echo "layer-check: $fails FAILED"; exit 1; }
