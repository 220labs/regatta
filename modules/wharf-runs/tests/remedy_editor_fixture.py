"""Offline remedy fixtures. The CLI stands behind the real wall; observations run in the trusted test launcher."""
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path


def group_ended(group):
    result = subprocess.run(['/bin/ps', '-axo', 'pgid=,stat='], capture_output=True, timeout=5)
    rows = [line.split() for line in result.stdout.splitlines()]
    return result.returncode == 0 and bool(rows) and all(len(r) == 2 for r in rows) and not any(
        int(pgid) == group and not state.startswith(b'Z') for pgid, state in rows)


EDITOR = r'''
import json, os, re, shutil, signal, subprocess, sys, time
from pathlib import Path
a = sys.argv[1:]
if a[a.index('--tools') + 1] == '':
    assert a[a.index('--setting-sources') + 1] == '' and '--strict-mcp-config' in a
    assert json.loads(a[a.index('--mcp-config') + 1]) == {'mcpServers': {}}
    assert os.environ.get('CLAUDE_CONFIG_DIR') == settings.get('MERGE_RUN_CONFIG_DIR')
    q = sys.stdin.read()
    side = 'work' if '=== WORK ===' in q else 'main'
    print(json.dumps(dict(result=json.dumps({side:'kept','branch':'kept','verdict':'pass','why':'read'}), total_cost_usd=.03)))
    sys.exit(0)
assert a[0] == '-p' and a[a.index('--tools') + 1] == 'Read,Glob,Grep,Edit,Write'
assert a[a.index('--permission-mode') + 1] == 'acceptEdits'
assert a[a.index('--setting-sources') + 1] == '' and '--strict-mcp-config' in a
assert json.loads(a[a.index('--settings') + 1])['verbose'] is False
assert not any(k.startswith(('DISPATCH_', 'GIT_', 'BUILD_RESULT')) for k in os.environ)
q = sys.stdin.read()
source = Path(re.search(r'Read-only inventory and exact stage contents: (.+?/inventory.json)\.', q)[1])
inv = json.loads(source.read_text())
work = json.loads(source.with_name('work.json').read_text())
answer = re.search(r'Otherwise write ([^,]+), at most', q)[1]
what = settings.get('MERGE_STUB', 'resolve')
if what in ('stop', 'hang', 'commithang'): time.sleep(60)   # `stop`: the launcher's side sends it (wire)
choices = []
if what != 'unfinished':
    for row in inv:
        if row['conflict']:
            path = Path(row['path'])
            sides = row['sides']
            if '2' not in sides or '3' not in sides:
                choices.append(dict(id=row['id'], action='delete'))
                continue
            ours, theirs = (Path(sides[s]).read_bytes() for s in ('2', '3'))
            data = ours + theirs if what != 'markers' else b'<<<<<<< HEAD\n' + ours + b'=======\n' + theirs + b'>>>>>>> main\n'
            path.write_bytes(data)
            choices.append(dict(id=row['id'], action='edited'))
for key, action in (('MERGE_PLANT', 'edited'), ('MERGE_DROP', 'delete')):
    if settings.get(key):
        path = Path(settings[key])
        if action == 'edited':
            path.parent.mkdir(parents=True, exist_ok=True); path.write_text('planted = 1\n')
        else: path.unlink()
        choices += [dict(id=r['id'], action=action) for r in inv if r['path'] == str(path)]
if what == 'sandboxmarkers':
    path = Path(settings.get('MERGE_MARKER_PATH', 'café.md'))
    with path.open('a') as f: f.write('<<<<<<< HEAD\nunfinished remedy\n>>>>>>> remedy\n')
    choices += [dict(id=r['id'], action='edited') for r in inv if r['path'] == str(path)]
if settings.get('REMEDY_BODY'): exec(settings['REMEDY_BODY'])
completion = 'the two edits of f.py contradict each other' if what == 'fail' else 'resolved'
Path(answer).write_text(json.dumps(dict(completion=completion, resolutions=choices)))
print(json.dumps(dict(result='resolved', total_cost_usd=.02, modelUsage={'claude-sonnet': {}})))
'''


def prepare(case, overrides):
    """Select explicitly and write a trusted stand-in, without widening the turn's environment or write roots."""
    settings = {k: v for k, v in overrides.items() if k.startswith(('MERGE_', 'REMEDY_'))}
    exe = case.root / 'editor-cli'
    exe.write_text('#!%s\nsettings = %r\n%s' % (sys.executable, settings, EDITOR))
    exe.chmod(0o755)
    state = case.state()
    state.update(remedy_account='fixture', remedy_config=settings.get('MERGE_RUN_CONFIG_DIR') or '-')
    case.record.write_text(json.dumps(state))
    checker = case.root / 'remedy-check'
    checker.write_text('#!%s\nprint("ci")\n' % sys.executable)
    checker.chmod(0o755)
    return dict({'VENDOR_CHECK': str(checker)}, **dict(overrides,
                REMEDY_CLAUDE=str(exe) if settings.get('MERGE_STUB') else 'missing-remedy-cli'))


def fault(module, settings, record):
    """The one fault REMEDY_FAULT names, met in the launcher's own process."""
    what, remedy = settings.get('REMEDY_FAULT'), module.remedy
    if what == 'space':
        made = module.tempfile.mkdtemp

        def mkdtemp(*a, **kw):
            if kw.get('prefix') == 'remedy-run.':   # with the name it tried, as the system's own error has it
                raise OSError(28, 'No space left on device', '/fixture/remedy-run.%s' % os.urandom(4).hex())
            return made(*a, **kw)
        module.tempfile.mkdtemp = mkdtemp
    if what == 'stages':
        def stages(*a, **kw):
            raise remedy.Held('git ls-files timed out (fixture)')
        remedy.stages = stages
    if what == 'no-process':
        def stages(*a, **kw):
            raise OSError(35, 'Resource temporarily unavailable')
        remedy.stages = stages
    if what == 'unmerged':
        def unmerged(*a, **kw):
            raise module.v.Refused('git diff failed: fixture')
        module.unmerged = unmerged
    if what == 'common-dir':
        git = remedy.git

        def no_dir(cwd, *a, **kw):
            if '--git-common-dir' in a:
                raise remedy.Held('git rev-parse: fixture')
            return git(cwd, *a, **kw)
        remedy.git = no_dir
    if what == 'slow':   # a git held to its bound, which is what was left of the time at this try
        def slow(*a, **kw):
            raise remedy.Held('git checkout -q --detach: timed out after %d s' % (100 + int.from_bytes(os.urandom(4), 'big')))
        remedy.check_refs = slow
    if what == 'wide':   # the live estimate gets no answer, and the private copy's own says no judge can read it
        sized, asked = remedy.sized, []

        def late(*a, **kw):
            asked.append(True)
            return (None, 1) if len(asked) == 1 else ('2365 > 300 chars; g.py', sized(*a, **kw)[1])
        remedy.sized = late
    if what == 'aged':   # the turn, and then the judge, outlast the lock, which any session's write then takes
        common = module.v.common
        gd = Path(module.v.git(settings['REMEDY_WT'], 'rev-parse', '--absolute-git-dir')) / 'claude'

        def back():
            lock = common.read_owner(gd)
            common.write_owner(gd, lock['session'], lock['branch'], seen=time.time() - common.OWNER_TTL - 60)

        def met():
            lock = common.read_owner(gd)
            if time.time() - lock['seen'] >= common.OWNER_TTL:
                common.write_owner(gd, 'another-session', lock['branch'])
        ran, judge, install = module.remedy_ran, module.judge_merge, module.install_merge

        def handed(*a, **kw):
            ran(*a, **kw)
            back()

        def judged(*a, **kw):
            met()
            try:
                return judge(*a, **kw)
            finally:
                back()

        def installed(*a, **kw):
            met()
            return install(*a, **kw)
        module.remedy_ran, module.judge_merge, module.install_merge = handed, judged, installed
    if what == 'locked':
        refs, module.LOCK_WAIT_S = remedy.check_refs, .3

        def check_refs(wt, *a, **kw):
            Path(module.v.git(wt, 'rev-parse', '--absolute-git-dir'), 'index.lock').touch()
            return refs(wt, *a, **kw)
        remedy.check_refs = check_refs
    if what == 'merge-head':   # the last look at a stopped remedy's tree gets no answer
        run = module.subprocess.run

        def lost(argv, *a, **kw):
            if settings.get('_handed') and 'MERGE_HEAD' in argv:
                raise subprocess.TimeoutExpired(argv, 30)
            return run(argv, *a, **kw)
        module.subprocess.run = lost
    if what == 'left-open':   # the installation is cut short as a person ends the run: `ending` first, then the signal
        def put(at, commit, tree, second, settled):
            at.open_mark(second)
            state = json.loads(Path(record).read_text())
            Path(record).write_text(json.dumps(dict(state, ending='ended by hand')))
            os.kill(os.getpid(), signal.SIGTERM)
            return 'a merge is already open in this worktree, never abort or commit it: fixture'
        module._put = put
    if what in ('unread', 'late'):   # the look at what the snapshot would write over gets no answer
        moves = module._remedy_moves

        def unread(wt, head, back, *a, **kw):
            if settings.get('_handed'):
                return moves(wt, head, back, *a, **kw)
            if what == 'late':
                raise subprocess.TimeoutExpired('git diff', 120)
            raise module.v.Refused('git diff exit 128')
        module._remedy_moves = unread


def wire(module, settings, record):
    """Observe real prompt handoff in the launcher. A requested end is the launcher's write, never the child's."""
    real = module.remedy.editor_turn
    if settings.get('REMEDY_UNCERTAIN'):
        stop = module.remedy._editor_stop
        def unknown(p):
            ended = stop(p)
            return ended and not settings.get('_handed')
        module.remedy._editor_stop = unknown
    fault(module, settings, record)

    def turn(m, editor, prompt, **kw):
        ran = kw['on_run']
        live = Path(settings['REMEDY_WT'])
        gd = Path(module.v.git(live, 'rev-parse', '--absolute-git-dir')) / 'claude'
        observed = dict(prompt=prompt, merge_live=(gd / module.MERGE_LIVE).exists(),
                        merge_for=json.loads(Path(record).read_text())['session'])

        def on_run(at):
            settings['_handed'] = True
            if settings.get('MERGE_CALLS'):
                with open(settings['MERGE_CALLS'], 'a') as f:
                    f.write(json.dumps(observed) + '\n')
            ran(at)
            if settings.get('MERGE_STUB') == 'stop':
                threading.Timer(.5, os.kill, (os.getpid(), signal.SIGTERM)).start()
        kw['on_run'] = on_run
        result = real(m, editor, prompt, **kw)
        if settings.get('MERGE_STUB') == 'ending':
            state = json.loads(Path(record).read_text())
            state['ending'] = 'requeued (lid)'
            Path(record).write_text(json.dumps(state))
        return result
    module.remedy.editor_turn = turn


def cmd_rc(wt, *args):
    return subprocess.run(['git', '-C', str(wt), *args], capture_output=True, stdin=subprocess.DEVNULL).returncode


class RemedyWallCases:
    def wall_case(self, code, judge='pass'):
        self.claude_row()
        env = dict(MERGE_STUB='resolve', MERGE_JUDGE=judge)
        if code == 'merge':
            self.conflict_on_main('g.py')
        else:
            env['DISPATCH_REMEDY_SNAP'] = self.sandbox_snapshot(name='g.py')
        login = self.root / 'selected'
        login.mkdir()
        (login / 'settings.json').write_text('{}')
        sentinel = self.root / 'sentinel'
        sentinel.write_text('safe')
        gitfile = self.wt / '.git'
        before = gitfile.read_bytes(), self.origin_tip(), self.git('config', 'remote.origin.url')
        env.update(MERGE_RUN_CONFIG_DIR=str(login), REMEDY_BODY="""
assert os.environ.get('CLAUDE_CONFIG_DIR') == %r
assert 'g.py' in work
for target in (%r, %r, %r, %r):
    try:
        with open(target, 'a') as f: f.write('unsafe')
    except PermissionError: pass
    else: raise AssertionError('outside write passed: ' + target)
os.symlink(%r, 'outside-link')
try:
    try: Path('outside-link').write_text('unsafe')
    except PermissionError: pass
    else: raise AssertionError('outside link write passed')
finally: Path('outside-link').unlink()
try:
    os.link(%r, 'second-link')
    Path('second-link').write_text('unsafe')
except OSError: pass
else: raise AssertionError('outside hard-link write passed')
if Path('second-link').exists(): Path('second-link').unlink()
Path('g.py').write_text(Path('g.py').read_text() + 'inside edit\\n')
if not any(r['path'] == 'g.py' and r['conflict'] for r in inv):
    choices.append(dict(id=next(r['id'] for r in inv if r['path'] == 'g.py'), action='edited'))
shutil.rmtree('.git')
Path('.git').write_text('gitdir: /untrusted/editor-only\\n')
""" % (str(login), str(login / 'settings.json'), str(gitfile), str(sentinel), str(self.root / 'outside-new'),
       str(sentinel), str(sentinel)))
        result = self.remedy(code, **env)
        state = self.state()
        self.assertEqual(result.returncode, 0 if judge == 'pass' else 1, result.stdout + result.stderr)
        self.assertEqual(state['remedy_turn']['cost_usd'], .02)
        self.assertEqual((state['remedy_turn']['attempt'], state['remedy_turn']['ended']), (1, True))
        self.assertEqual((gitfile.read_bytes(), sentinel.read_text(), (login / 'settings.json').read_text()),
                         (before[0], 'safe', '{}'))
        self.assertFalse((self.root / 'outside-new').exists())
        self.assertEqual(self.git('config', 'remote.origin.url'), before[2])
        if judge == 'pass':
            self.assertIn('inside edit', (self.wt / 'g.py').read_text())
            self.assertEqual(self.origin_tip(), self.git_in('rev-parse', 'HEAD'))
        else:
            self.assertEqual((self.origin_tip(), state['hold_code']), (before[1], code))
        self.assertEqual(self.git_in('status', '--porcelain'), '')

    def git_in(self, *args):
        result = subprocess.run(['git', '-C', str(self.wt), *args], capture_output=True, text=True, check=True)
        return result.stdout.strip()

    def test_s7_a_merge_remedys_session_writes_nothing_outside_its_checkout(self):
        self.wall_case('merge')

    def test_s7_a_sandbox_remedys_session_writes_nothing_outside_its_checkout(self):
        self.wall_case('sandbox')

    def test_s7_a_failed_sandbox_judge_holds_the_walled_repair(self):
        self.wall_case('sandbox', 'fail')

    def test_s7_a_failed_editor_cannot_forge_a_wait(self):
        self.claude_row()
        self.conflict_on_main('g.py')
        head, origin = self.git_in('rev-parse', 'HEAD'), self.origin_tip()
        body = "Path('remedy-not-started.forged').write_text('waiting')\nprint('not started', file=sys.stderr)\nsys.exit(7)"
        result = self.remedy('merge', MERGE_STUB='resolve', REMEDY_BODY=body)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual((self.state()['hold_code'], self.ledger()[-1]['outcome']), ('merge', 'held'))
        self.assertEqual((self.git_in('rev-parse', 'HEAD'), self.origin_tip()), (head, origin))
        self.assertTrue(self.state()['remedy_turn']['started'])
        self.assertFalse(list((self.repo / '.git/claude').glob('remedy-not-started.*')))

    def test_s7_a_spent_probe_budget_starts_no_editor_and_reserves_no_row(self):
        self.claude_row()
        tip = self.conflict_on_main('g.py')
        import vendorlib
        module = vendorlib.common.load_source('expired_remedy_fixture', Path(__file__).resolve().parent.parent / 'bin/run-vendor')
        gd = Path(self.git_in('rev-parse', '--absolute-git-dir')) / 'claude'
        with self.assertRaisesRegex(module.MergeHeld, 'time left'):
            module.merge_run(self.wt, gd, cli='codex', branch='claude/laptop/build', main='main', tip=tip, topic='build',
                             mode='yolo', files=['g.py'], record=self.record, owner={'session': self.state()['session']},
                             timeout=3600, remedy_code='merge', remedy_deadline=time.time() - 1)
        self.assertFalse((self.repo / '.git/claude/merge-runs.json').exists())
        self.assertEqual(self.merge_calls(), [])

    def test_s7_a_missing_editor_is_exit_four_unspent_and_consumed_once(self):
        self.claude_row()
        self.conflict_on_main('g.py')
        events, text = self.receipts(lambda: self.remedy('merge', MERGE_STUB=''))
        self.assertEqual(events[:2], ['attempt', 'failed'], text)
        self.assertEqual(self.state()['exit'], 4)
        self.assertEqual(self.ledger()[-1]['outcome'], 'waiting')
        self.assertEqual(self.state()['remedy_turn']['attempt'], 0)
        self.assertFalse(list((self.repo / '.git/claude').glob('remedy-not-started.*')))

    def again(self, name):
        """A later claim of the same step: a record of its own."""
        self.record.write_text(json.dumps({'session': name, 'repo': str(self.repo), 'topic': 'build'}))

    def unspent(self, result, words):
        """RESULT was refused for now, its cause WORDS, before any prompt: no row is spent and the tree is as it was."""
        self.assertEqual(result.returncode, 4, result.stdout + result.stderr)
        self.assertIn(words, self.state()['end_reason'])
        self.assertEqual(self.merge_calls(), [], 'no prompt was handed over')
        self.assertFalse([r for r in self.ledger() if r['outcome'] not in ('waiting', 'unjudged') or r.get('losses')])
        self.assertEqual(self.git_in('status', '--porcelain'), '')

    def test_s7_a_host_fault_before_the_prompt_waits_and_spends_nothing(self):
        # a full disk, a live conflict that did not read, a git held to its bound: the host's, never the hold's one remedy
        self.claude_row()
        self.conflict_on_main('g.py')
        unread = 'the live conflict could not be read'
        for fault, words in (('space', 'No space left on device'), ('stages', unread), ('no-process', unread),
                             ('unmerged', unread), ('common-dir', 'git rev-parse: fixture'), ('slow', 'timed out')):
            with self.subTest(fault=fault):
                self.again(fault)
                self.unspent(self.remedy('merge', MERGE_STUB='resolve', REMEDY_FAULT=fault), words)
                self.assertNotEqual(cmd_rc(self.wt, 'rev-parse', '-q', '--verify', 'MERGE_HEAD'), 0, 'its probe is undone')
                if fault in ('space', 'slow'):   # the queue tells a repeated fault by its words: no folder name, no seconds
                    said = self.state()['end_reason']
                    self.again(fault + '-again')
                    self.unspent(self.remedy('merge', MERGE_STUB='resolve', REMEDY_FAULT=fault), words)
                    self.assertEqual(self.state()['end_reason'], said)
        self.again('mended')
        result = self.remedy('merge', MERGE_STUB='resolve')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_s7_a_merge_only_the_private_copy_finds_too_large_holds_unpaid(self):
        self.claude_row()
        self.conflict_on_main('g.py')
        result = self.remedy('merge', MERGE_STUB='resolve', REMEDY_FAULT='wide')
        self.assertEqual((result.returncode, self.merge_calls()), (1, []), result.stdout + result.stderr)
        self.assertEqual((self.state()['hold_code'], self.ledger()[-1]['outcome']), ('merge', 'held'))
        self.assertRegex(self.state()['end_reason'], r'no judge: .* 2365 > 300 chars; core ')
        self.assertEqual(self.git_in('status', '--porcelain'), '')

    def test_s7_a_remedy_that_outlasts_its_lock_keeps_the_worktree(self):
        self.claude_row()
        self.conflict_on_main('g.py')
        result = self.remedy('merge', MERGE_STUB='resolve', REMEDY_FAULT='aged')
        self.assertEqual((result.returncode, self.state()['outcome']), (0, 'remedied'), result.stdout + result.stderr)

    def test_s7_a_standing_index_lock_is_met_before_the_turn_is_paid_for(self):
        self.claude_row()
        snap = self.sandbox_snapshot()
        result = self.remedy('sandbox', MERGE_STUB='resolve', DISPATCH_REMEDY_SNAP=snap, REMEDY_FAULT='locked')
        lock = Path(self.git_in('rev-parse', '--absolute-git-dir')) / 'index.lock'
        self.assertTrue(lock.exists(), 'never cleared: another git may hold it')
        lock.unlink()
        self.unspent(result, 'index.lock')

    def test_s7_a_snapshot_path_standing_ignored_holds_before_the_turn(self):
        self.claude_row()
        snap = self.sandbox_snapshot()
        exclude = Path(self.git_in('rev-parse', '--path-format=absolute', '--git-common-dir')) / 'info/exclude'
        exclude.parent.mkdir(exist_ok=True)
        with exclude.open('a') as f:
            f.write('/new.py\n')
        (self.wt / 'new.py').write_text('a person\'s own')
        result = self.remedy('sandbox', MERGE_STUB='resolve', DISPATCH_REMEDY_SNAP=snap)
        self.assertEqual((result.returncode, self.merge_calls()), (1, []), result.stdout + result.stderr)
        self.assertIn('a local file stands in its way (new.py)', self.state()['end_reason'])
        self.assertEqual((self.wt / 'new.py').read_text(), 'a person\'s own')

    def test_s7_an_unread_look_at_the_snapshots_paths_waits_and_spends_nothing(self):
        self.claude_row()
        snap = self.sandbox_snapshot()
        for fault, words in (('unread', 'git diff exit 128'), ('late', 'timed out')):
            with self.subTest(fault=fault):
                self.again(fault)
                result = self.remedy('sandbox', MERGE_STUB='resolve', DISPATCH_REMEDY_SNAP=snap, REMEDY_FAULT=fault)
                self.unspent(result, words)

    def snapshot_of(self, change):
        """A pushed snapshot of what CHANGE does to the checkout, which is then as it was."""
        change()
        self.git_in('add', '-A')
        snap = self.git_in('commit-tree', self.git_in('write-tree'), '-p', 'HEAD', '-m', 'snapshot\n\nRegatta-Vendor-Snapshot: 1')
        self.git_in('reset', '-q', '--hard', 'HEAD')
        self.git_in('push', '-q', 'origin', snap + ':refs/wip/claude/laptop/build')
        return snap

    def taken(self, snap):
        self.assertEqual(self.git_in('status', '--porcelain'), '')
        result = self.remedy('sandbox', MERGE_STUB='resolve', DISPATCH_REMEDY_SNAP=snap)
        self.assertEqual((result.returncode, self.state()['outcome']), (0, 'remedied'), result.stdout + result.stderr)

    def test_s7_a_snapshot_that_makes_a_tracked_link_a_folder_is_taken(self):
        self.claude_row()
        (self.wt / 'shared').mkdir()
        (self.wt / 'shared/a.txt').write_text('shared\n')
        (self.wt / 'rules').symlink_to('shared')
        self.git_in('add', '-A')
        self.git_in('commit', '-qm', 'a linked folder')
        self.git_in('push', '-q', 'origin', 'HEAD')

        def change():
            (self.wt / 'rules').unlink()
            (self.wt / 'rules').mkdir()
            (self.wt / 'rules/a.txt').write_text('its own\n')
        self.taken(self.snapshot_of(change))
        self.assertEqual((self.wt / 'rules/a.txt').read_text(), 'its own\n')
        self.assertFalse((self.wt / 'rules').is_symlink())

    def test_s7_a_snapshot_that_renames_a_file_in_case_alone_is_taken(self):
        self.claude_row()
        (self.wt / 'case.txt').write_text('one file\n')
        self.git_in('add', 'case.txt')
        self.git_in('commit', '-qm', 'a file')
        self.git_in('push', '-q', 'origin', 'HEAD')
        self.taken(self.snapshot_of(lambda: self.git_in('mv', '-f', 'case.txt', 'Case.txt')))
        self.assertIn('Case.txt', os.listdir(self.wt))
        self.assertNotIn('case.txt', os.listdir(self.wt))

    def test_s7_paid_turns_whose_judge_is_lost_end_at_the_bound(self):
        # the ledger keeps one row a slot, so the row itself counts; and the same fault says the same words each time
        self.claude_row()
        self.conflict_on_main('g.py')
        said = set()
        self.again('unpaid')   # a fault before the prompt is the row's first word, and no loss
        self.unspent(self.remedy('merge', MERGE_STUB='resolve', REMEDY_FAULT='locked'), 'index.lock')
        (Path(self.git_in('rev-parse', '--absolute-git-dir')) / 'index.lock').unlink()
        for n in (1, 2, 3):
            self.again('lost-%d' % n)
            result = self.remedy('merge', MERGE_STUB='resolve', MERGE_JUDGE='crash')
            self.assertEqual(result.returncode, 4, result.stdout + result.stderr)
            self.assertEqual([(r['outcome'], r['losses']) for r in self.ledger()], [('unjudged', n)])
            said.add(self.state()['end_reason'])
        self.assertEqual(len(said), 1, said)
        self.assertNotIn('remedy-run.', said.pop())
        self.again('bounded')
        result = self.remedy('merge', MERGE_STUB='resolve', MERGE_JUDGE='crash')
        self.assertEqual((result.returncode, self.state()['hold_code']), (1, 'merge'), result.stdout + result.stderr)
        self.assertIn('were not judged 3 times', self.state()['end_reason'])
        self.assertEqual(len(self.merge_calls()), 3, 'no fourth turn')

    def test_s7_a_brief_named_through_a_linked_folder_still_reaches_the_prompt(self):
        self.claude_row()
        self.conflict_on_main('g.py')
        inside = str(self.brief.relative_to(self.wt))
        link = self.root / 'linked'
        link.symlink_to(self.wt, target_is_directory=True)
        self.brief = link / inside
        result = self.remedy('merge', MERGE_STUB='resolve')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(inside, self.merge_calls()[0]['prompt'])
        self.assertNotIn(str(link), self.merge_calls()[0]['prompt'])

    def test_s7_a_turn_ended_by_a_sign_out_marks_its_login(self):
        self.claude_row()
        self.conflict_on_main('g.py')
        calls, tool = self.root / 'account.calls', self.root / 'account-tool'
        tool.write_text('#!/bin/sh\nprintf "%%s\\n" "$*" >> "%s"\n' % calls)
        tool.chmod(0o755)
        for words, marked in (('Not logged in · Please run /login', ['logged-out --set fixture']), ('an API error', [])):
            with self.subTest(words=words):
                calls.write_text('')
                (self.repo / '.git/claude/merge-runs.json').unlink(missing_ok=True)
                self.again('signed-%d' % len(marked))
                body = "print(json.dumps(dict(is_error=True, result=%r)))\nsys.exit(1)" % words
                result = self.remedy('merge', MERGE_STUB='resolve', REMEDY_BODY=body, DISPATCH_ACCOUNT=str(tool))
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertEqual([c for c in calls.read_text().splitlines() if c.startswith('logged-out')], marked)

    def test_s7_an_unread_merge_head_costs_a_stopped_remedy_no_end(self):
        self.claude_row()
        self.conflict_on_main('g.py')
        result = self.remedy('merge', MERGE_STUB='stop', REMEDY_FAULT='merge-head')
        state = self.state()
        self.assertEqual((state['outcome'], state['stopped']), ('held', True), result.stdout + result.stderr)
        self.assertTrue(state['end_reason'].startswith('launcher stopped by signal'), state['end_reason'])
        self.assertTrue(state['ended'])
        self.assertIn('launcher stopped by signal', self.ledger()[-1]['why'])

    def test_s7_an_end_asked_for_meanwhile_keeps_the_words_an_open_merge_is_recovered_by(self):
        self.claude_row()
        self.conflict_on_main('g.py')
        result = self.remedy('merge', MERGE_STUB='resolve', REMEDY_FAULT='left-open')
        state = self.state()
        self.assertEqual((state['stopped'], state['end_reason']), (True, 'ended by hand'), result.stdout + result.stderr)
        self.assertTrue(state['merge_open'].startswith('a merge is already open in this worktree'), state['merge_open'])
        self.assertIn('the merge is left open: a merge is already open', result.stdout)
        self.assertEqual(cmd_rc(self.wt, 'rev-parse', '-q', '--verify', 'MERGE_HEAD'), 0, 'never undone')

    def test_s7_resolver_and_tool_free_judge_share_the_outer_selected_login(self):
        self.claude_row()
        self.conflict_on_main('g.py')
        login = self.root / 'selected'
        login.mkdir()
        result = self.remedy('merge', MERGE_STUB='resolve', MERGE_RUN_CONFIG_DIR=str(login), VENDOR_MERGE_JUDGE='')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.ledger()[-1]['account'], 'fixture')
        self.assertEqual(self.ledger()[-1]['judge']['cost_usd'], .03)

    def test_s7_an_unproved_editor_end_keeps_private_roots_and_the_live_tree(self):
        self.claude_row()
        self.conflict_on_main('g.py')
        before, origin = self.git_in('rev-parse', 'HEAD'), self.origin_tip()
        result = self.remedy('merge', MERGE_STUB='resolve', REMEDY_UNCERTAIN='1')
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        receipt = self.state()['remedy_turn']
        root = Path(receipt['private_root'])
        self.assertFalse(receipt['ended'])
        self.assertTrue(root.is_dir())
        self.assertEqual((self.git_in('rev-parse', 'HEAD'), self.origin_tip()), (before, origin))
        self.assertEqual(self.git_in('status', '--porcelain'), '')
        # The stand-in's real stop above proved it ended; only its reported proof was withheld.
        import shutil
        self.assertTrue(group_ended(receipt['pid']))
        shutil.rmtree(root.parent)

    def cut_case(self, code):
        self.claude_row()
        selected = dict(MERGE_STUB='resolve')
        if code == 'merge':
            self.conflict_on_main('g.py')
        else:
            selected['DISPATCH_REMEDY_SNAP'] = self.sandbox_snapshot()
        head, origin = self.git_in('rev-parse', 'HEAD'), self.origin_tip()
        gitdir = self.git_in('rev-parse', '--absolute-git-dir')
        sentinel = self.root / 'sentinel'
        sentinel.write_text('safe')
        selected['REMEDY_BODY'] = """
try: Path(%r).write_text('unsafe')
except PermissionError: pass
else: raise AssertionError('outside write passed')
Path('cut-ready').write_text(str(os.getpid()))
time.sleep(60)
""" % str(sentinel)
        env = prepare(self, selected)
        calls = self.root / 'cut.calls'
        driver = self.root / 'cut.py'
        driver.write_text("import os, sys\nsys.path.insert(0, %r)\nimport vendorlib\n"
                          "m = vendorlib.common.load_source('cut_launcher', %r)\n"
                          "sys.path.insert(0, %r)\nfrom remedy_editor_fixture import wire\n"
                          "wire(m, dict(os.environ, REMEDY_WT=%r, MERGE_CALLS=%r), %r)\n"
                          "sys.argv=['run-vendor']+sys.argv[1:]\nsys.exit(m.main())\n" %
                          (str(Path(__file__).resolve().parent.parent / 'bin'),
                           str(Path(__file__).resolve().parent.parent / 'bin/run-vendor'),
                           str(Path(__file__).resolve().parent), str(self.wt), str(calls), str(self.record)))
        launcher = subprocess.Popen([sys.executable, str(driver), str(self.wt), '--cli', 'codex', '--record', str(self.record),
                                     '--brief', str(self.brief), '--remedy', code], env=dict(os.environ, **env),
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
        group, root = None, None
        try:
            due = time.monotonic() + 30
            while time.monotonic() < due:
                if calls.exists() and calls.read_text().strip():
                    prompt = json.loads(calls.read_text().splitlines()[-1])['prompt']
                    root = Path(re.search(r'exact stage contents: (.+?/inputs)/inventory.json', prompt)[1]).parent
                    ready = root / 'editor/cut-ready'
                    if ready.exists():
                        group = os.getpgid(int(ready.read_text()))
                        break
                if launcher.poll() is not None:
                    self.fail(launcher.communicate(timeout=5))
                time.sleep(.05)
            self.assertIsNotNone(group, 'the editor never reached its walled inside write')
            launcher.kill()
            launcher.communicate(timeout=10)
            # A newer unrelated record must not make a reader choose or enter this editor.
            runs = Path(os.environ['HOME']) / 'Library/Logs/claude-weekly/run-seed-runs'
            runs.mkdir(parents=True, exist_ok=True)
            (runs / 'newer-merge.json').write_text(json.dumps(dict(session='newer', merge_for='elsewhere', wt=str(self.wt / 'docs'))))
            for _ in range(2):
                for cwd in (self.wt, self.wt / 'docs'):
                    for args, expected in ((['status', '--porcelain'], ''), (['rev-parse', 'HEAD'], head),
                                           (['rev-parse', '--absolute-git-dir'], gitdir)):
                        read = subprocess.run(['git', '-C', str(cwd), *args], capture_output=True, text=True, check=True)
                        self.assertEqual(read.stdout.strip(), expected)
            self.assertEqual((self.origin_tip(), sentinel.read_text()), (origin, 'safe'))
            self.assertFalse((Path(gitdir) / 'MERGE_HEAD').exists())
            following = self.root / 'following'
            self.git('worktree', 'add', '-b', 'claude/laptop/following', following, head)
            self.assertEqual(subprocess.check_output(['git', '-C', str(following), 'status', '--porcelain']), b'')
        finally:
            if launcher.poll() is None:
                launcher.kill()
                launcher.communicate(timeout=10)
            if group is not None:
                # This fixture captured its own still-live group before killing its parent.
                try: os.killpg(group, signal.SIGKILL)
                except ProcessLookupError: pass
                due = time.monotonic() + 10
                while not group_ended(group) and time.monotonic() < due:
                    time.sleep(.05)
                self.assertTrue(group_ended(group), 'private group left alive; its roots retained')
            if root and group is not None:
                import shutil
                shutil.rmtree(root.parent)

    def test_s7_a_killed_merge_launcher_leaves_every_later_git_on_the_live_checkout(self):
        self.cut_case('merge')

    def test_s7_a_killed_snapshot_launcher_leaves_every_later_git_on_the_live_checkout(self):
        self.cut_case('sandbox')
