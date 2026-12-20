"""Split diff line counts into code and test lines using one shared classifier and scaling rule."""
from __future__ import annotations

from collections.abc import Iterable, Mapping

CODE_RATIO: float = 1.5
TEST_RATIO: int = 4
TEST_SUFFIXES: tuple[str, ...] = ("_test.py", "_test.sh", ".test.js", ".test.ts")


def is_test_path(path: str) -> bool:
    """Return True for a test path (`tests/` dir component, or basename `test_*` / known test suffix)."""
    parts = [part for part in path.replace("\\", "/").split("/") if part and part != "."]
    if not parts:
        return False
    if "tests" in parts[:-1]:
        return True
    base = parts[-1]
    return base.startswith("test_") or base.endswith(TEST_SUFFIXES)


def split_counts(counts: Mapping[str, int] | Iterable[tuple[str, int]]) -> tuple[int, int]:
    """Sum per-path line counts into `(code, tests)`."""
    items = counts.items() if isinstance(counts, Mapping) else counts
    code = 0
    tests = 0
    for path, count in items:
        if is_test_path(path):
            tests += count
        else:
            code += count
    return code, tests


def scaled_caps(base: int | float) -> tuple[int | float, int | float]:
    """Return `(code_cap, test_cap)` scaled by `CODE_RATIO` and `TEST_RATIO`."""
    code = base * CODE_RATIO
    tests = base * TEST_RATIO
    return (int(code) if float(code).is_integer() else code,
            int(tests) if float(tests).is_integer() else tests)


def within_cap(code: int, tests: int, base: int | float) -> bool:
    """Return True when `code < base * CODE_RATIO` and `tests < base * TEST_RATIO`."""
    code_cap, test_cap = scaled_caps(base)
    return code < code_cap and tests < test_cap


def at_or_over_cap(code: int, tests: int, base: int | float) -> bool:
    """Return True when `code >= base * CODE_RATIO` or `tests >= base * TEST_RATIO`."""
    return not within_cap(code, tests, base)


def fmt_cap(value: int | float) -> str:
    """Format a scaled threshold without a trailing `.0` for whole numbers."""
    return str(int(value)) if float(value).is_integer() else f"{value:g}"


def breaches(code: int, tests: int, base: int | float, *, strict: bool = False) -> list[tuple[str, int, int | float]]:
    """Return `(kind, count, cap)` for each axis past its scaled threshold (`>` if strict, else `>=`)."""
    code_cap, test_cap = scaled_caps(base)
    over = (lambda n, cap: n > cap) if strict else (lambda n, cap: n >= cap)
    hits: list[tuple[str, int, int | float]] = []
    if over(code, code_cap):
        hits.append(("code", code, code_cap))
    if over(tests, test_cap):
        hits.append(("test", tests, test_cap))
    return hits


def numstat_split(payload: bytes, *, changed: bool = False) -> tuple[tuple[int, int], list[str], bool] | None:
    """Parse `git diff --numstat -z --no-renames` bytes into `((code, tests), paths, binary)`.

    When `changed` is True, sums `added + removed` per path and returns `None` if any file is binary (`-`).
    """
    counts: dict[str, int] = {}
    paths: list[str] = []
    binary = False
    for rec in payload.split(b"\0"):
        if not rec:
            continue
        parts = rec.decode("utf-8", "surrogateescape").split("\t", 2)
        if len(parts) != 3:
            continue
        added, removed, path = parts
        paths.append(path)
        if not (added.isdigit() and removed.isdigit()):
            if changed:
                return None
            binary = True
            if added.isdigit():
                counts[path] = counts.get(path, 0) + int(added)
            continue
        val = int(added) + int(removed) if changed else int(added)
        counts[path] = counts.get(path, 0) + val
    return split_counts(counts), paths, binary
