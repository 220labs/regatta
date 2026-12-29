#!/usr/bin/env python3
"""The composer's read-back of the start word (idea-entry S19: board_idea.js's WORDS) held to sextant's parser.

board_idea.js ports what lib/startword.py reads, so the page never says it heard a word the capture will not. This runs both on
fixed phrases and on seeded random ones, under two templates, and compares the strength and the kind of time. Also the
template the board's state carries. Needs node and sextant; test_board.sh skips it without. No network, no model.
Usage: idea_word_cases.py [SCRATCH HELM_BIN]
"""
import datetime as dt
import json
import os
from pathlib import Path
import random
import re
import subprocess
import sys
import tempfile


def cases(T, BIN):
    sys.path[:0] = [str(BIN), str(BIN / "../../sextant/lib")]
    import startword  # noqa: E402

    NODE = r"""
    const fs = require('fs'), s = fs.readFileSync(process.argv[1], 'utf8');
    const m = /var WORDS = (\(function \(\) \{[\s\S]*?\n {4}\}\)\(\));/.exec(s);
    if (!m) { console.log('null'); process.exit(0); }
    const W = eval(m[1]);
    console.log(JSON.stringify(JSON.parse(fs.readFileSync(0, 'utf8')).map(function (c) { return W.read(c[0], c[1]); })));
    """
    TEMPLATES = ("cast off {when}", "set the sails: {when}")
    FIXED = [
        "", "   ", "...", "Add an export.", "Add an export. {h} now.", "{h} now", "{h} now. Add an export.", "Add an export {h} now",
        "Add an export, {h} tomorrow at 9", "We should watch the {h} now", "Add an export. {h}, tomorrow, at 7:30 pm.", "Fix it. {h} at 7 a.m.",
        "Fix it. {h} at 7 p.m", "Fix it. {h} at 13 pm", "Fix it. {h} at 25:00", "Fix it. {h} at nine thirty", "Fix it. {h} at 9 o'clock",
        "Fix it. {h} reset", "Fix it. {h} after the reset", "Fix it. {h} reset plus 20", "Fix it. {h} reset plus half an hour", "Fix it. {h} in two hours",
        "Fix it. {h} in half an hour", "Fix it. {h} in 5", "Fix it. {h} tonight", "Fix it. {h} tomorrow night", "Fix it. {h} 2027-02-28",
        "Fix it. {h} 2027-02-30", "Fix it. {h} 2028-02-29 at 9", "Fix it. {h} 2028-02-29 09:15", "Fix it. {h} someday soon", "Fix it. {h}. Now.",
        "Fix it. {h} the old way of doing things for good", "Fix it. {h}: right now, please", "Écrire l'aperçu. {h} now", "Fix it.\n{h} now",
        "Fix it \u2014 {h} now", "{h} now, then fix it", "Recast off now", "Fix it. {h} \u00b2 now", "{h} {h} now", "Fix {h} {h} now",
        # any script's digits where the parser reads \\d, and only there; the space Python strips and JavaScript does not
        "Fix it. {h} at \u0667:\u0663\u0660", "Fix it. {h} at \uff17:\uff13\uff10", "Fix it. {h} at \u0662\u0665:\u0660\u0660", "Fix it. {h} at \uff17",
        "Fix it. {h} at \U0001d7d7:\U0001d7db\U0001d7ce", "Fix it. {h} \uff12\uff10\uff12\uff17-01-05", "Fix it. {h} 2027-\uff10\uff11-05",
        "Fix it. {h} someday.\u0085", "Fix it. {h} someday.\u001f", "\u001c{h} now",
    ]
    PARTS = ["{h}", "{h}", "now", "at", "in", "the", "a", "an", "half", "reset", "plus", "and", "tomorrow", "tonight", "morning", "today", "please", "right",
             "7", "9:30", "12", "0", "61", "am", "pm", "a.m.", "p.m.", "nine", "forty-five", "thirty", "hour", "hours", "minutes", "2027-01-31", "2027-13-01",
             "fix", "it", ".", ",", "!", ":", "\n", "\u2014", "caf\u00e9", "o'clock"]
    fails = 0


    def check(got, want, name):
        nonlocal fails
        ok = got == want
        fails += not ok
        print(("  ok   " if ok else "  FAIL ") + name + ("" if ok else "\n       got  %r\n       want %r" % (got, want)))


    def kind(text, tpl, now):
        r = startword.parse(text.strip(), (tpl,), now=now)
        if not r["found"]:
            return None
        w = r["when"]
        return [r["strength"], w if w in ("now", "unparsed") else "reset" if w.startswith("reset") else "time"]


    rng = random.Random(18)
    now = dt.datetime(2026, 12, 27, 14, 5)
    cases = []
    for tpl in TEMPLATES:
        head = tpl.replace("{when}", "").strip()
        # half of them the word then up to six of the time's own parts, so most of what is compared is a time that may read
        texts = FIXED + [("Do it. {h} " if i % 4 == 0 else "Do it {h} " if i % 4 == 1 else "") + " ".join(
            rng.choice(PARTS[2:-10] if i % 4 < 2 else PARTS) for _ in range(rng.randint(1, 4 if i % 4 < 2 else 9))) for i in range(8000)]
        cases += [[t.replace("{h}", rng.choice((head, head.capitalize())) if i >= len(FIXED) else head.capitalize()), tpl] for i, t in enumerate(texts)]
    p = subprocess.run(["node", "-e", NODE, str(BIN / "board_idea.js")], input=json.dumps(cases), capture_output=True, text=True, timeout=60)
    got = json.loads(p.stdout or "null")
    if not isinstance(got, list):
        print("  FAIL board_idea.js's WORDS did not run: " + p.stderr[-300:])
        sys.exit(1)
    check(p.returncode, 0, "the JavaScript parser exits successfully")
    check(len(got), len(cases), "every parity case returned a reading")
    mine = [None if g is None else [g["strength"], g["when"]] for g in got]
    want = [kind(t, tpl, now) for t, tpl in cases]
    off = [(c, m, w) for c, m, w in zip(cases, mine, want) if m != w]
    check((len(off), off[:3]), (0, []), "the page hears the start word as sextant's parser does (%d texts, %d with a word)" % (len(cases), sum(w is not None for w in want)))
    check(sorted({w[0] + "/" + w[1] for w in want if w}), ["clause/now", "clause/reset", "clause/time", "clause/unparsed", "trailing/now", "trailing/reset", "trailing/time"],
          "  and the texts reach every strength and kind of time")

    cfg = T / "config"
    cfg.mkdir()
    os.environ["REGATTA_CONFIG"] = str(cfg)
    key = cfg / "sextant/start-word"
    key.parent.mkdir(parents=True, exist_ok=True)
    READ = "import sys; sys.path.insert(0, sys.argv[1]); import idea_capture as i; print(i.start_template())"


    def template():
        r = subprocess.run([sys.executable, "-c", READ, str(BIN)], capture_output=True, text=True, timeout=60, env=dict(os.environ, REGATTA_CONFIG=str(cfg)))
        return r.stdout.strip() or r.stderr[-300:]


    check(template(), "cast off {when}", "the board's word is the public default with no key")
    key.write_text("hoist\naway\n{when}\n", encoding="utf-8")
    check(template(), "hoist away {when}", "  a configured one, written a word a line, is what the button reads")
    key.write_text("hoist away\n", encoding="utf-8")
    check(template(), "None", "  one with no {when} reads as none: no word button")
    import idea_capture  # noqa: E402


    def torn(_name):
        raise ValueError("source code string cannot contain null bytes")   # Python 3.9's word for a damaged parser file


    real, idea_capture._load_sextant = idea_capture._load_sextant, torn
    try:
        got = idea_capture.start_template()
    except ValueError as e:
        got = repr(e)
    idea_capture._load_sextant = real
    check(got, None, "  a parser that will not load costs the button, never the board")
    check(idea_capture.DROP_UNKNOWN[:12], "may be filed", "the page knows a drop of unknown outcome by the receipt's own words")
    source = "".join((BIN / n).read_text(encoding="utf-8") for n in ("board.js", "board_idea.js"))
    check(re.findall(r"(?i)cast off", source), [], "  the page's scripts hold no start word of its own")
    return 1 if fails else 0


if __name__ == "__main__":
    root = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("TMPDIR")
    binary = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).resolve().parents[1] / "bin"
    with tempfile.TemporaryDirectory(prefix="idea-word-", dir=root) as scratch:
        raise SystemExit(cases(Path(scratch), binary))
