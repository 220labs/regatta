#!/usr/bin/env bash
# helm with no peer: a scratch checkout of the core and this module alone (no keel, plumb, wharf,
# wharf-runs; a legacy checkout that holds none of them), so each optional edge takes the fallback
# its README names, never a traceback (the design's C2, G26 and the edges B12 put behind tool()).
# And the shapes that do not depend on a peer: surfaces.schema.json against surfaces.KNOWN.
#   bash modules/helm/tests/peers.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
H="$(cd "$(dirname "$0")/.." && pwd)"
ROOT="$(cd "$H/../.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
fails=0
has() { broke has "$@" && { fails=$((fails+1)); return; }; case "$1" in *"$2"*) echo "  ok   $3";; *) echo "  FAIL $3: [$2] not in [${1:0:300}]"; fails=$((fails+1));; esac; }

for v in $(env | sed -n 's/^\(REGATTA[A-Za-z0-9_]*\)=.*/\1/p; s/^\(DISPATCH[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
unset CLAUDE_UNATTENDED REGATTA_UNATTENDED CLAUDE_CODE_DISABLE_BACKGROUND_TASKS AUTOFINISH_CALLER_UNATTENDED SURFACES_FILE ACCOUNTS_FILE PLANS_DIR GH_TOKEN GITHUB_TOKEN HELM_OWNER_TOKEN HELM_MACHINE_TOKEN
S="$T/tree"; mkdir -p "$S/.claude-plugin" "$S/modules" "$T/overlay/bin" "$T/home" "$T/config/regatta"
cp "$ROOT/.claude-plugin/marketplace.json" "$S/.claude-plugin/"
cp -R "$ROOT/modules/regatta" "$H" "$S/modules/"
# the config dir names an empty overlay checkout (since B14b tool() never looks there anyway)
printf '%s\n' "$T/overlay" > "$T/config/regatta/overlay"
export HOME="$T/home" REGATTA_CONFIG="$T/config" PLANS_DIR="$T/plans" PLAN_CACHE_DIR="$T/cache" PLAN_HOST=testhost \
       ASK_CACHE_DIR="$T/askcache" ATTENTION_LOG_DIR="$T/attention" PLAN_NO_DEPLOY=1 PLAN_NO_MEMO=1 PLAN_NO_GH=1
SB="$S/modules/helm/bin"
py() { python3 -c "import sys; sys.path.insert(0, '$SB'); $1" 2>&1; }

echo "no peers: each edge says what it skips"
# the keys the core needs once the overlay's marker exists (B2b, common.OVERLAY_KEYS) — without one the core
# refuses to load, and every peer would read as absent for that reason alone — and the laptop
mkdir -p "$T/config/regatta"; echo Owner > "$T/config/regatta/owner"; echo laptop > "$T/config/regatta/laptop"
echo transcripts > "$T/config/regatta/guarded"; : > "$T/config/regatta/orca-deny"
echo "$T/logs" > "$T/config/regatta/log-dir"; echo "$T/projects" > "$T/config/regatta/projects"
check "$(py 'import helmlib; print(helmlib._common().OWNER_NAME)')" "Owner" "the core loads from this config (so a None below is a peer's absence)"
check "$(py 'import helmlib; print(helmlib.peer("keel"), helmlib.peer("dispatch-rc"), helmlib.harness_adapter("claude_code.py"))')" \
      "None None None" "peer() and harness_adapter(): None for keel, dispatch-rc and the adapter"
check "$(py 'import helmlib; print(helmlib._sheep_gate, helmlib.GUARDED)')" \
      "None ('transcripts',)" "no keel: the guarded list is the core's (regatta/guarded)"
check "$(python3 - "$SB" <<'PY' 2>&1
import importlib.machinery, importlib.util, sys
sys.path.insert(0, sys.argv[1])
loader = importlib.machinery.SourceFileLoader("ask_alone", sys.argv[1] + "/ask")
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("ask_alone", loader)); loader.exec_module(m)
print(m.class_mentions("stall on h: x · S1 gone", ("stall",)))
PY
)" "True" "no lighthouse: no class table, so every stall issue mentions as before it, never a traceback"
check "$(py 'import issues_timer as t; print(t.Launcher().refusal())')" \
      "wharf-runs' jobguard.py is not installed; no job is loaded or removed without it" "no wharf-runs: the issues timer loads nothing and says why"
check "$(unset HELM_LAUNCHCTL; py 'import issues_timer as t; t.sys.platform = "linux"; t.timer("check")')" \
      "timer: wharf-runs' systemd-launchctl is not installed; no job is loaded here without it" "…nor asks a launcher that is not there, off macOS"
mkdir -p "$T/config/helm"; echo example/logbook > "$T/config/helm/logbook-repo"
check "$(py 'import backlog_sources as s, helmlib; from types import SimpleNamespace as N; r=N(common=helmlib._common(), fence=N(reg={}, key_hidden=lambda k: False), states={}); s.Sources.bugs(r); print(r.states["bugs"])')" \
      "lighthouse ops absent; bugs skipped" "backlog bugs without lighthouse name the skipped source"
check "$(py 'import backlog_bugs as g, helmlib; print(g.refresh_price(helmlib._common(), {"/none"}, 1.0), g.read_price(helmlib._common()))')" \
      "the usage records did not read (35.0, 0)" "a bug's price without lighthouse: the prior, and why (backlog-flow S5)"
check "$(py 'import backlog, helmlib; p = backlog.priors(helmlib._common()); print(p["sizes_state"], "sizes" in p)')" \
      "plumb's trim absent; size estimates use the linear prior False" "backlog estimates without plumb's trim name the skip and keep the linear prior"
check "$(py 'import backlog_sources as s; from types import SimpleNamespace as N; r=N(states={}); s.Sources.ideas(r); print(r.states["ideas"])')" \
      "unread or sparks absent (or another host)" "backlog ideas without sparks remain visibly unread"
check "$(py 'import backlog as b, backlog_idea_brief as ib, helmlib; b.Fence = lambda c: type("F", (), {"torn": False, "blind": False}); print(ib.prepare({"kind": "idea", "key": "note-abcdef123456"}, "go", helmlib._common())[1])')" \
      "sparks is absent or older than this starter" "an idea's brief without sparks is refused by name (idea-start S5)"
mkdir -p "$T/config/wharf-runs"
echo buildbox:buildbox-ssh > "$T/config/wharf-runs/ssh"
check "$(py 'import asklib; print(asklib.peer_hosts(), asklib.peer_alias("buildbox"))')" \
      "{'buildbox': 'buildbox-ssh'} buildbox-ssh" "no wharf-runs: message relays retain the configured alias"
check "$(py 'import asklib; asklib._MESSAGE_PEERS[:] = [object()]; print(asklib.peer_hosts())')" \
      "{'buildbox': 'buildbox-ssh'}" "an older message reader without discovery keeps the configured roads"
mkdir -p "$T/home/.claude/projects/p"; printf '{"type":"assistant","message":{"model":"m","usage":{"output_tokens":5}}}\n' > "$T/home/.claude/projects/p/s1.jsonl"
check "$(py 'import helmlib; print(helmlib.session_cost("s1"))')" "None" "G26: no usage-report (plumb) — no cost, no crash"
check "$(py 'import scope_reports as r, helmlib; from pathlib import Path; c=helmlib._common(); print(r.usage("dock", c, {}), r.weekly("dock", c, Path.cwd()))')" \
      "None None" "no plumb or aurora: the scope spend and weekly readers stay unread"
check "$(py 'import helm_render; print(helm_render.week_line())')" "None" "G26: no tier_check (plumb) — no week line"
out=$(py 'import helm_render; print(helm_render.draft_cards())')
has "$out" "comms not installed; draft cards skipped" "no comms: draft cards name the missing peer"
check "$(py 'import helm_render as h; d = h.day_reports(False); print(d["state"], d["days"])')" \
      "off []" "no plumb: the board's day report is off, not unread (issue loop S16)"
mkdir -p "$T/empty"
out=$("$S/modules/helm/libexec/helm" backlog --repo "$T/empty" --json 2>&1)
check "$(printf '%s' "$out" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["items"], d["sources"]["registry"])')" \
      "[] repository guards unreadable; every source fenced" "backlog without keel's guarded policy fences every shared source"
out=$("$S/modules/helm/libexec/helm" backlog publish --course-repo "$T/empty" 2>&1)
has "$out" "keel not installed; Course publication skipped" "backlog publication without keel names the missing peer"
check "$(py 'import asklib; print(asklib.log_relay("answered", "d", session="s", cwd="/x")); import glob; f = glob.glob("'"$T"'/attention/*.jsonl"); import json; print(len(f), json.loads(open(f[0]).read()))' | sed "s/'ts': '[^']*', //; s/, 'login.*//")" \
      "True
1 {'event': 'Relay', 'type': 'answered', 'tool': '', 'detail': '', 'session': 's', 'cwd': '/x'" \
      "G26: no attention (plumb) — the relay row is written by hand, to the same file, with no detail (nothing judged its scope)"
check "$(py 'import helm_render; print(helm_render.local_main_red_cards())')" "[]" "host main-red cards without wharf-runs: optional source absent"
check "$(py 'import helm_render; print(helm_render.queue_health())')" "None" "queue health without wharf-runs: no source"
check "$(py 'import stalls; j = stalls.judge(peer=False, live_call=False); print(j["stalls"], j["notes"])')" \
      "[] ['stalls: wharf-runs not installed (dispatch-rc, its harness adapter) — no runs to judge']" "no wharf-runs: stalls judges nothing, and says so"
check "$(py 'import helmlib, stalls; print(stalls.s3_max_age_h(), repr(helmlib.run_branch_landed("/x", "demo", "claude/x", "testhost")))')" \
      "48.0 ''" "no wharf-runs: S3 max age defaults to 48 h and run_branch_landed returns empty"
"$S/modules/helm/libexec/helm" ship demo --id d1 --repo /x/demo > /dev/null 2>&1; check "$?" "0" "helm ship with no peer"
check "$(cd "$T" && "$S/modules/helm/libexec/helm" render d1 2>&1 | grep -c 'local:')" "1" "helm render with no peer: the local page"
check "$(py 'import importlib.machinery as m; h = m.SourceFileLoader("h", "'"$S"'/modules/helm/libexec/helm").load_module(); print(h.keel("list")[2]); print(h.wharf_once(True))')" \
      "keel not installed (the keel module): no doc read
['wharf: skipped — not installed (wharf-runs)']" "helm's keel() and wharf pass: one line each"
printf '%s\n' '{"repos": {}, "scopes": {"s": {"repos": [], "yard": "testhost"}}}' > "$T/yard.json"
mkdir -p "$T/cfg-plain"   # a stranger's install: no overlay (`legacy`), so the core's private values keep their defaults
# launchd's tick (no session, not unattended): a caller's session id would answer before the absent peer
check "$(unset CLAUDE_CODE_SESSION_ID CLAUDE_UNATTENDED REGATTA_UNATTENDED; REGATTA_CONFIG="$T/cfg-plain" CLAUDE_REPOS_JSON="$T/yard.json" py 'import helmlib, stalls_tick; print(helmlib.brake_refusal()); print(stalls_tick.deadman_ping(brake="x")); print(stalls_tick.ensure_skippers("armed", "x"))')" \
      "None
['deadman: not pinged — not installed (lighthouse)']
[]" "S11 without wharf-runs or lighthouse: no brake read, the yard's ping is one quiet line, the held skippers pass says nothing"
check "$(REGATTA_CONFIG="$T/cfg-plain" CLAUDE_REPOS_JSON="$T/none.json" py 'import stalls_tick; print(stalls_tick.deadman_ping())')" "[]" "S11: a host that is no yard pings nothing, with or without lighthouse"
out=$("$S/modules/helm/libexec/helm" task d1 t1 --done-when pr_merged 2>&1); check "$?" "1" "--done-when without blueprintlib (wharf-runs): refused …"
has "$out" "blueprintlib.py (wharf-runs), which is not installed" "  … in one line"
git init -q "$T/repo"; printf '# Doc\n\n**D1 — x?** Reversible: yes\n➤ Recommended: A\n➤ Answer:\n' > "$T/repo/doc.md"
out=$(cd "$T/repo" && "$SB/ask" relay doc.md D1 2>&1); has "$out" "keel is not installed" "ask relay without keel: one line"
out=$(SURFACES_HOST=buildbox python3 -c "
import sys, argparse; sys.argv = ['ask']; sys.path.insert(0, '$SB')
from importlib.machinery import SourceFileLoader as L
m = L('ask', '$SB/ask').load_module()
import time; f, r = m.poll_jobs(argparse.Namespace(dry_run=False, repos=None)); m.run_jobs(f + r, time.time() + 600)" 2>&1)
check "$out" "ask poll: hail not installed — the subscriptions' fulfil, the mailbox's pull skipped
ask poll: keel not installed — the lookout skipped" "ask poll without keel or hail (crosstalk S6): one line each, no traceback"
out=$(printf '{"session_id": "abcd1234", "hook_event_name": "SessionStart", "cwd": "%s"}' "$T" | CLAUDE_TALK_HOSTS=testhost python3 "$S/modules/helm/hooks/talk_nudge.py" 2>&1; echo "rc=$?")
check "$out" "rc=0" "talk_nudge without keel's gate: silent, exit 0"
out=$(printf '{"tool_name": "AskUserQuestion", "hook_event_name": "PreToolUse"}' | CLAUDE_UNATTENDED=1 python3 "$S/modules/helm/hooks/ask_guard.py" pretool)
has "$out" '"permissionDecision": "deny"' "ask_guard denies an unattended AskUserQuestion with no peer"
has "$out" "$S/modules/helm/bin/ask relay" "  … naming this module's bin/ask"
out=$(python3 - "$SB" <<'PY' 2>&1
import sys; sys.path.insert(0, sys.argv[1]); import skipperlib
for f, a in ((skipperlib.pick, ("/x",)), (skipperlib.ensure_trusted, ("/x", {}))):
    try:
        f(*a)
    except skipperlib.Refused as e:
        print(e)
print(skipperlib.ensure(True))
PY
)
check "$out" "no login (lighthouse's account is not installed)
no trust check (wharf-runs' dispatch-rc is not installed)
[]" "S5's skipper without lighthouse or wharf-runs: a refusal naming each, no traceback; no lease, no line"

printf -- '---\nship: x\n---\n' > "$T/bp.md"
out=$("$S/modules/helm/libexec/helm" send "$T/bp.md" 2>&1); check "$?" "2" "S7's helm send without wharf-runs: refused, exit 2 …"
check "$out" "helm send: refused: wharf-runs' blueprintlib.py is not here: a blueprint cannot be read (install wharf-runs)" "  … in one line"
out=$("$S/modules/helm/libexec/helm" send --text "a task" --repo "$T/repo" 2>&1); check "$?" "2" "  --text too"
check "$out" "helm send: refused: wharf-runs' blueprintlib.py is not here: a blueprint cannot be read (install wharf-runs)" "    the same line"
out=$(PLAN_NO_GH=1 "$S/modules/helm/libexec/helm" issues setup --check 2>&1); check "$?" "1" "S2's helm issues setup --check without peers: owed, exit 1 …"
has "$out" "helm issues setup: owed" "  … one summary line, no traceback"
echo '{"repos": {}}' > "$T/orphans.json"
out=$(CLAUDE_REPOS_JSON="$T/orphans.json" "$S/modules/helm/libexec/helm" orphans 2>&1); check "$?" "3" "held-orphans-steps S1's helm orphans without keel: exit 3 …"
check "$out" "orphans: no repo judged (guard: the guarded list does not read (keel's gate, regatta/guarded or the confidential roots))" "  … in one line"
mkdir -p "$T/cfg-orphans/wharf-runs"; cp -R "$T/config/regatta" "$T/cfg-orphans/"; echo example/queue > "$T/cfg-orphans/wharf-runs/queue-repo"
check "$(REGATTA_CONFIG="$T/cfg-orphans" py 'import adoptlib, orphan_reads
try: orphan_reads.Readers._queue(9e9)
except adoptlib.Unread as e: print(e)')" "dispatch-queue is not installed here (wharf-runs)" "  … and without wharf-runs: the queue is unread, never empty"
out=$(py "import types, issues_writer as w
s = types.SimpleNamespace(st={'checked': 0, 'steps': {'app:docs/p.md#S1': {'n': 1, 'open': True}}}, guarded=lambda r: False, out=print)
w.Writer.doc_sweep(s)")
check "$out" "helm issues: keel not installed or not loading; no step closes from its doc" "helm issues pass without keel (queue-issues S8): one line, no traceback"

mkdir -p "$T/fakebin"
printf '#!/bin/sh\necho ran > "%s/fakebin-ran"\necho not-json\n' "$T" > "$T/fakebin/hail"; chmod +x "$T/fakebin/hail"
check "$(PATH="$T/fakebin:$PATH" python3 - "$SB" <<'PY' 2>&1
import importlib.machinery as m, sys
sys.path.insert(0, sys.argv[1])
import charterlib, helmlib
ask = m.SourceFileLoader("ask", sys.argv[1] + "/ask").load_module()
print(charterlib.hail_exe(), ask.rung_road("charterer"), charterlib.hail("s1", "laptop", "report", "hi")["why"],
      charterlib.fenced({"repo": "/x/demo", "tasks": []}))
PY
)" "None (False, 'charterer: hail is not installed here') hail not installed (wharf-runs) True" \
  "charterlib without keel or wharf-runs: hail_exe is None (never bare hail on PATH), rung_road is False, fenced fails closed"
SK="$T/tree-keel"; mkdir -p "$SK/.claude-plugin" "$SK/modules" "$T/plans-keel"
cp "$ROOT/.claude-plugin/marketplace.json" "$SK/.claude-plugin/"
cp -R "$ROOT/modules/regatta" "$ROOT/modules/keel" "$H" "$SK/modules/"
PLANS_DIR="$T/plans-keel" "$SK/modules/helm/libexec/helm" ship demo --id k1 --repo /x/demo > /dev/null 2>&1
PLANS_DIR="$T/plans-keel" "$SK/modules/helm/libexec/helm" task k1 work > /dev/null 2>&1
PLANS_DIR="$T/plans-keel" CLAUDE_CODE_SESSION_ID= CLAUDE_CODE_DISABLE_BACKGROUND_TASKS= "$SK/modules/helm/libexec/helm" charter --join k1 --by sess1111 --from laptop > /dev/null 2>&1
check "$(PATH="$T/fakebin:$PATH" PLANS_DIR="$T/plans-keel" python3 - "$SK/modules/helm/bin" <<'PY' 2>&1
import importlib.machinery as m, sys
sys.path.insert(0, sys.argv[1])
import charterlib
ask = m.SourceFileLoader("ask", sys.argv[1] + "/ask").load_module()
rows = charterlib.report_pass()
push = ask.push("charterer", "Q?", "body", msg={"plan": "k1", "block": "work", "kind": "ask", "key": ["testhost", "k1", "doc.md#D1"], "title": "Q?"})
print(rows, [charterlib.fault(l) for l in rows], push["road"], push["said"])
PY
)" "['charters: skipped — hail not installed (wharf-runs)'] [False] none charterer: hail is not installed here" \
  "chartered ship without wharf-runs (with keel): report_pass skips in one non-fault line and ask.push ignores unrelated hail on PATH"
check "$([ -e "$T/fakebin-ran" ] && echo ran || echo untouched)" "untouched" "  unrelated hail on PATH was never executed"

echo "the core gone: the libraries raise or step aside, the CLIs say one line"
N="$T/nocore"; mkdir -p "$N"; cp -R "$H" "$N/"; rm -f "$T/config/regatta/overlay"
check "$(python3 -c "import sys; sys.path.insert(0, '$N/helm/bin'); import asklib; print(asklib._common(), asklib._peer('sheep'))" 2>/dev/null)" \
      "None None" "asklib without a core: None, never an exit (keel's Stop lint loads it)"
check "$(python3 -c "import sys; sys.path.insert(0, '$N/helm/bin'); import helmlib; print(helmlib.peer('keel'), helmlib.GUARDED)" 2>/dev/null)" \
      "None ()" "helmlib without a core: imports, no list to guard by"
check "$(python3 -c "import sys; sys.path.insert(0, '$N/helm/bin'); import helmlib, stalls; print(stalls.s3_max_age_h(), repr(helmlib.run_branch_landed('/x', 'demo', 'claude/x', 'testhost')))" 2>/dev/null)" \
      "48.0 ''" "stalls.s3_max_age_h and helmlib.run_branch_landed without a core: default and empty"
out=$(python3 "$N/helm/bin/stalls_tick.py" --status 2>&1); has "$out" "the regatta core is missing" "stalls_tick without a core: the line that names it"

echo "install.sh: the ask poll's plist, never the real launchd"
# the main checkout when this is a linked worktree of one that holds helm, else this checkout
MAIN=$(dirname "$(git -C "$ROOT" rev-parse --path-format=absolute --git-common-dir 2>/dev/null)")
[ -d "$MAIN/modules/helm" ] || MAIN=$ROOT
printf '#!/bin/sh\necho "$@" >> "%s/lc.log"\n' "$T" > "$T/lc"; chmod +x "$T/lc"
out=$(HELM_LAUNCH_DIR="$T/la" HELM_LAUNCHCTL="$T/lc" HELM_LABEL=test.ask-poll HELM_LOG="$T/poll.log" sh "$H/install.sh" --schedule)
has "$out" "scheduled test.ask-poll" "--schedule writes and loads the job"
check "$(python3 -c "import plistlib,sys; d=plistlib.load(open('$T/la/test.ask-poll.plist','rb')); print(d['ProgramArguments'][1:], d['StartInterval'], d['RunAtLoad'], d['StandardOutPath'] == '$T/poll.log')")" \
      "['$MAIN/modules/helm/bin/ask', 'poll'] 300 True True" "  the module's bin/ask poll every 5 min, from the main checkout, the log it is given"
has "$(cat "$T/lc.log")" "bootstrap gui/$(id -u) $T/la/test.ask-poll.plist" "  loaded through the launchctl it is given"
check "$(HELM_LABEL=test.ask-poll HELM_LOG="$T/poll.log" sh "$H/install.sh" --plist | python3 -c "import plistlib,sys; print(plistlib.loads(sys.stdin.buffer.read())['Label'])")" "test.ask-poll" "--plist prints the same plist"
HELM_LAUNCH_DIR="$T/la" HELM_LAUNCHCTL="$T/lc" HELM_LABEL=test.ask-poll sh "$H/install.sh" --remove > /dev/null
check "$([ -f "$T/la/test.ask-poll.plist" ] && echo kept || echo gone)" "gone" "--remove unloads and deletes it"

echo "surfaces.json's schema"
check "$(python3 - "$H" <<'PY'
import json, sys
sys.path.insert(0, sys.argv[1] + "/bin")
import surfaces
sc = json.load(open(surfaces.SCHEMA))["properties"]
def enum(seam, key):
    v = sc[seam]["properties"][key] if key != "*" else sc[seam]["additionalProperties"]
    if "oneOf" in v:   # a host row: a list of backends, or one as a string (charterer S3), the same words
        lst, one = v["oneOf"]
        assert set(lst["items"]["enum"]) == set(one["enum"]), "the list's and the string's backends"
        v = lst
    v = v.get("items", v)
    return set(v["enum"])
print(all(enum(n.split(".")[0], n.split(".")[1]) == ok for n, ok in surfaces.KNOWN.items()))
print(sorted(set(sc) - {"_", "plan"}) == sorted(surfaces.DEFAULTS))
lad = json.load(open(surfaces.SCHEMA))["$defs"]["ladder"]["items"]["properties"]
n = sc["notify"]["properties"]
print(set(lad["via"]["enum"]) == surfaces.CHANNELS, set(lad["when"]["enum"]) - {None} == surfaces.WHEN,
      set(n["quiet"]["properties"]["except"]["items"]["enum"]) == set(surfaces.LADDER_KINDS),
      sorted(n) == sorted(surfaces.LADDER_KEYS))
PY
)" "True
True
True True True True" "every enum is surfaces.KNOWN's, every seam a DEFAULTS row; the ladder's channels, when, kinds and keys surfaces' (charterer S3)"
check "$(python3 -c "import sys, json; sys.path.insert(0, '$H/bin'); import surfaces; print(surfaces.validate(json.load(open('$H/tests/surfaces.json'))))")" "[]" "the fixture is valid"
check "$(REGATTA_CONFIG=/cfg python3 -c "import sys; sys.path.insert(0, '$H/bin'); import surfaces; print(surfaces.FILE)")" "/cfg/helm/surfaces.json" "the default is the config dir's helm/surfaces.json (C3)"

echo; [ $fails -eq 0 ] && echo "peers: all passed" || { echo "peers: $fails FAILED"; exit 1; }
