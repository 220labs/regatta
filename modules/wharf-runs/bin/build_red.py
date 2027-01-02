"""A build's frozen red at A, and its exact brief restoration to B (park-wakes-redo S19).

Pending evidence grants no wake. Only settlement binds a local wait; S21 consumes it through normal queue gates.
CI captures are input for S48–S53 alone. Nothing in this file releases or requeues work.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import tempfile
import time

COMPARE_BOUND = 15 * 60   # the end's comparison on main, whole: a session's call lasts 30 minutes at most


def enabled(common):
    qb = common.load_source("build_red_bounds", Path(__file__).with_name("queue_blame.py"))
    mode, bad = qb.parse_limit("wharf-runs/redrive", *common.config_read("wharf-runs/redrive"))
    return not bad and mode == "on"


def folder(mr, wt):
    return Path(mr.cc.git(str(wt), "rev-parse", "--absolute-git-dir")) / "claude"


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True).encode()).hexdigest()


def files(run):
    names = {"summary", ".check-run.json", ".check-commands.tsv"}
    names.update(Path(log).name for _, log in run.verdicts.values() if log)
    tsv_path = Path(run.out) / ".check-commands.tsv"
    try:
        if not stat.S_ISREG(os.lstat(tsv_path).st_mode):
            raise ValueError("a check input is missing or linked")
    except OSError:
        raise ValueError("a check input is missing or linked") from None
    raw_tsv = tsv_path.read_text(encoding="utf-8", errors="strict")
    tsv_lines = raw_tsv[:-1].split("\n") if raw_tsv.endswith("\n") else (raw_tsv.split("\n") if raw_tsv else [])
    for line in tsv_lines:
        parts = line.rstrip("\r").split("\t", 2)
        if len(parts) < 2:
            raise ValueError("a check commands row is malformed")
        name = parts[1]
        if Path(name).name != name:
            raise ValueError("a check log escapes its folder")
        names.add(name)
    names.update(name for name in os.listdir(run.out) if re.fullmatch(r"ci-\d+\.(?:log|failures)", name))
    if os.path.lexists(Path(run.out) / ".check-ci.json"):
        names.add(".check-ci.json")
    result = {}
    for name in names:
        path = Path(run.out) / name
        try:
            if not stat.S_ISREG(os.lstat(path).st_mode):
                raise ValueError("a check input is missing or linked")
        except OSError:
            raise ValueError("a check input is missing or linked") from None
        result[name] = path.read_bytes()
    return result


def manifest(contents):
    return {k: hashlib.sha256(v).hexdigest() for k, v in contents.items()}


def capture(mr, wt, loop, restore=(), preparation=None):
    """At checked HEAD only, using check's same-session pointer. RESTORE is the validated preparation's exact text."""
    if not enabled(mr.common):
        return None
    cc, wt = mr.cc, str(Path(wt).resolve())
    pointer = json.loads((folder(mr, wt) / cc.LATEST).read_text())
    run = cc.Run.read(pointer["out"])
    m, session = run.meta, loop.get("session")
    head = cc.git(wt, "rev-parse", "HEAD")
    if (not session or pointer.get("session") != session or m.get("session") != session
            or pointer.get("id") != m.get("id") or m.get("branch") != loop.get("branch")
            or m.get("head") != head or m.get("worktree") != wt or m.get("dirty") is not False
            or m.get("untracked") is not False or m.get("host") != cc.host_name()
            or m.get("login") != cc.login() or m.get("mode") != cc.mode()
            or cc.git(wt, "status", "--porcelain") or not run.end
            or not (run.red() or run.ci_red) or m.get("started", 0) < loop.get("started", 0)):
        return None
    contents = files(run)
    if json.loads(contents[cc.RUN_META]) != m or [s for s in contents["summary"].decode().splitlines() if s.strip()] != run.lines:
        return None
    try:
        ci = json.loads(contents[".check-ci.json"]) if ".check-ci.json" in contents else {}
    except (ValueError, RecursionError):
        ci = {}   # keep malformed CI bytes too; the CI readers will refuse them
    ci = ci if isinstance(ci, dict) else {}
    rec = {"version": 1, "session": session, "branch": loop["branch"], "queue": m.get("queue"),
           "job_id": m.get("job_id"), "lease_n": m.get("lease_n"),
           "worktree": wt, "tested": head, "host": mr.common.host_name(), "check_host": m["host"],
           "login": m["login"], "mode": m["mode"],
           "observed_main": ci.get("observed_main") if m.get("road") == "ci" else
                            cc.git(wt, "rev-parse", cc.base_ref(wt) + "^{commit}"),
           "ci_failed_at": ci.get("failed_at"),
           "failed_at": (Path(run.out) / "summary").stat().st_mtime, "pointer": pointer,
           "manifest": manifest(contents), "preparation": preparation,
           "restore": {p: hashlib.sha256(body.encode()).hexdigest() for p, body in restore}, "local": None, "matched_at": None}
    # Recheck A and the entire source after reading it: the frozen bytes are of one run at one commit.
    if (cc.git(wt, "rev-parse", "HEAD") != head or cc.git(wt, "status", "--porcelain") or files(run) != contents
            or json.loads((folder(mr, wt) / cc.LATEST).read_text()) != pointer):
        return None
    rec["id"] = digest(rec)
    captures = mr.root() / "captures"
    captures.mkdir(parents=True, exist_ok=True)
    target = captures / rec["id"]
    tmp = Path(tempfile.mkdtemp(dir=captures))
    try:
        (tmp / "run").mkdir()
        for name, body in contents.items():
            (tmp / "run" / name).write_bytes(body)
        (tmp / "capture.json").write_text(json.dumps(rec) + "\n")
        if not target.exists():
            tmp.rename(target)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return rec["id"]


def compare(mr, wt, ident, loop):
    """Main's own run of a frozen local red, kept beside the capture. Called once the held end is saved: bounded, and a
    signal ends main's run and leaves no local evidence, never a lost end. LOOP is that end's record: a capture an earlier
    end made speaks for this one only while its run is the newest and the tip is still its restoration, as bind asks."""
    if not enabled(mr.common):
        return None
    cc, wt = mr.cc, str(Path(wt).resolve())
    rec, run = read(mr, ident)
    age = mr.refresh_age()
    if (rec["matched_at"] or run.ci_red or run.meta.get("road") != "local" or mr.stands(run, wt, rec["tested"])
            or age is None or age > mr.REFRESH_FRESH
            or json.loads((folder(mr, wt) / cc.LATEST).read_text()) != rec["pointer"]
            or not validate_restoration(mr, wt, rec, loop)):
        return rec["local"]
    base, judged = rec["observed_main"], []

    def judge(main, mwt):
        judged.append(mr.shared(run, main, wt, mwt, not cc.is_ancestor(wt, base, rec["tested"])))
        return judged[0]
    run.out = rec["pointer"]["out"]   # the frozen logs name the folder they were written in
    try:
        with mr.signals_raise():
            local = mr.main_run(wt, base, run.red(), judge, bound=COMPARE_BOUND)
    except (mr.GoneFromLine, mr.Stopped):
        return None
    if judged:   # a red that is not main's is kept too: the next end of this tip does not run main again
        found = {"capture": ident, "local": local, "matched_at": time.time()}
        cc.write_json(str(mr.root() / "captures" / ident / "local.json"), dict(found, id=digest(found)))
    return local


def read(mr, ident):
    if not isinstance(ident, str) or not re.fullmatch(r"[0-9a-f]{64}", ident):
        raise ValueError("no capture identity")
    home = mr.root() / "captures" / ident
    cap_path, run_dir, loc_path = home / "capture.json", home / "run", home / "local.json"
    if (not stat.S_ISDIR(os.lstat(home).st_mode)
            or not stat.S_ISREG(os.lstat(cap_path).st_mode)
            or not stat.S_ISDIR(os.lstat(run_dir).st_mode)):
        raise ValueError("capture path is missing or linked")
    for entry in os.listdir(run_dir):
        if not stat.S_ISREG(os.lstat(run_dir / entry).st_mode):
            raise ValueError("capture path is missing or linked")
    rec = json.loads(cap_path.read_text())
    if not isinstance(rec, dict) or rec.get("id") != ident or digest({k: v for k, v in rec.items() if k != "id"}) != ident:
        raise ValueError("the capture changed")
    run = mr.cc.Run.read(run_dir)
    if manifest(files(run)) != rec["manifest"]:
        raise ValueError("the frozen check changed")
    identity = dict(id=rec["pointer"]["id"], head=rec["tested"], host=rec["check_host"],
                    **{k: rec[k] for k in ("session", "queue", "job_id", "lease_n", "branch", "worktree", "login", "mode")})
    if any(run.meta.get(k) != v for k, v in identity.items()):
        raise ValueError("the frozen run does not belong to this capture")
    if os.path.lexists(loc_path):
        if not stat.S_ISREG(os.lstat(loc_path).st_mode):
            raise ValueError("the comparison path is linked")
        found = json.loads(loc_path.read_text())
        if not isinstance(found, dict) or found.get("capture") != ident or digest({k: v for k, v in found.items() if k != "id"}) != found.get("id"):
            raise ValueError("the comparison changed")
        rec.update(local=found["local"], matched_at=found["matched_at"])
    return rec, run


def stands_at(cc, wt, rev, path, sha):
    """Whether PATH is a plain file at REV with the recorded bytes."""
    row = cc.git(wt, "ls-tree", "-z", rev, "--", path, raw=True).split("\0")[0].split("\t")[0].split()
    return (row[:2] == ["100644", "blob"]
            and hashlib.sha256(os.fsencode(cc.git(wt, "cat-file", "blob", row[2], raw=True))).hexdigest() == sha)


def validate_restoration(mr, wt, rec, loop):
    """A == B, or a linear chain adding precisely the saved briefs/sidecars with their expected mode and bytes.
    Shared with S21: no added-paths-only shortcut, no acceptance of an empty, extra or merge commit, and none of a
    saved file that neither the chain adds nor A already holds."""
    cc, wt = mr.cc, str(wt)
    a, b = rec["tested"], cc.git(wt, "rev-parse", "HEAD")
    if loop.get("session") != rec["session"] or loop.get("branch") != rec["branch"] or loop.get("tip") != b \
            or loop.get("outcome") != "held" or not loop.get("ended") or cc.git(wt, "status", "--porcelain") \
            or cc.git(wt, "branch", "--show-current") != rec["branch"] or loop.get("phase") not in (None, "build"):
        return False
    if a == b:
        return all(stands_at(cc, wt, a, p, sha) for p, sha in rec["restore"].items())
    restored = loop.get("restored") or {}
    if restored.get("to") != b or not cc.is_ancestor(wt, a, b) or not rec.get("preparation"):
        return False
    receipt = json.loads((folder(mr, wt) / "landing-ready.json").read_text())
    if any(receipt.get(k) != v for k, v in rec["preparation"].items()):
        return False
    changed, previous = set(), a
    for commit in reversed(cc.git(wt, "rev-list", a + ".." + b).splitlines()):
        if cc.git(wt, "show", "-s", "--format=%P", commit) != previous:
            return False
        rows = cc.git(wt, "diff-tree", "--no-commit-id", "-r", "--raw", "--no-abbrev", "-z", "--no-renames",
                      "--ignore-submodules=none", previous, commit, raw=True).split("\0")[:-1]
        if not rows or len(rows) % 2:
            return False
        for info, path in zip(rows[::2], rows[1::2]):
            parts = info.split()
            if (len(parts) != 5 or parts[0] != ":000000" or parts[1] != "100644" or parts[4] != "A"
                    or path not in rec["restore"] or path in changed or not path.startswith("docs/handoff/")):
                return False
            blob = cc.git(wt, "cat-file", "blob", parts[3], raw=True)
            if hashlib.sha256(os.fsencode(blob)).hexdigest() != rec["restore"][path]:
                return False
            changed.add(path)
        previous = commit
    return changed == set(restored.get("paths") or ()) and all(
        p in changed or stands_at(cc, wt, a, p, sha) for p, sha in rec["restore"].items())


def bind(mr, q, s, k, session):
    """Read back the committed settlement before writing host-local evidence. No queue write, relay or release."""
    if not q.redrive_on():
        return False
    e = q.committed_entry(s, k)
    if not e or e.get("kind") == q.FINISH or e.get("state") != q.PARKED:
        return False
    desc = q.hold_mod().describe(e, q.park_of(e)) or {}
    history = q.history_of(e)
    if (desc.get("row") != "review-held" or not history or history[-1].get("session") != session
            or history[-1].get("host") != q.host_name()):
        return False
    repo = str(q.repo_path(e["repo"]))   # an entry names its repo by a word relative to the projects folder
    wt = q.worktree_of(repo, e["branch"])
    if not wt:
        return False
    loop = json.loads((folder(mr, wt) / "build-review.json").read_text())
    reason = "its review loop ended held: " + str(loop.get("why") or "")
    own = q.hold_mod().describe(e, dict(q.park_of(e), reason=reason, why=reason)) or {}
    if own.get("row") != "review-held":
        return False
    rec, run = read(mr, loop.get("main_red_capture"))
    if (rec["session"] != session or rec["queue"] != "%s:%s" % (s.name, k)
            or rec["job_id"] != e.get("job_id") or rec["branch"] != e["branch"]
            or rec["lease_n"] != e.get("lease_n") or (e.get("park") or {}).get("tip") != loop.get("tip")
            or rec["worktree"] != os.path.realpath(wt)
            or json.loads((folder(mr, wt) / mr.cc.LATEST).read_text()) != rec["pointer"]
            or rec["host"] != mr.common.host_name() or not rec["local"] or run.ci_red
            or run.meta.get("road") != "local" or run.no_verdict or run.unrun or mr.cc.whole_line(run)
            or set(run.red()) != set(rec["local"])
            or not validate_restoration(mr, wt, rec, loop)):
        return False
    with mr.locked() as data:
        if q.committed_entry(s, k) != e or not q.redrive_on():
            return False
        old_wait = data.get("build_waits", {}).get(mr.wait_key(repo, e["branch"]))
        if (old_wait and old_wait.get("capture") == rec["id"] and old_wait.get("session") == session
                and old_wait.get("store") == s.name and old_wait.get("key") == k
                and all(old_wait.get(f) == e.get(f) for f in ("id", "job_id", "lease_n", "park_gen", "park"))):
            return True
        keys = {c: digest([repo, rec["host"], rec["login"], rec["mode"], c, "build"])[:20] for c in rec["local"]}
        for command, key in keys.items():
            old = data["cards"].get(key) or {}
            while old.get("cleared") and (not old.get("cleared_base") or old.get("cleared_at", 0) < rec["matched_at"]
                                          or old.get("cleared_base") == rec["observed_main"] and old.get("cleared_ctx") == "health"
                                          or not mr.cc.is_ancestor(str(wt), rec["observed_main"], old["cleared_base"])):
                if not old.get("cleared_base") or not mr.cc.is_ancestor(str(wt), old["cleared_base"], rec["observed_main"]):
                    return False
                # Retain the cleared incident and its waits; this later red owns a separate generation.
                key = digest([key, old["cleared_base"], old.get("cleared_at")])[:20]
                old = data["cards"].get(key) or {}
            keys[command] = key
            if old and not (mr.cc.is_ancestor(str(wt), old["base"], rec["observed_main"])
                            or mr.cc.is_ancestor(str(wt), rec["observed_main"], old["base"])):
                return False
        ids, now = [], time.time()
        for command, cases in rec["local"].items():
            key = keys[command]
            old = data["cards"].get(key)
            if not old:
                row = dict(repo=repo, host=rec["host"], login=rec["login"], mode=rec["mode"], suite=command,
                           base=rec["observed_main"], cases=cases, cleared=False, build=True, opened=now, touched=now)
                brief = mr.root() / (key + ".md")
                brief.write_text(mr.brief_text(row))
                data["cards"][key] = dict(row, brief=str(brief))
            else:
                old["touched"] = now
                if mr.cc.is_ancestor(str(wt), old["base"], rec["observed_main"]):
                    old["base"] = rec["observed_main"]
            ids.append(key)
        data.setdefault("build_waits", {})[mr.wait_key(repo, e["branch"])] = {
            "capture": rec["id"], "tested": rec["tested"], "tip": loop["tip"], "host": rec["host"], "cards": ids,
            "session": session, "store": s.name, "key": k, "id": e.get("id"), "job_id": e.get("job_id"),
            "lease_n": e.get("lease_n"), "park_gen": e.get("park_gen"), "park": e.get("park")}
    return True
