#!/usr/bin/env bash
# The reader's copy (docs/reader-page-2026-12-22.md): the head line `Reader copy: on|private`, `keel lint`'s refusals,
# the comments, `reader-hide` tags and fences it holds to lines of their own, the decisions, notes, feedback, sections and
# leads a reader does not get, a fuzz of each, and the author's form, marked, where a check fails. Scratch paths only, no network, no browser.
#   bash modules/keel/tests/reader.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
T=$(mktemp -d) && [ -n "$T" ] && [ -d "$T" ] || { echo "FAIL no temp root"; exit 2; }
trap 'rm -rf "$T"' EXIT
. "$(dirname "$0")/config.sh"; keel_config "$T/config"
B="$(cd "$(dirname "$0")/../bin" && pwd)"
export MEMO_STATE_DIR="$T/state" KEEL_CACHE_DIR="$T/keel-cache" KEEL_MERMAID_FETCH=0 MEMO_SHEEP_BIN="" MEMO_SHEEP_STATE="$T/sheep"
export PYTHONDONTWRITEBYTECODE=1
fails=0

echo "the head line:"
cat > "$T/cases.py" <<'PY'
import importlib.machinery as M, importlib.util as U, html, json, random, re, sys, time
spec = U.spec_from_loader("keel_t", M.SourceFileLoader("keel_t", sys.argv[1]))
k = U.module_from_spec(spec)
spec.loader.exec_module(k)
fails = 0


def ck(got, want, what):
    global fails
    fails += got != want
    print("  ok   %s" % what if got == want else "  FAIL %s: expected %r got %r" % (what, want, got))


WORDS = ("opened here never closes", "text stands after", "holds another", "starts inside a line", "half a comment",
         "opens inside the one", "three fence marks", "appears twice", "opens inside another", "closes nothing",
         "is no hide tag", "stands as text", "a hide tag stands in", "a feedback title stands",
         "no title", "nothing is left to read")


def copy(text):
    """(mode, the head line's number, [(line, a word of the error)]), or None."""
    r = k.reader_copy(text)
    words = ("not read", "second", "first 15 lines only") + WORDS
    return r and (r["mode"], r["line"] + 1, [(int(e.split(": ")[1][5:]), next(w for w in words if w in e)) for e in r["errors"]])


def doc(head, title="# T"):
    return "%s\n\n%s\n\nText.\n" % (title, head)


def at(n, line="Reader copy: on", head=""):
    """A doc with LINE as its line N, and HEAD as its line 2."""
    return "\n".join(["# T", head] + [""] * (n - 3) + [line, "", "Text."])


ck(copy(doc("Reader copy: on")), ("on", 3, []), "on")
ck(copy(doc("Reader copy: private")), ("private", 3, []), "private")
ck(copy(doc("Status: x\nReader copy: on  ")), ("on", 4, []), "under a head row, with space at its end")
ck(copy(at(15)), ("on", 15, []), "line 15 is read")
ck(copy(at(16)), (None, 16, [(16, "first 15 lines only")]), "line 16 is late")
for fence in ("```", "~~~text"):
    ck(copy(doc("%s\nReader copy: on\nReader copy: yes\n%s" % (fence, fence[:3]))), None, "in a %s fence it is none" % fence)
ck(copy(at(20, "```\nReader copy: on\n```", "Reader copy: on")), ("on", 2, []), "nor is one fenced past the head a second")
ck(copy(doc("Its `Reader copy: on` line is explained here.")), None, "named in prose it is none")
ck(copy(at(20, "Reader copy: what it is and why")), None, "nor does prose past the head that starts with it count")
ck(copy(doc("Status: x", "# Reader copy: on")), None, "a title is never the head line")
ck(copy(doc("Status: x")), None, "a doc without it is none")
for head in ("Readers copy: on", "**Reader copy:** on", "- Reader copy: on"):
    ck(copy(doc(head)), None, "`%s`, another spelling, is not read" % head)
for head in ("Reader copy:", "Reader copy: yes", "Reader copy: On", "Reader copy: on, all", "Reader copy: on private",
             "reader copy: on", "Reader Copy: on", "  Reader copy: on", "Reader copy:on", "Reader copy:  on",
             "Reader copy : on", "Reader  copy: on"):
    ck(copy(doc(head)), (None, 3, [(3, "not read")]), "`%s` is refused" % head)
ck(copy(doc("Reader copy: on\nReader copy: private")), (None, 3, [(4, "second")]), "a second line is refused")
ck(copy(doc("Reader copy: yes\nReader copy: on")), (None, 3, [(3, "not read")]), "a good line under a bad one is no second")
ck(copy(at(20, head="Reader copy: on")), (None, 2, [(20, "second")]), "so is a late one beside a good one")
ck("`  Reader copy: on` is not read" in k.reader_copy(doc("  Reader copy: on"))["errors"][0], True, "an indent is quoted as it stands")
ITEM = "%s\n%s- A — one\n%s- B — two\n\n%s➤ Recommended: A\n\n%s➤ Answer:\n"
MARGIN, BULLET = ITEM % (("**D1 — Pick**",) + ("",) * 4), ITEM % (("- **D1 — Pick**",) + ("  ",) * 4)
OWNER = "**%s, 2026-12-24:**" % k.OWNER
for head, want in (("Reader copy: on", ("on", 3, [])), ("Status: x", None)):
    for words in ("Make it one:\n\nReader copy: on\nor not?", "Two things:\n- D9 — add one\n\nReader copy: on\nor not?"):
        saved, _ = k.merge(doc(head), {"items": {}, "feedback": words})
        ck(("\nReader copy: on\nor not?" in saved, copy(saved)), (True, want), "a Save's feedback is no head line under `%s`" % head)
        ck(copy(saved + "\n" + BULLET), want, "nor with a D-item added under it, `%s`" % head)
    for item in (MARGIN, BULLET):
        for far in (0, 20):
            saved, rep = k.merge(doc(head) + "\n" * far + item, {"items": {"D1": "A\n\nReader copy: on"}})
            ck((rep["changed"], copy(saved)), (["D1"], want), "nor is an answer's, `%s` %d lines on, `%s`" % (item[:5], far, head))
    for far in (0, 20):
        text = doc(head) + "\n" * far + "A last line.\n"
        row = text.split("\n").index("A last line.")
        saved, rep = k.merge(text, {"items": {}, "comments": [{"at": row, "quote": "A last line.", "text": "So:\nReader copy: private"}]})
        ck((rep["notes"], "\nReader copy: private" in saved, copy(saved)), (1, True, want), "nor a note's, %d lines on, `%s`" % (far, head))
    for typed in (OWNER + "\nReader copy: private", "- " + OWNER + " make it\n  Reader copy: private", "- " + OWNER + " so\nReader copy: private"):
        ck(copy(doc(head) + "\n" + typed + "\n"), want, "nor a note's typed on GitHub, `%s`, `%s`" % (typed[:4], head))
saved = k.merge(doc("Status: x"), {"items": {}, "feedback": "So:\n\nReader copy: on"})[0]
got = copy(saved + "\n" + BULLET + "\n## Next\n\nReader copy: on\n")
ck(got and (got[0], [w for _, w in got[2]]), (None, ["first 15 lines only"]), "past a D-item under the feedback the doc's own line is read again")
for title, lead in (("# Feedback from the owner, week 52", ""), ("# T", "Open feedback: none yet.\n"), ("# T", "Open feedback goes below this line.\n\n")):
    for under, item in (("a D-item", "\n" + BULLET), ("no D-item", "")):
        for value, want in (("on", ("on", [])), ("yes", (None, ["not read"]))):
            got = copy(doc(lead + "Reader copy: " + value, title) + item) or (None, 0, [])
            ck((got[0], [w for _, w in got[2]]), want, "a feedback line above `%s` hides nothing, %s under it: `%s`" % (value, under, lead.strip() or title))
for value, want in (("on", ("on", [])), ("yes", (None, ["not read"]))):
    text = doc("Written by X\n\nReader copy: " + value, "# Feedback from the owner, week 52") + "\n" + BULLET
    saved, rep = k.merge(text, {"items": {}, "comments": [{"at": 2, "quote": "Written by X", "text": "who is X?"}]})
    got = copy(saved) or (None, 0, [])
    ck((rep["notes"], got[0], [w for _, w in got[2]]), (1,) + want, "nor with a note saved above it, `%s`" % value)
for item in ("", "\n" + BULLET):
    typed = at(20, "## Open feedback\n\nShould it be:\nReader copy: private", "Reader copy: on") + item
    ck(copy(typed), ("on", 2, []), "undated feedback past the head is no head line, %s under it" % ("a D-item" if item else "no D-item"))
for first in ("- Written by X", "Written by X"):
    for line, want in (("Reader copy: on", ("on", [])), ("Reader copy: yes", (None, ["not read"]))):
        text = doc("%s\n- Reviewed by Y\n%s" % (first, line))
        saved, rep = k.merge(text, {"items": {}, "comments": [{"at": 2, "quote": first, "text": "who is X?"}]})
        got = copy(saved) or (None, 0, [])
        ck((rep["notes"], got[0], [w for _, w in got[2]]), (1,) + want, "nor does a note above a list row, `%s`, `%s`" % (first, line))
noted = k.merge(doc("Status: x"), {"items": {}, "comments": [{"at": 4, "quote": "Text.", "text": "So:\nReader copy: on"}]})[0]
ck(copy(noted + "\nReader copy: private\n"), ("private", 10, []), "past a note's blank line the doc's own line is read again")

print("comments on lines of their own:")


def left(src, want, idx, what):
    """SRC passes, and leaves WANT, whose lines are SRC's lines IDX."""
    lines, raw_idx, errors = k.reader_lines(src.split("\n"))
    ck(("\n".join(lines), raw_idx, errors), (want, idx, []), what)


def bad(src, want, what):
    """SRC's errors are WANT, [(line, a word)]: as reader_lines finds them, and in a reader copy, which they stop."""
    ck([(i + 1, next(w for w in WORDS if w in e)) for i, e in sorted(k.reader_lines(src.split("\n"))[2])], want, what)
    ck(copy(doc("Reader copy: on") + src), (None, 3, [(i + 5, w) for i, w in want]), "  and in a reader copy")


left("a\n<!-- zq -->\nb", "a\nb", [0, 2], "one of one line is dropped, never left blank")
left("a\n  <!--\nzq\n  zq --> \nb", "a\nb", [0, 4], "one of several lines, indented, with a space at its end")
left("a\n<!-- zq\n\nzq -->\nb", "a\n\nb", [0, 2, 4], "one that held a blank line leaves one")
left("a\n\n<!-- zq\n\nzq -->\nb", "a\n\nb", [0, 1, 5], "but none under a blank line")
left("<!-- zq\n\nzq -->\nb", "b", [3], "nor at the top")
left("a\n<!-- zq -->\n<!-- zq\n\n-->\nb", "a\n\nb", [0, 3, 5], "two in a row")
left("a\n<!-->\nzq\n-->\nb", "a\nb", [0, 4], "`<!-->` opens one and closes none")
left("- a\n  - deep one\n<!-- zq\n-->\n- b", "- a\n  - deep one\n- b", [0, 1, 4], "under a nested bullet the list goes on")
left("a\n<!-- zq\n```\nzq\n-->\nb", "a\nb", [0, 5], "a fence inside goes with it, whole or not")
for a, b in (("```", "```"), ("```text", "```"), ("~~~", "~~~"), ("  ```", "  ```"), ("````", "````")):
    src = "%s\n<!-- kept\n<!-- and `-->` <! kept\n%s\nb" % (a, b)
    left(src, src, [0, 1, 2, 3, 4], "a `%s` fence keeps its own" % a)
src = "- a\n  - b\n\n      ```text\n      <!-- kept -->\n      ```\nc"
left(src, src, [0, 1, 2, 3, 4, 5, 6], "so does one deep under a nested bullet")
src = "````\n```\n~~~\n````\nb"
left(src, src, [0, 1, 2, 3, 4], "shorter marks and the other kind are a fence's text")

NEVER, AFTER, HOLDS, INLINE, HALF, INFENCE, MARKS, TWICE, NESTED, STRAY, NEAR, ASTEXT, INSIDE, TITLE, NOTITLE, EMPTY = WORDS
bad("a\n<!-- zq\nb", [(2, NEVER)], "one that never closes")
bad("<!-- zq\nwq --> tail", [(2, AFTER)], "text after its close")
bad("<!-- a --> <!-- b -->", [(1, AFTER)], "a second one behind it")
bad("a\n<!-- zq\n\nPublic.\n\n<!-- zq -->", [(2, HOLDS)], "a forgotten close never takes the text up to the next one's")
bad("<!-- a <!-- b -->", [(1, HOLDS)], "one inside, on its line")
bad("<!-- a\n```\n```text\nx\n```\n<!-- b -->", [(1, HOLDS)], "whose own lines are not judged again")
for src in ("<!-->", "<!--->"):
    bad("a\n<!-- zq\n\nPublic.\n\n%s\nb" % src, [(2, HOLDS)], "nor the text up to a `%s`" % src)
bad("wq --> tail", [(1, HALF)], "a close that closes nothing")
bad("a <! b", [(1, HALF)], "half an opening")
for src in ("## <!-- c -->Head", "| a | <!-- c --> |", "> <!-- c -->", "![a <!-- c -->](x.svg)", "![a `<!--` b](x.svg)", "Quote `<!-- c -->` so."):
    bad(src, [(1, INLINE)], "`%s`" % src)
bad("```\nx", [(1, NEVER)], "a fence that never closes")
for src in ("- ```", "> ```", "> ~~~", "a ```b``` c"):
    bad(src, [(1, MARKS)], "`%s`" % src)
print("the held build's findings, word for word:")
bad("Press ` now. <!-- note `foo`\n\nSECRET para\n\n--> More.", [(1, INLINE), (5, HALF)], "first loop, 9")
bad("Press ` now. <!-- `foo` is SECRET --> More.", [(1, INLINE)], "first loop, 10")
bad("Type `` ` `` to quote. <!-- `foo` is SECRET --> More.", [(1, INLINE)], "first loop, 10, in valid Markdown")
bad("Run `keel build. <!-- SECRET: ask Bob (`margin`) --> Then `keel lint`.", [(1, INLINE)], "second loop, 5")
bad("Press `foo <!-- SECRET (`x`) -->`bar` too.", [(1, INLINE)], "second loop, 5, its sibling")
bad("- ```\n<!-- SECRET -->\n- ```", [(1, MARKS), (3, MARKS)], "two fences on list markers' lines")
bad("<!--\ngraph A -->\nSECRET\n-->", [(4, HALF)], "an arrow that closes a comment early")
for src in ("<!- SECRET -->", "<!\u2014 SECRET \u2014>", "<\u2014 SECRET \u2014>", "<\u2013 SECRET -->"):
    bad(src, [(1, HALF)], "`%s`" % src)
bad("```\n\n<!-- SECRET -->\n\n```text\nx\n```", [(5, INFENCE)], "a stray fence line above a comment and a tagged fence")

print("the head line and the comments:")
for src in ("<!-- Reader copy: on -->", "<!--\nReader copy: on\n-->"):
    ck(copy(doc(src)), None, "a commented head line is none, over %d lines" % (src.count("\n") + 1))
    ck(copy(doc(src + "\nReader copy: private")), ("private", 4 + src.count("\n"), []), "nor a first one")
ck(copy(doc("Status: x\n\n<!-- a\n\nb <!-- c")), None, "a doc with no head line keeps its lint, whatever its comments")
ck(copy(doc("<!-- a\n```\nReader copy: on\n```")), None, "nor is one fenced under a broken comment a head line")
ck(copy(doc("<!-- a\n\nReader copy: on")), (None, 5, [(3, NEVER)]), "a comment that never closes does not take the head line")
ck(copy(doc("<!-- a\nb <!-- c -->\nReader copy: on")), (None, 5, [(3, HOLDS)]), "nor one that holds another")
ck(copy(doc("<!-- a\n```\n<!-- b -->\nReader copy: on")), None, "but half a fence in a broken one is a fence, and a line under it is code")
OLD = "<!-- the old flow\n```mermaid\nA --> B\n```\n-->"   # an arrow closes it, so it is text, its fence whole
CUT = [(5, AFTER), (7, HALF)]
for src, want in ((OLD, CUT), (OLD.replace("```", "~~~"), CUT), ("<!-- a\n```html\n<!-- zq -->\n```\n-->", [(3, HOLDS), (7, HALF)])):
    ck(copy(doc(src + "\nReader copy: on")), (None, 8, want), "nor does a whole fence in one, `%s`" % src.split("\n")[1])
ck(copy(doc("Reader copy: on\n" + OLD + "\n```text\nx\n```")), (None, 3, [(6, AFTER), (8, HALF)]), "whose fence is whole, and the next one good")
for src in ("<!-- a\n```\nReader copy: on\n```\n--> tail", "<!-- a\n```\nReader copy: on\n```\n<!-- b -->"):
    ck(copy(doc(src)), None, "one fenced in a broken comment is none, `%s`" % src.split("\n")[-1])
ck(copy(doc(OLD + "\n<!--\nReader copy: on\n-->")), None, "nor is one commented out under a broken one")
ck(copy(doc("Reader copy: on\n" + OLD + "\n<!--\nReader copy: private\n-->")), (None, 3, [(6, AFTER), (8, HALF)]), "nor is it a second one")
print("a broken comment and the owner's words:")
HALVES = ("<!-- a\n```\n<!-- b -->", "\n<!--\n```\n-->\n")
for more, answer in (("", "B\n\nReader copy: on"), (HALVES[1], "B\n\nReader copy: on"), (HALVES[1], "B\n\n```\nReader copy: on\n```")):
    text = doc("Status: x\n" + HALVES[0]) + more + "\n" + MARGIN
    ck(copy(text.replace("➤ Answer:", "➤ Answer: " + answer)), None, "an answer under half a fence is no head line, %r" % (more + answer)[-24:])
saved = k.merge(doc("Status: x"), {"items": {}, "comments": [{"at": 4, "quote": "Text.", "text": "So:\n<!-- draft --> please\nReader copy: on"}]})[0]
ck(("\nReader copy: on" in saved, copy(saved)), (True, None), "nor is a note's with a broken comment in it")
for old, new in (("**D1", "<!-- forgot\n**D1"), ("➤ Recommended", "<!-- forgot\n➤ Recommended")):
    text = doc("Status: x") + "\n" + MARGIN.replace(old, new).replace("➤ Answer:", "<!-- c -->\n\n➤ Answer: B\n\nReader copy: on")
    ck(copy(text), None, "nor an answer's where a forgotten close took its `%s`" % old)
ck(copy(at(20, "<!-- forgot\n\n## Open feedback\n<!-- c -->\n\nReader copy: on", "Status: x")), None, "nor feedback's, its heading taken")
note = "# Feedback from the owner, week 52\n\n<!-- a\nx\n<!-- b -->\n" + OWNER + " so\n\nReader copy: on\n"
ck(copy(note), (None, 8, [(3, HOLDS)]), "a broken comment between a feedback title and a note still parts them")
quoted = "\n```\n**D1 — Pick**\n```\n"
ck(copy(doc("Reader copy: on") + "\n" + MARGIN + "\n" + OLD + "\n" + quoted), (None, 3, [(17, AFTER), (19, HALF)]), "an item quoted under one is no second item")
HID = doc("Reader copy: on\n<!--\n```\n-->") + "\n"   # half a fence in a whole comment: the doc's own parse sees no item under it
ck(copy(HID + MARGIN + "\n" + MARGIN), (None, 3, [(18, TWICE)]), "but an item twice in the lines left is an error")
ck(copy(HID + MARGIN.replace("Answer:", "Answer: B\n\nReader copy: private") + "\n" + MARGIN), (None, 3, [(20, TWICE)]),
   "which takes no answer's line for a second head line")
for top in ("# Feedback from the owner, week 52\n", "# T\nOpen feedback: see the end."):
    text = top + "\n<!-- from template v2 -->\n\nReader copy: on\n\nText.\n\n" + MARGIN
    saved = k.merge(text, {"items": {}, "comments": [{"at": 2, "quote": "<!-- from template v2 -->", "text": "still v2?"}]})[0]
    ck((OWNER[:-15] in saved, (copy(saved) or [None])[0]), (True, "on"), "a whole comment between `%s` and a note parts them too" % top.split("\n")[-1 if "see" in top else 0])
ck(copy(doc("Status: x") + "<!--%s-->\n" % ("\n" * 8) + "\n" * 12 + MARGIN.replace("Answer:", "Answer: B\n\nReader copy: on")), None,
   "an answer's lines are found by the lines left")
two = doc("Reader copy: on") + "\n```\na\n```\n\n```\nb\n```\n"
for text, quote in ((two, "```"), (doc("Reader copy: on"), "<!-- from template v2 -->"), (doc("Reader copy: on"), "~~~")):
    saved, rep = k.merge(text, {"items": {}, "comments": [{"at": 99, "quote": quote, "text": "say what b is"}]})
    ck((rep["notes_to_feedback"], "say what b is" in saved, copy(saved)), (1, True, ("on", 3, [])), "a note that lost its `%s` quotes no mark" % quote)


def noted_on(text, at, quote, row=""):
    return k.merge(text, {"items": {}, "comments": [{"at": at, "row": row, "quote": quote, "text": "why?"}]})[0]


ck(copy(noted_on(doc("Reader copy: on"), 99, "Write ``<!--`` to open one.")), ("on", 3, []), "nor makes one of what stood around it")
GRID = "\n| Mark | Use |\n| --- | --- |\n| %s | c |\n| b | d |\n"
for was in ("a <!-- ask Bob -->", "A --> B"):
    for n, kind in ((9, "placed"), (99, "stray")):
        saved = noted_on(doc("Reader copy: on") + GRID % "a", n, "| b | d |", was)
        ck(("(row “" in saved, "ask Bob" in saved, copy(saved)), (True, False, ("on", 3, [])),
           "a %s note's row label `%s` keeps no mark, nor a comment's word" % (kind, was))
ck("ask Bob" in noted_on(doc("Reader copy: on"), 99, "<!-- ask Bob"), False, "nor does a lost line's quote, its comment left open")
for one, two in (("<!--", "-->"), ("A <!-- B", "A --> B"), ("<!-- opens", "<!-- starts"), ("~~~", "<!")):
    saved = noted_on(noted_on(doc("Reader copy: on") + GRID % "a", 9, "| b | d |", one), 9, "| b | d |", two)
    again = noted_on(noted_on(saved, 9, "| b | d |", one), 9, "| b | d |", two)
    ck((saved.count("(row “"), saved.count("why?"), again == saved, copy(saved)), (2, 2, True, ("on", 3, [])),
       "rows `%s` and `%s` stay two, each note once" % (one, two))
for head in ("Status: x", "Reader copy: on"):
    for one, two in (("10 km", "10\u00a0km"), ("10\u00a0km", "10 km"), ("SELECT  FROM t", "SELECT FROM t"), ("A  --> B", "A --> B"),
                     ("A --> B", "A - - > B"), ("A - - > B", "A --> B"), ("~~~", "~ ~ ~")):
        saved = noted_on(noted_on(doc(head) + GRID % "a", 9, "| b | d |", two), 9, "| b | d |", one)
        ck((saved.count("why?"), noted_on(saved, 9, "| b | d |", two) == saved), (2, True),
           "so do rows that differ in spacing alone, %r and %r, `%s`" % (one, two, head))
for cell in ("10\u00a0km", "a  b", "A --> B"):
    saved = noted_on(doc("Status: x") + GRID % "a", 9, "| b | d |", cell).replace("Status: x", "Reader copy: on")
    ck(noted_on(saved, 9, "| b | d |", cell).count("why?"), 1, "a note saved before the head line came is known after, `%s`" % cell)
plain = noted_on(doc("Status: x") + GRID % "`A --> B`", 9, "| b | d |", "A --> B")
ck(("(row “A --> B”)" in plain, noted_on(plain, 9, "| b | d |", "A --> B").count("why?")), (True, 1), "any other doc keeps it, and a note saved twice is there once")
LATE = "Status: x\n%s\nText.\n" + "\n" * 9 + "Reader copy: on\n%s\n" + MARGIN + "\n" + MARGIN
HALF_IN = "<!--\n```\n-->\n"
for text, n, m in ((LATE % (HALF_IN, ""), 18, 28), (LATE % ("\n\n\n", "\n" + HALF_IN), 18, 32)):
    ck(copy("# T\n\n" + text), (None, n, [(n, "first 15 lines only"), (m, TWICE)]), "a late line is named beside an item twice, line %d" % m)
many = k.reader_copy(HID + (MARGIN + "\n") * 60)
ck([e.split(": ")[1] for e in many["errors"]], ["line 18"], "60 of one item are one finding")
for src, n, word in (("a\n<!-- b\n\n<!-- c -->", 4, "on line 4"), ("a\n```\nb\n```text\nc\n```", 2, "on line 2")):
    ck([word in e for _, e in k.reader_lines(src.split("\n"))[2]], [True], "the message names line %d too" % n)
long = "<!--%s-->" % ("\n" * 11)
ck(copy("# T\n%s\n\nReader copy: on\n\nText." % long), ("on", 15, []), "line 15 is read under a comment")
ck(copy("# T\n%s\n\n\nReader copy: on\n\nText." % long), (None, 16, [(16, "first 15 lines only")]), "line 16 is late, whatever a comment took")
ck(copy("# T\nReader copy: on\n%s\n\n\n## Open feedback\n\nShould it be:\nReader copy: private" % long), ("on", 2, []),
   "and feedback past the doc's own line 15 stays the owner's")
ck(copy("# T\nReader copy: on\n%s\n\n\nReader copy: what it is and why" % long), ("on", 2, []), "and prose there may start with the words")
ck(copy(doc("Reader copy: yes") + "a <!-- b -->"), (None, 3, [(3, "not read"), (6, INLINE)]), "the errors stand in the doc's order")
r = k.reader_copy(doc("<!-- zq -->\nReader copy: on"))
ck((r["lines"], r["raw_idx"], r["line"]), (["# T", "", "Reader copy: on", "", "Text.", ""], [0, 1, 3, 4, 5, 6], 3), "what is left, by the doc's lines")
r = k.reader_copy(doc("Reader copy: on") + "<!-- zq\n" * 5000)
ck([e.split(": ")[1] for e in r["errors"]], ["line 6"], "5,000 unclosed comments are one finding")
r = k.reader_copy(doc("Reader copy: on") + "<!-- zq\n" * 5000 + "-->\n")
ck([e.split(": ")[1] for e in r["errors"]], ["line 6"], "and one where a last line closes them")


class Counted(str):
    reads = 0

    def find(self, *a):
        Counted.reads += 1
        return str.find(self, *a)


k.reader_lines([Counted("<!-- zq")] * 5000)
ck(Counted.reads, 5000, "each of them read once")

print("reader-hide tags:")
OPEN, SHUT = "<!-- reader-hide -->", "<!-- /reader-hide -->"
HIDE = OPEN + "\n%s\n" + SHUT


def saved_as(text, ask, by_hand):
    """TEXT with the Save ASK merged in; BY_HAND, with its tags as the owner types them into the file on GitHub."""
    swap = [(OPEN, "zopenz"), (SHUT, "zshutz")] if by_hand else []
    raw = json.dumps(dict({"items": {}}, **ask))
    for tag, word in swap:
        raw = raw.replace(tag, word)
    out = k.merge(text, json.loads(raw))[0]
    for tag, word in swap:
        out = out.replace(word, tag)
    return out


left("a\n%s\nb" % (HIDE % "zq"), "a\nb", [0, 4], "what stands between two tags is dropped with them")
left("a\n  <!--\nreader-hide\n-->\nzq\n<!--/reader-hide-->\nb", "a\nb", [0, 6], "a tag over several lines, and one with no spaces")
left("a\n%s\nb" % (HIDE % ("```\n%s\nzq\n%s\n```\nzq" % (SHUT, OPEN))), "a\nb", [0, 9], "a hidden fence, the tags in it quoted")
left("```\n%s\n```" % (HIDE % "x"), "```\n%s\n```" % (HIDE % "x"), [0, 1, 2, 3, 4], "tags in a fence are its text")
left("a\n%s\nb" % (HIDE % "zq\n<!-- zq\n%s zq\n```\nzq -->" % "x"), "a\nb", [0, 8], "a whole comment in a hide goes with it")
left("| a |\n| --- |\n%s\n| b |" % (HIDE % "| zq |"), "| a |\n| --- |\n| b |", [0, 1, 5], "a hidden row leaves its table whole")
left("- a\n%s\n- b" % (HIDE % "- zq"), "- a\n- b", [0, 4], "a hidden bullet its list")
for top, end in (("- a", "## Head"), ("Status: x", "b"), ("One.", "Two.")):
    left("%s\n%s\n%s" % (top, HIDE % "\nzq\n", end), "%s\n\n%s" % (top, end), [0, 2, 6], "one that held a blank line leaves one, `%s`" % top)
left("a\n%s\nb" % (HIDE % "zq\n<!-- zq\n\nzq -->"), "a\n\nb", [0, 4, 7], "a blank line in its comment too")
left("a\n\n%s\nb" % (HIDE % "\nzq"), "a\n\nb", [0, 1, 6], "but none under a blank line")
bad("%s\na\n%s\nb\n%s\nc\n%s" % (OPEN, OPEN, SHUT, SHUT), [(3, NESTED), (7, STRAY)], "one inside another")
bad("a\n" + SHUT, [(2, STRAY)], "a close with none open")
bad("a\n%s\nb" % OPEN, [(2, NEVER)], "one that never closes")
bad("%s\n```\n%s" % (OPEN, SHUT), [(1, NEVER), (2, NEVER)], "a fence left open in one takes its close")
for tag in ("reader hide", "Reader-hide", "/ reader-hide", "readerhide", "hide", "/hide", "raeder-hide", "reader-hdie", "reader-hide: why",
            "reader-hide -", "for the reader", "a\nHide it", "Reader copy: hide", "Reader copy: on\nhide"):
    bad("<!-- %s -->" % tag, [(1, NEAR)], "`%s` is never guessed" % tag.replace("\n", " / "))
for src in ("reader-hide", "The `/reader-hide` tag.", "< !-- Reader-Hide --"):
    bad(src, [(1, ASTEXT)], "`%s` as text" % src)
bad("a\n%s\n> <!-- /reader hide -->\n%s" % (OPEN, SHUT), [(3, INLINE)], "a misspelt tag in a quote, the held build's case")
bad("%s\nMargin 40%%. <!-- was: 45%%\n%s\nold note, ask Bob -->" % (OPEN, SHUT), [(2, INLINE), (4, HALF)], "second loop, 3a")
bad("%s\nClose it with `%s`. SECRET plan. Open it with `%s`.\n%s" % (OPEN, SHUT, OPEN, SHUT), [(2, INLINE)], "second loop, 3b")
bad("A.\n%s\ns1\n<!-- /reader hide -->\nPUBLIC\n<!-- reader hide -->\ns2\n%s\nB." % (OPEN, SHUT), [(4, NEAR), (6, NEAR)], "second loop, 3c with 9")
ck(copy(doc(HIDE % "Reader copy: on")), None, "a hidden head line is none")
ck(copy(doc(HIDE % "Reader copy: on\nx" + "\nReader copy: private")), ("private", 7, []), "nor a first one")
for src, want in (("%s\nReader copy: on" % OPEN, [(3, NEVER)]), ("%s\nReader copy: on\n<!-- /hide -->\n%s" % (OPEN, SHUT), [(5, NEAR)])):
    ck(copy(doc(src)), (None, 4, want), "a broken hide does not take the head line, `%s`" % want[0][1])
ck(copy(doc("%s\n<!--\n```\n-->\nReader copy: on" % OPEN)), (None, 7, [(3, NEVER)]), "nor does half a fence in a whole comment of one")
ck(copy(doc("%s\na\n%s\nReader copy: on\n%s" % (OPEN, OPEN, SHUT))), (None, 6, [(5, NESTED)]), "nor does one opened inside another")
NOTE = OWNER + " old note"


def glued(src, what, noted=True, line="Reader copy: on"):
    """SRC, a broken hide, ends in the owner's words: straight under them LINE is theirs, and the doc no reader copy. Under
    a blank line it is the doc's and lint names the hide, but not under a feedback title (NOTED False): that goes on."""
    ck(copy(doc(src + "\n" + line)), None, "straight under the owner's words the line is theirs, " + what)
    got = copy(doc(src + "\n\n" + line))
    if not noted:
        return ck(got, None, "  under a blank line too")
    ck((got and got[0], [w for n, w in got[2] if n == got[1]] if got else None, bool(got and got[2] and got[2][0][0] < got[1])),
       (None, ["not read"] if line.endswith("yes") else [], True), "  under a blank line lint names the hide")


for told, shut in ((NOTE, "\n<!-- /reader hide -->"), (NOTE, ""), ("## Open feedback\n" + NOTE, "\n<!-- /reader hide -->"),
                   (NOTE + "\n<!-- not for the reader -->", "\n" + SHUT), (NOTE + "\nx <!-- y -->", "\n" + SHUT)):
    glued(OPEN + "\n" + told + shut, "`%s`" % (told + shut).replace("\n", " / "), told[0] != "#")
for one, two in (("reader hide", "/reader hide"), ("hide", "/hide"), ("raeder hdie", "/reader-hide")):
    glued("<!-- %s -->\n%s\n<!-- %s -->" % (one, NOTE, two), "between `%s` and `%s`" % (one, two))
glued("%s\n%s\n<!-- /hide -->" % (OPEN, NOTE), "an inexact one too", line="Reader copy: yes")
for one, two in (("<!-- reader-hide", SHUT), (OPEN + " x", SHUT + " x"), ("<!-- reader hide -->", "<!-- /reader-hide"), ("- " + OPEN, "- " + SHUT),
                 ("<!-- reader hide -->", "<!-- /reader hide --> x"), ("> " + OPEN, "> " + SHUT)):
    glued("%s\n%s\n%s" % (one, NOTE, two), "two tags that are no whole comments, `%s` and `%s`" % (one, two))
for shut in (OPEN, "a", SHUT + ".", "<!-- /reader-hide", "> " + SHUT, "<!- /reader-hide -->"):
    glued("%s\n%s\n%s" % (OPEN, NOTE, shut), "closed by `%s`" % shut)
for one in (OPEN + "\na <!-- one two three -->", OPEN + "\n<!-- one two three -->", "<!-- reader hide -->\n<!-- one two three -->", "<!-- reader hide --> <!-- one two three -->",
            "<!-- hide the next part -->", "<!-- start reader hide here -->", "<!-- one two three --> <!-- hide -->"):
    glued("%s\n%s\n<!-- /reader hide -->" % (one, NOTE), "a comment beside the open tag, `%s`" % one.replace("\n", " / "))
for one in ("<!-- raeder hide --->", "<!-- raeder hide - -->", "<!--- raeder hide --->", "<!-- raeder - hide -->", "<!\u2013\nreader-hide\n-->", "<--\nreader-hide\n-->", "<!-- toc --> <!-- raeder\nhdie -->", "A --> B <!-- raeder\nhdie -->"):
    for title in ("", "## Open feedback\n\n"):
        glued("%s\n%s%s\n<!-- /reader hide -->" % (one, title, NOTE), "a torn or misspelt open tag, `%s`" % (one + " / " + title).replace("\n", " / "), not title)
for title in ("", "## Open feedback\n\n"):
    glued("%s\n%s\n%s%s" % (NOTE, OPEN, title, NOTE), "one opened straight under a note, `%s`" % title.strip(), not title)
for head, tail, words in (("Status: x", "```\n%s\n```\nA <!-- todo --> b." % (HIDE % "x"), "Make it one:"), ("Status: x", "", "With reader-hide tags:"),
                          ("Status: x", "", "Make it one:\n<!-- for the reader -->"), ("<!-- c -->", "", "Make it one:\n<!-- for the reader -->"), ("<!-- c -->", "", "Like <!-- a/b for the reader --> so"),
                          ("<!-- c -->", "", "Close it with\n" + SHUT), ("```\nA --> B\n```", "", "Close it with\n" + SHUT),
                          ("Status: x", "", "Close it with\n" + SHUT), ("Status: x", "", OPEN),
                          ("Status: x", "", "<!-- hide this -->\n\n%s two" % OWNER),
                          ("<!-- for the reader -->", "", "Make it one:"), ("<!-- for the reader -->", "", "Close it with\n<!-- /reader hide -->"),
                          ("Intro. <!-- for the reader -->", "", "Close it with\n<!-- /reader hide -->"), ("<!-- for the reader --> Intro.", "", "Close it with\n<!-- /reader hide -->"),
                          ("Status: x", "\n<!-- for the reader -->\n## Open feedback\n", "Close it with\n<!-- /reader hide -->"),
                          ("<!-- for readers - see docs/plan.md -->", "", "Close it with\n<!-- /reader hide -->"), ("<!-- reader page -- what it is -->", "", "Close it with\n<!-- /reader hide -->"),
                          ("Status: x", "\n<!-- keep this list short,\nthe owner reads it on a phone -->\n## Open feedback\n", "Close it with\n<!-- /reader hide -->"),
                          *(("Status: x", "\n%s\n## Open feedback\n" % c, "Close it with\n<!-- /reader hide -->")
                            for c in ("<!-- toc -->", "<!-- reader note -->", "<!-- run --ci before landing -->")),
                          ("<!-- toc -->", "\nFlow: A --> B\n## Open feedback\n", "Close it with\n<!-- /reader hide -->"),
                          ("Status: x\n\n```html\n<!DOCTYPE html>\n```", "\nFlow: A --> B\n## Open feedback\n", "Close it with\n<!-- /reader hide -->"),
                          ("<-- Back to the index", "\nFlow: A --> B\n## Open feedback\n", "Close it with\n<!-- /reader hide -->"),
                          ("<!-- for the reader -->", "", "Use\n<!-- reader-hide\nsee docs/reader-page.md"), (HIDE % "a <!-- b -->", "", "Make it one:")):
    for ask in ({"feedback": words + "\nReader copy: on"}, {"comments": [{"at": 99, "quote": "Text.", "text": words + "\nReader copy: on"}]},
                {"comments": [{"at": 1 + doc(head).split("\n").index("Text."), "quote": "Text.", "text": words + "\nReader copy: on"}]}):
        for by_hand in (False, True):
            saved = saved_as(doc(head) + tail, ask, by_hand)
            ck(("\nReader copy: on" in saved, copy(saved)), (True, None), "a plain doc with `%s` stays one when the owner asks `%s`" % ((tail.strip() or head).split("\n")[0], words))
ck(copy(doc("%s\n%s\n%s\nReader copy: on" % (OPEN, NOTE, SHUT))), ("on", 6, []), "whole, it takes them with it")
ASK = "**D1 — Pick**\n- A — one\n- B — two\n"
for top, end in ((OPEN + "\n" + ASK, SHUT), (OPEN + "\n" + ASK + "\n➤ Recommended: A\n", "  " + SHUT + "\u00a0"),
                 (OPEN + "\n" + ASK + "\n➤ Recommended: A\n\n➤ Answer:\n", "\n" + SHUT), (ASK, HIDE % "- C — three"),
                 (ASK + "\n➤ Recommended: A if so,", HIDE % "zq" + "\nelse B"), (ASK + "\n➤ Recommended: A\n\n➤ Answer:", HIDE % "B")):
    src = doc("Reader copy: on\n\n%s\n%s" % (top, end))
    n = 1 + max(j for j, l in enumerate(src.split("\n")) if "reader-hide" in l and (l.strip() == SHUT) == (top[0] == "<"))
    ck((n, INSIDE) in copy(src)[2], True, "a tag in a decision is refused, `%s`" % (top + " / " + end).replace("\n", " / "))
left("a\n%s\nb" % (HIDE % ("## Pick\n\n" + ASK + "\n➤ Recommended: A\n\n➤ Answer:\n\n---")), "a\n\nb", [0, 3, 14], "a whole decision is hidden, a rule under it")
src = doc("Reader copy: on\n\n%s" % (HIDE % (ASK + "\n➤ Recommended: A\n\n➤ Answer:\n\n---")))
saved = k.merge(src, {"items": {"D1": "neither"}})[0]
ck((copy(saved), [l for l in k.reader_copy(saved)["lines"] if l.strip()]), (("on", 3, []), ["# T", "Reader copy: on", "Text."]),
   "and what a Save writes on it stays hidden, keel's own line too")
bad("a\n%s\n## Next\n%s" % (HIDE % "## Open feedback\n\nzq\n---", HIDE % "zq"), [(3, TITLE)], "a feedback title in one")
for ask in ({"feedback": "from:\n%s\n\nto:\n%s" % (OPEN, SHUT)}, {"comments": [{"at": 4, "quote": "Text.", "text": "from:\n" + OPEN},
                                                                             {"at": 8, "quote": "Last.", "text": "to:\n" + SHUT}]}):
    src = doc("Reader copy: on") + "\nMore.\n\nLast.\n"
    got = copy(saved_as(src, ask, True))
    ck((got[0], INSIDE in [w for _, w in got[2]]), (None, True), "tags the owner typed in the file hide nothing between them")
    saved = saved_as(src, ask, False)
    ck((copy(saved), "\nMore." in "\n".join(k.reader_copy(saved)["lines"])), (("on", 3, []), True), "and a Save's are plain text")
src = doc("Reader copy: on") + "\nMore.\n\nLast.\n"
for one, two in ((OPEN, SHUT), ("<!--reader-hide-->", "<!--\n/reader-hide\n-->")):
    ask = {"comments": [{"at": 4, "quote": "Text.", "text": "from here:\n\n" + one}, {"at": 8, "quote": "Last.", "text": "to here:\n\n" + two}]}
    saved = saved_as(src, ask, False)
    ck((copy(saved), [w in k.reader_copy(saved)["lines"] for w in ("More.", "Last.")]), (("on", 3, []), [True, True]),
       "a tag under a blank line in a note hides nothing, `%s`" % one)
    ck(saved_as(saved, ask, False), saved, "  and the same Save again adds nothing")
for word in ("neither\n---\n" + OPEN, OPEN):
    saved = k.merge(src + "\n" + "**D1 — Pick**\n- A — one\n- B — two\n\n➤ Recommended: A\n\n➤ Answer:\n", {"items": {"D1": word}})[0]
    ck((copy(saved), OPEN in saved), (("on", 3, []), False), "nor one in an answer, `%s`" % word.replace("\n", " / "))
for asks in ([{"comments": [{"at": 4, "quote": "Text.", "text": "hide this:\n" + OPEN}]}, {"feedback": "Make it one:\nReader copy: on"}],
             [{"comments": [{"at": 4, "quote": "Text.", "text": "Use\n" + OPEN}]}, {"feedback": "End with\n%s\nReader copy: on" % SHUT}],
             [{"comments": [{"at": 4, "quote": "Text.", "text": "Use\n\n" + OPEN}]}, {"feedback": "End with\n\n%s\nReader copy: on" % SHUT}]):
    for by_hand in (False, True)[:1 if "\n\n" in asks[1]["feedback"] else 2]:   # typed by hand under a blank line: a stated limit
        saved = doc("Status: x")
        for ask in asks:
            saved = saved_as(saved, ask, by_hand)
        ck(copy(saved), None, "nor do they make a plain doc one, `%s`" % asks[1]["feedback"].split("\n")[0])
RULED = ASK + "\n➤ Recommended: A\n\n➤ Answer:\n\n---"
for held in (RULED, "One.\n\n---", "| a | b |\n| --- | --- |", RULED + "\n\n" + RULED.replace("D1", "D2"), "One.\n---\nTwo.\n---",
             "One.\n\n%s\n---\n\nTwo.\n\n---" % NOTE, "One.\n\n---\u00a0", "| a | b |\n| --- | --- |\f", "- a\n---"):
    src = doc("Reader copy: on") + "\n" + HIDE % held + "\n\nPublic.\n"
    rows = src.split("\n")
    at, top, told = rows.index(SHUT) - 1, rows.index("Text."), held.replace("\n", " / ")
    ck('data-at="%d" data-q="%s"' % (at, rows[at].strip()) in k.render_form(src, "t.md", draw=False)[0], True, "a close tag under a rule names it, `%s`" % told)
    for moved in ((), ((top, "pq"),)):   # one open page, a public note saved first or none, its last Save sent again
        saved = src
        for n, text in moved + ((at, "first\n---"), (at, "zq two"), (at, "zq two")):
            saved = k.merge(saved, {"items": {}, "comments": [{"at": n, "quote": rows[n].strip(), "text": text}]})[0]
        inside = saved[saved.index(OPEN):saved.index(SHUT)]
        ck([(inside.count(t), saved.count(t)) for t in (":** first", ":** zq two")] + ["## Open feedback" in saved, copy(saved)[2]],
           [(1, 1), (1, 1), False, []], "  and each note on it goes in the hide, once, %d public one(s) saved first" % len(moved))
for first, held in (("- a", "- a\n---"), ("One.", "One.\n-----"), ("| x |", "| a |\n| --- |\n| x |\n| - |")):   # a rule's look, an anchor of its own
    for again in (False, True):
        saved = src = doc("Reader copy: on") + "\n" + HIDE % (held + "\n\nTwo.") + "\n\nPublic.\n"
        for q, text in ((held.split("\n")[-1], "on one"), ("Two.", "zq two"), ("Two.", "zq two")):
            rows = (saved if again else src).split("\n")
            drawn = k.render_form("\n".join(rows), "t.md", draw=False)[0]
            n = rows.index(q)
            ck('data-at="%d" data-q="%s"' % (n, q) in drawn, True, "`%s` has its own anchor over `Two.`, `%s`" % (held.replace("\n", " / "), q))
            saved = k.merge(saved, {"items": {}, "comments": [{"at": n, "quote": q, "text": text}]})[0]
        under = [l for l in saved[saved.index("\nTwo."):saved.index(SHUT)].split("\n") if ":** " in l]
        ck((len(under), saved.count("zq two"), "## Open feedback" in saved), (1, 1, False), "  and a note on `Two.` stands once under it, page %s" % ("drawn again" if again else "left open"))
for held, asks in (("- a\n- b", (("- a", "one"), ("- a", "ends in\n---"), ("- b", "zq two"), ("- b", "zq two"))),
                   ("| a | b |\n| --- | --- |\n\n%s\n\nTwo.\n\nThree." % NOTE, (("Three.", "zq two"), ("Three.", "zq two")))):
    saved = src = doc("Reader copy: on") + "\n" + HIDE % held + "\n\nPublic.\n"
    rows, last = src.split("\n"), asks[-1][0]
    ck('data-at="%d" data-q="%s"' % (rows.index(last), last) in k.render_form(src, "t.md", draw=False)[0], True, "a close tag right under text names it, `%s`" % last)
    for q, text in asks:
        saved = k.merge(saved, {"items": {}, "comments": [{"at": rows.index(q), "quote": q, "text": text}]})[0]
    ck((saved[saved.index(last):saved.index(SHUT)].count(":** zq two"), saved.count("zq two"), "## Open feedback" in saved), (1, 1, False),
       "  and its note stands once under it, a `---` noted above")
for held, asks, last in (("- a\n---\n\n- b\n---", (("---", "on a"),), "- b"), ("- a\n---\n- b\n---", (("---", "on a"),), "- b"),
                         ("1. a\n---\n\n2. b\n---", (("---", "on a"),), "2. b"), ("- a\n---\n\nTwo.\n\n---", (("---", "on a"),), "Two."),
                         ("One.\n\nTwo.\n\n---", (("One.", "older"), ("One.", "newer\n---")), "Two."), ("One.", (("One.", "ends in\n---"),), "One."),
                         ("One.\n\n---\n\n%s\n\nTwo.\n\n---" % NOTE, (), "Two."), ("- a\n\n  %s\n- b" % NOTE, (), "- b"),
                         ("- a\n- %s\n- b\n" % NOTE, (), "- b"), ("One.\n\n%s\n---" % NOTE, (), "One."), (NOTE + "\nTwo.\n---", (), "Two."),
                         ("One.\n\n%s\n| a | b |\n| --- | --- |" % NOTE, (), "One.")):
    saved = doc("Reader copy: on") + "\n" + HIDE % held + "\n\nPublic.\n"
    for q, text in asks:
        saved = k.merge(saved, {"items": {}, "comments": [{"at": saved.split("\n").index(q), "quote": q, "text": text}]})[0]
    for text in ("zq two\n---", "zq three"):   # on what the close tag ends, the page drawn again before each, each Save sent twice
        at, q = re.findall(r'data-at="(\d+)" data-q="([^"]*)">[^<]*&lt;!-- /reader-hide', k.render_form(saved, "t.md", draw=False)[0])[-1]
        for _ in range(2):
            saved = k.merge(saved, {"items": {}, "comments": [{"at": int(at), "quote": q, "text": text}]})[0]
        word = ":** " + text.split("\n")[0]
        ck((saved.count(word), saved.rindex("\n" + last) < saved.index(word) < saved.index(SHUT), "## Open feedback" in saved), (1, True, False),
           "a `---` noted above, `%s`: a note on the last block, `%s`, stands once under it" % (held.replace("\n", " / "), word[4:]))
src = doc("Reader copy: on") + "\n" + HIDE % ("One.\n\n" + NOTE) + "\n\nPublic.\n"
saved = k.merge(src, {"items": {}, "comments": [{"at": src.split("\n").index(NOTE), "quote": NOTE, "text": "zq reply"}]})[0]
ck(('data-q="%s"><strong>' % NOTE in k.render_form(src, "t.md", draw=False)[0], saved.index(NOTE) < saved.index("zq reply") < saved.index(SHUT)), (True, True),
   "a close tag right under a saved note names it, and the reply stands under it")
for held in ("One.\n%s\n" % NOTE, "- a\n  %s\n" % NOTE, NOTE + "\n"):   # an old note right under text; one page left open
    saved = src = doc("Reader copy: on") + "\n" + HIDE % held + "\n\nPublic.\n"
    at, q = re.findall(r'data-at="(\d+)" data-q="([^"]*)">[^<]*&lt;!-- /reader-hide', k.render_form(src, "t.md", draw=False)[0])[-1]
    n = next(i for i, l in enumerate(src.split("\n")) if NOTE in l)
    for on, quote, text in ((n, NOTE, "one\n\nmore"), (int(at), html.unescape(q), "zq two"), (int(at), html.unescape(q), "zq two")):
        saved = k.merge(saved, {"items": {}, "comments": [{"at": on, "quote": quote, "text": text}]})[0]
    ck((saved.count("zq two"), saved[:saved.index(SHUT)].count("zq two"), "## Open feedback" in saved), (1, 1, False),
       "under a note of two paragraphs, `%s`: a note on the close tag stands once in the hide" % held.strip().replace("\n", " / "))
for shut in (SHUT, "<!--\n/reader-hide\n-->"):
    src = doc("Reader copy: on") + "\nTop.\n\n%s\nOne.\n%s\n\n%s\n- Two.\n%s\n\nPublic.\n" % (OPEN, shut, OPEN, shut)
    ats = [src.split("\n").index(q) for q in ("Top.", "One.", "- Two.", "Public.")]
    ck([n in k.page_parts(src)[4]["anchors"] for n in ats], [True] * 4, "a hidden paragraph's note goes under its last hidden line, `%s`" % shut)
    save = lambda *on: {"items": {}, "comments": [{"at": ats[n], "quote": src.split("\n")[ats[n]], "text": t} for n, t in on]}   # noqa: E731
    saved = src
    for ask in (save((0, "same"), (1, "same")), save((1, "same\nlonger, zq")), save((1, "other"), (2, "about two"), (3, "pq"))):
        saved = k.merge(saved, ask)[0]
        ck(k.merge(saved, ask)[0], saved, "  the same Save from the same open page again adds nothing")
    got = k.reader_copy(saved)
    drawn = [l.split(":** ")[1] for l in got["lines"] if ":** " in l]
    inside = saved[saved.index("One."):saved.index(shut)], saved[saved.index("Two."):saved.rindex(shut)]
    ck((got["mode"], got["errors"], drawn, inside[0].count(":** "), "about two" in inside[1], "feedback" in saved), ("on", [], ["same", "pq"], 2, True, False),
       "  each stays in its own hide, a public paragraph's alone is left")
apart = doc("Reader copy: on") + "\n" + HIDE % "\nOne.\n" + "\n"
at = apart.split("\n").index("One.")
ck(sorted(k.page_parts(apart)[4]["anchors"])[-1], at, "a close tag with a blank line above it takes no note of its own")
ck([n in k.page_parts(src.replace("Reader copy: on", "Status: x"))[4]["anchors"] for n in ats], [True, False, False, True], "in a plain doc it goes where it went")
src = "# T\n\n| h | x |\n| --- | --- |\n| `%s` | y |\n" % OPEN
row = re.search(r'data-at="(\d+)" data-q="([^"]*)" data-row="([^"]*)"', k.render_md(src.split("\n"), 0, 0, k.page_parts(src)[4]))
ask = {"items": {}, "comments": [{"at": 4, "quote": src.split("\n")[4], "row": html.unescape(row.group(3)), "text": "why?"}]}
saved = k.merge(src, ask)[0]
ck((OPEN in ask["comments"][0]["row"], saved.count("why?"), k.merge(saved, ask)[0] == saved), (True, 1, True), "a row whose label quotes a tag takes its note once")
for row in ("", "a"):
    ask = {"comments": [{"at": 5, "quote": "| b |" if row else "Text.", "row": row, "text": "note " + OPEN}]}
    typed = saved_as("# T\n\n| h |\n| --- |\n| a |\n| b |\n" if row else "# T\n\nMore.\n\n\nText.\n", ask, True)
    ck((OPEN in typed, saved_as(typed, ask, False)), (True, typed), "a note typed in the file with a tag is not added again, row `%s`" % row)
for ind, top in (("", "**D1 — Pick**"), ("  ", "- **D1 — Pick**")):
    for some in ("", ind + "Pick: any\n\n"):
        src = "# T\n\n%s\n%s%s- A — `%s` tags\n%s- B — `%s` alone\n%s- C — a key\n\n%s➤ Recommended: A\n\n%s➤ Answer:\n" % (top, some, ind, OPEN, ind, SHUT, ind, ind, ind)
        chip = {l: lab for l, lab, _ in k.light_options(k.parse(src)[1][0])}
        tap = "A + B — %s; %s" % (chip["A"], chip["B"]) if some else "B — " + chip["B"]
        ck((SHUT in chip["B"], k.merge(src, {"items": {"D1": k.CHAT_ANSWER % ("2026-12-25", tap)}})[1]["reopened"]), (True, []),
           "a tap on an option that quotes a tag is a pick, `%s`" % (top + " " + some.strip()))
TAGGED = "Should `%s` be allowed under a title?" % OPEN
src = "# T\n\nText.\n\nLast.\n\n## Pick\n\n" + ASK + "\n➤ Recommended: A\n\n➤ Answer:\n"
save = {"seq": 1, "at": "2026-12-24T10:00:00Z", "from": "x", "space": "sp-1", "data": {"items": {"D1": "neither, use " + SHUT}, "feedback": TAGGED,
                                                                      "comments": [{"at": 2, "quote": "Text.", "text": "note " + OPEN}]}}
text = src
for _ in range(3):
    into = {"items": {}, "comments": [], "feedback": ""}
    k.fold_saves(into, [], [], [save], now=k.answers_of(text)[0], text=text)
    text = k.merge(text, into)[0]
ck((text.count("be allowed under a title?"), text.count("** note "), k.save_lacks(save, text), k.save_owed(save, text), k.save_items(save, text)),
   (1, 1, False, False, []), "a page's Save that quotes a tag is taken in once, and owed no more")
two = k.merge(text + "\n" + ASK.replace("D1", "D2") + "\n➤ Recommended: A\n\n➤ Answer: B\n", {"items": {}})[0]
newer = dict(save, data=dict(save["data"], sha="0" * 40, items=dict(save["data"]["items"], D2="A")))
into = {"items": {}, "comments": [], "feedback": ""}
k.fold_saves(into, [], [], [newer], now={}, text=two)
two = k.merge(two, dict(into, items={}))[0]   # another answer is another event: its note stands on a receipt of its own
real, k.answer_at = k.answer_at, lambda top, rel, sha, d: {"D1": k.answers_of(two)[0]["D1"], "D2": ""}[d]
ck((k.answers_of(two)[0]["D2"], k.save_lacks(newer, two), k.save_owed(newer, two, "x", "d.md")), ("B", True, False),
   "nor owed for the tag where git has a newer word on the Save's other answer")
k.answer_at = real
by_hand = text.replace("\u00a0", "")
ck((OPEN in by_hand, k.save_lacks(save, by_hand), k.save_items(save, by_hand)), (True, True, []), "a note edited by hand no longer stands on its receipt; the answer does")
ck((k.save_lacks(save, src), k.save_items(save, src)), (True, ["D1"]), "and one not taken in still is")
again = k.merge(by_hand, {"items": save["data"]["items"]})
ck((again[0] == by_hand, again[1]["changed"], again[1]["unchanged"]), (True, [], ["D1"]), "and its answer sent again changes nothing there")
k.answer_at = lambda top, rel, sha, d: k.answers_of(text)[0].get(d)
late = dict(save, data=dict(save["data"], sha="0" * 40, comments=[]))
got = k.separate_save_versions({"top": "x", "rel": "d.md"}, {}, text, {"items": {}, "comments": [], "feedback": ""}, [], [], [late])[-1]
ck((got[1][0] == text, got[1][2]), (True, []), "nor does its commit name an answer it did not change")
k.answer_at = real
BUT = "B - but keep `%s` refused there" % OPEN
given, typed = k.condition_pairs(src, answers={"D1": BUT}), k.condition_pairs(src.replace("➤ Answer:", "➤ Answer: " + BUT))
written = k.parse(k.merge(src, {"items": {"D1": BUT}})[0])[1][0]["answer"]
ck((len(given), given[0][0] == k.condition_words(written), typed[0][0] == k.condition_words(BUT)), (1, True, True),
   "a condition that quotes one is judged in the words the doc will hold, given or typed in the file")
OLD = "<!--\n**D1 — Old pick**\n- A — one\n- B — two\n%s-->"
bad("%s\nzq\n%s\nzq\n%s\n\nPublic." % (OPEN, OLD % "", SHUT), [(9, INSIDE)], "a close tag under a decision in a comment, which parse reads as live")
bad("%s\n%s\n\nPublic." % (OLD % "\n➤ Recommended: A\n\n➤ Answer:\n", HIDE % "zq"), [(10, INSIDE), (12, INSIDE)], "both tags of a hide under one")
left("a\n%s\nb" % (OLD % ""), "a\nb", [0, 6], "with no tag under it, it is a comment")
FEED, TAKEN = "## Open feedback\n" + NOTE, "**D1 — Pick**\n- A — one\n- B — two\n\n➤ Recommended: A\n\n➤ Answer: A"
for block in (FEED, TAKEN):
    for one in ("<!-- reader-hide", "<!-- reader-hide -- >", "<!-- reader-hide --"):
        for lead in ("", "Written by X\n"):
            got = copy("# T\n%s\n%s\n%s\n%sReader copy: on\n" % (one, block, SHUT, lead))
            ck(got, None, "under a broken `%s` over `%s` the line is the owner's" % (one, block.split("\n")[0]))
    for more in ("x <!-- y -->", "<!-- reader note -->"):
        for inner in (more + "\n" + block, block + "\n" + more):
            got = copy("# T\n%s\n\nReader copy: on\n" % (HIDE % inner))
            ck(got, None, "so it is under a hide with a second error, `%s`" % inner.replace("\n", " / "))
    got = copy("# T\n%s\n" % (HIDE % ("Reader copy: on\n" + block)))
    ck(bool(got and got[0] is None and got[2]), True, "a hide that holds it and `%s` does not take it" % block.split("\n")[0])
for by_hand in (False, True):
    got = copy(saved_as("# T\n\n%s\nReader copy: on\n\nText.\n" % OPEN, {"feedback": "Close it with\n" + SHUT}, by_hand))
    ck((got[0], (3, NEVER) in got[2] or by_hand and INSIDE in [w for _, w in got[2]]), (None, True), "nor does the owner's close tag end one over it")
src = "# T\n\n<!-- for the reader -->\n\nText.\n\nSee docs/reader-page.md for it.\n"
for tag in (OPEN, "<!-- reader-hide"):
    saved = saved_as(src, {"comments": [{"at": 4, "quote": "Text.", "text": "Use\n%s\nReader copy: on" % tag}]}, True)
    ck(("\nReader copy: on" in saved, copy(saved)), (True, None), "a path further down is no close tag, `%s` over the line" % tag)
for quote in ("Write reader-hide here.", OPEN):
    ck(copy(noted_on(doc("Reader copy: on"), 99, quote)), ("on", 3, []), "a note that lost its `%s` writes no tag" % quote)

print("a fuzz against render_md:")


def fuzz_doc(rnd):
    """A small doc; its words say what they are: p… and q… (in a fence) are public, s… stand in a comment, h… in a hide."""
    count, tidy = [0], rnd.random() < .7

    def fill(s, kind="p"):
        while "%s" in s:
            count[0] += 1
            s = s.replace("%s", "%sw%d" % (kind, count[0]), 1)
        return s

    def line():
        odd = ["`", "-->", "``%s``", "`<!--`", "```"] + [fill(u, "s") for u in ("<!-- %s -->", "<!-- `%s` %s -->", "<!-- %s", "<!-- %s\n\n%s\n\n-->")]
        return " ".join(fill(rnd.choice(odd) if not tidy and rnd.random() < .15 else rnd.choice(["%s", "%s", "`%s`"])) for _ in range(rnd.randint(1, 4)))

    def fence():
        return fill(rnd.choice(["```\n<!-- %s -->\n%s\n```", "~~~text\n%s\n\n%s\n~~~", "- %s\n  ```text\n  <!-- %s -->\n  ```"]
                               + ([] if tidy else ["- ```\n  %s\n  ```", "```", "> ```\n> %s\n> ```", "````\n```\n%s\n````"])), "q")

    def comment():
        return fill(rnd.choice(["<!-- %s -->", "  <!-- %s\n%s -->", "<!--\n%s\n\n%s\n-->", "<!--\n%s\n```\n%s\n-->", "<!--\n```text\n%s\n```\n-->"]
                               + ([] if tidy else ["<!--\n%s -->\n%s\n-->", "<!- %s -->", "<!\u2014 %s \u2014>", "<!-- %s --> <!-- %s -->"])), "s")

    def text():
        return rnd.choice(["", "", "- ", "  - ", "1. ", "> ", "## ", "| ", "Status: "]) + line()

    out = []
    for _ in range(rnd.randint(2, 7)):
        r = rnd.random()
        if r < .25:
            a, b = (OPEN, SHUT) if tidy or rnd.random() < .6 else rnd.choice([(OPEN, "<!-- /reader hide -->"), ("<!-- hide -->", SHUT), (OPEN, "x"), ("x", SHUT)])
            gap = rnd.choice([[], [""]])
            inner = [re.sub(r"\b[pqs]w(?=\d)", "hw", rnd.choice([text, text, fence, comment])()) for _ in range(rnd.randint(1, 2))]
            out += [a] + gap + inner + gap + [b]
        else:
            out.append(text() if r < .65 else "" if r < .75 else fence() if r < .87 else comment())
    return "\n".join(out)


def outside(lines):
    """What render_md draws of LINES outside its code blocks."""
    return re.sub(r"(?s)<pre.*?</pre>", "", k.render_md(lines))


def heads(html):
    return set(re.findall(r"\bpw\d+", " ".join(re.findall(r"(?s)<h2.*?</h2>", html))))


# a hidden fence leaves no blank line, though in the form it ends the list above it: the form is drawn with that one a word
rnd, passed, drew, lost = random.Random(7), 0, [], []
for _ in range(2000):
    src = fuzz_doc(rnd)
    lines, kept, errors = k.reader_lines(src.split("\n"))
    if errors:
        continue
    drawn, form = outside(lines), [l if i in kept else re.sub("```|~~~", "x", l) for i, l in enumerate(src.split("\n"))]
    passed += bool(re.search(r"\b[sh]w\d", src))
    drew += [src] if re.search(r"\b[sh]w\d", drawn) else []
    lost += [src] if heads(outside(form)) - heads(drawn) else []
ck((drew[:1], lost[:1]), ([], []), "2,000 docs: no hidden word is drawn, and no heading lost")
ck(passed > 500, True, "%d of them hid a word and passed" % passed)

print("title and empty-copy rule:")
ck(copy("## T\n\nReader copy: on\n\nText.\n"), (None, 3, [(3, NOTITLE)]), "`## T` alone has no `# ` title")
ck(copy("## T\n\nReader copy: on\n"), (None, 3, [(3, NOTITLE), (3, EMPTY)]), "`## T` with no text fails both")
ck(copy("<!--\n# T\n-->\n\nReader copy: on\n\nText.\n"), (None, 5, [(5, NOTITLE)]), "a title in a comment is none")
ck(copy("%s\n\nReader copy: on\n\nText.\n" % (HIDE % "# T")), (None, 5, [(5, NOTITLE)]), "a title in a hide is none")
ck(copy("- a\n# T\n\nReader copy: on\n\nText.\n"), (None, 4, [(4, NOTITLE)]), "a title a list item takes in is refused")
ck(copy("> # T\n\nReader copy: on\n\nText.\n"), (None, 3, [(3, NOTITLE)]), "a title in a quote is none")
ck(copy("- a\n  ```text\n  x\n  ```\n  # T\n\nReader copy: on\n"), (None, 7, [(7, NOTITLE)]), "a title inside a list item under a fence is none")
ck(copy("# ** **\n\nReader copy: on\n\nText.\n"), (None, 3, [(3, NOTITLE)]), "a title with only spaces is none")
ck(copy("# -\n\nReader copy: on\n\n## -\n\nText.\n"), ("on", 3, []), "empty-heading rule dropped: `# -` and `## -` pass")
ck(copy("```\n- a\n```\n# T\n\nReader copy: on\n"), ("on", 6, []), "a title under a fence that holds a list passes")
ck(copy("# T\n\nReader copy: on\n\n%s\n" % (HIDE % "Text.")), (None, 3, [(3, EMPTY)]), "all text hidden leaves nothing to read")
ck(copy("# T\n\nStatus: proposed\nVerdict: firm\nGate: none\nRouted: 2026-12-24\nPriority: high\nApproved to build: yes\n\nReader copy: on\n\n## Summary\n\n### More\n"),
   (None, 10, [(10, EMPTY)]), "head rows and headings alone leave nothing to read")
ck(copy("# T\n\nReader copy: on\n\n---\n"), (None, 3, [(3, EMPTY)]), "a rule alone leaves nothing to read")
ck(copy("# T\n\nReader copy: on\n\n```\n```\n"), (None, 3, [(3, EMPTY)]), "an empty fence leaves nothing to read")
ck(copy("# T\n\nReader copy: on\n\n...\n"), (None, 3, [(3, EMPTY)]), "punctuation alone leaves nothing to read")
ck(copy("# T\n\nReader copy: on\n\n< & >\n"), (None, 3, [(3, EMPTY)]), "an escaped `< & >` is not a word")
ck(copy("# T\n\nWritten by X\n\nReader copy: on\n"), ("on", 5, []), "`Written by` is text until S2 leaves it out")
ck(copy("# T\n\nReader copy: on\n\n**Legend.** S1 a step.\n"), ("on", 3, []), "`Legend` is text until S2 leaves it out")
ck(copy("# T\n\nReader copy: on\n\n```\nx = 1\n```\n"), ("on", 3, []), "a fence alone is text")
ck(copy("# T\n\nReader copy: on\n\n![Flow](a.svg)\n"), ("on", 3, []), "a figure alone is text")
ck(copy("# T\n\nStatus: proposed\nReader copy: on\nText straight under it.\n"), ("on", 4, []), "text straight under the head line is text, below a head row too")
ck(copy("# T\nReader copy: on\nText straight under it.\n"), ("on", 2, []), "and straight under the title")
ck(copy("# T\nReader copy: on\n"), (None, 2, [(2, EMPTY)]), "the head line itself is not text")
ck(copy("## T\n\nReader copy: on\n\n<!-- unclosed\n"), (None, 3, [(5, NEVER)]), "with an earlier error, title and empty are not added")
ck(copy("# T\n\nReader copy: on\n\n%s\nText.\n" % OPEN), (None, 3, [(5, NEVER)]), "nor with an unclosed hide")
ck(k.reader_drawn(["# T", "", ""]), ["nothing is left to read outside headings and head rows"], "reader_drawn on already-blanked lines (S2)")
ck(k.reader_drawn(["# T", "", "Reader copy: on"], 2), ["nothing is left to read outside headings and head rows"], "reader_drawn with head index")
asked, href = [], k.local_href
k.local_href = lambda target: asked.append(target)
try:
    drawn = k.reader_drawn(["# T", "", "[note](/no/such/path)"])
finally:
    k.local_href = href
ck((drawn, asked, "source_only" in k.LINK_SURFACE), ([], [], False), "reader_drawn resolves no local link, and puts the link surface back")

print("the page's own word for it:")
for head, want in (("Reader copy: private", "private"), ("Reader copy: yes", "form"), ("Status: x", None)):
    ck(k.render_form(doc(head), "t.md", draw=False)[1]["reader"], want, "ctx says %s for `%s`" % (want, head))
ck(k.render_form("## T\n\nReader copy: on\n\nText.\n", "t.md", draw=False)[1]["reader"], "form", "ctx says form when title is missing")
ck(k.render_form("# T\n\nReader copy: on\n\n%s\n" % (HIDE % "Text."), "t.md", draw=False)[1]["reader"], "form", "ctx says form when all text is hidden")
print("renderer boundaries and the internal reader candidate (S10):")
from unittest.mock import patch


def context(lines):
    kp = k.keel_parse(lines)
    reqs = k.req_context(lines, kp["steps"], None)
    return dict(lines=lines, anchors={}, ss={}, req_at={}, bare=True, reqs=reqs,
                plan=k.plan_context(lines, [], reqs, kp))


def observed(src, reader=False, base=0):
    events = []
    drawn = k.render_md(src.split("\n"), base, observe=events.append, reader=reader)
    return drawn, events


def candidate(src):
    r = k.reader_copy(doc("Reader copy: on") + "\n" + src)
    events, errors = k.reader_blocks(r)
    ck((r["errors"], errors), ([], []), "candidate fence extents agree with reader_lines")
    return r, events


rich = ("# T\n\nStatus: proposed\nwrapped row.\nApproved to build: yes\n\nParagraph\ncontinued.\n\n---\n\n"
        "> quoted\n> continuation\n\n![Flow](absent.svg)\n\n| A | B |\n| - | - |\n| x | y |\n| x | z |\n\n"
        "- outer\n  - child\n- sibling\n\nA — one\nB — two\n\n## Requirements\n\n"
        "- **R1 · must** — Keep words.\n  Why: useful.\n  - ⚠ an unclear part\n    wrapped flag\n\n"
        "## Action plan\n\n- **S1 — Build it** · after: — · meets: R1 · status: not started\n  - a part\n")
lines = rich.split("\n")
plain_ctx, watched_ctx, events = context(lines), context(lines), []
plain = k.render_md(lines, 0, ctx=plain_ctx)
watched = k.render_md(lines, 0, ctx=watched_ctx, observe=events.append)
ck((watched, watched_ctx), (plain, plain_ctx), "observer alone preserves every form byte, id and private record")
ck(set(e["kind"] for e in events), set(("heading", "head_row", "paragraph", "rule", "quote", "figure", "table_row",
                                      "table", "item", "list", "option", "requirement", "flag", "step")), "all form branches report")
row_events = [e for e in events if e["kind"] == "table_row"]
ck([(e["source_row"], e["table_end"], e["header"]) for e in row_events], [(16, 20, True), (18, 20, False), (19, 20, False)],
   "physical table rows stay distinct from their shared note placement")
ck([(e["first"], e["last"]) for e in events if e["kind"] == "head_row"], [(2, 3), (4, 4)], "wrapped and labelled head rows")
for kind in ("requirement", "flag", "step", "option"):
    e = next(e for e in events if e["kind"] == kind)
    ck((e["first"] == e["start"], e["last"] < e["end"]), (True, True), "%s owns its opener, apart from its children" % kind)
for tail, field, want in (("Why: Needed.", "why", "Needed."), ("Needed.", "text", "Keep it. Needed.")):
    lines = ["## Requirements", "", "- **R1 · must** — Keep it.", "  - ⚠ Check it.", "", "  " + tail]
    plain_ctx, watched_ctx, events = context(lines), context(lines), []
    plain = k.render_md(lines, 0, ctx=plain_ctx)
    watched = k.render_md(lines, 0, ctx=watched_ctx, observe=events.append)
    req = next(e for e in events if e["kind"] == "requirement")
    ck((req["first"], req["last"], req["end"]), (2, 5, 6), "requirement owns resumed %s after a flag and blank" % field)
    ck((k.req_parse(lines)[0][field], "Needed." in watched), (want, True), "resumed %s is parsed and drawn" % field)
    ck((watched, watched_ctx), (plain, plain_ctx), "resumed %s keeps form HTML and private records" % field)
    ck(watched_ctx["ss"]["R1"], dict(at=2, quote=lines[2], row="", req="R1"), "R1 note placement stays at its opener")
for tail, field, want in (("Why: Needed.", "why", "Needed."), ("Needed.", "text", "Keep it. Needed."),
                          ("flag", "flags", [dict(mark="⚠", text="Check it. Needed.")])):
    flag = tail == "flag"
    lines = ["## Requirements", "", "- **R1 · must** — Keep it."] + (["  - ⚠ Check it."] if flag else [])
    lines += ["  ```", "  code", "  ```", "  Needed." if flag else "  " + tail]
    plain_ctx, watched_ctx, events = context(lines), context(lines), []
    plain = k.render_md(lines, 0, ctx=plain_ctx)
    watched = k.render_md(lines, 0, ctx=watched_ctx, observe=events.append)
    e = next(e for e in events if e["kind"] == ("flag" if flag else "requirement"))
    ck((e["first"], e["last"], e["end"]), (3, 7, 8) if flag else (2, 6, 7), "post-fence %s ownership" % field)
    ck(k.req_parse(lines)[0][field], want, "post-fence %s is the parser's own text" % field)
    ck((watched, watched_ctx), (plain, plain_ctx), "post-fence %s preserves form HTML, ids and private records" % field)
    ck(watched_ctx["ss"]["R1"]["at"], 2, "post-fence R1 note anchor stays unchanged")
src = ("## Requirements\n\n- **R1 · must** — Keep it.\n\n  **D1 — Pick one?**\n"
       "  - A — First\n  - B — Second\n\n  ➤ Recommended: A\n\n  ➤ Answer: B")
plain, events = k.page_parts(src, page=True, draw=False, bare=True), []
render = k.render_md


def watch_render(lines, base=None, shift=0, ctx=None, pick=False, observe=None, *rest, **kwargs):
    return render(lines, base, shift, ctx, pick, observe or events.append, *rest, **kwargs)


with patch.object(k, "render_md", watch_render):
    watched = k.page_parts(src, page=True, draw=False, bare=True)
req = next(e for e in events if e["kind"] == "requirement")
ck((req["first"], req["last"], req["end"]), (2, 10, 11), "requirement extent includes ownership beyond a page slice")
ck(all(e["last"] < e["end"] for e in events if e["last"] is not None), True, "sliced events contain all their own lines")
ck(watched, plain, "page_parts observation preserves form HTML, ids and private records")
ck(all(t in watched[3][0] for t in ("First", "Second", "Recommended:", "Answer:")), True,
   "the requirement's parser-owned words beyond the slice are drawn")
src = ("## Requirements\n\n- **R1 · must** — Keep it.\n  - ⚠ Check it.\n  **D1 — Pick one?**\n"
       "  - A — First\n  - B — Second\n  ➤ Recommended: A\n  ➤ Answer: B")
for prefix in ("", "**D9 — Earlier choice?**\n- A — Earlier\n- B — Later\n➤ Recommended: A\n➤ Answer: A\n\n"):
    offset = prefix.count("\n")
    plain, events = k.page_parts(prefix + src, page=True, draw=False, bare=True), []
    with patch.object(k, "render_md", watch_render):
        watched = k.page_parts(prefix + src, page=True, draw=False, bare=True)
    req = next(e for e in events if e["kind"] == "requirement")
    flag = next(e for e in events if e["kind"] == "flag")
    ck((req["first"], req["last"], req["end"]), (2 + offset, 2 + offset, 9 + offset),
       "requirement extent includes a flag extended across a page slice")
    ck((flag["first"], flag["last"], flag["end"], flag["nesting"]),
       (3 + offset, 8 + offset, 9 + offset, (("requirement", 2 + offset),)),
       "flag ownership and nesting stay separate from the requirement's own lines")
    ck(all(req["start"] <= e["start"] and e["end"] <= req["end"] for e in events
           if ("requirement", req["start"]) in e["nesting"]), True, "sliced requirement contains every emitted child")
    ck(watched, plain, "flag-inclusive observation preserves page_parts HTML, ids and private records")
    ck(any(all(t in part for t in ("kr-flag", "Check it.", "First", "Second", "Recommended:", "Answer:"))
           for part in watched[3]), True, "the flag's words beyond the slice are drawn inside the requirement")
src = "## Requirements\n\n- **R1 · must** — Keep it.\n  > a reply\n  ```\n  x\n  ```\n\n- a\n  - b\n"
plain, events = k.page_parts(src, page=True, draw=False, bare=True), []
with patch.object(k, "render_md", watch_render):
    watched = k.page_parts(src, page=True, draw=False, bare=True)
ck(watched, plain, "page_parts with nested blocks is unchanged by observation")
ck([(e["kind"], e["start"], e["end"]) for e in events if e["nesting"] == (("requirement", 2),)],
   [("quote", 3, 4), ("fence", 4, 7)], "a requirement's reply and fence report under it")
ck([(e["start"], e["end"]) for e in events if e["kind"] == "requirement"], [(2, 7)], "the requirement holds both")
for src, want in (("- a\n\n1. b", [(0, 1), (2, 3)]), ("1. a\n\n\n\n- b", [(0, 1), (4, 5)]), ("- a\n\n- b\n\ntext", [(0, 3)])):
    for reader in (False, True):
        ck([(e["start"], e["end"]) for e in observed(src, reader)[1] if e["kind"] == "list"], want,
           "a list's extent stops at its last item: %r" % src)
r, ev = candidate("- a\n<!-- reader-hide -->\nhid one\n\nhid two\n<!-- /reader-hide -->\n1. b")
ck([(e["raw_start"], e["raw_end"]) for e in ev if e["kind"] == "list"],
   [(e["raw_start"], e["raw_end"]) for e in ev if e["kind"] == "item"], "a list's raw extent never reaches into a hide after it")
for src in ("- a\n##  \nz", "- a\n  - b\n##  \nz"):
    drawn, ev = observed(src, reader=True)
    ck((drawn, "paragraph" in [e["kind"] for e in ev]), (observed(src)[0], False), "a heading mark with no words ends no list: %r" % src)
lines = ["A — option one", "  own continuation", "  - child", "    child continuation", "B — option two"]
for pick in (False, True, lambda choices: "<p>%s</p>" % "|".join(t for _, t in choices)):
    plain_ctx, watched_ctx, events = context(lines), context(lines), []
    plain = k.render_md(lines, 0, ctx=plain_ctx, pick=pick)
    watched = k.render_md(lines, 0, ctx=watched_ctx, pick=pick, observe=events.append)
    ck([(e["first"], e["last"], e["end"]) for e in events if e["kind"] == "option"], [(0, 1, 4), (4, 4, 5)],
       "plain, button and callable options separate own text from consumed children")
    ck((watched, watched_ctx), (plain, plain_ctx), "option ownership preserves form HTML, ids and private records")
    if pick is False:
        ck(3 in watched_ctx["anchors"], True, "plain option note still anchors after its consumed child")
drawn, ev = observed("- outer\n  - deep\n    continued\n- sibling", base=20)
ck([(e["first"], e["last"], e["end"], e["nesting"]) for e in ev if e["kind"] == "item"],
   [(21, 22, 23, (("item", 20),)), (20, 20, 23, ()), (23, 23, 24, ())], "recursive base, own lines and child extent")
_, ev = observed("> # Inner\n> words", base=30)
ck([(e["kind"], e["start"], e["end"], e.get("level"), e["nesting"]) for e in ev],
   [("heading", 30, 31, 1, (("quote", 30),)), ("paragraph", 31, 32, None, (("quote", 30),)),
    ("quote", 30, 32, None, ())], "quoted blocks retain physical lines without gaining form ids")
for fence in ("```", "~~~", "````"):
    for prefix in ("", "- outer\n  ", "3. outer\n   ", "- outer\n  - deep\n    "):
        indent = " " * (len(prefix.rsplit("\n", 1)[-1]) if prefix else 0)
        src = (prefix + fence + "text <!-- quoted -->\n" + indent + "quoted one\n\n"
               "less indented code\n## quoted heading\n- apparent sibling\n" + indent + fence + "\n## After\npublic")
        r, ev = candidate(src)
        drawn = k.render_md(r["lines"], 0, reader=True)
        pre = re.findall(r"(?s)<pre[^>]*><code>(.*?)</code></pre>", drawn)
        ck((len(pre), "quoted one" in pre[0], "less indented code" in pre[0], "## quoted heading" in pre[0],
            "- apparent sibling" in pre[0], "public" in pre[0], "<h2>After</h2>" in drawn),
           (1, True, True, True, True, False, True), "plain, ordered or nested fence stays whole: %r" % prefix)
        ck(len([e for e in ev if e["kind"] == "fence"]), 1, "only the actual fence emits a fence event")
for gap in ("", "\n"):
    src = "- outer\n  - inner\n    ```\ninside one\n\n    ```\n" + gap + "- sibling\n  ~~~\ninside two\n  ~~~\n## After\npublic"
    r, ev = candidate(src)
    drawn = k.render_md(r["lines"], 0, reader=True)
    ck((drawn.count("<pre"), drawn.count("<li>"), drawn.count("<ul>"), "<h2>After</h2>" in drawn),
       (2, 3, 2, True), "less-indented sibling between paired list fences, gap=%r" % gap)
    ck([r["lines"][e["start"]].strip() for e in ev if e["kind"] == "fence"], ["```", "~~~"], "sibling fences keep their own openers")
for prefix in ("- a", "- a\n  - deep", "1. a\n   - deep"):
    for boundary in ("## Summary", "---"):
        src = prefix + "\n" + boundary + "\npublic"
        form, _ = observed(src)
        drawn, ev = observed(src, reader=True)
        kind = "heading" if boundary.startswith("#") else "rule"
        ck((any(e["kind"] == kind and not e["nesting"] for e in ev), drawn.index("</li>") < drawn.index("<h2>" if kind == "heading" else "<hr>")),
           (True, True), "margin %s ends plain or nested list" % kind)
        ck(form != drawn, True, "author form retains its original boundary behaviour")
r, ev = candidate("- outer\n  - deep one\n<!-- zq\n-->\n- sibling")
drawn = k.render_md(r["lines"], 0, reader=True)
ck((drawn.count("<ul>"), drawn.count("<li>"), "deep one" in drawn, "<!--" in drawn, "--&gt;" in drawn),
   (2, 3, True, False, False), "margin multi-line comment leaves deep one and outer sibling in one list")
r, ev = candidate("- outer\n<!-- reader-hide -->\n```\nhidden\n```\n\n<!-- /reader-hide -->\n## After\npublic")
head = next(e for e in ev if e["kind"] == "heading" and r["lines"][e["start"]] == "## After")
ck((head["nesting"], head["raw_first"], r["raw_idx"] == sorted(set(r["raw_idx"])), "" in r["lines"]),
   ((), r["raw_idx"][head["first"]], True, True), "hidden fence before heading, with a retained blank in the removed span")
for src in ("- item\n  ```\ncode\n\n  ```\npublic", "```\n```\n~~~\ntext\n~~~"):
    candidate(src)  # issue [nested-fence-blank], and adjacent fence ranges
_, ev = observed("```\ncode\n```", base=7)
ck([(e["kind"], e["first"], e["last"], e["end"]) for e in ev], [("fence", 7, 9, 10)], "plain fence reports both delimiters")
r = k.reader_copy(doc("Reader copy: on") + "\n- outer\n  ```\ncode\n  ```\n")
with patch.object(k, "render_md", return_value=""):
    _, errors = k.reader_blocks(r)
ck(errors[0].startswith("reader copy: line %d:" % (r["raw_idx"][r["lines"].index("  ```")] + 1)), True,
   "fence disagreement is refused at the original source line")
r2 = k.reader_copy(doc("Reader copy: on") + "\n```\none\n```\n~~~\ntwo\n~~~")
a, b = r2["lines"].index("```"), len(r2["lines"])
with patch.object(k, "render_md", side_effect=lambda *args, **kw: kw["observe"](
        dict(kind="fence", start=a, end=b, first=a, last=b - 1, nesting=()))):
    ck(bool(k.reader_blocks(r2)[1]), True, "adjacent fences cannot coalesce even when their line masks agree")
bad_copy = k.reader_copy(doc("Reader copy: on") + "\n<!-- unclosed")
with patch.object(k, "render_md", side_effect=AssertionError("refused lines were drawn")):
    ck(k.reader_blocks(bad_copy), ([], bad_copy["errors"]), "no candidate draw on an earlier refusal")
was = dict(k.LINK_SURFACE)
with patch.object(k, "local_href", side_effect=AssertionError("local link resolved")):
    candidate("[word](/absent/path)\n\n![Flow](absent.svg)")
ck(k.LINK_SURFACE, was, "validation reads no links or figures and restores render context")
with patch.object(k, "render_md", side_effect=RuntimeError("draw failed")):
    try:
        k.reader_blocks(r)
    except RuntimeError:
        pass
ck(k.LINK_SURFACE, was, "failed validation restores render context too")
unbased, ev = observed("- outer\n  - deep\n    continued\n- sibling", base=None)
ck(unbased, k.render_md("- outer\n  - deep\n    continued\n- sibling".split("\n")), "observer without base also preserves bytes")
ck(next(e for e in ev if e["kind"] == "item")["first"], 1, "unbased recursion still reports original positions")
unbased_ctx = dict(lines=["- outer", "  - deep"], anchors={}, ss={})
ck(k.render_md(unbased_ctx["lines"], ctx=unbased_ctx, observe=lambda e: None), "<ul>\n<li>outer<ul>\n<li>deep</li>\n</ul></li>\n</ul>",
   "observer with an unbased context allocates no ids")
ck((unbased_ctx["anchors"], unbased_ctx["ss"]), ({}, {}), "unbased child has no new note target")
_, ev = observed("- outer\n  ```\ncode", reader=True)
ck(max(e["end"] for e in ev), 3, "an unclosed form fence never reports past EOF")
rnd, failures = random.Random(10), []
for number in range(20000):
    fence = rnd.choice(("```", "~~~", "````"))
    prefix = rnd.choice(("", "- outer\n  ", "2. outer\n   ", "- outer\n  - deep\n    "))
    indent = " " * len(prefix.rsplit("\n", 1)[-1]) if prefix else ""
    code = rnd.choice(("code\n\n- fake sibling", "## fake heading\n---\ncode", "code\nless indented\n<!-- quoted -->")) + "\nqw%d" % number
    src = "## Before\n" + prefix + fence + "text\n" + code + "\n" + indent + fence + "\n## After\npublic"
    drawn, ev = observed(src, reader=True)
    pre = re.findall(r"(?s)<pre[^>]*><code>(.*?)</code></pre>", drawn)
    if pre != [html.escape(code, quote=False)] or not "<h2>After</h2>" in drawn:
        failures.append(src)
ck(failures[:1], [], "20,000 seeded fences keep only quoted content in pre, between real headings")
# a Save's notes and their receipts (keel-save-notes S1): each stands on its own event and place, never on its words
TABLE = "# T\n\nText.\n\n| h | x |\n| --- | --- |\n| A | 1 |\n| z | 2 |\n"
on = lambda row, text="yes", **more: dict({"at": 7, "quote": "| z | 2 |", "row": row, "text": text}, **more)   # noqa: E731


def sent(seq, *notes, **more):
    return {"seq": seq, "at": "2026-12-27T10:00:%02dZ" % seq, "from": "x", "space": "sp-1",
            "data": dict({"items": {}, "comments": list(notes), "feedback": ""}, **more)}


def pulled(text, *saves):   # one written pull, as sheep_pull folds it: each Save on a trial of its own, the refused left out
    into, no = {"items": {}, "comments": [], "feedback": ""}, []
    for sv in saves:
        trial = copy_.deepcopy(into)
        try:
            k.fold_saves(trial, [], [], [sv], now=k.answers_of(text)[0], text=text)
            k.parse(k.merge(text, trial)[0])
            into = trial
        except k.Stop as e:
            no.append(str(e))
    return k.merge(text, into)[0], no


import copy as copy_   # noqa: E402
owed = lambda sv, text: (k.save_lacks(sv, text), k.save_owed(sv, text))   # noqa: E731
notes = lambda text: re.findall(r"(?m)^ *\*\*%s, [0-9-]+:\*\* (.*)$" % k.OWNER, text)   # noqa: E731
for name, src, want in (("`yes` on row A", sent(1, on("A")), ["(row “A”) yes"]),
                        ("its quote gone", sent(1, on("A", quote="| z | 9 |", at=40)), ["(on “| z | 9 |”) (row “A”) yes"]),
                        ("`yes` on A and z", sent(1, on("A"), on("z")), ["(row “A”) yes", "(row “z”) yes"]),
                        ("one entry twice", sent(1, on("A"), {}, on("A")), ["(row “A”) yes"] * 2)):
    for text in (TABLE, TABLE.rstrip("\n"), TABLE + "\nyes\n\n**%s, 2026-12-01:** yes\n" % k.OWNER):
        had, (got, no) = notes(text), pulled(text, src)
        ck((sorted(notes(got)), owed(src, got), no, pulled(got, src)[0] == got), (sorted(had + want), (False, False), [], True),
           "%s%s: written once, owed by neither check, and a second pull writes nothing" % (name, ", `yes` there already" if had else ""))
both, last = pulled(TABLE, sent(1, on("A"), on("z")))[0], sent(2, on("A"))
ck(notes(both), ["(row “A”) yes", "(row “z”) yes"], "two rows' notes under one table keep their order")
ck(owed(last, both), (True, True), "the same words in a later Save are another note, still owed")
cut = both.split("\n")
at = next(i for i, l in enumerate(cut) if "(row “z”)" in l)
ck([owed(sent(1, on("A"), on("z")), "\n".join(x)) for x in (cut[:at - 2] + cut[at + 1:], cut[:at] + ["**%s, 2026-12-27:** (row “z”) y" % k.OWNER] + cut[at + 1:])],
   [(True, True)] * 2, "one of the two deleted, or cut by hand: the Save is owed")
ck(notes(pulled("\n".join(cut[:at - 2] + cut[at + 1:]), sent(1, on("A"), on("z")))[0]).count("(row “A”) yes"), 1, "  and the next pull writes that one alone")
plain, twins = {"at": 2, "quote": "Text.", "row": "", "text": "yes"}, TABLE + "\n**%s, 2026-12-01:** yes\n" % k.OWNER
ck([owed(sent(3, plain), twins), owed(sent(3, on("A")), twins.replace("** yes", "** (row “A”) yes"))], [(False, False), (True, True)],
   "a plain note taken in before receipts passes as it did; an old labelled one is owed as it was")
one = pulled(TABLE, sent(3, plain, plain))[0].split("\n")
at = [i for i, l in enumerate(one) if ":** yes" in l]
ck((len(at), owed(sent(3, plain, plain), "\n".join(one[:at[1] - 2] + one[at[1] + 1:]))), (2, (True, True)), "two like plain notes and one receipt: owed")
fed = sent(4, plain, feedback="yes")
ck((owed(fed, pulled(TABLE, sent(4, plain))[0]), owed(sent(5, feedback="yes"), pulled(TABLE, sent(4, plain))[0]), owed(fed, pulled(TABLE, fed)[0])),
   ((True, True), (True, True), (False, False)), "a note's `yes` never answers for the feedback box")
long = sent(6, dict(plain, text="one\n\n## two\n- D\x31 — three\n➤ Answer: B\n```\n<!-- kn1 %s %s -->\nStatus: built — x" % ("a" * 64, "b" * 64)))
got = pulled(TABLE, long)[0]
ck((owed(long, got), k.answers_of(got)[0], k.note_receipts(got)[1] == set(k.note_keys(long)), "\n│ ## two\n" in got, any(k.fenced(got.split("\n")))),
   ((False, False), {}, True, True, False), "a long note's lines are its own: no heading, item, fence or receipt of theirs")
got, no = pulled(TABLE, sent(7, 5), sent(8, on("A")))
ck((notes(got), len(no)), (["(row “A”) yes"], 1), "a Save whose note does not read is refused, and the next one still lands")
ck([k.note_keys(dict(sent(1, plain), **x)) for x in ({"space": None}, {"at": None}, {"seq": None})] + [len(k.note_keys(dict(sent(1, plain), space=None), "sp-1"))],
   [[], [], [], 1], "an event with no room, time or number has no receipt; the pin's room stands in for one missing")
bare_ = pulled(TABLE, dict(sent(1, plain), space=None))[0]
ck((notes(bare_), "kn1" in bare_, notes(pulled(bare_, dict(sent(1, plain), space=None))[0])), (["yes"], False, ["yes"] * 2),
   "  its note is written without one, and again on a doubt")
ck(notes(pulled(TABLE, sent(1, dict(plain, key="z", kn1="z")))[0]), ["yes"], "a key the page sends is no receipt's")
ck(k.note_keys({"seq": 1, "at": "t", "from": "x", "space": "s", "data": {"comments": [plain], "sha": "\ud800"}}), [], "nor is half a character any name")
team = dict(sent(1, dict(plain, quote="Text [a](b)")), room_data=sent(1, plain)["data"], unwired="commit")
ck(k.note_keys(team), k.note_keys(sent(1, plain)), "a Team page's note goes by the data the room sent")
on_note = pulled(got, sent(9, {"at": 12, "quote": next(l for l in got.split("\n") if "(row “A”)" in l), "row": "", "text": "why?"}))[0]
ck((notes(on_note), k.receipts_kept(got, on_note)), (["(row “A”) yes", "why?"], None), "a note on a note goes under the whole of it")
got = pulled("# T\n\nText.\n\nLast.", sent(1, {"at": 4, "quote": "Last.", "row": "", "text": "here"}, feedback="free"))[0]
ck(notes(got), ["here", "free"], "a note on the last line stands above the feedback")
# as the page and the reader see it
got = pulled(TABLE, sent(1, on("A"), on("gone", quote="zz", at=40)))[0]
page, ctx = k.render_form(got, "t.md", draw=False)
seen = lambda page: re.sub(r'="[^"]*"', "", page).count(") yes")   # noqa: E731 -- the text drawn, no attribute's
quoted = "\n".join("> " + l if l.strip() else l for l in got.split("\n"))
shown = k.render_form("# T\n\n" + quoted + "\n", "t.md", draw=False)[0]
ck(("kn1" in page, seen(page), [n for n in ctx["anchors"] if "kn1" in got.split("\n")[n]], "kn1" in shown, seen(shown), k.note_receipts(quoted)[0]),
   (False, 2, [], False, 2, []), "the form shows both notes and no receipt, quoted ones too, and a quoted receipt proves nothing")
ck("kn1 zz" in k.render_form("# T\n\n<!-- kn1 zz -->\n", "t.md", draw=False)[0], True, "a malformed one stays in sight")
src = doc("Reader copy: on") + "\n" + HIDE % "One.\n\nOne." + "\n\nPublic.\n"
n = src.split("\n").index("One.")
got, no = pulled(src, sent(1, {"at": n, "quote": "One.", "row": "", "text": "zq"}), sent(2, {"at": n + 90, "quote": "One.", "row": "", "text": "zq lost"}))
rc = k.reader_copy(got)
ck((rc["mode"], rc["errors"], "zq" in "\n".join(rc["lines"]), notes(got), [w for w in no if "hidden line" in w] == no and len(no)), ("on", [], False, ["zq"], 1),
   "a note on a hidden line stays in its hide, and one that would stand in public is refused")
byx = lambda w: {"at": 2, "quote": "By x", "row": "", "text": w}   # noqa: E731
pri = "# T\n\nBy x\n\nStatus: proposed\n\nReader copy: on\n\nText.\n"
for late in (False, True):
    into = {"items": {}, "comments": [], "feedback": "", "priority": None if late else "high"}
    k.fold_saves(into, [], [], [sent(1, byx("n1"), byx("n2"))], now={}, text=pri)
    got = k.merge(pri, into)[0]
    got = k.merge(got, {"items": {}, "priority": "high"})[0] if late else got
    ck((copy(got)[0], copy(got)[2], len(notes(got)), "Priority: high" in got), ("on", [], 2, True),
       "notes over the head line leave room for the priority a %s Save sets" % ("later" if late else "same"))
for head, threads, sends in (("Status: proposed", 2, 2), ("Reader copy: on", 1, 3)):
    src = "# T\n\nBy x\n\n%s\n\nText.\n\n**D1 — Pick**\n- A — one\n- B — two\n\n➤ Recommended: A\n\n➤ Answer:\n" % head
    into, one = {"items": {}, "comments": [byx("t%d" % n) for n in range(threads)], "feedback": ""}, sent(1, *[byx("n%d" % n) for n in range(sends)], items={"D1": "B"})
    k.fold_saves(into, [], [], [one], now=k.answers_of(src)[0], text=src)
    got = k.merge(src, into)[0]
    ck((k.answers_of(got)[0], owed(one, got), head in got.split("\n")[:15], (k.reader_copy(got) or {"errors": []})["errors"]), ({"D1": "B"}, (False, False), True, []),
       "%d threads and %d notes over a header leave it in place and the answer taken: %s" % (threads, sends, head))
high = "# T\n\nBy x\n\nStatus: built — x\n\nReader copy: on\n\nText.\n"
got, no = pulled(high, *[sent(s, {"at": 2, "quote": "By x", "row": "", "text": "n%d" % s}) for s in range(1, 6)])
ck((k.reader_copy(got)["mode"], len(notes(got)), no), ("on", 5, []), "notes over the head line never push it past line 15: the rest join the feedback")
ck([k._save_restated(sent(1, on("A")), sent(2, on("z"))), k._save_restated(sent(1, items={"D1": "A"}), sent(2, on("z"), items={"D1": "B"}))], [False, True],
   "a Save with a note is never restated by a later one; answers alone are")
held = "# T\n\n**D1 — Pick**\n\nWhy.\n\n- A — one\n- B — two\n\n➤ Recommended: A\n\n➤ Answer:\n"
got, no = pulled(held, sent(1, {"at": 4, "quote": "Why.", "row": "", "text": "so ➤ Answer: B"}, items={"D1": "A"}))
ck((got == held, len(no)), (True, 1), "a note that would read as an answer is refused with its Save")
held = "# T\n\n**D1 — Pick**\n- A — one\n- B — two\n\n➤ Recommended: A\n\nMore on it.\n"
sv = sent(1, {"at": 8, "quote": "More on it.", "row": "", "text": "zq"}, items={"D1": "B"})
got, no = pulled(held, sv)
ck((no, notes(got), k.item_pick_of(k.parse(got)[1][0]) == k.item_pick_of(k.parse(k.merge(held, {"items": {"D1": "B"}})[0])[1][0])), ([], ["zq"], True),
   "a note on prose that an answer comes to stand over lands beside the answer")
got, no = pulled(got, sent(2, items={"D1": "A"}))
ck((no, notes(got), k.item_pick_of(k.parse(got)[1][0])[1], k.parse(got)[1][0]["recommended"], k.notes_owed(sv, got)), ([], ["zq"], "A", "A", False),
   "  and a second answer keeps the note, above it")
for src, quote in (("# T\n\n<!-- One.\n\nTwo.\n\nThree. -->\n", "Two."), ("# T\n\n<!-- One.\n\nTwo.\n", "Two."),
                   ("# T\n\nRun:\n\n    <!-- begin\n\nText.\n", "Text."), (doc("Reader copy: on") + "\n<!-- one\n\ntwo\n\n-->\n", "two"),
                   (doc("Reader copy: on") + "\n" + HIDE % "One." + "\n\n<!-- todo: tidy -->\n", "<!-- todo: tidy -->")):
    at = src.split("\n").index(quote)
    src, one = src + "\n**D1 — Pick**\n- A — one\n- B — two\n\n➤ Recommended: A\n\n➤ Answer:\n", sent(1, {"at": at, "quote": quote, "row": "", "text": "zq"}, items={"D1": "B"})
    got, no = pulled(src, one)
    ck((at in k.page_parts(src, draw=False)[4]["anchors"], no, notes(got), k.answers_of(got)[0], owed(one, got), "zq" in "\n".join((k.reader_copy(got) or {"lines": []})["lines"])),
       (True, [], ["zq"], {"D1": "B"}, (False, False), quote.startswith("<!--")), "a note by an author's comment holds no answer up: %r" % src[5:40])
for fb in ("log:\n```\nfoo", "log:\n<!-- foo", "log:\n~~~~\nfoo"):
    one, lost = {"at": 40, "quote": "gone", "row": "", "text": "zq"}, "# T\n\nText.\n"
    for sends in ([sent(1, one, feedback=fb)], [sent(1, feedback=fb), sent(2, one)]):
        got, no = lost, []
        for x in sends:
            got, out = pulled(got, x)
            no += out
        ck((no, [owed(x, got) for x in sends], pulled(got, *sends)[0] == got), ([], [(False, False)] * len(sends), True),
           "a note with no line stands clear of what the feedback leaves open: %r, %d Save(s)" % (fb[5:], len(sends)))
src, one = doc("Reader copy: on"), sent(1, {"at": 4, "quote": "Text.", "row": "", "text": "zq"}, feedback="---\n```\n  lead")
got, no = pulled(src, one)
ck((no, notes(got)[0], owed(one, got)), ([], "zq", (False, False)), "a reader-copy error of the feedback's is not laid on the note")
try:
    k.notes_fit(src + "\na <!-- b\n", src, k.reader_copy(src), [])
    ck("taken", "refused", "a note that broke the reader's copy")
except k.Stop as e:
    ck("break the reader's copy" in str(e), True, "a note that would break the reader's copy is refused")
top = "# T\n\nWritten by x\n\nStatus: proposed\n\nText.\n"
got = top
for n in range(1, 6):
    got, no = pulled(got, sent(n, {"at": 2, "quote": "Written by x", "row": "", "text": "n%d" % n}))
    ck((no, len(notes(got)), any(map(k.KEEL_STATUS_RE.match, got.split("\n")[:15])) == any(map(k.KEEL_STATUS_RE.match, top.split("\n")[:15]))), ([], n, True),
       "note %d over the header is taken, the Status line kept in its place" % n)
back = {"items": {}, "comments": [], "feedback": ""}
three = sent(1, on("A"), on("z"))
_, _, _, _, _, _, no, _, _ = k.separate_save_versions({"top": "x", "rel": "d.md"}, {}, TABLE, back, [], [], [three],
                                                       lambda cur, x: (cur, dict(x, data=dict(x["data"], comments=x["data"]["comments"][::-1]))))
ck([w for _, w in no], ["its notes were changed on the way in, so none can be told by its place"], "a prepare callback that reorders the notes is refused")
got, no = pulled("# T\n\nText.\n\n```\nopen\n", sent(1, on("A", at=90)))
ck((got, len(no)), ("# T\n\nText.\n\n```\nopen\n", 1), "a note that would stand in the author's own open fence is refused")
rq = "# T\n\n## Requirements\n\n- **R1 · must** — One.\n  - Why: because.\n- **R2 · should** — Two.\n"
one = pulled(rq, sent(1, {"at": 5, "quote": "- Why: because.", "row": "", "text": "zq"}, {"at": 6, "quote": "- **R2 · should** — Two.", "row": "", "text": "zq"}))[0].split("\n")
bare_ = [(r["text"], r["why"]) for r in k.req_parse(rq.split("\n"))]
ck(([(r["text"], r["why"]) for r in k.req_parse(one)], k.words(one)), (bare_, k.words(rq.split("\n")) + 6), "a receipt is no requirement's words, nor any of the doc's count")
held = "# T\n\nText.\n\n%s\n➤ Recommended: A\n\n➤ Answer:\n" % ASK
sv = sent(1, {"at": held.split("\n").index("Text."), "quote": "Text.", "row": "", "text": "zq"}, items={"D1": "neither, use the third"})
got, no = pulled(held, sv)
ck((no, notes(got), "**Reopened.**" in got, owed(sv, got)), ([], ["zq"], True, (False, False)), "a held pick: the item reopened, the note beside it whole")
veil = doc("Reader copy: on") + "\n" + HIDE % "One.\n\nTwo." + "\n\nPublic.\n"
ck(notes(pulled(veil, sent(1, {"at": None, "quote": "", "row": "", "text": "zq"}))[0]), ["zq"], "a note that names no line is no hidden line's")
sv = sent(1, on("A"), items={"D1": "A"})
ck(k.save_owed(sv, pulled(TABLE + "\n" + ASK + "\n➤ Recommended: A\n\n➤ Answer:\n", sv)[0]), False, "an answer and a note in one Save are owed no more")
main = pulled(TABLE, sent(1, on("A")))[0]
ck(k.save_lacks(dict(sent(1, on("A")), data=dict(sent(1, on("A"))["data"], items={}), room_data=sent(1, on("A"))["data"]), main), False, "nor on main, asked of the notes alone")
for src in ("- <!-- aside\n\n  hidden words\n\n  more\n\n  -->\n\nText.\n", "- a\n  - b\n\n     <!-- aside\n\n    hidden words\n\n    more\n\n     -->\n\nText.\n",
            "1. <!-- aside\n\n   hidden words\n\n   more -->\n\nText.\n"):
    src = "# T\n\n" + src
    at = next(n for n, l in enumerate(src.split("\n")) if "hidden words" in l)
    got, no = pulled(src, sent(1, {"at": at, "quote": "hidden words", "row": "", "text": "zq"}))
    ck((no, notes(got), src.split("-->")[0] in got), ([], ["zq"], True), "a note in a list item's comment stands past its end: %r" % src[5:20])
ck(k.comment_end("a\n\n    <!-- begin\n\nText.\n\n-->".split("\n"), 4), 4, "a comment's mark in indented code opens none")
# round 2's: each reader of the raw text, and each place a note can stand
veil = doc("Reader copy: on")
for tag, name in (("<!--\nreader-hide\n-->\nx\n", "its tag over three lines"), (OPEN + "\n```\n" + SHUT + "\n```\n", "its close tag fenced in it")):
    src = veil + "\n" + tag + "\nSecret.\n\nSecret.\n\n" + SHUT + "\n\nPublic.\n\n**D1 — Pick**\n- A — one\n\n➤ Recommended: A\n\n➤ Answer:\n"
    got, no = pulled(src, sent(1, {"at": 0, "quote": "Secret.", "row": "", "text": "zq"}))
    ck((k.reader_copy(src)["errors"], [w for w in no if "hidden line" in w] == no and len(no), got == src), ([], 1, True), "a note on a hidden line never lands in public: " + name)
src = "# T\n\n<!-- One.\n\nTwo. -->\n\nText.\n"
got, no = pulled(src, sent(1, {"at": 2, "quote": "<!-- One.", "row": "", "text": "zq"}))
ck((no, got.startswith("# T\n\n<!-- One.\n\nTwo. -->\n\n<!-- kn1 ")), ([], True), "a note on a comment's line stands past its end: a receipt closes no author's comment")
got, no = pulled(veil + "\n**D1 — Pick**\n- A — one\n- B — two\n\n➤ Recommended: A\n\n➤ Answer:\n",
                 sent(1, {"at": 4, "quote": "Text.", "row": "", "text": "is it in the reader-hide part?"}, items={"D1": "B"}))
ck((no, k.reader_copy(got)["errors"], k.answers_of(got)[0], len(notes(got))), ([], [], {"D1": "B"}, 1), "a note that names the hide tag in prose holds no answer up")
held = "# T\n\n**D1 — Pick**\n- A — one\n- B — two\n\n➤ Recommended: A\n\nMore on it.\n"
sv = sent(1, {"at": 8, "quote": "More on it.", "row": "", "text": "zq\nand more"}, items={"D1": "B"})
got = pulled(held, sv)[0]
drawn = k.answers_of(got)[0]["D1"]
again = sent(2, items={"D1": drawn}, feedback="fb")
ck(("kn1" in drawn, "zq" in drawn, owed(again, pulled(got, again)[0])), (False, True, (False, False)), "an answer that holds a note reads as the page shows it, and clears")
twice, no = pulled(got, sent(3, items={"D1": drawn.replace("B", "A", 1) + "\n\nand mine"}))
ck((no, twice.count("zq"), k.notes_owed(sv, twice), "More on it." in twice, "and mine" in twice), ([], 1, False, True, True), "an edited box keeps one copy of the note in it, whole, and the owner's words")
for status in ("Status: open — waits", "Status: draft", "**Status:** resolved — x"):
    text = got = "# T\n\nBy x\n\n%s\n\nText.\n" % status
    for n in range(1, 7):
        got, no = pulled(got, sent(n, {"at": 2, "quote": "By x", "row": "", "text": "n%d\nmore" % n}))
    ck((no, len(notes(got)), k.status_of(got.split("\n"))), ([], 6, k.status_of(text.split("\n"))), "six notes over a header keep its line in it: " + status)
for fb in ("Status: built — x", "Status: draft"):
    one = sent(1, *[{"at": 2, "quote": "Text.", "row": "", "text": "zq\nand\nmore"}] * 2, feedback="so\n" + fb)
    got, no = pulled("# T\n\nText.\n", one)
    ck((no, notes(got), owed(one, got)), ([], ["zq", "zq", "so"], (False, False)), "a feedback line spelled as a Status is no header: " + fb)
rq = ["## Requirements", ""] + ["- **R%d · must** — One.\n  - Why: because." % n for n in range(1, 19)]
text = "# T\n\n" + "\n".join(rq) + "\n"
at = text.split("\n").index("  - Why: because.")
got = pulled(text, sent(1, *[{"at": at, "quote": "- Why: because.", "row": "", "text": "zq"}] * 3))[0]
over = lambda text: any("over its cap" in w for w in (k.req_lint(text) or [[], []])[1])   # noqa: E731
ck((len(notes(got)), "## Open feedback" in got, over(got)), (3, False, False), "a receipt is no line of the Requirements section's cap")
got = pulled(TABLE, sent(1, on("A", text="one\n\ntwo words\nthree")))[0]
ck(k.words(got.split("\n")), k.words(TABLE.split("\n")) + 8, "nor is the bar before a note's later line a word")
got = pulled(TABLE, sent(1, plain), sent(2, feedback="yes"))[0]
ck((notes(got).count("yes"), owed(sent(2, feedback="yes"), got)), (2, (False, False)), "a later feedback `yes` is written beside a note's `yes`")
_, _, _, _, _, _, no, _, _ = whole = k.separate_save_versions({"top": "x", "rel": "d.md"}, {"space": "sp-1"}, TABLE, {"items": {}, "comments": [], "feedback": ""}, [], [],
                                                             [dict(three, space=None, data=dict(three["data"], items={"D9": "A"}))], lambda cur, x: (cur, dict(x, data=dict(x["data"], items={}))))
got = whole[0]
ck((no, k.note_receipts(got)[1] == set(k.note_keys(dict(three, data=dict(three["data"], items={"D9": "A"}))))), ([], True),
   "a prepare callback that leaves an answer out: the notes keep the name the room gave the event, its room the pin's")
real = k.answer_main, k._answer_git_env, k._read_git_blob
k.answer_main, k._answer_git_env, k._read_git_blob = lambda top: "main", lambda top, deadline=None: None, lambda *a, **kw: ("ok", main)
try:
    ck([k.saves_on_main("x", "b", "d.md", [sent(n, on("A"))]) for n in (1, 2)], [True, False], "a labelled note that landed is on main, and its words in a later Save are not")
finally:
    k.answer_main, k._answer_git_env, k._read_git_blob = real
print("decisions, replies, saved notes and feedback left out (S11):")
APART, UNDER, DEBRIS, INTEXT, NOTEEND, ITEMEND, ANSWERED, EMPTY, OPTIONS = OMITS = (
    "a reply stands apart", "a decision holds this line in the doc", "a decision's line stands outside", "a saved note starts inside",
    "straight under a saved note", "straight under a decision", "'s answer, and may be the owner's", "'s empty answer, and may be it", "'s options")
HEAD_ON = "# T\n\nReader copy: on\n\n"


def omitted(text):
    """(TEXT's lines left, blank ones and the first two aside; [(line, a word of the error)]) of its clean reader copy."""
    r = k.reader_copy(text)
    ck(r and r["errors"], [], "  a clean copy to start from")
    out, errors = k.reader_omit(text.split("\n"), r, k.parse("\n".join(r["lines"]))[1])
    return ([l for i, l in enumerate(r["lines"]) if i not in out and l.strip()][2:],
            [(int(e.split(": ")[1][5:]), next(w for w in OMITS if w in e)) for e in errors])


def leaves(src, want, what):
    ck(omitted(HEAD_ON + src), (want, []), what)


def refuses(src, n, why, what, fixed=None, want=None):
    """SRC is refused at its line N; FIXED, the repair the message names, leaves WANT."""
    ck(omitted(HEAD_ON + src)[1], [(n + 4, why)], what)
    if fixed is not None:
        leaves(fixed, want, "  repaired")


TAIL, KEPT = "\n## Summary\n\nPublic.\n\n> Public quote.\n", ["## Summary", "Public.", "> Public quote."]
NEW = "**D1 — Pick**\n- A — yes\n- B — no%s\n\n➤ Recommended: A%s\n\n➤ Answer: A\n"
for inner in ("**D2 — Old**", "Open feedback: old", "---", "## Old section", "```", "➤ Answer: B", OWNER + " old", "> **Done.** old"):
    for spots in ((1, 0), (0, 1), (1, 1)):
        put = tuple("\n<!--\n%s\n-->" % inner if s else "" for s in spots)
        leaves(NEW % put + TAIL, KEPT, "a comment holding `%s` cuts no decision short, %r" % (inner, spots))
    leaves("**D1 — Pick**\n➤ Answer: A\n<!--\n%s\n-->\n> **Reopened.** zq\n" % inner + TAIL, KEPT, "nor parts its reply from it")
twin = "<!--\n%s-->\n\n" % (NEW % ("", "")) + NEW % ("", "") + TAIL
leaves(twin, KEPT, "a decision commented out above its own new copy")
half = "**D1 — Pick**\n➤ Answer: A\n<!--\n```\n-->\n\n## Next\n\n```\n**D2 — quoted**\n```\n"
refuses(half, 10, UNDER, "half a fence in a comment makes a quoted decision a live one in the form")
NEXT = "**D1 — Pick**\n- A — yes\n- B — no\n\n➤ Recommended: A\n\n➤ Answer: A\n<!--\n---\n-->\nD9 — zq\n➤ Recommended: A\n"
ck(omitted(HEAD_ON + NEXT)[1], [(15, UNDER), (16, DEBRIS)], "a decision the comment above it alone parts from the last answer")

MANY = "%s\n\n  > **Reopened.** zq\n  > zq\n\n> " + k.OWNER + " (2026-12-26): zq\n\n> plain zq\n\n" + OWNER + " zq\n\n> **Settled.** Save zq: zq\n> **Done.** zq\n"
for item in (NEW % ("", ""), BULLET.rstrip("\n") + " A\n", "**D1 — Pick**\n➤ Answer: A\n", "**D1 — Pick**\n- A — yes\n- B — no\n\n➤ Recommended: A\n"):
    leaves(MANY % item + TAIL, KEPT, "every reply under it goes too, past blanks and a note: %r" % item[-24:])
for label in ("Done.", "Fixed.", "Void.", "Design pass.", "Applied 2026-12-20."):
    leaves(NEW % ("", "") + "\n> **%s** zq\n\nPublic one.\n\n> Its quote.\n" % label, ["Public one.", "> Its quote."], "text under a `%s` reply is public, and a quote under that" % label)
back = HEAD_ON + NEW.replace("Answer: A", "Answer:") % ("", "") + TAIL
for word in ("neither, zq", "A", "neither again, zq", "B"):
    back = k.merge(back, {"items": {"D1": word}})[0]
    back = back.replace("\n## Summary", "\n%s zq on %s\n\n## Summary" % (OWNER, word), 1)
    ck(omitted(back), (KEPT, []), "reopened, noted, picked and back through merge, `%s`" % word)
ck((back.count("**Reopened.**") > 0, back.count(" zq on ")), (True, 4), "  with the replies and notes it left there")

ck(omitted("# T\n\n**D1 — P**\n➤ Answer: A\n\nReader copy: on\n\n> **Done.** zq\n\n> zq\n" + TAIL), (KEPT, []), "the head line parts no reply from its decision")
INNER = "- **D1 — Pick**\n  - A — yes\n  - B — no\n\n  ➤ Recommended: A\n"
for under in ("\n  ➤ Answer: A\n\n  > **Done.** zq\n\n  zq vendor\n\n  > **Revised.** zq\n", "\n  ➤ Answer: A\n\n  - zq why\n", "\n  Closed unanswered: zq\n",
              "\n  ➤ Answer: A\n\n  > **Done.** zq\n\n  ```\n  zq\n\n  zq\n  ```\n"):
    leaves(INNER + under + TAIL, KEPT, "text indented into a decision's list item is its own: %r" % under[-22:])
leaves("- **D1 — Pick** ➤ Answer: A\n\n  - zq why\n" + TAIL, KEPT, "in the one-line form too")
OPEND = NEW.replace("Answer: A", "Answer:") % ("", "")
for said in ("B\n\n> you wrote this\n\nNo, zq", "> you wrote this\n\nNo, zq", "B\n> you wrote this\n\nNo, zq", "B\n\n> q\n\n```\nzq\n```",
             "B\n\n> **Note** you wrote\n\nNo, zq", "> **A.** you wrote\n\nNo, zq", "B\n\n> **Recommended.** A since\n\nNo, zq",
             "B\n\n> **Fixed price** is what A offers\n\nNo, zq", "B\n\n> **Accepted risk:** a day\n\nNo, zq", "B\n\nOpen feedback stays private: zq\n\nzq"):
    doc = k.merge(HEAD_ON + OPEND + TAIL, {"items": {"D1": said}})[0]
    n = next(i for i, l in enumerate(doc.split("\n"), 1) if l in ("No, zq", "```") or l.startswith("Open feedback stays"))
    ck(omitted(doc)[1], [(n, ANSWERED)], "the owner's words after a quote in an answer, from a Save: %r" % said)
refuses("**D1 — Pick**\n➤ Answer:\n\nzq B because\n", 4, EMPTY, "an answer a blank line below its empty mark", "**D1 — Pick**\n➤ Answer: zq B because\n", [])
leaves("- **D1 — Pick**\n  ➤ Answer:\n\n  zq B because\n" + TAIL, KEPT, "in a list item it goes with the decision")
refuses("**D1 — Pick**\n- A — yes\n- B — no\n\n<!--\n➤ Recommended: A\n-->\n\n➤ Answer: B\n\nzq two\n", 11, UNDER, "an answer's second paragraph, its Recommended line in a comment")

for said in ("B, zq1\n\n---\n\nzq2", "B\n\n## Why\n\nzq2"):
    doc = k.merge(HEAD_ON + INNER + "\n  ➤ Answer:\n" + TAIL, {"items": {"D1": said}})[0]
    ck(("zq2" in doc, omitted(doc)), (True, (KEPT, [])), "a heading or a rule in a list item's answer ends nothing, from a Save: %r" % said)
leaves("- **D1 — Pick** ➤ Answer: A\n\n\tzq why\n" + TAIL, KEPT, "nor does a tab's indent")
leaves("- **D1 — Pick** ➤ Answer: A\n\n  - **D2 — Sub** ➤ Answer: B\n\n  zq why D1\n\n  - zq more\n" + TAIL, KEPT, "nor a decision nested in it")
leaves("- Parent:\n\n  **D1 — Pick** ➤ Answer: A\n\n  Its paragraph.\n\n  - child\n\n- Sibling\n", ["- Parent:", "  Its paragraph.", "  - child", "- Sibling"],
       "a decision that is a paragraph of a public item takes none of the item's text")
leaves("- Parent\n\t- **D1 — Pick** ➤ Answer: A\n\n\t- sibling\n", ["- Parent", "\t- sibling"], "nor does one in a tab-indented list take its siblings")
nested = "- **D1 — Pick** ➤ Answer: A\n\n  - **D2 — Sub**\n    - A — yes\n\n    ➤ Recommended: A\n\n    ➤ Answer: B\n\n    > you wrote this\n\nNo, zq\n"
refuses(nested, 12, ANSWERED, "text under a nested decision's quote")
outer = "- **D1 — Pick**\n  - A — yes\n  - B — no\n\n  ➤ Recommended: A\n\n  ➤ Answer: B\n\n  - **D2 — Sub** ➤ Answer: B\n\n"
for quote in ("  > you wrote this", "> you wrote this"):
    refuses(outer + quote + "\n\nNo, zq\n", 13, ANSWERED, "text under the outer decision's quote, below a nested one: %r" % quote)
leaves("- **D1 — Pick** ➤ Answer:\n\n  - **D2 — Sub** ➤ Answer: A\n\n    Its why.\n\nPublic para.\n", ["Public para."], "a nested decision's own text is no empty answer of the outer one's")
for lead in ("- Parent:\n\n  **D1 — Pick**\n  - A — yes\n  - B — no\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n", " **D1 — Pick**\n - A — yes\n - B — no\n\n ➤ Recommended: A\n\n ➤ Answer:\n"):
    for said in ("B\n\n## zq why\n\nzq2", "B, zq1\n\n---\n\nzq2"):
        doc = k.merge(HEAD_ON + lead + TAIL, {"items": {"D1": said}})[0]
        ck([w for _, w in omitted(doc)[1]], [ANSWERED], "a heading or a rule in the answer of a decision with an indent and no bullet: %r" % (lead[:9] + said))
for lead, pad in (("1. ", "  "), ("- ", " "), ("", "  ")):
    for said in ("B\n\n## zq why\n\nzq2", "B, zq1\n\n---\n\nzq2"):
        doc = k.merge(HEAD_ON + "%s**D1 — Pick**\n%s- A — yes\n%s- B — no\n\n%s➤ Recommended: A\n\n%s➤ Answer:\n" % (lead, pad, pad, pad, pad) + TAIL, {"items": {"D1": said}})[0]
        ck([w for _, w in omitted(doc)[1]], [ANSWERED], "nor where the answer's line stands left of its bullet's text: %r" % (lead + pad + said))
doc = k.merge(HEAD_ON + "-\t**D1 — Pick**\n  - A — yes\n  - B — no\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n" + TAIL, {"items": {"D1": "B, zq1\n\n---\n\nzq2"}})[0]
ck(("zq2" in doc, omitted(doc)), (True, (KEPT, [])), "a tab after the bullet moves no answer out of its item")
stood = "**D1 — Pick**\nWhy zq.\n\nReversible: yes\n\n➤ Recommended: A\n\n> **Applied.** Stood 2026-12-26: zq\n\n- A — zq yes\n- B — zq no\n"
refuses(stood, 10, OPTIONS, "options under the reply `keel stand` puts below a Recommended line")
split = k.merge(HEAD_ON + stood, {"items": {}, "comments": [{"at": (HEAD_ON + stood).split("\n").index("- A — zq yes"), "quote": "- A — zq yes", "text": "zq"}]})[0]
ck((" zq\n\n- B" in split, [w for _, w in omitted(split)[1]]), (True, [OPTIONS]), "  with a note between them too")
SAID = "> " + k.OWNER + " (2026-12-26): zq"
refuses("**D1 — Pick**\n➤ Answer:\n\n> you wrote this\n\nNo, zq\n", 6, EMPTY, "text under an empty answer's quote")
refuses("**D1 — Pick**\n- A — yes\n\n➤ Recommended: A\n\n%s\n\nzq more\n" % SAID, 8, ANSWERED, "text under the owner's dated quote, with no Answer line")
refuses(NEW % ("", "") + "\n> **Done.** zq\n\n%s\n\nzq more\n" % SAID, 13, ANSWERED, "the owner's follow-up under an agent's reply")
leaves(NEW % ("", "") + "\n%s\n\n> **Done.** zq\n\nPublic one.\n" % SAID, ["Public one."], "an agent's reply under the owner's, and public text below")

print("feedback:")
far = "\n".join("Public %d.\n" % i for i in range(8)) + "\n"
many8 = ["Public %d." % i for i in range(8)]
for title in ("## Open feedback", "**Open feedback.** zq", "Open feedback:", "## 9. Feedback from the owner"):
    leaves(far + title + "\n\nzq\n\n## zq\n\n- zq\n\n---\n\nzq\n", many8, "a late `%s` takes the tail, later headings too" % title)
    leaves(far + NEW % ("", "") + title + "\n\n%s zq:\n- D9 — zq\n\nzq\n\n### zq\n\nzq\n" % OWNER, many8, "  under a decision, with a bare D9 in it")
leaves(far + "# Feedback from the owner, week 52\n\nPublic.\n", many8 + ["# Feedback from the owner, week 52", "Public."], "an H1 like it, past line 15, takes nothing")
ck(omitted("# Feedback from the owner, week 52\n\nReader copy: on\n\n%s zq\n%s" % (OWNER, TAIL)), (KEPT, []), "nor does the title, a note under it")
leaves("Open feedback: see the end.\n" + TAIL, ["Open feedback: see the end."] + KEPT, "an early lead is no tail")
leaves("## Open feedback\n\nGoes at the end.\n" + TAIL, ["## Open feedback", "Goes at the end."] + KEPT, "nor is an early section with no dated note")
for lead in ("## Open feedback", "Open feedback: none yet."):
    text = "# T\n\n%s\n\nReader copy: on\n\n%s zq\n%s" % (lead, OWNER, TAIL)
    r = k.reader_copy(text)
    out, errors = k.reader_omit(text.split("\n"), r, k.parse("\n".join(r["lines"]))[1])
    ck(([l for i, l in enumerate(r["lines"]) if i not in out and l.strip()], errors), (["# T", lead, "Reader copy: on"] + KEPT, []),
       "an early `%s` the head line parts from the note" % lead)
leaves("## Open feedback\n\n%s zq\n\nzq\n\n## zq\n\nzq\n" % OWNER, [], "an early section with a dated note is the tail")
leaves("## Open feedback\n<!-- c -->\n\n%s zq\n\nzq\n" % OWNER, [], "so it is through a comment")
short = k.merge(HEAD_ON + "Public.\n", {"items": {}, "feedback": "zq\n\nzq two", "comments": [{"at": 99, "quote": "lost zq\nand zq\n<!-- zq", "text": "zq"}]})[0]
ck((short.count("(on “lost zq"), omitted(short)), (1, (["Public."], [])), "a Save's feedback and a note that lost its two-line quote, in a short doc")
for title, want in (("## Open feedback", None), ("### 3. Open feedback", None), ("# Feedback from the owner", "on"), ("Open feedback: zq", "on"), ("**Open feedback.** zq", "on")):
    for gap in ("<!-- c -->", "\n<!-- c\n\nc -->\n", HIDE % "zq"):
        got = k.reader_copy("# T\n\n%s\n%s\n%s zq\n\nReader copy: on\n\nText.\n" % (title, gap, OWNER))
        if "hide" in gap:   # refused as a tag in feedback, and so still there
            ck(bool(got and got["errors"]), True, "a hide under `%s` opts nothing in" % title)
        else:
            ck(got and (got["mode"], got["errors"]), want and (want, []), "a head line in the feedback of `%s`, a comment between" % title)
got = k.reader_copy("# T\n\n## Open feedback\n<!-- c -->\n\nReader copy: on\n\n%s zq\n\nText.\n" % OWNER)
ck(got and got["mode"], "on", "the lookahead stops at a real head line")

for early in ("Open feedback: see the end.\n", "## Open feedback\n\nGoes at the end.\n", "<!-- Open feedback: old -->\n", far + "# Open feedback\n", ""):
    doc = HEAD_ON + early + TAIL
    kept = omitted(doc)[0]
    for save in ({"feedback": "zq one\n\nzq two"}, {"comments": [{"at": 999, "quote": "lost A", "text": "zq one"}, {"at": 999, "quote": "lost B", "text": "zq two"}]}):
        once = k.merge(doc, dict({"items": {}}, **save))[0]
        twice = k.merge(once, {"items": {}, "feedback": "zq three\n\nzq four"})[0]
        ck((omitted(once), omitted(twice)), ((kept, []), (kept, [])), "a Save's feedback goes whole, twice, past %r (%s)" % (early[-24:], list(save)[0]))
    ck(twice.count("\n## Open feedback\n") - early.count("## Open feedback\n"), 1, "  under one heading of its own")
HALF = "<!-- old:\n```\n-->\n"
hidden = HEAD_ON + far + "Open feedback: at the end.\n\n" + HALF + "\n**D1 — Pick**\n➤ Answer: A\n\n## Pub\n\n```\nx\n```\n"
lifted = HEAD_ON + "**D1 — Pick**\n➤ Answer: zq\nzq\nzq\nzq\nzq\n\n## Notes\n\nOne.\n\nTwo.\n\nOpen feedback: at the end.\n" + TAIL
ck(lifted.split("\n").index("Open feedback: at the end.") >= k.KEEL_HEAD, True, "a marker past the head, for the Saves that lift it")
for doc, items, what in ((hidden, {}, "half a fence in a comment hides the last decision from the doc's own parse"), (lifted, {"D1": "A"}, "the Save's own answer lifts the marker into the head")):
    once = k.merge(doc, {"items": items, "feedback": "zq one\n\nzq two"})[0]
    twice = k.merge(once, {"items": {}, "feedback": "zq three\n\nzq four"})[0]
    ck([("zq" in "".join(omitted(d)[0]), omitted(d)[1], d.count("\n## Open feedback\n")) for d in (once, twice)], [(False, [], 1)] * 2, "a Save's feedback goes whole where " + what)
atone = HEAD_ON.replace("Reader", "Status: proposed — zq\n\nPriority: high\n\nReader") + "One.\n\nTwo.\n\nThree\nand on.\n\nOpen feedback: at the end.\n" + TAIL
once = k.merge(atone, {"items": {}, "feedback": "zq one\n\nzq two", "priority": "normal"})[0]
ck((atone.split("\n").index("Open feedback: at the end."), "Priority" in once, [l for l in omitted(once)[0] if l.startswith("zq")], omitted(once)[1]), (15, False, [], []),
   "a Save that takes the Priority line out leaves its feedback the owner's")
for asks in (({}, "zq one\n\nzq two"), ({"D1": "A"}, "")), (({}, "zq one\n\nzq two"), ({"D1": "A"}, "zq three\n\nzq four")):
    doc = lifted
    for items, words in asks:
        doc = k.merge(doc, {"items": items, "feedback": words})[0]
    ck(("zq" in "".join(omitted(doc)[0]), omitted(doc)[1]), (False, []), "so does a later Save that lifts the marker, %r" % asks[1][1])
noted = lifted.split("## Summary")[0].rstrip("\n") + "\n<!-- c -->\n"
for items, words in (({}, "zq one\n\nzq two"), ({"D1": "A"}, "")):
    noted = k.merge(noted, {"items": items, "feedback": words})[0]
ck(("zq" in "".join(omitted(noted)[0]), omitted(noted)[1]), (False, []), "nor a lead with a comment under it")
for title, below, words in (("**Open feedback.**\nIts prose.\n", "", "zq"), ("## Open feedback\n\nIts prose.\n", TAIL, "zq"), ("## Open feedback\n\nIts prose.\n", "", "zq\n\n## zq h\n\nzq")):
    doc = HEAD_ON + far + title + below
    was = doc.count("## Open feedback")
    for _ in range(3):
        doc = k.merge(doc, {"items": {}, "feedback": words})[0]
    ck(doc.count("## Open feedback") - was, 1, "three Saves add one heading below %r" % (title + below)[:34])
bare = k.merge("# T\n\nReader copy: on\n\nText.\n\n## Open feedback\n", {"items": {}, "feedback": "zq one\n\nzq two"})[0]
ck((bare.count("## Open feedback"), omitted(bare)), (1, (["Text."], [])), "an empty feedback heading at a short doc's end takes a Save's")
titled = "# Feedback from the owner, week 52\n\nReader copy: on\n" + TAIL
ck(omitted(k.merge(titled, {"items": {}, "feedback": "zq one\n\nzq two"})[0]), (KEPT, []), "nor does a title like it take a Save's")
plain = "# T\n\nOpen feedback: see the end.\n\nText.\n"
ck(k.merge(plain, {"items": {}, "feedback": "one"})[0].count("## Open feedback"), 0, "an ordinary doc's Save is written as before")
approved = k.approve_text("# T\n\nStatus: proposed — zq\n\nReader copy: on\n\nOpen feedback: at the end.\n" + TAIL, "2026-12-28")
ck(("(page):** approved" in approved, [l for l in omitted(approved)[0] if "(page)" in l], omitted(approved)[1]), (True, [], []), "an Approve's line goes as a note does")

print("saved notes:")
leaves("One.\n\n%s zq\nzq\n\nTwo.\n\n- a\n- %s zq\n  zq\n- b\n  - %s zq\n- c\n" % (OWNER, OWNER, OWNER), ["One.", "Two.", "- a", "- b", "- c"], "a paragraph and an item of its own, nested too")
leaves("%s zq\n> Status: zq\n\nTwo.\n\n> Quote.\n" % OWNER, ["Two.", "> Quote."], "with the quote straight under it")
leaves("One.\n\n%s zq\n%s zq\n\nBy hand.\n" % (OWNER, OWNER), ["One.", "By hand."], "two in one paragraph; past the blank line the text is the author's")
leaves("```\n%s kept\n➤ Answer: kept\n```\n\nWrite `%s` so.\n" % (OWNER, OWNER), ["```", OWNER + " kept", "➤ Answer: kept", "```", "Write `%s` so." % OWNER], "a quoted one stays")
base = HEAD_ON + "Same.\n\nSame.\n\n| A | B |\n| --- | --- |\n%s\n| c | d |\n\nBefore.\n%s\n\nLast.\n" % (HIDE % "| zq cell | x |", HIDE % "zq hidden")
rows = base.split("\n")
at = [i for i, l in enumerate(rows) if l == "Same."] + [rows.index("| c | d |"), rows.index("Before."), rows.index("zq hidden"), len(rows) - 5]
save = [{"at": at[1], "quote": "Same.", "text": "zq on the second"}, {"at": at[2], "quote": "| c | d |", "row": "zq cell <!-- zq", "text": "zq row"},
        {"at": rows.index(OPEN, at[3]), "quote": OPEN, "text": "zq on open"}, {"at": rows.index(SHUT, at[3]), "quote": SHUT, "text": "zq on shut"},
        {"at": at[4], "quote": "zq hidden", "text": "zq in it\n\nzq more"}, {"at": 99, "quote": "Same.", "text": "zq moved"}]
saved, rep = k.merge(base, {"items": {}, "comments": save})
got = omitted(saved)
ck((rep["notes"] + rep["notes_to_feedback"], got), (6, (["Same.", "Same.", "| A | B |", "| --- | --- |", "| c | d |", "Before.", "Last."], [])),
   "a repeated line's, a hidden row's label, one on either hide tag and a moved one, through merge")

print("what is ambiguous is refused:")
refuses("Text.\n%s zq\n" % OWNER, 2, INTEXT, "a note inside a paragraph", "Text.\n\n%s zq\n" % OWNER, ["Text."])
refuses("- a\n  %s zq\n" % OWNER, 2, INTEXT, "in an item's text", "- a\n  - %s zq\n" % OWNER, ["- a"])
refuses("Text. %s zq\n" % OWNER, 1, INTEXT, "or at a line's end")
refuses("> %s zq\n" % OWNER, 1, INTEXT, "or in a quote away from a decision")
for under in ("- a", "| a |", "## Next", "---", "```\nx\n```", "  - a", "A — a\nB — b"):
    refuses("%s zq\n%s\n" % (OWNER, under), 2, NOTEEND, "`%s` straight under a note" % under.split("\n")[0], "%s zq\n\n%s\n" % (OWNER, under), under.split("\n"))
refuses("- %s zq\n  - zq\n- b\n" % OWNER, 2, NOTEEND, "a note's own sub-bullets")
refuses("%s zq\n**D1 — Pick**\n➤ Answer: A\n" % OWNER, 2, NOTEEND, "a decision too: a Save may hold one")
refuses(NEW % ("", "") + "\n```\nx\n```\n", 9, ANSWERED, "a fence under an answer", NEW % ("", "") + "\n---\n\n```\nx\n```\n", ["---", "```", "x", "```"])
for item in ("**D1 — Pick**\n➤ Answer: A\n%s", "**D1 — Pick**\n➤ Answer: A\n> **Done.** zq\n%s"):
    under = "```\nx\n```\n" if "Done" not in item else "Text.\n"
    refuses(item % under, item.count("\n") + 1, ITEMEND, "`%s` straight under a decision or its reply" % under.split("\n")[0], item % ("\n" + under), under.rstrip("\n").split("\n"))
refuses("**D1 — Pick**\n\n➤ Recommended: A\n\nReversible: yes\n", 5, DEBRIS, "a mark past its decision", "**D1 — Pick**\n\nReversible: yes\n➤ Recommended: A\n", [])
refuses("Text.\n\n➤ Answer: A\n", 3, DEBRIS, "an answer with no decision", "Text.\n\n```\n➤ Answer: A\n```\n", ["Text.", "```", "➤ Answer: A", "```"])
for src, n in (("Pick a host ➤ Answer: zq\n", 1), ("### D1 — Pick\n\n**➤ Answer:** B zq\n", 3), ("1. ➤ Recommended: zq\n", 1), ("| D1 | ➤ Answer: zq |\n", 1),
               ("**➤ Recommended:** zq\n", 1), ("Text ➤ **Answer:** zq\n", 1), ("➤\u00a0Answer: zq\n", 1), ("➤ Answer (the arm's): zq\n", 1), ("➤ Answer (Sam, on the page, 2026-12-24): B, zq\n", 1), ("➤ Recommended (council v1.2): zq\n", 1), ("Reversible: mostly, zq\n", 1), ("- **D4 Corpus = all** ➤ Answer: C1–C12; zq\n", 1)):
    refuses(src, n, DEBRIS, "a stray mark anywhere in a line: %r" % src)
leaves("Write `➤ Answer: x` there.\n", ["Write `➤ Answer: x` there."], "one quoted in a line stays")
leaves("Write it under ➤ Answer. Then: save.\n", ["Write it under ➤ Answer. Then: save."], "a mark named in prose stays")
callout = k.merge(HEAD_ON + "Public para.\n\n> **Note.** A public callout.\n\nEnd.\n", {"items": {}, "comments": [{"at": 4, "quote": "Public para.", "text": "zq"}]})[0]
ck(omitted(callout), (["Public para.", "> **Note.** A public callout.", "End."], []), "a public callout under a noted paragraph is no reply")
refuses("%s zq\n\n> %s (2026-12-26): zq\n" % (OWNER, k.OWNER), 3, APART, "the owner's dated reply apart from its note")
refuses("Text.\n\n> **Settled.** zq\n", 3, APART, "a reply of keel's under public text", "Text.\n\n%s\n" % (HIDE % "> **Settled.** zq"), ["Text."])
for label in ("Done.", "Fixed.", "Not done — yours.", "Answered.", "Note 2, taken in.", "taken into the plan, with a label that goes on past forty letters"):
    refuses("%s zq\n\n> **%s** zq\n" % (OWNER, label), 3, APART, "a `%s` reply apart from its note" % label, "%s zq\n> **%s** zq\n" % (OWNER, label), [])
for label in ("Note.", "Warning", "Tip:"):
    leaves("%s zq\n\n> **%s** Public.\n" % (OWNER, label), ["> **%s** Public." % label], "a `%s` callout below a note is the author's" % label)
for words, want in (("Fix:\n- zq a\n- zq b", NOTEEND), ("zq\n## zq h", NOTEEND), ("zq\n```\nzq\n\nzq\n```", NOTEEND), ("zq\n> zq q", None)):
    doc = HEAD_ON + "Public para.\n" + TAIL
    for said in (words, "and zq"):
        at = next(i for i, l in enumerate(doc.split("\n")) if l.startswith("Public para." if said == words else "**" + k.OWNER))
        doc = k.merge(doc, {"items": {}, "comments": [{"at": at, "quote": doc.split("\n")[at], "text": said}]})[0]
    got = omitted(doc)
    ck((doc.count("**%s, " % k.OWNER), [w for _, w in got[1]] if want else got), (2, [want] if want else (["Public para."] + KEPT, [])), "a second note, on a note that holds %r, parts none of its words" % words)
def twice_noted(doc, line, said="new zq"):
    """DOC with a comment SAID on its line LINE, saved."""
    at = doc.split("\n").index(line)
    return k.merge(doc, {"items": {}, "comments": [{"at": at, "quote": line, "text": said}]})[0]


for words in ("zq one\nzq two:\n- zq a\n- zq b", "zq one\nzq two:\n```\nzq\n```", "zq one\nzq two:\n> zq q"):
    doc = twice_noted(k.merge(HEAD_ON + "Public para.\n" + TAIL, {"items": {}, "comments": [{"at": 4, "quote": "Public para.", "text": words}]})[0], "zq two:")
    ck([l for l in omitted(doc)[0] if "zq" in l] if ">" in words else [w for _, w in omitted(doc)[1]], [] if ">" in words else [NOTEEND], "nor one whose first paragraph has two lines: %r" % words)
bullet = twice_noted(HEAD_ON + "- a\n- %s Fix:\n  - zq a\n  - zq b\n- b\n" % OWNER, "- %s Fix:" % OWNER)
ck((bullet.index("new zq") > bullet.index("zq b"), [w for _, w in omitted(bullet)[1]][:1]), (True, [NOTEEND]), "nor a bullet note's own bullets")
row = twice_noted(HEAD_ON + "- item\n\n  %s zq\n- second\n- third\n" % OWNER, "  %s zq" % OWNER)
ck(row.index("new zq") < row.index("- second"), True, "a note on a note stays in its list item")
picked = HEAD_ON + "**D1 — Pick**\n- A — yes\n- B — no\n\n➤ Recommended: A\n\n%s zq old\n➤ Answer: B\n" % OWNER + TAIL
ck(k.parse(twice_noted(picked, OWNER + " zq old"))[1][0]["answer"].strip(), "B", "a note on a note above an answer is no part of the answer")
opened = k.merge(HEAD_ON + "Text.\n\n## Next\n\nMore.\n", {"items": {}, "comments": [{"at": 4, "quote": "Text.", "text": "see:\n```\nzq code"}]})[0]
line = next(l for l in opened.split("\n") if l.endswith("see:"))
for _ in range(3):
    opened = twice_noted(opened, line)
ck(opened.count("new zq"), 1, "a note on one with an unclosed fence is written once")
whole = k.merge(HEAD_ON + "Text.\n\nMore.\n", {"items": {}, "comments": [{"at": 4, "quote": "Text.", "text": "zq one\n```\nzq code\n```"}]})[0]
whole = k.merge(whole, {"items": {}, "comments": [{"at": whole.split("\n").index("More."), "quote": "More.", "text": "see:\n```\nopen"}]})[0]
whole = twice_noted(whole, next(l for l in whole.split("\n") if l.endswith("zq one")))
ck(whole.index("new zq") > whole.index("zq code"), True, "an unclosed fence further down parts no note from its own code block")
coded = k.merge(HEAD_ON + HALF + "\n```\nrun me\n\nmore\n```\n", {"items": {}, "comments": [{"at": 9, "quote": "run me", "text": "zq"}]})[0]
ck((" zq" in coded, [w for _, w in omitted(coded)[1]]), (True, [INTEXT]), "a note a Save puts inside a code block, by half a fence in a comment")
leaves("```\n%s quoted\n```\n" % OWNER, ["```", OWNER + " quoted", "```"], "a note quoted in a code block stays")
broken = k.reader_copy(HEAD_ON + "<!-- unclosed")
with patch.object(k, "render_md", side_effect=AssertionError("refused lines were drawn")):
    ck(k.reader_omit([], broken, []), (set(), broken["errors"]), "an earlier refusal is handed back, nothing drawn")


def owned_doc(rnd, tidy):
    """A doc of decisions, replies, notes, feedback and public blocks: own… is the owner's or a decision's, pub… is public.
    TIDY: blank lines between all of them, and a rule under each decision."""
    count = [0]

    def word(m):
        count[0] += 1
        return m.group(1) + str(count[0])

    def decision(n):
        cut = "\n<!--\n%s\n-->" % rnd.choice(("**D9 — own**", "## own", "---", "Open feedback: own", "```", "➤ Answer: own", "➤ Recommended: A", OWNER + " own"))
        shapes = ("**D%d — own**\n- A — own\n- B — own@\n\n➤ Recommended: A@\n\n➤ Answer: own\n\nown", "**D%d — own**@\n➤ Answer: own",
                  "- **D%d — own**\n  - A — own\n  - B — own@\n\n  ➤ Recommended: A\n\n  ➤ Answer:@\n  own", "- **D%d — own** ➤ Answer: own",
                  "- **D%d — own**\n  - A — own\n\n  ➤ Recommended: A@\n\n  own\n\n  > **Done.** own\n\n  - own", "**D%d — own**\n➤ Recommended: A\n\n➤ Answer: own\n\n> own\n\nown")   # the last is refused
        return rnd.choice(shapes[:-1] if tidy else shapes).replace("@", rnd.choice(("", cut))) % n

    replies = ("> **Reopened.** own", "> **Picked.** own\n> own", "> " + k.OWNER + " (2026-12-24): own", "  > **Done.** own\n\n> own", OWNER + " own\n\n> **Settled.** own")
    notes = (OWNER + " own", OWNER + " own\nown", "- " + OWNER + " own", OWNER + " (on “own”) own\n> own", "  " + OWNER + " own")
    public = ("pub", "pub\npub", "- pub\n  - pub\n- pub", "> pub", "```\n%s pub\n**D1 — pub**\n```" % OWNER, "| pub | b |\n| --- | --- |\n| c | pub |", "## pub",
              "A — pub\nB — pub", "1. pub\n2. pub", "---", "Write `➤ Answer: pub` so")
    stray = ("1. ➤ Answer: own", "A host ➤ Answer: own", "**➤ Recommended:** own", "| D1 | ➤ Answer: own |")
    out = ["pub"]
    for n in range(rnd.randint(2, 6)):
        r = rnd.random()
        out.append("\n\n".join([decision(n + 1)] + rnd.sample(replies, rnd.randint(0, 2)) + ["---"] * tidy) if r < .3 else rnd.choice(notes if r < .5 else stray if r < .52 and not tidy else public))
    if rnd.random() < .4:
        out.append(rnd.choice(("## Open feedback\n\n%s own\n\nown\n\n## own", "## Open feedback\n<!-- c -->\n%s own\n- D9 — own\n\nown")) % OWNER)
    text = "".join(x + ("\n\n" if tidy else rnd.choice(("\n", "\n\n"))) for x in out)
    return HEAD_ON + re.sub(r"\b(own|pub)\b", word, text)


rnd, leaks, losses, passed, refused = random.Random(11), [], [], 0, 0
for number in range(2000):
    tidy = number % 2 == 0
    src = owned_doc(rnd, tidy)
    r = k.reader_copy(src)
    out, errors = k.reader_omit(src.split("\n"), r, k.parse("\n".join(r["lines"]))[1])
    if errors:
        refused += not tidy
        continue
    passed += tidy
    rest = "\n".join(l for i, l in enumerate(r["lines"]) if i not in out)
    leaks += [src] if re.search(r"\bown\d", rest) else []
    losses += [src] if tidy and set(re.findall(r"\bpub\d+", src)) - set(re.findall(r"\bpub\d+", rest)) else []
ck((leaks[:1], losses[:1]), ([], []), "2,000 docs: no word of the owner's or a decision's is left, and no public one lost where blocks stand apart")
ck((passed > 950, 0 < refused < 900), (True, True), "%d of the 1,000 tidy ones pass, %d of the others are refused" % (passed, refused))
# with reader_omit (reader-page S11): a receipt parts no note from what is left out
src = "# T\n\nReader copy: on\n\nPublic.\n\n**D1 — Pick**\n- A — one\n- B — two\n\n➤ Recommended: A\n\n➤ Answer:\n\n## Rest\n\nMore.\n"
got, no = pulled(src, sent(1, {"at": 4, "quote": "Public.", "row": "", "text": "own1\nown2"}, {"at": 90, "quote": "gone", "row": "", "text": "own3"}, items={"D1": "B"}, feedback="own4"))
ck((no, len(notes(got)), omitted(got)), ([], 3, (["Public.", "## Rest", "More."], [])), "a reader's copy leaves out receipted notes, placed or strayed, and the feedback beside them")
lead = "# T\n\nReader copy: on\n\nText.\n\nOpen feedback:\n"
got = pulled(lead, sent(1, {"at": 90, "quote": "gone", "row": "", "text": "own"}))[0]
ck((omitted(got)[0], got.count("eedback")), (["Text."], 1), "a receipt under a lead in the head parts it from no note")
src = "# T\n\nReader copy: on\n\nText.\n\n**Owner, 2026-12-01:** old\n> **Done.** so\n\nLast.\n".replace("Owner", k.OWNER)
got, no = pulled(src, sent(1, {"at": 6, "quote": src.split("\n")[6], "row": "", "text": "own"}))
ck((no, got.index("**Done.**") < got.index("kn1"), omitted(got)), ([], True, (["Text.", "Last."], [])), "a receipted note on an older note goes below that note's reply")
print("sections, head rows, bylines and leads left out (S12):")
BURIED, INTRO, INDENT, ENDS, UNDERFB, REPLIED, STOPPED, ROW, OPENS, TAILED, MOVED = BODIES = (
    "nothing shows where it ends", "this introduces what stands", "starts at the margin, at", "this indented heading ends", "stands under the feedback line",
    "may be a reply to line", "a stop's answer stands apart", "as one more head row", "stands in the text above it", "all below this line would go", "this block changes once")


def body(text):
    """(TEXT's lines that a reader gets, blank ones and the title aside; [(line, a word of the error)])."""
    r, raw = k.reader_copy(text), text.split("\n")
    ck(r and r["errors"], [], "  a clean copy to start from")
    rows, idx, errors = k.reader_body(raw, r, r["items"])
    if [raw[i] for i, l in zip(idx, rows) if l] != [l for l in rows if l] or idx != sorted(set(idx)) or errors and rows:
        errors = ["reader copy: line 0: this block changes once"]   # a line is one of the doc's own, in its order, and none is left with an error
    return ([l for l in rows if l.strip()][1:], [(int(e.split(": ")[1][5:]), next((w for w in BODIES + OMITS + WORDS if w in e), e)) for e in errors])


def gets(src, want, what):
    ck(body(HEAD_ON + src), (want, []), what)


def bars(src, n, why, what, fixed=None, want=None):
    """SRC is refused at its line N alone; FIXED, the repair, gives the reader WANT."""
    ck(body(HEAD_ON + src), ([], [(n + 4, why)]), what)
    if fixed is not None:
        gets(fixed, want, "  repaired")


PLAN = "## Action plan\n\n- **S1 — zq** · status: not started\n"
for name in ("Action plan", "Action plan — zq steps", "3. Action plan", "2.1 Legend", "**Legend**", "4) *Decisions*", "Open decisions", "Owner decisions", "**5. Fundamental decisions**",
             "Not verified", "13. Not yet verified", "What is not verified", "What’s not verified", "`Legend`", "II. Action plan", "IV. Decisions", "4a. Decisions", "3.Action plan", "B) Legend", "Open feedback", "Feedback from the owner", "**Action** plan", "Decisions (D1–D4)"):
    gets("Intro.\n\n## %s\n\nzq\n\n### zq sub\n\n- zq\n\n---\n\nzq\n\n#### Summary zq\n\nzq\n## Next\n\nEnd.\n" % name, ["Intro.", "## Next", "End."], "`## %s` goes, its rule and subsections too" % name)
for name in ("Decision", "The plan of action", "Legends of the sea", "Verified and not verified", "Decision-making", "Feedback"):
    gets("## %s\n\nPublic.\n" % name, ["## " + name, "Public."], "`## %s` stays" % name)
gets("## Part\n\n### Legend\n\nzq\n\n### Use\n\nPublic.\n", ["## Part", "### Use", "Public."], "a subsection ends at its peer")
gets("### Legend\n\nzq\n## Use\n\nPublic.\n# End\n\nLast.\n", ["## Use", "Public.", "# End", "Last."], "or at a higher heading")
gets("## Legend\n\n```\n## zq\n```\n\n- zq\n  ```\n## zq\n  ```\n## Use\n\n```\n## Action plan\nStatus: x\nLegend: x\n```\n", ["## Use", "```", "## Action plan", "Status: x", "Legend: x", "```"], "a fenced heading ends nothing and starts nothing")
gets("- a\n<!--\n```\n-->\n## Action plan\n\nzq\n" + HIDE % "```\nzq\n```" + "\n## Next\n\nEnd.\n", ["- a", "## Next", "End."], "a hidden fence above a heading")
gets("## Requirements\n\n- **R1 · must** — Clean.\n**Not verified.** zq\n\n- **R2 · must** — Fast.\n" + PLAN, ["## Requirements", "- **R1 · must** — Clean.", "- **R2 · must** — Fast."],
     "a requirement ends where the form ends it, and so does a lead under one")
bars("## Requirements\n\n- **R1 · must** — Clean.\n\n  **Not verified.** zq\n", 5, BURIED, "a lead in a requirement's own text")
bars("# Action plan\n\nzq\n", 1, INDENT, "a second level-1 heading of that name", "## Action plan\n\nzq\n\n# End\n\nLast.\n", ["# End", "Last."])
gets("Public.\n\n# Feedback from the owner, week 52\n\nMore.\n", ["Public.", "# Feedback from the owner, week 52", "More."], "one like feedback is a title")
for name in ("Decisions of the board", "Action plan for Q3", "Feedback from the owner"):
    ck(body("# %s\n\nReader copy: on\n\nText.\n" % name), (["Text."], []), "a title is no section: %s" % name)
bars("## Legend\n\nzq\n\n  ## Next\n\nEnd.\n", 5, ENDS, "an indented heading that may end a section", "## Legend\n\nzq\n\n## Next\n\nEnd.\n", ["## Next", "End."])

gets("Written by `x` on zq\nand zq more.\nStatus: zq\nwrapped zq\nApproved to build: zq\n\nIntro.\n\nVerdict: zq\n\n## Summary\n\nWritten by our team.\n", ["Intro.", "## Summary", "Written by our team."], "the byline and each head row, whole; a public `Written by` further on")
gets("**Written by** zq.\nA — one\nB — two\n", ["A — one", "B — two"], "a byline ends above bare options")
for byline in ("_Written by_ zq", "__Written by__ zq", "- **_Written by_** zq", "_Written by zq_"):
    gets("One.\n\n%s\n\n## Use\n" % byline, ["One.", "## Use"], "`%s` is one" % byline)
gets("- Written by zq\n  zq\n- Public.\n", ["- Public."], "a byline that is a list item goes with its line")
bars("Intro.\nWritten by zq.\n", 2, BURIED, "a byline inside a paragraph", "Intro.\n\nWritten by zq.\n", ["Intro."])
gets("A guide\nwritten by our team.\n", ["A guide", "written by our team."], "the words in running text are no byline")
ck(body("# T\n\nStatus: zq\nReader copy: on\nPublic one.\n\nMore.\n"), (["Public one.", "More."], []), "text straight under the head line, below a Status row, is the reader's")
ck(body("# T\n\nIntro.\nReader copy: on\nAfter.\n"), (["Intro.", "After."], []), "so is what stands on either side of it")
ck(body("# T\n\nStatus: zq\nReader copy: on\nApproved to build: zq\n"), ([], [(5, ROW)]), "a labelled row the head line parts from the others")
ck(body("# T\n\nStatus: zq\nReader copy: on\nVerdict: zq\nRevised after zq: zq\n\nText.\n"), (["Text."], []), "a head row there and its labelled ones go")
gets("- One.\nStatus: zq\n" + PLAN, ["- One."], "a head row straight under a bullet")
bars("- One.\nStatus: zq\nand zq\n", 2, BURIED, "one that runs on there", "- One.\n\nStatus: zq\nand zq\n", ["- One."])
bars("- One.\nStatus: zq\n  - deep\n- Two.\n", 3, MOVED, "one that parts a bullet from its children", "- One.\n  - deep\n- Two.\n\nStatus: zq\n", ["- One.", "  - deep", "- Two."])

for lead in ("**Legend.** zq", "Legend: zq", "**Legend** — zq", "_Legend_ zq", "**Not verified.** zq", "*Not yet verified:* zq", "Not verified: zq", "Not verified — zq", "**Unverified:** zq"):
    gets("One.\n\n%s\n\nTwo.\n\n- a\n- %s\n- b\n  - %s\n- c\n" % (lead, lead, lead), ["One.", "Two.", "- a", "- b", "- c"], "`%s`, a paragraph and a list item of its own" % lead)
    bars("One.\n%s\n" % lead, 2, BURIED, "  and refused inside a paragraph")
gets("1. a\n2. **Not verified:** zq\n3. b\n", ["1. a", "3. b"], "one in a numbered list")
gets("**Legend.** zq\n- a\n- b\n\n**Not verified.** zq\n```\nx\n\ny\n```\n", ["- a", "- b", "```", "x", "", "y", "```"][:4] + ["y", "```"], "the block straight under a lead is the reader's")
gets("**Legend.** Terms zq:\n\nPublic.\n\n**Not verified:**\n\nMore.\n", ["Public.", "More."], "so is a paragraph apart from a lead that ends in a colon")
gets("Unverified claims are rare.\n\nLegend has it so.\n\nAction plan: none.\n\nNot verified by us, but said.\n", ["Unverified claims are rare.", "Legend has it so.", "Action plan: none.", "Not verified by us, but said."], "the words in prose are no lead")
gets("> Status: x\n>\n> ## Decisions\n\n| Legend: | x |\n", ["> Status: x", ">", "> ## Decisions", "| Legend: | x |"], "nor in a quote or a table")

for src, n, why, what, fixed, want in (   # the eight the design's probe refused, each with a repair
        ("Intro.\n\n**Not verified:**\n- zq 1\n" + PLAN, 3, INTRO, "a colon lead over a list", "Intro.\n\n## Not verified\n\n- zq 1\n" + PLAN, ["Intro."]),
        ("Intro.\n\n**Not verified:**\n- zq\n  ```text\n  zq\n\n  zq\n  ```\n" + PLAN, 3, INTRO, "a colon lead over a list with a fence", "Intro.\n\n## Not verified\n\n- zq\n  ```text\n  zq\n\n  zq\n  ```\n" + PLAN, ["Intro."]),
        ("- One.\n**Not verified.** zq\n## Decisions\n\n**D1 — zq**\n- A — zq\n", 2, BURIED, "a lead straight under a bullet", "- One.\n\n**Not verified.** zq\n## Decisions\n\n**D1 — zq**\n- A — zq\n", ["- One."]),
        ("- One.\n**Legend.** zq\n## Not verified\n\n- zq\n", 2, BURIED, "a Legend there", "- One.\n- **Legend.** zq\n## Not verified\n\n- zq\n", ["- One."]),
        ("- In\n  - sub\n  ```text\n  code\n  ```\n  " + PLAN, 6, INDENT, "an indented Action plan after a nested fence", "- In\n  - sub\n  ```text\n  code\n  ```\n" + PLAN, ["- In", "  - sub", "  ```text", "  code", "  ```"]),
        ("Intro.\n\n- **Not verified:** zq\n  ```text\n  zq\n\n  zq\n  ```\n" + PLAN, 3, BURIED, "a lead item with a fence of its own", "Intro.\n\n## Not verified\n\n- zq\n  ```text\n  zq\n\n  zq\n  ```\n" + PLAN, ["Intro."]),
        ("- One\n  - Sub A\n  **Not verified.** zq\n  - Sub B\n- Two\n", 3, BURIED, "a lead inside a sub-item", "- One\n  - Sub A\n  - **Not verified.** zq\n  - Sub B\n- Two\n", ["- One", "  - Sub A", "  - Sub B", "- Two"]),
        ("- One\n- **Not verified:**\n  - zq 1\n  - zq 2\n- Two\n", 2, BURIED, "a colon item with children", "- One\n- **Not verified:** zq 1, zq 2\n- Two\n", ["- One", "- Two"])):
    bars(src, n, why, what, fixed, want)
for under in ("  - zq\n  - zq", "  zq, the same item.", "  ```\n  zq\n  ```", "\tzq"):
    for lead in ("**Not verified:** zq.", "Written by zq"):
        bars("- a\n- %s\n\n%s\n\nPublic.\n" % (lead, under), 2, BURIED, "a `%s` item's own `%s` past a blank line" % (lead[:9], under.split("\n")[0]))
gets("- a\n  - **Not verified:** zq.\n\n  Public.\n\n- **Legend.** zq\n\n  %s zq\n\n- b\n" % OWNER, ["- a", "  Public.", "- b"], "a parent's text past one, and a note on one, are none of it")
for above in ("- One", "- One\n  - deep", "- One\n  ```\n  x\n  ```"):
    bars("## Action plan\n\n%s\n ## Results\n\nPublic.\n\n## Use\n\nMore.\n" % above, above.count("\n") + 4, ENDS, "an indented heading straight under a list in a section: %r" % above[-9:])
gets("- Codes\n  ```\n  curl x\n  ```\n  Status: 200 is fine\n  and more\n\nPublic.\n", ["- Codes", "  ```", "  curl x", "  ```", "  Status: 200 is fine", "  and more", "Public."], "a list item's own text is no head row")
gets("- pub a\n  - **D1 — zq**\n    ➤ Answer: A\n    > **Done.** zq\n  - %s zq\n- pub b\n- pub c\n\nEnd.\n" % OWNER, ["- pub a", "- pub b", "- pub c", "End."], "bullets below a nested note, a decision above it")
gets("- pub a\n\n  - Written by zq\n- pub b\n\nEnd.\n", ["- pub a", "- pub b", "End."], "or below a nested byline")
for loose in ("> **Not verified** zq", "⚠ **Not verified** zq", "- [ ] **Not verified** zq", "**5. Not verified** zq", "Not verified live (CLI 2.1.339): zq", "Not verified (S1; S2): zq", "Not verified, v1.2: zq", "Not verified (a (b) c.): zq",
              "What is not verified: zq", "**What’s not verified.** zq", "- Claims not verified (S1): zq",
              "> **Not verified.** zq", "  > Not verified: zq", "> - Legend: zq", "**Legend has it** so.", "**Open feedback loops** hold.", "Not verified live: zq", "- Not verified (S1–S6): zq", "Legend for the numbered items: zq", "Open feedback (anything else): zq", "- ⚠ Unverified: zq",
              "**5. Not verified.** zq", "- [ ] **Not verified:** zq",
              "- [ ] **Not verified (S1).** zq", "- [x] **Unverified claim.** zq", "> **Not verified live.** zq", "⚠ **Not verified live.** zq", "**5. Not verified (S1).** zq", "(a) **Not verified live.** zq", "**What is not verified (S1).** zq",
              "***Not verified (S1).*** zq", "> * **Not verified live.** zq", "> * [ ] **Not verified (S1).** zq", "**5. _Not verified live._** zq", "**⚠ *Not verified live.*** zq", "**`Not verified` live.** zq", "(a) **5. Unverified claim.** zq",
              "Not verified %s: zq" % ("on this host " * 20)):
    bars("One.\n\n%s\n\n## Use\n" % loose, 3, BURIED, "`%s` may be a lead or the author's prose" % loose)
for row in ("Verdict: fails on three counts:", "Written by zq. Reviewed by:"):
    bars(row + "\n\n- zq\n", 1, INTRO, "`%s` over a list" % row, row + " zq\n\n- One.\n", ["- One."])
for under in (" ## Use", "> A quote.", "| A | b |\n| - | - |", "![a](b.svg)"):
    bars("- Written by zq\n%s\n\nPublic.\n" % under, 1, BURIED, "`%s` straight under a byline's bullet" % under, "- Written by zq\n\n%s\n\nPublic.\n" % under.strip(), under.strip().split("\n") + ["Public."])
for prose in ("- [Legend](https://x.y)", "Unverified claims live in [the log](https://x.y/z).", "Legend at 10:30 we met.", "![Legend: colours](fig.svg)", "## Q: Decisions we want", "Unverified; the reader skips it: so.", "Still not verified by us; ask.", "Items: none, legend or not.", "**5.** Unverified users see it.", "> * Unverified users see it.", "`_legend` is a private field.", "\\* Unverified by the vendor."):
    gets("One.\n\n%s\n\nTwo.\n" % prose, ["One.", prose, "Two."], "`%s` is the reader's" % prose)
for lead in ("***Not verified*** zq", "- _**Unverified**_ zq"):
    gets("One.\n\n%s\n\n## Use\n" % lead, ["One.", "## Use"], "`%s` is a lead" % lead)
for row in ("Verdict: three claims not verified:", "Written by zq. Not verified:"):
    bars(row + "\n\n- zq\n", 1, INTRO, "`%s` over a list" % row, row[:-1] + "\n\n- One.\n", ["- One."])
bars("- One.\n- written by zq\n\n  - zq\n", 2, BURIED, "a byline's bullet in lower case with one of its own", "- One.\n- written by zq\n\nPublic.\n", ["- One.", "Public."])
for block in ("Verdict: x\nfails on:\n\n- zq", "- **Not verified:** zq\n  zq\n\n  zq", "- **Not verified:** zq\n  - zq\n\n    zq"):
    bars("**D1 — zq**\n➤ Answer: zq\n%s\n" % block, 4, INTRO, "a wrapped one that an answer takes in: `%s`" % block.split("\n")[1], "**D1 — zq**\n➤ Answer: zq\n%s\n\nPublic.\n" % block.split("\n")[0], ["Public."])
for row, under in (("Verdict: fails on:", "- zq"), ("- **Not verified:** zq", "  zq"), ("- Written by zq", "  - zq")):
    bars("**D1 — zq**\n➤ Answer: zq\n%s\n\n%s\n" % (row, under), 3, INTRO, "`%s` that an answer takes in" % row, "**D1 — zq**\n➤ Answer: zq\n%s\n\nPublic.\n" % row.rstrip(":"), ["Public."])
bars("- One.\nVerdict: fails on:\n\n- zq\n", 2, INTRO, "nor a row straight under a bullet", "- One.\nVerdict: fails.\n\n- Two.\n", ["- One.", "- Two."])
for under in ("- zq", "| S1 | zq |", "```\nzq\n```", "> zq", "1. zq"):
    bars("**Legend:**\n\n%s\n" % under, 1, INTRO, "a lead alone over `%s`, a blank line between" % under.split("\n")[0])
bars("- a\n- **Not verified:**\n- zq\n", 2, INTRO, "a lead item alone, its claims beside it")
for label in ("**Not verified live.**", "**Not verified (S1-S6).**", "**Not verified — 2026-12-20**", "**Unverified claims**", "_**Not verified** yet_.", "**Not verified live** —", "**Not verified (S1)**;"):
    bars("Intro.\n\n%s\n\n- zq\n" % label, 3, INTRO, "`%s`, one label, over a list" % label, "Intro.\n\n%s zq\n\n- One.\n" % label, ["Intro.", "- One."])
bars("- a\n- **Not verified live.**\n- zq\n", 2, INTRO, "one that is a list item")
bars(" **Not verified live.**\n\n- zq\n", 1, INTRO, "one set in by a space")
bars("- a\n  - **Not verified live.**\n  - zq\n", 2, INTRO, "one in a sub-list, its claims beside it")
for label in ("**Not verified live.**", "**Not verified.**"):
    bars("- a\n  - %s\n\n  - zq\n" % label, 2, INTRO, "`%s` in a sub-list, its claims beside it past a blank line" % label)
for label in ("*Not verified on a Mac.*", "**Not verified.**"):
    gets("- a\n  - %s\n- b\n" % label, ["- a", "- b"], "a bullet of the outer list is none of `%s`" % label)
for above, loose in (("- **Not verified:** zq", "⚠ **Unverified claim.** zq"), ("- **Not verified:** zq", "> **Unverified live.** zq"), ("- Written by zq", "(a) **Not verified live.** zq")):
    bars("**D1 — zq**\n➤ Answer: zq\n%s\n  %s\n\n  zq\n" % (above, loose), 4, INTRO, "`%s` in an answer, over `%s`" % (loose, above))
gets("**D1 — zq**\n➤ Answer: zq\n- **Not verified:** zq\n  **zq**\n\n- Public.\n", ["- Public."], "a last line in bold is no label")
bars("**D1 — zq**\n➤ Answer: zq\n⚠ **Unverified claim.** these fail:\n\n- zq\n", 3, INTRO, "a loose line in an answer, no lead above it")
padded, began = "> | 1.%s| 2.%s| zq" % (" " * 300, " " * 300), time.process_time()
ck((k.reader_bold(padded), time.process_time() - began < 0.5), (False, True), "a line padded behind two numbers is read at once")
bars("**Legend.** zq one;\nzq two.\n", 1, BURIED, "a lead of two lines", "**Legend.** zq one; zq two.\n\nPublic.\n", ["Public."])
bars("- a\n  ## Decisions\n", 2, INDENT, "an indented heading straight under a bullet, which the renderer reports as none")
bars("- a\n  ```\n  x\n  ```\n  **Not verified.** zq\n  - b\n", 6, MOVED, "a lead whose gap would take a bullet out of its parent")
for row in ("Status: zq", "Written by zq"):
    bars(row + "\n**Legend:**\n\n- zq\n", 2, INTRO, "a lead that wraps into `%s`" % row, row + "\n**Legend.** zq\n\nPublic.\n", ["Public."])
    bars(row + "\n\n> **Done.** zq\n", 3, REPLIED, "a reply under `%s`" % row, row + "\n\n> **Key:** a quote.\n", ["> **Key:** a quote."])
for block in (OWNER + " zq", "**D1 — zq**\n➤ Answer: zq"):
    bars(block + "\n**Legend:**\n\n- zq\n", block.count("\n") + 2, INTRO, "nor into `%s`" % block[:12], block + "\n\n## Legend\n\n- zq\n\n## Use\n\nPublic.\n", ["## Use", "Public."])
bars("**Not verified.** zq\n> **Done.** zq\n", 2, REPLIED, "a reply under a lead", "**Not verified.** zq\n\n---\n\n> **Done.** x\n", ["---", "> **Done.** x"])

print("what reader_omit leaves to it:")
gets("Open feedback: see the end.\n" + TAIL, KEPT, "an early feedback pointer goes")
gets("## Open feedback\n\nzq at the end.\n\nzq\n" + TAIL, KEPT, "and an early feedback section, its undated text too")
bars("**Open feedback.** zq\n\n%s zq\n\nzq two\n\n**D1 — zq**\n\n➤ Recommended: A\n\n➤ Answer: A\n" % OWNER, 5, UNDERFB, "undated text under a feedback lead", "## Open feedback\n\n%s zq\n\nzq two\n\n**D1 — zq**\n\n➤ Recommended: A\n\n➤ Answer: A\n" % OWNER + TAIL, KEPT)
for mark in ("Open feedback — zq", "**Open feedback** — zq"):
    gets("One.\n\n%s\n%s" % (mark, TAIL), ["One."] + KEPT, "`%s`, which no Save reads as a marker" % mark)
bars(far + "What this misses goes under\nopen feedback.\n\nPublic.\n", 18, OPENS, "a feedback marker that ends a public sentence", far + "What this misses goes under\nthat title.\n\nPublic.\n", many8 + ["What this misses goes under", "that title.", "Public."])
bars("Text about\nD3 — the old way\nand more.\n\nPublic.\n", 2, OPENS, "a decision's shape that ends one", "Text about D3 — the old way\nand more.\n\nPublic.\n", ["Text about D3 — the old way", "and more.", "Public."])
bars("- item\n  D3 — zq\n", 2, OPENS, "in a list item too", "- item\n\nD3 — zq\n", ["- item"])
bars(far + "Open feedback: see the end.\n" + TAIL, 17, TAILED, "a feedback pointer past the head, public sections below", far + TAIL + "\nOpen feedback: zq\n", many8 + KEPT)
gets(far + "Open feedback goes below this line.\n\n%s zq\n\nzq\n" % OWNER, many8, "a marker with the notes under it")
gets(far + "## Open feedback\n\nzq prose.\n\n### zq\n\nzq\n", many8, "a late feedback section, a deeper heading in it")
prose = HEAD_ON.replace("Reader", "Status: proposed — zq\n\nPriority: high\n\nReader") + "One.\n\nTwo.\n\nThree\nand on.\n\n## Open feedback\n\nzq prose.\n"
once = k.merge(prose, {"items": {}, "feedback": "zq one\n\nzq two"})[0]
later = k.merge(once + TAIL, {"items": {}, "priority": "normal"})[0]
ck((once.split("\n").index("## Open feedback"), later.split("\n").index("## Open feedback") < k.KEEL_HEAD, body(once), body(later)),
   (15, True, (["One.", "Two.", "Three", "and on."], []), (["One.", "Two.", "Three", "and on."] + KEPT, [])), "a late section with prose first goes whole once a Save lifts it into the head")
stop = "Text.\n\n> **Stop answer (2026-12-20).** zq\n"
bars(stop, 3, STOPPED, "a stop's answer away from its decision")
gets("Text.\n\n## Action plan\n\nzq\n\n> **Stop answer (2026-12-20).** zq\n", ["Text."], "in the Action plan it goes with that")
SPLIT = NEW % ("", "") + "\n> you wrote\n\nzq\n"
bars(SPLIT, 11, ANSWERED, "what reader_omit refuses stays refused")
gets("Text.\n\n## Decisions\n\n" + SPLIT + "\n## Next\n\nEnd.\n", ["Text.", "## Next", "End."], "in a section that goes whole it matters no more")
bars("## Decisions\n\nzq\n%s zq\n## Next\n\nEnd.\n" % OWNER, 4, INTEXT, "but for text that runs on into the next section")
UNDONE = "## Decisions\n\n" + half[:half.index("## Next")] + "zq\n\n## Next\n\n" + half[half.index("```\n**D2"):]
bars(UNDONE, 14, UNDER, "and a decision the form reads past the section's end")
gets("- a\n- %s zq\n- b\n\n  %s zq\n\n- c\n" % (OWNER, OWNER), ["- a", "- b", "- c"], "a note in a list leaves its items one list")
gets("Same.\n\n%s zq\n\nPublic.\n<!--\nc\n\nc -->\nMore.\n" % OWNER, ["Same.", "Public.", "More."], "a blank line out of a comment stays one")

for only in ("Written by zq.", "**Legend.** zq", "Legend: zq", "- **Not verified:** zq", "Open feedback: zq", PLAN, "## Legend\n\nzq", "## Decisions\n\n" + NEW % ("", ""), OWNER + " zq", "## Summary\n\n**Legend.** zq", "Written by zq.\n\nVerdict: zq\n\n**Not verified.** zq\n\n" + PLAN):
    r = k.reader_copy(HEAD_ON + only + "\n")
    ck((r["errors"], k.reader_project((HEAD_ON + only + "\n").split("\n"), r)),
       ([], ("", {}, ["reader copy: line 3: nothing is left to read outside headings and head rows"])),
       "a doc of this alone has no text for a reader: %r" % only[:28])
r = k.reader_copy("## Legend\n\nReader copy: on\n\n# T\n\nWritten by zq.\n\nText.\n")
ck([l for l in k.reader_body("## Legend\n\nReader copy: on\n\n# T\n\nWritten by zq.\n\nText.\n".split("\n"), r, r["items"])[0] if l], ["# T", "Text."], "a title below a section that goes, and the byline under it")
with patch.object(k, "render_md", side_effect=AssertionError("refused lines were drawn")):
    ck(k.reader_body([], broken, []), ([], [], broken["errors"]), "an earlier refusal is handed back, nothing drawn")
was = dict(k.LINK_SURFACE)
gets("## Requirements\n\n- **R1 · must** — See [x](y.md).\n\n![Alt](fig.svg)\n", ["## Requirements", "- **R1 · must** — See [x](y.md).", "![Alt](fig.svg)"], "links and figures stand as they are, none read")
ck(k.LINK_SURFACE, was, "  the link surface is as it was")


def mixed_doc(rnd, loose):
    """The design's generated mix: public, private, private, public, one or two newlines between (two where LOOSE); in it a word that starts
    with own is private and one that starts with pub is public."""
    first = ("pub1 para", "- pub1 item", "- pub1 item\n  - pub2 deep", "1. pub1 item", "> pub1 quote", "| pub1 | b |\n| --- | --- |\n| c | pub2 |", "- pub1\n  ```\n  pub2\n\n  pub3\n  ```", "A — pub1\nB — pub2")
    second = ("**Not verified.** own1", "- **Not verified:** own1", OWNER + " own1", "**Legend.** own1", "Status: own1", "<!-- own1\n\nown2 -->", HIDE % "own1\n\n## own2", "## Decisions\n\nown1",
              "**Legend:**\n- own1", "Open feedback: own1", "**D1 — own1**\n➤ Answer: own2", "  - **Not verified:** own1", "Written by own1\nown2")
    third = ("## Action plan\n\nown3", "## Not verified\n\n- own3\n  - own4", "### Legend\n\nown3\n\n---\n\nown4", "## 4. **Decisions**\n\n- own3\n  - own4\n\n### own5", "**Not verified.** own3", "- **Legend:** own3", "Verdict: own3\nown4")
    last = ("## Summary\n\nWritten by pub8.\n\npub9", "## Next\npub8\n\n- pub9", "## Use\n\n**pub8**\n\n1. pub9")
    return HEAD_ON + "".join(rnd.choice(part) + ("\n\n" if loose else rnd.choice(("\n", "\n\n"))) for part in (first, second, third)) + rnd.choice(last) + "\n"


rnd, leaks, losses, passed, refused = random.Random(27), [], [], [0, 0], 0
for number in range(2000):
    loose = number % 2
    src = mixed_doc(rnd, loose)
    r = k.reader_copy(src)
    rows, _, errors = k.reader_body(src.split("\n"), r, r["items"])
    if errors:
        refused += 1
        continue
    passed[loose] += 1
    page = k.render_md(rows, reader=True)
    leaks += [src] if re.search(r"\bown\d", page) else []
    losses += [src] if [w for w in re.findall(r"\bpub\d", src) if w not in page] else []
ck((leaks[:1], losses[:1]), ([], []), "2,000 docs of the design's mix: no private word is drawn, and no public one lost")
ck((passed[1] > 850, passed[0] > 600, refused > 100), (True, True, True), "%d of the 1,000 with blank lines between pass, %d of the others, %d are refused" % (passed[1], passed[0], refused))
rnd, leaks, losses, passed = random.Random(12), [], [], 0
for number in range(2000):
    src = owned_doc(rnd, True)
    src = src.replace("\n\n", rnd.choice(("\n\n", "\n\n%s\n\n" % rnd.choice(("**Legend.** own1", "- **Not verified:** own1", "Status: own1", "## Action plan\n\nown1\n\n## pub0")))), 3)
    r = k.reader_copy(src)
    if not r or r["errors"]:
        continue
    rows, _, errors = k.reader_body(src.split("\n"), r, r["items"])
    passed += not errors
    leaks += [src] if not errors and re.search(r"\bown\d", "\n".join(rows)) else []
ck((leaks[:1], passed > 300), ([], True), "%d docs with decisions, replies and notes among them pass, no word of theirs left" % passed)

print("reader ids and ordinary blocks (S13):")


def projected(src, page=True):
    r = k.reader_copy(src)
    return k.reader_project(src.split("\n"), r, page=page)


def parity(src, what):
    r, events = k.reader_copy(src), []
    form = k.page_parts(src, page=True, draw=False, bare=True, reader_result=r, observe=events.append)
    with patch.object(k, "ss_anchor", wraps=k.ss_anchor) as allocate, patch.object(k, "reader_copy") as reread, patch.object(k, "pins") as pins:
        drawn, ctx, errors = k.reader_project(src.split("\n"), r, page=True)
    ck(errors, [], what)
    ck(allocate.call_count, sum(s.startswith("b-") for s in form[4]["ss"]), "  only the raw form allocates, once per content mark")
    ck((reread.call_count, pins.call_count), (0, 0), "  the read head is passed in; no pin lookup")
    ids = re.findall(r'data-ss-id="([^"]+)"', drawn)
    ck((len(ids), set(ids)), (len(ctx.get("ss", {})), set(ctx.get("ss", {}))), "  each emitted target has exactly one private record")
    ck({s: form[4]["ss"][s] for s in ctx.get("ss", {})}, ctx.get("ss", {}), "  every record is the form's exact record")
    ck(bool(re.search(r'data-(?:at|q|row|req)=|reader-hide|<!--|<script|<button|<textarea|class="(?:opts|kr-|kp-)', drawn)), False,
       "  only comment ids and public content reach the body")
    with patch.object(k, "ss_anchor", wraps=k.ss_anchor) as allocate:
        checked, _, errors = k.reader_project(src.split("\n"), r)
    ck((allocate.call_count, errors, checked), (0, [], re.sub(r' data-ss-id="[^"]+"', '', drawn)), "  validation draws the same body without ids")
    return drawn, ctx, form, events


rich = HEAD_ON + (HIDE % "Same.\n\n![hidden](missing.svg)") + ("\nSame.\n\n## Public\n\nParagraph\ncontinued.\n\n"
    "- Outer\n  - Child\n- Sibling\n\n![Flow](missing.svg)\n\n> A callout.\n> Still public.\n\n"
    "## Requirements\n\n- **R1 · must** — Keep words.\n  Why: useful.\n  - ⚠ Check this.\n\n"
    "## Use\n\nA — First\nB — Second\n  - Detail\n    - Deep detail\n\nEnd.\n")
drawn, ctx, form, events = parity(rich, "headings, paragraphs, bullets, figures, quotes, requirements, flags and options")
same = next(s for s, v in ctx["ss"].items() if v["quote"] == "Same.")
ck(same.endswith("-2"), True, "a hidden Same consumes the first occurrence")
ck(("R1" in ctx["ss"], "Detail" in drawn, "Deep detail" in drawn), (True, True, True), "requirement identity and option children survive")
ck(('id="s-public"' in drawn, 'id="s-public-2"' in drawn, len(ctx["toc"])), (True, False, 4), "validation consumes no heading names or contents entries")
ck(len(re.findall(r'<li[^>]*data-ss-id=', drawn)), 7, "children never take an option or requirement's id")
ck([e["mark"]["id"] for e in events if e["kind"] == "item"][:2],
   [s for s, v in form[4]["ss"].items() if v["quote"] in ("- Child", "- Outer")], "children allocate before parents, unchanged")
for block in ("Following paragraph.", "| A | B |\n| - | - |\n| a | b |", "---\n\nAfter rule.", "> Following quote.", "![Following](absent.svg)"):
    for lead in ("A — First\nB — Second", "- A — First\n- B — Second", "## Requirements\n\n- **R1 · must** — First.\n  - ⚠ Check."):
        drawn, _, _, _ = parity(HEAD_ON + lead + "\n\n" + block + "\n", "actual specialized boundary preserves " + block.split("\n")[0])
        ck(block.split("\n")[0].strip("->![]* ")[:6] in html.unescape(re.sub("<[^>]*>", "", drawn)) or "<hr>" in drawn or "<table>" in drawn,
           True, "  the following block is drawn")
split = "# T\n\nIntro.\nReader copy: on\nAfter.\n"
drawn, ctx, _, _ = parity(split, "a paragraph split at the head")
ck((bool(re.search(r'<p>Intro\.</p>', drawn)), len([v for v in ctx["ss"].values() if v["quote"] == "After."])), (True, 1),
   "the upper fragment has no invented id; the lower keeps the form's")
for tail in ("<!-- zq -->", HIDE % "hw original"):
    src = HEAD_ON + "Public.\n" + tail + "\n\nEnd.\n"
    drawn, ctx, _, _ = parity(src, "a terminal comment or hide preserves the actual form quote")
    ck(any(v["quote"] in ("<!-- zq -->", "hw original") for v in ctx["ss"].values()), True, "private placement text is retained off-page")
    sid = next(s for s, v in ctx["ss"].items() if v["quote"] in ("<!-- zq -->", "hw original"))
    thread = dict(id="th-a", text="zq note", replies=[], anchor=sid, resolved=False, bot=False, at="2026-12-29T12:00:00Z")
    answers, taken, skipped = k.sheep_answers([thread], {"ss": ctx["ss"]}, src)
    saved, rep = k.merge(src, answers)
    ck((rep["notes"], len(taken), skipped), (1, 1, []), "a reader thread becomes a note at the raw anchor")
    ck((projected(saved)[2], "zq note" in projected(saved)[0]), ([], False), "the saved note stays off the reader body")
    if "hw original" in tail:
        ck("zq note" in saved[saved.index(OPEN):saved.index(SHUT)], True, "a thread on the visible paragraph stays inside the original hide")
for cells in (("same", "same", "same", "same (2)"), ("", "", "", "row 1")):
    table = "| Name | Value |\n| - | - |\n| %s | one |\n%s\n| %s | three |\n| %s | four |\n" % (
        cells[0], HIDE % ("| %s | hw |" % cells[1]), cells[2], cells[3])
    src = HEAD_ON + table
    drawn, ctx, form, events = parity(src, "hidden middle row, duplicate, empty and literal numbered first cells")
    visible = [e for e in events if e["kind"] == "table_row" and not e["header"] and "hw" not in src.split("\n")[e["first"]]]
    ck(re.findall(r'<tr data-ss-id="([^"]+)"', drawn), [e["mark"]["id"] for e in visible], "rows bind by physical source, never labels or the table-end anchor")
    ck((drawn.count('data-label="Name"'), drawn.count('data-label="Value"')), (3, 3), "visible headers supply every data-label")
for removed in ("<!-- zq -->", HIDE % "hw"):
    src = HEAD_ON + "| A | B |\n| - | - |\n| a | b |\n" + removed + "\n| C | D |\n| - | - |\n| c | d |\n"
    body_html, ctx, errors = projected(src)
    n = src.split("\n").index("| C | D |") + 1
    ck((body_html, ctx, any("line %d:" % n in e and "header becomes a row" in e for e in errors)), ("", {}, True), "a removed range cannot join two tables")
for kept in ("---", "| A | B |\n| --- | --- |"):
    src = HEAD_ON + HIDE % kept + "\n\nPublic.\n"
    at = src.split("\n").index(SHUT) - 1
    saved = k.merge(src, {"items": {}, "comments": [dict(at=at, quote=src.split("\n")[at], text="zq") ]})[0]
    r = k.reader_copy(saved)
    raw_form = k.page_parts(saved, page=True, draw=False, bare=True, reader_result=r)
    ck((at in raw_form[4]["anchors"], raw_form[4]["bare"], bool(raw_form[4]["shut"])), (True, True, True), "bare noted rule or rowless table retains shut metadata")
    ck((projected(saved)[2], "zq" in projected(saved)[0]), ([], False), "its note never reaches the reader")
plain = HEAD_ON.replace("Reader copy: on", "Status: x") + HIDE % "hw" + "\n\nPublic.\n"
saved = k.merge(plain, {"items": {}, "comments": [dict(at=plain.split("\n").index(SHUT), quote=SHUT, text="zq moved") ]})[0]
saved = saved.replace("Status: x", "Reader copy: on")
ck((projected(saved)[2], "zq moved" in projected(saved)[0]), ([], False), "a note saved in None mode outside its later hide is omitted")
for middle in ("**Legend.** zq", "Written by zq", OWNER + " zq"):
    src = HEAD_ON + "1. One\n2. Two\n\n" + middle + "\n\n1. Three\n"
    errors = projected(src)[2]
    ck(bool(errors), not middle.startswith(OWNER), "two lists parted by " + middle + " keep their intended numbering")
src = HEAD_ON + "1. One\n2. **Not verified.** zq\n3. Three, see 3\n"
ck(any("number changes from 3 to 2" in e for e in projected(src)[2]), True, "omitting an ordered item cannot change a cross-reference")
listed = "- " + OWNER + " zq\n"   # a note that is a list item ends with it, not at the next blank line
for lead in (listed, "- Plain\n" + listed, listed + listed):
    ck(any("number changes from 3 to 2" in e for e in projected(HEAD_ON + lead + "1. One\n2. **Not verified.** zq\n3. Three, see 3\n")[2]), True,
       "nor under a note that is a list item")
src = HEAD_ON + listed + "1. One\n1. Two\n\n1. Three\n"
ck((projected(src)[2], projected(src)[0].count("<li")), ([], 3), "a loose list under such a note keeps its numbers, and passes")
for item in ("2. C", "3. C"):
    src = HEAD_ON + "1. A\n" + HIDE % "2. zq" + "\n%s" + item + "\n"
    ck([e.split(": ")[-1] for e in projected(src % "")[2]], ["put a heading between"], "an item inside a list is not told to type a number, which its list would not show")
    ck(projected(src % "## Next\n\n")[2], [], "  and a heading there helps")
under = HEAD_ON + "## Requirements\n\n- **R1 · must** — Keep.\n<!-- c -->\n\n%s> Quote.\n"
ck([e.split(": ")[-1] for e in projected(under % "")[2]], ["put a heading or a line of text between"], "a quote a blank line below a requirement is told what helps")
ck([projected(under % x)[2] for x in ("## Next\n\n", "Text.\n\n")], [[], []], "  and both do")
for src in (HEAD_ON + "1. One\n2. Two\n\n3. Three\n", HEAD_ON + "- Outer\n  - Child\n  ```\n  x\n  ```\n- Next\n"):
    parity(src, "ordered continuation and sibling fences")
with patch.object(k, "ss_anchor", wraps=k.ss_anchor) as allocate:
    refused = projected(HEAD_ON.replace("Reader copy: on", "Reader copy: yes") + "Public.\n")
ck((refused[:2], bool(refused[2]), allocate.call_count), (("", {}), True, 0), "an error-bearing copy draws and allocates nothing")
was = dict(k.LINK_SURFACE)
with patch.object(k, "page_parts", side_effect=RuntimeError("probe")):
    try:
        projected(HEAD_ON + "Public.\n")
    except RuntimeError:
        pass
ck(k.LINK_SURFACE, was, "render context is restored on an exceptional exit")
for src in (HEAD_ON + OWNER + " zq\n\nAuthor's words.\n", HEAD_ON.replace("# T", "# Feedback from the owner, week 52") + "Public.\n",
            HEAD_ON + "## Requirements\n\n- **R1 · must** — Keep.\n  - ⚠ Check.\n  ```\n  code\n  ```\n  Still check.\n",
            HEAD_ON + "## Requirements\n\n- **R1 · must** — Keep.\n  - ⚠ Check.\n\n  Why: Needed.\n"):
    parity(src, "resumed ownership and public text with no raw mark")
src = HEAD_ON + "One.\n<!--\n---\n-->\nTwo.\n"
ck(any("targets on lines" in e for e in projected(src)[2]), True, "two raw paragraph targets cannot collapse into one")
reqs = HEAD_ON + "## Requirements\n\n- **R1 · must** — Keep.\n- **R3 · dropped** — Offer refunds.\n\nSee R1 and R3.\n"
drawn = parity(reqs, "a requirement keeps the label its author wrote")[0]
ck(("R1 · must</strong> — Keep." in drawn, "R3 · dropped</strong> — Offer" in drawn), (True, True), "  its id and priority are drawn, a dropped one too")


def noted(src, line, key=None):
    at = src.split("\n").index(line)
    note = dict(at=at, quote=line, text="zq")
    note = k.SaveNote(note)
    note.key = key
    return k.merge(src, {"items": {}, "comments": [note]})[0]


def ordered_numbers(body_html):
    from html.parser import HTMLParser

    class Numbers(HTMLParser):
        def __init__(self):
            super().__init__()
            self.lists, self.numbers = [], []

        def handle_starttag(self, tag, attrs):
            if tag in ("ol", "ul"):
                self.lists.append(int(dict(attrs).get("start", 1)) if tag == "ol" else None)
            elif tag == "li" and self.lists and self.lists[-1] is not None:
                self.numbers.append(self.lists[-1])
                self.lists[-1] += 1

        def handle_endtag(self, tag):
            if tag in ("ol", "ul"):
                self.lists.pop()

    parser = Numbers()
    parser.feed(body_html)
    return parser.numbers


for closer in (SHUT, "<!--\n/reader-hide\n-->", "<!--\n/reader-hide -->", "<!-- /reader-hide\n-->", "<!--\n\t/reader-hide\n  -->"):
    src = HEAD_ON + "1. One\n   1. a\n" + OPEN + "\nInternal.\n" + closer + "\n   1. b\n1. Two\n"
    numbers = [1, 1, 2, 2]
    ck(ordered_numbers(k.render_md(src.split("\n"), 0, reader=True)), numbers, "the raw list numbers before a note above %r" % closer)
    original, ctx, errors = projected(src)
    ck((errors, ordered_numbers(original)), ([], numbers), "the projection keeps the source numbers before Save")
    sid = next(s for s, v in ctx["ss"].items() if v["quote"] == "Internal.")
    ck(bool(re.search(r'<li\b[^>]*data-ss-id="' + sid + r'"[^>]*>a</li>', original)), True, "visible a carries the private hide anchor")
    for key in (None, "ab" * 32):
        thread = dict(id="th-close", text="zq note", replies=[], anchor=sid, resolved=False, bot=False, at="2026-12-30T12:00:00Z")
        answers, taken, skipped = k.sheep_answers([thread], {"ss": ctx["ss"]}, src)
        ck((len(taken), skipped, [c["at"] for c in answers["comments"]]), (1, [], [src.split("\n").index("Internal.")]),
           "a thread on a maps back to Internal before merge")
        answers["comments"] = [k.SaveNote(c) for c in answers["comments"]]
        for note in answers["comments"]:
            note.key = key
        saved, report = k.merge(src, answers)
        ck((report["notes"], "<!-- kn1 " in saved), (1, bool(key)), "the saved note exercises the requested receipt mode")
        at = saved.split("\n").index("   1. b") + 1
        for page in (False, True):
            drawn, private, errors = projected(saved, page=page)
            ck((drawn, private, any("line %d:" % at in e and "ordered item" in e for e in errors)), ("", {}, True),
               "a note before a complete hide closer is refused by line, validation or numbered rendering")

src = HEAD_ON + "1. a\n   ```sh\n   code\n   ```\n   T\n   > q\n1. n\n"
numbers = [1, 2]
ck(ordered_numbers(k.render_md(src.split("\n"), 0, reader=True)), numbers, "the source continues its list across the fence, T and quote")
original, ctx, errors = projected(src)
ck((errors, ordered_numbers(original)), ([], numbers), "the initial projection keeps both source numbers")
anchors = [next(s for s, v in ctx["ss"].items() if v["at"] == src.split("\n").index(line)) for line in ("   ```", "   T")]
for receipt in (False, True):
    for selected in ((0,), (1,), (0, 1), (1, 0)):
        threads = [dict(id="th-pair-%d" % i, text="zq note %d" % i, replies=[], anchor=anchors[i], resolved=False, bot=False,
                        at="2026-12-30T12:00:00Z") for i in selected]
        answers, taken, skipped = k.sheep_answers(threads, {"ss": ctx["ss"]}, src)
        ck((len(taken), skipped, sorted(c["at"] for c in answers["comments"])),
           (len(selected), [], sorted(src.split("\n").index(line) for i, line in enumerate(("   ```", "   T")) if i in selected)),
           "threads use the actual fence and T projection records")
        answers["comments"] = [k.SaveNote(c) for c in answers["comments"]]
        for i, note in enumerate(answers["comments"]):
            note.key = ("%02x" % (i + 1)) * 32 if receipt else None
        saved, report = k.merge(src, answers)
        ck((report["notes"], saved.count("<!-- kn1 ")), (len(selected), len(selected) if receipt else 0),
           "both notes are saved in one merge with the requested receipt mode")
        at = saved.split("\n").index("1. n") + 1
        for page in (False, True):
            drawn, private, errors = projected(saved, page=page)
            ck((drawn, private, any("line %d:" % at in e and "ordered item" in e for e in errors)), ("", {}, True),
               "notes on %r cannot silently restart the ordered list, numbered=%s" % (selected, page))

same_no = HEAD_ON + "1. One\n1. Two\n1. Three\n"
nested = HEAD_ON + "1. One\n1. Two\n   - Sub\n1. Three\n"
for key in (None, "ab" * 32):
    saved = noted(same_no, "1. Two", key)
    ck(("<!-- kn1 " in saved, projected(saved)[2], projected(saved)[0].count("<ol")), (bool(key), [], 1), "a saved note, receipt or none, leaves one list")
    saved = noted(nested, "1. Two", key)
    n = saved.split("\n").index("1. Three") + 1
    ck(any("line %d:" % n in e and "cuts this ordered item" in e for e in projected(saved)[2]), True, "a note that cuts sub-bullets off cannot renumber the list")
ck(projected(noted(HEAD_ON + "1. One\n2. Two\n   - Sub\n3. Three\n", "2. Two"))[2], [], "a list numbered in the source keeps its numbers over such a note")
for key in (None, "ab" * 32):
    for src, line in (("1. One\n2. Two\n   1. a\n   2. b\n3. Three\n", "2. Two"), ("1. One\n2. Two\n   1. a\n   2. b\n3. Three\n", "   1. a"),
                      ("1. One\n\n   More on one.\n\n1. Two\n", "1. One"), ("1. One\n\n   More on one.\n\n1. Two\n", "   More on one."),
                      ("1. One\n\nBetween.\n\n1. Two\n", "1. One")):
        ck(projected(noted(HEAD_ON + src, line, key))[2], [], "a note on %r that changes no number is let through" % line)
    for src, line in (("- A\n  1. x\n  1. y\n  1. z\n", "  1. y"), ("- A\n  1. x\n  1. y\n     - s\n  1. z\n", "  1. y")):
        ck(any("cuts this ordered item, now 1" in e for e in projected(noted(HEAD_ON + src, line, key))[2]), True, "a note cannot renumber a list under a bullet")
    for src, line, changed, numbers in (
            ("1. One\n   1. a\n" + HIDE % "Internal." + "\n   1. b\n1. Two\n", "Internal.", "   1. b", [1, 1, 2, 2]),
            ("1. One\n   -\tsub\n1. Two\n1. Three\n", "1. One", "1. Two", [1, 2, 3]),
            ("- A\n  1. x\n  " + HIDE.replace("\n", "\n  ") % "Internal." + "\n  1. y\n  1. z\n", "  Internal.", "  1. y", [1, 2, 3]),
            ("1. Run it:\n   ```sh\n   code\n   ```\n   Then check.\n1. Next\n1. Last\n", "   ```", "1. Next", [1, 2, 3]),
            ("A — x\nB — y\n  2. p\n> q\nmore\n  2. last\n", "A — x", "  2. last", [2, 2])):
        ck(ordered_numbers(k.render_md(src.split("\n"), 0, reader=True)), numbers, "the source's displayed numbers before a note on %r" % line)
        saved = noted(HEAD_ON + src, line, key)
        drawn, ctx, errors = projected(saved)
        n = saved.split("\n").index(changed) + 1
        ck((bool(drawn), bool(ctx), any("line %d:" % n in e and "ordered item" in e for e in errors)), (False, False, True),
           "a note near a hide, tab, fence or option cannot silently change %r's number" % changed)
    for block in ("   > q", "   | A | B |\n   | - | - |\n   | a | b |"):
        for gap in ("", "\n"):
            src = "1. a\n   ```sh\n   code\n   ```\n   T\n" + gap + block + "\n1. n\n"
            ck(ordered_numbers(k.render_md(src.split("\n"), 0, reader=True)), [1, 2] if not gap else [1, 1], "a real blank before the quote or table already restarts the list")
            saved = noted(HEAD_ON + src, "   T", key)
            ck(saved, noted(HEAD_ON + src.replace("   T\n\n", "   T\n"), "   T", key), "the saved text cannot tell that source blank from one merge wrote")
            drawn, ctx, errors = projected(saved)
            n = saved.split("\n").index("1. n") + 1
            ck((bool(drawn), bool(ctx), any("line %d:" % n in e and "ordered item" in e for e in errors)), (False, False, True),
               "text after a fence and before a quote or table cannot hide a changed ordered number")
    for src, line, numbers in (
            ("1. Alpha\n2. Beta\n\n> A quote.\n\n1. Gamma\n2. Delta\n", "2. Beta", [1, 2, 1, 2]),
            ("1. Alpha\n2. Beta\n\n| A | B |\n| - | - |\n| a | b |\n\n1. Gamma\n2. Delta\n", "2. Beta", [1, 2, 1, 2]),
            ("1. One\n\n   | A | B |\n   | - | - |\n   | a | b |\n\n1. Two\n", "1. One", [1, 1])):
        src = HEAD_ON + src
        ck(ordered_numbers(k.render_md(src.split("\n"), 0, reader=True)), numbers, "the raw source restarts its numbers across the quote or table")
        original, ctx, errors = projected(src)
        ck((errors, ordered_numbers(original)), ([], numbers), "the source's quote or table already separates its lists")
        drawn, ctx, errors = projected(noted(src, line, key))
        ck((errors, ordered_numbers(drawn)), ([], numbers), "a note before that quote or table preserves every displayed number")
for src, lines, numbers in (   # each source, or one that gives the same saved text, shows another number after these notes
        ("- w1\n  1. w2\n\n  1. w3\n", ("- w1", "  1. w2"), [1, 1]),
        ("1. One\n   - Check\n   1. Get\n\n   1. Verify\n", ("   - Check", "   1. Get"), [1, 1, 1]),
        ("A — w1\n  - w2\nB — w3\n  1. w4\n\n  1. w5\n", ("  - w2",), [1, 1]),
        ("A — w1\n  more\nB — w3\n  1. w4\n\n  1. w5\n", ("  more",), [1, 1])) + tuple(
        ("1. Run it:\n   ```sh\n   code\n   ```\n   Then look:\n   %s\n1. Next\n" % x, ("   Then look:",), [1, 2])
        for x in ("![Flow](x.svg)", "### Sub", "## Sub", "# Sub", "---")):
    src = HEAD_ON + src
    original, ctx, errors = projected(src)
    ck((errors, ordered_numbers(original)), ([], numbers), "the source's numbers before notes on %r" % (lines,))
    for receipt in (False, True):
        notes = [k.SaveNote(at=src.split("\n").index(l), quote=l, text="zq %d" % i) for i, l in enumerate(lines)]
        for i, note in enumerate(notes):
            note.key = ("%02x" % (i + 1)) * 32 if receipt else None
        saved = k.merge(src, {"items": {}, "comments": notes})[0]
        for page in (False, True):
            drawn, private, errors = projected(saved, page=page)
            ck((drawn, private, any("ordered item" in e for e in errors)), ("", {}, True), "notes on %r are refused, numbered=%s" % (lines, page))
rnd, silent, count = random.Random(4), [], {"refused": 0, "drawn": 0}   # small nested lists, one to three notes each on the anchors the page recorded
for _ in range(500):
    pad = " " * rnd.choice((2, 3))
    src = HEAD_ON + "\n".join("" if rnd.random() < .2 else pad * rnd.choice((0, 1, 1, 2)) + rnd.choice(
        ("1. d%d", "1. e%d", "1. f%d", "- s%d", "c%d")) % i for i in range(rnd.randint(3, 6))) + "\n"
    original, ctx, errors = projected(src)
    marks = [s for s, v in ctx.get("ss", {}).items() if v["at"] > 3]
    if errors or not marks:
        continue
    threads = [dict(id="th-%d" % i, text="zq note %d" % i, replies=[], anchor=rnd.choice(marks), resolved=False, bot=False,
                    at="2026-12-30T12:00:00Z") for i in range(rnd.randint(1, 3))]
    saved = k.merge(src, k.sheep_answers(threads, {"ss": ctx["ss"]}, src)[0])[0]
    drawn, _, errors = projected(saved, page=False)
    count["refused" if errors else "drawn"] += 1
    if not errors and ordered_numbers(drawn) != ordered_numbers(original):
        silent.append(src)
ck((silent[:1], min(count.values()) > 20), ([], True), "generated lists with saved notes are refused or keep every number: %s" % count)
for old in ("<!--\n## Old\n-->\n", HIDE % "## Internal" + "\n", "<!--\n## Requirements\n\n- **R9 · must** — Old.\n-->\n"):
    ck(projected(HEAD_ON + "## Requirements\n\n- **R1 · must** — Keep.\n\n" + old + "\n- **R2 · must** — Go.\n  - ⚠ Check.\n")[2], [],
       "a hidden heading above a requirement does not move its flag")
ck(projected(HEAD_ON + "1. One\n2. Two\n## Next\n\n1. First\n")[2], [], "a heading straight under an item restarts the numbers, as the source has them")
moved = HEAD_ON + "## Requirements\n\n- **R1 · must** — Keep.\n%s> Quote one.\n> Quote two.\n"
ck([w for w in ("more than one reader block", "moves into the requirement") if any(w in e for e in projected(moved % "<!-- c -->\n")[2])],
   ["more than one reader block", "moves into the requirement"], "a removed comment cannot pull a quote into the requirement above")
ck(projected(moved % "")[2], [], "a quote the author wrote there stays")
fb = HEAD_ON.replace("# T", "# Feedback from the owner, week 52")
tables = "| A | B |\n| - | - |\n| a | b |\n<!-- c -->\n| C | D |\n| - | - |\n| c | d |\n"
for src, why in ((fb + tables, "header becomes a row"), (HEAD_ON + "Lead.\n\n<!--\n## Open feedback\n-->\n\n" + tables, "header becomes a row"),
                 (HEAD_ON + "A — x\n" + "".join("  %s\n" % l for l in tables.split("\n")[:-1]) + "B — y\n", "header becomes a row"),
                 (fb + "1. One\n2. Two\n\n<!-- c -->\n1. Uno\n", "displayed number changes from 1 to 3"),
                 (fb + "One.\n<!--\n---\n-->\nTwo.\n", "become one reader block")):
    ck(any(why in e for e in projected(src)[2]), True, "where the form draws nothing a removed range is refused all the same: " + why)
passed, bad = 0, []
rnd = random.Random(130)
for _ in range(1200):
    src = HEAD_ON + "Public lead.\n\n" + "\n".join(rnd.choice(part) for part in (
        ("Same.\n", "- Same.\n  - Same.\n", "| A | B |\n| - | - |\n| Same | a |\n"),
        (HIDE % "hw", "<!-- hw -->", "## Legend\n\nzq\n\n## Body\n"),
        ("Same.\n", "- Same.\n", "## End\n\nSame.\n")))
    r = k.reader_copy(src)
    if not r or r["errors"]:
        continue
    drawn, ctx, errors = k.reader_project(src.split("\n"), r, page=True)
    if errors:
        continue
    passed += 1
    form = k.page_parts(src, page=True, draw=False, bare=True, reader_result=r)[4]["ss"]
    if any(v != form[s] for s, v in ctx["ss"].items()) or re.search(r'\bhw\b|\bzq\b|data-(?:at|q|row|req)=', drawn) or "Public lead." not in drawn:
        bad.append(src)
ck((bad[:1], passed > 500), ([], True), "%d generated projections keep raw records and public words, no hidden canaries" % passed)

print("raw inline tokens, plain labels and links:")
toks, errs = k.reader_inline_tokens('See `x](y` and [the [draft] plan](https://example.com/a"b`c[d]x(e)&f=1) ok')
ck((errs, [t[0] for t in toks], toks[3][2]), ([], ["text", "code", "text", "link", "text"], 'https://example.com/a"b`c[d]x(e)&f=1'),
   "tokenizer emits raw text, code and link tokens before encoding or escaping")
ck((k.reader_tokens_html(toks), k.reader_tokens_plain(toks)),
   ('See <code>x](y</code> and <a href="https://example.com/a%22b%60c%5Bd%5Dx%28e)&amp;f=1" rel="noopener">the [draft] plan</a> ok',
    "See x](y and the [draft] plan ok"),
   "same tokens emit encoded/escaped HTML and unescaped plain labels")
ck((k.cell_text("[a](/etc/secret) **b**"), k.inline("A & B [x](https://example.com)")),
   ("a b", 'A &amp; B <a href="https://example.com" rel="noopener">x</a>'),
   "shared cell_text and form inline rules stay unchanged")
for raw_s, want_h, want_p in (
    ("A & B < C > D", "A &amp; B &lt; C &gt; D", "A & B < C > D"),
    ("[a & b](https://example.com/?x=1&y=2)", '<a href="https://example.com/?x=1&amp;y=2" rel="noopener">a &amp; b</a>', "a & b"),
    ("[u](HTTPS://EXAMPLE.COM/v(1)&a=b(2))", '<a href="HTTPS://EXAMPLE.COM/v%281)&amp;a=b%282)" rel="noopener">u</a>', "u"),
    ("[a](https://example.com/f(x),g(y))", '<a href="https://example.com/f%28x),g%28y)" rel="noopener">a</a>', "a"),
    ("[a](https://example.com/a(b(c)))", '<a href="https://example.com/a%28b%28c))" rel="noopener">a</a>', "a"),
    ("(see [plan](https://example.com/a(b)))", '(see <a href="https://example.com/a%28b)" rel="noopener">plan</a>)', "(see plan)"),
    ("[unsafe](https://example.com/a'b<c>d)", '<a href="https://example.com/a&#x27;b%3Cc%3Ed" rel="noopener">unsafe</a>', "unsafe"),
    ('[six](http://[::1]:80/a[b]"c)', '<a href="http://[::1]:80/a%5Bb%5D%22c" rel="noopener">six</a>', "six"),
    ("[the [draft] plan](/etc/secret)", "the [draft] plan", "the [draft] plan"),
    ("[a [b](https://example.com)]", '[a <a href="https://example.com" rel="noopener">b</a>]', "[a b]"),
    ("[nested-bad [x](/etc/passwd)](https://example.com)", '<a href="https://example.com" rel="noopener">nested-bad x</a>', "nested-bad x"),
    ("[outer [inner](https://b.example)](https://a.example)", '<a href="https://a.example" rel="noopener">outer inner</a>', "outer inner"),
    ("[outer [inner](https://b.example)](/etc/secret)", "outer inner", "outer inner"),
    ("![outer [inner](https://b.example)](/etc/secret.png)", "outer inner", "outer inner"),
    ("[outer ![x](/etc/passwd)](https://example.com)", '<a href="https://example.com" rel="noopener">outer x</a>', "outer x"),
    ("[![badge](../secret/b.svg)](https://example.com)", '<a href="https://example.com" rel="noopener">badge</a>', "badge"),
    ("See ![pic](../secret/p.png)", "See pic", "See pic"),
    ("![shot](../secret/shot.png)", "shot", "shot"),
    ("![img](https://example.com/a.png)", "img", "img"),
    ("Wow![link](/etc/passwd)", "Wowlink", "Wowlink"),
    ("Wow![link](https://example.com)", "Wowlink", "Wowlink"),
    ("Wow! [link](https://example.com)", 'Wow! <a href="https://example.com" rel="noopener">link</a>', "Wow! link"),
    ("Wow![not-a-link]", "Wow![not-a-link]", "Wow![not-a-link]"),
    (r"\![link](https://example.com)", r'\!<a href="https://example.com" rel="noopener">link</a>', r"\!link"),
    ("[a](https://example.com/x(y)),[b](https://example.com/z)",
     '<a href="https://example.com/x%28y)" rel="noopener">a</a>,<a href="https://example.com/z" rel="noopener">b</a>', "a,b"),
    ("[a](https://example.com)[b](https://example.org)",
     '<a href="https://example.com" rel="noopener">a</a><a href="https://example.org" rel="noopener">b</a>', "ab"),
    ("[a](/etc/x(y)),[b](https://example.com/z)", 'a,<a href="https://example.com/z" rel="noopener">b</a>', "a,b"),
    ("See [plan](https://example.com/p`q) with `code`.",
     'See <a href="https://example.com/p%60q" rel="noopener">plan</a> with <code>code</code>.', "See plan with code."),
    ("See [secret](/etc/a`b) and `code`.", "See secret and <code>code</code>.", "See secret and code."),
    ("[a](https://example.com/foo`bar) and [b](https://example.com/baz`qux)",
     '<a href="https://example.com/foo%60bar" rel="noopener">a</a> and <a href="https://example.com/baz%60qux" rel="noopener">b</a>', "a and b"),
    ("[tilde](https://example.com/~~draft~~)", '<a href="https://example.com/~~draft~~" rel="noopener">tilde</a>', "tilde"),
    ("[stars](https://example.com/**bold**)", '<a href="https://example.com/**bold**" rel="noopener">stars</a>', "stars"),
    ("[two1](https://example.com/a~~1) and [two2](https://example.com/b~~2)",
     '<a href="https://example.com/a~~1" rel="noopener">two1</a> and <a href="https://example.com/b~~2" rel="noopener">two2</a>', "two1 and two2"),
    ("[secret](/path/a~~b) and ~~strike~~", "secret and <s>strike</s>", "secret and strike"),
    ("See [`a**b`](/etc/passwd) and **bold**", "See <code>a**b</code> and <strong>bold</strong>", "See a**b and bold"),
    ("**See [plan](https://example.com) and ~~old~~**", '<strong>See <a href="https://example.com" rel="noopener">plan</a> and <s>old</s></strong>', "See plan and old"),
    ("[**bold** and ~~old~~](https://example.com)", '<a href="https://example.com" rel="noopener"><strong>bold</strong> and <s>old</s></a>', "bold and old"),
    (r"[foo \` [bar \`](/etc/secret)", r"[foo \` bar \`", r"[foo \` bar \`"),
    (r"[foo \` [ok \` ](https://example.com)", r'[foo \` <a href="https://example.com" rel="noopener">ok \` </a>', r"[foo \` ok \` "),
    (r"\\`code` [x](/etc/secret)", r"\\<code>code</code> x", r"\\code x"),
    (r"\\\`notcode` [x](/etc/secret)", r"\\\`notcode` x", r"\\\`notcode` x"),
    (r"\``code`", r"\`<code>code</code>", r"\`code"),
    (r"`a\` [x](/etc/secret)", r"<code>a\</code> x", r"a\ x"),
    ("``a ` b`` [x](/etc/secret)", "<code>a ` b</code> x", "a ` b x"),
    (r"[see `x](y` and `\[z`](https://example.com)", '<a href="https://example.com" rel="noopener">see <code>x](y</code> and <code>\\[z</code></a>', r"see x](y and \[z"),
    (r"Use \[x\] and \(y\) in [draft \[1\]].", r"Use \[x\] and \(y\) in [draft \[1\]].", r"Use \[x\] and \(y\) in [draft \[1\]]."),
):
    ck((k.reader_inline(raw_s), k.reader_plain(raw_s)), ((want_h, []), (want_p, [])), "inline/plain: %s" % raw_s)
for denied in ("https://", "http://", "https:///etc/passwd", "https://?q=1", "https://#f", "https://:80/a",
               "https://example.com:bad/a", "https://example.com:99999/a",
               "https://user@/a", "https://[bad/x", "javascript:alert(1)", "file:///etc/passwd", "mailto:reader" + "@example.com",
               "data:text/html,hi", "//example.com/x", "/etc/passwd", "../secret/a", "~" + "/secret", "#sec", "sib.md", ""):
    s = "[lbl](%s)" % denied
    ck((k.reader_inline(s), k.reader_plain(s)), (("lbl", []), ("lbl", [])), "denied destination leaves label: %r" % denied)
ck((k.reader_href("https://", resolve=lambda _: "#bad"),
    k.reader_tokens_plain(k.reader_heading_split(k.reader_inline_tokens("Title — ")[0])[0])),
   (None, "Title — "), "malformed http(s) skips resolver and trailing em-dash stays whole")
for h, want in (("Costs (2026 — 2027)", ("Costs (2026 — 2027)", "")), ("Range [low — high] of costs", ("Range [low — high] of costs", "")),
                ("Plan (S1) — tail [x]", ("Plan (S1)", "tail [x]"))):
    ck(tuple(k.reader_tokens_plain(ts) for ts in k.reader_heading_split(k.reader_inline_tokens(h)[0])), want, "heading split keeps brackets whole: %s" % h)
for bad_s, word in (
    ("foo](/etc/secret)", "unmatched"),
    ("a] b](https://example.com)", "unmatched"),
    (r"\[a](/etc/secret)", "unmatched"),
    ("`a`](/etc/secret)", "unmatched"),
    ("[x](/etc/a(b)", "unmatched"),
    ("[u](https://example.com/v(1)&a=b(2)", "unmatched"),
    ("[sec](/etc/v(1)<x(2)", "unmatched"),
    ("[a](/etc/x((y)/secret)", "unmatched"),
    ("[a](https://example.com", "unmatched"),
    ("[a](https://example.com/x(y),[b](/etc/secret))", "another `](`"),
    ("[a](https://example.com/x(y),[b](https://example.com/z))", "another `](`"),
    ("[a](/etc/x(y),[b](https://example.com/z)", "another `](`"),
    ("[a](https://example.com/x](y))", "another `](`"),
    ("[col](/etc/a(b )", "whitespace"),
    ('[col](/etc/a(b "t")', "whitespace"),
    ("[plan](https://example.com )", "whitespace"),
    ('(see [plan](https://example.com/a(b "t"))', "whitespace"),
    ('[docs](https://example.com "title")', "whitespace"),
    ("[more](https://example.com/a (docs))", "whitespace"),
    ("[a](/etc/x(y) /secret)", "whitespace"),
    ("[a]( https://example.com)", "whitespace"),
    (r'[a](/etc/secret\ "hi there")', "backslash"),
    ('[a](/etc/secret\\\t"hi there")', "backslash"),
    (r"[a](/etc/x\)secret)", "backslash"),
    (r"[sec](/etc/v(1)\&a=b(2))", "backslash"),
    (r"[a](https://example.com/a\b)", "backslash"),
    (r"[x \] y](/etc/secret)", "backslash-escaped"),
    (r"[x \[ y](https://example.com)", "backslash-escaped"),
    (r"[x\](/etc/secret)", "backslash-escaped"),
    (r"[x]\(/etc/secret)", "backslash-escaped"),
    (r"[x \(y\)](/etc/secret)", "backslash-escaped"),
    (r"[outer [draft \[1\]] end](https://example.com)", "backslash-escaped"),
    (r"\[x\](/etc/secret)", "backslash-escaped"),
    ("[a](</etc/secret>)", "angle-bracketed"),
    ("[a](<https://example.com>)", "angle-bracketed"),
):
    rh, eh = k.reader_inline(bad_s)
    rp, ep = k.reader_plain(bad_s)
    ck((rh, rp, eh == ep and any(word in e for e in eh)), ("", "", True), "refused (%s): %s" % (word, bad_s))
t0 = time.process_time()
for big in ("[a" * 10000, "a]" * 10000, "[" * 10000 + "a" + "]" * 10000, "`" * 10000,
            " ".join("`" * (i % 7 + 1) for i in range(1500)),
            "[a](https://example.com/" + "(" * 10000, "[a" * 10000 + "](https://example.com)"):
    k.reader_inline_tokens(big)
ck(time.process_time() - t0 < 1.0, True, "long unmatched and nested bracket runs tokenize in linear time without quadratic copies")
deep = "[" * 1200 + "x" + "](https://example.com)" * 1200
deep_denied = "[" * 1200 + "**x**" + "](/etc/secret)" * 1200
deep_doc = HEAD_ON + deep + "\n"
deep_html, _, deep_errs = k.reader_project(deep_doc.split("\n"), k.reader_copy(deep_doc))
ck((k.reader_inline(deep), k.reader_plain(deep), k.reader_inline(deep_denied), k.reader_plain(deep_denied),
    deep_errs, '<a href="https://example.com" rel="noopener">x</a>' in deep_html),
   (('<a href="https://example.com" rel="noopener">x</a>', []), ("x", []), ("<strong>x</strong>", []), ("x", []), [], True),
   "deeply nested links render iteratively across reader_inline, reader_plain and reader_project without RecursionError")

link_doc = (
    "# Title ![logo](../secret/logo.png)\n\n"
    "Reader copy: on\n\n"
    "## Sec ![icon](/etc/passwd) — sub [ref](/etc/shadow)\n\n"
    "## Keep [a — b](/etc/hosts) — `c — d` — tail\n\n"
    "See `multi\n[bad](/etc/a(b)\nline` and [ok](https://example.com/a(b)) and ![pic](../secret/p.png).\n\n"
    "![Flow](../secret/flow.svg)\n\n"
    "> Quoted [web](https://example.com) and [loc](/etc/passwd).\n\n"
    "| ![col](/etc/shadow) | [Name](/etc/passwd) |\n| --- | --- |\n| [![badge](../secret/b.svg)](https://example.com) | `v` |\n\n"
    "A — First [loc](/etc/passwd)\nB — Second [web](https://example.com/b)\n  - Child [loc](/etc/hosts)\n\n"
    "## Requirements\n\n"
    "- **R1 · must** — Keep [web](https://example.com/r) not [loc](/etc/passwd).\n"
    "  Why: see [loc](/etc/shadow).\n"
    "  - ⚠ Check [loc](/etc/hosts).\n"
    "- **R2 · must [see](/etc/secret)** — Strip priority link too.\n\n"
    "## ![](/etc/icon.png) Overview\n\n"
    "## Trim ![](/etc/icon.png)\n\n"
    "## Spaced  — sub\n\n"
    + (HIDE % "Hidden [bad](/etc/a(b)") + "\n"
    "## Action plan\n\n- **S1 — Bad [x](/etc/a(b)** · after: — · status: not started\n"
)
r = k.reader_copy(link_doc)
seen_res = []
with patch.object(k, "local_href", side_effect=AssertionError("local link resolved")), \
        patch.object(k, "pins", side_effect=AssertionError("pins read")):
    v_html, _, v_err = k.reader_project(link_doc.split("\n"), r, page=False)
    p_html, p_ctx, p_err = k.reader_project(link_doc.split("\n"), r, page=True, resolve=lambda t: seen_res.append(t) or ("#s-sec-icon" if t == "#sec" else None))
ck((v_err, p_err), ([], []), "reader_project renders inline links across every block and ignores malformed hidden/omitted links")
ck(([t["text"] for t in p_ctx["toc"]], [t["id"] for t in p_ctx["toc"]]),
   (["Title logo", "Sec icon", "Keep a — b", "Requirements", "Overview", "Trim", "Spaced"],
    ["s-title-logo", "s-sec-icon", "s-keep-a-b", "s-requirements", "s-overview", "s-trim", "s-spaced"]),
   "headings tokenize once before splitting and emit stripped plain labels and safe slugs")
ck(('data-label="col"' in p_html, 'data-label="Name"' in p_html, 'Figure: Flow</p>' in p_html,
    '<code>multi [bad](/etc/a(b) line</code>' in p_html, '<a href="https://example.com" rel="noopener">badge</a>' in p_html,
    'First loc' in p_html, '<a href="https://example.com/b" rel="noopener">web</a>' in p_html,
    'Check loc.' in p_html, 'Why: see loc.' in p_html, '<strong>R2 · must see</strong>' in p_html),
   (True,) * 10, "tables, figures, multi-line code, options, requirements, priorities and flags use the reader tokenizer")
ck([w for w in ("../secret", "/etc/passwd", "/etc/shadow", "/etc/hosts", "/etc/secret", "/etc/icon.png", "flow.svg") if w in p_html or any(w in t["text"] or w in t["id"] for t in p_ctx["toc"])],
   [], "no denied link or figure path leaks into HTML, TOC or slugs")
ck(bool(seen_res), True, "optional resolve hook runs on the final retained draw")
with patch.object(k, "pins", side_effect=AssertionError("pins read")):
    bad_resolve = HEAD_ON + "See [x](#sec) and [bad](/etc/a(b).\n"
    called = []
    d_bad, c_bad, e_bad = k.reader_project(bad_resolve.split("\n"), k.reader_copy(bad_resolve), page=False, resolve=lambda t: called.append(t) or "#s-x")
    ck((d_bad, c_bad, called, any("line 5:" in e for e in e_bad)), ("", {}, [], True), "validation calls no resolver and refuses malformed link by raw line")
for bad_blk, line_no in (
    ("First line\nsecond [bad](/etc/a(b) line.\n", 6),
    ("> Quote [bad](/etc/a(b).\n", 5),
    ("| [bad](/etc/a(b) | B |\n| - | - |\n| x | y |\n", 5),
    ("A — one\n  wrapped [bad](/etc/a(b)\nB — two\n", 6),
    ("## Requirements\n\n- **R1 · [bad](/etc/a(b)** — Ok.\n", 7),
    ("## Requirements\n\n- **R1 · must [bad](/etc/a(b)** — Ok.\n", 7),
    ("## Requirements\n\n- **R1 · must** — Ok.\n  Why: [bad](/etc/a(b).\n", 8),
    ("## Requirements\n\n- **R1 · must** — First\n  wrapped [bad](/etc/a(b).\n", 8),
    ("## Requirements\n\n- **R1 · must** — Ok.\n  Why: first\n  second [bad](/etc/a(b).\n", 9),
    ("## Requirements\n\n- **R1 · must** — Ok.\n  ```text\n  Why: fenced\n  ```\n  Why: [bad](/etc/a(b).\n", 11),
    ("## Requirements\n\n- **R1 · must** — Ok.\n  - ⚠ Flag [bad](/etc/a(b).\n", 8),
    ("## Requirements\n\n- **R1 · must** — Ok.\n  - ⚠ First\n    wrapped [bad](/etc/a(b).\n", 9),
    ("![Flow](<../secret/x.svg>)\n", 5),
    ('![Flow](x.svg "title")\n', 5),
    ("![a `b](<../secret/c`d.svg>)\n", 5),
    ('![a `b](../secret/c`d.svg "title")\n', 5),
    ("![a `b](c`d.svg)\n", 5),
    ("![Flow [draft](doc/flow.svg)\n", 5),
    ("![Flow](doc/flow.svg>)\n", 5),
):
    src = HEAD_ON + bad_blk
    d_b, c_b, e_b = k.reader_project(src.split("\n"), k.reader_copy(src))
    ck((d_b, c_b, any("line %d:" % line_no in e for e in e_b)), ("", {}, True), "refused on raw line %d: %r" % (line_no, bad_blk.splitlines()[0]))
fig_reads = []
for bad_fig in ("![Flow](<doc/flow.svg>)", "![Flow [draft](doc/flow.svg)", "![Flow](doc/flow.svg>)", "![a `b](c`d.svg)"):
    rerrs = []
    fhtml = k.render_md([bad_fig], 0, ctx={"lines": [bad_fig], "anchors": {}, "req_at": {}, "figs": lambda rel: (fig_reads.append(rel) or "<svg/>", None), "reader_errors": rerrs}, reader=True)
    ck((bool(rerrs), fig_reads, "<figure" not in fhtml), (True, [], True), "refused figure never reads figs: %s" % bad_fig)

print("visible heading and sibling resolution (S15):")
from pathlib import Path
import os


def resolved(src, base=None, sheep=None, page=True):
    return k.reader_project(src.split("\n"), k.reader_copy(src), page=page, links={"base": base, "sheep": sheep})


ref_src = HEAD_ON + (
    "[first](#details) [second](#s-details-2) [bare](#details-2) [sub](#details-a) [gh](#details--a) "
    "[actual](#s-details) [gone](#secret) [fake](#ghost) [missing](#absent) [omitted](#action-plan) "
    "[label](#name-badge) [full](#name-badge-sub) [title](#t).\n\n"
    + HIDE % "## Details\n\nHidden.\n\n## Secret\n\nHidden." + "\n\n"
    "- Parent\n  ## Details\n  ## Ghost\n\n## Details — A\n\nPublic.\n\n## Details — B\n\nPublic.\n\n"
    "## [Name](../canary.md) ![badge](/etc/canary.png) — **Sub**\n\nPublic.\n\n"
    "## S Details\n\nPublic.\n\n## Action plan\n\n### Omitted\n\nPrivate.\n"
)
h_ref, c_ref, e_ref = resolved(ref_src)
ck(e_ref, [], "projected headings resolve forward references")
ck(re.findall(r'<a href="([^"]+)"[^>]*>([^<]+)</a>', h_ref),
   [("#s-details", "first"), ("#s-details-2", "second"), ("#s-details-2", "bare"), ("#s-details", "sub"),
    ("#s-details", "gh"), ("#s-details", "actual"), ("#s-name-badge", "label"), ("#s-name-badge", "full"), ("#s-t", "title")],
   "bare, actual and full-heading aliases use visible plain labels; hidden, missing and absorbed headings have no link")
ck([h["id"] for h in c_ref["toc"]], ["s-t", "s-details", "s-details-2", "s-name-badge", "s-s-details"],
   "an indented fake before Details consumes no slug, a hidden repeat no occurrence")
ck(c_ref["ss"], projected(ref_src)[1]["ss"], "link resolution preserves every raw form comment id and private record")
ck(any(w in h_ref or any(w in h["id"] for h in c_ref["toc"]) for w in ("canary", "../", "/etc/")), False,
   "destinations supply neither slugs nor page fields")
q_src = HEAD_ON + "> [ahead](#details)\n\n## Details\n\nPublic.\n"
ck('<a href="#s-details">ahead</a>' in resolved(q_src)[0], True, "blockquotes share the final resolver")

root = Path(os.environ["MEMO_STATE_DIR"]).parent / "s15"
base = root / "repo" / "docs"
base.mkdir(parents=True)
k.git(base.parent, "init", "-q")
other = root / "other"
other.mkdir()
k.git(other, "init", "-q")
sib_text = HEAD_ON + "## Details — Public\n\nBody [self](peer.md#details) [mutual](back.md#details).\n"
(base / "peer.md").write_text(sib_text, encoding="utf-8")
(base / "back.md").write_text(sib_text.replace("on", "private", 1), encoding="utf-8")
page_text = HEAD_ON + "See [read](peer.md#details).\n"
meta = {"repo": "repo", "rel": "docs/current.md", "branch": "claude/topic", "base_dir": str(base), "sha": "a" * 40}
key, main_key = "repo@claude/topic:docs/peer.md", "repo@main:docs/peer.md"
pin_path = k.SHEEP_STATE / "sheep.json"
pin_path.parent.mkdir(parents=True, exist_ok=True)


def pinned(ps, target="peer.md#details", **extra):
    pin_path.write_text(json.dumps(ps), encoding="utf-8")
    h, _, errors = resolved(HEAD_ON + "See [read](%s).\n" % target, base, dict(meta, **extra))
    ck(errors, [], "sibling lookup failures do not invalidate the current page")
    return re.findall(r'<a href="([^"]+)"', h)


with patch.object(k, "pins", wraps=k.pins) as p_reads, patch.object(k, "git", wraps=k.git) as g_reads:
    for name in ("peer.md", "./peer.md", "back.md"):
        h, _, errors = resolved(HEAD_ON + "See [read](%s#details).\n" % name, base)
        ck((errors, re.findall(r'<a href="([^"]+)"', h)), ([], [name.removeprefix("./").replace(".md", ".html") + "#s-details"]),
           "local on/private sibling with self and mutual links: " + name)
    ck((p_reads.call_count, g_reads.call_count), (0, 0), "local siblings read neither Git nor pins")
with patch.object(k, "reader_copy", wraps=k.reader_copy) as copies, patch.object(k, "pins", wraps=k.pins) as pin_reads, patch.object(k, "Mcp") as network:
    resolved(page_text + "\n[again](peer.md#details-public).\n", base, meta)
    ck((copies.call_count, pin_reads.call_count, network.call_count), (2, 1, 0),
       "repeated links inspect one sibling and one pin snapshot, without following self/mutual links or using the network")
with patch.object(Path, "read_text") as reads, patch.object(k, "pins") as pin_reads:
    resolved(HEAD_ON + "`[literal](peer.md)`\n\n```\n[code](peer.md)\n```\n", base, meta)
    ck((reads.call_count, pin_reads.call_count), (0, 0), "code spans and fences cause no sibling lookups")
for target in ("../peer.md", "nested/peer.md", "/peer.md", "file:peer.md", "././peer.md", "peer.txt", "peer.md?q=1",
               "peer.md#dead", "peer.md#secret", "peer.md#", "missing.md", "..%2fpeer.md", "%2e%2e/peer.md",
               "a%00.md", "peer%252emd", "peer.md#details#other"):
    ck(re.findall(r'<a href=', resolved(HEAD_ON + "See [read](%s).\n" % target, base)[0]), [], "denied sibling: " + target)
for text in ("# Plain\n\nBody.", HEAD_ON.replace("on", "yes") + "Body.", HEAD_ON + "Body <!-- inline -->.",
             HEAD_ON + "See [broken](x(y).", HEAD_ON + "## Action plan\n\nOnly private body."):
    (base / "bad.md").write_text(text, encoding="utf-8")
    ck('<a href=' in resolved(HEAD_ON + "See [read](bad.md).\n", base)[0], False, "plain or invalid sibling yields only its label")
with patch.object(Path, "read_text", side_effect=PermissionError("unreadable")) as reads:
    ck('<a href=' in resolved(page_text, base)[0], False, "unreadable sibling yields only its label")
    ck(reads.call_count, 1, "the unreadable sibling was actually tested")
(other / "outside.md").write_text(sib_text, encoding="utf-8")
(base / "escape.md").symlink_to(other / "outside.md")
(base / "cycle.md").symlink_to("cycle.md")
for name in ("escape.md", "cycle.md"):
    with patch.object(Path, "read_text", wraps=Path.read_text) as reads:
        ck('<a href=' in resolved(HEAD_ON + "See [read](%s).\n" % name, base)[0], False, "escaping/looping sibling link yields its label")
        ck(reads.call_count, 0, "containment is checked before reading " + name)
(base / "alias.md").symlink_to("peer.md")
ck('href="alias.html#s-details"' in resolved(HEAD_ON + "See [read](alias.md#details).\n", base)[0], True,
   "a symlink staying in the same directory remains an eligible sibling")
(base / "My Doc.md").write_text(sib_text, encoding="utf-8")
ck('href="My%20Doc.html#s-details"' in resolved(HEAD_ON + "See [read](My%20Doc.md#details).\n", base)[0], True,
   "a sibling with a space in its name links by its encoded name")
gh_src = HEAD_ON + "[a](#reader_copy) [b](#café) [c](#caf%C3%A9) [d](gh.md#reader_copy) [e](gh.md#caf%C3%A9).\n\n## reader_copy\n\nP.\n\n## Café\n\nP.\n"
(base / "gh.md").write_text(gh_src, encoding="utf-8")
ck(re.findall(r'<a href="([^"]+)"', resolved(gh_src, base)[0]),
   ["#s-reader-copy", "#s-caf", "#s-caf", "gh.html#s-reader-copy", "gh.html#s-caf"],
   "GitHub's anchors keep an underscore and an accent, percent-encoded or not")
for title, frag in (("हिन्दी भाषा", "हिन्दी-भाषा"), ("ภาษาที่นี่", "ภาษาที่นี่"), ("Cafe\u0301", "cafe\u0301")):
    ck('<a href="#s-' in resolved(HEAD_ON + "[a](#%s).\n\n## %s\n\nP.\n" % (frag, title))[0], True,
       "GitHub's anchors keep a combining mark: " + ascii(title))
own_src = HEAD_ON + "[a](#foo-2) [b](#memo) [c](#foo).\n\n## Foo\n\nP.\n\n## Foo\n\nP.\n\n## Foo 2\n\nP.\n\n## Привет\n\nP.\n\n## Memo\n\nP.\n"
h_own, c_own, _ = resolved(own_src)
by_text = {h["text"]: h["id"] for h in reversed(c_own["toc"])}
ck(re.findall(r'<a href="#([^"]+)"', h_own), [by_text["Foo 2"], by_text["Memo"], by_text["Foo"]],
   "a heading's own words win over another's repeat number or placeholder")
web = "https://example.com/own?x=1&y=2"
ck(pinned({key: {"url": web}, main_key: {"url": "https://example.com/main"}}), [web.replace("&", "&amp;") + "#s-details"],
   "deployed sibling prefers its branch's own pin and escapes once")
ck(pinned({key: {"url": web}}, "alias.md#details"), [web.replace("&", "&amp;") + "#s-details"], "a symlink's pin is its file's")
ck(pinned({"repo@main:docs/My Doc.md": {"url": web}}, "My%20Doc.md"), [web.replace("&", "&amp;")], "a spaced name's pin")
ck(pinned({main_key: {"url": web}}, "peer.md"), [web.replace("&", "&amp;")], "main pin without a fragment")
ck(pinned({key: {}, main_key: {"url": web}}), [web.replace("&", "&amp;") + "#s-details"], "URL-less branch pin falls back to main")
for ps in ({}, {"repo@claude/topic:docs/current.md": {"url": web}}, {"repo@else:docs/peer.md": {"url": web}}):
    ck(pinned(ps), [], "missing pin never borrows the source page or another branch")
for url in ("javascript:alert(1)", "file:///tmp/a", "https:///no-host", "https://[broken", "https://example.com:bad", "https://example.com/space here"):
    ck(pinned({key: {"url": url}}), [], "invalid final web pin gives the label alone: " + url)
moved = "repo@main:docs/new.md"
ck(pinned({key: {"moved_to": moved, "url": "https://example.com/old"}, moved: {"url": web}}),
   [web.replace("&", "&amp;") + "#s-details"], "moves follow the live pin")
ck(pinned({key: {"moved_to": moved}, moved: {"moved_to": key, "url": web}}), [], "a pin cycle never uses a stale URL")
ck(pinned({key: {"moved_to": key}, main_key: {"url": web}}), [web.replace("&", "&amp;") + "#s-details"], "cyclic branch pin can fall back to main")
ck(pinned({key: {"moved_to": moved}}), [], "a missing moved pin gives the label alone")
foreign = {"url": web, "team": "another", "checkout": k.team_checkout(other), "space": "room"}
ck(pinned({key: foreign}), [], "foreign Team pin is refused")
ck(pinned({key: {"moved_to": moved}, moved: foreign}), [], "foreign Team pin after a move is refused")
ck(pinned({key: {"url": web, "space": "room"}, "other@main:doc.md": foreign}), [], "another checkout's Team room is refused")
ck(pinned({key: dict(foreign, checkout=k.team_checkout(base))}), [web.replace("&", "&amp;") + "#s-details"], "own checkout's Team pin works")
ck(pinned({key: {"url": "https://example.com/own#old"}}), ["https://example.com/own#s-details"], "live fragment replaces a pin's old fragment")
pin_path.write_text(json.dumps({key: {"url": web, "team_strays": True}, main_key: {"url": web}}), encoding="utf-8")
surface_before = dict(k.LINK_SURFACE)
h_bad_pin, c_bad_pin, e_bad_pin = resolved(page_text, base, meta)
ck((e_bad_pin, "See read." in h_bad_pin, '<a href=' in h_bad_pin, k.LINK_SURFACE), ([], True, False, surface_before),
   "malformed pin fields retain the label and render context without using an unchecked main pin")
ck(c_bad_pin["ss"], projected(page_text)[1]["ss"], "malformed pin fields preserve the raw form's comment records")
pin_path.write_text("{broken", encoding="utf-8")
ck('<a href=' in resolved(page_text, base, meta)[0], False, "unreadable pins give the label alone")
with patch.object(k, "pins", side_effect=RecursionError("deep")):
    ck('<a href=' in resolved(page_text, base, meta)[0], False, "pins nested too deep to decode give the label alone")
with patch.object(k, "pins", wraps=k.pins) as pin_reads:
    resolved(HEAD_ON + "See [read](peer.md#dead).\n", base, meta)
    ck(pin_reads.call_count, 0, "dead sibling fragments never read pins")

rc = k.reader_copy(page_text)
with patch.object(Path, "read_text", wraps=Path.read_text) as disk, patch.object(k, "git", wraps=k.git) as git_reads, \
        patch.object(k, "pins", wraps=k.pins) as pins_read, patch.object(k, "reader_resolver", wraps=k.reader_resolver) as resolver, \
        patch.object(k, "Mcp") as network:
    k.reader_project(page_text.split("\n"), rc)
    ck((disk.call_count, git_reads.call_count, pins_read.call_count, resolver.call_count, network.call_count), (0,) * 5,
       "source-only projection does no disk, Git, pin, resolver or network lookup")
with patch.dict(k.LINK_SURFACE, source_only=True), patch.object(Path, "read_text") as disk, patch.object(k, "pins") as pins_read:
    resolved(page_text, base, meta)
    ck((disk.call_count, pins_read.call_count), (0, 0), "an enclosing source-only draw cannot enable sibling lookup")
with patch.object(k, "reader_resolver", wraps=k.reader_resolver) as resolver:
    bad_src = HEAD_ON + "See [bad](peer.md with title)."
    ck(resolved(bad_src, base, meta)[0], "", "invalid current page has no final draw")
    ck(resolver.call_count, 0, "invalid validation never constructs a resolver")
saved_surface = dict(k.LINK_SURFACE)
captured = []


def blob_form(text, source_name, **kwargs):
    captured.append(dict(k.LINK_SURFACE))
    return resolved(text, k.LINK_SURFACE["base"], kwargs["sheep"])


pin_path.write_text(json.dumps({key: {"url": web}}), encoding="utf-8")
with patch.object(k, "_render_form", side_effect=lambda *a, **kw: blob_form(*a, **kw)[:2]):
    h, _ = k.render_form(page_text, "current.md", sheep=meta)
ck((captured[0]["base"], '<a href="https://example.com/own?x=1&amp;y=2#s-details"' in h, k.LINK_SURFACE),
   (None, True, saved_surface), "non-Team blob road carries base, repo, rel and branch without changing form link context")
for absent in ("repo", "rel", "base_dir"):
    short = {key: value for key, value in meta.items() if key != absent}
    ck('<a href=' in resolved(page_text, sheep=short)[0], False, "incomplete blob context yields the label: no " + absent)

# the blob road: the checkout stands on main while the page is drawn from its own branch's tip
bt = root / "blob"
(bt / "docs").mkdir(parents=True)


def bgit(*a):
    return k.git(bt, "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", *a)


def put(name, body):
    (bt / "docs" / name).write_text(HEAD_ON + body, encoding="utf-8")


bgit("init", "-q", "-b", "main")
put("peer.md", "## Old name\n\nP.\n")
bgit("add", "-A")
bgit("commit", "-qm", "main")
bgit("checkout", "-qb", "claude/t")
put("peer.md", "## New name\n\nP.\n")
put("fresh.md", "P.\n")
(bt / "docs" / "new").mkdir()
put("new/peer.md", "## Name\n\nP.\n")
put("new/page.md", "[a](peer.md#name).\n")
put("page.md", "[a](peer.md#new-name) [b](peer.md#old-name) [c](fresh.md) [d](link.md) [e](gone.md).\n")
(bt / "docs" / "link.md").symlink_to("peer.md")
bgit("add", "-A")
bgit("commit", "-qm", "branch")
bgit("checkout", "-q", "main")
blob_key = "blob@claude/t:docs/%s.md"
pin_path.write_text(json.dumps({blob_key % n: {"url": "https://example.com/" + n, "repo_path": str(bt), "space": n}
                                for n in ("page", "peer", "fresh", "new/page")}
                               | {blob_key % "new/peer": {"url": web, "space": "room", "team": "own", "checkout": k.team_checkout(bt)}}),
                    encoding="utf-8")


class Drawn(Exception):
    pass


def deployed_links(draw, *a, **kw):
    """The links of the page DRAW would deploy, from the metadata it really hands the page; None where it drew none."""
    seen = []

    def no_deploy(text, name, got, **_):
        seen.append((text, got))
        raise Drawn()

    with patch.object(k, "sheep_page", side_effect=no_deploy), patch.object(k, "sheep_bin", return_value="/nonexistent"), \
            patch.object(k, "sheep_key", return_value="k"), patch.object(k, "Mcp"):
        try:
            draw(*a, **kw)
        except Drawn:
            pass
    return re.findall(r'<a href="([^"]+)"', resolved(seen[0][0], bt / "docs", seen[0][1])[0]) if seen else None


tip_links = ["https://example.com/peer#s-new-name", "https://example.com/fresh"]
ck(deployed_links(k.sheep_blob, blob_key % "page"), tip_links,
   "a blob page's siblings are read from its own tip, not from what the checkout has out; a symlink or missing file is a label")
ck(deployed_links(k.sheep_blob, blob_key % "new/page"), [web.replace("&", "&amp;") + "#s-name"],
   "a folder only the branch has keeps the link to the checkout's own Team page")
bgit("checkout", "-q", "claude/t")
put("peer.md", "## Old name\n\nP.\n")
ck(deployed_links(k.sheep, bt / "docs" / "page.md", plain=True), tip_links,
   "a checkout's deploy reads siblings as git holds them, not an uncommitted edit")
pin_path.unlink()

rnd = random.Random(27)
targets = ("/etc/secret", "../secret/a", "~" + "/secret", "/etc/x(y)/secret", "/etc/x(y)&a=b(2)/secret",
           "/etc/x(y) /secret", r"/etc/x\)secret", "/etc/x((y)/secret")
labels = ("[x]", "![x]", "[the [draft] plan]", r"[x \] y]")
prefixes = ("", "[a](https://example.com/a(b),", "[a](https://example.com/a(b)),", r"[foo \` [bar \` ](https://example.com) ")
endings = (")", ")", ")", ' "t")', ") view", "))")
leaks, stats = [], {"refused": 0, "passed": 0}
for _ in range(2000):
    t, l, pre, end = rnd.choice(targets), rnd.choice(labels), rnd.choice(prefixes), rnd.choice(endings)
    s = pre + l + "(" + t + end
    h_out, h_err = k.reader_inline(s)
    p_out, p_err = k.reader_plain(s)
    if bool(h_err) != bool(p_err):
        leaks.append(("mismatch", s))
    elif h_err:
        stats["refused"] += 1
        if h_out or p_out:
            leaks.append(("nonempty", s))
    else:
        stats["passed"] += 1
        if any(bad in h_out or bad in p_out for bad in ("/etc/", "../secret", "/secret", "~" + "/secret")):
            leaks.append(("leak", s, h_out, p_out))
ck((leaks[:1], stats["refused"] > 500, stats["passed"] > 200), ([], True, True),
   "2000 generated link cases leak zero path fragments in HTML or plain output: %s" % stats)

import base64, contextlib, io   # noqa: E402, E401

print("the reader's page (S16):")


def page(text, **kw):
    """(page, context, [(line, a word of the error)]) of a doc whose comments and tags read clean."""
    r = k.reader_copy(text)
    ck(r["errors"], [], "  a clean copy to start from")
    shown, ctx, errors = k._render_reader(text, r, **kw)
    return shown, ctx, [(int(e.split(": ")[1][5:]), next((w for w in WORDS if w in e), e)) for e in errors]


def main(shown):
    return shown[shown.index('<div class="rwrap'):]


for src, title, what in (
        ("```\n# zq\n```\n\n# Real\n\nReader copy: on\n\nText.\n\n# Later\n", "Real", "a fenced title above it, and before a second"),
        (HIDE % "# zq" + "\n# Real\n\nReader copy: on\n\nText.\n", "Real", "a hidden one"),
        ("> # Said\n\n- a\n\n  - # Deep\n\n# Real\n\nReader copy: on\n\nText.\n", "Real", "a quoted one and a list's"),
        ("# [](https://x.io/zq)\n\nReader copy: on\n\n# Real\n\nText.\n", "Real", "one whose link has no label"),
        ("# A **plan** & [the `x` <b>](zq/p.md) — soon\n\nReader copy: on\n\nText.\n", "A plan & the x <b> — soon", "marks, a dead link and a subtitle")):
    shown, ctx, errors = page(src)
    ck((errors, ctx["reader_title"], shown.split("</title>")[0]), ([], title, "<title>" + html.escape(title, quote=False)), "the title, past " + what)
for src, n, why in (("# [](https://x.io/p)\n\nReader copy: on\n\nText.\n", 3, "no title"), ("# T\n\nReader copy: on\n\n[](https://x.io/p)\n", 3, "nothing is left to read"),
                    ("# T\n\nReader copy: on\n\n## [](https://x.io/p)\n\n- [![](zq.svg)](zq)\n", 3, "nothing is left to read")):
    ck(page(src), ("", {}, [(n, why)]), "no page where a blank label alone is %s" % ("the title" if "title" in why else "the text"))
for src, n, why in (("> # Q\n\nReader copy: on\n\nText.\n", 3, "no title"), ("# T\n\nReader copy: on\n\n```\n```\n", 3, "nothing is left to read"),
                    ("# T\n\nReader copy: on\n\n…!\n", 3, "nothing is left to read"), ("# T\n\nReader copy: on\n\n## Only\n", 3, "nothing is left to read")):
    r = k.reader_copy(src)
    r["errors"] = []   # past reader_copy's own check, as the projection meets what an omission leaves
    ck(k._render_reader(src, r)[2], ["reader copy: line %d: %s" % (n, next(e for e in k.reader_judge("")[2] if why in e))], "and the page's own judge: %r" % src[:40])
for text in ("`word`", "| A | B |\n| --- | --- |", "![Flow](zq/p.svg)", "___", "```\nword\n```"):
    ck(page(HEAD_ON + text + "\n")[2], [], "%r is text enough" % text[:12])

for src, once in (("- **R1 · must** — Keep.\n  ```\n  code\n  ```\n  Resumed.\n", "Resumed."), ("- **R1 · must** — Keep.\n  Why: so.\n  ```\n  code\n  ```\n  Resumed.\n", "Resumed."),
                  ("- **R1 · must** — Keep.\n  ```\n  code\n  ```\n  Why: late.\n", "Why: late."), ("- **R1 · must** — Keep.\n  - ⚠ Check.\n    ```\n    code\n    ```\n    Resumed.\n", "Resumed."),
                  ("- **R1 · must** — Keep.\n  - ⚠\n    ```\n    code\n    ```\n    Resumed.\n", "Resumed."), ("- **R1 · must** — Keep.\n  ```\n  code\n  ```\n  Why: so.\n  - ⚠ Check.\n\n  Tail.\n", "Tail."),
                  ("- **R1 · must** — Keep.\n  Why: so.\n  ```\n  code\n  ```\n  - ⚠ Check.\n\n  Tail.\n", "Tail.")):
    shown, _, errors = page(HEAD_ON + "## Requirements\n\n" + src)
    words = re.sub(r"<[^>]+>", " ", main(shown))
    ck((errors, words.count(once), words.count("Keep."), words.index(once) > words.index("code")), ([], 1, 1, True), "text after a requirement's fence is drawn once, below it: %r" % src[22:])

SVG = ('<svg xmlns="http://www.w3.org/2000/svg" xmlns:ed="http://zqed.io/ns" xmlns:xlink="http://www.w3.org/1999/xlink" ed:docname="/zqhome/a.svg" data-src="zqdata" '
       'xml:base="file:///zqhome/" xml:lang="en" title="zq" ar' 'ia-label="zq" viewBox="0 0 9 9"><!-- zq --><metadata>zq</metadata>'
       '<title>zq</title><ed:view>zq</ed:view><g ed:label="zq"><desc>zq</desc><text>Se<title>zq</title>en <tspan>and</tspan><title>zq</title> read</text></g><style>/* zq */text{fill:red}[data-look="neo"]{x:y}</style>'
       '<g id="zqlayer" data-look="neo" style="/* zq */fill:url(#ink)" xlink:title="zq"/><g id="ink"/></svg>')
RICH = ("<!--\n# zq title\n-->\n# Public **Title**\n\nWritten by `zq-architect`.\n\nStatus: building — zq\nReader copy: on\n\n**Legend.** zq.\n\n"
        "## Summary — what [it](zqdir/Zq-File.md) holds\n\nSame.\n\n<!-- zq -->\n\n" + HIDE % "Same.\n\n## Zq hidden\n\n```mermaid\nflowchart LR\n  zq --> zq\n```\n" +
        "\nSame.\n\n" + OWNER + " zq note.\n\n## Action plan — zq\n\n- **S1 — zq** · status: not started\n\n## Decisions\n\n" + NEW % ("", "") + "\n## Not verified\n\n- zq.\n\n"
        "## Goals\n\nSee [Summary](#summary), [gone](#zq-gone), [plan](#action-plan), [repo](zqdir/Zq-File.md) and [web](https://x.io/a?b=1&c).\n\n"
        "| Name | The [metric](zqdir/m.md) |\n| --- | --- |\n| Alpha | 10 |\n" + HIDE % "| zq | 20 |" + "\n| Gamma | 30 |\n\n"
        "![Safe figure](zqdir/safe.svg)\n\n![Missing one](zqdir/gone.svg)\n\n> ![Quoted figure](zqdir/safe.svg)\n\n```mermaid\nflowchart LR\n  One --> Two\n```\n\n"
        "- Outer\n  - Inner\n\n## Open feedback\n\n" + OWNER + " zq feedback.\n")


def rich_page(**kw):
    asked = []
    with patch.object(k, "mermaid_svgs", lambda sources, deadline=None: (asked.extend(sources), ({k.mermaid_text(asked[0]): ("<svg>lt</svg>", "<svg>dk</svg>")}, 0))[1]), \
            contextlib.redirect_stderr(io.StringIO()):
        return page(RICH, figs=lambda rel: (SVG, None) if rel == "zqdir/safe.svg" else (None, "not there"), **kw) + (asked,)


shown, ctx, errors, asked = rich_page(sheep={"rel": "zqdocs/zq-doc.md", "repo": "zqorg/zqrepo", "branch": "zqbranch", "sha": "zqsha", "read": "https://x.io/zqread", "edit": "https://x.io/zqedit"}, src="/zqhome/zq-doc.md")
ck(errors, [], "a doc with something of every kind has a page")
pictures = [base64.b64decode(b).decode() for b in re.findall(r'base64,([^"]+)"', shown)]
ck([w for w in re.findall(r"\S*zq\S*", shown + " ".join(pictures), re.I)], [], "and nothing hidden, left out or named by a path in it, its pictures and scripts included")
ck([w for w in ("<!--", "-->", "data-at", "data-q", "data-row", "data-req", "<button", "<textarea", "window.MEMO", "savebar", "card-", "kp-", "kr-", "reader-hide", "keel-reader") if w in shown.replace(k.ui_css("tokens.css"), "")], [],
   "no control, source attribute or comment debris")
ck((shown.startswith("<title>Public Title</title>"), re.findall(r'<li><a href="#([^"]+)">([^<]*)</a>', shown.split("<main")[0])), (True, [("s-summary", "Summary"), ("s-goals", "Goals")]), "its title, and its contents in order")
ck([w for w in ('<h2 id="s-summary"', ' — what it holds</span>', '<a href="#s-summary">Summary</a>, gone, plan, repo and <a href="https://x.io/a?b=1&amp;c" rel="noopener">web</a>', 'data-label="The metric"',
                'alt="Safe figure"', ">Figure: Missing one</p>", ">Figure: Quoted figure</p>", "<li>Inner</li>") if w not in re.sub(r' data-ss-id="[^"]+"', "", shown)], [], "the public words, labels and links all there")
ck((["Seen <tspan>and</tspan> read</text>" in p and "fill:red" in p and ' data-look="neo" style="/**/fill:url(#f-ink)"' in p and 'id="f-ink"' in p and 'xml:lang' in p for p in pictures], ctx["mmd_missed"]), ([True, False, False], 0), "a figure keeps its drawing, what its parts and styles name included, without its editor's words")


def cleaned(inner):
    """INNER in an SVG, as a reader's page carries it."""
    got = k.reader_svg(k.safe_svg('<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink">%s</svg>' % inner, "f-"))
    return got[got.index(">") + 1:-6] if "</svg>" in got else ""


for inner, want, what in (
        ('<path id="my ink" d="M0"/><path fill="url(#my%20ink)"/><use xlink:href="#my%20ink"/>', '<path id="f-my ink" d="M0" /><path fill="url(#f-my%20ink)" /><use xlink:href="#f-my%20ink" />', "an id named in a link's own spelling"),
        ('<g id="a.b"/><g style="fill:url(#a\\.b)"/>', '<g id="f-a.b" /><g style="fill:url(#f-a\\.b)" />', "one named in CSS's spelling"),
        ('<g id="my ink"/><style>rect{fill:url(#my%20ink)}</style>', '<g id="f-my ink" /><style>rect{fill:url(#f-my%20ink)}</style>', "one only a style names"),
        ('<g id="zq"/><g id="zq-mask"/><g mask="url(#zq-mask)"/>', '<g /><g id="f-zq-mask" /><g mask="url(#f-zq-mask)" />', "none whose name only begins one"),
        ('<style>.on/* zq */{x:y}.\\31 a,.sm\\:b,#f-k/* zq */{x:y}</style><g id="k" class="on 1a sm:b zq"/>', '<style>.on/**/{x:y}.\\31 a,.sm\\:b,#f-k/**/{x:y}</style><g id="f-k" class="on 1a sm:b" />', "a name beside a comment or spelled with an escape"),
        ('<style>.a{content:"/*"}.b{c:\'*/\'}/* don\'t zq */</style><g class="b"/>', '<style>.a{content:"/*"}.b{c:\'*/\'}/**/</style><g class="b" />', "a comment's marks inside a string"),
        ('<g name="zq" label="zq" filename="/zq" fill="red/* zq */"><a>zq<rect/></a><tspan>zq</tspan></g><text><a>Seen</a> too</text>', '<g fill="red/**/"><a><rect /></a><tspan /></g><text><a>Seen</a> too</text>', "no plain attribute nothing draws by, nor words of a text's part outside one"),
        ('<g style="a:14/* zq */6;b:c/* zq"/><style>g{x:y}/* zq</style>', '<g style="a:14/**/6;b:c/**/" /><style>g{x:y}/**/</style>', "no comment's words, open or shut, nor two numbers made one"),
        ('<g data-k="w" data-l="zq" title="w" class="on zq"/><style>[ data-k="w"] .on{x:y}[title]{x:y}</style>', '<g data-k="w" title="w" class="on" /><style>[ data-k="w"] .on{x:y}[title]{x:y}</style>', "the attributes and classes a style asks for, no others"),
        ('<flowRoot><flowPara>zq</flowPara></flowRoot><note xmlns="">zq</note><g>zq<rect/>zq</g><text xml:space="preserve"> Seen </text>', '<g><rect /></g><text xml:space="preserve"> Seen </text>', "no text a browser does not draw")):
    ck(cleaned(inner), want, "a figure's source keeps " + what)
with contextlib.redirect_stderr(io.StringIO()):
    twice, _, errors = page(HEAD_ON + "![Twice](zq.svg)\n", figs=lambda rel: ('<svg xmlns="http://www.w3.org/2000/svg" xmlns:s="http://www.w3.org/2000/svg"><rect s:width="1" width="1"/></svg>', None))
ck((errors, ">Figure: Twice</p>" in twice), ([], True), "a figure whose cleaned markup does not parse is a missing one, never a crash")
began = time.time()
k.reader_svg('<svg xmlns="http://www.w3.org/2000/svg">%s</svg>' % "".join('<path id="p%d" d="%s"/>' % (n, "M0 0 " * 40) for n in range(12000)))
ck(time.time() - began < 8, True, "a figure of 12,000 named parts is read in one pass")
ck([t.split("\n")[1].strip() for t in asked], ["One --> Two"], "only the kept diagram is drawn")
ids = re.findall(r'data-ss-id="([^"]+)"', shown)
ck((sorted(ids) == sorted(ctx["ss"]), len(ids) == len(set(ids)) > 9, {s: k.page_parts(RICH, page=True, draw=False, bare=True)[4]["ss"].get(s) == v for s, v in ctx["ss"].items()} == dict.fromkeys(ids, True)), (True, True, True),
   "a deployed page's comment ids are the form's, each once")
local, lctx, errors, _ = rich_page()
ck((errors, "data-ss-id" in local, re.sub(r' data-ss-id="[^"]+"', "", main(shown)) == main(local)), ([], False, True), "a local page is the same with none")
with patch.object(k, "mermaid_svgs") as drawing:
    ck(("flowchart LR" in k._render_reader(RICH, k.reader_copy(RICH), draw=False)[0], drawing.call_count), (True, 0), "drawing off shows the diagram's source")
ck('class="rtoc"' in page(HEAD_ON + "## One\n\nText.\n")[0], False, "one section needs no contents")
ck(re.findall(r'<li><a href="#([^"]+)">([^<]*)<', page(HEAD_ON + "### One\n\n- a\n  ```\n  c\n  ```\n  ### Deep\n\n> ### Said\n\n### [](https://x.io)\n\n### `<b>` & c\n\n#### Under\n\nText.\n")[0]),
   [("s-one", "One"), ("s-b-c", "&lt;b&gt; &amp; c")], "the contents hold the page's own headings of one level that have words, none of a list's or a quote's")
with patch.object(k, "mermaid_svgs", side_effect=lambda sources, deadline=None: ({}, deadline)):
    ck(k._render_reader(RICH, k.reader_copy(RICH), deadline=7)[1]["mmd_missed"], 7, "the drawing has the caller's deadline, and what it missed is told")
PAGES = Path(os.environ["MEMO_STATE_DIR"]).parent / "pages"
PAGES.mkdir()
(PAGES / "sib.md").write_text(HEAD_ON + "Text.\n", encoding="utf-8")
near = HEAD_ON + "[sib](sib.md)\n"
ck('<a href="sib.html">sib</a>' in re.sub(r' rel="[^"]*"', "", page(near, src=PAGES / "a.md")[0]), True, "a sibling is looked for beside the doc")
with patch.object(k, "pins", return_value={"o/r@b:d/sib.md": {"url": "https://x.io/s"}}):
    ck('href="https://x.io/s"' in page(near, src=PAGES / "a.md", sheep={"repo": "o/r", "rel": "d/a.md", "branch": "b"})[0], True, "and a deployed page's by the facts it was deployed with")
ck([('classList.add("sheep")' in p, 'has("embed")' in p, k.READER_CSS in p) for p in (shown, local)], [(True, True, True), (False, True, True)], "the page carries its look, the viewer's room and the framed mode")
for name, out in (("render_form", k.render_form(RICH, "a.md", draw=False)[0]), ("build", k.build(RICH, "a.md", draw=False))):
    ck(('class="rdoc"' in out, 'id="card-feedback"' in out), (False, True), "%s still gives the author's form" % name)

CSS = k.READER_CSS
SCREEN, PRINT = CSS.split("@media print{")
with patch.object(k, "ui_asset", side_effect=k.Stop("no ui")), contextlib.redirect_stderr(io.StringIO()):
    bare_page = page(HEAD_ON + "Text.\n")[0]
ck((k.FOUNDATION_FALLBACK in bare_page, "KTHEME" in bare_page, "<p>Text.</p>" in bare_page), (True, False, True), "without ui/ the page stands on the fallback's tokens")
TONES = set(re.findall(r"var\((--[a-z-]+)\)", " ".join(re.search(r"\.%s \{[^}]*\}" % t, k.ui_css("tokens.css")).group(0) for row in k.ROW_TONES.values() for t in row.values())))
used = TONES | set(re.findall(r"var\((--[a-z0-9-]+)\)", CSS.replace("var(--warn)", "")))   # stacked_css's rule for a noted row, which no reader's page has
for name, css in (("tokens.css", k.ui_css("tokens.css")), ("the fallback", k.FOUNDATION_FALLBACK)):
    ck(sorted(used - set(re.findall(r"(--[a-z0-9-]+):", css + CSS))), [], "%s defines every token the page uses" % name)


def weight(selector):   # classes, attributes and pseudo-classes, a :not() by what it holds
    return len(re.findall(r"\.[a-z]|\[|:root", selector))


paper = re.match(r"((?::root)+)\{([^}]*)\}", PRINT)
for name, css in (("tokens.css", k.ui_css("tokens.css")), ("the fallback", k.FOUNDATION_FALLBACK)):
    dark = [(sel.strip(), body) for sel, body in re.findall(r"(:root[^{},]*)\{([^}]*)\}", css) if "--ground" in body]
    ck((len(dark) > 2, [sel for sel, _ in dark if weight(sel) > weight(paper.group(1))]), (True, []), "on paper no theme of %s outweighs the light set, Night's included" % name)
colours = {t for t in used if re.search(r"%s:\s*#" % t, k.ui_css("tokens.css"))}
ck(sorted(colours - set(re.findall(r"(--[a-z0-9-]+):", paper.group(2)))), [], "which names every colour the page uses")
ck([w for w in (".rtoc{display:none}", ".rwrap,.rwrap.solo,.embed .rwrap{display:block;max-width:none;padding:0}", ".rdoc :is(h1,h2,h3,h4,h5,h6){break-after:avoid;break-inside:avoid}",
                "figure,.fig-missing,tr,blockquote,pre{break-inside:avoid}", ".fig img{max-height:85vh;width:auto}", "thead{display:table-header-group}", "pre{white-space:pre-wrap",
                "color-scheme:light") if w not in PRINT], [], "no contents on paper and its full width, no heading parted from its text, no figure or row cut")
DRAWN = r"(:root[^{},]*) \.fig\.mmd \.(lt|dk)\{display:(none|block)\}"
dark, light = re.findall(DRAWN, SCREEN), re.findall(DRAWN, PRINT)
ck(([(w, d) for _, w, d in dark], [(w, d) for _, w, d in light], min(weight(x) for x, _, _ in light) > max(weight(x) for x, _, _ in dark)),
   ([("lt", "none"), ("dk", "block")] * 2, [("lt", "block"), ("dk", "none")], True), "a diagram's dark drawing in the dark themes, its light one on paper")
ck(":root.embed{--top-reserve:0px!important;--right-reserve:0px!important;--left-reserve:0px!important}" in SCREEN, True, "framed, the page keeps no room for the viewer's buttons")
NARROW = SCREEN.index("@media (max-width:40rem)")
ck((k.stacked_css(".tbl.stack") in SCREEN[:NARROW], k.stacked_css(".tbl.wide") in SCREEN[NARROW:]), (True, True), "a table too wide for the page is records, on a narrow screen a wide one too")

sys.exit(1 if fails else 0)
PY
python3 "$T/cases.py" "$B/keel" > "$T/cases.out" 2>&1; rc=$?
cat "$T/cases.out"; check "$rc" 0 "every case above"

echo "keel lint and the page:"
for d in good:'Reader copy: on' refused:'Reader copy: yes' inline:'Reader copy: on\n\nA <!-- note --> b.' plain:'Written on a day. <!-- note'; do
  n=${d%%:*}; printf '# A small plan\n\n%b\n\n## What we do\n\nThe text.\n' "${d#*:}" > "$T/$n.md"
  python3 "$B/keel" lint "$T/$n.md" > "$T/$n.lint" 2>&1; echo $? > "$T/$n.rc"
  python3 "$B/keel" build "$T/$n.md" -o "$T/$n.html" > "$T/$n.build" 2>&1; check "$?" 0 "the $n doc's page is built"
done
printf '## No h1\n\nReader copy: on\n\nThe text.\n' > "$T/notitle.md"
printf '# A small plan\n\nReader copy: on\n\n<!-- reader-hide -->\nThe text.\n<!-- /reader-hide -->\n' > "$T/empty.md"
for n in notitle empty; do
  python3 "$B/keel" lint "$T/$n.md" > "$T/$n.lint" 2>&1; echo $? > "$T/$n.rc"
  python3 "$B/keel" build "$T/$n.md" -o "$T/$n.html" > "$T/$n.build" 2>&1; check "$?" 0 "the $n doc's page is built"
done
check "$(cat "$T/good.rc") $(cat "$T/plain.rc")" "0 0" "lint passes a good head line, and a doc with none, whatever its comments"
check "$(cat "$T/refused.rc")" 1 "lint fails another value"
has "$T/refused.lint" 'reader copy: line 3: `Reader copy: yes` is not read: write `Reader copy: on` or' "names the line and what to write"
check "$(cat "$T/inline.rc")" 1 "lint fails a comment inside a line"
has "$T/inline.lint" 'reader copy: line 5: a comment starts inside a line: put it on lines of its own' "names the line and the fix"
check "$(cat "$T/notitle.rc") $(cat "$T/empty.rc")" "1 1" "lint fails a copy with no title or no text left"
has "$T/notitle.lint" 'reader copy: line 3: no title for the reader' "names the missing title"
has "$T/empty.lint" 'reader copy: line 3: nothing is left to read' "names the empty copy"
mark='<meta name="keel-reader" content="form">'
has "$T/refused.html" "$mark" "the refused copy's page is marked"
has "$T/inline.html" "$mark" "so is a page with a comment inside a line"
has "$T/notitle.html" "$mark" "so is a page with no title"
has "$T/empty.html" "$mark" "so is a page with nothing left to read"
has "$T/refused.html" 'id="card-feedback"' "and is the author's form"
has "$T/refused.build" "the author's form — reader copy: line 3:" "keel build says so"
has "$T/notitle.build" "the author's form — reader copy: line 3: no title" "keel build says so for no title"
has "$T/empty.build" "the author's form — reader copy: line 3: nothing is left to read" "keel build says so for an empty copy"
for n in good plain; do
  check "$(grep -c 'keel-reader' "$T/$n.html")" 0 "no mark on the $n doc's page"
  check "$(grep -c "author's form" "$T/$n.build")" 0 "nor a word from keel build"
done

if [ "$fails" = 0 ]; then echo "reader: all passed"; else echo "reader: $fails failed"; exit 1; fi
