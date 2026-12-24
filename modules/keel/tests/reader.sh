#!/usr/bin/env bash
# The reader's copy (docs/reader-page-2026-12-22.md): the head line `Reader copy: on|private`, `keel lint`'s refusals,
# the comments and fences it holds to lines of their own, and the author's form, marked, where one of these fails. Scratch
# paths only, no network, no browser.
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
import importlib.machinery as M, importlib.util as U, sys
spec = U.spec_from_loader("keel_t", M.SourceFileLoader("keel_t", sys.argv[1]))
k = U.module_from_spec(spec)
spec.loader.exec_module(k)
fails = 0


def ck(got, want, what):
    global fails
    fails += got != want
    print("  ok   %s" % what if got == want else "  FAIL %s: expected %r got %r" % (what, want, got))


WORDS = ("opened here never closes", "text stands after", "holds another", "starts inside a line", "half a comment",
         "opens inside the one", "three fence marks", "appears twice")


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
    ck([(i + 1, next(w for w in WORDS if w in e)) for i, e in k.reader_lines(src.split("\n"))[2]], want, what)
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

NEVER, AFTER, HOLDS, INLINE, HALF, INFENCE, MARKS, TWICE = WORDS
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

print("the page's own word for it:")
for head, want in (("Reader copy: private", "private"), ("Reader copy: yes", "form"), ("Status: x", None)):
    ck(k.render_form(doc(head), "t.md", draw=False)[1]["reader"], want, "ctx says %s for `%s`" % (want, head))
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
check "$(cat "$T/good.rc") $(cat "$T/plain.rc")" "0 0" "lint passes a good head line, and a doc with none, whatever its comments"
check "$(cat "$T/refused.rc")" 1 "lint fails another value"
has "$T/refused.lint" 'reader copy: line 3: `Reader copy: yes` is not read: write `Reader copy: on` or' "names the line and what to write"
check "$(cat "$T/inline.rc")" 1 "lint fails a comment inside a line"
has "$T/inline.lint" 'reader copy: line 5: a comment starts inside a line: put it on lines of its own' "names the line and the fix"
mark='<meta name="keel-reader" content="form">'
has "$T/refused.html" "$mark" "the refused copy's page is marked"
has "$T/inline.html" "$mark" "so is a page with a comment inside a line"
has "$T/refused.html" 'id="card-feedback"' "and is the author's form"
has "$T/refused.build" "the author's form — reader copy: line 3:" "keel build says so"
for n in good plain; do
  check "$(grep -c 'keel-reader' "$T/$n.html")" 0 "no mark on the $n doc's page"
  check "$(grep -c "author's form" "$T/$n.build")" 0 "nor a word from keel build"
done

if [ "$fails" = 0 ]; then echo "reader: all passed"; else echo "reader: $fails failed"; exit 1; fi
