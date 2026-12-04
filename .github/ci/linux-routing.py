"""Matrix include rows for temporary fast Linux routing, shared by PRs and nightly runs.

linux-fast.json owns the suites, extra labels and the one-switch undo. Only a
self-hosted label list opts in, `self-hosted` named or not, as wharf's ci-provider
reads a lane; a hosted image (a string, or a list of that one name) retains the
workflow's usual fallback. Extra labels narrow the configured lane, preserving all
its existing capabilities. They must be GitHub's automatic labels (ARM64, X64,
ARM), which no runner's caps holds: wharf's ci-provider reads these jobs'
runs-on by the variable's labels alone, so a custom label here would go unjudged.

`rest_labels` (optional, the same kind) narrows every other suite the same way, so the light suites stay off the
fast pool and the heavy ones never queue behind them there (x64-light, 2026-12-03: 67 heavy jobs waited while
the ARM64 runners ran light ones). Absent or empty, the other suites keep the bare lane, as before.
"""
import json
import os
import re
import sys
from pathlib import Path


HOSTED_IMAGE = re.compile(r"^(ubuntu|macos|windows)-[\w.-]+$", re.I)   # ci-provider's
AUTOMATIC = {"x64", "arm", "arm64"}   # GitHub's architecture labels: every self-hosted runner carries its own


def words(value):
    return (isinstance(value, list) and bool(value)
            and all(isinstance(v, str) and v.strip() == v and v for v in value)
            and len({v.lower() for v in value}) == len(value))


def include_rows(ids, raw_runs, policy, known):
    if not words(ids) or not set(ids) <= known:
        raise ValueError("suite ids must be distinct ids from linux-ids")
    if (not isinstance(policy, dict) or type(policy.get("enabled")) is not bool
            or not words(policy.get("suites")) or not set(policy["suites"]) <= known
            or not words(policy.get("labels"))):
        raise ValueError("linux-fast.json needs enabled (boolean), known suites and extra labels")
    rest = policy.get("rest_labels", [])
    if rest != [] and not words(rest):
        raise ValueError("linux-fast.json's rest_labels must be distinct labels, or empty")
    if {v.lower() for v in rest} & {v.lower() for v in policy["labels"]}:
        raise ValueError("linux-fast.json's rest_labels must not share a label with labels: the pools would overlap")
    custom = sorted(v for v in policy["labels"] + rest if v.lower() not in AUTOMATIC)
    if custom:
        raise ValueError("linux-fast.json's labels and rest_labels must be GitHub's architecture labels"
                         " (X64, ARM, ARM64), not %s" % ", ".join(custom))
    base = json.loads(raw_runs) if raw_runs else "ubuntu-latest"
    if not ((isinstance(base, str) and base) or words(base)):
        raise ValueError("CI_LINUX_RUNS_ON must be an image or a nonempty label list")
    if not policy["enabled"] or not isinstance(base, list) or (len(base) == 1 and HOSTED_IMAGE.match(base[0])):
        return []
    have = {b.lower() for b in base}
    # a lane already pinned to an architecture keeps its list: a second one would match no runner at all
    pinned = bool(have & AUTOMATIC)
    fast = base + ([] if pinned else [v for v in policy["labels"] if v.lower() not in have])
    other = base + ([] if pinned else [v for v in rest if v.lower() not in have])
    return [{"id": i, "runs_on": json.dumps(fast if i in policy["suites"] else other)}
            for i in ids if i in policy["suites"] or rest]


def main():
    here = Path(__file__).resolve().parent
    try:
        if len(sys.argv) != 2:
            raise ValueError("usage: linux-routing.py '<JSON suite ids>'")
        known = {line.split("#", 1)[0].strip() for line in (here / "linux-ids").read_text().splitlines()} - {""}
        rows = include_rows(json.loads(sys.argv[1]), os.environ.get("CI_LINUX_RUNS_ON", ""),
                            json.loads((here / "linux-fast.json").read_text()), known)
    except (OSError, ValueError) as e:
        sys.exit("linux-routing: %s" % e)
    print(json.dumps(rows))


if __name__ == "__main__":
    main()
