"""Sweep git-call budgets and immutable proof memos. Run inside test_after.sh's owned fixture."""
import contextlib
import copy
import datetime
import importlib.util
import io
import json
import multiprocessing
import os
import subprocess
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

QB, T = sys.argv[1], Path(sys.argv[2])
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/tests"))
import own_config
own_config.own(T, "test_after.sh")
sys.dont_write_bytecode = True
loader = SourceFileLoader("queue_scans", QB)
q = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(q)
lm = q.landed_mod()
rc = lm._mod("landed_rc", lm.HERE / "dispatch-rc")
root = T / "scan-fixture"
root.mkdir()
seed, origin, share = root / "seed", root / "origin.git", root / "share"
real_run = subprocess.run


def git(repo, *args, input=None):
    r = real_run(["git", "-C", str(repo), *args], input=input, text=True, capture_output=True, check=True)
    return r.stdout.strip()


seed.mkdir()
git(seed, "init", "-q", "-b", "main")
(seed / "f").write_text("base\n")
git(seed, "add", ".")
git(seed, "commit", "-qm", "base")
base = git(seed, "rev-parse", "HEAD")
# More than the old 500-path chunk, including literal metacharacters, deletions and nested paths.
for i in range(600):
    (seed / ("p%03d" % i)).write_text("work\n")
(seed / "f").unlink()
(seed / "a[*]").write_text("literal\n")
(seed / "nested").mkdir()
(seed / "nested/x").write_text("nested\n")
git(seed, "add", "-A")
tree = git(seed, "write-tree")
branches = {}
for i in range(75):
    tip = git(seed, "commit-tree", tree, "-p", base, input="work %d\n" % i)
    branch = "claude/laptop/2026-12-08-scan-%d" % i
    git(seed, "update-ref", "refs/heads/" + branch, tip)
    branches[branch] = tip
git(seed, "reset", "--hard", "-q", base)
for i in range(20):
    (seed / "p000").write_text("other work %d\n" % i)
    git(seed, "add", ".")
    git(seed, "commit", "-qm", "unrelated main work %d" % i)
main = git(seed, "rev-parse", "HEAD")
real_run(["git", "clone", "-q", "--bare", str(seed), str(origin)], check=True)
repos = []
for name in ("acct-owner", "acct-one", "acct-two"):
    repo = root / name
    real_run(["git", "clone", "-q", str(origin), str(repo)], check=True)
    repos.append(repo)
    (share / name).mkdir(parents=True)
    (share / name / "runs.json").write_text("{}")

calls = []


def counted(args, *a, **kw):
    if isinstance(args, list) and args[:1] == ["git"]:
        calls.append(args)
    return real_run(args, *a, **kw)


def count(verb):
    return sum(verb in args for args in calls)


def scans():
    """Road 1's content scans: main's walk is one `git log` of the paths a branch changed (main's one-pass walk,
    2026-12-12), or the `rev-list --first-parent` a cached candidate is checked against."""
    return count("log") + sum("rev-list" in args and "--first-parent" in args for args in calls)


def pass_reads():
    """The git processes sweep-one-reader spares: what is here and which commit holds which, bar the pass's history."""
    return count("cat-file") + count("merge-base"), sum("--parents" in args for args in calls)


def sweep(repo, predecessors=False):
    rows = {str(i): {"job_id": "job-%d" % i, "id": "put-%d" % i, "branch": br, "tip": tip,
                     "repo": str(repo), "state": "queued" if i % 2 else q.PARKED, "park": {},
                     "host": "buildbox", "queued_at": q.now()} for i, (br, tip) in enumerate(branches.items())}
    if predecessors:
        for e, pred in zip(rows.values(), reversed(branches)):
            e["state"] = "queued"
            e["after"] = [{"branch": pred}]
    store = SimpleNamespace(name="fixture", entries=lambda: rows,
                            do=lambda ops, *a, **kw: [q.apply_op(rows, op)[1] for op in ops])
    # Keep the real sweep loop and both landing readers; isolate scheduling, fleet IO and unrelated upkeep.
    values = {"primary_ff_soon": None, "drop_leaks": None, "vendor_tend": set(), "words_tend": None,
              "rotation_tend": None, "unpushed_tend": None, "drain_tend": None, "retirement_view": {}, "reconcile_retired_scopes": None,
              "claims_here": True, "kick_hold": None, "drain_land": [], "migrate_local": [], "records": [],
              "stores": [store], "reconcile_reservations": None, "tomb_line": None, "retired_hosts": set(),
              "redraw_op": None, "eligibility": None, "logins_fence": None, "claim_floor_refusal": None,
              "close_cards": [], "claim": [], "answers_sweep": None, "audit_pass": None,
              "kicks_mid_pass": None, "sample_soon": None, "poll_tend": None, "event": None}
    with contextlib.ExitStack() as stack:
        for name, value in values.items():
            stack.enter_context(patch.object(q, name, return_value=value))
        stack.enter_context(patch.object(q, "rc_mod", return_value=SimpleNamespace(refresh_soon=lambda: None,
                                                                                  builder_refresh=lambda: None)))
        stack.enter_context(patch.object(q, "kl", return_value=SimpleNamespace(watchdog=lambda *a: None)))
        stack.enter_context(patch.object(subprocess, "run", side_effect=counted))
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        assert q.cmd_sweep(SimpleNamespace(), SimpleNamespace(launchctl="fixture")) == 0
    assert all(e["state"] in ("queued", q.PARKED) for e in rows.values())


def poll(repo):
    rows = {br: dict(repo=str(repo), branch=br, id=br, state="queued", queued_at=q.now(),
                     after=[{"branch": pred}]) for br, pred in zip(branches, reversed(branches))}

    class Store(q.Fleet):
        def __init__(self, url):
            super().__init__(url)
            self.ensure = lambda: None
            self.git = lambda *a, **kw: SimpleNamespace(returncode=0, stdout="new")
            self.cached = self.fetched_tip = lambda: "old"
            self.read = lambda *a, **kw: {}
            self.view = lambda: (rows, None)

    store = Store("fixture")
    with patch.object(q, "Fleet", Store), patch.multiple(
            q, home=lambda: "fixture", claims_here=lambda: True, stores=lambda: [store],
            flush=lambda *a, **kw: None, flush_canaries=lambda *a: None, poll_tend=lambda *a, **kw: None,
            claimable=lambda *a, **kw: None, records=lambda: [], dark_wake=lambda: False,
            after_job=lambda *a: (False, ""), busy=lambda *a, **kw: 0, store_blame=lambda *a, **kw: None,
            admission_release=lambda *a: None, _jread=lambda *a: {}, _jupdate=lambda *a: None):
        assert q.cmd_poll(None, SimpleNamespace(cap=3, launchctl="fixture", no_live_pick=True)) == 0


def connection(*nodes):
    return dict(totalCount=len(nodes), pageInfo={"hasNextPage": False}, nodes=list(nodes))


def grouped(method, path, body=None):
    if method == "GET":
        if "pulls?state=closed" in path:
            pages.append(path)
            return 200, recent
        gets.append(path)
        return 200, rest
    query, variables = body["query"], body["variables"]
    assert (method, path, variables["o"], variables["n"]) == ("POST", "/graphql", "test", "repo")
    heads = [v for k, v in variables.items() if k.startswith("h")]
    posts.append(heads)
    assert 0 < len(heads) <= 50 and "states: [OPEN, CLOSED, MERGED]" in query
    data = {}
    for i, branch in enumerate(heads):
        assert "b%d: pullRequests(headRefName: $h%d," % (i, i) in query
        assert "$h%d: String!" % i in query
        assert "totalCount pageInfo { hasNextPage }" in query
        assert "number state mergedAt closedAt headRefName headRefOid baseRefName isCrossRepository" in query
        data["b%d" % i] = answers.get(branch, connection())
    if "p7: pullRequest(number: 7)" in query:
        data["p7"] = dict(number=7, state="OPEN", mergedAt=None, mergeCommit=None, headRefName=br,
                          headRefOid=branches[br], baseRefName="main", mergeStateStatus="CLEAN")
    return 200, {"data": {"repository": data}, "errors": errors}


# A cold pass counts the real readers, including the poll's claim on the new view (its cached store is empty).
with patch.dict(os.environ, LANDED_NO_GH=""), patch.object(q.common, "repo_slug", return_value="test/repo"), \
        patch.object(q.common, "api", side_effect=grouped), patch.object(lm, "proofs", return_value={}), \
        patch.object(lm, "keep_proof"), patch.object(lm, "on_main_once", return_value=None):
    posts, gets, pages, rest, recent, answers, errors = [], [], [], [], [], {}, []
    original_prs, all_branches = lm._prs, branches
    branches = dict(list(branches.items())[:60])
    for run in sweep, poll:
        readers = {}

        def single_reads(*args):
            caller = sys._getframe(1).f_code.co_name
            readers[caller] = readers.get(caller, 0) + 1
            return original_prs(*args)

        gets.clear()
        pages.clear()
        with patch.object(q, "prefetch_prs"), patch.object(lm, "_prs", single_reads):
            run(repos[0])
        assert readers == ({"merged_upstream": 60, "closed_unmerged": 30} if run is sweep else
                           {"merged_upstream": 60, "pr_end": 60}), readers
        print("  budget before grouping, 60-entry %s: %s; branch GETs=%d, recent pages=%d" % (
            run.__name__, readers, sum("state=all" in p for p in gets), len(pages)))
    branches = all_branches
    gets.clear()
    for run in sweep, poll:
        posts.clear()
        pages.clear()
        run(repos[0])
        assert len(posts) == 2 and sorted(b for group in posts for b in group) == sorted(branches), posts
        assert not gets and not lm.PR_BATCHES and len(pages) <= 1, (gets, pages)
        print("  ok   75 branches in one %s cost two grouped queries, one shared page and no branch reads" % run.__name__)

    # The sweep collects before expiring foreign reservations; its later claim keeps the same batch registry.
    for size in (60, 61):
        lm.reset()
        posts.clear()
        gets.clear()
        pages.clear()
        selected, at = list(all_branches)[:size], q.now()
        rows = {b: dict(repo=str(repos[0]), branch=b, id=b, job_id="expired-%d" % i, lease_n=1, step=1,
                        state="queued" if size == 61 and i == 60 else "claimed", claimed_by="buildbox",
                        claimed_at=at - q.reserve_ttl_s() - 1, queued_at=at,
                        after=[dict(branch=selected[(i + 1) % size])]) for i, b in enumerate(selected)}
        q._SWEEPING[0] = True
        try:
            q.prefetch_prs(rows)
            assert not posts and not gets   # even an unexpired claim only registers a deferred read
            for b, e in rows.items():
                if e["state"] == "claimed":
                    changed, result = q.apply_op(rows, dict(op="expire-reservation", key=b, by="laptop", at=at))
                    assert changed and result == e["state"] == "queued", result
            with patch.object(q, "_jread", return_value={}), patch.object(q, "_jupdate"), \
                    patch.object(q, "after_job", return_value=(False, "")), patch.object(q, "after_stands", return_value=""):
                for b, e in rows.items():
                    assert q.own_proof("expired:" + b, e) is None
                    assert "waiting" in q.after_holds("expired:" + b, e)
            assert len(posts) == 2 and not gets and len(pages) == 1, (posts, gets, pages)
        finally:
            q._SWEEPING[0] = False
            lm.reset()
        print("  ok   %d claimed/queued branches and predecessors stay grouped after same-sweep reservation expiry" % size)

    # Enqueue permits a predecessor with no sighting: no ref ever existed, so waiting is no disappearance.
    branches = {"claude/laptop/2026-12-08-unseen-%d" % i: "" for i in range(60)}
    holds, after_holds = [], q.after_holds

    def waiting(*args, **kw):
        result = after_holds(*args, **kw)
        holds.append(result)
        return result

    with patch.object(q, "after_holds", side_effect=waiting), patch.object(q, "after_job", return_value=(False, "")), \
            patch.object(q, "after_stands", return_value=""), patch.object(q, "after_carded", return_value=False), \
            patch.object(q, "claimable", return_value=None):
        for run in sweep, poll:
            posts.clear()
            gets.clear()
            pages.clear()
            holds.clear()
            run(repos[0], predecessors=True) if run is sweep else run(repos[0])
            assert len(holds) >= 60 and all(w and "waiting not on origin yet" in w for w in holds), holds
            assert len(posts) == 2 and not gets and len(pages) == 1, (posts, gets, pages)
            print("  ok   60 unseen predecessors in one %s keep waiting with two queries and no branch reads" % run.__name__)
    branches = dict(list(all_branches.items())[:60])

    # Every query returns OPEN. Pause once between judgments, beyond the page TTL but inside branch rechecks.
    for b, tip in branches.items():
        answers[b] = connection(dict(number=1, state="OPEN", mergedAt=None, closedAt=None, headRefName=b,
                                     headRefOid=tip, baseRefName="main", isCrossRepository=False))
    for run in sweep, poll:
        for pass_number in range(2):
            posts.clear()
            gets.clear()
            pages.clear()
            delayed = []
            with patch.object(lm.time, "time", return_value=2000000000 + pass_number * 602) as clock, \
                    patch.object(q, "_jread", return_value={}), patch.object(q, "_jupdate"):
                def slow_prs(*args, **kw):
                    result = original_prs(*args, **kw)
                    if not delayed:
                        clock.return_value += 301
                        delayed.append(True)
                    return result

                with patch.object(lm, "_prs", side_effect=slow_prs):
                    run(repos[0])
            assert delayed and len(posts) == 2 and not gets and len(pages) == 1, (posts, gets, pages)
        print("  ok   a long %s shares one recent page and the next pass reads a new page" % run.__name__)
    branches = all_branches
    answers.clear()
    lm.reset()

    repo = str(repos[0])
    br, missing, cut, torn, partial, bad = sorted(branches)[:6]
    entries = {b: dict(repo=repo, branch=b, state="queued") for b in (br, missing, cut, torn, partial, bad)}
    when = "2026-12-01T12:00:00Z"
    closed = dict(number=3, state="CLOSED", mergedAt=None, closedAt=when, headRefName=br,
                  headRefOid=branches[br], baseRefName="main", isCrossRepository=False)
    merged = dict(closed, number=2, state="MERGED", mergedAt=when)
    opened = dict(closed, number=1, state="OPEN", closedAt=None)
    fork = dict(opened, number=4, isCrossRepository=True)
    answers.update({br: connection(fork, closed, merged, opened), cut: dict(connection(), pageInfo={"hasNextPage": True}),
                    torn: connection(dict(closed, headRefName=torn, headRefOid=None)), bad: None})
    errors.append({"path": ["repository", "b4", "nodes"]})
    rest.append({"state": "open", "head": {"ref": br}})
    posts.clear()
    q.prefetch_prs(dict(entries, landing=dict(entries[br], job_id="job", pr=7, head=branches[br], state=q.LANDING)))
    assert q.landing_pr("test/repo", 7)[1]["mergeable_state"] == "clean"
    row = dict(number=3, state="closed", merged_at=None, closed_at=when, head={"ref": br, "sha": branches[br]},
               base={"ref": "main"})
    assert lm._prs(repo, br) == [row, dict(row, number=2, merged_at=when), dict(row, number=1, state="open", closed_at=None)]
    assert lm._prs(repo, missing) == [] and len(posts) == 1 and not gets
    for b in (cut, torn, partial, bad):
        rest[0]["head"]["ref"] = b
        assert lm._prs(repo, b) == rest
    assert len(gets) == 4 and all("pulls?state=all" in p for p in gets)
    lm.pass_close()
    rest[0]["head"]["ref"] = br
    with patch.object(q.common, "api", side_effect=lambda method, *a: (503, {}) if method == "POST" else (200, rest)):
        q.prefetch_prs(entries)
        assert lm._prs(repo, br) == rest
    lm.pass_close()
    print("  ok   merged, closed, open, absent and fork PRs, with REST fallback for partial and failed queries")

    answers[br] = connection(closed)
    q.prefetch_prs(entries)
    gets.clear()
    with patch.object(q, "after_job", return_value=(False, "")), patch.object(q, "after_carded", return_value=False), \
            patch.object(q, "after_stands", return_value=""), patch.object(lm, "live_tip", return_value=branches[br]):
        assert lm.pr_end(repo, br, q.SWEEP_GH_RECHECK)[0] == "closed" and not gets
        assert q.after_dead("fixture", entries[br], br, br, repo, lm) is None and len(gets) == 1
    lm.pass_close()
    print("  ok   a reopened PR answers live before the queue declares its predecessor dead")

    # A second live read of a probe must see an open PR even after this pass read a closed one.
    q.prefetch_prs(entries)
    gets.clear()
    assert lm._prs(repo, br) == [row] and not gets
    assert lm.judge(repo, br, seen=branches[br], github=True, probe=True)[:2] == ("unknown", "its pull request is open")
    assert len(gets) == 2
    lm.pass_close()
    print("  ok   a probe before dropping work asks live both times")

    # The predecessor exists only in the other repo. Its name goes to that repo alone.
    other = str(repos[1])
    requests = []
    def scoped(method, path, body=None):
        if method == "GET":
            return 200, []
        requests.append(body["variables"])
        return 200, {"data": {"repository": {"b0": connection()}}}

    with patch.object(q.common, "PROJECTS", root), patch.object(q.common, "api", side_effect=scoped), \
            patch.object(q.common, "repo_slug", side_effect=lambda url: "test/" + url), \
            patch.object(q, "git_in", side_effect=lambda r, *a, **kw: (0, Path(r).name)), \
            patch.object(lm, "_out", side_effect=lambda r, *a: Path(r).name):
        q.prefetch_prs({"one": dict(entries[br], after=[dict(repo=repos[1].name, branch=missing)])})
        assert not requests and lm._prs(repo, br) == [] and lm._prs(other, missing) == []
        assert requests == [dict(o="test", n=repos[0].name, h0=br), dict(o="test", n=repos[1].name, h0=missing)]
    lm.pass_close()
    print("  ok   a cross-repository predecessor is batched only with its own repository")

    nested = repos[0] / "nested-checkout"
    nested.mkdir()
    posts.clear()
    with patch.object(q, "git_in", wraps=q.git_in) as git_in:
        q.prefetch_prs({br: entries[br], missing: dict(entries[missing], repo=str(nested))})
        assert lm._prs(repo, br) == [row] and posts == [[br]]
        assert git_in.call_args.kwargs["ceiling"] == str(repos[0].resolve().parent)
    lm.pass_close()
    print("  ok   a missing nested checkout never sends a branch name to its parent's repository")

    denied = str(root / "unavailable")
    path_exists = Path.exists
    saved_answers, saved_errors = answers, errors
    answers, errors = {}, []
    for poll_mode, numbered, absolute in ((False, False, False), (True, False, False), (False, True, False),
                                          (False, False, True), (True, False, True)):
        lm.reset()
        posts.clear()
        gets.clear()
        probes = []

        def exists(path):
            if path == (Path(denied) if absolute else Path(denied) / ".git"):
                probes.append(path)
                raise PermissionError("fixture checkout unavailable")
            return path_exists(path)

        rows = {b: dict(repo=repo, branch=b, state="queued", after=[dict(repo=denied if absolute else "unavailable", branch=missing)])
                for b in list(branches)[:60]}
        if numbered:
            rows["landing"] = dict(repo=denied, branch=br, state=q.LANDING, job_id="inaccessible", pr=7, head=branches[br])
        with patch.object(Path, "exists", exists), patch.object(q.common, "PROJECTS", root), \
                patch.object(q, "git_in", wraps=q.git_in) as git_in:
            q.prefetch_prs(rows, poll=poll_mode)
            assert len(probes) == 1 and git_in.call_count == 1
            assert git_in.call_args.kwargs["ceiling"] == str(repos[0].resolve().parent)
            for b in rows.keys() - {"landing"}:
                lm._prs(repo, b)
        assert len(posts) == 2 and sum(map(len, posts)) == 60 and not gets

    lm.reset()
    posts.clear()
    probes.clear()
    numbered_entries = {b: dict(repo=repo, branch=b, state=q.LANDING, job_id=b, pr=i + 100, head=tip)
                        for i, (b, tip) in enumerate(list(branches.items())[:60])}
    numbered_entries["blocked"] = dict(entries[br], after=[dict(repo=denied, branch=missing)])

    def numbered_api(method, path, body):
        assert (method, path) == ("POST", "/graphql")
        nums = q.re.findall(r"p([0-9]+): pullRequest", body["query"])
        posts.append(nums)
        data = {"p" + n: dict(number=int(n), state="OPEN", mergedAt=None, mergeCommit=None, headRefName=br,
                             headRefOid=branches[br], baseRefName="main", mergeStateStatus="CLEAN") for n in nums}
        if "h0" in body["variables"]:
            data["b0"] = connection()
        return 200, {"data": {"repository": data}}

    with patch.object(Path, "exists", exists), patch.object(q.common, "api", side_effect=numbered_api):
        q.prefetch_prs(numbered_entries)
        assert len(probes) == 1
        assert len(posts) == 2 and sum(map(len, posts)) == 60
        for entry in numbered_entries.values():
            if entry.get("pr"):
                assert q.landing_pr("test/repo", entry["pr"])[0] == 200
    answers, errors = saved_answers, saved_errors
    lm.reset()
    print("  ok   real relative and absolute predecessor resolution failures preserve batches in sweep and poll")

    answers[br] = connection(opened, fork)
    renamed = dict(id=41, full_name="test/renamed")
    same = dict(row, state="open", number=1, closed_at=None, head=dict(row["head"], repo=renamed),
                base=dict(row["base"], repo=renamed))
    rest[:] = [same, dict(same, head=dict(same["head"], repo=dict(id=42, full_name="fork/renamed")))]
    q.prefetch_prs(entries)
    assert [p["number"] for p in lm._prs(repo, br)] == [1]
    lm.forget_prs(repo, br)
    assert lm._prs(repo, br) == [same]
    assert lm.judge(repo, br, seen=branches[br], github=True, probe=True)[0] == "unknown"
    lm.pass_close()
    print("  ok   the live probe still sees the same open PR after a repository rename and excludes a fork")

    answers[br] = connection(closed)
    job = dict(entries[br], id="reopen", job_id="reopen-job", put_unattended=True, tip=branches[br])
    with patch.object(q, "_jread", return_value={}), patch.object(q, "_jupdate"), \
            patch.object(lm, "live_tip", return_value=branches[br]):
        for check in (lambda: q.own_proof("fixture", job), lambda: q.park_spent(dict(job, state=q.PARKED), "buildbox")):
            for status, live in ((200, [same]), (503, None), (200, [row])):
                q.prefetch_prs(entries)
                assert lm._prs(repo, missing) == []   # another branch warmed the batch before a same-sha reopen
                with patch.object(q.common, "api", return_value=(status, live)) as api:
                    result = check()
                    assert api.call_count == 1 and api.call_args.args[0] == "GET"
                    assert (result[0] if result else None) == ("superseded" if live == [row] else None)
                lm.pass_close()
    print("  ok   claim and park require live confirmation of a closed PR, keeping reopened or unread work")

    start = q._gh_time(when) - 10
    for event in ("merged", "closed", "delayed"):
        lm.reset()
        recent.clear()
        stamps = {}

        def record(r, b, **fields):
            stamps.setdefault(b, {}).update(fields)

        answers[br] = connection(opened)
        rest[:] = [dict(row, merged_at=None if event == "closed" else when)]
        with patch.object(lm.time, "time", return_value=start) as clock, patch.object(lm, "proofs", return_value=stamps), \
                patch.object(lm, "keep_proof", side_effect=record), patch.object(lm, "live_tip", return_value=branches[br]):
            q.prefetch_prs(entries)
            assert lm._prs(repo, missing) == []
            if event == "delayed":
                stamps[br] = {"gh_checked": start - 600}
                clock.return_value = start + 300
                recent[:] = rest
                lm.pass_close()   # the next pass sees the event; a pass shares its first recent page
                assert lm.judge(repo, br, github="cached")[0] == "landed"
                continue
            clock.return_value = start + 150
            assert lm.judge(repo, br, github="cached")[0] == "waiting"
            assert lm.pr_end(repo, br, 3000)[0] == "open"
            assert lm.closed_unmerged(repo, br, recheck=3000) is None
            assert stamps[br]["gh_checked"] == stamps[br]["gh_closed_checked"] == stamps[br]["pr_end"]["at"] == start
            assert next(iter(stamps[br]["gh_checked_said"].values()))["at"] == next(iter(lm._ASKED.values()))[0] == start
            clock.return_value = start + 350
            recent[:] = rest
            lm.pass_close()
            lm.recent_merges(repo)
            if event == "merged":
                assert lm.judge(repo, br, github="cached")[0] == "landed"
            else:
                assert lm.pr_end(repo, br, 3000)[0] == "closed"
    lm.reset()
    print("  ok   batch judgments keep their observation time and yield to later merges and closes")

    # The response returns after the event; a matching snapshot stands even if REST is unavailable.
    for snapshot in (opened, merged, closed):
        for offset in ((-1, 30) if snapshot is opened else (0,)):
            lm.reset()
            recent.clear()
            start = q._gh_time(when) + offset
            answers[br] = connection(snapshot)
            rest[:] = [dict(row, number=snapshot["number"], merged_at=when if snapshot is not closed else None)]
            if snapshot is not opened:
                recent[:] = rest
            gets.clear()
            with patch.object(lm.time, "time", return_value=start) as clock:
                def in_flight(method, *args):
                    result = grouped(method, *args)
                    if method == "POST":
                        clock.return_value = start + 4
                    return result

                with patch.object(q.common, "api", side_effect=in_flight):
                    q.prefetch_prs(entries)
                    assert lm._prs(repo, br)[0]["state"] == ("open" if snapshot is opened else "closed")
                assert lm._observed(repo, br) == start
                clock.return_value = start + 200
                recent[:] = rest
                lm.recent_merges(repo)
                if snapshot is closed:
                    assert lm._prs(repo, br) == [row] and not gets
                    continue
                job = dict(entries[br], id="inflight", job_id="inflight-job", tip=branches[br], state=q.PARKED)
                status = 200 if snapshot is opened else 503
                with patch.object(q.common, "api", return_value=(status, rest)) as api, \
                        patch.object(lm, "heads", return_value=(main, "")), patch.object(lm, "live_tip", return_value=""):
                    op = q.landing_sweep_op("inflight", job, clock.return_value, "laptop")
                    assert op and op["op"] == "prove", op
                    assert api.call_count == (1 if snapshot is opened else 0)
    lm.reset()
    print("  ok   in-flight merges and clock skew refresh before branch-gone; matching events retain grouped rows")

    # Warm the GraphQL answer itself, leaving the recent page entirely unpopulated until the ledger judgment.
    for visible, landed in ((True, True), (False, True), (False, False)):
        lm.reset()
        recent.clear()
        gets.clear()
        pages.clear()
        answers[br] = connection(opened)
        start = q._gh_time(when) - 1
        with patch.object(lm.time, "time", return_value=start) as clock:
            q.prefetch_prs(entries)
            lm.PR_BATCHES["test/repo", br]()
            assert not lm._RECENT
            clock.return_value = start + 200
            rest[:] = [dict(row, number=opened["number"], state="closed" if landed else "open",
                           merged_at=when if landed else None, closed_at=when if landed else None)]
            recent[:] = rest if visible else []
            job = dict(entries[br], id="unprimed", job_id="unprimed-job", tip=branches[br], state=q.PARKED)
            with patch.object(lm, "heads", return_value=(main, "")), patch.object(lm, "live_tip", return_value=""), \
                    patch.object(lm, "origin_tip", return_value=""):
                op = q.landing_sweep_op("unprimed", job, clock.return_value, "laptop")
            assert op and op["op"] == ("prove" if landed else "branch-gone"), (visible, landed, op)
            assert len(gets) == len(pages) == 1, (gets, pages)
    lm.reset()
    print("  ok   an unprimed or older recent page cannot turn a grouped open snapshot into a false branch-gone")

    # A pruned ledger job has no tip to distinguish it from a never-seen predecessor until the caller ends it.
    for landed in (True, False):
        lm.reset()
        recent.clear()
        gets.clear()
        pages.clear()
        answers[br] = connection(opened)
        start = q._gh_time(when) - 1
        with patch.object(lm.time, "time", return_value=start) as clock:
            q.prefetch_prs(entries)
            assert lm._prs(repo, missing) == []   # another branch warms the OPEN snapshot and recent page
            clock.return_value = start + 200
            rest[:] = [dict(row, merged_at=when)] if landed else [dict(row, state="open", closed_at=None)]
            job = dict(entries[br], id="pruned", job_id="pruned-job", state=q.PARKED)
            with patch.object(lm, "heads", return_value=(main, "")), patch.object(lm, "origin_tip", return_value=""), \
                    patch.object(lm, "live_tip", return_value=""), patch.object(lm, "_commits", return_value=[None] * 3):
                op = q.landing_sweep_op("pruned", job, clock.return_value, "laptop")
            assert op and op["op"] == ("prove" if landed else "branch-gone"), op
            assert len(gets) == len(pages) == 1, (gets, pages)
    lm.reset()
    print("  ok   a no-tip ledger disappearance confirms PRs live without changing never-seen predecessor waits")

    stamps = {}

    def keep_stamp(r, b, **fields):
        stamps.setdefault(b, {}).update(fields)

    # A claim late in a long pass is decided on live reads: the PR ended after its batch was asked.
    start = q._gh_time(when) - 10
    for end in ("closed", "merged"):
        for age in (q.LANDED_RECHECK - 1, q.LANDED_RECHECK):
            lm.reset()
            recent.clear()
            stamps.clear()
            answers[br] = connection(opened)
            job = dict(entries[br], id="long", job_id="long-job", put_unattended=True, tip=branches[br])
            with patch.object(lm.time, "time", return_value=start) as clock, \
                    patch.object(lm, "proofs", return_value=stamps), patch.object(lm, "keep_proof", side_effect=keep_stamp), \
                    patch.object(q, "_jread", return_value={}), patch.object(q, "_jupdate"), \
                    patch.object(lm, "live_tip", return_value=branches[br]):
                q.prefetch_prs(entries)
                assert lm.judge(repo, br, github="cached")[0] == "waiting"
                clock.return_value = start + age
                rest[:] = [dict(row, merged_at=when if end == "merged" else None)]
                recent[:] = rest
                gets.clear()
                proof = q.own_proof("long", job)
            if age < q.LANDED_RECHECK:
                assert proof is None and not gets, (end, proof, gets)
            else:
                assert proof and proof[0] == ("landed" if end == "merged" else "superseded") and gets, (end, proof, gets)
    lm.reset()
    print("  ok   a long pass's claim asks live once its grouped view is older than the claim accepts")

    # Two long passes of open PRs: each one's late claims read one more page and no branch.
    stamps.clear()
    recent.clear()
    errors.clear()   # the partial-answer case's: it names an alias, so it would send one branch of every query to REST
    some = dict(list(branches.items())[:12])
    for b, tip in some.items():
        answers[b] = connection(dict(opened, headRefName=b, headRefOid=tip))
    jobs = {b: dict(repo=repo, branch=b, state="queued", id=b, job_id=b, put_unattended=True, tip=tip)
            for b, tip in some.items()}
    memos = {}
    with patch.object(lm.time, "time", return_value=start) as clock, \
            patch.object(lm, "proofs", return_value=stamps), patch.object(lm, "keep_proof", side_effect=keep_stamp), \
            patch.object(q, "_jread", side_effect=lambda name: copy.deepcopy(memos.get(name, {}))), \
            patch.object(q, "_jupdate", side_effect=lambda name, fn: fn(memos.setdefault(name, {}))):
        for number in range(2):
            clock.return_value = start + 660 * number
            lm.pass_close()
            q.prefetch_prs(jobs)
            assert all(lm.judge(repo, b, github="cached")[0] == "waiting" for b in jobs)
            clock.return_value += 650
            gets.clear()
            pages.clear()
            assert not any(q.own_proof(b, e) for b, e in jobs.items())
            assert not gets and len(pages) == 1, (number, gets, pages)
            clock.return_value += 10   # the page just read is what the memo is as old as, so it spares the next claim
            with patch.object(q, "landed_or_closed", side_effect=AssertionError("judged again")):
                assert not any(q.own_proof(b, e) for b, e in jobs.items())
            assert not gets and len(pages) == 1, (number, gets, pages)
    lm.reset()
    print("  ok   late claims in two long passes cost one more page each, no branch read and no second judgment")

    # A full late page vouches for the grouped rows only where it reaches back to the pass's start.
    at_ = lambda t: datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")   # noqa: E731
    for end in ("closed", "merged"):
        for floor, live in ((lm.RECENT_SKEW + 1, False), (lm.RECENT_SKEW - 60, True), (-200, True), (None, True)):
            lm.reset()
            stamps.clear()
            recent.clear()
            answers[br] = connection(opened)
            job = dict(entries[br], id="full", job_id="full-job", put_unattended=True, tip=branches[br])
            with patch.object(lm.time, "time", return_value=start) as clock, \
                    patch.object(lm, "proofs", return_value=stamps), patch.object(lm, "keep_proof", side_effect=keep_stamp), \
                    patch.object(q, "_jread", return_value={}), patch.object(q, "_jupdate"), \
                    patch.object(lm, "live_tip", return_value=branches[br]):
                q.prefetch_prs(entries)
                assert lm.judge(repo, br, github="cached")[0] == "waiting"
                clock.return_value = start + 650
                rest[:] = [dict(row, merged_at=when if end == "merged" else None)]
                recent[:] = [dict(number=1000 + i, state="closed", merged_at=None, closed_at=at_(start + 600),
                                  updated_at=at_(start + 600 - i), head=dict(ref="other-%d" % i), base=dict(ref="main"))
                             for i in range(lm.RECENT_PAGE)]
                recent[-1]["updated_at"] = at_(start - floor) if floor is not None else None
                gets.clear()
                assert lm.fresh_page(repo, q.LANDED_RECHECK, start) is not live
                assert lm.view_at(repo, br) == (start if live else start + 650)   # only a page that vouches renews a row
                proof = q.own_proof("full", job)
            assert bool(gets) == live, (end, floor, gets)
            assert (proof and proof[0]) == (("landed" if end == "merged" else "superseded") if live else None), (end, floor, proof)
    lm.reset()
    recent.clear()
    print("  ok   a full late page that does not reach back to the pass's start sends the claim to a live read")

    def no_page(method, path, *args):
        return (503, {}) if "state=closed" in path else grouped(method, path, *args)

    def pass_case(at, stamped=None):
        """A claim's readers on a clock at AT, the branch's proof stamps STAMPED."""
        lm.reset()
        recent.clear()
        gets.clear()
        stamps.clear()
        stamps.update({br: dict(stamped)} if stamped else {})
        stack = contextlib.ExitStack()
        clock = stack.enter_context(patch.object(lm.time, "time", return_value=at))
        for one in (patch.object(lm, "proofs", return_value=stamps), patch.object(lm, "keep_proof", side_effect=keep_stamp),
                    patch.object(q, "_jread", return_value={}), patch.object(q, "_jupdate"),
                    patch.object(lm, "live_tip", return_value=branches[br])):
            stack.enter_context(one)
        return stack, clock

    job = dict(entries[br], id="page", job_id="page-job", put_unattended=True, tip=branches[br])
    ended = q._gh_time(when)

    # A sweep registers once per store: a later store does not make the first one's rows young.
    stack, clock = pass_case(ended - 500)
    with stack:
        answers[br] = connection(opened)
        q.prefetch_prs(entries)
        assert lm.judge(repo, br, github="cached")[0] == "waiting"
        rest[:] = recent[:] = [dict(row)]
        clock.return_value = ended + 500
        q.prefetch_prs({"second": dict(entries[br], branch="claude/laptop/2026-12-08-second-store")})
        clock.return_value = ended + 600
        proof = q.own_proof("page", job)
        assert proof and proof[0] == "superseded", proof
    print("  ok   a pass's age counts from its first store's batches")

    # A page that did not answer is no word on the rows, however young the failed read is.
    stack, clock = pass_case(ended - 100)
    with stack:
        q.prefetch_prs(entries)
        rest[:] = [dict(row)]
        assert lm.PR_BATCHES["test/repo", br]()[br][1][0]["state"] == "open"
        clock.return_value = ended + 100
        with patch.object(q.common, "api", side_effect=no_page):
            assert lm._prs(repo, br)[0]["state"] == "open"
            clock.return_value = ended + 500
            proof = q.own_proof("page", job)
        assert proof and proof[0] == "superseded", proof
    print("  ok   a failed page read less than its bound ago vouches for nothing")

    # A page read before the pass registered its batches is not the pass's own.
    stack, clock = pass_case(ended - 20, {"gh_checked": ended - 900, "gh_closed_checked": ended - 900})
    with stack:
        lm.recent_merges(repo)
        clock.return_value = ended + 270
        q.prefetch_prs(entries)
        rest[:] = recent[:] = [dict(row, merged_at=when)]
        answers[br] = connection(merged)   # its batch goes out later
        clock.return_value = ended + 800
        proof = q.own_proof("page", job)
        assert proof and proof[0] == "landed", proof
    print("  ok   a grouped pass reads its own recent page, never one from before its batches")

    answers[br] = connection(opened)

    # One failed page does not hide the rest of the pass's merges: it is asked again as an ungrouped one is.
    stack, clock = pass_case(ended - 60, {"gh_checked": ended - 900})
    with stack:
        q.prefetch_prs(entries)
        with patch.object(q.common, "api", side_effect=no_page):
            assert lm.judge(repo, br, github="cached")[0] == "waiting"
        rest[:] = recent[:] = [dict(row, merged_at=when)]
        answers[br] = connection(merged)   # its batch goes out later
        clock.return_value += lm.ASKED_KEEP
        assert lm.judge(repo, br, github="cached")[0] == "landed"
        pages.clear()
        clock.return_value += 2 * lm.ASKED_KEEP
        lm.recent_merges(repo)
        assert not pages, pages
    print("  ok   a failed recent page is asked again in its pass, an answered one is not")

    # A PR merged into another branch ends its open row too, though it lands nothing on main.
    stack, clock = pass_case(ended - 100)
    with stack:
        side = dict(opened, number=4, baseRefName="release")
        answers[br], answers[missing] = connection(side, merged), connection()
        q.prefetch_prs(entries)
        assert lm._prs(repo, missing) == []   # another branch sends the batch: this one has no young stamp to defer on
        landed = [dict(row, merged_at=when), dict(row, number=4, merged_at=when, base=dict(row["base"], ref="release"))]
        rest[:], recent[:] = landed, landed[1:]
        clock.return_value = ended + 500
        proof = q.own_proof("page", job)
        assert proof and proof[0] == "landed" and br not in lm.recent_merges(repo), proof
    answers[br] = connection(opened)
    print("  ok   a merge into another branch clears that PR's open row and is no merge into main")

    # A parked job with no tip: the grouped "no merged PR" of a branch off origin is no word for the next pass.
    stack, clock = pass_case(ended - 60)
    with stack, patch.object(lm, "heads", return_value=(main, "")), patch.object(lm, "_commits", return_value=[None] * 3):
        q.prefetch_prs(entries)
        lm.judge(repo, br, github="cached")
        assert not gets and not stamps.get(br), (gets, stamps)
    print("  ok   a grouped answer for a branch off origin leaves no stamp")

    # A git step that fails in the judge leaves no grouped row for a claim that is to be read live.
    stack, clock = pass_case(ended - 100)
    with stack:
        q.prefetch_prs(entries)
        assert lm._prs(repo, br)[0]["state"] == "open"
        rest[:] = [dict(row)]
        clock.return_value = ended + 500
        with patch.object(q.common, "api", side_effect=no_page), \
                patch.object(lm, "judge", return_value=("unknown", "git merge-base failed", None)):
            proof = q.own_proof("page", job)
        assert proof and proof[0] == "superseded" and gets, (proof, gets)
    print("  ok   a failed git step in the judge does not leave a live claim on its grouped row")

    # A job parked with no tip is confirmed live once per recheck, not once per sweep.
    stack, clock = pass_case(ended + 60)
    with stack, patch.object(lm, "heads", return_value=(main, "")), patch.object(lm, "origin_tip", return_value=""), \
            patch.object(lm, "live_tip", return_value=""), patch.object(lm, "_commits", return_value=[None] * 3):
        rest[:] = [dict(row, state="open", closed_at=None)]
        parked, reads = dict(entries[br], id="gone", job_id="gone-job", state=q.PARKED), []
        for number in range(7):
            clock.return_value = ended + 60 + 600 * number
            lm.pass_close()
            gets.clear()
            q.prefetch_prs(entries)
            op = q.landing_sweep_op("gone", parked, clock.return_value, "laptop")
            assert op and op["op"] == "branch-gone", op
            reads.append(len(gets))
        assert reads == [1, 0, 0, 0, 0, 1, 0], reads
    print("  ok   a parked job off origin with no tip is asked live once per recheck interval")

    # wharf-runs may be updated without helm, whose older adapter takes no recheck.
    stack, clock = pass_case(ended + 60)
    with stack, patch.object(lm, "_prs", lambda r, b: [dict(row, merged_at=when)]):
        assert lm.judge(repo, br, github=True)[0] == "landed"
    lm.reset()
    recent.clear()
    print("  ok   a two-argument PR adapter still proves a merge")

    # The clock stepped back mid-pass: a page dated in the future is no fresh page.
    with patch.object(lm.time, "time", return_value=start) as clock:
        q.prefetch_prs(entries)
        assert lm.fresh_page(repo, 540, start)
        clock.return_value = start - 5
        pages.clear()
        assert lm.fresh_page(repo, 540, start) and len(pages) == 1, pages
    lm.reset()
    print("  ok   a page dated in the future is read again")

    # The late page does not answer: nothing vouches for the grouped rows, so the claim reads live.
    stamps.clear()
    answers[br] = connection(opened)
    job = dict(entries[br], id="unread", job_id="unread-job", put_unattended=True, tip=branches[br])

    with patch.object(lm.time, "time", return_value=start) as clock, \
            patch.object(lm, "proofs", return_value=stamps), patch.object(lm, "keep_proof", side_effect=keep_stamp), \
            patch.object(q, "_jread", return_value={}), patch.object(q, "_jupdate"), \
            patch.object(lm, "live_tip", return_value=branches[br]):
        q.prefetch_prs(entries)
        assert lm.judge(repo, br, github="cached")[0] == "waiting"
        clock.return_value = start + q.LANDED_RECHECK
        rest[:] = [dict(row, merged_at=when)]
        with patch.object(q.common, "api", side_effect=no_page):
            proof = q.own_proof("unread", job)
        assert proof and proof[0] == "landed", proof
    lm.reset()
    print("  ok   an unanswered late page sends the claim to live reads")

    # That failed read keeps the page the pass already had, and is not repeated for every claim.
    recent[:] = [dict(row, merged_at=when)]
    asked = []

    def failed_page(method, path, *args):
        if "state=closed" in path:
            asked.append(path)
        return no_page(method, path, *args)

    with patch.object(lm.time, "time", return_value=start) as clock:
        q.prefetch_prs(entries)
        known = lm.recent_merges(repo)
        assert br in known
        clock.return_value = start + 650
        with patch.object(q.common, "api", side_effect=failed_page):
            assert not lm.fresh_page(repo, 540, start) and not lm.fresh_page(repo, 540, start)
            assert len(asked) == 1 and lm.recent_merges(repo) == known, (asked, lm.recent_merges(repo))
            assert lm.view_at(repo, br) == start
        clock.return_value += 540
        assert lm.fresh_page(repo, 540, start)
    lm.reset()
    recent.clear()
    print("  ok   a failed late page keeps the merges the pass knew and is asked again only after its bound")

    # A live look dates only itself: a later verdict on the pinned page is not as new as the judgment.
    with patch.object(lm.time, "time", return_value=start) as clock:
        q.prefetch_prs(entries)
        lm.recent_merges(repo)
        clock.return_value = start + 30
        lm.forget_prs(repo, br)
        lm._prs(repo, br)
        clock.return_value = start + 2000
        assert lm.view_at(repo, br) == start + 30, lm.view_at(repo, br)
        assert lm.fresh_page(repo, 540, start) and lm.view_at(repo, br) == start + 2000
    lm.reset()
    print("  ok   a branch read live early in a pass is kept as old as that look or a newer page")

    # A young stamp defers to the pinned page, so what it says is kept as old as that page, not as the judgment.
    stamps.clear()
    recent.clear()
    memos.clear()
    answers[missing] = connection()
    stamps[br] = {"gh_checked": q._gh_time(when) - 1260}
    job = dict(entries[br], id="paged", job_id="paged-job", tip=branches[br])
    start = q._gh_time(when) - 60
    with patch.object(lm.time, "time", return_value=start) as clock, \
            patch.object(lm, "proofs", return_value=stamps), patch.object(lm, "keep_proof", side_effect=keep_stamp), \
            patch.object(q, "_jread", side_effect=lambda name: copy.deepcopy(memos.get(name, {}))), \
            patch.object(q, "_jupdate", side_effect=lambda name, fn: fn(memos.setdefault(name, {}))), \
            patch.object(lm, "live_tip", return_value=branches[br]):
        q.prefetch_prs(entries)
        assert lm._prs(repo, missing) == []   # the page is read now, before the merge
        rest[:] = [dict(row, merged_at=when)]
        recent[:] = rest
        clock.return_value = start + 500
        assert q.own_proof("paged", job) is None
        assert memos["landed-said.json"]["paged"][2] == start, memos
        lm.pass_close()
        clock.return_value = start + 900
        proof = q.own_proof("paged", job)
        assert proof and proof[0] == "landed", proof
    lm.reset()
    print("  ok   a verdict deferred to the pinned page is kept as old as the page")

    said = []
    untyped = {"errors": [{"message": "x", "extensions": {"code": "slow"}}, {"message": "y"}]}
    with patch.object(q, "event", side_effect=lambda *a, **kw: said.append(kw)), \
            patch.object(q.common, "api", return_value=(200, untyped)):
        q.prefetch_prs(entries)
        lm.PR_BATCHES["test/repo", br]()
    assert said[-1]["errors"] == ["slow", "untyped"], said
    lm.reset()
    print("  ok   a failed grouped query says why without GitHub's message text")

    # A grouped "no merged PR" whose live confirmation gets no answer is never kept as GitHub's word.
    recent.clear()
    stamps.clear()
    answers[br] = connection(opened)

    def refused(method, *args):
        return grouped(method, *args) if method == "POST" else (403, {})

    with patch.object(lm.time, "time", return_value=start) as clock, patch.object(q.common, "api", side_effect=refused), \
            patch.object(lm, "proofs", return_value=stamps), patch.object(lm, "keep_proof", side_effect=keep_stamp), \
            patch.object(lm, "heads", return_value=(main, "")):
        for later in (0, 600):
            lm.pass_close()
            clock.return_value = start + later
            q.prefetch_prs(entries)
            v, why, _ = lm.judge(repo, br, seen=branches[br], github="cached")
            assert v == "unknown", (later, v, why)
    lm.reset()
    print("  ok   a gone branch whose live confirmation is refused stays unknown in the next pass")

    q.prefetch_prs(entries)
    rest[:] = [dict(row, state="open", closed_at=None)]
    gets.clear()
    for _ in range(2):
        assert lm.judge(repo, br, seen=branches[br], github=True)[0] == "waiting"
    assert len(gets) == 1, gets
    lm.reset()
    print("  ok   two live judgments of one branch in a grouped pass read GitHub once")

    for failure in ("load", "observation"):
        memos = {}
        job = dict(entries[br], id="reader-failed", job_id="reader-failed-job")
        with patch.object(q, "_jread", return_value={}), patch.object(q, "event") as told, \
                patch.object(q, "_jupdate", side_effect=lambda name, fn: fn(memos.setdefault(name, {}))):
            if failure == "load":
                with patch.object(q, "landed_mod", side_effect=ImportError("unavailable reader")) as load:
                    assert q.own_proof("reader-failed", job, t=12345) is None and load.call_count == 1
            else:
                with patch.object(q, "landed_or_closed", return_value=None), \
                        patch.object(lm, "view_at", side_effect=OSError("unread observation")):
                    assert q.own_proof("reader-failed", job, t=12345) is None
            assert memos["landed-said.json"]["reader-failed"][2] == 12345
            assert [c.args[0] for c in told.call_args_list] == ["claim-proof-unread"], told.call_args_list
    print("  ok   an unavailable reader or observation keeps the scheduling fallback and judgment time")

    h = lm._mod("scan_helm", Path(__file__).resolve().parents[2] / "helm/bin/helmlib.py")
    rest[:] = [dict(row, merged_at=when)]
    tips = [(branches[br], None)]
    real_prs, real_judge = lm._prs, lm.judge
    with patch.dict(os.environ, PLAN_NO_GH="", STALLS_DEADLINE="", HELM_BOARD_POLL="", CLAUDE_HOOK_NO_GITHUB=""), \
            patch.object(h, "_top_proofs", return_value={}), patch.object(h, "_repo_prs_cached", return_value=(None, False)), \
            patch.object(h, "guarded", return_value=False), patch.object(h, "guard_unread_safe", return_value=False), \
            patch.object(h, "_resolve_run_tops", return_value=[repos[0]]), patch.object(h, "_ref_tips", return_value=tips):
        for interval in (None, 60):
            lm.reset()
            forwarded = []

            def counted_prs(r, b, recheck=None):
                forwarded.append(recheck)
                return real_prs(r, b, recheck)

            def with_interval(*args, **kw):
                return real_judge(*args, **dict(kw, recheck=interval))

            with patch.object(lm, "_prs", counted_prs), patch.object(lm, "judge", side_effect=with_interval):
                why = h._judge_top_landed(repos[0], br, tips, False, False, lm)
                assert "PR #3 merged" in why and forwarded == [interval], (why, forwarded)
                lm.reset()
                assert "PR #3 merged" in h.stall_branch_landed({}, [], lambda name: lm, repo, "fixture", br, "laptop")
        lm.reset()
        with patch.object(lm, "judge", return_value=("waiting", "not landed", None)), \
                patch.object(lm, "_prs", side_effect=lambda r, b: rest) as legacy:
            assert "PR #3 merged" in h._judge_top_landed(repos[0], br, tips, False, False, lm)
            assert legacy.call_args.args == (repo, br)
    lm.reset()
    print("  ok   Helm's actual PR adapter forwards rechecks, keeps two-argument calls and classifies merged stalls")

    # Negative stamps must age from the observation, across both outer queue caches and a closed-PR recheck.
    for check in ("own", "after", "closed"):
        lm.reset()
        recent.clear()
        stamps, memos = {}, {}
        start = q._gh_time(when) - 10
        answers[br] = connection(opened)
        answers[missing] = connection()
        job = dict(entries[br], id="age", job_id="age-job", put_unattended=True, tip=branches[br],
                   after=[dict(branch=missing), dict(branch=br)], queued_at=start)

        def update(name, fn):
            fn(memos.setdefault(name, {}))

        def record(r, b, **fields):
            stamps.setdefault(b, {}).update(fields)

        with patch.object(lm.time, "time", return_value=start) as clock, \
                patch.object(lm, "proofs", return_value=stamps), patch.object(lm, "keep_proof", side_effect=record), \
                patch.object(q, "_jread", side_effect=lambda name: copy.deepcopy(memos.get(name, {}))), \
                patch.object(q, "_jupdate", side_effect=update), patch.object(lm, "live_tip", return_value=branches[br]), \
                patch.object(q, "after_dead", return_value=None):
            q.prefetch_prs(entries)
            assert lm._prs(repo, br)[0]["state"] == "open"
            clock.return_value = start + 300
            if check == "own":
                assert q.own_proof("age", job) is None
                assert memos["landed-said.json"]["age"][2] == start
            elif check == "after":
                assert q.after_holds("age", job, cached=True)
                assert memos["after-said.json"]["age"][1] == start
            else:
                assert q.park_spent(dict(job, state=q.PARKED), "laptop") is None
                assert stamps[br]["gh_closed_checked"] == start
            clock.return_value = start + (800 if check == "closed" else 600)
            rest[:] = [dict(row, merged_at=None if check == "closed" else when)]
            recent[:] = rest
            lm.pass_close()   # queue memos persist; this earlier pass's grouped observations do not
            lm.recent_merges(repo)
            gets.clear()
            if check == "own":
                assert q.own_proof("age", job)[0] == "landed"
            elif check == "after":
                assert q.after_holds("age", job, cached=True) == "after %s: waiting not on origin/main yet" % missing
            else:
                assert q.park_spent(dict(job, state=q.PARKED), "laptop")[0] == "superseded"
            assert len(gets) == 1, (check, gets)
    lm.reset()
    print("  ok   queue holds use the oldest observation; newer closures invalidate negative stamps before live confirmation")

    lm.reset()
    recent.clear()
    stamps = {}
    answers[br] = connection(dict(closed, number=1, baseRefName="release"), dict(opened, number=2))
    with patch.object(lm.time, "time", return_value=q._gh_time(when) - 10) as clock, \
            patch.object(lm, "proofs", return_value=stamps), patch.object(lm, "keep_proof", side_effect=record), \
            patch.object(lm, "live_tip", return_value=branches[br]):
        q.prefetch_prs(entries)
        assert lm.pr_end(repo, br, 3000)[0] == "open"
        clock.return_value += 350
        rest[:] = [dict(row, number=1, base={"ref": "release"}), dict(row, number=2)]
        recent[:] = rest
        lm.pass_close()
        lm.recent_merges(repo)
        gets.clear()
        assert lm.pr_end(repo, br, 3000)[0] == "closed" and gets
    lm.reset()
    print("  ok   another PR's same-second closure cannot validate a stale open PR")

    for reader in ("judge", "end", "closed"):
        for interval in (60, 3000):
            lm.reset()
            recent.clear()
            stamps = {}
            answers[br] = connection(opened)
            start = q._gh_time(when) - 60
            with patch.object(lm.time, "time", return_value=start) as clock, \
                    patch.object(lm, "proofs", return_value=stamps), patch.object(lm, "keep_proof", side_effect=record), \
                    patch.object(lm, "live_tip", return_value=branches[br]):
                def read():
                    if reader == "judge":
                        return lm.judge(repo, br, github="cached", recheck=interval)[0]
                    if reader == "end":
                        return lm.pr_end(repo, br, interval)[0]
                    return lm.closed_unmerged(repo, br, recheck=interval)

                rest.clear()
                q.prefetch_prs(entries)
                expected = "waiting" if reader == "judge" else "open" if reader == "end" else None
                assert read() == expected
                clock.return_value = start + interval - 1
                assert read() == expected
                clock.return_value = start + interval + (1 if interval == 60 else 1000)
                rest[:] = [dict(row, merged_at=None if reader == "closed" else when)]
                gets.clear()
                result = read()
                if reader == "closed":
                    assert result and "closed unmerged" in result
                else:
                    assert result == ("landed" if reader == "judge" else "merged")
                assert len(gets) == (2 if reader == "end" else 1) and all("state=all" in p for p in gets), (reader, interval, gets)
    lm.reset()
    print("  ok   judge, PR end and closure rechecks refresh expired batches at their existing intervals")

    for fork_merged, fork_repo in ((True, {"id": 2}), (False, {"id": 2}), (True, None), (False, None)):
        lm.reset()
        answers[br] = connection(merged)
        own = dict(row, number=merged["number"], merged_at=when)
        later = datetime.datetime.fromtimestamp(q._gh_time(when) + 10, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        fork_event = dict(row, number=99, merged_at=later if fork_merged else None, closed_at=later,
                          head=dict(row["head"], repo=fork_repo), base={"ref": "main", "repo": {"id": 1}})
        recent[:] = [own, fork_event]
        with patch.object(lm.time, "time", return_value=q._gh_time(when) + 20):
            q.prefetch_prs(entries)
            assert lm._prs(repo, br)[0]["number"] == merged["number"]
            rest[:] = [own, fork_event]
            assert lm.recent_merges(repo) == {br: q._gh_time(when)} and not lm.recent_closes(repo)
            with patch.object(q.common, "api", return_value=(503, None)) as api, \
                    patch.object(lm, "heads", return_value=(main, "")), patch.object(lm, "live_tip", return_value=""):
                assert lm.judge(repo, br, github="cached")[0] == "landed"
                job = dict(entries[br], id="fork-event", job_id="fork-event-job", tip=branches[br], state=q.PARKED)
                assert q.landing_sweep_op("fork-event", job, q.now(), "laptop")["op"] == "prove"
                assert not api.called
    lm.reset()
    print("  ok   same-named fork merges and closures, deleted forks too, cannot invalidate a complete grouped merge")

    later = datetime.datetime.fromtimestamp(q._gh_time(when) + 1, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    answers[br] = connection(dict(closed, closedAt=later))
    recent[:] = [row]
    with patch.object(lm.time, "time", return_value=q._gh_time(when) + 20):
        q.prefetch_prs(entries)
        assert lm._prs(repo, br)[0]["closed_at"] == later
        rest[:] = [row]
        lm.recent_merges(repo)
        with patch.object(q.common, "api", return_value=(503, None)) as api:
            assert lm._prs(repo, br)[0]["closed_at"] == later and not api.called
    lm.reset()
    print("  ok   a newer closure of the same PR already reflects the older page event")


with patch.object(rc, "slot_share", return_value=str(share)), \
        patch("pwd.getpwnam", side_effect=lambda name: SimpleNamespace(pw_uid=os.getuid())):
    for i, repo in enumerate(repos):
        # users 1 and 2 are builder logins whose builder-source names the owner: they take its "no match" as read
        with patch("pwd.getpwuid", return_value=SimpleNamespace(pw_name=repo.name)), \
                patch.object(lm, "share_owner", return_value=repos[0].name if i else None):
            calls.clear()
            sweep(repo)
            assert count("ls-remote") == 1, (i, count("ls-remote"))
            assert pass_reads() == (0, 1), (i, pass_reads())
            if i == 0:
                assert scans() == 75, scans()
                assert 0 < count("ls-tree") <= 75 + 20, count("ls-tree")
            else:
                assert scans() == count("ls-tree") == 0, (i, calls)
            print("  ok   75-entry sweep, user %d: one origin read; %d content scans" % (i, scans()))
    with patch("pwd.getpwuid", return_value=SimpleNamespace(pw_name=repos[0].name)):
        calls.clear()
        sweep(repos[0])
        assert count("ls-remote") == 1 and scans() == count("ls-tree") == 0
        print("  ok   a later sweep reads live origin again and reuses unchanged proofs")

    # A cold scan raced by two user processes: the lock covers the memo reads and write alone (the landing review: a
    # lock held through the git work serialized every scan on a Mac), so both may scan the same key, never more than
    # once each, and both answer. The directory inode survives each atomic memo replace.
    barrier = multiprocessing.get_context("fork").Event()
    marker = root / "concurrent-scans"
    scan = lm.scan_main

    def worker(repo):
        def recording(*args):
            with marker.open("a") as out:
                out.write("scan\n")
            return scan(*args)
        with patch("pwd.getpwuid", return_value=SimpleNamespace(pw_name=repo.name)), \
                patch.object(lm, "MAX_COMMITS", 299), patch.object(lm, "scan_main", side_effect=recording):
            assert barrier.wait(60)
            assert lm.on_main_once(str(repo), main, base, main) is not None

    children = [multiprocessing.get_context("fork").Process(target=worker, args=(repo,)) for repo in repos[:2]]
    try:
        for child in children:
            child.start()
        barrier.set()
        for child in children:
            child.join(60)
        assert all(child.exitcode == 0 for child in children)
        assert marker.read_text() in ("scan\n", "scan\nscan\n"), marker.read_text()
    finally:
        for child in children:
            if child.is_alive():
                child.terminate()
            child.join()
    print("  ok   simultaneous users each scan at most once, and both answer")

    # The memo lock is free while the scan runs: another process's memo hit never waits behind this one's git work.
    import fcntl
    with patch("pwd.getpwuid", return_value=SimpleNamespace(pw_name=repos[0].name)):
        lock_dir = lm.scan_store(str(repos[0]))[2]
    assert Path(lock_dir) == share, lock_dir   # the directory on_main_once locks for this user, never the clone's

    def lock_free(*args):
        probe = os.open(str(lock_dir), os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            fcntl.flock(probe, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(probe, fcntl.LOCK_UN)
        finally:
            os.close(probe)
        return "c" * 40

    with patch("pwd.getpwuid", return_value=SimpleNamespace(pw_name=repos[0].name)), \
            patch.object(lm, "scan_main", side_effect=lock_free) as cold:
        assert lm.on_main_once(str(repos[0]), "d" * 40, base, main) == "c" * 40
        cold.assert_called_once()
    print("  ok   the memo lock is free while a scan runs")

    # A share where flock fails outright (ENOLCK, ENOTSUP) scans without the memo and leaks no fd.
    import errno
    fds_before = len(os.listdir("/dev/fd"))
    with patch("pwd.getpwuid", return_value=SimpleNamespace(pw_name=repos[0].name)), \
            patch("fcntl.flock", side_effect=OSError(errno.ENOLCK, "no locks")), \
            patch.object(lm, "scan_main", return_value="c" * 40) as cold:
        for _ in range(10):
            assert lm.on_main_once(str(repos[0]), "d" * 40, base, main) == "c" * 40
        assert cold.call_count == 10, cold.call_count
    assert len(os.listdir("/dev/fd")) == fds_before, (fds_before, len(os.listdir("/dev/fd")))
    print("  ok   a flock that fails outright scans without the memo and leaks no fd")

    # A one-shot claim's pre-start gate must use the same snapshot, including its closed/gone checks.
    def claim_walk(ctx, out):
        assert all(q.landed_or_closed(str(repos[0]), branch, gate=True) is None for branch in branches)
        return []

    with patch("pwd.getpwuid", return_value=SimpleNamespace(pw_name=repos[0].name)), \
            patch.object(q, "_claim", side_effect=claim_walk), patch.object(subprocess, "run", side_effect=counted):
        calls.clear()
        assert q.claim(None, sample=False) == []
        assert count("ls-remote") == 1 and scans() == 0
    print("  ok   a one-shot claim shares the sweep's git-call budget")

    # Another user's file is no authority (round 1's review, items 1 and 7): a peer's "no match" is a miss the owner
    # scans itself, and deep JSON in a peer's memo or runs.json (RecursionError) never stops the owner's pass.
    import hashlib
    fake_tip = "e" * 40
    key = hashlib.sha256(json.dumps([1, lm.MAX_COMMITS, lm.DROPPED, fake_tip, base, main]).encode()).hexdigest()
    peer_memo, peer_runs = share / "acct-one/landed-scans.json", share / "acct-two/runs.json"
    kept = {p: (p.read_bytes() if p.exists() else None) for p in (peer_memo, peer_runs)}
    try:
        peer_memo.write_text(json.dumps({key: None}))
        with patch("pwd.getpwuid", return_value=SimpleNamespace(pw_name=repos[0].name)), \
                patch.object(lm, "scan_main", return_value="c" * 40) as cold:
            assert lm.on_main_once(str(repos[0]), fake_tip, base, main) == "c" * 40
            cold.assert_called_once()
        print("  ok   a peer's planted no-match is scanned afresh by the owner")
        deep = "[" * 30000 + "]" * 30000
        peer_memo.write_text(deep)
        peer_runs.write_text(deep)
        with patch("pwd.getpwuid", return_value=SimpleNamespace(pw_name=repos[0].name)):
            with patch.object(lm, "scan_main", return_value=None) as cold:
                assert lm.on_main_once(str(repos[0]), "f" * 40, base, main) is None
                cold.assert_called_once()
            sweep(repos[0])
        print("  ok   deep JSON in a peer's memo or runs.json leaves the owner's scan and sweep going")
    finally:
        for p, b in kept.items():
            if b is None:
                p.unlink(missing_ok=True)
            else:
                p.write_bytes(b)

alias = root / "alias"
alias.symlink_to(repos[0], target_is_directory=True)
lm.reset()
calls.clear()
with patch.object(subprocess, "run", side_effect=counted):
    lm.heads(str(repos[0]), next(iter(branches)))
    lm.heads(str(alias), list(branches)[1])
assert count("ls-remote") == 1
print("  ok   linked spellings of one clone share its origin snapshot")

# A holder past the lock's bound never weakens a proof: the waiter scans itself and leaves the memo alone.
local_memo = Path(lm.git_dir(str(repos[0]))) / "claude/content-scans.json"
memo_before = local_memo.read_bytes() if local_memo.exists() else None
with patch("fcntl.flock", side_effect=BlockingIOError), \
        patch("time.monotonic", side_effect=[0, lm.GIT_TIMEOUT + 1]), \
        patch.object(lm, "scan_main", return_value="c" * 40) as cold:
    assert lm.on_main_once(str(repos[0]), next(iter(branches.values())), base, main) == "c" * 40
    cold.assert_called_once()
assert (local_memo.read_bytes() if local_memo.exists() else None) == memo_before
with patch.object(lm, "scan_store", side_effect=OSError("unavailable")), \
        patch.object(lm, "scan_main", return_value=None) as cold:
    assert lm.on_main_once(str(repos[0]), next(iter(branches.values())), base, main) is None
    cold.assert_called_once()
print("  ok   lock contention past its bound and unavailable memo storage both scan afresh")

# A failed live read never falls back to the clone's tracking refs or a previous pass's answer.
repo, br = repos[0], next(iter(branches))
lm.reset()
git(repo, "remote", "set-url", "origin", str(root / "absent.git"))
calls.clear()
with patch.object(subprocess, "run", side_effect=counted):
    assert all(lm.judge(str(repo), branch)[0] == "unknown" for branch in branches)
assert count("ls-remote") == 1
git(repo, "remote", "set-url", "origin", str(origin))
# A gate fails toward a run, so it asks an unanswered origin once more in the pass (a blip), never once per entry.
calls.clear()
with patch.object(subprocess, "run", side_effect=counted):
    assert q.landed_or_closed(str(repo), br, gate=True, closed=False) is None
    assert lm.origin_tip(str(repo), br) == branches[br]
    git(repo, "remote", "set-url", "origin", str(root / "absent.git"))
    lm._HEADS.clear()
    lm._HEADS[lm.remote_key(str(repo))] = lm.Unknown("down")
    assert all(q.landed_or_closed(str(repo), b, gate=True, closed=False) is None for b in branches)
assert count("ls-remote") == 1, [c for c in calls if "ls-remote" in c]   # the retry spent, 75 gates ask nothing
print("  ok   a gate asks an unanswered origin once more per pass, never once per entry")
git(repo, "remote", "set-url", "origin", str(origin))
lm.reset()
assert lm.judge(str(repo), br)[0] == "waiting"
print("  ok   unanswered origin is held once per pass; the next pass retries")

# Moving main invalidates a negative memo; a moved branch invalidates the positive proof too.
git(seed, "cherry-pick", next(iter(branches.values())), "--strategy-option=theirs")
git(seed, "push", "-q", str(origin), "main")
# a branch this clone holds and origin no longer does (landed and deleted, or never pushed): the sweep's gone road
gone_br = "claude/laptop/2026-12-08-scan-gone"
gone_tip = git(repo, "commit-tree", tree, "-p", base, input="gone work\n")
git(repo, "update-ref", "refs/heads/" + gone_br, gone_tip)
lm.reset()
fetches = []
real_git = lm._git


def failed_fetch(repo, *args, **kw):
    if args[:1] == ("fetch",):
        fetches.append(args)
        return subprocess.CompletedProcess(args, 124, "", "timeout")
    return real_git(repo, *args, **kw)


with patch.object(lm, "_git", side_effect=failed_fetch):
    assert all(lm.judge(str(repo), branch)[0] == "unknown" for branch in branches)
assert len(fetches) == 1
# A gate retries that fetch blip once in the pass, as main's per-entry fetch did (round 1's review, item 4), so a
# landed branch is never run again on a pass-long "could not fetch"; the retry is spent once, never once per entry.
with patch.object(lm, "_git", side_effect=failed_fetch):
    assert q.landed_or_closed(str(repo), br, base, gate=True, closed=False) is None
    assert len(fetches) == 2
    assert all(q.landed_or_closed(str(repo), b, base, gate=True, closed=False) is None for b in branches)
assert len(fetches) == 2
print("  ok   a gate retries a failed fetch of main's tip once per pass, never once per entry")
# The same pass-long mark on the sweep's road proves nothing, a gone branch least: a landed, deleted branch is never
# parked `branch-gone` (a person's park and its card) because one fetch of main's tip failed (round 2's review).
with patch.object(lm, "_git", side_effect=failed_fetch):
    assert q.landed_or_closed(str(repo), gone_br, gone_tip, gone=True, closed=False) is None
print("  ok   an unread origin proves no gone branch")
# A combined fetch that fails on a tip origin no longer serves must not mark main's sha unfetchable for the pass.
lm.reset()
moved = lm.remote_heads(str(repo))["refs/heads/main"]
assert not lm._exists(str(repo), moved)
gone_branch = "claude/laptop/2026-12-08-unserved"
with patch.object(lm, "remote_heads", return_value={"refs/heads/main": moved, "refs/heads/" + gone_branch: "d" * 40,
                                                   "refs/heads/" + br: branches[br]}):
    try:
        lm.heads(str(repo), gone_branch)
    except lm.Unknown:
        pass
    else:
        raise AssertionError("an unserved tip cannot read")
    assert lm.heads(str(repo), br) == (moved, branches[br])
print("  ok   one unserved tip in a combined fetch leaves main fetched for the pass's other branches")
lm.reset()
assert q.landed_or_closed(str(repo), gone_br, gone_tip, gone=True, closed=False)[0] == "landed"   # its tree is main's
git(repo, "update-ref", "-d", "refs/heads/" + gone_br)
print("  ok   …read, that landed and deleted branch is proved landed")
lm.reset()
assert lm.judge(str(repo), br, required_tip=branches[br])[0] == "landed"
assert lm.heads(str(repo), br)[0] == git(seed, "rev-parse", "HEAD")
assert q.landed_or_closed(str(repo), br, base, gate=True, closed=False)[0] == "landed"
# The fetch of observed shas must leave the stale tracking ref alone.
assert git(repo, "rev-parse", "origin/main") == main
# A queued copy from before a rewrite (/finish's curation): no ancestor of origin's tip, its content landed. As on main,
# origin's tip proves it, once a live read shows the pass's snapshot is still origin's (the fix round's regression).
raw = git(repo, "commit-tree", tree, "-p", base, input="raw copy before curation\n")
assert lm.origin_tip(str(repo), br) == branches[br] and not lm.held_by(str(repo), raw, branches[br])
# Prove each rewritten history by its content, including with the raw copy still held locally or archived.
# Neither tip contains the other: requiring that ancestry would run this completed build again.
assert not lm.held_by(str(repo), branches[br], raw)
git(repo, "update-ref", "refs/heads/" + br, raw)
git(repo, "update-ref", "refs/archive/" + br, raw)
lm.proofs_file(str(repo)).unlink(missing_ok=True)
assert lm.judge(str(repo), br, required_tip=raw)[0] == "landed"
assert lm.judge(str(repo), br, required_tip=branches[br])[0] == "landed"
calls.clear()
with patch.object(subprocess, "run", side_effect=counted):
    assert q.landed_or_closed(str(repo), br, raw, gate=True, closed=False)[0] == "landed"
assert count("ls-remote") == 1, calls
# Exercise the claim's real reader too; isolate only its scheduling memo, never the landing judge.
entry = {"repo": str(repo), "branch": br, "tip": raw, "host": "buildbox",
         "id": "rewrite-put", "job_id": "rewrite-job", "state": "queued"}
calls.clear()
with patch.object(q, "_jread", return_value={}), patch.object(q, "_jupdate"), \
        patch.object(subprocess, "run", side_effect=counted):
    assert q.own_proof("rewrite", entry)[0] == "landed"
assert count("ls-remote") == 1, calls
git(repo, "update-ref", "-d", "refs/heads/" + br)
git(repo, "update-ref", "-d", "refs/archive/" + br)
print("  ok   both rewritten histories have landed content; the claim accepts local and archived raw copies")
# The same copy on a host that never fetched it, as main's gate judged origin's tip alone.
assert q.landed_or_closed(str(repo), br, "e" * 40, gate=True, closed=False)[0] == "landed"
# Road 2 alone (bin/pr merge's record of origin's tip; no content proof, no kept proof): the queued copy is no tip
# the record must hold, as on main.
claude_dir = Path(lm.git_dir(str(repo))) / "claude"
lm.proofs_file(str(repo)).unlink(missing_ok=True)
(claude_dir / "launched").write_text("%s %s via #7 2026-12-09\n" % (br, branches[br]))
with patch.object(lm, "on_main_once", return_value=None):
    assert q.landed_or_closed(str(repo), br, raw, gate=True, closed=False)[0] == "landed"
(claude_dir / "launched").unlink()
# An unrelated push after the snapshot (a branch rebuilt from main with new work) looks the same to the snapshot.
extra = git(seed, "hash-object", "-w", "--stdin", input="rebuilt work\n")
listing = git(seed, "ls-tree", tree) + "\n100644 blob %s\trebuilt\n" % extra
rebuilt = git(seed, "commit-tree", git(seed, "mktree", input=listing), "-p", git(seed, "rev-parse", "HEAD"),
              input="rebuilt branch\n")
git(seed, "push", "-q", "--force", str(origin), "%s:refs/heads/%s" % (rebuilt, br))
git(repo, "fetch", "-q", "--no-tags", "--refmap=", "origin", rebuilt)
assert lm.origin_tip(str(repo), br) == branches[br]
assert lm.judge(str(repo), br, seen=rebuilt, required_tip=branches[br])[0] == "landed"
assert q.landed_or_closed(str(repo), br, rebuilt, gate=True, closed=False) is None
# A build put records no tip: a round pushed onto a landed branch mid-pass runs, as main's live read ran it.
assert q.landed_or_closed(str(repo), br, gate=True, closed=False) is None
# A park's closed and gone legs: a positive answer from the snapshot stands only while a live read agrees.
late = "claude/laptop/2026-12-08-pushed-mid-pass"
assert lm.origin_tip(str(repo), late) == ""
git(seed, "push", "-q", str(origin), "%s:refs/heads/%s" % (rebuilt, late))
with patch.object(lm, "judge", return_value=("waiting", "not on origin/main yet", None)), \
        patch.object(lm, "closed_unmerged", return_value="its PR #3 closed unmerged at abc1234"):
    assert q.landed_or_closed(str(repo), br, branches[br], gone=True) is None
    assert q.landed_or_closed(str(repo), late, rebuilt, gone=True) is None
    assert q.landed_or_closed(str(repo), "claude/laptop/2026-12-08-never", "", gone=True) == \
        ("superseded", "origin's branch is gone")
    git(seed, "push", "-q", "--force", str(origin), "%s:refs/heads/%s" % (branches[br], br))
    assert q.landed_or_closed(str(repo), br, branches[br], gone=True) == \
        ("superseded", "its PR #3 closed unmerged at abc1234")
git(seed, "push", "-q", str(origin), ":refs/heads/" + late)
print("  ok   a rewritten queued copy, here or not, is proved by an unmoved origin; a push after the snapshot runs")
# Add actual new content, beyond the earlier proved tip.
lm.reset()
assert lm.judge(str(repo), list(branches)[1])[0] == "landed"   # another entry warms the repo's snapshot at A
assert lm.origin_tip(str(repo), br) == branches[br]
(seed / "extra").write_text("more\n")
git(seed, "add", ".")
new_tree = git(seed, "write-tree")
new_tip = git(seed, "commit-tree", new_tree, "-p", branches[br], input="new work\n")
git(seed, "push", "-q", str(origin), "%s:refs/heads/%s" % (new_tip, br))
# The pass still sees A while a queue read can already contain B. Keep B's object here, but no local branch at B.
git(repo, "fetch", "-q", "--no-tags", "--refmap=", "origin", new_tip)
assert lm.origin_tip(str(repo), br) == branches[br]
assert lm.judge(str(repo), br, required_tip=branches[br])[0] == "landed"
assert lm.judge(str(repo), br, required_tip=new_tip)[0] == "waiting"
assert q.landed_or_closed(str(repo), br, new_tip, gate=True, closed=False) is None
assert q.landed_or_closed(str(repo), br, "f" * 40, gate=True, closed=False) is None
print("  ok   a cached origin snapshot cannot finish a newer or unavailable queued tip")
# A build put records no tip, and a finish may still name A while origin holds unlanded B. Both sweep roads
# must confirm origin too: the reducer accepts their prove, so the reader must never emit it from stale evidence.
with patch.object(q, "held_here", return_value=None):
    for state in ("queued", q.PARKED):
        for tip in ("", branches[br]):
            e = {"id": "moved-put", "job_id": "moved-job", "key": "moved", "repo": str(repo), "branch": br,
                 "state": state, "tip": tip, "host": "laptop", "lease_n": 0, "step": 1, "history": [],
                 "park": {"by": "laptop"}}
            assert q.park_spent(e, "laptop") is None, (state, tip)
            assert q.landing_sweep_op("moved", e, q.now(), "laptop") is None, (state, tip)
            with patch.object(lm, "live_tip", return_value=None):
                assert q.park_spent(e, "laptop") is None
                assert q.landing_sweep_op("moved", e, q.now(), "laptop") is None
            with patch.object(lm, "live_tip", return_value=branches[br]):
                assert q.park_spent(e, "laptop")[0] == "landed"
                op = q.landing_sweep_op("moved", e, q.now(), "laptop")
                rows = {"moved": copy.deepcopy(e)}
                assert op and q.apply_op(rows, op) == (True, "done"), op
                assert rows["moved"]["proof"]["road"] == "landed"
            if not tip:
                with patch.object(lm, "live_tip", side_effect=[branches[br], new_tip]) as live:
                    assert q.landing_sweep_op("moved", e, q.now(), "laptop") is None
                    assert live.call_count == 2   # origin moves after park_spent's check, before the prove
print("  ok   queued and parked sweeps keep unlanded pushes with no recorded tip or the old tip; unmoved tips finish")
# A dependency proof becomes permanent for this entry: confirm it before writing that marker, or a later fresh
# judge cannot restore the hold. This pass was warmed at A by another branch; the predecessor now holds B.
after_memos = {}
dependent = {"id": "dependent-put", "repo": str(repo), "branch": "claude/laptop/2026-12-12-dependent",
             "queued_at": q.now(), "after": [{"branch": br, "seen": "", "work": False}]}
marker = "landed dependent-put " + br


def after_update(name, fn):
    fn(after_memos.setdefault(name, {}))


with patch.object(q, "_jread", side_effect=lambda name: copy.deepcopy(after_memos.get(name, {}))), \
        patch.object(q, "_jupdate", side_effect=after_update):
    with patch.object(lm, "live_tip", return_value=None):
        assert "unknown" in q.after_holds("fleet:dependent", dependent)
        assert marker not in after_memos.get("after-seen.json", {})
    assert lm.origin_tip(str(repo), br) == branches[br]
    assert "waiting" in q.after_holds("fleet:dependent", dependent)
    assert lm.origin_tip(str(repo), br) == new_tip   # moved: refreshed and rejudged, not just held on the stale tip
    assert marker not in after_memos.get("after-seen.json", {})
    lm.reset()
    assert "waiting" in q.after_holds("fleet:dependent", dependent)   # no permanent marker can bypass this fresh hold
    landed_dep = dict(dependent, id="landed-dependent", after=[{"branch": list(branches)[1]}])
    assert q.after_holds("fleet:landed-dependent", landed_dep) is None
    assert "landed landed-dependent " + list(branches)[1] in after_memos["after-seen.json"]
    with patch.object(lm, "judge", side_effect=AssertionError("a confirmed dependency proof stays permanent")):
        assert q.after_holds("fleet:landed-dependent", landed_dep) is None
print("  ok   dependency proofs confirm live origin, rejudge moved work and never persist a stale positive")
lm.reset()
assert lm.judge(str(repo), br, required_tip=branches[br])[0] == "waiting"
git(seed, "push", "-q", "--force", str(origin), "%s:refs/heads/%s" % (main, br))
lm.reset()
assert lm.judge(str(repo), br)[0] != "landed"
print("  ok   main movement, new work and a force rewrite invalidate the corresponding cached evidence")

# A failed content scan is not persisted as a no-match, and malformed memo files are recomputed.
repo = repos[2]
memo = Path(lm.git_dir(str(repo))) / "claude/content-scans.json"
memo.parent.mkdir(parents=True, exist_ok=True)
memo.write_text("not json")
lm.reset()
real_git = lm._git


def failed_tree(repo, *args, **kw):
    if args[:1] == ("ls-tree",):
        return subprocess.CompletedProcess(args, 124, "", "timeout")
    return real_git(repo, *args, **kw)


with patch.object(lm, "_git", side_effect=failed_tree):
    assert lm.judge(str(repo), list(branches)[1])[0] == "unknown"
assert memo.read_text() == "not json"
lm.reset()
assert lm.judge(str(repo), list(branches)[1])[0] == "landed"
print("  ok   malformed memos and failed git calls cannot become cached proofs")

# A cached matching commit must be on the same first-parent path as a fresh scan, not merely an ancestor.
side = "claude/laptop/2026-12-08-side"
git(seed, "reset", "--hard", "-q", "HEAD")
git(seed, "checkout", "-q", "-b", side, base)
(seed / "side").write_text("side work\n")
git(seed, "add", ".")
git(seed, "commit", "-qm", "side work")
side_tip = git(seed, "rev-parse", "HEAD")
git(seed, "checkout", "-q", "main")
git(seed, "merge", "--no-ff", "--no-commit", side)
git(seed, "rm", "-q", "-f", "side")
git(seed, "commit", "-qm", "merge discarding side work")
git(seed, "push", "-q", str(origin), "main", side)
memo.write_text("{}")
lm.reset()
seen = [{"sha": side_tip, "fork": base}]
assert lm.judge(str(repo), side, sightings=seen)[0] != "landed"
data = json.loads(memo.read_text())
assert len(data) == 1 and list(data.values()) == [None]
data[next(iter(data))] = side_tip
memo.write_text(json.dumps(data))
lm.reset()
assert lm.judge(str(repo), side, sightings=seen)[0] != "landed"
assert list(json.loads(memo.read_text()).values()) == [None]
print("  ok   a cached candidate off main's first-parent path cannot prove completion")

# Real subprocess pipes must preserve pathname bytes, including CR/CRLF, before exact-path filtering.
# Build trees in the index so host filesystem restrictions cannot change the fixture's names.
names_repo = root / "newlines"
names_repo.mkdir()
git(names_repo, "init", "-q", "-b", "main")
git(names_repo, "commit", "-q", "--allow-empty", "-m", "base")
names_base = git(names_repo, "rev-parse", "HEAD")
git(names_repo, "config", "remote.origin.url", str(names_repo))


def named_tree(name, contents):
    git(names_repo, "read-tree", names_base)
    blob = git(names_repo, "hash-object", "-w", "--stdin", input=contents)
    git(names_repo, "update-index", "--add", "--cacheinfo", "100644,%s,%s" % (blob, name))
    return git(names_repo, "write-tree")


for i, name in enumerate(("file", "file\nname", "file\rname", "file\r\nname")):
    name_branch = "claude/laptop/2026-12-08-newline-%d" % i
    ours = named_tree(name, "branch work\n")
    theirs = named_tree(name, "different work\n")
    tip = git(names_repo, "commit-tree", ours, "-p", names_base, input="branch %d\n" % i)
    other = git(names_repo, "commit-tree", theirs, "-p", names_base, input="main %d\n" % i)
    git(names_repo, "update-ref", "refs/heads/" + name_branch, tip)
    git(names_repo, "update-ref", "refs/heads/main", other)
    lm.reset()
    ours_entries = lm.entries(str(names_repo), tip, [name])
    theirs_entries = lm.entries(str(names_repo), other, [name])
    assert set(ours_entries) == set(theirs_entries) == {name}, repr(name)
    assert ours_entries[name] != theirs_entries[name], repr(name)
    assert lm.judge(str(names_repo), name_branch, required_tip=tip)[0] == "waiting", repr(name)
    matching = git(names_repo, "commit-tree", ours, "-p", names_base, input="matching main %d\n" % i)
    git(names_repo, "update-ref", "refs/heads/main", matching)
    lm.reset()
    assert lm.judge(str(names_repo), name_branch, required_tip=tip)[0] == "landed", repr(name)
print("  ok   plain, LF, CR and CRLF names: different blobs wait; matching blobs land")

# sweep-repeat-reads: a pair of commits is asked its merge-base once per pass, and a branch's local and archived refs are
# read in one process but afresh each time: a ref or a main that moves during the pass is judged as it stands.
lm.reset()
calls.clear()


def pair_asks():
    return [tuple(args[-2:]) for args in calls if "merge-base" in args and "--is-ancestor" not in args]


def pair_commit(parent, name, text):
    """A commit on PARENT of pair_repo that writes NAME."""
    git(pair_repo, "read-tree", parent)
    blob = git(pair_repo, "hash-object", "-w", "--stdin", input=text)
    git(pair_repo, "update-index", "--add", "--cacheinfo", "100644,%s,%s" % (blob, name))
    return git(pair_repo, "commit-tree", git(pair_repo, "write-tree"), "-p", parent, input=text)


pair_repo, pair_br = root / "pair", "claude/laptop/2026-12-24-pair"
real_run(["git", "init", "-q", str(pair_repo)], check=True)
pair_base = git(pair_repo, "commit-tree", git(pair_repo, "write-tree"), input="pair base\n")
tip = pair_commit(pair_base, "work", "work\n")
pair_main = pair_commit(pair_base, "other", "other\n")
for ref, sha in (("remotes/origin/main", pair_main), ("remotes/origin/" + pair_br, tip), ("heads/" + pair_br, tip)):
    git(pair_repo, "update-ref", "refs/" + ref, sha)
git(pair_repo, "config", "remote.origin.url", str(pair_repo))


def pair_judge():
    return lm.judge(str(pair_repo), pair_br, required_tip=tip, fetch=False)[0]


with patch.object(subprocess, "run", side_effect=counted):
    assert pair_judge() == "waiting"
    assert len(pair_asks()) == 1, pair_asks()
    first = len(calls)
    calls.clear()
    assert pair_judge() == "waiting"
    assert not pair_asks() and sum("--batch-check" in str(args) for args in calls) == 1, calls
    print("  ok   one merge-base per tip and main in a pass (%d git calls, then %d)" % (first, len(calls)))
with patch.object(lm, "keep_proof"):   # no kept proof: each verdict below is the refs' own
    git(pair_repo, "update-ref", "refs/remotes/origin/main", pair_commit(pair_main, "work", "work\n"))
    assert pair_judge() == "landed"
    onward = pair_commit(tip, "more", "more\n")
    git(pair_repo, "update-ref", "refs/heads/" + pair_br, onward)
    assert pair_judge() == "waiting"
    git(pair_repo, "update-ref", "refs/heads/" + pair_br, tip)
    assert pair_judge() == "landed"
print("  ok   a main or a local ref that moves during the pass is judged afresh")

# what may not be kept: a failure, a word that is no full sha, a shallow clone's answer
lm.reset()
with patch.object(lm, "_git", side_effect=lambda r, *a, **k: subprocess.CompletedProcess(a, 124, "", "timeout")
                  if a[0] == "merge-base" else real_git(r, *a, **k)):
    try:
        lm.merge_base(str(pair_repo), tip, pair_base)
    except lm.Unknown:
        pass
    else:
        raise AssertionError("a merge-base that failed cannot read")
assert lm.merge_base(str(pair_repo), tip, pair_base) == pair_base
calls.clear()
shallow = root / "shallow"
real_run(["git", "clone", "-q", "--depth", "1", "--no-single-branch", origin.resolve().as_uri(), str(shallow)], check=True)
top = git(shallow, "rev-parse", "HEAD")
with patch.object(subprocess, "run", side_effect=counted):
    for _ in range(2):
        assert lm.merge_base(str(pair_repo), "refs/remotes/origin/" + pair_br, pair_base) == pair_base
        assert lm.merge_base(str(shallow), top, top) == top
assert len(pair_asks()) == 4, pair_asks()
print("  ok   a failed merge-base, a ref's name and a shallow clone's answer are never kept")

# the batch reads each name as rev-parse does: a branch, an annotated tag, a blob, a broken ref, none
git(pair_repo, "tag", "-a", "-m", "t", "pair-tag", tip)
git(pair_repo, "update-ref", "refs/pair/blob", git(pair_repo, "rev-parse", tip + ":work"))
broken = pair_repo / ".git/refs/pair/broken"
broken.write_text("d" * 40 + "\n")
names = ["refs/remotes/origin/" + pair_br, "refs/tags/pair-tag", "refs/pair/blob", "refs/pair/broken", "refs/pair/none", tip]
alone = [lm._out(str(pair_repo), "rev-parse", "--verify", "-q", n + "^{commit}") for n in names]
assert alone == [tip, tip, "", "", "", tip] == lm._commits(str(pair_repo), names), lm._commits(str(pair_repo), names)
with patch.object(lm, "_git", side_effect=lambda r, *a, **k: subprocess.CompletedProcess(a, 128, "torn", "fatal")
                  if a[0] == "cat-file" else real_git(r, *a, **k)):
    assert lm._commits(str(pair_repo), names) == alone
broken.unlink()
print("  ok   refs read in one process peel as rev-parse peels them; a batch git did not answer is asked one by one")

# sweep-one-reader: between pass_open and pass_close one git process a repo says which commits are here and what a ref
# names, still read from disk at each question, and one history says which commit holds which.
R = str(pair_repo)
left = pair_commit(pair_base, "left", "left\n")
right = pair_commit(pair_base, "right", "right\n")
cross = [git(pair_repo, "commit-tree", left + "^{tree}", "-p", x, "-p", y, input="cross %s\n" % x)
         for x, y in ((left, right), (right, left))]
lone = git(pair_repo, "commit-tree", left + "^{tree}", input="no parent\n")
every = [pair_base, tip, onward, left, right, lone, *cross]


def by_git(a, b):
    r = real_run(["git", "-C", R, "merge-base", a, b], capture_output=True, text=True)
    return (real_run(["git", "-C", R, "merge-base", "--is-ancestor", a, b]).returncode == 0,
            r.stdout.strip() if r.returncode == 0 else None)


def by_judge(a, b):
    try:
        return lm._anc(R, a, b), lm.merge_base(R, a, b)
    except lm.Unknown:
        return lm._anc(R, a, b), None


lm.reset()
lm.pass_open()
calls.clear()
with patch.object(subprocess, "run", side_effect=counted):
    answers = {(a, b): by_judge(a, b) for a in every for b in every}
    assert lm._commits(R, names) == [tip, tip, "", "", "", tip]
    assert all(lm._exists(R, x) for x in every) and not lm._exists(R, "e" * 40)
assert answers == {(a, b): by_git(a, b) for a in every for b in every}
assert len(git(pair_repo, "merge-base", "--all", *cross).split()) == 2, "the fixture's two best bases"
told = [c for c in calls if c[3] == "merge-base"]
# git is asked where it alone picks: two best bases, and none
assert told and all({c[-2], c[-1]} == set(cross) or lone in c[-2:] for c in told), told
assert {c[3] for c in calls} == {"merge-base", "rev-parse", "rev-list"}, calls   # no `cat-file`, for the missing one either
print("  ok   a pass's one reader and one history answer as git does, a criss-cross and unrelated commits included")

# the reader sees what the pass itself, or another process, writes meanwhile
moving = "refs/heads/claude/laptop/2026-12-24-moving"
assert lm._commits(R, [moving]) == [""]
for at in (left, right):
    git(pair_repo, "update-ref", moving, at)
    assert lm._commits(R, [moving]) == [at]
git(pair_repo, "pack-refs", "--all")
git(pair_repo, "update-ref", moving, left)
git(pair_repo, "pack-refs", "--all")
assert lm._commits(R, [moving]) == [left]
late = pair_commit(right, "late", "late\n")   # no ref holds it, and it is newer than the history's read
assert lm._exists(R, late) and lm._anc(R, right, late) and not lm._anc(R, late, right)
assert lm.merge_base(R, late, left) == pair_base
git(pair_repo, "repack", "-q", "-a", "-d", "-k")
assert lm._commits(R, [moving, late]) == [left, late]
print("  ok   a ref that moved, a commit made and a repack during the pass are read as they stand")

# no answer from the shared process: asked of git as outside a pass, and never waited for again
proc = lm._PASS["readers"][R, ()].proc
proc.kill()
proc.wait()
assert lm._commits(R, [moving, "refs/pair/none"]) == [left, ""]
lm._OBJECTS.clear()
assert lm._exists(R, tip) and lm._PASS["readers"][R, ()].proc is None
lm.pass_open()
with patch.object(lm, "GIT_TIMEOUT", .2), patch.object(lm.select, "select", return_value=([], [], [])):
    assert lm.pass_commits(R, [tip]) is None
assert lm._commits(R, [tip]) == [tip]
lm.pass_open()
assert lm.pass_commits(R, ["two\nlines"]) is None and lm.pass_commits(str(shallow), [top]) == [top]
assert lm._pass_history(str(shallow), "anc", top, top) is None and lm._pass_history(R, "anc", "main", tip) is None
assert lm.pass_commits(R, [tip], {"GIT_NO_LAZY_FETCH": "1"}) == [tip] and len(lm._PASS["readers"]) == 3
held = [r.proc for r in lm._PASS["readers"].values() if r.proc]
lm.reset()
assert lm._PASS is None and held and all(p.poll() is not None for p in held)
assert lm.pass_commits(R, [tip]) is None and lm._commits(R, [tip]) == [tip]
print("  ok   a reader that ended or hangs, a shallow clone and a closed pass fall back to git; no process is left")

# a tip that is no text is a name git does not know, as outside a pass, never the end of the sweep
lm.pass_open()
assert lm.pass_commits(R, [12345, None, tip]) == ["", "", tip] and not lm._exists(R, 12345)
assert lm._pass_history(R, "anc", 12345, tip) is None


class Stopped(BaseException):
    """What no handler of the reader names."""


reader = lm._PASS["readers"][R, ()]
with patch.object(lm.select, "select", side_effect=Stopped):
    try:
        lm.pass_commits(R, [left])
        raise AssertionError("the stop was swallowed")
    except Stopped:
        pass
assert reader.proc is None and lm._commits(R, [right]) == [right]
lm.reset()
print("  ok   a tip that is a number names nothing; a reader stopped before its answer is never asked again")

# a history that does not load is read once, and one absent commit retires nothing but itself
hurt = pair_repo.parent / "hurt-history"
hurt.mkdir()
git(hurt, "init", "-q")
blank = git(hurt, "write-tree")
line = []
for n in range(6):
    line.append(git(hurt, "commit-tree", blank, *(("-p", line[-1]) if line else ()), input="c%d\n" % n))
git(hurt, "update-ref", "refs/heads/main", line[-1])
sides = [git(hurt, "commit-tree", blank, "-p", line[-1], input="side %d\n" % n) for n in range(4)]
H = str(hurt)


def told_of(ask, x):
    try:
        return ask(H, line[-1], x)
    except lm.Unknown:   # git's own walk may meet the lost commit
        return "unknown"


def reads(tips, shared=True):
    lm.reset()
    if shared:
        lm.pass_open()
    calls.clear()
    with patch.object(subprocess, "run", side_effect=counted):
        got = [(told_of(lm._anc, x), told_of(lm.merge_base, x)) for x in tips]
    return got, count("rev-list"), count("merge-base")


assert reads(sides) == ([(True, line[-1])] * 4, 5, 0), calls   # the whole once, then each tip no ref holds
lm.reset()
lm.pass_open()
assert lm._pass_history(H, "anc", "e" * 40, line[-1]) is None and lm._pass_history(H, "anc", line[0], line[-1]) is True
(hurt / ".git/objects" / line[1][:2] / line[1][2:]).unlink()
alone = reads(sides, shared=False)
assert alone[1:] == (0, 8) and reads(sides) == (alone[0], 2, 8), alone
lm.reset()
print("  ok   a history that does not load is read once a pass, then git is asked")

# a sweep opens the readers and closes them whichever way it ends
for end in (None, RuntimeError("stop")):
    seen = []

    def body(*a, **k):
        seen.append(lm.pass_commits(R, [tip]))
        seen.append(lm._PASS["readers"][R, ()].proc)
        if end:
            raise end
        return 0
    with patch.object(q, "_sweep", side_effect=body), patch.object(q, "vendor_tend", return_value=set()), \
            patch.multiple(q, primary_ff_soon=lambda: None, words_tend=lambda: None, rotation_tend=lambda: None,
                           unpushed_tend=lambda: None,
                           drain_tend=lambda: None, watch_tend=lambda: None, event=lambda *a, **k: None,
                           ag_tend=contextlib.nullcontext, words_ticks=contextlib.nullcontext):
        try:
            assert q.cmd_sweep(None, None) == 0 and end is None
        except RuntimeError as x:
            assert x is end
    assert seen[0] == [tip] and seen[1].poll() is not None and lm._PASS is None
print("  ok   a sweep that ends or dies leaves no reader running")

# a landed.py older than its readers: the sweep runs without them, and its upkeep still follows
kept = []
with patch.object(q, "_LANDED", [SimpleNamespace(reset=lambda: None)]), patch.object(q, "_sweep", return_value=0), \
        patch.object(q, "vendor_tend", return_value=set()), \
        patch.multiple(q, primary_ff_soon=lambda: None, words_tend=lambda: None, rotation_tend=lambda: None,
                           unpushed_tend=lambda: None,
                       drain_tend=lambda: None, watch_tend=lambda: kept.append("tended"),
                       event=lambda what, **k: kept.append(what),
                       ag_tend=contextlib.nullcontext, words_ticks=contextlib.nullcontext):
    assert q.cmd_sweep(None, None) == 0
assert kept == ["sweep-readers", "tended"], kept
print("  ok   an older landed.py costs a sweep its readers alone")

# a branch's reflog is read again only once its file changed
log_br = "claude/laptop/2026-12-24-log"
git(pair_repo, "update-ref", "--create-reflog", "-m", "branch: Created from main", "refs/heads/" + log_br, pair_base)
calls.clear()
with patch.object(subprocess, "run", side_effect=counted):
    first = lm._reflog(R, log_br)
    assert first == "%s branch: Created from main" % pair_base == lm._reflog(R, log_br)
    git(pair_repo, "update-ref", "-m", "commit: work", "refs/heads/" + log_br, tip)
    assert lm._reflog(R, log_br).splitlines() == ["%s commit: work" % tip, first]
    assert lm._reflog(R, "claude/laptop/none") == ""
assert sum(c[3] == "reflog" for c in calls) == 3, calls
print("  ok   a reflog is kept while its file stands unwritten")
