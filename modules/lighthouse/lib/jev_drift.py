#!/usr/bin/env python3
"""jev_drift — daily check for Jev answering outside a site's measured versions.
Reads this host's `gate.jsonl` (`$GATE_LOG`, else `common.LOG_DIR / "gate.jsonl"`), `provider == "jev"` and
`status == "ok"` rows within `JEV_DRIFT_DAYS` (default 7), against `TAKES` in review-gate and keel.
Exits: 0 no drift, 2 log unreadable (keep posted state), 3 drift (`DRIFT <detail>` per site)."""
import ast
import datetime as dt
import json
import math
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))  # cq: path-load resolves module find_core
import find_core  # noqa: E402

WINDOW_DAYS = 7
VERSION = re.compile(r"jev-[A-Za-z0-9._-]{1,40}")
FALLBACK_TAKES = {"review-gate.same-shadow": ("jev-1.13.0", "jev-1.14.0"), "keel.letter-condition": ("jev-1.14.0",)}


def _parse_takes(path):
    """Read top-level `TAKES = (...)` string tuple from PATH without importing it."""
    try:
        tree = ast.parse(Path(path).read_text(encoding="utf-8")) if path else None
    except (OSError, UnicodeDecodeError, SyntaxError, ValueError, RecursionError):
        return None
    for node in tree.body if tree else ():
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "TAKES" for t in node.targets):
            try:
                val = ast.literal_eval(node.value)
            except (ValueError, TypeError, SyntaxError):
                return None
            if isinstance(val, (tuple, list)) and val and all(isinstance(x, str) and x for x in val):
                return tuple(val)
    return None


def measured_versions(common):
    """{site: (version, ...)} from live modules, falling back when a peer is absent."""
    out = dict(FALLBACK_TAKES)
    keel = common.module_path("keel") if hasattr(common, "module_path") else None
    for site, path in (("review-gate.same-shadow", common.tool("review-gate")),
                       ("keel.letter-condition", Path(keel) / "lib" / "conditions.py" if keel else None)):
        got = _parse_takes(path)
        if got:
            out[site] = got
    return out


def _parse_ts(raw):
    if not isinstance(raw, str) or not raw.strip():
        return None
    s = re.sub(r"([+-][0-9]{2})([0-9]{2})$", r"\1:\2", raw.strip())
    try:
        d = dt.datetime.fromisoformat(s[:-1] + "+00:00" if s.endswith("Z") else s)
    except ValueError:
        return None
    return (d.replace(tzinfo=dt.timezone.utc) if d.tzinfo is None else d).timestamp()


def _read_jsonl(path):
    """Read JSONL dicts from PATH. Returns [] when absent; raises OSError when unreadable."""
    rows = []
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if line.strip():
                    try:
                        d = json.loads(line)
                    except (ValueError, RecursionError):
                        continue
                    if isinstance(d, dict):
                        rows.append(d)
    except FileNotFoundError:
        if os.path.lexists(path):
            raise
        return []
    return rows


def check(gate_log, takes, now, window_days=WINDOW_DAYS):
    """Return stable drift lines (no timestamps, no counts, no `·`): every unmeasured version a site answered with in
    the window, so a later measured answer never hides one."""
    cutoff, seen = now - window_days * 86400, {}
    for r in _read_jsonl(gate_log) if gate_log else ():
        site, model, ts = r.get("site"), r.get("model"), _parse_ts(r.get("ts"))
        if r.get("provider") != "jev" or r.get("status") != "ok" or ts is None or ts < cutoff:
            continue
        if isinstance(site, str) and isinstance(model, str) and takes.get(site) and model not in takes[site]:
            # the vendor's own string goes into a bulletin line sessions read: a version's shape, or no text of it
            seen.setdefault(site, set()).add(model if VERSION.fullmatch(model) else "an unrecognised version")
    return ["%s answered with %s, outside measured versions (%s)" % (s, ", ".join(sorted(seen[s])), ", ".join(takes[s]))
            for s in sorted(seen)]


def main():
    hooks = str(find_core.hooks())
    if hooks not in sys.path:
        sys.path.insert(0, hooks)  # cq: path-load resolves module core
    import common
    def env_num(name, default, pos=False):
        try:
            v = float(os.environ[name]) if os.environ.get(name) else default
        except ValueError:
            return default
        return v if math.isfinite(v) and (not pos or v > 0) else default
    gate_log = os.environ.get("GATE_LOG") or str(common.LOG_DIR / "gate.jsonl")
    now = env_num("JEV_DRIFT_NOW", dt.datetime.now(dt.timezone.utc).timestamp())
    days = env_num("JEV_DRIFT_DAYS", float(WINDOW_DAYS), pos=True)
    try:
        drifts = check(gate_log, measured_versions(common), now, days)
    except OSError as e:
        print("jev_drift: %s" % e, file=sys.stderr)
        return 2
    print("\n".join("DRIFT " + d for d in drifts) if drifts else "ok: no Jev model drift")
    return 3 if drifts else 0


if __name__ == "__main__":
    sys.exit(main())
