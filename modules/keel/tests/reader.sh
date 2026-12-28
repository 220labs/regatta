#!/usr/bin/env bash
# The reader's copy (docs/reader-page-2026-12-22.md): the head line `Reader copy: on|private`, `keel lint`'s refusals,
# the comments, `reader-hide` tags and fences it holds to lines of their own, a fuzz of what is left against render_md, and
# the author's form, marked, where one of these fails. Scratch paths only, no network, no browser.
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
import importlib.machinery as M, importlib.util as U, html, json, random, re, sys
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
save = {"seq": 1, "at": "2026-12-24T10:00:00Z", "from": "x", "data": {"items": {"D1": "neither, use " + SHUT}, "feedback": TAGGED,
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
real, k.answer_at = k.answer_at, lambda top, rel, sha, d: {"D1": k.answers_of(two)[0]["D1"], "D2": ""}[d]
ck((k.answers_of(two)[0]["D2"], k.save_lacks(newer, two), k.save_owed(newer, two, "x", "d.md")), ("B", True, False),
   "nor owed for the tag where git has a newer word on the Save's other answer")
k.answer_at = real
by_hand = text.replace("\u00a0", "")
ck((OPEN in by_hand, k.save_lacks(save, by_hand)), (True, False), "nor is it owed where the tag was typed in the file")
ck((k.save_lacks(save, src), k.save_items(save, src)), (True, ["D1"]), "and one not taken in still is")
again = k.merge(by_hand, {"items": save["data"]["items"]})
ck((again[0] == by_hand, again[1]["changed"], again[1]["unchanged"]), (True, [], ["D1"]), "and its answer sent again changes nothing there")
k.answer_at = lambda top, rel, sha, d: k.answers_of(text)[0].get(d)
late = dict(save, data=dict(save["data"], sha="0" * 40))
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
