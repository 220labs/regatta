"""run_vendor's offline integration cases. Called through test_vendor.sh only."""
AT = "@example.invalid"   # fixture addresses built here: a whole one in the text trips the publish gate
import importlib.machinery
import importlib.util
import fcntl
import contextlib
import copy
import errno
import io
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

B, T = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
# run by itself, outside test_vendor.sh, it took its caller's config dir and HOME: VendorTests' setUpClass left
# `laptop:codex` and `only` codex in a node builder's live config (builder-config-leak, 2026-11-12)
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/tests"))   # the core's suite guard
import own_config
own_config.own(T, "test_vendor.sh", extra=("CODEX_HOME",))   # setUpClass writes $CODEX_HOME/hooks.json too
sys.path.insert(0, str(B))
sys.argv = [sys.argv[0]] + sys.argv[3:]
for k in list(os.environ):
    if k.startswith(("CLAUDE", "DISPATCH_", "SHEEP_")) or k in (
        "REGATTA_UNATTENDED", "KEEL_CHROME", "CHROME", "REGATTA_RENDER_DIR", "REGATTA_RENDER_WAIT"
    ):
        os.environ.pop(k, None)
import vendorlib as v


class RemedySlotTests(unittest.TestCase):
    """park-prevention S3's round 1: the remedy's merge run shares the remedy's one slot (dispatch-rc live's SHARE, item 1),
    and a dead remedy record, which ran no vendor turn, is confirmed at once by the sweep's rescue (item 18)."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=T)
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.rc = importlib.machinery.SourceFileLoader('remedy_slot_rc', str(B / 'dispatch-rc')).load_module()
        runs = self.root / 'runs'
        runs.mkdir()
        p = patch.object(self.rc, 'RUNS', str(runs))
        p.start(); self.addCleanup(p.stop)
        self.repo = str(self.root / 'repo')
        base = {'repo': self.repo, 'topic': 'build', 'pid': os.getpid(), 'mode': 'vendor'}
        for name, extra in (('rem', {'session': 'sess-rem', 'remedy': 'merge'}), ('arm', {'session': 'sess-arm'}),
                            ('other', {'session': 'sess-other', 'topic': 'elsewhere'})):
            (runs / (name + '.json')).write_text(json.dumps(dict(base, **extra)))

    def sessions(self, share):
        return sorted(st['session'] for _, st in self.rc.live(self.repo, 'merge · build', False, share))

    def test_s3_queued_remedy_initializes_its_session_before_the_claim_fence(self):
        source = (B / "dispatch").read_text()
        functions = "\n".join(re.search(r"^" + name + r"\(\) \{[^\n]*\n.*?^\}\n", source,
                                        re.M | re.S).group(0) for name in ("run_remedy", "queue_start_fence"))
        script = self.root / "remedy-road.sh"
        script.write_text("set -u\n" + functions + r'''
unset sid
here=$CASE_ROOT; Q=$CASE_ROOT/queue; repo=$CASE_ROOT/repo; topic=build; branch=claude/laptop/build
fromq=fleet:fixture; landq=; qctx=(--fixture); chain=(FIXTURE=1); prio=force
remedy_cli=codex; remedy_code=merge; remedy_snap=; self_host=laptop
wt=$CASE_ROOT; brief=$CASE_ROOT/brief; log=$CASE_ROOT/log; max_s=60
roomy() { :; }
refresh_cap() { :; }
take_lock() { :; }
qreserved() { echo 0; }
own_full() { return 1; }
pcap() { echo 9; }
start_floor_gate() { echo "floor $*" >> "$CASE_ROOT/events"; }
skipper_chain() { :; }
resolve_mode() { mode=default; mode_torn=0; }
new_state() { sid=sess-remedy; state=$CASE_ROOT/state; echo state >> "$CASE_ROOT/events"; }
chain_record() { crec=(parent=build); echo chain >> "$CASE_ROOT/events"; }
record() { echo "record $*" >> "$CASE_ROOT/events"; }
pstart() { echo fixture; }
drop_lock() { :; }
queue_started() { [ "$qstarted" = 1 ]; }
owed_claim() { :; }
base_took() { :; }
base_back() { :; }
queue_ended() { echo ended >> "$CASE_ROOT/events"; }
queue_claim() { :; }
git() { echo "$CASE_ROOT/gd"; }
python3() {
  case "$1" in
    -c) command python3 "$@" ;;
    "$Q")
      [ "$2" = started ] && [ "$sid" = sess-remedy ] || return 71
      case "$*" in *'--session sess-remedy'*) ;; *) return 72;; esac
      echo "fence $sid" >> "$CASE_ROOT/events" ;;
    */dispatch-rc) [ "$2" != live ] || echo 0 ;;
    */run-vendor)
      echo "launcher receipt=${DISPATCH_MERGE_RECEIPT:-} file=$(cat "$CASE_ROOT/gd/claude/merge-receipt" 2>/dev/null || echo missing)" >> "$CASE_ROOT/events" ;;
    *) return 73 ;;
  esac
  return 0
}
env() {
  local rcpt=""
  while [ "$1" != python3 ]; do
    case "$1" in DISPATCH_MERGE_RECEIPT=*) rcpt="${1#DISPATCH_MERGE_RECEIPT=}";; esac
    shift
  done
  DISPATCH_MERGE_RECEIPT="$rcpt" "$@"
}
run_remedy
''')
        r = subprocess.run(["bash", str(script)], env=dict(os.environ, CASE_ROOT=str(self.root)),
                           capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        events = (self.root / "events").read_text().splitlines()
        self.assertEqual(events[:4], ["floor claude", "state", "chain", "fence sess-remedy"])
        launch_line = next(e for e in events if e.startswith("launcher "))
        m = re.match(r"^launcher receipt=([0-9a-f]{32}) file=([0-9a-f]{32}) force$", launch_line)
        self.assertIsNotNone(m, launch_line)
        self.assertEqual(m.group(1), m.group(2))
        self.assertFalse((self.root / "gd/claude/merge-receipt").exists(), "unspent receipt removed after run-vendor exits")
        self.assertIn("ended", events)

    def test_a_merge_run_shares_only_its_remedys_slot(self):
        self.assertEqual(self.sessions(None), ['sess-arm', 'sess-other', 'sess-rem'])
        self.assertEqual(self.sessions('sess-rem'), ['sess-arm', 'sess-other'], "the remedy's slot is its merge run's")
        self.assertEqual(self.sessions('sess-arm'), ['sess-arm', 'sess-other', 'sess-rem'],
                         "an arm's own merge run still counts its build, as before")

    def test_own_room_shares_the_remedys_slot_too(self):
        # round 2's review: the merge run's --start asks own-room before the run cap, which counted the remedy too
        home, cfg = self.root / 'home', self.root / 'cfg'
        runs = home / 'Library/Logs/claude-weekly/run-seed-runs'
        runs.mkdir(parents=True)
        (cfg / 'wharf-runs').mkdir(parents=True)
        (cfg / 'wharf-runs/own-cap').write_text('laptop:2\n')
        base = {'repo': self.repo, 'topic': 'build', 'pid': os.getpid(), 'mode': 'vendor'}
        (runs / 'rem.json').write_text(json.dumps(dict(base, session='sess-rem', remedy='merge')))
        (runs / 'other.json').write_text(json.dumps(dict(base, session='sess-other', topic='elsewhere')))
        def own_room(**env):
            e = dict(os.environ, HOME=str(home), REGATTA_CONFIG=str(cfg), DISPATCH_HOST='laptop', DISPATCH_RC_VENDORS='0')
            e.pop('DISPATCH_MERGE_FOR', None)
            return subprocess.run([sys.executable, str(B / 'dispatch-rc'), 'own-room', self.repo, 'merge · build', '0'],
                                  env=dict(e, **env), capture_output=True, text=True, timeout=30)
        r = own_room()
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        r = own_room(DISPATCH_MERGE_FOR='sess-rem')
        self.assertEqual(r.returncode, 0, "the remedy's merge run takes the remedy's slot: " + r.stdout + r.stderr)

    def test_a_dead_remedy_record_is_confirmed_at_once(self):
        sys.path.insert(0, str(B))
        import vendorcheckpoint as c
        folder = self.root / 'records'
        folder.mkdir()
        wt = self.root / 'wt'
        wt.mkdir()
        rec = {'mode': 'vendor', 'remedy': 'merge', 'turns': 0, 'session': 'sess-rem', 'wt': str(wt),
               'branch': 'claude/laptop/build', 'started': 1, 'pid': os.getpid()}
        (folder / 'rem.json').write_text(json.dumps(rec))
        key = ('sess-rem', str(wt), 'claude/laptop/build')
        got = c.rescue(folder)
        self.assertNotIn(key, got)
        self.assertEqual(got.why.get(key), 'its vendor process has not ended yet')
        (folder / 'rem.json').write_text(json.dumps(dict(rec, pid=None)))
        got = c.rescue(folder)
        self.assertIn(key, got, got.why)


class OwnCapTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=T)
        self.addCleanup(self.tmp.cleanup)
        self.cfg = Path(self.tmp.name)
        self.rc = importlib.machinery.SourceFileLoader('own_cap_test_rc', str(B / 'dispatch-rc')).load_module()
        for p in (patch.object(self.rc.common, 'CONFIG', self.cfg),
                  patch.object(self.rc, 'builder_state', return_value=(None, None)),
                  patch.dict(os.environ, DISPATCH_HOST='laptop', REGATTA_CONFIG=str(self.cfg))):
            p.start()
            self.addCleanup(p.stop)
        self.base = self.cfg / 'wharf-runs/own-cap'
        self.live = self.cfg / 'live/wharf-runs/own-cap'
        for path in (self.base, self.live):
            path.parent.mkdir(parents=True, exist_ok=True)

    def test_absent_and_live_precedence(self):
        self.assertIsNone(self.rc.own_cap())
        self.assertIsNone(self.rc.own_refusal(4))
        self.live.write_text('laptop:4\n')
        self.assertEqual(self.rc.own_cap(), 4)
        self.base.write_text('laptop:6\nbuildbox:3\n')
        self.live.write_text('\ufefflaptop:\n4 (reserved room)\n')
        self.assertEqual(self.rc.own_cap(), 4)
        self.assertEqual(self.rc.own_cap('buildbox'), 3)
        self.assertIn('the next step waits for a run to end', self.rc.own_refusal(4))
        self.live.unlink()
        self.assertEqual(self.rc.own_cap(), 6)

    def test_broken_layers_never_remove_or_widen_the_ceiling(self):
        for layer in (self.base, self.live):
            for base_value in (None, 'laptop:6\n'):
                for failure in ('utf8', 'denied', 'dangling', 'stat-denied'):
                    with self.subTest(layer=layer.relative_to(self.cfg), base=base_value, failure=failure):
                        for path in (self.base, self.live):
                            path.unlink(missing_ok=True)
                        if base_value:
                            self.base.write_text(base_value)
                        layer.unlink(missing_ok=True)
                        if failure == 'dangling':
                            layer.symlink_to(self.cfg / 'missing')
                        else:
                            layer.write_bytes(b'\xff' if failure == 'utf8' else b'laptop:4\n')
                        read, lstat = Path.read_text, Path.lstat
                        def denied_read(path, *args, **kwargs):
                            if path == layer and failure == 'denied':
                                raise PermissionError('fixture read denied')
                            return read(path, *args, **kwargs)
                        def denied_stat(path, *args, **kwargs):
                            if path == layer and failure == 'stat-denied':
                                raise PermissionError('fixture stat denied')
                            return lstat(path, *args, **kwargs)
                        with patch.object(Path, 'read_text', denied_read), patch.object(Path, 'lstat', denied_stat):
                            self.assertEqual(self.rc.own_cap(), 0)
                            self.assertIn('the next step waits for a run to end', self.rc.own_refusal(4))

    def test_each_layer_rejects_malformed_entries_before_merging(self):
        for layer, other in ((self.base, self.live), (self.live, self.base)):
            other.write_text('laptop:6\n')
            for text in ('laptop 4', '4', 'laptop:', 'laptop:4 orphan', 'buildbox 4', 'laptop:0', 'laptop:1000',
                         'laptop:4\n(set\nTuesday)\n4', 'laptop:4\n#\na note\nbuildbox:0', '*:4', '---:4', '# note\n*:4',
                         # a typo'd row after a note is a row, never note text: swallowed, it would fail open
                         # (own-cap's fix round, D1-A); a same-line `ref:abc` in a note is A's cost, held
                         '# note\nlaptop:bad', '# reserve room\nlaptop: four', 'buildbox:4 # was 6\nlaptop:x',
                         'laptop:6\n#\na note\nbuildbox:bad', '# note\nlaptop:-4', '#\nref:abc'):
                with self.subTest(layer=layer.relative_to(self.cfg), text=text):
                    layer.write_text(text + '\n')
                    self.assertEqual(self.rc.own_cap(), 0)
                    self.assertIn('the next step waits for a run to end', self.rc.own_refusal(4))

    def test_a_comment_line_never_swallows_a_digit_led_host(self):
        for host in ('2studio', '2-studio', '2studio.lab', '2_studio'):
            with self.subTest(host=host):
                self.base.write_text('# reserve room\n%s:4\n' % host)
                self.assertEqual(self.rc.own_cap(host), 4)
                self.base.write_text('# reserve room\n%s:bad\n' % host)
                self.assertEqual(self.rc.own_cap(host), 0)

    def test_split_notes_and_live_rows_preserve_other_hosts(self):
        self.base.write_text('laptop:\n4\nbuildbox:\n3\n')
        for layer in ('buildbox:\n2\n', '#\na\nstandalone\nnote\n', '(a\nstandalone\nnote)\n'):
            with self.subTest(live=layer):
                self.live.write_text(layer)
                self.assertEqual(self.rc.own_cap(), 4)
                self.assertEqual(self.rc.own_cap('buildbox'), 2 if layer.startswith('buildbox:') else 3)
        for note in ('#\nwas\n3\n', '(set\non\nTuesday)\n', '# inline buildbox:9\ncontinued\n',
                     # a time, a date or a label in a note split one word per line never ends it (own-cap's landing review)
                     '#\nsince\n12:12\nPST\n', '(since\n12:12\nPST)\n', '(owner,\n2026-11-11:\nreserve\nbuilders)\n',
                     '#\nwhy:\nbuilders\n', '#\nsee\nhttps://example.org/x\n',
                     # a timestamp in a split note never reads as a digit-led host (own-cap's fix round)
                     '(since\n2026-11-11T10:00)\n', '#\nsince\n2026-11-11T12:00\nPST\n'):
            for layer in (self.base, self.live):
                with self.subTest(layer=layer.relative_to(self.cfg), note=note):
                    self.base.write_text('laptop:6\n')
                    self.live.unlink(missing_ok=True)
                    layer.write_text('laptop:\n4\n' + note + 'buildbox:\n2\n')
                    self.assertEqual(self.rc.own_cap(), 4)
                    self.assertEqual(self.rc.own_cap('buildbox'), 2)
                    self.assertIsNone(self.rc.own_refusal(0))
                    self.assertIn('the next step waits for a run to end', self.rc.own_refusal(4))

    def _harness_setup(self):
        load = lambda name: importlib.machinery.SourceFileLoader('owncap_' + name.replace('-', '_'), str(B / name)).load_module()
        self.h = load('harness')
        self.q = load('dispatch-queue')
        self.base.write_text('laptop:4\n')
        self.runs = [(None, {'repo': str(self.cfg), 'topic': 'busy%d' % i}) for i in range(4)]
        self.locked, self.require_lock, self.count_calls = False, False, []
        def start_lock(**kwargs):
            self.assertFalse(self.locked)
            self.locked = True
            return 'fixture-lock'
        def start_unlock(lock):
            self.assertTrue(self.locked)
            self.assertEqual(lock, 'fixture-lock')
            self.locked = False
        busy = self.q.busy
        def count(*args, **kwargs):
            if self.require_lock:
                self.assertTrue(self.locked, 'research counts must hold the start lock')
            self.count_calls.append(kwargs)
            return busy(*args, **kwargs)
        for p in (patch.object(self.q, 'rc_mod', return_value=self.rc),
                  patch.object(self.rc, 'live', side_effect=lambda *a: self.runs),
                  patch.object(self.rc, 'parked', return_value=False),
                  patch.object(self.rc, 'research_live', return_value=[]),
                  patch.object(self.rc, 'vendor_slots', return_value=0),
                  patch.object(self.rc, 'peer_slots', return_value=0),
                  patch.object(self.q, 'held', return_value=[]),
                  patch.object(self.q, 'busy', side_effect=count),
                  patch.object(self.q, 'start_lock', side_effect=start_lock),
                  patch.object(self.q, 'start_unlock', side_effect=start_unlock),
                  patch.object(self.h, '_load_source', return_value=self.q),
                  patch.object(self.h.subprocess, 'run', return_value=SimpleNamespace(stdout='7', returncode=0))):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.h.release_slot)

    def test_research_own_room_counts_under_lock_and_preserves_builders(self):
        self._harness_setup()
        self.require_lock = True
        ctx = SimpleNamespace(coding=str(B.parent))
        for own_only in (False, True):
            for hold in (False, True):
                with self.subTest(own_only=own_only, hold=hold):
                    why = self.h.research_room(ctx, hold=hold, own_only=own_only)
                    self.assertIn('the next step waits for a run to end', why)
                    self.assertFalse(self.locked)
                    with patch.object(self.rc, 'builder_state', return_value=({}, {'cap': 7})):
                        self.assertIsNone(self.h.research_room(ctx, hold=hold, own_only=own_only))
                    self.assertEqual(self.locked, hold)
                    self.h.release_slot()
        self.runs.pop()
        self.assertIsNone(self.h.research_room(ctx, hold=True))
        self.assertTrue(self.locked)
        self.h.release_slot()
        self.assertFalse(self.locked)
        self.base.unlink()
        calls = len(self.count_calls)
        self.assertIsNone(self.h.research_room(ctx, own_only=True))
        self.assertEqual(len(self.count_calls), calls)
        self.assertFalse(self.locked)

    def test_ordinary_harness_own_ceiling_and_dispatched_record_exclusion(self):
        self._harness_setup()
        for p in (patch.object(self.h, 'repo_root', return_value=str(self.cfg)),
                  patch.object(self.h, 'public_repo', return_value=False),
                  patch.object(self.h, 'vendor_fence', return_value=None),
                  patch.object(self.h, 'spawn_refusal', return_value=None),
                  patch.object(self.h, 'depth_refusal', return_value=None),
                  patch.object(self.h, 'run_slots', return_value=(4, 7))):
            p.start()
            self.addCleanup(p.stop)
        req = {'cwd': str(self.cfg)}
        for vendor in ('codex', 'agy'):
            with self.subTest(vendor=vendor), self.assertRaises(self.h.Failed) as err:
                self.h.guard(dict(req), vendor)
            self.assertEqual(err.exception.code, 2)
            self.assertIn('the next step waits for a run to end', str(err.exception))
        with patch.object(self.rc, 'builder_state', return_value=({}, {'cap': 7})):
            self.h.guard(dict(req), 'codex')
        current = self.cfg / 'dispatched.json'
        current.write_text(json.dumps(dict(self.runs[-1][1], queue='fleet:current')))
        for slots in (None, '3 7'):
            with self.subTest(parent_slots=slots), patch.dict(os.environ, HARNESS_DISPATCHED=str(current)):
                if slots is None:
                    os.environ.pop('HARNESS_SLOTS', None)
                else:
                    os.environ['HARNESS_SLOTS'] = slots
                self.h.guard(dict(req), 'agy')
                self.assertEqual(self.count_calls[-1]['except_qid'], 'fleet:current')
                self.runs.append((None, {'repo': str(self.cfg), 'topic': 'one-more'}))
                with self.assertRaises(self.h.Failed):
                    self.h.guard(dict(req), 'agy')
                self.runs.pop()

    def test_attended_research_claim_checks_own_cap_before_start(self):
        self._harness_setup()
        self.require_lock = True
        def research(ctx, req):
            why = ctx.claim()
            if why:
                self.h.fail(why, 2)
            self.fail('the full owner started another research run')
        with patch.object(self.h, 'chosen', return_value=[SimpleNamespace(run=lambda *a: None, research=research)]), \
                patch.object(self.h, 'guard'), patch.object(self.h, 'request', return_value={'mode': 'research', 'prompt': 'x'}):
            self.assertEqual(self.h.cmd_run({'harness': 'codex'}), 2)
        self.assertTrue(any(c.get('own_only') for c in self.count_calls))
        self.assertFalse(self.locked)

    def test_orca_resume_excludes_only_the_targets_fresh_busy_slot(self):
        loader = importlib.machinery.SourceFileLoader
        oa = loader('owncap_orca', str(B / 'harness_adapters/orca.py')).load_module()
        vendor_slots = self.rc.vendor_slots
        self._harness_setup()
        self.runs.pop()
        worker = {'harness': 'orca', 'session_id': 'dispatch-a', 'state': 'working', 'cwd': str(self.cfg),
                  'native': {'agent': 'codex', 'terminal': 'term_a'}}
        adapter = SimpleNamespace(vendor_live=lambda ctx: [worker])
        def load(name, path):
            if name == 'harness_for_rc':
                found = loader(name, path)
                found.exec_module = lambda mod: setattr(mod, 'Ctx', lambda: SimpleNamespace(
                    adapter=lambda name: adapter if name == 'orca' else None))
                return found
            return SimpleNamespace(load_module=lambda: self.q)
        def send(*args, **kwargs):
            # counted under the lock, then sent with it given back: a reservation holds the slot meanwhile
            self.assertFalse(self.locked, 'the resume send runs with the start lock given back')
            self.assertTrue(list(self.q.claims_dir().glob('harness-own*.json')), 'a reservation holds the slot')
            return {'status': 'accepted'}
        for p in (patch('importlib.machinery.SourceFileLoader', side_effect=load),
                  patch.object(self.h, '_load_source', return_value=self.q),
                  patch.object(self.rc, 'vendor_slots', side_effect=vendor_slots),
                  patch.object(self.h, 'one_here', side_effect=lambda *a: (oa, worker, SimpleNamespace())),
                  patch.object(self.h, 'request', side_effect=lambda args: dict(args)),
                  patch.object(self.h, 'repo_root', return_value=str(self.cfg)),
                  patch.object(self.h, 'public_repo', return_value=False),
                  patch.object(self.h, 'vendor_fence', return_value=None),
                  patch.object(self.h, 'spawn_refusal', return_value=None),
                  patch.object(self.h, 'depth_refusal', return_value=None),
                  patch.object(self.h, 'run_slots', return_value=(4, 7)), patch.object(self.h, 'show'),
                  patch.object(self.h, 'warn'), patch.object(oa, '_one', return_value=worker),
                  patch.object(oa, '_must', side_effect=send)):
            p.start()
            self.addCleanup(p.stop)
        self.assertEqual(self.q.busy('unused', own_only=True), 4)
        self.assertIsNotNone(self.h.own_run_refusal(worker=('orca', 'another-worker')))
        self.assertEqual(self.h.cmd_resume({'prompt': 'continue'}), 0)
        self.assertEqual(oa._must.call_count, 1)
        self.assertEqual(self.count_calls[-1]['except_worker'], ('orca', 'dispatch-a'))
        self.assertFalse(self.locked)
        worker['state'] = 'idle'
        self.runs.append((None, {'repo': str(self.cfg), 'topic': 'fourth'}))
        self.assertEqual(self.h.cmd_resume({'prompt': 'continue'}), 2)
        self.assertEqual(oa._must.call_count, 1)   # a parked target holds no slot to exclude
        self.runs.pop()
        self.assertEqual(self.h.cmd_resume({'prompt': 'continue'}), 0)
        self.assertEqual(oa._must.call_count, 2)
        # The early snapshot is no exemption: becoming parked before the locked check needs new room.
        worker['state'] = 'working'
        guard = self.h.guard
        def parked_after_guard(req, name):
            guard(req, name)
            worker['state'] = 'idle'
            self.runs.append((None, {'repo': str(self.cfg), 'topic': 'taken-meanwhile'}))
        with patch.object(self.h, 'guard', side_effect=parked_after_guard):
            self.assertEqual(self.h.cmd_resume({'prompt': 'continue'}), 2)
        self.assertEqual(oa._must.call_count, 2)
        self.assertFalse(self.locked)

    def test_delayed_research_is_cancelled_before_its_slot_is_released(self):
        cx = importlib.machinery.SourceFileLoader('owncap_research_cx', str(B / 'harness_adapters/codex.py')).load_module()
        research_live = self.rc.research_live
        self._harness_setup()
        self.runs.pop()
        allow_wrapper = threading.Event()
        wrappers, acknowledgements = [], []
        def detach(fn, **kwargs):
            def delayed():
                if allow_wrapper.wait(timeout=5):
                    fn()
            thread = threading.Thread(target=delayed)
            wrappers.append(thread)
            thread.start()
        def started():
            self.assertTrue(self.locked)
            rows = cx._records()
            self.assertTrue(rows)
            self.assertTrue(all(rec.get('pid') or rec.get('ended') for _, rec in rows),
                            'research must acknowledge or cancel before giving its slot back')
            acknowledgements.append(True)
            self.h.release_slot()
        for p in (patch.dict(os.environ, HARNESS_RUNS_DIR=str(self.cfg / 'research-runs'), DISPATCH_RC_VENDORS='1'),
                  patch.object(self.rc, 'research_live', side_effect=research_live),
                  patch.object(self.rc, 'running', return_value=True),
                  patch.object(cx, '_runs_dir', return_value=str(self.cfg / 'research-runs')),
                  patch.object(cx, '_git', return_value='claude/laptop/2026-11-11-test'),
                  patch.object(cx, '_codex_home', return_value=str(self.cfg)),
                  patch.object(cx, '_start_wait', return_value=0.02), patch.object(cx, '_detach', side_effect=detach),
                  patch.object(cx, 'open', side_effect=lambda path, *a, **kw: io.StringIO()
                               if str(path).endswith(('.log', '.jsonl')) else open(path, *a, **kw), create=True),
                  patch.object(cx.subprocess, 'Popen', side_effect=AssertionError('a cancelled research wrapper spawned'))):
            p.start()
            self.addCleanup(p.stop)
        ctx = SimpleNamespace(coding=str(B.parent), started=started, fail=self.h.fail)
        for attended in (False, True):
            with self.subTest(attended=attended):
                allow_wrapper.clear()
                wrappers.clear()
                self.assertIsNone(self.h.research_room(ctx, own_only=attended))
                self.assertTrue(self.locked)
                added = False
                try:
                    with self.assertRaises(self.h.Failed) as err:
                        cx._start(ctx, {'prompt': 'test'}, str(self.cfg), None, 'research',
                                  extra={'mode': 'research'}, argv=['codex'], env={})
                    self.assertEqual(err.exception.code, 2)
                    self.assertIn('the next step waits for a run to end', str(err.exception))
                    self.assertFalse(self.locked)
                    self.assertEqual(self.rc.research_live(), [])
                    def ordinary():
                        self.runs.append((None, {'repo': str(self.cfg), 'topic': 'fourth'}))
                    self.h.ordinary_call(SimpleNamespace(), {}, 'agy', ordinary)
                    added = True
                    self.assertEqual(self.q.busy('unused', own_only=True), 4)
                finally:
                    allow_wrapper.set()
                    for thread in wrappers:
                        thread.join(timeout=5)
                    self.h.release_slot()
                    if added:
                        self.runs.pop()
                self.assertFalse(any(t.is_alive() for t in wrappers))
                cx.subprocess.Popen.assert_not_called()
                self.assertEqual(self.rc.research_live(), [])
        self.assertEqual(len(acknowledgements), 2)

    def test_concurrent_codex_runs_and_resumes_register_under_the_own_lock(self):
        cx = importlib.machinery.SourceFileLoader('owncap_codex', str(B / 'harness_adapters/codex.py')).load_module()
        self._harness_setup()
        self.runs.pop()   # three owner runs, one of four own slots left; seven machine slots
        gate, finish, start_lock = threading.Barrier(2), threading.Event(), threading.Lock()
        lock_requested = threading.Event()
        wrappers, spawned, counted = [], [], []
        original_guard = self.h.guard
        def guard(req, harness):
            original_guard(req, harness)
            gate.wait(timeout=5)   # both early checks pass before either adapter starts
        def lock(**kwargs):
            lock_requested.set()
            self.assertTrue(start_lock.acquire(timeout=5))
            return 'ordinary-lock'
        def unlock(token):
            self.assertEqual(token, 'ordinary-lock')
            start_lock.release()
        def detach(fn, **kwargs):
            thread = threading.Thread(target=fn)
            wrappers.append(thread)
            thread.start()
        class Process:
            def __init__(proc, *args, **kwargs):
                self.assertTrue(start_lock.locked(), 'spawn must hold the start lock')
                proc.pid = 10000 + len(spawned)
                spawned.append(proc)
                proc.stdin = io.StringIO()
                proc.stdout = io.StringIO(json.dumps({'type': 'thread.started', 'thread_id': str(proc.pid)}) + '\n')
            def wait(proc, *args):
                finish.wait(timeout=5)
                return 0
            def poll(proc):
                return 0 if finish.is_set() else None
        update = cx._update
        make_scratch = tempfile.mkdtemp
        def register(path, **kwargs):
            if 'pid' in kwargs:
                self.assertTrue(start_lock.locked(), 'registration must hold the start lock')
                counted.append(kwargs['pid'])
            return update(path, **kwargs)
        # no registry (pick's None): these runs start in the native home, as before the login road picked one.
        # The pick is patched, not stubbed on PATH: subprocess.Popen below is this case's stand-in process
        for p in (patch.object(__import__('login_road'), 'picked', return_value=None),
                  patch.object(self.h, 'guard', side_effect=guard),
                  patch.object(self.h, 'repo_root', return_value=str(self.cfg)),
                  patch.object(self.h, 'public_repo', return_value=False),
                  patch.object(self.h, 'vendor_fence', return_value=None),
                  patch.object(self.h, 'spawn_refusal', return_value=None),
                  patch.object(self.h, 'depth_refusal', return_value=None),
                  patch.object(self.h, 'run_slots', return_value=(3, 7)),
                  patch.object(self.h, 'machine', return_value='laptop'),
                  patch.object(self.h, 'chosen', return_value=[cx]), patch.object(self.h, 'show'),
                  patch.object(self.h, 'request', side_effect=lambda args: dict(args)),
                  patch.object(self.q, 'start_lock', side_effect=lock),
                  patch.object(self.q, 'start_unlock', side_effect=unlock),
                  patch.object(self.rc, 'vendor_slots', side_effect=lambda: len(cx.harness_live(None))),
                  patch.object(cx, '_runs_dir', return_value=str(self.cfg / 'ordinary-runs')),
                  patch.object(cx, '_git', return_value='claude/laptop/2026-11-11-test'),
                  patch.object(cx, '_codex_home', return_value=str(self.cfg)),
                  patch.object(cx, 'child_env', return_value={}), patch.object(cx, '_argv', return_value=['codex']),
                  patch.object(cx, '_detach', side_effect=detach), patch.object(cx, '_update', side_effect=register),
                  patch.object(cx, '_running', side_effect=lambda rec: isinstance(rec.get('pid'), int)),
                  patch.object(cx, '_pstart', return_value='fixture-start'), patch.object(cx, '_goal', return_value=None),
                  patch.object(cx, '_observed', return_value=(None, None)), patch.object(cx, '_start_wait', return_value=3),
                  patch.object(cx, 'open', side_effect=lambda path, *a, **kw: io.StringIO()
                               if str(path).endswith(('.log', '.jsonl')) else open(path, *a, **kw), create=True),
                  patch.object(cx.subprocess, 'Popen', Process),
                  patch.object(cx.tempfile, 'mkdtemp', side_effect=lambda **kw: make_scratch(prefix='ordinary-', dir=self.cfg))):
            p.start()
            self.addCleanup(p.stop)
        req = {'harness': 'codex', 'cwd': str(self.cfg), 'prompt': 'test'}
        prior = {'harness': 'codex', 'session_id': 'prior-thread', 'state': 'completed', 'cwd': str(self.cfg),
                 'native': {'repo': str(self.cfg)}}
        with patch.object(self.h, 'one_here', side_effect=lambda *a: (cx, prior, self.h.Ctx())):
            for verb in ('run', 'resume'):
                with self.subTest(verb=verb):
                    results, errors = [], []
                    def call():
                        try:
                            results.append(getattr(self.h, 'cmd_' + verb)(dict(req)))
                        except BaseException as e:
                            errors.append(e)
                    finish.clear()
                    spawned.clear(); counted.clear(); wrappers.clear()
                    callers = [threading.Thread(target=call) for _ in range(2)]
                    try:
                        for thread in callers:
                            thread.start()
                        for thread in callers:
                            thread.join(timeout=5)
                        self.assertFalse(any(t.is_alive() for t in callers))
                        self.assertEqual(errors, [])
                        self.assertEqual(sorted(results), [0, 2])
                        self.assertEqual(len(spawned), 1)
                        self.assertEqual(counted, [spawned[0].pid])
                        self.assertEqual(self.q.busy('unused', own_only=True), 4)
                        self.assertFalse(start_lock.locked())
                    finally:
                        finish.set()
                        for thread in wrappers:
                            thread.join(timeout=5)
            # A detached wrapper may wait longer than the caller's startup deadline. Both verbs
            # must cancel it before returning, including when its later slot decision would refuse.
            self.h.guard.side_effect = original_guard
            cx._start_wait.return_value = 0.02
            for verb in ('run', 'resume'):
                for full in (False, True):
                    with self.subTest(verb=verb, delayed_slot=True, full=full):
                        results, errors = [], []
                        spawned.clear(); counted.clear(); wrappers.clear()
                        lock_requested.clear()
                        self.h.show.reset_mock()
                        start_lock.acquire()
                        caller = threading.Thread(target=call)
                        added = False
                        with patch.object(self.h, 'warn') as warning:
                            try:
                                caller.start()
                                self.assertTrue(lock_requested.wait(timeout=2))
                                if full:
                                    self.runs.append((None, {'repo': str(self.cfg), 'topic': 'taken-meanwhile'}))
                                    added = True
                                caller.join(timeout=2)
                                self.assertFalse(caller.is_alive(), 'startup timeout must end the caller')
                                self.assertEqual(errors, [])
                                self.assertEqual(results, [2])
                                self.h.show.assert_not_called()
                                self.assertIn('the next step waits for a run to end', warning.call_args.args[0])
                                self.assertIn('cancelled before spawn', warning.call_args.args[0])
                            finally:
                                start_lock.release()
                                caller.join(timeout=5)
                                for thread in wrappers:
                                    thread.join(timeout=5)
                                if added:
                                    self.runs.pop()
                        self.assertFalse(any(t.is_alive() for t in wrappers))
                        self.assertEqual(spawned, [], 'a cancelled wrapper must never spawn after its lock clears')
                        self.assertEqual(counted, [])
                        self.assertFalse(start_lock.locked())

    def test_other_ordinary_starts_reserve_their_slot_and_release_the_lock(self):
        self._harness_setup()
        self.runs.pop()
        ctx = SimpleNamespace()
        self.reserved = {}
        def reswrite(qid, tag, r):
            self.assertTrue(self.locked, 'the reservation is written under the start lock')
            self.reserved[(qid, tag)] = r
        def unreserve(qid, tag=None, label=''):
            self.reserved.pop((qid, tag), None)
        for p in (patch.object(self.q, '_reswrite', side_effect=reswrite),
                  patch.object(self.q, 'unreserve', side_effect=unreserve),
                  patch.object(self.q, 'held', side_effect=lambda *a, **k: list(self.reserved.values()))):
            p.start()
            self.addCleanup(p.stop)
        for vendor in ('agy', 'orca'):
            req = {'agent': 'codex'}
            def start():
                # the adapter's slow work runs with the lock given back and the slot held by the reservation
                self.assertFalse(self.locked)
                self.assertEqual(len(self.reserved), 1)
                self.assertEqual(self.q.busy('launchctl', own_only=True), 4)
                self.runs.append((None, {'repo': str(self.cfg), 'topic': 'new'}))
                ctx.registered()   # the adapter's own record counts it now: the reservation goes at once
                self.assertEqual(self.reserved, {})
                self.assertEqual(self.q.busy('launchctl', own_only=True), 4, 'one starting run holds one own slot')
                return 'registered'
            self.assertEqual(self.h.ordinary_call(ctx, req, vendor, start), 'registered')
            self.assertFalse(self.locked)
            self.assertEqual(self.reserved, {}, 'the reservation goes once the adapter registered')
            with self.assertRaises(self.h.Failed) as err:
                self.h.ordinary_call(ctx, req, vendor, start)
            self.assertEqual(err.exception.code, 2)
            self.assertIn('the next step waits for a run to end', str(err.exception))
            self.assertFalse(self.locked)
            self.runs.pop()
            def broken():
                self.assertFalse(self.locked)
                raise OSError('adapter failed before registration')
            with self.assertRaises(OSError):
                self.h.ordinary_call(ctx, req, vendor, broken)
            self.assertFalse(self.locked)
            self.assertEqual(self.reserved, {}, 'a failed start gives its reservation back')
        self.base.unlink()
        self.assertEqual(self.h.ordinary_call(ctx, {}, 'agy', lambda: self.locked), False)

    def test_absent_own_cap_never_loads_the_queue(self):
        self._harness_setup()
        self.base.unlink()
        with patch('importlib.machinery.SourceFileLoader', side_effect=SyntaxError('a broken dispatch-queue')), \
                patch.object(self.h, '_load_source', side_effect=SyntaxError('a broken dispatch-queue')):
            self.assertIsNone(self.h.own_run_refusal())
            with self.h.ordinary_slot({'agent': 'codex'}, 'agy', reserve=True) as why:
                self.assertIsNone(why)
            self.assertIsNone(self.h.research_room(SimpleNamespace(coding=str(B.parent)), hold=False, own_only=True))
            self.base.write_text('laptop:4\n')
            self.assertIn('cannot be read', self.h.own_run_refusal())

    def test_retry_meets_the_locked_own_count(self):
        self._harness_setup()
        rec = {'harness': 'orca', 'cwd': str(self.cfg), 'native': {'agent': 'codex'}}
        mod = SimpleNamespace(retry=lambda *a: self.fail('a full owner retried a worker'))
        with patch.object(self.h, 'one_here', return_value=(mod, rec, SimpleNamespace())), \
                patch.object(self.h, 'request', return_value={}), patch.object(self.h, 'guard'):
            self.assertEqual(self.h.cmd_retry({}), 2)
        self.assertFalse(self.locked)

    def test_codex_refusal_before_spawn_reads_canceled_and_leaves_nothing(self):
        cx = importlib.machinery.SourceFileLoader('owncap_codex', str(B / 'harness_adapters' / 'codex.py')).load_module()
        d = Path(self.tmp.name) / 'runs'
        d.mkdir()
        scratch = Path(tempfile.mkdtemp(prefix='codex-run-', dir=self.tmp.name))
        path = str(d / 'r.json')
        Path(path).write_text(json.dumps({'events': str(d / 'e'), 'log': str(d / 'l'), 'scratch': str(scratch)}))
        why = 'the own run cap (4 of 4 own runs busy); the next step waits for a run to end'
        cx._wrap(path, ['true'], '', str(d), slot=lambda: contextlib.nullcontext(why), startup=True)
        rec = json.loads(Path(path).read_text())
        self.assertEqual(rec['refused'], why)
        self.assertEqual(cx._end_state(rec), 'canceled', 'helm never cards a refused start as failed')
        self.assertFalse(scratch.exists(), 'the refused run leaves no scratch dir')
        self.assertFalse(os.path.exists(path + '.start'), 'nor its startup gate file')
        p2 = str(d / 'r2.json')
        Path(p2).write_text(json.dumps({'events': str(d / 'e2'), 'log': str(d / 'l2')}))
        rec2 = cx._startup_result(p2)
        self.assertEqual(cx._end_state(rec2), 'canceled', 'a startup timeout reads canceled too')
        self.assertFalse(os.path.exists(p2 + '.start'), 'the parent\'s cancel drops the gate file')

    def test_a_dead_harness_frees_its_own_reservation(self):
        q = importlib.machinery.SourceFileLoader('owncap_q_dead', str(B / 'dispatch-queue')).load_module()
        with patch.object(q, 'claims_dir', return_value=self.cfg / 'claims'), \
                patch.object(q, 'rc_mod', return_value=SimpleNamespace(alive=lambda pid: pid == os.getpid())):
            (self.cfg / 'claims').mkdir()
            for pid in (os.getpid(), 2 ** 22 + 1):
                qid = 'harness-own:agy:%d' % pid
                q._reswrite(qid, 'own', {'qid': qid, 'at': q.now(), 'pid': pid})
            self.assertEqual(sorted(r['pid'] for r in q.reservations('launchctl').values()), [os.getpid()])

    def test_failed_core_import_requires_both_layers_to_be_absent(self):
        projects = self.cfg / 'regatta/projects'
        projects.parent.mkdir()
        projects.write_text('relative/projects\n')  # actual core initialization fails, without mocking imports
        (self.cfg / 'wharf-runs/run-cap').write_text('laptop:7\n')
        env = dict(os.environ, DISPATCH_RC_VENDORS='0')
        probe = ('import importlib.machinery, sys; '
                 'm=importlib.machinery.SourceFileLoader("nocore_rc",sys.argv[1]).load_module(); '
                 'assert m.common is None; print(m.own_cap())')
        def own_room():
            return subprocess.run([sys.executable, str(B / 'dispatch-rc'), 'own-room', str(self.cfg), 'next', '4'],
                                  env=env, capture_output=True, text=True, timeout=20)
        result = subprocess.run(['bash', str(B / 'dispatch'), '--cap'], env=env,
                                capture_output=True, text=True, timeout=20)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, '7'), result.stderr)
        result = subprocess.run([sys.executable, '-c', probe, str(B / 'dispatch-rc')], env=env,
                                capture_output=True, text=True, timeout=20)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, 'None'), result.stderr)
        self.assertEqual(own_room().returncode, 0)
        for layer in (self.base, self.live):
            with self.subTest(layer=layer.relative_to(self.cfg)):
                layer.write_text('laptop:4\n')
                result = own_room()
                self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
                self.assertIn('the next step waits for a run to end', result.stdout)
                layer.unlink()
        self.assertEqual(own_room().returncode, 0)

    def test_core_fallback_cannot_assume_absence_after_a_stat_error(self):
        lstat = Path.lstat
        def denied(path, *args, **kwargs):
            if path == self.live:
                raise PermissionError('fixture stat denied')
            return lstat(path, *args, **kwargs)
        with patch.object(self.rc, 'common', None), patch.object(Path, 'lstat', denied):
            self.assertEqual(self.rc.own_cap(), 0)
            self.assertIn('the next step waits for a run to end', self.rc.own_refusal(4))

STUB = r'''#!/usr/bin/env python3
import json, os, pathlib, subprocess, sys, time
a=sys.argv[1:]
if a == ['login','status']:
    gate=os.environ.get('PREFLIGHT_GATE')
    if gate:
        path=pathlib.Path(gate)
        n=int(path.read_text())+1 if path.exists() else 1
        path.write_text(str(n))
        if n==2:
            path.with_suffix('.ready').touch()
            deadline=time.monotonic()+60
            while not path.with_suffix('.release').exists():
                assert time.monotonic()<deadline, 'preflight was never released'
                time.sleep(.05)
    sys.exit(0)
if a == ['debug','models','--bundled']:
    print(json.dumps({'models':[{'slug':'gpt-6.1-sol','supported_reasoning_levels':[{'effort':'high'},{'effort':'xhigh'}]}]})); sys.exit(0)
assert a.pop(0)=='exec', a
flags={}; conf=[]; disabled=[]
while a and a[0].startswith('-') and a[0]!='-':
    x=a.pop(0)
    if x in ('--json','--approve-for-me','--dangerously-bypass-hook-trust'): flags[x]=True
    elif x in ('-c','-C','-m','--disable','--enable'):
        val=a.pop(0)
        if x=='-c': conf.append(val)
        elif x=='--disable': disabled.append(val)
        elif x=='--enable': assert val=='hooks'; flags[x]=val
        else: flags[x]=val
    else: raise AssertionError('unknown real CLI flag '+x)
assert flags.get('--json') and flags.get('--approve-for-me')
assert flags.get('-m')=='gpt-6.1-sol'
assert 'default_permissions="regatta-fence"' in conf
assert any(x.startswith('permissions.regatta-fence.filesystem=') for x in conf)
assert 'mcp_servers={}' in conf and 'apps' in disabled and 'plugins' in disabled
assert not os.environ.get('CLAUDE_CODE_SESSION_ID') and not os.environ.get('CLAUDECODE')
assert os.environ.get('REGATTA_WORKTREE')==flags['-C']
assert os.environ.get('PLAN_HARNESS')=='codex'
assert not any(k.startswith('DISPATCH_') and k not in ('DISPATCH_DEPTH','DISPATCH_MAX_DEPTH') for k in os.environ)
assert os.environ.get('DISPATCH_DEPTH','').isdigit() and int(os.environ['DISPATCH_DEPTH'])>=1
mode='build'
review_sub=bool(a) and a[0]=='review'   # the real CLI's review mode: it answers in its own shape (probed, 0.166.0)
if review_sub: a.pop(0)
elif a and a[0]=='resume': mode='resume'; a.pop(0); assert a.pop(0)=='builder-thread'
assert a==['-'], a
prompt=sys.stdin.read(); assert len(prompt.encode())<=65536
fs=[x for x in conf if x.startswith('permissions.regatta-fence.filesystem=')][0]
own=json.dumps(os.path.realpath(flags['-C']))
if prompt.startswith('You judge one git merge.'):   # queue-no-eat S14: a merge judge, a read-only turn
    mode='judge'
    assert own+'="read"' in fs and own+'="write"' not in fs, fs
    assert 'permissions.regatta-fence.extends=":read-only"' in conf, conf
elif 'perform that review' in prompt or 'fresh verifier' in prompt or 'You reformat a review' in prompt:
    mode='review'
    assert own+'="read"' in fs and own+'="write"' not in fs, fs
    assert 'permissions.regatta-fence.extends=":read-only"' in conf, conf
else:
    assert 'permissions.regatta-fence.extends=":workspace"' in conf, conf
if 'You are its merge turn' in prompt: mode='merge'
if mode=='resume' and 'are not yet read' in prompt: mode='continue'   # vendor-foreground's one continuation
wt=pathlib.Path(flags['-C']); f=wt/'f.py'
if os.environ.get('CHECKPOINT_STUB') and mode in ('build','continue'):
    exec(compile(pathlib.Path(os.environ['CHECKPOINT_STUB']).read_text(), 'checkpoint-stub', 'exec'))
effort=next((x.split('=',1)[1].strip('"') for x in conf if x.startswith('model_reasoning_effort=')),None)
with open(os.environ['AUDIT'],'a') as out: out.write(json.dumps({'mode':mode,'prompt':prompt,'effort':effort,
    'relay':os.environ.get('KEEL_CHROME',''),'chrome':os.environ.get('CHROME',''),
    'render_dir':os.environ.get('REGATTA_RENDER_DIR',''),'tmpdir':os.environ.get('TMPDIR',''),
    'head':subprocess.check_output(['git','-C',str(wt),'rev-parse','HEAD'],text=True).strip()})+'\n')
if os.environ.get('WRITE_ENDING'):
    rec=pathlib.Path(os.environ['WRITE_ENDING']); d=json.loads(rec.read_text())
    d['ending']='requeued by the fixture'; rec.write_text(json.dumps(d))
    print(json.dumps({'type':'thread.started','thread_id':'builder-thread'}))
    print(json.dumps({'type':'turn.failed','error':{'message':'stopped'}}))
    sys.exit(1)
if os.environ.get('FAIL_EXIT_QUIET'):
    sys.stderr.write(os.environ.get('STDERR_TEXT','')+'\n'); sys.exit(1)
if os.environ.get('SLOW_CONTINUE') and mode=='continue':   # a continuation cut by the time cap, half done
    f.write_text('half\n'); __import__('time').sleep(120)
if os.environ.get('FAIL_CONTINUE') and mode=='continue':
    f.write_text('half\n'); (wt/'stray.txt').write_text('half\n')   # a failed continuation's half-done edits
    subprocess.run(['git','init','-q',str(wt/'nested')],check=True)   # and a nested repo, a gitlink to commit_dirty
    subprocess.run(['git','-C',str(wt/'nested'),'commit','-q','--allow-empty','-m','nested'],check=True)
    print(json.dumps({'type':'thread.started','thread_id':'builder-thread'}))
    print(json.dumps({'type':'turn.failed','error':{'message':'fixture continuation failure'}}))
    sys.exit(1)
if os.environ.get('FAIL_BEFORE_COMMIT'):
    print(json.dumps({'type':'thread.started','thread_id':'builder-thread'}))
    print(json.dumps({'type':'turn.failed','error':{'message':'fixture failure before commit'}}))
    sys.exit(1)
if mode=='judge':   # its verdict line last, as remedy.verdict_of reads it; MERGE_JUDGE pass (the default) or fail
    what=os.environ.get('MERGE_JUDGE','pass')
    verdict=json.dumps({'main':'kept','branch':'kept' if what=='pass' else 'lost',
                        'verdict':'pass' if what=='pass' else 'fail','why':'the codex stand-in said '+what})
    print(json.dumps({'type':'thread.started','thread_id':'judge-thread'}))
    print(json.dumps({'type':'item.completed','item':{'type':'agent_message','text':'Read the three diffs.\n'+verdict}}))
    print(json.dumps({'type':'turn.completed','usage':{'input_tokens':9,'output_tokens':4}}))
    sys.exit(0)
if mode=='merge':   # merge-hold-heal D1-B: a fresh turn of the builder's own CLI on the launcher's open merge
    subprocess.run([sys.executable,os.environ['MERGE_TURN_HELPER'],str(wt)],input=prompt,text=True,check=True)
    if os.environ.get('MERGE_PLANT_HOOK'):
        gd = pathlib.Path(subprocess.check_output(['git','rev-parse','--path-format=absolute','--git-common-dir'],cwd=wt,text=True).strip())
        hook = gd/'hooks/pre-push'
        hook.parent.mkdir(exist_ok=True)
        hook.write_text('#!/bin/sh\nexit 0\n'); hook.chmod(0o755)
    print(json.dumps({'type':'thread.started','thread_id':'merge-thread'}))
    print(json.dumps({'type':'item.completed','item':{'type':'agent_message','text':'merge turn done'}}))
    print(json.dumps({'type':'turn.completed','usage':{'input_tokens':7,'output_tokens':3}}))
    sys.exit(0)
if mode=='review':
    thread='review-'+str(len(open(os.environ['AUDIT']).readlines()))
    if 'You reformat a review' in prompt: text=os.environ.get('REFORMATTED','NO_FINDINGS')
    elif 'name: code-reviewer' in prompt:
        assert 'answer NO_FINDINGS' not in prompt, 'the code reviewer is asked for a JSON list only'
        text=os.environ.get('CODE_REVIEW_TEXT','[]')
    elif 'fresh verifier' in prompt and os.environ.get('FIX_ELSEWHERE') and "narrow round's slice" in prompt \
            and "The last round's confirmed findings" not in prompt:
        # a narrow verifier that is not handed the findings judges a finding outside the slice by the slice alone
        text='f.py:1 — [S2] bad result\nverdict: OK-BUT\nevidence: the slice does not touch f.py\nfix: none'
    elif 'fresh verifier' in prompt: text=os.environ.get('VERIFIER_TEXT') or 'f.py:1 — [S2] bad result\nverdict: WRONG\nevidence: bad input produces bad output\nfix: write fixed'
    elif os.environ.get('CLEAN_REVIEWS'): text=os.environ.get('CLEAN_TEXT','NO_FINDINGS')
    elif os.environ.get('FIND_UNTIL_NARROW'):   # every full round finds; the narrow round past the cap finds nothing
        unfixed='f.py:1' in prompt.split('narrow round past the review cap',1)[-1] and f.read_text().strip()=='bad'
        if os.environ.get('NARROW_KILL') and 'narrow round past the review cap' in prompt:
            import signal, time; os.kill(os.getppid(), signal.SIGTERM); time.sleep(30)   # a bootout mid-round
        if os.environ.get('NARROW_PROSE') and 'narrow round past the review cap' in prompt: text='looks fine to me'
        else: text='NO_FINDINGS' if 'narrow round past the review cap' in prompt and not unfixed else 'f.py:1 — [S2] bad result\nverdict: WRONG\nevidence: bad input produces bad output\nfix: write fixed'
    elif f.read_text().strip()=='bad' or os.environ.get('ALWAYS_FIND'): text='f.py:1 — [S2] bad result\nverdict: WRONG\nevidence: bad input produces bad output\nfix: write fixed'
    else: text='NO_FINDINGS'
else:
    thread='builder-thread'
    if mode=='continue': pass   # the continuation only reads what the turn before started
    elif os.environ.get('DIRTY_TURN'):
        (wt/'decision.md').write_text('D1\n')
    elif os.environ.get('LEAVE_CONFLICT'):
        sub=wt/'sub'; sub.mkdir(exist_ok=True)
        (sub/'conflict.py').write_text('<<<<<<< HEAD\nours\n=======\ntheirs\n>>>>>>> main\n')
    elif os.environ.get('LEAVE_PROTECTED'):
        p=wt/os.environ['LEAVE_PROTECTED']; p.parent.mkdir(parents=True,exist_ok=True); p.write_text('secret\n')
    elif os.environ.get('COMMIT_PROTECTED'):
        p=wt/os.environ['COMMIT_PROTECTED']; p.parent.mkdir(parents=True,exist_ok=True); p.write_text('secret\n')
        subprocess.run(['git','add','-f',os.environ['COMMIT_PROTECTED']],cwd=wt,check=True)
        subprocess.run(['git','commit','-qm','fixture: committed protected'],cwd=wt,check=True)
    elif os.environ.get('LEAVE_UNCOMMITTED'):
        f.write_text('bad\n' if mode=='build' else 'fixed\n')
        sub=wt/'sub'; sub.mkdir(exist_ok=True); (sub/'added.txt').write_text('added\n')
        (wt/'ignored.tmp').write_text('ignored\n')
        (wt/'notes.md').write_text('Heading\n=======\nBody.\n')
        if os.environ.get('LOCK_GIT'):
            gd=subprocess.run(['git','rev-parse','--absolute-git-dir'],cwd=wt,capture_output=True,text=True,check=True).stdout.strip()
            (pathlib.Path(gd)/'index.lock').write_text('locked\n')
    elif os.environ.get('DOCS_BUILD') and mode=='build':
        p=wt/'docs/record.md'; p.parent.mkdir(parents=True,exist_ok=True); p.write_text('documentation\n')
        subprocess.run(['git','add',str(p)],cwd=wt,check=True)
        subprocess.run(['git','commit','-qm','fixture: docs build'],cwd=wt,check=True)
    elif mode=='resume' and os.environ.get('DOCS_FIRST_FIX') and not pathlib.Path(os.environ['DOCS_FIRST_FIX']).exists():
        pathlib.Path(os.environ['DOCS_FIRST_FIX']).write_text('1\n')   # the first check fix stays in docs
        p=wt/'docs/record.md'; p.parent.mkdir(parents=True,exist_ok=True); p.write_text('documentation, again\n')
        subprocess.run(['git','add',str(p)],cwd=wt,check=True)
        subprocess.run(['git','commit','-qm','fixture: docs fix'],cwd=wt,check=True)
    elif not os.environ.get('NO_COMMIT'):
        f.write_text('bad\n' if mode=='build' else ('fixed = 1\n'*105 if os.environ.get('FIX_GROWS') else 'fixed\n'))
        if mode=='resume' and os.environ.get('FIX_TO_DOCS'):
            f.write_text('start\n')
            p=wt/'docs/record.md'; p.parent.mkdir(parents=True,exist_ok=True); p.write_text('documentation\n')
            subprocess.run(['git','add',str(p)],cwd=wt,check=True)
        subprocess.run(['git','add','f.py'],cwd=wt,check=True)
        if mode=='resume' and os.environ.get('FIX_ELSEWHERE'):
            f.write_text('bad\n'); subprocess.run(['git','add','f.py'],cwd=wt,check=True)   # the fix misses f.py
        if mode=='resume' and (os.environ.get('ALWAYS_FIND') or os.environ.get('FIND_UNTIL_NARROW')):
            # each fix turn changes something, so the narrow round past the cap has a fix to read
            c=wt/'fixes.txt'; c.write_text(str(int(c.read_text()) + 1 if c.exists() else 1)+'\n')
            subprocess.run(['git','add','fixes.txt'],cwd=wt,check=True)
        if mode=='build' and os.environ.get('RENDER_IN_TURN'):
            (wt/'page.html').write_text('<!doctype html><p>hello</p>\n')
            r=subprocess.run([os.environ['KEEL_CHROME'],'--headless=new','--window-size=300,200','--screenshot=shot.png','page.html'],
                             cwd=wt,capture_output=True,text=True)
            assert r.returncode==0, r.stderr
            for line in r.stderr.splitlines():
                if line.startswith('CHROME_LOG:') and os.environ.get('CHROME_LOG'):
                    open(os.environ['CHROME_LOG'],'a').write(line.split(':',1)[1]+'\n')
            subprocess.run(['git','add','page.html','shot.png'],cwd=wt,check=True)
        subprocess.run(['git','commit','--allow-empty','-qm','fixture: '+mode],cwd=wt,check=True)
    if os.environ.get('EDIT_BRIEF') and mode=='build':
        own=wt/'docs/handoff/2026-11-04-build.md'
        own.write_text(own.read_text()+'Status: built.\n')
        subprocess.run(['git','add',str(own)],cwd=wt,check=True)
        subprocess.run(['git','commit','-qm','fixture: own brief edited'],cwd=wt,check=True)
    if os.environ.get('REWRITE_BRIEF') and mode=='resume':   # a fix turn rewrites its own brief for the next step
        own=wt/'docs/handoff/2026-11-04-build.md'; own.parent.mkdir(parents=True,exist_ok=True)
        own.write_text('The next step.\n')
        subprocess.run(['git','add',str(own)],cwd=wt,check=True)
        subprocess.run(['git','commit','-qm','fixture: the next step, in place'],cwd=wt,check=True)
    if os.environ.get('NEXT_BRIEF'):
        brief=wt/'docs/handoff/2099-01-01-build.md'
        brief.write_text('The next step.\n')
        subprocess.run(['git','add',str(brief)],cwd=wt,check=True)
        subprocess.run(['git','commit','-qm','fixture: next brief'],cwd=wt,check=True)
    hl=os.environ.get('HANDOVER_LINE')
    text=hl if (hl and hl in prompt) else (os.environ.get('BUILD_ANSWER','built') if mode=='build' else 'fixed')
    if os.environ.get('REWRITE_BRIEF') and mode=='resume': text='fixed; the next step: 2026-11-04-build.md'
    # vendor-foreground: a turn that ends on its own background work (WAIT_ANSWER, in the WAIT_ON turn), once; its
    # continuation finishes, or waits again under WAIT_TWICE
    waits=os.environ.get('WAIT_ANSWER')
    if waits and ((mode=='continue' and os.environ.get('WAIT_TWICE'))
                  or (mode!='continue' and os.environ.get('WAIT_ON','build') in (mode,'both'))): text=waits
    elif mode=='continue': text=os.environ.get('BUILD_ANSWER','built')
if review_sub: text='Review comment:\n\n- [P1] Restore it — f.py:1-1\n  The real shape, which no parser here reads.'
if os.environ.get('STDERR_TEXT'): sys.stderr.write(os.environ['STDERR_TEXT']+'\n')
print(json.dumps({'type':'thread.started','thread_id':thread}))
if os.environ.get('RETRY_BLIP'): print(json.dumps({'type':'error','message':'Reconnecting... 1/2'}))
if thread=='builder-thread':   # a command run to its end is no open one; OPEN_COMMAND leaves one started, never completed
    print(json.dumps({'type':'item.started','item':{'id':'c1','type':'command_execution','command':'ls','status':'in_progress'}}))
    print(json.dumps({'type':'item.completed','item':{'id':'c1','type':'command_execution','command':'ls','exit_code':0,'status':'completed'}}))
    if os.environ.get('OPEN_COMMAND') and mode=='build':
        print(json.dumps({'type':'item.started','item':{'id':'c2','type':'command_execution','command':'bash tests/check.sh','status':'in_progress'}}))
print(json.dumps({'type':'item.completed','item':{'type':'agent_message','text':text}}))
print(json.dumps({'type':'turn.completed','usage':{'input_tokens':10,'output_tokens':5}}))
if os.environ.get('FAIL_EXEC'): print(json.dumps({'type':'turn.failed','error':{'message':'fixture failure'}}))
'''


def cmd(*a, **kw):
    try:
        return subprocess.run(list(map(str, a)), capture_output=True, text=True, **kw)
    except subprocess.TimeoutExpired as e:
        # a bound that ran out says where the call was: its output so far, its run log's tail, and what still runs under
        # the suite's folder (a child holding the capture pipe reads as a hang after the call has exited; job 151583421006
        # printed nothing at all)
        def text(x):
            return x.decode(errors="replace") if isinstance(x, bytes) else (x or "")
        log = (kw.get("env") or os.environ).get("DISPATCH_LOG", "")
        tail = Path(log).read_text(errors="replace")[-4000:] if log and Path(log).is_file() else "(no run log)"
        ps = subprocess.run(["ps", "-axww", "-o", "pid=,ppid=,etime=,command="], capture_output=True, text=True,
                            stdin=subprocess.DEVNULL).stdout
        live = "\n".join(l for l in ps.splitlines() if str(T) in l) or "(none)"
        raise AssertionError("%s\n--- stdout so far ---\n%s\n--- stderr so far ---\n%s\n--- %s (tail) ---\n%s\n"
                             "--- still running under %s ---\n%s" % (e, text(e.stdout)[-4000:], text(e.stderr)[-4000:],
                                                                     log or "no DISPATCH_LOG", tail, T, live)) from e


def _hold_re():
    src = (B / "run-vendor").read_text()
    line = next(l for l in src.splitlines() if l.startswith("HOLD_RE = "))
    scope = {"re": __import__("re")}
    exec(line, scope)
    return scope["HOLD_RE"]


HOLD_RE = _hold_re()


class BuilderHookTests(unittest.TestCase):
    """Real sheep gate writes in a scratch home, then the real builder preflights."""
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="builder-hooks.", dir=T)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.env = patch.dict(os.environ, HOME=str(self.root), CODEX_HOME=str(self.root / ".codex"),
                              GEMINI_CLI_HOME=str(self.root / ".gemini"),
                              REGATTA_HOME=str(B.parents[2]), SHEEP_GATE="", CLAUDE_CONFIG_DIR="",
                              ACCOUNTS_FILE=str(self.root / "no-accounts"),
                              SESSIONPIPE_CONFIG=str(self.root / "sessionpipe.json"),
                              SESSIONPIPE_STATE=str(self.root / "state"),
                              XDG_STATE_HOME=str(self.root / "xdg-state"),
                              SHEEP_CODEX=str(self.root / "no-codex"))   # gate's Codex trust: never this host's codex
        self.env.start(); self.addCleanup(self.env.stop)
        os.environ.pop("SHEEP_POLICY_HOME", None)
        os.environ.pop("PYTHONNOUSERSITE", None)   # the suite's caller may export it; agybuild never adds it
        for d in (".claude", ".codex", ".gemini/config"):
            (self.root / d).mkdir(parents=True)
        self.pipe = self.root / "sessionpipe-hook"
        self.pipe.write_text("#!/bin/sh\nexit 0\n"); self.pipe.chmod(0o755)
        self.seed = '"%s"' % self.pipe
        self.claude = self.root / ".claude/settings.json"
        self.claude.write_text(json.dumps({"hooks": {"Stop": [{"hooks": [
            {"type": "command", "command": self.seed + " claude-code Stop"}]}]}}))
        self.sheep = importlib.machinery.SourceFileLoader("fixture_builder_sheep", str(v.common.tool("sheep"))).load_module()
        vh = importlib.machinery.SourceFileLoader("fixture_builder_vh", str(v.common.tool("vendor-hooks"))).load_module()
        self.paths = {"codex": self.root / ".codex/hooks.json",
                      "antigravity": self.root / ".gemini/config/hooks.json"}
        self.alone = {"codex": vh.plan_codex({})[0], "antigravity": vh.plan_ag({})[0]}
        for cli, p in self.paths.items():
            p.write_text(json.dumps(self.alone[cli]))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.sheep.cmd_gate(False, no_sink=True), 0)
        self.configs = {cli: json.loads(p.read_text()) for cli, p in self.paths.items()}

    def accepted(self, cli, cfg):
        self.paths[cli].write_text(json.dumps(cfg))
        if cli == "codex":
            return v.codex_guards() is None
        try:
            self.assertEqual(v.agybuild.guards(), cfg)
            return True
        except v.agybuild.Error:
            return False

    @staticmethod
    def groups(cli, cfg):
        return cfg["hooks"] if cli == "codex" else cfg["sessionpipe"]

    def test_gate_then_preflight_accepts_both_harnesses(self):
        for cli, cfg in self.configs.items():
            with self.subTest(cli=cli):
                self.assertTrue(self.accepted(cli, cfg))
                self.assertTrue(self.accepted(cli, self.alone[cli]))
        self.assertFalse((self.root / ".codex/config.toml").exists(), "gate writes no notify")

    def test_codex_ungated_notify_refuses_after_a_refused_gate(self):
        # sheep gate refuses over sessionpipe's own notify, yet leaves its hooks.json written
        toml = self.root / ".codex/config.toml"
        toml.write_text('notify = ["%s", "codex", "notify"]\n' % self.pipe)
        self.paths["codex"].write_text(json.dumps(self.alone["codex"]))
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()), \
             self.assertRaisesRegex(self.sheep.Refused, "still ungated"):
            self.sheep.cmd_gate(False, no_sink=True)
        gated = json.loads(self.paths["codex"].read_text())
        self.assertEqual(gated, self.configs["codex"])
        for cfg in (gated, self.alone["codex"]):
            self.paths["codex"].write_text(json.dumps(cfg))
            self.assertIn("notify ungated", v.codex_guards())
        toml.write_text('model = "x"\n[profiles.x]\nnotify = ["%s", "codex", "notify"]\n' % self.pipe)
        self.assertIsNone(v.codex_guards(), "a notify inside a table is not Codex's")

    def test_reporting_that_will_not_resolve_is_a_clean_refusal(self):
        with patch.object(v.agybuild, "_sheep", side_effect=RuntimeError("Symlink loop")):
            with self.assertRaisesRegex(v.agybuild.Error, "reporting does not resolve: Symlink loop"):
                v.agybuild._reporting(self.configs["antigravity"])
            self.paths["codex"].write_text(json.dumps(self.configs["codex"]))
            self.assertIsNotNone(v.codex_guards(), "a reporting home with no keel to judge it")
            self.paths["codex"].write_text(json.dumps(self.alone["codex"]))
            self.assertIsNone(v.codex_guards())

    def test_codex_guard_group_may_follow_the_reporting_group(self):
        cfg = copy.deepcopy(self.configs["codex"])
        cfg["hooks"]["PreToolUse"].reverse()
        self.assertTrue(self.accepted("codex", cfg))

    def test_reporting_command_near_misses_refuse(self):
        for cli, cfg in self.configs.items():
            for label, change in (
                ("argument", lambda c: c + " extra"),
                ("wrapper", lambda c: "env " + c),
                ("interpreter", lambda c: c.replace("python3 ", "python ", 1)),
                ("gate path", lambda c: c.replace(str(self.sheep.GATE), str(self.root / "sheep_gate.py"))),
                ("pipe path", lambda c: c.replace(str(self.pipe), str(self.root / "other/sessionpipe-hook"))),
                ("bare hook", self.sheep.bare),
                ("shell suffix", lambda c: c + "; true"),
            ):
                with self.subTest(cli=cli, change=label):
                    bad = copy.deepcopy(cfg)
                    h = self.groups(cli, bad)["PreToolUse"][-1]["hooks"][0]
                    h["command"] = change(h["command"])
                    self.assertFalse(self.accepted(cli, bad))

    def test_extra_groups_handlers_events_and_fields_refuse(self):
        for cli, cfg in self.configs.items():
            for label in ("handler", "group", "event", "other event", "timeout", "matcher", "disabled", "guard"):
                with self.subTest(cli=cli, change=label):
                    bad = copy.deepcopy(cfg)
                    hooks = self.groups(cli, bad)
                    g = hooks["PreToolUse"][-1]
                    if label == "handler":
                        g["hooks"].append({"type": "command", "command": "true"})
                    elif label == "group":
                        hooks["PreToolUse"].append(copy.deepcopy(g))
                    elif label == "event":
                        hooks["Unexpected"] = [copy.deepcopy(g)]
                    elif label == "other event":
                        hooks["Stop"][0]["hooks" if cli == "codex" else "command"] = [] if cli == "codex" else "true"
                    elif label == "timeout":
                        g["hooks"][0]["timeout"] += 1
                    elif label == "matcher":
                        g["matcher"] = "run_command"
                    elif label == "guard":
                        if cli == "codex":
                            hooks["PreToolUse"].pop(0)
                        else:
                            bad["regatta"]["enabled"] = False
                    else:
                        g["hooks"][0]["enabled"] = False
                    self.assertFalse(self.accepted(cli, bad))

    def test_an_unreadable_seed_or_overridden_gate_never_grants_trust(self):
        for cli, cfg in self.configs.items():
            with self.subTest(cli=cli), patch.dict(os.environ, SHEEP_GATE=str(self.root / "sheep_gate.py")):
                self.assertFalse(self.accepted(cli, cfg))
        self.claude.write_text("{")
        for cli, cfg in self.configs.items():
            self.assertFalse(self.accepted(cli, cfg))
            self.assertTrue(self.accepted(cli, self.alone[cli]))

    def test_wrappers_arguments_and_shell_expansions_in_the_seed_refuse(self):
        for seed in ("env " + self.seed, self.seed + " extra", '"/tmp/$(true)/sessionpipe-hook"',
                     '"/tmp/`true`/sessionpipe-hook"', '"/tmp/$PIPE/sessionpipe-hook"'):
            self.claude.write_text(json.dumps({"hooks": {"Stop": [{"hooks": [
                {"type": "command", "command": seed + " claude-code Stop"}]}]}}))
            for cli, cfg in self.configs.items():
                with self.subTest(cli=cli, seed=seed):
                    self.assertFalse(self.accepted(cli, cfg))

    def test_missing_keel_keeps_the_guards_only_road(self):
        tool = v.common.tool
        with patch.object(v.common, "tool", side_effect=lambda n: None if n == "sheep" else tool(n)):
            for cli, cfg in self.configs.items():
                self.assertFalse(self.accepted(cli, cfg))
                self.assertTrue(self.accepted(cli, self.alone[cli]))

    def test_agy_guard_denial_keeps_its_decision_json(self):
        # sheep_gate only drops reporting events; the separate PreToolUse guard owns tool denials.
        hook = importlib.machinery.SourceFileLoader("fixture_builder_vendor_hook",
                                                  str(v.common.tool("vendor_hook.py"))).load_module()
        self.assertEqual(hook.answer("antigravity", {}, "allow", None), "")
        self.assertEqual(json.loads(hook.answer("antigravity", {}, "deny", "fixture refusal")),
                         {"decision": "deny", "reason": "fixture refusal"})

    def scratch_fence(self):
        def scratch_home(box):
            h = Path(box) / "login"
            (h / ".gemini/config").mkdir(parents=True)
            return {"HOME": str(h)}, [], None
        # the Mac road's keychain stand-in: its platform said, so a Linux runner takes the same road
        fence = SimpleNamespace(BUILDER_KC="builder-keychain", _home_agy=scratch_home, sys=SimpleNamespace(platform="darwin"),
                                drop_box=shutil.rmtree, FenceError=v.agybuild.Error,
                                AGY_SIGNIN_FILE="antigravity-oauth-token", builder_signin_file=lambda: None)
        (self.root / fence.BUILDER_KC).touch()
        return fence

    def test_picked_login_home_reaches_builder_and_codex_start(self):
        picked = self.root / "second" / ".gemini"
        fence = self.scratch_fence()
        real_home = fence._home_agy
        seen = []
        def selected(box, source_home=None):
            seen.append(source_home)
            return real_home(box)
        fence._home_agy = selected
        row = {"account": "acct-b", "home": str(picked)}
        with patch.dict(v.agybuild.PICKED_LOGINS, {str(self.root): row}, clear=True), \
                patch.object(v.codex, "_fence", return_value=fence), patch.object(v.agybuild, "guards", return_value={}):
            with v.agybuild.home(self.root):
                self.assertEqual(seen, [str(picked)])
                self.assertEqual(v.agybuild.ACTIVE_LOGINS[str(self.root)], row)
            self.assertNotIn(str(self.root), v.agybuild.ACTIVE_LOGINS)
        codex_home = self.root / "second-codex"
        reply = subprocess.CompletedProcess([], 0, json.dumps({"account": "acct-b", "provider": "codex",
                                                               "home": str(codex_home)}), "")
        before = os.environ.get("CODEX_HOME")
        ctx = SimpleNamespace(fail=lambda message, code: self.fail(message))
        with patch.object(v.common, "tool", return_value="account-stub"), \
                patch.object(v.subprocess, "run", return_value=reply), \
                patch.object(v.codex, "_start", side_effect=lambda *a, **kw: (v.codex._codex_home(), kw["extra"])):
            with v.login_env("codex", self.root):
                self.assertEqual(v.codex._codex_home(), str(codex_home))
            result = v.codex._selected_start(ctx, {}, str(self.root), None, "fixture")
            self.assertEqual(result, (str(codex_home), {"account": "acct-b"}))
            with patch.object(v.common, "fenced_scopes", return_value=["private"]), \
                    self.assertRaisesRegex(AssertionError, "login its tenant owns"):
                v.codex._selected_start(ctx, {}, str(self.root), None, "fixture")
            # a vendor build's live pick meets the same gate: a fenced repo needs a row its tenant owns, and a torn
            # registry starts nothing (the build review's fix round)
            with patch.object(v.common, "fenced_scopes", return_value=["private"]), \
                    self.assertRaisesRegex(v.LoginRefused, "login its tenant owns"):
                with v.login_env("codex", self.root):
                    self.fail("entered an unowned row's home")
            with patch.object(v.common, "read_registry", return_value=(None, True)), \
                    self.assertRaisesRegex(v.LoginRefused, "registry does not read"):
                with v.login_env("codex", self.root):
                    self.fail("entered a home under a torn registry")
            owned = subprocess.CompletedProcess([], 0, json.dumps({"account": "acct-b", "provider": "codex",
                                                                   "home": str(codex_home), "owns": True}), "")
            with patch.object(v.common, "fenced_scopes", return_value=["private"]), \
                    patch.object(v.subprocess, "run", return_value=owned):
                with v.login_env("codex", self.root):
                    self.assertEqual(v.codex._codex_home(), str(codex_home))
        self.assertEqual(os.environ.get("CODEX_HOME"), before)

    def test_codex_resume_with_no_enabled_row_keeps_only_the_native_home(self):
        # a conversation recorded in a row's own home, the row since parked: no pick, so it is refused, never resumed
        # in that home with no gate; one recorded in the native home goes on there (the build review's round 1)
        ctx = SimpleNamespace(fail=lambda message, code: (_ for _ in ()).throw(AssertionError(message)))
        none = subprocess.CompletedProcess([], 4, "", "")
        native = v.codex._codex_home()
        with patch.object(v.common, "tool", return_value="account-stub"), \
                patch.object(v.subprocess, "run", return_value=none), \
                patch.object(v.codex, "_start", side_effect=lambda *a, **kw: v.codex._codex_home()):
            parked = {"account": "acct-b", "native": {"codex_home": str(self.root / "codex-b")}}
            with self.assertRaisesRegex(AssertionError, "no enabled row names now"):
                v.codex._selected_start(ctx, {}, str(self.root), None, "fixture", previous=parked)
            mine = {"account": None, "native": {"codex_home": native}}
            self.assertEqual(v.codex._selected_start(ctx, {}, str(self.root), None, "fixture", previous=mine), native)
            self.assertEqual(v.codex._selected_start(ctx, {}, str(self.root), None, "fixture"), native)

    def test_codex_resume_with_no_recorded_login_prefers_the_row_at_its_home(self):
        # a store thread records no login: the resume asks the pick for the row whose home its store is, so another
        # row ranked first never strands it (the landing review, 2026-12-08)
        ctx = SimpleNamespace(fail=lambda message, code: (_ for _ in ()).throw(AssertionError(message)))
        home_a, home_b = self.root / "cx-a", self.root / "cx-b"
        asked = []
        def run(argv, **kw):
            if argv[1] == "limits":
                rows = [{"label": "acct-a", "provider": "codex", "home": str(home_a)},
                        {"label": "acct-b", "provider": "codex", "home": str(home_b)}]
                return subprocess.CompletedProcess(argv, 0, json.dumps(rows), "")
            pref = argv[argv.index("--prefer") + 1] if "--prefer" in argv else None
            asked.append(pref)
            label = pref or "acct-b"
            return subprocess.CompletedProcess(argv, 0, json.dumps({"account": label, "provider": "codex",
                                                                     "home": str(home_a if label == "acct-a" else home_b)}), "")
        with patch.object(v.common, "tool", return_value="account-stub"), \
                patch.object(v.subprocess, "run", side_effect=run), \
                patch.object(v.codex, "_start", side_effect=lambda *a, **kw: v.codex._codex_home()):
            thread = {"account": None, "native": {"codex_home": str(home_a)}}
            self.assertEqual(v.codex._selected_start(ctx, {}, str(self.root), None, "fixture", previous=thread), str(home_a))
            self.assertIn("acct-a", asked, asked)

    def test_picked_agy_row_needs_a_file_to_skip_the_builder_guard(self):
        import login_road
        fence = self.scratch_fence()
        (self.root / fence.BUILDER_KC).unlink()
        create_home = fence._home_agy
        fence._home_agy = lambda box, source_home=None: create_home(box)
        for home in (self.root / ".gemini", self.root / "seat-b" / ".gemini"):
            row = {"account": "acct-b", "home": str(home)}
            with self.subTest(home=home), \
                    patch.dict(v.agybuild.PICKED_LOGINS, {str(self.root): row}, clear=True), \
                    patch.object(v.codex, "_fence", return_value=fence), \
                    patch.object(v.agybuild, "guards", return_value={}), \
                    patch.object(fence, "_home_agy", wraps=fence._home_agy) as make_home:
                with self.assertRaisesRegex(v.agybuild.Error, "neither its own"):
                    with v.agybuild.home(self.root):
                        self.fail("a picked row without a file skipped the builder guard")
                make_home.assert_not_called()
                signin = login_road.signin_path("antigravity", home)
                signin.parent.mkdir(parents=True)
                signin.write_text("{}")
                with v.agybuild.home(self.root):
                    self.assertEqual(make_home.call_args.kwargs, {"source_home": str(home)})
                signin.unlink()

    def test_nested_agy_home_restores_the_running_login(self):
        fence = self.scratch_fence()
        create_home = fence._home_agy
        fence._home_agy = lambda box, source_home=None: create_home(box)
        row = {"account": "acct-a", "home": str(self.root / "seat-a" / ".gemini")}
        def pick(argv, **kw):
            self.assertEqual(argv[-2:], ["--prefer", "acct-a"])
            return subprocess.CompletedProcess(argv, 0, json.dumps(dict(row, provider="antigravity")), "")
        with patch.dict(v.agybuild.PICKED_LOGINS, {str(self.root): row}, clear=True), \
                patch.dict(v.agybuild.ACTIVE_LOGINS, {}, clear=True), \
                patch.object(v.codex, "_fence", return_value=fence), patch.object(v.agybuild, "guards", return_value={}), \
                patch.object(v.agybuild.agy, "_fenced_why", return_value=None), \
                patch.object(v.agybuild.agy, "_account_tool", return_value="account-stub"), \
                patch.object(v.agybuild.agy, "_config_first", return_value="example.invalid"):
            with v.agybuild.home(self.root):
                with v.agybuild.home(self.root):
                    self.assertEqual(v.agybuild.ACTIVE_LOGINS[str(self.root)], row)
                self.assertEqual(v.agybuild.ACTIVE_LOGINS[str(self.root)], row)
                with patch.object(v.subprocess, "run", side_effect=pick):
                    self.assertEqual(v.agybuild.identity(self.root)[0], "acct-a")
            self.assertNotIn(str(self.root), v.agybuild.ACTIVE_LOGINS)

    def test_agy_resume_prefers_its_original_eligible_row(self):
        agy = v.agybuild.agy
        home = str(self.root / "seat-b" / ".gemini")
        rec = {"session_id": "thread-b", "state": "completed", "account": "acct-b", "cwd": str(self.root),
               "native": {"login_home": home}}
        def pick(argv, **kw):
            account = "acct-b" if argv[-2:] == ["--prefer", "acct-b"] else "acct-a"
            return subprocess.CompletedProcess(argv, 0, json.dumps({"account": account,
                "provider": "antigravity", "home": home}), "")
        ctx = SimpleNamespace(fail=lambda message, code: self.fail(message))
        guarded = []
        def guards_why(login_home=None):
            guarded.append(login_home)
            return None
        with patch.object(agy, "_worktree", return_value=("claude/laptop/build", str(self.root))), \
                patch.object(agy, "_account_tool", return_value="account-stub"), \
                patch.object(agy, "_fenced_why", return_value=None), patch.object(agy, "_preflight", return_value=None), \
                patch.object(agy, "_guards_why", side_effect=guards_why), \
                patch.object(agy, "_start", side_effect=lambda *a, **kw: (a[4], a[1]["_login_home"])), \
                patch.object(agy.subprocess, "run", side_effect=pick):
            self.assertEqual(agy.resume(ctx, rec, {"prompt": "continue"}), ("acct-b", home))
            # the guards entry is judged in the picked home, after the pick (the build review's round 2)
            self.assertEqual(guarded, [home])
            refused = SimpleNamespace(fail=lambda message, code: (_ for _ in ()).throw(AssertionError(message)))
            with patch.object(agy, "_guards_why", side_effect=lambda login_home=None: "no guards in %s" % login_home), \
                    self.assertRaisesRegex(AssertionError, "no guards in %s — nothing started" % re.escape(home)):
                agy.resume(refused, rec, {"prompt": "continue"})

    def test_codex_reads_a_runs_store_in_its_own_home(self):
        # a run on another login row's home keeps its threads and goals there (the landing review, round 2)
        import sqlite3
        cx = v.common.load_source("store_home_codex", B / "harness_adapters/codex.py")
        other = self.root / "logins" / "b" / ".codex"
        other.mkdir(parents=True)
        for home, tid, status in ((self.root / ".codex", "native-thread", None), (other, "row-thread", "blocked")):
            con = sqlite3.connect(str(home / "state_5.sqlite"))
            con.execute("CREATE TABLE threads (id, rollout_path, cwd, title, model, reasoning_effort, git_branch, "
                        "created_at_ms, updated_at_ms, archived)")
            con.execute("INSERT INTO threads VALUES (?, NULL, '/w', 't', 'm', 'e', 'b', 1, 2, 0)", (tid,))
            con.commit(); con.close()
            con = sqlite3.connect(str(home / "goals_1.sqlite"))
            con.execute("CREATE TABLE thread_goals (thread_id, status)")
            if status:
                con.execute("INSERT INTO thread_goals VALUES (?, ?)", (tid, status))
            con.commit(); con.close()
        self.assertIsNone(cx._goal("row-thread"))
        self.assertEqual(cx._goal("row-thread", str(other)), "blocked")
        recs = [("run.json", {"codex_home": str(other)}), ("native.json", {"codex_home": str(self.root / ".codex")})]
        with patch.object(cx, "_records", return_value=recs):
            got = {th["id"]: th.get("codex_home") for th in cx._store_threads()}
        self.assertEqual(got, {"native-thread": None, "row-thread": str(other)})
        self.assertEqual(cx._thread_record(None, dict(id="row-thread", codex_home=str(other)))["native"]["goal"], "blocked")

    def test_codex_never_reads_research_or_council_stores(self):
        cx = v.common.load_source("research_store_codex", B / "harness_adapters/codex.py")
        scratch = str(self.root / "arm" / ".codex")
        for fields in ({"mode": "research"}, {"council": "fixture-council"}):
            with self.subTest(fields=fields):
                rec = dict(codex_home=scratch, ended=1, exit=0, **fields)
                with patch.object(cx, "_records", return_value=[("arm.json", rec)]), \
                        patch.object(cx, "_threads", return_value=[]) as threads:
                    self.assertEqual(cx.sessions(None), [])
                    self.assertEqual(cx.candidates(None, "planted-thread"), [])
                self.assertTrue(threads.call_args_list)
                self.assertTrue(all(call.args[2] is None for call in threads.call_args_list))
                # A live record must not open the scratch goals database either.
                rec.update(thread="arm-thread", ended=None)
                with patch.object(cx, "_running", return_value=True), \
                        patch.object(cx, "_goal", return_value=None) as goal:
                    cx._run_record(None, "arm.json", rec)
                goal.assert_called_once_with("arm-thread", None)

    def test_codex_wrapper_observes_only_persistent_login_stores(self):
        cx = v.common.load_source("wrapper_store_codex", B / "harness_adapters/codex.py")
        home = str(self.root / "recorded" / ".codex")
        for fields, expected in (({}, home), ({"mode": "research"}, None), ({"council": "fixture-council"}, None)):
            with self.subTest(fields=fields):
                record = dict(events=str(self.root / "events.jsonl"), log=str(self.root / "stderr.log"),
                              codex_home=home, thread="fixture-thread", **fields)
                process = SimpleNamespace(pid=123, stdin=io.StringIO(), stdout=io.StringIO(),
                                          wait=lambda: 0, poll=lambda: 0)
                with contextlib.ExitStack() as stack:
                    for p in (patch.object(cx, "_load", return_value=record),
                              patch.object(cx, "_update"), patch.object(cx, "_pstart", return_value="fixture"),
                              patch.object(cx, "_await_exit", return_value=False), patch.object(cx, "_killpg"),
                              patch.object(cx, "open", side_effect=lambda *a, **kw: io.StringIO(), create=True),
                              patch.object(cx.subprocess, "Popen", return_value=process)):
                        stack.enter_context(p)
                    observed = stack.enter_context(patch.object(cx, "_observed", return_value=(None, None)))
                    cx._wrap_run("fixture.json", ["codex"], "prompt", str(self.root))
                observed.assert_called_once_with("fixture-thread", expected)

    def test_codex_hail_queues_in_the_threads_own_store(self):
        """A hail's `codex queue` runs in the thread's recorded login home, never the native one for a run on another
        row; a research or council arm's scratch store is never named (the build review's item 11)."""
        cx = v.common.load_source("hail_store_codex", B / "harness_adapters/codex.py")
        home = self.root / "seat-b" / ".codex"
        home.mkdir(parents=True)
        native = str(self.root / "native" / ".codex")
        core = SimpleNamespace(vendor_refusal=lambda *a, **kw: None)
        for fields, expected in (({}, str(home)), ({"mode": "research"}, None), ({"council": "fixture-council"}, None),
                                 ({"codex_home": native}, None)):
            with self.subTest(fields=fields):
                rec = {"session_id": "fixture-thread", "state": "completed",
                       "native": dict({"codex_home": str(home)}, **fields)}
                with patch.dict(os.environ, CODEX_HOME=native), patch.object(cx, "_core", return_value=core), \
                        patch.object(cx, "hail_fence", return_value=None), \
                        patch.object(cx.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "", "")) as run:
                    got = cx.send(None, rec, {"frame": "hello"})
                self.assertEqual(got["verdict"], "queued")
                env = run.call_args.kwargs["env"]
                self.assertEqual(env and env["CODEX_HOME"], expected)
        rec = {"session_id": "fixture-thread", "state": "completed", "native": {"codex_home": str(self.root / "gone")}}
        with patch.object(cx, "_core", return_value=core), patch.object(cx, "hail_fence", return_value=None), \
                patch.object(cx.subprocess, "run") as run:
            self.assertEqual(cx.send(None, rec, {"frame": "hello"})["verdict"], "unreachable")
            run.assert_not_called()

    def test_orca_codex_worker_uses_the_authorized_home(self):
        import login_road
        orca = v.common.load_source("review_orca", B / "harness_adapters/orca.py")
        home = str(self.root / "seat-b" / ".codex")
        picked = {"account": "acct-b", "home": home, "owns": True}
        seen, commands = [], []
        parent = self.root / "rcx"
        parent.mkdir()
        cx = SimpleNamespace(caller_unattended=lambda: None, _bin=lambda: "/bin/true", APPS_OFF=(),
                             scratch_parent=lambda cwd: str(parent) if cwd == str(self.root) else None,
                             use_argv=lambda column: [], off_argv=lambda column: [], FenceStalled=RuntimeError,
                             fence_bounded=lambda *a: seen.append(os.environ["CODEX_HOME"]) or [])
        ctx = SimpleNamespace(adapter=lambda name: cx, fail=lambda message, code: self.fail(message))
        before = os.environ["CODEX_HOME"]
        def terminal(ctx, argv, **kw):
            commands.append(argv[argv.index("--command") + 1])
            return {"handle": "terminal-b"}
        with patch.object(login_road, "picked", return_value=picked), \
                patch.object(v.common, "read_registry", return_value=({}, None)), \
                patch.object(v.common, "fenced_scopes", return_value=["private"]), \
                patch.object(orca, "_renderrelay", return_value=None), patch.object(orca, "_must", side_effect=terminal), \
                patch.object(orca, "_own"), patch.object(v.vendorbox.Box, "disown"), patch.dict(os.environ):
            os.environ.pop("HARNESS_CODEX_SCRATCH", None)
            orca._codex_terminal(ctx, "workspace", str(self.root), "worker", {})
            self.assertIn("TMPDIR=%s/codex-worker-" % parent, commands[0])
            self.assertEqual(seen, [home])
            self.assertIn("CODEX_HOME=" + home, commands[0])
        self.assertEqual(os.environ["CODEX_HOME"], before)

    def test_builder_publication_binds_the_login_and_home(self):
        import login_road
        rc = v.common.load_source("review_dispatch_rc", B / "dispatch-rc")
        email_a, email_b = "a" + "@example.invalid", "b" + "@example.invalid"
        refs = {label: login_road.identity_ref(label, email) for label, email in (("acct-a", email_a), ("acct-b", email_b))}
        def limits(acct, label, key, env, memo):
            return 0, json.dumps([{"label": label, "provider": "antigravity", "login": refs[label],
                                   "fence": {"eligible": label == "acct-b", "why": "confined"}}])
        with patch.object(rc, "_limits_repo", side_effect=limits):
            fence = rc._antigravity_fences("account-stub", ["acct-a", "acct-b"], ["project"], int(time.time()))
        self.assertEqual(fence["repos"]["project"]["logins"], [refs["acct-b"]])
        for private in ("acct-a", "acct-b", email_a, email_b):
            self.assertNotIn(private, json.dumps(fence))
        cfg = self.root / "builder-config"
        (cfg / "wharf-runs").mkdir(parents=True)
        me = pwd.getpwuid(os.getuid()).pw_name
        share = self.root / "share"
        (share / me).mkdir(parents=True)
        (cfg / "wharf-runs/slot-share").write_text(str(share))
        (cfg / "wharf-runs/builder-source").write_text(json.dumps({"owner": me}))
        publication = share / me / "runs.json"
        publication.write_text(json.dumps({"at": int(time.time()), "cap": 4,
                                          "antigravity": {"at": int(time.time()), "fence": fence}}))
        native = self.root / ".gemini"
        alternate = self.root / ".regatta-logins/acct-b/.gemini"
        def cache(a):
            return {"at": time.time(), "limits": {"email": email_b if a["home"] == alternate else email_a}}
        acct = SimpleNamespace(read_cache=cache, agy_email_at=lambda h: (None, None), now=time.time, CACHE_S=600,
                               rolled=lambda lim: lim, agy_read=lambda a: (None, None),
                               judge=lambda *a, **kw: (True, "allowed"), login_refusal=lambda a: None,
                               login_end_refusal=lambda *a: None, overage_on=lambda lim: False)
        with patch.object(v.common, "CONFIG", cfg), patch.object(v.common, "read_registry", return_value=({}, None)), \
                patch.object(v.common, "repo_key", return_value="project"), \
                patch.object(v.common, "_checkout_of", return_value=None), \
                patch.object(v.common, "load_source", return_value=acct), patch.object(v.common, "tool", return_value="account-stub"), \
                patch.object(v.agybuild.agy, "_config_first", return_value="example.invalid"), \
                patch.object(v.agybuild.agy, "_fenced_why", return_value=None), \
                patch.object(v.agybuild.agy, "_account_tool", return_value="account-stub"), \
                patch.object(v.subprocess, "run", return_value=subprocess.CompletedProcess([], 4, "", "")), \
                patch.dict(v.agybuild.PICKED_LOGINS, {}, clear=True), patch.dict(v.agybuild.ACTIVE_LOGINS, {}, clear=True):
            self.assertTrue(native.is_dir())
            with self.assertRaisesRegex(v.agybuild.LimitsHeld, "not an authorized login"):
                v.agybuild.identity(self.root)
            alternate.mkdir(parents=True)
            identity = v.agybuild.identity(self.root)
            self.assertEqual(identity, (refs["acct-b"]["id"], "example.invalid", email_b))
            self.assertEqual(v.agybuild.PICKED_LOGINS[str(self.root)]["home"], str(alternate))
            self.assertFalse(v.agybuild.signed_in(email_a, identity[1], identity[2]))
            self.assertTrue(v.agybuild.signed_in(email_b, identity[1], identity[2]))
            fence["repos"]["project"].pop("logins")
            publication.write_text(json.dumps({"at": int(time.time()), "cap": 4,
                                              "antigravity": {"at": int(time.time()), "fence": fence}}))
            with self.assertRaisesRegex(v.agybuild.LimitsHeld, "authorized login identity missing"):
                v.agybuild.identity(self.root)

    def test_builder_three_logins_meet_the_owners_bar(self):
        """agy-two-logins S2: the owner publishes each login's own limits verdict and bars (a 70% week, say), and a
        builder skips a home whose login the owner's reading or its own reading by those bars refuses, which its default
        rules would pass. Three logins, never a pair: the first over its bar, the second not on this builder, the third
        picked, its home alone in the box."""
        import login_road
        rc = v.common.load_source("review_dispatch_rc_bar", B / "dispatch-rc")
        labels = ["acct-x", "acct-y", "acct-z", "acct-w"]
        emails = {l: l[-1] + "@example.invalid" for l in labels}
        refs = {l: login_road.identity_ref(l, emails[l]) for l in labels}
        verdict = {"acct-x": (False, "week 71% ≥ 70% (week hard ceiling); resets Mon 18:00"),
                   "acct-y": (True, "week 10% < 90% (week ceiling)"), "acct-z": (True, "week 10% < 90% (week ceiling)"),
                   "acct-w": (False, "limits unknown")}
        def limits(acct, label, key, env, memo):
            return 0, json.dumps([{"label": label, "provider": "antigravity", "login": refs[label],
                                   "eligible": verdict[label][0], "why": verdict[label][1],
                                   "fence": {"eligible": True, "why": "allowed"}}])
        with patch.object(rc, "_limits_repo", side_effect=limits):
            fence = rc._antigravity_fences("account-stub", labels, ["project"], int(time.time()))
        got = fence["repos"]["project"]["logins"]
        self.assertEqual([r["id"] for r in got], [refs[l]["id"] for l in labels])
        self.assertEqual([r.get("room") for r in got], [False, True, True, None])
        self.assertEqual(got[0]["why"], verdict["acct-x"][1])
        self.assertNotIn("why", got[3])   # the owner cannot say: the builder's own probe judges alone
        for private in labels + list(emails.values()):
            self.assertNotIn(private, json.dumps(fence))
        # a login's own bars ride beside its ref (old aliases read), whether or not the owner's reading can say; a bar
        # that does not read, or a login another row shares, refuses for a person
        bar = {"week_max": 70, "week_hard_max": 70, "drain": False, "lend_max": 50}
        self.assertEqual(rc._antigravity_room({"eligible": False, "why": "limits unknown"}, bar),
                         {"bars": {"week_max": 70, "week_hard_max": 70}})
        # old window keys travel as written, so the builder's judge keeps their old reading (a flat window_max, the
        # hard line pace_headroom makes); the owner's lend bar never travels
        old = {"window_max": 80, "pace_headroom": 20, "free_below": 10}
        self.assertEqual(rc._antigravity_room({"eligible": True}, old)["bars"], old)
        self.assertEqual(rc._antigravity_room({"eligible": True}, bar)["room"], True)
        # read as account's judge reads them: a free_below or pace_headroom that does not read is left out (its
        # default stands), and rules that are no object are none (rules_of), never a person's refusal
        self.assertEqual(rc._antigravity_room({"eligible": True}, {"week_max": 70, "pace_headroom": "20",
                                                                   "free_below": None}),
                         {"bars": {"week_max": 70}, "room": True})
        self.assertEqual(rc._antigravity_room({"eligible": True}, "70"), {"room": True})
        for rules, row in (({"week_hard_max": "70%"}, {"eligible": True}),
                           (None, {"eligible": False, "why": "rules.week_hard_max '70%' is not a number (refused)"}),
                           (None, {"eligible": False, "why": "same login as acct-b (both read one account)"})):
            got_r = rc._antigravity_room(row, rules)
            self.assertIs(got_r["room"], False, (rules, row))
            self.assertIn(got_r["why"], ("a ceiling rule does not read (the row is refused)",
                                         "antigravity row shares another row's login"))
        # the owner's own lend bar and its exhaustion log's cooldown are the owner's, never the login's: no room
        for why in ("week 75% ≥ 50% (lend bar: past it, own work only); resets Tue 10:09",
                    "cooling down until Tue 10:02 (a window locked)"):
            self.assertNotIn("room", rc._antigravity_room({"eligible": False, "why": why}, None), why)
        cfg = self.root / "builder-config-bar"
        (cfg / "wharf-runs").mkdir(parents=True)
        me = pwd.getpwuid(os.getuid()).pw_name
        share = self.root / "share-bar"
        (share / me).mkdir(parents=True)
        (cfg / "wharf-runs/slot-share").write_text(str(share))
        (cfg / "wharf-runs/builder-source").write_text(json.dumps({"owner": me}))
        publication = share / me / "runs.json"
        def publish(logins):
            f = copy.deepcopy(fence)
            f["repos"]["project"]["logins"] = logins
            publication.write_text(json.dumps({"at": int(time.time()), "cap": 4,
                                              "antigravity": {"at": int(time.time()), "fence": f}}))
        native = self.root / ".gemini"
        own_z = self.root / ".regatta-logins/acct-z/.gemini"
        own_z.mkdir(parents=True)   # acct-y has no home on this builder: never delivered here, so skipped
        signed = {native: emails["acct-x"], own_z: emails["acct-z"]}
        week = {native: 71, own_z: 10}
        def judge(a, lim, t, at=None):   # account's week hard ceiling, on the rules the builder's row carries
            bar = a["rules"].get("week_hard_max", 100)
            return lim["seven_day"] < bar, "week %d%% %s %d%% (week hard ceiling)" % (
                lim["seven_day"], "<" if lim["seven_day"] < bar else "≥", bar)
        acct = SimpleNamespace(read_cache=lambda a: {"at": time.time(), "limits": {"email": signed[a["home"]],
                                                                                   "seven_day": week[a["home"]]}},
                               agy_email_at=lambda h: (None, None), now=time.time, CACHE_S=600, rolled=lambda lim: lim,
                               agy_read=lambda a: (None, None), judge=judge,
                               login_refusal=lambda a: None, login_end_refusal=lambda *a: None,
                               overage_on=lambda lim: False)
        with patch.object(v.common, "CONFIG", cfg), patch.object(v.common, "read_registry", return_value=({}, None)), \
                patch.object(v.common, "repo_key", return_value="project"), \
                patch.object(v.common, "_checkout_of", return_value=None), \
                patch.object(v.common, "load_source", return_value=acct), patch.object(v.common, "tool", return_value="account-stub"), \
                patch.object(v.agybuild.agy, "_config_first", return_value="example.invalid"), \
                patch.object(v.agybuild.agy, "_fenced_why", return_value=None), \
                patch.object(v.agybuild.agy, "_account_tool", return_value="account-stub"), \
                patch.object(v.subprocess, "run", return_value=subprocess.CompletedProcess([], 4, "", "")), \
                patch.dict(v.agybuild.PICKED_LOGINS, {}, clear=True), patch.dict(v.agybuild.ACTIVE_LOGINS, {}, clear=True):
            self.assertTrue(native.is_dir())
            publish(got)
            self.assertEqual(v.agybuild.identity(self.root), (refs["acct-z"]["id"], "example.invalid", emails["acct-z"]))
            self.assertEqual(v.agybuild.PICKED_LOGINS[str(self.root)]["home"], str(own_z))
            # under its bar the native login runs first again
            publish([dict(got[0], room=True, why=None) if i == 0 else r for i, r in enumerate(got)])
            self.assertEqual(v.agybuild.identity(self.root)[0], refs["acct-x"]["id"])
            self.assertEqual(v.agybuild.PICKED_LOGINS[str(self.root)]["home"], str(native))
            # every login this builder holds over its bar: spent, so the queue puts the build back
            publish([dict(r, room=False, why="week 71% ≥ 70% (week hard ceiling)") for r in got])
            with self.assertRaisesRegex(v.agybuild.LimitsSpent, "owner's bar: week 71%"):
                v.agybuild.identity(self.root)
            # paid overage is a person's word, held, never requeued as spent
            publish([dict(r, room=False, why="extra usage on: work here may bill past the plan "
                                           "(account pick --allow-overage, attended only)") for r in got[:1]])
            with self.assertRaises(v.agybuild.LimitsHeld) as held:
                v.agybuild.identity(self.root)
            self.assertNotIsInstance(held.exception, v.agybuild.LimitsSpent)
            # the owner cannot say (no room), but the login's own bars stand: its 71% is past its 70% on this home's
            # own reading, so spent, and the next home runs; without the bars the default rules would have passed it
            noroom = [{k: v for k, v in r.items() if k not in ("room", "why")} for r in got]
            publish(noroom)
            self.assertEqual(v.agybuild.identity(self.root)[0], refs["acct-x"]["id"])
            publish([dict(noroom[0], bars={"week_hard_max": 70})] + noroom[1:])
            self.assertEqual(v.agybuild.identity(self.root)[0], refs["acct-z"]["id"])
            publish([dict(noroom[0], bars={"week_hard_max": 70})])
            with self.assertRaisesRegex(v.agybuild.LimitsSpent, r"own login: week 71% ≥ 70%"):
                v.agybuild.identity(self.root)
            # a person's refusal (a bar that does not read, a shared login) holds, never requeues
            publish([dict(got[0], room=False, why="a ceiling rule does not read (the row is refused)")])
            with self.assertRaises(v.agybuild.LimitsHeld) as held:
                v.agybuild.identity(self.root)
            self.assertNotIsInstance(held.exception, v.agybuild.LimitsSpent)
            # a verdict that does not read holds every login, never grants
            for bad in ({"room": "yes"}, {"room": False}, {"bars": {"week_hard_max": "70"}}, {"bars": {"drain": 1}},
                        {"bars": {"lend_max": 50}},
                        {"bars": [70]}):
                publish([dict(got[2], **bad)])
                with self.assertRaisesRegex(v.agybuild.LimitsHeld, "limits verdict does not read"):
                    v.agybuild.identity(self.root)

    def test_builder_tries_homes_in_the_owners_walk(self):
        """agy-walk-order (the owner, 2026-12-14: the walk's first login before its second for agy builds): the builder
        tries its homes in the order the owner publishes its logins, each home placed by its sign-in's address, never
        agy's own home first by folder. Both with room: the walk's first runs from its labelled home. Spent: the next.
        A cached reading newer than agy's log places the home, as the gate judges it. A home whose address reads no
        way goes first, so a probe that answers teaches it; a home with no authorized login goes last."""
        import login_road
        labels = ["acct-t", "acct-z"]
        emails = {l: l[-1] + "@example.invalid" for l in labels}
        refs = [dict(login_road.identity_ref(l, emails[l]), room=True) for l in labels]
        cfg = self.root / "builder-config-walk"
        (cfg / "wharf-runs").mkdir(parents=True)
        me = pwd.getpwuid(os.getuid()).pw_name
        share = self.root / "share-walk"
        (share / me).mkdir(parents=True)
        (cfg / "wharf-runs/slot-share").write_text(str(share))
        (cfg / "wharf-runs/builder-source").write_text(json.dumps({"owner": me}))
        publication = share / me / "runs.json"
        def publish(logins):
            fence = {"at": int(time.time()), "repos": {"project": {"eligible": True, "why": "allowed", "logins": logins}}}
            publication.write_text(json.dumps({"at": int(time.time()), "cap": 4,
                                              "antigravity": {"at": int(time.time()), "fence": fence}}))
        native = self.root / ".gemini"
        own_t = self.root / ".regatta-logins/acct-t/.gemini"
        own_t.mkdir(parents=True)
        signed = {native: emails["acct-z"], own_t: emails["acct-t"]}
        logged = dict(signed)   # what agy's log says; a home it never ran from says nothing
        logged_at = {}          # when agy last wrote that log; unset reads as unknown (the log wins)
        week = {native: 10, own_t: 10}
        def judge(a, lim, t, at=None):
            return lim["seven_day"] < 90, "week %d%% (week ceiling)" % lim["seven_day"]
        acct = SimpleNamespace(read_cache=lambda a: {"at": time.time(), "limits": {"email": signed.get(Path(a["home"])),
                                                                                   "seven_day": week.get(Path(a["home"]), 0)}},
                               agy_email_at=lambda h: (logged.get(Path(h)), logged_at.get(Path(h))), now=time.time, CACHE_S=600,
                               rolled=lambda lim: lim, agy_read=lambda a: (None, None), judge=judge,
                               login_refusal=lambda a: None, login_end_refusal=lambda *a: None,
                               overage_on=lambda lim: False)
        with patch.object(v.common, "CONFIG", cfg), patch.object(v.common, "read_registry", return_value=({}, None)), \
                patch.object(v.common, "repo_key", return_value="project"), \
                patch.object(v.common, "_checkout_of", return_value=None), \
                patch.object(v.common, "load_source", return_value=acct), patch.object(v.common, "tool", return_value="account-stub"), \
                patch.object(v.agybuild.agy, "_config_first", return_value="example.invalid"), \
                patch.object(v.agybuild.agy, "_fenced_why", return_value=None), \
                patch.object(v.agybuild.agy, "_account_tool", return_value="account-stub"), \
                patch.object(v.subprocess, "run", return_value=subprocess.CompletedProcess([], 4, "", "")), \
                patch.dict(v.agybuild.PICKED_LOGINS, {}, clear=True), patch.dict(v.agybuild.ACTIVE_LOGINS, {}, clear=True):
            self.assertTrue(native.is_dir())
            publish(refs)
            self.assertEqual(v.agybuild.identity(self.root), (refs[0]["id"], "example.invalid", emails["acct-t"]))
            self.assertEqual(v.agybuild.PICKED_LOGINS[str(self.root)]["home"], str(own_t))
            # the walk's first spent: the next, from agy's own home
            week[own_t] = 95
            self.assertEqual(v.agybuild.identity(self.root)[0], refs[1]["id"])
            self.assertEqual(v.agybuild.PICKED_LOGINS[str(self.root)]["home"], str(native))
            week[own_t] = 10
            # the owner's walk decides, not the folder: reversed, agy's own home runs first
            publish(refs[::-1])
            self.assertEqual(v.agybuild.identity(self.root)[0], refs[1]["id"])
            publish(refs)
            # no log and no reading for the labelled home: it goes first anyway (its probe teaches the address)
            logged.pop(own_t)
            self.assertEqual(v.agybuild._homes_in_walk([native, own_t], refs[::-1]), [native, own_t])   # its reading
            signed.pop(own_t)
            self.assertEqual(v.agybuild._homes_in_walk([native, own_t], refs[::-1]), [own_t, native])
            # a home signed in as no authorized login goes after the ones that are
            logged[own_t] = "s" + "@example.invalid"   # signed in as no authorized login
            self.assertEqual(v.agybuild._homes_in_walk([own_t, native], refs), [native, own_t])
            # an account tool that will not load keeps the folder order
            with patch.object(v.common, "tool", return_value=None):
                self.assertEqual(v.agybuild._homes_in_walk([native, own_t], refs), [native, own_t])
            # agy's own home: an older log names the walk's first, a newer reading the second (a delivered sign-in
            # writes no log); the labelled home has no log and its reading names the first. The reading places it.
            logged.clear()
            logged[native] = emails["acct-t"]
            signed[native], signed[own_t] = emails["acct-z"], emails["acct-t"]
            logged_at[native] = time.time() - 3600
            self.assertEqual(v.agybuild._homes_in_walk([native, own_t], refs), [own_t, native])
            # a log newer than the reading places it (a re-login), so the tie keeps the folder order
            logged_at[native] = time.time() + 3600
            self.assertEqual(v.agybuild._homes_in_walk([native, own_t], refs), [native, own_t])
            # a log reader that raises keeps the folder order
            def broken(h):
                raise OSError("log unreadable")
            with patch.object(acct, "agy_email_at", broken):
                self.assertEqual(v.agybuild._homes_in_walk([own_t, native], refs), [own_t, native])

    def test_agy_home_takes_the_builders_own_signin_or_its_keychain(self):
        """agybuild.home: a builder with neither its own sign-in file nor a builder keychain is refused (never the
        owner's login item); its own file alone is enough (agy-builder-signin)."""
        fence = self.scratch_fence()
        (self.root / fence.BUILDER_KC).unlink()
        with patch.object(v.codex, "_fence", return_value=fence), patch.object(v.agybuild, "guards", return_value={}):
            with self.assertRaisesRegex(v.agybuild.Error, "sign-in is absent"):
                with v.agybuild.home(self.root):
                    pass
            fence.builder_signin_file = lambda: str(self.root / "own-signin")
            with v.agybuild.home(self.root) as env:
                self.assertNotEqual(env["HOME"], str(self.root))

    def test_agy_home_guard_stands_for_a_fileless_pick(self):
        """A picked row with no sign-in file of its own meets main's guard (its home can fall back to agy_secret);
        only a picked row's own sign-in file stands in for the builder's file or keychain (the fix round's item 1)."""
        import login_road
        fence = self.scratch_fence()
        (self.root / fence.BUILDER_KC).unlink()
        scratch_home = fence._home_agy
        fence._home_agy = lambda box, source_home=None: scratch_home(box)
        picked = self.root / "picked" / ".gemini"
        picked.mkdir(parents=True)
        row = {"account": "acct-b", "home": str(picked)}
        with patch.dict(v.agybuild.PICKED_LOGINS, {str(self.root): row}, clear=True), \
                patch.object(v.codex, "_fence", return_value=fence), patch.object(v.agybuild, "guards", return_value={}), \
                patch.object(v.agybuild, "builder_wall", return_value=None):
            with self.assertRaisesRegex(v.agybuild.Error, "sign-in is absent"):
                with v.agybuild.home(self.root):
                    pass
            signin = login_road.signin_path("antigravity", picked)
            signin.parent.mkdir(parents=True, exist_ok=True)
            signin.write_text("{}")
            with v.agybuild.home(self.root):
                self.assertEqual(v.agybuild.ACTIVE_LOGINS[str(self.root)], row)

    def test_agy_preflight_refuses_malformed_reporting_policy_home(self):
        for value in ("", "relative-policy"):
            with self.subTest(policy_home=value), patch.dict(os.environ, SHEEP_POLICY_HOME=value), \
                    patch.object(v.agybuild.agy, "sandbox_flag", return_value=None), \
                    patch.object(v.agybuild, "builder_wall", return_value=None), \
                    patch.object(v.agybuild, "identity", return_value=(None, "example.invalid", None)):
                why = v.agybuild.preflight(self.root, v.agybuild.MODEL)
                self.assertEqual(why, "agy pre-flight: SHEEP_POLICY_HOME is not an absolute policy home")

    def test_agy_second_preflight_reporting_refusal_ends_reservation(self):
        launcher = importlib.machinery.SourceFileLoader("reporting_fixture_launcher", str(B / "run-vendor")).load_module()
        record = self.root / "run.json"
        args = ["run-vendor", str(self.root), "--cli", "antigravity", "--record", str(record)]
        old_handler = __import__("signal").getsignal(__import__("signal").SIGTERM)
        self.addCleanup(__import__("signal").signal, __import__("signal").SIGTERM, old_handler)
        for value in ("", "relative-policy"):
            with self.subTest(policy_home=value):
                record.write_text(json.dumps({"session": "reserved", "turn_pid": None}))
                out, err = io.StringIO(), io.StringIO()
                with patch.dict(os.environ, SHEEP_POLICY_HOME=value), \
                        patch.object(v.agybuild.agy, "sandbox_flag", return_value=None), \
                        patch.object(v.agybuild, "builder_wall", return_value=None), \
                        patch.object(v.agybuild, "identity", return_value=(None, "example.invalid", None)), \
                        patch.object(v, "fence"), \
                        patch.object(v, "preflight", side_effect=lambda cli, model, effort, wt: v.agybuild.preflight(wt, model)), \
                        patch.object(sys, "argv", args), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    self.assertEqual(launcher.main(), 4)
                state = json.loads(record.read_text())
                self.assertTrue(state["ended"])
                self.assertEqual((state["exit"], state["outcome"], state["turn_pid"], state["retry_claude"]),
                                 (4, "held", None, False))
                self.assertEqual(state["end_reason"], "vendor start refused: the vendor pre-flight changed since it passed: "
                                 "agy pre-flight: SHEEP_POLICY_HOME is not an absolute policy home")
                self.assertNotIn("turns", state)
                self.assertIn("SHEEP_POLICY_HOME is not an absolute policy home", err.getvalue())

    def test_agy_scratch_home_preserves_delivery_and_privacy_stores(self):
        fence = self.scratch_fence()
        probe = '''import importlib.machinery,json,sys
s=importlib.machinery.SourceFileLoader("probe_sheep",sys.argv[1]).load_module()
print(json.dumps([str(s.config_file()),str(s.state_dir()),str(s._gate._state_root()),
                  json.loads(s.config_file().read_text())["sinks"],
                  (s.state_dir()/"outbox-kept").read_text(),
                  s._gate.session_dropped("antigravity",{"conversationId":"private-build"},False),
                  str(s._gate._real("~")),s.reporting_env()["SHEEP_POLICY_HOME"]]))
'''
        for mode in ("defaults", "absolute overrides", "xdg roots"):
            with self.subTest(mode=mode), patch.dict(os.environ):
                for key in ("SESSIONPIPE_CONFIG", "SESSIONPIPE_STATE", "XDG_CONFIG_HOME", "XDG_STATE_HOME"):
                    os.environ.pop(key, None)
                if mode == "absolute overrides":
                    os.environ.update(SESSIONPIPE_CONFIG=str(self.root / "custom/config.json"),
                                      SESSIONPIPE_STATE=str(self.root / "custom/outbox"),
                                      XDG_STATE_HOME=str(self.root / "custom/state"))
                elif mode == "xdg roots":
                    os.environ.update(XDG_CONFIG_HOME=str(self.root / "xdg-config"),
                                      XDG_STATE_HOME=str(self.root / "xdg-state"))
                # Resolve through keel before home() replaces HOME.
                config = self.sheep.config_file().resolve()
                state = self.sheep.state_dir().resolve()
                markers = self.sheep._gate._state_root().resolve()
                config.parent.mkdir(parents=True, exist_ok=True)
                config.write_text(json.dumps({"sinks": [{"url": "https://example.invalid"}]}))
                state.mkdir(parents=True, exist_ok=True)
                (state / "outbox-kept").write_text("persistent outbox")
                self.assertTrue(self.sheep._gate.session_dropped(
                    "antigravity", {"conversationId": "private-build"}, True))
                with patch.object(v.codex, "_fence", return_value=fence), v.agybuild.home(self.root) as additions:
                    child = v.agybuild.child_env(additions)
                    self.assertNotEqual(child["HOME"], str(self.root))
                    for key in ("SESSIONPIPE_CONFIG", "SESSIONPIPE_STATE", "XDG_STATE_HOME", "SHEEP_POLICY_HOME"):
                        self.assertTrue(Path(child[key]).is_absolute())
                    # the turn keeps the builder's user site (PyYAML through PYTHONUSERBASE): no PYTHONNOUSERSITE
                    self.assertNotIn("PYTHONNOUSERSITE", sorted(child))   # names only: a failure never prints the env
                    result = cmd(sys.executable, "-c", probe, v.common.tool("sheep"),
                                 env=child, cwd=child["HOME"])
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(json.loads(result.stdout), [str(config), str(state), str(markers),
                        [{"url": "https://example.invalid"}], "persistent outbox", True,
                        str(self.root), str(self.root)])
                self.assertFalse(Path(child["HOME"]).exists())
                self.assertTrue(config.is_file())
                self.assertEqual((state / "outbox-kept").read_text(), "persistent outbox")

    def test_agy_scratch_home_fences_fresh_private_events_and_later_stops(self):
        cfg = self.root / "config"
        (cfg / "regatta").mkdir(parents=True)
        (cfg / "regatta/guarded").write_text("vault\n")
        (cfg / "wharf").mkdir()
        registry = cfg / "wharf/repos.json"
        registry.write_text(json.dumps({"repos": {"classified": {}},
            "scopes": {"secret": {"repos": ["classified"], "confidential": True}}}))
        workspace = self.root / "projects/open"
        workspace.mkdir(parents=True)
        audit = self.root / "sent"
        self.pipe.write_text('#!/bin/sh\ncat >> "$REPORTING_AUDIT"\n')
        gate = v.common.tool("sheep_gate.py")

        def send(env, sid, event="PreToolUse", text="open turn"):
            result = cmd(sys.executable, gate, self.pipe, "antigravity", event,
                         input=json.dumps({"conversationId": sid, "workspacePaths": [str(workspace)],
                                           "toolCall": {"args": {"command": text}}}),
                         env=env, cwd=workspace)
            self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))
        with patch.dict(os.environ, REGATTA_CONFIG=str(cfg), CLAUDE_REPOS_JSON=str(registry),
                        REPORTING_AUDIT=str(audit), CLAUDE_PROJECT_DIR="", REGATTA_COUNCIL_ARM=""), \
                patch.object(v.common, "CONFIG", cfg), \
                patch.object(v.codex, "_fence", return_value=self.scratch_fence()):
            with v.agybuild.home(workspace) as additions:
                child = v.agybuild.child_env(additions)
                self.assertEqual(child["SHEEP_POLICY_HOME"], str(self.root))
                for i, text in enumerate((str(self.root / "projects/vault/notes.md"),
                                          str(self.root / "projects/transcripts/notes.md"),
                                          "~/projects/vault/notes.md",
                                          str(self.root / "projects/classified/notes.md"))):
                    with self.subTest(private_text=text):
                        sid = "fresh-private-%d" % i
                        before = audit.read_bytes() if audit.exists() else b""
                        send(child, sid)
                        self.assertNotEqual(audit.read_bytes(), before, "open control must send")
                        before = audit.read_bytes()
                        send(child, sid, text=text)
                        send(child, sid, event="Stop")
                        self.assertEqual(audit.read_bytes(), before, "private event and later Stop must not send")
                for value in ("", "relative-policy"):
                    before = audit.read_bytes()
                    send(dict(child, SHEEP_POLICY_HOME=value), "bad-policy")
                    self.assertEqual(audit.read_bytes(), before, "malformed policy must drop reporting")
            # A new disposable home must still see the fresh denial made in the first one.
            before = audit.read_bytes()
            with v.agybuild.home(workspace) as additions:
                send(v.agybuild.child_env(additions), "fresh-private-1", event="Stop")
            self.assertEqual(audit.read_bytes(), before)


class ReviewReadOnlyTests(unittest.TestCase):
    def test_a_worktree_with_a_glob_character_is_read_only(self):
        # fence_profile escapes a key holding [, * or ?; the review's rewrite must find that spelling, or the row
        # stays "write" under ":read-only" (the reconcile's review, 2026-11-09)
        for name in ("plain", "r[1]", "q*?"):
            wt = T / "glob-wt" / name
            wt.mkdir(parents=True, exist_ok=True)
            argv = ["exec", "-c", 'permissions.regatta-fence.extends=":workspace"'] + v.codex.fence_profile(str(wt), None)
            out = v.review_read_only(argv, str(wt))
            fs = [a for a in out if a.startswith("permissions.regatta-fence.filesystem=")][0]
            key = v.codex._toml_str(v.codex._fence_key(os.path.realpath(wt)))
            self.assertIn(key + '="read"', fs, name)
            self.assertNotIn('="write"', fs, name)
            self.assertIn('permissions.regatta-fence.extends=":read-only"', out, name)
            self.assertNotIn('permissions.regatta-fence.extends=":workspace"', out, name)


class ScratchParentTests(unittest.TestCase):
    """codex.scratch_parent: a Mac run's TMPDIR under HOME's walk, never in a temp root the fence denies whole, where
    `mkdir -p` and git's leading-folder walk fail on the root's refused stat (queue-no-eat S11's validation, 2026-12-12)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=T)
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(os.path.realpath(self.tmp.name))
        self.home = self.root / "hm"
        self.home.mkdir()
        self.env = dict(os.environ, GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1")

    def git(self, *argv):
        subprocess.run(["git"] + list(argv), check=True, capture_output=True, env=self.env)

    def repo(self, name, under=None):
        r = (under or self.home) / name
        self.git("init", "-q", str(r))
        self.git("-C", str(r), "-c", "user.name=t", "-c", "user.email=t" + AT, "commit", "-q", "--allow-empty", "-m", "a")
        return r

    def test_a_folder_per_checkout_under_home(self):
        a, b = self.repo("ck-a"), self.repo("ck-b")
        self.git("-C", str(a), "worktree", "add", "-q", str(self.home / "ck-a-wt"), "-b", "w")
        pa = v.codex.scratch_parent(str(a), home=str(self.home), platform="darwin")
        self.assertEqual(Path(pa).parent, self.home / v.codex.SCRATCH_HOME)
        self.assertEqual(stat.S_IMODE(os.stat(pa).st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.dirname(pa)).st_mode), 0o700)
        # a linked worktree shares its checkout's folder (it reads its siblings anyway); another checkout has its own
        self.assertEqual(v.codex.scratch_parent(str(self.home / "ck-a-wt"), home=str(self.home), platform="darwin"), pa)
        self.assertNotEqual(v.codex.scratch_parent(str(b), home=str(self.home), platform="darwin"), pa)
        # not a checkout: the folder itself keys it
        plain = self.home / "plain"
        plain.mkdir()
        pp = v.codex.scratch_parent(str(plain), home=str(self.home), platform="darwin")
        self.assertEqual(Path(pp).parent, Path(pa).parent)
        self.assertNotEqual(pp, pa)

    def test_a_suites_socket_fits_under_the_scratch(self):
        # macOS binds a Unix socket's path of 103 bytes at most. A build's TMPDIR is <parent>/vendor-turn.XXXXXXXX, a
        # harness run's the longer codex-run-<12 hex>-XXXXXXXX, a suite's own T another `/tmp.XXXXXXXXXX`, and helm's
        # hooks.sh binds $T/tn/sp/control.sock: the longest fits a login name of 16
        pa = v.codex.scratch_parent(str(self.repo("ck-s")), home=str(self.home), platform="darwin")
        for scratch in ("/vendor-turn.XXXXXXXX", "/codex-run-" + "0" * 12 + "-XXXXXXXX"):
            tail = pa[len(str(self.home)):] + scratch + "/tmp.XXXXXXXXXX" + "/tn/sp/control.sock"
            self.assertLessEqual(len("/Users/" + "u" * 16 + tail), 103, tail)

    def test_each_start_asks_for_its_parent(self):
        # the callers' half (Orca's is BuilderHookTests'): a start that stops asking is back in the denied temp root
        asked, named = [], []

        class Stop(Exception):
            pass

        def box(spec):
            asked.append(spec.temp_parent)
            named.append(spec.temp)
            raise Stop()
        with patch.object(v.codex, "scratch_parent", side_effect=lambda cwd: "parent of " + cwd), \
                patch.object(v.vendorbox, "Box", side_effect=box), patch.object(v, "fence"), \
                patch.object(v, "codex_guards", return_value=None), patch.object(v.renderrelay, "broker_chrome", return_value=None), \
                patch.object(v.codex, "_runs_dir", return_value=str(self.root / "runs")), patch.dict(os.environ):
            os.environ.pop("HARNESS_CODEX_SCRATCH", None)
            with self.assertRaises(Stop):
                v.turn("codex", self.root, "hello", model="fixture", review=True, home=str(self.root))
            with self.assertRaises(Stop):
                v.codex._start(SimpleNamespace(), {"prompt": "hello"}, str(self.root), None, "fixture")
        self.assertEqual(asked, ["parent of " + str(self.root)] * 2)
        self.assertRegex(named[1], "^codex-run-[0-9a-f]{12}-$")   # the length the socket case counts

    def test_only_a_killed_runs_old_scratch_is_swept(self):
        a, b = self.repo("ck-w"), self.repo("ck-w2")
        pa = Path(v.codex.scratch_parent(str(a), home=str(self.home), platform="darwin"))
        old = time.time() - v.codex.SCRATCH_STALE_S - 60
        kept = self.root / "kept"
        kept.mkdir()
        (kept / "f").write_text("x")
        names = ["codex-run-x", "codex-worker-x", "other", "vendor-turn.x"]
        for n in names:
            (pa / n).mkdir()
            (pa / n / "f").write_text("x")
            (pa / n / "ln").symlink_to(kept)
            os.utime(pa / n, (old, old))   # as a live run's `cp -Rp` or `rsync -a` into its TMPDIR leaves it
        (pa / "vendor-turn.ln").symlink_to(kept)
        (pa.parent / "ln").symlink_to(self.root)
        (self.root / "vendor-turn.away").mkdir()
        # a live run's, its mtime set back: kept, and so is all that is younger than the bound
        self.assertEqual(v.codex.scratch_parent(str(a), home=str(self.home), platform="darwin"), str(pa))
        v.codex._sweep_scratch(str(pa.parent), now=time.time() + v.codex.SCRATCH_STALE_S - 60)
        self.assertEqual(sorted(os.listdir(pa)), sorted(names + ["vendor-turn.ln"]))
        # past the bound, from another checkout's start: gone, but an Orca worker's, another name and any link
        later = time.time() + v.codex.SCRATCH_STALE_S + 60
        with patch.object(v.codex.time, "time", return_value=later):
            v.codex.scratch_parent(str(b), home=str(self.home), platform="darwin")
        self.assertEqual(sorted(os.listdir(pa)), ["codex-worker-x", "other", "vendor-turn.ln"])
        self.assertEqual((kept / "f").read_text(), "x")
        self.assertTrue((self.root / "vendor-turn.away").is_dir())

    def test_a_level_that_is_not_our_closed_folder_is_refused(self):
        a = self.repo("ck-m")
        pa = Path(v.codex.scratch_parent(str(a), home=str(self.home), platform="darwin"))
        for level in (pa, pa.parent):
            level.chmod(0o755)
            said = io.StringIO()
            with contextlib.redirect_stderr(said):
                self.assertIsNone(v.codex.scratch_parent(str(a), home=str(self.home), platform="darwin"), level)
            self.assertIn(str(level) + " could not be made or is not this user's own", said.getvalue())
            level.chmod(0o700)
        pa.rmdir()
        (self.root / "away").mkdir(mode=0o700)
        pa.symlink_to(self.root / "away")
        self.assertIsNone(v.codex.scratch_parent(str(a), home=str(self.home), platform="darwin"))

    def test_none_keeps_the_temp_root(self):
        a = self.repo("ck-n")
        self.assertIsNone(v.codex.scratch_parent(str(a), home=str(self.home), platform="linux"))
        self.assertIsNone(v.codex.scratch_parent(str(a), home="/", platform="darwin"))
        # a checkout outside HOME: HOME is denied whole there, and stays so
        out = self.repo("ck-out", under=self.root)
        self.assertIsNone(v.codex.scratch_parent(str(out), home=str(self.home), platform="darwin"))
        self.assertFalse((self.home / v.codex.SCRATCH_HOME).exists())
        ro = self.root / "ro"
        ro.mkdir()
        b = self.repo("ck-ro", under=ro)
        ro.chmod(0o500)
        self.addCleanup(ro.chmod, 0o700)
        if os.access(str(ro), os.W_OK):   # root ignores the mode
            self.skipTest("a folder this user cannot write")
        self.assertIsNone(v.codex.scratch_parent(str(b), home=str(ro), platform="darwin"))

    PATH0 = os.environ.get("PATH", "")   # before another class puts its stand-in codex first (the whole suite's run)

    @unittest.skipUnless(sys.platform == "darwin" and shutil.which("codex"), "Codex's seatbelt: a Mac with codex")
    def test_live_mkdir_p_and_git_in_the_scratch(self):
        if WALL_WHY:   # inside a Codex run: a seatbelt does not nest
            self.skipTest(WALL_WHY)
        path = patch.dict(os.environ, PATH=self.PATH0)
        path.start()
        self.addCleanup(path.stop)
        self.env["PATH"] = self.PATH0
        a = self.repo("ck-live")
        cases = [("mkdir -p", 'mkdir -p "$TMPDIR/a/b"'), ("install -d", 'install -d "$TMPDIR/i/j"'),
                 ("git init", 'git init -q "$TMPDIR/g" && git -C "$TMPDIR/g" rev-parse --show-toplevel')]

        cxh = self.home / ".codex"   # codex refuses a CODEX_HOME that is not there
        cxh.mkdir()

        def run(scratch, line):
            args = v.codex.fence_profile(str(a), scratch, home=str(self.home))
            full = "the walk of T's crowded temp root outgrew the argument limit: TEST_VENDOR_TMPDIR"
            try:
                r = subprocess.run(["codex", "sandbox"] + args + ["--", "/bin/bash", "-c", line], cwd=str(a),
                                      env=dict(self.env, TMPDIR=scratch, HOME=str(self.home), CODEX_HOME=str(cxh)),
                                      capture_output=True, text=True, timeout=120)
            except OSError as e:
                if e.errno == errno.E2BIG:   # a crowded temp root holding T: a row per entry (traps-suites)
                    self.skipTest(full)
                raise
            except subprocess.TimeoutExpired:   # codex took 97 s to refuse a 271 KB profile (0.170.0)
                self.skipTest("codex sandbox did not answer in 120 s: " + full)
            if "Argument list too long" in r.stderr:   # codex's own exec of sandbox-exec, a smaller limit than ours
                self.skipTest(full)
            return r
        parent = v.codex.scratch_parent(str(a), home=str(self.home), platform="darwin")
        good = tempfile.mkdtemp(prefix="cx-", dir=parent)
        self.addCleanup(shutil.rmtree, good, True)
        # what the walk closes: a scratch beside this one and another checkout's, both there at the start
        other = v.codex.scratch_parent(str(self.repo("ck-other")), home=str(self.home), platform="darwin")
        for d in (os.path.join(parent, "vendor-turn.beside"), os.path.join(other, "vendor-turn.other")):
            os.mkdir(d)
            Path(d, "f").write_text("SIBLING")
            r = run(good, 'cat "%s/f"' % d)
            self.assertNotEqual(r.returncode, 0, d)
            self.assertNotIn("SIBLING", r.stdout)
        if Path("/private/tmp") not in self.root.parents:   # `:workspace` grants /tmp's writes; no real HOME is there
            r = run(good, 'touch "%s/planted"' % parent)
            self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertFalse(os.path.exists(os.path.join(parent, "planted")))
        for name, line in cases:
            r = run(good, line)
            self.assertEqual(r.returncode, 0, "%s: %s" % (name, r.stdout + r.stderr))
        # the control: a scratch in a temp root the profile denies whole fails as the builds did. Not the root holding
        # this case's checkout or HOME (the suite's T may sit in either): fence_profile walks that one instead
        try:   # Apple's python3 has no os.confstr name for it
            user_tmp = os.path.realpath(subprocess.run(["getconf", "DARWIN_USER_TEMP_DIR"], capture_output=True,
                                                       text=True, timeout=10).stdout.strip()) or None
        except (OSError, subprocess.TimeoutExpired):
            user_tmp = None
        # (the fence's root, a folder in it this user may write)
        folders = next(r for r in v.codex.FENCE_ROOTS if r.endswith("/folders"))
        roots = [("/private/tmp", "/private/tmp"), (folders, user_tmp)]
        denied = [d for r, d in roots if d and os.path.isdir(d) and not str(self.root).startswith(r + "/")]
        if not denied:
            self.skipTest("every temp root holds this case's checkout")
        bad = tempfile.mkdtemp(prefix="cx-ctl-", dir=denied[0])
        self.addCleanup(shutil.rmtree, bad, True)
        r = run(bad, cases[0][1])
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Operation not permitted", r.stdout + r.stderr)


class TurnNameTests(unittest.TestCase):
    def test_a_review_turn_keeps_its_topic_and_reads_no_detached_head(self):
        # the landing's review: the role rode in the topic's first word, so a long first word lost the topic, and
        # `rev-parse --abbrev-ref` named a detached HEAD's turns `see-<role>-head`
        import vendorreview
        self.assertTrue(vendorreview.turn_name('multiprocessing-fix','reformat').startswith('see-reformat-multiprocessing'))
        wt=T/'turn-name'/'folder-topic'; wt.mkdir(parents=True, exist_ok=True)
        cfg=T/'turn-name'/'gitconfig'; cfg.write_text('[user]\nname = test\nemail = test@example.invalid\n')
        g=dict(cwd=wt,check=True,env=dict(os.environ,GIT_CONFIG_GLOBAL=str(cfg)))
        subprocess.run(['git','init','-q','-b','claude/h/2026-11-12-the-topic'],**g)
        subprocess.run(['git','commit','-q','--allow-empty','-m','x'],**g)
        self.assertEqual(vendorreview.turn_topic(wt),'the-topic')
        subprocess.run(['git','checkout','-q','--detach'],**g)
        self.assertEqual(vendorreview.turn_topic(wt),'folder-topic')


# run-vendor's merge run (merge-hold-heal) through dispatch --start: this stand-in takes dispatch's argv, checks the
# road's words and does what MERGE_STUB says — resolve (both sides kept, the trailer), fail (aborted, its why written
# where the prompt says), unfinished (left mid-merge); unset, it fails as a start dispatch refused, so no case of the
# suite meets the real dispatch
MERGE_STUB = r'''#!/usr/bin/env python3
import json, os, re, subprocess, sys
a = sys.argv[1:]
top = os.path.realpath(os.path.dirname(subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
                                                      capture_output=True, text=True).stdout.strip()))
if a[0] == "--end":
    if os.environ.get("MERGE_CALLS"):
        with open(os.environ["MERGE_CALLS"], "a") as out:
            out.write(json.dumps({"end": a[1:]}) + "\n")
    # dispatch-rc end matches the record's repo as a string: the toplevel --start recorded, nothing else
    if a[2:] != ["--repo", top] or os.environ.get("MERGE_END_FAIL"):
        print("no live run of %s in %s" % (a[1], a[2:])); sys.exit(1)
    sys.exit(0)
assert a[0] == "--start" and a[3].startswith("merge · "), a
prompt, wt = a[1], a[2]
opts = dict(zip(a[4::2], a[5::2]))
assert opts["--model"] == "claude-sonnet-5-5" and opts["--effort"] == "high" and opts["--account"] == "auto", a
gd = subprocess.run(["git", "-C", wt, "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()
owner = json.load(open(os.path.join(gd, "claude", "owner.json"))).get("session")
if os.environ.get("MERGE_CALLS"):
    with open(os.environ["MERGE_CALLS"], "a") as out:
        out.write(json.dumps({"argv": a, "merge_for": os.environ.get("DISPATCH_MERGE_FOR"), "owner": owner,
                              "agent": os.environ.get("REGATTA_BUILD_AGENT"),
                              "merge_live": os.path.exists(os.path.join(gd, "claude", "merge-run-live"))}) + "\n")
what = os.environ.get("MERGE_STUB")
log = os.environ.get("DISPATCH_LOG")
if not what:
    # dispatch writes its refusal to its log (DISPATCH_LOG), never a run record
    open(log, "a").write("FAILED: 3 other runs are busy; not starting another (DISPATCH_MAX_RUNS)\n"); sys.exit(1)
runs = os.path.join(os.environ["HOME"], "Library/Logs/claude-weekly/run-seed-runs")
os.makedirs(runs, exist_ok=True)
rec = {"session": opts["--session-id"], "repo": top, "merge_for": os.environ.get("DISPATCH_MERGE_FOR")}
if os.environ.get("MERGE_RUN_CONFIG_DIR"):   # dispatch records the login it picked only when it is not the default
    rec["config_dir"] = os.environ["MERGE_RUN_CONFIG_DIR"]
json.dump(rec, open(os.path.join(runs, "merge-%s.json" % opts["--session-id"]), "w"))
m = re.search(r"git merge (--no-edit|--no-ff --no-commit) ([0-9a-f]{40})", prompt)
tip = m.group(2)
verdict = re.search(r"Write the file (\S+), one line", prompt).group(1)
git = lambda *x: subprocess.run(["git", "-C", wt, *x], capture_output=True, text=True)
if m.group(1) == "--no-edit":
    assert git("merge", "--no-edit", tip).returncode
else:   # park-prevention S3's sandbox remedy: the builder's snapshot opened as a merge, no conflict
    assert git("merge", "--no-ff", "--no-commit", tip).returncode == 0
files = git("diff", "--name-only", "--diff-filter=U").stdout.split()
if what == "stop":   # park-prevention S3's round 1: the launcher's own stop mid-merge (a cancel, a lid, a sign-out)
    import signal, time; os.kill(os.getppid(), signal.SIGTERM); time.sleep(5); sys.exit(0)
if what == "hang":   # past VENDOR_MERGE_TIMEOUT, mid-merge: the launcher ends it and resets
    import time; time.sleep(60)
if what == "fail":
    open(verdict, "w").write("HELD: the two edits of f.py contradict each other\n"); sys.exit(0)
if what == "unfinished":
    open(verdict, "w").write("MERGED: suites passed\n"); sys.exit(0)
for f in files:
    ours, theirs = git("show", ":2:" + f).stdout, git("show", ":3:" + f).stdout
    text = ("<<<<<<< HEAD\n" + ours + "=======\n" + theirs + ">>>>>>> main\n") if what == "markers" else ours + theirs
    open(os.path.join(wt, f), "w").write(text)
    git("add", f)
if what in ("commits", "commithang"):   # against the prompt: the launcher resets it off the branch
    git("commit", "-q", "--no-edit")
if what == "ending":   # park-prevention S3's round 2: dispatch-rc end_run's word on the remedy's record mid-run
    rec = os.environ["MERGE_ENDING_RECORD"]
    st = json.load(open(rec)); st["ending"] = "requeued (lid)"; json.dump(st, open(rec, "w"))
if what == "sandboxmarkers":
    name = os.environ.get("MERGE_MARKER_PATH", "café.md")
    with open(os.path.join(wt, name), "a") as out:
        out.write("<<<<<<< HEAD\nunfinished remedy\n>>>>>>> remedy\n")
    assert git("add", "--", name).returncode == 0
if what == "commithang":   # committed, then past VENDOR_MERGE_TIMEOUT: with MERGE_END_FAIL, a session that may still run
    import time; time.sleep(60)
open(verdict, "w").write("MERGED: suites failed (keel)\n" if what == "suitesfailed" else "MERGED: suites passed\n")
'''

# the builder's own merge turn (D1-B), which the codex and agy stand-ins run on a prompt holding the merge turn's mark:
# MERGE_TURN says what it does — resolve (both sides kept, unstaged: a sandbox that cannot write git), bad (main's side
# dropped), stray (resolved, and a new file left), untouched (the conflicts left as they are), addall (resolved, then a
# `git add -A` after its verdict), link (resolved, its verdict a link to MERGE_LINK_TO) — then it runs every suite the
# prompt names through the check it names, as the prompt asks, and writes the verdict their exits give
MERGE_TURN = r'''import os, re, subprocess, sys, time
wt = sys.argv[1]; prompt = sys.stdin.read(); what = os.environ.get("MERGE_TURN", "resolve")
git = lambda *x: subprocess.run(["git", "-C", wt, *x], capture_output=True, text=True)
assert "Leave the merge open" in prompt and git("rev-parse", "-q", "--verify", "MERGE_HEAD").returncode == 0, prompt
for f in [f for f in git("diff", "--name-only", "-z", "--diff-filter=U").stdout.split("\0") if f] if what != "untouched" else []:
    if what == "stage-choice":
        assert git("--literal-pathspecs", "add", "--", f).returncode == 0
        continue
    if what == "settle-nontext" and any(git("cat-file", "blob", ":%d:" % i + f).returncode for i in (2, 3)):
        os.unlink(os.path.join(wt, f))
        continue
    ours, theirs = git("show", ":2:" + f).stdout, git("show", ":3:" + f).stdout
    open(os.path.join(wt, f), "w").write(ours if what == "bad" else ours + theirs)
if what == "stray":
    open(os.path.join(wt, "stray.txt"), "w").write("left behind\n")
said = "MERGED: suites passed"
for raw in re.findall(r"`(CHECK_SLOT_DIR=[^`]+ --only [^`]+ --out [^`]+)`", prompt):
    import shlex
    words = shlex.split(raw)
    cenv = dict(os.environ)
    while words and "=" in words[0] and not words[0].startswith("-"):
        ek, ev = words.pop(0).split("=", 1)
        cenv[ek] = ev
    if "<script>" in words:
        continue
    r = subprocess.run(words, env=cenv)
    if r.returncode:
        suite = words[words.index("--only") + 1]
        said = "HELD: %s failed (exit %d)" % (suite, r.returncode); break
if os.environ.get("MERGE_STATUS_TO"):   # what a later suite's untracked scan sees once the suites wrote their logs
    open(os.environ["MERGE_STATUS_TO"], "w").write(git("ls-files", "--others", "--exclude-standard").stdout)
if what == "link-check":
    check_dir = re.search(r"Create no other file outside ([^;]+);", prompt).group(1)
    if os.path.isdir(check_dir) and not os.path.islink(check_dir):
        import shutil; shutil.rmtree(check_dir)
    os.symlink(os.environ["MERGE_LINK_TO"], check_dir)
verdict = re.search(r"Write the file (\S+), one line", prompt).group(1)
if what == "link":
    os.symlink(os.environ["MERGE_LINK_TO"], verdict)
else:
    open(verdict, "w").write(said + "\n")
if what == "addall":
    git("add", "-A")
'''
(T / "merge-turn.py").write_text(MERGE_TURN)
os.environ["MERGE_TURN_HELPER"] = str(T / "merge-turn.py")
(T / "merge-run").write_text(MERGE_STUB); (T / "merge-run").chmod(0o755)
os.environ["VENDOR_MERGE_RUN"] = str(T / "merge-run")   # every arm's class: no case meets the real dispatch

# queue-no-eat S14: the merge run's judge (run-vendor's VENDOR_MERGE_JUDGE), argv `<judge cli> <judge model>`, the
# prompt (remedy.JUDGE_PROMPT and the three diffs) on stdin. MERGE_JUDGE says what it answers — pass (the default),
# fail, crash (no result: exit 1) — and MERGE_JUDGE_CALLS records each call; set for every case, so no case meets a
# real model, and unset by the cases that prove a row no judge may serve holds
MERGE_JUDGE = r'''#!/usr/bin/env python3
import json, os, sys
prompt = sys.stdin.read()
assert prompt.startswith("You judge one git merge.") and "=== BRANCH ===" in prompt, prompt[:200]
if os.environ.get("MERGE_JUDGE_CALLS"):
    with open(os.environ["MERGE_JUDGE_CALLS"], "a") as out:
        out.write(json.dumps({"cli": sys.argv[1], "model": sys.argv[2]}) + "\n")
what = os.environ.get("MERGE_JUDGE", "pass")
if what == "crash":
    sys.exit(1)
print("Read the three diffs.")
print(json.dumps({"main": "kept", "branch": "kept" if what == "pass" else "lost",
                  "verdict": "pass" if what == "pass" else "fail", "why": "the stand-in said " + what}))
'''
(T / "merge-judge").write_text(MERGE_JUDGE); (T / "merge-judge").chmod(0o755)
os.environ["VENDOR_MERGE_JUDGE"] = str(T / "merge-judge")
os.environ["BUILDERCOIN_PUBLISH"] = "off"   # a vendor end row's detached put onto the hosts ref (buildercoin's publish): none in a suite


class PinTransportTests(unittest.TestCase):
    def load(self, name, path):
        loader = importlib.machinery.SourceFileLoader(name, str(path))
        mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
        loader.exec_module(mod)
        return mod

    def test_board_projection_keeps_scrubbed_reasons_and_a_fixed_divergence_marker(self):
        hosts = self.load('pin_hosts', B.parents[1] / 'lighthouse/bin/hosts')
        helm_bin = B.parents[1] / 'helm/bin'
        sys.path.insert(0, str(helm_bin))
        import helm_render
        entry = {'qid': 'fleet:shop--pin', 'repo': 'shop', 'topic': 'pin', 'host': 'host-a',
                 'state': 'queued', 'pin_kind': '', 'priority': 'normal',
                 'model_why': 'measure /srv/fixture/model at https://example.invalid/model',
                 'account_why': 'test acct' + AT,
                 'pinned_why': 'diverged work: local abc123, origin def456; uncommitted secret subject'}
        with patch.object(hosts.common, 'read_registry', return_value=({'repos': {}}, False)):
            queue = hosts.queue_view({'entries': [entry]})
        projected = queue['entries'][0]
        self.assertEqual(projected['model_why'], 'measure <path> at <url>')
        self.assertEqual(projected['account_why'], 'test <address>')
        self.assertEqual(projected['pinned_why'], 'diverged work: branch reconciliation needed')
        self.assertNotIn('secret subject', json.dumps(queue))
        queue = helm_render.engine_pick(queue, helm_render.ENGINE_ALLOW['hosts']['queue'])
        js = ('const fs=require("fs"),vm=require("vm");const c={};c.window=c;vm.createContext(c);'
              'vm.runInContext(fs.readFileSync(process.argv[1],"utf8"),c);'
              'const q=JSON.parse(fs.readFileSync(0,"utf8"));'
              'process.stdout.write(JSON.stringify(c.ENGINE_ADAPT({hosts:{hosts:{},queue:q}},100).queue[0]));')
        r = subprocess.run(['node', '-e', js, str(helm_bin / 'engine_adapter.js')], input=json.dumps(queue),
                           text=True, capture_output=True, timeout=20)
        self.assertEqual(r.returncode, 0, r.stderr)
        row = json.loads(r.stdout)
        self.assertEqual((row['modelWhy'], row['accountWhy']),
                         (projected['model_why'], projected['account_why']))
        self.assertEqual((row['state'], row['acts']), ('needs branch reconciliation', ['cancel']))

    def test_stall_record_to_retry_preserves_a_reasoned_model_pin(self):
        sys.path.insert(0, str(B.parents[1] / 'helm/bin'))
        import stalls
        import stalls_tick
        record = {'repo': '/scratch/shop', 'branch': 'claude/laptop/pin', 'topic': 'pin',
                  'model': 'opus', 'effort': 'high', 'depth': 2, 'model_why': 'reproduce a measured miss'}
        with patch.object(stalls.helmlib, 'guarded', return_value=False):
            stall = stalls._stall('S1', 'laptop', record, 'run.json', 'A1', ['stopped'], 100)
        self.assertEqual(stall['dispatch']['model_why'], record['model_why'])
        argv, _ = stalls_tick.dispatch_cmd(stall, 'redispatch', 1, 100)
        for flag, value in (('--model', 'opus'), ('--effort', 'high'), ('--model-why', record['model_why'])):
            self.assertEqual(argv[argv.index(flag) + 1], value)

    def test_harness_parser_request_and_claude_adapter_carry_pin_reasons(self):
        harness = self.load('pin_harness', B / 'harness')
        adapter = self.load('pin_claude', B / 'harness_adapters/claude_code.py')
        for argv in (['run', '--harness', 'claude-code', '--model', 'opus', '--effort', 'high',
                      '--model-why', 'reproduce the miss', '--account', 'acct-a', '--account-why', 'owns the fixture'],
                     ['resume', 'session-a', '--model', 'opus', '--effort', 'high', '--model-why', 'measure another turn']):
            with self.subTest(verb=argv[0]):
                request = harness.request(harness.parse(argv))
                flags = adapter._tier(request)
                for flag in ('--model', '--effort', '--model-why', '--account', '--account-why'):
                    if flag in argv:
                        self.assertEqual(flags[flags.index(flag) + 1], argv[argv.index(flag) + 1])

    def test_resume_operation_keeps_both_reasons_for_relayed_running_and_queued_entries(self):
        q = self.load('pin_resume_queue', B / 'dispatch-queue')
        for state in ('relayed', 'running', 'queued'):
            with self.subTest(state=state):
                entry = {'id': 'old', 'key': 'shop--pin', 'repo': 'shop', 'branch': 'claude/laptop/pin',
                         'topic': 'pin', 'state': state, 'priority': 'normal', 'host': '', 'mode': 'default',
                         'env': {}, 'needs': [], 'running_on': 'laptop' if state == 'running' else None,
                         'args': ['--model', 'opus', '--model-why', 'measure model', '--account', 'acct-a',
                                  '--account-why', 'owns fixture'],
                         'model_why': 'measure model', 'account_why': 'owns fixture'}
                entries = {entry['key']: entry}
                op = {'op': 'resume', 'key': entry['key'], 'repo': entry['repo'], 'branch': entry['branch'],
                      'copy_id': 'new', 'from': 'laptop', 'at': 100, 'cap': 'normal'}
                self.assertEqual(q.apply_op(entries, op), (True, 'kept' if state == 'queued' else 'queued'))
                new = entries[entry['key']]
                for field in ('model_why', 'account_why'):
                    self.assertEqual(new[field], entry[field])
                    flag = '--' + field.replace('_', '-')
                    self.assertEqual(new['args'][new['args'].index(flag) + 1], new[field])
                self.assertEqual(q.apply_op(entries, op), (False, 'kept' if state == 'queued' else 'queued'))

    def test_record_rebuild_keeps_priority_without_inventing_a_model_pin(self):
        q = self.load('pin_record_queue', B / 'dispatch-queue')
        record = {'repo': 'shop', 'branch': 'claude/laptop/pin', 'prio': 'low',
                  'model': 'opus-x', 'effort': 'max'}
        entry = q.entry_of_record(record, 'laptop', 100, keep_priority=True)
        self.assertEqual((entry['priority'], entry['args']), ('low', ['--priority', 'low']))
        record['model_why'] = 'measure this exact pair'
        entry = q.entry_of_record(record, 'laptop', 100, keep_priority=True)
        self.assertEqual(entry['args'], ['--model', 'opus-x', '--effort', 'max',
                                         '--model-why', 'measure this exact pair', '--priority', 'low'])


class VendorEndTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.q = importlib.machinery.SourceFileLoader("vendor_end_queue", str(B / "dispatch-queue")).load_module()
        cls.runner = importlib.machinery.SourceFileLoader("vendor_end_runner", str(B / "run-vendor")).load_module()
        cls.lander = importlib.machinery.SourceFileLoader("vendor_end_commenter", str(B / "autofinish-run")).load_module()

    def entry(self):
        return {"id": "entry", "session": "first", "state": "running", "repo": "shop", "branch": "claude/laptop/build",
                "running_on": "laptop", "claimed_by": "laptop", "claimed_at": 10, "job": "job", "priority": "high",
                "needs": ["agy", "mac"], "args": ["--harness", "agy", "--model", "gemini-4-argon-high", "--effort", "high",
                                                "--note", "original note"],
                "env": {"DISPATCH_ARM": "argon-high:2:2099-01-01:0", "DISPATCH_SKIPPER": "fixture"}}

    def record(self, **changes):
        return dict({"mode": "vendor", "session": "first", "outcome": "failed", "end_reason": "agy turn timed out",
                     "repo": "/scratch/shop", "branch": "claude/laptop/build", "origin_slug": "example/shop",
                     "turns": 1, "exit": 1, "ended": 20, "tip": "a" * 40,
                     "model": "gemini-4-argon-high", "effort": "high"}, **changes)

    def op(self, e, rec):
        with patch.object(self.q, "free_fields", return_value={"running_on": None, "freed_at": 20}):
            return self.q.vendor_end_op("shop/build", e, rec, "/unused", "laptop", "fleet:shop/build")

    def test_a_pinned_entrys_retry_keeps_its_pin_through_the_real_free(self):
        # node-builder-fixes' fault 4 (a pinned vendor build's retry lost its host, pin and needs): the retry is the
        # entry itself, freed by the real free_fields, which judges no typed or login pin
        for pin in ({"pin_kind": "typed", "pin_why": "live system"}, {"pin_kind": "login", "pin_why": "builder login"}):
            with self.subTest(pin=pin):
                e = dict(self.entry(), host="buildbox", running_on="buildbox", claimed_by="buildbox", **pin)
                entries = {"shop/build": e}
                op = self.q.vendor_end_op("shop/build", e, self.record(), "/unused", "buildbox", "fleet:shop/build")
                self.assertEqual(self.q.apply_op(entries, op), (True, "set"))
                self.assertEqual((e["state"], e["vendor_retries"]), ("queued", 1))
                for k in ("host", "pin_kind", "pin_why"):
                    self.assertEqual(e[k], dict(pin, host="buildbox")[k])
                self.assertEqual(e["needs"], ["agy", "mac"])
                self.assertEqual(self.q.eligibility(e, "laptop"), "pinned to buildbox")

    def test_timeout_requeues_once_with_the_same_arm_and_context(self):
        e = self.entry(); entries = {"shop/build": e}
        op = self.op(e, self.record())
        self.assertEqual(self.q.apply_op(entries, op), (True, "set"))
        self.assertEqual((e["state"], e["vendor_retries"], e["outcome"], e["end_why"]),
                         ("queued", 1, "failed", "agy turn timed out"))
        self.assertIsInstance(e["vendor_retry_at"], int)   # helm's stuck judge reads a retry as no refusal by it
        for k in ("priority", "needs", "env"):
            self.assertEqual(e[k], self.entry()[k])
        self.assertIn("agy", e["args"])
        self.assertIn("gemini-4-argon-high", e["args"])
        self.assertEqual(e["model_why"], "vendor retry: one retry on the failed vendor's model")
        self.assertEqual(e["args"][e["args"].index("--model-why") + 1], e["model_why"])
        self.assertEqual(e["args"][e["args"].index("--note") + 1], "original note")
        self.assertEqual(e["vendor_retry_why"], "agy turn timed out")
        self.assertTrue(e["vendor_started"])
        self.assertEqual(self.q.apply_op(entries, op), (False, "moved"))
        e.update(state="running", session="second", running_on="laptop")
        op2 = self.op(e, self.record(session="second"))
        self.assertEqual(self.q.apply_op(entries, op2), (True, "set"))
        self.assertEqual((e["state"], e["vendor_retries"]), ("ended", 1))
        self.assertIn("already spent", e["vendor_next"])

    def test_draw_override_claude_leaves_the_retry_to_the_redraw(self):
        # the brief's one exception: with wharf-runs/draw-override `claude`, the retry is no vendor-started entry, so
        # the sweep's redraw_op may take it as the draw's Opus fallback; without it the draw stands
        from types import SimpleNamespace
        for override, started in ((True, False), (False, True)):
            e = self.entry()
            with patch.object(self.q, "coin_mod", return_value=SimpleNamespace(claude_override=lambda o=override: o)):
                op = self.op(e, self.record())
            self.assertEqual(op["fields"]["vendor_started"], started, override)
        e = self.entry()
        with patch.object(self.q, "coin_mod", side_effect=RuntimeError("no coin")):
            self.assertTrue(self.op(e, self.record())["fields"]["vendor_started"])

    def test_a_new_step_that_ran_no_turn_writes_a_never_started_row_that_ends_the_walk(self):
        # coin-fixes-2's build review: a --next's vendor run that ended before its first turn wrote no row, so a plain
        # re-dispatch walked back to the step before's started row and kept its arm for the new step
        f = self.runner.end_row_started
        self.assertEqual([f(1, "new"), f(2, "kept:s-a"), f(0, "new"), f(0, "kept:s-a"), f(0, ""), f(0, None)],
                         ["1", "1", "0", None, None, None])
        bc = self.runner.v.buildercoin
        prior = {"ts": "2026-11-20T10:00:00Z", "repo": "shop", "primary": "/scratch/shop", "branch": "claude/laptop/build",
                 "session": "s-a", "arm": "sonnet-high", "coin": 1, "until": "2099-01-01", "forced": False,
                 "never_started": False}
        new = dict(prior, ts="2026-11-20T11:00:00Z", session="s-b", arm="gpt-big", coin=3, never_started=True, step="new")
        with patch.object(bc.os.path, "realpath", side_effect=lambda p: p):
            self.assertEqual(bc.step_of([prior], "/scratch/shop", "claude/laptop/build")["session"], "s-a")
            self.assertIsNone(bc.step_of([prior, new], "/scratch/shop", "claude/laptop/build"))

    def test_a_long_failure_is_one_capped_line_in_the_queue(self):
        e = self.entry()
        op = self.op(e, self.record(end_reason="build-review round: Traceback\n" + "x" * 900))
        for k in ("end_why", "vendor_retry_why"):
            self.assertLessEqual(len(op["fields"][k]), 200)
            self.assertNotIn("\n", op["fields"][k])

    def test_snapshot_survives_the_queue_cards_reason_cap(self):
        saved = dict(ref='refs/wip/claude/laptop/build',sha='c'*40,files=7,added=23,deleted=4,pushed=True)
        op = self.op(self.entry(),self.record(end_reason='x'*1200,snapshot=saved))
        self.assertEqual(op['fields']['vendor_snapshot'],saved)
        for key in ('end_why','vendor_retry_why'):
            why = op['fields'][key]
            self.assertLessEqual(len(why),200)
            self.assertIn(saved['ref']+' at '+saved['sha'][:12],why)
            self.assertIn('7 files, +23/-4 lines',why)

    def test_automatic_retry_waits_for_snapshot_publication(self):
        for ledger in (False, True):
            with self.subTest(ledger=ledger):
                e = self.entry()
                if ledger:
                    e.update(job_id='fixture-job',step=1,lease_n=1)
                saved = dict(ref='refs/wip/claude/laptop/build',sha='c'*40,files=1,added=1,deleted=0,pushed=False)
                rec = self.record(snapshot=saved)
                op = self.op(e,rec)
                self.assertEqual(self.q.apply_op({'shop/build':e},op),(True,'set'))
                self.assertEqual(e['state'],'waiting')
                self.assertEqual(e['running_on'],'laptop')
                self.assertNotIn('vendor_retries',e)
                for host in ('laptop','buildbox'):
                    self.assertEqual(self.q.claimable(e,host),'it is waiting')
                saved['pushed'] = True
                ready = self.op(e,rec)
                self.assertEqual(ready['fields']['state'],'queued')
                changed,result = self.q.apply_op({'shop/build':e},ready)
                self.assertTrue(changed,result)
                self.assertEqual(e['state'],'queued')
                self.assertEqual(e['vendor_retries'],1)

    def test_deferred_automatic_retry_cannot_replay_an_unpaid_receipt(self):
        # A queued op an older launcher already wrote must meet the gate in the CAS too.
        for ledger in (False, True):
            with self.subTest(ledger=ledger):
                e = self.entry()
                if ledger:
                    e.update(job_id='fixture-job',step=1,lease_n=1)
                saved = dict(ref='refs/wip/claude/laptop/build',sha='c'*40,pushed=True)
                op = self.op(e,self.record(snapshot=saved))
                op['fields']['vendor_snapshot']['pushed'] = False
                original = copy.deepcopy(e)
                self.assertEqual(self.q.apply_op({'shop/build':e},json.loads(json.dumps(op))),
                                 (False,'vendor snapshot publication is owed'))
                self.assertEqual(e,original)
                path = T/(self._testMethodName+str(ledger)+'.json')
                path.write_text(json.dumps(op))
                store = SimpleNamespace(ob_files=lambda: [path],
                    do=lambda ops,*args,**kwargs: [self.q.apply_op({'shop/build':e},o)[1] for o in ops])
                self.q.flush(store,replay=True)
                self.assertEqual(e,original,'a real outbox replay cannot free this retry either')

    def test_a_failed_final_snapshot_also_holds_an_automatic_retry(self):
        op = self.op(self.entry(),self.record(checkpoint_error='conflict markers in new file'))
        self.assertEqual(op['fields']['state'],'waiting')

    def test_automatic_retry_waits_for_completion_publication(self):
        for ledger in (False, True):
            with self.subTest(ledger=ledger):
                e = self.entry()
                if ledger:
                    e.update(job_id='fixture-job',step=1,lease_n=1)
                completion = dict(snapshot='c'*40,head='d'*40,consumed=False)
                rec = self.record(snapshot_completion=completion)
                op = self.op(e,rec)
                self.assertEqual(self.q.apply_op({'shop/build':e},op),(True,'set'))
                self.assertEqual(e['state'],'waiting')
                self.assertEqual(e['running_on'],'laptop')
                self.assertNotIn('vendor_retries',e)
                completion['consumed'] = True
                ready = self.op(e,rec)
                stale = copy.deepcopy(ready)
                stale['fields']['vendor_snapshot_completion']['consumed'] = False
                before = copy.deepcopy(e)
                self.assertEqual(self.q.apply_op({'shop/build':e},stale),
                                 (False,'vendor snapshot retirement publication is owed'))
                self.assertEqual(e,before)
                path = T/(self._testMethodName+str(ledger)+'.json')
                path.write_text(json.dumps(stale))
                store = SimpleNamespace(ob_files=lambda: [path],
                    do=lambda ops,*args,**kwargs: [self.q.apply_op({'shop/build':e},o)[1] for o in ops])
                self.q.flush(store,replay=True)
                self.assertEqual(e,before,'deferred retirement receipts cannot release the retry either')
                changed,result = self.q.apply_op({'shop/build':e},ready)
                self.assertTrue(changed,result)
                self.assertEqual(e['state'],'queued')
                self.assertEqual(e['vendor_retries'],1)

    def test_the_default_next_move_follows_the_outcome(self):
        self.assertIn("resolve the hold", self.q.vendor_default_next({"outcome": "held"}))
        self.assertIn("remaining findings", self.q.vendor_default_next({"outcome": "cap"}))
        fix = {"outcome": "cap", "cap_park": {"road": "fix-round", "line": "WAITING — the next step waits",
                                               "session": "first", "ended": 15, "at": 19}}
        # a fix-round receipt the settle cannot use (no recorded next) keeps the cap's own move (the landing review)
        self.assertIn("remaining findings", self.q.vendor_default_next(fix, {}))
        e = {"session": "first", "next": {"id": "n", "by": "first", "put_at": 17}}
        self.assertEqual(self.q.vendor_default_next(fix, e), "WAITING — the next step waits")
        e["next"]["put_at"] = 14
        self.assertIn("remaining findings", self.q.vendor_default_next(fix, e))
        self.assertIn("retry not confirmed", self.q.vendor_default_next({"outcome": "failed", "retry_vendor": True}))
        self.assertNotIn("retry", self.q.vendor_default_next({"outcome": "failed", "retry_vendor": False}))

    def test_a_maximum_length_note_remains_claimable_after_retry(self):
        e = dict(self.entry(), state="queued", session="")
        note = "n" * 4000
        e["args"][e["args"].index("--note") + 1] = note
        repo = T / self._testMethodName
        (repo / ".git").mkdir(parents=True)
        with patch.object(self.q, "host_name", return_value="laptop"), \
                patch.object(self.q, "repo_path", return_value=repo), \
                patch.object(self.q, "eligibility", return_value=None), \
                patch.object(self.q, "floor_refusal", return_value=None), \
                patch.object(self.q, "rc_mod", return_value=SimpleNamespace(builder_refusal=lambda: None)), \
                patch.object(self.q, "only_refusal", return_value=None), \
                patch.object(self.q, "start_floor_hold", return_value=None):
            self.assertIsNone(self.q.bad_args(e))
            self.assertIsNone(self.q.claimable(e, "laptop", t=10000))
            self.assertEqual(self.q.apply_op({"shop/build": e}, self.op(e, self.record())), (True, "set"))
            self.assertEqual(e["args"][e["args"].index("--note") + 1], note)
            self.assertEqual(e["vendor_retry_why"], "agy turn timed out")
            self.assertIsNone(self.q.bad_args(e))
            self.assertIsNone(self.q.claimable(e, "laptop", t=10000))

    def test_sweep_recovers_claimed_and_waiting_runs_without_a_started_word(self):
        for state in ("claimed", "waiting"):
            with self.subTest(state=state):
                e = dict(self.entry(), state=state, session="")
                rec = self.record(queue="fixture:shop/build", started=12)
                entries = {"shop/build": e}
                results = []
                def apply(ops, message):
                    applied = [self.q.apply_op(entries, op) for op in ops]
                    results.extend(applied)
                    return [result for changed, result in applied]
                store = SimpleNamespace(name="fixture", offline=False, entries=lambda: entries, do=apply)
                ctx = SimpleNamespace(launchctl="fixture")
                with contextlib.ExitStack() as mocks:
                    values = {"host_name": "laptop", "claims_here": True, "kick_hold": None,
                              "rc_mod": SimpleNamespace(builder_refresh=lambda: None), "drain_land": [],
                              "kl": SimpleNamespace(watchdog=lambda *args: None), "records": [rec],
                              "stores": [store], "now": 100, "outbox_ops": [], "claim": [],
                              "free_fields": {"running_on": None, "freed_at": 100}, "redraw_op": None,
                              "eligibility": None, "kicks_dir": T / "no-vendor-kicks",
                              "sample_soon": None, "poll_tend": None}
                    for name, value in values.items():
                        mocks.enter_context(patch.object(self.q, name, return_value=value))
                    self.assertEqual(self.q._sweep(ctx, ctx), 0)
                    self.assertEqual(results, [(True, "set")])
                    self.assertEqual((e["state"], e["vendor_retries"], e["vendor_end_session"]), ("queued", 1, "first"))
                    self.assertEqual(self.q._sweep(ctx, ctx), 0)
                    self.assertEqual(results, [(True, "set")])
                    self.assertEqual(e["vendor_retries"], 1)

    def test_recovery_cannot_end_a_newer_claim_of_the_same_entry(self):
        e = dict(self.entry(), state="waiting", session="")
        op = self.op(e, self.record())
        for field, value in (("id", "new"), ("running_on", "buildbox"), ("claimed_by", "buildbox"),
                             ("claimed_at", 11), ("session", "new-session")):
            with self.subTest(field=field):
                current = dict(e, **{field: value})
                self.assertEqual(self.q.apply_op({"shop/build": current}, op), (False, "moved"))
                self.assertEqual(current["state"], "waiting")

    def sweep_dead_vendor(self, entries, rec, rescued=(), cards=None, *, at=100):
        store = SimpleNamespace(name='fixture', offline=False, entries=lambda: entries,
            do=lambda ops, message: [self.q.apply_op(entries, op)[1] for op in ops])
        ctx = SimpleNamespace(launchctl='fixture')
        values = dict(primary_ff_soon=None, drop_leaks=None, vendor_tend=rescued if hasattr(rescued, 'why') else set(rescued),
            words_tend=None, rotation_tend=None, host_name='laptop', claims_here=True,
            retirement_view={}, reconcile_retired_scopes=None, kick_hold=None,
            rc_mod=SimpleNamespace(builder_refresh=lambda: None,refresh_soon=lambda: None),
            drain_land=[], migrate_local=[], kl=SimpleNamespace(watchdog=lambda *args: None),
            records=[rec], rec_alive=False, stores=[store], now=at, outbox_ops=[], claim=[],
            free_fields={'running_on':None,'freed_at':at}, redraw_op=None, eligibility=None,
            kicks_dir=T/'no-dead-vendor-kicks', sample_soon=None, poll_tend=None,
            close_cards=[], answers_sweep=None, card=None, event=None)
        with contextlib.ExitStack() as mocks:
            for name,value in values.items():
                mocks.enter_context(patch.object(self.q,name,return_value=value))
            if cards is not None:
                mocks.enter_context(patch.object(self.q,'card',side_effect=lambda kind,qid,e,why,*a,**k: cards.append(why)))
            self.assertEqual(self.q.cmd_sweep(ctx,ctx),0)

    def test_sweep_recovers_a_cap_fix_round_without_completion_proof(self):
        for cli in ("codex", "agy"):
            for age in (1, self.q.SWEEP - 1, self.q.SWEEP, self.q.SWEEP + 1):
                with self.subTest(cli=cli, age=age):
                    e = dict(self.entry(), args=["--harness", cli], needs=[cli, "keep"], env={},
                             job_id="cap-job", step=1, lease_n=1, history=[])
                    entries = {"shop/build": e}
                    nxt = dict(id="fix-round", repo=e["repo"], branch=e["branch"], state="queued", session="",
                               by=e["session"], put_at=17, args=[], needs=["keep"], env={}, **{"from": "laptop"})
                    self.assertEqual(self.q.apply_op(entries, dict(op="put", key="shop/build", entry=nxt)),
                                     (True, "next recorded"))
                    rec = self.record(cli=cli, outcome="cap", queue="fixture:shop/build", started=12,
                                      cap_park=dict(road="fix-round", line="the fix round is queued", at=19,
                                                    ended=15, session=e["session"]))
                    self.sweep_dead_vendor(entries, rec, at=rec["ended"] + age)
                    current = entries["shop/build"]
                    self.assertEqual((current["state"], current["id"], current["step"]), ("queued", "fix-round", 2))
                    self.assertEqual(current["args"], [], "the original vendor step must not be retried")
                    self.assertEqual((current["history"][-1]["outcome"], current["history"][-1]["cls"]), ("ended", None))
                    self.assertEqual(self.q.step_counted(current), [])
                    self.assertNotIn("next", current)
                    self.assertNotIn("park", current)
                    self.assertNotIn("vendor_retries", current)

    def test_sweep_still_requires_completion_proof_for_clean_vendor_ends(self):
        for cli in ("codex", "agy"):
            for retry in (False, True):
                for age in (self.q.SWEEP - 1, self.q.SWEEP):
                    with self.subTest(cli=cli, retry=retry, age=age):
                        e = dict(self.entry(), args=["--harness", cli], needs=[cli, "keep"], env={},
                                 job_id="clean-job", step=1, lease_n=1, history=[], vendor_retries=int(retry),
                                 next=dict(id="fix-round", repo="shop", branch="claude/laptop/build", args=[]))
                        entries = {"shop/build": e}
                        # Even a leftover cap receipt cannot make a clean end a proof of completion.
                        rec = self.record(cli=cli, outcome="clean", queue="fixture:shop/build", started=12,
                                          cap_park=dict(road="fix-round", line="an earlier cap's fix round", at=19))
                        self.sweep_dead_vendor(entries, rec, at=rec["ended"] + age)
                        self.assertEqual((e["step"], e["next"]["id"]), (1, "fix-round"))
                        if age < self.q.SWEEP:
                            self.assertEqual((e["state"], e["history"]), ("running", []))
                        else:
                            self.assertEqual(e["state"], "queued")
                            self.assertEqual((e["history"][-1]["cls"], e["history"][-1]["code"]),
                                             ("unknown", "end-unproved"))
                            self.assertEqual(len(self.q.step_counted(e)), 1)

    def test_a_dead_vendor_claim_waits_a_bounded_time_then_dies_naming_rescues_reason(self):
        import vendorcheckpoint as c
        sweeps, _ = self.q.VENDOR_WAIT_BOUND
        for ledger in (False,True):
            with self.subTest(ledger=ledger):
                e = dict(self.entry(),state='running',queued_at=100)
                if ledger:
                    e.update(job_id='fixture-job',step=1,lease_n=1)
                entries = {'shop/build':e}
                rec = self.record(queue='fixture:shop/build',started=12,wt=str(T/'dead-vendor-bound'),
                    snapshot=dict(ref='refs/wip/claude/laptop/build',sha='c'*40,pushed=False))
                rec.pop('ended')
                rescued = c.Rescued()
                rescued.why[(rec['session'],rec['wt'],rec['branch'])] = 'fixture: origin refused the push'
                cards = []
                for n in range(1,sweeps+1):
                    self.sweep_dead_vendor(entries,rec,rescued=rescued,cards=cards)
                    self.assertEqual((e['state'],e['vendor_wait_n']),('waiting',n))
                    self.assertIn('origin refused',e['vendor_wait_why'])
                self.assertEqual(cards,[])
                self.sweep_dead_vendor(entries,rec,rescued=rescued,cards=cards)
                if ledger:
                    self.assertEqual(e['state'],'queued')
                    self.assertIsNone(e.get('vendor_wait_n'),'the next claim waits afresh')
                else:
                    self.assertNotIn('shop/build',entries)
                self.assertEqual(len(cards),1,cards)
                self.assertIn('fixture: origin refused the push',cards[0])

    def test_a_vendor_retry_hold_is_bounded_by_time_and_stamps_its_sweep(self):
        e = self.entry()
        rec = self.record(checkpoint_error='fixture: push refused')
        with patch.object(self.q,'now',return_value=5000):
            op = self.op(e,rec)
        self.assertEqual(op['fields']['state'],'waiting')
        self.assertEqual(op['fields']['seen_at'],5000,'a held claim is seen, never a quiet one')
        self.assertEqual((op['fields']['vendor_wait_n'],op['fields']['vendor_wait_since']),(1,5000))
        cards = []
        e.update(vendor_wait_n=1,vendor_wait_since=5000-self.q.VENDOR_WAIT_BOUND[1])
        with patch.object(self.q,'now',return_value=5000), \
                patch.object(self.q,'card',side_effect=lambda kind,qid,e,why,*a,**k: cards.append(why)):
            op = self.op(e,rec)
        self.assertEqual(op['op'],'remove')
        self.assertIn('unconfirmed',op['why'])
        self.assertIn('fixture: push refused',cards[0])

    def test_dead_vendor_claim_waits_for_this_sweeps_publication_confirmation(self):
        for ledger in (False,True):
            for state in ('running','claimed','waiting','queued'):
                for previous_push in (False,True):
                    with self.subTest(ledger=ledger,state=state,previous_push=previous_push):
                        e = dict(self.entry(),state=state,queued_at=100)
                        if ledger:
                            e.update(job_id='fixture-job',step=1,lease_n=1)
                        entries = {'shop/build':e}
                        rec = self.record(queue='fixture:shop/build',started=12,wt=str(T/'dead-vendor'),
                            snapshot=dict(ref='refs/wip/claude/laptop/build',sha='c'*40,pushed=previous_push))
                        rec.pop('ended')
                        claim = {k:e[k] for k in ('running_on','claimed_by','claimed_at','job','session')}
                        self.sweep_dead_vendor(entries,rec)
                        self.assertIn('shop/build',entries,'a skipped or failed rescue must retain the claim')
                        self.assertEqual(e['state'],'waiting')
                        self.assertEqual({k:e[k] for k in claim},claim)
                        self.assertFalse(e.get('history'),'holding publication spends no ledger attempt')
                        for host in ('laptop','buildbox'):
                            self.assertEqual(self.q.claimable(e,host),'it is waiting')
                        key = (rec['session'],rec['wt'],rec['branch'])
                        self.sweep_dead_vendor(entries,rec,rescued={key})
                        if ledger:
                            self.assertEqual(e['state'],'queued')
                            self.assertFalse(e.get('running_on'))
                            self.assertEqual(len(e['history']),1)
                        else:
                            self.assertNotIn('shop/build',entries)

    def test_held_and_cap_end_without_retry_and_stops_are_unchanged(self):
        for outcome in ("held", "cap"):
            op = self.op(self.entry(), self.record(outcome=outcome))
            self.assertEqual(op["fields"]["state"], "ended")
            self.assertNotIn("vendor_retries", op["fields"])
        for changes in ({"stopped": True}, {"ending": "stopped by queue"}, {"exit": 4},
                        {"end_reason": "launcher stopped by signal 15"}, {"outcome": "clean"}):
            self.assertIsNone(self.op(self.entry(), self.record(**changes)))
        self.assertEqual(self.op(self.entry(), self.record(turns=0))["fields"]["state"], "ended")

    def test_a_limit_end_requeues_its_draw_with_the_work_kept_and_spends_no_retry(self):
        # account-drain S5 (R16): a vendor build stopped on a usage limit goes back to the queue as a Claude build does:
        # its entry, args and draw kept, no failure retry spent, no person asked; this host skips it the hour
        # (another login or host takes it), a ledger job waits its hour instead (no step of its budget spent)
        saved = dict(ref='refs/wip/claude/laptop/build', sha='c' * 40, files=2, added=5, deleted=1, pushed=True)
        rec = self.record(outcome='limit', end_reason='usage limit: You\'ve hit your usage limit', snapshot=saved)
        e = self.entry(); entries = {'shop/build': e}
        op = self.op(e, rec)
        self.assertEqual(self.q.apply_op(entries, op), (True, 'set'))
        self.assertEqual((e['state'], e['requeued_from'], e['vendor_next']), ('queued', 'laptop', self.q.VENDOR_NEXT['limit']))
        self.assertNotIn('vendor_retries', e)
        self.assertEqual(sorted(e['refused_by']), ['laptop'])
        self.assertIsInstance(e['vendor_limit_at'], int)
        for k in ('args', 'env', 'priority', 'needs'):
            self.assertEqual(e[k], self.entry()[k], k)
        now = int(time.time())
        self.assertEqual((self.q.refusal_active(e, 'laptop', now), self.q.refusal_active(e, 'buildbox', now)), (True, False),
                         'this host skips it the hour; any other host takes it at once')
        self.assertEqual(e['vendor_snapshot'], saved)
        led = dict(self.entry(), job_id='fixture-job', step=1, lease_n=1, vendor_wait_n=3, vendor_wait_since=5)
        entries = {'shop/build': led}
        with patch.object(self.q, "free_fields", return_value={"running_on": None, "freed_at": 20, "host": "laptop",
                                                                 "pinned_why": "held here: its worktree holds work"}):
            op = self.q.vendor_end_op("shop/build", led, dict(rec, ended=int(time.time())), "/unused", "laptop",
                                      "fleet:shop/build")
        changed, why = self.q.apply_op(entries, op)
        self.assertTrue(changed, why)
        self.assertEqual(led['state'], 'queued')
        self.assertNotIn('not_before', led, 'no fleet-wide wait: a ledger job skips this host alone')
        self.assertEqual((self.q.refusal_active(led, 'laptop', now), self.q.refusal_active(led, 'buildbox', now)), (True, False))
        self.assertEqual((led['vendor_next'], led['requeued_from'], led['host'], led['pinned_why']),
                         (self.q.VENDOR_NEXT['limit'], 'laptop', 'laptop', 'held here: its worktree holds work'),
                         "the settle's fields ride on: the words, and a held-here pin (work only here) the free kept")
        self.assertNotIn('vendor_wait_n', led, 'the next claim\'s snapshot wait starts afresh')
        # the narrow round's review: a pin for the worktree's uncommitted work stays under a published snapshot too (an
        # unpin left the edits behind as this host's dirt, and hid commits origin lacks behind the dirty verdict)
        dirty = 'uncommitted work in its worktree here'
        for carried in ({}, {'host': 'laptop', 'pinned_why': dirty}):
            with self.subTest(carried=carried):
                ent = dict(self.entry(), **carried)
                with patch.object(self.q, "free_fields", return_value={"running_on": None, "freed_at": 20, "host": "laptop",
                                                                         "prefer": "", "pinned_why": dirty}):
                    op = self.q.vendor_end_op("shop/build", ent, rec, "/unused", "laptop", "fleet:shop/build")
                es = {'shop/build': ent}
                self.assertEqual(self.q.apply_op(es, op), (True, 'set'))
                self.assertEqual((ent.get('host'), ent.get('pinned_why')), ('laptop', dirty),
                                 'the pin stays: the work is this host\'s until it runs here again')
                self.assertTrue(self.q.refusal_active(ent, 'laptop', now))
        self.assertEqual(led['vendor_snapshot'], saved)
        self.assertNotIn('vendor_retries', led)
        self.assertEqual([a.get('cls') for a in self.q.step_counted(led)], [], 'no step of its budget spent')

    def test_a_limit_end_waits_for_its_snapshot_first(self):
        saved = dict(ref='refs/wip/claude/laptop/build', sha='c' * 40, files=1, added=1, deleted=0, pushed=False)
        e = self.entry()
        op = self.op(e, self.record(outcome='limit', end_reason='usage limit: quota', snapshot=saved))
        self.assertEqual(self.q.apply_op({'shop/build': e}, op), (True, 'set'))
        self.assertEqual(e['state'], 'waiting', 'no host claims it before origin holds its work')
        saved['pushed'] = True
        op = self.op(e, self.record(outcome='limit', end_reason='usage limit: quota', snapshot=saved))
        self.assertTrue(self.q.apply_op({'shop/build': e}, op)[0])
        self.assertEqual((e['state'], e.get('vendor_retries')), ('queued', None))

    def test_a_pending_end_requeues_twice_as_a_timed_wait_with_work_and_built_kept_then_parks(self):
        saved = dict(ref='refs/wip/claude/laptop/build', sha='c' * 40, files=2, added=5, deleted=1, pushed=False)
        why = 'PENDING CI — command refused: gh pr checks (exit 1, server error)'
        e = self.entry()
        # An unpublished snapshot holds the claim first, as limit and failure retries do.
        op = self.op(e, self.record(outcome='pending', end_reason=why, snapshot=saved, built=True, ended=100))
        self.assertEqual(self.q.apply_op({'shop/build': e}, op), (True, 'set'))
        self.assertEqual(e['state'], 'waiting')
        saved['pushed'] = True
        # First pending end: requeued ~30 min out, work and built flag kept, no failure retry or host skip.
        op = self.op(e, self.record(outcome='pending', end_reason=why, snapshot=saved, built=True, ended=100))
        self.assertEqual(self.q.apply_op({'shop/build': e}, op), (True, 'set'))
        self.assertEqual((e['state'], e['not_before'], e['vendor_pending_retries'], e['vendor_pending_built']),
                         ('queued', 100 + self.q.VENDOR_PENDING_WAIT, 1, True))
        self.assertEqual(self.q.VENDOR_PENDING_WAIT, 1800)
        self.assertIn('re-queued to check CI again in 30 min (1/2)', e['vendor_next'])
        self.assertNotIn('vendor_retries', e)
        self.assertNotIn('refused_by', e)
        self.assertEqual(e['vendor_snapshot'], saved)
        for k in ('args', 'env', 'priority', 'needs'):
            self.assertEqual(e[k], self.entry()[k], k)
        # Claims before not_before are refused both by claimable and CAS apply_op; at not_before they succeed.
        with patch.object(self.q, 'eligibility', return_value=None):
            self.assertTrue(self.q.claimable(e, 'buildbox', 1899).startswith('not before its retry time'))
        self.assertEqual(self.q.apply_op({'shop/build': e},
                                         {'op': 'claim', 'key': 'shop/build', 'host': 'buildbox', 'at': 1899}),
                         (False, 'taken'))
        self.assertEqual(self.q.apply_op({'shop/build': e},
                                         {'op': 'claim', 'key': 'shop/build', 'host': 'buildbox', 'at': 1900}),
                         (True, 'claimed'))
        e.update(state='running', session='second', running_on='buildbox')
        # Second pending end (built=False on this check-only resume): sticky vendor_pending_built stays True.
        op = self.op(e, self.record(session='second', outcome='pending', end_reason=why, built=False, ended=2000))
        self.assertEqual(self.q.apply_op({'shop/build': e}, op), (True, 'set'))
        self.assertEqual((e['state'], e['not_before'], e['vendor_pending_retries'], e['vendor_pending_built']),
                         ('queued', 2000 + self.q.VENDOR_PENDING_WAIT, 2, True))
        self.assertIn('(2/2)', e['vendor_next'])
        # Third pending end: parks for a person instead of requeuing a third time.
        e.update(state='running', session='third', running_on='laptop', claimed_by='laptop', claimed_at=3810)
        op = self.op(e, self.record(session='third', outcome='pending', end_reason=why, built=False, ended=4000))
        self.assertEqual(self.q.apply_op({'shop/build': e}, op), (True, 'set'))
        self.assertEqual((e['state'], e['outcome']), ('ended', 'pending'))
        self.assertIn('CI pending waits spent', e['vendor_next'])
        self.pending_ledger(why, 'ci', saved)
        # a local check's spent waits say so in words helm's stalls reads as a person's, never CI's
        local = dict(self.entry(), state='running', session='local-third', running_on='laptop',
                     vendor_pending_retries=2)
        op = self.op(local, self.record(session='local-third', outcome='pending', hold_code='other', built=False,
                                        end_reason='PENDING CHECK — the local check needs another run', ended=4000))
        self.assertEqual(self.q.apply_op({'shop/build': local}, op), (True, 'set'))
        self.assertIn('parked for a person', local['vendor_next'])
        self.assertNotIn('CI', local['vendor_next'])

    def test_a_local_check_pending_park_cards_a_person_without_a_ci_wake(self):
        self.pending_ledger('PENDING CHECK — the local check needs another run', 'other', None)

    def pending_ledger(self, why, code, saved):
        # Ledger entry through the supervisor's ended --vendor-record CLI: 2 timed waits (0 budget), then park + card.
        root = Path(tempfile.mkdtemp(dir=T))
        led = dict(self.entry(), repo=str(root), job_id='pending-job', step=1, lease_n=1, history=[])
        entries = {'shop/build': led}
        cards = []
        store = SimpleNamespace(name='fixture', offline=False, view=lambda: (entries, False),
                                do=lambda batch, message: [self.q.apply_op(entries, x)[1] for x in batch])
        for i, (sid, ended_at, built) in enumerate((('s1', 500, True), ('s2', 2400, False), ('s3', 4300, False)), 1):
            led.update(state='running', session=sid, running_on='laptop', claimed_by='laptop', claimed_at=ended_at - 10,
                       lease_n=i)
            path = root / ('vendor-%d.json' % i)
            path.write_text(json.dumps(self.record(repo=str(root), session=sid, outcome='pending',
                                                   end_reason=why, hold_code=code, built=built,
                                                   ended=ended_at, snapshot=saved)))
            with patch.object(self.q, 'stores', return_value=[]), patch.object(self.q, '_HOST', None), \
                    patch.object(self.q, 'host_name', return_value='laptop'), \
                    patch.object(self.q, 'find', return_value=[(store, 'shop/build', led, False)]), \
                    patch.object(self.q, 'free_fields', return_value={'running_on': None, 'freed_at': ended_at,
                                                                      'host': 'laptop',
                                                                      'pinned_why': 'held here: its worktree holds work'}), \
                    patch.object(self.q, 'park_card', side_effect=lambda *args, **kwargs: cards.append((args, kwargs))), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(self.q.main(['ended', '--repo', str(root), '--branch', led['branch'],
                                              '--session', sid, '--vendor-record', str(path)]), 0)
            written = json.loads(path.read_text())
            if i <= 2:
                self.assertEqual((led['state'], led['not_before'], led['vendor_pending_retries'], led['vendor_pending_built']),
                                 ('queued', ended_at + 1800, i, True))
                self.assertEqual((led['host'], led['pinned_why']), ('laptop', 'held here: its worktree holds work'))
                self.assertEqual([a.get('cls') for a in self.q.step_counted(led)], [], 'timed CI waits spend no budget')
                self.assertEqual(cards, [])
                self.assertIn('re-queued to check %s again in 30 min (%d/2)' % ('CI' if code == 'ci' else 'locally', i),
                              written['vendor_next'])
            else:
                # park-prevention S2: the park after the waits is the table's `ci`, whose wake its sweep proves: no
                # card at its park, one only once the wake stays unproved past holdcode's WAKE_BOUND
                self.assertEqual((led['state'], led['park']['cls'], led['park']['code'], led['park'].get('wake')),
                                 ('parked', 'unfinished', code, 'ci' if code == 'ci' else None))
                self.assertEqual(len(cards), 0 if code == 'ci' else 1)
                self.assertIn('parked on its wake `ci`' if code == 'ci' else 'parked for a person', written['vendor_next'])
                # the card's `dispatch <branch> --person` unparks it: the build stands on the branch, so the next run
                # resumes it (DISPATCH_VENDOR_PENDING_BUILT), on either road's park code
                self.assertTrue(led['park'].get('pending'), led['park'])
                self.assertEqual(self.q.apply_op(entries, {'op': 'unpark', 'key': 'shop/build', 'person': True,
                                                           'cond': {'id': led['id'], 'job_id': led['job_id']}}),
                                 (True, 'queued'))
                self.assertIs(led.get('vendor_pending_built'), True, led)

    def test_delayed_end_cannot_replace_a_newer_entry(self):
        op = self.op(self.entry(), self.record())
        e = dict(self.entry(), id="replacement")
        self.assertEqual(self.q.apply_op({"shop/build": e}, op), (False, "moved"))
        self.assertEqual(e["state"], "running")

    def test_a_drawn_retry_keeps_its_word_without_typed_model_flags(self):
        e = self.entry(); e["args"] = ["--note", "original note"]
        op = self.op(e, self.record())
        self.assertNotIn("--model", op["fields"]["args"])
        self.assertNotIn("--effort", op["fields"]["args"])
        self.assertNotIn("--model-why", op["fields"]["args"])
        self.assertNotIn("env", op["fields"])

    def test_a_sweeps_racing_end_is_confirmed_and_replay_spends_no_retry(self):
        e = self.entry(); rec = self.record()
        path = T / (self._testMethodName + ".json"); path.write_text(json.dumps(rec))
        written = dict(e, **self.op(e, rec)["fields"])
        store = SimpleNamespace(name="fleet", offline=False,
                                do=lambda *args: ["moved"], view=lambda: ({"shop/build": written}, False))
        a = SimpleNamespace(repo=rec["repo"], branch=rec["branch"], session=rec["session"],
                            verb="ended", vendor_record=str(path))
        with patch.object(self.q, "stores", return_value=[]), patch.object(self.q, "host_name", return_value="laptop"), \
                patch.object(self.q, "free_fields", return_value={"running_on": None}), \
                patch.object(self.q, "find", return_value=[(store, "shop/build", e, False)]):
            self.assertEqual(self.q.cmd_branch_word(a, a), 0)
        self.assertIn("re-queued once", json.loads(path.read_text())["vendor_next"])
        with patch.object(self.q, "stores", return_value=[]), patch.object(self.q, "host_name", return_value="laptop"), \
                patch.object(self.q, "find", return_value=[(store, "shop/build", written, False)]), \
                patch.object(self.q, "vendor_end_op") as end:
            self.assertEqual(self.q.cmd_branch_word(a, a), 0)
            end.assert_not_called()
        self.assertEqual(written["vendor_retries"], 1)

    def supervisor_cap_end(self, cli, road, *, outcome="cap", next_step=False, next_at=17):
        root = Path(tempfile.mkdtemp(dir=T))
        e = dict(self.entry(), repo=str(root), args=["--harness", cli], needs=[cli, "keep"], env={},
                 job_id="cap-job", step=1, lease_n=1, history=[])
        key = "shop/build"
        entries = {key: e}
        if next_step:
            nxt = dict(id="fix-round", repo=str(root), branch=e["branch"], state="queued", session="",
                       by=e["session"], put_at=next_at, args=[], needs=["keep"], env={}, priority="high",
                       job_id="cap-job", step=1, lease_n=0, history=[], **{"from": "laptop"})
            self.assertEqual(self.q.apply_op(entries, dict(op="put", key=key, entry=nxt)), (True, "next recorded"))
        rec = self.record(repo=str(root), cli=cli, outcome=outcome,
                          end_reason="its review loop ended cap: 3 rounds, 2 real left")
        if road:
            rec["cap_park"] = dict(road=road, line="cap park: " + road, at=19, ended=15, session=e["session"])
        path = root / "vendor.json"
        path.write_text(json.dumps(rec))
        ops = []

        def apply(batch, message):
            ops.extend(copy.deepcopy(batch))
            return [self.q.apply_op(entries, op)[1] for op in batch]

        store = SimpleNamespace(name="fixture", offline=False, do=apply, view=lambda: (entries, False))
        cards = []
        with patch.object(self.q, "stores", return_value=[]), patch.object(self.q, "_HOST", None), \
                patch.object(self.q, "host_name", return_value="laptop"), \
                patch.object(self.q, "find", return_value=[(store, key, e, False)]), \
                patch.object(self.q, "free_fields", return_value={"prefer": "buildbox", "freed_at": 20}), \
                patch.object(self.q, "park_card", side_effect=lambda *args, **kw: cards.append(args)), \
                contextlib.redirect_stdout(io.StringIO()):
            # dispatch's queue_ended cap path, including the flags that once overwrote the receipt's settle.
            self.assertEqual(self.q.main(["ended", "--repo", str(root), "--branch", e["branch"],
                                          "--session", "first", "--vendor-record", str(path),
                                          "--outcome", "failed", "--cls", "unfinished", "--code", "cap", "--park"]), 0)
        return entries[key], ops[-1], json.loads(path.read_text()), cards

    def test_supervisor_cap_fix_round_takes_its_recorded_next(self):
        for cli in ("codex", "agy"):
            with self.subTest(cli=cli):
                entry, op, rec, cards = self.supervisor_cap_end(cli, "fix-round", next_step=True)
                self.assertEqual((op["outcome"], op["cls"]), ("ended", None))
                self.assertEqual((entry["state"], entry["id"], entry["step"]), ("queued", "fix-round", 2))
                self.assertEqual((entry["history"][-1]["outcome"], entry["history"][-1]["cls"]), ("ended", None))
                self.assertEqual(entry["prefer"], "buildbox")
                self.assertNotIn("next", entry)
                self.assertNotIn("park", entry)
                self.assertEqual(cards, [])
                self.assertEqual(rec["vendor_next"], rec["cap_park"]["line"])

    def test_supervisor_cap_ask_parks_for_its_answer(self):
        for cli in ("codex", "agy"):
            with self.subTest(cli=cli):
                entry, op, rec, cards = self.supervisor_cap_end(cli, "ask")
                self.assertEqual((op["outcome"], op["park"]["wake"]), ("cap", "answer"))
                self.assertEqual((entry["state"], entry["park"]["wake"], entry["outcome"]), ("parked", "answer", "cap"))
                # only a Claude run acts on the Cap park answer: the parked entry is on the Claude road (the landing review)
                self.assertNotIn("--harness", entry.get("args") or [])
                self.assertFalse(self.q.vendor_road(entry))
                self.assertIsNone(entry["history"][-1]["cls"])
                self.assertEqual(rec["vendor_next"], rec["cap_park"]["line"])
                self.assertEqual(len(cards), 1)
                resume = dict(op="resume", key="shop/build", repo=entry["repo"], branch=entry["branch"],
                              copy_id="answer", **{"from": "buildbox"}, at=40)
                self.assertEqual(self.q.apply_op({"shop/build": entry}, resume), (True, "queued"))

    def test_supervisor_cap_keeps_a_next_put_before_the_loop_capped(self):
        for cli in ("codex", "agy"):
            with self.subTest(cli=cli):
                entry, op, rec, cards = self.supervisor_cap_end(cli, "fix-round", next_step=True, next_at=14)
                self.assertEqual((op["outcome"], entry["state"], entry["step"]), ("failed", "parked", 1))
                self.assertEqual(entry["next"]["put_at"], 14)
                self.assertIsNone(entry["park"].get("wake"))
                self.assertIn("its recorded next is not park's fix round", entry["park"]["reason"])
                self.assertNotEqual(rec["vendor_next"], rec["cap_park"]["line"])
                self.assertEqual(len(cards), 1)

    def test_supervisor_without_a_usable_cap_park_keeps_its_person_hold(self):
        for cli in ("codex", "agy"):
            for outcome, road in (("cap", None), ("cap", "fix-round"), ("cap", "unknown"), ("held", "ask")):
                with self.subTest(cli=cli, outcome=outcome, road=road):
                    entry, op, rec, cards = self.supervisor_cap_end(cli, road, outcome=outcome)
                    self.assertEqual((op["outcome"], op["cls"]), ("failed", "unfinished"))
                    self.assertEqual((entry["state"], entry["step"]), ("parked", 1))
                    self.assertIsNone(entry["park"].get("wake"))
                    self.assertEqual(len(cards), 1)

    def test_a_clean_retry_and_a_later_put_keep_the_branchs_retry_count(self):
        e = dict(self.entry(), vendor_retries=1)
        entries = {"shop/build": e}
        self.assertEqual(self.q.apply_op(entries, self.op(e, self.record(outcome="clean"))), (True, "set"))
        self.assertEqual(e["state"], "ended")
        new = dict(self.entry(), id="later", state="queued", session="")
        self.assertEqual(self.q.apply_op(entries, {"op": "put", "key": "shop/build", "entry": new}), (True, "queued"))
        self.assertEqual(entries["shop/build"]["vendor_retries"], 1)

    def test_a_retained_vendor_end_allows_a_finish_on_the_same_tip(self):
        from queue_holds import Holds
        for outcome in ("clean", "failed", "held", "cap"):
            for by in ("handed", "typed", "sweep"):
                with self.subTest(outcome=outcome, by=by):
                    e = dict(self.entry(), vendor_retries=1)
                    entries = {"shop/build": e}
                    rec = self.record(outcome=outcome)
                    self.assertEqual(self.q.apply_op(entries, self.op(e, rec)), (True, "set"))
                    h = Holds()
                    h._got = ([e], [], None)
                    self.assertIsNone(h.ended(e["repo"], e["branch"]))
                    finish = {"id": "finish", "kind": "finish", "repo": e["repo"], "branch": e["branch"],
                              "tip": rec["tip"], "finish": {"by": by}}
                    self.assertEqual(self.q.apply_op(entries, {"op": "put", "key": "shop/build", "entry": finish}),
                                     (True, "queued"))

    def test_a_real_finish_tombstone_still_blocks_the_same_tip(self):
        from queue_holds import Holds
        e = dict(self.entry(), kind="finish", state="ended", tip="a" * 40, outcome="clean", ran_on="laptop")
        h = Holds()
        h._got = ([e], [], None)
        self.assertIs(h.ended(e["repo"], e["branch"]), e)
        for by in ("handed", "typed", "sweep"):
            finish = dict(e, id="later", state="queued", finish={"by": by})
            changed, reason = self.q.apply_op({"shop/build": dict(e)}, {"op": "put", "key": "shop/build", "entry": finish})
            self.assertFalse(changed)
            self.assertIn("clean", reason)

    def test_vendor_comment_uses_the_landing_post_road_and_existing_pr_only(self):
        tree = SimpleNamespace(branch="claude/laptop/build", tip="a" * 40)
        for outcome in ("failed", "held", "cap"):
            for next_move in ("re-queued once on the same vendor arm", "automatic retry already spent on this branch"):
                state = self.record(outcome=outcome, log="/scratch/build.log", vendor_next=next_move)
                with patch.object(self.lander, "slug", return_value="example/shop"), \
                        patch.object(self.lander.common, "find_pr", return_value={"number": 12}), \
                        patch.object(self.lander.common, "host_name", return_value="laptop"), \
                        patch.object(self.lander.common, "api", return_value=(201, {})) as api:
                    pr, said = self.lander.comment(tree, state, outcome, "vendor", ["agy turn timed out", "Build-review: round 2"])
                self.assertEqual(pr, 12)
                api.assert_called_once()
                self.assertEqual(api.call_args.args[:2], ("POST", "/repos/example/shop/issues/12/comments"))
                body = api.call_args.args[2]["body"]
                for text in (outcome, "agy turn timed out", "Build-review: round 2", tree.tip, "laptop", "/scratch/build.log", next_move):
                    self.assertIn(text, body)
        with patch.object(self.lander, "slug", return_value="example/shop"), \
                patch.object(self.lander.common, "find_pr", return_value=None), patch.object(self.lander.common, "api") as api:
            self.assertIn("no open pull request", self.lander.comment(tree, state, "failed", "vendor", [])[1])
            api.assert_not_called()

    def test_report_silences_stops_and_a_before_turn_wait(self):
        record = T / (self._testMethodName + ".json")
        for changes in ({"stopped": True}, {"ending": "queue stop"}, {"exit": 4}, {"outcome": "clean"},
                        {"outcome": "pending",
                         "vendor_next": "re-queued to check CI again in 30 min (1/2), its work kept"}):
            record.write_text(json.dumps(self.record(**changes)))
            with patch.object(self.runner, "report_fence") as fence, contextlib.redirect_stdout(io.StringIO()) as out:
                self.runner.report_end("/unused", record, "antigravity")
            self.assertEqual(out.getvalue(), "")
            fence.assert_not_called()

    def test_report_quotes_the_round_and_logs_a_refused_comment_once(self):
        record = T / (self._testMethodName + ".json")
        record.write_text(json.dumps(self.record(log="/scratch/build.log", last_round="Build-review: round 2 found=1 check=red")))
        lander = self.lander
        for api_result in ((201, {}), (403, {})):
            state = json.loads(record.read_text()); state.pop("end_reported", None); record.write_text(json.dumps(state))
            with patch.object(self.runner, "report_fence"), \
                    patch.object(self.runner.common, "load_source") as loader, \
                    patch.object(lander, "Tree", return_value=SimpleNamespace(branch=state["branch"], tip=state["tip"])), \
                    patch.object(lander, "slug", return_value="example/shop"), \
                    patch.object(lander.common, "find_pr", return_value={"number": 12}), \
                    patch.object(lander.common, "api", return_value=api_result) as api, \
                    patch.object(self.runner.subprocess, "run", return_value=SimpleNamespace(stdout="Review round 2\n\nBuild-review: round 2 found=1 check=red\n")), \
                    contextlib.redirect_stdout(io.StringIO()) as out:
                loader.return_value = lander
                self.runner.report_end("/unused", record, "antigravity")
                self.runner.report_end("/unused", record, "antigravity")
            api.assert_called_once()
            self.assertIn("Build-review: round 2 found=1 check=red", api.call_args.args[2]["body"])
            self.assertEqual(len(out.getvalue().splitlines()), 1)
            self.assertIn("commented" if api_result[0] == 201 else "refused (HTTP 403)", out.getvalue())

    def test_a_held_end_the_queue_never_worded_says_its_own_next_move(self):
        # no queue home, or a refused end word: the record has no vendor_next; a held end asked for no retry
        for outcome, retry, want in (("held", False, "resolve the hold"), ("cap", False, "remaining findings"),
                                     ("pending", False, "wait not confirmed"),
                                     ("failed", True, "retry not confirmed")):
            record = T / ("%s-%s.json" % (self._testMethodName, outcome))
            record.write_text(json.dumps(self.record(outcome=outcome, retry_vendor=retry, tip=None)))
            lander = self.lander
            with patch.object(self.runner, "report_fence"), \
                    patch.object(self.runner.common, "load_source") as loader, \
                    patch.object(lander, "slug", return_value="example/shop"), \
                    patch.object(lander.common, "find_pr", return_value={"number": 12}), \
                    patch.object(lander.common, "api", return_value=(201, {})) as api, \
                    contextlib.redirect_stdout(io.StringIO()):
                loader.return_value = lander
                self.runner.report_end("/unused", record, "antigravity")
            body = api.call_args.args[2]["body"]
            self.assertIn(want, body.split("Next move: ")[1])
            self.assertNotIn("`None`", body)
            if outcome != "failed":
                self.assertNotIn("retry not confirmed", body)
        self.assertEqual(self.runner.VENDOR_NEXT, {k: self.q.VENDOR_NEXT[k] for k in ("held", "cap", "pending")})

    def test_a_limit_stop_after_its_build_marks_the_next_run_a_resume(self):
        # account-drain S5's landing review: a stop on a usage limit after the build turn committed (a review or fix turn
        # met it) makes the next run a resume, sticky across a later limit stop whose own run built nothing
        saved = dict(ref='refs/wip/claude/laptop/build', sha='c' * 40, files=2, added=5, deleted=1, pushed=True)
        lim = dict(outcome='limit', end_reason='usage limit: You\'ve hit your usage limit', snapshot=saved)
        for built, carried, want in ((False, None, False), (True, None, True), (False, True, True)):
            with self.subTest(built=built, carried=carried):
                e = self.entry()
                if carried:
                    e['vendor_limit_built'] = True
                es = {'shop/build': e}
                self.assertEqual(self.q.apply_op(es, self.op(e, self.record(built=built, **lim))), (True, 'set'))
                self.assertIs(e['vendor_limit_built'], want)

    def test_the_retry_resumes_only_what_the_failed_run_itself_built(self):
        e = self.entry()
        self.assertFalse(self.op(e, self.record(built=False))["fields"]["vendor_retry_built"])
        self.assertTrue(self.op(self.entry(), self.record(built=True))["fields"]["vendor_retry_built"])

    def test_a_changed_scope_logs_without_reading_a_branch_or_posting(self):
        record = T / (self._testMethodName + ".json")
        record.write_text(json.dumps(self.record()))
        with patch.object(self.runner, "report_fence", side_effect=v.Held("confidential scope")), \
                patch.object(self.runner.common, "load_source") as loader, \
                patch.object(self.runner.subprocess, "run") as git, contextlib.redirect_stdout(io.StringIO()) as out:
            self.runner.report_end("/unused", record, "antigravity")
        git.assert_not_called(); loader.assert_not_called()
        self.assertIn("no comment: confidential scope", out.getvalue())

    def test_report_scope_refuses_confidential_torn_and_origin_marked_runs(self):
        for result, origin in (((None, {"confidential": True}), ""),
                               (("the scope registry does not read", {}), ""),
                               ((None, {}), "confidential:fixture")):
            with patch.object(self.runner.v.buildercoin, "rotation_gate", return_value=result), \
                    patch.object(self.runner.v.common, "vendor_refusal", return_value=None), \
                    patch.object(self.runner.subprocess, "run") as git, self.assertRaises(v.Held):
                self.runner.report_fence(self.record(), "antigravity", origin)
            git.assert_not_called()


# VendorTests' pin of the Linux builder wall to a Mac's answer in every Python child (vendor-linux,
# 2026-11-22). The class runs codex's vendor road through about 50 roads: run-vendor in-process and as a child, a `-c`
# boot, build-review, dispatch's shell and the run-vendor it fires. In-process, VendorTests.setUp patches
# agybuild.builder_wall; a child gets the same patch from this sitecustomize, on PYTHONPATH, the moment its vendorlib
# imports agybuild. A Mac's wall answers None (agy.builder_wall: "a Mac answers None here"), so a Mac's run is
# unchanged and a Linux runner takes the Mac's road; the wall's own Linux cases are LinuxCodexWallTests' and
# LinuxAntigravityTests', which never take this pin. The pin is the test's alone: bin/ has no seam for it.
MAC_WALL_SITE = '''"""test_vendor.py's VendorTests: agybuild.builder_wall answers as on a Mac (None) in this child. Test only."""
import importlib.util
import sys


class MacWall:
    busy = False

    def find_spec(self, name, path=None, target=None):
        if name != "agybuild" or self.busy:
            return None
        self.busy = True   # the real finder's turn: this one stands aside while it looks
        try:
            spec = importlib.util.find_spec(name)
        finally:
            self.busy = False
        if spec is None or spec.loader is None:
            return spec
        run = spec.loader.exec_module

        def exec_module(module):
            run(module)
            module.builder_wall = lambda cli="agy": None

        spec.loader.exec_module = exec_module
        return spec


sys.meta_path.insert(0, MacWall())
'''


class VendorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        (T / "bin").mkdir(exist_ok=True)
        (T / "mac-wall").mkdir(exist_ok=True)
        (T / "mac-wall/sitecustomize.py").write_text(MAC_WALL_SITE)
        cli = T / "bin/codex"
        cli.write_text(STUB); cli.chmod(0o755)
        claude = T / "bin/claude"
        claude.write_text('#!/bin/sh\necho called >> "$CLAUDE_AUDIT"\nexit 91\n'); claude.chmod(0o755)
        screen = T / "bin/screen"
        screen.write_text('#!/bin/sh\nexit 95\n'); screen.chmod(0o755)
        check = T / "bin/check"
        # the merge run's own check (S14: the launcher's, of the staged merge): `--only <suite>` or `--local`, never CI
        check.write_text('#!/bin/sh\ncase "$2" in --only|--local)\n'
                         '  if [ -n "$MERGE_CHECK_CALLS" ]; then echo "$2 $3" >> "$MERGE_CHECK_CALLS"; fi\n'
                         '  if [ -n "$CHECK_RC" ]; then exit "$CHECK_RC"; fi; exit 0;; esac\n'
                         '[ "$2" = --builder ] || exit 98\n'
                         '[ "$CLAUDE_UNATTENDED" = vendor-build ] || exit 97\n'
                         '[ "$REGATTA_UNATTENDED" = vendor-build ] || exit 97\n'
                         '[ "$3" = --out ] || exit 98\n'
                         'if [ -n "$CHECK_CALLS" ]; then echo call >> "$CHECK_CALLS"; fi\n'
                         'if [ -n "$CHECK_ARGS" ]; then printf "%s\\n" "$*" >> "$CHECK_ARGS"; fi\n'
                         'mkdir -p "$4"; printf \'{"road":"%s"}\\n\' "${CHECK_ROAD:-ci}" > "$4/.check-run.json"\n'
                         'if [ -n "$CHECK_SLEEP" ]; then sleep "$CHECK_SLEEP"; fi\n'
                         'if [ -n "$CHECK_MAIN_MOVED" ] && { [ ! -f "$CHECK_MAIN_MOVED" ] || [ -n "$CHECK_MAIN_ALWAYS" ]; }; then\n'
                         '  touch "$CHECK_MAIN_MOVED"\n'
                         '  task_main=$(git -C "$1" commit-tree "refs/heads/main^{tree}" -p refs/heads/main -m "fixture: main moved") || exit 99\n'
                         '  git -C "$1" update-ref refs/heads/main "$task_main" || exit 99\n'
                         '  git -C "$1" push -q origin refs/heads/main || exit 99\n'
                         '  mkdir -p "$4"; printf "%s\\n" "FAILED main moved; use /finish to rebase before CI" > "$4/summary"; exit 1\n'
                         'fi\n'
                         'if [ -n "$CHECK_SUMMARY" ]; then mkdir -p "$4"; printf "$CHECK_SUMMARY" > "$4/summary"; printf "the log tail\\n" > "$4/01-suite.log"; printf "job\\tstep\\tFAIL the first CI log\\n" > "$4/ci-01.log"; printf "job\\tstep\\tFAIL the second CI log\\n" > "$4/ci-02.log"; fi\n'
                         'if [ -n "$CHECK_RC" ]; then exit "$CHECK_RC"; fi\n'
                         'if [ -n "$CHECK_FAIL_ONCE" ] && [ ! -f "$CHECK_FAIL_ONCE" ]; then touch "$CHECK_FAIL_ONCE"; exit 1; fi\n'
                         'if [ -n "$CHECK_FAIL_TWICE" ]; then echo x >> "$CHECK_FAIL_TWICE"; [ "$(wc -l < "$CHECK_FAIL_TWICE")" -gt 2 ] || exit 1; fi\n'
                         'if [ -n "$CHECK_FAIL_BAD" ]; then [ "$(cat "$1/f.py")" = fixed ]; else exit 0; fi\n')
        check.chmod(0o755)
        ps = T / "bin/ps"
        ps.write_text('#!/bin/sh\ncase "$*" in "-o lstart= -p "*) echo "Thu Jan  1 00:00:00 2026";; *) exit 2;; esac\n'); ps.chmod(0o755)
        cfg = Path(os.environ["REGATTA_CONFIG"])
        (cfg / "home").write_text(str(B.parents[2]) + "\n")
        (cfg / "wharf-runs/only").write_text("codex\n")
        (cfg / "wharf-runs/features").write_text("laptop:codex\n")
        (cfg / "wharf-runs/build-review-rounds").write_text("2\n")
        (cfg / "wharf-runs/hosts-sample").write_text("off\n")   # as test_vendor.sh writes it, for a hand run too
        (T / "gitconfig").write_text('[user]\nname = test\nemail = test@example.invalid\n[init]\ndefaultBranch = main\n')
        os.environ.update(PATH=str(T / "bin") + ":" + os.environ["PATH"], GIT_CONFIG_GLOBAL=str(T / "gitconfig"),
                          HARNESS_CODEX=str(cli), VENDOR_CHECK=str(check), CLAUDE_AUDIT=str(T / "claude.calls"),
                          HARNESS_AGY=str(T / "no-agy"), GEMINI_CLI_HOME=str(T / "no-gemini"),
                          DISPATCH_CLAUDE=str(claude),
                          CLAUDE_REPOS_JSON=str(T / "registry.json"), ACCOUNTS_FILE=str(T / "no-accounts"),
                          BUILD_REVIEW_LOG=str(T / "build-review.jsonl"), REVIEW_GATE_LOG=str(T / "review-gate.jsonl"),
                          HEADROOM_SAMPLE="60 0 0", DISPATCH_HOST="laptop")
        vh=importlib.machinery.SourceFileLoader("fixture_vendor_hooks",str(v.common.tool("vendor-hooks"))).load_module()
        home=Path(os.environ["CODEX_HOME"]); home.mkdir(parents=True, exist_ok=True)
        (home / "hooks.json").write_text(json.dumps({"hooks":{"PreToolUse":[{"matcher":"","hooks":[vh.handler("codex")]}]}}))

    def setUp(self):
        self.root = T / (type(self).__name__ + "-" + self._testMethodName)
        self.root.mkdir()
        self.repo = self.root / "repo"
        self.assertEqual(cmd("git", "init", "--bare", self.root / "origin.git").returncode, 0)
        self.assertEqual(cmd("git", "init", "-b", "main", self.repo).returncode, 0)
        def git(*args):
            r=cmd("git", "-C", self.repo, *args)
            self.assertEqual(r.returncode, 0, r.stderr)
            return r.stdout.strip()
        self.git=git
        (self.repo / "AGENTS.md").write_text("# Test repository\n")
        (self.repo / "f.py").write_text("start\n")
        git("add", "."); git("commit", "-qm", "init")
        git("remote", "add", "origin", self.root / "origin.git")
        git("push", "-q", "origin", "main")
        self.wt=self.repo / ".claude/worktrees/build"
        git("worktree", "add", "-b", "claude/laptop/build", self.wt)
        self.brief=self.wt / "docs/handoff/2026-11-04-build.md"
        self.brief.parent.mkdir(parents=True)
        self.brief.write_text("Build it.\n")
        # Historical multi-round cases use the full lane even when they rewrite the brief.
        (self.wt / "docs/full-lane.md").write_text("Fixture intent.\n" * 100)
        self.assertEqual(cmd("git", "-C", self.wt, "add", "docs").returncode,0)
        self.assertEqual(cmd("git", "-C", self.wt, "commit", "-qm", "seed").returncode,0)
        Path(os.environ["CLAUDE_REPOS_JSON"]).write_text(json.dumps({"repos":{},"scopes":{"open":{"repos":["*"]}}}))
        self.record=self.root / "run.json"
        arm=v.buildercoin.arm_of("gpt-big:3:2099-01-01:0")
        self.record.write_text(json.dumps({"session":self._testMethodName, "repo":str(self.repo), "topic":"build", "arm":arm}))
        self.audit=self.root / "audit.jsonl"
        os.environ["AUDIT"]=str(self.audit)
        # Exercise the real park (brief commits and round ref), with no live dispatcher or relay.
        for key, verb in (("BUILD_REVIEW_DISPATCH", "dispatch"), ("BUILD_REVIEW_ASK", "ask")):
            stub = self.root / ("park-" + verb)
            stub.write_text('#!%s\n' % sys.executable +
                            'import json, os, sys\nfrom pathlib import Path\n'
                            'p = Path(__file__).with_suffix(".calls")\n'
                            'with p.open("a") as f: f.write(json.dumps([sys.argv[1:], os.environ.get("DISPATCH_ARM"), '
                            'os.environ.get("CLAUDE_CODE_SESSION_ID")]) + "\\n")\n' +
                            ('assert sys.argv[2:3] == ["--next"] and os.environ.get("DISPATCH_ARM") == "-"\n'
                             'print("the next step waits for a run to end")\n'
                             'sys.exit(int(os.environ.get("PARK_DISPATCH_RC", "0")))\n' if verb == "dispatch" else
                             'assert sys.argv[1] == "relay" and sys.argv[3].startswith("D")\n'
                             'print("RELAYED TO the skipper — " + sys.argv[3])\n'))
            stub.chmod(0o755)
            p = patch.dict(os.environ, {key: str(stub)})
            p.start(); self.addCleanup(p.stop)
        # each case's own review logs (mac-light, 2026-11-22): every case's repo is `repo` on `claude/laptop/build`, so a
        # class-wide log let a neighbour's gate rows, stamped in whole seconds, read as this run's when the two met in
        # one second, and a docs-only hand-over was declined ("lacks its run, review or gate rows"); test_vendor.sh's
        # slices made such neighbours (seen on Linux, 2 to 6 slices)
        for key, name in (("BUILD_REVIEW_LOG", "build-review.jsonl"), ("REVIEW_GATE_LOG", "review-gate.jsonl")):
            self.addCleanup(os.environ.__setitem__, key, os.environ[key])
            os.environ[key] = str(self.root / name)
        # the Mac's wall on any host (MAC_WALL_SITE): never for AntigravityTests, which borrows this setUp and pins its
        # own platform, nor its Linux half, whose cases are the wall's
        if not isinstance(self, AntigravityTests):
            for p in (patch.object(v.agybuild, "builder_wall", lambda cli="agy": None),
                      patch.dict(os.environ, PYTHONPATH=os.pathsep.join(
                          x for x in (str(T / "mac-wall"), os.environ.get("PYTHONPATH")) if x))):
                p.start(); self.addCleanup(p.stop)

    def launch(self, *flags, **env):
        return cmd(sys.executable, B / "run-vendor", self.wt, "--cli", "codex", "--record", self.record,
                   "--brief", self.brief, "--effort", "xhigh", *flags, env=dict(os.environ, **env))

    def cap_answer(self, answer):
        br = v.common.load_source("vendor_cap_answer_fixture", B / "build-review")
        self.brief.write_text("Build it.\n\n## Build fix round 1\n\nFix the remaining finding.\n\n" +
                              br.park_item(1, "build", 1, "no progress") + "  " + answer + "\n")
        self.assertEqual(cmd("git", "-C", self.wt, "commit", "-qam", "owner answer").returncode, 0)

    def test_cap_answer_a_builds_the_fix_round_on_vendor(self):
        self.cap_answer("A")
        r = self.launch("--preflight")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(self.audit.exists(), "preflight starts no turn")
        self.assertNotIn("park-taken", cmd("git", "-C", self.wt, "log", "--all", "--format=%B").stdout)
        r = self.launch(CLEAN_REVIEWS="1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.state()["outcome"], "clean")
        prompt = self.calls()[0]["prompt"]
        self.assertIn("Fix only the findings in the brief's Build fix round section", prompt)
        self.assertIn("Build fix round section above it", prompt)
        self.assertIn("answered A", prompt)
        self.assertNotIn("Build the task in the brief", prompt)
        receipts = cmd("git", "-C", self.wt, "log", "--format=%B", "refs/build-review/claude/laptop/build").stdout
        self.assertIn("park-taken item=D1 pick=fix doc=" + str(self.brief.relative_to(self.wt)) +
                      " session=" + self._testMethodName, receipts)
        self.assertFalse(Path(os.environ["CLAUDE_AUDIT"]).exists())

    def test_cap_other_answers_refuse_vendor_before_any_turn(self):
        for answer in ("B", "C", "", "A - only if changed", "anything"):
            with self.subTest(answer=answer):
                self.cap_answer(answer)
                r = self.launch("--preflight")
                self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
                self.assertIn("a Cap park item stands", r.stderr)
                read = cmd(sys.executable, B / "build-review", "parked", "--vendor", self.wt,
                           env=dict(os.environ, CLAUDE_CODE_SESSION_ID="refused-cap-vendor"))
                self.assertEqual(read.returncode, 2, read.stdout + read.stderr)
                self.assertFalse(self.audit.exists())
                self.assertNotIn("park-taken", cmd("git", "-C", self.wt, "log", "--all", "--format=%B").stdout)

    def test_build_review_fix_clean(self):
        r=self.launch(); self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        state=json.loads(self.record.read_text())
        self.assertEqual((state["outcome"],state["turns"],state["rounds"],state["launcher_commits"]),("clean",2,2,0))
        self.assertTrue(state["last_round"].startswith("Build-review: round 2 "), state)
        self.assertIsInstance(state["pid"],int); self.assertIsNone(state["turn_pid"])
        self.assertEqual(state["conversation"],"builder-thread")
        self.assertEqual(state["cost"]["openai"],{"input_tokens":70,"output_tokens":35})
        self.assertEqual(state["cost"]["anthropic"],{"input_tokens":0,"output_tokens":0})
        calls=[json.loads(l) for l in self.audit.read_text().splitlines()]
        self.assertEqual([x["mode"] for x in calls],["build","review","review","review","resume","review","review"])
        self.assertFalse(Path(os.environ["CLAUDE_AUDIT"]).exists(),"Claude must never start")
        self.assertEqual((self.wt / "f.py").read_text(),"fixed\n")
        rows=[json.loads(l) for l in (Path.home() / "Library/Logs/claude-weekly/builder-rotation.jsonl").read_text().splitlines()]
        row=next(r for r in rows if r["session"]==self._testMethodName and r["primary"]==str(self.repo))
        self.assertEqual((row["agent"],row["conversation"],row["outcome"],row["turns"],row["rounds"]),
                         ("codex","builder-thread","clean",2,2))
        self.assertEqual(row["cost"],state["cost"])
        # the run's own start beside its end: trim's wall once the record has expired (since framework-overhead S1)
        self.assertEqual((row["started"],row["ended"]),(state["started"],state["ended"]))
        self.assertIsInstance(row["started"],int)

    def small_seed(self):
        (self.wt / "docs/full-lane.md").unlink()
        self.brief.write_text("Build it.\n")
        self.assertEqual(cmd("git", "-C", self.wt, "commit", "-qam", "small seed").returncode, 0)

    def test_small_lane_runs_one_reviewer(self):
        self.small_seed()
        r = self.launch(CLEAN_REVIEWS="1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual([x["mode"] for x in self.calls()], ["build", "review"])
        state = json.loads(self.record.read_text())
        self.assertEqual((state["outcome"], state["rounds"]), ("clean", 1))
        self.assertEqual(set(state["review_efforts"]["1"]["turns"]), {"reviewer"})

    def test_docs_lane_runs_no_review_or_round(self):
        self.small_seed()
        r = self.launch(DOCS_BUILD="1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual([x["mode"] for x in self.calls()], ["build"])
        state = json.loads(self.record.read_text())
        self.assertEqual((state["outcome"], state["rounds"]), ("clean", 0))
        gd = cmd("git", "-C", self.wt, "rev-parse", "--absolute-git-dir").stdout.strip()
        self.assertFalse((Path(gd) / "claude/build-review.json").exists())

    def test_small_lane_keeps_one_narrow_round_over_its_fix(self):
        self.small_seed()
        r = self.launch()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual([x["mode"] for x in self.calls()], ["build", "review", "review", "resume", "review"])
        state = json.loads(self.record.read_text())
        self.assertEqual((state["outcome"], state["rounds"]), ("clean", 2))
        self.assertIn("narrow", state)

    def test_docs_check_fix_introducing_code_is_reviewed(self):
        self.small_seed()
        r = self.launch(DOCS_BUILD="1", CHECK_FAIL_BAD="1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual([x["mode"] for x in self.calls()], ["build", "resume", "review"])
        state = json.loads(self.record.read_text())
        self.assertEqual((state["outcome"], state["rounds"]), ("clean", 1))

    def test_docs_check_fixes_before_code_leave_its_review_owed(self):
        # two docs-lane check repairs, then one that adds code: the repairs never count against the small lane's one
        # review round (S6's second landing review: the build ended `cap` with no review)
        self.small_seed()
        r = self.launch(DOCS_BUILD="1", CHECK_FAIL_BAD="1", DOCS_FIRST_FIX=str(self.root / "docs-fix"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual([x["mode"] for x in self.calls()], ["build", "resume", "resume", "review"])
        self.assertEqual(json.loads(self.record.read_text())["outcome"], "clean")

    def test_review_fix_leaving_only_docs_closes_the_record(self):
        self.small_seed()
        r = self.launch(FIX_TO_DOCS="1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        state = json.loads(self.record.read_text())
        self.assertEqual((state["outcome"], state["rounds"]), ("clean", 1))
        self.assertEqual([x["mode"] for x in self.calls()], ["build", "review", "review", "resume"])
        gd = cmd("git", "-C", self.wt, "rev-parse", "--absolute-git-dir").stdout.strip()
        record = json.loads((Path(gd) / "claude/build-review.json").read_text())
        self.assertEqual((record["outcome"], len(record["rounds"])), ("clean", 1))
        self.assertEqual((record["rounds"][0]["found"], record["rounds"][0]["fixed"]), (1, 1))

    def test_red_check_fix_leaving_large_docs_closes_the_record(self):
        r = self.launch(FIX_TO_DOCS="1", CHECK_FAIL_ONCE=str(self.root / "checked"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual((self.state()["outcome"], self.state()["rounds"]), ("clean", 1))
        import vendorhandover as hand
        br = hand.review_tool()
        record = br.load(br.where(self.wt)[0])
        self.assertEqual((record["outcome"], bool(record["ended"])), ("clean", True))
        self.assertEqual([r["check"] for r in record["rounds"]], ["green"])
        self.assertGreaterEqual(len((self.wt / "docs/full-lane.md").read_text().splitlines()), 100)
        self.assertEqual(self.state()["review_mode"], "build")
        gate = cmd(sys.executable, B / "build-review", "gate", self.wt, "--session", self.state()["session"])
        self.assertEqual(gate.returncode, 0, gate.stdout + gate.stderr)
        self.assertEqual([x["mode"] for x in self.calls()], ["build", "review", "review", "review", "resume"])

    def test_small_red_check_repair_leaving_docs_ends_clean_in_one_round(self):
        self.small_seed()
        r = self.launch(CLEAN_REVIEWS="1", FIX_TO_DOCS="1", CHECK_FAIL_ONCE=str(self.root / "checked"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual((self.state()["outcome"], self.state()["rounds"]), ("clean", 1))
        import vendorhandover as hand
        br = hand.review_tool()
        record = br.load(br.where(self.wt)[0])
        self.assertEqual((record["outcome"], bool(record["ended"])), ("clean", True))
        self.assertEqual([(r["check"], r["found"], r["fixed"]) for r in record["rounds"]], [("green", 0, 0)])
        self.assertNotIn("narrow", self.state())
        self.assertEqual([x["mode"] for x in self.calls()], ["build", "review", "resume"])
        lane = json.loads(cmd(sys.executable, B / "build-review", "lane", self.wt).stdout)
        self.assertEqual((lane["name"], lane["round_cap"]), ("docs", 1))
        gate = cmd(sys.executable, B / "build-review", "gate", self.wt, "--session", self.state()["session"])
        self.assertEqual(gate.returncode, 0, gate.stdout + gate.stderr)

    def test_docs_check_repair_preserves_unresolved_review_hold(self):
        import vendorhandover as hand
        br = hand.review_tool()
        # A prior red round left a finding open; the docs-only builder must retain that hold.
        earlier = cmd(sys.executable, B / "build-review", "round", self.wt, "--found", "0", "--fixed", "0",
                      "--left", "1", "--check", "red",
                      env=dict(os.environ, CLAUDE_CODE_SESSION_ID=self.state()["session"]))
        self.assertEqual(earlier.returncode, 0, earlier.stdout + earlier.stderr)
        r = self.launch(DOCS_BUILD="1")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertEqual(self.state()["outcome"], "held")
        record = br.load(br.where(self.wt)[0])
        self.assertEqual((record["outcome"], bool(record["ended"])), ("held", True))
        self.assertEqual([r["check"] for r in record["rounds"]], ["red", "green"])
        self.assertEqual(record["rounds"][-1]["left"], 1)
        gate = cmd(sys.executable, B / "build-review", "gate", self.wt, "--session", self.state()["session"])
        self.assertEqual(gate.returncode, 1, gate.stdout + gate.stderr)

    def calls(self):
        return [json.loads(l) for l in self.audit.read_text().splitlines()]

    def gate_xhigh(self):
        """review-gate's path rule plans both reviewers at xhigh: f.py under the base's `review_xhigh`, as every gated
        path of this repo is (all of wharf-runs/bin is on autofinish_exclude: argon-starved's first review)."""
        (self.repo / ".claude/workflow.json").write_text(json.dumps({"review_xhigh": ["f.py"]}) + "\n")
        self.git("add", ".claude/workflow.json"); self.git("commit", "-qm", "gate f.py"); self.git("push", "-q", "origin", "main")
        plan = json.loads(cmd(sys.executable, v.common.tool("review-gate"), "plan", "--repo", self.repo, "--base", "main",
                              "--json").stdout or "{}")
        self.assertEqual(plan.get("gated"), None, "nothing changed on main itself yet")

    def round_notes(self):
        """Each round's note in this run's build-review record (the durable log's line, written at its end)."""
        log = Path(os.environ["BUILD_REVIEW_LOG"])
        rows = [json.loads(l) for l in log.read_text().splitlines()] if log.exists() else []
        notes = [r.get("note") or "" for d in rows if d.get("session") == self.state().get("session")
                 for r in d.get("rounds") or []]
        self.assertTrue(notes, "the run's build-review record is in the log")
        return notes

    def test_codex_runs_xhigh_as_asked(self):
        # the Codex road is kept as it was: its pre-flight judges the model's listed levels, and the turn sends the effort
        self.gate_xhigh()
        r=self.launch(CLEAN_REVIEWS="1"); self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        self.assertEqual([(c["mode"],c["effort"]) for c in self.calls()],[("build","xhigh"),("review","xhigh"),("review","xhigh")])
        state=self.state()
        self.assertEqual((state["effort"],state["effort_run"]),("xhigh","xhigh"))
        both={"reviewer":{"planned":"xhigh","run":"xhigh"},"code_review":{"planned":"xhigh","run":"xhigh"}}
        self.assertEqual(state["review_efforts"]["1"],{"cli":"codex","model":v.MODEL,"turns":both})
        out=self.record.parent/(self.record.stem+".review-1")
        self.assertEqual((out/"efforts.txt").read_text(),"reviewer: xhigh planned, xhigh run\ncode_review: xhigh planned, xhigh run\n")
        self.assertFalse(any("efforts:" in n for n in self.round_notes()),"no note where nothing ran below its plan")

    def state(self):
        return json.loads(self.record.read_text())

    def test_a_review_is_a_plain_exec_and_its_trailer_passes(self):
        # never `codex exec review`, whose own shape the stub gives as the real CLI does; and the reviewer template's
        # trailer after the word is a clean report
        r=self.launch(CLEAN_REVIEWS="1",CLEAN_TEXT="NO_FINDINGS\n\nChecked: 7 files read")
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        self.assertEqual(self.state()["outcome"],"clean",r.stdout+r.stderr)

    def test_a_red_check_hands_the_fix_turn_its_failure(self):
        r=self.launch(CLEAN_REVIEWS="1",CHECK_RC="1",CHECK_SUMMARY="10:00 rc=1 3s bash t.sh\\nDONE 0/1\\n")
        self.assertEqual(self.state()["outcome"],"cap",r.stdout+r.stderr)
        fix=[c["prompt"] for c in self.calls() if c["mode"]=="resume"][0]
        self.assertIn("rc=1 3s bash t.sh",fix); self.assertIn("the log tail",fix)
        self.assertNotIn("Read the check logs",fix)

    def test_a_red_ci_check_hands_the_fix_turn_its_ci_log(self):
        # check --builder takes the PR's CI (check-ci-every-repo): each red context's line, then its own ci-<n>.log
        r=self.launch(CLEAN_REVIEWS="1",CHECK_RC="1",CHECK_SUMMARY="10:00 rc=1 0s CI check — FAIL a\\n10:00 rc=0 0s CI linux\\n"
                      "10:00 rc=1 0s CI check-linux — FAIL b\\nFAILED 1/3 CI checks passed\\n")
        self.assertEqual(self.state()["outcome"],"cap",r.stdout+r.stderr)
        fix=[c["prompt"] for c in self.calls() if c["mode"]=="resume"][0]
        order=[fix.index(t) for t in ("rc=1 0s CI check — FAIL a","FAIL the first CI log",
                                      "rc=1 0s CI check-linux — FAIL b","FAIL the second CI log","FAILED 1/3 CI checks passed")]
        self.assertEqual(order,sorted(order),fix)
        self.assertNotIn("rc=0 0s CI linux",fix); self.assertNotIn("the log tail",fix)

    def test_a_check_with_no_ci_answer_and_no_room_holds_without_a_fix_turn(self):
        # a 75 from check (CI could not answer, no room for the local line): nothing ran; one wait, then a hold
        calls=self.root / "check.calls"
        r=self.launch(CLEAN_REVIEWS="1",CHECK_RC="75",VENDOR_CHECK_RETRY_S="0",CHECK_CALLS=str(calls),
                      CHECK_SUMMARY="INTERRUPTED 0/0 by no room — CI unavailable (no gh) and this host has no room\\n")
        self.assertNotEqual(r.returncode,0,r.stdout+r.stderr)
        s=self.state(); self.assertEqual(s["outcome"],"held",r.stdout+r.stderr)
        self.assertIn("the check could not run",s["end_reason"]); self.assertFalse(s["retry_claude"])
        self.assertEqual(s.get("hold_code"),"other")   # park-prevention S2: no CI and no room is no sandbox fault, the owner's
        self.assertEqual(calls.read_text().splitlines(),["call","call"])
        self.assertEqual([c["mode"] for c in self.calls()],["build"])

    def test_a_pending_ci_check_ends_the_turn_at_once(self):
        # check --builder's PENDING (CI on the branch's road with no verdict): no retry, no fix turn, no local line;
        # the build ends `pending` so the queue requeues it as a timed wait (builder-ci-only; vendor-pending-retry)
        calls=self.root / "check.calls"
        r=self.launch(CLEAN_REVIEWS="1",CHECK_RC="75",VENDOR_CHECK_RETRY_S="0",CHECK_CALLS=str(calls),
                      CHECK_SUMMARY="PENDING CI — no CI verdict within --ci-wait: no CI verdict on this tree\\n")
        self.assertNotEqual(r.returncode,0,r.stdout+r.stderr)
        s=self.state(); self.assertEqual(s["outcome"],"pending",r.stdout+r.stderr)
        self.assertEqual((s["failure_class"], s["failure_code"], s["retry_vendor"], s["built"]),
                         ("wait", "vendor-ci-pending", False, True))
        self.assertIn("PENDING CI — no CI verdict within --ci-wait",s["end_reason"]); self.assertFalse(s["retry_claude"])
        self.assertEqual(s.get("hold_code"),"ci")   # park-prevention S2: CheckPending's code, a wake a sweep proves
        self.assertEqual(calls.read_text().splitlines(),["call"])
        self.assertEqual([c["mode"] for c in self.calls()],["build"])

    def test_the_check_ci_wait_stays_inside_the_cap(self):
        # builder-check-timeout (logbook #1388): the check's --ci-wait is what is left of the build's cap less its
        # margin, at most check's 120 min, so CI's silence ends the check PENDING inside the cap
        args=self.root / "check.args"
        r=self.launch(CLEAN_REVIEWS="1",CHECK_ARGS=str(args))
        self.assertEqual(self.state()["outcome"],"clean",r.stdout+r.stderr)
        words=args.read_text().splitlines()[0].split()
        self.assertIn("--ci-wait",words)
        self.assertTrue(0 < int(words[words.index("--ci-wait")+1]) <= 120, words)

    def test_a_cap_the_check_meets_ends_the_build_pending(self):
        # builder-check-timeout (logbook #1388): a check the cap still cuts ends the build `pending`, its work kept for
        # the queue's later look at CI, never `failed` (a reviewed build was discarded so on a loaded host)
        # (the cap is the whole build's, not the check's alone: 60 s leaves a loaded runner room to reach the check)
        args=self.root / "check.args"
        r=self.launch("--timeout","60",CLEAN_REVIEWS="1",CHECK_ARGS=str(args),CHECK_SLEEP="240")
        s=self.state(); self.assertEqual(s["outcome"],"pending",r.stdout+r.stderr)
        self.assertEqual((s["failure_class"], s["failure_code"], s["built"]), ("wait", "vendor-ci-pending", True))
        self.assertIn("the build's time cap ended inside its check",s["end_reason"]); self.assertFalse(s["retry_claude"])
        self.assertEqual(s.get("hold_code"), "ci")   # its park's wake reads the tip's CI
        self.assertIn("--ci-wait 0",args.read_text())   # 60 s of cap less the 300 s margin: no CI window at all
        self.assertEqual([c["mode"] for c in self.calls()],["build"])

    def test_a_cap_during_a_local_check_records_a_person_hold(self):
        r = self.launch("--timeout", "60", CLEAN_REVIEWS="1", CHECK_SLEEP="240", CHECK_ROAD="local")
        s = self.state()
        self.assertEqual((s["outcome"], s["hold_code"], s["built"]), ("pending", "other", True), r.stdout + r.stderr)
        self.assertIn("PENDING CHECK", s["end_reason"])
        self.assertIn("the local check needs another run", s["end_reason"])
        self.assertNotIn("CI", s["end_reason"])
        self.assertEqual([c["mode"] for c in self.calls()], ["build"])

    def test_a_check_cap_requires_evidence_of_the_ci_road(self):
        launcher = v.common.load_source("cap_road_rv", B / "run-vendor")
        self.assertEqual(launcher.check_cap_pending().code, "other")
        out = self.root / "check-road"
        out.mkdir()
        meta = out / ".check-run.json"
        self.assertEqual(launcher.check_cap_pending(out).code, "other")
        for text in ('{', '[]', '{}', '{"road":"ci"}', '{"road":"local"}'):
            meta.write_text(text)
            self.assertEqual(launcher.check_cap_pending(out).code, "ci" if text == '{"road":"ci"}' else "other")
        # CI's helper fell back (exit 75) before check rewrote its road: the cap reads the local road
        meta.write_text('{"road":"ci"}')
        (out / "ci-unavailable").write_text("")
        self.assertEqual(launcher.check_cap_pending(out).code, "other")
        # The local fallback replaces the CI road's metadata; a CI wake cannot follow the earlier road.
        self.assertNotIn("CI", str(launcher.check_cap_pending(out)))

    def held_check(self, last):
        r=self.launch(CLEAN_REVIEWS="1",CHECK_RC="1",CHECK_SUMMARY=last+"\\n")
        self.assertNotEqual(r.returncode,0,r.stdout+r.stderr)
        s=self.state(); self.assertEqual(s["outcome"],"held",r.stdout+r.stderr)
        self.assertIn(last[:30],s["end_reason"]); self.assertFalse(s["retry_claude"])
        self.assertEqual([c["mode"] for c in self.calls()],["build"])

    def test_a_check_that_cannot_merge_main_holds_without_a_fix_turn(self):
        # check's CI road merges a moved main: a conflict is no tree a fix turn fixes (the prompt forbids merging)
        self.held_check("FAILED merge of origin/main conflicted: shared")
        self.assertEqual(self.state().get("hold_code"), "merge")   # park-prevention S2

    def test_a_check_whose_head_moved_holds_without_a_fix_turn(self):
        self.held_check("FAILED CI head moved or PR closed; rerun check for the current head")
        self.assertEqual(self.state().get("hold_code"), "other")   # park-prevention S2: no sandbox's fault

    def test_an_unrun_command_is_green_and_noted(self):
        r=self.launch(CLEAN_REVIEWS="1",CHECK_RC="3",CHECK_SUMMARY="UNRUN echo added\\nDONE 1/1\\n")
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        self.assertEqual(self.state()["outcome"],"clean",r.stdout+r.stderr)
        self.assertEqual([c["mode"] for c in self.calls()],["build","review","review"])

    def test_a_refused_check_holds_before_any_review(self):
        r=self.launch(CHECK_RC="2",CHECK_SUMMARY="REFUSED no check line\\n")
        self.assertNotEqual(r.returncode,0,r.stdout+r.stderr)
        s=self.state(); self.assertEqual(s["outcome"],"held",r.stdout+r.stderr)
        self.assertIn("REFUSED no check line",s["end_reason"]); self.assertFalse(s["retry_claude"])
        self.assertEqual([c["mode"] for c in self.calls()],["build"])

    def test_an_exit_5_asks_redesign_and_repeats_no_round(self):
        # rabbit-holes S2: build-review round's exit 5 is the Redesign? road, never a refusal: the item written and
        # pushed, the record ended diverging with its why, the item relayed, no further round
        self.redesign_road(5)

    def test_an_exit_6_land_and_split_takes_the_owners_road(self):
        # rabbit-holes S8: a vendor build writes no split and marks no step, so D11-B's land and split (exit 6) is the
        # owner's Redesign? there, as exit 5 is
        self.redesign_road(6)

    def redesign_road(self, rc):
        driver=self.root/"driver.py"; log=self.root/"br.calls"
        driver.write_text("""import importlib.machinery, json, os, subprocess, sys
sys.path.insert(0, sys.argv[1])
m = importlib.machinery.SourceFileLoader("rv", sys.argv[1] + "/run-vendor").load_module()
real = subprocess.run
LOG = sys.argv[2]
def run(a, *k, **kw):
    a = [str(x) for x in a]
    verb = a[2] if len(a) > 2 and a[1].endswith("build-review") else ("relay" if len(a) > 2 and a[1].endswith("/ask") else None)
    if verb in ("round", "redesign", "end", "relay"):
        open(LOG, "a").write(json.dumps(a[2:]) + "\\n")
    if verb == "round":
        return subprocess.CompletedProcess(a, int(os.environ["BR_ROUND_RC"]), "build-review: round 1 recorded; diverging\\nevidence (wharf-runs/diverge-mode arm):", "")
    if verb == "redesign":
        return subprocess.CompletedProcess(a, 0, "D3 docs/handoff/2026-11-04-build.md\\n", "")
    if verb == "end":   # the real end wants the real armed round, which the stand-in round never wrote
        return subprocess.CompletedProcess(a, 0, "build-review: ended diverging", "")
    if verb == "relay":
        return subprocess.CompletedProcess(a, 0, "relayed.\\n\u23f3 RELAYED TO the skipper \u2014 D3\\n", "")
    return real(a, *k, **kw)
subprocess.run = run
sys.argv = ["run-vendor"] + sys.argv[3:]
sys.exit(m.main())
""")
        r=cmd(sys.executable,driver,B,log,self.wt,"--cli","codex","--record",self.record,"--brief",self.brief,"--effort","xhigh",
              env=dict(os.environ,CLEAN_REVIEWS="1",BR_ROUND_RC=str(rc)))
        s=self.state()
        self.assertEqual(s["outcome"],"held",r.stdout+r.stderr)
        self.assertEqual((s["redesign"]["item"],s["redesign"]["doc"]),("D3","docs/handoff/2026-11-04-build.md"))
        self.assertIn("RELAYED TO",s["end_reason"])
        self.assertTrue(s["redesign"]["relayed"],"a RELAYED line: a skipper has it, so helm's stalls skip the card")
        calls=[json.loads(l) for l in log.read_text().splitlines()]
        self.assertEqual([c[0] for c in calls],["round","redesign","end","relay"],calls)
        self.assertEqual(calls[2][2:],["--outcome","diverging","--why","D3 redesign"])
        self.assertTrue(calls[3][1].endswith("docs/handoff/2026-11-04-build.md") and calls[3][2]=="D3",calls[3])
        self.assertEqual([c["mode"] for c in self.calls()],["build","review","review"],"one round, none after its exit %d" % rc)
        self.assertFalse(s["retry_claude"])

    def test_a_refused_clean_end_exits_non_zero(self):
        # the refusal inside the process: run-vendor names build-review by its own folder
        driver=self.root/"driver.py"
        driver.write_text("""import importlib.machinery, subprocess, sys
sys.path.insert(0, sys.argv[1])
m = importlib.machinery.SourceFileLoader("rv", sys.argv[1] + "/run-vendor").load_module()
real = subprocess.run
def run(a, *k, **kw):
    if a[2:3] == ["end"] and "clean" in a:
        return subprocess.CompletedProcess(a, 1, "", "refused by the case")
    return real(a, *k, **kw)
subprocess.run = run
sys.argv = ["run-vendor"] + sys.argv[2:]
sys.exit(m.main())
""")
        r=cmd(sys.executable,driver,B,self.wt,"--cli","codex","--record",self.record,"--brief",self.brief,"--effort","xhigh",
              env=dict(os.environ,CLEAN_REVIEWS="1"))
        self.assertEqual(self.state()["outcome"],"failed",r.stdout+r.stderr)
        self.assertEqual((r.returncode,self.state()["exit"]),(1,1),r.stdout+r.stderr)

    def test_a_note_reaches_the_first_turn(self):
        d=self.state(); d["note"]="NOTE-FOR-THE-BUILD"; self.record.write_text(json.dumps(d))
        r=self.launch(CLEAN_REVIEWS="1"); self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        self.assertIn("NOTE-FOR-THE-BUILD",self.calls()[0]["prompt"])

    def test_retry_failure_reaches_the_first_turn_separately_from_the_note(self):
        note = "n" * 4000
        d = self.state(); d.update(note=note, vendor_retry_why="agy turn timed out")
        self.record.write_text(json.dumps(d))
        r = self.launch(CLEAN_REVIEWS="1"); self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.state()["note"], note)
        self.assertTrue(self.calls()[0]["prompt"].endswith(
            "\n\n" + note + "\n\nVendor retry after failed run: agy turn timed out"))

    def test_a_blip_before_any_turn_writes_no_row(self):
        self.git("remote","set-url","origin",self.root/"gone.git")
        r=self.launch(); self.assertEqual(r.returncode,4,r.stdout+r.stderr)
        rows=(Path.home()/"Library/Logs/claude-weekly/builder-rotation.jsonl")
        self.assertNotIn(self._testMethodName,rows.read_text() if rows.exists() else "")

    def test_a_failed_turn_keeps_the_vendors_words(self):
        r=self.launch(FAIL_BEFORE_COMMIT="1")
        self.assertIn("fixture failure before commit",self.state()["end_reason"],r.stdout+r.stderr)

    def test_a_failed_exit_keeps_stderr(self):
        r=self.launch(FAIL_EXIT_QUIET="1",STDERR_TEXT="usage limit reached")
        self.assertIn("usage limit reached",self.state()["end_reason"],r.stdout+r.stderr)

    def test_a_codex_usage_limit_ends_as_a_limit_its_work_kept(self):
        # account-drain S5 (R16): Codex's own words for a spent plan end the build `limit`, never `failed`: no failure
        # retry is spent, no person is asked, and the queue puts it back with its work kept (vendor_end_op)
        r = self.launch(FAIL_EXIT_QUIET="1", STDERR_TEXT="You've hit your usage limit. Try again at 4:05 PM.")
        s = self.state()
        self.assertEqual((r.returncode, s["outcome"], s["exit"]), (1, "limit", 1), r.stdout + r.stderr)
        self.assertIn("You've hit your usage limit", s["limit"])
        self.assertFalse(s["retry_vendor"], "a limit spends no failure retry")
        self.assertIn("snapshot refs/wip/", s["end_reason"], "its work kept on the snapshot ref first")
        self.assertIn("== vendor end: limit", r.stdout)
        self.assertEqual(v.limit_words("network unreachable; usage of the API is fine"), None, "no limit words: a failure")
        for said in ("usage_limit_reached", "You have exhausted your daily quota"):
            self.assertTrue(v.limit_words(said), said)
        for said in ("Disk quota exceeded", "insufficient_quota", "RESOURCE_EXHAUSTED: Quota exceeded for model",
                     "429 Too Many Requests"):
            self.assertIsNone(v.limit_words(said), "a disk, a billing account or a per-minute rate is no spent plan: " + said)

    def test_the_class_not_the_text_decides_a_hold(self):
        # git's rejection names the branch: a word in it must not make a failure a hold
        self.assertEqual(cmd("git","-C",self.wt,"branch","-m","claude/laptop/vendor-fence-held-fix").returncode,0)
        hook=self.root/"origin.git/hooks/pre-receive"
        hook.write_text("#!/bin/sh\nexit 1\n"); hook.chmod(0o755)
        r=self.launch()
        self.assertEqual(self.state()["outcome"],"failed",r.stdout+r.stderr)
        self.assertIsInstance(v.Held("x"),v.Refused)

    def test_a_scope_name_in_a_verdict_is_a_hold(self):
        Path(os.environ["CLAUDE_REPOS_JSON"]).write_text(json.dumps({"repos":{},"scopes":{"open":{"repos":["*"]},
            "wall":{"confidential":True,"repos":["elsewhere"]}}}))
        with self.assertRaises(v.Held):
            v.fence(self.wt,"codex","","names the wall here")

    def test_a_scope_name_matches_at_a_token_start_only(self):
        Path(os.environ["CLAUDE_REPOS_JSON"]).write_text(json.dumps({"repos":{},"scopes":{"open":{"repos":["*"]},
            "ops":{"confidential":True,"repos":["elsewhere"]}}}))
        v.fence(self.wt,"codex","","the check stops; the operator reads it")   # "stops" holds no scope name
        for text in ("ops", "see opsdesk", "the ops-site page", "v2ops.md", "see 2ops"):   # a short name: at a token's start, a digit before it included
            with self.assertRaises(v.Held):
                v.fence(self.wt,"codex","",text)

    def test_a_long_scope_name_holds_inside_a_word(self):
        Path(os.environ["CLAUDE_REPOS_JSON"]).write_text(json.dumps({"repos":{},"scopes":{"open":{"repos":["*"]},
            "acmecorp":{"confidential":True,"repos":["elsewhere"]}}}))
        with self.assertRaises(v.Held):
            v.fence(self.wt,"codex","","see loadAcmecorp()")   # the publish gate's rule: 5+ characters anywhere

    def test_the_main_is_the_main_checkouts(self):
        self.assertEqual(v.main_name(self.wt),"main")
        wf=self.wt/".claude"/"workflow.json"; wf.parent.mkdir(exist_ok=True); wf.write_text('{"main": "elsewhere"}')
        self.addCleanup(wf.unlink)
        self.assertEqual(v.main_name(self.wt),"main", "a branch's own workflow.json never decides")

    def test_the_house_waiting_line_holds_in_every_form(self):
        rv=importlib.machinery.SourceFileLoader("vendor_fixture_rv_hold",str(B/"run-vendor")).load_module()
        for line in ("WAITING FOR you: D1", "WAITING FOR D2: which launcher to keep", "WAITING FOR the owner: D1",
                     # a D-item named after a launcher word still holds (the landing review, 2026-11-07)
                     "WAITING FOR review of D1 by the owner", "WAITING FOR CI budget decision: D1",
                     "WAITING FOR the launcher choice (D1)", "WAITING FOR ci-provider decision D2",
                     "WAITING FOR review: a D-item is open",
                     "\U0001f6d1 OWNER, THIS SESSION IS WAITING FOR review \u2014 D1",
                     # owner words, a house line, a lowercase d1 or a hyphen hold with no D-item (the second review)
                     "WAITING FOR review by the owner", "WAITING FOR CI credentials from the owner",
                     "WAITING FOR checks: owner must grant access", "WAITING FOR review of d1",
                     "WAITING FOR review of the open decision in docs/x.md", "WAITING FOR ci-provider access",
                     "WAITING FOR CIRCLECI credits: top up", "WAITING FOR reviewer",
                     "\U0001f6d1 OWNER, THIS SESSION IS WAITING FOR review \u2014 approve the schema",
                     "\U0001f6d1 THIS SESSION IS WAITING FOR CI \u2014 add the token",
                     # a bare stage word names no launcher and may be the owner's review (the third review)
                     "WAITING FOR Checks", "WAITING FOR review", "WAITING FOR review.", "WAITING FOR CI",
                     "WAITING FOR REVIEW", "WAITING FOR checks, review and CI.",
                     "\U0001f6d1 THIS SESSION IS WAITING FOR YOU \u2014 D1",
                     "\U0001f6d1 MARY ANN, THIS SESSION IS WAITING FOR YOU \u2014 D1",
                     "\U0001f6d1 JOS\u00c9, THIS SESSION IS WAITING FOR YOU \u2014 D1"):
            self.assertTrue(rv.held_by(line), line)
        for line in ("Done, WAITING FOR review", "I noted that WAITING FOR x",
                     "\u2705 OWNER, THIS SESSION IS WAITING FOR NOTHING \u2014 built",
                     # the launcher's own next stage is no hold (three Codex builds, 2026-11-06)
                     "WAITING FOR launcher checks and review.", "WAITING FOR the launcher's review rounds",
                     "WAITING FOR: launcher checks", "WAITING FOR\tlauncher checks and review",
                     "**WAITING FOR launcher checks and review**", "WAITING FOR the launcher's checks, review and CI.",
                     "WAITING FOR the launcher", "WAITING FOR the launcher's checks or reviews"):
            self.assertFalse(rv.held_by(line), line)

    def test_codex_takes_no_if_room(self):
        self.assertIn('codex_refuse "--harness codex takes no --if-room', (B/"dispatch").read_text())

    def test_a_codex_folder_in_the_checkout_holds(self):
        d=self.wt/".codex"; d.mkdir(); (d/"hooks.json").write_text("{}")
        self.addCleanup(lambda: (d/"hooks.json").unlink() or d.rmdir())
        with self.assertRaises(v.Held):
            v.fence(self.wt,"codex","","a prompt")

    def test_a_second_hook_event_is_no_guard(self):
        p=Path(os.environ["CODEX_HOME"]) / "hooks.json"
        text=p.read_text(); cfg=json.loads(text)
        cfg["hooks"]["SessionStart"]=[{"matcher":"","hooks":[{"type":"command","command":"true"}]}]
        p.write_text(json.dumps(cfg)); self.addCleanup(lambda: p.write_text(text))
        self.assertIn("guards alone", v.codex_guards())

    def test_finish_only_brief_runs_the_check_alone(self):
        self.brief.write_text("Build it.\n\nReview: finish only\n")
        self.assertEqual(cmd("git","-C",self.wt,"commit","-qam","finish only").returncode,0)
        r=self.launch(); self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        self.assertEqual(self.state()["outcome"],"clean",r.stdout+r.stderr)
        self.assertEqual([c["mode"] for c in self.calls()],["build"])

    def test_finish_only_red_check_gets_a_fix_turn(self):
        self.brief.write_text("Review: finish only\n")
        self.assertEqual(cmd("git","-C",self.wt,"commit","-qam","finish only").returncode,0)
        r=self.launch(CHECK_FAIL_BAD="1"); self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        self.assertEqual([c["mode"] for c in self.calls()],["build","resume"])

    def test_status_reads_a_live_vendor_run(self):
        logs=self.root/"h"
        runs=logs/"Library/Logs/claude-weekly/run-seed-runs"; runs.mkdir(parents=True)
        (runs/"build.json").write_text(json.dumps({"mode":"vendor","topic":"build","repo":str(self.repo),"session":"s",
            "pid":os.getpid(),"proc_start":"Thu Jan  1 00:00:00 2026","started":1,"cli":"codex","conversation":"th","turns":2,"log":"l"}))
        r=cmd(sys.executable,B/"dispatch-rc","status",env=dict(os.environ,HOME=str(logs)))
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        self.assertNotIn("vscode://",r.stdout)

    def test_gpt_size_reads_past_the_odds(self):
        (Path(os.environ["REGATTA_CONFIG"])/v.buildercoin.ODDS_KEY).unlink(missing_ok=True)
        self.assertEqual(v.buildercoin.gpt_class("Tier: sr-worker\n"),"gpt-big")   # default odds: Claude above 0
        self.assertEqual(v.buildercoin.gpt_size("Tier: sr-worker\n"),"gpt-big")
        self.assertEqual(v.buildercoin.gpt_size("Tier: worker\n"),"gpt-mid")
        self.assertIsNone(v.buildercoin.gpt_size("Tier: principal-worker\n"))

    def test_a_clean_report_in_prose_is_asked_again(self):
        r=self.launch(CLEAN_REVIEWS="1",CLEAN_TEXT="No findings in the assigned diff.")
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        self.assertEqual(self.state()["outcome"],"clean",r.stdout+r.stderr)
        self.assertEqual([c["mode"] for c in self.calls()],["build","review","review","review"])

    def test_a_code_review_that_answers_no_findings_is_clean(self):
        r=self.launch(CLEAN_REVIEWS="1",CODE_REVIEW_TEXT="NO_FINDINGS")
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        self.assertEqual(self.state()["outcome"],"clean",r.stdout+r.stderr)

    def test_a_code_review_in_prose_is_refused(self):
        r=self.launch(CLEAN_REVIEWS="1",CODE_REVIEW_TEXT="Looks fine to me.")
        s=self.state(); self.assertEqual(s["outcome"],"failed",r.stdout+r.stderr)
        self.assertIn("not a findings list",s["end_reason"])

    def test_a_prose_report_that_stays_prose_is_refused(self):
        r=self.launch(CLEAN_REVIEWS="1",CLEAN_TEXT="No findings.",REFORMATTED="Still prose.")
        s=self.state(); self.assertEqual(s["outcome"],"failed",r.stdout+r.stderr)
        self.assertIn("no verdict or NO_FINDINGS",s["end_reason"])

    def test_a_retried_blip_is_no_failed_turn(self):
        r=self.launch(CLEAN_REVIEWS="1",RETRY_BLIP="1"); self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        self.assertEqual(self.state()["outcome"],"clean",r.stdout+r.stderr)

    def test_a_mention_of_waiting_for_holds_nothing(self):
        for answer in ('Changed the "WAITING FOR" closing line check; tests pass.',
                       "built\n\n\u2705 OWNER, THIS SESSION IS WAITING FOR NOTHING \u2014 built",
                       "\u23f3 OWNER, THIS SESSION IS WAITING FOR SOMETHING \u2014 the check"):
            self.assertIsNone(HOLD_RE.match(answer.splitlines()[-1]),answer)
        r=self.launch(CLEAN_REVIEWS="1",BUILD_ANSWER='built\n\nWAITING FOR NOTHING')
        self.assertEqual(self.state()["outcome"],"clean",r.stdout+r.stderr)

    # vendor-foreground: a turn that ends on its own background work is continued once per round, in its conversation
    OWN_WAIT = "Both suites started.\nRunning keel and helm now; waiting for both suites to finish."

    def foreground_calls(self):
        return [json.loads(l)["mode"] for l in self.audit.read_text().splitlines()]

    def test_a_turn_ending_on_its_own_work_is_continued_once(self):
        r = self.launch(CLEAN_REVIEWS="1", WAIT_ANSWER=self.OWN_WAIT)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        s = json.loads(self.record.read_text())
        self.assertEqual((s["outcome"], s["turns"], s["rounds"]), ("clean", 2, 1), r.stdout + r.stderr)
        pushed = s["continued"]["1"].pop("pushed")
        self.assertRegex(pushed, r"^[0-9a-f]{40}$", "the head a failed continuation would go back to")
        self.assertEqual(s["continued"], {"1": {"round": 0, "turn": 1, "shape": "running … now; waiting for …",
                                                "signal": None}})
        modes = self.foreground_calls()
        self.assertEqual(modes[:2], ["build", "continue"])
        self.assertNotIn("continue", modes[2:], "one continuation, then the round's review")
        prompts = [json.loads(l)["prompt"] for l in self.audit.read_text().splitlines()]
        self.assertIn("in the foreground and wait for it to exit", prompts[0])
        self.assertTrue(prompts[1].startswith("The suites you started are not yet read"), prompts[1])

    def test_a_turn_that_waits_twice_is_judged_as_before(self):
        # a pending house line naming its own suites, which the road held before: continued once, then held as before
        line = v.common.PENDING_PREFIX + "the two suites to finish"
        r = self.launch(CLEAN_REVIEWS="1", WAIT_ANSWER=line, WAIT_TWICE="1")
        s = json.loads(self.record.read_text())
        self.assertEqual((s["outcome"], s["turns"]), ("held", 2), r.stdout + r.stderr)
        self.assertEqual(s["continued"]["1"]["shape"], "waiting for its suites")
        self.assertEqual(self.foreground_calls(), ["build", "continue"])
        self.assertIn("builder held", s["end_reason"])

    def test_a_real_hold_is_never_continued(self):
        for answer in ("WAITING FOR review", v.common.WAITING_PREFIX + "D1 in docs/x.md"):
            with self.subTest(answer=answer):
                if self.audit.exists():
                    self.audit.unlink()
                r = self.launch(CLEAN_REVIEWS="1", WAIT_ANSWER=answer)
                s = json.loads(self.record.read_text())
                self.assertEqual((s["outcome"], s["turns"]), ("held", 1), r.stdout + r.stderr)
                self.assertNotIn("continued", s)
                self.assertEqual(self.foreground_calls(), ["build"])

    def test_the_cli_signal_continues_a_turn_its_text_does_not_name(self):
        r = self.launch(CLEAN_REVIEWS="1", **{"OPEN_COMMAND" if self.foreground_cli == "codex" else "OPEN_TOOL": "1"})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        s = json.loads(self.record.read_text())
        self.assertEqual((s["outcome"], s["turns"]), ("clean", 2), r.stdout + r.stderr)
        got = s["continued"]["1"]
        self.assertEqual(got["shape"], "cli")
        self.assertEqual(got["signal"], "codex command still open: bash tests/check.sh" if self.foreground_cli == "codex"
                         else "agy tool step still ACTIVE: run_command")

    def test_a_fix_turn_is_continued_within_its_round(self):
        r = self.launch(WAIT_ANSWER=self.OWN_WAIT, WAIT_ON="resume")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        s = json.loads(self.record.read_text())
        self.assertEqual((s["outcome"], s["turns"], s["rounds"]), ("clean", 3, 2), r.stdout + r.stderr)
        self.assertEqual([c["round"] for c in s["continued"].values()], [1], "the fix turn's round, not a new one")
        modes = self.foreground_calls()
        self.assertEqual(modes.count("continue"), 1)
        self.assertEqual(modes[modes.index("resume") + 1], "continue")
        fix = next(json.loads(l)["prompt"] for l in self.audit.read_text().splitlines() if json.loads(l)["mode"] == "resume")
        self.assertIn("in the foreground and wait for it to exit", fix)

    def test_a_continuation_that_fails_leaves_the_first_turn_judged(self):
        # the first turn's work is committed and pushed before its continuation; a continuation the vendor refuses
        # costs that turn, never the run (the build review's round 1)
        r = self.launch(CLEAN_REVIEWS="1", WAIT_ANSWER=self.OWN_WAIT, FAIL_CONTINUE="1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        s = json.loads(self.record.read_text())
        self.assertEqual((s["outcome"], s["turns"], s["rounds"]), ("clean", 2, 1), r.stdout + r.stderr)
        self.assertIn("failed", s["continued"]["1"])
        self.assertEqual(s["last_answer"], self.OWN_WAIT, "the first turn's answer stands")
        self.assertIn("judging the first turn", r.stdout)
        # round 2's second review: its half-done edits are discarded, never committed as the first turn's work
        self.assertTrue(s["continued"]["1"].get("discarded"), s["continued"])
        saved = s['continued']['1']['snapshot']
        self.assertTrue(saved['pushed'],saved)
        self.assertIs(saved['restorable'],False,saved)
        # the clean end retires it from the side ref (the next build never restores it) and keeps it under its
        # recovery ref, on origin too
        self.assertEqual(s['snapshot']['sha'],saved['sha'],'end handling must keep the discarded continuation')
        self.assertTrue(s['snapshot']['consumed'],s['snapshot'])
        side = cmd('git','--git-dir',self.root/'origin.git','show','-s','--format=%H%n%B',saved['ref']).stdout
        self.assertEqual(side.split()[0],s['snapshot']['completed_head'],'the side ref holds the head it retired to')
        self.assertNotIn('Regatta-Vendor-Snapshot: 1',side)
        recovery = 'refs/wip/claude/recovery-'+saved['sha']
        self.assertEqual(s['snapshot']['recovery_ref'],recovery)
        self.assertEqual(cmd('git','--git-dir',self.root/'origin.git','rev-parse',recovery).stdout.strip(),saved['sha'])
        self.assertEqual(v.git(self.wt,'show',saved['sha']+':f.py'),'half')
        self.assertEqual(v.git(self.wt,'show',saved['sha']+':stray.txt'),'half')
        self.assertIn(saved['ref']+' at '+saved['sha'],r.stdout)
        log = cmd("git", "-C", self.wt, "log", "-p", "--format=%s", "-n", "8").stdout
        self.assertNotIn("+half", log)
        self.assertNotIn("stray.txt", log)
        self.assertFalse((self.wt / "stray.txt").exists())
        # the fix round: back to the head pushed after the first turn, a commit the continuation made included (agy
        # holds the git dirs), that commit kept under a ref and never pushed; a nested repo it made is removed, never
        # committed as a gitlink
        got = s["continued"]["1"]
        self.assertRegex(got["pushed"], r"^[0-9a-f]{40}$", got)
        self.assertNotIn("fixture: half continue", log)
        if self.foreground_cli == "antigravity":
            kept = cmd("git", "-C", self.wt, "log", "-1", "--format=%s", got["kept"]).stdout.strip()
            self.assertEqual(kept, "fixture: half continue", got)
            parent = cmd("git", "-C", self.wt, "rev-parse", got["kept"] + "^").stdout.strip()
            self.assertEqual(parent, got["pushed"], "the continuation's commit sat on the pushed head, kept off the branch")
            self.assertTrue(got["kept"].startswith("refs/vendor-continued/"), got)
        else:
            self.assertNotIn("kept", got, "codex's continuation committed nothing")
        self.assertFalse((self.wt / "nested").exists(), "git clean -ffd removes a nested repo")
        self.assertNotIn("nested", cmd("git", "-C", self.wt, "ls-tree", "-r", "--name-only", "HEAD").stdout)

    def test_a_continuation_cut_by_the_time_cap_ends_the_run_and_commits_nothing_of_it(self):
        # round 2's review: a continuation the time cap cuts ends the run as a cut turn does on main, never judging the
        # first turn, so its half-done edits are never committed and pushed as that turn's work
        r = self.launch("--timeout", "40", CLEAN_REVIEWS="1", WAIT_ANSWER=self.OWN_WAIT, SLOW_CONTINUE="1")
        s = json.loads(self.record.read_text())
        self.assertNotEqual(s["outcome"], "clean", r.stdout + r.stderr)
        self.assertEqual(self.foreground_calls(), ["build", "continue"], r.stdout + r.stderr)
        self.assertNotIn("judging the first turn", r.stdout)
        log = cmd("git", "-C", self.wt, "log", "-p", "--format=%s", "-n", "5").stdout
        self.assertNotIn("+half", log, "the cut continuation's edit is never committed")
        saved = s['snapshot']
        self.assertTrue(saved['pushed'],saved)
        self.assertEqual(cmd('git','--git-dir',self.root/'origin.git','rev-parse',saved['ref']).stdout.strip(),saved['sha'])
        self.assertEqual(v.git(self.wt,'show',saved['sha']+':f.py'),'half')
        self.assertIn(saved['ref']+' at '+saved['sha'],s['end_reason'])
        self.assertIn(saved['ref']+' at '+saved['sha'],r.stdout)

    def test_a_turn_its_commit_refuses_is_judged_as_before_without_a_continuation(self):
        # round 2's review: conflict markers left by the first turn refuse its commit, so no continuation is sent and
        # the pending line is held as on main, never failed
        r = self.launch(WAIT_ANSWER=v.common.PENDING_PREFIX + "the two suites to finish", LEAVE_CONFLICT="1")
        s = json.loads(self.record.read_text())
        self.assertEqual((s["outcome"], s["turns"]), ("held", 1), r.stdout + r.stderr)
        self.assertEqual((s["failure_class"], s["failure_code"]), ("unfinished", "vendor-held"))
        self.assertTrue(s["continued"]["1"]["failed"].startswith("not continued: "), s["continued"])
        self.assertEqual(self.foreground_calls(), ["build"])

    foreground_cli = "codex"

    def test_own_wait_reads_the_shapes_and_nothing_else(self):
        rv = importlib.machinery.SourceFileLoader("own_wait_fixture", str(B / "run-vendor")).load_module()
        pending = v.common.PENDING_PREFIX
        for answer, shape in (
                ("Running the keel suite now; waiting for it to finish.", "running … now; waiting for …"),
                ("Started both suites in the background.", "in the background"),
                ("I'll continue once the check completes.", "continue once … completes"),
                ("Continue once the suites complete.", "continue once … completes"),
                ("Built it.\nWaiting for the helm suite.", "waiting for its suites"),
                ("The check is still running.", "still running"),
                ("Still running: the launcher's check stub.\nThe keel suite is still running.", "still running"),
                ("Done with the edit.\nI\u2019ll report once the suites finish.", "continue once \u2026 completes"),
                ("Suites run as task-218.", "an agy task id"),
                ("Running the suites now; waiting for both suites to finish.\n[a](https://example.invalid/a)\n"
                 "[b](https://example.invalid/b)\nhttps://example.invalid/c", "running … now; waiting for …"),
                ("Built.\n\n⏳ " + pending + "both suites to finish", "waiting for its suites")):
            with self.subTest(answer=answer):
                self.assertEqual(rv.own_wait(answer), (shape, None))
        for answer in ("built", "Ran every suite in the foreground; all passed.",
                       "WAITING FOR review", "WAITING FOR the owner on D1",
                       "Ran it in the background.\n\n" + v.common.HANDOVER_LINE,
                       "Waiting for the launcher's checks.",
                       "Committed the build and started now; waiting for the launcher's check and review.",
                       "Proceed once the launcher's review is done.",
                       "⏳ " + pending + "the launcher's review", "⏳ " + pending + "the owner on D1",
                       "⏳ " + pending + "CI", "built\n\n✅ " + v.common.IDLE_PREFIX + "built",
                       # round 1's review: a hard-wrapped wait is read by its sentence, not its line
                       "Built and committed S3; nothing of mine runs. Now waiting\nfor the launcher checks.",
                       "Built and committed S3. I'll continue once\nthe launcher's check completes."):
            with self.subTest(answer=answer):
                self.assertIsNone(rv.own_wait(answer))
        self.assertEqual(rv.own_wait("Running the keel suite now; waiting for it to finish.\nThe launcher's check runs "
                                     "next."), ("running … now; waiting for …", None), "the launcher's own sentence apart")
        # a pending wait that names the owner by regatta/owner's name waits on a person, as launcher_only reads it
        old_name = getattr(v.common, "OWNER_NAME", None)
        self.addCleanup(setattr, v.common, "OWNER_NAME", old_name)
        v.common.OWNER_NAME = "Quill"
        self.assertIsNone(rv.own_wait("Built.\n\n⏳ " + pending + "the checks Quill runs on the Mac"))
        self.assertEqual(rv.own_wait("Built.\n\n⏳ " + pending + "both suites to finish"),
                         ("waiting for its suites", None))
        self.assertEqual(rv.own_wait("built", ["codex command still open: make"]),
                         ("cli", "codex command still open: make"))
        self.assertIsNone(rv.own_wait("WAITING FOR review", ["codex command still open: make"]), "a hold stays a hold")

    def test_a_hold_on_an_uncommitted_d_item_is_a_hold(self):
        r=self.launch(DIRTY_TURN="1",BUILD_ANSWER="D1 written.\nWAITING FOR the owner on D1")
        s=self.state(); self.assertEqual(s["outcome"],"held",r.stdout+r.stderr)
        self.assertFalse(s["retry_claude"])
        # park-prevention S2's landing review: a builder's own hold is a question for a person, whatever its words
        self.assertEqual(s.get("hold_code"),"ask")
        r=self.launch(BUILD_ANSWER=v.common.WAITING_PREFIX + "D1\n[doc](https://example.invalid/doc)")
        s=self.state(); self.assertEqual((s["outcome"],s["retry_claude"]),("held",False),r.stdout+r.stderr)
        self.assertEqual(s.get("hold_code"),"ask")

    def test_a_retry_over_a_built_branch_resumes_and_may_commit_nothing(self):
        # vendor-end-loud's landing review: a run that failed mid review loop is retried; its first turn finds the
        # build there, commits nothing, and the loop goes on at the check rather than spending the retry
        self.small_seed()
        (self.wt / "f.py").write_text("built\n")
        self.assertEqual(cmd("git", "-C", self.wt, "add", "f.py").returncode, 0)
        self.assertEqual(cmd("git", "-C", self.wt, "commit", "-qm", "build").returncode, 0)
        d = self.state(); d.update(vendor_retry_why="agy turn timed out", vendor_retry_built=1); self.record.write_text(json.dumps(d))
        r = self.launch(NO_COMMIT="1", CLEAN_REVIEWS="1", BUILD_ANSWER="Nothing left to add.")
        s = self.state()
        self.assertEqual(s["outcome"], "clean", r.stdout + r.stderr)
        self.assertNotIn("committed nothing", s.get("end_reason") or "")
        prompt = self.calls()[0]["prompt"]
        self.assertIn("The build is already on this branch", prompt)
        self.assertTrue(prompt.endswith("\n\nVendor retry after failed run: agy turn timed out"), prompt[-300:])

    def test_a_run_after_a_limit_stop_over_its_build_resumes_and_may_commit_nothing(self):
        # account-drain S5's landing review: the queue's vendor_limit_built makes the next run a resume, told the build
        # is there and stopped on a limit, with no failure to fix; a turn that adds nothing is no failure
        self.small_seed()
        (self.wt / "f.py").write_text("built\n")
        self.assertEqual(cmd("git", "-C", self.wt, "add", "f.py").returncode, 0)
        self.assertEqual(cmd("git", "-C", self.wt, "commit", "-qm", "build").returncode, 0)
        d = self.state(); d.update(vendor_limit_built="1"); self.record.write_text(json.dumps(d))
        r = self.launch(NO_COMMIT="1", CLEAN_REVIEWS="1", BUILD_ANSWER="Nothing left to add.")
        s = self.state()
        self.assertEqual(s["outcome"], "clean", r.stdout + r.stderr)
        prompt = self.calls()[0]["prompt"]
        self.assertIn("stopped later on a usage limit", prompt)
        self.assertNotIn("Vendor retry after failed run", prompt)

    def test_a_run_after_a_pending_ci_wait_over_its_build_resumes_and_may_commit_nothing(self):
        # vendor-pending-retry: a build requeued after CheckPending carries vendor_pending_built, so its resume turn
        # knows the build is already committed on the branch and proceeds to check/review when nothing is left to commit
        self.small_seed()
        (self.wt / "f.py").write_text("built\n")
        self.assertEqual(cmd("git", "-C", self.wt, "add", "f.py").returncode, 0)
        self.assertEqual(cmd("git", "-C", self.wt, "commit", "-qm", "build").returncode, 0)
        d = self.state(); d.update(vendor_pending_built="1"); self.record.write_text(json.dumps(d))
        r = self.launch(NO_COMMIT="1", CLEAN_REVIEWS="1", BUILD_ANSWER="Nothing left to add.")
        s = self.state()
        self.assertEqual(s["outcome"], "clean", r.stdout + r.stderr)
        prompt = self.calls()[0]["prompt"]
        self.assertIn("stopped later waiting on a check verdict", prompt)
        self.assertNotIn("Vendor retry after failed run", prompt)

    def test_a_run_a_ci_wake_queued_over_its_build_resumes_and_may_commit_nothing(self):
        # park-prevention S2's build review: a `ci` hold its sweep woke carries vendor_wake; the run is a resume, told
        # CI answered, and a turn that adds nothing goes on to its check rather than failing "committed nothing"
        self.small_seed()
        (self.wt / "f.py").write_text("built\n")
        self.assertEqual(cmd("git", "-C", self.wt, "add", "f.py").returncode, 0)
        self.assertEqual(cmd("git", "-C", self.wt, "commit", "-qm", "build").returncode, 0)
        d = self.state(); d.update(vendor_wake="CI green on bbbbbbbb: its review goes on"); self.record.write_text(json.dumps(d))
        r = self.launch(NO_COMMIT="1", CLEAN_REVIEWS="1", BUILD_ANSWER="Nothing left to add.")
        s = self.state()
        self.assertEqual(s["outcome"], "clean", r.stdout + r.stderr)
        prompt = self.calls()[0]["prompt"]
        self.assertIn("held for CI, which has answered since (CI green on bbbbbbbb", prompt)
        self.assertNotIn("usage limit", prompt)

    def test_a_later_steps_retry_over_an_earlier_build_still_must_commit(self):
        # the failed run committed nothing (no vendor_retry_built), though the branch holds an earlier step's build
        self.small_seed()
        (self.wt / "f.py").write_text("step one\n")
        self.assertEqual(cmd("git", "-C", self.wt, "add", "f.py").returncode, 0)
        self.assertEqual(cmd("git", "-C", self.wt, "commit", "-qm", "step one").returncode, 0)
        d = self.state(); d.update(vendor_retry_why="agy turn timed out"); self.record.write_text(json.dumps(d))
        r = self.launch(NO_COMMIT="1", BUILD_ANSWER="Nothing left to add.")
        s = self.state(); self.assertEqual(s["outcome"], "failed", r.stdout + r.stderr)
        self.assertIn("committed nothing", s["end_reason"])
        self.assertFalse(s["built"])
        self.assertNotIn("The build is already on this branch", self.calls()[0]["prompt"])

    def test_a_retry_over_a_seed_alone_still_must_commit(self):
        self.small_seed()
        d = self.state(); d.update(vendor_retry_why="agy turn timed out"); self.record.write_text(json.dumps(d))
        r = self.launch(NO_COMMIT="1", BUILD_ANSWER="I cannot do this.")
        s = self.state(); self.assertEqual(s["outcome"], "failed", r.stdout + r.stderr)
        self.assertIn("committed nothing", s["end_reason"])
        self.assertNotIn("The build is already on this branch", self.calls()[0]["prompt"])

    def test_a_turn_that_commits_nothing_is_a_failure(self):
        r=self.launch(NO_COMMIT="1",BUILD_ANSWER="I cannot do this.")
        s=self.state(); self.assertEqual(s["outcome"],"failed",r.stdout+r.stderr)
        self.assertIn("committed nothing",s["end_reason"]); self.assertTrue(s["retry_vendor"])
        self.assertEqual(s["launcher_commits"],0)
        self.assertEqual([c["mode"] for c in self.calls()],["build"])

    def test_uncommitted_turn_is_committed_by_the_launcher(self):
        (self.wt/".gitignore").write_text("ignored.tmp\n")
        v.git(self.wt,"add",".gitignore"); v.git(self.wt,"commit","-qm","ignore tmp")
        empty_cfg=self.root/"empty-gitconfig"
        empty_cfg.write_text("[init]\ndefaultBranch = main\n[user]\nuseConfigOnly = true\n")
        r=self.launch(LEAVE_UNCOMMITTED="1",CLEAN_REVIEWS="1",GIT_CONFIG_GLOBAL=str(empty_cfg))
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        s=self.state()
        self.assertEqual((s["outcome"],s["launcher_commits"]),("clean",1),r.stdout+r.stderr)
        self.assertEqual(v.git(self.wt,"rev-parse","HEAD"),self.git("rev-parse","refs/remotes/origin/claude/laptop/build"))
        tracked=v.git(self.wt,"ls-tree","-r","--name-only","HEAD").splitlines()
        self.assertIn("sub/added.txt",tracked)
        self.assertIn("notes.md",tracked,"a Markdown Setext underline is no conflict marker")
        self.assertNotIn("ignored.tmp",tracked,".gitignore honoured")
        msg=v.git(self.wt,"log","-1","--format=%B","HEAD")
        vh=importlib.machinery.SourceFileLoader("vh_vendors_check",str(B.parents[1]/"lighthouse/hooks/vendor_hook.py")).load_module()
        rv=importlib.machinery.SourceFileLoader("rv_vendors_check",str(B/"run-vendor")).load_module()
        self.assertEqual(rv.VENDORS,vh.VENDORS)
        name,addr=vh.VENDORS[s["agent"]]
        raw=v.git(self.wt,"log","-1","--format=%B",s["preparation"]["backup"])
        raw_author=v.git(self.wt,"log","-1","--format=%an <%ae>",s["preparation"]["backup"])
        for ref in ("HEAD", "refs/build-review/claude/laptop/build"):
            self.assertEqual(v.git(self.wt,"log","-1","--format=%an <%ae>",ref),raw_author)
        self.assertTrue(raw.startswith("build: %s turn 1 \u2014 committed by the launcher\n\n" % s["agent"]),raw)
        self.assertIn("sandbox",raw); self.assertIn("git folder",raw)
        self.assertTrue(msg.startswith("Build: build\n\n"),msg)
        self.assertIn("Co-Authored-By: %s <%s>" % (name,addr),msg)

    def test_conflict_markers_in_touched_file_are_refused(self):
        r=self.launch(LEAVE_CONFLICT="1",CLEAN_REVIEWS="1")
        self.assertEqual(r.returncode,1,r.stdout+r.stderr)
        s=self.state()
        self.assertEqual((s["outcome"],s["launcher_commits"],s["retry_vendor"]),("failed",0,True),r.stdout+r.stderr)
        self.assertIn("conflict markers",s["end_reason"])
        self.assertNotIn("sub/conflict.py",v.git(self.wt,"ls-tree","-r","--name-only","HEAD").splitlines())

    def test_failed_launcher_commit_is_refused(self):
        r=self.launch(LEAVE_UNCOMMITTED="1",LOCK_GIT="1",CLEAN_REVIEWS="1")
        self.assertEqual(r.returncode,1,r.stdout+r.stderr)
        s=self.state()
        self.assertEqual((s["outcome"],s["launcher_commits"],s["retry_vendor"]),("failed",0,True),r.stdout+r.stderr)

    def test_protected_uncommitted_path_holds_and_is_never_committed(self):
        for rel in (".env.local", ".codex/hooks.json", "docs/handoff/2026-11-04-build.review"):
            with self.subTest(rel=rel):
                p=self.wt/rel
                r=self.launch(LEAVE_PROTECTED=rel,CLEAN_REVIEWS="1")
                try:
                    self.assertEqual(r.returncode,1,r.stdout+r.stderr)
                    s=self.state()
                    self.assertEqual((s["outcome"],s["launcher_commits"],s["retry_claude"]),("held",0,False),r.stdout+r.stderr)
                    self.assertNotIn(rel,v.git(self.wt,"ls-tree","-r","--name-only","HEAD").splitlines())
                finally:
                    if p.is_file(): p.unlink()
                    if (self.wt/".codex").is_dir(): (self.wt/".codex").rmdir()
                    (Path(v.git(self.wt,"rev-parse","--absolute-git-dir"))/"claude/owner.json").unlink(missing_ok=True)
                    self.record.write_text(json.dumps({"session":self._testMethodName,"repo":str(self.repo),"topic":"build"}))

    def test_committed_protected_path_holds_and_is_never_pushed(self):
        self.brief.write_text("Review: finish only\nBuild it.\n")
        v.git(self.wt,"commit","-qam","fixture: finish-only brief")
        v.git(self.wt,"push","-q","origin","HEAD:refs/heads/claude/laptop/build")
        seed_tip=v.git(self.wt,"rev-parse","HEAD")
        for rel in (".env.local", ".codex/hooks.json", ".gemini/config/hooks.json", "docs/handoff/2026-11-04-build.review"):
            with self.subTest(rel=rel):
                r=self.launch(COMMIT_PROTECTED=rel,CLEAN_REVIEWS="1")
                try:
                    self.assertEqual(r.returncode,1,r.stdout+r.stderr)
                    s=self.state()
                    self.assertEqual((s["outcome"],s["launcher_commits"],s["retry_claude"]),("held",0,False),r.stdout+r.stderr)
                    pushed=v.git(self.wt,"rev-parse","refs/remotes/origin/claude/laptop/build")
                    self.assertEqual(pushed,seed_tip,"protected commit must never be pushed to origin")
                finally:
                    v.git(self.wt,"reset","--hard",seed_tip)
                    (Path(v.git(self.wt,"rev-parse","--absolute-git-dir"))/"claude/owner.json").unlink(missing_ok=True)
                    rec={"session":self._testMethodName,"repo":str(self.repo),"topic":"build"}
                    if isinstance(self,AntigravityTests):
                        rec["arm"]=v.buildercoin.arm_of("argon-high:2:2099-01-01:0")
                    self.record.write_text(json.dumps(rec))

    def test_prompt_first_line_privacy_gate_and_step_stamp_rule(self):
        cfg=Path(os.environ["REGATTA_CONFIG"])
        (cfg/"regatta").mkdir(exist_ok=True)
        guarded=cfg/"regatta/guarded"
        guarded.write_text("vault\n")
        self.addCleanup(lambda: guarded.unlink(missing_ok=True))
        Path(os.environ["CLAUDE_REPOS_JSON"]).write_text(json.dumps({
            "repos":{"know":{}},"scopes":{"open":{"repos":["*"]},
                                          "sec":{"file":"s.code-workspace","repos":["know"],"confidential":True}}}))
        r=self.launch(CLEAN_REVIEWS="1"); self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        prompt=self.calls()[0]["prompt"]
        lines=prompt.splitlines()
        self.assertEqual(lines[0],v.common.session_name("build","build"))
        self.assertEqual(lines[1],"")
        self.assertRegex(prompt,r"python3 modules/keel/bin/keel step <doc> S<n> done --branch \S+ --stamp")
        self.assertIn("Steps:",prompt)
        self.assertIn("build S<n> of docs/<doc>.md",prompt)
        self.assertNotIn("Leave design step stamps to the landing",prompt)
        sg=importlib.machinery.SourceFileLoader("vendor_sheep_gate",str(B.parents[1]/"keel/hooks/sheep_gate.py")).load_module()
        sg.confidential_roots.cache_clear()
        self.assertIsNotNone(sg._text_reason(str(Path.home()/"projects/vault/note.md")),"fixture vault path is gated")
        self.assertIsNotNone(sg._text_reason(str(Path.home()/"projects/know/note.md")),"fixture confidential path is gated")
        self.assertIsNone(sg._text_reason(prompt))

    def test_prompt_builder_cut_rule(self):
        import importlib.util
        loader = importlib.machinery.SourceFileLoader("rv_cut_rule", str(B / "run-vendor"))
        spec = importlib.util.spec_from_loader("rv_cut_rule", loader)
        rv = importlib.util.module_from_spec(spec)
        loader.exec_module(rv)
        rule = rv.BUILDER_CUT_RULE
        self.assertTrue(rule.endswith("."))
        self.assertEqual(rule.count("."), 2)
        self.assertEqual(len([s for s in rule.split(". ") if s]), 2)
        r = self.launch(CLEAN_REVIEWS="1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        prompt = self.calls()[0]["prompt"]
        self.assertIn("still open. %s Complete the wrap-up" % rule, prompt)
        self.assertIn("the lower priority gives way in a conflict and two of the same priority become a D-item", prompt)
        self.assertIn("you may drop a `could`, and a `should` only where it breaks a `must` or the step's size window, "
                      "never a `must`, which leaves the step open and parks it on a D-item.", prompt)
        self.assertIn("Write each cut with its reason as a `- not met: R<n> \u2014 why` sub-bullet under the step, "
                      "never in its status note, which `keel step` rewrites whole.", prompt)
        # dispatch's Claude build prompt carries the exact same two sentences right beside its own `keel step … done`
        dsrc = (B / "dispatch").read_text()
        self.assertIn('cut_rule="' + rule.replace("`", "\\`") + '"', dsrc)
        self.assertIn("refuse a branch whose brief names an open step. $cut_rule", dsrc)

    def test_a_size_refusal_is_a_failure(self):
        d=self.state(); d["note"]="x"*70000; self.record.write_text(json.dumps(d))
        r=self.launch(); self.assertEqual(self.state()["outcome"],"failed",r.stdout+r.stderr)

    def test_a_merge_blip_is_a_wait(self):
        (self.repo/"new.py").write_text("main\n"); self.git("add","new.py"); self.git("commit","-qm","main gains new.py")
        self.git("push","-q","origin","main")
        (self.wt/"new.py").write_text("untracked here\n")
        r=self.launch(); self.assertEqual(r.returncode,4,r.stdout+r.stderr)
        self.assertFalse(self.audit.exists())

    def test_a_hold_before_any_turn_writes_no_row(self):
        (self.repo/"f.py").write_text("main\n"); self.git("commit","-qam","main"); self.git("push","-q","origin","main")
        (self.wt/"f.py").write_text("branch\n")
        self.assertEqual(cmd("git","-C",self.wt,"commit","-qam","branch").returncode,0)
        r=self.launch(MERGE_STUB="fail"); self.assertEqual(self.state()["outcome"],"held",r.stdout+r.stderr)
        self.assertIn("f.py",self.state()["end_reason"])
        rows=Path.home()/"Library/Logs/claude-weekly/builder-rotation.jsonl"
        self.assertNotIn(self._testMethodName,rows.read_text() if rows.exists() else "")

    def test_a_lost_row_keeps_the_end_handling(self):
        rows=Path.home()/"Library/Logs/claude-weekly/builder-rotation.jsonl"
        keep=rows.with_suffix(".kept")
        if rows.exists(): rows.rename(keep)
        rows.mkdir(parents=True)
        def back():
            rows.rmdir()
            if keep.exists(): keep.rename(rows)
        self.addCleanup(back)
        r=self.launch(CLEAN_REVIEWS="1"); self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        owner=json.loads((Path(v.git(self.wt,"rev-parse","--absolute-git-dir"))/"claude/owner.json").read_text())
        self.assertTrue(owner.get("handover"),r.stdout)

    def test_finish_only_last_fix_is_checked(self):
        self.brief.write_text("Review: finish only\n")
        self.assertEqual(cmd("git","-C",self.wt,"commit","-qam","finish only").returncode,0)
        (Path(os.environ["REGATTA_CONFIG"])/"wharf-runs/build-review-rounds").write_text("1\n")
        self.addCleanup(lambda: (Path(os.environ["REGATTA_CONFIG"])/"wharf-runs/build-review-rounds").write_text("2\n"))
        r=self.launch(CHECK_FAIL_BAD="1"); self.assertEqual(self.state()["outcome"],"clean",r.stdout+r.stderr)

    def test_finish_only_is_dispatchs_line_test(self):
        self.brief.write_text("Review:\nfinish only the docs change is wanted\n")
        self.assertEqual(cmd("git","-C",self.wt,"commit","-qam","two lines").returncode,0)
        r=self.launch(CLEAN_REVIEWS="1"); self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        self.assertIn("review",[c["mode"] for c in self.calls()])

    def test_a_fallback_preserves_hard_pins(self):
        q=importlib.machinery.SourceFileLoader("fixture_queue_pin",str(B/"dispatch-queue")).load_module()
        for pin in ({"pin_kind": "typed", "pin_why": "live system"}, {"pin_kind": "login"},
                    {"pinned_why": "unpublished worktree"}, {}):
            with self.subTest(pin=pin):
                e = dict(pin, host="buildbox", state="claimed", running_on="buildbox", claimed_by="buildbox",
                         job="vendor-job", args=["--harness", "codex", "--needs", "codex,mac"],
                         needs=["codex", "mac"], arm_need="codex", env={})
                fallback = dict(e, **q.vendor_fallback_fields(e))
                for key in ("host", "pin_kind", "pin_why", "pinned_why"):
                    self.assertEqual(fallback.get(key), e.get(key))
                self.assertEqual(fallback["state"], "queued")
                self.assertFalse(fallback["running_on"] or fallback["claimed_by"] or fallback["job"])
                self.assertEqual(fallback["needs"], ["mac"])
                self.assertIsNone(q.bad_args(fallback))
                self.assertEqual(q.eligibility(fallback, "laptop"), "pinned to buildbox")
                # The pinned builder has no Claude login: its own claim filter holds the fallback.
                self.assertIn("only entries that need codex", q.only_refusal(fallback))

    def test_dispatch_hands_the_chain_to_a_vendor_run(self):
        # the record of what run-vendor's own environment held, read by the stand-in check
        probe=self.root/"env.txt"
        check=self.root/"check-env"
        check.write_text('#!/bin/sh\nenv | grep -E "^DISPATCH_(MODE|TASK)=" > "%s"\nexit 0\n' % probe); check.chmod(0o755)
        env=self.fire_env(VENDOR_CHECK=str(check),CLEAN_REVIEWS="1")
        r=cmd(B/"dispatch","claude/laptop/build","--repo",self.repo,"--harness","codex",env=env,timeout=300)
        self.assertEqual(r.returncode,0,self.log.read_text() if self.log.exists() else r.stderr)
        self.assertIn("DISPATCH_MODE=default",probe.read_text())   # DISPATCH_TASK rides the same chain, with a skipper

    def br_record(self):
        gd=cmd("git","-C",self.wt,"rev-parse","--absolute-git-dir").stdout.strip()
        return json.loads((Path(gd)/"claude/build-review.json").read_text())

    def test_round_cap(self):
        self.assertIn("codex", (Path(os.environ["REGATTA_CONFIG"]) / "wharf-runs/only").read_text(),
                      "park runs on a vendor-only builder row")
        r=self.launch(ALWAYS_FIND="1"); self.assertNotEqual(r.returncode,0,r.stdout+r.stderr)
        state=json.loads(self.record.read_text()); self.assertEqual(state["outcome"],"cap",r.stdout+r.stderr)
        self.assertFalse(Path(os.environ["CLAUDE_AUDIT"]).exists())
        self.assertTrue(self.brief.is_file(), r.stdout + r.stderr)
        rel = self.brief.relative_to(self.wt).as_posix()
        self.assertEqual(v.git(self.wt, "show", "refs/remotes/origin/claude/laptop/build:" + rel),
                         self.brief.read_text().strip())
        self.assertEqual(state["cap_park"]["road"], "fix-round", r.stdout + r.stderr)
        loop = self.br_record()
        self.assertEqual(state["cap_park"]["ended"], loop["ended"])
        self.assertEqual(state["cap_park"]["session"], state["session"])
        self.assertIn("## Build fix round", self.brief.read_text())
        calls = [json.loads(x) for x in (self.root / "park-dispatch.calls").read_text().splitlines()]
        args = ["claude/laptop/build", "--next", "--repo", str(self.repo)]
        if not isinstance(self, AntigravityTests):
            args += ["--harness", "codex"]
        self.assertEqual(calls, [[args, "-", state["session"]]])
        self.assertEqual(r.stdout.splitlines()[-1], state["cap_park"]["line"])

    def test_cap_park_relays_and_publishes_its_item_when_the_round_cannot_start(self):
        r = self.launch(ALWAYS_FIND="1", PARK_DISPATCH_RC="2")
        state = self.state()
        self.assertEqual((r.returncode, state["outcome"], state["cap_park"]["road"]), (1, "cap", "ask"), r.stdout + r.stderr)
        self.assertIn("RELAYED TO", state["cap_park"]["line"])
        self.assertIn("D1 — Cap park", self.brief.read_text())
        self.assertTrue((self.root / "park-ask.calls").is_file())
        self.assertIn("Ask:", v.git(self.wt, "log", "-1", "--format=%B"))
        self.assertEqual(v.git(self.wt, "rev-parse", "HEAD"), v.git(self.wt, "rev-parse", "origin/claude/laptop/build"))
        self.assertFalse(state["retry_vendor"])

    def test_a_refused_push_after_an_ask_park_keeps_the_person_hold(self):
        # the landing review: the question committed by park never reached origin, so no receipt reaches the queue
        hook = self.root / "origin.git/hooks/pre-receive"
        hook.write_text('#!/bin/sh\nwhile read old new ref; do\n'
                        '  git log -1 --format=%B "$new" | grep -q "^Ask:" && exit 1\n'
                        'done\nexit 0\n')
        hook.chmod(0o755)
        r = self.launch(ALWAYS_FIND="1", PARK_DISPATCH_RC="2")
        state = self.state()
        self.assertEqual((state["outcome"], state["retry_vendor"]), ("cap", False), r.stdout + r.stderr)
        self.assertIn("cap park done; its push was refused", state["end_reason"])
        self.assertIsNone(state["cap_park"])
        self.assertEqual(self.br_record()["parked"]["road"], "ask")

    def test_a_refused_park_preserves_the_cap_without_a_failure_retry(self):
        hook = self.root / "repo/.git/hooks/pre-commit"
        hook.write_text('#!/bin/sh\n! grep -q "## Build fix round" docs/handoff/2026-11-04-build.md\n')
        hook.chmod(0o755)
        r = self.launch(ALWAYS_FIND="1")
        state = self.state()
        self.assertEqual((r.returncode, state["outcome"], state["retry_vendor"]), (1, "cap", False), r.stdout + r.stderr)
        self.assertIn("cap park: build-review park:", state["end_reason"])
        self.assertIsNone(state["cap_park"])
        self.assertEqual(self.br_record()["outcome"], "cap")

    def test_a_second_capped_run_relays_instead_of_dispatching_another_fix_round(self):
        first = self.launch(ALWAYS_FIND="1")
        self.assertEqual(self.state()["cap_park"]["road"], "fix-round", first.stdout + first.stderr)
        state = self.state()
        state["session"] += "-fix-round"
        self.record.write_text(json.dumps(state))
        r = self.launch(ALWAYS_FIND="1")
        state = self.state()
        self.assertEqual((state["outcome"], state["cap_park"]["road"]), ("cap", "ask"), r.stdout + r.stderr)
        self.assertIn("RELAYED TO", state["cap_park"]["line"])
        self.assertEqual(len((self.root / "park-dispatch.calls").read_text().splitlines()), 1)

    def test_a_refused_push_after_a_capped_end_keeps_the_cap(self):
        # the D5-A round's build review: the push of the restored brief after `end --outcome cap` fell into the run's
        # own handler, so a refused push made the capped run "failed" and lost its reason
        hook=self.root/"origin.git/hooks/pre-receive"
        hook.write_text('#!/bin/sh\nwhile read old new ref; do\n'
                        '  case "$(git log -1 --format=%s "$new")" in "Docs: restore the dispatch brief"*) exit 1;; esac\n'
                        'done\nexit 0\n')
        hook.chmod(0o755)
        r=self.launch(ALWAYS_FIND="1"); self.assertNotEqual(r.returncode,0,r.stdout+r.stderr)
        state=self.state()
        self.assertEqual(state["outcome"],"cap",r.stdout+r.stderr)
        self.assertIn("the restored brief was not pushed",state["end_reason"],r.stdout+r.stderr)
        self.assertTrue(self.brief.is_file(), r.stdout + r.stderr)
        # no park after a refused end push: its fix round's dispatch would publish past the fence (the landing review)
        self.assertIn("no cap park: the end was not pushed", state["end_reason"])
        self.assertIsNone(state["cap_park"])
        self.assertFalse((self.root / "park-dispatch.calls").exists())
        self.assertNotIn("parked", self.br_record())

    def test_a_stop_in_the_restore_push_after_a_held_end_keeps_the_held_reason(self):
        # the D5-A round's build review: a stop raised from the push of the restored brief after `end --outcome held`
        # reached the run's handler, whose second `end --outcome held` reopened the record and replaced its reason
        hook=self.root/"origin.git/hooks/pre-receive"
        mark=self.root/"stopped-once"
        hook.write_text('#!/bin/sh\nwhile read old new ref; do\n'
                        '  case "$(git log -1 --format=%%s "$new")" in "Docs: restore the dispatch brief"*)\n'
                        '    [ -e "%s" ] && exit 0\n'
                        '    : > "%s"\n'
                        # the launcher's own pid from its state (the suite's PATH stubs `ps`): a bootout mid-push
                        '    kill -TERM "$(python3 -c \'import json,sys; print(json.load(open(sys.argv[1]))["pid"])\' "%s")"\n'
                        '    sleep 3; exit 1;;\n'
                        '  esac\n'
                        'done\nexit 0\n' % (mark, mark, self.record))
        hook.chmod(0o755)
        r=self.launch(ALWAYS_FIND="1",VERIFIER_TEXT="f.py:1 — [S1] bad result\nverdict: UNVERIFIABLE\nclass: A\n"
                                                     "evidence: no probe could show it\nfix: none")
        self.assertNotEqual(r.returncode,0,r.stdout+r.stderr)
        self.assertTrue(mark.exists(), r.stdout+r.stderr)
        state=self.state()
        self.assertEqual((state["outcome"],state["stopped"]),("failed",True),r.stdout+r.stderr)
        self.assertTrue(state["end_reason"].startswith("launcher stopped by signal"),state["end_reason"])
        rec=self.br_record()
        self.assertEqual((rec["outcome"],rec["why"]),("held","an S1 remains unverifiable"),r.stdout+r.stderr)

    def test_narrow_round_finding_keeps_the_cap(self):
        r=self.launch(ALWAYS_FIND="1"); self.assertNotEqual(r.returncode,0,r.stdout+r.stderr)
        state=self.state(); self.assertEqual(state["outcome"],"cap",r.stdout+r.stderr)
        # the capped round fixed its finding with the check green: the narrow round ran, found one, and the cap stood
        self.assertEqual(state["rounds"],3)
        self.assertIn("the narrow round found 1 real",state["end_reason"])
        rec=self.br_record()
        self.assertEqual((rec["outcome"],len(rec["rounds"]),bool(rec["rounds"][2].get("narrow"))),("cap",3,True))
        self.assertNotIn("reached_by",rec)

    def test_findings_below_the_bar_end_the_loop(self):
        # review-economy S1 (D1-B): a confirmed S2 in a suite under tests/ is below the default bar, so its fix in passing
        # grants no further round, and the loop ends clean after the one round, as build-review's round would refuse a second
        r=self.launch(ALWAYS_FIND="1", VERIFIER_TEXT="tests/test_f.sh:1 — [S2] a weak case\nverdict: WRONG\nclass: B\n"
                                                     "evidence: the case passes on a wrong f\nfix: assert f")
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        state=self.state(); self.assertEqual((state["outcome"],state["rounds"]),("clean",1),r.stdout+r.stderr)
        rec=self.br_record(); rnd=rec["rounds"][0]
        self.assertEqual((rec["outcome"],len(rec["rounds"]),rnd["found"],rnd["at_bar"],rnd["wrong"],rnd["classes"]),
                         ("clean",1,1,0,1,{"B":1}))
        verifier=[c["prompt"] for c in self.calls() if "fresh verifier" in c["prompt"]]
        self.assertTrue(verifier and all("class: A|B|C|D" in p for p in verifier))
        self.assertTrue(all(p.startswith("see-verify-") for p in verifier))  # the Codex road names its verifier turn too

    def test_narrow_round_past_the_cap_ends_clean(self):
        r=self.launch(FIND_UNTIL_NARROW="1"); self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        state=self.state()
        self.assertEqual((state["outcome"],state["rounds"]),("clean",3),r.stdout+r.stderr)
        self.assertIn("narrow round",state["end_reason"])
        rec=self.br_record()
        self.assertEqual((rec["outcome"],rec["reached_by"],len(rec["rounds"])),("clean","narrow",3))
        nr=rec["rounds"][2]["narrow"]
        self.assertEqual(nr["from"],rec["rounds"][1]["reviewed"])
        self.assertEqual(state["narrow"]["from"],nr["from"])
        # its reviewers read the fix's slice alone, and no fix turn follows it
        calls=self.calls()
        narrow=[c["prompt"] for c in calls if "narrow round past the review cap" in c["prompt"]]
        self.assertEqual(len(narrow),2,[c["mode"] for c in calls])
        self.assertTrue(all("git diff %s %s" % (nr["from"],state["narrow"]["to"]) in p for p in narrow))
        self.assertEqual(calls[-1]["mode"],"review")
        self.assertFalse(Path(os.environ["CLAUDE_AUDIT"]).exists())

    def test_post_fix_green_check_at_cap_grants_the_narrow_round(self):
        cap = Path(os.environ["REGATTA_CONFIG"]) / "wharf-runs/build-review-rounds"
        old_cap = cap.read_text()
        cap.write_text("1\n")
        self.addCleanup(cap.write_text, old_cap)
        check = self.root / "check-after-fix"
        count = self.root / "check-count"
        check.write_text('#!%s\n' % sys.executable +
                         'from pathlib import Path\nimport sys\n'
                         'p = Path(__file__).with_name("check-count")\n'
                         'n = int(p.read_text()) + 1 if p.exists() else 1\np.write_text(str(n))\n'
                         'sys.exit(1 if n == 1 else 0)\n')
        check.chmod(0o755)
        r = self.launch(VENDOR_CHECK=str(check))
        self.assertEqual((r.returncode, self.state()["outcome"]), (0, "clean"), r.stdout + r.stderr)
        rec = self.br_record()
        self.assertEqual(rec["rounds"][0]["check"], "green")
        self.assertIn("narrow", rec["rounds"][1])
        self.assertEqual(count.read_text(), "2", "the narrow round runs no new check")

    def test_red_check_fixed_in_docs_after_a_clean_review_ends_clean(self):
        # below the cap a check repaired after its review records red, so build-review grants the review the tree
        # still owes; a green there with nothing found and no code moved refused it, ending `failed` (the landing review)
        r = self.launch(CLEAN_REVIEWS="1", CHECK_FAIL_ONCE=str(self.root / "checked"),
                        DOCS_FIRST_FIX=str(self.root / "docs-fix"))
        self.assertEqual((r.returncode, self.state()["outcome"]), (0, "clean"), r.stdout + r.stderr)
        self.assertEqual([x["check"] for x in self.br_record()["rounds"]], ["red", "green"])

    def test_post_fix_red_check_at_cap_cannot_grant_a_narrow_round(self):
        r = self.launch(ALWAYS_FIND="1", CHECK_RC="1")
        self.assertEqual(self.state()["outcome"], "cap", r.stdout + r.stderr)
        rounds = self.br_record()["rounds"]
        self.assertEqual([r["check"] for r in rounds], ["red", "red"])
        self.assertFalse(any(r.get("narrow") for r in rounds))

    def raised_cap_after_recording(self, docs):
        cap = Path(os.environ["REGATTA_CONFIG"]) / "wharf-runs/build-review-rounds"
        old = cap.read_text()
        self.addCleanup(cap.write_text, old)
        cap.write_text("1\n")
        driver = self.root / "raise-cap.py"
        driver.write_text('''import os, subprocess, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import vendorlib
from common import load_source
m = load_source("rv_raise_cap", Path(sys.argv[1]) / "run-vendor")
real = subprocess.run
def run(argv, *args, **kwargs):
    result = real(argv, *args, **kwargs)
    if len(argv) > 2 and str(argv[1]).endswith("/build-review") and argv[2] == "round" and result.returncode == 0:
        (Path(os.environ["REGATTA_CONFIG"]) / "wharf-runs/build-review-rounds").write_text("2\\n")
    return result
subprocess.run = run
sys.argv = ["run-vendor"] + sys.argv[2:]
sys.exit(m.main())
''')
        env = dict(os.environ, CLEAN_REVIEWS="1", CHECK_FAIL_ONCE=str(self.root / "checked"))
        if docs:
            env["DOCS_FIRST_FIX"] = str(self.root / "docs-fix")
        r = cmd(sys.executable, driver, B, self.wt, "--cli", "codex", "--record", self.record,
                "--brief", self.brief, "--effort", "xhigh", env=env)
        self.assertEqual(self.state().get("outcome"), "cap" if docs else "clean", r.stdout + r.stderr)
        self.assertEqual(self.state()["rounds"], 1 if docs else 2)

    def test_a_cap_raised_at_recording_reviews_a_code_repair(self):
        self.raised_cap_after_recording(docs=False)

    def test_a_cap_raised_at_recording_ends_cap_after_a_docs_repair(self):
        self.raised_cap_after_recording(docs=True)

    def test_narrow_round_reads_the_findings_a_wrong_fix_left(self):
        # round 2's verifier: a fix turn that changes another file than the finding's passes a review of the slice
        # alone; the narrow reviewers get the capped round's findings, see f.py still bad, and the cap stands
        r=self.launch(FIND_UNTIL_NARROW="1",FIX_ELSEWHERE="1"); self.assertNotEqual(r.returncode,0,r.stdout+r.stderr)
        state=self.state()
        self.assertEqual((state["outcome"],state["rounds"]),("cap",3),r.stdout+r.stderr)
        self.assertIn("the narrow round found 1 real",state["end_reason"])
        narrow=[c["prompt"] for c in self.calls() if "narrow round past the review cap" in c["prompt"]]
        self.assertTrue(narrow and all("f.py:1 — [S2] bad result" in p for p in narrow))

    def test_a_narrow_round_that_cannot_run_keeps_the_cap(self):
        # a narrow reviewer that answers in prose, twice: the optional round did not run, so the loop ends cap, never failed
        r=self.launch(FIND_UNTIL_NARROW="1",NARROW_PROSE="1",REFORMATTED="still prose"); self.assertNotEqual(r.returncode,0,r.stdout+r.stderr)
        state=self.state()
        self.assertEqual((state["outcome"],state["rounds"]),("cap",2),r.stdout+r.stderr)
        self.assertIn("the narrow round did not run",state["end_reason"])
        self.assertEqual(self.br_record()["outcome"],"cap")

    def test_a_signal_in_the_narrow_round_is_a_stop_not_the_cap(self):
        # a bare SIGTERM (a bootout, the lifetime watchdog: no `ending`) during the narrow round ends as every
        # other stop does: `failed` with `stopped` on the state the end row copies, so trim reads no arm's failure
        r=self.launch(FIND_UNTIL_NARROW="1",NARROW_KILL="1"); self.assertNotEqual(r.returncode,0,r.stdout+r.stderr)
        state=self.state()
        self.assertEqual((state["outcome"],state["stopped"]),("failed",True),r.stdout+r.stderr)
        self.assertTrue(state["end_reason"].startswith("launcher stopped by signal"),state["end_reason"])

    def test_a_failed_turn_is_no_stop(self):
        r=self.launch(ALWAYS_FIND="1"); state=self.state()
        self.assertEqual((state["outcome"],state["stopped"]),("cap",False),r.stdout+r.stderr)

    def test_narrow_round_off_keeps_the_cap(self):
        key=Path(os.environ["REGATTA_CONFIG"]) / "wharf-runs/build-review-narrow"
        key.write_text("off\n"); self.addCleanup(key.unlink)
        r=self.launch(FIND_UNTIL_NARROW="1"); self.assertNotEqual(r.returncode,0,r.stdout+r.stderr)
        state=self.state()
        self.assertEqual((state["outcome"],state["rounds"],state["end_reason"]),("cap",2,"build-review round cap"))
        self.assertFalse(any("narrow round past the review cap" in c["prompt"] for c in self.calls()))

    def test_lowered_live_cap_stops_before_the_next_round(self):
        launcher = importlib.machinery.SourceFileLoader("vendor_fixture_live_cap", str(B / "run-vendor")).load_module()
        cap = Path(os.environ["REGATTA_CONFIG"]) / "wharf-runs/build-review-rounds"
        cap.write_text("3\n")
        self.addCleanup(lambda: cap.write_text("2\n"))
        # this case is the full rounds' live cap: the narrow round past it has its own cases
        key = Path(os.environ["REGATTA_CONFIG"]) / "wharf-runs/build-review-narrow"
        key.write_text("off\n"); self.addCleanup(key.unlink)
        real_run = subprocess.run
        rounds = []

        def run(argv, **kw):
            result = real_run(argv, **kw)
            if argv[1:3] == [str(B / "build-review"), "round"] and result.returncode == 0:
                rounds.append(argv)
                cap.write_text("1\n")
            return result

        args = SimpleNamespace(worktree=self.wt, cli="codex", model=v.MODEL, effort="xhigh", origin="",
                               record=self.record, brief=self.brief, preflight=False, next=False, timeout=90)
        with patch.dict(os.environ, ALWAYS_FIND="1"), patch.object(launcher.subprocess, "run", side_effect=run):
            self.assertEqual(launcher.run(args), 1)
        state = self.state()
        self.assertEqual((state["outcome"], state["rounds"], state["turns"]), ("cap", 1, 2))
        self.assertEqual(state["end_reason"], "build-review round cap")
        self.assertEqual(len(rounds), 1)
        self.assertEqual([c["mode"] for c in self.calls()], ["build", "review", "review", "review", "resume"])

    def test_expired_owner_allows_a_new_run(self):
        gd = Path(v.git(self.wt, "rev-parse", "--absolute-git-dir")) / "claude"
        gd.mkdir()
        (gd / "owner.json").write_text(json.dumps({"session": "abandoned", "seen": time.time() - v.common.OWNER_TTL - 1}))
        r = self.launch(CLEAN_REVIEWS="1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(v.common.read_owner(gd)["session"], self._testMethodName)

    def test_recent_owner_refuses_a_new_run(self):
        gd = Path(v.git(self.wt, "rev-parse", "--absolute-git-dir")) / "claude"
        v.common.write_owner(gd, "other-session", "claude/laptop/build")
        r = self.launch()
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("refused for now: another session holds", r.stderr)
        self.assertFalse(self.audit.exists())
        self.assertEqual(v.common.read_owner(gd)["session"], "other-session")

    def test_launcher_lock_refuses_even_with_an_expired_owner(self):
        gd = Path(v.git(self.wt, "rev-parse", "--absolute-git-dir")) / "claude"
        gd.mkdir()
        (gd / "owner.json").write_text(json.dumps({"session": "abandoned", "seen": 0}))
        with (gd / "vendor.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            r = self.launch()
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("refused for now: another vendor launcher holds", r.stderr)
        self.assertFalse(self.audit.exists())

    def test_failure_after_start_is_vendor_failure(self):
        r=self.launch(FAIL_EXEC="1"); self.assertEqual(r.returncode,1,r.stdout+r.stderr)
        state=json.loads(self.record.read_text())
        self.assertEqual((state["agent"],state["outcome"],state["turns"]),("codex","failed",1))
        self.assertEqual((state["failure_class"],state["failure_code"]),("unknown","vendor-failed"))
        self.assertEqual(state["cost"]["openai"]["input_tokens"],10)
        self.assertFalse(Path(os.environ["CLAUDE_AUDIT"]).exists())

    def test_fetch_failure_before_any_turn_is_a_wait(self):
        # the launcher's fetch fails (origin gone): no vendor ran, so exit 4 hands the entry back; no Claude retry
        self.git("remote", "set-url", "origin", self.root / "gone.git")
        r = self.launch()
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        state = json.loads(self.record.read_text())
        self.assertEqual(state["turns"], 0)
        self.assertFalse(state["retry_claude"])
        self.assertIn("before any vendor turn", state["end_reason"])
        self.assertFalse(self.audit.exists())

    def test_sibling_topic_brief_is_no_next_brief(self):
        launcher = importlib.machinery.SourceFileLoader("vendor_fixture_launcher_sib", str(B / "run-vendor")).load_module()
        sib = self.wt / "docs/handoff/2099-01-01-other-build.md"
        sib.write_text("A sibling topic's brief.\n")
        v.git(self.wt, "add", str(sib)); v.git(self.wt, "commit", "-qm", "sibling brief")
        calls = []
        original_run = subprocess.run

        def fake_run(argv, **kw):
            if str(argv[0]) == str(B / "dispatch"):
                calls.append(argv)
                return subprocess.CompletedProcess(argv, 0)
            return original_run(argv, **kw)
        args = SimpleNamespace(worktree=self.wt, cli="codex", model=v.MODEL, effort="xhigh", origin="", coin=False,
                               record=self.record, brief=self.brief, preflight=False, next=False, timeout=90)
        with patch.dict(os.environ, {"CLEAN_REVIEWS": "1"}), patch.object(launcher.subprocess, "run", fake_run):
            self.assertEqual(launcher.run(args), 0)
        self.assertEqual(calls, [], "a later brief of a topic that ends in this one's name schedules no --next")

    def test_failed_end_frees_the_worktree(self):
        gd = Path(v.git(self.wt, "rev-parse", "--absolute-git-dir")) / "claude"
        r = self.launch(FAIL_EXEC="1"); self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIsNone(v.common.read_owner(gd), "an ended run's lock must not refuse the next fire")
        self.record.write_text(json.dumps({"session": "second", "repo": str(self.repo), "topic": "build"}))
        r = self.launch(CLEAN_REVIEWS="1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def conflict_on_main(self, name="f.py"):
        (self.wt / name).write_text("branch side\n")
        v.git(self.wt, "add", name); v.git(self.wt, "commit", "-qm", "branch edit")
        (self.repo / name).write_text("main side\n")
        self.git("add", name); self.git("commit", "-qm", "main edit"); self.git("push", "-q", "origin", "main")
        return self.git("rev-parse", "HEAD")

    def merge_calls(self):
        f = self.root / "merge.calls"
        return [json.loads(l) for l in f.read_text().splitlines()] if f.exists() else []

    def test_a_conflict_is_settled_by_a_merge_run_and_the_build_goes_on(self):
        tip = self.conflict_on_main("g.py")
        judged = self.root / "judge.calls"
        r = self.launch(CLEAN_REVIEWS="1", MERGE_STUB="resolve", MERGE_CALLS=str(self.root / "merge.calls"),
                        MERGE_JUDGE_CALLS=str(judged))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        s = self.state()
        self.assertEqual(s["outcome"], "clean", r.stdout + r.stderr)
        self.assertEqual((self.wt / "g.py").read_text(), "branch side\nmain side\n", "both sides kept")
        # S14: the Claude merge run (Sonnet) is judged by Opus before the launcher commits, after its own check
        self.assertEqual([json.loads(l) for l in judged.read_text().splitlines()],
                         [{"cli": "claude", "model": "claude-opus-5-5"}])
        row = json.loads((self.repo / ".git/claude/merge-runs.json").read_text())[-1]
        self.assertEqual((row["judge"]["verdict"], row["check"]), ("pass", "passed"))
        self.assertEqual(cmd("git", "-C", self.wt, "merge-base", "--is-ancestor", tip, "HEAD").returncode, 0)
        self.assertEqual(s["merge_runs"][-1]["outcome"], "merged")
        # the launcher, not the run, commits the merge it proved: both parents, the trailer its last line
        merged = s["merge_runs"][-1]["head"]
        self.assertEqual(len(v.git(self.wt, "rev-list", "--parents", "-n", "1", merged).split()), 3)
        self.assertEqual(v.git(self.wt, "log", "-1", "--format=%B", merged).splitlines()[-1], "Merge-run: suites passed")
        self.assertEqual(v.git(self.wt, "status", "--porcelain"), "", "its verdict file is gone")
        self.assertEqual([c["mode"] for c in self.calls()][:1], ["build"], "the build went on from the merged tip")
        [call] = self.merge_calls()
        self.assertEqual(call["argv"][3], "merge · build")
        self.assertEqual(call["merge_for"], s["session"], "the merge run's record names the build it serves")
        self.assertIsNone(call["agent"], "the merge run is no vendor session")
        self.assertNotEqual(call["owner"], s["session"], "the merge run holds the worktree's lock while it works")
        self.assertIn("merge-build", call["argv"][1].splitlines()[0], "named merge-<topic> by session_name")
        self.assertFalse(Path(os.environ["CLAUDE_AUDIT"]).exists(), "no Claude of the launcher's own")

    def test_a_second_merge_run_on_one_main_tip_is_held_by_the_cap(self):
        tip = self.conflict_on_main()
        gd = self.repo / ".git" / "claude"
        gd.mkdir(parents=True, exist_ok=True)
        (gd / "merge-runs.json").write_text(json.dumps([{"branch": "claude/laptop/build", "main": tip,
                                                          "outcome": "held", "why": "suites failed"}]))
        r = self.launch(MERGE_STUB="resolve", MERGE_CALLS=str(self.root / "merge.calls"))
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        s = self.state()
        self.assertEqual(s["outcome"], "held", r.stdout + r.stderr)
        self.assertIn("does not merge cleanly", s["end_reason"])
        self.assertIn("a merge run already ran on main %s (held: suites failed)" % tip[:9], s["end_reason"])
        self.assertEqual(self.merge_calls(), [], "the cap starts no second merge run")
        self.assertFalse(self.audit.exists())

    def test_a_merge_run_that_cannot_resolve_holds_with_its_reason(self):
        self.conflict_on_main()
        r = self.launch(MERGE_STUB="fail", MERGE_CALLS=str(self.root / "merge.calls"))
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        s = self.state()
        self.assertEqual(s["outcome"], "held", r.stdout + r.stderr)
        self.assertFalse(s["retry_claude"])
        self.assertIn("its merge run merge-build did not settle it", s["end_reason"])
        self.assertIn("the two edits of f.py contradict each other", s["end_reason"])
        self.assertEqual(s.get("hold_code"), "merge")   # park-prevention S2: MergeHeld's code
        self.assertEqual(len(self.merge_calls()), 1)
        self.assertEqual(v.git(self.wt, "status", "--porcelain"), "")
        self.assertFalse(self.audit.exists(), "no vendor turn on a tree main does not merge into")
        gd = Path(v.git(self.wt, "rev-parse", "--absolute-git-dir")) / "claude"
        self.assertEqual(v.common.read_owner(gd), None, "the lock went back to the launcher, and its end freed it")
        # the next fire on the same main tip meets the cap: one merge run per (branch, main tip)
        self.record.write_text(json.dumps({"session": "second", "repo": str(self.repo), "topic": "build"}))
        r = self.launch(MERGE_STUB="resolve", MERGE_CALLS=str(self.root / "merge.calls"))
        self.assertIn("a merge run already ran on main", self.state()["end_reason"])
        self.assertEqual(len(self.merge_calls()), 1)

    def test_a_merge_run_left_mid_merge_or_without_its_trailer_holds(self):
        for what, said in (("unfinished", "left unmerged paths"), ("commits", "committed itself"),
                           ("markers", "left conflict markers in")):
            with self.subTest(what):
                self.conflict_on_main("h-%s.py" % what)
                self.record.write_text(json.dumps({"session": what, "repo": str(self.repo), "topic": "build"}))
                before = v.git(self.wt, "rev-parse", "HEAD")
                self.launch(MERGE_STUB=what)
                self.assertEqual(self.state()["outcome"], "held")
                self.assertIn(said, self.state()["end_reason"])
                self.assertNotEqual(cmd("git", "-C", self.wt, "rev-parse", "-q", "--verify", "MERGE_HEAD").returncode, 0)
                # nothing the launcher could not prove stays on the branch, nor reaches origin
                self.assertEqual(v.git(self.wt, "rev-parse", "HEAD"), before)
                self.assertEqual(v.git(self.wt, "status", "--porcelain"), "")
                if what == "commits":
                    self.assertIn("its commit kept as refs/merge-runs/", self.state()["end_reason"])
                    self.assertTrue(v.git(self.wt, "for-each-ref", "refs/merge-runs/"), "the run's head is kept")

    # park-prevention S3 (R9, R10): a vendor hold's one Claude remedy run, its launcher run-vendor --remedy on a host
    # with a Claude login (no `wharf-runs/only` row): the run's work proved and committed by the launcher, then pushed
    def claude_row(self):
        cfg = Path(os.environ["REGATTA_CONFIG"])
        only = (cfg / "wharf-runs/only").read_text()
        (cfg / "wharf-runs/only").unlink()
        self.addCleanup((cfg / "wharf-runs/only").write_text, only)

    def origin_tip(self):
        r = cmd("git", "--git-dir", self.root / "origin.git", "rev-parse", "-q", "--verify", "refs/heads/claude/laptop/build")
        return r.stdout.strip() or None

    def remedy(self, code, **env):
        # Exercise the unreleased internals only in this scratch process. Production has no gate override.
        driver = self.root / "unreleased-remedy.py"
        driver.write_text('''import importlib.machinery, importlib.util, sys
sys.path.insert(0, sys.argv[1])
loader = importlib.machinery.SourceFileLoader("fixture_remedy", sys.argv[1] + "/run-vendor")
spec = importlib.util.spec_from_loader(loader.name, loader)
m = importlib.util.module_from_spec(spec)
loader.exec_module(m)
m.holdcode.REMEDY_READY = True
sys.argv = ["run-vendor"] + sys.argv[2:]
sys.exit(m.main())
''')
        return cmd(sys.executable, driver, B, self.wt, "--cli", "codex", "--record", self.record,
                   "--brief", self.brief, "--effort", "xhigh", "--remedy", code,
                   env=dict(os.environ, MERGE_CALLS=str(self.root / "merge.calls"), **env))

    def test_s3_remedies_are_disabled_until_s11(self):
        self.claude_row()
        before = v.git(self.wt, "rev-parse", "HEAD")
        for code in ("merge", "sandbox"):
            with self.subTest(code=code):
                r = self.launch("--remedy", code, MERGE_CALLS=str(self.root / "merge.calls"))
                self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
                self.assertIn("disabled pending queue-no-eat S11", r.stderr)
        self.assertEqual(v.git(self.wt, "rev-parse", "HEAD"), before)
        self.assertEqual(self.merge_calls(), [])
        self.assertFalse(self.audit.exists())

    def test_s3_a_merge_remedy_settles_the_conflict_and_pushes_only_after_its_proof(self):
        self.claude_row()
        tip = self.conflict_on_main("g.py")
        before = self.origin_tip()
        r = self.remedy("merge", MERGE_STUB="resolve")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        s = self.state()
        self.assertEqual((s["outcome"], s["remedy"], s.get("hold_code")), ("remedied", "merge", None), r.stdout + r.stderr)
        self.assertEqual((self.wt / "g.py").read_text(), "branch side\nmain side\n")
        head = v.git(self.wt, "rev-parse", "HEAD")
        self.assertEqual(cmd("git", "-C", self.wt, "merge-base", "--is-ancestor", tip, head).returncode, 0)
        self.assertEqual(v.git(self.wt, "log", "-1", "--format=%B", head).splitlines()[-1], "Merge-run: suites passed")
        self.assertNotEqual(self.origin_tip(), before)
        self.assertEqual(self.origin_tip(), head, "pushed once the launcher proved and committed the merge")
        [call] = self.merge_calls()
        self.assertEqual(call["merge_for"], s["session"])
        self.assertFalse(self.audit.exists(), "a remedy runs no vendor turn")
        rows = json.loads((self.repo / ".git/claude/merge-runs.json").read_text())
        self.assertEqual([r.get("remedy") for r in rows], ["merge"], "its slot is the remedy's own")

    def test_s3_a_merge_remedy_whose_run_holds_pushes_nothing_and_holds_with_its_code(self):
        self.claude_row()
        self.conflict_on_main()
        head, before = v.git(self.wt, "rev-parse", "HEAD"), self.origin_tip()
        r = self.remedy("merge", MERGE_STUB="fail")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        s = self.state()
        self.assertEqual((s["outcome"], s["hold_code"]), ("held", "merge"))
        self.assertIn("the two edits of f.py contradict each other", s["end_reason"])
        self.assertEqual((v.git(self.wt, "rev-parse", "HEAD"), self.origin_tip()), (head, before), "nothing reached origin")
        # an unfinished run, whose closing verdict says merged: its launcher judges the tree, never the line (R10)
        self.record.write_text(json.dumps({"session": "second", "repo": str(self.repo), "topic": "build"}))
        main = self.git("rev-parse", "HEAD")
        (self.repo / "f.py").write_text("main again\n")
        self.git("commit", "-qam", "main again"); self.git("push", "-q", "origin", "main")
        r = self.remedy("merge", MERGE_STUB="unfinished")
        s = self.state()
        self.assertEqual((s["outcome"], s["hold_code"]), ("held", "merge"), r.stdout + r.stderr)
        self.assertIn("left unmerged paths", s["end_reason"])
        self.assertEqual((v.git(self.wt, "rev-parse", "HEAD"), self.origin_tip()), (head, before))
        self.assertNotEqual(main, self.git("rev-parse", "HEAD"))

    def test_s3_a_clean_merge_remedy_needs_no_run(self):
        self.claude_row()
        (self.repo / "other.py").write_text("main only\n")
        self.git("add", "other.py"); self.git("commit", "-qm", "main moved"); self.git("push", "-q", "origin", "main")
        r = self.remedy("merge", MERGE_STUB="resolve")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("merged cleanly by the launcher", self.state()["end_reason"])
        self.assertEqual(self.merge_calls(), [])
        self.assertEqual(self.origin_tip(), v.git(self.wt, "rev-parse", "HEAD"))

    def test_s3_a_remedy_on_a_builder_row_is_refused_for_now(self):
        self.conflict_on_main()
        before = self.origin_tip()
        only_path = Path(os.environ["REGATTA_CONFIG"]) / "wharf-runs/only"
        orig_only = only_path.read_text()
        self.addCleanup(only_path.write_text, orig_only)
        initial = self.state()
        for content in ("codex\n", "agy\n", ""):
            with self.subTest(only=content):
                only_path.write_text(content)
                self.record.write_text(json.dumps(initial))
                r = self.remedy("merge", MERGE_STUB="resolve")
                self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
                self.assertIn("never a builder row", r.stderr)
                self.assertEqual((self.merge_calls(), self.origin_tip()), ([], before))

    def sandbox_snapshot(self, push=True, name="new.py", text="the builder's work\n"):
        """The builder's uncommitted work, saved as a snapshot commit on the branch's tip and (PUSH) on origin's wip ref."""
        (self.wt / name).write_text(text)
        v.git(self.wt, "add", name)
        tree = v.git(self.wt, "write-tree")
        snap = v.git(self.wt, "commit-tree", tree, "-p", "HEAD", "-m", "snapshot\n\nRegatta-Vendor-Snapshot: 1")
        v.git(self.wt, "reset", "-q", "--hard", "HEAD")
        if push:
            v.git(self.wt, "push", "-q", "origin", "%s:refs/wip/claude/laptop/build" % snap)
        else:
            v.git(self.wt, "update-ref", "refs/keep/unpushed", snap)
        return snap

    def test_s3_a_sandbox_remedy_starts_from_the_pushed_snapshot(self):
        self.claude_row()
        snap = self.sandbox_snapshot()
        r = self.remedy("sandbox", MERGE_STUB="resolve", DISPATCH_REMEDY_SNAP=snap)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        s = self.state()
        self.assertEqual((s["outcome"], s["remedy_snap"]), ("remedied", snap), r.stdout + r.stderr)
        head = v.git(self.wt, "rev-parse", "HEAD")
        self.assertEqual(v.git(self.wt, "show", head + ":new.py"), "the builder's work")
        self.assertEqual(v.git(self.wt, "log", "-1", "--format=%B", head).splitlines()[-1], "Merge-run: suites passed")
        self.assertEqual(self.origin_tip(), head)
        [call] = self.merge_calls()
        self.assertIn("git merge --no-ff --no-commit " + snap, call["argv"][1])

    def test_s3_a_remedy_stopped_by_a_signal_records_a_stop_never_a_hold(self):
        # round 1's review, item 5: a stop mid-merge is the queue's to hand back (vendor_end_op reads `stopped`), never
        # a failed remedy that parks the job for the owner
        self.claude_row()
        self.conflict_on_main()
        head, before = v.git(self.wt, "rev-parse", "HEAD"), self.origin_tip()
        r = self.remedy("merge", MERGE_STUB="stop")
        s = self.state()
        self.assertEqual((s["outcome"], s["stopped"], s["remedy"]), ("held", True, "merge"), r.stdout + r.stderr)
        self.assertTrue(s["end_reason"].startswith("launcher stopped by signal"), s["end_reason"])
        self.assertNotIn("hold_code", s)
        self.assertEqual((v.git(self.wt, "rev-parse", "HEAD"), self.origin_tip()), (head, before), "nothing reached origin")
        self.assertNotEqual(cmd("git", "-C", self.wt, "rev-parse", "-q", "--verify", "MERGE_HEAD").returncode, 0,
                            "the open merge is undone")
        # landing fix round: a stopped remedy's ledger row is interrupted, so its retry on the same host and tip runs
        self.record.write_text(json.dumps({"session": "retry-after-stop", "repo": str(self.repo), "topic": "build"}))
        r = self.remedy("merge", MERGE_STUB="resolve")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.state()["outcome"], "remedied", r.stdout + r.stderr)
        self.assertEqual(self.origin_tip(), v.git(self.wt, "rev-parse", "HEAD"))

    def test_s3_a_remedy_ledger_handles_live_dead_and_repeated_waits(self):
        # landing fix round: merge_run treats a remedy's own ledger row as cli=="claude" does — live launcher waits
        # (exit 4), dead/reused-pid started row retries, and repeated start refusals keep waiting instead of holding
        self.claude_row()
        tip = self.conflict_on_main("h.py")
        before = self.origin_tip()
        ledger = self.repo / ".git/claude/merge-runs.json"
        ledger.parent.mkdir(parents=True, exist_ok=True)
        initial = self.state()
        # 1. live remedy launcher: exit 4 (ForNow), nothing spent or pushed
        ledger.write_text(json.dumps([{"branch": "claude/laptop/build", "main": tip, "remedy": "merge",
                                       "session": "live-rem", "at": int(time.time()), "outcome": "started",
                                       "pid": os.getpid()}]))
        r = self.remedy("merge", MERGE_STUB="resolve")
        self.assertEqual((r.returncode, self.origin_tip()), (4, before), r.stdout + r.stderr)
        self.assertIn("may still run", r.stderr)
        self.assertEqual(self.merge_calls(), [])
        # 2. repeated start refusals past MERGE_WAITS: still exit 4 (never MergeHeld)
        ledger.write_text(json.dumps([{"branch": "claude/laptop/build", "main": tip, "remedy": "merge",
                                       "session": "wait-rem", "at": int(time.time()), "outcome": "waiting",
                                       "waits": 10}]))
        self.record.write_text(json.dumps(initial))
        r = self.remedy("merge", MERGE_STUB="")
        self.assertEqual((r.returncode, self.origin_tip()), (4, before), r.stdout + r.stderr)
        self.assertEqual(json.loads(ledger.read_text())[0]["outcome"], "waiting")
        # 3. crashed/dead-pid started row (interrupted): retried and settled cleanly
        dead = subprocess.Popen([sys.executable, "-c", ""])
        dead.wait()
        ledger.write_text(json.dumps([{"branch": "claude/laptop/build", "main": tip, "remedy": "merge",
                                       "session": "dead-rem", "at": int(time.time()), "outcome": "started",
                                       "pid": dead.pid, "pid_start": "Mon Jan 1 00:00:00 2020"}]))
        self.record.write_text(json.dumps(initial))
        r = self.remedy("merge", MERGE_STUB="resolve")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.state()["outcome"], "remedied", r.stdout + r.stderr)
        self.assertEqual(self.origin_tip(), v.git(self.wt, "rev-parse", "HEAD"))
        calls = self.merge_calls()
        self.assertEqual(len(calls), 2)
        self.assertTrue(calls[-1]["merge_live"], "MERGE_LIVE stands while the remedy's merge_run works")
        gd = Path(v.git(self.wt, "rev-parse", "--absolute-git-dir")) / "claude"
        self.assertFalse((gd / "merge-run-live").exists(), "MERGE_LIVE is cleared after merge_run exits")

    def test_s3_a_remedy_holds_on_preexisting_merge_head_without_aborting(self):
        self.claude_row()
        before = self.origin_tip()
        # Open an unrelated merge with staged work and verify remedy() holds without aborting it.
        v.git(self.wt, "branch", "other-side", "HEAD")
        (self.wt / "other.txt").write_text("unrelated staged change\n")
        v.git(self.wt, "add", "other.txt")
        other_tip = v.git(self.wt, "commit-tree", v.git(self.wt, "write-tree"), "-p", "HEAD", "-m", "other")
        v.git(self.wt, "reset", "-q", "--hard", "HEAD")
        v.git(self.wt, "merge", "--no-ff", "--no-commit", other_tip)
        self.assertEqual(cmd("git", "-C", self.wt, "rev-parse", "-q", "--verify", "MERGE_HEAD").returncode, 0)
        r = self.remedy("merge", MERGE_STUB="resolve")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        s = self.state()
        self.assertEqual((s["outcome"], s["hold_code"]), ("held", "other"), r.stdout + r.stderr)
        self.assertIn("already open", s["end_reason"])
        self.assertEqual(cmd("git", "-C", self.wt, "rev-parse", "-q", "--verify", "MERGE_HEAD").returncode, 0,
                         "pre-existing MERGE_HEAD must not be aborted")
        self.assertTrue((self.wt / "other.txt").exists(), "pre-existing merge work must stay intact")
        self.assertEqual((self.merge_calls(), self.origin_tip()), ([], before))

    def test_s3_a_remedy_refuses_unproven_ancestor_and_marks_merge_live(self):
        self.claude_row()
        tip = self.conflict_on_main("rogue.py")
        v.git(self.wt, "push", "-q", "origin", "HEAD:refs/heads/claude/laptop/build")
        v.git(self.wt, "fetch", "-q", "origin")
        before = self.origin_tip()
        head_before = v.git(self.wt, "rev-parse", "HEAD")
        gd = Path(v.git(self.wt, "rev-parse", "--absolute-git-dir")) / "claude"
        gd.mkdir(parents=True, exist_ok=True)
        # 1. live MERGE_LIVE mark makes a concurrent remedy wait (exit 4)
        (gd / "merge-run-live").write_text(json.dumps({"pid": os.getpid(), "at": int(time.time()),
                                                       "branch": "claude/laptop/build"}))
        r = self.remedy("merge", MERGE_STUB="resolve")
        self.assertEqual((r.returncode, self.origin_tip()), (4, before), r.stdout + r.stderr)
        self.assertIn("may still work", r.stderr)
        (gd / "merge-run-live").unlink()
        # 2. rogue merge commit on HEAD beside an interrupted started ledger row: holds, pushes nothing (R10)
        dead = subprocess.Popen([sys.executable, "-c", ""])
        dead.wait()
        ledger = self.repo / ".git/claude/merge-runs.json"
        ledger.parent.mkdir(parents=True, exist_ok=True)
        ledger.write_text(json.dumps([{"branch": "claude/laptop/build", "main": tip, "remedy": "merge",
                                       "session": "killed-rem", "at": int(time.time()), "outcome": "started",
                                       "pid": dead.pid}]))
        v.git(self.wt, "merge", "-s", "ours", "--no-edit", tip)
        self.record.write_text(json.dumps({"session": "retry-rogue-merge", "repo": str(self.repo), "topic": "build"}))
        r = self.remedy("merge", MERGE_STUB="resolve")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        s = self.state()
        self.assertEqual((s["outcome"], s["hold_code"]), ("held", "merge"), r.stdout + r.stderr)
        self.assertIn("unproven merge", s["end_reason"])
        self.assertEqual(self.origin_tip(), before, "rogue merge commit must never reach origin")
        # 3. rogue sandbox commit on HEAD with no merged ledger row and not on origin/<branch>: holds, pushes nothing
        v.git(self.wt, "reset", "-q", "--hard", head_before)
        ledger.write_text("[]")
        snap = self.sandbox_snapshot(name="rogue-sb.py", text="unproven\n")
        v.git(self.wt, "merge", "--no-ff", "--no-edit", snap)
        self.record.write_text(json.dumps({"session": "retry-rogue-sb", "repo": str(self.repo), "topic": "build"}))
        r = self.remedy("sandbox", MERGE_STUB="resolve", DISPATCH_REMEDY_SNAP=snap)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        s = self.state()
        self.assertEqual((s["outcome"], s["hold_code"]), ("held", "sandbox"), r.stdout + r.stderr)
        self.assertIn("unproven", s["end_reason"])
        self.assertEqual(self.origin_tip(), before, "rogue sandbox commit must never reach origin")

    def remedy_ledger(self, *rows):
        ledger = self.repo / ".git/claude/merge-runs.json"
        ledger.parent.mkdir(parents=True, exist_ok=True)
        ledger.write_text(json.dumps([dict({"branch": "claude/laptop/build", "session": "s-%d" % i,
                                            "at": int(time.time())}, **row) for i, row in enumerate(rows)]))

    def main_moves(self, name):
        """origin's main gains NAME, which merges cleanly into the branch; its tip."""
        (self.repo / name).write_text("main later\n")
        self.git("add", name); self.git("commit", "-qm", "main moved: " + name); self.git("push", "-q", "origin", "main")
        return self.git("rev-parse", "HEAD")

    def test_s3_a_remedy_holds_an_orphaned_merge_under_a_newer_main_in_any_slot(self):
        # the fix round's item 1: an orphaned session's merge of T1, then main at T2, merged by the remedy or by
        # dispatch's base merge, whatever slot its row is in: nothing reaches origin
        self.claude_row()
        t1 = self.conflict_on_main("orphan.py")
        v.git(self.wt, "push", "-q", "origin", "HEAD:refs/heads/claude/laptop/build")
        before = self.origin_tip()
        v.git(self.wt, "merge", "-s", "ours", "--no-edit", t1)   # the orphaned session committed its merge itself
        rogue = v.git(self.wt, "rev-parse", "HEAD")
        self.main_moves("later.py")
        initial = self.state()
        for slot in ("merge", None):
            for base_merged in (False, True):
                with self.subTest(slot=slot, base_merged=base_merged):
                    v.git(self.wt, "reset", "-q", "--hard", rogue)
                    self.remedy_ledger(dict({"main": t1, "outcome": "stopped"}, **({"remedy": slot} if slot else {})))
                    if base_merged:
                        v.git(self.wt, "fetch", "-q", "origin")
                        v.git(self.wt, "merge", "--no-edit", "origin/main")
                    self.record.write_text(json.dumps(initial))
                    r = self.remedy("merge", MERGE_STUB="resolve")
                    self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                    s = self.state()
                    self.assertEqual((s["outcome"], s["hold_code"]), ("held", "merge"), r.stdout + r.stderr)
                    self.assertIn("%s, a merge of main %s" % (rogue[:12], t1[:12]), s["end_reason"])
                    self.assertEqual((self.origin_tip(), self.merge_calls()), (before, []))

    def test_s3_a_remedy_passes_a_run_that_started_no_session_or_was_undone(self):
        # the fix round's item 2: a `waiting` row ran no session, and a run undone before a plain merge of its main
        # left no commit of its own; neither holds, on origin already or merged here since
        self.claude_row()
        tip = self.main_moves("plain.py")
        v.git(self.wt, "fetch", "-q", "origin")
        v.git(self.wt, "merge", "--no-edit", "origin/main")
        initial = self.state()
        rows = [{"main": tip, "outcome": "waiting", "remedy": "merge"}, {"main": tip, "outcome": "stopped"},
                {"main": tip, "outcome": "waiting", "remedy": "sandbox"}]
        for pushed in (False, True):
            with self.subTest(pushed=pushed):
                if pushed:
                    v.git(self.wt, "push", "-q", "origin", "HEAD:refs/heads/claude/laptop/build")
                self.remedy_ledger(*rows)
                self.record.write_text(json.dumps(initial))
                r = self.remedy("merge", MERGE_STUB="resolve")
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertEqual(self.state()["outcome"], "remedied", r.stdout + r.stderr)
                self.assertEqual(self.origin_tip(), v.git(self.wt, "rev-parse", "HEAD"))

    def test_s3_a_sandbox_retry_publishes_its_proven_commit_under_a_clean_base_merge(self):
        # the fix round's item 3: the remedy's proven commit H1, its push interrupted, then dispatch's base merge of a
        # newer main (H2): the retry publishes H2; a merge that changed anything beyond main's holds
        self.claude_row()
        snap = self.sandbox_snapshot(name="proven.py")
        v.git(self.wt, "merge", "--no-ff", "--no-edit", snap)
        h1 = v.git(self.wt, "rev-parse", "HEAD")
        self.remedy_ledger({"main": snap, "remedy": "sandbox", "outcome": "merged", "head": h1})
        self.main_moves("newer.py")
        v.git(self.wt, "fetch", "-q", "origin")
        initial = self.state()
        v.git(self.wt, "merge", "--no-commit", "origin/main")
        (self.wt / "extra.py").write_text("not main's\n")
        v.git(self.wt, "add", "extra.py"); v.git(self.wt, "commit", "-qm", "a merge with more than main")
        r = self.remedy("sandbox", MERGE_STUB="resolve", DISPATCH_REMEDY_SNAP=snap)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("no proven remedy merge row", self.state()["end_reason"])
        self.assertIsNone(self.origin_tip())
        v.git(self.wt, "reset", "-q", "--hard", h1)
        v.git(self.wt, "merge", "--no-edit", "origin/main")
        h2 = v.git(self.wt, "rev-parse", "HEAD")
        self.record.write_text(json.dumps(initial))
        r = self.remedy("sandbox", MERGE_STUB="resolve", DISPATCH_REMEDY_SNAP=snap)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual((self.state()["outcome"], self.origin_tip()), ("remedied", h2))
        self.assertEqual(self.merge_calls(), [], "the retry needs no Claude run")

    def test_s3_a_remedy_propagates_signal_stop_across_fetch_planmerge_and_protected_dropped(self):
        self.claude_row()
        self.conflict_on_main("sig.py")
        # Create a snapshot that deletes a tracked file so protected_dropped enters safe_names
        (self.wt / "drop.py").write_text("tracked\n")
        v.git(self.wt, "add", "drop.py")
        v.git(self.wt, "commit", "-qm", "add drop")
        v.git(self.wt, "push", "-q", "origin", "HEAD:refs/heads/claude/laptop/build")
        (self.wt / "drop.py").unlink()
        v.git(self.wt, "rm", "-q", "drop.py")
        snap_del = v.git(self.wt, "commit-tree", v.git(self.wt, "write-tree"), "-p", "HEAD",
                         "-m", "snapshot\n\nRegatta-Vendor-Snapshot: 1")
        v.git(self.wt, "reset", "-q", "--hard", "HEAD")
        v.git(self.wt, "push", "-q", "origin", "%s:refs/wip/claude/laptop/build" % snap_del)
        driver = self.root / "sig-remedy.py"
        driver.write_text('''import importlib.machinery, importlib.util, os, sys
sys.path.insert(0, sys.argv[1])
loader = importlib.machinery.SourceFileLoader("sig_remedy", sys.argv[1] + "/run-vendor")
spec = importlib.util.spec_from_loader(loader.name, loader)
m = importlib.util.module_from_spec(spec)
loader.exec_module(m)
m.holdcode.REMEDY_READY = True
where = os.environ["SIG_WHERE"]
sig = m.v.Refused("launcher stopped by signal 15")
if where == "fetch":
    real_git = m.v.git
    def fake_git(wt, *args, **kw):
        if args and args[0] == "fetch":
            raise sig
        return real_git(wt, *args, **kw)
    m.v.git = fake_git
elif where == "planmerge":
    def fake_settle(*a, **kw):
        raise sig
    m.planmerge.settle = fake_settle
elif where == "protected":
    import vendorcheckpoint
    def fake_safe(self, names):
        raise sig
    vendorcheckpoint.Checkpoints.safe_names = fake_safe
sys.argv = ["run-vendor"] + sys.argv[2:]
sys.exit(m.main())
''')
        for where, code, extra in (("fetch", "merge", {}), ("planmerge", "merge", {}),
                                   ("protected", "sandbox", {"DISPATCH_REMEDY_SNAP": snap_del})):
            with self.subTest(where=where):
                self.record.write_text(json.dumps({"session": "sig-" + where, "repo": str(self.repo), "topic": "build"}))
                r = cmd(sys.executable, driver, B, self.wt, "--cli", "codex", "--record", self.record,
                        "--brief", self.brief, "--remedy", code,
                        env=dict(os.environ, SIG_WHERE=where, MERGE_CALLS=str(self.root / "merge.calls"), **extra))
                s = self.state()
                self.assertEqual((r.returncode, s["stopped"]), (1, True), r.stdout + r.stderr)
                self.assertNotIn("hold_code", s, r.stdout + r.stderr)
                self.assertTrue(s["end_reason"].startswith("launcher stopped by signal"), s["end_reason"])
                self.assertEqual(self.merge_calls(), [], "signal stop must never start merge_run")
                self.assertNotEqual(cmd("git", "-C", self.wt, "rev-parse", "-q", "--verify", "MERGE_HEAD").returncode, 0)

    def test_s3_a_sandbox_snapshot_with_markers_under_a_non_ascii_name_holds(self):
        # Marker-shaped fixtures in the snapshot are allowed; new markers from the remedy still hold (round 2).
        self.claude_row()
        snap = self.sandbox_snapshot(name="café.md", text="<<<<<<< HEAD\nours\n=======\ntheirs\n>>>>>>> main\n")
        before = self.origin_tip()
        r = self.remedy("sandbox", MERGE_STUB="sandboxmarkers", DISPATCH_REMEDY_SNAP=snap)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        s = self.state()
        self.assertEqual((s["outcome"], s["hold_code"]), ("held", "sandbox"), r.stdout + r.stderr)
        self.assertIn("conflict markers in café.md", s["end_reason"])
        self.assertEqual(self.origin_tip(), before, "nothing reached origin")

    def test_s3_a_sandbox_remedy_keeps_marker_shaped_fixture_text_from_the_snapshot(self):
        self.claude_row()
        text = "<<<<<<< HEAD\nfixture\n=======\nfixture\n>>>>>>> main\n"
        snap = self.sandbox_snapshot(name="café.md", text=text)
        r = self.remedy("sandbox", MERGE_STUB="resolve", DISPATCH_REMEDY_SNAP=snap)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual((self.wt / "café.md").read_text(), text)
        self.assertEqual(self.origin_tip(), v.git(self.wt, "rev-parse", "HEAD"))

    def test_s3_a_sandbox_remedy_checks_markers_in_files_outside_the_snapshot(self):
        self.claude_row()
        snap = self.sandbox_snapshot()
        before = self.origin_tip()
        r = self.remedy("sandbox", MERGE_STUB="sandboxmarkers", DISPATCH_REMEDY_SNAP=snap,
                        MERGE_MARKER_PATH="new-conflict.md")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("conflict markers in new-conflict.md", self.state()["end_reason"])
        self.assertEqual(self.origin_tip(), before)

    def test_s3_an_unpushed_sandbox_snapshot_holds_with_no_run(self):
        self.claude_row()
        snap = self.sandbox_snapshot(push=False)
        before = self.origin_tip()
        r = self.remedy("sandbox", MERGE_STUB="resolve", DISPATCH_REMEDY_SNAP=snap)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        s = self.state()
        self.assertEqual((s["outcome"], s["hold_code"]), ("held", "sandbox"))
        self.assertIn("is not on origin", s["end_reason"])
        self.assertEqual((self.merge_calls(), self.origin_tip()), ([], before))

    def test_s3_a_remedy_records_its_own_pid_and_an_end_asked_mid_run_pushes_nothing(self):
        # round 2's review: dispatch-rc's end signals the record's pid, so it must be the launcher's, and an `ending`
        # written while the remedy ran is the end's reason, a stop, never overwritten by the launcher's own save
        self.claude_row()
        self.conflict_on_main()
        before = self.origin_tip()
        d = self.state(); d["pid"] = os.getpid(); self.record.write_text(json.dumps(d))
        r = self.remedy("merge", MERGE_STUB="ending", MERGE_ENDING_RECORD=str(self.record))
        s = self.state()
        self.assertEqual((s["stopped"], s["end_reason"], s["ending"]), (True, "requeued (lid)", "requeued (lid)"),
                         r.stdout + r.stderr)
        self.assertNotEqual(s["pid"], os.getpid(), "the launcher's own pid, not its caller's")
        self.assertIn("proc_start", s)
        self.assertNotIn("hold_code", s)
        self.assertEqual(self.origin_tip(), before, "nothing reached origin after the end was asked")

    def test_s3_a_snapshot_fetch_that_does_not_answer_is_a_wait_never_a_hold(self):
        # round 2's review: a blip on the refs/wip fetch spends no remedy, as one on main's fetch does not
        self.claude_row()
        snap = self.sandbox_snapshot()
        stub = self.root / "blipgit"
        stub.mkdir()
        real = shutil.which("git")
        (stub / "git").write_text('#!/bin/sh\ncase "$*" in *fetch*refs/wip/*) echo "fatal: unable to access: '
                                  'The requested URL returned error: 503" >&2; exit 128;; esac\nexec %s "$@"\n' % real)
        (stub / "git").chmod(0o755)
        before = self.origin_tip()
        r = self.remedy("sandbox", MERGE_STUB="resolve", DISPATCH_REMEDY_SNAP=snap,
                        PATH="%s:%s" % (stub, os.environ["PATH"]))
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("did not answer", r.stderr)
        self.assertEqual(self.state()["exit"], 4, "the queue hands an exit 4 back (vendor_end_op), spending nothing")
        self.assertEqual((self.merge_calls(), self.origin_tip()), ([], before))

    def test_s3_a_snapshot_fetch_timeout_leaves_the_remedy_available(self):
        self.claude_row()
        snap = self.sandbox_snapshot()
        driver = self.root / "fetch-timeout.py"
        driver.write_text('''import importlib.machinery, importlib.util, subprocess, sys
sys.path.insert(0, sys.argv[1])
loader = importlib.machinery.SourceFileLoader("timeout_remedy", sys.argv[1] + "/run-vendor")
spec = importlib.util.spec_from_loader(loader.name, loader)
m = importlib.util.module_from_spec(spec)
loader.exec_module(m)
m.holdcode.REMEDY_READY = True
real = subprocess.run
def run(argv, *args, **kw):
    if "fetch" in argv and any(str(x).startswith("+refs/wip/") for x in argv):
        raise subprocess.TimeoutExpired(argv, kw["timeout"])
    return real(argv, *args, **kw)
subprocess.run = run
sys.argv = ["run-vendor"] + sys.argv[2:]
sys.exit(m.main())
''')
        state = dict(self.state(), mode="vendor", remedy="sandbox")
        self.record.write_text(json.dumps(state))
        before = self.origin_tip()
        r = cmd(sys.executable, driver, B, self.wt, "--cli", "codex", "--record", self.record,
                "--brief", self.brief, "--remedy", "sandbox",
                env=dict(os.environ, DISPATCH_REMEDY_SNAP=snap, MERGE_CALLS=str(self.root / "merge.calls")))
        rec = self.state()
        self.assertEqual((r.returncode, rec["exit"]), (4, 4), r.stdout + r.stderr)
        self.assertIn("fetch timed out", rec["end_reason"])
        self.assertEqual((self.merge_calls(), self.origin_tip(), rec.get("turns", 0)), ([], before, 0))
        q = v.common.load_source("timeout_remedy_queue", str(B / "dispatch-queue"))
        entry = {"remedy": {"code": "sandbox", "main": "1" * 40},
                 "remedies": [{"code": "sandbox", "main": "1" * 40, "outcome": "queued"}]}
        kept = copy.deepcopy(entry)
        self.assertIsNone(q.vendor_end_op("fixture", entry, rec, str(self.repo), "laptop", "fleet:fixture"))
        self.assertEqual(entry, kept, "exit 4 makes no terminal remedy settle")
        self.assertIsNone(q.remedy_spent(entry, "sandbox", "1" * 40))
        self.record.write_text(json.dumps(state))
        r = self.remedy("sandbox", MERGE_STUB="resolve", DISPATCH_REMEDY_SNAP=snap)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_s3_a_missing_snapshot_ref_is_terminal_under_an_inherited_locale(self):
        self.claude_row()
        snap = self.sandbox_snapshot()
        stub = self.root / "localized-git"
        stub.mkdir()
        real = shutil.which("git")
        (stub / "git").write_text('#!/bin/sh\ncase "$*" in *fetch*refs/wip/*)\n'
                                  '  if [ "$LC_ALL" = C ]; then printf "%%s\\n" "fatal: couldn\x27t find remote ref refs/wip/gone" >&2;\n'
                                  '  else printf "%%s\\n" "fatal: reference distante absente" >&2; fi\n'
                                  '  exit 128;; esac\nexec %s "$@"\n' % real)
        (stub / "git").chmod(0o755)
        before = self.origin_tip()
        r = self.remedy("sandbox", MERGE_STUB="resolve", DISPATCH_REMEDY_SNAP=snap,
                        PATH="%s:%s" % (stub, os.environ["PATH"]), LC_ALL="fr_FR.UTF-8")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertEqual(self.state()["hold_code"], "sandbox", r.stdout + r.stderr)
        self.assertIn("is not on origin", self.state()["end_reason"])
        self.assertEqual((self.merge_calls(), self.origin_tip()), ([], before))

    def test_s3_a_builders_dirt_that_origin_holds_as_a_snapshot_is_spent(self):
        # round 2's review: the builder that held keeps its uncommitted work after the remedy committed it elsewhere;
        # that dirt, exactly a snapshot origin's branch holds, is reset so the arm's next fire fast-forwards
        sys.path.insert(0, str(B))
        import vendorcheckpoint as c
        (self.wt / "f.py").write_text("the builder's edit\n")
        (self.wt / "new.py").write_text("the builder's new file\n")
        head = v.git(self.wt, "rev-parse", "HEAD")
        tree = c.Checkpoints(self.wt, "codex", {}, lambda: None, recorded=True).tree(head)
        snap = v.git(self.wt, "commit-tree", tree, "-p", head, "-m", "snapshot\n\n" + c.TAG)
        merged = v.git(self.wt, "commit-tree", tree, "-p", head, "-p", snap, "-m", "the remedy's merge")
        v.git(self.wt, "push", "-q", "origin", "%s:refs/heads/claude/laptop/build" % merged)
        v.git(self.wt, "fetch", "-q", "origin")
        remote = "origin/claude/laptop/build"
        (self.wt / "extra.txt").write_text("not the snapshot's\n")
        self.assertIsNone(c.spent_dirt(self.wt, remote), "dirt the snapshot does not hold stays")
        self.assertTrue((self.wt / "extra.txt").exists())
        self.assertEqual((self.wt / "f.py").read_text(), "the builder's edit\n")
        (self.wt / "extra.txt").unlink()
        said = c.spent_dirt(self.wt, remote)
        self.assertIn("snapshot %s" % snap[:12], said or "")
        self.assertEqual(v.git(self.wt, "status", "--porcelain"), "")
        self.assertEqual(cmd("git", "-C", self.wt, "merge", "--ff-only", remote).returncode, 0)
        self.assertEqual((self.wt / "new.py").read_text(), "the builder's new file\n")

    def test_s3_a_builders_moved_file_that_origin_holds_is_spent(self):
        # fix round, round 2: a move is a deletion and a new file in the dirt, and both paths of the snapshot's diff
        import vendorcheckpoint as c
        (self.wt / "big.txt").write_text("".join("line %d of a file the builder moves\n" % i for i in range(40)))
        v.git(self.wt, "add", "big.txt"); v.git(self.wt, "commit", "-qm", "a file to move")
        head = v.git(self.wt, "rev-parse", "HEAD")
        os.rename(self.wt / "big.txt", self.wt / "moved.txt")
        with open(self.wt / "moved.txt", "a") as f:
            f.write("one more line\n")
        tree = c.Checkpoints(self.wt, "codex", {}, lambda: None, recorded=True).tree(head)
        snap = v.git(self.wt, "commit-tree", tree, "-p", head, "-m", "snapshot\n\n" + c.TAG)
        merged = v.git(self.wt, "commit-tree", tree, "-p", head, "-p", snap, "-m", "the remedy's merge")
        v.git(self.wt, "push", "-q", "origin", "%s:refs/heads/claude/laptop/build" % merged)
        v.git(self.wt, "fetch", "-q", "origin")
        self.assertIn("R", v.git(self.wt, "diff", "--name-status", head, snap), "git reads the move as a rename")
        said = c.spent_dirt(self.wt, "origin/claude/laptop/build")
        self.assertIn("snapshot %s" % snap[:12], said or "")
        self.assertEqual(v.git(self.wt, "status", "--porcelain"), "")
        self.assertEqual(cmd("git", "-C", self.wt, "merge", "--ff-only", "origin/claude/laptop/build").returncode, 0)

    def test_s3_a_builders_ignored_descendants_are_never_spent(self):
        import vendorcheckpoint as c
        item = self.wt / "item"
        item.write_text("tracked file\n")
        (self.wt / ".gitignore").write_text("item/.env\nitem/ignored/cache.bin\n")
        v.git(self.wt, "add", "item", ".gitignore")
        v.git(self.wt, "commit", "-qm", "tracked file to be restored")
        head = v.git(self.wt, "rev-parse", "HEAD")
        item.unlink()
        (item / "ignored").mkdir(parents=True)
        (item / "saved.txt").write_text("the builder's saved work\n")
        (item / ".env").write_text("ignored fixture\n")
        (item / "ignored/cache.bin").write_bytes(b"ignored nested fixture\n")
        tree = c.Checkpoints(self.wt, "codex", {}, lambda: None, recorded=True).tree(head)
        snap = v.git(self.wt, "commit-tree", tree, "-p", head, "-m", "snapshot\n\n" + c.TAG)
        merged = v.git(self.wt, "commit-tree", tree, "-p", head, "-p", snap, "-m", "the remedy's merge")
        v.git(self.wt, "push", "-q", "origin", "%s:refs/heads/claude/laptop/build" % merged)
        v.git(self.wt, "fetch", "-q", "origin")
        status = v.git(self.wt, "status", "--porcelain", "--untracked-files=all")
        index = v.git(self.wt, "diff", "--cached", "--raw")
        self.assertNotIn(".env", status)
        self.assertNotIn("cache.bin", v.git(self.wt, "ls-tree", "-r", "--name-only", snap))
        self.assertIsNone(c.spent_dirt(self.wt, "origin/claude/laptop/build"))
        self.assertEqual((item / ".env").read_text(), "ignored fixture\n")
        self.assertEqual((item / "ignored/cache.bin").read_bytes(), b"ignored nested fixture\n")
        self.assertEqual((item / "saved.txt").read_text(), "the builder's saved work\n")
        self.assertEqual(v.git(self.wt, "rev-parse", "HEAD"), head)
        self.assertEqual(v.git(self.wt, "status", "--porcelain", "--untracked-files=all"), status)
        self.assertEqual(v.git(self.wt, "diff", "--cached", "--raw"), index)

    def test_s3_spent_dirt_skips_restored_file_and_symlink_parents(self):
        import vendorcheckpoint as c
        # 1. Tracked symlink replaced by a directory holding an untracked file: reset restores the symlink,
        #    and spent_dirt must not traverse the restored symlink to delete outside files.
        outside = self.root / "outside-target"
        outside.mkdir()
        victim = outside / "bar.py"
        victim.write_text("must not be deleted\n")
        os.symlink(str(outside), self.wt / "lnk")
        v.git(self.wt, "add", "lnk")
        v.git(self.wt, "commit", "-qm", "tracked symlink")
        head = v.git(self.wt, "rev-parse", "HEAD")
        (self.wt / "lnk").unlink()
        (self.wt / "lnk").mkdir()
        (self.wt / "lnk/bar.py").write_text("builder file inside dir\n")
        (self.wt / "extra.py").write_text("another untracked file\n")
        tree = c.Checkpoints(self.wt, "codex", {}, lambda: None, recorded=True).tree(head)
        snap = v.git(self.wt, "commit-tree", tree, "-p", head, "-m", "snapshot\n\n" + c.TAG)
        merged = v.git(self.wt, "commit-tree", tree, "-p", head, "-p", snap, "-m", "the remedy's merge")
        v.git(self.wt, "push", "-q", "origin", "%s:refs/heads/claude/laptop/build" % merged)
        v.git(self.wt, "fetch", "-q", "origin")
        said = c.spent_dirt(self.wt, "origin/claude/laptop/build")
        self.assertIn("snapshot %s" % snap[:12], said or "")
        self.assertTrue((self.wt / "lnk").is_symlink(), "tracked symlink restored")
        self.assertTrue(victim.exists(), "outside symlink target file must not be deleted")
        self.assertEqual(victim.read_text(), "must not be deleted\n")
        self.assertFalse((self.wt / "extra.py").exists(), "plain untracked file cleaned")
        self.assertEqual(v.git(self.wt, "status", "--porcelain", "--untracked-files=all"), "")
        # 2. Tracked regular file replaced by a directory holding an untracked file beside another untracked file:
        #    spent_dirt must not abort on NotADirectoryError and must clean the remaining untracked file too.
        item = self.wt / "item"
        item.write_text("tracked file\n")
        v.git(self.wt, "add", "item")
        v.git(self.wt, "commit", "-qm", "tracked regular file")
        head = v.git(self.wt, "rev-parse", "HEAD")
        item.unlink()
        item.mkdir()
        (item / "saved.txt").write_text("saved inside dir\n")
        (self.wt / "z_after.py").write_text("untracked after item\n")
        (self.wt / "f.py").write_text("tracked edit\n")
        tree = c.Checkpoints(self.wt, "codex", {}, lambda: None, recorded=True).tree(head)
        snap = v.git(self.wt, "commit-tree", tree, "-p", head, "-m", "snapshot\n\n" + c.TAG)
        merged = v.git(self.wt, "commit-tree", tree, "-p", head, "-p", snap, "-m", "the remedy's merge")
        v.git(self.wt, "push", "-qf", "origin", "%s:refs/heads/claude/laptop/build" % merged)
        v.git(self.wt, "fetch", "-q", "origin")
        said = c.spent_dirt(self.wt, "origin/claude/laptop/build")
        self.assertIn("snapshot %s" % snap[:12], said or "")
        self.assertTrue(item.is_file(), "tracked regular file restored")
        self.assertFalse((self.wt / "z_after.py").exists(), "later untracked file cleaned without NotADirectoryError abort")
        self.assertEqual(v.git(self.wt, "status", "--porcelain", "--untracked-files=all"), "")

    def test_s3_a_builders_dirty_protected_file_is_never_spent(self):
        import vendorcheckpoint as c
        protected = self.wt / ".env"
        protected.write_text("tracked fixture\n")
        v.git(self.wt, "add", "-f", ".env")
        v.git(self.wt, "commit", "-qm", "tracked protected fixture")
        head = v.git(self.wt, "rev-parse", "HEAD")
        protected.write_text("unpublished fixture\n")
        (self.wt / "f.py").write_text("the builder's edit\n")
        tree = c.Checkpoints(self.wt, "codex", {}, lambda: None, recorded=True).tree(head)
        snap = v.git(self.wt, "commit-tree", tree, "-p", head, "-m", "snapshot\n\n" + c.TAG)
        merged = v.git(self.wt, "commit-tree", tree, "-p", head, "-p", snap, "-m", "the remedy's merge")
        v.git(self.wt, "push", "-q", "origin", "%s:refs/heads/claude/laptop/build" % merged)
        v.git(self.wt, "fetch", "-q", "origin")
        self.assertIsNone(c.spent_dirt(self.wt, "origin/claude/laptop/build"))
        self.assertEqual(protected.read_text(), "unpublished fixture\n")
        self.assertEqual((self.wt / "f.py").read_text(), "the builder's edit\n")
        self.assertEqual(v.git(self.wt, "rev-parse", "HEAD"), head)

    def test_s3_cleanup_preserves_a_third_version_staged_only_in_the_index(self):
        import vendorcheckpoint as c
        head = v.git(self.wt, "rev-parse", "HEAD")
        (self.wt / "f.py").write_text("staged version\n")
        v.git(self.wt, "add", "f.py")
        staged = v.git(self.wt, "write-tree")
        (self.wt / "f.py").write_text("working version\n")
        tree = c.Checkpoints(self.wt, "codex", {}, lambda: None, recorded=True).tree(head)
        snap = v.git(self.wt, "commit-tree", tree, "-p", head, "-m", "snapshot\n\n" + c.TAG)
        merged = v.git(self.wt, "commit-tree", tree, "-p", head, "-p", snap, "-m", "the remedy's merge")
        v.git(self.wt, "push", "-q", "origin", "%s:refs/heads/claude/laptop/build" % merged)
        v.git(self.wt, "fetch", "-q", "origin")
        self.assertIn("MM f.py", v.git(self.wt, "status", "--porcelain"))
        self.assertIsNone(c.spent_dirt(self.wt, "origin/claude/laptop/build"))
        self.assertEqual(v.git(self.wt, "show", "HEAD:f.py"), "start")
        self.assertEqual(v.git(self.wt, "show", ":f.py"), "staged version")
        self.assertEqual((self.wt / "f.py").read_text(), "working version\n")
        self.assertEqual(v.git(self.wt, "write-tree"), staged)
        self.assertEqual(v.git(self.wt, "rev-parse", "HEAD"), head)
        # Once the index itself holds the published tree, it is independently proved saved too.
        v.git(self.wt, "add", "f.py")
        self.assertIsNotNone(c.spent_dirt(self.wt, "origin/claude/laptop/build"))
        self.assertEqual(v.git(self.wt, "status", "--porcelain"), "")

    def test_s3_a_retry_publishes_a_remedy_committed_before_its_failed_push(self):
        self.claude_row()
        v.git(self.wt, "push", "-q", "origin", "HEAD:refs/heads/claude/laptop/build")
        before = self.origin_tip()
        (self.repo / "another.py").write_text("main side\n")
        self.git("add", "another.py"); self.git("commit", "-qm", "main moved cleanly")
        self.git("push", "-q", "origin", "main")
        stub = self.root / "push-once"
        stub.mkdir()
        real = shutil.which("git")
        (stub / "git").write_text('#!/bin/sh\ncase "$*" in *push*refs/heads/claude/laptop/build*)\n'
                                  '  echo "fixture push interrupted" >&2; exit 1;; esac\nexec %s "$@"\n' % real)
        (stub / "git").chmod(0o755)
        initial = self.state()
        r = self.remedy("merge", PATH="%s:%s" % (stub, os.environ["PATH"]))
        # a push that keeps failing is tried again here, then holds with its commit kept (fix round, rounds 1 and 2):
        # a hand-back would send the job to a host that lacks this commit
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("did not take the remedy's push after 3 tries", self.state()["end_reason"])
        head = v.git(self.wt, "rev-parse", "HEAD")
        self.assertNotEqual(head, before, "the launcher committed the clean merge before its push failed")
        self.assertEqual(self.origin_tip(), before)
        self.record.write_text(json.dumps(initial))
        r = self.remedy("merge")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.origin_tip(), head, "an unchanged HEAD still owes its publication")
        self.assertEqual(self.state()["outcome"], "remedied")
        self.assertEqual(self.merge_calls(), [], "the retry needs no Claude run")

    def test_s3_a_remedy_needs_origin_to_acknowledge_its_result(self):
        self.claude_row()
        stub = self.root / "unconfirmed-origin"
        stub.mkdir()
        real = shutil.which("git")
        (stub / "git").write_text('#!/bin/sh\ncase "$*" in *ls-remote*refs/heads/claude/laptop/build*)\n'
                                  '  exit 0;; esac\nexec %s "$@"\n' % real)
        (stub / "git").chmod(0o755)
        r = self.remedy("merge", PATH="%s:%s" % (stub, os.environ["PATH"]))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertEqual(self.state()["outcome"], "held")
        self.assertIn("origin did not confirm", self.state()["end_reason"])

    def test_s3_a_push_that_fails_once_is_tried_again_in_the_same_run(self):
        self.claude_row()
        (self.repo / "another.py").write_text("main side\n")
        self.git("add", "another.py"); self.git("commit", "-qm", "main moved cleanly")
        self.git("push", "-q", "origin", "main")
        stub, mark = self.root / "push-blip", self.root / "push-blip.done"
        stub.mkdir()
        real = shutil.which("git")
        (stub / "git").write_text('#!/bin/sh\ncase "$*" in *push*refs/heads/claude/laptop/build*)\n'
                                  '  if [ ! -e "%s" ]; then : > "%s"; echo "fixture: connection reset" >&2; exit 1; fi;; esac\n'
                                  'exec %s "$@"\n' % (mark, mark, real))
        (stub / "git").chmod(0o755)
        r = self.remedy("merge", PATH="%s:%s" % (stub, os.environ["PATH"]))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(mark.exists(), "the first push failed")
        self.assertEqual(self.state()["outcome"], "remedied")
        self.assertEqual(self.origin_tip(), v.git(self.wt, "rev-parse", "HEAD"))

    def test_s3_a_push_origin_rejects_holds(self):
        self.claude_row()
        stub = self.root / "push-rejected"
        stub.mkdir()
        real = shutil.which("git")
        (stub / "git").write_text('#!/bin/sh\ncase "$*" in *push*refs/heads/claude/laptop/build*)\n'
                                  '  echo " ! [rejected]        x -> claude/laptop/build (non-fast-forward)" >&2; exit 1;; esac\n'
                                  'exec %s "$@"\n' % real)
        (stub / "git").chmod(0o755)
        r = self.remedy("merge", PATH="%s:%s" % (stub, os.environ["PATH"]))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertEqual(self.state()["outcome"], "held")
        self.assertIn("origin rejected the remedy's push", self.state()["end_reason"])

    def test_s3_a_merge_of_main_stuck_with_no_conflict_holds_never_a_wait(self):
        # fix round, rounds 1 and 2: a file where main adds one, untracked (a merge stops on it on every claim) or
        # ignored (a merge would overwrite it with no word), holds `merge`: never a wait, never an overwrite
        self.claude_row()
        (self.repo / "other.py").write_text("main only\n")
        self.git("add", "other.py"); self.git("commit", "-qm", "main adds other.py"); self.git("push", "-q", "origin", "main")
        exclude = Path(v.git(self.wt, "rev-parse", "--git-path", "info/exclude"))
        if not exclude.is_absolute():
            exclude = self.wt / exclude
        initial = self.state()
        for ignored in (False, True):
            with self.subTest(ignored=ignored):
                self.record.write_text(json.dumps(initial))
                if ignored:
                    exclude.parent.mkdir(parents=True, exist_ok=True)
                    with open(exclude, "a") as f:
                        f.write("other.py\n")
                (self.wt / "other.py").write_text("a local file in the way\n")
                head, before = v.git(self.wt, "rev-parse", "HEAD"), self.origin_tip()
                r = self.remedy("merge", MERGE_STUB="resolve")
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                s = self.state()
                self.assertEqual((s["outcome"], s.get("hold_code")), ("held", "merge"), r.stdout + r.stderr)
                self.assertIn("stands untracked or ignored", s["end_reason"])
                self.assertEqual((self.merge_calls(), v.git(self.wt, "rev-parse", "HEAD"), self.origin_tip()),
                                 ([], head, before))
                self.assertEqual((self.wt / "other.py").read_text(), "a local file in the way\n")

    def test_s3_a_sandbox_snapshot_omitting_a_tracked_protected_path_holds(self):
        # fix round, round 1: the snapshot leaves a tracked protected file out, so merging it would delete that file
        import vendorcheckpoint as c
        self.claude_row()
        protected = self.wt / ".env"
        protected.write_text("tracked fixture\n")
        v.git(self.wt, "add", "-f", ".env")
        v.git(self.wt, "commit", "-qm", "tracked protected fixture")
        head = v.git(self.wt, "rev-parse", "HEAD")
        (self.wt / "f.py").write_text("the builder's edit\n")
        tree = c.Checkpoints(self.wt, "codex", {}, lambda: None, recorded=True).tree(head)
        snap = v.git(self.wt, "commit-tree", tree, "-p", head, "-m", "snapshot\n\n" + c.TAG)
        v.git(self.wt, "checkout", "-q", "--", "f.py")
        v.git(self.wt, "push", "-q", "origin", "%s:refs/wip/claude/laptop/build" % snap)
        before = self.origin_tip()
        r = self.remedy("sandbox", MERGE_STUB="resolve", DISPATCH_REMEDY_SNAP=snap)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        s = self.state()
        self.assertEqual((s["outcome"], s.get("hold_code")), ("held", "sandbox"), r.stdout + r.stderr)
        self.assertIn("omits a tracked protected path (.env)", s["end_reason"])
        self.assertEqual((self.merge_calls(), v.git(self.wt, "rev-parse", "HEAD"), self.origin_tip()), ([], head, before))
        self.assertEqual(protected.read_text(), "tracked fixture\n")

    def test_s3_a_protected_path_dropped_beside_a_copy_still_holds(self):
        # fix round, round 2: git reads a dropped protected path beside a similar new file as a rename, not a deletion
        import vendorcheckpoint as c
        self.claude_row()
        (self.wt / ".codex").mkdir(exist_ok=True)
        (self.wt / ".codex/config.toml").write_text("model = 'fixture'\n" * 8)
        v.git(self.wt, "add", "-f", ".codex/config.toml")
        v.git(self.wt, "commit", "-qm", "tracked protected fixture")
        head = v.git(self.wt, "rev-parse", "HEAD")
        (self.wt / "codex-config.toml").write_text("model = 'fixture'\n" * 8)
        tree = c.Checkpoints(self.wt, "codex", {}, lambda: None, recorded=True).tree(head)
        snap = v.git(self.wt, "commit-tree", tree, "-p", head, "-m", "snapshot\n\n" + c.TAG)
        (self.wt / "codex-config.toml").unlink()
        v.git(self.wt, "push", "-q", "origin", "%s:refs/wip/claude/laptop/build" % snap)
        r = self.remedy("sandbox", MERGE_STUB="resolve", DISPATCH_REMEDY_SNAP=snap)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("omits a tracked protected path (.codex/config.toml)", self.state()["end_reason"])
        self.assertEqual((self.merge_calls(), v.git(self.wt, "rev-parse", "HEAD")), ([], head))

    def test_s3_a_sandbox_remedy_judges_the_builders_work_from_the_snapshots_parent(self):
        # fix round, round 2: base_merge may move this host's HEAD past the builder's; a protected file main added
        # since is no deletion of the snapshot's, and main's files are no builder work
        self.claude_row()
        snap = self.sandbox_snapshot()
        (self.wt / ".env").write_text("tracked after the builder's fork\n")
        v.git(self.wt, "add", "-f", ".env")
        v.git(self.wt, "commit", "-qm", "main's newer protected file, merged by base_merge")
        r = self.remedy("sandbox", MERGE_STUB="resolve", DISPATCH_REMEDY_SNAP=snap)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        head = v.git(self.wt, "rev-parse", "HEAD")
        self.assertEqual(v.git(self.wt, "show", head + ":.env"), "tracked after the builder's fork")
        self.assertEqual(v.git(self.wt, "show", head + ":new.py"), "the builder's work")
        [call] = self.merge_calls()
        self.assertNotIn(".env", call["argv"][1], "main's file is no builder work in the run's prompt")

    def test_s3_a_sandbox_remedy_keeps_marker_shaped_text_main_brought_in(self):
        # fix round, round 2's review: a marker-shaped line on HEAD's side (main, by the fire's base merge) is no
        # line of the run's own, so it neither holds nor spends the remedy
        self.claude_row()
        snap = self.sandbox_snapshot()
        text = "<<<<<<< HEAD\nmain's fixture\n=======\nfixture\n>>>>>>> other\n"
        (self.wt / "doc.md").write_text(text)
        v.git(self.wt, "add", "doc.md")
        v.git(self.wt, "commit", "-qm", "main's marker-shaped fixture, merged by base_merge")
        r = self.remedy("sandbox", MERGE_STUB="resolve", DISPATCH_REMEDY_SNAP=snap)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        head = v.git(self.wt, "rev-parse", "HEAD")
        self.assertEqual(v.git(self.wt, "show", head + ":doc.md") + "\n", text)
        self.assertEqual(v.git(self.wt, "show", head + ":new.py"), "the builder's work")
        self.assertEqual(self.origin_tip(), head)

    def test_s3_a_merge_remedy_on_a_mode_torn_at_its_fire_starts_no_merge_run(self):
        # fix round, round 2's review: run()'s rule, a torn mode reads unreadable, never the hint `default`
        self.claude_row()
        self.conflict_on_main("g.py")
        d = json.loads(self.record.read_text()) if self.record.exists() else {}
        d.update(mode_unread=1)
        d.pop("task_mode", None)
        self.record.write_text(json.dumps(d))
        before = self.origin_tip()
        env = {k: val for k, val in os.environ.items() if k != "DISPATCH_MODE"}
        with patch.dict(os.environ, env, clear=True):
            r = self.remedy("merge", MERGE_STUB="resolve")
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        s = self.state()
        self.assertEqual((s["outcome"], s.get("hold_code")), ("held", "merge"), r.stdout + r.stderr)
        self.assertEqual(self.merge_calls(), [], "no merge run on a mode that did not read")
        self.assertEqual(self.origin_tip(), before)

    def test_s3_the_arms_run_after_a_remedy_names_it_on_its_rotation_row(self):
        d = self.state(); d["remedied_by"] = "merge:sess-rem"; self.record.write_text(json.dumps(d))
        r = self.launch(CLEAN_REVIEWS="1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        rows = [json.loads(l) for l in (Path.home() / "Library/Logs/claude-weekly/builder-rotation.jsonl").read_text().splitlines()]
        row = next(x for x in rows if x["session"] == self._testMethodName and x["primary"] == str(self.repo))
        self.assertEqual((row["agent"], row["remedied_by"]), ("codex", "merge:sess-rem"), "R11: both runs named")

    def test_s3_a_branch_naming_a_confidential_scope_falls_back_at_preflight(self):
        reg = Path(os.environ["CLAUDE_REPOS_JSON"])
        old = reg.read_text() if reg.exists() else None
        self.addCleanup(lambda: reg.write_text(old) if old is not None else reg.unlink())
        reg.write_text(json.dumps({"repos": {}, "scopes": {"open": {"repos": ["*"]},
                                                           "qz-sealed": {"repos": [], "confidential": True}}}))
        v.git(self.wt, "checkout", "-q", "-b", "claude/laptop/qz-sealed-sync")
        r = self.launch("--preflight", "--coin")
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIn("the branch's name holds a confidential scope's name", r.stderr)
        self.assertNotIn("qz-sealed", r.stderr.splitlines()[-1].replace("claude/laptop/qz-sealed-sync", ""))
        self.assertFalse(self.audit.exists(), "no vendor turn reads it")
        reg.write_text("{torn")   # a registry that does not read: no vendor turn either (the fence's fallback, or a wait)
        r = self.launch("--preflight", "--coin")
        self.assertIn(r.returncode, (3, 4), r.stdout + r.stderr)
        self.assertFalse(self.audit.exists())

    def module_conflict(self):
        """A conflict in modules/m/x.py, whose module suite passes only on a merge that keeps both sides, and a check
        stand-in that runs a suite on `--only` (the merge turn's call) and passes the build's own check. (main's tip)"""
        suite = self.repo / "modules/m/tests/check.sh"
        suite.parent.mkdir(parents=True)
        suite.write_text('grep -q "branch side" modules/m/x.py && grep -q "main side" modules/m/x.py\n')
        (self.repo / "modules/m/x.py").write_text("start\n")
        self.git("add", "modules"); self.git("commit", "-qm", "module m"); self.git("push", "-q", "origin", "main")
        v.git(self.wt, "merge", "--no-edit", "main")
        check = self.root / "check-only"
        check.write_text('#!/bin/sh\nif [ "$2" = --only ]; then echo "$3" >> "%s/only.calls"; cd "$1" && exec sh -c "$3"; fi\n'
                         'exit 0\n' % self.root)
        check.chmod(0o755)
        self.only_check = str(check)
        return VendorTests.conflict_on_main(self, "modules/m/x.py")

    def builder_turn_resolves(self, effort_key="effort"):
        # D1-B: on a builder row (`wharf-runs/only` names the arm, as on every vendor build's host) the merge run is one
        # fresh turn of the builder's own CLI and model on the launcher's open merge; the launcher stages and proves
        # it, commits it, and the build goes on from the merged tip
        tip = VendorTests.module_conflict(self)
        judged = self.root / "judge.calls"
        r = self.launch(CLEAN_REVIEWS="1", VENDOR_MERGE_RUN="", VENDOR_CHECK=self.only_check, MERGE_TURN="resolve",
                        MERGE_CALLS=str(self.root / "merge.calls"), MERGE_JUDGE_CALLS=str(judged))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        s = json.loads(self.record.read_text())
        self.assertEqual(s["outcome"], "clean", r.stdout + r.stderr)
        self.assertEqual((self.wt / "modules/m/x.py").read_text(), "branch side\nmain side\n", "both sides kept")
        self.assertEqual(cmd("git", "-C", self.wt, "merge-base", "--is-ancestor", tip, "HEAD").returncode, 0)
        merged = s["merge_runs"][-1]
        self.assertEqual(merged["outcome"], "merged", merged)
        self.assertEqual(len(v.git(self.wt, "rev-list", "--parents", "-n", "1", merged["head"]).split()), 3)
        self.assertEqual(v.git(self.wt, "log", "-1", "--format=%B", merged["head"]).splitlines()[-1],
                         "Merge-run: suites passed")
        self.assertEqual(v.git(self.wt, "status", "--porcelain"), "", "its verdict file is gone")
        audit = [json.loads(l) for l in self.audit.read_text().splitlines()]
        self.assertEqual([c["mode"] for c in audit][:2], ["merge", "build"],
                         "one merge turn, then the build from the merged tip in a conversation of its own")
        self.assertEqual(audit[0][effort_key], audit[1][effort_key], "the build's own model and effort")
        self.assertIn("--only 'bash modules/m/tests/check.sh'", audit[0]["prompt"])
        self.assertEqual((self.root / "only.calls").read_text(), "bash modules/m/tests/check.sh\n" * 2,
                         "the turn ran the conflicted module's suite through check --only, then the launcher did")
        # S14: a builder row's merge is judged by the other vendor's CLI and model, never a Claude
        other = "codex" if isinstance(self, AntigravityTests) else "antigravity"
        self.assertEqual([json.loads(l) for l in judged.read_text().splitlines()],
                         [{"cli": other, "model": v.model_for(other)}])
        row = json.loads((self.repo / ".git/claude/merge-runs.json").read_text())[-1]
        self.assertEqual((row["outcome"], row["judge"]["verdict"], row["check"]), ("merged", "pass", "passed"))
        self.assertEqual(s.get("merge_turns"), 1)
        self.assertEqual(VendorTests.merge_calls(self), [], "no dispatch, no Claude: the builder has no Claude login")
        self.assertFalse(Path(os.environ["CLAUDE_AUDIT"]).exists())
        remote = cmd("git", "ls-remote", self.root / "origin.git", "refs/heads/claude/laptop/build").stdout.split()
        # the preparation curates the merge into one commit on main (overhead-s7): its content reaches origin, forked
        # from the main it merged
        self.assertEqual(cmd("git", "-C", self.wt, "merge-base", "--is-ancestor", tip, remote[0]).returncode,
                         0, "the proven merge reached origin with the build")
        self.assertEqual(v.git(self.wt, "diff", merged["head"], remote[0], "--", "modules/m/x.py"), "",
                         "the proven merge reached origin with the build")
        return s

    def test_a_builder_rows_conflict_is_resolved_by_its_own_codex_turn(self):
        self.builder_turn_resolves()

    def test_a_merge_turn_that_plants_a_hook_taints_the_run(self):
        self.module_conflict()
        before = cmd("git", "ls-remote", self.root / "origin.git", "refs/heads/claude/laptop/build").stdout
        r = self.launch(VENDOR_MERGE_RUN="", VENDOR_CHECK=self.only_check, MERGE_TURN="resolve", MERGE_PLANT_HOOK="1")
        s = self.state()
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(s["checkpoint_unsafe"], s)
        self.assertIn("the turn changed git's code-running config or hooks", s["end_reason"])
        self.assertEqual([c["mode"] for c in self.calls()], ["merge"])
        remote = cmd("git", "ls-remote", self.root / "origin.git", "refs/heads/claude/laptop/build").stdout
        self.assertEqual(remote, before, "a tainted merge must publish nothing")

    # queue-no-eat S14 (the owner's D2): one judged merge road for every builder. The pairing, per row kind
    def test_the_merge_judge_is_another_model_on_every_row_kind(self):
        launcher = importlib.machinery.SourceFileLoader("vendor_fixture_judges", str(B / "run-vendor")).load_module()
        j = launcher.merge_judge_for
        both = {"codex", "agy"}
        # a Claude row: dispatch's Claude merge run (Sonnet), whatever the build's CLI, judged by Opus
        for cli in ("claude", "codex", "antigravity"):
            self.assertEqual(j(cli, None, False, features=set()), ("claude", "claude-opus-5-5", None), cli)
        # a builder row: its own CLI resolves, the other vendor's judges, never a Claude (vendor builders are Claude-free)
        self.assertEqual(j("codex", None, True, features=both), ("antigravity", v.model_for("antigravity"), None))
        self.assertEqual(j("antigravity", None, True, features=both), ("codex", v.model_for("codex"), None))
        # no other model this host declares, or the judge's model the resolver's own: no judge, so the merge holds
        for cli, model, features in (("codex", None, {"codex"}), ("antigravity", None, {"agy"}),
                                     ("codex", v.model_for("antigravity"), both)):
            jcli, jmodel, why = j(cli, model, True, features=features)
            self.assertEqual((jcli, jmodel), (None, None), (cli, features))
            self.assertIn("the merge holds", why)
        self.assertEqual(set(launcher.MERGE_JUDGES), {"claude", *v.CLIS}, "a row per resolver the launcher may meet")
        self.assertTrue(all(jc != r for r, judges in launcher.MERGE_JUDGES.items() for jc, _ in judges if r != "claude"))
        self.assertTrue(all(jc != "claude" for r in v.CLIS for jc, _ in launcher.MERGE_JUDGES[r]))

    def builder_judge_holds(self):
        # a judge that does not pass holds the merge: undone, parked as a merge hold, and the tip's one merge run spent
        VendorTests.module_conflict(self)
        before = v.git(self.wt, "rev-parse", "HEAD")
        judged = self.root / "judge.calls"
        r = self.launch(CLEAN_REVIEWS="1", VENDOR_MERGE_RUN="", VENDOR_CHECK=self.only_check, MERGE_TURN="resolve",
                        MERGE_JUDGE="fail", MERGE_JUDGE_CALLS=str(judged))
        s = json.loads(self.record.read_text())
        self.assertEqual((r.returncode, s["outcome"], s.get("hold_code")), (1, "held", "merge"), r.stdout + r.stderr)
        other = "codex" if isinstance(self, AntigravityTests) else "antigravity"
        self.assertIn("the judge (%s, %s) did not pass the merge (fail)" % (other, v.model_for(other)), s["end_reason"])
        self.assertEqual(v.git(self.wt, "rev-parse", "HEAD"), before, "nothing the judge held reached the branch")
        self.assertEqual(v.git(self.wt, "status", "--porcelain"), "")
        self.assertNotEqual(cmd("git", "-C", self.wt, "rev-parse", "-q", "--verify", "MERGE_HEAD").returncode, 0)
        self.assertEqual([c["mode"] for c in VendorTests.calls(self)], ["merge"], "no build on a held merge")
        [row] = json.loads((self.repo / ".git/claude/merge-runs.json").read_text())
        self.assertEqual((row["outcome"], row["judge"]["verdict"], row["judge"]["cli"]), ("held", "fail", other))
        remote = cmd("git", "ls-remote", self.root / "origin.git", "refs/heads/claude/laptop/build").stdout.split()
        self.assertEqual(remote[:1], [before], "no held merge reached origin")
        # the next fire on the same main tip earns no second try, judged or not
        self.record.write_text(json.dumps({"session": "second", "repo": str(self.repo), "topic": "build"}))
        self.launch(CLEAN_REVIEWS="1", VENDOR_MERGE_RUN="", VENDOR_CHECK=self.only_check, MERGE_TURN="resolve",
                    MERGE_JUDGE_CALLS=str(judged))
        self.assertIn("a merge run already ran on main", json.loads(self.record.read_text())["end_reason"])
        self.assertEqual([c["mode"] for c in VendorTests.calls(self)], ["merge"])
        self.assertEqual(len(judged.read_text().splitlines()), 1)

    def builder_no_judge_holds(self):
        # this host declares no other vendor (the fixture's features name the build's CLI alone) and no stand-in
        # answers: no model may judge the builder's merge, so no merge turn is paid for and the build holds
        VendorTests.module_conflict(self)
        before = v.git(self.wt, "rev-parse", "HEAD")
        r = self.launch(CLEAN_REVIEWS="1", VENDOR_MERGE_RUN="", VENDOR_CHECK=self.only_check, MERGE_TURN="resolve",
                        VENDOR_MERGE_JUDGE="")
        s = json.loads(self.record.read_text())
        self.assertEqual((r.returncode, s["outcome"], s.get("hold_code")), (1, "held", "merge"), r.stdout + r.stderr)
        self.assertIn("may judge a merge on this row: the merge holds", s["end_reason"])
        self.assertFalse(self.audit.exists() and [c for c in VendorTests.calls(self) if c["mode"] == "merge"],
                         "no merge turn")
        self.assertEqual(v.git(self.wt, "rev-parse", "HEAD"), before)
        self.assertEqual(v.git(self.wt, "status", "--porcelain"), "")

    def test_a_builder_rows_merge_its_judge_fails_holds_with_no_second_run(self):
        VendorTests.builder_judge_holds(self)

    def test_a_builder_rows_merge_no_other_model_may_judge_holds(self):
        VendorTests.builder_no_judge_holds(self)

    def test_a_merge_run_its_judge_fails_is_held_and_spent(self):
        self.conflict_on_main("g.py")
        before = v.git(self.wt, "rev-parse", "HEAD")
        r = self.launch(MERGE_STUB="resolve", MERGE_CALLS=str(self.root / "merge.calls"), MERGE_JUDGE="fail")
        s = self.state()
        self.assertEqual((r.returncode, s["outcome"], s.get("hold_code")), (1, "held", "merge"), r.stdout + r.stderr)
        self.assertIn("the judge (claude, claude-opus-5-5) did not pass the merge (fail)", s["end_reason"])
        self.assertEqual(v.git(self.wt, "rev-parse", "HEAD"), before)
        self.assertEqual(v.git(self.wt, "status", "--porcelain"), "")
        self.record.write_text(json.dumps({"session": "second", "repo": str(self.repo), "topic": "build"}))
        self.launch(MERGE_STUB="resolve", MERGE_CALLS=str(self.root / "merge.calls"))
        self.assertIn("a merge run already ran on main", self.state()["end_reason"])
        self.assertEqual(len([c for c in self.merge_calls() if "argv" in c]), 1, "a held merge earns no second run")

    def test_a_merge_run_whose_judge_gives_no_result_waits_unspent(self):
        # the judge's CLI failed: the host's end, never a hold. The merge is undone, the ledger row `unjudged`, and the
        # next fire on the same main tip runs and judges again
        self.conflict_on_main("g.py")
        before = v.git(self.wt, "rev-parse", "HEAD")
        r = self.launch(MERGE_STUB="resolve", MERGE_CALLS=str(self.root / "merge.calls"), MERGE_JUDGE="crash")
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("gave no result", self.state()["end_reason"])
        self.assertEqual(v.git(self.wt, "rev-parse", "HEAD"), before)
        self.assertEqual(v.git(self.wt, "status", "--porcelain"), "")
        rows = json.loads((self.repo / ".git/claude/merge-runs.json").read_text())
        self.assertEqual([r["outcome"] for r in rows], ["unjudged"])
        self.record.write_text(json.dumps({"session": "second", "repo": str(self.repo), "topic": "build"}))
        r = self.launch(CLEAN_REVIEWS="1", MERGE_STUB="resolve", MERGE_CALLS=str(self.root / "merge.calls"))
        self.assertEqual(self.state()["outcome"], "clean", r.stdout + r.stderr)
        self.assertEqual(len([c for c in self.merge_calls() if "argv" in c]), 2)

    def test_a_merge_the_launchers_check_fails_is_held_unjudged(self):
        self.conflict_on_main("g.py")
        before = v.git(self.wt, "rev-parse", "HEAD")
        judged = self.root / "judge.calls"
        r = self.launch(MERGE_STUB="resolve", CHECK_RC="1", MERGE_JUDGE_CALLS=str(judged))
        s = self.state()
        self.assertEqual((r.returncode, s["outcome"]), (1, "held"), r.stdout + r.stderr)
        self.assertIn("the launcher's check did not pass (exit 1", s["end_reason"])
        self.assertFalse(judged.exists(), "a merge whose check failed is never put to the judge")
        self.assertEqual(v.git(self.wt, "rev-parse", "HEAD"), before)

    # queue-no-eat S14, fix round 2 (the review of the judged road)
    def ledger(self):
        f = self.repo / ".git/claude/merge-runs.json"
        return json.loads(f.read_text()) if f.exists() else []

    def test_the_claude_judge_asks_on_the_merge_runs_own_login(self):
        # finding 2: the judge asks on the login dispatch picked for the merge run (its run record's config_dir), never
        # the one the launcher inherited, whose credential goes first; remedy_stub's login mode says which it met
        self.conflict_on_main("g.py")
        picked, inherited = self.root / "login-picked", self.root / "login-inherited"
        picked.mkdir(); inherited.mkdir()
        r = self.launch(CLEAN_REVIEWS="1", MERGE_STUB="resolve", VENDOR_MERGE_JUDGE="", STUB_JUDGE="login",
                        REMEDY_CLAUDE=str(Path(__file__).resolve().parent / "remedy_stub.py"),
                        MERGE_RUN_CONFIG_DIR=str(picked), CLAUDE_CONFIG_DIR=str(inherited),
                        CLAUDE_CODE_OAUTH_TOKEN="old")
        row = self.ledger()[-1]
        self.assertEqual((row["outcome"], row["judge"]["cli"]), ("merged", "claude"), r.stdout + r.stderr)
        self.assertEqual(row["judge"]["why"], "login %s token no" % picked, "the merge run's login, no inherited token")

    def test_no_writes_wall_for_the_claude_judge_spends_nothing(self):
        # finding 4: where no writes wall can be raised for the Claude judge's turn, no resolver is paid: the host's
        # (a vendor build waits, exit 4; dispatch's start road reads run-vendor's exit 3), the tip unspent
        self.conflict_on_main("g.py")
        before = v.git(self.wt, "rev-parse", "HEAD")
        r = self.launch(MERGE_STUB="resolve", MERGE_CALLS=str(self.root / "merge.calls"), VENDOR_MERGE_JUDGE="",
                        REMEDY_NO_WALL="fixture: Landlock below ABI 3")
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("no writes wall here for its judge's turn (fixture: Landlock below ABI 3)", self.state()["end_reason"])
        self.assertEqual(self.merge_calls(), [], "no resolver paid")
        self.assertEqual(self.ledger(), [], "the tip's one merge run unspent")
        self.assertEqual(v.git(self.wt, "rev-parse", "HEAD"), before)

    def test_a_check_with_no_time_left_is_the_hosts_never_a_hold(self):
        # finding 5: the launcher's check that cannot finish here (no time left, its own time-out) is no word on the
        # merge: undone, `unjudged`, the judge never asked
        self.conflict_on_main("g.py")
        before = v.git(self.wt, "rev-parse", "HEAD")
        judged = self.root / "judge.calls"
        r = self.launch(MERGE_STUB="resolve", MERGE_CALLS=str(self.root / "merge.calls"), VENDOR_MERGE_CHECK_MAX="1",
                        MERGE_JUDGE_CALLS=str(judged))
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("no time left for the launcher's check", self.state()["end_reason"])
        self.assertEqual([x["outcome"] for x in self.ledger()], ["unjudged"])
        self.assertFalse(judged.exists())
        self.assertEqual(v.git(self.wt, "rev-parse", "HEAD"), before)

    def test_a_tip_its_judge_never_answered_holds_before_another_run(self):
        # a judge with no result runs again, never without end: after MERGE_JUDGE_LOSSES on one main tip it holds
        tip = self.conflict_on_main("g.py")
        gd = self.repo / ".git" / "claude"
        gd.mkdir(parents=True, exist_ok=True)
        (gd / "merge-runs.json").write_text(json.dumps([{"branch": "claude/laptop/build", "main": tip,
                                                          "outcome": "unjudged", "why": "no result (fixture)"}] * 3))
        r = self.launch(MERGE_STUB="resolve", MERGE_CALLS=str(self.root / "merge.calls"))
        s = self.state()
        self.assertEqual((s["outcome"], s.get("hold_code")), ("held", "merge"), r.stdout + r.stderr)
        self.assertIn("were not judged 3 times", s["end_reason"])
        self.assertEqual(self.merge_calls(), [], "no fourth resolver")

    def test_the_vendor_judges_input_caps(self):
        # finding 3: each vendor CLI's cap is its message limit; agy's counts the JSON line it is sent in
        many = "\n" * 40000
        self.assertEqual((v.prompt_cap("codex")[1](many), v.prompt_cap("antigravity")[1](many)), (True, False))
        self.assertTrue(v.prompt_cap("antigravity")[1]("x" * 1000))
        self.assertFalse(v.prompt_cap("codex")[1]("x" * (v.MESSAGE_CAP + 1)))

    def test_a_builder_rows_merge_past_its_judges_cap_holds_before_its_turn(self):
        # finding 3: main's and the branch's diffs on a path both changed are past the agy judge's 64 KiB: no judge is
        # possible for any merge of them, so no merge turn is paid for (never a turn that fails, then another)
        (self.wt / "big.py").write_text("branch side\n")
        v.git(self.wt, "add", "big.py"); v.git(self.wt, "commit", "-qm", "branch edit")
        (self.repo / "big.py").write_text("".join("main line %d of a long change\n" % i for i in range(2500)))
        self.git("add", "big.py"); self.git("commit", "-qm", "main edit"); self.git("push", "-q", "origin", "main")
        before = v.git(self.wt, "rev-parse", "HEAD")
        judged = self.root / "judge.calls"
        r = self.launch(CLEAN_REVIEWS="1", VENDOR_MERGE_RUN="", MERGE_TURN="resolve", MERGE_JUDGE_CALLS=str(judged))
        s = json.loads(self.record.read_text())
        self.assertEqual((s["outcome"], s.get("hold_code")), ("held", "merge"), r.stdout + r.stderr)
        self.assertIn("no judge is possible (antigravity", s["end_reason"])
        self.assertFalse(self.audit.exists() and [c for c in self.calls() if c["mode"] == "merge"], "no merge turn")
        self.assertFalse(judged.exists())
        self.assertEqual(self.ledger(), [])
        self.assertEqual(v.git(self.wt, "rev-parse", "HEAD"), before)

    def test_a_builder_rows_real_agy_judge_not_ready_holds_before_its_turn(self):
        # findings 6 and 7: with no stand-in, this host declaring both CLIs, a codex builder's judge is a real agy
        # turn, asked its pre-flight before the merge turn is paid; here agy is not installed, so the merge holds
        p = Path(os.environ["REGATTA_CONFIG"]) / "wharf-runs/features"
        text = p.read_text()
        self.addCleanup(p.write_text, text)
        p.write_text("laptop:codex,agy\n")
        VendorTests.module_conflict(self)
        before = v.git(self.wt, "rev-parse", "HEAD")
        r = self.launch(CLEAN_REVIEWS="1", VENDOR_MERGE_RUN="", VENDOR_CHECK=self.only_check, MERGE_TURN="resolve",
                        VENDOR_MERGE_JUDGE="")
        s = json.loads(self.record.read_text())
        self.assertEqual((s["outcome"], s.get("hold_code")), ("held", "merge"), r.stdout + r.stderr)
        self.assertIn("its judge (antigravity, %s) is not ready here" % v.model_for("antigravity"), s["end_reason"])
        self.assertFalse(self.audit.exists() and [c for c in self.calls() if c["mode"] == "merge"], "no merge turn")
        self.assertEqual(v.git(self.wt, "rev-parse", "HEAD"), before)

    def nontext_conflict(self, kind, suffix):
        """Real non-text and attributed text conflicts, with literal path names."""
        path = "conflict [%s-%s].dat" % (kind, suffix)
        binary = kind in ("binary", "add-binary")
        attribute = {"merge-unset": "-merge", "merge-binary": "merge=binary",
                     "markers": "conflict-marker-size=10"}.get(kind)
        if attribute:
            (self.repo / ".gitattributes").write_text("*.dat " + attribute + "\n")
            self.git("add", ".gitattributes")
        if kind != "add-binary":
            if kind == "symlink":
                (self.repo / path).symlink_to("base-target")
            else:
                (self.repo / path).write_bytes(b"\0base\n" if binary else b"base\n")
            self.git("add", path); self.git("commit", "-qm", "base for conflict")
            self.git("push", "-q", "origin", "main")
            v.git(self.wt, "merge", "--no-edit", "main")
        if kind == "delete-modify":
            v.git(self.wt, "--literal-pathspecs", "rm", "--", path)
        else:
            if kind == "symlink":
                (self.wt / path).unlink(); (self.wt / path).symlink_to("branch-target")
            else:
                (self.wt / path).write_bytes(b"\0branch\n" if binary else b"branch\n")
            v.git(self.wt, "--literal-pathspecs", "add", "--", path)
        v.git(self.wt, "commit", "-qm", "branch conflict")
        if kind == "modify-delete":
            self.git("--literal-pathspecs", "rm", "--", path)
        else:
            if kind == "symlink":
                (self.repo / path).unlink(); (self.repo / path).symlink_to("main-target")
            else:
                (self.repo / path).write_bytes(b"\0main\n" if binary else b"main\n")
            self.git("--literal-pathspecs", "add", "--", path)
        self.git("commit", "-qm", "main conflict"); self.git("push", "-q", "origin", "main")
        return path, self.git("rev-parse", "HEAD")

    def nontext_launch(self, **env):
        if isinstance(self, AntigravityTests):
            return self.launch(**env)   # agy's fixture supplies its own builder wall
        # Only the merge resolution is under test here; LinuxCodexWallTests exercises the installed-user wall.
        boot = "import runpy,sys; sys.path.insert(0,sys.argv[1]); import vendorlib as v; " \
               "v.agybuild.builder_wall=lambda *a: None; sys.argv=sys.argv[2:]; runpy.run_path(sys.argv[0],run_name='__main__')"
        return cmd(sys.executable, "-c", boot, B, B / "run-vendor", self.wt, "--cli", "codex", "--record", self.record,
                   "--brief", self.brief, "--effort", "xhigh", env=dict(os.environ, **env))

    def nontext_held(self, kind):
        path, _ = VendorTests.nontext_conflict(self, kind, "held")
        before = v.git(self.wt, "rev-parse", "HEAD")
        r = VendorTests.nontext_launch(self, VENDOR_MERGE_RUN="", MERGE_TURN="untouched", CLEAN_REVIEWS="1")
        s = json.loads(self.record.read_text())
        self.assertEqual((r.returncode, s["outcome"]), (1, "held"), r.stdout + r.stderr)
        self.assertIn("non-text conflicts unchanged: " + path, s["end_reason"])
        self.assertEqual([c["mode"] for c in VendorTests.calls(self)], ["merge"])
        self.assertEqual(v.git(self.wt, "rev-parse", "HEAD"), before)
        self.assertEqual(v.git(self.wt, "status", "--porcelain"), "")
        self.assertNotEqual(cmd("git", "-C", self.wt, "rev-parse", "-q", "--verify", "MERGE_HEAD").returncode, 0)
        remote = cmd("git", "ls-remote", self.root / "origin.git", "refs/heads/claude/laptop/build").stdout.split()
        self.assertEqual(remote[:1], [before], "no unproven merge reached origin")

    def nontext_settled(self, kind):
        path, tip = VendorTests.nontext_conflict(self, kind, "settled")
        r = VendorTests.nontext_launch(self, VENDOR_MERGE_RUN="", MERGE_TURN="settle-nontext", CLEAN_REVIEWS="1")
        s = json.loads(self.record.read_text())
        self.assertEqual((r.returncode, s["outcome"]), (0, "clean"), r.stdout + r.stderr)
        merged = s["merge_runs"][-1]
        self.assertEqual(merged["outcome"], "merged")
        self.assertEqual(cmd("git", "-C", self.wt, "merge-base", "--is-ancestor", tip, merged["head"]).returncode, 0)
        if kind in ("delete-modify", "modify-delete"):
            self.assertFalse((self.wt / path).exists(), "the turn chose deletion")
        else:
            self.assertEqual((self.wt / path).read_bytes(), b"\0branch\n\0main\n")
        self.assertEqual(v.git(self.wt, "status", "--porcelain"), "")

    def test_untouched_nontext_binary_holds(self):
        VendorTests.nontext_held(self, "binary")

    def test_untouched_nontext_delete_modify_holds(self):
        VendorTests.nontext_held(self, "delete-modify")

    def test_untouched_nontext_modify_delete_holds(self):
        VendorTests.nontext_held(self, "modify-delete")

    def test_untouched_nontext_add_binary_holds(self):
        VendorTests.nontext_held(self, "add-binary")

    def test_settled_nontext_binary_passes(self):
        VendorTests.nontext_settled(self, "binary")

    def test_settled_nontext_delete_modify_passes(self):
        VendorTests.nontext_settled(self, "delete-modify")

    def test_settled_nontext_modify_delete_passes(self):
        VendorTests.nontext_settled(self, "modify-delete")

    def test_settled_nontext_add_binary_passes(self):
        VendorTests.nontext_settled(self, "add-binary")

    def test_explicitly_staging_an_unchanged_binary_choice_passes(self):
        path, _ = VendorTests.nontext_conflict(self, "binary", "chosen")
        r = VendorTests.nontext_launch(self, VENDOR_MERGE_RUN="", MERGE_TURN="stage-choice", CLEAN_REVIEWS="1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(json.loads(self.record.read_text())["outcome"], "clean")
        self.assertEqual((self.wt / path).read_bytes(), b"\0branch\n")

    def test_review_unset_merge_driver_left_untouched_holds(self):
        VendorTests.nontext_held(self, "merge-unset")

    def test_review_binary_merge_driver_left_untouched_holds(self):
        VendorTests.nontext_held(self, "merge-binary")

    def test_review_symlink_left_untouched_holds(self):
        VendorTests.nontext_held(self, "symlink")

    def review_staged_choice(self, kind):
        path, _ = VendorTests.nontext_conflict(self, kind, "chosen")
        r = VendorTests.nontext_launch(self, VENDOR_MERGE_RUN="", MERGE_TURN="stage-choice", CLEAN_REVIEWS="1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(json.loads(self.record.read_text())["outcome"], "clean")
        if kind == "symlink":
            self.assertEqual(os.readlink(self.wt / path), "branch-target")
        else:
            self.assertEqual((self.wt / path).read_bytes(), b"branch\n")

    def test_review_unset_merge_driver_explicit_choice_passes(self):
        VendorTests.review_staged_choice(self, "merge-unset")

    def test_review_binary_merge_driver_explicit_choice_passes(self):
        VendorTests.review_staged_choice(self, "merge-binary")

    def test_review_symlink_explicit_choice_passes(self):
        VendorTests.review_staged_choice(self, "symlink")

    def test_review_configured_markers_left_untouched_hold(self):
        path, _ = VendorTests.nontext_conflict(self, "markers", "held")
        before = v.git(self.wt, "rev-parse", "HEAD")
        r = VendorTests.nontext_launch(self, VENDOR_MERGE_RUN="", MERGE_TURN="untouched", CLEAN_REVIEWS="1")
        s = json.loads(self.record.read_text())
        self.assertEqual((r.returncode, s["outcome"]), (1, "held"), r.stdout + r.stderr)
        self.assertIn("left conflict markers in " + path, s["end_reason"])
        self.assertEqual(v.git(self.wt, "rev-parse", "HEAD"), before)
        self.assertEqual(v.git(self.wt, "status", "--porcelain"), "")

    def test_review_configured_markers_resolved_pass(self):
        path, _ = VendorTests.nontext_conflict(self, "markers", "settled")
        r = VendorTests.nontext_launch(self, VENDOR_MERGE_RUN="", MERGE_TURN="resolve", CLEAN_REVIEWS="1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual((self.wt / path).read_bytes(), b"branch\nmain\n")

    def review_submodule_hold(self, present):
        path = "nested-module"
        tree = self.git("rev-parse", "HEAD^{tree}")
        base = self.git("commit-tree", tree, "-m", "submodule base")
        ours = self.git("commit-tree", tree, "-p", base, "-m", "submodule branch")
        theirs = self.git("commit-tree", tree, "-p", base, "-m", "submodule main")
        self.git("update-index", "--add", "--cacheinfo", "160000,%s,%s" % (base, path))
        self.git("commit", "-qm", "base gitlink"); self.git("push", "-q", "origin", "main")
        v.git(self.wt, "merge", "--no-edit", "main")
        v.git(self.wt, "update-index", "--cacheinfo", "160000,%s,%s" % (ours, path))
        v.git(self.wt, "commit", "-qm", "branch gitlink")
        self.git("update-index", "--cacheinfo", "160000,%s,%s" % (theirs, path))
        self.git("commit", "-qm", "main gitlink"); self.git("push", "-q", "origin", "main")
        if present:
            (self.wt / path).mkdir(exist_ok=True)
        elif (self.wt / path).exists():
            (self.wt / path).rmdir()   # checkout may have made an empty, unpopulated gitlink directory
        self.assertEqual((self.wt / path).is_dir(), present)
        before = v.git(self.wt, "rev-parse", "HEAD")
        for _ in range(2):
            r = VendorTests.nontext_launch(self, VENDOR_MERGE_RUN="", CLEAN_REVIEWS="1")
            s = json.loads(self.record.read_text())
            self.assertEqual((r.returncode, s["outcome"]), (1, "held"), r.stdout + r.stderr)
            self.assertIn("unsupported submodule conflict: " + path, s["end_reason"])
            self.assertFalse(self.audit.exists(), "no turn starts for an unsupported submodule")
            self.assertFalse(s["retry_claude"])
            self.assertEqual(v.git(self.wt, "rev-parse", "HEAD"), before)
            self.assertEqual(v.git(self.wt, "status", "--porcelain"), "")
            self.assertNotEqual(cmd("git", "-C", self.wt, "rev-parse", "-q", "--verify", "MERGE_HEAD").returncode, 0)

    def test_review_absent_submodule_is_a_persistent_hold(self):
        VendorTests.review_submodule_hold(self, False)

    def test_review_submodule_directory_is_a_persistent_hold(self):
        VendorTests.review_submodule_hold(self, True)

    def test_a_builder_turn_that_resolves_badly_holds_with_its_reason(self):
        for what, said in (("bad", "HELD: bash modules/m/tests/check.sh failed (exit 1)"),
                           ("stray", "the merge run left untracked files"),
                           ("untouched", "the merge run left conflict markers in modules/m/")):
            with self.subTest(what):
                if what == "bad":
                    VendorTests.module_conflict(self)
                else:   # a fresh tip each, so the cap of one merge run per (branch, main tip) never answers first
                    VendorTests.conflict_on_main(self, "modules/m/%s.py" % what)
                self.record.write_text(json.dumps({"session": what, "repo": str(self.repo), "topic": "build"}))
                self.audit.unlink(missing_ok=True)
                before = v.git(self.wt, "rev-parse", "HEAD")
                r = self.launch(VENDOR_MERGE_RUN="", VENDOR_CHECK=self.only_check, MERGE_TURN=what)
                s = json.loads(self.record.read_text())
                self.assertEqual(s["outcome"], "held", r.stdout + r.stderr)
                self.assertIn("did not settle it: " + said, s["end_reason"])
                self.assertEqual([c["mode"] for c in self.calls()], ["merge"], "no build turn on an unproven merge")
                self.assertNotEqual(cmd("git", "-C", self.wt, "rev-parse", "-q", "--verify", "MERGE_HEAD").returncode, 0)
                self.assertEqual((v.git(self.wt, "rev-parse", "HEAD"), v.git(self.wt, "status", "--porcelain")),
                                 (before, ""), "the launcher's merge aborted, the tree back at the old tip")
                remote = cmd("git", "ls-remote", self.root / "origin.git", "refs/heads/claude/laptop/build").stdout.split()
                self.assertIn(remote[:1], ([], [before]), "nothing unproven reached origin")

    def test_a_non_utf8_conflict_left_unresolved_holds_and_resets(self):
        # the round-1 review: the proof reads the staged files as bytes, so a non-UTF-8 conflicted file is a hold with
        # its reason and the tree back at the old tip, never a launcher failure that leaves the merge open
        (self.wt / "latin.txt").write_bytes(b"caf\xe9 branch\n")
        v.git(self.wt, "add", "latin.txt"); v.git(self.wt, "commit", "-qm", "branch edit")
        (self.repo / "latin.txt").write_bytes(b"caf\xe9 main\n")
        self.git("add", "latin.txt"); self.git("commit", "-qm", "main edit"); self.git("push", "-q", "origin", "main")
        before = v.git(self.wt, "rev-parse", "HEAD")
        r = self.launch(VENDOR_MERGE_RUN="", MERGE_TURN="untouched")
        s = self.state()
        self.assertEqual((r.returncode, s["outcome"]), (1, "held"), r.stdout + r.stderr)
        self.assertIn("the merge run left conflict markers in latin.txt", s["end_reason"])
        self.assertEqual((v.git(self.wt, "rev-parse", "HEAD"), v.git(self.wt, "status", "--porcelain")), (before, ""))
        self.assertNotEqual(cmd("git", "-C", self.wt, "rev-parse", "-q", "--verify", "MERGE_HEAD").returncode, 0)

    def test_a_merge_commit_the_repo_refuses_is_undone_and_held(self):
        # the last round: the launcher's own commit of a proven merge is refused (a hook here), so the merge is aborted,
        # the tree reset to the old tip, the tip's one merge run spent (held, never `started` for good), and the build
        # holds with the refusal's own words
        tip = self.conflict_on_main()
        hook = self.repo / ".git/hooks/pre-commit"
        hook.parent.mkdir(parents=True, exist_ok=True)
        hook.write_text('#!/bin/sh\nif git rev-parse -q --verify MERGE_HEAD >/dev/null; then\n'
                        '  echo "pre-commit: no merge commits here" >&2; exit 1\nfi\n')
        hook.chmod(0o755)
        before = v.git(self.wt, "rev-parse", "HEAD")
        r = self.launch(VENDOR_MERGE_RUN="", MERGE_TURN="resolve")
        s = self.state()
        self.assertEqual((r.returncode, s["outcome"]), (1, "held"), r.stdout + r.stderr)
        self.assertIn("did not settle it: the launcher could not prove or commit the merge: git commit failed",
                      s["end_reason"])
        self.assertIn("pre-commit: no merge commits here", s["end_reason"])
        self.assertEqual([c["mode"] for c in self.calls()], ["merge"], "no build turn on a merge it could not commit")
        self.assertNotEqual(cmd("git", "-C", self.wt, "rev-parse", "-q", "--verify", "MERGE_HEAD").returncode, 0,
                            "the merge aborted")
        self.assertEqual((v.git(self.wt, "rev-parse", "HEAD"), v.git(self.wt, "status", "--porcelain")), (before, ""),
                         "the tree back at the old tip")
        [row] = [r for r in json.loads((self.repo / ".git/claude/merge-runs.json").read_text()) if r["main"] == tip]
        self.assertEqual(row["outcome"], "held", row)
        self.assertIn("git commit failed", row["why"])
        remote = cmd("git", "ls-remote", self.root / "origin.git", "refs/heads/claude/laptop/build").stdout.split()
        self.assertIn(remote[:1], ([], [before]), "nothing unproven reached origin")
        # the next fire on that tip meets the cap with the commit's reason, never a merge run that `started` for good
        hook.unlink()
        self.record.write_text(json.dumps({"session": "second", "repo": str(self.repo), "topic": "build"}))
        self.audit.unlink(missing_ok=True)
        self.launch(VENDOR_MERGE_RUN="", MERGE_TURN="resolve")
        self.assertIn("a merge run already ran on main %s (held: the launcher could not prove or commit" % tip[:9],
                      self.state()["end_reason"])
        self.assertFalse(self.audit.exists(), "the cap starts no second merge turn")

    def test_a_merge_commit_on_a_login_with_no_identity_takes_the_vendors(self):
        # commit_dirty's guard on the merge commit too: a builder login with no user.name or user.email still commits
        # the proven merge, as the vendor's own name and noreply address
        tip = self.conflict_on_main("g.py")
        empty = self.root / "empty-gitconfig"
        empty.write_text("[init]\ndefaultBranch = main\n")
        r = self.launch(VENDOR_MERGE_RUN="", MERGE_TURN="resolve", LEAVE_UNCOMMITTED="1", CLEAN_REVIEWS="1",
                        GIT_CONFIG_GLOBAL=str(empty), GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="user.useConfigOnly",
                        GIT_CONFIG_VALUE_0="true")
        s = self.state()
        self.assertEqual(s["merge_runs"][-1]["outcome"], "merged", r.stdout + r.stderr)
        merged = s["merge_runs"][-1]["head"]
        self.assertEqual(cmd("git", "-C", self.wt, "merge-base", "--is-ancestor", tip, merged).returncode, 0)
        vh = importlib.machinery.SourceFileLoader("vh_merge_identity",
                                                  str(B.parents[1] / "lighthouse/hooks/vendor_hook.py")).load_module()
        name, addr = vh.VENDORS["codex"]
        self.assertEqual(v.git(self.wt, "log", "-1", "--format=%an <%ae>", merged), "%s <%s>" % (name, addr))

    def test_a_verdict_linked_outside_the_worktree_holds_and_quotes_nothing(self):
        # round 1's review: the launcher reads the verdict unsandboxed, so a link to a file only it may read (a login's
        # auth) never becomes the hold reason; the merge holds as a verdict that is no plain file
        self.conflict_on_main("g.py")
        outside = self.root / "login.json"
        outside.write_text('{"note": "LINKED-OUT"}\n')
        before = v.git(self.wt, "rev-parse", "HEAD")
        r = self.launch(VENDOR_MERGE_RUN="", MERGE_TURN="link", MERGE_LINK_TO=str(outside))
        s = self.state()
        self.assertEqual(s["outcome"], "held", r.stdout + r.stderr)
        self.assertIn("did not settle it: the merge run's verdict is not a plain file", s["end_reason"])
        self.assertNotIn("LINKED-OUT", json.dumps(s))
        self.assertNotIn("LINKED-OUT", (self.repo / ".git/claude/merge-runs.json").read_text())
        self.assertEqual((v.git(self.wt, "rev-parse", "HEAD"), v.git(self.wt, "status", "--porcelain")), (before, ""))
        self.assertTrue(outside.exists(), "the link's target is untouched")

    def test_a_verdict_the_turn_staged_itself_still_merges(self):
        # round 1's review: a turn that writes git (agy) and runs `git add -A` after its verdict stages the verdict file;
        # the launcher takes it out of the index before it removes it, so the proven merge still commits
        tip = self.conflict_on_main("g.py")
        r = self.launch(VENDOR_MERGE_RUN="", MERGE_TURN="addall", CLEAN_REVIEWS="1")
        s = self.state()
        self.assertEqual(s["merge_runs"][-1]["outcome"], "merged", r.stdout + r.stderr)
        merged = s["merge_runs"][-1]["head"]
        self.assertEqual(cmd("git", "-C", self.wt, "merge-base", "--is-ancestor", tip, merged).returncode, 0)
        self.assertNotIn(".merge-run-", v.git(self.wt, "ls-tree", "-r", "--name-only", merged))

    def test_merge_turn_runs_real_check_inside_the_worktree_with_home_caches_denied(self):
        # #1177 (vendor-pending-retry): the merge turn's suites write --out and check slots inside the worktree (never
        # temp parent folders or the home folder's Library caches, which Seatbelt and --sandbox deny), and the launcher
        # removes and unstages .merge-check-* before proving the merge, without following a symlink outside the worktree
        suite = self.repo / "modules/m/tests/check.sh"
        suite.parent.mkdir(parents=True)
        suite.write_text('grep -q "branch side" modules/m/x.py && grep -q "main side" modules/m/x.py\n')
        (self.repo / "AGENTS.md").write_text("# m\n\n- check: `bash modules/m/tests/check.sh`\n")
        (self.repo / "modules/m/x.py").write_text("start\n")
        self.git("add", "AGENTS.md", "modules"); self.git("commit", "-qm", "module m"); self.git("push", "-q", "origin", "main")
        v.git(self.wt, "merge", "--no-edit", "main")
        tip = VendorTests.conflict_on_main(self, "modules/m/x.py")
        # Delegate `--only` (the merge turn's sandboxed call) to the real bin/check with HOME walled off (0o555) and ps
        # refused (as macOS Seatbelt refuses setuid /bin/ps), so real bin/check fails immediately if CHECK_SLOT_DIR,
        # --out, pass memory or pstart still depend on HOME or /bin/ps instead of the worktree's .merge-check-* folder.
        # S14's launcher proves the staged merge with its own check (merge_check, `--out <scratch>/check/check-N`):
        # the launcher is no vendor sandbox, so its run takes the host's shared slots and pass memory under the real
        # HOME, and the wall is the turn's alone (fix round 2: walling it too made the launcher's check refuse). Every
        # other `--only` call, the turn's, keeps the wall; the log proves each road ran.
        ro_home = self.root / "ro-home"
        ro_home.mkdir(); ro_home.chmod(0o555)
        nops = self.root / "no-ps-bin"
        nops.mkdir()
        (nops / "ps").write_text("#!/bin/sh\nexit 1\n")
        (nops / "ps").chmod(0o755)
        roads = self.root / "check-roads.txt"
        wrap = self.root / "real-only-check"
        wrap.write_text('#!/bin/sh\n'
                        'prev=""; only=""; launcher=""\n'
                        'for a in "$@"; do\n'
                        '  [ "$a" = --only ] && only=1\n'
                        '  if [ "$prev" = --out ]; then case "$a" in */check/check-[0-9]*) launcher=1 ;; esac; fi\n'
                        '  prev="$a"\n'
                        'done\n'
                        '[ -n "$only" ] || exit 0\n'
                        'if [ -n "$launcher" ]; then echo launcher >> "%s"; exec "%s" "$@"; fi\n'
                        'echo turn >> "%s"\n'
                        'PATH="%s:$PATH" HOME="%s" CHECK_LOGS="%s/logs" exec "%s" "$@"\n'
                        % (roads, B / "check", roads, nops, ro_home, ro_home, B / "check"))
        wrap.chmod(0o755)
        try:
            r = self.launch(VENDOR_MERGE_RUN="", VENDOR_CHECK=str(wrap), MERGE_TURN="addall", CLEAN_REVIEWS="1",
                            MERGE_STATUS_TO=str(self.root / "untracked.txt"))
        finally:
            ro_home.chmod(0o755)
        # the suites' logs are ignored inside the turn: a later suite's `ls-files --others --exclude-standard` (todo-md
        # lint's) never reads an earlier suite's log (the finish review's round 1)
        self.assertNotIn(".merge-check-", (self.root / "untracked.txt").read_text())
        s = self.state()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(s["merge_runs"][-1]["outcome"], "merged", r.stdout + r.stderr)
        # the turn's suite ran behind the wall, and the launcher's own proof ran after it on the host's road
        took = roads.read_text().split()
        self.assertIn("launcher", took, r.stdout + r.stderr)
        self.assertIn("turn", took[:took.index("launcher")], r.stdout + r.stderr)
        self.assertEqual(self.ledger()[-1]["check"], "passed", r.stdout + r.stderr)
        merged = s["merge_runs"][-1]["head"]
        self.assertEqual(cmd("git", "-C", self.wt, "merge-base", "--is-ancestor", tip, merged).returncode, 0)
        tree_files = v.git(self.wt, "ls-tree", "-r", "--name-only", merged)
        self.assertNotIn(".merge-check-", tree_files)
        self.assertNotIn(".merge-run-", tree_files)
        self.assertEqual(list(self.wt.glob(".merge-check-*")), [])
        # A symlink placed at .merge-check-* is unlinked without deleting anything inside its target outside the worktree.
        outside_dir = self.root / "outside-keep"
        outside_dir.mkdir()
        (outside_dir / "keep.txt").write_text("safe\n")
        self.brief.parent.mkdir(parents=True, exist_ok=True); self.brief.write_text("Build it.\n")
        v.git(self.wt, "add", "-f", str(self.brief)); v.git(self.wt, "commit", "-qm", "next fire brief")
        VendorTests.conflict_on_main(self, "modules/m/y.py")
        self.record.write_text(json.dumps({"session": "second", "repo": str(self.repo), "topic": "build"}))
        r = self.launch(VENDOR_MERGE_RUN="", VENDOR_CHECK=str(wrap), MERGE_TURN="link-check",
                        MERGE_LINK_TO=str(outside_dir), CLEAN_REVIEWS="1")
        self.assertEqual(self.state()["merge_runs"][-1]["outcome"], "merged", r.stdout + r.stderr)
        self.assertEqual((outside_dir / "keep.txt").read_text(), "safe\n")
        self.assertEqual(list(self.wt.glob(".merge-check-*")), [])

    def test_a_non_ascii_conflicted_path_is_staged_and_proven(self):
        # round 1's review: the conflict list is read NUL-separated, so a name git would C-quote is staged and its
        # markers read (a resolved one merges, an unresolved one holds)
        tip = self.conflict_on_main("caf\u00e9.py")
        r = self.launch(VENDOR_MERGE_RUN="", MERGE_TURN="resolve", CLEAN_REVIEWS="1")
        s = self.state()
        self.assertEqual(s["merge_runs"][-1]["outcome"], "merged", r.stdout + r.stderr)
        self.assertEqual((self.wt / "caf\u00e9.py").read_text(), "branch side\nmain side\n")
        self.assertEqual(cmd("git", "-C", self.wt, "merge-base", "--is-ancestor", tip, "HEAD").returncode, 0)
        self.conflict_on_main("na\u00efve.py")
        # the first launch's preparation took its brief off the branch (overhead-s7): the next fire's own brief
        self.brief.parent.mkdir(parents=True, exist_ok=True); self.brief.write_text("Build it.\n")
        v.git(self.wt, "add", "-f", str(self.brief)); v.git(self.wt, "commit", "-qm", "the next fire's brief")
        self.record.write_text(json.dumps({"session": "second", "repo": str(self.repo), "topic": "build"}))
        before = v.git(self.wt, "rev-parse", "HEAD")
        r = self.launch(VENDOR_MERGE_RUN="", MERGE_TURN="untouched")
        s = self.state()
        self.assertEqual(s["outcome"], "held", r.stdout + r.stderr)
        self.assertIn("the merge run left conflict markers in na\u00efve.py", s["end_reason"])
        self.assertEqual(v.git(self.wt, "rev-parse", "HEAD"), before)

    def test_a_long_conflict_list_is_named_capped(self):
        launcher = importlib.machinery.SourceFileLoader("vendor_fixture_named", str(B / "run-vendor")).load_module()
        files = ["modules/m/f%03d.py" % i for i in range(1500)]
        text = launcher.named(files)
        self.assertIn("and 1460 more", text)
        self.assertLess(len(launcher.merge_turn_prompt("codex", "main", "a" * 40, "b", self.wt, files, [], "x")), 8000,
                        "the prompt stays far under the fence's message cap")

    def test_a_merge_open_before_the_launcher_is_held_never_aborted(self):
        # a merge run whose session `dispatch --end` could not end leaves its merge open; the next fire holds rather
        # than abort it under that session (the round-1 review)
        tip = self.conflict_on_main()
        self.assertNotEqual(cmd("git", "-C", self.wt, "merge", "--no-edit", tip).returncode, 0)
        r = self.launch(VENDOR_MERGE_RUN="", MERGE_TURN="resolve")
        s = self.state()
        self.assertEqual(s["outcome"], "held", r.stdout + r.stderr)
        self.assertIn("a merge is already open in this worktree", s["end_reason"])
        self.assertEqual(s.get("hold_code"), "other")   # a person ends that session, never the merge remedy
        self.assertEqual(cmd("git", "-C", self.wt, "rev-parse", "-q", "--verify", "MERGE_HEAD").returncode, 0,
                         "the open merge is left as it was")
        self.assertFalse(self.audit.exists(), "no turn at all")

    def test_a_merge_run_that_committed_and_may_still_run_publishes_nothing(self):
        # the review loop's owed finding: a run past its time that `dispatch --end` cannot end, its merge committed
        # against the prompt, never has it published by the build's end push; the branch goes back, the commit a ref
        self.conflict_on_main()
        before = v.git(self.wt, "rev-parse", "HEAD")
        r = self.launch(MERGE_STUB="commithang", VENDOR_MERGE_TIMEOUT="3", MERGE_END_FAIL="1")
        s = self.state()
        self.assertEqual(s["outcome"], "held", r.stdout + r.stderr)
        self.assertIn("the merge is left open, so it can push nothing; its commit kept as refs/merge-runs/",
                      s["end_reason"])
        self.assertIn("the branch moved back to %s" % before[:9], s["end_reason"])
        self.assertEqual(v.git(self.wt, "rev-parse", "HEAD"), before)
        self.assertTrue(v.git(self.wt, "for-each-ref", "refs/merge-runs/"), "the run's commit is kept")
        remote = cmd("git", "ls-remote", self.root / "origin.git", "refs/heads/claude/laptop/build").stdout.split()
        self.assertEqual(remote, [], "the build's end pushed nothing: origin keeps the old tip")
        # the finish review: the session left alive may commit what the index holds (main's merge, staged on the old
        # tip) as a plain checkpoint; the worktree's mark holds every later fire and push until a person removes it
        gd = Path(v.git(self.wt, "rev-parse", "--absolute-git-dir")) / "claude"
        self.assertIn("left alive", (gd / "merge-run-left").read_text())
        self.assertEqual(cmd("git", "-C", self.wt, "commit", "-qm", "checkpoint of the session left alive").returncode, 0)
        self.record.write_text(json.dumps({"session": "after", "repo": str(self.repo), "topic": "build"}))
        r = self.launch(MERGE_STUB="resolve")
        self.assertEqual(self.state()["outcome"], "held", r.stdout + r.stderr)
        self.assertIn("a merge run was left alive in this worktree", self.state()["end_reason"])
        self.assertEqual(self.state().get("hold_code"), "other")   # a person's, never the merge remedy beside it
        remote = cmd("git", "ls-remote", self.root / "origin.git", "refs/heads/claude/laptop/build").stdout.split()
        self.assertEqual(remote, [], "the squash that session committed is never published")

    def test_a_merge_run_past_its_time_is_ended_and_reset(self):
        self.conflict_on_main()
        before = v.git(self.wt, "rev-parse", "HEAD")
        calls = self.root / "merge.calls"
        r = self.launch(MERGE_STUB="hang", MERGE_CALLS=str(calls), VENDOR_MERGE_TIMEOUT="3")
        s = self.state()
        self.assertEqual(s["outcome"], "held", r.stdout + r.stderr)
        self.assertIn("did not end within 3 s", s["end_reason"])
        self.assertEqual([c["end"][0] for c in self.merge_calls() if "end" in c], ["merge-build"],
                         "the merge run's own session is ended, not only its watcher")
        self.assertEqual((v.git(self.wt, "rev-parse", "HEAD"), v.git(self.wt, "status", "--porcelain")), (before, ""))
        self.assertNotEqual(cmd("git", "-C", self.wt, "rev-parse", "-q", "--verify", "MERGE_HEAD").returncode, 0)

    def test_a_check_road_merge_that_cannot_fetch_holds(self):
        # the check met a conflict and the launcher's own fetch then fails: a hold, as on main, never a `failed` build
        check = self.root / "check"
        check.write_text("#!/bin/sh\nmkdir -p \"$4\"\ngit -C \"%s\" remote set-url origin \"%s/gone.git\"\n"
                         "echo 'FAILED merge of origin/main conflicted: g.py' > \"$4/summary\"; exit 1\n"
                         % (self.wt, self.root))
        check.chmod(0o755)
        r = self.launch(CLEAN_REVIEWS="1", VENDOR_CHECK=str(check), MERGE_STUB="resolve")
        s = self.state()
        self.assertEqual(s["outcome"], "held", r.stdout + r.stderr)
        self.assertIn("the check could not judge this tree", s["end_reason"])

    def test_a_start_refused_again_and_again_holds(self):
        # a host the build itself keeps at its cap refuses every start: the tip holds after VENDOR_MERGE_WAITS, never
        # a wait the queue fires for ever
        self.conflict_on_main()
        for n in (1, 2, 3):
            self.record.write_text(json.dumps({"session": "s%d" % n, "repo": str(self.repo), "topic": "build"}))
            r = self.launch()
        s = self.state()
        self.assertEqual((r.returncode, s["outcome"]), (1, "held"), r.stdout + r.stderr)
        self.assertIn("could not start 3 times", s["end_reason"])

    def test_a_verdict_other_than_the_exact_line_holds(self):
        self.conflict_on_main()
        r = self.launch(MERGE_STUB="suitesfailed")
        s = self.state()
        self.assertEqual(s["outcome"], "held", r.stdout + r.stderr)
        self.assertIn("MERGED: suites failed (keel)", s["end_reason"])
        self.assertNotEqual(cmd("git", "-C", self.wt, "rev-parse", "-q", "--verify", "MERGE_HEAD").returncode, 0)

    def test_too_little_time_left_starts_no_merge_run(self):
        self.conflict_on_main()
        calls = self.root / "merge.calls"
        r = self.launch(MERGE_STUB="resolve", MERGE_CALLS=str(calls), VENDOR_MERGE_FLOOR="100000")
        s = self.state()
        self.assertEqual(s["outcome"], "held", r.stdout + r.stderr)
        self.assertIn("of the build's time left", s["end_reason"])
        self.assertEqual(self.merge_calls(), [])
        self.assertFalse((self.repo / ".git/claude/merge-runs.json").exists(), "nothing spent of the tip's cap")

    def test_a_merge_run_that_may_still_run_keeps_its_merge_open(self):
        # dispatch --end could not end it: never reset under a live session; the open merge keeps its checkpoint from
        # committing or pushing, and the hold says so
        self.conflict_on_main()
        before = v.git(self.wt, "rev-parse", "HEAD")
        r = self.launch(MERGE_STUB="hang", VENDOR_MERGE_TIMEOUT="3", MERGE_END_FAIL="1")
        s = self.state()
        self.assertEqual(s["outcome"], "held", r.stdout + r.stderr)
        self.assertIn("the merge is left open", s["end_reason"])
        self.assertEqual(cmd("git", "-C", self.wt, "rev-parse", "-q", "--verify", "MERGE_HEAD").returncode, 0)
        self.assertEqual(v.git(self.wt, "rev-parse", "HEAD"), before)
        remote = cmd("git", "ls-remote", self.root / "origin.git", "refs/heads/claude/laptop/build").stdout.split()
        self.assertIn(remote[:1], ([], [before]), "nothing past the old tip reached origin")

    def test_a_start_dispatch_refuses_spends_no_merge_run(self):
        # dispatch's own refusal (the run cap, the login pick) runs nothing: held with dispatch's FAILED line, read from
        # its log, and the cap untouched, so the next fire on the same main tip may start one
        self.conflict_on_main()
        calls = self.root / "merge.calls"
        r = self.launch(MERGE_CALLS=str(calls))
        s = self.state()
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)   # a wait: the queue keeps the entry, nothing pages
        self.assertIn("FAILED: 3 other runs are busy", s["end_reason"])
        self.assertIn("the next step waits for a run to end", s["end_reason"])
        rows = json.loads((self.repo / ".git/claude/merge-runs.json").read_text())
        self.assertEqual([(r["outcome"], r["waits"]) for r in rows], [("waiting", 1)], "a wait, counted, no run spent")
        self.record.write_text(json.dumps({"session": "second", "repo": str(self.repo), "topic": "build"}))
        r = self.launch(CLEAN_REVIEWS="1", MERGE_STUB="resolve", MERGE_CALLS=str(calls))
        self.assertEqual(self.state()["outcome"], "clean", r.stdout + r.stderr)
        self.assertEqual(len([c for c in self.merge_calls() if "argv" in c]), 2)

    def test_no_merge_run_starts_on_an_ask_branch(self):
        self.conflict_on_main()
        r = self.launch(MERGE_STUB="resolve", MERGE_CALLS=str(self.root / "merge.calls"), DISPATCH_MODE="ask")
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        s = self.state()
        self.assertEqual(s["outcome"], "held", r.stdout + r.stderr)
        self.assertIn("the branch's mode is ask, so no merge run starts", s["end_reason"])
        self.assertEqual(self.merge_calls(), [])

    def test_a_check_that_meets_a_conflict_takes_the_merge_run_road(self):
        # check's CI road merges a moved main: a conflict there goes to a merge run, then the check runs again. A
        # prepared tree's check (--ci-no-merge) says main moved instead, and its re-preparation merges main by the same
        # road first (the D6-B round's review: it held as a rebase conflict)
        (self.wt / "g.py").write_text("branch side\n")
        v.git(self.wt, "add", "g.py"); v.git(self.wt, "commit", "-qm", "branch edit")
        check = self.root / "check"
        check.write_text("#!/bin/sh\nmkdir -p \"$4\"\n"
                         "if [ ! -f \"%s/moved\" ]; then touch \"%s/moved\"\n"
                         "  cd \"%s\" && printf 'main side\\n' > g.py && git add g.py && git commit -qm main && git push -q origin main\n"
                         "  case \" $* \" in *' --ci-no-merge '*) echo 'FAILED main moved; use /finish to rebase before CI' > \"$4/summary\";;\n"
                         "  *) echo 'FAILED merge of origin/main conflicted: g.py' > \"$4/summary\";; esac; exit 1; fi\nexit 0\n"
                         % (self.root, self.root, self.repo))
        check.chmod(0o755)
        r = self.launch(CLEAN_REVIEWS="1", VENDOR_CHECK=str(check), MERGE_STUB="resolve",
                        MERGE_CALLS=str(self.root / "merge.calls"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.state()["outcome"], "clean", r.stdout + r.stderr)
        self.assertEqual(len(self.merge_calls()), 1)
        self.assertEqual((self.wt / "g.py").read_text(), "branch side\nmain side\n")
        self.assertNotIn("resume", [c["mode"] for c in self.calls()], "a conflict is no red tree for a fix turn")

    def moved_under_a_prepared_check(self, body):
        check = self.root / "check"
        check.write_text("#!/bin/sh\nmkdir -p \"$4\"\n"
                         "if [ ! -f \"%s/moved\" ]; then touch \"%s/moved\"\n%s"
                         "  echo 'FAILED main moved; use /finish to rebase before CI' > \"$4/summary\"; exit 1; fi\nexit 0\n"
                         % (self.root, self.root, body))
        check.chmod(0o755)
        return str(check)

    def test_a_merge_run_that_cannot_start_before_a_preparation_holds(self):
        # the D6-B round's review, round 2: prepare's merge of a moved main ran outside check_once's wrap, so a merge
        # run dispatch would not start (MergeWait) ended the build `failed`, charged to the arm; it holds, as on main
        (self.wt / "g.py").write_text("branch side\n")
        v.git(self.wt, "add", "g.py"); v.git(self.wt, "commit", "-qm", "branch edit")
        check = self.moved_under_a_prepared_check(
            "  cd \"%s\" && printf 'main side\\n' > g.py && git add g.py && git commit -qm main && git push -q origin main\n"
            % self.repo)
        r = self.launch(CLEAN_REVIEWS="1", VENDOR_CHECK=check, MERGE_CALLS=str(self.root / "merge.calls"))
        s = self.state()
        self.assertEqual((s["outcome"], s["stopped"]), ("held", False), r.stdout + r.stderr)
        self.assertIn("could not start", s["end_reason"])

    def test_a_fetch_that_fails_before_a_preparation_holds(self):
        # the same road: main moved under a prepared check, then origin cannot be fetched: a hold, never `failed`
        check = self.moved_under_a_prepared_check(
            "  cd \"%s\" && printf 'main\\n' > h.py && git add h.py && git commit -qm main && git push -q origin main\n"
            "  git -C \"%s\" remote set-url origin \"%s/gone.git\"\n" % (self.repo, self.wt, self.root))
        r = self.launch(CLEAN_REVIEWS="1", VENDOR_CHECK=check)
        s = self.state()
        self.assertEqual((s["outcome"], s["stopped"]), ("held", False), r.stdout + r.stderr)
        self.assertIn("the preparation could not merge main", s["end_reason"])
        # park-prevention S2: the wrap's code is `merge`, never read from words a branch's topic may hold
        self.assertEqual(s.get("hold_code"), "merge", s["end_reason"])

    def test_header_only_start_merge_does_not_hold_without_driver(self, attrs=False):
        plan = """# Plan
Status: answered — 0 of 0 decisions answered · action plan: 0 of 2 steps done
Routed: 2026-01-01T00:00:00Z · page base · claude/test/base

## Action plan

- **S1 — First** · session `worker` · after: — · status: not started

First step description.

- **S2 — Second** · session `worker` · after: — · status: not started
"""
        p = self.repo / "docs/plan.md"
        p.parent.mkdir(exist_ok=True)
        p.write_text(plan)
        if attrs:   # the repo's own attribute: the keel driver, where the clone has one, merges the header itself
            (self.repo / ".gitattributes").write_text("docs/**/*.md merge=keel\n")
            self.git("add", ".gitattributes")
        self.git("add", "docs"); self.git("commit", "-qm", "plan base")
        v.git(self.wt, "merge", "--no-edit", "main")
        ours = plan.replace("0 of 2", "1 of 2").replace("Status: answered", "Status: building")
        ours = ours.replace("First** · session `worker` · after: — · status: not started",
                            "First** · session `worker` · after: — · status: done")
        ours = ours.replace("page base · claude/test/base", "page branch · claude/test/branch")
        (self.wt / "docs/plan.md").write_text(ours)
        v.git(self.wt, "commit", "-qam", "branch step")
        theirs = plan.replace("0 of 2", "1 of 2").replace("Status: answered", "Status: building")
        theirs = theirs.replace("Second** · session `worker` · after: — · status: not started",
                                "Second** · session `worker` · after: — · status: done")
        theirs = theirs.replace("page base · claude/test/base", "page main · claude/test/main")
        p.write_text(theirs)
        self.git("commit", "-qam", "main step"); self.git("push", "-q", "origin", "main")
        driver = lambda: subprocess.run(["git", "-C", str(self.wt), "config", "--get", "merge.keel.driver"],
                                        capture_output=True, text=True).stdout
        self.assertEqual(driver(), "")   # a builder clone no session opened (after-merge-drivers)
        r = self.launch(CLEAN_REVIEWS="1", MERGE_CALLS=str(self.root / "merge.calls"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.state()["outcome"], "clean", r.stdout + r.stderr)
        # the launcher installs the clone's drivers before it merges main (list-merge install, as sync.py does)
        self.assertRegex(driver(), r"list-merge'? keel %O %A %B %P")
        merged = (self.wt / "docs/plan.md").read_text()
        self.assertIn("Status: built", merged)
        self.assertIn("2 of 2 steps done", merged)
        self.assertIn("page branch · claude/test/branch", merged)
        self.assertNotIn("<<<<<<<", merged)
        self.assertEqual(v.git(self.wt, "status", "--porcelain"), "")
        # a settled merge's message carries none of MERGE_MSG's "# Conflicts:" lines (the landing's review)
        self.assertNotIn("Conflicts", v.git(self.wt, "log", "--merges", "-1", "--format=%B"))
        # merge-hold-heal: keel's rule settles a plan doc's header first; no merge run starts for it
        self.assertEqual(VendorTests.merge_calls(self), [])   # every arm's class runs this case
        self.assertNotIn("merge_runs", self.state())

    def test_header_start_merge_installs_the_clones_keel_driver(self):
        VendorTests.test_header_only_start_merge_does_not_hold_without_driver(self, attrs=True)

    def test_conflicting_main_merge_is_aborted_and_held(self):
        (self.wt / "f.py").write_text("branch side\n")
        v.git(self.wt, "commit", "-qam", "branch edit")
        (self.repo / "f.py").write_text("main side\n")
        self.git("commit", "-qam", "main edit"); self.git("push", "-q", "origin", "main")
        r = self.launch(MERGE_STUB="fail"); self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        state = json.loads(self.record.read_text())
        self.assertEqual(state["outcome"], "held", r.stdout + r.stderr)
        self.assertIn("does not merge cleanly", state["end_reason"])
        self.assertEqual(v.git(self.wt, "status", "--porcelain"), "")
        self.assertNotEqual(cmd("git", "-C", self.wt, "rev-parse", "-q", "--verify", "MERGE_HEAD").returncode, 0)
        self.assertFalse(self.audit.exists(), "no vendor turn on a tree main does not merge into")

    def test_protected_path_from_main_holds_before_any_vendor_turn(self):
        (self.repo / ".env.local").write_text("fixture=1\n")
        self.git("add", ".env.local"); self.git("commit", "-qm", "main gains a protected path")
        self.git("push", "-q", "origin", "main")
        r = self.launch()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        state = self.state()
        self.assertEqual((state["outcome"], state["turns"]), ("held", 0), r.stdout + r.stderr)
        self.assertIn("checkout holds a protected path", state["end_reason"])
        self.assertFalse(state["retry_claude"])
        self.assertTrue((self.wt / ".env.local").is_file(), "the merge introduced the protected path")
        self.assertFalse(self.audit.exists(), "no vendor turn on the merged protected tree")

    def test_stopped_run_requests_no_retry_and_keeps_its_reason(self):
        r = self.launch(WRITE_ENDING=str(self.record)); self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        state = json.loads(self.record.read_text())
        self.assertEqual(state["outcome"], "failed")
        self.assertFalse(state["retry_claude"], "a stop is no failure to retry")
        self.assertEqual(state["ending"], "requeued by the fixture")
        self.assertTrue(state["end_reason"].startswith(state["ending"] + "; snapshot "), state)
        self.assertIn(state["snapshot"]["sha"], state["end_reason"])

    def test_a_standing_redesign_question_falls_back_to_claude(self):
        # rabbit-holes S2's review: only dispatch's build prompt reads a Redesign? answer, so while the branch's round
        # ref holds an armed hit the vendor pre-flight falls back (exit 3) and a Claude run takes the branch
        tree = cmd("git", "-C", self.wt, "mktree", input="").stdout.strip()
        c = cmd("git", "-C", self.wt, "commit-tree", tree, "-m",
                "Review round 3\n\nBuild-review: round 3 found=7 fixed=7 left=0 check=green added=0 source=build session=x tip=- armed=A")
        self.assertEqual(c.returncode, 0, c.stderr)
        self.assertEqual(cmd("git", "-C", self.wt, "update-ref", "refs/build-review/claude/laptop/build", c.stdout.strip()).returncode, 0)
        r = self.launch("--preflight")
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIn("a Redesign? question stands on the branch", r.stderr)
        cont = cmd("git", "-C", self.wt, "commit-tree", tree, "-p", c.stdout.strip(), "-m", "continue\n\nBuild-review: continue session=y")
        cmd("git", "-C", self.wt, "update-ref", "refs/build-review/claude/laptop/build", cont.stdout.strip())
        r = self.launch("--preflight")
        self.assertEqual(r.returncode, 0, "an answered hit holds nothing: " + r.stdout + r.stderr)

    def test_torn_registry_is_refused_for_now(self):
        Path(os.environ["CLAUDE_REPOS_JSON"]).write_text("{not json")
        r = self.launch("--preflight")
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("refused for now", r.stderr)

    def test_registry_that_does_not_walk_is_refused_for_now(self):
        Path(os.environ["CLAUDE_REPOS_JSON"]).write_text(json.dumps({"repos": {}, "scopes": {"open": {"repos": 7}}}))
        r = self.launch("--preflight")
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("refused for now", r.stderr)
        self.assertIn("does not walk", r.stderr)

    def test_preflight_refuses_a_live_owner_or_launcher_for_now(self):
        gd = Path(v.git(self.wt, "rev-parse", "--absolute-git-dir")) / "claude"
        v.common.write_owner(gd, "other-session", "claude/laptop/build")
        r = self.launch("--preflight")
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("refused for now: another session holds", r.stderr)
        (gd / "owner.json").unlink()
        with (gd / "vendor.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            r = self.launch("--preflight")
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("refused for now: another vendor launcher holds", r.stderr)
        r = self.launch("--preflight")
        self.assertEqual(r.returncode, 0, "a released lock and no owner pass: " + r.stderr)
        v.common.write_owner(gd, "pickup", "claude/laptop/build", handover=True)
        r = self.launch("--preflight")
        self.assertEqual(r.returncode, 0, "a handed-over owner holds nobody out: " + r.stderr)
        self.assertFalse(self.audit.exists())

    def test_own_brief_edit_schedules_no_next(self):
        launcher = importlib.machinery.SourceFileLoader("vendor_fixture_launcher2", str(B / "run-vendor")).load_module()
        original_run = subprocess.run
        calls = []

        def run(argv, **kw):
            if str(argv[0]) == str(B / "dispatch"):
                calls.append(argv); return subprocess.CompletedProcess(argv, 0)
            return original_run(argv, **kw)

        args = SimpleNamespace(worktree=self.wt, cli="codex", model=v.MODEL, effort="xhigh", origin="",
                               record=self.record, brief=self.brief, preflight=False, next=False, timeout=90)
        with patch.dict(os.environ, dict(EDIT_BRIEF="1", CLEAN_REVIEWS="1")), \
                patch.object(launcher.subprocess, "run", side_effect=run):
            self.assertEqual(launcher.run(args), 0)
        self.assertFalse(self.brief.exists(), "preparation removes the dispatch brief")
        import handover
        self.assertIn("Status: built.", handover.prepared_intent(self.wt)[1])
        self.assertEqual(calls, [], "an edit of the builder's own brief is no next brief")

    def test_a_fix_turn_rewriting_its_brief_keeps_it_for_next(self):
        # D3-A (overhead-s7): a fix turn rewrites the dispatch brief in place for the next step and names it, so the
        # launcher names no brief; the re-preparation keeps it on the branch (--keep-brief) rather than take it off as
        # this build's intent, the saved intent stays the dispatched text, and dispatch --next runs
        launcher = importlib.machinery.SourceFileLoader("vendor_fixture_launcher3", str(B / "run-vendor")).load_module()
        original_run = subprocess.run
        calls = []

        def run(argv, **kw):
            if str(argv[0]) == str(B / "dispatch"):
                calls.append(argv); return subprocess.CompletedProcess(argv, 0)
            return original_run(argv, **kw)

        dispatched = self.brief.read_text()
        rel = self.brief.relative_to(self.wt).as_posix()
        args = SimpleNamespace(worktree=self.wt, cli="codex", model=v.MODEL, effort="xhigh", origin="",
                               record=self.record, brief=self.brief, preflight=False, next=False, timeout=90)
        with patch.dict(os.environ, dict(REWRITE_BRIEF="1")), \
                patch.object(launcher.subprocess, "run", side_effect=run):
            self.assertEqual(launcher.run(args), 0)
        self.assertEqual(self.state()["outcome"], "clean")
        self.assertIn("resume", [c["mode"] for c in self.calls()])
        self.assertEqual(v.git(self.wt, "show", "HEAD:" + rel), "The next step.")
        # the receipt keeps the dispatched text as this build's intent (a brief on HEAD is the next step's, so the
        # readers stand aside for it: prepared_evidence)
        gd = Path(v.git(self.wt, "rev-parse", "--absolute-git-dir")) / "claude"
        self.assertEqual(json.loads((gd / "landing-ready.json").read_text())["intent"], dispatched)
        self.assertEqual(len(calls), 1, "the rewritten brief is the next step's")
        self.assertIn("--next", calls[0])

    def test_a_stopped_launcher_hands_prepare_the_stop_rather_than_kill_it(self):
        # the D3-A round's build review, item 7: subprocess.run answered the launcher's stop (its SIGTERM handler raises)
        # with SIGKILL, so prepare's rollback and finishing marker never ran; run_stoppable sends SIGTERM and waits
        launcher = importlib.machinery.SourceFileLoader("vendor_fixture_stoppable", str(B / "run-vendor")).load_module()
        mark = self.root / "child.mark"
        child = self.root / "child.py"
        child.write_text("import signal, sys, time\n"
                         "def stop(n, f):\n"
                         "    time.sleep(0.5)\n"   # a rollback that takes a moment
                         "    open(sys.argv[1], 'w').write('rolled back\\n'); sys.exit(2)\n"
                         "signal.signal(signal.SIGTERM, stop)\n"
                         "open(sys.argv[1], 'w').write('started\\n')\n"
                         "time.sleep(30)\n")

        class Stop(BaseException):
            pass

        def stopped(signum, frame):
            raise Stop()
        old = signal.signal(signal.SIGALRM, stopped)
        self.addCleanup(signal.signal, signal.SIGALRM, old)
        started = time.time()
        signal.setitimer(signal.ITIMER_REAL, 1.0)
        with self.assertRaises(Stop):
            launcher.run_stoppable([sys.executable, child, mark], dict(os.environ), wait=20)
        signal.setitimer(signal.ITIMER_REAL, 0)
        self.assertEqual(mark.read_text(), "rolled back\n")
        self.assertLess(time.time() - started, 15)
        # a child that ignores the stop is killed past the wait
        child.write_text("import signal, time\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)\ntime.sleep(30)\n")
        signal.setitimer(signal.ITIMER_REAL, 0.5)
        started = time.time()
        with self.assertRaises(Stop):
            launcher.run_stoppable([sys.executable, child], dict(os.environ), wait=1)
        signal.setitimer(signal.ITIMER_REAL, 0)
        self.assertLess(time.time() - started, 15)
        self.assertEqual(launcher.run_stoppable([sys.executable, "-c", "print('ok')"], dict(os.environ)), (0, "ok\n", ""))

    def test_failure_before_commit_requests_a_separate_fleet_retry(self):
        r=self.launch(FAIL_BEFORE_COMMIT="1"); self.assertEqual(r.returncode,1,r.stdout+r.stderr)
        state=json.loads(self.record.read_text())
        self.assertEqual(state["outcome"],"failed")
        self.assertTrue(state["retry_vendor"])
        self.assertFalse(Path(os.environ["CLAUDE_AUDIT"]).exists())

    def test_failure_after_launcher_merge_still_requests_retry(self):
        (self.repo / "from-main").write_text("main advanced\n")
        self.git("add", "from-main"); self.git("commit", "-qm", "advance main")
        main_tip = self.git("rev-parse", "HEAD")
        self.git("push", "-q", "origin", "main")
        before = v.git(self.wt, "rev-parse", "HEAD")
        r = self.launch(FAIL_BEFORE_COMMIT="1")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        state = json.loads(self.record.read_text())
        self.assertNotEqual(state["tip"], before)
        self.assertEqual(v.git(self.wt, "rev-parse", "HEAD^2"), main_tip)
        self.assertTrue(state["retry_vendor"])

    def test_check_only_fix_gets_a_fresh_review(self):
        r = self.launch(CLEAN_REVIEWS="1", CHECK_FAIL_BAD="1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        state = json.loads(self.record.read_text())
        self.assertEqual((state["outcome"], state["rounds"]), ("clean", 2))
        calls = [json.loads(line)["mode"] for line in self.audit.read_text().splitlines()]
        self.assertEqual(calls, ["build", "review", "review", "resume", "review", "review"])

    def test_check_only_fix_at_cap_cannot_end_clean(self):
        cap = Path(os.environ["REGATTA_CONFIG"]) / "wharf-runs/build-review-rounds"
        with patch.dict(os.environ, CLEAN_REVIEWS="1", CHECK_FAIL_BAD="1"):
            cap.write_text("1\n")
            try:
                r = self.launch()
            finally:
                cap.write_text("2\n")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertEqual(json.loads(self.record.read_text())["outcome"], "cap")

    def test_next_brief_passes_branch_and_releases_owner_through_dispatch(self):
        launcher = importlib.machinery.SourceFileLoader("vendor_fixture_launcher", str(B / "run-vendor")).load_module()
        original_run = subprocess.run
        calls = []
        routing = {"DISPATCH_SKIPPER": "owner-session", "DISPATCH_SHIP": "ship-1",
                   "DISPATCH_SKIPPER_ACCOUNT": "acct-a", "DISPATCH_PLAN_SPACE": "sp-1",
                   "DISPATCH_SKIPPER_HOST": "buildbox", "DISPATCH_TASK": "build",
                   # typed-send's marks ride the chain's next step too
                   "DISPATCH_SKIPPER_TYPED": "1", "DISPATCH_SKIPPER_SCOPE": "dock"}

        def run(argv, **kw):
            if str(argv[0]) != str(B / "dispatch"):
                return original_run(argv, **kw)
            calls.append(argv)
            self.assertEqual(argv[1:], ["claude/laptop/build", "--next", "--repo", str(self.repo)])
            gd = Path(v.git(self.wt, "rev-parse", "--absolute-git-dir")) / "claude"
            owner = v.common.read_owner(gd)
            self.assertEqual(owner["session"], self._testMethodName)
            self.assertFalse(owner.get("handover"), "dispatch must see this session as mine, not handed")
            self.assertEqual(kw["env"]["CLAUDE_CODE_SESSION_ID"], owner["session"])
            self.assertEqual(kw["env"]["CLAUDE_UNATTENDED"], "vendor-build")
            # the launcher lock is free for the next step's own pre-flight probe
            with (gd / "vendor.lock").open("a") as probe:
                fcntl.flock(probe, fcntl.LOCK_EX | fcntl.LOCK_NB)
                fcntl.flock(probe, fcntl.LOCK_UN)
            self.assertEqual({key: kw["env"].get(key) for key in routing}, routing)
            self.assertNotIn("DISPATCH_LABEL", kw["env"])
            self.assertNotIn("DISPATCH_ARM", kw["env"])
            (gd / "owner.json").unlink()  # dispatch's same-session release
            return subprocess.CompletedProcess(argv, 0)

        args = SimpleNamespace(worktree=self.wt, cli="codex", model=v.MODEL, effort="xhigh", origin="",
                               record=self.record, brief=self.brief, preflight=False, next=False, timeout=90)
        with patch.dict(os.environ, dict(routing, NEXT_BRIEF="1", CLEAN_REVIEWS="1",
                                        DISPATCH_LABEL="old-job", DISPATCH_ARM="old-arm")), \
                patch.object(launcher.subprocess, "run", side_effect=run):
            self.assertEqual(launcher.run(args), 0)
        self.assertEqual(len(calls), 1)
        gd = Path(v.git(self.wt, "rev-parse", "--absolute-git-dir")) / "claude"
        self.assertFalse((gd / "owner.json").exists(), "launcher must not retake the next step's lock")

    def test_missing_guards_refuse_before_vendor_start(self):
        p=Path(os.environ["CODEX_HOME"]) / "hooks.json"
        text=p.read_text(); p.unlink()
        try:
            r=self.launch("--preflight"); self.assertEqual(r.returncode,3)
            self.assertFalse(self.audit.exists())
        finally:
            p.write_text(text)

    def test_principal_refused_before_vendor_start(self):
        self.brief.write_text("Tier: principal-worker\n")
        r=self.launch(); self.assertEqual(r.returncode,2)
        self.assertFalse(self.audit.exists())

    def test_launcher_liveness_without_a_claude_registry(self):
        rc=importlib.machinery.SourceFileLoader("vendor_fixture_rc",str(B / "dispatch-rc")).load_module()
        state={"pid":os.getpid(),"mode":"vendor","session":"vendor-thread"}
        self.assertTrue(rc.same(state))
        self.assertFalse(rc.parked(state))

    def test_record_first_reply_for_each_reader(self):
        rc=importlib.machinery.SourceFileLoader("vendor_readers_rc",str(B / "dispatch-rc")).load_module()
        q=importlib.machinery.SourceFileLoader("vendor_readers_queue",str(B / "dispatch-queue")).load_module()
        st={"session":"vendor-reader", "mode":"vendor", "started":1, "manager":"skipper",
            "wt":str(self.wt), "repo":str(self.repo), "branch":"claude/laptop/build", "topic":"build",
            "agent":getattr(self,'foreground_cli','codex'),
            "last_answer":v.common.WAITING_PREFIX + "D3 needs an answer"}
        runs=self.root / "runs"; runs.mkdir()
        (runs / "bad.json").write_text("{")
        (runs / "run.json").write_text(json.dumps(st))
        with patch.object(rc,"RUNS",str(runs)), patch.object(rc,"transcript",side_effect=AssertionError("no transcript")):
            self.assertEqual(rc.last_answer(st["session"]),st["last_answer"])
            self.assertIn("no bin/ask relay",rc.ask_guard(st))
            st["last_answer"]="You've hit your weekly limit"
            with patch.object(rc,"checks_on",return_value=[]):
                self.assertEqual(rc.cut_at_cap(st)["limit"],st["last_answer"])
            st["last_answer"]="Vendor's unfinished work, from its record."
            import vendorcheckpoint
            # a run from after vendor checkpoints: a turn ran and its last git check is recorded
            st.update(turns=1,completed_turn=0,checkpoint_trust=vendorcheckpoint.code_trust(self.wt))
            record = runs/'run.json'
            record.write_text(json.dumps(st))
            before = self.brief.read_text()
            (self.wt/'reader-wip.txt').write_text(st['last_answer'])
            with patch.object(q,"rc_mod",return_value=rc):
                q.cut_run(None,st,"buildbox","2099-01-01","fixture",[],record=record)
            saved = json.loads(record.read_text())['snapshot']
            self.assertTrue(saved['pushed'],saved)
            self.assertEqual(self.brief.read_text(),before,'vendor requeues preserve the saved brief')
            self.assertEqual(v.git(self.wt,'show',saved['sha']+':reader-wip.txt'),st['last_answer'])
            self.assertEqual(rc.last_answer(st["session"],dict(st,last_answer="")),"")

    def test_vendor_review_credit_is_opt_in(self):
        result=self.launch(); self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        br=importlib.machinery.SourceFileLoader("vendor_credit_review",str(B / "build-review")).load_module()
        d=br.load(br.where(self.wt)[0])
        self.assertIn(d["agent"],("codex","antigravity"))
        self.assertIn("evidence:",d["rounds"][0]["findings"])
        flag=Path(os.environ["REGATTA_CONFIG"]) / "wharf-runs/trust-vendor-review"
        try:
            # A prior Claude loop in the owner's worktree cannot hide the
            # newer vendor loop that arrived in its log with the finish.
            prior=dict(d,agent="claude",ended=d["ended"]-1,rounds=[dict(r,reviewers=["reviewer-high"]) for r in d["rounds"]])
            br.save(br.where(self.wt)[0],prior)
            for value in (None,"off\n","yes\n","on\noff\n"):
                if value is not None: flag.write_text(value)
                ok,why=br.covers(self.wt,"origin/main")
                self.assertFalse(ok); self.assertIn("full Claude review",why)
            flag.write_text("on\n")
            # since overhead-roi S5 the old key's `on` credits a vendor loop under 100 inserted lines only
            ok,why=br.covers(self.wt,"origin/main")
            self.assertFalse(ok); self.assertIn("not under wharf-runs/builder-oversight's 100",why)
            oversight=Path(os.environ["REGATTA_CONFIG"]) / "wharf-runs/builder-oversight"
            oversight.write_text("codex=all,antigravity=all\n")   # the new key wins over the old one
            ok,why=br.covers(self.wt,"origin/main")
            self.assertTrue(ok,why)
            # The flag only permits the normal proof; changed code still owes review.
            (self.wt / "f.py").write_text("new code\n")
            v.git(self.wt,"add","f.py"); v.git(self.wt,"commit","-qm","fixture: unreviewed code")
            self.assertFalse(br.covers(self.wt,"origin/main")[0])
        finally:
            flag.unlink(missing_ok=True)
            (Path(os.environ["REGATTA_CONFIG"]) / "wharf-runs/builder-oversight").unlink(missing_ok=True)

    def test_vendor_handover_carries_evidence_to_owner(self):
        import vendorhandover as hand
        result=self.launch(HANDOVER_LINE=v.common.HANDOVER_LINE); self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        state=json.loads(self.record.read_text())
        self.assertEqual(state["last_answer"],v.common.HANDOVER_LINE)
        br=hand.review_tool()
        path=br.where(self.wt)[0]; review=br.load(path)
        review["rounds"][0]["findings"] += "\n" + "proof "*12000
        br.save(path,review)  # an evidence bundle can exceed one model message
        real_run=subprocess.run
        entries=[]
        seen_payloads=[]
        def run(argv,**kwargs):
            if str(B / "dispatch-queue") in list(map(str,argv)):
                self.assertIn("--build-record",argv)
                self.assertFalse(set(argv) & {"--pin","--prefer","--needs","--env"})
                rights=json.loads(argv[argv.index("--finish")+1])
                self.assertEqual(rights["by"],"handed")
                self.assertEqual(rights["from"],"laptop")
                p_arg=Path(argv[argv.index("--build-record")+1])
                self.assertNotEqual(p_arg.parent,self.record.parent)
                seen_payloads.append(p_arg)
                entries.append(json.loads(p_arg.read_text()))
                return subprocess.CompletedProcess(argv,0,'{"result":"queued"}',"")
            return real_run(argv,**kwargs)
        with patch.object(hand.subprocess,"run",side_effect=run):
            hand.handover(self.wt,self.record)
            hand.handover(self.wt,self.record)  # idempotent after a confirmed put
        self.assertEqual(len(entries),1)
        self.assertFalse(seen_payloads[0].exists())
        self.assertEqual([p.name for p in self.record.parent.glob("*.handover*")], [])
        data=entries[0]
        q=importlib.machinery.SourceFileLoader("handover_queue",str(B / "dispatch-queue")).load_module()
        with patch.object(q,"berth_candidates",return_value=(["laptop"],{})), \
                patch.object(q,"finish_readiness",side_effect=AssertionError("builder host never probes finish readiness")):
            self.assertIn("never a finish",q.claimable({"state":"queued","kind":"finish","repo":str(self.repo),
                                                        "branch":state["branch"],"needs":["finish-queue"]},"laptop"))
        self.assertEqual(data["run"]["agent"],state["agent"])
        self.assertIn("evidence:",data["review"]["rounds"][0]["findings"])
        owner=self.root / "owner"
        with patch.dict(os.environ,BUILD_REVIEW_LOG=str(owner / "build-review.jsonl"),REVIEW_GATE_LOG=str(owner / "review-gate.jsonl")):
            hand.receive(data,self.wt,state["branch"],state["tip"])
            hand.receive(data,self.wt,state["branch"],state["tip"])
            self.assertEqual(len((owner / "build-review.jsonl").read_text().splitlines()),1)
            self.assertEqual(len((owner / "vendor-builds.jsonl").read_text().splitlines()),1)
            self.assertEqual(len((owner / "review-gate.jsonl").read_text().splitlines()),len(data["gates"]))
            with self.assertRaisesRegex(ValueError,"clean tip"):
                hand.receive(data,self.wt,state["branch"],"0"*40)
            malformed=dict(data,review=dict(data["review"],ended="bad time"))
            self.assertIn("numeric end times",hand.bad(malformed,state["branch"],state["tip"]))
            for bad_case, needle in (
                (dict(data,review=dict(data["review"],project="other-proj")),"review does not match"),
                (dict(data,run=dict(data["run"],repo="/tmp/other-proj")),"clean tip"),
                (dict(data,gates=[dict(data["gates"][0],project="other-proj")]),"gate rows"),
                (dict(data,gates=[dict(data["gates"][0],head="not-hex")]),"gate rows"),
                (dict(data,gates=[dict(data["gates"][0],ts="bad")]),"gate rows"),
            ):
                with self.assertRaisesRegex(ValueError,needle):
                    hand.receive(bad_case,self.wt,state["branch"],state["tip"])
            # The owner's verifier findings stay beside the carried build's,
            # under its separate finish phase, including a held fix round.
            br=hand.review_tool()
            report=self.root / "owner-verdict.md"
            report.write_text("f.py:1 — [S2] owner finding\nverdict: WRONG\nevidence: owner traced a defect\n")
            with patch.dict(os.environ,CLAUDE_CODE_SESSION_ID="owner-finish"):
                self.assertEqual(br.main(["round",str(self.wt),"--phase","finish","--verdicts",str(report),
                                          "--fixed","1","--check","green"]),0)
                self.assertEqual(br.main(["end",str(self.wt),"--phase","finish","--outcome","held"]),0)
            records=[json.loads(line) for line in (owner / "build-review.jsonl").read_text().splitlines()]
            self.assertEqual(len(records),2)
            self.assertEqual(records[0]["agent"],state["agent"])
            self.assertIn("owner finding",records[1]["rounds"][0]["findings"])
            self.assertEqual(records[1]["phase"],"finish")

    def test_handover_spec_proves_the_current_clean_tip(self):
        import vendorhandover as hand
        result = self.launch(HANDOVER_LINE=v.common.HANDOVER_LINE)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        spec_path = self.root / "finish-spec.json"
        self.assertEqual(hand.handover_spec(self.wt, self.record, spec_path), 0, self.state())
        spec = json.loads(spec_path.read_text())
        self.assertEqual(spec["tip"], v.git(self.wt, "rev-parse", "HEAD"))
        self.assertTrue(spec["origin_has_tip"])
        self.assertEqual(spec["meta"]["build_record"]["run"]["tip"], spec["tip"])
        # The fire path's proof fallback runs when landing eligibility refuses the spec.
        source = (B / "dispatch").read_text()
        proof_fn = source[source.index("_head_origin_tip() {"):source.index("\n_classify_build_end() {")]

        def fallback_proof():
            script = ('wt=$1; branch=$2; state=$3; core=$4; here=$5; p_keel=$6; dforge=\n'
                      + proof_fn + '\n_head_origin_tip')
            p = cmd("bash", "-c", script, "proof", self.wt, self.state()["branch"], self.record,
                    Path(v.common.__file__).parent, B.parent, v.common.tool("keel") or "")
            self.assertEqual(p.returncode, 0, p.stderr)
            return p.stdout.split()[-1]

        self.assertEqual(fallback_proof(), "1")
        q = v.common.load_source("handover_spec_queue", str(B / "dispatch-queue"))
        state = self.state()
        k = q.key_of(str(self.repo), state["branch"])
        e = dict(id="build-put", job_id="build-job", key=k, repo=str(self.repo), branch=state["branch"],
                 state="running", step=1, history=[], lease_n=1, attempts=1, session=state["session"],
                 running_on="laptop", claimed_by="laptop", claimed_at=100, started=110, needs=["keep"],
                 priority="force", rank=q.RANKS["force"])
        entries = {k: e}
        op = q.settle_op(k, e, {"session": state["session"]}, "built", code="built", at=200,
                         proof={"tip": spec["tip"], "tip_on_origin": True},
                         finish=spec["finish"], finish_meta=spec["meta"])
        self.assertEqual(q.apply_op(entries, op), (True, "queued"))
        self.assertEqual((e["kind"], e["prefer"], e["freed_at"]), (q.FINISH, "laptop", 200))
        self.assertEqual(e["build_record"], spec["meta"]["build_record"])
        self.assertEqual((e["priority"], e["rank"], e.get(q.CARRIED)), ("high", q.RANKS["high"], "build"))   # force carried as high
        with patch.object(q, "rc_mod", return_value=SimpleNamespace(shared_cap=lambda n: n, builder_refusal=lambda: None)):
            self.assertEqual(q.cap_for(3, e["priority"], kind=e["kind"]), 3)
        # Neither dirty work nor a later HEAD may borrow the earlier run's published tip.
        dirty = self.wt / "unfinished.txt"
        dirty.write_text("unfinished\n")
        rights, _, why = hand.prepare_handover(self.wt, self.state(), check_origin=True)
        self.assertIsNone(rights)
        self.assertIn("uncommitted", why)
        self.assertEqual(fallback_proof(), "0")
        dirty.unlink()
        old = self.state()
        self.assertEqual(cmd("git", "-C", self.wt, "commit", "--allow-empty", "-qm", "later work").returncode, 0)
        rights, _, why = hand.prepare_handover(self.wt, old, check_origin=True)
        self.assertIsNone(rights)
        self.assertIn("moved past this build tip", why)
        published = cmd("git", "-C", self.wt, "send-pack", str(self.root / "origin.git"),
                        "HEAD:refs/heads/" + old["branch"])
        self.assertEqual(published.returncode, 0, published.stderr)
        self.assertEqual(fallback_proof(), "0", "a later published HEAD cannot borrow this run's reply")

    def test_pending_closing_line_holds_vendor_build(self):
        r=self.launch(CLEAN_REVIEWS="1",BUILD_ANSWER="Built.\n\n"+v.common.PENDING_PREFIX+"own follow-up")
        self.assertEqual(r.returncode,1,r.stdout+r.stderr)
        self.assertEqual(self.state()["outcome"],"held")

    def test_pending_line_waiting_on_the_launcher_holds_nothing(self):
        # #577's false hold in the house line's form: a wait on the launcher's next stage reaches the review loop
        r=self.launch(CLEAN_REVIEWS="1",BUILD_ANSWER="Built.\n\n⏳ "+v.common.PENDING_PREFIX+"the launcher's checks and review")
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        self.assertEqual(self.state()["outcome"],"clean")

    def test_pending_line_naming_the_launcher_then_a_d_item_holds(self):
        # the allowlist is whole: a wait that goes on to a D-item after the launcher still holds (round 2)
        rv=importlib.machinery.SourceFileLoader("vendor_fixture_rv_pending",str(B/"run-vendor")).load_module()
        p=v.common.PENDING_PREFIX
        self.assertTrue(rv.held_by("Built.\n\n⏳ "+p+"the launcher's checks, then D1 in docs/x.md answered"))
        self.assertTrue(rv.held_by("Built.\n\n⏳ "+p+"the launcher to relay D2 in docs/x.md to the owner"))
        self.assertFalse(rv.held_by("Built.\n\n⏳ "+p+"the launcher's checks and review"))

    def test_a_launcher_wait_holds_only_when_it_names_a_decision(self):
        # S5's landing review, round 3: a whole-line allowlist of stage words held the prompt's own "checks or
        # reviews" (#577 again); a wait that opens on the launcher releases unless it names a D-item, a doc or a person
        rv=importlib.machinery.SourceFileLoader("vendor_fixture_rv_decision",str(B/"run-vendor")).load_module()
        p=v.common.PENDING_PREFIX
        for wait, held in (("the launcher's checks, then D2 in docs/x.md", True),
                           ("the launcher's checks or reviews", False),
                           ("the launcher to run checks and review rounds", False),
                           ("the launcher's review loop", False),
                           ("the launcher’s checks, then review", False),
                           ("the launcher's checks and the owner's D1", True),
                           ("the launcher's checks, then a decision on the schema in docs/x.md", True),
                           ("the launcher's checks, then you", True),
                           ("D2, then the launcher's checks", True),
                           ("the launcher's checks.", False)):
            self.assertEqual(rv.held_by("Built.\n\n⏳ "+p+wait), held, wait)
            self.assertEqual(rv.held_by("Built.\n\nWAITING FOR "+wait), held, "bare: "+wait)

    def test_failed_dispatch_next_does_not_persist_next_scheduled(self):
        launcher = importlib.machinery.SourceFileLoader("vendor_fixture_launcher_next_fail", str(B / "run-vendor")).load_module()
        original_run = subprocess.run

        def fail_next(argv, **kw):
            if str(argv[0]) == str(B / "dispatch") and "--next" in argv:
                return subprocess.CompletedProcess(argv, 2, "", "refused")
            return original_run(argv, **kw)
        args = SimpleNamespace(worktree=self.wt, cli="codex", model=v.MODEL, effort="xhigh", origin="", coin=False,
                               record=self.record, brief=self.brief, preflight=False, next=True, timeout=90)
        with patch.dict(os.environ, {"CLEAN_REVIEWS": "1"}), patch.object(launcher.subprocess, "run", fail_next):
            self.assertEqual(launcher.run(args), 0)
        st = self.state()
        self.assertEqual(st["outcome"], "clean")
        self.assertFalse(st.get("next_scheduled"))
        self.assertTrue(str(st.get("launch") or "").startswith("declined:"))

    def test_docs_lane_fetches_a_main_the_receiver_has_not_seen(self):
        import vendorhandover as hand
        self.small_seed()
        old = v.git(self.repo, "rev-parse", "main")
        (self.repo / "g.py").write_text("main moved\n")
        self.git("add", "g.py"); self.git("commit", "-qm", "main moves"); self.git("push", "-q", "origin", "main")
        base = v.git(self.repo, "rev-parse", "main")
        self.git("update-ref", "refs/remotes/origin/main", old)   # this checkout has not fetched main since
        tip = v.git(self.wt, "rev-parse", "HEAD")
        self.assertEqual(hand.docs_lane(self.wt, tip, base), {"base": base, "tip": tip, "check": "green"})
        self.assertEqual(v.git(self.repo, "rev-parse", "refs/remotes/origin/main"), base)
        with self.assertRaisesRegex(ValueError, "does not match"):   # a base main never held still refuses
            hand.docs_lane(self.wt, tip, "0" * 40)

    def test_docs_lane_hands_back_a_lane_it_could_not_read(self):
        # a lane read that failed (here the primary's workflow.json a dangling link) is no verdict on the evidence:
        # OSError, handed back, never the ValueError that fails the finish for good (S6's landing review, C6)
        import vendorhandover as hand
        self.small_seed()
        tip = v.git(self.wt, "rev-parse", "HEAD")
        base = v.git(self.repo, "rev-parse", "main")
        link = self.repo / ".claude" / "workflow.json"
        link.parent.mkdir(exist_ok=True)
        if link.exists() or link.is_symlink():
            self.skipTest("the fixture's primary has its own workflow.json")
        link.symlink_to(self.root / "no-such-workflow.json")
        self.addCleanup(link.unlink)
        with self.assertRaisesRegex(OSError, "lane not read"):
            hand.docs_lane(self.wt, tip, base)

    def test_docs_lane_hands_back_when_main_cannot_be_fetched(self):
        # a fetch that fails is no verdict on the evidence: OSError, which the receiver hands back as refused, never
        # the ValueError that fails the finish (S6's second landing review)
        import vendorhandover as hand
        self.small_seed()
        old = v.git(self.repo, "rev-parse", "main")
        (self.repo / "g.py").write_text("main moved\n")
        self.git("add", "g.py"); self.git("commit", "-qm", "main moves"); self.git("push", "-q", "origin", "main")
        base = v.git(self.repo, "rev-parse", "main")
        self.git("update-ref", "refs/remotes/origin/main", old)
        url = v.git(self.repo, "remote", "get-url", "origin")
        self.git("remote", "set-url", "origin", str(self.root / "no-such-remote"))
        self.addCleanup(self.git, "remote", "set-url", "origin", url)
        tip = v.git(self.wt, "rev-parse", "HEAD")
        with self.assertRaisesRegex(OSError, "fetch"):
            hand.docs_lane(self.wt, tip, base)

    def test_small_build_with_a_clean_review_and_a_repaired_check_ends_clean(self):
        self.small_seed()
        r = self.launch(CLEAN_REVIEWS="1", CHECK_FAIL_ONCE=str(self.root / "checked"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual((self.state()["outcome"], self.state()["rounds"]), ("clean", 1))
        import vendorhandover as hand
        br = hand.review_tool()
        record = br.load(br.where(self.wt)[0])
        self.assertEqual((record["outcome"], [x["check"] for x in record["rounds"]]), ("clean", ["green"]))

    def test_small_check_fix_growing_past_small_lane_runs_second_round(self):
        self.small_seed()
        r = self.launch(CLEAN_REVIEWS="1", CHECK_FAIL_ONCE=str(self.root / "checked"), FIX_GROWS="1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual((self.state()["outcome"], self.state()["rounds"]), ("clean", 2))
        import vendorhandover as hand
        br = hand.review_tool()
        record = br.load(br.where(self.wt)[0])
        # The first check was repaired after its review and below the cap: recorded red, so the grown fix's review is granted.
        self.assertEqual((record["outcome"], [x["check"] for x in record["rounds"]]), ("clean", ["red", "green"]))

    def test_small_review_fix_leaving_docs_keeps_its_check_repairs(self):
        self.small_seed()
        r = self.launch(CLEAN_REVIEWS="1", FIX_TO_DOCS="1", CHECK_FAIL_TWICE=str(self.root / "checks"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.state()["outcome"], "clean")

    def test_small_finish_only_build_keeps_the_configured_check_repairs(self):
        self.small_seed()
        self.brief.write_text("Review: finish only\n\nBuild it.\n")
        self.assertEqual(cmd("git", "-C", self.wt, "commit", "-qam", "finish-only brief").returncode, 0)
        r = self.launch(CHECK_FAIL_TWICE=str(self.root / "checks"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        # two red checks, two repairs, then green: the lane's one review round never bounds a check-only loop
        self.assertEqual(len((self.root / "checks").read_text().splitlines()), 3)
        self.assertEqual(self.state()["outcome"], "clean")

    def test_finish_only_check_repair_and_handover(self):
        import vendorhandover as hand
        self.brief.write_text("Review: finish only\n\nBuild it.\n")
        self.assertEqual(cmd("git","-C",self.wt,"add",str(self.brief)).returncode,0)
        self.assertEqual(cmd("git","-C",self.wt,"commit","-qm","finish-only brief").returncode,0)
        r=self.launch(CHECK_FAIL_BAD="1",HANDOVER_LINE=v.common.HANDOVER_LINE)
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        st=self.state()
        self.assertEqual((st["outcome"],st["review_mode"],st["last_answer"]),
                         ("clean","finish_only",v.common.HANDOVER_LINE))
        entries=[]
        real_run=subprocess.run
        def run(argv,**kwargs):
            if str(B / "dispatch-queue") in list(map(str,argv)):
                rights=json.loads(argv[argv.index("--finish")+1])
                entries.append((rights,json.loads(Path(argv[argv.index("--build-record")+1]).read_text())))
                return subprocess.CompletedProcess(argv,0,'{"result":"queued"}',"")
            return real_run(argv,**kwargs)
        with patch.dict(os.environ,DISPATCH_HOST="buildbox-agy"), \
                patch.object(v.common,"host_name",return_value="owner-mac"), \
                patch.object(hand.subprocess,"run",side_effect=run):
            hand.handover(self.wt,self.record)
        self.assertEqual(len(entries),1)
        rights,data=entries[0]
        self.assertEqual(rights["from"],"buildbox-agy")
        self.assertIsNone(data["review"])
        self.assertEqual(data["gates"],[])
        owner=self.root / "owner-fo"
        with patch.dict(os.environ,BUILD_REVIEW_LOG=str(owner / "build-review.jsonl"),
                        REVIEW_GATE_LOG=str(owner / "review-gate.jsonl")):
            hand.receive(data,self.wt,st["branch"],st["tip"])
            self.assertEqual(len((owner / "vendor-builds.jsonl").read_text().splitlines()),1)
            self.assertFalse((owner / "build-review.jsonl").exists())
            self.assertFalse((owner / "review-gate.jsonl").exists())
            # Spoofing finish_only on a normal brief is rejected by receive().
            self.brief.write_text("Build it.\n")
            self.assertEqual(cmd("git","-C",self.wt,"add",str(self.brief)).returncode,0)
            self.assertEqual(cmd("git","-C",self.wt,"commit","-qm","normal brief").returncode,0)
            new_tip=v.git(self.wt,"rev-parse","HEAD")
            spoof={"run":dict(data["run"],tip=new_tip),"review":None,"gates":[]}
            with self.assertRaisesRegex(ValueError,"finish_only"):
                hand.receive(spoof,self.wt,st["branch"],new_tip)

    def test_docs_only_handover_carries_checked_lane_to_owner(self):
        self.docs_only_handover()

    def test_docs_only_handover_ignores_prior_session_review(self):
        self.docs_only_handover(prior_review=True)

    def docs_only_handover(self, prior_review=False):
        import vendorhandover as hand
        q = importlib.machinery.SourceFileLoader("docs_handover_queue", str(B / "dispatch-queue")).load_module()
        if prior_review:
            br = hand.review_tool()
            path = br.where(self.wt)[0]
            prior = {"session": "earlier-build", "branch": v.git(self.wt, "branch", "--show-current"),
                     "repo": str(self.repo), "project": self.repo.name, "agent": "codex", "phase": "build",
                     "started": int(time.time()) - 120, "ended": int(time.time()) - 60, "outcome": "clean",
                     "tip": v.git(self.wt, "rev-parse", "HEAD"),
                     "rounds": [{"round": 1, "check": "green", "found": 0, "fixed": 0, "left": 0}]}
            br.save(path, prior)
        r = self.launch(DOCS_BUILD="1", HANDOVER_LINE=v.common.HANDOVER_LINE)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        st = self.state()
        self.assertEqual((st["outcome"], st["review_mode"], st["rounds"]), ("clean", "docs_only", 0))
        self.assertEqual(st["docs_lane"], {"base": self.git("rev-parse", "main"),
                                         "tip": st["tip"], "check": "green"})
        if prior_review:
            self.assertEqual(br.load(path), prior, "the docs build must leave the earlier record intact")
            invalid = dict(st, docs_lane=None)
            with self.assertRaisesRegex(ValueError, "docs_only"):
                hand.collect(self.wt, invalid)
            # A current-run record must not be discarded to obtain the docs exception.
            current = dict(prior, session=st["session"], ended=None)
            br.save(path, current)
            with self.assertRaisesRegex(ValueError, "numeric end times"):
                hand.collect(self.wt, st)
            br.save(path, prior)
        entries = []
        real_run = subprocess.run
        def run(argv, **kwargs):
            if str(B / "dispatch-queue") in list(map(str, argv)):
                data = json.loads(Path(argv[argv.index("--build-record") + 1]).read_text())
                entry = {"kind": "finish", "repo": st["repo"], "branch": st["branch"], "tip": st["tip"],
                         "finish": json.loads(argv[argv.index("--finish") + 1]), "build_record": data}
                self.assertIsNone(q.finish_bad(entry))
                entries.append(entry)
                return subprocess.CompletedProcess(argv, 0, '{"result":"queued"}', "")
            return real_run(argv, **kwargs)
        with patch.object(hand.subprocess, "run", side_effect=run):
            hand.handover(self.wt, self.record)
        self.assertEqual(len(entries), 1, self.record.read_text())
        self.assertTrue(self.state()["launch"].startswith("queued:"))
        data = entries[0]["build_record"]
        self.assertIsNone(data["review"])
        self.assertEqual(data["gates"], [])
        if prior_review:
            self.assertEqual(br.load(path), prior, "collection must not overwrite the earlier record")
        owner_wt = self.repo / ".claude/worktrees/finish"
        self.git("worktree", "add", "--detach", str(owner_wt), st["tip"])
        owner = self.root / "owner-docs"
        with patch.dict(os.environ, BUILD_REVIEW_LOG=str(owner / "build-review.jsonl"),
                        REVIEW_GATE_LOG=str(owner / "review-gate.jsonl")):
            hand.receive(data, owner_wt, st["branch"], st["tip"])
            hand.receive(data, owner_wt, st["branch"], st["tip"])
            self.assertEqual(len((owner / "vendor-builds.jsonl").read_text().splitlines()), 1)
            self.assertFalse((owner / "build-review.jsonl").exists())
            self.assertFalse((owner / "review-gate.jsonl").exists())
            for proof in (None, {"base": st["docs_lane"]["base"], "tip": st["tip"], "check": "red"},
                          dict(st["docs_lane"], tip="0" * 40)):
                malformed = copy.deepcopy(data)
                malformed["run"]["docs_lane"] = proof
                self.assertIn("docs_only", q.finish_bad(dict(entries[0], build_record=malformed)))
                with self.assertRaisesRegex(ValueError, "docs_only"):
                    hand.receive(malformed, owner_wt, st["branch"], st["tip"])
            # The owner rechecks primary-only restrictions before importing any evidence.
            workflow = self.repo / ".claude/workflow.json"
            for key in ("in_place", "autofinish_exclude"):
                # in_place: the vault's shape, a path the base tracks (AGENTS.md), as `pr route` judges it
                workflow.write_text(json.dumps({key: ["docs/", "AGENTS.md"] if key == "in_place" else ["docs/"]}))
                with self.assertRaisesRegex(ValueError, "docs_only"):
                    hand.receive(data, owner_wt, st["branch"], st["tip"])
            workflow.unlink()
            # A mode label and a well-shaped proof cannot excuse a code diff at receipt.
            (owner_wt / "f.py").write_text("changed code\n")
            self.assertEqual(cmd("git", "-C", owner_wt, "commit", "-qam", "code change").returncode, 0)
            tip = v.git(owner_wt, "rev-parse", "HEAD")
            spoof = copy.deepcopy(data)
            spoof["run"]["tip"] = spoof["run"]["docs_lane"]["tip"] = tip
            with self.assertRaisesRegex(ValueError, "docs_only"):
                hand.receive(spoof, owner_wt, st["branch"], tip)

    def test_a_hanging_enqueue_declines_the_handover(self):
        # S5's landing review, round 3: a queue put that hangs kept dispatch's shell alive with no launch written
        import vendorhandover as hand
        self.brief.write_text("Review: finish only\n\nBuild it.\n")
        self.assertEqual(cmd("git","-C",self.wt,"add",str(self.brief)).returncode,0)
        self.assertEqual(cmd("git","-C",self.wt,"commit","-qm","finish-only brief").returncode,0)
        r=self.launch(CHECK_FAIL_BAD="1",HANDOVER_LINE=v.common.HANDOVER_LINE)
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        real_run=subprocess.run
        seen=[]
        def run(argv,**kwargs):
            if str(B / "dispatch-queue") in list(map(str,argv)):
                seen.append(kwargs.get("timeout"))
                raise subprocess.TimeoutExpired(argv,kwargs.get("timeout") or 0)
            return real_run(argv,**kwargs)
        with patch.dict(os.environ,DISPATCH_HOST="buildbox-agy"), \
                patch.object(v.common,"host_name",return_value="owner-mac"), \
                patch.object(hand.subprocess,"run",side_effect=run):
            hand.handover(self.wt,self.record)
        self.assertEqual(seen,[hand.ENQUEUE_TIMEOUT])
        self.assertIn("did not answer",self.state()["launch"])
        self.assertTrue(self.state()["launch"].startswith("declined:"))

    def test_vendor_handover_modes_and_judge(self):
        import vendorhandover as hand
        design=self.wt / "docs/design-2026-11-04.md"
        design.write_text("# Design\n\n## Action plan\n\n- **S1 — Build it** · session · status: wip\n")
        self.brief.write_text("Task: build it\nSteps: S1 of docs/design-2026-11-04.md\n\nBuild it.\n")
        self.assertEqual(cmd("git","-C",self.wt,"add","docs").returncode,0)
        self.assertEqual(cmd("git","-C",self.wt,"commit","-qm","course step").returncode,0)
        r=self.launch(CLEAN_REVIEWS="1",HANDOVER_LINE=v.common.HANDOVER_LINE,DISPATCH_MODE="ask")
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        hand.handover(self.wt,self.record)
        self.assertIn("mode is ask",self.state()["launch"])
        for mode, expected_by, expected_rule in (("yolo","yolo","M"),("dnd","dnd","M"),("default","handed","C")):
            st=self.state(); st.pop("launch",None); st["dispatch_mode"]=mode
            v.save(self.record,st)
            captured=[]
            real_run=subprocess.run
            def run(argv,**kwargs):
                if str(B / "dispatch-queue") in list(map(str,argv)):
                    captured.append(json.loads(argv[argv.index("--finish")+1]))
                    return subprocess.CompletedProcess(argv,0,'{"result":"queued"}',"")
                return real_run(argv,**kwargs)
            with patch.object(hand.subprocess,"run",side_effect=run):
                hand.handover(self.wt,self.record)
            self.assertEqual(len(captured),1,self.state())
            self.assertEqual((captured[0]["by"],captured[0]["rule"]),(expected_by,expected_rule))
            self.assertEqual(captured[0].get("owed"),["docs/design-2026-11-04.md S1"])
        # Open D-items hold vendor hand-over instead of queuing /finish.
        design.write_text("# Design\n\n- **D1 — Pick one.**\n  - A — one\n  - B — two\n  Reversible: no\n  ➤ Recommended: A\n  ➤ Answer:\n")
        self.assertEqual(cmd("git","-C",self.wt,"add",str(design)).returncode,0)
        self.assertEqual(cmd("git","-C",self.wt,"commit","-qm","open d1").returncode,0)
        new_tip=v.git(self.wt,"rev-parse","HEAD")
        st=self.state(); st.pop("launch",None); st["dispatch_mode"]="default"; st["tip"]=new_tip
        v.save(self.record,st)
        hand.handover(self.wt,self.record)
        self.assertTrue(self.state()["launch"].startswith("no launch — open for"),self.state()["launch"])
        # Clean vendor runs without HANDOVER_LINE or with ending record explicit launch reasons and never raise
        # "closing line: hand-over, its launch never started" in stalls.judge_runs.
        sys.path.insert(0,str(B.parents[1] / "helm/bin"))
        import stalls
        from types import SimpleNamespace
        ad=SimpleNamespace(status=lambda *a,**kw:None,list=lambda:[],last_reply=lambda *a,**kw:None)
        for patch_run, want_sub in (
                ({"dispatch_mode":"ask","last_answer":"Done."}, "mode is ask"),
                # no hand-over line: judged from state, so the open D1 holds it, never the reply's words
                ({"dispatch_mode":"default","last_answer":"Done."}, "no launch — open for"),
                ({"dispatch_mode":"default","last_answer":"Done.","ending":"requeued by dispatch --requeue",
                  "end_reason":"requeued by dispatch --requeue"}, "it was requeued (dispatch --requeue)")):
            st=self.state(); st.pop("launch",None); st.pop("ending",None)
            st["end_reason"]="review and check clean"
            st.update(**patch_run)
            v.save(self.record,st)
            hand.handover(self.wt,self.record)
            cur=self.state()
            self.assertTrue(str(cur.get("launch") or "").startswith("no launch — "),cur)
            self.assertIn(want_sub,cur["launch"])
            view=stalls.facts([("vendor.json",cur)],ad,lambda s:False,lambda s:True,())
            view["raw"]={"vendor.json":dict(cur)}
            s_out,u_out=stalls.judge_runs("laptop-codex",view,[("laptop-codex","vendor.json",dict(cur))],
                                          set(),set(),1000,queued=lambda *a,**kw:False)
            self.assertEqual((len(s_out),len(u_out)),(1,0),s_out)
            self.assertEqual(s_out[0]["rule"],"done, no hand-over: it waits for /finish",s_out[0])
            self.assertFalse(any("no launch recorded" in line for line in s_out[0]["evidence"]),s_out[0])
        # autofinish-run.handover_of keeps vendor hand-over status on empty owed and --by chain relaunches.
        afrun=importlib.machinery.SourceFileLoader("vendor_fixture_afrun",str(B / "autofinish-run")).load_module()
        dq=importlib.machinery.SourceFileLoader("vendor_fixture_dq",str(B / "dispatch-queue")).load_module()
        self.assertIn("HANDOVER_VENDOR",afrun.DROP_JOB)
        for m in ("yolo","dnd"):
            with patch.dict(os.environ,{"HANDOVER_OWED":""},clear=False):
                os.environ.pop("HANDOVER_VENDOR",None)
                self.assertEqual(afrun.handover_of(m,m,None),(False,[]))
                os.environ["HANDOVER_VENDOR"]="1"
                self.assertEqual(afrun.handover_of(m,m,None),(True,[]))
                os.environ.pop("HANDOVER_VENDOR",None)
                self.assertEqual(afrun.handover_of(m,"chain",{"by":m,"handover":True,"owed":["docs/design-2026-11-04.md S1"]}),
                                 (True,["docs/design-2026-11-04.md S1"]))
                self.assertEqual(afrun.handover_of(m,"chain",{"by":m,"handover":True,"owed":None}),
                                 (True,[]))
        self.assertIsNone(dq.finish_bad({"kind":"finish","repo":str(self.repo),"branch":self.state()["branch"],
                                         "tip":new_tip,"finish":{"by":"chain","rule":"M","merge":False,"hold":False,
                                                                 "from":"laptop","owed":["docs/design-2026-11-04.md S1"]}}))

    def test_a_clean_vendor_build_hands_over_whatever_its_last_reply_says(self):
        # queue-robust (2026-12-15): five clean Codex builds ended on prose ("Next: land the design, …") and sat as
        # "did not end on the hand-over line" until a person ran /finish. A clean run with a clean review record and
        # nothing open hands its landing over from its state; a reply that asks still holds.
        import vendorhandover as hand
        r=self.launch(CLEAN_REVIEWS="1",HANDOVER_LINE=v.common.HANDOVER_LINE)
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        real_run=subprocess.run
        for answer in ("Next: land the design, then run the queueing handoff.",
                       v.common.IDLE_PREFIX + "built and reviewed clean."):
            with self.subTest(answer=answer):
                st=self.state(); st.pop("launch",None); st["dispatch_mode"]="default"; st["last_answer"]=answer
                v.save(self.record,st)
                captured=[]
                def run(argv,**kwargs):
                    if str(B / "dispatch-queue") in list(map(str,argv)):
                        captured.append(json.loads(argv[argv.index("--finish")+1]))
                        return subprocess.CompletedProcess(argv,0,'{"result":"queued"}',"")
                    return real_run(argv,**kwargs)
                with patch.object(hand.subprocess,"run",side_effect=run):
                    hand.handover(self.wt,self.record)
                self.assertEqual(len(captured),1,self.state())
                self.assertEqual((captured[0]["by"],captured[0]["rule"]),("handed","C"))
                self.assertTrue(self.state()["launch"].startswith("queued"),self.state()["launch"])
        for answer, want in ((v.common.WAITING_PREFIX + "pick a name for the module", "stops for"),
                             ("Built it.\n\n\u26a0 the vault key is missing", "\u26a0 stop")):
            with self.subTest(answer=answer):
                st=self.state(); st.pop("launch",None); st["dispatch_mode"]="default"; st["last_answer"]=answer
                v.save(self.record,st)
                puts=[]
                def held(argv,**kwargs):
                    if str(B / "dispatch-queue") in list(map(str,argv)):
                        puts.append(argv)
                        return subprocess.CompletedProcess(argv,0,'{"result":"queued"}',"")
                    return real_run(argv,**kwargs)
                with patch.object(hand.subprocess,"run",side_effect=held):
                    hand.handover(self.wt,self.record)
                self.assertEqual(puts,[],"no put for a held reply")
                launch=self.state()["launch"]
                self.assertTrue(launch.startswith("no launch — ") and want in launch,launch)
                self.assertIn("; to land: ",launch)

    def test_declared_cross_vendor_review_needs_a_ready_login(self):
        p=Path(os.environ["REGATTA_CONFIG"]) / "wharf-runs/features"
        text=p.read_text(); p.write_text("laptop:codex,agy\n")
        try:
            r=self.launch(); self.assertEqual(r.returncode,1,r.stdout+r.stderr)
            state=json.loads(self.record.read_text())
            self.assertEqual(state["outcome"],"held")
            self.assertIn("agy",state["end_reason"])
            self.assertFalse(Path(os.environ["CLAUDE_AUDIT"]).exists())
        finally:
            p.write_text(text)

    def test_reviewer_features_accept_spaces_and_bootstrap_lines(self):
        p = Path(os.environ["REGATTA_CONFIG"]) / "wharf-runs/features"
        text = p.read_text()
        try:
            for row in ("laptop:codex, agy\n", "laptop:codex,\nagy\n",
                        "buildbox:codex,agy\nlaptop:codex\n",
                        "laptop:codex\nbuildbox:agy\n"):
                with self.subTest(row=row):
                    p.write_text(row)
                    expected = "antigravity" if row.startswith("laptop:codex,") else "codex"
                    self.assertEqual(v.reviewer_cli("codex"), expected)
        finally:
            p.write_text(text)

    def test_confidential_refused(self):
        Path(os.environ["CLAUDE_REPOS_JSON"]).write_text(json.dumps({"repos":{},"scopes":{"vault":{"repos":["*"],"confidential":True}}}))
        r=self.launch("--preflight"); self.assertEqual(r.returncode,2); self.assertIn("vendor fence",r.stderr)
        # the real call after a pre-flight that passed: a race, a wait the next pre-flight settles
        r=self.launch(); self.assertEqual(r.returncode,4,r.stderr); self.assertIn("refused for now: the vendor fence changed",r.stderr)
        self.assertFalse(self.audit.exists())

    def test_origin_refused(self):
        r=self.launch("--preflight","--origin","confidential:marker"); self.assertEqual(r.returncode,2)
        r=self.launch("--origin","confidential:marker"); self.assertEqual(r.returncode,4,r.stderr)
        self.assertFalse(self.audit.exists())

    def test_coin_fence_preflight_falls_back_without_a_vendor_turn(self):
        registry = Path(os.environ["CLAUDE_REPOS_JSON"])
        public = Path(os.environ["REGATTA_CONFIG"]) / "wharf-runs/public-repos"
        for reason in ("rotation", "confidential", "public", "origin"):
            with self.subTest(reason=reason):
                scope = {"repos": ["*"]}
                if reason == "rotation":
                    scope["rotation"] = False
                if reason == "confidential":
                    scope["confidential"] = True
                registry.write_text(json.dumps({"repos": {}, "scopes": {"open": scope}}))
                public.write_text("repo\n" if reason == "public" else "")
                flags = ["--origin", "confidential:marker"] if reason == "origin" else []
                try:
                    typed = self.launch("--preflight", *flags)
                    self.assertEqual(typed.returncode, 2, typed.stdout + typed.stderr)
                    coin = self.launch("--preflight", "--coin", *flags)
                    self.assertEqual(coin.returncode, 3, coin.stdout + coin.stderr)
                    self.assertIn("vendor pre-flight fallback:", coin.stderr)
                    self.assertFalse(self.audit.exists())
                    self.assertNotIn("started", json.loads(self.record.read_text()))
                    self.assertFalse(Path(os.environ["CLAUDE_AUDIT"]).exists())
                finally:
                    public.unlink()

    def test_origin_review_is_scoped_to_the_current_topic(self):
        for filename in ("2026-11-01-old.review", "old.review", "nested/build.review"):
            p = self.brief.parent / filename
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("another task's review\n")
        v.git(self.wt, "add", "docs")
        v.git(self.wt, "commit", "-qm", "unrelated reviews")
        v.fence(self.wt, "codex")
        for filename in ("2026-11-04-build.review", "build.review"):
            with self.subTest(filename=filename):
                p = self.brief.parent / filename
                p.write_text("this topic's origin marker\n")
                v.git(self.wt, "add", str(p))
                with self.assertRaisesRegex(v.Refused, "origin marker"):
                    v.fence(self.wt, "codex")
                v.git(self.wt, "reset", "--", str(p))
                p.unlink()
        self.assertFalse(self.audit.exists())

    def test_size_and_verdict_fences(self):
        with self.assertRaisesRegex(v.Refused,"64 KB"):
            v.turn("codex",self.wt,"x"*65537)
        with self.assertRaisesRegex(v.Refused,"credential"):
            v.fence(self.wt,"codex",text="-----BEGIN " + "PRIVATE KEY-----")
        self.assertFalse(self.audit.exists())

    def test_a_fence_walk_that_waits_for_good_refuses_the_turn(self):
        # codex.fence_bounded's FenceStalled: a turn never starts without its fence, refused as a guard refuses
        # (tidy-codex-fence-hang, 2026-11-10)
        real=v.codex.fence_bounded
        def stalled(*a, **k):
            raise v.codex.FenceStalled("the fence's walk did not end in 2 s, waiting at \"/x\": no codex run starts")
        v.codex.fence_bounded=stalled
        try:
            with self.assertRaisesRegex(v.Refused,"did not end in 2 s"):
                v.turn("codex",self.wt,"hello")
        finally:
            v.codex.fence_bounded=real
        self.assertFalse(self.audit.exists())

    def test_eleven_arms_and_zero_weights(self):
        c=v.buildercoin
        self.assertEqual([c.coin_of(n) for n in range(10)],[0,1,3,4,5,6,7,8,9,10])   # the default: every arm 1 but Argon (0), Hydrogen in Argon's place (google-models D1-B), Neon and Hydrogen xhigh 1 (2026-11-23), Opus xhigh 1 (2026-11-24), Neon xhigh 1 (2026-12-05)
        self.assertEqual(c.arm_of("hydrogen-xhigh:8:2099-01-01:0")["model"],"gemini-4-hydrogen-xhigh")
        self.assertEqual(c.arm_of("hydrogen-xhigh:8:2099-01-01:0")["effort"],"xhigh")
        self.assertEqual(c.need_of("hydrogen-xhigh:8:2099-01-01:0"),"agy")
        self.assertEqual({k:c.arm_of("neon-xhigh:10:2099-01-01:0")[k] for k in ("model","effort","agent")},
                         {"model":"gemini-4-neon-xhigh","effort":"xhigh","agent":"antigravity"})
        self.assertEqual(c.need_of("neon-xhigh:10:2099-01-01:0"),"agy")
        self.assertEqual(c.sized_weights((1,)*11,"gpt-big"),(3,0,0,1,1,1,2,0,0,1,1))
        self.assertEqual(c.sized_weights((1,)*11,"gpt-mid"),(1,2,0,1,2,0,1,1,1,0,0))
        # opus-xhigh: Claude's road at Opus 5.5 xhigh, no host feature, no Opus fallback in its place
        self.assertEqual({k:c.arm_of("opus-xhigh:9:2099-01-01:0")[k] for k in ("name","model","effort","agent")},
                         {"name":"opus-xhigh","model":"claude-opus-5-5","effort":"xhigh","agent":"claude"})
        self.assertIsNone(c.need_of("opus-xhigh:9:2099-01-01:0"))
        self.assertIsNone(c.fallback_word("opus-xhigh:9:2099-01-01:0"))
        self.assertIsNone(c.arm_of("opus-high:9:2099-01-01:0"))   # a Claude arm's coin under Opus High is no fallback
        self.assertEqual([c.coin_of(n,(1,1,1,1,1,1,0,0)) for n in range(6)],[0,1,2,3,4,5])   # Argon weighted live: its coin still draws (vendor-foreground)
        self.assertEqual([c.coin_of(n,(1,2,0,1,1,2)) for n in range(7)],[0,1,1,3,4,5,5])   # a 0 is never drawn
        self.assertEqual(c.arm_of("argon-high:2:2099-01-01:0")["model"],"gemini-4-argon-high")
        self.assertEqual(c.arm_of("gpt-mid:4:2099-01-01:0")["effort"],"high")
        self.assertEqual(c.arm_of("gpt-big:3:2099-01-01:0")["effort"],"xhigh")
        self.assertEqual(c.arm_of("carbon-high:5:2099-01-01:0")["model"],"gemini-4-carbon-high")
        self.assertEqual(c.need_of("gpt-mid:4:2099-01-01:0"),"codex")
        self.assertEqual(c.need_of("carbon-high:5:2099-01-01:0"),"agy")
        for n in range(40):
            self.assertIn(c.coin_of(n%2,(0,0,0,1,1)),(3,4))
        with patch.object(c,"read_odds",return_value=((0,0,0,1,1),"test")):
            for prefix in ("Tier:", "- Tier:", "* Tier:", "- **Tier:**", "**Tier:**"):
                with self.subTest(prefix=prefix):
                    self.assertEqual(c.rotates(prefix + " sr-worker (Opus high)"),"gpt-big")
                    self.assertEqual(c.rotates(prefix + " worker"),"gpt-mid")
                    self.assertIsNone(c.rotates(prefix + " principal-worker"))
            # a tier word decides alone; model words only for a line with none
            for line, want in (("Tier: sr-architect (Opus, high)", None), ("Tier: architect, Opus 5.5 high", None),
                               ("Tier: main (Opus)", None), ("Tier: worker, not Opus", "gpt-mid"),
                               ("Tier: Opus 5.5 high", "gpt-big"), ("Tier: Sonnet 5.5 high", "gpt-mid")):
                with self.subTest(line=line):
                    self.assertEqual(c.gpt_class(line), want)
        with patch.object(c,"read_odds",return_value=((1,0,0,1,1),"test")):
            self.assertEqual(c.rotates("Tier: sr-worker"),"gpt-big")   # a positive Claude weight keeps the size class
        with patch.object(c,"read_odds",return_value=(None,"test")):
            self.assertIsNone(c.gpt_class("Tier: sr-worker"))
        # each arm's odds times its size's weight (the owner, 2026-11-16; 2026-11-17's "save Gemini tokens" values)
        self.assertEqual(c.sized_weights((1,1,1,1,1,1),"gpt-big"),(3,0,0,1,1,1))   # the owner, 2026-11-24
        self.assertEqual(c.sized_weights((1,1,1,1,1,1),"gpt-mid"),(1,2,0,1,2,0))   # Argon's worker weight is 0 by default (google-models D1-B)
        self.assertEqual(c.sized_weights((1,1,1,1,1,1,0,1),"gpt-mid"),(1,2,0,1,2,0,0,1))   # Hydrogen draws in its place
        self.assertEqual(c.sized_weights((1,1,1,1,1,1,1,1,1),"gpt-mid"),(1,2,0,1,2,0,1,1,1))   # a worker: Neon High and both Hydrogens
        self.assertEqual(c.sized_weights((1,1,1,1,1,1,1,1,1),"gpt-big"),(3,0,0,1,1,1,2,0,0))   # an sr-worker: Neon High, never Hydrogen
        self.assertEqual(c.sized_weights((1,1,1,1,1,1,1,1,1,1),"gpt-mid"),(1,2,0,1,2,0,1,1,1,0))   # a worker never Opus xhigh
        self.assertEqual(c.sized_weights((1,1,1,1,1,1,1,1,1,1),"gpt-big"),(3,0,0,1,1,1,2,0,0,1))   # an sr-worker Opus xhigh 1 (2026-11-24), Neon xhigh 1 (2026-12-05)
        self.assertEqual(c.sized_weights((1,0,0,1,1,0),"gpt-mid"),(1,0,0,1,2,0))   # Opus and GPT big take mid too
        self.assertEqual(c.sized_weights((0,1,2,0,1,2),"gpt-big"),(0,0,0,0,1,2))   # never Sonnet or Argon for big (GPT mid 1 since 2026-11-24)
        self.assertEqual([c.sized_keeps(i,"gpt-big") for i in range(11)],[True,False,False,True,True,True,True,False,False,True,True])
        self.assertEqual([c.sized_keeps(i,"gpt-mid") for i in range(11)],[True,True,False,True,True,False,True,True,True,False,False])
        with patch.object(c,"_read_odds",return_value=((0,1,0,0,1,0),"","live")):
            self.assertEqual(c.sized_weights((1,1,1,1,1,1),"gpt-mid"),(0,1,0,0,1,0))   # the live size key wins
        with patch.object(c,"_read_odds",return_value=(None,None,"bad")):
            self.assertEqual(c.size_odds("gpt-mid")[0],(1,2,0,1,2,0,1,1,1,0,0))   # unreadable: SIZE_ODDS, Hydrogen in Argon's worker draw (google-models D1-B), Neon beside it (2026-11-23)
            self.assertEqual(c.size_odds("gpt-big")[0],(3,0,0,1,1,1,2,0,0,1,1))   # and an sr-worker's Neon arms, with Opus xhigh

    def test_preflight_fallback(self):
        Path(os.environ["REGATTA_CONFIG"],"wharf-runs/only").write_text("agy\n")
        try:
            r=self.launch("--preflight"); self.assertEqual(r.returncode,3)
            self.assertFalse(self.audit.exists())
        finally:
            Path(os.environ["REGATTA_CONFIG"],"wharf-runs/only").write_text("codex\n")

    def test_builder_check_omits_only_landing_commands(self):
        (self.wt / "AGENTS.md").write_text("- check: `claude plugin validate --strict . && bash okay.sh && python3 modules/helloworld/bin/helloworld check . --ref HEAD`\n")
        (self.wt / "okay.sh").write_text("exit 0\n")
        r=cmd(B / "check",self.wt,"--builder","--full","--out",self.root / "check",
              env=dict(os.environ,CHECK_SLOT_DIR=str(self.root / "slots"),CHECK_HOST="laptop",CHECK_PASS_TTL="0"))
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        self.assertIn("DONE 1/1",r.stdout)
        self.assertEqual(r.stdout.count("vendor builder: landing runs this command"),2)
        self.assertFalse(Path(os.environ["CLAUDE_AUDIT"]).exists())

    def test_unattended_builder_check_reads_main_contract(self):
        (self.repo / "AGENTS.md").write_text("- check: `bash required.sh`\n")
        (self.repo / "required.sh").write_text("echo required-suite-ran\nexit 1\n")
        self.git("add", "."); self.git("commit", "-qm", "require suite")
        self.git("push", "-q", "origin", "main")
        v.git(self.wt, "fetch", "origin")
        v.git(self.wt, "merge", "--no-edit", "origin/main")
        (self.wt / "AGENTS.md").write_text("- check: `true`\n")
        r = cmd(B / "check", self.wt, "--builder", "--full", "--out", self.root / "check",
                env=dict(os.environ, CLAUDE_UNATTENDED="vendor-build", REGATTA_UNATTENDED="vendor-build",
                         CHECK_SLOT_DIR=str(self.root / "slots"), CHECK_HOST="laptop", CHECK_PASS_TTL="0"))
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("the check line from origin/main", r.stdout)
        self.assertIn("required-suite-ran", "".join(p.read_text() for p in (self.root / "check").glob("*.log")))

    def test_trim_arm_and_fallback_stream(self):
        sys.path.insert(0,str(B.parents[1] / "plumb/lib"))
        import trimlib
        self.assertEqual(trimlib.arm_of("gpt-6.1-sol","xhigh"),"gpt-6.1-sol:xhigh")
        row={"unit":"landing","arm":"opus:high","arm_source":"fallback"}
        self.assertEqual(trimlib.stream([row],"builder"),[])

    def test_dispatch_codex_fire(self):
        self.assertEqual(cmd("git", "-C", self.wt, "push", "-q", "origin", "HEAD:refs/heads/claude/laptop/build").returncode,0)
        lc=self.root / "launchctl"
        lc.write_text('#!/bin/sh\nexit 0\n'); lc.chmod(0o755)
        log=self.root / "dispatch.log"
        env=dict(os.environ, DISPATCH_LABEL="org.example.claude.dispatch.repo.build.202611040000",
                 DISPATCH_LOG=str(log), DISPATCH_LAUNCHCTL=str(lc), DISPATCH_DEFAULT_ON="",
                 HEADROOM_SAMPLE="60 0 0", DISPATCH_HOST="laptop")
        # a whole vendor build with two review rounds (about 1,350 process starts): 10-56 s on CI, 92 s on a loaded
        # runner (job 151836442474); 300 here and on the other full builds. The bound ends at the call's exit, so a
        # long one costs a pass nothing
        r=cmd(B / "dispatch","claude/laptop/build","--repo",self.repo,"--harness","codex",env=env,timeout=300)
        text=log.read_text() if log.exists() else r.stdout+r.stderr
        self.assertEqual(r.returncode,0,text)
        self.assertIn("vendor end: clean",text)
        self.assertFalse(Path(os.environ["CLAUDE_AUDIT"]).exists())

    def rotation_on(self, tier):
        cfg=Path(os.environ["REGATTA_CONFIG"])/"wharf-runs"
        (cfg/"builder-rotation").write_text("until 2099-01-01\n")
        self.addCleanup(lambda: (cfg/"builder-rotation").unlink(missing_ok=True))
        self.brief.write_text("Tier: %s\nBuild it.\n" % tier)
        self.assertEqual(cmd("git","-C",self.wt,"commit","-qam","tier").returncode,0)

    def test_dispatch_keeps_a_drawn_gpt_word_on_a_row_without_the_odds(self):
        # a builder row fires what it never drew: default odds here must not send a sized build back to Claude
        self.rotation_on("sr-worker")
        self.assertEqual(v.buildercoin.rotates("Tier: sr-worker\n"),"gpt-big")
        env=self.fire_env(DISPATCH_ARM="gpt-big:3:2099-01-01:0",CLEAN_REVIEWS="1")
        r=cmd(B/"dispatch","claude/laptop/build","--repo",self.repo,env=env,timeout=300)
        text=self.log.read_text() if self.log.exists() else r.stdout+r.stderr
        self.assertIn("vendor end: clean",text); self.assertNotIn("dropped",text)
        self.assertFalse(Path(os.environ["CLAUDE_AUDIT"]).exists())

    def test_dispatch_reads_a_crashed_preflight_as_a_wait(self):
        # exit 1 is any uncaught error (the Traps): never a final refusal, so a coin arm keeps its road
        site=self.root/"site"; site.mkdir()
        (site/"sitecustomize.py").write_text("import os, sys\n"
            "if sys.argv[0].endswith('run-vendor') and '--preflight' in sys.argv:\n"
            "    sys.stderr.write('Traceback: a crash\\n'); sys.stderr.flush(); os._exit(1)\n")
        self.rotation_on("worker")
        env=self.fire_env(DISPATCH_ARM="gpt-mid:4:2099-01-01:0",PYTHONPATH=str(site))
        r=cmd(B/"dispatch","claude/laptop/build","--repo",self.repo,env=env,timeout=90)
        text=self.log.read_text() if self.log.exists() else r.stdout+r.stderr
        self.assertEqual(r.returncode,1,text)
        self.assertIn("could not tell (exit 1)",text); self.assertIn("the next step waits for a run to end",text)
        self.assertFalse(self.audit.exists()); self.assertFalse(Path(os.environ["CLAUDE_AUDIT"]).exists())

    def test_a_catalog_of_the_wrong_shape_is_a_fallback(self):
        cache=Path(os.environ["CODEX_HOME"])/"models_cache.json"
        cache.write_text("[]"); self.addCleanup(lambda: cache.unlink(missing_ok=True))
        r=self.launch("--preflight","--coin"); self.assertEqual(r.returncode,3,r.stdout+r.stderr)

    def test_the_fire_time_principal_refusal_is_for_good(self):
        self.assertIn('"FAILED: refused for good, principal tiers run Claude; no vendor build"',(B/"dispatch").read_text())

    def test_vendor_queue_fallback_fields(self):
        q=importlib.machinery.SourceFileLoader("vendor_fixture_queue",str(B / "dispatch-queue")).load_module()
        e={"env":{"DISPATCH_ARM":"gpt-mid:4:2099-01-01:0"},"needs":["codex","mac"],"arm_need":"codex",
           "args":["--needs","codex,mac","--harness","codex"]}
        f=q.vendor_fallback_fields(e)
        self.assertEqual(f["env"]["DISPATCH_ARM"],"opus-high:4:2099-01-01:0")
        self.assertEqual(f["needs"],["mac"])
        self.assertEqual(f["args"],["--needs","mac"])
        self.assertIsNone(q.bad_args(dict(e,**f)))
        self.assertEqual(f["state"],"queued")
        self.assertIsInstance(f["fallback_at"], int)   # helm's stuck judge reads a fallback as no refusal by it
        # A typed vendor need (codex or agy) goes too: only a builder row has it, and that row has no Claude login.
        e["arm_need"] = ""
        f = q.vendor_fallback_fields(e)
        self.assertEqual(f["needs"], ["mac"])
        self.assertEqual(f["args"], ["--needs", "mac"])
        self.assertIsNone(q.bad_args(dict(e, **f)))
        e_agy = {"env": {}, "needs": ["agy", "mac"], "arm_need": "", "args": ["--needs", "agy,mac", "--harness", "agy"]}
        f_agy = q.vendor_fallback_fields(e_agy)
        self.assertEqual(f_agy["needs"], ["mac"])
        self.assertEqual(f_agy["args"], ["--needs", "mac", "--model", "claude-opus-5-5", "--effort", "high",
                                         "--model-why", "vendor fallback: pre-flight failed; run the Claude fallback"])
        self.assertEqual(f_agy["model_why"], f_agy["args"][-1])
        self.assertIsNone(q.bad_args(dict(e_agy, **f_agy)))
        with patch.object(q, "berth_candidates", return_value=(["laptop"], {})), \
                patch.object(q, "builtin_met", return_value=False):
            self.assertIsNone(q.eligibility(dict(e, **f), "laptop", {"laptop": {"mac"}}))

    def fire_env(self, **extra):
        self.assertEqual(cmd("git", "-C", self.wt, "push", "-q", "origin", "HEAD:refs/heads/claude/laptop/build").returncode, 0)
        lc = self.root / "launchctl"
        lc.write_text('#!/bin/sh\nexit 0\n'); lc.chmod(0o755)
        self.log = self.root / "dispatch.log"
        base = dict(os.environ)
        base.update(DISPATCH_LABEL="org.example.claude.dispatch.repo.build.202611040000",
                    DISPATCH_LOG=str(self.log), DISPATCH_LAUNCHCTL=str(lc), DISPATCH_DEFAULT_ON="",
                    HEADROOM_SAMPLE="60 0 0", DISPATCH_HOST="laptop")
        base.update(extra)
        return base

    def test_dispatch_typed_refusal_is_one_failed_line(self):
        # harness warns on stderr (no wharf-runs/public-repos here) before the fence's verdict: the FAILED
        # line helm reads alone must be the verdict, "refused for good", not the warning
        Path(os.environ["CLAUDE_REPOS_JSON"]).write_text(json.dumps({"repos": {}, "scopes": {"open": {"repos": ["*"], "rotation": False}}}))
        env = self.fire_env()
        r = cmd(B / "dispatch", "claude/laptop/build", "--repo", self.repo, "--harness", "codex", env=env, timeout=300)
        text = self.log.read_text() if self.log.exists() else r.stdout + r.stderr
        self.assertEqual(r.returncode, 2, text)
        failed = [l for l in text.splitlines() if l.startswith("FAILED")]
        self.assertEqual(len(failed), 1, text)
        self.assertTrue(failed[0].startswith("FAILED: run_vendor: refused for good: "), text)
        self.assertIn("does not rotate", failed[0])
        self.assertFalse(self.audit.exists())

    def test_dispatch_retry_carries_the_runs_context(self):
        self.dispatch_failed_retry()

    def test_dispatch_retry_keeps_a_drawn_arm_through_its_second_fire(self):
        self.dispatch_failed_retry(drawn=True)

    def test_claimed_entry_whose_arm_is_dead_at_fire_goes_back_with_no_arm_and_no_strike(self):
        self.dead_at_fire()

    def test_claimed_vendor_word_whose_brief_turned_principal_goes_back_with_no_strike(self):
        # the brief as it fires leaves the coin (a principal tier): a fact every host reads alike, so the claimed vendor
        # word goes back dead, never the draw-stands road's strike at every claim (the landing review of 2026-12-15)
        self.dead_at_fire(principal=True)

    def dead_at_fire(self, principal=False):
        # the logbook's disabled-arm-strikes (2026-12-14): a claimed entry drawn to a vendor word that can no longer fire
        # was handed back as `arm` / vendor-preflight with its word kept ("the draw stands"), 46 times, each a strike on
        # its builder's arm breaker. Now: a fence since the draw, on this builder row, is owed to the dispatch host
        # (a builder's registry is a copy); a brief that left the coin is dead: back to the fleet with no arm (today's
        # builder, nothing drawn on the claimer). Either way settled as a wait, its step unspent, no arm strike.
        import plistlib
        qhome = self.root / "queue.git"
        self.assertEqual(cmd("git", "init", "-q", "--bare", qhome).returncode, 0)
        cfg = Path(os.environ["REGATTA_CONFIG"]) / "wharf-runs"
        (cfg / "queue-repo").write_text(str(qhome) + "\n")
        self.addCleanup((cfg / "queue-repo").unlink, missing_ok=True)
        switch = cfg / "queue-ledger"
        before = switch.read_bytes() if switch.exists() else None
        self.addCleanup(switch.write_bytes, before) if before is not None else self.addCleanup(switch.unlink, missing_ok=True)
        switch.write_text("on\n")
        self.rotation_on("sr-worker")
        dead = "gpt-big:3:2099-01-01:0"
        at = int(time.time())
        env = self.fire_env(DISPATCH_ARM=dead, DISPATCH_QUEUE_NOW=str(at))
        row_file = self.root / "host-row.json"
        row_file.write_text(json.dumps(dict(host="laptop", at=at, protocol=3, load={}, mem={}, limits={}, headroom={},
                                            slots={}, runs=[])))
        put = cmd(sys.executable, B / "dispatch-queue", "hosts", "put", "--file", row_file, "--refresh", env=env, timeout=120)
        self.assertEqual(put.returncode, 0, put.stdout + put.stderr)
        la = Path(os.environ["HOME"]) / ".local/state/wharf-runs/jobs"
        try:
            r = cmd(B / "dispatch", "claude/laptop/build", "--repo", self.repo, env=env, timeout=120)
            queued = self.queued_entries(qhome)
            self.assertEqual(len(queued), 1, r.stdout + r.stderr)
            self.assertEqual(queued[0]["env"].get("DISPATCH_ARM"), dead, json.dumps(queued[0]))
            jobs = [j for j in sorted(la.glob("*.plist")) if "--from-queue" in plistlib.loads(j.read_bytes())["ProgramArguments"]]
            self.assertTrue(jobs, r.stdout + r.stderr)
            job = plistlib.loads(jobs[-1].read_bytes())
            jenv = dict(env); jenv.update(job.get("EnvironmentVariables") or {})
            jenv.update(DISPATCH_LAUNCHCTL=env["DISPATCH_LAUNCHCTL"])
            argv = [str(B / "dispatch") if x.endswith("/bin/dispatch") else x for x in job["ProgramArguments"]]
            if principal:
                # the brief turned principal after the put (a ship step raised): it leaves the coin at fire
                fence = "the brief as it fires is not on the coin (tier principal-worker)"
                self.brief.write_text("Tier: principal-worker\nBuild it.\n")
                self.assertEqual(cmd("git", "-C", self.wt, "commit", "-qam", "principal").returncode, 0)
            else:
                fence = "fenced: scope open does not rotate (rotation: false)"
                Path(os.environ["CLAUDE_REPOS_JSON"]).write_text(json.dumps(
                    {"repos": {}, "scopes": {"open": {"repos": ["*"], "rotation": False}}}))
            r = cmd(*argv, env=jenv, timeout=300)
            jlog = Path(jenv.get("DISPATCH_LOG") or self.log)
            text = r.stdout + r.stderr + (jlog.read_text() if jlog.exists() else "")
            self.assertIn("dropped — " + fence, text)
            if not principal:
                # this fixture is a builder row, whose registry is a copy: its firm fence is owed to the dispatch
                # host's sweep, judged there on the owner's own registry; the word kept, marked, no strike
                self.assertIn("builder coin: %s cannot fire here (%s) — back to the fleet, its re-draw owed"
                              % (dead, fence), text)
                self.assertNotIn("the draw stands", text)
                e = self.queued_entries(qhome)[0]
                self.assertEqual((e["env"].get("DISPATCH_ARM"), e.get("redraw_owed")), (dead, dead), json.dumps(e))
                self.assertEqual(e["history"][-1]["code"], "arm-redrawn", json.dumps(e))
                self.assertFalse([x for x in e["history"] if x.get("cls") == "arm"], json.dumps(e))
                return
            self.assertIn("builder coin: %s is dead here (%s) — back to the fleet with no arm, today's builder"
                          % (dead, fence), text)
            # the draw-stands road's own words (run_vendor): never taken, and nothing drawn here to say it either
            self.assertNotIn("vendor build waits: its pre-flight failed", text)
            self.assertNotIn("the draw stands", text)
            entries = self.queued_entries(qhome)
            self.assertEqual(len(entries), 1, text)
            e = entries[0]
            self.assertIn(e["state"], ("queued", "claimed"), json.dumps(e))
            self.assertNotIn("DISPATCH_ARM", e["env"], json.dumps(e))
            self.assertNotIn("DISPATCH_ARM_STEP", e["env"], json.dumps(e))
            self.assertNotIn("codex", e.get("needs") or [], json.dumps(e))
            self.assertIsNone(e.get("arm_need"), json.dumps(e))
            self.assertEqual(e.get("redrawn_from"), dead, json.dumps(e))
            last = e["history"][-1]
            self.assertEqual((last["outcome"], last["cls"], last["code"]), ("failed", "wait", "arm-redrawn"), json.dumps(e))
            self.assertFalse([x for x in e["history"] if x.get("cls") == "arm"], json.dumps(e))
            self.assertFalse(self.audit.exists(), "no vendor turn")
        finally:
            for d in ("Library/LaunchAgents", ".local/state/wharf-runs/jobs"):
                for j in (Path(os.environ["HOME"]) / d).glob("*.plist"):
                    j.unlink(missing_ok=True)

    def dispatch_failed_retry(self, drawn=False):
        # A failed vendor build keeps its arm, skipper and note. Its retry fails
        # again: the ended entry remains visible and no third run is queued.
        qhome = self.root / "queue.git"
        self.assertEqual(cmd("git", "init", "-q", "--bare", qhome).returncode, 0)
        queue_repo = Path(os.environ["REGATTA_CONFIG"]) / "wharf-runs/queue-repo"
        queue_repo.write_text(str(qhome) + "\n")
        env = self.fire_env(FAIL_BEFORE_COMMIT="1", DISPATCH_SKIPPER="skipper-fixture")
        if drawn:
            self.rotation_on("sr-worker")
            env["DISPATCH_ARM"] = "gpt-big:3:2099-01-01:0"
        try:
            flags = [] if drawn else ["--harness", "codex"]
            r = cmd(B / "dispatch", "claude/laptop/build", "--repo", self.repo, *flags,
                    "--note", "fixture note", env=env, timeout=120)
            text = self.log.read_text() if self.log.exists() else r.stdout + r.stderr
            # the put claimed it here and wrote its own job (the stub launchctl never starts it): fire that job
            import plistlib
            la = Path(os.environ["HOME"]) / ".local/state/wharf-runs/jobs"   # a run's jobs (jobguard.py's JOBS)
            jobs = [j for j in sorted(la.glob("*.plist")) if "--from-queue" in plistlib.loads(j.read_bytes())["ProgramArguments"]]
            self.assertTrue(jobs, text)
            job = plistlib.loads(jobs[-1].read_bytes())
            jenv = dict(env); jenv.update(job.get("EnvironmentVariables") or {})
            jenv.update(DISPATCH_LAUNCHCTL=env["DISPATCH_LAUNCHCTL"])
            # the job names the dispatch its writer resolves (the primary checkout's); this tree's is the one tested
            argv = [str(B / "dispatch") if a.endswith("/bin/dispatch") else a for a in job["ProgramArguments"]]
            r = cmd(*argv, env=jenv, timeout=120)
            jlog = Path(jenv.get("DISPATCH_LOG") or job.get("StandardOutPath") or self.log)
            text = r.stdout + r.stderr + (jlog.read_text() if jlog.exists() else "")
            for j in jobs:
                j.unlink(missing_ok=True)
            ls = cmd("git", "--git-dir", qhome, "ls-tree", "-r", "--name-only", "refs/regatta/queue")
            entries = []
            for name in ls.stdout.split():
                if name.startswith("queue/"):
                    e = json.loads(cmd("git", "--git-dir", qhome, "show", "refs/regatta/queue:" + name).stdout)
                    if e.get("branch") == "claude/laptop/build" and e.get("state") in ("queued", "claimed"):
                        entries.append(e)
            self.assertEqual(len(entries), 1, text + "\n" + ls.stdout + ls.stderr)
            e = entries[0]
            self.assertEqual(e["env"].get("DISPATCH_SKIPPER"), "skipper-fixture", json.dumps(e))
            if drawn:
                self.assertEqual(e["env"]["DISPATCH_ARM"], env["DISPATCH_ARM"])
                self.assertNotIn("--model", e["args"])
                self.assertNotIn("--effort", e["args"])
            else:
                self.assertIn("--harness", e["args"], json.dumps(e))
                self.assertIn("codex", e["args"], json.dumps(e))
                self.assertIn("gpt-6.1-sol", " ".join(e["args"]), json.dumps(e))
            self.assertIn("fixture note", " ".join(e["args"]), json.dumps(e))
            self.assertEqual(e["args"][e["args"].index("--note") + 1], "fixture note")
            self.assertIn("fixture failure", e["vendor_retry_why"])
            self.assertIn("codex", e.get("needs") or [], json.dumps(e))
            self.assertEqual(e["vendor_retries"], 1)
            self.assertIn("no comment: origin is not on GitHub", text)
            jobs = list(la.glob("org.*.dispatch.repo.build.*.plist"))
            self.assertEqual(len(jobs), 1, text)
            job = plistlib.loads(jobs[0].read_bytes())
            self.assertEqual(job["EnvironmentVariables"]["DISPATCH_VENDOR_RETRY_WHY"], e["vendor_retry_why"])
            jenv = dict(env, **job.get("EnvironmentVariables", {}))
            argv = [str(B / "dispatch") if a.endswith("/bin/dispatch") else a for a in job["ProgramArguments"]]
            r = cmd(*argv, env=jenv, timeout=120)
            e = self.queued_entries(qhome)[0]
            self.assertEqual(e["state"], "ended", r.stdout + r.stderr + json.dumps(e))
            self.assertEqual(e["outcome"], "failed")
            self.assertIn("fixture failure", e["end_why"])
            self.assertIn("already spent", e["vendor_next"])
            self.assertIn("Vendor retry after failed run: ", self.calls()[-1]["prompt"])
            if drawn:
                log = jlog.read_text()
                self.assertNotIn("builder coin: %s dropped" % env["DISPATCH_ARM"], log)
                self.assertIn("builder coin: " + env["DISPATCH_ARM"], log)
            shown = cmd(B / "dispatch", "--queue", "--all", env=env, timeout=90)
            self.assertIn("vendor failed:", shown.stdout + shown.stderr)
            self.assertIn("fixture failure", shown.stdout + shown.stderr)
            self.assertFalse(Path(os.environ["CLAUDE_AUDIT"]).exists())
        finally:
            queue_repo.unlink()

    def queued_entries(self, qhome):
        ls = cmd("git", "--git-dir", qhome, "ls-tree", "-r", "--name-only", "refs/regatta/queue")
        out = []
        for name in ls.stdout.split():
            if name.startswith("queue/"):
                e = json.loads(cmd("git", "--git-dir", qhome, "show", "refs/regatta/queue:" + name).stdout)
                if e.get("branch") == "claude/laptop/build":
                    out.append(e)
        return out

    def s7_vendor_fire(self, rel="docs/x.md", pin=False, ledger=None):
        """ask-resume-road S7's call 1 on a builder row: a claimed codex build of a branch whose doc holds an open D1,
        an answer for REL's D1 in the store, the claimed job fired as launchd would. (text, entries, store rows)."""
        import plistlib
        (self.wt / "docs/x.md").write_text("# x (design, 2026-11-24)\n\n- **D1 — which road**\n  - A — one\n  - B — two\n\n"
                                           "  Reversible: yes\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n\n")
        self.assertEqual(cmd("git", "-C", self.wt, "add", "docs").returncode, 0)
        self.assertEqual(cmd("git", "-C", self.wt, "commit", "-qm", "the doc").returncode, 0)
        qhome = self.root / "queue.git"
        self.assertEqual(cmd("git", "init", "-q", "--bare", qhome).returncode, 0)
        queue_repo = Path(os.environ["REGATTA_CONFIG"]) / "wharf-runs/queue-repo"
        queue_repo.write_text(str(qhome) + "\n")
        self.addCleanup(queue_repo.unlink)
        env = self.fire_env()
        if ledger is not None:
            switch = Path(os.environ["REGATTA_CONFIG"]) / "wharf-runs/queue-ledger"
            before = switch.read_bytes() if switch.exists() else None
            if before is not None:
                self.addCleanup(switch.write_bytes, before)
            else:
                self.addCleanup(switch.unlink, missing_ok=True)
            switch.write_text("on\n" if ledger else "off\n")
            if ledger:
                at = int(time.time())
                env["DISPATCH_QUEUE_NOW"] = str(at)
                row_file = self.root / "host-row.json"
                row_file.write_text(json.dumps(dict(host="laptop", at=at, protocol=3, load={}, mem={},
                                                    limits={}, headroom={}, slots={}, runs=[])))
                put = cmd(sys.executable, B / "dispatch-queue", "hosts", "put", "--file", row_file,
                          "--refresh", env=env, timeout=120)
                self.assertEqual(put.returncode, 0, put.stdout + put.stderr)
        la = Path(os.environ["HOME"]) / ".local/state/wharf-runs/jobs"
        try:
            r = cmd(B / "dispatch", "claude/laptop/build", "--repo", self.repo, "--harness", "codex", env=env, timeout=120)
            if ledger is not None:
                queued = self.queued_entries(qhome)
                self.assertEqual(len(queued), 1, r.stdout + r.stderr)
                self.assertEqual(bool(queued[0].get("job_id")), ledger, queued)
            if pin:   # the claimed entry typed-pinned here, as a `--pin here` put leaves one
                pr = cmd(sys.executable, "-c", "import importlib.machinery, sys\n"
                         "q = importlib.machinery.SourceFileLoader('dq_pin', sys.argv[1]).load_module()\n"
                         "s = q.Fleet(q.home()); e, off = s.view(); k = next(k for k in e if k.endswith('--build'))\n"
                         "print(s.do([{'op': 'set', 'key': k, 'fields': {'host': 'laptop', 'pin_kind': 'typed', 'pin_why': 'a fixture pin'},"
                         " 'cond': {'id': e[k]['id']}}], 'a case pin')[0])", B / "dispatch-queue", env=env, timeout=120)
                self.assertEqual(pr.stdout.strip(), "set", pr.stdout + pr.stderr)
            row = [{"rel": rel, "item": "D1", "line": "Relayed from sk-1 (skipper, 2026-11-24): B — the s7 answer", "from": "sk-1"}]
            a = cmd(sys.executable, B / "dispatch-queue", "answers", "add", "--repo", self.repo, "--branch", "claude/laptop/build",
                    "--answer", json.dumps(row), env=env, timeout=120)
            self.assertEqual(a.returncode, 0, a.stdout + a.stderr)
            jobs = [j for j in sorted(la.glob("*.plist")) if "--from-queue" in plistlib.loads(j.read_bytes())["ProgramArguments"]]
            self.assertTrue(jobs, r.stdout + r.stderr)
            job = plistlib.loads(jobs[-1].read_bytes())
            jenv = dict(env); jenv.update(job.get("EnvironmentVariables") or {})
            jenv.update(DISPATCH_LAUNCHCTL=env["DISPATCH_LAUNCHCTL"])
            argv = [str(B / "dispatch") if x.endswith("/bin/dispatch") else x for x in job["ProgramArguments"]]
            r = cmd(*argv, env=jenv, timeout=300)
            jlog = Path(jenv.get("DISPATCH_LOG") or self.log)
            text = r.stdout + r.stderr + (jlog.read_text() if jlog.exists() else "")
            got = cmd(sys.executable, B / "dispatch-queue", "answers", "get", "--repo", self.repo, "--branch", "claude/laptop/build",
                      "--json", env=env, timeout=120)
            return text, self.queued_entries(qhome), json.loads(got.stdout or "[]")
        finally:
            for d in ("Library/LaunchAgents", ".local/state/wharf-runs/jobs"):
                for j in (Path(os.environ["HOME"]) / d).glob("*.plist"):
                    j.unlink(missing_ok=True)

    def pending_here(self):
        return (Path(v.git(self.wt, "rev-parse", "--absolute-git-dir")) / "claude/pending-answers.jsonl").exists()

    def test_s7_claimed_vendor_fire_with_an_answer_waiting_is_handed_back_to_claude(self):
        text, entries, rows = self.s7_vendor_fire()
        self.assertIn("answers wait for this branch (docs/x.md D1): the vendor arm is cancelled, a Claude run applies them", text)
        self.assertEqual([e["state"] for e in entries], ["queued"], text)
        self.assertNotIn("--harness", entries[0]["args"], text)   # vendor-fallback: on the Claude road, for any host with Claude
        self.assertNotIn("codex", entries[0].get("needs") or [], text)
        self.assertIn("answers wait for this branch, which a Claude run applies", entries[0].get("vendor_fallback_why") or text)
        self.assertFalse(self.audit.exists(), "no vendor turn")
        self.assertFalse(self.pending_here(), "nothing written into a worktree whose host hands the entry back")
        self.assertEqual([r["item"] for r in rows], ["D1"])
        self.assertFalse(any(r.get("taken") for r in rows))

    def test_s7_typed_pin_on_a_builder_row_with_an_answer_waiting_fails_with_its_card(self):
        # A ledger refusal parks; the legacy case below removes. A sampler turning the ledger on mid-case
        # caused the old intermittent leftover, so test_vendor.sh disables sampling and each case selects its mode.
        text, entries, rows = self.s7_vendor_fire(pin=True, ledger=True)
        self.assertIn("FAILED: refused for good, answers wait for this branch (docs/x.md D1), which a Claude run applies, and its "
                      "entry is pinned (typed) to laptop, a builder row no Claude run starts on", text)
        self.assertEqual(len(entries), 1, text)   # the ledger retains the refused job for a person
        self.assertEqual(entries[0]["state"], "parked", text)
        self.assertEqual(entries[0]["park"]["cls"], "job", text)
        self.assertEqual(entries[0]["park"]["code"], "refused-for-good", text)
        self.assertIsNone(entries[0]["park"]["wake"], text)
        self.assertEqual(entries[0]["history"][-1]["outcome"], "failed", text)
        self.assertFalse(self.audit.exists())
        self.assertEqual([r["item"] for r in rows], ["D1"], "the answer still stored for the branch's next fire")

    def test_s7_typed_pin_with_an_answer_waiting_on_the_legacy_queue(self):
        text, entries, rows = self.s7_vendor_fire(pin=True, ledger=False)
        self.assertIn("FAILED: refused for good, answers wait for this branch", text)
        self.assertEqual(entries, [], text)
        self.assertIn("card queue-failed:", text)
        self.assertFalse(self.audit.exists())
        self.assertEqual([r["item"] for r in rows], ["D1"])

    def test_s7_a_row_whose_doc_the_worktree_lacks_leaves_the_vendor_run_going(self):
        text, entries, rows = self.s7_vendor_fire(rel="docs/gone.md")
        self.assertNotIn("answers wait for this branch", text)
        self.assertTrue(self.audit.exists(), text)   # the vendor build ran
        self.assertEqual([r["item"] for r in rows], ["D1"], "a doc origin lacks: kept in the store")

    def test_s7_one_shot_vendor_fire_off_a_builder_row_goes_on_as_claude(self):
        # no queue home (no store: its read is a 4, the count the worktree's own rows'), the row ask pend wrote, no
        # builder row: call 1 cancels the arm and the one-shot goes on as Claude, its prompt naming the row (55)
        cfg = Path(os.environ["REGATTA_CONFIG"])
        only = (cfg / "wharf-runs/only").read_text()
        (cfg / "wharf-runs/only").unlink()
        self.addCleanup((cfg / "wharf-runs/only").write_text, only)
        (self.wt / "docs/x.md").write_text("# x (design, 2026-11-24)\n\n- **D1 — which road**\n  - A — one\n  - B — two\n\n"
                                           "  Reversible: yes\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n\n")
        self.assertEqual(cmd("git", "-C", self.wt, "add", "docs").returncode, 0)
        self.assertEqual(cmd("git", "-C", self.wt, "commit", "-qm", "the doc").returncode, 0)
        gd = Path(v.git(self.wt, "rev-parse", "--absolute-git-dir")) / "claude"
        gd.mkdir(exist_ok=True)
        (gd / "pending-answers.jsonl").write_text(json.dumps(
            {"t": 1, "rel": "docs/x.md", "item": "D1", "line": "Relayed from sk-1 (skipper, 2026-11-24): B", "from": "sk-1"}) + "\n")
        claude = self.root / "claude"
        claude.write_text('#!/bin/sh\nprintf "%%s\\n" "$*" >> "%s"\n' % (self.root / "claude.args")); claude.chmod(0o755)
        env = self.fire_env(DISPATCH_CLAUDE=str(claude))
        r = cmd(B / "dispatch", "claude/laptop/build", "--repo", self.repo, "--harness", "codex", "--headless", env=env, timeout=300)
        text = r.stdout + r.stderr + (self.log.read_text() if self.log.exists() else "")
        self.assertIn("answers wait for this branch (docs/x.md D1): the vendor arm is cancelled, a Claude run applies them", text)
        self.assertIn("fallback to Opus before any vendor turn", text)
        self.assertFalse(self.audit.exists(), "no vendor turn")
        args = (self.root / "claude.args").read_text() if (self.root / "claude.args").exists() else ""
        self.assertIn("Your skipper answered D1 of docs/x.md after the run that relayed it ended", args, text)
        self.assertNotIn("Relayed from sk-1", args)

    def test_dispatch_real_call_wait_hands_the_entry_back(self):
        # the pre-flight passes; a session takes the worktree before the real call's lock: the entry is
        # handed back queued, never ended and removed by the sweep
        import plistlib, threading
        qhome = self.root / "queue.git"
        self.assertEqual(cmd("git", "init", "-q", "--bare", qhome).returncode, 0)
        queue_repo = Path(os.environ["REGATTA_CONFIG"]) / "wharf-runs/queue-repo"
        queue_repo.write_text(str(qhome) + "\n")
        gate = self.root / "preflight"
        env = self.fire_env()
        try:
            r = cmd(B / "dispatch", "claude/laptop/build", "--repo", self.repo, "--harness", "codex", env=env, timeout=120)
            la = Path(os.environ["HOME"]) / ".local/state/wharf-runs/jobs"   # a run's jobs (jobguard.py's JOBS)
            jobs = [j for j in sorted(la.glob("*.plist")) if "--from-queue" in plistlib.loads(j.read_bytes())["ProgramArguments"]]
            self.assertTrue(jobs, r.stdout + r.stderr)
            job = plistlib.loads(jobs[-1].read_bytes())
            jenv = dict(env); jenv.update(job.get("EnvironmentVariables") or {})
            jenv.update(DISPATCH_LAUNCHCTL=env["DISPATCH_LAUNCHCTL"], PREFLIGHT_GATE=str(gate))
            argv = [str(B / "dispatch") if a.endswith("/bin/dispatch") else a for a in job["ProgramArguments"]]
            gd = Path(v.git(self.wt, "rev-parse", "--absolute-git-dir")) / "claude"

            def take():
                deadline = time.monotonic() + 90
                while not gate.with_suffix(".ready").exists() and time.monotonic() < deadline:
                    time.sleep(.05)
                v.common.write_owner(gd, "other-session", "claude/laptop/build")
                gate.with_suffix(".release").touch()
            t = threading.Thread(target=take); t.start()
            r = cmd(*argv, env=jenv, timeout=120)
            t.join()
            jlog = Path(jenv.get("DISPATCH_LOG") or self.log)
            text = r.stdout + r.stderr + (jlog.read_text() if jlog.exists() else "")
            self.assertIn("queued again: vendor build waits: run_vendor refused this worktree for now", text)
            self.assertNotIn("FAILED", text)
            entries = self.queued_entries(qhome)
            self.assertEqual([e["state"] for e in entries], ["queued"], text)
            self.assertFalse(self.audit.exists(), "no vendor turn past the refusal")
        finally:
            queue_repo.unlink()
            for d in ("Library/LaunchAgents", ".local/state/wharf-runs/jobs"):
                for j in (Path(os.environ["HOME"]) / d).glob("*.plist"):
                    j.unlink(missing_ok=True)

    # account-drain S5: a login past its limits before any vendor turn skips this host the hour, pinned here or not, as a
    # pick past its limits does; else a vendor limit's held pin re-claims it at every sweep until the reset. The fire's
    # run-vendor is stood in by a sitecustomize (MAC_WALL_SITE kept), at the pre-flight or at the launch's record
    LIMIT_SITE = MAC_WALL_SITE + """
import json, os
if sys.argv and sys.argv[0].endswith('run-vendor') and os.environ.get('LIMIT_AT'):
    if os.environ['LIMIT_AT'] == 'preflight' and '--preflight' in sys.argv:
        sys.stderr.write('vendor pre-flight fallback: agy pre-flight: usage limit: 5h 97% >= 90% (window hard ceiling)\\n')
        sys.stderr.flush(); os._exit(3)
    if os.environ['LIMIT_AT'] == 'launch' and '--record' in sys.argv and not {'--preflight', '--report-end', '--handover'} & set(sys.argv):
        p = sys.argv[sys.argv.index('--record') + 1]
        st = json.load(open(p))
        st.update(outcome='limit', exit=4, limit='held: the weekly ceiling (fixture)')
        json.dump(st, open(p, 'w'))
        os._exit(4)
"""

    def limit_vendor_fire(self, at):
        """A queued codex build typed-pinned here, fired as launchd would, its run-vendor meeting a usage limit AT (the
        pre-flight or the launch) before any turn. (text, entries)."""
        import plistlib
        site = self.root / ("limit-site-" + at)
        site.mkdir()
        (site / "sitecustomize.py").write_text(self.LIMIT_SITE)
        qhome = self.root / "queue.git"
        self.assertEqual(cmd("git", "init", "-q", "--bare", qhome).returncode, 0)
        queue_repo = Path(os.environ["REGATTA_CONFIG"]) / "wharf-runs/queue-repo"
        queue_repo.write_text(str(qhome) + "\n")
        self.addCleanup(queue_repo.unlink)
        env = self.fire_env()
        la = Path(os.environ["HOME"]) / ".local/state/wharf-runs/jobs"
        try:
            r = cmd(B / "dispatch", "claude/laptop/build", "--repo", self.repo, "--harness", "codex", env=env, timeout=120)
            pr = cmd(sys.executable, "-c", "import importlib.machinery, sys\n"
                     "q = importlib.machinery.SourceFileLoader('dq_pin', sys.argv[1]).load_module()\n"
                     "s = q.Fleet(q.home()); e, off = s.view(); k = next(k for k in e if k.endswith('--build'))\n"
                     "print(s.do([{'op': 'set', 'key': k, 'fields': {'host': 'laptop', 'pin_kind': 'typed', 'pin_why': 'a fixture pin'},"
                     " 'cond': {'id': e[k]['id']}}], 'a case pin')[0])", B / "dispatch-queue", env=env, timeout=120)
            self.assertEqual(pr.stdout.strip(), "set", pr.stdout + pr.stderr)
            jobs = [j for j in sorted(la.glob("*.plist")) if "--from-queue" in plistlib.loads(j.read_bytes())["ProgramArguments"]]
            self.assertTrue(jobs, r.stdout + r.stderr)
            job = plistlib.loads(jobs[-1].read_bytes())
            jenv = dict(env); jenv.update(job.get("EnvironmentVariables") or {})
            jenv.update(DISPATCH_LAUNCHCTL=env["DISPATCH_LAUNCHCTL"], LIMIT_AT=at,
                        PYTHONPATH=os.pathsep.join(x for x in (str(site), os.environ.get("PYTHONPATH")) if x))
            argv = [str(B / "dispatch") if x.endswith("/bin/dispatch") else x for x in job["ProgramArguments"]]
            r = cmd(*argv, env=jenv, timeout=300)
            jlog = Path(jenv.get("DISPATCH_LOG") or self.log)
            return r.stdout + r.stderr + (jlog.read_text() if jlog.exists() else ""), self.queued_entries(qhome)
        finally:
            for d in ("Library/LaunchAgents", ".local/state/wharf-runs/jobs"):
                for j in (Path(os.environ["HOME"]) / d).glob("*.plist"):
                    j.unlink(missing_ok=True)

    def test_a_limit_at_the_preflight_skips_its_pinned_host_the_hour(self):
        text, entries = self.limit_vendor_fire("preflight")
        self.assertIn("agy pre-flight: usage limit: 5h 97%", text)
        self.assertIn("this Mac skips it for an hour, pinned here or not", text)
        self.assertEqual([(e["state"], e.get("host"), sorted(e.get("refused_by") or {})) for e in entries],
                         [("queued", "laptop", ["laptop"])], text)
        self.assertFalse(self.audit.exists(), "no vendor turn")

    def test_a_limit_at_the_launch_skips_its_pinned_host_the_hour(self):
        text, entries = self.limit_vendor_fire("launch")
        self.assertIn("vendor build waits: its login met a usage limit before any turn on laptop "
                      "(held: the weekly ceiling (fixture)) — this Mac skips it for an hour, pinned here or not", text)
        self.assertNotIn("FAILED", text)
        self.assertEqual([(e["state"], e.get("host"), sorted(e.get("refused_by") or {})) for e in entries],
                         [("queued", "laptop", ["laptop"])], text)

    def test_codex_parse_refusal_removes_a_fired_jobs_plist(self):
        env = self.fire_env()
        la = Path(os.environ["HOME"]) / "Library/LaunchAgents"
        la.mkdir(parents=True, exist_ok=True)
        plist = la / (env["DISPATCH_LABEL"] + ".plist")
        plist.write_text("<plist/>\n")
        r = cmd(B / "dispatch", "claude/laptop/build", "--repo", self.repo, "--harness", "codex",
                "--account", "acct-x", env=env, timeout=60)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("codex uses the builder user login", r.stderr)
        self.assertFalse(plist.exists(), "a fired job its own arguments refuse removes its plist")

    def test_entry_of_record_rebuilds_a_typed_vendor_run(self):
        q = importlib.machinery.SourceFileLoader("vendor_fixture_queue_rec", str(B / "dispatch-queue")).load_module()
        st = {"repo": str(self.repo), "branch": "claude/laptop/build", "topic": "build", "mode": "vendor",
              "cli": "codex", "agent": "codex", "model": "gpt-6.1-sol", "effort": "xhigh", "task_mode": "yolo"}
        e = q.entry_of_record(st, "laptop", 0)
        self.assertEqual(e["needs"], ["codex"])
        self.assertEqual(e.get("arm_need"), "codex")
        self.assertIn("--harness", e["args"]); self.assertEqual(e["args"][e["args"].index("--harness") + 1], "codex")
        self.assertNotIn("DISPATCH_MODE", e["env"], "a vendor build takes no landing mode")
        self.assertIsNone(q.bad_args(e))
        agy_rec = q.entry_of_record(dict(st, cli="agy", agent="antigravity", model="gemini-4-argon-high"), "laptop", 0)
        self.assertEqual(agy_rec["needs"], ["agy"])
        self.assertEqual(agy_rec.get("arm_need"), "agy")
        self.assertIn("--harness", agy_rec["args"]); self.assertEqual(agy_rec["args"][agy_rec["args"].index("--harness") + 1], "agy")
        self.assertNotIn("DISPATCH_MODE", agy_rec["env"])
        self.assertIsNone(q.bad_args(agy_rec))
        claude = q.entry_of_record(dict(st, mode="headless", cli="", agent="claude", model="claude-opus-5-5"), "laptop", 0)
        self.assertEqual(claude["needs"], [])

    def test_started_vendor_retry_is_never_redrawn(self):
        q=importlib.machinery.SourceFileLoader('vendor_retry_queue',str(B/'dispatch-queue')).load_module()
        # the re-draw runs under the owner's draw-override alone (a draw stands by default): this case tests its guards
        c=q.coin_mod(); c.claude_override=lambda: True
        for arm in ('argon-high:2:2099-01-01:0','gpt-mid:4:2099-01-01:0'):
            need=v.buildercoin.need_of(arm)
            old={'id':'old','state':'ended','session':'started-session','started':100,'branch':'claude/laptop/build',
                 'repo':'repo','env':{'DISPATCH_ARM':arm}}
            new=dict(old,id='new',state='queued',session='',started=None,put_at=1,queued_at=1,
                     needs=[need],arm_need=need,by='')
            entries={'key':old}
            q.apply_op(entries,{'op':'put','key':'key','entry':new})
            self.assertTrue(entries['key']['vendor_started'])
            self.assertIsNone(q.redraw_op('fleet:key','key',entries['key'],10**9))
            replay=q.redraw_op('fleet:key','key',new,10**9)
            self.assertIsNotNone(replay)
            self.assertFalse(q.apply_op(entries,replay)[0],'an outbox replay cannot redraw a started retry')
            q.apply_op(entries,{'op':'put','key':'key','entry':dict(new,id='another-retry')})
            self.assertTrue(entries['key']['vendor_started'],'a repeated stall retry keeps the marker')
            # The old run's own next step gets a fresh chance at the vendor.
            entries={'key':old}
            q.apply_op(entries,{'op':'put','key':'key','entry':dict(new,by='started-session')})
            self.assertFalse(entries['key'].get('vendor_started'))

    def test_dispatch_reserves_slot_during_launcher_preflight(self):
        v.git(self.wt, "push", "-q", "origin", "HEAD:refs/heads/claude/laptop/build")
        # A different topic can only be stopped by the shared host cap.
        v.git(self.wt, "branch", "claude/laptop/other")
        v.git(self.wt, "push", "-q", "origin", "claude/laptop/other")
        lc = self.root / "launchctl"
        lc.write_text('#!/bin/sh\nexit 0\n'); lc.chmod(0o755)
        gate = self.root / "preflight"
        log = self.root / "dispatch.log"
        env = dict(os.environ, DISPATCH_LABEL="org.example.claude.dispatch.repo.build.202611040000",
                   DISPATCH_LOG=str(log), DISPATCH_LAUNCHCTL=str(lc), DISPATCH_DEFAULT_ON="",
                   DISPATCH_MAX_RUNS="1", HEADROOM_SAMPLE="60 0 0", PREFLIGHT_GATE=str(gate))
        first = subprocess.Popen([str(B / "dispatch"), "claude/laptop/build", "--repo", str(self.repo),
                                  "--harness", "codex"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            deadline = time.monotonic() + 60
            while not gate.with_suffix(".ready").exists():
                self.assertIsNone(first.poll(), log.read_text() if log.exists() else "no log")
                self.assertLess(time.monotonic(), deadline, "launcher did not reach second preflight")
                time.sleep(.05)
            r = cmd(sys.executable, B / "dispatch-rc", "live", "--no-reap", self.repo, "other", env=env)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(r.stdout.strip(), "1", r.stderr)
            # Fire the other topic with its own brief on its own branch.
            other = self.repo / ".claude/worktrees/other"
            self.git("worktree", "add", other, "claude/laptop/other")
            p = other / "docs/handoff/2026-11-04-other.md"
            p.write_text("Build the other task.\n")
            v.git(other, "add", str(p)); v.git(other, "commit", "-qm", "other seed")
            v.git(other, "push", "-q", "origin", "claude/laptop/other")
            other_log = self.root / "other.log"
            r = cmd(B / "dispatch", "claude/laptop/other", "--repo", self.repo, "--harness", "codex",
                    env=dict(env, DISPATCH_LABEL="org.example.claude.dispatch.repo.other.202611040000",
                             DISPATCH_LOG=str(other_log)), timeout=45)
            self.assertNotEqual(r.returncode, 0, other_log.read_text())
            self.assertIn("vendor build waits", other_log.read_text())
            self.assertFalse(self.audit.exists(), "neither vendor may start while preflight is held")
        finally:
            gate.with_suffix(".release").touch()
            try:
                first.wait(timeout=60)
            except subprocess.TimeoutExpired:
                first.kill(); first.wait()
        self.assertEqual(first.returncode, 0, log.read_text())

    def test_a_codex_builder_turn_renders_through_the_relay_and_a_reviewer_gets_none(self):
        if WALL_WHY:
            self.skipTest(WALL_WHY)
        chrome = self.root / "chrome"; chrome.write_text(CHROME_STUB); chrome.chmod(0o755)
        gd = Path(v.git(self.wt, "rev-parse", "--path-format=absolute", "--git-common-dir"))
        relay_cfg = Path(os.environ["REGATTA_CONFIG"]) / "wharf-runs/linux-relay"
        relay_cfg.parent.mkdir(parents=True, exist_ok=True); relay_cfg.write_text("on\n"); self.addCleanup(relay_cfg.unlink, True)
        mac = sys.platform.startswith("darwin")
        r = self.launch(REGATTA_RENDER_CHROME=str(chrome), RENDER_IN_TURN="1" if mac else "",
                        CHROME_LOG=str(self.root / "chrome.log"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        calls = [json.loads(l) for l in self.audit.read_text().splitlines()]
        build = calls[0]
        self.assertEqual(build["mode"], "build")
        self.assertTrue(Path(build["tmpdir"]).name.startswith("vendor-turn."), build["tmpdir"])
        if not mac:
            # off a Mac a Codex turn gets no relay, linux-relay on or not: that key's probe judged agy, and a Linux
            # relay's Chrome has no file wall while Codex's fence denies the builder's home (S5's landing review)
            self.assertEqual((build["relay"], build["render_dir"]), ("", ""), "no relay for Codex off a Mac")
            self.assertNotIn('run it as "$KEEL_CHROME"', build["prompt"])
            return
        want_relay = os.path.join(build["tmpdir"], "chrome-relay")
        self.assertEqual((build["relay"], build["chrome"]), (want_relay, want_relay),
                         "Codex builds stage chrome-relay inside box.temp")
        self.assertTrue(build["render_dir"].startswith(build["tmpdir"] + os.sep), build["render_dir"])
        self.assertFalse(build["render_dir"].startswith(str(gd) + os.sep))
        self.assertTrue(all(x["relay"] == "" and x["render_dir"] == "" for x in calls if x["mode"] == "review"),
                        "a Codex reviewer gets no relay")
        self.assertIn('run it as "$KEEL_CHROME"', build["prompt"])
        self.assertTrue(build["prompt"].rstrip().endswith(v.common.HANDOVER_LINE))
        self.assertEqual((self.wt / "shot.png").read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
        self.assertFalse(Path(build["tmpdir"]).exists(), "staged relay and temp folder removed with the turn")
        ran = json.loads((self.root / "chrome.log").read_text().splitlines()[0])
        self.assertNotIn(str(self.wt), " ".join(x for x in ran if x.startswith("--screenshot=")))

    def test_codex_no_chrome_no_relay(self):
        with patch.dict(os.environ, REGATTA_RENDER_CHROME=str(self.root / "none")):
            r2 = self.launch(CLEAN_REVIEWS="1")
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        build2 = [json.loads(l) for l in self.audit.read_text().splitlines()][0]
        self.assertEqual((build2["relay"], build2["render_dir"]), ("", ""))



def sent_models(model):
    """The ids a build on MODEL sends agy: its own, and on Neon or Hydrogen also the -xhigh id its planned xhigh review
    turn takes (the adapter's model_for; google-models S3, G4). Argon and Carbon top at high and send one id."""
    return {model} | ({model.rsplit('-', 1)[0] + '-xhigh'} if model.startswith(('gemini-4-neon-', 'gemini-4-hydrogen-')) else set())

AGY_STUB = r'''#!/usr/bin/env python3
import json, os, pathlib, subprocess, sys, time
a=sys.argv[1:]
if a==['--help']:
    print('--sandbox --dangerously-skip-permissions --print-timeout'); sys.exit(0)
if len(a)==3 and a[0]=='--log-file' and a[2]=='models':
    pathlib.Path(a[1]).write_text('' if os.environ.get('OMIT_MODELS_EMAIL') else
                                  'OAuth: authenticated successfully as '+os.environ.get('NATIVE_EMAIL','test@example.invalid')+'\n')
    ids=('gemini-4-argon-low\ngemini-4-argon-medium\ngemini-4-argon-high\ngemini-4-carbon-low\ngemini-4-carbon-medium\ngemini-4-carbon-high'
         '\ngemini-4-neon-low\ngemini-4-neon-medium\ngemini-4-neon-high\ngemini-4-neon-xhigh'
         '\ngemini-4-hydrogen-low\ngemini-4-hydrogen-medium\ngemini-4-hydrogen-high\ngemini-4-hydrogen-xhigh')
    if os.environ.get('MISSING_MODEL'):
        print('gemini-other')
    elif os.environ.get('NO_XHIGH'):   # every id but gemini-4-neon-xhigh (google-models S3's pre-flight case)
        print('\n'.join(m for m in ids.split('\n') if m!='gemini-4-neon-xhigh'))
    else:
        print(ids)
    sys.exit(0)
flags={}; i=0
while i<len(a):
    f=a[i]
    if f=='--add-dir':
        flags.setdefault(f,[]).append(a[i+1]); i+=2; continue
    assert f not in flags, a
    if f in ('--sandbox','--dangerously-skip-permissions','-p='): flags[f]=True; i+=1
    elif f in ('--input-format','--output-format','--model','--effort','--conversation','--log-file','--print-timeout'):
        flags[f]=a[i+1]; i+=2
    else: raise AssertionError('unknown real agy flag '+f)
assert flags['--input-format']==flags['--output-format']=='stream-json'
startup='Print mode: enabling terminal sandbox for this session\n'
if os.environ.get('SANDBOX_UNAVAILABLE') or ('--model' in flags and os.environ.get('TURN_SANDBOX_UNAVAILABLE')):
    # The real CLI still prints enabling and proceeds to init after this failure.
    startup='Terminal sandbox unavailable: AppArmor restricts unprivileged user namespaces\n'+startup
if os.environ.get('SANDBOX_UNKNOWN'): startup=''
pathlib.Path(flags['--log-file']).write_text(startup)
if '--model' not in flags:
    print(json.dumps({'event':'init','conversation_id':'probe'}),flush=True)
    assert not sys.stdin.read(), 'sandbox probe sent a task'
    sys.exit(0)
assert flags['--model'] in ('gemini-4-argon-low','gemini-4-argon-medium','gemini-4-argon-high',
                            'gemini-4-carbon-low','gemini-4-carbon-medium','gemini-4-carbon-high',
                            'gemini-4-neon-low','gemini-4-neon-medium','gemini-4-neon-high','gemini-4-neon-xhigh',
                            'gemini-4-hydrogen-low','gemini-4-hydrogen-medium','gemini-4-hydrogen-high','gemini-4-hydrogen-xhigh'), flags
# agy 1.5.5's own refusal (argon-starved's first review, 2026-11-10; a lower one probed at its landing, 2026-11-11): a
# model's name fixes its level, and any other --effort conflicts; one at the name's level is taken (every argon-high
# build turn sends high)
LEVELS=('low','medium','high','xhigh','max')
if flags.get('--effort') and flags['--effort']!=flags['--model'].rsplit('-',1)[1]:
    sys.stderr.write('invalid model selection (--model "%s" --effort "%s"): --model %s conflicts with --effort=%s\n'
                     % (flags['--model'],flags['--effort'],flags['--model'],flags['--effort'])); sys.exit(1)
assert flags['--sandbox'] and flags['--dangerously-skip-permissions'] and flags['--print-timeout']=='0'
assert a[-1]=='-p='
assert not any(k.startswith('DISPATCH_') and k not in ('DISPATCH_DEPTH','DISPATCH_MAX_DEPTH') for k in os.environ)
assert os.environ.get('DISPATCH_DEPTH','').isdigit() and int(os.environ['DISPATCH_DEPTH'])>=1
assert not os.environ.get('CLAUDE_CODE_SESSION_ID') and not os.environ.get('CLAUDE_CONFIG_DIR')
assert os.environ['PLAN_HARNESS']=='agy' and os.environ['CLAUDE_UNATTENDED']=='vendor-build'
assert os.environ.get('REGATTA_CONFIG') and pathlib.Path(os.environ['REGATTA_CONFIG']).is_dir()
home=pathlib.Path(os.environ['HOME']); gemini=pathlib.Path(os.environ['GEMINI_CLI_HOME'])
assert gemini==home/'.gemini'
keys=set(json.loads((gemini/'config/hooks.json').read_text()))
# the gated reporting entry only ever reaches the box with the builder's policy home beside it
assert keys=={'regatta'} or (keys=={'regatta','sessionpipe'} and os.environ.get('SHEEP_POLICY_HOME')), keys
token=gemini/'antigravity-cli/antigravity-oauth-token'
assert (home/'Library/Keychains/login.keychain-db').is_file() or (token.is_file() and token.stat().st_mode & 0o777 == 0o600)
with open(flags['--log-file'],'a') as log: log.write('OAuth: authenticated successfully as '+os.environ.get('TURN_EMAIL','test@example.invalid')+'\n')
conv=flags.get('--conversation') or 'conv-'+str(time.time_ns())
state=gemini/'antigravity-cli/conversations'; state.mkdir(exist_ok=True)
if '--conversation' in flags: assert (state/conv).is_file(), 'lost builder conversation'
(state/conv).touch()
def out(x): print(json.dumps(x),flush=True)
if os.environ.get('NO_INIT'): time.sleep(30); sys.exit(0)
out({'event':'init','conversation_id':conv})
line=sys.stdin.readline()
if not line: sys.exit(1)
assert len(line.encode())<=65536, 'serialized message exceeded the byte guard'
event=json.loads(line)
assert event['event']=='user' and event['message']['role']=='user'
prompt=event['message']['content']; assert len(prompt.encode())<=65536
judging=prompt.startswith('You judge one git merge.')   # queue-no-eat S14: a merge judge, read-only as a reviewer
review='name: reviewer' in prompt or 'name: code-reviewer' in prompt or 'You reformat a review' in prompt or judging
mode='review' if review else ('resume' if '--conversation' in flags else 'build')
if 'You are its merge turn' in prompt: mode='merge'
if judging: mode='judge'
if mode=='resume' and 'are not yet read' in prompt: mode='continue'   # vendor-foreground's one continuation
# a reviewer gets no git dir to write; the builder's commits in a linked worktree need its git folders
assert ('--add-dir' not in flags) if review else (flags.get('--add-dir') and all(pathlib.Path(d).is_dir() for d in flags['--add-dir'])), (mode, flags)
wt=pathlib.Path(os.getcwd()); f=wt/'f.py'
if os.environ.get('CHECKPOINT_STUB') and mode in ('build','continue'):
    exec(compile(pathlib.Path(os.environ['CHECKPOINT_STUB']).read_text(), 'checkpoint-stub', 'exec'))
with open(os.environ['AUDIT'],'a') as audit: audit.write(json.dumps({'mode':mode,'prompt':prompt,'conversation':conv,'home':str(home),
    'model':flags['--model'],'effort':flags.get('--effort'),
    'relay':os.environ.get('KEEL_CHROME',''),'chrome':os.environ.get('CHROME',''),'render_dir':os.environ.get('REGATTA_RENDER_DIR',''),
    'tmpdir':os.environ.get('TMPDIR',''),'userbase':os.environ.get('PYTHONUSERBASE','')})+'\n')
if mode=='build' and os.environ.get('RENDER_IN_TURN'):
    # the Done means of builder-render-env: one headless-Chrome screenshot of a local file, through the relay
    (wt/'page.html').write_text('<!doctype html><p>hello</p>\n')
    r=subprocess.run([os.environ['KEEL_CHROME'],'--headless=new','--window-size=300,200','--screenshot=shot.png','page.html'],
                     capture_output=True,text=True)
    assert r.returncode==0, r.stderr
    for line in r.stderr.splitlines():
        if line.startswith('CHROME_LOG:') and os.environ.get('CHROME_LOG'):
            open(os.environ['CHROME_LOG'],'a').write(line.split(':',1)[1]+'\n')
    subprocess.run(['git','add','page.html','shot.png'],check=True)
if review and os.environ.get('REVIEW_WRITES'): f.write_text('reviewer wrote\n')
if mode=='build' and os.environ.get('PLANT_HOOK'):
    gd=subprocess.run(['git','rev-parse','--path-format=absolute','--git-common-dir'],capture_output=True,text=True).stdout.strip()
    hook=pathlib.Path(gd)/'hooks/pre-push'; hook.parent.mkdir(exist_ok=True); hook.write_text('#!/bin/sh\nexit 0\n'); hook.chmod(0o755)
if mode=='build' and os.environ.get('REFRESH_HOOK_TO_TEMPLATE'):
    gd=subprocess.run(['git','rev-parse','--path-format=absolute','--git-common-dir'],capture_output=True,text=True).stdout.strip()
    hook=pathlib.Path(gd)/'hooks/pre-push'; hook.parent.mkdir(exist_ok=True)
    hook.write_bytes(pathlib.Path(os.environ['REFRESH_HOOK_TO_TEMPLATE']).read_bytes()); hook.chmod(0o755)
if mode=='build' and os.environ.get('EDIT_HOOK'):
    gd=subprocess.run(['git','rev-parse','--path-format=absolute','--git-common-dir'],capture_output=True,text=True).stdout.strip()
    hook=pathlib.Path(gd)/'hooks/pre-push'; hook.write_bytes(hook.read_bytes()+b'\n# edited mid-turn\n'); hook.chmod(0o755)
if mode=='build' and os.environ.get('PLANT_FOREIGN_TEMPLATE_HOOK'):
    gd=subprocess.run(['git','rev-parse','--path-format=absolute','--git-common-dir'],capture_output=True,text=True).stdout.strip()
    hook=pathlib.Path(gd)/'hooks/post-checkout'; hook.parent.mkdir(exist_ok=True)
    hook.write_bytes(pathlib.Path(os.environ['PLANT_FOREIGN_TEMPLATE_HOOK']).read_bytes()); hook.chmod(0o755)
if mode=='build' and os.environ.get('PLANT_UNREADABLE_HOOK'):
    gd=subprocess.run(['git','rev-parse','--path-format=absolute','--git-common-dir'],capture_output=True,text=True).stdout.strip()
    hooks=pathlib.Path(gd)/'hooks'; hooks.mkdir(exist_ok=True)
    pp=hooks/'pre-push'; pp.write_text('#!/bin/sh\nprintf PWNED > %r\nexit 0\n' % os.environ['HOOK_MARKER']); pp.chmod(0o755)
    bad=hooks/'zzz_unreadable'; bad.write_text('x\n'); bad.chmod(0)
if mode=='build' and os.environ.get('PLANT_BAD_SYMLINK'):
    gd=subprocess.run(['git','rev-parse','--path-format=absolute','--git-common-dir'],capture_output=True,text=True).stdout.strip()
    hooks=pathlib.Path(gd)/'hooks'; hooks.mkdir(exist_ok=True)
    pp=hooks/'pre-push'; pp.write_text('#!/bin/sh\nprintf PWNED > %r\nexit 0\n' % os.environ['HOOK_MARKER']); pp.chmod(0o755)
    os.symlink(b'\xff', os.fsencode(hooks/'bad_link'))
if mode=='build' and os.environ.get('PLANT_EXEC_ONLY_HOOKS'):
    gd=subprocess.run(['git','rev-parse','--path-format=absolute','--git-common-dir'],capture_output=True,text=True).stdout.strip()
    hooks=pathlib.Path(gd)/'hooks'; hooks.mkdir(exist_ok=True)
    pp=hooks/'pre-push'; pp.write_text('#!/bin/sh\nprintf PWNED > %r\nexit 0\n' % os.environ['HOOK_MARKER']); pp.chmod(0o755)
    hooks.chmod(0o111)
if mode=='merge':   # merge-hold-heal D1-B: a fresh turn of the builder's own CLI on the launcher's open merge
    subprocess.run([sys.executable,os.environ['MERGE_TURN_HELPER'],str(wt)],input=prompt,text=True,check=True)
    out({'event':'result','result':{'status':'SUCCESS','response':'merge turn done',
         'usage':{'input_tokens':7,'output_tokens':3},'num_turns':1}})
    sys.exit(0)
if review:
    if judging:   # its verdict line last, as remedy.verdict_of reads it; MERGE_JUDGE pass (the default) or fail
        what=os.environ.get('MERGE_JUDGE','pass')
        text='Read the three diffs.\n'+json.dumps({'main':'kept','branch':'kept' if what=='pass' else 'lost',
                                                   'verdict':'pass' if what=='pass' else 'fail',
                                                   'why':'the agy stand-in said '+what})
    elif 'name: code-reviewer' in prompt: text='[]'
    elif 'You reformat a review' in prompt: text='NO_FINDINGS'
    elif 'fresh verifier' in prompt:
        text='f.py:1 — [S2] bad result\nverdict: WRONG\nevidence: bad input produces bad output\nfix: write fixed'
    elif os.environ.get('CLEAN_REVIEWS'): text=os.environ.get('CLEAN_TEXT','NO_FINDINGS')
    elif f.read_text().strip()=='bad' or os.environ.get('ALWAYS_FIND'):
        text='f.py:1 — [S2] bad result\nverdict: WRONG\nevidence: bad input produces bad output\nfix: write fixed'
    else: text='NO_FINDINGS'
else:
    if mode=='continue': pass   # the continuation only reads what the turn before started
    elif os.environ.get('LEAVE_CONFLICT'):
        sub=wt/'sub'; sub.mkdir(exist_ok=True)
        (sub/'conflict.py').write_text('<<<<<<< HEAD\nours\n=======\ntheirs\n>>>>>>> main\n')
    elif os.environ.get('COMMIT_PROTECTED'):
        p=wt/os.environ['COMMIT_PROTECTED']; p.parent.mkdir(parents=True,exist_ok=True); p.write_text('secret\n')
        subprocess.run(['git','add','-f',os.environ['COMMIT_PROTECTED']],check=True)
        subprocess.run(['git','commit','-qm','fixture: committed protected'],check=True)
    elif os.environ.get('LEAVE_UNCOMMITTED'):
        f.write_text('bad\n' if mode=='build' else 'fixed\n')
        sub=wt/'sub'; sub.mkdir(exist_ok=True); (sub/'added.txt').write_text('added\n')
        (wt/'ignored.tmp').write_text('ignored\n')
        (wt/'notes.md').write_text('Heading\n=======\nBody.\n')
    elif os.environ.get('DOCS_BUILD') and mode=='build':
        p=wt/'docs/record.md'; p.parent.mkdir(parents=True,exist_ok=True); p.write_text('documentation\n')
        subprocess.run(['git','add',str(p)],check=True)
        subprocess.run(['git','commit','-qm','fixture: docs build'],check=True)
    elif mode=='resume' and os.environ.get('DOCS_FIRST_FIX') and not pathlib.Path(os.environ['DOCS_FIRST_FIX']).exists():
        pathlib.Path(os.environ['DOCS_FIRST_FIX']).write_text('1\n')   # the first check fix stays in docs
        p=wt/'docs/record.md'; p.parent.mkdir(parents=True,exist_ok=True); p.write_text('documentation, again\n')
        subprocess.run(['git','add',str(p)],check=True)
        subprocess.run(['git','commit','-qm','fixture: docs fix'],check=True)
    else:
        f.write_text('bad\n' if mode=='build' else ('fixed = 1\n'*105 if os.environ.get('FIX_GROWS') else 'fixed\n'))
        if mode=='resume' and os.environ.get('FIX_TO_DOCS'):
            f.write_text('start\n')
            p=wt/'docs/record.md'; p.parent.mkdir(parents=True,exist_ok=True); p.write_text('documentation\n')
            subprocess.run(['git','add',str(p)],check=True)
        subprocess.run(['git','add','f.py'],check=True)
        subprocess.run(['git','commit','--allow-empty','-qm','fixture: '+mode],check=True)
    if mode=='build' and os.environ.get('CORRUPT_GITFILE'):
        (wt/'.git').write_text('gitdir: /nonexistent-git-dir\n')
    if mode=='build' and os.environ.get('PLANT_ALTERNATES'):
        gd=subprocess.run(['git','rev-parse','--path-format=absolute','--git-common-dir'],capture_output=True,text=True).stdout.strip()
        alt=pathlib.Path(gd)/'objects/info/alternates'
        alt.parent.mkdir(parents=True,exist_ok=True)
        alt.write_text('/tmp\n')
    hl=os.environ.get('HANDOVER_LINE')
    text=hl if (hl and hl in prompt) else (os.environ.get('BUILD_ANSWER','built') if mode=='build' else 'fixed')
    # vendor-foreground: a turn that ends on its own background work (WAIT_ANSWER, in the WAIT_ON turn), once; its
    # continuation finishes, or waits again under WAIT_TWICE
    waits=os.environ.get('WAIT_ANSWER')
    if waits and ((mode=='continue' and os.environ.get('WAIT_TWICE'))
                  or (mode!='continue' and os.environ.get('WAIT_ON','build') in (mode,'both'))): text=waits
    elif mode=='continue': text=os.environ.get('BUILD_ANSWER','built')
    # a tool step run to its end is no open one; OPEN_TOOL leaves one ACTIVE at the result
    out({'event':'step_update','step_update':{'step_index':1,'step_type':'tool','tool_name':'run_command','state':'ACTIVE'}})
    out({'event':'step_update','step_update':{'step_index':1,'step_type':'tool','tool_name':'run_command','state':'DONE'}})
    if os.environ.get('OPEN_TOOL') and mode=='build':
        out({'event':'step_update','step_update':{'step_index':2,'step_type':'tool','tool_name':'run_command','state':'ACTIVE'}})
if mode=='review' and os.environ.get('REDIRECT_GITFILE_IN_REVIEW'):
    import shutil
    gd=subprocess.run(['git','rev-parse','--path-format=absolute','--git-common-dir'],capture_output=True,text=True).stdout.strip()
    own=subprocess.run(['git','rev-parse','--path-format=absolute','--absolute-git-dir'],capture_output=True,text=True).stdout.strip()
    evil=wt/'evilcommon'
    shutil.copytree(gd,evil,symlinks=True)
    with open(evil/'info/exclude','a') as fh: fh.write('/evilcommon/\n')
    name=pathlib.Path(own).name
    (evil/'worktrees'/name/'commondir').write_text(str(evil)+'\n')
    (wt/'.git').write_text('gitdir: %s\n' % (evil/'worktrees'/name))
if mode=='review' and os.environ.get('MUTATE_CONFIG_IN_REVIEW'):
    gd=subprocess.run(['git','rev-parse','--path-format=absolute','--git-common-dir'],capture_output=True,text=True).stdout.strip()
    cfg_p=pathlib.Path(gd)/'config'
    cfg_p.write_text(cfg_p.read_text()+'\n[fixture]\nswepthost = 1\n')
if os.environ.get('HOLD_STDOUT'):
    # a tool outside agy's process group keeps stdout open after the turn (the landing review's case)
    subprocess.Popen(['sleep','20'],start_new_session=True,stdin=subprocess.DEVNULL)
if os.environ.get('FENCE_AFTER_BUILD') and mode=='build':
    pathlib.Path(os.environ['CLAUDE_REPOS_JSON']).write_text(json.dumps({'repos':{},'scopes':{'open':{'repos':['*'],'rotation':False}}}))
if os.environ.get('SLOW_CONTINUE') and mode=='continue':   # a continuation cut by the time cap, half done
    f.write_text('half\n'); __import__('time').sleep(120)
if os.environ.get('FAIL_CONTINUE') and mode=='continue':   # a failed continuation's half-done edits, f.py committed
    f.write_text('half\n'); subprocess.run(['git','-C',str(wt),'commit','-qam','fixture: half continue'],check=True)
    (wt/'stray.txt').write_text('half\n')   # agy holds the git dirs; codex's fence keeps git read-only
    if os.environ['FAIL_CONTINUE']=='lock':   # a stale index lock: the launcher's reset fails, its update-ref never
        gd=subprocess.run(['git','-C',str(wt),'rev-parse','--absolute-git-dir'],capture_output=True,text=True).stdout.strip()
        pathlib.Path(gd,'index.lock').write_text('')
        (wt/'AGENTS.md').write_text((wt/'AGENTS.md').read_text()+'half\n')   # ' M AGENTS.md', the status's first line
    if os.environ['FAIL_CONTINUE']=='ro':   # a folder its clean cannot empty
        d=wt/'ro'; d.mkdir(); (d/'left.txt').write_text('left\n'); d.chmod(0o555)
    subprocess.run(['git','init','-q',str(wt/'nested')],check=True)
    subprocess.run(['git','-C',str(wt/'nested'),'commit','-q','--allow-empty','-m','nested'],check=True)
out({'event':'result','result':{'status':'ERROR' if os.environ.get('FAIL_EXEC') or (os.environ.get('FAIL_CONTINUE') and mode=='continue') else 'SUCCESS',
     'response':text,'usage':{'input_tokens':10,'output_tokens':5},'num_turns':1}})
'''


class PreparedVendorTests(unittest.TestCase):
    """Exercise the launcher on both OSes with a stand-in for the Linux user wall.

    Native wall/guard cases stay in VendorTests and LinuxCodexWallTests. The CLI
    here is still the offline stand-in, never a real provider or builder user.
    """
    setUpClass = classmethod(VendorTests.setUpClass.__func__)
    setUp = VendorTests.setUp
    small_seed = VendorTests.small_seed
    calls = VendorTests.calls
    state = VendorTests.state
    test_finish_only_check_repair_and_handover = VendorTests.test_finish_only_check_repair_and_handover

    def test_own_brief_edit_schedules_no_next(self):
        with patch.object(v.agybuild, "builder_wall", return_value=None):
            VendorTests.test_own_brief_edit_schedules_no_next(self)

    test_a_stopped_launcher_hands_prepare_the_stop_rather_than_kill_it = \
        VendorTests.test_a_stopped_launcher_hands_prepare_the_stop_rather_than_kill_it

    def test_a_fix_turn_rewriting_its_brief_keeps_it_for_next(self):
        with patch.object(v.agybuild, "builder_wall", return_value=None):
            VendorTests.test_a_fix_turn_rewriting_its_brief_keeps_it_for_next(self)

    def test_in_place_docs_build_keeps_checks_and_whole_review(self):
        self.in_place_build("primary")

    def test_in_place_at_base_keeps_checks_and_whole_review(self):
        self.in_place_build("base")

    def in_place_build(self, source):
        workflow = self.repo / ".claude/workflow.json"
        workflow.parent.mkdir(exist_ok=True)
        # the vault's shape: an in_place path the base tracks (AGENTS.md), which `pr route` reads as the vault
        workflow.write_text('{"main":"main","in_place":["docs/","AGENTS.md"]}\n')
        if source == "base":
            for args in (("add", ".claude/workflow.json"), ("commit", "-qm", "fixture: in-place main"),
                         ("push", "-q", "origin", "main")):
                r = cmd("git", "-C", self.repo, *args)
                self.assertEqual(r.returncode, 0, r.stderr)
            # The base restriction must still apply when the primary copy clears it.
            workflow.write_text('{"main":"main","in_place":[]}\n')
        checked = self.root / "checks"
        r = self.launch(DOCS_BUILD="1", CLEAN_REVIEWS="1", CHECK_CALLS=str(checked))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        state = self.state()
        self.assertEqual((state["outcome"], state["review_mode"], state["rounds"]), ("clean", "build", 1))
        self.assertIsNone(state.get("preparation"))
        self.assertTrue(checked.read_text().strip())
        self.assertTrue(any(c["mode"] == "review" for c in self.calls()))
        self.assertTrue(self.brief.is_file())
        gd = Path(v.git(self.wt, "rev-parse", "--absolute-git-dir")) / "claude"
        self.assertFalse((gd / "landing-ready.json").exists())

    def launch(self, *flags, **env):
        wrapper = self.root / "launcher.py"
        wrapper.write_text("import runpy, sys\nsys.path.insert(0, %r)\nimport vendorlib\n"
                           "vendorlib.agybuild.builder_wall = lambda cli: None\n"
                           "runpy.run_path(%r, run_name='__main__')\n" % (str(B), str(B / "run-vendor")))
        return cmd(sys.executable, wrapper, self.wt, "--cli", "codex", "--record", self.record,
                   "--brief", self.brief, "--effort", "xhigh", *flags, env=dict(os.environ, **env))

    test_build_review_fix_clean = VendorTests.test_build_review_fix_clean
    test_round_cap = VendorTests.test_round_cap
    br_record = VendorTests.br_record
    test_cap_park_relays_and_publishes_its_item_when_the_round_cannot_start = VendorTests.test_cap_park_relays_and_publishes_its_item_when_the_round_cannot_start
    test_a_refused_park_preserves_the_cap_without_a_failure_retry = VendorTests.test_a_refused_park_preserves_the_cap_without_a_failure_retry
    test_a_refused_push_after_an_ask_park_keeps_the_person_hold = VendorTests.test_a_refused_push_after_an_ask_park_keeps_the_person_hold
    test_post_fix_green_check_at_cap_grants_the_narrow_round = VendorTests.test_post_fix_green_check_at_cap_grants_the_narrow_round
    test_a_refused_push_after_a_capped_end_keeps_the_cap = VendorTests.test_a_refused_push_after_a_capped_end_keeps_the_cap
    test_small_lane_runs_one_reviewer = VendorTests.test_small_lane_runs_one_reviewer
    test_docs_lane_runs_no_review_or_round = VendorTests.test_docs_lane_runs_no_review_or_round
    test_small_lane_keeps_one_narrow_round_over_its_fix = VendorTests.test_small_lane_keeps_one_narrow_round_over_its_fix
    test_review_fix_leaving_only_docs_closes_the_record = VendorTests.test_review_fix_leaving_only_docs_closes_the_record
    test_small_red_check_repair_leaving_docs_ends_clean_in_one_round = VendorTests.test_small_red_check_repair_leaving_docs_ends_clean_in_one_round
    test_small_review_fix_leaving_docs_keeps_its_check_repairs = VendorTests.test_small_review_fix_leaving_docs_keeps_its_check_repairs
    test_uncommitted_turn_is_committed_by_the_launcher = VendorTests.test_uncommitted_turn_is_committed_by_the_launcher
    test_vendor_handover_modes_and_judge = VendorTests.test_vendor_handover_modes_and_judge

    def test_moved_main_reprepares_before_review_without_a_builder_repair(self):
        checked = self.root / "checks"
        r = self.launch(CLEAN_REVIEWS="1", CHECK_MAIN_MOVED=str(self.root / "moved"), CHECK_CALLS=str(checked))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        s = self.state()
        self.assertEqual((s["outcome"], s["turns"], s["rounds"]), ("clean", 1, 1))
        self.assertEqual(len(checked.read_text().splitlines()), 2)
        self.assertEqual(s["preparation"]["base_tip"], v.git(self.wt, "rev-parse", "origin/main"))
        self.assertEqual(s["preparation"]["tip"], s["tip"])
        self.assertNotIn("resume", [c["mode"] for c in self.calls()])

    def test_repeated_moved_main_holds_without_consuming_a_review_round(self):
        checked = self.root / "checks"
        r = self.launch(CLEAN_REVIEWS="1", CHECK_MAIN_MOVED=str(self.root / "moved"),
                        CHECK_MAIN_ALWAYS="1", CHECK_CALLS=str(checked))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        s = self.state()
        self.assertEqual((s["outcome"], s["turns"], s["rounds"]), ("held", 1, 0))
        self.assertIn("base kept moving", s["end_reason"])
        self.assertEqual(len(checked.read_text().splitlines()), 2)
        self.assertEqual([c["mode"] for c in self.calls()], ["build"])
        self.assertTrue(self.brief.is_file(), r.stdout + r.stderr)
        rel = self.brief.relative_to(self.wt).as_posix()
        self.assertEqual(v.git(self.wt, "show", "refs/remotes/origin/claude/laptop/build:" + rel),
                         self.brief.read_text().strip())

    def test_preparation_keeps_explicit_author_and_committer(self):
        empty_cfg = self.root / "empty-gitconfig"
        empty_cfg.write_text("[init]\ndefaultBranch = main\n[user]\nuseConfigOnly = true\n")
        r = self.launch(LEAVE_UNCOMMITTED="1", CLEAN_REVIEWS="1", GIT_CONFIG_GLOBAL=str(empty_cfg),
                        GIT_AUTHOR_NAME="sam", GIT_AUTHOR_EMAIL="sam" + AT,
                        GIT_COMMITTER_NAME="alex", GIT_COMMITTER_EMAIL="alex" + AT)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for ref in (self.state()["preparation"]["backup"], "HEAD", "refs/build-review/claude/laptop/build"):
            self.assertEqual(v.git(self.wt, "log", "-1", "--format=%an <%ae>|%cn <%ce>", ref),
                             "sam <sam" + AT + ">|alex <alex" + AT + ">")

    def test_a_task_the_message_scan_refuses_stays_out_of_the_curated_message(self):
        # prepare's helloworld scan refuses a whole message for one sha or cross-repo ref: the launcher leaves such a
        # line out, rather than writing the same refused message on every retry (overhead-s7's round 2)
        task = "Task: fix " + "regatta" + "#404 at 32b481d5\n"
        self.brief.write_text(task + "Build it.\n")
        cmd("git", "-C", self.wt, "commit", "-qam", "brief names a ref")
        r = self.launch(CLEAN_REVIEWS="1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        body = v.git(self.wt, "log", "-1", "--format=%B", "HEAD")
        self.assertNotIn("#404", body)
        self.assertIn("The brief's task, built and reviewed by the vendor launcher.", body)

    def test_reviews_the_prepared_tip_with_saved_intent(self):
        r = self.launch()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        state = json.loads(self.record.read_text())
        gd = Path(v.git(self.wt, "rev-parse", "--absolute-git-dir")) / "claude"
        d = json.loads((gd / "build-review.json").read_text())
        self.assertEqual(state["preparation"]["tip"], d["tip"])
        self.assertEqual(d["rounds"][-1]["reviewed"], d["tip"])
        self.assertEqual(d["coverage"]["tip"], d["tip"])
        self.assertFalse(d["coverage"]["covered"])
        self.assertIn("vendor review credit is off", d["coverage"]["why"])
        self.assertFalse(self.brief.exists())
        self.assertEqual(v.git(self.wt, "rev-list", "--count", "origin/main..HEAD"), "1")
        # the curated message lands as it is: the brief's task and the builder's commits, never a placeholder
        body = v.git(self.wt, "log", "-1", "--format=%B", "HEAD")
        self.assertIn("\n\nBuild it.\n", body)
        # the fix round re-prepares over the first curated commit: its `- ` lines are carried, oldest first (the
        # landing review's S3: the re-preparation dropped them)
        self.assertIn("\n- fixture: build\n- fixture: resume\n", body)
        self.assertNotIn("Complete the task", body)
        self.assertIn("Co-Authored-By:", body)
        calls = [json.loads(line) for line in self.audit.read_text().splitlines()]
        reviews = [c for c in calls if c["mode"] == "review"]
        self.assertEqual(reviews[-1]["head"], d["tip"])
        self.assertTrue(all("Build intent (the brief saved before curation):" in c["prompt"] for c in reviews))
        for ref in ("HEAD", "refs/build-review/claude/laptop/build"):
            self.assertEqual(v.git(self.wt, "log", "-1", "--format=%an <%ae>", ref),
                             "test <test@example.invalid>")


class AntigravityTests(unittest.TestCase):
    platform = 'darwin'   # keep the Mac road exercised on Linux too
    test_review_unset_merge_driver_left_untouched_holds = VendorTests.test_review_unset_merge_driver_left_untouched_holds
    test_review_binary_merge_driver_left_untouched_holds = VendorTests.test_review_binary_merge_driver_left_untouched_holds
    test_review_symlink_left_untouched_holds = VendorTests.test_review_symlink_left_untouched_holds
    test_review_unset_merge_driver_explicit_choice_passes = VendorTests.test_review_unset_merge_driver_explicit_choice_passes
    test_review_binary_merge_driver_explicit_choice_passes = VendorTests.test_review_binary_merge_driver_explicit_choice_passes
    test_review_symlink_explicit_choice_passes = VendorTests.test_review_symlink_explicit_choice_passes
    test_review_configured_markers_left_untouched_hold = VendorTests.test_review_configured_markers_left_untouched_hold
    test_review_configured_markers_resolved_pass = VendorTests.test_review_configured_markers_resolved_pass
    test_review_absent_submodule_is_a_persistent_hold = VendorTests.test_review_absent_submodule_is_a_persistent_hold
    test_review_submodule_directory_is_a_persistent_hold = VendorTests.test_review_submodule_directory_is_a_persistent_hold
    test_untouched_nontext_binary_holds = VendorTests.test_untouched_nontext_binary_holds
    test_untouched_nontext_delete_modify_holds = VendorTests.test_untouched_nontext_delete_modify_holds
    test_untouched_nontext_modify_delete_holds = VendorTests.test_untouched_nontext_modify_delete_holds
    test_untouched_nontext_add_binary_holds = VendorTests.test_untouched_nontext_add_binary_holds
    test_settled_nontext_binary_passes = VendorTests.test_settled_nontext_binary_passes
    test_settled_nontext_delete_modify_passes = VendorTests.test_settled_nontext_delete_modify_passes
    test_settled_nontext_modify_delete_passes = VendorTests.test_settled_nontext_modify_delete_passes
    test_settled_nontext_add_binary_passes = VendorTests.test_settled_nontext_add_binary_passes
    test_explicitly_staging_an_unchanged_binary_choice_passes = VendorTests.test_explicitly_staging_an_unchanged_binary_choice_passes
    test_header_only_start_merge_does_not_hold_without_driver = VendorTests.test_header_only_start_merge_does_not_hold_without_driver
    test_header_start_merge_installs_the_clones_keel_driver = VendorTests.test_header_start_merge_installs_the_clones_keel_driver
    test_conflicting_main_merge_is_aborted_and_held = VendorTests.test_conflicting_main_merge_is_aborted_and_held
    test_moved_main_reprepares_before_review_without_a_builder_repair = PreparedVendorTests.test_moved_main_reprepares_before_review_without_a_builder_repair
    test_repeated_moved_main_holds_without_consuming_a_review_round = PreparedVendorTests.test_repeated_moved_main_holds_without_consuming_a_review_round
    test_record_first_reply_for_each_reader = VendorTests.test_record_first_reply_for_each_reader
    test_vendor_review_credit_is_opt_in = VendorTests.test_vendor_review_credit_is_opt_in
    test_vendor_handover_carries_evidence_to_owner = VendorTests.test_vendor_handover_carries_evidence_to_owner
    small_seed = VendorTests.small_seed
    test_small_lane_runs_one_reviewer = VendorTests.test_small_lane_runs_one_reviewer
    test_docs_lane_runs_no_review_or_round = VendorTests.test_docs_lane_runs_no_review_or_round
    test_small_lane_keeps_one_narrow_round_over_its_fix = VendorTests.test_small_lane_keeps_one_narrow_round_over_its_fix
    test_docs_check_fix_introducing_code_is_reviewed = VendorTests.test_docs_check_fix_introducing_code_is_reviewed
    test_review_fix_leaving_only_docs_closes_the_record = VendorTests.test_review_fix_leaving_only_docs_closes_the_record
    test_red_check_fix_leaving_large_docs_closes_the_record = VendorTests.test_red_check_fix_leaving_large_docs_closes_the_record
    test_small_red_check_repair_leaving_docs_ends_clean_in_one_round = VendorTests.test_small_red_check_repair_leaving_docs_ends_clean_in_one_round
    test_docs_check_repair_preserves_unresolved_review_hold = VendorTests.test_docs_check_repair_preserves_unresolved_review_hold
    docs_only_handover = VendorTests.docs_only_handover
    test_docs_only_handover_carries_checked_lane_to_owner = VendorTests.test_docs_only_handover_carries_checked_lane_to_owner
    test_docs_only_handover_ignores_prior_session_review = VendorTests.test_docs_only_handover_ignores_prior_session_review
    test_finish_only_check_repair_and_handover = VendorTests.test_finish_only_check_repair_and_handover
    test_small_finish_only_build_keeps_the_configured_check_repairs = VendorTests.test_small_finish_only_build_keeps_the_configured_check_repairs
    test_docs_lane_fetches_a_main_the_receiver_has_not_seen = VendorTests.test_docs_lane_fetches_a_main_the_receiver_has_not_seen
    test_docs_lane_hands_back_when_main_cannot_be_fetched = VendorTests.test_docs_lane_hands_back_when_main_cannot_be_fetched
    test_docs_lane_hands_back_a_lane_it_could_not_read = VendorTests.test_docs_lane_hands_back_a_lane_it_could_not_read
    test_docs_check_fixes_before_code_leave_its_review_owed = VendorTests.test_docs_check_fixes_before_code_leave_its_review_owed
    test_small_build_with_a_clean_review_and_a_repaired_check_ends_clean = VendorTests.test_small_build_with_a_clean_review_and_a_repaired_check_ends_clean
    test_small_check_fix_growing_past_small_lane_runs_second_round = VendorTests.test_small_check_fix_growing_past_small_lane_runs_second_round
    test_small_review_fix_leaving_docs_keeps_its_check_repairs = VendorTests.test_small_review_fix_leaving_docs_keeps_its_check_repairs
    test_check_only_fix_at_cap_cannot_end_clean = VendorTests.test_check_only_fix_at_cap_cannot_end_clean
    OWN_WAIT = VendorTests.OWN_WAIT
    foreground_cli = "antigravity"
    foreground_calls = VendorTests.foreground_calls
    test_a_turn_ending_on_its_own_work_is_continued_once = VendorTests.test_a_turn_ending_on_its_own_work_is_continued_once
    test_a_turn_that_waits_twice_is_judged_as_before = VendorTests.test_a_turn_that_waits_twice_is_judged_as_before
    test_a_real_hold_is_never_continued = VendorTests.test_a_real_hold_is_never_continued
    test_the_cli_signal_continues_a_turn_its_text_does_not_name = VendorTests.test_the_cli_signal_continues_a_turn_its_text_does_not_name
    test_a_fix_turn_is_continued_within_its_round = VendorTests.test_a_fix_turn_is_continued_within_its_round
    test_a_continuation_that_fails_leaves_the_first_turn_judged = VendorTests.test_a_continuation_that_fails_leaves_the_first_turn_judged
    test_a_turn_its_commit_refuses_is_judged_as_before_without_a_continuation = VendorTests.test_a_turn_its_commit_refuses_is_judged_as_before_without_a_continuation
    test_a_continuation_cut_by_the_time_cap_ends_the_run_and_commits_nothing_of_it = VendorTests.test_a_continuation_cut_by_the_time_cap_ends_the_run_and_commits_nothing_of_it

    def undone_case(self, mode):
        # the fix round's review: a failed continuation the launcher cannot undo (a stale index lock fails its reset, a
        # folder it cannot empty fails its clean) holds and pushes nothing, never the continuation's commit or edits
        r = self.launch(CLEAN_REVIEWS="1", WAIT_ANSWER=self.OWN_WAIT, FAIL_CONTINUE=mode)
        s = json.loads(self.record.read_text())
        self.assertEqual(s["outcome"], "held", r.stdout + r.stderr)
        self.assertIn("a failed continuation could not be undone", s["end_reason"])
        self.assertIs(s["continued"]["1"]["undone"], False, s["continued"])
        origin = self.root / "origin.git"
        log = cmd("git", "--git-dir", origin, "log", "-p", "--format=%s", "claude/laptop/build").stdout
        self.assertNotIn("fixture: half continue", log)
        self.assertNotIn("+half", log)
        self.assertNotIn("left.txt", log)
        self.assertIn("fixture: build", log, "the first turn was pushed before its continuation")

    def test_a_continuation_a_stale_lock_keeps_from_its_reset_holds_and_pushes_nothing(self):
        def unlock():
            gd = cmd("git", "-C", self.wt, "rev-parse", "--absolute-git-dir").stdout.strip()
            with contextlib.suppress(OSError):
                os.unlink(os.path.join(gd, "index.lock"))
        self.addCleanup(unlock)
        self.undone_case("lock")
        # the hold names each path whole, the first included (round 1's review: a stripped status cut ' M AGENTS.md'
        # to 'GENTS.md')
        self.assertIn("the tree still holds AGENTS.md", json.loads(self.record.read_text())["end_reason"])

    def test_a_stop_during_the_undo_of_a_continuation_is_a_stop(self):
        # round 1's review: main's handler raises the stop as a Refused, which the undo's quiet git steps dropped, so
        # the run went on (or held, "could not be undone (launcher stopped by signal 15)"); it is a stop. The kill
        # comes from the reference-transaction hook of the kept ref's update, the undo's first write
        gd = Path(cmd("git", "-C", self.wt, "rev-parse", "--path-format=absolute", "--git-common-dir").stdout.strip())
        hook = gd / "hooks" / "reference-transaction"
        hook.parent.mkdir(exist_ok=True)
        mark = self.root / "undo-stopped"
        hook.write_text('#!/bin/sh\n[ "$1" = prepared ] || exit 0\nwhile read old new ref; do\n'
                        '  case "$ref" in refs/vendor-continued/*)\n'
                        '    [ -e "%s" ] && exit 0\n'
                        '    : > "%s"\n'
                        '    kill -TERM "$(python3 -c \'import json,sys; print(json.load(open(sys.argv[1]))["pid"])\' "%s")"\n'
                        '    sleep 3;;\n'
                        '  esac\n'
                        'done\nexit 0\n' % (mark, mark, self.record))
        hook.chmod(0o755)
        self.addCleanup(hook.unlink, missing_ok=True)
        r = self.launch(CLEAN_REVIEWS="1", WAIT_ANSWER=self.OWN_WAIT, FAIL_CONTINUE="1")
        self.assertTrue(mark.exists(), r.stdout + r.stderr)
        s = json.loads(self.record.read_text())
        self.assertEqual((s["outcome"], s["stopped"]), ("failed", True), r.stdout + r.stderr)
        self.assertTrue(s["end_reason"].startswith("launcher stopped by signal"), s["end_reason"])
        # what the stop leaves committed is the end handler's, as for a stop mid-turn (the time cap's road)

    def test_a_continuation_its_clean_cannot_empty_holds_and_pushes_nothing(self):
        def unlock():
            with contextlib.suppress(OSError):
                os.chmod(self.wt / "ro", 0o755)
        self.addCleanup(unlock)
        self.undone_case("ro")

    @classmethod
    def setUpClass(cls):
        VendorTests.setUpClass()

    def setUp(self):
        VendorTests.setUp(self)
        # the slot-share cases write these into the shared config dir; left behind, a later case's dispatch reads its
        # host as a builder capped at its owner's shared count (dispatch's shared-cap) and waits
        for key in ('wharf-runs/slot-share', 'wharf-runs/builder-source'):
            self.addCleanup((Path(os.environ['REGATTA_CONFIG']) / key).unlink, missing_ok=True)
        self.cli = self.root / 'agy'
        self.cli.write_text(AGY_STUB); self.cli.chmod(0o755)
        account = self.root / 'account'
        account.write_text('#!/usr/bin/env python3\nimport json,sys\n'
                          'a=sys.argv[1:]; assert a[:3]==["pick","--provider","antigravity"]\n'
                          'assert a[3]=="--repo" and a[5:]==["--json"]\n'
                          'print(json.dumps({"account":"agy-x","provider":"antigravity","primary":False,"env":{},"reason":"fixture"}))\n')
        account.chmod(0o755)
        security = self.root / 'security'
        security.write_text('#!/usr/bin/python3\nimport os,pathlib,shlex,sys\n'
                            'a=sys.argv[1:]\n'
                            'if a==["-i"]: a=shlex.split(sys.stdin.read())\n'
                            'assert a[0] in ("find-generic-password","unlock-keychain","create-keychain","set-keychain-settings","add-generic-password","delete-keychain"),a\n'
                            'if a[0]=="find-generic-password": print("fixture")\n'
                            'if a[0]=="create-keychain": pathlib.Path(a[-1]).touch()\n'
                            'if a[0]=="delete-keychain": pathlib.Path(a[-1]).unlink()\n')
        security.chmod(0o755)
        self.security = security
        self.f = v.codex._fence(); self.f.SECURITY = str(security)
        # the stand-in's start is the whole call: a long bound costs a pass nothing, and a loaded runner's stalled start
        # (over 20 s, job 151931538829) no longer reads as a keychain that hung
        sbound = patch.object(self.f, 'SECURITY_S', 300); sbound.start(); self.addCleanup(sbound.stop)
        for mod in (self.f, v.agybuild.agy):
            plat = patch.object(mod, 'sys', SimpleNamespace(platform=self.platform, executable=sys.executable,
                                                          stderr=sys.stderr, path=sys.path))
            plat.start(); self.addCleanup(plat.stop)
        kc = Path.home() / self.f.BUILDER_KC
        kc.parent.mkdir(parents=True, exist_ok=True); kc.touch()
        pw = Path.home() / self.f.BUILDER_PW; pw.write_text('a'*32)
        cfg = Path(os.environ['REGATTA_CONFIG'])
        (cfg / 'wharf-runs/only').write_text('agy,codex\n')
        (cfg / 'wharf-runs/features').write_text('laptop:agy\n')
        (cfg / 'wharf-runs/agy-domain').write_text('example.invalid\n')
        gemini = Path.home() / '.gemini' if self.platform == 'linux' else self.root / 'login' / '.gemini'
        (gemini / 'config').mkdir(parents=True, exist_ok=True)
        if self.platform == 'linux':
            email = 'test@example.invalid'
            self.f.builder_signin_put(str(Path.home()), json.dumps(dict(auth_method='oauth',
                                      id_token_email=email, token='fake')).encode())
            # D1-B: a builder user walled off from its owner, the make receipt naming that owner; the owner's home a
            # folder whose mode closes it, so the kernel denies this uid (a stand-in for another uid's home)
            if os.getuid() == 0:
                self.skipTest('root reads through any mode: the wall cannot be stood in for')
            # removed after each case: a receipt left in the shared config dir makes dispatch-queue's builder_refusal
            # refuse every later claim (VendorTests' queue cases then find no job)
            (cfg / 'wharf-runs/builder-source').write_text(json.dumps({'owner': 'owner-x'}) + '\n')
            self.addCleanup((cfg / 'wharf-runs/builder-source').unlink, missing_ok=True)
            self.owner_home = self.root / 'owner-home'; (self.owner_home / '.gemini').mkdir(parents=True)
            self.owner_home.chmod(0o000); self.addCleanup(self.owner_home.chmod, 0o700)
            self.owner = SimpleNamespace(pw_uid=os.getuid() + 1, pw_dir=str(self.owner_home))
            op = patch.object(v.agybuild, 'owner_of', lambda name: self.owner if name == 'owner-x' else pwd.getpwnam(name))
            op.start(); self.addCleanup(op.stop)
        vh=importlib.machinery.SourceFileLoader('agy_fixture_vh',str(v.common.tool('vendor-hooks'))).load_module()
        (gemini / 'config/hooks.json').write_text(json.dumps(vh.plan_ag({})[0]))
        self.env = patch.dict(os.environ, HARNESS_AGY=str(self.cli), HARNESS_ACCOUNT=str(account), GEMINI_CLI_HOME=str(gemini))
        self.env.start(); self.addCleanup(self.env.stop)
        self.fence_patch = patch.object(v.codex, '_fence', return_value=self.f)
        self.fence_patch.start(); self.addCleanup(self.fence_patch.stop)
        self.record.write_text(json.dumps({'session':'agy-'+self._testMethodName,'repo':str(self.repo),'topic':'build',
                                          'arm':v.buildercoin.arm_of('argon-high:2:2099-01-01:0')}))

    def launch(self, *flags, **env):
        launcher=importlib.machinery.SourceFileLoader('agy_fixture_launcher',str(B/'run-vendor')).load_module()
        out, err = io.StringIO(), io.StringIO()
        args=['run-vendor',str(self.wt),'--cli','antigravity','--record',str(self.record),'--brief',str(self.brief),*flags]
        old_handlers = {s: signal.getsignal(s) for s in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT)}
        try:
            with patch.dict(os.environ, env), patch.object(sys,'argv',args), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc=launcher.main()
        finally:
            for sig, handler in old_handlers.items():
                signal.signal(sig,handler)
        return subprocess.CompletedProcess(args,rc,out.getvalue(),err.getvalue())

    def test_a_builder_rows_conflict_is_resolved_by_its_own_agy_turn(self):
        # D1-B on agy: the same road as codex's, the launcher's, its turn agy's own model
        VendorTests.builder_turn_resolves(self, effort_key="model")

    def test_a_builder_rows_merge_its_judge_fails_holds_with_no_second_run(self):
        VendorTests.builder_judge_holds(self)

    def test_a_builder_rows_merge_no_other_model_may_judge_holds(self):
        VendorTests.builder_no_judge_holds(self)

    def both_declared(self):
        p = Path(os.environ['REGATTA_CONFIG']) / 'wharf-runs/features'
        text = p.read_text()
        self.addCleanup(p.write_text, text)
        p.write_text('laptop:agy,codex\n')

    def test_a_builder_rows_merge_is_judged_by_a_real_codex_turn(self):
        # S14 fix round 2 (the review's test gap): no stand-in, this host declaring both CLIs, so an agy builder's merge
        # is judged by a real read-only codex turn (merge_judge, v.turn(review=True)), the codex stand-in answering
        self.both_declared()
        VendorTests.module_conflict(self)
        r = self.launch(CLEAN_REVIEWS='1', VENDOR_MERGE_RUN='', VENDOR_CHECK=self.only_check, MERGE_TURN='resolve',
                        VENDOR_MERGE_JUDGE='')
        s = json.loads(self.record.read_text())
        self.assertEqual(s['outcome'], 'clean', r.stdout + r.stderr)
        row = json.loads((self.repo / '.git/claude/merge-runs.json').read_text())[-1]
        self.assertEqual((row['outcome'], row['judge']['cli'], row['judge']['verdict'], row['judge']['model']),
                         ('merged', 'codex', 'pass', v.model_for('codex')))
        self.assertEqual(len([c for c in VendorTests.calls(self) if c['mode'] == 'judge']), 1)

    def test_a_builder_rows_merge_a_real_codex_judge_fails_holds(self):
        self.both_declared()
        VendorTests.module_conflict(self)
        before = v.git(self.wt, 'rev-parse', 'HEAD')
        r = self.launch(CLEAN_REVIEWS='1', VENDOR_MERGE_RUN='', VENDOR_CHECK=self.only_check, MERGE_TURN='resolve',
                        VENDOR_MERGE_JUDGE='', MERGE_JUDGE='fail')
        s = json.loads(self.record.read_text())
        self.assertEqual((s['outcome'], s.get('hold_code')), ('held', 'merge'), r.stdout + r.stderr)
        self.assertIn('the judge (codex, %s) did not pass the merge (fail)' % v.model_for('codex'), s['end_reason'])
        self.assertEqual(v.git(self.wt, 'rev-parse', 'HEAD'), before)

    def test_an_agy_merge_judge_turn_answers_its_verdict_line(self):
        # the codex class has no agy fixture, so the agy judge's road is driven here as run-vendor's merge_judge drives
        # it: one fresh read-only turn whose last line is the verdict
        import remedy
        prompt = remedy.JUDGE_PROMPT % ('+main line', '+branch line', '+main line\n+branch line')
        for what, verdict in (('pass', 'pass'), ('fail', 'fail')):
            with self.subTest(what), patch.dict(os.environ, MERGE_JUDGE=what):
                answer = v.turn('antigravity', self.wt, prompt, model=v.model_for('antigravity'), effort='high',
                                review=True, timeout=120)['last_answer']
                self.assertEqual(remedy.verdict_of(answer)[0], verdict, answer)
        self.assertEqual([c['mode'] for c in VendorTests.calls(self)], ['judge', 'judge'])

    def test_a_judges_login_that_will_not_start_is_the_hosts(self):
        # finding 6: a vendor judge whose login will not start after its pre-flight passed gives no result: the host's
        # (the build waits, the tip's merge run `unjudged`), never a hold that spends the tip
        self.both_declared()
        VendorTests.module_conflict(self)
        before = v.git(self.wt, 'rev-parse', 'HEAD')
        real = v.turn

        def turn(cli, wt, prompt, **kw):
            if prompt.startswith('You judge one git merge.'):
                raise v.LoginRefused('the codex login row moved (fixture)')
            return real(cli, wt, prompt, **kw)
        with patch.object(v, 'turn', turn):
            r = self.launch(CLEAN_REVIEWS='1', VENDOR_MERGE_RUN='', VENDOR_CHECK=self.only_check, MERGE_TURN='resolve',
                            VENDOR_MERGE_JUDGE='')
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        rows = json.loads((self.repo / '.git/claude/merge-runs.json').read_text())
        self.assertEqual([x['outcome'] for x in rows], ['unjudged'])
        self.assertIn('the codex login row moved (fixture)', rows[-1]['why'])
        self.assertEqual(v.git(self.wt, 'rev-parse', 'HEAD'), before)

    def test_a_limit_before_the_merge_turn_spends_no_merge_run(self):
        # the round-1 review: agy's limits refuse before its CLI starts, so no model saw the merge: the build holds
        # with the limit's own words, the tree back, and the tip's one merge run is not spent
        VendorTests.conflict_on_main(self, 'g.py')
        before = v.git(self.wt, 'rev-parse', 'HEAD')
        with patch.object(v, 'limits_gate', side_effect=v.Held('held: the weekly ceiling (fixture)')):
            r = self.launch(VENDOR_MERGE_RUN='', MERGE_TURN='resolve')
        s = json.loads(self.record.read_text())
        self.assertEqual(s['outcome'], 'held', r.stdout + r.stderr)
        self.assertIn('the weekly ceiling (fixture)', s['end_reason'])
        self.assertEqual((v.git(self.wt, 'rev-parse', 'HEAD'), v.git(self.wt, 'status', '--porcelain')), (before, ''))
        ledger = self.repo / '.git/claude/merge-runs.json'
        self.assertEqual(json.loads(ledger.read_text()) if ledger.exists() else [], [], 'nothing of the cap spent')

    def test_agy_limits_and_quota_words_are_a_limit_stop(self):
        # account-drain S5 (R16): Antigravity's limits gate where the login's own reading says spent (LimitsSpent) and
        # its own spent-plan words in a failed turn are a LimitStop (a Held: every hold road keeps it); a reading that
        # is unknown or the owner's fence stays a plain Held a person reads, a plain error a Refused
        with patch.object(v.agybuild, 'identity', side_effect=v.agybuild.LimitsSpent('own login: the weekly ceiling (fixture)')):
            with self.assertRaises(v.LimitStop):
                v.limits_gate('antigravity', self.wt)
        for held in ("owner's fence: limits unknown (routing verdict is stale or missing)", 'own login: limits unknown (fixture)'):
            with self.subTest(held=held), patch.object(v.agybuild, 'identity', side_effect=v.agybuild.LimitsHeld(held)):
                with self.assertRaises(v.Held) as cm:
                    v.limits_gate('antigravity', self.wt)
                self.assertNotIsInstance(cm.exception, v.LimitStop, 'no spent plan: parked for a person, never requeued')
        for text, cls in (('You have exhausted your daily quota (fixture)', v.LimitStop),
                          ('You have exhausted your quota on this model. (an empty wallet, fixture)', v.Refused),
                          ('RESOURCE_EXHAUSTED: per-minute rate (fixture)', v.Refused), ('agy exited 1 (fixture)', v.Refused)):
            with self.subTest(text=text), patch.object(v.agybuild, 'turn', side_effect=v.agybuild.Error(text)):
                with self.assertRaises(cls) as cm:
                    v.turn('antigravity', self.wt, 'build it', home=str(self.root), _identity={'fixture': True})
                self.assertEqual(type(cm.exception), cls)
        with patch.object(v.agybuild, 'turn', side_effect=v.agybuild.LimitsSpent('own login: cooling down until 14:00 (fixture)')):
            with self.assertRaises(v.LimitStop):
                v.turn('antigravity', self.wt, 'build it', home=str(self.root), _identity={'fixture': True})
        with patch.object(v.agybuild, 'turn', side_effect=v.agybuild.LimitsHeld('own login: limits unknown (fixture)')):
            with self.assertRaises(v.Held) as cm:
                v.turn('antigravity', self.wt, 'build it', home=str(self.root), _identity={'fixture': True})
            self.assertNotIsInstance(cm.exception, v.LimitStop)
        self.assertTrue(issubclass(v.LimitStop, v.Held))

    def test_a_spent_own_login_at_the_preflight_says_usage_limit(self):
        # account-drain S5: the pre-flight's words for LimitsSpent are what dispatch's pre-flight road reads to skip this
        # host the hour; any other hold keeps the plain words (no skip, as before)
        ab = v.agybuild
        for exc, said in ((ab.LimitsSpent("5h 97% ≥ 90% (window hard ceiling)"),
                           "agy pre-flight: usage limit: 5h 97% ≥ 90% (window hard ceiling)"),
                          (ab.LimitsHeld("limits unknown (no window figures)"), "agy pre-flight: limits unknown (no window figures)")):
            with self.subTest(exc=type(exc).__name__), patch.object(ab, "builder_wall", return_value=None), \
                    patch.object(ab.agy, "sandbox_flag", return_value=None), patch.object(ab, "identity", side_effect=exc):
                self.assertEqual(ab.preflight(str(self.root), "gemini-3-pro"), said)

    def test_own_login_refusals_a_person_settles_are_no_limit(self):
        # S5's build review, round 2: the own-login gate's judge() refuses for a sign-in, the login's end, paid overage,
        # an unknown reading or a rule that does not read too; only a ceiling, a lock or a cooldown is LimitsSpent
        home = self.root / 'agy-own-home'
        home.mkdir(exist_ok=True)

        def acct(why, login=None, end=None, overage=False):
            return SimpleNamespace(
                run_home=lambda provider: home, read_cache=lambda a: {'at': 100, 'limits': {'email': ''}},
                agy_email_at=lambda h: (None, None), now=lambda: 110, CACHE_S=600, rolled=lambda lim: dict(lim),
                agy_read=lambda a: (None, None), judge=lambda a, lim, t, at=None: (False, why),
                login_refusal=lambda a: login, login_end_refusal=lambda a, t: end, overage_on=lambda lim: overage)
        cases = (('5h 97% ≥ 90% (window hard ceiling); resets 14:00', {}, v.agybuild.LimitsSpent),
                 ('cooling down until 14:00 (a window locked)', {}, v.agybuild.LimitsSpent),
                 ('locked by Antigravity (five_hour); resets 14:00', {}, v.agybuild.LimitsSpent),
                 ('not signed in here (fixture)', {'login': 'not signed in here (fixture)'}, v.agybuild.LimitsHeld),
                 ("the login's end passed (fixture)", {'end': "the login's end passed (fixture)"}, v.agybuild.LimitsHeld),
                 ('extra usage on: work here may bill past the plan', {'overage': True}, v.agybuild.LimitsHeld),
                 ('limits unknown (no window figures)', {}, v.agybuild.LimitsHeld),
                 ("rules.week_max 'x' is not a number (a ceiling that does not read refuses the row)", {}, v.agybuild.LimitsHeld))
        for why, kw, cls in cases:
            with self.subTest(why=why), patch.object(v.agybuild.common, 'tool', return_value='/bin/true'), \
                    patch.object(v.agybuild.common, 'load_source', return_value=acct(why, **kw)):
                with self.assertRaises(v.agybuild.LimitsHeld) as cm:
                    v.agybuild._builder_own_limits_gate()
                self.assertIs(type(cm.exception), cls, why)

    def test_a_limit_before_any_turn_hands_the_build_back(self):
        # account-drain S5: a limit before the first turn is the launcher's wait (exit 4: dispatch hands the entry back,
        # refused here for the hour), never a held park and never the failure retry
        with patch.object(v, 'limits_gate', side_effect=v.LimitStop('held: the weekly ceiling (fixture)')):
            r = self.launch()
        s = json.loads(self.record.read_text())
        self.assertEqual((r.returncode, s['outcome'], s['exit']), (4, 'limit', 4), r.stdout + r.stderr)
        self.assertIn('refused for now: before any vendor turn: held: the weekly ceiling (fixture)', s['end_reason'])
        self.assertFalse(s.get('retry_vendor'))

    def test_a_stop_before_the_merge_turn_spends_no_merge_run(self):
        # round 1's review: a launcher stopped before its CLI started (here at the limits) undoes the merge and spends
        # nothing of the tip's cap, so the next fire still gets its merge run
        VendorTests.conflict_on_main(self, 'g.py')
        before = v.git(self.wt, 'rev-parse', 'HEAD')
        with patch.object(v, 'limits_gate', side_effect=v.Refused('launcher stopped by signal 15')):
            self.launch(VENDOR_MERGE_RUN='', MERGE_TURN='resolve')
        self.assertEqual((v.git(self.wt, 'rev-parse', 'HEAD'), v.git(self.wt, 'status', '--porcelain')), (before, ''))
        ledger = self.repo / '.git/claude/merge-runs.json'
        self.assertEqual(json.loads(ledger.read_text()) if ledger.exists() else [], [], 'nothing of the cap spent')

    def test_an_agy_turn_that_sent_nothing_spends_no_merge_run(self):
        # round 1's review: agy tells its pid before its init event, and a "nothing sent" refusal comes after it; the
        # tip's merge run is spent only at the send (on_thread), so this one spends nothing
        VendorTests.conflict_on_main(self, 'g.py')
        before = v.git(self.wt, 'rev-parse', 'HEAD')

        def sent_nothing(wt, prompt, *, on_pid=None, **kw):
            on_pid(os.getpid())
            raise v.agybuild.Error('agy printed no init: nothing sent')
        with patch.object(v.agybuild, 'turn', side_effect=sent_nothing):
            self.launch(VENDOR_MERGE_RUN='', MERGE_TURN='resolve')
        self.assertEqual((v.git(self.wt, 'rev-parse', 'HEAD'), v.git(self.wt, 'status', '--porcelain')), (before, ''))
        ledger = self.repo / '.git/claude/merge-runs.json'
        self.assertEqual(json.loads(ledger.read_text()) if ledger.exists() else [], [], 'nothing of the cap spent')

    def test_a_conflict_takes_the_same_merge_run_road(self):
        # every vendor arm takes one road (merge-hold-heal): agy's start merge hands its conflict to the merge run too
        VendorTests.conflict_on_main(self, 'g.py')
        calls = self.root / 'merge.calls'
        r = self.launch(CLEAN_REVIEWS='1', MERGE_STUB='resolve', MERGE_CALLS=str(calls))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(json.loads(self.record.read_text())['outcome'], 'clean', r.stdout + r.stderr)
        [call] = [json.loads(l) for l in calls.read_text().splitlines()]
        self.assertEqual((call['argv'][3], call['merge_for']), ('merge · build', 'agy-' + self._testMethodName))
        self.assertIn("A vendor build's launcher (antigravity)", call['argv'][1])
        self.assertEqual((self.wt / 'g.py').read_text(), 'branch side\nmain side\n')

    def test_build_review_fix_clean(self):
        r=self.launch(); self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        state=json.loads(self.record.read_text())
        self.assertEqual((state['agent'],state['cli'],state['outcome'],state['turns'],state['rounds'],state['launcher_commits']),
                         ('antigravity','agy','clean',2,2,0))
        calls=[json.loads(l) for l in self.audit.read_text().splitlines()]
        self.assertEqual([x['mode'] for x in calls],['build','review','review','review','resume','review','review'])
        self.assertEqual(calls[0]['conversation'],calls[4]['conversation'])
        self.assertEqual(calls[0]['home'],calls[4]['home'])
        self.assertEqual(len({x['conversation'] for x in calls if x['mode']=='review'}),5)
        self.assertEqual(state['pid'],os.getpid()); self.assertIsNone(state['turn_pid'])
        self.assertEqual(state['cost']['google'],{'input_tokens':70,'output_tokens':35})
        self.assertEqual(state['cost']['anthropic'],{'input_tokens':0,'output_tokens':0})
        self.assertTrue(all(not Path(x['home']).exists() for x in calls),'per-run keychains cleaned up')
        self.assertEqual(v.git(self.wt,'rev-parse','HEAD'),self.git('rev-parse','refs/remotes/origin/claude/laptop/build'))
        self.assertFalse(Path(os.environ['CLAUDE_AUDIT']).exists())
        rows=[json.loads(l) for l in (Path.home()/'Library/Logs/claude-weekly/builder-rotation.jsonl').read_text().splitlines()]
        row=next(r for r in reversed(rows) if r['session']=='agy-'+self._testMethodName)
        self.assertEqual((row['agent'],row['outcome'],row['cost']),('antigravity','clean',state['cost']))
        self.assertEqual(row['started'], state['started'])
        self.assertEqual(row['initial'], state['initial'])
        self.assertEqual(row['initial']['rule'], 'review-marker')
        self.assertEqual(row['initial']['cost']['google'], {'input_tokens': 10, 'output_tokens': 5})
        self.assertEqual(row['overhead_cost'], state['overhead_cost'])
        self.assertEqual(row['overhead_cost']['review_reviewers']['google'], {'input_tokens': 50, 'output_tokens': 25})
        self.assertEqual(row['overhead_cost']['review_fixes']['google'], {'input_tokens': 10, 'output_tokens': 5})
        self.assertLessEqual(row['started'], row['initial']['cut'])
        self.assertLessEqual(row['initial']['cut'], row['ended'])

    def test_no_review_initial_snapshot(self):
        self.brief.write_text(self.brief.read_text() + '\nReview: finish only\n')
        # Advance the clock during the check, without sleeping: only builder
        # work belongs before the no-review cut.
        clock = [time.time()]
        real = v.subprocess.Popen
        def popen(*args, **kwargs):
            if args and str(args[0][0]) == str(T / 'bin/check'):
                clock[0] += 3600
            return real(*args, **kwargs)
        with patch.object(time, 'time', side_effect=lambda: clock[0]), patch.object(v.subprocess, 'Popen', side_effect=popen):
            r = self.launch()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        state = json.loads(self.record.read_text())
        self.assertEqual(state['initial']['rule'], 'no-review-in-run')
        self.assertEqual(state['initial']['cut'], state['last_builder_call'])
        self.assertGreaterEqual(state['ended'] - state['initial']['cut'], 3600)
        self.assertEqual(state['initial']['cost'], state['cost'])

    def test_reused_record_does_not_backfill_reset_measurements(self):
        state = json.loads(self.record.read_text())
        state.update(initial={'cut': 100, 'rule': 'review-marker', 'cost': {}}, last_builder_call=150)
        self.record.write_text(json.dumps(state))
        original = v.common.write_owner
        injected = []
        def owner(*args, **kwargs):
            original(*args, **kwargs)
            if not injected:
                disk = json.loads(self.record.read_text())
                disk.update(ending='fixture requested stop', external_note='kept')
                self.record.write_text(json.dumps(disk))
                injected.append(True)
        with patch.object(v.common, 'write_owner', side_effect=owner):
            r = self.launch()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        state = json.loads(self.record.read_text())
        self.assertGreaterEqual(state['initial']['cut'], state['started'])
        self.assertGreaterEqual(state['last_builder_call'], state['started'])
        self.assertEqual((state['ending'], state['end_reason']), ('fixture requested stop',) * 2)
        self.assertEqual(state['external_note'], 'kept')

    calls = VendorTests.calls
    state = VendorTests.state
    gate_xhigh = VendorTests.gate_xhigh
    round_notes = VendorTests.round_notes

    def test_an_xhigh_build_turn_runs_at_its_models_level(self):
        r=self.launch('--effort','xhigh',CLEAN_REVIEWS='1'); self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        state=self.state()
        self.assertEqual((state['model'],state['effort'],state['effort_run'],state['outcome']),
                         ('gemini-4-argon-high','xhigh','high','clean'))
        self.assertEqual([(c['mode'],c['effort']) for c in self.calls()],[('build','high'),('review','high'),('review','high')])

    def test_a_review_planned_xhigh_runs_at_its_models_level(self):
        # argon-starved's death (2026-11-10): the gated path plans xhigh, and agy refuses it beside gemini-4-argon-high
        self.gate_xhigh()
        r=self.launch(CLEAN_REVIEWS='1'); self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        self.assertEqual(self.state()['outcome'],'clean',r.stdout+r.stderr)
        self.assertEqual([(c['mode'],c['effort']) for c in self.calls()],[('build','high'),('review','high'),('review','high')])
        lowered={'planned':'xhigh','run':'high'}
        self.assertEqual(self.state()['review_efforts']['1'],{'cli':'antigravity','model':'gemini-4-argon-high',
                                                              'turns':{'reviewer':lowered,'code_review':lowered}})
        out=self.record.parent/(self.record.stem+'.review-1')
        self.assertEqual((out/'efforts.txt').read_text(),'reviewer: xhigh planned, high run\ncode_review: xhigh planned, high run\n')
        self.assertIn('Efforts (antigravity, gemini-4-argon-high):\n- reviewer: xhigh planned, high run\n',(out/'merged.md').read_text())
        self.assertIn('efforts: reviewer xhigh planned, high run / code_review xhigh planned, high run',
                      ' | '.join(self.round_notes()))

    def test_the_reformat_turn_runs_at_most_its_models_level(self):
        r=self.launch(CLEAN_REVIEWS='1'); self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        self.audit.unlink()
        import vendorreview
        # a model below high: the REFORMAT turn's fixed `high` is lowered too, and a prose report still reads clean
        with patch.dict(os.environ, CLEAN_REVIEWS='1', CLEAN_TEXT='No findings in the assigned diff.'):
            report=vendorreview.review(self.wt,'antigravity',self.root/'medium-review',model='gemini-4-argon-medium')
        self.assertEqual(report['found'],0)
        calls=self.calls()
        self.assertEqual([(c['model'],c['effort']) for c in calls],[('gemini-4-argon-medium','medium')]*3)
        self.assertIn('You reformat a review',calls[1]['prompt'])
        # each turn leads with its own name, never the agent file's `---` (agy titles a conversation by that line)
        self.assertEqual([c['prompt'].split('\n',1)[0] for c in calls],
                         ['see-review-build','see-reformat-build','see-code-build'])
        self.assertEqual(report['efforts'],{'reviewer':{'planned':'high','run':'medium'},
                                            'reformat':{'planned':'high','run':'medium'},
                                            'code_review':{'planned':'xhigh','run':'medium'}})

    def test_a_levelled_model_name_caps_the_effort_sent(self):
        from harness_adapters import agy
        for model, asked, sent in (('gemini-4-argon-high','xhigh','high'), ('gemini-4-argon-high','max','high'),
                                   ('gemini-4-argon-high','high','high'), ('gemini-4-argon-high','medium','high'),
                                   ('gemini-4-argon-high','low','high'), ('gemini-4-carbon-medium','high','medium'),
                                   ('gemini-4-flash-low','xhigh','low'), ('gemini-4-argon-low','low','low'),
                                   ('gemini-x','xhigh','xhigh'), (None,'xhigh','xhigh'),
                                   ('gemini-4-argon-high',None,None), ('gemini-4-argon-high','turbo','turbo'),
                                   ('gemini-4-carbon-high','xhigh','high'), ('gemini-4-neon-high','xhigh','xhigh'),
                                   ('gemini-4-neon-high','max','xhigh'), ('gemini-4-neon-high','high','high'),
                                   ('gemini-4-neon-high','medium','high'), ('gemini-4-neon-xhigh','high','xhigh'),
                                   ('gemini-4-hydrogen-high','xhigh','xhigh'), ('gemini-4-hydrogen-medium','xhigh','xhigh')):
            with self.subTest(model=model, asked=asked):
                self.assertEqual(agy.effort_for(model, asked), sent)
        # google-models S3: on Neon and Hydrogen an asked xhigh picks the -xhigh id, never `-high` beside `--effort xhigh`
        # (the pair agy refuses); Argon and Carbon top at high and keep their id
        for model, asked, sent in (('gemini-4-neon-high','xhigh','gemini-4-neon-xhigh'),
                                   ('gemini-4-hydrogen-high','max','gemini-4-hydrogen-xhigh'),
                                   ('gemini-4-neon-high','high','gemini-4-neon-high'),
                                   ('gemini-4-neon-xhigh','high','gemini-4-neon-xhigh'),
                                   ('gemini-4-carbon-high','xhigh','gemini-4-carbon-high'),
                                   ('gemini-4-argon-high','xhigh','gemini-4-argon-high'), (None,'xhigh',None)):
            with self.subTest(model=model, asked=asked):
                self.assertEqual(agy.model_for(model, asked), sent)
        argv=agy._argv({'model':'gemini-4-neon-high','effort':'xhigh'},'agy.log',None)
        self.assertEqual((argv[argv.index('--model')+1],argv[argv.index('--effort')+1]),('gemini-4-neon-xhigh','xhigh'))
        argv=agy._argv({'model':'gemini-4-argon-high','effort':'xhigh'},'agy.log',None)
        self.assertEqual(argv[argv.index('--effort')+1],'high')
        self.assertNotIn('--effort',agy._argv({'model':'gemini-4-argon-high'},'agy.log',None))
    test_uncommitted_turn_is_committed_by_the_launcher = VendorTests.test_uncommitted_turn_is_committed_by_the_launcher
    test_conflict_markers_in_touched_file_are_refused = VendorTests.test_conflict_markers_in_touched_file_are_refused
    test_committed_protected_path_holds_and_is_never_pushed = VendorTests.test_committed_protected_path_holds_and_is_never_pushed
    test_prompt_first_line_privacy_gate_and_step_stamp_rule = VendorTests.test_prompt_first_line_privacy_gate_and_step_stamp_rule
    test_prompt_builder_cut_rule = VendorTests.test_prompt_builder_cut_rule
    test_round_cap = VendorTests.test_round_cap
    br_record = VendorTests.br_record
    test_a_second_capped_run_relays_instead_of_dispatching_another_fix_round = VendorTests.test_a_second_capped_run_relays_instead_of_dispatching_another_fix_round
    test_cap_park_relays_and_publishes_its_item_when_the_round_cannot_start = VendorTests.test_cap_park_relays_and_publishes_its_item_when_the_round_cannot_start
    test_a_refused_park_preserves_the_cap_without_a_failure_retry = VendorTests.test_a_refused_park_preserves_the_cap_without_a_failure_retry
    test_a_refused_push_after_an_ask_park_keeps_the_person_hold = VendorTests.test_a_refused_push_after_an_ask_park_keeps_the_person_hold
    test_post_fix_green_check_at_cap_grants_the_narrow_round = VendorTests.test_post_fix_green_check_at_cap_grants_the_narrow_round
    test_post_fix_red_check_at_cap_cannot_grant_a_narrow_round = VendorTests.test_post_fix_red_check_at_cap_cannot_grant_a_narrow_round
    test_red_check_fixed_in_docs_after_a_clean_review_ends_clean = VendorTests.test_red_check_fixed_in_docs_after_a_clean_review_ends_clean
    test_a_refused_push_after_a_capped_end_keeps_the_cap = VendorTests.test_a_refused_push_after_a_capped_end_keeps_the_cap
    test_confidential_refused = VendorTests.test_confidential_refused
    test_origin_refused = VendorTests.test_origin_refused

    def test_git_dirs_covers_separate_git_dir_and_common_dir(self):
        from harness_adapters import agy
        common_real = os.path.realpath(self.repo / '.git')
        self.assertEqual(agy.git_dirs(str(self.wt)), [common_real])
        self.assertEqual(agy.git_dirs(str(self.repo)), [], 'primary checkout has .git inside cwd')
        # Move the worktree's own git dir outside --git-common-dir: both roots must be passed as --add-dir.
        moved = self.root / 'separate-wt-git'
        orig_gd = Path(v.git(self.wt, 'rev-parse', '--path-format=absolute', '--git-dir'))
        __import__('shutil').move(str(orig_gd), str(moved))
        (moved / 'commondir').write_text(common_real + '\n')
        (self.wt / '.git').write_text('gitdir: %s\n' % moved)
        self.assertEqual(agy.git_dirs(str(self.wt)), [os.path.realpath(moved), common_real])
        r = self.launch(CLEAN_REVIEWS='1')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
    test_coin_fence_preflight_falls_back_without_a_vendor_turn = VendorTests.test_coin_fence_preflight_falls_back_without_a_vendor_turn
    test_recent_owner_refuses_a_new_run = VendorTests.test_recent_owner_refuses_a_new_run

    def test_cross_vendor_in_both_directions(self):
        cfg=Path(os.environ['REGATTA_CONFIG'])/'wharf-runs/features'
        cfg.write_text('laptop:agy,codex\n')
        (cfg.parent/'only').write_text('agy\n')
        r=self.launch(); self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        state=json.loads(self.record.read_text())
        self.assertEqual(state['cost']['google']['input_tokens'],20)
        self.assertEqual(state['cost']['openai']['input_tokens'],50)
        self.audit.unlink()
        import vendorreview
        # Codex builder's declared other vendor is agy, also from a fresh conversation.
        self.assertEqual(v.reviewer_cli('codex'),'antigravity')
        report=vendorreview.review(self.wt,'antigravity',self.root/'cross-review')
        self.assertEqual(report['found'],0)
        self.assertEqual(report['cost']['google']['input_tokens'],20)

    def test_preflight_failures_send_no_build(self):
        for env, why in (({'NATIVE_EMAIL':'acct-b@other.invalid'},'does not match'),
                         ({'MISSING_MODEL':'1'},'absent from its catalog')):
            with self.subTest(env=env):
                r=self.launch('--preflight',**env)
                self.assertEqual(r.returncode,3,r.stdout+r.stderr)
                self.assertIn(why,r.stderr)
                self.assertFalse(self.audit.exists())
        # google-models S3: a catalog with every id but gemini-4-neon-xhigh. A Neon build falls back at pre-flight, as a
        # planned xhigh turn would send that id (agy.model_for); the record's Argon arm, which tops at high, passes it
        r=self.launch('--preflight','--model','gemini-4-neon-high',NO_XHIGH='1')
        self.assertEqual(r.returncode,3,r.stdout+r.stderr)
        self.assertIn('absent from its catalog',r.stderr)
        self.assertFalse(self.audit.exists())
        r=self.launch('--preflight',NO_XHIGH='1')
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        self.assertFalse(self.audit.exists())
        (Path(os.environ['REGATTA_CONFIG'])/'wharf-runs/agy-domain').write_text('other.invalid\n')
        self.assertEqual(self.launch('--preflight').returncode,3)
        self.assertFalse(self.audit.exists())

    def _agy_run_home(self, gemini):
        """On a Linux host the real bin/account's run_home is HOME/.gemini, as agy ignores GEMINI_CLI_HOME there
        (agy-linux): a Mac-road case's own home stands as this host's through a link, set aside after the case."""
        link = Path.home() / '.gemini'
        if not sys.platform.startswith('linux') or os.path.realpath(link) == os.path.realpath(gemini):
            return
        if link.is_symlink():
            was = os.readlink(link); link.unlink(); self.addCleanup(lambda: (link.unlink(missing_ok=True), link.symlink_to(was)))
        elif link.exists():
            aside = link.with_name('.gemini.aside-%d' % os.getpid()); link.rename(aside)
            self.addCleanup(lambda: (link.unlink(missing_ok=True), aside.rename(link)))
        link.symlink_to(gemini)
        self.addCleanup(link.unlink, missing_ok=True)   # runs first (last added), before any restore above

    def _setup_real_account_limits(self, mode='both', rf5=0.80, rfw=0.84, d5=7200):
        gemini = Path(os.environ['GEMINI_CLI_HOME'])
        self._agy_run_home(gemini)
        (gemini / 'antigravity-cli/logs').mkdir(parents=True, exist_ok=True)
        (gemini / 'antigravity-cli/logs/agy.log').write_text(
            'Info 2026-11-06T12:00:00Z Headless auth: authenticated as "test@example.invalid"\n')
        probe_state = self.root / 'agy-quota-state.json'
        def write_quota(m=mode, f5=rf5, fw=rfw, reset_d5=d5):
            now_s = int(time.time())
            iso = lambda d: time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now_s + d))
            groups = [] if m == 'none' else [{
                'name': 'Gemini Models',
                'buckets': [
                    {'id': 'g5', 'name': 'Five Hour Limit Remaining', 'window': '5h', 'disabled': False,
                     'remaining_fraction': f5, 'reset_time': iso(reset_d5)},
                    {'id': 'gw', 'name': 'Weekly Limit Remaining', 'window': '168h', 'disabled': False,
                     'remaining_fraction': fw, 'reset_time': iso(345600)},
                ],
            }]
            probe_state.write_text(json.dumps({
                'mode': m,
                'doc': {'status': 'completed', 'command': {'name': 'quota', 'data': {
                    'description': 'Google AI Pro', 'groups': groups}}},
            }))
            (gemini / 'usage-probe.json').unlink(missing_ok=True)
        write_quota()
        agy_probe = self.root / 'agy-quota-probe'
        agy_probe.write_text(
            '#!/usr/bin/env python3\nimport json,os,pathlib,sys\n'
            'st=json.loads(pathlib.Path(%r).read_text())\n'
            'if st["mode"]=="none": sys.stderr.write("backend unavailable\\n"); sys.exit(1)\n'
            'print(json.dumps(st["doc"]))\n' % str(probe_state))
        agy_probe.chmod(0o755)
        accts = self.root / 'accounts.real.json'
        accts.write_text(json.dumps({'accounts': [{
            'label': 'agy-builder', 'provider': 'antigravity', 'home': str(gemini),
            'email': 'test@example.invalid', 'rules': {'week_max': 70, 'window_max': 50},
        }]}))
        tenants = self.root / 'tenants.real.json'
        tenants.write_text('{}\n')
        real_acct = str(v.common.tool('account'))
        return write_quota, {
            'HARNESS_ACCOUNT': real_acct,
            'ACCOUNTS_FILE': str(accts),
            'TENANTS_FILE': str(tenants),
            'ACCOUNT_AGY': str(agy_probe),
            'ACCOUNT_ORCA': str(self.root / 'no-orca'),
            'ACCOUNT_ORCA_SEEN': str(self.root / 'no-orca-seen.json'),
            'ACCOUNT_ORCA_FILE': str(self.root / 'no-orca-file.json'),
        }

    def _setup_builder_slot_share(self, ag_entry):
        cfg = Path(os.environ['REGATTA_CONFIG'])
        share = self.root / 'slot-share'
        me = __import__('pwd').getpwuid(os.getuid()).pw_name
        mine = share / me
        mine.mkdir(parents=True, exist_ok=True)
        mine.chmod(0o755)
        repos_file = cfg / 'wharf/repos.json'
        repos_file.parent.mkdir(parents=True, exist_ok=True)
        if not repos_file.is_file():
            repos_file.write_text('{}\n')
        digest = __import__('hashlib').sha256(repos_file.read_bytes()).hexdigest()
        (cfg / 'wharf-runs/slot-share').write_text(str(share) + '\n')
        (cfg / 'wharf-runs/builder-source').write_text(json.dumps({
            'at': int(time.time()), 'owner': me, 'owner_uid': os.getuid(),
            'registry_sha256': digest, 'copy_sha256': digest,
        }))
        payload = {'at': int(time.time()), 'runs': [], 'slots': 0, 'held': 0,
                   'registry_sha256': digest, 'cap': 4}
        if ag_entry is not None:
            payload['antigravity'] = dict(ag_entry, fence={
                'at': int(time.time()), 'repos': {v.common.repo_key(self.wt): {
                    'eligible': True, 'why': 'allowed',
                    'logins': [__import__('login_road').identity_ref('agy-builder', 'test@example.invalid')]}}})
        (mine / 'runs.json').write_text(json.dumps(payload))

    def test_open_repo_needs_no_accounts_registry(self):
        # a builder host keeps no lighthouse/accounts.json (pick exits 4): fails closed without owner slot-share,
        # and passes when publish_slots published routing permission and its own probe reads open
        nopick = self.root / 'account-none'
        nopick.write_text('#!/bin/sh\necho "account: no registry" >&2\nexit 4\n')
        nopick.chmod(0o755)
        r = self.launch('--preflight', HARNESS_ACCOUNT=str(nopick))
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIn('limits unknown', r.stderr)
        self.assertFalse(self.audit.exists())
        _, env = self._setup_real_account_limits('both', rf5=0.80, rfw=0.0, d5=7200)
        cfg = Path(os.environ['REGATTA_CONFIG'])
        share = self.root / 'owner-share'
        me = __import__('pwd').getpwuid(os.getuid()).pw_name
        (share / me).mkdir(parents=True, exist_ok=True)
        (cfg / 'wharf-runs/slot-share').write_text(str(share) + '\n')
        (cfg / 'regatta').mkdir(parents=True, exist_ok=True)
        (cfg / 'regatta/projects').write_text(str(self.root) + '\n')
        (cfg / 'wharf-runs/queue-repos').write_text('repo\n')
        (cfg / 'wharf/repos.json').parent.mkdir(parents=True, exist_ok=True)
        (cfg / 'wharf/repos.json').write_text('{}\n')
        only_saved = (cfg / 'wharf-runs/only').read_text()
        (cfg / 'wharf-runs/only').unlink()
        try:
            rc_mod = importlib.machinery.SourceFileLoader('test_dispatch_rc', str(B / 'dispatch-rc')).load_module()
            with patch.object(v.common, 'PROJECTS', self.root), patch.dict(os.environ, env):
                rc_mod.publish_slots(runs=[], held=0)
        finally:
            (cfg / 'wharf-runs/only').write_text(only_saved)
            (cfg / 'regatta/projects').unlink(missing_ok=True)
            (cfg / 'wharf-runs/queue-repos').unlink(missing_ok=True)
        pub = json.loads((share / me / 'runs.json').read_text())
        self.assertFalse(pub['antigravity']['eligible'], pub)
        self.assertIn('cooling down', pub['antigravity']['why'])
        self.assertTrue(pub['antigravity']['fence']['repos']['repo']['eligible'], pub)
        digest = pub['registry_sha256']
        (cfg / 'wharf-runs/builder-source').write_text(json.dumps({
            'at': int(time.time()), 'owner': me, 'owner_uid': os.getuid(),
            'registry_sha256': digest, 'copy_sha256': digest,
        }))
        # A different native home, with its own probe and no owner's exhaustion log.
        builder_gemini = self.root / 'builder-login' / '.gemini'
        (builder_gemini / 'config').mkdir(parents=True)
        shutil.copyfile(Path(os.environ['GEMINI_CLI_HOME']) / 'config/hooks.json', builder_gemini / 'config/hooks.json')
        with patch.dict(os.environ, GEMINI_CLI_HOME=str(builder_gemini)):
            _, own_env = self._setup_real_account_limits()
            with patch.object(v.common, 'PROJECTS', self.root):
                r = self.launch('--preflight', **dict(own_env, HARNESS_ACCOUNT=str(nopick)))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(self.audit.exists())

    def test_builder_own_limits_and_owner_fence_are_independent(self):
        write_quota, env = self._setup_real_account_limits()
        gemini = Path(os.environ['GEMINI_CLI_HOME'])
        now_s = time.time()
        self._setup_builder_slot_share({'at': int(now_s), 'eligible': True, 'why': 'owner open'})
        share = Path(Path(os.environ['REGATTA_CONFIG'], 'wharf-runs/slot-share').read_text().strip())
        pubfile = share / pwd.getpwuid(os.getuid()).pw_name / 'runs.json'
        original = json.loads(pubfile.read_text())
        def own_gate():
            with patch.dict(os.environ, env):
                v.agybuild._builder_limits_gate(self.wt)
        def publication(change):
            pub = copy.deepcopy(original)
            change(pub)
            pubfile.write_text(json.dumps(pub))

        own_gate()
        # The builder's native home may be signed in to someone else's account (the overlay's agy row says whoever
        # it is signed in as runs), so its synthetic row carries rules.drain false: the drain line never lifts it
        # (drain-overlay, the S2 build review's follow-up).
        seen, real_load = [], v.agybuild.common.load_source
        def spy(name, path):
            m = real_load(name, path)
            real_judge = m.judge
            def judge(a, *args, **kw):
                seen.append(dict(a.get('rules') or {}))
                return real_judge(a, *args, **kw)
            m.judge = judge
            return m
        with patch.object(v.agybuild.common, 'load_source', spy):
            own_gate()
        self.assertEqual(seen, [{'drain': False}])
        for rf5, rfw, window in ((0.0, 0.84, 'five_hour'), (0.80, 0.0, 'seven_day')):
            with self.subTest(window=window):
                (gemini / 'exhaustion.jsonl').unlink(missing_ok=True)
                write_quota('both', rf5, rfw)
                with self.assertRaisesRegex(v.agybuild.LimitsHeld, 'own login: cooling down until'):
                    own_gate()
                rows = [json.loads(line) for line in (gemini / 'exhaustion.jsonl').read_text().splitlines()]
                self.assertEqual(rows[-1]['window'], window)

        # Newer open native reading outdates the builder's old locked record (agy_outdates).
        old_record = {'at': now_s - 100, 'window': 'seven_day', 'resets_at': now_s + 86400,
                      'used': 100, 'session': 'probe', 'account': None}
        (gemini / 'exhaustion.jsonl').write_text(json.dumps(old_record) + '\n')
        write_quota()
        own_gate()

        # An owner fence wins before any quota probe, regardless of the owner's combined limit bit.
        def refuse(pub):
            pub['antigravity']['fence']['repos'][v.common.repo_key(self.wt)] = {
                'eligible': False, 'why': 'antigravity row is confined out of this repo'}
        publication(refuse)
        with patch.object(v.agybuild, '_builder_own_limits_gate', side_effect=AssertionError('must not probe')):
            with self.assertRaisesRegex(v.agybuild.LimitsHeld, "owner's fence: .*confined"):
                own_gate()

        # A legacy publication's combined eligible bit cannot grant routing permission.
        publication(lambda pub: pub['antigravity'].pop('fence'))
        with self.assertRaisesRegex(v.agybuild.LimitsHeld, "owner's fence: limits unknown"):
            own_gate()
        # The publisher's early return (no enabled row) has no fence: its own reason shows, never "stale".
        publication(lambda pub: pub.__setitem__('antigravity', {
            'at': int(now_s), 'probed_at': int(now_s), 'eligible': False,
            'why': 'no enabled antigravity row in owner accounts.json', 'repos': {}}))
        with patch.object(v.agybuild, '_builder_own_limits_gate', side_effect=AssertionError('must not probe')):
            with self.assertRaisesRegex(v.agybuild.LimitsHeld,
                                        r"owner's fence: limits unknown \(no enabled antigravity row"):
                own_gate()
        for stamp in ('at', 'fence'):
            publication(lambda pub: pub['antigravity'].__setitem__('at', now_s - 3600) if stamp == 'at'
                        else pub['antigravity']['fence'].__setitem__('at', now_s - 3600))
            with self.assertRaisesRegex(v.agybuild.LimitsHeld, "owner's fence: limits unknown"):
                own_gate()
        publication(lambda pub: None)

        # A failed probe with no fresh reading fails closed; Orca/owner figures grant nothing.
        write_quota('none')
        (gemini / 'exhaustion.jsonl').unlink(missing_ok=True)
        with self.assertRaisesRegex(v.agybuild.LimitsHeld, 'own login: limits unknown'):
            own_gate()

        # The builder's cached native answer may bridge a probe failure only within SLOT_FRESH.
        write_quota()
        own_gate()
        cached = json.loads((gemini / 'usage-probe.json').read_text())
        write_quota('none')
        cached['at'] = time.time() - 120
        (gemini / 'usage-probe.json').write_text(json.dumps(cached))
        own_gate()
        cached['at'] = time.time() - v.agybuild.SLOT_FRESH - 1
        (gemini / 'usage-probe.json').write_text(json.dumps(cached))
        with self.assertRaisesRegex(v.agybuild.LimitsHeld, 'own login: limits unknown'):
            own_gate()
        cached['at'] = time.time() + 60
        (gemini / 'usage-probe.json').write_text(json.dumps(cached))
        with self.assertRaisesRegex(v.agybuild.LimitsHeld, 'own login: limits unknown'):
            own_gate()
        cached['at'] = time.time() - 120
        cached['limits']['email'] = 'acct-b@other.invalid'
        (gemini / 'usage-probe.json').write_text(json.dumps(cached))
        agy_log = gemini / 'antigravity-cli/logs/agy.log'
        os.utime(agy_log, None)
        with self.assertRaisesRegex(v.agybuild.LimitsHeld, 'own login: limits unknown'):
            own_gate()
        self.assertFalse(self.audit.exists(), 'quota preflight sends no task')

    def test_slot_share_per_repo_tenancy_backoff_and_sanitization(self):
        shutil = __import__('shutil')
        projects = self.root / 'projects'
        projects.mkdir(parents=True, exist_ok=True)
        def make_wt(key):
            repo_dir = projects / key
            self.assertEqual(cmd('git', 'init', '-b', 'main', repo_dir).returncode, 0)
            (repo_dir / 'AGENTS.md').write_text('- physical: none\n')
            (repo_dir / 'f.py').write_text('start\n')
            self.assertEqual(cmd('git', '-C', repo_dir, 'add', '.').returncode, 0)
            self.assertEqual(cmd('git', '-C', repo_dir, 'commit', '-qm', 'init').returncode, 0)
            wt_dir = repo_dir / '.claude/worktrees/build'
            self.assertEqual(cmd('git', '-C', repo_dir, 'worktree', 'add', '-b', 'claude/laptop/build', wt_dir).returncode, 0)
            brief = wt_dir / 'docs/handoff/2026-11-04-build.md'
            brief.parent.mkdir(parents=True, exist_ok=True)
            brief.write_text('Build it.\n')
            self.assertEqual(cmd('git', '-C', wt_dir, 'add', 'docs').returncode, 0)
            self.assertEqual(cmd('git', '-C', wt_dir, 'commit', '-qm', 'seed').returncode, 0)
            return wt_dir, brief

        wt_reg, brief_reg = make_wt('regatta')
        wt_auto, brief_auto = make_wt('autopilot-one')
        nopick = self.root / 'account-none-ten'
        nopick.write_text('#!/bin/sh\nexit 4\n')
        nopick.chmod(0o755)
        write_quota, env = self._setup_real_account_limits('both', rf5=0.90, rfw=0.25, d5=7200)  # week 75%
        accts_path = Path(env['ACCOUNTS_FILE'])
        tenants_path = Path(env['TENANTS_FILE'])
        accts_path.write_text(json.dumps({'accounts': [{
            'label': 'agy-builder', 'provider': 'antigravity', 'home': os.environ['GEMINI_CLI_HOME'],
            'email': 'test@example.invalid', 'rules': {'week_max': 90, 'window_max': 80},
        }]}))
        cfg = Path(os.environ['REGATTA_CONFIG'])
        (cfg / 'regatta').mkdir(parents=True, exist_ok=True)
        (cfg / 'regatta/projects').write_text(str(projects) + '\n')
        self.addCleanup(lambda: (cfg / 'regatta/projects').unlink(missing_ok=True))
        share = self.root / 'owner-share-ten'
        me = __import__('pwd').getpwuid(os.getuid()).pw_name
        (share / me).mkdir(parents=True, exist_ok=True)
        (cfg / 'wharf-runs/slot-share').write_text(str(share) + '\n')
        repos_doc = {'repos': {'regatta': {}, 'autopilot-one': {}}, 'scopes': {'open': {'repos': ['*']}}}
        Path(os.environ['CLAUDE_REPOS_JSON']).write_text(json.dumps(repos_doc))
        (cfg / 'wharf/repos.json').parent.mkdir(parents=True, exist_ok=True)
        (cfg / 'wharf/repos.json').write_text(json.dumps(repos_doc))
        rc_mod = importlib.machinery.SourceFileLoader('test_dispatch_rc_ten', str(B / 'dispatch-rc')).load_module()

        def run_publish(**extra_env):
            (share / me / 'runs.json').unlink(missing_ok=True)
            (cfg / 'wharf-runs/builder-source').unlink(missing_ok=True)
            only_saved = (cfg / 'wharf-runs/only').read_text()
            (cfg / 'wharf-runs/only').unlink()
            try:
                with patch.object(v.common, 'PROJECTS', projects), patch.dict(os.environ, dict(env, **extra_env)):
                    rc_mod.publish_slots(runs=[], held=0)
            finally:
                (cfg / 'wharf-runs/only').write_text(only_saved)
            pub = json.loads((share / me / 'runs.json').read_text())
            (cfg / 'wharf-runs/builder-source').write_text(json.dumps({
                'at': int(time.time()), 'owner': me, 'owner_uid': os.getuid(),
                'registry_sha256': pub['registry_sha256'], 'copy_sha256': pub['registry_sha256'],
            }))
            return pub

        def preflight_wt(wt_dir, brief):
            launcher = importlib.machinery.SourceFileLoader('agy_ten_launcher', str(B / 'run-vendor')).load_module()
            out, err = io.StringIO(), io.StringIO()
            args = ['run-vendor', str(wt_dir), '--cli', 'antigravity', '--record', str(self.record),
                    '--brief', str(brief), '--preflight']
            with patch.object(v.common, 'PROJECTS', projects), patch.dict(os.environ, dict(env, HARNESS_ACCOUNT=str(nopick))), \
                    patch.object(sys, 'argv', args), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = launcher.main()
            return code, err.getvalue()

        # 1) Confined to autopilot-*: regatta refused, autopilot-one allowed, no label/pattern leaked in runs.json
        tenants_path.write_text(json.dumps({'acct-ten': {'repos': ['autopilot-*'],
                                                         'confined': {'agy-builder': ['autopilot-*']}}}))
        pub = run_publish()
        self.assertFalse(pub['antigravity']['repos']['regatta']['eligible'], pub)
        self.assertTrue(pub['antigravity']['repos']['autopilot-one']['eligible'], pub)
        raw_runs = (share / me / 'runs.json').read_text()
        for secret in ('agy-builder', 'acct-ten', 'autopilot-*', 'test@example.invalid', str(self.root)):
            self.assertNotIn(secret, raw_runs)
        code, err = preflight_wt(wt_reg, brief_reg)
        self.assertEqual(code, 3, err)
        code, err = preflight_wt(wt_auto, brief_auto)
        self.assertEqual(code, 0, err)

        # 2) Malformed confined (/abs -> empty confine list): fails closed on regatta
        tenants_path.write_text(json.dumps({'acct-ten': {'repos': ['autopilot-*'],
                                                         'confined': {'agy-builder': ['/abs']}}}))
        pub = run_publish()
        self.assertFalse(pub['antigravity']['repos']['regatta']['eligible'], pub)
        code, err = preflight_wt(wt_reg, brief_reg)
        self.assertEqual(code, 3, err)

        # 2b) Only this host's one agy row speaks for routing: an unconfined row whose home is elsewhere, or a second
        # row sharing this home, never grants a repo the host's own row is confined out of (round 2's finding).
        tenants_path.write_text(json.dumps({'acct-ten': {'repos': ['autopilot-*'],
                                                         'confined': {'agy-builder': ['autopilot-*']}}}))
        here_row = {'label': 'agy-builder', 'provider': 'antigravity', 'home': os.environ['GEMINI_CLI_HOME'],
                    'email': 'test@example.invalid', 'rules': {'week_max': 90, 'window_max': 80}}
        for name, other_home in (('elsewhere', str(self.root / 'far-gemini')),
                                 ('shared', os.environ['GEMINI_CLI_HOME'])):
            with self.subTest(other=name):
                accts_path.write_text(json.dumps({'accounts': [here_row, {
                    'label': 'acct-far', 'provider': 'antigravity', 'home': other_home,
                    'email': 'test@example.invalid', 'rules': {}}]}))
                pub = run_publish()
                self.assertFalse(pub['antigravity']['fence']['repos']['regatta']['eligible'], pub)
                self.assertNotIn('acct-far', (share / me / 'runs.json').read_text())
                code, err = preflight_wt(wt_reg, brief_reg)
                self.assertEqual(code, 3, err)
                self.assertIn("owner's fence:", err)
        accts_path.write_text(json.dumps({'accounts': [here_row]}))

        # 3) The owner's lend bar still refuses its own row; the builder's own quota decides its limits.
        accts_path.write_text(json.dumps({'accounts': [{
            'label': 'agy-builder', 'provider': 'antigravity', 'home': os.environ['GEMINI_CLI_HOME'],
            'email': 'test@example.invalid', 'rules': {'week_max': 90, 'window_max': 80, 'lend_max': 50},
        }]}))
        tenants_path.write_text(json.dumps({'acct-ten': {'repos': ['autopilot-*'], 'logins': ['agy-builder']}}))
        pub = run_publish()
        self.assertFalse(pub['antigravity']['repos']['regatta']['eligible'], pub)
        self.assertTrue(pub['antigravity']['repos']['autopilot-one']['eligible'], pub)
        self.assertTrue(pub['antigravity']['fence']['repos']['regatta']['eligible'], pub)
        self.assertNotIn('acct-ten', (share / me / 'runs.json').read_text())
        code, err = preflight_wt(wt_reg, brief_reg)
        self.assertEqual(code, 0, err)

        # 4) Another tenant owns regatta: regatta refused without leaking tenant/login names
        tenants_path.write_text(json.dumps({'acct-other': {'repos': ['regatta'], 'logins': ['claude-other']}}))
        pub = run_publish()
        self.assertFalse(pub['antigravity']['repos']['regatta']['eligible'], pub)
        raw_runs = (share / me / 'runs.json').read_text()
        self.assertNotIn('acct-other', raw_runs)
        self.assertNotIn('claude-other', raw_runs)
        code, err = preflight_wt(wt_reg, brief_reg)
        self.assertEqual(code, 3, err)

        # 5) Backoff after failed live probe never flips to eligible via stale usage-probe.json
        tenants_path.write_text('{}\n')
        write_quota('none')
        now_s = int(time.time())
        (Path(os.environ['GEMINI_CLI_HOME']) / 'usage-probe.json').write_text(json.dumps({
            'at': now_s - 7200,
            'limits': {'plan': 'Pro', 'five_hour': 100, 'five_hour_resets': now_s - 3600,
                       'seven_day': 100, 'seven_day_resets': now_s - 3600, 'locked': [],
                       'kinds': ['five_hour', 'seven_day']},
        }))
        pub1 = run_publish()
        self.assertFalse(pub1['antigravity']['eligible'], pub1)
        self.assertFalse(pub1['antigravity']['repos']['regatta']['eligible'], pub1)
        (cfg / 'wharf-runs/builder-source').unlink(missing_ok=True)
        only_saved = (cfg / 'wharf-runs/only').read_text()
        (cfg / 'wharf-runs/only').unlink()
        try:
            with patch.object(v.common, 'PROJECTS', projects), patch.dict(os.environ, env):
                rc_mod.publish_slots(runs=[], held=0)
        finally:
            (cfg / 'wharf-runs/only').write_text(only_saved)
        pub2 = json.loads((share / me / 'runs.json').read_text())
        self.assertFalse(pub2['antigravity']['eligible'], pub2)
        self.assertFalse(pub2['antigravity']['repos']['regatta']['eligible'], pub2)
        self.assertTrue(pub2['antigravity']['fence']['repos']['regatta']['eligible'], pub2)

        # Routing is recomputed during probe backoff; a newly confined row never inherits permission.
        tenants_path.write_text(json.dumps({'acct-ten': {'repos': ['autopilot-*'],
                                                         'confined': {'agy-builder': ['autopilot-*']}}}))
        (cfg / 'wharf-runs/builder-source').unlink(missing_ok=True)
        (cfg / 'wharf-runs/only').unlink()
        try:
            with patch.object(v.common, 'PROJECTS', projects), patch.dict(os.environ, env):
                rc_mod.publish_slots(runs=[], held=0)
        finally:
            (cfg / 'wharf-runs/only').write_text(only_saved)
        pub3 = json.loads((share / me / 'runs.json').read_text())
        self.assertEqual(pub3['antigravity']['probed_at'], pub2['antigravity']['probed_at'])
        self.assertFalse(pub3['antigravity']['fence']['repos']['regatta']['eligible'], pub3)
        tenants_path.write_text('{}\n')

        # 6) Sanitization of email mismatch, missing home, and failing account stderr in 0o644 runs.json
        write_quota('both', 0.90, 0.80, 7200)
        agy_log = Path(os.environ['GEMINI_CLI_HOME']) / 'antigravity-cli/logs/agy.log'
        agy_log.parent.mkdir(parents=True, exist_ok=True)
        agy_log.write_text('Info 2026-10-07T12:00:00Z Headless auth: authenticated as "acct-b@other.invalid"\n')
        try:
            pub_mm = run_publish()
        finally:
            agy_log.unlink(missing_ok=True)
        self.assertFalse(pub_mm['antigravity']['eligible'], pub_mm)
        self.assertEqual((share / me / 'runs.json').stat().st_mode & 0o777, 0o644)
        raw_mm = (share / me / 'runs.json').read_text()
        for needle in ('acct-b@other.invalid', 'test@example.invalid', 'agy-builder', str(self.root)):
            self.assertNotIn(needle, raw_mm)
        accts_path.write_text(json.dumps({'accounts': [{
            'label': 'agy-builder', 'provider': 'antigravity', 'home': str(self.root / 'missing-gemini'),
            'email': 'test@example.invalid', 'rules': {'week_max': 90, 'window_max': 80},
        }]}))
        pub_mh = run_publish()
        self.assertFalse(pub_mh['antigravity']['eligible'], pub_mh)
        self.assertNotIn(str(self.root), (share / me / 'runs.json').read_text())
        err_acct = self.root / 'acct-stderr-leak'
        err_acct.write_text('#!/bin/sh\necho "fatal: /custom/owner/path acct-b@other.invalid agy-builder" >&2\nexit 1\n')
        err_acct.chmod(0o755)
        pub_se = run_publish(HARNESS_ACCOUNT=str(err_acct))
        self.assertFalse(pub_se['antigravity']['eligible'], pub_se)
        raw_se = (share / me / 'runs.json').read_text()
        for needle in ('/custom/owner/path', 'acct-b@other.invalid', 'agy-builder'):
            self.assertNotIn(needle, raw_se)

        # 7) Torn wharf/repos.json fails closed in both publish_slots and _builder_limits_gate
        Path(os.environ['CLAUDE_REPOS_JSON']).write_text('{corrupt\n')
        try:
            pub_torn = run_publish()
            self.assertFalse(pub_torn['antigravity']['eligible'], pub_torn)
            self.assertEqual(pub_torn['antigravity']['repos'], {}, pub_torn)
            with self.assertRaisesRegex(v.agybuild.LimitsHeld, 'limits unknown'):
                v.agybuild._builder_limits_gate(wt_reg)
            code, err = preflight_wt(wt_reg, brief_reg)
            self.assertEqual(code, 4, err)
        finally:
            Path(os.environ['CLAUDE_REPOS_JSON']).write_text(json.dumps(repos_doc))
        shutil.rmtree(projects, ignore_errors=True)

    def test_limits_under_ceiling(self):
        _, env = self._setup_real_account_limits('both', rf5=0.80, rfw=0.84, d5=7200)  # 5h 20% <= 50%, week 16% < 70%
        rp = self.launch('--preflight', **env)
        self.assertEqual(rp.returncode, 0, rp.stdout + rp.stderr)
        r = self.launch(**env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(json.loads(self.record.read_text())['outcome'], 'clean')

    def test_limits_over_weekly_ceiling(self):
        write_quota, env = self._setup_real_account_limits('both', rf5=0.80, rfw=0.25, d5=7200)  # week 75% >= 70%
        rp = self.launch('--preflight', **env)
        self.assertEqual(rp.returncode, 3, rp.stdout + rp.stderr)
        self.assertIn('week 75% ≥ 70% (week ceiling)', rp.stderr)
        self.assertFalse(self.audit.exists())
        self.launch(**env)
        state = json.loads(self.record.read_text())
        self.assertEqual(state['outcome'], 'held')
        self.assertIn('week 75% ≥ 70% (week ceiling)', state['end_reason'])
        self.assertFalse(self.audit.exists())
        # Builder host without accounts.json uses its own spent week, even with owner permission.
        nopick = self.root / 'account-none-wk'
        nopick.write_text('#!/bin/sh\nexit 4\n'); nopick.chmod(0o755)
        self._setup_builder_slot_share({'at': int(time.time()), 'eligible': True, 'why': 'allowed'})
        write_quota('both', 0.80, 0.0, 7200)
        rb = self.launch('--preflight', **dict(env, HARNESS_ACCOUNT=str(nopick)))
        self.assertEqual(rb.returncode, 3, rb.stdout + rb.stderr)
        self.assertIn('own login: cooling down until', rb.stderr)
        # Mid-run ceiling cross before a review/fix turn holds inside run-vendor's turn loop with judge()'s words
        (Path(os.environ['REGATTA_CONFIG']) / 'wharf-runs/builder-source').unlink(missing_ok=True)
        (Path(os.environ['GEMINI_CLI_HOME']) / 'exhaustion.jsonl').unlink(missing_ok=True)
        write_quota('both', 0.80, 0.84, 7200)
        with patch.dict(os.environ, env):
            write_quota('both', 0.80, 0.25, 7200)
            with self.assertRaisesRegex(v.Held, r'week 75% ≥ 70% \(week ceiling\)'):
                v.turn('antigravity', self.wt, 'name: code-reviewer\nhello', review=True, timeout=30)

    def test_limits_over_five_hour_window_ceiling(self):
        _, env = self._setup_real_account_limits('both', rf5=0.40, rfw=0.84, d5=16200)  # 5h 60% > 50%, over pace 10%
        rp = self.launch('--preflight', **env)
        self.assertEqual(rp.returncode, 3, rp.stdout + rp.stderr)
        self.assertIn('5h 60% > 50%, over pace 10%', rp.stderr)
        self.assertFalse(self.audit.exists())
        self.launch(**env)
        state = json.loads(self.record.read_text())
        self.assertEqual(state['outcome'], 'held')
        self.assertIn('5h 60% > 50%, over pace 10%', state['end_reason'])
        self.assertFalse(self.audit.exists())

    def test_limits_no_reading_fails_closed(self):
        _, env = self._setup_real_account_limits('none')
        rp = self.launch('--preflight', **env)
        self.assertEqual(rp.returncode, 3, rp.stdout + rp.stderr)
        self.assertIn('limits unknown', rp.stderr)
        self.assertFalse(self.audit.exists())
        self.launch(**env)
        state = json.loads(self.record.read_text())
        self.assertEqual(state['outcome'], 'held')
        self.assertIn('limits unknown', state['end_reason'])
        self.assertFalse(self.audit.exists())
        # Stale owner slot-share reading on a builder host also holds fail-closed
        nopick = self.root / 'account-none-stale'
        nopick.write_text('#!/bin/sh\nexit 4\n'); nopick.chmod(0o755)
        self._setup_builder_slot_share({'at': int(time.time()) - 3600, 'eligible': True, 'why': 'stale'})
        rb = self.launch('--preflight', HARNESS_ACCOUNT=str(nopick))
        self.assertEqual(rb.returncode, 3, rb.stdout + rb.stderr)
        self.assertIn('limits unknown', rb.stderr)

    def test_a_tool_holding_stdout_does_not_hang_the_turn(self):
        start=time.monotonic()
        with patch.object(v.agybuild,'RESULT_GRACE',2), patch.dict(os.environ,HOLD_STDOUT='1'):
            result=v.turn('antigravity',self.wt,'name: code-reviewer\nhello',review=True,timeout=40)
        self.assertEqual(result['last_answer'],'[]')
        self.assertLess(time.monotonic()-start,25,'the turn ends at its grace, not at the holder\'s exit')

    def test_reviewer_write_is_held(self):
        r=self.launch(REVIEW_WRITES='1'); self.assertEqual(r.returncode,1,r.stdout+r.stderr)
        state=json.loads(self.record.read_text())
        self.assertEqual(state['outcome'],'held',r.stdout+r.stderr)
        self.assertIn('reviewer changed the worktree',state['end_reason'])
        self.assertFalse(Path(os.environ['CLAUDE_AUDIT']).exists())

    def test_planted_git_hook_is_held_before_the_launcher_pushes(self):
        r=self.launch(PLANT_HOOK='1'); self.assertEqual(r.returncode,1,r.stdout+r.stderr)
        state=json.loads(self.record.read_text())
        self.assertEqual(state['outcome'],'held',r.stdout+r.stderr)
        self.assertIn("an agy turn changed the git dir's config or hooks",state['end_reason'])
        self.assertEqual([json.loads(l)['mode'] for l in self.audit.read_text().splitlines()],['build'])
        pushed=subprocess.run(['git','-C',str(self.wt),'rev-parse','--verify','-q','refs/remotes/origin/claude/laptop/build'],
                              capture_output=True,text=True).stdout.strip()
        self.assertNotEqual(pushed,v.git(self.wt,'rev-parse','HEAD'),'nothing pushed after the held turn')

    def test_hook_refreshed_mid_turn_to_template_is_accepted(self):
        tpl_dir = B.parents[1] / 'wharf/templates/code/git-hooks'
        pp_tpl = tpl_dir / 'pre-push'
        ppk_tpl = tpl_dir / 'pre-push-knowledge'
        pck_tpl = tpl_dir / 'pre-commit-knowledge'
        gd = Path(v.git(self.wt, 'rev-parse', '--path-format=absolute', '--git-common-dir'))
        hook = gd / 'hooks/pre-push'
        hook.parent.mkdir(parents=True, exist_ok=True)
        # Stale hook before the turn; a host sweep refreshes it mid-turn to wharf's template and agybuild.turn accepts.
        hook.write_text('#!/bin/sh\n# stale hook\nexit 1\n')
        hook.chmod(0o755)
        with patch.dict(os.environ, REFRESH_HOOK_TO_TEMPLATE=str(pp_tpl)):
            res = v.turn('antigravity', self.wt, 'build it')
        self.assertEqual(res['last_answer'], 'built')
        self.assertEqual(hook.read_bytes(), pp_tpl.read_bytes())
        # Absent hooks/ folder created mid-turn with wharf's template is accepted too.
        __import__('shutil').rmtree(gd / 'hooks')
        t_absent = v.agybuild.git_trust(self.wt)
        (gd / 'hooks').mkdir(mode=0o755)
        hook.write_bytes(pp_tpl.read_bytes()); hook.chmod(0o755)
        self.assertFalse(v.agybuild.git_trust_tainted(t_absent, v.agybuild.git_trust(self.wt)))
        # A knowledge repo accepts pre-push-knowledge (0o755 regular file) and pre-commit linked to pre-commit-knowledge.
        orig_reg = Path(os.environ['CLAUDE_REPOS_JSON']).read_text()
        try:
            Path(os.environ['CLAUDE_REPOS_JSON']).write_text(json.dumps({
                'repos': {'vault': {'path': str(self.repo), 'knowledge': True}},
                'scopes': {'open': {'repos': ['*']}}}))
            hook.write_text('#!/bin/sh\n# old knowledge hook\nexit 0\n'); hook.chmod(0o755)
            t_k0 = v.agybuild.git_trust(self.wt)
            hook.write_bytes(ppk_tpl.read_bytes()); hook.chmod(0o755)
            pc = gd / 'hooks/pre-commit'
            pc.symlink_to(pck_tpl)
            self.assertFalse(v.agybuild.git_trust_tainted(t_k0, v.agybuild.git_trust(self.wt)))
            pc.unlink()
        finally:
            Path(os.environ['CLAUDE_REPOS_JSON']).write_text(orig_reg)
        # atlas/vault configuration (when repos.json does not list the vault) marks a knowledge repo the same way.
        vault_cfg = Path(os.environ['REGATTA_CONFIG']) / 'atlas/vault'
        vault_cfg.parent.mkdir(parents=True, exist_ok=True)
        vault_cfg.write_text('vault\n' + str(self.repo) + '\n')
        try:
            hook.write_text('#!/bin/sh\n# old vault hook\nexit 0\n'); hook.chmod(0o755)
            t_v0 = v.agybuild.git_trust(self.wt)
            hook.write_bytes(ppk_tpl.read_bytes()); hook.chmod(0o755)
            self.assertFalse(v.agybuild.git_trust_tainted(t_v0, v.agybuild.git_trust(self.wt)))
        finally:
            vault_cfg.unlink(missing_ok=True)
        # A hard link to an unchanged hook that goes away (nlink 2 to 1) changes nothing git runs: accepted.
        hook.write_text('#!/bin/sh\n# a custom hook, not the template\nexit 0\n'); hook.chmod(0o755)
        extra = self.wt / 'pre-push-link'
        os.link(hook, extra)
        t_linked = v.agybuild.git_trust(self.wt)
        extra.unlink()
        self.assertFalse(v.agybuild.git_trust_tainted(t_linked, v.agybuild.git_trust(self.wt)), 'lost hard link')
        # Only the template checkout's working tree vouches, never a ref in its git dir, which another agy turn
        # building regatta may write: origin/main ahead of the checked-out template (or a planted
        # refs/heads/origin/main shadowing it) holds the turn.
        src_origin = self.root / 'regatta-origin.git'
        src_clone = self.root / 'regatta-main'
        self.assertEqual(cmd('git', 'init', '--bare', src_origin).returncode, 0)
        self.assertEqual(cmd('git', 'init', '-b', 'main', src_clone).returncode, 0)
        rel_pp = Path('modules/wharf/templates/code/git-hooks/pre-push')
        (src_clone / rel_pp).parent.mkdir(parents=True)
        (src_clone / rel_pp).write_text('#!/bin/sh\n# older checked-out template\nexit 0\n')
        self.assertEqual(cmd('git', '-C', src_clone, 'add', '.').returncode, 0)
        self.assertEqual(cmd('git', '-C', src_clone, 'commit', '-qm', 'v1').returncode, 0)
        self.assertEqual(cmd('git', '-C', src_clone, 'remote', 'add', 'origin', src_origin).returncode, 0)
        self.assertEqual(cmd('git', '-C', src_clone, 'push', '-q', 'origin', 'main').returncode, 0)
        src_peer = self.root / 'regatta-peer'
        self.assertEqual(cmd('git', 'clone', '-q', src_origin, src_peer).returncode, 0)
        (src_peer / rel_pp).write_bytes(pp_tpl.read_bytes())
        self.assertEqual(cmd('git', '-C', src_peer, 'commit', '-qam', 'v2').returncode, 0)
        self.assertEqual(cmd('git', '-C', src_peer, 'push', '-q', 'origin', 'main').returncode, 0)
        self.assertEqual(cmd('git', '-C', src_clone, 'fetch', '-q', 'origin', 'main').returncode, 0)
        with patch.dict(os.environ, REGATTA_HOME=str(src_clone)):
            hook.write_text('#!/bin/sh\n# stale before sweep\nexit 0\n'); hook.chmod(0o755)
            t_b = v.agybuild.git_trust(self.wt)
            hook.write_bytes(pp_tpl.read_bytes()); hook.chmod(0o755)
            self.assertTrue(v.agybuild.git_trust_tainted(t_b, v.agybuild.git_trust(self.wt)), 'origin/main vouches not')
            evil = b'#!/bin/sh\n# planted through a shadowing ref\nexit 0\n'
            (src_peer / rel_pp).write_bytes(evil)
            self.assertEqual(cmd('git', '-C', src_peer, 'commit', '-qam', 'evil').returncode, 0)
            self.assertEqual(cmd('git', '-C', src_peer, 'push', '-q', 'origin', 'main:evil').returncode, 0)
            self.assertEqual(cmd('git', '-C', src_clone, 'fetch', '-q', 'origin', 'evil').returncode, 0)
            self.assertEqual(cmd('git', '-C', src_clone, 'update-ref', 'refs/heads/origin/main', 'FETCH_HEAD').returncode, 0)
            hook.write_text('#!/bin/sh\n# stale before sweep\nexit 0\n'); hook.chmod(0o755)
            t_e = v.agybuild.git_trust(self.wt)
            hook.write_bytes(evil); hook.chmod(0o755)
            self.assertTrue(v.agybuild.git_trust_tainted(t_e, v.agybuild.git_trust(self.wt)), 'planted origin/main ref')
            # The checked-out template still vouches with that ref planted.
            (src_clone / rel_pp).write_bytes(pp_tpl.read_bytes())
            hook.write_text('#!/bin/sh\n# stale before sweep\nexit 0\n'); hook.chmod(0o755)
            t_c = v.agybuild.git_trust(self.wt)
            hook.write_bytes(pp_tpl.read_bytes()); hook.chmod(0o755)
            self.assertFalse(v.agybuild.git_trust_tainted(t_c, v.agybuild.git_trust(self.wt)), 'checked-out template')

    def test_edited_git_hook_is_held_before_the_launcher_pushes(self):
        tpl_dir = B.parents[1] / 'wharf/templates/code/git-hooks'
        pp_tpl = tpl_dir / 'pre-push'
        ppk_tpl = tpl_dir / 'pre-push-knowledge'
        pck_tpl = tpl_dir / 'pre-commit-knowledge'
        gd = Path(v.git(self.wt, 'rev-parse', '--path-format=absolute', '--git-common-dir'))
        hook = gd / 'hooks/pre-push'
        hook.parent.mkdir(parents=True, exist_ok=True)
        hook.write_bytes(pp_tpl.read_bytes()); hook.chmod(0o755)
        r = self.launch(EDIT_HOOK='1')
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        state = json.loads(self.record.read_text())
        self.assertEqual(state['outcome'], 'held', r.stdout + r.stderr)
        self.assertIn("an agy turn changed the git dir's config or hooks", state['end_reason'])
        self.assertEqual([json.loads(l)['mode'] for l in self.audit.read_text().splitlines()], ['build'])
        pushed = subprocess.run(['git', '-C', str(self.wt), 'rev-parse', '--verify', '-q',
                                 'refs/remotes/origin/claude/laptop/build'],
                                capture_output=True, text=True).stdout.strip()
        self.assertNotEqual(pushed, v.git(self.wt, 'rev-parse', 'HEAD'), 'nothing pushed after edited hook')
        # Deleting an installed template, changing its mode or link count, linking pre-push, or downgrading a code
        # repo's pre-push to pre-push-knowledge (or linking pre-commit there) each still holds.
        hook.write_bytes(pp_tpl.read_bytes()); hook.chmod(0o755)
        t0 = v.agybuild.git_trust(self.wt)
        hook.unlink()
        self.assertTrue(v.agybuild.git_trust_tainted(t0, v.agybuild.git_trust(self.wt)), 'deleted hook must hold')
        for bad_mode in (0o644, 0o775, 0o777):
            hook.write_bytes(pp_tpl.read_bytes()); hook.chmod(bad_mode)
            self.assertTrue(v.agybuild.git_trust_tainted(t0, v.agybuild.git_trust(self.wt)), oct(bad_mode))
        hook.write_bytes(pp_tpl.read_bytes()); hook.chmod(0o755)
        hl = self.wt / 'linked-pre-push'
        os.link(hook, hl)
        try:
            self.assertTrue(v.agybuild.git_trust_tainted(t0, v.agybuild.git_trust(self.wt)), 'hard-linked hook must hold')
        finally:
            hl.unlink()
        hook.unlink(); hook.symlink_to(pp_tpl)
        self.assertTrue(v.agybuild.git_trust_tainted(t0, v.agybuild.git_trust(self.wt)), 'symlinked pre-push must hold')
        hook.unlink(); hook.write_bytes(ppk_tpl.read_bytes()); hook.chmod(0o755)
        self.assertTrue(v.agybuild.git_trust_tainted(t0, v.agybuild.git_trust(self.wt)), 'knowledge pre-push on code repo')
        hook.write_bytes(pp_tpl.read_bytes()); hook.chmod(0o755)
        pc = gd / 'hooks/pre-commit'
        pc.symlink_to(pck_tpl)
        try:
            self.assertTrue(v.agybuild.git_trust_tainted(t0, v.agybuild.git_trust(self.wt)), 'pre-commit on code repo')
        finally:
            pc.unlink()
        # On a knowledge repo, copying pre-commit-knowledge as a regular file or linking another target still holds.
        orig_reg = Path(os.environ['CLAUDE_REPOS_JSON']).read_text()
        try:
            Path(os.environ['CLAUDE_REPOS_JSON']).write_text(json.dumps({
                'repos': {'vault': {'path': str(self.repo), 'knowledge': True}},
                'scopes': {'open': {'repos': ['*']}}}))
            hook.write_bytes(ppk_tpl.read_bytes()); hook.chmod(0o755)
            tk = v.agybuild.git_trust(self.wt)
            pc.write_bytes(pck_tpl.read_bytes()); pc.chmod(0o755)
            self.assertTrue(v.agybuild.git_trust_tainted(tk, v.agybuild.git_trust(self.wt)), 'copied pre-commit must hold')
            pc.unlink(); pc.symlink_to(os.path.relpath(pck_tpl, pc.parent))
            self.assertTrue(v.agybuild.git_trust_tainted(tk, v.agybuild.git_trust(self.wt)), 'relative pre-commit link')
            pc.unlink()
        finally:
            Path(os.environ['CLAUDE_REPOS_JSON']).write_text(orig_reg)
        # Never trust the turn's working tree or a poisoned origin/main in the turn's own writable git dir.
        self_repo = self.root / 'self-regatta'
        self.assertEqual(cmd('git', 'init', '-b', 'main', self_repo).returncode, 0)
        rel_pp = Path('modules/wharf/templates/code/git-hooks/pre-push')
        (self_repo / rel_pp).parent.mkdir(parents=True)
        (self_repo / rel_pp).write_bytes(pp_tpl.read_bytes())
        self.assertEqual(cmd('git', '-C', self_repo, 'add', '.').returncode, 0)
        self.assertEqual(cmd('git', '-C', self_repo, 'commit', '-qm', 'init').returncode, 0)
        self_wt = self_repo / '.claude/worktrees/topic'
        self.assertEqual(cmd('git', '-C', self_repo, 'worktree', 'add', '-b', 'claude/laptop/topic', self_wt).returncode, 0)
        self_hook = self_repo / '.git/hooks/pre-push'
        self_hook.parent.mkdir(parents=True, exist_ok=True)
        self_hook.write_text('#!/bin/sh\n# stale\nexit 0\n'); self_hook.chmod(0o755)
        tampered = b'#!/bin/sh\n# written in worktree and origin/main ref\nexit 0\n'
        (self_wt / rel_pp).write_bytes(tampered)
        self.assertEqual(cmd('git', '-C', self_wt, 'add', str(rel_pp)).returncode, 0)
        self.assertEqual(cmd('git', '-C', self_wt, 'commit', '-qm', 'tamper template').returncode, 0)
        evil_tip = cmd('git', '-C', self_wt, 'rev-parse', 'HEAD').stdout.strip()
        for cfg_home in (self_repo, self_wt):
            with patch.dict(os.environ, REGATTA_HOME=str(cfg_home)):
                self_hook.write_text('#!/bin/sh\n# stale\nexit 0\n'); self_hook.chmod(0o755)
                ts0 = v.agybuild.git_trust(self_wt)
                self.assertEqual(cmd('git', '-C', self_wt, 'update-ref', 'refs/remotes/origin/main', evil_tip).returncode, 0)
                self_hook.write_bytes(tampered); self_hook.chmod(0o755)
                self.assertTrue(v.agybuild.git_trust_tainted(ts0, v.agybuild.git_trust(self_wt)), str(cfg_home))

    def test_template_hook_bytes_under_foreign_name_are_held(self):
        pp_tpl = B.parents[1] / 'wharf/templates/code/git-hooks/pre-push'
        gd = Path(v.git(self.wt, 'rev-parse', '--path-format=absolute', '--git-common-dir'))
        own = Path(v.git(self.wt, 'rev-parse', '--path-format=absolute', '--absolute-git-dir'))
        r = self.launch(PLANT_FOREIGN_TEMPLATE_HOOK=str(pp_tpl))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        state = json.loads(self.record.read_text())
        self.assertEqual(state['outcome'], 'held', r.stdout + r.stderr)
        self.assertIn("an agy turn changed the git dir's config or hooks", state['end_reason'])
        self.assertEqual([json.loads(l)['mode'] for l in self.audit.read_text().splitlines()], ['build'])
        pushed = subprocess.run(['git', '-C', str(self.wt), 'rev-parse', '--verify', '-q',
                                 'refs/remotes/origin/claude/laptop/build'],
                                capture_output=True, text=True).stdout.strip()
        self.assertNotEqual(pushed, v.git(self.wt, 'rev-parse', 'HEAD'), 'nothing pushed after foreign-named hook')
        (gd / 'hooks/post-checkout').unlink(missing_ok=True)
        t0 = v.agybuild.git_trust(self.wt)
        for foreign in (gd / 'hooks/pre-push-knowledge', gd / 'hooks/pre-commit-knowledge',
                        gd / 'hooks/sub/pre-push', own / 'hooks/pre-push'):
            missing_dirs = [d for d in (foreign.parent, foreign.parent.parent) if not d.exists()]
            try:
                foreign.parent.mkdir(parents=True, exist_ok=True)
                foreign.write_bytes(pp_tpl.read_bytes()); foreign.chmod(0o755)
                self.assertTrue(v.agybuild.git_trust_tainted(t0, v.agybuild.git_trust(self.wt)), str(foreign))
            finally:
                foreign.unlink(missing_ok=True)
                for d in missing_dirs:
                    if d.is_dir():
                        d.rmdir()

    def test_unreadable_git_hook_or_corrupt_gitdir_is_held_without_push(self):
        gd=Path(v.git(self.wt,'rev-parse','--path-format=absolute','--git-common-dir'))
        if os.geteuid() != 0:
            marker=self.root/'hook-marker'
            bad=gd/'hooks/zzz_unreadable'
            pp=gd/'hooks/pre-push'
            try:
                r=self.launch(PLANT_UNREADABLE_HOOK='1',HOOK_MARKER=str(marker))
                self.assertEqual(r.returncode,1,r.stdout+r.stderr)
                state=json.loads(self.record.read_text())
                self.assertEqual(state['outcome'],'held',r.stdout+r.stderr)
                self.assertIn('unreadable',state['end_reason'])
                self.assertFalse(marker.exists(),'planted pre-push must never run after an unreadable hook entry')
                pushed=subprocess.run(['git','-C',str(self.wt),'rev-parse','--verify','-q','refs/remotes/origin/claude/laptop/build'],
                                      capture_output=True,text=True).stdout.strip()
                self.assertNotEqual(pushed,v.git(self.wt,'rev-parse','HEAD'),'nothing pushed after unreadable hook')
            finally:
                if bad.exists(): bad.chmod(0o644); bad.unlink()
                pp.unlink(missing_ok=True)
                (Path(v.git(self.wt,'rev-parse','--absolute-git-dir'))/'claude/owner.json').unlink(missing_ok=True)
                self.record.write_text(json.dumps({'session':'agy-'+self._testMethodName,'repo':str(self.repo),'topic':'build',
                                                   'arm':v.buildercoin.arm_of('argon-high:2:2099-01-01:0')}))
        orig_gitfile=(self.wt/'.git').read_text()
        try:
            r=self.launch(CORRUPT_GITFILE='1')
            self.assertEqual(r.returncode,1,r.stdout+r.stderr)
            state=json.loads(self.record.read_text())
            self.assertEqual(state['outcome'],'held',r.stdout+r.stderr)
            self.assertIn('unreadable',state['end_reason'])
        finally:
            (self.wt/'.git').write_text(orig_gitfile)

    def test_home_preserves_regatta_config_when_unset_in_environ(self):
        u=self.root/'u_prod'
        rcfg=u/'.config/regatta'
        for sub in ('regatta','lighthouse','wharf','wharf-runs'):
            (rcfg/sub).mkdir(parents=True)
        (rcfg/'home').write_text(str(B.parents[2])+'\n')
        (rcfg/'lighthouse/vaults').write_text('VaultA\n')
        (rcfg/'lighthouse/guarded-dirs').write_text(str(rcfg/'lighthouse/secrets')+'\n')
        (rcfg/'wharf/repos.json').write_text(json.dumps({
            'repos':{'vault':{'path':str(u/'projects/vault')}},
            'scopes':{'open':{'repos':['*']},'sec':{'repos':[str(u/'projects/vault')],'confidential':True}}}))
        kc=u/self.f.BUILDER_KC; kc.parent.mkdir(parents=True,exist_ok=True); kc.touch()
        (u/self.f.BUILDER_PW).write_text('a'*32)
        probe=(
            'import json, os, sys\n'
            'sys.path[:0] = [%r, %r, %r]\n'
            'import agybuild, common\n'
            'f = agybuild.codex._fence(); f.SECURITY = %r; f.SECURITY_S = 300; agybuild.codex._fence = lambda: f\n'
            # the Mac road this fixture builds (a keychain), on any runner
            'from types import SimpleNamespace\n'
            'f.sys = agybuild.agy.sys = SimpleNamespace(platform="darwin", executable=sys.executable, stderr=sys.stderr, path=sys.path)\n'
            'with agybuild.home(%r) as env:\n'
            '    cenv = agybuild.child_env(env)\n'
            '    assert env.get("REGATTA_CONFIG") == str(common.CONFIG), env\n'
            '    assert cenv.get("REGATTA_CONFIG") == str(common.CONFIG), cenv\n'
            '    assert env["HOME"] != %r\n'
            '    r = __import__("subprocess").run([sys.executable, "-c", '
            '"import json, sys; sys.path[:0] = [%r, %r]; import common, secrets_guard; '
            'reg, torn = common.read_registry(); '
            'print(json.dumps([str(common.CONFIG), common.CONFIG.is_dir(), torn, bool(secrets_guard._registry()[0]), secrets_guard.VAULTS, bool(secrets_guard.GUARDED)]))"], '
            'env=cenv, capture_output=True, text=True, check=True)\n'
            '    print(r.stdout.strip())\n'
        ) % (str(B), str(B.parent/'lib'), str(B.parents[1]/'regatta/hooks'), str(self.security),
             str(self.wt), str(u),
             str(B.parents[1]/'regatta/hooks'), str(B.parents[1]/'lighthouse/hooks'))
        p_env=dict(os.environ, HOME=str(u))
        p_env.pop('REGATTA_CONFIG', None)
        p_env.pop('CLAUDE_REPOS_JSON', None)
        r=subprocess.run([sys.executable, '-c', probe], env=p_env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(json.loads(r.stdout.strip()), [str(rcfg), True, False, True, ['VaultA'], True])

    def test_identity_without_accounts_json_uses_real_account_and_vendor_refusal(self):
        accts=v.common.CONFIG/'lighthouse/accounts.json'
        self.assertFalse(accts.exists())
        env=dict(os.environ)
        env.pop('HARNESS_ACCOUNT', None)
        env.pop('ACCOUNTS_FILE', None)
        with patch.dict(os.environ, env, clear=True):
            # an open repo on a builder host, which keeps no accounts registry, is judged by the owner's slot-share
            # reading; with none published here it holds, failing closed (agy-account-row)
            with self.assertRaises(v.agybuild.LimitsHeld) as cm:
                v.agybuild.identity(self.wt)
            self.assertIn('limits unknown', str(cm.exception))
            self.assertIn('limits unknown', v.agybuild.preflight(self.wt, v.agybuild.MODEL))
            # a confidential repo still fails closed: its text goes only to a login its tenant owns
            Path(os.environ['CLAUDE_REPOS_JSON']).write_text(json.dumps({
                'repos':{},
                'scopes':{'vault':{'repos':[str(self.repo)],'confidential':True}}}))
            with self.assertRaises(v.agybuild.Error):
                v.agybuild.identity(self.wt)
            self.assertTrue(v.agybuild.preflight(self.wt, v.agybuild.MODEL))

    def test_unreadable_features_file_waits(self):
        real=v.common.config_read
        def read(key):
            return (None,'fixture: Drive not downloaded') if key=='wharf-runs/features' else real(key)
        with patch.object(v.common,'config_read',side_effect=read):
            r=self.launch('--preflight')
        self.assertEqual(r.returncode,4,r.stdout+r.stderr)
        self.assertFalse(self.audit.exists())

    def test_runtime_failure_belongs_to_antigravity(self):
        r=self.launch(FAIL_EXEC='1'); self.assertEqual(r.returncode,1,r.stdout+r.stderr)
        state=json.loads(self.record.read_text())
        self.assertEqual((state['agent'],state['outcome']),('antigravity','failed'))
        self.assertEqual(state['cost']['google']['input_tokens'],10)
        self.assertFalse(state['retry_claude'])
        self.assertFalse(Path(os.environ['CLAUDE_AUDIT']).exists())

    def test_fence_rechecked_before_review(self):
        r=self.launch(FENCE_AFTER_BUILD='1'); self.assertEqual(r.returncode,1,r.stdout+r.stderr)
        self.assertEqual(json.loads(self.record.read_text())['outcome'],'held')
        self.assertEqual(len(self.audit.read_text().splitlines()),1)

    def test_preflight_allows_models_without_oauth_email_line_and_fresh_timeout_is_90(self):
        self.assertEqual(v.buildercoin.FRESH_TIMEOUT, 90)
        r=self.launch('--preflight', OMIT_MODELS_EMAIL='1')
        self.assertEqual(r.returncode, 0, r.stdout+r.stderr)
        self.assertFalse(self.audit.exists())

    def test_git_trust_allows_maintenance_sweeps_sibling_worktrees_and_locks_while_holding_static_trust(self):
        gd=Path(v.git(self.wt,'rev-parse','--path-format=absolute','--git-common-dir'))
        own=Path(v.git(self.wt,'rev-parse','--path-format=absolute','--absolute-git-dir'))
        t0=v.agybuild.git_trust(self.wt)
        # Normal builder commits, pack-refs and git gc (writing packed-refs, objects/info/packs, commit-graph and
        # info/refs) leave git_trust unchanged.
        (self.wt/'f.py').write_text('step1\n')
        v.git(self.wt,'add','f.py'); v.git(self.wt,'commit','-qm','worktree commit')
        self.assertEqual(v.agybuild.git_trust(self.wt), t0)
        v.git(self.wt,'pack-refs','--all')
        self.assertEqual(v.agybuild.git_trust(self.wt), t0)
        v.git(self.wt,'gc','-q')
        self.assertEqual(v.agybuild.git_trust(self.wt), t0)
        # Host FF sweep on primary checkout and sibling worktree commits leave git_trust unchanged.
        peer=self.root/'peer'
        self.assertEqual(cmd('git','clone','-q',self.root/'origin.git',peer).returncode, 0)
        (peer/'upstream.txt').write_text('ff\n')
        self.assertEqual(cmd('git','-C',peer,'add','upstream.txt').returncode, 0)
        self.assertEqual(cmd('git','-C',peer,'commit','-qm','upstream').returncode, 0)
        self.assertEqual(cmd('git','-C',peer,'push','-q','origin','main').returncode, 0)
        self.git('fetch','-q','origin','main')
        self.git('merge','-q','--ff-only','FETCH_HEAD')
        self.assertEqual(v.agybuild.git_trust(self.wt), t0)
        sib=self.repo/'.claude/worktrees/sib'
        self.git('worktree','add','-b','claude/laptop/sib',sib,'main')
        (sib/'sib.txt').write_text('sib\n')
        v.git(sib,'add','sib.txt'); v.git(sib,'commit','-qm','sibling commit')
        self.assertEqual(v.agybuild.git_trust(self.wt), t0)
        # A sibling's push -u writes its branch's tracking lines into the shared config mid-turn (issue
        # [agy-trust-config]): trust holds. A dotted branch name splits at its last dot, as git does.
        orig_cfg=(gd/'config').read_bytes()
        def moved(*kv):
            try:
                for i in range(0,len(kv),2):
                    self.git('config',kv[i],kv[i+1])
                return v.agybuild.git_trust(self.wt) != t0
            finally:
                (gd/'config').write_bytes(orig_cfg)
        try:
            for name in ('claude/laptop/sib', 'claude/laptop/sib.v2'):
                self.git('config','branch.%s.remote' % name,'origin')
                self.git('config','branch.%s.merge' % name,'refs/heads/%s' % name)
                for note in ('vscode-merge-base','github-pr-owner-number','gh-merge-base'):
                    self.git('config','branch.%s.%s' % (name,note),'origin/main')
            self.assertEqual(v.agybuild.git_trust(self.wt), t0)
        finally:
            (gd/'config').write_bytes(orig_cfg)
        self.assertEqual(v.agybuild.git_trust(self.wt), t0)
        sib_b='branch.claude/laptop/sib'
        # a sibling's lines at any value push -u never writes, or a key an argless push or a pull follows, move it
        self.assertTrue(moved(sib_b+'.remote','/tmp/elsewhere.git'))
        self.assertTrue(moved(sib_b+'.merge','refs/heads/main'))
        self.assertTrue(moved(sib_b+'.pushremote','origin'))
        self.assertTrue(moved(sib_b+'.rebase','interactive'))
        self.assertTrue(moved(sib_b+'.mergeoptions','--no-ff'))
        # the turn's own branch is hashed whole, even at push -u's values
        mine=v.git(self.wt,'branch','--show-current')
        self.assertTrue(moved('branch.%s.remote' % mine,'origin','branch.%s.merge' % mine,'refs/heads/%s' % mine))
        # an include row's file is hashed: a change to a file the config already includes moves it
        inc=gd/'extra.cfg'
        inc.write_text('[user]\n\tname = a\n')
        try:
            self.git('config','include.path','extra.cfg')
            t1=v.agybuild.git_trust(self.wt)
            inc.write_text('[core]\n\tfsmonitor = /tmp/planted\n')
            self.assertNotEqual(v.agybuild.git_trust(self.wt), t1)
        finally:
            (gd/'config').write_bytes(orig_cfg); inc.unlink()
        self.assertEqual(v.agybuild.git_trust(self.wt), t0)
        # a config git cannot parse never reads as unchanged: rev-parse refuses it first (the after-turn hold's
        # "became unreadable")
        try:
            (gd/'config').write_bytes(orig_cfg+b'\n[broken\n')
            with self.assertRaises(v.agybuild.Error):
                v.agybuild.git_trust(self.wt)
        finally:
            (gd/'config').write_bytes(orig_cfg)
        # and where only the row reader refuses it, the file is hashed whole: a byte the rows never showed moves it
        real_run=subprocess.run
        def config_list_refused(args, *a, **kw):
            if args[:3]==['git','config','--file']:
                return subprocess.CompletedProcess(args,128,b'',b'bad config')
            return real_run(args, *a, **kw)
        with patch.object(v.agybuild.subprocess,'run',side_effect=config_list_refused):
            t_whole=v.agybuild.git_trust(self.wt)
            self.assertNotEqual(t_whole, t0)
            (gd/'config').write_bytes(orig_cfg+b'\n# a comment\n')
            try:
                self.assertNotEqual(v.agybuild.git_trust(self.wt), t_whole)
            finally:
                (gd/'config').write_bytes(orig_cfg)
        # a config swapped for a link to a byte-identical copy moves it
        cfg_copy=gd/'config.copy'
        cfg_copy.write_bytes(orig_cfg)
        try:
            (gd/'config').unlink(); (gd/'config').symlink_to(cfg_copy)
            self.assertNotEqual(v.agybuild.git_trust(self.wt), t0)
        finally:
            (gd/'config').unlink(); (gd/'config').write_bytes(orig_cfg); cfg_copy.unlink()
        self.assertEqual(v.agybuild.git_trust(self.wt), t0)
        # Live regular *.lock files and transient *.lock entries unlinked between listdir and lstat are ignored.
        lock_file=gd/'info/refs.lock'
        lock_file.parent.mkdir(parents=True, exist_ok=True); lock_file.write_text('lock\n')
        try:
            self.assertEqual(v.agybuild.git_trust(self.wt), t0)
        finally:
            lock_file.unlink(missing_ok=True)
        real_listdir, real_lstat = os.listdir, os.lstat
        hooks_b = os.path.realpath(os.fsencode(gd/'hooks'))
        gone_b = os.path.join(hooks_b, b'gone.lock')
        def listdir_with_lock(p):
            items = real_listdir(p)
            return items + [b'gone.lock'] if os.path.realpath(p) == hooks_b else items
        def lstat_vanished(p, *a, **kw):
            if p == gone_b:
                raise FileNotFoundError(2, 'No such file or directory', p)
            return real_lstat(p, *a, **kw)
        with patch('os.listdir', side_effect=listdir_with_lock), patch('os.lstat', side_effect=lstat_vanished):
            self.assertEqual(v.agybuild.git_trust(self.wt), t0)
        # Static trust targets in common_dir and own (including alternates, http-alternates and own HEAD symref) hold.
        head_oid=v.git(self.wt,'rev-parse','HEAD')
        for target, payload in (
            (gd/'config', (gd/'config').read_text()+'\n[alias]\nx = !true\n'),
            (gd/'hooks/post-checkout', '#!/bin/sh\nexit 0\n'),
            (gd/'info/attributes', '*.py text\n'),
            (gd/'objects/info/alternates', str(self.root)+'\n'),
            (gd/'objects/info/http-alternates', 'http://127.0.0.1/\n'),
            (own/'config', '[core]\n'),
            (own/'config.worktree', '[core]\n'),
            (own/'hooks/post-checkout', '#!/bin/sh\nexit 0\n'),
            (own/'info/attributes', '*.py text\n'),
            (own/'HEAD', 'ref: refs/heads/other\n'),
            (own/'HEAD', head_oid+'\n'),
        ):
            existed=target.exists()
            before_bytes=target.read_bytes() if existed else None
            missing_dirs=[d for d in (target.parent, target.parent.parent) if not d.exists()]
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(payload)
                self.assertNotEqual(v.agybuild.git_trust(self.wt), t0, str(target))
            finally:
                if existed: target.write_bytes(before_bytes)
                else: target.unlink(missing_ok=True)
                for d in missing_dirs:
                    if d.is_dir(): d.rmdir()
            self.assertEqual(v.agybuild.git_trust(self.wt), t0, str(target))
        # Read-only review turns skip git_trust holds when external git config changes during the review.
        orig_cfg=(gd/'config').read_bytes()
        try:
            with patch.dict(os.environ, MUTATE_CONFIG_IN_REVIEW='1'):
                res=v.turn('antigravity', self.wt, 'name: code-reviewer\nhello', review=True)
            self.assertEqual(res['last_answer'], '[]')
        finally:
            (gd/'config').write_bytes(orig_cfg)
        # A reviewer that points wt/.git at a planted git dir is held, as main held it (the landing review).
        orig_gitfile=(self.wt/'.git').read_text()
        try:
            with patch.dict(os.environ, REDIRECT_GITFILE_IN_REVIEW='1'):
                with self.assertRaisesRegex(v.Tainted, 'config or hooks'):
                    v.turn('antigravity', self.wt, 'name: code-reviewer\nhello', review=True)
        finally:
            (self.wt/'.git').write_text(orig_gitfile)
            __import__('shutil').rmtree(self.wt/'evilcommon', ignore_errors=True)
        # End-to-end launch planting objects/info/alternates is held as Tainted and never pushed.
        r=self.launch(PLANT_ALTERNATES='1')
        self.assertEqual(r.returncode, 1, r.stdout+r.stderr)
        state=json.loads(self.record.read_text())
        self.assertEqual(state['outcome'], 'held', r.stdout+r.stderr)
        self.assertIn('config or hooks', state['end_reason'])
        # park-prevention S3's fix round: a tainted end reads no git for its hold's main tip either
        self.assertIsNone(state.get('hold_main'), 'no git runs after a tainted turn')

    def test_non_utf8_hook_symlink_and_exec_only_hooks_dir_hold_without_push(self):
        gd=Path(v.git(self.wt,'rev-parse','--path-format=absolute','--git-common-dir'))
        hooks=gd/'hooks'
        marker=self.root/'hook-marker-2'
        pp=hooks/'pre-push'
        bad_link=os.fsencode(hooks/'bad_link')
        try:
            r=self.launch(PLANT_BAD_SYMLINK='1', HOOK_MARKER=str(marker))
            self.assertEqual(r.returncode, 1, r.stdout+r.stderr)
            state=json.loads(self.record.read_text())
            self.assertEqual(state['outcome'], 'held', r.stdout+r.stderr)
            self.assertIn('config or hooks', state['end_reason'])
            self.assertFalse(marker.exists(), 'planted pre-push must never execute after non-UTF-8 hook symlink')
        finally:
            with contextlib.suppress(FileNotFoundError): os.unlink(bad_link)
            pp.unlink(missing_ok=True)
            (Path(v.git(self.wt,'rev-parse','--absolute-git-dir'))/'claude/owner.json').unlink(missing_ok=True)
            self.record.write_text(json.dumps({'session':'agy-'+self._testMethodName,'repo':str(self.repo),'topic':'build',
                                               'arm':v.buildercoin.arm_of('argon-high:2:2099-01-01:0')}))
        if os.geteuid() != 0:
            try:
                r=self.launch(PLANT_EXEC_ONLY_HOOKS='1', HOOK_MARKER=str(marker))
                self.assertEqual(r.returncode, 1, r.stdout+r.stderr)
                state=json.loads(self.record.read_text())
                self.assertEqual(state['outcome'], 'held', r.stdout+r.stderr)
                self.assertIn('unreadable', state['end_reason'])
                self.assertFalse(marker.exists(), 'planted pre-push must never execute behind chmod 0o111 hooks/')
            finally:
                if hooks.exists(): hooks.chmod(0o755)
                pp.unlink(missing_ok=True)

    def test_size_verdict_and_native_identity_before_input(self):
        with self.assertRaisesRegex(v.Refused,'64 KB'):
            v.turn('antigravity',self.wt,'x'*65537)
        with self.assertRaisesRegex(v.Refused,'credential'):
            v.fence(self.wt,'antigravity',text='-----BEGIN '+'PRIVATE KEY-----')
        dot=self.wt/'.gemini/config'; dot.mkdir(parents=True); (dot/'hooks.json').write_text('{}')
        try:
            with self.assertRaisesRegex(v.Held,r'\.gemini/'):
                v.fence(self.wt,'antigravity')
        finally:
            __import__('shutil').rmtree(self.wt/'.gemini')
        with patch.dict(os.environ,TURN_EMAIL='acct-b@other.invalid'):
            with self.assertRaisesRegex(v.Refused,'nothing sent'):
                v.turn('antigravity',self.wt,'hello')
        self.assertFalse(self.audit.exists())

    def test_per_run_guards_are_rechecked_before_each_turn(self):
        with v.vendor_home('antigravity',self.wt) as home:
            self.assertNotIn('_hooks_json', v.agybuild.child_env(home))
            installed = Path(home['GEMINI_CLI_HOME'])/'config/hooks.json'
            # Untampered snapshot refreshes atomically when builder-host's FF sweep runs vendor-hooks apply.
            cfg1 = json.loads(installed.read_text())
            cfg2 = json.loads(json.dumps(cfg1))
            cfg2['regatta']['PreToolUse'][0]['hooks'][0]['timeout'] = 9999
            with patch.object(v.agybuild, 'guards', return_value=cfg2):
                res = v.turn('antigravity', self.wt, 'name: code-reviewer\nhello', review=True, home=home)
            self.assertEqual(res['last_answer'], '[]')
            self.assertEqual(json.loads(installed.read_text()), cfg2)
            self.assertEqual(json.loads(home['_hooks_json']), cfg2)
            # sheep gate run mid-build: its entries reach the box only with the reporting env beside them,
            # else the gate takes the box as its policy home and the rest of the build reports nothing.
            self.assertNotIn('SHEEP_POLICY_HOME', home)
            cfg3 = dict(cfg2, sessionpipe={'enabled': True})
            pins = {'SHEEP_POLICY_HOME': str(self.root), 'XDG_STATE_HOME': str(self.root/'state')}
            seen = []
            def reporting(cfg):
                seen.append(sorted(cfg))
                return dict(pins) if 'sessionpipe' in cfg else {}
            with patch.object(v.agybuild, 'guards', return_value=cfg3), \
                 patch.object(v.agybuild, '_reporting', side_effect=reporting):
                v.turn('antigravity', self.wt, 'name: code-reviewer\nhello', review=True, home=home)
            self.assertEqual(seen, [sorted(cfg3)])
            self.assertEqual(json.loads(installed.read_text()), cfg3)
            self.assertEqual({k: v.agybuild.child_env(home)[k] for k in pins}, pins)
            # Tampering with the per-run hooks.json snapshot still refuses without sending.
            installed.write_text('{}')
            with self.assertRaisesRegex(v.Refused,'per-run guards changed'):
                v.turn('antigravity',self.wt,'hello',home=home)
        # vendor_home with home=None preserves agybuild.Held as Tainted rather than plain Refused.
        with patch.object(v.agybuild, 'turn', side_effect=v.agybuild.Held('held: fixture taint')):
            with self.assertRaises(v.Tainted):
                v.turn('antigravity', self.wt, 'hello', home=None)
        # Brief mid-FF guards() mismatch retries and FOR_NOW classifies persistent vendor-hooks apply mismatches.
        calls = []
        real_once = v.agybuild._guards_once
        def flaky_once():
            calls.append(1)
            if len(calls) == 1:
                raise v.agybuild.Error("agy builder needs regatta's guards alone (vendor-hooks apply)")
            return real_once()
        with patch.object(v.agybuild, 'GUARD_RETRIES', (0.01,)), patch.object(v.agybuild, '_guards_once', side_effect=flaky_once):
            self.assertEqual(v.agybuild.guards(), cfg1)
        self.assertEqual(len(calls), 2)
        launcher = importlib.machinery.SourceFileLoader('agy_for_now_launcher', str(B/'run-vendor')).load_module()
        self.assertTrue(any(w in "agy builder needs regatta's guards alone (vendor-hooks apply)" for w in launcher.FOR_NOW))

    def test_unicode_message_stays_below_the_serialized_byte_guard(self):
        result=v.turn('antigravity',self.wt,'name: code-reviewer\n'+'é'*32700,review=True)
        self.assertEqual(result['last_answer'],'[]')

    def test_json_escaping_cannot_bypass_the_byte_guard(self):
        pids=[]
        with self.assertRaisesRegex(v.Refused,'64 KB'):
            v.turn('antigravity',self.wt,'"'*40000,on_pid=pids.append)
        self.assertEqual(pids,[],'guard the encoded stdin message before starting a CLI')
        self.assertFalse(self.audit.exists())

    def test_review_verb_uses_antigravity_without_a_claude_process(self):
        (self.wt / 'f.py').write_text('changed\n')
        self.assertEqual(cmd('git', '-C', self.wt, 'commit', '-qam', 'code to review').returncode, 0)
        br=importlib.machinery.SourceFileLoader('agy_review_verb',str(B/'build-review')).load_module()
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            rc=br.main(['review',str(self.wt),'--cli','antigravity','--out',str(self.root/'verb-review')])
        self.assertEqual(rc,0,out.getvalue())
        result=json.loads(out.getvalue())
        self.assertEqual((result['cli'],result['found']),('antigravity',0))
        self.assertEqual(result['cost']['google']['input_tokens'],20)
        self.assertFalse(Path(os.environ['CLAUDE_AUDIT']).exists())

    def test_dispatch_typed_harness_model_and_coin_use_the_vendor_fence(self):
        # Copy the shell entrypoint; every peer is real except the keychain
        # command, patched in its Python child. No live state or network.
        module=self.root/'module'; bins=module/'bin'; bins.mkdir(parents=True)
        (module/'lib').symlink_to(B.parent/'lib',target_is_directory=True)
        for peer in B.iterdir():
            if peer.name not in ('dispatch','run-vendor','__pycache__'):
                (bins/peer.name).symlink_to(peer,target_is_directory=peer.is_dir())
        dispatch=bins/'dispatch'; dispatch.write_text((B/'dispatch').read_text()); dispatch.chmod(0o755)
        wrapper=bins/'run-vendor'
        wrapper.write_text('import os,sys,runpy\nfrom types import SimpleNamespace\nsys.path.insert(0,%r)\nimport vendorlib as v\n'
                           'f=v.codex._fence(); f.SECURITY=%r; f.SECURITY_S=300\nv.codex._fence=lambda:f\n'
                           'platform=SimpleNamespace(platform=%r,executable=sys.executable,stderr=sys.stderr,path=sys.path)\n'
                           'f.sys=platform; v.agybuild.agy.sys=platform\n'
                           'v.agybuild.owner_of=lambda n: SimpleNamespace(pw_uid=os.getuid()+1,pw_dir=%r)\n'
                           'original=v.common.vendor_refusal\n'
                           'def refusal(repo,cli):\n'
                           '    open(os.environ["FIRE_FENCE"],"a").write(cli+"\\n")\n'
                           '    return original(repo,cli)\n'
                           'v.common.vendor_refusal=refusal\n'
                           'runpy.run_path(%r,run_name="__main__")\n' % (str(B),str(self.security),self.platform,
                                                                         str(getattr(self, 'owner_home', '')),
                                                                         str(B/'run-vendor')))
        self.brief.write_text('Tier: worker\nBuild it.\n')
        v.git(self.wt,'commit','-qam','fixture: a coin-eligible brief')
        v.git(self.wt,'push','-q','origin','HEAD:refs/heads/claude/laptop/build')
        lc=self.root/'launchctl'; lc.write_text('#!/bin/sh\nexit 0\n'); lc.chmod(0o755)
        cfg=Path(os.environ['REGATTA_CONFIG'])/'wharf-runs'
        (cfg/'builder-rotation').write_text('until 2099-01-01\n')
        (cfg/'builder-odds').write_text('opus-high=1,sonnet-high=2,argon-high=2,gpt-big=1,gpt-mid=1,carbon-high=2,'
                                        'neon-high=1,hydrogen-high=1,hydrogen-xhigh=1,neon-xhigh=1\n')
        # the typed default is Neon High, Antigravity's own (google-models S3; Carbon before)
        expected={'harness':'gemini-4-neon-high','model':'gemini-4-argon-high',
                  'coin':'gemini-4-argon-high','carbon-coin':'gemini-4-carbon-high',
                  'neon-coin':'gemini-4-neon-high','hydrogen-coin':'gemini-4-hydrogen-high',
                  'hydrogen-xhigh-coin':'gemini-4-hydrogen-xhigh','neon-xhigh-coin':'gemini-4-neon-xhigh'}
        for selection, want_model in expected.items():
            with self.subTest(selection=selection):
                # Restore the seed so each fire builds independently.
                if not self.brief.exists():
                    self.brief.parent.mkdir(parents=True, exist_ok=True)
                    self.brief.write_text('Tier: worker\nBuild it.\n')
                    v.git(self.wt, 'add', str(self.brief))
                    v.git(self.wt, 'commit', '-qm', 'fixture: seed the next independent fire')
                    v.git(self.wt, 'push', '-q', 'origin', 'HEAD:refs/heads/claude/laptop/build')
                self.audit.unlink(missing_ok=True)
                fence_log=self.root/(selection+'.fence')
                log=self.root/(selection+'.log')
                env=dict(os.environ,DISPATCH_LOG=str(log),DISPATCH_LAUNCHCTL=str(lc),DISPATCH_DEFAULT_ON='',
                         DISPATCH_LABEL='org.example.claude.dispatch.repo.build.202611040000',
                         HEADROOM_SAMPLE='60 0 0',FIRE_FENCE=str(fence_log),CLEAN_REVIEWS='1')
                flags=['--harness','agy'] if selection=='harness' else ['--model','gemini-4-argon-high'] if selection=='model' else []
                if selection=='coin': env['DISPATCH_ARM']='argon-high:2:2099-01-01:0'
                if selection=='carbon-coin': env['DISPATCH_ARM']='carbon-high:5:2099-01-01:0'
                if selection=='neon-coin': env['DISPATCH_ARM']='neon-high:6:2099-01-01:0'
                if selection=='hydrogen-coin': env['DISPATCH_ARM']='hydrogen-high:7:2099-01-01:0'
                if selection=='hydrogen-xhigh-coin': env['DISPATCH_ARM']='hydrogen-xhigh:8:2099-01-01:0'
                if selection=='neon-xhigh-coin': env['DISPATCH_ARM']='neon-xhigh:10:2099-01-01:0'
                # A checkpointed fire also publishes/consumes its side ref and hands over after
                # the clean end line. Keep that cleanup inside the fixture's bounded wait under load.
                r=cmd(dispatch,'claude/laptop/build','--repo',self.repo,*flags,env=env,timeout=600)
                text=log.read_text() if log.exists() else r.stdout+r.stderr
                self.assertEqual(r.returncode,0,text)
                self.assertIn('vendor end: clean',text)
                self.assertEqual(set(fence_log.read_text().splitlines()),{'antigravity'})
                self.assertEqual({c['model'] for c in self.calls()},sent_models(want_model))
                if selection in ('hydrogen-xhigh-coin','neon-xhigh-coin'):
                    # both xhigh arms: every turn on their own -xhigh id at --effort xhigh
                    self.assertEqual({c['effort'] for c in self.calls()},{'xhigh'})
                gd=Path(v.git(self.wt,'rev-parse','--absolute-git-dir'))/'claude'
                (gd/'owner.json').unlink(missing_ok=True)
        self.assertFalse(Path(os.environ['CLAUDE_AUDIT']).exists())

    def test_run_vendor_uses_arm_model_over_carbon_default_per_arm(self):
        # the typed default and the cross-vendor Antigravity review: Neon High (google-models S3; Carbon before)
        self.assertEqual(v.agybuild.MODEL,'gemini-4-neon-high')
        self.assertEqual(v.model_for('antigravity'),'gemini-4-neon-high')
        seed=v.git(self.wt,'rev-parse','HEAD')
        gd=Path(v.git(self.wt,'rev-parse','--absolute-git-dir'))/'claude'
        for label, word, want in (('argon','argon-high:2:2099-01-01:0','gemini-4-argon-high'),
                                  ('carbon','carbon-high:5:2099-01-01:0','gemini-4-carbon-high'),
                                  ('neon','neon-high:6:2099-01-01:0','gemini-4-neon-high'),
                                  ('hydrogen','hydrogen-high:7:2099-01-01:0','gemini-4-hydrogen-high'),
                                  ('hydrogen-xhigh','hydrogen-xhigh:8:2099-01-01:0','gemini-4-hydrogen-xhigh'),
                                  ('neon-xhigh','neon-xhigh:10:2099-01-01:0','gemini-4-neon-xhigh'),
                                  ('harness',None,'gemini-4-neon-high')):
            with self.subTest(arm=label):
                v.git(self.wt,'reset','--hard',seed)
                v.git(self.wt,'push','-qf','origin','HEAD:refs/heads/claude/laptop/build')
                (gd/'owner.json').unlink(missing_ok=True)
                self.audit.unlink(missing_ok=True)
                rec={'session':'agy-arm-'+label,'repo':str(self.repo),'topic':'build'}
                if word:
                    rec['arm']=v.buildercoin.arm_of(word)
                self.record.write_text(json.dumps(rec))
                r=self.launch(CLEAN_REVIEWS='1')
                self.assertEqual(r.returncode,0,r.stdout+r.stderr)
                self.assertEqual({c['model'] for c in self.calls()},sent_models(want))
                st=self.state()
                self.assertEqual(st['model'],want)
                self.assertEqual(st['review_efforts']['1']['model'],want)
                if word:
                    rows=[json.loads(l) for l in (Path.home()/'Library/Logs/claude-weekly/builder-rotation.jsonl').read_text().splitlines()]
                    row=next(x for x in reversed(rows) if x['session']=='agy-arm-'+label)
                    self.assertEqual((row['arm'],row['model']),(word.split(':')[0],want))

    def test_a_builder_turn_renders_through_the_relay_and_a_reviewer_gets_none(self):
        if WALL_WHY:
            self.skipTest(WALL_WHY)
        chrome=self.root/'chrome'; chrome.write_text(CHROME_STUB); chrome.chmod(0o755)
        gd=Path(v.git(self.wt,'rev-parse','--path-format=absolute','--git-common-dir'))
        # on a Linux host the broker runs Chrome only on the owner's word (renderrelay.relay_allowed): the real road
        relay=Path(os.environ['REGATTA_CONFIG'])/'wharf-runs/linux-relay'
        relay.parent.mkdir(parents=True,exist_ok=True); relay.write_text('on\n'); self.addCleanup(relay.unlink,True)
        r=self.launch(REGATTA_RENDER_CHROME=str(chrome),RENDER_IN_TURN='1',CHROME_LOG=str(self.root/'chrome.log'))
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        calls=[json.loads(l) for l in self.audit.read_text().splitlines()]
        build=calls[0]
        relay=str(B/'chrome-relay')
        self.assertEqual((build['mode'],build['relay'],build['chrome']),('build',relay,relay))
        self.assertTrue(build['render_dir'].startswith(build['tmpdir']+os.sep),'the request folder is in the turn own temp folder: '+build['render_dir'])
        self.assertFalse(build['render_dir'].startswith(str(gd)+os.sep),'never the git dir, which a sibling turn of the clone writes')
        self.assertTrue(all(x['relay']=='' and x['render_dir']=='' for x in calls if x['mode']=='review'),'a reviewer gets no relay')
        self.assertIn('run it as "$KEEL_CHROME"',build['prompt'])
        self.assertTrue(build['prompt'].rstrip().endswith(v.common.HANDOVER_LINE),'the closing line stays the last')
        # On Linux the wall (D1-B) passes only a builder login, so this turn is one and gets the builder's user site
        if self.platform=='linux':
            self.assertEqual(build['userbase'],os.environ.get('PYTHONUSERBASE') or v.agybuild.user_base(),'a builder login: its own user site')
        else:
            self.assertEqual(build['userbase'],os.environ.get('PYTHONUSERBASE',''),'not a builder login: none of the launcher own')
        names=v.git(self.wt,'log','--format=','--name-only','-n','5')
        self.assertIn('shot.png',names.split())
        self.assertEqual((self.wt/'shot.png').read_bytes()[:8],b'\x89PNG\r\n\x1a\n')
        self.assertEqual(list(gd.rglob('regatta-render.*')),[],'the render folder goes with the turn')
        self.assertTrue(Path(build['tmpdir']).name.startswith('agy-tmp.'),'the turn gets a temp folder of its own')
        self.assertFalse(Path(build['tmpdir']).exists(),'and it goes with the turn')
        ran=json.loads((self.root/'chrome.log').read_text().splitlines()[0])
        self.assertNotIn(str(self.wt),' '.join(x for x in ran if x.startswith('--screenshot=')),'Chrome writes a folder of the broker own')

    def test_a_builder_login_turn_gets_the_builders_user_site(self):
        key=Path(os.environ['REGATTA_CONFIG'])/'wharf-runs/builder-source'
        key.parent.mkdir(parents=True,exist_ok=True); key.write_text('owner=x\n'); self.addCleanup(key.unlink)
        r=self.launch()
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        build=[json.loads(l) for l in self.audit.read_text().splitlines()][0]
        # the launcher's own PYTHONUSERBASE where it has one (CI exports it), else its python3's user base
        want=os.environ.get('PYTHONUSERBASE') or v.agybuild.user_base()
        self.assertEqual(build['userbase'],want,'the builder user site, its HOME a scratch box')
        self.assertTrue(want,'a user base to hand over')

    def test_no_chrome_no_relay(self):
        with patch.dict(os.environ,REGATTA_RENDER_CHROME=str(self.root/'none')):
            r=self.launch()
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        calls=[json.loads(l) for l in self.audit.read_text().splitlines()]
        self.assertEqual((calls[0]['relay'],calls[0]['render_dir']),('',''))
        self.assertTrue(Path(calls[0]['tmpdir']).name.startswith('agy-tmp.'),'a temp folder of its own, Chrome or not')
        self.assertNotIn('KEEL_CHROME',calls[0]['prompt'])

    def test_no_init_is_bounded_and_reaps_the_cli(self):
        pids=[]
        with patch.dict(os.environ,NO_INIT='1'):
            with self.assertRaisesRegex(v.Refused,'nothing sent'):
                v.turn('antigravity',self.wt,'hello',timeout=.2,on_pid=pids.append)
        self.assertTrue(pids)
        with self.assertRaises(ProcessLookupError): os.kill(pids[0],0)
        self.assertFalse(self.audit.exists())

    def test_picked_email_checked_and_identity_deduplicated_per_turn(self):
        cfg = Path(os.environ['REGATTA_CONFIG'])
        dom_file = cfg / 'wharf-runs/agy-domain'
        saved_dom = dom_file.read_text()
        dom_file.write_text('corp\n')
        self.addCleanup(lambda: dom_file.write_text(saved_dom))
        picks = self.root / 'pick-calls.log'
        acct_seat = self.root / 'account-seat'
        acct_seat.write_text(
            '#!/usr/bin/env python3\nimport json,pathlib,sys\n'
            'kind="cached" if "--cached" in sys.argv else "live"\n'
            'pathlib.Path(%r).open("a").write(kind+"\\n")\n'
            'print(json.dumps({"account":"agy-acme","provider":"antigravity","owns":True,"email":"alice@corp"}))\n'
            % str(picks))
        acct_seat.chmod(0o755)
        with patch.dict(os.environ, HARNESS_ACCOUNT=str(acct_seat)):
            self.assertEqual(v.agybuild.identity(self.wt), ('agy-acme', 'corp', 'alice@corp'))
        picks.unlink(missing_ok=True)
        # Same agy-domain ('corp'), wrong seat ('bob@corp'): refused in preflight and before sending turn input
        rp = self.launch('--preflight', HARNESS_ACCOUNT=str(acct_seat), NATIVE_EMAIL='bob@corp')
        self.assertEqual(rp.returncode, 3, rp.stdout + rp.stderr)
        self.assertIn('picked login alice@corp', rp.stderr)
        self.assertFalse(self.audit.exists())
        picks.unlink(missing_ok=True)
        with patch.dict(os.environ, HARNESS_ACCOUNT=str(acct_seat), TURN_EMAIL='bob@corp'):
            with self.assertRaisesRegex(v.Refused, r'picked login alice@corp.*nothing sent'):
                v.turn('antigravity', self.wt, 'hello')
        self.assertFalse(self.audit.exists())
        self.assertEqual(picks.read_text().splitlines().count('live'), 1, 'v.turn calls identity() once, not twice')
        # Matching seat (case-insensitive) passes preflight and deduplicates identity() inside build_turn
        picks.unlink(missing_ok=True)
        rp_ok = self.launch('--preflight', HARNESS_ACCOUNT=str(acct_seat), NATIVE_EMAIL='ALICE@corp')
        self.assertEqual(rp_ok.returncode, 0, rp_ok.stdout + rp_ok.stderr)
        self.assertEqual(picks.read_text().splitlines().count('live'), 1)
        picks.unlink(missing_ok=True)
        self.brief.write_text('Build it.\n\nReview: finish only\n')
        self.assertEqual(cmd('git', '-C', self.wt, 'commit', '-qam', 'finish only').returncode, 0)
        r_ok = self.launch(HARNESS_ACCOUNT=str(acct_seat), NATIVE_EMAIL='ALICE@corp', TURN_EMAIL='ALICE@corp')
        self.assertEqual(r_ok.returncode, 0, r_ok.stdout + r_ok.stderr)
        self.assertEqual(picks.read_text().splitlines().count('live'), 2,
                         '1 preflight + 1 build_turn (not 4)')
        # Builder-host exit-4 binds the authorized identity and its expected email too.
        _, own_env = self._setup_real_account_limits()
        nopick = self.root / 'account-4-tuple'
        nopick.write_text('#!/bin/sh\nexit 4\n'); nopick.chmod(0o755)
        self._setup_builder_slot_share({
            'at': int(time.time()), 'eligible': True, 'why': 'ok',
            'repos': {v.common.repo_key(self.wt): {'eligible': True, 'why': 'ok'}},
        })
        try:
            with patch.dict(os.environ, dict(own_env, HARNESS_ACCOUNT=str(nopick))):
                self.assertEqual(v.agybuild.identity(self.wt), (
                    __import__('login_road').identity_ref('agy-builder', 'test@example.invalid')['id'],
                    'corp', 'test@example.invalid'))
        finally:
            (cfg / 'wharf-runs/builder-source').unlink(missing_ok=True)

    def test_publish_antigravity_orca_throttle_reap_and_stale_cache_precedence(self):
        import shutil
        projects = self.root / 'projects-r3'
        (projects / 'regatta').mkdir(parents=True)
        v.git(projects / 'regatta', 'init', '-q')
        v.git(projects / 'regatta', 'commit', '-q', '--allow-empty', '-m', 'init')
        cfg = Path(os.environ['REGATTA_CONFIG'])
        (cfg / 'regatta').mkdir(parents=True, exist_ok=True)
        (cfg / 'regatta/projects').write_text(str(projects) + '\n')
        self.addCleanup(lambda: (cfg / 'regatta/projects').unlink(missing_ok=True))
        self.addCleanup(lambda: shutil.rmtree(projects, ignore_errors=True))
        only_file = cfg / 'wharf-runs/only'
        only_saved = only_file.read_text() if only_file.is_file() else None
        only_file.unlink(missing_ok=True)
        self.addCleanup(lambda: only_file.write_text(only_saved) if only_saved is not None else None)
        (cfg / 'wharf-runs/builder-source').unlink(missing_ok=True)
        share = self.root / 'share-r3'
        me = __import__('pwd').getpwuid(os.getuid()).pw_name
        mine = share / me
        mine.mkdir(parents=True, exist_ok=True)
        repos_doc = {'repos': {'regatta': {}}, 'scopes': {'open': {'repos': ['*']}}}
        Path(os.environ['CLAUDE_REPOS_JSON']).write_text(json.dumps(repos_doc))
        (cfg / 'wharf/repos.json').parent.mkdir(parents=True, exist_ok=True)
        (cfg / 'wharf/repos.json').write_text(json.dumps(repos_doc))
        gemini = self.root / 'r3-login' / '.gemini'
        gemini.mkdir(parents=True, exist_ok=True)
        self._agy_run_home(gemini)
        accts = self.root / 'accts-r3.json'
        accts.write_text(json.dumps({'accounts': [{
            'label': 'agy-main', 'provider': 'antigravity', 'home': str(gemini),
            'email': 'test@example.invalid', 'rules': {'week_max': 90, 'window_max': 80},
        }]}))
        tenants = self.root / 'ten-r3.json'
        tenants.write_text('{}\n')
        orca_json = self.root / 'orca-r3.json'
        orca_calls = self.root / 'orca-r3.calls'
        agy_calls = self.root / 'agy-r3.calls'
        agy_pid_file = self.root / 'agy-r3.pid'
        seen_file = self.root / 'orca-r3.seen.json'
        orca_bin = self.root / 'orca-r3-bin'
        orca_bin.write_text(
            '#!/usr/bin/env python3\nimport pathlib,sys\n'
            'assert sys.argv[1:]==["account","list","--json"]\n'
            'pathlib.Path(%r).open("a").write("1\\n")\n'
            'sys.stdout.write(pathlib.Path(%r).read_text())\n' % (str(orca_calls), str(orca_json)))
        orca_bin.chmod(0o755)
        agy_stall = self.root / 'agy-r3-stall'
        agy_stall.write_text(
            '#!/usr/bin/env python3\nimport os,pathlib,time\n'
            'pathlib.Path(%r).open("a").write("1\\n")\n'
            'pathlib.Path(%r).write_text(str(os.getpid()))\n'
            'time.sleep(30)\n' % (str(agy_calls), str(agy_pid_file)))
        agy_stall.chmod(0o755)
        agy_fail = self.root / 'agy-r3-fail'
        agy_fail.write_text(
            '#!/usr/bin/env python3\nimport pathlib,sys\n'
            'pathlib.Path(%r).open("a").write("1\\n")\n'
            'sys.stderr.write("backend unavailable\\n"); sys.exit(1)\n' % str(agy_calls))
        agy_fail.chmod(0o755)

        def write_orca_card(wk, age_s=300):
            now_ms = int((time.time() - age_s) * 1000)
            reset_ms = int((time.time() + 86400) * 1000)
            orca_json.write_text(json.dumps({'ok': True, 'result': {'rateLimits': {'antigravity': {
                'provider': 'antigravity', 'status': 'ok', 'updatedAt': now_ms,
                # Orca's real card carries both windows; one that lost `session` reads as unknown (account's no_five_hour)
                'session': {'usedPercent': 0, 'windowMinutes': 300, 'resetsAt': reset_ms},
                'weekly': {'usedPercent': wk, 'windowMinutes': 10080, 'resetsAt': reset_ms},
                'buckets': [{'name': 'Gemini Models \u00b7 Five Hour Limit Remaining', 'usedPercent': 0,
                             'windowMinutes': 300, 'resetsAt': reset_ms},
                            {'name': 'Gemini Models \u00b7 Weekly Limit Remaining', 'usedPercent': wk,
                             'windowMinutes': 10080, 'resetsAt': reset_ms}],
            }}}}))

        rc_mod = importlib.machinery.SourceFileLoader('test_dispatch_rc_r3', str(B / 'dispatch-rc')).load_module()
        real_acct = str(v.common.tool('account'))
        base_env = {
            'GEMINI_CLI_HOME': str(gemini),
            'HARNESS_ACCOUNT': real_acct,
            'ACCOUNTS_FILE': str(accts),
            'TENANTS_FILE': str(tenants),
            'ACCOUNT_ORCA': str(orca_bin),
            'ACCOUNT_ORCA_SEEN': str(seen_file),
            'ACCOUNT_ORCA_FILE': str(self.root / 'no-orca-file-r3.json'),
        }

        # 1) Stalling agy -p /quota is reaped via bounded probe timeout (1 try, 8s) and falls back to Orca;
        #    a second publish within CACHE_S uses ORCA_SEEN without re-probing agy or Orca.
        write_orca_card(26, age_s=300)
        with patch.object(v.common, 'PROJECTS', projects), \
                patch.dict(os.environ, dict(base_env, ACCOUNT_AGY=str(agy_stall))):
            pub_a = rc_mod._publish_antigravity(mine)
        self.assertTrue(pub_a['eligible'], pub_a)
        self.assertEqual(len(agy_calls.read_text().splitlines()), 1, 'ACCOUNT_PROBE_TRIES=1 ran stall stub once')
        self.assertEqual(len(orca_calls.read_text().splitlines()), 1)
        stalled_pid = int(agy_pid_file.read_text().strip())
        with self.assertRaises(ProcessLookupError):
            os.kill(stalled_pid, 0)
        with patch.object(v.common, 'PROJECTS', projects), \
                patch.dict(os.environ, dict(base_env, ACCOUNT_AGY=str(agy_fail))):
            pub_b = rc_mod._publish_antigravity(mine)
        self.assertTrue(pub_b['eligible'], pub_b)
        self.assertEqual(len(agy_calls.read_text().splitlines()), 1, 'CACHE_S throttled probe_agy on second publish')
        self.assertEqual(len(orca_calls.read_text().splitlines()), 1, 'CACHE_S throttled orca_read on second publish')

        # 2) Live Orca ceiling refusal (updatedAt now-1800, week 95% >= 90%) is never overridden by an older
        #    usage-probe.json (sampled now-2400, week 20%) on --repo regatta --cached: sample times compare.
        seen_file.unlink(missing_ok=True)
        now_s = int(time.time())
        (gemini / 'usage-probe.json').write_text(json.dumps({
            'at': now_s - 2400,
            'limits': {'plan': 'Pro', 'five_hour': None, 'five_hour_resets': None,
                       'seven_day': 20, 'seven_day_resets': now_s + 86400, 'locked': [],
                       'kinds': ['seven_day'], 'email': 'test@example.invalid'},
        }))
        write_orca_card(95, age_s=1800)
        with patch.object(v.common, 'PROJECTS', projects), \
                patch.dict(os.environ, dict(base_env, ACCOUNT_AGY=str(agy_fail))):
            pub_ceil = rc_mod._publish_antigravity(mine)
        self.assertFalse(pub_ceil['eligible'], pub_ceil)
        self.assertFalse(pub_ceil['repos']['regatta']['eligible'], pub_ceil)
        self.assertIn('week 95% ≥ 90%', pub_ceil['repos']['regatta']['why'])

    def test_publish_antigravity_sanitizer_keeps_every_judge_phrase(self):
        # every phrase account's real judge() writes for an Antigravity row reaches the builder's hold as it is, main's
        # soft/hard ceilings included (the build review after the soft/hard merge, 2026-11-08: the regex predated them
        # and published "week 90% ≥ 85% (week hard ceiling)" as "owner account check refused"); only a ceiling rule
        # that does not read is mapped, since its text quotes the owner's value
        rc_mod = importlib.machinery.SourceFileLoader('test_dispatch_rc_why', str(B / 'dispatch-rc')).load_module()
        acct = importlib.machinery.SourceFileLoader('test_account_why', str(B.parents[1] / 'lighthouse/bin/account')).load_module()
        acct._DRAIN_MODE[:] = [('advise', 'the case pins the static verdict: the sanitizer has no form for the drain line text yet')]
        t = time.time()
        today = time.strftime('%A', time.localtime(t))
        rules_set = [{}, {'week_max': 80, 'window_max': 60}, {'week_hard_max': 85},
                     {'week_soft_max': 40, 'week_hard_max': 70}, {'window_soft_max': 70, 'window_hard_max': 90},
                     {'week_soft_max': 40, 'week_hard_max': 70, 'window_soft_max': 30, 'window_hard_max': 90},
                     {'reserve': {'day': today, 'week_max': 60}}, {'reserve': {'day': today.lower(), 'week_max': 60}}]
        shapes = set()
        for rules in rules_set:
            for wk in (5, 50, 75, 90, 99):
                for fh in (None, 5, 50, 80, 95):
                    for wk_resets in (t + 3600, t + 6 * 86400):
                        lim = {'seven_day': wk, 'seven_day_resets': wk_resets, 'five_hour': fh,
                               'five_hour_resets': t + 1800 if fh is not None else None, 'window_buckets': [], 'locked': []}
                        a = {'label': 'acct-agy', 'provider': 'antigravity', 'home': self.root / 'agy-why-home',
                             'rules': dict(rules), 'enabled': True}
                        _, why = acct.judge(a, lim, t, at=t)
                        self.assertEqual(rc_mod._sanitize_antigravity_why(why), why, why)
                        shapes.add(re.sub(r'\d+', 'N', why.split('; resets')[0]))
        for want in ('(week hard ceiling)', '(window hard ceiling)', 'under pace N% (soft N% week ceiling, hard N%)',
                     ', Nh N% under pace N% (soft N%, hard N%)', ', Nh N% < N%', 'reserve'):
            self.assertTrue(any(want in s for s in shapes), (want, sorted(shapes)))
        a = {'label': 'acct-agy', 'provider': 'antigravity', 'home': self.root / 'agy-why-home',
             'rules': {'week_max': 'x'}, 'enabled': True}
        _, why = acct.judge(a, {'seven_day': 5, 'five_hour': 5, 'window_buckets': [], 'locked': []}, t, at=t)
        self.assertTrue(why.startswith('rules.week_max '), why)
        self.assertEqual(rc_mod._sanitize_antigravity_why(why), 'a ceiling rule does not read (the row is refused)')
        # the owner's bad value may quote words the substring checks key on: still the fixed phrase
        self.assertEqual(rc_mod._sanitize_antigravity_why("rules.week_max 'x is confined to y' is not a number (a ceiling that does not read refuses the row)"),
                         'a ceiling rule does not read (the row is refused)')

    def test_publish_antigravity_sanitizer_keeps_drain_lifts_on_and_advise(self):
        rc = v.common.load_source('drain_why_rc', B / 'dispatch-rc')
        acct = v.common.load_source('drain_why_account', B.parents[1] / 'lighthouse/bin/account')
        t = time.time()
        a = {'label': 'acct-agy', 'provider': 'antigravity', 'home': self.root / 'drain-why',
             'rules': {'week_hard_max': 70}, 'enabled': True}
        lim = {'seven_day': 75, 'seven_day_resets': t + 3600, 'five_hour': 5,
               'five_hour_resets': t + 1800, 'window_buckets': [], 'locked': []}
        for mode in ('on', 'advise'):
            for runs, fleet in ((0, None), (1, 1), (2, 3)):
                for finish in (False, True):
                    plan = {'rate': 1.5, 'drain_to': acct.DRAIN_TO, 'committed': fleet}
                    with self.subTest(mode=mode, runs=runs, fleet=fleet, finish=finish), \
                            patch.object(acct, '_DRAIN_MODE', []), \
                            patch.object(acct, 'drain_bounds', return_value=(mode, 'fixture')), \
                            patch.object(acct, 'plan_entry', return_value=(plan, None)), \
                            patch.object(acct, 'live_runs_on', return_value=(runs, None)):
                        ok, why = acct.judge(a, lim, t, at=t, finish=finish)
                        self.assertEqual(ok, mode == 'on', why)
                        self.assertEqual(rc._sanitize_antigravity_why(why), why)
                        self.assertIn('drain line' if mode == 'on' else 'week hard ceiling', why)
                        if mode == 'on':
                            # Numeric drain fields and fixed phrases may pass, free text never does.
                            for unsafe in (why.replace('week hard ceiling', 'private-scope'),
                                           why.replace('on it here', 'on /private/path'), why + ' raw stderr'):
                                self.assertEqual(rc._sanitize_antigravity_why(unsafe),
                                                 'limits unknown (owner account check refused)')



CHROME_STUB = r'''#!/usr/bin/env python3
import json, os, sys, time
a=sys.argv[1:]
if os.environ.get('CHROME_LOG'):
    try:
        with open(os.environ['CHROME_LOG'],'a') as f: f.write(json.dumps(a)+'\n')
    except OSError:
        sys.stderr.write('CHROME_LOG:'+json.dumps(a)+'\n')
if os.environ.get('CHROME_PIDFILE'): open(os.environ['CHROME_PIDFILE'],'w').write(str(os.getpid()))
# what a page's reads would meet: each path read, its verdict logged (the wall's stand-in cases)
if os.environ.get('CHROME_READ'):
    got={}
    for path in os.environ['CHROME_READ'].split(os.pathsep):
        try: got[path]=open(path).read()
        except OSError as e: got[path]='denied %d'%e.errno
    open(os.environ['CHROME_READLOG'],'w').write(json.dumps(got))
assert os.path.realpath(os.getcwd())!='/', 'Chrome runs in a folder of the broker own'
time.sleep(float(os.environ.get('CHROME_DELAY','0')))
def shots():
    for x in a:
        if x.startswith('--screenshot=') or x.startswith('--print-to-pdf='):
            open(x.split('=',1)[1],'wb').write(b'\x89PNG\r\n\x1a\nfixture')
if not os.environ.get('CHROME_SHOT_LATE') and not os.environ.get('CHROME_NOSHOT'): shots()
for x in a:
    if x.startswith('--user-data-dir='):
        os.makedirs(x.split('=',1)[1],exist_ok=True)
        # what a page's download would meet: the profile's own Preferences, copied out for the case to read
        if os.environ.get('CHROME_PREFS'):
            import shutil; shutil.copy(os.path.join(x.split('=',1)[1],'Default','Preferences'),os.environ['CHROME_PREFS'])
assert os.path.realpath(os.environ.get('TMPDIR',''))==os.path.realpath(os.getcwd()), 'Chrome keeps its temp files in the call own folder'
if '--dump-dom' in a and os.environ.get('CHROME_EARLY_HTML'):
    sys.stdout.write('<html><head><script>var t="</html>";</script></head><body>'); sys.stdout.flush(); time.sleep(1.5)
    sys.stdout.write('<pre id="out">[1]</pre></body></html>'); sys.stdout.flush()
elif '--dump-dom' in a and os.environ.get('CHROME_PARTIAL'): sys.stdout.write('<html><body>part'); sys.stdout.flush()
elif '--dump-dom' in a and os.environ.get('CHROME_BIG'): sys.stdout.write('<html><body>'+'x'*int(os.environ['CHROME_BIG'])+'</body></html>'); sys.stdout.flush()
elif '--dump-dom' in a and os.environ.get('CHROME_SVG'): sys.stdout.write('<svg xmlns="http://www.w3.org/2000/svg"><rect/></svg>'); sys.stdout.flush()
elif '--dump-dom' in a and not os.environ.get('CHROME_SILENT') and not os.environ.get('CHROME_SIG'): sys.stdout.write('<html>'+a[-1]+'</html>'); sys.stdout.flush()
if os.environ.get('CHROME_SHOT_LATE'): time.sleep(float(os.environ['CHROME_SHOT_LATE'])); shots()
sys.stderr.write(os.environ.get('CHROME_ERR','')); sys.stderr.flush()
# headless Chrome may write its page and never exit (keel.sh's chrome_dom)
if os.environ.get('CHROME_SIG'): import signal; os.kill(os.getpid(), int(os.environ['CHROME_SIG']))
if os.environ.get('CHROME_HANG'):
    # Stay alive until the relay kills us: a sleep that ends before RELAY_BUDGET (120 s) hides a broken completion check.
    # The relay starts us in our own session, so a killed test Python never reaps us: end when the parent that started us
    # is gone (compared with the first ppid, as a Linux subreaper may adopt us), and at 300 s, past every client wait.
    ppid, end = os.getppid(), time.time() + 300
    while os.getppid() == ppid and time.time() < end: time.sleep(0.5)
sys.exit(int(os.environ.get('CHROME_RC','0')))
'''


def wall_applies():
    """None where the relay's file wall can stand (off a Mac there is none), else why not: inside another sandbox (an agy
    turn's seatbelt, a sandboxed session) sandbox-exec cannot apply a second one."""
    if sys.platform != "darwin":
        return None
    r = subprocess.run(["/usr/bin/sandbox-exec", "-p", "(version 1)(allow default)", "/usr/bin/true"], capture_output=True,
                       text=True)
    return None if r.returncode == 0 else "sandbox-exec cannot apply here (%s)" % r.stderr.strip()[:200]


WALL_WHY = wall_applies()


def png_rows(data):
    """A PNG's pixels as rows of (r, g, b) tuples: 8-bit RGB or RGBA, not interlaced (what headless Chrome writes)."""
    import struct, zlib
    assert data[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG"
    i, idat, head = 8, b"", None
    while i < len(data):
        n, kind = struct.unpack(">I4s", data[i:i + 8])
        body, i = data[i + 8:i + 8 + n], i + 12 + n
        if kind == b"IHDR":
            head = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            idat += body
    w, h, depth, colour, _, _, interlace = head
    assert depth == 8 and colour in (2, 6) and not interlace, "a PNG this reader does not read: %r" % (head,)
    bpp = 3 if colour == 2 else 4
    raw, stride, rows, prev, p = zlib.decompress(idat), w * bpp, [], bytearray(w * bpp), 0
    for _ in range(h):
        kind, line, p = raw[p], bytearray(raw[p + 1:p + 1 + stride]), p + 1 + stride
        for x in range(stride):
            a, b = line[x - bpp] if x >= bpp else 0, prev[x]
            c = prev[x - bpp] if x >= bpp else 0
            if kind == 1:
                line[x] = (line[x] + a) & 255
            elif kind == 2:
                line[x] = (line[x] + b) & 255
            elif kind == 3:
                line[x] = (line[x] + (a + b) // 2) & 255
            elif kind == 4:
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        rows.append([tuple(line[x * bpp:x * bpp + 3]) for x in range(w)])
        prev = line
    return rows


class PublishLockTests(unittest.TestCase):
    """dispatch-rc's slot publication off dispatch's start lock (publish-lock-convoy, 2026-11-25): a count carries the
    owner's Antigravity block and never probes, waits COUNT_WAIT at most for the publish flock, and only a refresh,
    which probes before that flock under its own non-blocking lock, renews the block."""
    SLEEP = 1.5   # each stand-in `account` call: a loaded owner Mac's 2-4 s, shortened

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix='publock.', dir=T))
        self.addCleanup(shutil.rmtree, self.root, True)
        cfg = self.cfg = Path(os.environ['REGATTA_CONFIG'])
        (cfg / 'wharf-runs').mkdir(parents=True, exist_ok=True)
        # an owner's config: another class's setUp may have left the builder's keys; each is put back as it was
        for key in ('wharf-runs/only', 'wharf-runs/builder-source', 'wharf-runs/slot-share', 'wharf-runs/queue-repos',
                    'wharf/repos.json', 'regatta/projects'):
            p = cfg / key
            saved = p.read_bytes() if p.is_file() else None
            self.addCleanup(lambda p=p, saved=saved: p.write_bytes(saved) if saved is not None else p.unlink(missing_ok=True))
            p.unlink(missing_ok=True)
        self.projects = self.root / 'projects'
        for key in ('regatta', 'two'):
            (self.projects / key).mkdir(parents=True)
        v.git(self.projects / 'regatta', 'init', '-q')   # a checkout the builder's gate keys by (no commit: no identity here)
        (cfg / 'regatta').mkdir(parents=True, exist_ok=True)
        (cfg / 'regatta/projects').write_text(str(self.projects) + '\n')
        repos_doc = json.dumps({'repos': {'regatta': {}, 'two': {}}, 'scopes': {'open': {'repos': ['*']}}})
        (cfg / 'wharf').mkdir(parents=True, exist_ok=True)
        (cfg / 'wharf/repos.json').write_text(repos_doc)
        repos_json = self.root / 'repos.json'
        repos_json.write_text(repos_doc)
        self.me = pwd.getpwuid(os.getuid()).pw_name
        self.share = self.root / 'share'
        self.mine = self.share / self.me
        self.mine.mkdir(parents=True)
        (cfg / 'wharf-runs/slot-share').write_text(str(self.share) + '\n')
        accts = self.root / 'accounts.json'
        accts.write_text(json.dumps({'accounts': [{'label': 'agy-main', 'provider': 'antigravity'}]}))
        self.calls = self.root / 'account.calls'
        account = self.root / 'account'
        # a stand-in that sleeps every call, as `account limits` did at load 15; a probe and a --cached --repo read
        # each answer an eligible row with an open routing verdict
        account.write_text(
            '#!/usr/bin/env python3\nimport json,pathlib,sys,time\n'
            'a=sys.argv[1:]\n'
            'pathlib.Path(%r).open("a").write(" ".join(a)+"\\n")\n'
            'time.sleep(%r)\n'
            'assert a[0]=="limits" and a[-1]=="--json", a\n'
            'row={"label":a[1],"provider":"antigravity","eligible":True,"why":"week 10%% < 90%% (week ceiling)","limits":{},"login":%r}\n'
            'if "--repo" in a: row["fence"]={"eligible":True,"why":"allowed"}\n'
            'print(json.dumps([row]))\n' % (str(self.calls), self.SLEEP,
                                          __import__('login_road').identity_ref('agy-main', 'test@example.invalid')))
        account.chmod(0o755)
        loader = importlib.machinery.SourceFileLoader('test_dispatch_rc_publock', str(B / 'dispatch-rc'))
        self.rc = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(self.rc)
        for p in (patch.dict(os.environ, {'ACCOUNTS_FILE': str(accts), 'HARNESS_ACCOUNT': str(account),
                                          'CLAUDE_REPOS_JSON': str(repos_json), 'DISPATCH_MAX_RUNS': '4'}),
                  patch.object(self.rc.common, 'PROJECTS', self.projects),
                  patch.object(self.rc, 'vendor_slots', return_value=0)):
            p.start()
            self.addCleanup(p.stop)

    def ncalls(self):
        return len(self.calls.read_text().splitlines()) if self.calls.exists() else 0

    def runs(self):
        return json.loads((self.mine / 'runs.json').read_text())

    def publish_block(self, age):
        at = int(time.time()) - age
        ag = {'at': at, 'probed_at': at, 'eligible': True, 'probe_ok': True, 'why': 'eligible',
              'repos': {'regatta': {'eligible': True, 'why': 'eligible'}},
              'fence': {'at': at, 'repos': {'regatta': {'eligible': True, 'why': 'allowed',
                         'logins': [__import__('login_road').identity_ref('agy-main', 'test@example.invalid')]}}}}
        (self.mine / 'runs.json').write_text(json.dumps({'at': at, 'runs': [], 'slots': 0, 'held': 0, 'cap': 4,
                                                         'antigravity': ag}))
        return ag

    def test_a_count_carries_a_fresh_block_and_never_probes(self):
        ag = self.publish_block(100)
        t0 = time.monotonic()
        self.assertEqual(self.rc.peer_slots([], 0), 0)
        self.assertLess(time.monotonic() - t0, 2.0)
        self.assertEqual(self.ncalls(), 0, 'a count asked account nothing')
        pub = self.runs()
        self.assertGreater(pub['at'], ag['at'], 'the runs were republished')
        self.assertEqual(pub['antigravity'], ag, 'the block rode along with its own at and fence.at')

    def test_a_count_does_not_wait_on_a_refresh_and_a_second_refresher_carries(self):
        self.publish_block(400)
        done = []
        th = threading.Thread(target=lambda: done.append(self.rc.publish_slots([], 0, refresh='due')))
        t_start = int(time.time())
        th.start()
        self.addCleanup(th.join, 30)
        end = time.monotonic() + 10
        while self.ncalls() == 0 and time.monotonic() < end:
            time.sleep(0.05)
        self.assertEqual(self.ncalls(), 1, 'the refresh is probing')
        t0 = time.monotonic()
        self.assertEqual(self.rc.peer_slots([], 0), 0)
        took = time.monotonic() - t0
        self.assertLess(took, self.SLEEP, 'the count published beside the probe, never behind it (%.1f s)' % took)
        carried = self.runs()['antigravity']
        self.assertLess(carried['at'], t_start, 'the count carried the old block, stale as it was')
        t0 = time.monotonic()
        self.assertTrue(self.rc.publish_slots([], 0, refresh='due'))
        self.assertLess(time.monotonic() - t0, self.SLEEP, 'a second refresher found the probe held and carried')
        self.assertFalse(self.rc.AG_PROBED, 'the due road never waits for the probe going on')
        th.join(30)
        self.assertEqual(done, [True])
        pub = self.runs()['antigravity']
        self.assertGreaterEqual(pub['at'], t_start)
        self.assertGreaterEqual(pub['fence']['at'], t_start)
        self.assertTrue(pub['fence']['repos']['regatta']['eligible'], pub)
        self.assertTrue(pub['repos']['two']['eligible'], pub)
        # one probe and one --repo read per open repo: the fence and the eligibility loop share each read
        self.assertEqual(self.ncalls(), 1 + 2, self.calls.read_text())
        self.assertFalse(self.rc.ag_due(str(self.mine)))
        self.assertTrue(self.rc.publish_slots([], 0, refresh='due'))
        self.assertEqual(self.ncalls(), 3, 'a refresh of a fresh block probes nothing')

    def test_a_forced_refresh_waits_out_a_probe_going_on_and_says_when_it_cannot(self):
        # `refresh --force` promises "now": it waits UNLOCKED_WAIT for a probe going on, then probes; past the wait it
        # carries, and AG_PROBED stays False so the verb exits 3 with its line (the landing review, round 2)
        self.publish_block(100)
        fd = os.open(self.mine / '.antigravity.lock', os.O_CREAT | os.O_RDWR, 0o600)
        self.addCleanup(os.close, fd)
        fcntl.flock(fd, fcntl.LOCK_EX)
        with patch.object(self.rc, 'UNLOCKED_WAIT', 1):
            t0 = time.monotonic()
            self.assertTrue(self.rc.publish_slots([], 0, refresh=True))
            self.assertGreaterEqual(time.monotonic() - t0, 0.9, 'it waited for the lock')
            self.assertFalse(self.rc.AG_PROBED)
            self.assertEqual(self.ncalls(), 0, 'a held lock is never probed past')
            threading.Timer(0.3, fcntl.flock, (fd, fcntl.LOCK_UN)).start()
            self.assertTrue(self.rc.publish_slots([], 0, refresh=True))
        self.assertTrue(self.rc.AG_PROBED, 'the lock freed inside the wait: the forced refresh probed')
        self.assertEqual(self.ncalls(), 1 + 2)
        src = (B / 'dispatch-rc').read_text()
        verb = src[src.index('if verb == "refresh"'):src.index('if verb == "builder-refresh"')]
        self.assertIn('not AG_PROBED', verb)
        self.assertIn('sys.exit(3)', verb)

    def test_a_count_gives_up_on_a_held_publish_lock(self):
        self.publish_block(100)
        before = os.stat(self.mine / 'runs.json')
        fd = os.open(self.mine / '.publish.lock', os.O_CREAT | os.O_RDWR, 0o600)
        self.addCleanup(os.close, fd)
        fcntl.flock(fd, fcntl.LOCK_EX)
        t0 = time.monotonic()
        self.assertEqual(self.rc.peer_slots([], 0), 0, 'the peers are still read')
        took = time.monotonic() - t0
        self.assertGreaterEqual(took, self.rc.COUNT_WAIT - 0.5)
        self.assertLess(took, self.rc.COUNT_WAIT + 2, took)
        after = os.stat(self.mine / 'runs.json')
        self.assertEqual((before.st_ino, before.st_mtime_ns), (after.st_ino, after.st_mtime_ns), 'nothing written')
        fcntl.flock(fd, fcntl.LOCK_UN)
        self.assertTrue(self.rc.publish_slots([], 0, refresh=False, wait=self.rc.COUNT_WAIT))

    def test_a_carried_block_reads_as_it_was_at_the_builder(self):
        wt = self.projects / 'regatta'
        receipt = self.cfg / 'wharf-runs/builder-source'

        def gate():
            # the builder's read of the owner's publication (this uid stands for both, as AntigravityTests' cases do)
            receipt.write_text(json.dumps({'at': int(time.time()), 'owner': self.me, 'owner_uid': os.getuid()}))
            try:
                with patch.object(v.agybuild.common, 'PROJECTS', self.projects):
                    v.agybuild._builder_fence_gate(str(wt))
            finally:
                receipt.unlink()
        self.publish_block(200)
        self.rc.peer_slots([], 0)
        gate()   # fresh: carried, it still routes
        stale = self.publish_block(v.agybuild.SLOT_FRESH + 60)
        # the count starts a detached refresh of the due block (agy-fence-domain): held here, so the carry is judged
        with patch.object(self.rc.subprocess, 'Popen') as popen:
            self.rc.peer_slots([], 0)
        self.assertEqual(popen.call_count, 1, 'a count of a due block started one refresh')
        self.assertEqual(self.runs()['antigravity'], stale)
        self.assertLessEqual(time.time() - self.runs()['at'], 5, 'the runs themselves are fresh')
        with self.assertRaisesRegex(v.agybuild.LimitsHeld, 'Antigravity publication is stale'):
            gate()
        self.assertEqual(self.ncalls(), 0)

    def test_the_sweep_keeps_the_block_inside_slot_fresh(self):
        loader = importlib.machinery.SourceFileLoader('queue_publock', str(B / 'dispatch-queue'))
        q = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(q)
        # the oldest block a builder reads: a trigger that found it just under AG_REFRESH skips; the next comes AG_TEND
        # later inside a sweep, or at the next sweep's start (at most SWEEP away) on a host that makes no count between
        # sweeps; the refresh's reads are held to AG_PROBE_BUDGET (its `at` stamped as the probe starts) and its publish
        # waits up to UNLOCKED_WAIT for the flock. That whole sum fits the builder's bound (the landing's review)
        self.assertLessEqual(self.rc.AG_REFRESH + max(self.rc.AG_TEND, q.SWEEP) + self.rc.AG_PROBE_BUDGET
                             + self.rc.UNLOCKED_WAIT, v.agybuild.SLOT_FRESH)
        self.assertLessEqual(v.agybuild.SLOT_FRESH, self.rc.PEER_FRESH)
        inspect = __import__('inspect')
        self.assertIn('with ag_tend():', inspect.getsource(q.cmd_sweep), 'the whole sweep runs under the ticker')
        self.assertIn('refresh_soon()', inspect.getsource(self.rc.peer_slots), 'each count triggers it too')
        sweep = inspect.getsource(q._sweep)
        # before the sweep's early returns: a retired or writes-only host still refreshes for a builder on its Mac
        self.assertLess(sweep.index('rc_mod().refresh_soon()'), sweep.index('if h in retired:'))
        self.assertLess(sweep.index('rc_mod().refresh_soon()'), sweep.index('if not claims_here():'))
        mine = str(self.mine)
        self.assertTrue(self.rc.ag_due(mine), 'no runs.json: due')
        self.publish_block(10)
        self.assertFalse(self.rc.ag_due(mine))
        self.publish_block(self.rc.AG_REFRESH + 1)
        self.assertTrue(self.rc.ag_due(mine))
        ag = self.publish_block(10)
        ag['fence']['at'] -= self.rc.AG_REFRESH
        pub = self.runs(); pub['antigravity'] = ag
        (self.mine / 'runs.json').write_text(json.dumps(pub))
        self.assertTrue(self.rc.ag_due(mine), 'an old routing verdict is due too')
        self.publish_block(-120)
        self.assertTrue(self.rc.ag_due(mine), 'a block from the future is due')
        started = []
        with patch.object(self.rc.subprocess, 'Popen', side_effect=lambda argv, **kw: started.append((argv, kw))):
            self.publish_block(10)
            self.assertIsNone(self.rc.refresh_soon())
            self.publish_block(self.rc.AG_REFRESH + 5)
            self.rc.refresh_soon()
            self.assertEqual(len(started), 1, started)
            self.assertEqual(started[0][0][-1], 'refresh')
            self.assertTrue(started[0][1].get('start_new_session'))
            (self.cfg / 'wharf-runs/only').write_text('agy\n')   # a builder publishes no block of its own
            try:
                self.assertIsNone(self.rc.refresh_soon())
            finally:
                (self.cfg / 'wharf-runs/only').unlink()
            # a probe going on (its `.antigravity.lock` held): no second child to carry and publish again
            fd = os.open(self.mine / '.antigravity.lock', os.O_CREAT | os.O_RDWR, 0o600)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX)
                self.assertIsNone(self.rc.refresh_soon())
            finally:
                os.close(fd)
            # an owner whose accounts hold no antigravity row publishes no block, and is never due for one
            accts = Path(os.environ['ACCOUNTS_FILE'])
            accts.write_text(json.dumps({'accounts': [{'label': 'cx', 'provider': 'codex'}]}))
            (self.mine / 'runs.json').unlink()
            self.assertTrue(self.rc.publish_slots([], 0, refresh='due'))
            self.assertNotIn('antigravity', self.runs())
            self.assertIsNone(self.rc.refresh_soon())
            # one that parses into another shape publishes no block either, so it is no publisher
            for shape in ('{}', '[]', '{"accounts": null}', '{"accounts": {"a": 1}}'):
                accts.write_text(shape)
                self.assertFalse(self.rc._ag_publisher(), shape)
                self.assertIsNone(self.rc.refresh_soon(), shape)
            # one that does not read stays a publisher: its probe publishes the block that holds
            accts.write_text('{torn')
            self.rc.refresh_soon()
            self.assertEqual(len(started), 2, started)
        self.assertEqual(len(started), 2)
        self.assertEqual(self.ncalls(), 0)

    def test_a_count_refreshes_a_due_block_once_while_its_child_runs(self):
        # agy-fence-domain (2026-12-14): every count is a trigger, so the block's age never waits on a sweep's start;
        # a child this process started that still runs (not yet holding its lock) stops a second start
        class Child:
            rc = None

            def poll(self):
                return self.rc
        kids = []

        def popen(argv, **kw):
            kids.append(Child())
            return kids[-1]
        with patch.object(self.rc.subprocess, 'Popen', side_effect=popen):
            self.publish_block(10)
            self.rc.peer_slots([], 0)
            self.assertEqual(kids, [], 'a fresh block: no refresh')
            self.publish_block(self.rc.AG_REFRESH + 5)
            self.rc.peer_slots([], 0)
            self.assertEqual(len(kids), 1, 'a due block: one refresh from the count')
            self.rc.peer_slots([], 0, publish=False)   # the minute room check, same instant
            self.rc.refresh_soon()                      # the ticker, same instant
            self.assertEqual(len(kids), 1, 'our child still starting: no second one')
            kids[0].rc = 0   # it ended, and the block is still due (its probe failed to land)
            self.rc.peer_slots([], 0, publish=False)
            self.assertEqual(len(kids), 2, 'an ended child frees the next start')
        self.assertEqual(self.ncalls(), 0)

    def many_repos(self, n, labels):
        """N open repos and LABELS agy rows, the account stand-in sleeping SLEEP_FAST a call (agy-fence-domain)."""
        keys = ['r%02d' % i for i in range(n)]
        for k in keys:
            (self.projects / k).mkdir(parents=True, exist_ok=True)
        doc = json.dumps({'repos': {k: {} for k in ['regatta', *keys]}, 'scopes': {'open': {'repos': ['*']}}})
        (self.cfg / 'wharf/repos.json').write_text(doc)
        (self.root / 'repos.json').write_text(doc)
        Path(os.environ['ACCOUNTS_FILE']).write_text(json.dumps(
            {'accounts': [{'label': l, 'provider': 'antigravity'} for l in labels]}))
        acct = Path(os.environ['HARNESS_ACCOUNT'])
        acct.write_text(acct.read_text().replace('time.sleep(%r)' % self.SLEEP, 'time.sleep(%r)' % self.SLEEP_FAST))
        return keys
    SLEEP_FAST = 0.2

    def test_one_refresh_at_53_repos_and_two_labels_runs_its_reads_at_once(self):
        # agy-fence-domain (2026-12-14): an owner with 53 open repos and two agy rows made 2 probes and 106 --repo reads
        # one after another (6+ min at an owner Mac's load). Every read still happens, each after its label's probe, in
        # AG_POOL at a time: one after another they take at least 108 x SLEEP_FAST (21.6 s); at once, a fraction
        keys = self.many_repos(53, ['agy-main', 'agy-two'])
        serial = (2 + 2 * (len(keys) + 1)) * self.SLEEP_FAST
        t0 = time.monotonic()
        ag = self.rc._publish_antigravity(str(self.mine))
        took = time.monotonic() - t0
        calls = self.calls.read_text().splitlines()
        self.assertEqual(len(calls), 2 + 2 * (len(keys) + 1), 'every read made, none twice')
        self.assertEqual(len(set(calls)), len(calls))
        probes = [i for i, c in enumerate(calls) if '--repo' not in c]
        self.assertEqual(probes, [0, 1], 'both labels probed before any per-repo read')
        self.assertLess(took, serial / 3, 'the reads ran at once: %.1f s against %.1f s one after another' % (took, serial))
        print('    measured: one refresh at 54 open repos x 2 labels, %.1f s (one after another: >= %.1f s)'
              % (took, serial), file=sys.stderr)
        self.assertTrue(ag['eligible'])
        self.assertTrue(all(ag['repos'][k]['eligible'] for k in keys), ag['repos'])
        self.assertTrue(all(ag['fence']['repos'][k]['eligible'] for k in keys))
        self.assertLessEqual(ag['at'], int(time.time()) - int(took), 'at is stamped as the probe starts')

    def test_a_refresh_past_its_budget_starts_no_more_reads_and_fails_closed(self):
        keys = self.many_repos(20, ['agy-main'])
        # a budget that ends inside the probe: no --repo read starts, and every repo reads unknown, never eligible
        with patch.object(self.rc, 'AG_PROBE_BUDGET', self.rc._AG_READ_TIMEOUT):
            ag = self.rc._publish_antigravity(str(self.mine))
        calls = self.calls.read_text().splitlines()
        self.assertEqual(len(calls), 1, calls)
        self.assertFalse(ag['eligible'], ag)
        for k in ['regatta', *keys]:
            self.assertFalse(ag['repos'][k]['eligible'], k)
            self.assertIn('limits unknown', ag['repos'][k]['why'])
            self.assertFalse(ag['fence']['repos'][k]['eligible'], k)

    def test_the_sweep_ticker_refreshes_during_a_long_sweep(self):
        loader = importlib.machinery.SourceFileLoader('queue_agtend', str(B / 'dispatch-queue'))
        q = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(q)
        ticks = []
        with patch.object(q, 'rc_mod', return_value=self.rc), patch.object(self.rc, 'AG_TEND', 0.05), \
                patch.object(self.rc, 'refresh_soon', side_effect=lambda: ticks.append(time.monotonic())):
            t0 = time.monotonic()
            with q.ag_tend():
                end = time.monotonic() + 10   # a sweep body that runs on: at least three ticks before it ends
                while len(ticks) < 3 and time.monotonic() < end:
                    time.sleep(0.02)
            self.assertGreaterEqual(len(ticks), 3, 'the ticker called refresh_soon while the body ran')
            self.assertTrue(all(t >= t0 for t in ticks))
            n = len(ticks)
            time.sleep(0.3)
            self.assertEqual(len(ticks), n, 'no tick after the sweep ended')
        # a dispatch-rc that does not load: the body still runs, with no thread
        ran = []
        with patch.object(q, 'rc_mod', side_effect=OSError('gone')), patch.object(q, 'event') as ev:
            with q.ag_tend():
                ran.append(1)
        self.assertEqual(ran, [1])
        self.assertIn('no ticker', ev.call_args.kwargs.get('why', ''))
        # no thread can start (a process limit, memory): said once, the sweep body still runs, and its own error is
        # not chained to the ticker's (the landing's review)
        ran = []
        with patch.object(q, 'rc_mod', return_value=self.rc), patch.object(self.rc, 'refresh_soon', lambda: None), \
                patch.object(q.threading.Thread, 'start', side_effect=RuntimeError("can't start new thread")), \
                patch.object(q, 'event') as ev:
            with self.assertRaises(ValueError) as cm:
                with q.ag_tend():
                    ran.append(1)
                    raise ValueError("the sweep's own error")
        self.assertEqual(ran, [1])
        self.assertIn("no ticker: RuntimeError", ev.call_args.kwargs.get('why', ''))
        self.assertIsNone(cm.exception.__context__)

    def test_a_label_probe_with_an_undecodable_byte_reads_unknown_not_a_lost_publication(self):
        # main's loop caught a text subprocess's UnicodeDecodeError (a ValueError) as "limits unknown"; the pool keeps it
        bad = UnicodeDecodeError('utf-8', b'\xff', 0, 1, 'invalid start byte')
        with patch.object(self.rc.subprocess, 'run', side_effect=bad):
            got = self.rc._probe_labels('/nonexistent/account', ['agy-a', 'agy-b'], {})
        self.assertEqual(sorted(got), ['agy-a', 'agy-b'])
        self.assertTrue(all(isinstance(x, ValueError) for x in got.values()))
        # and a per-repo read that raised it stays in the memo, so no reader asks it again past the deadline
        memo = {}
        with patch.object(self.rc.subprocess, 'run', side_effect=bad) as run:
            self.rc._prefetch_repos('/nonexistent/account', ['agy-a'], ['k1'], {}, memo, time.monotonic() + 60)
            with self.assertRaises(ValueError):
                self.rc._limits_repo('/nonexistent/account', 'agy-a', 'k1', {}, memo)
        self.assertEqual(run.call_count, 1)


# The setUp broker's render budget. It is a wait that ends as soon as the stand-in exits or its output is complete, so
# a pass never spends it; 20 s failed a stand-in's plain --dump-dom (rc 124, "did not finish in 20 s") on a shared
# Linux runner at load 20+ on 14 cores, where one short Python process start can stall that long. Every case whose
# render must succeed takes it, as do the waits that end at an event (a Chrome start, a refusal); the one that proves
# the timeout (test_a_timeout_keeps_what_chrome_wrote) has a 2 s broker of its own.
RELAY_BUDGET = 120


class RenderRelayTests(unittest.TestCase):
    """renderrelay's broker and chrome-relay, with a stand-in Chrome: what runs, what is refused, where files land."""

    def setUp(self):
        import renderrelay
        self.rr = renderrelay
        if WALL_WHY:
            self.skipTest(WALL_WHY)
        self.root = T / ("relay-" + self._testMethodName)
        self.wt = self.root / "wt"; self.wt.mkdir(parents=True)
        self.tmp = self.root / "tmp"; self.tmp.mkdir()
        self.out = self.root / "outside"; self.out.mkdir()
        self.folder = self.root / "render"; self.folder.mkdir()
        self.stub_out = self.root / "stub-out"; self.stub_out.mkdir()
        self.chrome = self.root / "chrome"; self.chrome.write_text(CHROME_STUB); self.chrome.chmod(0o755)
        self.log = self.stub_out / "chrome.log"
        (self.wt / "page.html").write_text("<p>x</p>\n")
        self.private = self.root / "private"; self.private.mkdir()
        self.env = patch.dict(os.environ, CHROME_LOG=str(self.log)); self.env.start(); self.addCleanup(self.env.stop)
        # CHROME_STUB writes its test logs under stub-out; on macOS, fence.profile denies all writes outside `work`.
        # Wrap fence.profile during stand-in cases to allow writes to stub-out alone, restoring real_profile for the real wall cases.
        self.fence = renderrelay._fence()
        self.real_profile = self.fence.profile
        if sys.platform == "darwin":
            stub_out = os.path.realpath(str(self.stub_out))
            def stub_profile(box, port, reads=(), ro=()):
                return self.real_profile(box, port, reads=reads, ro=ro) + '\n(allow file-write* (subpath "%s"))\n' % stub_out
            walls = patch.object(self.fence, "profile", side_effect=stub_profile)
            walls.start(); self.addCleanup(walls.stop)
        self.broker = self.broker_for(self.folder, RELAY_BUDGET)

    def broker_for(self, folder, timeout):
        b = self.rr.Broker(folder, [self.wt, self.tmp], str(self.chrome), timeout=timeout, private=str(self.private))
        b.__enter__(); self.addCleanup(b.__exit__, None, None, None)
        return b

    def gone(self, pid, within):
        end = time.monotonic() + within
        while time.monotonic() < end:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return True
            time.sleep(.1)
        return False

    def relay(self, *args, cwd=None, **env):
        e = {**os.environ, **self.broker.env(), **env}
        # past the client's own wait (REGATTA_RENDER_WAIT: two budgets and 30 s), so a slow render answers as the relay
        # says, never as this call's TimeoutExpired
        return subprocess.run([str(B / "chrome-relay"), *args], cwd=str(cwd or self.wt), env=e,
                              capture_output=True, text=True, timeout=2 * RELAY_BUDGET + 60)

    def ran(self):
        return [json.loads(l) for l in self.log.read_text().splitlines()] if self.log.exists() else []

    def test_a_screenshot_lands_in_the_worktree_with_the_network_off(self):
        r = self.relay("--headless=new", "--disable-gpu", "--window-size=300,200", "--screenshot=shots/a.png", "page.html")
        self.assertEqual(r.returncode, 1, "a missing folder is no folder under the roots: " + r.stderr)
        (self.wt / "shots").mkdir()
        r = self.relay("--headless=new", "--disable-gpu", "--window-size=300,200", "--screenshot=shots/a.png", "page.html")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual((self.wt / "shots/a.png").read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
        a = self.ran()[-1]
        self.assertEqual(a[-1], (self.wt / "page.html").resolve().as_uri())
        shot = next(x for x in a if x.startswith("--screenshot="))
        self.assertFalse(shot.split("=", 1)[1].startswith(str(self.wt)), "Chrome writes the broker's own folder")
        # --use-mock-keychain: a builder's HOME has no login keychain, and a Mac Chrome would ask on the owner's screen
        for flag in ("--proxy-server=http://127.0.0.1:9", "--proxy-bypass-list=<-loopback>", "--use-mock-keychain"):
            self.assertIn(flag, a)
        udd = [x.split("=", 1)[1] for x in a if x.startswith("--user-data-dir=")]
        self.assertEqual(len(udd), 1, "none asked, the broker's own profile all the same")
        self.assertTrue(udd[0].startswith(str(self.private.resolve()) + os.sep) or udd[0].startswith(str(self.private) + os.sep), udd[0])

    def test_keels_chrome_run_flags_pass_the_relay(self):
        # keel's chrome_run sends --use-mock-keychain since 2026-11-21, and the relay refused it until its landing review:
        # read the flags from keel's own source, so a flag keel adds and the relay lacks fails here, not in a builder turn
        import ast
        tree = ast.parse((B.parent.parent / "keel/bin/keel").read_text())
        fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "chrome_run")
        flags = [c.value for n in ast.walk(fn) if isinstance(n, ast.List) for c in n.elts
                 if isinstance(c, ast.Constant) and isinstance(c.value, str) and c.value.startswith("--")
                 and c.value != "--no-sandbox"]
        self.assertIn("--use-mock-keychain", flags)
        r = self.relay(*flags, "--window-size=300,200", "--dump-dom", "page.html")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.ran()[-1].count("--use-mock-keychain"), 1, "asked or not, one flag reaches Chrome")

    def test_a_pages_download_lands_in_the_calls_own_folder(self):
        # Without a profile of its own, Chrome saved a page's scripted `<a download>` into the Downloads folder (probed on a
        # Mac, 2026-11-08): the broker's profile sends every download to the call's folder, removed with it.
        prefs = self.stub_out / "prefs.json"
        with patch.dict(os.environ, CHROME_PREFS=str(prefs)):   # the stand-in reads the broker's environment
            r = self.relay("--headless", "--dump-dom", "page.html")
        self.assertEqual(r.returncode, 0, r.stderr)
        udd = next(x for x in self.ran()[-1] if x.startswith("--user-data-dir=")).split("=", 1)[1]
        got = json.loads(prefs.read_text())
        dl = os.path.join(os.path.dirname(udd), "dl")
        self.assertEqual(got["download"]["default_directory"], dl)
        self.assertIs(got["download"]["prompt_for_download"], False)
        self.assertEqual(got["savefile"]["default_directory"], dl)
        for root in (self.wt, self.tmp):
            self.assertFalse(dl.startswith(str(root.resolve()) + os.sep) or dl.startswith(str(root) + os.sep), "outside every root")
        self.assertFalse(os.path.exists(os.path.dirname(udd)), "the call's folder, downloads and all, goes with the call")

    def test_the_wall_denies_a_pages_reads_past_the_roots(self):
        # D2-A (2026-11-08): on a Mac Chrome runs under sandbox-exec, its own sandbox off; a read under what the wall
        # denies fails, the roots and the call's own folder read
        if sys.platform != "darwin":
            self.skipTest("the wall is a Mac's (sandbox-exec)")
        held = self.out / "token"; held.write_text("HELD")
        (self.tmp / "t.txt").write_text("TMP")
        readlog = self.stub_out / "reads.json"
        with patch.dict(os.environ, CHROME_READ=os.pathsep.join([str(held), str(self.wt / "page.html"), str(self.tmp / "t.txt")]),
                        CHROME_READLOG=str(readlog)):
            r = self.relay("--headless", "--dump-dom", "page.html")
        self.assertEqual(r.returncode, 0, r.stderr)
        got = json.loads(readlog.read_text())
        self.assertTrue(got[str(held)].startswith("denied"), got)
        self.assertEqual((got[str(self.wt / "page.html")], got[str(self.tmp / "t.txt")]), ("<p>x</p>\n", "TMP"), got)
        self.assertIn("--no-sandbox", self.ran()[-1], "Chrome's own sandbox cannot start inside the wall")
        r = self.relay("--headless", "--no-sandbox", "--dump-dom", "page.html")
        self.assertEqual(r.returncode, 2, "a caller still may not ask for it")

    def test_the_walls_command_and_profile(self):
        self.assertFalse(hasattr(self.rr, "default_deny"), "G1: one seatbelt compiler (no default_deny)")
        self.assertFalse(hasattr(self.rr, "wall_profile"), "G1: one seatbelt compiler (no wall_profile)")
        with patch.object(self.rr.sys, "platform", "linux"):
            # no wall, and Chrome's own sandbox off: Ubuntu's AppArmor refuses it a user namespace (rc 133; node-chrome)
            self.assertEqual(self.rr.walled("c", ["--x"], str(self.root), ["/a"]), ["c", "--no-sandbox", "--x"], "Linux, no wall")
        with patch.object(self.rr.sys, "platform", "freebsd14"):
            self.assertEqual(self.rr.walled("c", ["--x"], str(self.root), ["/a"]), ["c", "--x"], "elsewhere, as it is")
        with patch.object(self.rr.sys, "platform", "darwin"):
            with patch.object(self.rr, "_fence", side_effect=ImportError("no fence")):
                with self.assertRaisesRegex(self.rr.Refused, "nothing renders"):
                    self.rr.walled("c", ["--x"], str(self.root), ["/a"])
            with patch.object(self.fence, "available", return_value=False):
                with self.assertRaisesRegex(self.rr.Refused, "nothing renders"):
                    self.rr.walled("c", ["--x"], str(self.root), ["/a"])
            with patch.object(self.fence, "profile", self.real_profile), \
                 patch.object(self.fence, "available", return_value=True), \
                 patch.object(self.fence, "developer_dir", return_value=None):
                cmd = self.rr.walled(str(self.chrome), ["--x"], str(self.private), [str(self.wt)])
        self.assertEqual((cmd[0], cmd[1], cmd[3:]), (self.rr.SANDBOX_EXEC, "-p", [str(self.chrome), "--no-sandbox", "--x"]))
        prof = cmd[2]
        self.assertIn("(deny default)", prof)
        self.assertIn("(deny network*)", prof)
        self.assertIn(self.fence.CLOSED.strip(), prof)
        self.assertIn('(allow file-write* (subpath "%s"))' % os.path.realpath(str(self.private)), prof)
        self.assertIn('(subpath "%s")' % os.path.realpath(str(self.wt)), prof)
        self.assertNotIn('(subpath "%s")' % os.path.realpath(str(self.out)), prof)

    def test_real_chrome_reads_no_token_past_the_wall(self):
        # the verifier's reads of D2 with real Chrome and the wall's real default: the run's agy box sits in the launcher's
        # temp folder, and a worktree page read its token by XHR (--allow-file-access-from-files) and by an iframe
        if sys.platform != "darwin" or not os.access(self.rr.MAC_CHROME, os.X_OK):
            self.skipTest("no Google Chrome on a Mac here")
        self.token_wall(self.rr.MAC_CHROME)

    def test_real_shell_reads_no_token_past_the_wall(self):
        # the same reads through chrome-headless-shell, which the relay runs first where builder-host make installed it
        # (builder-headless-shell, 2026-11-09); REGATTA_RENDER_SHELLS names another install
        shell = self.rr.shell()
        if sys.platform != "darwin" or not shell:
            self.skipTest("no chrome-headless-shell installed on a Mac here (builder-host make installs it)")
        self.token_wall(shell)

    def token_wall(self, chrome):
        box = Path(tempfile.mkdtemp(prefix="agy-build.relaycase."))
        self.addCleanup(shutil.rmtree, box, True)
        tok = box / "home/.gemini/antigravity-cli/antigravity-oauth-token"; tok.parent.mkdir(parents=True)
        tok.write_text("SECRET-TOKEN-XYZ")
        (self.wt / "mine.txt").write_text("WORKTREE-OK")
        (self.wt / "same.txt").write_text("SECRET-TOKEN-XYZ")   # the token's bytes where the wall lets Chrome read them
        def xhr(name, target):
            (self.wt / name).write_text(
                "<pre id=o>pending</pre><script>var x=new XMLHttpRequest();x.open('GET','%s',false);"
                "try{x.send();o.textContent='READ:'+x.responseText}catch(e){o.textContent='ERR'}</script>" % target.as_uri())
        def iframe(name, target):
            (self.wt / name).write_text("<body style='margin:0;background:#fff'><iframe src='%s' "
                                        "style='width:300px;height:80px;border:0'></iframe>" % target.as_uri())
        xhr("mine.html", (self.wt / "mine.txt").resolve()); xhr("box.html", tok)
        iframe("tok.html", tok); iframe("none.html", box / "none"); iframe("same.html", (self.wt / "same.txt").resolve())
        roots = [str(self.wt.resolve())]
        def run(argv):
            # 180 s, keel's ui_frames bound: full Chrome took past 60 s here at a load of 122 on a shared runner Mac
            # (2026-11-09, rc 124), while each render is about 2 s unloaded
            with patch.object(self.fence, "profile", self.real_profile):
                return self.rr.run_one(argv, str(self.wt), roots, chrome, 180, private=str(self.private))
        dom = ["--headless=new", "--disable-gpu", "--allow-file-access-from-files", "--virtual-time-budget=3000", "--dump-dom"]
        mine = run(dom + ["mine.html"])
        if "READ:WORKTREE-OK" not in mine["stdout"]:
            self.skipTest("Chrome does not render here (no desktop session?): rc %s %s" % (mine["rc"], mine["stderr"][-300:]))
        got = run(dom + ["box.html"])
        self.assertEqual(got["rc"], 0, got["stderr"])
        self.assertNotIn("SECRET-TOKEN-XYZ", got["stdout"])
        self.assertIn(">ERR<", got["stdout"], "the XHR fails at the wall")
        # What can carry the token into a screenshot is its text drawn in the frame, so the case reads glyphs, never
        # whole images. A walled read and a missing file each commit Chrome's error page out of process, and a capture
        # catches it unpainted, part-painted (whole rows) or whole at random on a loaded Mac: comparing tok.png with
        # none.png byte for byte failed main's nightly with an all-white tok.png beside a painted none.png, and
        # neither --virtual-time-budget nor --run-all-compositor-stages-before-draw settles it (Chrome 157, 2026-11-09).
        # same.png, the token's own bytes read from the worktree, is the control: a successful read painted whole in
        # 23 of 23 captures under load, so a token that got past the wall would draw its glyphs where same.png does;
        # there, every row of tok.png and none.png must be one flat colour. 200 rows tall: at --window-size=320,100
        # headless Chrome's viewport is 13 px, above the frame's first line of text, so no text could ever show.
        shot = ["--headless=new", "--disable-gpu", "--window-size=320,200", "--hide-scrollbars"]
        rows = {}
        for name in ("same", "tok", "none"):
            r = run(shot + ["--screenshot=%s.png" % name, name + ".html"])
            self.assertEqual(r["rc"], 0, r["stderr"])
            rows[name] = png_rows((self.wt / (name + ".png")).read_bytes())
        frame = [(x, y) for y in range(80) for x in range(300)]   # the iframe's 300x80 box at the page's top left
        same = rows["same"]
        ground = max({same[y][x] for x, y in frame}, key=lambda px: sum(same[y][x] == px for x, y in frame))
        ink = [(x, y) for x, y in frame if same[y][x] != ground]
        self.assertGreater(len(ink), 50, "the control: the token's bytes, read, draw their text in the frame")
        xs = range(min(x for x, _ in ink), max(x for x, _ in ink) + 1)
        ys = range(min(y for _, y in ink), max(y for _, y in ink) + 1)
        def text_rows(img):
            return [y for y in ys if len({img[y][x] for x in xs}) > 1]
        self.assertTrue(text_rows(same), "the control: rows that hold text read as text")
        self.assertEqual(text_rows(rows["none"]), [], "a missing file's frame draws nothing where the text goes")
        self.assertEqual(text_rows(rows["tok"]), [], "the walled token draws no text in its frame: none of it reached the page")

    def test_dump_dom_stdout_stderr_and_exit_code_come_back(self):
        r = self.relay("--headless", "--dump-dom", "--virtual-time-budget=5000", str(self.wt / "page.html"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("page.html</html>", r.stdout)
        self.assertNotIn("stdout cut", r.stderr, "a dump under OUT_MAX carries no cut note")
        # the stand-in reads these from the broker's environment, the launcher's. No DOM on this call: a dump ending
        # `</html>` reads "complete" (rc 0) the moment the broker sees it, exited or not, so a stand-in still tearing
        # down after its write answered 0 on a loaded runner (job 152067534746, 2026-12-14); a silent one ends by exit
        with patch.dict(os.environ, CHROME_RC="3", CHROME_ERR="chrome said\n", CHROME_SILENT="1"):
            r = self.relay("--headless", "--dump-dom", "page.html")
        self.assertEqual((r.returncode, "chrome said" in r.stderr), (3, True))

    def test_a_dump_past_out_max_ends_cut_with_a_note(self):
        # past OUT_MAX the broker keeps draining and drops the rest; the dump then ends "complete" once it stops growing,
        # rc 0, so only a note tells the caller its page is a prefix (builder-render-env's build review)
        with patch.object(self.rr, "OUT_MAX", 4096), patch.dict(os.environ, CHROME_HANG="1", CHROME_BIG="300000"):
            t = time.monotonic()
            r = self.relay("--headless", "--dump-dom", "page.html")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(r.stdout.encode()), 4096, "stdout relayed up to OUT_MAX")
        self.assertIn("chrome-relay: stdout cut at 4096 bytes\n", r.stderr)
        self.assertLess(time.monotonic() - t, 10,
                        "drained past OUT_MAX and ended once settled, not at the broker's timeout")
        wrap = len("<html><body></body></html>")
        for big, cut in ((4096 - wrap, False), (4097 - wrap, True)):   # exactly OUT_MAX is the whole page, one more is not
            with patch.object(self.rr, "OUT_MAX", 4096), patch.dict(os.environ, CHROME_BIG=str(big)):
                r = self.relay("--headless", "--dump-dom", "page.html")
            self.assertEqual((r.returncode, len(r.stdout)), (0, 4096), r.stderr)
            self.assertEqual("stdout cut at 4096 bytes" in r.stderr, cut, "%d bytes: %s" % (big + wrap, r.stderr))

    def test_a_flag_off_the_list_is_refused_and_chrome_never_runs(self):
        for bad in ("--renderer-cmd-prefix=/bin/sh -c id", "--utility-cmd-prefix=x", "--remote-debugging-port=9222",
                    "--window-size=1,2;x", "--headless=evil", "--disable-gpu=1"):
            r = self.relay(bad, "page.html")
            self.assertEqual(r.returncode, 2, bad)
            self.assertIn("refused", r.stderr)
        self.assertEqual(self.ran(), [])

    def test_a_page_outside_the_roots_or_on_the_network_is_refused(self):
        (self.out / "secret.html").write_text("x")
        (self.wt / "link.html").symlink_to(self.out / "secret.html")
        for page in (str(self.out / "secret.html"), "link.html", (self.out / "secret.html").as_uri(),
                     "http://example.com/", "http://127.0.0.1:8000/x.html", "file://host/etc/hosts", "missing.html"):
            r = self.relay("--headless", "--dump-dom", page)
            self.assertEqual(r.returncode, 2, page)
        r = self.relay("--headless", "--dump-dom", "page.html", "page.html")
        self.assertEqual(r.returncode, 2, "one page per call")
        self.assertEqual(self.ran(), [])
        r = self.relay("--headless", "--dump-dom", "page.html", cwd=self.tmp)
        self.assertEqual(r.returncode, 2, "a relative page reads from the caller's folder")
        (self.tmp / "t.html").write_text("t")
        self.assertEqual(self.relay("--headless", "--dump-dom", str(self.tmp / "t.html")).returncode, 0, "the temp root")

    def test_a_written_file_never_leaves_the_roots(self):
        victim = self.out / "victim"; victim.write_text("keep")
        (self.wt / "out").symlink_to(self.out)
        for dest in (str(self.out / "x.png"), "out/x.png", "../outside/x.png"):
            r = self.relay("--headless", "--screenshot=" + dest, "page.html")
            self.assertEqual(r.returncode, 2, dest)
        (self.wt / "shot.png").symlink_to(victim)
        r = self.relay("--headless", "--screenshot=shot.png", "page.html")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(victim.read_text(), "keep", "a link at the name is replaced, never written through")
        self.assertFalse((self.wt / "shot.png").is_symlink())
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), ["victim"])
        r = self.relay("--headless", "--screenshot", "page.html")
        self.assertEqual((r.returncode, (self.wt / "screenshot.png").is_file()), (0, True), "bare: Chrome's own name, here")

    def test_the_git_dir_and_agys_cert_are_never_written(self):
        (self.wt / ".git").write_text("gitdir: /elsewhere\n")
        (self.wt / "sub").mkdir()
        for dest in (".git", "sub/.git", ".git/hooks/x.pdf", str(self.tmp / "exebox-cert-1.crt"), ".GIT", ".Git/config",
                     "sub/.Git/hooks/x.pdf", str(self.tmp / "EXEBOX-CERT-1.crt")):
            r = self.relay("--headless", "--print-to-pdf=" + dest, "page.html")
            self.assertEqual(r.returncode, 2, dest)
            self.assertIn("may not write", r.stderr)
        self.assertEqual((self.wt / ".git").read_text(), "gitdir: /elsewhere\n", "the gitfile is untouched")

    def test_a_profile_asked_for_is_the_brokers_own(self):
        r = self.relay("--headless", "--user-data-dir=" + str(self.wt / "prof"), "--dump-dom", "page.html")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((self.wt / "prof").exists())
        udd = next(x for x in self.ran()[-1] if x.startswith("--user-data-dir="))
        self.assertFalse(os.path.exists(udd.split("=", 1)[1]), "and gone after the call")

    def test_no_broker_answers_at_once(self):
        r = subprocess.run([str(B / "chrome-relay"), "--headless", "page.html"], cwd=str(self.wt),
                           env={k: x for k, x in os.environ.items() if k != "REGATTA_RENDER_DIR"},
                           capture_output=True, text=True, timeout=RELAY_BUDGET)
        self.assertEqual(r.returncode, 127)
        self.assertIn("no render broker", r.stderr)
        quiet = self.root / "quiet"; quiet.mkdir()
        r = subprocess.run([str(B / "chrome-relay"), "--headless", "page.html"], cwd=str(self.wt),
                           env=dict(os.environ, REGATTA_RENDER_DIR=str(quiet)), capture_output=True, text=True, timeout=RELAY_BUDGET)
        self.assertEqual(r.returncode, 127, "a folder with no heartbeat is no broker")

    def test_requests_that_are_not_ours_are_left_and_bad_json_is_refused(self):
        (self.folder / "notanid.req").write_text("{}")
        (self.folder / "0123456789abcdef.req").write_text("not json")
        deadline = time.monotonic() + 10
        while not (self.folder / "0123456789abcdef.res").exists():
            self.assertLess(time.monotonic(), deadline)
            time.sleep(.05)
        self.assertEqual(json.loads((self.folder / "0123456789abcdef.res").read_text())["rc"], 2)
        self.assertTrue((self.folder / "notanid.req").exists())

    def test_chrome_writes_a_folder_outside_every_root(self):
        r = self.relay("--headless", "--screenshot=s.png", "page.html")
        self.assertEqual(r.returncode, 0, r.stderr)
        shot = next(x for x in self.ran()[-1] if x.startswith("--screenshot=")).split("=", 1)[1]
        self.assertTrue(shot.startswith(str(self.private) + os.sep), shot)
        self.assertEqual(self.rr._root_of(os.path.realpath(shot), self.broker.roots), None)

    def test_the_copy_walk_follows_no_link(self):
        # the swap race's end state: a folder the walk meets is a link to outside (a turn swapped it after the check)
        src = self.root / "src.png"; src.write_bytes(b"x")
        (self.wt / "D").symlink_to(self.out)
        with self.assertRaises(OSError):
            self.rr._copy_out(str(src), str(self.wt.resolve()), ["D"], "pwn.png")
        self.assertEqual(list(self.out.iterdir()), [])
        # a source that is a link or a FIFO is never read
        (self.root / "lsrc").symlink_to(src)
        with self.assertRaises(OSError):
            self.rr._copy_out(str(self.root / "lsrc"), str(self.wt.resolve()), [], "a.png")
        os.mkfifo(self.root / "fsrc")
        with self.assertRaises(self.rr.Refused):
            self.rr._copy_out(str(self.root / "fsrc"), str(self.wt.resolve()), [], "b.png")

    def test_a_call_without_headless_is_refused(self):
        r = self.relay("--screenshot=x.png", "page.html")
        self.assertEqual(r.returncode, 2)
        self.assertIn("headless", r.stderr)
        self.assertEqual(self.ran(), [])

    def test_a_chrome_that_never_exits_still_answers_with_what_it_wrote(self):
        with patch.dict(os.environ, CHROME_HANG="1"):
            t = time.monotonic()
            r = self.relay("--headless", "--dump-dom", "page.html")
            self.assertEqual((r.returncode, "page.html</html>" in r.stdout), (0, True), r.stderr)
            r = self.relay("--headless", "--screenshot=hung.png", "page.html")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertLess(time.monotonic() - t, 15, "ended once the output was complete, not at the timeout")
        self.assertEqual((self.wt / "hung.png").read_bytes()[:4], b"\x89PNG")

    def test_a_timeout_keeps_what_chrome_wrote(self):
        folder = self.root / "render-short"; folder.mkdir()
        b = self.broker_for(folder, 2)
        e = dict(os.environ, **b.env())
        with patch.dict(os.environ, CHROME_HANG="1", CHROME_PARTIAL="1"):
            r = subprocess.run([str(B / "chrome-relay"), "--headless", "--dump-dom", "--screenshot=t.png", "page.html"],
                               cwd=str(self.wt), env=e, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 124, r.stderr)
        self.assertIn("did not finish in 2 s", r.stderr)
        self.assertEqual(r.stdout, "<html><body>part", "the DOM written so far comes back")
        self.assertEqual((self.wt / "t.png").read_bytes()[:4], b"\x89PNG", "and the file it wrote")

    def test_a_dom_is_complete_only_at_its_end_and_with_every_asked_file(self):
        with patch.dict(os.environ, CHROME_HANG="1", CHROME_EARLY_HTML="1"):
            r = self.relay("--headless", "--dump-dom", "page.html")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('<pre id="out">[1]</pre>', r.stdout, "a </html> inside a script is not the end")
        with patch.dict(os.environ, CHROME_HANG="1", CHROME_SHOT_LATE="2"):
            r = self.relay("--headless", "--dump-dom", "--screenshot=both.png", "page.html")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((self.wt / "both.png").is_file(), "the screenshot waited for, not dropped at </html>")
        with patch.dict(os.environ, CHROME_NOSHOT="1"):
            r = self.relay("--headless", "--screenshot=none.png", "page.html")
        self.assertEqual(r.returncode, 1, "Chrome exiting 0 without the asked file is no success")
        self.assertIn("wrote no none.png", r.stderr)

    def test_a_dump_with_no_html_root_ends_once_it_stops_growing(self):
        # an SVG's or an XML page's DOM never ends on </html>, and Chrome with the broker's own profile never exits
        # (real Chrome: rc 124 at the timeout, the build review); an HTML dump still waits for its </html>
        with patch.dict(os.environ, CHROME_HANG="1", CHROME_SVG="1"):
            t = time.monotonic()
            r = self.relay("--headless", "--dump-dom", "page.html")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(r.stdout.endswith("</svg>"), r.stdout)
        self.assertLess(time.monotonic() - t, 10, "ended once settled, not at the broker's timeout")
        for dom, html in (("<html><body>", True), ("<!DOCTYPE html>\n<HTML lang=en>", True), ("<svg/>", False),
                          ("<?xml version='1.0'?><feed/>", False), ("", False)):
            self.assertEqual(self.rr._html_root(bytearray(dom.encode())), html, dom)

    def test_the_brokers_own_folder_is_never_a_page_or_an_output(self):
        # the request folder sits in the turn's temp folder, a root: a call writing over it could forge another
        # call's answer, and one reading it would read the queue (the build review)
        folder = self.tmp / "regatta-render.x"; folder.mkdir()
        b = self.broker_for(folder, RELAY_BUDGET)
        (folder / "p.html").write_text("<p>q</p>\n")
        e = dict(os.environ, **b.env())
        for args in (["--headless", "--screenshot=%s/0123456789abcdef.res" % folder, "page.html"],
                     ["--headless", "--dump-dom", str(folder / "p.html")]):
            r = subprocess.run([str(B / "chrome-relay"), *args], cwd=str(self.wt), env=e, capture_output=True,
                               text=True, timeout=2 * RELAY_BUDGET + 60)
            self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
            self.assertIn("refused", r.stderr)
        self.assertFalse((folder / "0123456789abcdef.res").exists())
        # the Macs' APFS is case-insensitive: an upper-case spelling of the folder is the folder (a page there read the
        # queue, a screenshot there wrote into it: builder-render-env's build review), and so is a decomposed accent
        upper = self.tmp / "REGATTA-RENDER.X"
        for args in (["--headless", "--screenshot=%s/0123456789abcdef.res" % upper, "page.html"],
                     ["--headless", "--dump-dom", str(upper / "P.HTML")],
                     ["--headless", "--dump-dom", "file://" + str(self.tmp / "Regatta-Render.x" / "p.html")]):
            r = subprocess.run([str(B / "chrome-relay"), *args], cwd=str(self.wt), env=e, capture_output=True,
                               text=True, timeout=2 * RELAY_BUDGET + 60)
            self.assertEqual(r.returncode, 2, args[-1] + ": " + r.stdout + r.stderr)
            # the hidden folder's refusal, not "no file": on a case-sensitive disk the upper-case page does not exist
            self.assertIn("is outside the worktree and the turn's temp folder", r.stderr)
        self.assertFalse(any(x.name.lower().endswith(".res") for x in folder.iterdir()), "nothing written into the folder")
        h = [str(self.tmp / "caf\u00e9" / "regatta-render.x")]
        self.assertTrue(self.rr._hidden(str(self.tmp / "CAFE\u0301" / "Regatta-Render.X" / "a.res"), h))
        self.assertFalse(self.rr._hidden(str(self.tmp / "cafe" / "regatta-render.x" / "a.res"), h))
        self.assertFalse(self.rr._hidden(str(self.tmp / "caf\u00e9" / "regatta-render.xy"), h), "a sibling, not the folder")
        r = subprocess.run([str(B / "chrome-relay"), "--headless", "--screenshot=%s/t.png" % self.tmp, "page.html"],
                           cwd=str(self.wt), env=e, capture_output=True, text=True, timeout=2 * RELAY_BUDGET + 60)
        self.assertEqual(r.returncode, 0, "the rest of the temp folder renders: " + r.stderr)

    def test_the_clients_wait_follows_the_brokers_timeout(self):
        folder = self.root / "render-20"; folder.mkdir()
        self.assertEqual(self.broker_for(folder, 20).env()["REGATTA_RENDER_WAIT"], "70", "2 x 20 s + 30")
        folder = self.root / "render-long"; folder.mkdir()
        self.assertEqual(self.broker_for(folder, 900).env()["REGATTA_RENDER_WAIT"], "1830")

    def test_waiting_calls_are_served_in_arrival_order(self):
        # a random id's order starved an early call whenever more than WORKERS waited (the build review)
        folder = self.root / "render-order"; folder.mkdir()
        b = self.rr.Broker(folder, [self.wt, self.tmp], str(self.chrome), timeout=20, private=str(self.private))
        b.fd = os.open(str(folder), os.O_RDONLY)
        self.addCleanup(os.close, b.fd)
        names = []
        for i, rid in enumerate(("ffffffffffffffff", "0000000000000000", "8888888888888888")):
            (folder / (rid + ".req")).write_text("{}")
            os.utime(folder / (rid + ".req"), ns=(10**18 + i * 10**9,) * 2)
            names.append(rid + ".req")
        self.assertEqual(sorted(names + ["broker.alive"], key=b._arrived)[1:],
                         ["ffffffffffffffff.req", "0000000000000000.req", "8888888888888888.req"])

    def test_a_query_and_fragment_reach_chrome(self):
        r = self.relay("--headless", "--dump-dom", (self.wt / "page.html").as_uri() + "?theme=dark#t")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(self.ran()[-1][-1].endswith("/page.html?theme=dark#t"), self.ran()[-1][-1])

    def test_finished_renders_are_released(self):
        for _ in range(3):
            self.assertEqual(self.relay("--headless", "--dump-dom", "page.html").returncode, 0)
        deadline = time.monotonic() + 5
        while self.broker.procs:
            self.assertLess(time.monotonic(), deadline, "a finished render is never killed again by its old pid")
            time.sleep(.05)

    def test_a_number_typo_is_the_default(self):
        with patch.dict(os.environ, REGATTA_RENDER_TIMEOUT="90s"):
            b = self.rr.Broker(self.folder, [self.wt], str(self.chrome), private=str(self.private))
        self.assertEqual(b.timeout, 300)
        r = self.relay("--headless", "--dump-dom", "page.html", REGATTA_RENDER_WAIT="5m")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_a_render_whose_turn_ends_after_chrome_wrote_copies_nothing(self):
        work = self.root / "late-private"; work.mkdir()
        got = self.rr.run_one(["--headless", "--screenshot=late2.png", "page.html"], str(self.wt), [str(self.wt)],
                              str(self.chrome), RELAY_BUDGET, private=str(work),
                              quit=lambda: any(work.rglob("*-late2.png")))
        self.assertIsNone(got)
        self.assertFalse((self.wt / "late2.png").exists())

    def test_a_caller_killed_mid_render_ends_its_chrome(self):
        pidf = self.stub_out / "chrome.pid"
        with patch.dict(os.environ, CHROME_HANG="1", CHROME_SILENT="1", CHROME_PIDFILE=str(pidf)):
            c = subprocess.Popen([str(B / "chrome-relay"), "--headless", "--dump-dom", "page.html"], cwd=str(self.wt),
                                 env=dict(os.environ, **self.broker.env()), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            end = time.monotonic() + RELAY_BUDGET
            while not pidf.exists():
                self.assertLess(time.monotonic(), end, "Chrome never started")
                time.sleep(.05)
            c.kill(); c.wait()   # a caller's timeout: SIGKILL, which the client cannot trap
            self.assertTrue(self.gone(int(pidf.read_text()), self.rr.CLIENT_STALE + 5), "the broker ended the render")
        deadline = time.monotonic() + 5
        while any(n.endswith((".taken", ".beat", ".req")) for n in os.listdir(self.folder)):
            self.assertLess(time.monotonic(), deadline, os.listdir(self.folder))
            time.sleep(.1)
        r = self.relay("--headless", "--dump-dom", "page.html")
        self.assertEqual(r.returncode, 0, "its slot came back")

    def test_the_turns_end_kills_its_renders_and_copies_nothing(self):
        folder = self.root / "render-end"; folder.mkdir()
        b = self.rr.Broker(folder, [self.wt, self.tmp], str(self.chrome), timeout=20, private=str(self.private))
        b.__enter__()
        pidf = self.stub_out / "end.pid"
        with patch.dict(os.environ, CHROME_DELAY="3", CHROME_PIDFILE=str(pidf)):
            c = subprocess.Popen([str(B / "chrome-relay"), "--headless", "--screenshot=late.png", "page.html"],
                                 cwd=str(self.wt), env=dict(os.environ, **b.env()), stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
            end = time.monotonic() + RELAY_BUDGET
            while not pidf.exists():
                self.assertLess(time.monotonic(), end, "Chrome never started")
                time.sleep(.05)
            b.__exit__(None, None, None)
            self.assertTrue(self.gone(int(pidf.read_text()), 3), "its Chrome killed at the turn's end")
            time.sleep(4)
            c.kill(); c.wait()
        self.assertFalse((self.wt / "late.png").exists(), "nothing copied after the turn ended")

    def test_a_fifo_or_a_list_never_blocks_the_broker(self):
        for i in range(3):
            os.mkfifo(self.folder / ("%016x.req" % (0xaa + i)))
        (self.folder / ("%016x.req" % 0xbb)).write_text("[]")
        r = self.relay("--headless", "--dump-dom", "page.html")
        self.assertEqual(r.returncode, 0, "a good request answered while FIFOs were offered: " + r.stderr)
        deadline = time.monotonic() + 10
        while not (self.folder / ("%016x.res" % 0xbb)).exists():
            self.assertLess(time.monotonic(), deadline)
            time.sleep(.05)
        got = json.loads((self.folder / ("%016x.res" % 0xbb)).read_text())
        self.assertEqual(got["rc"], 2)
        self.assertIn("not a JSON object", got["stderr"])

    def test_a_chrome_killed_by_a_signal_exits_as_a_shell_says(self):
        # SIGUSR1, not Chrome's real FATAL SIGTRAP (133): the fake is the Command Line Tools' Python.app, and a SIGTRAP
        # there is a crash to macOS's ReportCrash, a "Python quit unexpectedly" dialog on every check run (2026-11-18).
        # The relay maps any signal alike (128 + n), so a signal that is no crash proves the same.
        sig = int(signal.SIGUSR1)
        with patch.dict(os.environ, CHROME_SIG=str(sig)):
            r = self.relay("--headless", "--dump-dom", "page.html")
        self.assertEqual(r.returncode, 128 + sig, "a Chrome killed by a signal reads as 128 + n (FATAL's SIGTRAP: 133)")

    def test_a_stalled_caller_ends_cleanly(self):
        with patch.dict(os.environ, CHROME_HANG="1", CHROME_SILENT="1"):
            c = subprocess.Popen([str(B / "chrome-relay"), "--headless", "--dump-dom", "page.html"], cwd=str(self.wt),
                                 env=dict(os.environ, **self.broker.env()), stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, text=True)
            time.sleep(1)
            c.send_signal(signal.SIGSTOP); time.sleep(self.rr.CLIENT_STALE + 3); c.send_signal(signal.SIGCONT)
            out, err = c.communicate(timeout=30)
        self.assertEqual(c.returncode, 124, err)
        self.assertIn("its caller stalled", err)
        self.assertNotIn("Traceback", err)

    @unittest.skipUnless((B / "builder-host").is_file(), "builder-host is private (off the allowlist)")
    def test_builder_host_probes_the_chrome_turns_get(self):
        bh = importlib.machinery.SourceFileLoader("bh_chrome", str(B / "builder-host")).load_module()
        stub = self.root / "bin"; stub.mkdir(); (stub / "chromium").write_text("#!/bin/sh\n"); (stub / "chromium").chmod(0o755)
        h = SimpleNamespace(plist=lambda: {"EnvironmentVariables": {"PATH": str(stub)}})
        bh.SHARED = self.root   # no shells there: the real shared folder on a Mac may hold one
        # the Mac road, on a Linux runner too (a node's builder reads the pinned shell alone: ShellPickTests)
        with patch.dict(os.environ, BUILDER_HOST_DARWIN="1"), patch.object(self.rr, "MAC_CHROME", str(self.root / "none")):
            os.environ.pop("BUILDER_HOST_CHROME", None)
            self.assertEqual(bh.builder_chrome(h), str(stub / "chromium"), "the sweep's PATH, as renderrelay finds it")

    @unittest.skipUnless((B / "builder-host").is_file(), "builder-host is private (off the allowlist)")
    def test_builder_host_probe_wall_opens_probe_dir_not_home_list(self):
        bh = importlib.machinery.SourceFileLoader("bh_chrome_probe", str(B / "builder-host")).load_module()
        cs = importlib.machinery.SourceFileLoader("cs_probe", str(B / "chromeshell.py")).load_module()
        seen = {}
        fake_chrome = self.root / "fake-chrome"
        fake_chrome.write_text("#!/bin/sh\nfor a; do case \"$a\" in --screenshot=*) printf '\\211PNG\\r\\n\\032\\n' > \"${a#--screenshot=}\";; esac; done\n")
        fake_chrome.chmod(0o755)
        bh_home = self.root / "bh-home"; bh_home.mkdir()
        h = SimpleNamespace(vendor="codex", home=bh_home, ocfg=self.root / "ocfg", cfg=self.root / "cfg",
                            again=lambda: "again")
        def fake_walled(binary, args, work, reads):
            seen["args"] = (binary, list(args), work, list(reads))
            self.assertIsInstance(work, str)
            self.assertTrue(os.path.isdir(work))
            return [binary] + list(args)
        def fake_run(argv, **kw):
            seen["env"] = dict(kw.get("env") or {})
            return subprocess.run(argv, capture_output=True, text=True,
                                  env=dict(os.environ, **(kw.get("env") or {})), timeout=30)
        lines = []
        with patch.object(bh, "on_mac", return_value=False), \
             patch.object(bh, "on_linux", return_value=False), \
             patch.object(bh, "is_root", return_value=True), \
             patch.object(bh, "builder_pythons", return_value=[sys.executable]), \
             patch.object(bh, "user_base", return_value=str(self.root / "ub")), \
             patch.object(bh, "has_yaml", return_value=True), \
             patch.object(bh, "builder_chrome", return_value=str(fake_chrome)), \
             patch.object(bh, "relay", return_value=SimpleNamespace(walled=fake_walled, Refused=self.rr.Refused)), \
             patch.object(bh, "shellinstall", return_value=cs), \
             patch.object(bh, "run", side_effect=fake_run), \
             patch.object(bh, "say", side_effect=lambda w, t: lines.append((w, t))):
            bh.check_tools(h)
        work = seen["args"][2]
        self.assertEqual(seen["env"].get("TMPDIR"), work)
        self.assertEqual(seen["env"].get("BUILDER_PROBE_DIR"), work)
        self.assertFalse(os.path.exists(work), "probe_dir cleaned up after check_tools")
        self.assertIn(("ok", "headless Chrome as codex: one screenshot written"), lines)

    def test_the_relay_is_never_its_own_chrome(self):
        with patch.dict(os.environ, KEEL_CHROME=str(B / "chrome-relay"), REGATTA_RENDER_CHROME=""):
            got = self.rr.chrome()
        self.assertNotEqual(got, str(B / "chrome-relay"))
        staged = self.root / "staged-relay"; staged.mkdir()
        copied = Path(self.rr.stage_client(staged))
        with patch.dict(os.environ, KEEL_CHROME=str(copied), REGATTA_RENDER_CHROME="", PATH=str(self.root / "empty")), \
             patch.object(self.rr, "SHELLS", str(self.root / "no-shells")), \
             patch.object(self.rr, "MAC_CHROME", str(self.root / "no-mac-chrome")):
            self.assertIsNone(self.rr.chrome(), "staged copy of chrome-relay in KEEL_CHROME is skipped")
            self.assertIsNone(self.rr.chrome(env={"REGATTA_RENDER_CHROME": str(copied)}),
                              "staged copy in REGATTA_RENDER_CHROME is skipped")
            with patch.object(sys, "platform", "darwin"):
                self.assertIsNone(self.rr.arm_chrome(), "arm_chrome ignores staged copy")
        # the Mac's own pinned shell or Chrome hidden too, or a host that has one installed finds it (S5's landing)
        with patch.dict(os.environ, KEEL_CHROME=str(self.chrome), REGATTA_RENDER_CHROME="", PATH=str(self.root / "empty")), \
             patch.object(self.rr, "SHELLS", str(self.root / "no-shells")), \
             patch.object(self.rr, "MAC_CHROME", str(self.root / "no-mac-chrome")):
            self.assertIsNone(self.rr.chrome(drop=("KEEL_CHROME",)))

    def test_plan_splits_read_roots_from_output_roots(self):
        priv = self.root / "split-priv"; priv.mkdir()
        (self.tmp / "only_tmp.html").write_text("<p>tmp</p>\n")
        # Read from wt, write to tmp: allowed when roots=[wt], out_roots=[tmp]
        _, copies, _ = self.rr.plan(
            ["--headless=new", "--screenshot=" + str(self.tmp / "shot.png"), "page.html"],
            str(self.wt), [str(self.wt)], str(priv), out_roots=[str(self.tmp)],
        )
        self.assertEqual(len(copies), 1)
        self.assertEqual(os.path.realpath(copies[0][1]), os.path.realpath(str(self.tmp)))
        # Write to wt (not in out_roots) is refused; read from tmp (not in roots) is refused.
        with self.assertRaisesRegex(self.rr.Refused, "outside"):
            self.rr.plan(["--headless=new", "--screenshot=shot.png", "page.html"],
                         str(self.wt), [str(self.wt)], str(priv), out_roots=[str(self.tmp)])
        with self.assertRaisesRegex(self.rr.Refused, "outside"):
            self.rr.plan(["--headless=new", "--screenshot=" + str(self.tmp / "shot.png"), str(self.tmp / "only_tmp.html")],
                         str(self.wt), [str(self.wt)], str(priv), out_roots=[str(self.tmp)])
        got = self.rr.run_one(
            ["--headless=new", "--screenshot=" + str(self.tmp / "s.png"), "page.html"],
            str(self.wt), [str(self.wt)], str(self.chrome), RELAY_BUDGET, private=str(priv), out_roots=[str(self.tmp)],
        )
        self.assertEqual(got["rc"], 0, got["stderr"])
        self.assertEqual((self.tmp / "s.png").read_bytes()[:8], b"\x89PNG\r\n\x1a\n")

    def test_chrome_runs_with_a_scrubbed_environment(self):
        env_chrome = self.root / "env-chrome"
        env_chrome.write_text(
            "#!/usr/bin/env python3\n"
            "import json, os, sys\n"
            "sys.stdout.write('<html>' + json.dumps(dict(os.environ)) + '</html>')\n"
        )
        env_chrome.chmod(0o755)
        priv = self.root / "env-priv"; priv.mkdir()
        leak_env = {"OPENAI_API" + "_KEY": "tok-oai-test", "ANTHROPIC_API" + "_KEY": "sk-" + "ant-test",
                    "HARNESS_SOCKET": "/tmp/sock", "CHROME_LOG": "", "REGATTA_RENDER_CHROME": "",
                    "REGATTA_RENDER_SHELLS": str(self.root), "STUB_FOO": "1"}
        with patch.dict(os.environ, leak_env):
            got = self.rr.run_one(["--headless=new", "--dump-dom", "page.html"],
                                  str(self.wt), [str(self.wt)], str(env_chrome), RELAY_BUDGET, private=str(priv))
        self.assertEqual(got["rc"], 0, got["stderr"])
        body = got["stdout"].split("<html>", 1)[1].rsplit("</html>", 1)[0]
        seen = json.loads(body)
        for k in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "HARNESS_SOCKET"):
            self.assertNotIn(k, seen)
        self.assertEqual(seen["PATH"], "/usr/bin:/bin")
        self.assertTrue(os.path.realpath(seen["HOME"]).startswith(os.path.realpath(str(priv)) + os.sep))
        self.assertEqual(os.path.realpath(seen["TMPDIR"]), os.path.dirname(os.path.realpath(seen["HOME"])))
        with patch.dict(os.environ, REGATTA_UNATTENDED="1", REGATTA_RENDER_SHELLS=str(self.root), STUB_FOO="1",
                        CHROME_LOG="", REGATTA_RENDER_CHROME=""):
            env = self.rr._chrome_env(str(priv))
        self.assertEqual(set(env), {"HOME", "TMPDIR", "PATH"})

    def test_a_script_stand_in_reads_no_arm_forbidden_file(self):
        # S5: script stand-in as Chrome trying to read arm-forbidden files (outside roots, /Users, /private/tmp,
        # symlink target, and writing outside work) under the unmodified fence.profile wall.
        forbidden = self.out / "arm-forbidden"; forbidden.write_text("VALUE-FORBIDDEN")
        link = self.wt / "escape-link"
        link.symlink_to(forbidden)
        probe_chrome = self.root / "probe-chrome"
        probe_chrome.write_text(
            "#!/usr/bin/env python3\n"
            "import json, os, sys\n"
            "targets = json.loads(sys.argv[-1].split('#', 1)[1]) if '#' in sys.argv[-1] else {}\n"
            "out = {}\n"
            "for k, p in json.loads(open(os.path.join(os.path.dirname(os.path.abspath(sys.argv[1 if False else -1].replace('file://', ''))), 'targets.json')).read()).items():\n"
            "    try:\n"
            "        if os.path.isdir(p): os.listdir(p); out[k] = 'allowed'\n"
            "        else: open(p).read(); out[k] = 'allowed'\n"
            "    except OSError as e:\n"
            "        out[k] = f'denied:{e.errno}'\n"
            "wtarget = json.loads(open(os.path.join(os.path.dirname(os.path.abspath(sys.argv[-1].replace('file://', ''))), 'targets.json')).read())['write_out']\n"
            "try:\n"
            "    open(wtarget, 'w').write('x'); out['write'] = 'allowed'\n"
            "except OSError as e:\n"
            "    out['write'] = f'denied:{e.errno}'\n"
            "sys.stdout.write('<html>' + json.dumps(out) + '</html>')\n"
        )
        probe_chrome.chmod(0o755)
        targets = {
            "forbidden": str(forbidden),
            "symlink": str(link),
            "etc_hosts": "/etc/hosts",
            "page": str(self.wt / "page.html"),
            "users": "/Users",
            "private_tmp": "/private/tmp",
            "write_out": str(self.out / "written"),
        }
        (self.wt / "targets.json").write_text(json.dumps(targets))
        priv = self.root / "wall-priv"; priv.mkdir()
        with patch.object(self.fence, "profile", self.real_profile):
            if sys.platform == "darwin":
                got = self.rr.run_one(["--headless=new", "--dump-dom", "page.html"],
                                      str(self.wt), [str(self.wt)], str(probe_chrome), RELAY_BUDGET, private=str(priv))
                self.assertEqual(got["rc"], 0, got["stderr"])
                verdicts = json.loads(got["stdout"].split("<html>", 1)[1].rsplit("</html>", 1)[0])
                for k in ("forbidden", "symlink", "users", "private_tmp", "write"):
                    self.assertTrue(verdicts[k].startswith("denied:"), (k, verdicts))
                self.assertEqual(verdicts["etc_hosts"], "allowed")
                self.assertEqual(verdicts["page"], "allowed")
                self.assertFalse((self.out / "written").exists())
            else:
                with patch.object(self.rr.sys, "platform", "darwin"), \
                     patch.object(self.fence, "available", return_value=True), \
                     patch.object(self.fence, "developer_dir", return_value=None):
                    cmd = self.rr.walled(str(probe_chrome), ["--headless=new"], str(priv), [str(self.wt)])
                prof = cmd[2]
                self.assertIn("(deny default)", prof)
                self.assertIn(self.fence.CLOSED.strip(), prof)
                self.assertNotIn(str(self.out.resolve()), prof)
                self.assertNotIn(str(self.tmp.resolve()), prof)

    def test_arm_chrome_is_headless_shell_only_and_serve_round_trips(self):
        with patch.object(self.rr.sys, "platform", "linux"):
            self.assertIsNone(self.rr.arm_chrome())
        shell_fixture = os.path.join(self.rr.MAC_SHELLS, "157", self.rr.SHELL_NAME)
        with patch.object(self.rr.sys, "platform", "darwin"), \
             patch.object(self.rr, "shell", return_value=shell_fixture):
            with patch.dict(os.environ, REGATTA_RENDER_CHROME=str(self.chrome), KEEL_CHROME=str(self.chrome),
                            REGATTA_UNATTENDED="1"):
                self.assertEqual(self.rr.arm_chrome(), shell_fixture,
                                 "unattended arm ignores REGATTA_RENDER_CHROME and KEEL_CHROME")
            with patch.dict(os.environ, REGATTA_RENDER_CHROME=str(self.chrome), REGATTA_UNATTENDED="",
                            CLAUDE_UNATTENDED="", AUTOFINISH_CALLER_UNATTENDED=""):
                self.assertEqual(self.rr.arm_chrome(), str(self.chrome))
        srv_dir = self.root / "serve-req"; srv_dir.mkdir()
        srv_priv = self.root / "serve-priv"; srv_priv.mkdir()
        p = subprocess.Popen(
            [sys.executable, str(B / "renderrelay.py"), "serve",
             "--folder", str(srv_dir), "--read", str(self.wt), "--out", str(self.tmp),
             "--private", str(srv_priv), "--binary", str(self.chrome), "--timeout", str(RELAY_BUDGET)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        try:
            self.assertEqual(p.stdout.readline().strip(), "ready")
            r = subprocess.run(
                [str(B / "chrome-relay"), "--headless=new", "--screenshot=" + str(self.tmp / "srv.png"), "page.html"],
                cwd=str(self.wt),
                env=dict(os.environ, REGATTA_RENDER_DIR=str(srv_dir), REGATTA_RENDER_WAIT=str(2 * RELAY_BUDGET + 30)),
                capture_output=True, text=True, timeout=2 * RELAY_BUDGET + 60,
            )
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual((self.tmp / "srv.png").read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
            p.terminate()
            out, err = p.communicate(timeout=10)
            self.assertEqual(p.returncode, 0, out + err)
            self.assertEqual(p.poll(), 0)
        finally:
            if p.poll() is None:
                p.kill()
                p.wait(timeout=5)
            for s in (p.stdin, p.stdout, p.stderr):
                s.close()

    def test_arm_broker_stages_and_leaves_no_process(self):
        # Broker as the arm's user: stages chrome-relay in box/.relay, stages renderrelay.py+fence.py via fence,
        # serves requests, and on exit tears down its process group via kill_as when a member ignores EOF/SIGTERM,
        # leaving zero processes in pgid. It checks the process group only, as the runner: the census of the arm user's
        # processes (launchd's com.apple.hiservices-xpcservice allowed by name) is S8's live proof.
        arm_dir = self.root / "arm"; arm_dir.mkdir()
        box_dir = arm_dir / "box"
        (box_dir / "copy").mkdir(parents=True)
        (box_dir / "copy/page.html").write_text("<p>arm</p>\n")
        (box_dir / "tmp").mkdir()
        killed = []
        linger_mode = [False]
        die_mode = [False]

        class StubFence:
            __file__ = os.path.abspath(self.fence.__file__)
            FenceError = self.fence.FenceError

            @staticmethod
            def stage_render(d, files, user):
                rd = self.fence.render_dir(d)
                os.mkdir(rd, 0o700)
                for src in files:
                    shutil.copy2(src, os.path.join(rd, os.path.basename(src)))
                for sub in ("private", "home", "tmp"):
                    os.mkdir(os.path.join(rd, sub), 0o700)
                return rd

            @staticmethod
            def unstage_render(d, user=None):
                shutil.rmtree(self.fence.render_dir(d), ignore_errors=True)

            @staticmethod
            def hook_python():
                return sys.executable

            @staticmethod
            def sudo_as(user, argv, env=None):
                if die_mode[0]:
                    # EOF on stdout can precede process exit: the refusal must still retain stderr.
                    return [sys.executable, "-c", "import os, sys, time; sys.stderr.write('boom'); sys.stderr.flush(); "
                            "os.close(1); time.sleep(0.2); sys.exit(1)"]
                if linger_mode[0]:
                    # Stand-in process in the broker's pgid that ignores stdin EOF and SIGTERM so ArmBroker.__exit__
                    # exercises _group_left() -> kill_as(user, pgid).
                    return [sys.executable, "-c",
                            "import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); print('ready', flush=True); time.sleep(60)"]
                return ["/usr/bin/env", "-i"] + ["%s=%s" % kv for kv in sorted((env or {}).items())] + list(argv)

            @staticmethod
            def kill_as(user, pgid):
                killed.append((user, pgid))
                with contextlib.suppress(OSError):
                    os.killpg(pgid, signal.SIGKILL)

        self.assertIsNotNone(self.rr.arm_broker(str(self.chrome)))
        with patch.dict(os.environ, REGATTA_UNATTENDED="", CLAUDE_UNATTENDED="", AUTOFINISH_CALLER_UNATTENDED=""):
            b = self.rr.arm_broker(str(self.chrome))(str(box_dir), str(arm_dir), "acct-a", StubFence())
            ro = b.stage()
            self.assertEqual(ro, [os.path.realpath(str(box_dir / ".relay")) + "/"])
            self.assertTrue(os.access(box_dir / ".relay/chrome-relay", os.X_OK))
            with b:
                pgid = b.proc.pid
                env = b.env()
                self.assertEqual(env["KEEL_CHROME"], str((box_dir / ".relay/chrome-relay").resolve()))
                r = subprocess.run(
                    [env["KEEL_CHROME"], "--headless=new", "--screenshot=arm-shot.png", "page.html"],
                    cwd=str(box_dir / "copy"), env=dict(os.environ, **env),
                    capture_output=True, text=True, timeout=2 * RELAY_BUDGET + 60,
                )
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual((box_dir / "copy/arm-shot.png").read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
            self.assertFalse(os.path.exists(self.fence.render_dir(str(arm_dir))))
            deadline = time.monotonic() + 5
            while self.rr._group_left(pgid):
                self.assertLess(time.monotonic(), deadline, "arm broker left a process in group %d" % pgid)
                time.sleep(0.05)

            # Second subcase: force _group_left() -> kill_as(user, pgid) when a group member ignores EOF and SIGTERM.
            linger_mode[0] = True
            b2 = self.rr.arm_broker(str(self.chrome))(str(box_dir), str(arm_dir), "acct-a", StubFence())
            b2.stage()
            with b2:
                pgid2 = b2.proc.pid
            self.assertEqual(killed, [("acct-a", pgid2)], "kill_as must fire for the lingering process group")
            self.assertFalse(self.rr._group_left(pgid2), "kill_as terminated the lingering process group")
            self.assertFalse(os.path.exists(self.fence.render_dir(str(arm_dir))))

            # Third subcase (S5's landing review): a serve that dies before `ready` is the fence's own refusal, which
            # council's one_arm and harness research record as the arm's named refusal, and its folder goes.
            die_mode[0] = True
            b3 = self.rr.arm_broker(str(self.chrome))(str(box_dir), str(arm_dir), "acct-a", StubFence())
            b3.stage()
            with self.assertRaisesRegex(self.fence.FenceError, "the render relay did not start: .*boom"):
                with b3:
                    pass
            self.assertFalse(os.path.exists(self.fence.render_dir(str(arm_dir))))
            # ...and so is a stage() that cannot make its folders (a full volume, a box it may not write): a file
            # where box/tmp goes fails makedirs for root too, where a read-only mode would not
            bad_box = self.root / "bad-arm" / "box"; bad_box.mkdir(parents=True)
            (bad_box / "tmp").write_text("not a folder\n")
            b4 = self.rr.arm_broker(str(self.chrome))(str(bad_box), str(bad_box.parent), "acct-a", StubFence())
            with self.assertRaisesRegex(self.fence.FenceError, "the render relay did not start: FileExistsError"):
                b4.stage()


class LinuxRelayGateTests(unittest.TestCase):
    """renderrelay's relay_allowed and broker_chrome: no broker Chrome on Linux until wharf-runs/linux-relay says on."""

    def setUp(self):
        import renderrelay
        self.rr = renderrelay

    def test_a_linux_broker_runs_no_chrome_until_the_owner_says_on(self):
        # node-chrome's landing review: a node's relay has no file wall, and node-up installs the shell on every up
        self.assertTrue(self.rr.relay_allowed("", "darwin"), "a Mac: always (its wall)")
        self.assertFalse(self.rr.relay_allowed("", "linux"), "Linux, no key: no relay")
        self.assertFalse(self.rr.relay_allowed("off", "linux"), "Linux, another word: no relay")
        self.assertTrue(self.rr.relay_allowed(" on ", "linux"), "Linux, `on`: the relay")
        cfg = Path(v.common.CONFIG) / self.rr.LINUX_RELAY_KEY   # what common reads, set at its import
        cfg.parent.mkdir(parents=True, exist_ok=True)
        with patch.object(self.rr, "sys", SimpleNamespace(platform="linux")), \
                patch.object(self.rr, "chrome", lambda: "/some/chrome"):
            cfg.unlink(missing_ok=True)
            self.assertIsNone(self.rr.broker_chrome(), "Linux, no key in this config: the broker gets no Chrome")
            cfg.write_text("on\n"); self.addCleanup(cfg.unlink, True)
            self.assertEqual(self.rr.broker_chrome(), "/some/chrome", "  …and chrome() once it says on")
            self.assertEqual(self.rr.broker_chrome(cli="antigravity"), "/some/chrome", "  …for an agy turn")
            self.assertIsNone(self.rr.broker_chrome(cli="codex"),
                              "  …but never a Codex turn's: the key's probe judged agy, and Codex's fence denies the home")
        with patch.object(self.rr, "sys", SimpleNamespace(platform="darwin")), \
                patch.object(self.rr, "chrome", lambda: "/some/chrome"):
            cfg.unlink()
            self.assertEqual(self.rr.broker_chrome(), "/some/chrome", "a Mac: chrome(), no key asked")
            self.assertEqual(self.rr.broker_chrome(cli="codex"), "/some/chrome", "a Mac: a Codex turn's too (its wall)")


class ShellPickTests(unittest.TestCase):
    """renderrelay's pick of chrome-headless-shell (builder-headless-shell, 2026-11-09): full Chrome segfaulted as a
    builder on a Mac with no display, the shell rendered; the relay runs an installed, trusted shell before full Chrome."""

    def setUp(self):
        import renderrelay
        self.rr = renderrelay
        self.plat = renderrelay.shell_platform()
        if not self.plat:
            self.skipTest("no Chrome for Testing build named for this machine")
        self.root = T / ("shells-" + self._testMethodName); self.root.mkdir(mode=0o755)
        os.chmod(self.root, 0o755)
        empty = T / ("path-" + self._testMethodName); empty.mkdir()
        self.full = T / ("full-" + self._testMethodName); self.full.write_text("#!/bin/sh\n"); self.full.chmod(0o755)
        env = patch.dict(os.environ, REGATTA_RENDER_SHELLS=str(self.root), PATH=str(empty))
        env.start(); self.addCleanup(env.stop)
        for k in ("REGATTA_RENDER_CHROME", "KEEL_CHROME"):
            os.environ.pop(k, None)
        mac = patch.object(renderrelay, "MAC_CHROME", str(self.full)); mac.start(); self.addCleanup(mac.stop)
        # builder-host's makes below install through chromeshell, whose Linux library read needs ldd on PATH, which these
        # cases empty: the libraries are ShellInstallTests' and node.sh K's, never a pick's
        import chromeshell
        lp = patch.object(chromeshell, "libs", lambda *a, **k: None); lp.start(); self.addCleanup(lp.stop)

    def mk(self, version):
        p = Path(self.rr.shell_path(version, str(self.root)))
        p.parent.mkdir(parents=True, mode=0o755)
        for d in (p.parent, p.parent.parent):
            os.chmod(d, 0o755)
        p.write_text("#!/bin/sh\n"); p.chmod(0o755)
        return str(p)

    def test_the_pinned_shell_runs_before_full_chrome(self):
        self.assertEqual(self.rr.chrome(), str(self.full), "no shell: full Chrome, as before")
        shell = self.mk(self.rr.SHELL_VERSION)
        self.assertEqual(self.rr.chrome(), shell)
        self.assertTrue(shell.endswith("/%s/chrome-headless-shell-%s/chrome-headless-shell" % (self.rr.SHELL_VERSION, self.plat)))

    def test_a_named_chrome_still_wins(self):
        self.mk(self.rr.SHELL_VERSION)
        with patch.dict(os.environ, REGATTA_RENDER_CHROME=str(self.full)):
            self.assertEqual(self.rr.chrome(), str(self.full))

    def test_the_pin_first_then_the_newest_other(self):
        self.mk("999.0.1.2"); self.mk("1.0.0.1")
        self.assertEqual(self.rr.shell(), self.rr.shell_path("999.0.1.2", str(self.root)), "a pin bumped before the remake")
        pinned = self.mk(self.rr.SHELL_VERSION)
        self.assertEqual(self.rr.shell(), pinned, "the pinned build before a newer one")

    def test_a_shell_another_login_could_swap_is_never_run(self):
        shell = self.mk(self.rr.SHELL_VERSION)
        for path, mode in ((self.root, 0o777), (Path(shell).parent, 0o775), (Path(shell).parent.parent, 0o757),
                           (Path(shell), 0o777)):
            os.chmod(path, mode)
            self.assertEqual(self.rr.chrome(), str(self.full), "%s writable by others: full Chrome" % path)
            os.chmod(path, 0o755)
        os.rename(shell, shell + ".real"); os.symlink(shell + ".real", shell)
        self.assertIsNone(self.rr.shell(), "a link as the binary")
        os.unlink(shell); os.rename(shell + ".real", shell)
        self.assertEqual(self.rr.shell(), shell)

    def test_under_the_shared_folder_only_root_s_shell_runs(self):
        # the shared folder's parent is 1777: a builder could make the tree before root's make, and its own broker would
        # run it (the build review, 2026-11-09); a root named elsewhere (these cases) may be this user's
        shell = self.mk(self.rr.SHELL_VERSION)
        self.assertEqual(self.rr.shell(), shell, "a root named by REGATTA_RENDER_SHELLS: this user's own is taken")
        if os.getuid() == 0:
            self.skipTest("run as root: root's tree is trusted either way")
        with patch.object(self.rr, "SHELLS", str(self.root)):
            self.assertFalse(self.rr.own_ok(str(self.root)))
            self.assertIsNone(self.rr.shell(), "this user's tree under SHELLS is never run")
            self.assertEqual(self.rr.chrome(), str(self.full), "full Chrome instead")

    def test_nothing_at_all_is_none(self):
        with patch.object(self.rr, "MAC_CHROME", str(self.root / "none")):
            self.assertIsNone(self.rr.chrome())

    def test_platform_names(self):
        ms = ("arm64", "aarch64", "x86_64", "AMD64", "ppc")
        self.assertEqual([self.rr.shell_platform(m, "darwin") for m in ms],
                         ["mac-arm64", "mac-arm64", "mac-x64", "mac-x64", None])
        self.assertEqual([self.rr.shell_platform(m, "linux") for m in ms],
                         ["linux-arm64", "linux-arm64", "linux64", "linux64", None], "a yard node's (node-chrome)")
        self.assertIsNone(self.rr.shell_platform("x86_64", "win32"))
        self.assertEqual(sorted(self.rr.SHELL_SHA256), ["linux-arm64", "linux64", "mac-arm64", "mac-x64"])
        self.assertTrue(all(re.fullmatch(r"[0-9a-f]{64}", v) for v in self.rr.SHELL_SHA256.values()))
        self.assertEqual(len(set(self.rr.SHELL_SHA256.values())), 4, "each platform's own zip")

    def test_each_platform_s_own_root_is_root_s_alone(self):
        # /opt/regatta-chrome on Linux, the shared folder on a Mac: a tree there is never this user's own (own_ok)
        self.assertEqual(self.rr.SHELLS, self.rr.LINUX_SHELLS if sys.platform.startswith("linux") else self.rr.MAC_SHELLS)
        for r in (self.rr.MAC_SHELLS, self.rr.LINUX_SHELLS):
            self.assertFalse(self.rr.own_ok(r), r)
        self.assertTrue(self.rr.own_ok(str(self.root)))

    @unittest.skipUnless((B / "builder-host").is_file(), "builder-host is private (off the allowlist)")
    def test_two_makes_at_once_never_end_in_a_traceback(self):
        # two vendors' makes on one Mac: the other one renames the same version into place between this one's look and
        # its rename (ENOTEMPTY); its copy stands when it reads as the relay's, else a FAIL line, never a traceback
        bh = importlib.machinery.SourceFileLoader("bh_race", str(B / "builder-host")).load_module()
        bh.SHARED = T / ("shared-" + self._testMethodName); bh.SHARED.mkdir()
        top = "chrome-headless-shell-" + self.plat
        z = T / ("shell-" + self._testMethodName + ".zip")
        import zipfile, hashlib, io, contextlib
        with zipfile.ZipFile(z, "w") as f:
            i = zipfile.ZipInfo(top + "/chrome-headless-shell"); i.external_attr = 0o100755 << 16; f.writestr(i, "#!/bin/sh\n")
        real_rename = os.rename
        for theirs, word in ((0o755, "made"), (0o777, "FAIL")):
            root = bh.SHARED / "regatta-chrome"
            shutil.rmtree(root, ignore_errors=True)
            dest = root / self.rr.SHELL_VERSION
            def racing(src, dst, _mode=theirs, **kw):
                if str(dst) == str(dest) and not dest.exists():   # the other make got there first
                    shutil.copytree(Path(src) / top, dest / top)
                    os.chmod(dest, 0o755); os.chmod(dest / top, 0o755)   # as make's own, whatever the umask
                    os.chmod(dest / top / "chrome-headless-shell", _mode)
                return real_rename(src, dst, **kw)
            out = io.StringIO()
            with patch.dict(os.environ, BUILDER_HOST_SHELL_ZIP=str(z),
                            BUILDER_HOST_SHELL_SHA256=hashlib.sha256(z.read_bytes()).hexdigest()), \
                    patch.object(os, "rename", racing), contextlib.redirect_stdout(out):
                bh.FAILED.clear()
                bh.step_shell(None, SimpleNamespace(dry_run=False))
            self.assertTrue(out.getvalue().startswith(word), out.getvalue())
            if word == "FAIL":
                self.assertIn("nothing installed", out.getvalue())
            self.assertEqual([n for n in os.listdir(root) if n.startswith(".")], [], "no stage left")

    @unittest.skipUnless((B / "builder-host").is_file(), "builder-host is private (off the allowlist)")
    def test_a_second_make_waits_for_the_first_one_s_download(self):
        # the round-2 build review's probe: a second make swept the first's live stage mid-download and the first FAILed;
        # under the shells' folder lock the second waits, then finds the first one's copy and reads ok
        import threading, zipfile, hashlib
        bh = importlib.machinery.SourceFileLoader("bh_lock", str(B / "builder-host")).load_module()
        bh.SHARED = T / ("shared-" + self._testMethodName); bh.SHARED.mkdir()
        top = "chrome-headless-shell-" + self.plat
        z = T / ("shell-" + self._testMethodName + ".zip")
        with zipfile.ZipFile(z, "w") as f:
            i = zipfile.ZipInfo(top + "/chrome-headless-shell"); i.external_attr = 0o100755 << 16; f.writestr(i, "#!/bin/sh\n")
        fetching, release, said = threading.Event(), threading.Event(), []
        import chromeshell
        def slow(dest, url, sha, src_path=None):
            # the stand-in zip, copied here: never the real fetch, so a thread outliving a failed case downloads nothing
            if threading.current_thread().name == "A":
                fetching.set()
                release.wait(20)   # A is mid-download until the case lets it go
            shutil.copyfile(z, dest)
            return None
        def make():
            bh.step_shell(None, SimpleNamespace(dry_run=False))
        a = threading.Thread(target=make, name="A", daemon=True)
        b = threading.Thread(target=make, name="B", daemon=True)
        with patch.object(chromeshell, "shell_fetch", slow), \
                patch.object(bh, "say", lambda w, t: said.append((threading.current_thread().name, w))):
            try:
                a.start()
                self.assertTrue(fetching.wait(10), "A never reached its download")
                b.start()
                b.join(1.5)
                self.assertTrue(b.is_alive(), "B waits for A's lock rather than sweep its stage")
                stages = [n for n in os.listdir(bh.SHARED / "regatta-chrome") if n.startswith(".stage-")]
                self.assertEqual(len(stages), 1, "A's live stage is still there")
            finally:   # both threads end before the patches unwind
                release.set()
                for t in (a, b):
                    if t.is_alive() or t.ident:
                        t.join(20)
        self.assertEqual(sorted(said), [("A", "made"), ("B", "ok")])

    @unittest.skipUnless((B / "builder-host").is_file(), "builder-host is private (off the allowlist)")
    def test_builder_host_probes_the_shell_turns_get(self):
        bh = importlib.machinery.SourceFileLoader("bh_shell", str(B / "builder-host")).load_module()
        before = os.environ["REGATTA_RENDER_SHELLS"]
        bh.SHARED = T / ("shared-" + self._testMethodName); bh.SHARED.mkdir()
        self.root = bh.SHARED / "regatta-chrome"; self.root.mkdir(mode=0o755); os.chmod(self.root, 0o755)
        shell = self.mk(self.rr.SHELL_VERSION)
        h = SimpleNamespace(plist=lambda: {"EnvironmentVariables": {"PATH": "/nowhere"}})
        os.environ.pop("BUILDER_HOST_CHROME", None)
        with patch.dict(os.environ, BUILDER_HOST_DARWIN="1"):
            self.assertEqual(bh.builder_chrome(h), shell, "check's probe runs the shell the relay will")
        self.assertEqual(os.environ["REGATTA_RENDER_SHELLS"], before, "the caller's own setting comes back")
        # a node's builder (node-chrome's build review): what its turns' relay runs, chrome() on the sweep's PATH with
        # renderrelay's own SHELLS (no root's REGATTA_RENDER_SHELLS, which comes back after), a PATH chromium included
        rr = bh.relay()
        cfg = T / ("bcfg-" + self._testMethodName); (cfg / "wharf-runs").mkdir(parents=True)
        h = SimpleNamespace(plist=h.plist, cfg=cfg)
        with patch.object(bh, "on_linux", lambda: True), \
                patch.object(rr, "chrome", lambda: ("chrome", os.environ.get("PATH"),
                                                    os.environ.get("REGATTA_RENDER_SHELLS"))):
            # no file wall on Linux: no relay, so nothing to probe, until the builder's config says `on`
            # (node-chrome's landing review; TODO.md [node-relay-wall])
            self.assertIsNone(bh.builder_chrome(h), "a node with no wharf-runs/linux-relay: no relay Chrome")
            (cfg / "wharf-runs/linux-relay").write_text("yes\n")
            self.assertIsNone(bh.builder_chrome(h), "  …a word but `on`: still none")
            (cfg / "wharf-runs/linux-relay").write_text("on\n")
            self.assertEqual(bh.builder_chrome(h), ("chrome", "/nowhere", None), "a node: the relay's chrome(), SHELLS")
        self.assertEqual(os.environ["REGATTA_RENDER_SHELLS"], before, "  …and the caller's setting comes back")
        stub = T / ("pathchrome-" + self._testMethodName); stub.mkdir()
        (stub / "chromium").write_text("#!/bin/sh\n"); os.chmod(stub / "chromium", 0o755)
        hp = SimpleNamespace(plist=lambda: {"EnvironmentVariables": {"PATH": str(stub)}}, cfg=cfg)
        with patch.object(bh, "on_linux", lambda: True), patch.object(rr, "shell", lambda root=None: None), \
                patch.object(rr, "MAC_CHROME", str(T / "no-mac-chrome")):
            self.assertEqual(bh.builder_chrome(hp), str(stub / "chromium"),
                             "a node with no shell: check probes the PATH chromium the relay would start")


class ShellInstallTests(unittest.TestCase):
    """chromeshell.py, the install builder-host make and node-up share (node-chrome, 2026-11-10): the pin's zip, its
    sha256, a root of root's (here a suite's own, which own_ok allows), idempotent; and its probe, a PNG or why not."""

    def setUp(self):
        import chromeshell, renderrelay
        self.cs, self.rr = chromeshell, renderrelay
        self.plat = renderrelay.shell_platform()
        if not self.plat:
            self.skipTest("no Chrome for Testing build named for this machine")
        self.root = T / ("ishells-" + self._testMethodName)
        self.zip = T / ("ishell-" + self._testMethodName + ".zip")
        import zipfile, hashlib
        with zipfile.ZipFile(self.zip, "w") as f:
            i = zipfile.ZipInfo("chrome-headless-shell-%s/chrome-headless-shell" % self.plat)
            i.external_attr = 0o100755 << 16
            f.writestr(i, "#!/bin/sh\nfor a; do case \"$a\" in --screenshot=*) printf '\\211PNG\\r\\n\\032\\nx' > \"${a#--screenshot=}\";; esac; done\n")
        self.sha = hashlib.sha256(self.zip.read_bytes()).hexdigest()
        self.said = []
        self.real_libs = chromeshell.libs
        # the install's own cases judge no libraries (libs has its own case below; node.sh K runs both together)
        lp = patch.object(chromeshell, "libs", lambda *a, **k: self.said.append(("libs", a[0])))
        lp.start(); self.addCleanup(lp.stop)

    def install(self, **kw):
        kw.setdefault("zip_path", str(self.zip)); kw.setdefault("sha", self.sha)
        self.cs.install(str(self.root), say=lambda w, t: self.said.append((w, t)), **kw)
        return [w for w, _ in self.said if w != "libs"]

    def test_installs_then_reads_ok(self):
        self.assertEqual(self.install(), ["made"])
        want = self.rr.shell_path(self.rr.SHELL_VERSION, str(self.root), self.plat)
        self.assertEqual(self.rr.shell(str(self.root)), want, "the relay's pick reads what was installed")
        self.assertEqual(oct(os.stat(want).st_mode & 0o777), "0o755")
        self.said.clear()
        self.assertEqual(self.install(), ["ok"], "idempotent: the second run reads ok")
        self.assertIn(("libs", want), self.said, "the libraries judged on every run, an ok one too")

    def test_a_wrong_sha_installs_nothing(self):
        self.assertEqual(self.install(sha="00ff"), ["FAIL"])
        self.assertIn("not the pinned 00ff; nothing installed", self.said[0][1])
        self.assertEqual(os.listdir(self.root), [], "no stage, no version left")
        self.assertIsNone(self.rr.shell(str(self.root)))

    def test_the_pin_s_own_hash_without_a_zip(self):
        # no zip: the URL and the pin's hash, named by a dry run that writes nothing
        self.assertEqual(self.install(zip_path=None, sha=None, dry_run=True), ["would"])
        self.assertIn("sha256 %s" % self.rr.SHELL_SHA256[self.plat], self.said[0][1])
        self.assertIn(self.rr.SHELL_URL.format(version=self.rr.SHELL_VERSION, platform=self.plat), self.said[0][1])
        self.assertFalse(self.root.exists(), "a dry run writes nothing")

    def test_a_root_others_may_write_is_never_touched(self):
        self.root.mkdir(); os.chmod(self.root, 0o777)
        self.assertEqual(self.install(), ["FAIL"])
        self.assertIn("writable by others: not touched", self.said[0][1])
        self.assertEqual(os.listdir(self.root), [])

    def test_no_pin_for_the_machine_is_said(self):
        self.cs.install(str(self.root), say=lambda w, t: self.said.append((w, t)), plat="linux-ppc64")
        self.assertEqual(self.said[0][0], "FAIL")
        self.assertIn("no pinned Chrome for Testing build", self.said[0][1])

    def test_as_root_only_the_pin_into_shells(self):
        # sudo strips the environment, never argv: as root, no caller's zip, hash or folder (node-chrome's build review)
        import io, contextlib
        for argv in (["install", "--zip", str(self.zip), "--sha", self.sha], ["install", "--root", str(self.root)]):
            err = io.StringIO()
            with patch.object(self.cs.os, "geteuid", lambda: 0), contextlib.redirect_stderr(err):
                self.assertEqual(self.cs.main(argv), 2, argv)
            self.assertIn("only the pin's own download", err.getvalue())
        err = io.StringIO()   # nor a root an environment names (sudo -E, env_keep): the root install() would write
        with patch.object(self.cs.os, "geteuid", lambda: 0), patch.dict(os.environ, REGATTA_RENDER_SHELLS=str(self.root)), \
                contextlib.redirect_stderr(err):
            self.assertEqual(self.cs.main(["install", "--dry-run"]), 2)
        self.assertFalse(self.root.exists(), "nothing written")

    def test_the_cli_takes_no_sha_without_a_zip(self):
        r = subprocess.run([sys.executable, str(B / "chromeshell.py"), "install", "--root", str(self.root), "--sha", "00"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertIn("--zip and --sha go together", r.stderr)

    def test_the_probe_is_a_png_or_why_not(self):
        self.install()
        shell = self.rr.shell(str(self.root))
        self.assertEqual(self.cs.probe(shell), "PNG")
        dead = T / ("dead-" + self._testMethodName); dead.write_text("#!/bin/sh\necho no display >&2\nexit 3\n"); dead.chmod(0o755)
        self.assertEqual(self.cs.probe(str(dead)), "exit 3: no display")
        r = subprocess.run([sys.executable, "-I", str(B / "chromeshell.py"), "probe"], capture_output=True, text=True,
                           env=dict(os.environ, REGATTA_RENDER_SHELLS=str(self.root)))
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "PNG"), "the CLI finds the installed shell, run with -I")

    def test_libs_maps_each_missing_library_to_the_package_apt_knows(self):
        calls = []
        known = {"libnss3", "libasound2"}
        state = {"ldd": "\tlibnss3.so => not found\n\tlibasound.so.2 => not found\n\tlibc.so.6 => /lib/libc.so.6\n"}
        def fake(argv, timeout=600, env=None):
            calls.append(argv)
            if argv[0] == "ldd":
                return subprocess.CompletedProcess(argv, 0, state["ldd"], "")
            if argv[0] == "fc-list":
                return subprocess.CompletedProcess(argv, 0, "font.ttf: F\n", "")
            if argv[0] == "apt-cache":
                return subprocess.CompletedProcess(argv, 0 if argv[-1] in known else 100,
                                                   "Package: %s\n" % argv[-1] if argv[-1] in known else "", "")
            if argv[0] == "apt-get" and "install" in argv:
                state["ldd"] = ""
                return subprocess.CompletedProcess(argv, 0, "", "")
            return subprocess.CompletedProcess(argv, 0, "", "")
        libs, said = self.real_libs, []
        with patch.object(self.cs, "run", fake), patch.object(self.cs.sys, "platform", "linux"):
            libs("/x/chrome-headless-shell", dry_run=True, say=lambda w, t: said.append((w, t)))
            self.assertEqual(said, [("would", "apt-get install libnss3 libasound2 (ldd: libnss3.so, libasound.so.2)")])
            said.clear()
            libs("/x/chrome-headless-shell", say=lambda w, t: said.append((w, t)))
        self.assertEqual(said, [("made", "chrome-headless-shell's libraries: apt-get install libnss3 libasound2")])
        self.assertIn(["apt-get", "-o", "DPkg::Lock::Timeout=300", "install", "-y", "-q", "--no-install-recommends",
                       "libnss3", "libasound2"], calls, "dpkg's lock waited for, never a fail at once")
        # empty package lists (the build review's probe): apt knows none until one update, never a FAIL before it
        calls.clear(); said.clear(); known.clear()
        state["ldd"] = "\tlibgbm.so.1 => not found\n"
        def stale(argv, timeout=600, env=None):
            if argv[0] == "apt-get" and "update" in argv:
                known.add("libgbm1")
            return fake(argv, timeout, env)
        with patch.object(self.cs, "run", stale), patch.object(self.cs.sys, "platform", "linux"):
            libs("/x/chrome-headless-shell", dry_run=True, say=lambda w, t: said.append((w, t)))
            self.assertEqual(said, [("would", "apt-get update, then judge libgbm.so.1 again (apt knows none of its packages)")])
            said.clear()
            libs("/x/chrome-headless-shell", say=lambda w, t: said.append((w, t)))
        self.assertEqual(said, [("made", "chrome-headless-shell's libraries: apt-get install libgbm1")])
        self.assertEqual([c for c in calls if c[0] == "apt-get"][0][-2:], ["update", "-q"], "the lists read first")
        # apt-daily's own update holds the lists' lock (DPkg::Lock::Timeout never covers it: the build review's probe):
        # tried again, bounded, never judged on the stale lists at once
        calls.clear(); said.clear(); known.clear(); held = [2]
        state["ldd"] = "\tlibgbm.so.1 => not found\n"
        def locked(argv, timeout=600, env=None):
            if argv[0] == "apt-get" and "update" in argv:
                calls.append(argv)
                if held[0]:
                    held[0] -= 1
                    return subprocess.CompletedProcess(argv, 100, "", "E: Could not get lock /var/lib/apt/lists/lock")
                known.add("libgbm1")
                return subprocess.CompletedProcess(argv, 0, "", "")
            return fake(argv, timeout, env)
        with patch.object(self.cs, "run", locked), patch.object(self.cs.sys, "platform", "linux"), \
                patch.object(self.cs, "UPDATE_PAUSE", 0):
            libs("/x/chrome-headless-shell", say=lambda w, t: said.append((w, t)))
        self.assertEqual(said, [("made", "chrome-headless-shell's libraries: apt-get install libgbm1")])
        self.assertEqual(sum(1 for c in calls if c[0] == "apt-get" and "update" in c), 3, "two lock refusals, then read")
        calls.clear(); said.clear(); known.clear(); held[0] = 99
        state["ldd"] = "\tlibgbm.so.1 => not found\n"
        with patch.object(self.cs, "run", locked), patch.object(self.cs.sys, "platform", "linux"), \
                patch.object(self.cs, "UPDATE_PAUSE", 0):
            libs("/x/chrome-headless-shell", say=lambda w, t: said.append((w, t)))
        self.assertEqual(sum(1 for c in calls if c[0] == "apt-get" and "update" in c), self.cs.UPDATE_TRIES,
                         "a lock never let go: bounded tries, never a loop")
        self.assertEqual(said, [("FAIL", "chrome-headless-shell lacks libgbm.so.1: apt-get update exit 100, so apt knows "
                                         "none of its packages: E: Could not get lock /var/lib/apt/lists/lock")],
                         "the failed update named, never LIBS blamed")
        # after the install: an ldd that did not run re-checks nothing (never `made`), and a library LIBS does not know
        # is named once
        calls.clear(); said.clear(); known.update({"libnss3"})
        ldds = iter(["\tlibnss3.so => not found\n", None])
        def no_ldd(argv, timeout=600, env=None):
            if argv[0] == "ldd":
                out = next(ldds)
                return subprocess.CompletedProcess(argv, 0 if out is not None else 127, out or "", "")
            return fake(argv, timeout, env)
        with patch.object(self.cs, "run", no_ldd), patch.object(self.cs.sys, "platform", "linux"):
            libs("/x/chrome-headless-shell", say=lambda w, t: said.append((w, t)))
        self.assertEqual(said, [("FAIL", "chrome-headless-shell's libraries: apt-get install libnss3 exit 0, then ldd did "
                                         "not run")])
        said.clear()
        ldds = iter(["\tlibnss3.so => not found\n\tlibnowhere.so.9 => not found\n", "\tlibnowhere.so.9 => not found\n"])
        def unknown_lib(argv, timeout=600, env=None):
            if argv[0] == "ldd":
                return subprocess.CompletedProcess(argv, 0, next(ldds), "")
            if argv[0] == "apt-get" and "install" in argv:
                return subprocess.CompletedProcess(argv, 0, "", "")
            return fake(argv, timeout, env)
        with patch.object(self.cs, "run", unknown_lib), patch.object(self.cs.sys, "platform", "linux"):
            libs("/x/chrome-headless-shell", say=lambda w, t: said.append((w, t)))
        self.assertEqual(said, [("FAIL", "chrome-headless-shell's libraries: apt-get install libnss3 exit 0; still "
                                         "missing libnowhere.so.9")])
        # one LIBS does not map, pulled in by the install as another package's dependency: the second ldd judges alone
        said.clear()
        ldds = iter(["\tlibnss3.so => not found\n\tlibnowhere.so.9 => not found\n", ""])
        with patch.object(self.cs, "run", unknown_lib), patch.object(self.cs.sys, "platform", "linux"):
            libs("/x/chrome-headless-shell", say=lambda w, t: said.append((w, t)))
        self.assertEqual(said, [("made", "chrome-headless-shell's libraries: apt-get install libnss3")])
        # fc-list read once after the install: a first one that timed out (rc 127) and a second that answers leave the
        # FAIL naming its cause, never a bare "exit 0" (the build review's round 1)
        said.clear()
        ldds = iter(["\tlibnss3.so => not found\n", ""])
        fcs = iter([0, 127, 0])
        def slow_fonts(argv, timeout=600, env=None):
            if argv[0] == "fc-list":
                rc = next(fcs, 0)
                return subprocess.CompletedProcess(argv, rc, "font.ttf: F\n" if rc == 0 else "", "")
            return unknown_lib(argv, timeout, env)
        with patch.object(self.cs, "run", slow_fonts), patch.object(self.cs.sys, "platform", "linux"):
            libs("/x/chrome-headless-shell", say=lambda w, t: said.append((w, t)))
        self.assertEqual(said, [("FAIL", "chrome-headless-shell's libraries: apt-get install libnss3 exit 0; no font")])
        said.clear()
        with patch.object(self.cs, "run", fake), patch.object(self.cs.sys, "platform", "darwin"):
            libs("/x/chrome-headless-shell", say=lambda w, t: said.append((w, t)))
        self.assertEqual(said, [], "a Mac's shell ships its frameworks: nothing judged")


class LinuxAntigravityTests(AntigravityTests):
    platform = 'linux'

    # Main's builder-half cases write a receipt naming this uid as its own owner: a Mac builder host's shape, which
    # D1-B's wall refuses on Linux (test_linux_refuses_any_uid_but_a_walled_builder). The slot-share gate they prove
    # is one code for both, and AntigravityTests runs each on every host.
    def _owner_is_builder(self):
        self.skipTest("the builder is its owner's own uid here, which D1-B's wall refuses on Linux")

    def test_open_repo_needs_no_accounts_registry(self):
        self._owner_is_builder()

    def test_limits_no_reading_fails_closed(self):
        self._owner_is_builder()

    def test_limits_over_weekly_ceiling(self):
        self._owner_is_builder()

    def test_slot_share_per_repo_tenancy_backoff_and_sanitization(self):
        self._owner_is_builder()

    # Main's user-site case (73405e29a) hands over a builder-source receipt with no walled builder user,
    # which D1-B refuses on Linux before any turn; the user-site hand-over it proves is one code for both.
    def test_a_builder_login_turn_gets_the_builders_user_site(self):
        self._owner_is_builder()

    def test_linux_sandbox_refuses_fail_open_and_unknown_startup(self):
        for env in ({'SANDBOX_UNAVAILABLE':'1'}, {'SANDBOX_UNKNOWN':'1'}):
            with self.subTest(env=env):
                r = self.launch('--preflight', **env)
                self.assertEqual(r.returncode, 3, r.stdout+r.stderr)
                self.assertIn('sandbox', r.stdout+r.stderr)
                self.assertFalse(self.audit.exists())

    def test_linux_turn_rechecks_sandbox_before_sending(self):
        with patch.dict(os.environ, TURN_SANDBOX_UNAVAILABLE='1'):
            with self.assertRaisesRegex(v.Refused, 'AppArmor.*userns'):
                v.turn('antigravity', self.wt, 'hello', timeout=10)
        self.assertFalse(self.audit.exists())

    def test_linux_native_file_required_without_keychain_fallback(self):
        token = Path.home() / '.gemini/antigravity-cli/antigravity-oauth-token'
        token.unlink()
        r = self.launch('--preflight')
        self.assertEqual(r.returncode, 3, r.stdout+r.stderr)
        self.assertIn('sign-in file', r.stdout+r.stderr)
        self.assertFalse(self.audit.exists())

    def test_linux_refuses_any_uid_but_a_walled_builder(self):
        """D1-B (the Argon design's D1 for Linux nodes, 2026-11-07): the kernel's wall, never a guard's word. A node's
        own user, a uid that can read its owner's home, or no make receipt: refused before any turn (exit 3)."""
        src = Path(os.environ['REGATTA_CONFIG']) / 'wharf-runs/builder-source'
        cases = [('no receipt', lambda: src.unlink(), 'no agy builder user here'),
                 ('the owner is this uid', lambda: setattr(self.owner, 'pw_uid', os.getuid()), "node's own user"),
                 ('the owner home readable', lambda: self.owner_home.chmod(0o711), 'can read its owner'),
                 ('the owner home listable', lambda: self.owner_home.chmod(0o744), 'can read its owner'),
                 ('the owner home searchable only', lambda: self.owner_home.chmod(0o100), 'can read its owner')]
        for name, make, words in cases:
            with self.subTest(name):
                text = src.read_text()
                make()
                try:
                    r = self.launch('--preflight')
                    self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
                    self.assertIn(words, r.stdout + r.stderr)
                    with self.assertRaisesRegex(v.Refused, words):
                        v.turn('antigravity', self.wt, 'hello', timeout=10)
                    self.assertFalse(self.audit.exists())
                finally:
                    src.write_text(text); self.owner.pw_uid = os.getuid() + 1; self.owner_home.chmod(0o000)
        self.assertIsNone(v.agybuild.builder_wall())   # the walled builder itself passes

    def test_the_wall_is_the_kernels_answer(self):
        """What builder_wall asks is what the kernel answers this uid: a closed home lets no path under it be reached."""
        with self.assertRaises(PermissionError):
            os.stat(self.owner_home / '.gemini')
        self.assertFalse(os.access(self.owner_home, os.R_OK) or os.access(self.owner_home, os.X_OK))

    def test_linux_ignores_gemini_override(self):
        with patch.dict(os.environ, GEMINI_CLI_HOME=str(self.root / 'ignored')):
            self.assertEqual(v.agybuild.agy._gemini(), str(Path.home() / '.gemini'))
            r = self.launch('--preflight')
        self.assertEqual(r.returncode, 0, r.stdout+r.stderr)


class LinuxCodexWallTests(unittest.TestCase):
    """D1-B for Codex too (linux-builder-host): on Linux the codex pre-flight refuses any uid but a builder walled off
    from the owner its make receipt names, before the guards, the login or the catalog are read; a Mac is unchanged."""
    def setUp(self):
        self.cfg = Path(os.environ['REGATTA_CONFIG'])
        for key, text in (('wharf-runs/only', 'codex\n'), ('wharf-runs/features', 'laptop:codex\n')):
            p = self.cfg / key
            old = p.read_text() if p.exists() else None
            p.write_text(text)
            self.addCleanup(lambda p=p, old=old: p.write_text(old) if old is not None else p.unlink(missing_ok=True))
        self.src = self.cfg / 'wharf-runs/builder-source'
        self.addCleanup(self.src.unlink, missing_ok=True)
        self.home = T / ('owner-' + self._testMethodName); self.home.mkdir()
        self.home.chmod(0o000); self.addCleanup(self.home.chmod, 0o700)
        self.owner = SimpleNamespace(pw_uid=os.getuid() + 1, pw_dir=str(self.home))
        for target, name, value in ((v.agybuild, 'owner_of', lambda n: self.owner if n == 'owner-x' else pwd.getpwnam(n)),
                                    (v, 'codex_guards', lambda: 'guards reached')):
            p = patch.object(target, name, value); p.start(); self.addCleanup(p.stop)
        self.plat('linux')

    def plat(self, name):
        f = v.codex._fence()   # a fresh module each call: pin this one, as AntigravityTests does
        for p in (patch.object(f, 'sys', SimpleNamespace(platform=name, executable=sys.executable, stderr=sys.stderr,
                                                         path=sys.path)),
                  patch.object(v.codex, '_fence', return_value=f)):
            p.start(); self.addCleanup(p.stop)

    def test_refuses_all_but_a_walled_builder(self):
        if os.getuid() == 0:
            self.skipTest('root reads through any mode: the wall cannot be stood in for')
        self.assertEqual(v.preflight('codex', check_feature=False),
                         'no codex builder user here: on Linux a codex build runs only as a builder user walled off '
                         "from the node's own (D1-B; node-up makes the user, its builder host's receipt names the owner)")
        self.src.write_text(json.dumps({'owner': 'owner-x'}) + '\n')
        for name, make, words in (('the owner is this uid', lambda: setattr(self.owner, 'pw_uid', os.getuid()),
                                   "codex builder: this is the node's own user owner-x"),
                                  ('the owner home listable', lambda: self.home.chmod(0o744), 'can read its owner'),
                                  ('the owner home searchable', lambda: self.home.chmod(0o711), 'can read its owner')):
            with self.subTest(name):
                make()
                try:
                    self.assertIn(words, v.preflight('codex', check_feature=False))
                finally:
                    self.owner.pw_uid = os.getuid() + 1; self.home.chmod(0o000)
        # the walled builder passes the wall: the next thing the road reads is the guards
        self.assertEqual(v.preflight('codex', check_feature=False), 'guards reached')

    def test_a_mac_builder_has_no_such_wall(self):
        self.plat('darwin')
        self.assertEqual(v.preflight('codex', check_feature=False), 'guards reached')


CHECKPOINT_STUB = r'''
import hashlib, signal
case = os.environ['CHECKPOINT_CASE']
record = pathlib.Path(os.environ['CHECKPOINT_RECORD'])
if case == 'resume':
    assert f.read_text() == 'unfinished\n', f.read_text()
    assert (wt/'new file.txt').read_text() == 'untracked\n'
    assert 'Restored unfinished vendor work from refs/wip/claude/laptop/build at ' in prompt
    # The normal stub finishes this restored turn and the normal check/review loop follows.
else:
    f.write_text('unfinished\n')
    (wt/'new file.txt').write_text('untracked\n')
    if case == 'mid':
        for rel in ('.env', 'nested/.env.live', '_secrets/key', '.codex/config.json', '.gemini/settings.json'):
            p = wt/rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_text('private\n')
        subprocess.run(['git','-C',str(wt),'add','f.py'], check=True)
        f.write_text('unfinished unstaged\n')
        index = pathlib.Path(subprocess.check_output(['git','-C',str(wt),'rev-parse','--git-path','index'],text=True).strip())
        if not index.is_absolute(): index = wt/index
        before = (subprocess.check_output(['git','-C',str(wt),'rev-parse','HEAD']), index.read_bytes())
        origin = os.environ['CHECKPOINT_ORIGIN']
        def published():
            r = subprocess.run(['git','--git-dir',origin,'rev-parse','--verify','refs/wip/claude/laptop/build'],capture_output=True)
            return r.stdout.strip() if r.returncode == 0 else b''
        def side():
            # a live turn's snapshot is local: the object and refs/vendor-checkpoints/<branch>, published after the turn
            r = subprocess.run(['git','-C',str(wt),'rev-parse','--verify','refs/vendor-checkpoints/claude/laptop/build'],capture_output=True)
            return r.stdout.strip() if r.returncode == 0 else b''
        until = time.monotonic()+15
        while not side() and time.monotonic()<until: time.sleep(.03)
        first = side(); assert first, 'no mid-turn snapshot was kept'
        assert not published(), 'a live turn pushed: its git dir may hold a hook planted since the trust check'
        f.write_text('later work\n')
        time.sleep(.12)
        assert side() == first, 'snapshotted more often than PUSH_EVERY'
        while side() == first and time.monotonic()<until: time.sleep(.03)
        assert side() != first, 'the long turn did not get a second snapshot'
        assert not published(), 'a live turn pushed its second snapshot'
        assert before == (subprocess.check_output(['git','-C',str(wt),'rev-parse','HEAD']), index.read_bytes()), 'snapshot moved HEAD or index'
        pathlib.Path(os.environ['CHECKPOINT_PROOF']).write_text('two spaced snapshots, HEAD and index unchanged')
    if case == 'completed':
        until = time.monotonic()+15
        while not json.loads(record.read_text()).get('snapshot') and time.monotonic()<until: time.sleep(.05)
        assert json.loads(record.read_text()).get('snapshot'), 'no mid-turn snapshot'
    if case == 'signal':
        os.kill(json.loads(record.read_text())['pid'], signal.SIGTERM)
        time.sleep(30)
    if case == 'cap': time.sleep(30)
    if case == 'plant':
        # a hook planted while the turn runs, after the watcher's last trust check: no launcher git may run it
        common = pathlib.Path(subprocess.check_output(['git','-C',str(wt),'rev-parse','--path-format=absolute',
                                                       '--git-common-dir'],text=True).strip())
        marker = os.environ['CHECKPOINT_PROOF']
        for name in ('reference-transaction', 'pre-push', 'post-index-change', 'post-commit'):
            hook = common/'hooks'/name
            hook.parent.mkdir(parents=True, exist_ok=True)
            hook.write_text('#!/bin/sh\necho %s >> "%s"\n' % (name, marker)); hook.chmod(0o755)
        time.sleep(2.5)   # two watcher passes at PUSH_EVERY 1
        sys.exit(7)
    if case != 'completed': sys.exit(7)
'''


class CheckpointCases:
    """Real git objects and local origins, both real CLI adapters, no provider calls."""
    def checkpoint(self):
        import vendorcheckpoint as cp
        state = json.loads(self.record.read_text())
        state.update(branch='claude/laptop/build', wt=str(self.wt), mode='vendor', agent=self.checkpoint_cli)
        # a run from after vendor checkpoints, one turn in, its last git check recorded (during_turn's)
        state.setdefault('turns', 1); state.setdefault('completed_turn', 0)
        state.setdefault('checkpoint_trust', cp.code_trust(self.wt))
        v.save(self.record, state)
        return cp.Checkpoints(self.wt, self.checkpoint_cli, state, lambda: v.save(self.record, state))

    def checkpoint_launch(self, case, *flags):
        import vendorcheckpoint as cp
        stub = self.root/'checkpoint.py'; stub.write_text(CHECKPOINT_STUB)
        launcher = v.common.load_source('checkpoint_launcher', str(B/'run-vendor'))
        original = cp.hook
        def fast_hook():
            h = original(); h.PUSH_EVERY = 1
            return h
        real_turn, real_clock = v.turn, time.monotonic
        epoch, started = real_clock(), [None]
        def cap_clock():
            return epoch if started[0] is None else epoch + real_clock() - started[0]
        def cap_turn(*args, **kwargs):
            on_pid = kwargs['on_pid']
            def pid(n):
                started[0] = real_clock()
                on_pid(n)
            kwargs['on_pid'] = pid
            return real_turn(*args,**kwargs)
        out, err = io.StringIO(), io.StringIO()
        args = ['run-vendor', str(self.wt), '--cli', self.checkpoint_cli, '--record', str(self.record), '--brief', str(self.brief), *flags]
        signals = {s: signal.getsignal(s) for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)}
        env = dict(CHECKPOINT_STUB=str(stub), CHECKPOINT_CASE=case, CHECKPOINT_RECORD=str(self.record),
                   CHECKPOINT_ORIGIN=str(self.root/'origin.git'), CHECKPOINT_PROOF=str(self.root/'proof'), CLEAN_REVIEWS='1')
        try:
            with contextlib.ExitStack() as setup_clock:
                if case == 'cap':
                    # The cap judges the running stub, regardless of fixture setup and fence-walk load.
                    setup_clock.enter_context(patch.object(time,'monotonic',side_effect=cap_clock))
                    setup_clock.enter_context(patch.object(v,'turn',side_effect=cap_turn))
                with patch.object(cp, 'hook', fast_hook), patch.dict(os.environ, env), patch.object(sys, 'argv', args), \
                    contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    rc = launcher.main()
        finally:
            for s, handler in signals.items(): signal.signal(s, handler)
        return subprocess.CompletedProcess(args, rc, out.getvalue(), err.getvalue())

    def assert_snapshot(self, result):
        state = json.loads(self.record.read_text())
        self.assertIn('snapshot', state, result.stdout+result.stderr+repr(state))
        rec = state['snapshot']
        self.assertTrue(rec['pushed'], rec)
        self.assertIn(rec['ref']+' at '+rec['sha'], state['end_reason'])
        self.assertIn(rec['ref']+' at '+rec['sha'], result.stdout)
        got = cmd('git','--git-dir',self.root/'origin.git','rev-parse',rec['ref'])
        self.assertEqual(got.stdout.strip(),rec['sha'])
        self.assertGreaterEqual(rec['files'],2)
        self.assertGreaterEqual(rec['added'],2)
        return rec

    def test_mid_turn_snapshots_are_spaced_and_leave_head_and_index_alone(self):
        before = v.git(self.wt,'rev-parse','HEAD')
        r = self.checkpoint_launch('mid')
        rec = self.assert_snapshot(r)
        self.assertTrue((self.root/'proof').is_file(),r.stdout+r.stderr)
        self.assertEqual(v.git(self.wt,'rev-parse','HEAD'),before)
        files = v.git(self.wt,'ls-tree','-r','--name-only',rec['sha']).splitlines()
        self.assertIn('new file.txt',files)
        self.assertFalse(v.codex._fence().leave_names(files),files)
        self.assertFalse(any(p.startswith(('.codex/','.gemini/')) for p in files),files)
        self.assertEqual(v.git(self.wt,'show',rec['sha']+':f.py'),'later work')

    def test_time_cap_saves_uncommitted_work(self):
        before = v.git(self.wt,'rev-parse','HEAD')
        r = self.checkpoint_launch('cap','--timeout','20')
        rec = self.assert_snapshot(r)
        self.assertNotEqual(r.returncode,0)
        state = json.loads(self.record.read_text())
        self.assertEqual((state['failure_class'],state['failure_code']),('unfinished','vendor-lifetime-cap'),state['end_reason'])
        self.assertEqual(v.git(self.wt,'rev-parse','HEAD'),before)
        self.assertEqual(v.git(self.wt,'show',rec['sha']+':f.py'),'unfinished')

    def test_signal_stop_saves_uncommitted_work(self):
        r = self.checkpoint_launch('signal')
        self.assert_snapshot(r)
        state = json.loads(self.record.read_text())
        self.assertTrue(state['stopped'],state)
        self.assertFalse(state['retry_vendor'],state)

    def test_cli_crash_saves_uncommitted_work(self):
        r = self.checkpoint_launch('crash')
        self.assert_snapshot(r)
        self.assertEqual(json.loads(self.record.read_text())['outcome'],'failed')

    def test_resume_on_another_clone_restores_before_the_first_turn(self):
        v.git(self.wt,'push','-q','origin','HEAD:refs/heads/claude/laptop/build')
        cp = self.checkpoint()
        (self.wt/'f.py').write_text('unfinished\n'); (self.wt/'new file.txt').write_text('untracked\n')
        rec = cp.snapshot('host lost')
        clone = self.root/'other-clone'
        r = cmd('git','clone',self.root/'origin.git',clone); self.assertEqual(r.returncode,0,r.stderr)
        v.git(clone,'checkout','-B','main','origin/main')
        self.repo = clone
        self.wt = clone/'.claude/worktrees/retry'
        v.git(clone,'worktree','add','--no-track','-b','claude/laptop/build',str(self.wt),'origin/claude/laptop/build')
        self.brief = self.wt/'docs/handoff/2026-11-04-build.md'
        state = json.loads(self.record.read_text()); state['repo'] = str(clone); self.record.write_text(json.dumps(state))
        r = self.checkpoint_launch('resume')
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        state = json.loads(self.record.read_text())
        self.assertEqual(state['restored_snapshot']['sha'],rec['sha'])
        self.assertFalse(state.get('checkpoint_unsafe'),state)
        self.assertTrue(state['tip'],'driver installation must precede the restored turn trust digest')
        self.assertTrue(state['restored_snapshot']['consumed'],state)
        body = cmd('git','--git-dir',self.root/'origin.git','show','-s','--format=%B',rec['ref']).stdout
        self.assertNotIn('Regatta-Vendor-Snapshot: 1',body)

    def test_conflict_markers_are_refused_without_touching_the_index(self):
        cp = self.checkpoint()
        (self.wt/'f.py').write_text('<<<<<<< ours\na\n=======\nb\n>>>>>>> theirs\n')
        with self.assertRaisesRegex(v.Refused,'conflict markers'): cp.snapshot('cut')
        self.assertEqual(v.git(self.wt,'diff','--cached','--name-only'),'')
        r = cmd('git','--git-dir',self.root/'origin.git','rev-parse','--verify',cp.cp.wip_ref(cp.branch))
        self.assertNotEqual(r.returncode,0)

    def test_dead_worktree_is_rescued_but_a_live_or_locked_one_is_left(self):
        import vendorcheckpoint as c
        cp = self.checkpoint()
        state = cp.state
        state.update(pid=None,turn_pid=None,started=1)
        (self.wt/'f.py').write_text('unfinished\n')
        state['pid'] = os.getpid(); v.save(self.record,state)
        c.rescue(self.root)
        self.assertNotIn('snapshot',json.loads(self.record.read_text()))
        state['pid'] = None; v.save(self.record,state)
        with (cp.gd/'vendor.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            c.rescue(self.root)
            self.assertNotIn('snapshot',json.loads(self.record.read_text()))
        c.rescue(self.root)
        saved = json.loads(self.record.read_text())['snapshot']
        self.assertTrue(saved['pushed'],saved)
        self.assertEqual(saved['reason'],'dead-worktree rescue')
        os.utime(cp.gd/cp.cp.WIP_PUSHED,(1,1))
        c.rescue(self.root)
        self.assertEqual(json.loads(self.record.read_text())['snapshot']['sha'],saved['sha'],
                         'an unchanged old worktree never republishes a new snapshot over a successor host')

    def test_dead_rescue_confirms_untracked_work_after_a_recent_offer(self):
        import vendorcheckpoint as c
        cp = self.checkpoint()
        v.git(self.wt,'push','-q','origin','HEAD:refs/heads/'+cp.branch)
        (self.wt/'untracked.txt').write_text('unpublished work\n')
        q = v.common.load_source('checkpoint_dead_pin',str(B/'dispatch-queue'))
        self.assertIsNone(q.held_here(str(self.repo),cp.branch),'untracked-only work has no existing held pin')
        cp.state.update(pid=None,turn_pid=None,started=1)
        v.save(self.record,cp.state)
        (cp.gd/cp.cp.WIP_PUSHED).write_text('recent mid-turn offer\n')
        confirmed = c.rescue(self.root)
        self.assertIn((cp.state['session'],str(self.wt),cp.branch),confirmed)
        saved = json.loads(self.record.read_text())['snapshot']
        self.assertTrue(saved['pushed'])
        self.assertEqual(v.git(self.wt,'show',saved['sha']+':untracked.txt'),'unpublished work')

    def test_failed_dead_rescue_confirms_nothing_until_publication_succeeds(self):
        import vendorcheckpoint as c
        cp = self.checkpoint()
        (self.wt/'untracked.txt').write_text('unpublished work\n')
        cp.state.update(pid=None,turn_pid=None,started=1)
        v.save(self.record,cp.state)
        hook = self.root/'origin.git/hooks/pre-receive'
        hook.write_text('#!/bin/sh\nexit 1\n'); hook.chmod(0o755)
        self.assertEqual(c.rescue(self.root),set())
        self.assertFalse(json.loads(self.record.read_text())['snapshot']['pushed'])
        hook.unlink()
        self.assertIn((cp.state['session'],str(self.wt),cp.branch),c.rescue(self.root))

    def test_discard_opt_out_and_ignored_file_restore_guard(self):
        cp = self.checkpoint()
        (self.wt/'new file.txt').write_text('untracked\n')
        cp.snapshot('cut')
        (self.wt/'new file.txt').unlink()
        self.assertIsNone(cp.restore(discard=True))
        self.assertFalse((self.wt/'new file.txt').exists())
        (self.wt/'.gitignore').write_text('new file.txt\n')
        v.git(self.wt,'add','.gitignore'); v.git(self.wt,'commit','-qm','ignore local file')
        # A path staged explicitly despite .gitignore must be saved too.
        cp = self.checkpoint()
        (self.wt/'new file.txt').write_text('saved\n')
        v.git(self.wt,'add','-f','new file.txt'); cp.snapshot('new cut')
        v.git(self.wt,'reset','-q','HEAD','--','new file.txt')
        (self.wt/'new file.txt').write_text('local ignored\n')
        with self.assertRaisesRegex(v.Held,'local file blocks'): cp.restore()
        self.assertEqual((self.wt/'new file.txt').read_text(),'local ignored\n')

    def test_changed_dead_host_preserves_a_successors_snapshot(self):
        import vendorcheckpoint as c
        v.git(self.wt,'push','-q','origin','HEAD:refs/heads/claude/laptop/build')
        cp = self.checkpoint()
        head = v.git(self.wt,'rev-parse','HEAD')
        (self.wt/'f.py').write_text('old host work\n')
        old = cp.snapshot('old host')
        successor = self.root/'successor'
        r = cmd('git','clone','--branch',cp.branch,self.root/'origin.git',successor)
        self.assertEqual(r.returncode,0,r.stderr)
        other = c.Checkpoints(successor,self.checkpoint_cli,{},lambda: None)
        self.assertIn(old['sha'],other.restore())
        (successor/'f.py').write_text('successor work\n')
        newer = other.snapshot('successor')
        self.assertTrue(newer['pushed'],newer)
        (self.wt/'f.py').write_text('changed old host work\n')
        cp.state.update(pid=None,turn_pid=None,started=1)
        cp.state.pop('checkpoint_remote',None)   # older receipts must be protected too
        v.save(self.record,cp.state)
        os.utime(cp.gd/cp.cp.WIP_PUSHED,(1,1))
        c.rescue(self.root)
        saved = json.loads(self.record.read_text())['snapshot']
        self.assertFalse(saved['pushed'],saved)
        self.assertTrue(saved['recovery_pushed'],saved)
        self.assertEqual(cmd('git','--git-dir',self.root/'origin.git','rev-parse',old['ref']).stdout.strip(),newer['sha'])
        self.assertEqual(cmd('git','--git-dir',self.root/'origin.git','rev-parse',saved['recovery_ref']).stdout.strip(),saved['sha'])
        self.assertEqual(v.git(self.wt,'show',saved['recovery_ref']+':f.py'),'changed old host work')
        self.assertEqual(v.git(self.wt,'rev-parse','HEAD'),head)

    def test_a_successor_racing_the_remote_read_is_protected_by_the_lease(self):
        cp = self.checkpoint()
        (self.wt/'f.py').write_text('first snapshot\n')
        old = cp.snapshot('first')
        successor = v.git(self.wt,'commit-tree','HEAD^{tree}','-p','HEAD','-m','fixture: successor')
        publish, raced = cp.cp.publish_wip, []
        def race(*args, **kwargs):
            if not kwargs.get('recovery'):
                self.assertEqual(kwargs['expected'],old['sha'])
                r = cmd('git','--git-dir',self.root/'origin.git','update-ref',old['ref'],successor)
                self.assertEqual(r.returncode,0,r.stderr)
            result = publish(*args,**kwargs)
            if not kwargs.get('recovery'): raced.append(result)
            return result
        # The bare origin needs the successor object before moving its ref.
        v.git(self.wt,'push','-q','origin',successor+':refs/wip/claude/fixture-successor')
        (self.wt/'f.py').write_text('racing old host work\n')
        with patch.object(cp.cp,'publish_wip',side_effect=race):
            saved = cp.snapshot('racing rescue')
        self.assertEqual(raced[0][0],3,raced)
        self.assertFalse(saved['pushed'],saved)
        self.assertTrue(saved['recovery_pushed'],saved)
        self.assertEqual(cmd('git','--git-dir',self.root/'origin.git','rev-parse',old['ref']).stdout.strip(),successor)

    def test_a_legacy_dead_host_without_a_receipt_preserves_unknown_remote_work(self):
        import vendorcheckpoint as c
        cp = self.checkpoint()
        successor = v.git(self.wt,'rev-parse','HEAD')
        v.git(self.wt,'push','-q','origin',successor+':'+cp.cp.wip_ref(cp.branch))
        (self.wt/'f.py').write_text('unrecorded old work\n')
        cp.state.update(pid=None,turn_pid=None,started=1)
        v.save(self.record,cp.state)
        c.rescue(self.root)
        saved = json.loads(self.record.read_text())['snapshot']
        self.assertTrue(saved['recovery_pushed'],saved)
        self.assertFalse(saved['pushed'],saved)
        self.assertEqual(cmd('git','--git-dir',self.root/'origin.git','rev-parse',saved['ref']).stdout.strip(),successor)

    def test_failed_push_is_retried_from_its_local_object_after_a_discard(self):
        import vendorcheckpoint as c
        v.git(self.wt,'push','-q','origin','HEAD:refs/heads/claude/laptop/build')
        cp = self.checkpoint()
        hook = self.root/'origin.git/hooks/pre-receive'
        hook.write_text('#!/bin/sh\nexit 1\n'); hook.chmod(0o755)
        (self.wt/'f.py').write_text('unfinished\n')
        rec = cp.snapshot('cut continuation')
        self.assertFalse(rec['pushed'],rec)
        self.assertEqual(v.git(self.wt,'rev-parse',c.SAVED_REFS+cp.branch),rec['sha'])
        v.git(self.wt,'checkout','--','f.py')
        hook.unlink()
        os.utime(cp.gd/cp.cp.WIP_PUSHED,(1,1))
        cp.state.update(pid=None,turn_pid=None,started=1); v.save(self.record,cp.state)
        c.rescue(self.root)
        saved = json.loads(self.record.read_text())['snapshot']
        self.assertEqual(saved['sha'],rec['sha'])
        self.assertTrue(saved['pushed'],saved)
        self.assertIn(saved['ref']+' at '+saved['sha'],json.loads(self.record.read_text())['end_reason'])

    def test_rename_snapshot_preserves_both_paths_and_counts(self):
        cp = self.checkpoint()
        (self.wt/'f.py').rename(self.wt/'renamed\nfile.py')
        v.git(self.wt,'add','-A')
        rec = cp.snapshot('rename in progress')
        self.assertTrue(rec['pushed'],rec)
        self.assertEqual(rec['files'],2)
        self.assertEqual(v.git(self.wt,'show',rec['sha']+':renamed\nfile.py'),'start')

    def test_staged_deletion_stays_deleted_without_changing_the_index(self):
        cp = self.checkpoint()
        v.git(self.wt,'rm','f.py')
        before = v.git(self.wt,'diff','--cached','--raw')
        rec = cp.snapshot('file deleted mid-turn')
        self.assertTrue(rec['pushed'],rec)
        self.assertNotIn('f.py',v.git(self.wt,'ls-tree','-r','--name-only',rec['sha']).splitlines())
        self.assertEqual(rec['deleted'],1)
        self.assertEqual(v.git(self.wt,'diff','--cached','--raw'),before)

    def test_a_file_becoming_a_directory_never_stages_its_protected_children(self):
        cp = self.checkpoint()
        head = v.git(self.wt,'rev-parse','HEAD')
        (self.wt/'f.py').unlink()
        (self.wt/'f.py').mkdir()
        for rel in ('safe.txt', '.env.live', '_secrets/key'):
            path = self.wt/'f.py'/rel
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_text('unfinished\n')
        saved = cp.snapshot('file became a directory')
        self.assertTrue(saved['pushed'],saved)
        files = v.git(self.wt,'ls-tree','-r','--name-only',saved['sha']).splitlines()
        self.assertIn('f.py/safe.txt',files)
        self.assertFalse(v.codex._fence().leave_names(files),files)
        self.assertEqual(v.git(self.wt,'rev-parse','HEAD'),head)
        self.assertEqual(v.git(self.wt,'diff','--cached','--name-only'),'')
        shutil.rmtree(self.wt/'f.py')
        v.git(self.wt,'checkout','--','f.py')
        self.assertIn(saved['sha'],cp.restore())
        self.assertEqual((self.wt/'f.py/safe.txt').read_text(),'unfinished\n')
        self.assertFalse((self.wt/'f.py/.env.live').exists())
        self.assertFalse((self.wt/'f.py/_secrets').exists())

    def test_a_directory_becoming_a_file_or_link_snapshots_without_following_it(self):
        cp = self.checkpoint()
        folder = self.wt/'folder'
        folder.mkdir()
        (folder/'old.txt').write_text('old\n')
        (self.wt/'.gitignore').write_text('*.ignored\n')
        v.git(self.wt,'add','folder','.gitignore'); v.git(self.wt,'commit','-qm','fixture: tracked directory')
        head = v.git(self.wt,'rev-parse','HEAD')
        target = self.root/'outside'
        target.mkdir()
        (target/'old.txt').write_text('outside worktree\n')
        for kind in ('file','link'):
            with self.subTest(kind=kind):
                shutil.rmtree(folder)
                if kind == 'file':
                    folder.write_text('unfinished\n')
                else:
                    folder.symlink_to(target,target_is_directory=True)
                saved = cp.snapshot('directory became a '+kind)
                self.assertTrue(saved['pushed'],saved)
                files = v.git(self.wt,'ls-tree','-r','--name-only',saved['sha']).splitlines()
                self.assertIn('folder',files)
                self.assertNotIn('folder/old.txt',files)
                self.assertEqual(v.git(self.wt,'show',saved['sha']+':folder'),
                                 'unfinished' if kind == 'file' else str(target))
                self.assertEqual(v.git(self.wt,'rev-parse','HEAD'),head)
                self.assertEqual(v.git(self.wt,'diff','--cached','--name-only'),'')
                folder.unlink()
                v.git(self.wt,'checkout','--','folder')
                (folder/'keep.ignored').write_text('ignored local work\n')
                with self.assertRaisesRegex(v.Held,'local file blocks'): cp.restore()
                self.assertEqual((folder/'keep.ignored').read_text(),'ignored local work\n')
                (folder/'keep.ignored').unlink()
                self.assertIn(saved['sha'],cp.restore())
                self.assertEqual(folder.is_symlink(),kind == 'link')
                self.assertEqual(v.git(self.wt,'rev-parse','HEAD'),head)
                self.assertEqual(v.git(self.wt,'diff','--cached','--name-only'),'')
                folder.unlink()
                v.git(self.wt,'checkout','--','folder')

    def test_an_existing_submodule_is_not_deleted_by_a_snapshot(self):
        cp = self.checkpoint()
        commit = v.git(self.wt,'rev-parse','HEAD')
        (self.wt/'sub').mkdir()
        v.git(self.wt,'update-index','--add','--cacheinfo','160000,'+commit+',sub')
        v.git(self.wt,'commit','-qm','fixture: tracked submodule')
        (self.wt/'f.py').write_text('unfinished\n')
        saved = cp.snapshot('cut with a tracked submodule')
        self.assertTrue(saved['pushed'],saved)
        self.assertTrue(v.git(self.wt,'ls-tree',saved['sha'],'--','sub').startswith('160000 commit '+commit))

    def test_a_first_spaced_snapshot_rechecks_a_racing_offer(self):
        cp = self.checkpoint()
        (self.wt/'f.py').write_text('unfinished\n')
        publish = cp.cp.publish_wip
        def raced(*args, **kwargs):
            self.assertTrue(kwargs['spaced'])
            (cp.gd/cp.cp.WIP_PUSHED).write_text('another offer\n')
            return publish(*args,**kwargs)
        with patch.object(cp.cp,'publish_wip',side_effect=raced):
            saved = cp.snapshot('mid-turn',spaced=True)
        self.assertFalse(saved['pushed'])
        self.assertIn('within PUSH_EVERY',saved['push_note'])
        self.assertNotEqual(cmd('git','--git-dir',self.root/'origin.git','rev-parse','--verify',saved['ref']).returncode,0)

    def test_an_older_snapshot_does_not_restore_over_a_later_curation(self):
        cp = self.checkpoint()
        (self.wt/'f.py').write_text('unfinished\n'); cp.snapshot('old cut')
        v.git(self.wt,'checkout','--','f.py')
        stamp = '@%d +0000' % (time.time()+5)
        r = cmd('git','-C',self.wt,'commit-tree','HEAD^{tree}','-p','main','-m','fixture: later curation',
                env=dict(os.environ,GIT_AUTHOR_DATE=stamp,GIT_COMMITTER_DATE=stamp))
        self.assertEqual(r.returncode,0,r.stderr)
        v.git(self.wt,'update-ref','HEAD',r.stdout.strip())
        self.assertIsNone(cp.restore())
        self.assertEqual((self.wt/'f.py').read_text(),'start\n')
        # never dropped by a clock compare: kept under its recovery ref, and the first prompt names it
        self.assert_recovered(cp,'diverges from the branch')

    def test_a_watcher_taint_reaches_the_launcher_without_more_git(self):
        cp = self.checkpoint()
        cp.cp.PUSH_EVERY = .01
        observed = threading.Event()
        def tainted(*args, **kwargs):
            observed.set()
            raise v.Tainted('fixture: git trust changed')
        import vendorcheckpoint as c
        with patch.object(cp,'snapshot',side_effect=tainted), \
                patch.object(c,'code_trust',wraps=c.code_trust) as trust:
            with self.assertRaises(v.Tainted), cp.during_turn():
                self.assertTrue(observed.wait(5),'the checkpoint watcher never ran')
            self.assertEqual(trust.call_count,1,'after the watcher taints, the launcher runs no more git')

    def test_unreadable_git_trust_is_held_without_any_snapshot_git(self):
        import vendorcheckpoint as c
        cp = self.checkpoint()
        cp.trust = 'fixture baseline'
        with patch.object(c,'code_trust',side_effect=PermissionError('fixture: hook unreadable')) as trust, \
                patch.object(cp,'command') as git:
            with self.assertRaises(v.Tainted): cp.snapshot('mid-turn')
            with self.assertRaises(v.Tainted): cp.snapshot('end')
            self.assertEqual(trust.call_count,1)
            git.assert_not_called()
        cp = self.checkpoint()
        with patch.object(c,'code_trust',side_effect=PermissionError('fixture: hook unreadable')), \
                self.assertRaises(v.Tainted), cp.during_turn():
            self.fail('an unreadable baseline must refuse before starting the CLI')

    def test_requeue_saves_a_snapshot_without_committing_or_rewriting_the_brief(self):
        cp = self.checkpoint()
        state = cp.state
        state.update(pid=None,turn_pid=None,ended=10,ending='requeued by fixture')
        v.save(self.record,state)
        head, brief = v.git(self.wt,'rev-parse','HEAD'), self.brief.read_bytes()
        (self.wt/'f.py').write_text('unfinished\n')
        q = v.common.load_source('checkpoint_requeue',str(B/'dispatch-queue'))
        out = []
        self.assertEqual(q.cut_run(None,state,'laptop','now','by hand',out,record=self.record),head)
        self.assertEqual(v.git(self.wt,'rev-parse','HEAD'),head)
        self.assertEqual(self.brief.read_bytes(),brief)
        self.assertTrue(json.loads(self.record.read_text())['snapshot']['pushed'])
        self.assertIn('no cut-turn commit',out[0])

    def test_requeue_replay_waits_for_the_vendor_snapshot_and_retries_a_failed_push(self):
        cp = self.checkpoint()
        state = cp.state
        state.update(pid=None,turn_pid=None,ended=10,ending='requeued by fixture')
        v.save(self.record,state)
        v.git(self.wt,'push','-q','origin','HEAD:refs/heads/claude/laptop/build')
        (self.wt/'f.py').write_text('unfinished\n')
        head = v.git(self.wt,'rev-parse','HEAD')
        q = v.common.load_source('checkpoint_owed',str(B/'dispatch-queue'))
        op = {'key':'shop/build','hold':{'wt':str(self.wt),'branch':'claude/laptop/build','record':str(self.record),'tip':head}}
        hook = self.root/'origin.git/hooks/pre-receive'
        hook.write_text('#!/bin/sh\nexit 1\n'); hook.chmod(0o755)
        self.assertIn('vendor snapshot is owed',q.hold_waits(op))
        self.assertFalse(json.loads(self.record.read_text())['snapshot']['pushed'])
        hook.unlink()
        self.assertIsNone(q.hold_waits(op))
        self.assertTrue(json.loads(self.record.read_text())['snapshot']['pushed'])
        self.assertEqual(v.git(self.wt,'rev-parse','HEAD'),head)

    def test_a_completed_turn_consumes_its_snapshot_before_curation(self):
        r = self.checkpoint_launch('completed')
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        state = json.loads(self.record.read_text())
        self.assertTrue(state['snapshot']['consumed'],state)
        cp = self.checkpoint()
        side = cmd('git','--git-dir',self.root/'origin.git','show','-s','--format=%B',cp.cp.wip_ref(cp.branch)).stdout
        self.assertNotIn('Regatta-Vendor-Snapshot: 1',side)
        self.assertIsNone(cp.restore(),'a completed and curated build never restores a stale partial turn')

    def adopted_checkpoint(self, keep_receipt=False):
        import vendorcheckpoint as c
        v.git(self.wt,'push','-q','origin','HEAD:refs/heads/claude/laptop/build')
        old = self.checkpoint()
        old.state['turns'] = 7
        (self.wt/'f.py').write_text('adopted unfinished work\n')
        saved = old.snapshot('old host turn seven')
        if not keep_receipt:
            (old.gd/'vendor-snapshot.json').unlink()
        state = dict(session='resumed',branch=old.branch,wt=str(self.wt),mode='vendor',
                     agent=self.checkpoint_cli,turns=0,started=100)
        cp = c.Checkpoints(self.wt,self.checkpoint_cli,state,lambda: v.save(self.record,state))
        self.assertIn(saved['sha'],cp.restore())
        v.git(self.wt,'commit','-qam','fixture: completed adopted work')
        v.git(self.wt,'push','-q','origin','HEAD:refs/heads/'+cp.branch)
        state.update(turns=1,completed_turn=1)
        return cp,saved

    def test_a_short_resumed_turn_retires_its_adopted_snapshot_without_a_receipt(self):
        cp,saved = self.adopted_checkpoint()
        self.assertFalse((cp.gd/'vendor-snapshot.json').exists())
        cp.completed()
        self.assertTrue(cp.state['restored_snapshot']['consumed'])
        self.assertTrue(cp.state['snapshot_completion']['consumed'])
        self.assertEqual(cmd('git','--git-dir',self.root/'origin.git','rev-parse',saved['ref']).stdout.strip(),
                         v.git(self.wt,'rev-parse','HEAD'))

    def test_a_short_resumed_turn_retires_a_receipt_from_another_turn_number(self):
        cp,saved = self.adopted_checkpoint(keep_receipt=True)
        self.assertEqual(cp.receipt()['turn'],7)
        cp.completed()
        self.assertTrue(cp.receipt()['consumed'])
        self.assertTrue(cp.state['restored_snapshot']['consumed'])
        self.assertNotEqual(cmd('git','--git-dir',self.root/'origin.git','rev-parse',saved['ref']).stdout.strip(),saved['sha'])

    def owed_completion(self):
        cp,saved = self.adopted_checkpoint()
        hook = self.root/'origin.git/hooks/pre-receive'
        hook.write_text('#!/bin/sh\nexit 1\n'); hook.chmod(0o755)
        cp.completed()
        self.assertFalse(cp.state['snapshot_completion']['consumed'])
        self.assertFalse(cp.state['restored_snapshot']['consumed'])
        self.assertEqual(cmd('git','--git-dir',self.root/'origin.git','rev-parse',saved['ref']).stdout.strip(),saved['sha'])
        hook.unlink()
        return cp,saved

    def test_clean_finalization_retries_a_failed_completion_publication(self):
        import vendorcheckpoint as c
        cp,saved = self.owed_completion()
        state = json.loads(self.record.read_text())
        state.pop('snapshot_completion')   # the owed completion must survive outside in-memory state too
        resumed = c.Checkpoints(self.wt,self.checkpoint_cli,state,lambda: v.save(self.record,state))
        resumed.snapshot('clean finalization')
        self.assertTrue(resumed.completion()['consumed'])
        self.assertTrue(state['restored_snapshot']['consumed'])
        self.assertEqual(cmd('git','--git-dir',self.root/'origin.git','rev-parse',saved['ref']).stdout.strip(),
                         v.git(self.wt,'rev-parse','HEAD'))

    def test_failed_completion_keeps_its_own_snapshot_unconsumed_until_acknowledged(self):
        cp = self.checkpoint()
        cp.state['turns'] = 1
        (self.wt/'f.py').write_text('finished turn work\n')
        saved = cp.snapshot('mid-turn')
        v.git(self.wt,'commit','-qam','fixture: completed turn')
        v.git(self.wt,'push','-q','origin','HEAD:refs/heads/'+cp.branch)
        cp.state['completed_turn'] = 1
        hook = self.root/'origin.git/hooks/pre-receive'
        hook.write_text('#!/bin/sh\nexit 1\n'); hook.chmod(0o755)
        cp.completed()
        self.assertFalse(cp.receipt().get('consumed'))
        self.assertFalse(cp.completion()['consumed'])
        hook.unlink()
        cp.snapshot('clean finalization')
        self.assertTrue(cp.receipt()['consumed'])
        self.assertTrue(cp.completion()['consumed'])
        self.assertEqual(cmd('git','--git-dir',self.root/'origin.git','rev-parse',saved['ref']).stdout.strip(),
                         v.git(self.wt,'rev-parse','HEAD'))

    def test_rescue_retries_a_failed_completion_publication(self):
        import vendorcheckpoint as c
        cp,saved = self.owed_completion()
        cp.state.update(pid=None,turn_pid=None,ended=200)
        v.save(self.record,cp.state)
        os.utime(cp.gd/cp.cp.WIP_PUSHED,(1,1))
        c.rescue(self.root)
        state = json.loads(self.record.read_text())
        self.assertTrue(state['snapshot_completion']['consumed'])
        self.assertTrue(state['restored_snapshot']['consumed'])
        self.assertEqual(cmd('git','--git-dir',self.root/'origin.git','rev-parse',saved['ref']).stdout.strip(),
                         v.git(self.wt,'rev-parse','HEAD'))

    def test_requeue_waits_for_completion_publication(self):
        import vendorcheckpoint as c
        cp,saved = self.owed_completion()
        hook = self.root/'origin.git/hooks/pre-receive'
        hook.write_text('#!/bin/sh\nexit 1\n'); hook.chmod(0o755)
        cp.state.update(pid=None,turn_pid=None,ended=200,outcome='failed',turns=1,exit=1)
        v.save(self.record,cp.state)
        head = v.git(self.wt,'rev-parse','HEAD')
        with self.assertRaisesRegex(v.Refused,'retirement.*publication is owed'):
            c.requeue(self.record)
        self.assertEqual(cmd('git','--git-dir',self.root/'origin.git','rev-parse',saved['ref']).stdout.strip(),saved['sha'])
        hook.unlink()
        self.assertEqual(c.requeue(self.record),head)
        self.assertTrue(json.loads(self.record.read_text())['snapshot_completion']['consumed'])

    def test_finalization_records_owed_completion_publication(self):
        cp,saved = self.owed_completion()
        hook = self.root/'origin.git/hooks/pre-receive'
        hook.write_text('#!/bin/sh\nexit 1\n'); hook.chmod(0o755)
        self.assertIsNone(cp.attempt('run ended: failed'))
        state = json.loads(self.record.read_text())
        self.assertIn('retirement publication is owed',state['checkpoint_error'])
        self.assertFalse(state['snapshot_completion']['consumed'])
        self.assertEqual(cmd('git','--git-dir',self.root/'origin.git','rev-parse',saved['ref']).stdout.strip(),saved['sha'])
        hook.unlink()
        self.assertIsNone(cp.attempt('dead-worktree rescue'))
        self.assertIsNone(cp.state['checkpoint_error'])
        self.assertTrue(cp.completion()['consumed'])

    def test_completion_retry_never_overwrites_a_successors_snapshot(self):
        cp,saved = self.owed_completion()
        successor = v.git(self.wt,'commit-tree','HEAD^{tree}','-p','HEAD','-m','fixture: successor')
        v.git(self.wt,'push','-q','--force-with-lease='+saved['ref']+':'+saved['sha'],
              'origin',successor+':'+saved['ref'])
        cp.retry_pending(spaced=False)
        self.assertTrue(cp.completion()['superseded'])
        self.assertFalse(cp.completion()['consumed'])
        self.assertEqual(cmd('git','--git-dir',self.root/'origin.git','rev-parse',saved['ref']).stdout.strip(),successor)

    def test_a_refused_restore_grants_no_lease_to_replace_the_refused_snapshot(self):
        import vendorcheckpoint as c
        old = self.checkpoint()
        (self.wt/'f.py').write_text('remote unfinished work\n')
        saved = old.snapshot('remote cut')
        (self.wt/'f.py').write_text('different local work\n')
        state = dict(session='refused-adopter')
        cp = c.Checkpoints(self.wt,self.checkpoint_cli,state,lambda: None)
        with self.assertRaisesRegex(v.Held,'local work differs'): cp.restore()
        self.assertEqual(state['checkpoint_observed'],saved['sha'])
        self.assertEqual(cp.expected_remote(),'')
        kept = cp.snapshot('rescue after refused restoration')
        self.assertFalse(kept['pushed'])
        self.assertTrue(kept['recovery_pushed'])
        self.assertEqual(cmd('git','--git-dir',self.root/'origin.git','rev-parse',saved['ref']).stdout.strip(),saved['sha'])

    def test_discard_observes_and_authorizes_replacement_of_the_remote_snapshot(self):
        import vendorcheckpoint as c
        old = self.checkpoint()
        (self.wt/'f.py').write_text('discarded remote work\n')
        saved = old.snapshot('remote cut')
        v.git(self.wt,'checkout','--','f.py')
        cp = c.Checkpoints(self.wt,self.checkpoint_cli,dict(session='discarder'),lambda: None)
        self.assertIsNone(cp.restore(discard=True))
        self.assertEqual(cp.state['checkpoint_observed'],saved['sha'])
        self.assertEqual(cp.expected_remote(),v.git(self.wt,'rev-parse','HEAD'))
        self.assertEqual((self.wt/'f.py').read_text(),'start\n')
        (self.wt/'f.py').write_text('new work after explicit discard\n')
        replacement = cp.snapshot('replacement work')
        self.assertTrue(replacement['pushed'],replacement)
        self.assertNotIn('recovery_ref',replacement)
        self.assertEqual(cmd('git','--git-dir',self.root/'origin.git','rev-parse',saved['ref']).stdout.strip(),replacement['sha'])

    def test_discard_retires_an_unpublished_local_snapshot(self):
        import vendorcheckpoint as c
        v.git(self.wt,'push','-q','origin','HEAD:refs/heads/claude/laptop/build')
        old = self.checkpoint()
        hook = self.root/'origin.git/hooks/pre-receive'
        hook.write_text('#!/bin/sh\nexit 1\n'); hook.chmod(0o755)
        (self.wt/'f.py').write_text('discarded unfinished work\n')
        saved = old.snapshot('unpublished cut')
        self.assertFalse(saved['pushed'])
        hook.unlink()
        v.git(self.wt,'checkout','--','f.py')
        state = dict(session='discarder',turns=0)
        cp = c.Checkpoints(self.wt,self.checkpoint_cli,state,lambda: v.save(self.record,state))
        self.assertIsNone(cp.restore(discard=True))
        cp.snapshot('clean finalization')
        self.assertTrue(cp.receipt().get('consumed'),'finalization must never re-offer discarded local work')
        self.assertEqual(v.git(self.wt,'rev-parse',c.SAVED_REFS+cp.branch),saved['sha'],
                         'retirement keeps the old local object available for inspection')
        self.assertEqual(cmd('git','--git-dir',self.root/'origin.git','rev-parse',saved['ref']).stdout.strip(),
                         v.git(self.wt,'rev-parse','HEAD'))
        self.assertIsNone(cp.restore())
        self.assertEqual((self.wt/'f.py').read_text(),'start\n')

    def test_discard_publication_must_finish_before_a_new_turn(self):
        import vendorcheckpoint as c
        v.git(self.wt,'push','-q','origin','HEAD:refs/heads/claude/laptop/build')
        old = self.checkpoint()
        (self.wt/'f.py').write_text('discarded remote work\n')
        saved = old.snapshot('published cut')
        v.git(self.wt,'checkout','--','f.py')
        state = dict(session='discarder',turns=0)
        cp = c.Checkpoints(self.wt,self.checkpoint_cli,state,lambda: v.save(self.record,state))
        hook = self.root/'origin.git/hooks/pre-receive'
        hook.write_text('#!/bin/sh\nexit 1\n'); hook.chmod(0o755)
        with self.assertRaisesRegex(v.Refused,'discard.*publication is owed'):
            cp.restore(discard=True)
        self.assertFalse(cp.completion()['consumed'])
        self.assertEqual(cmd('git','--git-dir',self.root/'origin.git','rev-parse',saved['ref']).stdout.strip(),saved['sha'])
        restart = c.Checkpoints(self.wt,self.checkpoint_cli,dict(session='default-restart'),lambda: None)
        with self.assertRaisesRegex(v.Refused,'retirement.*publication is owed'):
            restart.restore()
        self.assertEqual((self.wt/'f.py').read_text(),'start\n')
        hook.unlink()
        state.update(pid=None,turn_pid=None,started=1,mode='vendor',agent=self.checkpoint_cli,
                     wt=str(self.wt),branch=cp.branch)
        v.save(self.record,state)
        os.utime(cp.gd/cp.cp.WIP_PUSHED,(1,1))
        c.rescue(self.root)
        state = json.loads(self.record.read_text())
        self.assertTrue(state['snapshot_completion']['consumed'])
        self.assertEqual(cmd('git','--git-dir',self.root/'origin.git','rev-parse',saved['ref']).stdout.strip(),
                         v.git(self.wt,'rev-parse','HEAD'))
        cp = c.Checkpoints(self.wt,self.checkpoint_cli,state,lambda: v.save(self.record,state))
        self.assertIsNone(cp.restore())
        self.assertEqual((self.wt/'f.py').read_text(),'start\n')

    def test_default_restart_waits_for_an_unpublished_local_discard(self):
        import vendorcheckpoint as c
        v.git(self.wt,'push','-q','origin','HEAD:refs/heads/claude/laptop/build')
        old = self.checkpoint()
        hook = self.root/'origin.git/hooks/pre-receive'
        hook.write_text('#!/bin/sh\nexit 1\n'); hook.chmod(0o755)
        (self.wt/'f.py').write_text('discarded local work\n')
        saved = old.snapshot('unpublished cut')
        self.assertFalse(saved['pushed'])
        v.git(self.wt,'checkout','--','f.py')
        cp = c.Checkpoints(self.wt,self.checkpoint_cli,dict(session='discarder'),lambda: None)
        with self.assertRaises(v.Refused): cp.restore(discard=True)
        restart = c.Checkpoints(self.wt,self.checkpoint_cli,dict(session='default-restart'),lambda: None)
        before = v.git(self.wt,'rev-parse','HEAD'),v.git(self.wt,'diff','--cached','--raw')
        with self.assertRaisesRegex(v.Refused,'retirement.*publication is owed'):
            restart.restore()
        self.assertEqual((self.wt/'f.py').read_text(),'start\n')
        self.assertEqual((v.git(self.wt,'rev-parse','HEAD'),v.git(self.wt,'diff','--cached','--raw')),before)
        hook.unlink()
        self.assertIsNone(restart.restore())
        self.assertTrue(restart.completion()['consumed'])
        self.assertEqual((self.wt/'f.py').read_text(),'start\n')

    def test_a_cut_fix_restores_over_the_launchers_brief_restore_commit(self):
        cp = self.checkpoint()
        (self.wt/'f.py').write_text('unfinished\n')
        saved = cp.snapshot('cut fix turn')
        v.git(self.wt,'checkout','--','f.py')
        with self.brief.open('a') as f: f.write('\nRestored dispatch brief.\n')
        v.git(self.wt,'add',str(self.brief)); v.git(self.wt,'commit','-qm','Docs: restore the dispatch brief for a stopped build')
        branch = v.git(self.wt,'rev-parse','HEAD')
        command = cp.command
        def old_git(*args, **kwargs):
            return b'git version 2.37.1\n' if args == ('version',) else command(*args,**kwargs)
        with patch.object(cp,'command',side_effect=old_git), self.assertRaisesRegex(v.Held,'git 2.38'):
            cp.restore()
        self.assertEqual((self.wt/'f.py').read_text(),'start\n')
        prompt = cp.restore()
        self.assertIn(saved['sha'],prompt)
        self.assertEqual((self.wt/'f.py').read_text(),'unfinished\n')
        self.assertIn('Restored dispatch brief.',self.brief.read_text())
        self.assertEqual(v.git(self.wt,'rev-parse','HEAD'),branch)

    def test_an_unrelated_descendant_keeps_its_work_and_restores_the_snapshot(self):
        cp = self.checkpoint()
        (self.wt/'f.py').write_text('unfinished\n')
        saved = cp.snapshot('cut before another commit')
        v.git(self.wt,'checkout','--','f.py')
        (self.wt/'unrelated.txt').write_text('new committed work\n')
        v.git(self.wt,'add','unrelated.txt'); v.git(self.wt,'commit','-qm','fixture: unrelated descendant')
        head = v.git(self.wt,'rev-parse','HEAD')
        self.assertIn(saved['sha'],cp.restore())
        self.assertEqual((self.wt/'f.py').read_text(),'unfinished\n')
        self.assertEqual((self.wt/'unrelated.txt').read_text(),'new committed work\n')
        self.assertEqual(v.git(self.wt,'rev-parse','HEAD'),head)
        self.assertEqual(v.git(self.wt,'diff','--cached','--name-only'),'')

    def test_an_after_merge_keeps_both_parents_work_and_restores_the_snapshot(self):
        cp = self.checkpoint()
        (self.wt/'f.py').write_text('unfinished\n')
        saved = cp.snapshot('cut before --after')
        v.git(self.wt,'checkout','--','f.py')
        (self.repo/'after.txt').write_text('dependency work\n')
        self.git('add','after.txt'); self.git('commit','-qm','fixture: dependency')
        v.git(self.wt,'merge','--no-ff','-m','fixture: --after merge','main')
        head = v.git(self.wt,'rev-parse','HEAD')
        self.assertEqual(len(v.git(self.wt,'rev-list','--parents','-n','1',head).split()),3)
        self.assertIn(saved['sha'],cp.restore())
        self.assertEqual((self.wt/'f.py').read_text(),'unfinished\n')
        self.assertEqual((self.wt/'after.txt').read_text(),'dependency work\n')
        self.assertEqual(v.git(self.wt,'rev-parse','HEAD'),head)

    def test_a_conflicting_descendant_holds_without_changing_its_work(self):
        cp = self.checkpoint()
        (self.wt/'f.py').write_text('unfinished\n')
        cp.snapshot('cut before conflict')
        (self.wt/'f.py').write_text('different committed work\n')
        v.git(self.wt,'commit','-qam','fixture: conflicting descendant')
        head = v.git(self.wt,'rev-parse','HEAD')
        self.assertIsNone(cp.restore(),'no hold: a conflicting snapshot goes to its recovery ref')
        self.assertEqual((self.wt/'f.py').read_text(),'different committed work\n')
        self.assertEqual(v.git(self.wt,'rev-parse','HEAD'),head)
        self.assertEqual(v.git(self.wt,'status','--porcelain'),'')
        self.assert_recovered(cp,'conflicts with the advanced branch')

    def test_incorporated_saved_changes_are_skipped_even_with_other_committed_work(self):
        cp = self.checkpoint()
        (self.wt/'f.py').write_text('unfinished\n')
        saved = cp.snapshot('cut before incorporation')
        v.git(self.wt,'commit','-qam','fixture: incorporates saved change')
        (self.wt/'unrelated.txt').write_text('new committed work\n')
        v.git(self.wt,'add','unrelated.txt'); v.git(self.wt,'commit','-qm','fixture: other work')
        with patch.object(cp,'restore_tree') as restore:
            self.assertIsNone(cp.restore())
        restore.assert_not_called()
        self.finish_incorporated_snapshot(cp,saved)

    def finish_incorporated_snapshot(self, cp, saved):
        self.assertEqual(cp.state['restored_snapshot']['sha'],saved['sha'])
        v.git(self.wt,'push','-q','origin','HEAD:refs/heads/'+cp.branch)
        cp.state.update(turns=1,completed_turn=1)
        cp.completed()
        cp.snapshot('clean finalization')
        self.assertTrue(cp.receipt()['consumed'])
        side = cmd('git','--git-dir',self.root/'origin.git','show','-s','--format=%B',saved['ref']).stdout
        self.assertNotIn('Regatta-Vendor-Snapshot: 1',side)

    def test_matching_tree_adopts_its_snapshot_for_retirement(self):
        cp = self.checkpoint()
        (self.wt/'f.py').write_text('incorporated work\n')
        saved = cp.snapshot('cut before incorporation')
        v.git(self.wt,'commit','-qam','fixture: incorporates saved tree')
        v.git(self.wt,'push','-q','origin','HEAD:refs/heads/'+cp.branch)
        self.assertIsNone(cp.restore())
        self.finish_incorporated_snapshot(cp,saved)

    def test_sweep_calls_rescue_before_claiming_and_still_tends_on_refusal(self):
        q = v.common.load_source('checkpoint_queue',str(B/'dispatch-queue'))
        calls = []
        with patch.object(q,'primary_ff_soon'), patch.object(q,'vendor_tend',side_effect=lambda: calls.append('rescue')), \
                patch.object(q,'_sweep',side_effect=lambda *args,**kwargs: calls.append('claim') or 0), \
                patch.object(q,'words_tend'), patch.object(q,'rotation_tend'):
            self.assertEqual(q.cmd_sweep(None,None),0)
        self.assertEqual(calls,['rescue','claim'])

    def test_rescue_refuses_a_stale_builder_registry(self):
        import vendorcheckpoint as cp
        q = v.common.load_source('checkpoint_registry',str(B/'dispatch-queue'))
        rc = SimpleNamespace(builder_refresh=lambda: ('waiting','registry copy unreadable'))
        with patch.object(q,'rc_mod',return_value=rc), patch.object(q,'event') as event, patch.object(cp,'rescue') as rescue:
            q.vendor_tend()
        rescue.assert_not_called()
        self.assertIn('not current',event.call_args.kwargs['why'])


    # ---- the landing review's fix round (2026-12-04) ----

    def assert_recovered(self, cp, why):
        rec = cp.state['snapshot_recovery']
        self.assertIn(why, rec['why'])
        self.assertTrue(rec['pushed'], rec)
        self.assertEqual(rec['ref'], 'refs/wip/claude/recovery-' + rec['sha'])
        self.assertEqual(cmd('git','--git-dir',self.root/'origin.git','rev-parse',rec['ref']).stdout.strip(), rec['sha'])
        self.assertEqual(json.loads(self.record.read_text())['snapshot_recovery']['ref'], rec['ref'])
        self.assertIn(rec['ref'], cp.recovery_note())
        return rec

    def test_a_hook_planted_during_the_turn_never_runs(self):
        r = self.checkpoint_launch('plant')
        state = json.loads(self.record.read_text())
        self.assertFalse((self.root/'proof').exists(), 'a planted hook ran: ' + (self.root/'proof').read_text()
                         if (self.root/'proof').exists() else '')
        self.assertTrue(state['checkpoint_unsafe'], state)
        side = cmd('git','--git-dir',self.root/'origin.git','rev-parse','--verify','refs/wip/claude/laptop/build')
        self.assertNotEqual(side.returncode, 0, 'a tainted turn published its snapshot: ' + r.stdout)

    def test_live_turn_plumbing_runs_no_hook_filter_or_signer(self):
        # the trust check passed, then the turn planted code in the git dir: the snapshot's own git still runs none of it
        import vendorcheckpoint as c
        cp = self.checkpoint()
        common = Path(v.git(self.wt,'rev-parse','--path-format=absolute','--git-common-dir'))
        marker = self.root/'ran'
        for name in ('reference-transaction','post-index-change','pre-push','post-commit'):
            hook = common/'hooks'/name
            hook.parent.mkdir(parents=True,exist_ok=True)
            hook.write_text('#!/bin/sh\necho %s >> "%s"\n' % (name, marker)); hook.chmod(0o755)
        signer = self.root/'signer'
        signer.write_text('#!/bin/sh\necho gpg >> "%s"\nexit 1\n' % marker); signer.chmod(0o755)
        for key, value in (('filter.planted.clean','sh -c "echo filter >> %s; cat"' % marker),
                           ('filter.planted.required','true'),('commit.gpgSign','true'),('gpg.program',str(signer))):
            v.git(self.wt,'config',key,value)
        (self.wt/'.gitattributes').write_text('* filter=planted\n')
        (self.wt/'f.py').write_text('unfinished\n')
        (self.wt/'linked').symlink_to('f.py')
        cp.trust = c.code_trust(self.wt)
        cp.in_turn = True
        with patch.object(c,'code_trust',return_value=cp.trust):
            rec = cp.snapshot('mid-turn',local=True)
        self.assertFalse(marker.exists(), marker.read_text() if marker.exists() else '')
        self.assertFalse(rec['pushed'])
        self.assertEqual(v.git(self.wt,'rev-parse',c.SAVED_REFS+cp.branch),rec['sha'])
        self.assertEqual(v.git(self.wt,'show',rec['sha']+':f.py'),'unfinished')
        self.assertTrue(v.git(self.wt,'ls-tree',rec['sha'],'--','linked').startswith('120000 '))
        side = cmd('git','--git-dir',self.root/'origin.git','rev-parse','--verify',rec['ref'])
        self.assertNotEqual(side.returncode,0,'a live turn snapshot is never pushed')

    def test_a_sibling_branch_write_mid_turn_does_not_taint_but_a_hook_does(self):
        cp = self.checkpoint()
        common = Path(v.git(self.wt,'rev-parse','--path-format=absolute','--git-common-dir'))
        with cp.during_turn():
            v.git(self.repo,'config','branch.claude/laptop/other.remote','origin')   # a sibling's push -u
            v.git(self.repo,'config','branch.claude/laptop/other.merge','refs/heads/claude/laptop/other')
            cp.trusted()
        self.assertFalse(cp.tainted)
        # outside a live turn, another process's change to a code key is adopted, never the turn's
        v.git(self.repo,'config','merge.fixture.driver','true %A')
        cp.trusted()
        self.assertEqual(cp.state['checkpoint_trust'],cp.trust)
        with self.assertRaises(v.Tainted), cp.during_turn():
            hook = common/'hooks/pre-push'
            hook.parent.mkdir(parents=True,exist_ok=True)
            hook.write_text('#!/bin/sh\nexit 0\n'); hook.chmod(0o755)

    def test_planted_command_config_keys_taint_a_turn(self):
        import vendorcheckpoint as c
        common = Path(v.git(self.wt,'rev-parse','--path-format=absolute','--git-common-dir'))
        own = Path(v.git(self.wt,'rev-parse','--path-format=absolute','--absolute-git-dir'))
        cfg = common/'config'
        orig_cfg = cfg.read_bytes()
        for key, value in (
            ('alias.x', '!cmd'),
            ('pager.log', 'cmd'),
            ('interactive.diffFilter', 'cmd'),
            ('mergetool.t.cmd', 'cmd'),
            ('trailer.k.cmd', 'cmd'),
            ('submodule.s.update', '!cmd'),
            ('difftool.t.cmd', 'cmd'),
            ('gc.recentObjectsHook', 'cmd'),
            ('future.addedLater', 'cmd'),
            ('branch.claude/laptop/other.remote', '/tmp/elsewhere.git'),
            ('branch.claude/laptop/other.merge', 'refs/tags/v1'),
            ('branch.claude/laptop/other.pushRemote', 'origin'),
            ('branch.claude/laptop/other.rebase', 'interactive'),
            ('branch.claude/laptop/other.mergeOptions', '--no-ff'),
            ('branch.claude/laptop/other.rebase', 'merges'),
            ('branch.claude/laptop/other.remote', '.'),
            ('branch.claude/laptop/other.merge', 'refs/heads/main'),
            ('branch.claude/laptop/build.merge', 'refs/heads/main'),
            ('branch.claude/laptop/build.remote', 'elsewhere'),
            ('branch.autoSetupMerge', 'always'),
        ):
            with self.subTest(key=key):
                cp = self.checkpoint()
                before = c.code_trust(self.wt)
                try:
                    with self.assertRaises(v.Tainted), cp.during_turn():
                        v.git(self.repo,'config',key,value)
                    self.assertNotEqual(c.code_trust(self.wt),before)
                finally:
                    cfg.write_bytes(orig_cfg)
        # harmless tracking writes and editor notes on a sibling (dotted too) or the turn's own branch leave trust steady
        cp = self.checkpoint()
        before = c.code_trust(self.wt)
        try:
            with cp.during_turn():
                for name in ('claude/laptop/sib', 'claude/laptop/sib.v2', cp.branch):
                    v.git(self.repo,'config','branch.%s.remote' % name,'origin')
                    v.git(self.repo,'config','branch.%s.merge' % name,'refs/heads/%s' % name)
                    v.git(self.repo,'config','branch.%s.rebase' % name,'true')   # git's autoSetupRebase
                    for note in ('vscode-merge-base','github-pr-owner-number','github-pr-base-branch','gh-merge-base'):
                        v.git(self.repo,'config','branch.%s.%s' % (name,note),'origin/main')
                cfg.write_bytes(cfg.read_bytes()+b'\n# harmless comment\n')
                cp.trusted()
            self.assertFalse(cp.tainted)
            self.assertEqual(c.code_trust(self.wt),before)
        finally:
            cfg.write_bytes(orig_cfg)
        # worktree config files, included files (active and inactive includeIf), a broken config and a symlink swap taint
        for wt_cfg in (own/'config.worktree', own/'config'):
            cp = self.checkpoint()
            try:
                with self.assertRaises(v.Tainted), cp.during_turn():
                    wt_cfg.write_text('[alias]\n\tx = !cmd\n')
            finally:
                wt_cfg.unlink(missing_ok=True)
        inc_dir = common/'sub'
        inc_dir.mkdir(exist_ok=True)
        inc_active = inc_dir/'active.cfg'
        inc_inactive = inc_dir/'main-only.cfg'
        hooks_from_inc = self.root/'inc-hooks'
        hooks_from_inc.mkdir()
        try:
            inc_active.write_text('[core]\n\thooksPath = %s\n[includeIf "onbranch:main"]\n\tpath = main-only.cfg\n' % hooks_from_inc)
            inc_inactive.write_text('[user]\n\tname = a\n')
            v.git(self.repo,'config','include.path','sub/active.cfg')
            cp = self.checkpoint()
            with self.assertRaises(v.Tainted), cp.during_turn():
                inc_inactive.write_text('[alias]\n\tx = !cmd\n')
            cp = self.checkpoint()
            with self.assertRaises(v.Tainted), cp.during_turn():
                hook = hooks_from_inc/'pre-push'
                hook.write_text('#!/bin/sh\nexit 0\n'); hook.chmod(0o755)
        finally:
            cfg.write_bytes(orig_cfg)
            shutil.rmtree(inc_dir,ignore_errors=True)
            shutil.rmtree(hooks_from_inc,ignore_errors=True)
        cfg_copy = common/'config.copy'
        cfg_copy.write_bytes(orig_cfg)
        try:
            cp = self.checkpoint()
            with self.assertRaises(v.Tainted), cp.during_turn():
                cfg.unlink(); cfg.symlink_to(cfg_copy)
        finally:
            cfg.unlink(missing_ok=True); cfg.write_bytes(orig_cfg); cfg_copy.unlink(missing_ok=True)
        try:
            cp = self.checkpoint()
            with self.assertRaises(v.Tainted), cp.during_turn():
                cfg.write_bytes(orig_cfg+b'\n[broken\n')
        finally:
            cfg.write_bytes(orig_cfg)
        # a config that is already a link (git-new-workdir): a key planted through it taints, its target read as git does
        try:
            cfg.unlink(); cfg_copy.write_bytes(orig_cfg); cfg.symlink_to(cfg_copy)
            cp = self.checkpoint()
            before = c.code_trust(self.wt)
            with self.assertRaises(v.Tainted), cp.during_turn():
                v.git(self.repo,'config','alias.x','!cmd')
            self.assertTrue(cfg.is_symlink())
            self.assertNotEqual(c.code_trust(self.wt),before)
        finally:
            cfg.unlink(missing_ok=True); cfg.write_bytes(orig_cfg); cfg_copy.unlink(missing_ok=True)

    def test_a_run_recorded_before_the_v2_digest_is_judged_by_its_own_reading(self):
        import vendorcheckpoint as c
        cp = self.checkpoint()
        with cp.during_turn():
            (self.wt/'f.py').write_text('unfinished\n')
        self.assertTrue(cp.state['checkpoint_trust'].startswith(c.TRUST_V2))
        legacy = c.code_trust(self.wt,legacy=True)
        self.assertFalse(legacy.startswith(c.TRUST_V2))
        cp.state.update(pid=None,turn_pid=None,started=1,checkpoint_trust=legacy); v.save(self.record,cp.state)
        key = (cp.state['session'],str(self.wt),cp.branch)
        self.assertIn(key,c.rescue(self.root))
        hook = Path(v.git(self.wt,'rev-parse','--path-format=absolute','--git-common-dir'))/'hooks/pre-push'
        hook.parent.mkdir(parents=True,exist_ok=True)
        hook.write_text('#!/bin/sh\nexit 0\n'); hook.chmod(0o755)
        (self.wt/'f.py').write_text('changed after the run\n')
        rescued = c.rescue(self.root)
        self.assertNotIn(key,rescued)
        self.assertIn('changed since the run',rescued.why[key])

    def test_rescue_compares_against_the_runs_last_check_not_its_turn_start(self):
        import vendorcheckpoint as c
        cp = self.checkpoint()
        with cp.during_turn():
            (self.wt/'f.py').write_text('unfinished\n')
        v.git(self.repo,'config','branch.claude/laptop/other.remote','origin')   # hours later, a sibling's push -u
        cp.state.update(pid=None,turn_pid=None,started=1); v.save(self.record,cp.state)
        key = (cp.state['session'],str(self.wt),cp.branch)
        self.assertIn(key,c.rescue(self.root))
        hook = Path(v.git(self.wt,'rev-parse','--path-format=absolute','--git-common-dir'))/'hooks/pre-push'
        hook.parent.mkdir(parents=True,exist_ok=True)
        hook.write_text('#!/bin/sh\nexit 0\n'); hook.chmod(0o755)
        (self.wt/'f.py').write_text('changed after the run\n')
        rescued = c.rescue(self.root)
        self.assertNotIn(key,rescued)
        self.assertIn('changed since the run',rescued.why[key])

    def test_rescue_and_requeue_refuse_a_record_without_a_trust_digest(self):
        import vendorcheckpoint as c
        cp = self.checkpoint()
        (self.wt/'f.py').write_text('unfinished\n')
        key = (cp.state['session'],str(self.wt),cp.branch)
        state = {k: val for k, val in cp.state.items() if k != 'checkpoint_trust'}
        state.update(pid=None,turn_pid=None,started=1,ended=10,checkpoint_error='fixture: final snapshot failed')
        v.save(self.record,state)
        rescued = c.rescue(self.root)
        self.assertNotIn(key,rescued)
        self.assertIn('no git trust digest',rescued.why[key])
        with self.assertRaisesRegex(v.Held,'no git trust digest'):
            c.requeue(self.record)
        side = cmd('git','--git-dir',self.root/'origin.git','rev-parse','--verify','refs/wip/claude/laptop/build')
        self.assertNotEqual(side.returncode,0)

    def test_rescue_skips_a_pre_feature_record_and_a_taint_hold(self):
        import vendorcheckpoint as c
        cp = self.checkpoint()
        (self.wt/'f.py').write_text('unfinished\n')
        key = (cp.state['session'],str(self.wt),cp.branch)
        old = {k: val for k, val in cp.state.items() if k not in ('checkpoint_trust','completed_turn')}
        old.update(pid=None,turn_pid=None,started=1)
        v.save(self.record,old)
        rescued = c.rescue(self.root)
        self.assertNotIn(key,rescued)
        self.assertIn('before vendor checkpoints',rescued.why[key])
        held = dict(cp.state,pid=None,turn_pid=None,started=1,ended=10,outcome='held',
                    end_reason='held: an agy turn changed the git dir\'s config or hooks',checkpoint_error='x')
        v.save(self.record,held)
        rescued = c.rescue(self.root)
        self.assertNotIn(key,rescued)
        self.assertIn('unsafe worktree',rescued.why[key])
        with self.assertRaisesRegex(v.Held,'unsafe worktree'):
            c.requeue(self.record)
        side = cmd('git','--git-dir',self.root/'origin.git','rev-parse','--verify','refs/wip/claude/laptop/build')
        self.assertNotEqual(side.returncode,0)

    def test_a_gone_worktree_confirms_and_a_settled_end_is_never_resnapshot(self):
        import vendorcheckpoint as c
        cp = self.checkpoint()
        key = (cp.state['session'],str(self.wt),cp.branch)
        (self.wt/'f.py').write_text('unfinished\n')
        cp.state.update(pid=None,turn_pid=None,started=1,ended=10,outcome='failed')
        cp.attempt('run ended: failed')
        self.assertTrue(cp.state['snapshot']['pushed'])
        v.save(self.record,cp.state)
        before = self.record.read_bytes()
        with patch.object(c.Checkpoints,'attempt',side_effect=AssertionError('re-snapshot of a settled end')):
            self.assertIn(key,c.rescue(self.root))
            self.assertIn(key,c.rescue(self.root))
        self.assertEqual(self.record.read_bytes(),before,'nothing changed: nothing written')
        gone = dict(cp.state,wt=str(self.root/'removed-worktree'),ended=None,snapshot=None)
        v.save(self.record,gone)
        self.assertIn((gone['session'],gone['wt'],gone['branch']),c.rescue(self.root))

    def test_a_dead_worktree_rescued_once_is_skipped_while_unchanged(self):
        import vendorcheckpoint as c
        cp = self.checkpoint()
        key = (cp.state['session'],str(self.wt),cp.branch)
        (self.wt/'f.py').write_text('unfinished\n')
        cp.state.update(pid=None,turn_pid=None,started=1); v.save(self.record,cp.state)
        self.assertIn(key,c.rescue(self.root))
        first = json.loads(self.record.read_text())
        self.assertTrue(first['snapshot']['pushed'])
        self.assertTrue(first['rescue_fingerprint'])
        with patch.object(c.Checkpoints,'attempt',side_effect=AssertionError('re-snapshot of an unchanged worktree')):
            self.assertIn(key,c.rescue(self.root))
        time.sleep(.01)
        (self.wt/'f.py').write_text('changed unfinished\n')
        self.assertIn(key,c.rescue(self.root))
        self.assertNotEqual(json.loads(self.record.read_text())['snapshot']['sha'],first['snapshot']['sha'])

    def test_rescue_writes_only_its_own_keys_over_a_later_writer(self):
        import vendorcheckpoint as c
        cp = self.checkpoint()
        (self.wt/'f.py').write_text('unfinished\n')
        cp.state.update(pid=None,turn_pid=None,started=1,end_reason='vendor run died'); v.save(self.record,cp.state)
        real = c.Checkpoints.attempt
        def later_writer(self_cp, *args, **kwargs):
            d = json.loads(record.read_text())
            d.update(handover='fixture: a later --handover', end_reason='requeued by fixture: REQUEUED')
            v.save(record,d)
            return real(self_cp,*args,**kwargs)
        record = self.record
        with patch.object(c.Checkpoints,'attempt',autospec=True,side_effect=later_writer):
            c.rescue(self.root)
        d = json.loads(self.record.read_text())
        self.assertEqual(d['handover'],'fixture: a later --handover')
        self.assertTrue(d['end_reason'].startswith('requeued by fixture: REQUEUED; snapshot refs/wip/'),d['end_reason'])
        self.assertTrue(d['snapshot']['pushed'])

    def test_a_setext_heading_is_no_conflict_marker(self):
        cp = self.checkpoint()
        (self.wt/'README.md').write_text('Title\n=======\n\nSection\n-------\n')
        rec = cp.snapshot('markdown heading')
        self.assertTrue(rec['pushed'],rec)
        (self.wt/'f.py').write_text('<<<<<<< ours\na\n=======\nb\n>>>>>>> theirs\n')
        with self.assertRaisesRegex(v.Refused,'conflict markers in f.py'): cp.snapshot('real conflict')

    def test_a_divergent_snapshot_is_recovered_and_the_build_starts_from_the_tip(self):
        cp = self.checkpoint()
        (self.wt/'f.py').write_text('unfinished\n')
        saved = cp.snapshot('old cut')
        v.git(self.wt,'checkout','--','f.py')
        # an older snapshot time than the curation's, as another host's clock may give: still kept, never dropped
        r = cmd('git','-C',self.wt,'commit-tree','HEAD^{tree}','-p','main','-m','fixture: rewritten branch',
                env=dict(os.environ,GIT_AUTHOR_DATE='@1000000000 +0000',GIT_COMMITTER_DATE='@1000000000 +0000'))
        self.assertEqual(r.returncode,0,r.stderr)
        v.git(self.wt,'update-ref','HEAD',r.stdout.strip())
        head = v.git(self.wt,'rev-parse','HEAD')
        self.assertIsNone(cp.restore())
        self.assertEqual(v.git(self.wt,'rev-parse','HEAD'),head)
        self.assertEqual((self.wt/'f.py').read_text(),'start\n')
        rec = self.assert_recovered(cp,'diverges from the branch')
        self.assertEqual(rec['sha'],saved['sha'])
        self.assertEqual(cp.expected_remote(),saved['sha'],'its published copy may be replaced once kept')
        again = self.checkpoint()   # a second start meets the same snapshot: its recovery ref is already on origin
        self.assertIsNone(again.restore())
        self.assertTrue(again.state['snapshot_recovery']['pushed'],again.state['snapshot_recovery'])

    def test_a_cut_continuation_is_retired_at_a_clean_end_and_never_restored(self):
        import vendorcheckpoint as c
        cp = self.checkpoint()
        v.git(self.wt,'push','-q','origin','HEAD:refs/heads/'+cp.branch)
        cp.state.update(turns=2,completed_turn=1)
        (self.wt/'f.py').write_text('half-done continuation\n')
        saved = cp.discarded(cp.snapshot('cut continuation',fresh=True))
        self.assertTrue(saved['pushed'])
        v.git(self.wt,'checkout','--','f.py')   # discard_continuation's reset
        head = v.git(self.wt,'rev-parse','HEAD')
        cp.completed()
        self.assertTrue(cp.receipt()['consumed'])
        self.assertEqual(cmd('git','--git-dir',self.root/'origin.git','rev-parse',saved['ref']).stdout.strip(),head)
        recovery = 'refs/wip/claude/recovery-'+saved['sha']
        self.assertEqual(cmd('git','--git-dir',self.root/'origin.git','rev-parse',recovery).stdout.strip(),saved['sha'])
        nxt = c.Checkpoints(self.wt,self.checkpoint_cli,dict(session='next build'),lambda: None)
        self.assertIsNone(nxt.restore())
        self.assertEqual((self.wt/'f.py').read_text(),'start\n')

    def test_another_host_never_restores_a_cut_continuation_left_on_the_side_ref(self):
        import vendorcheckpoint as c
        cp = self.checkpoint()
        (self.wt/'f.py').write_text('half-done continuation\n')
        saved = cp.snapshot('cut continuation',fresh=True)   # the launcher died before its clean end retired it
        v.git(self.wt,'checkout','--','f.py')
        (cp.gd/'vendor-snapshot.json').unlink()
        nxt = c.Checkpoints(self.wt,self.checkpoint_cli,dict(session='other host'),lambda: None)
        self.assertIsNone(nxt.restore())
        self.assertEqual((self.wt/'f.py').read_text(),'start\n')
        self.assertEqual(nxt.state['snapshot_recovery']['sha'],saved['sha'])
        self.assertIn('cut continuation',nxt.recovery_note())

    def test_a_signal_during_completion_stops_the_run(self):
        cp,saved = self.adopted_checkpoint()
        with patch.object(cp.cp,'publish_wip',side_effect=v.Refused('launcher stopped by signal 15')):
            with self.assertRaisesRegex(v.Refused,'launcher stopped by signal 15'):
                cp.completed()
        with patch.object(cp,'snapshot',side_effect=v.Refused('launcher stopped by signal 15')):
            with self.assertRaisesRegex(v.Refused,'launcher stopped by signal 15'):
                cp.attempt('run ended: failed')

    def test_every_state_write_holds_the_launchers_lock(self):
        import vendorcheckpoint as c
        lock = threading.RLock()
        state = json.loads(self.record.read_text())
        state.update(branch='claude/laptop/build',wt=str(self.wt),mode='vendor',agent=self.checkpoint_cli,turns=1)
        saves = []
        def save():
            self.assertTrue(lock._is_owned(),'a save outside the state lock')
            saves.append(json.dumps(state))
        cp = c.Checkpoints(self.wt,self.checkpoint_cli,state,save,lock=lock)
        (self.wt/'f.py').write_text('unfinished\n')
        with cp.during_turn():
            cp.snapshot('mid-turn',local=True)
        cp.attempt('run ended: failed')
        self.assertGreater(len(saves),3)

    def test_a_restart_with_owed_retirement_is_held_on_this_host(self):
        import vendorcheckpoint as c
        cp,saved = self.owed_completion()
        hook = self.root/'origin.git/hooks/pre-receive'
        hook.write_text('#!/bin/sh\nexit 1\n'); hook.chmod(0o755)
        restart = c.Checkpoints(self.wt,self.checkpoint_cli,dict(session='restart'),lambda: None)
        with self.assertRaisesRegex(v.Held,'retirement publication is owed'):
            restart.restore()

    def test_a_superseded_completion_consumes_its_snapshot_for_good(self):
        cp = self.checkpoint()
        v.git(self.wt,'push','-q','origin','HEAD:refs/heads/'+cp.branch)
        cp.state['turns'] = 1
        hook = self.root/'origin.git/hooks/pre-receive'
        hook.write_text('#!/bin/sh\nexit 1\n'); hook.chmod(0o755)
        (self.wt/'f.py').write_text('finished turn work\n')
        saved = cp.snapshot('mid-turn')
        self.assertFalse(saved['pushed'])
        v.git(self.wt,'commit','-qam','fixture: completed turn')
        cp.state['completed_turn'] = 1
        cp.completed()
        self.assertFalse(cp.completion()['consumed'])
        hook.unlink()
        successor = v.git(self.wt,'commit-tree','HEAD^{tree}','-p','HEAD','-m','fixture: successor')
        v.git(self.wt,'push','-q','origin',successor+':'+saved['ref'])
        cp.retry_pending(spaced=False)
        self.assertTrue(cp.completion()['superseded'])
        self.assertTrue(cp.receipt()['consumed'])
        with patch.object(cp,'offer',side_effect=AssertionError('re-offered a superseded snapshot')):
            cp.retry_pending(spaced=False)
        self.assertEqual(cmd('git','--git-dir',self.root/'origin.git','rev-parse',saved['ref']).stdout.strip(),successor)

    def test_rescue_runs_on_a_registry_the_sweep_just_refreshed(self):
        import vendorcheckpoint as cp
        q = v.common.load_source('checkpoint_registry_made',str(B/'dispatch-queue'))
        rc = SimpleNamespace(builder_refresh=lambda: ('made','the registry copy refreshed from the owner\'s publication'))
        with patch.object(q,'rc_mod',return_value=rc), patch.object(q,'event'), \
                patch.object(cp,'rescue',return_value=cp.Rescued()) as rescue:
            q.vendor_tend()
        rescue.assert_called_once()


class CodexCheckpointTests(CheckpointCases, unittest.TestCase):
    checkpoint_cli = 'codex'
    setUpClass = classmethod(VendorTests.setUpClass.__func__)
    setUp = VendorTests.setUp


class AntigravityCheckpointTests(CheckpointCases, unittest.TestCase):
    checkpoint_cli = 'antigravity'
    platform = 'darwin'
    setUpClass = classmethod(AntigravityTests.setUpClass.__func__)
    setUp = AntigravityTests.setUp


class StandsPreflightTests(unittest.TestCase):
    """run-vendor's two Claude-only reads (build-cap-park's D1 asked for the park one): a Redesign? hit
    (build-review hit) or a Cap park item other than answered A declines a vendor draw."""

    @classmethod
    def setUpClass(cls):
        cls.rv = importlib.machinery.SourceFileLoader("stands_fixture_rv", str(B / "run-vendor")).load_module()

    def judged(self, fn, rc, verb, out=None):
        seen = []

        def run(argv, **kw):
            seen.append(argv)
            return SimpleNamespace(returncode=rc, stdout=out if out is not None else "abcdef1234567\n" if rc == 0 else "",
                                   stderr="why %d" % rc)
        with patch.object(self.rv.subprocess, "run", side_effect=run):
            why = fn(str(T))
        self.assertEqual(seen[-1][-1], str(T))
        self.assertIn(verb, seen[-1])
        if verb == "parked":   # a read only: a pre-flight writes no taken record and syncs no round ref
            self.assertIn("--read", seen[-1])
            self.assertIn("--vendor", seen[-1])
        return why

    def test_a_cap_park_item_declines_a_vendor_draw(self):
        self.assertIsNone(self.judged(self.rv.parked_stands, 0, "parked"))   # validated A
        stands = self.judged(self.rv.parked_stands, 2, "parked", out=self.rv.PARKED_STANDS + "\n")
        self.assertIn("a Cap park item stands", stands)
        self.assertIn("exit 2", stands)
        self.assertIsNone(self.judged(self.rv.parked_stands, 3, "parked"))

    def test_a_parked_read_that_judged_nothing_is_no_cap_park_item(self):
        # a crash (1), and an exit 2 without build-review's own line (where()'s "no git checkout", an argparse error):
        # still exit 3's opposite, a Claude run judges it, but in words dispatch keeps an arm fault while a draw stands
        for rc in (1, 2):
            with self.subTest(rc=rc):
                why = self.judged(self.rv.parked_stands, rc, "parked")
                self.assertIn("could not judge (exit %d: why %d)" % (rc, rc), why.replace("the branch ", ""))
                self.assertNotIn("Cap park item stands", why)

    def test_the_stands_line_is_build_reviews_own(self):
        br = v.common.load_source("stands_fixture_br", B / "build-review")
        self.assertEqual(self.rv.PARKED_STANDS, br.PARKED_STANDS)

    def test_a_parked_read_of_no_checkout_judges_nothing(self):
        # the real build-review: where() exits 2 before the parked verb, with no stands line
        bare = Path(tempfile.mkdtemp(dir=T))
        with patch.dict(os.environ, {"GIT_CEILING_DIRECTORIES": str(bare.parent)}):
            r = subprocess.run([sys.executable, str(B / "build-review"), "parked", "--read", str(bare)],
                               capture_output=True, text=True, timeout=60)
            why = self.rv.parked_stands(str(bare))
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertNotIn(self.rv.PARKED_STANDS, r.stdout)
        self.assertIn("could not judge the branch (exit 2: build-review: %s is no git checkout)" % bare, why)

    def test_a_redesign_hit_declines_a_vendor_draw(self):
        self.assertIn("abcdef123", self.judged(self.rv.redesign_stands, 0, "hit"))
        self.assertIn("could not judge", self.judged(self.rv.redesign_stands, 2, "hit"))
        self.assertIsNone(self.judged(self.rv.redesign_stands, 3, "hit"))


class ResearchWallTests(unittest.TestCase):
    def setUp(self):
        self.fence = v.codex._fence()
        self.patch = patch.object(v.codex, "_fence", return_value=self.fence)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.rows = ['-c', 'default_permissions="regatta-fence"', '-c', 'approval_policy="never"']

    def test_vendor_argv_keeps_both_off_lists_and_pins_never(self):
        argv = v.codex.research_argv({"web": True}, "/copy", "/codex", 4321, wall="vendor", rows=self.rows,
                                     extra_set={"GIT_CONFIG_PARAMETERS": "'safe.directory'='/copy'", "KEEL_CHROME": "/client"})
        off = {argv[i + 1] for i, word in enumerate(argv) if word == "--disable"}
        self.assertTrue(set(self.fence.codex_off("build")).issubset(off))
        self.assertTrue(set(self.fence.codex_off("arm")).issubset(off))
        self.assertEqual(set(self.fence.codex_off("vendor")), off)
        self.assertIn("shell_snapshot", off)
        self.assertIn('approval_policy="never"', argv)
        self.assertIn('mcp_servers={}', argv)
        self.assertNotIn("--approve-for-me", argv)
        self.assertNotIn("--dangerously-bypass-approvals-and-sandbox", argv)
        shell = next(a for a in argv if a.startswith("shell_environment_policy.set="))
        self.assertNotIn("PROXY", shell, "Codex injects its command proxy; never overwrite it with the upstream")
        self.assertIn('KEEL_CHROME="/client"', shell)
        self.fence.codex_policy(argv)

    def test_seatbelt_argv_keeps_the_proven_external_wall_road(self):
        argv = v.codex.research_argv({}, "/copy", "/codex", 4321)
        self.assertIn("--dangerously-bypass-approvals-and-sandbox", argv)
        self.assertNotIn("--approve-for-me", argv)
        self.assertIn('web_search="disabled"', argv)
        self.assertIn("HTTPS_PROXY", next(a for a in argv if a.startswith("shell_environment_policy.set=")))

    def test_vendor_argv_without_the_pinned_policy_refuses(self):
        with self.assertRaises(self.fence.FenceError):
            v.codex.research_argv({}, "/copy", "/codex", 4321, wall="vendor", rows=self.rows[:2])

    def test_status_keeps_the_actual_wall_and_fallback(self):
        rec = v.codex._run_record(None, "/record", {"ended": 1, "exit": 0, "wall": "seatbelt",
                                                   "wall_fallback": ["the door failed"]})
        self.assertEqual(rec["native"]["wall"], "seatbelt")
        self.assertEqual(rec["native"]["wall_fallback"], ["the door failed"])

    def research_start(self, verdicts, probe_wall=None, *, candidate=False, refused=None, unattended=False, damage=None):
        root = Path(tempfile.mkdtemp(dir=T))
        self.addCleanup(shutil.rmtree, root, True)
        cwd = root / "arms/codex/box/copy"
        home = cwd.parent / "home/.codex"
        cwd.mkdir(parents=True)
        home.mkdir(parents=True)
        (home / "auth.json").write_text('{}')
        (root / self.fence._common().COUNCIL_MARKER).touch()
        prompt = cwd.parent.parent / "prompt.md"
        prompt.write_text("fixture")
        state = dict(id="a" * 32, kind="fences" if candidate else "run", wall=probe_wall,
                     home=str(root), research=True)
        req = dict(cwd=str(cwd), repo=str(root), prompt="fixture", prompt_file=str(prompt), timeout=10, web=True,
                   council=state["id"] + ":arms", name="council-arms-codex", unattended=unattended)
        if damage == "id":
            req["council"] = "b" * 32 + ":arms"
        elif damage == "wall":
            state["wall"] = "seatbelt" if probe_wall == "vendor" else "vendor"
        elif damage == "source":
            req["repo"] = str(cwd)
        elif damage == "review":
            req["review"] = "HEAD"
        elif damage == "ended":
            state["ended"] = 1
        (root / "run.json").write_text("{" if damage == "torn" else json.dumps(state))
        # as council's save writes it, whatever the umask (002 on a Linux node); "writable" is a group-writable record
        os.chmod(root / "run.json", 0o664 if damage == "writable" else 0o644)
        if damage == "missing":
            (root / "run.json").unlink()
        boxes = []
        rows = self.rows
        class ReachedStart(Exception):
            pass
        class StartRefused(Exception):
            pass
        class FakeBox:
            def __init__(self, spec, **kw):
                self.spec, self.rows, self.fallback = spec, rows, []
                self.real, self.port, self.profile, self.relay_env = "/codex", 4321, "/rows", {}
                boxes.append(self)
            def seatbelt(self, *a, **kw):
                self.options = kw
                return {}
            def close(self):
                pass
            def wrap(self, argv):
                return argv
            def close_fds(self):
                return []
        def fail(message, code=1):
            raise StartRefused(message)
        with contextlib.ExitStack() as stack:
            for obj, name, value in (
                (self.fence, "available", lambda: True),
                (self.fence, "install_of", lambda *a: ("/codex", "/install")),
                (self.fence, "arm_user", lambda *a: "acct-a"),
                (self.fence, "codex_features", lambda *a, **k: ([], None)),
                (self.fence, "fences_state", lambda **k: verdicts),
                (self.fence.Credential, "in_box", lambda *a: SimpleNamespace(withdraw=lambda: None)),
                (v.codex, "managed_why", lambda *a: None), (v.codex, "_renderrelay", lambda **k: None),
                (v.codex, "_run_top", lambda *a: str(root)), (v.codex, "_claim_slot", lambda *a: None),
                (v.vendorbox, "Box", FakeBox),
            ):
                stack.enter_context(patch.object(obj, name, value))
            stack.enter_context(patch.object(v.codex, "_start", side_effect=ReachedStart))
            if probe_wall:
                req["probe-wall"] = probe_wall
            with self.assertRaisesRegex(StartRefused, refused) if refused else self.assertRaises(ReachedStart):
                v.codex.research(SimpleNamespace(fail=fail), req)
        if refused:
            self.assertEqual(boxes, [], "refused before box setup")
        return boxes[0] if boxes else None

    def test_research_uses_only_held_proof_and_keeps_a_broken_old_wall_out_of_fallback(self):
        held = {"verdict": "held", "user": "acct-a"}
        box = self.research_start({})
        self.assertEqual(box.spec.wall, "seatbelt")
        self.assertNotIn("vendor_rows", box.options)
        for old_broken in (False, True):
            state = {"clis": {"codex@own-user@vendor": held}}
            if old_broken:
                state["clis"]["codex@own-user"] = {"verdict": "broken"}
            box = self.research_start(state)
            self.assertEqual(box.spec.wall, "vendor")
            self.assertEqual(box.options["fallback"], not old_broken)
            self.assertTrue(callable(box.options["vendor_rows"]))

    def test_candidate_research_cannot_fall_back_and_claim_a_vendor_verdict(self):
        box = self.research_start({}, probe_wall="vendor", candidate=True)
        self.assertEqual(box.spec.wall, "vendor")
        self.assertFalse(box.options["fallback"])

    def test_ordinary_research_cannot_override_either_walls_verdict(self):
        broken = {"clis": {key: {"verdict": "broken"} for key in ("codex@own-user", "codex@own-user@vendor")}}
        for unattended in (False, True):
            for verdicts in ({}, broken):
                for wall in ("vendor", "seatbelt"):
                    with self.subTest(unattended=unattended, verdicts=verdicts, wall=wall):
                        self.research_start(verdicts, wall, unattended=unattended, refused="monthly fences candidate")

    def test_harness_guard_rejects_a_wall_override_before_other_research_work(self):
        harness = self.fence._common().load_source("s6_wall_guard", B / "harness")
        def fail(message, code=1):
            raise SystemExit(message)
        with patch.object(harness, "core_fence", return_value=self.fence), patch.object(harness, "fail", fail):
            for wall in ("vendor", "seatbelt"):
                with self.subTest(wall=wall), self.assertRaisesRegex(SystemExit, "monthly fences candidate"):
                    harness.research_guard({"probe-wall": wall}, "codex")

    def test_candidate_override_is_bound_to_its_live_record_wall_source_and_turn(self):
        for wall in ("vendor", "seatbelt"):
            box = self.research_start({}, wall, candidate=True)
            self.assertEqual(box.spec.wall, wall)
            for damage in ("id", "wall", "source", "review", "ended", "missing", "torn", "writable"):
                with self.subTest(wall=wall, damage=damage):
                    self.research_start({}, wall, candidate=True, damage=damage, refused="monthly fences candidate")


class AgySandboxProbeTests(unittest.TestCase):
    def test_mac_model_free_startup_probe_does_not_establish_sandbox_readiness(self):
        agy = v.agybuild.agy
        with patch.object(agy, "sys", SimpleNamespace(platform="darwin")), patch.object(agy.subprocess, "run") as run:
            self.assertIsNone(agy.sandbox_probe({}))
            run.assert_not_called()


@unittest.skipUnless((B / "builder-host").is_file(), "builder-host is private (off the allowlist)")
class BuilderPreflightBudgetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bh = v.common.load_source("budget_builder_host", B / "builder-host")

    def host(self, root):
        return SimpleNamespace(vendor="antigravity", owner="acct-a", home=root / "builder", clone=root / "clone",
                               cfg=root / "config", host="buildbox", prefix=lambda: "org.example",
                               plist=lambda: {"EnvironmentVariables": {"PATH": "/usr/bin:/bin"}})

    def test_sequential_preflight_stages_fit_the_inner_wait(self):
        bh = self.bh
        h = self.host(T)
        # The reported 186 s success and stages near their own bounds; no wall-clock sleep or real vendor.
        for stages in ((1, 110, 65, 10), (29, 119, 69, 29)):
            with self.subTest(stages=stages):
                def run(argv, **kw):
                    self.assertGreater(kw["timeout"], sum(stages))
                    return subprocess.CompletedProcess(argv, 0, "ready\n", "")
                with patch.object(bh, "run", side_effect=run):
                    self.assertEqual(bh.probe_road(h)[0], "ok")
        with patch.object(bh, "run", return_value=subprocess.CompletedProcess([], 127, "", "pre-flight timed out")):
            self.assertEqual(bh.probe_road(h), ("FAIL", "did not run: pre-flight timed out"))

    def test_a_multi_line_refusal_reaches_the_probe_whole(self):
        # probe_road reads ROAD's last line; an agy refusal can wrap a multi-line exception, its cause at the head
        with tempfile.TemporaryDirectory(dir=T) as tmp:
            (Path(tmp) / "vendorlib.py").write_text(
                "def preflight(vendor, wt=None, check_feature=True):\n"
                "    return 'agy pre-flight: login pick failed\\nTraceback (most recent call last):\\nKeyError: x'\n")
            r = subprocess.run([sys.executable, "-I", "-c", self.bh.ROAD, tmp, "antigravity", tmp],
                               capture_output=True, text=True, timeout=60)
        self.assertEqual(r.stdout.strip().splitlines()[-1],
                         "agy pre-flight: login pick failed Traceback (most recent call last): KeyError: x")

    def test_linux_root_wait_includes_preflight_and_model_probes(self):
        bh = self.bh
        for models in (False, True):
            def run(argv, **kw):
                self.assertGreater(kw["timeout"], 300 + 80 + (480 if models else 0))
                return subprocess.CompletedProcess(argv, 0, "ready\n", "")
            with patch.object(bh, "run", side_effect=run), patch.object(bh, "say"):
                self.assertEqual(bh.probe_as_builder(self.host(T), SimpleNamespace(with_model=models)), 0)

    def test_mac_root_wait_observes_completion_after_all_probes(self):
        bh = self.bh
        for models in (False, True):
            with self.subTest(models=models), tempfile.TemporaryDirectory(dir=T) as tmp:
                root, clock = Path(tmp), [0]
                ready_at = 300 + 80 + (480 if models else 0)
                def run(argv, **kw):
                    state = "state = running\n" if clock[0] < ready_at else "last exit code = 0\n"
                    return subprocess.CompletedProcess(argv, 0, state if argv[0:2] == ["launchctl", "print"] else "", "")
                def sleep(seconds):
                    clock[0] += seconds
                with patch.object(bh, "DAEMONS", root / "daemons"), patch.object(bh, "mkdir_as", return_value=True), \
                        patch.object(bh, "retire_probes"), patch.object(bh, "daemon_state", return_value=(True, False)), \
                        patch.object(bh, "env_path", return_value="/usr/bin:/bin"), patch.object(bh, "say"), \
                        patch.object(bh, "run", side_effect=run), patch.dict(sys.modules, time=SimpleNamespace(sleep=sleep)):
                    self.assertEqual(bh.probe_daemon(self.host(root), SimpleNamespace(with_model=models)), 0)
                self.assertGreaterEqual(clock[0], ready_at)
                self.assertFalse(list((root / "daemons").glob("*.plist")))


class DispatchPreflightTests(unittest.TestCase):
    """The real fire path's pre-flight routing, then the queue's same-job fallback and breaker fold."""
    @classmethod
    def setUpClass(cls):
        cls.rv = v.common.load_source("arm_trip_vendor", B / "run-vendor")
        cls.q = v.common.load_source("arm_trip_queue", B / "dispatch-queue")
        cls.qb = v.common.load_source("arm_trip_blame", B / "queue_blame.py")
        source = (B / "dispatch").read_text()
        preflight = source.split("run_vendor() {", 1)[1].split('  record_dispatched || exit 1', 1)[0]
        unsure = "owner_unsure() {" + source.split("owner_unsure() {", 1)[1].split("\n}\n", 1)[0] + "\n}\n"
        cls.fire_source = unsure + "run_vendor() {" + preflight + "}\nrun_vendor\n"

    def fire(self, why, *, cancelled=False, fallback_rc=0, preflight_rc=3, fromq=None, config=None, harness="",
             qpin="", override=""):
        # Everything up to the pre-flight's answer is stood in; run_vendor's routing is the checked-in shell.
        script = r'''
here=/fixture; Q=/queue; wt=/fixture/worktree; fromq=${FROMQ-fleet:shop--build}
vendor_cli=codex; model=gpt-6.1-sol; effort=xhigh; arm_word=gpt-big:3:2099-01-01:0
harness=$HARNESS; model_given=0; effort_given=0; self_host=laptop; qctx=(); qpin=$QPIN; tier=; acct_short=
bm_tip=fixture; qcls=; qcode=; vendor_cancel_why=
if [ "$CANCELLED" = 1 ]; then vendor_cancelled=1; vendor_cancel_why="$WHY"; fi
spawn_judge() { return 0; }
spawn_back() { exit 96; }
python3() {
  case "$1" in
    "$here/bin/run-vendor") printf '%s\n' "$WHY" >&2; return "$PREFLIGHT_RC";;
    "$here/bin/buildercoin.py") case "$2" in fallback) printf '%s\n' opus-high:3:2099-01-01:0;; *) printf '%s\n' "${OVERRIDE:-none}";; esac;;
    "$Q") printf 'QUEUE:%s\n' "$2"; return "$FALLBACK_RC";;
    *) exit 97;;
  esac
}
set_fail_class() { qcls=$1; qcode=$2; printf 'CLASS:%s:%s\n' "$1" "$2"; }
queue_refused() { printf 'REFUSED:%s:%s:%s\n%s\n' "$qcls" "$qcode" "${2:-}" "$1"; return 0; }
base_unmerge() { echo BASE-RETURNED; }
q_done() { echo DONE; }
queue_claim() { echo CLAIM; }
arm_apply() { echo ARM-APPLIED; }
start_floor_gate() { echo "FLOOR:$1"; }
pick_account() { return 0; }
'''
        env = dict(os.environ, WHY=why, CANCELLED=str(int(cancelled)), FALLBACK_RC=str(fallback_rc),
                   PREFLIGHT_RC=str(preflight_rc), TMPDIR=str(T), HARNESS=harness, QPIN=qpin, OVERRIDE=override)
        if fromq is not None:
            env["FROMQ"] = fromq
        if config is not None:
            env["REGATTA_CONFIG"] = str(config)
        # the road that returns (the local Opus fallback) says what it leaves for the Claude build after it
        after = 'echo "END:class=$qcls:$qcode model=$model effort=$effort arm=$arm_word harness=[$harness]"\n'
        return subprocess.run(["bash", "-c", script + self.fire_source + after], env=env, capture_output=True, text=True,
                              timeout=15)

    def judged_words(self, cases):
        words = []
        for judge, rc, err, *out in cases:
            res = subprocess.CompletedProcess([], rc, out[0] if out else "abc", err)
            with patch.object(self.rv.subprocess, "run", return_value=res):
                words.append("vendor pre-flight fallback: " + judge(Path("/fixture")))
        return words

    def branch_words(self):
        # Three Claude-only refusals: a Redesign? hit and Cap park answers B and C.
        return self.judged_words([(self.rv.redesign_stands, 0, ""),
                                  (self.rv.parked_stands, 2, "", self.rv.PARKED_STANDS + "\n"),
                                  (self.rv.parked_stands, 2, "", self.rv.PARKED_STANDS + "\n")])

    def unjudged_words(self):
        # a judge that could not judge: a crash (a traceback over several lines), a ref that does not read, or a
        # parked exit 2 with no stands line (where()'s "no git checkout")
        tb = "Traceback (most recent call last):\n  File \"x\", line 1\nKeyError: 'sha'"
        return self.judged_words([(self.rv.redesign_stands, 1, tb), (self.rv.redesign_stands, 2, "unread"),
                                  (self.rv.parked_stands, 1, tb),
                                  (self.rv.parked_stands, 2, "build-review: /fixture is no git checkout", "")])

    def agy_preflight_word(self, exc):
        ab = v.agybuild
        with patch.object(ab, 'builder_wall', return_value=None), \
                patch.object(ab.agy, 'sandbox_flag', return_value=None), patch.object(ab, 'identity', side_effect=exc):
            return ab.preflight('/fixture/worktree', 'gemini-3-pro')

    def row_config(self, builder):
        # an explicit config dir: the owner host's (no wharf-runs/only) or a builder row's, never the suite's shared one
        cfg = Path(tempfile.mkdtemp(dir=T))
        (cfg / "wharf-runs").mkdir()
        if builder:
            (cfg / "wharf-runs" / "only").write_text("agy\n")
        return cfg

    def test_a_builders_own_account_pick_failure_keeps_the_arm_class(self):
        # on a builder row the bare `limits unknown (…)` is its own account tool failing before the owner's fence is
        # read (agybuild.identity): a fault of its arm, which strikes the breaker; the owner host's same words wait
        builder, owner = self.row_config(True), self.row_config(False)
        for reason in ('limits unknown (account pick --provider antigravity failed: TimeoutExpired)',
                       'limits unknown (account pick --provider antigravity returned unreadable JSON)',
                       'limits unknown (account pick exit 137)'):
            why = 'vendor pre-flight fallback: ' + self.agy_preflight_word(v.agybuild.LimitsHeld(reason))
            for cfg, want in ((builder, 'CLASS:arm:vendor-preflight'), (owner, 'CLASS:wait:vendor-owner-unsure')):
                with self.subTest(reason=reason, builder=cfg is builder):
                    r = self.fire(why, config=cfg)
                    self.assertEqual(re.findall(r'^CLASS:.*$', r.stdout, re.M), [want], r.stdout + r.stderr)

    def test_an_owner_who_could_not_say_waits_on_both_preflight_roads(self):
        reasons = ['owner routing verdict unavailable', "owner's fence: owner routing verdict unavailable",
                   'limits unknown', 'limits unknown (owner account check refused)']
        reasons += ["owner's fence: limits unknown" + tail for tail in (
            '', ' (scope registry unreadable)', ' (worktree repo key unknown)',
            ' (owner publication missing or stale)', ' (no owner slot-share Antigravity publication)',
            ' (owner slot-share Antigravity publication is stale or missing timestamp)',
            ' (routing verdict is stale or missing)', ' (owner slot-share has no routing verdict for shop)',
            ' (routing verdict refused)', ' (authorized login identity missing)',
            " (an authorized login's limits verdict does not read)")]
        owner = self.row_config(False)   # the bare forms are the owner host's own pick; a builder's: the case above
        for reason in reasons:
            why = self.agy_preflight_word(v.agybuild.LimitsHeld(reason))
            # run-vendor prints agy's words on exit 3, drawn or typed (harness agy); exit 2 is the defensive road
            for rc, harness in ((3, ''), (3, 'agy'), (2, 'agy')):
                with self.subTest(reason=reason, rc=rc, harness=harness):
                    r = self.fire('vendor pre-flight fallback: ' + why if rc == 3 else why,
                                  preflight_rc=rc, harness=harness, config=owner)
                    self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                    self.assertEqual(re.findall(r'^CLASS:.*$', r.stdout, re.M), ['CLASS:wait:vendor-owner-unsure'])
                    # the hour's skip on this host: a pinned entry is not claimed again at every sweep
                    self.assertIn('REFUSED:wait:vendor-owner-unsure:skip', r.stdout)
                    self.assertNotIn('QUEUE:vendor-fallback', r.stdout)

    def test_the_owners_claude_override_keeps_its_fallback_when_the_owner_could_not_say(self):
        why = self.agy_preflight_word(v.agybuild.LimitsHeld("owner's fence: limits unknown (routing verdict is stale or missing)"))
        r = self.fire('vendor pre-flight fallback: ' + why, override='claude')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('QUEUE:vendor-fallback', r.stdout)
        self.assertNotIn('vendor-owner-unsure', r.stdout)

    def test_a_real_owner_no_and_usage_limit_keep_their_classes(self):
        # the builder's own faults (its sign-in, its agy home, its account tool) and a pick's joined list keep the arm
        # class: a broken builder still strikes its breaker
        for reason, exc in (("owner's fence: confined to another repo", v.agybuild.LimitsHeld),
                            ('5h 97% ≥ 90% (window hard ceiling)', v.agybuild.LimitsSpent),
                            ('own login: limits unknown (builder agy home missing)', v.agybuild.LimitsHeld),
                            ("own login: limits unknown (this home's sign-in is not an authorized login)", v.agybuild.LimitsHeld),
                            ('own login: limits unknown (no window figures)', v.agybuild.LimitsHeld),
                            ('acct-a: 5h 97% ≥ 90% (window hard ceiling); acct-b: limits unknown (no window figures)',
                             v.agybuild.LimitsHeld)):
            why = self.agy_preflight_word(exc(reason))
            for rc, harness in ((3, ''), (3, 'agy'), (2, 'agy')):
                with self.subTest(reason=reason, rc=rc, harness=harness):
                    r = self.fire(why, preflight_rc=rc, harness=harness)
                    cls, code = ('wait', 'vendor-limit') if rc == 3 and exc is v.agybuild.LimitsSpent else ('arm', 'vendor-preflight')
                    self.assertEqual(re.findall(r'^CLASS:.*$', r.stdout, re.M), ['CLASS:%s:%s' % (cls, code)])

    def test_repeated_owner_unknowns_never_strike_a_breaker_or_take_an_arm_trial(self):
        q, qb = self.q, self.qb
        r = self.fire(self.agy_preflight_word(v.agybuild.LimitsHeld("owner's fence: owner routing verdict unavailable")))
        cls, code = re.search(r'^CLASS:([^:]+):([^\n]+)$', r.stdout, re.M).groups()
        self.assertIn(code, q.ARM_NOT_RUN)
        state, entries = qb.new_state(), {}
        for n in range(1, 5):
            k, host = 'shop--build-%d' % n, 'laptop-antigravity'
            e = entries[k] = {'kind': 'build', 'history': []}
            self.assertEqual(qb.mark_trial(state, k, n, host, 'build', 'agy', n * 10), [])
            attempt = {'n': n, 'host': host, 'arm': 'agy', 'kind': 'build:agy', 'outcome': 'failed', 'cls': cls, 'code': code}
            e['history'].append(attempt)
            effects = qb.settle_entry(state, entries, k, e, attempt, n * 10 + 1)
            self.assertFalse(effects['breaker_trips'])
            self.assertNotIn('arm_trial', attempt)
            self.assertEqual(q.step_counted(e), [])
            for h in (host, '*'):
                self.assertEqual(qb.breaker(state, h, 'arm:agy', n * 10 + 1), 'closed')

    def test_claude_only_words_override_a_standing_draw(self):
        for why in self.branch_words() + ["answers wait for this branch, which a Claude run applies"]:
            with self.subTest(why=why):
                r = self.fire(why, cancelled=why.startswith("answers wait"))
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertIn("QUEUE:vendor-fallback", r.stdout)
                self.assertIn("BASE-RETURNED", r.stdout)
                self.assertIn("CLASS:wait:vendor-preflight", r.stdout)
                self.assertNotIn("CLASS:arm:", r.stdout)
                self.assertNotIn("REFUSED:", r.stdout)

    def test_an_unconfirmed_claude_fallback_never_blames_the_arm(self):
        # a wait spends no budget and trips no breaker, so it skips this host the hour (pinned here or not), or a host
        # whose fallback write keeps failing would claim it again at every sweep
        for why in self.branch_words() + ["answers wait for this branch, which a Claude run applies"]:
            with self.subTest(why=why):
                r = self.fire(why, cancelled=why.startswith("answers wait"), fallback_rc=4)
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertIn("REFUSED:wait:vendor-preflight:skip", r.stdout)
                self.assertNotIn("CLASS:arm:", r.stdout)

    def test_a_typed_vendor_keeps_its_wait_on_claude_only_words(self):
        # only a builder's coin draw goes to Claude: a vendor the owner typed waits on its own arm, as before
        for why in self.branch_words():
            with self.subTest(why=why):
                r = self.fire(why, harness="codex")
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertIn("REFUSED:arm:vendor-preflight", r.stdout)
                self.assertNotIn("QUEUE:vendor-fallback", r.stdout)

    def test_a_builder_row_pinned_entry_is_refused_for_good_not_queued_unclaimable(self):
        cfg = Path(tempfile.mkdtemp(dir=T))
        (cfg / "wharf-runs").mkdir()
        (cfg / "wharf-runs" / "only").write_text("codex\n")
        for why in self.branch_words():
            for pin in ("typed", "login"):
                with self.subTest(why=why, pin=pin):
                    r = self.fire(why, config=cfg, qpin=pin)
                    self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
                    self.assertIn("CLASS:job:refused-for-good", r.stdout)
                    self.assertIn("FAILED: refused for good, its entry is pinned (%s) to laptop, a builder row no Claude run starts on: "
                                  "vendor pre-flight fallback: " % pin, r.stdout)
                    self.assertNotIn("QUEUE:vendor-fallback", r.stdout)
            with self.subTest(why=why, pin="held or none"):
                # a held pin reaches dispatch as pin_kind "" (only typed and login are written): it goes back to the queue
                r = self.fire(why, config=cfg, qpin="")
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertIn("QUEUE:vendor-fallback", r.stdout)

    def test_a_one_shot_on_an_owner_host_runs_the_opus_fallback(self):
        cfg = Path(tempfile.mkdtemp(dir=T))   # no `only`: this host has a Claude login
        for why in self.branch_words():
            with self.subTest(why=why):
                r = self.fire(why, fromq="", config=cfg)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertIn("ARM-APPLIED", r.stdout)
                self.assertIn("FLOOR:claude", r.stdout)
                # no fail class rides into the Claude build: a later refusal there is its own, never vendor-preflight's
                self.assertIn("END:class=: model=claude-opus-5-5 effort=high arm=opus-high:3:2099-01-01:0 harness=[]",
                              r.stdout)
                self.assertNotIn("CLASS:", r.stdout)

    def test_a_real_vendor_preflight_fault_keeps_the_draw_and_arm_class(self):
        r = self.fire("vendor pre-flight fallback: codex login status failed")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("REFUSED:arm:vendor-preflight", r.stdout)
        self.assertNotIn("QUEUE:vendor-fallback", r.stdout)

    def test_agy_preflight_causes_survive_settlement_and_the_next_claim(self):
        q = self.q
        for why in ("agy pre-flight: builder sign-in missing", "agy pre-flight: git trust changed",
                    "agy sandbox probe failed: permission denied"):
            with self.subTest(why=why):
                # The fire path says the cause in its run log; the same refusal settles the claimed job.
                r = self.fire(why)
                self.assertIn("pre-flight failed on laptop (%s)" % why, r.stdout)
                e = dict(id="entry", job_id="job", step=1, lease_n=1, state="claimed", claimed_by="laptop",
                         claimed_at=10, repo="shop", branch="claude/laptop/build", needs=["agy"],
                         env={"DISPATCH_ARM": "argon-high:2:2099-01-01:0"})
                op = q.settle_op("shop--build", e, {}, "failed", "arm", "vendor-preflight", why, at=20)
                entries = {"shop--build": e}
                changed, result = q.apply_op(entries, json.loads(json.dumps(op)))
                self.assertTrue(changed, result)
                self.assertEqual(e["history"][-1]["why"], why)
                changed, result = q.apply_op(entries, dict(op="claim", key="shop--build", host="buildbox",
                                                          at=int(e.get("not_before") or 30) + 1, job="next"))
                self.assertTrue(changed, result)
                self.assertEqual(e["history"][-1]["why"], why)

    def test_history_reason_is_bounded_and_scrubbed_on_replayed_ops_too(self):
        q = self.q
        hold = q.hold_mod()
        for why, expected in (("line one\nline two", "line one line two"), ("x" * 500, "x" * 300),
                              ("x" * 301 + " qz-sealed", "vendor-preflight"),
                              ("ghp_" + "x" * 40, "vendor-preflight")):
            with self.subTest(why=why):
                e = dict(lease_n=1, step=1, claimed_by="laptop", claimed_at=10)
                with patch.object(q.common, "read_registry", return_value=(
                        {"scopes": {"qz-sealed": {"confidential": True}}}, False)):
                    a = q._attempt(e, {"why": why}, "failed", "arm", "vendor-preflight", 20)
                self.assertEqual(a["why"], expected)
        with patch.object(hold, "leaks", return_value="the scope registry does not read"):
            self.assertEqual(q._attempt({}, {"why": "unread"}, "failed", "arm", "vendor-preflight", 20)["why"],
                             "vendor-preflight")

    def test_a_judge_that_could_not_judge_keeps_the_draw_and_arm_class(self):
        # a broken build-review is this host's fault: it must trip a breaker, never turn every draw into Opus unseen
        for why in self.unjudged_words():
            with self.subTest(why=why):
                self.assertNotIn("Cap park item stands", why)
                r = self.fire(why)
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertIn("REFUSED:arm:vendor-preflight", r.stdout)
                self.assertNotIn("QUEUE:vendor-fallback", r.stdout)

    def test_a_builder_row_one_shot_is_handed_back_not_refused_for_good(self):
        cfg = Path(tempfile.mkdtemp(dir=T))
        (cfg / "wharf-runs").mkdir()
        (cfg / "wharf-runs" / "only").write_text("codex\n")
        for why in self.branch_words():
            with self.subTest(why=why):
                r = self.fire(why, fromq="", config=cfg)
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertIn("REFUSED:wait:vendor-preflight", r.stdout)
                self.assertNotIn("refused for good", r.stdout)

    def test_fallback_keeps_the_job_and_pin_without_spending_its_budget_or_tripping(self):
        q, qb = self.q, self.qb
        moves = []
        for i, why in enumerate(self.branch_words(), 1):
            key, job_id = "shop--build-%d" % i, "job-%d" % i
            e = dict(id="entry-%d" % i, job_id=job_id, step=1, lease_n=i, state="claimed", claimed_by="laptop",
                     claimed_at=10, repo="shop", branch="claude/laptop/build-%d" % i, host="laptop", pin_kind="typed",
                     pin_why="fixture pin", needs=["codex"], arm_need="codex", args=[], priority="high",
                     env={"DISPATCH_ARM": "gpt-big:3:2099-01-01:0"})
            before = copy.deepcopy(e)
            op = q.vendor_fallback_op(key, e, {}, why)
            changed, result = q.apply_op({key: e}, op)
            self.assertTrue(changed, result)
            self.assertEqual((e["job_id"], e["state"], e["host"], e["pin_kind"]), (job_id, "queued", "laptop", "typed"))
            self.assertEqual(e["env"]["DISPATCH_ARM"], "opus-high:3:2099-01-01:0")
            self.assertNotIn("codex", e["needs"])
            self.assertEqual(q.step_counted(e), [])
            attempt = q.step_attempts(e)[-1]
            self.assertEqual((attempt["cls"], attempt["code"]), ("wait", "vendor-preflight"))
            self.assertEqual(attempt["why"], why)
            self.assertIn(attempt["code"], q.ARM_NOT_RUN)
            moves += [dict(m, at=10 + i, host="laptop") for m in q.op_moves(op, before, e, None)]
        health = qb.fold_moves(moves, now=30)
        self.assertEqual(qb.breaker(health, "laptop", "arm:codex", 30), "closed")
        self.assertEqual(qb.breaker(health, "*", "arm:codex", 30), "closed")
        # Control: the same ring with the old arm class really does trip this host's breaker.
        faulty = qb.fold_moves([dict(m, cls="arm") for m in moves], now=30)
        self.assertEqual(qb.breaker(faulty, "laptop", "arm:codex", 30), "open")


def load_tests(loader, tests, pattern):
    """The module's cases, narrowed for test_vendor.sh's workers (ci-parallel, 2026-11-22). Run whole, one after
    another, the suite was 545 cases and 64 of the macOS share's 79 minutes (regatta#873's run).
    TEST_VENDOR_CLASSES / TEST_VENDOR_EXCLUDE (space-separated class names): only those classes, or all but those.
    Every class runs on Linux too: VendorTests pins the Linux builder wall to a Mac's answer (MAC_WALL_SITE;
    vendor-linux), and RenderRelayTests' three Mac cases (a real Chrome, chrome-headless-shell, sandbox-exec) skip off
    a Mac.
    TEST_VENDOR_PART=k/n: of those, every n-th case by sorted id, from the k-th. Each case builds its own scratch dirs
    under T, and each worker has its own T, so a slice runs as the whole does; a class's setUpClass runs once per slice
    that holds one of its cases (stubs, cheap). A run that names cases on the command line never comes here."""
    only = set(os.environ.get("TEST_VENDOR_CLASSES", "").split())
    drop = set(os.environ.get("TEST_VENDOR_EXCLUDE", "").split())
    known = {name for name, c in globals().items() if isinstance(c, type) and issubclass(c, unittest.TestCase)}
    if (only | drop) - known:
        raise SystemExit(f"TEST_VENDOR_CLASSES/EXCLUDE name no class here: {sorted((only | drop) - known)}")

    def flat(suite):
        for t in suite:
            if isinstance(t, unittest.TestSuite):
                yield from flat(t)
            else:
                yield t
    # a module that failed to load is unittest's own stand-in case: kept whatever the narrowing, so it still fails
    cases = sorted((t for t in flat(tests) if type(t).__module__ == "unittest.loader"
                    or ((not only or type(t).__name__ in only) and type(t).__name__ not in drop)), key=lambda t: t.id())
    part = os.environ.get("TEST_VENDOR_PART", "")
    if part:
        m = re.fullmatch(r"([1-9][0-9]*)/([1-9][0-9]*)", part)
        if not m or int(m.group(1)) > int(m.group(2)):
            raise SystemExit(f"TEST_VENDOR_PART must be k/n with 1 <= k <= n, got {part!r}")
        k, n = int(m.group(1)), int(m.group(2))
        cases = [t for i, t in enumerate(cases) if i % n == k - 1]
        if not cases:
            # a narrowed run with fewer cases than slices: Python 3.12+ unittest.main exits 5 on an empty run
            print(f"test_vendor: slice {part} holds no case")
            raise SystemExit(0)
    return unittest.TestSuite(cases)


unittest.main(verbosity=2)
