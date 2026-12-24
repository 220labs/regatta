"""The build review loop's text, for `build-review prompt`.

One template, review-loop.md beside this file, holds it (docs/attended-review-split-2026-12-22.md S10): dispatch's build
prompt reads it with dispatch's own values. The record, the rounds, the verifier's rule, the bar and the cap stay
build-review's."""

from pathlib import Path
import re

TEMPLATE = Path(__file__).resolve().with_name("review-loop.md")
READERS = {"build"}
# what dispatch's build prompt fills in, beside the worktree: shell values, printed as they come
BUILD_VALUES = {"brief", "p_check", "p_review", "rv_answer", "rv_cap", "rv_file", "rv_gate", "rv_main", "rv_route"}
MARK_RE = re.compile(r"\[([a-z]+(?: [a-z]+)*)\] ")
SLOT_RE = re.compile(r"@([a-z_]+)@")


def render(readers, values, template=None):
    """The template as `readers` (a set of READERS) read it, each slot filled once: a value that holds a mark or a slot
    of its own is printed as it is. ValueError on a mark or a slot nothing answers."""
    out = []
    for line in (TEMPLATE.read_text(encoding="utf-8") if template is None else template).splitlines():
        if line.startswith("#") or not line.strip():
            continue
        mark = MARK_RE.match(line)
        if mark:
            names = set(mark.group(1).split())
            if names - READERS:
                raise ValueError("the loop's template names no reader %s" % ", ".join(sorted(names - READERS)))
            if not names & readers:
                continue
            line = line[mark.end():]
        out.append(line)
    text = " ".join(out)
    missing = sorted(set(SLOT_RE.findall(text)) - set(values))
    if missing or not text:
        raise ValueError("the loop's template has no value for %s" % (", ".join(missing) or "any line"))
    return SLOT_RE.sub(lambda m: values[m.group(1)], text)


def build_prompt(wt, values):
    """The loop as dispatch's build prompt holds it: `values` are dispatch's own (BUILD_VALUES), all of them, each text."""
    if not isinstance(values, dict) or set(values) != BUILD_VALUES or any(not isinstance(v, str) for v in values.values()):
        raise ValueError("--mode build reads dispatch's values as one JSON object of text on stdin: %s"
                         % ", ".join(sorted(BUILD_VALUES)))
    return render({"build"}, dict(values, wt=wt, base="origin/" + values["rv_main"]))
