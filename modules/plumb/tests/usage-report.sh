#!/usr/bin/env bash
# Tests for plumb's bin/usage-report, and the no-peer cases of every plumb file (G13, G15, G25, G35,
# G36, G37) — fixture transcripts, a fixture usage cache and app history, a pinned clock. No network,
# no model, nothing outside a scratch dir. Some cases read peers through the core's tool(): lighthouse's
# publish, wharf's fork_claude_session.py, aurora's week-digest (the fork section skips without them).   bash modules/plumb/tests/usage-report.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
B="$(cd "$(dirname "$0")/../bin" && pwd)"   # the module's bin/; the cases below name tools beside it
peer() { python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import find_core; sys.path.insert(0, find_core.hooks()); import common; print(common.tool(sys.argv[2]) or "")' "$B/../lib" "$1"; }
PUBLISH=$(peer publish); FORK=$(peer fork_claude_session.py); WD=$(peer week-digest)
T=$(mktemp -d); trap 'chmod -R u+w "$T" 2>/dev/null; rm -rf "$T"' EXIT
# A config dir of its own, naming no overlay: the core and every peer come from this checkout
# (the public twin runs it the same), and no private value of this Mac reaches a case.
export REGATTA_CONFIG="$T/config"; mkdir -p "$T/config/lighthouse"
mkdir -p "$T/config/regatta"; printf '%s\n' "$T/noproj" > "$T/config/regatta/projects"   # a scratch projects folder: a node report never lands in this Mac's real one
printf 'data:project_data\n' > "$T/config/lighthouse/shares"   # bin/publish's data share, as the cases name it
# the core's log dir, where the trim line reads the night's verdicts: a scratch one, never this Mac's
mkdir -p "$T/config/regatta" && echo "$T/logdir" > "$T/config/regatta/log-dir"
fails=0
lacks() { broke lacks "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  FAIL $3: found [$2]"; fails=$((fails+1)); else echo "  ok   $3"; fi; }

export TZ=America/Los_Angeles
export USAGE_HOST=testmac USAGE_DATA="$T/data" USAGE_RENDER=1
export CLAUDE_REPOS_JSON="$T/no-repos.json"   # no scopes unless a case names a registry: a session's own never reaches the suite
export ACCOUNTS_FILE="$T/no-registry.json"   # the readers default to the live config dir's registry since 2026-10-22: never read it here
# the weekly ratio: a scratch file, committed by a stub that records its argv
export COST_RATIO="$T/cost-ratio.json" USAGE_KNOWLEDGE_COMMIT="$T/kc.sh"
printf '#!/bin/sh\necho "$@" >> "$(dirname "$0")/kc.txt"\n' > "$T/kc.sh"; chmod +x "$T/kc.sh"
# the tick's `account refresh` (S4): a stub the tick runs with python, recording its argv, never the real login tooling
export USAGE_ACCOUNT="$T/acct.py"; printf 'import sys\nprint("refresh: stub", sys.argv[1:])\n' > "$T/acct.py"
export USAGE_CONFIG="$T/none.json" USAGE_CC="$T/cc" USAGE_CODEX="$T/codex" USAGE_ARCHIVE="$T/archive" USAGE_CLAUDE_JSON="$T/claude.json" USAGE_APP="$T/app"
export USAGE_NOW="2026-09-20T07:10:00-07:00"
export USAGE_DAY_REPORT=0   # the daily render calls bin/day-report: off unless a case stubs it (it reads ssh peers and gh)
# the core's dial log a push and a pull carry (overhead-roi S2): a scratch one, never this Mac's own
export USAGE_LIMIT_LOG="$T/limit-log.jsonl"
# The report is written under a scratch ~/projects and published by bin/publish to a scratch NAS and Drive
export USAGE_LOCAL_REPORTS="$T/projects/usage/reports" USAGE_PUBLISH=data
export PUBLISH_PROJECTS="$T/projects" PUBLISH_NAS="$T/nas" PUBLISH_DRIVE="$T/drive" PUBLISH_STATE="$T/pstate"
mkdir -p "$T/nas/project_data" "$T/drive/project_data"
RP="$T/projects/usage/reports"; SH="usage/reports"
mkdir -p "$T/cc/-proj/sess1/subagents" "$T/archive/proj" "$T/app"

python3 - "$T" <<'PY'
import json, sys
T = sys.argv[1]
def a(ts, req, sid, model, inp, out, cr, cw1, **kw):
    d = {"type": "assistant", "timestamp": ts, "requestId": req, "sessionId": sid, "uuid": req + "u",
         "cwd": "/Users/x/projects/harbor/.claude/worktrees/topic", "entrypoint": "claude-vscode", "effort": "high",
         "message": {"model": model, "usage": {"input_tokens": inp, "output_tokens": out, "cache_read_input_tokens": cr,
                     "cache_creation_input_tokens": cw1, "cache_creation": {"ephemeral_1h_input_tokens": cw1, "ephemeral_5m_input_tokens": 0}}}}
    d.update(kw); return json.dumps(d)
L = [
  json.dumps({"type": "ai-title", "sessionId": "sess1", "aiTitle": "Kids wake tuning"}),
  # 2026-09-19 local (UTC 19th 17:00 = 10:00 PDT): one call streamed as three blocks, the last carries the full output
  a("2026-09-19T17:00:00Z", "r1", "sess1", "claude-fable-5-1", 2, 10, 300000, 1000),
  a("2026-09-19T17:00:00Z", "r1", "sess1", "claude-fable-5-1", 2, 10, 300000, 1000),
  a("2026-09-19T17:00:00Z", "r1", "sess1", "claude-fable-5-1", 2, 2000, 300000, 1000),
  a("2026-09-19T18:00:00Z", "r2", "sess1", "claude-opus-5", 0, 1000, 500000, 0, attributionSkill="finish"),
  # 2026-09-20 03:00 UTC = 09-19 20:00 local: same local day
  a("2026-09-20T03:00:00Z", "r3", "sess1", "claude-opus-5", 0, 100, 100000, 0),
  # 2026-09-20 local: not yesterday
  a("2026-09-20T15:00:00Z", "r4", "sess1", "claude-opus-5", 0, 100, 100000, 0),
  a("2026-09-19T17:30:00Z", "r5", "sess1", "claude-mystery-9", 0, 1000, 0, 0),
  json.dumps({"type": "assistant", "timestamp": "2026-09-19T17:31:00Z", "requestId": "r6", "sessionId": "sess1",
              "message": {"model": "<synthetic>", "usage": {"input_tokens": 0, "output_tokens": 0}}}),
  json.dumps({"type": "cost-state", "sessionId": "sess1", "totalCostUSD": 1.0, "modelUsage": {
      "claude-fable-5-1": {"inputTokens": 1000000, "outputTokens": 0, "cacheReadInputTokens": 0, "cacheCreationInputTokens": 0, "costUSD": 10.0}}}),
]
open(f"{T}/cc/-proj/sess1.jsonl", "w").write("\n".join(L) + "\n")
# the archive holds a copy of the same session: nothing may count twice
open(f"{T}/archive/proj/2026-09-19-sess1.jsonl", "w").write("\n".join(L) + "\n")
sub = [a("2026-09-19T17:10:00Z", "r9", "sess1", "claude-opus-5", 0, 50, 10000, 0, agentId="ag1", isSidechain=True)]
open(f"{T}/cc/-proj/sess1/subagents/agent-ag1.jsonl", "w").write("\n".join(sub) + "\n")
json.dump({"agentType": "reviewer"}, open(f"{T}/cc/-proj/sess1/subagents/agent-ag1.meta.json", "w"))
# plan cache, as Claude Code writes it
json.dump({"cachedUsageUtilization": {"fetchedAtMs": 1790000000000, "utilization": {
  "limits": [{"kind": "session", "percent": 11, "resets_at": "x"}, {"kind": "weekly_all", "percent": 64},
             {"kind": "weekly_scoped", "percent": 80, "scope": {"model": {"display_name": "Fable"}}}],
  "extra_usage": {"is_enabled": False, "user_disabled": True, "spend_limit_reached": False},
  "spend": {"used": {"amount_minor": 0, "exponent": 2}},
  "seven_day_breakdown": {"rows": [{"key": "claude_code", "percent": 42}, {"key": "cowork", "percent": 58}]}}}},
  open(f"{T}/claude.json", "w"))
# the app's 15-minute history: weekly at 100 from 18:00 to 19:00 local on 09-19, then extra usage capped
ms = lambda s: int(__import__("datetime").datetime.fromisoformat(s).timestamp() * 1000)
samples = [{"t": ms("2026-09-19T17:45:00-07:00"), "u": {"fh": 40, "sd": 99}},
           {"t": ms("2026-09-19T18:00:00-07:00"), "u": {"fh": 50, "sd": 100}},
           {"t": ms("2026-09-19T19:00:00-07:00"), "u": {"fh": 60, "sd": 100}},
           {"t": ms("2026-09-19T19:15:00-07:00"), "u": {"fh": 60, "sd": 99, "xu": 100}},
           {"t": ms("2026-09-19T19:30:00-07:00"), "u": {"fh": 0, "sd": 0, "xu": 100}}]
json.dump({"version": 2, "samples": samples}, open(f"{T}/app/plan-usage-history.json", "w"))
PY

echo "collect"
"$B/usage-report" collect --days 3 > "$T/collect.out"
F="$T/data/testmac/calls/2026-09-19.csv"
check "$(test -f "$F" && echo yes)" "yes" "a CSV per local day"
py() { python3 -c "import csv,sys; rows=list(csv.DictReader(open('$F'))); $1"; }
# work-account E6: a session hooks/sync.py recorded on the work login gets that account; the rest none
S1=$(py "print(rows[0]['session'])")
echo "{\"session\": \"$S1\", \"account\": \"work\", \"t\": 1}" > "$T/data/testmac/accounts.jsonl"
"$B/usage-report" collect --days 3 > /dev/null
check "$(py "print(sorted(set((r['session'] == '$S1', r['account']) for r in rows)))")" "[(True, 'work')]" "collect: the account column from accounts.jsonl (E6)"
rm "$T/data/testmac/accounts.jsonl"; "$B/usage-report" collect --days 3 > /dev/null
check "$(py "print(sorted(set(r['account'] for r in rows)))")" "['']" "  …and empty where none was recorded"
check "$(py 'print(sum(int(r["calls"]) for r in rows))')" "5" "09-19 has 5 calls: stream de-duplicated, archive copy ignored, synthetic dropped, 20:00 local kept"
check "$(py 'print([r["output"] for r in rows if r["model"]=="claude-fable-5-1"][0])')" "2000" "the streamed call keeps its final output count"
check "$(py 'print([r["title"] for r in rows][0])')" "Kids wake tuning" "title from ai-title"
check "$(py 'print(rows[0]["project"])')" "harbor" "worktree calls file with the main checkout"
check "$(py 'print(sorted({r["agent"] for r in rows}))')" "['main', 'reviewer']" "subagent typed from its meta file"
check "$(py 'print([r["skill"] for r in rows if r["skill"]])')" "['finish']" "skill attribution kept"
check "$(py 'print(rows[0]["host"])')" "testmac" "host is a column"
check "$(py 'print(round(sum(float(r["cost"]) for r in rows if r["model"]=="claude-fable-5-1"),4))')" "0.195" "fable priced: 300k read + 1k 1h-write + 2k out"
python3 - "$B/usage-report" > "$T/f52.txt" <<'PY'
import sys
from importlib.machinery import SourceFileLoader
u = SourceFileLoader("usage_report", sys.argv[1]).load_module()
print(round(u.cost_of("claude-fable-5-2", 0, 2000, 300000, 0, 1000), 4), "claude-fable-5-2" in u.PRICES)
PY
python3 - "$B/usage-report" > "$T/fam.txt" <<'PY'
import sys
from importlib.machinery import SourceFileLoader
u = SourceFileLoader("usage_report", sys.argv[1]).load_module()
p = u.PRICES
print(u.price_of("claude-opus-5-6[1m]") == p["claude-opus-5-6"], u.price_of("claude-opus-9-9") == p["claude-opus-5-6"],
      u.price_of("claude-sonnet-9-9") == p["claude-sonnet-5-6"], u.price_of("claude-mystery-9") == u.DEFAULT_PRICE)
PY
check "$(cat "$T/fam.txt")" "True True True True" "a context suffix changes no price; an unlisted id takes its family's newest row, no family the default"
check "$(cat "$T/f52.txt")" "0.156 True" "fable 5.2 priced at its own row, not the unknown-model fallback: the same calls cost 0.156"
check "$(py 'print(sum(int(r["calls_over_400k"]) for r in rows))')" "1" "context above 400k counted"
check "$(test -f "$T/data/testmac/calls/2026-09-20.csv" && echo yes)" "yes" "today's calls land in today's file"
check "$(python3 -c "import json;d=json.load(open('$T/data/testmac/calibration.json'));print(d['table'],d['claude_code'],d['unknown_models'])")" "10.0 10.0 ['claude-mystery-9']" "calibration prices Claude Code's own tokens; unknown model named"
check "$(py 'print(sorted({r["branch"] for r in rows}))')" "['']" "a session whose calls name no branch: the branch column is empty"

echo "branch — the column trim joins a typed session by (2026-10-27)"
BR="$T/br"; mkdir -p "$BR/cc/-proj/sb/subagents" "$BR/data/testmac/calls"
cat > "$BR/fx.py" <<'PY'
import json, sys
BR = sys.argv[1]
def a(ts, req, sid, branch, **kw):
    d = {"type": "assistant", "timestamp": ts, "requestId": req, "sessionId": sid, "cwd": "/Users/x/projects/harbor",
         "message": {"model": "claude-opus-5-5", "usage": {"input_tokens": 1, "output_tokens": 1}}}
    if branch:
        d["gitBranch"] = branch
    d.update(kw); return json.dumps(d) + "\n"
w = "claude/x/2026-09-19-main-work"
open(f"{BR}/cc/-proj/sb.jsonl", "w").write(a("2026-09-19T17:00:00Z", "b1", "sb", w) + a("2026-09-19T17:01:00Z", "b2", "sb", w)
    + a("2026-09-19T17:02:00Z", "b3", "sb", "main"))
# a worker in its own worktree names its own branch, three times: the main chain's still wins
open(f"{BR}/cc/-proj/sb/subagents/agent-w1.jsonl", "w").write("".join(
    a(f"2026-09-19T17:1{i}:00Z", f"w{i}", "sb", "claude/x/2026-09-19-worker", agentId="w1") for i in range(3)))
open(f"{BR}/cc/-proj/sa.jsonl", "w").write(a("2026-09-19T18:00:00Z", "a1", "sa", "claude/x/2026-09-19-agent-only", agentId="w2"))
open(f"{BR}/cc/-proj/sn.jsonl", "w").write(a("2026-09-19T19:00:00Z", "n1", "sn", None))
PY
python3 "$BR/fx.py" "$BR"
bu() { USAGE_CC="$BR/cc" USAGE_ARCHIVE="$BR/none" USAGE_DATA="$BR/data" "$B/usage-report" "$@"; }
bu collect --days 3 > /dev/null
BF="$BR/data/testmac/calls/2026-09-19.csv"
bpy() { python3 -c "import csv,sys; rows=list(csv.DictReader(open('$BF'))); $1"; }
check "$(bpy 'print(sorted({(r["session"], r["branch"]) for r in rows}))')" \
  "[('sa', 'claude/x/2026-09-19-agent-only'), ('sb', 'claude/x/2026-09-19-main-work'), ('sn', '')]" \
  "collect: the claude/* branch the main chain names most, an agent's only where the main chain names none"
check "$(python3 -c "import csv; print(next(csv.reader(open('$BF')))[-2:])")" "['account', 'branch']" "  appended last: a reader by position keeps its columns"
# an old day file (no branch column) holding a session whose transcript is gone: backfill fills what it can
printf '%s\n' "day,host,source,session,title,project,model,effort,skill,agent,entry,calls,input,output,cache_read,cache_write_5m,cache_write_1h,calls_over_200k,calls_over_400k,cost,first,last,account" \
  "2026-09-19,testmac,claude-code,sb,t,harbor,claude-opus-5-5,high,,main,cli,7,0,0,0,0,0,0,0,42.0000,2026-09-19T17:00:00Z,2026-09-19T17:02:00Z,acct-a" \
  "2026-09-19,testmac,claude-code,gone,t,harbor,claude-opus-5-5,high,,main,cli,3,0,0,0,0,0,0,0,9.0000,2026-09-19T10:00:00Z,2026-09-19T11:00:00Z," > "$BF"
bu branches --days 3 > "$BR/b.out"
check "$(bpy 'print([(r["session"], r["calls"], r["cost"], r["account"], r["branch"]) for r in rows])')" \
  "[('sb', '7', '42.0000', 'acct-a', 'claude/x/2026-09-19-main-work'), ('gone', '3', '9.0000', '', '')]" \
  "branches: an old file gains the column, a known session its branch; every other cell and the pruned session's row stay"
check "$(cat "$BR/b.out")" "branches testmac: 1 row(s) given a branch, 0 session(s) re-split by branch, 0 more rewritten (repriced or gaining calls), in 1 day file(s) since 2026-09-17" "  …and says what it filled"
cp "$BF" "$BR/before.csv"; bu branches --days 3 > /dev/null
check "$(cmp -s "$BF" "$BR/before.csv" && echo same)" "same" "  a second run changes nothing"
check "$(USAGE_DATA="$BR/data" USAGE_NOW=2026-09-20T09:00:00-07:00 "$B/usage-report" line --day 2026-09-19 | grep -c 'Claude')" "1" \
  "  the report still reads the file"
# a row longer than its header: the file is left alone, and the backfill goes on past it
cp "$BF" "$BR/good.csv"; printf '%s\r\n' "$(sed -n 2p "$BF" | tr -d '\r'),extra,extra" >> "$BF"; cp "$BF" "$BR/bad.csv"
bu branches --days 3 > "$BR/b2.out" 2> "$BR/b2.err"
check "$(cmp -s "$BF" "$BR/bad.csv" && echo same; grep -c 'longer than its header' "$BR/b2.err")" "same
1" "branches: a file with a row longer than its header is left as it is, said on stderr, and the run still ends"
cp "$BR/good.csv" "$BF"

echo "branch in the key — a session that lands A and goes on to B the same day files each (trim-usage-key)"
BS="$T/bs"; mkdir -p "$BS/cc/-proj/sab/subagents" "$BS/data/testmac/calls"
cat > "$BS/fx.py" <<'PY'
import json, sys
BS = sys.argv[1]
def a(ts, req, sid, branch, **kw):
    d = {"type": "assistant", "timestamp": ts, "requestId": req, "sessionId": sid, "cwd": "/Users/x/projects/harbor",
         "message": {"model": "claude-opus-5-5", "usage": {"input_tokens": 1, "output_tokens": 1}}}
    if branch:
        d["gitBranch"] = branch
    d.update(kw); return json.dumps(d) + "\n"
A, B = "claude/x/2026-09-19-first", "claude/x/2026-09-19-second"
# main: A twice, a call on main between, then B twice; a worker in its own worktree while A was the branch
open(f"{BS}/cc/-proj/sab.jsonl", "w").write(a("2026-09-19T17:00:00Z", "s1", "sab", A) + a("2026-09-19T17:01:00Z", "s2", "sab", A)
    + a("2026-09-19T17:20:00Z", "s3", "sab", "main") + a("2026-09-19T17:30:00Z", "s4", "sab", B) + a("2026-09-19T17:31:00Z", "s5", "sab", B)
    # a call on main before the first claude/* call files with the first branch named after it
    + a("2026-09-19T16:00:00Z", "s0", "sab", "main"))
open(f"{BS}/cc/-proj/sab/subagents/agent-w9.jsonl", "w").write(a("2026-09-19T17:05:00Z", "w9", "sab", "claude/x/2026-09-19-worker", agentId="w9"))
# the partly pruned session: its transcript holds 1 call, its day file's row 9
open(f"{BS}/cc/-proj/spart.jsonl", "w").write(a("2026-09-19T18:00:00Z", "p1", "spart", B))
PY
python3 "$BS/fx.py" "$BS"
bs() { USAGE_CC="$BS/cc" USAGE_ARCHIVE="$BS/none" USAGE_DATA="$BS/data" "$B/usage-report" "$@"; }
BSF="$BS/data/testmac/calls/2026-09-19.csv"
spy() { python3 -c "import csv,sys; rows=list(csv.DictReader(open('$BSF'))); $1"; }
bs collect --days 3 > /dev/null
check "$(spy 'print(sorted((r["session"], r["agent"], r["branch"].rpartition("-")[2], r["calls"]) for r in rows))')" \
  "[('sab', 'main', 'first', '4'), ('sab', 'main', 'second', '2'), ('sab', 'subagent', 'first', '1'), ('spart', 'main', 'second', '1')]" \
  "collect: a row per branch; a call on main and a worker's call file under the main chain's branch at their time"
# the same day as collect wrote it before the key held the branch: sab on one row under A, its account recorded;
# spart's row counts more calls than its transcript still holds; a pruned session; a Cowork row
printf '%s\n' "day,host,source,session,title,project,model,effort,skill,agent,entry,calls,input,output,cache_read,cache_write_5m,cache_write_1h,calls_over_200k,calls_over_400k,cost,first,last,account,branch" \
  "2026-09-19,testmac,claude-code,sab,t,harbor,claude-opus-5-5,,,main,unrecorded,6,6,6,0,0,0,0,0,0.0001,2026-09-19T16:00:00Z,2026-09-19T17:31:00Z,acct-a,claude/x/2026-09-19-first" \
  "2026-09-19,testmac,claude-code,sab,t,harbor,claude-opus-5-5,,,subagent,unrecorded,1,1,1,0,0,0,0,0,0.0000,2026-09-19T17:05:00Z,2026-09-19T17:05:00Z,acct-a,claude/x/2026-09-19-first" \
  "2026-09-19,testmac,claude-code,spart,t,harbor,claude-opus-5-5,,,main,unrecorded,9,0,0,0,0,0,0,0,3.0000,2026-09-19T10:00:00Z,2026-09-19T18:00:00Z,," \
  "2026-09-19,testmac,claude-code,gone,t,harbor,claude-opus-5-5,,,main,cli,3,0,0,0,0,0,0,0,9.0000,2026-09-19T10:00:00Z,2026-09-19T11:00:00Z,acct-b,claude/x/2026-09-19-gone" \
  "2026-09-19,testmac,cowork-local,cw1,t,Docs,claude-opus-5-5,,,main,cowork,2,0,0,0,0,0,0,0,1.0000,2026-09-19T10:00:00Z,2026-09-19T11:00:00Z,," > "$BSF"
cp "$BSF" "$BS/presplit.csv"
bs branches --days 3 > "$BS/b.out"
check "$(spy 'print(sorted((r["session"], r["agent"], r["branch"].rpartition("-")[2], r["calls"], r["account"]) for r in rows))')" \
  "[('cw1', 'main', '', '2', ''), ('gone', 'main', 'gone', '3', 'acct-b'), ('sab', 'main', 'first', '4', 'acct-a'), ('sab', 'main', 'second', '2', 'acct-a'), ('sab', 'subagent', 'first', '1', 'acct-a'), ('spart', 'main', 'second', '9', '')]" \
  "branches: a session its transcripts still hold whole is re-split by branch, its account kept; a partly pruned one, a pruned one and a Cowork row stay"
check "$(cat "$BS/b.out")" "branches testmac: 1 row(s) given a branch, 1 session(s) re-split by branch, 0 more rewritten (repriced or gaining calls), in 1 day file(s) since 2026-09-17" "  …and says so"
check "$(spy 'print(round(sum(float(r["cost"]) for r in rows), 4))')" "13.0001" "  the day's cost: the re-split session's own, the rest as written"
cp "$BSF" "$BS/before.csv"; cut -d, -f1-23 "$BS/presplit.csv" > "$BS/data/testmac/calls/2026-09-19 2.csv"; bs branches --days 3 > "$BS/b2.out"
check "$(cut -d, -f1-23 "$BS/presplit.csv" | cmp -s - "$BS/data/testmac/calls/2026-09-19 2.csv" && echo same)" "same" "  a Finder duplicate is no day: left as it is (the landing review)"
rm -f "$BS/data/testmac/calls/2026-09-19 2.csv"
check "$(cmp -s "$BSF" "$BS/before.csv" && echo same):$(cat "$BS/b2.out")" "same:branches testmac: 0 row(s) given a branch, 0 session(s) re-split by branch, 0 more rewritten (repriced or gaining calls), in 0 day file(s) since 2026-09-17" "  a second run writes nothing"
check "$(USAGE_DATA="$BS/data" USAGE_NOW=2026-09-20T09:00:00-07:00 "$B/usage-report" line --day 2026-09-19 | grep -c 'Claude')" "1" "  the report still reads the file"
if [ -f "$B/../lib/trimlib.py" ]; then
  check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import trimlib; s = trimlib.usage([sys.argv[2]], "2026-09-01")["sab"]; print(sorted(s["branches"].items()), sorted(s["by"]))' "$B/../lib" "$BSF")" \
    "[('claude/x/2026-09-19-first', 5), ('claude/x/2026-09-19-second', 2)] ['claude/x/2026-09-19-first', 'claude/x/2026-09-19-second']" "  trim's usage() reads the split rows: each branch's calls and its own totals"
fi
bs branches > "$BS/b3.out"
has "$BS/b3.out" "since 2026-09-19" "branches with no --days: from the host's oldest day file"
cp "$BS/presplit.csv" "$BSF"   # the day as it was before the re-split: branches has a rewrite to make under the lock
# a collect that writes a day while branches holds its read: branches reads under the lock, so it never
# writes back the day as it was before the collect (the lock, trim-usage-key)
python3 - "$BS/data/testmac" "$BS/held" <<'PY' &
import fcntl, sys, time, csv
d, flag = sys.argv[1], sys.argv[2]
with open(d + "/.calls.lock", "a") as fh:
    fcntl.flock(fh, fcntl.LOCK_EX)
    open(flag, "w").close()
    time.sleep(2)   # branches starts meanwhile and must wait here
    with open(d + "/calls/2026-09-19.csv", "a", newline="") as f:
        f.write("2026-09-19,testmac,claude-code,late,t,harbor,claude-opus-5-5,,,main,cli,1,0,0,0,0,0,0,0,0.5000,2026-09-19T19:00:00Z,2026-09-19T19:00:00Z,,\n")
PY
LP=$!
for _ in $(seq 50); do [ -e "$BS/held" ] && break; sleep 0.1; done
bs branches --days 3 > /dev/null; late=$(grep -c ',late,' "$BSF"); wait "$LP"
check "$late:$(grep -c ',late,' "$BSF"):$(grep -c ',sab,.*-second' "$BSF")" "1:1:1" "  branches waits on collect's lock, then reads the day as collect left it: the row written meanwhile is there as it returns, and stays"

echo "sample"
"$B/usage-report" sample > /dev/null
check "$(wc -l < "$T/data/testmac/limits.jsonl" | tr -d ' ')" "6" "one cache sample + five app samples"
"$B/usage-report" sample > /dev/null
check "$(wc -l < "$T/data/testmac/limits.jsonl" | tr -d ' ')" "6" "sampling again adds nothing"

echo "render"
"$B/usage-report" render > "$T/r1.out"
R="$RP/2026-09-19.md"
has "$R" "# Claude usage — 2026-09-19" "yesterday by default"
has "$R" "weekly at 100% from 18:00 to 19:00" "the weekly hit, from the app's samples"
has "$R" "extra-usage cap at 100% from 19:15 to 19:30" "the extra-usage cap, too"
has "$R" "5-hour 11%, weekly 64%, weekly Fable 80%; extra usage off (you switched it off)" "plan state from the cache"
has "$R" "Claude Code 42%, Cowork 58%" "surface split"
has "$R" "Kids wake tuning (testmac)" "sessions carry the host"
has "$R" "| reviewer |" "agent table"
has "$R" "| finish |" "skill table"
has "$R" "model not in the table, priced at its family's newest row (Opus 5's with no family): claude-mystery-9" "unknown model surfaced"
has "$R" "+0.0%" "calibration line"
check "$(wc -l < "$RP/latest-line.txt" | tr -d ' ')" "1" "one line"
has "$RP/latest-line.txt" "Hit: extra-usage cap, weekly." "the line names the hits"
has "$RP/latest-line.txt" "weekly Fable 80%" "the line carries the Fable limit"
if [ -f "$B/../lib/trimlib.py" ]; then has "$R" "- **Trim:** no verdict on this Mac yet" "no trim verdict filed: the trim line says so"
else lacks "$R" "**Trim:**" "no plumb trim here (the public twin): no trim line"; fi
cmp -s "$R" "$RP/latest.md" && echo "  ok   latest.md is the same report" || { echo "  FAIL latest.md"; fails=$((fails+1)); }

echo "shares — one project's part of the week (embark 2026-10-24 D10)"
SD="$T/sdata"; mkdir -p "$SD/testmac/calls" "$SD/other/calls"
python3 - "$SD" <<'PY'
import csv, sys
F = ["day", "host", "source", "session", "title", "project", "model", "effort", "skill", "agent", "entry", "calls", "input",
     "output", "cache_read", "cache_write_5m", "cache_write_1h", "calls_over_200k", "calls_over_400k", "cost", "first", "last", "account"]
def put(path, rows):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, F); w.writeheader()
        for day, host, project, cost in rows:
            w.writerow({**{k: 0 for k in F}, "day": day, "host": host, "session": project, "title": project, "project": project,
                        "model": "claude-opus-5-5", "agent": "main", "skill": "", "entry": "cli", "cost": cost, "account": "",
                        "first": f"{day}T10:00:00Z", "last": f"{day}T11:00:00Z"})
put(f"{sys.argv[1]}/testmac/calls/2026-09-19.csv", [("2026-09-19", "testmac", "harbor", 2.0), ("2026-09-19", "testmac", "dock/yard", 1.0)])
put(f"{sys.argv[1]}/other/calls/2026-09-18.csv", [("2026-09-18", "other", "harbor", 4.0), ("2026-09-18", "other", "loft", 1.0)])
put(f"{sys.argv[1]}/testmac/calls/2026-09-01.csv", [("2026-09-01", "testmac", "loft", 100.0)])  # outside the 7 days
PY
printf '{"shares": [{"project": "harbor", "warn": 25}, {"project": "dock/yard", "label": "org/dock"}, {"project": "gone"}]}' > "$T/share.json"
sh_() { USAGE_CONFIG="$T/share.json" USAGE_DATA="$SD" USAGE_PUBLISH= USAGE_LOCAL_REPORTS="$T/sreports" "$B/usage-report" "$@"; }
sh_ render --day 2026-09-19 > /dev/null
has "$T/sreports/2026-09-19.md" '| `harbor` share of the week | 75% of spend |' "the report: a share row per watched project, over every host's last 7 days"
has "$T/sreports/2026-09-19.md" '| `org/dock` share of the week | 12% of spend |' "  under its label"
has "$T/sreports/2026-09-19.md" '| `gone` share of the week | 0% of spend |' "  and a watched project with no spend reads 0%"
out=$(sh_ share --cwd /Users/x/projects/harbor/.claude/worktrees/topic)
check "$(echo "$out" | grep -c '^Share: `harbor` took 75% of the spend from 09-18 to 09-19')" 1 "share: past its mark, a session in a worktree of the project gets one line"
echo "$out" | grep -qF 'beside `org/dock` 12%; `gone` 0% — past its 25% mark'; check $? 0 "  naming the other watched projects and the mark"
echo "$out" | grep -qF 'hosts other, testmac'; check $? 0 "  and the hosts it counted"
check "$(sh_ share --cwd /Users/x/projects/dock/yard)" "" "  a watched project with no mark: nothing"
check "$(sh_ share --cwd /Users/x/projects/loft)" "" "  an unwatched project: nothing"
printf '{"shares": [{"project": "harbor", "warn": 80}]}' > "$T/share80.json"
check "$(USAGE_CONFIG="$T/share80.json" USAGE_DATA="$SD" "$B/usage-report" share --cwd /Users/x/projects/harbor)" "" "  under its mark: nothing"
check "$(USAGE_DATA="$SD" "$B/usage-report" share --cwd /Users/x/projects/harbor)" "" "  no shares in the config: nothing"
printf '{"shares": [{"project": "harbor", "warn": 25}, {"project": "loft"}]}' > "$T/share-c.json"
printf '{"repos": {"loft": {}, "harbor": {}}, "scopes": {"s-hidden": {"repos": ["loft"], "confidential": true}}}' > "$T/share-repos.json"
shc() { CLAUDE_REPOS_JSON="$1" USAGE_CONFIG="$T/share-c.json" USAGE_DATA="$SD" USAGE_PUBLISH= USAGE_LOCAL_REPORTS="$T/sreports-$2" "$B/usage-report" "${@:3}"; }
shc "$T/share-repos.json" c render --day 2026-09-19 > /dev/null
has "$T/sreports-c/2026-09-19.md" '| `harbor` share of the week | 75% of spend |' "a confidential scope's project in shares: the open one keeps its row"
grep -q '`loft` share' "$T/sreports-c/2026-09-19.md"; check $? 1 "  and the confidential one gets none, unnamed"
out=$(shc "$T/share-repos.json" c share --cwd /Users/x/projects/harbor)
echo "$out" | grep -q '^Share: `harbor` took 75%'; check $? 0 "  share's line still fires for the open one"
echo "$out" | grep -q loft; check $? 1 "  and never names the confidential one beside it"
printf '{"repos": ' > "$T/share-torn.json"
shc "$T/share-torn.json" t render --day 2026-09-19 > /dev/null
grep -q 'share of the week' "$T/sreports-t/2026-09-19.md"; check $? 1 "a torn registry: no share row, never one read as 0% from relabelled rows"
check "$(shc "$T/share-torn.json" t share --cwd /Users/x/projects/harbor)" "" "  and no share line"
printf '{"shares": [{"project": "harbor", "warn": 10}, {"project": "loft"}, {"project": "loft-notes"}, {"project": "dock"}, {"project": "harbor", "label": "loft twin"}]}' > "$T/share-c.json"
printf '{"repos": {"harbor": {}}, "scopes": {"s-hidden": {"repos": ["loft*"], "confidential": true}}}' > "$T/share-glob.json"
shc "$T/share-glob.json" g render --day 2026-09-19 > /dev/null
has "$T/sreports-g/2026-09-19.md" '| `harbor` share of the week |' "a glob member the core quotes: the open entry keeps its row"
check "$(grep -cE '`(loft|loft-notes)` share' "$T/sreports-g/2026-09-19.md")" 0 "  the member and a project the glob takes in get none"
shc "$T/share-glob.json" g share --cwd /Users/x/projects/harbor | grep -qE '`loft(-notes)?`'; check $? 1 "  nor a place in share's line"
shc "$T/share-repos.json" l render --day 2026-09-19 > /dev/null
check "$(grep -cE '`(loft-notes|loft twin)` share' "$T/sreports-l/2026-09-19.md")" 0 "a listed member: a project or a label holding its word gets no share row"
printf '{"repos": {"dock/yard": {}, "harbor": {}}, "scopes": {"s-hidden": {"repos": ["dock/yard"], "confidential": true}}}' > "$T/share-dock.json"
shc "$T/share-dock.json" d render --day 2026-09-19 > /dev/null
grep -q '`dock` share' "$T/sreports-d/2026-09-19.md"; check $? 1 "a folder holding a confidential checkout: no share row"
SD3="$T/sdata3"; mkdir -p "$SD3/testmac/calls"
python3 - "$SD3" <<'PY2'
import csv, sys
F = ["day", "host", "source", "session", "title", "project", "model", "effort", "skill", "agent", "entry", "calls", "input",
     "output", "cache_read", "cache_write_5m", "cache_write_1h", "calls_over_200k", "calls_over_400k", "cost", "first", "last", "account"]
with open(f"{sys.argv[1]}/testmac/calls/2026-09-19.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, F); w.writeheader()
    for project, cost in (("harbor", 3.0), ("loft", 1.0)):  # one session, a cd into the confidential checkout
        w.writerow({**{k: 0 for k in F}, "day": "2026-09-19", "host": "testmac", "session": "one", "title": "t", "project": project,
                    "model": "claude-opus-5-5", "agent": "main", "skill": "", "entry": "cli", "cost": cost, "account": "",
                    "first": "2026-09-19T10:00:00Z", "last": "2026-09-19T11:00:00Z"})
PY2
printf '{"shares": [{"project": "harbor"}]}' > "$T/share-r.json"
CLAUDE_REPOS_JSON="$T/share-repos.json" USAGE_CONFIG="$T/share-r.json" USAGE_DATA="$SD3" USAGE_PUBLISH= USAGE_LOCAL_REPORTS="$T/sreports-r" "$B/usage-report" render --day 2026-09-19 > /dev/null
has "$T/sreports-r/2026-09-19.md" '| `harbor` share of the week | 75% of spend |' "a session fenced for its cd into a confidential checkout still counts in the open project's share"
printf '{"shares": [{"project": 5}, {"project": "harbor"}]}' > "$T/share-n.json"
CLAUDE_REPOS_JSON="$T/share-repos.json" USAGE_CONFIG="$T/share-n.json" USAGE_DATA="$SD3" USAGE_PUBLISH= USAGE_LOCAL_REPORTS="$T/sreports-n" "$B/usage-report" render --day 2026-09-19 > /dev/null; rc=$?
check "$rc" 0 "a shares entry whose project is not a string is skipped, the report still written"
for lab in 5 '["x"]' true; do
  printf '{"shares": [{"project": "harbor", "label": %s, "warn": 10}]}' "$lab" > "$T/share-l.json"
  rm -rf "$T/sreports-l"
  CLAUDE_REPOS_JSON="$T/share-repos.json" USAGE_CONFIG="$T/share-l.json" USAGE_DATA="$SD3" USAGE_PUBLISH= USAGE_LOCAL_REPORTS="$T/sreports-l" "$B/usage-report" render --day 2026-09-19 > /dev/null; rc=$?
  check "$rc" 0 "a shares label $lab, not a string: the report still written"
  has "$T/sreports-l/2026-09-19.md" '| `harbor` share of the week | 75% of spend |' "  the entry keeps its row under its project name"
  CLAUDE_REPOS_JSON="$T/share-repos.json" USAGE_CONFIG="$T/share-l.json" USAGE_DATA="$SD3" "$B/usage-report" share --cwd /Users/x/projects/harbor > /dev/null; rc=$?
  check "$rc" 0 "  and share exits 0"
done
for w in '"25%"' '[25]' false NaN -Infinity "1$(printf '%0400d' 0)"; do
  printf '{"shares": [{"project": "harbor", "warn": %s}]}' "$w" > "$T/share-w.json"
  out=$(USAGE_CONFIG="$T/share-w.json" USAGE_DATA="$SD" "$B/usage-report" share --cwd /Users/x/projects/harbor); rc=$?
  check "$rc:$out" "0:" "a shares warn ${w:0:12}, not a finite number: share exits 0 with no line"
done
SD4="$T/sdata4"; mkdir -p "$SD4/testmac/calls"
python3 - "$SD4" <<'PY4'
import csv, sys
F = ["day", "host", "source", "session", "title", "project", "model", "effort", "skill", "agent", "entry", "calls", "input",
     "output", "cache_read", "cache_write_5m", "cache_write_1h", "calls_over_200k", "calls_over_400k", "cost", "first", "last", "account"]
with open(f"{sys.argv[1]}/testmac/calls/2026-09-19.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, F); w.writeheader()
    for project, cost in (("harbor", 1.0), ("harbor/src", 2.0), ("dock", 1.0), ("dock/yard", 2.0), ("harbor2", 2.0)):
        w.writerow({**{k: 0 for k in F}, "day": "2026-09-19", "host": "testmac", "session": project, "title": "t", "project": project,
                    "model": "claude-opus-5-5", "agent": "main", "skill": "", "entry": "cli", "cost": cost, "account": "",
                    "first": "2026-09-19T10:00:00Z", "last": "2026-09-19T11:00:00Z"})
PY4
printf '{"shares": [{"project": "harbor", "warn": 20}, {"project": "dock", "warn": 5}, {"project": "dock/yard"}]}' > "$T/share-s.json"
USAGE_CONFIG="$T/share-s.json" USAGE_DATA="$SD4" USAGE_PUBLISH= USAGE_LOCAL_REPORTS="$T/sreports-s" "$B/usage-report" render --day 2026-09-19 > /dev/null
has "$T/sreports-s/2026-09-19.md" '| `harbor` share of the week | 38% of spend |' "a session in a watched project's subfolder counts in its share (harbor2 does not)"
has "$T/sreports-s/2026-09-19.md" '| `dock` share of the week | 12% of spend |' "  a nested watched project keeps its own rows, the longest match"
has "$T/sreports-s/2026-09-19.md" '| `dock/yard` share of the week | 25% of spend |' "  and its parent never counts them twice"
out=$(USAGE_CONFIG="$T/share-s.json" USAGE_DATA="$SD4" "$B/usage-report" share --cwd /Users/x/projects/harbor/src)
check "$(echo "$out" | grep -c '^Share: `harbor` took 38%')" 1 "share: a session started in a subfolder gets its project's line"
check "$(USAGE_CONFIG="$T/share-s.json" USAGE_DATA="$SD4" "$B/usage-report" share --cwd /Users/x/projects/dock/yard)" "" "  a session in a nested watched project with no mark: no line from its parent's"
printf '{"shares": [{"project": "harbor/", "warn": 20}, {"project": "/"}]}' > "$T/share-t.json"
USAGE_CONFIG="$T/share-t.json" USAGE_DATA="$SD4" USAGE_PUBLISH= USAGE_LOCAL_REPORTS="$T/sreports-t" "$B/usage-report" render --day 2026-09-19 > /dev/null
has "$T/sreports-t/2026-09-19.md" '| `harbor` share of the week | 38% of spend |' "a shares project written with a slash reads as the project, its own rows included"
out=$(USAGE_CONFIG="$T/share-t.json" USAGE_DATA="$SD4" "$B/usage-report" share --cwd /Users/x/projects/harbor)
check "$(echo "$out" | grep -c '^Share: `harbor` took 38%')" 1 "  and a session at its root gets the line"
printf '{"repos": {"harbor": {}, "dock": {}}, "scopes": {"s-q": {"repos": ["harbor/vault*"], "confidential": true}}}' > "$T/share-vault.json"
printf '{"shares": [{"project": "harbor", "warn": 25}]}' > "$T/share-v.json"
CLAUDE_REPOS_JSON="$T/share-vault.json" USAGE_CONFIG="$T/share-v.json" USAGE_DATA="$SD4" USAGE_PUBLISH= USAGE_LOCAL_REPORTS="$T/sreports-v" "$B/usage-report" render --day 2026-09-19 > /dev/null
has "$T/sreports-v/2026-09-19.md" '| `harbor` share of the week | 38% of spend |' "a subfolder that is not confidential still rolls up into its project"
SD5="$T/sdata5"; mkdir -p "$SD5/testmac/calls"
python3 - "$SD5" <<'PY5'
import csv, sys
F = ["day", "host", "source", "session", "title", "project", "model", "effort", "skill", "agent", "entry", "calls", "input",
     "output", "cache_read", "cache_write_5m", "cache_write_1h", "calls_over_200k", "calls_over_400k", "cost", "first", "last", "account"]
with open(f"{sys.argv[1]}/testmac/calls/2026-09-19.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, F); w.writeheader()
    for project, cost in (("harbor", 1.0), ("harbor/vault-x", 3.0), ("dock", 1.0)):
        w.writerow({**{k: 0 for k in F}, "day": "2026-09-19", "host": "testmac", "session": project, "title": "t", "project": project,
                    "model": "claude-opus-5-5", "agent": "main", "skill": "", "entry": "cli", "cost": cost, "account": "",
                    "first": "2026-09-19T10:00:00Z", "last": "2026-09-19T11:00:00Z"})
PY5
CLAUDE_REPOS_JSON="$T/share-vault.json" USAGE_CONFIG="$T/share-v.json" USAGE_DATA="$SD5" USAGE_PUBLISH= USAGE_LOCAL_REPORTS="$T/sreports-v5" "$B/usage-report" render --day 2026-09-19 > /dev/null
has "$T/sreports-v5/2026-09-19.md" '| `harbor` share of the week | 20% of spend |' "a confidential checkout inside an open project, named by a glob only: its spend stays out of the share"
check "$(CLAUDE_REPOS_JSON="$T/share-vault.json" USAGE_CONFIG="$T/share-v.json" USAGE_DATA="$SD5" "$B/usage-report" share --cwd /Users/x/projects/harbor)" "" "  and share's line reads it under the mark"
check "$(CLAUDE_REPOS_JSON="$T/share-vault.json" USAGE_CONFIG="$T/share-v.json" USAGE_DATA="$SD5" "$B/usage-report" share --cwd /Users/x/projects/harbor/vault-x)" "" "  a session in that checkout gets no line of the open project's"
mkdir "$T/gone" && out=$(cd "$T/gone" && rmdir "$T/gone" && USAGE_DATA="$SD" python3 "$B/usage-report" no-such-verb 2>&1)
echo "$out" | grep -q FileNotFoundError; check $? 1 "  run from a removed folder, usage-report still reaches its own argument check"
tc() { printf '{"session_id": "%s", "cwd": "%s"}' "$1" "$2" | CLAUDE_TIER_SEEN="$T/seen" CLAUDE_TIER_SETTINGS="$T/none.json" \
  CLAUDE_TIER_CLAUDE_JSON="$T/none.json" CLAUDE_TIER_APP_HISTORY="$T/none.json" USAGE_CONFIG="$T/share.json" USAGE_DATA="$SD" \
  python3 "$B/../hooks/tier_check.py"; }
out=$(tc s1 /Users/x/projects/harbor/.claude/worktrees/topic)
check "$(echo "$out" | grep -c '^⚙️ Tier check')|$(echo "$out" | grep -c '^Share:')" "1|0" "tier_check: the report, and no share line, past the mark included (the owner, 2026-11-21: no budget warnings)"
check "$(tc s4 /Users/x/projects/harbor/src | grep -c '^Share:')" 0 "  nor in a subfolder of the project"

echo "render — published through bin/publish, to Drive only (2026-10-19)"
for f in 2026-09-19.md latest.md latest-line.txt; do
  cmp -s "$RP/$f" "$T/drive/project_data/$SH/$f" && ! test -e "$T/nas/project_data/$SH/$f" \
    && echo "  ok   $f in Drive at its place under ~/projects, not on the NAS" || { echo "  FAIL $f not published to Drive alone"; fails=$((fails+1)); }
done
has "$T/r1.out" "published project_data/$SH/latest-line.txt → drive" "the log says where it went"
lacks "$T/r1.out" "→ nas" "…and the NAS is not tried"
USAGE_PUBLISH= "$B/usage-report" render --day 2026-09-19 > "$T/r0.out"
lacks "$T/r0.out" "publish" "no scope configured: not published"
USAGE_PUBLISH=everyone "$B/usage-report" render --day 2026-09-19 > "$T/r0.out"
has "$T/r0.out" "not a scope" "a wrong scope is named, not guessed"

echo "render — Drive not there"
mv "$T/drive/project_data" "$T/drive/away"
"$B/usage-report" render > "$T/r2.out" 2>&1; rc=$?
check "$rc" "0" "the run goes on"
has "$T/r2.out" "$SH/latest.md → drive queued:" "the log names what is queued"
check "$(test -e "$T/drive/project_data" && echo yes || echo no)" "no" "the shared drive is not created in its place"
mv "$T/drive/away" "$T/drive/project_data"
"$PUBLISH" --retry > "$T/r2b.out"
has "$T/r2b.out" "retry: 3 delivered" "publish --retry delivers them once Drive is back"

echo "render — a Drive file the job may not rewrite"
chmod 555 "$T/drive/project_data/$SH"
"$B/usage-report" render > "$T/r3.out" 2>&1; rc=$?
check "$rc" "0" "does not crash the run"
has "$T/r3.out" "Drive refused rewriting $SH/latest.md" "…and the log names the file"
chmod 755 "$T/drive/project_data/$SH"
"$PUBLISH" --retry > /dev/null

echo "tick"
rm -f "$T/data/testmac/.rendered-"* "$RP/"*
cat > "$T/notify.sh" <<'SH'
#!/bin/sh
echo "$@" > "$(dirname "$0")/sent.txt"
SH
chmod +x "$T/notify.sh"
printf '{"hosts": {"testmac": {"render": true, "notify": ["%s"]}}}' "$T/notify.sh" > "$T/cfg.json"
USAGE_CONFIG="$T/cfg.json" USAGE_NOW="2026-09-20T06:50:00-07:00" "$B/usage-report" tick > "$T/tick1.out"
check "$(ls "$RP" 2>/dev/null | wc -l | tr -d ' ')" "0" "before 07:05 the tick only samples"
has "$T/tick1.out" "refresh: stub ['refresh']" "every tick first refreshes the hooks' local copies of the Drive-backed files (account refresh, S4)"
printf 'for n in range(1, 8):\n    print(f"refresh: line {n}")\n' > "$T/acct7.py"
USAGE_ACCOUNT="$T/acct7.py" USAGE_CONFIG="$T/cfg.json" USAGE_NOW="2026-09-20T06:50:00-07:00" "$B/usage-report" tick > "$T/tick7.out"
has "$T/tick7.out" "refresh: line 2" "the tick keeps refresh's last 6 lines (tenants, logins, the budgets link and copy; budgets-edges)…"
has "$T/tick7.out" "refresh: line 7" "  …its last line among them"
check "$(grep -cx 'refresh: line 1' "$T/tick7.out")" "0" "  …and drops a seventh"
has "$T/tick1.out" "branches testmac:" "the first tick fills the branch column of the host's past days, once"
check "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["ok"])' "$T/data/testmac/.branches-split")" "True" "  …and marks it done"
has "$T/tick1.out" "branch-sessions backfill testmac:" "the first tick reads the hook's branch-sessions rows back from the host's transcripts, once"
check "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["ok"])' "$T/data/testmac/.branch-sessions-backfilled")" "True" "  …and marks it done"
printf 'import sys\nprint("day-report stub", sys.argv[1:])\n' > "$T/dayrep.py"
USAGE_DAY_REPORT="$T/dayrep.py" USAGE_CONFIG="$T/cfg.json" USAGE_NOW="2026-09-20T07:10:00-07:00" "$B/usage-report" tick > "$T/tick2.out"
has "$T/tick2.out" "day-report stub ['--deploy']" "the daily render calls day-report, deployed, which picks its own zone's day (the issue loop's S5)"
has "$T/tick2.out" "notify: sent" "after 07:05 it renders and sends"
has "$T/tick2.out" "published project_data/$SH/2026-09-19.md → drive" "the log says where the report went"
has "$T/sent.txt" "Claude 09-19:" "the line is what gets sent"
USAGE_DAY_REPORT="$T/dayrep.py" USAGE_CONFIG="$T/cfg.json" USAGE_NOW="2026-09-20T07:25:00-07:00" "$B/usage-report" tick > "$T/tick3.out"
lacks "$T/tick3.out" "notify" "once a day, not every tick"
lacks "$T/tick3.out" "branches" "the backfill runs once per host, not every tick"
lacks "$T/tick3.out" "day-report" "  …and day-report once a day with it"
lacks "$T/tick3.out" "branch-sessions backfill" "  …and so does the branch-sessions backfill"
check "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("version"))' "$T/data/testmac/.branch-sessions-backfilled")" "2" \
  "  …its marker names the rules' version"
python3 -c 'import json,sys; json.dump({"at": "2026-09-20T06:50:00-07:00", "ok": True}, open(sys.argv[1], "w"))' "$T/data/testmac/.branch-sessions-backfilled"
USAGE_DAY_REPORT="$T/dayrep.py" USAGE_CONFIG="$T/cfg.json" USAGE_NOW="2026-09-20T07:40:00-07:00" "$B/usage-report" tick > "$T/tick3b.out"
has "$T/tick3b.out" "branch-sessions backfill testmac:" "a marker of older rules (no version) runs the backfill again, the same day"
USAGE_RENDER=0 USAGE_NOW="2026-09-21T09:00:00-07:00" "$B/usage-report" tick > "$T/tick4.out"
has "$T/tick4.out" "does not render" "a collector-only host never renders"
# no-stacking tick lock (node-sweep-starved): a second tick while one holds .tick.lock skips cleanly
rm -f "$T/tick-locked" "$T/tick-release"
python3 - "$T/data/testmac/.tick.lock" "$T/tick-locked" "$T/tick-release" <<'PY' &
import fcntl, os, sys, time
f = open(sys.argv[1], "a")
fcntl.flock(f, fcntl.LOCK_EX)
open(sys.argv[2], "w").close()
end = time.monotonic() + 30
while not os.path.exists(sys.argv[3]) and time.monotonic() < end:
    time.sleep(0.05)
PY
TLOCK_PID=$!
for _ in $(seq 1 100); do [ -e "$T/tick-locked" ] && break; sleep 0.05; done
USAGE_RENDER=0 USAGE_NOW="2026-09-21T09:15:00-07:00" "$B/usage-report" tick > "$T/tick-skip.out" 2>&1
tlock_rc=$?
: > "$T/tick-release"; wait "$TLOCK_PID" 2>/dev/null
check "$tlock_rc" "0" "a tick meeting a held .tick.lock exits 0"
has "$T/tick-skip.out" "another tick is still running; skipped" "  …skipping immediately without stacking"
lacks "$T/tick-skip.out" "refresh: stub" "  …and running neither refresh nor collect"
# the backfill's marker (trim-usage-key): a run that read no transcript, or raised, is not done; it is
# tried again the next day, not every tick
TK="$T/tk"; mkdir -p "$TK/data/testmac/calls" "$TK/empty"; cp "$BS/before.csv" "$TK/data/testmac/calls/2026-09-19.csv"
tk() { USAGE_CC="$1" USAGE_ARCHIVE="$TK/none" USAGE_DATA="$TK/data" USAGE_RENDER=0 USAGE_NOW="$2" "$B/usage-report" tick > "$TK/t.out" 2>&1; }
tkok() { python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["ok"])' "$TK/data/testmac/.branches-split"; }
tk "$TK/empty" 2026-09-20T09:00:00-07:00
check "$(grep -c 'no transcript call read; tried again tomorrow' "$TK/t.out"):$(tkok)" "1:False" "a backfill that read no transcript: said, and not marked done"
bsok() { python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["ok"])' "$TK/data/testmac/.branch-sessions-backfilled"; }
check "$(grep -c 'branch-sessions backfill: no transcript read; tried again tomorrow' "$TK/t.out"):$(bsok)" "1:False" \
  "a branch-sessions backfill that read no transcript: said, and not marked done"
tk "$BS/cc" 2026-09-20T09:15:00-07:00
lacks "$TK/t.out" "branches" "  not tried again the same day"
lacks "$TK/t.out" "branch-sessions backfill" "  …either backfill"
tk "$BS/cc" 2026-09-21T09:00:00-07:00
check "$(grep -c '^branches testmac:' "$TK/t.out"):$(tkok)" "1:True" "  the next day: run, and marked done"
check "$(grep -c '^branch-sessions backfill testmac:' "$TK/t.out"):$(bsok)" "1:True" "  …the branch-sessions backfill too"
# a day before collect's window, which collect never rewrites, that cannot be read
rm -f "$TK/data/testmac/.branches-split"; cp "$BS/before.csv" "$TK/data/testmac/calls/2026-09-15.csv"; chmod 000 "$TK/data/testmac/calls/2026-09-15.csv"
tk "$BS/cc" 2026-09-22T09:00:00-07:00; rc=$?
check "$rc:$(grep -c 'branches: 2026-09-15.csv cannot be read' "$TK/t.out"):$(grep -c '^branches testmac:' "$TK/t.out"):$(tkok)" "0:1:1:True" \
  "a day file that cannot be read: said and left as it is, the rest re-split, the backfill done (no daily full parse for one bad file)"
chmod 644 "$TK/data/testmac/calls/2026-09-15.csv"
# the backfill's wide read raises: the tick goes on, collect reads its own window, the marker says not done
rm -rf "$TK/data3"; mkdir -p "$TK/data3/testmac/calls"; cp "$BS/before.csv" "$TK/data3/testmac/calls/2026-09-10.csv"
check "$(USAGE_CC="$BS/cc" USAGE_ARCHIVE="$TK/none" USAGE_DATA="$TK/data3" USAGE_RENDER=0 USAGE_NOW=2026-09-20T09:00:00-07:00 python3 -c "
import sys, io, contextlib, json; from importlib.machinery import SourceFileLoader as L
ur = L('ur', sys.argv[1]).load_module(); real = ur.read_claude_code
def rc(c, since):
    if since < '2026-09-17': raise ValueError('a transcript only the wide window reads')
    return real(c, since)
ur.read_claude_code = rc
o = io.StringIO()
with contextlib.redirect_stdout(o):
    ur.cmd_tick(ur.load_config())
print('FAILED reading' in o.getvalue(), 'collect testmac' in o.getvalue(), json.load(open(sys.argv[2]))['ok'])" "$B/usage-report" "$TK/data3/testmac/.branches-split")" "True True False" \
  "the backfill's wide read raises: said, collect still runs, the marker says not done"
# a tick that dies after the wide read (collect raises; launchd or memory alike): already marked tried
# today, so the next tick does not parse every transcript again (the landing review)
rm -rf "$TK/data4"; mkdir -p "$TK/data4/testmac/calls"; cp "$BS/before.csv" "$TK/data4/testmac/calls/2026-09-10.csv"
check "$(USAGE_CC="$BS/cc" USAGE_ARCHIVE="$TK/none" USAGE_DATA="$TK/data4" USAGE_RENDER=0 USAGE_NOW=2026-09-20T09:00:00-07:00 python3 -c "
import sys, io, contextlib, json; from importlib.machinery import SourceFileLoader as L
ur = L('ur', sys.argv[1]).load_module()
def boom(c, days=3, cache=None):
    raise RuntimeError('collect died')
ur.cmd_collect = boom
c = ur.load_config()
try:
    with contextlib.redirect_stdout(io.StringIO()):
        ur.cmd_tick(c)
except RuntimeError:
    pass
print(json.load(open(sys.argv[2]))['ok'], ur.branches_due(c, ur.Path(sys.argv[2])))" "$B/usage-report" "$TK/data4/testmac/.branches-split")" "False None" \
  "a tick that dies after the wide read: marked tried, not due again the same day"
# the first tick on a host that renders parses the transcripts once: the backfill and both collects
rm -rf "$TK/data2"; mkdir -p "$TK/data2/testmac/calls"; cp "$BS/before.csv" "$TK/data2/testmac/calls/2026-09-19.csv"
check "$(USAGE_CC="$BS/cc" USAGE_ARCHIVE="$TK/none" USAGE_DATA="$TK/data2" USAGE_PUBLISH= USAGE_NOW=2026-09-20T07:10:00-07:00 python3 -c "
import sys, io, contextlib; from importlib.machinery import SourceFileLoader as L
ur = L('ur', sys.argv[1]).load_module(); n = []; real = ur.read_claude_code
ur.read_claude_code = lambda c, since: n.append(since) or real(c, since)
with contextlib.redirect_stdout(io.StringIO()):
    ur.cmd_tick(ur.load_config())
print(n)" "$B/usage-report")" "['2026-09-17']" "the first tick parses the transcripts once, from the earlier of the backfill's and collect's first day"

# two failed days in a row post one bulletin line (dream 2026-09-27 P5)
printf '{"hosts": {"testmac": {"render": true, "notify": ["/usr/bin/false"]}}}' > "$T/cfg-fail.json"
export CLAUDE_BULLETIN="$T/bulletin.md"
USAGE_CONFIG="$T/cfg-fail.json" USAGE_NOW="2026-09-21T07:10:00-07:00" "$B/usage-report" tick > /dev/null
check "$(test -f "$T/bulletin.md" && echo yes || echo no)" "no" "one failed day posts nothing"
USAGE_CONFIG="$T/cfg-fail.json" USAGE_NOW="2026-09-22T07:10:00-07:00" "$B/usage-report" tick > /dev/null
check "$(grep -c 'notify FAILED two days running' "$T/bulletin.md" 2>/dev/null)" "1" "the second posts one bulletin line"
unset CLAUDE_BULLETIN

echo "push"
# rsync is a stub on PATH that records its argv, one call a line, keeps what it was given to send in
# $T/sent (the scratch copy is gone once push returns), and fails while $T/rsync-fail exists
PD="$T/pushdata"; mkdir -p "$T/stubbin"
cat > "$T/stubbin/rsync" <<'SH'
#!/bin/sh
printf '%s\n' "$*" >> "$(dirname "$0")/../rsync.txt"
for a; do src=$last; last=$a; done
rm -rf "$(dirname "$0")/../sent"; cp -Rp "$src" "$(dirname "$0")/../sent"   # -p: what a copy's mtime says is the code's
[ -e "$(dirname "$0")/../rsync-fail" ] && { echo "ssh: connect to host refused" >&2; exit 12; }
exit 0
SH
chmod +x "$T/stubbin/rsync"
printf '{"hosts": {"testmac": {"push": ["me@peer:usage/testmac/", "me@other:usage/testmac"]}}}' > "$T/cfg-push.json"
ptick() { USAGE_DATA="$PD" USAGE_RENDER=0 USAGE_CONFIG="$T/cfg-push.json" USAGE_NOW="$1" PATH="$T/stubbin:$PATH" "$B/usage-report" tick > "$T/ptick.out" 2>&1; }
calls() { if [ -f "$T/rsync.txt" ]; then wc -l < "$T/rsync.txt" | tr -d ' '; else echo 0; fi; }
ptick 2026-09-20T09:00:00-07:00
check "$(calls)" "2" "a tick pushes this host's folder to each target"
check "$(sed -n 1p "$T/rsync.txt" | sed 's| /[^ ]*/usage-push-[^/ ]*/testmac/ | <copy>/testmac/ |')" "-a --delete --checksum --timeout=30 -e ssh -o BatchMode=yes -o ConnectTimeout=10 <copy>/testmac/ me@peer:usage/testmac/" \
  "  with pull's flags, --delete (a mirror: a stale copy there goes) and --checksum (a re-fenced day may keep size and mtime), a scratch copy of this host's folder, the target as written"
check "$(ls -d "$(sed -n 1p "$T/rsync.txt" | awk '{print $(NF-1)}')" 2>/dev/null)" "" "  the copy is removed once push returns"
check "$(cd "$T/sent" && find . -type f | grep -cv '^\./calls/[0-9-]*\.csv$'):$(test -f "$T/sent/calls/2026-09-19.csv" && echo day)" "0:day" "  the day CSVs alone: limits, accounts and the marker stay here"
check "$(cmp -s "$T/sent/calls/2026-09-19.csv" "$PD/testmac/calls/2026-09-19.csv" && echo same)" "same" "  with no registry, each day file as written"
check "$(sed -n 2p "$T/rsync.txt" | awk '{print $NF}')" "me@other:usage/testmac/" "  a target without its trailing slash gets one"
has "$T/ptick.out" "push me@peer:usage/testmac/: ok" "  …and says so"
check "$(test -f "$PD/testmac/calls/2026-09-19.csv" && echo yes)" "yes" "  after the tick's collect, so the day's rows go with it"
ptick 2026-09-20T09:30:00-07:00
check "$(calls)" "2" "within the hour: no push"
sleep 1; touch "$PD/testmac/calls/2026-09-19.csv"   # the sleep: a change a second after the push, on any mtime granularity
ptick 2026-09-20T09:15:00-07:00
check "$(calls)" "2" "  even with a changed file"
ptick 2026-09-20T10:05:00-07:00
check "$(calls)" "4" "an hour on, with a change since: pushes again"
ptick 2026-09-20T11:10:00-07:00
check "$(calls)" "6" "an hour on, unchanged CSVs: re-filter and push so fresh session evidence is applied"
echo x >> "$PD/testmac/limits.jsonl"; ptick 2026-09-20T12:12:00-07:00
check "$(calls)" "8" "  the next hour re-filters again; plan samples still stay here"
touch "$T/rsync-fail"; sleep 1; touch "$PD/testmac/calls/2026-09-19.csv"   # a day file changed, so the hour's push is due
ptick 2026-09-20T13:15:00-07:00; rc=$?
check "$rc" "0" "a failed push does not fail the tick"
has "$T/ptick.out" "push me@peer:usage/testmac/: FAILED ssh: connect to host refused" "  it is reported, with rsync's error"
has "$T/ptick.out" "tick testmac:" "  and the tick goes on"
ptick 2026-09-20T13:30:00-07:00
check "$(calls)" "10" "  not retried within the hour"
rm -f "$T/rsync-fail"
ptick 2026-09-20T14:20:00-07:00
check "$(calls)" "12" "  retried the hour after, though nothing changed"
check "$(USAGE_DATA="$PD" USAGE_CONFIG="$T/cfg-push.json" USAGE_NOW=2026-09-20T14:25:00-07:00 PATH="$T/stubbin:$PATH" "$B/usage-report" push > /dev/null; echo $?; calls)" "0
14" "push by hand runs at once, whatever the hour"
sleep 1; printf '{"key": "wharf-runs/build-review-rounds", "new": "2"}\n' >> "$USAGE_LIMIT_LOG"; ptick 2026-09-20T15:30:00-07:00
check "$(calls):$(cat "$T/sent/limit-changes.jsonl" 2>/dev/null)" '16:{"key": "wharf-runs/build-review-rounds", "new": "2"}' \
  "an hour on, a record changed (the dial log): pushes again, and the record goes as limit-changes.jsonl"
rm -f "$USAGE_LIMIT_LOG"
# a target naming another host's folder would overwrite its day files: refused, rsync never runs for it
printf '{"hosts": {"testmac": {"push": ["me@peer:usage/peerhost/"]}}}' > "$T/cfg-cross.json"
rm -f "$T/rsync.txt"
USAGE_DATA="$PD" USAGE_CONFIG="$T/cfg-cross.json" PATH="$T/stubbin:$PATH" "$B/usage-report" push > "$T/pcross.out" 2>&1; rc=$?
check "$rc:$(calls)" "1:0" "a target that is not this host's folder is refused, no rsync"
has "$T/pcross.out" "REFUSED — a target must end in /testmac/" "  …and says why"
# the overlay installed and no registry file: every row would read as open, so nothing is sent
cp -R "$T/config" "$T/oconfig"; : > "$T/oconfig/regatta/overlay"
for k in owner guarded orca-deny; do : > "$T/oconfig/regatta/$k"; done
rm -f "$T/rsync.txt"
REGATTA_CONFIG="$T/oconfig" USAGE_DATA="$PD" USAGE_CONFIG="$T/cfg-push.json" PATH="$T/stubbin:$PATH" "$B/usage-report" push > "$T/pover.out" 2>&1; rc=$?
check "$rc:$(calls)" "1:0" "the overlay installed, no registry file: refused, no rsync"
has "$T/pover.out" "push: REFUSED — no scope registry here though the overlay is installed" "  …and says why"
# no day file to send: a mirror of an empty copy would empty the target, so nothing is sent (the third review)
ED="$T/emptydata"; mkdir -p "$ED/testmac"; echo x > "$ED/testmac/limits.jsonl"
ep() { rm -f "$T/rsync.txt" "$ED/testmac/.pushed"; USAGE_DATA="$ED" USAGE_CONFIG="$T/cfg-push.json" PATH="$T/stubbin:$PATH" "$B/usage-report" push > "$T/pempty.out" 2>&1; }
pushed_ok() { python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["ok"])' "$ED/testmac/.pushed"; }
ep; rc=$?
check "$rc:$(calls):$(pushed_ok)" "1:0:False" "no calls/ folder: refused, no rsync, the marker not ok"
has "$T/pempty.out" "push: REFUSED — no day file to send; the target keeps its copy" "  …and says why"
mkdir -p "$ED/testmac/calls"; printf 'x' > "$ED/testmac/calls/._2026-09-19.csv"
ep; rc=$?
check "$rc:$(calls):$(pushed_ok)" "1:0:False" "an empty calls/ (a dot file only): refused, no rsync"
printf 'day,host\n\377\376\n' > "$ED/testmac/calls/2026-09-18.csv"
ep; rc=$?
check "$rc:$(calls):$(pushed_ok)" "1:0:False" "only a day file that does not parse: refused, no rsync"
has "$T/pempty.out" "push: REFUSED — no day file to send" "  …and says why"
# a host with no push: no rsync, no marker
rm -rf "$PD"; rm -f "$T/rsync.txt"
USAGE_DATA="$PD" USAGE_RENDER=0 USAGE_CONFIG="$T/none.json" USAGE_NOW=2026-09-20T09:00:00-07:00 PATH="$T/stubbin:$PATH" "$B/usage-report" tick > "$T/ptick.out" 2>&1
check "$(calls):$(test -e "$PD/testmac/.pushed" && echo marker || echo none)" "0:none" "a host with no push does nothing"
lacks "$T/ptick.out" "push " "  and says nothing about it"

echo "numbers"
check "$(USAGE_NOW=2026-09-20T09:00:00-07:00 "$B/usage-report" numbers --json | python3 -c 'import json,sys;d=json.load(sys.stdin);print(sorted(d["limit_hits"].items()))')" "[('extra-usage cap', 1), ('weekly', 1)]" "weekly numbers count hits by limit"

echo "numbers — tier mix and WRONG per 100 lines (model routing section 7, S-E)"
# the review gate's log, as bin/review-gate writes it beside the usage data: a line from before S-E,
# a worker-built branch merged twice (the later run counts), two branches without a worker
python3 - "$T/data/review-gate.jsonl" <<'PY'
import json, sys
def rec(ts, branch, added, removed, wrong, agents):
    return {"ts": ts, "repo": "/r/proj", "project": "proj", "branch": branch, "diff": {"added": added, "removed": removed},
            "findings": wrong, "wrong": wrong, "models": {"main": {"claude-opus-5-5": 9}, "agents": agents}}
w = [{"type": "worker", "model": "claude-sonnet-5-5", "agents": 1, "calls": 40}]
r = [{"type": "reviewer-high", "model": "claude-opus-5-5", "agents": 1, "calls": 20}]
L = [{"ts": "2026-10-04T10:00:00-0700", "repo": "/r/proj", "branch": "claude/old", "reviewer": 3},
     rec("2026-10-05T10:00:00-0700", "claude/a", 150, 50, {"S1": 1, "S2": 1, "S3": 0, "S?": 0}, w),
     rec("2026-10-05T11:00:00-0700", "claude/a", 150, 50, {"S1": 0, "S2": 1, "S3": 0, "S?": 0}, w),
     rec("2026-10-05T12:00:00-0700", "claude/b", 300, 100, {"S1": 0, "S2": 1, "S3": 0, "S?": 0}, r),
     rec("2026-10-05T13:00:00-0700", "claude/c", 100, 0, {"S1": 0, "S2": 0, "S3": 0, "S?": 0}, []),
     dict(rec("2026-10-05T13:30:00-0700", "claude/c", 100, 0, {"S1": 3, "S2": 0, "S3": 0, "S?": 0}, []), phase="build"),  # a build round's, later: skipped
     dict(rec("2026-10-05T13:40:00-0700", "claude/c", 100, 0, {"S1": 3, "S2": 0, "S3": 0, "S?": 0}, []), phase="attended"),  # and an attended loop's
     rec("2026-10-05T14:00:00-0700", "claude/d", 0, 0, {"S1": 0, "S2": 2, "S3": 0, "S?": 0}, w),  # skills-only: 0 non-doc lines
     dict(rec("2026-10-05T15:00:00-0700", "claude/e", 50, 0, {"S1": 0, "S2": 1, "S3": 0, "S?": 0}, []), models={"error": "x"})]
open(sys.argv[1], "w").write("\n".join(json.dumps(x) for x in L) + "\n")
PY
USAGE_NOW=2026-09-20T09:00:00-07:00 "$B/usage-report" numbers --json > "$T/n.json"
nj() { python3 -c "import json; d=json.load(open('$T/n.json')); $1"; }
check "$(nj 'print(sorted(t["tier"] for t in d["tier_mix"]["tiers"]))')" "['main · fable-5-1', 'main · mystery-9', 'main · opus-5', 'reviewer']" "tiers: main by model, the reviewer agent as reviewer"
check "$(nj 'print(round(sum(t["share"] for t in d["tier_mix"]["tiers"])))')" "100" "the shares add up"
check "$(nj 'f=d["tier_mix"]["fable_main"]; print(f["usd"] > 0, f["usd"] == f["outside_weekly_usd"])')" "True True" "Fable in main: no weekly skill ran, so all of it is outside"
check "$(nj 'q=d["branch_quality"]; print(q["with_worker"])')" "{'n': 1, 'doc_only': 1, 'changed_lines': 200, 'wrong': 1, 'wrong_per_100': 0.5}" "worker-built: the later run of a branch counts, the pre-S-E line is skipped, a 0-line branch stays out of the rate"
check "$(nj 'q=d["branch_quality"]; print(q["without_worker"])')" "{'n': 2, 'doc_only': 0, 'changed_lines': 500, 'wrong': 1, 'wrong_per_100': 0.2}" "without a worker: pooled over branches, with n; an unreadable-transcripts line and a build round's line join neither"
USAGE_NOW=2026-09-20T09:00:00-07:00 "$B/usage-report" numbers > "$T/n.txt"
has "$T/n.txt" "| main · fable-5-1 |" "the text form prints the tier table"
has "$T/n.txt" "Fable in main sessions:" "…the Fable line"
has "$T/n.txt" "with worker 0.50 (n=1, 1 WRONG in 200 lines); without 0.20 (n=2, 1 WRONG in 500 lines)" "…and WRONG per 100 lines with n"
python3 - "$B/usage-report" > "$T/mix.txt" <<'PY'
import sys
from importlib.machinery import SourceFileLoader
u = SourceFileLoader("usage_report", sys.argv[1]).load_module()
row = lambda sess, agent, model, skill, cost: {"session": sess, "agent": agent, "model": model, "skill": skill, "cost": cost}
m = u.tier_mix([row("s1", "main", "claude-fable-5-1", "sextant", 10), row("s1", "main", "claude-fable-5-1", "", 5),
                row("s2", "main", "claude-fable-5-1", "", 15), row("s2", "worker", "claude-sonnet-5-5", "", 20),
                row("s2", "sr-architect", "claude-fable-5-1", "", 30), row("s3", "general-purpose", "claude-opus-5-5", "", 20)])
print(sorted((t["tier"], t["share"]) for t in m["tiers"]))
print(m["fable_main"])
print(u.tier_of(row("s4", "general-purpose", "claude-opus-5-5", "code-review", 1)))
PY
check "$(sed -n 1p "$T/mix.txt")" "[('architect', 30.0), ('main · fable-5-1', 30.0), ('other agents', 20.0), ('worker', 20.0)]" "sr-architect counts as architect, an unnamed agent as other"
check "$(sed -n 2p "$T/mix.txt")" "{'usd': 30, 'share': 30.0, 'outside_weekly_usd': 15, 'outside_weekly_share': 15.0}" "a weekly skill's whole session is inside the weekly skills"
check "$(sed -n 3p "$T/mix.txt")" "reviewer" "the forked /code-review (general-purpose) counts as reviewer"
has "$RP/2026-09-19.md" "### Tier mix, last 7 days" "the daily report carries the tier mix"

echo "two logins — the app on a spent Max, Claude Code on a Pro backup (2026-09-26)"
mkdir -p "$T/app2" "$T/rp2"
python3 - "$T" <<'PY'
import json, sys, datetime
T = sys.argv[1]
ms = lambda s: int(datetime.datetime.fromisoformat(s).timestamp() * 1000)
def cj(name, uuid, oa, at, session, weekly):
    json.dump({"oauthAccount": dict(accountUuid=uuid, **oa), "cachedUsageUtilization": {"fetchedAtMs": ms(at), "accountUuid": uuid,
      "utilization": {"limits": [{"kind": "session", "percent": session}, {"kind": "weekly_all", "percent": weekly}],
                      "extra_usage": {"is_enabled": False}}}}, open(f"{T}/{name}", "w"))
cj("max.json", "aaaaaaaa-1111", {"organizationType": "claude_max", "organizationRateLimitTier": "default_claude_max_20x"}, "2026-09-26T08:15:00-07:00", 40, 100)
cj("ultra.json", "eeeeeeee-5555", {"organizationType": "claude_max", "organizationRateLimitTier": "default_claude_max_20x", "planDisplayName": "Ultra"}, "2026-09-26T09:05:00-07:00", 0, 12)
cj("pro1.json", "bbbbbbbb-2222", {"organizationType": "claude_pro", "organizationRateLimitTier": "default_claude_ai"}, "2026-09-26T09:00:00-07:00", 0, 31)
cj("pro2.json", "bbbbbbbb-2222", {"organizationType": "claude_pro", "organizationRateLimitTier": "default_claude_ai"}, "2026-09-27T09:00:00-07:00", 0, 33)
# a stale login: the cache still holds the old account while the profile is the new one — no plan claimed
cj("stale.json", "cccccccc-3333", {}, "2026-09-26T09:10:00-07:00", 0, 5)
d = json.load(open(f"{T}/stale.json")); d["oauthAccount"]["accountUuid"] = "dddddddd-4444"; json.dump(d, open(f"{T}/stale.json", "w"))
app = [{"t": ms(f"2026-09-26T{h}-07:00"), "u": {"fh": 3, "sd": 100}} for h in ("08:10:00", "08:25:00", "08:40:00", "09:10:00", "10:00:00")]
app.append({"t": ms("2026-09-27T09:00:00-07:00"), "u": {"fh": 3, "sd": 100}})
json.dump({"version": 2, "samples": app}, open(f"{T}/app2/plan-usage-history.json", "w"))
PY
two() { USAGE_DATA="$T/d2" USAGE_APP="$T/app2" USAGE_LOCAL_REPORTS="$T/rp2" USAGE_PUBLISH= "$@"; }
for f in max pro1 stale; do USAGE_CLAUDE_JSON="$T/$f.json" two "$B/usage-report" sample > /dev/null; done
check "$(python3 -c "import json;r=[json.loads(l) for l in open('$T/d2/testmac/limits.jsonl') if '\"cache\"' in l];print([(x['account'],x['plan']) for x in r])")" \
  "[('aaaaaaaa', 'Max 20x'), ('bbbbbbbb', 'Pro'), ('cccccccc', None)]" "each Claude Code sample names its account and plan; a stale cache claims no plan"
USAGE_CLAUDE_JSON="$T/ultra.json" USAGE_DATA="$T/d2u" USAGE_APP="$T/app2" "$B/usage-report" sample > /dev/null
check "$(python3 -c "import json;print([json.loads(l)['plan'] for l in open('$T/d2u/testmac/limits.jsonl') if '\"cache\"' in l])")" \
  "['Ultra']" "  …a login's planDisplayName wins over its tier, which still reads max_20x on Ultra"
USAGE_CLAUDE_JSON="$T/pro1.json" USAGE_NOW="2026-09-27T07:10:00-07:00" two "$B/usage-report" render > /dev/null
R2="$T/rp2/2026-09-26.md"
has "$R2" "weekly (Max 20x) at 100% from Sat 09-26 08:10 to Sun 09-27 09:00" "the app's run and the Max account's sample are one hit, named for the account"
lacks "$R2" "weekly at 100%" "the Pro percentages no longer break the Max run into pieces"
has "$R2" "**Plan now, cccccccc** (09-26 09:10): 5-hour 0%, weekly 5%" "an account with no plan goes by its id"
has "$R2" "**Plan now, Pro** (09-26 09:00): 5-hour 0%, weekly 31%" "Plan now per account, newest first"
has "$R2" "**Plan now, Max 20x** (09-26 08:15): 5-hour 40%, weekly 100%" "…the Max account too"
lacks "$R2" "Plan now, Claude app" "the app agrees with an account shown: no line of its own"
has "$T/rp2/latest-line.txt" "cccccccc: 5h 0%, weekly 5%; Pro: 5h 0%, weekly 31%; Max 20x: 5h 40%, weekly 100%." "the line carries every login"
USAGE_CLAUDE_JSON="$T/pro2.json" two "$B/usage-report" sample > /dev/null
USAGE_CLAUDE_JSON="$T/pro2.json" USAGE_NOW="2026-09-28T07:10:00-07:00" two "$B/usage-report" render > /dev/null
R3="$T/rp2/2026-09-27.md"
lacks "$R3" "Plan now, Max 20x" "a day-old account is not shown as current"
has "$R3" "**Plan now, Claude app** (09-27 09:00): 5-hour 3%, weekly 100% (the app's own login)." "the app on another login gets its own line"
has "$R3" "**Plan now, Pro** (09-27 09:00): 5-hour 0%, weekly 33%" "…beside the Pro account"

echo "a stale cache beside the app's fresh sample of the same organisation (2026-09-29)"
mkdir -p "$T/app3" "$T/rp3"
python3 - "$T" <<'PY'
import json, sys, datetime
T = sys.argv[1]
ms = lambda s: int(datetime.datetime.fromisoformat(s).timestamp() * 1000)
json.dump({"oauthAccount": {"accountUuid": "eeeeeeee-5555", "organizationUuid": "11111111-aaaa", "organizationType": "claude_max",
                            "organizationRateLimitTier": "default_claude_max_20x"},
           "cachedUsageUtilization": {"fetchedAtMs": ms("2026-09-27T16:00:00-07:00"), "accountUuid": "eeeeeeee-5555",
             "utilization": {"limits": [{"kind": "session", "percent": 0}, {"kind": "weekly_all", "percent": 0}]}}},
          open(f"{T}/stale-max.json", "w"))
app = [{"t": ms("2026-09-29T08:55:00-07:00"), "org": "11111111-aaaa", "u": {"fh": 4, "sd": 22}},
       {"t": ms("2026-09-29T08:50:00-07:00"), "org": "22222222-bbbb", "u": {"fh": 9, "sd": 70}}]
json.dump({"version": 2, "samples": app}, open(f"{T}/app3/plan-usage-history.json", "w"))
PY
three() { USAGE_DATA="$T/d3" USAGE_APP="$T/app3" USAGE_LOCAL_REPORTS="$T/rp3" USAGE_PUBLISH= USAGE_CLAUDE_JSON="$T/stale-max.json" "$@"; }
three "$B/usage-report" sample > /dev/null
check "$(python3 -c "import json;print(sorted({json.loads(l)['org'] for l in open('$T/d3/testmac/limits.jsonl')}))")" \
  "['11111111', '22222222']" "samples record the organisation, an id prefix only"
USAGE_NOW="2026-09-29T09:00:00-07:00" three "$B/usage-report" numbers --json > "$T/n3.json"
check "$(python3 -c "import json;print(json.load(open('$T/n3.json'))['limits_now'])")" \
  "Max 20x: 5-hour 4%, weekly 22% (5 min old)" \
  "plan now: the app's fresher sample of the same organisation stands in for the 41 h old cache, with its age (the app's older sample of another login is not current)"
USAGE_NOW="2026-09-30T07:10:00-07:00" three "$B/usage-report" render > /dev/null
has "$T/rp3/2026-09-29.md" "**Plan now, Max 20x** (09-29 08:55): 5-hour 4%, weekly 22% (the app's sample, fresher than Claude Code's)." "…and the report says whose sample it is"
lacks "$T/rp3/2026-09-29.md" "weekly 0%" "…the stale 0% is not shown as current"
check "$(python3 - "$B" <<'PY'
import sys
from importlib.machinery import SourceFileLoader as L
ur = L("ur", sys.argv[1] + "/usage-report").load_module()
lim = lambda w: {"weekly_all": {"percent": w}, "session": {"percent": 1}}
S = [{"src": "cache", "t": 1000, "host": "h", "account": "aaaaaaaa", "plan": "Max 20x", "org": "11111111", "limits": lim(0)},
     {"src": "cache", "t": 2000, "host": "h", "account": "bbbbbbbb", "plan": "Max 5x", "org": "11111111", "limits": lim(5)},
     {"src": "app", "t": 9000, "host": "h", "org": "11111111", "five_hour": 4, "weekly": 22}]
print(sorted(x["src"] for _, x in ur.plan_now(S)))
PY
)" "['cache', 'cache']" "two logins in one organisation: the app's sample stands in for neither (usage is per login)"

echo "accounts — a second config dir's cache and its exhaustion log (multi-account design E5)"
AD="$T/acct-t"; mkdir -p "$AD"
python3 - "$T" <<'PY'
import datetime as d, json, sys
T = sys.argv[1]
ms = lambda s: int(d.datetime.fromisoformat(s).timestamp() * 1000)
json.dump({"oauthAccount": {"accountUuid": "dddddddd-1", "organizationType": "claude_pro"},
           "cachedUsageUtilization": {"accountUuid": "dddddddd-1", "fetchedAtMs": ms("2026-09-26T11:00:00-07:00"),
                                      "utilization": {"limits": [{"kind": "session", "percent": 20}, {"kind": "weekly_all", "percent": 60}]}}},
          open(f"{T}/acct-t/.claude.json", "w"))
open(f"{T}/acct-t/exhaustion.jsonl", "w").write(json.dumps(
    {"at": ms("2026-09-26T10:30:00-07:00") / 1000, "window": "five_hour", "resets_at": 0, "account": "dddddddd"}) + "\n")
PY
USAGE_ACCOUNT_DIRS="$AD" USAGE_CLAUDE_JSON="$T/pro1.json" two "$B/usage-report" sample > /dev/null
USAGE_ACCOUNT_DIRS="$AD" USAGE_CLAUDE_JSON="$T/pro1.json" two "$B/usage-report" sample > /dev/null
check "$(grep -c '"account": "dddddddd"' "$T/d2/testmac/limits.jsonl")" 2 "the other dir's cache and its exhaustion are sampled, once each"
USAGE_CLAUDE_JSON="$T/pro1.json" USAGE_NOW="2026-09-27T07:10:00-07:00" two "$B/usage-report" render > /dev/null
has "$T/rp2/2026-09-26.md" "5-hour (Pro) at 100% from 10:30 to 10:30" "an exhaustion is a limit episode, named for its login"

echo
echo "forks — what a fork inherited counts once (teleport design E1, 2026-10-02)"
# the fork maker is wharf's and the digest aurora's: a copy without either (the public twin while
# wharf is private) skips the section in one line
if [ -z "$FORK" ] || [ -z "$WD" ]; then echo "  skip: fork_claude_session.py (wharf) or week-digest (aurora) not in this copy"; else
FK="$T/fork"; mkdir -p "$FK/cc/-proj" "$FK/cc/-other"
python3 - "$FK" "$FORK" > "$FK/made.out" 2> "$FK/made.err" <<'PY'
import importlib.util as u, json, sys
from pathlib import Path
FK, fork = Path(sys.argv[1]), sys.argv[2]
spec = u.spec_from_file_location("f", fork); m = u.module_from_spec(spec); spec.loader.exec_module(m)
def a(ts, req, sid, out):
    return json.dumps({"type": "assistant", "timestamp": ts, "requestId": req, "sessionId": sid, "uuid": req + "u",
                       "cwd": "/Users/x/projects/harbor", "message": {"model": "claude-opus-5", "usage": {"input_tokens": 0, "output_tokens": out}}})
src = FK / "cc/-proj/src.jsonl"
src.write_text("\n".join([a("2026-09-19T17:00:00.000Z", "q1", "src", 100), a("2026-09-19T18:00:00.000Z", "q2", "src", 100),
    json.dumps({"type": "bridge-session", "sessionId": "src"}),
    a("2026-09-19T19:00:00.000Z", "q3", "src", 100),
    json.dumps({"type": "cost-state", "sessionId": "src", "startTime": 1790000000000}),   # after the cut: stays behind
    json.dumps({"type": "ai-title", "sessionId": "src", "aiTitle": "t"})]) + "\n")           # a title always goes
# a fork cut after q2, made on another host and carried here: that host counts q1 and q2
m.fork_transcript(src, FK / "cc/-other", "fk", cutoff="2026-09-19T18:00:00.000Z", origin="peer")
f = FK / "cc/-other/fk.jsonl"
with f.open("a") as fh:
    fh.write(a("2026-09-19T20:00:00.000Z", "q4", "fk", 100) + "\n")
src.rename(FK / "src.jsonl.away")   # the source lives on the other host
# an old fork, made before the record existed: the same requestId under a new session id
# — read first and titled as a fork, so the tie goes to its source
(FK / "cc/-proj/old.jsonl").write_text(json.dumps({"type": "ai-title", "sessionId": "oldfork", "aiTitle": "\U0001f500 fork · x"}) + "\n"
                                       + a("2026-09-19T21:00:00.000Z", "q5", "oldfork", 100) + "\n"
                                       + a("2026-09-19T21:00:00.000Z", "q5", "home", 100) + "\n")
recs = [json.loads(l) for l in f.read_text().splitlines()]
ff = [r for r in recs if r["type"] == "forked-from"][0]
try:
    m.fork_transcript(FK / "src.jsonl.away", FK / "x", "bad", cutoff="2026-09-19T18:00:00+00:00")
except ValueError:
    print("refused", file=sys.stderr)
print(" ".join(r["type"] + ":" + r.get("requestId", "-") for r in recs))
print(ff["sessionId"], ff["from"]["sessionId"], ff["from"]["host"], ff["cutoff"], ff["records"])
PY
check "$(sed -n 1p "$FK/made.out")" "assistant:q1 assistant:q2 ai-title:- forked-from:- assistant:q4" \
  "fork_transcript cuts at the first record past the cutoff (titles still go), drops bridge-session, ends with forked-from"
check "$(cat "$FK/made.err")" "refused" "  a cutoff in another ISO spelling is refused, not misordered"
check "$(sed -n 2p "$FK/made.out")" "fk src peer 2026-09-19T18:00:00.000Z 3" "  the record names both ids, the host, the cutoff and the count"
USAGE_CC="$FK/cc" USAGE_ARCHIVE="$FK/none" USAGE_DATA="$FK/data" "$B/usage-report" collect --days 3 > /dev/null
FF="$FK/data/testmac/calls/2026-09-19.csv"
check "$(python3 -c "import csv; print(sum(int(r['calls']) for r in csv.DictReader(open('$FF'))))")" "2" \
  "a fork's inherited calls are skipped, its own call counts, an old fork's copy counts once"
check "$(python3 -c "import csv; print(sorted({r['session'][:8] for r in csv.DictReader(open('$FF'))}))")" "['fk', 'home']" \
  "  each call stays with the session that made it"
mkdir -p "$FK/wd/proj"; cp "$FK/cc/-other/fk.jsonl" "$FK/wd/proj/"
check "$(HOME="$FK/wd-home" python3 - "$WD" "$FK/wd/proj/fk.jsonl" <<'PY'
import importlib.machinery as im, importlib.util as u, json, sys
loader = im.SourceFileLoader("wd", sys.argv[1]); m = u.module_from_spec(u.spec_from_loader("wd", loader)); loader.exec_module(m)
from pathlib import Path
p = Path(sys.argv[2]); lines = p.read_text().splitlines()
def h(ts, text): return json.dumps({"type": "user", "timestamp": ts, "sessionId": "fk", "origin": {"kind": "human"}, "message": {"content": text}})
lines.insert(0, h("2026-09-19T16:59:00.000Z", "inherited")); lines.append(h("2026-09-19T20:01:00.000Z", "mine"))
p.write_text("\n".join(lines) + "\n")
print([t for _, t in m.prompts(p)[2]])
PY
)" "['mine']" "week-digest skips the prompts a fork inherited"
fi

echo
echo "ratio — list to effective, weekly (the owner, 2026-10-04 and 2026-10-05)"
RD="$T/rdata/testmac/calls"; mkdir -p "$RD"
hdr="day,host,source,session,title,project,model,effort,skill,agent,entry,calls,input,output,cache_read,cache_write_5m,cache_write_1h,calls_over_200k,calls_over_400k,cost,first,last"
for d in 2026-09-10:900 2026-09-22:1000 2026-09-27:1000 2026-09-29:1500 2026-10-04:500 2026-10-05:7777; do
  printf '%s\n%s,testmac,cc,s,t,p,m,high,,,,1,0,0,0,0,0,0,0,%s,%sT18:00:00Z,%sT19:00:00Z\n' "$hdr" "${d%%:*}" "${d##*:}" "${d%%:*}" "${d%%:*}" >"$RD/${d%%:*}.csv"
done
rm -f "$COST_RATIO" "$T/kc.txt"
# these cases price the Max 20x era (2026-09-16 on), so they name that plan: the default is Ultra from 2026-11-02
printf '{"plan": {"name": "Max 20x", "since": "2026-09-16"}}' > "$T/rplan.json"
USAGE_CONFIG="$T/rplan.json" USAGE_DATA="$T/rdata" USAGE_NOW="2026-10-05T09:00:00-07:00" "$B/usage-report" ratio > "$T/ratio1.out"
has "$T/ratio1.out" 'ratio: list × 0.0230 — $46.00 a week over an average $2,000 of list spend (2 weeks to 2026-10-04)' "two complete Mon–Sun weeks on the plan; the Pro week and today left out"
# work-account E6: a work-login session on the second Mac is not this plan's week
mkdir -p "$T/rdata/buildbox/calls"
printf '%s,account\n2026-09-29,buildbox,cc,sf,t,p,m,high,,,,1,0,0,0,0,0,0,0,3000,2026-09-29T18:00:00Z,2026-09-29T19:00:00Z,work\n2026-09-29,buildbox,cc,s4,t,p,m,high,,,,1,0,0,0,0,0,0,0,0,2026-09-29T18:00:00Z,2026-09-29T19:00:00Z,main\n' "$hdr" > "$T/rdata/buildbox/calls/2026-09-29.csv"
printf '{"accounts": [{"label": "work", "home": "~/.claude-work"}, {"label": "main", "home": "~/.claude", "primary": true}]}' > "$T/racc.json"
USAGE_CONFIG="$T/rplan.json" ACCOUNT_ORCA_FILE="$T/no-orca.json" ACCOUNTS_FILE="$T/racc.json" USAGE_DATA="$T/rdata" USAGE_NOW="2026-10-05T09:00:00-07:00" "$B/usage-report" ratio > "$T/ratio2.out"
has "$T/ratio2.out" 'ratio: list × 0.0230 — $46.00 a week over an average $2,000 of list spend (2 weeks to 2026-10-04)' "a work row (employer-paid) leaves the ratio as it was"
has "$T/ratio2.out" 'ratio: excluded $3,000 of list spend on other accounts (43% of the weeks' "…and the excluded share is named"
USAGE_CONFIG="$T/rplan.json" ACCOUNT_ORCA_FILE="$T/no-orca.json" ACCOUNTS_FILE="$T/no-registry.json" USAGE_DATA="$T/rdata" USAGE_NOW="2026-10-05T09:00:00-07:00" "$B/usage-report" ratio > "$T/ratio3.out"
check "$(grep -c 'excluded' "$T/ratio3.out")" "0" "an unreadable registry excludes nothing: a label it cannot place counts as the plan's"
rm -rf "$T/rdata/buildbox"
# an account label a node's export blanked (a confidential scope's login there) is not the plan's either
mkdir -p "$T/rdata/node-c/calls"
printf '%s,account\n2026-09-29,node-c,cc,sc,t,p,m,high,,,,1,0,0,0,0,0,0,0,3000,2026-09-29T18:00:00Z,2026-09-29T19:00:00Z,(confidential)\n' "$hdr" > "$T/rdata/node-c/calls/2026-09-29.csv"
USAGE_CONFIG="$T/rplan.json" ACCOUNT_ORCA_FILE="$T/no-orca.json" ACCOUNTS_FILE="$T/no-registry.json" USAGE_DATA="$T/rdata" USAGE_NOW="2026-10-05T09:00:00-07:00" "$B/usage-report" ratio > "$T/ratio4.out"
has "$T/ratio4.out" 'ratio: list × 0.0230 — $46.00 a week over an average $2,000 of list spend (2 weeks to 2026-10-04)' "an exported row whose account is blanked leaves the ratio as it was"
has "$T/ratio4.out" 'ratio: excluded $3,000 of list spend on other accounts' "  …counted as excluded, never the plan's"
rm -rf "$T/rdata/node-c"
check "$([ -e "$COST_RATIO" ] && echo yes || echo no)" "no" "without --write nothing is written"
cat > "$COST_RATIO" <<'EOF'
{"providers": {"other": {"ratio": 0.5}, "anthropic": {"ratio": 1, "week_ending": "2026-09-27"}}}
EOF
printf '{"hosts": {"testmac": {"render": true}}, "plan": {"name": "Max 20x", "since": "2026-09-16"}}' > "$T/rcfg.json"
mkdir -p "$T/rdata/testmac"; touch "$T/rdata/testmac/.collected-2026-10-05" "$T/rdata/testmac/.collected-2026-10-06"
USAGE_CONFIG="$T/rcfg.json" USAGE_DATA="$T/rdata" USAGE_PUBLISH= USAGE_NOW="2026-10-05T07:10:00-07:00" "$B/usage-report" tick > "$T/rtick1.out"
has "$T/rtick1.out" "ratio: commit done" "the first render after a week ends commits the ratio"
# the core resolves COST_RATIO (its default is a link into the vault), so on macOS $T reads /private/var/…
has "$T/kc.txt" "-m Cost ratio: list × 0.0230, week ending 2026-10-04 $(cd "$(dirname "$COST_RATIO")" && pwd -P)/cost-ratio.json" "…through knowledge-commit, with the file's path"
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1]))["providers"]; print(d["anthropic"]["week_ending"], d["other"]["ratio"])' "$COST_RATIO")" "2026-10-04 0.5" "the new week is written; other providers are kept"
has "$RP/2026-10-04.md" "list × 0.0230, week ending 2026-10-04" "the report says which ratio it used"
has "$RP/2026-10-04.md" '$500 ($12 effective)' "…and shows effective beside list"
has "$RP/latest-line.txt" '$500 ($12 effective)' "…and so does the daily line"
USAGE_CONFIG="$T/rcfg.json" USAGE_DATA="$T/rdata" USAGE_PUBLISH= USAGE_NOW="2026-10-06T07:10:00-07:00" "$B/usage-report" tick > "$T/rtick2.out"
lacks "$T/rtick2.out" "ratio:" "once a week, not every render"
# a week's ratio written but never committed (a failed commit, a `ratio --write` by hand): the next render commits it
mkdir -p "$T/rgit"; git -C "$T/rgit" init -q; cp "$COST_RATIO" "$T/rgit/cost-ratio.json"
git -C "$T/rgit" add cost-ratio.json; git -C "$T/rgit" -c user.name=t -c user.email=t@t commit -qm init
echo ' ' >> "$T/rgit/cost-ratio.json"; rm -f "$T/kc.txt"
COST_RATIO="$T/rgit/cost-ratio.json" USAGE_CONFIG="$T/rcfg.json" USAGE_DATA="$T/rdata" USAGE_PUBLISH= USAGE_NOW="2026-10-07T07:10:00-07:00" "$B/usage-report" tick > "$T/rtick3.out"
has "$T/rtick3.out" "ratio: commit done" "an uncommitted ratio is committed at the next render"
has "$T/kc.txt" "week ending 2026-10-04" "…with its own week in the message"
# a ratio file nobody can merge into: the daily report still goes out, and other providers are never dropped
echo '[]' > "$T/list.json"
COST_RATIO="$T/list.json" USAGE_CONFIG="$T/rcfg.json" USAGE_DATA="$T/rdata" USAGE_PUBLISH= USAGE_NOW="2026-10-08T07:10:00-07:00" "$B/usage-report" tick > "$T/rtick4.out"
has "$T/rtick4.out" "ratio: FAILED" "a ratio file of the wrong shape fails the ratio step, loudly"
has "$T/rtick4.out" "render 2026-10-07" "…and the day's report is rendered all the same"
check "$(cat "$T/list.json")" "[]" "…and the file is left as it was"
# the default plan is Ultra from 2026-11-02 (the subscription-bags revision, 2026-11-11): a Max 20x week is not its week
UD="$T/udata/testmac/calls"; mkdir -p "$UD"
for d in 2026-10-27:3000 2026-11-01:2500 2026-11-03:1000 2026-11-10:9999; do
  printf '%s\n%s,testmac,cc,s,t,p,m,high,,,,1,0,0,0,0,0,0,0,%s,%sT18:00:00Z,%sT19:00:00Z\n' "$hdr" "${d%%:*}" "${d##*:}" "${d%%:*}" "${d%%:*}" >"$UD/${d%%:*}.csv"
done
USAGE_DATA="$T/udata" USAGE_NOW="2026-11-11T09:00:00-08:00" "$B/usage-report" ratio --write > "$T/ultra.out"
has "$T/ultra.out" 'ratio: list × 0.0460 — $46.00 a week over an average $1,000 of list spend (1 week to 2026-11-08)' "the default plan is Ultra from 11-02: the Max 20x weeks before it and today left out"
check "$(python3 -c 'import json,sys; e=json.load(open(sys.argv[1]))["providers"]["anthropic"]; print(e["plan"], [w["monday"] for w in e["weeks"]])' "$COST_RATIO")" "Ultra ['2026-11-02']" "…and the entry it writes names Ultra and its one week"


echo "no peers: plumb with the regatta core alone (regatta-modules G13, G15, G25, G35, G36, G37)"
# A scratch checkout holding a copy of the core and of plumb's files, nothing else: tool() finds no
# lighthouse, atlas, keel or wharf there, whatever this Mac has installed. PR is plumb's root (this
# checkout's, or modules/plumb), so the same cases run from the overlay and from the module.
PR="$(cd "$B/.." && pwd)"
core=$(python3 - "$PR" <<'PYC'
import os, sys
lib = os.path.join(sys.argv[1], "lib")
if os.path.isfile(os.path.join(lib, "find_core.py")):
    sys.path.insert(0, lib); import find_core; sys.path.insert(0, find_core.hooks())
else:
    sys.path.insert(0, os.path.join(sys.argv[1], "hooks"))
import common; print(os.path.dirname(os.path.dirname(os.path.realpath(common.__file__))))
PYC
)
fc="$PR/lib/find_core.py"; [ -f "$fc" ] || fc="$core/../plumb/lib/find_core.py"
PL="$T/peerless"; PM="$PL/modules/plumb"
mkdir -p "$PL/.claude-plugin" "$PM/bin" "$PM/hooks" "$PM/lib" "$T/no-plugins"
echo '{"name":"peerless","owner":{"name":"t"},"plugins":[]}' > "$PL/.claude-plugin/marketplace.json"
cp -R "$core" "$PL/modules/regatta"; cp "$fc" "$PR/lib/records_publish.py" "$PM/lib/"
for f in usage-report knowledge-numbers statusline interruptions; do cp "$PR/bin/$f" "$PM/bin/"; done
cp "$PR/hooks/tier_check.py" "$PR/hooks/attention.py" "$PM/hooks/"; cp -R "$PR/bench" "$PM/bench"
peerless() { env REGATTA_HOME="$PL" CLAUDE_CONFIG_DIR="$T/no-plugins" "$@"; }
load() {  # load(file, name, expr): the file as a module, then print expr
  python3 -c "import sys; from importlib.machinery import SourceFileLoader as L; from pathlib import Path
$2 = L('$2', '$1').load_module(); print($3)"
}
check "$(peerless env -u USAGE_CLAUDE_JSON HOME="$T/h" bash -c "$(declare -f load); load '$PM/bin/usage-report' ur 'ur.account_dirs() == [Path.home() / \".claude\"]'")" "True" \
  "G13: no account (lighthouse): ~/.claude alone, quiet"
peerless "$PM/bin/usage-report" render --day 2026-09-19 > "$T/pl-render.out" 2>&1
has "$T/pl-render.out" "publish: lighthouse not installed — local only" "G35: no publish (lighthouse): the report stays local, said"
check "$(peerless env -u USAGE_KNOWLEDGE_COMMIT bash -c "$(declare -f load); load '$PM/bin/usage-report' ur 'ur._knowledge_commit()'")" "None" \
  "G35: no knowledge-commit (atlas): nothing to commit with"
check "$(peerless bash -c "$(declare -f load); load '$PM/bin/usage-report' ur 'ur.commit_ratio({\"knowledge_commit\": None}, {}) or \"\"'" | grep -c '^ratio: written, not committed — atlas (knowledge-commit) not installed')" \
  "1" "  …the ratio is written, not committed, said"
mkdir -p "$T/nw/h"
check "$(peerless bash -c "$(declare -f load); load '$PM/bin/usage-report' ur '[ur.notify_watch({\"data\": Path(\"$T/nw\"), \"host\": \"h\"}, False) for _ in (1, 2)] and Path(\"$T/nw/h/.notify-failed\").read_text()'")" "2" \
  "G15: no bulletin.py (atlas): two failed days count, nothing raises"
check "$(peerless bash -c "$(declare -f load); load '$PM/bin/knowledge-numbers' kn '(kn.KEEL, kn.course_goals(0)[0][\"why\"])'")" "(None, 'not installed (keel)')" \
  "G36: no keel: the course rows say not installed"
check "$(peerless bash -c "$(declare -f load); load '$PM/bin/knowledge-numbers' kn 'kn.common.tool(\"claude-settings\")'")" "None" \
  "G36: no claude-settings (lighthouse) found"
check "$(printf '{"workspace":{"current_dir":"/tmp/da"}}' | peerless env ASK_CACHE_DIR="$T/no-ask" python3 "$PM/bin/statusline")" "da" \
  "G25: no ask cache (helm): the line without asks, quiet"
mkdir -p "$T/slc"
check "$(printf '{"workspace":{"current_dir":"/tmp/da"},"session_id":"s","rate_limits":{"seven_day":{"used_percentage":100,"resets_at":1}}}' \
  | peerless env CLAUDE_CONFIG_DIR="$T/slc" ASK_CACHE_DIR="$T/no-ask" python3 "$PM/bin/statusline"; ls "$T/slc/exhaustion-marks" 2>/dev/null | wc -l | tr -d ' ')" \
  "$(printf 'da · week 100%% · limit!\n0')" "G13: no account: limit! still shows, nothing recorded"
check "$(peerless bash -c "$(declare -f load); load '$PM/hooks/tier_check.py' tc 'tc.account_lines()'")" "[]" \
  "G13: tier_check without account: no account lines"
peerless env BENCH="$T/bench-docs" python3 "$PM/bench/docs/docs.py" > /dev/null 2> "$T/pl-docs.err"; rc=$?
check "$rc|$(cat "$T/pl-docs.err")" "2|docs.py: needs keel (keel), not installed" "G37: a bench whose peer is absent: one line naming the module"
peerless python3 "$PM/bench/sessions/score.py" --help > /dev/null 2> "$T/pl-score.err"; rc=$?
check "$rc|$(cat "$T/pl-score.err")" "2|score.py: needs session_status.py (wharf), not installed" "  …wharf's session_status the same"
check "$(peerless python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import _regatta; print(bool(_regatta.find("jev")))' "$PM/bench")" "True" "  …and jev, the core's, is found in the core alone"

echo "the config dir's defaults: plumb/usage.json and lighthouse/accounts.json (2026-10-22, out of the vault)"
cp -R "$REGATTA_CONFIG" "$T/rc" && rm -f "$T/rc/plumb/usage.json" "$T/rc/lighthouse/accounts.json" && mkdir -p "$T/rc/plumb" "$T/rc/lighthouse"
printf '{"hosts": {}}' > "$T/rc/plumb/usage.json"
printf '{"accounts": [{"label": "seat-a", "home": "~/.seat-a"}, {"label": "own", "home": "~/.claude", "primary": true}]}' > "$T/rc/lighthouse/accounts.json"
check "$(env -u USAGE_CONFIG -u ACCOUNTS_FILE REGATTA_CONFIG="$T/rc" python3 - "$B/usage-report" <<'PY2'
import sys
from importlib.machinery import SourceFileLoader
u = SourceFileLoader("usage_report", sys.argv[1]).load_module()
s = u.secondary_labels()   # account_rows adds the Orca seats of this Mac too: ask about the fixture rows only
print(u.CONFIG.name, u.CONFIG.parent.name, "seat-a" in s, "own" in s)
PY2
)" "usage.json plumb True False" "no USAGE_CONFIG, no ACCOUNTS_FILE: both read from the config dir"

echo "knowledge-numbers: an entry is read from atlas/records first, else the counted checkout (coding-scope S7)"
mkdir -p "$T/krc/atlas" "$T/recs/docs/record" "$T/kcode/docs" "$T/kcode/bin"; printf '%s\n' "$T/recs" > "$T/krc/atlas/records"
: > "$T/recs/docs/record/wharf-on-orca-2026-10-17.md"
kr() { env -u ATLAS_RECORDS -u KNOWLEDGE_NUMBERS_ROOT REGATTA_CONFIG="$T/krc" "$@" bash -c "$(declare -f load); load '$B/knowledge-numbers' kn \"(kn.RECORDS_ROOT, kn.entry_path(Path('$T/kcode'), kn.WHARF_ENTRY))\""; }
check "$(kr)" "(PosixPath('$T/recs'), PosixPath('$T/recs/docs/record/wharf-on-orca-2026-10-17.md'))" "the entry from the key's checkout"
: > "$T/kcode/docs/wharf-on-orca-2026-10-17.md"
check "$(kr)" "(PosixPath('$T/recs'), PosixPath('$T/recs/docs/record/wharf-on-orca-2026-10-17.md'))" "  the key's copy over the counted checkout's (a frozen one until it drops it)"
check "$(kr ATLAS_RECORDS=/x/r)" "(PosixPath('/x/r'), PosixPath('$T/kcode/docs/wharf-on-orca-2026-10-17.md'))" "  ATLAS_RECORDS over the key; the counted checkout's copy where its checkout lacks one"
check "$(env -u ATLAS_RECORDS REGATTA_CONFIG="$T/krc" KNOWLEDGE_NUMBERS_ROOT="$T/kcode" bash -c "$(declare -f load); load '$B/knowledge-numbers' kn 'kn.ROOT'")" "$T/kcode" "  the key never moves the counted checkout (G4 and G5 read its code tree)"
cp -R "$T/krc" "$T/krc4"; mkdir -p "$T/krc4/regatta"; printf '%s\n' "$T/kovl" > "$T/krc4/regatta/overlay"
printf 'o\n' > "$T/krc4/regatta/owner"; printf '%s\n' "$T" | tee "$T/krc4/regatta/log-dir" > "$T/krc4/regatta/projects"; : > "$T/krc4/regatta/guarded"; : > "$T/krc4/regatta/orca-deny"   # an overlay's five, or the core refuses
printf 'lay\n%s\n' "$T/klay" > "$T/krc4/atlas/layer"
check "$(env -u ATLAS_RECORDS -u KNOWLEDGE_NUMBERS_ROOT REGATTA_CONFIG="$T/krc4" bash -c "$(declare -f load); load '$B/knowledge-numbers' kn 'kn.ROOT'" 2>/dev/null)" "$T/klay" "  the counted checkout is the layer's (atlas/layer), never the overlay's (coding-scope S4)"
rm "$T/krc4/atlas/layer"
out=$(env -u ATLAS_RECORDS -u KNOWLEDGE_NUMBERS_ROOT REGATTA_CONFIG="$T/krc4" bash -c "$(declare -f load); load '$B/knowledge-numbers' kn \"[setattr(kn, 'keel_json', lambda *a, **k: {'goals': [dict(id=i, metric='', today='', target='', how='') for i in ('G4', 'G5')]}), [(r['value'], (r['why'] or '')[:14]) for r in kn.wharf_goals(0)]][1]\"" 2>/dev/null)   # assigned first: bash 3.2 brace-expands the `{…}` inside a nested "$(…)" (traps-portable)
check "$out" "[(None, 'no atlas/layer'), (None, 'no atlas/layer')]" "  an overlay without the key: G4 and G5 not measured, never plumb's own folder counted"
printf 'not-a-path\n' > "$T/krc/atlas/records"
check "$(env -u ATLAS_RECORDS REGATTA_CONFIG="$T/krc" bash -c "$(declare -f load); load '$B/knowledge-numbers' kn 'kn.RECORDS_ROOT'")" "None" "  a key that names no path is no records' checkout"

echo "knowledge-numbers: memory unlinked, each repo against its home (knowledge-layers S3)"
KH="$T/kh"; PJ="$KH/projects"; mkdir -p "$PJ/acme-knowledge/memory/app" "$PJ/app" "$PJ/tools" "$KH/vault/memory/app" "$KH/vault/memory/tools"
printf '{"repos": {"acme-knowledge": {}, "app": {}, "tools": {}}, "scopes": {"acme": {"repos": ["acme-knowledge", "app"], "confidential": true}, "o": {"repos": ["tools"]}}}' > "$KH/repos.json"
for r in app tools; do
  s=$(python3 -c "import re,sys;print(re.sub('[^A-Za-z0-9]','-',sys.argv[1]))" "$PJ/$r"); mkdir -p "$KH/login/projects/$s"
  echo '{}' > "$KH/login/projects/$s/t.jsonl"; ln -s "$KH/vault/memory/$r" "$KH/login/projects/$s/memory"
done
mu() { CLAUDE_REPOS_JSON="$KH/repos.json" bash -c "$(declare -f load); load '$B/knowledge-numbers' kn \"(setattr(kn, 'PROJECTS', Path('$PJ')), setattr(kn, 'VAULT', Path('$KH/vault')), kn.memory_unlinked(__import__('time').time(), dirs=[Path('$KH/login')]))[2]\""; }
check "$(mu)" "['app']" "a confidential scope's repo linked into the vault is unlinked; an open one there is linked"
s=$(python3 -c "import re,sys;print(re.sub('[^A-Za-z0-9]','-',sys.argv[1]))" "$PJ/app"); ln -sfn "$PJ/acme-knowledge/memory/app" "$KH/login/projects/$s/memory"
check "$(mu)" "[]" "  linked into its knowledge repo: linked"
printf '{"repos": {"acme-knowledge": {}, "app": {}, "tools": {}}, "scopes": {"acme": {"repos": ["acme-knowledge", "%s"], "confidential": true}, "o": {"repos": ["tools"]}}}' "$PJ/app" > "$KH/repos-abs.json"
check "$(CLAUDE_REPOS_JSON="$KH/repos-abs.json" bash -c "$(declare -f load); load '$B/knowledge-numbers' kn \"(setattr(kn, 'PROJECTS', Path('$PJ')), setattr(kn.common, 'PROJECTS', Path('$PJ')), setattr(kn, 'VAULT', Path('$KH/vault')), kn.memory_unlinked(__import__('time').time(), dirs=[Path('$KH/login')]))[3]\"")" "[]" \
  "  a scope listing its repo by absolute path: linked into the node, as knowledge-home links it (round 1, 2026-11-23)"
printf '{"repos": {"acme-knowledge": {}, "app": {}, "tools": {}}, "scopes": {"acme": {"repos": ["acme-knowledge", "/srv/owner/projects/app"], "confidential": "true"}}}' > "$KH/repos-far.json"
check "$(CLAUDE_REPOS_JSON="$KH/repos-far.json" bash -c "$(declare -f load); load '$B/knowledge-numbers' kn \"(setattr(kn, 'PROJECTS', Path('$PJ')), setattr(kn.common, 'PROJECTS', Path('$PJ')), setattr(kn, 'VAULT', Path('$KH/vault')), kn.memory_unlinked(__import__('time').time(), dirs=[Path('$KH/login')]))[3]\"")" "['app']" \
  "  a scope listing it by another host's path, its flag a string: no home here, so unlinked (landing review 2026-12-22)"
printf '{"repos": {"app": {}' > "$KH/torn.json"
check "$(CLAUDE_REPOS_JSON="$KH/torn.json" bash -c "$(declare -f load); load '$B/knowledge-numbers' kn \"(setattr(kn, 'PROJECTS', Path('$PJ')), setattr(kn, 'VAULT', Path('$KH/vault')), kn.memory_unlinked(__import__('time').time(), dirs=[Path('$KH/login')]))[2]\"" 2> "$T/kn-torn.err")" \
  "['(registry unreadable)']" "  a torn registry: no link judged, the report says why"
has "$T/kn-torn.err" "knowledge-numbers: the registry cannot be read — memory links not judged" "  …and a stderr line says so"

echo "knowledge-numbers: the fence (knowledge-layers S4)"
ln -sfn "$KH/vault/memory/app" "$KH/login/projects/$s/memory"; rm "$KH/login/projects/$(python3 -c "import re,sys;print(re.sub('[^A-Za-z0-9]','-',sys.argv[1]))" "$PJ/tools")/memory"
muf() { KS="${1:-}" CLAUDE_REPOS_JSON="$KH/repos.json" bash -c "$(declare -f load); load '$B/knowledge-numbers' kn \"(setattr(kn, 'PROJECTS', Path('$PJ')), setattr(kn.common, 'PROJECTS', Path('$PJ')), setattr(kn, 'VAULT', Path('$KH/vault')), kn.memory_unlinked(__import__('time').time(), dirs=[Path('$KH/login')], fence=kn.scoped(kn.common.gather_fence(__import__('os').environ['KS'] or None), __import__('os').environ['KS'])))[3]\""; }
check "$(muf)" "['tools', '(confidential)']" "unlinked: the open repo by name, the confidential one counted as (confidential)"
check "$(muf acme)" "['app']" "  --scope of the confidential scope: its own, by name"
check "$(muf o)" "['tools']" "  --scope of the open one: its own; the confidential one not even counted"
check "$(load "$B/knowledge-numbers" kn 'kn.fold_fenced([{"project": "a", "n": 1}], [{"project": "s", "n": 2}, {"project": "t", "n": 3}])')" \
  "[{'project': 'a', 'n': 1}, {'project': '(confidential)', 'n': 5}]" "  the project rows: a confidential scope's summed into one row, its names gone"
CLAUDE_REPOS_JSON="$KH/repos.json" "$B/knowledge-numbers" --scope nope > /dev/null 2> "$T/kn.err"
check "$? $(cat "$T/kn.err")" "2 knowledge-numbers: no scope 'nope' in the registry" "  an unknown scope: exit 2, one line"

echo "numbers: each scope pass's cost (knowledge-layers S5)"
check "$(load "$B/usage-report" u 'u.scope_passes([{"title": "“/aurora dream --scope pub”", "session": "a", "cost": 1.5}, {"title": "“/aurora dream --scope pub”", "session": "a", "cost": 0.5}, {"title": "“/aurora dream --days 7 --scope node”", "session": "b", "cost": 2.0}, {"title": "“/aurora dream”", "session": "c", "cost": 9.0}, {"title": "Kids wake tuning", "session": "d", "cost": 1.0}])')" \
  "{'node': {'sessions': 1, 'usd': 2.0}, 'pub': {'sessions': 1, 'usd': 2.0}}" "by the session's prompt: one per scope, the night's own dream and other sessions left out"
check "$(nj 'print(d["scope_passes"])')" "{}" "  numbers --json carries them (none in the fixture week)"

echo "the fence: a confidential scope's project detail in no report (the confidential stopgap, 2026-10-26)"
# A day's calls as collect writes them, in a data dir of their own: an open session, a confidential
# one (the day's most expensive, with a project skill and agent) and its scope's weekly pass; the
# review gate's line for a confidential branch beside them.
FD="$T/fdata"; FR="$T/fence/reports"; mkdir -p "$FD/testmac/calls"
printf '{"repos": {"lab/vault": {}, "harbor": {}}, "scopes": {"s-hidden": {"repos": ["lab/*"], "confidential": true}, "s-open": {"repos": ["harbor"]}}}\n' > "$T/frepos.json"
printf '{"repos": {"lab/vault": {}}, "scopes": <<<<<<< HEAD\n' > "$T/ftorn.json"
# argv[2], when given, is the scope's checkout slug under the projects folder the case runs with: a row in
# that checkout's scratch folder (trim-cross-host D2), left out where the case runs with another folder.
cat > "$T/fdata.py" <<'PY'
import csv, json, sys
D, SLUG = sys.argv[1], (sys.argv[2:] or [""])[0]
F = ["day", "host", "source", "session", "title", "project", "model", "effort", "skill", "agent", "entry", "calls", "input", "output",
     "cache_read", "cache_write_5m", "cache_write_1h", "calls_over_200k", "calls_over_400k", "cost", "first", "last", "account", "branch"]
def row(session, title, project, skill, agent, cost, branch=""):
    return {"day": "2026-09-19", "host": "testmac", "source": "claude-code", "session": session, "title": title, "project": project,
            "model": "claude-opus-5-5", "effort": "high", "skill": skill, "agent": agent, "entry": "cli", "calls": 10, "input": 0,
            "output": 1000, "cache_read": 100000, "cache_write_5m": 0, "cache_write_1h": 0, "calls_over_200k": 0, "calls_over_400k": 0,
            "cost": cost, "first": "2026-09-19T17:00:00Z", "last": "2026-09-19T18:00:00Z", "account": "", "branch": branch}
with open(f"{D}/testmac/calls/2026-09-19.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=F)
    w.writeheader()
    w.writerow(row("o1", "Open harbor work", "harbor", "finish", "main", 1.0))
    w.writerow(row("v1", "Secret vault tuning", "lab/vault", "vault-deploy", "main", 5.0))
    w.writerow(row("v1", "Secret vault tuning", "lab/vault", "", "vault-agent", 2.0))
    w.writerow(row("v2", "“/aurora dream --scope s-hidden”", "lab/vault", "", "main", 0.5))
    w.writerow(row("v3", "“/aurora dream --scope s-hidden”", "harbor", "", "main", 0.25))  # a pass run from an open repo
    w.writerow(row("g1", "Group folder chat", "lab", "", "main", 0.1))       # the folder that holds the checkout
    w.writerow(row("o2", "Fix the vault deploy", "harbor", "finish", "main", 0.1))  # an open row whose title names the repo
    w.writerow(dict(row("b1", "Open tools work", "tools", "", "vault-helper", 0.1, "claude/x/2026-09-19-vault-notes"), account="vault-seat"))  # its branch, agent and account do
    w.writerow(row("e1", "Elsewhere copy", "/elsewhere/y/vault-copy", "", "main", 0.1))  # open, but its path holds the repo's word
    if SLUG:  # the scope's own scratch folder: no projects/ folder above the slug
        w.writerow(row("p1", "Scratch probe notes", f"/tmpdir/c-501/{SLUG}/abc123/work", "", "main", 0.1))
        # a scope's session whose worker's first call ran after a cd to an open folder: the session's
        # title and branch ride on that row too, so it is fenced with its session (the landing review)
        w.writerow(row("s1", "Contract draft notes", "lab/vault", "", "main", 0.1, "claude/x/2026-09-19-contract"))
        w.writerow(row("s1", "Contract draft notes", "/elsewhere/z", "", "worker", 0.1, "claude/x/2026-09-19-contract"))
json.dump({"ts": "2026-09-19T10:00:00-0700", "repo": "/r/lab/vault", "project": "lab/vault", "branch": "claude/x/2026-09-19-vault-secret-branch",
           "diff": {"added": 10, "removed": 0}, "wrong": {"S1": 1}, "models": {"main": {"claude-opus-5-5": 9}, "agents": []}},
          open(f"{D}/review-gate.jsonl", "w"))
PY
SLUG=$(python3 -c "import re,sys;print(re.sub('[^A-Za-z0-9]','-',sys.argv[1]))" "$T/noproj/lab/vault")
python3 "$T/fdata.py" "$FD" "$SLUG"
fu() { CLAUDE_REPOS_JSON="$1" USAGE_DATA="$FD" USAGE_LOCAL_REPORTS="$FR" USAGE_PUBLISH= USAGE_NOW=2026-09-20T09:00:00-07:00 "$B/usage-report" "${@:2}"; }
SECRETS="Secret vault tuning|lab/vault|vault-deploy|vault-agent|vault-secret-branch|s-hidden|Group folder chat|Fix the vault deploy|Scratch probe notes|Contract draft|2026-09-19-contract"
fu "$T/no-repos.json" render --day 2026-09-19 > /dev/null; cp "$FR/2026-09-19.md" "$T/f-open.md"
check "$(grep -oE "$SECRETS" "$T/f-open.md" | LC_ALL=C sort -u | tr '\n' ' ')" "Contract draft Fix the vault deploy Group folder chat Scratch probe notes Secret vault tuning lab/vault s-hidden vault-agent vault-deploy " "no registry: the fixture's names are in the report (the case can see them)"
# push (trim-cross-host D1): the copy that leaves this host holds none of a confidential scope's rows
printf '{"hosts": {"testmac": {"push": ["me@peer:usage/testmac/"]}}}' > "$T/cfg-fpush.json"
fp() { rm -f "$T/rsync.txt" "$FD/testmac/.pushed"; rm -rf "$T/sent"; CLAUDE_REPOS_JSON="$1" USAGE_DATA="$FD" USAGE_CONFIG="$T/cfg-fpush.json" PATH="$T/stubbin:$PATH" "$B/usage-report" push > "$T/fp.out" 2>&1; }
fp "$T/frepos.json"; rc=$?
check "$rc:$(calls)" "0:1" "push with a confidential scope: sent"
check "$(grep -cE "$SECRETS" "$T/sent/calls/2026-09-19.csv")" "0" "  no confidential project, title, skill or agent in what left"
check "$(python3 -c 'import csv,sys; print(" ".join(r["session"] + "=" + r["title"] for r in csv.DictReader(open(sys.argv[1]))))' "$T/sent/calls/2026-09-19.csv")" \
  "o1=Open harbor work v3=(confidential) o2=(confidential) b1=Open tools work" "  the open rows kept, an open title naming the scope or its repo blanked; the scope's rows, its scratch folder's, its group folder's and an open path holding its word dropped"
check "$(python3 -c 'import csv,sys; r=[x for x in csv.DictReader(open(sys.argv[1])) if x["session"]=="b1"][0]; print(repr(r["branch"]), r["agent"], repr(r["account"]))' "$T/sent/calls/2026-09-19.csv")" \
  "'' (confidential) ''" "  an open row's branch, agent and account label holding the repo's word, hyphen-bounded: blanked"
check "$(grep -cE "vault|Scratch probe|Elsewhere" "$T/sent/calls/2026-09-19.csv")" "0" "  the scope's word nowhere in what left, as a substring"
check "$(grep -c '/elsewhere/z' "$T/sent/calls/2026-09-19.csv")" "0" "  a scope's session's row in an open folder: dropped with its session"
check "$(head -1 "$T/sent/calls/2026-09-19.csv")" "$(head -1 "$FD/testmac/calls/2026-09-19.csv")" "  the header as written"
check "$(grep -c 'Secret vault tuning' "$FD/testmac/calls/2026-09-19.csv")" "2" "  the host's own file keeps every row"
has "$T/fp.out" "push me@peer:usage/testmac/: ok (8 confidential rows kept here)" "  the log counts what stayed, naming none"
printf '\0\0\260junk' > "$FD/testmac/calls/._2026-09-19.csv"; printf 'day,host\n\377\376\n' > "$FD/testmac/calls/2026-09-18.csv"
fp "$T/frepos.json"; rc=$?
check "$rc:$(cd "$T/sent/calls" && ls -A | tr '\n' ' ')" "0:2026-09-19.csv " "a dot file and a day file that is not UTF-8: neither sent, the push goes on"
has "$T/fp.out" "push: 1 day file(s) did not parse and stay here: 2026-09-18.csv" "  the unparsed one named"
check "$(grep -o -- '--exclude [^ ]*' "$T/rsync.txt")" "--exclude /calls/2026-09-18.csv" "  and excluded, anchored, so --delete keeps the target's last good copy"
rm -f "$FD/testmac/calls/._2026-09-19.csv" "$FD/testmac/calls/2026-09-18.csv"
# rsync reads a backslash literally in a pattern with no wildcard: escaped only in a name holding one
printf 'day,host\n\377\376\n' > "$FD/testmac/calls/2026-09-19 a\b.csv"; printf 'day,host\n\377\376\n' > "$FD/testmac/calls/2026-09-19 w*[1].csv"
fp "$T/frepos.json"
check "$(grep -o -- '--exclude /calls/2026-09-19 [^ ]*' "$T/rsync.txt" | LC_ALL=C sort | tr '\n' '|')" '--exclude /calls/2026-09-19 a\b.csv|--exclude /calls/2026-09-19 w\*\[1].csv|' \
  "  an unparsed name with a backslash and no wildcard excluded as written; one with a wildcard escaped"
rm -f "$FD/testmac/calls/2026-09-19 "*
# a target a push reached before keeps the days older than this host's oldest (a source that lost its
# past never empties the target's); a first push mirrors it whole
fp "$T/frepos.json"
check "$(grep -c -- '--exclude /calls/[^ ]*\]\*\.csv' "$T/rsync.txt")" "0" "a first push to a target: mirrored whole, no older day kept"
rm -f "$T/rsync.txt"; CLAUDE_REPOS_JSON="$T/frepos.json" USAGE_DATA="$FD" USAGE_CONFIG="$T/cfg-fpush.json" PATH="$T/stubbin:$PATH" "$B/usage-report" push > "$T/fp.out" 2>&1
check "$(grep -o -- '--exclude /calls/[^ ]*\]\*\.csv' "$T/rsync.txt" | tr '\n' ' ')" \
  "--exclude /calls/[0-1]*.csv --exclude /calls/20[0-1]*.csv --exclude /calls/202[0-5]*.csv --exclude /calls/2026-0[0-8]*.csv --exclude /calls/2026-09-[0-0]*.csv --exclude /calls/2026-09-1[0-8]*.csv " \
  "  the next push to it: every day before this host's oldest (09-19) excluded, so --delete keeps it there"
# the fence changes (another registry): the targets are forgotten, so the next push mirrors whole and the
# kept days, which it can no longer re-fence, go; the push after that keeps them again
xp() { rm -f "$T/rsync.txt"; CLAUDE_REPOS_JSON="$1" USAGE_DATA="$FD" USAGE_CONFIG="$T/cfg-fpush.json" PATH="$T/stubbin:$PATH" "$B/usage-report" push > "$T/fp.out" 2>&1; grep -o -- '--exclude /calls/[^ ]*\]\*\.csv' "$T/rsync.txt" | wc -l | tr -d ' '; }
printf '{"repos": {"lab/vault": {}, "lab/other": {}, "harbor": {}}, "scopes": {"s-hidden": {"repos": ["lab/*"], "confidential": true}, "s-open": {"repos": ["harbor"]}}}\n' > "$T/frepos2.json"
check "$(xp "$T/frepos2.json"):$(xp "$T/frepos2.json"):$(grep -c 'frepos\|vault\|hidden' "$FD/testmac/.pushed")" "0:6:0" \
  "  a fence that changed since: mirrored whole once, then the older days kept again; the marker holds a digest, no name"
# one torn read keeps the marker's targets: the next good push still keeps the older days (the landing review)
rm -f "$T/rsync.txt"; CLAUDE_REPOS_JSON="$T/ftorn.json" USAGE_DATA="$FD" USAGE_CONFIG="$T/cfg-fpush.json" PATH="$T/stubbin:$PATH" "$B/usage-report" push > /dev/null 2>&1
check "$(xp "$T/frepos2.json")" "6" "  a torn registry between two pushes: the targets kept, the next push keeps the older days"
fp "$T/ftorn.json"; rc=$?
check "$rc:$(calls):$(test -d "$T/sent" && echo sent || echo none)" "1:0:none" "a torn registry: nothing sent, the push fails"
has "$T/fp.out" "push: REFUSED — the scope registry cannot be read" "  …and says why"
echo "push and pull: each host's loop, gate and dial records (overhead-roi S2), fenced as the calls are"
# the day CSVs of the fence's cases (sessions v1 and s1 are the scope's), with each record beside them: per file one
# open line that goes and the lines a confidential scope may be read from, which stay
RD="$T/rdata"; mkdir -p "$RD/testmac/calls"; cp "$FD/testmac/calls/2026-09-19.csv" "$RD/testmac/calls/"
NP="$T/noproj"; RL="$T/rlimits.jsonl"
cat > "$T/rdata.py" <<'PY'
import json, sys
RD, NP, RL = sys.argv[1:4]
def w(f, rows):
    with open(f, "w") as fh:
        for r in rows:
            fh.write((r if isinstance(r, str) else json.dumps(r)) + "\n")
w(f"{RD}/build-review.jsonl", [
    {"branch": "claude/x/2026-09-19-open-loop", "session": "o1", "repo": f"{NP}/harbor", "project": "harbor",
     "worktree": f"{NP}/harbor/.claude/worktrees/open-loop", "rounds": [{"round": 1, "found": 0}], "ended": 1},
    # a member of the scope's glob the registry does not list, by its path alone: no fence word in it
    {"branch": "claude/x/2026-09-19-other-loop", "session": "q1", "repo": f"{NP}/lab/other", "project": "other",
     "worktree": f"{NP}/lab/other/.claude/worktrees/other-loop", "rounds": [], "ended": 1},
    # an open repo's loop in a session the calls fence (s1 ran in the scope's checkout)
    {"branch": "claude/x/2026-09-19-hot-loop", "session": "s1", "repo": f"{NP}/harbor", "project": "harbor", "rounds": [], "ended": 1},
    # an open repo's loop whose finding names the scope's repo
    {"branch": "claude/x/2026-09-19-word-loop", "session": "o2", "repo": f"{NP}/harbor", "project": "harbor",
     "rounds": [{"round": 1, "findings": ["x.py:1 - [S2] the vault deploy reads a stale key"]}], "ended": 1},
    {"branch": "claude/x/2026-09-19-nowhere", "rounds": [], "ended": 1},   # no path, no project: unknown
    "not json",
    # a divergence line names its project alone: judged by it, an open one goes, the scope's stays
    {"kind": "diverge", "session": "o1", "project": "harbor", "branch": "claude/x/2026-09-19-div-open", "round": 2},
    {"kind": "diverge", "session": "q1", "project": "vault", "branch": "claude/x/2026-09-19-div-hidden", "round": 2},
    # a session the day files do not hold yet (it started after the day's collect): unknown while a scope is confidential
    {"branch": "claude/x/2026-09-19-late-loop", "session": "v9", "repo": f"{NP}/harbor", "project": "harbor", "rounds": [], "ended": 1},
])
w(f"{RD}/review-gate.jsonl", [
    {"ts": "2026-09-19T10:00:00-0700", "repo": f"{NP}/harbor/.claude/worktrees/open-loop", "project": "harbor",
     "branch": "claude/x/2026-09-19-open-loop", "phase": "build", "pairs": []},
    {"ts": "2026-09-19T11:00:00-0700", "repo": f"{NP}/harbor", "project": "harbor", "branch": "claude/x/2026-09-19-pair",
     "pairs": [{"a": "the s-hidden pass leaks", "b": "fine"}]},
])
w(RL, [
    {"at": "2026-09-19T10:00:00-07:00", "host": "testmac", "key": "wharf-runs/build-review-rounds", "old": "3", "new": "2",
     "why": "align: the cap of 2", "session": "o1"},
    {"at": "2026-09-19T11:00:00-07:00", "host": "testmac", "key": "wharf-runs/run-cap", "old": "3", "new": "1",
     "why": "lab/vault's deploy needs the host", "session": "o3"},
    {"at": "2026-09-19T12:00:00-07:00", "host": "testmac", "key": "wharf-runs/run-cap", "old": "1", "new": "3",
     "why": "back", "session": "v1"},
    {"at": "2026-09-19T13:00:00-07:00", "host": "testmac", "key": "wharf-runs/run-cap", "why": "busy tonight", "session": "v9"},
    # a repository's limit: judged by the registry entry whose github is its repository
    {"at": "2026-09-19T14:00:00-07:00", "host": "repository-openorg/harbor", "repository": "openorg/harbor",
     "key": "wharf/check-timeout", "why": "slow suite", "session": "o1"},
    {"at": "2026-09-19T14:10:00-07:00", "host": "repository-northwind/portal", "repository": "northwind/portal",
     "key": "wharf/check-timeout", "why": "slow suite", "session": "q1"},
    {"at": "2026-09-19T14:20:00-07:00", "host": "repository-stranger/x", "repository": "stranger/x",
     "key": "wharf/check-timeout", "why": "slow suite", "session": "o1"},
    {"at": "2026-09-19T15:00:00-07:00", "key": "k", "session": ["x"]},   # another shape: dropped, never a crash
])
PY
python3 "$T/rdata.py" "$RD" "$NP" "$RL"
# the fence's registry with each repo's GitHub name, which a repository's dial change carries
printf '{"repos": {"lab/vault": {"github": "northwind/portal"}, "harbor": {"github": "OpenOrg/harbor"}}, "scopes": {"s-hidden": {"repos": ["lab/*"], "confidential": true}, "s-open": {"repos": ["harbor"]}}}\n' > "$T/frepos-gh.json"
rpush() { rm -f "$T/rsync.txt" "$RD/testmac/.pushed"; rm -rf "$T/sent"; CLAUDE_REPOS_JSON="$1" USAGE_LIMIT_LOG="$RL" USAGE_DATA="$RD" USAGE_CONFIG="$T/cfg-fpush.json" PATH="$T/stubbin:$PATH" "$B/usage-report" push > "$T/rpush.out" 2>&1; }
rpush "$T/no-repos.json"; rc=$?
check "$rc:$(cd "$T/sent" && ls -A | LC_ALL=C sort | tr '\n' ' ')" "0:build-review.jsonl calls limit-changes.jsonl review-gate.jsonl " \
  "no registry: the three records go beside calls/, the dial log as limit-changes.jsonl (limits.jsonl there is the plan samples)"
check "$(cat "$T/sent/build-review.jsonl" "$T/sent/review-gate.jsonl" "$T/sent/limit-changes.jsonl" | wc -l | tr -d ' ')" "17" \
  "  every line that parses, as written (one that does not, or whose session is not a string, stays here)"
check "$(grep -vF '["x"]' "$RL" | cmp -s - "$T/sent/limit-changes.jsonl" && echo same)" "same" "  the dial log's lines byte for byte"
rpush "$T/frepos-gh.json"; rc=$?
check "$rc:$(python3 -c 'import json,sys; print(" ".join(json.loads(l).get("repository") or json.loads(l).get("branch") or json.loads(l).get("key") for f in sys.argv[1:] for l in open(f)))' "$T/sent/build-review.jsonl" "$T/sent/review-gate.jsonl" "$T/sent/limit-changes.jsonl")" \
  "0:claude/x/2026-09-19-open-loop claude/x/2026-09-19-div-open claude/x/2026-09-19-open-loop wharf-runs/build-review-rounds openorg/harbor" \
  "a confidential scope: the open loop, its gate line, an open project's divergence and the open dial changes go; the scope's glob member by path, a session the calls fence, a line naming its repo or scope (a finding, a pair, a why), the scope's divergence by its project, one with no path or project and one that does not parse stay here"
check "$(cat "$T/sent/"*.jsonl | grep -cE "$SECRETS|lab/other|other-loop|hot-loop|word-loop|nowhere|s-hidden|div-hidden")" "0" "  no confidential name in any record that left"
check "$(cat "$T/sent/"*.jsonl | grep -cE 'late-loop|busy tonight|northwind|stranger')" "0" \
  "  a session the day files do not hold yet (its loop and its dial change), a repository the scope's entry names and one no entry names: kept here"
check "$(wc -l < "$RD/build-review.jsonl" | tr -d ' '):$(wc -l < "$RL" | tr -d ' ')" "9:8" "  this host's own records keep every line"
check "$(grep -o 'push me@peer:usage/testmac/: ok.*' "$T/rpush.out")" "push me@peer:usage/testmac/: ok (8 confidential rows kept here) (14 record lines kept here)" "  the log counts the lines that stayed, naming none"
check "$(python3 -c 'import os,sys; print(int(os.stat(sys.argv[1]).st_mtime) == int(os.stat(sys.argv[2]).st_mtime))' "$RD/build-review.jsonl" "$T/sent/build-review.jsonl")" "True" "  each copy keeps its source's mtime"
rpush "$T/ftorn.json"; rc=$?
check "$rc:$(calls):$(test -d "$T/sent" && echo sent || echo none)" "1:0:none" "a torn registry: no record sent either, the push fails"
has "$T/rpush.out" "push: REFUSED — the scope registry cannot be read" "  …and says why"
# an umbrella open scope ("*") listed before the confidential one: scope_of_repo's first match would read lab/other as
# s-all (open), and so would a cross-host builder path, an unlisted bare-project divergence or a project dial row
cat > "$T/rumb.py" <<'PY'
import json, os, sys
RD, NP, RL = sys.argv[1:4]
xh = os.path.join(os.sep, "home", "acct-b", "projects", "lab", "other")
with open(f"{RD}/build-review.jsonl", "a") as fh:
    fh.write(json.dumps({"branch": "claude/x/2026-09-19-xhost-loop", "session": "q1", "repo": xh, "project": "other", "rounds": [], "ended": 1}) + "\n")
    fh.write(json.dumps({"kind": "diverge", "session": "q1", "project": "other", "branch": "claude/x/2026-09-19-div-other", "round": 2}) + "\n")
with open(RL, "a") as fh:
    fh.write(json.dumps({"at": "2026-09-19T16:00:00-07:00", "host": "testmac", "key": "wharf-runs/build-review-rounds",
                         "word": "lab/other", "line": "lab/other:1", "why": "tighten", "session": "q1"}) + "\n")
    fh.write(json.dumps({"at": "2026-09-19T16:05:00-07:00", "host": "testmac", "key": "plumb/project-rounds",
                         "word": "other", "line": "other:1", "why": "tighten", "session": "q1"}) + "\n")
    fh.write(json.dumps({"at": "2026-09-19T16:10:00-07:00", "host": "repository-shared/portal", "repository": "shared/portal",
                         "key": "wharf/check-timeout", "why": "slow", "session": "q1"}) + "\n")
PY
python3 "$T/rumb.py" "$RD" "$NP" "$RL"
printf '{"repos": {"lab/vault": {"github": "shared/portal"}, "harbor-mirror": {"github": "shared/portal"}, "harbor": {"github": "OpenOrg/harbor"}}, "scopes": {"s-all": {"repos": ["*"]}, "s-hidden": {"repos": ["lab/*"], "confidential": true}}}\n' > "$T/frepos-umb.json"
rpush "$T/frepos-umb.json"; rc=$?
check "$rc:$(cat "$T/sent/"*.jsonl | grep -cE "$SECRETS|lab/other|other-loop|xhost-loop|div-other|shared/portal|project-rounds")" "0:0" \
  "an umbrella scope before the confidential one: unlisted glob members (here, cross-host, bare diverge, project dial) and a shared GitHub slug stay here"
check "$(python3 -c 'import json,sys; print(" ".join(json.loads(l).get("repository") or json.loads(l).get("branch") or json.loads(l).get("key") for f in sys.argv[1:] for l in open(f)))' "$T/sent/build-review.jsonl" "$T/sent/review-gate.jsonl" "$T/sent/limit-changes.jsonl")" \
  "claude/x/2026-09-19-open-loop claude/x/2026-09-19-div-open claude/x/2026-09-19-open-loop wharf-runs/build-review-rounds openorg/harbor" \
  "  and the open rows still go"
# round-1 review edges: paths outside PROJECTS, login/node/yard dials, vendor & Codex sessions, pruned CSV days, NUL & surrogates
ED="$T/edata"; mkdir -p "$ED/testmac/calls" "$T/codex/sessions" "$T/econfig/regatta" "$T/econfig/wharf-runs/nodes/box1"
cp "$T/config/regatta/projects" "$T/econfig/regatta/projects"
cp "$FD/testmac/calls/2026-09-19.csv" "$ED/testmac/calls/2026-09-19.csv"
sed 's/2026-09-19/2026-09-10/g; s/,o1,/,claude-sep-1,/g; s/,v1,/,claude-sep-sec,/g' "$FD/testmac/calls/2026-09-19.csv" > "$ED/testmac/calls/2026-09-10.csv"
printf 's-hidden\n' > "$T/econfig/wharf-runs/nodes/box1/scope"
printf 'box1-ssh\n' > "$T/econfig/wharf-runs/nodes/box1/ssh"
EL="$T/elimits.jsonl"
cat > "$T/edata.py" <<'PY'
import json, sys
ED, NP, EL, CX = sys.argv[1:5]
with open(f"{CX}/sessions/rollout-open.jsonl", "w") as fh:
    fh.write(json.dumps({"type": "session_meta", "payload": {"id": "codex-open-99", "cwd": f"{NP}/harbor"}}) + "\n")
with open(f"{CX}/sessions/rollout-sec.jsonl", "w") as fh:
    fh.write(json.dumps({"type": "session_meta", "payload": {"id": "codex-sec-99", "cwd": f"{NP}/lab/other"}}) + "\n" +
             json.dumps({"type": "turn_context", "payload": {"cwd": f"{NP}/harbor"}}) + "\n")
def w(f, rows):
    with open(f, "w") as fh:
        for r in rows:
            fh.write((r if isinstance(r, str) else json.dumps(r)) + "\n")
w(f"{ED}/build-review.jsonl", [
    # vendor build loops on open harbor (not in calls/*.csv): kept
    {"branch": "claude/x/2026-09-19-agy-open", "session": "agy-sess-1", "agent": "antigravity", "repo": f"{NP}/harbor", "project": "harbor", "rounds": [], "ended": 1},
    {"branch": "claude/x/2026-09-19-cx-open", "session": "cx-sess-1", "agent": "codex", "repo": f"{NP}/harbor", "project": "harbor", "rounds": [], "ended": 1},
    # vendor loop whose Codex session touched a confidential cwd: dropped
    {"branch": "claude/x/2026-09-19-cx-hot", "session": "codex-sec-99", "agent": "codex", "repo": f"{NP}/harbor", "project": "harbor", "rounds": [], "ended": 1},
    # historical Claude loop from 2026-09-10 (kept even after 2026-09-10.csv is pruned), and a confidential one from that day
    {"branch": "claude/x/2026-09-10-sep-open", "session": "claude-sep-1", "repo": f"{NP}/harbor", "project": "harbor", "rounds": [], "ended": 1},
    {"branch": "claude/x/2026-09-10-sep-sec", "session": "claude-sep-sec", "repo": f"{NP}/harbor", "project": "harbor", "rounds": [], "ended": 1},
    # paths outside PROJECTS and /<Users|home>/<user>/projects: dropped while a scope is confidential
    {"branch": "claude/x/2026-09-19-srv-other", "session": "q1", "repo": "/srv/projects/lab/other", "project": "other", "rounds": [], "ended": 1},
    # lone UTF-16 surrogate and embedded NUL byte: dropped without aborting push
    '{"branch": "claude/x/2026-09-19-surr", "session": "o1", "repo": "' + f"{NP}/harbor" + '", "project": "harbor", "why": "bad \\ud800 byte"}',
    '{"branch": "claude/x/2026-09-19-nul", "session": "o1", "repo": "' + f"{NP}/harbor" + '\\u0000x", "project": "harbor"}',
])
w(f"{ED}/review-gate.jsonl", [
    {"ts": "2026-09-19T10:00:00-0700", "repo": f"{NP}/harbor", "project": "harbor", "branch": "claude/x/2026-09-19-rg-open", "pairs": []},
    {"ts": "2026-09-19T10:05:00-0700", "repo": "/srv/projects/lab/other", "project": "other", "branch": "claude/x/2026-09-19-rg-srv", "pairs": []},
    {"ts": "2026-09-19T10:10:00-0700", "repo": "/tmp/wt-other", "project": "other", "branch": "claude/x/2026-09-19-rg-wt", "pairs": []},
])
w(EL, [
    # open login dial row when confidential scope has *-seat glob: kept (word on login key is not a project)
    {"at": "2026-09-19T10:00:00-07:00", "host": "testmac", "key": "lighthouse/week-hard-max", "word": "open-seat", "why": "room", "session": "o1"},
    # Codex session dial row (from local Codex rollout) and historical Claude dial row: kept
    {"at": "2026-09-19T10:05:00-07:00", "host": "testmac", "key": "wharf-runs/run-cap", "word": "testmac", "why": "codexok", "session": "codex-open-99"},
    {"at": "2026-09-10T10:05:00-07:00", "host": "testmac", "key": "wharf-runs/run-cap", "word": "testmac", "why": "sepok", "session": "claude-sep-1"},
    # bare unlisted project, "?", confidential login, council login, yard, node peer and node ssh alias: all dropped
    {"at": "2026-09-19T11:00:00-07:00", "host": "testmac", "key": "wharf-runs/build-review-rounds", "project": "other", "word": "other", "why": "x", "session": "o1"},
    {"at": "2026-09-19T11:01:00-07:00", "host": "testmac", "key": "wharf-runs/build-review-rounds", "project": "?", "why": "x", "session": "o1"},
    {"at": "2026-09-19T11:02:00-07:00", "host": "testmac", "key": "lighthouse/week-hard-max", "word": "acme-seat", "why": "x", "session": "o1"},
    {"at": "2026-09-19T11:03:00-07:00", "host": "testmac", "key": "lighthouse/week-hard-max", "word": "council-seat", "why": "x", "session": "o1"},
    {"at": "2026-09-19T11:04:00-07:00", "host": "yard9-agent", "key": "wharf-runs/run-cap", "word": "yard9-agent", "why": "x", "session": "o1"},
    {"at": "2026-09-19T11:05:00-07:00", "host": "box1-agent", "key": "wharf-runs/run-cap", "word": "box1-agent", "why": "x", "session": "o1"},
    {"at": "2026-09-19T11:06:00-07:00", "host": "box1-ssh", "key": "wharf-runs/run-cap", "word": "box1-ssh", "why": "x", "session": "o1"},
    {"at": "2026-09-19T11:07:00-07:00", "host": "testmac", "key": "wharf-runs/run-cap", "word": "testmac", "why": "cxhot", "session": "codex-sec-99"},
])
PY
python3 "$T/edata.py" "$ED" "$NP" "$EL" "$T/codex"
printf '{"repos": {"lab/vault": {}, "harbor": {}}, "scopes": {"s-hidden": {"repos": ["lab/*", "*-seat"], "confidential": true, "login": "acme-seat", "yard": "yard9-agent", "council": {"codex": "council-seat", "antigravity": "agy-seat"}}, "s-open": {"repos": ["harbor"]}}}\n' > "$T/frepos-edge.json"
epush() { rm -f "$T/rsync.txt" "$ED/testmac/.pushed"; rm -rf "$T/sent"; REGATTA_CONFIG="$T/econfig" CLAUDE_REPOS_JSON="$1" USAGE_LIMIT_LOG="$EL" USAGE_DATA="$ED" USAGE_CONFIG="$T/cfg-fpush.json" PATH="$T/stubbin:$PATH" "$B/usage-report" push > "$T/epush.out" 2>&1; }
epush "$T/frepos-edge.json"; rc=$?
check "$rc:$(python3 -c 'import json,sys; print(" ".join(json.loads(l).get("branch") or json.loads(l).get("why") for f in sys.argv[1:] for l in open(f)))' "$T/sent/build-review.jsonl" "$T/sent/review-gate.jsonl" "$T/sent/limit-changes.jsonl")" \
  "0:claude/x/2026-09-19-agy-open claude/x/2026-09-19-cx-open claude/x/2026-09-10-sep-open claude/x/2026-09-19-rg-open room codexok sepok" \
  "vendor loops, open login & Codex dials go; outside-PROJECTS paths, bare/unknown projects, confidential login/council/yard/node rows, NUL and lone surrogates stay"
rm "$ED/testmac/calls/2026-09-10.csv"
epush "$T/frepos-edge.json"; rc=$?
check "$rc:$(python3 -c 'import json,sys; print(" ".join(json.loads(l).get("branch") or json.loads(l).get("why") for f in sys.argv[1:] for l in open(f)))' "$T/sent/build-review.jsonl" "$T/sent/limit-changes.jsonl")" \
  "0:claude/x/2026-09-19-agy-open claude/x/2026-09-19-cx-open claude/x/2026-09-10-sep-open room codexok sepok" \
  "  pruning an older day CSV keeps previously judged open Claude records and still drops that day's confidential session"
rm -f "$T/econfig/wharf-runs/nodes/box1/ssh"
epush "$T/frepos-edge.json"; rc=$?
check "$rc:$(test -d "$T/sent" && echo sent || echo none)" "1:none" "  a confidential node folder with no ssh alias (held): push fails closed"
has "$T/epush.out" "push: REFUSED — a confidential scope's node folder names no ssh alias" "  …and says why without naming the scope"
printf 'box1-ssh\n' > "$T/econfig/wharf-runs/nodes/box1/ssh"
epush "$T/frepos.json"; rc=$?
check "$rc:$(grep -c 'claude-sep-1\|sepok' "$T/sent/build-review.jsonl" "$T/sent/limit-changes.jsonl" | awk -F: '{s+=$2} END {print s}')" "0:0" \
  "  a fence change resets cumulative pushed sessions, so a pruned day's session is not carried into a tighter fence"
# round-2 review edges: unlisted open repo under <dir>/*, top-level confidential glob, vendor diverge inheritance,
# outside-PROJECTS CSV row, Orca/accounts/archived Codex rollouts & immutable WAL sqlite, and confidential_peers under a held sibling node
check "$(python3 - "$B/usage-report" "$T" "$NP" <<'PYR2E'
import csv, json, os, sqlite3, stat, sys
from importlib.machinery import SourceFileLoader
from pathlib import Path
ur = SourceFileLoader("ur", sys.argv[1]).load_module()
t, np = Path(sys.argv[2]) / "r2edge", Path(sys.argv[3])
t.mkdir(parents=True, exist_ok=True)
cfg = t / "cfg"
(cfg / "regatta").mkdir(parents=True)
(cfg / "regatta" / "projects").write_text(str(np) + "\n")
(cfg / "wharf-runs" / "nodes" / "box1").mkdir(parents=True)
(cfg / "wharf-runs" / "nodes" / "box1" / "scope").write_text("s-hidden\n")
(cfg / "wharf-runs" / "nodes" / "box1" / "ssh").write_text("box1-ssh\n")
(cfg / "wharf-runs" / "nodes" / "box2").mkdir(parents=True)
(cfg / "wharf-runs" / "nodes" / "box2" / "scope").write_text("s-hidden\n")  # held: no ssh
h = t / "fakehome"
(h / ".codex" / "sessions").mkdir(parents=True)
(h / ".codex" / "sessions" / "sec.jsonl").write_text(
    json.dumps({"type": "session_meta", "payload": {"id": "cx-dot-sec", "cwd": str(np / "lab" / "other")}}) + "\n"
)
orca_h = t / "orca" / "codex-accounts" / "acc1" / "home"
(orca_h / "sessions").mkdir(parents=True)
(orca_h / "sessions" / "open.jsonl").write_text(
    json.dumps({"type": "session_meta", "payload": {"id": "cx-orca-open", "cwd": str(np / "harbor")}}) + "\n"
)
acct_h = t / "acct-codex"
(acct_h / "archived_sessions").mkdir(parents=True)
arch_f = acct_h / "archived_sessions" / "arch1.jsonl"
arch_f.write_text(
    json.dumps({"type": "session_meta", "payload": {"id": "cx-arch-sec", "cwd": str(np / "harbor")}}) + "\n" +
    json.dumps({"type": "turn_context", "payload": {"cwd": str(np / "lab" / "other")}}) + "\n"
)
db = acct_h / "state_5.sqlite"
con = sqlite3.connect(str(db))
con.execute("PRAGMA journal_mode=WAL")
con.execute("CREATE TABLE threads (id TEXT PRIMARY KEY, rollout_path TEXT, cwd TEXT)")
con.execute("INSERT INTO threads VALUES (?,?,?)", ("cx-arch-sec", str(arch_f), str(np / "harbor")))
con.execute("INSERT INTO threads VALUES (?,?,?)", ("cx-unread-rp", str(acct_h / "missing.jsonl"), str(np / "harbor")))
con.commit(); con.close()
os.chmod(acct_h, 0o555)
accts_json = cfg / "lighthouse" / "accounts.json"
accts_json.parent.mkdir(parents=True)
accts_json.write_text(json.dumps({"accounts": [{"label": "cx-acct", "provider": "codex", "home": str(acct_h)}]}))
orca_sync = h / ".claude" / "account-orca.json"
orca_sync.parent.mkdir(parents=True)
orca_sync.write_text(json.dumps({"orca-cx": {"provider": "codex", "home": str(orca_h)}}))
repos_json = t / "repos.json"
repos_json.write_text(json.dumps({
    "repos": {"lab/vault": {}, "harbor": {}},
    "scopes": {
        "s-hidden": {"repos": ["lab/*", "secret-*"], "confidential": True, "login": "acme-seat",
                     "yard": "yard9-agent", "council": {"codex": "council-seat"}},
        "s-open": {"repos": ["harbor"]},
    },
}))
os.environ.pop("USAGE_CODEX", None)
os.environ["XDG_CONFIG_HOME"] = str(t / "xdg")
os.environ["CODEX_HOME"] = str(t / "empty-codex")
os.environ["ACCOUNT_ORCA_DATA"] = str(t / "orca")
os.environ["ACCOUNTS_FILE"] = str(accts_json)
os.environ["ACCOUNT_ORCA_FILE"] = str(orca_sync)
os.environ["CLAUDE_REPOS_JSON"] = str(repos_json)
ur.HOME = h
ur.common.CONFIG = cfg
ur.common.PROJECTS = np
# 1. With box2 held (no ssh), fence_words still keeps all readable peers & logins, fence_rows redacts them, and fence_records fails closed
fw = ur.fence_words()
assert {"acme-seat", "box1-agent", "box1-ssh", "box2-agent", "council-seat", "yard9-agent"} <= fw, fw
fr = ur.fence_rows([{"session": "o1", "project": "harbor", "title": "Fix acme-seat and box1-ssh on yard9-agent", "skill": "", "agent": "main", "branch": "claude/x/council-seat"}])
assert fr[0]["title"] == "(confidential)" and fr[0]["branch"] == "", fr
tmp_lim = t / "held-lim.jsonl"; tmp_lim.write_text(json.dumps({"host": "testmac", "key": "lighthouse/week-hard-max", "word": "acme-seat", "session": "o1"}) + "\n")
out_held = t / "out-held"; out_held.mkdir()
ur.fence_records({"limit-changes.jsonl": tmp_lim}, out_held, ur.common.read_registry(), ur.snapshot_fence(ur.common.read_registry()), lambda x: False, set(), {"o1"})
assert (out_held / "limit-changes.jsonl").read_text() == ""
# 2. Fix box2 ssh; check fence_print changes when PROJECTS moves, and run push_copy
(cfg / "wharf-runs" / "nodes" / "box2" / "ssh").write_text("box2-ssh\n")
fp1 = ur.fence_print()
ur.common.PROJECTS = t / "other-projects"
fp2 = ur.fence_print()
ur.common.PROJECTS = np
assert fp1 and fp2 and fp1 != fp2, (fp1, fp2)
src = t / "src" / "testmac"; (src / "calls").mkdir(parents=True)
fields = ["day","host","source","session","title","project","model","effort","skill","agent","entry","calls","input","output","cache_read","cache_write_5m","cache_write_1h","calls_over_200k","calls_over_400k","cost","first","last","account","branch"]
with (src / "calls" / "2026-09-19.csv").open("w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=fields); w.writeheader()
    for s, p in (("b1", "tools"), ("o1", "harbor"), ("srv-sec", "/srv/projects/lab/other")):
        w.writerow({k: ("1" if k in ("calls","cost") else s if k=="session" else p if k=="project" else "2026-09-19" if k=="day" else "testmac" if k=="host" else "") for k in fields})
br = t / "br.jsonl"; rg = t / "rg.jsonl"; lim = t / "lim.jsonl"
br.write_text("\n".join([
    json.dumps({"branch": "b-tools", "session": "b1", "repo": str(np / "tools"), "project": "tools"}),
    json.dumps({"branch": "b-agy", "session": "agy-1", "agent": "antigravity", "repo": str(np / "harbor"), "project": "harbor"}),
    json.dumps({"kind": "diverge", "branch": "b-agy", "session": "agy-1", "project": "harbor", "round": 2}),
    json.dumps({"branch": "b-topglob", "session": "q1", "repo": str(np / "harbor"), "project": "secret-app"}),
    json.dumps({"branch": "b-dotsec", "session": "cx-dot-sec", "agent": "codex", "repo": str(np / "harbor"), "project": "harbor"}),
    json.dumps({"branch": "b-archsec", "session": "cx-arch-sec", "agent": "codex", "repo": str(np / "harbor"), "project": "harbor"}),
    json.dumps({"branch": "b-srvsec", "session": "srv-sec", "repo": str(np / "harbor"), "project": "harbor"}),
]) + "\n")
rg.write_text(json.dumps({"branch": "g-tools", "repo": str(np / "tools"), "project": "tools"}) + "\n")
lim.write_text("\n".join([
    json.dumps({"host": "testmac", "key": "wharf-runs/run-cap", "word": "testmac", "session": "cx-orca-open", "why": "orca-ok"}),
    json.dumps({"host": "testmac", "key": "wharf-runs/run-cap", "word": "testmac", "session": "cx-unread-rp", "why": "unread-rp"}),
    json.dumps({"host": "testmac", "key": "wharf-runs/run-cap", "word": "testmac", "session": "srv-sec", "why": "srv-lim"}),
]) + "\n")
out = t / "out"
assert ur.push_copy(src, out, {"build-review.jsonl": br, "review-gate.jsonl": rg, "limit-changes.jsonl": lim}) is not None
os.chmod(acct_h, 0o755)
csv_s = [r["session"] for r in csv.DictReader((out / "calls" / "2026-09-19.csv").open())]
br_b = [(json.loads(l).get("kind") or "loop", json.loads(l)["branch"]) for l in (out / "build-review.jsonl").read_text().splitlines()]
rg_b = [json.loads(l)["branch"] for l in (out / "review-gate.jsonl").read_text().splitlines()]
lim_w = [json.loads(l)["why"] for l in (out / "limit-changes.jsonl").read_text().splitlines()]
print(csv_s, br_b, rg_b, lim_w)
PYR2E
)" "['b1', 'o1', 'srv-sec'] [('loop', 'b-tools'), ('loop', 'b-agy'), ('diverge', 'b-agy'), ('loop', 'b-srvsec')] ['g-tools'] ['orca-ok', 'srv-lim']" \
  "round-2 edges: unlisted open repo, vendor diverge and an outside-PROJECTS CSV session (judged as main's push judged it) kept; top-level glob, archived/Orca/unread Codex rollouts & held-node fence_words enforced"
check "$(python3 "$(dirname "$0")/usage_finish_r2.py" "$B/usage-report" "$T" 2>&1 | tail -1)" \
  '[[false, false, false, false, false, false, false, true], [true, false], [true, true, []], [false, 1, true, []], [true, false]]' \
  "the finish review's round 2: a confidential glob member by any projects spelling stays here, a cached clean line is judged again once its path is a confidential worktree, and a push whose every row is dropped (one on the CSV's verdict alone) sends its records, calls/ excluded and not counted cleaned; a worktree made mid-push is judged again on the next push (round 3)"
check "$(python3 - "$B/usage-report" "$T" <<'PYTEXT'
import copy, importlib.machinery, json, sys
from pathlib import Path
ur = importlib.machinery.SourceFileLoader("ur_text", sys.argv[1]).load_module()
t = Path(sys.argv[2]) / "record-text"
t.mkdir()
ur.common.CONFIG = t / "config"
ur.common.PROJECTS = t / "projects"
reg = ({"repos": {"lab/vault": {"github": "northwind/portal"}, "harbor": {}},
        "scopes": {"umbrella": {"repos": ["*"]},
                   "hidden": {"repos": ["lab/*"], "confidential": True}}}, False)
fence = ur.snapshot_fence(reg)
hit = ur.fence_hit(ur.fence_words(reg), ur.floor_parts(reg))
places = [str(ur.common.PROJECTS / "lab/other/config"), "lab/other/config",
          str(ur.common.PROJECTS / "lab/team space/config")]
foreign = Path("/") / "home" / "acct-b" / "projects"
foreign_paths = [foreign / "lab/other/config.py", foreign / "harbor/../lab/other/config.py",
                 foreign / "lab/../harbor/config.py"]
records, expected = {}, {}
for name, field in (("build-review.jsonl", "findings"), ("review-gate.jsonl", "pairs"),
                    ("limit-changes.jsonl", "why")):
    base = {"repo": str(ur.common.PROJECTS / "harbor"), "project": "harbor", "session": "open",
            "worktree": str(ur.common.PROJECTS / "harbor/.claude/worktrees/build"), "branch": "open"}
    if name == "limit-changes.jsonl":
        base = {"host": "laptop", "key": "wharf-runs/run-cap", "session": "open"}
    def with_text(text):
        row = copy.deepcopy(base)
        if field == "findings":
            row["rounds"] = [{"findings": [text]}]
        elif field == "pairs":
            row["pairs"] = [{"a": text, "b": "open"}]
        else:
            row["why"] = text
        return row
    rows = [with_text("see %s for the fix" % places[0]),
            with_text("see path=%s for the fix" % places[1]),
            with_text("see `%s` for the fix" % places[2])]
    # Both spellings of a foreign confidential path stay here; normalizing must not erase original taint.
    rows += [with_text("see `%s` for the fix" % p) for p in foreign_paths]
    rows += [with_text("see NORTHWIND/PORTAL for the fix")]
    # Path resolution must never see a lone surrogate; an invalid line must not abort the file.
    for key in ("repo", "worktree", "project", "why"):
        row = copy.deepcopy(base)
        row[key] = str(ur.common.PROJECTS / "harbor") + "/bad\ud800"
        rows.append(row)
    good = with_text("see `%s` or openorg/harbor for the fix" % (ur.common.PROJECTS / "harbor/config"))
    rows.append(good)
    p = t / name
    p.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    records[name], expected[name] = p, good
def sent(row):   # a gate line leaves without the words of its pairs (R7), judged by them first
    return dict(row, pairs=[{}]) if "pairs" in row else row
out = t / "out"
out.mkdir()
assert ur.fence_records(records, out, reg, fence, hit, set(), {"open"}) == (24 + 3 * len(foreign_paths), [])
for name, good in expected.items():
    assert [json.loads(l) for l in (out / name).read_text().splitlines()] == [sent(good)], name
# Judge unregistered bare names, including names inside a quoted sentence, and file:line[:column].
for pattern, mentions in (("secret-*", ["secret-app", "`secret-app`", "\"see secret-app for the fix\"", "secret-app/config.py"]),
                          ("lab/??", ["lab/ab", "lab/ab:12", "lab/ab:12:3", "lab/ab:12:3.",
                                      "file:lab/ab:12", "file:lab/ab#L12-L15", "path:lab/ab:12:3",
                                      "**file:lab/ab:12**", "`file:lab/ab:12`",
                                      "**lab/ab:12**", "_lab/ab:12_", "__lab/ab:12__", "***lab/ab:12***.",
                                      "lab/ab#L12", "lab/ab#L12-L15", "lab/ab#L12-15",
                                      "**lab/ab#L12-L15**", "_lab/ab#L12_", "**path=lab/ab#L12**",
                                      "**lab/ab**:12", "_lab/ab_#L12-L15", "**lab**/ab:12",
                                      "_lab_/ab#L12", "lab/**ab**#L12-L15", "**lab**/**_a**:12"]),
                          ("lab/?_", ["lab/a_", "**lab/a_**", "_lab/a__", "lab/a_#L12"])):
    reg[0]["scopes"]["hidden"]["repos"] = [pattern]
    hit = ur.fence_hit(ur.fence_words(reg), ur.floor_parts(reg))
    for name, good in expected.items():
        field = "findings" if name == "build-review.jsonl" else "pairs" if name == "review-gate.jsonl" else "why"
        rows = []
        for mention in mentions:
            row = copy.deepcopy(good)
            text = "see %s for the fix" % mention
            if field == "findings":
                row["rounds"] = [{"findings": [text]}]
            elif field == "pairs":
                row["pairs"] = [{"a": text, "b": "open"}]
            else:
                row["why"] = text
            rows.append(row)
        records[name].write_text("\n".join(json.dumps(r) for r in rows + [good]) + "\n")
    assert ur.fence_records(records, out, reg, ur.snapshot_fence(reg), hit, set(), {"open"}) == (3 * len(mentions), [])
    for name, good in expected.items():
        assert [json.loads(l) for l in (out / name).read_text().splitlines()] == [sent(good)], (pattern, name)
# The same relative reference can be open from one repo and confidential from another. Test both
# cache orders, and each record context independently, without a confidential cwd on the record itself.
reg[0]["scopes"]["hidden"]["repos"] = ["lab/??"]
hit = ur.fence_hit(ur.fence_words(reg), ur.floor_parts(reg))
safe = str(ur.common.PROJECTS / "public/harbor")
near = str(ur.common.PROJECTS / "harbor")
for name, good in expected.items():
    rows = []
    for tag, repo, worktree, reference in (
            ("safe", safe, safe, "../lab/ab:12"),
            ("repo", near, safe, "../lab/ab:12"),
            ("worktree", safe, near, "`../lab/ab#L12-L15`"),
            ("foreign", str(foreign / "harbor"), safe, "**../lab/ab:12**"),
            ("control", near, near, "../notes/file.py:12")):
        row = dict(good, repo=repo, worktree=worktree, case=tag, reference=reference)
        rows.append(row)
    for ordered in (rows, list(reversed(rows))):
        records[name].write_text("\n".join(json.dumps(r) for r in ordered) + "\n")
        assert ur.fence_records({name: records[name]}, out, reg, ur.snapshot_fence(reg), hit,
                                set(), {"open"}) == (3, [])
        assert [json.loads(l)["case"] for l in (out / name).read_text().splitlines()] == [
            r["case"] for r in ordered if r["case"] in ("safe", "control")], name
# A dot can belong to the confidential filename, rather than the surrounding prose.
reg[0]["scopes"]["hidden"]["repos"] = ["lab/vault", "lab/?.cfg."]
p = records["limit-changes.jsonl"]
bad = dict(expected[p.name], why="see %s" % (ur.common.PROJECTS / "lab/a.cfg."))
p.write_text(json.dumps(bad) + "\n" + json.dumps(expected[p.name]) + "\n")
hit = ur.fence_hit(ur.fence_words(reg), ur.floor_parts(reg))
assert ur.fence_records({p.name: p}, out, reg, ur.snapshot_fence(reg), hit, set(), {"open"}) == (1, [])
assert [json.loads(l) for l in (out / p.name).read_text().splitlines()] == [expected[p.name]]
print("all three records fenced; valid neighbors kept")
PYTEXT
)" "all three records fenced; valid neighbors kept" \
  "embedded confidential paths, parent-relative references by repo/worktree and GitHub names stay here; harmless contexts and valid neighbors go"
check "$(python3 - "$B/usage-report" "$T" <<'PYRECORDTAINT'
import csv, importlib.machinery, json, os, sys
from pathlib import Path
ur = importlib.machinery.SourceFileLoader("ur_record_taint", sys.argv[1]).load_module()
t = Path(sys.argv[2]) / "record-taint"
os.environ["USAGE_CODEX"] = str(t / "no-codex")
reg = ({"repos": {"lab/zz": {"github": "northwind/portal"}, "harbor": {}},
        "scopes": {"hidden": {"repos": ["lab/??"], "confidential": True}}}, False)
for source in ur.RECORDS:
    case = t / source
    ur.common.CONFIG = case / "config"
    ur.common.PROJECTS = case / "projects"
    src = case / "data/testmac"
    (src / "calls").mkdir(parents=True)
    day = src / "calls/2026-09-19.csv"
    with day.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["session", "project", "title"])
        w.writeheader()
        for sid in ("session-a", "session-b"):
            w.writerow({"session": sid, "project": "harbor", "title": "open"})
    files, rows = {}, {}
    # Put dial records before either review file to catch taint discovered only after another file was written.
    for name in reversed(ur.RECORDS):
        files[name] = case / "data" / name
        rows[name] = []
        for sid in ("session-a", "session-b"):
            row = {"session": sid, "project": "harbor", "repo": str(ur.common.PROJECTS / "harbor")}
            if name == "limit-changes.jsonl":
                row = {"session": sid, "host": "laptop", "key": "wharf-runs/run-cap", "new": "2"}
            rows[name].append(row)
    secret = dict(rows[source][0], repo=str(ur.common.PROJECTS / "lab/ab"))
    path_field = "repo"
    if source == "limit-changes.jsonl":
        secret = {"session": "session-a", "repository": "northwind/portal", "key": "wharf/check-timeout"}
        path_field = "repository"
    # A malformed path must be dropped without poisoning a valid neighboring session.
    rows[source].append(dict(secret, session="session-b", **{path_field: ["invalid"]}))
    def write_records():
        for name, path in files.items():
            path.write_text("\n".join(json.dumps(r) for r in rows[name]) + "\n")
    write_records()
    assert ur.push_copy(src, case / "before", files, parsed=reg) is not None
    assert len(list(csv.DictReader((case / "before/calls/2026-09-19.csv").open()))) == 2
    rows[source].append(secret)
    write_records()
    result = ur.push_copy(src, case / "after", files, parsed=reg)
    assert result is not None and result[0] == 1, (source, result)
    def only_open(dest):
        assert [r["session"] for r in csv.DictReader((dest / "calls/2026-09-19.csv").open())] == ["session-b"]
        for name in ur.RECORDS:
            assert [json.loads(l)["session"] for l in (dest / name).read_text().splitlines()] == ["session-b"], name
    only_open(case / "after")
    saved = json.loads((src / ".pushed-sessions").read_text())
    assert ur._sid_key("session-a") in saved["hot"] and ur._sid_key("session-a") not in saved["known"]
    assert ur._sid_key("session-b") in saved["known"] and ur._sid_key("session-b") not in saved["hot"]
    # Once the evidence ages out, the remembered taint still fences the session on the next export.
    rows[source].remove(secret)
    write_records()
    assert ur.push_copy(src, case / "later", files, parsed=reg) is not None
    only_open(case / "later")
    # A fence change (a member added: a tighter fence) resets `known` only; the retained taint still holds.
    tighter = ({"repos": dict(reg[0]["repos"], **{"lab/yy": {}}), "scopes": reg[0]["scopes"]}, False)
    assert ur.fence_print(tighter) != ur.fence_print(reg)
    assert ur.push_copy(src, case / "tighter", files, parsed=tighter) is not None
    only_open(case / "tighter")
print("record paths taint every export and persist")
PYRECORDTAINT
)" "record paths taint every export and persist" \
  "validated paths in each record file taint the session across CSVs, all records and saved state; invalid paths never taint neighbors"
# written to a file first: the body holds apostrophes, which macOS bash 3.2 cannot pair inside "$(…)" (AGENTS.md)
cat > "$T/pystate.py" <<'PYSTATE'
import csv, importlib.machinery, json, os, sqlite3, sys
from pathlib import Path
ur = importlib.machinery.SourceFileLoader("ur_state", sys.argv[1]).load_module()
t = Path(sys.argv[2]) / "push-state"
os.environ["USAGE_CODEX"] = str(t / "no-codex")
ur.common.CONFIG = t / "config"
ur.common.PROJECTS = t / "projects"
reg = ({"repos": {"lab/zz": {}, "harbor": {}}, "scopes": {"hidden": {"repos": ["lab/??"], "confidential": True}}}, False)
src = t / "data/testmac"
(src / "calls").mkdir(parents=True)
with (src / "calls/2026-09-19.csv").open("w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["session", "project", "title"])
    w.writeheader()
    w.writerow({"session": "s-open", "project": "harbor", "title": "open"})
br = t / "build-review.jsonl"
br.write_text(json.dumps({"session": "s-open", "project": "harbor", "repo": str(ur.common.PROJECTS / "harbor"),
                          "why": "see harbor/notes.md"}) + "\n")
files = {"build-review.jsonl": br}
out = []
# 1. One read of the node folders serves the whole push.
calls = []
real = ur._peers_read
ur._peers_read = lambda parsed=None: calls.append(1) or real(parsed)
assert ur.push_copy(src, t / "o1", files, parsed=reg) is not None
ur._peers_read = real
out.append(len(calls))
# 2. The line's embedded-path verdict is kept under the fence print and read back on the next push.
saved = json.loads((src / ".pushed-sessions").read_text())
assert saved["lines"] and set(saved["lines"].values()) == {False}, saved
saved["lines"] = {k: True for k in saved["lines"]}
(src / ".pushed-sessions").write_text(json.dumps(saved))
r = ur.push_copy(src, t / "o2", files, parsed=reg)
out.append((r[2], (t / "o2/build-review.jsonl").read_text()))
# ...and a changed fence print judges the line anew.
tighter = ({"repos": dict(reg[0]["repos"], **{"lab/yy": {}}), "scopes": reg[0]["scopes"]}, False)
r = ur.push_copy(src, t / "o3", files, parsed=tighter)
out.append(r[2])
# 3. A state file that exists but will not read refuses, saying why; it is never read as no taint.
(src / ".pushed-sessions").write_text('{"fence": "x", "hot": [')
ts = {}
out.append((ur.push_copy(src, t / "o4", files, parsed=reg, taint_state=ts), ".pushed-sessions does not read" in ts.get("why", "")))
# 4. With no confidential scope an unreadable rollout reads as unknown, not hot; with one it taints.
cx = t / "codex"
cx.mkdir()
con = sqlite3.connect(str(cx / "state_5.sqlite"))
con.execute("CREATE TABLE threads (id TEXT PRIMARY KEY, rollout_path TEXT, cwd TEXT)")
con.execute("INSERT INTO threads VALUES (?,?,?)", ("cx-gone", str(cx / "gone.jsonl"), str(ur.common.PROJECTS / "harbor")))
con.commit(); con.close()
os.environ["USAGE_CODEX"] = str(cx)
never = lambda *a: False
out.append((sorted(ur.codex_sessions(never, never, False)[1]), sorted(ur.codex_sessions(never, never, True)[1])))
# 5. A malformed account-orca.json entry is skipped, never a crash.
os.environ.pop("USAGE_CODEX")
h = t / "fakehome"
h.mkdir()
(t / "orca.json").write_text(json.dumps({"cx": "x"}))
(t / "accounts.json").write_text(json.dumps({"accounts": [{"label": "cx", "provider": "codex", "via": "orca"}]}))
os.environ.update({"ACCOUNT_ORCA_FILE": str(t / "orca.json"), "ACCOUNTS_FILE": str(t / "accounts.json"),
                   "XDG_CONFIG_HOME": str(t / "xdg"), "ACCOUNT_ORCA_DATA": str(t / "orca-data")})
os.environ.pop("CODEX_HOME", None)
ur.HOME = h
out.append(isinstance(ur.codex_homes(), list))
# 6. A push refused because every row drops still keeps the taint it found: once the evidence is gone the
#    session stays fenced.
os.environ["USAGE_CODEX"] = str(t / "no-codex")
src2 = t / "data2/testmac"
(src2 / "calls").mkdir(parents=True)
with (src2 / "calls/2026-09-19.csv").open("w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["session", "project", "title"])
    w.writeheader()
    w.writerow({"session": "", "project": "lab/zz", "title": "x"})
    w.writerow({"session": "s-x", "project": "harbor", "title": "open work"})
br2 = t / "br2.jsonl"
br2.write_text(json.dumps({"session": "s-x", "project": "lab/zz", "repo": str(ur.common.PROJECTS / "lab/zz")}) + "\n")
# every row dropped, one on the CSV's verdict alone: the day files held, the records sent (records_only), and
# the second push, its record gone, still finds s-x tainted, so it holds the days again (the finish review's round 2)
ts1, ts2 = {}, {}
first = ur.push_copy(src2, t / "p1", {"build-review.jsonl": br2}, parsed=reg, taint_state=ts1)
br2.write_text("")
second = ur.push_copy(src2, t / "p2", {"build-review.jsonl": br2}, parsed=reg, taint_state=ts2)
out.append((first is not None and bool(ts1.get("records_only")), second is not None and bool(ts2.get("records_only"))))
# 7. A record line whose repo sits outside the projects folder is dropped itself, and never taints its
#    session out of the day CSVs (a CSV row is judged by the scope rule alone).
src3 = t / "data3/testmac"
(src3 / "calls").mkdir(parents=True)
with (src3 / "calls/2026-09-19.csv").open("w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["session", "project", "title"])
    w.writeheader()
    w.writerow({"session": "s-y", "project": str(t / "elsewhere/tool"), "title": "y"})
    w.writerow({"session": "s-open", "project": "harbor", "title": "open"})
rg3 = t / "rg3.jsonl"
rg3.write_text(json.dumps({"session": "s-y", "project": "tool", "repo": str(t / "elsewhere/tool")}) + "\n")
r3 = ur.push_copy(src3, t / "p3", {"review-gate.jsonl": rg3}, parsed=reg)
out.append((r3[2], [r["session"] for r in csv.DictReader((t / "p3/calls/2026-09-19.csv").open())]))
print(out)
PYSTATE
check "$(python3 "$T/pystate.py" "$B/usage-report" "$T")" "[1, (1, ''), 0, (None, True), ([], ['cx-gone']), True, (True, True), (1, ['s-y', 's-open'])]" \
  "a push reads the node folders once, keeps each line's path verdict under its fence print, refuses an unreadable session state, taints an unreadable rollout only under a confidential scope, skips a malformed orca entry, keeps a refused push's taint, and lets no outside record repo drop a CSV row"
check "$(python3 - "$B/usage-report" "$T" <<'PYEVIDENCE'
import csv, importlib.machinery, io, json, os, shutil, sys
from pathlib import Path
ur = importlib.machinery.SourceFileLoader("ur_evidence", sys.argv[1]).load_module()
t = Path(sys.argv[2]) / "codex-refilter"
src = t / "data/testmac"
(src / "calls").mkdir(parents=True)
cx = t / "codex/sessions"
cx.mkdir(parents=True)
ur.common.CONFIG = t / "config"
ur.common.PROJECTS = t / "projects"
os.environ["USAGE_CODEX"] = str(cx.parent)
os.environ["USAGE_LIMIT_LOG"] = str(t / "no-limit-log")
registry = t / "repos.json"
registry.write_text(json.dumps({"repos": {"harbor": {}}, "scopes": {
    "hidden": {"repos": ["secret-*"], "confidential": True}}}))
registry_text = registry.read_text()
os.environ["CLAUDE_REPOS_JSON"] = str(registry)
rollout = cx / "one.jsonl"
rollout.write_text(json.dumps({"type": "session_meta", "payload": {
    "id": "cx-1", "cwd": str(ur.common.PROJECTS / "harbor")}}) + "\n")
other_rollout = cx / "other.jsonl"
other_rollout.write_text(json.dumps({"type": "session_meta", "payload": {
    "id": "other", "cwd": str(ur.common.PROJECTS / "harbor")}}) + "\n")
day = src / "calls/2026-09-19.csv"
with day.open("w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["session", "project", "title"])
    w.writeheader()
    for sid in ("cx-1", "other"):
        w.writerow({"session": sid, "project": "harbor", "title": "open"})
br = t / "data/build-review.jsonl"
br.write_text("\n".join(json.dumps({"session": sid, "repo": str(ur.common.PROJECTS / "harbor"),
                                   "project": "harbor", "agent": "codex", "branch": "open"})
                        for sid in ("cx-1", "other")) + "\n")
before = (day.stat().st_mtime_ns, br.stat().st_mtime_ns)
calls, real_run = [], ur.subprocess.run
mirror = t / "mirror"
def run(argv, **kwargs):
    if argv[0] != "rsync":
        return real_run(argv, **kwargs)
    calls.append(argv)
    shutil.copytree(argv[-2], mirror, dirs_exist_ok=True)
    return ur.subprocess.CompletedProcess(argv, 0, "", "")
ur.subprocess.run = run
c = {"weekly": t / "weekly", "data": t / "data", "host": "testmac", "push": ["peer:usage/testmac/"],
     "tz_now": ur.dt.datetime.fromisoformat("2026-09-20T09:00:00-07:00")}
# Keep command logging out of the shell assertion; no real transfer is made.
with ur.contextlib.redirect_stdout(io.StringIO()):
    assert ur.cmd_push(c)
    assert (mirror / "build-review.jsonl").read_text()
    with rollout.open("a") as fh:
        fh.write(json.dumps({"type": "turn_context", "payload": {
            "cwd": str(ur.common.PROJECTS / "secret-app")}}) + "\n")
    c["tz_now"] += ur.dt.timedelta(minutes=30)
    assert ur.cmd_push(c) and len(calls) == 1
    c["tz_now"] += ur.dt.timedelta(minutes=90)
    assert ur.cmd_push(c) and len(calls) == 2
    assert [json.loads(l)["session"] for l in (mirror / "build-review.jsonl").read_text().splitlines()] == ["other"]
    assert [r["session"] for r in csv.DictReader((mirror / "calls/2026-09-19.csv").open())] == ["other"]
    with other_rollout.open("a") as fh:
        fh.write(json.dumps({"type": "turn_context", "payload": {
            "cwd": str(ur.common.PROJECTS / "secret-app")}}) + "\n")
    # A torn registry still sends nothing even when session evidence taints the entire export.
    registry.write_text("{torn")
    c["tz_now"] += ur.dt.timedelta(hours=1)
    assert not ur.cmd_push(c) and len(calls) == 2
    assert (mirror / "build-review.jsonl").read_text()
    registry.write_text(registry_text)
    c["tz_now"] += ur.dt.timedelta(hours=1)
    assert ur.cmd_push(c) and len(calls) == 3
assert (day.stat().st_mtime_ns, br.stat().st_mtime_ns) == before
assert (mirror / "build-review.jsonl").read_text() == ""
assert list(csv.DictReader((mirror / "calls/2026-09-19.csv").open())) == []
assert (mirror / "calls/2026-09-19.csv").read_text().strip() == "session,project,title"
print("changed Codex evidence re-filtered without a collect")
PYEVIDENCE
)" "changed Codex evidence re-filtered without a collect" \
  "an hourly push clears verified tainted sessions even when every CSV row disappears; a torn registry sends nothing"
check "$(python3 - "$B/usage-report" "$T" <<'PYHISTORY'
import contextlib, csv, fnmatch, importlib.machinery, io, json, os, shutil, sys
from pathlib import Path
ur = importlib.machinery.SourceFileLoader("ur_history", sys.argv[1]).load_module()
t = Path(sys.argv[2]) / "tainted-history"
src = t / "data/testmac"
(src / "calls").mkdir(parents=True)
ur.common.CONFIG = t / "config"
ur.common.PROJECTS = t / "projects"
os.environ["USAGE_CODEX"] = str(t / "no-codex")
os.environ["USAGE_LIMIT_LOG"] = str(t / "no-limit-log")
registry = t / "repos.json"
registry.write_text(json.dumps({"repos": {"harbor": {}}, "scopes": {
    "hidden": {"repos": ["lab/??"], "confidential": True}}}))
os.environ["CLAUDE_REPOS_JSON"] = str(registry)
old, current = src / "calls/2026-09-10.csv", src / "calls/2026-09-19.csv"
for day in (old, current):
    with day.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["session", "project", "title"])
        w.writeheader()
        for sid in ("session-a", "session-b"):
            w.writerow({"session": sid, "project": "harbor", "title": "open"})
targets = {"peer-a:usage/testmac": t / "peer-a", "peer-b:usage/testmac": t / "peer-b"}
c = {"weekly": t / "weekly", "data": t / "data", "host": "testmac", "push": list(targets),
     "tz_now": ur.dt.datetime.fromisoformat("2026-09-20T09:00:00-07:00")}
calls, failed, real_run = [], set(), ur.subprocess.run
def run(argv, **kwargs):
    if argv[0] != "rsync":
        return real_run(argv, **kwargs)
    dst = argv[-1].rstrip("/")
    patterns = [argv[i + 1] for i, word in enumerate(argv[:-1]) if word == "--exclude"]
    calls.append((dst, patterns))
    if dst in failed:
        return ur.subprocess.CompletedProcess(argv, 12, "", "connection refused")
    incoming, target = Path(argv[-2]), targets[dst]
    target.mkdir(parents=True, exist_ok=True)
    def protected(rel):
        return any(fnmatch.fnmatchcase("/" + rel.as_posix(), pattern) for pattern in patterns)
    for p in target.rglob("*"):
        rel = p.relative_to(target)
        if p.is_file() and not (incoming / rel).exists() and not protected(rel):
            p.unlink()
    for p in incoming.rglob("*"):
        rel = p.relative_to(incoming)
        if p.is_file() and not protected(rel):
            (target / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, target / rel)
    return ur.subprocess.CompletedProcess(argv, 0, "", "")
ur.subprocess.run = run
def push():
    c["tz_now"] += ur.dt.timedelta(hours=1)
    with contextlib.redirect_stdout(io.StringIO()):
        return ur.cmd_push(c)
assert push()
before = json.loads((src / ".pushed").read_text())
old.unlink()
assert push()
assert all(patterns for _, patterns in calls[-2:])
assert all((target / "calls/2026-09-10.csv").exists() for target in targets.values())
# The registry is unchanged; a review log alone reveals the session was confidential.
br = t / "data/build-review.jsonl"
br.write_text(json.dumps({"session": "session-a", "repo": str(ur.common.PROJECTS / "lab/ab"),
                          "project": "harbor", "agent": "codex"}) + "\n")
failed.add("peer-b:usage/testmac")
assert not push()
assert all(not patterns for _, patterns in calls[-2:]), calls[-2:]
assert not (targets["peer-a:usage/testmac"] / "calls/2026-09-10.csv").exists()
assert (targets["peer-b:usage/testmac"] / "calls/2026-09-10.csv").exists()
pending = json.loads((src / ".pushed").read_text())
assert pending["fence"] == before["fence"] and pending["sent"] == ["peer-a:usage/testmac"], pending
# Retry from the saved marker after the source evidence ages out. Only the failed target still needs cleanup.
br.write_text("")
failed.clear()
kept = targets["peer-a:usage/testmac"] / "calls/2026-09-09.csv"
kept.write_text("already filtered history\n")
assert push()
assert calls[-2][0] == "peer-a:usage/testmac" and calls[-2][1]
assert calls[-1] == ("peer-b:usage/testmac", [])
assert kept.exists()
assert all(not (target / "calls/2026-09-10.csv").exists() for target in targets.values())
for target in targets.values():
    assert [r["session"] for r in csv.DictReader((target / "calls/2026-09-19.csv").open())] == ["session-b"]
assert set(json.loads((src / ".pushed").read_text())["sent"]) == set(targets)
print("taint resets pruned history until each cleanup succeeds")
PYHISTORY
)" "taint resets pruned history until each cleanup succeeds" \
  "new record taint removes pruned remote days; failed targets retry cleanup while successful targets regain history protection"
# an again-push: the target already sent (its .pushed kept), the taint unchanged since
rpush_again() { rm -f "$T/rsync.txt"; rm -rf "$T/sent"; CLAUDE_REPOS_JSON="$1" USAGE_LIMIT_LOG="$RL" USAGE_DATA="$RD" USAGE_CONFIG="$T/cfg-fpush.json" PATH="$T/stubbin:$PATH" "$B/usage-report" push > "$T/rpush.out" 2>&1; }
mv "$RD/review-gate.jsonl" "$RD/review-gate.jsonl.keep"
ln -s "$T/no-such-mount/review-gate.jsonl" "$RD/review-gate.jsonl"
rpush "$T/frepos.json"; rc=$?
check "$rc:$(cd "$T/sent" && ls -A | LC_ALL=C sort | tr '\n' ' '):$(grep -c -- '--exclude /review-gate.jsonl' "$T/rsync.txt")" "0:build-review.jsonl calls limit-changes.jsonl :0" \
  "a dangling record link on a first push (a cleanup mirror): not excluded, so the target's old copy goes (it may hold a session now tainted; the landing review)"
rm -f "$RD/review-gate.jsonl" && cp "$RD/review-gate.jsonl.keep" "$RD/review-gate.jsonl"
rpush "$T/frepos.json"; rm -f "$RD/review-gate.jsonl"; ln -s "$T/no-such-mount/review-gate.jsonl" "$RD/review-gate.jsonl"
rpush_again "$T/frepos.json"; rc=$?
check "$rc:$(cd "$T/sent" && ls -A | LC_ALL=C sort | tr '\n' ' '):$(grep -o -- '--exclude /[a-z-]*\.jsonl' "$T/rsync.txt")" "0:build-review.jsonl calls limit-changes.jsonl :--exclude /review-gate.jsonl" \
  "a dangling record link (an unmounted share) at a target already sent: excluded as unread, never mirrored away"
rm -f "$RD/review-gate.jsonl" && mv "$RD/review-gate.jsonl.keep" "$RD/review-gate.jsonl"
rpush "$T/frepos.json"
chmod 000 "$RD/review-gate.jsonl"
if cat "$RD/review-gate.jsonl" > /dev/null 2>&1; then echo "  skip: a file with no permissions still reads here (root), so the unread record's case"; else
rpush_again "$T/frepos.json"; rc=$?
check "$rc:$(cd "$T/sent" && ls -A | LC_ALL=C sort | tr '\n' ' '):$(grep -o -- '--exclude /[a-z-]*\.jsonl' "$T/rsync.txt")" "0:build-review.jsonl calls limit-changes.jsonl :--exclude /review-gate.jsonl" \
  "a record that will not read: not sent, and excluded, so --delete keeps the target's last copy"
has "$T/rpush.out" "push: 1 record(s) could not be read, a target already sent keeps its copy: review-gate.jsonl" "  …and named"
fi
chmod 644 "$RD/review-gate.jsonl"
# pull: rsync a stub that copies a local source as rsync would, says a missing one is missing, and records each call
mkdir -p "$T/pullbin" "$T/remote/udata/peerhost/calls"
cat > "$T/pullbin/rsync" <<'SH'
#!/bin/sh
printf '%s\n' "$*" >> "$(dirname "$0")/../pull.txt"
for a; do src=$dst; dst=$a; done
[ -e "$(dirname "$0")/../pull-fail" ] && { echo "ssh: connect to host refused" >&2; exit 12; }
[ -e "$(dirname "$0")/../pull-quick-check" ] && exec python3 "$(dirname "$0")/quick-check.py" "$@"
case "$src" in
  /*) if [ -d "$src" ]; then cp -R "$src". "$dst"; elif [ -e "$src" ]; then cp "$src" "$dst"; else
        echo "rsync: link_stat \"$src\" failed: No such file or directory (2)" >&2; exit 23; fi ;;
esac
exit 0
SH
cat > "$T/pullbin/quick-check.py" <<'PY'
import shutil, sys
from pathlib import Path
# The rsync default quick check compares size and mtime; --checksum also judges changed contents.
src, dest = map(Path, sys.argv[-2:])
for p in src.rglob("*"):
    target = dest / p.relative_to(src)
    if p.is_dir():
        target.mkdir(parents=True, exist_ok=True)
        continue
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        old, new = target.stat(), p.stat()
        if "--checksum" not in sys.argv and (old.st_size, old.st_mtime_ns) == (new.st_size, new.st_mtime_ns):
            continue
    shutil.copy2(p, target)
PY
cat > "$T/pullbin/ssh" <<'SH'
#!/bin/sh
[ "$1 $2 $3 $4" = '-o BatchMode=yes -o ConnectTimeout=10' ] || exit 2
case "$6" in *socket.gethostname*) ;; *) exit 2 ;; esac
if [ -f "$(dirname "$0")/../pull-owner" ]; then cat "$(dirname "$0")/../pull-owner"; exit 0; fi
case "$5" in me@peer) echo peerhost ;; me@node) echo node1 ;; *) exit 255 ;; esac
SH
chmod +x "$T/pullbin/rsync" "$T/pullbin/ssh"
for name in build-review.jsonl review-gate.jsonl; do
  cp "$RD/$name" "$T/remote/udata/peerhost/$name"
  printf '{"relay": "different-host"}\n' > "$T/remote/udata/$name"
done
cp "$RL" "$T/remote/udata/peerhost/limit-changes.jsonl"
cp "$FD/testmac/calls/2026-09-19.csv" "$T/remote/udata/peerhost/calls/"
PU="$T/pulldata"
printf '{"hosts": {"testmac": {"pull": ["%s/"]}}}' "$T/remote/udata/peerhost" > "$T/cfg-pull.json"
upull() { rm -f "$T/pull.txt"; USAGE_DATA="$PU" USAGE_CONFIG="$1" PATH="$T/pullbin:$PATH" "$B/usage-report" pull > "$T/pull.out" 2>&1; }
upull "$T/cfg-pull.json"; rc=$?
check "$rc:$(cd "$PU/peerhost" && find . -type f | LC_ALL=C sort | tr '\n' ' ')" "0:./build-review.jsonl ./calls/2026-09-19.csv ./limit-changes.jsonl ./review-gate.jsonl " \
  "pull: a relayed host folder keeps its own three records, never the relay logs in its parent"
for name in build-review.jsonl limit-changes.jsonl; do
  check "$(cmp -s "$T/remote/udata/peerhost/$name" "$PU/peerhost/$name" && echo same)" "same" \
    "  $name stays raw and belongs to the requested host"
done
check "$(python3 - "$T/remote/udata/peerhost/review-gate.jsonl" "$PU/peerhost/review-gate.jsonl" <<'PYSAME'
import json, sys
there, here = ([json.loads(l) for l in open(p)] for p in sys.argv[1:])
for row in there:
    for pair in row.get("pairs") or []:
        pair.pop("a", None), pair.pop("b", None)
print("same" if there == here and there else "differs")
PYSAME
)" "same" "  review-gate.jsonl belongs to the requested host, whole but for its pairs' words"
check "$(grep -c 'limits.jsonl\|limit-changes' "$T/pull.txt")" "0" "  a local folder: no dial log (its home would be this host's)"
lacks "$T/pull.out" "FAILED" "  and nothing reads as failed"
# review-quality S1's R7 on the pull road: a peer's raw gate line arrives without its findings' words
cp "$T/remote/udata/peerhost/review-gate.jsonl" "$T/pull-gate.keep"
printf '%s\n' '{"merge_id":"m1","items":[{"id":"i1","claim_hash":"h1","claim":"PULLED-CLAIM","members":[{"claim":"PULLED-MEMBER"}]}],"pairs":[{"id":"R1~C1","a":"PULLED-A","b":"PULLED-B"}]}' \
  '{"merge_id":"m0", "pre":  1}' > "$T/remote/udata/peerhost/review-gate.jsonl"
printf '%s' '{"merge_id":"m2","items":[{"claim":"PULLED-TORN' >> "$T/remote/udata/peerhost/review-gate.jsonl"
upull "$T/cfg-pull.json"; rc=$?
check "$rc:$(cat "$PU/peerhost/review-gate.jsonl")" \
  '0:{"merge_id": "m1", "items": [{"id": "i1", "claim_hash": "h1"}], "pairs": [{"id": "R1~C1"}]}
{"merge_id":"m0", "pre":  1}' "pull: a gate line's items keep id and hash, never the claim; a line with none keeps its bytes; a torn one goes"
check "$(grep -c PULLED "$T/remote/udata/peerhost/review-gate.jsonl")" "2" "  and the peer's own file is untouched"
# a peer whose record is a link: its target is a file of this host, never read nor written through
printf '%s\n' '{"merge_id":"m1","items":[{"id":"i1","claim":"LOCAL-CLAIM"}]}' > "$T/pull-local-gate.jsonl"
cp "$T/pull-local-gate.jsonl" "$T/pull-local-gate.keep"
rm -f "$T/remote/udata/peerhost/review-gate.jsonl"
ln -s "$T/pull-local-gate.jsonl" "$T/remote/udata/peerhost/review-gate.jsonl"
upull "$T/cfg-pull.json"; rc=$?
check "$rc:$(cmp -s "$T/pull-local-gate.jsonl" "$T/pull-local-gate.keep" && echo kept):$(grep -c 'is a link there, skipped' "$T/pull.out")" "0:kept:1" \
  "pull: a gate log that is a link on the peer is skipped and said, its target here untouched"
rm -f "$T/remote/udata/peerhost/review-gate.jsonl"
cp "$T/pull-gate.keep" "$T/remote/udata/peerhost/review-gate.jsonl"
printf '{"value":"public"}\n' > "$T/remote/udata/peerhost/build-review.jsonl"
printf '{"value":"secret"}\n' > "$PU/peerhost/build-review.jsonl"
python3 - "$T/remote/udata/peerhost/build-review.jsonl" "$PU/peerhost/build-review.jsonl" <<'PY'
import os, sys
for p in sys.argv[1:]:
    os.utime(p, (1600000000, 1600000000))
a, b = map(os.stat, sys.argv[1:])
assert (a.st_size, a.st_mtime_ns) == (b.st_size, b.st_mtime_ns)
PY
touch "$T/pull-quick-check"
upull "$T/cfg-pull.json"; rc=$?
check "$rc:$(cat "$PU/peerhost/build-review.jsonl")" '0:{"value":"public"}' \
  "staged pull: a filtered record with unchanged size and mtime replaces the old destination contents"
rm -f "$T/pull-quick-check"
printf '{"hosts": {"testmac": {"pull": ["me@peer:usage/peerhost/"]}}}' > "$T/cfg-rpull.json"
upull "$T/cfg-rpull.json"; rc=$?
check "$rc:$(grep 'me@peer:' "$T/pull.txt" | sed -n '2,$p' | awk '{print $(NF-1), $NF}' | sed 's|/[^ ]*/usage-pull-[^/]*/peerhost/|<incoming>/peerhost/|g' | tr '\n' '|')" \
  "0:me@peer:usage/build-review.jsonl <incoming>/peerhost/build-review.jsonl|me@peer:usage/review-gate.jsonl <incoming>/peerhost/review-gate.jsonl|me@peer:.local/state/regatta/limits.jsonl <incoming>/peerhost/limit-changes.jsonl|" \
  "a host whose SSH hostname matches: its missing records come from its own parent and home before merging"
printf '{"hosts": {"testmac": {"pull": ["me@peer:peerhost/"]}}}' > "$T/cfg-rootpull.json"
upull "$T/cfg-rootpull.json"; rc=$?
check "$rc:$(grep 'me@peer:' "$T/pull.txt" | sed -n '2,$p' | awk '{print $(NF-1), $NF}' | sed 's|/[^ ]*/usage-pull-[^/]*/peerhost/|<incoming>/peerhost/|g' | tr '\n' '|')" \
  "0:me@peer:build-review.jsonl <incoming>/peerhost/build-review.jsonl|me@peer:review-gate.jsonl <incoming>/peerhost/review-gate.jsonl|me@peer:.local/state/regatta/limits.jsonl <incoming>/peerhost/limit-changes.jsonl|" \
  "a top-level relative remote host folder: the matching owner supplies missing parent and home records too"
check "$(tail -1 "$T/pull.txt" | awk '{print $NF}')" "$PU/peerhost/" \
  "  the destination folder uses the remote path basename alone"
printf 'relayhost\n' > "$T/pull-owner"
upull "$T/cfg-rpull.json"; rc=$?
check "$rc:$(grep 'me@peer:' "$T/pull.txt" | wc -l | tr -d ' ')" "0:1" \
  "an alias reaching a different host: no parent or home records fetched"
has "$T/pull.out" "parent records skipped" "  the missing ownership proof is said"
printf 'two\nlines\n' > "$T/pull-owner"
upull "$T/cfg-rpull.json"; rc=$?
check "$rc:$(grep 'me@peer:' "$T/pull.txt" | wc -l | tr -d ' ')" "0:1" \
  "an unreadable SSH hostname answer grants no parent-log fallback"
rm -f "$T/pull-owner"
# A local source supplies its in-folder records only: a record inside its host folder is kept, and the parent
# logs are never copied in (build-review's compare would read <data>/<name> and its copy twice).
mkdir -p "$PU/localpeer/calls"
cp "$RD/build-review.jsonl" "$PU/localpeer/build-review.jsonl"
printf '{"parent": "other-log"}\n' > "$PU/build-review.jsonl"
cp "$RD/review-gate.jsonl" "$PU/review-gate.jsonl"
printf '{"hosts": {"testmac": {"pull": ["%s/localpeer/"]}}}' "$PU" > "$T/cfg-ownpull.json"
upull "$T/cfg-ownpull.json"; rc=$?
check "$rc:$(cmp -s "$RD/build-review.jsonl" "$PU/localpeer/build-review.jsonl" && echo inner):$([ -e "$PU/localpeer/review-gate.jsonl" ] && echo copied || echo absent):$(grep -c 'parent records skipped' "$T/pull.out")" "0:inner:absent:0" \
  "a local source: preserve the supplied loop record, copy no parent log, and say nothing of it"
printf '{"hosts": {"testmac": {"pull": ["me@peer:", "me@peer:."]}}}' > "$T/cfg-nohost.json"
upull "$T/cfg-nohost.json"; rc=$?
check "$rc:$(grep -c 'FAILED the source names no host folder' "$T/pull.out")" "1:2" \
  "a remote spec that names no host folder fails, said, never merged into the data root"
# a record that fails otherwise is said, and the pull, which gates the weekly ratio on the CSVs, still succeeds
printf '#!/bin/sh\ncase "$*" in *review-gate*) echo "rsync: send_files failed to open: Permission denied (13)" >&2; exit 23 ;; esac\nexec "%s" "$@"\n' "$T/pullbin/rsync" > "$T/pullbin2-rsync"
mkdir -p "$T/pullbin2"; mv "$T/pullbin2-rsync" "$T/pullbin2/rsync"; chmod +x "$T/pullbin2/rsync"
cp "$T/pullbin/ssh" "$T/pullbin2/ssh"
rm -f "$T/pull.txt"; USAGE_DATA="$PU" USAGE_CONFIG="$T/cfg-rpull.json" PATH="$T/pullbin2:$PATH" "$B/usage-report" pull > "$T/pull.out" 2>&1; rc=$?
check "$rc" "0" "a record that fails other than missing: the pull still succeeds (the ratio reads the CSVs alone)"
has "$T/pull.out" "pull me@peer:usage/peerhost/ review-gate.jsonl: FAILED rsync: send_files failed to open: Permission denied (13)" "  …and the record's failure is said"
printf '#!/bin/sh\ncase "$*" in *review-gate*) echo "openrsync: error: lstat: review-gate.jsonl: No such file or directory" >&2; exit 1 ;; esac\nexec "%s" "$@"\n' "$T/pullbin/rsync" > "$T/pullbin2/rsync"; chmod +x "$T/pullbin2/rsync"
rm -f "$T/pull.txt"; USAGE_DATA="$PU" USAGE_CONFIG="$T/cfg-rpull.json" PATH="$T/pullbin2:$PATH" "$B/usage-report" pull > "$T/pull.out" 2>&1; rc=$?
check "$rc" "0" "openrsync's exit 1 on a missing record: quiet too"
lacks "$T/pull.out" "FAILED" "  …and nothing reads as failed"
# a yard node or builder host with no <data>/<host>/ folder (holds loop/gate logs in <data>/ and limits.jsonl in home)
printf '{"hosts": {"testmac": {"pull": ["me@node:logs/node1/"]}}}' > "$T/cfg-npull.json"
cat > "$T/pullbin2/rsync" <<SH
#!/bin/sh
printf '%s\n' "\$*" >> "$T/pull.txt"
for a; do src=\$dst; dst=\$a; done
case "\$src" in
  me@node:logs/node1/) echo 'rsync: change_dir "/srv/logs/node1" failed: No such file or directory (2)' >&2; exit 23 ;;
  me@node:logs/build-review.jsonl)
    if [ -e "$T/pull-dial-only" ]; then echo 'rsync: link_stat "build-review.jsonl" failed: No such file or directory (2)' >&2; exit 23; fi
    cp "$RD/build-review.jsonl" "\$dst" ;;
  me@node:logs/review-gate.jsonl) echo 'rsync: link_stat "/srv/logs/review-gate.jsonl" failed: No such file or directory (2)' >&2; exit 23 ;;
  me@node:.local/state/regatta/limits.jsonl) cp "$RL" "\$dst" ;;
  *) exec "$T/pullbin/rsync" "\$@" ;;
esac
exit 0
SH
chmod +x "$T/pullbin2/rsync"
touch "$T/pull-dial-only"
rm -f "$T/pull.txt"; rm -rf "$PU/node1"; USAGE_DATA="$PU" USAGE_CONFIG="$T/cfg-npull.json" PATH="$T/pullbin2:$PATH" "$B/usage-report" pull > "$T/pull.out" 2>&1; rc=$?
check "$rc" "1" "a first pull with no CSV source or review logs but a readable home dial log: fails, holding the ratio"
has "$T/pull.out" "pull me@node:logs/node1/: FAILED" "  …a dial transfer cannot vouch for missing spend"
for declaration in false '"true"'; do
  printf '{"hosts": {"testmac": {"pull": [{"source": "me@node:logs/node1/", "records_only": %s}]}}}' "$declaration" > "$T/cfg-npull.json"
  USAGE_DATA="$PU" USAGE_CONFIG="$T/cfg-npull.json" PATH="$T/pullbin2:$PATH" "$B/usage-report" pull > "$T/pull.out" 2>&1; rc=$?
  check "$rc" "1" "  records_only $declaration grants no missing-CSV exception"
done
printf '{"hosts": {"testmac": {"pull": [{"source": "me@node:logs/node1/", "records_only": true}]}}}' > "$T/cfg-npull.json"
USAGE_DATA="$PU" USAGE_CONFIG="$T/cfg-npull.json" PATH="$T/pullbin2:$PATH" "$B/usage-report" pull > "$T/pull.out" 2>&1; rc=$?
check "$rc:$(test -f "$PU/node1/limit-changes.jsonl" && echo dial)" "0:dial" \
  "an explicitly records-only source may supply just its dial log without CSVs"
rm -f "$T/pull-dial-only"
rm -f "$T/pull.txt"; rm -rf "$PU/node1"; USAGE_DATA="$PU" USAGE_CONFIG="$T/cfg-npull.json" PATH="$T/pullbin2:$PATH" "$B/usage-report" pull > "$T/pull.out" 2>&1; rc=$?
check "$rc:$(cd "$PU/node1" && ls -A | LC_ALL=C sort | tr '\n' ' ')" "0:build-review.jsonl limit-changes.jsonl " \
  "a declared records-only node with no <data>/<host>/ folder (exit 23 missing): ok, and its loop and dial logs still pulled"
has "$T/pull.out" "pull me@node:logs/node1/: ok" "  …reported ok"
lacks "$T/pull.out" "FAILED" "  …with no failure"
# an unmounted share where both <src>/ and every record are missing, or <dest>/calls/ already held CSVs, or mixed SSH warning + Permission denied: fails
cat > "$T/pullbin2/rsync" <<'SH'
#!/bin/sh
echo 'rsync: change_dir "/mnt/nas/usage/deadpeer" failed: No such file or directory (2)' >&2
echo 'rsync error: some files/attrs were not transferred (see previous errors) (code 23) at main.c(1338)' >&2
exit 23
SH
chmod +x "$T/pullbin2/rsync"
printf '{"hosts": {"testmac": {"pull": ["me@peer:/mnt/nas/usage/deadpeer/"]}}}' > "$T/cfg-deadpull.json"
USAGE_DATA="$PU" USAGE_CONFIG="$T/cfg-deadpull.json" PATH="$T/pullbin2:$PATH" "$B/usage-report" pull > "$T/pull.out" 2>&1; rc=$?
check "$rc" "1" "an unmounted share where the folder and every record are missing: fails, holding the weekly ratio"
has "$T/pull.out" "pull me@peer:/mnt/nas/usage/deadpeer/: FAILED" "  …reported FAILED"
mkdir -p "$PU/node1/calls"; cp "$FD/testmac/calls/2026-09-19.csv" "$PU/node1/calls/"
USAGE_DATA="$PU" USAGE_CONFIG="$T/cfg-npull.json" PATH="$T/pullbin2:$PATH" "$B/usage-report" pull > "$T/pull.out" 2>&1; rc=$?
check "$rc" "1" "a peer that previously supplied CSVs whose folder goes missing: fails immediately"
cat > "$T/pullbin2/rsync" <<'SH'
#!/bin/sh
for a; do src=$dst; dst=$a; done
case "$src" in
  *review-gate*)
    echo 'Warning: Identity file /nonexistent/id_ed25519 not accessible: No such file or directory.' >&2
    echo 'rsync: [sender] send_files failed to open "/u/review-gate.jsonl": Permission denied (13)' >&2
    exit 23 ;;
esac
exit 0
SH
chmod +x "$T/pullbin2/rsync"
USAGE_DATA="$PU" USAGE_CONFIG="$T/cfg-rpull.json" PATH="$T/pullbin2:$PATH" "$B/usage-report" pull > "$T/pull.out" 2>&1
has "$T/pull.out" "review-gate.jsonl: FAILED" "an SSH missing-key warning beside Permission denied is never mistaken for a missing source"
touch "$T/pull-fail"; upull "$T/cfg-rpull.json"; rc=$?
check "$rc:$(wc -l < "$T/pull.txt" | tr -d ' ')" "1:1" "a host that does not answer: the pull fails once, its records not tried"
has "$T/pull.out" "pull me@peer:usage/peerhost/: FAILED ssh: connect to host refused" "  …and said"
rm -f "$T/pull-fail"
AD="$T/adata"; mkdir -p "$AD/testmac/calls"; grep -E '^day,|,v[12],' "$FD/testmac/calls/2026-09-19.csv" > "$AD/testmac/calls/2026-09-19.csv"
# and a session-less row of the scope's project, which the push drops too: still every row (the landing review)
grep -E ',v1,' "$FD/testmac/calls/2026-09-19.csv" | head -1 | sed 's/,v1,/,,/' >> "$AD/testmac/calls/2026-09-19.csv"
rm -f "$T/rsync.txt"; CLAUDE_REPOS_JSON="$T/frepos.json" USAGE_DATA="$AD" USAGE_CONFIG="$T/cfg-fpush.json" PATH="$T/stubbin:$PATH" "$B/usage-report" push > "$T/fp.out" 2>&1; rc=$?
check "$rc:$(calls)" "1:0" "every row fenced: refused, the target keeps its copy (a fence that drops all reads the registry wrong)"
has "$T/fp.out" "it fences every row; nothing sent" "  …and says why"
# every row carries a session, each fenced on fence_rows' verdict alone: still refused, on this push and on the
# next, where the saved taint is the CSV's own and vouches for no empty export (the landing review)
AD2="$T/adata2"; mkdir -p "$AD2/testmac/calls"; grep -E '^day,|,v[12],' "$FD/testmac/calls/2026-09-19.csv" > "$AD2/testmac/calls/2026-09-19.csv"
rm -f "$T/rsync.txt"; CLAUDE_REPOS_JSON="$T/frepos.json" USAGE_DATA="$AD2" USAGE_CONFIG="$T/cfg-fpush.json" PATH="$T/stubbin:$PATH" "$B/usage-report" push > "$T/fp2.out" 2>&1; rc=$?
check "$rc:$(calls):$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(len(d["csv_hot"]))' "$AD2/testmac/.pushed-sessions")" "1:0:2" \
  "every session-bearing row fenced by the CSV's verdict alone: refused, the taint saved apart as the CSV's"
rm -f "$T/rsync.txt"; CLAUDE_REPOS_JSON="$T/frepos.json" USAGE_DATA="$AD2" USAGE_CONFIG="$T/cfg-fpush.json" PATH="$T/stubbin:$PATH" "$B/usage-report" push > "$T/fp2.out" 2>&1; rc=$?
check "$rc:$(calls)" "1:0" "  …and the next push, the CSV's saved taint alone: refused again, the target keeps its copy"
# the real rsync into a local target (the third review, 2026-10-28): what a stub cannot show
if ! command -v rsync > /dev/null; then echo "  skip: no rsync here, so the push's mirror cases"; else
MD="$T/mdata"; MT="$T/mtarget/testmac"; mkdir -p "$MD/testmac/calls" "$MT/calls"
printf '{"hosts": {"testmac": {"push": ["%s/"]}}}' "$MT" > "$T/cfg-rpush.json"
rp() { rm -f "$MD/testmac/.pushed"; CLAUDE_REPOS_JSON="$1" USAGE_DATA="$MD" USAGE_CONFIG="$T/cfg-rpush.json" "$B/usage-report" push > "$T/rp.out" 2>&1; }
# one open row whose title is 14 characters and names the scope's repo: `(confidential)` is 14 too
python3 - "$FD/testmac/calls/2026-09-19.csv" "$MD/testmac/calls/2026-09-19.csv" <<'PY2'
import csv, sys
rd = csv.DictReader(open(sys.argv[1], newline=""))
r = next(x for x in rd if x["session"] == "o1")
w = csv.DictWriter(open(sys.argv[2], "w", newline=""), fieldnames=rd.fieldnames)
w.writeheader(); w.writerow(dict(r, title="Tune vault now"))
PY2
rp "$T/no-repos.json"; rc=$?
check "$rc:$(grep -c 'Tune vault now' "$MT/calls/2026-09-19.csv")" "0:1" "real rsync, no registry: the day sent as written"
rp "$T/frepos.json"; rc=$?
check "$rc:$(grep -c 'Tune vault now' "$MT/calls/2026-09-19.csv"):$(grep -c '(confidential)' "$MT/calls/2026-09-19.csv")" "0:0:1" \
  "  the scope made confidential: the 14-character title re-fenced there, though size and mtime are the same"
echo "good copy" > "$MT/calls/2026-09-18.csv"; echo stale > "$MT/calls/._old.csv"; echo stale > "$MT/limits.jsonl"
printf 'day,host\n\377\376\n' > "$MD/testmac/calls/2026-09-18.csv"
rp "$T/frepos.json"; rc=$?
check "$rc:$(cat "$MT/calls/2026-09-18.csv"):$(cd "$MT" && find . -type f | LC_ALL=C sort | tr '\n' ' ')" \
  "0:good copy:./calls/2026-09-18.csv ./calls/2026-09-19.csv " "  a day this host cannot read: the target's last good copy kept, the rest of the mirror as sent"
rm "$MD/testmac/calls/2026-09-19.csv"
rp "$T/frepos.json"; rc=$?
check "$rc:$(cd "$MT" && find . -type f | LC_ALL=C sort | tr '\n' ' ')" "1:./calls/2026-09-18.csv ./calls/2026-09-19.csv " \
  "  nothing readable left to send: refused, the target keeps its copy"
# the source loses its past: a target pushed to before keeps its older days, a first one is mirrored whole
rm -f "$MD/testmac/calls/2026-09-18.csv" "$MD/testmac/.pushed"; cp "$FD/testmac/calls/2026-09-19.csv" "$MD/testmac/calls/2026-09-20.csv"
echo old > "$MT/calls/2026-09-10.csv"
CLAUDE_REPOS_JSON="$T/frepos.json" USAGE_DATA="$MD" USAGE_CONFIG="$T/cfg-rpush.json" "$B/usage-report" push > "$T/rp.out" 2>&1; rc=$?
check "$rc:$(cd "$MT" && find . -type f | LC_ALL=C sort | tr '\n' ' ')" "0:./calls/2026-09-20.csv " "real rsync, a first push: mirrored whole, the older days there gone"
echo old > "$MT/calls/2026-09-10.csv"; echo old > "$MT/calls/2026-09-19.csv"; echo stale > "$MT/calls/2026-09-25.csv"
CLAUDE_REPOS_JSON="$T/frepos.json" USAGE_DATA="$MD" USAGE_CONFIG="$T/cfg-rpush.json" "$B/usage-report" push > "$T/rp.out" 2>&1; rc=$?
check "$rc:$(cd "$MT" && find . -type f | LC_ALL=C sort | tr '\n' ' '):$(cat "$MT/calls/2026-09-10.csv")" "0:./calls/2026-09-10.csv ./calls/2026-09-19.csv ./calls/2026-09-20.csv :old" \
  "  the next push: the days before this host's oldest kept as they were, a later day it no longer has removed"
fi
rm -f "$FD/testmac/.pushed"
fu "$T/frepos.json" render --day 2026-09-19 > "$T/f.out"
check "$(cat "$FR/2026-09-19.md" "$FR/latest.md" "$FR/latest-line.txt" "$T/f.out" | grep -cE "$SECRETS")" "0" \
  "a confidential scope's title, project, skill and agent, its pass run from an open repo, a session in its group folder and an open title naming its repo: in no report file, the line or the log"
has "$FR/2026-09-19.md" "| (confidential) |" "  its project reads (confidential) in the tables"
check "$(grep -cE 'vault-helper|vault-copy|Elsewhere copy' "$FR/2026-09-19.md" "$FR/latest-line.txt" | awk -F: '{s+=$2} END {print s}')" "0" \
  "  an open row's agent holding the scope's word blanked, and a session whose project holds it fenced whole, as the push drops them"
has "$FR/latest-line.txt" "Biggest: (confidential #1), \$7.00" "  and in the line's Biggest, one session's cost (numbered: two fenced sessions never sum)"
has "$FR/2026-09-19.md" "Open harbor work" "  an open scope's session is named as before"
check "$(grep -m1 'in Claude Code and local Cowork' "$FR/2026-09-19.md")" "$(grep -m1 'in Claude Code and local Cowork' "$T/f-open.md")" \
  "  its cost still counts: the headline's total is the unfenced one"
check "$(grep -c '^| finish |' "$FR/2026-09-19.md")" "1" "  a shared skill name stays (the /finish lever reads it)"
fu "$T/ftorn.json" render --day 2026-09-19 > /dev/null
check "$(cat "$FR/2026-09-19.md" "$FR/latest-line.txt" | grep -cE "$SECRETS|Open harbor work")" "0" "a torn registry: every row fenced, the open one too (fails closed)"
fu "$T/frepos.json" numbers --json > "$T/fn.json"; fu "$T/frepos.json" numbers > "$T/fn.txt"
check "$(cat "$T/fn.json" "$T/fn.txt" | grep -cE "$SECRETS")" "0" "numbers: no confidential name, the review gate's branch included"
check "$(python3 -c "import json; d=json.load(open('$T/fn.json')); print(d['scope_passes'], d['branch_quality']['without_worker']['n'])")" \
  "{'(confidential)': {'sessions': 2, 'usd': 0.75}} 1" "  the scope's pass counted as (confidential), the branch counted"
check "$(fu "$T/frepos.json" numbers --json --scope s-hidden | python3 -c 'import json,sys; print(json.load(sys.stdin)["scope_passes"])')" \
  "{'s-hidden': {'sessions': 2, 'usd': 0.75}}" "  --scope names that scope's own pass (knowledge-numbers passes it)"
check "$(fu "$T/ftorn.json" numbers --json --scope s-hidden | python3 -c 'import json,sys; print(json.load(sys.stdin)["scope_passes"])')" \
  "{'(confidential)': {'sessions': 2, 'usd': 0.75}}" "  a torn registry: no scope named, even its own"

echo "the reports rule: a confidential scope's own report in its node, a count per scope in the global (confidential-reach S3)"
# The same day's calls with a scratch projects folder (the core's regatta/projects), so the scope's
# anchor, its first repo, is a folder here: lab/vault.
cp -R "$T/config" "$T/fconfig"; mkdir -p "$T/fconfig/regatta" "$T/fproj/lab/vault"; printf '%s\n' "$T/fproj" > "$T/fconfig/regatta/projects"
NODE="$T/fproj/lab/vault/reports/usage"
python3 "$T/fdata.py" "$FD"   # without the scratch folder's row: its slug is the other projects folder's
fs() { REGATTA_CONFIG="$T/fconfig" fu "$@"; }
fs "$T/frepos.json" render --day 2026-09-19 > "$T/fs.out"
check "$(cat "$FR/2026-09-19.md" "$FR/latest.md" "$FR/latest-line.txt" "$T/fs.out" | grep -cE "$SECRETS")" "0" "the global report, the line and the log still name nothing of the scope"
has "$FR/2026-09-19.md" "| s-open | 30 |" "  By scope: an open scope by name, its three rows' calls (the pass run from it included)"
has "$FR/2026-09-19.md" "| (confidential scope 1) | 30 | 10k | 3k | \$7.50" "  a confidential scope counted by its place, never its name (two rows of v1, one of v2)"
has "$FR/2026-09-19.md" "| (confidential) | 10 |" "  the group folder's row: fenced, of no known scope"
has "$FR/2026-09-19.md" "| opus-5-5 · high |" "  cost per model stays"
has "$FR/2026-09-19.md" "| cli · claude-code · testmac |" "  and per host"
has "$T/fs.out" "confidential scope 1: its report written in its node" "  the log says it, by number"
for f in 2026-09-19.md latest.md; do [ -f "$NODE/$f" ] && echo "  ok   the node holds $f" || { echo "  FAIL the node lacks $f"; fails=$((fails+1)); }; done
has "$NODE/2026-09-19.md" "# Claude usage — 2026-09-19, scope s-hidden" "  its report is the scope's, named"
has "$NODE/2026-09-19.md" "Secret vault tuning" "  its sessions by title"
has "$NODE/2026-09-19.md" "| vault-deploy |" "  its own skill"
has "$NODE/2026-09-19.md" "**\$7.50" "  its total is its own rows' (7.00 + 0.50)"
check "$(grep -cE "Open harbor work|Group folder chat|Fix the vault deploy" "$NODE/2026-09-19.md")" "0" "  no other row: an open session, the group folder's, the pass run from an open repo"
check "$(ls "$FR" | grep -c s-hidden)$(find "$T/fproj" -name '*.md' | grep -vc "^$NODE/")" "00" "  nothing of it outside the node"
rm -rf "$T/fproj/lab/vault/reports"; mkdir -p "$T/outside"; ln -s "$T/outside" "$T/fproj/lab/vault/reports"
fs "$T/frepos.json" render --day 2026-09-19 > "$T/fs.out"
check "$(ls "$T/outside" | wc -l | tr -d ' ')" "0" "a reports folder linked out of the node: nothing written through it"
has "$T/fs.out" "resolves outside its node — refused" "  said, by number"
rm -f "$T/fproj/lab/vault/reports"; rm -rf "$T/fproj/lab/vault"
fs "$T/frepos.json" render --day 2026-09-19 > "$T/fs.out"
has "$T/fs.out" "its node is not on this Mac" "an anchor not checked out here: no report, said"
check "$(find "$T/fproj" -type f | wc -l | tr -d ' ')" "0" "  and nothing written in its place"
mkdir -p "$T/fproj/lab/vault"
git -C "$T/fproj/lab/vault" init -q 2>/dev/null
mkdir -p "$NODE"; : > "$T/outside/sink.md"; ln -s "$T/outside/sink.md" "$NODE/latest.md"
fs "$T/frepos.json" render --day 2026-09-19 > "$T/fs.out"
check "$(wc -c < "$T/outside/sink.md" | tr -d ' ')" "0" "a latest.md linked out of the node: replaced, never written through"
has "$NODE/latest.md" "scope s-hidden" "  and the node's own latest.md holds the report"
check "$(git -C "$T/fproj/lab/vault" status --porcelain | wc -l | tr -d ' ')" "0" "the node's reports are ignored in the anchor's checkout (sync.py reads untracked files as dirt)"
rm -rf "$T/fproj/lab/vault"; mkdir -p "$T/fproj/lab/vault"
fs "$T/ftorn.json" render --day 2026-09-19 > "$T/fs.out"
has "$T/fs.out" "the registry cannot be read — no confidential scope's report written" "a torn registry: no node report"
check "$(find "$T/fproj" -type f | wc -l | tr -d ' ')" "0" "  none written"
check "$(grep -c '^| (confidential) |' "$FR/2026-09-19.md")" "4" "  the global fences every row: the project, scope, skill and agent tables one (confidential) row each"
lacks "$FR/2026-09-19.md" "| s-open |" "  no scope named either"

echo "the fence: an open-quoted row of a confidential scope's glob names nothing (cr-s3 review)"
# lab/vault2 matches the scope's glob but is not registered, so the core quotes it
check "$(CLAUDE_REPOS_JSON="$T/frepos.json" load "$PM/bin/usage-report" ur 'ur.fence_rows([{"project": "lab/vault2", "title": "t lab/vault2", "skill": "vault2-deploy", "agent": "vault2-agent", "session": "s1", "cost": 1}], lambda p: "quote")[0]' | grep -c 'vault2')" "0" "a glob member the registry does not list: project and title blanked, not only the scope"

echo "the fence: a branch row made in a confidential checkout keeps that project (trim-usage-key landing review)"
# sx works in an open repo, then `cd`s into a confidential checkout for one call on its own branch; the
# split row once took the key's first call's project (harbor), so the push sent the confidential branch name
XD="$T/xdata"; mkdir -p "$XD/cc/-proj" "$XD/data/testmac/calls" "$XD/out"
cat > "$XD/fx.py" <<'PY'
import json, sys
D = sys.argv[1]
def a(ts, req, sid, cwd, branch):
    return json.dumps({"type": "assistant", "timestamp": ts, "requestId": req, "sessionId": sid, "cwd": cwd, "gitBranch": branch,
        "message": {"model": "claude-opus-5-5", "usage": {"input_tokens": 1000, "output_tokens": 1000}}}) + "\n"
H, V = "/Users/x/projects/harbor/.claude/worktrees/a", "/Users/x/projects/lab/vault/.claude/worktrees/c"
open(f"{D}/cc/-proj/sx.jsonl", "w").write(a("2026-09-19T17:00:00Z", "x1", "sx", H, "claude/x/2026-09-19-harbor-a")
    + a("2026-09-19T17:01:00Z", "x2", "sx", H, "claude/x/2026-09-19-harbor-a")
    + a("2026-09-19T17:10:00Z", "x3", "sx", V, "claude/x/2026-09-19-contract-draft"))
open(f"{D}/cc/-proj/so.jsonl", "w").write(a("2026-09-19T17:20:00Z", "o1", "so", H, "claude/x/2026-09-19-harbor-b"))
PY
python3 "$XD/fx.py" "$XD"
USAGE_CC="$XD/cc" USAGE_ARCHIVE="$XD/none" USAGE_DATA="$XD/data" "$B/usage-report" collect --days 3 > /dev/null
check "$(python3 -c 'import csv,sys; print(sorted((r["session"], r["project"], r["branch"].rpartition("-")[2]) for r in csv.DictReader(open(sys.argv[1]))))' "$XD/data/testmac/calls/2026-09-19.csv")" \
  "[('so', 'harbor', 'b'), ('sx', 'harbor', 'a'), ('sx', 'lab/vault', 'draft')]" "collect: each branch row takes its own calls' project"
check "$(CLAUDE_REPOS_JSON="$T/frepos.json" load "$B/usage-report" ur "ur.push_copy(Path('$XD/data/testmac'), Path('$XD/out'))"):$(cut -d, -f4 "$XD/out/calls/2026-09-19.csv" | tr '\n' ' '):$(grep -c 'contract' "$XD/out/calls/2026-09-19.csv")" \
  "(2, [], 0, []):session so :0" "  push: the session is fenced whole (both its rows dropped), its confidential branch name never leaves"

echo "the fence's floor: a short member key part is matched as a token, never a substring (trim-usage-key)"
SD="$T/sdata"; SR="$T/sfence/reports"; mkdir -p "$SD/testmac/calls"
printf '{"repos": {"lab/ab": {}, "harbor": {}, "harborx": {}}, "scopes": {"s-hidden": {"repos": ["lab/*"], "confidential": true}, "qz": {"repos": ["harborx"], "confidential": true}, "s-open": {"repos": ["harbor"]}}}\n' > "$T/srepos.json"
python3 - "$SD/testmac/calls/2026-09-19.csv" <<'PY'
import csv, sys
F = ["day", "host", "source", "session", "title", "project", "model", "effort", "skill", "agent", "entry", "calls", "input", "output",
     "cache_read", "cache_write_5m", "cache_write_1h", "calls_over_200k", "calls_over_400k", "cost", "first", "last", "account", "branch"]
def row(session, title, project, agent, branch, cost):
    return {"day": "2026-09-19", "host": "testmac", "source": "claude-code", "session": session, "title": title, "project": project,
            "model": "claude-opus-5-5", "effort": "high", "skill": "", "agent": agent, "entry": "cli", "calls": 10, "input": 0, "output": 1000,
            "cache_read": 0, "cache_write_5m": 0, "cache_write_1h": 0, "calls_over_200k": 0, "calls_over_400k": 0, "cost": cost,
            "first": "2026-09-19T17:00:00Z", "last": "2026-09-19T18:00:00Z", "account": "", "branch": branch}
w = csv.DictWriter(open(sys.argv[1], "w", newline=""), fieldnames=F); w.writeheader()
w.writerow(row("o1", "Tabs layout", "harbor", "main", "claude/x/2026-09-19-fabric-work", 1.0))   # "ab" inside words only
w.writerow(row("o2", "Fix ab deploy", "harbor", "main", "claude/x/2026-09-19-ab-fix", 0.5))      # "ab" as a token
w.writerow(row("o3", "Open helper", "harbor", "ab-helper", "", 0.25))
w.writerow(row("o4", "Open copy", "/elsewhere/ab", "main", "", 0.2))                              # an open path ending in it
w.writerow(row("v1", "Secret ab work", "lab/ab", "main", "", 2.0))
w.writerow(row("o5", "Aqzb notes", "harbor", "main", "", 0.1))                                    # a short scope name: still a substring
w.writerow(row("", "No session", "/elsewhere/ab", "main", "", 0.1))                               # a row of no session in such a path
PY
rm -f "$T/rsync.txt"; CLAUDE_REPOS_JSON="$T/srepos.json" USAGE_DATA="$SD" USAGE_CONFIG="$T/cfg-fpush.json" PATH="$T/stubbin:$PATH" "$B/usage-report" push > "$T/sp.out" 2>&1
check "$(python3 -c 'import csv,sys; print(" ".join("%s=%s/%s/%s" % (r["session"], r["title"], r["agent"], r["branch"]) for r in csv.DictReader(open(sys.argv[1]))))' "$T/sent/calls/2026-09-19.csv")" \
  "o1=Tabs layout/main/claude/x/2026-09-19-fabric-work o2=(confidential)/main/ o3=Open helper/(confidential)/ o5=(confidential)/main/" \
  "push: a member key's short last part inside other words left alone, as a token blanked; a short scope name blanked as a substring; the scope's rows, an open path ending in it and a session-less row there dropped"
CLAUDE_REPOS_JSON="$T/srepos.json" USAGE_DATA="$SD" USAGE_LOCAL_REPORTS="$SR" USAGE_PUBLISH= USAGE_NOW=2026-09-20T09:00:00-07:00 "$B/usage-report" render --day 2026-09-19 > /dev/null
check "$(grep -cE 'Fix ab deploy|ab-helper|/elsewhere/ab|Open copy|Secret ab work|lab/ab|Aqzb|No session' "$SR/2026-09-19.md")" "0" "render: the same names fenced in the global report"
has "$SR/2026-09-19.md" "Tabs layout" "  and the open title holding the letters inside a word still named"
check "$(CLAUDE_REPOS_JSON="$T/srepos.json" load "$B/usage-report" ur 'sorted(ur.floor_parts())')" "['ab']" \
  "  the words under the floor (matched as tokens only): here the member key's last part alone; its full key stays a substring"

echo "render — the trim line (self-tuning S5): the night's verdict, one line, fenced as trim's collect is"
if [ -f "$B/../lib/trimlib.py" ]; then
PJ=$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import find_core; sys.path.insert(0, find_core.hooks()); import common; print(common.PROJECTS)' "$B/../lib")
verdict() {  # verdict <root/host> <repo> <at> <refused, a JSON list>: the file `trim verdict --night --write` leaves
  mkdir -p "$1/trim/$(basename "$2")/coding"
  printf '{"at": "%s", "refused": %s, "jobs": [{"job": "finisher", "arm": "sonnet:medium", "call": "no move"}], "alarms": [], "repo": "%s", "vertical": "coding"}\n' \
    "$3" "$4" "$PJ/$2" > "$1/trim/$(basename "$2")/coding/verdict.json"
}
# the night ran on another Mac: its folder, as `pull` copies it into <data>
verdict "$FD/nighthost" harbor 2026-09-19T06:00+00:00 '["floor breached by 1 outcome(s): harbor#5"]'
fu "$T/no-repos.json" render --day 2026-09-19 > /dev/null
check "$(grep -c '^- \*\*Trim:\*\*' "$FR/2026-09-19.md")" "1" "one trim line in the headline"
has "$FR/2026-09-19.md" "- **Trim:** harbor coding (09-19): refused — floor breached by 1 outcome(s): harbor#5." "  a refused verdict from the host pull copied here: its first reason"
verdict "$FD/nighthost" harbor 2026-09-01T06:00+00:00 '[]'
fu "$T/no-repos.json" render --day 2026-09-19 > /dev/null
has "$FR/2026-09-19.md" "- **Trim:** harbor coding (09-01, stale: 19 days old): finisher sonnet:medium no move." "  a verdict the night has not renewed: its calls, marked stale"
verdict "$T/logdir/testmac" lab/vault 2026-09-19T06:00+00:00 '[]'   # this Mac's own night, in the core's log dir
fu "$T/frepos.json" render --day 2026-09-19 > /dev/null
has "$FR/2026-09-19.md" "; 1 not named (a confidential scope's, or the registry unreadable)." "  a confidential scope's verdict: counted, not named"
check "$(grep '^- \*\*Trim' "$FR/2026-09-19.md" | grep -c 'vault')" "0" "    its repo nowhere in the line"
fu "$T/ftorn.json" render --day 2026-09-19 > /dev/null
has "$FR/2026-09-19.md" "- **Trim:** 2 not named (a confidential scope's, or the registry unreadable)." "  a torn registry: none named (fails closed)"
# a verdict from a Mac whose home folder is not this one's, no key: a path no scope can match is not named
rm -rf "$T/logdir/testmac"; mkdir -p "$FD/nighthost/trim/vault/coding"
printf '{"at": "2026-09-19T06:00+00:00", "refused": [], "jobs": [], "alarms": [], "repo": "/elsewhere/projects/lab/vault", "vertical": "coding"}\n' > "$FD/nighthost/trim/vault/coding/verdict.json"
fu "$T/no-repos.json" render --day 2026-09-19 > /dev/null
has "$FR/2026-09-19.md" "; 1 not named (a confidential scope's, or the registry unreadable)." "  another Mac's absolute path, no key: counted, not named"
check "$(grep '^- \*\*Trim' "$FR/2026-09-19.md" | grep -c 'vault')" "0" "    its repo nowhere in the line"
rm -rf "$FD/nighthost"
# the same from that Mac's worktree (S6's sixth landing review): the core's repo_key keys a worktree outside the
# projects folder as its checkout, so `repo_key(key) == key` no longer told "outside this Mac's projects folder"
mkdir -p "$FD/nighthost/trim/vault/coding"
printf '{"at": "2026-09-19T06:00+00:00", "refused": [], "jobs": [], "alarms": [], "repo": "/elsewhere/projects/lab/vault/.claude/worktrees/w", "vertical": "coding"}\n' > "$FD/nighthost/trim/vault/coding/verdict.json"
fu "$T/no-repos.json" render --day 2026-09-19 > /dev/null
has "$FR/2026-09-19.md" "- **Trim:** 1 not named (a confidential scope's, or the registry unreadable)." "  another Mac's worktree path, no key: counted, not named"
check "$(grep '^- \*\*Trim' "$FR/2026-09-19.md" | grep -cE 'vault|[: ]w coding')" "0" "    its repo nowhere in the line"
rm -rf "$FD/nighthost" "$T/logdir/testmac"
else echo "  skip  plumb's trim is not here (the public twin, until trim S8)"; fi

echo "export — a node's one fenced folder of what trim reads, and the tick's hourly pull (trim-node-usage)"
# A node named after its confidential scope (s-hidden-node), its records beside its data: an open repo's rows (harbor)
# and a confidential one's (lab/vault) in every source trim reads. Each row goes by its own repo; the host's own name
# in a row is no fence word.
XD="$T/xdata"; XW="$T/xweekly"; NP="$T/noproj"; XH=s-hidden-node; XO="$XD/export/$XH"
mkdir -p "$XD/$XH/calls" "$XW/run-seed-runs"
printf 'day,host,source,session,title,project,model,effort,skill,agent,entry,calls,input,output,cache_read,cache_write_5m,cache_write_1h,calls_over_200k,calls_over_400k,cost,first,last,account,branch\n' > "$XD/$XH/calls/2026-09-19.csv"
printf '2026-09-19,%s,claude-code,x-open,build alpha,harbor,claude-opus-5-5,high,,,cli,1,0,0,0,0,0,0,0,1.5,2026-09-19T10:00:00Z,2026-09-19T11:00:00Z,,claude/n/2026-09-19-alpha\n' "$XH" >> "$XD/$XH/calls/2026-09-19.csv"
printf '2026-09-19,%s,claude-code,x-shut,build beta,lab/vault,claude-opus-5-5,high,,,cli,1,0,0,0,0,0,0,0,2.5,2026-09-19T10:00:00Z,2026-09-19T11:00:00Z,,claude/n/2026-09-19-beta\n' "$XH" >> "$XD/$XH/calls/2026-09-19.csv"
cat > "$T/xrows.py" <<'PY'
import json, sys
XW, XD, NP, XH = sys.argv[1:5]
row = lambda repo, **k: json.dumps(dict({"ts": "2026-09-19T10:00:00Z", "host": XH, "primary": repo, "model": "claude-opus-5-5",
                                         "arm": "opus-high"}, **k))
open(XW + "/builder-rotation.jsonl", "w").write("\n".join([
    row(NP + "/harbor", session="x-open", branch="claude/n/2026-09-19-alpha", title="run on " + XH),
    row(NP + "/lab/vault", session="x-shut", branch="claude/n/2026-09-19-beta"),
    row(NP + "/harbor", session="x-said", branch="claude/n/2026-09-19-gamma", confidential=True),
    row(NP + "/harbor", session="x-word", branch="claude/n/2026-09-19-vault-notes"),
    row("", session="x-none", branch="claude/n/2026-09-19-delta"),
    "not json"]) + "\n")
open(XW + "/finisher-rotation.jsonl", "w").write(row(NP + "/harbor", session="f-open", branch="claude/n/2026-09-19-alpha") + "\n"
                                                 + row(NP + "/lab/vault", session="f-shut", branch="claude/n/2026-09-19-beta") + "\n")
open(XD + "/review-gate.jsonl", "w").write(json.dumps({"repo": NP + "/harbor/.claude/worktrees/alpha", "project": "harbor", "branch": "claude/n/2026-09-19-alpha"}) + "\n"
                                          + json.dumps({"repo": NP + "/lab/vault", "project": "lab/vault", "branch": "claude/n/2026-09-19-beta"}) + "\n")
for s, repo in (("x-open", NP + "/harbor"), ("x-shut", NP + "/lab/vault")):
    json.dump({"session": s, "repo": repo, "branch": "claude/n/2026-09-19-" + s, "topic": s, "started": 1790000000, "pid": 4242,
               "wt": repo + "/.claude/worktrees/" + s, "model": "claude-opus-5-5", "effort_run": "high"}, open("%s/run-seed-runs/%s.json" % (XW, s), "w"))
H = lambda b, repo: "== Sat Sep 19 10:00:00 PDT 2026 dispatch %s (claude-opus-5-5 high) in %s" % (b, repo)
open(XW + "/2026-09-19-dispatch-alpha.log", "w").write("\n".join([
    "a line before any header", H("claude/n/2026-09-19-alpha", NP + "/harbor"),
    "== builder coin: opus-high:4 — claude-opus-5-5 high", "some noise the run printed",
    "== started: claude/n/2026-09-19-alpha, session 11111111-2222-3333-4444-555555555555",
    H("claude/n/2026-09-19-beta", NP + "/lab/vault"),
    "== started: claude/n/2026-09-19-beta, session 66666666-2222-3333-4444-555555555555"]) + "\n")
PY
python3 "$T/xrows.py" "$XW" "$XD" "$NP" "$XH"
xr() { CLAUDE_REPOS_JSON="${XR:-$T/frepos.json}" USAGE_HOST=$XH USAGE_DATA="$XD" USAGE_WEEKLY="$XW" USAGE_RENDER=0 USAGE_CONFIG="$T/none.json" "$B/usage-report" "$@"; }
xr export > "$T/x.out" 2>&1; check "$?" 0 "export: exit 0"
has "$T/x.out" "export $XH: 1 day file(s), 1 builder, 1 finisher and 1 gate row(s), 1 run record(s), 1 dispatch log(s)" "  …each source's open rows counted"
check "$(python3 -c 'import json,sys; print([json.loads(l)["session"] for l in open(sys.argv[1])])' "$XO/builder-rotation.jsonl")" "['x-open']" \
  "  the builder rows: the open repo's alone (not a confidential repo's, one its writer called confidential, one naming a fence word, one with no repo)"
check "$(python3 -c 'import json,sys; print([json.loads(l)["session"] for l in open(sys.argv[1])])' "$XO/finisher-rotation.jsonl")" "['f-open']" "  the finisher rows: the open one"
check "$(python3 -c 'import json,sys; print([json.loads(l)["project"] for l in open(sys.argv[1])])' "$XO/review-gate.jsonl")" "['harbor']" "  the gate rows: the open one"
check "$(ls "$XO/runs")" "x-open.json" "  the run records: the open one"
check "$(python3 -c 'import json,sys; print(sorted(json.load(open(sys.argv[1]))))' "$XO/runs/x-open.json")" "['branch', 'effort_run', 'model', 'repo', 'session', 'started', 'topic']" \
  "    with the keys trim reads (the effort a run was sent among them), never its pid or worktree path"
check "$(tr '\n' '|' < "$XO/dispatch/2026-09-19-dispatch-alpha.log" | sed 's/session [0-9a-f-]\{36\}/session <sid>/')" \
  "== Sat Sep 19 10:00:00 PDT 2026 dispatch claude/n/2026-09-19-alpha (claude-opus-5-5 high) in $NP/harbor|== builder coin: opus-high:4 — claude-opus-5-5 high|== started: claude/n/2026-09-19-alpha, session <sid>|" \
  "  the dispatch log: the open run's lines trim reads, nothing before a header, no noise, not the confidential run"
check "$(cut -d, -f4 "$XO/calls/2026-09-19.csv" | tr '\n' ' ')" "session x-open " "  the day CSV: the open session's row, as the push fences it"
check "$(grep -rliE 'vault|x-shut|f-shut' "$XO" | wc -l | tr -d ' ')" "0" "  no confidential repo, session or word anywhere in the folder"
check "$(grep -c "$XH" "$XO/builder-rotation.jsonl")" "1" "  the host's own name kept: it names the node, not its scope"
# a mirror: a source gone since takes its file out of the export
rm "$XW/run-seed-runs/x-open.json"; : > "$XO/runs/.x-open.json.999"
xr export > /dev/null 2>&1
check "$(ls -A "$XO" | tr '\n' ' ')" "builder-rotation.jsonl calls dispatch finisher-rotation.jsonl review-gate.jsonl " "  a record gone here leaves the export, its folder and a scratch file too"
# a registry that does not read writes nothing, and the last export stands
cp "$XO/builder-rotation.jsonl" "$T/x-last"
XR="$T/ftorn.json" xr export > "$T/x.out" 2>&1; check "$?" 1 "a torn registry: exit 1"
has "$T/x.out" "export: REFUSED" "  …REFUSED"
cmp -s "$XO/builder-rotation.jsonl" "$T/x-last"; check "$?" 0 "  …and the last export stands as it was"
# the node's job: `tick --export`, on a tick that does not render
rm -rf "$XO"; xr tick --export > "$T/x.out" 2>&1
check "$(ls "$XO" | tr '\n' ' ')" "builder-rotation.jsonl calls dispatch finisher-rotation.jsonl review-gate.jsonl " "tick --export writes the export"
rm -rf "$XO"; xr tick > /dev/null 2>&1
check "$(ls -d "$XO" 2>/dev/null)" "" "  a plain tick writes none"
# the build review's fence cases, from fresh records: a glob over a key `repos` does not list, an agy header after an
# open run, a fence word that reaches past the host's own name, and day files holding the scope's sessions alone
python3 "$T/xrows.py" "$XW" "$XD" "$NP" "$XH"
printf '{"repos": {"harbor": {}}, "scopes": {"s-hidden": {"repos": ["lab/*"], "confidential": true}, "s-open": {"repos": ["harbor"]}}}\n' > "$T/frepos-unlisted.json"
XR="$T/frepos-unlisted.json" xr export > "$T/x.out" 2>&1; check "$?" 0 "a scope's glob over a key the registry's repos lack: exit 0"
check "$(python3 -c 'import json,sys; print(sorted(json.loads(l)["session"] for l in open(sys.argv[1])))' "$XO/builder-rotation.jsonl")" "['x-open', 'x-word']" \
  "  its repo's rows stay here all the same (each scope judged alone), whatever words the fence then reads"
check "$(ls "$XO/runs")" "x-open.json" "  …and its run record"
{ printf '== Sat Sep 19 11:00:00 PDT 2026 dispatch claude/n/2026-09-19-alpha (claude-opus-5-5 high) in %s/harbor\n' "$NP"
  printf '== started: claude/n/2026-09-19-alpha, session 11111111-2222-3333-4444-555555555555\n'
  printf '== Sat Sep 19 12:00:00 PDT 2026 dispatch claude/n/2026-09-19-gamma (agy, through harness) in %s/lab/vault\n' "$NP"
  printf '== builder coin: argon-high:2 — argon-high high\n'
  printf '== started: claude/n/2026-09-19-gamma, session 99999999-2222-3333-4444-555555555555\n'; } > "$XW/2026-09-19-dispatch-agy.log"
xr export > /dev/null 2>&1
check "$(tr '\n' '|' < "$XO/dispatch/2026-09-19-dispatch-agy.log" | sed 's/session [0-9a-f-]\{36\}/session <sid>/')" \
  "== Sat Sep 19 11:00:00 PDT 2026 dispatch claude/n/2026-09-19-alpha (claude-opus-5-5 high) in $NP/harbor|== started: claude/n/2026-09-19-alpha, session <sid>|" \
  "an agy header (which trim's header pattern does not read) ends the open run before it: its lines stay here"
rm -f "$XW/2026-09-19-dispatch-agy.log"
printf '{"repos": {"harbor": {}, "s-hidden-node-tools": {}}, "scopes": {"s-hidden": {"repos": ["s-hidden-node-tools"], "confidential": true}}}\n' > "$T/frepos-host.json"
python3 - "$XW" "$NP" "$XH" <<'PY2'
import json, sys
XW, NP, XH = sys.argv[1:4]
row = lambda s, title: json.dumps({"ts": "2026-09-19T10:00:00Z", "host": XH, "primary": NP + "/harbor", "model": "claude-opus-5-5",
                                   "arm": "opus-high", "session": s, "branch": "claude/n/2026-09-19-" + s, "title": title})
open(XW + "/builder-rotation.jsonl", "w").write(row("h-own", "run on " + XH) + "\n" + row("h-past", "port " + XH + "-tools fix") + "\n")
PY2
XR="$T/frepos-host.json" xr export > /dev/null 2>&1
check "$(python3 -c 'import json,sys; print([json.loads(l)["session"] for l in open(sys.argv[1])])' "$XO/builder-rotation.jsonl")" "['h-own']" \
  "a fence word inside the host's own name is no hit; one that reaches past it (a member key extending the name) still is"
# the landing review's: the host's name excuses only as a whole token, a screen line rides only under its own run's
# header, and the global report fences a host name holding a confidential word
python3 - "$XW" "$NP" "$XH" <<'PY7'
import json, sys
XW, NP, XH = sys.argv[1:4]
row = lambda s, title: json.dumps({"ts": "2026-09-19T10:00:00Z", "host": XH, "primary": NP + "/harbor", "model": "claude-opus-5-5",
                                   "arm": "opus-high", "session": s, "branch": "claude/n/2026-09-19-" + s, "title": title})
open(XW + "/builder-rotation.jsonl", "w").write(row("h-own", "run on " + XH) + "\n" + row("h-glued", XH + "ic ledger") + "\n")
PY7
XR="$T/frepos-host.json" xr export > /dev/null 2>&1
check "$(python3 -c 'import json,sys; print([json.loads(l)["session"] for l in open(sys.argv[1])])' "$XO/builder-rotation.jsonl")" "['h-own']" \
  "the host's name inside a longer word excuses nothing"
cat > "$T/xland.py" <<'PY8'
import importlib.machinery as m, importlib.util as u, sys, tempfile
from pathlib import Path
sp = u.spec_from_loader("ur", m.SourceFileLoader("ur", sys.argv[1])); ur = u.module_from_spec(sp); sp.loader.exec_module(ur)
NP = sys.argv[2]
log = Path(tempfile.mkdtemp(dir=sys.argv[3])) / "d.log"
log.write_text(
    "== Sat Sep 19 10:00:00 PDT 2026 dispatch claude/n/2026-09-19-beta (claude-opus-5-5 high) in %s/lab/vault\n"
    "== Sat Sep 19 10:00:30 PDT 2026 dispatch claude/n/2026-09-19-beta (claude-sonnet-5-5 high) in %s/harbor\n"
    "== claude 4242, session 99999999-2222-3333-4444-555555555555, screen run-vault-beta, Remote Control\n"
    "== claude 4243, session 11111111-2222-3333-4444-555555555555, screen run-harbor-beta, Remote Control\n" % (NP, NP))
judge = (lambda r: r.endswith("/harbor"), lambda t: True)
print(" ".join(l.split("session ")[1][:8] for l in ur.export_dlog(log, judge) if "session " in l))
rows = [{"host": "s-hidden-node", "project": "harbor", "title": "t", "skill": "", "agent": "", "branch": "", "session": "a",
         "scope": ""}]
fence = lambda *p: "quote"
a = ur.fence_rows([dict(r) for r in rows], fence)[0]["host"]
b = ur.fence_rows([dict(r) for r in rows], fence, hosts=True)[0]["host"]
print(a, "|", b)
PY8
check "$(CLAUDE_REPOS_JSON="$T/frepos.json" python3 "$T/xland.py" "$B/usage-report" "$NP" "$T" 2>&1 | head -1)" "" \
  "another run's screen line under an open header (two runs of one topic): it and the rest stay here"
check "$(CLAUDE_REPOS_JSON="$T/frepos-host.json" python3 "$T/xland.py" "$B/usage-report" "$NP" "$T" 2>&1 | tail -1)" "s-hidden-node | (confidential host)" \
  "the global report's rows (hosts=True) fence a host name holding a confidential word; the push's keep it"
python3 "$T/xrows.py" "$XW" "$XD" "$NP" "$XH"
XD2="$T/xdata2"; mkdir -p "$XD2/$XH/calls"   # its own day file: the tick above re-collected XD's
printf 'day,host,source,session,title,project,model,effort,skill,agent,entry,calls,input,output,cache_read,cache_write_5m,cache_write_1h,calls_over_200k,calls_over_400k,cost,first,last,account,branch\n' > "$XD2/$XH/calls/2026-09-19.csv"
printf '2026-09-19,%s,claude-code,x-shut,build beta,lab/vault,claude-opus-5-5,high,,,cli,1,0,0,0,0,0,0,0,2.5,2026-09-19T10:00:00Z,2026-09-19T11:00:00Z,,claude/n/2026-09-19-beta\n' "$XH" >> "$XD2/$XH/calls/2026-09-19.csv"
CLAUDE_REPOS_JSON="$T/frepos.json" USAGE_HOST=$XH USAGE_DATA="$XD2" USAGE_WEEKLY="$XW" USAGE_RENDER=0 USAGE_CONFIG="$T/none.json" "$B/usage-report" export > "$T/x.out" 2>&1
check "$?" 0 "day files holding the scope's sessions alone: no refusal (the registry read)"
check "$(ls "$XD2/export/$XH" | tr '\n' ' ')" "builder-rotation.jsonl dispatch finisher-rotation.jsonl runs " "  …the records go, the day files stay here"
# the second build review's cases: an absolute glob over a checkout outside the projects folder, a short fence part
# at the start of a line in a gate row's text, a header glued to an unterminated line, another run's start line under
# an open header, and the node's branches, which hold its own name, kept in its day CSVs
python3 "$T/xrows.py" "$XW" "$XD" "$NP" "$XH"
python3 - "$XW" "$XD" "$NP" "$XH" <<'PY3'
import json, os, sys
XW, XD, NP, XH = sys.argv[1:5]
row = lambda s, repo: json.dumps({"ts": "2026-09-19T10:00:00Z", "host": XH, "primary": repo, "model": "claude-opus-5-5",
                                  "arm": "opus-high", "session": s, "branch": "claude/n/2026-09-19-" + s})
open(XW + "/builder-rotation.jsonl", "w").write(row("x-open", NP + "/harbor") + "\n" + row("x-abs", os.path.dirname(NP) + "/outside/srv/conf/ledgerx") + "\n")
gate = lambda b, text: json.dumps({"repo": NP + "/harbor", "project": "harbor", "branch": "claude/n/2026-09-19-" + b, "findings": text})
open(XD + "/review-gate.jsonl", "w").write(gate("g-line", "line one\nab is the thing") + "\n" + gate("g-word", "about the abc case") + "\n")
PY3
printf '{"repos": {"harbor": {}, "lab/ab": {}}, "scopes": {"s-abs": {"repos": ["%s/outside/srv/conf/*"], "confidential": true}, "s-short": {"repos": ["lab/ab"], "confidential": true}}}\n' "$T" > "$T/frepos-abs.json"
XR="$T/frepos-abs.json" xr export > "$T/x.out" 2>&1; check "$?" 0 "a confidential scope's absolute glob: exit 0"
check "$(python3 -c 'import json,sys; print([json.loads(l)["session"] for l in open(sys.argv[1])])' "$XO/builder-rotation.jsonl")" "['x-open']" \
  "  a checkout its glob takes, outside the projects folder, stays here"
check "$(python3 -c 'import json,sys; print([json.loads(l)["branch"][-6:] for l in open(sys.argv[1])])' "$XO/review-gate.jsonl")" "['g-word']" \
  "  a short fence part that starts a line of a gate row's text is a hit; one inside a longer word is not"
{ printf '== Sat Sep 19 11:00:00 PDT 2026 dispatch claude/n/2026-09-19-alpha (claude-opus-5-5 high) in %s/harbor\n' "$NP"
  printf '== started: claude/n/2026-09-19-other, session 77777777-2222-3333-4444-555555555555\n'
  printf '== started: claude/n/2026-09-19-alpha, session 11111111-2222-3333-4444-555555555555\n'
  printf 'a tail with no newline== Sat Sep 19 12:00:00 PDT 2026 dispatch claude/n/2026-09-19-beta (claude-opus-5-5 high) in %s/lab/vault\n' "$NP"
  printf '== builder coin: opus-high:2 — claude-opus-5-5 high\n'
  printf '== started: claude/n/2026-09-19-beta, session 66666666-2222-3333-4444-555555555555\n'; } > "$XW/2026-09-19-dispatch-glued.log"
xr export > /dev/null 2>&1
check "$(tr '\n' '|' < "$XO/dispatch/2026-09-19-dispatch-glued.log" | sed 's/session [0-9a-f-]\{36\}/session <sid>/')" \
  "== Sat Sep 19 11:00:00 PDT 2026 dispatch claude/n/2026-09-19-alpha (claude-opus-5-5 high) in $NP/harbor|== started: claude/n/2026-09-19-alpha, session <sid>|" \
  "a header glued to a line ends the open run, and a start line for another branch stays here"
rm -f "$XW/2026-09-19-dispatch-glued.log"
XD3="$T/xdata3"; mkdir -p "$XD3/$XH/calls"
printf 'day,host,source,session,title,project,model,effort,skill,agent,entry,calls,input,output,cache_read,cache_write_5m,cache_write_1h,calls_over_200k,calls_over_400k,cost,first,last,account,branch\n' > "$XD3/$XH/calls/2026-09-19.csv"
printf '2026-09-19,%s,claude-code,x-open,finish on %s,harbor,claude-opus-5-5,high,,,cli,1,0,0,0,0,0,0,0,1.5,2026-09-19T10:00:00Z,2026-09-19T11:00:00Z,,claude/%s/2026-09-19-alpha\n' "$XH" "$XH" "$XH" >> "$XD3/$XH/calls/2026-09-19.csv"
CLAUDE_REPOS_JSON="$T/frepos.json" USAGE_HOST=$XH USAGE_DATA="$XD3" USAGE_WEEKLY="$XW" USAGE_RENDER=0 USAGE_CONFIG="$T/none.json" "$B/usage-report" export > /dev/null 2>&1
check "$(cut -d, -f5,24 "$XD3/export/$XH/calls/2026-09-19.csv" | tr -d '\r' | sed -n 2p)" "finish on $XH,claude/$XH/2026-09-19-alpha" \
  "the export's day CSV keeps a branch and a title that hold the host's own name (the push would blank them)"
# the node's tick collects the last day again at most hourly (`.collected-hour`), so the night has its day CSVs
xt() { CLAUDE_REPOS_JSON="$T/frepos.json" USAGE_HOST=$XH USAGE_DATA="$XD3" USAGE_WEEKLY="$XW" USAGE_RENDER=0 USAGE_CONFIG="$T/none.json" USAGE_NOW="$1" "$B/usage-report" tick --export > "$T/xt.out" 2>&1; }
hat() { python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["at"][11:16])' "$XD3/$XH/.collected-hour" 2>/dev/null; }
xt 2026-09-20T09:00:00-07:00; check "$(hat)" "09:00" "tick --export: the day's first collect stamps the hour"
xt 2026-09-20T09:40:00-07:00; check "$(hat)" "09:00" "  within the hour: no second collect"
xt 2026-09-20T10:01:00-07:00; check "$(hat)" "10:01" "  an hour on: the last day collected again"
CLAUDE_REPOS_JSON="$T/frepos.json" USAGE_HOST=$XH USAGE_DATA="$XD3" USAGE_WEEKLY="$XW" USAGE_RENDER=0 USAGE_CONFIG="$T/none.json" USAGE_NOW=2026-09-20T12:00:00-07:00 "$B/usage-report" tick > /dev/null 2>&1
check "$(hat)" "10:01" "  a plain tick never does"
# round 2's: a confidential run's tail glued to an open header, an umbrella scope listed before a confidential glob,
# and a registry torn after the export's first read
python3 "$T/xrows.py" "$XW" "$XD" "$NP" "$XH"
{ printf '== Sat Sep 19 10:00:00 PDT 2026 dispatch claude/n/2026-09-19-beta (claude-opus-5-5 high) in %s/lab/vault\n' "$NP"
  printf '== started: claude/n/2026-09-19-beta, session 66666666-2222-3333-4444-555555555555\n'
  printf 'client ACME ledger figures left unterminated== Sat Sep 19 11:00:00 PDT 2026 dispatch claude/n/2026-09-19-alpha (claude-opus-5-5 high) in %s/harbor\n' "$NP"
  printf '== started: claude/n/2026-09-19-alpha, session 11111111-2222-3333-4444-555555555555\n'; } > "$XW/2026-09-19-dispatch-tail.log"
xr export > /dev/null 2>&1
check "$(tr '\n' '|' < "$XO/dispatch/2026-09-19-dispatch-tail.log" | sed 's/session [0-9a-f-]\{36\}/session <sid>/')" \
  "== Sat Sep 19 11:00:00 PDT 2026 dispatch claude/n/2026-09-19-alpha (claude-opus-5-5 high) in $NP/harbor|== started: claude/n/2026-09-19-alpha, session <sid>|" \
  "a run's unterminated tail glued to an open header stays here: the header leaves from its match on"
rm -f "$XW/2026-09-19-dispatch-tail.log"
printf '{"repos": {"harbor": {}}, "scopes": {"all": {"repos": ["*"]}, "s-hidden": {"repos": ["lab/*"], "confidential": true}}}\n' > "$T/frepos-umbrella.json"
XD4="$T/xdata4"; mkdir -p "$XD4/$XH/calls"
printf 'day,host,source,session,title,project,model,effort,skill,agent,entry,calls,input,output,cache_read,cache_write_5m,cache_write_1h,calls_over_200k,calls_over_400k,cost,first,last,account,branch\n' > "$XD4/$XH/calls/2026-09-19.csv"
printf '2026-09-19,%s,claude-code,x-open,build alpha,harbor,claude-opus-5-5,high,,,cli,1,0,0,0,0,0,0,0,1.5,2026-09-19T10:00:00Z,2026-09-19T11:00:00Z,,claude/n/2026-09-19-alpha\n' "$XH" >> "$XD4/$XH/calls/2026-09-19.csv"
printf '2026-09-19,%s,claude-code,x-shut,ledger build,lab/vault,claude-opus-5-5,high,,,cli,1,0,0,0,0,0,0,0,2.5,2026-09-19T10:00:00Z,2026-09-19T11:00:00Z,,claude/n/2026-09-19-beta\n' "$XH" >> "$XD4/$XH/calls/2026-09-19.csv"
CLAUDE_REPOS_JSON="$T/frepos-umbrella.json" USAGE_HOST=$XH USAGE_DATA="$XD4" USAGE_WEEKLY="$XW" USAGE_RENDER=0 USAGE_CONFIG="$T/none.json" "$B/usage-report" export > /dev/null 2>&1
check "$(cut -d, -f4 "$XD4/export/$XH/calls/2026-09-19.csv" | tr -d '\r' | tr '\n' ' ')" "session x-open " \
  "an umbrella scope before a confidential glob: the glob's repo's day rows stay here, as its records do"
cat > "$T/xtear.py" <<'PY4'
import importlib.machinery as m, importlib.util as u, sys
from pathlib import Path
sp = u.spec_from_loader("ur", m.SourceFileLoader("ur", sys.argv[1])); ur = u.module_from_spec(sp); sp.loader.exec_module(ur)
c = {"data": Path(sys.argv[2]), "host": sys.argv[3], "weekly": Path(sys.argv[4])}
X = c["data"] / "export" / c["host"]
ur.cmd_export(c)
before = sorted(str(p.relative_to(X)) for p in X.rglob("*") if p.is_file())
orig, n = ur.common.read_registry, {"i": 0}
def torn_after_first(path=None):
    n["i"] += 1
    return (None, True) if n["i"] >= 2 else orig(path)
ur.common.read_registry = torn_after_first
ok = ur.cmd_export(c)
print(ok, bool(before) and before == sorted(str(p.relative_to(X)) for p in X.rglob("*") if p.is_file()))
PY4
check "$(CLAUDE_REPOS_JSON="$T/frepos.json" USAGE_HOST=$XH USAGE_DATA="$XD" USAGE_WEEKLY="$XW" USAGE_RENDER=0 USAGE_CONFIG="$T/none.json" python3 "$T/xtear.py" "$B/usage-report" "$XD" "$XH" "$XW" 2>&1 | tail -1)" \
  "False True" "a registry torn after the export's first read: refused, and the last export stands whole"
cat > "$T/xtear1.py" <<'PY5'
import importlib.machinery as m, importlib.util as u, sys
from pathlib import Path
sp = u.spec_from_loader("ur", m.SourceFileLoader("ur", sys.argv[1])); ur = u.module_from_spec(sp); sp.loader.exec_module(ur)
c = {"data": Path(sys.argv[2]), "host": sys.argv[3], "weekly": Path(sys.argv[4])}
X = c["data"] / "export" / c["host"]
ls = lambda: sorted((str(p.relative_to(X)), p.read_bytes()) for p in X.rglob("*") if p.is_file())
ur.cmd_export(c)
before, orig, bad = ls(), ur.common.read_registry, []
for k in range(1, 30):
    n = {"i": 0}
    def one_torn(path=None, k=k):
        n["i"] += 1
        return (None, True) if n["i"] == k else orig(path)
    ur.common.read_registry = one_torn
    ur.cmd_export(c)
    if ls() != before:
        bad.append(k)
    ur.common.read_registry = orig
    ur.cmd_export(c)
print(bool(before), bad)
PY5
check "$(CLAUDE_REPOS_JSON="$T/frepos.json" USAGE_HOST=$XH USAGE_DATA="$XD" USAGE_WEEKLY="$XW" USAGE_RENDER=0 USAGE_CONFIG="$T/none.json" python3 "$T/xtear1.py" "$B/usage-report" "$XD" "$XH" "$XW" 2>&1 | tail -1)" \
  "True []" "a registry torn at any one of the export's reads, each in turn: the export is refused or the same, never emptied (round 3)"
# the build review's cap: a scope_registry() read torn inside the fence's own build, the export's one parse whole:
# the fence comes from that parse (gather_fence's reg), so the confidential day row still stays here
cat > "$T/xtear2.py" <<'PY6'
import importlib.machinery as m, importlib.util as u, sys
from pathlib import Path
sp = u.spec_from_loader("ur", m.SourceFileLoader("ur", sys.argv[1])); ur = u.module_from_spec(sp); sp.loader.exec_module(ur)
c = {"data": Path(sys.argv[2]), "host": sys.argv[3], "weekly": Path(sys.argv[4])}
ur.common.scope_registry = lambda path=None: ({}, {})
ur.cmd_export(c)
f = c["data"] / "export" / c["host"] / "calls" / "2026-09-19.csv"
print(" ".join(l.split(",")[3] for l in f.read_text().splitlines()[1:]) if f.is_file() else "none")
PY6
rm -rf "$XD4/export"
check "$(CLAUDE_REPOS_JSON="$T/frepos.json" USAGE_HOST=$XH USAGE_DATA="$XD4" USAGE_WEEKLY="$XW" USAGE_RENDER=0 USAGE_CONFIG="$T/none.json" python3 "$T/xtear2.py" "$B/usage-report" "$XD4" "$XH" "$XW" 2>&1 | tail -1)" \
  "x-open" "a scope_registry() read torn inside the fence's build: the confidential day row stays here (the cap's gap 1)"
# collect reads each login dir's own projects/ (a node's may be no link: round 3), one root per real folder
mkdir -p "$T/lr/cc" "$T/lr/acct-a/projects" "$T/lr/acct-b" "$T/lr/arch"; ln -s "$T/lr/cc" "$T/lr/acct-b/projects"
check "$(python3 -c '
import importlib.machinery as m, importlib.util as u, sys
from pathlib import Path
sp = u.spec_from_loader("ur", m.SourceFileLoader("ur", sys.argv[1])); ur = u.module_from_spec(sp); sp.loader.exec_module(ur)
L = Path(sys.argv[2])
print([str(p.relative_to(L)) for p in ur.transcript_roots({"claude_projects": L / "cc", "accounts": [L / "acct-a", L / "acct-b"], "archive": L / "arch"})])' "$B/usage-report" "$T/lr")" \
  "['cc', 'acct-a/projects', 'arch']" "collect's roots: a login dir's own projects/ read, one linked to ~/.claude's not read twice"

# the project label on any host: a checkout under this HOME's projects folder reads as its key, a worktree as its checkout
# (a node: its projects folder is HOME's)
check "$(HOME="$T/h" python3 -c '
import importlib.machinery as m, importlib.util as u, sys
from pathlib import Path
sp = u.spec_from_loader("ur", m.SourceFileLoader("ur", sys.argv[1])); ur = u.module_from_spec(sp); sp.loader.exec_module(ur)
ur.common.PROJECTS = Path(sys.argv[2]) / "projects"
print(ur.project_of(sys.argv[2] + "/projects/harbor/.claude/worktrees/x"), ur.project_of("/Users/x/projects/dock/yard"))' "$B/usage-report" "$T/h")" \
  "harbor dock/yard" "project_of: this HOME's checkout and a Mac's, by their keys"

# the tick's pull: on a tick that does not render, at most hourly, failed or not; a host with no pull does nothing
mkdir -p "$T/pullbin" "$T/pulldata"
printf '#!/bin/sh\nprintf "%%s\\n" "$*" >> "$(dirname "$0")/../pull.txt"\n[ -e "$(dirname "$0")/../pull-fail" ] && exit 12\nexit 0\n' > "$T/pullbin/rsync"; chmod +x "$T/pullbin/rsync"
printf '{"hosts": {"testmac": {"pull": ["me@node:usage/export/node/"]}}}' > "$T/cfg-pull.json"
pt() { USAGE_DATA="${PDX:-$T/pulldata}" USAGE_RENDER=0 USAGE_CONFIG="${PC:-$T/cfg-pull.json}" USAGE_NOW="$1" PATH="$T/pullbin:$PATH" "$B/usage-report" tick > "$T/pt.out" 2>&1; }
# one source rsync per host pulled (a source ends in its folder's slash), failed or not: the staged merge after it
# and a record fetched beside it are other lines
pulls() { if [ -f "$T/pull.txt" ]; then grep -c 'me@[^ ]*/ ' "$T/pull.txt"; else echo 0; fi; }
merges() { grep -e '--checksum' "$T/pull.txt" | sed 's|[^ ]*/usage-pull-[^/]*/|<incoming>/|g'; }
rm -f "$T/pull.txt"   # the pull cases above leave theirs
pt 2026-09-20T09:00:00-07:00
check "$(pulls)" "1" "a tick that does not render pulls each host it names"
has "$T/pt.out" "pull me@node:usage/export/node/: ok" "  …and says so"
check "$(merges | sed -n 1p):$(wc -l < "$T/pull.txt" | tr -d ' ')" "-a --exclude=.publish-secret* --timeout=30 -e ssh -o BatchMode=yes -o ConnectTimeout=10 --checksum --delete <incoming>/node/ $T/pulldata/node/:2" \
  "  …staged, then into <data>/<host>/ with --checksum and, for an export source, --delete; nothing fetched beside it"
pt 2026-09-20T09:40:00-07:00; check "$(pulls)" "1" "within the hour: no pull"
touch "$T/pull-fail"; pt 2026-09-20T10:01:00-07:00; check "$(pulls)" "2" "an hour on: pulls again"
has "$T/pt.out" "pull me@node:usage/export/node/: FAILED" "  …a failure is its line, never the tick's"
pt 2026-09-20T10:30:00-07:00; check "$(pulls)" "2" "  …and a failed pull waits its hour too"
rm -f "$T/pull-fail"
PDX="$T/pulldata2" PC="$T/none.json" pt 2026-09-20T12:00:00-07:00; check "$(pulls)" "2" "a host with no pull: no pull"
check "$(ls -A "$T/pulldata2/testmac" 2>/dev/null | grep -c '^\.pulled$')" "0" "  …and no pull marker"
# pull's flags per source (D2): an export source gets --delete too (after `:` or `/`, trailing slash or not); a plain
# host folder gets --checksum alone; a source naming this host or export itself is refused
rm -f "$T/pull.txt"
printf '{"hosts": {"testmac": {"pull": ["me@node:export/node", "me@peer:usage/peer/"]}}}' > "$T/cfg-pull-flags.json"
USAGE_DATA="$T/pulldata" USAGE_CONFIG="$T/cfg-pull-flags.json" PATH="$T/pullbin:$PATH" "$B/usage-report" pull > "$T/pf.out" 2>&1; rc=$?
check "$rc:$(pulls)" "0:2" "pull: export and plain sources both run"
check "$(merges | sed -n 1p)" "-a --exclude=.publish-secret* --timeout=30 -e ssh -o BatchMode=yes -o ConnectTimeout=10 --checksum --delete <incoming>/node/ $T/pulldata/node/" \
  "  an export right after a colon without a trailing slash: --checksum --delete, trailing slash added"
check "$(merges | sed -n 2p)" "-a --exclude=.publish-secret* --timeout=30 -e ssh -o BatchMode=yes -o ConnectTimeout=10 --checksum <incoming>/peer/ $T/pulldata/peer/" \
  "  a plain host folder (not under export/): --checksum alone, no --delete"
rm -f "$T/pull.txt"
printf '{"hosts": {"testmac": {"pull": ["me@peer:usage/testmac/", "me@node:usage/export/"]}}}' > "$T/cfg-pull-bad.json"
USAGE_DATA="$T/pulldata" USAGE_CONFIG="$T/cfg-pull-bad.json" PATH="$T/pullbin:$PATH" "$B/usage-report" pull > "$T/pbad.out" 2>&1; rc=$?
check "$rc:$(pulls)" "1:0" "pull: a source naming this host or export itself is refused, no rsync"
has "$T/pbad.out" "REFUSED — a source must end in another host's folder name" "  …and says why"
# an export is all the puller reads of a node: no parent or home record, even where the node's ssh name matches
rm -f "$T/pull.txt"; printf 'node\n' > "$T/pull-owner"
printf '{"hosts": {"testmac": {"pull": ["me@node:usage/export/node/"]}}}' > "$T/cfg-pull-own.json"
USAGE_DATA="$T/pulldata" USAGE_CONFIG="$T/cfg-pull-own.json" PATH="$T/pullbin:$PATH" "$B/usage-report" pull > "$T/pown.out" 2>&1; rc=$?
check "$rc:$(wc -l < "$T/pull.txt" | tr -d ' '):$(grep -c 'jsonl' "$T/pull.txt")" "0:2:0" \
  "pull: an export source whose host answers to its name still takes no parent or home record"
rm -f "$T/pull-owner"
if ! command -v rsync > /dev/null; then echo "  skip: no rsync here, so the pull's mirror cases"; else
python3 "$T/xrows.py" "$XW" "$XD" "$NP" "$XH"
XD5="$T/xdata5"; PD3="$T/pulldata3"; PL="$T/plain/peer"; mkdir -p "$XD5/$XH/calls" "$PD3/peer" "$PL/calls"
printf 'day,host,source,session,title,project,model,effort,skill,agent,entry,calls,input,output,cache_read,cache_write_5m,cache_write_1h,calls_over_200k,calls_over_400k,cost,first,last,account,branch\n' > "$XD5/$XH/calls/2026-09-19.csv"
printf '2026-09-19,%s,claude-code,x-open,Tune vault now,harbor,claude-opus-5-5,high,,,cli,1,0,0,0,0,0,0,0,1.5,2026-09-19T10:00:00Z,2026-09-19T11:00:00Z,,claude/n/2026-09-19-alpha\n' "$XH" >> "$XD5/$XH/calls/2026-09-19.csv"
cp "$XD5/$XH/calls/2026-09-19.csv" "$PL/calls/2026-09-19.csv"
printf 'kept\n' > "$PD3/peer/limits.jsonl"
CLAUDE_REPOS_JSON="$T/no-repos.json" USAGE_HOST=$XH USAGE_DATA="$XD5" USAGE_WEEKLY="$XW" USAGE_RENDER=0 USAGE_CONFIG="$T/none.json" "$B/usage-report" export > /dev/null 2>&1
printf '{"hosts": {"testmac": {"pull": ["%s/export/%s/", "%s/"]}}}' "$XD5" "$XH" "$PL" > "$T/cfg-rpull.json"
USAGE_DATA="$PD3" USAGE_CONFIG="$T/cfg-rpull.json" "$B/usage-report" pull > /dev/null 2>&1; rc=$?
check "$rc:$(test -f "$PD3/$XH/runs/x-shut.json" && echo yes):$(grep -c 'Tune vault now' "$PD3/$XH/calls/2026-09-19.csv")" "0:yes:1" \
  "real rsync pull, before the scope is confidential: the export's run record and 14-char title arrive"
CLAUDE_REPOS_JSON="$T/frepos.json" USAGE_HOST=$XH USAGE_DATA="$XD5" USAGE_WEEKLY="$XW" USAGE_RENDER=0 USAGE_CONFIG="$T/none.json" "$B/usage-report" export > /dev/null 2>&1
python3 -c 'import os, sys; p = sys.argv[1]; st = os.stat(p); s = open(p).read().replace("Tune vault now", "(confidential)"); open(p, "w").write(s); os.utime(p, (st.st_atime, st.st_mtime))' "$PL/calls/2026-09-19.csv"
USAGE_DATA="$PD3" USAGE_CONFIG="$T/cfg-rpull.json" "$B/usage-report" pull > /dev/null 2>&1; rc=$?
check "$rc:$(test -e "$PD3/$XH/runs/x-shut.json" && echo stale || echo gone):$(grep -c 'Tune vault now' "$PD3/$XH/calls/2026-09-19.csv"):$(grep -c '(confidential)' "$PD3/$XH/calls/2026-09-19.csv")" \
  "0:gone:0:1" "  the scope made confidential: the dropped run record is deleted and the same-size, same-mtime blanked row is updated"
check "$(grep -c 'Tune vault now' "$PD3/peer/calls/2026-09-19.csv"):$(grep -c '(confidential)' "$PD3/peer/calls/2026-09-19.csv"):$(cat "$PD3/peer/limits.jsonl")" \
  "0:1:kept" "  a plain host's pull updates the same-size row (--checksum) and keeps files the source lacks (no --delete)"
fi

# landing review (round 4): a pulled node's confidential host name fenced in numbers, share and fail-closed render;
# a non-claude/* dispatch header ends the open run before it; parent folders above unlisted or absolute confidential
# globs stay here; and overlapping or prefix short fence tokens never hide behind the host's own name
HD="$T/hdata"; HR="$T/hreports"; mkdir -p "$HD/$XH/calls" "$HD/other-sec-node/calls" "$HD/testmac/calls"
printf '{"repos": {"harbor": {}}, "scopes": {"s-hidden": {"repos": ["lab/*"], "confidential": true}, "other-sec": {"repos": ["other/*"], "confidential": true}, "s-open": {"repos": ["harbor"]}}}\n' > "$T/frepos-two.json"
printf '{"shares": [{"project": "harbor", "warn": 10}]}\n' > "$T/cfg-hshare.json"
for pair in "$XH:s-open-a:30.0" "other-sec-node:s-open-b:20.0" "testmac:s-open-c:10.0"; do
  h=${pair%%:*}; rest=${pair#*:}; sid=${rest%%:*}; cost=${rest#*:}
  printf 'day,host,source,session,title,project,model,effort,skill,agent,entry,calls,input,output,cache_read,cache_write_5m,cache_write_1h,calls_over_200k,calls_over_400k,cost,first,last,account,branch\n' > "$HD/$h/calls/2026-09-19.csv"
  printf '2026-09-19,%s,claude-code,%s,Open harbor build,harbor,claude-opus-5-5,high,,,cli,1,0,0,0,0,0,0,0,%s,2026-09-19T10:00:00Z,2026-09-19T11:00:00Z,,claude/n/2026-09-19-alpha\n' "$h" "$sid" "$cost" >> "$HD/$h/calls/2026-09-19.csv"
done
hu() { CLAUDE_REPOS_JSON="$1" USAGE_DATA="$HD" USAGE_LOCAL_REPORTS="$HR" USAGE_PUBLISH= USAGE_CONFIG="$T/cfg-hshare.json" USAGE_NOW=2026-09-20T09:00:00-07:00 "$B/usage-report" "${@:2}"; }
hu "$T/frepos-two.json" numbers --json > "$T/hn.json"
hu "$T/frepos-two.json" numbers > "$T/hn.txt"
hu "$T/frepos-two.json" numbers --json --scope other-sec > "$T/hn-other.json"
hu "$T/frepos-two.json" numbers --json --scope s-hidden > "$T/hn-own.json"
check "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["by_host"])' "$T/hn.json")" "{'(confidential host)': 50.0, 'testmac': 10.0}" \
  "numbers: pulled confidential node host names sum under (confidential host), open host kept"
check "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["by_host"])' "$T/hn-other.json")" "{'(confidential host)': 50.0, 'testmac': 10.0}" \
  "  --scope names no confidential node host in by_host either"
check "$(cat "$T/hn.json" "$T/hn.txt" "$T/hn-other.json" "$T/hn-own.json" | grep -cE 's-hidden-node|other-sec-node')" "0" \
  "  no confidential node host in numbers text or JSON"
hu "$T/frepos-two.json" share --cwd /Users/x/projects/harbor > "$T/hshare.txt"
has "$T/hshare.txt" "hosts (confidential host), testmac)" "share: pulled confidential node host names fenced in tier_check's line"
check "$(grep -cE 's-hidden-node|other-sec-node' "$T/hshare.txt")" "0" "  no confidential node host in share"
hu "$T/ftorn.json" render --day 2026-09-19 > /dev/null
has "$HR/2026-09-19.md" "hosts: (confidential host))." "a torn registry: render fences every host name too"
check "$(cat "$HR/2026-09-19.md" "$HR/latest.md" "$HR/latest-line.txt" | grep -cE 's-hidden-node|other-sec-node|Open harbor build')" "0" \
  "  neither the pulled node host nor the open title in any report file"
check "$(hu "$T/ftorn.json" numbers --json | python3 -c 'import json,sys; print(json.load(sys.stdin)["by_host"])')" "{'(confidential host)': 60.0}" \
  "  and numbers fences every host when the registry is torn"
check "$(hu "$T/ftorn.json" share --cwd /Users/x/projects/harbor)" "" "  and share emits nothing when the registry is torn"
REGATTA_CONFIG="$T/oconfig" hu "$T/no-repos.json" render --day 2026-09-19 > /dev/null
has "$HR/2026-09-19.md" "hosts: (confidential host))." "no registry beside the overlay: render fails closed on rows and hosts"
check "$(cat "$HR/2026-09-19.md" "$HR/latest.md" "$HR/latest-line.txt" | grep -cE 's-hidden-node|other-sec-node|Open harbor build')" "0" \
  "  neither the pulled node host nor the open title in any report file without a registry beside the overlay"
check "$(REGATTA_CONFIG="$T/oconfig" hu "$T/no-repos.json" numbers --json | python3 -c 'import json,sys; print(json.load(sys.stdin)["by_host"])')" "{'(confidential host)': 60.0}" \
  "  and numbers fences every host without a registry beside the overlay"
check "$(REGATTA_CONFIG="$T/oconfig" hu "$T/no-repos.json" share --cwd /Users/x/projects/harbor)" "" \
  "  and share emits nothing without a registry beside the overlay"
# a confidential scope's node folder that does not read: its name is not in the words, so numbers and share fence every
# host, as the render's fence_rows does (the build review)
NC="$T/nconfig"; mkdir -p "$NC/regatta" "$NC/wharf-runs/nodes/gs"; cp "$T/config/regatta/projects" "$NC/regatta/projects"
cp "$T/config/regatta/log-dir" "$NC/regatta/log-dir"   # numbers reads common.LOG_DIR as well as USAGE_DATA
printf 'gs\n' > "$NC/wharf-runs/nodes/gs/name"; printf 'gs-node\n' > "$NC/wharf-runs/nodes/gs/ssh"; ln -s "$T/nowhere" "$NC/wharf-runs/nodes/gs/scope"
ND="$T/ndata"; mkdir -p "$ND/gs-agent/calls"
# qz-sealed, this and the export cases' confidential scope: a scope name is a fence word matched inside any text, and
# their record rows and Codex threads carry this suite's temp path. Named `zz` until 2026-11-28, they failed on a Linux
# runner whose temp path held "zz" (plumb-export-red): a fixture's name is one no runner's path is likely to hold
printf 'day,host,source,session,title,project,model,effort,skill,agent,entry,calls,input,output,cache_read,cache_write_5m,cache_write_1h,calls_over_200k,calls_over_400k,cost,first,last,account,branch\n2026-09-19,gs-agent,claude-code,s-gs,Open build,harbor,claude-opus-5-5,high,,,cli,1,0,0,0,0,0,0,0,7.0,2026-09-19T10:00:00Z,2026-09-19T11:00:00Z,,claude/n/2026-09-19-gs\n' > "$ND/gs-agent/calls/2026-09-19.csv"
printf '{"repos": {"harbor": {}, "lab/vault": {}}, "scopes": {"qz-sealed": {"repos": ["lab/vault"], "confidential": true}}}\n' > "$T/frepos-gs.json"
nu() { REGATTA_CONFIG="$NC" CLAUDE_REPOS_JSON="$T/frepos-gs.json" USAGE_DATA="$ND" USAGE_LOCAL_REPORTS="$HR" USAGE_PUBLISH= USAGE_CONFIG="$T/cfg-hshare.json" USAGE_NOW=2026-09-20T09:00:00-07:00 "$B/usage-report" "$@"; }
check "$(nu numbers --json | python3 -c 'import json,sys; print(json.load(sys.stdin)["by_host"])')" "{'(confidential host)': 7.0}" \
  "numbers: a confidential node folder that does not read fences every host name"
check "$(nu share --cwd /Users/x/projects/harbor | grep -c gs-agent)" "0" "  and share names no such host"
# a node whose dotted ssh alias holds no word of its scope's: its short name (tend's mirror folder, the host's own) is the
# scope's too, compared whole, so a host it is only a part of stays named
FC="$T/fconfig"; mkdir -p "$FC/regatta" "$FC/wharf-runs/nodes/keep"; cp "$NC/regatta/"* "$FC/regatta/"
printf 'qz-sealed\n' > "$FC/wharf-runs/nodes/keep/scope"; printf 'agent@fort_box.example.net\n' > "$FC/wharf-runs/nodes/keep/ssh"
FD="$T/fdata"
for h in fort-box Fort_box.example fort-box2; do
  mkdir -p "$FD/$h/calls"; sed "s/gs-agent/$h/; s/s-gs/s-$h/" "$ND/gs-agent/calls/2026-09-19.csv" > "$FD/$h/calls/2026-09-19.csv"
done
check "$(NC="$FC" ND="$FD" nu numbers --json | python3 -c 'import json,sys; print(sorted(x for x in json.load(sys.stdin)["by_host"].items() if x[0] != "testmac"))')" "[('(confidential host)', 14.0), ('fort-box2', 7.0)]" \
  "numbers: a confidential node's short name is fenced, by its dotted user@ alias; a longer name holding it is not"

printf '{"repos": {"app": {}}, "scopes": {"s-open": {"repos": ["app"]}, "s-hidden": {"repos": ["lab/*"], "confidential": true}}}\n' > "$T/frepos-app.json"
{ printf '== Sat Sep 19 10:00:00 PDT 2026 dispatch claude/n/2026-09-19-tidy (claude-opus-5-5 high) in %s/app\n' "$NP"
  printf '== started: claude/n/2026-09-19-tidy, session 11111111-2222-3333-4444-555555555555\n'
  printf '== Sat Sep 19 10:05:00 PDT 2026 dispatch main (claude-opus-5-5 high) in %s/lab/app\n' "$NP"
  printf '== claude 101, session 22222222-2222-2222-2222-222222222222, screen run-app-tidy, Remote Control\n'; } > "$XW/2026-09-19-dispatch-start.log"
XR="$T/frepos-app.json" xr export > /dev/null 2>&1
check "$(tr '\n' '|' < "$XO/dispatch/2026-09-19-dispatch-start.log" | sed 's/session [0-9a-f-]\{36\}/session <sid>/'):$(grep -c '22222222' "$XO/dispatch/2026-09-19-dispatch-start.log")" \
  "== Sat Sep 19 10:00:00 PDT 2026 dispatch claude/n/2026-09-19-tidy (claude-opus-5-5 high) in $NP/app|== started: claude/n/2026-09-19-tidy, session <sid>|:0" \
  "a dispatch --start header on a non-claude/* branch ends the open run before it: its confidential session line stays here"
rm -f "$XW/2026-09-19-dispatch-start.log"

cat > "$T/xr4.py" <<'PY9'
import importlib.machinery as m, importlib.util as u, json, os, subprocess, sys
from pathlib import Path
UR, T, NP = sys.argv[1:4]
os.makedirs(NP + "/lab/vault", exist_ok=True)
os.makedirs(T + "/outside/srv/conf/ledgerx", exist_ok=True)
os.makedirs(T + "/outside/open", exist_ok=True)
def load_ur(reg_path):
    os.environ["CLAUDE_REPOS_JSON"] = reg_path
    sp = u.spec_from_loader("ur", m.SourceFileLoader("ur", UR)); mod = u.module_from_spec(sp); sp.loader.exec_module(mod)
    return mod
r_rel = T + "/r4-rel.json"
Path(r_rel).write_text(json.dumps({"repos": {"harbor": {}}, "scopes": {"s-hidden": {"repos": ["lab/*"], "confidential": True}}}))
ur = load_ur(r_rel)
rok, _ = ur.export_judge("node-x")
# never "~/projects": the suite runs on the real HOME, and a folder above a glob entry is held only where a match
# exists under it (entry_holds), so its verdict would read that home's disk
print([rok(x) for x in ("lab", NP + "/lab", NP, os.path.realpath(NP), "lab/vault", "harbor")])
r_abs = T + "/r4-abs.json"
Path(r_abs).write_text(json.dumps({"repos": {"harbor": {}}, "scopes": {"s-abs": {"repos": [T + "/outside/srv/conf/*"], "confidential": True}}}))
ur = load_ur(r_abs)
rok, _ = ur.export_judge("node-x")
print([rok(x) for x in (T + "/outside/srv/conf", T + "/outside/srv", T + "/outside", os.path.realpath(T + "/outside/srv"),
                        T + "/outside/srv/conf/ledgerx", "harbor", T + "/outside/open")])
r_ov = T + "/r4-ov.json"
Path(r_ov).write_text(json.dumps({"repos": {"harbor": {}, "lab/a-b": {}, "lab/b-c": {}},
                                  "scopes": {"s-hidden": {"repos": ["lab/a-b", "lab/b-c"], "confidential": True}}}))
ur = load_ur(r_ov)
_, tok = ur.export_judge("node-a-b")
print(tok("fix node-a-b"), tok("fix node-a-b-c"))
r_pre = T + "/r4-pre.json"
Path(r_pre).write_text(json.dumps({"repos": {"harbor": {}, "lab/a": {}, "lab/a-b": {}},
                                   "scopes": {"s-hidden": {"repos": ["lab/a", "lab/a-b"], "confidential": True}}}))
code = ("import importlib.machinery as m, importlib.util as u, sys; "
        "sp = u.spec_from_loader('ur', m.SourceFileLoader('ur', sys.argv[1])); mod = u.module_from_spec(sp); sp.loader.exec_module(mod); "
        "_, tok = mod.export_judge('node-a'); print(tok('fix node-a'), tok('fix node-a-b'))")
seeds = {subprocess.check_output([sys.executable, "-c", code, UR],
         env=dict(os.environ, CLAUDE_REPOS_JSON=r_pre, PYTHONHASHSEED=str(s)), text=True).strip() for s in range(6)}
print(sorted(seeds))
PY9
out_r4=$(python3 "$T/xr4.py" "$B/usage-report" "$T" "$NP" 2>&1)
check "$(echo "$out_r4" | sed -n 1p)" "[False, False, False, False, False, True]" \
  "export_judge repo_ok: parent and group folders above an unlisted confidential glob stay here"
check "$(echo "$out_r4" | sed -n 2p)" "[False, False, False, False, False, True, True]" \
  "  …and above an absolute confidential glob outside the projects folder (both normpath and realpath)"
check "$(echo "$out_r4" | sed -n 3p)" "True False" \
  "fence_spans: overlapping hyphenated short tokens (a-b and b-c) are not masked by the host's own name"
check "$(echo "$out_r4" | sed -n 4p)" "['True False']" \
  "  …nor a longer short token sharing a prefix with another (a and a-b), under any hash seed"

# the finish review: two runs of one topic in two repos share a log and a branch; once a refused header names the
# branch, no later started line of the open run leaves (either run's)
{ printf '== Sat Sep 19 10:00:00 PDT 2026 dispatch claude/n/2026-09-19-twin (claude-opus-5-5 high) in %s/lab/app\n' "$NP"
  printf '== Sat Sep 19 10:00:01 PDT 2026 dispatch claude/n/2026-09-19-twin (claude-opus-5-5 high) in %s/app\n' "$NP"
  printf '== started: claude/n/2026-09-19-twin, session aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee\n'
  printf '== started: claude/n/2026-09-19-twin, session 11111111-2222-3333-4444-555555555555\n'; } > "$XW/2026-09-19-dispatch-twin.log"
XR="$T/frepos-app.json" xr export > /dev/null 2>&1
check "$(grep -c 'aaaaaaaa' "$XO/dispatch/2026-09-19-dispatch-twin.log"):$(grep -c '11111111' "$XO/dispatch/2026-09-19-dispatch-twin.log")" "0:0" \
  "a refused run of the same branch in the same log: neither started line leaves the node"
rm -f "$XW/2026-09-19-dispatch-twin.log"
# a coin line names no branch: in a log that holds a refused run of another branch of the topic, it stays here, and
# so does the rest of its block: the started line would leave under the header's pre-coin model
{ printf '== Sat Sep 19 10:00:00 PDT 2026 dispatch claude/n/2026-09-18-coin (claude-opus-5-5 high) in %s/lab/app\n' "$NP"
  printf '== Sat Sep 19 10:00:01 PDT 2026 dispatch claude/n/2026-09-19-coin (claude-opus-5-5 high) in %s/app\n' "$NP"
  printf '== builder coin: gpt-high:3 — gpt-5.5 high\n'
  printf '== started: claude/n/2026-09-19-coin, session 11111111-2222-3333-4444-555555555555\n'; } > "$XW/2026-09-19-dispatch-coin.log"
XR="$T/frepos-app.json" xr export > /dev/null 2>&1
check "$(grep -c 'builder coin' "$XO/dispatch/2026-09-19-dispatch-coin.log"):$(grep -c '11111111' "$XO/dispatch/2026-09-19-dispatch-coin.log"):$(grep -c '2026-09-19-coin (claude' "$XO/dispatch/2026-09-19-dispatch-coin.log")" "0:0:1" \
  "  a coin line under an open run, in a log holding a refused run: it and the rest of its run stay here (D3-A); its header leaves"
rm -f "$XW/2026-09-19-dispatch-coin.log"

# a day CSV that does not parse this tick keeps its last exported copy (the pull's --delete would drop it too)
XD6="$T/xdata6"; mkdir -p "$XD6/$XH/calls"
for d in 2026-09-18 2026-09-19; do
  printf 'day,host,source,session,title,project,model,effort,skill,agent,entry,calls,input,output,cache_read,cache_write_5m,cache_write_1h,calls_over_200k,calls_over_400k,cost,first,last,account,branch\n' > "$XD6/$XH/calls/$d.csv"
  printf '%s,%s,claude-code,x-%s,Open build,harbor,claude-opus-5-5,high,,,cli,1,0,0,0,0,0,0,0,1.5,%sT10:00:00Z,%sT11:00:00Z,,claude/n/%s-alpha\n' "$d" "$XH" "$d" "$d" "$d" "$d" >> "$XD6/$XH/calls/$d.csv"
done
x6() { CLAUDE_REPOS_JSON="$T/no-repos.json" USAGE_HOST=$XH USAGE_DATA="$XD6" USAGE_WEEKLY="$XW" USAGE_RENDER=0 USAGE_CONFIG="$T/none.json" "$B/usage-report" export; }
x6 > /dev/null 2>&1
check "$(ls "$XD6/export/$XH/calls" | tr '\n' ' ')" "2026-09-18.csv 2026-09-19.csv " "export: both day files out"
printf '\377\376 not utf-8\n' >> "$XD6/$XH/calls/2026-09-18.csv"
x6 > "$T/x6.out" 2>&1
check "$(ls "$XD6/export/$XH/calls" | tr '\n' ' '):$(grep -c 'x-2026-09-18' "$XD6/export/$XH/calls/2026-09-18.csv")" "2026-09-18.csv 2026-09-19.csv :1" \
  "  a day that no longer parses keeps its last exported copy"
has "$T/x6.out" "1 day file(s) did not parse here: 2026-09-18.csv" "  …and the export says so"
has "$T/x6.out" "their last exported copies were judged again: calls/2026-09-18.csv" "  …and that its exported copy was judged again"

# entry_holds: a folder above a confidential `*/name` entry is held only where a folder the glob matches exists
cat > "$T/xr5.py" <<'PY10'
import importlib.machinery as m, importlib.util as u, json, os, sys
from pathlib import Path
UR, T, NP = sys.argv[1:4]
r = T + "/r5.json"
Path(r).write_text(json.dumps({"repos": {"harbor": {}}, "scopes": {"s-c": {"repos": ["*/secret"], "confidential": True}}}))
os.environ["CLAUDE_REPOS_JSON"] = r
def judge():
    sp = u.spec_from_loader("ur", m.SourceFileLoader("ur", UR)); mod = u.module_from_spec(sp); sp.loader.exec_module(mod)
    return mod.export_judge("node-x")[0]
os.makedirs(NP + "/harbor", exist_ok=True)
rok = judge()
print(rok("harbor"), rok("grp/other"))
os.makedirs(NP + "/grp/secret", exist_ok=True)
rok = judge()
print(rok("harbor"), rok("grp"), rok("grp/secret"))
# the core's rule spans folders (`*` over `a/b`), and a dot folder counts: every folder above a match is held
os.makedirs(NP + "/deep/b/secret", exist_ok=True)
os.makedirs(NP + "/dot/.x/secret", exist_ok=True)
rok = judge()
print(rok("deep"), rok("deep/b"), rok("dot"), rok("dot/.x"), rok("harbor"))
# another user's home stays absolute (project_of), so an absolute confidential glob over it still refuses it
Path(r).write_text(json.dumps({"repos": {"harbor": {}}, "scopes": {"sec": {"repos": ["/home/builder-x/projects/acme-*"], "confidential": True}}}))
sp = u.spec_from_loader("ur", m.SourceFileLoader("ur", UR)); mod = u.module_from_spec(sp); sp.loader.exec_module(mod)
key = mod.project_of("/home/builder-x/projects/acme-x/.claude/worktrees/t")
print(key, mod.export_judge("node-x")[0](key))
PY10
out_r5=$(python3 "$T/xr5.py" "$B/usage-report" "$T" "$NP" 2>&1)
check "$(echo "$out_r5" | sed -n 1p)" "True True" "entry_holds: a \`*/secret\` entry with no such folder fences no top-level open repo"
check "$(echo "$out_r5" | sed -n 2p)" "True False False" "  …and a folder above a real match (grp/secret) is held, the match itself refused"
check "$(echo "$out_r5" | sed -n 3p)" "False False False False True" "  …a folder above a deeper match (\`*\` spans folders) or under a dot folder is held too"
check "$(echo "$out_r5" | sed -n 4p)" "/home/builder-x/projects/acme-x False" "project_of: another user's home stays absolute, and its absolute confidential glob refuses it"

# holds() by the landing review's shapes (D2-B): a `**` entry's own folder, a linked folder, a nested checkout, a
# checkout's own .git and worktrees, a link loop, the walk's budget and its pruning
cat > "$T/xr6.py" <<'PY11'
import importlib.machinery as m, importlib.util as u, json, os, sys
from pathlib import Path
UR, T, NP = sys.argv[1:4]
r = T + "/r6.json"
os.environ["CLAUDE_REPOS_JSON"] = r
def judge(*entries):
    Path(r).write_text(json.dumps({"repos": {"harbor": {}}, "scopes": {"s-c": {"repos": list(entries), "confidential": True}}}))
    sp = u.spec_from_loader("ur", m.SourceFileLoader("ur", UR)); mod = u.module_from_spec(sp); sp.loader.exec_module(mod)
    return mod.export_judge("node-x")[0]
def mk(*ps):
    for q in ps:
        os.makedirs(os.path.join(NP, q), exist_ok=True)
mk("harbor", "acme6")
rok = judge("acme6/**", "zed6/**")
print(rok("acme6"), rok("zed6"), rok("harbor"))
mk("lab6"); os.makedirs(T + "/elsewhere6/secret6", exist_ok=True)
os.symlink(T + "/elsewhere6", NP + "/lab6/link")
rok = judge("lab6/*/secret6")
print(rok("lab6"), rok("harbor"))
mk("grp6/app/.git", "grp6/app/secret6", "nest6/b/.git", "nest6/b/secret7")
rok = judge("g*/*/secret6", "*/secret7")
print(rok("grp6"), rok("nest6"), rok("nest6/b"), rok("harbor"))
mk("own6/.git/hooks6", "own6/.claude/worktrees/t/hooks6")
os.symlink(NP + "/own6", NP + "/own6/loop")
rok = judge("*/hooks6")
print(rok("own6"), rok("harbor"))
mk("wide6/a", "wide6/b", "wide6/c")
os.environ["USAGE_WALK_MAX"] = "2"
rok = judge("*/none6")
print(rok("wide6"))
rok = judge("acme-*/x")
print(rok("wide6"))
os.environ.pop("USAGE_WALK_MAX")
rok = judge("*/none6")
print(rok("wide6"))
PY11
out_r6=$(python3 "$T/xr6.py" "$B/usage-report" "$T" "$NP" 2>&1)
check "$(echo "$out_r6" | sed -n 1p)" "False False True" "holds: a \`**\` entry's own folder is held, empty or absent; an open repo beside it is not"
check "$(echo "$out_r6" | sed -n 2p)" "False True" "  …a match under a linked folder holds the folder above the link"
check "$(echo "$out_r6" | sed -n 3p)" "False False False True" "  …a match inside a nested checkout holds the folders above it"
check "$(echo "$out_r6" | sed -n 4p)" "True True" "  …a checkout's own .git and .claude/worktrees match nothing, and a link loop ends"
check "$(echo "$out_r6" | sed -n 5p)" "False" "  …a walk past its budget holds the entry (fails closed)"
check "$(echo "$out_r6" | sed -n 6p)" "True" "  …a folder no match could lie under is not walked, so the budget never holds it"
check "$(echo "$out_r6" | sed -n 7p)" "True" "  …and the same folder under the default budget, with no match, stays open"

# project_of: this HOME is replaced only as a whole folder; a sibling user's (`<home>-b`) stays absolute
cat > "$T/xr7.py" <<'PY12'
import importlib.machinery as m, importlib.util as u, sys
from pathlib import Path
UR, T = sys.argv[1:3]
sp = u.spec_from_loader("ur", m.SourceFileLoader("ur", UR)); mod = u.module_from_spec(sp); sp.loader.exec_module(mod)
mod.HOME = Path(T + "/seat")
print(mod.project_of(T + "/seat-b/projects/acme-x") == T + "/seat-b/projects/acme-x", mod.project_of(T + "/seat/lab/x") == "~" + "/lab/x")
PY12
check "$(python3 "$T/xr7.py" "$B/usage-report" "$T" 2>&1)" "True True" "project_of: a sibling user's folder stays absolute; this HOME's reads ~"

echo "numbers — review economy weekly signal (docs/review-economy-2026-11-10.md S3)"
RED="$T/rev-econ-data"; mkdir -p "$RED/testmac/calls"
RER="$T/rev-econ-repo"; git init -q -b main "$RER"
mkdir -p "$RER/src" "$RER/docs"
# Before the window: two traps; in it, two new ones and an old one re-dated (a recurrence), so 3, 1 from review
cat > "$RER/AGENTS.md" <<'EOF'
# regatta

## Traps

- **Old trap** (2026-08-01): before the window.
- **Amended trap** (2026-09-01): seen once.
EOF
GIT_AUTHOR_DATE="2026-09-10T10:00:00Z" GIT_COMMITTER_DATE="2026-09-10T10:00:00Z" \
  git -C "$RER" add AGENTS.md && \
  GIT_AUTHOR_DATE="2026-09-10T10:00:00Z" GIT_COMMITTER_DATE="2026-09-10T10:00:00Z" \
  git -C "$RER" commit -qm "Rules: first traps"
cat > "$RER/AGENTS.md" <<'EOF'
# regatta

## Traps

- **Old trap** (2026-08-01): before the window.
- **Amended trap** (2026-09-01): seen once. Seen again in a run (2026-09-20).
- **Landing trap** (2026-09-18): caught in the landing review of s1.
- **Runtime trap** (2026-09-19): hit in production, no review mentioned.
EOF
printf 'a = 1\nb = 2\n' > "$RER/src/app.py"
GIT_AUTHOR_DATE="2026-09-17T10:00:00Z" GIT_COMMITTER_DATE="2026-09-17T10:00:00Z" \
  git -C "$RER" add AGENTS.md src/app.py && \
  GIT_AUTHOR_DATE="2026-09-17T10:00:00Z" GIT_COMMITTER_DATE="2026-09-17T10:00:00Z" \
  git -C "$RER" commit -qm "App: initial"
# Same-PR rebase commit sharing %ct ("Review fixes"): neither inflates landed_prs nor counts as a later-PR fix
printf 'a = 2\nb = 2\n' > "$RER/src/app.py"
GIT_AUTHOR_DATE="2026-09-17T09:55:00Z" GIT_COMMITTER_DATE="2026-09-17T10:00:00Z" \
  git -C "$RER" commit -qam "Review fixes"
# A later PR fixing line 1 of src/app.py introduced by the first PR (>10m committer margin)
printf 'a = 10\nb = 2\n' > "$RER/src/app.py"
GIT_AUTHOR_DATE="2026-09-18T12:00:00Z" GIT_COMMITTER_DATE="2026-09-18T12:00:00Z" \
  git -C "$RER" commit -qam "App: fix off-by-one in a"
# A third landed PR touching prose only (not a code fix, even with (#103) in prose)
printf '# note\n' > "$RER/docs/note.md"
git -C "$RER" add docs/note.md
GIT_AUTHOR_DATE="2026-09-19T12:00:00Z" GIT_COMMITTER_DATE="2026-09-19T12:00:00Z" \
  git -C "$RER" commit -qm "Docs: fix typo (#103)"

# Stub gh for scheduled check.yml runs
GH_STUB="$T/gh-stub"
cat > "$GH_STUB" <<'EOF'
#!/usr/bin/env bash
if [ "$1" = "run" ] && [ "$2" = "list" ]; then
  cat <<'JSON'
[
  {"databaseId": 901, "createdAt": "2026-09-18T09:17:00Z", "conclusion": "success", "headSha": "aaa", "displayTitle": "check"},
  {"databaseId": 902, "createdAt": "2026-09-19T09:17:00Z", "conclusion": "failure", "headSha": "bbb", "displayTitle": "check"},
  {"databaseId": 899, "createdAt": "2026-09-01T09:17:00Z", "conclusion": "failure", "headSha": "old", "displayTitle": "check"}
]
JSON
  exit 0
fi
if [ "$1" = "run" ] && [ "$2" = "view" ] && [ "$3" = "902" ]; then
  cat <<'JSON'
{"jobs": [{"name": "nightly (1)", "conclusion": "failure", "steps": [{"name": "nightly helm", "conclusion": "failure"}, {"name": "nightly keel", "conclusion": "success"}]}]}
JSON
  exit 0
fi
exit 1
EOF
chmod +x "$GH_STUB"

# Write build-review.jsonl and calls CSV in the 7-day window (2026-09-16 .. 2026-09-22 for USAGE_NOW=2026-09-23)
python3 - "$RED/testmac" <<'PY'
import datetime as dt, json, pathlib, sys
d = pathlib.Path(sys.argv[1])
t_in = int(dt.datetime.fromisoformat("2026-09-18T15:00:00+00:00").timestamp())
f_r1 = (
    "src/app.py:1 — [S1] crashes on zero\n"
    "verdict: WRONG\n"
    "class: A\n"
    "evidence: traced\n\n"
    "src/app.py:2 — [S2] pre-existing issue on main\n"
    "verdict: OK-BUT\n"
    "evidence: main already has this behaviour before the branch\n"
)
f_r2 = (
    "src/app.py:1 — [S2] edge case\n"
    "verdict: WRONG\n"
    "class: A\n"
    "evidence: traced\n"
)
f_r3 = (
    "src/app.py:2 — [S2] third round A-class\n"
    "verdict: WRONG\n"
    "class: A\n"
    "evidence: traced\n\n"
    "src/app.py:9 — [S1] unverified theory without evidence\n"
    "verdict: WRONG\n"
    "class: A\n"
    "evidence: none\n"
)
f_unconfirmed_a = (
    "src/app.py:10 — [S1] theory on main\n"
    "verdict: WRONG\n"
    "class: A\n"
    "evidence: none\n"
    "fix: x\n"
)
recs = [
    {
        "project": "regatta", "branch": "claude/testmac/2026-09-18-b1", "session": "s1",
        "started": t_in - 600, "ended": t_in, "outcome": "clean",
        "rounds": [
            {"round": 1, "raised": 2, "found": 1, "fixed": 1, "findings": f_r1, "classes": {"A": 2}},
            {"round": 2, "raised": 1, "found": 1, "fixed": 1, "findings": f_r2, "classes": {"A": 1}},
            {"round": 3, "raised": 2, "found": 1, "fixed": 1, "findings": f_r3},
        ],
    },
    {
        "project": "regatta", "branch": "claude/testmac/2026-09-18-b1", "session": "s2",
        "phase": "finish", "started": t_in + 100, "ended": t_in + 400, "outcome": "cap",
        "rounds": [{"round": 1, "raised": 1, "found": 1, "fixed": 0, "findings": f_unconfirmed_a, "classes": {"B": 1}}],
    },
    {
        "project": "regatta", "branch": "claude/testmac/2026-09-19-b2", "session": "s3",
        "phase": "finish", "started": t_in + 500, "ended": t_in + 800, "outcome": "fixed-at-cap",
        "rounds": [{"round": 1, "raised": 1, "found": 1, "fixed": 1, "classes": {"A": 1}}],
    },
]
(d / "build-review.jsonl").write_text("\n".join(json.dumps(r) for r in recs) + "\n")
(d / "calls" / "2026-09-18.csv").write_text(
    "host,session,title,project,branch,model,effort,skill,agent,entry,source,account,calls,input,output,cache_read,cache_write_5m,cache_write_1h,calls_over_200k,calls_over_400k,cost,first,last\n"
    "testmac,s1,Build b1,regatta,claude/testmac/2026-09-18-b1,claude-opus-4-7,high,,reviewer,cli,cc,max,1,100,50,0,0,0,0,0,6.00,2026-09-18T14:00:00Z,2026-09-18T14:05:00Z\n"
    "testmac,s3,Finish b2,regatta,claude/testmac/2026-09-19-b2,claude-opus-4-7,high,code-review,general-purpose,cli,cc,max,1,100,50,0,0,0,0,0,4.00,2026-09-19T14:00:00Z,2026-09-19T14:05:00Z\n"
    "testmac,s9,Main work,regatta,claude/testmac/2026-09-18-b1,claude-opus-4-7,high,,main,cli,cc,max,1,100,50,0,0,0,0,0,10.00,2026-09-18T14:10:00Z,2026-09-18T14:20:00Z\n"
)
PY
re_json=$(USAGE_DATA="$RED" USAGE_REPO="$RER" USAGE_GH="$GH_STUB" USAGE_NOW=2026-09-23T08:00:00+00:00 "$B/usage-report" numbers --json --economy)
check "$(printf '%s' "$re_json" | python3 -c 'import json,sys; r=json.load(sys.stdin)["review_economy"]; print(r["escapes"]["main_ok_but"], r["escapes"]["later_pr_fixes"]["fixes"], r["escapes"]["later_pr_fixes"]["landed_prs"], r["escapes"]["traps_added"]["total"], r["escapes"]["traps_added"]["from_review"], r["escapes"]["nightlies"]["red"], r["escapes"]["nightlies"]["total"], r["escapes"]["nightlies"]["causes"], r["a_by_round"]["r1"], r["a_by_round"]["r2"], r["a_by_round"]["r3+"], r["caps"]["finish_caps"], r["caps"]["finish_loops"], r["caps"]["fixed_at_cap"], r["spend_per_branch"]["branches"], r["spend_per_branch"]["usd"], r["spend_per_branch"]["per_branch_usd"])')" \
  "1 1 3 3 1 1 2 {'nightly helm': 1} 3 1 1 1 2 1 2 10.0 5.0" \
  "numbers --json: review_economy has G4's 4 escapes, A-class by round (r1, r2, r3+), caps into a fix round, and review spend a branch"
re_txt=$(USAGE_DATA="$RED" USAGE_REPO="$RER" USAGE_GH="$GH_STUB" USAGE_NOW=2026-09-23T08:00:00+00:00 "$B/usage-report" numbers)
printf '%s\n' "$re_txt" > "$T/re-numbers.txt"
has "$T/re-numbers.txt" 'Review economy (last 7 days): escapes — 1/3 PR(s) reworking a landed PR'"'"'s lines (upper bound, 33.3 per 100), 1 "main already has" OK-BUT, 3 Trap(s) added or re-dated on main (1 from review), red nightlies 1/2 (nightly helm 1); A-class by round r1 3, r2 1, r3+ 1; caps into a fix round 1/2 (50%, 1 fixed-at-cap); review spend $5.00' \
  "numbers text: prints the weekly review-economy line"
re_norepo=$(USAGE_DATA="$RED" USAGE_REPO="" USAGE_GH="$GH_STUB" USAGE_NOW=2026-09-23T08:00:00+00:00 "$B/usage-report" numbers --json --economy)
check "$(printf '%s' "$re_norepo" | python3 -c 'import json,sys; print(json.load(sys.stdin)["review_economy"]["escapes"]["nightlies"]["measured"])')" \
  "False" \
  "USAGE_REPO=\"\" skips gh nightlies query (measured False)"
re_plain=$(USAGE_DATA="$RED" USAGE_REPO="$RER" USAGE_GH="$GH_STUB" USAGE_NOW=2026-09-23T08:00:00+00:00 "$B/usage-report" numbers --json)
check "$(printf '%s' "$re_plain" | python3 -c 'import json,sys; print(json.load(sys.stdin)["review_economy"])')" \
  "None" \
  "numbers --json without --economy reads no main history or gh (lighthouse's ops gives the call 10 s)"
check "$(python3 - "$B/usage-report" "$T" <<'PYR2'
import json, pathlib, subprocess, sys
from importlib.machinery import SourceFileLoader
ur = SourceFileLoader("ur", sys.argv[1]).load_module()
t = pathlib.Path(sys.argv[2])

# 1. Pure insertion hunk (on == 0) + multiple fix commits per PR group
rp = t / "re-pure"
rp.mkdir(parents=True, exist_ok=True)
subprocess.run(["git", "init", "-q", str(rp)], check=True)
subprocess.run(["git", "-C", str(rp), "config", "user.email", "t@t"], check=True)
subprocess.run(["git", "-C", str(rp), "config", "user.name", "T"], check=True)
(rp / "app.py").write_text("a = 1\nb = 2\nc = 3\n")
subprocess.run(["git", "-C", str(rp), "add", "app.py"], check=True)
subprocess.run(["git", "-C", str(rp), "commit", "-q", "-m", "feat: init", "--date", "@1762700000 +0000"],
               env={"GIT_COMMITTER_DATE": "@1762700000 +0000", "PATH": "/usr/bin:/bin:/usr/local/bin"}, check=True)
(rp / "app.py").write_text("a = 1\nb = 2\nc = 3\nd = 4\n")
subprocess.run(["git", "-C", str(rp), "commit", "-qam", "fix: append line 4", "--date", "@1762703600 +0000"],
               env={"GIT_COMMITTER_DATE": "@1762703600 +0000", "PATH": "/usr/bin:/bin:/usr/local/bin"}, check=True)
r_pure = ur._later_pr_fixes(rp, "HEAD", 1762690000, 1762710000)
(rp / "app.py").write_text("a = 10\nb = 2\nc = 3\nd = 4\n")
subprocess.run(["git", "-C", str(rp), "commit", "-qam", "fix: change line 1", "--date", "@1762707200 +0000"],
               env={"GIT_COMMITTER_DATE": "@1762707200 +0000", "PATH": "/usr/bin:/bin:/usr/local/bin"}, check=True)
(rp / "app.py").write_text("a = 10\nb = 20\nc = 3\nd = 4\n")
subprocess.run(["git", "-C", str(rp), "commit", "-qam", "fix: second fix in same PR", "--date", "@1762707200 +0000"],
               env={"GIT_COMMITTER_DATE": "@1762707200 +0000", "PATH": "/usr/bin:/bin:/usr/local/bin"}, check=True)
r_two = ur._later_pr_fixes(rp, "HEAD", 1762690000, 1762710000)
# a subject that never says "fix" still reworks a line an earlier PR wrote (curated subjects say what changed)
(rp / "app.py").write_text("a = 11\nb = 20\nc = 3\nd = 4\n")
subprocess.run(["git", "-C", str(rp), "commit", "-qam", "wharf: the fix round lands", "--date", "@1762708000 +0000"],
               env={"GIT_COMMITTER_DATE": "@1762708000 +0000", "PATH": "/usr/bin:/bin:/usr/local/bin"}, check=True)
r_noun = ur._later_pr_fixes(rp, "HEAD", 1762690000, 1762710000)
# a PR landed before the window is still a landed PR: its rework inside the window counts (the time blame reads)
r_before = ur._later_pr_fixes(rp, "HEAD", 1762707100, 1762710000)
# the old lines of a deleted file stay its own; an added file has none; each diff --git starts afresh
dl = ur._diff_old_lines("diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -5,0 +6 @@\n+x\n"
                        "diff --git a/b.py b/b.py\n--- a/b.py\n+++ /dev/null\n@@ -1,2 +0,0 @@\n-y\n-z\n"
                        "diff --git a/c.py b/c.py\n--- /dev/null\n+++ b/c.py\n@@ -0,0 +1 @@\n+w\n"
                        "diff --git a/d.md b/d.md\n--- a/d.md\n+++ b/d.md\n@@ -1 +1 @@\n-q\n+r\n")
dl = sorted((k, sorted(v)) for k, v in dl.items())
# a git that times out costs the figure ("unmeasured"), never the whole numbers run
real_run = ur.subprocess.run
def slow(*a, **k):
    raise ur.subprocess.TimeoutExpired(a[0] if a else "git", 10)
ur.subprocess.run = slow
r_slow = ur._later_pr_fixes(rp, "HEAD", 1762690000, 1762710000), ur._main_ref(rp), ur._traps_added(rp, "HEAD", "2026-09-16", "2026-09-22", 1, 2)
ur.subprocess.run = real_run
# only the read of the base fails: no figure, never every trap counted new
real_git = ur._git
def base_fails(repo, *args, **k):
    if args[:1] == ("show",) and args[1].endswith(":AGENTS.md") and not args[1].startswith(head):
        return None
    return real_git(repo, *args, **k)
head = real_git(rp, "rev-parse", "HEAD").strip()
(rp / "AGENTS.md").write_text("## Traps\n\n- **One** (2026-09-01): x.\n")
subprocess.run(["git", "-C", str(rp), "add", "AGENTS.md"], check=True)
subprocess.run(["git", "-C", str(rp), "commit", "-qm", "Rules: one trap", "--date", "@1762708500 +0000"],
               env={"GIT_COMMITTER_DATE": "@1762708500 +0000", "PATH": "/usr/bin:/bin:/usr/local/bin"}, check=True)
(rp / "AGENTS.md").write_text("## Traps\n\n- **One** (2026-09-01): x.\n- **Two** (2026-09-02): y.\n")
subprocess.run(["git", "-C", str(rp), "commit", "-qam", "Rules: two traps", "--date", "@1762709500 +0000"],
               env={"GIT_COMMITTER_DATE": "@1762709500 +0000", "PATH": "/usr/bin:/bin:/usr/local/bin"}, check=True)
head = real_git(rp, "rev-parse", "HEAD").strip()
t_ok = ur._traps_added(rp, "HEAD", "2026-09-01", "2026-09-30", 1762709000, 1762710000)
ur._git = base_fails
t_base = ur._traps_added(rp, "HEAD", "2026-09-01", "2026-09-30", 1762709000, 1762710000)
ur._git = real_git
# traps-scoped: the bullets move to a path-scoped trap file and one more is added there: the move is no new trap,
# the added one is (an assert: a miss empties the line this block prints, which then fails its check)
(rp / ".claude" / "rules").mkdir(parents=True, exist_ok=True)
(rp / ".claude" / "rules" / "traps-a.md").write_text(
    '---\npaths:\n  - "a/**"\n---\n\n# Traps: a\n\n- **One** (2026-09-01): x.\n- **Two** (2026-09-02): y.\n- **Three** (2026-09-03): z.\n')
(rp / "AGENTS.md").write_text("## Traps\n\n| File | Loads with |\n| --- | --- |\n| `.claude/rules/traps-a.md` | `a/**` |\n")
subprocess.run(["git", "-C", str(rp), "add", "-A"], check=True)
subprocess.run(["git", "-C", str(rp), "commit", "-qm", "Rules: the traps move", "--date", "@1762709800 +0000"],
               env={"GIT_COMMITTER_DATE": "@1762709800 +0000", "PATH": "/usr/bin:/bin:/usr/local/bin"}, check=True)
t_moved = ur._traps_added(rp, "HEAD", "2026-09-01", "2026-09-30", 1762709600, 1762710000)
assert t_moved == (1, 0, 1, 0, True), t_moved
# context-diet: the trap file goes terse (no dates) and its full text moves to docs/traps: no trap is new or re-dated;
# then a recurrence recorded in the archive alone (a date in the window) is one re-dated trap, never a blind 0
(rp / ".claude" / "rules" / "traps-a.md").write_text(
    '---\npaths:\n  - "a/**"\n---\n\n# Traps: a\n\n- **One**: x.\n- **Two**: y.\n- **Three**: z.\n')
(rp / "docs" / "traps").mkdir(parents=True, exist_ok=True)
(rp / "docs" / "traps" / "traps-a.md").write_text(
    "# Traps: a\n\n- **One** (2026-09-01): x.\n- **Two** (2026-09-02): y.\n- **Three** (2026-09-03): z.\n")
subprocess.run(["git", "-C", str(rp), "add", "-A"], check=True)
subprocess.run(["git", "-C", str(rp), "commit", "-qm", "Rules: terse", "--date", "@1762709850 +0000"],
               env={"GIT_COMMITTER_DATE": "@1762709850 +0000", "PATH": "/usr/bin:/bin:/usr/local/bin"}, check=True)
t_terse = ur._traps_added(rp, "HEAD", "2026-09-01", "2026-09-30", 1762709820, 1762709880)
assert t_terse == (0, 0, 0, 0, True), t_terse
(rp / "docs" / "traps" / "traps-a.md").write_text(
    "# Traps: a\n\n- **One** (2026-09-01): x.\n- **Two** (2026-09-02, again 2026-09-20): y.\n- **Three** (2026-09-03): z.\n")
subprocess.run(["git", "-C", str(rp), "commit", "-qam", "Rules: two again", "--date", "@1762709900 +0000"],
               env={"GIT_COMMITTER_DATE": "@1762709900 +0000", "PATH": "/usr/bin:/bin:/usr/local/bin"}, check=True)
t_again = ur._traps_added(rp, "HEAD", "2026-09-01", "2026-09-30", 1762709880, 1762709950)
assert t_again == (1, 0, 0, 1, True), t_again
# the archive stands for the title: review words only the terse bullet holds never count as the from_review of a re-date
(rp / ".claude" / "rules" / "traps-a.md").write_text(
    '---\npaths:\n  - "a/**"\n---\n\n# Traps: a\n\n- **One**: x, found in the landing review.\n- **Two**: y.\n- **Three**: z.\n')
(rp / "docs" / "traps" / "traps-a.md").write_text(
    "# Traps: a\n\n- **One** (2026-09-01, again 2026-09-22): x.\n- **Two** (2026-09-02, again 2026-09-20): y.\n- **Three** (2026-09-03): z.\n")
subprocess.run(["git", "-C", str(rp), "commit", "-qam", "Rules: one again", "--date", "@1762709960 +0000"],
               env={"GIT_COMMITTER_DATE": "@1762709960 +0000", "PATH": "/usr/bin:/bin:/usr/local/bin"}, check=True)
t_rev = ur._traps_added(rp, "HEAD", "2026-09-01", "2026-09-30", 1762709950, 1762709990)
assert t_rev == (1, 0, 0, 1, True), t_rev
# a repo whose window end holds neither AGENTS.md nor a trap file (the public twin): unread, as on main, never a 0
np = t / "no-catalogue"
np.mkdir(parents=True, exist_ok=True)
subprocess.run(["git", "init", "-q", str(np)], check=True)
(np / "README.md").write_text("x\n")
subprocess.run(["git", "-C", str(np), "add", "-A"], check=True)
subprocess.run(["git", "-C", str(np), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "readme", "--date", "@1762709800 +0000"],
               env={"GIT_COMMITTER_DATE": "@1762709800 +0000", "PATH": "/usr/bin:/bin:/usr/local/bin"}, check=True)
t_none = ur._traps_added(np, "HEAD", "2026-09-01", "2026-09-30", 1762709600, 1762710000)
assert t_none == (0, 0, 0, 0, False), t_none

# 2. Paired sibling-repo branches (sibling and regatta) in spend_per_branch
dp = t / "re-pair"
(dp / "m1").mkdir(parents=True, exist_ok=True)
t_in = int(ur.dt.datetime.fromisoformat("2026-09-18T15:00:00+00:00").timestamp())
(dp / "m1" / "build-review.jsonl").write_text(
    json.dumps({"project": "sibling", "branch": "claude/mac/2026-09-18-pair", "session": "s1", "started": t_in - 100, "ended": t_in, "outcome": "clean", "rounds": []}) + "\n" +
    json.dumps({"project": "regatta", "branch": "claude/mac/2026-09-18-pair", "session": "s2", "started": t_in - 100, "ended": t_in, "outcome": "clean", "rounds": []}) + "\n"
)
rows = [
    {"project": "sibling", "branch": "claude/mac/2026-09-18-pair", "agent": "reviewer", "skill": "", "cost": 10.0},
    {"project": "regatta", "branch": "claude/mac/2026-09-18-pair", "agent": "reviewer", "skill": "", "cost": 14.0},
]
c = {"data": dp, "tz_now": ur.dt.datetime.fromisoformat("2026-09-23T08:00:00+00:00")}
import os
os.environ["USAGE_REPO"] = ""
sp = ur.review_economy(c, rows, "2026-09-16", "2026-09-22")["spend_per_branch"]

# 3. Backticked header with no blank line in _split_verifier_blocks
bks = ur._split_verifier_blocks(
    "`src/a.py:1` — [S2] first\nverdict: OK-BUT\nclass: C\nevidence: e1\nfix: f1\n"
    "`src/b.py:2` — [S2] second\nverdict: WRONG\nclass: A\nevidence: none\nfix: f2\n"
)
# a WRONG the verifier could not evidence, demoted to OK-BUT, is a theory: no "main already has" escape
dm = t / "re-demoted"
(dm / "m1").mkdir(parents=True, exist_ok=True)
(dm / "m1" / "build-review.jsonl").write_text(json.dumps({
    "project": "regatta", "branch": "claude/mac/2026-09-18-dm", "session": "s1", "started": t_in - 100, "ended": t_in,
    "outcome": "clean", "rounds": [{"round": 1, "findings":
        "x.py:3 — [S1] pre-existing race\nverdict: WRONG\nclass: A\nevidence: none (a theory)\n\n"
        "y.py:4 — [S2] main already has it\nverdict: OK-BUT\nclass: B\nevidence: read main\n"}]}) + "\n")
dmo = ur.review_economy({"data": dm, "tz_now": c["tz_now"]}, [], "2026-09-16", "2026-09-22")["escapes"]["main_ok_but"]
print(r_pure, r_two, r_noun, r_before, dl, dmo, r_slow, t_ok, t_base, (sp["branches"], sp["usd"], sp["per_branch_usd"]), [(w, cl) for w, cl, _ in bks])
PYR2
)" "(0, 2, 0.0, True, False) (1, 3, 33.3, True, False) (2, 4, 50.0, True, False) (2, 2, 100.0, True, False) [('b.py', [1, 2])] 1 ((0, 0, 0.0, False, False), None, (0, 0, 0, 0, False)) (1, 0, 1, 0, True) (0, 0, 0, 0, False) (2, 24.0, 12.0) [('OK-BUT', 'C'), ('OK-BUT', 'A')]" \
  "review fixes: pure insertion no rework, 1 per PR group, rework whatever the subject, a PR landed before the window, a deleted file's own lines, a demoted WRONG no escape, a timed-out git unmeasured, a failed base read no trap figure, paired (project, branch) spend, and backticked block boundary"

# plumb-two-line-head (2026-12-23): a head on one line or two reads the severity build-review reads (its _blocks, where the
# peer is here), and a "main already has it" S2 whose path and tag sit on two lines is an escape like any other
cat > "$T/heads.py" <<'PYHD'
import importlib.machinery, importlib.util, pathlib, sys
def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, path)
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(mod)
    return mod
ur = load("ur_hd", sys.argv[1])
TAIL = "\nverdict: OK-BUT\nclass: B\nevidence: main already has it\n"
HEADS = {   # head: (path, severity)
    "a/x.py:1 — [S2] first": ("a/x.py", "S2"), "`a/x.py:1` — [S1] first": ("a/x.py", "S1"),
    "a/x.py:1, b.py:2 — [S2] two places": ("a/x.py", "S2"), "x.py:3 — [S3, was S2] lowered": ("x.py", "S3"),
    "Item 4\nx.py:3 — [S2] labelled": ("x.py", "S2"), "x.py:3\n[S2] first": ("x.py", "S2"),
    "**x.py:3**\n— [S1] first\nwrapped on": ("x.py", "S1"), "Item 4\nx.py:3\n[S2] first": ("x.py", "S2"),
    "[S2]\nx.py:3 — first": ("x.py", "S2"), "Makefile:3\n[S2] first": ("Makefile", "S2"),
    "x.py:3\n[S3] was the reviewer's; raised to S1": (None, ""), "x.py:3\n[S3] one\n[S1] two": (None, ""),
    "x.py:3\nno tag": (None, "")}
bad = [(h, got) for h, want in HEADS.items() for got in [ur.verifier_head(ur._split_verifier_blocks(h + TAIL)[0][2])] if got != want]
whole = "\n".join(h + TAIL for h in HEADS)
if [ur.verifier_head(b[2]) for b in ur._split_verifier_blocks(whole)] != list(HEADS.values()):
    bad.append("one report of them all")
peer = pathlib.Path(sys.argv[2]) if sys.argv[2] else None
if peer and peer.is_file():
    br = load("br_hd", str(peer))
    bad += [("build-review", h, sev) for h, want in HEADS.items() for sev in [br._blocks(h + TAIL)[1][0][2]] if sev != want[1]]
    bad += ["one report, build-review"] if [b[2] for b in br._blocks(whole)[1]] != [w[1] for w in HEADS.values()] else []
sys.path.insert(0, str(pathlib.Path(sys.argv[1]).resolve().parents[1] / "lib"))
if (pathlib.Path(sys.argv[1]).resolve().parents[1] / "lib/overhead.py").is_file():
    import overhead
    overhead.usage_report = lambda: ur
    if overhead.main_had("x.py:3\n[S2] first" + TAIL) != {"x.py"}:
        bad.append("overhead.main_had")
else:
    print("SKIP overhead.main_had: the private trim overhead implementation is not in this tree", file=sys.stderr)
print(bad or "ok")
PYHD
[ -f "$B/../lib/overhead.py" ] || echo "SKIP overhead.main_had: the private trim overhead implementation is not in this tree"
check "$(python3 "$T/heads.py" "$B/usage-report" "$(peer build-review)" 2>&1 | tail -n 1)" "ok" \
  "a verifier's head over one line or two reads the path and severity build-review reads"

# finish-two-phase S1: a loop that ended reviewed (its check owed) and one `build-review checked` completed, by their
# last lines: the caps' counts, and the line says them only once there is one
check "$(python3 - "$B/usage-report" "$T" <<'PYRV'
import json, pathlib, sys
import importlib.machinery, importlib.util
loader = importlib.machinery.SourceFileLoader("ur_rv", sys.argv[1])
ur = importlib.util.module_from_spec(importlib.util.spec_from_loader("ur_rv", loader))
loader.exec_module(ur)
d = pathlib.Path(sys.argv[2]) / "re-reviewed" / "m1"
d.mkdir(parents=True, exist_ok=True)
t = int(ur.dt.datetime.fromisoformat("2026-09-18T15:00:00+00:00").timestamp())
rec = lambda **k: json.dumps(dict({"project": "regatta", "branch": "claude/mac/2026-09-18-rv", "started": t - 100,
                                   "rounds": [{"round": 1, "found": 0}]}, **k))
(d / "build-review.jsonl").write_text("\n".join([
    rec(session="f1", phase="finish", ended=t, outcome="reviewed"),                     # still owed
    rec(session="f2", phase="finish", ended=t, outcome="reviewed"),                     # then checked: its last line clean
    rec(session="f2", phase="finish", ended=t, outcome="clean", checked={"at": t + 50, "tip": "a" * 40, "by": ""}),
    rec(session="b1", ended=t, outcome="reviewed"),
    rec(session="b2", ended=t, outcome="clean")]) + "\n")
import os
os.environ["USAGE_REPO"] = ""
c = {"data": d.parent, "tz_now": ur.dt.datetime.fromisoformat("2026-09-23T08:00:00+00:00")}
rev = ur.review_economy(c, [], "2026-09-16", "2026-09-22")
cp = rev["caps"]
line = ur.review_economy_line(rev)
quiet = dict(rev, caps=dict(cp, finish_reviewed=0, build_reviewed=0, checked=0))
print(cp["finish_reviewed"], cp["build_reviewed"], cp["checked"], cp["finish_loops"],
      "2 still reviewed (check owed), 1 checked to clean)" in line, "reviewed" not in ur.review_economy_line(quiet))
# attended-review-split S11: a person's session's loop is in the pooled figures, and the line says so
with open(d / "build-review.jsonl", "a") as f:
    f.write(rec(session="p1", phase="attended", ended=t, outcome="clean", rounds=[{"round": 1, "found": 1, "classes": {"A": 1}}]) + "\n")
own = ur.review_economy(c, [], "2026-09-16", "2026-09-22")
print(own["caps"] == cp, own["a_by_round"]["r1"] - rev["a_by_round"]["r1"], "attended" in line,
      "; 1 attended loop(s) in the escapes, classes and spend, none in the caps." in ur.review_economy_line(own))
PYRV
)" "1 1 1 2 True True
True 1 False True" \
  "review economy: a loop still reviewed per phase, one checked to clean by its last line, an attended one, said only when there is one"

# the build review's fixes to the export (round 1)
# a coin line the text test refuses (a fence word in its arm) ends its block too: the started line would leave under
# the header's pre-coin model
printf '{"repos": {"app": {}, "lab/gpt": {}}, "scopes": {"s-hidden": {"repos": ["lab/*"], "confidential": true}}}\n' > "$T/frepos-gpt.json"
{ printf '== Sat Sep 19 10:00:00 PDT 2026 dispatch claude/n/2026-09-19-word (claude-opus-5-5 high) in %s/app\n' "$NP"
  printf '== builder coin: gpt-high:3 — gpt-5.5 high\n'
  printf '== started: claude/n/2026-09-19-word, session 11111111-2222-3333-4444-555555555555\n'; } > "$XW/2026-09-19-dispatch-word.log"
XR="$T/frepos-gpt.json" xr export > /dev/null 2>&1
check "$(grep -c 'builder coin' "$XO/dispatch/2026-09-19-dispatch-word.log"):$(grep -c '11111111' "$XO/dispatch/2026-09-19-dispatch-word.log"):$(grep -c 'dispatch claude' "$XO/dispatch/2026-09-19-dispatch-word.log")" "0:0:1" \
  "export: a coin line holding a fence word stays here, and so does the rest of its run; its header leaves"
rm -f "$XW/2026-09-19-dispatch-word.log"
# an open run's exit line leaves (trim reads a run's end from it); in a log holding a refused run it stays (it names no branch)
{ printf '== Sat Sep 19 10:00:00 PDT 2026 dispatch claude/n/2026-09-19-ends (claude-opus-5-5 high) in %s/app\n' "$NP"
  printf '== started: claude/n/2026-09-19-ends, session 11111111-2222-3333-4444-555555555555\n'
  printf '10:20:00 ended session 11111111-2222-3333-4444-555555555555 (idle 1 min, its last turn hit a usage limit; closing QUOTED)\n'
  printf '10:20:30 requeue: 10:20:21 ended session 11111111-2222-3333-4444-555555555555 (requeued from n (limit))\n'
  printf '10:21:00 ended session 11111111-2222-3333-4444-555555555555 (idle 2 min; closing done)\n'
  printf '10:22:00 ended session 99999999-2222-3333-4444-555555555555 (requeued from n (limit))\n'
  printf '== exit 0 at Sat Sep 19 10:30:00 PDT 2026\n'; } > "$XW/2026-09-19-dispatch-ends.log"
{ printf '== Sat Sep 19 10:00:00 PDT 2026 dispatch claude/n/2026-09-18-twin2 (claude-opus-5-5 high) in %s/lab/app\n' "$NP"
  printf '== Sat Sep 19 10:00:01 PDT 2026 dispatch claude/n/2026-09-19-twin2 (claude-opus-5-5 high) in %s/app\n' "$NP"
  printf '== started: claude/n/2026-09-19-twin2, session 11111111-2222-3333-4444-555555555555\n'
  printf '== exit 0 at Sat Sep 19 10:30:00 PDT 2026\n'; } > "$XW/2026-09-19-dispatch-twin2.log"
XR="$T/frepos-app.json" xr export > /dev/null 2>&1
check "$(grep -c '== exit 0 at' "$XO/dispatch/2026-09-19-dispatch-ends.log"):$(grep -c '== exit 0 at' "$XO/dispatch/2026-09-19-dispatch-twin2.log")" "1:0" \
  "  an open run's exit line leaves; beside a refused run it stays here"
check "$(grep 'ended session' "$XO/dispatch/2026-09-19-dispatch-ends.log")" "10:20:00 ended session 11111111-2222-3333-4444-555555555555 (hit a usage limit)
10:20:30 requeue: 10:20:21 ended session 11111111-2222-3333-4444-555555555555 (requeued)" \
  "  a watcher's end line leaves as the cut it says alone: not its text, not a plain end's, not a session this log never started"
rm -f "$XW/2026-09-19-dispatch-ends.log" "$XW/2026-09-19-dispatch-twin2.log"
# a run record's end leaves with it (overhead reads a build's stop from it)
python3 -c 'import json,sys; json.dump({"session": "x-end", "repo": sys.argv[2] + "/harbor", "started": 1790000000, "ended": 1790003600, "pid": 1, "end_reason": "idle 0 min, its last turn hit a usage limit; QUOTED"}, open(sys.argv[1] + "/run-seed-runs/x-end.json", "w"))' "$XW" "$NP"
xr export > /dev/null 2>&1
check "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("ended"))' "$XO/runs/x-end.json" 2>&1)" "1790003600" "  a run record's ended leaves with it"
check "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("end_reason"))' "$XO/runs/x-end.json" 2>&1)" "hit a usage limit" "  …and the cut its end names, never the text around it"
# work-sizing S9: a run's planning fields and a review line's sizes leave validated, none of their text with them (each
# validator's own cases, and the peer's side: tests/trim_inputs.py)
cat > "$T/sizing.py" <<'PY'
import json, sys
mode, XW, XD, XO, NP = sys.argv[1:]
RUN, LOG = "/run-seed-runs/x-size.json", "/build-review.jsonl"
pair, a = {"version": 1, "code": 15, "tests": 6, "units": 0.1}, "a" * 24
if mode == "write":
    work = {"version": 1, "original_id": a, "bundle_id": a, "kind": "step", "members": ["docs/x.md#S5", "a QUOTED.md#S6"], "first_put_at": 1790000000,
            "planned": dict(pair, note="QUOTED"), "shared_work": "QUOTED"}
    json.dump({"session": "x-size", "repo": NP + "/harbor", "started": 1790000000, "put_at": 1790000000, "fix_round": True, "work": work, "pr_ref": "o/r#7",
               "why": {"kind": "task", "ref": "QUOTED words", "by": "next"}, "relation": "QUOTED", "tip": "QUOTED"}, open(XW + RUN, "w"))
    with open(XD + LOG, "a") as f:
        f.write(json.dumps({"project": "harbor", "repo": NP + "/harbor", "branch": "claude/x/sized", "session": "x-size", "started": 1, "phase": "build",
                            "hold_cause": "QUOTED", "pre_size": {"tip": "QUOTED"}, "landed_pair": dict(pair, tests=None), "first_review_pair": pair,
                            "coverage": {"split_band": "lt300", "band_version": 1}, "rounds": [{"size_pair": dict(pair, note="QUOTED"), "split_cap": True}]}) + "\n")
else:
    run = json.load(open(XO + "/runs/x-size.json"))
    line = next(d for d in map(json.loads, open(XO + LOG)) if d["branch"] == "claude/x/sized")
    print(run["put_at"], run["fix_round"], run["why"], run["work"]["original_id"] == a, run["work"]["planned"] == pair, run["pr_ref"], run["relation"], "tip" in run)
    print(line["hold_cause"], line["landed_pair"], line["first_review_pair"] == pair, line["coverage"]["split_band"], line["rounds"] == [{"size_pair": pair, "split_cap": None}],
          "pre_size" in line, "QUOTED" in json.dumps([run, line]))
PY
cp "$XD/build-review.jsonl" "$T/br.keep" 2>/dev/null || rm -f "$T/br.keep"
python3 "$T/sizing.py" write "$XW" "$XD" "$XO" "$NP"; xr export > /dev/null 2>&1
check "$(python3 "$T/sizing.py" read "$XW" "$XD" "$XO" "$NP" 2>&1)" "1790000000 None {'kind': 'task', 'ref': None, 'by': 'next'} True True o/r#7 None False
None None True lt300 True False False" "  a run's plan, reason and links, and a review's sizes, leave validated: unknown as null, no text of theirs"
rm -f "$XW/run-seed-runs/x-size.json"; if [ -f "$T/br.keep" ]; then mv "$T/br.keep" "$XD/build-review.jsonl"; else rm -f "$XD/build-review.jsonl"; fi
# a source that does not read keeps its last exported copy (the pull's --delete would drop it on the Mac too)
check "$(grep -c x-open "$XO/builder-rotation.jsonl")" "1" "  (before: the builder rows exported)"
chmod 000 "$XW/builder-rotation.jsonl" "$XW/run-seed-runs/x-end.json"
if [ -r "$XW/builder-rotation.jsonl" ]; then echo "  skip  an unreadable source (this user reads every file)"
else
  xr export > "$T/x8.out" 2>&1
  check "$(grep -c x-open "$XO/builder-rotation.jsonl"):$(ls "$XO/runs" | grep -c x-end.json)" "1:1" "  a rotation file and a run record that do not read keep their last exported copies"
  has "$T/x8.out" "2 file(s) did not read here; their last exported copies were judged again" "  …and the export says so"
fi
chmod 644 "$XW/builder-rotation.jsonl" "$XW/run-seed-runs/x-end.json"; rm -f "$XW/run-seed-runs/x-end.json"
# days this host no longer holds: older than its oldest stay exported; with no day file at all, every one stays
XD7="$T/xdata7"; mkdir -p "$XD7/$XH/calls"
for d in 2026-09-17 2026-09-18 2026-09-19; do
  printf 'day,host,source,session,title,project,model,effort,skill,agent,entry,calls,input,output,cache_read,cache_write_5m,cache_write_1h,calls_over_200k,calls_over_400k,cost,first,last,account,branch\n' > "$XD7/$XH/calls/$d.csv"
  printf '%s,%s,claude-code,x-%s,Open build,harbor,claude-opus-5-5,high,,,cli,1,0,0,0,0,0,0,0,1.5,%sT10:00:00Z,%sT11:00:00Z,,claude/n/%s-alpha\n' "$d" "$XH" "$d" "$d" "$d" "$d" >> "$XD7/$XH/calls/$d.csv"
done
x7() { CLAUDE_REPOS_JSON="$T/no-repos.json" USAGE_HOST=$XH USAGE_DATA="$XD7" USAGE_WEEKLY="$XW" USAGE_RENDER=0 USAGE_CONFIG="$T/none.json" "$B/usage-report" export; }
x7 > /dev/null 2>&1
check "$(ls "$XD7/export/$XH/calls" | tr '\n' ' ')" "2026-09-17.csv 2026-09-18.csv 2026-09-19.csv " "export: three days out"
rm "$XD7/$XH/calls/2026-09-17.csv" "$XD7/$XH/calls/2026-09-19.csv"
x7 > /dev/null 2>&1
check "$(ls "$XD7/export/$XH/calls" | tr '\n' ' ')" "2026-09-17.csv 2026-09-18.csv " "  a day older than this host's oldest stays exported; a newer one gone here leaves"
mv "$XD7/$XH/calls" "$T/xdata7-calls"
x7 > "$T/x7.out" 2>&1
check "$(ls "$XD7/export/$XH/calls" | tr '\n' ' ')" "2026-09-17.csv 2026-09-18.csv " "  a data folder with no calls/ keeps every exported day"
has "$T/x7.out" "this host holds no day file; the 2 exported stay, judged again" "  …and the export says so"

# holds(): a folder reached by two spellings (a link beside its target) is walked under each, whichever comes first
cat > "$T/xr8.py" <<'PY13'
import importlib.machinery as m, importlib.util as u, json, os, sys
from pathlib import Path
UR, T, NP = sys.argv[1:4]
r = T + "/r8.json"
os.environ["CLAUDE_REPOS_JSON"] = r
Path(r).write_text(json.dumps({"repos": {"harbor": {}}, "scopes": {"s-c": {"repos": ["*/clients8/*/ledger8"], "confidential": True}}}))
keys = []
for i in range(6):
    for real in ("aaa", "zzz"):
        k = "x8%s%d" % (real, i)
        os.makedirs("%s/%s/%s/acme/ledger8" % (NP, k, real), exist_ok=True)
        os.symlink("%s/%s/%s" % (NP, k, real), "%s/%s/clients8" % (NP, k))
        keys.append(k)
sp = u.spec_from_loader("ur", m.SourceFileLoader("ur", UR)); mod = u.module_from_spec(sp); sp.loader.exec_module(mod)
rok = mod.export_judge("node-x")[0]
print(sorted({rok(k) for k in keys}))
# project_of: this HOME's projects folder is a bare key only where it is the projects folder keys are judged at
mod.HOME = Path(T + "/seat8")
print(mod.project_of(T + "/seat8/projects/acme-x") == "~" + "/projects/acme-x")
mod.common.PROJECTS = Path(T + "/seat8/projects")
print(mod.project_of(T + "/seat8/projects/acme-x"))
PY13
out_r8=$(python3 "$T/xr8.py" "$B/usage-report" "$T" "$NP" 2>&1)
check "$(echo "$out_r8" | sed -n 1p)" "[False]" "holds: a match under a link beside its target holds every such folder, whichever spelling the walk meets first"
check "$(echo "$out_r8" | sed -n 2p)" "True" "project_of: this HOME's projects folder, elsewhere than the projects folder, keeps its ~ form"
check "$(echo "$out_r8" | sed -n 3p)" "acme-x" "  …and where it is the projects folder, a bare key"

# a fence that changed since the last export: a day this host no longer holds stays, judged again by today's fence
# (D5-B), so its open repo's rows stay out
mv "$T/xdata7-calls" "$XD7/$XH/calls"
printf '{"repos": {"harbor": {}, "acme": {}}, "scopes": {"s-acme": {"repos": ["acme"], "confidential": true}}}\n' > "$T/frepos7.json"
CLAUDE_REPOS_JSON="$T/frepos7.json" USAGE_HOST=$XH USAGE_DATA="$XD7" USAGE_WEEKLY="$XW" USAGE_RENDER=0 USAGE_CONFIG="$T/none.json" "$B/usage-report" export > /dev/null 2>&1
check "$(ls "$XD7/export/$XH/calls" | tr '\n' ' '):$(grep -c x-2026-09-17 "$XD7/export/$XH/calls/2026-09-17.csv"):$(ls -A "$XD7/export/$XH" | grep -c fence)" "2026-09-17.csv 2026-09-18.csv :1:0" \
  "export: once the fence changed, a day this host no longer holds stays, its open rows judged again; nothing of a marker in the pulled folder"
# a link DAG (pnpm's node_modules: every package linked from the others) is walked once per real folder and pattern
# state, so a small budget still reads the repo open
cat > "$T/xr9.py" <<'PY14'
import importlib.machinery as m, importlib.util as u, json, os, sys
from pathlib import Path
UR, T, NP = sys.argv[1:4]
r = T + "/r9.json"
os.environ["CLAUDE_REPOS_JSON"] = r
os.environ["USAGE_WALK_MAX"] = "400"
Path(r).write_text(json.dumps({"repos": {"harbor": {}}, "scopes": {"s-c": {"repos": ["*/secret9"], "confidential": True}}}))
base = NP + "/dag9/node_modules/.pnpm"
pk = ["p%02d" % i for i in range(20)]
for p in pk:
    for sub in ("a", "b", "c"):
        os.makedirs("%s/%s/node_modules/%s/%s" % (base, p, p, sub), exist_ok=True)
for p in pk:
    for q in pk:
        if q != p:
            os.symlink("%s/%s/node_modules/%s" % (base, q, q), "%s/%s/node_modules/%s" % (base, p, q))
sp = u.spec_from_loader("ur", m.SourceFileLoader("ur", UR)); mod = u.module_from_spec(sp); sp.loader.exec_module(mod)
print(mod.export_judge("node-x")[0]("dag9"))
# a marker whose time is naive (a hand edit) reads as due, never stops the tick
mk = Path(T + "/naive-marker"); mk.write_text(json.dumps({"at": "2026-11-15T10:00:00"}))
print(mod.pull_due({"tz_now": mod.now_local()}, mk))
PY14
out_r9=$(python3 "$T/xr9.py" "$B/usage-report" "$T" "$NP" 2>&1)
check "$(echo "$out_r9" | sed -n 1p)" "True" "holds: a pnpm-shaped link DAG is walked once per real folder and state, inside a small budget"
check "$(echo "$out_r9" | sed -n 2p)" "True" "pull_due: a marker holding a naive time is due, never a TypeError"

# D5-B: every file the export keeps from its last run is judged again by today's fence, so a change the registry's keys
# never show still re-fences it: a glob over no listed key, an absolute glob, a checkout made later under a `*/name`
# entry; an unread rotation file's exported copy too. A marker an older build left (not UTF-8 here) goes.
XD9="$T/xdata9"; XW9="$T/xweekly9"; mkdir -p "$XD9/$XH/calls" "$XW9" "$XD9/export"
for d in 2026-09-17 2026-09-18; do
  printf 'day,host,source,session,title,project,model,effort,skill,agent,entry,calls,input,output,cache_read,cache_write_5m,cache_write_1h,calls_over_200k,calls_over_400k,cost,first,last,account,branch\n' > "$XD9/$XH/calls/$d.csv"
  for pr in harbor acme-two acme-three lab9; do
    printf '%s,%s,claude-code,x9-%s-%s,Open build,%s,claude-opus-5-5,high,,,cli,1,0,0,0,0,0,0,0,1.5,%sT10:00:00Z,%sT11:00:00Z,,claude/n/%s-alpha\n' "$d" "$XH" "$pr" "$d" "$pr" "$d" "$d" "$d" >> "$XD9/$XH/calls/$d.csv"
  done
done
printf '{"ts": "2026-09-17T10:00:00Z", "session": "x9-rot", "primary": "%s/acme-two", "branch": "claude/n/2026-09-17-rot", "model": "claude-opus-5-5", "arm": "opus-high"}\n' "$NP" > "$XW9/builder-rotation.jsonl"
printf '{"ts": "2026-09-17T10:00:00Z", "session": "x9-hbr", "primary": "%s/harbor", "branch": "claude/n/2026-09-17-hbr", "model": "claude-opus-5-5", "arm": "opus-high"}\n' "$NP" >> "$XW9/builder-rotation.jsonl"
printf '\377\376 a marker an older build wrote\n' > "$XD9/export/.$XH.fence"
x9() { printf '{"repos": {"harbor": {}, "acme-one": {}}, "scopes": {"s-acme": {"repos": %s, "confidential": true}}}\n' "$1" > "$T/frepos9.json"
       CLAUDE_REPOS_JSON="$T/frepos9.json" USAGE_HOST=$XH USAGE_DATA="$XD9" USAGE_WEEKLY="$XW9" USAGE_RENDER=0 USAGE_CONFIG="$T/none.json" "$B/usage-report" export; }
p9() { cut -d, -f6 "$XD9/export/$XH/calls/2026-09-17.csv" | sed 1d | tr '\n' ' '; }
x9 '["acme-one"]' > "$T/x9.out" 2>&1
check "$?:$(p9):$(ls -A "$XD9/export" | grep -c fence)" "0:harbor acme-two acme-three lab9 :0" \
  "export: every open repo's rows out, and a marker an older build left (not UTF-8) goes, never stopping the export"
rm "$XD9/$XH/calls/2026-09-17.csv"
chmod 000 "$XW9/builder-rotation.jsonl"
x9 '["acme-one", "acme-tw*"]' > "$T/x9.out" 2>&1
check "$?:$(p9)" "0:harbor acme-three lab9 " "  a glob over no listed key added to a confidential scope: the day this host no longer holds loses that repo's rows"
if [ -r "$XW9/builder-rotation.jsonl" ]; then echo "  skip  an unreadable rotation file (this user reads every file)"
else check "$(grep -c x9-rot "$XD9/export/$XH/builder-rotation.jsonl"):$(grep -c x9-hbr "$XD9/export/$XH/builder-rotation.jsonl")" "0:1" \
  "  an unread rotation file's exported copy, judged again: the newly fenced repo's row goes, the open one's stays"; fi
chmod 644 "$XW9/builder-rotation.jsonl"
x9 "[\"acme-one\", \"acme-tw*\", \"$NP/acme-th*\"]" > "$T/x9.out" 2>&1
check "$?:$(p9)" "0:harbor lab9 " "  an absolute glob added: that repo's rows go too"
x9 "[\"acme-one\", \"acme-tw*\", \"$NP/acme-th*\", \"*/secret9d5\"]" > "$T/x9.out" 2>&1
check "$?:$(p9)" "0:harbor lab9 " "  a \`*/name\` entry with no folder under the repo matching it: the repo stays open"
mkdir -p "$NP/lab9/secret9d5"
x9 "[\"acme-one\", \"acme-tw*\", \"$NP/acme-th*\", \"*/secret9d5\"]" > "$T/x9.out" 2>&1
check "$?:$(p9):$(cut -d, -f6 "$XD9/export/$XH/calls/2026-09-18.csv" | sed 1d | tr '\n' ' ')" "0:harbor :harbor " \
  "  the same registry once a checkout matching it is made under the repo: its rows go, the kept day's and the held one's"
rm -rf "$NP/lab9"

# the build review's round 1 on D5-B: a session an export dropped stays dropped on every day, though a day is judged from
# its exported copy (which holds none of its fenced rows); the list sits beside the export, never in the pulled folder
XDA="$T/xdataA"; XWA="$T/xweeklyA"; mkdir -p "$XDA/$XH/calls" "$XWA"
dayA() {  # dayA <day> <project>: one row of session S1 on that day
  printf 'day,host,source,session,title,project,model,effort,skill,agent,entry,calls,input,output,cache_read,cache_write_5m,cache_write_1h,calls_over_200k,calls_over_400k,cost,first,last,account,branch\n' > "$XDA/$XH/calls/$1.csv"
  printf '%s,%s,claude-code,x-hbr-%s,Open build,harbor,claude-opus-5-5,high,,,cli,1,0,0,0,0,0,0,0,1.5,%sT10:00:00Z,%sT11:00:00Z,,claude/n/%s-hbr\n' "$1" "$XH" "$1" "$1" "$1" "$1" >> "$XDA/$XH/calls/$1.csv"
  printf '%s,%s,claude-code,S1-span,Plan the migration,%s,claude-opus-5-5,high,,,cli,1,0,0,0,0,0,0,0,1.5,%sT10:00:00Z,%sT11:00:00Z,,claude/n/%s-mig\n' "$1" "$XH" "$2" "$1" "$1" "$1" >> "$XDA/$XH/calls/$1.csv"
}
xa() { CLAUDE_REPOS_JSON="$T/frepos.json" USAGE_HOST=$XH USAGE_DATA="$XDA" USAGE_WEEKLY="$XWA" USAGE_RENDER=0 USAGE_CONFIG="$T/none.json" "$B/usage-report" export; }
dayA 2026-09-18 harbor; dayA 2026-09-19 lab/vault
xa > /dev/null 2>&1
check "$(cat "$XDA/export/$XH/calls/"*.csv | grep -c S1-span):$(grep -c S1-span "$XDA/export/.$XH.hot")" "0:1" \
  "export: a session with a confidential row on one day goes from every day, and is held beside the export"
check "$(ls -A "$XDA/export/$XH" | grep -c hot):$(grep -c 'vault\|harbor\|migration' "$XDA/export/.$XH.hot")" "0:0" "  …the list outside the pulled folder, session ids and day file names alone"
printf '\377\n' >> "$XDA/$XH/calls/2026-09-19.csv"
xa > "$T/xa.out" 2>&1
check "$?:$(cat "$XDA/export/$XH/calls/"*.csv | grep -c S1-span):$(grep -c x-hbr-2026-09-18 "$XDA/export/$XH/calls/2026-09-18.csv")" "0:0:1" \
  "  its confidential day no longer parses (judged from the exported copy): its open row on the other day stays here"
dayA 2026-09-18 lab/vault; dayA 2026-09-19 harbor; rm -f "$XDA/export/.$XH.hot"; rm -rf "$XDA/export/$XH"
xa > /dev/null 2>&1; mv "$XDA/$XH/calls/2026-09-18.csv" "$T/xa-0918.csv"
xa > "$T/xa2.out" 2>&1
check "$(cat "$XDA/export/$XH/calls/"*.csv | grep -c S1-span):$(ls "$XDA/export/$XH/calls" | tr '\n' ' ')" "0:2026-09-18.csv 2026-09-19.csv " \
  "  its confidential day gone here (older than the oldest, judged from the copy): its open row on the newer day stays here"
has "$T/xa2.out" "1 session(s) stay held from an earlier export" "  …and the export says a session stays held"
# the held entry is released once its day is read from this host's own file again, and today's judge decides afresh
mv "$T/xa-0918.csv" "$XDA/$XH/calls/2026-09-18.csv"
xa > "$T/xa2.out" 2>&1
check "$(cat "$XDA/export/$XH/calls/"*.csv | grep -c S1-span):$(grep -c 'stay held' "$T/xa2.out")" "0:0" "  its day back here: released, and judged afresh (still confidential, still here)"
# a drop that clears (a scope made confidential for one export, then reverted; a walk that failed once) never holds a
# session for good: every day that fenced it is read from source, so the next export lets its open rows out again
printf '{"repos": {"harbor": {}, "lab/vault": {}}, "scopes": {"s-h": {"repos": ["harbor", "lab/*"], "confidential": true}}}\n' > "$T/frepos-all.json"
CLAUDE_REPOS_JSON="$T/frepos-all.json" USAGE_HOST=$XH USAGE_DATA="$XDA" USAGE_WEEKLY="$XWA" USAGE_RENDER=0 USAGE_CONFIG="$T/none.json" "$B/usage-report" export > /dev/null 2>&1
check "$(ls "$XDA/export/$XH/calls" 2>/dev/null | wc -l | tr -d ' '):$(grep -c x-hbr-2026-09-19 "$XDA/export/.$XH.hot")" "0:1" "  every repo confidential for one export: no day leaves, every session held"
xa > /dev/null 2>&1
check "$(cat "$XDA/export/$XH/calls/"*.csv | grep -c 'x-hbr-'):$(cat "$XDA/export/$XH/calls/"*.csv | grep -c S1-span)" "2:0" \
  "  reverted: the open sessions (one a day) leave again (their days read from source), the confidential one stays here"
cp "$XDA/export/$XH/calls/2026-09-19.csv" "$T/xa-before.csv"; printf 'not json\n' > "$XDA/export/.$XH.hot"
xa > "$T/xa.out" 2>&1
check "$?:$(cmp -s "$T/xa-before.csv" "$XDA/export/$XH/calls/2026-09-19.csv" && echo same)" "1:same" "  a held list that does not read: refused, the last export stands"
has "$T/xa.out" "does not read" "  …and says which file"
rm -f "$XDA/export/.$XH.hot"
# a row whose repo holds a NUL (no filesystem path can) is dropped, never a traceback every tick
printf '{"ts": "2026-09-19T10:00:00Z", "session": "x-nul", "primary": "har\\u0000bor", "branch": "claude/n/2026-09-19-nul", "model": "claude-opus-5-5", "arm": "opus-high"}\n' > "$XWA/builder-rotation.jsonl"
xa > "$T/xa.out" 2>&1
check "$?:$(grep -c x-nul "$XDA/export/$XH/builder-rotation.jsonl" 2>/dev/null || true)" "0:" "export: a record row whose repo holds a NUL is dropped, the export carries on"
# a lone surrogate (an escape a writer kept from a byte that did not decode): in a repo, the row is dropped; in an open
# row's text, it leaves as its escape; never a traceback every tick
printf '{"ts": "2026-09-19T10:00:00Z", "session": "x-sur", "primary": "har\\ud800bor", "branch": "claude/n/2026-09-19-sur", "model": "claude-opus-5-5", "arm": "opus-high"}\n' > "$XWA/builder-rotation.jsonl"
printf '{"ts": "2026-09-19T10:00:00Z", "session": "x-caf", "primary": "%s/harbor", "topic": "caf\\udc80", "branch": "claude/n/2026-09-19-caf", "model": "claude-opus-5-5", "arm": "opus-high"}\n' "$NP" >> "$XWA/builder-rotation.jsonl"
xa > "$T/xa.out" 2>&1
check "$?:$(grep -c x-sur "$XDA/export/$XH/builder-rotation.jsonl"):$(grep -c 'x-caf.*caf\\udc80' "$XDA/export/$XH/builder-rotation.jsonl")" "0:0:1" \
  "export: a lone surrogate in a row's repo drops it; in an open row's text it leaves escaped; the export carries on"
rm -f "$XWA/builder-rotation.jsonl"
# one export at a time: a second waits for the lock the first holds
python3 - "$XDA/export/.$XH.lock" "$T/xa-locked" <<'PYL' &
import fcntl, sys, time
fh = open(sys.argv[1], "a"); fcntl.flock(fh, fcntl.LOCK_EX); open(sys.argv[2], "w").close(); time.sleep(6)
PYL
lockpid=$!
for _ in 1 2 3 4 5 6 7 8 9 10; do [ -e "$T/xa-locked" ] && break; sleep 0.3; done
# a bound in python: macOS ships no timeout(1)
waited=$(python3 -c 'import subprocess, sys
try:
    subprocess.run(sys.argv[1:], timeout=2, capture_output=True); print("ran")
except subprocess.TimeoutExpired:
    print("waited")' env CLAUDE_REPOS_JSON="$T/frepos.json" USAGE_HOST=$XH USAGE_DATA="$XDA" USAGE_WEEKLY="$XWA" USAGE_RENDER=0 USAGE_CONFIG="$T/none.json" "$B/usage-report" export)
check "$waited" "waited" "export: a second export waits while another holds the lock"
kill "$lockpid" 2>/dev/null; wait "$lockpid" 2>/dev/null

# the narrow round on round 2: a session is held with every day it was dropped from, not only the days of its rows that
# fired, so a later copy of a day that lost its row (judged from the copy) keeps it held once the firing row clears
XDB="$T/xdataB"; mkdir -p "$XDB/$XH/calls" "$NP/labh/app/secret" "$NP/labh/web"
dayB() {  # dayB <day> <S1's project>: S1 there, S2 in harbor
  printf 'day,host,source,session,title,project,model,effort,skill,agent,entry,calls,input,output,cache_read,cache_write_5m,cache_write_1h,calls_over_200k,calls_over_400k,cost,first,last,account,branch\n' > "$XDB/$XH/calls/$1.csv"
  printf '%s,%s,claude-code,S1-hb,Lab build,%s,claude-opus-5-5,high,,,cli,1,0,0,0,0,0,0,0,1.5,%sT10:00:00Z,%sT11:00:00Z,,claude/n/%s-s1\n' "$1" "$XH" "$2" "$1" "$1" "$1" >> "$XDB/$XH/calls/$1.csv"
  printf '%s,%s,claude-code,S2-hb,Open build,harbor,claude-opus-5-5,high,,,cli,1,0,0,0,0,0,0,0,1.5,%sT10:00:00Z,%sT11:00:00Z,,claude/n/%s-s2\n' "$1" "$XH" "$1" "$1" "$1" >> "$XDB/$XH/calls/$1.csv"
}
printf '{"repos": {"harbor": {}}, "scopes": {"qz-sealed": {"repos": ["labh/*/secret"], "confidential": true}}}\n' > "$T/freposB.json"
xb() { CLAUDE_REPOS_JSON="$T/freposB.json" USAGE_HOST=$XH USAGE_DATA="$XDB" USAGE_WEEKLY="$XWA" USAGE_RENDER=0 USAGE_CONFIG="$T/none.json" "$B/usage-report" export; }
dayB 2026-11-18 labh/app; dayB 2026-11-19 labh/web; dayB 2026-11-20 harbor
xb > /dev/null 2>&1
check "$(cat "$XDB/export/$XH/calls/"*.csv | grep -c S1-hb):$(cat "$XDB/export/$XH/calls/"*.csv | grep -c S2-hb):$(python3 -c 'import json, sys; print(" ".join(json.load(open(sys.argv[1]))["S1-hb"]))' "$XDB/export/.$XH.hot")" \
  "0:3:2026-11-18.csv 2026-11-19.csv 2026-11-20.csv" "export: a session fenced on one day is held with every day it was dropped from"
printf '\377\n' >> "$XDB/$XH/calls/2026-11-19.csv"; mv "$NP/labh/app/secret" "$NP/labh/web/secret"
xb > "$T/xb.out" 2>&1
check "$?:$(cat "$XDB/export/$XH/calls/"*.csv | grep -c S1-hb):$(grep -c S1-hb "$XDB/export/.$XH.hot")" "0:0:1" \
  "  its firing row cleared while a day it was dropped from reads from the copy: still held, none of its rows leave"
dayB 2026-11-19 labh/web; rm -rf "$NP/labh/web/secret"
xb > "$T/xb.out" 2>&1
check "$?:$(cat "$XDB/export/$XH/calls/"*.csv | grep -c S1-hb):$(grep -c S1-hb "$XDB/export/.$XH.hot")" "0:3:0" \
  "  every such day read from source and nothing fences it: released, its rows leave"
rm -rf "$NP/labh"

# the build review on the merge: a record row whose text names a path a confidential glob takes stays here, as the
# push's fence_records keeps it here (embedded_judge, one test for both)
XDE="$T/xdataE"; XWE="$T/xweeklyE"; mkdir -p "$XDE/$XH/calls" "$XWE" "$NP/labe/app/secret" "$NP/harbor"
printf '{"repos": {"harbor": {}}, "scopes": {"qz-sealed": {"repos": ["labe/*/secret", "/srv/vaults/*/keys"], "confidential": true}}}\n' > "$T/freposE.json"
printf '{"repo": "%s/harbor", "project": "harbor", "branch": "claude/n/2026-09-19-e1", "session": "e-1", "pairs": [{"a": "reads %s/labe/app/secret/token.py and finds it fine"}]}\n' "$NP" "$NP" > "$XDE/review-gate.jsonl"
printf '{"repo": "%s/harbor", "project": "harbor", "branch": "claude/n/2026-09-19-e2", "session": "e-2", "pairs": [{"a": "a plain claim"}]}\n' "$NP" >> "$XDE/review-gate.jsonl"
printf '{"repo": "%s/harbor", "project": "harbor", "branch": "claude/n/2026-09-19-e3", "session": "e-3", "pairs": [{"a": "see labe/app/secret/notes.md"}]}\n' "$NP" >> "$XDE/review-gate.jsonl"
printf '{"ts": "2026-09-19T10:00:00Z", "session": "e-4", "primary": "%s/harbor", "branch": "claude/n/2026-09-19-e4", "model": "claude-opus-5-5", "arm": "opus-high", "last_answer": "copied /srv/vaults/acme/keys/id into the fixture"}\n' "$NP" > "$XWE/builder-rotation.jsonl"
printf '{"ts": "2026-09-19T10:00:00Z", "session": "e-5", "primary": "%s/harbor", "branch": "claude/n/2026-09-19-e5", "model": "claude-opus-5-5", "arm": "opus-high", "last_answer": "done"}\n' "$NP" >> "$XWE/builder-rotation.jsonl"
CLAUDE_REPOS_JSON="$T/freposE.json" USAGE_HOST=$XH USAGE_DATA="$XDE" USAGE_WEEKLY="$XWE" USAGE_RENDER=0 USAGE_CONFIG="$T/none.json" "$B/usage-report" export > "$T/xe.out" 2>&1
check "$?:$(python3 -c 'import json, sys; print(" ".join(json.loads(l)["session"] for f in sys.argv[1:] for l in open(f)))' "$XDE/export/$XH/review-gate.jsonl" "$XDE/export/$XH/builder-rotation.jsonl")" "0:e-2 e-5" \
  "export: a record row naming a confidential glob's path (absolute, projects-relative or an absolute glob's) stays here"

# the build review on the merge: the whole build reads the node folders once (peers_snapshot), so a key that does not
# read for a moment mid-build never fences every row and so never removes the exported days, a pruned one included
XDF="$T/xdataF"; mkdir -p "$XDF/$XH/calls"
for d in 2026-09-17 2026-09-19; do
  printf 'day,host,source,session,title,project,model,effort,skill,agent,entry,calls,input,output,cache_read,cache_write_5m,cache_write_1h,calls_over_200k,calls_over_400k,cost,first,last,account,branch\n%s,%s,claude-code,s-%s,t,harbor,claude-opus-5-5,high,,,cli,1,0,0,0,0,0,0,0,1.5,%sT10:00:00Z,%sT11:00:00Z,,claude/n/x\n' "$d" "$XH" "$d" "$d" "$d" > "$XDF/$XH/calls/$d.csv"
done
xf() { CLAUDE_REPOS_JSON="$T/frepos.json" USAGE_HOST=$XH USAGE_DATA="$XDF" USAGE_WEEKLY="$XWA" USAGE_RENDER=0 USAGE_CONFIG="$T/none.json" "$@"; }
xf "$B/usage-report" export > /dev/null 2>&1; rm "$XDF/$XH/calls/2026-09-17.csv"
cat > "$T/xf.py" <<'PYF'
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("ur", sys.argv[1])
spec = importlib.util.spec_from_loader("ur", loader); m = importlib.util.module_from_spec(spec); loader.exec_module(m)
real, real_fr = m._peers_read, m.fence_rows
inside = [False]
def fr(*a, **k):
    inside[0] = True
    try:
        return real_fr(*a, **k)
    finally:
        inside[0] = False
def flaky(parsed=None):
    # a key that does not read for the moment fence_rows would read it, and reads before and after
    w, p, l = real(parsed)
    return ("the nodes here cannot be told: a key does not read", p, l) if inside[0] else (w, p, l)
m._peers_read, m.fence_rows = flaky, fr
print(m.cmd_export(m.load_config()))
PYF
xf python3 "$T/xf.py" "$B/usage-report" > "$T/xf.out" 2>&1
check "$(tail -1 "$T/xf.out"):$(ls "$XDF/export/$XH/calls" | tr '\n' ' '):$(cat "$XDF/export/.$XH.hot" 2>/dev/null | grep -c 's-2026')" "True:2026-09-17.csv 2026-09-19.csv :0" \
  "export: a node folder unreadable mid-build fences nothing alone: the exported days, the pruned one too, stand"

# round 2 on the merge: one set of sessions for every part, as the push's session-wide rule. A session export_copy drops
# loses its record rows, run record and dispatch block; a session a record row fences loses its day-CSV rows, and stays
# held once the record is gone
XDG="$T/xdataG"; XWG="$T/xweeklyG"; mkdir -p "$XDG/$XH/calls" "$XWG/run-seed-runs" "$NP/harbor" "$NP/lab/vault"
SA=aaaaaaaa-1111-2222-3333-444444444444; SB=bbbbbbbb-1111-2222-3333-444444444444; SC=cccccccc-1111-2222-3333-444444444444
{ printf 'day,host,source,session,title,project,model,effort,skill,agent,entry,calls,input,output,cache_read,cache_write_5m,cache_write_1h,calls_over_200k,calls_over_400k,cost,first,last,account,branch\n'
  printf '2026-09-19,%s,claude-code,%s,Mixed run,lab/vault,claude-opus-5-5,high,,,cli,1,0,0,0,0,0,0,0,1.5,2026-09-19T10:00:00Z,2026-09-19T11:00:00Z,,claude/n/2026-09-19-mix\n' "$XH" "$SA"
  printf '2026-09-19,%s,claude-code,%s,Mixed run,harbor,claude-opus-5-5,high,,,cli,1,0,0,0,0,0,0,0,1.5,2026-09-19T10:00:00Z,2026-09-19T11:00:00Z,,claude/n/2026-09-19-mix\n' "$XH" "$SA"
  printf '2026-09-19,%s,claude-code,%s,Port the ledger import,harbor,claude-opus-5-5,high,,,cli,1,0,0,0,0,0,0,0,1.5,2026-09-19T10:00:00Z,2026-09-19T11:00:00Z,,claude/n/2026-09-19-ledger\n' "$XH" "$SB"
  printf '2026-09-19,%s,claude-code,%s,Open run,harbor,claude-opus-5-5,high,,,cli,1,0,0,0,0,0,0,0,1.5,2026-09-19T10:00:00Z,2026-09-19T11:00:00Z,,claude/n/2026-09-19-open\n' "$XH" "$SC"; } > "$XDG/$XH/calls/2026-09-19.csv"
for x in "$SA:mix" "$SC:open"; do
  printf '{"ts": "2026-09-19T10:00:00Z", "session": "%s", "primary": "%s/harbor", "branch": "claude/n/2026-09-19-%s", "model": "claude-opus-5-5", "arm": "opus-high"}\n' "${x%%:*}" "$NP" "${x#*:}" >> "$XWG/builder-rotation.jsonl"
  python3 -c 'import json, sys; json.dump({"session": sys.argv[2], "repo": sys.argv[3] + "/harbor", "branch": "claude/n/2026-09-19-" + sys.argv[4], "topic": sys.argv[4], "started": 1790000000}, open(sys.argv[1] + "/run-seed-runs/" + sys.argv[2] + ".json", "w"))' "$XWG" "${x%%:*}" "$NP" "${x#*:}"
  { printf '== Sat Sep 19 10:00:00 PDT 2026 dispatch claude/n/2026-09-19-%s (claude-opus-5-5 high) in %s/harbor\n' "${x#*:}" "$NP"
    printf '== started: claude/n/2026-09-19-%s, session %s\n' "${x#*:}" "${x%%:*}"; } > "$XWG/2026-09-19-dispatch-${x#*:}.log"
done
printf '{"repo": "%s/harbor", "project": "harbor", "branch": "claude/n/2026-09-19-mix", "session": "%s", "pairs": [{"a": "fine"}]}\n' "$NP" "$SA" > "$XDG/review-gate.jsonl"
printf '{"repo": "%s/lab/vault/.claude/worktrees/ledger", "project": "harbor", "branch": "claude/n/2026-09-19-ledger", "session": "%s", "pairs": [{"a": "fine"}]}\n' "$NP" "$SB" >> "$XDG/review-gate.jsonl"
printf '{"repo": "%s/harbor", "project": "harbor", "branch": "claude/n/2026-09-19-open", "session": "%s", "pairs": [{"a": "fine"}]}\n' "$NP" "$SC" >> "$XDG/review-gate.jsonl"
xg() { CLAUDE_REPOS_JSON="$T/frepos.json" USAGE_HOST=$XH USAGE_DATA="$XDG" USAGE_WEEKLY="$XWG" USAGE_RENDER=0 USAGE_CONFIG="$T/none.json" "$B/usage-report" export; }
xg > "$T/xg.out" 2>&1
XG="$XDG/export/$XH"
check "$?:$(cat "$XG/calls/"*.csv "$XG/builder-rotation.jsonl" "$XG/review-gate.jsonl" "$XG/dispatch/"* 2>/dev/null | grep -c "$SA"):$(ls "$XG/runs" | tr '\n' ' ')" "0:0:$SC.json " \
  "export: a session its day CSVs fence leaves no record row, run record or dispatch block"
check "$(grep -c "$SB" "$XG/calls/2026-09-19.csv"):$(grep -c "$SC" "$XG/calls/2026-09-19.csv"):$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1])).get(sys.argv[2]))' "$XDG/export/.$XH.hot" "$SB")" \
  "0:1:['(records)', '2026-09-19.csv']" "  a session a record row fences (a confidential worktree) leaves no day-CSV row, held under (records)"
check "$(cat "$XG/dispatch/2026-09-19-dispatch-open.log" | wc -l | tr -d ' '):$(ls -A "$XDG/export" | grep -c '\.[0-9]')" "2:0" \
  "  the open session's block leaves whole; no temp file beside the folder"
ino=$(python3 -c 'import os, sys; print(os.stat(sys.argv[1]).st_ino)' "$XG/review-gate.jsonl")
sed -i.bak '/ledger/d' "$XDG/review-gate.jsonl" && rm -f "$XDG/review-gate.jsonl.bak"
xg > /dev/null 2>&1
check "$(grep -c "$SB" "$XG/calls/2026-09-19.csv"):$(python3 -c 'import os, sys; print(os.stat(sys.argv[1]).st_ino == int(sys.argv[2]))' "$XG/review-gate.jsonl" "$ino")" "0:True" \
  "  the record gone: the session stays held (the push's taint only widens); an unchanged file is not placed again"
# a session line glued to another run's unterminated output leaves from its own `== claude ` on, never the text before it
{ printf '== Sat Sep 19 10:00:00 PDT 2026 dispatch claude/n/2026-09-18-t (claude-opus-5-5 high) in %s/lab/vault\n' "$NP"
  printf '== Sat Sep 19 10:01:00 PDT 2026 dispatch claude/n/2026-09-19-t (claude-opus-5-5 high) in %s/harbor\n' "$NP"
  printf 'GLUED STEP 3 of the other run, unterminated== claude 4242, session dddddddd-1111-2222-3333-444444444444, screen run-harbor-t, Remote Control\n'; } > "$XWG/2026-09-19-dispatch-t.log"
xg > /dev/null 2>&1
check "$(grep -c 'GLUED' "$XG/dispatch/2026-09-19-dispatch-t.log"):$(grep -c '^== claude 4242, session dddddddd' "$XG/dispatch/2026-09-19-dispatch-t.log")" "0:1" \
  "export: a glued session line leaves cut at its own == claude, the other run's output stays here"
rm -f "$XWG/2026-09-19-dispatch-t.log"
# the node's own name both ways: a rotation row naming its `wharf-runs/host` row, where the kernel's name differs
HC="$T/hconfig"; mkdir -p "$HC/regatta" "$HC/wharf-runs"; cp "$T/config/regatta/projects" "$HC/regatta/projects"; printf 's-hidden-agent\n' > "$HC/wharf-runs/host"
XDH="$T/xdataH"; XWH="$T/xweeklyH"; mkdir -p "$XDH/instance-7/calls" "$XWH"
printf '{"ts": "2026-09-19T10:00:00Z", "session": "x-own", "primary": "%s/harbor", "host": "s-hidden-agent", "branch": "claude/s-hidden-agent/2026-09-19-own", "model": "claude-opus-5-5", "arm": "opus-high"}\n' "$NP" > "$XWH/builder-rotation.jsonl"
REGATTA_CONFIG="$HC" CLAUDE_REPOS_JSON="$T/frepos.json" USAGE_HOST=instance-7 USAGE_DATA="$XDH" USAGE_WEEKLY="$XWH" USAGE_RENDER=0 USAGE_CONFIG="$T/none.json" "$B/usage-report" export > /dev/null 2>&1
check "$?:$(grep -c x-own "$XDH/export/instance-7/builder-rotation.jsonl" 2>/dev/null)" "0:1" \
  "export: a row naming the node's wharf-runs/host row leaves where the kernel's name differs"

# round 3: the text a dispatch line is judged by is the text kept; every session id of a line is read; a branch whose
# start line names a dropped session has its header refused, so two interleaved runs of one topic each get their own
SO=0000aaaa-1111-2222-3333-444444444444; SN=99999999-1111-2222-3333-444444444444
{ printf '== Sat Sep 19 10:00:00 PDT 2026 dispatch claude/n/2026-09-19-g (claude-opus-5-5 high) in %s/harbor\n' "$NP"
  printf '== s-hidden ledger for %s/lab/vault/q3, unterminated== claude 4242, session %s, screen run-harbor-g, Remote Control\n' "$NP" "$SN"; } > "$XWG/2026-09-19-dispatch-g.log"
{ printf '== Sat Sep 19 10:00:00 PDT 2026 dispatch claude/n/2026-09-19-i (claude-opus-5-5 high) in %s/harbor\n' "$NP"
  printf 'tool said session %s ok== claude 4243, session %s, screen run-harbor-i, Remote Control\n' "$SO" "$SA"; } > "$XWG/2026-09-19-dispatch-i.log"
{ printf '== Sat Sep 19 10:00:00 PDT 2026 dispatch claude/mac/2026-09-19-u (claude-opus-5-5 high) in %s/harbor\n' "$NP"
  printf '== Sat Sep 19 10:00:05 PDT 2026 dispatch claude/n/2026-09-19-u (claude-opus-5-5 high) in %s/harbor\n' "$NP"
  printf '== started: claude/mac/2026-09-19-u, session %s\n' "$SA"
  printf '== started: claude/n/2026-09-19-u, session %s\n' "$SN"; } > "$XWG/2026-09-19-dispatch-u.log"
xg > /dev/null 2>&1
check "$(grep -c 's-hidden ledger' "$XG/dispatch/2026-09-19-dispatch-g.log"):$(grep -c "^== claude 4242, session $SN" "$XG/dispatch/2026-09-19-dispatch-g.log")" "0:1" \
  "export: a glued dispatch line starting '== ' is judged and kept from its own == claude, its head stays here"
check "$(cat "$XG/dispatch/2026-09-19-dispatch-i.log" 2>/dev/null | grep -c "$SA")" "0" "  a line naming a dropped session after another id stays here"
check "$(grep -c 'claude/mac/2026-09-19-u' "$XG/dispatch/2026-09-19-dispatch-u.log"):$(grep -c "claude/n/2026-09-19-u" "$XG/dispatch/2026-09-19-dispatch-u.log")" "0:2" \
  "  two interleaved runs of a topic: the dropped session's header stays here, the open run's header and start leave"
rm -f "$XWG"/2026-09-19-dispatch-[giu].log
# a row no path can be made of (a lone high surrogate beside a slash) or whose session is not a string is dropped, the
# export carries on
printf '{"ts": "2026-09-19T10:00:00Z", "session": "x-hi", "primary": "%s/harbor", "topic": "see a/b\\ud800", "branch": "claude/n/2026-09-19-hi", "model": "claude-opus-5-5", "arm": "opus-high"}\n' "$NP" >> "$XWG/builder-rotation.jsonl"
printf '{"ts": "2026-09-19T10:00:00Z", "session": {"a": 1}, "primary": "%s/harbor", "branch": "claude/n/2026-09-19-dict", "model": "claude-opus-5-5", "arm": "opus-high"}\n' "$NP" >> "$XWG/builder-rotation.jsonl"
python3 -c 'import json, sys; json.dump({"session": ["x"], "repo": sys.argv[2] + "/harbor", "branch": "claude/n/2026-09-19-list", "topic": "list", "started": 1790000000}, open(sys.argv[1] + "/run-seed-runs/x-list.json", "w"))' "$XWG" "$NP"
xg > "$T/xg2.out" 2>&1
check "$?:$(grep -c 'x-hi\|2026-09-19-dict' "$XG/builder-rotation.jsonl"):$(grep -c "$SC" "$XG/builder-rotation.jsonl"):$(ls "$XG/runs" | grep -c list)" "0:0:1:0" \
  "export: a row with a lone high surrogate in a path, or a session that is no string, is dropped; the export carries on"
rm -f "$XWG/run-seed-runs/x-list.json"
# a record row's session is fenced by the scope rule, never the disk walk: a folder the walk cannot list for one export
# holds the row and the day, and once it lists again the session is released, never held for good under (records)
XDI="$T/xdataI"; XWI="$T/xweeklyI"; mkdir -p "$XDI/$XH/calls" "$XWI" "$NP/harbor/locked"
printf '{"repos": {"harbor": {}}, "scopes": {"qz-sealed": {"repos": ["*/secret"], "confidential": true}}}\n' > "$T/freposI.json"
{ printf 'day,host,source,session,title,project,model,effort,skill,agent,entry,calls,input,output,cache_read,cache_write_5m,cache_write_1h,calls_over_200k,calls_over_400k,cost,first,last,account,branch\n'
  printf '2026-09-19,%s,claude-code,%s,Walk run,harbor,claude-opus-5-5,high,,,cli,1,0,0,0,0,0,0,0,1.5,2026-09-19T10:00:00Z,2026-09-19T11:00:00Z,,claude/n/2026-09-19-walk\n' "$XH" "$SC"; } > "$XDI/$XH/calls/2026-09-19.csv"
printf '{"ts": "2026-09-19T10:00:00Z", "session": "%s", "primary": "%s/harbor", "branch": "claude/n/2026-09-19-walk", "model": "claude-opus-5-5", "arm": "opus-high"}\n' "$SC" "$NP" > "$XWI/builder-rotation.jsonl"
xi() { CLAUDE_REPOS_JSON="$T/freposI.json" USAGE_HOST=$XH USAGE_DATA="$XDI" USAGE_WEEKLY="$XWI" USAGE_RENDER=0 USAGE_CONFIG="$T/none.json" "$B/usage-report" export; }
chmod 000 "$NP/harbor/locked"; xi > /dev/null 2>&1; chmod 755 "$NP/harbor/locked"
check "$(cat "$XDI/export/$XH/calls/"*.csv 2>/dev/null | grep -c "$SC"):$(grep -c 'records' "$XDI/export/.$XH.hot")" "0:0" \
  "export: a folder the walk cannot list holds the repo's rows here, its session never under (records)"
xi > /dev/null 2>&1
check "$(grep -c "$SC" "$XDI/export/$XH/calls/2026-09-19.csv"):$(grep -c "$SC" "$XDI/export/$XH/builder-rotation.jsonl"):$(grep -c "$SC" "$XDI/export/.$XH.hot")" "1:1:0" \
  "  the folder lists again: the session is released, its day row and record row leave"
rm -rf "$NP/harbor/locked"

# the narrow round on round 3: a record row's taint keeps every clause of the scope rule but the disk walk (a `~` entry,
# a `**` entry's own folder); dispatch logs: a held run with no start line (`--start`) or a glued one is refused by its
# own screen or start text, an open run before a held one keeps its lines, and a dropped session's text glued before
# a header drops the run before it
XDJ="$T/xdataJ"; XWJ="$T/xweeklyJ"; mkdir -p "$XDJ/$XH/calls" "$XWJ"
printf '{"repos": {"harbor": {}}, "scopes": {"qz-sealed": {"repos": ["%s/work/acme-j", "acmeh/**"], "confidential": true}}}\n' '~' > "$T/freposJ.json"   # the ~ apart: the publish gate reads a literal home path
SW=eeee0001-1111-2222-3333-444444444444; SX=eeee0002-1111-2222-3333-444444444444
{ printf 'day,host,source,session,title,project,model,effort,skill,agent,entry,calls,input,output,cache_read,cache_write_5m,cache_write_1h,calls_over_200k,calls_over_400k,cost,first,last,account,branch\n'
  for x in "$SW" "$SX" "$SC"; do printf '2026-09-19,%s,claude-code,%s,Open part,harbor,claude-opus-5-5,high,,,cli,1,0,0,0,0,0,0,0,1.5,2026-09-19T10:00:00Z,2026-09-19T11:00:00Z,,claude/n/2026-09-19-j\n' "$XH" "$x"; done; } > "$XDJ/$XH/calls/2026-09-19.csv"
printf '{"ts": "2026-09-19T10:00:00Z", "session": "%s", "primary": "%s/work/acme-j", "branch": "claude/n/2026-09-19-w", "model": "claude-opus-5-5", "arm": "opus-high"}\n' "$SW" '~' > "$XWJ/builder-rotation.jsonl"
printf '{"ts": "2026-09-19T10:00:00Z", "session": "%s", "primary": "%s/acmeh", "branch": "claude/n/2026-09-19-x", "model": "claude-opus-5-5", "arm": "opus-high"}\n' "$SX" "$NP" >> "$XWJ/builder-rotation.jsonl"
CLAUDE_REPOS_JSON="$T/freposJ.json" USAGE_HOST=$XH USAGE_DATA="$XDJ" USAGE_WEEKLY="$XWJ" USAGE_RENDER=0 USAGE_CONFIG="$T/none.json" "$B/usage-report" export > /dev/null 2>&1
check "$(grep -c "$SW\|$SX" "$XDJ/export/$XH/calls/2026-09-19.csv"):$(grep -c "$SC" "$XDJ/export/$XH/calls/2026-09-19.csv"):$(python3 -c 'import json, sys; print(sum("(records)" in v for v in json.load(open(sys.argv[1])).values()))' "$XDJ/export/.$XH.hot")" "0:1:2" \
  "export: a record row in a confidential ~ entry or a ** entry's own folder fences its session's day rows (no walk needed)"
SH=ffff0001-1111-2222-3333-444444444444; SO2=ffff0002-1111-2222-3333-444444444444
{ printf '== Sat Sep 19 10:00:00 PDT 2026 dispatch claude/n/2026-09-19-v (claude-opus-5-5 high) in %s/harbor\n' "$NP"
  printf '== Sat Sep 19 10:00:05 PDT 2026 dispatch claude/m/2026-09-19-v (claude-opus-5-5 high) in %s/dock\n' "$NP"
  printf '== claude 11, session %s, screen run-harbor-v, Remote Control\n' "$SA"
  printf '== started: claude/m/2026-09-19-v, session %s\n' "$SO2"
  printf '== claude 12, session %s, screen run-dock-v, Remote Control\n' "$SO2"; } > "$XWG/2026-09-19-dispatch-v.log"
{ printf '== Sat Sep 19 10:00:00 PDT 2026 dispatch claude/n/2026-09-19-w (claude-opus-5-5 high) in %s/harbor\n' "$NP"
  printf '== Sat Sep 19 10:00:05 PDT 2026 dispatch claude/m/2026-09-19-w (claude-opus-5-5 high) in %s/dock\n' "$NP"
  printf 'partial out== started: claude/n/2026-09-19-w, session %s\n' "$SA"
  printf '== started: claude/m/2026-09-19-w, session %s\n' "$SO2"; } > "$XWG/2026-09-19-dispatch-w.log"
{ printf '== Sat Sep 19 09:00:00 PDT 2026 dispatch claude/m/2026-09-19-s (claude-opus-5-5 high) in %s/harbor\n' "$NP"
  printf '== builder coin: opus-high:1 — claude-opus-5-5 high\n'
  printf '== claude 13, session %s, screen run-harbor-s, Remote Control\n' "$SO2"
  printf '== started: claude/m/2026-09-19-s, session %s\n' "$SO2"
  printf '== exit 0 at Sat Sep 19 09:30:00 PDT 2026\n'
  printf '== Sat Sep 19 10:00:00 PDT 2026 dispatch claude/n/2026-09-19-s (claude-opus-5-5 high) in %s/harbor\n' "$NP"
  printf '== started: claude/n/2026-09-19-s, session %s\n' "$SA"; } > "$XWG/2026-09-19-dispatch-s.log"
{ printf '== Sat Sep 19 10:00:00 PDT 2026 dispatch claude/n/2026-09-19-y (claude-opus-5-5 high) in %s/harbor\n' "$NP"
  printf 'resuming session %s now== Sat Sep 19 10:05:00 PDT 2026 dispatch claude/m/2026-09-19-y (claude-opus-5-5 high) in %s/dock\n' "$SA" "$NP"
  printf '== started: claude/m/2026-09-19-y, session %s\n' "$SO2"; } > "$XWG/2026-09-19-dispatch-y.log"
xg > /dev/null 2>&1
check "$(grep -c 'claude/n/2026-09-19-v' "$XG/dispatch/2026-09-19-dispatch-v.log"):$(grep -c "$SO2" "$XG/dispatch/2026-09-19-dispatch-v.log")" "0:2" \
  "export: a held run with no start line (its screen) stays here, the other run of its topic leaves whole"
check "$(grep -c 'claude/n/2026-09-19-w' "$XG/dispatch/2026-09-19-dispatch-w.log"):$(grep -c "claude/m/2026-09-19-w" "$XG/dispatch/2026-09-19-dispatch-w.log")" "0:2" \
  "  a glued start line naming a dropped session refuses its run's header too"
check "$(cat "$XG/dispatch/2026-09-19-dispatch-s.log" | wc -l | tr -d ' '):$(grep -c "claude/n/2026-09-19-s" "$XG/dispatch/2026-09-19-dispatch-s.log")" "5:0" \
  "  an open run that ended before a held run keeps its coin, session, start and exit lines"
check "$(grep -c 'claude/n/2026-09-19-y' "$XG/dispatch/2026-09-19-dispatch-y.log"):$(grep -c "claude/m/2026-09-19-y" "$XG/dispatch/2026-09-19-dispatch-y.log")" "0:2" \
  "  a dropped session's text glued before a header drops the run before it"
{ printf '== Sat Sep 19 10:00:00 PDT 2026 dispatch claude/n/2026-09-19-z (claude-opus-5-5 high) in %s/harbor\n' "$NP"
  printf '== resuming session %s now== Sat Sep 19 10:05:00 PDT 2026 dispatch claude/m/2026-09-19-z (claude-opus-5-5 high) in %s/dock\n' "$SA" "$NP"
  printf '== started: claude/m/2026-09-19-z, session %s\n' "$SO2"; } > "$XWG/2026-09-19-dispatch-z.log"
xg > /dev/null 2>&1
check "$(grep -c 'claude/n/2026-09-19-z' "$XG/dispatch/2026-09-19-dispatch-z.log"):$(grep -c "claude/m/2026-09-19-z" "$XG/dispatch/2026-09-19-dispatch-z.log")" "0:2" \
  "  …and so does one whose glued text itself starts '== ' (where the header's match begins)"
rm -f "$XWG"/2026-09-19-dispatch-[vwsyz].log

# the build review of the fix round: a non-trailing `**` holds nothing by its head; a Codex thread whose cwd entered a
# confidential checkout fences its rotation row's session (the push's rollout taint); an empty node's export is still a folder
XDK="$T/xdataK"; XWK="$T/xweeklyK"; mkdir -p "$XDK/$XH/calls" "$XWK" "$T/codexK/sessions"
printf '{"repos": {"harbor": {}}, "scopes": {"qz-sealed": {"repos": ["**/secretq", "harbor/**/bq", "lab/vault"], "confidential": true}}}\n' > "$T/freposK.json"
SK=abab0001-1111-2222-3333-444444444444
printf 'day,host,source,session,title,project,model,effort,skill,agent,entry,calls,input,output,cache_read,cache_write_5m,cache_write_1h,calls_over_200k,calls_over_400k,cost,first,last,account,branch\n2026-09-19,%s,claude-code,%s,Open part,harbor,claude-opus-5-5,high,,,cli,1,0,0,0,0,0,0,0,1.5,2026-09-19T10:00:00Z,2026-09-19T11:00:00Z,,claude/n/2026-09-19-k\n' "$XH" "$SK" > "$XDK/$XH/calls/2026-09-19.csv"
for s in "$SK" codex-k-1; do printf '{"ts": "2026-09-19T10:00:00Z", "session": "%s", "primary": "%s/harbor", "branch": "claude/n/2026-09-19-k", "model": "gpt-5.5", "arm": "codex"}\n' "$s" "$NP"; done > "$XWK/builder-rotation.jsonl"
{ printf '{"type": "session_meta", "payload": {"id": "codex-k-1", "cwd": "%s/harbor"}}\n' "$NP"
  printf '{"type": "turn_context", "payload": {"cwd": "%s/lab/vault"}}\n' "$NP"; } > "$T/codexK/sessions/rollout-k.jsonl"
CLAUDE_REPOS_JSON="$T/freposK.json" USAGE_CODEX="$T/codexK" USAGE_HOST=$XH USAGE_DATA="$XDK" USAGE_WEEKLY="$XWK" USAGE_RENDER=0 USAGE_CONFIG="$T/none.json" "$B/usage-report" export > /dev/null 2>&1
check "$(grep -c "$SK" "$XDK/export/$XH/calls/2026-09-19.csv"):$(grep -c "$SK" "$XDK/export/$XH/builder-rotation.jsonl"):$(grep -c codex-k-1 "$XDK/export/$XH/builder-rotation.jsonl")" "1:1:0" \
  "export: '**/x' and 'a/**/b' with nothing below hold no repo; a Codex thread that entered a confidential checkout keeps its row here"
check "$(python3 -c 'import json, sys; h = json.load(open(sys.argv[1])); print(sorted(k for k, v in h.items() if "(records)" in v))' "$XDK/export/.$XH.hot")" "['codex-k-1']" \
  "  …held under (records), and the open session is not"
XDN="$T/xdataN"; mkdir -p "$XDN" "$T/xweeklyN"
CLAUDE_REPOS_JSON="$T/frepos.json" USAGE_HOST=$XH USAGE_DATA="$XDN" USAGE_WEEKLY="$T/xweeklyN" USAGE_RENDER=0 USAGE_CONFIG="$T/none.json" "$B/usage-report" export > /dev/null 2>&1
check "$?:$([ -d "$XDN/export/$XH" ] && echo dir):$(ls -A "$XDN/export/$XH" | wc -l | tr -d ' ')" "0:dir:0" \
  "export: a node with nothing to export yet still has its folder (the pull reads it)"
# a file the export removes while the pull lists it (rsync's exit 24): one more pass, with --delete, and the pull is ok
mkdir -p "$T/pullbin24"
cat > "$T/pullbin24/rsync" <<SH
#!/bin/sh
printf '%s\n' "\$*" >> "$T/pull24.txt"
case "\$*" in *--checksum*) exit 0 ;; *--delete*) exit 0 ;; *me@node:usage/export/nodeq/*) echo 'file has vanished: "/x/runs/a.json"' >&2; exit 24 ;; esac
exit 0
SH
chmod +x "$T/pullbin24/rsync"
printf '{"hosts": {"testmac": {"pull": ["me@node:usage/export/nodeq/"]}}}' > "$T/cfg-pull24.json"
rm -f "$T/pull24.txt"; USAGE_DATA="$T/pulldata24" USAGE_CONFIG="$T/cfg-pull24.json" PATH="$T/pullbin24:$PATH" "$B/usage-report" pull > "$T/pull24.out" 2>&1; rc=$?
check "$rc:$(grep -c 'me@node:usage/export/nodeq/' "$T/pull24.txt"):$(grep -c -e '--delete me@node:usage/export/nodeq/' "$T/pull24.txt")" "0:2:1" \
  "pull: an export source's vanished file (exit 24) gets one more pass with --delete, and the pull is ok"

# Nodes publish an export, not a regular push: the loop log must take that road too. Use the
# host's configured data dir (no USAGE_DATA override), then a real local rsync pull of that export.
cat > "$T/node-review.py" <<'PYNODE'
import csv, json, os, subprocess, sys
from pathlib import Path

tool = Path(sys.argv[1]) / "usage-report"
t = Path(sys.argv[2]) / "node-review"
data, weekly, night = t / "data", t / "weekly", t / "night"
host = "s-hidden-node"
for p in (data / host / "calls", weekly, night):
    p.mkdir(parents=True)
projects = Path(sys.argv[2]) / "noproj"
registry, config = t / "repos.json", t / "usage.json"
registry.write_text(json.dumps({"repos": {"harbor": {}, "lab/vault": {}}, "scopes": {
    "all": {"repos": ["*"]}, "s-hidden": {"repos": ["lab/*"], "confidential": True}}}))
source = data / "export" / host
config.write_text(json.dumps({"hosts": {host: {"data": str(data)},
    "night": {"data": str(night), "pull": [str(source) + "/"]}}}))
env = dict(os.environ, USAGE_DATA="", USAGE_CONFIG=str(config), USAGE_HOST=host,
           USAGE_WEEKLY=str(weekly), USAGE_RENDER="0", CLAUDE_REPOS_JSON=str(registry))

def run(*args, ok=True, **overrides):
    r = subprocess.run([str(tool), *args], env=dict(env, **overrides),
                       capture_output=True, text=True, timeout=60)
    assert (r.returncode == 0) == ok, r.stdout + r.stderr
    return r.stdout

def write_rows(path, rows):
    path.write_text("".join(json.dumps(d) + "\n" for d in rows))

def rows(path):
    return [json.loads(l) for l in path.read_text().splitlines()]

def loop(session, project="harbor", **kw):
    return dict(session=session, project=project, repo=str(projects / project),
                host=host, branch="claude/" + host + "/2026-09-17-build", **kw)

# This day is older than tick's recollect window, so its synthetic session evidence stays intact.
with (data / host / "calls" / "2026-09-17.csv").open("w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["day", "host", "session", "project", "title", "calls", "cost"])
    w.writeheader()
    for sid, project in (("n-open", "harbor"), ("n-csv-hot", "lab/vault"), ("n-record-hot", "harbor"), ("n-mid", "harbor")):
        w.writerow(dict(day="2026-09-17", host=host, session=sid, project=project, title="build", calls=1, cost=1))
good = [loop("n-open", ended=1, outcome="clean", rounds=[{"round": 1, "found": 0, "dials": {"bar": "S2"}}]),
        {"kind": "diverge", "project": "harbor", "session": "n-open", "round": 2},
        loop("n-codex", agent="codex", rounds=[]), loop("n-agy", agent="antigravity", rounds=[])]
log = data / "build-review.jsonl"
write_rows(log, good + [loop("n-csv-hot"), loop("n-record-hot", "lab/other"), loop("n-record-hot"),
                       loop("n-word", rounds=[{"findings": "vault rollout"}]), {"session": "n-unknown"},
                       loop("n-said", confidential=True), {"session": ["bad"], "project": "harbor"},
                       # build-review's own diverge shape: the checkout's basename, no repo, mid-loop (no loop row
                       # yet); `other` is lab/other's, an unlisted member of the confidential `lab/*`
                       {"kind": "diverge", "project": "other", "branch": "claude/" + host + "/2026-09-17-other-ledger",
                        "session": "n-div", "round": 3},
                       # the same shape whose basename is a listed confidential key's (`lab/vault`): its session's
                       # open CSV row stays here too, as the push's where() fences it (the finish review)
                       {"kind": "diverge", "project": "vault", "branch": "claude/" + host + "/2026-09-17-vault-ledger",
                        "session": "n-mid", "round": 2}])
with log.open("a") as f:
    f.write("not json\n")
raw = log.read_bytes()
for path in (data / "review-gate.jsonl", weekly / "builder-rotation.jsonl"):
    write_rows(path, [loop("n-open"), loop("n-record-hot")])

assert "4 build-review row(s)" in run("tick", "--export")
assert rows(source / log.name) == good, "open loops and divergence must retain their round evidence"
assert [r["session"] for r in csv.DictReader((source / "calls/2026-09-17.csv").open())] == ["n-open"]
for name in ("review-gate.jsonl", "builder-rotation.jsonl"):
    assert [r["session"] for r in rows(source / name)] == ["n-open"], "loop taint must fence the other records too"
assert "lab/other" not in (source / log.name).read_text()
assert "n-div" not in (source / log.name).read_text(), "an unlisted confidential glob member's bare diverge row stays here"
assert log.read_bytes() == raw, "the raw log must stay here, as written"
# the line cache sits beside the held list, outside the pulled folder, and a second tick reads it to the same export
lines = data / "export" / (".%s.lines" % host)
cached = json.loads(lines.read_text())
assert cached and all(isinstance(v, bool) for v in cached.values()), "the export keeps its embedded-path verdicts"
assert not any(p.name.endswith(".lines") for p in source.rglob("*"))
first = {p.relative_to(source): p.read_bytes() for p in source.rglob("*") if p.is_file()}
assert "4 build-review row(s)" in run("export")
assert first == {p.relative_to(source): p.read_bytes() for p in source.rglob("*") if p.is_file()}
assert json.loads(lines.read_text()) == cached, "a tick over the same lines keeps the same verdicts, and no more"
run("pull", USAGE_HOST="night")
assert rows(night / host / log.name) == good, "the night pull must receive the node's loop log"

# A directory at the source path simulates an unreadable log even for a privileged test user.
saved = t / "saved-build-review.jsonl"
log.rename(saved)
log.mkdir()
try:
    assert "last exported copies were judged again" in run("export")
    assert rows(source / log.name) == good, "an unreadable log must retain its last fenced export"
    run("pull", USAGE_HOST="night")
    assert rows(night / host / log.name) == good
finally:
    log.rmdir()
    saved.rename(log)
assert log.read_bytes() == raw

# A torn registry publishes no new bytes; an export source's pull reads no parent log.
before = {p.relative_to(source): p.read_bytes() for p in source.rglob("*") if p.is_file()}
with log.open("a") as f:
    f.write(json.dumps(loop("n-late")) + "\n")
registry.write_text("{")
assert "REFUSED" in run("export", ok=False)
assert before == {p.relative_to(source): p.read_bytes() for p in source.rglob("*") if p.is_file()}
run("pull", USAGE_HOST="night")
assert rows(night / host / log.name) == good

# A changed fence rejudges the last copy of an unreadable log before the next night pull.
registry.write_text(json.dumps({"repos": {"harbor": {}}, "scopes": {
    "s-hidden": {"repos": ["harbor", "lab/*"], "confidential": True}}}))
log.rename(saved)
log.mkdir()
try:
    run("export")
finally:
    log.rmdir()
    saved.rename(log)
assert not (source / log.name).exists()
run("pull", USAGE_HOST="night")
assert not (night / host / log.name).exists(), "the pull must delete a log that the new fence removed"
print("all green")
PYNODE
if ! command -v rsync > /dev/null; then echo "  skip: no rsync here, so the node build-review pull case"
elif python3 "$T/node-review.py" "$B" "$T" > "$T/node-review.out" 2>&1; then
  echo "  ok   node build-review: tick --export and the night pull carry open loops, fence sessions and stop on a torn registry"
else
  cat "$T/node-review.out"; check 1 0 "node build-review export and pull"
fi

echo "branch-sessions.jsonl (trim-builder-join): carried on push, export, and pull, feeding record_taints and session-wide fence"
cat > "$T/bs_ur.py" <<'PYBSUR'
import csv, hashlib, json, os, shutil, sys
from importlib.machinery import SourceFileLoader
from pathlib import Path

ur = SourceFileLoader("ur_bs", sys.argv[1]).load_module()
t = Path(sys.argv[2]) / "bs-ur"
os.environ["USAGE_CODEX"] = str(t / "no-codex")
ur.common.CONFIG = t / "config"
ur.common.PROJECTS = t / "projects"
reg = ({"repos": {"harbor": {}, "lab/vault": {}},
        "scopes": {"hidden": {"repos": ["lab/*"], "confidential": True},
                   "open": {"repos": ["harbor"]}}}, False)

# 1. push: open session stays whole; session tainted by confidential repo in branch-sessions drops from CSV & records,
# leaving only a session-less hashed marker on open repo with no confidential words; word-bearing branch drops whole
src = t / "push-src/testmac"
(src / "calls").mkdir(parents=True)
with (src / "calls/2026-09-19.csv").open("w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["session", "project", "title", "cost"])
    w.writeheader()
    w.writerow({"session": "bs-open", "project": "harbor", "title": "open", "cost": "2"})
    w.writerow({"session": "bs-tainted-here", "project": "harbor", "title": "later in harbor", "cost": "3"})
bs_src = src / "branch-sessions.jsonl"
bs_src.write_text("\n".join([
    json.dumps({"session": "bs-open", "repo": "harbor", "branch": "claude/t/2026-09-19-open", "ts": "2026-09-19T10:00:00Z"}),
    json.dumps({"session": "bs-tainted-here", "repo": "lab/vault", "branch": "claude/t/2026-09-19-sec", "ts": "2026-09-19T10:01:00Z"}),
    json.dumps({"session": "bs-tainted-here", "repo": "harbor", "branch": "claude/t/2026-09-19-cross-open", "ts": "2026-09-19T10:02:00Z"}),
    json.dumps({"session": "bs-tainted-here", "repo": "harbor", "branch": "claude/t/2026-09-19-cross-open", "ts": "2026-09-19T10:05:00Z"}),
    json.dumps({"session": "bs-tainted-here", "repo": "harbor", "branch": "claude/t/2026-09-19-vault-word", "ts": "2026-09-19T10:06:00Z"}),
    json.dumps({"session": "bs-unknown", "repo": "harbor", "branch": "claude/t/2026-09-19-unknown", "ts": "2026-09-19T10:07:00Z"}),
    json.dumps({"session": "bs-tainted-here", "repo": "harbor", "branch": "claude/t/2026-09-19-pushonly", "ts": "2026-09-19T10:08:00Z", "kind": "push"}),
]) + "\n")
recs = ur.record_sources({"data": t / "push-src", "host": "testmac"})
pout = t / "push-out"
res = ur.push_copy(src, pout, recs, parsed=reg)
assert res is not None, res
csv_sids = [r["session"] for r in csv.DictReader((pout / "calls/2026-09-19.csv").open())]
assert csv_sids == ["bs-open"], csv_sids
pb_lines = [json.loads(l) for l in (pout / "branch-sessions.jsonl").read_text().splitlines()]
assert len(pb_lines) == 2, pb_lines
assert pb_lines[0]["session"] == "bs-open" and pb_lines[0]["branch"] == "claude/t/2026-09-19-open", pb_lines
want_bid = hashlib.sha256(b"harbor\0claude/t/2026-09-19-cross-open").hexdigest()[:16]
assert pb_lines[1] == {"fenced": True, "repo": "harbor", "branch_id": want_bid, "ts": "2026-09-19"}, pb_lines[1]
raw_pb = (pout / "branch-sessions.jsonl").read_text()
assert not any(w in raw_pb for w in ("vault", "bs-tainted-here", "cross-open", "bs-unknown")), raw_pb
# a confidential session's push is a visit: it leaves no marker
assert hashlib.sha256(b"harbor\0claude/t/2026-09-19-pushonly").hexdigest()[:16] not in raw_pb, raw_pb

# 2. export: record_taints reads branch-sessions.jsonl and fences CSV + records; re-judging keeps safe tombstones
xdata = t / "exp-data"
xnode = xdata / "node-b"
xwk = t / "exp-wk"
(xnode / "calls").mkdir(parents=True)
(xwk / "run-seed-runs").mkdir(parents=True)
with (xnode / "calls/2026-09-19.csv").open("w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["day","host","source","session","title","project","model","effort","skill","agent","entry","calls","input","output","cache_read","cache_write_5m","cache_write_1h","calls_over_200k","calls_over_400k","cost","first","last","account","branch"])
    w.writeheader()
    for sid in ("bs-open", "bs-sec"):
        w.writerow({"day":"2026-09-19","host":"node-b","source":"claude-code","session":sid,"title":"t","project":"harbor","model":"claude-opus-5-5","effort":"high","calls":"1","cost":"1.5","first":"2026-09-19T10:00:00Z","last":"2026-09-19T11:00:00Z","branch":"claude/n/2026-09-19-x"})
(xnode / "branch-sessions.jsonl").write_text("\n".join([
    json.dumps({"session": "bs-open", "repo": "harbor", "branch": "claude/n/2026-09-19-open", "ts": "2026-09-19T10:00:00Z"}),
    json.dumps({"session": "bs-sec", "repo": str(t / "projects/lab/vault"), "branch": "claude/n/2026-09-19-sec", "ts": "2026-09-19T10:01:00Z"}),
    json.dumps({"session": "bs-sec", "repo": str(t / "projects/harbor"), "branch": "claude/n/2026-09-19-cross", "ts": "2026-09-19T10:02:00Z"}),
    json.dumps({"session": "bs-sec", "repo": "harbor", "branch": "claude/n/2026-09-19-vault-branch", "ts": "2026-09-19T10:03:00Z"}),
    json.dumps({"session": "bs-sec", "repo": "harbor", "branch": "claude/n/2026-09-19-pushonly", "ts": "2026-09-19T10:04:00Z", "kind": "push"}),
]) + "\n")
c = {"data": xdata, "host": "node-b", "weekly": xwk, "tz_now": ur.dt.datetime(2026, 9, 19, 12, tzinfo=ur.dt.timezone.utc)}
xout = t / "exp-out"
xout.mkdir()
stats = ur.export_build(c, xout, parsed=reg)
assert stats is not None and stats["branch-sessions.jsonl"] == 2, stats
xcsv = [r["session"] for r in csv.DictReader((xout / "calls/2026-09-19.csv").open())]
assert xcsv == ["bs-open"], xcsv
xb_lines = [json.loads(l) for l in (xout / "branch-sessions.jsonl").read_text().splitlines()]
want_xb = hashlib.sha256(b"harbor\0claude/n/2026-09-19-cross").hexdigest()[:16]
assert xb_lines[0]["session"] == "bs-open", xb_lines
assert xb_lines[1] == {"fenced": True, "repo": "harbor", "branch_id": want_xb, "ts": "2026-09-19"}, xb_lines[1]
raw_xb = (xout / "branch-sessions.jsonl").read_text()
assert not any(w in raw_xb for w in ("vault", "bs-sec", "cross")), raw_xb
assert hashlib.sha256(b"harbor\0claude/n/2026-09-19-pushonly").hexdigest()[:16] not in raw_xb, raw_xb

# 3. export drops malformed non-string ts (int / list) in branch-sessions.jsonl without crashing
xdata3 = t / "exp-data3"
xnode3 = xdata3 / "node-c"
(xnode3 / "calls").mkdir(parents=True)
with (xnode3 / "calls/2026-09-19.csv").open("w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["day","host","source","session","title","project","model","effort","skill","agent","entry","calls","input","output","cache_read","cache_write_5m","cache_write_1h","calls_over_200k","calls_over_400k","cost","first","last","account","branch"])
    w.writeheader()
    for sid in ("bs-none-ts", "bs-sec3"):
        w.writerow({"day":"2026-09-19","host":"node-c","source":"claude-code","session":sid,"title":"t","project":"harbor","model":"claude-opus-5-5","effort":"high","calls":"1","cost":"1.5","first":"2026-09-19T10:00:00Z","last":"2026-09-19T11:00:00Z","branch":"claude/n/2026-09-19-x"})
(xnode3 / "branch-sessions.jsonl").write_text("\n".join([
    json.dumps({"session": "bs-badts-open", "repo": "harbor", "branch": "claude/n/2026-09-19-intts", "ts": 12345}),
    json.dumps({"session": "bs-sec3", "repo": str(t / "projects/lab/vault"), "branch": "claude/n/2026-09-19-s3", "ts": "2026-09-19T10:00:00Z"}),
    json.dumps({"session": "bs-sec3", "repo": "harbor", "branch": "claude/n/2026-09-19-listts", "ts": [1, 2]}),
    json.dumps({"session": "bs-sec3", "repo": "harbor", "branch": "claude/n/2026-09-19-freetextts", "ts": "not-a-date"}),
    json.dumps({"fenced": True, "repo": "harbor", "branch_id": "0123456789abcdef", "ts": "arbitrary"}),
    json.dumps({"session": "bs-none-ts", "repo": "harbor", "branch": "claude/n/2026-09-19-nots", "ts": None}),
]) + "\n")
c3 = {"data": xdata3, "host": "node-c", "weekly": xwk, "tz_now": ur.dt.datetime(2026, 9, 19, 12, tzinfo=ur.dt.timezone.utc)}
xout3 = t / "exp-out3"
xout3.mkdir()
stats3 = ur.export_build(c3, xout3, parsed=reg)
assert stats3 is not None, stats3
xb3 = [json.loads(l) for l in (xout3 / "branch-sessions.jsonl").read_text().splitlines()]
want_ft = hashlib.sha256(b"harbor\0claude/n/2026-09-19-freetextts").hexdigest()[:16]
assert xb3 == [
    {"fenced": True, "repo": "harbor", "branch_id": want_ft, "ts": ""},
    {"session": "bs-none-ts", "repo": "harbor", "branch": "claude/n/2026-09-19-nots", "ts": None},
], xb3

# 4. export drops uncollected branch-sessions rows not in known while a confidential scope is active (P7),
# while keeping sessions known via prior exported CSVs or Codex rollouts
xdata4 = t / "exp-data4"
xnode4 = xdata4 / "node-d"
xprior4 = t / "exp-prior4"
xcodex4 = t / "codex4"
(xnode4 / "calls").mkdir(parents=True)
(xprior4 / "calls").mkdir(parents=True)
(xcodex4 / "sessions").mkdir(parents=True)
csv_fields = ["day","host","source","session","title","project","model","effort","skill","agent","entry","calls","input","output","cache_read","cache_write_5m","cache_write_1h","calls_over_200k","calls_over_400k","cost","first","last","account","branch"]
with (xnode4 / "calls/2026-09-19.csv").open("w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=csv_fields); w.writeheader()
    w.writerow({"day":"2026-09-19","host":"node-d","source":"claude-code","session":"s-collected","title":"t","project":"harbor","model":"claude-opus-5-5","effort":"high","calls":"1","cost":"1.0","first":"2026-09-19T10:00:00Z","last":"2026-09-19T11:00:00Z","branch":"claude/n/2026-09-19-c"})
with (xprior4 / "calls/2026-09-18.csv").open("w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=csv_fields); w.writeheader()
    w.writerow({"day":"2026-09-18","host":"node-d","source":"claude-code","session":"s-prior","title":"t","project":"harbor","model":"claude-opus-5-5","effort":"high","calls":"1","cost":"1.0","first":"2026-09-18T10:00:00Z","last":"2026-09-18T11:00:00Z","branch":"claude/n/2026-09-18-p"})
(xcodex4 / "sessions/rollout-1.jsonl").write_text(
    json.dumps({"type": "session_meta", "payload": {"id": "s-codex-open", "cwd": str(t / "projects/harbor")}}) + "\n"
)
(xnode4 / "branch-sessions.jsonl").write_text("\n".join([
    json.dumps({"session": "s-collected", "repo": "harbor", "branch": "claude/n/2026-09-19-c", "ts": "2026-09-19T10:00:00Z"}),
    json.dumps({"session": "s-prior", "repo": "harbor", "branch": "claude/n/2026-09-18-p", "ts": "2026-09-18T10:00:00Z"}),
    json.dumps({"session": "s-codex-open", "repo": "harbor", "branch": "claude/n/2026-09-19-cx", "ts": "2026-09-19T10:01:00Z"}),
    json.dumps({"session": "s-uncollected-conf", "repo": "harbor", "branch": "claude/n/2026-09-19-leak", "ts": "2026-09-19T10:05:00Z"}),
]) + "\n")
os.environ["USAGE_CODEX"] = str(xcodex4)
c4 = {"data": xdata4, "host": "node-d", "weekly": xwk, "tz_now": ur.dt.datetime(2026, 9, 19, 12, tzinfo=ur.dt.timezone.utc)}
xout4 = t / "exp-out4"; xout4.mkdir()
stats4 = ur.export_build(c4, xout4, dest=xprior4, parsed=reg)
assert stats4 is not None, stats4
xb4 = [json.loads(l)["session"] for l in (xout4 / "branch-sessions.jsonl").read_text().splitlines()]
assert xb4 == ["s-collected", "s-prior", "s-codex-open"], xb4
os.environ["USAGE_CODEX"] = str(t / "no-codex")

# 5. a session fenced by a loose CSV label alone (the projects folder, the home folder, an unknown one) drops its rows
# but leaves no fenced marker, on the push and on the export; one with a scope's own row beside it keeps its marker
# (`?` and no project: the labels this fixture's registry fences; `~/projects` and `~` take the same LOOSE_PROJECTS road)
def loose_rows(w, host):
    for sid, proj in (("bs-plain", "harbor"), ("bs-loose", "?"), ("bs-home", ""), ("bs-mixed", "?"), ("bs-mixed", "lab/vault"),
                      ("bs-cd", "?"), ("bs-cd", "harbor")):
        w.writerow({"day":"2026-09-19","host":host,"source":"claude-code","session":sid,"title":"t","project":proj,"model":"claude-opus-5-5","effort":"high","calls":"1","cost":"1.0","first":"2026-09-19T10:00:00Z","last":"2026-09-19T11:00:00Z","branch":""})
loose_bs = "\n".join([
    json.dumps({"session": "bs-loose", "repo": "harbor", "branch": "claude/t/2026-09-19-loose", "ts": "2026-09-19T10:00:00Z"}),
    json.dumps({"session": "bs-home", "repo": "harbor", "branch": "claude/t/2026-09-19-home", "ts": "2026-09-19T10:00:00Z"}),
    json.dumps({"session": "bs-mixed", "repo": "harbor", "branch": "claude/t/2026-09-19-mixed", "ts": "2026-09-19T10:00:00Z"}),
    # started outside any repo, then into an open one: its open row is judged by its own verdict, so still no marker
    json.dumps({"session": "bs-cd", "repo": "harbor", "branch": "claude/t/2026-09-19-cd", "ts": "2026-09-19T10:00:00Z"}),
]) + "\n"
bid = lambda b: hashlib.sha256(b"harbor\0" + b.encode()).hexdigest()[:16]
src5 = t / "push-src5/testmac"
(src5 / "calls").mkdir(parents=True)
with (src5 / "calls/2026-09-19.csv").open("w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=csv_fields); w.writeheader(); loose_rows(w, "testmac")
(src5 / "branch-sessions.jsonl").write_text(loose_bs)
pout5 = t / "push-out5"
assert ur.push_copy(src5, pout5, ur.record_sources({"data": t / "push-src5", "host": "testmac"}), parsed=reg) is not None
p5 = (pout5 / "branch-sessions.jsonl").read_text() if (pout5 / "branch-sessions.jsonl").exists() else ""
assert [json.loads(l) for l in p5.splitlines()] == [
    {"fenced": True, "repo": "harbor", "branch_id": bid("claude/t/2026-09-19-mixed"), "ts": "2026-09-19"}], p5
assert not any(s in p5 for s in ("bs-loose", "bs-home", "bs-mixed")), p5
# and on every later push: the state file keeps the loose-label taint apart (a second push sent the markers again)
pout5b = t / "push-out5b"
assert ur.push_copy(src5, pout5b, ur.record_sources({"data": t / "push-src5", "host": "testmac"}), parsed=reg) is not None
p5b = (pout5b / "branch-sessions.jsonl").read_text() if (pout5b / "branch-sessions.jsonl").exists() else ""
assert p5b == p5, (p5b, p5)
xnode5 = t / "exp-data5/node-e"
(xnode5 / "calls").mkdir(parents=True)
with (xnode5 / "calls/2026-09-19.csv").open("w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=csv_fields); w.writeheader(); loose_rows(w, "node-e")
(xnode5 / "branch-sessions.jsonl").write_text(loose_bs)
c5 = {"data": t / "exp-data5", "host": "node-e", "weekly": xwk, "tz_now": ur.dt.datetime(2026, 9, 19, 12, tzinfo=ur.dt.timezone.utc)}
xout5 = t / "exp-out5"; xout5.mkdir()
assert ur.export_build(c5, xout5, parsed=reg) is not None
x5 = (xout5 / "branch-sessions.jsonl").read_text() if (xout5 / "branch-sessions.jsonl").exists() else ""
assert [json.loads(l) for l in x5.splitlines()] == [
    {"fenced": True, "repo": "harbor", "branch_id": bid("claude/t/2026-09-19-mixed"), "ts": "2026-09-19"}], x5
# and once that day is read from the exported copy alone (the source's day gone): the held list keeps the loose mark,
# so a loose session still leaves no marker (the landing review, 2026-11-26)
xout5b = t / "exp-out5b"; xout5b.mkdir()
(t / "exp-out5-hold").mkdir()
held5 = ur.export_build(c5, t / "exp-out5-hold", parsed=reg)["hot"]
assert any("(loose)" in ds for ds in held5.values()), held5
(xnode5 / "calls/2026-09-19.csv").unlink()
assert ur.export_build(c5, xout5b, dest=xout5, held=held5, parsed=reg) is not None
x5b = (xout5b / "branch-sessions.jsonl").read_text() if (xout5b / "branch-sessions.jsonl").exists() else ""
assert x5b == x5, (x5b, x5)
print("branch_sessions_ok")
PYBSUR
check "$(python3 "$T/bs_ur.py" "$B/usage-report" "$T" 2>&1 | tail -1)" "branch_sessions_ok" \
  "push and export fence branch-sessions.jsonl, taint confidential sessions across CSVs, and emit session-less branch digests for cross-repo open landings"
# pull copies <host>/branch-sessions.jsonl from a peer or export folder alongside calls/
BS_SRC="$T/bs-pull-src/node-b" BS_DST="$T/bs-pull-dst"; mkdir -p "$BS_SRC/calls" "$BS_DST" "$T/bspullbin"
cat > "$T/bspullbin/rsync" <<'SH'
#!/bin/sh
for a; do src=$dst; dst=$a; done
if [ -d "$src" ]; then cp -R "$src". "$dst"; fi
SH
chmod +x "$T/bspullbin/rsync"
cp "$FD/testmac/calls/2026-09-19.csv" "$BS_SRC/calls/"
printf '{"session":"p1","repo":"harbor","branch":"claude/n/2026-09-19-a","ts":"2026-09-19T10:00:00Z"}\n' > "$BS_SRC/branch-sessions.jsonl"
printf '{"hosts":{"testmac":{"pull":["%s/"]}}}\n' "$BS_SRC" > "$T/cfg-bspull.json"
USAGE_DATA="$BS_DST" USAGE_CONFIG="$T/cfg-bspull.json" PATH="$T/bspullbin:$PATH" "$B/usage-report" pull > "$T/bspull.out" 2>&1
check "$?:$(grep -c 'claude/n/2026-09-19-a' "$BS_DST/node-b/branch-sessions.jsonl")" "0:1" \
  "pull carries <host>/branch-sessions.jsonl alongside calls/"

echo "branch-sessions backfill: the hook's rows read back from transcripts (each signal, errors, forks, weak claims, dedupe, --dry-run, --since, the push fence)"
cat > "$T/bf.py" <<'PYBF'
import hashlib, importlib.util, json, os, subprocess, sys
from importlib.machinery import SourceFileLoader
from pathlib import Path

ur_path, t = sys.argv[1], Path(sys.argv[2]) / "bf"
P = Path(sys.argv[3])                       # the suite's projects folder (the config dir's regatta/projects)
H, V, D = P / "harbor", P / "lab/vault", P / "dock"
for r in (H, V, D):
    (r / ".git").mkdir(parents=True, exist_ok=True)     # a checkout here: a main checkout's rows key by it
wt = lambda r, n: str(r / ".claude/worktrees" / n)
cc, data = t / "cc", t / "data"
(cc / "-p").mkdir(parents=True)
B = lambda n: "claude/t/2026-09-19-" + n

def line(sid, ts, cwd, gb, content, typ="assistant", **kw):
    d = {"type": typ, "sessionId": sid, "timestamp": ts, "cwd": cwd, "gitBranch": gb,
         "message": {"role": typ, "content": content}}
    d.update(kw)
    return json.dumps(d)

def bash(sid, ts, cwd, gb, cmd, tid):
    return line(sid, ts, cwd, gb, [{"type": "tool_use", "id": tid, "name": "Bash", "input": {"command": cmd}}])

def result(sid, ts, cwd, gb, tid, text="ok", err=None):
    c = {"type": "tool_result", "tool_use_id": tid, "content": text}
    if err is not None:
        c["is_error"] = err
    return line(sid, ts, cwd, gb, [c], typ="user")

def tool(sid, ts, cwd, gb, name, inp, tid):
    return line(sid, ts, cwd, gb, [{"type": "tool_use", "id": tid, "name": name, "input": inp}])

files = {
    # made a worktree and handed it on: a weak claim, dropped where s-build committed on it
    "s-create": [bash("s-create", "2026-09-19T10:00:00.000Z", str(H), "main",
                      "cd " + str(H) + " && git worktree add .claude/worktrees/wt1 -b " + B("wt1") + " main", "t1"),
                 result("s-create", "2026-09-19T10:00:01.000Z", str(H), "main", "t1")],
    # a branch made alone stays (no one else built it); its push makes a push row
    "s-solo": [bash("s-solo", "2026-09-19T10:01:00.000Z", str(H), "main", "git checkout -b " + B("solo"), "t2"),
               bash("s-solo", "2026-09-19T10:02:00.000Z", str(H), B("solo"),
                    "git -C " + str(H) + " push -u origin " + B("solo"), "t3")],
    # commits in its cwd: the entry's gitBranch; a heredoc body naming a rename is no command; a dry push is no push
    "s-build": [bash("s-build", "2026-09-19T11:00:00.000Z", wt(H, "wt1"), B("wt1"),
                     "git add -A && git commit -F - <<'EOF'\ngit branch -m x " + B("fake") + "\nEOF", "t4"),
                bash("s-build", "2026-09-19T11:01:00.000Z", wt(H, "wt1"), B("wt1"),
                     "git push --dry-run origin " + B("wt1") + "; git push origin HEAD:" + B("wt1") + "-2", "t5")],
    # a subagent renames its own worktree's branch (the agents' first action)
    "s-rename": [bash("s-rename", "2026-09-19T12:00:00.000Z", wt(H, "agent-x"), "worktree-agent-x",
                      "git branch -m worktree-agent-x " + B("agent"), "t6")],
    # EnterWorktree: its result names the branch it entered
    "s-enter": [tool("s-enter", "2026-09-19T13:00:00.000Z", str(H), "main", "EnterWorktree", {"path": wt(H, "wt3")}, "t7"),
                result("s-enter", "2026-09-19T13:00:01.000Z", str(H), "main", "t7",
                       "Entered worktree at “" + wt(H, "wt3") + "” on branch “" + B("wt3") + "”. The session is now working in the worktree.")],
    # an Edit into a worktree from the main checkout: the worktree's branch, by the worktree add that made it
    "s-edit": [tool("s-edit", "2026-09-19T14:00:00.000Z", str(H), "main", "Edit",
                    {"file_path": wt(H, "wt1") + "/a.py", "old_string": "a", "new_string": "b"}, "t8")],
    # a refused call made nothing
    "s-err": [bash("s-err", "2026-09-19T15:00:00.000Z", wt(H, "wt1"), B("wt1"), "git branch -m " + B("denied"), "t9"),
              result("s-err", "2026-09-19T15:00:01.000Z", wt(H, "wt1"), B("wt1"), "t9", "denied", True)],
    # a fork's inherited lines are its source's; its own after the cutoff count
    "s-fork": [json.dumps({"type": "forked-from", "sessionId": "s-fork", "cutoff": "2026-09-19T16:30:00.000Z"}),
               bash("s-fork", "2026-09-19T16:00:00.000Z", wt(H, "wt5"), B("wt5"), "git commit -m inherited", "t10"),
               bash("s-fork", "2026-09-19T17:00:00.000Z", wt(H, "wt6"), B("wt6"), "git commit -m own", "t11")],
    # a confidential session: a commit in the scope and one in an open repo
    "s-conf": [bash("s-conf", "2026-09-19T18:00:00.000Z", wt(V, "v1"), B("v1"), "git commit -m a", "t12"),
               bash("s-conf", "2026-09-19T18:05:00.000Z", wt(H, "wt4"), B("wt4"), "git commit -m b", "t13")],
    # a commit in a scratch repo outside the projects folder that no longer exists: no row
    "s-scratch": [bash("s-scratch", "2026-09-19T19:00:00.000Z", str(t / "gone/.claude/worktrees/x"), B("scratch"),
                       "git commit -m x", "t14")],
    # one branch name in two repos (they pair by design): a row each, the hook's dock row already there
    "s-pair": [bash("s-pair", "2026-09-19T19:10:00.000Z", wt(H, "pair"), B("pair"), "git commit -m h", "t20"),
               bash("s-pair", "2026-09-19T19:11:00.000Z", wt(D, "pair"), B("pair"), "git commit -m d", "t21")],
    # a call that ran and failed still committed (the hook records before it runs)
    "s-fail": [bash("s-fail", "2026-09-19T19:20:00.000Z", wt(H, "wt8"), B("wt8"), "git commit -m wip && bash t.sh", "t22"),
               result("s-fail", "2026-09-19T19:20:01.000Z", wt(H, "wt8"), B("wt8"), "t22", "Exit code 1\nred", True)],
    # a subshell's cd ends with it; a here-string opens no heredoc
    "s-sub": [bash("s-sub", "2026-09-19T19:30:00.000Z", wt(H, "wt9"), B("wt9"),
                   "(cd " + wt(H, "wt1") + " && git status) && git commit -m x", "t23")],
    "s-here": [bash("s-here", "2026-09-19T19:31:00.000Z", wt(H, "wt10"), B("wt10"), "grep x <<<\"EOF\"\ngit add -A", "t24")],
    # a reused worktree folder: the enter's own result names the branch, not the folder's older one
    "s-old": [bash("s-old", "2026-09-19T09:00:00.000Z", wt(H, "fix"), B("oldfix"), "git commit -m old", "t25")],
    "s-reent": [tool("s-reent", "2026-09-19T13:30:00.000Z", str(H), "main", "EnterWorktree", {"path": wt(H, "fix")}, "t26"),
                result("s-reent", "2026-09-19T13:30:01.000Z", str(H), "main", "t26",
                       "Entered worktree at \u201c" + wt(H, "fix") + "\u201d on branch \u201c" + B("newfix") + "\u201d.")],
    # an old fork with no cutoff repeats its source's call: the source keeps it
    "s-copy": [json.dumps({"type": "ai-title", "sessionId": "s-copy", "aiTitle": "\U0001f500 fork of s-src"}),
               bash("s-copy", "2026-09-19T19:40:00.000Z", wt(H, "w9"), B("w9"), "git commit -m src", "t30")],
    "s-src": [bash("s-src", "2026-09-19T19:40:00.000Z", wt(H, "w9"), B("w9"), "git commit -m src", "t30")],
    # a failed worktree add makes no row (the hook never records one) and tells nothing of the folder: a later Edit
    # there from the main checkout files no row either
    "s-wtfail": [bash("s-wtfail", "2026-09-19T19:50:00.000Z", str(H), "main",
                      "cd " + str(H) + " && git worktree add .claude/worktrees/wt11 -b " + B("ghostwt"), "t31"),
                 result("s-wtfail", "2026-09-19T19:50:01.000Z", str(H), "main", "t31", "Exit code 128\nfatal: already exists", True)],
    "s-wted": [tool("s-wted", "2026-09-19T19:55:00.000Z", str(H), "main", "Edit",
                    {"file_path": wt(H, "wt11") + "/a.py", "old_string": "a", "new_string": "b"}, "t32")],
    # next day, for --since
    "s-late": [bash("s-late", "2026-09-20T09:00:00.000Z", wt(H, "wt7"), B("wt7"), "git commit -m late", "t15")],
}
for sid, ls in files.items():
    (cc / "-p" / (sid + ".jsonl")).write_text("\n".join(ls) + "\n")
# an api-request row repeats a call with no timestamp: never read
(cc / "-p" / "s-api.jsonl").write_text(json.dumps({"type": "api-request-blob", "sessionId": "s-api", "cwd": str(H),
    "message": {"content": [{"type": "tool_use", "id": "t16", "name": "Bash", "input": {"command": "git checkout -b " + B("ghost")}}]}}) + "\n")
# the hook already wrote s-build's write row
(data / "testmac").mkdir(parents=True)
bsf = data / "testmac/branch-sessions.jsonl"
bsf.write_text(json.dumps({"session": "s-build", "repo": "harbor", "branch": B("wt1"), "ts": "2026-09-19T11:00:00Z", "kind": "write"}) + "\n"
               + json.dumps({"session": "s-pair", "repo": "dock", "branch": B("pair"), "ts": "2026-09-19T19:11:00Z", "kind": "write"}) + "\n")
env = dict(os.environ, USAGE_CC=str(cc), USAGE_ARCHIVE=str(t / "archive"), USAGE_DATA=str(data), USAGE_HOST="testmac")

def run(*args):
    r = subprocess.run([sys.executable, ur_path, "branch-sessions", "backfill", *args], env=env, capture_output=True, text=True)
    assert r.returncode == 0, (r.returncode, r.stdout, r.stderr)
    return r.stdout

before = bsf.read_text()
out = run("--dry-run")
assert bsf.read_text() == before, "a dry run wrote"
assert "would write 17 row(s) (write=15, push=2;" in out and "in place of 0 an earlier run wrote" in out, out
assert "2 already present; 1 weak claim(s)" in out, out
assert "s-conf" not in out and "vault" not in out and "claude/" not in out, out    # counts only, never a name

out = run()
rows = [json.loads(l) for l in bsf.read_text().splitlines()]
new = [r for r in rows if r.get("source") == "backfill"]
got = sorted((r["session"], r["repo"], r["branch"], r["kind"], r["signal"]) for r in new)
want = sorted([
    ("s-solo", "harbor", B("solo"), "write", "create"),
    ("s-solo", "harbor", B("solo"), "push", "push"),
    ("s-build", "harbor", B("wt1") + "-2", "push", "push"),
    ("s-rename", "harbor", B("agent"), "write", "rename"),
    ("s-enter", "harbor", B("wt3"), "write", "enter"),
    ("s-edit", "harbor", B("wt1"), "write", "edit"),
    ("s-fork", "harbor", B("wt6"), "write", "commit"),
    ("s-conf", "lab/vault", B("v1"), "write", "commit"),
    ("s-conf", "harbor", B("wt4"), "write", "commit"),
    ("s-late", "harbor", B("wt7"), "write", "commit"),
    ("s-pair", "harbor", B("pair"), "write", "commit"),
    ("s-fail", "harbor", B("wt8"), "write", "commit"),
    ("s-sub", "harbor", B("wt9"), "write", "commit"),
    ("s-here", "harbor", B("wt10"), "write", "change"),
    ("s-old", "harbor", B("oldfix"), "write", "commit"),
    ("s-reent", "harbor", B("newfix"), "write", "enter"),
    ("s-src", "harbor", B("w9"), "write", "commit"),
])
assert got == want, got
assert len(rows) == len(new) + 2, rows             # the hook's own rows kept, never doubled
assert [r["ts"] for r in new if r["session"] == "s-solo" and r["kind"] == "write"] == ["2026-09-19T10:01:00Z"], new
assert set(new[0]) == {"session", "repo", "branch", "ts", "kind", "source", "signal"}, new[0]

again = run()
assert "wrote 17 row(s)" in again and "in place of 17 an earlier run wrote" in again, again
assert sorted(bsf.read_text().splitlines()) == sorted(json.dumps(x) for x in rows), "a second run is not the first's"

# a run replaces what an earlier run wrote for a session it read: a row the old rules got wrong goes, the hook's rows
# stay as written, and a row of a session whose transcript is gone (swept) stays; with --since only the rows from that
# day on are replaced; a run that read no transcript writes nothing
stale = {"session": "s-solo", "repo": "harbor", "branch": B("wrong"), "ts": "2026-09-19T09:00:00Z", "kind": "write",
         "source": "backfill", "signal": "edit"}
older = dict(stale, ts="2026-09-10T09:00:00Z", branch=B("older"))
gone = dict(stale, session="s-gone", branch=B("gone"))
bsf.write_text(bsf.read_text() + "".join(json.dumps(x) + "\n" for x in (stale, older, gone)))
out = run()
txt = bsf.read_text()
assert B("wrong") not in txt and B("older") not in txt and "in place of 19 an earlier run wrote" in out, out
assert sorted(txt.splitlines()) == sorted([json.dumps(x) for x in rows] + [json.dumps(gone)]), "a row changed or went"
bsf.write_text(txt + json.dumps(stale) + "\n" + json.dumps(older) + "\n")
out = run("--since", "2026-09-15")
txt = bsf.read_text()
assert B("older") in txt and B("wrong") not in txt and B("gone") in txt, out
before = bsf.read_bytes()
empty = t / "no-cc"
empty.mkdir(exist_ok=True)
out = subprocess.run([sys.executable, ur_path, "branch-sessions", "backfill"], capture_output=True, text=True,
                     env=dict(env, USAGE_CC=str(empty), USAGE_ARCHIVE=str(empty))).stdout
assert bsf.read_bytes() == before and "0 of 0 transcript file(s) read" in out, out
bsf.write_text("\n".join(json.dumps(x) for x in rows) + "\n")

# the swap (bf_swap) carries over what the hook appended after the read, a row it was still writing whole, and
# leaves the file as it is where another writer rewrote it meanwhile
spec = importlib.util.spec_from_loader("ur_swap", SourceFileLoader("ur_swap", ur_path))
ur = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ur)
sw = t / "swap.jsonl"
sw.write_bytes(b'{"a": 1}\n{"b": 2')                    # the read meets a row half-written
raw = sw.read_bytes()
raw = raw[:raw.rfind(b"\n") + 1]
with open(sw, "ab") as fh:
    fh.write(b'2}\n{"c": 3}\n')                         # the hook finishes it and appends one more
import io, contextlib
with contextlib.redirect_stderr(io.StringIO()):
    assert ur.bf_swap(sw, raw, b'{"a": 1}\n{"new": 1}\n')
assert sw.read_bytes() == b'{"a": 1}\n{"new": 1}\n{"b": 22}\n{"c": 3}\n', sw.read_bytes()
assert not list(t.glob(".swap.jsonl.*.tmp")), "a temp file left"
sw.write_bytes(b'{"x": 1}\n')
err = io.StringIO()
with contextlib.redirect_stderr(err):
    assert not ur.bf_swap(sw, b'{"a": 1}\n', b'{"new": 1}\n')
assert sw.read_bytes() == b'{"x": 1}\n' and "changed under the backfill" in err.getvalue(), err.getvalue()
with contextlib.redirect_stderr(io.StringIO()), \
        __import__("unittest.mock").mock.patch.object(ur.os, "replace", side_effect=OSError(16, "busy")):
    assert not ur.bf_swap(sw, b'{"x": 1}\n', b'{"new": 1}\n')
assert sw.read_bytes() == b'{"x": 1}\n' and not list(t.glob(".swap.jsonl.*.tmp")), "a failed swap left its temp file"

# --since: a day after drops the 09-19 signals
bsf.write_text("")
out = run("--since", "2026-09-20", "--dry-run")
assert "would write 1 row(s)" in out, out
for bad in ("09/20", "2026-02-30"):
    r = subprocess.run([sys.executable, ur_path, "branch-sessions", "backfill", "--since", bad], env=env, capture_output=True, text=True)
    assert r.returncode != 0 and "YYYY-MM-DD" in (r.stdout + r.stderr) and "Traceback" not in r.stderr, r
bsf.write_text("\n".join(json.dumps(x) for x in rows) + "\n")

# the push fences backfilled rows as it fences the hook's: the confidential session leaves only its open repo's marker
spec = importlib.util.spec_from_loader("ur_bf", SourceFileLoader("ur_bf", ur_path))
ur = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ur)
ur.common.PROJECTS = P
reg = ({"repos": {"harbor": {}, "lab/vault": {}},
        "scopes": {"hidden": {"repos": ["lab/*"], "confidential": True}, "open": {"repos": ["harbor"]}}}, False)
(data / "testmac/calls").mkdir(exist_ok=True)
(data / "testmac/calls/2026-09-19.csv").write_text("session,project,title,cost\ns-solo,harbor,open,1\n")
res = ur.push_copy(data / "testmac", t / "push-out", ur.record_sources({"data": data, "host": "testmac"}), parsed=reg)
assert res is not None, res
pushed = (t / "push-out/branch-sessions.jsonl").read_text()
pl = [json.loads(l) for l in pushed.splitlines()]
assert not any(w in pushed for w in ("s-conf", "vault", B("v1"), B("wt4"))), pushed
bid = hashlib.sha256(("harbor\0" + B("wt4")).encode()).hexdigest()[:16]
assert {"fenced": True, "repo": "harbor", "branch_id": bid, "ts": "2026-09-19"} in pl, pl
assert any(x.get("session") == "s-solo" and x.get("source") == "backfill" for x in pl), pl
# the walker reads a command as the hook's did: no hang on a heredoc with no end, redirects, keywords, wrappers and a
# shell's -c payload off, a subshell's cd scoped, and nothing read after a cd that does not resolve
import signal
signal.alarm(20)
WX, WY = wt(H, "x"), wt(H, "y")
steps = lambda c: [(d, v, a) for d, v, a in ur.bf_git_steps(c, WX)]
assert steps("cat <<EOF > f\nhello\n") == [] and steps("echo $((1 << n))\ngit commit -m x") == [], "heredoc"
assert steps("git branch -m worktree-agent-x " + B("r") + " 2>&1") == [(WX, "branch", ["-m", "worktree-agent-x", B("r")])]
assert steps("timeout 60 git push -u origin " + B("p")) == [(WX, "push", ["-u", "origin", B("p")])]
assert steps("bash -c 'git commit -m \"a b\"'") == [(WX, "commit", ["-m", "a b"])]
assert steps("{ cd " + WY + " && git commit -m z; }") == [(WY, "commit", ["-m", "z"])]
assert steps("(cd " + WY + " && git status) && git commit -m a")[-1] == (WX, "commit", ["-m", "a"])
assert steps("cd $X && git commit -m b") == [], "an unresolved cd leaves the rest unread"
signal.alarm(0)

def scan(name, lines, since=None):
    f = t / "unit" / (name + ".jsonl")
    f.parent.mkdir(exist_ok=True)
    f.write_text("\n".join(lines) + "\n")
    return sorted((r["session"], r["repo"], r["branch"], r["signal"]) for r, _ in ur.bf_rows(ur.bf_scan([f], since))[0])
# a nested worktree add from inside worktree x names q's folder, never x's
assert scan("nested", [bash("sx", "2026-09-19T09:00:00.000Z", WX, B("x"), "git worktree add .claude/worktrees/q -b " + B("q"), "u1"),
                       tool("sm", "2026-09-19T11:00:00.000Z", str(H), "main", "Edit", {"file_path": WX + "/a.py"}, "u2")]) == [
    ("sm", "harbor", B("x"), "edit"), ("sx", "harbor", B("q"), "create")]
# --since: a folder's branch named before the window still places a signal inside it
fixl = [line("sa", "2026-09-18T10:00:00.000Z", wt(H, "fix"), B("a"), []),
        line("sb", "2026-09-22T10:00:00.000Z", wt(H, "fix"), B("b"), []),
        tool("se", "2026-09-20T10:00:00.000Z", str(H), "main", "Edit", {"file_path": wt(H, "fix") + "/a.py"}, "u3")]
assert scan("since", fixl, "2026-09-20") == [("se", "harbor", B("a"), "edit")]
# a grep that prints an old "Entered worktree" line names no folder's branch
g = "Entered worktree at \u201c" + wt(H, "g") + "\u201d on branch \u201c" + B("old") + "\u201d."
assert scan("grep", [bash("sg", "2026-09-19T08:00:00.000Z", str(H), "main", "grep -r Entered .", "u4"),
                     result("sg", "2026-09-19T08:00:01.000Z", str(H), "main", "u4", g),
                     tool("sg", "2026-09-19T08:30:00.000Z", str(H), "main", "Edit", {"file_path": wt(H, "g") + "/a.py"}, "u5")]) == []
# a linked worktree outside .claude/worktrees keys by its repo's checkout, as the hook's git_checkout does
side = P / "harbor-side"
side.mkdir(exist_ok=True)
(H / ".git/worktrees/side").mkdir(parents=True, exist_ok=True)
(side / ".git").write_text("gitdir: " + str(H / ".git/worktrees/side") + "\n")
assert scan("side", [bash("ss", "2026-09-19T08:00:00.000Z", str(side), B("side"), "git commit -m s", "u6")]) == [
    ("ss", "harbor", B("side"), "commit")]
# a dry run makes no folder and no lock file
fresh = dict(env, USAGE_DATA=str(t / "dry-data"))
assert subprocess.run([sys.executable, ur_path, "branch-sessions", "backfill", "--dry-run"], env=fresh,
                      capture_output=True, text=True).returncode == 0 and not (t / "dry-data").exists()

# a folder that cannot be locked: said, and written unlocked (calls_lock's rule), never a failed run
import contextlib, fcntl, io
os.environ.update(env)
def no_lock(*a):
    raise OSError(45, "Operation not supported")
bsf.write_text("")
err = io.StringIO()
with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()), \
        __import__("unittest.mock").mock.patch.object(ur.fcntl, "flock", no_lock):
    got_read, got_new, got_ok = ur.cmd_branch_sessions_backfill(ur.load_config())
assert got_ok and got_new == len(bsf.read_text().splitlines()) > 0 and "cannot be locked" in err.getvalue(), (got_new, err.getvalue())

# the hook appends during the run (no lock): a row it was half-way through at the read, and one it adds while the new
# file is written, each come over once; a malformed earlier row is kept, never a crash
from unittest import mock
hook_a = json.dumps({"session": "s-ha", "repo": "harbor", "branch": B("ha"), "ts": "2026-09-19T12:00:00Z", "kind": "write"})
hook_b = json.dumps({"session": "s-hb", "repo": "harbor", "branch": B("hb"), "ts": "2026-09-19T12:01:00Z", "kind": "write"})
odd = json.dumps({"session": ["s-solo"], "repo": "harbor", "branch": B("odd"), "source": "backfill", "kind": "write"})
odd2 = json.dumps({"session": "s-x", "repo": "harbor", "branch": B("odd2"), "kind": "write", "signal": ["edit"]})
bsf.write_text(odd + "\n" + odd2 + "\n" + hook_a[:20])
real_fsync = ur.os.fsync
def hook_writes(fd):
    with open(bsf, "a") as fh:
        fh.write(hook_a[20:] + "\n" + hook_b + "\n")
    return real_fsync(fd)
with contextlib.redirect_stdout(io.StringIO()), mock.patch.object(ur.os, "fsync", hook_writes):
    _, n, ok = ur.cmd_branch_sessions_backfill(ur.load_config())
lines = bsf.read_text().splitlines()
assert ok and n > 0 and lines.count(hook_a) == 1 and lines.count(hook_b) == 1 and odd in lines and odd2 in lines, lines
# an error after the swap (the closing append) reports the rewrite as made, never "NOT written"
bsf.write_text(hook_a + "\n")
real_open = open
def no_append(p, mode="r", *a, **k):
    if str(p) == str(bsf) and "a" in mode:
        raise OSError(28, "No space left on device")
    return real_open(p, mode, *a, **k)
def hook_more(fd):
    with real_open(bsf, "a") as fh:
        fh.write(hook_b + "\n")
    return real_fsync(fd)
out, err = io.StringIO(), io.StringIO()
with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), mock.patch.object(ur.os, "fsync", hook_more), \
        mock.patch("builtins.open", no_append):
    _, n, ok = ur.cmd_branch_sessions_backfill(ur.load_config())
assert ok and n > 0 and "rewritten, but" in err.getvalue() and "NOT written" not in out.getvalue(), (out.getvalue(), err.getvalue())
# …and where the file did not exist yet, the hook's first row written meanwhile is kept
bsf.unlink()
def first_row(fd):
    with open(bsf, "a") as fh:
        fh.write(hook_b + "\n")
    return real_fsync(fd)
with contextlib.redirect_stdout(io.StringIO()), mock.patch.object(ur.os, "fsync", first_row):
    ur.cmd_branch_sessions_backfill(ur.load_config())
assert bsf.read_text().splitlines().count(hook_b) == 1, bsf.read_text()

# a rewrite left undone says so and leaves the tick's marker not done, so tomorrow's tries again
bsf.write_text(hook_a + "\n")
dry = io.StringIO()
with contextlib.redirect_stdout(dry):
    ur.cmd_branch_sessions_backfill(ur.load_config(), dry_run=True)
import re
present_n = re.search(r"; (\d+) already present;", dry.getvalue()).group(1)
out = io.StringIO()
with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()), \
        mock.patch.object(ur.os, "replace", side_effect=OSError(16, "busy")):
    c0 = ur.load_config()
    ur.tick_backfill(c0, c0["tz_now"])
mk = json.loads((data / "testmac/.branch-sessions-backfilled").read_text())
assert mk["ok"] is False and mk["version"] == ur.BF_VERSION and "NOT written" in out.getvalue() \
    and "rewrite was left undone" in out.getvalue() and bsf.read_text() == hook_a + "\n", (mk, out.getvalue())
assert f"; {present_n} already present;" in out.getvalue(), (present_n, out.getvalue())   # the dry run's count
print("backfill_ok")
PYBF
check "$(python3 "$T/bf.py" "$B/usage-report" "$T" "$T/noproj" 2>&1 | tail -1)" "backfill_ok" \
  "branch-sessions backfill: each signal, refused calls, forks, api rows, weak claims, dedupe, --dry-run, --since, and the push fence"

# a loop's early signals (`kind: diverge-early`, early-redesign S5) among the other lines: attributed and fenced as its
# loop is, and no loop, finding or dollar of their own
cat > "$T/div_early.py" <<'PYDE'
import csv, datetime as dt, importlib.machinery, importlib.util, json, os, sys
from pathlib import Path
def load(name, path):
    ld = importlib.machinery.SourceFileLoader(name, path)
    mod = importlib.util.module_from_spec(importlib.util.spec_from_file_location(name, path, loader=ld))
    ld.exec_module(mod)
    return mod
ur = load("ur_de", sys.argv[1])
ov = load("ov_de", sys.argv[2]) if Path(sys.argv[2]).is_file() else None
t = Path(sys.argv[3]) / "div-early"
os.environ["USAGE_CODEX"] = str(t / "no-codex")
ur.common.CONFIG, ur.common.PROJECTS = t / "config", t / "projects"
reg = ({"repos": {"lab/vault": {}, "harbor": {}}, "scopes": {"hidden": {"repos": ["lab/*"], "confidential": True}}}, False)
src = t / "data/testmac"
(src / "calls").mkdir(parents=True)
with (src / "calls/2026-09-19.csv").open("w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["session", "project", "title"])
    w.writeheader()
    w.writerow({"session": "s-claude", "project": "harbor", "title": "open"})
end = dt.datetime(2026, 9, 19, 12, tzinfo=dt.timezone.utc).timestamp()
def lines(session, project, repo, agent):
    at = {"project": project, "branch": "claude/x/2026-09-19-" + session, "session": session, "started": 1}
    early = dict(at, kind="diverge-early", mode="shadow", action="none", rules=["E1"], found=[7], round=1, phase="build")
    loop = dict(at, agent=agent, repo=str(ur.common.PROJECTS / repo), ended=end, outcome="clean",
                rounds=[{"round": 1, "found": 7, "fixed": 7, "at": end - 60, "early_diverge": {"rules": ["E1"]}}])
    # a reservation's line (S16) names its vendor and its repo itself, so it needs no loop's end to be placed
    ruled = dict(at, kind="early-redesign", agent=agent, repo=loop["repo"], step=project + ":docs/plan.md#S1", outcome="patched")
    unjudged = dict(at, kind="early-unjudged", agent=agent, repo=loop["repo"], signal="E1", why="the brief has no Done means")   # S22's
    return [early, dict(early, kind="diverge", rules=["B"]), ruled, unjudged, loop]   # the signal first: a round comes before its loop's end
rows = lines("v-open", "harbor", "harbor", "codex") + lines("v-hidden", "vault", "lab/vault", "codex")
def put(name, rs):
    p = t / name / "build-review.jsonl"
    p.parent.mkdir()
    p.write_text("".join(json.dumps(r) + "\n" for r in rs))
    return p
mixed = put("mixed", rows)
plain = put("plain", [r for r in rows if r.get("kind") not in ("diverge-early", "early-redesign", "early-unjudged")])
assert ur.push_copy(src, t / "out", {"build-review.jsonl": mixed}, parsed=reg) is not None
sent = [json.loads(x) for x in (t / "out/build-review.jsonl").read_text().splitlines()]
# the open vendor loop's five lines go; its session is in no day file, so only the loop's own agent lets them
assert [(r["session"], r.get("kind")) for r in sent] == [("v-open", "diverge-early"), ("v-open", "diverge"), ("v-open", "early-redesign"), ("v-open", "early-unjudged"), ("v-open", None)], sent
ruled = put("ruled", [r for r in rows if r.get("kind") in ("early-redesign", "early-unjudged")])
assert ur.push_copy(src, t / "out-ruled", {"build-review.jsonl": ruled}, parsed=reg) is not None
assert [json.loads(x)["session"] for x in (t / "out-ruled/build-review.jsonl").read_text().splitlines()] == ["v-open"] * 2, "a reservation's line, or a refused one's, alone"
# a signal whose loop has not logged its end (a round comes first, or the build died) stays: nothing places it yet
alone = put("alone", [r for r in rows if r.get("kind") == "diverge-early"])
assert ur.push_copy(src, t / "out-alone", {"build-review.jsonl": alone}, parsed=reg) is not None
assert (t / "out-alone/build-review.jsonl").read_text() == "", (t / "out-alone/build-review.jsonl").read_text()
def loops(p):
    return ov.loop_records([str(p)], lambda r, q: q == "harbor")
if ov is not None:
    assert loops(mixed) == loops(plain) and [len(v) for v in loops(mixed).values()] == [1], loops(mixed)
else:
    print("SKIP overhead.loop_records: the private trim overhead implementation is not in this tree", file=sys.stderr)
def economy(p):
    return ur.review_economy({"data": p.parent, "tz_now": dt.datetime(2026, 9, 20, tzinfo=dt.timezone.utc)}, spent, "2026-09-16", "2026-09-22")
spent = [{"project": "harbor", "branch": "claude/x/2026-09-19-v-open", "agent": "reviewer", "skill": "", "cost": 10.0}]
assert economy(mixed) == economy(plain) and economy(mixed)["spend_per_branch"]["usd"] > 0, (economy(mixed), economy(plain))
print("div_early_ok")
PYDE
[ -f "$B/../lib/overhead.py" ] || echo "SKIP overhead.loop_records: the private trim overhead implementation is not in this tree"
# public-deps: optional — div_early.py reads a path that is not there as no overhead, and skips its two assertions
check "$(python3 "$T/div_early.py" "$B/usage-report" "$B/../lib/overhead.py" "$T" 2>&1 | tail -1)" "div_early_ok" \
  "an early signal's line goes and stays with its loop, and adds no loop, finding or cost"

cat > "$T/rqs1-r7.py" <<'PYR7'
import importlib.machinery, importlib.util, json, os, sys
from pathlib import Path

ur_path, root = sys.argv[1], Path(sys.argv[2])
ld = importlib.machinery.SourceFileLoader("ur_rqs1", ur_path)
spec = importlib.util.spec_from_file_location("ur_rqs1", ur_path, loader=ld)
ur = importlib.util.module_from_spec(spec)
ld.exec_module(ur)

work = root / "rqs1-r7"
work.mkdir(parents=True, exist_ok=True)
np = work / "projects"
(np / "harbor").mkdir(parents=True, exist_ok=True)
repos_json = work / "repos.json"
repos_json.write_text(json.dumps({
    "repos": {"harbor": {}, "qz-sealed": {}},
    "scopes": {"qz-scope": {"repos": ["qz-sealed"], "confidential": True}},
}))
os.environ["CLAUDE_REPOS_JSON"] = str(repos_json)
os.environ["CODEX_HOME"] = str(work / "no-codex")
os.environ["ACCOUNT_ORCA_DATA"] = str(work / "no-orca")
os.environ["ACCOUNT_ORCA_FILE"] = str(work / "no-orca.json")
os.environ["ACCOUNTS_FILE"] = str(work / "no-accounts.json")
os.environ.pop("USAGE_CODEX", None)
ur.HOME = work / "u-box"
ur.common.PROJECTS = np
open_item = {"id": "a1b2c3d4e5f6", "severity": "S2", "sources": ["reviewer", "code-review"],
             "wrong": True, "sent": True, "file": "core.py", "line": 12, "claim_hash": "9f86d081884c7d65",
             "claim": "plain open finding text",
             "members": [{"file": "core.py", "line": 14, "claim": "second open finding text"}]}
secret_item = dict(open_item, id="deadbeef0001", claim="mentions qz-sealed secret word")
member_secret = dict(open_item, id="deadbeef0002", members=[{"file": "core.py", "line": 15, "claim": "mentions qz-sealed"}])
rg = work / "review-gate.jsonl"
rows = [
    {"repo": str(np / "harbor"), "project": "harbor", "branch": "claude/n/open-items", "items": [open_item],
     "pairs": [{"id": "R1~C1", "a": "open words", "b": "more words"}]},
    {"repo": str(np / "harbor"), "project": "harbor", "branch": "claude/n/secret-claim", "items": [secret_item]},
    {"repo": str(np / "harbor"), "project": "harbor", "branch": "claude/n/secret-member", "items": [member_secret]},
    {"repo": str(np / "harbor"), "project": "harbor", "branch": "claude/n/legacy-no-items", "reviewer": 1,
     "pairs": [{"id": "R1~C1", "a": "old words", "b": "more old words"}]},
]
rg.write_text("\n".join(json.dumps(r) for r in rows) + "\n")

reg = ur.common.read_registry()
fence = ur.snapshot_fence(reg)
hit = ur.fence_hit(ur.fence_words(reg), ur.floor_parts(reg))

out_push = work / "push"
out_push.mkdir()
dropped, unread = ur.fence_records({"review-gate.jsonl": rg}, out_push, reg, fence, hit, set())
assert dropped == 2 and not unread, (dropped, unread)
pushed = [json.loads(l) for l in (out_push / "review-gate.jsonl").read_text().splitlines()]
assert [r["branch"] for r in pushed] == ["claude/n/open-items", "claude/n/legacy-no-items"], pushed
it = pushed[0]["items"][0]
assert "claim" not in it and "members" not in it, it
assert (it["id"], it["severity"], it["sources"], it["wrong"], it["sent"], it["file"], it["line"], it["claim_hash"]) == (
    "a1b2c3d4e5f6", "S2", ["reviewer", "code-review"], True, True, "core.py", 12, "9f86d081884c7d65")
assert "items" not in pushed[1]
assert [r["pairs"] for r in pushed] == [[{"id": "R1~C1"}]] * 2, pushed

# Export path: same fencing-before-stripping rule through the real export judge
judge = ur.export_judge("node-rqs1", parsed=reg)
assert judge is not None
kept_lines, exp_drop = ur.export_jsonl(rg, judge)
assert exp_drop == 2 and len(kept_lines) == 2, (exp_drop, kept_lines)
exported = [json.loads(l) for l in kept_lines]
assert [r["branch"] for r in exported] == ["claude/n/open-items", "claude/n/legacy-no-items"], exported
assert "claim" not in exported[0]["items"][0] and "members" not in exported[0]["items"][0]
assert exported[0]["items"][0]["claim_hash"] == "9f86d081884c7d65"
assert "items" not in exported[1]
assert [r["pairs"] for r in exported] == [[{"id": "R1~C1"}]] * 2, exported
print("rqs1_r7_ok")
PYR7
check "$(python3 "$T/rqs1-r7.py" "$B/usage-report" "$T" 2>&1 | tail -1)" "rqs1_r7_ok" \
  "review-quality R7: push and export fence on items[].claim/members first, then strip finding text keeping counts and hashes"

echo "evolve-any-node-build S7: usage-report publish, closed key lists, place-less fence, node export, two hosts, 6h tick"
DQ=$(peer dispatch-queue)
if [ -n "$DQ" ]; then
cat > "$T/s7_publish.py" <<'PYS7'
import csv
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

UR_BIN, DQ_BIN, ROOT = sys.argv[1], sys.argv[2], Path(sys.argv[3])
WORK = ROOT / "s7-publish"
WORK.mkdir(parents=True, exist_ok=True)

GIT_CFG = WORK / "gitconfig"
GIT_CFG.write_text("[user]\n\tname = suite\n\temail = suite\n[init]\n\tdefaultBranch = main\n")

QUEUE_REPO = WORK / "queue.git"
subprocess.run(["git", "init", "-q", "--bare", str(QUEUE_REPO)], check=True,
               env=dict(os.environ, GIT_CONFIG_GLOBAL=str(GIT_CFG)))

PROJ = WORK / "projects"
(PROJ / "harbor").mkdir(parents=True, exist_ok=True)
(PROJ / "qz-sealed").mkdir(parents=True, exist_ok=True)

REPOS_JSON = WORK / "repos.json"
REPOS_JSON.write_text(json.dumps({
    "repos": {
        "harbor": {"github": "org-open/harbor"},
        "qz-sealed": {"github": "org-open/qz-sealed"},
    },
    "scopes": {
        "open-sc": {"repos": ["harbor"]},
        "qz-secret-scope": {"repos": ["qz-sealed", "secorg/*", "system/qz-priv"], "confidential": True},
    },
}))


def make_host_env(host, now_iso):
    hroot = WORK / f"h-{host}"
    cfg = hroot / "config"
    log = hroot / "logdir"
    data = hroot / "data"
    wk = hroot / "weekly"
    home = hroot / "home"
    for d in (cfg / "regatta", cfg / "wharf-runs", cfg / "lighthouse", log, data / host / "calls", wk, home):
        d.mkdir(parents=True, exist_ok=True)
    (cfg / "regatta" / "projects").write_text(str(PROJ) + "\n")
    (cfg / "regatta" / "log-dir").write_text(str(log) + "\n")
    (cfg / "wharf-runs" / "queue-repo").write_text(str(QUEUE_REPO) + "\n")
    (cfg / "wharf-runs" / "hosts-sample").write_text("off\n")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "DISPATCH_", "USAGE_")) and k != "REGATTA_UNATTENDED"}
    env.update({
        "HOME": str(home),
        "GIT_CONFIG_GLOBAL": str(GIT_CFG),
        "REGATTA_CONFIG": str(cfg),
        "CLAUDE_REPOS_JSON": str(REPOS_JSON),
        "ACCOUNTS_FILE": str(hroot / "no-accounts.json"),
        "ACCOUNT_ORCA_DATA": str(hroot / "no-orca"),
        "ACCOUNT_ORCA_FILE": str(hroot / "no-orca.json"),
        "CODEX_HOME": str(hroot / "no-codex"),
        "USAGE_HOST": host,
        "USAGE_DATA": str(data),
        "USAGE_WEEKLY": str(wk),
        "USAGE_CONFIG": str(hroot / "no-usage.json"),
        "USAGE_RENDER": "0",
        "USAGE_DAY_REPORT": "0",
        "USAGE_NOW": now_iso,
        "USAGE_DISPATCH_QUEUE": DQ_BIN,
        "USAGE_LIMIT_LOG": str(hroot / "limits.jsonl"),
        "USAGE_ACCOUNT": str(ROOT / "acct.py"),
        "USAGE_CC": str(hroot / "no-cc"),
        "USAGE_ARCHIVE": str(hroot / "no-archive"),
        "USAGE_CLAUDE_JSON": str(hroot / "no-claude.json"),
        "USAGE_APP": str(hroot / "no-app"),
        "USAGE_CODEX": str(hroot / "no-codex"),
        "TZ": "UTC",
    })
    return hroot, cfg, log, data, wk, env


def run_ur(env, *args):
    return subprocess.run([sys.executable, UR_BIN, *args], capture_output=True, text=True,
                          stdin=subprocess.DEVNULL, env=env)


def fleet_ref(host):
    normalized = re.sub(r"[^a-z0-9._-]", "_", host.lower())
    mark = "x" + hashlib.sha256(("host:" + normalized).encode()).hexdigest()[:8]
    return "refs/regatta/records/" + mark


def qshow(ref, path):
    r = subprocess.run(["git", "--git-dir=" + str(QUEUE_REPO), "show", f"{ref}:{path}"],
                       capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


def qrev(ref):
    r = subprocess.run(["git", "--git-dir=" + str(QUEUE_REPO), "rev-parse", "-q", "--verify", ref],
                       capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def qparents(sha):
    r = subprocess.run(["git", "--git-dir=" + str(QUEUE_REPO), "rev-list", "--parents", "-n", "1", sha],
                       capture_output=True, text=True)
    return r.stdout.strip().split()[1:] if r.returncode == 0 else []


NOW_ISO = "2026-12-27T10:00:00+00:00"
NOW_TS = int(dt.datetime.fromisoformat(NOW_ISO).timestamp())
DAY_NOW = "2026-12-27"
DAY_OLD_10 = "2026-12-17"   # 10 days old: outside 8d review window, inside 14d general window
DAY_OLD_16 = "2026-12-11"   # 16 days old: outside 14d general window

hroot, cfg, log, data, wk, env_a = make_host_env("hosta", NOW_ISO)

# Partial and standalone installations cannot classify retired login keys from today's modules.
sys.path.insert(0, str(Path(UR_BIN).parent.parent / "lib"))
from records_publish import build_published_tree, cut_ci_usage, cut_gate, cut_limit_changes, cut_ops, cut_themes, hash_session, load_or_create_secret, row_epoch

# A torn exclusive creation must never fall back to a different, unstored key on each publication.
key_path = WORK / "session-key"
key = load_or_create_secret(key_path)
assert load_or_create_secret(key_path) == load_or_create_secret(key_path, create=False) == key
assert hash_session(key, "same-session") == hash_session(load_or_create_secret(key_path), "same-session")
for raw in ("", "a" * 32, "g" * 64, "\u2603" * 64):
    key_path.write_text(raw)
    for create in (True, False, True):
        try:
            load_or_create_secret(key_path, create=create)
        except ValueError:
            pass
        else:
            raise AssertionError("malformed persisted key was accepted")
        assert key_path.read_text() == raw
for raw in ("", "b" * 64):
    key_path.unlink()
    def racing_creator(*args, **kwargs):
        key_path.write_text(raw)
        raise FileExistsError()
    with mock.patch("records_publish.os.link", side_effect=racing_creator):
        try:
            raced = load_or_create_secret(key_path)
        except ValueError:
            assert raw == ""
        else:
            assert raced == raw.encode() and len(raced) == 64

# Account labels absent from confidential words must still leave no login names, on either sanitizing pass.
for cutter, field in ((cut_ops, "budget"), (lambda d: cut_ci_usage(d, lambda _: True), "accounts")):
    raw = {field: {f"acct-login-{n}": {"state": "ok", "used": n, "month_used": n, "why": "drop"} for n in range(12)}}
    cut = cutter(raw)
    assert isinstance(cut[field], list) and len(cut[field]) == 12, cut
    assert "acct-login" not in json.dumps(cut) and "why" not in json.dumps(cut), cut
    assert cutter(cut) == cut, (field, cut, cutter(cut))

# Fresh events and round timestamps take precedence over an old loop start.
assert row_epoch({"started": NOW_TS - 10 * 86400, "at": NOW_ISO}) == NOW_TS
assert row_epoch({"ts": NOW_TS - 10 * 86400, "rounds": [{"at": NOW_ISO}, {"at": "bad"}, None]}) == NOW_TS
assert row_epoch({"started": "bad", "rounds": [{}]}) is None

# Gate's real benchmark caller is a relative file path, while plain caller labels remain useful.
for caller in ("bench/redaction/run.py", "run.py", "../run", "/var/bench/run.py", "C:\\bench\\run.py"):
    cut = cut_gate({"caller": caller, "site": "keel.check", "status": "ok"}, lambda x: x)
    assert cut == {"site": "keel.check", "status": "ok"}, cut
assert cut_gate({"caller": "bench", "status": "ok"}, lambda x: x)["caller"] == "bench"

# Snapshot ages come from their content, never the fresh mtime of a copy or another theme's date.
snap_src = WORK / "snapshot-source"
(snap_src / "plumb/asks").mkdir(parents=True)
ci_path = snap_src / "ci-usage.json"
ci_path.write_text(json.dumps({"as_of": "2026-01-01", "accounts": {"acct-login-alpha": {"month_used": 9}}}))
(snap_src / "intake-state.json").write_text(json.dumps({"repos": {
    "expired": {"since": "2026-01-01T00:00:00Z", "reconciled": 1767225600},
    "fresh-since": {"since": NOW_ISO, "reconciled": 1767225600},
    "fresh-reconciled": {"since": "2026-01-01T00:00:00Z", "reconciled": NOW_TS},
    "invalid-since": {"since": "not-a-date", "reconciled": 1767225600},
    "four-days-old": {"reconciled": NOW_TS - 4 * 86400},
    "unknown": {"since": None, "reconciled": None},
}}))
(snap_src / "plumb/asks/themes.json").write_text(json.dumps({
    "old-theme": {"count": 2, "last": {"date": "2026-01-01"}},
    "fresh-theme": {"count": 1, "first": {"date": "2026-01-01"}, "last": {"date": DAY_NOW}, "sig": ["drop"]},
    "recent-ship": {"count": 1, "last": {"date": "2026-01-01"}, "shipped": {"ref": "PR 9", "on": DAY_NOW}},
    "qz-sealed-theme": {"last": {"date": DAY_NOW}},
}))
(snap_src / "review-gate.jsonl").write_text("\n".join(json.dumps({"ts": NOW_TS - days * 86400, "branch": branch})
    for days, branch in ((9, "claude/n/old-review"), (7, "claude/n/fresh-review"))) + "\n")
for phase in ("old", "fresh", "short-window"):
    if phase != "old":
        ci_path.write_text(json.dumps({"as_of": NOW_TS - (4 * 86400 if phase == "short-window" else 0),
                                       "accounts": {"acct-login-alpha": {"month_used": 9}}}))
    snap_out = WORK / ("snapshot-" + phase)
    build_published_tree(snap_src, snap_out, now_ts=NOW_TS, today_iso=DAY_NOW,
        repo_key_fn=lambda x: x, hash_sid=lambda _: "s:fixture", repo_ok=lambda _: True,
        text_ok=lambda text: "qz-sealed" not in text, conf_scopes={"qz-secret-scope"},
        **({"window_days": 3, "review_days": 2} if phase == "short-window" else {}))
    assert (snap_out / "ci-usage.json").exists() == (phase == "fresh"), phase
    themes = json.loads((snap_out / "plumb/asks/themes.json").read_text())
    assert set(themes) == {"fresh-theme", "recent-ship"} and "sig" not in themes["fresh-theme"], themes
    intake_state = json.loads((snap_out / "intake-state.json").read_text())["repos"]
    expected_state = {"fresh-since", "fresh-reconciled", "unknown"}
    if phase != "short-window":
        expected_state.add("four-days-old")
    assert set(intake_state) == expected_state, (phase, intake_state)
    if phase == "short-window":
        assert not (snap_out / "review-gate.jsonl").exists()
    else:
        reviews = [json.loads(l) for l in (snap_out / "review-gate.jsonl").read_text().splitlines()]
        assert [r["branch"] for r in reviews] == ["claude/n/fresh-review"], reviews
for shapes in (None, {}, {"another/key": "host"}, {"retired/key": "unknown"}, {"retired/key": "login"}):
    for word in ("acct-login-retired", "acct-alpha@example.invalid", "*"):
        cut = cut_limit_changes({"key": "retired/key", "word": word}, lambda x: x, shapes)
        assert (cut.get("word") == "*") if word == "*" else ("word" not in cut), (shapes, word, cut)
for shape in ("host", "plain", "project", "provider", "repository"):
    cut = cut_limit_changes({"key": "present/key", "word": "harbor"}, lambda x: x, {"present/key": shape})
    assert cut["word"] == "harbor", (shape, cut)

# Ship refs use the forms asks writes, never a file path or unvalidated scalar text.
for ref in ("PR 7", "PR7", "PR#7", "#7", "org-open/harbor#7", "abc1234", "a" * 40):
    cut = cut_themes({"release": {"shipped": {"ref": ref, "on": DAY_NOW}}}, lambda _: True)
    assert cut["release"]["shipped"] == {"ref": ref, "on": DAY_NOW}, (ref, cut)
for ref in ("modules/plumb/bin/asks", "docs/brief.md", "topic/name", "../notes", "/var/reports/ask.json",
            "~/work/file", "plain free text", "PR 7\ntrailing", "a" * 41):
    cut = cut_themes({"release": {"shipped": {"ref": ref, "on": DAY_NOW}}}, lambda _: True)
    assert cut["release"]["shipped"] == {"on": DAY_NOW}, (ref, cut)
for scalar in (None, True, 7, 3.5, "PR 7", "private shipping notes", ["PR 7"]):
    cut = cut_themes({"release": {"count": 1, "shipped": scalar}}, lambda _: True)["release"]
    assert cut == ({"count": 1, "shipped": None} if scalar is None else {"count": 1}), (scalar, cut)
cut = cut_themes({"release": {"shipped": {"ref": "PR 7", "on": DAY_NOW}}}, lambda text: "PR 7" not in text)
assert cut["release"]["shipped"] == {"on": DAY_NOW}, cut

# With no confidential wildcard, unknown selectors reach the fleet cutter rather than the earlier repo fence.
schema_root, _, _, _, _, schema_env = make_host_env("schema-open", NOW_ISO)
schema_reg = schema_root / "open-repos.json"
schema_reg.write_text(json.dumps({"repos": {"harbor": {"github": "org-open/harbor"}}}))
(schema_root / "limits.jsonl").write_text("\n".join(json.dumps({
    "at": NOW_ISO, "host": "schema-open", "key": "lighthouse/retired-login-cap", "verb": "set",
    "word": word, "old": "80", "new": "90",
}) for word in ("acct-login-retired", "acct-alpha@example.invalid")) + "\n")
schema_pub = run_ur(dict(schema_env, CLAUDE_REPOS_JSON=str(schema_reg)), "publish")
assert schema_pub.returncode == 0, (schema_pub.stdout, schema_pub.stderr)
schema_rows = [json.loads(l) for l in qshow(fleet_ref("schema-open"), "limit-changes.jsonl").splitlines()]
assert len(schema_rows) == 2 and all("word" not in row and row["verb"] == "set" for row in schema_rows), schema_rows

# Seed usage day CSVs: open session, confidential session, session tainted by fence.log `out`, and an old 16d file
csv_fields = ["day", "host", "source", "session", "title", "project", "model", "effort", "skill", "agent",
              "entry", "calls", "input", "output", "cache_read", "cache_write_5m", "cache_write_1h",
              "calls_over_200k", "calls_over_400k", "cost", "first", "last", "account", "branch"]


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=csv_fields)
        w.writeheader()
        for r in rows:
            base = {k: "" for k in csv_fields}
            base.update(r)
            w.writerow(base)


write_csv(data / "hosta" / "calls" / f"{DAY_NOW}.csv", [
    {"day": DAY_NOW, "host": "hosta", "source": "cc", "session": "sess-open-1111", "title": "Private session title text",
     "project": str(PROJ / "harbor"), "model": "claude-opus-5", "calls": "3", "cost": "1.2500", "account": "acct-work",
     "branch": "claude/hosta/feat-a"},
    {"day": DAY_NOW, "host": "hosta", "source": "cc", "session": "sess-open-1111", "title": "Second row same session",
     "project": "harbor", "model": "claude-sonnet-5", "calls": "2", "cost": "0.5000", "account": "acct-work",
     "branch": "claude/hosta/feat-b"},
    {"day": DAY_NOW, "host": "hosta", "source": "cc", "session": "sess-open-2222", "title": "Another open session",
     "project": "harbor", "model": "claude-opus-5", "calls": "1", "cost": "0.2500", "account": "acct-personal"},
    {"day": DAY_NOW, "host": "hosta", "source": "cc", "session": "sess-conf-9999", "title": "Secret work",
     "project": str(PROJ / "qz-sealed"), "model": "claude-opus-5", "calls": "4", "cost": "2.0000", "account": "acct-priv"},
    # Tainted via fence.log `out` below: its open harbor row must be dropped too!
    {"day": DAY_NOW, "host": "hosta", "source": "cc", "session": "sess-taint-7777", "title": "Open row of tainted session",
     "project": "harbor", "model": "claude-opus-5", "calls": "2", "cost": "0.8000", "account": "acct-personal"},
    # Tainted via fence.log `in` with cwd="-" below: must also be dropped!
    {"day": DAY_NOW, "host": "hosta", "source": "cc", "session": "sess-indash-4444", "title": "Open row of in-dash session",
     "project": "harbor", "model": "claude-opus-5", "calls": "1", "cost": "0.3000", "account": "acct-personal"},
    # Tainted ONLY via 8-char confidential asks.jsonl prefix `asktaint`: full UUID must be dropped!
    {"day": DAY_NOW, "host": "hosta", "source": "cc", "session": "asktaint-1111-2222-3333-444444444444", "title": "Open row tainted by asks",
     "project": "harbor", "model": "claude-opus-5", "calls": "1", "cost": "0.4000", "account": "acct-personal"},
])
write_csv(data / "hosta" / "calls" / f"{DAY_OLD_16}.csv", [
    {"day": DAY_OLD_16, "host": "hosta", "source": "cc", "session": "sess-open-1111", "title": "Too old day",
     "project": "harbor", "model": "claude-opus-5", "calls": "1", "cost": "0.1000"},
])

# Seed review-gate.jsonl (fresh with free text + unknown key + judge path + skipped prose, 10d old outside 8d window, confidential row)
(data / "review-gate.jsonl").write_text("\n".join(json.dumps(r) for r in [
    {"ts": NOW_ISO, "repo": str(PROJ / "harbor"), "project": "harbor", "branch": "claude/hosta/feat-a",
     "findings": {"S1": 0, "S2": 1}, "wrong": {"S2": 1}, "opus_usd": 0.42, "why": "free text must go",
     "judge_path": True, "judge": "modules/wharf/bin/review-gate", "skipped": "owner free text why",
     "unknown_extra_key": "must-be-dropped",
     "items": [{"id": "i1", "severity": "S2", "sources": ["reviewer"], "wrong": True, "sent": True,
                "file": "secret/path.py", "line": 42, "claim_hash": "abcd1234", "claim": "finding prose", "members": []}],
     "pairs": [{"id": "R1~C1", "opus": True, "a": "claim a prose", "b": "claim b prose", "jev_error": "err prose"}]},
    {"ts": f"{DAY_OLD_10}T10:00:00+00:00", "repo": str(PROJ / "harbor"), "project": "harbor",
     "branch": "claude/hosta/old-10d", "findings": {"S2": 1}},
    {"ts": NOW_ISO, "repo": str(PROJ / "qz-sealed"), "project": "qz-sealed", "branch": "claude/hosta/sec",
     "findings": {"S1": 1}},
]) + "\n")

# Seed build-review.jsonl (fresh with findings text, worktree, session, why, judge path, continued_by UUID & rule; plus 10d old & asks-tainted)
(data / "build-review.jsonl").write_text("\n".join(json.dumps(r) for r in [
    {"branch": "claude/hosta/feat-a", "session": "sess-open-1111", "repo": str(PROJ / "harbor"),
     "project": "harbor", "worktree": str(PROJ / "harbor/.claude/worktrees/feat-a"),
     "started": NOW_TS - 300, "ended": NOW_TS - 60, "outcome": "clean", "why": "free text why",
     "continued_by": "11111111-2222-3333-4444-555555555555", "extra_unknown": 123,
     "rounds": [{"round": 1, "at": NOW_TS - 120, "found": 1, "fixed": 1, "findings": "## Huge finding text\nsecret",
                 "judge_path": True, "judge": ".claude/workflow.json",
                 "note": "builder prose note", "why": "round why", "classes": {"A": 1}, "mystery": "drop"}]},
    {"branch": "claude/hosta/feat-b", "session": "sess-open-2222", "repo": str(PROJ / "harbor"),
     "project": "harbor", "started": NOW_TS - 200, "ended": NOW_TS - 50, "outcome": "clean",
     "continued_by": "rule", "rounds": []},
    {"branch": "claude/hosta/tainted-by-asks", "session": "asktaint-1111-2222-3333-444444444444",
     "repo": str(PROJ / "harbor"), "project": "harbor", "started": NOW_TS - 180, "ended": NOW_TS - 40,
     "outcome": "clean", "rounds": []},
    {"branch": "claude/hosta/old-br", "session": "sess-open-1111", "repo": str(PROJ / "harbor"),
     "project": "harbor", "started": NOW_TS - 10 * 86400, "ended": NOW_TS - 10 * 86400, "outcome": "clean", "rounds": []},
    {"branch": "claude/hosta/fresh-event", "session": "sess-open-1111", "repo": str(PROJ / "harbor"),
     "started": NOW_TS - 10 * 86400, "at": NOW_ISO, "kind": "early-unjudged"},
    {"branch": "claude/hosta/fresh-round", "session": "sess-open-1111", "repo": str(PROJ / "harbor"),
     "started": NOW_TS - 10 * 86400, "at": NOW_TS - 10 * 86400, "rounds": [{"at": NOW_ISO, "found": 1}]},
]) + "\n")

# Seed limit-changes.jsonl (login-shaped word must be dropped, wildcard kept, login-grant old/new scrubbed, verb kept)
(hroot / "limits.jsonl").write_text("\n".join(json.dumps(r) for r in [
    {"at": NOW_ISO, "host": "hosta", "key": "lighthouse/week-soft-max", "verb": "set",
     "word": "acct-login-alpha", "old": "80", "new": "90"},
    {"at": NOW_ISO, "host": "hosta", "key": "lighthouse/week-soft-max", "verb": "set",
     "word": "*", "old": "75", "new": "85"},
    {"at": NOW_ISO, "host": "hosta", "key": "lighthouse/login-grant", "verb": "set",
     "word": "hosta", "old": "login=acct-login-beta,until=2026-12-31,program=/usr/local/bin/tool", "new": "none"},
]) + "\n")

# Seed ALL place-less classes with: (a) a clean row with no repo/worktree/project -> KEPT,
# (b) a row with a confidential word -> DROPPED, and (c) free text + unknown keys -> STRIPPED!

# 1. ops.jsonl
(log / "ops.jsonl").write_text("\n".join(json.dumps(r) for r in [
    {"as_of": NOW_TS - 60, "host": "hosta", "registry": "ok", "slots": {"busy": 1, "max": 4},
     "why": {"queue": "free text failure"}, "weeks": {"acct-priv-login": {"weekly": 42, "five_hour": 10}},
     "budget": {"acct-login-alpha": {"state": "ok", "used": 100, "why": "free budget text"}}, "unknown_k": "drop"},
    {"as_of": NOW_TS - 30, "host": "hosta", "registry": "qz-sealed-leak"},
    {"as_of": NOW_TS - 16 * 86400, "host": "hosta", "registry": "ok"},
]) + "\n")

# 2. gate.jsonl (no place `?` kept; confidential word dropped; confidential source dropped; free text `error`/`approved` stripped)
(log / "gate.jsonl").write_text("\n".join(json.dumps(r) for r in [
    {"ts": NOW_ISO, "host": "hosta", "site": "keel.check", "provider": "claude", "model": "haiku",
     "source": "?", "items": 2, "status": "ok", "cost_usd": 0.01, "ms": 200, "caller": "bench/redaction/run.py",
     "error": "free error text", "approved": "owner quote", "table": "/etc/secret/table.json", "extra_k": 1},
    {"ts": NOW_ISO, "host": "hosta", "site": "qz-sealed.site", "provider": "claude", "source": "?", "status": "ok"},
    {"ts": NOW_ISO, "host": "hosta", "site": "keel.check", "provider": "claude", "source": "qz-sealed", "status": "ok"},
]) + "\n")

# 3. plumb/asks/runs.jsonl (no place kept; confidential word dropped; gate_error/match_note stripped)
asks_dir = log / "plumb" / "asks"
asks_dir.mkdir(parents=True, exist_ok=True)
(asks_dir / "runs.jsonl").write_text("\n".join(json.dumps(r) for r in [
    {"ts": NOW_ISO, "days": 7, "prompts": 12, "machine": 2, "fenced_sessions": 1, "labelled_by": "model",
     "gate_calls": 3, "cost_usd": 0.05, "gate_error": "free error text", "match_note": "free note", "unknown_x": 9},
    {"ts": NOW_ISO, "days": 7, "prompts": 1, "labelled_by": "qz-sealed-model"},
]) + "\n")

# 4. aurora/evolve/probes.jsonl (no place kept; confidential word dropped; detail/doc path stripped)
ev_dir = log / "aurora" / "evolve"
ev_dir.mkdir(parents=True, exist_ok=True)
(ev_dir / "probes.jsonl").write_text("\n".join(json.dumps(r) for r in [
    {"time": NOW_ISO, "fenced": 1, "not_probed": ["free"], "unknown_p": 1,
     "journey": [{"stage": "render", "ok": True, "detail": "free prose detail /Users/x/tmp"}],
     "docs": [{"doc": str(PROJ / "harbor/docs/a.md"), "stages": [{"stage": "parse", "ok": True, "detail": "prose"}]},
              {"doc": str(PROJ / "qz-sealed/docs/s.md"), "stages": [{"stage": "parse", "ok": False, "detail": "secret"}]}]},
    {"time": NOW_ISO, "fenced": 0, "journey": [{"stage": "qz-sealed-stage", "ok": False}]},
]) + "\n")

# 5. aurora/evolve/coverage.jsonl (no place kept; confidential scope dropped; confidential word dropped; why/unobserved stripped)
(ev_dir / "coverage.jsonl").write_text("\n".join(json.dumps(r) for r in [
    {"version": 1, "time": NOW_ISO, "lenses_sha": "abc123", "bad_scopes": 0, "skipped_confidential": 1,
     "surface": {"items": 10, "unobserved": ["secret-file"], "fenced": 2, "ignored": 1}, "extra_cov": 1,
     "scopes": [
         {"scope": "open-sc", "confidential": False, "counts": {"observed": 5}, "profile_error": False,
          "cells": [{"lens": "ops", "source": "ops-log", "state": "observed", "required": True, "why": "free cell why"}],
          "manifest": {"scope": "open-sc", "time": NOW_ISO, "quiet_ok": True, "lenses_sha": "abc123",
                       "why": ["free manifest why"], "pass_session": "sess-secret-id",
                       "collectors": [{"id": "ops", "required": True, "state": "observed"}]}},
         {"scope": "qz-secret-scope", "confidential": True, "counts": {"observed": 1}, "cells": [], "manifest": {}},
     ]},
    {"version": 1, "time": NOW_ISO, "lenses_sha": "qz-sealed-sha", "scopes": []},
]) + "\n")

# 6. fence.log (TSV + already-cut JSONL: `out` taints sess-taint-7777; `in` with cwd="-" taints sess-indash-4444;
#    confidential JSONL `repo` dropped; confidential word in guard dropped)
(log / "fence.log").write_text("\n".join([
    f"2026-12-27T09:00:00+0000\tqz-secret-scope\tBash\t-\tsess-taint-7777\tout",
    f"2026-12-27T09:02:00+0000\tqz-secret-scope\tBash\t-\tsess-indash-4444\tin",
    f"2026-12-27T09:05:00+0000\tqz-secret-scope\tRead\t{PROJ / 'harbor'}\tsess-open-1111\tin",
    f"2026-12-27T09:10:00+0000\tqz-secret-scope\tqz-sealed-tool\t{PROJ / 'harbor'}\tsess-open-1111\tin",
    f"2026-12-27T09:15:00+0000\tqz-secret-scope\tRead\t{PROJ / 'qz-sealed'}\tsess-conf-9999\tin",
    json.dumps({"time": "2026-12-27T09:20:00+0000", "guard": "Read", "verdict": "in", "repo": "system"}),
]) + "\n")

# 7. ci-usage.json (place-less JSON object: clean kept, confidential account & why dropped)
(log / "ci-usage.json").write_text(json.dumps({
    "as_of": NOW_TS - 30, "host": "hosta", "why": "free top why", "unknown_ci": 1,
    "token": {"github": "ok", "circleci": "ok"},
    "accounts": {
        "acct-login-alpha": {"state": "ok", "month_used": 120, "week_used": 30, "net_amount": 0, "unit": "minutes", "why": "/etc/secret"},
        "qz-sealed-acct": {"state": "ok", "month_used": 999, "unit": "minutes"},
    },
}))

# 8. plumb/asks/themes.json (word hashes `sig` & raw `sessions` dropped; dict `shipped` preserved; confidential theme slug dropped)
(asks_dir / "themes.json").write_text(json.dumps({
    "queue-stalls": {"sig": ["a1b2c3", "d4e5f6"], "level": "EN", "kind": "bug", "count": 3,
                     "sessions": {"sess-ope": DAY_NOW}, "first": {"session": "sess-ope", "date": DAY_NOW},
                     "last": {"session": "sess-ope", "date": DAY_NOW},
                     "shipped": {"ref": "PR 7", "on": DAY_NOW}, "extra_th": 1},
    "relative-file": {"count": 1, "shipped": {"ref": "modules/plumb/bin/asks", "on": DAY_NOW}},
    "scalar-shipping": {"count": 1, "shipped": "private shipping notes"},
    "qz-sealed-theme": {"sig": ["111111"], "level": "EN", "kind": "bug", "count": 1,
                        "first": {"session": "s1", "date": DAY_NOW}, "last": {"session": "s1", "date": DAY_NOW}},
}))

# 9. Repo-placed new classes: ops-verdicts.jsonl (classify w/ nested labels & list held, amends, bound_of), intake, asks, overrules
(log / "ops-verdicts.jsonl").write_text("\n".join(json.dumps(r) for r in [
    {"ts": NOW_TS - 60, "key": "harbor#1", "repo": "harbor", "target": "harbor", "scope": "open-sc",
     "number": 1, "kind": "bug", "rung": 1, "would": "lay", "published": True,
     "labels": {"importance": "high", "urgency": "soon", "cost": "small", "clarity": "clear", "extra": "drop"},
     "held": ["money"], "caps": {"week_share": "ok", "place": "free text"},
     "why": "free verdict why", "misses": ["free miss text"], "extra_ov": 1},
    {"ts": NOW_TS - 55, "key": "harbor#1", "repo": "harbor", "target": "harbor", "number": 1,
     "amends": NOW_TS - 60, "pr": 42, "run_cost_usd": 1.25},
    {"ts": NOW_TS - 52, "event": "bound", "bound_of": "harbor", "armed": True, "days": 14,
     "live": 5, "bound": 40, "fixed": 3, "over": 0, "latent": 1, "held": 2, "unsorted": 0,
     "filed": 4, "filed_week": 2, "forgotten": 0},
    {"ts": NOW_TS - 50, "key": "qz-sealed#2", "repo": "qz-sealed", "scope": "qz-secret-scope", "number": 2, "kind": "bug"},
    {"ts": NOW_TS - 48, "event": "bound", "bound_of": "qz-sealed", "live": 1, "bound": 5},
]) + "\n")

(log / "intake.jsonl").write_text("\n".join(json.dumps(r) for r in [
    {"seen": NOW_TS - 60, "repo": "harbor", "slug": "org-open/harbor", "scope": "open-sc", "event": "opened",
     "number": 1, "kind": "bug", "close_reason": "free close prose", "url": "https://github.com/org-open/harbor/issues/1",
     "body_sha": "deadbeef", "extra_in": 1},
    {"seen": NOW_TS - 50, "repo": "qz-sealed", "slug": "org-open/qz-sealed", "scope": "qz-secret-scope", "event": "opened", "number": 2},
]) + "\n")

(log / "intake-state.json").write_text(json.dumps({
    "repos": {
        "harbor": {"since": NOW_ISO, "reconciled": NOW_TS - 60, "skip": "some free skip reason", "open": {"1": {"title": "prose"}}},
        "qz-sealed": {"since": NOW_ISO, "reconciled": NOW_TS - 60, "skip": None},
    },
    "fenced": ["qz-secret-scope"],
}))

(asks_dir / "asks.jsonl").write_text("\n".join(json.dumps(r) for r in [
    {"id": "ask1", "date": DAY_NOW, "ts": NOW_ISO, "week": "2026-W52", "project": "harbor",
     "session": "sess-ope", "sieve": "ask", "target": "system", "kind": "bug", "level": "EN",
     "detect": "yes", "by": "model", "theme": "queue-stalls", "sig": ["deadbe"], "extra_a": 1},
    {"id": "ask-taint", "date": DAY_NOW, "ts": NOW_ISO, "week": "2026-W52", "project": "harbor",
     "session": "sess-tai", "sieve": "ask", "target": "system"},
    {"id": "ask-unknown", "date": DAY_NOW, "ts": NOW_ISO, "week": "2026-W52", "project": "harbor",
     "session": "zzzzzzzz", "sieve": "ask", "target": "system"},
    {"id": "ask-taints-full", "date": DAY_NOW, "ts": NOW_ISO, "week": "2026-W52", "project": "qz-sealed",
     "session": "asktaint", "sieve": "ask", "target": "system"},
    {"id": "ask-conf", "date": DAY_NOW, "ts": NOW_ISO, "week": "2026-W52", "project": "qz-sealed",
     "session": "sess-con", "sieve": "ask", "target": "system"},
]) + "\n")

(asks_dir / "overrules.jsonl").write_text("\n".join(json.dumps(r) for r in [
    {"id": "ov1", "date": DAY_NOW, "week": "2026-W52", "channel": "memo", "kind": "overruled",
     "project": "harbor", "session": "sess-ope", "question": "free question text", "extra_o": 1},
    {"id": "ov-unknown", "date": DAY_NOW, "week": "2026-W52", "channel": "ask", "kind": "overruled",
     "project": "harbor", "session": "yyyyyyyy-0000-0000-0000-000000000000"},
    {"id": "ov-conf", "date": DAY_NOW, "week": "2026-W52", "channel": "memo", "kind": "overruled",
     "project": "qz-sealed", "session": "sess-conf-9999"},
]) + "\n")

# --- Test 1: publish --dry-run writes nothing (even on a read-only <data>/<host> dir), prints size ---
ro_dir = data / "hosta"
if os.geteuid() != 0:
    ro_dir.chmod(0o555)
try:
    r_dry = run_ur(env_a, "publish", "--dry-run")
finally:
    if os.geteuid() != 0:
        ro_dir.chmod(0o755)
assert r_dry.returncode == 0 and "dry-run" in r_dry.stdout and "B raw" in r_dry.stdout and "B zlib" in r_dry.stdout, (r_dry.returncode, r_dry.stdout, r_dry.stderr)
assert not qrev(fleet_ref("hosta")), "dry-run must not push"
assert not (data / "hosta" / ".published").exists(), "dry-run must not write .published"
assert not (data / "hosta" / ".pushed-sessions").exists(), "dry-run must not write .pushed-sessions"
assert not (data / ".publish-secret-hosta").exists(), "dry-run must not create .publish-secret"

# --- Test 2: real publish (via tick!) + inspect EVERY published file on refs/regatta/records/hosta ---
r_t1 = run_ur(env_a, "tick")
assert r_t1.returncode == 0 and "publish hosta: pushed (root," in r_t1.stdout, (r_t1.returncode, r_t1.stdout, r_t1.stderr)
c1 = qrev(fleet_ref("hosta"))
assert c1 and qparents(c1) == [], f"first tick push must be root commit: {c1} parents={qparents(c1)}"

# Verify host secret stayed outside <data>/<host>/, mode 0600, and was NOT published on ref
sec_p = data / ".publish-secret-hosta"
assert sec_p.is_file() and (stat.S_IMODE(sec_p.stat().st_mode) == 0o600), sec_p.stat().st_mode
assert not list((data / "hosta").glob(".publish-secret*")), "secret must live outside <data>/<host>/"
assert qshow(fleet_ref("hosta"), ".publish-secret-hosta") is None

# Check day CSV: no title, no account, repo key project, HMAC session, tainted & confidential rows dropped, 16d file dropped
csv_raw = qshow(fleet_ref("hosta"), f"calls/{DAY_NOW}.csv")
assert csv_raw is not None
assert qshow(fleet_ref("hosta"), f"calls/{DAY_OLD_16}.csv") is None, "16d old CSV must be outside 14d window"
csv_rows = list(csv.DictReader(csv_raw.splitlines()))
assert len(csv_rows) == 3, f"expected 3 open untainted rows (2 from sess1, 1 from sess2), got {csv_rows}"
assert "title" not in csv_rows[0] and "account" not in csv_rows[0], csv_rows[0].keys()
assert "Private session title" not in csv_raw and "acct-work" not in csv_raw and "sess-open-1111" not in csv_raw
assert "sess-taint-7777" not in csv_raw and "sess-indash-4444" not in csv_raw and "asktaint" not in csv_raw and "qz-sealed" not in csv_raw
assert all(r["project"] == "harbor" for r in csv_rows), csv_rows
assert csv_rows[0]["session"].startswith("s:") and csv_rows[0]["session"] == csv_rows[1]["session"], csv_rows
assert csv_rows[0]["session"] != csv_rows[2]["session"], "distinct sessions must hash apart"

# Check review-gate.jsonl: 8d window dropped 10d row, confidential row dropped, judge path & skipped prose stripped
rg_rows = [json.loads(l) for l in qshow(fleet_ref("hosta"), "review-gate.jsonl").splitlines()]
assert len(rg_rows) == 1 and rg_rows[0]["branch"] == "claude/hosta/feat-a", rg_rows
assert "why" not in rg_rows[0] and "unknown_extra_key" not in rg_rows[0] and "repo" not in rg_rows[0]
assert "judge" not in rg_rows[0] and rg_rows[0].get("judge_path") is True, rg_rows[0]
assert rg_rows[0].get("skipped") is True and "owner free text" not in json.dumps(rg_rows[0]), rg_rows[0]
assert rg_rows[0]["project"] == "harbor"
assert set(rg_rows[0]["items"][0]) <= {"id", "severity", "sources", "wrong", "sent", "claim_hash"}, rg_rows[0]["items"][0]
assert "file" not in rg_rows[0]["items"][0] and "claim" not in rg_rows[0]["items"][0]
assert "a" not in rg_rows[0]["pairs"][0] and "jev_error" not in rg_rows[0]["pairs"][0]

# Check build-review.jsonl: 8d window dropped 10d row, asks-tainted dropped, judge path stripped, continued_by UUID hashed & rule kept
br_rows = [json.loads(l) for l in qshow(fleet_ref("hosta"), "build-review.jsonl").splitlines()]
assert [r["branch"] for r in br_rows] == ["claude/hosta/feat-a", "claude/hosta/feat-b",
                                        "claude/hosta/fresh-event", "claude/hosta/fresh-round"], br_rows
for bad in ("session", "worktree", "repo", "why", "extra_unknown"):
    assert bad not in br_rows[0], (bad, br_rows[0])
assert br_rows[0]["continued_by"].startswith("s:") and "11111111" not in br_rows[0]["continued_by"], br_rows[0]
assert br_rows[1]["continued_by"] == "rule", br_rows[1]
rnd = br_rows[0]["rounds"][0]
for bad in ("findings", "note", "why", "mystery", "judge"):
    assert bad not in rnd, (bad, rnd)
assert rnd.get("judge_path") is True and rnd["classes"] == {"A": 1}

# Check limit-changes.jsonl: login word dropped, wildcard kept, login-grant old/new dropped, verb kept
lc_rows = [json.loads(l) for l in qshow(fleet_ref("hosta"), "limit-changes.jsonl").splitlines()]
assert len(lc_rows) == 3 and all(r.get("verb") == "set" for r in lc_rows), lc_rows
assert "word" not in lc_rows[0] and lc_rows[1].get("word") == "*", lc_rows
assert "old" not in lc_rows[2] and "new" not in lc_rows[2], lc_rows[2]
assert "acct-login-alpha" not in json.dumps(lc_rows) and "acct-login-beta" not in json.dumps(lc_rows)

# Check EVERY place-less class: clean row with no place kept, confidential word row dropped, free text & unknown keys dropped
ops_rows = [json.loads(l) for l in qshow(fleet_ref("hosta"), "ops.jsonl").splitlines()]
assert len(ops_rows) == 1 and "why" not in ops_rows[0] and "unknown_k" not in ops_rows[0], ops_rows
assert "acct-priv-login" not in json.dumps(ops_rows[0]) and ops_rows[0]["weeks"] == [{"weekly": 42, "five_hour": 10}]
assert ops_rows[0]["budget"] == [{"state": "ok", "used": 100}], ops_rows[0]
assert "acct-login-alpha" not in json.dumps(ops_rows[0]), ops_rows[0]

gate_rows = [json.loads(l) for l in qshow(fleet_ref("hosta"), "gate.jsonl").splitlines()]
assert len(gate_rows) == 1 and gate_rows[0]["site"] == "keel.check", gate_rows
assert "caller" not in gate_rows[0], gate_rows[0]
for bad in ("error", "approved", "table", "extra_k"):
    assert bad not in gate_rows[0], (bad, gate_rows[0])

runs_rows = [json.loads(l) for l in qshow(fleet_ref("hosta"), "plumb/asks/runs.jsonl").splitlines()]
assert len(runs_rows) == 1 and runs_rows[0]["prompts"] == 12, runs_rows
for bad in ("gate_error", "match_note", "unknown_x"):
    assert bad not in runs_rows[0], (bad, runs_rows[0])

probe_rows = [json.loads(l) for l in qshow(fleet_ref("hosta"), "aurora/evolve/probes.jsonl").splitlines()]
assert len(probe_rows) == 1 and "not_probed" not in probe_rows[0] and "unknown_p" not in probe_rows[0], probe_rows
assert probe_rows[0]["journey"] == [{"stage": "render", "ok": True}]
assert probe_rows[0]["docs"] == [{"stages": [{"stage": "parse", "ok": True}]}], probe_rows[0]["docs"]

cov_rows = [json.loads(l) for l in qshow(fleet_ref("hosta"), "aurora/evolve/coverage.jsonl").splitlines()]
assert len(cov_rows) == 1 and "extra_cov" not in cov_rows[0], cov_rows
assert [s["scope"] for s in cov_rows[0]["scopes"]] == ["open-sc"]
assert "unobserved" not in cov_rows[0]["surface"]
assert "why" not in cov_rows[0]["scopes"][0]["cells"][0]
assert "why" not in cov_rows[0]["scopes"][0]["manifest"] and "pass_session" not in cov_rows[0]["scopes"][0]["manifest"]

fence_rows = [json.loads(l) for l in qshow(fleet_ref("hosta"), "fence.log").splitlines()]
assert len(fence_rows) == 3, f"expected 3 clean fence rows (out `-`, in `-`, in `harbor`; JSONL `system` dropped), got {fence_rows}"
assert {(r["guard"], r["verdict"], r["repo"]) for r in fence_rows} == {("Bash", "out", ""), ("Bash", "in", ""), ("Read", "in", "harbor")}
assert all(set(r) == {"time", "guard", "verdict", "repo"} for r in fence_rows)

ci_obj = json.loads(qshow(fleet_ref("hosta"), "ci-usage.json"))
assert "why" not in ci_obj and "unknown_ci" not in ci_obj and ci_obj["accounts"] == [
    {"state": "ok", "month_used": 120, "week_used": 30, "net_amount": 0, "unit": "minutes"}], ci_obj
assert "acct-login-alpha" not in json.dumps(ci_obj), ci_obj

th_obj = json.loads(qshow(fleet_ref("hosta"), "plumb/asks/themes.json"))
assert list(th_obj) == ["queue-stalls", "relative-file", "scalar-shipping"], th_obj
assert "sig" not in th_obj["queue-stalls"] and "sessions" not in th_obj["queue-stalls"] and "extra_th" not in th_obj["queue-stalls"]
assert th_obj["queue-stalls"]["first"] == {"date": DAY_NOW}
assert th_obj["queue-stalls"]["shipped"] == {"on": DAY_NOW, "ref": "PR 7"}, th_obj["queue-stalls"]
assert th_obj["relative-file"]["shipped"] == {"on": DAY_NOW}, th_obj["relative-file"]
assert "shipped" not in th_obj["scalar-shipping"], th_obj["scalar-shipping"]

# Check repo-placed new classes (classify w/ nested labels & list held, amends, bound_of)
ov_rows = [json.loads(l) for l in qshow(fleet_ref("hosta"), "ops-verdicts.jsonl").splitlines()]
assert len(ov_rows) == 3, ov_rows
assert ov_rows[0]["repo"] == "harbor" and "why" not in ov_rows[0] and "misses" not in ov_rows[0]
assert ov_rows[0]["labels"] == {"importance": "high", "urgency": "soon", "cost": "small", "clarity": "clear"}, ov_rows[0]
assert ov_rows[0]["held"] == ["money"] and ov_rows[0]["published"] is True, ov_rows[0]
assert ov_rows[0]["caps"] == {"week_share": "ok", "place": "refused"}
assert ov_rows[1]["amends"] == NOW_TS - 60 and ov_rows[1]["pr"] == 42, ov_rows[1]
assert ov_rows[2]["event"] == "bound" and ov_rows[2]["bound_of"] == "harbor" and ov_rows[2]["held"] == 2 and ov_rows[2]["live"] == 5, ov_rows[2]

in_rows = [json.loads(l) for l in qshow(fleet_ref("hosta"), "intake.jsonl").splitlines()]
assert len(in_rows) == 1 and in_rows[0]["repo"] == "harbor" and "close_reason" not in in_rows[0] and "url" not in in_rows[0]

ist_obj = json.loads(qshow(fleet_ref("hosta"), "intake-state.json"))
assert list(ist_obj["repos"]) == ["harbor"] and ist_obj["repos"]["harbor"]["skip"] is True and "fenced" not in ist_obj

ask_rows = [json.loads(l) for l in qshow(fleet_ref("hosta"), "plumb/asks/asks.jsonl").splitlines()]
assert len(ask_rows) == 1 and ask_rows[0]["id"] == "ask1" and "sig" not in ask_rows[0] and "extra_a" not in ask_rows[0], ask_rows
assert ask_rows[0]["session"].startswith("s:") and ask_rows[0]["session"] != "sess-ope"

ovr_rows = [json.loads(l) for l in qshow(fleet_ref("hosta"), "plumb/asks/overrules.jsonl").splitlines()]
assert len(ovr_rows) == 1 and ovr_rows[0]["id"] == "ov1" and "question" not in ovr_rows[0]
assert ovr_rows[0]["session"].startswith("s:") and ovr_rows[0]["session"] == ask_rows[0]["session"]

# Global invariant: NO confidential word anywhere on the ref!
for rel in (f"calls/{DAY_NOW}.csv", "review-gate.jsonl", "build-review.jsonl", "ops.jsonl", "gate.jsonl",
            "fence.log", "ci-usage.json", "ops-verdicts.jsonl", "intake.jsonl", "intake-state.json",
            "aurora/evolve/probes.jsonl", "aurora/evolve/coverage.jsonl",
            "plumb/asks/asks.jsonl", "plumb/asks/themes.json", "plumb/asks/runs.jsonl", "plumb/asks/overrules.jsonl"):
    txt = qshow(fleet_ref("hosta"), rel) or ""
    assert "qz-sealed" not in txt and "qz-secret-scope" not in txt, f"confidential leak in {rel}: {txt[:200]}"

# --- Test 3: Two ticks inside 6 hours -> second tick skips publish; 7h later same UTC day -> child commit; next day -> new root ---
env_a_2h = dict(env_a, USAGE_NOW="2026-12-27T12:00:00+00:00")
with (log / "ops.jsonl").open("a") as fh:
    fh.write(json.dumps({"as_of": NOW_TS + 7200, "host": "hosta", "registry": "ok"}) + "\n")
r_t2 = run_ur(env_a_2h, "tick")
assert r_t2.returncode == 0 and "publish hosta:" not in r_t2.stdout, r_t2.stdout
assert qrev(fleet_ref("hosta")) == c1, "tick inside 6h must not push"

env_a_7h = dict(env_a, USAGE_NOW="2026-12-27T17:00:00+00:00")
r_t3 = run_ur(env_a_7h, "tick")
assert r_t3.returncode == 0 and "publish hosta: pushed (child," in r_t3.stdout, (r_t3.returncode, r_t3.stdout, r_t3.stderr)
c2 = qrev(fleet_ref("hosta"))
assert c2 != c1 and qparents(c2) == [c1], f"same-day later push must sit on day's root: {c2} parents={qparents(c2)}"

env_a_next = dict(env_a, USAGE_NOW="2026-12-28T02:00:00+00:00")
r_t4 = run_ur(env_a_next, "tick")
assert r_t4.returncode == 0 and "publish hosta: pushed (root," in r_t4.stdout, (r_t4.returncode, r_t4.stdout, r_t4.stderr)
c3 = qrev(fleet_ref("hosta"))
assert c3 != c2 and qparents(c3) == [], f"next UTC day first push must be a new root: {c3} parents={qparents(c3)}"

# --- Test 4: Node export (`export` + `publish --export`) with taint, bare_glob, bound_of, JSONL fence.log, and retained CSV taint ---
hroot_n, cfg_n, log_n, data_n, wk_n, env_n = make_host_env("nodeb", NOW_ISO)
write_csv(data_n / "nodeb" / "calls" / f"{DAY_NOW}.csv", [
    {"day": DAY_NOW, "host": "nodeb", "source": "cc", "session": "node-open-1", "title": "Node open title",
     "project": "harbor", "model": "claude-opus-5", "calls": "1", "cost": "0.5000", "account": "acct-node"},
    {"day": DAY_NOW, "host": "nodeb", "source": "cc", "session": "node-taint-2", "title": "Should be tainted by fence.log out",
     "project": "harbor", "model": "claude-opus-5", "calls": "1", "cost": "0.5000", "account": "acct-node"},
    {"day": DAY_NOW, "host": "nodeb", "source": "cc", "session": "node-indash-3", "title": "Should be tainted by fence.log in dash",
     "project": "harbor", "model": "claude-opus-5", "calls": "1", "cost": "0.5000", "account": "acct-node"},
    {"day": DAY_NOW, "host": "nodeb", "source": "cc", "session": "askexp01-1111-2222-3333-444444444444", "title": "Tainted by 8-char asks",
     "project": "harbor", "model": "claude-opus-5", "calls": "1", "cost": "0.5000", "account": "acct-node"},
])
(log_n / "ops.jsonl").write_text(json.dumps({"as_of": NOW_TS - 30, "host": "nodeb", "registry": "ok", "why": {"x": "drop"}}) + "\n")
(log_n / "fence.log").write_text("\n".join([
    f"2026-12-27T09:00:00+0000\tqz-secret-scope\tBash\t-\tnode-taint-2\tout",
    f"2026-12-27T09:01:00+0000\tqz-secret-scope\tBash\t-\tnode-indash-3\tin",
    json.dumps({"time": "2026-12-27T09:02:00+0000", "guard": "Read", "verdict": "in", "repo": "system"}),
]) + "\n")
(log_n / "gate.jsonl").write_text("\n".join(json.dumps(r) for r in [
    {"ts": NOW_ISO, "host": "nodeb", "site": "keel.check", "source": "sec-bare", "status": "ok"},
    {"ts": NOW_ISO, "host": "nodeb", "site": "keel.check", "source": "harbor", "status": "ok", "caller": "bench/redaction/run.py"},
]) + "\n")
(log_n / "ops-verdicts.jsonl").write_text("\n".join(json.dumps(r) for r in [
    {"ts": NOW_TS - 40, "event": "bound", "bound_of": "harbor", "live": 3, "bound": 20, "held": 1},
    {"ts": NOW_TS - 35, "repo": "sec-bare", "kind": "bug"},
]) + "\n")
(log_n / "intake-state.json").write_text(json.dumps({
    "repos": {"harbor": {"since": NOW_ISO}, "sec-bare": {"since": NOW_ISO}},
}))
asks_n = log_n / "plumb" / "asks"
asks_n.mkdir(parents=True, exist_ok=True)
(asks_n / "asks.jsonl").write_text("\n".join(json.dumps(r) for r in [
    {"id": "na1", "date": DAY_NOW, "ts": NOW_ISO, "project": "harbor", "session": "node-ope", "target": "system"},
    {"id": "na-conf", "date": DAY_NOW, "ts": NOW_ISO, "project": "qz-sealed", "session": "askexp01", "target": "system"},
    {"id": "na-no-csv", "date": DAY_NOW, "ts": NOW_ISO, "project": "qz-sealed", "session": "12345678", "target": "system"},
]) + "\n")

# No calls CSV names this UUID: asks alone must fence runs, launching sessions and dispatch blocks.
node_ask_sid = "12345678-1111-2222-3333-444444444444"
run_dir = wk_n / "run-seed-runs"
run_dir.mkdir()
for fname, sid, manager in (("held", node_ask_sid, "node-open-1"),
                            ("metadata", "node-open-1", node_ask_sid),
                            ("control", "node-taint-open", "node-taint-open")):
    (run_dir / (fname + ".json")).write_text(json.dumps({
        "session": sid, "repo": str(PROJ / "harbor"), "manager": manager,
        "why": {"kind": "task", "by": "skipper", "session": manager},
    }))
(data_n / "build-review.jsonl").write_text(json.dumps({
    "session": node_ask_sid, "repo": "harbor", "at": NOW_ISO,
}) + "\n")
for topic, sid in (("held", node_ask_sid), ("control", "99999999-1111-2222-3333-444444444444")):
    (wk_n / f"{DAY_NOW}-dispatch-{topic}.log").write_text(
        f"== Sun Dec 27 10:00:00 UTC 2026 dispatch claude/n/{topic} (claude-opus-5 high) in {PROJ / 'harbor'}\n"
        f"== started: claude/n/{topic}, session {sid}\n")

r_exp = run_ur(env_n, "export")
assert r_exp.returncode == 0, (r_exp.returncode, r_exp.stdout, r_exp.stderr)
exp_csv = list(csv.DictReader((data_n / "export" / "nodeb" / "calls" / f"{DAY_NOW}.csv").read_text().splitlines()))
assert [r["session"] for r in exp_csv] == ["node-open-1"], f"taint must drop fence out/in-dash/8-char-asks from export CSV: {exp_csv}"
assert (data_n / "export" / "nodeb" / "ops.jsonl").is_file() and (data_n / "export" / "nodeb" / "fence.log").is_file()
exp_fence = [json.loads(l) for l in (data_n / "export" / "nodeb" / "fence.log").read_text().splitlines()]
assert len(exp_fence) == 2 and all(r["repo"] != "system" for r in exp_fence), exp_fence
exp_gate = [json.loads(l) for l in (data_n / "export" / "nodeb" / "gate.jsonl").read_text().splitlines()]
assert [r["source"] for r in exp_gate] == ["harbor"], f"bare_glob must drop sec-bare on export: {exp_gate}"
assert "caller" not in exp_gate[0], exp_gate
exp_ov = [json.loads(l) for l in (data_n / "export" / "nodeb" / "ops-verdicts.jsonl").read_text().splitlines()]
assert len(exp_ov) == 1 and exp_ov[0].get("bound_of") == "harbor", exp_ov
exp_ist = json.loads((data_n / "export" / "nodeb" / "intake-state.json").read_text())
assert list(exp_ist["repos"]) == ["harbor"], exp_ist
exp_asks = [json.loads(l) for l in (data_n / "export" / "nodeb" / "plumb/asks/asks.jsonl").read_text().splitlines()]
assert [r["id"] for r in exp_asks] == ["na1"], f"target=system on open asks.jsonl must not false-fencing: {exp_asks}"
export_n = data_n / "export" / "nodeb"
assert not (export_n / "runs/held.json").exists(), "asks prefix must fence a run without a CSV row"
assert not (export_n / "build-review.jsonl").exists(), "asks prefix must fence a loop without a CSV row"
meta = json.loads((export_n / "runs/metadata.json").read_text())
assert meta["manager"] == "skipper" and "session" not in meta["why"], meta
control = json.loads((export_n / "runs/control.json").read_text())
assert control["manager"] == control["why"]["session"] == "node-taint-open", control
assert not (export_n / f"dispatch/{DAY_NOW}-dispatch-held.log").exists()
assert "99999999-1111-2222-3333-444444444444" in (export_n / f"dispatch/{DAY_NOW}-dispatch-control.log").read_text()
assert all(node_ask_sid not in p.read_text() for p in export_n.rglob("*") if p.is_file())

# The retained export must keep fencing after asks and the session's own day CSV are gone.
(asks_n / "asks.jsonl").write_text(json.dumps({
    "id": "na1", "date": DAY_NOW, "ts": NOW_ISO, "project": "harbor", "session": "node-ope", "target": "system",
}) + "\n")
write_csv(data_n / "nodeb" / "calls" / f"{DAY_NOW}.csv", [exp_csv[0]])
r_again = run_ur(env_n, "export")
assert r_again.returncode == 0, (r_again.stdout, r_again.stderr)
assert all(node_ask_sid not in p.read_text() for p in export_n.rglob("*") if p.is_file())

# Real producer prefixes must join full CSV ids on both publication roads. No `export` precedes these calls.
for host, road in (("prefix-push", ()), ("prefix-export", ("--export",))):
    _, _, prefix_log, prefix_data, _, prefix_env = make_host_env(host, NOW_ISO)
    ids = [digit * 8 + "-1111-2222-3333-444444444444" for digit in ("1", "2", "3", "4")]
    prefix_asks = prefix_log / "plumb/asks"
    prefix_asks.mkdir(parents=True)
    Path(prefix_env["USAGE_LIMIT_LOG"]).write_text("\n".join(json.dumps({
        "at": at, "host": host, "key": "lighthouse/week-soft-max", "verb": "set", "word": "acct-login-alpha",
        "old": "80", "new": value, "why": "private dial reason", **extra,
    }) for at, value, extra in ((NOW_ISO, "90", {}), (DAY_OLD_16 + "T10:00:00+00:00", "70", {}),
                                (NOW_ISO, "99", {"project": "qz-sealed"}))) + "\n")
    write_csv(prefix_data / host / "calls" / f"{DAY_NOW}.csv", [
        dict(exp_csv[0], host=host, session=sid, project="qz-sealed" if i == 1 else "harbor")
        for i, sid in enumerate(ids)
    ])
    overrules = [{"id": ident, "date": DAY_NOW, "project": proj, "session": sid[:8], "kind": "overruled"}
                 for ident, proj, sid in (("open", "harbor", ids[0]), ("csv-held", "harbor", ids[1]),
                                          ("row-held", "qz-sealed", ids[2]))]
    overrule_file = prefix_asks / "overrules.jsonl"
    overrule_file.write_text("\n".join(json.dumps(r) for r in overrules) + "\n")
    ask_file = prefix_asks / "asks.jsonl"
    ask_file.write_text(json.dumps({"date": DAY_NOW, "project": "qz-sealed", "session": ids[3][:8]}) + "\n")
    (prefix_data / "build-review.jsonl").write_text("\n".join(json.dumps({
        "session": sid, "repo": "harbor", "at": NOW_ISO,
    }) for sid in ids[2:]) + "\n")
    if road:
        dry = run_ur(prefix_env, "publish", *road, "--dry-run")
        assert dry.returncode == 0, (dry.stdout, dry.stderr)
        assert not (prefix_data / "export").exists(), "export dry-run must not create lock or taint files"
        assert not (prefix_data / host / ".published").exists()
    ref = fleet_ref(host)
    for retained in (False, True):
        if retained:
            ask_file.unlink()
            overrule_file.write_text("\n".join(json.dumps(r) for r in overrules[:2]) + "\n")
        pub = run_ur(prefix_env, "publish", *road)
        assert pub.returncode == 0, (host, retained, pub.stdout, pub.stderr)
        published = list(csv.DictReader(qshow(ref, f"calls/{DAY_NOW}.csv").splitlines()))
        expected = hash_session(load_or_create_secret(prefix_data / (".publish-secret-" + host)), ids[0])
        assert [r["session"] for r in published] == [expected], (host, retained, published)
        published_ov = [json.loads(l) for l in qshow(ref, "plumb/asks/overrules.jsonl").splitlines()]
        assert [r["id"] for r in published_ov] == ["open"], (host, retained, published_ov)
        assert qshow(ref, "build-review.jsonl") is None, (host, retained)
        dials = [json.loads(l) for l in qshow(ref, "limit-changes.jsonl").splitlines()]
        assert len(dials) == 1 and dials[0]["new"] == "90" and dials[0]["verb"] == "set", (host, retained, dials)
        assert "word" not in dials[0] and "why" not in dials[0], dials
        if road:
            held = json.loads((prefix_data / "export" / ("." + host + ".hot")).read_text())
            assert all(s[:8] in held for s in ids[2:]), held

# A malformed persisted key refuses the actual publication without replacing its ref or bytes.
key_path.write_text("")
schema_ref = fleet_ref("schema-open")
schema_tip = qrev(schema_ref)
bad_key_pub = run_ur(dict(schema_env, CLAUDE_REPOS_JSON=str(schema_reg), USAGE_PUBLISH_SECRET=str(key_path)), "publish")
assert bad_key_pub.returncode != 0 and "REFUSED" in bad_key_pub.stdout, (bad_key_pub.stdout, bad_key_pub.stderr)
assert qrev(schema_ref) == schema_tip and key_path.read_bytes() == b""

# Upgrade pre-prefix state with an open CSV row whose full-session digest was retained as tainted.
for family in ("hot", "csv_hot"):
    host = "upgrade-" + family.replace("_", "-")
    _, _, up_log, up_data, _, up_env = make_host_env(host, NOW_ISO)
    up_src = up_data / host
    sid = "87654321-1111-2222-3333-444444444444"
    sid_key = "h:" + hashlib.sha256(sid.encode()).hexdigest()[:24]
    pfx_key = "h:" + hashlib.sha256(sid[:8].encode()).hexdigest()[:24]
    state = up_src / ".pushed-sessions"
    state.write_text(json.dumps({"hot": [], "csv_hot": [], family: [sid_key]}))
    day_file = up_src / "calls" / f"{DAY_NOW}.csv"
    write_csv(day_file, [dict(exp_csv[0], host=host, session=s) for s in (sid, "upgrade-open")])
    up_asks = up_log / "plumb/asks/asks.jsonl"
    up_asks.parent.mkdir(parents=True)
    up_asks.write_text("\n".join(json.dumps({
        "id": ident, "date": DAY_NOW, "project": "harbor", "session": s,
    }) for ident, s in (("held", sid[:8]), ("open", "upgrade-"))) + "\n")
    for aged in (False, True):
        if aged:
            day_file.unlink()
        upgraded = run_ur(up_env, "publish")
        assert upgraded.returncode == 0, (family, aged, upgraded.stdout, upgraded.stderr)
        saved = json.loads(state.read_text())
        assert pfx_key in saved[family + "_pfx"] and pfx_key not in saved["known_pfx"], saved
        kept = [json.loads(l) for l in qshow(fleet_ref(host), "plumb/asks/asks.jsonl").splitlines()]
        assert [r["id"] for r in kept] == ["open"], (family, aged, kept)

# --- Test 4b: Retained .pushed-sessions taint fences asks.jsonl even after day CSVs age out ---
for f in (data / "hosta" / "calls").glob("*.csv"):
    f.unlink()
r_ret = run_ur(env_a_next, "publish")
assert r_ret.returncode == 0, (r_ret.returncode, r_ret.stdout, r_ret.stderr)
ret_asks = [json.loads(l) for l in qshow(fleet_ref("hosta"), "plumb/asks/asks.jsonl").splitlines()]
assert [r["id"] for r in ret_asks] == ["ask1"], f"retained taint must still fence ask-taint and keep ask1: {ret_asks}"

# --- Test 4c: wharf-runs/queue-repo = off skips tick publish cleanly ---
(cfg_n / "wharf-runs" / "queue-repo").write_text("off\n")
r_off = run_ur(env_n, "tick")
assert r_off.returncode == 0 and "publish nodeb:" not in r_off.stdout, (r_off.returncode, r_off.stdout, r_off.stderr)
(cfg_n / "wharf-runs" / "queue-repo").write_text(str(QUEUE_REPO) + "\n")

# --- Test 4d: usage-report pull never copies a peer's .publish-secret ---
if shutil.which("rsync"):
    peer_src = WORK / "peer-pull-src" / "peerhost"
    (peer_src / "calls").mkdir(parents=True, exist_ok=True)
    write_csv(peer_src / "calls" / f"{DAY_NOW}.csv", [
        {"day": DAY_NOW, "host": "peerhost", "source": "cc", "session": "peer-open-1", "title": "Peer open",
         "project": "harbor", "model": "claude-opus-5", "calls": "1", "cost": "0.1000"},
    ])
    (peer_src / ".publish-secret-peerhost").write_text("deadbeef" * 8 + "\n")
    pull_cfg = WORK / "pull-secret-cfg.json"
    pull_cfg.write_text(json.dumps({"hosts": {"nodeb": {"pull": [str(peer_src) + "/"]}}}))
    r_pull = run_ur(dict(env_n, USAGE_CONFIG=str(pull_cfg)), "pull")
    assert r_pull.returncode == 0, (r_pull.returncode, r_pull.stdout, r_pull.stderr)
    assert (data_n / "peerhost" / "calls" / f"{DAY_NOW}.csv").is_file()
    assert not (data_n / "peerhost" / ".publish-secret-peerhost").exists(), "pull must exclude .publish-secret"

# --- Test 5: Two hosts publishing at once (hosta + nodeb via --export) ---
with ThreadPoolExecutor(max_workers=2) as pool:
    f1 = pool.submit(run_ur, env_a_next, "publish")
    f2 = pool.submit(run_ur, env_n, "publish", "--export")
    r1, r2 = f1.result(), f2.result()
assert r1.returncode == 0 and r2.returncode == 0, ((r1.returncode, r1.stdout, r1.stderr), (r2.returncode, r2.stdout, r2.stderr))
n_csv = list(csv.DictReader(qshow(fleet_ref("nodeb"), f"calls/{DAY_NOW}.csv").splitlines()))
assert len(n_csv) == 1 and "title" not in n_csv[0] and "account" not in n_csv[0] and n_csv[0]["session"].startswith("s:")
assert qshow(fleet_ref("nodeb"), "ops.jsonl") is not None
assert qshow(fleet_ref("hosta"), "ops.jsonl") is not None

# --- Test 6: Torn registry fails closed (nothing pushed) ---
bad_reg = WORK / "torn-repos.json"
bad_reg.write_text("{not valid json")
r_torn = run_ur(dict(env_n, CLAUDE_REPOS_JSON=str(bad_reg)), "publish", "--export")
assert r_torn.returncode != 0 and "REFUSED" in r_torn.stdout, (r_torn.returncode, r_torn.stdout)

# Fleet copies never borrow SSH's exception for confidential words inside the publishing host's name.
private_host = "qz-secret-scope-node"
_, _, private_log, private_data, _, private_env = make_host_env(private_host, NOW_ISO)
write_csv(private_data / private_host / "calls" / f"{DAY_NOW}.csv", [
    dict(exp_csv[0], host=private_host, session="nested-open", project="harbor/private-design/rollout"),
    dict(exp_csv[0], host=private_host, session="host-in-model", model=private_host),
    dict(exp_csv[0], host=private_host, session="unregistered", project="unlisted/private-design"),
])
(private_log / "ops.jsonl").write_text("\n".join(json.dumps({
    "as_of": NOW_TS, "host": private_host, "registry": state,
}) for state in ("ok", private_host)) + "\n")
(private_log / "ci-usage.json").write_text(json.dumps({"as_of": NOW_ISO, "host": private_host, "accounts": {}}))
(private_log / "gate.jsonl").write_text("\n".join(json.dumps({
    "ts": NOW_ISO, "host": private_host, "source": "harbor", "site": "keel.check", "status": status,
}) for status in ("ok", private_host)) + "\n")
(private_log / "intake.jsonl").write_text("\n".join(json.dumps({
    "seen": NOW_TS, "repo": "harbor", "kind": "bug" if label == "BUG" else "other", "label": label, "number": i,
}) for i, label in enumerate(("docs/customer-notes.md", "BUG", "bespoke-note"), 1)) + "\n")
state_reg = json.loads(REPOS_JSON.read_text())
for key in ("harbor/tools", "harbor/state", "harbor/inactive"):
    state_reg["repos"][key] = {"github": "org-open/" + key.rsplit("/", 1)[-1]}
state_reg_path = WORK / "intake-state-registry.json"
state_reg_path.write_text(json.dumps(state_reg))
private_env["CLAUDE_REPOS_JSON"] = str(state_reg_path)
state_src = private_log / "intake-state.json"
state_src.write_text(json.dumps({"repos": {
    "harbor": {"since": "2026-01-01T00:00:00Z", "reconciled": 1767225600},
    "harbor/tools": {"since": NOW_ISO, "reconciled": 1767225600},
    "harbor/state": {"since": "2026-01-01T00:00:00Z", "reconciled": NOW_TS},
    "harbor/inactive": {"since": "not-a-date", "reconciled": 1767225600},
}}))
state_original = state_src.read_bytes()
ssh_export = run_ur(private_env, "export")
assert ssh_export.returncode == 0, (ssh_export.stdout, ssh_export.stderr)
ssh_rows = list(csv.DictReader((private_data / "export" / private_host / "calls" / f"{DAY_NOW}.csv").read_text().splitlines()))
assert any(r["host"] == private_host for r in ssh_rows), ssh_rows
neutral_ref = fleet_ref(private_host)
neutral_host = neutral_ref.rsplit("/", 1)[-1]
for road in ((), ("--export",)):
    pub = run_ur(dict(private_env, DISPATCH_HOST="other-host"), "publish", *road)
    assert pub.returncode == 0, (road, pub.stdout, pub.stderr)
    fleet_csv = list(csv.DictReader(qshow(neutral_ref, f"calls/{DAY_NOW}.csv").splitlines()))
    assert len(fleet_csv) == 1 and fleet_csv[0]["host"] == neutral_host and fleet_csv[0]["project"] == "harbor", fleet_csv
    fleet_ops = [json.loads(l) for l in qshow(neutral_ref, "ops.jsonl").splitlines()]
    assert len(fleet_ops) == 1 and fleet_ops[0]["host"] == neutral_host, fleet_ops
    assert json.loads(qshow(neutral_ref, "ci-usage.json"))["host"] == neutral_host
    fleet_gate = [json.loads(l) for l in qshow(neutral_ref, "gate.jsonl").splitlines()]
    assert len(fleet_gate) == 1 and fleet_gate[0]["host"] == neutral_host and fleet_gate[0]["status"] == "ok", (road, fleet_gate)
    fleet_intake = [json.loads(l) for l in qshow(neutral_ref, "intake.jsonl").splitlines()]
    assert [r["number"] for r in fleet_intake] == [1, 2, 3], (road, fleet_intake)
    assert "label" not in fleet_intake[0] and fleet_intake[1]["label"] == "bug" and "label" not in fleet_intake[2], (road, fleet_intake)
    fleet_state = json.loads(qshow(neutral_ref, "intake-state.json"))["repos"]
    assert set(fleet_state) == {"harbor/tools", "harbor/state"}, (road, fleet_state)
    assert state_src.read_bytes() == state_original, "publication must not expire the source state"
refs = subprocess.check_output(["git", "--git-dir=" + str(QUEUE_REPO), "for-each-ref", "--format=%(refname)", "refs/regatta/records"], text=True)
assert private_host not in refs and neutral_ref in refs, refs
commit_msg = subprocess.check_output(["git", "--git-dir=" + str(QUEUE_REPO), "show", "-s", "--format=%B", neutral_ref], text=True)
assert private_host not in commit_msg and neutral_host in commit_msg, commit_msg
for rel in (f"calls/{DAY_NOW}.csv", "ops.jsonl", "ci-usage.json"):
    assert private_host not in qshow(neutral_ref, rel), rel

# The longest registered key wins over a parent repository; unresolved projects leave no CSV row.
nested_reg = json.loads(REPOS_JSON.read_text())
nested_reg["repos"]["harbor/tools"] = {"github": "org-open/tools"}
nested_path = WORK / "nested-registry.json"
nested_path.write_text(json.dumps(nested_reg))
_, _, _, nested_data, _, nested_env = make_host_env("nested-host", NOW_ISO)
write_csv(nested_data / "nested-host" / "calls" / f"{DAY_NOW}.csv", [
    dict(exp_csv[0], host="nested-host", session=str(i), project=project)
    for i, project in enumerate(("harbor/private-design/rollout", "harbor/tools/src/internal",
                                 str(PROJ / "harbor/tools/src/internal"), "harborish/work", "unlisted/work"))
])
nested_pub = run_ur(dict(nested_env, CLAUDE_REPOS_JSON=str(nested_path)), "publish", "--export")
assert nested_pub.returncode == 0, (nested_pub.stdout, nested_pub.stderr)
nested_csv = list(csv.DictReader(qshow(fleet_ref("nested-host"), f"calls/{DAY_NOW}.csv").splitlines()))
assert sorted(r["project"] for r in nested_csv) == ["harbor", "harbor/tools", "harbor/tools"], nested_csv

# --- The landing review's cases, on both publication roads ---
from importlib.machinery import SourceFileLoader

land_reg = json.loads(REPOS_JSON.read_text())
land_reg["repos"].update({"system/qz-priv": {}, "system/qz-open": {}})
(WORK / "land-registry.json").write_text(json.dumps(land_reg))
LAND_HEAD = {"kind": "land", "agent": "claude", "source": "hook"}
for road in ((), ("--export",)):
    lhost = "landx" if road else "landp"
    _, _, llog, ldata, _, lenv = make_host_env(lhost, NOW_ISO)
    lenv["CLAUDE_REPOS_JSON"] = str(WORK / "land-registry.json")
    write_csv(ldata / lhost / "calls" / f"{DAY_NOW}.csv", [
        dict(exp_csv[0], host=lhost, session=sid, project=project)
        for sid, project in (("s-open", "harbor"), ("s-conf", "qz-sealed"), ("s-dial", "harbor"),
                             ("s-retired", "harbor"), ("s-typed", "harbor"))
    ])
    (ldata / lhost / "branch-sessions.jsonl").write_text("".join(json.dumps(dict(
        LAND_HEAD, ts=NOW_ISO, session=sid, repo="harbor", branch="claude/other/" + sid)) + "\n" for sid in ("s-open", "s-conf")))
    Path(lenv["USAGE_LIMIT_LOG"]).write_text("".join(json.dumps(dict(d, ts=NOW_ISO, at=NOW_ISO, verb="set")) + "\n" for d in (
        {"key": "wharf/check-timeout", "repository": "org-open/qz-sealed", "word": "org-open/qz-sealed", "session": "s-dial", "new": "9"},
        {"key": "lighthouse/reef", "host": lhost, "word": lhost, "session": "s-open", "new": "on"},
        {"key": "lighthouse/retired-key", "word": "qz-priv", "session": "s-retired", "new": "9"},
        {"key": "lighthouse/reef", "word": "qz-sealed", "session": "s-typed", "new": "on"},
        {"key": "helm/backlog-grace", "word": "*", "session": "s-open", "new": "9", "why": "one\u2028two\u0085three"},
    )))
    (llog / "ops-verdicts.jsonl").write_text(json.dumps({"ts": NOW_ISO, "event": "unread", "target": "harbor", "pr": 4}) + "\n")
    # a memo's overrule holds its doc's path as `session`: judged by its repo, never as an unknown session, and one of a
    # confidential repo taints no other doc whose path begins alike
    (llog / "plumb/asks").mkdir(parents=True)
    (llog / "plumb/asks/overrules.jsonl").write_text("".join(json.dumps(
        {"id": repo, "date": DAY_NOW, "channel": "memo", "kind": "overruled", "project": repo, "session": repo + "/docs/plan.md"}) + "\n"
        for repo in ("system/qz-priv", "harbor", "system/qz-open")))
    (llog / "aurora/evolve").mkdir(parents=True)
    (llog / "aurora/evolve/probes.jsonl").write_text("".join(json.dumps(
        {"time": NOW_ISO, "docs": [{"stages": stages}]}) + "\n" for stages in (3, [{"stage": "land", "ok": True}])))
    (llog / "gate.jsonl").write_text("".join(json.dumps(
        {"ts": ts, "host": "oldname-wifi", "source": "harbor", "site": site, "status": "ok"}) + "\n"
        for ts, site in ((NOW_ISO, "keel.new"), (DAY_OLD_16, "keel.old"), (10 ** 400, "keel.huge"))))
    lpub = run_ur(lenv, "publish", *road)
    assert lpub.returncode == 0, (road, lpub.stdout, lpub.stderr)
    lref = fleet_ref(lhost)
    lrows = lambda name: [json.loads(l) for l in (qshow(lref, name) or "").splitlines()]
    assert len(list(csv.DictReader(qshow(lref, f"calls/{DAY_NOW}.csv").splitlines()))) == 2, (road, "a dial change taints its session, a typed host word does not")
    lbs = lrows("branch-sessions.jsonl")
    assert [r["branch"] for r in lbs] == ["claude/other/s-open"] and not {"fenced", "branch_id"} & set(lbs[0]), (road, lbs)
    ldial = lrows("limit-changes.jsonl")
    assert [(r["key"], r.get("host"), r["word"]) for r in ldial] == [
        ("lighthouse/reef", lref.rsplit("/", 1)[-1], lref.rsplit("/", 1)[-1]), ("helm/backlog-grace", None, "*")], (road, ldial)
    assert [r["target"] for r in lrows("ops-verdicts.jsonl")] == ["harbor"], road
    assert [r["id"] for r in lrows("plumb/asks/overrules.jsonl")] == ["harbor", "system/qz-open"], (road, lrows("plumb/asks/overrules.jsonl"))
    assert [d["stages"] for r in lrows("aurora/evolve/probes.jsonl") for d in r["docs"]] == [[], [{"stage": "land", "ok": True}]], road
    assert [r["site"] for r in lrows("gate.jsonl")] == ["keel.new", "keel.huge"], (road, lrows("gate.jsonl"))
    assert {r["host"] for r in lrows("gate.jsonl")} == {lref.rsplit("/", 1)[-1]}, "this host's own log, under an earlier kernel name"

# The ssh roads leave out place-less rows past the window unjudged, and keep the dial log's own host.
lexp = run_ur(lenv, "export")
assert lexp.returncode == 0, (lexp.stdout, lexp.stderr)
lout = ldata / "export" / lhost
assert "keel.new" in (lout / "gate.jsonl").read_text() and "keel.old" not in (lout / "gate.jsonl").read_text()
# An exported dial row is the log's own, whole: trim's judge folds the copies of one change by the fields a cut would drop.
lown = [json.loads(l) for l in (lout / "limit-changes.jsonl").read_text().split("\n") if l]
MODULES = Path(UR_BIN).parents[2]
def beside(code, *argv):           # a peer's own code, in a process of its own
    return subprocess.run([sys.executable, "-c", "import sys; from importlib.machinery import SourceFileLoader\n" + code, *map(str, argv)],
                          capture_output=True, text=True, stdin=subprocess.DEVNULL, env=dict(lenv, PYTHONPATH=os.pathsep.join(
                              str(MODULES / d) for d in ("plumb/lib", "regatta/hooks")))).stdout.strip()
if (MODULES / "plumb/lib/judge.py").is_file():      # trim's judge is not in every tree; the SKIP is said below
    for want, logs in (("5", (lenv["USAGE_LIMIT_LOG"], lout / "limit-changes.jsonl")), ("2", (lout / "limit-changes.jsonl",))):
        assert beside("import judge; print(len(judge._read_raw_changes(sys.argv[2:], float(sys.argv[1]))))", NOW_TS, *logs) == want, "each change once"
assert lown == [json.loads(l) for i, l in enumerate(Path(lenv["USAGE_LIMIT_LOG"]).read_text().split("\n")) if i in (1, 4)] and lown[0]["word"] == lhost, lown
assert "s-typed" in (lout / "calls" / f"{DAY_NOW}.csv").read_text()

# A node's publish reads the verdicts its export has just saved: turned over, they hold the rows back.
lines_f = ldata / "export" / f".{lhost}.lines"
lines = json.loads(lines_f.read_text())
assert lines and not any(lines.values()), lines
lines_f.write_text(json.dumps({k: True for k in lines}))
lpub = run_ur(lenv, "publish", "--export")
assert lpub.returncode == 0 and qshow(lref, "branch-sessions.jsonl") is None, (lpub.stdout, lpub.stderr)

# A file that stands and does not read refuses the publish, so the ref keeps its last copy; one no publish sends does not.
def unreadable(path, how):
    """PATH made unreadable as HOW says; returns what puts it back."""
    kept = path.with_name(path.name + "-kept") if os.path.lexists(path) else None
    if how == "mode":
        path.chmod(0)
        return lambda: path.chmod(0o755)
    if kept:
        path.rename(kept)
    if how == "folder":
        path.mkdir()
    elif how == "link":
        path.symlink_to(path.parent / "nowhere")
    else:
        path.write_bytes(kept.read_bytes()[:-4] if how == "cut" else b"day\n\xff\n")

    def back():
        path.rmdir() if how == "folder" else path.unlink()
        if kept:
            kept.rename(path)
    return back


GATE_OK = json.dumps({"ts": NOW_ISO, "source": "harbor", "site": "keel.new", "status": "ok"}) + "\n"
for road, uhost in (((), "unreadp"), (("--export",), "unreadx")):
    _, _, ulog, udata, _, uenv = make_host_env(uhost, NOW_ISO)
    ucalls = udata / uhost / "calls"
    for day in (DAY_NOW, DAY_OLD_10, "2026-12-14", "2026-12-13"):
        write_csv(ucalls / f"{day}.csv", [dict(exp_csv[0], host=uhost, session="s-u", project="harbor", day=day)])
    (ulog / "gate.jsonl").write_text(GATE_OK)
    (ulog / "intake-state.json").write_text(json.dumps({"repos": {"harbor": {"since": NOW_ISO}}}))
    assert run_ur(uenv, "publish", *road).returncode == 0
    ubefore = qrev(fleet_ref(uhost))
    assert qshow(ubefore, "calls/2026-12-14.csv") and qshow(ubefore, "calls/2026-12-13.csv") is None, "the window's first day"
    for name in (f"{DAY_OLD_16}.csv", "2026-12-13.csv", "old.csv"):
        back = unreadable(ucalls / name, "bytes")
        upub = run_ur(uenv, "publish", *road)
        assert upub.returncode == 0 and "do not read" not in upub.stdout, (road, name, upub.stdout, upub.stderr)
        back()
    ubefore = qrev(fleet_ref(uhost))
    for bad, how in ((ucalls / f"{DAY_OLD_10}.csv", "bytes"), (ucalls / "2026-12-14.csv", "bytes"),
                     (ulog / "gate.jsonl", "folder"), (ulog / "gate.jsonl", "link"), (ulog / "intake-state.json", "cut"),
                     (udata / "build-review.jsonl", "link"), (ucalls, "bytes"), (ucalls, "link"), (ucalls, "mode")):
        if how == "mode" and os.geteuid() == 0:
            continue               # root lists any folder
        back = unreadable(bad, how)
        upub = run_ur(uenv, "publish", *road)
        back()
        assert upub.returncode != 0 and "REFUSED" in upub.stdout and bad.name in upub.stdout, (road, bad.name, how, upub.stdout, upub.stderr)
        assert qrev(fleet_ref(uhost)) == ubefore, (road, bad.name, how)

# S7's D1: the same unread file holds nothing back once what is fenced changed, or no copy sent is recorded, so a repo
# made confidential since leaves the ref; a refusal and a tick's error keep what the last copy sent was fenced by.
open_reg = json.loads(REPOS_JSON.read_text())
open_reg["repos"]["lagoon"] = {"github": "org-open/lagoon"}
(WORK / "wide-open.json").write_text(json.dumps(open_reg))
open_reg["scopes"]["qz-secret-scope"]["repos"].append("lagoon")
(WORK / "wide-held.json").write_text(json.dumps(open_reg))
for road, whost in (((), "widenp"), (("--export",), "widenx")):
    _, _, wlog, wdata, _, wenv = make_host_env(whost, NOW_ISO)
    wday, wref, wmark = wdata / whost / "calls" / f"{DAY_NOW}.csv", fleet_ref(whost), wdata / whost / ".published"
    wrows = [dict(exp_csv[0], host=whost, session="s-" + p, project=p) for p in ("harbor", "lagoon")]
    sent_projects = lambda: [r["project"] for r in csv.DictReader((qshow(wref, f"calls/{DAY_NOW}.csv") or "").splitlines())]
    write_csv(wday, wrows)
    (wlog / "gate.jsonl").write_text(GATE_OK)
    wenv["CLAUDE_REPOS_JSON"] = str(WORK / "wide-open.json")
    assert run_ur(wenv, "publish", *road).returncode == 0 and sent_projects() == ["harbor", "lagoon"], road
    back = unreadable(wlog / "gate.jsonl", "folder")
    prints = {k: json.loads(wmark.read_text())[k] for k in ("fence", "taint")}
    wpub = run_ur(wenv, "publish", *road)
    assert wpub.returncode != 0 and prints.items() <= json.loads(wmark.read_text()).items(), (road, wpub.stdout)
    wenv["CLAUDE_REPOS_JSON"] = str(WORK / "wide-held.json")
    wdry = run_ur(wenv, "publish", *road, "--dry-run")
    assert wdry.returncode == 0 and "gate.jsonl" in wdry.stdout and sent_projects() == ["harbor", "lagoon"], (road, wdry.stdout)
    wpub = run_ur(wenv, "publish", *road)
    assert wpub.returncode == 0 and "gate.jsonl" in wpub.stdout and sent_projects() == ["harbor"], (road, wpub.stdout, wpub.stderr)
    assert qshow(wref, "gate.jsonl") is None and json.loads(wmark.read_text())["left_out"] == ["gate.jsonl"], road
    for _ in range(2):             # the fence of the last copy sent stands: refused, and refused again
        wpub = run_ur(wenv, "publish", *road)
        assert wpub.returncode != 0 and "gate.jsonl" in wpub.stdout, (road, wpub.stdout)
    write_csv(wday, wrows + [dict(wrows[0], session="s-new-conf", project="qz-sealed")])   # the session taint alone
    assert run_ur(wenv, "publish", *road).returncode == 0 and run_ur(wenv, "publish", *road).returncode != 0, road
    wmark.unlink()
    assert run_ur(wenv, "publish", *road).returncode == 0, (road, "no copy sent is recorded")
    back()
    wpub = run_ur(wenv, "publish", *road)
    assert wpub.returncode == 0 and qshow(wref, "gate.jsonl") and "left_out" not in json.loads(wmark.read_text()), road

# The unread file may be the one that says a session is confidential, so a publish beside it adds:
# no session the last copy lacked, no dial change that names none and no theme; with no copy recorded, no session.
for road, nhost in (((), "onlyp"), (("--export",), "onlyx")):
    _, _, nlog, ndata, _, nenv = make_host_env(nhost, NOW_ISO)
    nday, nref = ndata / nhost / "calls" / f"{DAY_NOW}.csv", fleet_ref(nhost)
    npub = lambda: run_ur(nenv, "publish", *road)
    branches = lambda name: {r.get("branch") for r in (csv.DictReader((qshow(nref, name) or "").splitlines()) if name.endswith(".csv")
                                                       else map(json.loads, (qshow(nref, name) or "").splitlines()))}

    def seed(*rows):
        write_csv(nday, [dict(exp_csv[0], host=nhost, session=s, project=p, branch="claude/b/" + s) for s, p in rows])
        (ndata / nhost / "branch-sessions.jsonl").write_text("".join(json.dumps(dict(
            LAND_HEAD, ts=NOW_ISO, session=s, repo="harbor", branch="claude/b/" + s)) + "\n" for s, p in rows if p == "harbor"))
        (ndata / "review-gate.jsonl").write_text("".join(json.dumps(
            {"ts": NOW_ISO, "repo": "harbor", "branch": "claude/b/" + s, "run": hashlib.sha256(s.encode()).hexdigest()[:12]}) + "\n" for s, p in rows if p == "harbor"))

    (nlog / "plumb/asks").mkdir(parents=True)
    (nlog / "plumb/asks/themes.json").write_text(json.dumps({"queue-stalls": {"count": 1, "last": {"date": DAY_NOW}}}))
    (nlog / "fence.log").write_text(f"{DAY_NOW}T09:00:00+0000\tqz-secret-scope\tBash\t-\ts-new\tout\n")
    seed(("s-open", "harbor"), ("s-late", "harbor"))
    assert npub().returncode == 0 and qshow(nref, "plumb/asks/themes.json"), road
    back = unreadable(nlog / "fence.log", "folder")
    assert npub().returncode != 0, road
    seed(("s-open", "harbor"), ("s-late", "harbor"), ("s-new", "harbor"), ("s-conf", "qz-sealed"))
    Path(nenv["USAGE_LIMIT_LOG"]).write_text("".join(json.dumps(dict(
        {"ts": NOW_ISO, "verb": "set", "key": "helm/backlog-grace", "word": "*"}, **d)) + "\n" for d in ({"new": "8", "session": "s-new"}, {"new": "9"})))
    left = npub()
    assert left.returncode == 0 and "fence.log" in left.stdout, (road, left.stdout, left.stderr)
    for name in (f"calls/{DAY_NOW}.csv", "branch-sessions.jsonl", "review-gate.jsonl"):
        assert branches(name) == {"claude/b/s-open", "claude/b/s-late"}, (road, name, branches(name))
    assert qparents(qrev(nref)) == [], (road, "a publish that leaves a file out is a root: no parent keeps the rows it took back")
    assert qshow(nref, "limit-changes.jsonl") is None and qshow(nref, "plumb/asks/themes.json") is None, road
    back()
    assert npub().returncode == 0 and branches(f"calls/{DAY_NOW}.csv") == {"claude/b/s-open", "claude/b/s-late"}, (road, "its proof reads")
    assert [json.loads(l)["new"] for l in qshow(nref, "limit-changes.jsonl").splitlines()] == ["9"] and qshow(nref, "plumb/asks/themes.json"), road
    (ndata / nhost / ".published").unlink()
    back = unreadable(nlog / "fence.log", "folder")
    assert npub().returncode == 0 and not branches(f"calls/{DAY_NOW}.csv") and not branches("branch-sessions.jsonl"), road
    back()
    # a snapshot proves nothing of a session: a cut one is left out, and a new open session goes all the same
    assert npub().returncode == 0, road
    (nlog / "ci-usage.json").write_text(json.dumps({"as_of": NOW_ISO, "accounts": {}}))
    back = unreadable(nlog / "ci-usage.json", "cut")
    seed(("s-open", "harbor"), ("s-two", "harbor"), ("s-conf2", "qz-sealed"))
    left = npub()
    assert left.returncode == 0 and "ci-usage.json" in left.stdout and "is added" not in left.stdout, (road, left.stdout, left.stderr)
    assert branches(f"calls/{DAY_NOW}.csv") == {"claude/b/s-open", "claude/b/s-two"} and qshow(nref, "plumb/asks/themes.json"), road
    back()

# On a node that has exported, the exported copy of an unread file stands in; it lacks the row that says a session is
# confidential, so that publish adds no session either, whether or not what is fenced changed.
for form in ("fence", "day", "calls", "rotation"):
    if form == "calls" and os.geteuid() == 0:
        continue                   # root lists any folder
    xhost = "stood" + form
    _, _, xlog, xdata, xwk, xenv = make_host_env(xhost, NOW_ISO)
    xref, xcalls = fleet_ref(xhost), xdata / xhost / "calls"
    xrows = lambda *who: [dict(exp_csv[0], host=xhost, session=s, project=p, branch="claude/b/" + s) for s, p in who]
    xsent = lambda: [r["branch"] for r in csv.DictReader((qshow(xref, f"calls/{DAY_NOW}.csv") or "").splitlines())]
    (xlog / "plumb/asks").mkdir(parents=True)
    (xlog / "fence.log").write_text(f"{DAY_NOW}T08:00:00+0000\tqz-secret-scope\tRead\t{PROJ / 'harbor'}\ts-open\tin\n")
    (xwk / "builder-rotation.jsonl").write_text(json.dumps({"session": "s-open", "repo": "harbor"}) + "\n")
    write_csv(xcalls / "2026-12-26.csv", xrows(("s-open", "harbor")))
    write_csv(xcalls / f"{DAY_NOW}.csv", xrows(("s-open", "harbor")))
    for verb in (("export",), ("publish", "--export")):
        assert run_ur(xenv, *verb).returncode == 0, (form, verb)
    write_csv(xcalls / f"{DAY_NOW}.csv", xrows(("s-open", "harbor"), ("s-new", "harbor")))
    (xlog / "plumb/asks/asks.jsonl").write_text("".join(json.dumps(
        {"id": "ask-" + s, "date": DAY_NOW, "ts": NOW_ISO, "project": "harbor", "session": s[:8]}) + "\n" for s in ("s-open", "s-new")))
    (xdata / "build-review.jsonl").write_text("".join(json.dumps(
        {"at": NOW_ISO, "repo": "harbor", "session": s, "branch": "claude/b/" + s}) + "\n" for s in ("s-open", "s-new")))
    if form == "fence":
        (xlog / "fence.log").write_text(f"{DAY_NOW}T09:00:00+0000\tqz-secret-scope\tBash\t-\ts-new\tout\n")
        bad, how = xlog / "fence.log", "folder"
    elif form == "rotation":
        (xwk / "builder-rotation.jsonl").write_text(json.dumps({"session": "s-new", "repo": "qz-sealed"}) + "\n")
        bad, how = xwk / "builder-rotation.jsonl", "folder"
    else:
        write_csv(xcalls / "2026-12-26.csv", xrows(("s-open", "harbor"), ("s-new", "qz-sealed")))
        bad, how = (xcalls, "mode") if form == "calls" else (xcalls / "2026-12-26.csv", "bytes")
    back = unreadable(bad, how)
    for verb in (("export",), ("publish", "--export")):
        xpub = run_ur(xenv, *verb)
        assert xpub.returncode == 0 and bad.name in xpub.stdout, (form, verb, xpub.stdout, xpub.stderr)
    mark = json.loads((xdata / xhost / ".published").read_text())
    assert mark["unproven"] == ["calls/" if form == "calls" else "calls/" + bad.name if form == "day" else bad.name] and "left_out" not in mark, (form, mark)
    assert xsent() == ["claude/b/s-open"], (form, xsent())
    for name in ("plumb/asks/asks.jsonl", "build-review.jsonl"):
        assert "s-new" not in (qshow(xref, name) or ""), (form, name)
    back()
    assert run_ur(xenv, "publish", "--export").returncode == 0 and xsent() == ["claude/b/s-open"], (form, "its proof reads")
    assert "unproven" not in json.loads((xdata / xhost / ".published").read_text()), form
    if form == "fence":            # a log whose rows name no session proves nothing of one, so it holds no new one back
        (xlog / "gate.jsonl").write_text(GATE_OK)
        Path(xenv["USAGE_LIMIT_LOG"]).write_text(json.dumps({"ts": NOW_ISO, "verb": "set", "key": "helm/backlog-grace", "word": "*", "new": "9"}) + "\n")
        assert run_ur(xenv, "export").returncode == 0
        write_csv(xcalls / f"{DAY_NOW}.csv", xrows(("s-open", "harbor"), ("s-two", "harbor")))
        back = unreadable(xlog / "gate.jsonl", "folder")
        xpub = run_ur(xenv, "publish", "--export")
        assert xpub.returncode == 0 and "is added" not in xpub.stdout, (xpub.stdout, xpub.stderr)
        assert xsent() == ["claude/b/s-open", "claude/b/s-two"] and qshow(xref, "limit-changes.jsonl") and qshow(xref, "gate.jsonl")
        back()
# The same where every readable day row is fenced: the unread day still counts, though no day file is sent.
for road, ahost in (((), "allp"), (("--export",), "allx")):
    _, _, alog, adata, _, aenv = make_host_env(ahost, NOW_ISO)
    acalls = adata / ahost / "calls"
    write_csv(acalls / f"{DAY_NOW}.csv", [dict(exp_csv[0], host=ahost, session="s-conf", project="qz-sealed")])
    write_csv(acalls / "2026-12-26.csv", [dict(exp_csv[0], host=ahost, session="s-new", project="qz-sealed")])
    (adata / "review-gate.jsonl").write_text(json.dumps(
        {"ts": NOW_ISO, "repo": "harbor", "branch": "claude/b/s-new", "run": hashlib.sha256(b"s-new").hexdigest()[:12]}) + "\n")
    (adata / "build-review.jsonl").write_text(json.dumps({"at": NOW_ISO, "repo": "harbor", "session": "s-new", "branch": "claude/b/s-new"}) + "\n")
    (alog / "gate.jsonl").write_text(GATE_OK)
    back = unreadable(acalls / "2026-12-26.csv", "bytes")
    apub = run_ur(aenv, "publish", *road)
    assert apub.returncode == 0 and "2026-12-26.csv" in apub.stdout, (road, apub.stdout, apub.stderr)
    assert json.loads((adata / ahost / ".published").read_text())["unproven"] == ["calls/2026-12-26.csv"], road
    assert qshow(fleet_ref(ahost), "gate.jsonl") and all(qshow(fleet_ref(ahost), n) is None for n in ("review-gate.jsonl", "build-review.jsonl")), road
    back()

# An exported themes.json names no session, so taint found since cannot be judged on it: it never stands in on the ref.
_, _, ylog, ydata, _, yenv = make_host_env("stoodtheme", NOW_ISO)
(ylog / "plumb/asks").mkdir(parents=True)
ytheme = {"session": "aaaaaaaa", "date": DAY_NOW}
(ylog / "plumb/asks/themes.json").write_text(json.dumps({"merger-model": {"count": 1, "sessions": {"aaaaaaaa": DAY_NOW}, "first": ytheme, "last": ytheme}}))
write_csv(ydata / "stoodtheme" / "calls" / f"{DAY_NOW}.csv", [
    dict(exp_csv[0], host="stoodtheme", session=s, project="harbor") for s in ("aaaaaaaa-1111-2222-3333-444444444444", "s-y")])
for verb in (("export",), ("publish", "--export")):
    assert run_ur(yenv, *verb).returncode == 0, verb
back = unreadable(ylog / "plumb/asks/themes.json", "cut")
for tainted in (False, True):
    if tainted:
        (ylog / "fence.log").write_text(f"{DAY_NOW}T09:00:00+0000\tqz-secret-scope\tBash\t-\taaaaaaaa-1111-2222-3333-444444444444\tout\n")
    for sent in (True, False) if tainted else (False,):      # left out once, then refused, and never back
        assert run_ur(yenv, "export").returncode == 0
        ypub = run_ur(yenv, "publish", "--export")
        assert (ypub.returncode == 0) is sent and "themes.json" in ypub.stdout, (tainted, sent, ypub.stdout, ypub.stderr)
        assert (qshow(fleet_ref("stoodtheme"), "plumb/asks/themes.json") is None) is tainted, (tainted, sent)
back()

# A theme only a tainted session asked goes with its asks, a shared one is recounted and dated by the rest; a sieve's id
# and a review's `run` leave keyed, and a confidential login's week goes with its budget row.
for road, thost in (((), "themep"), (("--export",), "themex")):
    _, _, tlog, tdata, twk, tenv = make_host_env(thost, NOW_ISO)
    held_sid, open_sid, late_sid, turn_sid, seed_sid = (c * 8 + "-1111-2222-3333-444444444444" for c in "abdef")
    write_csv(tdata / thost / "calls" / f"{DAY_NOW}.csv", [dict(exp_csv[0], host=thost, session=s, project="harbor") for s in (held_sid, open_sid)])
    (tlog / "fence.log").write_text(f"{DAY_NOW}T09:00:00+0000\tqz-secret-scope\tBash\t-\t{held_sid}\tout\n")
    (tlog / "plumb/asks").mkdir(parents=True)
    ta, tb = ({"session": s[:8], "date": day} for s, day in ((held_sid, "2026-12-20"), (open_sid, DAY_NOW)))
    (tlog / "plumb/asks/themes.json").write_text(json.dumps({
        "merger-model": {"level": "EN", "kind": "bug", "count": 1, "sessions": {"aaaaaaaa": "2026-12-20"}, "first": ta, "last": ta},
        "edge-only": {"count": 0, "sessions": {}, "first": ta, "last": ta},
        "shared": {"count": 2, "sessions": {"aaaaaaaa": "2026-12-20", "bbbbbbbb": DAY_NOW}, "first": ta, "last": tb},
        "tad1923": {"count": 1, "sessions": {"bbbbbbbb": DAY_NOW}, "first": tb, "last": tb},
        # `sessions` holds a session's first day alone: the open one asked again three weeks on, the tainted one last
        **{t: {"count": 2, "sessions": {"bbbbbbbb": "2026-12-05", "aaaaaaaa": DAY_NOW}, "first": dict(tb, date="2026-12-05"), "last": dict(ta, date=DAY_NOW)}
           for t in ("long-run", "keeper")},
    }))
    (tlog / "plumb/asks/theme-merges.json").write_text(json.dumps({"old-name": "mid-name", "mid-name": "keeper"}))   # its rows keep the old slug
    (tlog / "plumb/asks/asks.jsonl").write_text("".join(json.dumps(dict(x, id=t, ts=NOW_ISO, project="harbor", theme=t)) + "\n"
                                                        for x, t in ((ta, "merger-model"), (tb, "tad1923"), (tb, "shared"), (dict(tb, date="2026-12-26"), "long-run"), (dict(tb, date="2026-12-05"), "long-run"),
                                                                      (dict(tb, date="2026-12-26"), "old-name"))))
    run_of = lambda sid: hashlib.sha256(sid.encode()).hexdigest()[:12]
    run_id, ask_sid = run_of(open_sid), "cccccccc-1111-2222-3333-444444444444"   # the last fenced by its asks row's prefix
    with (tlog / "plumb/asks/asks.jsonl").open("a") as fh:
        for sid in (ask_sid, late_sid, turn_sid, seed_sid):      # all but the first have no day row: one other record alone holds the whole id
            fh.write(json.dumps({"id": "conf", "session": sid[:8], "date": DAY_NOW, "ts": NOW_ISO, "project": "qz-sealed"}) + "\n")
    (tdata / "build-review.jsonl").write_text(json.dumps({"at": NOW_ISO, "repo": "harbor", "session": late_sid, "branch": "claude/n/x"}) + "\n")
    (twk / "builder-rotation.jsonl").write_text(json.dumps({"at": NOW_ISO, "repo": "harbor", "session": turn_sid, "branch": "claude/n/x"}) + "\n")
    (twk / ("run-" + "seed-runs")).mkdir()
    (twk / ("run-" + "seed-runs") / "one.json").write_text(json.dumps({"repo": "harbor", "session": seed_sid}))
    with (tdata / thost / "calls" / f"{DAY_NOW}.csv").open("a", newline="") as fh:
        csv.DictWriter(fh, fieldnames=csv_fields).writerow(dict({k: "" for k in csv_fields}, **exp_csv[0], ) | {"host": thost, "session": ask_sid, "project": "harbor"})
    (tdata / "review-gate.jsonl").write_text("".join(json.dumps(
        {"ts": NOW_ISO, "repo": "harbor", "branch": "claude/n/x", "run": run, "phase": ph}) + "\n" for run, ph in (
            (run_id, "build"), (run_id, "finish"), (run_of(held_sid), "build"), (run_of(ask_sid), "build"), (run_of(late_sid), "build"),
            (run_of(turn_sid), "build"), (run_of(seed_sid), "build"), (["x"], "odd"))))
    (tlog / "ops.jsonl").write_text(json.dumps({"as_of": NOW_TS, "host": thost, "registry": "ok", "weeks": {
        "qz-sealed-login": {"weekly": 83, "five_hour": 40, "same_as": "zeta"}, "acct-plain": {"weekly": 5},
        "zeta": {"weekly": 71}, "zeta-two": {"weekly": 72, "same_as": "zeta"},      # that login under other labels
        "spare": {"weekly": 84, "same_as": "qz-sealed-login"}, "gone": {"weekly": 85, "same_as": "qz-sealed-old"}}}) + "\n")
    tpub = run_ur(tenv, "publish", *road)
    assert tpub.returncode == 0, (road, tpub.stdout, tpub.stderr)
    trows = lambda name: [json.loads(l) for l in qshow(fleet_ref(thost), name).splitlines()]
    themes = trows("plumb/asks/themes.json")[0]
    for t in ("long-run", "keeper"):
        assert themes.pop(t, {}).get("last") == {"date": "2026-12-26"}, (road, t, themes)
    hashed = [k for k in themes if k != "shared"]
    assert len(hashed) == 1 and re.fullmatch(r"t:[0-9a-f]{24}", hashed[0]) and set(themes) == {"shared", *hashed}, (road, themes)
    assert themes["shared"] == {"count": 1, "first": {"date": DAY_NOW}, "last": {"date": DAY_NOW}}, (road, themes)
    assert [r["theme"] for r in trows("plumb/asks/asks.jsonl")] == [hashed[0], "shared", "long-run", "long-run", "old-name"], road
    runs = [r["run"] for r in trows("review-gate.jsonl") if r["phase"] != "odd"]   # no confidential session's row
    assert len(runs) == 2 and runs[0] == runs[1] and runs[0].startswith("s:") and run_id not in runs[0], (road, runs)
    assert trows("ops.jsonl")[0]["weeks"] == [{"weekly": 5}], (road, trows("ops.jsonl"))

# The fence finds a review-gate row by its `run`, so the mark is review-gate's own, to the byte.
assert beside("import records_publish as p; g = SourceFileLoader('rg', sys.argv[1]).load_module()\n"
              "print([g.run_mark(s) == p.run_mark(s) for s in ('s-open', chr(233) + chr(0xd800))])", MODULES / "wharf/bin/review-gate") == "[True, True]"

# On a node that has exported, the exported days stand in for a calls/ that does not list, as for one day file.
_, _, _, sdata, _, senv = make_host_env("stoodin", NOW_ISO)
scalls = sdata / "stoodin" / "calls"
write_csv(scalls / f"{DAY_NOW}.csv", [dict(exp_csv[0], host="stoodin", session="s-in", project="harbor")])
assert run_ur(senv, "export").returncode == 0 and run_ur(senv, "publish", "--export").returncode == 0
back = unreadable(scalls, "bytes")
spub = run_ur(senv, "publish", "--export")
assert spub.returncode == 0 and "left out" not in spub.stdout and qshow(fleet_ref("stoodin"), f"calls/{DAY_NOW}.csv"), (spub.stdout, spub.stderr)
assert json.loads(qshow(fleet_ref("stoodin"), "copy.json"))["left_out"] == ["calls"], "the last export's day file stands in, and the copy says it did not read"
back()

# A refused publish on the export road keeps the session taint it found, its evidence gone by the next one.
_, _, tlog, tdata, _, tenv = make_host_env("taintkept", NOW_ISO)
write_csv(tdata / "taintkept" / "calls" / f"{DAY_NOW}.csv", [
    dict(exp_csv[0], host="taintkept", session=s, project="harbor") for s in ("s-t", "s-o")])
assert run_ur(tenv, "publish", "--export").returncode == 0
(tlog / "ops-verdicts.jsonl").write_text(json.dumps({"ts": NOW_ISO, "repo": "qz-sealed", "session": "s-t", "kind": "bug"}) + "\n")
back = unreadable(tdata / "taintkept" / "calls" / "2026-12-20.csv", "bytes")
tmark = tdata / "taintkept" / ".published"
tprint = "h:" + hashlib.sha256(b"s-t").hexdigest()[:24]
tmark.write_text(json.dumps(dict(json.loads(tmark.read_text()), taint=hashlib.sha256(json.dumps([tprint]).encode()).hexdigest())))
tpub = run_ur(tenv, "publish", "--export")
assert tpub.returncode != 0 and "2026-12-20.csv" in tpub.stdout, (tpub.stdout, tpub.stderr)
(tlog / "ops-verdicts.jsonl").unlink()
back()
assert run_ur(tenv, "publish", "--export").returncode == 0
assert len(list(csv.DictReader(qshow(fleet_ref("taintkept"), f"calls/{DAY_NOW}.csv").splitlines()))) == 1, "s-t stays held"

# A dial row's host, in `by` too, taints no session, on a node named as a confidential repo and for another host's name
# alike, and its own changes are published under its neutral mark.
_, _, _, ddata, _, denv = make_host_env("qz-sealed", NOW_ISO)
write_csv(ddata / "qz-sealed" / "calls" / f"{DAY_NOW}.csv", [
    dict(exp_csv[0], host="qz-sealed", session=s, project="harbor") for s in ("s-dial", "s-key", "s-other")])
Path(denv["USAGE_LIMIT_LOG"]).write_text("".join(json.dumps(dict(d, ts=NOW_ISO, verb="set", new="on", host="qz-sealed", by="qz-sealed")) + "\n" for d in (
    {"key": "lighthouse/reef", "word": "qz-sealed", "line": "qz-sealed:mode=on", "session": "s-dial"}, {"key": "helm/backlog-grace", "word": "*", "session": "s-key"},
    {"key": "lighthouse/reef", "word": "otherbox", "line": "otherbox:mode=on", "session": "s-other"})))
dexp = run_ur(denv, "export")
assert dexp.returncode == 0, (dexp.stdout, dexp.stderr)
dkept = [r["session"] for r in csv.DictReader((ddata / "export/qz-sealed/calls" / f"{DAY_NOW}.csv").read_text().splitlines())]
assert dkept == ["s-dial", "s-key", "s-other"], dkept
for road in ((), ("--export",)):
    assert run_ur(denv, "publish", *road).returncode == 0
    ddial = [json.loads(l) for l in qshow(fleet_ref("qz-sealed"), "limit-changes.jsonl").splitlines()]
    dmark = fleet_ref("qz-sealed").rsplit("/", 1)[-1]
    assert [(r["key"], r["host"], r["word"]) for r in ddial] == [("lighthouse/reef", dmark, dmark), ("helm/backlog-grace", dmark, "*"),
                                                              ("lighthouse/reef", dmark, "otherbox")], (road, ddial)

# Every day-CSV row fenced since the last publish: the old copy leaves the ref, the clean records stay; a record that
# does not read is named there too, held back only while the fence stands as it was.
for road, fhost in ((("--export",), "turnedx"), ((), "turned")):
    _, _, flog, fdata, _, fenv = make_host_env(fhost, NOW_ISO)
    fday = fdata / fhost / "calls" / f"{DAY_NOW}.csv"
    (flog / "gate.jsonl").write_text(GATE_OK)
    (flog / "ops-verdicts.jsonl").write_text(json.dumps({"ts": NOW_ISO, "event": "unread", "target": "harbor", "pr": 4}) + "\n")
    for project, held in (("harbor", False), ("qz-sealed", True)):
        write_csv(fday, [dict(exp_csv[0], host=fhost, session="s-turned", project=project)])
        back = unreadable(flog / "gate.jsonl", "folder") if held else None
        if held:
            with (flog / "ops-verdicts.jsonl").open("a") as fh:
                fh.write('{"ts": "2026-\n')
        fpub = run_ur(fenv, "publish", *road)
        assert fpub.returncode == 0 and ("gate.jsonl" in fpub.stdout) is held, (road, project, fpub.stdout, fpub.stderr)
        assert (qshow(fleet_ref(fhost), f"calls/{DAY_NOW}.csv") is None) is held, (road, project)
        assert qshow(fleet_ref(fhost), "ops-verdicts.jsonl"), (road, project)
        assert json.loads(qshow(fleet_ref(fhost), "copy.json"))["left_out"] == (["gate.jsonl"] if held else []), "day files that read, each row fenced, are not left out"
        assert json.loads(qshow(fleet_ref(fhost), "copy.json"))["torn"] == (["ops-verdicts.jsonl"] if held else []), "a torn verdict, which no copy carries, is said"
    back()
    # one session fenced by a record beside one by its CSV row: still no day file is sent, so an unread one holds nothing
    with (flog / "ops-verdicts.jsonl").open("a") as fh:
        fh.write(json.dumps({"ts": NOW_ISO, "repo": "qz-sealed", "session": "s-mixed", "kind": "bug"}) + "\n")
    write_csv(fday, [dict(exp_csv[0], host=fhost, session=s, project=p) for s, p in (("s-turned", "qz-sealed"), ("s-mixed", "harbor"))])
    assert run_ur(fenv, "publish", *road).returncode == 0 and qshow(fleet_ref(fhost), "gate.jsonl"), road
    stray = unreadable(fday.with_name(f"{DAY_OLD_10}.csv"), "bytes")
    fpub = run_ur(fenv, "publish", *road)
    assert fpub.returncode == 0 and "left out" not in fpub.stdout, (road, fpub.stdout, fpub.stderr)
    stray()
    fbefore, back = qrev(fleet_ref(fhost)), unreadable(flog / "gate.jsonl", "folder")
    fpub = run_ur(fenv, "publish", *road)
    assert fpub.returncode != 0 and "gate.jsonl" in fpub.stdout and qrev(fleet_ref(fhost)) == fbefore, (road, fpub.stdout)
    back()

# The ref carries the fleet's name for a host whose kernel name differs.
import socket
kernel = socket.gethostname().split(".")[0].lower()
_, ncfg, _, ndata, _, nenv = make_host_env(kernel, NOW_ISO)
del nenv["USAGE_HOST"]
(ncfg / "wharf-runs" / "host").write_text("yard-named\n")
write_csv(ndata / kernel / "calls" / f"{DAY_NOW}.csv", [dict(exp_csv[0], host=kernel, session="s-named", project="harbor")])
npub = run_ur(nenv, "publish")
assert npub.returncode == 0, (npub.stdout, npub.stderr)
nrows = list(csv.DictReader(qshow(fleet_ref("yard-named"), f"calls/{DAY_NOW}.csv").splitlines()))
assert [r["host"] for r in nrows] == [fleet_ref("yard-named").rsplit("/", 1)[-1]], nrows

# A secret whose write fails leaves nothing behind, so the next publish makes one.
torn_key = WORK / "torn" / "key"
with mock.patch("records_publish.os.fsync", side_effect=OSError(28, "No space left on device")):
    try:
        load_or_create_secret(torn_key)
    except OSError:
        pass
    else:
        raise AssertionError("a failed secret write must raise")
assert not list(torn_key.parent.iterdir()), list(torn_key.parent.iterdir())
assert load_or_create_secret(torn_key) == load_or_create_secret(torn_key)

# Whatever publish raises stays a line of the tick, with its marker, and a core with no own_mark is a refusal.
with mock.patch.dict(os.environ, fenv, clear=True):
    ur = SourceFileLoader("usage_report_landing", UR_BIN).load_module()
    c = {"data": fdata, "host": "turned", "tz_now": dt.datetime.fromisoformat(NOW_ISO)}
    pub_marker = fdata / "turned" / ".published"
    for exc in (RuntimeError, KeyError, RecursionError):
        pub_marker.write_text(json.dumps({"fence": "f1", "taint": "t1"}))
        with mock.patch.object(ur, "cmd_publish", side_effect=exc("x")):
            ur._tick_outward(c, c["tz_now"], False)
        torn = json.loads(pub_marker.read_text())
        assert torn["ok"] is False and (torn["fence"], torn["taint"]) == ("f1", "t1"), (exc, torn)
    pub_marker.unlink()
    pub_marker.mkdir()             # a marker that cannot be written stays the tick's line too
    with mock.patch.object(ur, "cmd_publish", side_effect=KeyError("x")):
        ur._tick_outward(c, c["tz_now"], False)
    pub_marker.rmdir()
    with mock.patch.object(ur.common, "own_mark", None):
        assert ur.cmd_publish(c, dry_run=True) is False

# --- S8, the reading side: every host's records under <data>/refs, off the queue's home, by hand and by any host's tick ---
_, rcfg, _, rdata, _, renv = make_host_env("reader", NOW_ISO)
refs = rdata / "refs"
hosta, nodeb = (fleet_ref(h).rsplit("/", 1)[-1] for h in ("hosta", "nodeb"))


def fetched():
    return json.loads((refs / ".fetched").read_text())


r = run_ur(renv, "tick")                       # no usage.json, so `pull` lists nothing
assert r.returncode == 0 and "pull refs: " in r.stdout and "FAILED" not in r.stdout, (r.returncode, r.stdout, r.stderr)
st = fetched()
assert st["ok"] is True and st["at"] == st["tried"] and {hosta, nodeb} <= set(st["hosts"]), st
assert st["hosts"][hosta]["commit"] == qrev(fleet_ref("hosta")) and abs(st["hosts"][hosta]["at"] - dt.datetime.now().timestamp()) < 86400, st["hosts"][hosta]
for mark, host in ((hosta, "hosta"), (nodeb, "nodeb")):
    names = subprocess.run(["git", "--git-dir=" + str(QUEUE_REPO), "ls-tree", "-r", "--name-only", fleet_ref(host)],
                           capture_output=True, text=True, check=True).stdout.split()
    assert "copy.json" in names and sorted(str(p.relative_to(refs / mark)) for p in (refs / mark).rglob("*") if p.is_file()) == sorted([".tip", *names]), names
    for rel in names:
        assert (refs / mark / rel).read_text() == qshow(fleet_ref(host), rel), (host, rel)
assert json.loads((refs / nodeb / "copy.json").read_text()) == {"held": False, "left_out": [], "torn": [], "window": 14}
r = run_ur(dict(renv, USAGE_NOW="2026-12-27T10:59:00+00:00"), "tick")
assert "pull refs: " not in r.stdout and fetched() == st, "inside the hour nothing is asked"
r = run_ur(dict(renv, USAGE_NOW="2026-12-27T11:01:00+00:00"), "tick")
assert "pull refs: " in r.stdout and fetched()["tried"] > st["tried"], (r.stdout, fetched())

# the ssh road's folder of a host is apart: its pull and a push into it, both with --delete, leave the refs whole
before = sorted(str(p.relative_to(refs)) for p in refs.rglob("*") if p.name != ".fetched")
src, two_roads = WORK / "ssh-src" / "hosta", WORK / "two-roads.json"
write_csv(src / "calls" / f"{DAY_NOW}.csv", [{"day": DAY_NOW, "host": "hosta", "source": "cc", "session": "s-ssh", "project": "harbor", "calls": "1"}])
two_roads.write_text(json.dumps({"hosts": {"reader": {"pull": [str(src) + "/"]}, "hosta": {"push": [str(rdata / "hosta") + "/"]}}}))
if shutil.which("rsync"):
    r = run_ur(dict(renv, USAGE_CONFIG=str(two_roads)), "pull")
    assert r.returncode == 0 and "pull refs: " in r.stdout and (rdata / "hosta/calls" / f"{DAY_NOW}.csv").is_file(), (r.returncode, r.stdout, r.stderr)
    write_csv(data / "hosta/calls" / f"{DAY_NOW}.csv", [dict(exp_csv[0], host="hosta", session="s-ssh", project="harbor")])
    r = run_ur(dict(env_a, USAGE_CONFIG=str(two_roads)), "push")
    assert r.returncode == 0, (r.returncode, r.stdout, r.stderr)
    assert sorted(str(p.relative_to(refs)) for p in refs.rglob("*") if p.name != ".fetched") == before, "an ssh push after a pull undid the refs"
    if os.geteuid() != 0:   # <data>/refs cannot be written: said, and the ssh source still comes
        shutil.rmtree(rdata / "hosta")
        os.chmod(refs, 0o500)
        r = run_ur(dict(renv, USAGE_CONFIG=str(two_roads)), "pull")
        os.chmod(refs, 0o755)
        assert r.returncode == 1 and "pull refs: FAILED" in r.stdout and (rdata / "hosta/calls" / f"{DAY_NOW}.csv").is_file(), (r.returncode, r.stdout, r.stderr)
two_roads.write_text(json.dumps({"hosts": {"reader": {"pull": [str(WORK / "ssh-src/refs") + "/"]}}}))
r = run_ur(dict(renv, USAGE_CONFIG=str(two_roads)), "pull")
assert r.returncode == 1 and "REFUSED" in r.stdout, "no ssh source may be a host called refs"

# a home that does not answer: said, the last whole fetch's time and copies kept
whole = fetched()
(rcfg / "wharf-runs/queue-repo").write_text(str(WORK / "no-such-queue.git") + "\n")
r = run_ur(dict(renv, USAGE_NOW="2026-12-27T15:00:00+00:00"), "pull", "--refs")
now_st = fetched()
assert r.returncode == 1 and "FAILED" in r.stdout and (now_st["ok"], now_st["at"], now_st["hosts"]) == (False, whole["at"], whole["hosts"]), (r.stdout, now_st)
assert now_st["tried"] > whole["tried"] and now_st["why"] and (refs / hosta / "copy.json").is_file(), now_st

# concurrent pull_refs are serialized under .pull.lock so a failing pull never reverts .fetched behind .tip
import datetime as dt, fcntl, threading, time  # noqa: E402
from unittest.mock import patch  # noqa: E402
(rcfg / "wharf-runs/queue-repo").write_text(str(QUEUE_REPO) + "\n")
conc_data = WORK / "conc-data"
conc_refs = conc_data / "refs"
(conc_refs / hosta).mkdir(parents=True)
(conc_refs / hosta / ".tip").write_text("1111111111111111111111111111111111111111\n")
(conc_refs / ".fetched").write_text(json.dumps({
    "at": "2026-12-27T10:00:00+00:00", "tried": "2026-12-27T10:00:00+00:00", "ok": True, "why": None,
    "hosts": {hosta: {"commit": "1111111111111111111111111111111111111111", "at": 1798365600, "name": "hosta"}},
}) + "\n")
stub_b = WORK / "dq-conc-b.py"
stub_a = WORK / "dq-conc-a.py"
started_b = WORK / "conc-b-started"
release_b = WORK / "conc-b-release"
stub_b.write_text(
    "import json, pathlib, sys, time\n"
    f"into = pathlib.Path(sys.argv[sys.argv.index('--into') + 1])\n"
    f"pathlib.Path({str(started_b)!r}).write_text('1')\n"
    f"end = time.monotonic() + 15\n"
    f"while not pathlib.Path({str(release_b)!r}).exists() and time.monotonic() < end: time.sleep(0.02)\n"
    f"(into / {hosta!r}).mkdir(parents=True, exist_ok=True)\n"
    f"(into / {hosta!r} / '.tip').write_text('2222222222222222222222222222222222222222\\n')\n"
    f"print(json.dumps({{'result': 'fetched', 'hosts': {{{hosta!r}: {{'commit': '2222222222222222222222222222222222222222', 'at': 1798369200, 'name': 'hosta'}}}}, 'torn': [], 'retired': 0, 'why': None}}))\n"
)
stub_a.write_text("import json, sys\nprint(json.dumps({'result': 'down', 'hosts': {}, 'torn': [], 'retired': 0, 'why': 'offline'}))\nsys.exit(6)\n")
import importlib.machinery, importlib.util  # noqa: E402
_ur_ld = importlib.machinery.SourceFileLoader("ur_conc", UR_BIN)
ur_mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("ur_conc", _ur_ld))
_old_cfg = os.environ.get("REGATTA_CONFIG")
os.environ["REGATTA_CONFIG"] = str(rcfg)
try:
    _ur_ld.exec_module(ur_mod)
finally:
    if _old_cfg is None:
        os.environ.pop("REGATTA_CONFIG", None)
    else:
        os.environ["REGATTA_CONFIG"] = _old_cfg
ur_mod.common.CONFIG = rcfg
res_b, res_a = [], []
def run_b():
    c = {"data": conc_data, "tz_now": dt.datetime(2026, 12, 27, 11, 0, tzinfo=dt.timezone.utc)}
    res_b.append(ur_mod.pull_refs(c))
def run_a():
    c = {"data": conc_data, "tz_now": dt.datetime(2026, 12, 27, 11, 1, tzinfo=dt.timezone.utc)}
    res_a.append(ur_mod.pull_refs(c))
with patch.object(ur_mod, "_dispatch_queue_tool", side_effect=[str(stub_b), str(stub_a)]):
    tb = threading.Thread(target=run_b)
    tb.start()
    end_w = time.monotonic() + 10
    while not started_b.exists() and time.monotonic() < end_w:
        time.sleep(0.02)
    assert started_b.exists(), "caller B did not start"
    ta = threading.Thread(target=run_a)
    ta.start()
    time.sleep(0.15)
    assert ta.is_alive(), "caller A did not wait on .pull.lock"
    release_b.write_text("1")
    tb.join(timeout=15)
    ta.join(timeout=15)
assert res_b == [True] and res_a == [False], (res_b, res_a)
conc_st = json.loads((conc_refs / ".fetched").read_text())
assert conc_st["hosts"][hosta]["commit"] == "2222222222222222222222222222222222222222" == (conc_refs / hosta / ".tip").read_text().strip(), conc_st
# a pull that times out waiting on .pull.lock leaves .fetched untouched
with open(conc_refs / ".pull.lock", "a") as held_lk:
    fcntl.flock(held_lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
    c_to = {"data": conc_data, "tz_now": dt.datetime(2026, 12, 27, 12, 0, tzinfo=dt.timezone.utc)}
    with patch.object(ur_mod, "REFS_LOCK_WAIT", 0.1):
        ok_to = ur_mod.pull_refs(c_to)
    # and a tick that gets no lock waits its hour all the same
    asked, c_t = [], dict(c_to, host="reader")
    with patch.object(ur_mod, "pull_refs", side_effect=lambda c: asked.append(c["tz_now"])):
        for mins in (5, 20, 66):
            ur_mod.tick_refs(dict(c_t, tz_now=c_to["tz_now"] + dt.timedelta(minutes=mins)))
    assert [a.minute for a in asked] == [5, 6], asked
assert ok_to is False and json.loads((conc_refs / ".fetched").read_text()) == conc_st, "timed-out pull_refs modified .fetched"
# one fetch whose hosts ref did not read keeps the name a host had
stub_n = WORK / "dq-noname.py"
stub_n.write_text(f"import json\nprint(json.dumps({{'result': 'fetched', 'hosts': {{{hosta!r}: {{'commit': '2' * 40, 'at': 1798369200, 'name': None}}}}, 'torn': [], 'retired': 0, 'why': None}}))\n")
with patch.object(ur_mod, "_dispatch_queue_tool", return_value=str(stub_n)):
    assert ur_mod.pull_refs(c_to) is True
assert json.loads((conc_refs / ".fetched").read_text())["hosts"][hosta]["name"] == "hosta", "a host lost its name to one unread hosts ref"
# one that stopped between two folders lays the rows of those that came over the last stamp's, which keeps its time
was_n = json.loads((conc_refs / ".fetched").read_text())
stub_n.write_text(f"import json\nprint(json.dumps({{'result': 'failed', 'hosts': {{{hosta!r}: {{'commit': '3' * 40, 'at': 1798372800, 'name': None}}}}, 'torn': [], 'retired': 0, 'why': 'full'}}))\n")
with patch.object(ur_mod, "_dispatch_queue_tool", return_value=str(stub_n)):
    assert ur_mod.pull_refs(dict(c_to, tz_now=c_to["tz_now"] + dt.timedelta(hours=2))) is False
now_n = json.loads((conc_refs / ".fetched").read_text())
assert (now_n["ok"], now_n["at"], now_n["hosts"][hosta]) == (False, was_n["at"], {"commit": "3" * 40, "at": 1798372800, "name": "hosta"}), now_n
# a data folder on a share without flock is pulled into unlocked, never refused
with patch.object(ur_mod.fcntl, "flock", side_effect=OSError(45, "Operation not supported")), \
        patch.object(ur_mod, "_dispatch_queue_tool", return_value=str(stub_b)):
    assert ur_mod.pull_refs(c_to) is True, "a share without flock stopped the pull"

(rcfg / "wharf-runs/queue-repo").write_text("off\n")
assert run_ur(renv, "pull").returncode == 0 and fetched() == now_st, "no queue home: pull is the ssh road alone"
r = run_ur(renv, "pull", "--refs")
assert r.returncode == 1 and "no queue home here" in r.stdout, (r.returncode, r.stdout)

print("s7_publish_ok")
PYS7
[ -f "$B/../lib/judge.py" ] || echo "SKIP S7 exported dial rows: the private trim judge is not in this tree"
check "$(python3 "$T/s7_publish.py" "$B/usage-report" "$DQ" "$T" 2>&1 | tail -1)" "s7_publish_ok" \
  "S7, S8: publish, closed key lists, place-less fence, node export, taint, two hosts at once, 6h tick cadence; every host's records pulled, hourly, apart from ssh's"
else
  echo "  skip: dispatch-queue not in this copy (S7 publish integration)"
fi

cat > "$T/rqs5-readers.py" <<'PYR5'
import datetime as dt, importlib.machinery, importlib.util, json, os, subprocess, sys
from pathlib import Path
from unittest.mock import patch

ur_bin, tdir = sys.argv[1], Path(sys.argv[2])
_ld = importlib.machinery.SourceFileLoader("ur_rqs5", ur_bin)
ur = importlib.util.module_from_spec(importlib.util.spec_from_loader("ur_rqs5", _ld))
_ld.exec_module(ur)

# 1. review_readers_line formatting: Claude usd/unique A, vendor tokens/unique A, null cost, swap, unmeasured, empty
rd = {
    "measured": True, "since": "2026-11-28", "looks": 40,
    "slots": [
        {"stage": "build", "role": "code-review", "cli": "claude", "effort": "xhigh", "looks": 40, "pair_looks": 40,
         "unique_a": 10, "usd": 5.0, "tokens": None, "usd_per_unique_a": 20.0, "verdict": "keep", "to": None},
        {"stage": "build", "role": "reviewer", "cli": "claude", "effort": "xhigh", "looks": 40, "pair_looks": 40,
         "unique_a": 0, "usd": 6.0, "tokens": None, "usd_per_unique_a": None, "verdict": "drop", "to": None},
        {"stage": "build", "role": "reviewer", "cli": "codex", "effort": "high", "looks": 30, "pair_looks": 30,
         "unique_a": 6, "usd": None, "tokens": 200000, "tokens_per_unique_a": 9500000, "usd_per_unique_a": None, "verdict": "keep", "to": None},
        {"stage": "landing", "role": "reviewer", "cli": "claude", "effort": "xhigh", "looks": 10, "pair_looks": 10,
         "unique_a": 0, "usd": None, "tokens": None, "usd_per_unique_a": None, "verdict": "swap", "to": "neon-xhigh"},
    ],
}
line = ur.review_readers_line(rd)
assert line.startswith("Review readers (since 2026-11-28, 40 looks): "), line
assert "build/code-review claude xhigh keep ($20" in line and "/unique A)" in line, line
assert "build/reviewer claude xhigh drop (—/unique A)" in line, line
assert "build/reviewer codex high keep (9.5M tok/unique A)" in line, line
assert "landing/reviewer claude xhigh swap → neon-xhigh (—/unique A)" in line, line
assert "\n" not in line, line
two = [dict(rd["slots"][2], model=m) for m in ("model-a", "model-b")]   # one name, two models: each says which
line2 = ur.review_readers_line(dict(rd, slots=two + rd["slots"][:1]))
assert "codex high model-a keep" in line2 and "codex high model-b keep" in line2 and "claude xhigh keep" in line2, line2

assert "unmeasured (registry torn)" in ur.review_readers_line({"measured": False, "since": "2026-11-28", "why": "registry torn"})
assert "no scored looks yet" in ur.review_readers_line({"measured": True, "since": "2026-11-28", "looks": 0, "slots": []})

# 2. review_readers(c): stubbed build-review compare --readers --json (ok, exit 3, absent)
work = tdir / "rqs5-ur"
work.mkdir(parents=True, exist_ok=True)
stub = work / "fake-br"
stub.write_text("#!/usr/bin/env python3\nimport json, sys\nif '--fail' in sys.argv:\n sys.stderr.write('registry torn\\n'); sys.exit(3)\n"
                "print(json.dumps({'looks': 35, 'slots': [{'stage': 'build', 'role': 'reviewer', 'cli': 'claude', 'model': 'opus', "
                "'effort': 'xhigh', 'looks': 35, 'pair_looks': 35, 'unique_a': 5, 'usd': 5.0, 'tokens': None, "
                "'usd_per_unique_a': 35.0, 'verdict': 'keep', 'to': None, 'tie': '', 'why': 'ok'}], 'reference': []}))\n")
stub.chmod(0o755)
c = {"data": work, "tz_now": dt.datetime(2026, 12, 26, 12, 0, tzinfo=dt.timezone.utc)}
with patch.object(ur.common, "tool", return_value=str(stub)):
    got = ur.review_readers(c)
assert got["measured"] is True and got["looks"] == 35 and len(got["slots"]) == 1, got
assert got["slots"][0]["usd_per_unique_a"] == 35.0

stub_err = work / "fake-br-err"
stub_err.write_text("#!/usr/bin/env python3\nimport sys\nsys.stderr.write('the log folder secret-yard-node does not open\\n')\nsys.exit(3)\n")
stub_err.chmod(0o755)
with patch.object(ur.common, "tool", return_value=str(stub_err)):
    got_err = ur.review_readers(c)
assert got_err["measured"] is False and "exit 3" in got_err["why"], got_err
assert "secret-yard-node" not in got_err["why"] and "secret-yard-node" not in ur.review_readers_line(got_err), got_err

with patch.object(ur.common, "tool", return_value=None):
    assert ur.review_readers(c) is None

# 3. tier_lines appends the readers line right after review_economy
tl = ur.tier_lines({"tiers": [], "fable_main": {"usd": 0, "share": 0, "outside_weekly_usd": 0, "outside_weekly_share": 0}},
                   readers=got)
assert any(l.startswith("Review readers (since 2026-11-28, 35 looks):") for l in tl), tl
print("rqs5_ur_ok")
PYR5
check "$(python3 "$T/rqs5-readers.py" "$B/usage-report" "$T" 2>&1 | tail -1)" "rqs5_ur_ok" \
  "review-quality S5: usage-report numbers prints one readers line with slot verdicts and cost per unique A-catch (and handles exit 3 / absent peer)"

if [ "$fails" = 0 ]; then echo "all green"; else echo "$fails failing"; exit 1; fi
