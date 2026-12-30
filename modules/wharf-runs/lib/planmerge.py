"""The launcher's fallback when a clone cannot reach its configured keel merge driver."""
import subprocess
import sys

# s each git or keel call here may take: a bound for a hung call, never a measure of a slow one. It was 30 s, and on a
# loaded Linux runner (a test_vendor slice's 274 cases in 1,900 s, 820-1,100 s on the same pool's lighter runs) a
# stand-in's `--help` took past 30 s, so a recount call cut there held a clean merge for a person ("merged plan headers
# could not be recounted": main's nightly of 2026-12-13 and two pull requests' reruns, a different case each time), and
# a settle cut there sent a header-only conflict to a merge run.
CALL_TIMEOUT = 180


def settle(wt, common):
    """Stage a merge only if every unmerged path is a header-only keel conflict.

    The caller still owns the commit or abort. Missing/older keel and any refusal leave its
    existing conflict road in charge. The same reader serves the driver and both merge sites.
    """
    try:
        tool = common.tool("keel")
        if not tool:
            return False
        r = subprocess.run([sys.executable, str(tool), "merge-driver", "--resolve", str(wt)],
                           cwd=wt, capture_output=True, timeout=CALL_TIMEOUT)
        return r.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def merged_commit(argv, base, target):
    """The commit the merge took in: <target>, the sha the caller merged, read before the merge rather than by
    the ref's name another session's fetch may move (the fix round's review). HEAD bears it out: a merge commit
    on <base> whose second parent is <target>, a fast-forward to <target>, or an up-to-date <base>. Where the
    ref moved between the read and the merge, HEAD's own second parent on <base> names what was merged; a
    fast-forward onto a main merge commit is never read as one (the fix round's second review)."""
    r = subprocess.run([*argv, "rev-list", "--parents", "-n", "1", "HEAD"], capture_output=True, text=True,
                       timeout=CALL_TIMEOUT)
    if r.returncode:
        return None
    shas = r.stdout.split()
    if not shas:
        return None
    if shas[0] in (target, base) or shas[1:] == [base, target]:
        return target
    return shas[2] if len(shas) == 3 and shas[1] == base else shas[0]


def recount(wt, common, base, target):
    """Recount the complete sets of docs git content-merged between <base> (HEAD before the merge) and
    <target> (the sha merged), their companions included; a doc taken whole from one side is left as written.

    Refused unless the index is clean on entry: keel derives a set from what is staged, so work a killed run
    left there would feed the counts and then ride in, or be left out of, the recount's commit (round 4's and
    the capped review's findings). Keel stages derived headers; a plain commit of the index keeps them on the
    exact tree the launcher checks, with no pathspec to read a name as a glob. Older peers keep their
    previous behaviour.
    """
    try:
        tool = common.tool("keel")
        if not tool:
            return True
        argv = ["git", "-c", "core.fsmonitor=false", "-C", str(wt)]

        def staged():
            r = subprocess.run([*argv, "diff", "--cached", "--name-only", "-z"], capture_output=True,
                               timeout=CALL_TIMEOUT)
            return None if r.returncode else bool(r.stdout.strip(b"\0"))
        if staged() is not False:
            return False
        other = merged_commit(argv, base, target)
        if not other:
            return False
        r = subprocess.run([sys.executable, str(tool), "merge-driver", "--recount", str(wt), base, other],
                           cwd=wt, capture_output=True, timeout=CALL_TIMEOUT)
        if r.returncode == 2:
            return True
        if r.returncode:
            return False
        after = staged()
        if after is None:
            return False
        if not after:
            return True
        # Marked-By: keel's AGENT_TRAILER_RE reads it as no owner's touch, so the recount never voids a
        # Stand or counts as an owner's edit of the doc (round 3's review), as keel's landing mark does.
        return subprocess.run([*argv, "commit", "-m", "keel: recount merged plan headers",
                               "-m", "Marked-By: keel recount"],
                              capture_output=True, timeout=CALL_TIMEOUT).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False
