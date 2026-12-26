"""The side refs' host-free forms, for every reader and writer of them (docs/node-identity-redo-2026-12-22.md).

A side ref's payload (a published intent, a vendor snapshot's message, a ship's pins) named its branch, and a branch
name holds its host's. The host-free form names it by `branch_key`, the SHA-256 of the branch name: a reader that knows
the branch it asks about compares keys. A key hides nothing from someone with a list of hosts; it keeps the word out of
a message or a tree.

Every reader takes both forms. A writer writes the host-free one only where `neutral()` says so: the live limit
`wharf-runs/neutral-side-refs`, off until every host reads both. Stdlib and the core, Python 3.9.
"""
import hashlib
from itertools import dropwhile
import sys

SWITCH = "wharf-runs/neutral-side-refs"


def branch_key(branch):
    return hashlib.sha256(branch.encode("utf-8")).hexdigest()


def filled(record, branch):
    """RECORD, a payload read off BRANCH's own ref, with `branch` in place of the `branch_key` it may carry. None when
    its key is another branch's. A record with no key is returned as it is: its reader judges the `branch` it names."""
    if not isinstance(record, dict) or "branch_key" not in record:
        return record
    if record["branch_key"] != branch_key(branch) or record.get("branch", branch) != branch:
        return None
    return dict({k: v for k, v in record.items() if k != "branch_key"}, branch=branch)


def switch():
    """(`on` or `off`, why its value does not read or None). Unset is off, and so is a value that does not read."""
    try:
        import core_path
        core_path.add()
        import common
    except ModuleNotFoundError:
        return "off", "the regatta core was not found"
    except ImportError as e:   # the core's own refusal: a config dir that is not complete, and what completes it
        return "off", " ".join(str(e).split())
    lines, why = common.config_read(SWITCH)
    value = dropwhile(lambda line: line.startswith("#"), lines or [])   # a comment before the value
    words = " ".join(value).lower().split() or ["off"]
    if not why and (words[0] not in ("on", "off") or words[1:] and words[1][0] not in "#("):   # a note may follow
        why = "reads %r, which is not on or off" % " ".join(words)[:40]
    return ("off", why) if why else (words[0], None)


def neutral():
    """Whether a writer writes the host-free form here."""
    word, why = switch()
    if why:
        print("%s: %s; keeping off" % (SWITCH, why), file=sys.stderr)
    return word == "on"
