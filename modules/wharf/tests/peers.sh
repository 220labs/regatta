#!/usr/bin/env bash
# The optional peers' absent cases not in the other suites (the design's G2, G3, G5, G6, G8, G32): wharf beside
# the core and nothing else, a config naming no legacy checkout. Each lookup is None, and each
# caller takes the fallback its comment names — never a stack trace. Scratch paths only.
#   bash modules/wharf/tests/peers.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
unset CLAUDE_CODE_SESSION_ID CLAUDE_UNATTENDED REGATTA_UNATTENDED CLAUDE_CODE_DISABLE_BACKGROUND_TASKS
for v in $(env | sed -n 's/^\(DISPATCH_[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
M="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
fails=0
mkdir -p "$T/tree/.claude-plugin" "$T/tree/modules" "$T/cfg" "$T/claude"; : > "$T/tree/.claude-plugin/marketplace.json"
cp -R "$M/../regatta" "$T/tree/modules/regatta"; cp -R "$M" "$T/tree/modules/wharf"
py() { env -u REGATTA_HOME -u REGATTA_LEGACY -u CLAUDE_HOOK_NO_AUTOFINISH -u CLAUDE_AUTOFINISH_BIN REGATTA_CONFIG="$T/cfg" CLAUDE_CONFIG_DIR="$T/claude" HOME="$T/home" \
  python3 -c "import sys; sys.path.insert(0, sys.argv[1]); $1" "$T/tree/modules/wharf/hooks" 2>&1; }

echo "peers absent: wharf and the core alone"
check "$(py 'import checkpoint, common; print([common.tool(n) for n in ("keel", "autofinish", "pickup", "usage-report", "tier_check.py", "claude-settings", "sheep")])')" \
      "[None, None, None, None, None, None, None]" "no peer is found"
check "$(py 'import branches; print(branches.MEMO_TOOL, branches.memo_tool())')" "None None" "G5: branches reads no D-lists without keel"
check "$(py 'import branches; b = type("B", (), {"name": "claude/laptop/2026-10-19-x"})(); print(branches.review_line(b))')" \
      "pickup review claude/laptop/2026-10-19-x (with wharf-runs installed)" "G3: the review line names pickup and the module it comes with"
check "$(py 'import sync; print(sync.user_settings_notes())')" "([], [])" "G8: no claude-settings, no settings note"
check "$(py 'import os; os.environ.pop("CLAUDE_HOOK_NO_SHEEP", None); import sync; print(sync.sheep_notes())')" "[]" "  no sheep, no sessionpipe note"
# a sheep with hooks_heal (hooks-everywhere): its lines come first, then the notes read what is left; one without it
# only notes, as before. A stand-in sheep in a scratch keel, removed after: the cases below want keel absent.
mkdir -p "$T/tree/modules/keel/bin" "$T/tree/modules/keel/.claude-plugin"
printf '{"name": "keel"}\n' > "$T/tree/modules/keel/.claude-plugin/plugin.json"
printf '{"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "x/sessionpipe-hook claude-code Stop"}]}]}}\n' > "$T/claude/settings.json"
cat > "$T/tree/modules/keel/bin/sheep" <<'PY'
import os
from pathlib import Path
HEALED = []
def hooks_heal():
    HEALED.append(1)
    return ["sessionpipe: healed one"]
def hook_totals():
    return {"gated": 1, "ungated": 0, "absent": 0}, [], 1, 0, ([] if HEALED else [Path("/d/settings.json")])
def control_notes():
    return []
if os.environ.get("NO_HEAL"):
    del hooks_heal
PY
check "$(py 'import os; os.environ.pop("CLAUDE_HOOK_NO_SHEEP", None); import sync; print(sync.sheep_notes())')" \
  "['sessionpipe: healed one']" "  a sheep with hooks_heal: the heal's line, and no dark note once healed"
check "$(NO_HEAL=1 py 'import os; os.environ.pop("CLAUDE_HOOK_NO_SHEEP", None); import sync; n = sync.sheep_notes(); print(len(n), "never hooked" in n[0])')" \
  "1 True" "  …one without it notes the dark dir, as before"
acct="$T/home"/.claude-acct-a   # spelled apart: the publish gate reads a fixture under a folder `home` as a machine path
mkdir -p "$acct"
printf '{"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "x/sessionpipe-hook claude-code Stop"}]}]}}\n' > "$acct/settings.json"
mv "$T/claude/settings.json" "$T/claude/settings.json.off"
check "$(py 'import os; os.environ.pop("CLAUDE_HOOK_NO_SHEEP", None); import sync; print(sync.sheep_notes())')" \
  "['sessionpipe: healed one']" "  …the heal runs where only another login dir is hooked"
acct0="$T/home"/.claude-acct-0   # sorts first; its settings.json a folder, which no read takes
mkdir -p "$acct0/settings.json"
check "$(py 'import os; os.environ.pop("CLAUDE_HOOK_NO_SHEEP", None); import sync; print(sync.sheep_notes())')" \
  "['sessionpipe: healed one']" "  …and a login dir whose settings.json will not read skips itself, never the heal"
rm -rf "$acct0" "$acct" "$T/claude/settings.json.off"
rm -rf "$T/tree/modules/keel" "$T/claude/settings.json"
check "$(py 'import sync; print(sync.sitting_notes())')" "[]" "  no wharf-runs, no claude-host sitting note"
check "$(py 'import checkpoint; print(checkpoint.MEMO, checkpoint.spawn_autofinish("--worktree", "/x"))')" "None False" "G1, G4: checkpoint finds neither keel nor the lander, and starts nothing"
check "$(py 'import checkpoint, common, pathlib; r = checkpoint.autofinish_at_stop(pathlib.Path("/x"), {"last_assistant_message": "Done.\n\n" + common.DECLARED_LINE}, "s", pathlib.Path("/x"), True); print(r[1], "no autofinish is installed" in (r[0] or ""))')" \
      "None True" "G1: the declared line with no lander is blocked, not noted — nothing would launch the branch"
mkdir -p "$T/claude/plugins"; echo '{"plugins": [{"installPath": 1}]}' > "$T/claude/plugins/installed_plugins.json"
check "$(py 'import checkpoint; print(checkpoint.common._installed_roots(), checkpoint.common.tool("keel"))')" "[] None" "  a registry of the wrong shape is none, never a raise at the deny hook's import"
echo '{"plugins": {"keel@regatta": [{"scope": "user", "installPath": 1}, {"projectPath": 2, "installPath": "/x"}]}}' > "$T/claude/plugins/installed_plugins.json"
check "$(py 'import checkpoint; print(checkpoint.common._installed_roots())')" "[]" "  …nor rows of the wrong shape"
rm "$T/claude/plugins/installed_plugins.json"

# B6's tools, loaded as their callers load them (a file in bin/, no .py), against a scratch registry
load() { printf 'import importlib.machinery, importlib.util\nl = importlib.machinery.SourceFileLoader("%s", "%s/tree/modules/wharf/bin/%s")\n%s = importlib.util.module_from_spec(importlib.util.spec_from_loader("%s", l)); l.exec_module(%s)\n' "$1" "$T" "$1" "$2" "$1" "$2"; }
mkdir -p "$T/reg/overlay" "$T/home/projects/secret/x"
printf '{"machine_account": "m", "guarded": ["secret"], "repos": {"overlay": {"github": "o/overlay"}}}\n' > "$T/reg/overlay/repos.json"
printf '{"repos": {}}\n' > "$T/reg/bare.json"
rpy() { CLAUDE_REPOS_JSON="$1" py "$2"; }
check "$(rpy "$T/reg/overlay/repos.json" "$(load repos r)
r.trust_and_host()")" "  trust: skipped — trust-projects not installed (lighthouse); each new repo asks once
  rc: skipped — rc-hosts not installed (wharf-runs); no Remote Control hosts loaded" "G2, G8: repos --clone skips trust and the rc hosts, each named"
check "$(rpy "$T/reg/overlay/repos.json" "$(load github-repo g)
g.register(\"k\", \"o/k\", \"k\")" | sed "s|$T|T|")" "github-repo: ⚠ knowledge-commit not installed (atlas) — add k to T/reg/overlay/repos.json by hand" \
      "G6: github-repo without knowledge-commit says to add the line by hand"
check "$(rpy "$T/reg/overlay/repos.json" "sys.path.insert(0, \"$T/tree/modules/wharf/bin\"); import session_status as s; print(s.GUARDED, s.guarded_path(\"$T/home/projects/secret/x\"), s.guarded_path(\"$T/home/projects/overlay\"))" 2>&1 | tail -1)" \
      "('secret',) True False" "G32: session_status's guard is the registry's list, with no helmlib (or planlib)"
check "$(rpy "$T/reg/bare.json" "sys.path.insert(0, \"$T/tree/modules/wharf/bin\"); import session_status as s; print(s.GUARDED)" 2>&1 | tail -1)" "()" \
      "  a registry without the list, and no helmlib (or planlib): nothing named guarded (a stranger's default)"

echo "closing classes: the core table and wharf agree (stuck-ships S7)"
for owner in "" Sam; do
  mkdir -p "$T/cfg/regatta"; printf '%s\n' "$owner" > "$T/cfg/regatta/owner"
  check "$(py 'sys.path.insert(0, sys.argv[1] + "/../bin"); import session_status as s, common
cases = ((common.LANDER_PREFIX + "fix round 1 of 3", "lander", s.LANDER, "⏳"),
         (common.PENDING_PREFIX + "the lander’s suite (test_lander.sh), then the two reviewers", "pending", s.PENDING, "⏳"),
         (common.HANDOVER_LINE, "handed", s.HANDED, "⏳"),
         (common.PENDING_PREFIX + "the reviewers", "pending", s.PENDING, "⏳"),
         (common.WAITING_PREFIX + "settle the check red on main", "waiting", s.WAITING, "🛑"),
         ("RELAYED TO skipper-1 — the open item", "relayed", s.RELAYED, "⏳"),
         (common.FINISH_LINES[0], "done", s.DONE, "✅"),
         (common.IDLE_PREFIX + "answered", "idle", s.DONE, "✅"))
for line, kind, status, mark in cases:
    text = common.marked(kind, line)
    print(common.ending(text)[0] == kind, common.ending_mark(text) == (mark, mark), s.closing(text) == status)
line = common.marked("lander", cases[0][0])
print(common.ending(line + "\n[doc](/tmp/course.md)")[0] == "lander",
      common.ending("```\n" + line + "\n```")[0] is None,
      common.ending(line + "\nMore prose.")[2][0] == "after",
      common.closing_kind(common.PENDING_PREFIX + "the reviewers, then " + cases[0][0]) == "pending")')" \
"True True True
True True True
True True True
True True True
True True True
True True True
True True True
True True True
True True True True" "classes, marks and ending boundaries, owner=[$owner]"
done

# the claude-host sitting note (2026-11-25), with a stand-in rc-hosts: on a Mac its --owed line, marked; elsewhere
# none, as nothing there is charged to a versioned claude
echo "sync.py's sitting note"
RH="$T/tree/modules/wharf-runs/bin"; mkdir -p "$RH"
printf 'import sys\nif sys.argv[1:] == ["--owed"]:\n    print("this Mac owes its claude-host sitting: stand-in")\n' > "$RH/rc-hosts"
want="['⚠ this Mac owes its claude-host sitting: stand-in']"; [ "$(uname)" = Darwin ] || want="[]"
check "$(py 'import sync; print(sync.sitting_notes())')" "$want" "rc-hosts --owed's line, marked, at every session start on a Mac"
check "$(CLAUDE_UNATTENDED=1 py 'import sync; print(sync.sitting_notes())')" "[]" "  an unattended run: no note (it can neither sit it nor tell the owner)"
check "$(REGATTA_UNATTENDED=1 py 'import sync; print(sync.sitting_notes())')" "[]" "  …REGATTA_UNATTENDED alike"
printf 'import sys\n' > "$RH/rc-hosts"
check "$(py 'import sync; print(sync.sitting_notes())')" "[]" "  nothing owed: no note"
printf 'import sys\nprint("rc-hosts: unknown --owed", file=sys.stderr)\nprint("noise")\nsys.exit(2)\n' > "$RH/rc-hosts"
check "$(py 'import sync; print(sync.sitting_notes())')" "[]" "  an rc-hosts that refuses --owed (an older one: exit 2) is no note"
rm -f "$RH/rc-hosts"; rmdir "$RH" "$T/tree/modules/wharf-runs"

echo; [ $fails -eq 0 ] && echo "all passed" || { echo "$fails FAILED"; exit 1; }
