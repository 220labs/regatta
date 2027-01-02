"""Lost-runner judgement and once-per-run rerun for check_ci.

A preempted Spot VM makes GitHub fail its running jobs with the annotation
"The self-hosted runner ... lost communication with the server" (logs 404, no step failed).
check_ci treats a run whose every non-green job was lost so as no verdict on the tree:
reruns its failed jobs once (`gh run rerun <id> --failed`) and keeps waiting in the same
window; a second loss on the same run, or a refused rerun, is reported as no verdict
(never looped, never read as a red); any real failure beside it keeps the red it is.
"""
import re
from typing import Any

import ghpoll

RUN_RE = re.compile(r"/actions/runs/(\d+)(?:/job/(\d+))?")
TIMED_OUT_RE = re.compile(r"exceeded the maximum execution time", re.I)
# GitHub's annotation when a self-hosted runner vanishes mid-job (with or without `: <runner-name>`).
LOST_RUNNER_RE = re.compile(
    r"The self-hosted runner(?::[^\n]{1,120})? lost communication with the server",
    re.I,
)
GREEN = ("success", "skipped", "neutral")
FAILED_STEP = ("failure", "timed_out")
RED = object()   # rerun_lost's and handle_void's word for a job of the same run that really failed: the red stands


def is_lost_runner(ci: Any, job: object, unavail_cls: Any, transient: Any) -> bool:
    """True when JOB completed `failure` with no failed step and GitHub's own lost-runner annotation."""
    if (not isinstance(job, dict) or job.get("status") != "completed"
            or job.get("conclusion") != "failure" or not job.get("id")):
        return False
    if any(isinstance(s, dict) and s.get("conclusion") in FAILED_STEP for s in job.get("steps") or ()):
        return False
    try:
        notes = ci.job_annotations(job["id"])
    except unavail_cls as e:
        if transient(e):
            raise
        return False
    except (ValueError, TypeError):
        return False
    if not isinstance(notes, list):
        return False
    if any(isinstance(a, dict) and TIMED_OUT_RE.search(str(a.get("message") or "")) for a in notes):
        return False
    return any(isinstance(a, dict) and LOST_RUNNER_RE.search(str(a.get("message") or "")) for a in notes)


def really_failed(ci: Any, job: dict, unavail_cls: Any, transient: Any) -> bool:
    """True when a completed JOB ran and ended red: no lost runner, no void cancel, no job GitHub never started."""
    concl = job.get("conclusion")
    if concl == "cancelled":
        return not ci.void_cancel(job)
    if concl == "failure":
        return bool(job.get("steps") or job.get("runner_name") or job.get("runner_id")) \
            and not is_lost_runner(ci, job, unavail_cls, transient)
    return concl == "timed_out"


def lost_runner_whole(ci: Any, reds: list, head: "str | None", unavail_cls: Any, transient: Any) -> str:
    """The reds named, "<context> (run <id>)", when every required red failed only because its runner vanished
    (possibly beside a void cancel on the same run), and no earlier attempt or run on head had a real failure;
    else "". A timeout or deadline mid-read never clears a `fail` row (existing_red stands)."""
    named, staged = [], {}
    try:
        for row in reds:
            m = RUN_RE.search(str(row.get("link") or ""))
            if not m or row.get("bucket") != "fail":
                return ""
            if m[2]:
                jobs = [ci._api("repos/%s/actions/jobs/%s" % (ci.slug, m[2]))]
            else:
                if ci._api("repos/%s/actions/runs/%s" % (ci.slug, m[1])).get("status") != "completed":
                    return ""
                jobs = [j for j in ci._pages("repos/%s/actions/runs/%s/jobs?per_page=100" % (ci.slug, m[1]), "jobs")
                        if isinstance(j, dict) and j.get("conclusion") not in GREEN]
            if not jobs or any(not isinstance(j, dict) or j.get("status") != "completed"
                               or j.get("conclusion") not in ("failure", "cancelled") for j in jobs):
                return ""
            if any(isinstance(s, dict) and s.get("conclusion") in FAILED_STEP
                   for j in jobs for s in j.get("steps") or ()):
                return ""
            has_lost = False
            for j in jobs:
                if j.get("conclusion") == "failure":
                    if not is_lost_runner(ci, j, unavail_cls, transient):
                        return ""
                    has_lost = True
                elif not ci.void_cancel(j):
                    return ""
            if not has_lost:
                return ""
            if any(ci.earlier_ran(j, cancels_too=False, lost_too=False) for j in jobs) \
                    or ci.history_ran(row, head, cancels_too=False, lost_too=False):
                return ""
            staged[ci._red_key(head, row)] = jobs
            named.append("%s (run %s)" % (row.get("name"), m[1]))
    except unavail_cls as e:
        if transient(e):
            ci.existing_red = True
            raise
        return ""
    except (ValueError, TypeError, AttributeError):
        return ""
    ci.lost_jobs.update(staged)
    return "; ".join(dict.fromkeys(named))


def _label(row: dict) -> str:
    m = RUN_RE.search(str(row.get("link") or ""))
    return "%s (run %s)" % (row.get("name"), m[1])


def void_reds(ci: Any, reds: list, head: str, unavail_cls: Any, transient: Any) -> str:
    """Judge uncached reds: raise Unavailable on unstarted hosted CI, cache void cancels and lost-runner reds
    (reusing prior verdicts on this head), or return "" when any real red stands."""
    red_keys = {ci._red_key(head, r) for r in reds}
    ci.void_cancels = {k: v for k, v in ci.void_cancels.items() if k[0] == head and k in red_keys}
    ci.cancel_jobs = {k: v for k, v in ci.cancel_jobs.items() if k in ci.void_cancels}
    ci.void_lost = {k: v for k, v in ci.void_lost.items() if k[0] == head and k in red_keys}
    ci.lost_jobs = {k: v for k, v in ci.lost_jobs.items() if k in ci.void_lost}
    fresh = [r for r in reds if ci._red_key(head, r) not in ci.void_cancels and ci._red_key(head, r) not in ci.void_lost]
    if fresh:
        why = ci.red_why(fresh, head)
        if why:
            ci.existing_red = False
            raise unavail_cls("hosted CI did not start: " + why)
        if ci.cancelled_whole(fresh, head):
            for r in fresh:
                ci.void_cancels[ci._red_key(head, r)] = _label(r)
        elif lost_runner_whole(ci, fresh, head, unavail_cls, transient):
            for r in fresh:
                ci.void_lost[ci._red_key(head, r)] = _label(r)
        else:
            unstarted, cancels, losts = [], [], []
            for r in fresh if len(fresh) > 1 else ():
                why = ci.red_why([r], head)
                if why:
                    unstarted.append(why)
                elif ci.cancelled_whole([r], head):
                    cancels.append(r)
                elif lost_runner_whole(ci, [r], head, unavail_cls, transient):
                    losts.append(r)
                else:
                    return ""
            if not (unstarted or (cancels and losts)):
                return ""
            if unstarted:
                ci.existing_red = False
                beside = ("a run cancelled whole and a lost runner" if (cancels and losts)
                          else "a lost runner" if losts else "a run cancelled whole")
                raise unavail_cls("hosted CI did not start: %s (beside %s)" % ("; ".join(unstarted), beside))
            for r in cancels:
                ci.void_cancels[ci._red_key(head, r)] = _label(r)
            for r in losts:
                ci.void_lost[ci._red_key(head, r)] = _label(r)
    return "; ".join(dict.fromkeys(
        (ci.void_cancels.get(k) or ci.void_lost[k]) for k in (ci._red_key(head, r) for r in reds)))


def _red_peer(ci: Any, jobs: list, verified: set, unavail_cls: Any, transient: Any, unrun_cancel: Any, green: tuple) -> bool:
    """True when a completed job of JOBS, none of VERIFIED's (id, attempt) lost ones, really failed."""
    return any(j.get("status") == "completed" and j.get("conclusion") not in green
               and (j.get("id"), int(j.get("run_attempt") or 1)) not in verified and not unrun_cancel(j)
               and really_failed(ci, j, unavail_cls, transient) for j in jobs)


def _verified(ci: Any, reds: list, head: str) -> set:
    return {(j["id"], int(j.get("run_attempt") or 1)) for row in reds
            for j in ci.lost_jobs.get(ci._red_key(head, row)) or ()
            if j.get("conclusion") == "failure" and j.get("id") is not None}


def red_beside(ci: Any, reds: list, head: str, unavail_cls: Any, deadline_cls: Any, transient: Any,
               unrun_cancel: Any, green: tuple) -> bool:
    """True when a completed run a lost row links by one job holds a job that really failed. Asked at every poll and
    before any stored answer about a rerun, since a peer may end after that answer, in any of the runs. A run link's jobs
    were all judged with its row. An attempt judged whole is not read again; an answer that did not read says nothing."""
    judged = ci.__dict__.setdefault("lost_peers_judged", set())
    verified = _verified(ci, reds, head)
    for run_id in dict.fromkeys(m[1] for m in (RUN_RE.search(str(r.get("link") or "")) for r in reds) if m and m[2]):
        try:
            run = ci._api("repos/%s/actions/runs/%s" % (ci.slug, run_id))
            key = (head, run_id, int(run.get("run_attempt") or 1))
            if run.get("status") != "completed" or run.get("head_sha") != head or key in judged:
                continue
            jobs = ci._pages("repos/%s/actions/runs/%s/jobs?per_page=100" % (ci.slug, run_id), "jobs")
            if _red_peer(ci, jobs, verified, unavail_cls, transient, unrun_cancel, green):
                return True
            if jobs and all(j.get("status") == "completed" for j in jobs):
                judged.add(key)
        except unavail_cls as e:
            if isinstance(e, deadline_cls):
                raise
        except (ValueError, TypeError, AttributeError):
            pass
    return False


def rerun_lost(ci: Any, reds: list, head: str, unavail_cls: Any, transient: Any,
               unrun_cancel: Any, green: tuple) -> object:
    """Rerun lost-runner runs once (`--failed`) and keep waiting (True; a run or a jobs list still going too).
    False says no verdict for good (second loss, wrong head, past the first attempt, a peer cancelled mid-run), None
    that an answer did not read, RED that another job of a completed run really failed, required or not: a job link
    names one job, so its peers are judged here. Validates every non-green job in each workflow."""
    runs, verified, pending = {}, _verified(ci, reds, head), []
    try:
        for row in reds:
            jobs = ci.lost_jobs.get(ci._red_key(head, row), [])
            if not jobs or any(j.get("conclusion") == "cancelled" and not unrun_cancel(j) for j in jobs):
                return False
            m = RUN_RE.search(str(row.get("link") or ""))
            runs.setdefault(m[1], []).extend(jobs)
        for run_id, jobs in runs.items():
            if (head, run_id) in ci.lost_rerun_err:
                return False
            run = ci._api("repos/%s/actions/runs/%s" % (ci.slug, run_id))
            if run.get("head_sha") != head:
                return False   # gather may link a waited-on older head's run: rerunning it tests that head
            attempt = int(run.get("run_attempt") or 1)
            job_attempt = max(int(j.get("run_attempt") or 1) for j in jobs)
            previous = ci.lost_reruns.get((head, run_id))
            stale = previous is not None and job_attempt <= previous
            candidates, listed = [], False
            if run.get("status") == "completed" and not stale:
                all_jobs = ci._pages("repos/%s/actions/runs/%s/jobs?per_page=100" % (ci.slug, run_id), "jobs")
                if not all_jobs or any(not isinstance(j, dict) for j in all_jobs):
                    return None
                candidates = [j for j in all_jobs if j.get("status") == "completed" and j.get("conclusion") not in green]
                listed = all(j.get("status") == "completed" for j in all_jobs)
                if _red_peer(ci, candidates, verified, unavail_cls, transient, unrun_cancel, green):
                    return RED
            if previous is not None:
                if run.get("status") == "completed" and attempt > previous and job_attempt > previous:
                    return False   # second loss on the same run: report, never loop
            else:
                first = ghpoll.first_check_attempt(ci, run_id, jobs, attempt)
                if attempt != first or job_attempt != first:
                    return False   # already rerun past the first attempt (or first `check` attempt)
                if listed:   # else the run, or its jobs list, which can lag it, is not done: the next poll asks again
                    if not candidates:
                        return False
                    has_lost = False
                    for j in candidates:
                        if int(j.get("run_attempt") or 1) != attempt:
                            return False
                        if unrun_cancel(j):
                            continue
                        if (j.get("id"), attempt) in verified or is_lost_runner(ci, j, unavail_cls, transient):
                            has_lost = True
                            continue
                        return False
                    if not has_lost:
                        return False
                    pending.append((run_id, attempt))
            if stale:
                for row in reds:
                    rm = RUN_RE.search(str(row.get("link") or ""))
                    if rm and rm[1] == run_id:
                        ci.void_lost.pop(ci._red_key(head, row), None)
    except (ValueError, TypeError, AttributeError):
        return None
    for run_id, attempt in pending:
        ci.lost_reruns[head, run_id] = attempt
        try:
            ci.gh("run", "rerun", run_id, "--failed")
        except unavail_cls as e:
            ci.lost_reruns.pop((head, run_id), None)
            ci.lost_asked[head, run_id] = attempt   # GitHub may have taken it all the same (rerun_run, rerun_job)
            ci.lost_rerun_err[head, run_id] = str(e)
            raise
        print("check: CI run %s lost its runner; rerunning failed jobs once" % run_id, flush=True)
    return True


def _run_id(row: dict) -> "str | None":
    m = RUN_RE.search(str(row.get("link") or ""))
    return m[1] if m else None


def _run_ids(reds: list) -> list:
    return [rid for rid in map(_run_id, reds) if rid]


def _lost_label(ci: Any, reds: list, head: str) -> str:
    return "; ".join(dict.fromkeys(ci.void_lost[ci._red_key(head, r)] for r in reds))


def _cancel_label(ci: Any, reds: list, head: str, fallback: str) -> str:
    return "; ".join(dict.fromkeys(ci.void_cancels[ci._red_key(head, r)] for r in reds
                                   if ci._red_key(head, r) in ci.void_cancels)) or fallback


def _covered_by_lost_rerun(ci: Any, head: str, row: dict) -> bool:
    """True when ROW is a cached cancel on a run rerun_lost already reran at or above its job attempt."""
    rid = _run_id(row)
    prev = ci.lost_reruns.get((head, rid)) if rid else None
    if prev is None:
        return False
    jobs = ci.cancel_jobs.get(ci._red_key(head, row)) or ()
    try:
        return bool(jobs) and max(int(j.get("run_attempt") or 1) for j in jobs) <= prev
    except (TypeError, ValueError):
        return False


def _unrerun_lost(ci: Any, head: "str | None") -> list:
    """List of (key, run_id) for cached lost-runner reds on HEAD whose latest attempt has not been rerun."""
    if not head:
        return []
    out = []
    for key in list(ci.void_lost):
        if key[0] != head:
            continue
        m = RUN_RE.search(str(key[3] or ""))
        if not m:
            continue
        run_id = m[1]
        prev = ci.lost_reruns.get((head, run_id))
        if prev is None:
            out.append((key, run_id))
            continue
        jobs = ci.lost_jobs.get(key) or ()
        try:
            if jobs and max(int(j.get("run_attempt") or 1) for j in jobs) > prev:
                out.append((key, run_id))
                continue
        except (TypeError, ValueError):
            out.append((key, run_id))
            continue
        if isinstance(key[4], int) and key[4] > prev:
            out.append((key, run_id))
    return out


def has_unrerun_lost(ci: Any, head: "str | None") -> bool:
    """True when HEAD still holds a cached lost-runner red whose latest attempt has not been rerun (no verdict owed)."""
    return bool(_unrerun_lost(ci, head))


def unrerun_why(ci: Any, head: "str | None") -> str:
    """No-verdict reason starting with `CI runner lost:` for HEAD's unrerun lost-runner reds."""
    items = _unrerun_lost(ci, head)
    if not items:
        return ""
    label = "; ".join(dict.fromkeys(ci.void_lost[k] for k, _ in items if k in ci.void_lost))
    if not label:
        return ""
    saved_err = next((ci.lost_rerun_err[head, rid] for _, rid in items
                      if ci.lost_rerun_err.get((head, rid))), "")
    if saved_err:
        return "CI runner lost: %s; rerun unavailable (%s)" % (label, saved_err)
    return "CI runner lost: %s; rerun it" % label


def handle_void(ci: Any, number: object, head: str, groups: list, reds: list, void_label: str,
                unavail_cls: Any, deadline_cls: Any, transient: Any, unrun_cancel: Any,
                green: tuple, terminal: set) -> object:
    """Act on void reds inside wait_checks: rerun eligible lost-runner runs (even while another context is pending)
    and unrun-cancel runs (once all required contexts are terminal). Returns an exit code if the head moved, RED when a job of
    a lost runner's run really failed (the caller keeps the red), else None."""
    lost_reds = [r for r in reds if ci._red_key(head, r) in ci.void_lost]
    cancel_reds = [r for r in reds if ci._red_key(head, r) not in ci.void_lost]
    all_terminal = all(g and all(r.get("bucket") in terminal for r in g) for g in groups)
    checked_head = False

    if lost_reds:
        if red_beside(ci, lost_reds, head, unavail_cls, deadline_cls, transient, unrun_cancel, green):
            return RED
        lost_ids = _run_ids(lost_reds)
        saved_err = next((ci.lost_rerun_err[head, rid] for rid in lost_ids
                          if ci.lost_rerun_err.get((head, rid))), "")
        need_try = not saved_err and any((head, rid) not in ci.lost_reruns
                                         and (head, rid) not in ci.lost_rerun_err for rid in lost_ids)
        if all_terminal or need_try:
            ci.existing_red = False
            if not ci.patient(ci.same_head, number, head):
                return ci.moved_head()
            checked_head = True
            if saved_err:
                if all_terminal:
                    raise unavail_cls("CI runner lost: %s; rerun unavailable (%s)" % (
                        _lost_label(ci, lost_reds, head), saved_err))
            else:
                accepted = any((head, rid) in ci.lost_reruns for rid in lost_ids)
                try:
                    retrying = rerun_lost(ci, lost_reds, head, unavail_cls, transient, unrun_cancel, green)
                except unavail_cls as e:
                    if accepted and transient(e):
                        raise
                    if not all_terminal:
                        if isinstance(e, deadline_cls):
                            raise
                    else:
                        raise unavail_cls("CI runner lost: %s; rerun unavailable (%s)" % (
                            _lost_label(ci, lost_reds, head), e)) from None
                else:
                    if retrying is RED:
                        return RED
                    if not retrying:
                        if all_terminal:
                            raise unavail_cls("CI runner lost: %s; rerun it" % _lost_label(ci, lost_reds, head))
                        for rid in lost_ids if retrying is False else ():
                            ci.lost_rerun_err.setdefault((head, rid), "")

    # A run rerun_lost just reran can also carry a required unrun-cancel job; rerun_cancelled would reject its
    # lost-runner peer, while a later attempt's cancel (> prev) still reaches rerun_cancelled and stops without looping.
    kept_cancels = []
    for r in cancel_reds:
        if _covered_by_lost_rerun(ci, head, r):
            ci.void_cancels.pop(ci._red_key(head, r), None)
        else:
            kept_cancels.append(r)
    cancel_reds = kept_cancels

    if cancel_reds and all_terminal:
        ci.existing_red = False
        if not checked_head and not ci.patient(ci.same_head, number, head):
            return ci.moved_head()
        accepted = any((head, rid) in ci.cancel_reruns for rid in _run_ids(cancel_reds))
        label = _cancel_label(ci, cancel_reds, head, void_label)
        try:
            retrying = ci.rerun_cancelled(cancel_reds, head)
        except unavail_cls as e:
            if accepted and transient(e):
                raise   # a rerun accepted on an earlier poll is running: no reason to stop waiting
            raise unavail_cls("CI run cancelled whole: %s; rerun unavailable (%s)" % (label, e)) from None
        if not retrying:
            raise unavail_cls("CI run cancelled whole: %s; rerun it" % label)
    return None
