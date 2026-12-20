"""A vendor hold's code, cause and wake (S2 of docs/park-prevention-2026-12-06.md, R5, R6, R8, R16).

Every held, capped or spent vendor end carries one code of a closed table, and each code's row says what follows it:

    merge       a merge of main its builder could not settle      remedy (S3, off until S11): one Claude run, its arm
    sandbox     the builder's sandbox could not commit or check   remedy (S3, off until S11), from its snapshot
    scope-word  a verdict held a confidential scope's name        no vendor turn: S3's pre-flight falls a branch whose
                                                                  name holds one back to Claude; a hold that still
                                                                  arises is the owner's
    ci          CI gave no verdict inside the build's wait        wake `ci`: a sweep reads the tip's CI and queues it again
    cap         the review loop hit its round cap                 vendor-cap-park's fix round, then the owner
    ask         the builder asked a person (a D-item, a relay)    the owner
    no-commit   a fresh build turn returned with HEAD unchanged   the owner (no retry, no wake; noop-build-split S1)
    other       anything else                                     the owner

run-vendor records the code where it ends (`hold_code`, from the exception's class where it has one, else the end's
words); the queue reads that, or classifies the words of an older record the same way. Text alone is a fallback: a
branch may hold any word, so the class wins, bar the scope word, which a class never contradicts.

The sentence a park keeps (`park.why`) is one line of at most 200 characters, scanned as the vendor fence scans a
verdict (a credential shape, a confidential scope's name); one that holds either, or that cannot be judged (the
registry or the scan does not load), is replaced by its code: nothing here writes a scope's name to the fleet ref, a
card or a log (R16).
"""
import re
import sys
from pathlib import Path

CODES = ("merge", "sandbox", "scope-word", "ci", "cap", "ask", "no-commit", "other")
# what follows each code (the design's System): `remedy` is S3's remedy run (dispatch-queue's remedy_op), `preflight`
# its pre-flight fallback (run-vendor's branch_fence), so a `scope-word` hold that still arises parks for the owner
ROWS = {
    "merge": {"road": "remedy", "wake": None},
    "sandbox": {"road": "remedy", "wake": None},
    "scope-word": {"road": "preflight", "wake": None},
    "ci": {"road": "wake", "wake": "ci"},
    "cap": {"road": "owner", "wake": None},
    "ask": {"road": "owner", "wake": None},
    "no-commit": {"road": "owner", "wake": None},
    "other": {"road": "owner", "wake": None},
}
# the wakes a sweep proves (R8): a park naming one files no card until it stays unproved past WAKE_BOUND
SWEEP_WAKES = ("ci",)
WAKE_BOUND = 48 * 3600
# a step a wake queued this many times parks on its next hold for a person, with no wake: a CI slower than the build's
# wait every round would otherwise loop build, wait, wake for good (the S2 build review)
WAKE_MAX = 2
WHY_MAX = 200
# park-prevention S3 (R9): the codes whose hold starts one Claude remedy run of the same job, once per job, code and
# main tip; a second hold of the code on that tip, or the remedy run's own hold, parks for the owner
REMEDY = tuple(c for c, row in ROWS.items() if row["road"] == "remedy")
# S11 must supply the intent judge (documented merges and side-dropping controls) and a checkout/scratch write wall
# before this road may start. No config or environment override: the incomplete launcher is not a live remedy.
REMEDY_READY = False
REMEDY_WAIT = "remedies are disabled pending queue-no-eat S11's intent judge and checkout write boundary"
# run-vendor's pre-flight words for a branch whose own name holds a confidential scope's name (R4): dispatch reads them
# as a fallback to Claude even while a draw stands, since no vendor turn may read that branch
SCOPE_BRANCH = "no vendor turn: the branch's name holds a confidential scope's name"

SCOPE_WORD_RE = re.compile(r"holds a confidential scope name")
# first match wins; the census's patterns (docs/park-prevention-2026-12-06/collect.py), ordered so a cause outranks a
# road word: a cap or a CI wait whose text also names a merge is that cap or wait. The CI wait is the launcher's own
# opening, never a builder's quoted words; a builder's held answer ending on its instructed `WAITING FOR <doc> <D-item>`
# line is an ask (the S2 build review)
WORDS = (
    ("cap", re.compile(r"build-review round cap|review loop ended cap")),
    ("ci", re.compile(r"^(?:held: )?PENDING CI")),
    # a redesign is the launcher's own words (`D<n> redesign in <doc>`, `Redesign?`), never a bare word a branch's
    # topic, a worktree or a builder's answer may hold (the S2 build review's round 3)
    ("ask", re.compile(r"WAITING FOR (?:YOU|\S+\.md\b)|RELAYED TO|\bD\d+ redesign\b|Redesign\?|"
                       r"is answered: a Claude run acts on it")),
    ("merge", re.compile(r"does not merge cleanly|could not merge main|\bmerge run\b|a merge is already open|"
                         r"unsupported submodule conflict|prepared base kept moving|merge of \S+ conflict")),
    # "committed nothing" reads the failures noop-build-split S1 leaves on main's road (a refused continuation, an
    # unreadable resume) and records written before it: a no-commit hold carries its own code
    ("sandbox", re.compile(r"^builder held:|the builder committed nothing|the check could not (?:run|judge)")),
)


def code_of(outcome, words, said=None):
    """The table's code for a vendor end of OUTCOME (`held`, `cap`, `failed`) whose end words are WORDS. SAID is the
    code its launcher recorded (`hold_code`); one off the table is no word. Never raises; `other` when nothing
    reads."""
    text = str(words or "")
    if said == "no-commit":
        text = text.partition("; answer: ")[0]   # quoted builder text is evidence, never classification
    if SCOPE_WORD_RE.search(text):
        return "scope-word"
    if said in CODES:
        return said
    if outcome == "cap":
        return "cap"
    for code, rx in WORDS:
        if rx.search(text):
            return code
    return "other"


def wake_of(code):
    return ROWS.get(code, ROWS["other"])["wake"]


def scope_named(name, text):
    """At least what the publish gate holds: a name of 5 or more characters anywhere, a shorter one at a token's
    start, where only a letter before it makes no start, as at the gate (so "ops" never holds "stops"; "acme" still
    holds "acmecorp", and "v2acme" too). vendorlib's verdict fence reads this one rule."""
    n, t = name.casefold(), text.casefold()
    return n in t if len(n) >= 5 else re.search(r"(?<![a-z])" + re.escape(n), t) is not None


_FENCE = []


def _credentials(text):
    """The credential shapes TEXT holds (the core's fence.leave_text, the vendor fence's own scan), or None when that
    scan does not load: no judgement, which the caller reads as a leak."""
    if not _FENCE:
        try:
            import common   # the caller's core, already on the path (dispatch-queue, run-vendor)
            fence = sys.modules.get("fence") or common.load_source("fence", Path(common.__file__).resolve().parent / "fence.py")
            _FENCE.append(fence.leave_text)
        except Exception:   # noqa: BLE001  # cq: broad-except a scan that does not load judges nothing
            _FENCE.append(None)
    scan = _FENCE[0]
    if scan is None:
        return None
    try:
        return scan(text)
    except Exception:   # noqa: BLE001  # cq: broad-except a scan that crashes judges nothing
        return None


def leaks(text, registry=None):
    """Why TEXT may not leave as a park's sentence, or "": a credential shape, a confidential scope's name, or a scan
    that cannot judge (the registry torn, the credential scan missing). REGISTRY is (registry, unreadable), read
    through the core's read_registry when not given."""
    creds = _credentials(text)
    if creds is None:
        return "the credential scan did not load"
    if creds:
        return "a credential shape"
    if registry is None:
        try:
            import common
            registry = common.read_registry()
        except Exception:   # noqa: BLE001  # cq: broad-except a registry that does not read fences everything
            registry = (None, True)
    reg, bad = registry
    if bad:
        return "the scope registry does not read"
    for name, scope in ((reg or {}).get("scopes") or {}).items():
        if isinstance(scope, dict) and scope.get("confidential") is True and name and scope_named(str(name), text):
            return "a confidential scope's name"
    return ""


def branch_scope(branch, registry=None):
    """park-prevention S3 (R4): why BRANCH may not reach a vendor turn, or "": its name holds a confidential scope's name
    (SCOPE_BRANCH), or the registry does not read (a wait, never a turn on an unjudged name). The name is never said."""
    if registry is None:
        try:
            import common
            registry = common.read_registry()
        except Exception:   # noqa: BLE001  # cq: broad-except a registry that does not read judges nothing
            registry = (None, True)
    reg, bad = registry
    if bad:
        return "the scope registry does not read"
    for name, scope in ((reg or {}).get("scopes") or {}).items():
        if isinstance(scope, dict) and scope.get("confidential") is True and name and scope_named(str(name), str(branch or "")):
            return SCOPE_BRANCH
    return ""


def park_why(text, code, limit=WHY_MAX, registry=None):
    """The sentence a park keeps (R6): TEXT on one line, at most LIMIT characters, or CODE when it is empty or holds
    what may not leave (leaks). The scan reads the whole line before the cut, so a name across the cut is caught."""
    one = " ".join(str(text or "").split())
    if not one:
        return str(code or "")
    if leaks(one, registry):
        return str(code or "")
    return one[:limit]
