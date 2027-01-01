"""REST polling shapes for check_ci; no credentials or persistent cache."""
import json
import random
import re
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlencode


def headers(text):
    """Response headers, also from gh's captured GH_DEBUG=api stderr."""
    return {m[1].lower(): m[2].strip() for m in re.finditer(
        r"(?im)^(?:[<>] )?([a-z][a-z0-9-]*):[ \t]*([^\r\n]*)", text)}


def rate_pause(text, now):
    try:
        status, _, _ = response(text)
    except ValueError:
        status = None
    if status == 304:
        return None   # conditional responses remain valid when the primary budget is exhausted
    h = headers(text)
    if not (re.search(r"rate limit|abuse detection|too many requests", text, re.I)
            or h.get("x-ratelimit-remaining") == "0"
            or re.search(r"HTTP/[\d.]+ 429\b", text)):
        return None
    try:
        retry = max(0.0, float(h.get("retry-after", "0")))
        if h.get("x-ratelimit-remaining") == "0" or "secondary" not in text.lower():
            reset = h.get("x-ratelimit-reset")
            if reset is not None:
                return max(retry, float(reset) - now, 0.0)
        return max(retry, 60.0)
    except ValueError:
        return 60.0


def responses(text):
    """Every included reply in order; preceding redirects have no terminal body."""
    text = text.replace("\r\n", "\n")
    while True:
        match = re.match(r"HTTP/[\d.]+ (\d{3})[^\n]*\n", text)
        if not match:
            raise ValueError("missing HTTP response")
        head, sep, body = text.partition("\n\n")
        if not sep:
            raise ValueError("missing HTTP headers")
        more = body.startswith("HTTP/")
        yield int(match[1]), headers(head), "" if more else body
        if more:
            text = body
            continue
        return


def response(text):
    """gh api --include's last response (redirects may precede it)."""
    last = None
    for last in responses(text):
        pass
    return last


def record_reply(args, text, core):
    """Observe only the REST road that already includes headers, before a refusal can raise."""
    if args[:2] != ("gh", "api") or len(args) < 3 or "--include" not in args:
        return
    try:
        common = core()
        record = getattr(common, "gh_call_record", None)
        classify = getattr(common, "gh_call_limited", None)
        if record is not None:  # an older installed core leaves observation off
            for status, h, body in responses(text):
                if classify is not None and classify(status, body):
                    record(status, args[2], h, limited=True)
                else:
                    record(status, args[2], h)
    except Exception:  # noqa: BLE001  # cq: broad-except optional reply counts never change the CI verdict
        pass


def call_words(args: tuple) -> str:
    """The call a reason names: its program and first plain words (`gh pr create`, `gh api`, `git push`), never
    an argument past them, so no URL, ref, sha, repository or token reaches ci-unavailable (ci-fallback-why,
    2026-11-27: a bare "command refused" read the same for an outage and a bug). gh's verbs are two deep, git's one."""
    prog = Path(str(args[0])).name if args else "?"
    words = [prog]
    for a in args[1:3 if prog == "gh" else 2]:
        if not re.fullmatch(r"[a-z][a-z-]*", str(a)):
            break
        words.append(str(a))
    return " ".join(words)


def is_read(args):
    if args[:2] == ("gh", "api"):
        # Bare API calls here are GETs. Any explicit method must say GET; fields default to POST.
        methods = [args[i + 1] for i, a in enumerate(args[:-1]) if a in ("--method", "-X")]
        return all(m == "GET" for m in methods) and (bool(methods) or not any(
            a in ("-f", "-F", "--field", "--raw-field", "--input") or
            a.startswith(("--field=", "--raw-field=", "--input=", "-f", "-F")) for a in args[3:]))
    return args[:3] in (("gh", "pr", "list"), ("gh", "pr", "view"),
                       ("gh", "run", "view"), ("gh", "run", "list"))


class Polls:
    def __init__(self, read):
        self.read = read
        self.cache = {}
        self.statuses = {}   # complete commit-status snapshots by SHA, only reused by a pending wait
        self.started_jobs = set()   # (repo, Actions job id) observed running, only for queue probes
        self.allowances = {}   # low-budget pauses by reset time; a header-less reply cannot erase one

    def allowance(self, h):
        try:
            limit, remaining, reset = (int(h[k]) for k in (
                "x-ratelimit-limit", "x-ratelimit-remaining", "x-ratelimit-reset"))
        except (KeyError, ValueError):
            return
        if limit > 0 and 0 <= remaining * 10 < limit:
            step = min(300.0, 60.0 * limit / (10 * max(1, remaining)))
            self.allowances[reset] = max(step, self.allowances.get(reset, 0.0))

    def pause(self, now, since=0.0):
        """Seconds to leave between two reads, the first one `since` seconds ago: none past the reset it waits for."""
        self.allowances = {reset: step for reset, step in self.allowances.items() if reset > now}
        return max((min(step, reset - now + since) for reset, step in self.allowances.items()), default=0.0)

    def get(self, path, timeout=None):
        previous = self.cache.get(path)
        extra = ["--header", "If-None-Match: " + previous[0]] if previous else []
        p = self.read("gh", "api", path, "--method", "GET", "--include", *extra,
                      timeout=timeout, raw=True)
        status, h, body = response(p.stdout)
        if status in (200, 304):
            self.allowance(h)
        if status == 304:
            if not previous:
                raise ValueError("304 without cached response")
            return previous[1], previous[2]
        if status != 200:
            raise ValueError("unsuccessful HTTP response")
        data = json.loads(body)
        # Each page keeps its Link with its body: a 304 commonly omits Link.
        link = h.get("link", "")
        if h.get("etag"):
            self.cache[path] = (h["etag"], data, link)
        else:
            self.cache.pop(path, None)
        return data, link

    def pages(self, path, field=None, timeout=None):
        rows = []
        for page in range(1, 11):
            data, link = self.get(path + ("&" if "?" in path else "?") +
                                  "per_page=100&page=%d" % page, timeout)
            batch = data[field] if field else data
            if not isinstance(batch, list) or not all(isinstance(r, dict) for r in batch):
                raise ValueError("unreadable page")
            rows.extend(batch)
            if not re.search(r'rel="next"', link):
                return rows
        raise ValueError("pagination bound exceeded")


def bucket(state):
    return {"success": "pass", "failure": "fail", "error": "fail", "timed_out": "fail",
            "action_required": "fail", "cancelled": "cancel",
            "neutral": "skipping", "skipped": "skipping", "stale": "pending"}.get(state, "pending")


def checks(polls, slug, sha, timeout=None, *, required=None, status_interval=0.0, now=None):
    root = "repos/%s/commits/%s/" % (slug, sha)
    runs = polls.pages(root + "check-runs?filter=latest", "check_runs", timeout)
    cached = polls.statuses.get(root)
    rows = check_rows(runs, cached[1] if cached else [])
    names = required(rows) if required is not None else []
    groups = [[r for r in rows if r["name"] == name] for name in names]
    left, ended = progress(groups, rows)
    # Slow polls read both endpoints: a status can turn red while check runs still run.
    # Near completion only check runs need the faster cadence; terminal candidates refresh statuses too.
    backlog = not ended or left > 3
    terminal = (any(r["bucket"] in {"fail", "cancel", "skipping"} for g in groups for r in g)
                or all(g and all(r["bucket"] != "pending" for r in g) for g in groups))
    if cached is None or now is None or now() - cached[0] >= status_interval or terminal or backlog:
        statuses = polls.pages(root + "status", "statuses", timeout)
        rows = check_rows(runs, statuses)   # validate before publishing a whole snapshot
        if now is not None:
            polls.statuses[root] = (now(), statuses)
    return rows


def cadence(knob):
    """A CI wait's timers in seconds, from check_ci's environment reader `knob`: check runs with a backlog, near
    completion and in the window's last stretch, commit statuses near completion, the random offset, the PR."""
    far, near = (knob("CHECK_CI_POLL", (seconds,))[0] for seconds in (120.0, 30.0))
    status = knob("CHECK_CI_STATUS_PROBE", (90.0,))[0]   # plus at most one near-end poll before the read
    return far, near, min(15.0, near), status, knob("CHECK_CI_JITTER", (10.0,))[0], min(300.0, 5 * far)


def tail_start(began, deadline):
    """When the window's last stretch begins: no read time seen so far says when the last job ends, so check runs are
    read fast there whatever is left. A tenth of the window, three minutes at most: a short wait is started again and
    joins the same CI run, and a fixed three minutes made it ask more than the sixty-second loop did."""
    return deadline - min(180.0, (deadline - began) / 10)


def next_check(last, interval, pause, fast, tail_at):
    """When check runs are due: interval on, sooner in the window's last stretch, later on a low allowance."""
    return max(last + pause, min(last + interval, max(last + fast, tail_at)))


def wait_interval(names, rows, far, near, jitter):
    """Wait about two minutes with a backlog, thirty seconds with at most three jobs left."""
    groups = [[r for r in rows if r.get("name") == name] for name in names]
    left, ended = progress(groups, rows)
    interval = near if ended and left <= 3 else far
    # Subtract a little delay: spreading waiters must not extend the two-minute detection bound.
    return interval - random.uniform(0, min(jitter, interval / 6))


def progress(groups, rows):
    left = sum(not g for g in groups) + sum(r.get("bucket") == "pending" for r in rows)
    ended = any(r.get("bucket") in {"pass", "fail", "cancel", "skipping"} for g in groups for r in g)
    return left, ended


def check_rows(runs, statuses):
    rows = []
    for r in runs:
        if not isinstance(r.get("name"), str) or not r["name"] or r.get("status") not in (
                "queued", "in_progress", "completed", "waiting", "requested", "pending"):
            raise ValueError("unreadable check run")
        rows.append(dict(name=r["name"], bucket=bucket(r.get("conclusion")) if r["status"] == "completed"
                         else "pending", link=r.get("details_url") or r.get("html_url") or ""))
    # The combined status endpoint returns the newest status for each context.
    for s in statuses:
        if not isinstance(s.get("context"), str) or not s["context"] or s.get("state") not in (
                "success", "failure", "error", "pending"):
            raise ValueError("unreadable commit status")
        rows.append(dict(name=s["context"], bucket=bucket(s["state"]), link=s.get("target_url") or ""))
    return rows


WHOLE_TRIES = 3   # the writes one ask sends for a head whose rerun GitHub refuses
RUN_JOB_RE = re.compile(r"/actions/runs/(\d+)(?:/job/(\d+))?")


class WholeDeadEnd(Exception):
    """start_whole proved no whole Mac check will start on this head."""


def _links_run(row: dict, run_id: object) -> bool:
    m = RUN_JOB_RE.search(str(row.get("link") or ""))
    return bool(m and m[1] == str(run_id))


def first_check_attempt(ci: Any, run_id: str, jobs: list, attempt: int) -> int:
    """First attempt of RUN_ID that ran a job named `check` (not `check (round)`): a landing check started by
    start_whole is attempt 2+, so an unrun-cancel rerun counts from that attempt."""
    if attempt <= 1 or not any(isinstance(j, dict) and j.get("name") == "check" for j in jobs):
        return 1
    all_jobs = ci._pages("repos/%s/actions/runs/%s/jobs?filter=all&per_page=100" % (ci.slug, run_id), "jobs")
    seen = [j.get("run_attempt") for j in all_jobs if isinstance(j, dict) and j.get("name") == "check"]
    if not seen or any(not isinstance(a, int) or isinstance(a, bool) or a < 1 for a in seen):
        return 1
    return min(seen)


def rerun_cancelled(ci: Any, reds: list, head: str, unrun_cancel: Any, green: tuple) -> bool:
    """Rerun only unrun cancels, once per run (counting from the first `check` attempt for check.yml), then wait for
    a new attempt's verdict. False says no verdict. Validate every job the workflow-wide write can restart, including
    nonrequired jobs. Cached rows stay pending until the jobs or run attempt advance; invalidating them makes the
    next poll read the new jobs. The write is never retried after a timeout, since GitHub may already have accepted it."""
    runs = {}
    for row in reds:
        jobs = ci.cancel_jobs.get(ci._red_key(head, row), [])
        if not jobs or not all(unrun_cancel(j) for j in jobs):
            return False
        m = RUN_JOB_RE.search(str(row.get("link") or ""))
        runs.setdefault(m[1], []).extend(jobs)
    pending = []
    try:
        for run_id, jobs in runs.items():
            run = ci._api("repos/%s/actions/runs/%s" % (ci.slug, run_id))
            if run.get("head_sha") != head:
                return False   # gather may link a waited-on older head's run: rerunning it tests that head
            attempt = int(run.get("run_attempt") or 1)
            job_attempt = max(int(j.get("run_attempt") or 1) for j in jobs)
            previous = ci.cancel_reruns.get((head, run_id))
            if previous is not None:
                if run.get("status") == "completed" and attempt > previous and job_attempt > previous:
                    return False   # the rerun was cancelled before starting too
            else:
                first = first_check_attempt(ci, run_id, jobs, attempt)
                if attempt != first or job_attempt != first:
                    return False   # already rerun past the first `check` attempt
                if run.get("status") == "completed":
                    all_jobs = ci._pages("repos/%s/actions/runs/%s/jobs?per_page=100" % (ci.slug, run_id), "jobs")
                    if not all_jobs or any(not isinstance(j, dict) or j.get("status") != "completed" for j in all_jobs):
                        return False
                    candidates = [j for j in all_jobs if j.get("conclusion") not in green]
                    if not candidates or not all(unrun_cancel(j) and int(j.get("run_attempt") or 1) == attempt
                                                 for j in candidates):
                        return False
                    pending.append((run_id, attempt))
            if previous is not None or run.get("status") != "completed":
                stale = previous is not None and job_attempt <= previous
                for row in reds:
                    rm = RUN_JOB_RE.search(str(row.get("link") or ""))
                    if rm[1] == run_id and (rm[2] or stale):
                        ci.void_cancels.pop(ci._red_key(head, row), None)
    except (ValueError, TypeError, AttributeError):
        return False
    for run_id, attempt in pending:
        ci.cancel_reruns[head, run_id] = attempt
        ci.gh("run", "rerun", run_id, "--failed")
        print("check: CI run %s cancelled before any step ended; rerunning failed jobs once" % run_id, flush=True)
    return True


def sync_whole_unstarted(ci: Any, head: str, names: list, rows: list) -> None:
    """Track whether a full ask still has no started `check` on HEAD (so --ci-pending never says it is owed)."""
    if ci.round or "check" not in names:
        return
    if any(r.get("name") == "check" for r in rows) or head in ci.whole_started:
        ci.set_whole_unstarted(False)
    elif any(r.get("name") == "check (round)" for r in rows):
        ci.set_whole_unstarted(True)


def start_whole(ci: Any, number: object, head: str, names: list, rows: list, ripe: bool) -> None:
    """whole_run()'s run started again, once RIPE: a run some other event was starting shows by then.
    A known dead end (WholeDeadEnd, or the WHOLE_TRIES-th refused write) is raised to end the wait.
    Transient read or earlier write errors are logged and tried again at the next poll."""
    if ci.round or not ripe:
        return
    try:
        run = whole_run(ci, number, head, names, rows)
    except WholeDeadEnd as e:
        ci.whole_starts[head] = WHOLE_TRIES
        print("check: the whole Mac share was not started again: %s" % str(e), flush=True)
        raise
    except Exception as e:  # noqa: BLE001  # cq: broad-except the wait's own reads judge the head; this only asks for more
        print("check: the whole Mac share was not started again: %s" % (str(e) or type(e).__name__), flush=True)
        return
    if not run:
        return
    # A write GitHub did not answer is asked again: one it took all the same shows its run going at the next poll.
    tries = ci.whole_starts.get(head, 0) + 1
    ci.whole_starts[head] = tries
    try:
        ci.gh("run", "rerun", run)
    except Exception as e:  # noqa: BLE001  # cq: broad-except earlier refused writes retry; the last ends the wait
        why = str(e) or type(e).__name__
        print("check: the whole Mac share was not started again: %s" % why, flush=True)
        if tries >= WHOLE_TRIES:
            raise WholeDeadEnd("the whole Mac share was not started again (%d tries): %s"
                               % (WHOLE_TRIES, why)) from None
        return
    ci.whole_starts[head] = WHOLE_TRIES
    ci.whole_started.add(head)
    ci.set_whole_unstarted(False)
    print("check: %s ran only the lighter Mac share: run %s started again, whole" % (head[:12], run), flush=True)


def _check_base_fresh(ci: Any, pull: dict, head: str, run: dict) -> None:
    """Require HEAD to contain the current base: commit dates cannot prove when a branch advanced."""
    base_ref = (pull.get("base") or {}).get("ref") or "main"
    branch = ci._api("repos/%s/branches/%s" % (ci.slug, quote(base_ref, safe="")))
    commit = branch.get("commit") if isinstance(branch, dict) else None
    base_sha = commit.get("sha") if isinstance(commit, dict) else None
    if not isinstance(base_sha, str) or not re.fullmatch(r"[0-9a-f]{40,64}", base_sha):
        raise ValueError("cannot read the current %s tip" % base_ref)
    if ci.git("merge-base", "--is-ancestor", base_sha, head, ok=(0, 1, 128), raw=True).returncode != 0:
        raise WholeDeadEnd("cannot prove run %s on %s includes current %s: rebase onto %s and push a new tip"
                           % (run["id"], head[:12], base_ref, base_ref))


def whole_run(ci: Any, number: object, head: str, names: list, rows: list) -> "str | None":
    """A full ask's second start (mac-rounds-lighter). HEAD ran only the Mac's lighter share, `check (round)` (or a
    round cancelled before naming it), so the required `check` is owed, and check.yml starts on no label's event.
    Takes the newest check.yml run on HEAD; with `check (round)` rows present, goes on only when a finished one links
    it; without them, reruns a cancelled/failed run or raises WholeDeadEnd where only a new tip or rebase can answer."""
    light_rows = [r for r in rows if r["name"] == "check (round)"]
    if ("check" not in names or ci.whole_starts.get(head, 0) >= WHOLE_TRIES
            or any(r["name"] == "check" for r in rows)
            or any(r["bucket"] == "pending" for r in light_rows)):
        return None
    if not light_rows and (getattr(ci, "dirty_since", None) is not None or getattr(ci, "dirty_unsure", False)):
        return None
    runs = ci._pages("repos/%s/actions/workflows/check.yml/runs?event=pull_request&head_sha=%s&per_page=100"
                     % (ci.slug, head), "workflow_runs")
    if any(r.get("status") != "completed" for r in runs):
        return None
    pull = ci._api("repos/%s/pulls/%s" % (ci.slug, number))
    if pull["head"]["sha"] != head or any(x["name"] == "ci-round" for x in pull["labels"]) or pull.get("draft"):
        return None
    if not runs:
        if (head == getattr(ci, "unlabelled_head", None)
                and str(pull.get("mergeable_state") or "").upper() not in ("", "UNKNOWN", "DIRTY")):
            raise WholeDeadEnd("no check.yml run exists on %s to rerun: push a new tip" % head[:12])
        return None
    newest = max(runs, key=lambda r: r["id"])
    if light_rows:
        if not any(r["bucket"] != "pending" and _links_run(r, newest["id"]) for r in light_rows):
            raise WholeDeadEnd("a later check.yml run on %s hides its `check` from the merge: push a new tip"
                               % head[:12])
    else:
        concl = str(newest.get("conclusion") or "").lower()
        if (concl not in ("cancelled", "failure", "timed_out", "startup_failure")
                or any(r["name"] in ("check (draft)", "check (label)") and _links_run(r, newest["id"]) for r in rows)):
            raise WholeDeadEnd("check.yml run %s on %s ended %s with no `check` job: push a new tip"
                               % (newest["id"], head[:12], concl or "unknown"))
    _check_base_fresh(ci, pull, head, newest)
    return str(newest["id"])


def pull_fields(p, slug):
    """Keep check_ci's internal PR shape and its same-repository fence."""
    head, base = p["head"], p["base"]
    return dict(number=p["number"], isDraft=p.get("draft", False), headRefOid=head["sha"],
                body=p.get("body") or "", baseRefName=base["ref"], labels=p.get("labels") or [],
                isCrossRepository=(head.get("repo") or {}).get("full_name", "").lower() != slug.lower())


def pulls(polls, slug, branch, state):
    query = urlencode(dict(head=slug.split("/")[0] + ":" + branch, state="open" if state == "open" else "closed",
                           base="main"))
    rows = polls.pages("repos/%s/pulls?%s" % (slug, query))
    return [pull_fields(p, slug) for p in rows if state != "merged" or p.get("merged_at")]
