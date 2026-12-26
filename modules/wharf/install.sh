#!/bin/sh
# wharf's shell face. Nothing is installed or removed outside the plugin: its hooks are wired by
# a settings file's `hooks` block, which this prints (--hooks) and never writes — the plugin
# carries no hooks/hooks.json yet, so a Mac whose overlay wires them never runs one twice (C4).
# --check: whether the core and each optional peer are found (keel, autofinish, pickup, build-review,
# usage-report, tier_check, claude-settings, sheep, trust-projects, rc-hosts, knowledge-commit,
# helmlib (planlib before rename S5), the GARM timers' burst, deadman and ask), and what is lost without each.
# --schedule [--dry-run]: the transcript mirror's hourly job, `tend --mirror` from the main checkout, handed to
# wharf-runs' clock as a launchd script job (`clock schedule … --launchd`, label dev.regatta.wharf.transcript-mirror,
# which the clock's own script list holds and wharf-runs/clock-scripts must where an overlay writes it); off a Mac
# through wharf-runs' systemd-launchctl. Refused where wharf/transcript-mirror names no host (nothing to pull) or
# the clock is not found. A live write: in a session --dry-run only.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
# --hooks names the main checkout's files, never a linked worktree's: /finish removes a worktree,
# and a hook path that no longer exists is exit 2 — on UserPromptSubmit, every prompt erased (R1).
common=$(git -C "$here" rev-parse --path-format=absolute --git-common-dir 2>/dev/null || true)
[ -n "$common" ] && [ "$(basename "$common")" = .git ] && here="$(dirname "$common")/modules/wharf"
case "${1:-}" in
  --check)
    python3 - "$here" <<'PY'
import sys
sys.path.insert(0, sys.argv[1] + "/lib")
import core_path
h = (getattr(core_path, "find_hooks", None) or core_path.hooks)()
print("core:            %s" % (h or "MISSING — install the regatta plugin, or name a clone in the config dir's home file"))
if not h:
    sys.exit(1)
sys.path.insert(0, h)
import common
for name, lost in (("keel", "no D-list page and no hand-over-line block at Stop (G4); no D-list read per branch (G5)"),
                   ("autofinish", "no launcher child at Stop and SessionEnd (G1)"),
                   ("pickup", "the probably-launched review line names the bare `pickup` (G3)"),
                   ("build-review", "reviewed runs gh with no loop to ask"),
                   ("usage-report", "review-gate logs in the core's log dir; no account record at session start (G7)"),
                   ("tier_check.py", "review-gate plans at the default tier (G7)"),
                   ("claude-settings", "no declared-settings note at session start (G8)"),
                   ("sheep", "no sessionpipe note at session start"),
                   ("trust-projects", "repos --clone trusts no new repo; each asks once (G8)"),
                   ("rc-hosts", "repos --clone loads no Remote Control host (G2)"),
                   ("knowledge-commit", "github-repo prints the registry line to add by hand (G6)"),
                   ("burst", "the armed GARM meter cannot bill: every tick closes rent"),
                   ("deadman", "the armed GARM desk pings no yard and its tick fails"),
                   ("ask", "the armed GARM desk delivers no alarm and its tick fails"),
                   ("helmlib.py", "session_status reads the guarded list from the registry alone (G32)")):
    p = common.tool(name) or (name == "helmlib.py" and common.tool("planlib.py")) or None   # as session_status reads it
    print("%-16s %s" % (name + ":", p or "not installed — " + lost))
PY
    ;;
  --hooks)
    python3 - "$here" <<'PY'
import json, sys
h = sys.argv[1] + "/hooks/"
c = lambda s: {"type": "command", "command": 'python3 "%s%s"' % (h, s)}
print(json.dumps({"hooks": {
    "SessionStart": [{"hooks": [c("sync.py")]}],
    "UserPromptSubmit": [{"hooks": [c("checkpoint.py")]}],
    "PreToolUse": [{"matcher": "Edit|Write|NotebookEdit|Bash", "hooks": [c("checkpoint.py")]}],
    "PermissionRequest": [{"hooks": [c("worktree_allow.py")]}],
    "Stop": [{"hooks": [c("checkpoint.py")]}],
    "SessionEnd": [{"hooks": [c("checkpoint.py")]}]}}, indent=2))
PY
    ;;
  --schedule)
    # only --dry-run, or nothing: a mistyped dry run must never be the live write
    case "${2:-}" in
      "") dry="" ;;
      --dry-run) dry=--dry-run ;;
      *) echo "usage: install.sh --schedule [--dry-run]" >&2; exit 2 ;;
    esac
    [ $# -le 2 ] || { echo "usage: install.sh --schedule [--dry-run]" >&2; exit 2; }
    # the core says where the config dir is and finds the clock: its first line is the clock, or a refusal
    clock=$(python3 -c 'import sys
sys.path.insert(0, sys.argv[1] + "/lib")
import core_path
h = (getattr(core_path, "find_hooks", None) or core_path.hooks)()
if not h:
    sys.exit("wharf: the regatta core is not found — nothing scheduled")
sys.path.insert(0, h)
import common
if not [l for l in (common.config_lines("wharf/transcript-mirror") or []) if l.split("#")[0].strip()]:
    sys.exit("wharf: %s names no host — no mirror to schedule" % (common.CONFIG / "wharf" / "transcript-mirror"))
print(common.tool("clock") or "")' "$here") || exit 1
    [ -n "$clock" ] || { echo "wharf: wharf-runs' clock not found (regatta which clock) — nothing scheduled" >&2; exit 1; }
    # the hourly job runs only where tend itself reads a host to pull: the same reading of the key, never a second
    # (this script's own tend, which reads the key as this checkout does; the job runs the main checkout's, $here)
    seen_rc=0; seen=$(python3 "$(cd "$(dirname "$0")" && pwd)/bin/tend" --mirror --dry-run 2>&1) || seen_rc=$?
    if [ "$seen_rc" -ne 0 ] || ! printf '%s\n' "$seen" | grep -q '^mirror [^ ]*: would run '; then
      printf '%s\n' "$seen" >&2
      echo "wharf: tend --mirror --dry-run reads no host it would pull (exit $seen_rc) — nothing scheduled" >&2; exit 1
    fi
    if [ "$(uname -s)" != Darwin ] && [ -z "${CLOCK_LAUNCHCTL:-}" ]; then
      CLOCK_LAUNCHCTL="$(dirname "$clock")/systemd-launchctl"; export CLOCK_LAUNCHCTL
    fi
    # clock splits --run with shlex: the path quoted, so a checkout path holding a space stays one word
    run="$(python3 -c 'import shlex, sys; print(shlex.quote(sys.argv[1]))' "$here/bin/tend") --mirror"
    "$clock" schedule transcript-mirror --run "$run" --trigger hourly --launchd \
      --label dev.regatta.wharf.transcript-mirror $dry
    ;;
  --remove|"") echo "wharf: nothing to install or remove outside the plugin (install.sh --hooks prints the settings block to merge; --schedule adds the transcript mirror's hourly job)" ;;
  *) echo "usage: install.sh [--check | --hooks | --schedule [--dry-run] | --remove]" >&2; exit 2 ;;
esac
