#!/usr/bin/env bash
# wharf's check: the checkpoint hook's suite (throwaway repos, a bare origin, GitHub and the lander
# stubbed), pr's stray check against a fake GitHub, landing without GitHub (test_forge: pre-push's A2
# door, checkpoint's twin, pr on the forges none and git; S3: no push or PR, no fetch), review-gate's tiers and merge against a fake
# claude and a fake Jev, repos' and github-repo's GitHub side against a fake API, ci-provider against
# a fake gh and a fake ssh, its overflow runners (test_overflow) too, runner-user and runner-daemon on a stand-in root, ci-circleci against a fake CircleCI API, scopes, finish-stuck-rebase, the
# agents' pairs, council against stand-in claude, codex and agy, tend's verdict on sync.py's line, carried.py --pull, the notes repo's pre-commit (test_pre_commit_knowledge), the gh gate's table (test_gh_policy) the gate on a stand-in gh (test_gh_gate) and gh-owner behind checkpoint's ask (test_gh_owner), the hook's small shell reader (test_shell_reader), and C1's name rule for this
# module's bin/. Scratch paths only; no network.
# A caller's REGATTA_CONFIG is honoured (an overlay's private values, its keel and plumb); without
# one each suite makes its own and skips the cases whose peer is not installed, saying so.
# test_ci_provider always makes its own: its cases pin the runner Mac's keys.
#   bash modules/wharf/tests/check.sh
#   bash modules/wharf/tests/check.sh --list-shards | --shard checkpoint|review|tools
# The Linux share runs these groups separately: the sequential whole exceeded its 60-minute step.
# A plain run keeps the whole suite and its original order; no timeout or coverage is relaxed.
set -u
D="$(cd "$(dirname "$0")" && pwd)"
M="$(cd "$D/.." && pwd)"
rc=0
SHELLS="peers test_pr test_pr_local_pass test_forge test_restack test_pr_rerun test_pr_close test_stuck test_review_gate test_repos test_pre_commit_knowledge test_ci_provider test_overflow test_runner_user test_runner_daemon test_ci_circleci test_scopes test_finish_stuck_rebase test_todo_md test_todo_import test_quality test_list_merge test_agents test_council test_council_arm_user test_tend test_carried test_checkpoint"
ALL_PARTS="plugin names $SHELLS test_linux_routing test_round test_tiers test_runner_add test_garm test_finish test_clone_drivers test_scope_wall test_openplace test_mirror_send test_mirror_push test_gh_policy test_gh_gate test_gh_owner test_reviewed test_agy_handoff test_shell_reader test_live_offers test_sync_worktrees"
SHARDS="checkpoint review tools"
shard_parts() {
  case "$1" in
    checkpoint) echo "test_checkpoint" ;;
    review) echo "test_pr test_pr_local_pass test_forge test_restack test_pr_rerun test_pr_close test_stuck test_review_gate test_finish_stuck_rebase test_agents test_council test_council_arm_user" ;;
    tools) echo "plugin names peers test_repos test_pre_commit_knowledge test_ci_provider test_overflow test_runner_user test_runner_daemon test_ci_circleci test_scopes test_todo_md test_todo_import test_quality test_list_merge test_tend test_carried test_linux_routing test_round test_tiers test_runner_add test_garm test_finish test_clone_drivers test_scope_wall test_openplace test_mirror_send test_mirror_push test_gh_policy test_gh_gate test_gh_owner test_reviewed test_agy_handoff test_shell_reader test_live_offers test_sync_worktrees" ;;
    *) return 2 ;;
  esac
}
listed=""
for sh in $SHARDS; do listed="$listed $(shard_parts "$sh")"; done
for part in $ALL_PARTS $listed; do
  n=0; for p in $listed; do [ "$p" != "$part" ] || n=$((n + 1)); done
  case " $ALL_PARTS " in *" $part "*) ;; *) n=0 ;; esac
  [ "$n" = 1 ] || { echo "FAIL shard partition: $part is in $n shards"; exit 2; }
done
PARTS="$ALL_PARTS"
case "$#:${1:-}" in
  0:) ;;
  1:--list-shards) for sh in $SHARDS; do printf '%s\t%s\n' "$sh" "$(shard_parts "$sh")"; done; exit 0 ;;
  2:--shard) PARTS="$(shard_parts "$2")" || { echo "FAIL unknown shard: $2"; exit 2; } ;;
  *) echo "usage: $0 [--list-shards | --shard NAME]" >&2; exit 2 ;;
esac
_SL="$D/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$M/lib/core_path.py" --suite-lib)" || exit 2; [ -n "$_SL" ] && [ -f "$_SL" ] && . "$_SL" || exit 2
type launcher_sentinel_wrap >/dev/null 2>&1 && launcher_sentinel_wrap "wharf's check" "$0" ${1+"$@"} || exit 2
want() { case " $PARTS " in *" $1 "*) return 0 ;; esac; return 1; }

# Validated here as well as by the marketplace check: the module's suite stands on its own.
if want plugin; then
echo "== the plugin"
if command -v claude >/dev/null 2>&1; then
  claude plugin validate --strict "$M" >/dev/null 2>&1 && echo "  ok   claude plugin validate --strict modules/wharf" \
    || { echo "  FAIL claude plugin validate --strict modules/wharf"; claude plugin validate --strict "$M" 2>&1 </dev/null | cat; rc=1; }
else
  echo "  skip claude plugin validate: no claude on PATH"
fi
fi
# (through cat on failure: the CLI leaves the pipes it was given O_NONBLOCK, docs/runner-interference-2026-11-02.md)

if want names; then
echo "== C1: every bin/ name is free on a stock PATH (pr sits in libexec/, reached as \`regatta pr\`)"
for f in "$M"/bin/*; do
  [ -f "$f" ] || continue
  n=$(basename "$f")
  # Clean bash so functions sourced from suite.sh (such as `check`) never shadow a bin/ name.
  if shadow=$(env -i PATH=/usr/bin:/bin:/usr/sbin:/sbin "${BASH:-/bin/bash}" --norc --noprofile -c 'command -v "$1"' _ "$n" 2>/dev/null); then
    echo "  FAIL bin/$n is shadowed by $shadow"; rc=1
  else echo "  ok   bin/$n"; fi
done
p=$(python3 "$M/../regatta/bin/regatta" which pr)
[ "$p" = "$M/libexec/pr" ] && echo "  ok   regatta which pr: $p" || { echo "  FAIL regatta which pr: $p"; rc=1; }
fi

for s in $SHELLS; do
  want "$s" || continue
  echo "== $s"
  # a suite still off the allowlist (test_runner_user, test_runner_daemon) is absent from the public twin, with its subject; any other
  # missing suite still fails through bash
  if { [ "$s" = test_runner_user ] || [ "$s" = test_runner_daemon ]; } && [ ! -f "$D/$s.sh" ] && [ ! -f "$M/bin/$(echo "${s#test_}" | tr _ -)" ]; then
    echo "  --   skipped: not in this checkout"; continue
  fi
  bash "$D/$s.sh" || rc=1
done
if want test_linux_routing; then
echo "== Linux suite routing"
python3 -B "$D/test_linux_routing.py" || rc=1
fi
# private beside check-linux.yml, its one caller: the public twin has neither the planner nor its cases
if want test_round && [ -f "$D/test_round.py" ] && [ -f "$M/../../.github/ci/round.py" ]; then
echo "== the round planner (ci-churn S1)"
python3 -B "$D/test_round.py" || rc=1
fi
# private as the planner is: the twin runs no Linux share, so it has no tiers
if want test_tiers && [ -f "$D/test_tiers.py" ] && [ -f "$M/../../.github/ci/tiers.py" ]; then
echo "== the test tiers (ci-fewer-tests)"
python3 -B "$D/test_tiers.py" || rc=1
fi
if want test_runner_add; then
echo "== runner-add regressions"
python3 -B "$D/test_runner_add.py" || rc=1
fi
if want test_garm; then
echo "== GARM's pools (ci-solid S5)"
python3 -B "$D/test_garm.py" || rc=1
python3 -B "$D/test_garm_images.py" || rc=1
python3 -B "$D/test_garm_ops.py" || rc=1
fi
if want test_finish; then
echo "== finish report Stop preflight"
python3 -B "$D/test_finish.py" || rc=1
fi
if want test_clone_drivers; then
echo "== clone drivers sweep and repos integration"
python3 -B "$D/test_clone_drivers.py" || rc=1
fi
if want test_scope_wall; then
echo "== the wall around a confidential scope's file writes (cr-s4-redo S2)"
python3 -B "$D/test_scope_wall.py" || rc=1
fi
if want test_openplace; then
echo "== the place rule: which folder is an open checkout (mirror-push-split S1)"
python3 -B "$D/test_openplace.py" || rc=1
fi
if want test_mirror_send; then
echo "== the text fence and single-read session judge (mirror-push-split S3)"
python3 -B "$D/test_mirror_send.py" || rc=1
fi
if want test_mirror_push; then
echo "== the transcript mirror's send: the real rsync over a stand-in ssh (mirror-push-split S26)"
python3 -B "$D/test_mirror_push.py" || rc=1
fi
if want test_gh_policy; then
echo "== the gh gate's verb and flag table (vendor-github-parity-redo S1)"
python3 -B "$D/test_gh_policy.py" || rc=1
fi
if want test_gh_gate; then
echo "== the gh gate, started by name before a stand-in gh (vendor-github-parity-redo S13)"
python3 -B "$D/test_gh_gate.py" || rc=1
fi
if want test_reviewed; then
echo "== reviewed: a pull request handed over on a reviewed commit alone (attended-review-split S5)"
python3 -B "$D/test_reviewed.py" || rc=1
python3 -B "$D/test_publish_redirect.py" || rc=1
fi
if want test_gh_owner; then
echo "== the owner's login for one gh command they are asked about (vendor-github-parity-redo S5)"
python3 -B "$D/test_gh_owner.py" || rc=1
fi
if want test_agy_handoff; then
echo "== a branch frozen in an Antigravity window, by its exact tip, and the session that receives it (agy-kit S4, S12)"
python3 -B "$D/test_agy_handoff.py" || rc=1
fi
if want test_shell_reader; then
echo "== the small reader of shell text (hook-guard-gaps-redo S1)"
python3 -B "$D/test_shell_reader.py" || rc=1
fi
if want test_live_offers; then
echo "== the checkpoint hook's bound and its second reading of a command (hook-guard-gaps-redo S2)"
python3 -B "$D/test_live_offers.py" || rc=1
fi
if want test_sync_worktrees; then
echo "== sync worktrees"
python3 -B "$D/test_sync_worktrees.py" || rc=1
fi
exit $rc
