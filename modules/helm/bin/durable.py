"""One private JSON state file, read strictly and replaced whole: the Course state's (backlog_course.py) and the board
inbox's (board_inbox.py). The caller holds the file's lock and judges what its fields may hold.

A marker beside the file says it was saved here once, so its absence is a loss and never a first run."""
import json
import math
import os
from pathlib import Path
import tempfile


class Unread(Exception):
    """A file stands there that does not read. Its words name no path: a caller says which file."""


def _unique(pairs):
    if len({k for k, _ in pairs}) != len(pairs):
        raise ValueError("a key stands twice")
    return dict(pairs)


def _finite(word):
    if not math.isfinite(float(word)):
        raise ValueError("no finite number")
    return float(word)


def parse(text, finite=True):
    """TEXT's JSON, or Unread for a torn one, a doubled key, a bare null or, with FINITE, a number no double holds."""
    try:
        value = json.loads(text, object_pairs_hook=_unique, **(dict(parse_float=_finite, parse_constant=_finite) if finite else {}))
    except (ValueError, RecursionError) as e:
        raise Unread("no whole JSON document") from e
    if value is None:
        raise Unread("no JSON value")
    return value


def stands(p):
    """Whether anything stands at P, a link to nowhere included. A folder that may not be searched is Unread, never a no."""
    try:
        os.lstat(p)
    except FileNotFoundError:
        return False
    except OSError as e:
        raise Unread("its folder does not answer") from e
    return True


def read(p, finite=True):
    """P's JSON, None where nothing stands there. A link to nowhere, a folder and bad UTF-8 are Unread, never absent."""
    if not stands(p):
        return None
    try:
        text = Path(p).read_text(encoding="utf-8-sig")
    except (OSError, ValueError) as e:
        raise Unread("the file does not open or is no UTF-8") from e
    return parse(text, finite)


def sync(folder):
    """FOLDER's names on disk: a rename in it outlives a power cut."""
    fd = os.open(folder, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def confirm(p, marker):
    """The file standing at P marked and its folder synced, so the last replacement outlives a power cut. It ends each
    write, and a caller whose write failed part-way asks it again before trusting what it reads."""
    marker.touch()
    sync(p.parent)


def write(p, text, marker):
    """Replace P whole, on disk before this returns: a crash leaves the old file or the new one. An OSError leaves it
    unknown which."""
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".%s." % p.name, dir=p.parent)   # mode 0600: these files hold private words
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, p)
    finally:
        Path(tmp).unlink(missing_ok=True)
    confirm(p, marker)   # after the file: a crash between the two is mended by the next write
