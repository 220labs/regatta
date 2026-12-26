"""Stuck-ships S8: the lander's escalation episode and its owner label roads.

Called under stalls_tick's road lock and notification fence. The lander remains the
only writer of its counts/state. GitHub's issue events identify the actor; the token's
viewer, and an issue's current labels alone, never authorize a road.
"""
import contextlib
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
from urllib.parse import quote, urlencode

import helmlib
import lander_tick as lander
import stalls

LABELS = ("drop", "architect")
ALL = frozenset({"*"})   # reconcile's "the whole store is unread": every stuck key waits


def unread(keys, ek):
    """Whether this stuck key waits this pass: the whole store unread, or this key's repo alone."""
    return keys is ALL or ek in keys


def status_is(st, why, code):
    """ASK_GH_API's road reports a failed call as status 0 and says the HTTP status in its why
    (the core's common.py reads a 404 the same way); the default road returns the status."""
    return st == code or bool(re.search(r"HTTP %d|%s" % (code, {404: "Not Found", 422: "already_exists"}[code]), why or ""))
CANCEL_RECEIPT = "dispatch: cancellation confirmed"


def entries():
    """Local stuck entries, or None when the store/registry cannot vouch for them."""
    if helmlib.guard_unread():
        return None
    data = lander.store()
    if data is None:
        return None
    repos = [(str(p), lander.store_key(p, "")) for p in stalls.repos()]
    out = {}
    for key, e in data.items():
        matches = [(p, prefix) for p, prefix in repos if prefix and key.startswith(prefix)]
        if not matches:
            continue
        repo, prefix = max(matches, key=lambda x: len(x[1]))
        branch = key[len(prefix):]
        if not branch.startswith("claude/"):
            continue
        if not isinstance(e, dict) or lander._entry_problem(e):
            return None   # malformed narrowing state is no evidence of a reset
        ek = json.dumps(["stall", "lander", lander.key_of(stalls.repo_name(repo), branch)], sort_keys=True)
        out[ek] = {"repo_path": repo, "branch": branch, "entry": e, "episode": episode_of(e)}
    return out


def episode_of(e):
    """The episode's stable time: `stuck_at`, or for a key stuck before S8 stamped it, the episode's first stop (a spend
    wrote it, and a stuck key spends nothing until a reset clears it); 0 when neither reads (round-2 build review)."""
    for v in (e.get("stuck_at"), e.get("first_stop")):
        if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0:
            return v
        if isinstance(v, str) and v:
            try:
                return datetime.datetime.fromisoformat(v.replace("Z", "+00:00")).timestamp()
            except (ValueError, OverflowError, OSError):
                continue
    return 0


def context(row):
    """Recover a local checkout from an escalation key, never from issue text."""
    key = row.get("key")
    if not isinstance(key, list) or len(key) != 3 or key[0] != "lander":
        return None
    matches = [str(p) for p in stalls.repos() if stalls.repo_name(str(p)) == key[1]]
    if len(matches) != 1:
        return None
    return {"repo_path": matches[0], "branch": key[2]}


def _branch_tip(repo, branch, want=""):
    """The branch's tip here. With no local branch, origin's cached ref counts only where it is WANT, the commit the
    stop named: a reused branch name can leave an older incarnation's there (the S4 landing review)."""
    tip = (stalls._git(repo, "rev-parse", "--verify", "refs/heads/" + branch) or "").strip()
    if tip or not want:
        return tip
    there = (stalls._git(repo, "rev-parse", "--verify", "refs/remotes/origin/" + branch) or "").strip()
    return there if there == want else ""


def offer(w, e, prev):
    """Keep the guarded body limited to class and host; the instructions are generic."""
    findings = "\n".join(w["body"])
    w = dict(w, stuck=True, episode=e["episode"], repo_path=e["repo_path"], branch=e["branch"], findings=findings)
    w["source_tip"] = (prev["source_tip"] if prev.get("episode") == e["episode"] and "source_tip" in prev else
                       _branch_tip(e["repo_path"], e["branch"]))
    # the label road's cutoff where the episode has no time: fixed once a row holds it, never the row's moving `t`
    w["label_since"] = (prev["label_since"] if prev.get("episode") == e["episode"] and prev.get("label_since") else
                        time.time())
    w["body"] = list(w["body"]) + ["", "This ship is stuck past the lander's caps.",
        "The configured owner may label this issue `drop` to stop its runs and hold its PR,",
        "or `architect` to reset the caps and dispatch a design revision from the findings."]
    return w


def same_evidence(w, prev):
    """A reset retires its old evidence, never a later run or another failure on the key."""
    if not w:
        return True
    # A stuck row is one episode on the lander's key: its rule, class and source are whichever stop first raised it
    # (reconcile's own, a promoted row's, chain_stuck's, a pr stuck row's), and a later pass words the same stop
    # otherwise. Its identity is the commit both runs name, where both carry one (a PR row's `pr:<head>` and the landing
    # stop's tip alike), and a stop no later than the action (round-1 and round-2 build reviews: a drop's own stop came
    # back under another rule or source and opened a second issue).
    now, was = commit_of(w.get("run")), commit_of(prev.get("run"))
    if now and was and now != was:
        return False   # a later commit is new work, whatever its time
    acted = prev.get("label_action") in ("drop", "architect")   # after a plain reset, a day with no run is a new failure
    if (w.get("src") == "prs" or w.get("src") == "orphans" and acted) \
            and now and now == (was or str(prev.get("source_tip") or "")):
        return True   # such a row's since is the pass time: its head is its identity, retired until the head moves
    return float(w.get("stop_at") or w.get("since") or 0) <= float(prev.get("action_at") or prev.get("t") or 0)


def commit_of(run):
    """The commit a stall's run names: a landing stop's tip, a pr stuck row's head (`pr:<head>`), or `orphan:<tip>`."""
    run = str(run or "")
    for pref in ("pr:", lander.ORPHAN_RUN):
        if run.startswith(pref):
            run = run[len(pref):]
            break
    return run.split(":")[0]


def reconcile(want, last, t):
    """Persisted stuck state keeps its issue wanted even after the stop falls out of the census.
    A checked reset is an answer, independent of a stale stop or unread PR census.
    Returns (wanted, reset keys, unread keys): ALL when the store is unread, else the keys
    whose repo no longer resolves here, which wait alone while every other key goes on."""
    snapshot = entries()
    if snapshot is None:
        return want, set(), ALL
    out, reset, unknown = dict(want), set(), set()
    for ek, prev in last.items():
        if not prev.get("stuck"):
            continue
        if prev.get("state") == "closed":
            if same_evidence(out.get(ek), prev):
                out.pop(ek, None)   # only the retired evidence, never a later failure on this branch
            continue
        e = snapshot.get(ek)
        if e is None and context(prev) is None:
            if prev.get("state") in ("open", "class-changed", "stuck"):
                unknown.add(ek)
            continue   # the repo is no longer readable here: no proof of a reset
        if not e or e["entry"].get("state") != "stuck":
            own_reset = (e and prev.get("reset_id")
                         and e["entry"].get("reset_id") == prev["reset_id"])
            stale = same_evidence(out.get(ek), prev)
            # The architect's own reset, its action unfinished: keep the episode whatever the current
            # evidence says (a PR row's since is the pass time, never stale), so take() retries it.
            # own_reset alone proves this action's reset ran (a plain reset writes no id), receipt journalled or not.
            if own_reset and prev.get("label_action") == "architect" and not prev.get("action_done"):
                out[ek] = dict(prev, body=[], since=prev.get("since") or prev["t"], after=0, ready=True)
            else:
                reset.add(ek)
                if stale:
                    out.pop(ek, None)
    for ek, e in snapshot.items():
        if e["entry"].get("state") != "stuck":
            continue
        prev = last.get(ek) or {}
        if prev.get("action_done") and prev.get("episode") == e["episode"]:
            if same_evidence(out.get(ek), prev):
                out.pop(ek, None)
                reset.add(ek)
            continue
        w = out.get(ek)
        if not w:
            guarded = helmlib.guarded(e["repo_path"])
            title = "stuck ship on %s%s" % (helmlib.host(), " in a guarded repo" if guarded else ": " + e["branch"])
            w = {"kind": "stall", "key_kind": "lander", "key": lander.key_of(stalls.repo_name(e["repo_path"]), e["branch"]),
                 "src": "launches", "class": "S5", "rule": "the lander's key is stuck", "title": title,
                 "body": ["- class: S5", "- host: %s" % helmlib.host()], "guarded": guarded,
                 "since": e["episode"] or prev.get("since") or first_seen(ek) or prev.get("t") or t, "after": 0, "ready": True,
                 "ladder": "stall", "floor": 0, "frozen": 0}
        out[ek] = offer(w, e, prev)
    return out, reset, unknown


def first_seen(ek):
    """The ladder's first sight of a key (its rung record's `first`, kept across passes), for an entry whose episode has
    no time: the pass time each pass would never come due under a rung's delay (round-2 build review)."""
    import stalls_tick
    v = (stalls_tick.read_rungs().get(ek) or {}).get("first")   # an unread record reads as {}
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def owner():
    value = helmlib._common().config_line("helm/mention").strip()
    value = value[1:] if value.startswith("@") else value
    return value if re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})", value) else None


def event(api, repo, row):
    """Newest currently applied owner label, with all pages read or no action at all."""
    who = owner()
    if not who:
        return None, "no owner login in helm/mention: no label road"
    active = {}
    for page in range(1, 21):
        if budget() < 35:
            return None, "no time left for label events"
        st, rows, why = api.gh_api("GET", "/repos/%s/issues/%s/events?per_page=100&page=%d" % (repo, row["issue"], page))
        if why or not isinstance(rows, list):
            return None, "the issue's label events did not read"
        for ev in rows:
            label = (ev.get("label") or {}).get("name")
            if label not in LABELS or ev.get("event") not in ("labeled", "unlabeled"):
                continue
            active.pop(label, None)
            try:
                at = datetime.datetime.fromisoformat(str(ev.get("created_at") or "").replace("Z", "+00:00")).timestamp()
            except (ValueError, OverflowError, OSError):
                return None, "the label event's time did not read"
            if ev["event"] == "labeled" and at >= int(row.get("episode") or row.get("label_since") or row["t"]) and \
                    str((ev.get("actor") or {}).get("login") or "").casefold() == who.casefold():
                active[label] = ev
        if len(rows) < 100:
            return max(active.values(), key=lambda x: int(x.get("id") or 0), default=None), None
    return None, "too many label events: no label road"


def budget():
    try:
        deadline = float(os.environ.get("STALLS_DEADLINE") or 0)
    except ValueError:
        return 0
    return max(0, deadline - time.time() - 5) if deadline else float("inf")   # no deadline: each call keeps its own cap


NOT_RUN = "not run: "   # command()'s answer when the tool never started: nothing it does can have happened


def command(argv, cwd=None, input_text=None, env=None, complete=False, timeout=90):
    left = budget()
    if left <= 0:
        return False, NOT_RUN + "the tick's deadline"
    try:
        r = subprocess.run(argv, cwd=cwd, input=input_text, stdin=subprocess.DEVNULL if input_text is None else None,
                           env=env or lander.tool_env(), text=True, capture_output=True, timeout=min(timeout, left))
    except OSError as e:
        return False, NOT_RUN + type(e).__name__
    except subprocess.TimeoutExpired as e:
        return False, type(e).__name__
    if complete and r.returncode == 0:
        return True, r.stdout.strip()   # a receipt or a compared tip is stdout's alone: a warning goes to stderr
    text = "\n".join(s.strip() for s in (r.stdout, r.stderr) if s.strip())
    return r.returncode == 0, text if complete else text[-300:]


def reset(ctx, reset_id=None, reset_from=None):
    args = ["--reset-id", reset_id, "--if-reset-id", reset_from] if reset_id else []
    return command([lander.afr_exe(), "lander", "reset", "--repo", ctx["repo_path"], "--branch", ctx["branch"]] + args,
                   complete=True)


def publish_revision(ctx, branch):
    """Create the revision on origin without replacing work; read back its exact tip before dispatch."""
    repo, ref = ctx["repo_path"], "refs/heads/" + branch
    tip = (stalls._git(repo, "rev-parse", "--verify", ref) or "").strip()
    if not tip:
        return False, "the revision branch is not here"
    argv = ["git", "-C", repo]
    ok, remote = command(argv + ["ls-remote", "--exit-code", "origin", ref], complete=True)
    expected = tip + "\t" + ref
    if ok and remote == expected:
        return True, None
    # An empty lease allows creation only. A concurrent or divergent remote is never overwritten.
    command(argv + ["push", "--porcelain", "--force-with-lease=" + ref + ":", "origin", ref + ":" + ref])
    ok, remote = command(argv + ["ls-remote", "--exit-code", "origin", ref], complete=True)
    return (True, None) if ok and remote == expected else (False, "the revision's exact tip is not confirmed on origin")


def pr_row(api, ctx):
    """Read open/merged PRs with a strict head match. No PR and an unread PR are distinct."""
    afr = lander.afr_mod()
    tree = type("Repo", (), {"path": ctx["repo_path"], "primary": ctx["repo_path"]})()
    slug = afr.slug(tree)
    if not slug:
        return None, None, "origin is not on GitHub"
    query = urlencode({"state": "all", "per_page": 100, "head": slug.split("/")[0] + ":" + ctx["branch"]})
    st, rows, why = api.gh_api("GET", "/repos/%s/pulls?%s" % (slug, query))
    if why or not isinstance(rows, list) or len(rows) == 100:
        return slug, None, "the PR list did not read completely"
    rows = [p for p in rows if (p.get("head") or {}).get("ref") == ctx["branch"]]
    opened = [p for p in rows if p.get("state") == "open"]
    return slug, (opened or sorted(rows, key=lambda p: p.get("number") or 0, reverse=True) or [None])[0], None


def dropped(api, ctx):
    """Owner hold first, ownership notes removed, then stop all local branch runs and lift our hold.
    A partial failure leaves the stuck episode open for retry; nothing resets its caps."""
    slug, pr, why = pr_row(api, ctx)
    if why:
        return False, why
    if pr and pr.get("state") == "open":
        st, _, why = api.gh_api("POST", "/repos/%s/issues/%s/labels" % (slug, pr["number"]), {"labels": ["hold"]})
        if why:
            return False, "the owner's hold could not be set"
        body = pr.get("body") or ""
        for note in helmlib._common().HOLD_NOTES:
            body = body.replace(note, "")
        st, _, why = api.gh_api("PATCH", "/repos/%s/pulls/%s" % (slug, pr["number"]), {"body": body})
        if why:
            return False, "the tool-owned hold notes could not be cleared"
    rc_path = helmlib.peer("dispatch-rc")
    if not rc_path:
        return False, "dispatch-rc is not installed: branch runs not ended"
    import stalls_tick
    rc = stalls_tick._load("stuck_dispatch_rc", rc_path)
    # dispatch-rc says what it ends on stdout, which carries the tick's JSON: send it to stderr.
    # Ending a run can wait tens of seconds: each one needs the tick's time, else the next pass.
    with contextlib.redirect_stdout(sys.stderr):
        for path, run in rc.live(reap=False):
            if run.get("branch") == ctx["branch"] and rc.same_repo(run.get("repo"), ctx["repo_path"]):
                if budget() < 60:
                    return False, "no time left to end a branch run: the next pass goes on"
                if rc.end_run(path, run, "ended by the owner's stuck-ship drop") != 0:
                    return False, "a branch run could not be ended"
    dispatch = os.environ.get("STALLS_DISPATCH") or str(helmlib.peer("dispatch") or "dispatch")
    env = dict(lander.tool_env(), DISPATCH_CANCEL_CONFIRM="1", REGATTA_QUEUE_ACTOR="tick")
    ok, why = command([dispatch, ctx["branch"], "--repo", ctx["repo_path"], "--cancel"], env=env, complete=True)
    if not ok or CANCEL_RECEIPT not in why.splitlines():
        return False, "dispatch cancellation not confirmed: " + why[-300:]
    if pr and pr.get("state") == "open":
        st, _, why = api.gh_api("DELETE", "/repos/%s/issues/%s/labels/%s" % (slug, pr["number"], quote("lander-hold")))
        if why and not status_is(st, why, 404):
            return False, "lander-hold could not be lifted"
    return command([lander.afr_exe(), "lander", "lift", "--repo", ctx["repo_path"], "--branch", ctx["branch"]])


def revision(ctx, row):
    """Seed a deterministic architect branch by plumbing; never edit a stopped run's worktree/index."""
    repo, source = ctx["repo_path"], ctx["branch"]
    tag = hashlib.sha256((source + str(row["issue"])).encode()).hexdigest()[:12]
    day = datetime.datetime.fromtimestamp(row.get("episode") or row["t"]).date().isoformat()
    core = helmlib._common()
    try:
        word, ident = (core.host_word(repo, helmlib.host()), core.commit_identity(repo)) if hasattr(core, "host_word") \
            else (helmlib.host(), {})   # a core from before the rule
    except core.HostWordError as e:
        return None, str(e)
    branch = "claude/%s/%s-stuck-revision-%s" % (word, day, tag)
    topic = "stuck-revision-" + tag
    rel = "docs/handoff/%s-%s.md" % (day, topic)
    old = stalls._git(repo, "rev-parse", "--verify", "refs/heads/" + branch)
    if old:
        saved = stalls._git(repo, "show", branch + ":" + rel) or ""
        return (branch, None) if "Stuck-Revision: " + tag in saved else (None, "the revision branch already exists with another brief")
    tip = _branch_tip(repo, source, commit_of(row.get("run")) or str(row.get("source_tip") or ""))
    if not tip:
        return None, "the stopped branch is not here"
    findings = row.get("findings") or row.get("rule") or "The lander's caps were spent; inspect the stopped finish's findings."
    # A finish's committed fix-round section is the record of what its review left.
    # Keep it in the local revision brief, including for a guarded repo; never in the issue.
    names = (stalls._git(repo, "ls-tree", "-r", "--name-only", tip, "--", "docs/handoff") or "").splitlines()
    pattern = re.compile(r"^docs/handoff/\d{4}-\d\d-\d\d-%s\.md$" % re.escape(lander.afr_mod().round_topic(source)))
    for name in sorted(n for n in names if pattern.match(n)):
        text = stalls._git(repo, "show", tip + ":" + name) or ""
        m = re.search(r"^## Fix round", text, re.M)
        if m:
            # quoted: a copied heading, Ship: or step line would read as the revision brief's own (dispatch's fix-round
            # hand-over, its --cancel, keel's steps; round-2 build review)
            quoted = "\n".join("> " + ln if ln else ">" for ln in text[m.start():].rstrip("\n").split("\n"))
            findings += "\n\nSource findings in `%s`:\n%s" % (name, quoted)
    brief = ("# Revise the stuck ship\nTask: revise the design behind `%s`, from its stopped finish and findings.\n"
             "Tier: architect\nkind: design\nStuck-Revision: %s\n\nFindings:\n%s\n\n"
             "Read the source branch's Course doc and review records. Resolve the cause of repeated stops, "
             "record decisions that need the owner, and write a build brief for the revision. "
             "Do not arm hosts or change live state. The source branch's caps have been reset.\n" % (source, tag, findings))
    # A separate index and a CAS create keep another session's index/ref intact.
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(lander.tool_env(), GIT_INDEX_FILE=str(Path(tmp) / "index"), **ident)
        def git(*args, text=None):   # cq: git-wrapper atomic revision seeding needs a private index and stdin
            r = subprocess.run(["git", "-C", repo] + list(args), input=text, stdin=subprocess.DEVNULL if text is None else None,
                               capture_output=True, text=True, env=env, timeout=30)
            if r.returncode:
                raise RuntimeError(r.stderr.strip()[-200:])
            return r.stdout.strip()
        try:
            git("read-tree", tip)
            blob = git("hash-object", "-w", "--stdin", text=brief)
            git("update-index", "--add", "--cacheinfo", "100644,%s,%s" % (blob, rel))
            tree = git("write-tree")
            commit = git("commit-tree", tree, "-p", tip, text="helm: seed stuck ship design revision\n")
            git("update-ref", "refs/heads/" + branch, commit, "0" * len(tip))
        except (OSError, RuntimeError, subprocess.TimeoutExpired) as e:
            return None, "revision brief not committed: %s" % e
    return branch, None


def take(api, row, save, late, paused=False):
    """Advance one owner's action, journalling before a dispatch that may put before its reply.
    Returns (updated row, done, note). Caller closes through the ordinary escalation road."""
    if paused or late():
        return row, False, "label roads wait while braked or out of time"
    ctx = context(row)
    if not ctx:
        return row, False, "no unique local repo for this stuck key"
    if row.get("action_done"):
        return row, True, None
    if not row.get("label_action"):
        repo, why = api.logbook()
        if not repo:
            return row, False, why
        if not row.get("labels_offered"):
            for label in LABELS:
                if late():
                    return row, False, "no time left to offer labels"
                st, _, why = api.gh_api("POST", "/repos/%s/labels" % repo,
                                      {"name": label, "color": "b60205" if label == "drop" else "5319e7"})
                if why and not status_is(st, why, 422):
                    return row, False, "could not offer label " + label
            row = dict(row, labels_offered=True)
            save(row)
        ev, why = event(api, repo, row)
        if not ev:
            return row, False, why
        row = dict(row, label_action=ev["label"]["name"], label_event=ev["id"], action_at=time.time())
        save(row)
    if row["label_action"] == "drop":
        ok, why = dropped(api, ctx)
    else:
        if not row.get("revision"):
            branch, why = revision(ctx, row)
            if not branch:
                return row, False, why
            # the commit it was seeded from, where no local branch gave one: revision_holds reads it
            row = dict(row, revision=branch, source_tip=row.get("source_tip") or commit_of(row.get("run")))
            save(row)
        if not row.get("caps_reset"):
            if not row.get("reset_id"):
                snapshot = entries()
                if snapshot is None or row["ekey"] not in snapshot:
                    return row, False, "the reset's previous identity did not read"
                row = dict(row, reset_id=uuid.uuid4().hex,
                           reset_from=snapshot[row["ekey"]]["entry"].get("reset_id") or "none")
                save(row)   # the planned identity survives a reset whose receipt is never journalled
            ok, why = reset(ctx, row["reset_id"], row["reset_from"])
            if not ok:
                return row, False, "lander reset: " + why
            try:
                reset_id = json.loads(why).get("reset_id")
            except (ValueError, AttributeError):
                return row, False, "lander reset: its reset receipt did not read"
            if reset_id != row["reset_id"]:
                return row, False, "lander reset: its receipt does not match the planned reset"
            row = dict(row, caps_reset=True)
            save(row)
        if row.get("revision_sent"):
            # The previous tick may have died after the put. Never dispatch a duplicate.
            return row, False, "revision dispatch not confirmed; inspect dispatch's queue"
        ok, why = publish_revision(ctx, row["revision"])
        if not ok:
            return row, False, why
        import stalls_tick
        if budget() < stalls_tick.TOOL_TIMEOUT:
            return row, False, "no time left to dispatch the revision: the next pass goes on"
        row = dict(row, revision_sent=True)
        save(row)
        dispatch = os.environ.get("STALLS_DISPATCH") or str(helmlib.peer("dispatch") or "dispatch")
        ok, why = command([dispatch, row["revision"], "--repo", ctx["repo_path"]], env=dict(lander.tool_env(), REGATTA_QUEUE_ACTOR="tick"),
                          timeout=stalls_tick.TOOL_TIMEOUT)
        if not ok and why.startswith(NOT_RUN):
            row = dict(row, revision_sent=False)   # dispatch never started: nothing was put, so the next pass may
            save(row)
            return row, False, "revision dispatch did not start (%s): the next pass goes on" % why[len(NOT_RUN):]
        if not ok:
            return row, False, "revision dispatch not confirmed: " + why
    if ok:
        row = dict(row, action_done=True)
        save(row)
    return row, ok, why


def merged(api, row):
    ctx = context(row)
    if not ctx:
        return False
    _, pr, why = pr_row(api, ctx)
    if why or not pr or not pr.get("merged_at"):
        return False
    repo, head = ctx["repo_path"], str((pr.get("head") or {}).get("sha") or "")
    tip = (stalls._git(repo, "rev-parse", "--verify", "refs/heads/" + ctx["branch"]) or "").strip()
    # A merged PR for an older incarnation never resets new work on that branch: the local tip is the merged head, an
    # ancestor of it (pushed on from another Mac), or gone with the episode's own tip in the head's history (the branch
    # deleted after the merge; round-2 build review). A reused branch name's tip is no ancestor of the old head.
    if not head:
        return False
    if tip != head:
        src = tip or str(row.get("source_tip") or "")
        if not src or not ancestor(repo, src, head):
            return False
    return reset(ctx)[0]


def ancestor(repo, a, b):
    try:
        return subprocess.run(["git", "-C", repo, "merge-base", "--is-ancestor", a, b], stdin=subprocess.DEVNULL,
                              capture_output=True, timeout=30).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def cards():
    """Store-derived board state, including when no yard can send an issue."""
    data = entries()
    if data is None:
        return []
    out = {ek: dict(e, repo=stalls.repo_name(e["repo_path"]), guarded=helmlib.guarded(e["repo_path"]))
           for ek, e in data.items() if e["entry"].get("state") == "stuck"}
    import stalls_tick
    last = {r["ekey"]: r for r in stalls_tick.read_escalations()}
    for ek, card in out.items():
        row = last.get(ek) or {}
        if row.get("label_action") == "drop" and row.get("action_done") and row.get("episode") == card["episode"]:
            card["why"] = ("dropped: the PR waits on the owner's hold; a `lander reset`, or the branch's removal "
                           "here and on origin, clears it")
    for ek, row in last.items():
        if row.get("state") != "closed" and row.get("label_action") and not row.get("action_done") and row.get("action_error"):
            ctx = context(row)
            if ctx:
                out[ek] = dict(ctx, repo=stalls.repo_name(ctx["repo_path"]), guarded=helmlib.guarded(ctx["repo_path"]),
                               why=row["action_error"])
    return list(out.values())


def revision_holds(s, pr=False):
    """An architect action handed this old stop to a design revision, not another retry.
    New work or a later stop is judged normally; reading the journal grants no start."""
    import stalls_tick
    key = lander.key_of(s.get("repo"), s.get("branch"))
    rows = [r for r in stalls_tick.read_escalations() if r.get("key") == key]
    # The newest architect row of the key, not its newest row: a later issue on the same key
    # (a red check, an unrouted row) carries no label and must not end the revision's hold.
    row = next((r for r in reversed(rows) if r.get("stuck") and r.get("label_action") == "architect"), {})
    holds = bool(row.get("label_action") == "architect" and (row.get("state") != "closed" or row.get("action_done"))
                 and row.get("source_tip") == s.get("tip")
                 and (pr or float(s.get("since") or 0) <= float(row.get("action_at") or row.get("t") or 0)))
    if holds and row.get("reset_id"):
        # A later explicit reset releases even a completed revision's old-stop hold.
        # An unread store proves no reset, so it preserves the existing suppression.
        snapshot = entries()
        if snapshot is not None and context(row) is not None:
            current = (snapshot.get(row["ekey"]) or {}).get("entry") or {}
            if current.get("reset_id") != row["reset_id"]:
                return False
    return holds
