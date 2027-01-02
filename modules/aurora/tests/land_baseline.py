#!/usr/bin/env python3
"""land_baseline.py <manifest file> <records home> [day] — a suite's stand-in for what `evolve record` commits: the manifest
and a complete receipt that names it, on the home's main, pushed where it has an origin. Fixture repos only."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path


def git(home, *args):
    return subprocess.run(["git", "-C", str(home), *args], check=True, capture_output=True, text=True).stdout


def land(manifest, home, day="2026-11-07"):
    m, evolve = json.loads(Path(manifest).read_text()), Path(home) / "evolve"
    evolve.mkdir(exist_ok=True)
    sha = hashlib.sha256(json.dumps(m, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    receipt = {"receipt": "complete", "scope": m["scope"], "cycle": "2026-W45", "day": day, "cutoff": m["cutoff"], "manifest_sha": sha}
    rels = ["evolve/%s-manifest.json" % day, "evolve/%s-receipt.json" % day]
    for rel, obj in zip(rels, (m, receipt)):
        (Path(home) / rel).write_text(json.dumps(obj, indent=1) + "\n")
    git(home, "add", "--", *rels)
    git(home, "commit", "-q", "--allow-empty", "-m", "Evolve: the pass's records", "--", *rels)
    if "origin" in git(home, "remote").split():
        git(home, "push", "-q", "origin", "+HEAD:refs/heads/main")


if __name__ == "__main__":
    land(*sys.argv[1:])
