#!/usr/bin/env python3
"""The ship id rule (docs/ships-default-2026-12-05.md S3, R12): one rule shared by dispatch's put and helm's net.

A build's ship is named where it is put, and the yard's net (helm's adoptlib.py, S1) adopts the job into a ship of the
same id: one ship per (repo, Course doc) for a doc's steps, one per (repo, branch) for any other job. The id is a
digest, so it names neither repo nor topic on a page that leaves (a confidential scope's row names its ship by it alone).
The doc comes from the branch's newest brief's `Steps:` lines, read as dispatch-queue's put reads them (its
brief_step_names): the local head, and origin's where the local head holds no brief.

    shipid.py id --key KEY --repo DIR --branch BRANCH     # the ship id, a tab, the doc (or -); exit 3 when the steps
                                                           # cannot be told here (no ref of the branch, git silent)

Stdlib only, Python 3.9.
"""
import hashlib
import re
import subprocess
import sys
import time
from pathlib import Path

# dispatch-queue's STEPS_LINE (its put_steps), the rule a put's `steps` were read by
STEPS_LINE = re.compile(r"^Steps:\s*(?P<ids>S\d+(?:\s*,\s*S\d+)*)\s+(?:of|in)\s+[`<]?(?P<doc>[^`>\s]+)[`>]?", re.M)
BRANCH_RE = re.compile(r"claude/[^/]+/(\d{4}-\d{2}-\d{2})-(.+)")
NET_ID = re.compile(r"(?:doc|job)-[0-9a-f]{16}")   # ship_id's shape (fullmatch)


def ship_id(repo_key, branch=None, doc=None):
    """One ship per (repo, Course doc) for a doc's steps, one per (repo, branch) for any other job."""
    if doc:
        return "doc-" + hashlib.sha256(("%s\0%s" % (repo_key, doc)).encode()).hexdigest()[:16]
    return "job-" + hashlib.sha256(("%s\0%s" % (repo_key, branch)).encode()).hexdigest()[:16]


def is_net(pid):
    """True when PID is an id this rule makes: a ship a put named, never another Mac's plan or a wharf ship."""
    return bool(pid) and bool(NET_ID.fullmatch(str(pid)))


def parse_steps(names):
    """(doc, [step ids]) of a put's `steps` (["docs/x.md S1", …]): the first doc and its steps; (None, [])."""
    doc, ids = None, []
    for s in names or []:
        d, _, sid = str(s).rpartition(" ")
        if d and re.fullmatch(r"S\d+", sid) and (doc is None or d == doc):
            doc = d
            if sid not in ids:
                ids.append(sid)
    return doc, ids


def step_names(text):
    """dispatch-queue's brief_step_names: "<doc> S<n>" for each step a brief's `Steps:` lines name, a doc given as an
    absolute path cut to its repo's docs/, a `~`, `..` or other absolute doc skipped (it names no doc of this repo)."""
    out = []
    for mm in STEPS_LINE.finditer(text or ""):
        doc = mm.group("doc")
        if doc.startswith("/") and "/docs/" in doc:
            doc = doc[doc.index("/docs/") + 1:]
        if doc.startswith(("/", "~")) or doc.startswith("../") or "/../" in doc or doc == "..":
            continue
        for x in mm.group("ids").split(","):
            n = "%s %s" % (doc, x.strip())
            if n not in out:
                out.append(n)
    return out


def brief_steps(repo, branch, deadline=None, margin=0):
    """The `Steps:` of BRANCH's newest brief in the clone REPO, as the put reads them (dispatch-queue's _put_steps): its
    local head, and origin's where the local head holds no brief; the text decoded with "replace", as the put's (a
    brief's stray byte once made it exit 5). [] for a brief with no Steps line, or none on any ref; None when no ref
    of the branch is here, git did not answer or DEADLINE less MARGIN is near (the steps are not told yet)."""
    m = BRANCH_RE.fullmatch(branch or "")
    if not m or not (Path(repo) / ".git").exists():
        return None
    seen = False
    for ref in ("refs/heads/" + branch, "refs/remotes/origin/" + branch):
        if deadline and deadline - time.time() < margin + 20:
            return None
        try:
            r = subprocess.run(["git", "-C", str(repo), "ls-tree", "--name-only", ref, "--", "docs/handoff/"],
                               capture_output=True, timeout=10, stdin=subprocess.DEVNULL)
            if r.returncode != 0:
                continue
            seen = True
            names = r.stdout.decode("utf-8", "replace").splitlines()
            briefs = sorted(x for x in names
                            if re.fullmatch(r"docs/handoff/\d{4}-\d{2}-\d{2}-%s\.md" % re.escape(m.group(2)), x))
            if not briefs:
                continue   # a local branch without its brief: origin's tip may hold it (the put's rule)
            r = subprocess.run(["git", "-C", str(repo), "show", "%s:%s" % (ref, briefs[-1])],
                               capture_output=True, timeout=10, stdin=subprocess.DEVNULL)
        except (OSError, subprocess.TimeoutExpired):
            return None
        if r.returncode != 0:
            return None
        return step_names(r.stdout.decode("utf-8", "replace"))
    return [] if seen else None


def for_branch(repo_key, repo, branch):
    """(ship id, doc) of BRANCH's put in the clone REPO, whose registry key is REPO_KEY; None when its steps cannot be
    told here (the net waits for such a job; the put names no ship for it)."""
    steps = brief_steps(repo, branch)
    if steps is None:
        return None
    doc, _ = parse_steps(steps)
    return ship_id(repo_key, branch, doc), doc


def main(argv):
    import argparse
    p = argparse.ArgumentParser(prog="shipid.py")
    sub = p.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("id")
    i.add_argument("--key", required=True)
    i.add_argument("--repo", required=True)
    i.add_argument("--branch", required=True)
    a = p.parse_args(argv)
    got = for_branch(a.key, a.repo, a.branch)
    if got is None:
        print("shipid: the steps of %s cannot be told here" % a.branch, file=sys.stderr)
        return 3
    print("%s\t%s" % (got[0], got[1] or "-"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
