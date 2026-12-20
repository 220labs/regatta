"""The Course docs a handoff brief names for its steps: one reader, so build-review (where a Redesign? item goes)
and pickup's seed (which base carries the doc) never read a brief differently.

A brief names its doc three ways: a `Steps: S2, S3 of <doc>` line, a `keel step <doc> S<n> …` command it asks the
build to run (keel's own `brief_steps` reads both, with its negation and quoted-thread rules), and a
`Task: Build S<n> of <doc>` line, which keel does not read: a bare `Steps: S<n>` names no doc, and 12 of 31 Steps
lines in the repo's briefs were bare (build-review's S2 build review, round 4). A doc written as a Markdown link,
in angle brackets or in quotes is read as its path (`[docs/x.md](../x.md)` is docs/x.md: a real brief of
2026-11-19, which the old pattern read as `[docs/x.md](../x.md`)."""
import re

# the path: no whitespace, backtick, bracket, paren or quote; one opening mark of a link or quote may lead it
_DOC = r"""[`\[<"']?((?:\./)?[^\s`\[\]()<>"']+\.md)"""
STEPS_DOC_RE = re.compile(r"^Steps:.*?\b(?:of|in)\s+" + _DOC, re.M)
TASK_DOC_RE = re.compile(r"^Task:.*?\bS\d+\b[^\n]*?\b(?:of|in)\s+" + _DOC, re.M)
# the strict Task form a seed gates on: the brief's own step to build, never a doc the build will write
# ("Task: Write the S1 record in docs/record/new.md" names a file no branch has yet)
BUILD_TASK_RE = re.compile(r"^Task:\s*Build\s+S\d+(?:\s*(?:,|and)\s*S\d+)*\s+(?:of|in)\s+" + _DOC, re.M | re.I)


def brief_docs(text, keel=None, strict=False):
    """The docs a brief names for its steps, in order, repeats kept: its `Steps: … of <doc>` line, then keel's own
    reading (`brief_steps`, where `keel` is keel's loaded module), then its `Task: … S<n> … of <doc>` — with `strict`
    (pickup's seed gate) only a `Task: Build S<n> of <doc>`. A doc is as written: relative to the repo, or an
    absolute path (`~` expanded by keel only)."""
    out = [m.group(1) for m in STEPS_DOC_RE.finditer(text or "")]
    if keel is not None:
        try:
            out += [d for d, _ in keel.brief_steps(text or "")]
        except Exception:  # noqa: BLE001  # cq: broad-except keel unread, its own lines still name a doc
            pass
    out += [m.group(1) for m in (BUILD_TASK_RE if strict else TASK_DOC_RE).finditer(text or "")]
    return out
