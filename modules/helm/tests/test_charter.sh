#!/usr/bin/env bash
# Tests for the charter pass (docs/charterer-2026-11-01.md S4): bin/charterlib.py, the `charterer` rung in
# bin/ask (push, withdraw) and stalls_tick's charter_pass. A stand-in hail checks the arguments the real one
# validates (its host, kind, when, text and --about patterns) and answers from a table; no network, no model.
#   bash modules/helm/tests/test_charter.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
B="$(cd "$(dirname "$0")/../bin" && pwd)"
LX="$(cd "$B/../libexec" && pwd)"
TD="$(cd "$(dirname "$0")" && pwd)"
export REGATTA_HOME="$(cd "$B/../../.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
fails=0
. "$TD/config_fixture.sh"; fixture_config "$T/config"
export PLANS_DIR="$T/plans" PLAN_HOST=testhost HOME="$T/home" PLAN_NO_DEPLOY=1 PLAN_NO_MEMO=1 PLAN_NO_GH=1 PLAN_NO_WHARF=1 \
       MEMO_STATE_DIR="$T/memo" STALLS_HAIL="$T/hail" HAIL_CALLS="$T/hail-calls.jsonl" HAIL_VERDICTS="$T/hail-verdicts.json" \
       SURFACES_FILE="$T/surfaces.json" ASK_SESSIONS_DIR="$T/sess" ASK_CACHE_DIR="$T/askcache" STALLS_LOG="$T/stalls.jsonl" \
       STALLS_PEERS= STALLS_REPOS= STALLS_ORCA=0 STALLS_CANARY=0 HELM_DEADMAN="$T/no-deadman"
unset CLAUDE_CODE_SESSION_ID CLAUDE_UNATTENDED REGATTA_UNATTENDED CLAUDE_CODE_DISABLE_BACKGROUND_TASKS AUTOFINISH_CALLER_UNATTENDED
unset $(env | sed -n 's/^\(DISPATCH_[A-Za-z0-9_]*\)=.*/\1/p')
mkdir -p "$T/home" "$T/memo" "$T/sess"
export GIT_CONFIG_GLOBAL="$T/gitconfig"; git config --global user.name t; git config --global user.email t@t
cp "$TD/surfaces.json" "$T/surfaces.json"
echo '{}' > "$HAIL_VERDICTS"
# the stand-in hail: bin/hail's argument checks (REF first; --host here|HOST_RE; --kind; --when idle; --text up to 400;
# --about REPO:BRANCH:DOC[#Dn], no space), one record per call in HAIL_CALLS, its verdict from HAIL_VERDICTS by session
cat > "$T/hail" <<'PY'
#!/usr/bin/env python3
import json, os, re, sys
a = sys.argv[1:]
def die(m):
    print("hail: " + m, file=sys.stderr); sys.exit(1)
if not a or a[0].startswith("--"):
    die("REF first")
ref, opt, i = a[0], {}, 1
while i < len(a):
    if a[i] == "--json":
        opt["json"] = True; i += 1
    elif a[i] in ("--host", "--kind", "--when", "--text", "--about") and i + 1 < len(a):
        opt[a[i][2:]] = a[i + 1]; i += 2
    else:
        die("unknown " + a[i])
if not re.match(r"^(here|[a-z0-9][a-z0-9._-]{0,62})$", opt.get("host", "here")): die("--host")
if opt.get("kind") not in ("event", "report", "ask"): die("--kind")
if opt.get("when") != "idle": die("--when")
if not opt.get("text") or len(opt["text"]) > 400 or "\n" in opt["text"]: die("--text")
if "about" in opt and not re.match(r"^([^:\s]+):([^:\s]+):([^#\s]+)(?:#(D\d+))?$", opt["about"]): die("--about")
if not opt.get("json"): die("this caller reads --json")
open(os.environ["HAIL_CALLS"], "a").write(json.dumps({"ref": ref, **opt}) + "\n")
v = json.load(open(os.environ["HAIL_VERDICTS"])).get(ref, "delivered")
print(json.dumps({"verdict": v, "road": "mailbox", "target": ref, "why": "stand-in"}))
sys.exit({"refused": 2, "unreachable": 3}.get(v, 0))
PY
chmod +x "$T/hail"
HM="$LX/helm"
overhead_fixes() {
cat > "$T/s4_delivery.py" <<'PY'
import contextlib, importlib.machinery, importlib.util, io, json, os, subprocess, sys, time
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
import charterlib as c, helmlib
hm = c.helm_mod()
root = Path(sys.argv[3]) / 's4-delivery'
root.mkdir()
os.environ.update(PLANS_DIR=str(root / 'plans'), MEMO_STATE_DIR=str(root / 'memo'),
                  STALLS_LOG=str(root / 'stalls.jsonl'), HELM_SEND_DIR=str(root / 'send'),
                  CLAUDE_REPOS_JSON=str(root / 'repos.json'), PLAN_HOST='testhost', HARNESS_HOST='testhost')
(root / 'repos.json').write_text(json.dumps({'scopes': {}}))
clock = [time.time()]
helmlib.now = lambda: clock[0]
# The poll's subprocess reader uses a Python tool, propagates failures and bounds the process group.
probe = root / 'reader.py'
probe.write_text('import json, sys\nprint(json.dumps(sys.argv[1:]))\n')
assert json.loads(c._poll_call(probe, ['list', '--host', 'here', '--json'], time.time() + 5)) == ['list', '--host', 'here', '--json']
probe.write_text('raise SystemExit(3)\n')
try:
    c._poll_call(probe, [], time.time() + 5)
    raise AssertionError('a failed command was accepted')
except c.Refused:
    pass
probe.write_text('import time\ntime.sleep(5)\n')
try:
    c._poll_call(probe, [], time.time() + 0.1)
    raise AssertionError('a command exceeded the deadline')
except subprocess.TimeoutExpired:
    pass
sent, renewals = [], []
c.hail = lambda sid, *args, **kw: sent.append(sid) or {'verdict': 'queued'}
def make(pid, sid, road):
    for args in (['ship', pid, '--id', pid, '--repo', 'regatta'], ['task', pid, 'work']):
        subprocess.run([sys.argv[2]] + args, check=True, stdout=subprocess.DEVNULL)
    assert hm.charter_one('--join', pid, sid, 'testhost', road, None, True)[0] == 0
    c.write_rec({'plan': pid, 'session': sid, 'scope': 'coding', 'yard': 'testhost',
                 'road': road, 'joined': clock[0], 'renewed': clock[0]})
real_yard_call = c.yard_call
def yard(alias, verb, pids, sid, road=None, why=None, deadline=None):
    out = {}
    if verb == '--renew':
        renewals.append(sid)
    for pid in pids:
        rc, verdict, cause, text = hm.charter_one(verb, pid, sid, 'testhost', road, why, True)
        out[pid] = {'plan': pid, 'verdict': verdict, 'cause': cause, 'why': text}
    return out
c.where = lambda pid, sid, scope: ('fixture-yard', {'scope': 'coding', 'yard': 'testhost'})
c.yard_call = yard
roads = ('socket', 'codex', 'orca', 'file', None)
live = [{'session_id': 'sess-%d' % i, 'machine': 'testhost', 'state': 'idle'} for i in range(len(roads))]
for i, road in enumerate(roads):
    make('quiet%d' % i, 'sess-%d' % i, road)
def call(exe, args, deadline):
    assert args == ['list', '--host', 'here', '--json']
    return json.dumps(live)
c._poll_call = call
c.report_pass()
assert len(sent) == len(roads)
sent.clear()
for _ in range(4):
    clock[0] += 300
    assert c.poll_renew(time.time() + 600) == []
    c.report_pass()
assert not sent and len(renewals) == 4 * len(roads)
for i in range(len(roads)):
    pid = 'quiet%d' % i
    helmlib.append_event(pid, {'t': clock[0] + 1, 'task': 'work', 'status': 'running',
                               'ask': 'docs/probe.md#D1', 'summary': 'pick a route'})
    assert len(c.targets({'plan': pid})[1]) == 1
c.report_pass()
assert sorted(sent) == sorted(r['session_id'] for r in live)
print('quiet roads: renew without reports, then report change and question targets survive')

# Ended, unknown and foreign sessions cannot keep a charter alive; poll reads and caller guards fail closed.
count = len(renewals)
with patch.dict(os.environ, {'REGATTA_UNATTENDED': 'vendor-build'}):
    assert c.poll_renew(time.time() + 600) == []
with patch.dict(os.environ, {'CLAUDE_CODE_SESSION_ID': 'typed-session'}):
    assert c.poll_renew(time.time() + 600) == []
assert len(renewals) == count
clock[0] += 300
with patch.dict(os.environ, {'ASK_HARNESS': str(root / 'absent-harness')}):
    assert 'harness not installed' in c.poll_renew(time.time() + 600)[0]
with patch.object(c, '_poll_call', return_value='bad json'):
    assert 'none renewed' in c.poll_renew(time.time() + 600)[0]
with patch.object(c, '_poll_call', side_effect=subprocess.TimeoutExpired('fixture', 60)):
    assert 'none renewed' in c.poll_renew(time.time() + 600)[0]
for i, state in enumerate(('completed', 'failed', 'canceled', 'unknown', 'idle')):
    live[i]['state'] = state
live[-1]['machine'] = 'buildbox'
assert c.poll_renew(time.time() + 600) == []
assert len(renewals) == count
clock[0] += 901
assert all(not helmlib.state('quiet%d' % i)['charterers'] for i in range(len(roads)))
print('renewal guards: ended, unknown, foreign, unread and unattended callers renew nothing')

# A release on the yard is not silently joined again by a living host's poll.
make('released', 'sess-release', 'socket')
assert hm.charter_one('--leave', 'released', 'sess-release', None, None, 'left', None)[0] == 0
live[:] = [{'session_id': 'sess-release', 'machine': 'testhost', 'state': 'working'}]
clock[0] += 300
c.poll_renew(time.time() + 600)
assert c.read_rec('released', 'sess-release') is None
assert not helmlib.state('released')['charterers']
print('release: live host drops the record and does not rejoin')

# The harness names the configured fleet identity, not helmlib's physical machine.
make('fleet-check', 'sess-fleet', 'socket')
common = helmlib._common()
host_key = Path(os.environ['REGATTA_CONFIG']) / 'wharf-runs/host'
host_key.write_text('fleet-local\n')
with patch.object(common, '_host', None), patch.dict(os.environ, {'PLAN_HOST': 'physical-box', 'HARNESS_HOST': ''}):
    assert common.host_name() == 'fleet-local' and helmlib.host() == 'physical-box'
    live[:] = [{'session_id': 'sess-fleet', 'machine': common.host_name(), 'state': 'idle'}]
    for _ in range(4):
        clock[0] += 300
        assert c.poll_renew(time.time() + 600) == []
    assert helmlib.state('fleet-check')['charterers'][0]['session'] == 'sess-fleet'
host_key.unlink()
print('fleet identity: a quiet socket charter survives with a different physical host name')

# Use the real renewal/run/yard_call path. A simulated SSH timeout consumes only its yard's budget.
import sendlib
make('a-stalled', 'sess-multi', 'socket')
make('b-healthy', 'sess-multi', 'socket')
live[:] = [{'session_id': 'sess-multi', 'machine': 'testhost', 'state': 'idle'}]
contacts = []
def located(pid, sid, scope):
    return ('stalled' if pid == 'a-stalled' else 'healthy', {'scope': 'coding', 'yard': 'testhost'})
def remote(alias, tool, args, timeout, **kw):
    assert tool == 'helm' and args[:2] == ['charter', '--renew'] and 0 < timeout <= 60
    contacts.append(alias)
    if alias == 'stalled':
        clock[0] += timeout
        return None, '', 'fixture timeout'
    clock[0] += 1
    pids = args[2:args.index('--by')]
    return 0, json.dumps(list(yard(alias, '--renew', pids, 'sess-multi').values())), ''
with patch.object(c, 'where', side_effect=located), patch.object(c, 'yard_call', real_yard_call), \
     patch.object(sendlib, 'remote', side_effect=remote), patch.object(c.time, 'time', side_effect=lambda: clock[0]):
    clock[0] += 300
    result = c.poll_renew(clock[0] + 180)
    assert contacts == ['stalled', 'healthy'] and len(result) == 1
    assert c.read_rec('b-healthy', 'sess-multi')['renewed'] > c.read_rec('a-stalled', 'sess-multi')['renewed']
    tried = sendlib.send_dir() / 'charter-renew-tried.json'
    tried.unlink()
    contacts.clear()
    clock[0] += 300
    result = c.poll_renew(clock[0] + 60)
    assert contacts == ['stalled'] and any('cut short' in s for s in result)
    assert c.read_tried(tried)  # a new poll reads this file, not an in-memory cursor
    contacts.clear()
    clock[0] += 300
    c.poll_renew(clock[0] + 60)
    assert contacts == ['healthy']
print('yard budgets: a stalled yard does not block a healthy one; a cut poll resumes with the untried yard')

# A replacement PR may supersede a retained task/digest PR only at this branch's verified local tip.
import hashlib
with patch.dict(os.environ, {'PLAN_NO_GH': '', 'PLAN_CACHE_DIR': str(root / 'pr-cache')}):
    for source in ('task', 'digest'):
        top = root / ('repo-' + source)
        top.mkdir()
        def git(*args):
            return subprocess.check_output(['git', '-C', str(top)] + list(args), text=True).strip()
        git('init', '-q')
        branch = 'claude/test/2026-11-18-replacement'
        git('symbolic-ref', 'HEAD', 'refs/heads/' + branch)
        git('commit', '--quiet', '--allow-empty', '-m', 'fixture')
        tip = git('rev-parse', 'HEAD')
        pid, sid = 'replacement-' + source, 'sess-' + source
        make(pid, sid, 'mailbox')
        plan = helmlib.load_plan(pid)
        plan['repo'] = str(top)
        plan['tasks']['work'].update(repo=str(top), branch=branch)
        helmlib.save_plan(plan)
        old = {'number': 9, 'state': 'closed'}
        data = {'pr': old} if source == 'task' else {'digest': {'pr': old, 'check': 'green'}}
        helmlib.append_event(pid, dict(t=clock[0], task='work', **data))
        cache = helmlib.pr_cache_dir() / ('%s-%s.json' % (top.name, hashlib.sha1(str(top).encode()).hexdigest()[:8]))
        cache.parent.mkdir(parents=True, exist_ok=True)
        def cached(number, head, name=branch):
            cache.write_text(json.dumps({'t': clock[0] + 1, 'prs': [
                {'number': number, 'state': 'CLOSED' if number == 9 else 'OPEN',
                 'headRefName': name, 'headRefOid': head}]}))
        cached(9, tip)
        c.report_pass()
        sent.clear()
        cached(10, '0' * 40)
        c.report_pass()
        assert not sent
        cached(10, None)
        c.report_pass()
        assert not sent
        cached(10, tip, 'claude/test/other-branch')
        c.report_pass()
        assert not sent
        cached(10, tip)
        c.report_pass()
        assert sent == [sid] and 'PR #10 open' in c.ship_text(pid, helmlib.state(pid))
        retained = helmlib.state(pid)['tasks'][0]
        assert (retained.get('digest', {}).get('pr') if source == 'digest' else retained.get('pr')) == old
        sent.clear()
        c.report_pass()
        assert not sent
print('replacement PRs: retained task and digest PRs update only for the current branch tip, then stay quiet')

# Exercise real hail expiry/fulfil writers, not hand-invented log rows.
loader = importlib.machinery.SourceFileLoader('hail_expiry_test', str(Path(sys.argv[1]).parents[1] / 'wharf-runs/bin/hail'))
h = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(h)
for kind in ('mail', 'sub'):
    sid, pid = 'sess-' + kind, 'expired-' + kind
    make(pid, sid, 'mailbox')
    c.report_pass()
    row = {'id': 'old-' + kind, 'at': clock[0], 'target': sid, 'host': 'testhost', 'kind': 'report',
           'frame': 'HAIL report from a script on testhost — unchanged ship', 'state': 'waiting'}
    path = c.hail_log().with_name('hail-mailbox.jsonl' if kind == 'mail' else 'hail-subs.jsonl')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(row) + '\n')
    sent.clear()
    c.report_pass()
    assert not sent
    clock[0] += 73 * 3600
    if kind == 'mail':
        assert h.expire([row], clock[0]) == []
        path.write_text('')
    else:
        with patch.object(h, 'roads', return_value=['socket']), patch.object(h.time, 'time', return_value=clock[0]), contextlib.redirect_stdout(io.StringIO()):
            assert h.cmd_subs({'fulfil': True, 'json': True}) == 3
        assert h.read_subs() == []
    reads = c.hail_reads()
    assert reads[sid]['report_fail'] == int(clock[0])
    assert reads[sid]['fails'] == [] and reads[sid]['last_at'] == 0
    assert c.gone_why(helmlib.state(pid)['charterers'][0], reads, sent=c.read_sent()) is None
    c.report_pass()
    assert sent == [sid]
    sent.clear()
    c.report_pass()
    assert not sent
print('expiry: mailbox and subscription reports retry once, without lapse evidence')

# The ordinary poll invokes renewal; a dry or explicitly scoped poll does not.
loader = importlib.machinery.SourceFileLoader('ask_renew_test', str(Path(sys.argv[1]) / 'ask'))
a = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(a)
class StopPoll(BaseException):
    pass
for dry, repos, expected in ((False, None, 1), (True, None, 0), (False, ['fixture'], 0)):
    order = []
    with patch.object(c, 'poll_renew', side_effect=lambda d: order.append('renew') or []) as renew, \
         patch.object(a, 'poll_jobs', return_value=([], [])), \
         patch.object(a, 'run_jobs', side_effect=lambda *args: order.append('delivery')), \
         patch.object(a, 'memo', side_effect=StopPoll):
        try:
            a.cmd_poll(type('Args', (), {'dry_run': dry, 'repos': repos})())
        except StopPoll:
            pass
        assert renew.call_count == expected
        assert order == ['delivery'] + (['renew'] if expected else [])
print('poll wiring: ordinary only, after the delivery jobs')
PY
check "$(python3 "$T/s4_delivery.py" "$B" "$HM" "$T" 2>&1)" "quiet roads: renew without reports, then report change and question targets survive
renewal guards: ended, unknown, foreign, unread and unattended callers renew nothing
release: live host drops the record and does not rejoin
fleet identity: a quiet socket charter survives with a different physical host name
yard budgets: a stalled yard does not block a healthy one; a cut poll resumes with the untried yard
replacement PRs: retained task and digest PRs update only for the current branch tip, then stay quiet
expiry: mailbox and subscription reports retry once, without lapse evidence
poll wiring: ordinary only, after the delivery jobs" "S4 delivery regressions: host-side live renewal on all lapsing roads and real queued-report expiry"
}
if [ "${1:-}" = --overhead-fixes ]; then
  overhead_fixes
  exit $(( fails > 0 ))
fi
"$HM" ship demo --id c1 --repo regatta > /dev/null; "$HM" task c1 work --branch claude/x/2026-11-04-demo > /dev/null
"$HM" ship other --id c2 --repo regatta > /dev/null; "$HM" task c2 work --branch claude/x/2026-11-04-other > /dev/null
"$HM" ship done --id c3 --repo regatta > /dev/null; "$HM" task c3 work --branch claude/x/2026-11-04-done > /dev/null
"$HM" ship guarded --id c4 --repo transcripts > /dev/null; "$HM" task c4 work > /dev/null
join() { "$HM" charter --join "$@" > /dev/null; }
join c1 c2 --by sess-a --from laptop --road mailbox; join c1 --by sess-b --from testhost; join c3 --by sess-a --from laptop --road mailbox
join c4 --by sess-g --from laptop
"$HM" report c3 --task work --status launched > /dev/null
calls() { [ -f "$HAIL_CALLS" ] && python3 -c 'import json, sys; [print(json.dumps(json.loads(l), sort_keys=True)) for l in open(sys.argv[1])]' "$HAIL_CALLS"; }
cat > "$T/run.py" <<'PY'
import json, os, sys, time
sys.path.insert(0, sys.argv[1])
import helmlib, charterlib
mode = sys.argv[2]
if mode == "pass":
    print("\n".join(charterlib.report_pass(dry=sys.argv[3] == "dry")))
elif mode == "gone":
    print([(r["session"], r["why"]) for r in helmlib.state("c3")["charterers_gone"]])
elif mode == "live":
    print(sorted((p, [r["session"] for r in helmlib.state(p)["charterers"]]) for p in helmlib.list_plans()))
PY
py() { python3 "$T/run.py" "$B" "$@"; }

echo "the report pass"
out=$(py pass dry)
check "$(printf '%s\n' "$out" | grep -c 'would hail')" "2" "dry: sess-a and sess-b are each to be hailed, once (sess-a charters two live ships)"
check "$(calls | wc -l | tr -d ' ')" "0" "  dry calls nothing"
check "$(printf '%s\n' "$out" | grep -c 'would leave')" "1" "  the launched ship's charterer would leave"
check "$(printf '%s\n' "$out" | grep -c 'guarded repo not hailed')" "1" "  a ship of a guarded repo is counted and never named"
out=$(STALLS_DEADLINE=$(( $(date +%s) + 10 )) py pass act)
check "$(printf '%s\n' "$out" | grep -c 'skipped telling sess-a@laptop c3 has ended')/$(calls | wc -l | tr -d ' ')/$(py live | grep -o "('c3', [^)]*)")" \
  "1/0/('c3', ['sess-a'])" "a pass out of time tells no end and leaves no charter: the next pass tells, then leaves"
rm -f "$HAIL_CALLS"
out=$(py pass act)
check "$(calls | grep -c '"report"')" "2" "one report per charterer session, not per ship (the guarded and the ended ship: none)"
check "$(calls | python3 -c 'import json, sys; print(sorted((d["ref"], d["host"], d["kind"], d["when"]) for d in map(json.loads, sys.stdin)))')" \
  "[('sess-a', 'laptop', 'event', 'idle'), ('sess-a', 'laptop', 'report', 'idle'), ('sess-b', 'here', 'report', 'idle')]" "  --kind report --when idle, --host the charterer's Mac (here for this one's); the ended ship's charterer one event"
check "$(calls | python3 -c 'import json, sys; print([d["text"][:26] for d in map(json.loads, sys.stdin) if d["kind"] == "event"])')" \
  "['ended: c3 — every step end']" "  the ship's end is its charterer's last word (S6): one --kind event before the leave, stamped"
check "$(printf '%s\n' "$out" | grep -c 'told sess-a@laptop c3 has ended: delivered')" "1" "  said in the pass's account"
check "$(calls | python3 -c 'import json, sys; d = [json.loads(l) for l in sys.stdin if "sess-a" in l and "\"report\"" in l][0]; print(d["text"].count("c1: 1 step — "), d["text"].count("c2: 1 step — "), "c3" in d["text"], "c4" in d["text"], len(d["text"]) <= 380)')" \
  "1 1 False False True" "  sess-a's one line sums up both open ships by id, the ended and the guarded ship in none"
check "$(py live)" "[('c1', ['sess-a', 'sess-b']), ('c2', ['sess-a']), ('c3', []), ('c4', ['sess-g'])]" \
  "the ended ship's charterer left (the leave only: no join or renewal from a tick), the guarded ship's charter untouched"
check "$(py gone)" "[('sess-a', 'ended')]" "  its leave's why is ended"

echo "hail's verdicts and the mailbox's ended"
"$HM" report c1 --task work --status running > /dev/null
rm -f "$HAIL_CALLS"; echo '{"sess-a": "refused", "sess-b": "refused"}' > "$HAIL_VERDICTS"
out=$(py pass act)
check "$(printf '%s\n' "$out" | grep -c 'hailed sess-a@laptop: refused')" "1" "a refused hail is a line, the charter kept"
check "$(py live | grep -c "'c1', \['sess-a'")" "1" "  nothing leaves on a refusal"
python3 - "$B" "$MEMO_STATE_DIR/hail.jsonl" <<'PY'
import json, sys, time
sys.path.insert(0, sys.argv[1])
import helmlib
# the mailbox logged sess-a ended just now: after its last renewal
open(sys.argv[2], "a").write("torn line\n" + json.dumps({"road": "mailbox", "verdict": "ended", "target": "sess-a", "host": "laptop", "at": int(time.time()) + 5}) + "\n")
PY
echo '{}' > "$HAIL_VERDICTS"
rm -f "$HAIL_CALLS"; out=$(py pass act)
check "$(py live)" "[('c1', ['sess-b']), ('c2', []), ('c3', []), ('c4', ['sess-g'])]" "an ended read in hail.jsonl (a torn line before it) leaves every ship the session chartered"
check "$(calls | python3 -c 'import json, sys; print([d["ref"] for d in map(json.loads, sys.stdin)])')" "['sess-b']" "  and it is hailed no more"
python3 - "$MEMO_STATE_DIR/hail.jsonl" <<'PY'
import json, sys, time
open(sys.argv[1], "a").write(json.dumps({"road": "mailbox", "verdict": "ended", "target": "sess-b", "host": "testhost", "at": 5}) + "\n")
PY
rm -f "$HAIL_CALLS"; py pass act > /dev/null
check "$(py live | grep -c "sess-b")" "1" "an ended row older than the charter's last renewal is stale: sess-b stays"
"$HM" report c1 --task work --status planned > /dev/null
rm -f "$HAIL_CALLS"; out=$(STALLS_DEADLINE=$(( $(date +%s) + 10 )) py pass act)
check "$(printf '%s\n' "$out" | grep -c 'cut short')/$(calls | wc -l | tr -d ' ')" "1/0" "with less of the tick's kill time left than a hail may take: no hail, said, the rest next pass"
echo '{"road":"mailbox","kind":"report","target":"sess-b","frame":"HAIL report from a script on testhost — c1: 1 step — 1 planned","state":"waiting"}' > "$MEMO_STATE_DIR/hail-mailbox.jsonl"
rm -f "$HAIL_CALLS"; out=$(py pass act)
check "$(printf '%s\n' "$out" | grep -c 'sess-b@testhost has a report waiting')/$(calls | wc -l | tr -d ' ')" "1/0" "a report still queued in hail for a session: not queued again (hail only appends), said"
rm -f "$MEMO_STATE_DIR/hail-mailbox.jsonl"
echo '{}' > "$HAIL_VERDICTS"

echo "the rule and the fault lines"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import helmlib; print(helmlib.CHARTER_SEES_END, helmlib.charter_lapses("mailbox"), helmlib.charter_lapses("socket"))' "$B")" \
  "('mailbox',) False True" "CHARTER_SEES_END names the mailbox only: the socket road and the rest still lapse"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import charterlib as c; print([c.fault(l) for l in ("charters: hailed ab@x: refused", "charters: hailed ab@x: queued", "charters: left ab c3 (the ship has ended)", "charters: skipped — hail not installed (wharf-runs)", "charters: none this pass — the fence", "charters: a ship did not read (OSError)", "charters: 2 ship(s) of a guarded repo not hailed", "charters: told ab@x c3 has ended: refused", "charters: told ab@x c3 has ended: queued")])' "$B")" \
  "[True, False, False, False, True, True, False, True, False]" "fault(): a hail that did not go, a pass or ship that did not read, a held pass: the launchd log; skipped and the rest are not"

echo "the charterer rung"
join c1 c2 --by sess-c --from laptop --road mailbox   # sess-a has left them by now: a third session charters both
cat > "$T/rung.py" <<'PY'
import importlib.machinery, importlib.util, json, sys, time
sys.path.insert(0, sys.argv[1])
import helmlib, charterlib
spec = importlib.util.spec_from_loader("askcli", importlib.machinery.SourceFileLoader("askcli", sys.argv[1] + "/ask"))
ask = importlib.util.module_from_spec(spec); spec.loader.exec_module(ask)
helmlib.append_event("c1", {"t": time.time(), "task": "work", "ask": "docs/x.md#D1", "summary": "pick one", "reversible": "yes", "recommended": "A"})
msg = {"kind": "ask", "plan": "c1", "block": "work", "key": ["testhost", "c1", "docs/x.md#D1"], "guarded": False,
       "title": "demo/work on testhost: docs/x.md#D1 for the owner"}
print(ask.rung_road("charterer"), charterlib.road(msg), charterlib.road(dict(msg, plan="c2", block="work")), charterlib.road(dict(msg, plan="c3")),
      charterlib.road(dict(msg, plan="c4", guarded=True)), charterlib.road(dict(msg, plan="nosuch")))
n = ask.push("charterer", msg["title"], "body", msg=msg)
print(n["road"], n["said"])
print(ask.push("charterer", "t", "b")["road"], ask.push("charterer", "t", "b", msg=dict(msg, plan="c3"))["road"])
print(ask.withdraw("charterer", {"kind": "ask", "plan": "c1", "key": msg["key"], "title": msg["title"], "guarded": False}))
print(ask.withdraw("charterer", {"plan": "c3", "key": msg["key"], "guarded": False}), ask.withdraw("banner", {}))
PY
rm -f "$HAIL_CALLS"
check "$(python3 "$T/rung.py" "$B")" "(True, None) (True, None) (True, None) (False, 'charterer: no session charters this ship') (False, 'charterer: no session charters this ship') (False, 'charterer: the ship did not read (FileNotFoundError)')
charterer hailed 2 of 2 charterers
none none
told 2 of 2 charterers it is settled
None None" "road: a ship with a charterer; none for an ended ship (its charterers left), a guarded or a missing one; push hails each charterer; withdraw tells each it is settled"
check "$(calls | python3 -c 'import json, sys; print(sorted((d["ref"], d["kind"], d.get("about")) for d in map(json.loads, sys.stdin)))')" \
  "[('sess-b', 'ask', 'regatta:claude/x/2026-11-04-demo:docs/x.md#D1'), ('sess-b', 'event', None), ('sess-c', 'ask', 'regatta:claude/x/2026-11-04-demo:docs/x.md#D1'), ('sess-c', 'event', None)]" \
  "  the question as --kind ask --about REPO:BRANCH:DOC#Dn, the settled word as an event with none"
check "$(calls | python3 -c 'import json, sys; print([d["text"] for d in map(json.loads, sys.stdin)][0])')" \
  "c1: demo/work on testhost: docs/x.md#D1 for the owner — Reversible: yes — Recommended: A" "  the ask's text leads with its ship's id (the --answer road's PLAN), then the title, Reversible and Recommended, never an answer"
rm -f "$HAIL_CALLS"
check "$(python3 - "$B" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import charterlib
m = {"kind": "ask", "plan": "c1", "block": "work", "title": "t"}
print([charterlib.about_of(charterlib.helmlib.state("c1"), dict(m, key=["h", "c1", r])) for r in ("docs/x.md#S4", "docs/x.md#D2b", "docs/a#b.md#D1", "docs/x.md#D2")])
PY
)" "[None, None, None, 'regatta:claude/x/2026-11-04-demo:docs/x.md#D2']" "an item hail's --about would refuse (not #D<digits>, a second #) goes without --about, never as a hail that exits with no record"
echo '{"sess-b": "unreachable", "sess-c": "refused"}' > "$HAIL_VERDICTS"
check "$(python3 - "$B" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import charterlib
n = charterlib.ask_hail({"kind": "block", "plan": "c1", "block": "work", "key": ["h", "c1", "work"], "title": "demo/work waits"})
print(n["road"], "|", n["said"])
PY
)" "none | hailed 0 of 2 charterers: sess-b unreachable (stand-in); sess-c refused (stand-in)" "no hail delivered: road none, each verdict named (the stall road tries once more, then stops)"
echo '{}' > "$HAIL_VERDICTS"

echo "the tick's pass"
cat > "$T/glue.py" <<'PY'
import json, os, sys
sys.path.insert(0, sys.argv[1])
import asklib, helmlib, stalls_tick as st
rjson, calls = os.path.join(sys.argv[2], "glue-repos.json"), os.environ["HAIL_CALLS"]
open(rjson, "w").write(json.dumps({"scopes": {"coding": {"yard": "testhost"}}}))
os.environ["CLAUDE_REPOS_JSON"] = rjson
os.environ.pop("CLAUDE_CODE_SESSION_ID", None)
# off-yard laptop: road_open is True since standing asks, yet charter_pass is yard-only and sends nothing
os.environ["PLAN_HOST"] = "laptop"
print(st.yard_here(), st.road_open(fresh=True), st.charter_pass(dry=False), os.path.exists(calls))
# standing-ask worker (--asks-only): skipped even with standing records and even when regatta/guarded is absent
os.environ["PLAN_HOST"] = "worker1"
gfile = helmlib._common().CONFIG / "regatta" / "guarded"
saved_g = gfile.read_text()
gfile.unlink()
if helmlib._sheep_gate is not None:
    old_sg = helmlib._sheep_gate._GUARDED
    helmlib._sheep_gate._GUARDED = None
try:
    t_res = st.tick(dry_run=False, peer=False, asks_only=True)
    c_worker = st.charter_pass(dry=False)
finally:
    gfile.write_text(saved_g)
    if helmlib._sheep_gate is not None:
        helmlib._sheep_gate._GUARDED = old_sg
print(asklib.standing_records_here(), t_res["charters"], c_worker, os.path.exists(calls))
# on the yard: a torn registry faults, a dry or unattended tick prints would-lines, an armed tick hails under road_lock
os.environ["PLAN_HOST"] = "testhost"
open(rjson, "w").write("{torn")
print(st.charter_pass(dry=False), st.charter_pass(dry=False, road_before=(False, "the registry")))
open(rjson, "w").write(json.dumps({"scopes": {"coding": {"yard": "testhost"}}}))
rows = st.charter_pass(dry=False, road_before=(True, None), mode_now="dry")
print(sum(1 for l in rows if l.startswith("charters: would hail")), rows[-1])
os.environ["CLAUDE_UNATTENDED"] = "1"
print(st.charter_pass(dry=False, road_before=(True, None), mode_now="armed")[-1])
del os.environ["CLAUDE_UNATTENDED"]
rows = st.charter_pass(dry=False, road_before=(True, None), mode_now="armed")
print(sorted(l.split(":")[1].split(" ")[2] for l in rows if l.startswith("charters: hailed")))
with st.road_lock() as got:
    print(got, st.charter_pass(dry=False, road_before=(True, None), mode_now="armed"))
PY
rm -f "$HAIL_CALLS"
check "$(python3 "$T/glue.py" "$B" "$T" 2>&1)" "False (True, None) [] False
True [] [] False
[\"charters: none this pass — the registry or this host's node config did not read\"] ['charters: none this pass — the registry']
2 charters: nothing called — the tick is dry
charters: nothing called — an unattended caller (CLAUDE_UNATTENDED=1)
['sess-b@testhost', 'sess-c@laptop']
True ['charters: another tick holds the stall road — none this pass']" "off-yard laptop and --asks-only workers skip charter_pass (unstubbed); on a yard, torn fences fault, dry/unattended ticks print would-lines, and armed ticks hail under road_lock"

echo "round-2 cases: control characters, a guarded ship's end, a ship that will not read"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import charterlib as c; print(repr(c.flat("a\x1b[31mb  c\x85d\u2028e\x00f")))' "$B")" "'a [31mb c d e f'" \
  "flat(): hail's control characters (CTRL_RE) become spaces, or hail refuses the session's whole report"
"$HM" report c4 --task work --status launched > /dev/null
rm -f "$HAIL_CALLS"; out=$(py pass act)
check "$(printf '%s\n' "$out" | grep -c '\bc4\b')/$(printf '%s\n' "$out" | grep -c 'left sess-g a guarded ship')" "0/1" "  and no line of the pass names the guarded ship, only that a guarded ship's charterer left"
check "$(py live | grep -o "('c4', [^)]*)")/$(calls | grep -c sess-g)" "('c4', [])/0" "a guarded ship: never hailed, but once it has ended its charterer leaves (local state, nothing travels)"
"$HM" ship torn --id c5 --repo regatta > /dev/null; "$HM" task c5 work > /dev/null; join c5 --by sess-t --from laptop --road mailbox
python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import helmlib; helmlib.append_event("c5", {"t": "noon", "task": "work", "status": "running"})' "$B"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import charterlib as c; print(c.road({"plan": "c5"}), c.ask_hail({"plan": "c5", "kind": "ask", "key": ["h", "c5", "x"]})["road"], c.settled_hail({"plan": "c5"}))' "$B")" \
  "(False, 'charterer: the ship did not read (TypeError)') none None" "a ship whose events will not read costs its own rung (road, push, withdraw), never the stall road's pass"

echo "round-4 cases (the finish review): a summary per ship, an unread ship unnamed, a mailbox charter hail cannot reach, a partial ask"
for p in c8 c9; do "$HM" ship "big-$p" --id "$p" --repo regatta > /dev/null; for b in api-surface schema-migration ui-wiring; do "$HM" task "$p" "$b" > /dev/null; done; done
join c8 c9 --by sess-z --from laptop
rm -f "$HAIL_CALLS"; py pass act > /dev/null
check "$(calls | python3 -c 'import json, sys; d = [json.loads(l) for l in sys.stdin if "sess-z" in l][0]; t = d["text"]; print("c8: 3 steps" in t, "c9: 3 steps" in t, len(t) <= 380)')" \
  "True True True" "two ships of three blocks: each named with its blocks counted, within hail's limit (one line per block would cut the second)"
"$HM" ship guarded-torn --id c6 --repo transcripts > /dev/null; "$HM" task c6 work > /dev/null; join c6 --by sess-t --from laptop
"$HM" ship lone-torn --id c7 --repo regatta > /dev/null; "$HM" task c7 work > /dev/null
python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import helmlib; [helmlib.append_event(p, {"t": "noon", "task": "work", "status": "running"}) for p in ("c6", "c7")]' "$B"
out=$(py pass dry)
check "$(printf '%s\n' "$out" | grep -c 'did not read')/$(printf '%s\n' "$out" | grep -cE '\b(c5|c6|c7)\b')" "2/0" \
  "a ship that will not read: said by class only (its guard unread), and one nobody charters says nothing"
python3 - "$B" "$MEMO_STATE_DIR/hail.jsonl" <<'PY2'
import json, sys, time
sys.path.insert(0, sys.argv[1])
import helmlib
now = time.time()
for sid in ("sess-m", "sess-n"):
    helmlib.append_event("c1", {"t": now - 2000, "charter": "chartered", "charterer": sid, "charterer_host": "laptop", "road": "mailbox"})
with open(sys.argv[2], "a") as f:
    # sess-m: no hail has gone since 25 min ago; sess-n: its report waited half an hour for an idle moment
    # (logged queued once), then one hail did not go: a run of one failure, never half an hour unreached
    for back in (1500, 1200, 900, 600, 300):   # one failed hail each pass: a run, not two stray ones
        f.write(json.dumps({"road": None, "verdict": "unreachable", "target": "sess-m", "at": int(now - back)}) + "\n")
    f.write(json.dumps({"road": "mailbox", "verdict": "queued", "target": "sess-n", "at": int(now - 1800)}) + "\n")
    for sid in ("sess-m", "sess-n"):
        f.write(json.dumps({"road": None, "verdict": "unreachable", "target": sid, "why": "no pull from laptop seen   in 24 h", "at": int(now - 10)}) + "\n")
PY2
rm -f "$HAIL_CALLS"; out=$(py pass act)
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import helmlib; print([r["session"] for r in helmlib.state("c1")["charterers"]])' "$B")" "['sess-b', 'sess-c', 'sess-n']" \
  "a mailbox charterer whose hails have not gone for CHARTER_LAPSE leaves (lapsed); one failure after a long wait does not (a U+2028 in a row splits no line)"
check "$(printf '%s\n' "$out" | grep -c 'left sess-m c1 (hail has not reached it')/$(calls | grep -c sess-m)" "1/0" "  said, and not hailed"
echo '{"sess-c": "unreachable"}' > "$HAIL_VERDICTS"; rm -f "$HAIL_CALLS"
check "$(python3 - "$B" <<'PY2'
import sys
sys.path.insert(0, sys.argv[1])
import charterlib
m = {"kind": "block", "plan": "c1", "block": "work", "key": ["h", "c1", "work"], "title": "demo/work waits"}
n = charterlib.ask_hail(dict(m, asked=[]))
print(n["road"], n["asked"], n["complete"])
n = charterlib.ask_hail(dict(m, asked=["sess-b", "sess-n"]))
print(n["road"], n["asked"], n["complete"], n["said"])
print(charterlib.ask_hail(dict(m, asked=["sess-b", "sess-c", "sess-n"]))["complete"])
PY2
)/$(calls | python3 -c 'import json, sys; print([d["ref"] for d in map(json.loads, sys.stdin)])')" \
  "charterer ['sess-b', 'sess-n'] False
none [] False hailed 0 of 1 charterers: sess-c unreachable (stand-in)
True/['sess-b', 'sess-c', 'sess-n', 'sess-c']" \
  "a partial ask: the sessions reached named, not complete; the next push hails only the rest; with everyone asked, complete"
echo '{}' > "$HAIL_VERDICTS"
check "$(CLAUDE_REPOS_JSON="$T/glue-repos.json" python3 - "$B" <<'PY2'
import sys
sys.path.insert(0, sys.argv[1])
import stalls_tick as st, charterlib
charterlib.report_pass = lambda dry=False: []
print(st.charter_pass(dry=False, road_before=(True, None), mode_now="dry"))
PY2
)" "[]" "a dry tick with no charters says nothing (the refusal only beside a line it holds back)"

echo "round-5 cases: a summary's states, a topic with ': ', the order a cut pass resumes in"
check "$(python3 - "$B" <<'PY2'
import sys, types
sys.path.insert(0, sys.argv[1])
import charterlib
fake = types.ModuleType("sendlib")
LINES = {}
fake.line = lambda pid: (LINES[pid], False)
sys.modules["sendlib"] = fake
charterlib.helmlib.load_plan = lambda pid: {"topic": "fix: the thing"}
LINES["p1"] = ["fix: the thing/b0: ended: failed: tests red", "fix: the thing/b1: ended: raised to the owner (gated on docs/x.md (D1))",
               "fix: the thing/b2: running since 05:00; lease gen 2 held by sk", "fix: the thing/b3: ended: launched #9"]
print(charterlib.ship_text("p1", {"tasks": [{"id": "b%d" % i} for i in range(4)]}))
LINES["p2"] = ["fix: the thing: no block yet; no lease"]
print(charterlib.ship_text("p2", {"tasks": []}))
PY2
)" "p1: 4 steps — 1 failed, 1 launched, 1 raised, 1 running; lease gen 2 held by sk
p2: no block yet; no lease" "a failed, a raised and a launched block are each counted as such, never all 'ended'; a topic holding ': ' never gives the state word"
check "$(python3 - "$B" "$MEMO_STATE_DIR" <<'PY2'
import os, sys
sys.path.insert(0, sys.argv[1])
import charterlib
d = os.path.join(sys.argv[2], "order"); os.makedirs(d, exist_ok=True)
os.environ.update(MEMO_STATE_DIR=d, STALLS_LOG=os.path.join(d, "stalls.jsonl"), HAIL_CALLS=os.path.join(d, "calls.jsonl"))
charterlib.late = lambda n=[0]: (n.__setitem__(0, n[0] + 1) or n[0] > 1)
charterlib.report_pass(dry=False)   # tries sess-b first, then cuts short
charterlib.late = lambda n=[0]: (n.__setitem__(0, n[0] + 1) or n[0] > 1)
rows = charterlib.report_pass(dry=True)
print([l.split(" ")[3].split("@")[0] for l in rows if l.startswith("charters: would hail")])
PY2
)" "['sess-c']" "a pass with time for one hail takes the session hailed longest ago (sess-b was hailed last): a cut pass resumes with the ones it skipped"

echo "fix-round cases: a timed-out head, another sender's hails between cut passes, a block added between reads"
cat > "$T/hail-slow" <<'PY'
#!/usr/bin/env python3
import json, os, sys, time
ref = sys.argv[1]
if ref == "sess-slow":
    time.sleep(5)
else:
    time.sleep(0.5)   # Healthy delivery deliberately outlasts the slow head's short deadline.
print(json.dumps({"verdict": "delivered", "road": "mailbox", "target": ref, "why": "stand-in"}))
PY
chmod +x "$T/hail-slow"
check "$(python3 - "$B" "$LX/helm" "$T" <<'PY2'
import json, os, subprocess, sys, time
sys.path.insert(0, sys.argv[1])
import charterlib
hm, root = sys.argv[2], os.path.join(sys.argv[3], "fix1")
from unittest.mock import patch
os.makedirs(os.path.join(root, "memo"), exist_ok=True)
os.environ.update(PLANS_DIR=os.path.join(root, "plans"), MEMO_STATE_DIR=os.path.join(root, "memo"),
                  STALLS_LOG=os.path.join(root, "stalls.jsonl"), STALLS_HAIL=os.path.join(sys.argv[3], "hail-slow"))
subprocess.run([hm, "ship", "slow-head", "--id", "f1", "--repo", "regatta"], check=True, stdout=subprocess.DEVNULL)
subprocess.run([hm, "task", "f1", "work"], check=True, stdout=subprocess.DEVNULL)
for s in ("sess-slow", "sess-p", "sess-q"):
    subprocess.run([hm, "charter", "--join", "f1", "--by", s, "--from", "testhost"], check=True, stdout=subprocess.DEVNULL)
open(os.path.join(root, "charter-tried.json"), "w").write("{torn")
hail, healthy_timeout = charterlib.hail, charterlib.HAIL_TIMEOUT
def report_hail(sid, *args, **kwargs):
    # Only the deliberate slow head gets a short deadline; healthy interpreters may start late on a busy runner.
    with patch.object(charterlib, "HAIL_TIMEOUT", 0.3 if sid == "sess-slow" else healthy_timeout):
        return hail(sid, *args, **kwargs)
charterlib.hail = report_hail
got = []
for _ in range(3):
    n = [0]
    charterlib.late = lambda n=n: (n.__setitem__(0, n[0] + 1) or n[0] > 1)
    rows = charterlib.report_pass(dry=False)
    got.append((rows[0].replace("charters: hailed ", ""), "cut short" in rows[-1]))
print(got)
PY2
)" "[('sess-slo@testhost: error — TimeoutExpired', True), ('sess-p@testhost: delivered', True), ('sess-q@testhost: delivered', True)]" \
  "a head killed at HAIL_TIMEOUT (no hail.jsonl line) moves down on the next cut pass: sess-p and sess-q are hailed"
check "$(python3 - "$B" "$LX/helm" "$T" <<'PY2'
import json, os, subprocess, sys, time
sys.path.insert(0, sys.argv[1])
import charterlib
hm, root = sys.argv[2], os.path.join(sys.argv[3], "fix2")
os.makedirs(os.path.join(root, "memo"), exist_ok=True)
os.environ.update(PLANS_DIR=os.path.join(root, "plans"), MEMO_STATE_DIR=os.path.join(root, "memo"),
                  STALLS_LOG=os.path.join(root, "stalls.jsonl"), HAIL_CALLS=os.path.join(root, "calls.jsonl"))
subprocess.run([hm, "ship", "busy-other", "--id", "f2", "--repo", "regatta"], check=True, stdout=subprocess.DEVNULL)
subprocess.run([hm, "task", "f2", "work"], check=True, stdout=subprocess.DEVNULL)
for s in ("sess-a", "sess-b", "sess-x"):
    subprocess.run([hm, "charter", "--join", "f2", "--by", s, "--from", "testhost"], check=True, stdout=subprocess.DEVNULL)
got = []
for _ in range(2):
    if _:
        subprocess.run([hm, "report", "f2", "--task", "work", "--status", "running"], check=True, stdout=subprocess.DEVNULL)
    with open(os.path.join(root, "memo", "hail.jsonl"), "a") as f:
        f.write(json.dumps({"verdict": "refused", "busy": True, "kind": "report", "target": "sess-x", "at": time.time() + 5}) + "\n")
    n = [0]
    charterlib.late = lambda n=n: (n.__setitem__(0, n[0] + 1) or n[0] > 2)
    rows = charterlib.report_pass(dry=False)
    got.append(([l.split(" ")[2].split("@")[0] for l in rows if l.startswith("charters: hailed ")], "cut short" in rows[-1]))
print(got)
PY2
)" "[(['sess-a', 'sess-b'], True), (['sess-x', 'sess-a'], True)]" \
  "another sender hailing sess-x between cut passes never pushes sess-x behind sess-a and sess-b"
check "$(python3 - "$B" "$LX/helm" "$T" <<'PY2'
import os, subprocess, sys, types
sys.path.insert(0, sys.argv[1])
import charterlib, helmlib
hm, root = sys.argv[2], os.path.join(sys.argv[3], "fix3")
os.environ["PLANS_DIR"] = os.path.join(root, "plans")
subprocess.run([hm, "ship", "demo: two", "--id", "f3", "--repo", "regatta"], check=True, stdout=subprocess.DEVNULL)
subprocess.run([hm, "task", "f3", "work"], check=True, stdout=subprocess.DEVNULL)
st = helmlib.state("f3")
subprocess.run([hm, "task", "f3", "fix"], check=True, stdout=subprocess.DEVNULL)
real = charterlib.ship_text("f3", st)
fake = types.ModuleType("sendlib"); fake.line = lambda pid: (["demo: two: unexpected"], False); sys.modules["sendlib"] = fake
odd = charterlib.ship_text("f3", st)
print(real, "|", odd)
PY2
)" "f3: 2 steps — 2 planned; no lease | f3: 1 step — 1 ?" \
  "a block added between state() and sendlib.line() on a ': ' topic gives its state (never the topic's first word), and an unmatched line gives '?'"

echo "review-round cases: confidential scope globs/paths and torn registries, lapse spans, settled withdrawals, malformed keys, mixed-case hosts"
check "$(python3 - "$B" "$LX/helm" "$T" <<'PY2'
import json, os, subprocess, sys
sys.path.insert(0, sys.argv[1])
import charterlib, helmlib, stalls_tick
hm, root = sys.argv[2], os.path.join(sys.argv[3], "fence")
os.makedirs(os.path.join(root, "memo"), exist_ok=True)
rjson, calls = os.path.join(root, "repos.json"), os.path.join(root, "calls.jsonl")
os.environ.update(PLANS_DIR=os.path.join(root, "plans"), MEMO_STATE_DIR=os.path.join(root, "memo"),
                  STALLS_LOG=os.path.join(root, "stalls.jsonl"), HAIL_CALLS=calls, CLAUDE_REPOS_JSON=rjson)
open(rjson, "w").write(json.dumps({
    "repos": {"demo": {}},
    "scopes": {"vault": {"repos": ["client-*", "/srv/vault/deal"], "confidential": True, "yard": "testhost"}}
}))
for pid, repo in (("open1", "demo"), ("sec-glob", "client-acme"), ("sec-path", "/srv/vault/deal"), ("sec-task", "demo")):
    subprocess.run([hm, "ship", pid, "--id", pid, "--repo", repo], check=True, stdout=subprocess.DEVNULL)
    subprocess.run([hm, "task", pid, "work"] + (["--repo", "client-acme"] if pid == "sec-task" else []),
                   check=True, stdout=subprocess.DEVNULL)
    subprocess.run([hm, "charter", "--join", pid, "--by", "sess-f", "--from", "laptop"], check=True, stdout=subprocess.DEVNULL)
print(stalls_tick.road_open(fresh=True), [charterlib.fenced(helmlib.state(p)) for p in ("open1", "sec-glob", "sec-path", "sec-task")])
rows = charterlib.report_pass(dry=False)
ask_glob = charterlib.ask_hail({"plan": "sec-glob", "block": "work", "kind": "block", "key": ["testhost", "sec-glob", "work"], "title": "Secret block waiting"})
sent = [json.loads(l)["text"] for l in open(calls)]
print(rows, ask_glob["road"], len(sent), any(x in sent[0] for x in ("sec-glob", "sec-path", "sec-task")))
for bad in ("{torn", json.dumps({"repos": {}, "scopes": {"vault": {"repos": "client-*", "confidential": True}}})):
    open(rjson, "w").write(bad)
    os.remove(calls) if os.path.exists(calls) else None
    print(charterlib.fenced(helmlib.state("open1")), charterlib.report_pass(dry=False), os.path.exists(calls))
PY2
)" "(True, None) [False, True, True, True]
['charters: 3 ship(s) of a guarded repo not hailed', 'charters: hailed sess-f@laptop: delivered'] none 1 False
True ['charters: 4 ship(s) whose fence could not tell: none of their charterers hailed or lapsed this pass'] False
True ['charters: 4 ship(s) whose fence could not tell: none of their charterers hailed or lapsed this pass'] False" \
  "fenced(): confidential scope globs and paths outside repos.json['repos'] (on ship or block), torn JSON and malformed confidential repos all fail closed (the last two as a fence that could not tell)"
cat > "$T/fence_node.py" <<'PY'
import json, os, subprocess, sys, time
sys.path.insert(0, sys.argv[1])
import charterlib, helmlib
hm, root = sys.argv[2], os.path.join(sys.argv[3], "fence-node")
os.makedirs(os.path.join(root, "memo"), exist_ok=True)
cfg = helmlib._common().CONFIG
rjson, calls = os.path.join(root, "repos.json"), os.path.join(root, "calls.jsonl")
os.environ.update(PLANS_DIR=os.path.join(root, "plans"), MEMO_STATE_DIR=os.path.join(root, "memo"),
                  STALLS_LOG=os.path.join(root, "stalls.jsonl"), HAIL_CALLS=calls, CLAUDE_REPOS_JSON=rjson)
# empty regatta/guarded on a dedicated confidential node (sec-agent), repo-less ship sec1
gfile = cfg / "regatta" / "guarded"
saved_g = gfile.read_text()
gfile.write_text("")
if helmlib._sheep_gate is not None:
    old_sg = helmlib._sheep_gate._GUARDED
    helmlib._sheep_gate._GUARDED = ()
node_dir = cfg / "wharf-runs" / "node"
nodes_dir = cfg / "wharf-runs" / "nodes"
try:
    node_dir.mkdir(parents=True, exist_ok=True)
    (node_dir / "scope").write_text("vault\n")
    open(rjson, "w").write(json.dumps({"repos": {"demo": {}}, "scopes": {"vault": {"repos": ["sec"], "yard": "sec-agent", "confidential": True}}}))
    os.environ["PLAN_HOST"] = "sec-agent"
    subprocess.run([hm, "ship", "vault deal", "--id", "sec1"], check=True, stdout=subprocess.DEVNULL)
    subprocess.run([hm, "task", "sec1", "t1"], check=True, stdout=subprocess.DEVNULL)
    helmlib.append_event("sec1", {"t": time.time(), "task": "t1", "ask": "docs/deal.md#D1", "summary": "pick"})
    subprocess.run([hm, "charter", "--join", "sec1", "--by", "sess-ext", "--from", "laptop", "--road", "mailbox"], check=True, stdout=subprocess.DEVNULL)
    st_sec = helmlib.state("sec1")
    print(helmlib.guard_unread(fresh=True), st_sec.get("repo"), charterlib.fenced(st_sec))
    r_pass = charterlib.report_pass(dry=False)
    r_ask = charterlib.ask_hail({"plan": "sec1", "block": "t1", "kind": "ask", "key": ["sec-agent", "sec1", "docs/deal.md#D1"], "title": "vault deal/t1: docs/deal.md#D1"})
    r_set = charterlib.settled_hail({"plan": "sec1", "block": "t1", "kind": "ask", "key": ["sec-agent", "sec1", "docs/deal.md#D1"], "title": "vault deal/t1: docs/deal.md#D1"})
    print(r_pass, r_ask["road"], r_set, os.path.exists(calls))
    # <scope>-agent without wharf-runs/node/scope, repo-less ship on shared confidential yard vs open-only yard, held folder, bad yard
    (node_dir / "scope").unlink()
    os.environ["PLAN_HOST"] = "vault-agent"
    f_name = charterlib.fenced(st_sec)
    os.environ["PLAN_HOST"] = "testhost"
    open(rjson, "w").write(json.dumps({"repos": {"demo": {}}, "scopes": {"vault": {"repos": ["sec"], "yard": "testhost", "confidential": True}}}))
    f_shared_yard = charterlib.fenced(st_sec)
    open(rjson, "w").write(json.dumps({"repos": {"demo": {}}, "scopes": {"coding": {"repos": ["demo"], "yard": "testhost"}, "vault": {"repos": ["sec"], "yard": "vault-agent", "confidential": True}}}))
    f_open_yard = charterlib.fenced(st_sec)
    (nodes_dir / "vnode").mkdir(parents=True, exist_ok=True)
    (nodes_dir / "vnode" / "scope").write_text("vault\n")   # held: no ssh key
    f_held_repoless = charterlib.fenced(st_sec)
    os.environ["PLAN_HOST"] = "vnode-agent"
    f_held_agent = charterlib.fenced({"repo": "demo", "tasks": [{"id": "t1", "repo": "demo"}]})
    (nodes_dir / "vnode" / "scope").unlink(); (nodes_dir / "vnode").rmdir()
    os.environ["PLAN_HOST"] = "testhost"
    open(rjson, "w").write(json.dumps({"repos": {"demo": {}}, "scopes": {"vault": {"repos": ["sec"], "yard": 123, "confidential": True}}}))
    f_bad_yard = charterlib.fenced(st_sec)
    print(f_name, f_shared_yard, f_open_yard, f_held_repoless, f_held_agent, f_bad_yard)
finally:
    gfile.write_text(saved_g)
    if helmlib._sheep_gate is not None:
        helmlib._sheep_gate._GUARDED = old_sg
    for p in (node_dir / "scope", nodes_dir / "vnode" / "scope"):
        if p.exists():
            p.unlink()
    for d in (node_dir, nodes_dir / "vnode", nodes_dir):
        if d.exists():
            try:
                d.rmdir()
            except OSError:
                pass
PY
check "$(python3 "$T/fence_node.py" "$B" "$LX/helm" "$T" 2>&1)" "False None True
['charters: 1 ship(s) of a guarded repo not hailed'] none None False
True True False True True True" \
  "fenced(): repo-less ships on a confidential node or confidential yard (and held/malformed node or yard configs) fail closed, while an open-only yard stays open"
check "$(python3 - "$B" "$LX/helm" "$T" <<'PY2'
import json, os, subprocess, sys, time
sys.path.insert(0, sys.argv[1])
import charterlib, helmlib
hm, root = sys.argv[2], os.path.join(sys.argv[3], "lapse2")
os.makedirs(os.path.join(root, "memo"), exist_ok=True)
calls = os.path.join(root, "calls.jsonl")
os.environ.update(PLANS_DIR=os.path.join(root, "plans"), MEMO_STATE_DIR=os.path.join(root, "memo"),
                  STALLS_LOG=os.path.join(root, "stalls.jsonl"), HAIL_CALLS=calls)
subprocess.run([hm, "ship", "lapse-ship", "--id", "ls1", "--repo", "regatta"], check=True, stdout=subprocess.DEVNULL)
subprocess.run([hm, "task", "ls1", "work"], check=True, stdout=subprocess.DEVNULL)
now = time.time()
for sid in ("sess-one", "sess-busy", "sess-rejoin", "sess-span"):
    helmlib.append_event("ls1", {"t": now - 1000, "charter": "chartered", "charterer": sid, "charterer_host": "laptop", "road": "mailbox"})
with open(os.path.join(root, "memo", "hail-mailbox.jsonl"), "w") as f:
    for sid in ("sess-one", "sess-busy", "sess-rejoin"):
        f.write(json.dumps({"road": "mailbox", "kind": "report", "target": sid, "state": "waiting",
                            "frame": "HAIL report from a script on testhost — ls1: 1 step — 1 planned"}) + "\n")
with open(os.path.join(root, "memo", "hail.jsonl"), "w") as f:
    # sess-one: queued, then a single failure followed by >15 min of silence
    f.write(json.dumps({"road": "mailbox", "verdict": "queued", "target": "sess-one", "at": int(now - 995)}) + "\n")
    f.write(json.dumps({"road": None, "verdict": "unreachable", "target": "sess-one", "at": int(now - 990)}) + "\n")
    # sess-busy: --when now busy refusals and 72 h TTL expirations spanning >15 min
    for dt in (990, 10):
        f.write(json.dumps({"road": "socket", "verdict": "refused", "busy": True, "why": "target is busy", "target": "sess-busy", "at": int(now - dt)}) + "\n")
        f.write(json.dumps({"road": "mailbox", "verdict": "unreachable", "why": "expired after 72 h unsent", "target": "sess-busy", "at": int(now - dt + 2)}) + "\n")
    # sess-rejoin: pre-renewal failure at now - 1100, rejoined at now - 1000, first post-renewal failure at now - 5
    f.write(json.dumps({"road": None, "verdict": "unreachable", "target": "sess-rejoin", "at": int(now - 1100)}) + "\n")
    f.write(json.dumps({"road": None, "verdict": "unreachable", "target": "sess-rejoin", "at": int(now - 5)}) + "\n")
    # sess-span: post-renewal failures spanning > CHARTER_LAPSE
    for back in (950, 700, 450, 200):   # one failed hail each pass: a run of failures, not two stray ones
        f.write(json.dumps({"road": None, "verdict": "unreachable", "target": "sess-span", "at": int(now - back)}) + "\n")
    f.write(json.dumps({"road": None, "verdict": "unreachable", "target": "sess-span", "at": int(now - 10)}) + "\n")
rows = charterlib.report_pass(dry=False)
st = helmlib.state("ls1")
print([r["session"] for r in st["charterers"]], [(r["session"], r["why"]) for r in st["charterers_gone"]], any("left sess-spa ls1" in l for l in rows))
PY2
)" "['sess-one', 'sess-busy', 'sess-rejoin'] [('sess-span', 'lapsed')] True" \
  "gone_why()/hail_reads(): single failure + silence, busy refusals, 72 h expirations and pre-renewal failures never evict; post-renewal failures spanning CHARTER_LAPSE do"
check "$(python3 - "$B" "$LX/helm" "$T" <<'PY2'
import json, os, subprocess, sys, time
sys.path.insert(0, sys.argv[1])
import charterlib, helmlib
hm, root = sys.argv[2], os.path.join(sys.argv[3], "settled")
os.makedirs(os.path.join(root, "memo"), exist_ok=True)
calls = os.path.join(root, "calls.jsonl")
os.environ.update(PLANS_DIR=os.path.join(root, "plans"), MEMO_STATE_DIR=os.path.join(root, "memo"),
                  STALLS_LOG=os.path.join(root, "stalls.jsonl"), HAIL_CALLS=calls)
subprocess.run([hm, "ship", "demo", "--id", "sw1", "--repo", "regatta"], check=True, stdout=subprocess.DEVNULL)
subprocess.run([hm, "task", "sw1", "work"], check=True, stdout=subprocess.DEVNULL)
helmlib.append_event("sw1", {"t": time.time(), "task": "work", "ask": "docs/d.md#D1", "summary": "pick"})
subprocess.run([hm, "charter", "--join", "sw1", "--by", "sessmbx12345", "--from", "laptop", "--road", "mailbox"], check=True, stdout=subprocess.DEVNULL)
with open(os.path.join(root, "memo", "hail-mailbox.jsonl"), "w") as f:
    f.write(json.dumps({"kind": "event", "target": "sessmbx12345", "state": "waiting",
                        "frame": "HAIL event from a script on testhost — settled: docs/d.md#D1 — answered; nothing to answer"}) + "\n")
    f.write(json.dumps({"kind": "report", "target": "sessmbx12345", "state": "waiting",
                        "frame": "HAIL report from a script on testhost — settled: docs/d.md#D1 — answered; nothing to answer"}) + "\n")
    f.write(json.dumps({"kind": "report", "target": "sessmbx12345", "state": "waiting",
                        "frame": "HAIL report from session abcd1234 — another sender's note"}) + "\n")
w_ask = charterlib.settled_hail({"plan": "sw1", "kind": "ask", "key": ["testhost", "sw1", "docs/d.md#D1"], "title": "demo/work: docs/d.md#D1"})
w_blk = charterlib.settled_hail({"plan": "sw1", "block": "work", "kind": "block", "key": ["testhost", "sw1", "work"],
                                 "title": "demo/work on testhost: waits on the owner (person's)"})
rows = charterlib.report_pass(dry=False)
for bad in ({"plan": "sw1", "block": "work", "kind": "ask", "key": ["sw1"], "title": "Q?"},
            {"plan": "sw1", "block": "work", "kind": "ask", "title": "Q?"},
            {"plan": "sw1", "block": "work", "kind": "ask", "key": 123, "title": "Q?"}):
    assert charterlib.ask_hail(bad)["road"] == "charterer"
    assert charterlib.settled_hail(bad) == "told 1 of 1 charterers it is settled"
sent = [json.loads(l) for l in open(calls)]
print(w_ask == w_blk == "told 1 of 1 charterers it is settled", charterlib.waiting_reports(), rows)
print([(d["kind"], d["text"]) for d in sent[:4]])
PY2
)" "True set() ['charters: hailed sessmbx1@laptop: delivered']
[('event', 'settled: docs/d.md#D1 — answered; nothing to answer'), ('event', \"settled: demo/work on testhost: waits on the owner (person's) — cleared; nothing waiting\"), ('report', 'sw1: 1 step — 1 planned; no lease; 1 question open'), ('ask', 'sw1: Q? — Reversible: unmarked — Recommended: none')]" \
  "settled_hail() sends --kind event (never suppressing report_pass), formats block titles cleanly, and malformed/missing keys never raise"
check "$(python3 - "$B" "$LX/helm" "$T" <<'PY2'
import json, os, subprocess, sys, time
sys.path.insert(0, sys.argv[1])
import charterlib, helmlib
hm, root = sys.argv[2], os.path.join(sys.argv[3], "hosts")
os.makedirs(os.path.join(root, "memo"), exist_ok=True)
calls = os.path.join(root, "calls.jsonl")
os.environ.update(PLANS_DIR=os.path.join(root, "plans"), MEMO_STATE_DIR=os.path.join(root, "memo"),
                  STALLS_LOG=os.path.join(root, "stalls.jsonl"), HAIL_CALLS=calls, PLAN_HOST="testhost")
subprocess.run([hm, "ship", "host-case", "--id", "hc1", "--repo", "regatta"], check=True, stdout=subprocess.DEVNULL)
subprocess.run([hm, "task", "hc1", "work"], check=True, stdout=subprocess.DEVNULL)
subprocess.run([hm, "charter", "--join", "hc1", "--by", "sessloc1", "--from", "Testhost"], check=True, stdout=subprocess.DEVNULL)
subprocess.run([hm, "charter", "--join", "hc1", "--by", "sessrem1", "--from", "Laptop"], check=True, stdout=subprocess.DEVNULL)
# pre-existing mixed-case event row also normalized in charterlib.hail()
helmlib.append_event("hc1", {"t": time.time(), "charter": "chartered", "charterer": "sessraw1", "charterer_host": "Laptop"})
helmlib.append_event("hc1", {"t": time.time(), "charter": "chartered", "charterer": "sessraw2", "charterer_host": "Testhost"})
stored = [(r["session"], r["host"]) for r in helmlib.state("hc1")["charterers"][:2]]
rows = charterlib.report_pass(dry=False)
sent = sorted((d["ref"], d["host"]) for d in (json.loads(l) for l in open(calls)))
print(stored, all(": delivered" in l for l in rows), sent)
PY2
)" "[('sessloc1', 'testhost'), ('sessrem1', 'laptop')] True [('sessloc1', 'here'), ('sessraw1', 'laptop'), ('sessraw2', 'here'), ('sessrem1', 'laptop')]" \
  "mixed-case --from is stored lowercase by helm charter and normalized to here/lowercase by charterlib.hail()"

echo "landing fix-round cases: a mailbox charter the pass never hails, a mailbox row its Mac never pulls"
check "$(python3 - "$B" "$LX/helm" "$T" <<'PY2'
import json, os, subprocess, sys, time
sys.path.insert(0, sys.argv[1])
import charterlib, helmlib
hm, root = sys.argv[2], os.path.join(sys.argv[3], "unhailed")
os.makedirs(os.path.join(root, "memo"), exist_ok=True)
os.environ.update(PLANS_DIR=os.path.join(root, "plans"), MEMO_STATE_DIR=os.path.join(root, "memo"),
                  STALLS_LOG=os.path.join(root, "stalls.jsonl"), HAIL_CALLS=os.path.join(root, "calls.jsonl"))
for pid, repo in (("gu1", "transcripts"), ("un1", "regatta")):
    subprocess.run([hm, "ship", "s-" + pid, "--id", pid, "--repo", repo], check=True, stdout=subprocess.DEVNULL)
    subprocess.run([hm, "task", pid, "work"], check=True, stdout=subprocess.DEVNULL)
now = time.time()
for pid, sid, dt in (("gu1", "sess-gold", 1000), ("gu1", "sess-gnew", 100), ("un1", "sess-nold", 1000), ("un1", "sess-nnew", 100)):
    helmlib.append_event(pid, {"t": now - dt, "charter": "chartered", "charterer": sid, "charterer_host": "laptop", "road": "mailbox"})
guarded = charterlib.report_pass(dry=False)
os.environ["STALLS_HAIL"] = os.path.join(root, "no-hail")
nohail = charterlib.report_pass(dry=False)
print(sorted(r["session"] for p in ("gu1", "un1") for r in helmlib.state(p)["charterers"]),
      sorted((r["session"], r["why"]) for p in ("gu1", "un1") for r in helmlib.state(p)["charterers_gone"]),
      sum("gu1" in l for l in guarded + nohail), nohail[-1])
PY2
)" "['sess-gnew', 'sess-nnew'] [('sess-gold', 'lapsed'), ('sess-nold', 'lapsed')] 0 charters: skipped — hail not installed (wharf-runs)" \
  "a mailbox charter of a guarded ship, or with hail not installed, lapses CHARTER_LAPSE after its renewal (never hailed, so hail logs nothing); a newer one stays; the guarded ship is never named"
check "$(python3 - "$B" "$LX/helm" "$T" <<'PY2'
import json, os, subprocess, sys, time
sys.path.insert(0, sys.argv[1])
import charterlib, helmlib
hm, root = sys.argv[2], os.path.join(sys.argv[3], "unpulled")
os.makedirs(os.path.join(root, "memo"), exist_ok=True)
calls = os.path.join(root, "calls.jsonl")
os.environ.update(PLANS_DIR=os.path.join(root, "plans"), MEMO_STATE_DIR=os.path.join(root, "memo"),
                  STALLS_LOG=os.path.join(root, "stalls.jsonl"), HAIL_CALLS=calls)
subprocess.run([hm, "ship", "s-mb", "--id", "mb1", "--repo", "regatta"], check=True, stdout=subprocess.DEVNULL)
subprocess.run([hm, "task", "mb1", "work"], check=True, stdout=subprocess.DEVNULL)
now, H = time.time(), 3600
# sess-off: its Mac last pulled 26 h ago, a report and later an ask wait for it (each with the queued line hail logs for it);
# sess-nap: a laptop asleep 80 minutes; sess-on: a Mac that pulls (stamped hourly), its session busy;
# sess-new: joined after its row was written
rows = (("sess-off", "laptop", 25 * H), ("sess-off", "laptop", 2 * H), ("sess-nap", "napper", 80 * 60),
        ("sess-on", "studio", 25 * H), ("sess-new", "laptop", 25 * H), ("sess-dlv", "laptop", 25 * H))
for sid, host, joined in (("sess-off", "laptop", 30 * H), ("sess-nap", "napper", 30 * H), ("sess-on", "studio", 30 * H),
                          ("sess-new", "laptop", 60), ("sess-dlv", "laptop", 30 * H)):
    helmlib.append_event("mb1", {"t": now - joined, "charter": "chartered", "charterer": sid, "charterer_host": host, "road": "mailbox"})
frame = "HAIL report from a script on testhost — mb1: 1 step — 1 planned"
with open(os.path.join(root, "memo", "hail-mailbox.jsonl"), "w") as f, open(os.path.join(root, "memo", "hail.jsonl"), "w") as g:
    for i, (sid, host, dt) in enumerate(rows):
        kind = "ask" if i == 1 else "report"
        f.write(json.dumps({"id": "r%d" % i, "at": int(now - dt), "host": host, "target": sid, "kind": kind,
                            "frame": frame.replace("report", kind), "from": "testhost", "state": "waiting"}) + "\n")
        g.write(json.dumps({"road": "mailbox", "verdict": "queued", "target": sid, "kind": kind, "at": int(now - dt + 1)}) + "\n")
    # sess-dlv: an ask ssh delivered after its row was written (hail queues a row only while ssh fails)
    g.write(json.dumps({"road": "socket", "verdict": "delivered", "target": "sess-dlv", "kind": "ask", "at": int(now - 20 * H)}) + "\n")
with open(os.path.join(root, "memo", "hail-mailbox-pulls.json"), "w") as f:
    json.dump({"laptop": int(now - 26 * H), "napper": int(now - 80 * 60 - 3500), "studio": int(now - 3500)}, f)
out = charterlib.report_pass(dry=False)
st = helmlib.state("mb1")
print(sorted(r["session"] for r in st["charterers"]), [(r["session"], r["why"]) for r in st["charterers_gone"]],
      sum("not hailed again" in l for l in out), os.path.exists(calls))
PY2
)" "['sess-dlv', 'sess-nap', 'sess-new', 'sess-on'] [('sess-off', 'lapsed')] 4 False" \
  "a report waiting for a Mac unpulled past hail's own 24 h horizon leaves its charterer lapsed (not at the 72 h expiry), its own queued line and a later ask row no reach; a laptop asleep 80 min, a Mac that pulls, a session ssh reached after its row, or a charter newer than its row stays; none is hailed twice"
check "$(python3 - "$B" "$LX/helm" "$T" <<'PY2'
import json, os, subprocess, sys, time
sys.path.insert(0, sys.argv[1])
import charterlib, helmlib
hm, root = sys.argv[2], os.path.join(sys.argv[3], "unsure")
os.makedirs(os.path.join(root, "memo"), exist_ok=True)
os.environ.update(PLANS_DIR=os.path.join(root, "plans"), MEMO_STATE_DIR=os.path.join(root, "memo"),
                  STALLS_LOG=os.path.join(root, "stalls.jsonl"), HAIL_CALLS=os.path.join(root, "calls.jsonl"))
subprocess.run([hm, "ship", "s-op", "--id", "op1", "--repo", "regatta"], check=True, stdout=subprocess.DEVNULL)
subprocess.run([hm, "task", "op1", "work"], check=True, stdout=subprocess.DEVNULL)
helmlib.append_event("op1", {"t": time.time() - 1200, "charter": "chartered", "charterer": "sess-live", "charterer_host": "laptop", "road": "mailbox"})
st = helmlib.state("op1")
real = helmlib.guard_unread
helmlib.guard_unread = lambda fresh=False: True
out = charterlib.report_pass(dry=False)
unread = (charterlib.fence(st), [r["session"] for r in helmlib.state("op1")["charterers"]], out)
helmlib.guard_unread = real
print(charterlib.fence(st), charterlib.fence({"guarded": True, "tasks": []}), unread, charterlib.fault(out[-1]))
PY2
)" "(False, True) (True, True) ((True, False), ['sess-live'], ['charters: 1 ship(s) whose fence could not tell: none of their charterers hailed or lapsed this pass']) True" \
  "a fence that could not tell (its guard list unread) neither hails nor lapses an open ship's mailbox charterer, and says so as a fault; a guarded ship is a sure fence"

echo "framework overhead S4 (D2-B): the charter pass hails on a change only"
cat > "$T/s4_changes.py" <<'PY'
import json, os, subprocess, sys, time, types
sys.path.insert(0, sys.argv[1])
import charterlib, helmlib, leaselib, stalls_tick
hm, root = sys.argv[2], os.path.join(sys.argv[3], "s4")
os.makedirs(os.path.join(root, "memo"), exist_ok=True)
calls = os.path.join(root, "calls.jsonl")
rjson = os.path.join(root, "repos.json")
open(rjson, "w").write(json.dumps({"scopes": {"coding": {"yard": "testhost"}}}))
os.environ.update(PLANS_DIR=os.path.join(root, "plans"), MEMO_STATE_DIR=os.path.join(root, "memo"),
                  STALLS_LOG=os.path.join(root, "stalls.jsonl"), HAIL_CALLS=calls,
                  CLAUDE_REPOS_JSON=rjson, PLAN_HOST="testhost")
subprocess.run([hm, "ship", "s4-demo", "--id", "s4a", "--repo", "regatta"], check=True, stdout=subprocess.DEVNULL)
subprocess.run([hm, "task", "s4a", "b1"], check=True, stdout=subprocess.DEVNULL)
subprocess.run([hm, "task", "s4a", "b2"], check=True, stdout=subprocess.DEVNULL)
subprocess.run([hm, "charter", "--join", "s4a", "--by", "sess-s4", "--from", "laptop", "--road", "mailbox"], check=True, stdout=subprocess.DEVNULL)

def pass_calls(dry=False):
    if os.path.exists(calls):
        os.remove(calls)
    rows = charterlib.report_pass(dry=dry)
    sent = [json.loads(l)["text"] for l in open(calls)] if os.path.exists(calls) else []
    return rows, sent

# 1. Initial report goes out; next pass (dry and act) with no change sends nothing; tick restart in a fresh process also sends nothing
r1, s1 = pass_calls()
r1_dry, s1_dry = pass_calls(dry=True)
r1_agn, s1_agn = pass_calls()
restart_out = subprocess.check_output(
    [sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); import stalls_tick; print(stalls_tick.charter_pass(dry=False))", sys.argv[1]],
    text=True
).strip()
print("initial+quiet:", len(s1), r1_dry, r1_agn, restart_out, os.path.exists(os.path.join(root, "charter-reports.json")))

# 2. Block state change sends one report, then quiet; two blocks swapping states (same aggregate count: 1 planned, 1 running) also sends one report
subprocess.run([hm, "report", "s4a", "--task", "b1", "--status", "running"], check=True, stdout=subprocess.DEVNULL)
_, s_blk1 = pass_calls()
_, s_blk1_q = pass_calls()
subprocess.run([hm, "report", "s4a", "--task", "b1", "--status", "planned"], check=True, stdout=subprocess.DEVNULL)
subprocess.run([hm, "report", "s4a", "--task", "b2", "--status", "running"], check=True, stdout=subprocess.DEVNULL)
_, s_swap = pass_calls()
_, s_swap_q = pass_calls()
print("block:", len(s_blk1), "1 planned, 1 running" in s_blk1[0], len(s_blk1_q), len(s_swap), len(s_swap_q))

# 3. Lease change sends one report; lease renewal (moving until only) sends nothing
leaselib.write_yard("s4a", "coding", "testhost", "laid")
_, s_lease_yard = pass_calls()
leaselib.take("s4a", "coding", "sk-1", 1001)
_, s_lease = pass_calls()
leaselib.renew("s4a", 1)
_, s_lease_renew = pass_calls()
leaselib.stand_down("s4a", "sk-1")
_, s_lease2 = pass_calls()
print("lease:", len(s_lease_yard), len(s_lease), "held by skipper" in s_lease[0], len(s_lease_renew), len(s_lease2), "held by yard" in s_lease2[0])

# 4. Question opening, closing, or swapping (D1 answered + D2 opened) each sends one report, then quiet
subprocess.run([hm, "report", "s4a", "--task", "b2", "--ask", "docs/x.md#D1", "--summary", "pick A or B"], check=True, stdout=subprocess.DEVNULL)
_, s_ask_open = pass_calls()
_, s_ask_open_q = pass_calls()
subprocess.run([hm, "report", "s4a", "--task", "b2", "--answered", "docs/x.md#D1"], check=True, stdout=subprocess.DEVNULL)
subprocess.run([hm, "report", "s4a", "--task", "b2", "--ask", "docs/x.md#D2", "--summary", "pick C or D"], check=True, stdout=subprocess.DEVNULL)
_, s_ask_swap = pass_calls()
subprocess.run([hm, "report", "s4a", "--task", "b2", "--answered", "docs/x.md#D2"], check=True, stdout=subprocess.DEVNULL)
_, s_ask_close = pass_calls()
_, s_ask_close_q = pass_calls()
print("asks:", len(s_ask_open), "1 question open" in s_ask_open[0], len(s_ask_open_q), len(s_ask_swap), len(s_ask_close), "question" in s_ask_close[0], len(s_ask_close_q))

# 5. PR and check changes send one report and show in ship_text, then quiet
helmlib.append_event("s4a", {"t": time.time(), "task": "b2", "pr": "#512", "check": "running"})
_, s_pr1 = pass_calls()
_, s_pr1_q = pass_calls()
helmlib.append_event("s4a", {"t": time.time(), "task": "b2", "pr": "#512", "check": "green"})
_, s_pr2 = pass_calls()
_, s_pr2_q = pass_calls()
print("pr+check:", len(s_pr1), "; PR #512; check running" in s_pr1[0], len(s_pr1_q), len(s_pr2), "; PR #512; check green" in s_pr2[0], len(s_pr2_q))

# 6. Clock invariance: ship_sig ignores all clocks, ETA, cost, worker alive/gone N min, digest ended, and charterer renewal timestamps
st_base = helmlib.state("s4a")
st_base["lease"] = {"holder": "skipper-2", "gen": 2, "scope": "coding", "until": 1000, "since": 50}
for t in st_base["tasks"]:
    t["digest"] = {"ended": 100, "verdict": "green", "check": "PASSED"}
sig0 = charterlib.ship_sig("s4a", st_base, lines=["s4-demo/b1: planned", "s4-demo/b2: running (worker alive 2 min); lease gen 2 held by skipper-2"])
st_clk = json.loads(json.dumps(st_base))
st_clk.update(as_of=st_base["as_of"] + 9999, updated=st_base["updated"] + 9999, eta=123456, est_to_go=300, cost=42.5)
st_clk["lease"]["until"] = 5000
st_clk["lease"]["since"] += 100
st_clk["charterers"][0]["renewed"] += 500
st_clk["charterers"][0]["since"] += 100
for t in st_clk["tasks"]:
    t.update(started=111, run_started=222, updated=333, eta=444, est_to_go=555, overrun=60, cost=9.9,
             parked_at=777, sent_at=888, picked_up_at=999, live_at=1010,
             digest={"ended": 1234, "verdict": "green", "check": "PASSED"})
sig1 = charterlib.ship_sig("s4a", st_clk, lines=["s4-demo/b1: planned", "s4-demo/b2: running (worker alive 47 min); lease gen 2 held by skipper-2"])
st_dig = json.loads(json.dumps(st_clk))
st_dig["tasks"][1]["digest"] = {"ended": 9999, "verdict": "red", "check": "FAILED"}
sig2 = charterlib.ship_sig("s4a", st_dig, lines=["s4-demo/b1: planned", "s4-demo/b2: running (worker alive 47 min); lease gen 2 held by skipper-2"])
print("clocks:", sig0 == sig1, sig1 != sig2)

# 7. --renew on an unchanged ship sends nothing; --leave and rejoin (--join) drops the remembered fingerprint and sends an initial report
subprocess.run([hm, "charter", "--join", "s4a", "--by", "sess-s4", "--from", "laptop", "--road", "mailbox"], check=True, stdout=subprocess.DEVNULL)
_, s_renew = pass_calls()
subprocess.run([hm, "charter", "--leave", "s4a", "--by", "sess-s4"], check=True, stdout=subprocess.DEVNULL)
subprocess.run([hm, "charter", "--join", "s4a", "--by", "sess-s4", "--from", "laptop", "--road", "mailbox"], check=True, stdout=subprocess.DEVNULL)
_, s_rejoin = pass_calls()
print("renew+rejoin:", len(s_renew), len(s_rejoin))
PY
check "$(python3 "$T/s4_changes.py" "$B" "$LX/helm" "$T" 2>&1)" "initial+quiet: 1 [] [] [] True
block: 1 True 0 1 0
lease: 1 1 True 0 1 True
asks: 1 True 0 1 1 False 0
pr+check: 1 True 0 1 True 0
clocks: True True
renew+rejoin: 0 1" "S4 on-change reports: quiet pass and tick restart send nothing; block state/swap, lease holder/gen (not renew), ask open/swap/close, PR/check, and leave+rejoin each hail once; ship_sig is clock-invariant"

cat > "$T/s4_lapse.py" <<'PY'
import json, os, subprocess, sys, time
sys.path.insert(0, sys.argv[1])
import charterlib, helmlib
hm, root = sys.argv[2], os.path.join(sys.argv[3], "s4-lapse")
os.makedirs(os.path.join(root, "memo"), exist_ok=True)
calls = os.path.join(root, "calls.jsonl")
verdicts = os.path.join(root, "verdicts.json")
os.environ.update(PLANS_DIR=os.path.join(root, "plans"), MEMO_STATE_DIR=os.path.join(root, "memo"),
                  STALLS_LOG=os.path.join(root, "stalls.jsonl"), HAIL_CALLS=calls, HAIL_VERDICTS=verdicts,
                  PLAN_HOST="testhost")
subprocess.run([hm, "ship", "s4-lapse", "--id", "s4l", "--repo", "regatta"], check=True, stdout=subprocess.DEVNULL)
subprocess.run([hm, "task", "s4l", "work"], check=True, stdout=subprocess.DEVNULL)
for sid in ("sess-quiet", "sess-dead"):
    subprocess.run([hm, "charter", "--join", "s4l", "--by", sid, "--from", "laptop", "--road", "mailbox"], check=True, stdout=subprocess.DEVNULL)

# Pass 1 at t0: sess-quiet gets its initial report; sess-dead is unreachable
open(verdicts, "w").write(json.dumps({"sess-dead": "unreachable"}))
r1 = charterlib.report_pass(dry=False)

# Backdate charter renewals and sent['sess-quiet']['at'] to 40 min ago (> CHARTER_LAPSE), and sess-dead's first failure to 20 min ago
now = time.time()
ev_path = helmlib.plan_dir("s4l") / "events.jsonl"
rows = [json.loads(l) for l in open(ev_path)]
for r in rows:
    if r.get("charter") == "chartered":
        r["t"] = now - 2400
with open(ev_path, "w") as f:
    for r in rows:
        f.write(json.dumps(r) + "\n")
sent = charterlib.read_sent()
sent["sess-quiet"]["at"] = now - 2400
# Also simulate a single transient failure for sess-quiet 20 min ago before a quiet pass (or a later report sent at now - 1800)
sent["sess-dead"]["fail_since"] = now - 1200
sent["sess-dead"]["last_fail"] = now - 5
charterlib.write_sent(sent)
with open(os.path.join(root, "memo", "hail.jsonl"), "w") as f:
    f.write(json.dumps({"road": "mailbox", "verdict": "queued", "target": "sess-quiet", "at": int(now - 2400)}) + "\n")
    for back in (1200, 900, 600, 300, 5):   # a failed hail each pass: one run of failures spanning > CHARTER_LAPSE
        f.write(json.dumps({"road": None, "verdict": "unreachable", "target": "sess-dead", "at": int(now - back)}) + "\n")

if os.path.exists(calls):
    os.remove(calls)
r2 = charterlib.report_pass(dry=False)
st = helmlib.state("s4l")
print([r["session"] for r in st["charterers"]], [(r["session"], r["why"]) for r in st["charterers_gone"]],
      os.path.exists(calls), any("left sess-dea s4l" in l for l in r2))

# Also verify that if a report change fails once at t - 1200 and the next pass runs at t, the retry runs and then lapses on a second failure
subprocess.run([hm, "report", "s4l", "--task", "work", "--status", "running"], check=True, stdout=subprocess.DEVNULL)
open(verdicts, "w").write(json.dumps({"sess-quiet": "unreachable"}))
charterlib.report_pass(dry=False)   # first failure on the changed report: stays
sent = charterlib.read_sent()
sent["sess-quiet"]["fail_since"] = now - 1000
sent["sess-quiet"]["last_fail"] = now - 5
sent["sess-quiet"]["fails"] = sorted(sent["sess-quiet"].get("fails", []) + [now - 750, now - 500, now - 250])
charterlib.write_sent(sent)
r3 = charterlib.report_pass(dry=False)   # failures since last sent report now span > CHARTER_LAPSE: lapses
st2 = helmlib.state("s4l")
print([r["session"] for r in st2["charterers"]], sorted((r["session"], r["why"]) for r in st2["charterers_gone"]),
      any("left sess-qui s4l" in l for l in r3))
PY
check "$(python3 "$T/s4_lapse.py" "$B" "$LX/helm" "$T" 2>&1)" "['sess-quiet'] [('sess-dead', 'lapsed')] False True
[] [('sess-dead', 'lapsed'), ('sess-quiet', 'lapsed')] True" \
  "S4 mailbox lapse: a quiet charterer whose last report was sent 40 min ago stays without hailing; an unreachable charterer retries and lapses once failures since its last sent report span CHARTER_LAPSE"

cat > "$T/s4_round1.py" <<'PY'
import json, os, subprocess, sys, time
sys.path.insert(0, sys.argv[1])
import charterlib, helmlib, leaselib
hm, root = sys.argv[2], os.path.join(sys.argv[3], "s4-r1")
os.makedirs(os.path.join(root, "memo"), exist_ok=True)
calls = os.path.join(root, "calls.jsonl")
os.environ.update(PLANS_DIR=os.path.join(root, "plans"), MEMO_STATE_DIR=os.path.join(root, "memo"),
                  STALLS_LOG=os.path.join(root, "stalls.jsonl"), HAIL_CALLS=calls, PLAN_HOST="testhost")

# 1. Lease changes on an open ship whose step renders as 'ended: failed: ...' (sendlib.line starts with ended:)
subprocess.run([hm, "ship", "s4-failed-open", "--id", "s4f", "--repo", "regatta"], check=True, stdout=subprocess.DEVNULL)
subprocess.run([hm, "task", "s4f", "work"], check=True, stdout=subprocess.DEVNULL)
subprocess.run([hm, "report", "s4f", "--task", "work", "--status", "failed", "--progress", "tests red"], check=True, stdout=subprocess.DEVNULL)
subprocess.run([hm, "charter", "--join", "s4f", "--by", "sess-f1", "--from", "laptop", "--road", "mailbox"], check=True, stdout=subprocess.DEVNULL)
leaselib.write_yard("s4f", "coding", "testhost", "laid")
st1 = helmlib.state("s4f")
txt1, sig1 = charterlib.ship_text("s4f", st1), charterlib.ship_sig("s4f", st1)
leaselib.take("s4f", "coding", "sk-1", 1001)
st2 = helmlib.state("s4f")
txt2, sig2 = charterlib.ship_text("s4f", st2), charterlib.ship_sig("s4f", st2)
leaselib.stand_down("s4f", "sk-1")
st3 = helmlib.state("s4f")
txt3, sig3 = charterlib.ship_text("s4f", st3), charterlib.ship_sig("s4f", st3)
print("failed-lease:", "held by yard" in txt1, "held by skipper" in txt2, "lease gen 2 held by yard" in txt3,
      len({sig1, sig2, sig3}) == 3)

# 2. Run-end digest PR and check override stale pre-digest task pr/check in ship_text()
helmlib.append_event("s4f", {"t": time.time(), "task": "work", "pr": "#512", "check": "running"})
st_pre = helmlib.state("s4f")
txt_pre, sig_pre = charterlib.ship_text("s4f", st_pre), charterlib.ship_sig("s4f", st_pre)
helmlib.append_event("s4f", {"t": time.time(), "task": "work", "digest": {"ended": int(time.time()), "outcome": "done", "pr": {"number": 512, "state": "open"}, "check": "PASSED"}})
st_dig = helmlib.state("s4f")
txt_dig, sig_dig = charterlib.ship_text("s4f", st_dig), charterlib.ship_sig("s4f", st_dig)
print("digest-pr-check:", "; PR #512; check running" in txt_pre, "; PR #512 open; check PASSED" in txt_dig, sig_pre != sig_dig)

# 3. Worker alive/gone/not started transitions do not alter ship_sig()
sig_wa = charterlib.ship_sig("s4f", st_dig, lines=["s4-failed-open/work: relayed, worker alive 0 min; 1 question open, with the board; no lease"])
sig_wg = charterlib.ship_sig("s4f", st_dig, lines=["s4-failed-open/work: relayed, worker gone 2 min; 1 question open, with the board; no lease"])
sig_wn = charterlib.ship_sig("s4f", st_dig, lines=["s4-failed-open/work: relayed, worker not started; 1 question open, with the board; no lease"])
print("worker-liveness:", sig_wa == sig_wg == sig_wn)

# 4. Quiet report_pass() never advances sent['at'] or erases hail.jsonl failures (including same-second failures)
charterlib.report_pass(dry=False)
sent0 = charterlib.read_sent()["sess-f1"]
t0 = int(sent0["at"])
ev_path = helmlib.plan_dir("s4f") / "events.jsonl"
rows = [json.loads(l) for l in open(ev_path)]
for r in rows:
    if r.get("charter") == "chartered":
        r["t"] = t0 - 2000
with open(ev_path, "w") as f:
    for r in rows:
        f.write(json.dumps(r) + "\n")
with open(os.path.join(root, "memo", "hail.jsonl"), "w") as f:
    # same-second failure at t0, then quiet pass, then second failure at t0 + 1000 (> CHARTER_LAPSE)
    f.write(json.dumps({"road": None, "verdict": "unreachable", "target": "sess-f1", "at": t0}) + "\n")
charterlib.report_pass(dry=False)   # quiet pass: must keep sent['at'] == t0
sent1 = charterlib.read_sent()["sess-f1"]
with open(os.path.join(root, "memo", "hail.jsonl"), "a") as f:
    for after in (250, 500, 750, 1000):   # a failed hail each pass
        f.write(json.dumps({"road": None, "verdict": "unreachable", "target": "sess-f1", "at": t0 + after}) + "\n")
gw = charterlib.gone_why(helmlib.state("s4f")["charterers"][0], charterlib.hail_reads(), at=t0 + 1005, sent=charterlib.read_sent())
print("quiet-lapse:", sent1["at"] == t0, gw is not None and gw[1] == "lapsed")
PY
check "$(python3 "$T/s4_round1.py" "$B" "$LX/helm" "$T" 2>&1)" "failed-lease: True True True True
digest-pr-check: True True True
worker-liveness: True
quiet-lapse: True True" "S4 round-1 fixes: leaselib read on ended-state open ships, digest PR/check in ship_text, worker alive/gone invariance, and quiet pass preserving hail failure history"

cat > "$T/s4_round2.py" <<'PY'
import json, os, subprocess, sys, time
sys.path.insert(0, sys.argv[1])
import charterlib, helmlib
hm, root = sys.argv[2], os.path.join(sys.argv[3], "s4-r2")
os.makedirs(os.path.join(root, "memo"), exist_ok=True)
calls = os.path.join(root, "calls.jsonl")
os.environ.update(PLANS_DIR=os.path.join(root, "plans"), MEMO_STATE_DIR=os.path.join(root, "memo"),
                  STALLS_LOG=os.path.join(root, "stalls.jsonl"), HAIL_CALLS=calls, PLAN_HOST="testhost")

# 1. PR string states ("#512 draft" -> "#512 open", URLs), post-digest retry keeping newer PR/check, and post-digest task pr/check updates
subprocess.run([hm, "ship", "s4-order", "--id", "s4o", "--repo", "regatta"], check=True, stdout=subprocess.DEVNULL)
subprocess.run([hm, "task", "s4o", "work"], check=True, stdout=subprocess.DEVNULL)
helmlib.append_event("s4o", {"t": 100.0, "task": "work", "pr": "#512 draft", "check": "running"})
st_d = helmlib.state("s4o")
txt_d, sig_d = charterlib.ship_text("s4o", st_d), charterlib.ship_sig("s4o", st_d)
helmlib.append_event("s4o", {"t": 110.0, "task": "work", "pr": "#512 open"})
st_o = helmlib.state("s4o")
txt_o, sig_o = charterlib.ship_text("s4o", st_o), charterlib.ship_sig("s4o", st_o)
helmlib.append_event("s4o", {"t": 120.0, "task": "work", "digest": {"ended": 115, "outcome": "done", "pr": {"number": 512, "state": "open"}, "check": "green"}})
helmlib.append_event("s4o", {"t": 125.0, "task": "work", "status": "running"})
st_retry = helmlib.state("s4o")
txt_retry = charterlib.ship_text("s4o", st_retry)
helmlib.append_event("s4o", {"t": 130.0, "task": "work", "pr": "#513 ready", "check": "red"})
st_after = helmlib.state("s4o")
txt_after, sig_after = charterlib.ship_text("s4o", st_after), charterlib.ship_sig("s4o", st_after)
url_pr = charterlib._task_pr({"pr": "https://github.com/org/repo/pull/99"})
print("pr-order:", "; PR #512 draft" in txt_d, "; PR #512 open" in txt_o, sig_d != sig_o,
      "; PR #512 open; check green" in txt_retry, "; PR #513 ready; check red" in txt_after, sig_o != sig_after, url_pr == "PR #99")

# 2. Session id named 'ships' in gone_why, waiting_reports ignoring run-end digest, and hint() wording
subprocess.run([hm, "charter", "--join", "s4o", "--by", "ships", "--from", "laptop", "--road", "mailbox"], check=True, stdout=subprocess.DEVNULL)
charterlib.report_pass(dry=False)
now = time.time()
sent = charterlib.read_sent()
sent["ships"]["at"] = now - 2000
charterlib.write_sent(sent)
gw_ships = charterlib.gone_why({"session": "ships", "road": "mailbox", "renewed": now - 2000}, {}, at=now, sent=sent)
with open(os.path.join(root, "memo", "hail-mailbox.jsonl"), "w") as f:
    f.write(json.dumps({"kind": "report", "target": "ships", "state": "waiting",
                        "frame": "HAIL report from a script on testhost — run-end digest: x ended — done (2026-11-16 01:00:00Z)"}) + "\n")
print("ships+digest+hint:", gw_ships is None, charterlib.waiting_reports() == set(), "when its report changes" in charterlib.hint())
os.remove(os.path.join(root, "memo", "hail-mailbox.jsonl"))

# 3. Concurrent drop_sent during an in-flight hail, and event-only charter rejoin (charter_gens)
subprocess.run([hm, "charter", "--join", "s4o", "--by", "sess-other", "--from", "laptop", "--road", "mailbox"], check=True, stdout=subprocess.DEVNULL)
charterlib.write_tried({"ships": 1.0, "sess-other": 2.0})   # ships checked first (unchanged), then drop_sent fires while sess-other hails
orig_hail = charterlib.hail
def mid_drop(sid, host, kind, text, about=None):
    if sid == "sess-other":
        charterlib.drop_sent("s4o", "ships")
    return orig_hail(sid, host, kind, text, about)
charterlib.hail = mid_drop
charterlib.report_pass(dry=False)   # skips ships, then hails sess-other while mid_drop drops s4o for ships
charterlib.hail = orig_hail
dropped_kept = "s4o" not in (charterlib.read_sent().get("ships") or {}).get("ships", {})
if os.path.exists(calls):
    os.remove(calls)
charterlib.report_pass(dry=False)   # ships gets its report again because drop_sent survived
h_re = [json.loads(l)["ref"] for l in open(calls)] if os.path.exists(calls) else []
# event-only leave + rejoin without calling libexec/helm
t_ev = time.time()
helmlib.append_event("s4o", {"t": t_ev, "charter": "charter left", "charterer": "ships", "why": "left"})
helmlib.append_event("s4o", {"t": t_ev + 1, "charter": "chartered", "charterer": "ships", "charterer_host": "laptop", "road": "mailbox"})
if os.path.exists(calls):
    os.remove(calls)
charterlib.report_pass(dry=False)
h_gen = [json.loads(l)["ref"] for l in open(calls)] if os.path.exists(calls) else []
print("race+gens:", dropped_kept, h_re == ["ships"], h_gen == ["ships"])

# 4. Queued report whose fulfil/settle fails in hail.jsonl retries once even past an ask hail or --renew, while kept/session frames do not
t_q = int(charterlib.read_sent()["ships"]["at"])
subprocess.run([hm, "charter", "--renew", "s4o", "--by", "ships"], check=True, stdout=subprocess.DEVNULL)
with open(os.path.join(root, "memo", "hail.jsonl"), "w") as f:
    f.write(json.dumps({"road": "mailbox", "kind": "report", "mail": "m1", "verdict": "unreachable", "target": "ships", "at": t_q + 5}) + "\n")
    f.write(json.dumps({"road": "mailbox", "kind": "ask", "verdict": "queued", "target": "ships", "at": t_q + 10}) + "\n")
    f.write(json.dumps({"road": None, "kind": "report", "sub": "s1", "kept": True, "verdict": "refused", "target": "sess-other", "at": t_q + 5}) + "\n")
    f.write(json.dumps({"road": "mailbox", "kind": "report", "mail": "m2", "verdict": "unreachable", "target": "sess-other",
                        "frame": "HAIL report from session abcd1234 — note", "at": t_q + 5}) + "\n")
if os.path.exists(calls):
    os.remove(calls)
charterlib.report_pass(dry=False)
h_q1 = [json.loads(l)["ref"] for l in open(calls)] if os.path.exists(calls) else []
if os.path.exists(calls):
    os.remove(calls)
charterlib.report_pass(dry=False)
h_q2 = [json.loads(l)["ref"] for l in open(calls)] if os.path.exists(calls) else []
# Same-second OK hail in hail.jsonl supersedes a float failure in charter-reports.json
sent_s = charterlib.read_sent()
sent_s["ships"]["fail_since"] = sent_s["ships"]["last_fail"] = t_q + 20.5
sent_s["ships"]["fails"] = [t_q + 20.5]
charterlib.write_sent(sent_s)
with open(os.path.join(root, "memo", "hail.jsonl"), "a") as f:
    f.write(json.dumps({"road": "socket", "kind": "event", "verdict": "delivered", "target": "ships", "at": t_q + 20}) + "\n")
charterlib.report_pass(dry=False)
same_sec_cleared = charterlib.read_sent()["ships"]["last_fail"] == 0.0
print("queued-fail:", h_q1 == ["ships"], h_q2 == [], same_sec_cleared)

# 5. PR cache on disk (prefetch_prs shape) surfaces draft -> open PR transitions without gh calls
import hashlib
fake_top = os.path.join(root, "fake-regatta")
os.makedirs(fake_top, exist_ok=True)
os.environ["PLAN_CACHE_DIR"] = os.path.join(root, "pcache")
os.environ.pop("PLAN_NO_GH", None)
cdir = os.path.join(root, "pcache", "prs")
os.makedirs(cdir, exist_ok=True)
cfile = os.path.join(cdir, "fake-regatta-%s.json" % hashlib.sha1(fake_top.encode()).hexdigest()[:8])
subprocess.run([hm, "ship", "s4-prcache", "--id", "s4p", "--repo", fake_top], check=True, stdout=subprocess.DEVNULL)
subprocess.run([hm, "task", "s4p", "work", "--branch", "claude/x/2026-11-16-prc"], check=True, stdout=subprocess.DEVNULL)
subprocess.run([hm, "charter", "--join", "s4p", "--by", "sess-prc", "--from", "laptop", "--road", "mailbox"], check=True, stdout=subprocess.DEVNULL)
charterlib.report_pass(dry=False)
now_p = time.time()
open(cfile, "w").write(json.dumps({"t": now_p, "prs": [{"number": 701, "state": "OPEN", "isDraft": True, "headRefName": "claude/x/2026-11-16-prc"}]}))
if os.path.exists(calls):
    os.remove(calls)
charterlib.report_pass(dry=False)
prc_1 = [json.loads(l)["text"] for l in open(calls) if json.loads(l)["ref"] == "sess-prc"] if os.path.exists(calls) else []
if os.path.exists(calls):
    os.remove(calls)
charterlib.report_pass(dry=False)
prc_1q = [json.loads(l)["text"] for l in open(calls) if json.loads(l)["ref"] == "sess-prc"] if os.path.exists(calls) else []
open(cfile, "w").write(json.dumps({"t": now_p + 10, "prs": [{"number": 701, "state": "OPEN", "isDraft": False, "headRefName": "claude/x/2026-11-16-prc"}]}))
if os.path.exists(calls):
    os.remove(calls)
charterlib.report_pass(dry=False)
prc_2 = [json.loads(l)["text"] for l in open(calls) if json.loads(l)["ref"] == "sess-prc"] if os.path.exists(calls) else []
os.environ["PLAN_NO_GH"] = "1"
print("pr-cache:", len(prc_1) == 1 and "PR #701 draft" in prc_1[0], prc_1q == [], len(prc_2) == 1 and "PR #701 open" in prc_2[0])

# 6. Multi-ship truncation recovery and deleted plan directory cleanup
import shutil
for p in ("sh1", "sh2"):
    subprocess.run([hm, "ship", "long-" + p, "--id", p, "--repo", "regatta"], check=True, stdout=subprocess.DEVNULL)
    for i in range(6):
        subprocess.run([hm, "task", p, "t%d" % i], check=True, stdout=subprocess.DEVNULL)
        helmlib.append_event(p, {"t": time.time(), "task": "t%d" % i, "pr": "#%d open-long-state-%d" % (100 + i, i), "check": "running-part-%d" % i})
subprocess.run([hm, "charter", "--join", "sh1", "sh2", "--by", "sess-trunc", "--from", "laptop", "--road", "mailbox"], check=True, stdout=subprocess.DEVNULL)
if os.path.exists(calls):
    os.remove(calls)
charterlib.report_pass(dry=False)
tr_1 = [json.loads(l)["text"] for l in open(calls) if json.loads(l)["ref"] == "sess-trunc"]
shutil.rmtree(os.path.join(root, "plans", "sh1"))
if os.path.exists(calls):
    os.remove(calls)
charterlib.report_pass(dry=False)
tr_2 = [json.loads(l)["text"] for l in open(calls) if json.loads(l)["ref"] == "sess-trunc"] if os.path.exists(calls) else []
if os.path.exists(calls):
    os.remove(calls)
charterlib.report_pass(dry=False)
tr_3 = [json.loads(l)["text"] for l in open(calls) if json.loads(l)["ref"] == "sess-trunc"] if os.path.exists(calls) else []
print("trunc+del:", len(tr_1) == 1 and "…" in tr_1[0], len(tr_2) == 1 and "sh1" not in tr_2[0] and "sh1" not in charterlib.read_sent()["sess-trunc"]["ships"], tr_3 == [])
PY
check "$(python3 "$T/s4_round2.py" "$B" "$LX/helm" "$T" 2>&1)" "pr-order: True True True True True True True
ships+digest+hint: True True True
race+gens: True True True
queued-fail: True True True
pr-cache: True True True
trunc+del: True True True" "S4 round-2 fixes: PR string states, post-digest retries and updates, session id 'ships', concurrent drop_sent + charter_gens rejoin, queued-report failure retries, same-second OK clear, PR-cache transitions, and truncation/delete cleanup"

cat > "$T/s4_round3.py" <<'PY'
import os, subprocess, sys
sys.path.insert(0, sys.argv[1])
import charterlib
root = sys.argv[2]

# 1. the fingerprint carries what the report says: a field the text never says moves nothing
def st(**ask):
    a = dict(ref="D1", open=True, escalated=False, summary="s", recommended="A", reversible="yes")
    a.update(ask)
    return {"tasks": [{"id": "w", "status": "planned", "parked": [], "blockers": [], "waiting_for": None,
                       "asks": [a]}]}
kw = dict(text="p1: 1 step — 1 planned; 1 question open", lines=["p1/w: planned"], latest={}, lrec=None)
base = charterlib.ship_sig("p1", st(), **kw)
same = [charterlib.ship_sig("p1", st(escalated=True), **kw), charterlib.ship_sig("p1", st(summary="edited"), **kw)]
moved = [charterlib.ship_sig("p1", st(ref="D2"), **kw), charterlib.ship_sig("p1", {"tasks": []}, **kw)]
print("sig:", all(x == base for x in same), all(x != base for x in moved))

# 2. a run of failures is the newest stretch with gaps of at most FAIL_GAP; silence between two is no failure
g = charterlib.FAIL_GAP
print("run:", charterlib.fail_run_start([]) == 0, charterlib.fail_run_start([100, 100 + g * 5]) == 100 + g * 5,
      charterlib.fail_run_start([100, 100 + g, 100 + 2 * g]) == 100, charterlib.fail_run_start([100, 101 + g]) == 101 + g)

# 3. a replacement PR stays itself while the branch builds on its pushed head; a reused name does not take over
repo = os.path.join(root, "pr-tip")
def git(*a):
    return subprocess.run(["git", "-C", repo] + list(a), check=True, capture_output=True, text=True).stdout.strip()
os.makedirs(repo)
git("init", "-q", "-b", "feat")
for n in ("one", "two"):
    open(os.path.join(repo, n), "w").write(n)
    git("add", n)
    git("-c", "commit.gpgsign=false", "commit", "-q", "-m", n)
first, tip = git("rev-parse", "HEAD~1"), git("rev-parse", "HEAD")
pr = lambda head, state: {"headRefOid": head, "_top": repo, "state": state}
print("tip:", charterlib._pr_at_tip(pr(tip, "open"), "feat"), charterlib._pr_at_tip(pr(first, "open"), "feat"),
      charterlib._pr_at_tip(pr(first, "draft"), "feat"), charterlib._pr_at_tip(pr(first, "merged"), "feat"),
      charterlib._pr_at_tip(pr("0" * 40, "open"), "feat"), charterlib._pr_at_tip(pr(first, "open"), "other"))
PY
check "$(python3 "$T/s4_round3.py" "$B" "$T" 2>&1)" "sig: True True
run: True True True True
tip: True True True False False False" "S4 round-3 fixes: the fingerprint ignores fields the report never says, a failure run ends at a quiet gap, a PR the branch built on stays the replacement"

# S4 landing review: passes up to a whole poll budget apart still make one failure run; the hint promises the host's
# renewal only while this host's `ask poll` has run within CHARTER_LAPSE
cat > "$T/s4_landing.py" <<'PY'
import os, sys
root = os.path.join(sys.argv[2], "s4-landing")
os.makedirs(root, exist_ok=True)
os.environ.update(STALLS_LOG=os.path.join(root, "stalls.jsonl"))
sys.path.insert(0, sys.argv[1])
import charterlib as c, helmlib
T0 = 1_000_000.0
row = {"session": "s1", "road": "mailbox", "renewed": T0 - 10}
def lapse(gap):
    fails = [T0 + i * gap for i in range(6)]   # six failed report tries, one per pass, no OK since
    reads = {"s1": {"ended": 0, "ok": T0 - 5, "fail_since": fails[0], "fails": fails, "last": "unreachable", "last_at": fails[-1]}}
    sent = {"s1": {"ships": {"p": "x"}, "gens": {}, "text": "", "at": T0 - 5, "fail_since": fails[0],
                   "last_fail": fails[-1], "fails": fails, "retried_fail": 0}}
    w = c.gone_why(row, reads, at=fails[-1], sent=sent)
    return w[1] if w else None
print("gap:", lapse(300), lapse(610), lapse(2440), c.FAIL_GAP == 2700, lapse(c.FAIL_GAP + 1))
none = "No `ask poll` has run" in c.hint() and "a quiet ship sends none" in c.hint() and not c.poll_ran_recently()
c.write_tried({"at": helmlib.now()}, c.poll_ran_path())
fresh = c.poll_ran_recently() and "ordinary `ask poll` renews" in c.hint() and "No `ask poll`" not in c.hint() \
    and "a quiet ship sends none" not in c.hint()
stale = not c.poll_ran_recently(at=helmlib.now() + helmlib.CHARTER_LAPSE + 1)
print("hint:", none, fresh, stale, "ask poll" not in c.hint(lapses=False))
PY
check "$(python3 "$T/s4_landing.py" "$B" "$T" 2>&1)" "gap: lapsed lapsed lapsed True None
hint: True True True True" "S4 landing fixes: failed hails 610 s or 2440 s apart (a tick early in one poll, late in the next) still lapse an unreached mailbox charterer (wider apart, separate runs); the hint says the host renews only while its ask poll ran within CHARTER_LAPSE"

overhead_fixes
python3 -B "$TD/charternotify.py" "$B" "$T" || fails=$((fails+1))
[ "$fails" = 0 ] && echo "all passed" || { echo "$fails failed"; exit 1; }
