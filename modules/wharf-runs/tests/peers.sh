#!/usr/bin/env bash
# The optional peers' absent cases (the design's G12, G22) and the hard ones named, never a stack
# trace: wharf-runs beside the core and wharf only, a config naming no legacy checkout, so keel,
# lighthouse's account, plumb's tier_check and helm are all absent. Scratch paths only.
#   bash modules/wharf-runs/tests/peers.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
M="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
fails=0
has()   { broke has "$@" && { fails=$((fails+1)); return; }; case "$1" in *"$2"*) echo "  ok   $3";; *) echo "  FAIL $3: [$2] not in [${1:0:300}]"; fails=$((fails+1));; esac; }
mkdir -p "$T/tree/.claude-plugin" "$T/tree/modules" "$T/cfg" "$T/claude" "$T/home"; : > "$T/tree/.claude-plugin/marketplace.json"
cp -R "$M/../regatta" "$T/tree/modules/regatta"; cp -R "$M/../wharf" "$T/tree/modules/wharf"; cp -R "$M" "$T/tree/modules/wharf-runs"
R="$T/tree/modules/wharf-runs"
E() { env -u REGATTA_HOME -u REGATTA_LEGACY -u CLAUDE_CODE_OAUTH_TOKEN -u AUTOFINISH_ACCOUNT -u DISPATCH_ACCOUNT -u DISPATCH_ASK -u DISPATCH_HELM \
  REGATTA_CONFIG="$T/cfg" CLAUDE_CONFIG_DIR="$T/claude" HOME="$T/home" CLAUDE_REPOS_JSON="$T/repos.json" "$@"; }
echo '{"repos": {}}' > "$T/repos.json"
# a bin/ file loaded as its callers load it (no .py, a dash): name, then a statement on it as `m`
load() { E python3 -c 'import importlib.machinery as im, importlib.util as iu, sys
l = im.SourceFileLoader(sys.argv[1].replace("-", "_"), sys.argv[2]); m = iu.module_from_spec(iu.spec_from_loader(l.name, l)); l.exec_module(m)
exec(sys.argv[3])' "$1" "$R/bin/$1" "$2" 2>&1; }

echo "peers absent: wharf-runs beside the core and wharf"
check "$(load autofinish 'print([m.common.tool(n) for n in ("keel", "account", "tier_check.py", "helmlib.py", "ask", "helm")])')" \
      "[None, None, None, None, None, None]" "no peer is found"
check "$(load pickup 'print(m.ACCOUNT, m.account_for("/x", {}, type("A", (), {"account": "auto", "dry_run": True})(), True))')" \
      "None (None, {}, None)" "G12: pickup with no account tool starts on the one login"
check "$(load pickup 'r = m.common.load_source("peer_work", str(m.BIN / "runwhy.py"))
a = r.work_record("Task: Build next\nSteps: S1 of docs/p.md\n", "shop")
b = r.work_record("Task: Build next\nSteps: S2 of docs/p.md\n", "shop")
print(a["kind"], b["kind"], a["original_id"] != b["original_id"], b["planned"]["code"])')" \
      "step step True None" "  no keel: explicit steps keep distinct identities, unavailable sizes stay unknown"
check "$(load pickup 'import sys
try:
    m.named_account("claude-x", False, True)
except m.Stop as e:
    print(e)')" "--account claude-x: no account tool here (lighthouse is not installed) — nothing was opened" \
      "  --account LABEL without it: refused, said so"
check "$(load pickup 'import sys, types
name = "claude/laptop/2026-01-01-old-peer"
b = types.SimpleNamespace(local="tip", remote=None, tips=["tip"])
writes = []
older = types.SimpleNamespace(
    collect=lambda root: {name: b}, target=lambda root, main: "main",
    out=lambda *args: "base", prove=lambda *args: None, probably=lambda *args: None,
    carried=lambda *args: "old carrier hint", archive=lambda *args: writes.append(args))
sys.modules["branches"] = older
for label, call in (("review", lambda: m.review_lines("/fixture", "main", name)),
                    ("archive", lambda: m.cmd_archive("/fixture", "main", name, True))):
    try:
        call()
    except m.Stop as e:
        print(label, e.code, str(e))
print("writes", len(writes))
older.carried_hint = lambda *args: "shared carrier hint"
print("current peer", m.carried_hint("/fixture", name, b, "main"))')" \
      "review 1 wharf's branches helper predates shared archive hints — update the wharf plugin
archive 1 wharf's branches helper predates shared archive hints — update the wharf plugin
writes 0
current peer shared carrier hint" \
      "pickup with older wharf: review and archive stop cleanly before writes; a current peer delegates"
check "$(load autofinish-run 'import os; os.environ.pop("CLAUDE_CONFIG_DIR", None); print(m.ACCOUNT, m.account_pick(type("T", (), {"primary": "/x"})()))')" \
      "None (None, None, 'no account tool (lighthouse not installed) — the login this run was started with')" \
      "G12: autofinish-run with no account tool keeps the login it was started with"
check "$(load autofinish 'print(m.memo_status("/tmp", "x.md"), m.account("pick")[0])')" "None None" \
      "  autofinish: no keel, no D-list verdict; no account, no pick — neither raises"
check "$(load autofinish 'print(m.default_week())')" "(False, None)" "  …and no tier_check: the week reads as not tight"
check "$(load autofinish 'print(m._read_landing_mode("claude/x/2026-11-01-a", mode_hint="yolo"), m._read_landing_mode("claude/x/2026-11-01-a"))')" \
      "('yolo', \"the run's mode hint\", False) ('default', 'the default', False)" \
      "  …and no helm: _read_landing_mode keeps mode_hint or default, never unreadable"

check "$(load build-review 'import contextlib, io, os, subprocess
from pathlib import Path
from unittest.mock import patch
root = Path(os.environ["HOME"]).parent
repo = root / "park-repo"
repo.mkdir()
ident = root / "park-gitconfig"
ident.write_text("[user]\nname = test\nemail = test" + chr(64) + "example.invalid\n")
os.environ["GIT_CONFIG_GLOBAL"] = str(ident)
os.environ["GIT_CONFIG_NOSYSTEM"] = "1"
def g(*args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True)
g("init", "-q", "-b", "main")
branch = "claude/laptop/2026-12-14-park"
g("checkout", "-q", "-b", branch)
brief = repo / "docs/handoff/2026-12-14-park.md"
brief.parent.mkdir(parents=True)
brief.write_text("# Build park\n\nTask: repair the change.\n")
g("add", ".")
g("commit", "-qm", "brief")
calls = root / "park-dispatch.calls"
dispatch = root / "park-dispatch"
dispatch.write_text("#!/bin/sh\nprintf started >> " + str(calls) + "\n")
dispatch.chmod(0o755)
def record(session):
    return dict(branch=branch, session=session, ended="today", outcome="cap", rounds=[])
out, err = io.StringIO(), io.StringIO()
with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), \
        patch.object(m, "parks_since", return_value=(0, None)), \
        patch.object(m, "session_parked", return_value=False), \
        patch.object(m, "append", return_value=("park-sha", None)), \
        patch.object(m, "park_tool", return_value=str(dispatch)):
    d = record("first")
    assert m.park(str(repo), d, branch, "demo", "first") == 0
assert d["parked"]["road"] == "fix-round", out.getvalue() + err.getvalue()
assert calls.read_text() == "started"
assert "## Build fix round" in brief.read_text()
with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), \
        patch.object(m, "parks_since", return_value=(m.PARK_ROUNDS, None)):
    d = record("second")
    assert m.park(str(repo), d, branch, "demo", "second") == 0
assert d["parked"]["road"] == "ask"
assert "stop doc: no course" in err.getvalue(), err.getvalue()
assert "no D-item written" in err.getvalue(), err.getvalue()
assert calls.read_text() == "started"
assert "➤ Answer:" not in brief.read_text()
print("fix round dispatched once; absent Keel explicitly holds owner question")')" \
      "fix round dispatched once; absent Keel explicitly holds owner question" \
      "build-review park without keel dispatches an ordinary round and reports the missing owner-question peer"

echo "G22: dispatch with no helm — its lookup (the prompt case is test_dispatch.sh's)"
mkdir -p "$T/stub"; printf '#!/bin/sh\necho "$*" >> "%s/claude.calls"\n' "$T" > "$T/stub/claude"; chmod +x "$T/stub/claude"
check "$(E bash -c 'here="$(cd "$(dirname "$1")/.." && pwd)"; eval "$(sed -n "/^core=\"\"; overlay=/,/^)\"$/p" "$1")"; echo "core=${core:+found} ask=[$p_ask] helm=[$p_helm] keel=[$p_keel] account=[$p_account]"' sh "$R/bin/dispatch" 2>&1 | sed "s|$T|T|g")" \
      "core=found ask=[] helm=[] keel=[] account=[]" "dispatch's lookup: the core found, every optional peer empty"

echo "the core missing: one line, never a traceback"
mkdir -p "$T/alone/modules"; cp -R "$M" "$T/alone/modules/wharf-runs"
for t in autofinish autofinish-run pickup wharf; do
  out=$(E python3 "$T/alone/modules/wharf-runs/bin/$t" --help 2>&1); rc=$?
  check "$rc $(printf '%s' "$out" | grep -c Traceback)" "2 0" "$t without the core: exit 2, no traceback"
done
out=$(E python3 "$T/alone/modules/wharf-runs/libexec/tidy" --help 2>&1); rc=$?
check "$rc $(printf '%s' "$out" | grep -c Traceback)" "2 0" "tidy without the core: exit 2, no traceback"
out=$(E bash "$T/alone/modules/wharf-runs/bin/dispatch" --status 2>&1); rc=$?
check "$rc" "2" "dispatch without the core: exit 2"
has "$out" "the regatta core is missing" "  saying so"
out=$(echo '{"prompt": "/finish"}' | E python3 "$T/alone/modules/wharf-runs/hooks/cold_prompt.py" 2>&1); rc=$?
check "$rc" "0" "cold_prompt (a UserPromptSubmit hook) without the core: exit 0, the prompt passes"
has "$out" "regatta core not found" "  one line on stderr"

echo; [ $fails -eq 0 ] && echo "all passed" || { echo "$fails FAILED"; exit 1; }
