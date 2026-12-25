"""Picks the owner types in chat (`D1: B`) are the answer, recorded with helm's `ask answer`.

docs/chat-picks-gate-redo-2026-12-24.md. One home for the command's form and for what `keel line` says of it: a course
link on this host's localhost (the mirror's address, or memo serve's form) opens on this host alone, and an owner sent
to it from the laptop or the phone typed the picks in chat and was sent to a page again (2026-11-27). Text only: the
callers find `ask` and stay silent where helm is not installed. Stdlib, Python 3.9.
"""
import re
import shlex

LINE_NOTE = " (course local to %s: picks typed in chat are taken too)"
LINE_NOTE_RE = re.compile(r"^ \(course local to [^()\n]*: picks typed in chat are taken too\)")


def command_form(ask: str, owner: str, doc: str = "<doc>") -> str:
    """The command that records one typed pick, as the keel skill gives it. Never a force flag: `ask` refuses an item
    a letter answers already, and that refusal is the reader's to judge."""
    return "%s answer %s D<n> <letter> --from %s --source %s" % (
        ask, doc if doc == "<doc>" else shlex.quote(doc), shlex.quote(owner), shlex.quote(owner + ", chat"))


def line_hint(host: str, who: str, form: str) -> str:
    """What `keel line` tells the session on stderr beside LINE_NOTE."""
    return ("keel line: the course link opens on %s alone; picks %s types in chat are the answer — record each with "
            "`%s`, never ask for them again on a page" % (host, who, form))


def past_note(tail: str) -> str:
    """What follows a line's file link, LINE_NOTE cut from its start, markup before it or not."""
    return LINE_NOTE_RE.sub("", " " + tail.lstrip(" *_."))
