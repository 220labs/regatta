"""Who a review's readers are, and how the reviewer's report is read: review-gate's own functions, moved out of it whole.

The dial `wharf/review-readers` (review-quality S5): which of the two readers each stage and vendor runs. An absent or
unreadable value is `pair`, said on stderr. Then `--readers`' descriptors, and the reviewer agent's report as findings.
review-gate imports these names; `common` is the core's, on the path once review-gate's core_path found it."""
import json
import re
import sys

import common

READERS_KEY = "wharf/review-readers"
READERS_STAGES = ("build", "landing", "attended")
READERS_VENDORS = ("claude", "codex", "antigravity")
READERS_MODES = ("pair", "reviewer", "code-review")


def reader_stage(phase):
    """Map review-gate's `--phase` (`build`, `finish`, `attended`) to `wharf/review-readers`'s stage name."""
    return "landing" if phase == "finish" else phase if phase in READERS_STAGES else "landing"


def readers_value(text):
    """(full_map, named_keys) from a `wharf/review-readers` value: `pair`, or comma/space-separated
    `<stage>.<vendor>=pair|reviewer|code-review` (stages build|landing|attended, vendors claude|codex|antigravity).
    Raises ValueError on any unknown stage, vendor, mode, duplicate key, or bare non-pair word."""
    parts = [p for p in re.split(r"[\s,]+", (text or "").strip()) if p]
    if not parts:
        raise ValueError("no value")
    base = {(s, v): "pair" for s in READERS_STAGES for v in READERS_VENDORS}
    if parts == ["pair"] or (len(parts) == 1 and parts[0].lower() == "pair"):
        return base, []
    named = []
    seen = set()
    for part in parts:
        k, eq, mode = part.partition("=")
        stage, dot, vendor = k.lower().partition(".")
        mode_l = mode.lower()
        if not eq or not dot or stage not in READERS_STAGES or vendor not in READERS_VENDORS or mode_l not in READERS_MODES:
            raise ValueError("%r is no <stage>.<vendor>=pair|reviewer|code-review" % part)
        slot = (stage, vendor)
        if slot in seen:
            raise ValueError("%s.%s given twice" % slot)
        seen.add(slot)
        base[slot] = mode_l
        named.append(slot)
    return base, named


def readers_format(rmap, named=None):
    """Canonical string of RMAP: `pair` when every slot is `pair` (or NAMED is empty), else `stage.vendor=mode,...`.
    When NAMED is given (the trial read), prints the named slots in order; when None (stamps), prints non-pair slots sorted."""
    if named is not None:
        return "pair" if not named else ",".join("%s.%s=%s" % (s, v, rmap[(s, v)]) for s, v in named)
    non = [(s, v, rmap[(s, v)]) for s in READERS_STAGES for v in READERS_VENDORS if rmap.get((s, v), "pair") != "pair"]
    return "pair" if not non else ",".join("%s.%s=%s" % item for item in sorted(non))


def _readers_tokens(rows):
    """Plain fleet limit tokens from ROWS, dropping `#` / `(...)` notes as `todo-md` does; worded entries kept apart."""
    toks, worded, in_word, noted = [], [], False, False
    for line in rows or []:
        parts = line.split()
        cut = next((i for i, t in enumerate(parts) if t.startswith(("#", "("))), len(parts))
        for t in parts[:cut]:
            if re.match(r"^[^\s:#(]+:", t):
                in_word, noted = True, False
                worded.append(t)
            elif in_word:
                worded.append(t)
            elif not noted:
                toks.append(t)
        opened = parts[cut].startswith("(") and not parts[-1].endswith(")") if cut < len(parts) else False
        if cut < len(parts) and not in_word and (toks or opened or line == "#"):
            noted = True
    return toks, worded


def review_readers(quiet=False, named=None):
    """(full_map, why) of `wharf/review-readers`. Absent or unreadable fails closed to all-`pair`, said on stderr."""
    default = {(s, v): "pair" for s in READERS_STAGES for v in READERS_VENDORS}
    try:
        rows, why = common.config_read(READERS_KEY)
    except Exception as e:  # noqa: BLE001  # cq: broad-except a raising read fails closed to pair
        rows, why = None, "does not read (%s)" % type(e).__name__
    if not rows and not why:
        return default, ""
    if not why:
        toks, worded = _readers_tokens(rows)
        if worded:
            why = "is a plain fleet limit, not keyed (%r)" % " ".join(worded)[:30]
        elif not toks:
            why = "holds no value outside its notes"
        else:
            try:
                rmap, keys = readers_value(" ".join(toks))
                if named is not None:
                    named.extend(keys)
                return rmap, ""
            except ValueError as e:
                why = str(e)
    if not quiet:
        print("review-gate: %s %s — the default, pair" % (READERS_KEY, why), file=sys.stderr)
    return default, why


def _parse_readers(raw):
    """Parse --readers JSON list of {role, cli, model, effort} descriptors; None when absent or invalid."""
    if not raw:
        return None
    try:
        if raw.startswith("@"):
            with open(raw[1:], encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        else:
            text = raw
        data = json.loads(text)
    except (OSError, ValueError, RecursionError) as e:
        print("review-gate: --readers ignored (%s)" % e, file=sys.stderr)
        return None
    if not isinstance(data, list):
        print("review-gate: --readers ignored (expected a JSON list)", file=sys.stderr)
        return None
    out = []
    for entry in data:
        if not isinstance(entry, dict) or not isinstance(entry.get("role"), str) or not entry["role"].strip():
            continue
        role = entry["role"].strip().lower()
        if role in ("code_review", "code-reviewer"):
            role = "code-review"
        elif re.match(r"^third[-_]reader(?:$|[^a-z0-9])", role):
            role = "third-reader"
        out.append({
            "role": role,
            "cli": entry["cli"].strip() if isinstance(entry.get("cli"), str) and entry["cli"].strip() else None,
            "model": entry["model"].strip() if isinstance(entry.get("model"), str) and entry["model"].strip() else None,
            "effort": entry["effort"].strip() if isinstance(entry.get("effort"), str) and entry["effort"].strip() else None,
        })
    return out


def _readers_cli(readers):
    """Unique vendor CLI named in READERS descriptors, or None when absent or mixed. The third blind reader is no slot's:
    its CLI never names whose review a line is."""
    clis = [r.get("cli") for r in (readers or ()) if isinstance(r, dict) and r.get("cli") in READERS_VENDORS
            and r.get("role") != "third-reader"]
    return clis[0] if clis and len(set(clis)) == 1 else None


# Real heads vary (a 2026-10-02 sweep of 9 reviewer reports lost 21 of 74 blocks to a strict
# pattern): `a.py:241-257, 294 — …`, `a.py:280 + b.yaml:19 — …`, `a.py (this branch) — …`,
# `dir/*.yaml — …`. So a block is anchored on its verdict line and never dropped: the first
# path-like token gives file and line when there is one, else file "?" and the whole head.
VERDICT_RE = re.compile(r"(?i)^\W*verdict\W*:\W*([A-Z][A-Z-]*)")
FIELD_RE = re.compile(r"(?i)^\W*(evidence|fix)\W*:\W*(.*)")
PATH_RE = re.compile(r"(?P<file>[\w.*-]*[/.][\w./*-]*\w)(?::(?P<line>\d+))?")
DASH_RE = re.compile(r"\s+(?:—|–|--|-)\s+")


def parse_reviewer(text):
    """-> (findings, number of verdict lines). Head line, then verdict/evidence/fix lines."""
    lines = text.splitlines()
    out, seen = [], 0
    for i, l in enumerate(lines):
        m = VERDICT_RE.match(l)
        if not m:
            continue
        seen += 1
        j = i - 1
        while j >= 0 and (not lines[j].strip() or lines[j].strip().startswith("```")):
            j -= 1
        head = lines[j].strip().strip("`*").strip() if j >= 0 else ""
        parts = DASH_RE.split(head, 1)
        if len(parts) == 2:
            parts[0] = parts[0].strip("`* ")
        pm = PATH_RE.search(parts[0]) if len(parts) == 2 else PATH_RE.match(head)
        f = dict(file=pm.group("file").strip("`*") if pm else "?",
                 line=int(pm.group("line")) if pm and pm.group("line") else None,
                 text=(parts[1] if len(parts) == 2 else head).strip() or "(no head line)",
                 verdict=m.group(1).upper())
        if len(parts) == 2 and parts[0] != (pm.group(0) if pm else ""):
            f["cites"] = parts[0].strip("`* ")  # several places, a range, a note: kept as written
        field = None
        for k in range(i + 1, len(lines)):
            if VERDICT_RE.match(lines[k]) or (k + 1 < len(lines) and VERDICT_RE.match(lines[k + 1])):
                break
            km = FIELD_RE.match(lines[k])
            if km:
                field = km.group(1).lower()
                f[field] = km.group(2).strip()
            elif field and lines[k].strip() and not lines[k].strip().startswith("```"):
                f[field] += " " + lines[k].strip()  # a field's continuation lines
            elif not lines[k].strip():
                field = None
        out.append(f)
    return out, seen


def _clean_reviewer(text):
    """True when TEXT is a clean NO_FINDINGS report: that line first, and nothing after it that reads as a finding (a
    severity tag, a `verdict:` or a `path:line`), so a report that contradicts its own word is still read in full."""
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    return bool(lines) and lines[0].strip("`*") == "NO_FINDINGS" and not any(
        re.search(r"\bS[123]\b|\bS\?|\bverdict:|[\w)]\.\w+:\d|\S/\S+:\d", l) for l in lines[1:])
