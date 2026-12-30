#!/usr/bin/env python3
"""The single-repo ship, byte for byte (ship-other-project-redo S1, its G4 and R16): a doc whose steps all build in its
own repo, planned, shipped and shipped again through the real shipqueue.py and the real `pickup seed`, with a stand-in
dispatch that lists an empty queue and records each put's arguments. What came out is compared with ship_golden.txt,
recorded from main before the first edit for steps in other projects; only the scratch paths, the day, commit ids and
a work record's two ids are written as words. test_ship.sh runs it inside its own scratch HOME.

    ship_golden.py BIN SCRATCH [--record]

--record writes ship_golden.txt anew: only for a change to the single-repo ship that is itself meant."""
import datetime
import difflib
import os
import re
import subprocess
import sys
from pathlib import Path

GOLDEN = Path(__file__).resolve().parent / "ship_golden.txt"
DOC = "docs/fork-2026-11-20.md"
STEP = "- **%s** — %s · %s · after: %s · lines: %s · status: %s\n"
HERE = "session `%s` | project `goldrepo` | —"
TEXT = """# Fork — a ship with a fork and a join (design, 2026-11-20)

Status: building — 0 of 1 decisions answered · action plan: 2 of 9 steps done

## Decisions

- **D1 — Which way** — (a question).
  - A — one
  - B — two

  Reversible: yes

  ➤ Recommended: A

  ➤ Answer:

## Action plan — the steps, in order, with their status

""" + "".join(STEP % row for row in (
    ("S1 — the base", "the table", HERE % "sr-worker", "—", 300, "not started"),
    ("S2 — the left", "reads the table", HERE % "worker", "S1", 300, "not started"),
    ("S3 — the right", "writes the table", HERE % "sr-worker", "S1", 300, "not started"),
    ("S4 — the join", "both", "session `sr-worker`", "S2, S3", 300, "not started"),
    ("S5 — the old one", "built", HERE % "worker", "—", 100, "done 2026-11-20 claude/laptop/2026-11-20-fork-s5"),
    ("S6 — the dropped one", "gone", HERE % "worker", "S5", 100, "superseded by S4"),
    ("S7 — by hand", "a person's", "human (the owner's hands)", "S4", 0, "not started"),
    ("S8 — after hands", "waits", HERE % "worker", "S7", 300, "not started"),
    ("S9 — after the question", "waits", HERE % "worker", "D1", 300, "not started")))
DISPATCH = """#!/bin/sh
case " $* " in *" --queue "*) echo '{"entries": []}'; exit 0;; esac
printf '%s\\n' "$*" >> "$0.puts"
echo "queued"
"""


def sh(*cmd, cwd=None):
    r = subprocess.run([str(c) for c in cmd], cwd=cwd, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=600)
    return r.returncode, r.stdout, r.stderr


def git(repo, *args):
    rc, out, err = sh("git", "-C", repo, *args)
    if rc:
        sys.exit("ship_golden: git %s: %s" % (" ".join(args), err.strip()))
    return out


def record(bin_dir, scratch):
    """The transcript: the plan as JSON, the first ship, each seeded brief, the puts, and a second ship."""
    root = scratch / "golden"
    repo, stand_in = root / "goldrepo", root / "dispatch"
    root.mkdir()
    sh("git", "init", "-q", "--bare", root / "origin.git")
    sh("git", "clone", "-q", root / "origin.git", repo)
    (repo / ".claude").mkdir()
    (repo / "docs").mkdir()
    (repo / ".claude/workflow.json").write_text('{"checkpoint": true, "main": "main"}\n')
    (repo / "AGENTS.md").write_text("# Test repository\n")
    (repo / DOC).write_text(TEXT, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "init")
    git(repo, "push", "-q", "origin", "HEAD:main")
    stand_in.write_text(DISPATCH)
    stand_in.chmod(0o755)
    puts = Path(str(stand_in) + ".puts")
    said = []

    def ship(title, *more):
        puts.write_text("")
        rc, out, err = sh(sys.executable, bin_dir / "shipqueue.py", "queue", DOC, "--repo", repo, "--dispatch", stand_in,
                          "--pickup", bin_dir / "pickup", *more)
        said.append("== %s: exit %d\n%s-- stderr\n%s-- puts\n%s" % (title, rc, out, err, puts.read_text()))

    ship("the plan as JSON", "--dry-run", "--json")
    ship("the plan", "--dry-run")
    ship("the first ship")
    for ref in git(repo, "for-each-ref", "--format=%(refname:short)", "refs/heads/claude").split():
        said.append("== %s" % ref)
        for path in git(repo, "diff", "--name-only", "origin/main..." + ref).splitlines():
            said.append("-- %s\n%s" % (path, git(repo, "show", "%s:%s" % (ref, path))))
    ship("a second ship over an empty queue")
    text = "\n".join(said)
    for path in sorted({str(scratch), os.path.realpath(scratch)}, key=len, reverse=True):
        text = text.replace(path, "<scratch>")
    text = text.replace(datetime.date.today().isoformat(), "<day>")
    for sha in git(repo, "rev-list", "--all").split():
        text = re.sub(r"\b%s[0-9a-f]{0,33}\b" % sha[:7], "<sha>", text)
    # a Work: line's two ids hash the repo's path, so each scratch HOME has its own
    text = re.sub(r'("(?:original_id|bundle_id)": ?)"[0-9a-f]{24}"', r'\1"<id>"', text)
    return text


def main():
    text = record(Path(sys.argv[1]).resolve(), Path(sys.argv[2]))
    if "--record" in sys.argv[3:]:
        GOLDEN.write_text(text, encoding="utf-8")
        return "recorded"
    want = GOLDEN.read_text(encoding="utf-8")
    if text != want:
        sys.stderr.writelines(difflib.unified_diff(want.splitlines(True), text.splitlines(True), "ship_golden.txt", "now"))
        return "differs"
    return "same"


print(main())
