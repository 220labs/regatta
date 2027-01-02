#!/usr/bin/env bash
# check --ci: strict peer stubs, disposable git repos and HOME; no network or real push.
# Optional case names: bash tests/test_check_ci.sh CheckCI.test_green
set -eu
. "$(cd "$(dirname "$0")" && pwd)/cached_start.sh"   # the Python tools below start from the bytecode cache
export CHECK_CI_BIN="$(cd "$(dirname "$0")/../bin" && pwd)"
python3 "$CHECK_CI_BIN/../tests/test_ci_wait_budget.py"
python3 - "$@" <<'PY'
from contextlib import nullcontext
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import types
import unittest

B = Path(os.environ['CHECK_CI_BIN'])

STUB = r'''
import json, os, subprocess, sys, urllib.parse
from pathlib import Path
a = sys.argv[1:]
state = Path(os.environ['CI_STATE'])
d = json.loads(state.read_text())
kind = Path(sys.argv[0]).name
if kind == 'ps':
    sys.exit(1)   # as a sandbox refuses it: check_owner.py then watches nobody (test_check.sh and one case here do)
with open(os.environ['CI_CALLS'], 'a') as f:
    f.write(json.dumps([kind] + a) + '\n')
def save(): state.write_text(json.dumps(d))
rest_kind = None
def emit(v):
    if rest_kind == 'checks':
        conclusion = dict(pending=None, **{'pass': 'success', 'fail': 'failure',
                                          'cancel': 'cancelled', 'skipping': 'skipped'})
        v = dict(check_runs=[dict(name=r['name'], status='in_progress' if r['bucket'] == 'pending' else 'completed',
                                 conclusion=conclusion[r['bucket']], details_url=r['link']) for r in v])
    if rest_kind:
        print('HTTP/2.0 200 OK\nContent-Type: application/json')
        if rest_kind == 'checks' and d.get('poll_allowances'):
            for key, value in d['poll_allowances'].pop(0).items():
                print('X-RateLimit-' + key + ': ' + str(value))
            save()
        print()
    print(json.dumps(v))
def invalid():
    with open(os.environ['CI_INVALID'], 'a') as f: f.write(repr([kind] + a) + '\n')
    sys.exit(2)
if kind == 'git':
    if a and a[0] == 'fetch':
        if a != ['fetch', '--no-tags', 'origin', '+refs/heads/main:refs/remotes/origin/main']: invalid()
        sys.exit(1 if d.get('offline') else 0)
    if a and a[0] == 'push' and a[1:2] and a[1].startswith('--force-with-lease='):
        # a DIRTY PR's rebase (dirty-pr-ci-wait): over the head the PR read, by its sha, never a blind force
        here = subprocess.check_output([os.environ['CI_REAL_GIT'], 'rev-parse', 'HEAD'], text=True).strip()
        was = d.get('pr_head', d.get('pushed_head', d.get('initial_head')))
        if a != ['push', '--force-with-lease=refs/heads/claude/test/check-ci:' + was, 'origin',
                 here + ':refs/heads/claude/test/check-ci']: invalid()
        if d.get('lease_refused'): sys.exit(1)
        d.update(pushed=True, pushed_head=here, leased=True); d.pop('pr_head', None); save(); sys.exit(0)
    if a and a[0] == 'push':
        here = subprocess.check_output([os.environ['CI_REAL_GIT'], 'rev-parse', 'HEAD'], text=True).strip()
        # the head check judged, by its sha: a commit made during a retry's pause is never pushed
        if a != ['push', 'origin', here + ':refs/heads/claude/test/check-ci']: invalid()
        if d.get('push_refused') or (d.get('refuse_second_push') and d.get('pushed')):
            print('remote with ' + os.environ.get('GH_TOKEN', ''), file=sys.stderr)
            sys.exit(1)
        d['pushed'] = True
        d['pushed_head'] = subprocess.check_output([os.environ['CI_REAL_GIT'], 'rev-parse', 'HEAD'], text=True).strip()
        d.pop('pr_head', None)
        save(); sys.exit(0)
    if a and a[0] == 'ls-remote':
        # origin's branch as the fixture holds it: the PR's head, or what an earlier push sent
        if a != ['ls-remote', 'origin', 'refs/heads/claude/test/check-ci']: invalid()
        if d.get('ls_refused'): sys.exit(128)
        at = d.get('pr_head', d.get('pushed_head', d.get('initial_head')))
        if at: print(at + '\trefs/heads/claude/test/check-ci')
        sys.exit(0)
    os.execv(os.environ['CI_REAL_GIT'], [os.environ['CI_REAL_GIT']] + a)
if kind != 'gh': invalid()
if a[:1] == ['api'] and len(a) >= 5 and a[2:5] == ['--method', 'GET', '--include']:
    if len(a) != 5: invalid()  # conditional requests have dedicated cases below
    path = a[1]
    rest_kind = 'api'
    a = ['rest', path]
    if '/check-runs?filter=latest&per_page=100&page=1' in path:
        rest_kind = 'checks'
        a = ['rest', 'checks']
    elif path.startswith('repos/example/checks/commits/') and path.endswith('/status?per_page=100&page=1'):
        emit(dict(statuses=d.get('statuses', []))); sys.exit(0)
if a in (['api', 'repos/example/checks/branches/main/protection/required_status_checks'],
         ['api', 'repos/example/checks/branches/main']):
    if d.get('api_refused'): sys.exit(1)
    if d.get('api_404') and a[1].endswith('/branches/main'):
        if 'api_branch' not in d: sys.stderr.write('gh: Not Found (HTTP 404)\n'); sys.exit(1)
        emit(d['api_branch']); sys.exit(0)
    if d.get('api_404'): sys.stderr.write('gh: %s (HTTP 404)\n' % d['api_404']); sys.exit(1)
    emit(d.get('required_rule', {'checks': [{'context': 'mac-tests'}, {'context': 'linux-tests'}]}))
    sys.exit(0)
if a[:1] == ['api'] and a[1].startswith('repos/example/checks/actions/jobs/') and a[1].endswith('/logs'):
    # a job's own log, as the real gh answers it (2026-12-24): a log with terminal escapes is refused without the flag,
    # a log that is not there is `gh: HTTP 404` over the store's XML, and GH_DEBUG=api's lines come first on stderr
    flag = a[2:] == ['--allow-escape-sequences']
    if a[2:] and not flag: invalid()
    if flag and d.get('gh_old'):
        print('unknown flag: --allow-escape-sequences\n\nUsage:  gh api <endpoint> [flags]', file=sys.stderr); sys.exit(1)
    log = d.get('job_logs', {}).get(a[1].split('/')[-2], 503)
    if isinstance(log, int):
        print('<?xml version="1.0" encoding="utf-8"?><Error><Code>BlobNotFound</Code></Error>')
        print('< HTTP/2.0 %d\n\n* Request took 3ms\ngh: HTTP %d' % (log, log), file=sys.stderr); sys.exit(1)
    if '\x1b' in log and not flag and not d.get('gh_old'):
        print('the response contains terminal escape sequences; pass --allow-escape-sequences to output it anyway',
              file=sys.stderr); sys.exit(1)
    sys.stdout.write(log); sys.exit(0)
if a[:1] == ['api'] and len(a) == 2 and a[1].startswith('repos/example/checks/'):
    # the Actions jobs a red or pending row links (hosted-ci-never-blocks): ran ones by default
    path = a[1][len('repos/example/checks/'):]
    jobs = d.get('jobs', {})
    ran = lambda i: dict(id=int(i), status='completed', conclusion='failure', runner_name='mac-1',
                         labels=['self-hosted'], steps=[dict(name='Set up job')])
    if path.startswith('actions/jobs/'):
        i = path.rsplit('/', 1)[1]
        if d.get('job_refused'): sys.exit(1)
        if d.get('kill_at_job'):
            # an outside kill while a red's jobs are read, once ci-local-passed stands (or a few seconds, when the
            # helper withdrew it first): its caller is the helper
            import signal, time as _t
            for _ in range(30):
                if os.path.exists(d['kill_at_job']): break
                _t.sleep(0.2)
            os.kill(os.getppid(), signal.SIGKILL); sys.exit(1)
        emit(jobs.get(i, ran(i))); sys.exit(0)
    if path.startswith('actions/runs/') and path.split('/')[2].isdigit() and path.count('/') == 2:
        r = path.split('/')[2]
        # the run's head: the PR's unless a case names another (gather may link a waited-on older head's run)
        run_head = d.get('run_heads', {}).get(r) or d.get('pr_head', d.get('pushed_head', d.get('initial_head'))) \
            or subprocess.check_output([os.environ['CI_REAL_GIT'], 'rev-parse', 'HEAD'], text=True).strip()
        emit(dict(id=int(r), status=d.get('run_status', {}).get(r, 'completed'), head_sha=run_head,
                  run_attempt=d.get('run_attempts', {}).get(r, 1))); sys.exit(0)
    if path.startswith('actions/runs/') and '/jobs?filter=all&per_page=100' in path:
        r = path.split('/')[2]
        emit(dict(jobs=d.get('attempts', {}).get(r, []))); sys.exit(0)
    if path.startswith('actions/runs/') and '/jobs?per_page=100' in path:
        r = path.split('/')[2]
        if d.get('run_jobs_refused'): sys.exit(1)
        listed = [jobs.get(i, ran(i)) for i in d.get('run_jobs', {}).get(r, [])]
        if '&page=' in path or 'run_total' not in d: emit(dict(jobs=listed)); sys.exit(0)
        emit(dict(jobs=listed, total_count=d['run_total'])); sys.exit(0)
    if path.startswith('commits/') and '/check-runs?check_name=' in path:
        # every check run of a name on a head (filter=all), its history: none unless a case says
        name = urllib.parse.unquote(path.split('check_name=')[1].split('&')[0])
        emit(dict(check_runs=d.get('check_history', {}).get(name, []))); sys.exit(0)
    if path.startswith('commits/') and '/statuses?per_page=100' in path:
        emit(d.get('status_history', [])); sys.exit(0)
    if path.startswith('check-runs/') and path.endswith('/annotations'):
        if d.get('annotations_refused'): sys.exit(1)
        emit(d.get('annotations', {}).get(path.split('/')[1], [])); sys.exit(0)
    invalid()
if not rest_kind:
    if len(a) < 2 or a[-2:] != ['--repo', 'example/checks']: invalid()
    a = a[:-2]
branch = 'claude/test/check-ci'
if a[:3] in (['pr', 'view', branch], ['pr', 'edit', branch]):   # gh finds an open PR by its branch too
    if not d.get('pr'): sys.exit(1)
    a[2] = '17'
head = subprocess.check_output([os.environ['CI_REAL_GIT'], 'rev-parse', 'HEAD'], text=True).strip()
remote_head = d.get('pr_head', d.get('pushed_head', d.get('initial_head', head)))
def dirty():
    # GitHub's DIRTY, as a case states it: `dirty` reads DIRTY while the PR's head lacks origin/main's tip;
    # `merge_state` is a fixed answer (a stale DIRTY); `main_moves_to` moves origin/main at the first head read
    if d.get('merge_state'): return d['merge_state'] == 'DIRTY'
    if d.get('dirty_views'): return d.get('views', 0) <= d['dirty_views']
    if not d.get('dirty'): return False
    return subprocess.run([os.environ['CI_REAL_GIT'], 'merge-base', '--is-ancestor', 'refs/remotes/origin/main',
                           remote_head], capture_output=True).returncode != 0
def pull(sha=remote_head, **extra):
    p = dict(number=17, draft=d.get('draft', False), state='open',
             head=dict(sha=sha, ref=branch, repo=dict(full_name='example/checks')),
             base=dict(ref='main'), labels=d.get('labels', []))
    p.update(extra)
    return p
query = 'head=example%3Aclaude%2Ftest%2Fcheck-ci&state=STATE&base=main&per_page=100&page=1'
if a == ['rest', 'repos/example/checks/pulls?' + query.replace('STATE', 'open')]:
    if d.get('offline'): sys.exit(1)
    # listed_body: the list read's copy when a case makes it older than the live body (a stale dict)
    body = d.get('listed_body', d.get('body', 'curated by `/finish`' if d.get('ready') else '<!-- wharf-runs check --ci -->'))
    emit([pull(body=body)] if d.get('pr') and not d.get('hide_created_pr') else [])
elif a == ['rest', 'repos/example/checks/pulls?' + query.replace('STATE', 'closed')]:
    emit([pull(merged_at='2026-12-01T00:00:00Z')] if d.get('landed') else [])
elif a == ['label', 'create', 'hold', '--color', 'B60205', '--description', 'automerge stays off while set']:
    sys.exit(1)  # an existing label, as the real gh returns
elif a == ['label', 'create', 'ci-asked', '--color', '0E8A16', '--description', 'check asked for CI on a held PR']:
    sys.exit(1)  # an existing label, as the real gh returns
elif a[:5] == ['pr', 'edit', '17', '--add-label', 'hold']:
    if len(a) != 5:
        if len(a) != 7 or a[5] != '--body-file' or not Path(a[6]).is_file(): invalid()
        if d.get('body_refused'): sys.exit(1)
    if d.get('label_refused') or (d.get('hold_refused_after_push') and d.get('pushed')): sys.exit(1)
    if len(a) == 7: d['body'] = Path(a[6]).read_text().strip()
    labels = [l for l in d.get('labels', []) if l.get('name') != 'hold'] + [dict(name='hold')]
    d.update(held=True, labels=labels); save()
elif a == ['label', 'create', 'ci-round', '--color', 'C5DEF5', '--description', "check-linux runs only what this round's change reaches"]:
    sys.exit(1)  # an existing label, as the real gh returns
elif a in (['pr', 'edit', '17', '--add-label', 'ci-round'], ['pr', 'edit', '17', '--remove-label', 'ci-round']):
    if d.get('round_label_refused'): sys.exit(1)
    labels = [l for l in d.get('labels', []) if l.get('name') != 'ci-round'] + ([dict(name='ci-round')] if a[3] == '--add-label' else [])
    d.update(labels=labels); save()
elif len(a) == 5 and a[:4] == ['pr', 'edit', '17', '--body-file'] and Path(a[4]).is_file():
    if d.get('body_refused'): sys.exit(1)
    d['body'] = Path(a[4]).read_text().strip(); save()
elif a[:5] == ['pr', 'edit', '17', '--add-label', 'ci-asked']:
    if len(a) != 5:
        if len(a) != 7 or a[5] != '--body-file' or not Path(a[6]).is_file(): invalid()
        if d.get('body_refused'): sys.exit(1)
    if d.get('ask_refused'): sys.exit(1)
    if len(a) == 7: d['body'] = Path(a[6]).read_text().strip()
    labels = [l for l in d.get('labels', []) if l.get('name') != 'ci-asked'] + [dict(name='ci-asked')]
    d.update(asked=True, labels=labels); save()
elif a[:5] == ['pr', 'edit', '17', '--remove-label', 'ci-asked']:
    if len(a) != 5:
        if len(a) != 7 or a[5] != '--body-file' or not Path(a[6]).is_file(): invalid()
        if d.get('body_refused'): sys.exit(1)
    if d.get('unask_refused'): sys.exit(1)
    if len(a) == 7: d['body'] = Path(a[6]).read_text().strip()
    labels = [l for l in d.get('labels', []) if l.get('name') != 'ci-asked']
    d.update(asked=False, labels=labels); save()
elif a == ['pr', 'ready', '17']:
    if not d.get('held') or '<!-- wharf-runs check --ci -->' not in d.get('body', ''): invalid()
    if d.get('ready_refused'): print(d.get('ready_stderr', ''), file=sys.stderr); sys.exit(1)
    d['draft'] = False; save()
elif a[:2] == ['pr', 'create']:
    expected = ['pr', 'create', '--draft', '--head', branch, '--base', 'main',
                '--label', 'hold,ci-asked' + ('' if os.environ.get('CHECK_CI_FULL') else ',ci-round'),
                '--title', 'WIP: check ci', '--body-file']
    if a[:-1] != expected or not Path(a[-1]).is_file(): invalid()
    body = Path(a[-1]).read_text()
    if '<!-- wharf-runs check --ci -->' not in body: invalid()
    if d.get('no_pr'): sys.exit(1)
    if not d.get('pushed'): invalid()
    if d.get('create_label_refused'):
        d.update(pr=True, draft=True, held=False, body=body, labels=[]); save(); sys.exit(1)
    d.update(pr=True, draft=True, held=True, asked=True, body=body, labels=[dict(name='hold'), dict(name='ci-asked')]); save()
    print('https://github.com/example/checks/pull/17')
elif a == ['pr', 'view', '17', '--json', 'body,headRefOid,labels']:
    # ask_ci's live read before it writes the pin
    if d.get('live_view_refused'): sys.exit(1)
    emit(dict(body=d.get('body', 'curated by `/finish`' if d.get('ready') else '<!-- wharf-runs check --ci -->'),
              headRefOid=d.get('live_head', remote_head), labels=d.get('labels', [])))
elif a == ['pr', 'view', '17', '--json', 'body']:
    if d.get('body_view_refused'): sys.exit(1)
    body = d.get('unask_body')
    if body is None:
        body = d.get('body', 'curated by `/finish`' if d.get('ready') else '<!-- wharf-runs check --ci -->')
    emit(dict(body=body))
elif a == ['rest', 'repos/example/checks/pulls/17']:
    if d.get('head_view_refused'): sys.exit(1)
    d['merge_views'] = d.get('merge_views', 0) + 1
    merge_state = ('unknown' if d.get('merge_view_refused') else
                   d['merge_states'].pop(0).lower() if d.get('merge_states') else
                   'dirty' if dirty() else 'clean')
    d['views'] = d.get('views', 0) + 1
    if d.get('main_moves_to') and not d.get('main_moved'):
        subprocess.check_call([os.environ['CI_REAL_GIT'], 'update-ref', 'refs/remotes/origin/main', d['main_moves_to']])
        d['main_moved'] = True
    save()
    moved = d.get('moved') or (d.get('moved_after') and d['views'] >= 2)
    emit(pull(sha=d.get('live_head', 'other-head') if moved else remote_head, mergeable_state=merge_state))
elif a == ['rest', 'checks']:
    if d.get('kill_helper') and d.get('pushed'):
        # an outside kill of the helper (the low-memory killer) once the head is pushed: its caller is the helper
        import signal; os.kill(os.getppid(), getattr(signal, d.get('kill_signal', 'SIGKILL'))); sys.exit(1)
    if d.get('checks_error') or d.get('checks_errors', 0) > d.get('errs', 0):
        d['errs'] = d.get('errs', 0) + 1; save()
        msg = d.get('checks_stderr', 'HTTP 503')
        print(msg + ' ' + os.environ.get('GH_TOKEN', ''), file=sys.stderr); sys.exit(1)
    if d.get('checks_malformed'):
        print('HTTP/2.0 200 OK\nContent-Type: application/json\n')
        print(d['checks_malformed']); sys.exit(0)
    if (d.get('dirty') or d.get('dirty_views')) and dirty():
        # GitHub runs no workflow for a PR that conflicts with its base
        d['dirty_polls'] = d.get('dirty_polls', 0) + 1; save()
        emit([]); sys.exit(0)
    if not d.get('pushed') and not d.get('pre_green'):
        emit([dict(name='mac-tests', bucket='pending', link='')]); sys.exit(0)
    d['polls'] = d.get('polls', 0) + 1; save()
    if d.get('move_on_poll') == d['polls']:
        d['moved'] = True; save()
    if d.get('rerunning') and d.get('rerun_replacements'):
        # Reruns create new jobs; an old cancelled check URL can linger while its replacement runs or ends.
        d['rerun_reads'] = d.get('rerun_reads', 0) + 1
        active = d['rerun_reads'] <= d.get('rerun_active_reads', 0)
        for r in d['rerunning']:
            d.setdefault('run_attempts', {})[r] = 2
            d.setdefault('run_status', {})[r] = 'in_progress' if active else 'completed'
            d['run_jobs'][r] = [d['rerun_replacements'].get(i, i) for i in d['run_jobs'][r]]
        for old, new in d['rerun_replacements'].items():
            concl = 'failure' if d['rerun_outcome'] == 'lost' else d['rerun_outcome']
            job = dict(d['jobs'][old], id=int(new), run_attempt=2,
                       status='in_progress' if active else 'completed',
                       conclusion=None if active else concl)
            job['steps'] = [] if d['rerun_outcome'] in ('cancelled', 'lost') else [dict(name='Set up job', conclusion='success')]
            d['jobs'][new] = job
            if d['rerun_outcome'] == 'lost':
                d.setdefault('annotations', {})[new] = [dict(message='The self-hosted runner lost communication with the server')]
            d.setdefault('check_history', {})[job['name']] = [d['jobs'][old], job]
            if d['rerun_outcome'] == 'lost' and job.get('run_id') is not None:
                d.setdefault('attempts', {}).setdefault(str(job['run_id']), [d['jobs'][old], job])
        save()
    elif d.get('rerunning') and d.get('rerun_outcome'):
        d['rerun_reads'] = d.get('rerun_reads', 0) + 1
        if d['rerun_reads'] > d.get('rerun_stale_reads', 0):
            for r in d.pop('rerunning'):
                d.setdefault('run_attempts', {})[r] = 2
            if d['rerun_outcome'] == 'green' and d.get('rerun_status_lag'):
                # the run's jobs are green before gather posts: the status still reads attempt 1's failure
                d['rows_clear_at'] = d['polls'] + d['rerun_status_lag']
            elif d['rerun_outcome'] == 'green': d['rows'] = []
            if d.get('rerun_jobs_lag'):
                # the run reads attempt 2 before its jobs list does: attempt 1's cancel still listed, or the new
                # attempt's job still queued, for this many reads
                d['jobs_due'] = d['polls'] + d['rerun_jobs_lag']
                if d.get('rerun_jobs_lag_shape') == 'queued':
                    for job in d.get('jobs', {}).values():
                        job.update(run_attempt=2, status='queued', conclusion=None, steps=[])
            else:
                d['jobs_due'] = d['polls']
        save()
    if d.get('jobs_due') and d['polls'] >= d['jobs_due']:
        d.pop('jobs_due')
        for job in d.get('jobs', {}).values():
            if d['rerun_outcome'] == 'lost':
                if job.get('conclusion') in ('success', 'skipped', 'neutral'):
                    continue
                if job.get('run_id') is not None:
                    d.setdefault('attempts', {}).setdefault(str(job['run_id']), []).append(dict(job))
                job.update(run_attempt=2, status='completed', conclusion='failure', steps=[])
                continue
            job.update(run_attempt=2, status='completed')
            if d['rerun_outcome'] == 'green' and d.get('rerun_status_lag'):
                job.update(conclusion='success', steps=[dict(name='suite', conclusion='success')])
            elif d['rerun_outcome'] == 'red':
                job.update(conclusion='failure', steps=[dict(name='suite', conclusion='failure')])
            elif d.get('rerun_jobs_lag_shape') == 'queued':
                job.update(conclusion='cancelled')
        save()
    if d.get('rows_clear_at') and d['polls'] >= d['rows_clear_at']:
        d['rows'] = []; save()
    if d.get('slow') or d['polls'] <= d.get('slow_polls', 0) or d['polls'] >= d.get('slow_from', float('inf')):
        import time; time.sleep(60)
    if os.environ.get('CI_WAIT_SEEN'): Path(os.environ['CI_WAIT_SEEN']).touch()
    if d.get('no_checks') or d['polls'] <= d.get('no_checks_polls', 0):
        emit([]); sys.exit(0)
    text = subprocess.run([os.environ['CI_REAL_GIT'], 'show', 'origin/main:.github/main-protection.json'],
                          text=True, capture_output=True).stdout
    rule = (json.loads(text)['required_status_checks'] if text else d.get('required_rule',
               {'checks': [{'context': 'mac-tests'}, {'context': 'linux-tests'}]}))
    names = rule.get('checks', []) + [dict(context=n) for n in rule.get('contexts', [])]
    rows = [dict(name=n['context'], bucket='pass', link='') for n in names]
    if d['polls'] <= d.get('pending_polls', 0):   # CI still running for this many reads (vendor-ci-wait's poll case)
        rows[0]['bucket'] = 'pending'; emit(rows); sys.exit(0)
    if d.get('pending_once') and d['polls'] == 1:
        # gh --json returns 0 for pending rows; its non-JSON road returns 8.
        rows[0]['bucket'] = 'pending'; emit(rows); sys.exit(0)
    if d.get('red'):
        rows[0].update(bucket='fail', link='https://github.com/example/checks/actions/runs/10/job/20')
        rows.append(dict(name='suite (broken)', bucket='fail', link='https://github.com/example/checks/actions/runs/10/job/21'))
        if d.get('other_pending'): rows[1]['bucket'] = 'pending'
        if d.get('other_missing'): rows.pop(1)
        emit(rows); sys.exit(0)
    poll_rows = (d.get('rows_by_poll') or {}).get(str(d['polls']))
    if poll_rows is not None:
        d['rows'] = poll_rows; save()
    for i, (bucket, link) in enumerate(d.get('rows', [])):
        rows[i].update(bucket=bucket, link=link)
    if d.get('missing'): rows.pop()
    if d.get('skipped'): rows[0]['bucket'] = 'skipping'
    emit(rows)
elif len(a) == 4 and a[:2] == ['run', 'rerun'] and a[2].isdigit() and a[3] == '--failed':
    if d.get('rerun_refused'):
        print('HTTP 403 ' + os.environ.get('GH_TOKEN', ''), file=sys.stderr); sys.exit(1)
    d.setdefault('rerunning', []).append(a[2]); save()
elif a[:2] == ['run', 'view'] and a[2].isdigit() and a[3:4] == ['--log-failed'] and (
        len(a) == 4 or (len(a) == 6 and a[4] == '--job' and a[5].isdigit())):
    if d.get('head_after_log') == 'moved':
        d['pr_head'] = 'other-head'; save()
    elif d.get('head_after_log') == 'unreadable':
        d['head_view_refused'] = True; save()
    if d.get('log_failed_sleep'): import time; time.sleep(d['log_failed_sleep'])
    if d.get('log_failed_hex'): sys.stdout.buffer.write(bytes.fromhex(d['log_failed_hex'])); sys.exit(0)
    if d.get('log_failed_rate_once') and not d.get('log_failed_rated'):
        d['log_failed_rated'] = True; save()
        sys.stderr.buffer.write(b'HTTP/2.0 429 Too Many Requests\r\nRetry-After: 0\r\n\r\n'); sys.exit(1)
    if d.get('log_failed_stderr'):
        sys.stderr.buffer.write(d['log_failed_stderr'].encode('utf-8')); sys.exit(1)
    if d.get('log_failed') == 'refused': print('failed to get run log', file=sys.stderr); sys.exit(1)
    if 'log_failed' in d: sys.stdout.buffer.write(d['log_failed'].encode('utf-8')); sys.exit(0)   # '' for a cut job, as the real gh answers
    print('job\tstep\tFAIL expected [yes] got [no] ' + os.environ.get('GH_TOKEN', ''))
else: invalid()
'''


class CheckCI(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='check-ci-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.wt = self.root / 'repo'
        self.wt.mkdir()
        home = self.root / 'home'
        home.mkdir()
        self.bin = self.root / 'bin'
        self.bin.mkdir()
        self.state = self.root / 'state.json'
        self.calls = self.root / 'calls.jsonl'
        self.invalid = self.root / 'invalid'
        self.out = self.root / 'out'
        self.registry = self.root / 'repos.json'
        self.registry.write_text('{}')
        self.env = dict(os.environ, HOME=str(home), REGATTA_CONFIG=str(self.root / 'config'),
                        CLAUDE_REPOS_JSON=str(self.registry), GIT_CONFIG_GLOBAL=str(self.root / 'gitconfig'),
                        GIT_CONFIG_SYSTEM=os.devnull, PYTHONDONTWRITEBYTECODE='1', TMPDIR=str(self.root),
                        CHECK_LOGS=str(self.root / 'logs'), CHECK_PASS_TTL='0', CI_STATE=str(self.state), CI_CALLS=str(self.calls),
                        CI_INVALID=str(self.invalid), CI_REAL_GIT=shutil.which('git'),
                        LOCAL_MARK=str(self.root / 'local'), GH_TOKEN='fakekey')
        for k in list(self.env):
            if k.startswith(('CLAUDE_', 'DISPATCH_', 'REGATTA_UNATTENDED', 'AUTOFINISH_CALLER_UNATTENDED', 'HEADROOM_', 'CHECK_CI_', 'CHECK_LOADAVG', 'CHECK_FALLBACK_LOAD', 'GIT_CONFIG_COUNT', 'GIT_CONFIG_KEY_',
                             'GIT_CONFIG_VALUE_', 'GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE')):
                self.env.pop(k, None)
        self.env['CLAUDE_REPOS_JSON'] = str(self.registry)
        # the cases below were written for the full road; a round's own cases unset it (ci-churn S1)
        self.env['CHECK_CI_FULL'] = '1'
        # this host's memory is no case's input: room, unless a case says otherwise
        self.env['HEADROOM_SAMPLE'] = '50 0 0'
        self.env['CHECK_LOADAVG'] = '0.5 4'   # nor its CPU (check-fallback-load, 2026-11-30)
        # a refused gh read is tried again on the road before it is no verdict: no pause between the tries here
        self.env['CHECK_CI_BACKOFF'] = '0.05'
        self.env['CHECK_CI_POLL'] = '0.05'   # real-clock cases need no minute-long sleeps
        self.env['GIT_AUTHOR_NAME'] = self.env['GIT_COMMITTER_NAME'] = 'Test'
        self.env['GIT_AUTHOR_EMAIL'] = self.env['GIT_COMMITTER_EMAIL'] = 'test@example.invalid'
        self.g('init', '-q', '-b', 'main')
        self.g('config', 'core.hooksPath', '/dev/null')
        (self.wt / '.github').mkdir()
        self.protection = self.wt / '.github/main-protection.json'
        self.protection.write_text(json.dumps({'required_status_checks': {'checks': [
            {'context': 'mac-tests'}, {'context': 'linux-tests'}]}}))
        workflows = self.wt / '.github/workflows'
        workflows.mkdir()
        (workflows / 'check.yml').write_text('on: [pull_request]\njobs: {}\n')
        (self.wt / '.github/ci').mkdir()
        (self.wt / '.github/ci/share.sh').write_text('[ "$1" = line ] && echo "{ [ ! -f x ] || bash local.sh; }"\n')
        (self.wt / 'AGENTS.md').write_text('- check: `bash local.sh`\n')
        (self.wt / 'local.sh').write_text('echo ran >> "$LOCAL_MARK"\n')
        (self.wt / 'shared').write_text('base\n')
        self.g('add', '.'); self.g('commit', '-qm', 'base')
        self.g('update-ref', 'refs/remotes/origin/main', 'HEAD')
        self.g('remote', 'add', 'origin', 'https://github.com/example/checks.git')
        self.g('checkout', '-qb', 'claude/test/check-ci')
        (self.wt / 'branch').write_text('branch\n')
        self.g('add', '.'); self.g('commit', '-qm', 'branch change')
        self.set_state(pr=True)
        for name in ('git', 'gh', 'ps'):
            p = self.bin / name
            p.write_text('#!' + sys.executable + '\n' + STUB)
            p.chmod(0o755)
        self.env['PATH'] = str(self.bin) + os.pathsep + self.env['PATH']

    def tearDown(self):
        self.assertFalse(self.invalid.exists(), self.invalid.read_text() if self.invalid.exists() else '')

    def g(self, *args):
        return subprocess.check_output([self.env['CI_REAL_GIT'], *args], cwd=self.wt,
                                       env=self.env, text=True, stderr=subprocess.STDOUT).strip()

    def set_state(self, **kw):
        kw.setdefault('initial_head', self.g('rev-parse', 'HEAD'))
        self.state.write_text(json.dumps(kw))

    def events(self):
        return [json.loads(s) for s in self.calls.read_text().splitlines()] if self.calls.exists() else []

    def run_check(self, *args):
        # Several Python/git startups per call: allow loaded runners room, while bounding a hang.
        p = subprocess.run(['bash', str(B / 'check'), str(self.wt), '--out', str(self.out), *args],
                           env=self.env, text=True, capture_output=True, timeout=120)
        self.assertNotIn('fakekey', p.stdout + p.stderr)
        return p

    def local(self, *args):
        """A checkout CI has no road for: its line runs here, the reason said once."""
        p = self.run_check(*args)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(p.stdout.count('check: no CI road ('), 1, p.stdout)
        self.assertTrue((self.root / 'local').exists(), p.stdout)
        self.assertTrue((self.out / 'summary').read_text().endswith('DONE 1/1\n'))
        return p

    def pending(self, *args, why=''):
        """No verdict from CI: PENDING, exit 75, neither a pass nor a red, and nothing of the line run here."""
        p = self.run_check(*args)
        self.assertEqual(p.returncode, 75, p.stdout + p.stderr)
        summary = (self.out / 'summary').read_text()
        last = summary.splitlines()[-1]
        self.assertTrue(last.startswith('PENDING CI — ' + why), last)
        self.assertTrue(last.endswith('no local line stands in for it; run check again in ten minutes'), last)
        self.assertEqual(p.stdout.count(last), 1, p.stdout)
        self.assertNotIn('no CI road', p.stdout)
        self.assertNotIn('FAILED', summary)
        self.assertNotIn('DONE', summary)
        self.assertFalse((self.root / 'local').exists(), p.stdout)
        return p

    def refused(self, *args, why):
        """What CI cannot judge as it stands, or a whole suite asked for here: REFUSED, exit 2, nothing run."""
        p = self.run_check(*args)
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertIn(why, p.stderr)
        self.assertTrue((self.out / 'summary').read_text().splitlines()[-1].startswith('REFUSED '))
        self.assertFalse((self.root / 'local').exists(), p.stdout)
        return p
    def advance_main(self, conflict=False):
        if conflict:
            (self.wt / 'shared').write_text('branch edit\n')
            self.g('add', '.'); self.g('commit', '-qm', 'branch change')
        self.g('checkout', '-q', 'main')
        (self.wt / ('shared' if conflict else 'main-file')).write_text('main edit\n')
        self.g('add', '.'); self.g('commit', '-qm', 'main change')
        self.g('update-ref', 'refs/remotes/origin/main', 'HEAD')
        self.g('checkout', '-q', 'claude/test/check-ci')

    def test_green(self):
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn('DONE 2/2', p.stdout)
        self.assertNotIn('check: quality', p.stdout)
        self.assertNotIn('wharf/bin/quality', p.stdout)
        self.assertFalse((self.root / 'logs/passed').exists())
        self.assertFalse((self.root / 'local').exists())
        self.assertIn(['git', 'push', 'origin', self.g('rev-parse', 'HEAD') + ':refs/heads/claude/test/check-ci'], self.events())

    def quality_contract(self, body=None):
        command = 'python3 modules/wharf/bin/quality . --base auto --advisory'
        line = 'bash local.sh && ' + command
        (self.wt / 'AGENTS.md').write_text('- check: `' + line + '`\n')
        (self.wt / '.github/ci/share.sh').write_text('[ "$1" = line ] && echo "' + line + '"\n')
        if body is not None:
            gate = self.wt / 'modules/wharf/bin/quality'
            gate.parent.mkdir(parents=True)
            gate.write_text('import os, sys, time\nfrom pathlib import Path\n' + body)
        self.g('add', '.'); self.g('commit', '-qm', 'quality contract')
        return command

    def test_quality_red_precedes_even_an_existing_ask(self):
        command = self.quality_contract('print("FAIL finding\\nquality: FAIL — 1 finding(s)")\nsys.exit(1)\n')
        self.g('update-ref', 'refs/remotes/origin/main', 'HEAD')
        self.env['CLAUDE_UNATTENDED'] = 'dispatch'
        (self.wt / 'AGENTS.md').write_text('- check: `bash local.sh`\n')
        self.g('commit', '-qam', 'branch drops quality')
        self.set_state(pr=True, labels=[dict(name='ci-asked')])
        p = self.run_check('--builder')
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        summary = (self.out / 'summary').read_text()
        self.assertRegex(summary, r'^\d\d:\d\d rc=1 \d+s python3 modules/wharf/bin/quality ')
        self.assertIn(command + '\nFAILED ', summary)
        self.assertEqual((self.out / 'local-01-quality.log').read_text(),
                         'FAIL finding\nquality: FAIL — 1 finding(s)\n')
        self.assertEqual((self.out / '.check-commands.tsv').read_text(), '1\tlocal-01-quality.log\t' + command + '\n')
        self.assertFalse([e for e in self.events() if e[0] == 'gh' or e[:2] == ['git', 'push']])

    def test_quality_green_runs_once_then_waits_for_ci(self):
        self.quality_contract('assert sys.argv[1:] == [".", "--base", "auto", "--advisory"]\n'
                              'with open(os.environ["CI_CALLS"], "a") as f: print(\'["quality"]\', file=f)\n')
        self.set_state(pr=True, pending_once=True)
        p = self.run_check('--ci-full')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        calls = self.events()
        self.assertEqual(calls.count(['quality']), 1)
        self.assertLess(calls.index(['quality']), next(i for i, e in enumerate(calls) if 'ci-asked' in e))
        self.assertEqual(json.loads(self.state.read_text())['polls'], 2)
        self.assertFalse((self.root / 'local').exists())
        self.assertNotIn('check: quality', p.stdout)
        self.assertNotIn('wharf/bin/quality', p.stdout)
        self.assertTrue(p.stdout.endswith('DONE 2/2\n'))

    def test_quality_missing_or_late_leaves_ci_in_charge(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from unittest.mock import patch
        self.quality_contract()
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(p.stdout.count('quality could not start'), 1)
        self.assertTrue(p.stdout.endswith('DONE 2/2\n'))
        self.quality_contract('time.sleep(60)\nsys.exit(1)\n')
        self.set_state(pr=True)
        m = self.ci_module()
        self.assertEqual(m.check_quality.BOUND, 120)
        with patch.object(m.check_quality, 'BOUND', 0.1), redirect_stdout(StringIO()) as output:
            self.assertEqual(self.run_main(m)[0], 0)
        self.assertEqual(output.getvalue().count('quality timed out'), 1)
        self.assertTrue(output.getvalue().endswith('DONE 2/2\n'))
        self.assertNotIn('quality', (self.out / 'summary').read_text())
        self.assertEqual(sum(e[:2] == ['git', 'push'] for e in self.events()), 2)

    def test_quality_rechecks_a_rebased_tip_before_the_lease_push(self):
        self.quality_contract(self.RED_ON_MAIN)
        before = self.g('rev-parse', 'HEAD')
        self.advance_main()
        self.set_state(pr=True, ready=True, labels=[dict(name='hold')], dirty=True)
        p = self.run_check()
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn('FAILED quality failed', p.stdout)
        self.assertEqual(self.g('rev-parse', 'HEAD'), before)
        self.assertFalse([e for e in self.events() if 'ci-asked' in e or e[:2] == ['git', 'push']])

    RED_ON_MAIN = 'if Path("main-file").exists(): sys.exit(print("quality: FAIL — 1 finding(s)") or 1)\n'

    def test_quality_red_after_a_merge_names_the_merged_head_and_its_own_log(self):
        self.quality_contract(self.RED_ON_MAIN)
        before = self.g('rev-parse', 'HEAD')
        self.advance_main()
        self.set_state(pr=True)
        self.out.mkdir(exist_ok=True)
        (self.out / 'local-01-stopped.log').write_text('half a log\n')
        p = self.run_check('--ci-merge-main')
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertNotEqual(self.g('rev-parse', 'HEAD'), before)
        self.assertEqual(json.loads((self.out / '.check-run.json').read_text())['head'], self.g('rev-parse', 'HEAD'))
        self.assertEqual([f.name for f in self.out.glob('local-01-*.log')], ['local-01-quality.log'])

    def test_quality_crash_or_shell_syntax_leaves_ci_in_charge(self):
        self.quality_contract('raise RuntimeError("no thread")\n')
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn('check: quality gave no verdict (exit 1), continuing to CI', p.stdout)
        self.assertTrue(p.stdout.endswith('DONE 2/2\n'))
        m = self.ci_module()
        plain = 'python3 modules/wharf/bin/quality . --base auto'
        ci = m.CI.__new__(m.CI)
        self.assertEqual(m.check_quality.find(ci, [plain])[0], plain)
        for tail in (' || true', ' > /dev/null', '; true', ' | tail -1', ' --base $BASE'):
            self.assertIsNone(m.check_quality.find(ci, [plain + tail]), tail)

    def test_explicit_ci(self):
        self.assertEqual(self.run_check('--ci').returncode, 0)
        self.assertTrue(any(e[:2] == ['git', 'push'] for e in self.events()))

    def test_local_why_and_a_targeted_test_never_push(self):
        (self.wt / 'tests').mkdir()
        (self.wt / 'tests/test_one.sh').write_text('echo one >> "$LOCAL_MARK"\n')
        for args in (('--local-why', 'debug a local failure'), ('--only', 'tests/test_one.sh'),
                     ('--full', '--local-why', 'debug the whole line'),
                     ('--fresh', '--local-why', 'ignore the pass memory')):
            with self.subTest(args=args):
                (self.root / 'local').unlink(missing_ok=True)
                p = self.run_check(*args)
                self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
                self.assertEqual((self.root / 'local').read_text(), 'one\n' if args[0] == '--only' else 'ran\n')
                self.assertTrue((self.out / 'summary').read_text().endswith('DONE 1/1\n'))
                self.assertFalse(any(e[:2] == ['git', 'push'] for e in self.events()))
                self.assertFalse(any(e[:3] == ['gh', 'pr', 'edit'] for e in self.events()))

    def test_only_of_a_test_file_nothing_starts_is_refused(self):
        # `python3 <it>` would define its tests, run none and pass
        (self.wt / 'tests').mkdir()
        bare = self.wt / 'tests/test_bare.py'
        for text in ('def test_x():\n    assert False\n',
                     'import unittest\nclass A(unittest.TestCase):\n    def test_x(self):\n        self.fail()\n'):
            bare.write_text(text)
            self.refused('--only', 'tests/test_bare.py', why='nothing that starts them')
        bare.write_text(text + 'if __name__ == "__main__":\n    unittest.main()\n')
        shutil.rmtree(self.out, ignore_errors=True)
        self.assertEqual(self.run_check('--only', 'tests/test_bare.py').returncode, 1, 'its red is said')

    def test_only_of_a_whole_suite_is_refused_where_ci_runs_it(self):
        # checks-ci-only: a vendor build ran `--only bash modules/<m>/tests/check.sh`, a whole suite, on a loaded Mac.
        # A command CI runs is refused by each of its names, attended or not, and so is a module's tests/check.sh the
        # line holds in another shape; a command CI does not cover, and one test file, still run here
        suite = self.wt / 'modules/m/tests'
        suite.mkdir(parents=True)
        (suite / 'check.sh').write_text('echo suite >> "$LOCAL_MARK"\n')
        (suite / 'test_a.py').write_text('import os\nopen(os.environ["LOCAL_MARK"], "a").write("a\\n")\n')
        (suite / 'test_b.sh').write_text('exit 3\n')
        (self.wt / 'gate.sh').write_text('echo gate >> "$LOCAL_MARK"\n')
        (self.wt / 'AGENTS.md').write_text('- check: `bash local.sh && bash gate.sh`\n')
        self.g('add', '.'); self.g('commit', '-qm', 'a module and a gate CI lacks')
        self.g('update-ref', 'refs/remotes/origin/main', 'HEAD')
        whole = 'a whole suite: '
        for marker in ('', 'CLAUDE_UNATTENDED'):
            if marker:
                self.env[marker] = 'dispatch'
            for name in ('local.sh', 'local', 'bash local.sh', 'modules/m/tests/check.sh'):
                with self.subTest(marker=marker, name=name):
                    shutil.rmtree(self.out, ignore_errors=True)
                    p = self.refused('--only', name, why=whole)
                    self.assertIn('/check %s`' % self.wt, p.stderr, 'the road to take instead')
            for args, why in ((('--only', 'modules/m/tests/test_a.py', 'modules/m/tests/test_b.sh'), 'one test file at a time'),
                              (('--only', 'modules/m/tests/none.sh'), 'nor a test file of'),
                              (('--only', '../repo/modules/m/tests/test_a.py'), 'nor a test file of'),
                              (('--only', 'branch'), 'nor a test file of'),
                              (('--only', 'bash modules/m/tests/test_a.py; bash local.sh'), 'nor a test file of')):
                with self.subTest(marker=marker, args=args):
                    shutil.rmtree(self.out, ignore_errors=True)
                    self.refused(*args, why=why)
            for args, rc, ran in ((('--only', 'modules/m/tests/test_a.py'), 0, 'a\n'), (('--only', 'gate.sh'), 0, 'gate\n'),
                                  (('--only', 'modules/m/tests/test_b.sh'), 1, '')):
                with self.subTest(marker=marker, args=args):
                    (self.root / 'local').unlink(missing_ok=True)
                    p = self.run_check(*args)
                    self.assertEqual(p.returncode, rc, p.stdout + p.stderr)
                    self.assertEqual((self.root / 'local').read_text() if ran else '', ran)
                    (self.root / 'local').unlink(missing_ok=True)
        self.assertFalse(any(e[0] == 'gh' or e[:2] == ['git', 'push'] for e in self.events()))
        # a person who says why runs the suite, and so does a repo with no CI line, whatever is named
        self.env.pop('CLAUDE_UNATTENDED')
        p = self.run_check('--only', 'local.sh', '--local-why', 'reproduce it here')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        (self.wt / '.github/ci/share.sh').unlink()
        p = self.run_check('--only', 'local.sh', 'modules/m/tests/check.sh')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual((self.root / 'local').read_text(), 'ran\nran\nsuite\n')

    def test_road_says_who_judges_the_checkout(self):
        def road():
            p = subprocess.run(['bash', str(B / 'check'), str(self.wt), '--road'], env=self.env, text=True,
                               capture_output=True, timeout=120)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            return p.stdout
        self.assertEqual(road(), 'ci\n')
        self.env['CLAUDE_UNATTENDED'] = 'dispatch'
        self.assertEqual(road(), 'ci\n', 'the contract line is not said: run-vendor reads the one word')
        self.confidential()
        self.assertTrue(road().startswith('local — confidential scope'), road())
        self.registry.write_text('{}')
        self.g('remote', 'set-url', 'origin', str(self.root / 'forge.git'))
        self.assertEqual(road(), 'local — origin is not a GitHub repo\n')
        self.g('remote', 'set-url', 'origin', 'https://github.com/example/checks.git')
        (self.wt / '.github/workflows/check.yml').write_text('on: [push]\n')
        self.assertEqual(road(), 'local — no PR workflow\n')
        (self.wt / '.github/ci/share.sh').unlink()
        self.assertIn('local — no .github/ci/share.sh line', road())
        self.assertFalse((self.root / 'local').exists())
        self.assertFalse(self.out.exists(), 'nothing run, nothing written')
        self.assertFalse(any(e[0] == 'gh' or e[:2] == ['git', 'push'] for e in self.events()))

    def test_a_share_that_prints_no_line_is_refused(self):
        # a share.sh is the repo's word that CI runs its line: a broken one is no "no CI", and never a whole local line
        (self.wt / '.github/ci/share.sh').write_text('exit 1\n')
        self.g('add', '.'); self.g('commit', '-qm', 'a broken share')
        for args in ((), ('--builder',), ('--full',), ('--only', 'local.sh')):
            with self.subTest(args=args):
                self.refused(*args, why='share.sh printed no line')
        p = self.run_check('--local-why', 'mend the share')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
    def test_attended_local_options_need_a_reason_even_with_ci_green(self):
        self.set_state(pr=True, pre_green=True)
        for args in (('--local',), ('--local', '--full'), ('--full',), ('--fresh',)):
            with self.subTest(args=args):
                p = self.run_check(*args)
                self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
                self.assertIn('--local-why', p.stderr)
                self.assertIn('modules/wharf-runs/bin/check', p.stderr)
                self.assertFalse((self.root / 'local').exists())
                self.assertFalse(any(e[0] == 'gh' for e in self.events()))

    def test_unattended_says_the_contract_source_first(self):
        self.env['CLAUDE_UNATTENDED'] = 'dispatch'
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(p.stdout.splitlines()[0],
                         "check: unattended — the check line from origin/main, not this branch's")
    def test_local_reason_validation_and_summary(self):
        self.set_state(pr=True, pre_green=True)
        p = self.run_check('--local', '--local-why', '  reproduce the runner failure  ', '--full', '--fresh')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        reason = 'check: local — reproduce the runner failure\n'
        summary = (self.out / 'summary').read_text()
        self.assertEqual(summary.count(reason), 1, summary)
        self.assertEqual(p.stdout.count(reason), 1, p.stdout)
        self.assertTrue(summary.endswith('DONE 1/1\n'), summary)
        self.assertTrue((self.root / 'local').exists())
        self.assertFalse(any(e[0] == 'gh' for e in self.events()))
        for args in (('--local-why',), ('--local-why', '--ci'), ('--local-why', ' \t '),
                     ('--local-why', 'first\nDONE 9/9'), ('--local-why', 'first\rDONE 9/9')):
            with self.subTest(args=args):
                p = self.run_check(*args)
                self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
                self.assertIn('--local-why needs', p.stderr)

    def test_local_without_matching_ci_declaration_keeps_local_road(self):
        (self.wt / '.github/ci/share.sh').unlink()
        p = self.run_check('--local')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertTrue((self.root / 'local').exists())
        self.assertFalse(any(e[0] == 'gh' for e in self.events()))
        (self.wt / '.github/ci/line').write_text('bash missing.sh\n')
        p = self.run_check('--local')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(p.stdout.count('no command of the check line; ignored'), 1, p.stdout)

    def test_local_reason_keeps_ci_coverage(self):
        for declaration in ('share.sh', 'line'):
            with self.subTest(declaration=declaration):
                if declaration == 'line':
                    (self.wt / '.github/ci/share.sh').unlink()
                    (self.wt / '.github/ci/line').write_text('bash local.sh\n')
                p = self.run_check('--local-why', 'debug CI coverage', '--full', '--fresh')
                self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
                meta = json.loads((self.out / '.check-run.json').read_text())
                self.assertTrue(meta['ci_known'], meta)
                self.assertEqual(meta['ci_covered'], ['bash local.sh'])
                self.assertFalse(any(e[0] == 'gh' for e in self.events()))

    def test_local_reason_main_red_recovery(self):
        self.g('checkout', '-q', 'main')
        (self.wt / 'AGENTS.md').write_text('- check: `bash covered.sh && bash local.sh`\n')
        (self.wt / '.github/ci/share.sh').write_text('[ "$1" = line ] && echo "bash covered.sh"\n')
        (self.wt / 'covered.sh').write_text('echo "ok covered case"\n')
        (self.wt / 'local.sh').write_text('echo "ok first case"; echo "FAIL shared failure"; exit 1\n')
        self.g('add', '.'); self.g('commit', '-qm', 'main shares a local failure')
        self.g('update-ref', 'refs/remotes/origin/main', 'HEAD')
        self.g('checkout', '-qb', 'claude/test/local-main-red')
        (self.wt / 'docs').mkdir()
        (self.wt / 'docs/change.md').write_text('A prose change.\n')
        self.g('add', '.'); self.g('commit', '-qm', 'branch changes prose')
        p = self.run_check('--local-why', 'debug the shared failure')
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn('check: local — debug the shared failure\n', (self.out / 'summary').read_text())
        p = subprocess.run(['bash', str(B / 'check'), str(self.wt), '--main-red', str(self.out)],
                           env=self.env, text=True, capture_output=True, timeout=120)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        verdict = json.loads((self.out / 'main-red.json').read_text())
        self.assertEqual(verdict['verdict'], 'land', verdict)
        self.assertEqual(verdict['both'], 1)
        self.assertEqual(verdict['commands'][0]['command'], 'bash local.sh')
        self.assertEqual(verdict['commands'][0]['main_rc'], 1)
        self.assertFalse(any(e[0] == 'gh' for e in self.events()))

    def test_no_unattended_run_takes_the_line_here(self):
        # checks-ci-only (the owner, 2026-12-22): the unattended caller was the one --local still let through, and a
        # --local-why is a person's word; both are refused under every marker, before anything runs or asks gh
        for marker in ('CLAUDE_UNATTENDED', 'REGATTA_UNATTENDED', 'AUTOFINISH_CALLER_UNATTENDED'):
            for args, why in ((('--local',), "this repo's checks run on CI"), (('--local', '--fresh'), "this repo's checks run on CI"),
                              (('--full',), "this repo's checks run on CI"), (('--fresh',), "this repo's checks run on CI"),
                              (('--full', '--local-why', 'the owner is asleep'), "never an unattended run's"),
                              (('--only', 'local.sh', '--local-why', 'one suite'), "never an unattended run's")):
                with self.subTest(marker=marker, args=args):
                    self.env[marker] = 'dispatch'
                    self.refused(*args, why=why)
                    self.env.pop(marker)
        self.assertFalse(any(e[0] == 'gh' for e in self.events()))
        # a repo with no CI line keeps its local line, the reason unasked for
        self.env['CLAUDE_UNATTENDED'] = 'dispatch'
        (self.wt / '.github/ci/share.sh').unlink()
        self.g('add', '-A'); self.g('commit', '-qm', 'no share')
        for args in (('--local',), ('--full',), ('--local-why', 'a repo with no CI')):
            with self.subTest(args=args):
                (self.root / 'local').unlink(missing_ok=True)
                p = self.run_check(*args)
                self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
                self.assertTrue((self.root / 'local').exists())
    def test_blueprint_prompt_preserves_pending_specs(self):
        import importlib.util
        import types
        from unittest.mock import patch
        spec = importlib.util.spec_from_file_location('blueprintlib', B / 'blueprintlib.py')
        b = importlib.util.module_from_spec(spec); spec.loader.exec_module(b)
        st = dict(id='probe', raw=dict(provider='orca'),
                  section='Task: check', kind='build', deps=[])
        bp = dict(name='checks', meta=dict(repo='shop', created='2026-11-05'),
                  waves=[['probe']], blocks=[st], by_id=dict(probe=st))
        with patch.dict(os.environ, self.env, clear=True), \
             patch.dict(sys.modules, common=types.SimpleNamespace(overlay_root=lambda: None)):
            self.assertIn('PR CI is the default', b.spec_of(bp, st))
            old_rules = [r.replace('{check}', b._check_tool()) for r in b.YARD_RULES_PAST]
            canonical = dict(bp, steps=[st]); canonical.pop('blocks')
            for shape in (bp, dict(bp, steps=[st]), dict(bp, steps=[st], blocks=[]), canonical):
                for rules in old_rules + [b.yard_rules()]:
                    with self.subTest(steps='steps' in shape, blocks=bool(shape.get('blocks')), rules=rules):
                        state = dict(tasks=[dict(id='t1', task_title='probe', status='dispatched',
                                                 deps='[]', spec=st['section'] + '\n\n' + rules)])
                        rows = b.diff(shape, 'laptop', dict(probe=dict(orca_task='t1')), state)['orca']
                        self.assertEqual([r[0] for r in rows], ['ok'], rules)

    def test_existing_green_and_same_tree_rewrite(self):
        old = self.g('rev-parse', 'HEAD')
        self.g('commit', '--amend', '-qm', 'curated change')
        self.assertNotEqual(old, self.g('rev-parse', 'HEAD'))
        self.advance_main()  # no fetch/merge needed for an exact-tree green, even if main moved
        for marker in ('', 'dispatch'):
            with self.subTest(marker=marker):
                self.env['CLAUDE_UNATTENDED'] = marker
                self.set_state(pr=True, pre_green=True, pr_head=old, ready=True)
                p = self.run_check()
                self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
                self.assertRegex(p.stdout, r'PASSED .* CI\n')
                self.assertIn('DONE 2/2', p.stdout)
                self.assertFalse((self.root / 'local').exists())
                self.assertFalse(any(e[:2] in (['git', 'push'], ['git', 'fetch'], ['git', 'merge'])
                                     or e[:3] == ['gh', 'pr', 'edit'] for e in self.events()))

    def test_different_tree_never_reuses_green(self):
        old = self.g('rev-parse', 'origin/main')
        self.set_state(pr=True, pre_green=True, pr_head=old)
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertNotIn('PASSED', p.stdout)
        self.assertTrue(any(e[:2] == ['git', 'push'] for e in self.events()), 'its own head is judged')

    def test_known_red_never_becomes_local_green(self):
        self.set_state(pr=True, pre_green=True, red=True, push_refused=True)
        p = self.run_check()
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertFalse((self.root / 'local').exists())
        self.assertFalse(any(e[:2] in (['git', 'push'], ['git', 'fetch']) for e in self.events()))

    def test_no_required_checks(self):
        self.protection.write_text('{"required_status_checks":{"checks":[]}}')
        self.g('add', '.'); self.g('commit', '-qm', 'no required checks')
        self.g('update-ref', 'refs/remotes/origin/main', 'HEAD')
        p = self.local()
        self.assertIn('(no required checks)', p.stdout)
        self.assertFalse(any(e[:2] == ['git', 'push'] for e in self.events()))

    def test_branch_that_switches_the_provider_runs_the_local_line(self):
        rule = lambda *names: json.dumps({'required_status_checks': {'checks': [{'context': n} for n in names]}})
        # main requires mac-tests and linux-tests; a switch keeps the names of other checks (ci-provider's swap)
        for names in (('check',), ('check', 'mac-tests')):
            with self.subTest(names=names):
                (self.root / 'local').unlink(missing_ok=True)
                self.protection.write_text(rule(*names))
                self.g('add', '.'); self.g('commit', '-qm', 'switch the CI provider')
                p = self.local()
                self.assertIn("(main still requires the previous CI's check)", p.stdout)
                self.assertFalse(any(e[:2] == ['git', 'push'] for e in self.events()))
        # a name only added or only dropped, or a file that does not read, is no switch: main's rule stands
        for text in (rule('check', 'mac-tests', 'linux-tests'), rule('mac-tests'), '[]', '{'):
            with self.subTest(text=text):
                (self.root / 'local').unlink(missing_ok=True)
                self.protection.write_text(text)
                self.g('add', '.'); self.g('commit', '-qm', 'no switch')
                p = self.run_check()
                self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
                self.assertFalse((self.root / 'local').exists())

    def test_branch_behind_a_provider_switch_on_main_takes_ci(self):
        # the branch's own file still names what main required at the fork; main has moved to other names since
        rule = lambda *names: json.dumps({'required_status_checks': {'checks': [{'context': n} for n in names]}})
        branch = self.g('rev-parse', '--abbrev-ref', 'HEAD')
        self.protection.write_text(rule('old-tests'))
        self.g('add', '.'); self.g('commit', '-qm', 'the rule at the fork')
        self.g('checkout', '-q', '-b', 'moved-main')
        self.protection.write_text(rule('mac-tests', 'linux-tests'))
        self.g('add', '.'); self.g('commit', '-qm', 'main switches the provider')
        self.g('update-ref', 'refs/remotes/origin/main', 'HEAD')
        self.g('checkout', '-q', branch)
        (self.wt / 'work').write_text('x\n')
        self.g('add', '.'); self.g('commit', '-qm', 'work')
        p = self.run_check()
        self.assertNotIn('no CI road', p.stdout)
        self.assertFalse((self.root / 'local').exists())
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_required_api_without_file(self):
        self.protection.unlink()
        self.g('add', '.'); self.g('commit', '-qm', 'protection from API')
        self.g('update-ref', 'refs/remotes/origin/main', 'HEAD')
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn(['gh', 'api', 'repos/example/checks/branches/main/protection/required_status_checks'], self.events())

    def test_only_an_unprotected_main_has_no_required_checks(self):
        # GitHub answers a login that is no admin "Not Found" on a protected main too: no word on its checks, so no
        # local line
        self.protection.unlink()
        self.g('add', '.'); self.g('commit', '-qm', 'protection from API')
        self.g('update-ref', 'refs/remotes/origin/main', 'HEAD')
        self.set_state(pr=True, api_404='Not Found')
        p = self.run_check()
        self.assertEqual(p.returncode, 75, p.stdout + p.stderr)
        self.assertTrue((self.out / 'summary').read_text().splitlines()[-1].startswith('PENDING CI'))
        self.assertFalse((self.root / 'local').exists())
        # the branch's own row says it to any reader: its checks, none, or a rule this login may not read
        self.set_state(pr=True, api_404='Not Found', api_branch=dict(protected=True))
        self.refused(why='.github/main-protection.json')
        for said, row in (('Branch not protected', None), ('Required status checks not enabled', None),
                          ('Not Found', dict(protected=False)),
                          ('Not Found', dict(protected=True, protection={'required_status_checks': {'contexts': []}}))):
            with self.subTest(said=said, row=row):
                (self.root / 'local').unlink(missing_ok=True)
                self.set_state(pr=True, api_404=said, **({'api_branch': row} if row else {}))
                self.assertIn('(no required checks)', self.local().stdout)
        (self.root / 'local').unlink()
        self.set_state(pr=True, api_404='Not Found', api_branch=dict(
            protected=True, protection={'required_status_checks': {'contexts': ['mac-tests', 'linux-tests']}}))
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertFalse((self.root / 'local').exists())

    def test_empty_or_unreadable_api(self):
        self.protection.unlink()
        self.g('add', '.'); self.g('commit', '-qm', 'protection from API')
        self.g('update-ref', 'refs/remotes/origin/main', 'HEAD')
        self.set_state(pr=True, required_rule={'contexts': []})
        self.local()
        (self.root / 'local').unlink()
        self.set_state(pr=True, api_refused=True)   # a read that did not answer proves nothing about the repo
        self.pending(why='command refused: gh api (exit 1)')
        self.assertFalse(any(e[:2] == ['git', 'push'] for e in self.events()))

    def test_no_pr_workflow(self):
        (self.wt / '.github/workflows/check.yml').write_text('on: [push]\n')
        self.g('add', '.'); self.g('commit', '-qm', 'push only')
        p = self.local()
        self.assertIn('(no PR workflow)', p.stdout)
        self.assertFalse(any(e[0] == 'gh' for e in self.events()))

    def publish_gate(self):
        gate = self.wt / 'modules/helloworld/bin/helloworld'
        gate.parent.mkdir(parents=True)
        gate.write_text('''import os, sys, time
from pathlib import Path
assert sys.argv[1:] == ['check', '.', '--ref', 'HEAD'], sys.argv
Path(os.environ['GATE_MARK']).write_text('ran')
if os.environ.get('CI_WAIT_SEEN'):
    deadline = time.monotonic() + 10
    while not Path(os.environ['CI_WAIT_SEEN']).exists():
        assert time.monotonic() < deadline, 'CI did not wait beside gate'
        time.sleep(0.01)
time.sleep(float(os.environ.get('GATE_SLEEP', '0')))
sys.exit(int(os.environ.get('GATE_RC', '0')))
''')
        (self.wt / 'AGENTS.md').write_text('- check: `bash local.sh && python3 modules/helloworld/bin/helloworld check . --ref HEAD`\n')
        self.env['GATE_MARK'] = str(self.root / 'gate')
        self.g('add', '.'); self.g('commit', '-qm', 'branch change')

    def test_publish_gate_beside_ci(self):
        self.publish_gate()
        self.env['CI_WAIT_SEEN'] = str(self.root / 'ci-wait')
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertTrue((self.root / 'gate').exists())
        self.assertIn('rc=0', (self.out / 'summary').read_text())
        self.assertTrue(p.stdout.endswith('DONE 3/3\n'), p.stdout)

    def test_publish_gate_red_overrides_ci_green(self):
        self.publish_gate()
        self.env['GATE_RC'] = '1'
        self.set_state(pr=True, pre_green=True)
        p = self.run_check()
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertTrue(p.stdout.endswith('FAILED 2/3 checks passed (local inputs included)\n'))
        self.assertTrue((self.root / 'gate').exists())

    def test_ci_red_counts_the_local_gate_too(self):
        self.publish_gate()
        self.set_state(pr=True, pre_green=True, red=True)
        p = self.run_check()
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        summary = (self.out / 'summary').read_text()
        self.assertIn('FAILED 2/3 checks passed; 1/2 CI checks passed', summary.splitlines()[-1])
        self.assertFalse(any(line.startswith('FAILED') for line in summary.splitlines()[:-1]))

    def test_attended_local_reason_still_runs_publish_gate(self):
        self.publish_gate()
        self.set_state(pr=True, pre_green=True)
        p = self.run_check('--local-why', 'debug the publish gate')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertNotIn('PASSED', p.stdout)
        self.assertTrue(p.stdout.endswith('DONE 2/2\n'))
        self.assertTrue((self.root / 'gate').exists())

    def test_unattended_branch_adds_publish_gate(self):
        # main's contract predates the gate. A branch addition must still run beside CI,
        # and a failed gate must override an existing green.
        self.publish_gate()
        self.env['CLAUDE_UNATTENDED'] = 'dispatch'
        for code in (0, 1):
            with self.subTest(gate_rc=code):
                self.env['GATE_RC'] = str(code)
                self.set_state(pr=True, pre_green=True)
                (self.root / 'gate').unlink(missing_ok=True)
                p = self.run_check()
                self.assertEqual(p.returncode, code, p.stdout + p.stderr)
                self.assertTrue((self.root / 'gate').exists())
                self.assertIn('FAILED 2/3 checks passed' if code else 'DONE 3/3', p.stdout)

    def test_unattended_branch_cannot_drop_main_publish_gate(self):
        self.publish_gate()
        self.g('update-ref', 'refs/remotes/origin/main', 'HEAD')
        (self.wt / 'AGENTS.md').write_text('- check: `bash local.sh`\n')
        self.g('add', '.'); self.g('commit', '-qm', 'branch change')
        self.env['CLAUDE_UNATTENDED'] = 'dispatch'
        self.set_state(pr=True, pre_green=True)
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertTrue((self.root / 'gate').exists())
        self.assertTrue(p.stdout.endswith('DONE 3/3\n'))

    def builder_contract(self):
        # CI's line covers the suite and plugin validate; the publish gate is a local input on the default road
        self.publish_gate()
        (self.wt / 'AGENTS.md').write_text('- check: `bash local.sh && claude plugin validate --strict . && '
                                           'python3 modules/helloworld/bin/helloworld check . --ref HEAD`\n')
        (self.wt / '.github/ci/share.sh').write_text(
            '[ "$1" = line ] && echo "{ [ ! -f x ] || bash local.sh; } && claude plugin validate --strict ."\n')
        self.g('add', '.'); self.g('commit', '-qm', 'builder contract')

    def test_builder_takes_ci_and_skips_landing_only(self):
        # a vendor build's check (run-vendor's --builder) takes CI, as a Claude build's does (check-ci-every-repo)
        self.builder_contract()
        self.set_state(pr=False)
        p = self.run_check('--builder')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        lines = (self.out / 'summary').read_text().splitlines()
        self.assertEqual(lines[0], 'SKIP python3 modules/helloworld/bin/helloworld check . --ref HEAD'
                                   ' — vendor builder: landing runs this command')
        self.assertEqual(lines[-1], 'DONE 2/2')
        self.assertFalse([l for l in lines if l.startswith('UNRUN')], lines)
        self.assertNotIn('claude plugin validate', '\n'.join(lines))   # CI's line covers it: no SKIP, no UNRUN
        self.assertFalse((self.root / 'gate').exists())
        self.assertFalse((self.root / 'local').exists())
        self.assertNotIn('no CI road', p.stdout)
        ev = self.events()
        self.assertTrue(any(e[:3] == ['git', 'push', 'origin'] and e[-1].endswith(':refs/heads/claude/test/check-ci')
                            for e in ev), ev)
        # held before it is readied, and nothing arms a merge: a build's CI run can never land the PR
        create = next(i for i, e in enumerate(ev) if e[:3] == ['gh', 'pr', 'create'])
        self.assertIn('--draft', ev[create]); self.assertIn('hold,ci-asked', ev[create])
        hold = max(i for i, e in enumerate(ev) if e[:5] == ['gh', 'pr', 'edit', '17', '--add-label'])
        ready = next(i for i, e in enumerate(ev) if e[:3] == ['gh', 'pr', 'ready'])
        self.assertLess(create, hold); self.assertLess(hold, ready)
        self.assertFalse(any(e[0] == 'gh' and ('merge' in e or '--auto' in e or ('--remove-label' in e and 'hold' in e)) for e in ev), ev)
        self.assertEqual(json.loads(self.state.read_text())['labels'], [{'name': 'hold'}])

    def test_builder_skips_private_word_scan(self):
        # 220labs.dev's scan reads helloworld's list, which the vendor user has not: landing-only, never run here
        self.builder_contract()
        scan = self.wt / 'scripts/private_words.py'
        scan.parent.mkdir(parents=True, exist_ok=True)
        scan.write_text("import os\nfrom pathlib import Path\nPath(os.environ['SCAN_MARK']).write_text('ran')\n")
        (self.wt / 'AGENTS.md').write_text('- check: `bash local.sh && claude plugin validate --strict . && '
                                           'python3 scripts/private_words.py`\n')
        self.env['SCAN_MARK'] = str(self.root / 'scan')
        self.g('add', '.'); self.g('commit', '-qm', 'scan on the line')
        self.set_state(pr=False)
        p = self.run_check('--builder')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        lines = (self.out / 'summary').read_text().splitlines()
        self.assertIn('SKIP python3 scripts/private_words.py — vendor builder: landing runs this command', lines)
        self.assertFalse([l for l in lines if l.startswith('UNRUN')], lines)
        self.assertFalse((self.root / 'scan').exists())

    def test_builder_skips_the_overlays_private_name_scan(self):
        # it reads the overlay's list, and a builder's config dir names no overlay: it would skip itself and count as passed
        self.builder_contract()
        rel = 'modules/lighthouse/libexec/private_names.py'
        (self.wt / rel).parent.mkdir(parents=True, exist_ok=True)
        (self.wt / rel).write_text("import os\nfrom pathlib import Path\nPath(os.environ['SCAN_MARK']).write_text('ran')\n")
        (self.wt / 'AGENTS.md').write_text('- check: `bash local.sh && claude plugin validate --strict . && python3 %s .`\n' % rel)
        self.env['SCAN_MARK'] = str(self.root / 'scan')
        self.g('add', '.'); self.g('commit', '-qm', 'scan on the line')
        self.set_state(pr=False)
        p = self.run_check('--builder')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn('SKIP python3 %s . — vendor builder: landing runs this command' % rel, (self.out / 'summary').read_text())
        self.assertFalse((self.root / 'scan').exists())

    def test_builder_unattended_skips_main_gate_beside_ci(self):
        # unattended, main's contract adds the gate; the builder still skips it and runs no local suite
        self.builder_contract()
        self.g('update-ref', 'refs/remotes/origin/main', 'HEAD')
        self.env['CLAUDE_UNATTENDED'] = 'vendor-build'
        self.set_state(pr=True, pre_green=True)
        p = self.run_check('--builder')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn('SKIP python3 modules/helloworld/bin/helloworld check', p.stdout)
        self.assertTrue(p.stdout.endswith('DONE 2/2\n'), p.stdout)
        self.assertFalse((self.root / 'gate').exists())
        self.assertFalse((self.root / 'local').exists())

    def test_builder_branch_only_gate_is_skip_not_unrun(self):
        # a landing-only command only the branch's line names is the landing's, never UNRUN (exit 3)
        self.env['CLAUDE_UNATTENDED'] = 'vendor-build'
        self.builder_contract()
        p = self.run_check('--builder')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertNotIn('UNRUN', p.stdout)
        self.assertIn('SKIP python3 modules/helloworld/bin/helloworld check', p.stdout)
        self.assertFalse((self.root / 'gate').exists())

    def test_builder_without_ci_line_runs_its_line_with_skips(self):
        self.builder_contract()
        (self.wt / '.github/ci/share.sh').unlink()
        self.g('add', '-A'); self.g('commit', '-qm', 'no share')
        p = self.run_check('--builder')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(p.stdout.count('check: no CI road (no .github/ci/share.sh line'), 1, p.stdout)
        self.assertEqual(p.stdout.count('vendor builder: landing runs this command'), 2, p.stdout)
        self.assertTrue((self.root / 'local').exists())
        self.assertFalse((self.root / 'gate').exists())
        self.assertFalse(any(e[0] == 'gh' for e in self.events()))
        self.assertTrue((self.out / 'summary').read_text().endswith('DONE 1/1\n'))

    def test_builder_no_ci_line_never_meets_the_headroom_gate(self):
        # a repo with no CI line, on a host with no room: the builder's local line runs, as before
        # (the default road's #664 gate would exit 75, and run-vendor would hold a vendor run for a person)
        self.builder_contract()
        (self.wt / '.github/ci/share.sh').unlink()
        self.g('add', '-A'); self.g('commit', '-qm', 'no share')
        self.env['HEADROOM_SAMPLE'] = '1 0 0'
        p = self.run_check('--builder')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertNotIn('no room', p.stdout)
        self.assertTrue((self.root / 'local').exists())
        self.assertTrue((self.out / 'summary').read_text().endswith('DONE 1/1\n'))
        self.assertFalse(any(e[0] == 'gh' for e in self.events()))

    def test_builder_red_ci_is_red(self):
        self.builder_contract()
        self.set_state(pr=True, red=True)
        p = self.run_check('--builder')
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        summary = (self.out / 'summary').read_text()
        self.assertIn('rc=1 0s CI mac-tests — ', summary)
        self.assertTrue((self.out / 'ci-01.log').exists())
        self.assertFalse((self.root / 'local').exists())

    STAMP = '2026-12-24T15:32:28.0908640Z '

    def red_log(self, log=None, gh=None, job=None, **state):
        """One red job whose --log-failed gives nothing: the summary's CI line, the kept log, the log calls made."""
        self.tearDown(); self.doCleanups(); self.setUp()
        link = 'https://github.com/example/checks/actions/runs/10' + ('' if 'run_jobs' in state else '/job/20')
        ran = dict(id=20, name='check', status='completed', conclusion='failure', runner_name='mac-1',
                   started_at='2026-12-24T13:54:30Z', completed_at='2026-12-24T15:32:30Z',
                   steps=[dict(name='the check', status='completed', conclusion='failure')])
        state.setdefault('jobs', {'20': dict(ran, **(job or {}))})
        if log is not None:
            state['job_logs'] = {'20': log}
        self.set_state(pr=True, rows=[['fail', link]], log_failed='' if gh is None else gh, **state)
        p = self.run_check()
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)   # a red whatever its log says
        summary = (self.out / 'summary').read_text()
        self.assertIn('FAILED 1/2 CI checks passed', summary)
        self.assertNotIn('DONE', summary)
        line = next(s for s in summary.splitlines() if ' rc=1 0s CI mac-tests — ' in s)
        kept = self.out / 'ci-01.log'
        return (line, kept.read_text() if kept.exists() else None,
                [e for e in self.events() if e[:2] == ['gh', 'api'] and e[2].endswith('/logs')])

    def test_a_red_with_no_failed_log_reads_the_jobs_own(self):
        # logbook #1154: a landing stopped on a red whose --log-failed was refused, while the job's own log named it
        log = '\ufeff' + ''.join(self.STAMP + s + '\n' for s in (
            '\x1b[36;1mbash check.sh\x1b[0m', '  ok   an error is said', '  FAIL the case: expected [a] got [b] fakekey',
            'FAIL\tpkg/a\t0.1s', *('test_error_%d (m.C.test_error_%d) ... ok' % (i, i) for i in range(25)),
            '##[error]Process completed with exit code 1.'))
        for gh, old in ((None, False), ('refused', False), (None, True)):
            with self.subTest(gh=gh, old=old):
                line, kept, calls = self.red_log(log, gh, gh_old=old)
                self.assertIn('job check (failure) ran 98 min | FAIL the case: expected [a] got [b] *** | FAIL\tpkg/a\t0.1s | '
                              '##[error]Process completed with exit code 1.', line)
                self.assertNotIn('an error is said', line)   # a passing case's words are no failure
                self.assertNotIn('last case', line)
                self.assertTrue(kept.startswith('== job check\nbash check.sh\n'), kept)
                self.assertIn('\nFAIL\tpkg/a\t0.1s\n', kept)   # its own tabs are no job and step before a stamp
                self.assertNotIn('fakekey', kept)
                self.assertEqual(len(calls), 2 if old else 1, calls)

    def test_a_failed_log_that_answered_costs_no_second_call(self):
        line, kept, calls = self.red_log('never read', 'check\tthe check\t' + self.STAMP + 'FAIL one\n')
        self.assertIn('FAIL one', line)
        self.assertIn('FAIL one', kept)
        self.assertEqual(calls, [])

    def test_a_job_that_left_no_log_is_said_as_its_own_case(self):
        for job, state, want in (
                ({}, {}, 'job check (failure) ran 98 min and left no log (HTTP 404): the red stands, its cause unread; https'),
                (dict(completed_at='2026-12-24T13:54:29Z'), {}, 'ran under a minute and left no log (HTTP 404)'),
                (dict(started_at=None), {}, 'ran for a time that did not read and left no log (HTTP 404)'),
                ({}, dict(job_refused=True), 'job mac-tests: neither the job nor its log could be read (HTTP 404)')):
            with self.subTest(want=want):
                line, kept, calls = self.red_log(404, job=job, **state)
                self.assertIn(want, line)
                self.assertIsNone(kept)
                self.assertEqual(len(calls), 1)
        line, _, _ = self.red_log(410)
        self.assertIn('ran 98 min and its log is no longer kept (HTTP 410)', line)

    def test_an_empty_or_refused_job_log_is_no_missing_log(self):
        line, kept, _ = self.red_log('')
        self.assertIn('job check (failure) ran 98 min and its log is empty', line)
        self.assertIsNone(kept)
        for gh in (None, 'refused'):
            line, kept, _ = self.red_log(503, gh)
            self.assertIn('failed log unavailable; https://', line)
            self.assertNotIn('left no log', line)
            self.assertIsNone(kept)

    def test_a_jobs_own_log_is_read_within_the_callers_time_alone(self):
        from unittest.mock import patch
        m = self.ci_module()
        self.out.mkdir(exist_ok=True)
        ci = m.CI(self.wt, self.out, 1, False)
        ci.slug = 'example/checks'
        ci.deadline = time.monotonic() - 1
        asked = []
        def popen(a, *_, **__):
            asked.append(a)
            raise OSError('no gh may start past the deadline')
        with patch.object(m.subprocess, 'Popen', side_effect=popen):
            said = ci.failure_lines(dict(name='mac-tests', link='https://x/actions/runs/10/job/20'), 1)
        self.assertEqual((said, asked), ('failed log unavailable; https://x/actions/runs/10/job/20', []))

    def test_a_cut_jobs_last_case_is_quoted(self):
        shell = ['=== suite', '  ok   the first', '  ok   the one before the hang', 'waiting']
        cancelled = '##[error]The operation was canceled.'
        for job, lines, want in (
                (dict(conclusion='cancelled'), shell + [cancelled], 'ok   the one before the hang'),
                (dict(conclusion='timed_out'), ['test_a (m.C.test_a) ... ok', 'test_b (m.C.test_b) ... '],
                 'test_b (m.C.test_b) ...'),
                # the job of #1154: failed, its step never reported, and its log ends in silence
                (dict(steps=[dict(name='the check', status='in_progress', conclusion=None)]), shell,
                 'ok   the one before the hang'),
                ({}, shell + ["##[error]The action 'the check' has timed out after 90 minutes."],
                 'ok   the one before the hang')):
            with self.subTest(job=job, lines=lines[-1]):
                line, kept, _ = self.red_log(''.join(self.STAMP + s + '\n' for s in lines), job=job)
                self.assertIn('ran 98 min | cut; the last case it printed: ' + want + ' | ', line)
                self.assertIn(want, kept)
        line, _, _ = self.red_log(self.STAMP + 'building\n', job=dict(conclusion='cancelled'))
        self.assertIn('cut; its log names no case | building', line)
        # a cut step whose --log-failed does answer has its case quoted from that log, with no second call
        line, _, calls = self.red_log('never read', ''.join(
            'check\tthe check\t' + self.STAMP + s + '\n'
            for s in shell[:2] + ['\x1b[32m' + shell[2] + '\x1b[0m', '##[error]The operation was canceled.']))
        self.assertIn('cut; the last case it printed: ok   the one before the hang | ', line)
        self.assertEqual(calls, [])
        # a run link's text holds two jobs': the one that was cut speaks for itself
        line, _, _ = self.red_log(gh=''.join('%s\tthe suite\t%s%s\n' % (k, self.STAMP, s) for k, s in (
            ('keel', '  ok   keel before the hang'), ('keel', "##[error]The action 'the suite' has timed out after 60 minutes."),
            ('wharf', '  FAIL a case'), ('wharf', '  ok   wharf last case'))))
        self.assertIn(' — job keel cut; the last case it printed: ok   keel before the hang | keel', line)
        # a progress line's carriage returns cut it into pieces with no job of their own
        line, _, _ = self.red_log(gh='check\tit\t%s10%%\r  ok   case one\ncheck\tit\t%s%s\n' % (self.STAMP, self.STAMP, cancelled))
        self.assertIn(' — cut; the last case it printed: ok   case one | ', line)

    def test_where_a_cut_share_was_is_read_from_its_own_lines(self):
        share = (B.parents[2] / '.github/ci/share.sh').read_text()
        for said in ('echo "=== ${eid[$i]} (interrupted)"', 'echo "=== ${eid[$i]} (ended)"', 'echo "=== $cmd"',
                     'echo "=== started ${eid[started]}"', 'echo "=== rc=$rc $(( $(date +%s) - t0 ))s"',
                     'echo "=== ${eid[i]}: no log"', 'echo "=== ${eid[i]} ended with no end file (status $r)',
                     'echo "=== commands: at most '):
            self.assertIn(said, share)
        # keel's own suite (landing.sh) holds its trap's `(cut short)`: a change there does not run this one
        trap = (B.parent / 'tests/check.sh').read_text()
        for said in ('echo "== $(basename "$f") (interrupted)"', 'echo "== lane-1.log (interrupted, the rest)"'):
            self.assertIn(said, trap)
        started = ['=== commands: at most 2 at once (CI_SHARE_JOBS), each printed whole', '=== started plumb', '=== started keel']
        plumb = ['=== bash plumb.sh', '=== started nested', '  ok   plumb last case', '=== rc=0 40s']
        last = 'cut; the last case it printed: '
        for lines, want in (
                (['  ok   above', '=== sextant (interrupted)', '=== bash x.sh', '  ok   before the hang', '=== keel (ended)',
                  '=== bash y.sh', '  ok   finished last', '=== rc=0 3s', '=== helm (interrupted)', 'starting'],
                 last + 'ok   before the hang in sextant; none in helm'),
                # a suite's own trap prints each lane, an ended one too; "the rest" follows what lane 1 streamed
                (started + ['=== wharf-runs (interrupted)', '  ok   streamed', '== lane-1.log (interrupted, the rest)', 'no case',
                            '== lane-2.log (interrupted)', '  ok   lane 2 done'],
                 last + 'ok   streamed in wharf-runs/lane-1.log; ok   lane 2 done in wharf-runs/lane-2.log'),
                (['=== bash keel.sh', '  ok   first', '== owed (cut short)', '  ok   hung after', '=== rc=143 61s', 'FAIL 61s  keel'],
                 last + 'ok   hung after in owed'),
                # no trap ran: what was running printed nothing, and no ended command's case stands for it
                (started, 'cut; started and not seen to end: plumb, keel'),
                (started + plumb, 'cut; started and not seen to end: keel'),
                (started + ['=== plumb: no log'], 'cut; started and not seen to end: keel'),
                (started + ['=== bash plumb.sh', '=== plumb ended with no end file (status 137): counted as failed'],
                 'cut; started and not seen to end: keel'),
                # one at a time: a command that hung before its first case is not told by the one before it
                (plumb + ['=== bash keel.sh', 'starting'], 'cut; in `bash keel.sh`, which had printed no case'),
                (['=== bash a.sh', '== lane-1.log (interrupted)', '  ok   a case about a trap', '=== rc=0 2s', '=== bash b.sh',
                  '  ok   b case'], last + 'ok   b case'),
                # unittest's line is open while its case hangs: the next header lands on it
                (['=== sextant (interrupted)', 'test_hang (m.C.test_hang) ... === keel (ended)', '  ok   finished last'],
                 last + 'test_hang (m.C.test_hang) ... in sextant'),
                (['=== wharf-runs (interrupted)', '== lane-1.log (interrupted)', '....== lane-2.log (interrupted)', 'ok 2'],
                 last + 'none in wharf-runs/lane-1.log; ok 2 in wharf-runs/lane-2.log'),
                (['=== aa (interrupted)', '..s=== bb (ended)', '  ok   finished last'], last + 'none in aa'),
                # a pooled command that ended red is not where the job was, whatever its log quoted
                (started + ['=== bash plumb.sh', '== lane-1.log (interrupted)', '  ok   x', '=== rc=1 4s'],
                 'cut; started and not seen to end: keel'),
                # cut once every command had ended: no case of theirs, nor the closing table's
                (plumb, 'cut; every command it printed had ended'),
                (started[:2] + plumb + ['=== the macOS share: 0 failed (a LINUX line)', 'PASS 40s  plumb'],
                 'cut; every command it printed had ended'),
                # a log that is not share.sh's: its newest header, never its first
                (['=== RUN   TestA', '--- PASS: TestA', '=== RUN   TestHang'], 'cut; in `RUN   TestHang`, which had printed no case'),
                (['building'], 'cut; its log names no case')):
            with self.subTest(want=want, lines=lines[-2:]):
                self.assertEqual(self.ci_module().CI.last_case('\n'.join(lines)), want)

    def test_a_failure_is_quoted_past_a_green_suites_words(self):
        noise = ['fatal: not a git repository %d' % i for i in range(18)] + ['Traceback (most recent call last):'] * 12
        log = ['##[group]Run bash guard.sh', 'echo "::error title=never happened::x"', '##[endgroup]',
               '  FAIL the case: expected [a] got [b]', 'ERROR: test_a (m.C.test_a)', *noise, 'FAIL the row\tstep\t2026-12-24T10:00:00Z text']
        line, kept, _ = self.red_log(''.join(self.STAMP + s + '\n' for s in log))
        self.assertIn('ran 98 min | FAIL the case: expected [a] got [b] | ERROR: test_a (m.C.test_a) | fatal: not a git repository 13 | ', line)
        self.assertIn('Traceback (most recent call last): | FAIL the row\tstep\t2026-12-24T10:00:00Z text; https', line)
        self.assertNotIn('never happened', line)
        self.assertIn('never happened', kept)
        self.assertIn('\nFAIL the row\tstep\t2026-12-24T10:00:00Z text\n', kept)

    def test_failed_rows_are_read_first_and_said_last(self):
        # read before the cancelled, whose logs take more calls; said after them, as run-vendor keeps the rows' end
        for flip in (False, True):
            with self.subTest(flip=flip):
                self.tearDown(); self.doCleanups(); self.setUp()
                rows = [['cancel', 'https://github.com/example/checks/actions/runs/11/job/21'],
                        ['fail', 'https://github.com/example/checks/actions/runs/10/job/20']]
                self.set_state(pr=True, rows=rows[::-1] if flip else rows)
                p = self.run_check()
                self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
                said = [s for s in (self.out / 'summary').read_text().splitlines() if ' rc=1 0s CI ' in s]
                self.assertEqual([s.split(' CI ')[1].split(' ')[0] for s in said],
                                 ['linux-tests', 'mac-tests'] if flip else ['mac-tests', 'linux-tests'])
                read = [e[3] for e in self.events() if e[:3] == ['gh', 'run', 'view']]
                self.assertEqual(read, ['10', '11'])
                self.assertTrue((self.out / 'ci-02.log').exists())

    def test_red_rows_read_are_said_when_the_reading_is_cut(self):
        for how, rc in (('raise OSError()', 0), ('os.kill(os.getpid(), signal.SIGTERM); time.sleep(20)', -signal.SIGTERM)):
            with self.subTest(how=how):
                summary = self.out / 'summary'
                summary.unlink(missing_ok=True)
                p = self.main_probe(False, [
                    'def lines(row, i):',
                    '    if row["bucket"] == "cancel": %s' % how,
                    '    return "FAIL read as ci-%02d" % i',
                    'self.failure_lines = lines',
                    'self.red_rows([dict(name="a", bucket="fail"), dict(name="b", bucket="cancel", link="https://b"),',
                    '               dict(name="c", bucket="fail")])'])
                self.addCleanup(self.kill_group, p)
                out, _ = p.communicate(timeout=30)
                self.assertEqual(p.returncode, rc, out)
                self.assertEqual([s.split(' CI ')[1] for s in summary.read_text().splitlines() if ' rc=1 0s CI ' in s],
                                 ['b — its log was not read; https://b', 'a — FAIL read as ci-02', 'c — FAIL read as ci-03'], out)

    def test_a_red_that_links_a_whole_run_reads_its_red_jobs_logs(self):
        def job(i, **kw):
            return dict(dict(id=i, name='suite %d' % i, status='completed', conclusion='failure', runner_name='n',
                             started_at='2026-12-24T15:00:00Z', completed_at='2026-12-24T15:05:00Z',
                             steps=[dict(name='s', status='completed', conclusion='failure')]), **kw)
        jobs = {str(i): job(i) for i in range(20, 27)}
        jobs['20']['conclusion'] = 'cancelled'
        jobs['21']['conclusion'] = 'success'
        logs = {str(i): self.STAMP + 'FAIL case %d\n' % i for i in range(20, 27)}
        line, kept, calls = self.red_log(jobs=jobs, job_logs=logs, run_jobs={'10': sorted(jobs)})
        self.assertIn('job suite 22 (failure) ran 5 min | FAIL case 22 || job suite 23', line)
        self.assertIn('FAIL case 26 || 1 more red job(s) not read; https://', line)   # the cancelled one, read last
        self.assertNotIn('suite 21', line)
        self.assertEqual(len(calls), 5)
        self.assertIn('== job suite 26\nFAIL case 26', kept)
        # one refused log is counted and the others are still read, the first job's too
        line, _, _ = self.red_log(jobs=jobs, job_logs=dict(logs, **{'22': 503}), run_jobs={'10': sorted(jobs)}, run_total=107)
        self.assertIn(' — job suite 23 (failure) ran 5 min | FAIL case 23 || ', line)
        self.assertIn('FAIL case 26 || 2 more red job(s) not read || 100 more job(s) of the run not listed; https', line)
        line, _, _ = self.red_log(jobs=jobs, run_jobs={'10': sorted(jobs)})
        self.assertIn('failed log unavailable || 6 more red job(s) not read; https', line)
        unrun = {'22': jobs['22'], '20': dict(jobs['20'], steps=[], runner_name='')}
        line, _, _ = self.red_log(jobs=unrun, job_logs={'22': logs['22'], '20': 404}, run_jobs={'10': ['20', '22']})
        self.assertIn('job suite 20 (cancelled) got no runner in 5 min and left no log (HTTP 404)', line)

    def _ci_subprocess_capture(self, m, raw_log, *, link='https://github.com/example/checks/actions/runs/10/job/20',
                               index=1, extra_env=None, **state):
        """Run CI.failure_lines through the real gh stand-in on PATH and return (summary, saved_lines, index_data)."""
        from unittest.mock import patch
        self.out.mkdir(exist_ok=True)
        self.set_state(pr=True, log_failed=raw_log, **state)
        env = dict(self.env, **(extra_env or {}))
        with patch.dict(os.environ, env, clear=True):
            ci = m.CI(self.wt, self.out, 1, False)
            ci.slug = 'example/checks'
            said = ci.failure_lines(dict(name='mac-tests', link=link), index)
        log_path = self.out / ('ci-%02d.log' % index)
        idx_path = self.out / ('ci-%02d.failures' % index)
        saved = log_path.read_text(encoding='utf-8').splitlines() if log_path.exists() else None
        idx = m.read_failure_index(idx_path, len(saved)) if saved is not None and idx_path.exists() else None
        return said, saved, idx, idx_path

    def test_failure_predicate_and_local_matcher(self):
        m = self.ci_module()
        # failure_line keeps job_words' exact predicate (PASS is not widened globally), while excerpt_failure rejects
        # ordinary PASS and Go --- PASS: leaders and classifies explicit vs loose failures
        self.assertTrue(m.failure_line('PASS error description'))
        self.assertEqual(m.excerpt_failure('PASS error description'), (False, False))
        self.assertTrue(m.failure_line('--- PASS: TestError (0.00s)'))
        self.assertEqual(m.excerpt_failure('  --- PASS: TestError (0.00s)'), (False, False))
        self.assertEqual(m.excerpt_failure('ok error expected FAIL'), (False, False))
        for line in ('tests/test_a.py::test_error PASSED', 'tests/test_a.py::test_error[a b] PASSED   [  9%]',
                     'PASSED tests/test_a.py::test_error', '[gw0] [ 10%] PASSED tests/test_a.py::test_error'):
            self.assertEqual(m.excerpt_failure(line), (False, False), line)
            self.assertTrue(m.failure_line(line), line)
        self.assertEqual(m.excerpt_failure('FAILED tests/test_a.py::test_x - expected PASSED'), (True, True))
        self.assertEqual(m.excerpt_failure('tests/test_a.py::test_error FAILED [  9%]'), (True, False))
        self.assertEqual(m.excerpt_failure('test_error (m.C.test_error) ... ok'), (False, False))
        self.assertEqual(m.excerpt_failure('\x1b[32m  PASS error ok\x1b[0m'), (False, False))
        for line in ('  FAIL a shell case', 'not ok 2 bad', 'ERROR: test_bad (m.C)',
                     '##[error]Process completed', '  --- FAIL: TestBad (0.01s)',
                     'FAILED tests/test_a.py::test_x - AssertionError',
                     '\x1b[31mFAILED tests/test_a.py::test_y\x1b[0m'):
            with self.subTest(explicit=line):
                self.assertEqual(m.excerpt_failure(line), (True, True))
        for line in ('AssertionError: wrong value', 'expected 1 got 2', 'error: bad state',
                     'Traceback (most recent call last):', 'fatal: not a git repository',
                     'case.py:14\tAssertionError\twrong value', 'PASSWORD error'):
            with self.subTest(loose=line):
                self.assertEqual(m.excerpt_failure(line), (True, False))
        # 300 ordinary PASS and 500 Go --- PASS: passes mentioning errors, followed by a flood of loose error lines
        # and explicit FAIL, --- FAIL: and FAILED rows; local matcher skips CI parsing and keeps tabbed bodies intact
        lines = (['ok error expected'] + ['test_err (m.C.test_err) ... ok']
                 + ['PASS case %d error expected' % i for i in range(300)]
                 + ['    --- PASS: TestError_%d (0.00s)' % i for i in range(500)]
                 + ['error loose %d' % i for i in range(20)]
                 + ['FAIL\tpkg/a\t2026-12-25T10:00:00Z explicit shell',
                    '--- FAIL: TestExplicit (0.01s)',
                    'FAILED tests/test_a.py::test_explicit',
                    '\x1b[31mcase.py:14\tAssertionError\twrong value\x1b[0m'])
        local_matches = m.failure_line_indices('\n'.join(lines))
        base = 802
        want = [[base + i, False] for i in range(20)] + [
            [base + 20, True], [base + 21, True], [base + 22, True], [base + 23, False]]
        self.assertEqual(local_matches, want)
        # Local matcher does NOT mask Actions echoed blocks; mask_echoed=True does while preserving offsets
        echoed = '##[group]Run bash check.sh\necho FAIL never ran\n##[endgroup]\nFAIL real\n'
        self.assertEqual(m.failure_line_indices(echoed), [[1, False], [3, True]])
        self.assertEqual(m.failure_line_indices(echoed, mask_echoed=True), [[3, True]])
        # job_words output stays unchanged for PASS lines mentioning error words
        ci = object.__new__(m.CI)
        ci.scrub = lambda s: s
        jw = ci.job_words(dict(name='suite', conclusion='failure'),
                          '##[group]Run x\necho FAIL\n##[endgroup]\nok error\nPASS error note\nFAIL real\n', '')
        self.assertIn('PASS error note | FAIL real', jw)
        self.assertNotIn('echo FAIL', jw)
        self.assertNotIn('ok error', jw)

    def test_ci_failure_index_preserves_cr_continuations_and_tab_fields(self):
        m = self.ci_module()
        stamp = 'job\tstep\t2026-12-25T10:00:00Z '
        # Round 2 through full check + real gh subprocess: earlier failure, 200 ok error expected, neighbor,
        # CR continuation with failure in second tab field, neighbor, 100 passes -> indices 0 and 203
        r2_body = '\n'.join(
            [stamp + 'FAIL earlier failure']
            + [stamp + 'ok error expected in case %d' % i for i in range(200)]
            + [stamp + 'before neighbor',
               stamp + '10%\rcase.py:14\tAssertionError\twrong value',
               stamp + 'after neighbor']
            + [stamp + 'ok trailing %d' % i for i in range(100)]) + '\n'
        line, kept, calls = self.red_log('never read', r2_body)
        self.assertEqual(calls, [], 'single --log-failed call, no API log fetch')
        self.assertIn('FAIL earlier failure', line)
        saved_lines = kept.splitlines()
        self.assertNotIn('\r', kept)
        idx_path = self.out / 'ci-01.failures'
        raw_idx = idx_path.read_text(encoding='utf-8')
        self.assertNotIn('AssertionError', raw_idx)
        self.assertNotIn('FAIL', raw_idx)
        self.assertEqual(m.read_failure_index(idx_path, len(saved_lines)), [[0, True], [203, False]])
        self.assertEqual(saved_lines[0], stamp + 'FAIL earlier failure')
        self.assertEqual(saved_lines[203], 'case.py:14\tAssertionError\twrong value')
        # Round 3 through full check + real gh subprocess: two consecutive CR continuations ending in
        # AssertionError\t2026-12-25T11:00:00Z observed N after the same first field -> indices 0, 203 and 204
        r3_body = '\n'.join(
            [stamp + 'FAIL earlier failure']
            + [stamp + 'ok error expected in case %d' % i for i in range(200)]
            + [stamp + 'before neighbor',
               stamp + '10%\rcase.py:14\tAssertionError\t2026-12-25T11:00:00Z observed 1'
               + '\rcase.py:14\tAssertionError\t2026-12-25T11:00:00Z observed 2',
               stamp + 'after neighbor']
            + [stamp + 'ok trailing %d' % i for i in range(100)]) + '\n'
        _, kept3, calls3 = self.red_log('never read', r3_body)
        self.assertEqual(calls3, [])
        saved3 = kept3.splitlines()
        self.assertEqual(m.read_failure_index(self.out / 'ci-01.failures', len(saved3)),
                         [[0, True], [203, False], [204, False]])
        self.assertEqual(saved3[203], 'case.py:14\tAssertionError\t2026-12-25T11:00:00Z observed 1')
        self.assertEqual(saved3[204], 'case.py:14\tAssertionError\t2026-12-25T11:00:00Z observed 2')
        # Matrix through CI.failure_lines + real gh subprocess: ten repeated CR continuations, marker across tab
        # fields, <2 tabs (never looking through CR), U+2028/U+2029, LF/CRLF/blank lines, later steps/jobs without
        # groups, job named FAIL suite, per-job ECHOED_RE, secret scrubbing, empty matches, unchanged cut summaries
        ten_cr = stamp + '0%' + ''.join(
            '\rcase.py:14\tAssertionError\t2026-12-25T11:00:0%dZ observed %d' % (i, i) for i in range(10)) + '\n'
        _, saved, idx, _ = self._ci_subprocess_capture(m, ten_cr)
        self.assertEqual(idx, [[i, False] for i in range(1, 11)])
        self.assertEqual(len(saved), 11)
        # U+2028 and U+2029, CRLF + lone CR + \r\r\n, marker in tab field 1/2/3, <2 tabs before CR, blank lines
        mixed = (
            '\r\n\n'
            + stamp + 'before\u2028after\r\n'
            + stamp + 'para\u2029next\n'
            + '\n'
            + stamp + '10%\rFAIL\tpkg/a\t0.1s\r\n'
            + stamp + '20%\rcase.py:14\tAssertionError\twrong\r\n'
            + stamp + '30%\rcase.py:14\tcheck\tAssertionError: third field\n'
            + 'only-one-tab\tstill-one\rcase.py:14\tAssertionError\tno strip past cr\n'
            + stamp + 'trailing cr\r\r\n'
            + stamp + 'FAILED tests/test_z.py::test_last\r\n\r\n')
        _, saved, idx, _ = self._ci_subprocess_capture(m, mixed)
        want_idx = [[6, True], [8, False], [10, False], [12, False], [15, True]]
        self.assertEqual(idx, want_idx)
        self.assertEqual([saved[i] for i, _ in want_idx], [
            'FAIL\tpkg/a\t0.1s',
            'case.py:14\tAssertionError\twrong',
            'case.py:14\tcheck\tAssertionError: third field',
            'case.py:14\tAssertionError\tno strip past cr',
            stamp + 'FAILED tests/test_z.py::test_last'])
        # Job named FAIL suite, step named FAIL step, later steps/jobs without groups, trailing empty payload,
        # and per-job ECHOED_RE (unclosed group in job-a must not hide job-b's failure)
        multi = '\n'.join([
            'FAIL suite\tstep 1\t2026-12-25T10:00:00Z ok pass 1',
            'FAIL suite\tFAIL step\t2026-12-25T10:00:00Z PASS pass 2',
            'job-a\tstep 1\t2026-12-25T10:00:00Z ##[group]Run bash check.sh',
            'job-a\tstep 1\t2026-12-25T10:00:00Z echo FAIL never ran',
            'job-b\tstep 1\t2026-12-25T10:00:00Z --- FAIL: TestInB (0.01s)',
            'job-a\tstep 1\t2026-12-25T10:00:00Z ##[endgroup]',
            'job-b\tstep 2\t2026-12-25T10:00:00Z \x1b[31mFAIL later step no group\x1b[0m',
            'FAIL suite\tstep 2\t',
        ]) + '\n'
        _, saved, idx, _ = self._ci_subprocess_capture(m, multi)
        self.assertEqual(idx, [[4, True], [6, True]])
        self.assertIn('FAIL later step no group', saved[6])
        self.assertIn('FAIL suite\tstep 1', saved[0])
        # Secret scrubbing before matching: a secret containing FAIL is scrubbed and never falsely indexed;
        # a real failure carrying a secret is indexed and scrubbed in ci-01.log
        scrub_log = '\n'.join([
            stamp + 'using value FAILxyz here',
            stamp + 'FAIL real failure with FAILxyz and fakekey',
        ]) + '\n'
        said, saved, idx, idx_path = self._ci_subprocess_capture(
            m, scrub_log, extra_env={'TEST_SECRET': 'FAILxyz'})
        self.assertEqual(idx, [[1, True]])
        self.assertNotIn('FAILxyz', '\n'.join(saved) + said + idx_path.read_text())
        self.assertNotIn('fakekey', '\n'.join(saved) + said + idx_path.read_text())
        # The environment is read a fixed number of times, however many records the log holds
        from unittest.mock import patch
        reads = []
        for n in (1, 300):
            with patch.object(m.CI, 'scrubber', side_effect=m.CI.scrubber) as made:
                _, _, idx, _ = self._ci_subprocess_capture(m, (stamp + 'FAIL FAILxyz\n') * n, extra_env={'TEST_SECRET': 'FAILxyz'})
            self.assertEqual(len(idx), n)
            reads.append(made.call_count)
        self.assertEqual(reads[0], reads[1])
        # Unmatched log writes empty JSON list []
        _, saved, idx, idx_path = self._ci_subprocess_capture(m, stamp + 'ok all good\n' + stamp + 'PASS fine\n')
        self.assertEqual(idx, [])
        self.assertEqual(idx_path.read_text(encoding='utf-8').strip(), '[]')
        # ECHOED_RE framing keeps column-0 anchoring before per-line stripping: indented group markers are output,
        # indented ##[endgroup] inside an echoed block never closes it early, and trailing space on '##[group]Run ' stays
        indented_out = '\n'.join([
            stamp + '  ##[group]Run bash check.sh',
            stamp + '  FAIL real test failure inside output',
            stamp + '  ##[endgroup]',
        ]) + '\n'
        _, _, idx, _ = self._ci_subprocess_capture(m, indented_out)
        self.assertEqual(idx, [[1, True]])
        self.assertEqual(m.index_api_logs([('suite', '  ##[group]Run bash check.sh\n  FAIL real test failure inside output\n  ##[endgroup]')],
                                          lambda s: s, 4), [[2, True]])
        nested_end = '\n'.join([
            stamp + '##[group]Run cat <<EOF',
            stamp + '  ##[endgroup]',
            stamp + '  echo FAIL never ran',
            stamp + '##[endgroup]',
        ]) + '\n'
        _, _, idx, _ = self._ci_subprocess_capture(m, nested_end)
        self.assertEqual(idx, [])
        self.assertEqual(m.index_api_logs([('suite', '##[group]Run cat <<EOF\n  ##[endgroup]\n  echo FAIL never ran\n##[endgroup]')],
                                          lambda s: s, 5), [])
        multiline_run = '\n'.join([
            stamp + '##[group]Run ',
            stamp + 'echo FAIL never ran',
            stamp + '##[endgroup]',
        ]) + '\n'
        _, _, idx, _ = self._ci_subprocess_capture(m, multiline_run)
        self.assertEqual(idx, [])
        self.assertEqual(m.failure_line_indices('##[group]Run \necho FAIL never ran\n##[endgroup]\n', mask_echoed=True), [])
        # Cut-job attribution and summary remain unchanged
        cut_log = ''.join('%s\tthe suite\t%s%s\n' % (k, self.STAMP, s) for k, s in (
            ('keel', '  ok   keel before hang'),
            ('keel', "##[error]The action 'the suite' has timed out after 60 minutes."),
            ('wharf', '  FAIL a case'), ('wharf', '  ok   wharf last')))
        said, saved, idx, _ = self._ci_subprocess_capture(
            m, cut_log, link='https://github.com/example/checks/actions/runs/10')
        self.assertTrue(said.startswith('job keel cut; the last case it printed: ok   keel before hang | keel'), said)
        self.assertEqual(idx, [[1, True], [2, True]])

    def test_ci_failure_index_api_fallback_and_transport_edges(self):
        from unittest.mock import patch
        m = self.ci_module()
        # 1) API fallback across two jobs (one named FAIL suite): headings never matched, ECHOED_RE masked per job,
        #    tabs inside API bodies never stripped, job_words summary and API call count unchanged
        job1 = dict(id=20, name='FAIL suite', status='completed', conclusion='failure', runner_name='mac-1',
                    started_at='2026-12-24T15:00:00Z', completed_at='2026-12-24T15:05:00Z',
                    steps=[dict(name='s', status='completed', conclusion='failure')])
        job2 = dict(job1, id=21, name='unit-suite')
        log1 = '\ufeff' + ''.join(self.STAMP + s + '\n' for s in (
            '##[group]Run bash check.sh', 'echo FAIL never ran', '##[endgroup]',
            'ok passing error', 'PASS passing error', '--- PASS: TestOk (0.00s)',
            'FAIL\tpkg/a\t2026-12-25T10:00:00Z bad row'))
        log2 = ''.join(self.STAMP + s + '\n' for s in (
            'ok 1', 'case.py:14\tAssertionError\t2026-12-25T11:00:00Z observed 1',
            'FAILED tests/test_b.py::test_fail'))
        line, kept, calls = self.red_log(
            jobs={'20': job1, '21': job2}, job_logs={'20': log1, '21': log2}, run_jobs={'10': ['20', '21']})
        self.assertEqual(len(calls), 2)
        self.assertIn('job FAIL suite (failure) ran 5 min | PASS passing error | FAIL\tpkg/a', line)
        saved = kept.splitlines()
        # 0: == job FAIL suite, 1..3: echoed, 4..6: passes, 7: FAIL\tpkg/a...,
        # 8: == job unit-suite, 9: ok 1, 10: case.py:14..., 11: FAILED ...
        self.assertEqual(m.read_failure_index(self.out / 'ci-01.failures', len(saved)),
                         [[7, True], [10, False], [11, True]])
        self.assertEqual(saved[0], '== job FAIL suite')
        self.assertEqual(saved[7], 'FAIL\tpkg/a\t2026-12-25T10:00:00Z bad row')
        self.assertEqual(saved[10], 'case.py:14\tAssertionError\t2026-12-25T11:00:00Z observed 1')
        # 2) Non-UTF-8 bytes from --log-failed trigger decode-error fallback to API job log
        line, kept, calls = self.red_log(self.STAMP + 'FAIL from api after bad bytes\n', log_failed_hex='fffe')
        self.assertEqual(len(calls), 1)
        self.assertIn('FAIL from api after bad bytes', line)
        self.assertEqual(m.read_failure_index(self.out / 'ci-01.failures', len(kept.splitlines())), [[1, True]])
        # 3) Rate limit with CRLF stderr on --log-failed retries once and indexes the log with no API fallback
        self.tearDown(); self.doCleanups(); self.setUp()
        self.env['CHECK_CI_RATE_PAUSE_MAX'] = '0'
        m_rate = self.ci_module()
        raw = 'job\tstep\t2026-12-25T10:00:00Z 10%\rcase.py:14\tAssertionError\tafter retry\n'
        said, saved, idx, _ = self._ci_subprocess_capture(m_rate, raw, log_failed_rate_once=True)
        self.assertIn('AssertionError', said)
        self.assertEqual(idx, [[1, False]])
        self.assertEqual(sum(1 for e in self.events() if e[:3] == ['gh', 'run', 'view']), 2)
        # Also verify stderr universal newlines on --log-failed directly via _run_once
        self.set_state(pr=True, log_failed_rate_once=True)
        with patch.dict(os.environ, self.env, clear=True):
            ci_rl = m_rate.CI(self.wt, self.out, 1, False)
            ci_rl.slug = 'example/checks'
            with self.assertRaises(m_rate.RateLimited) as cm:
                ci_rl._run_once('gh', 'run', 'view', '10', '--log-failed', '--job', '20', '--repo', 'example/checks', raw=True)
        self.assertIn('rate limit', str(cm.exception))
        # And non-rate-limit refusal with CRLF/CR stderr restores universal newlines before returning
        self.set_state(pr=True, log_failed_stderr='line1\r\nline2\rline3\r\n')
        with patch.dict(os.environ, self.env, clear=True):
            ci_err = m_rate.CI(self.wt, self.out, 1, False)
            p_err = ci_err._run_once('gh', 'run', 'view', '10', '--log-failed', '--job', '20', '--repo', 'example/checks',
                                     ok=(0, 1), raw=True)
        self.assertEqual(p_err.returncode, 1)
        self.assertEqual(p_err.stderr, 'line1\nline2\nline3\n')
        # 4) Timeout on --log-failed preserves timeout fallback to API job log; scope the short timeout to the
        #    --log-failed call alone so fallback gh api stand-ins keep the full CALL_TIMEOUT under runner load
        self.tearDown(); self.doCleanups(); self.setUp()
        real_run_once = m.CI._run_once
        def short_log_failed(ci_self, *args, **kwargs):
            if '--log-failed' in args and kwargs.get('timeout') is None:
                kwargs = dict(kwargs, timeout=0.3)
            return real_run_once(ci_self, *args, **kwargs)
        with patch.object(m.CI, '_run_once', short_log_failed):
            said, saved, idx, _ = self._ci_subprocess_capture(
                m, '', log_failed_sleep=5,
                jobs={'20': dict(id=20, name='check', status='completed', conclusion='failure', runner_name='mac-1',
                                 started_at='2026-12-24T15:00:00Z', completed_at='2026-12-24T15:05:00Z',
                                 steps=[dict(name='s', status='completed', conclusion='failure')])},
                job_logs={'20': self.STAMP + 'FAIL after timeout\n'})
        self.assertIn('FAIL after timeout', said)
        self.assertEqual(idx, [[1, True]])
        # 5) Other commands preserve text=True universal newlines
        ci = m.CI(self.wt, self.out, 1, False)
        out = ci.run(sys.executable, '-c', 'import sys; sys.stdout.buffer.write(b"a\\rb\\r\\nc\\n")', raw=True).stdout
        self.assertEqual(out, 'a\nb\nc\n')

    def test_ci_failure_index_lifecycle_validation_and_write_errors(self):
        from unittest.mock import patch
        m = self.ci_module()
        stamp = 'job\tstep\t2026-12-25T10:00:00Z '
        # 1) Output dir reused: stale index cleared when a later capture has no log or no Actions link
        _, _, idx, idx_path = self._ci_subprocess_capture(m, stamp + 'FAIL first capture\n')
        self.assertEqual(idx, [[0, True]])
        self.assertTrue(idx_path.is_file())
        said, _, _, _ = self._ci_subprocess_capture(m, '', link='https://example.invalid/not-actions')
        self.assertIn('failed log unavailable', said)
        self.assertFalse(idx_path.exists(), 'stale index cleared when link has no Actions run')
        _, _, idx, _ = self._ci_subprocess_capture(m, stamp + 'FAIL second capture\n')
        self.assertEqual(idx, [[0, True]])
        said, _, _, _ = self._ci_subprocess_capture(
            m, '', jobs={'20': dict(id=20, name='check', status='completed', conclusion='failure')},
            job_logs={'20': 404})
        self.assertIn('left no log (HTTP 404)', said)
        self.assertFalse(idx_path.exists(), 'stale index cleared when API fallback proves unavailable')
        # 2) Misalignment leaves no index and leaves the summary/verdict intact
        self.assertIsNone(m.index_failed_log(stamp + 'FAIL a\n', lambda s: s, 99))
        self.assertIsNone(m.index_api_logs([('j', 'FAIL a')], lambda s: s, 99))
        # A secret containing a newline collapses display lines vs per-record scrub -> misalignment skips index
        said, saved, idx, _ = self._ci_subprocess_capture(
            m, stamp + 'line1\n' + stamp + 'FAIL line2\n', extra_env={'BAD_SECRET': 'line1\n' + stamp})
        self.assertIn('FAIL line2', said)
        self.assertFalse(idx_path.exists())
        self.assertIsNotNone(saved)
        # 3) Write failure (directory at index path, or os.replace OSError) leaves no temp file and keeps verdict
        idx_path.mkdir()
        said, saved, _, _ = self._ci_subprocess_capture(m, stamp + 'FAIL under dir\n')
        self.assertIn('FAIL under dir', said)
        self.assertEqual(saved, [stamp + 'FAIL under dir'])
        self.assertEqual(list(self.out.glob('.ci-01.failures.*.tmp')), [])
        idx_path.rmdir()
        with patch.object(m.os, 'replace', side_effect=OSError('disk full')):
            said, saved, _, _ = self._ci_subprocess_capture(m, stamp + 'FAIL replace fails\n')
        self.assertIn('FAIL replace fails', said)
        self.assertFalse(idx_path.exists())
        self.assertEqual(list(self.out.glob('.ci-01.failures.*.tmp')), [])
        # 4) read_failure_index rejects missing, unreadable, malformed, unordered, duplicate, out-of-range, deep JSON
        missing = self.root / 'no-such.failures'
        self.assertIsNone(m.read_failure_index(missing, 5))
        dir_idx = self.root / 'dir.failures'
        dir_idx.mkdir()
        self.assertIsNone(m.read_failure_index(dir_idx, 5))
        sample = self.root / 'sample.failures'
        for bad in ('', '{', '{}', '"[]"', '123', 'null', '[[0]]', '[[0, true, 1]]', '[["0", true]]',
                    '[[true, true]]', '[[0, 1]]', '[[0.0, true]]', '[[-1, true]]', '[[5, true]]',
                    '[[2, true], [2, false]]', '[[3, true], [1, false]]', '["bad"]'):
            with self.subTest(bad=bad):
                sample.write_text(bad, encoding='utf-8')
                self.assertIsNone(m.read_failure_index(sample, 5))
        sample.write_bytes(b'\xff\xfe')
        self.assertIsNone(m.read_failure_index(sample, 5))
        sample.write_text('[' * 2000 + ']' * 2000, encoding='utf-8')
        self.assertIsNone(m.read_failure_index(sample, 5))
        sample.write_text('[[0, true]]', encoding='utf-8')
        with patch.object(m.json, 'loads', side_effect=RecursionError('deep')):
            self.assertIsNone(m.read_failure_index(sample, 5))
        self.assertIsNone(m.read_failure_index(sample, True))
        self.assertIsNone(m.read_failure_index(sample, -1))
        sample.write_text('[]\n', encoding='utf-8')
        self.assertEqual(m.read_failure_index(sample, 0), [])
        self.assertEqual(m.read_failure_index(sample, 5), [])
        sample.write_text('[[0, true], [4, false]]\n', encoding='utf-8')
        self.assertEqual(m.read_failure_index(sample, 5), [[0, True], [4, False]])

    def test_builder_ci_with_no_verdict_is_pending_never_local(self):
        # builder-ci-only: once CI is the branch's road, a vendor build's check never runs the local line; a CI that
        # gives no verdict (gh gone quiet, the --ci-wait window) is PENDING, exit 75, never FAILED
        self.builder_contract()
        self.env['CHECK_CI_BACKOFF'] = '0'   # a refused read is tried again first (the next case): no pause here
        # a 5xx is waited out while the window lasts (vendor-ci-wait): 3 s stand in for --ci-wait's minutes
        for state, args, why, wait_s in (
                ({'checks_error': True}, (), 'command refused: gh api (exit 1, server error)', '3'),
                ({'checks_error': True, 'checks_stderr': 'gh: not logged into any GitHub hosts'}, (),
                 'command refused: gh api (exit 1, auth)', None),
                ({}, ('--ci-wait', '0'), 'no CI verdict within --ci-wait', None)):
            with self.subTest(why=why):
                if wait_s:
                    self.env['CHECK_CI_WAIT_S'] = wait_s
                else:
                    self.env.pop('CHECK_CI_WAIT_S', None)
                self.env['CHECK_CI_AUTH_BOUND'] = '0'   # a sign-in's blip has its own cases below
                self.set_state(pr=True, **state)
                (self.root / 'local').unlink(missing_ok=True)
                p = self.run_check('--builder', *args)
                self.assertEqual(p.returncode, 75, p.stdout + p.stderr)
                last = (self.out / 'summary').read_text().splitlines()[-1]
                self.assertTrue(last.startswith('PENDING CI — ' + why), last)
                self.assertNotIn('no CI road', p.stdout)
                self.assertNotIn('FAILED', p.stdout)
                self.assertFalse((self.root / 'local').exists())
        # a repo with no CI road for the checkout (no PR workflow) still runs its local line: its only check
        (self.wt / '.github/workflows/check.yml').write_text('on: [push]\n')
        self.g('add', '.'); self.g('commit', '-qm', 'push only')
        p = self.run_check('--builder')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn('(no PR workflow)', p.stdout)
        self.assertTrue((self.root / 'local').exists())

    def test_builder_one_refused_read_is_tried_again(self):
        # a gh blip (an HTTP 503 from pr checks) is read again before it is PENDING: one blip never holds a vendor build
        self.builder_contract()
        self.env['CHECK_CI_BACKOFF'] = '0'
        self.set_state(pr=True, checks_errors=2)
        p = self.run_check('--builder')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertTrue((self.out / 'summary').read_text().endswith('DONE 2/2\n'), p.stdout)
        self.assertFalse((self.root / 'local').exists())
        self.assertEqual(json.loads(self.state.read_text())['errs'], 2)
        # and so it is for every caller since checks-ci-only: no local line stands behind a blip
        self.set_state(pr=True, checks_errors=2)
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertTrue((self.out / 'summary').read_text().endswith('DONE 3/3\n'), p.stdout)
        self.assertFalse((self.root / 'local').exists())

    def test_builder_rate_limit_is_waited_out_never_pending(self):
        # vendor-ci-wait (2026-12-15): most PENDING CI stall alerts of 2026-12-01..15 named `gh pr checks` or `gh pr
        # view` refused on a rate limit; one clears by itself, so the wait reads it out past REFUSED_TRIES (3), at its
        # own longer pauses, and the verdict that follows stands
        self.builder_contract()
        self.env.update(CHECK_CI_BACKOFF='0', CHECK_CI_RATE_BACKOFF='0', CHECK_CI_RATE_PAUSE_MAX='0')
        self.set_state(pr=True, checks_errors=5,
                       checks_stderr='You have exceeded a secondary rate limit (HTTP 403)')
        p = self.run_check('--builder')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertTrue((self.out / 'summary').read_text().endswith('DONE 2/2\n'), p.stdout)
        self.assertIn('was refused (rate limit); trying again', p.stdout)
        self.assertEqual(json.loads(self.state.read_text())['errs'], 5)
        self.assertFalse((self.root / 'local').exists())
        # an auth refusal that names a missing permission does not clear by itself: REFUSED_TRIES, then PENDING with
        # its cause and its HTTP status
        self.set_state(pr=True, checks_errors=5,
                       checks_stderr='gh: Resource not accessible by personal access token (HTTP 403)')
        p = self.run_check('--builder')
        self.assertEqual(p.returncode, 75, p.stdout + p.stderr)
        last = (self.out / 'summary').read_text().splitlines()[-1]
        self.assertTrue(last.startswith('PENDING CI — command refused: gh api (exit 1, auth, HTTP 403)'), last)
        self.assertTrue(last.endswith('the queue looks at CI again by itself'), last)
        self.assertEqual(json.loads(self.state.read_text())['errs'], 4)

    def test_a_sign_in_refused_mid_check_is_waited_out(self):
        # ci-wait-auth-blip (2026-12-24): two builds ended PENDING on an auth refusal after hours of answered reads; one
        # that clears is waited out past REFUSED_TRIES (3), each try a gh of its own, and the verdict after it stands
        self.builder_contract()
        self.env['CHECK_CI_BACKOFF'] = '0'
        for args, done in ((('--builder',), 'DONE 2/2\n'), ((), 'DONE 3/3\n')):
            self.set_state(pr=True, checks_errors=5, checks_stderr='gh: Bad credentials (HTTP 401)')
            p = self.run_check(*args)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertTrue((self.out / 'summary').read_text().endswith(done), p.stdout)
            self.assertIn('was refused (auth); trying again', p.stdout)
            self.assertEqual(json.loads(self.state.read_text())['errs'], 5)
        # still refused past the bound: PENDING, naming the call and the HTTP status, nothing of what gh said
        self.env['CHECK_CI_AUTH_BOUND'] = '0.5'
        self.set_state(pr=True, checks_error=True,
                       checks_stderr='< HTTP/2.0 401 Unauthorized\n< X-Made-Up: headerword\ngh: Bad credentials (HTTP 401)')
        p = self.run_check('--builder')
        self.assertEqual(p.returncode, 75, p.stdout + p.stderr)
        summary = (self.out / 'summary').read_text()
        self.assertTrue(summary.splitlines()[-1].startswith(
            'PENDING CI — command refused: gh api (exit 1, auth, HTTP 401)'), summary)
        for word in ('headerword', 'credentials', 'fakekey'):
            self.assertNotIn(word, p.stdout + p.stderr + summary)
        # a write is asked once, however its sign-in was refused
        self.set_state(pr=True, draft=True, ready_refused=True, ready_stderr='gh: Bad credentials (HTTP 401)')
        self.calls.unlink()
        p = self.run_check('--builder')
        self.assertEqual(p.returncode, 75, p.stdout + p.stderr)
        self.assertIn('PENDING CI — command refused: gh pr ready (exit 1, auth, HTTP 401)', p.stdout)
        self.assertEqual(len([e for e in self.events() if e[:3] == ['gh', 'pr', 'ready']]), 1)

    def test_a_sign_in_blip_is_bounded_and_needs_an_answered_read(self):
        from unittest.mock import patch
        m = self.ci_module()
        self.assertEqual(m.AUTH_BOUND, 900.0)
        self.out.mkdir()
        tick, pauses = [0], []
        def sleep(seconds): pauses.append(seconds); tick[0] += seconds
        clock = types.SimpleNamespace(monotonic=lambda: tick[0], sleep=sleep, strftime=time.strftime, time=time.time)
        def ask(stderr, answered=True, minutes=120, **state):
            """The pauses of one checks read refused with STDERR, and what it raised (None: it was answered)."""
            self.set_state(pr=True, pushed=True, checks_stderr=stderr, **(state or dict(checks_error=True)))
            tick[0], pauses[:] = 0, []
            ci = m.CI(self.wt, self.out, minutes, False)
            ci.slug, ci.on_road = 'example/checks', True
            if answered:
                ci.rest('pulls/17')
            self.assertEqual(ci.read_answered, answered)
            try:
                ci.patient(ci.checks, 17, head='some-head')
            except m.Unavailable as e:
                again = len(pauses)
                if isinstance(e, m.SignInRefused) and answered:
                    # the next read of the same refusal has no second bound of its own
                    with self.assertRaises(m.SignInRefused):
                        ci.patient(ci.checks, 17, head='some-head')
                    self.assertEqual(len(pauses), again)
                return list(pauses), e
            self.assertIsNone(ci.auth_since)
            return list(pauses), None
        blip = 'gh: Bad credentials (HTTP 401)'
        tries = [15.0, 30.0, 60.0]   # REFUSED_TRIES, as any refusal nothing says will clear
        with patch.dict(os.environ, self.env, clear=True), patch.object(m, 'time', clock):
            self.assertEqual(ask(blip, checks_errors=2), ([15.0, 30.0], None))
            for said in (blip, 'gh: Forbidden (HTTP 403)'):
                got, e = ask(said)
                self.assertEqual((sum(got), got[:4]), (900.0, tries + [60.0]))
                self.assertNotIsInstance(e, m.Deadline)
                self.assertEqual(str(e), 'command refused: gh api (exit 1, auth, HTTP %s)' % said[-4:-1])
            # the window the wait has ends it first, in the refusal's words
            got, e = ask(blip, minutes=5)
            self.assertEqual(sum(got), 300.0)
            self.assertIsInstance(e, m.WaitedOut)
            self.assertEqual(str(e), 'command refused: gh api (exit 1, auth, HTTP 401)')
            # no read answered yet: this host is signed out
            self.assertEqual(ask(blip, answered=False)[0], tries)
            # what the sign-in lacks is no blip
            for said in ('gh: Resource not accessible by integration (HTTP 403)', 'gh: Must have admin rights (HTTP 403)',
                         'GraphQL: insufficient scopes', 'gh: Resource protected by organization SAML enforcement. (HTTP 403)',
                         'gh: Forbidden (HTTP 403)\ngh: This API operation needs the "read:org" scope.'):
                with self.subTest(said=said):
                    got, e = ask(said)
                    self.assertEqual(got, tries)
                    self.assertNotIsInstance(e, m.SignInRefused)
                    self.assertIn('(exit 1, auth', str(e))

    def test_rate_limit_pauses_and_wait_read_counts(self):
        # ci-wait-calls: pending and absent checks cost two reads a minute, four times that in the
        # window's last tenth, and a PR read every five minutes.
        m = self.ci_module()
        self.assertEqual((m.RATE_BACKOFF, m.POLL), ((60.0, 120.0, 300.0), 60.0))
        self.out.mkdir()
        from unittest.mock import patch
        tick, pauses = [0], []
        def sleep(seconds): pauses.append(seconds); tick[0] += seconds
        clock = types.SimpleNamespace(monotonic=lambda: tick[0], sleep=sleep, strftime=time.strftime, time=time.time)
        for state in (dict(pending_polls=10 ** 6), dict(missing=True), dict(no_checks=True)):
            with self.subTest(state=state):
                self.set_state(pr=True, pushed=True, **state)
                self.calls.unlink(missing_ok=True)
                tick[0], pauses[:] = 0, []
                with patch.dict(os.environ, self.env, clear=True), patch.object(m, 'time', clock):
                    ci = m.CI(self.wt, self.out, 11, False)
                    ci.slug = 'example/checks'
                    with self.assertRaises(m.Deadline):
                        ci.wait(17, self.g('rev-parse', 'HEAD'), ['mac-tests', 'linux-tests'])
                # the last tenth of the 11 minutes begins at 594 s; the PR's read at 600 s splits one pause
                self.assertEqual(pauses, [60.0] * 9 + [54.0, 6.0, 9.0, 15.0, 15.0, 15.0, 6.0])
                reads = [e for e in self.events() if e[:2] == ['gh', 'api']]
                self.assertEqual(len(reads), 33)   # 15 checks + 15 statuses + PR at 0, 5 and 10 min
                self.assertEqual(sum(e[2].endswith('/pulls/17') for e in reads), 3)
        # and the refusals' pauses: a rate limit's own (run()'s one wait for the read, the limit's 60 s with no reset
        # header, then patient()'s RATE_BACKOFF), a 5xx's BACKOFF
        for stderr_msg, want in (('API rate limit exceeded (HTTP 403)', [60.0, 60.0, 120.0, 300.0]),
                                 ('HTTP 502 Bad Gateway', [15.0, 30.0, 60.0, 60.0])):
            self.set_state(pr=True, pushed=True, checks_errors=4, checks_stderr=stderr_msg)
            tick[0], pauses[:] = 0, []
            with patch.dict(os.environ, dict(self.env, CHECK_CI_BUILDER='1'), clear=True), \
                    patch.object(m, 'time', clock), patch.object(m, 'BACKOFF', (15.0, 30.0, 60.0)):
                ci = m.CI(self.wt, self.out, 120, False)
                ci.slug, ci.on_road = 'example/checks', True
                self.assertEqual(ci.wait(17, self.g('rev-parse', 'HEAD'), ['mac-tests', 'linux-tests']), 0)
            self.assertEqual(pauses, want, stderr_msg)

    def test_wait_low_allowance_grows_pause_until_response_reset(self):
        from unittest.mock import patch
        m = self.ci_module()
        self.out.mkdir()
        tick, pauses = [0], []
        def sleep(seconds): pauses.append(seconds); tick[0] += seconds
        clock = types.SimpleNamespace(monotonic=lambda: tick[0], sleep=sleep,
                                      strftime=time.strftime, time=lambda: 1000 + tick[0])
        # Half of the last tenth left: two minutes. Near exhaustion: capped at five minutes.
        # Later replies omit headers; neither that nor a 304 is allowed to erase the pause before reset.
        self.set_state(pr=True, pushed=True, pending_polls=10 ** 6, poll_allowances=[
            dict(Limit=5000, Remaining=500, Reset=1600),
            dict(Limit=5000, Remaining=250, Reset=1600),
            dict(Limit=5000, Remaining=50, Reset=1600)])
        with patch.dict(os.environ, self.env, clear=True), patch.object(m, 'time', clock):
            ci = m.CI(self.wt, self.out, 15, False)
            ci.slug = 'example/checks'
            reads, real_checks = [], ci.checks
            def checks(*args, **kwargs):
                reads.append(tick[0])
                return real_checks(*args, **kwargs)
            with patch.object(ci, 'checks', checks), self.assertRaises(m.Deadline):
                ci.wait(17, self.g('rev-parse', 'HEAD'), ['mac-tests', 'linux-tests'])
        self.assertEqual(reads, [0, 60, 180, 480, 600, 660, 720, 780, *range(810, 900, 15)])
        self.assertEqual(tick[0], 900)
        self.assertFalse(any('rate_limit' in e[2] for e in self.events() if e[:2] == ['gh', 'api']))

    def test_wait_low_allowance_on_pr_only_wakeup_delays_checks(self):
        from unittest.mock import patch
        m = self.ci_module()
        self.out.mkdir()
        head = self.g('rev-parse', 'HEAD')
        moved = self.main_commit()
        cases = [('pending', 11), ('pass', 11), ('fail', 11), ('moved', 11),
                 ('deadline', 9), ('dirty', 15), ('dirty', 10), ('reset', 16)]
        for status in (200, 304):
            for result, minutes in cases:
                with self.subTest(status=status, result=result, minutes=minutes):
                    self.set_state(pr=True, pushed=True)
                    self.g('update-ref', 'refs/remotes/origin/main', moved)
                    tick, reads, heads = [0], [], []
                    def sleep(seconds): tick[0] += seconds
                    clock = types.SimpleNamespace(monotonic=lambda: tick[0], sleep=sleep,
                                                  strftime=time.strftime, time=lambda: 1000 + tick[0])
                    def read(*args, **kwargs):
                        path, started = args[2], tick[0]
                        tick[0] += 1   # every endpoint takes a second, separating PR and check wakeups
                        reply, headers = 200, ''
                        if path.endswith('/pulls/17'):
                            heads.append(started)
                            body = dict(state='open', head=dict(sha='f' * 40 if result == 'moved' and started > 350
                                                               else head),
                                        mergeable_state='dirty' if result == 'dirty' else 'clean')
                            headers = 'ETag: "pr"\r\n'
                            if started == 301:
                                reply = status
                                headers += ('X-RateLimit-Limit: 5000\r\nX-RateLimit-Remaining: 10\r\n'
                                            'X-RateLimit-Reset: 1600\r\n')
                                if status == 304:
                                    self.assertIn('If-None-Match: "pr"', args)
                        elif '/check-runs?' in path:
                            reads.append(started)
                            runs = [] if result == 'dirty' and started >= 249 else [dict(
                                name='mac-tests', status='completed' if result in ('pass', 'fail') and started > 350
                                else 'in_progress', conclusion='failure' if result == 'fail' else 'success',
                                details_url='')]
                            body = dict(check_runs=runs)
                        else:
                            self.assertIn('/status?', path)
                            body = dict(statuses=[])
                        text = 'HTTP/2.0 %d\r\n%s\r\n%s' % (
                            reply, headers, '' if reply == 304 else json.dumps(body))
                        return subprocess.CompletedProcess(args, 0, text, '')
                    with patch.dict(os.environ, self.env, clear=True), patch.object(m, 'time', clock):
                        ci = m.CI(self.wt, self.out, minutes, False)
                        ci.slug = 'example/checks'
                        with patch.object(ci.polls, 'read', read):
                            if result == 'dirty' and minutes == 15:
                                with self.assertRaises(m.Dirty):
                                    ci.wait(17, head, ['mac-tests'])
                            elif result in ('pending', 'deadline', 'dirty', 'reset'):
                                with self.assertRaises(m.Deadline):
                                    ci.wait(17, head, ['mac-tests'])
                                self.assertEqual(tick[0], minutes * 60)
                            else:
                                self.assertEqual(ci.wait(17, head, ['mac-tests']), int(result != 'pass'))
                    self.assertEqual(reads[:5], [1, 63, 125, 187, 249])
                    self.assertEqual(heads[:2], [0, 301])
                    self.assertEqual(reads[5:6], [] if result == 'deadline' else [551])
                    if result in ('pending', 'moved', 'dirty', 'reset'):
                        self.assertEqual(heads[:3], [t for t in (0, 301, 602) if t < minutes * 60])
                    if result in ('pass', 'fail'):
                        self.assertEqual(heads[-1], 553, 'a verdict still needs a fresh PR read')
                    if result == 'reset':
                        self.assertEqual(reads[6:8], [613, 675], 'normal cadence resumes at the reset')
                    self.assertEqual(ci.head_moved, result == 'moved')
                    self.assertEqual(ci.dirty_read, result == 'dirty' and minutes == 15)
                    self.assertEqual(ci.existing_red, result == 'fail')

    def test_wait_head_moves_between_pr_reads(self):
        from unittest.mock import patch
        m = self.ci_module()
        self.out.mkdir()
        # A pending wait catches the move on poll six; either verdict catches it at once, on poll three.
        for state, seconds, polls in ((dict(pending_polls=10 ** 6), 300, 5),
                                      (dict(pending_polls=2), 120, 3),
                                      (dict(pending_polls=2, red=True), 120, 3)):
            with self.subTest(state=state):
                self.set_state(pr=True, pushed=True, move_on_poll=2, **state)
                self.calls.unlink(missing_ok=True)
                tick = [0]
                def sleep(seconds): tick[0] += seconds
                clock = types.SimpleNamespace(monotonic=lambda: tick[0], sleep=sleep,
                                              strftime=time.strftime, time=time.time)
                with patch.dict(os.environ, self.env, clear=True), patch.object(m, 'time', clock):
                    ci = m.CI(self.wt, self.out, 10, False)
                    ci.slug = 'example/checks'
                    self.assertEqual(ci.wait(17, self.g('rev-parse', 'HEAD'), ['mac-tests', 'linux-tests']), 1)
                self.assertTrue(ci.head_moved)
                self.assertEqual(tick[0], seconds)
                self.assertEqual(json.loads(self.state.read_text())['polls'], polls)
                self.assertEqual(sum(e[:2] == ['gh', 'api'] and e[2].endswith('/pulls/17')
                                     for e in self.events()), 2)

    def test_wait_refreshes_head_before_early_no_answer(self):
        from unittest.mock import patch
        m = self.ci_module()
        self.out.mkdir()
        for cause in ('unstarted job', 'refused checks'):
            with self.subTest(cause=cause):
                self.set_state(pr=True, pushed=True, pending_polls=1,
                               rows=[['fail', self.JOB + '30']], jobs={'30': self.UNSTARTED})
                tick = [0]
                def sleep(seconds):
                    tick[0] += seconds
                    state = json.loads(self.state.read_text())
                    state['moved'] = True
                    if cause == 'refused checks':
                        state['checks_error'] = True
                    self.state.write_text(json.dumps(state))
                clock = types.SimpleNamespace(monotonic=lambda: tick[0], sleep=sleep,
                                              strftime=time.strftime, time=time.time)
                with patch.dict(os.environ, self.env, clear=True), patch.object(m, 'time', clock):
                    ci = m.CI(self.wt, self.out, 10, False)
                    ci.slug = 'example/checks'
                    self.assertEqual(ci.wait(17, self.g('rev-parse', 'HEAD'), ['mac-tests', 'linux-tests']), 1)
                self.assertTrue(ci.head_moved)
                self.assertEqual(tick[0], 60)
                self.assertIn('FAILED CI head moved or PR closed', (self.out / 'summary').read_text())

    def test_wait_backoff_bounds_elapsed_head_staleness(self):
        from unittest.mock import patch
        m = self.ci_module()
        self.out.mkdir()
        for moved in (False, True):
            with self.subTest(moved=moved):
                self.set_state(pr=True, pushed=True, pending_polls=10 ** 6,
                               poll_allowances=[dict(Limit=5000, Remaining=50, Reset=4600)])
                tick, heads, reads = [0], [], []
                def sleep(seconds):
                    tick[0] += seconds
                    if moved and tick[0] >= 60:
                        state = json.loads(self.state.read_text())
                        state['moved'] = True
                        self.state.write_text(json.dumps(state))
                clock = types.SimpleNamespace(monotonic=lambda: tick[0], sleep=sleep,
                                              strftime=time.strftime, time=lambda: 1000 + tick[0])
                with patch.dict(os.environ, self.env, clear=True), patch.object(m, 'time', clock):
                    ci = m.CI(self.wt, self.out, 10, False)
                    ci.slug = 'example/checks'
                    real_head, real_checks = ci.same_head, ci.checks
                    def head(*args, **kwargs):
                        heads.append(tick[0])
                        return real_head(*args, **kwargs)
                    def checks(*args, **kwargs):
                        reads.append(tick[0])
                        return real_checks(*args, **kwargs)
                    with patch.object(ci, 'same_head', head), patch.object(ci, 'checks', checks):
                        if moved:
                            self.assertEqual(ci.wait(17, self.g('rev-parse', 'HEAD'), ['mac-tests', 'linux-tests']), 1)
                        else:
                            with self.assertRaises(m.Deadline):
                                ci.wait(17, self.g('rev-parse', 'HEAD'), ['mac-tests', 'linux-tests'])
                self.assertEqual(heads, [0, 300])
                self.assertEqual(reads, [0] if moved else [0, 300])
                self.assertEqual(ci.head_moved, moved)
                self.assertEqual(tick[0], 300 if moved else 600)

    def test_dirty_confirmation_respects_check_backoff_and_deadline(self):
        from unittest.mock import patch
        m = self.ci_module()
        self.out.mkdir()
        moved = self.main_commit()
        for backoff, minutes in ((False, 10), (True, 11), (True, 10)):
            with self.subTest(backoff=backoff, minutes=minutes):
                self.set_state(pr=True, pushed=True, dirty=True, main_moves_to=moved,
                               poll_allowances=[dict(Limit=5000, Remaining=50, Reset=4600)] if backoff else [])
                self.g('update-ref', 'refs/remotes/origin/main', self.g('merge-base', 'HEAD', 'main'))
                tick, reads = [0], []
                def sleep(seconds): tick[0] += seconds
                clock = types.SimpleNamespace(monotonic=lambda: tick[0], sleep=sleep,
                                              strftime=time.strftime, time=lambda: 1000 + tick[0])
                with patch.dict(os.environ, self.env, clear=True), patch.object(m, 'time', clock):
                    ci = m.CI(self.wt, self.out, minutes, False)
                    ci.slug, ci.pending = 'example/checks', minutes * 60
                    ci.pushed = ci.local_all_passed = True
                    ci.mark('ci-local-passed', '0')
                    real_checks = ci.checks
                    def checks(*args, **kwargs):
                        reads.append(tick[0])
                        return real_checks(*args, **kwargs)
                    with patch.object(ci, 'checks', checks), patch.object(ci, 'check', lambda: ci.wait(
                            17, self.g('rev-parse', 'HEAD'), ['mac-tests', 'linux-tests'])):
                        self.assertEqual(m.settle(ci), m.PENDING if backoff and minutes == 10 else 75)
                confirmed = not backoff or minutes > 10
                self.assertEqual(ci.dirty_read, confirmed)
                self.assertEqual(tick[0], 600 if backoff else 360)
                self.assertEqual((self.out / 'ci-local-passed').exists(), not confirmed)
                if confirmed:
                    self.assertIn('PR #17 reads DIRTY', (self.out / 'ci-unavailable').read_text())
                if backoff:
                    self.assertEqual(reads, [0, 300, 600] if confirmed else [0, 300],
                                     'conflict confirmation needs fresh checks within backoff and deadline')

    def test_dirty_confirmation_rereads_checks_published_during_backoff(self):
        from unittest.mock import patch
        m = self.ci_module()
        self.out.mkdir()
        moved = self.main_commit()
        for bucket, published, verdict in (('pass', 350, 0), ('fail', 330, 1), ('pending', 350, None)):
            with self.subTest(bucket=bucket):
                # The PR's conflict state and publication of checks vary independently in this race.
                self.set_state(pr=True, pushed=True, merge_state='DIRTY', merge_states=['CLEAN'],
                               main_moves_to=moved, no_checks=True,
                               red=bucket == 'fail', pending_polls=10 ** 6 if bucket == 'pending' else 0,
                               poll_allowances=[dict(Limit=5000, Remaining=50, Reset=4600)])
                self.g('update-ref', 'refs/remotes/origin/main', self.g('merge-base', 'HEAD', 'main'))
                tick, reads, heads = [0], [], []
                def sleep(seconds):
                    tick[0] += seconds
                    if tick[0] >= published:
                        state = json.loads(self.state.read_text())
                        state['no_checks'] = False
                        self.state.write_text(json.dumps(state))
                clock = types.SimpleNamespace(monotonic=lambda: tick[0], sleep=sleep,
                                              strftime=time.strftime, time=lambda: 1000 + tick[0])
                with patch.dict(os.environ, self.env, clear=True), patch.object(m, 'time', clock):
                    ci = m.CI(self.wt, self.out, 11, False)
                    ci.slug = 'example/checks'
                    real_checks, real_head = ci.checks, ci.same_head
                    def checks(*args, **kwargs):
                        reads.append(tick[0])
                        return real_checks(*args, **kwargs)
                    def head(*args, **kwargs):
                        heads.append(tick[0])
                        return real_head(*args, **kwargs)
                    with patch.object(ci, 'checks', checks), patch.object(ci, 'same_head', head):
                        if verdict is None:
                            with self.assertRaises(m.Deadline):
                                ci.wait(17, self.g('rev-parse', 'HEAD'), ['mac-tests', 'linux-tests'])
                        else:
                            self.assertEqual(ci.wait(17, self.g('rev-parse', 'HEAD'),
                                                     ['mac-tests', 'linux-tests']), verdict)
                self.assertEqual(reads, [0, 300, 600])
                self.assertEqual(heads, [0, 300, 600] + ([] if verdict is None else [600]))
                self.assertFalse(ci.dirty_read, 'a required context must prevent DIRTY confirmation')
                self.assertEqual(ci.existing_red, bucket == 'fail')
                self.assertEqual(tick[0], 660 if verdict is None else 600)

    def test_dirty_observation_survives_pr_only_wakeup_with_read_durations(self):
        from unittest.mock import patch
        m = self.ci_module()
        self.out.mkdir()
        moved = self.main_commit()
        cases = [(backoff, bucket, 11) for backoff in (False, True)
                 for bucket in ('absent', 'pass', 'fail', 'pending')]
        cases.append((True, 'absent', 10))
        for backoff, bucket, minutes in cases:
            with self.subTest(backoff=backoff, bucket=bucket, minutes=minutes):
                self.set_state(pr=True, pushed=True, merge_state='CLEAN', main_moves_to=moved, no_checks=True,
                               red=bucket == 'fail', pending_polls=10 ** 6 if bucket == 'pending' else 0,
                               poll_allowances=[dict(Limit=5000, Remaining=50, Reset=4600)] if backoff else [])
                self.g('update-ref', 'refs/remotes/origin/main', self.g('merge-base', 'HEAD', 'main'))
                self.calls.unlink(missing_ok=True)
                tick, reads, heads = [0], [], []
                def sleep(seconds): tick[0] += seconds
                clock = types.SimpleNamespace(monotonic=lambda: tick[0], sleep=sleep,
                                              strftime=time.strftime, time=lambda: 1000 + tick[0])
                with patch.dict(os.environ, self.env, clear=True), patch.object(m, 'time', clock):
                    ci = m.CI(self.wt, self.out, minutes, False)
                    ci.slug = 'example/checks'
                    real_read = ci.polls.read
                    def read(*args, **kwargs):
                        path = args[2]
                        if path.endswith('/pulls/17'):
                            heads.append(tick[0])
                        elif '/check-runs?' in path:
                            reads.append(tick[0])
                        # PR reads take one second; each of the two check endpoints takes one too.
                        # Sleep alone must not determine whether a PR and checks land in one iteration.
                        tick[0] += 1
                        state = json.loads(self.state.read_text())
                        state['merge_state'] = 'DIRTY' if tick[0] >= 100 else 'CLEAN'
                        state['no_checks'] = bucket == 'absent' or tick[0] < 350
                        self.state.write_text(json.dumps(state))
                        return real_read(*args, **kwargs)
                    confirmed = bucket == 'absent' and minutes == 11
                    with patch.object(ci.polls, 'read', read):
                        if confirmed:
                            with self.assertRaises(m.Dirty):
                                ci.wait(17, self.g('rev-parse', 'HEAD'), ['mac-tests', 'linux-tests'])
                        elif bucket in ('absent', 'pending'):
                            with self.assertRaises(m.Deadline):
                                ci.wait(17, self.g('rev-parse', 'HEAD'), ['mac-tests', 'linux-tests'])
                        else:
                            self.assertEqual(ci.wait(17, self.g('rev-parse', 'HEAD'),
                                                     ['mac-tests', 'linux-tests']), int(bucket == 'fail'))
                self.assertEqual(heads[:2], [0, 301])
                self.assertIn(303 if backoff else 311, reads, 'fresh checks follow a PR-only wakeup')
                if confirmed and backoff:
                    self.assertEqual(heads, [0, 301, 602, 607], 'one fresh PR read, only to confirm the conflict')
                tail = minutes * 54   # the window's last stretch polls faster, but never past an allowance pause
                self.assertTrue(all(b - a >= (300 if backoff else 60 if b < tail else 15)
                                    for a, b in zip(reads, reads[1:])), reads)
                self.assertEqual(ci.dirty_read, confirmed)
                self.assertEqual(ci.existing_red, bucket == 'fail')
                fetches = [e for e in self.events() if e[:2] == ['git', 'fetch']]
                self.assertEqual(len(fetches), 2 if confirmed else 1,
                                 'confirmation needs two distinct PR observations and fresh absence reads')
                if bucket in ('pending', 'absent') and not confirmed:
                    self.assertEqual(tick[0], minutes * 60)
                else:
                    self.assertLess(tick[0], minutes * 60)

    def timed_ci(self, m, minutes, answer):
        """A CI whose GitHub reads each take a second of a simulated clock: answer(kind, started) gives a reply's body, or
        raises. kind is pr, checks or status."""
        tick, log = [0], []
        def sleep(seconds): tick[0] += seconds
        clock = types.SimpleNamespace(monotonic=lambda: tick[0], sleep=sleep, strftime=time.strftime,
                                      time=lambda: 1000 + tick[0])
        ci = m.CI(self.wt, self.out, minutes, False)
        ci.slug, ci.on_road, ci.started = 'example/checks', True, 0
        real = ci._run_once
        def once(*args, **kwargs):
            if args[:2] != ('gh', 'api'):
                return real(*args, **kwargs)
            started = tick[0]
            if ci.deadline is not None and started >= ci.deadline:
                raise m.Deadline(m.WAIT_EXPIRED)
            kind = 'pr' if args[2].endswith('/pulls/17') else 'checks' if '/check-runs?' in args[2] else 'status'
            tick[0] += 1
            log.append((kind, started))
            low = getattr(ci, 'low', lambda t: None)(started)   # (remaining, reset) of 5000, on every reply
            head = 'X-RateLimit-Limit: 5000\nX-RateLimit-Remaining: %d\nX-RateLimit-Reset: %d\n' % low if low else ''
            return subprocess.CompletedProcess(args, 0, 'HTTP/2.0 200 OK\n' + head + '\n' +
                                               json.dumps(answer(kind, started)), '')
        ci._run_once = once
        return ci, clock, tick, log

    def test_uncomputed_merge_state_is_read_again_at_the_next_checks_poll(self):
        # GitHub answers UNKNOWN on the first PR read after main moves and computes the state from there: read again
        # only at the routine PR read, a main that moves faster than that hid a conflict for the whole window
        from unittest.mock import patch
        m = self.ci_module()
        self.out.mkdir()
        head, moved = self.g('rev-parse', 'HEAD'), self.main_commit()
        self.set_state(pr=True, pushed=True)
        for every, fetch_refused in ((180, 0), (240, 0), (290, 0), (10 ** 6, 1)):
            with self.subTest(every=every, fetch_refused=fetch_refused):
                self.g('update-ref', 'refs/remotes/origin/main', moved)
                asked, refusals = {}, [fetch_refused]
                def answer(kind, t):
                    if kind != 'pr':
                        return dict(check_runs=[]) if kind == 'checks' else dict(statuses=[])
                    ready = asked.setdefault(t // every, t + 5)
                    state = 'dirty' if fetch_refused else 'unknown' if t < ready else 'dirty' if t >= 100 else 'clean'
                    return dict(state='open', head=dict(sha=head), mergeable_state=state)
                with patch.dict(os.environ, self.env, clear=True):
                    ci, clock, tick, log = self.timed_ci(m, 60, answer)
                    real_git = ci.git
                    def git(*args, **kwargs):
                        if args[0] == 'fetch' and refusals[0]:
                            refusals[0] -= 1
                            raise m.Unavailable('command refused: git fetch (exit 1)')
                        return real_git(*args, **kwargs)
                    with patch.object(m, 'time', clock), patch.object(ci, 'git', git), self.assertRaises(m.Dirty):
                        ci.wait(17, head, ['mac-tests'])
                self.assertLess(tick[0], 200 if fetch_refused else 700)
                for kind in ('pr', 'checks'):
                    at = [t for k, t in log if k == kind]
                    self.assertTrue(all(b - a >= 60 for a, b in zip(at, at[1:])), (kind, at))

    def test_red_in_hand_is_told_after_one_unanswered_pr_read(self):
        # the PR is read before a red too, but once: a refusal waited out held the red to the window's end and lost
        # its rows. An answer the wait already owes (no verdict, with its reason) is not held either.
        from unittest.mock import patch
        m = self.ci_module()
        self.out.mkdir()
        head = self.g('rev-parse', 'HEAD')
        self.set_state(pr=True, pushed=True)
        for refusal in (m.RateLimited('command refused: gh api (exit 1, rate limit)', 3600.0),
                        m.Unavailable('command refused: gh api (exit 1, network)'),
                        m.Timeout('command could not answer: gh api (timed out)')):
            for cause in ('red', 'no answer'):
                with self.subTest(refusal=str(refusal), cause=cause):
                    (self.out / 'summary').unlink(missing_ok=True)
                    def answer(kind, t):
                        if kind == 'pr':
                            if t:
                                raise refusal
                            return dict(state='open', head=dict(sha=head), mergeable_state='clean')
                        if cause == 'no answer':
                            raise m.Unavailable('hosted CI did not start')
                        return dict(statuses=[]) if kind == 'status' else dict(check_runs=[dict(
                            name='mac-tests', status='completed', conclusion='failure', details_url='')])
                    with patch.dict(os.environ, self.env, clear=True):
                        ci, clock, tick, log = self.timed_ci(m, 120, answer)
                        with patch.object(m, 'time', clock):
                            if cause == 'red':
                                self.assertEqual(ci.wait(17, head, ['mac-tests']), 1)
                                said = (self.out / 'summary').read_text()
                                self.assertIn('rc=1 0s CI mac-tests', said)
                                self.assertIn('FAILED 0/1 CI checks passed', said)
                            else:
                                with self.assertRaisesRegex(m.Unavailable, 'hosted CI did not start'):
                                    ci.wait(17, head, ['mac-tests'])
                    self.assertLess(tick[0], 10)
                    self.assertEqual([k for k, _ in log].count('pr'), 2)
                    self.assertFalse(ci.rate_waited, "the road's one rate-limit wait is not spent")

    def test_low_allowance_pause_ends_at_its_reset(self):
        from unittest.mock import patch
        m = self.ci_module()
        self.out.mkdir()
        head = self.g('rev-parse', 'HEAD')
        self.set_state(pr=True, pushed=True)
        def answer(kind, t):
            if kind == 'pr':
                return dict(state='open', head=dict(sha=head), mergeable_state='clean')
            return dict(statuses=[]) if kind == 'status' else dict(check_runs=[dict(
                name='mac-tests', status='completed' if t >= 80 else 'in_progress', conclusion='success', details_url='')])
        for reset, second in ((10, 63), (70, 70), (200, 200)):   # never sooner than a minute, never past the reset
            with self.subTest(reset=reset), patch.dict(os.environ, self.env, clear=True):
                ci, clock, tick, log = self.timed_ci(m, 5, answer)
                ci.low = lambda t: (10, 1000 + reset) if t < reset else (4990, 4600)
                with patch.object(m, 'time', clock):
                    self.assertEqual(ci.wait(17, head, ['mac-tests']), 0)
                self.assertEqual([t for k, t in log if k == 'checks'][:2], [1, second])

    def test_conflict_is_confirmed_on_a_fresh_pr_read(self):
        # the PR read before an allowance pause is minutes old when the checks are read: the head may have moved, or
        # the conflict gone, meanwhile
        from unittest.mock import patch
        m = self.ci_module()
        self.out.mkdir()
        head, moved = self.g('rev-parse', 'HEAD'), self.main_commit()
        self.set_state(pr=True, pushed=True)
        self.g('update-ref', 'refs/remotes/origin/main', moved)
        for change in ('moved', 'clean', 'refused', None):
            with self.subTest(change=change), patch.dict(os.environ, self.env, clear=True):
                def answer(kind, t):
                    if kind != 'pr':
                        return dict(check_runs=[]) if kind == 'checks' else dict(statuses=[])
                    if t >= 620 and change == 'refused':
                        raise m.RateLimited('command refused: gh api (exit 1, rate limit)', 3600.0)
                    return dict(state='open', head=dict(sha='f' * 40 if t >= 620 and change == 'moved' else head),
                                mergeable_state='dirty' if t >= 270 and not (t >= 620 and change == 'clean') else 'clean')
                ci, clock, tick, log = self.timed_ci(m, 15, answer)
                ci.low = lambda t: (50, 4600) if t >= 295 else None
                with patch.object(m, 'time', clock):
                    if change == 'moved':
                        self.assertEqual(ci.wait(17, head, ['mac-tests']), 1)
                    else:
                        with self.assertRaises(m.Deadline if change == 'clean' else m.Dirty):
                            ci.wait(17, head, ['mac-tests'])
                self.assertEqual(ci.head_moved, change == 'moved')
                self.assertEqual(ci.dirty_read, change in ('refused', None))
                self.assertEqual([t for k, t in log if k == 'pr'][:3], [0, 301, 602])
                self.assertEqual(tick[0] < 900, change != 'clean')

    def test_conflict_is_not_confirmed_on_a_pr_read_older_than_a_waited_checks_read(self):
        # the PR is read, then the checks read of the same poll is refused for minutes: what the PR said is old by then
        from unittest.mock import patch
        m = self.ci_module()
        self.out.mkdir()
        head, moved = self.g('rev-parse', 'HEAD'), self.main_commit()
        self.set_state(pr=True, pushed=True)
        self.g('update-ref', 'refs/remotes/origin/main', moved)
        for change in ('moved', 'clean', None):
            with self.subTest(change=change), patch.dict(os.environ, self.env, clear=True):
                def answer(kind, t):
                    if kind != 'pr':
                        if 61 <= t < 400:
                            raise m.Unavailable('command refused: gh api (exit 1, server error, HTTP 502)')
                        return dict(check_runs=[]) if kind == 'checks' else dict(statuses=[])
                    return dict(state='open', head=dict(sha='f' * 40 if t >= 90 and change == 'moved' else head),
                                mergeable_state='clean' if t >= 90 and change == 'clean' else 'dirty')
                ci, clock, tick, log = self.timed_ci(m, 15, answer)
                with patch.object(m, 'time', clock):
                    if change == 'moved':
                        self.assertEqual(ci.wait(17, head, ['mac-tests']), 1)
                    else:
                        with self.assertRaises(m.Deadline if change == 'clean' else m.Dirty):
                            ci.wait(17, head, ['mac-tests'])
                self.assertEqual(ci.head_moved, change == 'moved')
                self.assertEqual(ci.dirty_read, change is None)
                self.assertTrue([t for k, t in log if k == 'pr' and 400 <= t < 500], 'the PR is read again after the wait')

    def test_a_signal_in_the_pr_read_after_a_red_keeps_the_reds_rows(self):
        from unittest.mock import patch
        m = self.ci_module()
        self.out.mkdir()
        head = self.g('rev-parse', 'HEAD')
        self.set_state(pr=True, pushed=True)
        class Killed(BaseException):
            pass
        for then in ('killed', 'moved'):
            with self.subTest(then=then), patch.dict(os.environ, self.env, clear=True):
                (self.out / 'summary').unlink(missing_ok=True)
                def answer(kind, t):
                    if kind == 'pr':
                        if t and then == 'killed':
                            ci.say_reds()   # what stop() says on the signal
                            raise Killed
                        return dict(state='open', head=dict(sha='f' * 40 if t else head), mergeable_state='clean')
                    return dict(statuses=[]) if kind == 'status' else dict(check_runs=[dict(
                        name='mac-tests', status='completed', conclusion='failure', details_url='')])
                ci, clock, tick, log = self.timed_ci(m, 60, answer)
                with patch.object(m, 'time', clock):
                    if then == 'killed':
                        with self.assertRaises(Killed):
                            ci.wait(17, head, ['mac-tests'])
                    else:
                        self.assertEqual(ci.wait(17, head, ['mac-tests']), 1)
                said = (self.out / 'summary').read_text()
                self.assertEqual('rc=1 0s CI mac-tests' in said, then == 'killed', said)
                self.assertEqual(ci.reds, [], "another head's red is not kept")

    def test_red_told_with_the_head_unread_is_corrected_by_the_next_answer(self):
        from unittest.mock import patch
        m = self.ci_module()
        self.out.mkdir()
        head = self.g('rev-parse', 'HEAD')
        self.set_state(pr=True, pushed=True)
        for new_head in (True, False):
            with self.subTest(new_head=new_head), patch.dict(os.environ, self.env, clear=True):
                (self.out / 'summary').unlink(missing_ok=True)
                asked = []
                def answer(kind, t):
                    if kind == 'pr':
                        asked.append(t)
                        if len(asked) == 2:
                            raise m.Unavailable('command refused: gh api (exit 1, network)')
                        return dict(state='open', head=dict(sha='f' * 40 if new_head and len(asked) > 2 else head),
                                    mergeable_state='clean')
                    return dict(statuses=[]) if kind == 'status' else dict(check_runs=[dict(
                        name='mac-tests', status='completed', conclusion='failure', details_url='')])
                ci, clock, tick, log = self.timed_ci(m, 60, answer)
                with patch.object(m, 'time', clock), patch.object(ci, 'unask_ci', lambda *a: None):
                    self.assertEqual(ci.complete(17, head, ['mac-tests'], []), 1)
                self.assertEqual(ci.head_moved, new_head)
                last = (self.out / 'summary').read_text().splitlines()[-1]
                self.assertTrue(last.startswith('FAILED CI head moved' if new_head else 'FAILED 0/1 CI checks'), last)

    def test_a_refusal_waited_out_to_the_windows_end_is_the_windows_end(self):
        # vendor-ci-wait's landing review: a rate limit still refused when the window ends is the window's end, a
        # Deadline to every reader (a cancelled run's red is then no verdict, never FAILED), in the refusal's words
        m = self.ci_module()
        from unittest.mock import patch
        tick = [0]
        def sleep(seconds): tick[0] += seconds
        clock = types.SimpleNamespace(monotonic=lambda: tick[0], sleep=sleep, strftime=time.strftime)
        refusal = 'command refused: gh api (exit 1, rate limit)'
        def refused():
            raise m.Unavailable(refusal)
        for deadline in (None, 90):   # the setup reads' window from check's start, and wait()'s deadline
            with self.subTest(deadline=deadline), patch.dict(os.environ, dict(self.env, CHECK_CI_BUILDER='1'),
                                                             clear=True), patch.object(m, 'time', clock):
                tick[0] = 0
                ci = m.CI(self.wt, self.out, 1, False)
                ci.on_road, ci.deadline = True, deadline
                with self.assertRaises(m.WaitedOut) as cm:
                    ci.patient(refused)
                self.assertIsInstance(cm.exception, m.Deadline)
                self.assertTrue(m._transient_wait(cm.exception))
                self.assertEqual(str(cm.exception), refusal)
                self.assertEqual(ci.refused, 0)   # a refusal waited out is never counted against REFUSED_TRIES
        # an auth refusal is no window's end: REFUSED_TRIES, then the refusal itself
        def auth():
            raise m.Unavailable('command refused: gh api (exit 1, auth)')
        with patch.dict(os.environ, dict(self.env, CHECK_CI_BUILDER='1'), clear=True), patch.object(m, 'time', clock):
            tick[0] = 0
            ci = m.CI(self.wt, self.out, 1, False)
            ci.on_road = True
            with self.assertRaises(m.Unavailable) as cm:
                ci.patient(auth)
            self.assertNotIsInstance(cm.exception, m.Deadline)

    def test_a_timed_out_label_write_in_the_retake_names_the_label(self):
        # vendor-ci-wait's landing review: the retake names the step that failed by where it failed, so a label write
        # that timed out says the label, never the inputs, and no push runs
        from unittest.mock import patch
        self.advance_main()
        old = self.g('rev-parse', 'HEAD')
        self.set_state(pr=True, ready=True, labels=[dict(name='hold')], dirty=True)
        m = self.ci_module()
        def timed_out(ci_self, pr, head=None, **kw):
            raise m.Timeout('command could not answer: gh pr edit (timed out)')
        buf = []
        with patch.object(m.CI, 'ask_ci', timed_out), \
                patch('builtins.print', lambda *a, **k: buf.append(' '.join(str(x) for x in a))):
            self.run_main(m, minutes='1')
        out = '\n'.join(buf)
        self.assertIn('a label on the PR did not land (no push was tried); the rebase is undone', out)
        self.assertNotIn("the contract's inputs did not read", out)
        self.assertFalse(any(e[:2] == ['git', 'push'] for e in self.events()), self.events())
        self.assertEqual(self.g('rev-parse', 'HEAD'), old)

    def test_a_kill_of_checks_group_stops_its_local_inputs(self):
        # each local input runs in a group of its own (so the bound stops what it started); a kill of check's group,
        # run-vendor's stop at its cap, still reaches them through the helper's handler
        self.overlay_lint()
        pidf = self.root / 'lint.pid'
        (self.wt / 'modules/regatta/tests/overlay_refs.py').write_text(
            "import os, time\nfrom pathlib import Path\nPath(%r).write_text(str(os.getpid()))\ntime.sleep(120)\n" % str(pidf))
        self.g('add', '.'); self.g('commit', '-qm', 'a slow lint')
        self.set_state(pr=True, slow=True)
        c = subprocess.Popen(['bash', str(B / 'check'), str(self.wt), '--out', str(self.out), '--builder'], env=self.env,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        self.addCleanup(self.kill_group, c)
        deadline = time.monotonic() + 60
        while not pidf.exists() and time.monotonic() < deadline:
            time.sleep(0.1)
        self.assertTrue(pidf.exists(), 'the lint never started')
        os.killpg(c.pid, 15); c.wait(timeout=30)
        lint = int(pidf.read_text())
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            try:
                os.kill(lint, 0)
            except ProcessLookupError:
                break
            time.sleep(0.1)
        else:
            os.kill(lint, 9)
            self.fail('the lint outlived a kill of check\'s group')

    @staticmethod
    def kill_group(c):
        try:
            os.killpg(c.pid, 9)
        except (ProcessLookupError, PermissionError):
            pass
        c.wait()

    def test_a_hangup_never_ends_a_nohup_check(self):
        # check is started under nohup (its header): the helper keeps the SIGHUP it inherits ignored, as bash does,
        # so a hangup never ends it while CI is still running (round 2's review)
        self.overlay_lint()
        self.set_state(pr=True, slow=True)
        log = self.root / 'nohup.out'
        with log.open('w') as f:
            c = subprocess.Popen(['nohup', 'bash', str(B / 'check'), str(self.wt), '--out', str(self.out)], env=self.env,
                                 stdout=f, stderr=f, start_new_session=True)
        self.addCleanup(self.kill_group, c)
        deadline = time.monotonic() + 60
        while not (self.root / 'lint').exists() and time.monotonic() < deadline:
            time.sleep(0.1)
        self.assertTrue((self.root / 'lint').exists(), 'the lint never ran')
        os.killpg(c.pid, 1)
        time.sleep(3)
        self.assertIsNone(c.poll(), log.read_text())
        self.assertNotIn('no CI road', log.read_text())
        self.assertFalse((self.root / 'local').exists())

    def test_a_check_waiting_on_ci_ends_with_its_owner(self):
        # checks-ci-only (2026-12-22): the CI road's helper and the input beside it stop once whoever started check is gone
        real = shutil.which('ps', path=os.defpath + ':/bin:/usr/bin')
        if not real or subprocess.run([real, '-o', 'lstart=', '-p', str(os.getpid())], capture_output=True).returncode:
            self.skipTest('no ps to read a process by')
        (self.bin / 'ps').unlink()
        self.overlay_lint()
        self.set_state(pr=True, slow=True)
        self.env['CHECK_OWNER_POLL'] = '0.2'
        pidf = self.root / 'check.pid'
        o = subprocess.Popen([sys.executable, '-c', 'import signal, subprocess, sys, time\n'
                              'signal.signal(signal.SIGHUP, signal.SIG_DFL)\n'   # check watches no owner of a nohup run
                              'c = subprocess.Popen(sys.argv[2:], start_new_session=True)\n'
                              'open(sys.argv[1], "w").write(str(c.pid))\ntime.sleep(300)\n',
                              str(pidf), 'bash', str(B / 'check'), str(self.wt), '--out', str(self.out)],
                             env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(o.wait); self.addCleanup(o.kill)
        deadline = time.monotonic() + 60
        while not (self.root / 'lint').exists() and time.monotonic() < deadline:
            time.sleep(0.1)
        self.assertTrue((self.root / 'lint').exists(), 'the road never started')
        check = int(pidf.read_text())
        self.addCleanup(lambda: subprocess.run(['kill', '-KILL', '--', '-%d' % check], capture_output=True))
        time.sleep(1)
        os.kill(check, 0)   # its owner lives: it waits on
        o.kill(); o.wait()
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            try:
                os.kill(check, 0)
            except ProcessLookupError:
                break
            time.sleep(0.2)
        else:
            self.fail('check outlived its owner')
        self.assertEqual((self.out / 'summary').read_text().splitlines()[-1],
                         "INTERRUPTED 0/0 by its owner's end (pid %d)" % o.pid)
        self.assertFalse((self.root / 'local').exists())

    def overlay_lint(self):
        lint = self.wt / 'modules/regatta/tests/overlay_refs.py'
        lint.parent.mkdir(parents=True, exist_ok=True)
        lint.write_text("import os, sys, time\nfrom pathlib import Path\nassert sys.argv[1:] == ['.'], sys.argv\n"
                        "time.sleep(float(os.environ.get('LINT_SLEEP', '0')))\nPath(os.environ['LINT_MARK']).write_text('ran')\n")
        (self.wt / 'AGENTS.md').write_text('- check: `bash local.sh && python3 modules/regatta/tests/overlay_refs.py . && '
                                           'claude plugin validate --strict .`\n')
        (self.wt / '.github/ci/share.sh').write_text(
            '[ "$1" = line ] && echo "{ [ ! -f x ] || bash local.sh; } && claude plugin validate --strict ."\n')
        self.env['LINT_MARK'] = str(self.root / 'lint')
        self.g('add', '.'); self.g('commit', '-qm', 'lint on the line')

    def test_builder_local_input_has_its_own_time_and_a_bound(self):
        # the lint's time was stamped once CI's wait ended (read as 25 to 90 min on a node); under --builder it is its
        # own, and one past CHECK_CI_LOCAL_BOUND is stopped and PENDING, never a red nor an hours-long wait
        self.overlay_lint()
        self.set_state(pr=True, pending_once=True)   # CI pending at the first read: one 15 s poll before green
        p = self.run_check('--builder')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        # main stamped it after the one 15 s poll: anything under it is the lint's own time, however loaded the host
        self.assertRegex((self.out / 'summary').read_text(), r'rc=0 [0-9]s python3 modules/regatta/tests/overlay_refs\.py \.\n')
        self.env.update(CHECK_CI_LOCAL_BOUND='1', LINT_SLEEP='600')
        self.set_state(pr=True)
        t0 = time.monotonic()
        p = self.run_check('--builder')
        self.assertEqual(p.returncode, 75, p.stdout + p.stderr)
        self.assertLess(time.monotonic() - t0, 300, p.stdout)
        self.assertIn('rc=-15 ', (self.out / 'summary').read_text())
        last = (self.out / 'summary').read_text().splitlines()[-1]
        self.assertTrue(last.startswith('PENDING CI — a local input did not end within 1s: '
                                        'python3 modules/regatta/tests/overlay_refs.py .'), last)

    def test_builder_local_bound_runs_while_ci_waits(self):
        from unittest.mock import patch
        self.env['CHECK_CI_BUILDER'] = '1'
        m = self.ci_module()
        self.out.mkdir()
        command = 'python3 stalled.py'
        (self.wt / 'stalled.py').write_text('import time\ntime.sleep(60)\n')
        for no_thread in (False, True):
            with self.subTest(no_thread=no_thread), patch.dict(os.environ, self.env, clear=True), \
                 patch.object(m, 'LOCAL_BOUND', 0.2):
                ci = m.CI(self.wt, self.out, 1, False)
                stopped = []
                def wait(*args, **kwargs):
                    # CI has no verdict yet: the local input must already stop on its own bound.
                    deadline = time.monotonic() + 2
                    while ci.jobs[0].poll() is None and time.monotonic() < deadline:
                        time.sleep(0.02)
                    stopped.append(ci.jobs[0].poll() is not None)
                    return 0
                ci.wait = wait
                worker = patch.object(m.threading.Thread, 'start', side_effect=RuntimeError) if no_thread else nullcontext()
                with worker:
                    with self.assertRaisesRegex(m.Unavailable, 'a local input did not end'):
                        ci.complete(17, 'head', ['check'], [command])
                self.assertEqual(stopped, [True], 'the local input waited for CI before enforcing its bound')

    def test_a_local_command_meets_the_gh_gate_again(self):
        """The core's import takes the gate and its no-token from this helper; a branch's own command gets them back."""
        from unittest.mock import patch
        m = self.ci_module()
        self.out.mkdir()
        (self.wt / 'env.py').write_text(
            'import os\nopen("seen", "w").write(os.environ["PATH"].split(":")[0] + " " + os.environ.get("GH_TOKEN", "none"))\n')
        for took, want in (({'PATH': ['/w/gate'], 'GH_TOKEN': 'gh-gate'}, '/w/gate gh-gate'), ({}, '/usr/bin none')):
            with self.subTest(took=took), patch.dict(os.environ, {**self.env, 'PATH': '/usr/bin:' + self.env['PATH']}, clear=True):
                os.environ.pop('GH_TOKEN', None)
                ci = m.CI(self.wt, self.out, 1, False)
                ci.wait, ci.same_head = (lambda *args, **kwargs: 0), (lambda *args: False)
                with patch.object(ci._core(), '_GH_GATE_TOOK', took):
                    ci.complete(17, 'head', ['check'], ['python3 env.py'])
                self.assertEqual((self.wt / 'seen').read_text(), want)
        with self.subTest('a core from before gated_env()'), patch.dict(os.environ, {**self.env, 'GH_TOKEN': 'x'}):
            (self.wt / 'seen').unlink()
            ci = m.CI(self.wt, self.out, 1, False)
            ci.wait, ci.same_head = (lambda *args, **kwargs: 0), (lambda *args: False)
            core = ci._core()
            with patch.object(core, 'gated_env'):
                del core.gated_env
                ci.complete(17, 'head', ['check'], ['python3 env.py'])
            self.assertTrue((self.wt / 'seen').read_text().endswith(' x'))

    def test_builder_local_bound_kills_children_after_the_parent_exits(self):
        from unittest.mock import patch
        self.env['CHECK_CI_BUILDER'] = '1'
        m = self.ci_module()
        ready, escaped = self.root / 'child.ready', self.root / 'child.escaped'
        child = self.root / 'child.py'
        child.write_text('import signal, time\nfrom pathlib import Path\n'
                         'signal.signal(signal.SIGTERM, signal.SIG_IGN)\n'
                         'Path(%r).touch()\ntime.sleep(2)\nPath(%r).touch()\n' % (str(ready), str(escaped)))
        p = subprocess.Popen([sys.executable, '-c',
                              'import subprocess, sys; subprocess.run([sys.executable, sys.argv[1]])', str(child)],
                             start_new_session=True)
        self.addCleanup(self.kill_group, p)
        deadline = time.monotonic() + 30
        while not ready.exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertTrue(ready.exists(), 'the child never installed its TERM handler')
        with patch.dict(os.environ, self.env, clear=True), patch.object(m, 'LOCAL_BOUND', 0.2):
            ci = m.CI(self.wt, self.out, 1, False)
            unbounded = []
            self.assertNotEqual(ci.join_local(p, time.monotonic(), 'lint', unbounded), 0)
        self.assertEqual(unbounded, ['lint'])
        time.sleep(2.5)
        self.assertFalse(escaped.exists(), 'a TERM-ignoring child outlived its timed-out parent')

    def main_probe(self, builder, check_body):
        """check_ci.main() in a process of its own, CI.check replaced by check_body (the signal cases die by signal)."""
        script = self.root / ('probe-%d.py' % len(list(self.root.glob('probe-*.py'))))
        script.write_text(
            'import importlib.util, os, signal, sys, threading, time\n'
            'spec = importlib.util.spec_from_file_location("check_ci", sys.argv[1])\n'
            'm = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)\n'
            'def check(self):\n' + ''.join('    %s\n' % line for line in check_body) +
            'm.CI.check = check\n'
            'sys.argv = ["check_ci.py", sys.argv[2], sys.argv[3], "1", "0"]\n'
            'print("rc", m.main(), flush=True)\n')
        self.out.mkdir(exist_ok=True)
        env = {k: v for k, v in self.env.items() if k != 'CHECK_CI_BUILDER'}
        if builder:
            env['CHECK_CI_BUILDER'] = '1'
        return subprocess.Popen([sys.executable, '-B', str(script), str(B / 'check_ci.py'), str(self.wt), str(self.out)],
                                env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                start_new_session=True)

    def test_signal_with_no_thread_ends_the_helper(self):
        # build review: with no watcher thread the main thread's own p.wait() holds Popen's lock, and the signal
        # handler's untimed wait blocked on it for good; the helper now dies of the signal, its input stopped
        ready = self.root / 'input.ready'
        (self.wt / 'stall.py').write_text('import sys, time\nopen(sys.argv[1], "w").close()\ntime.sleep(60)\n')
        for builder in (False, True):
            with self.subTest(builder=builder):
                ready.unlink(missing_ok=True)
                p = self.main_probe(builder, [
                    'self.on_road = True',
                    'self.wait = lambda *a, **k: 0',
                    'threading.Thread.start = lambda t: (_ for _ in ()).throw(RuntimeError("no threads"))',
                    'return self.complete(17, "h", ["c"], ["python3 stall.py %s"])' % ready])
                self.addCleanup(self.kill_group, p)
                deadline = time.monotonic() + 30
                while not ready.exists() and time.monotonic() < deadline:
                    time.sleep(0.05)
                self.assertTrue(ready.exists(), 'the input never started')
                os.kill(p.pid, signal.SIGTERM)
                try:
                    out, _ = p.communicate(timeout=30)
                except subprocess.TimeoutExpired:
                    self.fail('the helper outlived a TERM with no watcher thread')
                self.assertEqual(p.returncode, -signal.SIGTERM, out)

    def test_builder_local_red_then_no_ci_verdict_is_failed(self):
        # build review: a local input already red on this tree stays a red the build can fix, never PENDING
        p = self.main_probe(True, [
            'self.on_road = True',
            'def wait(*a, **k): raise m.Unavailable("no CI verdict within --ci-wait")',
            'self.wait = wait',
            'return self.complete(17, "h", ["c"], [\'python3 -c "import sys; sys.exit(1)"\'])'])
        self.addCleanup(self.kill_group, p)
        out, _ = p.communicate(timeout=60)
        self.assertIn('rc 1', out)
        last = (self.out / 'summary').read_text().splitlines()[-1]
        self.assertTrue(last.startswith('FAILED a local input failed (python3 -c'), last)
        self.assertIn('then CI could not answer (no CI verdict within --ci-wait)', last)

    def test_a_second_signal_mid_cleanup_still_kills_the_group(self):
        # build review: run-vendor's group TERM, then check's trap's own, reached the helper mid-cleanup; the handler,
        # run again, found the leader reaped, skipped its group and died before the SIGKILL, so a TERM-ignoring child
        # lived on. The stand-in for stop_local sends the second TERM once the leader is reaped, every time.
        ready, escaped = self.root / 'child.ready', self.root / 'child.escaped'
        (self.wt / 'child.py').write_text(
            'import signal, sys, time\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)\n'
            'open(sys.argv[1], "w").close()\ntime.sleep(3)\nopen(sys.argv[2], "w").close()\n')
        (self.wt / 'parent.py').write_text(
            'import subprocess, sys, time\nsubprocess.Popen([sys.executable, "child.py"] + sys.argv[1:])\ntime.sleep(60)\n')
        p = self.main_probe(True, [
            'self.on_road = True',
            'def wait(*a, **k):',
            '    time.sleep(60)',
            'self.wait = wait',
            'orig = m.CI.stop_local',
            'def stop_local(job, calls=[]):',
            '    calls.append(job)',
            '    if len(calls) == 1:',
            '        os.killpg(job.pid, signal.SIGTERM); job.wait()',
            '        os.kill(os.getpid(), signal.SIGTERM); time.sleep(0.5)',
            '    return orig(job)',
            'm.CI.stop_local = staticmethod(stop_local)',
            'return self.complete(17, "h", ["c"], ["python3 parent.py %s %s"])' % (ready, escaped)])
        self.addCleanup(self.kill_group, p)
        deadline = time.monotonic() + 30
        while not ready.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertTrue(ready.exists(), 'the child never started')
        os.kill(p.pid, signal.SIGTERM)
        out, _ = p.communicate(timeout=60)
        self.assertEqual(p.returncode, -signal.SIGTERM, out)
        time.sleep(3.5)
        self.assertFalse(escaped.exists(), 'a TERM-ignoring child outlived a second signal mid-cleanup')

    def test_builder_input_killed_from_outside_is_no_red(self):
        # build review: a code below 0 is a kill from outside (the low-memory killer), no verdict on the tree: with CI
        # silent it is PENDING, never a FAILED that spends a fix turn
        p = self.main_probe(True, [
            'self.on_road = True',
            'def wait(*a, **k): raise m.Unavailable("no CI verdict within --ci-wait")',
            'self.wait = wait',
            'return self.complete(17, "h", ["c"], ["bash -c \'kill -9 $$\'"])'])
        self.addCleanup(self.kill_group, p)
        out, _ = p.communicate(timeout=60)
        self.assertIn('rc 76', out)
        last = (self.out / 'summary').read_text().splitlines()[-1]
        self.assertTrue(last.startswith('PENDING CI — no CI verdict within --ci-wait'), last)

    def test_builder_unbounded_beside_a_red_input_is_that_red(self):
        # build review: CI answered green, one input ran past its bound and another failed: FAILED names the red and
        # the unbounded input, never "CI could not answer"
        p = self.main_probe(True, [
            'self.on_road = True',
            'def wait(*a, **k):',
            '    self.ci_passed = 1; return 0',
            'self.wait = wait',
            'm.LOCAL_BOUND = 1.0',
            'return self.complete(17, "h", ["c"], ["sleep 30", "false"])'])
        self.addCleanup(self.kill_group, p)
        out, _ = p.communicate(timeout=60)
        self.assertIn('rc 1', out)
        last = (self.out / 'summary').read_text().splitlines()[-1]
        self.assertEqual(last, 'FAILED a local input failed (false); a local input did not end within 1s: sleep 30')

    def test_overlay_refs_beside_ci(self):
        # The core's overlay_refs lint reads the caller's overlay marker, which no CI job has, so it runs
        # here beside CI from the explicit list, as the publish gate does (coding-deps-test, 2026-11-11).
        self.publish_gate()
        lint = self.wt / 'modules/regatta/tests/overlay_refs.py'
        lint.parent.mkdir(parents=True, exist_ok=True)
        lint.write_text("import os, sys\nfrom pathlib import Path\nassert sys.argv[1:] == ['.'], sys.argv\n"
                        "Path(os.environ['LINT_MARK']).write_text('ran')\n")
        (self.wt / 'AGENTS.md').write_text('- check: `bash local.sh && python3 modules/regatta/tests/overlay_refs.py . && '
                                           'python3 modules/helloworld/bin/helloworld check . --ref HEAD`\n')
        self.env['LINT_MARK'] = str(self.root / 'lint')
        self.g('add', '.'); self.g('commit', '-qm', 'lint on the line')
        self.set_state(pr=True)
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertTrue((self.root / 'lint').exists(), p.stdout)
        self.assertTrue((self.root / 'gate').exists(), p.stdout)
        self.assertIn('overlay_refs.py .', (self.out / 'summary').read_text())

    def test_private_names_beside_ci(self):
        # lighthouse's scan reads the overlay's private-name list, which no CI job has: on the explicit list, so it
        # runs here beside CI, and a hit fails the check (coding-scope S4).
        self.publish_gate()
        scan = self.wt / 'modules/lighthouse/libexec/private_names.py'
        scan.parent.mkdir(parents=True, exist_ok=True)
        scan.write_text("import sys\nassert sys.argv[1:] == ['.'], sys.argv\nsys.exit('FAIL private names: a.md:1')\n")
        (self.wt / 'AGENTS.md').write_text('- check: `bash local.sh && python3 modules/lighthouse/libexec/private_names.py . && '
                                           'python3 modules/helloworld/bin/helloworld check . --ref HEAD`\n')
        self.g('add', '.'); self.g('commit', '-qm', 'the scan on the line')
        self.set_state(pr=True)
        p = self.run_check()
        self.assertNotEqual(p.returncode, 0, p.stdout + p.stderr)
        summary = (self.out / 'summary').read_text()
        self.assertRegex(summary, r'rc=1 [0-9]+s python3 modules/lighthouse/libexec/private_names\.py \.\n')
        self.assertTrue(summary.splitlines()[-1].startswith('FAILED '), summary)

    def test_private_words_beside_ci(self):
        # 220labs.dev's private-word scan reads helloworld's word list, outside every repo, so no CI job can
        # run it; it runs here beside CI from the explicit list (private-word-scan, 2026-11-27).
        self.publish_gate()
        scan = self.wt / 'scripts/private_words.py'
        scan.parent.mkdir(parents=True, exist_ok=True)
        scan.write_text("import os, sys\nfrom pathlib import Path\nassert sys.argv[1:] == [], sys.argv\n"
                        "Path(os.environ['SCAN_MARK']).write_text('ran')\n")
        (self.wt / 'AGENTS.md').write_text('- check: `bash local.sh && python3 scripts/private_words.py && '
                                           'python3 modules/helloworld/bin/helloworld check . --ref HEAD`\n')
        self.env['SCAN_MARK'] = str(self.root / 'scan')
        self.g('add', '.'); self.g('commit', '-qm', 'scan on the line')
        self.set_state(pr=True)
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertTrue((self.root / 'scan').exists(), p.stdout)
        self.assertIn('rc=0', (self.out / 'summary').read_text())
        self.assertNotIn('UNRUN', p.stdout)

    def test_main_only_local_command_absent_here(self):
        # main's line names overlay_refs, a branch forked before it has no such file: ABSENT, as check's
        # local road says, never python3's exit 2 counted as a failed gate (coding-deps-test's third review).
        self.publish_gate()
        (self.wt / 'AGENTS.md').write_text('- check: `bash local.sh && python3 modules/regatta/tests/overlay_refs.py . && '
                                           'python3 modules/helloworld/bin/helloworld check . --ref HEAD`\n')
        self.g('add', '.'); self.g('commit', '-qm', 'main names the lint')
        self.g('update-ref', 'refs/remotes/origin/main', 'HEAD')
        (self.wt / 'AGENTS.md').write_text('- check: `bash local.sh && python3 modules/helloworld/bin/helloworld check . --ref HEAD`\n')
        self.g('add', '.'); self.g('commit', '-qm', 'a branch from before it')
        self.env['CLAUDE_UNATTENDED'] = 'dispatch'
        self.set_state(pr=True, pre_green=True)
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        summary = (self.out / 'summary').read_text()
        self.assertIn("ABSENT python3 modules/regatta/tests/overlay_refs.py . — main's line names it, this branch has no "
                      "modules/regatta/tests/overlay_refs.py", summary)
        self.assertEqual(summary.count('ABSENT'), 1, summary)
        self.assertTrue((self.root / 'gate').exists())
        self.assertTrue(p.stdout.endswith('DONE 3/3\n'), p.stdout)

    def test_no_merge_for_curated_tip(self):
        # landing-conflicts S1 (R6): --ci-no-merge starts on a moved main unless GitHub reads the PR DIRTY,
        # pushing the local tip as it stands with no merge of main, no new commit and no rehead()
        from unittest.mock import patch
        before = self.g('rev-parse', 'HEAD')
        self.advance_main()
        p = self.run_check('--ci', '--ci-no-merge')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn('DONE 2/2', p.stdout)
        self.assertEqual(self.g('rev-parse', 'HEAD'), before)
        self.assertEqual(self.g('rev-list', '--merges', 'origin/main..HEAD'), '')
        state = json.loads(self.state.read_text())
        self.assertEqual(state['pushed_head'], before)
        ev = self.events()
        self.assertFalse(any(e[:2] == ['git', 'merge'] for e in ev))
        push = next(i for i, e in enumerate(ev) if e == ['git', 'push', 'origin', before + ':refs/heads/claude/test/check-ci'])
        views = [i for i, e in enumerate(ev) if e[:3] == ['gh', 'api', 'repos/example/checks/pulls/17']]
        self.assertEqual(len([i for i in views if i < push]), 1, ev)
        # rehead() is not called when needs_merge is cleared under merge_main == "never"
        self.tearDown(); self.doCleanups(); self.setUp()
        before = self.g('rev-parse', 'HEAD')
        self.advance_main()
        m = self.ci_module()
        with patch.object(m.CI, 'rehead', side_effect=AssertionError('rehead must not run under --ci-no-merge')):
            rc, _ = self.run_main(m, merge='never')
        self.assertEqual(rc, 0, (self.out / 'summary').read_text())
        self.assertEqual(self.g('rev-parse', 'HEAD'), before)

    def test_cached_verdict_does_not_hide_a_conflict_on_a_builder_resume(self):
        self.builder_contract()
        self.advance_main()
        for red in (False, True):
            with self.subTest(red=red):
                self.set_state(pr=True, ready=True, pre_green=True, red=red, dirty=True)
                p = self.run_check('--builder', '--ci-no-merge')
                self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
                last = (self.out / 'summary').read_text().splitlines()[-1]
                self.assertTrue(last.startswith('FAILED main moved; PR #17 reads DIRTY'), last)
                self.assertFalse(any(e[:2] in (['git', 'push'], ['git', 'merge']) for e in self.events()))

    def test_no_merge_moved_dirty_fails_main_moved(self):
        # landing-conflicts S1 (R6): a moved head whose PR holds that head and reads DIRTY fails at once with
        # `FAILED main moved;` (the prefix run-vendor prepares again on), with no push or merge
        before = self.g('rev-parse', 'HEAD')
        self.advance_main()
        self.set_state(pr=True, dirty=True)
        p = self.run_check('--ci', '--ci-no-merge')
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.dirty_line(p.stdout)
        last = (self.out / 'summary').read_text().splitlines()[-1]
        self.assertTrue(last.startswith('FAILED main moved; PR #17 reads DIRTY'), last)
        self.assertIn('use /finish to rebase before CI', last)
        self.assertEqual(self.g('rev-parse', 'HEAD'), before)
        self.assertFalse((self.root / 'local').exists())
        self.assertFalse(any(e[:2] in (['git', 'push'], ['git', 'merge']) or e[:3] == ['gh', 'pr', 'edit']
                             for e in self.events()))

    def test_no_merge_moved_unknown_retries_like_ready_road(self):
        # GitHub computes mergeable_state lazily after main moves: UNKNOWN retries twice; DIRTY fails with the prefix,
        # persistent UNKNOWN starts the check without merging main
        self.env['CHECK_CI_MERGE_STATE_RETRY'] = '0'
        before = self.g('rev-parse', 'HEAD')
        self.advance_main()
        self.set_state(pr=True, dirty=True, merge_states=['UNKNOWN', 'UNKNOWN'])
        p = self.run_check('--ci', '--ci-no-merge')
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        last = (self.out / 'summary').read_text().splitlines()[-1]
        self.assertTrue(last.startswith('FAILED main moved; PR #17 reads DIRTY'), last)
        self.assertEqual(json.loads(self.state.read_text())['merge_views'], 3)
        self.assertFalse(any(e[:2] in (['git', 'push'], ['git', 'merge']) for e in self.events()))
        self.tearDown(); self.doCleanups(); self.setUp()
        self.env['CHECK_CI_MERGE_STATE_RETRY'] = '0'
        before = self.g('rev-parse', 'HEAD')
        self.advance_main()
        self.set_state(pr=True, merge_states=['UNKNOWN'] * 5)
        p = self.run_check('--ci', '--ci-no-merge')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn('DONE 2/2', p.stdout)
        self.assertEqual(self.g('rev-parse', 'HEAD'), before)
        self.assertEqual(json.loads(self.state.read_text())['pushed_head'], before)
        ev = self.events()
        self.assertFalse(any(e[:2] == ['git', 'merge'] for e in ev))
        push = next(i for i, e in enumerate(ev) if e[:2] == ['git', 'push'])
        views = [i for i, e in enumerate(ev) if e[:3] == ['gh', 'api', 'repos/example/checks/pulls/17']]
        self.assertEqual(len([i for i in views if i < push]), 3, ev)

    def test_no_merge_moved_no_pr_or_other_head_pushes_and_starts(self):
        # With no PR, or another head on it, --ci-no-merge skips the start merge-state read, pushes HEAD as it stands,
        # and lets the wait's DIRTY probe answer if the pushed head conflicts
        before = self.g('rev-parse', 'HEAD')
        self.advance_main()
        self.set_state(pr=False)
        p = self.run_check('--ci', '--ci-no-merge')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn('DONE 2/2', p.stdout)
        self.assertEqual(self.g('rev-parse', 'HEAD'), before)
        self.assertEqual(json.loads(self.state.read_text())['pushed_head'], before)
        ev = self.events()
        self.assertFalse(any(e[:2] == ['git', 'merge'] for e in ev))
        push = next(i for i, e in enumerate(ev) if e[:2] == ['git', 'push'])
        self.assertFalse(any(i < push and e[:3] == ['gh', 'api', 'repos/example/checks/pulls/17']
                             for i, e in enumerate(ev)), ev)
        # Another head on the PR: its stale DIRTY does not block pushing the new local head
        self.tearDown(); self.doCleanups(); self.setUp()
        old = self.g('rev-parse', 'origin/main')
        before = self.g('rev-parse', 'HEAD')
        self.advance_main()
        self.set_state(pr=True, pr_head=old, merge_states=['DIRTY'])
        p = self.run_check('--ci', '--ci-no-merge')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn('DONE 2/2', p.stdout)
        self.assertEqual(self.g('rev-parse', 'HEAD'), before)
        self.assertEqual(json.loads(self.state.read_text())['pushed_head'], before)
        ev = self.events()
        self.assertFalse(any(e[:2] == ['git', 'merge'] for e in ev))
        push = next(i for i, e in enumerate(ev) if e[:2] == ['git', 'push'])
        self.assertFalse(any(i < push and e[:3] == ['gh', 'api', 'repos/example/checks/pulls/17']
                             for i, e in enumerate(ev)), ev)
        # Another head on the PR whose newly pushed head IS dirty: wait's DIRTY probe answers FAILED main moved;
        self.tearDown(); self.doCleanups(); self.setUp()
        old = self.g('rev-parse', 'origin/main')
        before = self.g('rev-parse', 'HEAD')
        self.advance_main()
        self.set_state(pr=True, pr_head=old, dirty=True)
        m = self.ci_module()
        rc, _ = self.run_main(m, minutes='11', merge='never')
        self.assertEqual(rc, 1)
        last = (self.out / 'summary').read_text().splitlines()[-1]
        self.assertTrue(last.startswith('FAILED main moved; PR #17 reads DIRTY'), last)
        self.assertEqual(self.g('rev-parse', 'HEAD'), before)
        self.assertEqual(json.loads(self.state.read_text())['pushed_head'], before)
        ev = self.events()
        self.assertFalse(any(e[:2] == ['git', 'merge'] for e in ev))
        push = next(i for i, e in enumerate(ev) if e[:2] == ['git', 'push'])
        self.assertFalse(any(i < push and e[:3] == ['gh', 'api', 'repos/example/checks/pulls/17']
                             for i, e in enumerate(ev)), ev)

    def test_new_pr(self):
        self.set_state(pr=False)
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        ev = self.events()
        created = next(i for i, e in enumerate(ev) if e[:3] == ['gh', 'pr', 'create'])
        ready = next(i for i, e in enumerate(ev) if e[:3] == ['gh', 'pr', 'ready'])
        self.assertLess(created, ready)
        self.assertTrue(json.loads(self.state.read_text())['held'])

    def test_ci_hold_ownership(self):
        for new in (False, True):
            with self.subTest(new=new):
                self.set_state(pr=not new)
                p = self.run_check()
                self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
                state = json.loads(self.state.read_text())
                self.assertTrue(state['held'])
                self.assertIn('Build CI labelled this pull request `hold`', state['body'])
                p = self.run_check()
                self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
                self.assertEqual(json.loads(self.state.read_text())['body'], state['body'])

    def test_manual_hold_not_claimed(self):
        for draft in (False, True):
            with self.subTest(draft=draft):
                self.set_state(pr=True, draft=draft, labels=[dict(name='hold')], body='Owner hold.')
                p = self.run_check()
                self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
                body = json.loads(self.state.read_text())['body']
                self.assertTrue(body.startswith('Owner hold.'))
                self.assertNotIn('Build CI labelled', body)
                self.assertEqual('<!-- wharf-runs check --ci -->' in body, draft)

    def test_red_with_failing_lines(self):
        self.set_state(pr=True, red=True)
        p = self.run_check()
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        summary = (self.out / 'summary').read_text()
        self.assertIn('CI suite (broken) — job\tstep\tFAIL expected [yes] got [no] ***', summary)
        self.assertTrue(summary.splitlines()[-1].startswith('FAILED'))
        self.assertIn('FAIL expected', (self.out / 'ci-02.log').read_text())
        self.assertFalse((self.root / 'local').exists())

    def test_merge_main(self):
        self.advance_main()
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(self.g('merge-base', 'HEAD', 'origin/main'), self.g('rev-parse', 'origin/main'))
        # node-identity-redo S4: git's own subject would name the branch, and so its host
        self.assertEqual(self.g('log', '-1', '--merges', '--format=%B'), 'Merge origin/main: the check runs on current main')

    def test_merge_conflict_aborted(self):
        self.advance_main(conflict=True)
        before = self.g('rev-parse', 'HEAD')
        p = self.run_check()
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn('FAILED merge of origin/main conflicted: shared', p.stdout)
        self.assertEqual(self.g('rev-parse', 'HEAD'), before)
        self.assertEqual(self.g('status', '--porcelain'), '')
        self.assertFalse(any(e[:2] == ['git', 'push'] for e in self.events()))

    def test_header_merge_with_unreachable_driver_does_not_hold(self, installed=False, refuse=False):
        plan = '''# Plan
Status: answered — 0 of 0 decisions answered · action plan: 0 of 2 steps done
Routed: 2026-01-01T00:00:00Z · page base · claude/test/base

## Action plan

- **S1 — First** · session `worker` · after: — · status: not started

First step description.

- **S2 — Second** · session `worker` · after: — · status: not started

[Alpha](deck-alpha-2026-01-01.md)
'''
        p = self.wt / 'docs/deck-2026-01-01.md'
        p.parent.mkdir(); p.write_text(plan)
        comp = self.wt / 'docs/deck-alpha-2026-01-01.md'
        comp_base = '# Alpha\nStatus: answered — 0 of 0 decisions answered · built by entry S1, S2 (0 of 2 done)\n'
        comp_step = comp_base.replace('Status: answered', 'Status: building').replace('(0 of 2 done)', '(1 of 2 done)')
        comp.write_text(comp_base)
        (self.wt / '.gitattributes').write_text('docs/**/*.md merge=keel\n')
        self.g('add', '.'); self.g('commit', '-qm', 'plan base')
        branch = self.g('branch', '--show-current')
        base = self.g('rev-parse', 'HEAD')
        self.g('checkout', '-q', '-B', 'main', base)
        theirs = plan.replace('0 of 2', '1 of 2').replace('Status: answered', 'Status: building')
        theirs = theirs.replace('S2 — Second** · session `worker` · after: — · status: not started',
                                'S2 — Second** · session `worker` · after: — · status: done')
        p.write_text(theirs.replace('page base', 'page main'))
        comp.write_text(comp_step)
        self.g('commit', '-qam', 'main step'); self.g('update-ref', 'refs/remotes/origin/main', 'HEAD')
        self.g('checkout', '-q', branch)
        ours = plan.replace('0 of 2', '1 of 2').replace('Status: answered', 'Status: building')
        ours = ours.replace('S1 — First** · session `worker` · after: — · status: not started',
                            'S1 — First** · session `worker` · after: — · status: done')
        p.write_text(ours.replace('page base', 'page branch'))
        comp.write_text(comp_step)
        self.g('commit', '-qam', 'branch step')
        if installed:
            lm = B.parents[1] / 'wharf/bin/list-merge'
            result = subprocess.run([sys.executable, str(lm), 'install', str(self.wt), '--here'],
                                    capture_output=True, text=True, env=self.env)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        else:
            self.g('config', 'merge.keel.driver', str(self.root / 'missing-driver'))
        if refuse:
            hooks = self.root / 'refusing-hooks'
            hooks.mkdir()
            (hooks / 'commit-msg').write_text('#!/bin/sh\nexit 1\n'); (hooks / 'commit-msg').chmod(0o755)
            self.g('config', 'core.hooksPath', str(hooks))
        self.set_state(pr=True)
        result = self.run_check()
        if refuse:
            # A commit refused after settle staged every doc still names the conflicted file (the landing's review)
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn('docs/deck-2026-01-01.md', result.stdout + result.stderr)
            return
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        if not installed:
            # a settled merge's message carries none of MERGE_MSG's "# Conflicts:" lines (the landing's review)
            self.assertNotIn('Conflicts', self.g('log', '-1', '--format=%B', self.g('rev-parse', 'HEAD^')))
            self.assertNotIn('Conflicts', self.g('log', '-2', '--format=%B'))
        merged = p.read_text()
        self.assertIn('Status: built', merged)
        self.assertIn('2 of 2 steps done', merged)
        self.assertIn('page branch', merged)
        self.assertIn('Status: built', comp.read_text())
        self.assertIn('(2 of 2 done)', comp.read_text())
        self.assertEqual(self.g('status', '--porcelain'), '')
        self.assertEqual(self.g('merge-base', 'HEAD', 'origin/main'), self.g('rev-parse', 'origin/main'))

    def test_clean_merge_recounts_identical_components(self):
        self.test_header_merge_with_unreachable_driver_does_not_hold(installed=True)

    def test_settled_merge_whose_commit_is_refused_names_its_files(self):
        self.test_header_merge_with_unreachable_driver_does_not_hold(refuse=True)

    def test_draft_held_before_readied_and_pushed(self):
        self.set_state(pr=True, draft=True)
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        ev = self.events()
        held = next(i for i, e in enumerate(ev) if e[:3] == ['gh', 'pr', 'edit'])
        pushed = next(i for i, e in enumerate(ev) if e[:2] == ['git', 'push'])
        ready = next(i for i, e in enumerate(ev) if e[:3] == ['gh', 'pr', 'ready'])
        self.assertLess(held, pushed)
        self.assertLess(held, ready)

    def test_checkpoint_draft_marked_before_ready_and_checked_again(self):
        self.set_state(pr=True, draft=True, body='Checkpoint draft.')
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        body = json.loads(self.state.read_text())['body']
        self.assertTrue(body.startswith('Checkpoint draft.'))
        self.assertIn('<!-- wharf-runs check --ci -->', body)
        ev = self.events()
        marked = next(i for i, e in enumerate(ev) if e[:3] == ['gh', 'pr', 'edit'] and '--body-file' in e)
        ready = next(i for i, e in enumerate(ev) if e[:3] == ['gh', 'pr', 'ready'])
        self.assertLess(marked, ready)
        self.advance_main()
        # An unchanged-tree green now returns before fetching; change the tree to test merging.
        (self.wt / 'next-change').write_text('next\n')
        self.g('add', '.'); self.g('commit', '-qm', 'branch change')
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(self.g('merge-base', 'HEAD', 'origin/main'), self.g('rev-parse', 'origin/main'))
        self.assertEqual(sum(e[:3] == ['gh', 'pr', 'ready'] for e in self.events()), 1)

    def test_unwritten_draft_marker_cannot_ready(self):
        self.set_state(pr=True, draft=True, body='Checkpoint draft.', body_refused=True,
                       labels=[dict(name='hold')])
        self.pending(why='command refused: gh pr edit (exit 1)')
        self.assertFalse(any(e[:3] == ['gh', 'pr', 'ready'] or e[:2] == ['git', 'push'] for e in self.events()))

    def test_readied_pr_needs_explicit_merge(self):
        # no fix clears a moved main under a /finish-readied PR: no red, REFUSED with what to do first
        self.advance_main()
        self.set_state(pr=True, ready=True)
        p = self.refused(why='PR readied by /finish and main moved: rebase it on origin/main, then run check again')
        self.assertNotIn('--ci-merge-main', p.stdout + p.stderr)
        self.assertFalse(any(e[:2] in (['git', 'push'], ['git', 'merge']) for e in self.events()))
        for marker in ('CLAUDE_UNATTENDED', 'REGATTA_UNATTENDED'):
            with self.subTest(marker=marker):
                env = self.env
                self.env = dict(env, **{marker: '1'})
                p = self.run_check('--ci-merge-main')
                self.env = env
                self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
                self.assertIn("never an unattended run's", p.stderr)
        p = self.run_check('--ci-merge-main')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_launched_pr_never_held_again(self):
        # the landing review's probe: a PR `pr ready` launched, CI pending, main unmoved
        self.set_state(pr=True, ready=True, pre_green=True, pending_once=True)
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        state = json.loads(self.state.read_text())
        self.assertNotIn('hold', [l['name'] for l in state.get('labels', [])])
        self.assertFalse(state.get('held'))
        self.assertFalse(any(e[:3] == ['gh', 'pr', 'edit'] or e[:2] == ['git', 'push']
                             or e[:3] == ['gh', 'label', 'create'] for e in self.events()))
        # a newer local tip on it: never held or pushed here; `pr hold` first
        (self.wt / 'next-change').write_text('next\n')
        self.g('add', '.'); self.g('commit', '-qm', 'branch change')
        self.refused(why='PR launched by /finish is unheld; `pr hold` first')
        self.assertFalse(any(e[:3] == ['gh', 'pr', 'edit'] or e[:2] == ['git', 'push'] for e in self.events()))

    def main_commit(self, conflict=False):
        """A commit on main that origin/main does not name yet (the stub's main_moves_to moves it there)."""
        if conflict:
            (self.wt / 'shared').write_text('branch edit\n')
            self.g('add', '.'); self.g('commit', '-qm', 'branch change')
        self.g('checkout', '-q', 'main')
        (self.wt / ('shared' if conflict else 'main-file')).write_text('main edit\n')
        self.g('add', '.'); self.g('commit', '-qm', 'main change')
        sha = self.g('rev-parse', 'HEAD')
        self.g('checkout', '-q', 'claude/test/check-ci')
        return sha

    def dirty_line(self, out):
        self.assertEqual(out.count('check: PR #17 reads DIRTY: it conflicts with main, and GitHub runs no CI for it'),
                         1, out)

    def test_dirty_curated_pr_is_rebased_and_pushed_with_a_lease(self):
        # dirty-pr-ci-wait: a /finish-curated PR, held, that reads DIRTY once main moved: said at once, before any wait,
        # rebased onto origin/main (no merge commit: it must stay rebaseable) and pushed over the head it read, then
        # its new head's CI answers; no local line
        self.advance_main()
        old = self.g('rev-parse', 'HEAD')
        self.set_state(pr=True, ready=True, labels=[dict(name='hold')], dirty=True)
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.dirty_line(p.stdout)
        self.assertLess(p.stdout.index('reads DIRTY'), p.stdout.index('waiting up to'), p.stdout)
        self.assertIn('DONE 2/2', p.stdout)
        self.assertNotIn('no CI road', p.stdout)
        self.assertFalse((self.root / 'local').exists())
        head = self.g('rev-parse', 'HEAD')
        self.assertNotEqual(head, old)
        self.assertEqual(self.g('merge-base', 'HEAD', 'origin/main'), self.g('rev-parse', 'origin/main'))
        self.assertEqual(self.g('rev-list', '--merges', 'origin/main..HEAD'), '')
        state = json.loads(self.state.read_text())
        self.assertTrue(state.get('leased'))
        self.assertEqual(state['pushed_head'], head)
        self.assertEqual(p.stdout.count('waiting up to'), 1, p.stdout)   # on the new head alone
        self.assertIn('head %s; waiting' % head[:12], p.stdout)
        self.assertFalse(any(e[:2] == ['git', 'merge'] for e in self.events()))

    def test_dirty_retake_of_a_full_ask_takes_the_round_label_off_before_its_push(self):
        # ci-churn S1 review: a full ask on a PR a round labelled, retaken on a DIRTY read, must not push the new head
        # under `ci-round` (its trigger would judge a round, and the full ask would wait for a status never posted)
        self.advance_main()
        self.set_state(pr=True, ready=True, labels=[dict(name='hold'), dict(name='ci-round')], dirty=True)
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        ev = self.events()
        off = [i for i, e in enumerate(ev) if e[:6] == ['gh', 'pr', 'edit', '17', '--remove-label', 'ci-round']]
        push = [i for i, e in enumerate(ev) if e[:2] == ['git', 'push']]
        self.assertTrue(off and push, ev)
        self.assertLess(off[0], push[-1], 'the label is off before the retake pushes')

    def test_dirty_curated_pr_read_unknown_first_is_read_again(self):
        # GitHub computes the merge state lazily after main moves: a first UNKNOWN is read again, and the DIRTY that
        # follows takes the retake road rather than the readied PR's refusal (the landing review, 2026-12-03)
        self.env['CHECK_CI_MERGE_STATE_RETRY'] = '0'
        self.advance_main()
        self.set_state(pr=True, ready=True, labels=[dict(name='hold')], dirty=True, merge_states=['UNKNOWN', 'UNKNOWN'])
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.dirty_line(p.stdout)
        self.assertNotIn('PR readied by /finish and main moved', p.stdout)
        self.assertGreaterEqual(json.loads(self.state.read_text())['merge_views'], 3)
        # UNKNOWN on every read: the readied PR's refusal, after three reads and no more
        self.tearDown(); self.doCleanups(); self.setUp()
        self.env['CHECK_CI_MERGE_STATE_RETRY'] = '0'
        self.advance_main()
        self.set_state(pr=True, ready=True, labels=[dict(name='hold')], merge_states=['UNKNOWN'] * 5)
        self.refused(why='PR readied by /finish and main moved')
        self.assertEqual(json.loads(self.state.read_text())['merge_views'], 3)

    def test_dirty_curated_pr_under_builder_no_merge_is_main_moved(self):
        # --builder --ci-no-merge on a curated PR: "FAILED main moved;" (run-vendor prepares again), never owns()'s
        # refusal held PENDING (the landing review, 2026-12-03)
        self.env['CHECK_CI_BUILDER'] = '1'
        m = self.ci_module()
        self.out.mkdir(exist_ok=True)
        from unittest.mock import patch
        with patch.dict(os.environ, self.env, clear=True):
            ci = m.CI(str(self.wt), str(self.out), 1, 'never')
            pr = dict(number=17, body='curated by `/finish`', labels=[dict(name='hold')], headRefOid='0' * 40)
            rc = ci.retake(pr, pr['headRefOid'], ['check'], 'PR #17 reads DIRTY')
            ci.local_red, said = ['python3 lint.py .'], []   # a local input already red is named, the prefix kept
            with patch.object(ci, 'failed', lambda why: said.append(why) or 1):
                self.assertEqual(ci.retake(pr, pr['headRefOid'], ['check'], 'PR #17 reads DIRTY'), 1)
            self.assertTrue(said[0].startswith('main moved; a local input failed (python3 lint.py .); PR #17'), said)
        self.assertEqual(rc, 1)
        last = (self.out / 'summary').read_text().splitlines()[-1]
        self.assertTrue(last.startswith('FAILED main moved; PR #17 reads DIRTY'), last)

    def test_dirty_curated_pr_whose_rebase_conflicts_is_aborted_and_named(self):
        self.advance_main(conflict=True)
        before = self.g('rev-parse', 'HEAD')
        self.set_state(pr=True, ready=True, labels=[dict(name='hold')], dirty=True)
        p = self.run_check()
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.dirty_line(p.stdout)
        self.assertIn('FAILED rebase onto origin/main conflicted: shared (PR #17 reads DIRTY', p.stdout)
        self.assertNotIn('waiting up to', p.stdout)
        self.assertEqual(self.g('rev-parse', 'HEAD'), before)
        self.assertEqual(self.g('status', '--porcelain'), '')
        self.assertFalse(Path(self.g('rev-parse', '--git-path', 'rebase-merge')).exists())
        self.assertFalse((self.root / 'local').exists())
        self.assertFalse(any(e[:2] == ['git', 'push'] for e in self.events()))

    def test_dirty_launched_pr_is_pending_and_named(self):
        # a PR /finish launched is unheld: a new head would land by automerge unreviewed, so no rebase here; the
        # PENDING names DIRTY at once, on both roads: main moved before the check, and main moving during its wait
        self.advance_main()
        self.set_state(pr=True, ready=True, dirty=True)
        p = self.pending(why='PR #17 reads DIRTY: it conflicts with main, and GitHub runs no CI for it '
                             '(a PR /finish launched is unheld')
        self.dirty_line(p.stdout)
        self.assertNotIn('waiting up to', p.stdout)
        self.assertFalse(any(e[:2] == ['git', 'push'] or e[:3] == ['gh', 'pr', 'edit'] for e in self.events()))
        self.tearDown(); self.doCleanups(); self.setUp()
        moved = self.main_commit()
        self.set_state(pr=True, ready=True, dirty=True, main_moves_to=moved)
        m = self.ci_module()
        rc, tick = self.run_main(m, minutes='11')   # room for two routine PR probes after main moves
        self.assertEqual(rc, 75)
        self.assertIn('PR #17 reads DIRTY', (self.out / 'ci-unavailable').read_text())
        self.assertEqual(tick, 360)   # a suspected conflict is confirmed on the next minute, before the window
        self.assertFalse(any(e[:2] == ['git', 'push'] for e in self.events()))

    def test_dirty_under_ci_pending_owes_no_verdict(self):
        # a PR reading DIRTY runs no CI: under --ci-pending no verdict is owed on it, so never PENDING (finish-two-phase S1)
        moved = self.main_commit()
        self.set_state(pr=True, ready=True, dirty=True, main_moves_to=moved)
        self.env['CHECK_CI_PENDING'] = '600'
        m = self.ci_module()
        rc, _ = self.run_main(m, minutes='10')
        self.assertEqual(rc, 75)
        self.assertIn('PR #17 reads DIRTY', (self.out / 'ci-unavailable').read_text())
        self.assertTrue((self.out / 'ci-pushed').exists(), 'the DIRTY read came after the push: the case reaches the rule')
        self.assertNotIn('PENDING', (self.out / 'summary').read_text() if (self.out / 'summary').exists() else '')

    def test_dirty_in_the_wait_merges_main_into_a_build_pr(self):
        # a build's PR (check's mark) whose main moved while it waited: main merged (its own road; a rebase would
        # rewrite the checkpoints prepare proves), pushed plainly, and the new head's CI answers
        moved = self.main_commit()
        self.set_state(pr=True, dirty=True, main_moves_to=moved)
        m = self.ci_module()
        rc, tick = self.run_main(m, minutes='11')
        self.assertEqual(rc, 0, (self.out / 'summary').read_text())
        self.assertTrue((self.out / 'summary').read_text().endswith('DONE 2/2\n'))
        self.assertEqual(tick, 360)
        self.assertEqual(self.g('merge-base', 'HEAD', 'origin/main'), moved)
        state = json.loads(self.state.read_text())
        self.assertFalse(state.get('leased'))
        self.assertEqual(state['pushed_head'], self.g('rev-parse', 'HEAD'))
        self.assertFalse((self.root / 'local').exists())

    def test_dirty_in_the_wait_with_its_checks_read_refused_merges_main(self):
        # ci-dirty-checks-refused (logbook #913): gh refusing `pr checks` on a DIRTY PR (exit 1, no JSON, no "no checks
        # reported" line) is no context reported, so the DIRTY road takes it as for an empty list
        moved = self.main_commit()
        self.set_state(pr=True, dirty=True, main_moves_to=moved, dirty_checks_refused=True)
        m = self.ci_module()
        rc, tick = self.run_main(m, minutes='11')
        self.assertEqual(rc, 0, (self.out / 'summary').read_text())
        self.assertTrue((self.out / 'summary').read_text().endswith('DONE 2/2\n'))
        self.assertEqual(self.g('merge-base', 'HEAD', 'origin/main'), moved)
        self.assertFalse((self.out / 'ci-unavailable').exists())
        self.assertFalse((self.root / 'local').exists())

    def test_dirty_in_the_wait_under_no_merge_is_main_moved(self):
        # "FAILED main moved;" is the prefix run-vendor reads as a moved main to prepare again, never a red tree
        moved = self.main_commit()
        self.set_state(pr=True, dirty=True, main_moves_to=moved)
        m = self.ci_module()
        rc, _ = self.run_main(m, minutes='11', merge='never')
        self.assertEqual(rc, 1)
        last = (self.out / 'summary').read_text().splitlines()[-1]
        self.assertTrue(last.startswith('FAILED main moved; PR #17 reads DIRTY'), last)
        self.assertFalse((self.root / 'local').exists())

    def test_a_refused_merge_state_read_is_no_dirty(self):
        # the merge state is a read of its own: one gh refuses leaves main's road as it was (a DIRTY PR then waits out
        # the window as before; a clean one's CI answers), never an answer named by that read
        self.set_state(pr=True, merge_view_refused=True, no_checks_polls=1)
        m = self.ci_module()
        rc, _ = self.run_main(m, minutes='2')
        self.assertEqual(rc, 0, (self.out / 'summary').read_text())
        self.assertTrue((self.out / 'summary').read_text().endswith('DONE 2/2\n'))
        self.assertGreaterEqual(json.loads(self.state.read_text())['merge_views'], 1)
        moved = self.main_commit()
        self.set_state(pr=True, ready=True, labels=[dict(name='hold')], dirty=True, merge_view_refused=True)
        self.g('update-ref', 'refs/remotes/origin/main', moved)
        p = self.refused(why='PR readied by /finish and main moved')
        self.assertNotIn('gh pr view', p.stdout + p.stderr)

    def test_a_dirty_read_main_moved_past_is_confirmed_before_acting(self):
        # a stale DIRTY read just as main moves on (no conflict): the first probe finds the head lacking main, and the
        # next read is clean, so CI answers and nothing is merged or pushed again (round 1's verified finding)
        moved = self.main_commit()
        self.set_state(pr=True, dirty_views=1, main_moves_to=moved)
        m = self.ci_module()
        rc, _ = self.run_main(m, minutes='6')   # the stub clears its stale state at the next routine PR read
        self.assertEqual(rc, 0, (self.out / 'summary').read_text())
        self.assertTrue((self.out / 'summary').read_text().endswith('DONE 2/2\n'))
        self.assertNotIn('reads DIRTY', (self.out / 'summary').read_text())
        self.assertFalse(any(e[:2] == ['git', 'merge'] for e in self.events()))
        self.assertEqual(sum(e[:2] == ['git', 'push'] for e in self.events()), 1)

    def test_a_stale_dirty_read_after_a_push_is_waited_past(self):
        # GitHub computes the state after a push: a DIRTY read with no context yet, on a head that holds main's tip,
        # is the state before this push, waited past (the fetch that tells it is kept rare)
        self.set_state(pr=True, merge_state='DIRTY', no_checks_polls=2)
        m = self.ci_module()
        # Keep the normal per-call budget for real Git/Python starts; the fake clock drives the poll window.
        rc, tick = self.run_main(m, minutes='3', call_timeout=60.0)
        unavailable = self.out / 'ci-unavailable'
        self.assertEqual(rc, 0, unavailable.read_text() if unavailable.exists() else 'no CI green summary')
        self.assertTrue((self.out / 'summary').read_text().endswith('DONE 2/2\n'))
        self.assertEqual(sum(e[:2] == ['git', 'fetch'] for e in self.events()), 2)   # check's own, one probe in 60 s
        self.assertFalse(any(e[:2] == ['git', 'merge'] or '--force-with-lease' in ' '.join(e) for e in self.events()))

    def test_a_refused_lease_undoes_the_rebase(self):
        # someone pushed meanwhile: the lease refuses, and the rebase is undone so the branch never diverges from its PR
        self.advance_main()
        old = self.g('rev-parse', 'HEAD')
        self.set_state(pr=True, ready=True, labels=[dict(name='hold')], dirty=True, lease_refused=True)
        p = self.pending(why='command refused: git push (exit 1)')
        self.assertIn('the lease push did not land; the rebase is undone', p.stdout)
        self.assertEqual(self.g('rev-parse', 'HEAD'), old)
        self.assertEqual(self.g('status', '--porcelain'), '')

    def test_a_refused_ask_label_in_the_retake_names_the_label_not_the_push(self):
        # wharf-runs-ask-ci-line (logbook #2136): a refused ci-asked add before the lease push undoes the rebase, as
        # before, but says the label, and no push runs
        self.advance_main()
        old = self.g('rev-parse', 'HEAD')
        self.set_state(pr=True, ready=True, labels=[dict(name='hold')], dirty=True, ask_refused=True)
        p = self.pending()
        self.assertIn('a label on the PR did not land (no push was tried); the rebase is undone', p.stdout)
        self.assertNotIn('the lease push did not land', p.stdout)
        self.assertFalse(any(e[:2] == ['git', 'push'] for e in self.events()), self.events())
        self.assertEqual(self.g('rev-parse', 'HEAD'), old)
        self.assertEqual(self.g('status', '--porcelain'), '')

    def test_lease_timeout_ls_remote_refused_keeps_rebase(self):
        # a lease push that timed out may have landed: when ls-remote cannot confirm, keep the rebase rather than
        # resetting to the old head; when ls-remote answers the old sha, undo it; when it answers head, wait on CI
        from unittest.mock import patch
        for road, ls_mode in (('refused', 'refuse'), ('old', 'old'), ('landed', 'head')):
            with self.subTest(road=road):
                self.tearDown(); self.doCleanups(); self.setUp()
                self.advance_main()
                old = self.g('rev-parse', 'HEAD')
                self.set_state(pr=True, ready=True, labels=[dict(name='hold')], dirty=True)
                m = self.ci_module()
                real_run = m.CI.run
                pushed_sha = [None]
                def fake_run(ci_self, *args, **kwargs):
                    if args[:2] == ('git', 'push') and any(a.startswith('--force-with-lease=') for a in args):
                        pushed_sha[0] = self.g('rev-parse', 'HEAD')
                        if ls_mode == 'head':
                            st = json.loads(self.state.read_text())
                            st.update(pushed=True, pushed_head=pushed_sha[0], leased=True)
                            st.pop('pr_head', None)
                            self.state.write_text(json.dumps(st))
                        raise m.Timeout('command could not answer: git push (timed out)')
                    if args[:2] == ('git', 'ls-remote'):
                        if ls_mode == 'refuse':
                            raise m.Unavailable('command refused: git ls-remote (exit 128)')
                        sha = pushed_sha[0] if ls_mode == 'head' else old
                        return '%s\trefs/heads/claude/test/check-ci\n' % sha
                    return real_run(ci_self, *args, **kwargs)
                buf = []
                with patch.object(m.CI, 'run', fake_run), patch('builtins.print', lambda *a, **k: buf.append(' '.join(str(x) for x in a))):
                    rc, _ = self.run_main(m, minutes='1')
                out = '\n'.join(buf)
                if ls_mode == 'refuse':
                    self.assertEqual(rc, 75, out)
                    self.assertNotEqual(self.g('rev-parse', 'HEAD'), old)
                    self.assertEqual(self.g('merge-base', 'HEAD', 'origin/main'), self.g('rev-parse', 'origin/main'))
                    self.assertNotIn('the lease push did not land', out)
                    self.assertIn('keeping the rebase', out)
                    self.assertIn('lease push timed out', (self.out / 'ci-unavailable').read_text())
                elif ls_mode == 'old':
                    self.assertEqual(rc, 75, out)
                    self.assertEqual(self.g('rev-parse', 'HEAD'), old)
                    self.assertIn('the lease push did not land; the rebase is undone', out)
                else:
                    self.assertEqual(rc, 0, out)
                    self.assertEqual(self.g('rev-parse', 'HEAD'), pushed_sha[0])
                    self.assertTrue((self.out / 'summary').read_text().endswith('DONE 2/2\n'))

    def test_dirty_pr_of_someone_else_is_pending_and_named(self):
        # a ready PR with none of check's mark, a hold note or /finish's curation is someone else's: no retake
        self.advance_main()
        self.set_state(pr=True, body='A hand-made pull request.', dirty=True)
        self.pending(why='PR #17 reads DIRTY: it conflicts with main, and GitHub runs no CI for it '
                         '(not a PR check or /finish opened)')
        self.assertFalse(any(e[:2] == ['git', 'push'] for e in self.events()))

    def test_dirty_under_builder_is_pending(self):
        # a vendor build never rebases a /finish-curated PR, held or launched: PENDING, as main held it
        self.builder_contract()
        self.advance_main()
        before = self.g('rev-parse', 'HEAD')
        for labels in ([], [dict(name='hold')]):
            with self.subTest(held=bool(labels)):
                self.set_state(pr=True, ready=True, dirty=True, labels=labels)
                p = self.run_check('--builder')
                self.assertEqual(p.returncode, 75, p.stdout + p.stderr)
                last = (self.out / 'summary').read_text().splitlines()[-1]
                self.assertTrue(last.startswith('PENDING CI — PR #17 reads DIRTY'), last)
                if labels:
                    self.assertIn('a vendor build never rebases a PR /finish curated', last)
                self.assertEqual(self.g('rev-parse', 'HEAD'), before)
                self.assertFalse((self.root / 'local').exists())
                self.assertFalse(any('--force-with-lease' in ' '.join(e) for e in self.events()))

    def test_moved_head(self):
        for key in ('moved', 'moved_after'):
            with self.subTest(key=key):
                self.set_state(pr=True, **{key: True})
                p = self.run_check()
                self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
                self.assertIn('FAILED CI head moved', p.stdout)
                self.assertNotIn('DONE', p.stdout)
                self.assertFalse((self.root / 'local').exists())

    def test_timeout_is_pending(self):
        self.pending('--ci-wait', '0', why='no CI verdict within --ci-wait')

    def test_no_gh_is_refused(self):
        # A PATH of check's actual tools only, so even a runner with /usr/bin/gh
        # cannot accidentally answer the no-gh case. No mock gh or git reaches the network.
        tools = self.root / 'local-bin'
        tools.mkdir()
        for name in ('bash', 'dirname', 'basename', 'mkdir', 'pwd', 'date', 'sed', 'head', 'tr', 'grep', 'echo',
                     'find', 'xargs', 'seq', 'cat', 'ls', 'sort', 'perl', 'awk', 'rm', 'rmdir',
                     'cut', 'sleep', 'python3', 'cp', 'mv'):
            (tools / name).symlink_to(shutil.which(name))
        (tools / 'git').symlink_to(self.bin / 'git')
        (tools / 'ps').symlink_to(self.bin / 'ps')
        self.env['PATH'] = str(tools)
        self.refused(why='no gh on this host: install it and sign in, then run check again')
        self.assertFalse(any(e[0] == 'gh' for e in self.events()))

    def test_unavailable_is_pending_for_every_caller(self):
        for reason in ('offline', 'push_refused', 'no_pr', 'label_refused'):
            for marker in ('', 'dispatch'):
                with self.subTest(reason=reason, marker=marker):
                    self.env['CLAUDE_UNATTENDED'] = marker
                    self.set_state(pr=(reason != 'no_pr'), **{reason: True})
                    self.pending()

    def test_a_helper_that_dies_is_pending(self):
        # a helper killed from outside is no verdict and no reason to run the line here
        self.set_state(pr=True, draft=True, kill_helper=True)
        self.pending(why='the helper could not answer (exit 137): ')

    def test_check_response_errors_are_pending(self):
        self.env['CHECK_CI_WAIT_S'] = '3'   # a 5xx is waited out while the window lasts
        for state in ({'checks_error': True}, {'checks_malformed': 'not JSON'},
                      {'checks_malformed': '{}'}):
            with self.subTest(state=state):
                self.set_state(pr=True, pre_green=True, **state)
                self.pending()

    def test_confidential_all_scopes_and_absolute_path(self):
        for entry in (str(self.wt), str(self.wt.parent / '*')):
            with self.subTest(entry=entry):
                self.registry.write_text(json.dumps({'scopes': {
                    'umbrella': {'repos': ['*']}, 'closed': {'repos': [entry], 'confidential': True}}}))
                p = self.local()
                self.assertIn('confidential scope', p.stdout)
                self.assertFalse(any(e[0] == 'gh' or e[:2] == ['git', 'fetch'] for e in self.events()))

    def test_confidential_external_worktree(self):
        primary = self.wt
        self.wt = self.root / 'external-worktree'
        self.g_at(primary, 'worktree', 'add', '-q', str(self.wt), '-b', 'claude/test/external', 'HEAD')
        self.registry.write_text(json.dumps({'scopes': {'closed': {'repos': [str(primary)], 'confidential': True}}}))
        self.local()
        self.assertFalse(any(e[0] == 'gh' for e in self.events()))

    def g_at(self, cwd, *args):
        return subprocess.check_output([self.env['CI_REAL_GIT'], *args], cwd=cwd, env=self.env, stderr=subprocess.STDOUT)

    def test_torn_registry_is_pending(self):
        # whether the repo is confidential cannot be judged: nothing goes to GitHub, and no whole suite starts here
        why = 'scope registry'
        for text in ('{', '{"scopes":{"closed":{"repos":"*","confidential":true}}}'):
            self.registry.write_text(text)
            self.pending(why=why)
        self.registry.unlink()
        self.registry.symlink_to(self.root / 'missing-registry')
        self.pending(why=why)
        self.assertFalse(any(e[0] == 'gh' for e in self.events()))

    def test_uncommitted_work_is_told_to_commit_first(self):
        (self.wt / 'shared').write_text('uncommitted\n')
        self.refused(why='uncommitted work is not on the CI head: commit first, then run check again')
        # a vendor build commits before its check: the same words, never a PENDING no wait clears
        self.refused('--builder', why='commit first, then run check again')
        self.g('checkout', '-q', '--', 'shared')
        self.g('checkout', '-q', '--detach')
        self.refused(why="CI judges a claude/* branch of its own, and this checkout is on no branch")
        self.assertFalse(any(e[0] == 'gh' for e in self.events()))

    def test_ci_wait_usage(self):
        p = self.run_check('--ci-wait', '-1')
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)

    # --ci-pending (finish-two-phase S1): the window is CHECK_PENDING_SECONDS here, as minutes are too long for a case
    def pending_rows(self, **kw):
        self.set_state(pr=True, rows=[('pending', ''), ('pending', '')], **kw)

    def slow_local(self, seconds):
        (self.wt / 'local.sh').write_text('echo ran >> "$LOCAL_MARK"\nsleep %d\necho done >> "$LOCAL_MARK"\n' % seconds)
        self.g('add', '.'); self.g('commit', '-qm', 'a slow local line')

    def test_ci_pending_ends_pending_after_the_linger(self):
        self.env['CHECK_PENDING_SECONDS'] = '15'   # room for the calls before the wait on a loaded host (5 s cut one off)
        self.pending_rows()
        t0 = time.monotonic()
        p = self.run_check('--ci-pending', '30')
        self.assertEqual(p.returncode, 4, p.stdout + p.stderr)
        self.assertLess(time.monotonic() - t0, 60, 'the window, never --ci-wait')
        last = (self.out / 'summary').read_text().splitlines()[-1]
        # the why is the window's, or a gh read the window cut short on a loaded runner: PENDING either way
        self.assertTrue(last.startswith('PENDING CI — '), last)
        self.assertTrue(last.endswith(": local inputs passed, the verdict on head %s (on origin, its PR open) is owed"
                                      % self.g('rev-parse', 'HEAD')[:12]), last)
        self.assertEqual((self.out / 'ci-pushed').read_text().strip(), self.g('rev-parse', 'HEAD'), 'the pushed head said')
        self.assertNotIn('no CI road', p.stdout)
        self.assertNotIn('FAILED', p.stdout)
        self.assertFalse((self.root / 'local').exists())
        self.assertIn(['git', 'push', 'origin', self.g('rev-parse', 'HEAD') + ':refs/heads/claude/test/check-ci'],
                      self.events())
        # a green inside the window is today's DONE, and 0 turns the flag off: the window is --ci-wait's again (a wide
        # window here: a whole green run outlasts 5 s on a loaded host)
        self.set_state(pr=True)
        self.env['CHECK_PENDING_SECONDS'] = '60'
        p = self.run_check('--ci-pending', '30')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertTrue((self.out / 'summary').read_text().endswith('DONE 2/2\n'))
        self.env.pop('CHECK_PENDING_SECONDS')
        self.pending_rows()
        p = self.run_check('--ci-pending', '0', '--ci-wait', '0')
        self.assertEqual(p.returncode, 75, p.stdout + p.stderr)
        self.assertIn('PENDING CI — no CI verdict within --ci-wait: no CI verdict on this tree', p.stdout)
        self.assertFalse((self.root / 'local').exists())

    def test_ci_pending_red_inside_the_linger_is_failed(self):
        self.env['CHECK_PENDING_SECONDS'] = '30'
        self.set_state(pr=True, red=True)
        p = self.run_check('--ci-pending', '30')
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertTrue((self.out / 'summary').read_text().splitlines()[-1].startswith('FAILED '))
        self.assertNotIn('PENDING', p.stdout)
        self.assertFalse((self.root / 'local').exists())
        # a local input red with CI still pending: FAILED at the window, never PENDING
        self.publish_gate()
        # 10 s, not 3: every stub call before the push (the hold, the ci-asked ask, the push) is a process start the
        # window must outlast on a loaded host before the local input ends (ci-solid S13: 3 s failed 1 in 3 on main)
        self.env.update(GATE_RC='1', CHECK_PENDING_SECONDS='10')
        self.pending_rows()
        p = self.run_check('--ci-pending', '30')
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        last = (self.out / 'summary').read_text().splitlines()[-1]
        self.assertTrue(last.startswith('FAILED a local input failed (python3 modules/helloworld/bin/helloworld check '
                                        '. --ref HEAD), then CI could not answer'), last)
        self.assertNotIn('PENDING', p.stdout)

    def test_ci_pending_linger_stops_local_inputs_after_the_push(self):
        # R1 bounds the helper's local inputs too: one still running at the window never earns a pass, even if
        # CI already answered green: PENDING, exit 75, never the 4 that says the inputs passed. A green CI names the
        # input it waits on; with CI silent too, CI's own silence is the reason and the input's killed row names it.
        self.publish_gate()
        gate = self.wt / 'modules/helloworld/bin/helloworld'
        gate.write_text(gate.read_text().replace("time.sleep(float(os.environ.get('GATE_SLEEP', '0')))",
                        "import signal\nsignal.signal(signal.SIGTERM, lambda *args: sys.exit(0))\n"
                        "time.sleep(float(os.environ.get('GATE_SLEEP', '0')))"))
        self.g('add', '.'); self.g('commit', '-qm', 'a gate that exits zero on TERM')
        # 10 s, not 5: the window must outlast every stub call up to the push on a loaded host (as the case above);
        # the input sleeps well past it
        self.env.update(GATE_SLEEP='60', CHECK_PENDING_SECONDS='10')
        self.env.pop('CHECK_CI_POLL')   # spend the window in the normal poll pause, rather than racing its last call
        for green in (False, True):
            with self.subTest(green=green):
                if green:
                    self.set_state(pr=True, draft=True)
                else:
                    self.pending_rows(draft=True)
                p = self.run_check('--ci-pending', '30')
                self.assertEqual(p.returncode, 75, p.stdout + p.stderr)
                summary = (self.out / 'summary').read_text()
                self.assertTrue(summary.splitlines()[-1].startswith(
                    "PENDING CI — a local input did not end before --ci-pending's window: python3 modules/helloworld/"
                    if green else 'PENDING CI — no CI verdict within --ci-wait: '), summary)
                self.assertRegex(summary, r'(?m) rc=-15 \d+s python3 modules/helloworld/bin/helloworld check ')
                self.assertNotIn('local inputs passed', summary)
                self.assertNotIn('DONE', summary)
                self.assertFalse((self.out / 'ci-local-passed').exists())
                self.assertFalse((self.root / 'local').exists())

    def test_ci_pending_refused_gh_after_the_push_is_pending(self):
        self.env['CHECK_PENDING_SECONDS'] = '30'
        # a draft: no green is looked for before the push, so the first checks read is the wait's, after it
        self.set_state(pr=True, draft=True, checks_error=True)
        p = self.run_check('--ci-pending', '30')
        self.assertEqual(p.returncode, 4, p.stdout + p.stderr)
        self.assertEqual((self.out / 'summary').read_text().splitlines()[-1],
                         "PENDING CI — command refused: gh api (exit 1, server error): local inputs passed, the verdict on head "
                         "%s (on origin, its PR open) is owed" % self.g('rev-parse', 'HEAD')[:12])
        self.assertTrue(json.loads(self.state.read_text()).get('pushed'))
        self.assertFalse((self.root / 'local').exists())
        self.assertNotIn('no CI road', p.stdout)
        # refused before the push (a ready PR's green read, then the PR list): the head is not judged on GitHub, so no
        # verdict is owed on it: check's own PENDING, exit 75, never the 4 a finish ends on
        self.env['CHECK_CI_WAIT_S'] = '3'
        self.set_state(pr=True, checks_error=True)
        self.pending('--ci-pending', '30', why='command refused: gh api (exit 1, server error)')
        self.set_state(pr=True, offline=True)
        self.pending('--ci-pending', '30', why='command refused: gh api (exit 1)')

    def test_ci_pending_helper_killed_after_the_push_is_pending(self):
        # the helper died (an outside kill) after it pushed with the PR open: the head's verdict is owed
        self.env['CHECK_PENDING_SECONDS'] = '30'
        self.set_state(pr=True, draft=True, kill_helper=True)
        p = self.run_check('--ci-pending', '30')
        self.assertEqual(p.returncode, 4, p.stdout + p.stderr)
        self.assertEqual((self.out / 'summary').read_text().splitlines()[-1],
                         "PENDING CI — the helper could not answer (exit 137): the verdict on head %s (on origin, its "
                         "PR open) is owed" % self.g('rev-parse', 'HEAD')[:12])
        self.assertFalse((self.root / 'local').exists())

    def test_ci_pending_helper_termed_takes_its_ask_and_the_owed_word_off(self):
        # a TERM to the helper alone releases its ask, so check may not say (exit 4) that the verdict is owed
        self.env['CHECK_PENDING_SECONDS'] = '30'
        self.set_state(pr=True, draft=True, kill_helper=True, kill_signal='SIGTERM')
        p = self.run_check('--ci-pending', '30')
        self.assertEqual(p.returncode, 75, p.stdout + p.stderr)
        self.assertNotIn('ci-asked', self.labels_now())

    def test_ci_pending_helper_killed_before_its_local_inputs_passed_is_no_pass(self):
        # killed while the publish gate still runs (red at its end): exit 75, never the 4 over inputs nothing judged (R1)
        self.publish_gate()
        self.env.update(GATE_RC='1', GATE_SLEEP='4', CHECK_PENDING_SECONDS='60')
        self.set_state(pr=True, draft=True, kill_helper=True)
        self.pending('--ci-pending', '30', why='the helper could not answer (exit 137): ')
        self.assertFalse((self.out / 'ci-local-passed').exists())

    def test_ci_pending_an_input_that_never_started_is_no_pass(self):
        # the second input cannot start (its log cannot open): never "local inputs passed", never PENDING
        (self.wt / 'AGENTS.md').write_text('- check: `bash local.sh && python3 modules/regatta/tests/overlay_refs.py . && '
                                           'python3 modules/helloworld/bin/helloworld check . --ref HEAD`\n')
        refs = self.wt / 'modules/regatta/tests/overlay_refs.py'
        refs.parent.mkdir(parents=True); refs.write_text('import sys\nsys.exit(0)\n')
        self.publish_gate()
        (self.wt / 'AGENTS.md').write_text('- check: `bash local.sh && python3 modules/regatta/tests/overlay_refs.py . && '
                                           'python3 modules/helloworld/bin/helloworld check . --ref HEAD`\n')
        self.g('add', '.'); self.g('commit', '-qm', 'two inputs')
        self.env['CHECK_PENDING_SECONDS'] = '3'
        self.pending_rows()
        self.out.mkdir(parents=True, exist_ok=True)
        (self.out / 'local-02-helloworld.log').mkdir()
        p = self.run_check('--ci-pending', '30')
        self.assertNotEqual(p.returncode, 4, p.stdout + p.stderr)
        self.assertNotIn('local inputs passed', (self.out / 'summary').read_text())

    def test_ci_pending_an_error_mid_fold_is_no_pass(self):
        # the first input folded green, then its log row cannot be written: the red gate still unjudged is no pass,
        # never `PENDING CI — …: local inputs passed` (R1)
        refs = self.wt / 'modules/regatta/tests/overlay_refs.py'
        refs.parent.mkdir(parents=True); refs.write_text('import sys\nsys.exit(0)\n')
        self.publish_gate()
        (self.wt / 'AGENTS.md').write_text('- check: `bash local.sh && python3 modules/regatta/tests/overlay_refs.py . && '
                                           'python3 modules/helloworld/bin/helloworld check . --ref HEAD`\n')
        self.g('add', '.'); self.g('commit', '-qm', 'two inputs')
        self.env.update(GATE_RC='1', GATE_SLEEP='1', CHECK_PENDING_SECONDS='10')
        self.pending_rows()
        self.out.mkdir(parents=True, exist_ok=True)
        (self.out / '.check-commands.tsv').mkdir()
        p = self.run_check('--ci-pending', '30')
        self.assertNotEqual(p.returncode, 4, p.stdout + p.stderr)
        self.assertNotIn('local inputs passed', (self.out / 'summary').read_text())

    def test_ci_pending_says_its_unrun_commands(self):
        # a command neither CI's line nor the local inputs run is UNRUN before PENDING, as before a green's DONE: the
        # finish runs it by hand either way (R14)
        (self.wt / 'AGENTS.md').write_text('- check: `bash local.sh && bash gate.sh --ref HEAD`\n')
        self.g('add', '.'); self.g('commit', '-qm', 'gate')
        self.env['CHECK_PENDING_SECONDS'] = '10'   # the stubs before the push must fit (the linger case above says why)
        self.pending_rows()
        p = self.run_check('--ci-pending', '30')
        self.assertEqual(p.returncode, 4, p.stdout + p.stderr)
        lines = (self.out / 'summary').read_text().splitlines()
        self.assertEqual(lines[-2], 'UNRUN bash gate.sh --ref HEAD', lines)
        self.assertTrue(lines[-1].startswith('PENDING CI — '), lines)
        # the helper killed after the push: its PENDING says them too
        self.set_state(pr=True, draft=True, kill_helper=True)
        self.env['CHECK_PENDING_SECONDS'] = '30'
        p = self.run_check('--ci-pending', '30')
        self.assertEqual(p.returncode, 4, p.stdout + p.stderr)
        lines = (self.out / 'summary').read_text().splitlines()
        self.assertEqual(lines[-2], 'UNRUN bash gate.sh --ref HEAD', lines)
        self.assertTrue(lines[-1].startswith('PENDING CI — the helper could not answer (exit 137)'), lines)

    def test_ci_pending_helper_killed_while_judging_a_red_is_no_pending(self):
        # a required red read, then the helper killed while it reads the red's jobs: ci-local-passed was withdrawn
        # before those reads, so check exits 75, never the 4 that says a finish may end
        self.publish_gate()
        self.env.update(CHECK_PENDING_SECONDS='60')
        self.set_state(pr=True, draft=True, rows=[['fail', self.JOB + '30'], ['fail', self.JOB + '31']],
                       kill_at_job=str(self.out / 'ci-local-passed'))
        self.pending('--ci-pending', '30', why='the helper could not answer (exit ')

    def test_ci_pending_dirty_retake_that_fails_owes_no_verdict(self):
        # a DIRTY read, then main merged and its plain push refused: no CI runs on that PR, so no verdict is owed (no
        # PENDING), even with no local inputs (every repo but regatta)
        moved = self.main_commit()
        self.set_state(pr=True, dirty=True, main_moves_to=moved, refuse_second_push=True)
        self.env['CHECK_CI_PENDING'] = '1200'
        m = self.ci_module()
        rc, _ = self.run_main(m, minutes='11')
        self.assertNotEqual(rc, m.PENDING)
        self.assertNotIn('PENDING', (self.out / 'summary').read_text() if (self.out / 'summary').exists() else '')
        self.assertFalse((self.out / 'ci-local-passed').exists())

    def test_ci_pending_confidential_runs_its_local_line_whole(self):
        self.confidential()
        self.slow_local(4)
        self.env['CHECK_PENDING_SECONDS'] = '1'
        p = self.run_check('--ci-pending', '30')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn('confidential scope', p.stdout)
        self.assertNotIn('PENDING', p.stdout + (self.out / 'summary').read_text())
        self.assertTrue((self.out / 'summary').read_text().endswith('DONE 1/1\n'))
        self.assertEqual((self.root / 'local').read_text(), 'ran\ndone\n', 'run to its end')
        self.assertFalse(any(e[0] == 'gh' or e[:2] == ['git', 'push'] for e in self.events()))
        # an unreadable registry cannot say whether the repo is confidential: nothing goes to GitHub, nothing runs here
        (self.root / 'local').unlink()
        self.registry.write_text('{')
        p = self.run_check('--ci-pending', '30')
        self.assertEqual(p.returncode, 75, p.stdout + p.stderr)
        self.assertIn('PENDING CI — scope registry does not read', (self.out / 'summary').read_text())
        self.assertFalse((self.root / 'local').exists())
        self.assertFalse(any(e[0] == 'gh' or e[:2] == ['git', 'push'] for e in self.events()))

    def test_ci_pending_usage(self):
        for args in (('--ci-pending', '-1'), ('--ci-pending', 'x'), ('--ci-pending',), ('--local', '--ci-pending', '5'),
                     ('--builder', '--ci-pending', '5'), ('--full', '--ci-pending', '5'), ('--only', 'local.sh', '--ci-pending', '5')):
            with self.subTest(args=args):
                p = self.run_check(*args)
                self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
                self.assertFalse(any(e[:2] == ['git', 'push'] for e in self.events()))
        # --linger: wharf-runs/finish-linger, the live layer first, 30 by default
        linger = lambda: subprocess.run(['bash', str(B / 'check'), '--linger'], env=self.env, text=True,
                                        capture_output=True, timeout=30)
        self.assertEqual(linger().stdout, '30\n')
        cfg = Path(self.env['REGATTA_CONFIG']) / 'wharf-runs'
        cfg.mkdir(parents=True)
        (cfg / 'finish-linger').write_text('45\n')
        self.assertEqual(linger().stdout, '45\n')
        (cfg.parent / 'live/wharf-runs').mkdir(parents=True)
        (cfg.parent / 'live/wharf-runs/finish-linger').write_text('0\n')
        self.assertEqual(linger().stdout, '0\n')
        (cfg.parent / 'live/wharf-runs/finish-linger').write_text('soon\n')
        self.assertEqual(linger().returncode, 2)
        # a note after `#` or `(` is no part of the value; past the limits file's 240 is refused
        (cfg.parent / 'live/wharf-runs/finish-linger').write_text('20 # a quiet week\n')
        self.assertEqual(linger().stdout, '20\n')
        (cfg.parent / 'live/wharf-runs/finish-linger').write_text('25 (the owner, by hand)\n')
        self.assertEqual(linger().stdout, '25\n')
        (cfg.parent / 'live/wharf-runs/finish-linger').write_text('900\n')
        self.assertEqual(linger().returncode, 2)
        (cfg.parent / 'live/wharf-runs/finish-linger').write_text('# a quiet week\n0\n')
        self.assertEqual(linger().stdout, '0\n', 'a line of notes is no value: the next line is')
        # 0 is the flag off: today's road, so the local options take it
        (cfg.parent / 'live/wharf-runs/finish-linger').unlink()
        p = self.run_check('--local-why', 'debug with the CI bound off', '--ci-pending', '0')
        self.assertNotIn('CI options cannot be used', p.stdout + p.stderr)
        p = subprocess.run(['bash', str(B / 'check'), str(self.wt), '--full', '--fresh', '--ci-pending', '0', '--out',
                            str(self.out)], env=self.env, text=True, capture_output=True)
        self.assertNotIn('--ci-pending bounds the CI road', p.stdout + p.stderr)

    def test_skipped_required_is_red(self):
        self.set_state(pr=True, skipped=True)
        p = self.run_check()
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)

    def test_pending_and_missing_contexts_wait(self):
        # Drive the poller's clock in process: pending exit 8 must be accepted and an absent
        # required context cannot turn green. No real minute-long sleeps or two-hour timeout.
        from unittest.mock import patch
        m = self.ci_module()
        self.out.mkdir()
        for state in ({'pending_once': True}, {'missing': True}, {'no_checks': True}):
            self.set_state(pr=True, pushed=True, **state)
            with patch.dict(os.environ, self.env, clear=True):
                ci = m.CI(self.wt, self.out, 2 if state.get('pending_once') else 1, False)
                ci.slug = 'example/checks'
                tick = [0]
                def sleep(seconds): tick[0] += seconds
                clock = types.SimpleNamespace(monotonic=lambda: tick[0], sleep=sleep, strftime=time.strftime, time=time.time)
                with patch.object(m, 'time', clock):
                    if not state.get('pending_once'):
                        with self.assertRaises(m.Unavailable): ci.wait(17, self.g('rev-parse', 'HEAD'), ['mac-tests', 'linux-tests'])
                        self.assertEqual(tick[0], 60)
                    else:
                        self.assertEqual(ci.wait(17, self.g('rev-parse', 'HEAD'), ['mac-tests', 'linux-tests']), 0)
                        self.assertEqual(json.loads(self.state.read_text())['polls'], 2)

    def test_no_checks_waits_through_startup(self):
        from unittest.mock import patch
        m = self.ci_module()
        self.out.mkdir()
        for existing in (False, True):
            with self.subTest(existing=existing):
                self.set_state(pr=existing, pre_green=True, no_checks_polls=2)
                tick = [0]
                def sleep(seconds): tick[0] += seconds
                clock = types.SimpleNamespace(monotonic=lambda: tick[0], sleep=sleep, strftime=time.strftime, time=time.time)
                argv = ['check_ci.py', str(self.wt), str(self.out), '30', '0']
                with patch.dict(os.environ, self.env, clear=True), patch.object(sys, 'argv', argv), \
                     patch.object(m, 'time', clock):
                    self.assertEqual(m.main(), 0)
                self.assertEqual(json.loads(self.state.read_text())['polls'], 3)
                self.assertEqual(tick[0], 60 if existing else 120)
                self.assertTrue((self.out / 'summary').read_text().endswith('DONE 2/2\n'))
                self.assertFalse((self.root / 'local').exists())

    def test_required_failure_never_falls_back(self):
        import importlib.util
        from unittest.mock import patch
        spec = importlib.util.spec_from_file_location('check_ci', B / 'check_ci.py')
        m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
        self.out.mkdir()
        for other in ('other_pending', 'other_missing'):
            with self.subTest(other=other):
                self.set_state(pr=True, pushed=True, red=True, **{other: True})
                tick = [0]
                def sleep(seconds): tick[0] += seconds
                argv = ['check_ci.py', str(self.wt), str(self.out), '1', '0']
                # Patch only this module's clock: patching time.sleep globally also counts
                # subprocess.wait's short process-reaping sleeps as CI polling on a busy Mac.
                clock = types.SimpleNamespace(monotonic=lambda: tick[0], sleep=sleep, strftime=time.strftime, time=time.time)
                with patch.dict(os.environ, self.env, clear=True), patch.object(sys, 'argv', argv), \
                     patch.object(m, 'time', clock):
                    self.assertEqual(m.main(), 1)
                summary = (self.out / 'summary').read_text()
                self.assertIn('FAIL expected [yes] got [no] ***', summary)
                self.assertTrue(summary.endswith('FAILED 0/2 CI checks passed\n'), summary)
                self.assertEqual(tick[0], 0, 'a known failure must not wait for another context')
                self.assertFalse((self.root / 'local').exists())


    # hosted-ci-never-blocks (2026-11-29): a job GitHub never started is no verdict, never a red
    BILLING = ('The job was not started because recent account payments have failed or your spending limit '
               'needs to be increased. Please check the \'Billing & plans\' section in your settings')
    UNSTARTED = dict(id=30, status='completed', conclusion='failure', runner_name=None, runner_id=None,
                     labels=['ubuntu-latest'], steps=[])
    JOB = 'https://github.com/example/checks/actions/runs/9/job/'

    def test_not_started_is_pending(self):
        for road, extra, why in (
                ('annotation', dict(annotations={'30': [dict(message=self.BILLING)]}), 'The job was not started because'),
                ('no steps, no runner', {}, 'the job has no steps and no runner'),
                ('annotations unreadable', dict(annotations_refused=True), 'the job has no steps and no runner')):
            with self.subTest(road=road):
                self.tearDown(); self.doCleanups(); self.setUp()
                self.set_state(pr=True, rows=[['fail', self.JOB + '30']], jobs={'30': self.UNSTARTED}, **extra)
                self.pending(why='hosted CI did not start: mac-tests — %s' % why)
        # a vendor build's too: before checks-ci-only this one no-answer still ran its line here
        self.tearDown(); self.doCleanups(); self.setUp()
        self.set_state(pr=True, rows=[['fail', self.JOB + '30']], jobs={'30': self.UNSTARTED})
        p = self.run_check('--builder')
        self.assertEqual(p.returncode, 75, p.stdout + p.stderr)
        last = (self.out / 'summary').read_text().splitlines()[-1]
        self.assertTrue(last.startswith('PENDING CI — hosted CI did not start: mac-tests'), last)
        self.assertFalse((self.root / 'local').exists())

    def test_not_started_before_push_is_no_red(self):
        # green() reads it on the PR's existing head: no red kept, so a quiet CI after it never reads red either
        self.set_state(pr=True, pre_green=True, rows=[['fail', self.JOB + '30']], jobs={'30': self.UNSTARTED},
                       push_refused=True)
        self.pending()
        self.assertFalse(any(e[:2] == ['git', 'push'] for e in self.events()))

    def test_ran_and_failed_stays_red(self):
        # a job that ran (a step, a runner) and failed is red; beside a never-started one, the pair is red too
        for road, jobs in (('ran', {}), ('one ran, one never started', {'30': self.UNSTARTED}),
                           ('a runner took it', {'30': dict(self.UNSTARTED, runner_name='hosted-7')})):
            with self.subTest(road=road):
                self.tearDown(); self.doCleanups(); self.setUp()
                self.set_state(pr=True, rows=[['fail', self.JOB + '30'], ['fail', self.JOB + '31']], jobs=jobs)
                p = self.run_check()
                self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
                self.assertTrue((self.out / 'summary').read_text().splitlines()[-1].startswith('FAILED'))
                self.assertNotIn('no CI road', p.stdout)
                self.assertFalse((self.root / 'local').exists())

    def test_cancelled_is_never_not_started(self):
        self.set_state(pr=True, rows=[['cancel', self.JOB + '30']], jobs={'30': self.UNSTARTED})
        p = self.run_check()
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertNotIn('no CI road', p.stdout)

    def test_status_run_whose_failed_jobs_never_started(self):
        # a status a workflow posted links its run: unavailable only when each failed job of it never started
        # check-linux's gather posts the status and exits 0 (round 1): its green job beside unstarted suites is no veto,
        # while a job that ran and ended red, timed out or was cancelled keeps the red
        for road, run_jobs, unstarted in (('all unstarted, the poster green', ['30', '32', '33'], True),
                                          ('one ran', ['30', '31'], False),
                                          ('one timed out', ['30', '34'], False), ('one cancelled', ['30', '35'], False)):
            with self.subTest(road=road):
                self.tearDown(); self.doCleanups(); self.setUp()
                ran = dict(status='completed', runner_name='mac-1', steps=[dict(name='Set up job')])
                jobs = {'30': self.UNSTARTED, '32': dict(self.UNSTARTED, id=32),
                        '33': dict(ran, id=33, conclusion='success'), '34': dict(ran, id=34, conclusion='timed_out'),
                        '35': dict(ran, id=35, conclusion='cancelled')}
                self.set_state(pr=True, rows=[['fail', 'https://github.com/example/checks/actions/runs/9']],
                               jobs=jobs, run_jobs={'9': run_jobs},
                               )
                if unstarted:
                    self.pending(why='hosted CI did not start: mac-tests')
                else:
                    self.assertEqual(self.run_check().returncode, 1)
                    self.assertFalse((self.root / 'local').exists())

    def test_a_run_cancelled_whole_is_no_verdict(self):
        # TODO.md's builder-cancelled item: check-linux's run cancelled whole (every suite at once, logs empty), gather
        # green as it posted the failure: no verdict on this tree, PENDING, never FAILED; a cancel beside a job that ran and failed stays that red
        ran = dict(status='completed', runner_name='mac-1', steps=[dict(name='Set up job', conclusion='success')])
        unrun = dict(status='completed', conclusion='cancelled', runner_name='linux-1',
                     steps=[dict(name='Set up job', conclusion='cancelled')])
        jobs = {'36': dict(unrun, id=36), '37': dict(unrun, id=37, steps=[]),
                '33': dict(ran, id=33, conclusion='success'), '31': dict(ran, id=31, conclusion='failure'),
                '38': dict(ran, id=38, conclusion='cancelled'),   # ran, then cut at its timeout-minutes
                '39': dict(ran, id=39, conclusion='cancelled'),   # ran, then cancelled whole by a newer run
                '40': dict(unrun, id=40, name='suite (queue)', run_id=9, run_attempt=2)}   # a rerun cancelled unrun
        notes = {'38': [dict(message='The job running on runner box has exceeded the maximum execution time of 70 '
                                     'minutes.')], '39': [dict(message='The operation was canceled.')]}
        earlier = [dict(ran, id=41, name='suite (queue)', run_id=9, run_attempt=1, conclusion='failure')]
        run = 'https://github.com/example/checks/actions/runs/9'
        for road, run_jobs, rows in (('builder', ['36', '37', '33'], [['fail', run]]),
                                     ('default', ['36', '37', '39', '33'], [['fail', run]]),
                                     ('a job row cancelled', [], [['cancel', self.JOB + '36']]),
                                     ('one failed beside', ['36', '31', '33'], [['fail', run]]),
                                     ('cut at its timeout', [], [['cancel', self.JOB + '38']]),
                                     ('an earlier attempt failed', ['40', '33'], [['fail', run]])):
            with self.subTest(road=road):
                self.tearDown(); self.doCleanups(); self.setUp()
                if road == 'builder':
                    self.builder_contract()
                self.set_state(pr=True, rows=rows, jobs=jobs, run_jobs={'9': run_jobs}, annotations=notes,
                               rerun_refused=True,
                               attempts={'9': earlier + [jobs['40']]})
                p = self.run_check(*(('--builder',) if road == 'builder' else ()))
                summary = (self.out / 'summary').read_text()
                if road in ('one failed beside', 'cut at its timeout', 'an earlier attempt failed'):
                    self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
                    self.assertFalse((self.root / 'local').exists())
                    continue
                self.assertNotIn('FAILED', summary)
                self.assertEqual(p.returncode, 75, p.stdout + p.stderr)
                self.assertTrue(summary.splitlines()[-1].startswith(
                    'PENDING CI — CI run cancelled whole: mac-tests (run 9)'), summary)
                self.assertFalse((self.root / 'local').exists())

    def test_a_cancel_beside_a_job_never_started_is_no_verdict(self):
        # ci-mixed-no-verdict (logbook #915): one context cancelled whole, the other a job GitHub never started, is no
        # red: the never-started road, never FAILED 0/2
        unrun = dict(status='completed', conclusion='cancelled', runner_name='linux-1',
                     steps=[dict(name='Set up job', conclusion='cancelled')])
        self.set_state(pr=True, rows=[['cancel', self.JOB + '36'], ['fail', self.JOB + '30']],
                       jobs={'36': dict(unrun, id=36), '30': self.UNSTARTED})
        p = self.pending(why='hosted CI did not start: linux-tests — the job has no steps and no runner')
        self.assertIn('(beside a run cancelled whole)', p.stdout)
        # a job that ran and failed beside the cancel stays that red
        self.tearDown(); self.doCleanups(); self.setUp()
        ran = dict(status='completed', runner_name='mac-1', conclusion='failure',
                   steps=[dict(name='Set up job', conclusion='success'), dict(name='suite', conclusion='failure')])
        self.set_state(pr=True, rows=[['cancel', self.JOB + '36'], ['fail', self.JOB + '31']],
                       jobs={'36': dict(unrun, id=36), '31': dict(ran, id=31)})
        p = self.run_check()
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertFalse((self.root / 'local').exists())

    def test_unrun_cancels_rerun_once_then_ci_passes(self):
        # A run status (check-linux's gather, with 29 green suites), a job row, and duplicate rows of one run.
        run = 'https://github.com/example/checks/actions/runs/9'
        unrun = dict(id=36, name='suite (a)', run_id=9, run_attempt=1, status='completed',
                     conclusion='cancelled', runner_name='linux-1', steps=[dict(name='Set up job', conclusion='cancelled')])
        for road, rows in (('status', [['fail', run]]), ('job', [['cancel', self.JOB + '36']]),
                            ('duplicate', [['fail', run], ['cancel', self.JOB + '36']]),
                            ('two runs', [['fail', run], ['fail', run + '0']]),
                            ('builder', [['fail', run]]), ('status lags green', [['fail', run]])):
            with self.subTest(road=road):
                self.tearDown(); self.doCleanups(); self.setUp()
                if road == 'builder': self.builder_contract()
                green = {str(100 + i): dict(id=100 + i, status='completed', conclusion='success') for i in range(29)}
                jobs, run_jobs = dict(green, **{'36': unrun}), {'9': ['36', *green]}
                if road == 'two runs':
                    jobs['37'] = dict(unrun, id=37, run_id=90)
                    run_jobs['90'] = ['37']
                self.set_state(pr=True, pushed=True, pre_green=True, rows=rows, jobs=jobs,
                               run_jobs=run_jobs, rerun_outcome='green',
                               # the status lag: jobs green at once, the status a further two reads behind them
                               rerun_stale_reads=0 if road == 'status lags green' else 2,
                               rerun_status_lag=2 if road == 'status lags green' else 0)
                m = self.ci_module()
                if road == 'builder': self.env['CHECK_CI_BUILDER'] = '1'
                rc, tick = self.run_main(m, minutes='4')
                self.assertEqual(rc, 0)
                self.assertGreaterEqual(tick, 120)   # stale red rows waited for, not rerun again or fallen back
                reruns = [e for e in self.events() if e[:3] == ['gh', 'run', 'rerun']]
                self.assertEqual(reruns, [['gh', 'run', 'rerun', r, '--failed', '--repo', 'example/checks']
                                          for r in (['9', '90'] if road == 'two runs' else ['9'])])
                self.assertFalse((self.out / 'ci-unavailable').exists())
                self.assertFalse((self.root / 'local').exists())
                self.assertIn('DONE', (self.out / 'summary').read_text())
                # progress goes to stdout: check_compare reads every summary line as a verdict word
                self.assertNotIn('rerunning failed jobs once', (self.out / 'summary').read_text())

    def test_unrun_cancel_rerun_keeps_its_window_and_verdict(self):
        run = 'https://github.com/example/checks/actions/runs/9'
        unrun = dict(id=36, name='suite (a)', run_id=9, run_attempt=1, status='completed', conclusion='cancelled', steps=[])
        for outcome, want in (('cancelled', 75), ('red', 1), ('stale', 75), ('refused', 75), ('timeout', 75),
                              ('other head', 75)):
            with self.subTest(outcome=outcome):
                self.tearDown(); self.doCleanups(); self.setUp()
                self.set_state(pr=True, pushed=True, rows=[['fail', run]], jobs={'36': unrun}, run_jobs={'9': ['36']},
                               rerun_outcome=outcome if outcome in ('cancelled', 'red') else '',
                               rerun_refused=outcome == 'refused',
                               run_heads={'9': 'f' * 40} if outcome == 'other head' else {})
                m = self.ci_module()
                from unittest.mock import patch
                real = m.CI.gh
                writes = []
                def gh(ci, *args, **kwargs):
                    if args[:2] == ('run', 'rerun'):
                        writes.append(args)
                        if outcome == 'timeout': raise m.Timeout('command could not answer: gh run rerun (timed out)')
                    return real(ci, *args, **kwargs)
                with patch.object(m.CI, 'gh', gh):
                    rc, tick = self.run_main(m, minutes='1' if outcome == 'stale' else '2')
                self.assertEqual(rc, want)
                self.assertEqual(writes, [] if outcome == 'other head' else [('run', 'rerun', '9', '--failed')])
                if outcome == 'other head':
                    self.assertIn('rerun it', (self.out / 'ci-unavailable').read_text())
                if outcome == 'stale':
                    self.assertEqual(tick, 60)   # the rerun never restarts the one-minute wait window
                    self.assertIn('no CI verdict within --ci-wait', (self.out / 'ci-unavailable').read_text())
                elif want == 75:
                    self.assertIn('CI run cancelled whole:', (self.out / 'ci-unavailable').read_text())
                for path in (self.out / 'summary', self.out / 'ci-unavailable'):
                    if path.exists(): self.assertNotIn('fakekey', path.read_text())

    def test_a_verdict_owed_after_a_rerun_cancel_keeps_both_marks(self):
        # the cancel read as a red first and withdrew ci-local-passed; `lander handover` takes no PENDING without it
        run = 'https://github.com/example/checks/actions/runs/9'
        unrun = dict(id=36, name='suite (a)', run_id=9, run_attempt=1, status='completed', conclusion='cancelled', steps=[])
        self.set_state(pr=True, draft=True, rows=[['fail', run]], jobs={'36': unrun}, run_jobs={'9': ['36']},
                       rerun_outcome='')
        self.env.update(CHECK_CI_PENDING='30', CHECK_CI_T0=str(int(time.time())))
        rc, _ = self.run_main(self.ci_module())
        last = (self.out / 'summary').read_text().splitlines()[-1]
        self.assertEqual(rc, 76, last)
        self.assertTrue(last.endswith('is owed'), last)
        self.assertEqual((self.out / 'ci-pushed').read_text().strip(), self.g('rev-parse', 'HEAD'))
        self.assertTrue((self.out / 'ci-local-passed').exists())

    def test_unrun_cancel_rerun_reads_through_a_lagging_jobs_list(self):
        # The run reads attempt 2 before its jobs list does: a stale attempt-1 cancel or a queued attempt-2 job is no
        # verdict, so a real red still says FAILED and an unfinished green rerun is waited for (the landing review)
        run = 'https://github.com/example/checks/actions/runs/9'
        unrun = dict(id=36, name='suite (a)', run_id=9, run_attempt=1, status='completed', conclusion='cancelled', steps=[])
        for outcome, shape, want in (('red', 'stale', 1), ('green', 'queued', 0)):
            with self.subTest(outcome=outcome, shape=shape):
                self.tearDown(); self.doCleanups(); self.setUp()
                self.set_state(pr=True, pushed=True, rows=[['fail', run]], jobs={'36': unrun}, run_jobs={'9': ['36']},
                               rerun_outcome=outcome, rerun_jobs_lag=1, rerun_jobs_lag_shape=shape,
                               rerun_status_lag=2 if outcome == 'green' else 0)
                rc, tick = self.run_main(self.ci_module(), minutes='4')
                self.assertEqual(rc, want)
                self.assertEqual(len([e for e in self.events() if e[:3] == ['gh', 'run', 'rerun']]), 1)
                self.assertFalse((self.root / 'local').exists())

    def test_stale_cancel_links_resolve_distinct_rerun_jobs(self):
        unrun = dict(id=36, name='mac-tests', run_id=9, run_attempt=1,
                     status='completed', conclusion='cancelled', steps=[])
        for outcome, want in (('active', 75), ('success', 0), ('failure', 1), ('cancelled', 75)):
            with self.subTest(outcome=outcome):
                self.tearDown(); self.doCleanups(); self.setUp()
                self.set_state(pr=True, pushed=True, rows=[['cancel', self.JOB + '36']],
                               jobs={'36': unrun}, run_jobs={'9': ['36']}, rerun_replacements={'36': '37'},
                               rerun_active_reads=99 if outcome == 'active' else 2, rerun_outcome=outcome)
                rc, tick = self.run_main(self.ci_module(), minutes='1' if outcome == 'active' else '4')
                self.assertEqual(rc, want)
                self.assertEqual(tick, 60 if outcome == 'active' else 180)
                state = json.loads(self.state.read_text())
                self.assertEqual(state['jobs']['36'], unrun)   # the old job never becomes the replacement
                self.assertEqual(state['rows'], [['cancel', self.JOB + '36']])   # gh keeps the stale URL
                self.assertEqual([e for e in self.events() if e[:3] == ['gh', 'run', 'rerun']],
                                 [['gh', 'run', 'rerun', '9', '--failed', '--repo', 'example/checks']])
                # no verdict writes no summary here (the rerun notice goes to stdout)
                summary = (self.out / 'summary').read_text() if (self.out / 'summary').exists() else ''
                if outcome == 'failure':
                    self.assertIn('FAILED', summary)
                else:
                    self.assertNotIn('FAILED', summary)
                if outcome == 'active':
                    self.assertIn('no CI verdict within --ci-wait', (self.out / 'ci-unavailable').read_text())
                elif outcome == 'cancelled':
                    self.assertIn('CI run cancelled whole:', (self.out / 'ci-unavailable').read_text())

    def test_job_link_rerun_validates_nonrequired_jobs(self):
        unrun = dict(id=36, name='mac-tests', run_id=9, run_attempt=1,
                     status='completed', conclusion='cancelled', steps=[])
        for outcome in ('cancelled', 'failure', 'in_progress', 'unreadable', 'unrun'):
            with self.subTest(outcome=outcome):
                self.tearDown(); self.doCleanups(); self.setUp()
                other = dict(unrun, id=37, name='optional', conclusion=outcome,
                             steps=[dict(name='Set up job', conclusion='success')])
                if outcome == 'in_progress': other.update(status=outcome, conclusion=None)
                if outcome == 'unrun': other.update(conclusion='cancelled', steps=[])
                self.set_state(pr=True, pushed=True, rows=[['cancel', self.JOB + '36']],
                               jobs={'36': unrun, '37': other}, run_jobs={'9': ['36', '37']},
                               run_jobs_refused=outcome == 'unreadable', rerun_outcome='green')
                rc, _ = self.run_main(self.ci_module(), minutes='2')
                self.assertEqual(rc, 0 if outcome == 'unrun' else 75)
                self.assertEqual(sum(e[:3] == ['gh', 'run', 'rerun'] for e in self.events()),
                                 1 if outcome == 'unrun' else 0)
                self.assertTrue(any(e[:2] == ['gh', 'api'] and '/jobs?per_page=100' in e[2]
                                    for e in self.events()))
                if outcome != 'unrun':
                    self.assertIn('CI run cancelled whole:', (self.out / 'ci-unavailable').read_text())

    def test_ran_cancels_or_second_attempts_are_never_rerun(self):
        run = 'https://github.com/example/checks/actions/runs/9'
        unrun = dict(id=36, name='suite (a)', run_id=9, run_attempt=1, status='completed', conclusion='cancelled', steps=[])
        ran = dict(unrun, steps=[dict(name='Set up job', conclusion='success')])
        for road, job, attempt, other in (('person', ran, 1, None), ('mixed', unrun, 1, ran),
                                        ('mixed contexts', unrun, 1, ran),
                                        ('second with stale run', dict(unrun, run_attempt=2), 1, None),
                                        ('second', dict(unrun, run_attempt=2), 2, None)):
            with self.subTest(road=road):
                self.tearDown(); self.doCleanups(); self.setUp()
                jobs = {'36': job}
                if other: jobs['37'] = dict(other, id=37)
                rows, run_jobs = [['fail', run]], {'9': list(jobs)}
                if road == 'mixed contexts':
                    rows.append(['cancel', self.JOB.replace('/9/', '/10/') + '37'])
                    run_jobs['9'] = ['36']
                self.set_state(pr=True, pushed=True, rows=rows, jobs=jobs,
                               run_jobs=run_jobs, run_attempts={'9': attempt})
                rc, _ = self.run_main(self.ci_module())
                self.assertEqual(rc, 75)
                self.assertFalse(any(e[:3] == ['gh', 'run', 'rerun'] for e in self.events()))

    def test_a_cancel_waits_for_the_other_contexts(self):
        # a context cancelled whole is no verdict, but another still running is waited for: its red stays a red
        unrun = dict(status='completed', conclusion='cancelled', steps=[])
        self.set_state(pr=True, pushed=True, rows=[['fail', 'https://github.com/example/checks/actions/runs/9'],
                                                   ['pending', '']],
                       jobs={'36': dict(unrun, id=36)}, run_jobs={'9': ['36']})
        m = self.ci_module()
        rc, tick = self.run_main(m)
        self.assertEqual(rc, 75)
        self.assertIn('no CI verdict within --ci-wait', (self.out / 'ci-unavailable').read_text())
        self.assertGreaterEqual(tick, 45)   # waited out the window, never ended at the first read

    def test_void_cancel_beside_pending_is_cached_across_polls(self):
        # once a 29-suite cancel is judged void beside a pending context, wait() neither repeats its ~29 gh api
        # calls on every minute poll nor flips to FAILED if a later poll's annotations read would be refused
        from unittest.mock import patch
        unrun = dict(status='completed', conclusion='cancelled', runner_name='linux-1',
                     steps=[dict(name='Set up job', conclusion='cancelled')])
        jobs = {str(100 + i): dict(unrun, id=100 + i, name='suite-%d' % i) for i in range(29)}
        notes = {str(100 + i): [dict(message='The operation was canceled.')] for i in range(29)}
        self.set_state(pr=True, pushed=True,
                       rows=[['fail', 'https://github.com/example/checks/actions/runs/9'], ['pending', '']],
                       jobs=jobs, run_jobs={'9': [str(100 + i) for i in range(29)]}, annotations=notes)
        m = self.ci_module()
        real_run = m.CI.run
        api_calls, checks_calls = [0], [0]
        def counting_run(ci_self, *args, **kwargs):
            if args[:2] == ('gh', 'api') and '/check-runs?filter=latest' in args[2]:
                checks_calls[0] += 1
            elif args[:2] == ('gh', 'api') and '--include' not in args:
                api_calls[0] += 1
                if checks_calls[0] >= 3 and '/annotations' in args[2]:
                    raise m.Unavailable('command refused: gh api (exit 1)')
            return real_run(ci_self, *args, **kwargs)
        with patch.object(m.CI, 'run', counting_run):
            rc, tick = self.run_main(m, minutes='4')
        self.assertEqual(rc, 75)
        self.assertEqual(tick, 240)
        self.assertGreaterEqual(checks_calls[0], 4)
        # poll 1 reads the 29 jobs + annotations once; polls 2..N only poll runs/9 via run_going (no repeat of 29 calls)
        self.assertLess(api_calls[0], 45, 'repeated void-cancel reads across polls: %d calls' % api_calls[0])
        self.assertIn('no CI verdict within --ci-wait', (self.out / 'ci-unavailable').read_text())

    def test_deadline_inside_cancelled_whole_stays_unavailable(self):
        # the --ci-wait window ending mid-read inside cancelled_whole (either on poll 1 or a later poll) must leave
        # existing_red False and end PENDING as no verdict, never FAILED CI was red on this tree
        from unittest.mock import patch
        unrun = dict(status='completed', conclusion='cancelled', runner_name='linux-1',
                     steps=[dict(name='Set up job', conclusion='cancelled')])
        jobs = {str(100 + i): dict(unrun, id=100 + i, name='suite-%d' % i) for i in range(29)}
        notes = {str(100 + i): [dict(message='The operation was canceled.')] for i in range(29)}
        for per_call in (1.1, 2.3):
            with self.subTest(per_call=per_call):
                self.tearDown(); self.doCleanups(); self.setUp()
                self.set_state(pr=True, pushed=True,
                               rows=[['fail', 'https://github.com/example/checks/actions/runs/9'], ['pending', '']],
                               jobs=jobs, run_jobs={'9': [str(100 + i) for i in range(29)]}, annotations=notes)
                m = self.ci_module()
                self.out.mkdir(exist_ok=True)
                tick = [0.0]
                def sleep(seconds): tick[0] += seconds
                clock = types.SimpleNamespace(monotonic=lambda: tick[0], sleep=sleep, strftime=time.strftime, time=time.time)
                real_run = m.CI.run
                def slow_run(ci_self, *args, **kwargs):
                    if args[:1] == ('gh',):
                        tick[0] += per_call
                    return real_run(ci_self, *args, **kwargs)
                argv = ['check_ci.py', str(self.wt), str(self.out), '1', '0']
                with patch.dict(os.environ, self.env, clear=True), patch.object(sys, 'argv', argv), \
                     patch.object(m, 'time', clock), patch.object(m, 'CALL_TIMEOUT', 5.0), \
                     patch.object(m.CI, 'run', slow_run):
                    rc = m.main()
                self.assertEqual(rc, 75)
                self.assertIn('no CI verdict within --ci-wait', (self.out / 'ci-unavailable').read_text())
                summary = (self.out / 'summary').read_text() if (self.out / 'summary').exists() else ''
                self.assertNotIn('FAILED', summary)

    def test_a_failed_job_row_is_no_cancel_without_a_read(self):
        # a job's own row that GitHub did not bucket "cancel" is no cancel: cancelled_whole reads nothing for it, so
        # the window ending there cannot drop a real red (the landing review, 2026-12-03)
        m = self.ci_module()
        from unittest.mock import patch
        with patch.dict(os.environ, self.env, clear=True):
            ci = m.CI(str(self.wt), str(self.out), 1, False)
            ci.slug = 'example/checks'
            calls = []
            def deadline(path):
                calls.append(path)
                raise m.Deadline(m.WAIT_EXPIRED)
            with patch.object(ci, '_api', deadline):
                self.assertEqual(ci.cancelled_whole([dict(name='suite', bucket='fail', link=self.JOB + '7')], 'h'), '')
                with self.assertRaises(m.Deadline):
                    ci.cancelled_whole([dict(name='suite', bucket='cancel', link=self.JOB + '7')], 'h')
        self.assertEqual(len(calls), 1)

    def test_a_status_red_cut_before_its_jobs_read_stays_red(self):
        # a status row (check-linux's `fail`) whose run's reads meet the window's end before its jobs read all
        # cancelled may be a suite that failed: the red stands; past that read, a cut-short lookup is no verdict
        m = self.ci_module()
        from unittest.mock import patch
        row = dict(name='ci/circleci: check-linux', bucket='fail', link='https://github.com/example/checks/actions/runs/9')
        with patch.dict(os.environ, self.env, clear=True):
            ci = m.CI(str(self.wt), str(self.out), 1, False)
            ci.slug = 'example/checks'
            def deadline(path):
                raise m.Deadline(m.WAIT_EXPIRED)
            with patch.object(ci, '_api', deadline), self.assertRaises(m.Deadline):
                ci.cancelled_whole([row], 'h')
            self.assertTrue(ci.existing_red)
            ci.existing_red = False
            cancelled = dict(id=5, status='completed', conclusion='cancelled', steps=[dict(name='suite')])
            with patch.object(ci, '_api', lambda path: dict(status='completed')), \
                 patch.object(ci, '_pages', lambda path, key: [cancelled]), \
                 patch.object(ci, 'void_cancel', lambda job: (_ for _ in ()).throw(m.Deadline(m.WAIT_EXPIRED))), \
                 self.assertRaises(m.Deadline):
                ci.cancelled_whole([row], 'h')
            self.assertFalse(ci.existing_red)

    def test_a_red_behind_a_cut_short_read_stays_red(self):
        # the window's end inside one row's or job's read keeps a red behind it that needs no read: a later `fail`
        # row never listed (two rows), or a later job whose step failed (one row, two jobs) (the narrow round)
        m = self.ci_module()
        from unittest.mock import patch
        ran = dict(id=5, status='completed', conclusion='cancelled', runner_name='linux-1',
                   steps=[dict(name='Set up job', conclusion='success'), dict(name='suite', conclusion='cancelled')])
        failed = dict(id=6, status='completed', conclusion='cancelled',
                      steps=[dict(name='suite', conclusion='failure'), dict(name='post', conclusion='cancelled')])
        status = dict(name='ci/circleci: check-linux', bucket='fail', link='https://github.com/example/checks/actions/runs/9')
        job_row = dict(name='check', bucket='cancel', link=self.JOB + '5')
        def cut(*args, **kwargs):
            raise m.Deadline(m.WAIT_EXPIRED)
        with patch.dict(os.environ, self.env, clear=True):
            for road, reds, listing in (('two rows', [job_row, status], [ran]),
                                        ('one row, two jobs', [status], [ran, failed])):
                with self.subTest(road=road):
                    ci = m.CI(str(self.wt), str(self.out), 1, False)
                    ci.slug = 'example/checks'
                    api = lambda path: ran if path.endswith('/jobs/5') else dict(status='completed')
                    with patch.object(ci, '_api', api), patch.object(ci, '_pages', lambda path, key: listing), \
                         patch.object(ci, 'run', cut):
                        if road == 'two rows':
                            with self.assertRaises(m.Deadline):
                                ci.cancelled_whole(reds, 'h')
                            self.assertTrue(ci.existing_red)
                        else:
                            self.assertEqual(ci.cancelled_whole(reds, 'h'), '')   # the failed step, before any read
            # a `cancel` row alone, cut in its annotations read: no red (the build's rule past the listing)
            ci = m.CI(str(self.wt), str(self.out), 1, False)
            ci.slug = 'example/checks'
            with patch.object(ci, '_api', lambda path: ran), patch.object(ci, 'run', cut), \
                 self.assertRaises(m.Deadline):
                ci.cancelled_whole([job_row], 'h')
            self.assertFalse(ci.existing_red)

    def test_a_cancel_after_a_failed_step_is_a_red(self):
        # a job whose step failed and was then cancelled (in an always() step after it) is a red a test made: no
        # annotation read can make it void (the landing review, 2026-12-03)
        m = self.ci_module()
        from unittest.mock import patch
        job = dict(id=7, status='completed', conclusion='cancelled',
                   steps=[dict(name='the suite', conclusion='failure'), dict(name='Post checkout', conclusion='cancelled')])
        with patch.dict(os.environ, self.env, clear=True):
            ci = m.CI(str(self.wt), str(self.out), 1, False)
            ci.slug = 'example/checks'
            calls = []
            with patch.object(ci, 'run', lambda *a, **k: calls.append(a) or '[{"message": "The operation was canceled."}]'):
                self.assertFalse(ci.void_cancel(job))
        self.assertEqual(calls, [])

    def test_queued_probe_beside_void_cancel(self):
        # waiting beside a void cancel must still call queued_too_long so a hosted job stuck with no runner is told
        from unittest.mock import patch
        unrun = dict(status='completed', conclusion='cancelled', steps=[])
        queued = dict(status='queued', runner_name=None, runner_id=None,
                      labels=['ubuntu-latest'], created_at='2026-11-29T00:00:00Z')
        self.set_state(pr=True, pushed=True,
                       rows=[['cancel', self.JOB + '36'], ['pending', self.JOB + '30']],
                       jobs={'36': dict(unrun, id=36), '30': dict(queued, id=30)})
        m = self.ci_module()
        with patch('time.time', lambda: 1795910400.0 + 900.0):
            rc, tick = self.run_main(m, minutes='3')
        self.assertEqual(rc, 75)
        self.assertEqual(tick, 0)
        self.assertIn('hosted CI did not start: linux-tests', (self.out / 'ci-unavailable').read_text())

    def test_status_run_still_going_is_pending(self):
        # gather posts its failure seconds before its own job ends, and a job rerun by hand reopens the run: a red whose
        # run is still going is no verdict yet, waited for like a pending row, never FAILED (the finish review's round 2)
        m = self.ci_module()
        self.set_state(pr=True, pushed=True, rows=[['fail', 'https://github.com/example/checks/actions/runs/9']],
                       jobs={'30': self.UNSTARTED}, run_jobs={'9': ['30']}, run_status={'9': 'in_progress'})
        rc, _ = self.run_main(m)
        self.assertEqual(rc, 75)
        self.assertIn('no CI verdict within --ci-wait', (self.out / 'ci-unavailable').read_text())
        self.assertNotIn('FAILED', (self.out / 'summary').read_text() if (self.out / 'summary').exists() else '')

    def test_timeout_or_deadline_in_job_lookup_stays_unavailable(self):
        # a Timeout or --ci-wait Deadline inside run_going propagates to ci-unavailable (exit 75); one in the job or
        # annotations lookup behind a required red keeps that red, FAILED (round 2, 2026-12-01)
        from unittest.mock import patch
        m = self.ci_module()
        for road, row, exc_kind, rc_want in (
                ('run_going timeout', ['fail', 'https://github.com/example/checks/actions/runs/9'], 'timeout', 75),
                ('run_going deadline', ['fail', 'https://github.com/example/checks/actions/runs/9'], 'deadline', 75),
                ('never_started job timeout', ['fail', self.JOB + '30'], 'timeout', 1),
                ('never_started job deadline', ['fail', self.JOB + '30'], 'deadline', 1),
                ('annotations timeout', ['fail', self.JOB + '30'], 'notes_timeout', 1)):
            with self.subTest(road=road):
                self.tearDown(); self.doCleanups(); self.setUp()
                self.set_state(pr=True, pushed=True, rows=[row], jobs={'30': self.UNSTARTED})
                real_run = m.CI.run
                def fake_run(ci_self, *args, **kwargs):
                    if args[:2] == ('gh', 'api') and ('/actions/' in args[2] or '/annotations' in args[2]):
                        if exc_kind == 'timeout' or (exc_kind == 'notes_timeout' and 'annotations' in args[2]):
                            raise m.Timeout('command could not answer: gh api (timed out)')
                        if exc_kind == 'deadline':
                            raise m.Unavailable(m.WAIT_EXPIRED)
                    return real_run(ci_self, *args, **kwargs)
                with patch.object(m.CI, 'run', fake_run):
                    rc, _ = self.run_main(m)
                self.assertEqual(rc, rc_want)
                summary = (self.out / 'summary').read_text() if (self.out / 'summary').exists() else ''
                if rc_want == 75:
                    self.assertTrue((self.out / 'ci-unavailable').exists())
                    self.assertNotIn('FAILED', summary)
                else:
                    self.assertFalse((self.out / 'ci-unavailable').exists())
                    self.assertIn('CI was red on this tree, then could not answer', summary)

    def test_rerun_never_started_keeps_an_earlier_attempts_red(self):
        # attempt 1 ran and failed; its rerun never started (a billing stop beginning between them): the red stands.
        # Attempt 1 never started either: no verdict, as for a first attempt; history unreadable: the red stands
        m = self.ci_module()
        rerun = dict(self.UNSTARTED, name='suite (a)', run_id=9, run_attempt=2)
        ran = dict(id=29, name='suite (a)', run_id=9, run_attempt=1, status='completed', conclusion='failure',
                   runner_name='hosted-7', steps=[dict(name='Set up job')])
        for road, attempts, rc_want in (('attempt 1 ran', [ran, rerun], 1),
                                        ('attempt 1 never started', [dict(rerun, id=29, run_attempt=1), rerun], 75),
                                        ('a later attempt of another job ran', [dict(ran, name='suite (b)'), rerun], 75),
                                        ('history does not read', None, 1)):
            with self.subTest(road=road):
                self.tearDown(); self.doCleanups(); self.setUp()
                extra = {} if attempts is None else dict(attempts={'9': attempts})
                self.set_state(pr=True, pushed=True, rows=[['fail', self.JOB + '30']], jobs={'30': rerun},
                               annotations={'30': [dict(message=self.BILLING)]}, **extra)
                if attempts is None:
                    from unittest.mock import patch
                    real = m.CI._pages
                    def refuse(ci_self, path, key):
                        if 'filter=all' in path:
                            raise ValueError()
                        return real(ci_self, path, key)
                    with patch.object(m.CI, '_pages', refuse):
                        rc, _ = self.run_main(m)
                else:
                    rc, _ = self.run_main(m)
                self.assertEqual(rc, rc_want)
                self.assertEqual((self.out / 'ci-unavailable').exists(), rc_want == 75)

    def test_an_earlier_run_on_the_head_that_ran_keeps_the_red(self):
        # a later run GitHub never started (a reopen, a draft toggle) hides no earlier run on the same head that ran
        # and failed: the red stands; an earlier one that never started either, or a green between, is no verdict
        # (the landing review's S1, 2026-12-01); a history that does not read keeps the red
        m = self.ci_module()
        later = dict(self.UNSTARTED, name='suite (a)', run_id=9, run_attempt=1)
        hist = lambda *runs: {'mac-tests': [dict(id=40, status='completed', conclusion='failure')] + list(runs)}
        for road, history, jobs, rc_want in (
                ('an earlier check run ran', hist(dict(id=29, status='completed', conclusion='failure')), {}, 1),
                ('an earlier check run never started', hist(dict(id=29, status='completed', conclusion='failure')),
                 {'29': dict(self.UNSTARTED, id=29)}, 75),
                ('a green between them', hist(dict(id=35, status='completed', conclusion='success'),
                                               dict(id=29, status='completed', conclusion='failure')), {}, 75),
                ('an earlier run still going', hist(dict(id=29, status='in_progress', conclusion=None)), {}, 1)):
            with self.subTest(road=road):
                self.tearDown(); self.doCleanups(); self.setUp()
                self.set_state(pr=True, pushed=True, rows=[['fail', self.JOB + '40']],
                               jobs=dict({'40': dict(later, id=40)}, **jobs),
                               annotations={'40': [dict(message=self.BILLING)]}, check_history=history)
                rc, _ = self.run_main(m)
                self.assertEqual(rc, rc_want)
                self.assertEqual((self.out / 'ci-unavailable').exists(), rc_want == 75)

    def test_queued_rerun_keeps_a_red_read_on_this_tree(self):
        # green() read a red on this tree; a rerun of it then sits in the hosted queue past the bound: still FAILED
        m = self.ci_module()
        ci = m.CI(str(self.wt), str(self.out), 1, False)
        ci.existing_red = True
        from unittest.mock import patch
        row = dict(name='mac-tests', bucket='pending', link=self.JOB + '30')
        with patch.object(m.CI, 'never_started', lambda s, r, queued=False: 'queued 11 min with no runner taking it'):
            with self.assertRaises(m.Unavailable):
                ci.queued_too_long([[row]])
        self.assertTrue(ci.existing_red)

    def test_hosted_queue_past_bound_is_unavailable(self):
        # a hosted job queued past the bound with no runner never started; a self-hosted queue, or a running job,
        # is waited for to the end of --ci-wait as before: slow CI is never left for a local pass
        m = self.ci_module()
        queued = dict(id=30, status='queued', conclusion=None, runner_name=None, labels=['ubuntu-latest'],
                      created_at='2026-11-28T00:00:00Z', steps=[])
        for road, job, why in (
                ('hosted, queued', queued, 'hosted CI did not start: mac-tests — queued '),
                ('self-hosted, queued', dict(queued, labels=['self-hosted', 'macOS']), 'no CI verdict within --ci-wait'),
                ('a runner Mac lane, queued', dict(queued, labels=['macOS', 'box']), 'no CI verdict within --ci-wait'),
                ('hosted, running', dict(queued, status='in_progress', runner_name='hosted-7'), 'no CI verdict within --ci-wait'),
                ('hosted, queued a minute', dict(queued, created_at=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())),
                 'no CI verdict within --ci-wait')):
            with self.subTest(road=road):
                self.tearDown(); self.doCleanups(); self.setUp()
                self.set_state(pr=True, pushed=True, rows=[['pending', self.JOB + '30']], jobs={'30': job})
                rc, _ = self.run_main(m)
                self.assertEqual(rc, 75)
                self.assertIn(why, (self.out / 'ci-unavailable').read_text())

    def test_job_not_started_judge(self):
        core = self.ci_module().CI(self.wt, self.out, 1, False)._core()
        j = core.job_not_started
        done = dict(status='completed', conclusion='failure', steps=[], runner_name=None)
        self.assertEqual(j(done), 'the job has no steps and no runner')
        self.assertEqual(j(dict(done, runner_name='r'), [dict(message=self.BILLING)]), self.BILLING[:200])
        self.assertEqual(j(dict(done, runner_name='r')), '')
        self.assertEqual(j(dict(done, steps=[dict(name='Set up job')]), [dict(message=self.BILLING)]), '')
        for concl in ('success', 'cancelled', 'skipped', 'timed_out'):
            self.assertEqual(j(dict(done, conclusion=concl)), '', concl)
        self.assertEqual(j(dict(done, status='queued'), queue_bound=None), '')
        self.assertEqual(j(None), '')
        q = dict(status='queued', runner_name=None, labels=['ubuntu-latest'], created_at='2026-11-29T00:00:00Z')
        at = 1795910400.0   # 2026-11-29T00:00:00Z
        self.assertEqual(j(q, queue_bound=600, now=at + 599), '')
        self.assertEqual(j(q, queue_bound=600, now=at + 660), 'queued 11 min with no runner taking it')
        self.assertEqual(j(dict(q, labels=['self-hosted']), queue_bound=600, now=at + 6000), '')
        self.assertEqual(j(dict(q, created_at='soon'), queue_bound=600, now=at + 6000), '')

    def test_unrun_contract_commands(self):
        # what the contract runs and CI's line never does (the publish gate) is said after a green, exit 3
        (self.wt / 'AGENTS.md').write_text('- check: `bash local.sh && bash gate.sh --ref HEAD`\n')
        self.g('add', '.'); self.g('commit', '-qm', 'gate')
        p = self.run_check()
        self.assertEqual(p.returncode, 3, p.stdout + p.stderr)
        lines = (self.out / 'summary').read_text().splitlines()
        self.assertEqual(lines[-2:], ['UNRUN bash gate.sh --ref HEAD', 'DONE 2/2'])
        self.assertNotIn('UNRUN bash local.sh', lines)


    def test_no_ci_line_uses_local(self):
        (self.wt / '.github/ci/share.sh').unlink()
        self.g('add', '-A'); self.g('commit', '-qm', 'no share')
        p = self.local()
        self.assertIn('no .github/ci/share.sh line', p.stdout)
        self.assertFalse(any(e[0] == 'gh' for e in self.events()))

    def declare(self, text, contract='bash local.sh && bash other.sh'):
        # a repo with no share.sh, its CI line declared in .github/ci/line (ci-line-every-repo)
        (self.wt / '.github/ci/share.sh').unlink()
        (self.wt / '.github/ci/line').write_text(text)
        (self.wt / 'AGENTS.md').write_text('- check: `%s`\n' % contract)
        (self.wt / 'other.sh').write_text('echo ran >> "$LOCAL_MARK.other"\n')
        self.g('add', '-A'); self.g('commit', '-qm', 'declared')

    def test_declared_line_takes_ci(self):
        # the declared command is CI's; the one it leaves out is UNRUN, never silently passed nor run here
        self.declare('# what check.yml runs\n\nbash local.sh\n')
        p = self.run_check()
        self.assertEqual(p.returncode, 3, p.stdout + p.stderr)
        lines = (self.out / 'summary').read_text().splitlines()
        self.assertEqual(lines[-2:], ['UNRUN bash other.sh', 'DONE 2/2'])
        self.assertNotIn('UNRUN bash local.sh', lines)
        self.assertNotIn('no CI road', p.stdout)
        self.assertFalse((self.root / 'local').exists())
        self.assertFalse((self.root / 'local.other').exists())
        self.assertTrue(any(e[:2] == ['git', 'push'] for e in self.events()))

    def test_declared_line_covers_every_command(self):
        self.declare('bash local.sh\n  bash other.sh  \n')
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertNotIn('UNRUN', (self.out / 'summary').read_text())

    def test_declared_line_is_exact(self):
        # a substring or a command the check line lacks covers nothing: said once, and the repo has no CI line
        self.declare('bash local\nbash local.sh --all\n', contract='bash local.sh')
        p = self.local()
        self.assertIn('check: .github/ci/line names `bash local`, no command of the check line; ignored', p.stdout)
        self.assertIn('check: .github/ci/line names `bash local.sh --all`, no command of the check line; ignored', p.stdout)
        self.assertIn('no .github/ci/share.sh line or .github/ci/line to compare', p.stdout)
        self.assertFalse(any(e[0] == 'gh' for e in self.events()))

    def test_declared_line_covers_by_exact_match(self):
        # a declared `bash local.sh --all` covers that command only, never the shorter one it holds
        self.declare('bash local.sh --all\n', contract='bash local.sh && bash local.sh --all')
        p = self.run_check()
        self.assertEqual(p.returncode, 3, p.stdout + p.stderr)
        lines = (self.out / 'summary').read_text().splitlines()
        self.assertIn('UNRUN bash local.sh', lines)
        self.assertNotIn('UNRUN bash local.sh --all', lines)

    def test_builder_takes_declared_line(self):
        # #683's --builder road reads the declaration too: a vendor build in a repo with no share.sh takes CI
        self.declare('bash local.sh\n', contract='bash local.sh')
        p = self.run_check('--builder')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertNotIn('no CI road', p.stdout)
        self.assertFalse((self.root / 'local').exists())
        self.assertTrue(any(e[:2] == ['git', 'push'] for e in self.events()))

    def test_declared_line_unattended_reads_main(self):
        # unattended, the declaration is origin/main's, as the check line is: a branch's own file widens nothing
        self.env['CLAUDE_UNATTENDED'] = 'dispatch'
        self.declare('bash local.sh\n', contract='bash local.sh')
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn('no .github/ci/share.sh line or .github/ci/line to compare', p.stdout)
        self.assertTrue((self.root / 'local').exists())
        self.assertFalse(any(e[0] == 'gh' for e in self.events()))
        # once main holds it, the same branch takes CI
        self.g('update-ref', 'refs/remotes/origin/main', 'HEAD')
        (self.root / 'local').unlink(); self.calls.unlink(missing_ok=True); shutil.rmtree(self.out)
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertNotIn('no CI road', p.stdout)
        self.assertFalse((self.root / 'local').exists())
        self.assertTrue(any(e[:2] == ['git', 'push'] for e in self.events()))


    def test_no_checks_yet_waits(self):
        self.set_state(pr=True, pre_green=True, no_checks_polls=1)
        import importlib.util
        from unittest.mock import patch
        spec = importlib.util.spec_from_file_location('check_ci', B / 'check_ci.py')
        m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
        self.out.mkdir()
        with patch.dict(os.environ, self.env, clear=True):
            ci = m.CI(self.wt, self.out, 2, False)
            ci.slug = 'example/checks'
            tick = [0]
            def sleep(seconds): tick[0] += seconds
            clock = types.SimpleNamespace(monotonic=lambda: tick[0], sleep=sleep, strftime=time.strftime, time=time.time)
            with patch.object(m, 'time', clock):
                self.assertEqual(ci.wait(17, self.g('rev-parse', 'HEAD'), ['mac-tests', 'linux-tests']), 0)
        self.assertEqual(json.loads(self.state.read_text())['polls'], 2)


    def test_new_pr_label_refused_stays_draft(self):
        # gh's label call failing after the PR exists leaves a draft, which automerge never arms
        self.set_state(pr=False, create_label_refused=True)
        self.pending()
        self.assertTrue(json.loads(self.state.read_text())['draft'])
        self.assertFalse(any(e[:3] == ['gh', 'pr', 'ready'] for e in self.events()))


    def test_landed_branch_never_pushed(self):
        self.set_state(pr=False, landed=True)
        self.refused(why='branch already landed: start a new one for new work')
        self.assertFalse(any(e[:2] == ['git', 'push'] or e[:3] == ['gh', 'pr', 'create'] for e in self.events()))


    def round_ci(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('check_ci', B / 'check_ci.py')
        m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
        self.out.mkdir(exist_ok=True)
        return m

    def test_round_or_full_per_ask(self):
        # ci-churn S1: a round unless /finish's marker or --ci-full (CHECK_CI_FULL) says full
        from unittest.mock import patch
        m = self.round_ci()
        with patch.dict(os.environ, {'CHECK_CI_FULL': ''}):
            self.assertTrue(m.CI(self.wt, self.out, 1, False).round)
            gd = Path(self.g('rev-parse', '--absolute-git-dir'))
            (gd / 'claude').mkdir(exist_ok=True); (gd / 'claude/finishing').touch()
            self.assertFalse(m.CI(self.wt, self.out, 1, False).round, "/finish's marker: full")
            old = time.time() - m.FINISHING_TTL - 60
            os.utime(gd / 'claude/finishing', (old, old))
            self.assertTrue(m.CI(self.wt, self.out, 1, False).round, 'a marker past the TTL is an abandoned /finish')
            (gd / 'claude/finishing').unlink()
        with patch.dict(os.environ, {'CHECK_CI_FULL': '1'}):
            self.assertFalse(m.CI(self.wt, self.out, 1, False).round, '--ci-full: full')

    def test_round_reads_its_own_status(self):
        # a round reads `check-linux: round` where the head has it, else the required Linux context; full never does
        m = self.round_ci()
        names = ['mac-tests', m.LINUX_CTX]
        ci = m.CI(self.wt, self.out, 1, False)
        ci.round = True
        with_round = [dict(name='mac-tests'), dict(name=m.ROUND_CTX), dict(name=m.LINUX_CTX)]
        self.assertEqual(ci.judged_names(names, with_round), ['mac-tests', m.ROUND_CTX])
        self.assertEqual(ci.judged_names(names, [dict(name='mac-tests'), dict(name=m.LINUX_CTX)]), names,
                         'an older workflow: its whole-scope verdict stands for the round')
        full_green = [dict(name=m.ROUND_CTX, bucket='fail'), dict(name=m.LINUX_CTX, bucket='pass')]
        self.assertEqual(ci.judged_names(names, full_green), names, 'a full green on the head stands over a round red')
        ci.round = False
        self.assertEqual(ci.judged_names(names, with_round), names, 'full: a round green never counts')

    def test_round_reads_the_macs_lighter_check(self):
        # mac-rounds-lighter: a round that left Mac suites out ran as `check (round)`, which a full ask never reads
        m = self.round_ci()
        names = ['check', m.LINUX_CTX]
        ci = m.CI(self.wt, self.out, 1, False)
        ci.round = True
        light = [dict(name=m.MAC_ROUND_CTX, bucket='pass'), dict(name=m.ROUND_CTX, bucket='pending')]
        self.assertEqual(ci.judged_names(names, light), [m.MAC_ROUND_CTX, m.ROUND_CTX])
        self.assertEqual(ci.judged_names(names, [dict(name='check'), dict(name=m.ROUND_CTX)]), ['check', m.ROUND_CTX],
                         'a round that left nothing out ran as the whole check')
        whole = [dict(name='check', bucket='pass'), dict(name=m.MAC_ROUND_CTX, bucket='cancel')]
        self.assertEqual(ci.judged_names(names, whole), names, 'a green whole check stands over the round it replaced')
        # a whole share on the round's head decides, red or going, as round.py and ci_wake read it (the review's finding 3)
        for own, twin in (('fail', 'pass'), ('pending', 'cancel'), ('pending', 'pass')):
            rows = [dict(name=m.MAC_ROUND_CTX, bucket=twin), dict(name='check', bucket=own), dict(name=m.ROUND_CTX, bucket='pass')]
            self.assertEqual(ci.judged_names(names, rows), ['check', m.ROUND_CTX], (own, twin))
        gone = [dict(name=m.MAC_ROUND_CTX, bucket='pass'), dict(name='check', bucket='cancel')]
        self.assertEqual(ci.judged_names(['check'], gone), [m.MAC_ROUND_CTX], 'a cancelled one judged nothing')
        ci.round = False
        self.assertEqual(ci.judged_names(names, light), names, "a landing's ask waits for `check` itself")
        # .github/ci/round.py finds this very line on main before it lets a round be lighter; the two move together
        planner = B.parents[2] / '.github/ci/round.py'
        if planner.is_file():
            self.assertIn('MAC_ROUND_CTX = "%s"' % m.MAC_ROUND_CTX, planner.read_text())
            self.assertIn('\nMAC_ROUND_CTX = "%s"\n' % m.MAC_ROUND_CTX, (B / 'check_ci.py').read_text())

    def test_a_full_ask_starts_the_whole_mac_share_once(self):
        # the label came off and started nothing: the head has `check (round)` alone, and no event would ask for `check`
        from unittest.mock import patch
        m = self.round_ci()
        head = self.g('rev-parse', 'HEAD')
        link = 'https://github.com/acme/widget/actions/runs/%d/job/5'
        run8 = dict(id=8, status='completed', conclusion='success', run_attempt=1, created_at='2026-12-30T10:00:00Z')
        def run_ask(polls=3, rows=None, runs=None, labels=(), pr_head=head, full=True, settle=0.0, refuse=False,
                    base_date='2026-12-30T09:00:00Z', base_sha=head, merge_state='clean', unlabelled=False,
                    expect=m.Deadline):
            """Run POLLS polls of wait_checks on HEAD; return (writes, polls_done, error, ci)."""
            ci = m.CI(self.wt, self.out, 1, False)
            ci.slug, ci.round, wrote = 'acme/widget', not full, []
            if unlabelled:
                ci.unlabelled_head = head
            ci.patient = lambda f, *a, **k: f(*a, **k)
            ci.same_head = lambda *a: True
            ci.pend_going = lambda got, h: got
            ci._pages = lambda path, key: [dict(run8)] if runs is None else runs
            def api(path):
                if '/branches/' in path:
                    return dict(commit=dict(sha=base_sha, commit=dict(committer=dict(date=base_date))))
                return dict(head=dict(sha=pr_head), base=dict(ref='main'), mergeable_state=merge_state,
                            labels=[dict(name=x) for x in labels])
            ci._api = api
            def gh(*a, **k):
                wrote.append(a)
                if refuse:
                    raise m.Unavailable('refused')
            ci.gh = gh
            done = [0]
            def checks(*a, **k):
                if done[0] >= polls:
                    raise m.Deadline('the polls are up')
                done[0] += 1
                return [dict(name=m.MAC_ROUND_CTX, bucket='pass', link=link % 8)] if rows is None else rows
            ci.checks, ci.wait_pause, ci.next_check = checks, lambda *a: None, lambda *a: 0.0
            ci.queued_too_long = lambda groups: None
            with patch.object(m, 'WHOLE_START_S', settle), self.assertRaises(expect) as err:
                ci.wait_checks(17, head, ['check', m.LINUX_CTX], True)
            return wrote, done[0], str(err.exception), ci
        ask = lambda **kw: run_ask(**kw)[0]
        whole = [('run', 'rerun', '8')]
        self.assertEqual(ask(), whole, 'every job, never --failed, which keeps what the lighter share left out; and once')
        self.assertEqual(ask(runs=[dict(run8, run_attempt=2)]), whole, 'its cancelled jobs were rerun: nothing else asks')
        # Item 2: third refused write ends immediately as Unavailable (not waited out to Deadline)
        wrote, done, why, ci = run_ask(polls=6, refuse=True, expect=m.Unavailable)
        self.assertEqual((wrote, done, ci.no_verdict_end), (whole * 3, 3, True))
        self.assertIn('refused', why)
        light = dict(name=m.MAC_ROUND_CTX, bucket='pass', link=link % 8)
        for why, kw in (('a round asks for no whole share', dict(full=False)), ('the label still on: a round yet', dict(labels=('ci-round',))),
                        ('another head now', dict(pr_head='b' * 40)), ("a push's own run may be coming", dict(settle=60.0)),
                        ('a run still going', dict(runs=[dict(run8, id=9, status='in_progress'), dict(run8)])),
                        ('its own rerun is going: a lost answer', dict(runs=[dict(run8, status='in_progress', run_attempt=2)])),
                        ('the lighter share still going', dict(rows=[dict(light, bucket='pending')])),
                        ('no runs yet on a fresh push', dict(rows=[], runs=[])),
                        ('it has its `check`', dict(rows=[light, dict(name='check', bucket='pending', link=link % 9)]))):
            self.assertEqual(ask(**kw), [], why)
        # Item 2: a later check.yml run hiding `check` ends on poll 1 as Unavailable ("push a new tip")
        wrote, done, why, ci = run_ask(polls=5, runs=[dict(run8, id=9), dict(run8)], expect=m.Unavailable)
        self.assertEqual((wrote, done, ci.no_verdict_end), ([], 1, True))
        self.assertIn('push a new tip', why)
        # Item 3: an unproved base (including a tip not fetched locally) needs a rebase, whatever its date.
        wrote, done, why, ci = run_ask(polls=5, base_sha='c' * 40, base_date='2026-12-30T11:00:00Z', expect=m.Unavailable)
        self.assertEqual((wrote, done, ci.no_verdict_end), ([], 1, True))
        self.assertIn('rebase onto main', why)
        # Item 3: if HEAD already contains main's tip (ancestor), allow even with skewed committer date
        real_head = self.g('rev-parse', 'HEAD')
        ci = m.CI(self.wt, self.out, 1, False)
        ci.slug, ci.round = 'acme/widget', False
        ci._pages = lambda path, key: [dict(run8)]
        ci._api = lambda path: (dict(commit=dict(sha=real_head, commit=dict(committer=dict(date='2099-01-01T00:00:00Z'))))
                                if '/branches/' in path else dict(head=dict(sha=real_head), base=dict(ref='main'), labels=[]))
        self.assertEqual(m.ghpoll.whole_run(ci, 17, real_head, ['check'], [light]), '8')
        # Item 5: no `check (round)` row — cancelled round run is rerun whole; skipped/no-check run asks for a new tip
        self.assertEqual(ask(rows=[], runs=[dict(run8, conclusion='cancelled')]), whole)
        wrote, done, why, ci = run_ask(polls=5, rows=[], runs=[dict(run8, conclusion='skipped')], expect=m.Unavailable)
        self.assertEqual((wrote, done, ci.no_verdict_end), ([], 1, True))
        self.assertIn('push a new tip', why)
        wrote, done, why, ci = run_ask(polls=5, rows=[], runs=[], unlabelled=True, expect=m.Unavailable)
        self.assertEqual((wrote, done, ci.no_verdict_end), ([], 1, True))
        self.assertIn('push a new tip', why)
        # Item 6: two `check (round)` rows (8 first, 10 second) -> takes newest run 10, not first listed
        light10 = dict(name=m.MAC_ROUND_CTX, bucket='pass', link=link % 10)
        self.assertEqual(ask(rows=[light, light10], runs=[dict(run8), dict(run8, id=10)]), [('run', 'rerun', '10')])
        wrote, done, why, ci = run_ask(polls=5, rows=[light, light10], runs=[dict(run8), dict(run8, id=10), dict(run8, id=11)],
                                       expect=m.Unavailable)
        self.assertEqual((wrote, done, ci.no_verdict_end), ([], 1, True))
        self.assertIn('push a new tip', why)

    def test_whole_start_rejects_a_base_that_landed_later_with_an_older_date(self):
        # A committer date says when a commit was made, not when main advanced to it. Rerunning the old merge
        # would miss main's new content even though that date precedes the workflow's creation time.
        from unittest.mock import Mock
        m = self.round_ci()
        head = self.g('rev-parse', 'HEAD')
        self.advance_main()
        base = self.g('rev-parse', 'origin/main')
        ci = m.CI(self.wt, self.out, 1, False)
        ci.slug, ci.round = 'acme/widget', False
        ci._pages = lambda path, key: [dict(id=8, status='completed', conclusion='success',
                                          created_at='2026-12-30T10:00:00Z')]
        ci._api = lambda path: (dict(commit=dict(sha=base, commit=dict(committer=dict(date='2026-12-29T09:00:00Z'))))
                                if '/branches/' in path else dict(head=dict(sha=head), base=dict(ref='main'), labels=[]))
        ci.gh = Mock()
        row = dict(name=m.MAC_ROUND_CTX, bucket='pass', link='https://github.com/acme/widget/actions/runs/8/job/5')
        with self.assertRaisesRegex(m.Unavailable, 'rebase onto main'):
            ci.start_whole(17, head, ['check'], [row], True)
        ci.gh.assert_not_called()
        self.assertTrue(ci.no_verdict_end)

    def test_whole_start_pending_and_dead_end_stay_outside_owed_branch(self):
        # Item 1 & Item 2: --ci-pending never says a head's verdict is owed while `check` has not started, nor on a dead end
        from unittest.mock import patch
        m = self.round_ci()
        head = self.g('rev-parse', 'HEAD')
        link = 'https://github.com/acme/widget/actions/runs/%d/job/5'
        self.out.mkdir(exist_ok=True)
        # Item 1a: full ask unlabelled ci-round on a ready PR while the light run is still queued, then --ci-pending expires
        ci = m.CI(self.wt, self.out, 1, False)
        ci.slug, ci.round, ci.pending = 'acme/widget', False, time.monotonic() + 60
        ci.unlabelled_head = head
        ci.live_ready_head = head
        ci.claim_ask(head, 17)
        ci.mark_entered(head)
        ci.local_all_passed = True
        ci.mark_inputs_passed({}, [])
        self.assertFalse((self.out / 'ci-local-passed').exists(), 'killed session must not read ci-local-passed before check starts')
        self.assertFalse(ci.verdict_owed(), 'ci-asked is released when no whole check started')
        ci.check = lambda: (_ for _ in ()).throw(m.Deadline(m.WAIT_EXPIRED))
        self.assertEqual(m.settle(ci), m.NO_ANSWER, 'not PENDING (76): whole share never started')
        self.assertIn('whole Mac share was not started', (self.out / 'ci-unavailable').read_text())
        # Item 1b: once start_whole succeeds, whole_unstarted clears, ci-local-passed is written, and --ci-pending IS owed
        ci.whole_starts.clear(); ci.whole_started.clear()
        ci.mark_entered(head)
        ci.local_all_passed = True
        ci.mark_inputs_passed({}, [])
        self.assertFalse((self.out / 'ci-local-passed').exists())
        ci._pages = lambda path, key: [dict(id=8, status='completed', conclusion='success', created_at='2026-12-30T10:00:00Z')]
        ci._api = lambda path: (dict(commit=dict(sha=head, commit=dict(committer=dict(date='2026-12-30T09:00:00Z'))))
                                if '/branches/' in path else dict(head=dict(sha=head), base=dict(ref='main'), labels=[]))
        ci.gh = lambda *a, **k: ''
        ci.start_whole(17, head, ['check'], [dict(name=m.MAC_ROUND_CTX, bucket='pass', link=link % 8)], True)
        self.assertFalse(ci.whole_unstarted)
        self.assertTrue((self.out / 'ci-local-passed').exists(), 'after start_whole succeeds, ci-local-passed is written')
        self.assertTrue(ci.verdict_owed())
        self.assertEqual(m.settle(ci), m.PENDING)
        # Item 1c: even without unlabelled_head (prior session removed ci-round), seeing check (round) withdraws ci-local-passed
        ci2 = m.CI(self.wt, self.out, 1, False)
        ci2.slug, ci2.round, ci2.pending = 'acme/widget', False, time.monotonic() + 60
        ci2.mark_entered(head)
        ci2.local_all_passed = True
        ci2.mark_inputs_passed({}, [])
        self.assertTrue((self.out / 'ci-local-passed').exists())
        ci2.start_whole(17, head, ['check'], [dict(name=m.MAC_ROUND_CTX, bucket='pending', link=link % 8)], False)
        self.assertTrue(ci2.whole_unstarted)
        self.assertFalse((self.out / 'ci-local-passed').exists())
        # Item 2: dead end from start_whole ends outside --ci-pending owed branch even after local inputs passed
        ci3 = m.CI(self.wt, self.out, 1, False)
        ci3.slug, ci3.round, ci3.pending = 'acme/widget', False, time.monotonic() + 60
        ci3.mark_entered(head)
        ci3.local_all_passed = True
        ci3.mark_inputs_passed({}, [])
        ci3._pages = lambda path, key: [dict(id=9, status='completed', conclusion='skipped', created_at='2026-12-30T10:00:00Z'),
                                        dict(id=8, status='completed', conclusion='success', created_at='2026-12-30T10:00:00Z')]
        ci3._api = lambda path: dict(head=dict(sha=head), base=dict(ref='main'), labels=[])
        def run_dead():
            ci3.start_whole(17, head, ['check'], [dict(name=m.MAC_ROUND_CTX, bucket='pass', link=link % 8)], True)
        ci3.check = run_dead
        self.assertEqual(m.settle(ci3), m.NO_ANSWER)
        self.assertFalse((self.out / 'ci-local-passed').exists())
        self.assertIn('push a new tip', (self.out / 'ci-unavailable').read_text())

    def test_rerun_cancelled_counts_from_first_check_attempt(self):
        # Item 4: a landing check started by start_whole is attempt 2 (attempt 1 was `check (round)`), so an unrun cancel
        # on attempt 2 IS rerun once, whereas attempt 3 or attempt 2 after an attempt-1 `check` is refused
        m = self.round_ci()
        head = 'a' * 40
        row = dict(name='check', bucket='cancel', link='https://github.com/acme/widget/actions/runs/8/job/20')
        def run_case(attempt, all_attempt_jobs):
            ci = m.CI(self.wt, self.out, 1, False)
            ci.slug, wrote = 'acme/widget', []
            unrun = dict(id=20, name='check', status='completed', conclusion='cancelled', run_attempt=attempt, steps=[], runner_name=None, runner_id=None)
            ci.cancel_jobs[ci._red_key(head, row)] = [unrun]
            ci._api = lambda path: dict(id=8, head_sha=head, status='completed', run_attempt=attempt)
            def pages(path, key):
                return all_attempt_jobs if 'filter=all' in path else [unrun]
            ci._pages = pages
            ci.gh = lambda *a, **k: wrote.append(a)
            return ci.rerun_cancelled([row], head), wrote
        # Attempt 1 was `check (round)`, attempt 2 is first `check` -> rerun allowed
        ok, wrote = run_case(2, [dict(name='check (round)', run_attempt=1), dict(name='check', run_attempt=2)])
        self.assertEqual((ok, wrote), (True, [('run', 'rerun', '8', '--failed')]))
        # Attempt 3 after attempt 2 was `check` -> refused
        ok, wrote = run_case(3, [dict(name='check (round)', run_attempt=1), dict(name='check', run_attempt=2), dict(name='check', run_attempt=3)])
        self.assertEqual((ok, wrote), (False, []))
        # Attempt 2 after attempt 1 was already `check` -> refused
        ok, wrote = run_case(2, [dict(name='check', run_attempt=1), dict(name='check', run_attempt=2)])
        self.assertEqual((ok, wrote), (False, []))

    def test_two_whole_mac_shares_on_one_head(self):
        # an unsure removal runs beside the push's own share: neither is stopped, and the head is green once both are
        m = self.round_ci()
        ci = m.CI(self.wt, self.out, 1, False)
        ci.round, ci.patient, ci.same_head = False, lambda f, *a, **k: f(*a, **k), lambda *a: True
        ci.pend_going, ci.wait_pause, ci.next_check = lambda got, h: got, lambda *a: None, lambda *a: 0.0
        ci.queued_too_long, ci._void_reds = lambda groups: None, lambda reds, head: ''
        ci.head_glance = lambda *a: True
        def end(*buckets):
            polls = [[dict(name='check', bucket=b, link='') for b in pair] for pair in buckets]
            ci.checks = lambda *a, **k: polls.pop(0)
            return ci.wait_checks(17, 'a' * 40, ['check'], False), len(polls)
        self.assertEqual(end(('pass', 'pending'), ('pass', 'pass')), (0, 0))
        self.assertEqual(end(('pass', 'pending'), ('pass', 'fail')), (1, 0), 'a red of either is a red')

    def test_round_labels_before_its_push_and_full_takes_it_off(self):
        self.env.pop('CHECK_CI_FULL')
        p = self.run_check('--ci')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        ev = self.events()
        add = next(i for i, e in enumerate(ev) if e[:6] == ['gh', 'pr', 'edit', '17', '--add-label', 'ci-round'])
        push = next(i for i, e in enumerate(ev) if e[:2] == ['git', 'push'])
        self.assertLess(add, push, 'the label is on before the push its trigger reads it for')
        # the next ask is a finish's: the label comes off before its push
        (self.wt / 'more').write_text('more\n'); self.g('add', '.'); self.g('commit', '-qm', 'more')
        self.calls.unlink()
        self.env['CHECK_CI_FULL'] = '1'
        p = self.run_check('--ci')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        ev = self.events()
        off = next((i for i, e in enumerate(ev) if e[:6] == ['gh', 'pr', 'edit', '17', '--remove-label', 'ci-round']), None)
        self.assertIsNotNone(off, '\n'.join(map(str, ev)) + json.dumps(json.loads(self.state.read_text()).get('labels')))
        push = next(i for i, e in enumerate(ev) if e[:2] == ['git', 'push'])
        self.assertLess(off, push)
        self.assertFalse(any(e[:6] == ['gh', 'pr', 'edit', '17', '--add-label', 'ci-round'] for e in ev))

    def test_required_contexts_from_origin_main(self):
        # a branch that narrows its own protection file does not narrow what its green means
        import importlib.util
        spec = importlib.util.spec_from_file_location('check_ci', B / 'check_ci.py')
        m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
        self.protection.write_text(json.dumps({'required_status_checks': {'checks': [{'context': 'mac-tests'}]}}))
        self.g('add', '.'); self.g('commit', '-qm', 'narrow')
        self.out.mkdir()
        ci = m.CI(self.wt, self.out, 1, False)
        self.assertEqual(ci.required(), ['mac-tests', 'linux-tests'])


    def test_signal_ends_helper(self):
        import signal, time
        self.set_state(pr=True, slow=True)
        p = subprocess.Popen(['bash', str(B / 'check'), str(self.wt), '--ci', '--out', str(self.out)],
                             env=self.env, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        for _ in range(600):
            if any(e[:2] == ['gh', 'api'] and '/check-runs?filter=latest' in e[2] for e in self.events()): break
            time.sleep(0.1)
        p.send_signal(signal.SIGTERM)
        out, err = p.communicate(timeout=60)
        self.assertEqual(p.returncode, 143, out + err)
        self.assertTrue((self.out / 'summary').read_text().endswith('INTERRUPTED 0/0 by SIGTERM\n'))
        time.sleep(1)
        ps = subprocess.run(['pgrep', '-f', 'check_ci.py ' + str(self.wt)], capture_output=True, text=True)
        self.assertEqual(ps.stdout.strip(), '', 'the helper outlived its check')


    def test_rest_reply_counts_precede_limit_refusal_and_leave_other_roads_alone(self):
        from unittest.mock import patch
        m = self.ci_module()
        seen = []
        core = types.SimpleNamespace(gh_call_record=lambda *a: seen.append(a))
        ci = m.CI(self.wt, self.out, 1, False)
        ci.common = core
        path = 'repos/example/checks/branches/topic/secret?head=private'
        args = ('gh', 'api', path, '--method', 'GET', '--include')
        reset = int(time.time()) + 1800
        for status, rc in ((200, 0), (304, 1), (403, 1)):
            raw = ('HTTP/2.0 %d\nX-RateLimit-Reset: %d\nX-RateLimit-Resource: core\n'
                   'X-RateLimit-Used: 5000\nX-RateLimit-Remaining: 0\n\n{}' % (status, reset))
            proc = types.SimpleNamespace(returncode=rc, communicate=lambda **kw: (raw, ''))
            with patch.object(m.subprocess, 'Popen', return_value=proc):
                if status == 403:
                    with self.assertRaises(m.RateLimited):
                        ci._run_once(*args, ok=(0, 1), raw=True)
                else:
                    ci._run_once(*args, ok=(0, 1), raw=True)
            self.assertEqual(len(seen), (200, 304, 403).index(status) + 1)
            self.assertEqual(seen[-1], (status, path, m.ghpoll.headers(raw.split('\n\n')[0])))
        m.ghpoll.record_reply(('gh', 'pr', 'view'), raw, lambda: core)
        m.ghpoll.record_reply(('gh', 'api', path), raw, lambda: core)
        m.ghpoll.record_reply(args, 'no headers', lambda: core)
        m.ghpoll.record_reply(args, raw, lambda: None)  # older core
        self.assertEqual(len(seen), 3)
        core.gh_call_record = lambda *a: (_ for _ in ()).throw(OSError('unwritable'))
        m.ghpoll.record_reply(args, raw, lambda: core)

    def ci_module(self):
        # loaded under the case's environment: its knobs (CHECK_CI_*) are read once, at load, and a
        # caller's shell that exported one must not reach the cases
        import importlib.util
        from unittest.mock import patch
        spec = importlib.util.spec_from_file_location('check_ci', B / 'check_ci.py')
        m = importlib.util.module_from_spec(spec)
        # Keep the refusal/conflict cases on their original fixed clock schedule. Adaptive request counts and
        # verdict latency are exercised separately with production defaults in test_ci_wait_budget.py.
        env = {k: x for k, x in self.env.items() if (k, x) not in (
            ('CHECK_CI_BACKOFF', '0.05'), ('CHECK_CI_POLL', '0.05'))}
        env.update(CHECK_CI_POLL='60', CHECK_CI_STATUS_PROBE='0', CHECK_CI_JITTER='0')
        with patch.dict(os.environ, env, clear=True):
            spec.loader.exec_module(m)
        return m

    def run_main(self, m, minutes='1', merge='0', *, call_timeout=5.0):
        """check_ci.main() on a fake clock: pauses count, real gh stand-ins answer (or time out for real)."""
        from unittest.mock import patch
        self.out.mkdir(exist_ok=True)
        tick = [0]
        def sleep(seconds): tick[0] += seconds
        clock = types.SimpleNamespace(monotonic=lambda: tick[0], sleep=sleep, strftime=time.strftime, time=time.time)
        argv = ['check_ci.py', str(self.wt), str(self.out), minutes, merge]
        with patch.dict(os.environ, self.env, clear=True), patch.object(sys, 'argv', argv), \
             patch.object(m, 'time', clock), patch.object(m, 'CALL_TIMEOUT', call_timeout):
            rc = m.main()
        return rc, tick[0]

    def test_timeout_once_then_green_through_ci(self):
        # #648's landing: one gh call over its timeout fell back to a 4 h 30 min local line
        # 10 s a call: room for a loaded runner's stand-ins, while the slow poll sleeps 60
        self.env.update(CHECK_CI_CALL_TIMEOUT='10', CHECK_CI_BACKOFF='0.2')
        self.set_state(pr=True, slow_polls=1)
        p = self.run_check('--ci')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn('did not answer; trying again', p.stdout)
        self.assertNotIn('no CI road', p.stdout)
        self.assertTrue((self.out / 'summary').read_text().endswith('DONE 2/2\n'))
        self.assertEqual(json.loads(self.state.read_text())['polls'], 2)
        self.assertFalse((self.root / 'local').exists())

    def test_never_answers_is_no_verdict_after_ci_wait(self):
        m = self.ci_module()
        self.set_state(pr=True, slow_from=1)
        rc, waited = self.run_main(m)
        self.assertEqual(rc, 75)
        self.assertEqual(waited, 60, 'the pauses (15, 30, then the 15 s left) end at --ci-wait')
        self.assertEqual((self.out / 'ci-unavailable').read_text(), 'no CI verdict within --ci-wait\n')
        self.assertGreaterEqual(json.loads(self.state.read_text())['polls'], 3)
        self.assertFalse((self.root / 'local').exists())

    def test_refused_reads_end_pending(self):
        # off the road (a read before check()'s gates) only a timeout is tried again: a refused gh is no answer, now
        from unittest.mock import patch
        m = self.ci_module()
        self.out.mkdir()
        self.set_state(pr=True, pushed=True, checks_error=True)
        tick = [0]
        def sleep(seconds): tick[0] += seconds
        clock = types.SimpleNamespace(monotonic=lambda: tick[0], sleep=sleep, strftime=time.strftime, time=time.time)
        with patch.dict(os.environ, self.env, clear=True), patch.object(m, 'time', clock):
            ci = m.CI(self.wt, self.out, 1, False)
            ci.slug = 'example/checks'
            with self.assertRaises(m.Unavailable) as e:
                ci.wait(17, self.g('rev-parse', 'HEAD'), ['mac-tests', 'linux-tests'])
        # a 503 with no JSON is a refusal, its exit code named: final, never waited on
        self.assertNotIsInstance(e.exception, m.Timeout)
        self.assertEqual(str(e.exception), 'command refused: gh api (exit 1, server error)')
        self.assertEqual(tick[0], 0)
        # and through check, on the road: a few tries for a blip, then PENDING, never the line here
        self.set_state(pr=True, offline=True)
        p = self.pending('--ci', why='command refused: gh api (exit 1)')
        self.assertEqual(p.stdout.count('trying again'), m.REFUSED_TRIES, p.stdout)

    def test_red_then_timeout_stays_red(self):
        m = self.ci_module()
        self.set_state(pr=True, pre_green=True, red=True, slow_from=2)
        rc, waited = self.run_main(m)
        self.assertEqual(rc, 1)
        summary = (self.out / 'summary').read_text()
        self.assertTrue(summary.endswith('FAILED CI was red on this tree, then could not answer '
                                         '(no CI verdict within --ci-wait)\n'), summary)
        self.assertFalse((self.out / 'ci-unavailable').exists())
        self.assertFalse((self.root / 'local').exists())

    def test_rerun_green_clears_an_earlier_red(self):
        # green() read a red; the jobs were rerun and wait() read them green: a later quiet CI is no red
        m = self.ci_module()
        self.out.mkdir()
        self.set_state(pr=True, pushed=True)
        from unittest.mock import patch
        with patch.dict(os.environ, self.env, clear=True):
            ci = m.CI(self.wt, self.out, 1, False)
            ci.slug = 'example/checks'
            ci.existing_red = True
            self.assertEqual(ci.wait(17, self.g('rev-parse', 'HEAD'), ['mac-tests', 'linux-tests'], finish=False), 0)
        self.assertFalse(ci.existing_red)

    def test_pending_rerun_keeps_an_earlier_red(self):
        # a rerun read pending is no verdict: the red green() read stays, whatever times out after
        from unittest.mock import patch
        m = self.ci_module()
        self.out.mkdir()
        self.set_state(pr=True, pushed=True, pending_once=True, slow_from=2)
        tick = [0]
        def sleep(seconds): tick[0] += seconds
        clock = types.SimpleNamespace(monotonic=lambda: tick[0], sleep=sleep, strftime=time.strftime, time=time.time)
        with patch.dict(os.environ, self.env, clear=True), patch.object(m, 'time', clock), \
             patch.object(m, 'CALL_TIMEOUT', 5.0):
            ci = m.CI(self.wt, self.out, 1, False)
            ci.slug = 'example/checks'
            ci.existing_red = True
            with self.assertRaises(m.Unavailable):
                ci.wait(17, self.g('rev-parse', 'HEAD'), ['mac-tests', 'linux-tests'], finish=False)
        self.assertTrue(ci.existing_red)

    def test_confirming_read_keeps_the_wait_window(self):
        # complete() clears the deadline after a green; the head check confirming it still retries
        # inside wait()'s window, not one measured from check()'s start
        m = self.ci_module()
        tick = [100]
        def sleep(seconds): tick[0] += seconds
        clock = types.SimpleNamespace(monotonic=lambda: tick[0], sleep=sleep, strftime=time.strftime, time=time.time)
        from unittest.mock import patch
        ci = m.CI(self.wt, self.out, 1, False)
        ci.started, ci.deadline, ci.window_end = 0, None, 150
        answers = iter([m.Timeout('command could not answer'), True])
        def call():
            a = next(answers)
            if isinstance(a, Exception): raise a
            return a
        with patch.object(m, 'time', clock):
            self.assertTrue(ci.patient(call))
        self.assertEqual(tick[0], 115)

    def test_ci_pending_setup_calls_use_the_remaining_window(self):
        from unittest.mock import patch
        m = self.ci_module()
        ci = m.CI(self.wt, self.out, 1, False)
        ci.on_road, ci.pending = True, 100.05
        with patch.dict(os.environ, self.env, clear=True), \
             patch.object(m, 'time', types.SimpleNamespace(monotonic=lambda: 100)):
            with self.assertRaises(m.Timeout):
                ci.run(sys.executable, '-c', 'import time; time.sleep(1)')

    def test_ci_pending_rehead_uses_the_remaining_window(self):
        from unittest.mock import patch
        m = self.ci_module()
        ci = m.CI(self.wt, self.out, 1, False)
        ci.on_road = True
        for pending, deadline, window, expected in ((99, None, None, None), (100.25, None, None, .25),
                                                    (110, 100.1, 105, .1), (None, None, None, 120)):
            with self.subTest(pending=pending, deadline=deadline):
                ci.pending, ci.deadline, ci.window_end = pending, deadline, window
                with patch.object(m, 'time', types.SimpleNamespace(monotonic=lambda: 100)), \
                     patch.object(m.subprocess, 'run') as run:
                    ci.rehead()
                if expected is None:
                    run.assert_not_called()
                else:
                    run.assert_called_once()
                    self.assertAlmostEqual(run.call_args.kwargs['timeout'], expected)

    def main_adds_gate(self):
        self.g('checkout', '-q', 'main')
        self.publish_gate()
        self.g('update-ref', 'refs/remotes/origin/main', 'HEAD')
        self.g('checkout', '-q', 'claude/test/check-ci')

    def test_ci_pending_merge_refreshes_its_inputs(self):
        self.main_adds_gate()
        # main's newly added input joins the list once main is merged, and its red stands whatever CI then says
        self.env.update(GATE_RC='1', CHECK_PENDING_SECONDS='30')
        self.pending_rows()
        p = self.run_check('--ci-pending', '30')
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertTrue((self.root / 'gate').exists(), p.stdout)
        self.assertIn('python3 modules/helloworld/bin/helloworld check . --ref HEAD',
                      (self.out / 'ci-local-commands').read_text())
        self.assertNotIn('PENDING', p.stdout)
        self.assertIn('FAILED a local input failed (python3 modules/helloworld/bin/helloworld', p.stdout)

    def retake_refreshes_inputs(self, curated):
        from unittest.mock import patch
        self.main_adds_gate()
        m = self.ci_module()
        self.out.mkdir()
        with patch.dict(os.environ, self.env, clear=True):
            ci = m.CI(self.wt, self.out, 1, False)
            ci.pending = time.monotonic() + 60
            ci.on_road, ci.slug = True, 'example/checks'
            ci.local_head = self.g('rev-parse', 'HEAD')
            ci.mark('ci-local-commands', '')
            pr = dict(number=17, body=m.CURATED if curated else '')
            with patch.object(ci, 'owns', return_value=''), patch.object(ci, 'hold'), \
                 patch.object(ci, 'waited', return_value=0) as waited:
                self.assertEqual(ci.retake(pr, ci.local_head, ['mac-tests'], 'DIRTY'), 0)
            commands = waited.call_args.args[-1]
            self.assertEqual(commands, ['python3 modules/helloworld/bin/helloworld check . --ref HEAD'])
            self.assertEqual((self.out / 'ci-local-commands').read_text().splitlines(), commands)

    def test_ci_pending_rebase_refreshes_local_inputs(self):
        self.retake_refreshes_inputs(curated=True)

    def test_ci_pending_retake_merge_refreshes_local_inputs(self):
        self.retake_refreshes_inputs(curated=False)

    def post_push_hold_refused(self, gate_rc):
        self.publish_gate()
        self.env.update(GATE_RC=str(gate_rc), CHECK_PENDING_SECONDS='20')
        self.pending_rows(hold_refused_after_push=True)
        p = self.run_check('--ci-pending', '30')
        self.assertEqual(p.returncode, 1 if gate_rc else 4, p.stdout + p.stderr)
        self.assertTrue(json.loads(self.state.read_text())['pushed'])
        self.assertTrue((self.root / 'gate').exists())
        self.assertFalse((self.root / 'local').exists(), 'no local line stands behind a refused publication')
        self.assertNotIn('no CI road', p.stdout)
        last = (self.out / 'summary').read_text().splitlines()[-1]
        self.assertTrue(last.startswith('FAILED' if gate_rc else 'PENDING CI'), last)
        self.assertEqual((self.out / 'ci-pushed').read_text().strip(), self.g('rev-parse', 'HEAD'))
        self.assertEqual((self.out / 'ci-local-passed').exists(), not gate_rc)

    def test_ci_pending_post_push_hold_refusal_waits_for_inputs(self):
        self.post_push_hold_refused(0)

    def test_ci_pending_post_push_hold_refusal_keeps_local_red(self):
        self.post_push_hold_refused(1)

    def test_ci_pending_expired_setup_never_starts_a_call(self):
        from unittest.mock import patch
        m = self.ci_module()
        ci = m.CI(self.wt, self.out, 1, False)
        ci.pending = 99
        marker = self.root / 'expired-call'
        with patch.dict(os.environ, self.env, clear=True), \
             patch.object(m, 'time', types.SimpleNamespace(monotonic=lambda: 100)):
            # Eligibility and the confidential fence still run before CI is established.
            self.assertEqual(ci.run(sys.executable, '-c', 'print("preflight")'), 'preflight')
            ci.on_road = True
            with self.assertRaises(m.Deadline):
                ci.run(sys.executable, '-c', 'from pathlib import Path; import sys; Path(sys.argv[1]).touch()',
                       str(marker))
        self.assertFalse(marker.exists())

    def test_ci_pending_final_head_read_respects_spent_windows(self):
        from unittest.mock import patch
        m = self.ci_module()
        self.out.mkdir()
        head = self.g('rev-parse', 'HEAD')
        for pending, window in ((99, 101), (110, 99)):
            with self.subTest(pending=pending, window=window), patch.dict(os.environ, self.env, clear=True):
                ci = m.CI(self.wt, self.out, 1, False)
                ci.on_road, ci.pending, ci.slug = True, 101, 'example/checks'

                def green(*args, **kwargs):
                    ci.ci_passed = 1
                    ci.pending, ci.deadline, ci.window_end = pending, window, window
                    return 0

                clock = types.SimpleNamespace(monotonic=lambda: 100, strftime=time.strftime)
                with patch.object(ci, 'wait', side_effect=green), patch.object(m, 'time', clock), \
                     patch.object(ci, 'same_head', wraps=ci.same_head) as confirm:
                    with self.assertRaises(m.Deadline):
                        ci.complete(17, head, ['mac-tests'], [])
                confirm.assert_called_once()
                self.assertIsNone(ci.deadline, 'the fold cleared the active wait deadline')
                self.assertEqual(self.events(), [], 'the expired verification must not launch gh or git')
                self.assertNotIn('DONE', (self.out / 'summary').read_text() if (self.out / 'summary').exists() else '')

    def pending_recovery(self, curated, conflict=True):
        from unittest.mock import patch
        self.advance_main(conflict=conflict)
        m = self.ci_module()
        self.out.mkdir()
        before = self.g('rev-parse', 'HEAD')
        tick = [100]
        clock = types.SimpleNamespace(monotonic=lambda: tick[0], strftime=time.strftime)
        with patch.dict(os.environ, self.env, clear=True), patch.object(m, 'time', clock):
            ci = m.CI(self.wt, self.out, 1, False)
            ci.on_road, ci.pending, ci.local_head = True, 160, before
            run_git = ci.git

            def expire_after_conflict(*args, **kwargs):
                try:
                    return run_git(*args, **kwargs)
                finally:
                    if args[:1] == ('merge',) or '--no-autostash' in args:
                        tick[0] = 200

            with patch.object(ci, 'git', side_effect=expire_after_conflict), \
                 patch.object(ci, '_core', return_value=None), patch.object(ci, 'owns', return_value=''), \
                 patch.object(ci, 'hold'), patch.object(ci, 'ask_ci'), patch.object(m.planmerge, 'settle', return_value=False):
                if conflict:
                    rc = (ci.retake(dict(number=17, body=m.CURATED), before, [], 'DIRTY') if curated else
                          ci.merge_origin_main(None))
                    self.assertEqual(rc, 1)
                else:
                    with self.assertRaises(m.Deadline):
                        ci.retake(dict(number=17, body=m.CURATED), before, [], 'DIRTY')
        self.assertEqual(self.g('rev-parse', 'HEAD'), before)
        self.assertEqual(self.g('status', '--porcelain'), '')
        self.assertFalse((self.wt / '.git/MERGE_HEAD').exists())
        self.assertFalse((self.wt / '.git/rebase-merge').exists())

    def test_ci_pending_expiration_preserves_merge_abort(self):
        self.pending_recovery(curated=False)

    def test_ci_pending_expiration_preserves_rebase_abort(self):
        self.pending_recovery(curated=True)

    def test_ci_pending_expiration_undoes_a_rebase_before_push(self):
        self.pending_recovery(curated=True, conflict=False)

    def test_ci_pending_expiration_undoes_a_rebase_before_contract_refresh(self):
        self.env['CLAUDE_UNATTENDED'] = 'dispatch'
        self.pending_recovery(curated=True, conflict=False)
        self.assertFalse(any(e[:2] == ['git', 'push'] for e in self.events()))

    def pending_before_operation(self, curated):
        from unittest.mock import patch
        self.advance_main()
        m = self.ci_module()
        self.out.mkdir()
        before = self.g('rev-parse', 'HEAD')
        tick = [100]
        clock = types.SimpleNamespace(monotonic=lambda: tick[0], strftime=time.strftime)
        with patch.dict(os.environ, self.env, clear=True), patch.object(m, 'time', clock):
            ci = m.CI(self.wt, self.out, 1, False)
            ci.on_road, ci.pending, ci.local_head = True, 160, before
            run_git = ci.git

            def expire_before_merge(*args, **kwargs):
                result = run_git(*args, **kwargs)
                if args == ('rev-parse', 'origin/main'):
                    tick[0] = 200
                return result

            def hold(*args):
                tick[0] = 200

            with patch.object(ci, 'git', side_effect=expire_before_merge), \
                 patch.object(ci, '_core', return_value=None), patch.object(ci, 'owns', return_value=''), \
                 patch.object(ci, 'hold', side_effect=hold), patch.object(m.planmerge, 'settle', return_value=False):
                with self.assertRaises(m.Deadline):
                    if curated:
                        ci.retake(dict(number=17, body=m.CURATED), before, [], 'DIRTY')
                    else:
                        ci.merge_origin_main(None)
        self.assertEqual(self.g('rev-parse', 'HEAD'), before)
        self.assertEqual(self.g('status', '--porcelain'), '')
        self.assertFalse(any(e[0] == 'git' and ('merge' in e[1:] or 'rebase' in e[1:]) for e in self.events()))
        self.assertFalse((self.out / 'summary').exists(), 'no operation ran, so no conflict or failed abort')

    def test_ci_pending_expiration_before_merge_is_no_conflict(self):
        self.pending_before_operation(curated=False)

    def test_ci_pending_expiration_before_rebase_is_no_conflict(self):
        self.pending_before_operation(curated=True)

    def test_no_room_runs_no_local_line(self):
        # a repo with no CI road, on a host over its memory limits
        self.env['HEADROOM_SAMPLE'] = '1 0 0'
        (self.wt / '.github/ci/share.sh').unlink()
        self.g('add', '-A'); self.g('commit', '-qm', 'no share')
        p = self.run_check('--ci')
        self.assertEqual(p.returncode, 75, p.stdout + p.stderr)
        why = 'no .github/ci/share.sh line or .github/ci/line to compare'
        self.assertIn('check: no CI road (%s), and this host has no room (1 %% free, under 10 %%' % why, p.stdout)
        self.assertIn('; nothing ran', p.stdout)
        last = (self.out / 'summary').read_text().splitlines()[-1]
        self.assertTrue(last.startswith('INTERRUPTED 0/0 by no room — no CI road (%s)' % why), last)
        self.assertFalse((self.root / 'local').exists())
        # --local asks for the line in so many words: no headroom asked
        p = self.run_check('--local')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertTrue((self.root / 'local').exists())
    # check-fallback-load (2026-11-30): a host whose CPU is over CHECK_FALLBACK_LOAD per core runs no local line
    def test_busy_cpu_runs_no_local_line(self):
        (self.wt / '.github/ci/share.sh').unlink()
        self.g('add', '-A'); self.g('commit', '-qm', 'no share')
        self.env['CHECK_LOADAVG'] = '11.4 4'
        p = self.run_check('--ci')
        self.assertEqual(p.returncode, 75, p.stdout + p.stderr)
        self.assertIn('and this host has no room (load 11.4 on 4 cores, over 1.5 per core); nothing ran', p.stdout)
        last = (self.out / 'summary').read_text().splitlines()[-1]
        self.assertTrue(last.startswith('INTERRUPTED 0/0 by no room'), last)
        self.assertFalse((self.root / 'local').exists())
        # a host's own ratio, a load under the line and a reading that tells nothing each run it, and so does a
        # headroom that cannot tell
        for env in (dict(CHECK_FALLBACK_LOAD='4'), dict(CHECK_LOADAVG='6 4'), dict(CHECK_LOADAVG='not a reading'),
                    dict(CHECK_LOADAVG='0.5 4', HEADROOM_SAMPLE='unreadable')):
            with self.subTest(env=env):
                (self.root / 'local').unlink(missing_ok=True)
                old, self.env = self.env, dict(self.env, **env)
                self.local('--ci')
                self.env = old
    def test_busy_cpu_never_meets_local_only(self):
        self.env['CHECK_LOADAVG'] = '99 1'
        p = self.run_check('--local-why', 'reproduce a CPU-sensitive failure')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertTrue((self.root / 'local').exists())

    def test_guarded_repo_uses_local(self):
        self.registry.write_text(json.dumps({'guarded': [self.wt.name]}))
        p = self.local()
        self.assertIn('confidential scope', p.stdout)
        self.assertFalse(any(e[0] == 'gh' for e in self.events()))
        # main's whole-line declaration opens a confidential scope, never the guarded list
        self.main_declares('bash local.sh\n')
        (self.root / 'local').unlink(); self.calls.unlink(missing_ok=True)
        self.assertIn('(confidential scope)', self.local().stdout)
        self.assertFalse(any(e[0] == 'gh' for e in self.events()))

    # ci-fallback-why (2026-11-27): ci-unavailable names the call and its exit code, or a bug's type and line
    def test_refused_push_names_the_call_and_no_more(self):
        self.set_state(pr=True, push_refused=True)
        p = self.pending('--ci', why='command refused: git push (exit 1): ')
        why = (self.out / 'ci-unavailable').read_text()
        self.assertEqual(why, 'command refused: git push (exit 1)\n')
        # the refused remote echoed the token on stderr: no reason carries it, a URL or the head pushed
        for text in (why, p.stdout, (self.out / 'summary').read_text()):
            self.assertNotIn('fakekey', text)
            self.assertNotIn('github.com', text)
            self.assertNotIn(self.g('rev-parse', 'HEAD'), text)

    def test_call_words_stop_at_the_first_argument(self):
        m = self.ci_module()
        for args, words in ((('gh', 'pr', 'create', '--draft'), 'gh pr create'),
                            (('gh', 'api', 'repos/example/checks/branches/main/protection'), 'gh api'),
                            (('gh', 'pr', 'view', '17'), 'gh pr view'),
                            (('git', 'push', 'origin', 'abc:refs/heads/x'), 'git push'),
                            (('git', 'show', 'origin/main:AGENTS.md'), 'git show'),
                            (('/usr/bin/git', '-C', '/x', 'fetch'), 'git'),
                            (('gh', 'https://example.invalid/x?token=abc'), 'gh')):
            with self.subTest(args=args):
                self.assertEqual(m.ghpoll.call_words(args), words)

    def test_internal_error_names_its_type_and_line(self):
        # a bug is no outage: its type and the line of ours that raised it, never "did not read"
        from unittest.mock import patch
        m = self.ci_module()
        line = next(i for i, l in enumerate((B / 'check_ci.py').read_text().splitlines(), 1)
                    if 'args = ["pr", "edit", str(pr["number"])' in l)
        with patch.object(m.CI, 'find_pr', lambda ci, branch: {'isDraft': True, 'body': 'x https://example.invalid/'}):
            rc, _ = self.run_main(m)
        self.assertEqual(rc, 75)
        self.assertEqual((self.out / 'ci-unavailable').read_text(),
                         'internal error: KeyError at check_ci.py:%d in hold\n' % line)

    def test_unreadable_list_names_the_call(self):
        from unittest.mock import patch
        m = self.ci_module()
        self.out.mkdir()
        with patch.dict(os.environ, self.env, clear=True):
            ci = m.CI(self.wt, self.out, 1, False)
            ci.slug = 'example/checks'
            with patch.object(m.CI, 'gh', lambda ci, *a, **k: 'not JSON'), self.assertRaises(m.Unavailable) as e:
                ci.data('pr', 'list', '--head', 'claude/test/check-ci', '--json', 'number')
        self.assertEqual(str(e.exception), 'CI response did not read: gh pr list')

    def test_timeout_names_the_call(self):
        from unittest.mock import patch
        m = self.ci_module()
        self.out.mkdir()
        self.set_state(pr=True, pushed=True, slow=True)
        with patch.dict(os.environ, self.env, clear=True), patch.object(m, 'CALL_TIMEOUT', 1.0):
            ci = m.CI(self.wt, self.out, 1, False)
            ci.slug = 'example/checks'
            with self.assertRaises(m.Timeout) as e:
                ci.checks(17)
        self.assertEqual(str(e.exception), 'command could not answer: gh api (timed out)')

    # a confidential scope's repo whose PR CI runs its whole check line (the owner, 2026-11-27: "ci yes")
    def main_declares(self, line, agents=None, workflow=None, share=False):
        """main (origin/main too) gains LINE as .github/ci/line, its AGENTS.md and workflow when given, and the branch
        is rebased onto it, so no merge of main is due."""
        self.g('checkout', '-q', 'main')
        if line is not None:
            (self.wt / '.github/ci/line').write_text(line)
        if agents is not None:
            (self.wt / 'AGENTS.md').write_text(agents)
        if workflow is not None:
            (self.wt / '.github/workflows/check.yml').write_text(workflow)
        if not share:
            (self.wt / '.github/ci/share.sh').unlink(missing_ok=True)
        self.g('add', '-A'); self.g('commit', '-qm', 'main declares its CI line')
        self.g('update-ref', 'refs/remotes/origin/main', 'HEAD')
        self.g('checkout', '-q', 'claude/test/check-ci')
        self.g('rebase', '-q', 'origin/main')
        self.set_state(pr=True)

    def confidential(self):
        self.registry.write_text(json.dumps({'scopes': {'closed': {'repos': [str(self.wt)], 'confidential': True}}}))

    def test_confidential_whose_main_covers_its_line_takes_ci(self):
        self.confidential()
        self.main_declares('# what check.yml runs\nbash local.sh\n\nbash other.sh\n')
        p = self.run_check('--ci')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("main's PR CI runs its whole check line", p.stdout)
        self.assertNotIn('no CI road', p.stdout)
        self.assertTrue((self.out / 'summary').read_text().endswith('DONE 2/2\n'))
        self.assertFalse((self.root / 'local').exists())
        self.assertIn(['git', 'push', 'origin', self.g('rev-parse', 'HEAD') + ':refs/heads/claude/test/check-ci'], self.events())

    def test_confidential_reads_main_by_its_full_ref(self):
        # a local branch named origin/main is never the main judged: the remote-tracking ref is
        self.confidential()
        self.main_declares('bash local.sh\n')
        self.g('branch', 'origin/main', 'HEAD~2')   # the base, which holds no .github/ci/line
        p = self.run_check('--ci')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertNotIn('no CI road', p.stdout)

    def test_confidential_local_says_no_ci(self):
        self.confidential()
        self.main_declares('bash local.sh\n')
        p = self.run_check('--local-why', 'debug the confidential check')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertNotIn("main's PR CI runs", p.stdout)
        self.assertTrue((self.root / 'local').exists())

    def test_refused_checks_name_their_exit_code_and_fixed_shape_without_echoing_stderr(self):
        from unittest.mock import patch
        m = self.ci_module()
        self.out.mkdir()
        cases = (
            ('HTTP 503 https://secret.example.invalid/private', 'command refused: gh api (exit 1, server error)'),
            ('GraphQL: Something went wrong while executing your query', 'command refused: gh api (exit 1, server error)'),
            ('gh: API rate limit exceeded for acct (HTTP 403)', 'command refused: gh api (exit 1, rate limit)'),
            ('HTTP 429 Too Many Requests', 'command refused: gh api (exit 1, rate limit)'),
            ('gh: To get started with GitHub CLI, please run:  gh auth login', 'command refused: gh api (exit 1, auth)'),
            ('HTTP 401: Bad credentials', 'command refused: gh api (exit 1, auth, HTTP 401)'),
            ('HTTP 403: Resource not accessible by personal access token', 'command refused: gh api (exit 1, auth, HTTP 403)'),
            ('error connecting to api.github.com', 'command refused: gh api (exit 1, network)'),
            ('gh: token expired for api.github.com', 'command refused: gh api (exit 1, auth)'),
            ('gh: revoked access token', 'command refused: gh api (exit 1, auth)'),
            ('unclassified failure at https://secret.example.invalid/private', 'command refused: gh api (exit 1)'),
            ('unclassified failure at https://secret.example.invalid/pull/503', 'command refused: gh api (exit 1)'),
            ('unclassified failure at https://secret.example.invalid/pull/403', 'command refused: gh api (exit 1)'),
            ('unclassified failure at https://secret.example.invalid/pull/429', 'command refused: gh api (exit 1)'),
            ('unclassified token note at https://secret.example.invalid/private', 'command refused: gh api (exit 1)'),
            ("failed to get token: invalid character 'x' looking for beginning of value", 'command refused: gh api (exit 1)'),
            ('could not parse token: invalid JSON', 'command refused: gh api (exit 1)'),
        )
        for stderr_msg, want in cases:
            with self.subTest(stderr_msg=stderr_msg):
                self.set_state(pr=True, pushed=True, checks_error=True, checks_stderr=stderr_msg)
                with patch.dict(os.environ, self.env, clear=True):
                    ci = m.CI(self.wt, self.out, 1, False)
                    ci.slug = 'example/checks'
                    with self.assertRaises(m.Unavailable) as e:
                        ci.checks(17)
                got = str(e.exception)
                self.assertEqual(got, want)
                self.assertNotIn(self.env['GH_TOKEN'], got)
                self.assertNotIn('secret.example.invalid', got)
        # non-gh commands keep their plain exit-code wording even when stderr mentions HTTP 403 or rate limit
        self.assertEqual(m.refused_why(('git', 'push', 'origin', 'HEAD'), 128, 'HTTP 403 rate limit secret'),
                         'command refused: git push (exit 128)')
        # and through check --builder, the fixed shape reaches PENDING CI without echoing stderr; a rate limit or a
        # 5xx is waited out until the window ends (vendor-ci-wait: 3 s stand in for its minutes), then names its cause
        self.builder_contract()
        self.env.update(CHECK_CI_BACKOFF='0', CHECK_CI_RATE_BACKOFF='0', CHECK_CI_RATE_PAUSE_MAX='0', CHECK_CI_WAIT_S='3')
        for stderr_msg, shape in (('gh: not logged into any GitHub hosts', 'auth'),
                                  ('You have exceeded a secondary rate limit (HTTP 403)\nX-RateLimit-Reset: 0', 'rate limit'),
                                  ('HTTP 502 Bad Gateway', 'server error')):
            self.set_state(pr=True, checks_error=True, checks_stderr=stderr_msg)
            p = self.run_check('--builder')
            self.assertEqual(p.returncode, 75, p.stdout + p.stderr)
            summary = (self.out / 'summary').read_text()
            self.assertIn('PENDING CI — command refused: gh api (exit 1, %s)' % shape, summary)
            self.assertNotIn(self.env['GH_TOKEN'], p.stdout + p.stderr + summary)

    def test_follows_a_workflow_with_a_non_ascii_name(self):
        self.confidential()
        self.main_declares('bash local.sh\n', workflow='on: [push]\njobs: {}\n')
        self.g('checkout', '-q', 'main')
        (self.wt / '.github/workflows/pr\u00fcfung.yml').write_text('on: [pull_request]\njobs: {}\n')
        self.g('add', '-A'); self.g('commit', '-qm', 'a PR workflow')
        self.g('update-ref', 'refs/remotes/origin/main', 'HEAD')
        self.g('checkout', '-q', 'claude/test/check-ci'); self.g('rebase', '-q', 'origin/main')
        self.set_state(pr=True)
        p = self.run_check('--ci')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertNotIn('no CI road', p.stdout)

    def test_confidential_follows_a_linked_agents_md(self):
        self.confidential()
        self.g('checkout', '-q', 'main')
        (self.wt / 'CLAUDE.md').write_text((self.wt / 'AGENTS.md').read_text())
        (self.wt / 'AGENTS.md').unlink()
        (self.wt / 'AGENTS.md').symlink_to('CLAUDE.md')
        self.g('add', '-A'); self.g('commit', '-qm', 'AGENTS.md links CLAUDE.md')
        self.g('checkout', '-q', 'claude/test/check-ci')
        self.main_declares('bash local.sh\n')
        p = self.run_check('--ci')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertNotIn('no CI road', p.stdout)

    def test_confidential_without_main_covering_its_line_stays_local(self):
        uncovered = "main's .github/ci/line does not cover its whole check line"
        why = {'branch only': uncovered, 'part of the line': uncovered,
               'no PR workflow on main': 'main holds no pull_request workflow',
               'prose line': "main's AGENTS.md has no check command line"}
        roads = {
            # the branch's own declaration never widens main's
            'branch only': lambda: (self.main_declares(None), (self.wt / '.github/ci').mkdir(exist_ok=True),
                                    (self.wt / '.github/ci/line').write_text('bash local.sh\n'),
                                    self.g('add', '-A'), self.g('commit', '-qm', 'branch declares')),
            'part of the line': lambda: (self.main_declares('bash local.sh\n', agents='- check: `bash local.sh && bash local.sh --all`\n'),
                                         (self.wt / 'AGENTS.md').write_text('- check: `bash local.sh`\n'),
                                         self.g('add', '-A'), self.g('commit', '-qm', 'branch narrows its line')),
            'no PR workflow on main': lambda: (self.main_declares('bash local.sh\n', workflow='on: [push]\njobs: {}\n'),
                                               (self.wt / '.github/workflows/check.yml').write_text('on: [pull_request]\njobs: {}\n'),
                                               self.g('add', '-A'), self.g('commit', '-qm', 'branch adds a PR workflow')),
            'prose line': lambda: (self.main_declares('bash local.sh\n', agents='- check: run bash local.sh\n'),
                                   (self.wt / 'AGENTS.md').write_text('- check: `bash local.sh`\n'),
                                   self.g('add', '-A'), self.g('commit', '-qm', 'branch has a command line')),
        }
        for road, make in roads.items():
            with self.subTest(road=road):
                self.tearDown(); self.doCleanups(); self.setUp()
                self.confidential()
                make()
                self.set_state(pr=True)
                p = self.local()
                self.assertIn('(confidential scope, and %s)' % why[road], p.stdout)
                self.assertFalse(any(e[0] == 'gh' or e[:2] == ['git', 'fetch'] for e in self.events()))



    def test_pending_merge_out_of_time_is_no_red(self):
        # S1's landing review: under --ci-pending the merge's call is capped at the window, so a merge that only ran
        # out of time is aborted and read as no answer, never FAILED "merge of origin/main conflicted"
        from unittest.mock import patch
        self.advance_main()
        self.set_state(pr=True)
        self.env['CHECK_CI_PENDING'] = '600'
        m = self.ci_module()
        real = m.CI.run
        def run(ci_self, *args, **kw):
            if args[:3] == ('git', 'merge', '--no-edit'):
                raise m.Timeout('command could not answer: git merge (timed out)')
            return real(ci_self, *args, **kw)
        with patch.object(m.CI, 'run', run):
            rc, _ = self.run_main(m, minutes='2', merge='1')
        summary = (self.out / 'summary').read_text() if (self.out / 'summary').exists() else ''
        self.assertNotEqual(rc, 1, summary)
        self.assertNotIn('conflicted', summary)
        self.assertNotIn('FAILED', summary)

    def test_pending_merge_killed_mid_way_is_inspect_the_worktree(self):
        # a git the timeout SIGKILLs leaves a stale index.lock (or a merge already committed): no answer would let the
        # fallback run over that tree, so it is FAILED "inspect the worktree" (S1's landing review, a live kill probe)
        from unittest.mock import patch
        for state in ('lock', 'committed'):
            with self.subTest(state=state):
                self.tearDown(); self.doCleanups(); self.setUp()
                self.advance_main()
                self.set_state(pr=True)
                self.env['CHECK_CI_PENDING'] = '600'
                m = self.ci_module()
                real = m.CI.run
                wt = self.wt
                def run(ci_self, *args, **kw):
                    if args[:3] == ('git', 'merge', '--no-edit'):
                        if state == 'lock':
                            gd = subprocess.run(['git', '-C', str(wt), 'rev-parse', '--absolute-git-dir'],
                                                capture_output=True, text=True).stdout.strip()
                            Path(gd, 'index.lock').write_text('')
                        else:
                            subprocess.run(['git', '-C', str(wt), 'commit', '-q', '--allow-empty', '-m', 'half'],
                                           capture_output=True)
                        raise m.Timeout('command could not answer: git merge (timed out)')
                    return real(ci_self, *args, **kw)
                with patch.object(m.CI, 'run', run):
                    rc, _ = self.run_main(m, minutes='2', merge='1')
                summary = (self.out / 'summary').read_text() if (self.out / 'summary').exists() else ''
                self.assertEqual(rc, 1, summary)
                self.assertIn('could not be aborted; inspect the worktree', summary)

    def test_pending_cancel_judgement_cut_is_no_pending(self):
        # S1's landing review: a cancelled required row whose void-cancel judgement the window cuts is no verdict
        # owed, so main() keeps PENDING off it as check's kill road does (red_judging)
        from unittest.mock import patch
        self.set_state(pr=True, rows=[['cancel', 'https://github.com/example/checks/actions/runs/9'], ['pending', '']])
        self.env['CHECK_CI_PENDING'] = '600'
        m = self.ci_module()
        def api(ci_self, *a, **k):
            raise m.Deadline(m.WAIT_EXPIRED)
        with patch.object(m.CI, '_api', api):
            rc, _ = self.run_main(m, minutes='2')
        summary = (self.out / 'summary').read_text() if (self.out / 'summary').exists() else ''
        self.assertNotEqual(rc, 76, summary)
        self.assertNotIn('PENDING CI', summary)

    def test_rest_checks_statuses_buckets_and_links(self):
        from unittest.mock import patch
        m = self.ci_module()
        ci = m.CI(self.wt, self.out, 1, False)
        ci.slug = 'example/checks'
        outcomes = [('success', 'pass'), ('failure', 'fail'), ('timed_out', 'fail'),
                    ('action_required', 'fail'), ('cancelled', 'cancel'), ('skipped', 'skipping'),
                    ('neutral', 'skipping'), ('stale', 'pending'), ('startup_failure', 'pending'), (None, 'pending')]
        runs = [dict(name=str(i), status='completed', conclusion=conclusion,
                     details_url='https://example.invalid/run/%s' % i) for i, (conclusion, _) in enumerate(outcomes)]
        runs.append(dict(name='queued', status='queued', conclusion='success', details_url=''))
        statuses = [dict(context='status-' + s, state=s, target_url='https://example.invalid/status')
                    for s in ('success', 'failure', 'error', 'pending')]
        def read(*args, **kwargs):
            path = args[2]
            body = dict(check_runs=runs) if '/check-runs?' in path else dict(statuses=statuses)
            return subprocess.CompletedProcess(args, 0, 'HTTP/2.0 200 OK\r\n\r\n' + json.dumps(body), '')
        with patch.object(ci, 'run', read):
            rows = ci.checks(17, head='abc')
        self.assertEqual([r['bucket'] for r in rows], [v for _, v in outcomes] +
                         ['pending', 'pass', 'fail', 'fail', 'pending'])
        self.assertEqual(rows[0]['link'], 'https://example.invalid/run/0')
        self.assertEqual(rows[-1]['link'], 'https://example.invalid/status')

    def test_rest_conditional_pages_keep_body_link_and_head_identity(self):
        from unittest.mock import patch
        m = self.ci_module()
        ci = m.CI(self.wt, self.out, 1, False)
        ci.slug = 'example/checks'
        calls = []
        def read(*args, **kwargs):
            calls.append(args)
            path = args[2]
            tag = '"%s"' % path
            if '--header' in args:
                self.assertEqual(args[-1], 'If-None-Match: ' + tag)
                return subprocess.CompletedProcess(args, 1, 'HTTP/2.0 304 Not Modified\r\n\r\n', '')
            page2 = path.endswith('page=2')
            if '/check-runs?' in path:
                body = dict(check_runs=[dict(name='second' if page2 else 'first', status='completed',
                                            conclusion='success', details_url='')])
                link = '' if page2 else 'Link: <https://api.github.com/next>; rel="next"\r\n'
            else:
                body, link = dict(statuses=[]), ''
            return subprocess.CompletedProcess(args, 0, 'HTTP/2.0 200 OK\r\nETag: ' + tag + '\r\n' +
                                               link + '\r\n' + json.dumps(body), '')
        with patch.object(ci, 'run', read):
            first = ci.checks(17, head='abc')
            self.assertEqual(ci.checks(17, head='abc'), first)
            self.assertEqual(ci.checks(17, head='def'), first)
        self.assertEqual([r['name'] for r in first], ['first', 'second'])
        self.assertEqual(len(calls), 9)
        self.assertTrue(all('--header' in a for a in calls[3:6]))
        self.assertTrue(all('--header' not in a for a in calls[6:]))

    def test_rest_304_without_cache_and_incomplete_pages_refuse(self):
        from unittest.mock import patch
        m = self.ci_module()
        for body in ('HTTP/2.0 304 Not Modified\n\n', 'HTTP/2.0 200 OK\n\n{}',
                     'HTTP/2.0 200 OK\n\n{"check_runs":[null]}',
                     'HTTP/2.0 200 OK\nLink: <https://example.invalid/next>; rel="next"\n\n{"check_runs":[]}'):
            with self.subTest(body=body):
                ci = m.CI(self.wt, self.out, 1, False)
                ci.slug = 'example/checks'
                with patch.object(ci, 'run', lambda *a, **k: subprocess.CompletedProcess(a, 0, body, '')):
                    with self.assertRaises(m.Unavailable):
                        ci.checks(17, head='abc')

    @staticmethod
    def fake_popen(m, *responses):
        from unittest.mock import patch
        it = iter(responses)
        def spawn(args, **kwargs):
            r = next(it) if len(responses) > 1 else responses[0]
            return types.SimpleNamespace(pid=1, returncode=r.returncode, poll=lambda: r.returncode,
                                         communicate=lambda timeout=None: (r.stdout, r.stderr))
        return patch.object(m.subprocess, 'Popen', side_effect=spawn)

    def test_rest_304_at_exhausted_budget_is_still_usable(self):
        m = self.ci_module()
        ci = m.CI(self.wt, self.out, 1, False)
        ci.slug = 'example/checks'
        first = subprocess.CompletedProcess([], 0, 'HTTP/2.0 200 OK\nETag: "pr"\n\n{"state":"open"}', '')
        unchanged = subprocess.CompletedProcess([], 1,
            'HTTP/2.0 304 Not Modified\nX-RateLimit-Limit: 5000\nX-RateLimit-Remaining: 0\n'
            'X-RateLimit-Reset: 1000\n\n', 'gh: Not Modified (HTTP 304)')
        with self.fake_popen(m, first, unchanged) as run:
            self.assertEqual(ci.rest('pulls/17'), dict(state='open'))
            self.assertEqual(ci.rest('pulls/17'), dict(state='open'))
        self.assertFalse(ci.rate_waited)
        self.assertEqual(ci.polls.pause(600), 300.0)
        self.assertEqual(ci.polls.pause(999), 1.0, 'never past the reset')
        self.assertEqual(ci.polls.pause(999, 100), 101.0, 'counted from the read before')
        self.assertEqual(ci.polls.pause(1000), 0.0)
        self.assertIn('If-None-Match: "pr"', run.call_args.args[0])

    def test_rest_pull_filter_and_encoding(self):
        m = self.ci_module()
        calls = []
        def read(*args, **kwargs):
            calls.append(args)
            p = dict(number=1, draft=False, head=dict(sha='abc', repo=dict(full_name='example/checks')),
                     base=dict(ref='main'), body=None, labels=[])
            body = [dict(p, merged_at=None), dict(p, number=2, merged_at='2026-12-01T00:00:00Z')]
            return subprocess.CompletedProcess(args, 0, 'HTTP/2.0 200 OK\n\n' + json.dumps(body), '')
        rows = m.ghpoll.pulls(m.ghpoll.Polls(read), 'example/checks', 'topic/#one&two', 'merged')
        self.assertEqual([r['number'] for r in rows], [2])
        self.assertFalse(rows[0]['isCrossRepository'])
        self.assertIn('head=example%3Atopic%2F%23one%26two&state=closed&base=main', calls[0][2])
        self.assertTrue(m.ghpoll.pull_fields(dict(number=1, head=dict(sha='abc', repo=None),
                                                base=dict(ref='main')), 'example/checks')['isCrossRepository'])

    def test_rate_limit_waits_once_and_never_enters_patient_retry(self):
        from unittest.mock import patch
        m = self.ci_module()
        for message, pause in [('GraphQL: API rate limit exceeded\nX-RateLimit-Reset: 110', 10),
                               ('You have exceeded a secondary rate limit\nX-RateLimit-Reset: 9999', 60),
                               ('HTTP/2.0 429 Too Many Requests\nRetry-After: 75', 75)]:
            with self.subTest(message=message):
                ci = m.CI(self.wt, self.out, 5, False)
                ci.started = 0
                tick, waits = [0], []
                def sleep(seconds): waits.append(seconds); tick[0] += seconds
                clock = types.SimpleNamespace(monotonic=lambda: tick[0], time=lambda: 100, sleep=sleep)
                refused = subprocess.CompletedProcess([], 1, '', message + '\nfakekey')
                with patch.object(m, 'time', clock), self.fake_popen(m, refused) as run:
                    with self.assertRaises(m.RateLimited) as error:
                        ci.patient(ci.run, 'gh', 'api', 'repos/example/checks/pulls/17')
                self.assertEqual(waits, [pause])
                self.assertEqual(run.call_count, 2)
                self.assertNotIn('fakekey', str(error.exception))

    def test_rate_limit_recovers_and_respects_deadline_and_write_safety(self):
        from unittest.mock import patch
        m = self.ci_module()
        refused = subprocess.CompletedProcess([], 1, '', 'API rate limit exceeded\nX-RateLimit-Reset: 110')
        success = subprocess.CompletedProcess([], 0, '{}', '')
        slept = []
        clock = types.SimpleNamespace(monotonic=lambda: 0, time=lambda: 100, sleep=slept.append)
        with patch.object(m, 'time', clock):
            ci = m.CI(self.wt, self.out, 5, False)
            with self.fake_popen(m, refused, success) as run:
                self.assertEqual(ci.run('gh', 'pr', 'view', '17'), '{}')
                self.assertEqual(run.call_count, 2)
            self.assertEqual(slept, [10])
            del slept[:]
            ci = m.CI(self.wt, self.out, 5, False)
            ci.deadline = 5
            with self.fake_popen(m, refused) as run:
                with self.assertRaises(m.Deadline): ci.run('gh', 'api', 'repos/example/checks/pulls/17')
                self.assertEqual(run.call_count, 1)
            ci = m.CI(self.wt, self.out, 5, False)
            with self.fake_popen(m, refused) as run:
                with self.assertRaises(m.RateLimited): ci.run('gh', 'pr', 'create', '--draft')
                self.assertEqual(run.call_count, 1)
            ci = m.CI(self.wt, self.out, 5, False)
            with self.fake_popen(m, refused) as run:
                with self.assertRaises(m.RateLimited):
                    ci.run('gh', 'api', 'repos/example/checks/issues', '--method', 'POST')
                self.assertEqual(run.call_count, 1)
            # a write or a cleanup call is refused at once: no sleep, and the run's one wait is left for a read
            ci = m.CI(self.wt, self.out, 5, False)
            with self.fake_popen(m, refused) as run:
                with self.assertRaises(m.RateLimited): ci.run('gh', 'pr', 'edit', '17', '--add-label', 'hold')
                with self.assertRaises(m.RateLimited): ci.run('gh', 'api', 'repos/example/checks/pulls/17', cleanup=True)
                self.assertEqual(run.call_count, 2)
            self.assertEqual(slept, [])
            self.assertFalse(ci.rate_waited)

    def test_ci_asked_added_before_push_and_removed_after_green(self):
        # ci-linux-scope S5 / ci-solid S13: ci-asked is added after hold and before git push, and removed after wait()
        self.set_state(pr=True, labels=[dict(name='hold')])
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        ev = self.events()
        hold_i = next(i for i, e in enumerate(ev) if e[:5] == ['gh', 'pr', 'edit', '17', '--add-label'] and e[5] == 'hold')
        ask_i = next(i for i, e in enumerate(ev) if e[:6] == ['gh', 'pr', 'edit', '17', '--add-label', 'ci-asked'])
        push_i = next(i for i, e in enumerate(ev) if e[:2] == ['git', 'push'])
        unask_i = next(i for i, e in enumerate(ev) if e[:6] == ['gh', 'pr', 'edit', '17', '--remove-label', 'ci-asked'])
        self.assertLess(hold_i, ask_i)
        self.assertLess(ask_i, push_i)
        self.assertLess(push_i, unask_i)
        state = json.loads(self.state.read_text())
        self.assertNotIn('ci-asked', [l['name'] for l in state.get('labels', [])])

    def test_lander_hold_launched_head_is_asked(self):
        # ci-solid S13's build review: a launched PR whose only hold is the lander's reads as launched, and its
        # hook-pushed head was skipped by check-linux; the wait on that head asks, or no check-linux ever comes
        self.set_state(pr=True, ready=True, pre_green=True, pending_once=True, labels=[dict(name='lander-hold')])
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        ev = self.events()
        self.assertTrue(any(e[:6] == ['gh', 'pr', 'edit', '17', '--add-label', 'ci-asked'] for e in ev), ev)
        self.assertTrue(any(e[:6] == ['gh', 'pr', 'edit', '17', '--remove-label', 'ci-asked'] for e in ev), ev)
        self.assertFalse(any(e[:2] == ['git', 'push'] or e[:6] == ['gh', 'pr', 'edit', '17', '--add-label', 'hold']
                             for e in ev), 'launched: never pushed or held here')
        labels = [l['name'] for l in json.loads(self.state.read_text()).get('labels', [])]
        self.assertEqual(labels, ['lander-hold'])
        # a launched PR with no hold at all: its pushes run as before, so nothing is asked
        self.tearDown(); self.doCleanups(); self.setUp()
        self.set_state(pr=True, ready=True, pre_green=True, pending_once=True)
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertFalse(any(e[:3] == ['gh', 'pr', 'edit'] for e in self.events()))

    def test_ci_asked_removed_after_red_and_failed_cleanup_keeps_verdict(self):
        self.set_state(pr=True, labels=[dict(name='hold')], red=True)
        p = self.run_check()
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertTrue(any(e[:6] == ['gh', 'pr', 'edit', '17', '--remove-label', 'ci-asked'] for e in self.events()))
        self.assertNotIn('ci-asked', [l['name'] for l in json.loads(self.state.read_text()).get('labels', [])])
        # a failed remove-label never turns a green verdict into a failure or fallback (stale label fails open)
        self.tearDown(); self.doCleanups(); self.setUp()
        self.set_state(pr=True, labels=[dict(name='hold')], unask_refused=True)
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn('DONE 2/2', p.stdout)

    def test_ci_asked_red_cleanup_rechecks_head_after_logs(self):
        for i, after_log in enumerate(('same', 'moved', 'unreadable')):
            if i:
                self.tearDown(); self.doCleanups(); self.setUp()
            with self.subTest(head_after_log=after_log):
                self.set_state(pr=True, labels=[dict(name='hold')], red=True, head_after_log=after_log)
                p = self.run_check()
                self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
                self.assertIn('FAIL expected [yes] got [no]', p.stdout)
                self.assertIn('1/2 CI checks passed', p.stdout)
                ev = self.events()
                self.assertTrue(any(e[:4] == ['gh', 'run', 'view', '10'] for e in ev), ev)
                removed = any(e[:6] == ['gh', 'pr', 'edit', '17', '--remove-label', 'ci-asked'] for e in ev)
                self.assertTrue(removed, ev)   # a moved or unread head: the pin is still this run's
                labels = [l['name'] for l in json.loads(self.state.read_text()).get('labels', [])]
                self.assertEqual(labels, ['hold'])

    def test_ci_asked_on_created_draft_and_unattended_and_noop_push(self):
        # created-draft road passes hold,ci-asked and removes ci-asked after green
        self.set_state(pr=False)
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        ev = self.events()
        self.assertTrue(any(e[:3] == ['gh', 'pr', 'create'] and 'hold,ci-asked' in e for e in ev))
        self.assertTrue(any(e[:6] == ['gh', 'pr', 'edit', '17', '--remove-label', 'ci-asked'] for e in ev))
        # head already on origin (no-op push) + unattended: still adds ci-asked (wakes trigger via labeled) and waits
        self.tearDown(); self.doCleanups(); self.setUp()
        head = self.g('rev-parse', 'HEAD')
        self.set_state(pr=True, labels=[dict(name='hold')], pr_head=head)
        env = self.env
        self.env = dict(env, CLAUDE_UNATTENDED='dispatch')
        p = self.run_check()
        self.env = env
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        ev = self.events()
        self.assertTrue(any(e[:6] == ['gh', 'pr', 'edit', '17', '--add-label', 'ci-asked'] for e in ev))
        self.assertTrue(any(e[:6] == ['gh', 'pr', 'edit', '17', '--remove-label', 'ci-asked'] for e in ev))

    def test_ci_ask_pin_writes_onto_the_live_body_never_a_stale_copy(self):
        # ci-ask-pin's landing review: the PR dict check() read may be as old as a whole wait (a DIRTY retake); the
        # pin is written onto a live read, so an edit made since (the board's hold, helm's asks, a hand edit) stays
        self.set_state(pr=True, labels=[dict(name='hold')],
                       body='Owner edit.\n\n<!-- wharf-runs check --ci -->',
                       listed_body='<!-- wharf-runs check --ci -->')
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        ev = self.events()
        self.assertTrue(any(e[:6] == ['gh', 'pr', 'view', '17', '--json', 'body,headRefOid,labels'] for e in ev), ev)
        body_i = next(i for i, e in enumerate(ev) if e[:5] == ['gh', 'pr', 'edit', '17', '--body-file'])
        add_i = next(i for i, e in enumerate(ev) if e[:6] == ['gh', 'pr', 'edit', '17', '--add-label', 'ci-asked'])
        self.assertNotIn('--body-file', ev[add_i])
        self.assertLess(body_i, add_i)
        self.assertIn('Owner edit.', json.loads(self.state.read_text())['body'])
        # an unreadable live view is no ask: nothing is written from the stale copy and no push runs
        self.tearDown(); self.doCleanups(); self.setUp()
        self.set_state(pr=True, labels=[dict(name='hold')], live_view_refused=True)
        self.run_check()
        ev = self.events()
        self.assertFalse(any(e[:6] == ['gh', 'pr', 'edit', '17', '--add-label', 'ci-asked'] for e in ev), ev)
        self.assertFalse(any(e[:2] == ['git', 'push'] for e in ev), ev)

    def test_ci_ask_pin_live_head_decides_the_bounce_and_never_the_wait(self):
        # ci-ask-pin's narrow round: the live read's head chooses the bounce (a head pushed after find_pr), but the
        # caller's dict keeps the head check() judged, so its wait still fails "CI head moved" on a push from elsewhere
        from unittest.mock import patch
        m = self.ci_module()
        a, anc, x = self.g('rev-parse', 'HEAD'), self.g('rev-parse', 'origin/main'), 'b' * 40
        for live_head, bounced in ((anc, False), (a, True)):
            with self.subTest(live_head='anc' if not bounced else 'head'):
                self.out.mkdir(parents=True, exist_ok=True)
                ci = m.CI(self.wt, self.out, 5, False)
                ci.slug = 'example/checks'
                calls = []
                pr = dict(number=17, headRefOid=anc if bounced else a, body='old', labels=[])
                live = dict(body='Owner text.\n\n<!-- ci-asked: %s -->' % ('c' * 40), headRefOid=live_head,
                            labels=[dict(name='hold'), dict(name='ci-asked')])
                with patch.object(ci, 'data', return_value=live), \
                        patch.object(ci, 'gh', side_effect=lambda *args, **kw: calls.append(list(args)) or ''):
                    ci.ask_ci(pr, a)
                self.assertEqual(pr['headRefOid'], anc if bounced else a)   # never the live read's head
                self.assertIn('Owner text.', pr['body'])
                self.assertEqual(m.ask_pin(pr['body']), a)
                edits = [c for c in calls if c[:2] == ['pr', 'edit']]
                if bounced:
                    self.assertEqual(len(edits), 3, edits)
                    self.assertEqual(edits[0], ['pr', 'edit', '17', '--remove-label', 'ci-asked'])
                    self.assertEqual(edits[1][:4], ['pr', 'edit', '17', '--body-file'])
                    self.assertEqual(edits[2], ['pr', 'edit', '17', '--add-label', 'ci-asked'])
                else:
                    self.assertEqual(len(edits), 2, edits)
                    self.assertEqual(edits[0][:4], ['pr', 'edit', '17', '--body-file'])
                    self.assertEqual(edits[1], ['pr', 'edit', '17', '--add-label', 'ci-asked'])
        # End-to-end lander-hold road: find_pr read HEAD A, then a push from elsewhere moved the PR to X before
        # ask_ci's live read. wait() still judges A and fails "CI head moved" (never reporting X's green as A's),
        # and ask_ci does not overwrite X's ask pin when no push follows.
        self.tearDown(); self.doCleanups(); self.setUp()
        head_a = self.g('rev-parse', 'HEAD')
        self.set_state(pr=True, ready=True, pre_green=True, pending_once=True,
                       labels=[dict(name='lander-hold'), dict(name='ci-asked')],
                       pr_head=head_a, live_head=x, moved=True,
                       body='curated by `/finish`\n\n<!-- ci-asked: %s -->\n' % x)
        p = self.run_check()
        self.assertNotEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn('CI head moved', p.stdout)
        ev = self.events()
        self.assertTrue(any(e[:6] == ['gh', 'pr', 'view', '17', '--json', 'body,headRefOid,labels'] for e in ev), ev)
        self.assertFalse(any(e[:6] == ['gh', 'pr', 'edit', '17', '--add-label', 'ci-asked'] for e in ev), ev)
        self.assertEqual(m.ask_pin(json.loads(self.state.read_text())['body']), x)
        # Stale non-fast-forward check(): PR is already at head X (not an ancestor of local HEAD) with X's pin;
        # ask_ci refuses before any gh pr edit or push, keeping X's live pin intact.
        self.tearDown(); self.doCleanups(); self.setUp()
        self.set_state(pr=True, labels=[dict(name='hold'), dict(name='ci-asked')],
                       pr_head=x, live_head=x,
                       body='<!-- wharf-runs check --ci -->\n\n<!-- ci-asked: %s -->\n' % x)
        rc, _ = self.run_main(m, minutes='1')
        self.assertEqual(rc, 75)
        self.assertEqual((self.out / 'ci-unavailable').read_text().strip(),
                         "PR head %s is not in this branch's history: the push cannot fast-forward" % x[:12])
        ev = self.events()
        self.assertFalse(any(e[:6] == ['gh', 'pr', 'edit', '17', '--add-label', 'ci-asked'] for e in ev), ev)
        self.assertFalse(any(e[:2] == ['git', 'push'] for e in ev), ev)
        self.assertEqual(m.ask_pin(json.loads(self.state.read_text())['body']), x)
        # Moved-PR retake() curated rebase: PR moved from remote to X before ask_ci; ask_ci refuses before any
        # gh pr edit, retake() undoes the rebase, and X's live pin stays intact.
        self.tearDown(); self.doCleanups(); self.setUp()
        self.advance_main()
        old = self.g('rev-parse', 'HEAD')
        self.set_state(pr=True, ready=True, labels=[dict(name='hold'), dict(name='ci-asked')],
                       dirty=True, pr_head=old, live_head=x,
                       body='curated by `/finish`\n\n<!-- ci-asked: %s -->\n' % x)
        import contextlib, io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc, _ = self.run_main(m, minutes='1')
        said = buf.getvalue()
        self.assertEqual(rc, 75)
        moved = "the PR's head is %s, no longer %s (no push was tried)" % (x[:12], old[:12])
        self.assertEqual((self.out / 'ci-unavailable').read_text().strip(), moved)
        # the refusal names itself, never "a label … did not land": no label write was tried
        self.assertIn('check: %s; the rebase is undone' % moved, said)
        self.assertNotIn('a label on the PR did not land', said)
        self.assertEqual(self.g('rev-parse', 'HEAD'), old)
        ev = self.events()
        self.assertFalse(any(e[:6] == ['gh', 'pr', 'edit', '17', '--add-label', 'ci-asked'] for e in ev), ev)
        self.assertFalse(any(e[:2] == ['git', 'push'] for e in ev), ev)
        self.assertEqual(m.ask_pin(json.loads(self.state.read_text())['body']), x)
        # Moved-PR retake() non-curated merge: PR moved to X before ask_ci; ask_ci refuses before any gh pr edit
        # or push, keeping X's live pin intact.
        self.tearDown(); self.doCleanups(); self.setUp()
        self.advance_main()
        old = self.g('rev-parse', 'HEAD')
        self.set_state(pr=True, ready=False, labels=[dict(name='hold'), dict(name='ci-asked')],
                       pr_head=old, live_head=x,
                       body='<!-- wharf-runs check --ci -->\n\n<!-- ci-asked: %s -->\n' % x)
        self.out.mkdir(exist_ok=True)
        ci = m.CI(self.wt, self.out, 5, True)
        ci.slug, ci.local_head = 'example/checks', old
        pr = dict(number=17, isDraft=False, headRefOid=old,
                  body='<!-- wharf-runs check --ci -->\n\n<!-- ci-asked: %s -->\n' % x,
                  labels=[dict(name='hold'), dict(name='ci-asked')])
        with patch.dict(os.environ, self.env, clear=True):
            with self.assertRaises(m.Unavailable) as ctx:
                ci.retake(pr, old, ['mac-tests'], 'PR #17 reads DIRTY')
        self.assertIsInstance(ctx.exception, m.HeadMoved)
        self.assertEqual(str(ctx.exception), "PR head %s is not in this branch's history: the push cannot fast-forward" % x[:12])
        ev = self.events()
        self.assertFalse(any(e[:6] == ['gh', 'pr', 'edit', '17', '--add-label', 'ci-asked'] for e in ev), ev)
        self.assertFalse(any(e[:2] == ['git', 'push'] for e in ev), ev)
        self.assertEqual(m.ask_pin(json.loads(self.state.read_text())['body']), x)

    def test_ci_asked_removed_on_wait_timeout_and_retake_asks_before_lease_push(self):
        # ci-asked-sticks (logbook 2643): wait() raising on timeout owes no verdict, so the ask it added goes with it
        # (it stayed on before, and every later push of the held PR ran the whole Linux line)
        self.set_state(pr=True, labels=[dict(name='hold')], no_checks=True)
        self.pending('--ci-wait', '0', why='no CI verdict within --ci-wait')
        ev = self.events()
        self.assertTrue(any(e[:6] == ['gh', 'pr', 'edit', '17', '--add-label', 'ci-asked'] for e in ev))
        self.assertTrue(any(e[:6] == ['gh', 'pr', 'edit', '17', '--remove-label', 'ci-asked'] for e in ev))
        state = json.loads(self.state.read_text())
        self.assertNotIn('ci-asked', [l['name'] for l in state.get('labels', [])])
        self.assertNotIn('<!-- ci-asked:', state.get('body', ''))
        # DIRTY curated PR retake adds ci-asked before the lease push and removes it after green
        self.tearDown(); self.doCleanups(); self.setUp()
        self.advance_main()
        self.set_state(pr=True, ready=True, labels=[dict(name='hold')], dirty=True)
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        ev = self.events()
        ask_i = next(i for i, e in enumerate(ev) if e[:6] == ['gh', 'pr', 'edit', '17', '--add-label', 'ci-asked'])
        lease_i = next(i for i, e in enumerate(ev) if e[:2] == ['git', 'push'] and any(a.startswith('--force-with-lease=') for a in e))
        unask_i = next(i for i, e in enumerate(ev) if e[:6] == ['gh', 'pr', 'edit', '17', '--remove-label', 'ci-asked'])
        self.assertLess(ask_i, lease_i)
        self.assertLess(lease_i, unask_i)

    def test_ci_asked_kept_when_head_moves_and_added_only_after_merge_or_rebase(self):
        # head moved during wait() by a push that asked for nothing: the pin is still this run's, so its ask goes
        self.set_state(pr=True, labels=[dict(name='hold')], moved=True)
        p = self.run_check()
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn('CI head moved', p.stdout)
        ev = self.events()
        self.assertTrue(any(e[:6] == ['gh', 'pr', 'edit', '17', '--add-label', 'ci-asked'] for e in ev))
        self.assertTrue(any(e[:6] == ['gh', 'pr', 'edit', '17', '--remove-label', 'ci-asked'] for e in ev))
        self.assertEqual(self.labels_now(), ['hold'])
        # merge conflict in check(): ci-asked is never added before merge succeeds
        self.tearDown(); self.doCleanups(); self.setUp()
        self.advance_main(conflict=True)
        self.set_state(pr=True, labels=[dict(name='hold')])
        p = self.run_check()
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn('conflicted', p.stdout)
        self.assertFalse(any(e[:6] == ['gh', 'pr', 'edit', '17', '--add-label', 'ci-asked'] for e in self.events()))
        # clean merge in check(): merge runs BEFORE ci-asked is added, which runs BEFORE git push
        self.tearDown(); self.doCleanups(); self.setUp()
        self.advance_main()
        self.set_state(pr=True, labels=[dict(name='hold')])
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        ev = self.events()
        merge_i = next(i for i, e in enumerate(ev) if e[:2] == ['git', 'merge'])
        ask_i = next(i for i, e in enumerate(ev) if e[:6] == ['gh', 'pr', 'edit', '17', '--add-label', 'ci-asked'])
        push_i = next(i for i, e in enumerate(ev) if e[:2] == ['git', 'push'])
        self.assertLess(merge_i, ask_i)
        self.assertLess(ask_i, push_i)
        # rebase conflict in retake(): ci-asked is never added before rebase succeeds
        self.tearDown(); self.doCleanups(); self.setUp()
        self.advance_main(conflict=True)
        self.set_state(pr=True, ready=True, labels=[dict(name='hold')], dirty=True)
        p = self.run_check()
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn('conflicted', p.stdout)
        self.assertFalse(any(e[:6] == ['gh', 'pr', 'edit', '17', '--add-label', 'ci-asked'] for e in self.events()))

    def test_ci_asked_removed_on_reuse_and_existing_red(self):
        # ci-solid S13's build review: pr ask-ci (preparation_ask, /finish 11.2) or a timed-out check may leave
        # ci-asked on before a subsequent check hits green reuse or existing_red; clear it once the verdict stands
        self.set_state(pr=True, pre_green=True, ready=True, labels=[dict(name='hold'), dict(name='ci-asked')])
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertRegex(p.stdout, r'PASSED .* CI\n')
        ev = self.events()
        self.assertTrue(any(e[:6] == ['gh', 'pr', 'edit', '17', '--remove-label', 'ci-asked'] for e in ev), ev)
        self.assertFalse(any(e[:2] == ['git', 'push'] or '--add-label' in e for e in ev), ev)
        self.assertEqual([l['name'] for l in json.loads(self.state.read_text()).get('labels', [])], ['hold'])
        # green reuse when head moved before the final same_head check: never strip the newer head's ci-asked
        self.tearDown(); self.doCleanups(); self.setUp()
        self.set_state(pr=True, pre_green=True, ready=True, moved_after=True, live_head='c' * 40,
                       labels=[dict(name='hold'), dict(name='ci-asked')])
        p = self.run_check()
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn('CI head moved', p.stdout)
        self.assertFalse(any(e[:6] == ['gh', 'pr', 'edit', '17', '--remove-label', 'ci-asked'] for e in self.events()))
        # existing_red with ci-asked already set: clears ci-asked after wait() returns the red
        self.tearDown(); self.doCleanups(); self.setUp()
        self.set_state(pr=True, pre_green=True, red=True, push_refused=True,
                       labels=[dict(name='hold'), dict(name='ci-asked')])
        p = self.run_check()
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        ev = self.events()
        self.assertTrue(any(e[:6] == ['gh', 'pr', 'edit', '17', '--remove-label', 'ci-asked'] for e in ev), ev)
        self.assertFalse(any(e[:2] == ['git', 'push'] or '--add-label' in e for e in ev), ev)
        self.assertEqual([l['name'] for l in json.loads(self.state.read_text()).get('labels', [])], ['hold'])
        # existing_red when head moved before wait() reads it: head_moved keeps ci-asked intact
        self.tearDown(); self.doCleanups(); self.setUp()
        self.set_state(pr=True, pre_green=True, red=True, moved_after=True, live_head='c' * 40, push_refused=True,
                       labels=[dict(name='hold'), dict(name='ci-asked')])
        p = self.run_check()
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn('CI head moved', p.stdout)
        self.assertFalse(any(e[:6] == ['gh', 'pr', 'edit', '17', '--remove-label', 'ci-asked'] for e in self.events()))

    def test_check_push_records_finish_receipt_after_hold_and_dirty_retakes(self):
        # ci-push-head-owned (logbook #2762): check --ci push sites record pushed heads in the owning finish's
        # autofinish.json under autofinish.json.rw.lock, preserving pr ready's keys; foreign sessions, ended runs
        # and refused pushes write nothing.
        import fcntl
        from unittest.mock import patch
        gd = Path(self.g('rev-parse', '--absolute-git-dir'))
        af = gd / 'claude' / 'autofinish.json'
        af.parent.mkdir(parents=True, exist_ok=True)
        sid = 'sid-ci-push'
        branch = 'claude/test/check-ci'
        # the PR's head is a real ancestor of what check pushes: ci-ask-pin's ask_ci refuses a head the push cannot
        # fast-forward ('PR head ... is not in this branch's history'), which a made-up sha now meets first
        ready_sha = self.g('rev-parse', 'HEAD')
        (self.wt / 'fix1').write_text('one\n')
        self.g('add', 'fix1'); self.g('commit', '-qm', 'fix1')
        head1 = self.g('rev-parse', 'HEAD')
        af.write_text(json.dumps(dict(session=sid, ended=None, ready_head=ready_sha, ready_pr=17,
                                      ready_branch=branch, ready_heads=[ready_sha])) + '\n')
        # 1) Push after pr hold: records head1 and preserves pr ready's receipt
        self.set_state(pr=True, labels=[dict(name='hold')], pr_head=ready_sha)
        self.env['CLAUDE_CODE_SESSION_ID'] = sid
        p = self.run_check('--ci-no-merge')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        st = json.loads(af.read_text())
        self.assertEqual(st['ready_head'], ready_sha)
        self.assertEqual(st['ready_heads'], [ready_sha])
        self.assertEqual(st['ci_pushed_branch'], branch)
        self.assertEqual(st['ci_pushed_heads'], [head1])
        # Repeat push of the same head deduplicates; another session or an ended run leaves autofinish.json untouched
        self.set_state(pr=True, labels=[dict(name='hold')], pr_head=ready_sha)
        p = self.run_check('--ci-no-merge')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(json.loads(af.read_text())['ci_pushed_heads'], [head1])
        (self.wt / 'fix2').write_text('two\n')
        self.g('add', 'fix2'); self.g('commit', '-qm', 'fix2')
        head2 = self.g('rev-parse', 'HEAD')
        for bad_sid, bad_ended in (('other-sid', None), (sid, '2026-12-19T00:00:00Z')):
            af.write_text(json.dumps(dict(session=bad_sid, ended=bad_ended, ready_head=ready_sha, ready_pr=17,
                                          ready_branch=branch, ready_heads=[ready_sha])) + '\n')
            self.set_state(pr=True, labels=[dict(name='hold')], pr_head=head1)
            p = self.run_check('--ci-no-merge')
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertNotIn('ci_pushed_heads', json.loads(af.read_text()))
        # Refused push leaves no receipt
        af.write_text(json.dumps(dict(session=sid, ended=None, ready_head=ready_sha, ready_pr=17,
                                      ready_branch=branch, ready_heads=[ready_sha])) + '\n')
        self.set_state(pr=True, labels=[dict(name='hold')], pr_head=head1, push_refused=True)
        p = self.run_check('--ci-no-merge')
        self.assertEqual(p.returncode, 75, p.stdout + p.stderr)   # no verdict, and nothing run here for it
        self.assertFalse((self.root / 'local').exists())
        self.assertNotIn('ci_pushed_heads', json.loads(af.read_text()))

        # A push that sends nothing owns nothing: origin already held head2 (the checkpoint hook's push), or did not say
        for state in (dict(pr_head=head2), dict(pr_head=head1, ls_refused=True)):
            self.set_state(pr=True, labels=[dict(name='hold')], **state)
            p = self.run_check('--ci-no-merge')
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertTrue(any(e[:3] == ['git', 'push', 'origin'] for e in self.events()))
            self.assertNotIn('ci_pushed_heads', json.loads(af.read_text()))
        # A plain push that never answered may have landed: recorded, unless origin held the head before it; a refusal is not
        mod = self.ci_module()
        def pushes(answer, before):
            ci = mod.CI(self.wt, self.out, 10, False)
            def git(*args, **kwargs):
                if args[0] == 'ls-remote': return before + '\trefs/heads/' + branch
                raise answer
            def once(call, *args, **kwargs):
                try: return call(*args, **kwargs)
                except mod.Timeout: raise mod.Deadline('the window ended')
            af.write_text(json.dumps(dict(session=sid, ended=None)) + '\n')
            with patch.dict(os.environ, {'CLAUDE_CODE_SESSION_ID': sid}), patch.object(ci, 'git', git), \
                    patch.object(ci, 'patient', once), self.assertRaises(mod.Unavailable):
                ci.push_judged(branch, head2)
            return json.loads(af.read_text()).get('ci_pushed_heads')
        self.assertEqual(pushes(mod.Timeout('no answer'), head1), [head2])
        self.assertIsNone(pushes(mod.Timeout('no answer'), head2))
        self.assertIsNone(pushes(mod.Unavailable('command refused: git push'), head1))

        # 2) DIRTY curated retake's rebased push records the new rebased head; a refused lease push does not
        self.tearDown(); self.doCleanups(); self.setUp()
        self.advance_main()
        gd = Path(self.g('rev-parse', '--absolute-git-dir'))
        af = gd / 'claude' / 'autofinish.json'
        af.parent.mkdir(parents=True, exist_ok=True)
        af.write_text(json.dumps(dict(session=sid, ended=None, ready_head=ready_sha, ready_pr=17,
                                      ready_branch=branch, ready_heads=[ready_sha])) + '\n')
        self.env['CLAUDE_CODE_SESSION_ID'] = sid
        self.set_state(pr=True, ready=True, labels=[dict(name='hold')], dirty=True, lease_refused=True)
        p = self.run_check()
        self.assertEqual(p.returncode, 75, p.stdout + p.stderr)   # no verdict after the lease refusal
        self.assertFalse((self.root / 'local').exists())
        self.assertNotIn('ci_pushed_heads', json.loads(af.read_text()))
        self.set_state(pr=True, ready=True, labels=[dict(name='hold')], dirty=True)
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        rebased = self.g('rev-parse', 'HEAD')
        st = json.loads(af.read_text())
        self.assertEqual(st['ci_pushed_branch'], branch)
        self.assertEqual(st['ci_pushed_heads'], [rebased])
        self.assertEqual(st['ready_head'], ready_sha)

        # 3) PushUncertain (timed-out lease push where rebase is kept) still records the rebased head
        self.tearDown(); self.doCleanups(); self.setUp()
        self.advance_main()
        gd = Path(self.g('rev-parse', '--absolute-git-dir'))
        af = gd / 'claude' / 'autofinish.json'
        af.parent.mkdir(parents=True, exist_ok=True)
        af.write_text(json.dumps(dict(session=sid, ended=None, ready_head=ready_sha, ready_pr=17,
                                      ready_branch=branch, ready_heads=[ready_sha])) + '\n')
        mod = self.ci_module()
        self.out.mkdir(exist_ok=True)
        ci = mod.CI(self.wt, self.out, 10, False)
        ci.local_head = self.g('rev-parse', 'HEAD')
        pr = dict(number=17, body='curated by `/finish`\n' + mod.MARK, labels=[dict(name='hold')])
        with patch.dict(os.environ, dict(self.env, CLAUDE_CODE_SESSION_ID=sid), clear=True), \
                patch.object(ci, '_core', return_value=None), patch.object(ci, 'owns', return_value=''), \
                patch.object(ci, 'hold'), patch.object(ci, 'refresh_inputs', return_value=[]), \
                patch.object(ci, 'round_label'), patch.object(ci, 'ask_ci'), \
                patch.object(ci, 'push_lease', side_effect=mod.PushUncertain('uncertain')):
            with self.assertRaises(mod.PushUncertain):
                ci.retake(pr, ci.local_head, ['mac-tests'], 'DIRTY')
        uncertain_head = self.g('rev-parse', 'HEAD')
        self.assertEqual(json.loads(af.read_text())['ci_pushed_heads'], [uncertain_head])

        # 4) DIRTY retake's merged push (non-curated PR) records the merged head
        self.tearDown(); self.doCleanups(); self.setUp()
        self.advance_main()
        gd = Path(self.g('rev-parse', '--absolute-git-dir'))
        af = gd / 'claude' / 'autofinish.json'
        af.parent.mkdir(parents=True, exist_ok=True)
        af.write_text(json.dumps(dict(session=sid, ended=None, ready_head=ready_sha, ready_pr=17,
                                      ready_branch=branch, ready_heads=[ready_sha])) + '\n')
        self.env['CLAUDE_CODE_SESSION_ID'] = sid
        self.set_state(pr=True, labels=[dict(name='hold')], dirty=True)
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        merged_head = self.g('rev-parse', 'HEAD')
        self.assertEqual(json.loads(af.read_text())['ci_pushed_heads'], [merged_head])

        # 5) Flock serialization on autofinish.json.rw.lock: concurrent pr ready write is never clobbered
        lock_path = af.with_name('autofinish.json.rw.lock')
        held = self.root / 'rw-held'
        release = self.root / 'rw-release'
        ready2 = '2' * 40
        push_sha = '3' * 40
        af.write_text(json.dumps(dict(session=sid, ended=None)) + '\n')
        holder = subprocess.Popen(
            [sys.executable, '-c',
             'import fcntl, json, sys, time; from pathlib import Path\n'
             'lk = open(sys.argv[1], "a"); fcntl.flock(lk.fileno(), fcntl.LOCK_EX)\n'
             'Path(sys.argv[2]).write_text("1")\n'
             'while not Path(sys.argv[3]).exists(): time.sleep(0.02)\n'
             'p = Path(sys.argv[4]); d = json.loads(p.read_text())\n'
             'd.update(ready_head=sys.argv[5], ready_pr=17, ready_branch=sys.argv[6], ready_heads=[sys.argv[5]])\n'
             'p.write_text(json.dumps(d) + "\\n"); lk.close()\n',
             str(lock_path), str(held), str(release), str(af), ready2, branch])
        try:
            deadline = time.monotonic() + 10
            while not held.exists() and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertTrue(held.exists(), 'holder took rw.lock')
            writer = subprocess.Popen(
                [sys.executable, '-c',
                 'import os, sys; from pathlib import Path\n'
                 'sys.path.insert(0, sys.argv[1]); import check_ci\n'
                 'check_ci.CI(Path(sys.argv[2]), Path(sys.argv[3]), 10, False).record_finish_push(sys.argv[4], sys.argv[5])\n',
                 str(B), str(self.wt), str(self.out), branch, push_sha],
                env=dict(self.env, CLAUDE_CODE_SESSION_ID=sid))
            time.sleep(0.15)
            self.assertIsNone(writer.poll(), 'record_finish_push waits while autofinish.json.rw.lock is held')
            release.write_text('go')
            self.assertEqual(holder.wait(timeout=10), 0)
            self.assertEqual(writer.wait(timeout=10), 0)
        finally:
            release.write_text('go')
            holder.wait(timeout=10)
        st = json.loads(af.read_text())
        self.assertEqual(st['ready_head'], ready2)
        self.assertEqual(st['ready_heads'], [ready2])
        self.assertEqual(st['ci_pushed_branch'], branch)
        self.assertEqual(st['ci_pushed_heads'], [push_sha])

    def test_ci_asked_pin_helpers_and_lifecycle(self):
        # ci-ask-pin: pure body-pin helpers handle CRLF, multiple pins, inline prose, and clean stripping
        import importlib.util
        spec = importlib.util.spec_from_file_location('check_ci', B / 'check_ci.py')
        m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
        sha_a, sha_b = 'a' * 40, 'b' * 40
        self.assertIsNone(m.ask_pin(''))
        self.assertIsNone(m.ask_pin('prose mentioning `<!-- ci-asked: %s -->` inline' % sha_a))
        self.assertEqual(m.ask_pin('Intro\r\n\r\n<!-- ci-asked: %s -->\r\n' % sha_a), sha_a)
        self.assertEqual(m.ask_pin('<!-- ci-asked: %s -->\n\n<!-- ci-asked: %s -->' % (sha_a, sha_b)), sha_b)
        pinned = m.set_ask_pin('Owner note\n\n<!-- wharf-runs check --ci -->', sha_a)
        self.assertEqual(m.ask_pin(pinned), sha_a)
        repinned = m.set_ask_pin(pinned, sha_b)
        self.assertEqual(m.ask_pin(repinned), sha_b)
        self.assertNotIn(sha_a, repinned)
        self.assertEqual(m.strip_ask_pin(repinned), 'Owner note\n\n<!-- wharf-runs check --ci -->')
        self.assertEqual(m.strip_ask_pin('Top\n\n<!-- ci-asked: %s -->\n\nBottom' % sha_a), 'Top\n\nBottom')
        # a body holding no pin comes back byte for byte (pr ready strips every curated report): CRLF, a form
        # feed, U+2028 and leading blank lines are the owner's text, never rewritten
        odd = '\n\nReport\u2028line\x0cnext\r\nend  \n'
        self.assertEqual(m.strip_ask_pin(odd), odd)
        self.assertEqual(m.strip_ask_pin(None), '')
        # the trigger's jq grammar: split on "\n", one trailing "\r" dropped, so a body ending in a lone "\r" pins
        self.assertEqual(m.ask_pin('x\n<!-- ci-asked: %s -->\r' % sha_a), sha_a)
        self.assertEqual(m.strip_ask_pin('x\n\n<!-- ci-asked: %s -->\r' % sha_a), 'x')
        self.assertIsNone(m.ask_pin('x\r<!-- ci-asked: %s -->' % sha_a))
        # pr's copy of the helpers is this one, word for word (wharf's `pr ask-ci` and `pr ready` read the same pins)
        def helpers(path):
            text = Path(path).read_text()
            return text[text.index('def _pin_of('):text.index('def set_ask_pin(')]
        self.assertEqual(helpers(B / 'check_ci.py'), helpers(B.parents[1] / 'wharf' / 'libexec' / 'pr'))
        # Normal ask writes the pin to the PR body before push, and unask strips it on verdict while keeping owner text
        # (the timed-out wait releases its ask as it ends, ci-asked-sticks: a refused removal keeps the pin to read)
        head = self.g('rev-parse', 'HEAD')
        self.set_state(pr=True, labels=[dict(name='hold')],
                       body='Owner text.\n\n<!-- wharf-runs check --ci -->', no_checks=True, unask_refused=True)
        self.pending('--ci-wait', '0', why='no CI verdict within --ci-wait')
        state = json.loads(self.state.read_text())
        self.assertEqual(m.ask_pin(state['body']), head)
        self.assertIn('Owner text.', state['body'])
        # ... and with the removal answered, the release strips the pin and keeps the owner's text
        self.tearDown(); self.doCleanups(); self.setUp()
        self.set_state(pr=True, labels=[dict(name='hold')],
                       body='Owner text.\n\n<!-- wharf-runs check --ci -->', no_checks=True)
        self.pending('--ci-wait', '0', why='no CI verdict within --ci-wait')
        state = json.loads(self.state.read_text())
        self.assertIsNone(m.ask_pin(state['body']))
        self.assertIn('Owner text.', state['body'])
        # Created-draft road embeds the head pin directly in the created PR body and strips it after green
        self.tearDown(); self.doCleanups(); self.setUp()
        head = self.g('rev-parse', 'HEAD')
        self.set_state(pr=False, no_checks=True, unask_refused=True)
        self.pending('--ci-wait', '0', why='no CI verdict within --ci-wait')
        state = json.loads(self.state.read_text())
        self.assertEqual(m.ask_pin(state['body']), head)
        self.tearDown(); self.doCleanups(); self.setUp()
        self.set_state(pr=False)
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        state = json.loads(self.state.read_text())
        self.assertIsNone(m.ask_pin(state['body']))
        self.assertIn('<!-- wharf-runs check --ci -->', state['body'])

    def test_ci_asked_pin_reask_bounce_and_concurrent_ask_protection(self):
        # Held PR with stale ask pinned to head A, checkpoint head B already on origin: asking for B repins to B
        # and bounces ci-asked (remove + add) so GitHub fires `labeled` even though git push is a no-op
        import importlib.util
        spec = importlib.util.spec_from_file_location('check_ci', B / 'check_ci.py')
        m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
        head_b = self.g('rev-parse', 'HEAD')
        head_a = 'a' * 40
        self.set_state(pr=True, labels=[dict(name='hold'), dict(name='ci-asked')], pr_head=head_b,
                       body='Owner text.\n\n<!-- wharf-runs check --ci -->\n\n<!-- ci-asked: %s -->' % head_a)
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        ev = self.events()
        # the label comes off alone, then the pin goes before the add (matching wharf/libexec/pr)
        rem_i = next(i for i, e in enumerate(ev) if e[:6] == ['gh', 'pr', 'edit', '17', '--remove-label', 'ci-asked'])
        self.assertNotIn('--body-file', ev[rem_i])
        body_i = next(i for i, e in enumerate(ev) if e[:5] == ['gh', 'pr', 'edit', '17', '--body-file'])
        add_i = next(i for i, e in enumerate(ev) if e[:6] == ['gh', 'pr', 'edit', '17', '--add-label', 'ci-asked'])
        self.assertNotIn('--body-file', ev[add_i])
        push_i = next(i for i, e in enumerate(ev) if e[:2] == ['git', 'push'])
        self.assertLess(rem_i, body_i)
        self.assertLess(body_i, add_i)
        self.assertLess(add_i, push_i)
        state = json.loads(self.state.read_text())
        self.assertNotIn('ci-asked', [l['name'] for l in state.get('labels', [])])
        self.assertIsNone(m.ask_pin(state['body']))
        self.assertIn('Owner text.', state['body'])
        # Stale ask pinned to head A, new head B NOT yet on origin (pr_head != head_b): repins without bouncing label
        self.tearDown(); self.doCleanups(); self.setUp()
        head_a = self.g('rev-parse', 'origin/main')
        head_b = self.g('rev-parse', 'HEAD')
        self.set_state(pr=True, labels=[dict(name='hold'), dict(name='ci-asked')], initial_head=head_a,
                       body='<!-- wharf-runs check --ci -->\n\n<!-- ci-asked: %s -->' % head_a)
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        ev = self.events()
        push_i = next(i for i, e in enumerate(ev) if e[:2] == ['git', 'push'])
        pre_push_rem = [e for e in ev[:push_i] if e[:6] == ['gh', 'pr', 'edit', '17', '--remove-label', 'ci-asked']]
        pre_push_body = [i for i, e in enumerate(ev[:push_i]) if e[:5] == ['gh', 'pr', 'edit', '17', '--body-file']]
        pre_push_add = [i for i, e in enumerate(ev[:push_i])
                        if e[:6] == ['gh', 'pr', 'edit', '17', '--add-label', 'ci-asked'] and '--body-file' not in e]
        self.assertEqual(pre_push_rem, [])
        self.assertEqual(len(pre_push_body), 1)
        self.assertEqual(len(pre_push_add), 1)
        self.assertLess(pre_push_body[0], pre_push_add[0])
        # Already ci-asked and already pinned to HEAD (e.g. build-review's preparation_ask or rerun after --ci-pending):
        # never bounces ci-asked (would cancel HEAD's own in-flight run), and still cleans up after wait() finishes
        for case, labels, ready, tail in (
            ('hold', [dict(name='hold'), dict(name='ci-asked')], False, ''),
            ('hold-crlf', [dict(name='hold'), dict(name='ci-asked')], False, '\r\n'),
            ('lander-hold', [dict(name='lander-hold'), dict(name='ci-asked')], True, '\n'),
        ):
            with self.subTest(already_pinned=case):
                self.tearDown(); self.doCleanups(); self.setUp()
                head_b = self.g('rev-parse', 'HEAD')
                base_body = 'curated by `/finish`' if ready else '<!-- wharf-runs check --ci -->'
                self.set_state(pr=True, ready=ready, pre_green=ready, pending_once=ready,
                               labels=labels, pr_head=head_b,
                               body=base_body + '\n\n<!-- ci-asked: %s -->' % head_b + tail)
                p = self.run_check()
                self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
                ev = self.events()
                add_ask = [e for e in ev if e[:6] == ['gh', 'pr', 'edit', '17', '--add-label', 'ci-asked']]
                rem_ask = [e for e in ev if e[:6] == ['gh', 'pr', 'edit', '17', '--remove-label', 'ci-asked']]
                self.assertEqual(add_ask, [], ev)
                self.assertEqual(len(rem_ask), 1, ev)
                state = json.loads(self.state.read_text())
                self.assertNotIn('ci-asked', [l['name'] for l in state.get('labels', [])])
                self.assertIsNone(m.ask_pin(state['body']))
        # Concurrent newer ask on another head before unask_ci runs: unask_ci leaves the newer head's ask intact
        self.tearDown(); self.doCleanups(); self.setUp()
        head_c = 'c' * 40
        self.set_state(pr=True, labels=[dict(name='hold')],
                       unask_body='<!-- wharf-runs check --ci -->\n\n<!-- ci-asked: %s -->' % head_c)
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertFalse(any(e[:6] == ['gh', 'pr', 'edit', '17', '--remove-label', 'ci-asked'] for e in self.events()))
        self.assertIn('ci-asked', [l['name'] for l in json.loads(self.state.read_text()).get('labels', [])])
        # Unreadable body view during unask_ci: keeps verdict and fails open without stripping ci-asked
        self.tearDown(); self.doCleanups(); self.setUp()
        self.set_state(pr=True, labels=[dict(name='hold')], body_view_refused=True)
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn('DONE 2/2', p.stdout)
        self.assertFalse(any(e[:6] == ['gh', 'pr', 'edit', '17', '--remove-label', 'ci-asked'] for e in self.events()))
        # Green reuse with ci-asked pinned to a DIFFERENT head: has_asked is False, never strips the other head's ask
        self.tearDown(); self.doCleanups(); self.setUp()
        self.set_state(pr=True, pre_green=True, ready=True,
                       labels=[dict(name='hold'), dict(name='ci-asked')],
                       body='curated by `/finish`\n\n<!-- ci-asked: %s -->' % head_c)
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertFalse(any(e[:6] == ['gh', 'pr', 'edit', '17', '--remove-label', 'ci-asked'] for e in self.events()))
        # Green reuse with ci-asked pinned to THIS head: clears both ci-asked and the pin
        self.tearDown(); self.doCleanups(); self.setUp()
        head = self.g('rev-parse', 'HEAD')
        self.set_state(pr=True, pre_green=True, ready=True,
                       labels=[dict(name='hold'), dict(name='ci-asked')],
                       body='curated by `/finish`\n\n<!-- ci-asked: %s -->' % head)
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertTrue(any(e[:6] == ['gh', 'pr', 'edit', '17', '--remove-label', 'ci-asked'] and '--body-file' in e for e in self.events()))
        state = json.loads(self.state.read_text())
        self.assertEqual([l['name'] for l in state.get('labels', [])], ['hold'])
        self.assertIsNone(m.ask_pin(state['body']))

    def labels_now(self):
        return [l['name'] for l in json.loads(self.state.read_text()).get('labels', [])]

    def test_ci_asked_released_on_refusal_and_early_exit_but_kept_on_pending(self):
        # ci-asked-sticks (logbook 2643): a check that ends with no CI verdict after its ask (a refusal such as a gh
        # rate limit, an early exit) takes its ci-asked off; one that ends PENDING keeps it, as the run it asked for
        # owes that verdict and would skip without it
        add = ['gh', 'pr', 'edit', '17', '--add-label', 'ci-asked']
        rem = ['gh', 'pr', 'edit', '17', '--remove-label', 'ci-asked']
        # 1) a refused wait: the checks read is refused on a rate limit until the wait's window ends, with no verdict
        # (the PR on main's head: no green to reuse is read before the ask, so the refusal meets the wait)
        self.env.update(CHECK_CI_BACKOFF='0', CHECK_CI_RATE_BACKOFF='0', CHECK_CI_RATE_PAUSE_MAX='0', CHECK_CI_WAIT_S='3')
        self.set_state(pr=True, pr_head=self.g('rev-parse', 'main'), labels=[dict(name='hold')], checks_error=True,
                       checks_stderr='HTTP 403 API rate limit exceeded')
        p = self.pending()
        self.assertIn('rate limit', p.stdout)
        ev = self.events()
        self.assertTrue(any(e[:6] == add for e in ev), ev)
        self.assertTrue(any(e[:6] == rem for e in ev), ev)
        self.assertNotIn('ci-asked', self.labels_now())
        # 2) an early exit right after the ask: the push is refused
        self.tearDown(); self.doCleanups(); self.setUp()
        self.set_state(pr=True, labels=[dict(name='hold')], push_refused=True)
        p = self.pending()
        ev = self.events()
        self.assertTrue(any(e[:6] == add for e in ev), ev)
        self.assertTrue(any(e[:6] == rem for e in ev), ev)
        self.assertNotIn('ci-asked', self.labels_now())
        # 3) --builder on an auth refusal ends PENDING: the verdict is owed on the pushed head, so the ask stays
        self.tearDown(); self.doCleanups(); self.setUp()
        self.builder_contract()
        self.env.update(CHECK_CI_BACKOFF='0', CHECK_CI_RATE_BACKOFF='0', CHECK_CI_RATE_PAUSE_MAX='0')
        self.env['CHECK_CI_AUTH_BOUND'] = '0'   # refused past its bound: the wait itself has its own case
        self.set_state(pr=True, pr_head=self.g('rev-parse', 'main'), labels=[dict(name='hold')], checks_error=True,
                       checks_stderr='HTTP 401: Bad credentials')
        p = self.run_check('--builder')
        self.assertIn('PENDING CI', p.stdout, p.stdout + p.stderr)
        ev = self.events()
        self.assertTrue(any(e[:6] == add for e in ev), ev)
        self.assertFalse(any(e[:6] == rem for e in ev), ev)
        self.assertIn('ci-asked', self.labels_now())

    def test_ci_asked_released_when_the_check_is_killed(self):
        # ci-asked-sticks: a TERM to check (a Bash timeout, the session ending) reaches check_ci.py, whose handler
        # takes its ci-asked off before it dies of the signal
        self.set_state(pr=True, pr_head=self.g('rev-parse', 'main'), labels=[dict(name='hold')], slow=True)
        p = subprocess.Popen(['bash', str(B / 'check'), str(self.wt), '--out', str(self.out)],
                             env=self.env, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        polling = lambda ev: any(e[:2] == ['gh', 'api'] and '/check-runs' in ' '.join(e) for e in ev)
        for _ in range(600):
            if polling(self.events()):
                break
            time.sleep(0.1)
        self.assertTrue(polling(self.events()), self.events())
        p.send_signal(signal.SIGTERM)
        out, err = p.communicate(timeout=60)
        self.assertEqual(p.returncode, 143, out + err)
        rem = ['gh', 'pr', 'edit', '17', '--remove-label', 'ci-asked']
        for _ in range(300):   # check waits up to 20 s for the helper, then kills it
            if any(e[:6] == rem for e in self.events()):
                break
            time.sleep(0.1)
        self.assertTrue(any(e[:6] == rem for e in self.events()), self.events())
        self.assertNotIn('ci-asked', self.labels_now())

    def test_ci_asked_stale_ask_from_an_earlier_run(self):
        # ci-asked-sticks: an ask an earlier check left (killed outright, say) is pinned to that run's head; the next
        # check of a new head asks again, re-pinning it, and clears it at its verdict
        add = ['gh', 'pr', 'edit', '17', '--add-label', 'ci-asked']
        rem = ['gh', 'pr', 'edit', '17', '--remove-label', 'ci-asked']
        old = self.g('rev-parse', 'HEAD~1')
        self.set_state(pr=True, labels=[dict(name='hold'), dict(name='ci-asked')], pr_head=old,
                       body='<!-- wharf-runs check --ci -->\n\n<!-- ci-asked: %s -->' % old)
        p = self.run_check()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        ev = self.events()
        self.assertTrue(any(e[:6] == add for e in ev), ev)
        self.assertTrue(any(e[:6] == rem for e in ev), ev)
        state = json.loads(self.state.read_text())
        self.assertEqual([l['name'] for l in state.get('labels', [])], ['hold'])
        self.assertNotIn('<!-- ci-asked:', state.get('body', ''))

    def test_ci_asked_release_leaves_an_ask_that_is_not_its_own(self):
        # release_ask() (the end with no verdict) reads the PR live: a pin naming another head is that head's ask,
        # an unpinned label (a hand add, an older asker) stays unless the PR is still on the head this run asked for
        m = self.ci_module()
        head = self.g('rev-parse', 'HEAD')
        self.out.mkdir()   # the pin's removal writes the new body there, as a real run's out folder
        for body, live, kept in (('<!-- ci-asked: %s -->' % ('b' * 40), head, True),
                                 ('', 'c' * 40, True),
                                 ('', head, False),
                                 ('<!-- ci-asked: %s -->' % head, 'c' * 40, False)):
            with self.subTest(body=body[:24], live=live[:8]):
                ci = m.CI(self.wt, self.out, 1, False)
                ci.slug = 'example/checks'
                ci.claim_ask(head, 17)
                edits = []
                view = dict(body=body, headRefOid=live, labels=[dict(name='hold'), dict(name='ci-asked')])
                from unittest.mock import patch
                with patch.object(ci, 'data', return_value=view), \
                     patch.object(ci, 'gh', lambda *a, **k: edits.append(a) or ''):
                    ci.release_ask()
                self.assertEqual(not edits, kept, edits)
                self.assertFalse(ci.asked_ci)
        # a run that saw the head move (wait()'s head_moved: a local commit too) releases a pin still its own
        ci = m.CI(self.wt, self.out, 1, False)
        ci.slug = 'example/checks'
        ci.claim_ask(head, 17)
        ci.head_moved = True
        edits = []
        view.update(body='<!-- ci-asked: %s -->' % head, headRefOid=head)
        with patch.object(ci, 'data', return_value=view), \
             patch.object(ci, 'gh', lambda *a, **k: edits.append(a) or ''):
            ci.release_ask()
        self.assertEqual(len(edits), 1, edits)
        # a non-dict PR view (such as [] or None from a malformed API answer) fails open in unask_ci
        for live in (False, True):
            for bad_view in ([], None):
                with self.subTest(live=live, bad_view=repr(bad_view)):
                    ci = m.CI(self.wt, self.out, 1, False)
                    ci.slug = 'example/checks'
                    ci.claim_ask(head, 17)
                    edits = []
                    with patch.object(ci, 'data', return_value=bad_view), \
                         patch.object(ci, 'gh', lambda *a, **k: edits.append(a) or ''):
                        ci.unask_ci(17, head, live=live)
                    self.assertEqual(edits, [])
                    self.assertFalse(ci.asked_ci)
        # verdict_owed() holds only when this run's asked head is live on an open ready PR awaiting CI
        base_ci = lambda: self._asked_live_ci(m, head)
        self.assertTrue(base_ci().verdict_owed())
        for attr, val in (('asked_ci', False), ('live_ready_head', 'b' * 40), ('dirty_read', True),
                          ('pr_draft', True), ('no_verdict_end', True), ('red_judging', True), ('ci_green', True)):
            c = base_ci()
            setattr(c, attr, val)
            self.assertFalse(c.verdict_owed(), attr)

    def _asked_live_ci(self, m, head):
        ci = m.CI(self.wt, self.out, 1, False)
        ci.claim_ask(head, 17)
        ci.live_ready_head = head
        return ci

    def test_ci_asked_released_when_builder_pending_owes_no_verdict(self):
        # Under --builder, PENDING exits where push/draft/dirty/cancelled-whole/already-green leave no verdict owed
        # must still clear ci-asked + pin; only an open ready live PR (including lander-hold) keeps it
        m = self.ci_module()
        run = 'https://github.com/example/checks/actions/runs/9'
        unrun = dict(id=36, name='suite (a)', run_id=9, run_attempt=1, status='completed', conclusion='cancelled',
                     steps=[])
        def reset():
            self.tearDown(); self.doCleanups(); self.setUp()
            self.builder_contract()
            self.env.update(CHECK_CI_BACKOFF='0', CHECK_CI_RATE_BACKOFF='0', CHECK_CI_RATE_PAUSE_MAX='0')
        # a) refused push after ask_ci
        reset()
        self.set_state(pr=True, labels=[dict(name='hold')], push_refused=True)
        p = self.run_check('--builder')
        self.assertIn('PENDING CI', p.stdout, p.stdout + p.stderr)
        self.assertNotIn('ci-asked', self.labels_now())
        self.assertIsNone(m.ask_pin(json.loads(self.state.read_text()).get('body', '')))
        # b) created draft PR whose find_pr fails (released using pr create URL)
        reset()
        self.set_state(pr=False, hide_created_pr=True)
        p = self.run_check('--builder')
        self.assertIn('PENDING CI', p.stdout, p.stdout + p.stderr)
        self.assertNotIn('ci-asked', self.labels_now())
        self.assertIsNone(m.ask_pin(json.loads(self.state.read_text()).get('body', '')))
        # c) created draft PR whose pr ready is refused (still draft: GitHub runs no CI)
        reset()
        self.set_state(pr=False, ready_refused=True)
        p = self.run_check('--builder')
        self.assertIn('PENDING CI', p.stdout, p.stdout + p.stderr)
        state = json.loads(self.state.read_text())
        self.assertTrue(state['draft'])
        self.assertNotIn('ci-asked', self.labels_now())
        self.assertIsNone(m.ask_pin(state.get('body', '')))
        # d) --ci-pending also refuses PENDING while draft and releases ci-asked
        reset()
        self.set_state(pr=False, ready_refused=True)
        p = self.run_check('--ci-pending', '30')
        self.assertNotEqual(p.returncode, 4, p.stdout + p.stderr)
        self.assertNotIn('ci-asked', self.labels_now())
        # e) DIRTY read followed by retake whose lease push fails (or second DIRTY read raising Dirty)
        reset()
        self.advance_main()
        self.set_state(pr=True, ready=True, labels=[dict(name='hold')], dirty=True, lease_refused=True)
        p = self.run_check('--builder')
        self.assertIn('PENDING CI', p.stdout, p.stdout + p.stderr)
        self.assertNotIn('ci-asked', self.labels_now())
        self.assertIsNone(m.ask_pin(json.loads(self.state.read_text()).get('body', '')))
        reset()
        self.env['CHECK_CI_BUILDER'] = '1'
        moved = self.main_commit()
        self.set_state(pr=True, ready=True, labels=[dict(name='lander-hold')], dirty=True, main_moves_to=moved)
        mb = self.ci_module()
        rc, tick = self.run_main(mb, minutes='11')
        self.assertEqual(rc, mb.PENDING)
        self.assertEqual(tick, 360)
        self.assertIn('PR #17 reads DIRTY', (self.out / 'summary').read_text())
        self.assertNotIn('ci-asked', self.labels_now())
        self.assertIsNone(mb.ask_pin(json.loads(self.state.read_text()).get('body', '')))
        # f) CI run cancelled whole ending wait
        reset()
        self.set_state(pr=True, labels=[dict(name='hold')], rows=[['fail', run]], jobs={'36': unrun},
                       run_jobs={'9': ['36']}, rerun_refused=True)
        p = self.run_check('--builder')
        self.assertIn('PENDING CI', p.stdout, p.stdout + p.stderr)
        self.assertNotIn('ci-asked', self.labels_now())
        self.assertIsNone(m.ask_pin(json.loads(self.state.read_text()).get('body', '')))
        # f2) a job GitHub never started
        reset()
        self.set_state(pr=True, labels=[dict(name='hold')], rows=[['fail', self.JOB + '30']], jobs={'30': self.UNSTARTED})
        p = self.run_check('--builder')
        self.assertIn('hosted CI did not start', p.stdout, p.stdout + p.stderr)
        self.assertNotIn('ci-asked', self.labels_now())
        # g) reused green and fresh wait() green followed by a local input exceeding LOCAL_BOUND
        for reused_case in (True, False):
            with self.subTest(reused_case=reused_case):
                reset()
                self.overlay_lint()
                head = self.g('rev-parse', 'HEAD')
                self.env.update(CHECK_CI_LOCAL_BOUND='1', LINT_SLEEP='600')
                self.set_state(pr=True, pr_head=head if reused_case else self.g('rev-parse', 'HEAD~1'),
                               labels=[dict(name='hold'), dict(name='ci-asked')],
                               body='<!-- wharf-runs check --ci -->\n\n<!-- ci-asked: %s -->' % head)
                p = self.run_check('--builder')
                self.assertIn('PENDING CI', p.stdout, p.stdout + p.stderr)
                self.assertNotIn('ci-asked', self.labels_now())
                self.assertIsNone(m.ask_pin(json.loads(self.state.read_text()).get('body', '')))
        # h) positive control: launched PR with lander-hold owes a verdict when --builder hits wait timeout
        reset()
        self.env['CHECK_CI_BUILDER'] = '1'
        self.set_state(pr=True, ready=True, labels=[dict(name='lander-hold')], no_checks=True)
        mb = self.ci_module()
        rc, _ = self.run_main(mb)
        self.assertEqual(rc, mb.PENDING)
        self.assertIn('ci-asked', self.labels_now())

    def test_ci_asked_claim_and_unask_survive_signal_and_partial_edit(self):
        # Claiming pre_head + writing the pin before adding ci-asked + reaping _run_once()'s active child on SIGTERM
        # ensure partial failures and mid-edit SIGTERMs leave neither an unpinned ci-asked nor an orphaned gh write
        from unittest.mock import patch
        m = self.ci_module()
        real_gh = m.CI.gh
        # 1) Partial edits before push (H0 != H1): (a) label lands unpinned without pin update, (b) pin writes then add fails
        for partial_mode in ('unpinned_label', 'pin_only'):
            with self.subTest(partial_mode=partial_mode):
                self.tearDown(); self.doCleanups(); self.setUp()
                self.out.mkdir(exist_ok=True)
                self.set_state(pr=True, pr_head=self.g('rev-parse', 'HEAD~1'), labels=[dict(name='hold')])
                def partial_ask(ci, *args, **kwargs):
                    if partial_mode == 'unpinned_label' and args[:4] == ('pr', 'edit', '17', '--body-file'):
                        d = json.loads(self.state.read_text())
                        labels = [l for l in d.get('labels', []) if l.get('name') != 'ci-asked'] + [dict(name='ci-asked')]
                        d.update(asked=True, labels=labels)
                        self.state.write_text(json.dumps(d))
                        raise m.Unavailable('body edit failed after label write')
                    if partial_mode == 'pin_only' and args[:5] == ('pr', 'edit', '17', '--add-label', 'ci-asked'):
                        raise m.Unavailable('label add failed after body write')
                    return real_gh(ci, *args, **kwargs)
                with patch.object(m.CI, 'gh', partial_ask):
                    rc, _ = self.run_main(m)
                self.assertEqual(rc, 75)
                self.assertNotIn('ci-asked', self.labels_now())
                self.assertIsNone(m.ask_pin(json.loads(self.state.read_text()).get('body', '')))
        # 2) Bounce partial edits on HEAD with prior pin H0: writing pin before --add-label keeps H0 unmasked
        self.tearDown(); self.doCleanups(); self.setUp()
        self.out.mkdir(exist_ok=True)
        head = self.g('rev-parse', 'HEAD')
        old = self.g('rev-parse', 'HEAD~1')
        self.set_state(pr=True, pr_head=head, labels=[dict(name='hold'), dict(name='ci-asked')],
                       body='<!-- wharf-runs check --ci -->\n\n<!-- ci-asked: %s -->' % old)
        def partial_bounce(ci, *args, **kwargs):
            if args[:4] == ('pr', 'edit', '17', '--body-file'):
                raise m.Unavailable('body edit failed after bounce remove')
            return real_gh(ci, *args, **kwargs)
        with patch.object(m.CI, 'gh', partial_bounce):
            rc, _ = self.run_main(m)
        self.assertEqual(rc, 75)
        self.assertNotIn('ci-asked', self.labels_now())
        # 3) Real slow child gh subprocesses interrupted mid-edit via SIGTERM:
        #    - ask_check: SIGTERM to `check` while `gh pr edit 17 --add-label ci-asked` sleeps 30s reaps the child
        #      before release_ask(), so the orphaned gh never adds ci-asked later
        #    - ask_unpinned: `gh` adds ci-asked unpinned on H0 before pin write and sleeps 30s -> killed & cleared
        #    - unask: `gh pr edit 17 --remove-label ci-asked` sleeps 30s -> killed, then release_ask() clears it
        for mode in ('ask_check', 'ask_unpinned', 'unask', 'create', 'create_timeout'):
            with self.subTest(mode=mode):
                self.tearDown(); self.doCleanups(); self.setUp()
                self.out.mkdir(exist_ok=True)
                stub_gh = shutil.which('gh', path=self.env['PATH'])
                self.assertTrue(stub_gh)
                wrap_dir = self.root / ('wrap-' + mode)
                wrap_dir.mkdir(exist_ok=True)
                marker = self.root / ('mid-' + mode)
                once = self.root / ('once-' + mode)
                escaped = self.root / ('escaped-' + mode)
                pidfile = self.root / ('ghpid-' + mode)
                if mode in ('ask_check', 'ask_unpinned'):
                    self.set_state(pr=True, pr_head=self.g('rev-parse', 'HEAD~1'), labels=[dict(name='hold')])
                else:   # create: gh makes the PR, then is cut short before it answers
                    self.set_state(pr=mode == 'unask', labels=[dict(name='hold')])
                wrap = wrap_dir / 'gh'
                wrap.write_text(
                    '#!%s\n'
                    'import os, pathlib, subprocess, sys, time\n'
                    'a = sys.argv[1:]\n'
                    'mode, real_gh = %r, %r\n'
                    'marker, once, escaped, pidf = %r, %r, %r, %r\n'
                    'hit = False\n'
                    'if not pathlib.Path(once).exists():\n'
                    '    if mode == "ask_check" and a[:5] == ["pr", "edit", "17", "--add-label", "ci-asked"]:\n'
                    '        hit = True\n'
                    '    elif mode == "ask_unpinned" and len(a) >= 5 and a[:4] == ["pr", "edit", "17", "--body-file"]:\n'
                    '        hit = True\n'
                    '    elif mode == "unask" and a[:5] == ["pr", "edit", "17", "--remove-label", "ci-asked"]:\n'
                    '        hit = True\n'
                    '    elif mode.startswith("create") and a[:2] == ["pr", "create"]:\n'
                    '        hit = True\n'
                    'if hit:\n'
                    '    pathlib.Path(once).write_text("1")\n'
                    '    pathlib.Path(pidf).write_text(str(os.getpid()))\n'
                    '    if mode == "ask_unpinned":\n'
                    '        subprocess.run([real_gh, "pr", "edit", "17", "--add-label", "ci-asked", "--repo", a[-1]], check=True)\n'
                    '    if mode.startswith("create"):\n'
                    '        subprocess.run([real_gh] + a, check=True)\n'
                    '    pathlib.Path(marker).write_text("in-edit")\n'
                    '    time.sleep(30)\n'
                    '    pathlib.Path(escaped).write_text("ran")\n'
                    'os.execv(real_gh, [real_gh] + a)\n'
                    % (sys.executable, mode, stub_gh, str(marker), str(once), str(escaped), str(pidfile)))
                wrap.chmod(0o755)
                env = dict(self.env, PATH=str(wrap_dir) + ':' + self.env['PATH'])
                if mode == 'create_timeout':
                    env['CHECK_CI_CALL_TIMEOUT'] = '5'
                if mode == 'ask_check':
                    p = subprocess.Popen(['bash', str(B / 'check'), str(self.wt), '--out', str(self.out)],
                                         env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                else:
                    p = subprocess.Popen(
                        [sys.executable, str(B / 'check_ci.py'), str(self.wt), str(self.out), '1', '0'],
                        env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
                self.addCleanup(self.kill_group, p)
                for _ in range(300):
                    if marker.exists():
                        break
                    time.sleep(0.05)
                self.assertTrue(marker.exists())
                if mode != 'create_timeout':
                    p.send_signal(signal.SIGTERM)
                out, err = p.communicate(timeout=30)
                if mode == 'ask_check':
                    self.assertEqual(p.returncode, 143, out + err)
                    gh_pid = int(pidfile.read_text())
                    for _ in range(200):
                        try:
                            os.kill(gh_pid, 0)
                        except ProcessLookupError:
                            gh_dead = True
                            break
                        time.sleep(0.05)
                    else:
                        gh_dead = False
                    self.assertTrue(gh_dead, 'orphaned gh subprocess survived stop()')
                    for _ in range(200):
                        d_now = json.loads(self.state.read_text())
                        if m.ask_pin(d_now.get('body', '')) is None and not any(
                                l.get('name') == 'ci-asked' for l in d_now.get('labels', [])):
                            break
                        time.sleep(0.05)
                elif mode == 'create_timeout':
                    self.assertEqual(p.returncode, m.NO_ANSWER, out + err)
                else:
                    self.assertEqual(p.returncode, -signal.SIGTERM, out + err)
                self.assertFalse(escaped.exists(), 'slow gh child outlived SIGTERM cleanup')
                self.assertNotIn('ci-asked', self.labels_now())
                self.assertIsNone(m.ask_pin(json.loads(self.state.read_text()).get('body', '')))

    def test_lost_runner_reruns_once_then_ci_passes(self):
        # A preempted self-hosted VM fails jobs with GitHub's lost-communication annotation and no failed step:
        # rerun once with --failed and keep waiting across status links, multiple lost jobs, builder mode,
        # job links (with stale URL replacement), two runs, status lag, an unrun-cancel peer, and a pending sibling.
        run = 'https://github.com/example/checks/actions/runs/9'
        msg = 'The self-hosted runner: spot-vm-1 lost communication with the server. Verify the machine is running.'
        lost = dict(id=36, name='suite (a)', run_id=9, run_attempt=1, status='completed',
                    conclusion='failure', runner_name='spot-vm-1', steps=[])
        lost_mid = dict(lost, id=38, name='suite (b)',
                        steps=[dict(name='Set up job', conclusion='success'),
                               dict(name='Run suite', status='in_progress', conclusion=None)])
        unrun = dict(id=39, name='suite (c)', run_id=9, run_attempt=1, status='completed',
                     conclusion='cancelled', steps=[])
        for road in ('status', 'multi', 'builder', 'job', 'two runs', 'status lags green',
                     'with unrun cancel', 'beside pending'):
            with self.subTest(road=road):
                self.tearDown(); self.doCleanups(); self.setUp()
                if road == 'builder':
                    self.builder_contract()
                green = {str(100 + i): dict(id=100 + i, status='completed', conclusion='success') for i in range(28)}
                jobs = dict(green, **{'36': dict(lost)})
                run_jobs = {'9': ['36', *green]}
                notes = {'36': [dict(message=msg)]}
                rows = [['fail', run]]
                extra = {}
                if road == 'multi':
                    jobs['38'] = dict(lost_mid)
                    run_jobs['9'] = ['36', '38', *green]
                    notes['38'] = [dict(message='The self-hosted runner lost communication with the server')]
                elif road == 'job':
                    rows = [['fail', self.JOB + '36']]
                    extra = dict(rerun_replacements={'36': '37'}, rerun_active_reads=2, rerun_outcome='success')
                elif road == 'two runs':
                    jobs['37'] = dict(lost, id=37, run_id=90)
                    run_jobs['90'] = ['37']
                    notes['37'] = [dict(message=msg)]
                    rows = [['fail', run], ['fail', run + '0']]
                elif road == 'with unrun cancel':
                    jobs['39'] = dict(unrun)
                    run_jobs['9'] = ['36', '39', *green]
                elif road == 'beside pending':
                    rows = [['fail', run], ['pending', '']]
                    extra = dict(rows_by_poll={'3': [['pass', run], ['pass', '']]})
                self.set_state(pr=True, pushed=True, pre_green=True, rows=rows, jobs=jobs, run_jobs=run_jobs,
                               annotations=notes,
                               rerun_outcome=extra.pop('rerun_outcome', 'green'),
                               rerun_stale_reads=0 if road in ('status lags green', 'beside pending') else 2,
                               rerun_status_lag=2 if road == 'status lags green' else 0, **extra)
                m = self.ci_module()
                if road == 'builder':
                    self.env['CHECK_CI_BUILDER'] = '1'
                rc, tick = self.run_main(m, minutes='4', call_timeout=30.0)
                self.assertEqual(rc, 0)
                self.assertGreaterEqual(tick, 60 if road == 'beside pending' else 120)
                reruns = [e for e in self.events() if e[:3] == ['gh', 'run', 'rerun']]
                self.assertEqual(reruns, [['gh', 'run', 'rerun', r, '--failed', '--repo', 'example/checks']
                                          for r in (['9', '90'] if road == 'two runs' else ['9'])])
                self.assertFalse((self.out / 'ci-unavailable').exists())
                self.assertFalse((self.root / 'local').exists())
                summary = (self.out / 'summary').read_text()
                self.assertIn('DONE', summary)
                self.assertNotIn('rerunning failed jobs once', summary)

    def test_lost_runner_beside_real_failure_stays_red(self):
        # Any real failure (another suite, another context, a failed step, a timeout, or an earlier real failure
        # on an earlier attempt or earlier run on the same head) stays FAILED with zero reruns.
        run = 'https://github.com/example/checks/actions/runs/9'
        msg = 'The self-hosted runner lost communication with the server'
        lost = dict(id=36, name='suite (a)', run_id=9, run_attempt=1, status='completed',
                    conclusion='failure', runner_name='spot-vm-1', steps=[])
        real_fail = dict(id=31, name='suite (b)', run_id=9, run_attempt=1, status='completed',
                         conclusion='failure', runner_name='linux-2',
                         steps=[dict(name='Set up job', conclusion='success'), dict(name='suite', conclusion='failure')])
        timed_out = dict(id=38, name='suite (t)', run_id=9, run_attempt=1, status='completed',
                         conclusion='cancelled', runner_name='linux-2',
                         steps=[dict(name='Set up job', conclusion='success')])
        green = dict(id=33, name='suite (ok)', run_id=9, run_attempt=1, status='completed', conclusion='success')
        for road in ('other job failed', 'other job timed out', 'other context failed', 'step failed before loss',
                     'timeout annotation too', 'earlier attempt real fail', 'earlier run real fail',
                     'rerun ends real fail'):
            with self.subTest(road=road):
                self.tearDown(); self.doCleanups(); self.setUp()
                jobs = {'36': dict(lost), '33': dict(green)}
                run_jobs = {'9': ['36', '33']}
                notes = {'36': [dict(message=msg)]}
                rows = [['fail', run]]
                extra = {}
                if road == 'other job failed':
                    jobs['31'] = dict(real_fail)
                    run_jobs['9'] = ['36', '31', '33']
                elif road == 'other job timed out':
                    jobs['38'] = dict(timed_out)
                    run_jobs['9'] = ['36', '38', '33']
                    notes['38'] = [dict(message='The job running on runner box has exceeded the maximum execution time of 70 minutes.')]
                elif road == 'other context failed':
                    jobs['31'] = dict(real_fail, run_id=10)
                    rows = [['fail', run], ['fail', self.JOB.replace('/9/', '/10/') + '31']]
                elif road == 'step failed before loss':
                    jobs['36'] = dict(lost, steps=[dict(name='suite', conclusion='failure')])
                elif road == 'timeout annotation too':
                    notes['36'] = [dict(message=msg),
                                   dict(message='The job running on runner box has exceeded the maximum execution time of 70 minutes.')]
                elif road == 'earlier attempt real fail':
                    jobs['36'] = dict(lost, run_attempt=2)
                    extra = dict(run_attempts={'9': 2},
                                 attempts={'9': [dict(real_fail, id=41, name='suite (a)', run_attempt=1), jobs['36']]})
                elif road == 'earlier run real fail':
                    jobs['41'] = dict(real_fail, id=41, run_id=8)
                    run_jobs['8'] = ['41']
                    extra = dict(status_history=[dict(context='mac-tests', state='failure',
                                                      target_url='https://github.com/example/checks/actions/runs/8')])
                elif road == 'rerun ends real fail':
                    extra = dict(rerun_outcome='red')
                self.set_state(pr=True, pushed=True, rows=rows, jobs=jobs, run_jobs=run_jobs,
                               annotations=notes, **extra)
                rc, _ = self.run_main(self.ci_module(), minutes='2', call_timeout=30.0)
                self.assertEqual(rc, 1)
                reruns = [e for e in self.events() if e[:3] == ['gh', 'run', 'rerun']]
                self.assertEqual(len(reruns), 1 if road == 'rerun ends real fail' else 0)
                self.assertIn('FAILED', (self.out / 'summary').read_text())

    def test_lost_runner_requires_github_annotation_not_name_or_missing_log(self):
        # Runner name, empty steps, and HTTP 404 logs never classify a job as lost without GitHub's annotation.
        run = 'https://github.com/example/checks/actions/runs/9'
        job = dict(id=36, name='suite (a)', run_id=9, run_attempt=1, status='completed',
                   conclusion='failure', runner_name='spot-vm-1', steps=[])
        for road, notes, refused in (('no annotations', {}, False),
                                     ('unrelated annotation', {'36': [dict(message='Process completed with exit code 1.')]}, False),
                                     ('annotations refused', {}, True)):
            with self.subTest(road=road):
                self.tearDown(); self.doCleanups(); self.setUp()
                self.set_state(pr=True, pushed=True, rows=[['fail', run]], jobs={'36': dict(job)},
                               run_jobs={'9': ['36']}, annotations=notes, annotations_refused=refused,
                               job_logs={'36': 404}, log_failed='')
                rc, _ = self.run_main(self.ci_module(), minutes='2', call_timeout=30.0)
                self.assertEqual(rc, 1)
                self.assertFalse(any(e[:3] == ['gh', 'run', 'rerun'] for e in self.events()))
                self.assertIn('FAILED', (self.out / 'summary').read_text())
        # A deadline mid-read before annotations are read keeps existing_red True so a fail row is never cleared.
        m = self.ci_module()
        from unittest.mock import patch
        with patch.dict(os.environ, self.env, clear=True):
            ci = m.CI(str(self.wt), str(self.out), 1, False)
            ci.slug = 'example/checks'
            with patch.object(ci, '_api', lambda path: dict(status='completed')), \
                 patch.object(ci, '_pages', lambda path, key: [job]), \
                 patch.object(ci, 'job_annotations', lambda jid: (_ for _ in ()).throw(m.Deadline(m.WAIT_EXPIRED))), \
                 self.assertRaises(m.Deadline):
                m.ci_lost.lost_runner_whole(ci, [dict(name='mac-tests', bucket='fail', link=run)], 'h',
                                            m.Unavailable, m._transient_wait)
            self.assertTrue(ci.existing_red)

    def test_lost_runner_second_loss_and_refusals_do_not_loop(self):
        # A second loss on the same run (after our rerun, or already attempt 2, or via stale job link),
        # a refused/timed-out rerun, and a pending-sibling refusal all stop without looping and never read FAILED.
        run = 'https://github.com/example/checks/actions/runs/9'
        msg = 'The self-hosted runner lost communication with the server'
        lost = dict(id=36, name='suite (a)', run_id=9, run_attempt=1, status='completed',
                    conclusion='failure', runner_name='spot-vm-1', steps=[])
        green = dict(id=33, name='suite (ok)', run_id=9, run_attempt=1, status='completed', conclusion='success')
        for outcome in ('second loss', 'already attempt 2', 'stale job second loss', 'refused', 'timeout',
                        'refused beside pending then pass', 'refused beside pending then fail'):
            with self.subTest(outcome=outcome):
                self.tearDown(); self.doCleanups(); self.setUp()
                jobs = {'36': dict(lost), '33': dict(green)}
                run_jobs = {'9': ['36', '33']}
                notes = {'36': [dict(message=msg)]}
                rows = [['fail', run]]
                extra = {}
                if outcome == 'second loss':
                    extra = dict(rerun_outcome='lost')
                elif outcome == 'already attempt 2':
                    jobs['36'] = dict(lost, id=37, run_attempt=2)
                    run_jobs = {'9': ['37', '33']}
                    notes['37'] = [dict(message=msg)]
                    extra = dict(run_attempts={'9': 2}, attempts={'9': [dict(lost), jobs['36']]})
                elif outcome == 'stale job second loss':
                    rows = [['fail', self.JOB + '36']]
                    extra = dict(rerun_replacements={'36': '37'}, rerun_active_reads=1, rerun_outcome='lost')
                elif outcome == 'refused':
                    extra = dict(rerun_refused=True)
                elif outcome == 'refused beside pending then pass':
                    rows = [['fail', run], ['pending', '']]
                    extra = dict(rerun_refused=True, rows_by_poll={'3': [['fail', run], ['pass', '']]})
                elif outcome == 'refused beside pending then fail':
                    rows = [['fail', run], ['pending', '']]
                    jobs['50'] = dict(id=50, name='linux-tests', run_id=10, run_attempt=1, status='completed',
                                      conclusion='failure', steps=[dict(name='suite', conclusion='failure')])
                    extra = dict(rerun_refused=True,
                                 rows_by_poll={'3': [['fail', run], ['fail', self.JOB.replace('/9/', '/10/') + '50']]})
                self.set_state(pr=True, pushed=True, rows=rows, jobs=jobs, run_jobs=run_jobs,
                               annotations=notes, **extra)
                m = self.ci_module()
                from unittest.mock import patch
                real = m.CI.gh
                writes = []
                def gh(ci, *args, **kwargs):
                    if args[:2] == ('run', 'rerun'):
                        writes.append(args)
                        if outcome == 'timeout':
                            raise m.Timeout('command could not answer: gh run rerun (timed out)')
                    return real(ci, *args, **kwargs)
                with patch.object(m.CI, 'gh', gh):
                    rc, _ = self.run_main(m, minutes='4', call_timeout=30.0)
                want_writes = [] if outcome == 'already attempt 2' else [('run', 'rerun', '9', '--failed')]
                self.assertEqual(writes, want_writes)
                if outcome == 'refused beside pending then fail':
                    self.assertEqual(rc, 1)
                    self.assertIn('FAILED', (self.out / 'summary').read_text())
                    continue
                self.assertEqual(rc, 75)
                why = (self.out / 'ci-unavailable').read_text()
                self.assertIn('CI runner lost:', why)
                if 'refused' in outcome or outcome == 'timeout':
                    self.assertIn('rerun unavailable', why)
                else:
                    self.assertIn('rerun it', why)
                summary = (self.out / 'summary').read_text() if (self.out / 'summary').exists() else ''
                self.assertNotIn('FAILED', summary)
                self.assertNotIn('fakekey', why + summary)

    def test_lost_runner_never_reruns_running_nonrequired_or_stale_head_and_pending_owed(self):
        # Never rerun over a run still going, a nonrequired real failure, a wrong run head_sha, or a moved PR head;
        # and under --ci-pending, an accepted rerun keeps both marks (verdict owed) while a second loss does not.
        run = 'https://github.com/example/checks/actions/runs/9'
        msg = 'The self-hosted runner lost communication with the server'
        lost = dict(id=36, name='mac-tests', run_id=9, run_attempt=1, status='completed',
                    conclusion='failure', runner_name='spot-vm-1', steps=[])
        for road in ('run still going', 'other head', 'pr moved', 'nonrequired real fail',
                     'nonrequired in_progress', 'pending owed after rerun', 'pending not owed on second loss'):
            with self.subTest(road=road):
                self.tearDown(); self.doCleanups(); self.setUp()
                jobs = {'36': dict(lost)}
                run_jobs = {'9': ['36']}
                notes = {'36': [dict(message=msg)]}
                rows = [['fail', run]]
                extra = {}
                if road == 'run still going':
                    extra = dict(run_status={'9': 'in_progress'})
                elif road == 'other head':
                    extra = dict(run_heads={'9': 'f' * 40})
                elif road == 'pr moved':
                    extra = dict(moved_after=True)
                elif road == 'nonrequired real fail':
                    rows = [['fail', self.JOB + '36']]
                    jobs['37'] = dict(id=37, name='optional', run_id=9, run_attempt=1, status='completed',
                                      conclusion='failure', steps=[dict(name='suite', conclusion='failure')])
                    run_jobs = {'9': ['36', '37']}
                elif road == 'nonrequired in_progress':
                    rows = [['fail', self.JOB + '36']]
                    jobs['37'] = dict(id=37, name='optional', run_id=9, run_attempt=1, status='in_progress',
                                      conclusion=None, steps=[])
                    run_jobs = {'9': ['36', '37']}
                elif road == 'pending owed after rerun':
                    extra = dict(draft=True, pushed=False, rerun_outcome='')
                    self.env.update(CHECK_CI_PENDING='30', CHECK_CI_T0=str(int(time.time())))
                elif road == 'pending not owed on second loss':
                    jobs['36'] = dict(lost, id=37, run_attempt=2)
                    run_jobs = {'9': ['37']}
                    notes['37'] = [dict(message=msg)]
                    extra = dict(draft=True, pushed=False, run_attempts={'9': 2}, attempts={'9': [dict(lost), jobs['36']]})
                    self.env.update(CHECK_CI_PENDING='30', CHECK_CI_T0=str(int(time.time())))
                self.set_state(pr=True, pushed=extra.pop('pushed', True), rows=rows, jobs=jobs,
                               run_jobs=run_jobs, annotations=notes, **extra)
                rc, _ = self.run_main(self.ci_module(), minutes='2', call_timeout=30.0)
                reruns = [e for e in self.events() if e[:3] == ['gh', 'run', 'rerun']]
                if road == 'pending owed after rerun':
                    self.assertEqual(rc, 76)
                    self.assertEqual(len(reruns), 1)
                    self.assertTrue((self.out / 'summary').read_text().splitlines()[-1].endswith('is owed'))
                    self.assertTrue((self.out / 'ci-local-passed').exists())
                elif road == 'pr moved':
                    self.assertEqual(rc, 1)
                    self.assertEqual(reruns, [])
                    self.assertIn('CI head moved', (self.out / 'summary').read_text())
                elif road == 'nonrequired real fail':
                    self.assertEqual(rc, 1)   # a job link names one job: the run's real failure still stands
                    self.assertEqual(reruns, [])
                    self.assertIn('FAILED', (self.out / 'summary').read_text())
                else:
                    self.assertEqual(rc, 75)
                    self.assertEqual(reruns, [])
                    if road != 'run still going':
                        self.assertIn('CI runner lost:', (self.out / 'ci-unavailable').read_text())

    def test_lost_runner_mixed_with_other_no_verdict_contexts(self):
        # Mixed no-verdict contexts: lost runner beside never-started is no verdict (never FAILED), and lost runner
        # beside an unrun cancel reruns both runs once and passes when both turn green.
        run = 'https://github.com/example/checks/actions/runs/9'
        msg = 'The self-hosted runner lost communication with the server'
        lost = dict(id=36, name='suite (a)', run_id=9, run_attempt=1, status='completed',
                    conclusion='failure', runner_name='spot-vm-1', steps=[])
        self.set_state(pr=True, rows=[['fail', run], ['fail', self.JOB + '30']],
                       jobs={'36': dict(lost), '30': self.UNSTARTED}, run_jobs={'9': ['36']},
                       annotations={'36': [dict(message=msg)]})
        p = self.pending(why='hosted CI did not start: linux-tests — the job has no steps and no runner')
        self.assertIn('(beside a lost runner)', p.stdout)
        self.tearDown(); self.doCleanups(); self.setUp()
        unrun = dict(id=37, name='suite (b)', run_id=90, run_attempt=1, status='completed',
                     conclusion='cancelled', steps=[])
        self.set_state(pr=True, pushed=True, pre_green=True, rows=[['fail', run], ['fail', run + '0']],
                       jobs={'36': dict(lost), '37': dict(unrun)}, run_jobs={'9': ['36'], '90': ['37']},
                       annotations={'36': [dict(message=msg)]}, rerun_outcome='green', rerun_stale_reads=1)
        rc, _ = self.run_main(self.ci_module(), minutes='4', call_timeout=30.0)
        self.assertEqual(rc, 0)
        reruns = [e for e in self.events() if e[:3] == ['gh', 'run', 'rerun']]
        self.assertEqual(reruns, [['gh', 'run', 'rerun', '9', '--failed', '--repo', 'example/checks'],
                                  ['gh', 'run', 'rerun', '90', '--failed', '--repo', 'example/checks']])

    def test_lost_runner_counts_from_first_check_attempt(self):
        # A landing `check` started by start_whole is attempt 2 (attempt 1 was `check (round)`), so a lost runner on
        # attempt 2 is rerun once, while attempt 3 or attempt 2 after an attempt-1 `check` is refused.
        m = self.ci_module()
        head = 'a' * 40
        row = dict(name='check', bucket='fail', link='https://github.com/acme/widget/actions/runs/8/job/20')
        msg = 'The self-hosted runner lost communication with the server'
        def run_case(attempt, all_attempt_jobs):
            ci = m.CI(self.wt, self.out, 1, False)
            ci.slug, wrote = 'acme/widget', []
            lost = dict(id=20, name='check', status='completed', conclusion='failure', run_attempt=attempt, steps=[])
            ci.lost_jobs[ci._red_key(head, row)] = [lost]
            ci._api = lambda path: dict(id=8, head_sha=head, status='completed', run_attempt=attempt)
            ci._pages = lambda path, key: all_attempt_jobs if 'filter=all' in path else [lost]
            ci.job_annotations = lambda jid: [dict(message=msg)]
            ci.gh = lambda *a, **k: wrote.append(a)
            ok = m.ci_lost.rerun_lost(ci, [row], head, m.Unavailable, m._transient_wait, m.unrun_cancel, m.GREEN)
            return ok, wrote
        ok, wrote = run_case(2, [dict(name='check (round)', run_attempt=1), dict(name='check', run_attempt=2)])
        self.assertEqual((ok, wrote), (True, [('run', 'rerun', '8', '--failed')]))
        ok, wrote = run_case(3, [dict(name='check (round)', run_attempt=1), dict(name='check', run_attempt=2),
                                 dict(name='check', run_attempt=3)])
        self.assertEqual((ok, wrote), (False, []))
        ok, wrote = run_case(2, [dict(name='check', run_attempt=1), dict(name='check', run_attempt=2)])
        self.assertEqual((ok, wrote), (False, []))

    def test_lost_runner_unrerun_beside_pending_is_not_owed(self):
        # Under --ci-pending, a deadline expiring while a lost-runner run has not been rerun (refused or a second
        # loss beside a pending sibling) owes no verdict and releases ci-asked; an accepted rerun still owes it.
        m = self.ci_module()
        head = 'b' * 40
        link = 'https://github.com/acme/widget/actions/runs/9'
        for road in ('refused', 'second loss', 'accepted'):
            with self.subTest(road=road):
                self.tearDown(); self.doCleanups(); self.setUp()
                self.out.mkdir(parents=True, exist_ok=True)
                ci = m.CI(self.wt, self.out, 1, False)
                ci.pending = time.monotonic() + 30
                ci.pushed, ci.pushed_head, ci.live_ready_head = True, head, head
                ci.local_all_passed = True
                ci.claim_ask(head, 17)
                attempt = 2 if road == 'second loss' else 1
                key = (head, 'ci/circleci: check-linux', 'fail', link, attempt)
                ci.void_lost[key] = 'ci/circleci: check-linux (run 9)'
                if road == 'accepted':
                    ci.lost_reruns[(head, '9')] = 1
                elif road == 'second loss':
                    ci.lost_reruns[(head, '9')] = 1
                    ci.lost_jobs[key] = [dict(id=37, run_attempt=2)]
                else:
                    ci.lost_rerun_err[(head, '9')] = 'command refused: gh run rerun (exit 1)'
                ci.check = lambda: (_ for _ in ()).throw(m.Deadline(m.WAIT_EXPIRED))
                rc = m.settle(ci)
                if road == 'accepted':
                    self.assertEqual(rc, m.PENDING)
                    self.assertTrue(ci.verdict_owed())
                    self.assertTrue((self.out / 'ci-local-passed').exists())
                else:
                    self.assertEqual(rc, m.NO_ANSWER)
                    self.assertFalse(ci.verdict_owed())
                    self.assertFalse((self.out / 'ci-local-passed').exists())

    def test_lost_runner_same_run_with_unrun_cancel_reruns_once_and_resolves_both(self):
        # One workflow run carrying both a required lost-runner job and a required unrun-cancel job reruns once
        # through rerun_lost (never rejected by rerun_cancelled), resolves both stale job links via rerun_job,
        # and still reports a second unrun cancel on attempt 2 rather than waiting forever.
        m = self.ci_module()
        head = 'c' * 40
        msg = 'The self-hosted runner lost communication with the server'
        lost_row = dict(name='job-a', bucket='fail', link='https://github.com/acme/widget/actions/runs/9/job/36')
        cancel_row = dict(name='job-b', bucket='cancel', link='https://github.com/acme/widget/actions/runs/9/job/39')
        job_a = dict(id=36, name='job-a', run_id=9, run_attempt=1, status='completed', conclusion='failure',
                     runner_name='spot-vm-1', steps=[])
        job_b = dict(id=39, name='job-b', run_id=9, run_attempt=1, status='completed', conclusion='cancelled', steps=[])
        ci = m.CI(self.wt, self.out, 1, False)
        ci.slug, wrote = 'acme/widget', []
        jobs_by_id = {'36': job_a, '39': job_b}
        run_obj = dict(id=9, head_sha=head, status='completed', run_attempt=1)
        run_jobs = [job_a, job_b]
        ci._api = lambda path: run_obj if path.endswith('/runs/9') else jobs_by_id[path.rsplit('/', 1)[-1]]
        ci._pages = lambda path, key: [] if 'check-runs' in path else run_jobs
        ci.job_annotations = lambda jid: [dict(message=msg)] if jid == 36 else []
        ci.same_head = lambda number, h: True
        ci.gh = lambda *a, **k: wrote.append(a)
        label = ci._void_reds([lost_row, cancel_row], head)
        self.assertIn('job-a (run 9)', label)
        self.assertIn('job-b (run 9)', label)
        moved = m.ci_lost.handle_void(ci, 17, head, [[lost_row], [cancel_row]], [lost_row, cancel_row], label,
                                      m.Unavailable, m.Deadline, m._transient_wait, m.unrun_cancel, m.GREEN, m.TERMINAL)
        self.assertIsNone(moved)
        self.assertEqual(wrote, [('run', 'rerun', '9', '--failed')])
        self.assertEqual(ci.void_cancels, {})
        # Before attempt 2 appears, both the lost job and its sibling cancelled job resolve to pending.
        self.assertEqual(ci.rerun_job(lost_row, head)['bucket'], 'pending')
        self.assertEqual(ci.rerun_job(cancel_row, head)['bucket'], 'pending')
        # Attempt 2: job-a passes, job-b is unrun-cancelled again -> must report no verdict, never loop or hang.
        job_a2 = dict(job_a, id=46, run_attempt=2, conclusion='success', steps=[dict(name='s', conclusion='success')])
        job_b2 = dict(job_b, id=49, run_attempt=2, conclusion='cancelled', steps=[])
        jobs_by_id.update({'46': job_a2, '49': job_b2})
        run_obj.update(run_attempt=2)
        run_jobs[:] = [job_a2, job_b2]
        resolved_b = ci.rerun_job(cancel_row, head)
        self.assertEqual(resolved_b['bucket'], 'cancel')
        self.assertTrue(resolved_b['link'].endswith('/job/49'))
        label2 = ci._void_reds([resolved_b], head)
        self.assertEqual(label2, 'job-b (run 9)')
        with self.assertRaises(m.Unavailable) as ctx:
            m.ci_lost.handle_void(ci, 17, head, [[dict(lost_row, bucket='pass')], [resolved_b]], [resolved_b], label2,
                                  m.Unavailable, m.Deadline, m._transient_wait, m.unrun_cancel, m.GREEN, m.TERMINAL)
        self.assertIn('CI run cancelled whole: job-b (run 9); rerun it', str(ctx.exception))
        self.assertEqual(len(wrote), 1)

    def test_lost_runner_unrerun_beside_pending_never_leaves_local_passed(self):
        # Full --ci-pending ask (round=False) through complete() + wait_checks() + settle(): an unrerun
        # lost-runner red (refused rerun or attempt-2 second loss) beside a pending `check` must never let
        # set_whole_unstarted or mark_inputs_passed recreate ci-local-passed mid-wait, during handle_void, or at settle.
        m = self.ci_module()
        head = 'd' * 40
        link = 'https://github.com/acme/widget/actions/runs/9'
        msg = 'The self-hosted runner lost communication with the server'
        for road in ('refused', 'second loss', 'late local inputs', 'during handle_void'):
            with self.subTest(road=road):
                self.tearDown(); self.doCleanups(); self.setUp()
                self.out.mkdir(parents=True, exist_ok=True)
                ci = m.CI(self.wt, self.out, 1, False)
                ci.slug, ci.round = 'acme/widget', False
                ci.pending = time.monotonic() + 30
                ci.live_ready_head = head
                ci.claim_ask(head, 17)
                attempt = 2 if road == 'second loss' else 1
                lost = dict(id=37 if attempt == 2 else 36, name='suite (a)', run_id=9, run_attempt=attempt,
                            status='completed', conclusion='failure', runner_name='spot-vm-1', steps=[])
                if road == 'second loss':
                    ci.lost_reruns[(head, '9')] = 1
                rows = [dict(name='check', bucket='pending', link=''),
                        dict(name='ci/circleci: check-linux', bucket='fail', link=link)]
                ci.same_head = lambda number, h: True
                ci.head_glance = lambda number, h: True
                ci.red_why = lambda reds, h: ''
                ci.checks = lambda number, head=None, names=None: rows
                ci._api = lambda path: dict(id=9, head_sha=head, status='completed', run_attempt=attempt)
                ci._pages = lambda path, key: [lost] if '/jobs?' in path else []
                ci.job_annotations = lambda jid: [dict(message=msg)]
                during_seen = []
                def gh(*args, **kwargs):
                    if args[:2] == ('run', 'rerun'):
                        if road == 'during handle_void':
                            ci.mark_inputs_passed({1: 0}, ['true'])
                            during_seen.append((self.out / 'ci-local-passed').exists())
                        raise m.Unavailable('command refused: gh run rerun (exit 1)')
                    return ''
                ci.gh = gh
                mid_seen = []
                def pause(check_due, head_due, deadline):
                    if road == 'late local inputs':
                        ci.mark_inputs_passed({1: 0}, ['true'])
                    mid_seen.append((self.out / 'ci-local-passed').exists())
                    raise m.Deadline(m.WAIT_EXPIRED)
                ci.wait_pause = pause
                ci.check = lambda: ci.complete(17, head, ['check', 'ci/circleci: check-linux'], ['true'])
                rc = m.settle(ci)
                self.assertEqual(rc, m.NO_ANSWER)
                self.assertTrue(ci.no_verdict_end)
                self.assertFalse(ci.verdict_owed())
                self.assertEqual(mid_seen, [False])
                if road == 'during handle_void':
                    self.assertEqual(during_seen, [False])
                self.assertFalse((self.out / 'ci-local-passed').exists())
                self.assertTrue((self.out / 'ci-pushed').exists())
                why = (self.out / 'ci-unavailable').read_text()
                self.assertTrue(why.startswith('CI runner lost:'), why)
                if road == 'second loss':
                    self.assertIn('rerun it', why)
                else:
                    self.assertIn('rerun unavailable', why)

    def test_lost_runner_unrerun_beside_pending_builder_matches_no_verdict_coming(self):
        # Under --builder, a deadline or transient error while an unrerun lost-runner red stands beside a pending
        # sibling rewrites settle's summary to `PENDING CI — CI runner lost: ...` so run-vendor's NO_VERDICT_COMING
        # pushes a new head instead of retaining checked_tip on the dead head whose ci-asked was released.
        m = self.ci_module()
        head = 'e' * 40
        link = 'https://github.com/acme/widget/actions/runs/9'
        msg = 'The self-hosted runner lost communication with the server'
        for road in ('refused timeout', 'second loss timeout', 'refused error'):
            with self.subTest(road=road):
                self.tearDown(); self.doCleanups(); self.setUp()
                self.out.mkdir(parents=True, exist_ok=True)
                ci = m.CI(self.wt, self.out, 1, False)
                ci.slug, ci.builder, ci.on_road = 'acme/widget', True, True
                ci.live_ready_head = head
                ci.claim_ask(head, 17)
                attempt = 2 if road == 'second loss timeout' else 1
                lost = dict(id=37 if attempt == 2 else 36, name='suite (a)', run_id=9, run_attempt=attempt,
                            status='completed', conclusion='failure', runner_name='spot-vm-1', steps=[])
                if attempt == 2:
                    ci.lost_reruns[(head, '9')] = 1
                rows = [dict(name='check', bucket='pending', link=''),
                        dict(name='ci/circleci: check-linux', bucket='fail', link=link)]
                ci.same_head = lambda number, h: True
                ci.head_glance = lambda number, h: True
                ci.red_why = lambda reds, h: ''
                ci.checks = lambda number, head=None, names=None: rows
                ci._api = lambda path: dict(id=9, head_sha=head, status='completed', run_attempt=attempt)
                ci._pages = lambda path, key: [lost] if '/jobs?' in path else []
                ci.job_annotations = lambda jid: [dict(message=msg)]
                def gh(*args, **kwargs):
                    if args[:2] == ('run', 'rerun'):
                        raise m.Unavailable('command refused: gh run rerun (exit 1)')
                    return ''
                ci.gh = gh
                def pause(check_due, head_due, deadline):
                    if road == 'refused error':
                        raise m.Unavailable('API 503')
                    raise m.Deadline(m.WAIT_EXPIRED)
                ci.wait_pause = pause
                ci.check = lambda: ci.complete(17, head, ['check', 'ci/circleci: check-linux'], [])
                rc = m.settle(ci)
                self.assertEqual(rc, m.PENDING)
                self.assertTrue(ci.no_verdict_end)
                self.assertFalse(ci.verdict_owed())
                last = (self.out / 'summary').read_text().splitlines()[-1]
                self.assertTrue(last.startswith('PENDING CI \u2014 CI runner lost:'), last)
                if attempt == 2:
                    self.assertIn('rerun it', last)
                else:
                    self.assertIn('rerun unavailable', last)

    def test_lost_runner_later_reads_keep_the_right_end(self):
        # The landing review's states, each over several polls: a rerun GitHub never starts is no verdict; a jobs list
        # one poll behind its run costs no rerun, whether or not a sibling is pending; a peer that fails for real once the
        # run ends is a red, first loss or second, whatever was stored about a rerun before, whatever still waits and
        # in whichever run it is; an error of check's own beside a cached loss is still named; and a
        # rerun request that timed out but was taken keeps the wait, while one never taken owes no verdict.
        m = self.ci_module()
        head = 'a' * 40
        run = 'https://github.com/acme/widget/actions/runs/9'
        note = [dict(message='The self-hosted runner lost communication with the server')]
        done = dict(run_id=9, run_attempt=1, status='completed')
        lost = dict(done, id=36, name='check', conclusion='failure', runner_name='spot-vm-1', steps=[])
        again = dict(lost, id=46, run_attempt=2)
        opt = dict(done, id=37, name='optional', conclusion='success', runner_name='vm-2', steps=[])
        bad = dict(opt, conclusion='failure', steps=[dict(name='suite', conclusion='failure')])
        going = dict(opt, status='in_progress', conclusion=None)
        unborn = dict(again, runner_name=None)
        queued = dict(again, status='queued', conclusion=None)
        # each poll: (the run's status, its attempt, its jobs); the last one repeats
        roads = {
            'never started': ([('completed', 1, [lost, opt]), ('completed', 2, [unborn, opt])], False),
            'list lags': ([('completed', 1, [lost, going]), ('completed', 1, [lost, opt])], False),
            'list lags beside pending': ([('completed', 1, [lost, going]), ('completed', 1, [lost, opt])], True),
            'peer fails as the run ends': ([('in_progress', 1, [lost, going]), ('completed', 1, [lost, bad])], True),
            'peer fails beside a second loss': ([('completed', 1, [lost, opt]),
                                                 ('completed', 2, [again, dict(bad, run_attempt=2)])], False),
            'peer fails beside a second loss, a sibling pending': (
                [('completed', 1, [lost, opt]), ('completed', 2, [again, dict(bad, run_attempt=2)])], True),
            'peer fails after a stored no': (
                [('in_progress', 2, [again, dict(going, run_attempt=2)]),
                 ('completed', 2, [again, dict(bad, run_attempt=2)])], True),
            'peer fails after a timed out request': (
                [('completed', 1, [lost, opt]), ('completed', 2, [again, dict(bad, run_attempt=2)])], True),
            'peer fails in the second run': ([('completed', 2, [again, dict(opt, run_attempt=2)])], False),
            'own error': ([('completed', 1, [lost, opt])], True),
            'timed out, taken': ([('completed', 1, [lost, opt]), ('completed', 2, [queued, opt])], True),
            'timed out, taken, run link': ([('completed', 1, [lost, opt]), ('completed', 2, [queued, opt])], True),
            'timed out, not taken': ([('completed', 1, [lost, opt])], True),
        }
        for road, (states, beside) in roads.items():
            with self.subTest(road=road):
                self.tearDown(); self.doCleanups(); self.setUp()
                self.out.mkdir(parents=True, exist_ok=True)
                ci = m.CI(self.wt, self.out, 1, False)
                ci.slug, ci.round, ci.on_road = 'acme/widget', False, True
                ci.live_ready_head = head
                polls, writes = [0], []
                link = (run if road.endswith('run link') else
                        run + ('/job/46' if road.endswith(('stored no', 'second run')) else '/job/36'))
                # a second required job, lost beside a real failure in a run of its own, listed after the first
                other = [dict(lost, id=50, name='b', run_id=10), dict(bad, id=51, run_id=10)]
                now = lambda: states[min(polls[0], len(states)) - 1]
                def checks(number, head=None, names=None):
                    polls[0] += 1
                    if road == 'own error' and polls[0] == 2:
                        raise KeyError('boom')
                    rows = [dict(name='check', bucket='fail', link=link)]
                    if road.endswith('second run'):
                        rows.append(dict(name='b', bucket='fail', link=run[:-1] + '10/job/50'))
                    if beside:
                        rows.append(dict(name='mac-tests', bucket='pending', link=''))
                    return ci.pend_going(rows, head)
                def api(path):
                    if path.endswith('/runs/9'):
                        return dict(id=9, head_sha=head, status=now()[0], run_attempt=now()[1])
                    if path.endswith('/runs/10'):
                        return dict(id=10, head_sha=head, status='completed', run_attempt=1)
                    jid = int(path.rsplit('/', 1)[1])
                    return next(j for j in [lost, *other, *now()[2]] if j['id'] == jid)
                def pages(path, key):
                    if '/runs/10/' in path:
                        return other
                    if key == 'check_runs':
                        return [] if 'check_name=b&' in path else [lost, *[j for j in now()[2] if j['name'] == 'check' and j['id'] != 36]]
                    if 'filter=all' in path:
                        return [lost, *[j for j in now()[2] if j['id'] != 36]]
                    return now()[2] if '/jobs?' in path else []
                def gh(*args, **kwargs):
                    if args[:2] == ('run', 'rerun'):
                        writes.append(args)
                        if 'timed out' in road:
                            raise m.Timeout('command could not answer: gh run rerun (timed out)')
                        if road == 'own error':
                            raise m.Unavailable('command refused: gh run rerun (exit 1)')
                    return ''
                def pause(check_due, head_due, deadline):
                    if polls[0] >= 4:
                        raise m.Deadline(m.WAIT_EXPIRED)
                ci.same_head = ci.head_glance = lambda number, h: True
                ci.checks, ci._api, ci._pages, ci.gh, ci.wait_pause = checks, api, pages, gh, pause
                ci.next_check = lambda last_check, interval: 0.0   # a poll is due at once: no real minute passes
                ci.job_annotations = lambda jid: note if jid in (36, 50) or (jid == 46 and road != 'never started') else []
                real_run = ci.run
                ci.run = lambda *a, **k: '[]' if str(a[-1]).endswith('/annotations') else real_run(*a, **k)
                ci.red_rows = ci.hold_reds = lambda failures: None
                ci.start_whole = lambda *a, **k: None
                ci.unask_ci = lambda *a, **k: None
                names = ['check', *(['b'] if road.endswith('second run') else []), *(['mac-tests'] if beside else [])]
                ci.check = lambda: ci.complete(17, head, names, [])
                rc = m.settle(ci)
                read = lambda name: (self.out / name).read_text() if (self.out / name).exists() else ''
                if road.startswith('peer fails'):
                    self.assertEqual(rc, 1)
                    self.assertIn('FAILED', read('summary'))
                    self.assertEqual(len(writes), 1 if 'second loss' in road or 'timed out' in road else 0)
                    continue
                self.assertEqual(rc, m.NO_ANSWER, read('summary'))
                self.assertNotIn('FAILED', read('summary'))
                self.assertEqual(writes, [('run', 'rerun', '9', '--failed')])
                why = read('ci-unavailable')
                if road == 'never started':
                    self.assertTrue(why.startswith('hosted CI did not start:'), why)
                elif road == 'own error':
                    self.assertTrue(why.startswith('CI runner lost:'), why)
                    self.assertIn('internal error: KeyError', why)
                elif road == 'timed out, not taken':
                    self.assertTrue(why.startswith('CI runner lost:'), why)
                    self.assertTrue(ci.no_verdict_end)
                else:
                    self.assertIn(m.WAIT_EXPIRED, why)
                    self.assertFalse(ci.no_verdict_end)

    def test_lost_runner_in_progress_job_link_keeps_void_lost_under_pending(self):
        # A completed job-link lost-runner red whose workflow run still has an in_progress nonrequired sibling must
        # stay in ci.void_lost (never popped) for both attempt-1 (previous is None) and attempt-2 second-loss
        # (job_attempt > previous), so --ci-pending never reports a verdict owed, and poll 2 still reruns attempt 1
        # once the workflow run completes.
        m = self.ci_module()
        head = '1' * 40
        msg = 'The self-hosted runner lost communication with the server'
        for road in ('attempt1 in_progress', 'attempt2 in_progress', 'attempt1 completes poll2'):
            with self.subTest(road=road):
                self.tearDown(); self.doCleanups(); self.setUp()
                self.out.mkdir(parents=True, exist_ok=True)
                ci = m.CI(self.wt, self.out, 1, False)
                ci.slug, ci.round = 'acme/widget', False
                ci.pending = time.monotonic() + 30
                ci.live_ready_head = head
                ci.claim_ask(head, 17)
                attempt = 2 if road == 'attempt2 in_progress' else 1
                jid = 37 if attempt == 2 else 36
                link = 'https://github.com/acme/widget/actions/runs/9/job/%d' % jid
                lost = dict(id=jid, name='check', run_id=9, run_attempt=attempt, status='completed',
                            conclusion='failure', runner_name='spot-vm-1', steps=[])
                opt = dict(id=38, name='macos (advisory)', run_id=9, run_attempt=attempt, status='in_progress',
                           conclusion=None, steps=[])
                if attempt == 2:
                    ci.lost_reruns[(head, '9')] = 1
                row = dict(name='check', bucket='fail', link=link)
                polls = [0]
                gh_calls = []
                ci.same_head = lambda number, h: True
                ci.head_glance = lambda number, h: True
                ci.red_why = lambda reds, h: ''
                def checks(number, head=None, names=None):
                    polls[0] += 1
                    if road == 'attempt1 completes poll2' and polls[0] >= 3:
                        return [dict(name='check', bucket='pass', link=link)]
                    return [row]
                ci.checks = checks
                def api(path):
                    if path.endswith('/runs/9'):
                        if road == 'attempt1 completes poll2' and polls[0] >= 2:
                            return dict(id=9, head_sha=head, status='completed', run_attempt=1)
                        return dict(id=9, head_sha=head, status='in_progress', run_attempt=attempt)
                    return lost
                ci._api = api
                def pages(path, key):
                    if '/jobs?' in path:
                        if road == 'attempt1 completes poll2' and polls[0] >= 2:
                            return [lost, dict(opt, status='completed', conclusion='success')]
                        return [lost, opt]
                    return []
                ci._pages = pages
                ci.job_annotations = lambda job_id: [dict(message=msg)]
                ci.gh = lambda *a, **k: gh_calls.append(a)
                ci.unask_ci = lambda *a, **k: None
                ci.next_check = lambda last_check, interval: last_check
                mid_seen = []
                def pause(check_due, head_due, deadline):
                    mid_seen.append((self.out / 'ci-local-passed').exists())
                    if road != 'attempt1 completes poll2' or polls[0] >= 3:
                        raise m.Deadline(m.WAIT_EXPIRED)
                ci.wait_pause = pause
                ci.check = lambda: ci.complete(17, head, ['check'], ['true'])
                rc = m.settle(ci)
                if road == 'attempt1 completes poll2':
                    self.assertEqual(rc, 0)
                    self.assertEqual(gh_calls, [('run', 'rerun', '9', '--failed')])
                    self.assertEqual(mid_seen[0], False)
                else:
                    self.assertEqual(rc, m.NO_ANSWER)
                    self.assertTrue(ci.no_verdict_end)
                    self.assertFalse(ci.verdict_owed())
                    self.assertEqual(gh_calls, [])
                    self.assertTrue(bool(ci.void_lost))
                    self.assertEqual(mid_seen, [False])
                    self.assertFalse((self.out / 'ci-local-passed').exists())
                    self.assertTrue((self.out / 'ci-unavailable').read_text().startswith('CI runner lost:'))
        # settle() itself also unmarks a pre-existing ci-local-passed whenever ci.no_verdict_end becomes True.
        self.tearDown(); self.doCleanups(); self.setUp()
        self.out.mkdir(parents=True, exist_ok=True)
        ci = m.CI(self.wt, self.out, 1, False)
        ci.pending = time.monotonic() + 30
        ci.pushed, ci.pushed_head, ci.live_ready_head = True, head, head
        ci.local_all_passed = True
        ci.mark('ci-local-passed', '1')
        ci.void_lost[(head, 'check', 'fail', 'https://github.com/acme/widget/actions/runs/9/job/36', None)] = 'check (run 9)'
        ci.check = lambda: (_ for _ in ()).throw(m.Deadline(m.WAIT_EXPIRED))
        self.assertEqual(m.settle(ci), m.NO_ANSWER)
        self.assertTrue(ci.no_verdict_end)
        self.assertFalse((self.out / 'ci-local-passed').exists())

suite = (unittest.defaultTestLoader.loadTestsFromNames(sys.argv[1:], module=sys.modules[__name__])
         if len(sys.argv) > 1 else unittest.defaultTestLoader.loadTestsFromTestCase(CheckCI))
# each case has a repo, HOME and stubs of its own: a few processes share them out (beside.py)
sys.path.insert(0, str(B.parent / 'tests'))
import beside
ran = beside.cases(suite)
if ran:
    print('check --ci: all %d cases passed' % ran)
sys.exit(not ran)
PY
