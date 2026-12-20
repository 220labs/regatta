#!/usr/bin/env python3
"""runwhy — the reason a run record states (the issue loop's S6, docs/issue-loop-2026-11-21.md R16, G5).

  runwhy.py record --topic T [--brief PATH] [--start NAME] [--probe] [--by WORD] [--session ID] [--manager ID] [--depth N]
                     one line of JSON, the record's `why`: {"kind", "ref", "by"}
  runwhy.py verb --brief PATH
                     prints `fix` and exits 0 when the brief has an `Issue:` line (dispatch names that run
                     `fix-<topic>`, the core's SESSION_VERBS); exits 1 otherwise, printing nothing

dispatch writes `why` into every run record it makes (its chain_record, all three record calls), so a report of a
day's runs (plumb's day-report) can lead each row with its reason instead of deriving one. The kind, the first
that applies:
  - a `--start` (a launcher's run, no brief): the verb its NAME leads with (`finish · <topic>`, autofinish-run's
    landing), else `work`; ref: the topic;
  - `probe`: dispatch --probe, a start that only proves a session can run; ref: the topic;
  - `issue`: the brief's `Issue:` line (a bug the backlog's starter took, S10), its value the ref;
  - `step`: the brief's `Steps:` line, its value the ref (`S6 of docs/x.md`, `regatta:docs/x.md#S6`);
  - `task`: the brief's `Task:` line, its value the ref;
  - `none`: a brief with none of them, or none read; ref: the topic.
`by`, who asked: a start's `--by` word (autofinish-run passes its landing's: handed, lander, yolo, dnd, sweep,
typed…), else `skipper:<its id's first 8>` where a skipper sent the run, else `next` for a step an unattended run
started (the chain's depth above 1), else `dispatch` (a person's or a launcher's first start). Words only: a ref is
one line of at most REF_MAX characters, control characters dropped; nothing reads `why` to allow anything.
An optional `session` names the launching session, distinct from the new run's own id. The daily report joins
it to its vouched owner sessions; this label alone proves no person and grants no permission.
"""
import argparse
import json
import re
import sys

REF_MAX = 200
VERBS_LEAD = re.compile(r"\s*(\w+)\s+·\s")   # as the core's session_name reads a lead, lower-cased below
LINE = {k: re.compile(r"^%s:[ \t]*(\S[^\n]*)$" % k, re.M) for k in ("Issue", "Steps", "Task")}
KINDS = (("Issue", "issue"), ("Steps", "step"), ("Task", "task"))
CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def clean(text):
    """One line of at most REF_MAX characters, control characters dropped, ends trimmed."""
    return CONTROL.sub("", str(text or "")).strip()[:REF_MAX].strip()


def read_brief(path):
    """The brief's text, or '' when it does not read (a run never refused for its reason)."""
    if not path:
        return ""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read(64 * 1024)
    except OSError:
        return ""


FENCE = re.compile(r"^\s*(`{3,}|~{3,})")


def own_lines(text):
    """TEXT without its fenced blocks and `>` quotes: a brief that quotes an example `Issue:` line (a later step's
    brief describing the issue loop) is no fix of its own (round 2's review)."""
    keep, fence = [], None
    for line in (text or "").splitlines():
        m = FENCE.match(line)
        if m:
            mark = m.group(1)
            if fence is None:
                fence = mark
                continue
            if mark[0] == fence[0] and len(mark) >= len(fence):   # only its own kind, as long or longer, closes it
                fence = None
                continue
        if fence is None and not line.lstrip().startswith(">"):
            keep.append(line)
    return "\n".join(keep)


def brief_reason(text):
    """(kind, ref) from a brief's first Issue:, Steps: or Task: line, in that order, outside its fenced blocks and
    quotes, or (None, None)."""
    text = own_lines(text)
    for key, kind in KINDS:
        m = LINE[key].search(text or "")
        if m and clean(m.group(1)):
            return kind, clean(m.group(1))
    return None, None


def by_of(by=None, manager=None, depth=1):
    if by:
        return clean(by)
    if manager:
        return "skipper:" + clean(manager)[:8]
    try:
        deep = int(depth) > 1
    except (TypeError, ValueError):
        deep = False
    return "next" if deep else "dispatch"


def why(topic, brief_text="", start=None, probe=False, by=None, manager=None, depth=1, verbs=None, session=None):
    """The record's `why`, {kind, ref, by}. VERBS: the verbs a start's NAME may lead with (the core's
    SESSION_VERBS), else any word; a lead is compared lower-cased, as the core does."""
    if start is not None:
        m = VERBS_LEAD.match(start or "")
        lead = m.group(1).lower() if m else None
        kind = lead if lead and (verbs is None or lead in verbs) else "work"
        ref = clean(topic)
    elif probe:
        kind, ref = "probe", clean(topic)
    else:
        kind, ref = brief_reason(brief_text)
        if not kind:
            kind, ref = "none", clean(topic)
    result = {"kind": kind, "ref": ref, "by": by_of(by, manager, depth)}
    if isinstance(session, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,128}", session):
        result["session"] = session
    return result


def core_verbs():
    """The core's SESSION_VERBS, or None where the core does not load (any lower-case lead word then counts)."""
    try:
        import os
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))  # cq: path-load the module lib finds the core
        import core_path  # noqa: E402 — the regatta core (C2)
        hooks = core_path.find_hooks()  # None where the core is missing; hooks() would exit 2 (code-quality S6)
        if hooks and str(hooks) not in sys.path:
            sys.path.insert(0, str(hooks))  # cq: path-load the core hooks hold common
        import common  # noqa: E402
        return tuple(common.SESSION_VERBS)
    except Exception:  # noqa: BLE001  # cq: broad-except a reason never stops a run; no core, any lead word
        return None


def main(argv):
    ap = argparse.ArgumentParser(prog="runwhy.py", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("record")
    r.add_argument("--topic", required=True)
    r.add_argument("--brief")
    r.add_argument("--start")
    r.add_argument("--probe", action="store_true")
    r.add_argument("--by")
    r.add_argument("--session")
    r.add_argument("--manager")
    r.add_argument("--depth", default="1")
    v = sub.add_parser("verb")
    v.add_argument("--brief", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "verb":
        if brief_reason(read_brief(a.brief))[0] == "issue":
            print("fix")
            return 0
        return 1
    w = why(a.topic, read_brief(a.brief), start=a.start, probe=a.probe, by=a.by, manager=a.manager,
            depth=a.depth, verbs=core_verbs() if a.start is not None else None, session=a.session)
    print(json.dumps(w, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
