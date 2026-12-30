"""The lander's done road's stalls (lander-done-builds): a completed build with no finish record, which autofinished
never sees. stalls.py's judge calls `judge(globals(), …)`: apart for wharf's 3000-line gate, it reads stalls' names
(repos, worktrees, _run_record, _load_bin, _stall, INFO_NOTE) from that dict at call time, so a case's patch of one
there reaches it."""


def judge(g, host, live_branches, now, asked, queued, live_ids=frozenset()):
    """Share the lander's exact-tip loop, consent, activity and let-go readers; its start rejudges them with a fresh
    queue read under its start lock. A running/claimed build anywhere, a live session of it on either host (`live_ids`),
    an unread queue or a relayed ask holds it; a wait that says what did not read is no informational note. A build
    whose PR or branch says it landed or was let go raises nothing, as the road would refuse it for good."""
    out, notes, afr = [], [], None
    info = g["INFO_NOTE"]
    for repo in g["repos"]():
        for branch, wt in g["worktrees"](repo).items():
            if not branch.startswith("claude/") or (repo.name, branch) in live_branches | set(asked):
                continue
            if not g["_run_record"](wt, "build-review.json"):
                continue
            try:
                afr = afr or g["_load_bin"]("autofinish-run")
                if afr is None or not all(hasattr(afr, n) for n in (
                        "done_build_record", "done_build_consent", "state_unreadable", "done_let_go")):
                    return out, ["launches: autofinish-run has no completed-build reader"]
                t = afr.Tree(wt)
                prev = g["_run_record"](wt)
                if afr.state_unreadable(t, prev):
                    notes.append("launches: %s's autofinish.json does not read: the done road waits" % branch)
                    continue
                if prev:
                    # the stop the road judges, as lander_refusal hands it: a refused lander start's kept stop counts
                    prev = afr.road_stop(prev, afr.lander_entry(t))
                if prev and prev.get("gate") not in afr.REFUSED_GATES:
                    continue   # an existing finish stop keeps its own road
                d = afr.done_build_record(t)
                if d is None:
                    continue
                no = afr.done_build_consent(t, d)
                if no:
                    if getattr(no, "rc", 3) == 3:   # a consent that did not read (the mode, the run record)
                        notes.append("launches: %s: the done road waits — %s" % (branch, no))
                    continue   # never handed to dispatch (the switch off, a mode's launch): the owner's /finish, as today
                if d["session"] in live_ids:
                    notes.append(info + "%s: the done road waits — its build session is live" % branch)
                    continue
                queued.entries()   # this pass's one shared queue read; absence must be vouched for
                why = afr.done_build_wait(t, d, queued=queued.reader)
                if not why:
                    # road_done's last checks: a PR merged or closed by hand, a branch origin lacks or the owner's
                    # `hold` is no stall (the road would refuse it for good, a dead card for landed work); a read
                    # that failed is a wait (the build review's round 1)
                    gone = afr.done_let_go(t)
                    if gone and getattr(gone, "rc", 3) != 3:
                        notes.append(info + "%s: no done road — %s" % (branch, gone))
                        continue
                    why = gone and afr.DoneUnread(str(gone))
            except Exception as ex:   # cq: broad-except one worktree's unread record never costs the pass its other cards
                notes.append("launches: %s's completed build did not read (%s)" % (branch, type(ex).__name__))
                continue
            if why:
                # what did not read keeps the launches gap open (a raised done stall never closes on it)
                notes.append(("launches: " if getattr(why, "unread", False) else info)
                             + "%s: the done road waits — %s" % (branch, why))
                continue
            st = {"repo": str(repo), "branch": branch, "topic": t.topic}
            ev = ["build-review: %s — %s" % (d.get("outcome") or "no end", d.get("why") or "no run remains in the queue")]
            out.append(g["_stall"]("S5", host, st, None, "completed build, no finish: the done road", ev, now,
                                   d.get("ended") or d.get("started"), key=[host, branch, t.tip], key_kind="landing",
                                   tip=t.tip, repo_path=str(repo), worktree=wt, lander_road="done"))
    return out, notes
