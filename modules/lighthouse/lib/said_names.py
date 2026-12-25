"""said_names — the repos a summary may name (docs/names-open-2026-11-23.md, S15): a confidential scope withholds what a
repo holds, never its name (D1-A), and a repo the guard list holds is a count. ops' intake and drive-limits' note ask here.
"""

from typing import Callable, Iterable, List, Tuple


def split(keys: Iterable[str], hidden: Callable[..., bool]) -> Tuple[List[str], int]:
    """(names, unnamed): the registry KEYS a summary may name, sorted, and the count of the rest. HIDDEN: the core's
    repo_name_guard over the caller's own registry read; one that does not read holds every key."""
    every = set(keys)
    names = sorted(k for k in every if not hidden(k))
    return names, len(every) - len(names)


def said(keys: Iterable[str], hidden: Callable[..., bool]) -> str:
    """split in words: `alpha, beta, 1 unnamed`."""
    names, unnamed = split(keys, hidden)
    return ", ".join(names + (["%d unnamed" % unnamed] if unnamed else []))
