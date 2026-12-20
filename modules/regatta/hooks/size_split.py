"""Split diff line counts into code and test lines using one shared classifier and scaling rule."""
from __future__ import annotations

from collections.abc import Iterable, Mapping

CODE_RATIO: float = 1.5
TEST_RATIO: int = 4
TEST_SUFFIXES: tuple[str, ...] = ("_test.py", "_test.sh", ".test.js", ".test.ts")
SIZE_VERSION = 1
UNIT_BASE = 100


def estimate_pair(fields: Mapping) -> tuple[int, int] | None:
    """Read the strict planning pair; legacy lines alone leaves tests unknown.

    `lines` keeps code + tests, excluding docs/data; `doc_lines` defaults to zero
    only with an explicit `test_lines`. Never coerce booleans, floats or strings.
    """
    if "test_lines" not in fields and "doc_lines" not in fields:
        return None
    values = [fields.get("lines"), fields.get("test_lines"), fields.get("doc_lines", 0)]
    if any(type(v) is not int or v < 0 for v in values):
        raise ValueError("lines, test_lines and doc_lines need nonnegative whole integers (test_lines required)")
    lines, tests, docs = values
    if tests > lines:
        raise ValueError("test_lines exceeds lines")
    return lines - tests + docs, tests


def units(code: int, tests: int) -> float:
    """Ordering unit; combine work by summing each axis before calling this."""
    cc, tc = scaled_caps(UNIT_BASE)
    return max(code / cc, tests / tc)


def bundle_value(text: str | None) -> str | None:
    """The advisory dial's closed grammar; missing/malformed preserves legacy behavior."""
    return text if text in ("shadow", "1", "2", "3") else None


def bundle_advice(pair: tuple[int, int] | None, ceiling: str | None) -> dict:
    """Pure, versioned planning observation, usable by planners and trim.

    Shadow records all three counterfactuals without acting. An active word is
    advisory too: no fix allowance, review floor or divergence rule reads it.
    """
    mode = bundle_value(ceiling)
    def advice(n):
        if pair is None:
            return None
        if at_or_over_cap(*pair, UNIT_BASE * n):
            return "seek-cut"
        return "seek-neighbour" if within_cap(*pair, UNIT_BASE) else "within"
    return {"version": SIZE_VERSION, "code": pair[0] if pair is not None else None,
            "tests": pair[1] if pair is not None else None,
            "units": units(*pair) if pair is not None else None, "ceiling": mode,
            "advice": advice(int(mode)) if mode in ("1", "2", "3") else None,
            "shadow": {str(n): advice(n) for n in (1, 2, 3)} if mode == "shadow" else {}}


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
