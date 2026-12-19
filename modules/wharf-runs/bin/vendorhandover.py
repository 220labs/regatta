"""Vendor evidence carried by a finish entry, imported by its claiming owner.

The queue transports data only. No path supplied by the builder is a write
destination, and importing evidence never grants review credit by itself.
"""
import fcntl
import contextlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import holdcode

HERE = Path(__file__).resolve().parent
# the hand-over's queue put: `fresh` alone may wait 45 s on the hosts clone's lock and 30 s on its fetch
ENQUEUE_TIMEOUT = 300
MAX_BYTES = 2 * 1024 * 1024
FINISH_ONLY_RE = re.compile(r"(?mi)^[ \t*>_-]*review[*_]*:[*_ \t]*finish only")


def no_commit(answer, refused=None, unread=False):
    """What a fresh turn that left HEAD unchanged raises (noop-build-split S1). A turn that ran to its end needs
    inspection, never a retry: `no-commit`, its answer quoted whole-scanned. Two ends are no such turn and keep main's
    roads: REFUSED, a continuation the limits or the vendor refused (a LimitStop keeps the limit road, any other
    fails and retries), and UNREAD, a resume whose built_past_fork could not read the branch (fails and retries)."""
    import vendorlib as v
    if isinstance(refused, v.LimitStop):
        return refused
    if refused is not None:   # a plain Held too (a stale limits reading, a fence change): main's failure, retried
        return v.Refused("the builder committed nothing; its continuation was refused: " + str(refused)[:300])
    if unread:
        return v.Refused("the builder committed nothing, and the branch's build could not be read for a resume")
    excerpt = holdcode.park_why(answer, "[withheld]", limit=120) if str(answer or "").strip() else "[none]"
    held = v.Held('the builder committed nothing; answer: "%s"' % excerpt)
    held.code = "no-commit"
    return held


def built_past_fork(wt, base):
    """Whether the branch's net change since its fork from BASE holds a path outside the seed's (a brief, a
    blueprint): the build a retry resumes. Unreadable is None (falsy: the turn is told nothing), which no_commit
    reads as a failure to retry, never a no-commit hold."""
    import vendorlib as v
    with contextlib.suppress(v.Refused, OSError, subprocess.TimeoutExpired):
        return bool(v.git(wt, "diff", "--name-only", base + "...HEAD", "--", ".",
                          ":(exclude)docs/handoff", ":(exclude)docs/blueprints").strip())
    return None


def _load_source(name, path):
    """The core's common.load_source, copied for a file that runs without the core: load_module() without
    load_module(), which Python 3.15 removed. The core's check holds the two bodies equal (tests/load_source.py)."""
    import importlib.machinery
    import importlib.util
    import sys
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_file_location(name, str(path), loader=loader)
    mod = sys.modules.get(name)
    fresh = mod is None
    if fresh:
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
    else:
        mod.__spec__, mod.__file__, mod.__loader__ = spec, spec.origin, loader
        if spec.cached is not None:
            mod.__cached__ = spec.cached
    try:
        loader.exec_module(mod)  # cq: path-load the loader itself
    except BaseException:  # cq: broad-except re-raised, a fresh entry dropped first
        if fresh:
            sys.modules.pop(name, None)
        raise
    return sys.modules[name]


def review_tool():
    return _load_source("handover_review", str(HERE / "build-review"))


def preparation_tool():
    return _load_source("handover_preparation", str(HERE / "landingready.py"))


def _on_main(br, wt, base, current):
    """base is on main: as this checkout last fetched it, else once more after a fetch of main. The builder's base is
    often newer than the receiving checkout's last fetch (S6's landing review: a valid hand-over was refused)."""
    if br.git(wt, "merge-base", base, current) == base:
        return True
    remote, _, ref = current.partition("/")
    if not ref:
        return False
    # A fetch that fails is no verdict on the evidence: OSError, which the receiver hands back to the queue
    # ("refused"), never the ValueError that fails the finish for good (S6's second landing review)
    try:
        f = subprocess.run(["git", "-C", str(wt), "fetch", "-q", remote,
                            "+refs/heads/%s:refs/remotes/%s/%s" % (ref, remote, ref)], capture_output=True, timeout=120)
    except subprocess.TimeoutExpired:
        raise OSError("git fetch of %s timed out" % current)
    if f.returncode:
        raise OSError("git fetch of %s failed (%s)" % (current, f.stderr.decode(errors="replace").strip()[:200]))
    return br.git(wt, "merge-base", base, current) == base


def docs_lane(wt, tip, base=None):
    """Pin the checked docs diff; the receiving owner rejudges it with its own restrictions."""
    br = review_tool()
    primary = br.where(wt)[2]
    current = br.base_ref(wt, primary)
    base = base or br.git(wt, "rev-parse", current + "^{commit}")
    if (not re.fullmatch(r"[0-9a-f]{40}", str(base or ""))
            or br.git(wt, "rev-parse", "HEAD") != tip
            or not _on_main(br, wt, base, current)):
        raise ValueError("vendor docs_only evidence does not match its tip and main base")
    gate = br.core().tool("review-gate")
    if not gate:   # no planner here can ever judge it: a refusal, never a hand-back on every sweep
        raise ValueError("vendor docs_only evidence: no review-gate on this host to judge the docs lane")
    planner = _load_source("handover_lane", str(gate))
    road = planner.lane(str(wt), base)
    if road.get("warning"):   # the lane could not be read (a git failure, a workflow mid-write): hand it back
        raise OSError("vendor docs_only evidence: %s" % road["warning"])
    if road["build_loop"]:
        raise ValueError("vendor docs_only evidence no longer qualifies for the docs lane")
    return {"base": base, "tip": tip, "check": "green"}


def _brief_finish_only(wt, run, branch, tip):
    if not re.fullmatch(r"[0-9a-f]{40}", str(tip or "")):
        return False
    rel = run.get("brief") if isinstance(run, dict) else None
    if isinstance(rel, str) and rel:
        p = Path(rel)
        if p.is_absolute() or ".." in p.parts:
            return False
        targets = [p.as_posix()]
    else:
        topic = str((run.get("topic") if isinstance(run, dict) else None)
                    or re.sub(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}-", "", str(branch or "").rsplit("/", 1)[-1]))
        if not topic:
            return False
        ls = subprocess.run(["git", "-C", str(wt), "ls-tree", "-r", "--name-only", str(tip), "--", "docs/handoff"],
                            capture_output=True, text=True)
        if ls.returncode != 0:
            return False
        pat = re.compile(r"(?:[0-9]{4}-[0-9]{2}-[0-9]{2}-)?%s\.md" % re.escape(topic))
        found = sorted(line for line in ls.stdout.splitlines() if pat.fullmatch(Path(line).name))
        if not found:
            return False
        targets = [found[-1]]
    r = subprocess.run(["git", "-C", str(wt), "show", "%s:%s" % (tip, targets[0])], capture_output=True, text=True)
    return r.returncode == 0 and bool(FINISH_ONLY_RE.search(r.stdout))


def collect(wt, run):
    br = review_tool()
    rec_path, _, repo_root = br.where(wt)
    project = Path(repo_root).name
    review = br.load(rec_path)
    gates = [r for r in br.jsonl(Path(os.environ.get("REVIEW_GATE_LOG") or br.log_path().parent / "review-gate.jsonl"))
             if r.get("branch") == run["branch"] and r.get("project") == project
             and r.get("phase", "finish") == "build" and (br.epoch(r.get("ts")) or 0) >= run["started"]]
    if (run.get("review_mode") == "finish_only" or (review is None and not gates)) and _brief_finish_only(
            wt, run, run.get("branch"), run.get("tip")):
        run = dict(run, review_mode="finish_only")
        review, gates = None, []
    if (run.get("review_mode") == "docs_only" and isinstance(review, dict)
            and review.get("session") != run.get("session")):
        # Reused worktrees can retain another session's loop. Validate this run's
        # docs exception before excluding it; current-run review and gate rows stay.
        why = bad({"run": run, "review": None, "gates": []}, run["branch"], run["tip"], project, wt=wt)
        if why:
            raise ValueError(why)
        review = None
    data = {"run": run, "review": review, "gates": gates}
    receipt = review.get("preparation") if isinstance(review, dict) else None
    if receipt:
        data["intent_bundle"] = preparation_tool().intent_bundle(wt, receipt)
    why = bad(data, run["branch"], run["tip"], project, wt=wt)
    if why:
        raise ValueError(why)
    return data


def bad(data, branch, tip, project=None, wt=None):
    if not isinstance(data, dict) or len(json.dumps(data).encode()) > MAX_BYTES:
        return "vendor evidence is not an object within the size cap"
    run, review, gates = data.get("run"), data.get("review"), data.get("gates")
    finish_only = (
        isinstance(run, dict) and review is None and gates == []
        and (run.get("review_mode") == "finish_only"
             or (wt is not None and run.get("review_mode") is None and _brief_finish_only(wt, run, branch, tip)))
    )
    docs_only = (isinstance(run, dict) and run.get("review_mode") == "docs_only"
                 and review is None and gates == [])
    if not (finish_only or docs_only) and (not isinstance(run, dict) or not isinstance(review, dict)
                                          or not isinstance(gates, list)):
        return "vendor evidence lacks its run, review or gate rows"
    rows = (run,) if finish_only or docs_only else (run, review)
    if any(type(r.get("ended")) not in (int, float) or r["ended"] <= 0 for r in rows):
        return "vendor evidence has no numeric end times"
    run_proj = Path(str(run.get("repo") or "")).name
    if (run.get("mode") != "vendor" or run.get("agent") not in ("antigravity", "codex")
            or not run.get("session") or not run.get("ended") or run.get("outcome") != "clean"
            or run.get("branch") != branch or run.get("tip") != tip
            or not run_proj or (project and run_proj != project)):
        return "vendor run does not match the finish's clean tip"
    if finish_only:
        if wt is not None and not _brief_finish_only(wt, run, branch, tip):
            return "vendor finish_only run has no Review: finish only brief at its tip"
        return None
    if docs_only:
        proof = run.get("docs_lane")
        if (not isinstance(proof, dict) or set(proof) != {"base", "tip", "check"}
                or not re.fullmatch(r"[0-9a-f]{40}", str(proof.get("base") or ""))
                or not re.fullmatch(r"[0-9a-f]{40}", str(proof.get("tip") or ""))
                or proof.get("tip") != tip or proof.get("check") != "green"):
            return "vendor docs_only run lacks its checked docs-lane evidence"
        if wt is not None:
            try:
                docs_lane(wt, tip, proof["base"])
            except OSError:
                raise   # could not read main here: hand it back, never a verdict on the evidence
            except (Exception, SystemExit) as ex:
                return "vendor docs_only evidence refused: %s" % ex
        return None
    if not isinstance(review.get("rounds"), list) or not review["rounds"] or any(
            not isinstance(r, dict) for r in review["rounds"]):
        return "vendor evidence has no review rounds"
    expected_proj = project or run_proj
    if (review.get("session") != run["session"] or review.get("branch") != branch
            or review.get("tip") != tip or not review.get("ended") or review.get("outcome") != "clean"
            or review.get("agent") != run["agent"] or review.get("phase", "build") != "build"
            or not review.get("project") or review.get("project") != expected_proj):
        return "vendor review does not match its build"
    receipt = review.get("preparation")
    if receipt is not None:
        if (not isinstance(receipt, dict) or receipt.get("branch") != branch
                or not re.fullmatch(r"[0-9a-f]{40}", str(receipt.get("tip") or ""))):
            return "vendor preparation does not match its branch"
        if receipt.get("brief_path") is not None or receipt.get("intent") is not None:
            bundle = data.get("intent_bundle")
            pin = receipt.get("brief_tip") or receipt.get("raw")
            if (not isinstance(bundle, dict) or bundle.get("source") != pin
                    or not isinstance(bundle.get("bundle"), str)):
                return "vendor preparation lacks its source bundle"
    br = review_tool()
    if not gates or any(not isinstance(r, dict) or r.get("branch") != branch
                        or r.get("project") != expected_proj or r.get("phase") != "build"
                        or not re.fullmatch(r"[0-9a-f]{40}", str(r.get("head") or ""))
                        or br.epoch(r.get("ts")) is None for r in gates):
        return "vendor gate rows do not match their build"
    return None


def append_once(path, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+", encoding="utf-8") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.seek(0)
        seen = set(f.read().splitlines())
        for row in rows:
            line = json.dumps(row, sort_keys=True)
            if line not in seen:
                f.write(line + "\n")
                seen.add(line)


def receive(data, wt, branch, tip):
    br = review_tool()
    project = Path(br.where(wt)[2]).name
    why = bad(data, branch, tip, project, wt=wt)
    if why:
        raise ValueError(why)
    receipt = (data.get("review") or {}).get("preparation")
    if receipt and (receipt.get("brief_path") is not None or receipt.get("intent") is not None):
        ready = preparation_tool()
        try:
            ready.git(wt, "merge-base", "--is-ancestor", receipt["tip"], tip)
        except (KeyError, ready.Refused) as ex:
            raise ValueError("the preparation does not match the handed tip") from ex
        ready.import_intent(wt, receipt, data.get("intent_bundle"))
    folder = br.log_path().parent
    # Keep the source host's paths and findings for comparison; covers falls
    # back to the durable log in this new worktree, never overwrites its loop.
    append_once(folder / "vendor-builds.jsonl", [data["run"]])
    if data.get("review") is not None:
        append_once(br.log_path(), [data["review"]])
    if data.get("gates"):
        append_once(Path(os.environ.get("REVIEW_GATE_LOG") or folder / "review-gate.jsonl"), data["gates"])


def _origin_has_tip(wt, run, v):
    """Return (origin_has_tip, err_msg) using workflow forge config and origin ls-remote."""
    try:
        wf = json.loads((Path(wt) / ".claude" / "workflow.json").read_text())
        if isinstance(wf, dict) and wf.get("forge") == "none":
            return True, None
    except (OSError, ValueError):
        wf = {}
    remote_check = subprocess.run(["git", "-C", str(wt), "config", "--get", "remote.origin.url"],
                                  capture_output=True, text=True, timeout=30)
    if remote_check.returncode != 0 or not remote_check.stdout.strip():
        return True, None
    try:
        ls = v.git(wt, "ls-remote", "--exit-code", "origin", "refs/heads/" + run["branch"]).split()
        if not ls or ls[0] != run["tip"]:
            return False, "origin does not hold this build tip"
        return True, None
    except (OSError, subprocess.SubprocessError) as ex:
        return False, "origin could not vouch for this build tip (%s)" % type(ex).__name__


def prepare_handover(wt, run, check_origin=False):
    """Judge RUN for a vendor landing hand-over. Returns (rights, data, None) when eligible,
    or (None, None, launch_msg) when declined or no launch."""
    import handover as ho
    import vendorlib as v
    if run.get("ending"):
        ending = str(run["ending"]).replace("\r", "").replace("\n", "; ")
        why = ("it was requeued (dispatch --requeue): the session that continues it lands it"
               if re.match(r"^requeued\b", ending) else "it ended (%s)" % ending)
        action = ho.next_action(why) or "run /finish on this branch"
        return None, None, "no launch — %s; to land: %s" % (why, action)
    mode = run.get("dispatch_mode")
    if mode is None:
        mode = "unreadable" if run.get("mode_unread") else (
            os.environ.get("DISPATCH_MODE") or run.get("task_mode") or "default")
    if mode == "ask":
        return None, None, "no launch — no hand-over: the mode is ask, the owner lands it; to land: run /finish on this branch"
    if mode not in ("default", "yolo", "dnd"):
        return None, None, "declined: the mode was %s at start; to land: run /finish on this branch" % (mode or "unreadable")
    text = run.get("last_answer") or ""
    end = v.common.ending(text)
    # The hand-over is judged from the run's state, not the words its last reply ended on (queue-robust, 2026-12-15):
    # a clean vendor run (outcome clean: its check and review loop passed), its review record clean on this tip
    # (collect), origin holding the tip, no D-item or open step the branch adds and no ask in the reply (ho.judge)
    # lands as a hand-over does. Codex ends a turn on prose ("Next: ...") more often than on the hand-over line, and 5
    # done, green builds of 2026-12-05..14 sat as "did not end on the hand-over line" until a person ran /finish.
    # What the line still carries: only a handed line waives a built step's owed stamp (waivable below).
    try:
        if check_origin and v.git(wt, "status", "--porcelain"):
            return None, None, "no launch — %s has uncommitted changes; to land: run /finish on this branch" % wt
        if check_origin and v.git(wt, "rev-parse", "HEAD") != run.get("tip"):
            return None, None, "no launch — the worktree moved past this build tip; to land: run /finish on this branch"
        origin_has_tip = False
        if check_origin:
            origin_has_tip, why_origin = _origin_has_tip(wt, run, v)
            if not origin_has_tip:
                return None, None, "no launch — %s; to land: run /finish on this branch" % why_origin
        v.fence(wt, run["agent"], paths=True)
        base = "origin/" + v.main_name(wt)
        intent = review_tool().prepared_intent(wt) if run.get("review_mode") == "build" else None
        facts = ho.facts(wt, run["branch"], base, session=run.get("session"), intent=intent)
        waived_rows, unwaived = [], []
        for row in facts.get("owed", []):
            (waived_rows if ho.waivable(row, lambda r: end[0] == "handed", facts.get("wip", ())) else unwaived).append(row)
        hold = ho.judge(text, dict(facts, owed=unwaived), v.common.ending)
        if hold:
            action = ho.next_action(hold) or "repair the named refusal, then retry the hand-over"
            return None, None, "no launch — %s; to land: %s" % (hold, action)
        owed = ["%s %s" % r[:2] for r in waived_rows]
        data = collect(wt, run)
        # This is evidence for the queue, never a model message. Scan it whole
        # under its own bound so reports spanning several turns still travel.
        v.fence(wt, run["agent"], text=json.dumps(data), text_limit=MAX_BYTES)
        by = "handed" if mode == "default" else mode
        rule = "C" if mode == "default" else "M"
        rights = {"by": by, "rule": rule, "merge": False, "hold": False,
                  "from": (os.environ.get("DISPATCH_HOST") or v.common.host_name() or "").lower()}
        if owed:
            rights["owed"] = owed
        if origin_has_tip:
            rights["origin_has_tip"] = True
        return rights, data, None
    except (v.Refused, OSError, ValueError) as ex:
        return None, None, "declined: " + str(ex)
    except Exception as ex:   # a malformed record (no tip, a bad fact) still writes why, never a bare traceback
        return None, None, "declined: %s: %s" % (type(ex).__name__, ex)


def handover_spec(wt, record, out_path):
    """Judge a clean vendor run before `ended` and write its S4 finish spec JSON to OUT_PATH.
    Returns 0 when eligible and spec written; 3 when declined or ineligible (recording run['launch'])."""
    import vendorlib as v
    try:
        run = json.loads(Path(record).read_text())
    except (OSError, ValueError) as ex:
        print("== vendor hand-over declined: run record does not read (%s)" % ex)
        return 3
    if run.get("outcome") != "clean" or run.get("next_scheduled"):
        return 3
    if str(run.get("launch") or "").startswith(("queued", "declined:", "no launch")):
        return 3
    rights, data, decline = prepare_handover(wt, run, check_origin=True)
    if decline is not None:
        run["launch"] = decline
        v.save(record, run)
        print("== vendor hand-over: " + run["launch"])
        return 3
    spec = {
        "tip": run["tip"],
        "origin_has_tip": True,
        "finish": rights,
        "meta": {"build_record": data, "unattended": True},
    }
    Path(out_path).write_text(json.dumps(spec, sort_keys=True))
    return 0


def mark_launch(record, note):
    """Record the queue settle outcome into RUN['launch'] after `ended --finish-spec` lands."""
    import vendorlib as v
    run = json.loads(Path(record).read_text())
    run["launch"] = note
    v.save(record, run)
    print("== vendor hand-over: " + run["launch"])


def handover(wt, record):
    """Called after dispatch ends the build claim. No Claude budget or ladder
    is read on a builder user; the owner's claimed finish judges its ladder.
    """
    import vendorlib as v
    try:
        run = json.loads(Path(record).read_text())
    except (OSError, ValueError) as ex:
        print("== vendor hand-over declined: run record does not read (%s)" % ex)
        return
    if run.get("outcome") != "clean" or run.get("next_scheduled"):
        return
    if str(run.get("launch") or "").startswith(("queued", "declined:", "no launch")):
        return
    rights, data, decline = prepare_handover(wt, run, check_origin=False)
    if decline is not None:
        run["launch"] = decline
        v.save(record, run)
        print("== vendor hand-over: " + run["launch"])
        return
    payload = None
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".handover", encoding="utf-8", delete=False) as tf:
            payload = Path(tf.name)
            json.dump(data, tf, indent=2)
            tf.write("\n")
        # No prefer, pin, vendor need or inherited job flags. The owner's
        # claim rechecks mode, keel and every /finish gate on its own row.
        p = subprocess.run([sys.executable, str(HERE / "dispatch-queue"), "enqueue", "--kind", "finish",
                            "--repo", run["repo"], "--branch", run["branch"], "--tip", run["tip"],
                            "--finish", json.dumps(rights), "--build-record", str(payload), "--cwd", str(wt)],
                           env={**os.environ, "CLAUDE_UNATTENDED": "1"}, capture_output=True, text=True,
                           timeout=ENQUEUE_TIMEOUT)
        run["launch"] = "queued: " + p.stdout.strip() if p.returncode == 0 else "declined: " + (p.stderr or p.stdout).strip()[-500:]
    except subprocess.TimeoutExpired:
        # a queue push that hangs would keep dispatch's shell, the record's watcher, alive with no launch written, and
        # helm's stall card waits on that shell (S5's landing review, round 3). The put may still have landed:
        # the owner reads the queue before a /finish
        run["launch"] = ("declined: the queue's enqueue did not answer in %d s; it may be queued — read dispatch --queue"
                         % ENQUEUE_TIMEOUT)
    except (v.Refused, OSError, ValueError) as ex:   # Refused: run-vendor's signal handler (round 2)
        run["launch"] = "declined: " + str(ex)
    except Exception as ex:   # cq: broad-except any failure still writes its launch note, as main did
        run["launch"] = "declined: %s: %s" % (type(ex).__name__, ex)
    finally:
        if payload is not None:
            payload.unlink(missing_ok=True)
    v.save(record, run)
    print("== vendor hand-over: " + run["launch"])
