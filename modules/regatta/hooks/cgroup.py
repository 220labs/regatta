#!/usr/bin/env python3
"""Read cgroup v2 CPU quota (`cpu.max`) and bound worker pool sizes.

No config reads at import time; stdlib only, Python 3.9+.
"""
import os
import sys
from pathlib import Path
from typing import List, Optional, Tuple

CGROUP_ROOT = Path("/sys/fs/cgroup")
PROC_CGROUP = Path("/proc/self/cgroup")


def _read_cpu_max(directory: Path) -> Optional[Tuple[int, int]]:
    """Return `(quota, period)` from `directory/cpu.max`, or None when uncapped/unreadable."""
    try:
        parts = (directory / "cpu.max").read_text(encoding="utf-8").split()
    except (OSError, UnicodeDecodeError):
        return None
    if len(parts) != 2 or parts[0] == "max":
        return None
    try:
        quota, period = int(parts[0]), int(parts[1])
    except ValueError:
        return None
    if quota <= 0 or period <= 0:
        return None
    return quota, period


def _cgroup_chain(cgroup_dir: Optional[os.PathLike] = None,
                  proc_cgroup: Optional[os.PathLike] = None) -> List[Path]:
    """Return cgroup directories from innermost to root for the active process."""
    override = cgroup_dir if cgroup_dir is not None else os.environ.get("REGATTA_CGROUP_DIR")
    if override:
        root = Path(override)
        if proc_cgroup is None:
            return [root]
    else:
        root = CGROUP_ROOT
    pc = Path(proc_cgroup) if proc_cgroup is not None else PROC_CGROUP
    rel = ""
    try:
        for line in pc.read_text(encoding="utf-8").splitlines():
            if line.startswith("0::"):
                rel = line[3:].strip().lstrip("/")
                break
    except (OSError, UnicodeDecodeError):
        return [root]
    if not rel:
        return [root]
    # a `..` means the process sits outside this namespace's cgroup root (the kernel prints the path relative to it):
    # no visible directory is its cgroup or an ancestor of it, so no quota is read (build review, round 1)
    if ".." in Path(rel).parts:
        return []
    parts = [p for p in Path(rel).parts if p not in ("", ".")]
    chain = []
    cur = root
    for p in parts:
        cur = cur / p
        chain.append(cur)
    chain.reverse()
    chain.append(root)
    return chain


def cgroup_quota(cgroup_dir: Optional[os.PathLike] = None,
                 proc_cgroup: Optional[os.PathLike] = None) -> Optional[Tuple[int, int]]:
    """Return the tightest positive `(quota, period)` along the cgroup chain, or None."""
    caps = []
    for d in _cgroup_chain(cgroup_dir, proc_cgroup):
        qp = _read_cpu_max(d)
        if qp is not None:
            caps.append(qp)
    if not caps:
        return None
    return min(caps, key=lambda qp: qp[0] / qp[1])


def cgroup_cpus(cgroup_dir: Optional[os.PathLike] = None,
                proc_cgroup: Optional[os.PathLike] = None) -> Optional[float]:
    """Return the cgroup CPU quota in cores, or None when uncapped or unavailable."""
    qp = cgroup_quota(cgroup_dir, proc_cgroup)
    return qp[0] / qp[1] if qp is not None else None


def pool_jobs(default: int, cgroup_dir: Optional[os.PathLike] = None,
              proc_cgroup: Optional[os.PathLike] = None) -> int:
    """Bound workers by both quota and CPU affinity (Incus may pin CPUs instead of capping)."""
    want = max(1, int(default))
    affinity = affinity_cpus()
    if affinity is not None:
        want = min(want, affinity)
    qp = cgroup_quota(cgroup_dir, proc_cgroup)
    if qp is None:
        return want
    quota, period = qp
    cap = max(1, (quota + period - 1) // period)
    return min(want, cap)


def affinity_cpus() -> Optional[int]:
    """The process's usable CPUs, or None off Linux/when the kernel cannot answer."""
    try:
        return len(os.sched_getaffinity(0)) or None
    except (AttributeError, OSError):
        return None


def main(argv: List[str]) -> int:
    if len(argv) != 1:
        print("usage: cgroup.py <default-jobs>", file=sys.stderr)
        return 2
    try:
        default = int(argv[0])
    except ValueError:
        print("cgroup.py: default must be a positive integer", file=sys.stderr)
        return 2
    if default < 1:
        print("cgroup.py: default must be a positive integer", file=sys.stderr)
        return 2
    print(pool_jobs(default))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
