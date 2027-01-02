#!/usr/bin/env python3
"""main_red — one helm card per red that main shares on this host, and the landings that wait on it.

  main_red.py compare --worktree W --out O   a landing's finished red check (O, check's --out folder) judged against
                                            main on this host: exit 75 and an ⏳ line naming the card when every
                                            failing case of every red command fails the same way on main here; any
                                            other exit keeps the ordinary failure, its reason said on stderr
  main_red.py refresh                       health's full pass: each open card's command again on main here, under
                                            the login and mode that saw it; only a pass clears it

The 11-30 sitting's D3-A, part 1: 22 of a week's 35 stopped landings stopped on a red no branch caused, each with its
own 🛑. Now the first landing to meet such a red opens the card "main is red on <host>: <command>" with one fix brief,
every later one waits on that card with an ⏳ line, and the lander's `main-red` road re-puts each once health has seen
the command pass on main.

Two judges, one rule. `check --main-red` (check_compare.py, the finish-stops study's D2-B) asks whether a red may LAND;
this asks whether a red is MAIN'S, so its landing WAITS for main's fix instead of asking the owner. The test is
check_compare's rule 1 and rule 3, read with its own Run and read_log so the two never drift: every failing case of the
branch's run fails on main's run of the same command here, with the same exit, and every case main's run passed or
failed is in the branch's run; every command ran to a verdict. Its rule 2 (the branch touches the command's files) and
its CI rule are left out on purpose: a wrong wait costs one more landing run once main is green (the road starts once
per branch, then the ordinary stop), where a wrong land would merge a red. These local entry points never judge CI:
a runner's red is no evidence of this host's. Main runs at origin/main's tip, not the branch's base: the card says main is red now.

`compare_ci` separately returns S52's read-only CI proof for S21, bound to S19's immutable capture. It creates no card or wait.

A wait needs a refresh that will clear it: compare waits only on a host whose full health pass ran refresh within
REFRESH_FRESH (its stamp, refreshed.json), and a card open past CARD_MAX_AGE is the owner's again (the lander's road
refuses without MAIN_RED_WAIT, so the tick's 3 h bound raises it). A card whose command left main's check line or runs on CI now, or whose
repo is gone, is cleared with that reason. Refresh keeps health's BOOTSTRAP_UNATTENDED (launchd cannot read Drive), so
a clear it makes is marked cleared_ctx "health", and a landing red again at that very main takes the ordinary stop. Nothing here fetches, moves a caller's checkout, files an issue or dispatches.
"""
import argparse
import contextlib
from dataclasses import fields, is_dataclass
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import time
from types import SimpleNamespace
from collections.abc import Mapping

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lib"))  # cq: path-load standalone tool resolves its module core
import core_path  # noqa: E402
sys.path.insert(0, core_path.hooks())  # cq: path-load standalone tool imports the resolved core
import common  # noqa: E402

BIN = Path(__file__).resolve().parent
RUN_TIMEOUT = 2 * 3600       # per red command: a whole module suite has run past an hour on a loaded host
WAIT_RC = 75                 # compare's "main's red: wait on the card"
REFRESH_FRESH = 26 * 3600    # a daily full health pass, and two hours' slack
CARD_MAX_AGE = 48 * 3600     # an open card past this is raised to the owner through the tick's bound
MAIN_RED_WAIT = "waiting on the shared main-red helm card"   # the one wait helm's lander_tick leaves unbounded
GONE_FROM_LINE = "not in the check line"   # check's refusal of an --only that names nothing in main's line
ON_CI = "a whole suite: this repo's checks run on CI"   # …and of one CI runs since: CI's red then, no host's card

cc = common.load_source("check_compare", BIN / "check_compare.py")   # the D2-B judge: its run and log readers are ours
build_red = common.load_source("build_red", BIN / "build_red.py")


def capture_build(wt, loop, restore=(), preparation=None):
    return build_red.capture(SimpleNamespace(**globals()), wt, loop, restore, preparation)


def compare_build(wt, ident, loop):
    return build_red.compare(SimpleNamespace(**globals()), wt, ident, loop)


def _ci_plain(value):
    """Copy verified records, including their read-only mappings, to versioned JSON evidence."""
    if is_dataclass(value):
        return {f.name: _ci_plain(getattr(value, f.name)) for f in fields(value)}
    if isinstance(value, Mapping):
        return {k: _ci_plain(v) for k, v in value.items()}
    if isinstance(value, tuple) and hasattr(value, "_asdict"):
        return _ci_plain(value._asdict())
    if isinstance(value, (tuple, list)):
        return [_ci_plain(v) for v in value]
    return value


def _ci_cases(suite):
    """Case text stays local to the log reader; evidence carries opaque keys and exact counts."""
    def key(k):
        return build_red.digest(list(k))
    return {"fails": {key(k): v for k, v in sorted(suite.fails.items())},
            "seen": sorted(key(k) for k in suite.oks | set(suite.fails)),
            "members": [[m.name, m.rc] for m in suite.members], "exit_code": suite.rc,
            "context": _ci_plain(suite.setup.context), "log_sha256": suite.sha256}


def _ci_assertion(rows):
    """Require bracket-bounded helper output. An unfinished value or unframed continuation is unknown."""
    import ci_log
    text = "\n".join(rows).rstrip()

    def field(at):
        ci_log._need(0 <= at < len(text) and text[at] == "[", "assertion diagnostic boundary is unknown")
        depth = 0
        for i in range(at, len(text)):
            depth += (text[i] == "[") - (text[i] == "]")
            if depth == 0:
                return i + 1
        raise ci_log.Unknown("assertion diagnostic boundary is unknown")

    at = field(text.find("["))
    if text.startswith("expected ["):
        ci_log._need(text[at:].startswith(" got ["), "assertion diagnostic boundary is unknown")
        at = field(at + len(" got "))
    elif text.startswith("["):
        sep = re.match(r" (?:not in|in|found in) (?=\[)", text[at:])
        if sep:
            at = field(at + len(sep[0]))
        elif text[at:].startswith(" found"):
            at += len(" found")
    # has() may append a file dump, explicitly prefixed by `|`. Other unframed output is not a known boundary.
    tail = text[at:]
    ci_log._need(not tail or tail.startswith("\n") and all(
        not line.strip() or re.match(r"^\s+\|(?: |$)", line) for line in tail.splitlines()),
        "assertion diagnostic boundary is unknown")
    return text


def _ci_unittest(rows):
    """Require a bounded unittest block whose tracebacks all have exception messages."""
    import ci_log
    why = "unittest diagnostic boundary or traceback is unknown"
    # a test with a docstring prints its first line between the header and the rule
    rule = 1 if len(rows) > 1 and re.fullmatch(r"-{10,}", rows[1]) else 2
    ci_log._need(len(rows) >= rule + 3 and re.fullmatch(r"-{10,}", rows[rule]) and rows[rule + 1] == cc.TRACEBACK, why)
    traces = [i for i, line in enumerate(rows) if line == cc.TRACEBACK]
    for n, start in enumerate(traces):
        stop = traces[n + 1] if n + 1 < len(traces) else len(rows)
        exc = next((line for line in rows[start + 1:stop] if line.strip() and not line[:1].isspace()), "")
        ci_log._need(re.fullmatch(r"[\w.]+:\s*\S.*", exc), why)
    return "\n".join(rows)


def _ci_details(suite, slug, skips=False):
    import ci_log
    if skips:   # the suites' `--   skip` rows, unittest's verbose ones and its totals, in a parallel slice or not
        norm, out = ci_log.ci_normalizer(slug), []
        for line in suite.setup.suite_step.body:
            line = re.sub(r"^\[\d+\] ", "", line)
            total = re.match(r"(?:OK|FAILED) \(.*\b(skipped=\d+)", line)
            if total or re.search(r"^\s*(?:--\s.*\bskip(?:ped)?\b|skip\b)|\.\.\. skipped\b", line):
                out.append(total.group(1) if total else norm(line))
        return tuple(sorted(out))   # parallel slices end in any order
    plain = ci_log.ci_normalizer(slug, spaces=False)

    def norm(text):   # a value may differ in whitespace alone; a passing program's total differs in its time alone
        return re.sub(r"(?m)^(Ran \d+ tests? in )[\d.]+s$", r"\1<time>", plain(text))

    return {"cases": tuple(sorted((m.name, key, norm(_ci_assertion(rows))) for m in suite.members if m.rc
                                  for key, rows in m.diagnostics)),
            "tails": tuple((m.name, tuple(sorted(norm("\n".join(rows)) for rows in m.diagnostic_tails)))
                           for m in suite.members if m.rc),
            "unittest": tuple(sorted((m.name, key, norm(_ci_unittest(rows))) for m in suite.members if m.rc
                                     for key, rows in m.unittest_diagnostics))}


def _ci_ran_less(pr, main):
    """Whether a unittest program of the PR's suite ran fewer tests than main's: its dots name no missing case."""
    a, b = (sorted(((m[1] or "", int(m[2])) for line in s.setup.suite_step.body
                    if (m := re.match(r"(\[\d+\] )?Ran (\d+) tests? in ", line))), key=lambda r: r[0])   # by slice, in order
            for s in (pr, main))
    return [r[0] for r in a] != [r[0] for r in b] or any(x[1] < y[1] for x, y in zip(a, b))


def compare_ci(wt, out, observed_main, slug=None, provider=None, pr_runs=None, required=None, log_max_bytes=None):
    """Read-only S52 verdict for S21. OUT is S19's immutable capture digest, never a restored check folder.

    The caller fetches origin/main first. An injected provider is one bounded ci_actions.Actions (subclasses may
    replay offline); its request budget and deadline cover the entire pass. No result credits protection or lands work.
    """
    sys.path.insert(0, str(BIN))  # cq: path-load CI readers belong to this installed module, including for a peer's caller
    import ci_actions as ca
    import ci_build as cb
    import ci_log as cl
    import ci_main as cm
    import ci_profile as cp
    unknown = {"verdict": "unknown", "reason": "CI comparison evidence is incomplete or unsupported"}
    try:
        until = time.monotonic() + build_red.COMPARE_BOUND
        if provider is not None:
            if not isinstance(provider, ca.Actions):
                return unknown.copy()
            until = min(until, provider.until)
        summary = cb.read_summary(SimpleNamespace(**globals()), wt, out, observed_main=observed_main, until=until)
        if summary.unrun or not summary.ci_failed_at or log_max_bytes not in (None, ca.MAX_BYTES):
            return unknown.copy()
        slug = slug or (summary.ci_observation or {}).get("repository")
        api = ca.Actions(slug, until) if provider is None else provider
        if not isinstance(api, ca.Actions) or api.slug != slug:
            return unknown.copy()
        api.until = min(api.until, until)
        repo = cp.GitRepo(wt, api.until, keep=True)
        ctx = cb.resolve_red_context(api, repo, summary, required=required, pr_runs=pr_runs)
        attempt = cb.validate_pr_attempt(api, repo, ctx)
        tip = repo._git("rev-parse", "refs/remotes/origin/main^{commit}").decode().strip()
        main = cm.for_comparison(api, wt, observed=observed_main, tip=tip, failed=summary.ci_failed_at,
                                 now=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
        pairs, incomplete, mismatch = [], False, False
        for child in attempt.suites:
            if child.job["conclusion"] != "failure":
                continue
            try:
                mid = child.setup.suite_id
                job = main.jobs.get(mid)
                if job is None:
                    raise cp.Unknown("main lacks a counterpart")
                a = cp.shard_at(repo, summary.tested, mid)
                b = cp.shard_at(repo, main.run["head_sha"], mid)
                pr = cl.read_suite_step(child.setup, expected_cmd=a.command, expected_members=a.members, repo=slug)
                log = api.log(job["id"], main.run["id"], main.run["run_attempt"], listed=job)
                ms = cl.read_suite(job, log.text, run=main.run, expected_sha=main.run["head_sha"],
                                   expected_cmd=b.command, expected_members=b.members, sha256=log.sha256)
                actions = [m[1] for line in cl.split_steps(job, log.text)["Set up job"].body
                           if (m := re.fullmatch(r"Download action repository 'actions/checkout@v4' \(SHA:([0-9a-f]{40})\)", line))]
                snap = ctx.red_runs[0].captured_run
                pair = cp.verify_pair(repo, attempt.run, child.job, main.run, job, mid, slug=slug,
                                      pr_number=ctx.pr_number, base_ref=ctx.base_ref,
                                      captured_base=snap.get("captured_base"), captured_merge=snap["merge"], base_tip=snap["base_tip"],
                                      pr_action_sha=child.profile.checkout_action_sha,
                                      main_action_sha=actions[0] if len(actions) == 1 else None)
                shard = cp.verify_shard(repo, pair, pr, ms)   # verify even a green counterpart's context
                if _ci_details(pr, slug, True) != _ci_details(ms, slug, True):
                    raise cp.Unknown("optional tool coverage differs")
                inputs = cp.same_inputs(repo, main.run["head_sha"], observed_main, mid)
                fork = cp.fork_of(repo, summary.tested, observed_main, mid)
                if fork.base not in repo.line(observed_main):
                    raise cp.Unknown("fork is not on main's line")
                pc, mc = _ci_cases(pr), _ci_cases(ms)
                pd, md = _ci_details(pr, slug), _ci_details(ms, slug)   # incomplete details dominate every difference
                mismatch |= (not pr.fails or not ms.fails or pr.rc != ms.rc or pc["members"] != mc["members"]
                             or pr.fails != ms.fails or bool((ms.oks | set(ms.fails)) - pr.oks - set(pr.fails))
                             or pd != md or _ci_ran_less(pr, ms))
                pairs.append({"id": mid, "profile": _ci_plain(shard), "inputs": _ci_plain(inputs),
                              "fork": _ci_plain(fork), "pr": pc, "main": mc})
            except (ca.Unknown, cb.Unknown, cp.Unknown, cl.Unknown):
                incomplete = True   # no mismatch can conceal an unread pair, regardless of its position
        if incomplete or not pairs:
            return unknown.copy()
        cb._pr_siblings(api, ctx, attempt.run, repo, ctx.red_runs[0].captured_run)
        if not cb._same_run(api.run(attempt.run["id"]), attempt.run) or not cb._same_run(api.run(main.run["id"]), main.run):
            return unknown.copy()
        api._left()
        evidence = {"version": 1, "capture_id": summary.capture_id, "head": summary.tested,
                    "observed_main": observed_main, "main_sha": main.run["head_sha"], "main_tip": tip,
                    "failed_at": summary.ci_failed_at, "slug": slug,
                    "identity": {k: summary.capture[k] for k in ("session", "queue", "job_id", "lease_n")},
                    "reds": [_ci_plain(cm.red_of(main))] if any(j["conclusion"] == "failure" for j in main.jobs.values()) else [],
                    "controls": dict(attempt.control_digests), "suites": pairs,
                    "verdict": "mismatch" if mismatch else "match",
                    "reason": "complete CI results differ" if mismatch else "every failed CI suite shares main's red"}
        return dict(evidence, id=build_red.digest(evidence))
    except (ca.Unknown, cb.Unknown, cp.Unknown, cl.Unknown, OSError, ValueError, TypeError, KeyError, RecursionError):
        return unknown.copy()


def bind_build(q, s, k, session):
    return build_red.bind(SimpleNamespace(**globals()), q, s, k, session)


def say(why):
    print("main red: %s" % why, file=sys.stderr)


# --- the store: one card per repo, host and command; each waiting branch's tip and cards ------------------------------
def root():
    return Path(common.LOG_DIR) / "main-red"


def read():
    try:
        data = json.loads((root() / "cards.json").read_text())
    except FileNotFoundError:
        return {"cards": {}, "waits": {}}
    if not isinstance(data, dict) or any(not isinstance(data.get(k), dict) for k in ("cards", "waits")):
        raise ValueError("main-red store is unreadable")
    for row in data["cards"].values():
        if not isinstance(row, dict) or any(not isinstance(row.get(k), str) for k in
                                            ("repo", "host", "suite", "brief")) or not isinstance(row.get("cleared"), bool):
            raise ValueError("main-red card is unreadable")
    for row in data["waits"].values():
        if not isinstance(row, dict) or any(not isinstance(row.get(k), str) for k in ("tip", "host")) or not isinstance(
                row.get("cards"), list) or any(not isinstance(k, str) for k in row["cards"]):
            raise ValueError("main-red wait is unreadable")
    return data


@contextlib.contextmanager
def locked():
    """The store under its lock, written back on a clean exit. Held only to read and write, never across a run: a
    main run takes hours, and every other landing's compare and health's refresh would wait on it."""
    root().mkdir(parents=True, exist_ok=True)
    with (root() / "cards.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = read()
        yield data
        tmp = root() / ("cards.%d.tmp" % os.getpid())
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
        tmp.replace(root() / "cards.json")


def card_key(primary, host, command):
    return hashlib.sha256(json.dumps([primary, host, command]).encode()).hexdigest()[:20]


def wait_key(repo, branch):
    """A repo by its real path: autofinish-run's primary, git's common dir and a caller's spelling (a Mac's /var for
    /private/var, a linked projects folder) all name one wait."""
    return os.path.realpath(str(repo)) + "\n" + branch


def waiting(repo, branch, tips):
    """None without a wait at one of TIPS on this host; else (cleared, card ids). A card the store lacks never clears."""
    data = read()
    row = data["waits"].get(wait_key(repo, branch))
    if not row or row.get("tip") not in tips or row.get("host") != common.host_name():
        return None
    ids = row["cards"]
    return bool(ids) and all(data["cards"].get(k, {}).get("cleared") for k in ids), ids


def past_age(ids, now=None):
    """Whether any open card of IDS has stood past CARD_MAX_AGE: then the wait is the owner's again."""
    cards, now = read()["cards"], now or time.time()
    return any(not cards.get(k, {}).get("cleared") and now - float(cards.get(k, {}).get("opened") or 0) > CARD_MAX_AGE
               for k in ids)


def refresh_age():
    """Seconds since this host's last refresh (its own stamp's value), or None for none that reads."""
    try:
        at = json.loads((root() / "refreshed.json").read_text())["at"]
        return max(0.0, time.time() - float(at))
    except (OSError, ValueError, KeyError, TypeError):
        return None


# --- a main run on this host ---------------------------------------------------------------------------------------------
class Stopped(Exception):
    pass


class GoneFromLine(Exception):
    """check refused the --only: main's check line no longer names the command, or CI runs it now."""


@contextlib.contextmanager
def signals_raise():
    """TERM, INT and HUP end the run through the finally blocks (a main checkout is never left registered); a signal
    ignored at entry (nohup's HUP) stays ignored, as check_compare's road keeps it."""
    def on_signal(n, _frame):
        raise Stopped("interrupted by signal %d" % n)
    old = {}
    for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        old[s] = signal.getsignal(s)
        if old[s] != signal.SIG_IGN:
            signal.signal(s, on_signal)
    try:
        yield
    finally:
        for s, h in old.items():
            signal.signal(s, h)


@contextlib.contextmanager
def signals_ignored():
    """Cleanup runs to its end: a second signal must not skip the KILL nor remove a checkout under a live suite."""
    old = {s: signal.getsignal(s) for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)}
    for s in old:
        signal.signal(s, signal.SIG_IGN)
    try:
        yield
    finally:
        for s, h in old.items():
            signal.signal(s, h)


def stop_group(p, grace=15):
    """TERM the run's group, wait for every member up to GRACE, then KILL what is left: a suite's child that ignores
    TERM outlives its leader, so the group is polled, never the leader alone (AGENTS.md's trap)."""
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(p.pid, signal.SIGTERM)
    end = time.time() + grace
    while time.time() < end:
        if p.poll() is None:
            time.sleep(0.2)
            continue
        try:
            os.killpg(p.pid, 0)
        except (ProcessLookupError, PermissionError):
            return
        time.sleep(0.2)
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(p.pid, signal.SIGKILL)
    with contextlib.suppress(subprocess.TimeoutExpired):
        p.wait(timeout=10)


def main_run(repo, base, commands, judge, env=None, login=None, mode=None, bound=None):
    """COMMANDS on a detached checkout of BASE here, through check --local --fresh --only (its refusals),
    bounded per command (or by BOUND seconds in all), under ENV (default: this process's), then JUDGE(run, checkout) on the run (a check_compare.Run)
    while its logs still exist. The run must be at BASE, clean, here, and under LOGIN and MODE (default: this process's).
    Returns what JUDGE returns, or None when no run stands; raises GoneFromLine when check refused the --only because
    main's line no longer names a command or CI runs it now. The checkout and the run's folder are gone when this returns."""
    cc.sweep(str(repo))   # an earlier compare killed outright leaves its checkout: removed once its pid has ended
    tmp, mwt = cc.main_checkout(str(repo), base)
    out = os.path.join(tmp, "run")
    os.makedirs(out)
    p, bound = None, bound or RUN_TIMEOUT * len(commands)
    try:
        with open(out + ".out", "w") as log:
            p = subprocess.Popen([str(BIN / "check"), mwt, "--local", "--fresh", "--out", out, "--only", *commands],
                                 stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True,
                                 env=env)
            try:
                p.wait(timeout=bound)
            except subprocess.TimeoutExpired:
                say("main's run passed its bound of %d s" % bound)
                return None
        try:
            run = cc.Run.read(out)
        except cc.Unreadable:
            try:
                said = Path(out + ".out").read_text(errors="replace")   # check's refusal is on its output, not a record
            except OSError:
                said = ""
            if GONE_FROM_LINE in said or ON_CI in said:
                raise GoneFromLine(said.strip().splitlines()[-1]) from None
            raise
        m = run.meta
        if run.no_verdict or m.get("head") != base or m.get("dirty") is not False or m.get("host") != cc.host_name() \
                or m.get("login") != (login or cc.login()) or m.get("mode") != (mode or cc.mode()):
            say("main's run does not stand: %s" % ("; ".join("%s: %s" % nv for nv in run.no_verdict)
                                                   or "another commit, host, login or mode"))
            return None
        return judge(run, mwt)
    except cc.Unreadable as e:
        say("main's run does not read: %s" % e)
        return None
    finally:
        with signals_ignored():
            if p is not None:
                stop_group(p)   # the leader ended, or the bound did: a suite's children never outlive the run
            cc.git(str(repo), "worktree", "remove", "--force", mwt, ok=(0, 1, 128))
            shutil.rmtree(tmp, ignore_errors=True)


def shared(branch, main, wt, mwt, behind=False):
    """Every red command of BRANCH (a check_compare.Run) fails the same way on MAIN's run: check_compare's rule 1.
    Returns {command: [failing case, …]}, or None where any one does not. BEHIND: the branch does not hold main's tip
    (its check ran before /finish's rebase), so a case main ran that the branch's run lacks may be one main added since
    the fork, and is no reason to stop; at main's tip a lacking case still is. Its cost is a wrong wait at most: the
    card's clear re-puts the landing through every gate, never lands it (the build review's round 1)."""
    out = {}
    for c in branch.red():
        rc, log = branch.verdicts[c]
        mv = main.verdicts.get(c)
        if not mv or mv[0] != rc:
            say("%s exits %s on main's run and %d on the branch's" % (c, mv[0] if mv else "nothing", rc))
            return None
        try:
            bf, bok, bp = cc.read_log(log, cc.normalizer([(wt, "<checkout>"), (branch.out, "<logs>")]))
            mf, mok, mp = cc.read_log(mv[1], cc.normalizer([(mwt, "<checkout>"), (main.out, "<logs>")]))
        except cc.Unreadable as e:
            say(str(e))
            return None
        only = sorted(k for k, n in bf.items() if n > mf.get(k, 0))
        missing = [] if behind else sorted((mok | set(mf)) - bok - set(bf))
        if bp or mp or not bf or only or missing:
            say("%s is not main's red here: %s" % (c, "; ".join(
                (["fails on the branch only: " + ", ".join(only[:3])] if only else [])
                + (["the branch's run lacks: " + ", ".join(missing[:3])] if missing else [])
                + (["a log does not read: " + "; ".join((bp + mp)[:2])] if bp or mp else [])) or "no failing case reads"))
            return None
        out[c] = sorted(bf)
    return out


# --- compare -------------------------------------------------------------------------------------------------------------
def stands(run, wt, head):
    """Why the branch's run does not speak for HEAD, here, whole, with every command at a verdict and nothing red on
    CI, or None."""
    m = run.meta
    if m.get("worktree") != os.path.realpath(wt) or m.get("head") != head or m.get("dirty") is not False:
        return "the run is not of this worktree's committed HEAD"
    if m.get("host") != cc.host_name() or m.get("login") != cc.login() or m.get("mode") != cc.mode():
        return "the run was made on another host, login or mode"
    if m.get("partial") or cc.whole_line(run):
        return "the run is of part of the check line"
    if run.ci_red:
        return "CI is red (%s): a runner's red is no evidence of this host's" % ", ".join(run.ci_red)
    if run.no_verdict or run.unrun:
        return "a command has no verdict (UNRUN, killed or unread)"
    if not run.red():
        return "no local command is red"
    return None


def lander_ready(repo):
    """None when the lander here would re-put this branch once its card clears, else why not: the lander's own
    `not armed: …` line (a spent main-red start, a store that does not read), never a fixed text (the landing review)."""
    tool = common.tool("autofinish-run")
    if not tool:
        return "no autofinish-run here"
    try:
        result = subprocess.run([str(tool), "lander", "armed", "--worktree", str(repo), "--road-left", "main-red"],
                                capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as e:
        return "the lander did not answer (%s)" % type(e).__name__
    if result.returncode == 0:
        return None
    lines = (result.stdout or result.stderr or "").strip().splitlines()
    return (lines[-1] if lines else "exit %d" % result.returncode).replace("not armed: ", "", 1)


def landing_session(wt):
    """Why this caller is no autofinish-run landing of the worktree, or None. The lander's main-red road re-puts a
    landing from the stop autofinish-run records for its own run, so a typed /finish in a panel, which records none,
    would wait on a card that nothing re-puts it from: it takes the ordinary stop (the build review's round 3). The
    worktree's autofinish.json must name a run under way whose session is this caller's."""
    try:
        gitdir = cc.git(str(wt), "rev-parse", "--absolute-git-dir")
        with open(os.path.join(gitdir, "claude", common.AUTOFINISH_RUN)) as f:
            st = json.load(f)
    except (OSError, ValueError, cc.Unreadable):
        return "no autofinish-run landing is under way here: a typed /finish's red is the owner's"
    if not isinstance(st, dict) or not st.get("session") or st.get("ended"):
        return "no autofinish-run landing is under way here: a typed /finish's red is the owner's"
    me, run = str(os.environ.get("CLAUDE_CODE_SESSION_ID") or ""), str(st["session"])
    if not me or not (me == run or min(len(me), len(run)) >= 8 and (me.startswith(run) or run.startswith(me))):
        return "this session is not the landing's run (%s): only that run's stop is re-put" % run[:8]
    return None


def brief_text(row):
    kind = "build" if row.get("build") else "landing"
    cases = "\n".join("- %s" % k for k in row["cases"][:40])
    more = "\n- … %d more" % (len(row["cases"]) - 40) if len(row["cases"]) > 40 else ""
    return ("# main is red on %s: %s\n\nTask: Fix the red this command shows on main on %s; a %s on that host "
            "waits on it, and health clears the card once the command passes on main there.\nRepo: %s\nBase: %s\n\n"
            "Failing on main and on the first %s that met it:\n%s%s\n" %
            (row["host"], row["suite"], row["host"], kind, row["repo"], row["base"], kind, cases, more))


def compare(wt, out):
    wt = Path(wt).resolve()
    age = refresh_age()
    if age is None or age > REFRESH_FRESH:
        say("no refresh within %d h on this host (health's full pass clears cards here): no card to wait on"
            % (REFRESH_FRESH // 3600))
        return 1
    why = lander_ready(wt)
    if why:
        say("no lander start retries a card's landing here: %s" % why)
        return 1
    why = landing_session(wt)
    if why:
        say(why)
        return 1
    head = cc.git(str(wt), "rev-parse", "HEAD")
    branch_name = cc.git(str(wt), "branch", "--show-current")
    primary = os.path.realpath(str(Path(cc.git(str(wt), "rev-parse", "--path-format=absolute", "--git-common-dir")).parent))
    run = cc.Run.read(str(out))
    why = "a detached HEAD" if not branch_name else stands(run, wt, head)
    if why:
        say(why)
        return 1
    base = cc.git(str(wt), "rev-parse", cc.base_ref(str(wt)) + "^{commit}")   # main now, not the branch's base
    try:
        behind = not cc.is_ancestor(str(wt), base, head)
        found = main_run(wt, base, run.red(), lambda main, mwt: shared(run, main, str(wt), mwt, behind))
    except GoneFromLine as e:
        say("a red command is no longer this host's to run on main: %s" % e)
        return 1
    if not found:
        return 1
    host = common.host_name()
    with locked() as data:
        # every card is judged before any is written: a stop for one command writes no card for another
        for command in found:
            old = data["cards"].get(card_key(primary, host, command))
            if not old or not old.get("cleared"):
                continue
            if old.get("cleared_base") not in (None, base) and cc.is_ancestor(str(wt), base, old["cleared_base"]):
                say("main was green at %s, after this main (%s): the ordinary stop, the owner's"
                    % (old["cleared_base"][:12], base[:12]))
                return 1
            if old.get("cleared_base") == base and old.get("cleared_ctx") == "health":
                # health's refresh runs launchd's check (BOOTSTRAP_UNATTENDED: no Drive reads), so a red only a session
                # sees reads green there; seen red again at that very main, it is no red a card can wait out
                say("%s passed health's refresh at this main and is red here again: a red health cannot see, the "
                    "ordinary stop, the owner's" % command)
                return 1
        ids, now = [], time.time()
        for command, cases in found.items():
            key = card_key(primary, host, command)
            old = data["cards"].get(key)
            ids.append(key)
            if old and not old.get("cleared"):
                old["touched"] = now   # a wait joined it: a refresh that read the card before now clears nothing
                continue   # the card stands: one card and one brief, however many landings wait on it
            row = {"repo": primary, "host": host, "suite": command, "base": base, "cases": cases,
                   "login": run.meta.get("login"), "mode": run.meta.get("mode"), "cleared": False, "opened": now,
                   "touched": now}
            brief = root() / (key + ".md")
            brief.write_text(brief_text(row))
            row["brief"] = str(brief)
            data["cards"][key] = row
        data["waits"][wait_key(primary, branch_name)] = {"tip": head, "host": host, "cards": ids}
    print(common.marked("lander", common.LANDER_PREFIX + "main is red on %s: %s — helm card%s %s; retries when clear" %
                        (host, ", ".join("`%s`" % c for c in found), "s" if len(ids) > 1 else "", ", ".join(ids))))
    return WAIT_RC


# --- refresh -------------------------------------------------------------------------------------------------------------
def card_env(row):
    """The environment a card's red was seen under, as check_compare's login() and mode() read it: its home, regatta
    config and Claude config dir, and CLAUDE_UNATTENDED for an unattended run. Health's BOOTSTRAP_UNATTENDED stays:
    under launchd a Drive read is EPERM, so without it the overlay's check could never pass there (bootstrap.sh's
    guard); a red only a session sees is compare's to catch (cleared_ctx "health")."""
    login, env = row.get("login") or {}, dict(os.environ)
    for var, key in (("HOME", "home"), ("REGATTA_CONFIG", "config"), ("CLAUDE_CONFIG_DIR", "claude")):
        if login.get(key):
            env[var] = login[key]
        elif var != "HOME":
            env.pop(var, None)
    if row.get("mode") == "unattended":
        env["CLAUDE_UNATTENDED"] = env.get("CLAUDE_UNATTENDED") or "1"
    else:
        env.pop("CLAUDE_UNATTENDED", None)
    return env


def refresh():
    """Each open card of this host's: its command on main here, under the card's own login and mode; a pass clears it,
    and so does a command main's line no longer names, one CI runs now, or a repo that is gone (with the reason). The store is read,
    each run made with no lock held, then the clears written under it; the stamp says a refresh ran."""
    host, read_at = common.host_name(), time.time()
    try:
        cards = {k: r for k, r in read()["cards"].items() if not r.get("cleared") and r["host"] == host}
    except (OSError, ValueError) as e:
        say("refresh: the store does not read (%s)" % type(e).__name__)
        return 1
    cleared = {}
    for key, row in cards.items():
        repo, command = row["repo"], row["suite"]
        if not os.path.isdir(repo):
            if not row.get("build"):
                cleared[key] = (None, "its repo %s is gone" % repo)
            continue
        try:
            base = cc.git(repo, "rev-parse", cc.base_ref(repo) + "^{commit}")
            verdict = main_run(repo, base, [command], lambda main, _mwt: main.verdicts.get(command),
                               env=card_env(row), login=row.get("login"), mode=row.get("mode"))
            if verdict and verdict[0] == 0 and row.get("build") and not cc.is_ancestor(repo, row["base"], base):
                continue
        except GoneFromLine as e:
            if not row.get("build"):
                cleared[key] = (None, "CI runs it now" if ON_CI in str(e) else "main's check line no longer names it")
            continue
        except (OSError, cc.Unreadable) as e:
            say("refresh: %s: %s" % (command, e))
            continue
        if verdict and verdict[0] == 0:
            cleared[key] = (base, "it passes on main")
    with locked() as data:
        for key, (base, why) in cleared.items():
            row = data["cards"].get(key)
            if not row or row.get("cleared"):
                continue
            if base is not None and float(row.get("touched") or 0) > read_at:
                continue   # a landing confirmed the red while this run went on: its main may be newer than ours
            row.update(cleared=True, cleared_at=time.time(), cleared_base=base, cleared_why=why,
                       cleared_ctx="health" if os.environ.get("BOOTSTRAP_UNATTENDED") else "session")
            print("main red cleared: %s on %s (%s)" % (row["suite"], host, why))
    tmp = root() / ("refreshed.%d.tmp" % os.getpid())
    tmp.write_text(json.dumps({"at": time.time(), "host": host}) + "\n")
    tmp.replace(root() / "refreshed.json")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("verb", choices=("compare", "refresh"))
    ap.add_argument("--worktree", type=Path)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    try:
        with signals_raise():
            if a.verb == "refresh":
                return refresh()
            if not a.worktree or not a.out:
                ap.error("compare needs --worktree and --out")
            return compare(a.worktree, a.out)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError, cc.Unreadable, Stopped) as e:
        say("could not prove main's red (%s: %s); the check failure stands" % (type(e).__name__, e))
        return 1


if __name__ == "__main__":
    sys.exit(main())
