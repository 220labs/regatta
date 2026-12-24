#!/usr/bin/env bash
# The reader's copy (docs/reader-page-2026-12-22.md): the head line `Reader copy: on|private`, `keel lint`'s refusals,
# and the author's form, marked, where one stands. Scratch paths only, no network, no browser.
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


def copy(text):
    """(mode, the head line's number, [(line, a word of the error)]), or None."""
    r = k.reader_copy(text)
    words = ("not read", "second", "first 15 lines only")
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

print("the page's own word for it:")
for head, want in (("Reader copy: private", "private"), ("Reader copy: yes", "form"), ("Status: x", None)):
    ck(k.render_form(doc(head), "t.md", draw=False)[1]["reader"], want, "ctx says %s for `%s`" % (want, head))
sys.exit(1 if fails else 0)
PY
python3 "$T/cases.py" "$B/keel" > "$T/cases.out" 2>&1; rc=$?
cat "$T/cases.out"; check "$rc" 0 "every case above"

echo "keel lint and the page:"
for d in good:'Reader copy: on' refused:'Reader copy: yes' plain:'Written on a day.'; do
  n=${d%%:*}; printf '# A small plan\n\n%s\n\n## What we do\n\nThe text.\n' "${d#*:}" > "$T/$n.md"
  python3 "$B/keel" lint "$T/$n.md" > "$T/$n.lint" 2>&1; echo $? > "$T/$n.rc"
  python3 "$B/keel" build "$T/$n.md" -o "$T/$n.html" > "$T/$n.build" 2>&1; check "$?" 0 "the $n doc's page is built"
done
check "$(cat "$T/good.rc") $(cat "$T/plain.rc")" "0 0" "lint passes a good head line, and a doc with none"
check "$(cat "$T/refused.rc")" 1 "lint fails another value"
has "$T/refused.lint" 'reader copy: line 3: `Reader copy: yes` is not read: write `Reader copy: on` or' "names the line and what to write"
mark='<meta name="keel-reader" content="form">'
has "$T/refused.html" "$mark" "the refused copy's page is marked"
has "$T/refused.html" 'id="card-feedback"' "and is the author's form"
has "$T/refused.build" "the author's form — reader copy: line 3:" "keel build says so"
for n in good plain; do
  check "$(grep -c 'keel-reader' "$T/$n.html")" 0 "no mark on the $n doc's page"
  check "$(grep -c "author's form" "$T/$n.build")" 0 "nor a word from keel build"
done

if [ "$fails" = 0 ]; then echo "reader: all passed"; else echo "reader: $fails failed"; exit 1; fi
