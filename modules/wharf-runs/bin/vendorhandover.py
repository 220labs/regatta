"""Vendor evidence carried by a finish entry, imported by its claiming owner.

The queue transports data only. No path supplied by the builder is a write
destination, and importing evidence never grants review credit by itself. A
land-split's evidence is proved against origin on both ends (split_stands).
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
from typing import List, Optional, Set, Tuple, Union

import holdcode

HERE = Path(__file__).resolve().parent
# the hand-over's queue put: `fresh` alone may wait 45 s on the hosts clone's lock and 30 s on its fetch
ENQUEUE_TIMEOUT = 300
MAX_BYTES = 2 * 1024 * 1024
FINISH_ONLY_RE = re.compile(r"(?mi)^[ \t*>_-]*review[*_]*:[*_ \t]*finish only")
RESTORED_BRIEF_RE = re.compile(r"\ADocs: restore (?:the dispatch|an older|a spawn's reviewed) brief\b")
CURATED_SEED_SUBJECT = "Docs: keep the spawn's reviewed brief and its .review for the spawn gate"
_ABSENT = object()


class OriginUnread(OSError):
    """Origin did not answer for a split's evidence: no verdict, so the caller tries again (early-redesign S11)."""


def no_commit(answer, refused=None, unread=False, built=False):
    """What a fresh turn that left HEAD unchanged raises (noop-build-split S1). A turn that ran to its end needs
    inspection, never a retry: `no-commit`, its answer quoted whole-scanned. Two ends are no such turn and keep main's
    roads: REFUSED, a continuation the limits or the vendor refused (a LimitStop keeps the limit road, any other
    fails and retries), and UNREAD, a resume whose built_past_fork could not read the branch (fails and retries).
    BUILT (no-commit-lands, 2026-12-21): the turn ran on a branch that holds its own build, so the hold's `built`
    is set, which run-vendor records as `no_commit_built` and the queue's end hands to the landing instead of
    parking (no_commit_landing). The hold itself is unchanged: every road that cannot hand it over parks it as today."""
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
    held.built = built is True
    return held


def no_commit_landing(run):
    """Whether RUN, an ended vendor record, is a no-commit hold its queue end hands to the landing (no-commit-lands,
    2026-12-21): a fresh turn that committed nothing on a branch that holds its own build (built_by_branch). Eight regatta PRs sat
    parked `no-commit` for days (2026-12-18..21), each a fix round or continuation whose builder found its build there
    and said so; nothing ever inspected the park, and queueing the branch's finish by hand was the right move every
    time: the landing's /finish runs its own check and review, so it needs no vendor evidence (prepare_handover)."""
    return (isinstance(run, dict) and run.get("outcome") == "held" and run.get("hold_code") == "no-commit"
            and run.get("no_commit_built") is True)


def no_commit_note(run):
    """The landing's note for a no_commit_landing RUN: its last turn committed nothing, and the answer as the hold
    quoted it (end_reason, already whole-scanned by no_commit; the queue's settle scans it again)."""
    reason = str(run.get("end_reason") or "")
    # run-vendor's end adds a snapshot line after the answer: cut that exact tail first, since an error it quotes would
    # otherwise end the greedy capture (which an answer holding quotes needs)
    tails = []
    if run.get("checkpoint_error"):
        tails.append("; snapshot unavailable: " + str(run["checkpoint_error"]))
    if isinstance(run.get("snapshot"), dict):
        import vendorcheckpoint
        with contextlib.suppress(KeyError, TypeError, ValueError):
            tails.append("; snapshot " + vendorcheckpoint.label(run["snapshot"]))
    for tail in tails:
        if reason.endswith(tail):
            reason = reason[:-len(tail)]
            break
    m = re.search(r'; answer: (".*")', reason)
    said = m.group(1) if m else '"[none]"'
    return "built past its fork; its last turn committed nothing, so the landing reviews it whole; answer: " + said


def built_past_fork(wt, base):
    """Whether the branch's net change since its fork from BASE holds a path outside the seed's (a brief, a
    blueprint): the build a retry resumes. Unreadable is None (falsy: the turn is told nothing), which no_commit
    reads as a failure to retry, never a no-commit hold."""
    import vendorlib as v
    with contextlib.suppress(v.Refused, OSError, subprocess.TimeoutExpired):
        return bool(v.git(wt, "diff", "--name-only", base + "...HEAD", "--", ".",
                          ":(exclude)docs/handoff", ":(exclude)docs/blueprints").strip())
    return None


def _tree_blob(wt: Union[str, Path], rev: str, path: str) -> Union[str, bool, None]:
    """Regular-file blob oid of PATH at REV, False for another tree entry type, None when absent."""
    import vendorlib as v
    out = v.git(wt, "ls-tree", "--full-tree", rev, "--", ":(literal)" + path)
    if not out:
        return None
    meta = out.splitlines()[0].partition("\t")[0].split()
    if len(meta) != 3:
        raise ValueError("unexpected ls-tree output")
    mode, kind, oid = meta
    if kind != "blob" or mode not in ("100644", "100755"):
        return False
    return oid


def _curated_prior_blob(wt: Union[str, Path], base: str, parent: str,
                        brief: str) -> Tuple[Union[str, bool, None], Optional[str], Optional[str]]:
    """Pre-curation (regular-file blob oid, active curated tip, the raw commit read) for BRIEF from landing-ready.json
    or `<branch>-raw`."""
    import vendorlib as v
    branch = v.git(wt, "branch", "--show-current")
    if not branch:
        return None, None, None
    gd = v.git(wt, "rev-parse", "--absolute-git-dir")
    rpath = Path(gd) / "claude" / "landing-ready.json"
    if rpath.is_symlink():
        raise ValueError("preparation receipt is a symlink")
    try:
        receipt = json.loads(rpath.read_text())
    except FileNotFoundError:
        receipt = _ABSENT
    except RecursionError as ex:
        raise ValueError("preparation receipt is too deep") from ex
    if receipt is not _ABSENT:
        if not isinstance(receipt, dict) or not isinstance(receipt.get("branch"), str) or not receipt["branch"]:
            raise ValueError("preparation receipt is invalid")
        if receipt["branch"] == branch:
            tip = receipt.get("tip")
            if not isinstance(tip, str) or not re.fullmatch(r"[0-9a-f]{40}", tip):
                raise ValueError("preparation receipt tip is invalid")
            anc = subprocess.run(
                ["git", "-c", "core.fsmonitor=false", "-C", str(wt), "merge-base", "--is-ancestor", tip, parent],
                capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120)
            if anc.returncode not in (0, 1):
                raise ValueError("merge-base failed for preparation receipt tip")
            if anc.returncode != 0:
                return None, None, None
            brief_path = receipt.get("brief_path")
            if brief_path is not None and not isinstance(brief_path, str):
                raise ValueError("preparation receipt brief_path is invalid")
            raw_older = receipt.get("older")
            if raw_older is not None:
                if not isinstance(raw_older, list) or not all(
                        isinstance(x, list) and len(x) == 2 and all(isinstance(y, str) for y in x)
                        for x in raw_older):
                    raise ValueError("preparation receipt older entries are invalid")
            if brief == brief_path:
                pin = receipt.get("brief_tip") or receipt.get("raw")
            elif brief in {x[0] for x in (raw_older or ())}:
                pin = receipt.get("older_tip") or receipt.get("brief_tip") or receipt.get("raw")
            else:
                return None, tip, None
            if not isinstance(pin, str) or not re.fullmatch(r"[0-9a-f]{40}", pin):
                raise ValueError("preparation receipt brief source pin is invalid")
            return _tree_blob(wt, pin, brief), tip, pin
    raw_lines = v.git(wt, "for-each-ref", "--format=%(objectname)", "refs/heads/" + branch + "-raw").splitlines()
    if raw_lines:
        raw_sha = raw_lines[0].strip()
        if raw_sha and v.git(wt, "rev-list", "-1", "%s..%s" % (base, raw_sha)).strip():
            return _tree_blob(wt, raw_sha, brief), None, raw_sha
    return None, None, None


def _own_commits(wt: Union[str, Path], base: str, tip: str) -> List[str]:
    """The branch's own commits in BASE..TIP, oldest first: no merge, no `Seed:`, none before a `Seeded-From:` seed."""
    import vendorlib as v
    own: List[str] = []
    for rec in v.git(wt, "log", "--reverse", "--first-parent", "--no-merges", "--format=%H%x1f%s%x1f%b%x1e",
                     base + ".." + tip).split("\x1e"):
        sha, _, said = rec.strip().partition("\x1f")
        if not sha:
            continue
        subject, _, body = said.partition("\x1f")
        if not subject.startswith("Seed: "):
            own.append(sha)
        elif re.search(r"(?m)^Seeded-From: \S+ [0-9a-f]{40}\s*$", body):
            own = []
    return own


def _built_since_brief(wt: Union[str, Path], base: str, tip: str, brief: str, net: Set[str],
                       curated: bool = True) -> bool:
    """Whether an own commit of BASE..TIP newer than BRIEF's last write there touched a path in NET. CURATED False
    reads TIP's own history alone, never the receipt or the backup."""
    import vendorlib as v
    own = _own_commits(wt, base, tip)
    wrote = _brief_wrote(wt, base, brief, net, tip, curated) if own else None
    if wrote:
        newer = set(v.git(wt, "rev-list", wrote + ".." + tip).split())
        own = [sha for sha in own if sha in newer]
    return _touched(wt, own, net)


def _touched(wt: Union[str, Path], own: List[str], net: Set[str]) -> bool:
    """Whether a commit of OWN touched a path in NET."""
    import vendorlib as v
    return bool(own) and bool(net & set(v.git(wt, "log", "--no-walk", "--no-renames", "--name-only", "--format=",
                                              *own).splitlines()))


def _unchanged_restore(wt: Union[str, Path], base: str, sha: str, subject: str, brief: str,
                       first_parents: Set[str], net: Set[str], curated: bool) -> Optional[Set[str]]:
    """Restore commit group SHAs when SHA in BASE..HEAD restores BRIEF matching pre-removal or curation history. A
    curated commit no longer says whether its code came after the brief, so there the raw history must say it did."""
    import vendorlib as v
    if not RESTORED_BRIEF_RE.search(subject):
        return None
    parents = v.git(wt, "rev-list", "--parents", "-n", "1", sha).split()[1:]
    if len(parents) != 1:
        return None
    cur_oid = _tree_blob(wt, sha, brief)
    if not isinstance(cur_oid, str):
        return None
    group = {sha}
    pre_parent = parents[0]
    while pre_parent in first_parents and _tree_blob(wt, pre_parent, brief) is not None:
        p_parents = v.git(wt, "rev-list", "--parents", "-n", "1", pre_parent).split()[1:]
        if len(p_parents) != 1:
            return None
        p_subject = v.git(wt, "-c", "log.showSignature=false", "log", "-1", "--format=%s", pre_parent)
        if not RESTORED_BRIEF_RE.search(p_subject):
            return None
        group.add(pre_parent)
        pre_parent = p_parents[0]
    if _tree_blob(wt, pre_parent, brief) is not None:
        return None
    curated_oid, active_tip, pin = _curated_prior_blob(wt, base, pre_parent, brief) if curated else (None, None, None)
    from_pin = False
    prev_rm = v.git(wt, "-c", "log.showSignature=false", "log", "-1", "-m", "--first-parent", "--no-renames",
                    "--format=%H", base + ".." + pre_parent, "--", ":(literal)" + brief).strip()
    if not prev_rm:
        prev_oid, from_pin = curated_oid, True
    else:
        rm_parents = v.git(wt, "rev-list", "--parents", "-n", "1", prev_rm).split()[1:]
        if not rm_parents:
            return None
        rm_p_subject = v.git(wt, "-c", "log.showSignature=false", "log", "-1", "--format=%s", rm_parents[0])
        if (active_tip is not None and prev_rm == active_tip) or rm_p_subject == CURATED_SEED_SUBJECT:
            prev_oid, from_pin = curated_oid, True
        else:
            prev_oid = _tree_blob(wt, rm_parents[0], brief)
    if not isinstance(prev_oid, str) or prev_oid != cur_oid:
        return None
    if from_pin and not (pin and _built_since_brief(wt, base, pin, brief, net, curated=False)):
        return None
    return group


def _brief_wrote(wt: Union[str, Path], base: str, brief: str, net: Set[str], tip: str = "HEAD",
                 curated: bool = True) -> Optional[str]:
    """Newest commit in BASE..TIP that wrote BRIEF for real, ignoring merges (their paths are main's), deletions,
    unchanged launcher restores, and the owner's answers with the questions they settle: a fire puts an answer into the
    brief itself (answer-road-redo S3), and neither makes it a later step's."""
    import answerspast
    import vendorlib as v
    first_parents = set(v.git(wt, "rev-list", "--first-parent", base + ".." + tip).split())
    log = v.git(wt, "-c", "log.showSignature=false", "log", "--no-merges", "--no-renames",
                "--format=%H%x1f%s%x1e", base + ".." + tip, "--", ":(literal)" + brief)
    skipped: Set[str] = set()
    settled: Set[str] = set()
    for rec in log.split("\x1e"):
        rec = rec.strip("\n")
        if not rec:
            continue
        sha, _, subject = rec.partition("\x1f")
        if sha in skipped:
            continue
        if _tree_blob(wt, sha, brief) is None:
            continue
        restored = _unchanged_restore(wt, base, sha, subject, brief, first_parents, net, curated)
        if restored:
            skipped.update(restored)
            continue
        answers = answerspast.answered(wt, sha, brief)
        settled |= answers
        if answers or (settled and answerspast.only_asks(wt, sha, brief, settled)):
            continue
        return sha
    return None


def built_by_branch(wt, base, brief=None):
    """Whether the branch's OWN commits built something its net change since BASE still holds: the proof a no-commit
    landing needs (no_commit_landing), stricter than built_past_fork, which counts whatever the branch carries. A build
    is a path outside docs/, TODO.md and the changelogs: a question, its answer, a routed brief, board feedback and a
    header recount are all commits there, by many writers, and none is a build; so a docs-only branch parks, as before.
    A `Seed:` commit is never a build either, and one made off another branch's tip (`Seeded-From:`, pickup seed
    --beside) starts the branch over: every commit before it is that branch's, held or landed by its own road. A merge's
    paths are main's. BRIEF, the run's brief from the worktree's root, asks whether the build answers it: only commits
    newer than the last one that wrote it count (a later step's brief over an earlier step's build is not built), bar
    a brief that ends on a fix round, whose build is the one it fixes, or a launcher restore whose restored blob matches
    the last version the branch held before removal (from git history or preparation backup, never by subject alone)
    and, after a preparation squashed the build, whose raw history holds code newer than the brief.
    Unreadable is None, never a build; a stop signal that lands here stays a stop."""
    import vendorlib as v
    try:
        net = set(v.git(wt, "diff", "--no-renames", "--name-only", base + "...HEAD", "--", ".", ":(exclude)docs",
                        ":(exclude)TODO.md", ":(exclude,glob)**/CHANGELOG.md").splitlines()) - {""}
        if not net:
            return False
        own = _own_commits(wt, base, "HEAD")
        if own and brief:
            import handover
            if not handover.any_fix_round(v.git(wt, "show", "HEAD:" + brief)):
                return _built_since_brief(wt, base, "HEAD", brief, net)
        return _touched(wt, own, net)
    except v.Refused as ex:
        if str(ex).startswith("launcher stopped by signal"):
            raise
        return None
    except (OSError, ValueError, subprocess.TimeoutExpired):
        # ValueError: a commit message whose bytes are not UTF-8 (written past git commit's repair) fails text=True's
        # decode; unreadable, so None: the hold parks as on main, never a failed turn retried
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


def _checked_lane(wt, tip, base, kind, head=None):
    """(base, road) of the lane read at WT's HEAD, which is TIP, or HEAD: the tip a claimed finish goes on at, TIP plus
    answer commits alone (answerspast's judge, asked again here; answer-road-redo S10)."""
    br = review_tool()
    if head and head != tip:
        why, unread = _load_source("handover_answers", str(HERE / "answerspast.py")).judge(wt, tip, head)
        if why:   # a read that failed here is a hand-back, never a verdict on the evidence
            raise (OSError if unread else ValueError)("vendor %s evidence: %s is not its tip plus answers alone (%s)" % (kind, str(head)[:9], why))
    primary = br.where(wt)[2]
    current = br.base_ref(wt, primary)
    base = base or br.git(wt, "rev-parse", current + "^{commit}")
    if (not re.fullmatch(r"[0-9a-f]{40}", str(base or ""))
            or br.git(wt, "rev-parse", "HEAD") != (head or tip)
            or not _on_main(br, wt, base, current)):
        raise ValueError("vendor %s evidence does not match its tip and main base" % kind)
    gate = br.core().tool("review-gate")
    if not gate:   # no planner here can ever judge it: a refusal, never a hand-back on every sweep
        raise ValueError("vendor %s evidence: no review-gate on this host to judge the %s lane"
                         % (kind, "docs" if kind == "docs_only" else "free"))
    planner = _load_source("handover_lane", str(gate))
    road = planner.lane(str(wt), base, full=True) if kind == "free" else planner.lane(str(wt), base)
    if road.get("warning"):   # the lane could not be read (a git failure, a workflow mid-write): hand it back
        raise OSError("vendor %s evidence: %s" % (kind, road["warning"]))
    return base, road


def docs_lane(wt, tip, base=None, head=None):
    """Pin the checked docs diff; the receiving owner rejudges it with its own restrictions, answers past TIP included
    where it names the HEAD they made."""
    base, road = _checked_lane(wt, tip, base, "docs_only", head)
    if road["build_loop"]:
        raise ValueError("vendor docs_only evidence no longer qualifies for the docs lane")
    return {"base": base, "tip": tip, "check": "green"}


def free_lane(wt, tip, base=None, head=None):
    """Pin the checked free diff (pipeline S2); the receiving owner rejudges that no gated path is touched (HEAD: as
    docs_lane's)."""
    base, road = _checked_lane(wt, tip, base, "free", head)
    if road.get("judge") or "judge" not in road:
        raise ValueError("vendor free evidence touches a gated path (%s)" % (road.get("judge") or "lane not read"))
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


def ended_split(br: object, wt: str, run: dict) -> "dict | None":
    """This run's own review record where it ended land-split (early-redesign S11), else None: the record says which
    road the hand-over takes, never the run's count of attempted rounds (an exit 6 can come before any is recorded)."""
    review = br.load(br.where(wt)[0])
    return review if (isinstance(review, dict) and run.get("session") and review.get("session") == run["session"]
                      and review.get("ended") and review.get("outcome") == br.LAND_SPLIT) else None


def split_shape(run: dict, review: dict, tip: str) -> "str | None":
    """Why a land-split record's fields cannot name a split and its green check, else None. Reads no repo: the queue
    asks it too. The check is the last recorded round's, or the run's own `land_split` {tip, check} on the tip it hands
    over, which a run with no recorded round owes, as one whose code moved after its last round (code_after_round)."""
    sp = review.get("split")
    if (not isinstance(sp, dict) or not re.fullmatch(r"[0-9a-f]{40,64}", str(sp.get("trailer") or ""))
            or not re.fullmatch(r"[0-9a-f]{40,64}", str(sp.get("hit") or ""))
            or not re.fullmatch(r"S[0-9]+", str(sp.get("step") or ""))
            or not isinstance(sp.get("doc"), str) or not sp["doc"]
            or not isinstance(sp.get("from"), list) or not sp["from"]
            or any(not isinstance(x, str) or not re.fullmatch(r"S[0-9]+", x) for x in sp["from"])
            or not isinstance(sp.get("session", ""), str)):
        return "vendor land-split review names no split"
    proof, rounds = run.get("land_split"), review["rounds"]
    if proof != {"tip": tip, "check": "green"} and (proof is not None or not rounds or rounds[-1].get("check") != "green"):
        return "vendor land-split run has no green check: neither its last round's nor one of its tip"
    return None


def code_after_round(br: object, wt: str, repo: str, run: dict, review: dict, tip: str) -> "str | None":
    """Why the last round's green check is not TIP's, else None: the branch's own code moved after that round, and the
    run carries no `land_split` check of TIP. Prose and the split's own doc set may follow it (the split's section, the
    stamp, a restored brief). For the sender alone, since a prepared branch's round tip may not be on the receiver."""
    rounds = review.get("rounds")
    if not rounds or run.get("land_split") is not None:
        return None
    at = str(rounds[-1].get("tip") or "")
    moved = br.own_moved_paths(wt, br.base_ref(wt, repo), at, tip) if at else None
    if moved is None:
        return "vendor land-split run has no green check of its tip: what moved since its last round does not read"
    own = br.split_set(wt, review["split"]["doc"])
    code = [x for x in moved if x not in own and not br.PROSE_RE.search(x)]
    return ("vendor land-split run has no green check of its tip: %s moved after its last round" % ", ".join(code[:3])
            if code else None)


def split_stands(wt: str, branch: str, tip: str, run: dict, review: dict) -> "str | None":
    """Why the split REVIEW ended on is not the one that stands for BRANCH at TIP, else None: read afresh on the send
    and on the receipt, from origin where the end proved it there (build-review's split_strict), else from this clone.
    Origin must hold TIP and, on the round ref, the record's own trailer: over the open split-road hit it answers, and
    under nothing but notes and the landing's own loop, whose finish a requeue claims again with this same evidence, or an
    attended loop's that ran after the split: unarmed rounds, a clean end, an attended stop and its go-on (which answers an armed attended round
    before it), and a first trip that went on by rule. The committed section at TIP must say the
    same; HEAD may be an older copy, which the landing moves only once this is taken. Moves no branch or tracking ref;
    OriginUnread where origin or its objects do not read."""
    br, sp, ref = review_tool(), review["split"], None
    strict, err = br.split_strict(wt, branch, {"agent": run["agent"]}, "build")
    if err:
        raise OriginUnread("vendor land-split evidence: %s" % err)
    if strict:
        held, ref = br.origin_holds(wt, branch, "refs/heads/" + branch), br.origin_holds(wt, branch)
        if held is None or ref is None:
            raise OriginUnread("vendor land-split evidence: origin did not answer for %s" % branch)
        if held != tip:
            return "vendor land-split evidence: origin's %s is at %s, not the tip handed over" % (branch, held[:9] or "nothing")
        for sha, spec in ((ref, "+%s:%s" % (br.round_ref(branch), br.ORIGIN_PREFIX + branch)), (tip, "refs/heads/" + branch)):
            if sha and br.git(wt, "cat-file", "-e", sha + "^{commit}") is None:
                br.net(wt, "fetch", "--quiet", "--no-tags", "--no-write-fetch-head", "--refmap=", "origin", spec)
    else:
        ref = br.ref_tip(wt, br.round_ref(branch))
    ts = br.trailers(wt, ref)
    if ts is None or br.git(wt, "cat-file", "-e", tip + "^{commit}") is None:
        raise OriginUnread("vendor land-split evidence: the round ref or the tip of %s does not read here" % branch)
    cut = next((i for i, t in enumerate(ts) if t["sha"] == sp["trailer"]), None)
    t = ts[cut] if cut is not None else {}
    agent, writer = t.get("agent"), sp.get("session") or run["session"]
    if (t.get("kind") != "split" or t.get("session") != writer
            or (agent not in br.VENDORS if agent else writer != run["session"])
            or any(t.get(k) != sp[k] for k in ("hit", "step")) or br.unquote(str(t.get("doc") or "")) != sp["doc"]
            or str(t.get("from") or "").split(",") != sp["from"]):
        return "vendor land-split evidence: the round ref does not hold the split it names"
    own = [x for x in ts[cut + 1:] if x["kind"] in ("round", "clean", "stop", "continue") and x.get("source") in br.NO_BUILD_END]
    ruled = {x.get("hit"): x for x in ts[cut + 1:] if x["kind"] == "continue" and x.get("by") == "rule"}
    went_on = {br.hit_id(x) for x in own if x.get("road") == "continue"} & set(ruled)   # D11-B: a first trip and its continue
    word = max((i for i, x in enumerate(ts) if i > cut and x in own and x.get("by") == "user"), default=cut)
    went_on |= {br.hit_id(x) for x in ts[cut + 1:word] if x.get("source") == br.ATTENDED and x.get("armed")}
    later = next((x for x in ts[cut + 1:] if x["kind"] not in br.SPLIT_NOTES
                  and not (x in own and (not x.get("armed") or br.hit_id(x) in went_on))
                  and not (x["kind"] == "continue" and ruled.get(x.get("hit")) is x and x.get("hit") in went_on)), None)
    if later:
        return "vendor land-split evidence: a newer %s stands over its split on the round ref" % later["kind"]
    hit = br.split_armed_round(ts[:cut])
    if not hit or br.hit_id(hit) != sp["hit"] or br.open_rounds(ts[:cut])[-1] is not hit:
        return "vendor land-split evidence: its split answers no open hit on the split road"
    sec = br.committed_split(wt, branch, hit, sp["doc"], tip)
    if not sec or any(sec[k] != sp[k] for k in ("doc", "step", "from")):
        return "vendor land-split evidence: %s at the tip holds no section of this split" % sp["doc"]
    return None


def land_shape(run: dict, tip: str) -> "str | None":
    """Why a vendor `land_as_is` run record's fields cannot name a standing Redesign? C land, else None. Reads no repo:
    the queue's `finish_bad` asks it too. Rejects park lands, legacy lands and pilot `completion=` claims."""
    if run.get("review_mode") != "land_as_is" or run.get("road") != "land" or run.get("population") != "answered":
        return "vendor land_as_is run lacks its land road markers"
    if run.get("turns", 0) != 0 or run.get("rounds", 0) != 0:
        return "vendor land_as_is run must record zero turns and zero review rounds"
    sl = run.get("standing_land")
    if not isinstance(sl, dict) or sl.get("by") or "completion" in sl:
        return "vendor land_as_is run names no valid standing land"
    sess = str(sl.get("session") or "")
    if not sess or sess == "-" or any(ch.isspace() for ch in sess) or run.get("land_session") != sess:
        return "vendor land_as_is run lacks a matching land_session"
    if (sl.get("pick") != "C" or not isinstance(sl.get("doc"), str) or not sl["doc"]
            or not re.fullmatch(r"D[0-9]+", str(sl.get("item") or ""))
            or not isinstance(sl.get("work"), str) or not sl["work"]
            or sl.get("tip") != tip
            or not all(re.fullmatch(r"[0-9a-f]{40,64}", str(sl.get(k) or ""))
                       for k in ("trailer", "hit", "answer", "tip", "brief_blob"))):
        return "vendor land_as_is run carries an invalid standing_land record"
    brief = str(sl.get("brief") or "")
    bpath, sep, bblob = brief.rpartition("@")
    if not sep or not bpath or bblob != sl["brief_blob"] or not isinstance(sl.get("brief_path"), str) or not sl["brief_path"]:
        return "vendor land_as_is run carries an invalid brief binding"
    sbrief = str(sl.get("stamped_brief", brief))
    spath, ssep, sblob = sbrief.rpartition("@")
    if not ssep or spath != bpath or not re.fullmatch(r"[0-9a-f]{40,64}", sblob):
        return "vendor land_as_is run carries an invalid stamped_brief binding"
    return None


def _land_git(wt: str, *args: str, ok: tuple = (0,)) -> subprocess.CompletedProcess:
    """A land-evidence read whose failure must defer handover, never save a rejection receipt."""
    try:
        r = subprocess.run(["git", "-C", str(wt), *args], capture_output=True, text=True, errors="replace",
                           stdin=subprocess.DEVNULL, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as ex:
        raise OriginUnread("vendor land_as_is evidence: git %s did not read (%s)" % (args[0], ex)) from ex
    if r.returncode not in ok:
        raise OriginUnread("vendor land_as_is evidence: git %s did not read (exit %s)" % (args[0], r.returncode))
    return r


def _land_ancestor(wt: str, a: str, b: str) -> bool:
    return _land_git(wt, "merge-base", "--is-ancestor", a, b, ok=(0, 1)).returncode == 0


def _under_own_landing(br: object, ts: list) -> list:
    """TS up to its land where only the landing's own loop stands over it: notes, and unarmed rounds and loop ends whose
    source is a finish's. A requeued finish claims again with the same evidence, as over a split (split_stands)."""
    n = len(ts)
    while n and (ts[n - 1]["kind"] in br.SPLIT_NOTES
                 or (ts[n - 1]["kind"] in ("round", "clean", "stop", "continue")
                     and ts[n - 1].get("source") in br.NO_BUILD_END and not ts[n - 1].get("armed"))):
        n -= 1
    return ts[:n] if n and ts[n - 1]["kind"] == "land" else ts


def _land_ref_trailers(br: object, wt: str, branch: str, tip: str, run: dict, origin: bool) -> "tuple[list | None, str | None]":
    """Read origin (or local) branch + round refs for `land_stands`; raises OriginUnread on unreadable origin/objects."""
    strict, err = br.split_strict(wt, branch, {"agent": run.get("agent")}, "build")
    if err:
        raise OriginUnread("vendor land_as_is evidence: %s" % err)
    tips = []
    if origin and strict:
        held, ref = br.origin_holds(wt, branch, "refs/heads/" + branch), br.origin_holds(wt, branch)
        if held is None or ref is None:
            raise OriginUnread("vendor land_as_is evidence: origin did not answer for %s" % branch)
        if held != tip:
            return None, "vendor land_as_is evidence: origin's %s is at %s, not the landed tip %s" % (
                branch, held[:9] or "nothing", tip[:9])
        if not ref:
            return None, "vendor land_as_is evidence: origin lacks %s for %s" % (br.round_ref(branch), branch)
        for sha, spec in ((ref, br.round_ref(branch)),
                          (tip, "refs/heads/" + branch)):
            if sha and br.git(wt, "cat-file", "-e", sha + "^{commit}") is None:
                rc, ferr = br.net(wt, "fetch", "--quiet", "--no-tags", "--no-write-fetch-head", "--refmap=", "origin", spec)
                if rc:
                    raise OriginUnread("vendor land_as_is evidence: could not fetch %s (%s)" % (sha[:9], br.last_line(ferr)))
        # The origin pair must stand on its own; an unpublished local land cannot complete it.
        remote_ts = br.trailers(wt, ref)
        if remote_ts is None:
            raise OriginUnread("vendor land_as_is evidence: origin's round history does not read")
        remote_land = br.standing_land(_under_own_landing(br, remote_ts))
        if not remote_land or (remote_land["trailer"], remote_land["tip"]) != (
                (run.get("standing_land") or {}).get("trailer"), tip):
            return None, "vendor land_as_is evidence: origin's round ref does not hold the standing land it names"
        tips.append(ref)
    elif not strict:
        held = br.ref_tip(wt, "refs/heads/" + branch)
        if held is None:
            raise OriginUnread("vendor land_as_is evidence: local branch %s does not read" % branch)
        if held != tip:
            return None, "vendor land_as_is evidence: local %s is at %s, not the landed tip %s" % (
                branch, held[:9] or "nothing", tip[:9])
    refs = [br.round_ref(branch)] + ([br.ORIGIN_PREFIX + branch] if strict else [])
    for name in refs:
        value = br.ref_tip(wt, name)
        if value is None:
            raise OriginUnread("vendor land_as_is evidence: %s does not read" % name)
        if value and value not in tips:
            tips.append(value)
    if not tips:
        return None, "vendor land_as_is evidence: no round ref for %s" % branch
    ref = tips[0]
    for other in tips[1:]:
        if _land_ancestor(wt, ref, other):
            ref = other
        elif not _land_ancestor(wt, other, ref):
            if origin and strict:   # origin's own pair stood: this clone's refs are behind it, and another host can land it
                raise OriginUnread("vendor land_as_is evidence: this clone's round refs for %s diverged from origin's" % branch)
            return None, "vendor land_as_is evidence: local, cached and origin round refs for %s diverged" % branch
    ts = br.trailers(wt, ref)
    if ts is None or br.git(wt, "cat-file", "-e", tip + "^{commit}") is None:
        raise OriginUnread("vendor land_as_is evidence: the round ref or landed tip of %s does not read here" % branch)
    return ts, None


def land_stands(wt: str, branch: str, tip: str, run: dict, origin: bool = True) -> "str | None":
    """Why the Redesign? C land in RUN does not stand for BRANCH at TIP, else None (answer-road-redo S7 / Case 3):
    read back both refs from origin (when ORIGIN and remote origin apply), verify same branch tip, intent/committed
    brief at TIP and TIP^ (ignoring uncommitted brief edits), validated owner C answer and provenance in `land["doc"]`
    at TIP^ and TIP, open ask-road hit before the trailer, latest applicable decision with no newer round/restart/open
    stop, and reject park lands, legacy lands, stale receipts and pilot `completion=` claims. Moves no branch or
    tracking ref; raises OriginUnread on unreadable origin."""
    br, sl = review_tool(), run.get("standing_land") or {}
    try:
        ts, err = _land_ref_trailers(br, wt, branch, tip, run, origin)
    except OriginUnread:
        raise
    except (OSError, subprocess.TimeoutExpired) as ex:
        raise OriginUnread("vendor land_as_is evidence: round history did not read (%s)" % ex) from ex
    if err:
        return err
    ts = _under_own_landing(br, ts)
    if br.open_stops(ts):
        return "vendor land_as_is evidence: an open stop stands on the round ref"
    last = next((t for t in reversed(ts) if t["kind"] not in br.SPLIT_NOTES), None)
    if not last:
        return "vendor land_as_is evidence: the round ref holds no land decision"
    if last.get("kind") != "land":
        return "vendor land_as_is evidence: a newer %s stands over the land on the round ref" % last["kind"]
    land = br._vendor_land_trailer(last)
    if not land:
        if last.get("by") == "park":
            return "vendor land_as_is evidence: a park land confers no handover right"
        if "completion" in last:
            return "vendor land_as_is evidence: an unfinished pilot claim confers no handover right"
        return "vendor land_as_is evidence: a legacy or invalid land trailer confers no handover right"
    expected_stamped = sl.get("stamped_brief", sl.get("brief"))
    if (any(land[k] != sl.get(k) for k in ("trailer", "session", "hit", "doc", "item", "pick", "answer", "brief",
                                           "brief_path", "brief_blob", "work"))
            or land["tip"] != tip or land["stamped_brief"] != expected_stamped
            or (run.get("land_session") and run.get("land_session") != land["session"])):
        return "vendor land_as_is evidence: the round ref does not hold the standing land it names"
    cut = next((i for i, t in enumerate(ts) if t["sha"] == land["trailer"]), None)
    hit = br.armed_round(ts[:cut]) if cut is not None else None
    if not hit or br.hit_id(hit) != land["hit"] or br.hit_road(hit, ts[:cut]) != "ask" or hit.get("work") != land["work"]:
        return "vendor land_as_is evidence: the land answers no matching open Redesign? hit"
    parents = _land_git(wt, "rev-list", "--parents", "-n", "1", tip).stdout.split()
    if len(parents) < 2:
        return "vendor land_as_is evidence: the landed tip has no parent commit"
    parent = parents[1]
    _land_git(wt, "cat-file", "-e", land["answer"] + "^{commit}")
    if not _land_ancestor(wt, land["answer"], parent):
        return "vendor land_as_is evidence: the recorded answer commit is not in the landed tip's history"
    for check_ref in (parent, tip):
        unread = []
        try:
            res = br.redesign_copy(wt, branch, land["hit"], check_ref, unread=unread)
        except (OSError, subprocess.TimeoutExpired) as ex:
            raise OriginUnread("vendor land_as_is evidence: committed answer did not read at %s (%s)" % (
                check_ref[:9], ex)) from ex
        if res is None or unread:
            raise OriginUnread("vendor land_as_is evidence: %s did not read at %s%s" % (
                land["doc"], check_ref[:9], ": " + "; ".join(unread) if unread else ""))
        word, rel, iid, said = res
        if (word, rel, iid) != ("land", land["doc"], land["item"]):
            return "vendor land_as_is evidence: %s at %s holds no validated owner Redesign? C answer (%s %s)" % (
                land["doc"], check_ref[:9], land["item"], word or "unvalidated")
        try:
            wrote, _, _, writer_why, _ = br.answer_writer(wt, land["doc"], branch, land["hit"], said, ref=check_ref)
        except (OSError, subprocess.TimeoutExpired) as ex:
            raise OriginUnread("vendor land_as_is evidence: answer provenance did not read at %s (%s)" % (
                check_ref[:9], ex)) from ex
        if wrote is None:
            raise OriginUnread("vendor land_as_is evidence: answer provenance did not read at %s (%s)" % (
                check_ref[:9], writer_why))
        if wrote != land["answer"]:
            return "vendor land_as_is evidence: %s at %s was not written by the recorded answer commit %s" % (
                land["doc"], check_ref[:9], land["answer"][:9])
    try:
        brel, bblob, _ = br.committed_brief(wt, branch, tip)
        orel, oblob, otext = br.committed_brief(wt, branch, parent)
    except (br.BriefUnread, OSError, subprocess.TimeoutExpired) as ex:
        raise OriginUnread("vendor land_as_is evidence: committed brief did not read (%s)" % ex) from ex
    except ValueError as ex:
        return "vendor land_as_is evidence: %s" % ex
    if not brel or not bblob or not orel or not oblob:
        return "vendor land_as_is evidence: the landed tip or its parent lacks the committed brief"
    if ((orel, oblob) != (land["brief_path"], land["brief_blob"])
            or "%s@%s" % (br.quote(brel, safe="/._-"), bblob) != land["stamped_brief"]
            or br.work_of(otext) != land["work"]):
        return "vendor land_as_is evidence: the committed brief or intent at the tip does not match the standing land"
    return None


def _strip_gate_item_text(row):
    """A review-gate line for transport without its findings' words, in `items` and `pairs` alike (R7; usage-report's copy)."""
    out = row
    for field, words in (("items", ("claim", "members")), ("pairs", ("a", "b"))):
        rows = row.get(field) if isinstance(row, dict) else None
        if isinstance(rows, list) and any(isinstance(r, dict) and any(w in r for w in words) for r in rows):
            out = dict(out, **{field: [{k: v for k, v in r.items() if k not in words} if isinstance(r, dict) else r
                                       for r in rows]})
    return out


def collect(wt, run, origin=True):
    br = review_tool()
    rec_path, _, repo_root = br.where(wt)
    project = Path(repo_root).name
    review = br.load(rec_path)
    gates = [_strip_gate_item_text(r)
             for r in br.jsonl(Path(os.environ.get("REVIEW_GATE_LOG") or br.log_path().parent / "review-gate.jsonl"))
             if r.get("branch") == run["branch"] and r.get("project") == project
             and r.get("phase", "finish") == "build" and (br.epoch(r.get("ts")) or 0) >= run["started"]]
    if run.get("review_mode") == "land_as_is":
        # Reconstruct from origin's Build-review: land pair alone (identical in a fresh clone); ignore any stale local
        # build-review.json, review-gate.jsonl or preparation receipt so /finish runs its own independent landing review.
        review, gates = None, []
    elif (run.get("review_mode") == "finish_only" or (review is None and not gates)) and _brief_finish_only(
            wt, run, run.get("branch"), run.get("tip")):
        run = dict(run, review_mode="finish_only")
        review, gates = None, []
    split = None if run.get("review_mode") == "land_as_is" else ended_split(br, wt, run)
    if split and not split.get("rounds"):
        # a trip refused before its round was recorded, or a split a dead run published: the gate rows show attempts,
        # which are no evidence; with a recorded round the review and its rows go as any build's
        run, gates = dict(run, review_mode="land_split"), []
    if (run.get("review_mode") in ("docs_only", "free") and isinstance(review, dict)
            and review.get("session") != run.get("session")):
        # Reused worktrees can retain another session's loop. Validate this run's
        # docs/free exception before excluding it; current-run review and gate rows stay.
        why = bad({"run": run, "review": None, "gates": []}, run["branch"], run["tip"], project, wt=wt)
        if why:
            raise ValueError(why)
        review = None
    data = {"run": run, "review": review, "gates": gates}
    receipt = review.get("preparation") if isinstance(review, dict) else None
    if receipt:
        data["intent_bundle"] = preparation_tool().intent_bundle(wt, receipt)
    why = bad(data, run["branch"], run["tip"], project, wt=wt, origin=origin)
    if not why and split:
        why = code_after_round(br, wt, repo_root, run, review, run["tip"])
    if why:
        raise ValueError(why)
    return data


def bad(data, branch, tip, project=None, wt=None, origin=True, head=None):
    """Why DATA does not bear out BRANCH at TIP, else None. WT: the worktree at the tip, for what only a repo can say, or
    at HEAD, TIP plus answer commits (a docs-only or free lane is read there; a land-split's origin must still be at TIP).
    ORIGIN False leaves a split's origin unread, for a caller that asks what else would hold (dispatch's ask judge)."""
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
    free_road = (isinstance(run, dict) and run.get("review_mode") == "free"
                 and run.get("road") == "free" and run.get("shape") == "free"
                 and run.get("population") == "hash"
                 and review is None and gates == [])
    land_as_is = (isinstance(run, dict) and run.get("review_mode") == "land_as_is"
                  and review is None and gates == [])
    if not (finish_only or docs_only or free_road or land_as_is) and (not isinstance(run, dict) or not isinstance(review, dict)
                                                                      or not isinstance(gates, list)):
        return "vendor evidence lacks its run, review or gate rows"
    rows = (run,) if finish_only or docs_only or free_road or land_as_is else (run, review)
    if any(type(r.get("ended")) not in (int, float) or r["ended"] <= 0 for r in rows):
        return "vendor evidence has no numeric end times"
    run_proj = Path(str(run.get("repo") or "")).name
    if (run.get("mode") != "vendor" or run.get("agent") not in ("antigravity", "codex")
            or not run.get("session") or not run.get("ended") or run.get("outcome") != "clean"
            or run.get("branch") != branch or run.get("tip") != tip
            or not run_proj or (project and run_proj != project)):
        return "vendor run does not match the finish's clean tip"
    if land_as_is:
        if head and head != tip:
            return "vendor land_as_is evidence requires the exact landed tip"
        return land_shape(run, tip) or (land_stands(wt, branch, tip, run, origin=origin) if wt is not None else None)
    if finish_only:
        if wt is not None and not _brief_finish_only(wt, run, branch, tip):
            return "vendor finish_only run has no Review: finish only brief at its tip"
        return None
    if docs_only or free_road:
        kind = "docs_only" if docs_only else "free"
        proof = run.get("docs_lane" if docs_only else "free_lane")
        if (not isinstance(proof, dict) or set(proof) != {"base", "tip", "check"}
                or not re.fullmatch(r"[0-9a-f]{40}", str(proof.get("base") or ""))
                or not re.fullmatch(r"[0-9a-f]{40}", str(proof.get("tip") or ""))
                or proof.get("tip") != tip or proof.get("check") != "green"):
            return "vendor %s run lacks its checked %s-lane evidence" % (kind, "docs" if docs_only else "free")
        if wt is not None:
            try:
                (docs_lane if docs_only else free_lane)(wt, tip, proof["base"], head)
            except OSError:
                raise   # could not read main here: hand it back, never a verdict on the evidence
            except (Exception, SystemExit) as ex:
                return "vendor %s evidence refused: %s" % (kind, ex)
        return None
    split = review.get("outcome") == "land-split"
    no_round = split and review.get("rounds") == [] and run.get("review_mode") == "land_split"
    if not no_round and (not isinstance(review.get("rounds"), list) or not review["rounds"] or any(
            not isinstance(r, dict) for r in review["rounds"]) or run.get("review_mode") == "land_split"):
        return "vendor evidence has no review rounds"
    expected_proj = project or run_proj
    if (review.get("session") != run["session"] or review.get("branch") != branch
            or review.get("tip") != tip or not review.get("ended") or not (split or review.get("outcome") == "clean")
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
    if no_round and gates:
        return "vendor land-split run with no recorded round carries gate rows"
    if not (gates or no_round) or any(not isinstance(r, dict) or r.get("branch") != branch
                        or r.get("project") != expected_proj or r.get("phase") != "build"
                        or not re.fullmatch(r"[0-9a-f]{40}", str(r.get("head") or ""))
                        or br.epoch(r.get("ts")) is None for r in gates):
        return "vendor gate rows do not match their build"
    if split:
        return split_shape(run, review, tip) or (split_stands(wt, branch, tip, run, review) if wt is not None and origin else None)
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


# a held row's keys: those of the run record a held rate is read by, never its free words (`last_answer`, `result`), which
# no scan read; `why` is scanned
HELD_KEYS = ("mode", "cli", "agent", "started", "ended", "hold_code", "failure_code", "preflight")   # a fenced row's too
HELD_NAMED = ("repo", "branch", "topic", "brief", "brief_blob", "brief_class", "session", "arm", "model", "effort", "review_mode", "turns",
              "rounds", "cost", "exit", "tip", "shape", "population", "road")
HELD_WHY_MAX = 3000   # over the longest hold's words (a blocked result's 2,000, then the D-item it waits on) and its note


def lost_row(ex: "BaseException | None" = None) -> None:
    """Say on stdout that EX lost a held row (None: only flush what a judge said there). A stdout that takes nothing, a
    full disk's, is left on /dev/null: Python's flush at exit would else change the run's exit code and last stderr line."""
    try:
        if ex is not None:
            print("== vendor end: the held row was not written: %s" % " ".join(str(ex).split()))
        sys.stdout.flush()
    except (OSError, ValueError):
        with contextlib.suppress(OSError, ValueError):
            null = os.open(os.devnull, os.O_WRONLY)
            os.dup2(null, 1)
            os.close(null)


def held_fenced(repo: str, branch: str, origin: str, wt: "str | None" = None) -> bool:
    """Whether a held row must withhold its names: vendor-builds.jsonl sits outside every scope's fence. Fails closed."""
    import vendorlib as v
    reg, torn = v.common.read_registry()
    # a start's record may carry no branch: the tree's own then, as the fence reads it
    branch = branch or (v.git(wt, "branch", "--show-current") if wt else "")
    topic = v.common.branch_topic(branch) if wt else None
    # no registry, or a guarded list that does not read (vendor_wall), judges no repo open
    return bool(torn or reg is None or v.buildercoin.vendor_wall(repo, False) or origin or os.environ.get("DISPATCH_ORIGIN_MARK") or v.common.fenced_scopes(repo, reg or {})
                or holdcode.branch_scope(branch) or (topic and v.origin_reviewed(wt, topic)))


def append_held(path: Path, row: dict, once: str) -> None:
    """Append ROW; with ONCE, the key that says which build of the branch it is (`brief`, or an import's `tip`), not where
    the newest row of its repo and branch is held for the same build and `why`: the queue claims a refused build again,
    and that is one refused build. A fix round or a requeue writes on in the same brief file, so any change of the
    brief is a new row, as a changed `why` is. A fenced row names nothing, so its repeats stay."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+", encoding="utf-8") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        if once and row.get("branch"):
            f.seek(0)
            for line in reversed(f.read().splitlines()):
                try:
                    old = json.loads(line)
                except ValueError:
                    continue
                if isinstance(old, dict) and all(old.get(k) == row.get(k) for k in ("repo", "branch")):
                    if old.get("outcome") == "held" and all(old.get(k) == row.get(k) for k in ("why", "brief_blob", once)):
                        return
                    break
        f.write(json.dumps(row, sort_keys=True) + "\n")


def held_row(run: dict, why: str, origin: str = "", once: str = "", wt: "str | None" = None) -> None:
    """One vendor-builds.jsonl row for a build that stopped held or was refused, in the log folder of the user that says
    so: the run record's own keys with `outcome` `held` and `why`; a fenced repo's, branch's or origin's keeps no name and
    no words. A row with no `outcome` reads as clean. WT, for a build refused before its fence passed: its tree is read for an
    origin's mark too. ONCE: append_held's. A record alone: a failure is one log line and
    never changes the caller's end. Nothing goes to stderr, whose last line is the pre-flight's verdict to dispatch."""
    try:
        with contextlib.redirect_stderr(sys.stdout):
            fenced = held_fenced(run["repo"], run["branch"], origin, wt)
            row = {k: run[k] for k in HELD_KEYS + (() if fenced else HELD_NAMED) if k in run}
            why = ("[withheld: a fenced repo, branch or origin]" if fenced
                   else holdcode.park_why(why, "[withheld]", limit=HELD_WHY_MAX))
            append_held(review_tool().log_path().parent / "vendor-builds.jsonl", dict(row, outcome="held", why=why), once)
        lost_row()
    except Exception as ex:   # cq: broad-except a lost row must not lose the run's end or its verdict
        lost_row(ex)


def refused_import_row(data: object, wt: str, branch: str, tip: str, why: str) -> None:
    """The held row of a finish whose evidence receive() refused. The evidence is what was refused, so the names are this
    host's own and only keys of a known form are taken from it. Never raises: receive()'s own refusal must stand."""
    run = data.get("run") if isinstance(data, dict) else None
    run = run if isinstance(run, dict) else {}
    try:
        repo = str(review_tool().where(wt)[2])
    except (Exception, SystemExit) as ex:   # cq: broad-except where() exits on a git that fails; the finish is refused all the same
        lost_row(ex)
        return
    row = {"mode": "vendor", "repo": repo, "branch": branch, "tip": tip}
    if run.get("agent") in ("antigravity", "codex"):
        row["agent"] = run["agent"]
    row.update({k: run[k] for k in ("started", "ended") if type(run.get(k)) in (int, float)})
    if re.fullmatch(r"[\w-]{1,80}", str(run.get("session") or "")):
        row["session"] = str(run["session"])
    held_row(row, "vendor evidence refused: " + why, once="tip", wt=wt)


def receive(data, wt, branch, tip, head=None):
    """Import a claimed finish's vendor evidence, handed at TIP; HEAD: the worktree's tip where answer commits alone moved
    it past that (answer-road-redo S10). Evidence refused (ValueError) leaves a held row; a hand-back (OSError)
    judged nothing and leaves none, nor does a log here that does not read once the evidence was taken."""
    try:
        judge_evidence(data, wt, branch, tip, head)
    except ValueError as ex:
        refused_import_row(data, wt, branch, tip, str(ex))
        raise
    br = review_tool()
    folder = br.log_path().parent
    # Keep the source host's paths and findings for comparison; covers falls
    # back to the durable log in this new worktree, never overwrites its loop.
    append_once(folder / "vendor-builds.jsonl", [data["run"]])
    if data.get("review") is not None:
        append_once(br.log_path(), [data["review"]])
    if data.get("gates"):
        append_once(Path(os.environ.get("REVIEW_GATE_LOG") or folder / "review-gate.jsonl"), data["gates"])


def judge_evidence(data: dict, wt: str, branch: str, tip: str, head: Optional[str] = None) -> None:
    """Refuse (ValueError) evidence that does not bear out the handed tip, and import its prepared intent."""
    br = review_tool()
    project = Path(br.where(wt)[2]).name
    why = bad(data, branch, tip, project, wt=wt, head=head)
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


def keep_principal_record(run):
    """A principal-worker run whose hand-over is declined still leaves its record in vendor-builds.jsonl, beside
    build-review's log, so the typed /finish the decline asks for quotes its pre-mortem and Receipt from
    `last_answer` (the finish skill's principal step); a claimed hand-over's `receive` appends the same row."""
    if run.get("brief_class") != "principal-worker":
        return
    try:
        append_once(review_tool().log_path().parent / "vendor-builds.jsonl", [run])
    except Exception as ex:  # cq: broad-except a record kept for the report must never turn a decline into a traceback
        if str(ex).startswith("launcher stopped by signal"):
            raise
        print("== vendor hand-over: the principal run record was not kept (%s: %s)" % (type(ex).__name__, ex))


def _origin_has_tip(wt, run, v, split=False):
    """Return (origin_has_tip, err_msg) using workflow forge config and origin ls-remote. SPLIT, a land-split hand-over:
    an origin that does not answer raises OriginUnread, no refusal to write on the record."""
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
    if split:
        br = review_tool()
        held = br.origin_holds(wt, run["branch"], "refs/heads/" + run["branch"])
        if held is None:
            raise OriginUnread("origin did not answer for this build tip")
        return held == run["tip"], None if held == run["tip"] else "origin does not hold this build tip"
    try:
        ls = v.git(wt, "ls-remote", "--exit-code", "origin", "refs/heads/" + run["branch"]).split()
        if not ls or ls[0] != run["tip"]:
            return False, "origin does not hold this build tip"
        return True, None
    except (OSError, subprocess.SubprocessError) as ex:
        return False, "origin could not vouch for this build tip (%s)" % type(ex).__name__


def pending_text(data: object) -> str:
    """Every string in DATA on lines of its own, for the fence: JSON's escapes put a letter before a line's first word,
    and a credential or a short scope name there is then not seen."""
    if isinstance(data, dict):
        return "\n".join(pending_text(x) for x in data.values())
    if isinstance(data, list):
        return "\n".join(pending_text(x) for x in data)
    return data if isinstance(data, str) else ""


def pending_step(data: object, branch: str, tip: str) -> dict:
    """Validate the queue's continuation before using any of its text or paths."""
    if (not isinstance(data, dict) or data.get("branch") != branch or data.get("tip") != tip
            or not re.fullmatch(r"[0-9a-f]{40}", str(tip))):
        raise ValueError("pending build does not match this branch and check")
    topic = re.sub(r"^\d{4}-\d{2}-\d{2}-", "", branch.rsplit("/", 1)[-1])
    result = data.get("result")
    if (not re.fullmatch(r"docs/handoff/\d{4}-\d{2}-\d{2}-%s\.md" % re.escape(topic), str(data.get("brief")))
            or not re.fullmatch(r"[0-9a-f]{40}", str(data.get("blob")))
            or not isinstance(data.get("work"), str) or not isinstance(data.get("intent"), str) or not data["intent"] or not isinstance(data.get("last_answer"), str)
            or not data["last_answer"].strip() or not isinstance(result, dict) or result.get("outcome") != "done"
            or not re.fullmatch(r"[0-9a-f]{40}", str(result.get("tip")))
            or data.get("shape") not in ("free", "loop") or len(json.dumps(data).encode()) > MAX_BYTES):
        raise ValueError("pending build lacks its brief or completed builder reply")
    return data


def pending_files(folder: str, branch: str, tip: str, wt: str) -> None:
    """Read the claimed entry on stdin. Keep the reply off launchd's environment and command lines. With no FOLDER only the
    preparation is recovered: a Claude run of the step reads its brief from the branch."""
    for line in reversed(sys.stdin.read().splitlines()):
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict) and entry.get("branch") == branch and entry.get("vendor_pending_tip") == tip:
            step = pending_step(entry.get("vendor_pending_context"), branch, tip)
            recovery = step.pop("recovery", None)
            if recovery and not preparation_tool().adopt_intent(wt, pending_tip=tip, recovery=recovery):
                raise ValueError("could not recover the pending preparation")
            if not folder:
                return
            (Path(folder) / "brief.md").write_text(step["intent"])
            record = dict(vendor_pending_context=step, vendor_pending_tip=tip, brief=step["brief"])
            (Path(folder) / "record").write_text(json.dumps(record))
            return
    raise ValueError("no pending build in the current claim")


def pending_reply_matches(run: dict) -> bool:
    """A check-only resume must hand over the same step and the reply the queue carried."""
    try:
        step = pending_step(run.get("vendor_pending_context"), run["branch"], run["resumed_ci"])
    except ValueError:
        return False
    return (run.get("brief_blob") == step["blob"] and run.get("vendor_pending_tip") == step["tip"]
            and all(run.get(k) == step[k] for k in ("brief", "result", "last_answer")))


def typed_done(run: object) -> bool:
    """True when RUN is a clean vendor build whose last turn recorded a typed `done` result."""
    if not isinstance(run, dict) or run.get("mode") != "vendor" or run.get("outcome") != "clean":
        return False
    res = run.get("result")
    return isinstance(res, dict) and res.get("outcome") == "done"


def prepare_handover(wt, run, check_origin=None, on_main=False, log=False):
    """Judge RUN for a vendor landing hand-over. Returns (rights, data, None) when eligible,
    or (None, None, launch_msg) when declined or no launch. CHECK_ORIGIN reads the tip on origin first, and None does so
    for the ends whose own push proved nothing or whose evidence is on origin: a no-commit landing, a land-split. A
    land-split's origin that does not answer raises OriginUnread, and a stop its Refused: the caller writes no launch and
    may ask again. ON_MAIN (dispatch's end_on_main, by run-vendor's --settled-on-main) counts settled a D-item a session's
    reply settled on main and this branch left alone (handover.facts); off, such an item is open for the owner. LOG
    prints that a bare closing line was excused; off for dispatch's `_judge_build_proof`, whose stdout is its verdict."""
    import handover as ho
    import vendorlib as v
    # a no-commit turn on a built branch (no_commit_landing) ran no review loop: it carries no vendor evidence, and
    # its claimed finish, with none to import, runs its own review and check (autofinish-run's vendor_ho stays off)
    evidence = not no_commit_landing(run)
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
    if run.get("resumed_ci") and not run.get("turns") and not pending_reply_matches(run):
        return None, None, "no launch — the pending builder's hand-over evidence changed"
    # The hand-over is judged from the run's state, not the words its last reply ended on (queue-robust, 2026-12-15):
    # a clean vendor run (outcome clean: its check and review loop passed), its review record clean on this tip
    # (collect), origin holding the tip, no D-item or open step the branch adds and no ask in the reply (ho.judge)
    # lands as a hand-over does. Codex ends a turn on prose ("Next: ...") more often than on the hand-over line, and 5
    # done, green builds of 2026-12-05..14 sat as "did not end on the hand-over line" until a person ran /finish.
    # What the line still carries: only a handed line waives a built step's owed stamp (waivable below).
    try:
        land = evidence and run.get("review_mode") == "land_as_is"
        split = evidence and not land and ended_split(review_tool(), wt, run) is not None
        text = "" if land else text   # land_as_is ran zero builder turns; ignore any stale last_answer
        end = v.common.ending(text)
        check_origin = (split or land or not evidence) if check_origin is None else check_origin
        if check_origin and v.git(wt, "status", "--porcelain"):
            return None, None, "no launch — %s has uncommitted changes; to land: run /finish on this branch" % wt
        if check_origin and v.git(wt, "rev-parse", "HEAD") != run.get("tip"):
            return None, None, "no launch — the worktree moved past this build tip; to land: run /finish on this branch"
        origin_has_tip = False
        if check_origin:
            origin_has_tip, why_origin = _origin_has_tip(wt, run, v, split=split or land)
            if not origin_has_tip:
                return None, None, "no launch — %s; to land: run /finish on this branch" % why_origin
        v.fence(wt, run["agent"], paths=True)
        base = "origin/" + v.main_name(wt)
        intent = review_tool().prepared_intent(wt) if run.get("review_mode") in ("build", "landing", "land_split") else None
        facts = ho.facts(wt, run["branch"], base, session=run.get("session"), intent=intent, on_main=on_main)
        waived_rows, unwaived = [], []
        for row in facts.get("owed", []):
            (waived_rows if ho.waivable(row, lambda r: end[0] == "handed", facts.get("wip", ())) else unwaived).append(row)
        done = typed_done(run)
        bare = done and ho.bare_closing_line(text, v.common.ending)
        hold = ho.judge(text, dict(facts, owed=unwaived), v.common.ending, bare_closing=done)
        if hold:
            action = ho.next_action(hold) or "repair the named refusal, then retry the hand-over"
            return None, None, "no launch — %s; to land: %s" % (hold, action)
        owed = ["%s %s" % r[:2] for r in waived_rows]
        data = collect(wt, run, origin=check_origin) if evidence else None
        # This is evidence for the queue, never a model message. Scan it whole
        # under its own bound so reports spanning several turns still travel.
        if evidence:
            v.fence(wt, run["agent"], text=json.dumps(data), text_limit=MAX_BYTES)
        by = "handed" if mode == "default" else mode
        rule = "C" if mode == "default" else "M"
        rights = {"by": by, "rule": rule, "merge": False, "hold": False,
                  "from": (os.environ.get("DISPATCH_HOST") or v.common.host_name() or "").lower()}
        if owed and not evidence and mode != "default":
            # the queue takes a yolo or dnd finish's owed stamps only beside a build record (finish_bad), which this road
            # has none of: declined here, the build parks `no-commit` with its card, never built with its landing refused
            return None, None, ("no launch — its owed stamps (%s) need a reviewed build in mode %s; to land: run /finish "
                                "on this branch" % (", ".join(owed), mode))
        launcher = v.session_lineage.launched_by(v.common, run.get("agent"), run.get("conversation"))
        if launcher:
            rights["launched_by"] = launcher
        if owed:
            rights["owed"] = owed
        if origin_has_tip:
            rights["origin_has_tip"] = True
        if log and bare:
            print("== vendor hand-over: its last line gave no reason after the closing words; not needed (typed result is done)")
        return rights, data, None
    except OriginUnread:
        raise
    except (v.Refused, OSError, ValueError) as ex:
        if str(ex).startswith("launcher stopped by signal"):
            raise   # a stop judges nothing: the caller writes no launch, and the same verb asks again
        return None, None, "declined: " + str(ex)
    except SystemExit:   # build-review's `where`, which says why on stderr
        return None, None, "declined: %s does not read as a git checkout" % wt
    except Exception as ex:   # a malformed record (no tip, a bad fact) still writes why, never a bare traceback
        return None, None, "declined: %s: %s" % (type(ex).__name__, ex)


def handover_spec(wt, record, out_path, on_main=False):
    """Judge a clean vendor run, or a no-commit landing (no_commit_landing, no build_record), before `ended` and write its S4 finish spec JSON to OUT_PATH.
    Returns 0 when eligible and spec written; 3 when declined or ineligible (recording run['launch']); 4, recording no
    launch, where origin did not answer for a split or a stop came: `--handover` asks again after the queue's end word."""
    import vendorlib as v
    try:
        run = json.loads(Path(record).read_text())
    except (OSError, ValueError) as ex:
        print("== vendor hand-over declined: run record does not read (%s)" % ex)
        return 3
    landing = no_commit_landing(run)
    if (run.get("outcome") != "clean" and not landing) or run.get("next_scheduled"):
        return 3
    if str(run.get("launch") or "").startswith(("queued", "declined:", "no launch")):
        return 3
    try:
        rights, data, decline = prepare_handover(wt, run, check_origin=True, on_main=on_main, log=True)
    except (OriginUnread, v.Refused) as ex:   # a Refused that gets here is a stop
        print("== vendor hand-over: not judged, to be tried again: %s" % ex)
        return 4
    if decline is not None:
        # a no-commit landing declined keeps its record held: the queue's end parks it `no-commit`, as before
        run["launch"] = decline
        v.save(record, run)
        keep_principal_record(run)
        print("== vendor hand-over: " + run["launch"])
        return 3
    meta = {"unattended": True}
    if data is not None:
        meta["build_record"] = data
    spec = {
        "tip": run["tip"],
        "origin_has_tip": True,
        "finish": rights,
        "meta": meta,
    }
    if landing:
        spec["why"] = no_commit_note(run)   # the build's settle words (dispatch-queue's build_ended_op)
    Path(out_path).write_text(json.dumps(spec, sort_keys=True))
    return 0


def mark_launch(record, note):
    """Record the queue settle outcome into RUN['launch'] after `ended --finish-spec` lands."""
    import vendorlib as v
    run = json.loads(Path(record).read_text())
    run["launch"] = note
    v.save(record, run)
    if note.startswith("no launch"):
        keep_principal_record(run)   # handover returns early on this word, so the decline's record is kept here
    print("== vendor hand-over: " + run["launch"])


def handover(wt, record, on_main=False, last=True):
    """Called after dispatch ends the build claim. No Claude budget or ladder
    is read on a builder user; the owner's claimed finish judges its ladder.
    False, with nothing written on the record, where origin did not answer for a
    split and the caller asks again (LAST False).
    """
    import vendorlib as v
    try:
        run = json.loads(Path(record).read_text())
    except (OSError, ValueError) as ex:
        print("== vendor hand-over declined: run record does not read (%s)" % ex)
        return
    # a no-commit landing off the queue: a put that fails leaves the record held, today's park (no_commit_landing)
    if (run.get("outcome") != "clean" and not no_commit_landing(run)) or run.get("next_scheduled"):
        return
    if str(run.get("launch") or "").startswith(("queued", "declined:", "no launch")):
        return
    # a clean end's own push raises when refused; a held end's is suppressed, so its tip is proved on origin here
    # (check_origin None), as a split's evidence is
    try:
        rights, data, decline = prepare_handover(wt, run, on_main=on_main, log=True)
    except OriginUnread as ex:
        if not last:
            print("== vendor hand-over: not judged, to be tried again: %s" % ex)
            return False
        keep_principal_record(run)   # nothing runs this again by itself, and a typed /finish quotes that row
        print("== vendor hand-over: not judged (%s); run `run-vendor …%s --handover` on this record again"
              % (ex, " --settled-on-main" if on_main else ""))
        return
    if decline is not None:
        run["launch"] = decline
        v.save(record, run)
        keep_principal_record(run)
        print("== vendor hand-over: " + run["launch"])
        return
    payload = None
    try:
        carried = []
        if data is not None:
            with tempfile.NamedTemporaryFile("w", suffix=".handover", encoding="utf-8", delete=False) as tf:
                payload = Path(tf.name)
                json.dump(data, tf, indent=2)
                tf.write("\n")
            carried = ["--build-record", str(payload)]
        # No prefer, pin, vendor need or inherited job flags. The owner's
        # claim rechecks mode, keel and every /finish gate on its own row.
        p = subprocess.run([sys.executable, str(HERE / "dispatch-queue"), "enqueue", "--kind", "finish",
                            "--repo", run["repo"], "--branch", run["branch"], "--tip", run["tip"],
                            "--finish", json.dumps(rights), *carried, "--cwd", str(wt)],
                           env={**os.environ, "CLAUDE_UNATTENDED": "1",   # and the build it lands (work-sizing S11)
                                "DISPATCH_WORK": json.dumps(run["work"]) if run.get("work") else ""},
                           capture_output=True, text=True, timeout=ENQUEUE_TIMEOUT)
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
    if str(run.get("launch") or "").startswith("declined"):
        keep_principal_record(run)   # a decline after prepare_handover passed keeps it too (principal-draw's landing review)
    print("== vendor hand-over: " + run["launch"])
