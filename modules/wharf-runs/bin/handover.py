#!/usr/bin/env python3
"""A done build's hand-over: read its asks, with narrow exceptions for landing and stamps.

No writes, network, or change to the attended Stop rules. Dispatch also checks the run, review,
mode, switches and origin; the finish re-reads these facts on its own host for its prompt.
"""
import hashlib
import json
import posixpath
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lib"))


def _load_source(name, path):
    """The core's common.load_source, copied for a file that runs without the core: load_module() without
    load_module(), which Python 3.15 removed. The core's check holds the two bodies equal (tests/load_source.py)."""
    import importlib.machinery
    import importlib.util
    import sys
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_file_location(name, str(path), loader=loader)
    mod = sys.modules.get(name)
    fresh = mod is None
    if fresh:
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
    else:
        mod.__spec__, mod.__file__, mod.__loader__ = spec, spec.origin, loader
        if spec.cached is not None:
            mod.__cached__ = spec.cached
    try:
        loader.exec_module(mod)  # cq: path-load the loader itself
    except BaseException:  # cq: broad-except re-raised, a fresh entry dropped first
        if fresh:
            sys.modules.pop(name, None)
        raise
    return sys.modules[name]


def git(top, *args):
    r = subprocess.run(["git", "-C", str(top), *args], capture_output=True, text=True, timeout=30)
    if r.returncode:
        raise ValueError("git %s did not read" % args[0])
    return r.stdout.strip()


def keel_module(path=None):
    if not path:
        import core_path
        core_path.require()
        import common
        path = common.tool("keel")
    if not path:
        raise ValueError("keel is not installed")
    return _load_source("handover_keel", str(path))


def prepared_intent(top):
    peer = Path(__file__).resolve().parent / "build-review"
    br = _load_source("handover_intent", str(peer))
    return br.prepared_intent(top)


def prepared_carried(top):
    """The briefs the preparation carries beside its intent (earlier chained steps', older ones it took)."""
    peer = Path(__file__).resolve().parent / "build-review"
    br = _load_source("handover_intent", str(peer))
    return br.prepared_carried(top) if hasattr(br, "prepared_carried") else []


def _saved_pairs(k, text, top):
    """[(doc, step)] a saved brief's `Steps:` lines name, read against TOP as landing_open reads the tree's brief. An
    older keel takes the text alone, or has only brief_steps, and leaves an absolute path to be cut here."""
    if hasattr(k, "_brief_step_doc"):
        return k.brief_step_pairs(text, top)
    pairs = k.brief_step_pairs(text) if hasattr(k, "brief_step_pairs") else k.brief_steps(text)
    return [(doc[doc.index("/docs/") + 1:] if doc.startswith("/") and "/docs/" in doc else doc, sid) for doc, sid in pairs]


STOOD_GREP = "--grep=^Stood-By: autofinish$"   # the trailer on a line of its own, never a message naming it in prose


def _under(k, it, lines):
    """The lines of text under an item's box, up to the next item, heading, `---` or feedback marker; blank lines and
    keel's own `Picked.` and `Design pass.` marks are left out."""
    under = []
    for line in lines[it["end"]:]:
        if k.item_match(line) or k.STOP_RE.match(line.strip()) or k.is_feedback_marker(line):
            break
        if line.strip() and not k.PICKED_RE.match(line) and not k.DESIGN_PASS_LINE_RE.match(line):
            under.append(line)
    return under


def _item_text(k, it, lines):
    """Everything an item says, question, options, box and the text under it, whitespace folded."""
    own = [line for line in lines[it["start"]:it["end"]] if line.strip()]
    return [" ".join(line.split()) for line in own + _under(k, it, lines)]


def _stand_record(k, it, lines):
    """The stand record an item carries as its last text, whitespace folded, else None. Plain text and `>` lines both
    count as text under the item, bar keel's own `Picked.` and `Design pass.` marks: an owner's undated objection or a
    session's note of another pick below the record leaves the item open. The record names the whole Recommended text
    `stand --apply` copied, never its letter alone: a prose or reworded recommendation has none to compare."""
    under = _under(k, it, lines)
    found = k.STAND_RECORD_RE.fullmatch(under[-1]) if under else None
    if not found or found.group(1).split() != (it["recommended"] or "").split():
        return None
    return " ".join(under[-1].split())


def _stood_by(k, top, sha, name, it, record, now):
    """Did commit `sha` write this item's stand record: standable there, holding the line, its parent's copy not? And
    does the item still say what it said there (`now`, today's _item_text)? A recommendation is often a bare letter, so
    an option or a question rewritten since, or an objection typed above the record, shows only in the whole text."""
    lines, items, _ = k.parse(git(top, "show", "%s:%s" % (sha, name)))
    then = [i for i in items if i["id"] == it["id"]]
    if len(then) != 1 or not k.standable(then, lines)[0] or _stand_record(k, then[0], lines) != record:
        return False
    if _item_text(k, then[0], lines) != now:
        return False
    lines, items, _ = k.parse(git(top, "show", "%s^:%s" % (sha, name)))
    before = [i for i in items if i["id"] == it["id"]]
    return bool(before) and all(record != " ".join(line.split()) for i in before for line in k.replies_under(i, lines))


STOOD_ITEM = "Stood-Item: "   # a curated commit's proof of a stand it folded in: <doc>#D<n> <hash of the item's text>


def _stood_item(name, it, now):
    return "%s%s#%s %s" % (STOOD_ITEM, name, it["id"], hashlib.sha256("\n".join(now).encode()).hexdigest()[:24])


def stood_trailers(k, top, branch, fork):
    """The trailers the preparation adds to its curated commit: one per item of the docs changed since FORK that `stood`
    proves on the history it is about to fold away, its brief's included while the tree still holds it, then those an
    earlier preparation wrote for a doc the tree no longer holds (that brief). Every host that has the branch then has
    the proof."""
    out = []
    for name in git(top, "diff", "--name-only", "-z", "--diff-filter=d", fork, "HEAD", "--", "*.md").split("\0"):
        text = git(top, "show", "HEAD:" + name) if name else ""
        if "Stood " not in text:
            continue
        try:
            lines, items, _ = k.parse(text)
        except k.Stop:
            continue
        out += [_stood_item(name, it, _item_text(k, it, lines)) for it in items if stood(k, top, branch, name, it, lines)]
    kept = set(git(top, "ls-tree", "-r", "--name-only", "-z", "HEAD").split("\0"))
    for line in git(top, "log", "--format=%B", "--grep=^" + STOOD_ITEM, "%s..HEAD" % fork).splitlines():
        if line.startswith(STOOD_ITEM) and line not in out and line[len(STOOD_ITEM):].rpartition("#")[0] not in kept:
            out.append(line)
    return out


def stood(k, top, branch, name, it, lines):
    """The item keel's stand closed: an empty box under `> **Applied.** Stood <date>: no objection by … — <pick>`,
    written by a commit whose `Stood-By: autofinish` is a line of its own. keel's answered() (status, the sweep) counts
    it; yolo_settled does not, as the stand's reply is a session's, not the owner's — so a stood item parked a build
    "open for the owner" while `keel status` read 7 of 7 (remedy-flip, 2026-12-21). Any session can write a `>` line,
    so only what a stand could have written counts (the landing reviews of stood-reads-open): an item keel's
    `standable` takes (`Reversible: yes`, a bare pick, not reopened), the record as its last text (_stand_record), and
    a stand commit that wrote this item's record itself, the item's whole text unchanged since (_stood_by): one on the
    doc for another item proves nothing. `build-review prepare` curates the stand's commit away and names each item it
    proved in the curated commit's `Stood-Item:` trailers, by the hash of its text (stood_trailers): read here too, on
    any host and on any commit, since the one that carries a brief's item never touches the brief. A stand curated
    without one reads open.
    An owner's box or dated reply is yolo_settled's to judge, before this. An older keel without the stand road, or
    a commit that does not read, reads none."""
    needs = ("standable", "stood_answer", "replies_under", "origin_ref", "item_match", "is_feedback_marker", "Stop",
             "STAND_RECORD_RE", "PICKED_RE", "DESIGN_PASS_LINE_RE", "STOP_RE")
    if not all(hasattr(k, n) for n in needs) or not k.standable([it], lines)[0]:
        return False
    record = _stand_record(k, it, lines)
    if not record or k.stood_answer(it, lines)[0] != "stood":
        return False
    try:
        refs = ["HEAD"] + [r for r in [k.origin_ref(top, branch)] if r]
        shas = git(top, "log", "--format=%H", STOOD_GREP, *refs, "--", ":(literal)" + name).split()
        folded = git(top, "log", "--format=%B", "--grep=^" + STOOD_ITEM, *refs).splitlines()
    except (OSError, ValueError, subprocess.SubprocessError):
        return False
    now = _item_text(k, it, lines)
    if _stood_item(name, it, now) in folded:
        return True
    for sha in shas:
        try:
            if _stood_by(k, top, sha, name, it, record, now):
                return True
        except (OSError, ValueError, subprocess.SubprocessError, k.Stop):
            continue   # the doc is absent or does not parse at this commit or its parent: the next may be a stand's
    return False


# A reply that says the item is settled: a lead of the settling word alone, a date at most, closed inside the bold by its
# own `.` or `:` (`**Done.**`, `**Superseded (2026-10-28).**`, `**Revised, 2026-11-02:**`). `**Superseded** by …` is the
# one lead closed outside it. Any other lead (`**Done (partly).**`, `**Done** by half`, `**Fixed** by tomorrow?`) may
# leave the question with the owner, and no list of such words is ever whole. Five spaces after the `>` are a code example.
_LEAD_DATE = r"(?:,? \d{4}-\d\d-\d\d| \(\d{4}-\d\d-\d\d\))?[.:]\*\*"
SETTLING_LEAD_RE = re.compile(r"^\s*>\s{0,4}\*\*(?:(?:Done|Applied|Superseded|Revised|Checked|Void|Fixed|Moot|Accepted"
                              r"|Built)" + _LEAD_DATE + r"|Superseded\*\*(?=\s+by\b))")
# a stand record, whole or damaged, or the undated `Stood: …` a session wrote by hand: what follows `Stood` is a date, a
# mark or nothing. `Applied. Stood up the service`, `Stood-in label` and `Stood 2 labels up` are none.
STAND_LEAD_RE = re.compile(r"^\s*>\s{0,4}\*\*Applied" + _LEAD_DATE
                           + r"\s+[*_]*Stood[*_]*(?=\s*(?:$|[:;.,(—–]|-(?![^\W\d_])|(?:on\s+)?\d{4}-\d))")
# a capital or a date right after the bold (bold italics and a `⚠` too), behind a second `>` as well: a wrap onto
# `**right** edge` is no lead
_BOLD_LEAD_RE = re.compile(r">[\s>]*[*_]?(?:\*\*|__)[*_]?(?:⚠\ufe0f?\s*)?(?:[A-Z]|\d{4}-\d\d-\d\d)")
# a sentence's end, no abbreviation's (`e.g.`, `i.e.`, `a.m.`, `etc.`)
_SENTENCE_END_RE = re.compile(r"(?:[!?…]|(?<!\b\w\.\w)(?<!\betc)(?<!\bvs)(?<!\bcf)\.)[\"'”’)\]*_`]*$")
_LIST_MARK_RE = re.compile(r"^\s*(?:(?:[-*+]|\d+[.)])\s+)+")


def _unlisted(text):
    """A line with its list marks blanked, so the fence `- ```sh` opens is seen at its own column."""
    return _LIST_MARK_RE.sub(lambda m: " " * len(m.group()), text)


def _code_column(k, it, lines):
    """The column at which a line under the item is an indented code example: four past where the item's text starts."""
    m = k.ITEM_RE.match(lines[it["start"]].expandtabs(4))
    return 4 + (len(m.group("indent")) + len(m.group("marker") or "") if m else 0)


def _below(k, it, lines):
    """[(line, block)] for each line under an item's box, up to the next item, heading, `---` or feedback marker outside
    a fence; blank lines and keel's own marks are kept. `block` numbers the item's fenced blocks from 1, a block's own
    fence lines in it, and is 0 outside one: fenced() says only that a line is in some block, so two blocks with nothing
    between them read as one. A block never closed, by the doc's end or by a line left of its fence mark, has its number
    negated: Markdown ends it with the list or the quote it stands in, so what follows may be live text. In a code
    example a fence mark opens none and a `# comment` ends nothing: either would hide what stands below. An item, or a
    heading or marker at the margin, that keel reads as live ends the walk whatever block this walk holds open."""
    core, below, deep = _common(), [], _code_column(k, it, lines)
    opener, indent, block, left, mask = None, 0, 0, set(), core.fenced(lines)
    for n, line in enumerate(lines):
        if n == it["end"]:
            block = 1 if opener else 0
            left.clear()   # the numbers start again here
        column = core.fence_indent(line.expandtabs(4))
        example = n >= it["end"] and column >= deep
        if opener and line.strip() and column < indent and not core.fence_closes(line, opener, indent):
            left.add(block)
            opener = None
        code = opener is not None
        if code:
            if core.fence_closes(line, opener, indent):
                opener = None
        else:
            bare = _unlisted(line.expandtabs(4))
            opener, indent = None if example else core.fence_opener(bare), core.fence_indent(bare)
            if opener:
                code, block = True, block + 1
        if n < it["end"]:
            continue
        stop = k.is_feedback_marker(line) or (k.STOP_RE.match(line.strip()) and not example)
        if not code and (k.item_match(line) or stop) or not mask[n] and (k.item_match(line) or stop and not column):
            break
        below.append((line, block if code else 0))
    if opener:
        left.add(block)
    return [(line, -b if b in left else b) for line, b in below]


def _replies(k, it, lines):
    """[(kind, text, fresh, begins)] for what stands under the item, blank lines left out. Kinds: `line`, a `>` line,
    `fresh` where it starts a quote of its own (first, or below a blank line, plain text, a fenced block or keel's `Picked.` mark), `begins` where a sentence can start there (fresh, below a bare `>` or a quoted fence, or under a
    line that ends one); `block`, a fenced block, once, its text the `>` line right above it or empty; `quoted`, a fence
    inside the quote; `text`, anything outside a quote, a `>` line indented as a code example too, and the end of a quoted
    fence never closed. What a quoted fence holds is the reply's quoted words, so it is left out: a `> **Done.**` there
    is an example, no reply. A code-indented line inside the quote settles nothing, but a bold lead or the owner's name
    in one still takes a settle back: such a line is live text wherever it goes on with the one above it. A `>` line left
    of the one above it may be a quote of its own or a wrap: `fresh` reads "left" there, which takes a settle back and
    ends a quoted fence never closed, but begins no sentence and ends no wrap (_joined). Inside such a fence "left" is left
    of the fence's own `>`. Below a quoted fence that ended unclosed, by a left line or by its column (`torn`), no sentence
    begins until that quote ends: Markdown may still count the words as the fence's. Below a fence outside a quote that was
    never closed (`lost`) none begins in this item: Markdown may count all of it as the fence's."""
    core, out, deep = _common(), [], _code_column(k, it, lines)
    above, fresh, begins, inside, opener, indent, start = "", True, True, 0, None, 0, 0
    torn = lost = False
    for line, block in _below(k, it, lines) + [("", 0)]:
        line = line.expandtabs(4)
        text = line.strip()
        quote = not block and text.startswith(">") and core.fence_indent(line) < deep
        body, left = text[1:] if quote else "", quote and core.fence_indent(line) < start
        if body[:1].strip():
            body = " " + body   # `>x` is `> x`
        if quote:
            fresh, start = fresh or (left and "left"), start if opener and not left else core.fence_indent(line)
        torn = torn and quote   # keel's `Picked.` mark among the fence's words ends no quote
        if opener and (not quote or left or (body.strip() and core.fence_indent(body) < indent)):   # never closed
            out.append(("text", "", True, True))
            opener, torn, start = None, quote, core.fence_indent(line) if quote else start
        if block:
            lost = lost or block < 0
            if block != inside:
                out.append(("block", above if block > 0 else "", False, False))
            above, fresh, inside = "", True, block
        elif opener and body:
            if core.fence_closes(body, opener, indent):
                opener = None
        elif not text:
            fresh = True
        elif quote and not body:
            begins = True   # a paragraph break inside one quote: the reply goes on (docs/ holds seven such replies)
        elif not body:
            out.append(("text", text, fresh, True))
            above, fresh = "", True
        else:
            example, body = core.fence_indent(body) > 4, _unlisted(body)   # `> 1. ```sh` opens a fence, a code example none
            opener, indent = None if example else core.fence_opener(body), core.fence_indent(body)
            if fresh or not opener:
                out.append(("line", text, fresh, (fresh is True or begins) and not torn and not lost))
            if opener:
                out.append(("quoted", "", False, False))
            fresh = bool(k.PICKED_RE.match(text))   # keel's mark is one line: what follows it is no part of it
            above = "" if opener or fresh else text
            begins = bool(opener or _SENTENCE_END_RE.search(text))
    return out


def _joined(rows, n, more=None):
    """The reply line at `n` with the lines its quote wraps onto (at most `more`), up to another bold lead."""
    text = rows[n][1]
    for kind, line, fresh, _ in rows[n + 1:][:more]:
        if kind != "line" or fresh is True or _BOLD_LEAD_RE.match(line):
            break
        text += " " + line[1:].strip()
    return text


def _reply_settles(k, it, lines):
    """Does a `>` reply under the item settle it? Only one led by a settling word (SETTLING_LEAD_RE) does, where a
    sentence begins: a wrap onto `**Done.**` is no lead. keel's answered() takes any `>` line, `> **Taken as recommended
    (A)** — unanswered` too. Whatever else speaks below it takes that back, until a settling reply below that: another
    bold lead (`Reopened`, `Blocked.`, a `Design pass.` whose new options wait for a pick), a `>` quote of its own, a line
    the owner's name signs (at its start, a dash, a list or a second `>` before it at most), plain text, or a fenced block
    that is not the reply's own. A block is the reply's own only right under its `>` line that ends in a colon, closed,
    and only its first, one inside the quote counted: what stands below a block is a quote of its own. A `>` line that
    goes on with the quote above it (its words are not read), a closed quoted fence and keel's `Picked.` mark change
    nothing. An item under `stand --apply`'s record is stood()'s alone: this reader never overrides its refusal."""
    # `— <name>'s answer …` signs nothing, nor does a bullet that only starts with the name; `- <name>` alone does
    name = r"[*_]*%s(?![^\W_]|['’]s\b)[*_]*\s*" % k.OWNER_RE
    signed = re.compile(r">(?:\s*(?:>|[-*+]\s|\d+[.)]\s))*\s*(?:" + name + r"(?:[:,(—–]|\d{4}-|--?\s)|(?:[—–]|--|-(?=\S))\s*"
                        + name + r"|-\s+" + name + r"\.?$)")
    settled, quoted, rows = False, False, _replies(k, it, lines)
    for n, (kind, text, fresh, begins) in enumerate(rows):
        if kind == "block":
            settled = settled and not quoted and text.rstrip("*_").endswith(":")
        elif kind == "quoted":
            quoted = True
        elif kind == "text":
            settled = False
        elif STAND_LEAD_RE.match(_joined(rows, n)):
            return False
        elif SETTLING_LEAD_RE.match(_joined(rows, n, 1)):   # `**Superseded**` may wrap before its `by`
            if begins:
                settled, quoted = True, False
        elif not k.PICKED_RE.match(text) and (fresh or signed.match(text) or _BOLD_LEAD_RE.match(text)):
            settled = False
    return settled


def _doc_at(k, top, ref, name):
    """(lines, items) of the doc as it stands at `ref`, or None: no such doc there, one that does not read or parse, or a
    keel older than what the reply reader asks of it."""
    needs = ("parse", "Stop", "answered", "item_match", "is_feedback_marker", "ITEM_RE", "STOP_RE", "OWNER_RE", "PICKED_RE")
    if not all(hasattr(k, n) for n in needs):
        return None
    try:
        return k.parse(git(top, "show", "%s:%s" % (ref, name)))[:2]
    except (OSError, ValueError, subprocess.SubprocessError, k.Stop):
        return None


def _whole_item(k, it, lines):
    """Everything an item says: its own lines and all that stands `_below` it, keel's marks, blank lines and each line's
    fenced block kept. Only spaces at a line's end and blank lines at the item's end are left out: git() strips the
    last ones a doc has."""
    whole = [(line.rstrip(), 0) for line in lines[it["start"]:it["end"]]]
    whole += [(line.rstrip(), block) for line, block in _below(k, it, lines)]
    while whole and not whole[-1][0]:
        whole.pop()
    return whole


def _cut_short(k, it, lines):
    """Does a heading, `---` or feedback marker at the item's text column end `_below`? keel's own readers end there too, but
    Markdown keeps what follows in the item, so an objection below a `  ### Sam` would go unseen. Left of that column, and
    under an unmarked item at the margin, Markdown ends the item as well. An indented item with no list mark reads cut
    short by a heading at its own indent too: it may stand in an outer list item that holds the heading."""
    rest, column = lines[it["end"] + len(_below(k, it, lines)):], _code_column(k, it, lines) - 4
    return bool(rest and column) and not k.item_match(rest[0]) and _common().fence_indent(rest[0].expandtabs(4)) >= column


def settled_on_main(k, it, lines, there):
    """The item a session's `>` reply settled on main and this branch left alone: that reply was reviewed and landed, so an
    edit elsewhere in the doc asks the owner nothing. `there` is the doc at the base's tip (_doc_at), never the fork
    point: an item main reopened since is open. On both copies keel counts the item answered and _reply_settles takes
    its reply, and the item's whole text is the same: a builder never settles the owner's question by typing a reply, nor
    keeps one settled whose question, option or recommendation it rewrote. An item either copy cuts short (_cut_short) is
    open. The caller keeps a landing question out."""
    if there is None:
        return False
    then = [i for i in there[1] if i["id"] == it["id"]]
    return (len(then) == 1 and all(k.answered(i, text) and _reply_settles(k, i, text) and not _cut_short(k, i, text)
                                   for i, text in ((it, lines), (then[0], there[0])))
            and _whole_item(k, it, lines) == _whole_item(k, then[0], there[0]))


def _doc_asks(k, top, fork, branch, texts, out, main=None):
    """Each changed doc's D-items into `out`'s open and landing lists (facts' item judgement, kept apart
    so facts stays under the quality gate's long-function bound). `main`: the ref whose settled items count
    (settled_on_main), or None, which reads none."""
    blanks = getattr(k, "blanks", None)   # an older keel without scaffold blanks reads none
    for name, text in texts.items():
        # A `keel choice` scaffold with a blank left is open whatever its items read: an unfilled item line parses as
        # no item, and an answered one may keep a blank row. Under docs/ only, as autofinish's `_open_d_items` holds
        # it (the finish review of ad-hoc-decisions S2: the handed and yard roads read this list alone).
        if blanks and name.startswith("docs/") and blanks(text):
            out["open"].append("%s (a scaffold blank)" % name)
            continue
        lines, items, _ = k.parse(text)
        before = subprocess.run(["git", "-C", str(top), "show", "%s:%s" % (fork, name)], capture_output=True, timeout=30)
        old = set()
        if before.returncode == 0:   # absent at the fork: every item is the branch's
            old = {it["id"] for it in k.parse(before.stdout.decode("utf-8"))[1]}
        # an older keel knows none; a Record moved by this branch is read where the fork held it
        closed = k.record_closed(top, "HEAD", name, text, base=fork) if hasattr(k, "record_closed") else set()
        there = _doc_at(k, top, main, name) if main else None
        for it in items:
            if it["id"] in closed:   # a Record's old question, asked of nobody; a banner this branch adds closes none
                continue
            key = "%s %s" % (name, it["id"])
            landing = it["id"] not in old and k.landing_subject(it["title"], branch, implicit=k.build_digest(text))
            # a stood or settled landing question keeps the landing road: its box is empty, so answer_lands would hold it
            if k.yolo_settled(it, lines) or (not landing and (stood(k, top, branch, name, it, lines)
                                                              or settled_on_main(k, it, lines, there))):
                if landing and not answer_lands(it):   # the owner said hold: their word stands
                    out["open"].append(key + " (answered: " + (it["answer"] or "a reply").strip()[:60] + ")")
                continue
            target = "landing" if (landing and not k.reopened(it, lines)) else "open"
            out[target].append(key)
            out["titles"][key] = it["title"]


def facts(top, branch, base, keel=None, session=None, intent=None, carried=None, on_main=False):
    """Only branch-added/changed asks count. An unreadable doc is a hold, never an empty list. A D-item
    reads as an obsolete landing question only where this branch added it: one the doc held at the fork
    point (an owner's, from main) is the owner's decision, open as on main. `on_main` also counts settled an item a
    session's reply settled at `base`'s tip and this branch left alone (settled_on_main); off, such an item is open."""
    top = Path(top)
    k = keel or keel_module()
    intent = intent if intent is not None else prepared_intent(top)
    names = git(top, "diff", "--name-only", "-z", "--no-renames", "--diff-filter=AM", base + "...HEAD", "--", "*.md")
    fork = git(top, "merge-base", base, "HEAD")
    out = {"open": [], "landing": [], "stamps": [], "owed": [], "wip": set(), "titles": {}, "top": str(top.absolute()),
           "relays": [], "asked": []}
    # bin/ask's display omits the document. Its per-worktree record is the identity of that question,
    # including one in an unchanged doc that this branch's diff cannot tell us about.
    try:
        recorded = json.loads((Path(git(top, "rev-parse", "--absolute-git-dir")) / "claude/ask.json").read_text())
        rows = recorded.get("asks", []) if isinstance(recorded, dict) else []
        if isinstance(rows, list):
            mine = [r for r in rows if isinstance(r, dict) and r.get("branch") == branch
                    and (session is None or r.get("session") == session) and not r.get("answered")]
            out["relays"] = [r for r in mine if r.get("verdict") not in (None, "none", "unreachable", "dry-run")]
            # Every question this run put through bin/ask and nobody answered, one that reached nobody included:
            # the ending need not name it, and its doc need not be one this branch changed (judge() holds on it).
            # This run's own session only: an earlier session's relay may have been answered through a resume
            # run that never set `answered` (the landing review's pick A, 2026-11-06).
            out["asked"] = [r for r in mine if r.get("verdict") != "dry-run"]
    except (OSError, ValueError):
        pass   # a title-only relay with no readable record holds
    texts = {name: (top / name).read_text() for name in filter(None, names.split("\0"))}
    # the briefs an earlier chained step's preparation carried hold as main held them on the branch (round 2's item 8)
    saved = ([intent] + list(prepared_carried(top) if carried is None else carried)) if intent else []
    for rel, text in saved:
        texts.setdefault(rel, text)
    _doc_asks(k, top, fork, branch, texts, out, base if on_main else None)
    # Every step the brief names that its doc does not mark done. Only waived() may excuse one,
    # and only as a status mark: an unstarted or missing step is unfinished work, and holds.
    open_steps = list(k.landing_open(top, base))
    # A done step that names a must `not met:` (keel-requirements S6, D2-B) is refused by G4's `keel landing`: it holds
    # here too, never as a waivable stamp (a done step is no `wip`). An older keel without landing_unmet reads none.
    cuts = [(doc, sid, "done, but names %s, a must, not met — %s" % (rid, why or "no reason given"))
            for _, doc, sid, rid, why in (k.landing_unmet(top, base) if hasattr(k, "landing_unmet") else ())]
    # Preparation removed the original brief from the branch's tree. The caller
    # supplies its validated source text; never open a source-host receipt path.
    seen = {(doc, sid) for _, doc, sid, _ in open_steps}
    for rel, text in saved:
        # `Steps:` lines only, as G4 reads a brief on the tree: brief_steps also counts a `keel step <doc> S<n>` command
        # the text mentions, so after curation a step that never held the hand-over held it (the D5-A round's build
        # review); an older keel without brief_step_pairs keeps the old reader
        for doc, sid in _saved_pairs(k, text, top):
            if (doc, sid) in seen:
                continue
            seen.add((doc, sid))
            try:
                doc_lines = (k._brief_doc_lines(top, doc) if hasattr(k, "_brief_doc_lines")
                             else (top / doc).read_text().split("\n"))
                steps = {x["id"]: x for x in k.keel_parse(doc_lines)["steps"]}
            except (OSError, UnicodeDecodeError):
                open_steps.append((rel, doc, sid, DOC_ABSENT))
                continue
            step = steps.get(sid)
            if step is None:
                open_steps.append((rel, doc, sid, "no such step in its Action plan"))
            elif step["status"] not in ("done", "superseded"):
                open_steps.append((rel, doc, sid, step["status_text"] or "no status"))
            elif step["status"] == "done" and hasattr(k, "must_cuts"):
                cuts += [(doc, sid, "done, but names %s, a must, not met — %s" % (rid, why or "no reason given"))
                         for rid, why in k.must_cuts(top / doc, doc_lines, step)]
    for _, doc, step, why in open_steps:
        if why == DOC_ABSENT and (doc.startswith(("/", "~")) or ".." in doc.split("/")):
            why = "the brief names %s, a path outside this worktree" % doc   # never the waivable "not on this branch"
        elif why == DOC_ABSENT and any((top / d).exists() for d in (doc, doc.rstrip(".,;:)"))):
            why = "the brief names %s, which is on this branch but does not read as its Course doc" % doc
        elif why != DOC_ABSENT:
            try:
                st = {x["id"]: x for x in k.keel_parse((top / doc).read_text().split("\n"))["steps"]}.get(step)
            except (OSError, UnicodeDecodeError):
                st = None
            if st and st.get("status") == "wip":   # keel's word for started and not done: built, its stamp owed
                out["wip"].add((doc, step))
        out["stamps"].append("%s %s — %s" % (doc, step, why))
        out["owed"].append((doc, step, why))
    for doc, step, why in dict.fromkeys(cuts):
        out["stamps"].append("%s %s — %s" % (doc, step, why))
        out["owed"].append((doc, step, why))
    return out


PLAIN_LAND = re.compile(r"(?:yes|(?:land|launch|merge|ship|finish)(?:\s+(?:it|now|this branch|the branch|this build))*)", re.I)


def answer_lands(it):
    """The owner's answer picks landing only as a bare option letter whose option is a plain land, or a bare
    yes or land; every other answer (a hold, a condition, a free word, a dated reply) is the owner's, and holds."""
    answer = (it.get("answer") or "").strip().rstrip(".!")
    if re.fullmatch(r"[A-Z]", answer):
        answer = dict(it.get("options") or []).get(answer, "").strip().rstrip(".!")
    return bool(PLAIN_LAND.fullmatch(answer))


DOC_ABSENT = "the doc is not on this branch"   # keel's landing_open reason: no stamp can be made here


OWED_WORD = re.compile(r"[\w./-]{1,200}\.md S\d{1,4}")   # dispatch-queue's: what a queued finish may carry


def waivable(row, said, wip):
    """One owed (doc, step, why) row: its doc is truly off this branch, or `said` names it and keel reads the
    step as `wip` (built, its stamp owed); not started, blocked, no status or no such step always holds, and
    so does a doc no queued finish could carry (the queue's OWED_WORD), so both roads judge alike."""
    if not OWED_WORD.fullmatch("%s %s" % row[:2]):
        return False
    return row[2] == DOC_ABSENT or ((row[0], row[1]) in wip and said(row))


def doc_path(doc, top=""):
    """One spelling for a document under this checkout; an outside path stays outside it."""
    if not top:
        return posixpath.normpath(doc)
    root = Path(top).resolve()
    path = (root / doc).resolve()
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def named(line, row, top=""):
    """The closing line names this one stamp exactly: its step and its doc, in the stamp grammar."""
    payload = (line or "").split(" — ", 1)[-1].strip().strip("` .")   # stamp_only's own cut: a closing period is no word
    doc, step = row[0], row[1]
    ids = re.findall(r"(?<![/\w])S\d+(?![\w.])", payload)
    docs = [d.strip("`") for d in re.findall(r"[^\s`]+\.md", payload)]
    return step in ids and any(doc_path(d, top) == doc_path(doc, top) for d in docs)


def waived(data, kind, line):
    """(waived, held): a stamp is waived only when its doc is not on this branch, or when the run's
    ⏳ line is a stamp-only wait that names that doc and step; every other open step holds."""
    top = data.get("top", "")
    stamp_wait = kind == "pending" and stamp_only(line, data["stamps"], top=top)
    out, held = [], []
    for row in data.get("owed", []):
        (out if waivable(row, lambda r: stamp_wait and named(line, r, top), data.get("wip", ())) else held).append(row)
    return out, held


def stamp_line(line):
    """The ⏳ line is a stamp wait in the grammar below, whatever is owed."""
    return bool(line) and stamp_only(line, None, grammar_only=True)


def stamp_only(line, stamps, grammar_only=False, top=""):
    """Accept one explicit stamp wait, never 'review then stamp' or an unrelated pending task."""
    if (not stamps and not grammar_only) or not line:
        return False
    payload = line.split(" — ", 1)[-1].strip().strip("` .")
    # A small grammar: naming another activity alongside a stamp must keep the run held.
    matched = re.fullmatch(
        r"(?:the )?(?:keel step\s+`?[^\s`]+\.md`?\s+S\d+\s+done"
        r"(?:\s+--branch\s+[A-Za-z0-9_./-]+)?(?:\s+--stamp)?(?:\s+--branch\s+[A-Za-z0-9_./-]+)?|"
        r"(?:step )?stamp(?:\s+S\d+)?(?:\s+(?:in|of|for)\s+`?[^\s`]+\.md`?)?|"
        r"stamps? owed\s*[:—-]?\s*`?[^\s`]+\.md`?\s+S\d+(?:\s*,\s*S\d+)*)"
        r"(?:\s*[—:;-]\s*(?:the )?(?:doc (?:is )?not on (?:main|this branch)|"
        r"could not (?:make|write) (?:the )?stamp|stamp (?:is )?owed))?", payload, re.I)
    if not matched or grammar_only:
        return bool(matched)
    ids = re.findall(r"(?<![/\w])S\d+(?![\w.])", payload)
    docs = re.findall(r"[^\s`]+\.md", payload)
    pairs = [s.split(" — ", 1)[0].rsplit(" ", 1) for s in stamps]
    return bool(ids or len(stamps) == 1) and all(
        any((not doc or doc_path(doc, top) == doc_path(d, top)) and (not sid or sid == step) for d, step in pairs)
        for doc in (docs or [""]) for sid in (ids or [""]))


def recorded_next(state, repo, branch, session, queue):
    """A continuation belongs to this run's marker or running queue entry, never to its reply alone."""
    if Path(str(state) + ".next").exists():
        return True
    if not session:
        return False
    from queue_holds import Holds
    holds = Holds(queue)
    entries, bad, _ = holds.read()
    if entries is None or (bad and holds._store_holds(repo, branch, bad)):
        return False
    return any(e.get("state") == "running" and e.get("session") == session
               and isinstance(e.get("next"), dict) and e["next"] for e in holds._of(repo, branch))


_FENCE_RE = re.compile(
    r"^(?:(?P<o>`{3,})[^`\n]*\n(?:(?:[^\n]*\n)*?(?P<c> {0,3}(?P=o)`*[ \t]*(?=\n|\Z))|.*\Z)"
    r"|(?P<s>[ \t>*+\-.0-9)]*(?:`{3,}|~{3,}|<))[^\n]*)", re.M | re.S)
_SPAN_RE = re.compile(r"\\[^\n]|(?P<bad>^[ \t>*+\-.0-9)]*(?: {4}|\t)|[<\[])|(?P<bt>`+)(?!`)(?P<body>[^\n|]+?(?<!`)(?P=bt)(?!`))?", re.M)
# A quoted line, and all of it before its first word: only a letter or a digit that numbers no list ends the opener, so a
# blank, bullet, table bar or emoji nobody listed holds. A line holding a break common.ending() splits at is no quote.
_QUOTE_RE = re.compile(r" {0,3}>(?=[ \t>]|$)")
_QUOTE_OPEN_RE = re.compile(r" {0,3}>(?:&(?:#\d+|#[xX][0-9a-fA-F]+|[A-Za-z]+);|(?:\d{1,9}|[A-Za-z])[.)]|[^\w\n]|_)*")
_BREAK_RE = re.compile("[\v\f\x1c-\x1e\x85\u2028\u2029]")


def _has_stop_mark(text: str) -> bool:
    """True when TEXT holds ⚠ outside closed column-0 backtick fences, clean single-line code spans, and mid-line `>` quotes."""
    norm, out, pos = (text or "").replace("\r\n", "\n").replace("\r", "\n"), [], 0
    for m in _FENCE_RE.finditer(norm):
        if m.group("s") or (not m.group("c") and "⚠" in m.group(0)):
            return True
        out.append(norm[pos:m.start()])
        pos = m.end()
    for p in (p for p in re.split(r"\n(?:[ \t]*\n)+", "\n\n".join(out + [norm[pos:]])) if "⚠" in p):
        i, le, quoted, open_end = 0, 0, False, 0

        def live(start: int, end: int) -> bool:
            nonlocal le, quoted, open_end
            while (k := p.find("⚠", start, end)) != -1:
                if k >= le:
                    ls = p.rfind("\n", le, k) + 1
                    nl = p.find("\n", k)
                    le = len(p) if nl == -1 else nl
                    quoted = bool(_QUOTE_RE.match(p, ls, le)) and not _BREAK_RE.search(p, ls, le)
                    open_end = _QUOTE_OPEN_RE.match(p, ls, le).end() if quoted else 0
                if not quoted or k <= open_end:
                    return True
                start = k + 1
            return False

        for t in _SPAN_RE.finditer(p):
            if t.group("bad") or (t.group("bt") and not t.group("body")) or live(i, t.start() if t.group("body") else t.end()):
                return True
            i = t.end()
        if live(i, len(p)):
            return True
    return False


def reply_stop(text, ending, problem=False):
    """The reply's own holds, read from TEXT alone (no build facts), or empty: a ⚠ stop, a Do-this-now step, a note
    for the owner, work moved elsewhere. judge() asks them first; dispatch-queue's lander asks them of a build no
    hand-over judged (a `no-handover` park: park-prevention S5's review), with no facts to read. PROBLEM also reads
    judge()'s text-only closing-line problem last (the lander's ask, S5's narrow review); judge() leaves it off and
    asks it in its own place, so its first reason stays as it was."""
    kind, line, issue = ending(text)
    common = sys.modules.get(getattr(ending, "__module__", "")) or _common()
    if text and "⚠" in text and _has_stop_mark(text):
        return "its last reply contains a ⚠ stop"
    if common.do_this_now_block(text):
        return "its last reply hands the owner a Do-this-now step"
    if kind == "done" and line == common.FINISH_LINES[1]:
        return "its last reply leaves a note for the owner: " + (line or "")
    if kind == "done" and line not in (common.FINISH_LINES[0],) + tuple(common.DECLARED_LINES):
        return "its last reply moved its work elsewhere: " + (line or "")
    if problem and issue:
        return "its closing line is incomplete or followed by more work"
    return ""


def bare_closing_line(text: str, ending: object) -> bool:
    """True when the one closing line TEXT attempts is its last: a bare WAITING FOR SOMETHING or WAITING FOR NOTHING line
    with no reason after it. ending() names the last line alone, so a bare WAITING FOR YOU above it is looked for here."""
    problem = ending(text)[2]
    if not (isinstance(problem, tuple) and len(problem) == 2 and problem[0] == "unknown"):
        return False
    common = sys.modules.get(getattr(ending, "__module__", "")) or _common()
    raws = (text or "").splitlines()
    if sum(1 for raw, inside in zip(raws, common.fenced(raws)) if not inside and common._OPENER_RE.match(common.bare(raw.strip()))) != 1:
        return False
    mark, stripped = common.mark_of(problem[1]).rstrip("|"), common.bare(problem[1])
    for prefix, want in ((common.PENDING_PREFIX, common.MARKS["pending"]), (common.IDLE_PREFIX, common.MARKS["idle"])):
        if mark in ("", want) and re.fullmatch(re.escape(prefix.split(" — ", 1)[0]) + r"(?:\s*[—–-]+|\.)?", stripped):
            return True
    return False


def judge(text, data, ending, next_branch=None, bare_closing=False):
    """A hold reason, or empty. NEXT_BRANCH is supplied only for this run's recorded continuation. BARE_CLOSING excuses
    only a bare WAITING FOR SOMETHING or WAITING FOR NOTHING line with no reason after it (a clean vendor build whose
    last turn's typed result is `done`); every other closing-line fault and reply hold still holds."""
    kind, line, problem = ending(text)
    stop = reply_stop(text, ending)
    if stop:
        return stop
    if data["open"]:
        return "open for the owner: " + "; ".join(data["open"])
    top = data.get("top", "")
    unanswered = ["%s %s" % (doc_path(r["rel"], top), r.get("item")) if isinstance(r.get("rel"), str) else
                  "%s (no doc recorded)" % r.get("item") for r in data.get("asked", [])]
    unanswered = [x for x in unanswered if x not in data["landing"]]
    if unanswered:
        return "its relayed or waiting question has no settled answer: " + "; ".join(unanswered) + " (relayed, unanswered)"
    if problem and not (bare_closing and bare_closing_line(text, ending)):
        return "its closing line is incomplete or followed by more work"
    held = waived(data, kind, line)[1]
    if held:
        return "its brief names open steps: " + "; ".join("%s %s — %s" % row for row in held)
    if kind in ("waiting", "relayed"):
        # Every referenced D-item must be one of the landing questions; a relayed real ask
        # outside the changed docs is not cleared by a landing D1 elsewhere on the branch.
        refs = re.findall(r"\bD\d+\b", line or "")
        if not data["landing"] or not refs:
            return "its last reply stops for the owner: " + (line or "")
        titles = data.get("titles", {})
        relay = re.fullmatch(r"RELAYED TO \S.* — (D\d+), (.+)", line or "")
        if kind == "relayed" and relay:   # bin/ask's relay line: the item and its title, no doc
            hits = [r for r in data.get("relays", []) if r.get("item") == relay.group(1)
                    and isinstance(r.get("title"), str) and r["title"][:60].strip() == relay.group(2).strip()]
            if len(hits) == 1:
                row = hits[0]
                doc = row.get("rel")
                if isinstance(doc, str):
                    key = "%s %s" % (doc_path(doc, data.get("top", "")), row["item"])
                    if key in data["landing"] and titles.get(key, "")[:60].strip() == relay.group(2).strip():
                        return ""
            return "its relayed or waiting question has no settled answer: " + (line or "")
        said = (line or "").replace("`", "").replace("[", "").replace("]", "")
        mentioned = re.findall(r"[\w./~-]+\.md", said)
        paths = {}
        for doc in mentioned:   # one spelling, as named() and the relay read it: a resolved or linked top alike
            paths[doc] = doc_path(doc[2:] if doc.startswith("./") else doc, data.get("top", ""))
        allowed = {x.rsplit(" ", 1)[0] for x in data["landing"]}
        if not paths or any(rel not in allowed for rel in paths.values()):
            return "its relayed or waiting question has no settled answer: " + (line or "")
        for ref in refs:
            docs = [x.rsplit(" ", 1)[0] for x in data["landing"] if x.endswith(" " + ref)]
            if not any(rel in docs and (re.search(r"\b" + ref + r"\s+(?:of|in)\s+" + re.escape(doc), said)
                                       or re.search(re.escape(doc) + r"(?:#|:\s*|\s+)" + ref + r"\b", said))
                       for doc, rel in paths.items()):
                return "its relayed or waiting question has no settled answer: " + (line or "")
        # The line may say nothing beyond those landing refs: a second ask or a manual step in its
        # prose ("…, and paste the token") is the owner's, whatever D-ref rides beside it.
        rest = said.split(" — ", 1)[1] if " — " in said else said
        for x in data["landing"]:   # bin/ask's WAITING line: `D1 in <doc> (<its title[:60]>)`
            t = titles.get(x, "")[:60].replace("`", "").replace("[", "").replace("]", "")
            if t:
                rest = rest.replace("(" + t + ")", " ")
        for doc in sorted(paths, key=len, reverse=True):
            for ref in refs:
                rest = re.sub(r"\b" + ref + r"\s+(?:of|in)\s+" + re.escape(doc), " ", rest)
                rest = re.sub(re.escape(doc) + r"(?:#|:\s*|\s+)" + ref + r"\b", " ", rest)
        if re.sub(r"\b(?:and|the)\b|[\s,;.&()]+", "", rest, flags=re.I):
            return "its relayed or waiting question says more than its landing question: " + (line or "")
    elif kind in ("pending", "lander") and not stamp_only(line, data["stamps"], top=data.get("top", "")) and not (not data["stamps"] and stamp_line(line)):
        if kind == "pending" and next_branch and re.fullmatch(
                r"queued " + re.escape(next_branch) + r" \((?:force|high|normal|low)\); "
                r"the next step waits for a run to end; the skipper finishes it", (line or "").split(" — ", 1)[-1]):
            return ""
        return "its last reply waits on its own work: " + (line or "")
    return ""


def _common():
    import core_path
    core_path.require()
    import common
    return common


def finish_note(top, branch, base, keel=None, owed=None):
    """The finish's prompt note. `owed`: the "doc step" pairs dispatch's judge waived on the run's
    closing line (HANDOVER_OWED); without it only a doc absent from the branch is waived here."""
    data = facts(top, branch, base, keel)
    said = set(filter(None, (owed or "").split("\n"))) if isinstance(owed, str) else set(owed or ())
    notes = ["This is a done build handed to its landing. Never ask whether to land it."]
    if data["landing"]:
        notes.append("Before the open-items gate, remove these obsolete landing questions from the build digest "
                     "(do not invent owner answers): " + "; ".join(data["landing"]) + ".")
    ok = [r for r in data["owed"] if waivable(r, lambda x: "%s %s" % x[:2] in said, data["wip"])]
    if ok:
        notes.append("Stamp owed: " + "; ".join("%s %s — %s" % r for r in ok) + ". These are the build's missing "
                     "status marks. Carry each doc and step into the PR body as owed; do not wait for a stamp or "
                     "write it on another branch. This hand-over may pass the open-step gate with these stamps "
                     "owed, and only these. All implementation, review and other open-item gates still apply.")
    rest = [r for r in data["owed"] if r not in ok]
    if rest:
        notes.append("Still open, and the open-step gate holds them: " + "; ".join("%s %s — %s" % r for r in rest) + ".")
    return "\n".join(notes)


FIX_ROUND_HEAD = re.compile(r"^## Fix round\b")
SECTION_HEAD = re.compile(r"^#{1,2} ")   # a level-1 heading (a next step's brief written after it) ends a section too
CONTINUE_SECTION = re.compile(r"^## Continue from here\b")   # dispatch-queue's, on a cut run's brief handed back
D_SECTION = re.compile(r"^## D-list\b")   # a stop's D-items, in keel's `- **D<n> — …**` lines under their own heading
# the owner's Open feedback as its own heading, which keel keeps last: a stop doc's insert writes its section above it
# (keel's stop_docs.insert), so a trailing one hides no fix round (logbook #2614)
FEEDBACK_SECTION = re.compile(r"^ {0,3}#{1,6}\s+(?:\d+(?:\.\d+)*\.?\s+)?[*_]*open feedback\b", re.I)
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
HEADING_ITEM = re.compile(r"^#{3,6}\s+\**D\d+\**\s*[—–\-.:]")   # a D-item written as a heading: keel reads none
BLOB = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")


def fenced(text):
    """TEXT's lines, each with whether it is fenced code or a fence, as CommonMark fences it: a backtick or tilde run of
    three or more, closed only by a run of the same character at least as long with nothing after it."""
    fence = None
    for line in (text or "").splitlines():
        m = FENCE.match(line)
        if fence:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) and not m.group(2).strip():
                fence = None
            yield line, True
        elif m and not (m.group(1)[0] == "`" and "`" in m.group(2)):
            fence = m.group(1)
            yield line, True
        else:
            yield line, False


def unfenced(text):
    """TEXT's lines outside fenced code."""
    return (line for line, code in fenced(text) if not code)


# a D-item's own line, in keel's bold forms (`- **D4 — …`, `1. **D4 — …`, `**D4 — …`) or as a heading: a task that cites
# a decision (`- **D9-A** keep it`) is none
WORK_ITEM = re.compile(r"\s*(?:(?:(?:[-*]|\d+\.)\s+)?\*\*|#{3,6}\s+\**)D\d+\**\s*[—–:.-]\**(?:\s|$)")

# the hand-back dispatch-queue writes: a section a person heads `## Continue from here` is work
HANDED_BACK = re.compile(r"^## Continue from here \(requeued ")


def work_of(text):
    """A digest of what a brief's TEXT asks for, less what tools append to it (a cut run's hand-back, D-items and their
    answers with the heading `build-review redesign` writes over one, feedback), so an answered or restored brief is the
    same work, and a next step's is not, nor one a section was added to since, a fix round's among them: whatever stands
    under any other heading counts, wherever it stands, and its fenced code. Plain text under a D-item reads as the
    item's. "" for no text."""
    asks, own = [], True
    for line, code in fenced(text):
        if not code:
            if line.startswith("### Redesign? — ") or any(
                    h.match(line) for h in (WORK_ITEM, HANDED_BACK, D_SECTION, FEEDBACK_SECTION)):
                own = False
            elif re.match(r"#{1,6} ", line):
                own = True
        if own:
            asks += line.split()
    return hashlib.sha256(" ".join(asks).encode("utf-8", "replace")).hexdigest()[:16] if asks else ""


def names_fix_round(text):
    """True when a `## Fix round …` heading stands anywhere in TEXT, whatever follows it; a fenced one is a quote."""
    return any(FIX_ROUND_HEAD.match(line) for line in unfenced(text))


def fix_round(text):
    """True when a brief's last `#` or `##` section is a `## Fix round …` one, bar a `## D-list` a stop may write after
    it (its D-items in keel's `- **D<n> — …**` lines, which keel reads; a heading-form item, `## D<n>` or `### D<n>`,
    keel never reads, so it makes no fix round and the switch, a person, decides): the section /finish's review stop appends to the branch's brief (or writes as a
    new brief) before it stops (the finish skill, step 1; autofinish-run's fix_round_line). A brief with no such
    section, or one whose fix round is followed by another `#` or `##` section (a next step written over it), is no
    fix round.
    Fenced code is skipped (unfenced), so a quoted heading never counts. A trailing Open
    feedback heading (FEEDBACK_SECTION), the owner's, is skipped as a D-list is."""
    heads, heading_item, in_round = [], False, False
    for line in unfenced(text):
        if SECTION_HEAD.match(line):
            heads.append(line)
            if FIX_ROUND_HEAD.match(line):
                heading_item, in_round = False, True   # judged from the last fix round's head on
            elif not (D_SECTION.match(line) or FEEDBACK_SECTION.match(line)):
                in_round = False
        elif in_round and HEADING_ITEM.match(line):
            heading_item = True
    while heads and (D_SECTION.match(heads[-1]) or FEEDBACK_SECTION.match(heads[-1])):
        heads.pop()
    return bool(heads and FIX_ROUND_HEAD.match(heads[-1])) and not heading_item


PARK_HEAD = re.compile(r"^#{2,3} Build fix round\b")   # build-review park's section (### under a landing's fix round)


def any_fix_round(text):
    """True when the brief's last section is a fix round of either kind: build-review park's `## Build fix round` (`###`
    under a landing's fix round), or a stopped landing's `## Fix round` (fix_round). Fenced code never counts."""
    heads, fence = [], None
    for line in (text or "").splitlines():
        m = FENCE.match(line)
        if fence:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) and not m.group(2).strip():
                fence = None
        elif m and not (m.group(1)[0] == "`" and "`" in m.group(2)):
            fence = m.group(1)
        elif re.match(r"^#{1,3} ", line):
            heads.append(line)
    # park writes its section above a trailing Open feedback heading (keel's stop_docs.insert): that heading,
    # the owner's, is no next section (logbook #2614)
    while heads and FEEDBACK_SECTION.match(heads[-1]):
        heads.pop()
    return bool(heads and PARK_HEAD.match(heads[-1])) or fix_round(text)


def fixes_owed(text):
    """True when the work a brief asks for is a round of fixes, for the choice of model alone: its last section, past any
    D-list, Open feedback and requeue note, is a landing's fix round or a parked build's. Wider than any_fix_round, whose
    readers act on the round itself: a cut run handed back (`## Continue from here`) still fixes, whatever its D-items."""
    heads = [line for line in unfenced(text) if SECTION_HEAD.match(line)
             and not any(r.match(line) for r in (D_SECTION, FEEDBACK_SECTION, CONTINUE_SECTION))]
    return bool(heads and (FIX_ROUND_HEAD.match(heads[-1]) or PARK_HEAD.match(heads[-1])))


def fix_heads(text):
    """TEXT's fix round headings outside fenced code, in order: every round a park or a stopped landing wrote in it."""
    return [line for line in unfenced(text) if PARK_HEAD.match(line) or FIX_ROUND_HEAD.match(line)]


def same_fix_round(older, newer):
    """Whether NEWER is the brief OLDER with its last fix round still as it was written: the same headings, a day's second
    round over a rewritten brief having one alike, and each line of the round still there. An answer fills a `➤` line
    and a note adds its own, so neither ends the round."""
    def lines(text):
        kept, on = set(), False   # the last round's own lines, up to the next section
        for line, code in fenced(text):
            if not code and (PARK_HEAD.match(line) or FIX_ROUND_HEAD.match(line)):
                kept, on = set(), True
            elif not code and re.match(r"#{1,2} ", line):
                on = False
            elif on and "➤" not in line:
                kept.add(line.strip())
        return kept
    return fix_heads(older) == fix_heads(newer) and lines(older) <= lines(newer)


def fix_kind(text):
    """Whose round of fixes a brief asks for (fixes_owed): `build` a parked build's, `landing` a stopped landing's, by its
    last fix heading; None for any other brief."""
    return None if not fixes_owed(text) else "build" if PARK_HEAD.match(fix_heads(text)[-1]) else "landing"


# review-vendors (the landing half of S4 and S6): a vendor landing review round is a fix round whose section carries
# this line, written by `build-review landing-review --write`: the CLI that reviews, and the tip whose code it was asked
# to review. Its loop reads the whole diff, fixes what it confirms and hands the landing on as any fix round does.
LANDING_LINE = re.compile(r"^Review: landing (codex|antigravity) ([0-9a-f]{7,64})\s*$")
# the code the round was written for (build-review's code_patch at its tip), on a line of its own so a reader of
# LANDING_LINE that predates it still finds the round: where the tip is gone (a curated, rebased branch on another
# host), the owed-round check compares this instead
LANDING_PATCH = re.compile(r"^Review-patch: ([0-9a-f]{64})\s*$")
BUILD_FIX_ROUND_HEAD = re.compile(r"^### Build fix round\b")


def landing_review(text):
    """(cli, tip) when a brief is a fix round (fix_round) whose last `## Fix round` section holds a `Review: landing
    <cli> <tip>` line outside fenced code (and no later `### Build fix round` from `build-review park`), else None:
    run-vendor skips its build turn for it, dispatch's Claude road refuses it (a vendor landing review never runs on
    Claude), and the lander's round names its CLI."""
    got = landing_round(text)
    return got[:2] if got else None


def landing_round(text):
    """landing_review's (cli, tip) plus that section's `Review-patch: <digest>` (None when it has none): the code
    digest build-review's landing_owed compares when the tip is not in the clone."""
    if not fix_round(text):
        return None
    got, patch, fence, in_round = None, None, None, False
    for line in (text or "").splitlines():
        m = FENCE.match(line)
        if fence:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) and not m.group(2).strip():
                fence = None
            continue
        if m and not (m.group(1)[0] == "`" and "`" in m.group(2)):
            fence = m.group(1)
            continue
        if FIX_ROUND_HEAD.match(line):
            got, patch, in_round = None, None, True   # the last fix round's own line, never an earlier round's
        elif BUILD_FIX_ROUND_HEAD.match(line):
            got, patch, in_round = None, None, False  # build-review park's fix round or ask supersedes the landing round
        elif SECTION_HEAD.match(line):
            in_round = False
        elif in_round:
            lm = LANDING_LINE.match(line)
            pm = LANDING_PATCH.match(line)
            if lm and got is None:
                got = (lm.group(1), lm.group(2))
            elif pm and patch is None:
                patch = pm.group(1)
    return (got[0], got[1], patch) if got else None


def fix_round_brief(top, ref, topic, blob=None):
    """Whether the brief at `ref` stands for a fix round (framework-overhead S11): True, False, or None when `ref` is
    not readable in `top` (a tip this clone has not fetched yet: the caller judges again where it is). Without `blob`,
    the brief dispatch reads at `ref` (its own `brief_re`: the newest docs/handoff/<date>-<topic>.md) is a fix round's
    (fix_round). With `blob`, the brief a run started from (dispatch's DISPATCH_BRIEF): that blob is a fix round's and
    some commit up to `ref` wrote it as the topic's brief, so a round that later appends to its own brief keeps it.
    What will not read is no fix round: the landing switch then decides, as before."""
    pat = re.compile(r"^docs/handoff/[0-9]{4}-[0-9]{2}-[0-9]{2}-%s\.md$" % re.escape(topic))
    try:
        listed = git(top, "ls-tree", "-r", "--name-only", ref, "--", "docs/handoff")
    except (ValueError, OSError, subprocess.SubprocessError):
        return None
    try:
        names = sorted(n for n in listed.splitlines() if pat.match(n))
        if not names:
            return False
        if blob is None:
            return fix_round(git(top, "show", "%s:%s" % (ref, names[-1])))
        if not BLOB.fullmatch(str(blob)) or not fix_round(git(top, "cat-file", "blob", blob)):
            return False
        raw = git(top, "log", "-m", "--raw", "--no-abbrev", "--format=", ref, "--", *names)   # -m: a merge may write it
        return any(len(f) >= 4 and f[3] == blob for f in (line.split() for line in raw.splitlines()))
    except (ValueError, OSError, subprocess.SubprocessError):
        return False


def brief_off_tip(top: object, tip: str, topic: str) -> bool:
    """Whether TIP, which this clone holds, carries no brief of TOPIC, as `build-review prepare` leaves one: only the
    preparation's evidence can then prove its fix round, so the queue leaves the word to the claim, which fetches it."""
    pat = re.compile(r"^docs/handoff/[0-9]{4}-[0-9]{2}-[0-9]{2}-%s\.md$" % re.escape(topic))
    try:
        names = git(top, "ls-tree", "-r", "--name-only", "--full-tree", tip, "--", "docs/handoff").splitlines()
    except (ValueError, OSError, subprocess.SubprocessError):
        return False
    return not any(pat.match(n) for n in names)


def next_action(why):
    """One next action for every retained refusal, including failures outside the ask judge. Read on dispatch's
    own phrases, in order: the specific causes first, a path or a parenthesised detail never a cause."""
    if re.match(r"origin/\S+ unreadable", why):
        return "fetch origin's main branch on this host, then retry the hand-over"
    if re.match(r"its last reply (?:stops for|leaves a note)|its relayed or waiting question", why):
        return "answer the named non-landing question and resume the build"
    head = re.sub(r"\([^()]*\)|\S+/\S+", " ", why)
    checks = (
        (r"no such step", "make each step the brief's Steps line names exist in its Course doc, then resume the build"),
        (r"a must, not met", "build the must the done step names not met, or set the step back and park it "
                             "(keel-requirements D2-B), then retry the hand-over"),
        (r"\bopen steps?\b", "finish each open step and mark it done (keel step <doc> <S> done --stamp), then retry the hand-over"),
        (r"review loop|review record", "fix the review loop's unfixed findings in the build, then retry the hand-over"),
        (r"waits for a run to end|refused twice|runs are busy|\bcap\b", "wait for run capacity, then retry the hand-over"),
        (r"a next step is (?:scheduled|queued)|\brequeued\b", "let the queued or scheduled build finish, then hand over its result"),
        (r"\bmode is now (?:unreadable|\(|$)", "restore a readable landing mode for this branch, then retry the hand-over"),
        (r"\bmode is now\b", "nothing here: the sweep judges the branch under the mode the owner set"),
        (r"autofinish is disarmed", "arm autofinish on this host (bin/autofinish arm), then retry the hand-over"),
        (r"landing switch is off", "enable this host's landing switch, then retry the hand-over"),
        (r"^open for\b|no settled answer|more than its landing question|\bstops for\b",
         "answer the named non-landing question and resume the build"),
        (r"origin does not hold|origin could not vouch|uncommitted changes", "commit and publish this build's tip to origin, then retry the hand-over"),
        (r"\bbudget\b|\bweek\b|\baccount\b|\blogin\b", "provide a login with budget, then retry the hand-over"),
        (r"\breview\b|⚠|its own work|ended with|not idle|API error|half done|closing line|completed build",
         "resume the build, finish its work and review, and commit the result"),
    )
    for pattern, action in checks:
        if re.search(pattern, head, re.I):
            return action
    return "repair the named refusal, then retry the hand-over on this branch"
