"""R37: the required check's canary diff fence (PR context only)."""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

FOLDER = "modules/shakedown/canary/"
FENCE = "modules/shakedown/bin/shakedown_fence.py"
SLOT = re.compile(r"modules/shakedown/canary/slot-([1-6])\.py\Z")


def allowed(topic, slot):
    return {slot, "modules/shakedown/tests/test_slot-%s.py" % SLOT.fullmatch(slot)[1]}


def judge(branch, changes, base_slots):
    """changes: (path, added, deleted, mode); renames are expanded into delete/add."""
    topic = re.sub(r"^\d{4}-\d{2}-\d{2}-", "", branch.rsplit("/", 1)[-1])
    paths = {r[0] for r in changes}
    if not topic.startswith("canary-"):
        touched = paths & set(base_slots)
        removed = touched and all(mode is None for path, _, _, mode in changes if path.startswith(FOLDER))
        if touched and FENCE not in paths and not (removed and set(base_slots) <= paths):
            return "ordinary branch changes an existing canary slot without editing the fence"
        return None
    match = re.match(r"canary-([1-6])-", topic)
    if not match:
        return "canary topic must name slot 1..6"
    slot = FOLDER + "slot-%s.py" % match[1]
    permitted = allowed(topic, slot)
    total = 0
    for path, adds, deletes, mode in changes:
        seed = any(re.fullmatch(prefix + r"\d{4}-\d{2}-\d{2}-" + re.escape(topic) + suffix, path)
                   for prefix, suffix in (("docs/handoff/", r"(?:\.md(?:\.review)?|\.review)"),
                                          ("docs/blueprints/", r"\.md")))
        if path not in permitted and not seed:
            return "canary changed %s outside its slot and test" % path
        if mode != "100644" or adds == "-" or deletes == "-":
            return "canary changes must be ordinary text files"
        if not seed:
            total += int(adds) + int(deletes)
    return "canary change exceeds 80 lines" if total > 80 else None


def main(root=Path(".")):
    branch, base = os.environ.get("GITHUB_HEAD_REF"), os.environ.get("GITHUB_BASE_REF")
    if not branch or not base:
        print("shakedown fence: no PR base; pass")
        return 0
    # The PR checkout is a merge ref; HEAD^1 is the exact base it was checked against.
    command = ["git", "-C", str(root)]
    base_sha = subprocess.check_output(command + ["rev-parse", "--verify", "HEAD^1"],
                                       stdin=subprocess.DEVNULL, text=True, timeout=30).strip()
    changes = []
    raw = subprocess.check_output(command + ["diff", "--no-renames", "--numstat", "-z", base_sha, "HEAD"],
                                   stdin=subprocess.DEVNULL, timeout=30)
    tree = subprocess.check_output(command + ["ls-tree", "-rz", "HEAD"], stdin=subprocess.DEVNULL, timeout=30)
    modes = {entry.split("\t", 1)[1]: entry.split(" ", 1)[0] for entry in tree.decode("utf-8").split("\0") if entry}
    for row in raw.decode("utf-8").split("\0"):
        if not row:
            continue
        adds, deletes, path = row.split("\t", 2)
        changes.append((path, adds, deletes, modes.get(path)))
    slots = subprocess.check_output(command + ["ls-tree", "-rz", "--name-only", base_sha, "--", FOLDER],
                                    stdin=subprocess.DEVNULL, text=True, timeout=30).split("\0")
    slots = [p for p in slots if p]
    error = judge(branch, changes, slots)
    print("shakedown fence: " + (error or "pass"))
    return int(bool(error))
