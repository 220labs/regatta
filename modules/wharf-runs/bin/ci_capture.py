"""Freeze observations of a PR check, without judging or granting a wait (park-wakes-redo S19).

Called while check still watches the run, before build-review restores anything. A merge ref that has already moved
is recorded as unavailable, never substituted for that run's merge. Raw responses stay in the host's check folder.
"""
import json
import re
import time

import build_red


def observe(ci, number, head, names, rows, failed=False, until=None):
    common = ci._core()
    if not common or not build_red.enabled(common):
        return
    now, deadline = time.monotonic(), ci.deadline
    if deadline is not None and deadline - now <= 30:
        return   # leave the last mandatory head/verdict reads their time
    end = min(now + 5, deadline - 30) if deadline is not None else now + 5
    if until is not None:
        end = min(end, until)
    if end <= now:
        return
    waited, ci.deadline, ci.rate_waited = ci.rate_waited, end, True   # nor spend the check's one rate-limit wait
    try:
        _observe(ci, number, head, names, rows, failed)
    finally:
        ci.deadline, ci.rate_waited = deadline, waited


def _wanted(data, names, rows, failed):
    """(run id, its red job ids) for each run to read, the red ones first, then those of the required contexts. A run is
    read until its merge is pinned or known lost, and once more when its rows have settled; one kept whole is read again only for a job id it lacks
    (a rerun)."""
    import ci_actions
    runs = {}
    for row in rows:
        match = re.search(r"/actions/runs/(" + ci_actions.ID + r")(?:/job/(" + ci_actions.ID + r"))?(?=[/?#]|$)",
                          str(row.get("link") or ""))
        if not match:
            continue
        got = runs.setdefault(int(match[1]), {"jobs": set(), "red": set(), "is_red": False, "settled": True, "named": False})
        job = {int(match[2])} if match[2] else set()
        got["jobs"] |= job
        got["settled"] &= row.get("bucket") != "pending"
        got["named"] |= row.get("name") in names
        if failed and row.get("bucket") in ("fail", "cancel"):
            got["is_red"], got["red"] = True, got["red"] | job
    for run_id, got in sorted(runs.items(), key=lambda r: (not r[1]["is_red"], not r[1]["named"])):
        kept = [v for k, v in data["runs"].items() if k.startswith("%d:" % run_id)]
        last = max(kept, key=lambda v: v["run"]["run_attempt"]) if kept else None
        whole = last and last["run"].get("status") == "completed" and got["jobs"] <= {j["id"] for j in last["jobs"]}
        pinned = last and ("merge" in last or "merge_unknown" in last)
        if got["is_red"] or not pinned or got["settled"] and not whole:
            yield run_id, got["red"]


def _save(path, data):
    pending = path.with_suffix(".tmp")   # a check killed here leaves the last whole record
    pending.write_text(json.dumps(data) + "\n")
    pending.replace(path)


def _observe(ci, number, head, names, rows, failed):
    import ci_actions
    api = ci_actions.Actions(ci.slug, ci.deadline)
    path, data = ci.out / ".check-ci.json", {}
    try:
        data = json.loads(path.read_text()) if path.exists() else {}
        if data.get("head") != head:
            data = {"head": head, "runs": {}}
        data.pop("unknown", None)   # an earlier poll's: this pass says what it could not read itself
        data.update(repository=ci.slug, pr=number, mode="round" if ci.round else "full", contexts=names,
                    rows=rows, observed_at=time.time())
        if failed:
            data["failed_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        pr = ci.rest("pulls/%s" % number)
        data["pull_request"] = pr
        if failed:
            data["observed_main"] = ci.rest("git/ref/heads/" + pr["base"]["ref"])["object"]["sha"]
        merge = None
        for run_id, red in list(_wanted(data, names, rows, failed)):
            run = api.run(run_id)
            key = "%s:%s" % (run_id, run["run_attempt"])
            captured = dict(data["runs"].get(key, {}), run=run, jobs=api.jobs(run_id, run["run_attempt"]))
            if "merge" not in captured and "merge_unknown" not in captured:
                # Fetch an object, without moving a tracking ref. The first parent is the workflow's base; the
                # REST PR base.sha can predate it. A late replacement fails the run creation-time fence below.
                try:
                    meta = json.loads((ci.out / ".check-run.json").read_text())
                    if not re.fullmatch(r"[0-9a-f]{32}", str(meta.get("id") or "")):
                        raise ValueError("no check identity")
                    ref = "refs/check-capture/%s/%s-%s" % (meta["id"], run_id, run["run_attempt"])
                    if merge:   # one fetch a pass: every run of it pins the same object
                        ci.git("update-ref", ref, merge)
                    else:
                        ci.git("fetch", "--no-tags", "--refmap=", "origin", "refs/pull/%s/merge:%s" % (number, ref))
                        merge = ci.git("rev-parse", ref + "^{commit}")
                    parents = ci.git("show", "-s", "--format=%ct %P", merge).split()
                    if len(parents) != 3 or parents[2] != head or int(parents[0]) > ci_actions.at(run["created_at"]):
                        raise ValueError("the merge ref no longer belongs to this run")
                    captured.update(merge=merge, merge_ref=ref, captured_base=parents[1],
                                    base_tip=ci.rest("git/ref/heads/" + pr["base"]["ref"])["object"]["sha"],
                                    captured_at=time.time())
                except ValueError:   # another run's merge: this one's is gone, and never replaced on a later poll
                    captured["merge_unknown"] = True
                except Exception:  # cq: broad-except a read that failed: the next poll tries again, under the same fence
                    if failed:
                        captured["merge_unknown"] = True   # the failing pass is the last
                    elif time.monotonic() >= ci.deadline:
                        raise
            data["runs"][key] = captured
            if not failed:
                continue
            logs = captured.setdefault("logs", {})
            for job in captured["jobs"]:   # the red jobs alone: a passed job's log stays on GitHub, by these ids
                if job["id"] not in red and job.get("conclusion") not in ("failure", "cancelled", "timed_out"):
                    continue
                if logs.get(str(job["id"]), {}).get("sha256"):
                    continue
                try:
                    log = api.log(job["id"], run_id, run["run_attempt"])
                    logs[str(job["id"])] = {"text": log.text, "sha256": log.sha256}
                except ci_actions.Unknown:
                    logs[str(job["id"])] = {"unknown": True}
        _save(path, data)
    except Exception as ex:  # cq: broad-except advisory capture must preserve check's verdict on every failed read
        # Partial evidence is explicit until a later pass reads everything it wants.
        data["unknown"] = type(ex).__name__
        _save(path, data)
