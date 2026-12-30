#!/usr/bin/env python3
"""pitch's cases, stdlib only: tests/pitch.sh runs this after make_failing.py has written the failing
roots into a temp dir.

    python3 -I pitch_cases.py <failing-dir>

Three groups, as the export's pytest suite had them (152 tests there, the same substance here):
  renders   the passing root holds every rule, every finding names a known rule, there is something
            to check;
  fixtures  the passing root is clean, every rule id has a failing root, and each failing root fires
            exactly its rule plus what its expect.json names;
  controls  the rules module alone, each rule against a slide made in place to fail it (the 90
            parametrised cases, as loops).
Then the CLI: `pitch check` on a root and on one document, `--json`, `pitch build` writing, refusing
and comparing; the sidecar's shape and the `publish` section (renders S2); `pitch calibrate`, its
arguments and the table it writes, with Chrome replaced by a canned measurement: no case starts a
browser; and the document (renders S3): the deck fence, `pitch memo`'s converter, the captain
review's shape, `pitch renders`, the skills' verbs; and the commodore (renders S6): its grammar, its
links, the three widened rules, its builds and its sidecar key; and the plan (renders-plan S1): the
cutover, the plan's rules, the plan table's page, the template's answer form. Passing roots: passing/
(the export's document, its hand-written page and its `slides.json` deck), review/ (a captain review in
the older template, its generated page, its sidecar and both decks from one fence), and plan/, pilot/
and spike/ (plan-first reviews: one with an admiral deck, one that costs hours and no money, one capped
step that finds something out), and rich/ (a sent deck with every kind of visual available). One line per case, `ok` or `FAIL`; exit 1 on any failure.
"""
import ast
import base64
import contextlib
import functools
import html
import importlib.machinery
import importlib.util
import io
import json
import math
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest import mock
from unittest.mock import patch

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
BIN = HERE.parent / "bin"
sys.path.insert(0, str(BIN))
import pitchlib as pl  # noqa: E402

PITCH = BIN / "pitch"
FIXTURES = HERE / "fixtures" / "pitch"
PASSING = FIXTURES / "passing"
REVIEW = FIXTURES / "review"
STEM = "evening-hours-2026-01-12"
REVIEW_STEM = "thursday-evenings-2026-02-02"
PLAN = FIXTURES / "plan"
PLAN_STEM = "tool-library-2026-03-02"
PLAN_ROOTS = (PLAN, FIXTURES / "pilot", FIXTURES / "spike")
RICH = FIXTURES / "rich"
RICH_STEM = "acme-gate-2026-12-18"
PASSING_ROOTS = (PASSING, REVIEW, RICH) + PLAN_ROOTS
FAILED, RAN = [], []


def case(name, fn, *args):
    RAN.append(name)
    try:
        fn(*args)
        print(f"  ok   {name}")
    except AssertionError as e:
        FAILED.append(name)
        print(f"  FAIL {name}: {e}")
    except (Exception, SystemExit) as e:    # a crash, or a sys.exit, fails its case, never the run
        FAILED.append(name)
        print(f"  FAIL {name}: {type(e).__name__}: {e}")


def rules(problems):
    return {r for r, _ in problems}


_CHECKED = {}


def checked(root):
    """check_root once per root: each admiral root runs the builder as a subprocess, about half a
    second on a loaded Mac, and three groups read the same roots."""
    if root not in _CHECKED:
        _CHECKED[root] = pl.check_root(root, pl.find_config(root))
    return _CHECKED[root]


def pitch(*args):
    """`pitch` as a person runs it: its own process, its shebang's interpreter flags."""
    return subprocess.run([sys.executable, "-I", str(PITCH), *map(str, args)], capture_output=True, text=True)


_CLI = None


def run(*args):
    """`pitch` in this process, through its own main(): the same parsing and exits, without a
    second interpreter start per case (a quarter of a second each on a loaded Mac)."""
    global _CLI
    if _CLI is None:
        loader = importlib.machinery.SourceFileLoader("pitch_cli", str(PITCH))
        _CLI = importlib.util.module_from_spec(importlib.util.spec_from_loader("pitch_cli", loader))
        loader.exec_module(_CLI)
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = _CLI.main([str(a) for a in args])
        except SystemExit as e:     # argparse's 2, or sys.exit("message"): Python prints it, exits 1
            code = e.code if isinstance(e.code, int) else 1
            if isinstance(e.code, str):
                print(e.code, file=sys.stderr)
    return subprocess.CompletedProcess(args, code, out.getvalue(), err.getvalue())


# ------------------------------------------------------------------------------------------------
# renders: the passing root holds the method, one case per rule
# ------------------------------------------------------------------------------------------------

def group_renders():
    print("renders — the passing roots, one case per rule")
    findings = [f for root in PASSING_ROOTS for f in checked(root)]

    def holds(rule):
        hits = [m for r, m in findings if r == rule]
        assert not hits, f"{rule}: " + "; ".join(hits)
    for rule in pl.RULES:
        case(f"{rule} holds", holds, rule)

    def known():
        unknown = sorted(rules(findings) - set(pl.RULES))
        assert not unknown, f"findings with no entry in RULES: {unknown}"
    case("every finding carries a known rule", known)

    def something():
        # Without this the suite would pass by finding nothing: renaming a deck once made every
        # case skip with exit 0.
        for root in PASSING_ROOTS:
            assert {k for _, _, k in pl.renders(root, pl.find_config(root))}, f"no renders under {root}"
    case("there is something to check", something)


# ------------------------------------------------------------------------------------------------
# fixtures: every rule has a root built to fail it, and fires exactly there
# ------------------------------------------------------------------------------------------------

def uncovered(rule_ids, failing):
    covered = {json.loads((p / "expect.json").read_text())["rule"] for p in failing}
    return sorted(set(rule_ids) - covered)


def group_fixtures(failing_dir):
    print("fixtures — each failing root fires exactly its rule")
    failing = sorted(p for p in failing_dir.iterdir() if p.is_dir())

    def clean():
        found = [f for root in PASSING_ROOTS for f in checked(root)]
        assert not found, "; ".join(f"{r} {m}" for r, m in found)
    case("the passing fixtures are clean", clean)

    def every_rule():
        missing = uncovered(pl.RULES, failing)
        assert not missing, f"rules with no failing fixture: {missing}"
    case("every rule has a failing fixture", every_rule)

    def the_gap_is_seen():
        # The case above is itself checked: a rule id added to RULES with no fixture must fail it.
        assert uncovered(pl.RULES + ("admiral.unfixtured",), failing) == ["admiral.unfixtured"]
        assert uncovered(pl.RULES, failing[1:]) == [json.loads((failing[0] / "expect.json").read_text())["rule"]]
    case("  …and fails on a rule id with no fixture", the_gap_is_seen)

    def fires_exactly(root):
        expect = json.loads((root / "expect.json").read_text())
        got = rules(checked(root))
        # A rule of None: a near miss built to pass, which must fire nothing at all.
        assert got == {expect["rule"], *expect["also"]} - {None}, f"expected {expect}, fired {sorted(got)}"
    for root in failing:
        case(f"failing/{root.name} fires exactly its rule", fires_exactly, root)

    def all_known():
        unknown = set()
        for root in failing:
            unknown |= rules(checked(root)) - set(pl.RULES)
        assert not unknown, f"findings with no entry in RULES: {sorted(unknown)}"
    case("every failing root's findings carry known rules", all_known)


# ------------------------------------------------------------------------------------------------
# controls: the rules module alone, against slides made in place
# ------------------------------------------------------------------------------------------------

H2 = '<h2 style="font-size:104px;line-height:1.05;font-weight:800;width:1560px">{}</h2>'
P = '<p style="font-size:68px;line-height:1.25;font-weight:700;width:1500px{}">{}</p>'

TOPICS = [
    # Topic titles: a noun phrase with no verb, or a wh-label.
    "Where things stand", "The shortfall", "What members get", "Next week", "The schedule", "The budget",
    "What this cannot show", "The first month", "Our history",
    # Shapes that got past earlier versions of the heuristic.
    "The costs", "Changes", "Test results", "Known risks", "Status: where things stand", "Booking status",
    "Test runs", "Rota changes", "Rent costs", "Open bookings", "Shift swaps", "Key needs",
    "Risks and asks", "Status check", "Progress check", "Decisions to make", "To-do list",
    "Must-have features", "Money left", "Venue costs", "Budget changes", "Project needs",
]
MESSAGES = [
    "The coordinator starts in week 1", "Two evenings cost less than three", "Is the rota fair to volunteers?",
    "Members want the doors open later", "Nobody has kept an evening count", "Saturday visits beat Sunday visits",
    "Make the sign-up sheet the first step", "Volunteers will cover the weekends", "Survey results matter",
    "Members need a second key-safe", "Prices dropped by half", "The keys shipped last week",
    "Shipping stopped in week 3", "No visitor has come in the evening yet",
]
UNMODELLED = [
    '<p style="font:700 24px Arial">shorthand</p>',
    '<p style="font-size:68px;transform:scale(0.5)">scaled</p>',
    '<div style="background:linear-gradient(180deg, #000000, #000000)"><p style="font-size:68px">x</p></div>',
    '<p style="font-size:68px;opacity:0.15">faded</p>',
    '<p style="font-size:68px">two<br>lines</p>',
    '<div style="display:grid"><p style="font-size:68px">x</p></div>',
    '<p style="font-size:68px;position:absolute">pinned</p>',
    '<div style="max-width:600px"><p style="font-size:68px">x</p></div>',
    '<div>bare text in a div</div>',
    H2.format("A second title states it"),
    '<table><tr><td>cell</td></tr></table>',
    '<p style="font-size:68px;color:Pink">named</p>',
    '<p style="font-size:68px">big <b style="font-size:20px">small print</b></p>',
    '<p style="font-size:68px">big<p style="font-size:68px">nested</p></p>',
    '<div><b>text in a b straight inside a div</b></div>',
    '<p style="font-size:12px" style="font-size:68px">duplicate style</p>',
    '<p style="font-size:12px !important;font-size:68px">important</p>',
    '<div style="display:flex;flex-direction:column;gap:-300px"><p style="font-size:68px">x</p></div>',
    '<p style="font-size:68px;width:4000px">too wide</p>',
    '<p style="font-size:68px;height:20px">clipped</p>',
    '<p style="font-size:68px;flex:0">squeezed</p>',
    '<p style="font-size:68px;letter-spacing:-40px">crushed</p>',
    '<p style="font-size:68px;line-height:0">stacked</p>',
    '<p style="font-size:68px;border:300px solid #000000">bordered</p>',
    '<div style="font-size:20px"/><p style="font-size:68px">self-closed</p>',
    '<p>no size of its own</p>',
    '<p style="font-size:1.5rem">rem</p>',
    '<p style="font-size:68px;width:50%">percent</p>',
]


def group_controls(cfg):
    print("controls — each rule against a slide made to fail it")
    ink, paper = cfg.layout["ink"], cfg.layout["paper"]

    def made(body, section_style=None):
        style = section_style or (f"background:{paper};color:{ink};font-family:'{cfg.face_family}', Arial;"
                                  f"padding:{cfg.margin}px;display:flex;flex-direction:column;gap:72px")
        return pl.Slide(f'<section id="t" style="{style}">{body}<aside>n</aside></section>', "made.html")

    def topic(title):
        assert pl.headline_problem(title), f"{title!r} passed as a message"
    for t in TOPICS:
        case(f"the title rule refuses a topic: {t!r}", topic, t)

    def message(title):
        assert pl.headline_problem(title) is None, pl.headline_problem(title)
    for t in MESSAGES:
        case(f"the title rule passes a message: {t!r}", message, t)

    def extra_verbs():
        # a plan verb counts in its base form only (renders-plan S2); extra_verbs gives it its -s form
        assert pl.headline_problem("Approve the coordinator this week") is None
        assert pl.headline_problem("The board approves the coordinator") is not None
        assert "approve" in cfg.verbs, "the fixture config's extra_verbs should add approve"
        assert pl.headline_problem("The board approves the coordinator", cfg) is None
        assert pl.headline_problem("Paint the hall this week") is not None
    case("extra_verbs extend the lexicon", extra_verbs)

    # renders-plan S2: the title rule on a plan's sentences, and the labels it must still refuse
    plan_titles = ["Steps 1 and 2 ship by 14 March", "Steps 3 and 4 ship on 28 March", "Four steps deliver the pilot by 28 March",
                   "Approve the $6.4K cap by 28 February", "Deploy the worker to twenty accounts by 21 March",
                   "Book the hall by 4 December", "We open Thursdays on 2027-01-07", "Three steps take 7 weeks",
                   "The grant pays $3.6K, once", "The board decides by 9 March", "We build two benches before 19 February",
                   "We migrate twenty pilot accounts in week 4", "Step 3 may slip a week", "Close the loop by 12 May"]
    for t in plan_titles:
        case(f"the title rule passes a plan's sentence: {t!r}", message, t)
    for t in ("Budget totals by region", "Phases 1 and 2 cost summary", "Open items from 12 May", "Open items from May 12",
              "Release notes by team", "Stage 2 gate criteria"):
        case(f"the title rule refuses a label: {t!r}", topic, t)

    def held_out():
        lists = HERE.parents[2] / "docs" / "renders-plan-2026-11-16" / "fixtures" / "titles"
        if not lists.is_dir():          # the twin carries no design docs: the cases above hold the rule
            print("  skip the design's 70 held-out labels: no docs/renders-plan-2026-11-16 beside the suite")
            return
        labels = [l.strip() for l in (lists / "held-out-labels.txt").read_text(encoding="utf-8").splitlines() if l.strip()]
        leaks = [l for l in labels if pl.headline_problem(l) is None]
        assert len(labels) == 70 and not leaks, f"labels passed as messages: {leaks}"
        plans = [l.strip() for name in ("plan-titles-paper.txt", "plan-titles-held-out.txt", "plan-titles-rewritten.txt")
                 for l in (lists / name).read_text(encoding="utf-8").splitlines() if l.strip()]
        passed = [l for l in plans if pl.headline_problem(l) is None]
        assert len(passed) == 31, f"{len(passed)} of {len(plans)} plan titles pass, the month fix's probe says 31"
    case("the design's 70 held-out labels are all refused, and its plan titles pass as probed", held_out)

    def known_verb():
        why = pl.headline_problem("Build two benches before 19 February")
        assert "extra_verbs" not in why and "We build" in why, why
        why = pl.headline_problem("First the queue, then add replay")
        assert "no subject" in why and "We add" in why, why
        assert "extra_verbs" in pl.headline_problem("Plenty of hall space")
        # a lexicon word after `the` is a noun: the verb is elsewhere, and extra_verbs is the fix
        why = pl.headline_problem("The plan slipped a week")
        assert "has no verb" in why and "extra_verbs" in why, why
        assert "label" in pl.headline_problem("Members get") and "subject before" not in pl.headline_problem("Members get")
        # a subject before the verb: the words after it are the trouble, never a missing subject
        why = pl.headline_problem("Store sales rose 12%")
        assert "We store" in why and "extra_verbs" in why, why     # a plan verb as a noun: the lexicon may lack the verb
        why = pl.headline_problem("Steps 1 and 2 ship in March")
        assert "no subject" not in why and "acts on" in why, why
        # an -s form first is a noun: the verb is elsewhere (the finish review, 2026-11-23)
        why = pl.headline_problem("Costs rose $3,600")
        assert "has no verb" in why and "extra_verbs" in why, why
        why = pl.headline_problem("Queue S5 review 14 March")
        assert "names a step" in why, why
    case("a refused title with a known verb is told where the verb must sit, not to add it", known_verb)

    # the finish review (2026-11-23): a closing ISO date is a closing year; a step id is no plural subject
    for t in ("Annual venue costs 2026-03-02", "Annual venue costs 2026-03", "New members added 2026-01-12",
              "Weekly rota changes 2026-01-12", "Volunteer hours given 2026-11-01", "Queue S5 review 14 March",
              "Queue S5 review 2026-10-29", "Build S2 plan 2026-11-21", "Plan: the hall", "Plan: next steps",
              "Weeks 1 and 2 plan 2027-03", "Phases 1 and 2 cost 2026-27", "Queue S5 review the numbers",
              "Build S2 plan the launch"):
        case(f"the title rule refuses a label: {t!r}", topic, t)
    # a kicker's head counts toward a short sentence after it, as main read the whole title
    for t in ("Sales plan: we grow 10%", "Plan: we ship", "We ship on 2026-03-14"):
        case(f"the title rule passes a message: {t!r}", message, t)

    # a plan verb is a noun too: after a plural word it counts only before an object (round 1's review)
    for t in ("Next steps plan", "Q4 sales plan", "Sales review by region", "Events schedule for March", "Q1 metrics review",
              "Systems upgrade plan", "Results review and next steps", "Costs review by month", "Hours total by team",
              "Members update for March", "Sales review summary", "Ops plan for Q3", "Systems upgrade timeline",
              "Users count by region", "Sales target for 2027", "Tools release notes", "Budget review May 12.",
              "Budget review May 12, 2027"):
        case(f"the title rule refuses a label: {t!r}", topic, t)
    case("the title rule passes a plan's sentence: 'Two steps close the gap by 9 March'", message,
         "Two steps close the gap by 9 March")
    # round 2: a time phrase or a bare preposition is no object; money stands as a word; a closing figure
    for t in ("Sales review this week", "Projects update this month", "Systems review every Monday", "Ops plan this quarter",
              "Results review each quarter", "Events schedule March 2027", "Phases 1 and 2 review by region",
              "Weeks 1 and 2 plan for Q3", "Phases 1 and 2 cost by region", "Steps 1 and 2 update for March",
              "Results from 12 May review", "Progress on 12 May plan", "Rent costs 2026", "Sales target $2M"):
        case(f"the title rule refuses a label: {t!r}", topic, t)
    for t in ("The plan costs $3.6K", "The page costs $2.4K", "The pilot needs $1.2K", "Step 2 costs $2.4K",
              "It costs $3.6K", "We spend $3.6K", "Sales reach $1.2M", "Late returns reached 26"):
        case(f"the title rule passes a plan's sentence: {t!r}", message, t)

    # round 3: a closing year ends a label; a short head before a colon is a kicker, judged by what follows
    for t in ("Annual venue costs 2026", "Weekly rota changes 2026", "Volunteer hours given 2026", "New members added 2026",
              "Plan: the next three months", "Scope: the first release", "Schedule: the next six weeks",
              "Review: the numbers so far", "Plan A: the booking page", "Sales review: the numbers", "Ops plan: the next quarter",
              "Review every Monday", "Plan each quarter",
              # a dash kicker, a colon with no space, and a numbered subject before a time phrase or a year
              "Plan — the next three months", "Scope – the first release", "Review - the numbers so far",
              "Release — the booking page", "Plan:the next three months", "Phases 1 and 2 cost 2026",
              "Phases 1 and 2 review next quarter", "Sprints 3 and 4 plan next week", "Weeks 1 and 2 plan March 2027",
              "Weeks 1 and 2 review March", "Phases 1 and 2 plan next"):
        case(f"the title rule refuses a label: {t!r}", topic, t)
    for t in ("Rota: volunteers keep the weekends", "Plan the launch with the board",
              # a head that is itself a sentence, and a clock time, are no kicker (the build review, 2026-11-21)
              "Revenue grew: $3.6K to $5K", "Members left: 12 of 40", "Members win: free tools for all",
              "Volunteers stay: the rota works", "Costs held: $3.6K", "Volunteers arrive 8:30 every Saturday",
              "Staff left: 3 of 12", "Rent costs: $1.2K a month", "Plan held: 3 of 4 steps on time",
              "Steps 1 and 2 ship by March 14", "We build the page — it takes 7 weeks"):
        case(f"the title rule passes a message: {t!r}", message, t)
    # the last fix round (2026-11-21): an unspaced dash is a kicker, and a head ending on its plan word is no
    # clause; main refused each of these, and a range with a digit on both sides of its dash is no kicker
    for t in ("Plan—the next three months", "Scope—the first release", "Review—the numbers so far",
              "Release—the booking page", "Plan —the next three months", "Plan– the next three months",
              "Costs review: the numbers so far", "Orders review: the next quarter", "Changes plan: the next quarter",
              "Plans review: the next quarter", "Updates schedule: the next six weeks"):
        case(f"the title rule refuses a label, as main does: {t!r}", topic, t)
    for t in ("Release 1 - 2 ships in March", "Update 2 – 3 lands by 14 March", "Release 2 – 3 costs $3.6K",
              # a head holding an auxiliary is a clause, never a kicker (the round's review)
              "Can't launch: no hall until April", "Don't launch: the page lacks search", "Can't hire—no budget until April",
              # a curly apostrophe is the straight one (the landing's fix round, 2026-11-23)
              "Can’t launch: no hall until April", "Don’t launch: the page lacks search", "Can’t hire—no budget until April",
              # a pronoun and its plan verb are a clause, never a kicker (the build fix round, 2026-11-23)
              "We review: costs fell 12%", "We launch — on 12 May", "They launch — on 12 May", "I review: costs fell 12%"):
        case(f"the title rule passes a message, as main does: {t!r}", message, t)

    def label_advice():
        # the landing's fix round: the advice names what would pass, and a closing -s form is no verb missing a subject
        got = pl.headline_problem("Sales review 14 March")
        assert "follow it with “the”, “a”, “our” or a pronoun" in got and "day and month" not in got, got
        got = pl.headline_problem("The cap holds")
        assert "“holds” ends the title" in got and "no subject" not in got, got
        assert pl.headline_problem("The cap holds at $3.6K") is None
    case("the title rule's advice: a plain plural's object, and a closing -s form", label_advice)

    def round_two_titles():
        # the landing's fix round, review round 2: an irregular past closing the title gets the closing-form advice;
        # a noun-like subject holds a noun-like verb to its object; a Title Case `May` after a label's number is the
        # auxiliary
        for t in ("The cap held", "Our budget grew"):
            got = pl.headline_problem(t)
            assert got and "ends the title" in got and "no subject" not in got, (t, got)
        for t in ("People review cycle", "Everyone review notes", "People track record"):
            assert pl.headline_problem(t) is not None, t
        for t in ("People review the cycle", "Step 3 May Slip a Week", "Phase 2 May Need a Second Hall",
                  "We launch on 12 May"):
            assert pl.headline_problem(t) is None, (t, pl.headline_problem(t))
    case("the title rule: an irregular past, a noun-like subject, a Title Case `May` after a number", round_two_titles)

    def approves():
        mine = pl.Config({"admiral": {"extra_verbs": ["approve"]}})
        assert pl.headline_problem("The board approves $6,400", mine) is None
        assert pl.headline_problem("The board approves $6,400") is not None
    case("extra_verbs gives a plan verb its -s form: 'The board approves $6,400'", approves)

    def wcag():
        assert round(pl.contrast("#000000", "#ffffff"), 2) == 21.0
        assert round(pl.contrast("#767676", "#ffffff"), 2) == 4.54     # the familiar AA grey
        assert round(pl.contrast("#ffffff", "#ffffff"), 2) == 1.0
    case("contrast is WCAG arithmetic", wcag)

    def faint():
        faint_text = made(H2.format("The budget is enough") + P.format(";color:#E8E8E8", "faint"))
        faint_mark = made(H2.format("The budget is enough")
                          + '<div style="width:40px;height:40px;background:#F4F4F4"></div>')
        assert "admiral.contrast" in rules(pl.contrast_problems(faint_text, cfg))
        assert pl.contrast_problems(faint_mark, cfg)
        assert not pl.contrast_problems(made(H2.format("The budget is enough")), cfg)
    case("the contrast check refuses faint text and faint marks", faint)

    def overfull():
        rows = "".join(P.format("", "A rota takes about a fortnight") for _ in range(7))
        assert "admiral.fit.overfull" in rules(pl.geometry_problems(made(H2.format("The budget is enough") + rows), cfg))
        long = P.format("", "This statement goes on and on well past the two lines that any statement "
                            "may take on one slide at all")
        assert "admiral.fit.lines" in rules(pl.geometry_problems(made(H2.format("The budget is enough") + long), cfg))
    case("the geometry check refuses an overfull slide and a three-line statement", overfull)

    def dangling():
        # A 720 px box puts "a" at the end of a line with room to spare either side under the 0.6 em
        # fallback; with a measured face, re-pick the width so the case does not rest on the margin.
        narrow = '<h2 style="font-size:104px;line-height:1.05;font-weight:800;width:720px">{}</h2>'
        loose = made(narrow.format("Keep a small fee"))
        tied = made(narrow.format(f"Keep a{pl.NBSP}small fee"))
        assert "admiral.fit.dangling" in rules(pl.geometry_problems(loose, cfg))
        assert "admiral.fit.dangling" not in rules(pl.geometry_problems(tied, cfg))
        assert len(tied.words) == 4, "a no-break space still separates two words for the count"
    case("the geometry check refuses an article at a line end and honours a no-break space", dangling)

    def statement_count():
        # One list item once hid six paragraphs, because the count took items *or* paragraphs.
        s = made(H2.format("Members need a second key-safe") + "<ul><li>one</li></ul>" + "<p>x</p>" * 6)
        assert len(s.statements) == 7, len(s.statements)
    case("the statement count sums every kind of block", statement_count)

    def less_than():
        # `n < 50` in a note once swallowed the rest of a slide for a greedy tag pattern.
        s = made(H2.format("The budget is enough") + P.format("", "spent n < 50 of 7 and 2,400"))
        assert {"50", "7", "2,400"} <= s.figures, s.figures
    case("a bare less-than sign hides nothing", less_than)

    def unit(size):
        assert pl.type_problems(made(f'<p style="font-size:{size}">x</p>'), cfg), f"font-size {size} passed"
    for size in ("1.5rem", "24pt", "59.5px", "4vh"):
        case(f"type in any unit but px is refused: {size}", unit, size)

    def unstyled():
        # It renders at the runtime's 32 px default, which a scan of declared sizes never saw.
        found = pl.type_problems(made(H2.format("The rota needs one more name") + "<p>small</p>"), cfg)
        assert any("32px" in m for _, m in found), found
    case("an unstyled paragraph is held to the floor", unstyled)

    def unmodelled(markup):
        assert pl.problems(made(H2.format("The rota needs one more name") + markup), "k/t", cfg), f"passed: {markup}"
    for i, markup in enumerate(UNMODELLED, 1):
        case(f"markup the estimate does not model is refused ({i}): {markup[:48]}", unmodelled, markup)

    def margin():
        s = made(H2.format("The rota needs one more name"), section_style="background:#FFFFFF;color:#000000;padding:0")
        assert any("margin" in m for _, m in pl.markup_problems(s, cfg))
    case("a section without the margin is refused", margin)

    def magnitude():
        doc = pl.numbers("The budget is $250K and 12 rooms.", with_bare=True)
        assert "250M" not in doc and "250K" in doc and "250" in doc
        for spelled in ("$250M", "$250m", "$250 million", "$0.25bn"):
            figures = made(H2.format("The budget is enough") + P.format("", spelled)).figures
            assert figures - doc, f"{spelled} matched the document's $250K"
        assert pl.numbers("$250 thousand") == pl.numbers("$250k") == {"250K"}
    case("a number keeps its magnitude", magnitude)

    def entity():
        s = made(H2.format("The rota needs one more name") + P.format("", "a&#160;b &#8217;"))
        assert not pl.colour_problems(s, cfg)
    case("an entity is not read as a colour", entity)

    def short_slide():
        # A <section> under 400 characters once matched whole and hid the furniture inside it.
        short = ('<section id="a" style="background:#FFFFFF"><h2>Hi</h2>'
                 '<p style="position:absolute;font-size:24px">3 / 9</p><aside>n</aside></section>')
        assert ("3 / 9", True) in pl.furniture_texts(short, cfg)
    case("a short slide still shows its page number", short_slide)

    def js_scan():
        assert pl.split_js("const a = `unclosed") is None
        templates, strings = pl.split_js('const s = ["x"]; const t = `<p>${s.map(v => `<b>${v}</b>`)}</p>`;')
        assert "x" in strings and any("<p>" in t for t in templates)
    case("the JS scan reports what it cannot pair", js_scan)


# ------------------------------------------------------------------------------------------------
# the CLI: check a root and a document, build, refuse
# ------------------------------------------------------------------------------------------------

def group_cli(failing_dir, scratch):
    print("cli — pitch check and pitch build")
    # Copies of a fixture root live under work/, beside the shared config they find above them;
    # scratch/ itself holds none, for the case that proves the old config name is not read.
    work = scratch / "work"
    work.mkdir()
    shutil.copy(FIXTURES / "pitch.json", work / "pitch.json")

    def root_clean():
        r = pitch("check", PASSING)
        assert r.returncode == 0 and r.stdout.strip().endswith("0 finding(s)"), r.stdout + r.stderr
        r = pitch("check", PASSING, "--json")
        assert r.returncode == 0 and json.loads(r.stdout) == [], r.stdout + r.stderr
    case("check <root>: a clean root exits 0, --json prints []", root_clean)

    def doc_clean():
        r = run("check", PASSING / f"{STEM}.md")
        assert r.returncode == 0, r.stdout + r.stderr
    case("check <doc>: a clean document exits 0", doc_clean)

    def root_finding():
        r = run("check", failing_dir / "admiral.words", "--json")
        got = {f["rule"] for f in json.loads(r.stdout)}
        assert r.returncode == 1 and got == {"admiral.words", "deck.generator-drift"}, (r.returncode, got)
    case("check <root>: a finding exits 1 and names its rule", root_finding)

    def doc_finding():
        r = run("check", failing_dir / "captain.allowlist" / f"{STEM}.md", "--json")
        got = {f["rule"] for f in json.loads(r.stdout)}
        assert r.returncode == 1 and got == {"captain.allowlist"}, (r.returncode, got)
    case("check <doc>: a finding in the document's render exits 1", doc_finding)

    def doc_scoped():
        # An orphan belongs to the root, not to any one document: the document's check passes it.
        root = failing_dir / "root.orphan"
        assert run("check", root).returncode == 1
        r = run("check", root / f"{STEM}.md")
        assert r.returncode == 0, r.stdout + r.stderr
    case("check <doc>: what belongs to the root alone is left to the root's check", doc_scoped)

    def doc_alone():
        # Two documents in one root: one's broken render is not the other's finding.
        root = work / "two"
        shutil.copytree(failing_dir / "captain.type-floor", root)
        (root / "other-2026-01-13.md").write_text("# Other\n\nNothing rendered yet.\n", encoding="utf-8")
        assert run("check", root / f"{STEM}.md").returncode == 1
        r = run("check", root / "other-2026-01-13.md", "--json")
        got = {f["rule"] for f in json.loads(r.stdout)}
        assert r.returncode == 1 and got == {"root.vacuous"}, (r.returncode, got)
    case("check <doc>: another document's finding is not this one's; a document with no render is vacuous", doc_alone)

    def doc_retired_climbs():
        # A retired_scan that climbs out of the root: the document's check reads what the root's does.
        root = work / "climbs"
        shutil.copytree(PASSING, root)
        notes = work / "climbs-notes"
        notes.mkdir()
        (notes / "notes.md").write_text("The library opens every evening from week 1.\n", encoding="utf-8")
        (root / "pitch.json").write_text(json.dumps({"extends": "../pitch.json", "claims": {
            "retired_scan": ["**/*.md", "**/*.html", "../climbs-notes/*.md"]}}), encoding="utf-8")
        for target in (root, root / f"{STEM}.md"):
            r = run("check", target, "--json")
            got = [f for f in json.loads(r.stdout) if f["rule"] == "claims.retired"]
            assert r.returncode == 1 and len(got) == 1, (target.name, r.returncode, r.stdout, r.stderr)
            assert got[0]["message"].startswith("../climbs-notes/notes.md:"), got
    case("check <doc>: a retired_scan that climbs out of the root is read, as the root's check reads it",
         doc_retired_climbs)

    def doc_retired_nobodys():
        # A file under the root that is no document's (a notes folder) is every document's to read; a
        # second document's own file stays its own; a render linked in from outside is no crash.
        root = work / "nobodys"
        shutil.copytree(PASSING, root)
        (root / "notes").mkdir()
        (root / "notes" / "n.md").write_text("The library opens every evening.\n", encoding="utf-8")
        (root / "other-2026-01-13.md").write_text("# Other\n\nIt opens every evening.\n", encoding="utf-8")
        (root / "other-2026-01-13-draft.md").write_text("It opens every evening.\n", encoding="utf-8")
        (root / "other-2026-01-13-admiral-deck").mkdir()    # not built yet: no project/
        (root / "other-2026-01-13-admiral-deck" / "content.md").write_text("Opens every evening.\n", encoding="utf-8")
        r = run("check", root / f"{STEM}.md", "--json")
        got = [f["message"] for f in json.loads(r.stdout) if f["rule"] == "claims.retired"]
        assert r.returncode == 1 and len(got) == 1 and got[0].startswith("notes/n.md:"), (r.returncode, got, r.stderr)
        (root / "notes" / "n.md").unlink()
        for p in ("other-2026-01-13.md", "other-2026-01-13-draft.md"):
            (root / p).unlink()
        shutil.rmtree(root / "other-2026-01-13-admiral-deck")
        memo = root / f"{STEM}-memo.html"
        outside = work / "nobodys-shared-memo.html"
        memo.rename(outside)
        memo.symlink_to(outside)
        r = run("check", root / f"{STEM}.md", "--json")
        assert r.returncode == 0 and json.loads(r.stdout) == [], (r.returncode, r.stdout[-400:], r.stderr[-400:])
    case("check <doc>: a file named from no document's stem is read; another's (a draft, an unbuilt deck) is not; "
         "a linked render is no crash",
         doc_retired_nobodys)

    def doc_retired_owners():
        # A stem owns a name only up to a separator; a longer stem never takes this document's own render.
        root = work / "owners"
        shutil.copytree(PASSING, root)
        (root / "plan.md").write_text("# Plan\n\nNothing retired here.\n", encoding="utf-8")
        (root / "planning").mkdir()     # a folder: any top-level .md is a document of its own
        (root / "planning" / "notes.md").write_text("It opens every evening.\n", encoding="utf-8")
        memo = root / f"{STEM}-memo.html"
        memo.write_text(memo.read_text(encoding="utf-8").replace("</body>", "<p>Opens every evening.</p></body>"),
                        encoding="utf-8")
        (root / f"{STEM}-memo.md").write_text("# A memo about the memo\n", encoding="utf-8")
        r = run("check", root / f"{STEM}.md", "--json")
        got = sorted(f["message"].split(":")[0] for f in json.loads(r.stdout) if f["rule"] == "claims.retired")
        assert got == [f"{STEM}-memo.html", "planning/notes.md"], (got, r.stderr[-300:])
    case("check <doc>: a stem owns a name up to a separator; a longer stem never takes this document's render",
         doc_retired_owners)

    def doc_retired_twins():
        # Two files that normalise alike, one through a linked folder, are both read.
        root = work / "twins"
        shutil.copytree(PASSING, root)
        (root / "notes").mkdir()
        (root / "notes" / "a.md").write_text("Nothing retired.\n", encoding="utf-8")
        far = work / "twins-far"
        (far / "shared").mkdir(parents=True)
        (far / "notes").mkdir()
        (far / "notes" / "a.md").write_text("It opens every evening.\n", encoding="utf-8")
        (root / "shared").symlink_to(far / "shared")
        cfg = json.loads((FIXTURES / "pitch.json").read_text(encoding="utf-8"))
        cfg["claims"]["retired_scan"] = ["*.md", "notes/*.md", "shared/../notes/*.md"]
        (root / "pitch.json").write_text(json.dumps(cfg), encoding="utf-8")
        got = [f["message"] for f in json.loads(run("check", root, "--json").stdout) if f["rule"] == "claims.retired"]
        assert len(got) == 1 and got[0].startswith("shared/../notes/a.md:"), got   # the file read, by its glob name
    case("claims.retired: two files that normalise alike, one through a linked folder, are both read",
         doc_retired_twins)

    def retired_keys():
        root = work / "unretired"
        shutil.copytree(PASSING, root)
        cfg = json.loads((FIXTURES / "pitch.json").read_text(encoding="utf-8"))
        cfg["claims"]["retired"] = []
        cfg["claims"].pop("require_retired", None)
        (root / "pitch.json").write_text(json.dumps(cfg), encoding="utf-8")
        # opt-in (the owner, 2026-11-02): a default config that retired nothing passes
        assert run("check", root).returncode == 0
        cfg["claims"]["require_retired"] = True
        (root / "pitch.json").write_text(json.dumps(cfg), encoding="utf-8")
        got = [f["message"] for f in json.loads(run("check", root, "--json").stdout)]
        assert got == ["the retired list is empty, so no corrected claim is kept out: retire one, or set "
                       "require_retired false"], got
        cfg["claims"]["require_retired"] = "false"
        (root / "pitch.json").write_text(json.dumps(cfg), encoding="utf-8")
        r = run("check", root)
        assert r.returncode == 2 and "require_retired must be true or false" in r.stderr, (r.returncode, r.stderr)
        cfg["claims"]["require_retired"] = False
        (root / "pitch.json").write_text(json.dumps(cfg), encoding="utf-8")
        assert run("check", root).returncode == 0
        bad = dict(cfg, claims=None)
        (root / "pitch.json").write_text(json.dumps(bad), encoding="utf-8")
        r = run("check", root)
        assert r.returncode == 2 and "claims is None, not an object" in r.stderr, (r.returncode, r.stderr[-300:])
        (root / "pitch.json").write_text(json.dumps(cfg), encoding="utf-8")
        cfg["claims"].update(retired=[["opens every evening", "x"]], retired_scan=["notes/*.md"])
        (root / "pitch.json").write_text(json.dumps(cfg), encoding="utf-8")
        got = [f["message"] for f in json.loads(run("check", root / f"{STEM}.md", "--json").stdout)]
        assert len(got) == 1 and "reads none of evening-hours-2026-01-12's files" in got[0], got
        # require_pins stays its own guard: a render with no pins is still claims.table's
        cfg["claims"].update(retired=[], retired_scan=["**/*.md"], must_appear={}, admiral_must_appear={})
        (root / "pitch.json").write_text(json.dumps(cfg), encoding="utf-8")
        rs = {f["rule"] for f in json.loads(run("check", root, "--json").stdout)}
        assert "claims.table" in rs and "claims.retired" not in rs, rs
    case("claims.require_retired: off by default, true fires on an empty list, \"false\" is refused; a scan of "
         "none of a document's files fires",
         retired_keys)

    def not_a_doc():
        r = run("check", PASSING / f"{STEM}-memo.html")
        assert r.returncode == 2 and "not a document" in r.stderr, r.stderr
        r = run("check", scratch / "nowhere")
        assert r.returncode == 2 and "no such" in r.stderr, r.stderr
    case("check exits 2, never a finding's 1, on a file that is not a document or a path not there", not_a_doc)

    def doc_own_orphan():
        # The document's own admiral folder with no project/ is no render: its check must not pass.
        root = work / "unbuilt"
        shutil.copytree(PASSING, root)
        shutil.copy(FIXTURES / "pitch.json", root / "pitch.json")
        cfg = json.loads((root / "pitch.json").read_text(encoding="utf-8"))
        cfg.get("admiral", {}).pop("headline_exempt", None)
        cfg.get("claims", {}).pop("admiral_must_appear", None)
        (root / "pitch.json").write_text(json.dumps(cfg), encoding="utf-8")
        shutil.rmtree(root / f"{STEM}-admiral-deck" / "project")
        r = run("check", root / f"{STEM}.md", "--json")
        got = {f["rule"] for f in json.loads(r.stdout)}
        assert r.returncode == 1 and "root.orphan" in got, (r.returncode, got, r.stderr)
    case("check <doc>: the document's own deck folder with no project/ is an orphan", doc_own_orphan)

    def crash_exits_2():
        root = work / "crash"
        shutil.copytree(PASSING, root)
        money = root / f"{STEM}-admiral-deck" / "project" / "slides" / "money.html"
        money.write_text(money.read_text(encoding="utf-8") + "<section></section>\n", encoding="utf-8")
        r = run("check", root)
        assert r.returncode == 2, (r.returncode, r.stdout[-300:], r.stderr[-300:])
        (work / "plan-deck").mkdir()
        r = run("build", work / "plan-deck")
        assert r.returncode == 2 and "not an admiral deck" in r.stderr, (r.returncode, r.stderr)
    case("check exits 2 when it crashes on a render; build exits 2 on a folder that is not an admiral deck", crash_exits_2)

    def config_name():
        # The config is pitch.json; the export's old name is not read.
        root = scratch / "renamed"
        shutil.copytree(PASSING, root)
        shutil.copy(FIXTURES / "pitch.json", root / "render.config.json")
        r = run("check", root)
        assert r.returncode == 2 and "no pitch.json" in r.stderr, r.stdout + r.stderr
        r = run("check", root, "--config", FIXTURES / "pitch.json")
        assert r.returncode == 0, r.stdout + r.stderr
    case("check finds pitch.json, never render.config.json; --config names one", config_name)

    def build_check():
        r = run("build", PASSING / f"{STEM}-admiral-deck", "--check")
        assert r.returncode == 0 and "5 slides match" in r.stdout, r.stdout + r.stderr
        r = run("build", PASSING / f"{STEM}.md", "--check")
        assert r.returncode == 0, r.stdout + r.stderr
    case("build --check: the passing deck matches its content file, by deck or by document", build_check)

    def build_drift():
        r = run("build", failing_dir / "deck.generator-drift" / f"{STEM}-admiral-deck", "--check")
        assert r.returncode == 1 and "money" in r.stderr, r.stdout + r.stderr
    case("build --check: a slide edited by hand exits 1 and names it", build_drift)

    def build_writes():
        root = work / "write"
        shutil.copytree(PASSING, root)
        slides = root / f"{STEM}-admiral-deck" / "project" / "slides"
        want = (slides / "money.html").read_text(encoding="utf-8")
        (slides / "money.html").unlink()
        r = run("build", root / f"{STEM}-admiral-deck")
        assert r.returncode == 0 and "5 slides written" in r.stdout, r.stdout + r.stderr
        assert (slides / "money.html").read_text(encoding="utf-8") == want, "the rebuilt slide differs"
    case("build: writes the deck's slides from its content file", build_writes)

    def build_refuses():
        root = work / "refuse"
        shutil.copytree(PASSING, root)
        deck = root / f"{STEM}-admiral-deck"
        content = json.loads((deck / "slides.json").read_text(encoding="utf-8"))
        money = next(s for s in content if s["id"] == "money")
        money["statements"] = ["$18K covers every single cost it brings",
                                    "Most of it pays our coordinator, hour by hour",
                                    "The rest covers lighting, keys, printed rotas"]
        (deck / "slides.json").write_text(json.dumps(content), encoding="utf-8")
        before = {p.name: p.read_text(encoding="utf-8") for p in (deck / "project" / "slides").glob("*.html")}
        r = run("build", deck)
        assert r.returncode == 1 and "refused, nothing written" in r.stderr and "words on screen" in r.stderr, r.stderr
        after = {p.name: p.read_text(encoding="utf-8") for p in (deck / "project" / "slides").glob("*.html")}
        assert after == before, "a refused build changed a slide"
    case("build: a slide that breaks a rule refuses the whole deck, nothing written", build_refuses)

    def build_stale():
        root = work / "stale"
        shutil.copytree(PASSING, root)
        slides = root / f"{STEM}-admiral-deck" / "project" / "slides"
        shutil.copy(slides / "money.html", slides / "gone.html")
        r = run("build", root / f"{STEM}-admiral-deck")
        assert r.returncode == 1 and "gone" in r.stderr, r.stderr
    case("build: a slide file the content no longer defines is refused", build_stale)

    def usage():
        assert pitch().returncode == 2
        assert pitch("bogus").returncode == 2
        r = pitch("--help")
        assert r.returncode == 0 and "check" in r.stdout and "build" in r.stdout, r.stdout
    case("usage: no verb or an unknown one exits 2; --help names the verbs", usage)


# ------------------------------------------------------------------------------------------------
# the sidecar and the publish section
# ------------------------------------------------------------------------------------------------

def group_sidecar(failing_dir, scratch):
    print("sidecar and publish — the sidecar's shape, the publish keys")
    work = scratch / "sidecar"
    work.mkdir()
    shutil.copy(FIXTURES / "pitch.json", work / "pitch.json")
    good = json.loads((PASSING / f"{STEM}.pitch.json").read_text(encoding="utf-8"))
    md = f"{STEM}.md"

    def holds():
        assert pl.sidecar_problems(good, md) == [], pl.sidecar_problems(good, md)
        notes = copy_of(good)
        notes["why_this_file"] = "a free-form note"
        notes["published"]["memo"]["published_from"] = "another working copy"
        assert pl.sidecar_problems(notes, md) == [], pl.sidecar_problems(notes, md)
        bare = {"published": {"memo": {"url": "https://example.com/m", "first_published": "2026-01-12"}}}
        assert pl.sidecar_problems(bare, md) == [], pl.sidecar_problems(bare, md)
    case("the passing sidecar holds; free-form notes and a memo alone pass", holds)

    def broken(mutate, word):
        data = copy_of(good)
        out = mutate(data)              # edits in place; only the not-an-object shape replaces it
        data = out if isinstance(out, list) else data
        got = pl.sidecar_problems(data, md)
        assert got and any(word in m for m in got), f"expected a problem naming {word!r}, got {got}"
    shapes = [
        ("not an object", lambda d: [d], "not a JSON object"),
        ("names another document", lambda d: d.update(document="other.md"), "sits beside"),
        ("no published", lambda d: d.pop("published"), "no published"),
        ("published empty", lambda d: d.update(published={}), "no published"),
        ("a render it does not know", lambda d: d["published"].update(deck={"url": "https://e.com/x"}), "published.deck"),
        ("an entry that is no object", lambda d: d["published"].update(memo="https://e.com/x"), "not an object"),
        ("a memo without its url", lambda d: d["published"]["memo"].pop("url"), "lacks url"),
        ("a deck without its type_url", lambda d: d["published"]["admiral_deck"].pop("type_url"), "lacks type_url"),
        ("an http url", lambda d: d["published"]["memo"].update(url="http://example.com/m"), "not an https URL"),
        ("a date that is no date", lambda d: d["published"]["memo"].update(first_published="2026-02-30"), "YYYY-MM-DD"),
        ("an asset that is no https URL", lambda d: d.update(assets={"a.png": "a.png"}), "assets"),
        ("images not a list", lambda d: d.update(images={}), "images is not a list"),
        ("an image without its prompt", lambda d: d.update(images=[{"file": "a.png", "route": "design"}]), "images[0]"),
        ("an image on no route", lambda d: d.update(images=[{"file": "a.png", "route": "none", "prompt": "p"}]), "route"),
    ]
    for name, mutate, word in shapes:
        case(f"sidecar.shape: {name}", broken, mutate, word)

    def doc_sees_it():
        r = run("check", failing_dir / "sidecar.shape" / md, "--json")
        got = {f["rule"] for f in json.loads(r.stdout)}
        assert r.returncode == 1 and got == {"sidecar.shape"}, (r.returncode, got)
    case("check <doc>: the document's own sidecar is checked", doc_sees_it)

    def not_json():
        root = work / "garbled"
        shutil.copytree(PASSING, root)
        (root / f"{STEM}.pitch.json").write_text("{\"published\": ", encoding="utf-8")
        # check_sidecars alone: the root's wiring is the fixture group's, and each check_root here
        # would start the builder's subprocess again.
        got = pl.check_sidecars(root, pl.find_config(root))
        assert [(r, "not JSON" in m) for r, m in got] == [("sidecar.shape", True)], got
    case("sidecar.shape: a sidecar that is not JSON is a finding, not a crash", not_json)

    def left_behind():
        root = work / "renamed"
        shutil.copytree(PASSING, root)
        shutil.copy(root / f"{STEM}.pitch.json", root / "old-name-2026-01-01.pitch.json")
        got = pl.check_sidecars(root, pl.find_config(root))
        assert [r for r, _ in got] == ["sidecar.shape"] and "no document" in got[0][1], got
        assert pl.check_sidecars(root, pl.find_config(root), STEM) == [], "a document's check took the root's orphan"
    case("sidecar.shape: a sidecar beside no document is the root's finding, not a document's", left_behind)

    def publish_defaults():
        cfg = pl.find_config(PASSING)
        assert cfg.publish == {"design_system": "", "brand": "", "images": "none", "asset_host": ""}, cfg.publish
    case("publish: the defaults, an image route of none", publish_defaults)

    def publish_refused(section, word):
        root = work / f"publish-{word.replace('.', '-')}"
        shutil.copytree(PASSING, root)
        (root / "pitch.json").write_text(json.dumps({"extends": "../pitch.json", "publish": section}), encoding="utf-8")
        r = run("check", root)
        assert r.returncode == 2 and word in r.stderr and "Traceback" not in r.stderr, (r.returncode, r.stderr[-400:])
    for section, word in (({"images": "midjourney"}, "publish.images"),
                          ({"design_system": "http://example.com/ds"}, "publish.design_system"),
                          ({"asset_host": "https://assets.example.com/"}, "publish.asset_host"),
                          ({"brand": ["docs/brand.md"]}, "must be text")):
        case(f"publish: {json.dumps(section)} exits 2, naming the key", publish_refused, section, word)

    def asset_host():
        root = work / "assets"
        shutil.copytree(PASSING, root)
        memo = root / f"{STEM}-memo.html"
        memo.write_text(memo.read_text(encoding="utf-8").replace(
            "</body>", '<img src="https://assets.example.com/cover.png" alt="the cover"></body>', 1), encoding="utf-8")
        assert "assets.example.com" in memo.read_text(encoding="utf-8"), "the memo has no </body> to write before"
        assert rules(pl.check_memo(memo, pl.find_config(root))) == {"captain.allowlist"}
        (root / "pitch.json").write_text(json.dumps({"extends": "../pitch.json",
                                                     "publish": {"asset_host": "assets.example.com"}}), encoding="utf-8")
        assert pl.check_memo(memo, pl.find_config(root)) == []
        (root / "pitch.json").write_text(json.dumps({"extends": "../pitch.json",
                                                     "publish": {"asset_host": "other.example.com"}}), encoding="utf-8")
        assert rules(pl.check_memo(memo, pl.find_config(root))) == {"captain.allowlist"}
    case("publish.asset_host: a memo may load from it, and only from it", asset_host)

    def config_refused(data, word):
        root = work / f"refused-{len(list(work.iterdir()))}"
        shutil.copytree(PASSING, root)
        (root / "pitch.json").write_text(json.dumps(dict({"extends": "../pitch.json"}, **data)), encoding="utf-8")
        r = run("check", root)
        assert r.returncode == 2 and word in r.stderr and "Traceback" not in r.stderr, (r.returncode, r.stderr[-400:])
    for data, word in (({"publish": None}, "not an object"), ({"publish": "flow"}, "not an object"),
                       ({"publish": {"image": "flow"}}, "no key image"),
                       ({"naming": {"sidecar_suffix": ""}}, "naming.sidecar_suffix"),
                       ({"naming": {"sidecar_suffix": ".json"}}, "naming.sidecar_suffix"),
                       ({"face": {"glyphs": "glyphs-absent.json"}}, "calibrate glyphs")):
        case(f"config: {json.dumps(data)} exits 2 with a message, never a traceback", config_refused, data, word)

    def unglobbed_owner():
        root = work / "unglobbed"
        shutil.copytree(PASSING, root)
        (root / "README.md").write_text("# notes\n", encoding="utf-8")
        shutil.copy(root / f"{STEM}.pitch.json", root / "README.pitch.json")
        cfg = pl.find_config(root)
        cfg.naming["documents_glob"] = "*-20??-??-??.md"   # README.md is outside it
        got = [m for _, m in pl.check_sidecars(root, cfg)]
        assert not [m for m in got if m.startswith("README.pitch.json")], got
    case("sidecar.shape: a sidecar whose .md is there but outside the glob is no orphan", unglobbed_owner)

    def inherited_brand():
        root = work / "brand"
        (root / "print").mkdir(parents=True)
        (root / "pitch.json").write_text(json.dumps({"extends": str(FIXTURES / "pitch.json"),
                                                     "publish": {"brand": "docs/brand.md"}}), encoding="utf-8")
        (root / "print" / "pitch.json").write_text(json.dumps({"extends": "../pitch.json"}), encoding="utf-8")
        cfg = pl.Config.load(root / "print" / "pitch.json")
        assert Path(cfg.publish["brand"]) == (root / "docs" / "brand.md").resolve(), cfg.publish["brand"]
    case("publish.brand: a variant's inherited brand stays relative to the parent", inherited_brand)


def copy_of(data):
    return json.loads(json.dumps(data))


# ------------------------------------------------------------------------------------------------
# calibrate: the arguments and what it writes, Chrome replaced by a canned measurement
# ------------------------------------------------------------------------------------------------

@contextlib.contextmanager
def canned(measure):
    """pitchlib's `chrome` replaced for the block: the CLI imports the same module, so every verb
    calls `measure(page_html, cfg, budget_ms=…, shot=…)` instead of a browser."""
    real = pl.chrome
    pl.chrome = measure
    try:
        yield
    finally:
        pl.chrome = real


def glyphs_measured(widths=500, loaded=True):
    def measure(page, cfg, budget_ms=15000, shot=None):
        measure.pages.append(page)
        ws = sorted(cfg.face_weights)
        return {"loaded": [loaded] * len(ws), "widths": {str(w): [widths] * len(pl.GLYPH_CHARS) for w in ws}}
    measure.pages = []
    return measure


def layout_measured(off_by=0):
    """Chrome's answer as the estimate itself would give it; `off_by` adds a line to one block."""
    def measure(page, cfg, budget_ms=15000, shot=None):
        if shot:
            measure.shots.append(shot)
            return None
        slides = {}
        for sid, html in measure.deck(cfg).items():
            f, column, _, top = pl.fit(pl.Slide(html, f"{sid}.html"), cfg)
            blocks = [{"tag": b[0], "text": b[1], "lines": b[2], "height": b[3], "font": "Source Sans 3", "size": 0}
                      for b in f.blocks]
            slides[sid] = {"blocks": blocks, "column": column, "top": top}
        if off_by:
            slides["money"]["blocks"][1]["lines"] += off_by
        return {"slides": slides}
    measure.shots = []
    return measure


def group_calibrate(scratch):
    print("calibrate — arguments and the table it writes; no browser")
    work = scratch / "calibrate"
    work.mkdir()
    base = json.loads((FIXTURES / "pitch.json").read_text(encoding="utf-8"))

    def root_with(glyphs="glyphs-source-sans-3.json", name="root"):
        root = work / name
        shutil.copytree(PASSING, root)
        cfg = copy_of(base)
        cfg["face"]["glyphs"] = glyphs
        (root / "pitch.json").write_text(json.dumps(cfg), encoding="utf-8")
        return root

    def usage():
        assert run("calibrate").returncode == 2
        assert run("calibrate", "fonts").returncode == 2
        r = pitch("--help")
        assert "calibrate" in r.stdout, r.stdout
    case("calibrate: no target or an unknown one exits 2; --help names it", usage)

    def no_table_named():
        root = root_with(glyphs="", name="unnamed")
        with canned(glyphs_measured()):
            r = run("calibrate", "glyphs", root)
        assert r.returncode == 2 and "face.glyphs" in r.stderr, (r.returncode, r.stderr)
    case("calibrate glyphs: a config naming no glyph file exits 2", no_table_named)

    def first_table():
        root = root_with(name="first")
        table = root / "glyphs-source-sans-3.json"
        try:
            pl.find_config(root)
            raise AssertionError("the check read a glyph table that is not there")
        except pl.ConfigError as e:
            assert "calibrate glyphs" in str(e), e
        measure = glyphs_measured(widths=512)
        with canned(measure):
            r = run("calibrate", "glyphs", root)
        assert r.returncode == 0 and "wrote" in r.stdout, (r.returncode, r.stdout, r.stderr)
        t = json.loads(table.read_text(encoding="utf-8"))
        assert t["family"] == "Source Sans 3" and t["chars"] == pl.GLYPH_CHARS, t["family"]
        assert sorted(t["widths"]) == ["400", "600", "700", "800"], sorted(t["widths"])
        assert all(len(row) == len(pl.GLYPH_CHARS) and set(row) == {512} for row in t["widths"].values())
        assert "Source+Sans+3" in measure.pages[0] and '"Source Sans 3"' in measure.pages[0], "the page loads no face"
        cfg = pl.find_config(root)
        assert cfg.glyphs[400]["a"] == 512 and cfg.glyphs[800]["—"] == 512, "the check does not read the table"
        with canned(glyphs_measured(widths=512)):
            r = run("calibrate", "glyphs", root)
        assert r.returncode == 0 and "unchanged" in r.stdout, r.stdout
    case("calibrate glyphs: writes the table the config names, before it exists; the check reads it", first_table)

    def new_face():
        root = root_with(name="newface")
        (root / "glyphs-source-sans-3.json").write_text(json.dumps(
            {"family": "Old Face", "chars": "a", "widths": {"400": [500]}}), encoding="utf-8")
        r = run("check", root)
        assert r.returncode == 2 and "Old Face" in r.stderr and "Traceback" not in r.stderr, r.stderr[-300:]
        with canned(glyphs_measured()):
            r = run("calibrate", "glyphs", root)
        assert r.returncode == 0, r.stderr
        assert json.loads((root / "glyphs-source-sans-3.json").read_text(encoding="utf-8"))["family"] == "Source Sans 3"
    case("calibrate glyphs: a table for another face stops the check (exit 2) and is re-measured", new_face)

    def inherited_table():
        root = root_with(name="parent")
        with canned(glyphs_measured()):
            assert run("calibrate", "glyphs", root).returncode == 0
        table = root / "glyphs-source-sans-3.json"
        before = table.read_text(encoding="utf-8")
        variant = root / "variant.json"
        variant.write_text(json.dumps({"extends": "pitch.json", "face": {"family": "Other Face"}}), encoding="utf-8")
        with canned(glyphs_measured()):
            r = run("calibrate", "glyphs", root, "--config", variant)
        assert r.returncode != 0 and "inherited" in r.stderr, (r.returncode, r.stderr[-300:])
        assert table.read_text(encoding="utf-8") == before, "the variant re-measured the parent's table"
        assert run("check", root).returncode in (0, 1)
    case("calibrate glyphs: a variant never writes the table it inherits", inherited_table)

    def not_loaded():
        root = root_with(name="unloaded")
        with canned(glyphs_measured(loaded=False)):
            r = run("calibrate", "glyphs", root)
        assert r.returncode == 2 and "did not load" in r.stderr, (r.returncode, r.stderr)
        assert not (root / "glyphs-source-sans-3.json").exists(), "a failed measurement wrote a table"
    case("calibrate glyphs: a face that did not load exits 2 and writes nothing", not_loaded)

    def no_chrome():
        root = root_with(name="nochrome")
        before = os.environ.get("CHROME")
        os.environ["CHROME"] = str(work / "no-such-browser")
        try:
            r = run("calibrate", "glyphs", root)
        finally:
            if before is None:
                os.environ.pop("CHROME")
            else:
                os.environ["CHROME"] = before
        assert r.returncode == 2 and "no Chrome at" in r.stderr, (r.returncode, r.stderr)
    case("calibrate: no Chrome at CHROME exits 2 and says so", no_chrome)

    def deck_of(root):
        project = root / f"{STEM}-admiral-deck" / "project"
        order = json.loads((project / "deck.json").read_text(encoding="utf-8"))["order"]
        return lambda cfg: {sid: (project / "slides" / f"{sid}.html").read_text(encoding="utf-8") for sid in order}

    def agrees():
        measure = layout_measured()
        measure.deck = deck_of(PASSING)
        with canned(measure):
            r = run("calibrate", "render", PASSING)
        assert r.returncode == 0 and "largest column difference: 0.0px" in r.stdout, r.stdout + r.stderr
        assert "differs" not in r.stdout, r.stdout
    case("calibrate render: Chrome agreeing with the estimate exits 0", agrees)

    def differs():
        measure = layout_measured(off_by=1)
        measure.deck = deck_of(PASSING)
        with canned(measure):
            r = run("calibrate", "render", PASSING)
        assert r.returncode == 1 and "money" in r.stdout and "<-- differs" in r.stdout, r.stdout + r.stderr
    case("calibrate render: a line count Chrome sets differently exits 1 and names the slide", differs)

    def shots():
        measure = layout_measured()
        measure.deck = deck_of(PASSING)
        with canned(measure):
            r = run("calibrate", "render", PASSING, "--shots", work / "shots")
        want = sorted(str(work / "shots" / f"{STEM}-{sid}.png") for sid in measure.deck(None))
        assert r.returncode == 0 and sorted(measure.shots) == want, (r.returncode, measure.shots)
    case("calibrate render --shots: one PNG per slide, named <stem>-<slide>", shots)

    def nothing_to_lay_out():
        root = work / "nodeck"
        root.mkdir()
        shutil.copy(PASSING / f"{STEM}.md", root)
        shutil.copy(FIXTURES / "pitch.json", root)
        with canned(layout_measured()):
            r = run("calibrate", "render", root)
        assert r.returncode == 2 and "no admiral deck" in r.stderr, (r.returncode, r.stdout, r.stderr)
    case("calibrate render: a root with no admiral deck exits 2, never a vacuous pass", nothing_to_lay_out)


# ------------------------------------------------------------------------------------------------
# document: the deck fence, `pitch memo`, the captain review, `pitch renders` (renders S3)
# ------------------------------------------------------------------------------------------------

def page_of(text, scratch, name="doc"):
    """(page, unplaced) for a Markdown text, written beside the review root's config."""
    root = scratch / f"conv-{name}"
    root.mkdir(exist_ok=True)
    shutil.copy(REVIEW / "pitch.json", root)
    (root / f"{name}.md").write_text(text, encoding="utf-8")
    return pl.memo_page(root / f"{name}.md", pl.Config.load(root / "pitch.json"))


def main_of(page):
    return page[page.index("<main>") + 7:page.index("</main>")]


def review_copy(work, name):
    root = work / name
    shutil.copytree(REVIEW, root)
    return root, root / f"{REVIEW_STEM}.md"


def edit_text(path, old, new):
    text = path.read_text(encoding="utf-8")
    assert old in text, f"{old!r} not in {path.name}"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def group_document(scratch):
    print("document — the deck fence, pitch memo, the captain review, pitch renders")
    work = scratch / "document"
    work.mkdir()
    doc = REVIEW / f"{REVIEW_STEM}.md"
    deck = REVIEW / f"{REVIEW_STEM}-admiral-deck"

    # --- the deck fence ---------------------------------------------------------------------------
    def fence_matches():
        for target in (doc, deck):
            r = run("build", target, "--check")
            assert r.returncode == 0 and "5 slides match" in r.stdout, (target.name, r.stdout, r.stderr)
        assert not (deck / "slides.json").exists(), "the review root's deck has a content file beside its fence"
    case("build --check: the review's deck matches its fence, by document or by deck", fence_matches)

    def body_cut():
        cfg = pl.find_config(REVIEW)
        body, whole = pl.document_body(doc, cfg), doc.read_text(encoding="utf-8")
        assert body.count("\n") == whole.count("\n"), "the cut changed the line count"
        assert "The Thursday crew can start" in whole and "The Thursday crew can start" not in body
        assert "18:00" in body, "the cut took a fence that is not the deck's"
    case("the number and pin reads see the body: the deck fence cut, other fences kept, lines kept", body_cut)

    def both_sources():
        root, md = review_copy(work, "both")
        shutil.copy(PASSING / f"{STEM}-admiral-deck" / "slides.json", root / f"{REVIEW_STEM}-admiral-deck")
        r = run("build", md)
        assert r.returncode == 1 and "two sources" in r.stderr and "keep the fence" in r.stderr, (r.returncode, r.stderr)
        assert "deck.generator-drift" in rules(pl.check_root(root, pl.find_config(root)))
    case("build: a fence and a slides.json both is refused, exit 1; check calls it drift", both_sources)

    def two_fences():
        root, md = review_copy(work, "twofences")
        md.write_text(md.read_text(encoding="utf-8") + '\n```deck\n[]\n```\n', encoding="utf-8")
        r = run("build", md)
        assert r.returncode == 1 and "2 deck fences" in r.stderr, (r.returncode, r.stderr)
    case("build: two deck fences are refused, naming their lines", two_fences)

    def bad_fence():
        root, md = review_copy(work, "badfence")
        edit_text(md, '"id": "cover",', '"id": "cover"')
        r = run("build", md)
        assert r.returncode == 1 and "is not JSON" in r.stderr and "Traceback" not in r.stderr, (r.returncode, r.stderr)
        edit_text(md, '"id": "cover"', '"name": "cover",')
        r = run("build", md)
        assert r.returncode == 1 and "each with an id" in r.stderr, (r.returncode, r.stderr)
    case("build: a fence that is not JSON, or not slides, is refused with its reason, never a traceback", bad_fence)

    def duplicate_ids():
        root, md = review_copy(work, "dupids")
        edit_text(md, '"id": "crew"', '"id": "queue"')
        r = run("build", md)
        assert r.returncode == 1 and "used twice: ['queue']" in r.stderr, (r.returncode, r.stderr)
    case("build: a slide id used twice is refused; its file would overwrite the first", duplicate_ids)

    def method_table():
        text = (HERE.parent / "skills" / "pitch" / "method.md").read_text(encoding="utf-8")
        table = text[text.index("## 5. The checks, by rule id"):text.index("**The markup grammar.**")]
        listed = re.findall(r"^\| `([a-z.-]+)` \|", table, re.M)
        assert sorted(listed) == sorted(pl.RULES), (sorted(set(pl.RULES) - set(listed)), sorted(set(listed) - set(pl.RULES)))
    case("method.md's table names every rule id in RULES, and no other", method_table)

    def first_build():
        root, md = review_copy(work, "first")
        shutil.rmtree(root / f"{REVIEW_STEM}-admiral-deck")
        assert "deck.generator-drift" in rules(pl.check_root(root, pl.find_config(root)))
        r = run("build", md, "--check")
        assert r.returncode == 1 and "not built yet" in r.stderr and not (root / f"{REVIEW_STEM}-admiral-deck").exists()
        r = run("build", md)
        built = root / f"{REVIEW_STEM}-admiral-deck" / "project"
        assert r.returncode == 0 and (built / "deck.json").exists(), (r.stdout, r.stderr)
        assert json.loads((built / "deck.json").read_text()) == json.loads((deck / "project" / "deck.json").read_text())
        assert not pl.check_root(root, pl.find_config(root))
        (built / "deck.json").write_text('{"v": 4, "title": "Mine", "order": ["cover", "queue", "crew", "money", "close"]}')
        run("build", md)
        assert json.loads((built / "deck.json").read_text())["title"] == "Mine", "a second build rewrote deck.json"
    case("build: a fence with no deck makes the folder and a first deck.json, once; check calls the unbuilt fence drift", first_build)

    def first_refused():
        root, md = review_copy(work, "firstrefused")
        shutil.rmtree(root / f"{REVIEW_STEM}-admiral-deck")
        edit_text(md, '"The café needs a second night"', '"The café needs a second night"')
        r = run("build", md)
        assert r.returncode == 1 and "refused" in r.stderr, (r.returncode, r.stderr)
        assert not (root / f"{REVIEW_STEM}-admiral-deck").exists(), "a refused first build left a folder behind"
    case("build: a refused first build writes nothing, not even the folder", first_refused)

    def fence_edited():
        root, md = review_copy(work, "fenceedit")
        edit_text(md, '"5 fixers ready for Thursdays"', '"5 fixers ready on Thursdays"')
        assert rules(pl.check_root(root, pl.find_config(root))) == {"deck.generator-drift"}
    case("a fence edited without a rebuild is drift: the slides no longer say what it says", fence_edited)

    def nested_fence():
        cfg = pl.find_config(REVIEW)
        text = "# T\n\n````markdown\n```deck\n[]\n```\n````\n"
        assert pl.deck_fences(text, cfg) == [], "a deck fence quoted inside another fence was read as the deck"
        assert pl.deck_fences("# T\n\n~~~deck\n[1]\n~~~\n", cfg) == [(3, "[1]")]
    case("a ```deck quoted inside a longer fence is not the deck; ~~~deck is", nested_fence)

    # --- pitch memo: the converter ----------------------------------------------------------------
    def memo_matches():
        r = run("memo", doc, "--check")
        assert r.returncode == 0 and "matches" in r.stdout, (r.returncode, r.stdout, r.stderr)
    case("memo --check: the review's page is what pitch memo writes", memo_matches)

    def memo_writes():
        root, md = review_copy(work, "memowrite")
        page = root / f"{REVIEW_STEM}-memo.html"
        page.unlink()
        r = run("memo", md)
        assert r.returncode == 0 and page.read_text(encoding="utf-8") == (REVIEW / page.name).read_text(encoding="utf-8")
        edit_text(md, "the cheapest way", "the simplest way")
        assert run("memo", md, "--check").returncode == 1
        assert run("memo", md).returncode == 0 and "simplest" in page.read_text(encoding="utf-8")
    case("memo: writes the page; a corrected document makes --check exit 1 until it runs again", memo_writes)

    def hand_written():
        root = work / "handmemo"
        shutil.copytree(PASSING, root)
        shutil.copy(FIXTURES / "pitch.json", root)
        page = root / f"{STEM}-memo.html"
        before = page.read_text(encoding="utf-8")
        r = run("memo", root / f"{STEM}.md")
        assert r.returncode == 1 and "--replace" in r.stderr and page.read_text(encoding="utf-8") == before, r.stderr
        r = run("memo", root / f"{STEM}.md", "--replace")
        assert r.returncode == 0 and pl.MEMO_MARK in page.read_text(encoding="utf-8")
    case("memo: a hand-written page is overwritten only with --replace", hand_written)

    def unplaced():
        shapes = {
            "raw HTML": ("<div>boxed</div>", "raw HTML block"),
            "image": ("See ![the hall](hall.png) here.", "an image"),
            "diagram": ("```dot\ndigraph { A -> B }\n```", "a dot fence"),
            "indented code": ("    code", "indented code"),
            "setext": ("A heading\n=========", "underlined"),
            "setext dashes": ("A heading\n---", "underlined"),
            "reference link": ("See [notes][n].\n\n[n]: /srv/notes/x.md", "reference-style link"),
            "after a comment": ("<!-- note --> Important sentence.", "after a comment"),
            "edgeless table": ("a | b\n--- | ---\n1 | 2", "do not start with |"),
            "heading image": ("## ![x](x.png) Title", "an image in a heading"),
            "header image": ("| ![x](x.png) |\n| --- |\n| a |", "an image in a table"),
            "table image": ("| a |\n| --- |\n| ![x](x.png) |", "an image in a table"),
        }
        for what, (block, words) in shapes.items():
            page, found = page_of(f"# Title\n\nA line.\n\n{block}\n\nAfter.\n", scratch, what.replace(" ", "-"))
            line = 7 if what == "table image" else 5      # a table's image is named by its row
            assert page is None and found and found[0][0] == line and words in found[0][1], (what, found)
        page, found = page_of("No title here.\n", scratch, "untitled")
        assert page is None and "no `# ` title" in found[0][1], found
    case("memo: raw HTML, an image, a diagram, indented code, a setext heading (= or -), a reference link, "
         "text after a comment, no title: each a finding by line", unplaced)

    def svg_memo():
        if pl._figure_keel() is None:
            print("  skip SVG memo integration: keel is not installed")
            return
        root, md = review_copy(work, "svg-memo")
        folder = md.with_suffix(""); folder.mkdir()
        svg = folder / "flow.svg"
        svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 60">'
                       '<rect width="120" height="60" fill="#fff"/></svg>', encoding="utf-8")
        base = md.read_text(encoding="utf-8")
        md.write_text(base + f'\n![Flow & "caption" <text>]({md.stem}/flow.svg)\n', encoding="utf-8")
        result = run("memo", md)
        assert result.returncode == 0, (result.stdout, result.stderr)
        page = md.with_name(md.stem + "-memo.html")
        text = page.read_text(encoding="utf-8")
        assert text.count('<figure class="fig">') == 1, text
        assert '<figcaption>Flow &amp; "caption" &lt;text&gt;</figcaption>' in text
        assert 'alt="Flow &amp; &quot;caption&quot; &lt;text&gt;"' in text
        assert '<img src="data:image/svg+xml;base64,' in text
        assert not pl.check_memo(page, pl.find_config(root), md), pl.check_memo(page, pl.find_config(root), md)
        assert run("memo", md, "--check").returncode == 0
        assert "max-width: 100%" in text and str(root) not in text
        for tag in ("script", "iframe", "link"):
            page.write_text(text.replace('<img src="data:', f'<{tag} src="data:'), encoding="utf-8")
            assert "captain.allowlist" in rules(pl.check_memo(page, pl.find_config(root))), tag
        page.write_text(text.replace("data:image/svg+xml;base64,", "data:image/png;base64,"), encoding="utf-8")
        assert "captain.allowlist" in rules(pl.check_memo(page, pl.find_config(root)))
        page.write_text(text.replace('<img src=', '<img onerror="fetch(1)" src='), encoding="utf-8")
        assert "captain.allowlist" in rules(pl.check_memo(page, pl.find_config(root))), "a handler beside alt is still code"
        for caption in ("WebSocket handshake", "How fetch() reaches the API", "The import() graph"):
            md.write_text(base + f"\n![{caption}]({md.stem}/flow.svg)\n", encoding="utf-8")
            assert run("memo", md).returncode == 0, caption
            found = pl.check_memo(page, pl.find_config(root), md)
            assert not found, ("a caption naming an API is prose, not a call", caption, found)
    case("memo: a local SVG image line yields one captioned data image and passes its own checker", svg_memo)

    def hostile_svg():
        if pl._figure_keel() is None:
            print("  skip SVG sanitizer integration: keel is not installed")
            return
        root, md = review_copy(work, "hostile-svg")
        folder = md.with_suffix(""); folder.mkdir()
        (folder / "bad.svg").write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)">'
            '<script>alert(1)</script><SCRIPT>alert(2)</SCRIPT>'
            '<foreignObject><div>breakout</div></foreignObject>'
            '<style>@import "https://example.com/a.css";</style>'
            '<image href="https://example.com/x.png"/><rect width="10" height="10"/></svg>', encoding="utf-8")
        md.write_text(md.read_text(encoding="utf-8") + f"\n![Safe]({md.stem}/bad.svg)\n", encoding="utf-8")
        result = run("memo", md)
        assert result.returncode == 0, (result.stdout, result.stderr)
        text = md.with_name(md.stem + "-memo.html").read_text(encoding="utf-8")
        raw = base64.b64decode(re.search(r'data:image/svg\+xml;base64,([^"]+)', text).group(1)).decode()
        for bad in ("script", "onload", "foreignObject", "@import", "https://", "breakout"):
            assert bad.lower() not in raw.lower(), raw
        assert "rect" in raw, raw
    case("memo: keel sanitizes a hostile SVG before the data image is written", hostile_svg)

    def refused_figures():
        if pl._figure_keel() is None:
            print("  skip SVG reader integration: keel is not installed")
            return
        root, md = review_copy(work, "refused-figures")
        folder = md.with_suffix(""); folder.mkdir()
        safe = '<svg xmlns="http://www.w3.org/2000/svg"/>'
        (root / "outside.svg").write_text(safe, encoding="utf-8")
        (folder / "link.svg").symlink_to(root / "outside.svg")
        (folder / "broken.svg").write_text("<svg", encoding="utf-8")
        (folder / "entity.svg").write_text('<!DOCTYPE svg><svg xmlns="http://www.w3.org/2000/svg"/>', encoding="utf-8")
        (folder / "large.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"><!--' + "x" * (4 * 1024 * 1024)
                                          + '--></svg>', encoding="utf-8")
        for target in ("https://example.com/flow.svg", "//example.com/flow.svg", "flow.png", "../outside.svg",
                       f"{md.stem}/missing.svg", f"{md.stem}/link.svg", f"{md.stem}/broken.svg",
                       f"{md.stem}/entity.svg", f"{md.stem}/large.svg", f"{md.stem}/\x00.svg"):
            md.write_text(f"# T\n\n![X]({target})\n", encoding="utf-8")
            page, found = pl.memo_page(md, pl.find_config(root))
            assert page is None and found[0][0] == 3 and "an image" in found[0][1], (target, found)
            why = {"../outside.svg": "outside", f"{md.stem}/link.svg": "outside", f"{md.stem}/large.svg": "over 4 MB"}
            assert why.get(target, "") in found[0][1], ("the reason names the rule", target, found)
        (folder / "flow.svg").write_text(safe, encoding="utf-8")
        flow = f"{md.stem}/flow.svg"
        md.write_text(f"# T\n\n![X]({flow})\n", encoding="utf-8")
        assert pl.memo_page(md, pl.find_config(root))[0] is not None, "the control places"
        for block in (f"Before ![X]({flow})", f"![X]({flow}) after", f"![X]({flow})\ncontinued",
                      f"## ![X]({flow})", f"| X |\n| --- |\n| ![X]({flow}) |"):
            md.write_text(f"# T\n\n{block}\n", encoding="utf-8")
            page, found = pl.memo_page(md, pl.find_config(root))
            assert page is None and any("image" in why for _, why in found), (block, found)
    case("memo: remote, raster, mixed, outside, linked, invalid and oversized SVG images stay unplaced", refused_figures)

    def mermaid_memo():
        k = pl._figure_keel()
        if k is None:
            print("  skip Mermaid memo integration: keel is not installed")
            return
        diagram = "flowchart LR\nA --> B"
        pair = ('<svg xmlns="http://www.w3.org/2000/svg"><text>Light</text></svg>',
                '<svg xmlns="http://www.w3.org/2000/svg"><text>Dark</text></svg>')
        text = f"# T\n\n```mermaid\n{diagram}\n```\n\n> ~~~mermaid\n> {diagram.replace(chr(10), chr(10) + '> ')}\n> ~~~\n"
        with patch.object(pl, "_figure_keel", return_value=k), patch.object(k, "mermaid_svgs", return_value=({diagram: pair}, 0)) as draw:
            page, found = page_of(text, scratch, "mermaid")
        assert not found, found
        assert draw.call_count == 1 and draw.call_args.args[0] == [diagram, diagram], draw.call_args
        assert page.count('<figure class="fig mmd" data-src="%s">' % pl.mmd_key(diagram)) == 2, page
        assert page.count('data:image/svg+xml;base64,') == 4
        assert '.fig.mmd .dk { display: none; }' in page and '<script' not in page
        with patch.object(pl, "_figure_keel", return_value=k), patch.object(k, "mermaid_svgs", return_value=({}, 1)):
            page, found = page_of(text, scratch, "mermaid-unavailable")
        assert page is None and [n for n, _ in found] == [3, 8], found
        # Written where keel draws, checked where it cannot or draws other bytes: the drift check never draws.
        root = scratch / "conv-mermaid"
        md, saved = root / "mermaid.md", root / "mermaid-memo.html"
        cfg = pl.Config.load(root / "pitch.json")
        with patch.object(pl, "_figure_keel", return_value=k), patch.object(k, "mermaid_svgs", return_value=({diagram: pair}, 0)):
            page, _ = pl.memo_page(md, cfg)
        saved.write_text(page, encoding="utf-8")
        other = tuple(svg.replace("Light", "Other").replace("Dark", "Other") for svg in pair)
        for answer in (({}, 1), ({diagram: other}, 0)):
            with patch.object(pl, "_figure_keel", return_value=k), patch.object(k, "mermaid_svgs", return_value=answer) as draw:
                found = pl.memo_drift(md, saved, cfg)
            assert found == [] and draw.call_count == 0, ("the drift check compares drawn figures as masks", answer, found)
        with patch.object(pl, "_figure_keel", return_value=k), patch.object(k, "mermaid_svgs", return_value=({}, 1)) as draw:
            result = run("memo", md, "--check")
        assert result.returncode == 0 and draw.call_count == 0, ("memo --check never draws either", result.stdout, result.stderr)
        for edit in ("<p>gone</p><figure", '<figure onmouseover="x()"', '<figure class="fig mmd" title="x"'):
            saved.write_text(page.replace('<figure class="fig mmd"', edit, 1), encoding="utf-8")
            assert rules(pl.memo_drift(md, saved, cfg)) == {"captain.generator-drift"}, ("a hand edit at a figure drifts", edit)
        saved.write_text(page.replace("<img class=\"dk\"", "<script>x()</script><img class=\"dk\"", 1), encoding="utf-8")
        assert rules(pl.memo_drift(md, saved, cfg)) == {"captain.generator-drift"}, "a hand edit inside a figure drifts"
        md.write_text(text.replace("A --> B", "A --> Z", 1), encoding="utf-8")
        saved.write_text(page, encoding="utf-8")
        with patch.object(pl, "_figure_keel", return_value=k), patch.object(k, "mermaid_svgs", return_value=({}, 1)) as draw:
            assert rules(pl.memo_drift(md, saved, cfg)) == {"captain.generator-drift"}, "a fence edited in place drifts"
            assert run("memo", md, "--check").returncode != 0, "memo --check sees the edited fence too"
        assert draw.call_count == 0
        md.write_text(text, encoding="utf-8")
        md.write_text(text.split("\n> ~~~mermaid")[0], encoding="utf-8")
        saved.write_text(page, encoding="utf-8")
        assert rules(pl.memo_drift(md, saved, cfg)) == {"captain.generator-drift"}, "a fence removed from the doc still drifts"
    case("memo: Mermaid uses keel's batch drawing in both themes; unavailable drawing stays unplaced by line", mermaid_memo)

    def absent_keel():
        with patch.object(pl, "_figure_keel", return_value=None):
            page, found = page_of("# T\n\n![X](doc/x.svg)\n", scratch, "no-keel")
            assert page is None and "keel is not installed" in found[0][1], found
            page, found = page_of("# T\n\n```mermaid\nA --> B\n```\n", scratch, "no-keel-mermaid")
            assert page is None and "a mermaid fence" in found[0][1], found
            page, found = page_of("# T\n\nPlain words.\n", scratch, "no-keel-prose")
            assert page and not found, found
    case("memo: without the keel peer, figures stay unplaced and prose still renders", absent_keel)

    def hostile():
        md = ('# T\n\nSee <https://x.example/"onmouseover="alert(1)> now.\n\n'
              '[a](https://x.example/`"onclick=alert(1)//`)\n\n<https://x.example/start> leads the line.\n\n'
              'A stray \x00 byte, and x&not y.\n')
        page, found = page_of(md, scratch, "hostile")
        assert not found, found
        body = main_of(page)
        assert not re.search(r"\son\w+\s*=", body), body
        for want in ('<a href="https://x.example/start">', "x&amp;not y", "\ufffd"):
            assert want in body, (want, body)
        page, found = page_of("# T\n\n[w](https://x.example/wiki/Foo_(bar)) and `fetch(url)` in prose.\n", scratch, "parens")
        assert not found and '<a href="https://x.example/wiki/Foo_(bar)">w</a>' in page, page
        root = scratch / "conv-parens"
        (root / "parens-memo.html").write_text(page, encoding="utf-8")
        cfg = pl.Config.load(root / "pitch.json")
        assert not pl.check_memo(root / "parens-memo.html", cfg, root / "parens.md"), "a prose fetch( is no network call"
        cfg.captain["min_font_px"] = 20
        page, _ = pl.memo_page(root / "parens.md", cfg)
        (root / "parens-memo.html").write_text(page, encoding="utf-8")
        assert not pl.captain_floor(root / "parens-memo.html", cfg), "a raised floor fails the page memo wrote"
    case("memo: no attribute injected through an autolink or a link's code span; a NUL or a bare & is harmless; "
         "a ) in a URL, a prose fetch( and a raised type floor", hostile)

    def refuses_cli():
        root, md = review_copy(work, "memorefuse")
        edit_text(md, "## The options", "<div>a box</div>\n\n## The options")
        page = root / f"{REVIEW_STEM}-memo.html"
        before = page.read_text(encoding="utf-8")
        r = run("memo", md)
        assert r.returncode == 1 and "captain.unplaced" in r.stdout and "nothing written" in r.stderr, (r.stdout, r.stderr)
        assert page.read_text(encoding="utf-8") == before
        r = run("memo", work / "nope.md")
        assert r.returncode == 2, r.returncode
        bare = work / "noconfig"
        bare.mkdir()
        (bare / "x.md").write_text("# X\n")
        r = run("memo", bare / "x.md")
        assert r.returncode == 2 and "pitch.json" in r.stderr, (r.returncode, r.stderr)
    case("memo: an unplaced block exits 1, nothing written; no document or no config exits 2", refuses_cli)

    def shapes():
        md = ("# A *title* with `code`\n\nPara **one**, __two__, _three_ and \\*four\\*; a & b, &amp; c < d.\n"
              "It wraps in\n2026. Still one paragraph.\n\n"
              "* star\n+ plus\n\n3. three\n4. four\n1) paren\n\n- tight\n- items\n\nBetween.\n\n- loose\n\n- items\n"
              "lazy line\n\n| a | b |\n| --- | --- |\n| `x|y` | c \\| d |\n\n"
              "[repo](docs/x.md) [disk](/srv/notes/x.md) [web](https://example.com/a?b=1&c=2) "
              "[mail](mailto:owner) <https://example.com/auto>\n\n"
              "A line <!-- hidden too --> goes on.\n\n<!-- hidden -->\n\n```deck\n[]\n```\n\n```text\n<b>kept</b>\n```\n\n***\n")
        page, found = page_of(md, scratch, "shapes")
        assert not found, found
        body = main_of(page)
        want = ['<h1>A <em>title</em> with <code>code</code></h1>', '<strong>one</strong>', '<strong>two</strong>',
                '<em>three</em>', '*four*', 'a &amp; b, &amp;amp; c &lt; d.', 'It wraps in\n2026. Still one paragraph.',
                '<ul>\n<li>star</li>\n</ul>\n<ul>\n<li>plus</li>\n</ul>', '<ol start="3">\n<li>three</li>\n<li>four</li>\n</ol>',
                '<ol>\n<li>paren</li>\n</ol>', '<li>tight</li>', '<li><p>loose</p></li>', '<p>items\nlazy line</p>',
                '<td><code>x|y</code></td><td>c | d</td>', 'repo disk', '<a href="https://example.com/a?b=1&amp;c=2">web</a>',
                '<a href="mailto:owner">mail</a>', '<a href="https://example.com/auto">', '<pre><code>&lt;b&gt;kept&lt;/b&gt;</code></pre>',
                '<hr>', '<title>A title with code</title>', 'A line  goes on.']
        missing = [w for w in want if w not in page]
        assert not missing, f"{missing}\n{body}"
        for gone in ("hidden", "docs/x.md", "/srv/notes", "deck"):
            assert gone not in body, f"{gone!r} reached the page"
    case("memo: every inline and block shape it places, a deck fence and a comment that never reach the page", shapes)

    def page_holds():
        page = REVIEW / f"{REVIEW_STEM}-memo.html"
        cfg = pl.find_config(REVIEW)
        assert not (pl.captain_floor(page, cfg) + pl.contract_problems(page, cfg)), "the generated page breaks a page rule"
        assert pl.MEMO_MARK in page.read_text(encoding="utf-8")
    case("memo: the page it writes holds the type floor and the page contract", page_holds)

    # --- the page contract ------------------------------------------------------------------------
    def contract_controls():
        cfg = pl.find_config(PASSING)
        base = (PASSING / f"{STEM}-memo.html").read_text(encoding="utf-8")

        def fired(text):
            p = work / "contract.html"
            p.write_text(text, encoding="utf-8")
            return rules(pl.contract_problems(p, cfg))
        assert fired(base) == set()
        assert fired(base.replace('"dark"]', "'dark']").replace('"light"]', "'light']")) == set(), "quotes"
        assert "captain.contract.dark-theme" in fired(base.replace(':root[data-theme="dark"]', '/* :root[data-theme="dark"] */ .x'))
        pinned = base.replace("</body>", '<script src="https://cdnjs.cloudflare.com/ajax/libs/d3/7.9.0/d3.min.js"></script></body>')
        assert fired(pinned) == set()
        assert fired(base.replace(".answer {", ".answer { background: url(https://fonts.gstatic.com/x.png);")) == set()
        assert "captain.contract.css-load" in fired(base.replace(".answer {", ".answer { background: url('data:image/png,AA');"))
    case("contract: either quote style passes; a commented-out block, a data: url() fail; a versioned script passes", contract_controls)

    # --- the captain review -----------------------------------------------------------------------
    def review_clean():
        r = run("review", doc)
        assert r.returncode == 0 and r.stdout.strip().endswith("0 finding(s)"), (r.stdout, r.stderr)
        bare = work / "reviewbare"
        bare.mkdir()
        shutil.copy(doc, bare)
        r = run("review", bare / doc.name)
        assert r.returncode == 0, ("review needs a config", r.stdout, r.stderr)
    case("review: the fixture is a captain review; review needs no pitch.json", review_clean)

    template = HERE.parent / "skills" / "captain" / "TEMPLATE.md"

    def template_is_not_one():
        r = run("review", template)
        assert r.returncode == 1 and "review.title" in r.stdout and "review.decisions" in r.stdout, r.stdout
        heads = [ln[3:].strip() for ln in template.read_text(encoding="utf-8").split("\n") if ln.startswith("## ")]
        assert tuple(heads) == pl.PLAN_SECTIONS, heads
        labels = re.findall(r"^\*\*(.+?):\*\*", template.read_text(encoding="utf-8"), re.M)
        assert [x for x in labels if pl.PLAN_LABEL.match(f"**{x}:**")] and all(
            any(x.startswith(part) for x in labels) for part in pl.PLAN_PARTS), labels
        steps = pl.plan_parts(pl._sections(pl.body_lines(template.read_text(encoding="utf-8")))[0]["The plan"])
        assert [h.lower() for h in steps[2]] == pl.PLAN_HEADER, steps[2]
    case("review: the template is not a review (its placeholders fail); its headings and plan parts are the check's", template_is_not_one)

    def variants(name, old, new, rule, words):
        def run_it():
            root, md = review_copy(work, f"rv-{name}")
            text = md.read_text(encoding="utf-8")
            assert old in text, old
            md.write_text(text.replace(old, new, 1), encoding="utf-8")
            got = pl.review_problems(md.read_text(encoding="utf-8"), md.name) if pl.is_review(md.read_text()) else None
            if rule is None:
                assert got == [], got
                return
            assert got and {r for r, _ in got} == {rule} and any(words in m for _, m in got), got
        return run_it
    title = "(captain review, 2026-02-02)"
    for name, old, new, rule, words in (
            ("executive", title, "(executive review, 2026-02-02)", None, ""),
            ("nodate", title, "(captain review)", "review.title", "ends `(captain review"),
            ("baddate", title, "(captain review, 2026-02-31)", "review.title", "ends `(captain review"),
            ("order", "## The options", "## Decisions-moved", "review.sections", "no `## The options`"),
            ("noriskline", "- **The one risk:** the visitors who never book", "- the visitors who never book",
             "review.options", "option 'C — Keep one session and book visits ahead'"),
            ("bestthree", "3. **B**", "- **B**", "review.options", "2 numbered items, want 3"),
            ("maybe", "Reversible: yes", "Reversible: maybe", "review.decisions", "is yes or no"),
            ("twoanswers", "  ➤ Answer:\n", "  ➤ Answer:\n\n  ➤ Answer:\n", "review.decisions", "2 `➤ Answer:` lines"),
            ("norecommend", "  ➤ Recommended: A", "  Recommended: A", "review.decisions", "0 `➤ Recommended:` lines"),
            ("noitem", "- **D1 — Open", "- Open", "review.decisions", "no D-item"),
            ("twice", "Open feedback goes below this line.",
             "- **D1 — Again?** A repeat.\n\n  Reversible: no\n\n  ➤ Recommended: no\n\n  ➤ Answer:\n\nOpen feedback goes below this line.",
             "review.decisions", "the id is used twice"),
            ("afterfeedback", "Open feedback goes below this line.",
             "Open feedback goes below this line.\n\n➤ Answer: a note in the feedback, not D1's", None, "")):
        case(f"review: {name}", variants(name, old, new, rule, words))

    def swapped():
        root, md = review_copy(work, "rv-swapped")
        text = md.read_text(encoding="utf-8")
        a, b = "## The answer", "## Where things stand"
        md.write_text(text.replace(a, "\x00").replace(b, a).replace("\x00", b), encoding="utf-8")
        got = pl.review_problems(md.read_text(encoding="utf-8"), md.name)
        assert {r for r, _ in got} == {"review.sections"} and "out of order" in got[0][1], got
    case("review: sections out of order", swapped)

    def not_a_review():
        root, md = review_copy(work, "rv-proposal")
        edit_text(md, "(captain review, 2026-02-02)", "(proposal, 2026-02-02)")
        r = run("review", md)
        assert r.returncode == 1 and "not a captain review" in r.stdout, r.stdout
        assert not {r for r in rules(pl.check_root(root, pl.find_config(root))) if r.startswith("review.")}
    case("review: another kind is no captain review: review says so, check holds it to nothing", not_a_review)

    # --- the sidecar and pitch renders ------------------------------------------------------------
    def stale_deck():
        root = work / "staledeck"
        shutil.copytree(PASSING, root)
        shutil.copy(FIXTURES / "pitch.json", root)
        shutil.rmtree(root / f"{STEM}-admiral-deck")
        cfg = pl.find_config(root)
        stale = [m for r, m in pl.check_sidecars(root, cfg, STEM) if r == "sidecar.stale"]
        assert len(stale) == 1 and "published.admiral_deck" in stale[0], stale
    case("sidecar.stale: a deck the sidecar records that is gone, in a one-document check too", stale_deck)

    def blob_assets():
        good = json.loads((PASSING / f"{STEM}.pitch.json").read_text(encoding="utf-8"))
        assert pl.sidecar_problems(dict(good, assets={"mark.svg": "/_blob/abc_123"}), f"{STEM}.md") == []
        assert pl.sidecar_problems(dict(good, assets={"mark.svg": "blob/abc"}), f"{STEM}.md")
    case("sidecar.shape: an asset recorded as the upload's /_blob/<id> passes; another relative path fails", blob_assets)

    def renders_verb():
        r = run("renders", PASSING / f"{STEM}.md")
        lines = r.stdout.strip().split("\n")
        assert r.returncode == 0 and lines[0].startswith("memo") and "memo-0001" in lines[0], r.stdout
        assert "not recorded by the sidecar" in lines[2], lines
        r = run("renders", PASSING / f"{STEM}.md", "--links")
        assert r.returncode == 0 and r.stdout.strip() == (
            "[memo](https://example.com/artifact/memo-0001) | [admiral deck](https://example.com/artifact/deck-0002)"), r.stdout
        r = run("renders", doc, "--links")
        assert r.returncode == 1 and r.stdout == "[memo](https://example.com/artifact/memo-0003)\n", (r.stdout, r.stderr)
        assert r.stderr.count("has no URL") == 2 and "commodore deck" in r.stderr, r.stderr
    case("renders: each render and its URL, the memo first; --links one line, exit 1 when one is unpublished", renders_verb)

    # --- the skills -------------------------------------------------------------------------------
    def skills_name_real_verbs():
        verbs = {"check", "build", "memo", "review", "renders", "publish", "calibrate"}
        for skill in ("pitch", "captain"):
            text = (HERE.parent / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")
            assert text.startswith(f"---\nname: {skill}\ndescription: "), skill
            named = set(re.findall(r"`pitch (\w+)", text))
            assert named and named <= verbs, (skill, named - verbs)
            for flag in set(re.findall(r"`pitch \w+[^`]*?(--[a-z]+)", text)):
                assert flag in pitch("--help").stdout + "".join(pitch(v, "--help").stdout for v in named), flag
    case("skills: /pitch and /captain name themselves, and every pitch verb and flag they name exists", skills_name_real_verbs)


# ------------------------------------------------------------------------------------------------
# plan: the plan-first template (renders-plan S1): the cutover, the plan's rules, its page, the form
# ------------------------------------------------------------------------------------------------

def plan_copy(work, name, src=PLAN, stem=PLAN_STEM):
    root = work / name
    shutil.copytree(src, root)
    return root, root / f"{stem}.md"


def set_config(root, section, data):
    path = root / "pitch.json"
    cfg = json.loads(path.read_text(encoding="utf-8"))
    cfg.setdefault(section, {}).update(data)
    path.write_text(json.dumps(cfg, indent=1) + "\n", encoding="utf-8")


def group_plan(scratch):
    print("plan — the plan-first template: the cutover, the plan's rules, its page, the answer form")
    work = scratch / "plan"
    work.mkdir()
    findings = lambda root: rules(pl.check_root(root, pl.find_config(root)))   # noqa: E731

    # --- the cutover (R1, R4) ---------------------------------------------------------------------
    def before_quiet():
        root, _ = review_copy(work, "cut-before")
        set_config(root, "review", {"plan_from": "2026-02-03"})
        assert findings(root) == set(), findings(root)
        assert pl.DEFAULTS["review"]["plan_from"] > "2026-02-02"      # the fixture is older than the default too
    case("cutover: a review dated before review.plan_from, in the older template, checks as it did", before_quiet)

    def after_refused():
        root, _ = review_copy(work, "cut-on")
        set_config(root, "review", {"plan_from": "2026-02-02"})
        got = pl.check_root(root, pl.find_config(root))
        assert rules(got) == {"plan.block", "review.sections"}, sorted(got)
        assert any("no `## The plan`" in m for r, m in got if r == "plan.block"), got
        assert any("no `## Why not another way`" in m for r, m in got if r == "review.sections"), got
    case("cutover: a review dated on review.plan_from with no plan is refused: plan.block, and its sections", after_refused)

    def late_default():
        root, md = review_copy(work, "cut-late")
        edit_text(md, "(captain review, 2026-02-02)", "(captain review, 2099-02-02)")
        got = pl.review_problems(md.read_text(encoding="utf-8"), md.name)
        assert "plan.block" in rules(got), got
        r = run("review", md)
        assert r.returncode == 1 and "plan.block" in r.stdout, r.stdout
    case("cutover: with no config, the default cutover refuses a later review with no plan", late_default)

    def undated_plan():
        for name, new in (("nodate", "(captain review)"), ("baddate", "(captain review, 2026-02-31)")):
            root, md = plan_copy(work, f"plan-{name}")
            edit_text(md, "(captain review, 2026-03-02)", new)
            got = pl.review_problems(md.read_text(encoding="utf-8"), md.name, pl.find_config(root).plan_from)
            assert rules(got) == {"review.title"}, (name, got)
    case("cutover: a plan whose title date does not read gets review.title alone, never today's date", undated_plan)

    def plan_any_date():
        _, md = plan_copy(work, "plan-old")
        edit_text(md, "(captain review, 2026-03-02)", "(captain review, 2020-03-02)")
        text = md.read_text(encoding="utf-8")
        assert pl.plan_first(text) and pl.review_problems(text, md.name) == []
    case("cutover: a review holding `## The plan` is plan first at any date", plan_any_date)

    def bad_cutover():
        for bad in ("soon", "2026-13-01", 20261120, None):
            try:
                pl.Config({"review": {"plan_from": bad}})
            except pl.ConfigError as e:
                assert "review.plan_from" in str(e), e
            else:
                raise AssertionError(f"plan_from {bad!r} read")
        assert pl.Config({}).plan_from.isoformat() == pl.DEFAULTS["review"]["plan_from"]
    case("cutover: a review.plan_from that is no yyyy-mm-dd date is refused, never read as no cutover", bad_cutover)

    # --- the decks carry the plan (renders-plan S2, R8) --------------------------------------------
    def plan_fence(md):
        text = md.read_text(encoding="utf-8")
        a, b = text.index("```deck\n") + len("```deck\n"), text.rindex("```")
        return text, json.loads(text[a:b])

    def carried(md):
        text, slides = plan_fence(md)
        kinds = ["admiral"] + (["commodore"] if any(x.get("detail") or x.get("links") for x in slides) else [])
        return pl.plan_carried(text, md.name, slides, kinds)

    def anchors():
        _, md = plan_copy(work, "anchors")
        got = pl.plan_anchors(md.read_text(encoding="utf-8"))
        assert [(w, t) for w, _, t in got] == [("the total", "$3.6K"), ("the first step's date", "14 March"),
                                              ("the date to answer by", "9 March"), ("the date we will know by", "27 April")], got
        assert carried(md) == []
    case("plan.carried: the plan's four anchors, and its own deck shows each", anchors)

    def anchors_as_pins():
        root, _ = plan_copy(work, "anchors-pins")
        set_config(root, "claims", {"admiral_must_appear": {}})
        assert findings(root) == set(), findings(root)
        root, md = review_copy(work, "anchors-no-plan")
        set_config(root, "claims", {"admiral_must_appear": {}})
        assert "claims.table" in findings(root), findings(root)
    case("plan.carried: a plan's anchors stand as its deck's pins; a deck with no plan still owes its entry", anchors_as_pins)

    def odd_dates():
        for name, old, new in (("need-mf", "a yes by 9 March", "a yes by March 9"),
                               ("need-ord", "a yes by 9 March", "a yes by the 9th of March"),
                               ("know-mf", "**We will know by 27 April:**", "**We will know by April 27:**")):
            _, md = plan_copy(work, f"odd-{name}")
            edit_text(md, old, new)
            got = pl.review_problems(md.read_text(encoding="utf-8"), md.name)
            said = [m for r, m in got if r == "plan.dated"]
            assert any("write the day first" in m for m in said), (name, got)
            assert not any("names no date" in m for m in said), (name, got)
    case("plan.dated: a month-first or ordinal date in the need or the know label is refused, never read as another anchor", odd_dates)

    def dash_owner():
        _, md = plan_copy(work, "dash-owner")
        edit_text(md, "| 1. Two of you and the Saturday volunteers tag the 140 most-borrowed tools |", "| - |")
        text = md.read_text(encoding="utf-8")
        _, steps, _ = pl.plan_parts(pl.body_lines(text))
        assert len(steps) == 4 and steps[0][0] == "-", steps
    case("plan.block: a step whose first cell is `-` is a step, not the table's separator", dash_owner)

    def other_fence_states():
        _, md = plan_copy(work, "other-fence")
        edit_text(md, "**Not in this plan:**", "```text\nlast year's run cost $7.7K\n```\n\n**Not in this plan:**")
        text, slides = plan_fence(md)
        slides = slides + [{"id": "extra", "headline": "Last year's run cost $7.7K", "statements": []}]
        got = pl.plan_carried(text, md.name, slides, ["admiral"])
        assert not any("$7.7K" in m for _, m in got), got
    case("plan.carried: a figure stated in another fence of the body is stated; only the deck fence is blanked", other_fence_states)

    def fenced_feedback_line():
        _, md = plan_copy(work, "fenced-feedback")
        edit_text(md, "## Where things stand", "```text\nOpen feedback from the 2025 run: none\n```\n\n## Where things stand")
        text, slides = plan_fence(md)
        assert pl.plan_carried(text, md.name, slides, ["admiral"]) == []
        _, md = plan_copy(work, "comment-figure")
        edit_text(md, "**Not in this plan:**", "<!-- " + "x" * 500 + " $7.7K -->\n\n**Not in this plan:**")
        text, slides = plan_fence(md)
        slides = slides + [{"id": "extra", "headline": "Last year's run cost $7.7K", "statements": []}]
        assert any("$7.7K" in m for _, m in pl.plan_carried(text, md.name, slides, ["admiral"]))
    case("plan.carried: an `Open feedback` line inside another fence is no cut; a comment of any length states nothing", fenced_feedback_line)

    def fix_round_s3():
        # the build fix round (2026-11-23): a wrapped line that only opens with `Open feedback` is prose, no cut
        _, md = plan_copy(work, "feedback-prose")
        edit_text(md, "- 14 tools are unaccounted for", "Open feedback folder on the shared drive.\n\n- 14 tools are unaccounted for")
        text, slides = plan_fence(md)
        assert pl.plan_carried(text, md.name, slides, ["admiral"]) == []
        # `+` bullets are other ways, as the page lists them
        _, md = plan_copy(work, "plus-bullets")
        text = md.read_text(encoding="utf-8")
        md.write_text(text.replace("\n- **Change nothing:**", "\n+ **Change nothing:**")
                      .replace("\n- **Subscribe", "\n+ **Subscribe").replace("\n- **Keep the ledger", "\n+ **Keep the ledger"),
                      encoding="utf-8")
        got = pl.review_problems(md.read_text(encoding="utf-8"), md.name)
        assert not [m for r, m in got if r == "review.options"], got
        # a spaced hyphen sets a Cost cell's parts apart from their total, as a dash does
        assert pl._step_money([["a", "b", "c", "$2.4K - $1.8K page, $0.6K tablet"]]) == {"$": 2400.0}
        # every marker keel reads ends the body: feedback below it states nothing a slide may show
        for marker in ("Open feedback goes below this line.", "Open feedback:", "Open feedback", "## Open feedback",
                       "**Open feedback.** Anything else goes here."):
            _, md = plan_copy(work, "feedback-marker")
            edit_text(md, "Open feedback goes below this line.", f"{marker}\n\nCould it be $4.2K instead?")
            text, slides = plan_fence(md)
            slides = slides + [{"id": "extra", "headline": "It could cost $4.2K", "statements": []}]
            got = pl.plan_carried(text, md.name, slides, ["admiral"])
            assert any("$4.2K" in m for _, m in got), (marker, got)
            shutil.rmtree(md.parent)
        # a range in the body states both its ends
        got = pl.plan_figures("Two years ago it cost $1.3–1.7K; a pilot runs 6–20 June, and $1,300-$1,700 more.", loose=True)
        for key in (("$", 1300.0), ("$", 1700.0), (6, "June"), (20, "June")):
            assert key in got, (key, got)
        # the fix round (2026-11-24): a money range with a bare second end states both ends (the capped review's reading,
        # D3's bound; its other edges are issue [renders-s2-edges])
        got = pl.plan_figures("Software runs $1,200–1,500 a year, $20–30 a month.", loose=True)
        for key in (("$", 1200.0), ("$", 1500.0), ("$", 20.0), ("$", 30.0)):
            assert key in got, (key, got)
        # a marker-shaped line above the decisions is no cut; a paraphrased `… below` lead after them is one
        _, md = plan_copy(work, "feedback-above")
        edit_text(md, "## Where things stand", "Open feedback: none came back from January's members' meeting.\n\n## Where things stand")
        text, slides = plan_fence(md)
        assert pl.plan_carried(text, md.name, slides, ["admiral"]) == []
        _, md = plan_copy(work, "feedback-paraphrase")
        edit_text(md, "Open feedback goes below this line.", "Open feedback (anything the decisions miss) goes below.\n\nCould it be $4.2K?")
        text, slides = plan_fence(md)
        slides = slides + [{"id": "extra", "headline": "It could cost $4.2K", "statements": []}]
        assert any("$4.2K" in m for _, m in pl.plan_carried(text, md.name, slides, ["admiral"]))
        # with no D-item, a paraphrased lead is prose (keel reads no such marker)
        _, md = plan_copy(work, "feedback-no-items")
        edit_text(md, "- **D1 — ", "- **Choice 1 — ")
        edit_text(md, "## Where things stand", "Open feedback from members is summarised below.\n\n## Where things stand")
        text, slides = plan_fence(md)
        assert not any(pl.D_ITEM.match(x) for x in text.split("\n")) and pl.plan_carried(text, md.name, slides, ["admiral"]) == []
    case("plan: a prose line opening `Open feedback`, `+` bullets, a hyphen before a cell's parts", fix_round_s3)

    def ordinal_stated():
        _, md = plan_copy(work, "ordinal-body")
        text, slides = plan_fence(md)
        text = text.replace("## Where things stand", "The hall is free from the 4th of April.\n\n## Where things stand", 1)
        slides = slides + [{"id": "extra", "headline": "The hall opens to us on 4 April", "statements": []}]
        assert not any("4 April" in m for _, m in pl.plan_carried(text, md.name, slides, ["admiral"]))
    case("plan.carried: a date the body states as an ordinal (`the 4th of April`) is stated", ordinal_stated)

    def ordinal_on_slide():
        # the landing's fix round: a slide's ordinal is a date the body must state
        _, md = plan_copy(work, "ordinal-slide")
        text, slides = plan_fence(md)
        got = pl.plan_carried(text, md.name, slides + [{"id": "b", "headline": "Booking page live: by 29th March",
                                                         "statements": []}], ["admiral"])
        assert len(got) == 1 and "29th March" in got[0][1] and "does not state" in got[0][1], got
        got = pl.plan_carried(text, md.name, slides + [{"id": "b", "headline": "Booking page live: by 28th March",
                                                         "statements": []}], ["admiral"])
        assert got == [], got
    case("plan.carried: a slide's ordinal date (`by 29th March`) is held to the body", ordinal_on_slide)

    def date_case():
        # review round 2: a month in capitals is that month; `MAY` is left alone, as often the auxiliary
        assert (4, "December") in pl.plan_figures("BOOK THE HALL BY 4 DECEMBER, $3.6K")
        assert (14, "March") in pl.plan_figures("by 14 march")
        assert not [k for k in pl.plan_figures("STEP 4 MAY SLIP") if k != ("$", 0)]
    case("plan.carried: a month in capitals or lower case is that month; `MAY` stays", date_case)

    def page_and_bullets():
        # review round 2: the page reads a no-break space in the steps header as the check does; a thematic
        # break in `Why not another way` is no bullet
        _, md = plan_copy(work, "nbsp-header")
        edit_text(md, "| Who does what | Done when | By | Cost |", "| Who does what | Done\u00a0when | By | Cost |")
        page, _ = pl.memo_page(md, pl.Config.load(md.parent / "pitch.json"))
        assert page and 'class="plan"' in page, page
        assert pl._other_ways([(1, "- **Change nothing:** costs nothing now."), (2, ""), (3, "* * *"), (4, "- - -")]) == []
    case("plan: a no-break space in the steps header, and a thematic break among the other ways", page_and_bullets)

    def closed_heading():
        # the landing's fix round: `## The plan ##` is the plan, as the memo's page reads it
        _, md = plan_copy(work, "closed-heading")
        edit_text(md, "## The plan\n", "## The plan ##\n")
        got = pl.review_problems(md.read_text(encoding="utf-8"), md.name, pl.find_config(md.parent).plan_from)
        assert got == [], got
        assert [w for w, _, _ in pl.plan_anchors(md.read_text(encoding="utf-8"))][:1] == ["the total"]
    case("plan: a closed heading (`## The plan ##`) is the plan", closed_heading)

    def counts_and_measures():
        _, md = plan_copy(work, "need-counts")
        edit_text(md, "grant; two of you at the tagging day on 14 March.",
                  "grant; two of you at the tagging day on 14 March, for the April 12-hour shift.")
        got = pl.review_problems(md.read_text(encoding="utf-8"), md.name)
        assert not any("write the day first" in m for _, m in got), got
        _, md = plan_copy(work, "know-mf-measure")
        text = md.read_text(encoding="utf-8")
        a = text.index("**We will know by 27 April:**") + len("**We will know by 27 April:**")
        b = text.index("\n\n", a)
        md.write_text(text[:a] + " the late-return count, read on April 27." + text[b:], encoding="utf-8")
        got = pl.review_problems(md.read_text(encoding="utf-8"), md.name)
        assert any("names no number" in m for _, m in got), got
    case("plan.dated: a month then a count in the need is no date; a month-first day in the know text is no measure", counts_and_measures)

    def same_figure():
        _, md = plan_copy(work, "same-figure")
        edit_text(md, '"140 tools bookable by 28 March, for $3.6K of the grant."',
                  '"140 tools bookable by March 28, for $3,600 of the grant."')
        assert carried(md) == [], carried(md)
        edit_text(md, "$3,600 of the grant", "$3,700 of the grant")
        got = carried(md)
        assert any("holds $3,700" in m for _, m in got), got
    case("plan.carried: a figure spelt another way is the same figure; a new one is a finding", same_figure)

    def notes_count():
        _, md = plan_copy(work, "notes-count")
        edit_text(md, "Nothing else is asked of the board until 27 April.",
                  "Nothing else is asked of the board until 30 April.")
        got = carried(md)
        assert got == [("plan.carried", f"{md.name}: the admiral deck's slide `need` holds 30 April, which the "
                                        "document's body does not state")], got
        edit_text(md, '"statements": ["Late returns under 10, from 26"', '"statements": ["Late returns under 10, from 26 (to 27 April)"')
        edit_text(md, '"headline": "By 27 April we know"', '"headline": "By then we know"')
        assert carried(md) == [("plan.carried", f"{md.name}: the admiral deck's slide `need` holds 30 April, which the "
                                                "document's body does not state")]
    case("plan.carried: a note holds no figure the body lacks, and an anchor on any slide's screen counts", notes_count)

    def screen_only():
        _, md = plan_copy(work, "screen-only")
        edit_text(md, '"headline": "By 27 April we know"', '"headline": "By then we know"')
        got = carried(md)
        assert len(got) == 1 and "never shows the date we will know by, 27 April" in got[0][1], got
    case("plan.carried: an anchor in a note alone is not on screen", screen_only)

    def commodore_detail():
        _, md = plan_copy(work, "commodore-detail")
        edit_text(md, '"headline": "By 27 April we know"', '"headline": "By then we know"')
        edit_text(md, '"statements": ["Late returns under 10, from 26"',
                  '"detail": ["The board reads the three numbers on 27 April."], "statements": ["Late returns under 10, from 26"')
        got = carried(md)
        assert len(got) == 1 and got[0][1].startswith(f"{md.name}: the admiral deck never shows"), got
    case("plan.carried: the commodore's detail is on its screen, never on the admiral's", commodore_detail)

    def figure_forms():
        # an ISO `By` cell and the slide's `14 March` are one date; an entity is the character it names
        _, md = plan_copy(work, "figure-forms")
        edit_text(md, "| 14 March | $1.2K |", "| 2026-03-14 | $1.2K |")
        assert carried(md) == [], carried(md)
        edit_text(md, '"Tag 140 tools: by 14 March"', '"Tag 140 tools: by 14&nbsp;March"')
        assert carried(md) == [], carried(md)
        edit_text(md, '"Booking page live: by 28 March"', '"Booking page live: by <b>21</b>&#160;March"')
        got = carried(md)
        assert len(got) == 1 and "holds 21 March" in got[0][1], got
    case("plan.carried: an ISO date and its words are one figure; an entity or a tag hides none", figure_forms)

    def month_first_title():
        _, md = plan_copy(work, "month-first-title")
        edit_text(md, '"A yes by 9 March"', '"A yes soon"')
        edit_text(md, '"headline": "The board decides by 9 March"', '"headline": "The board decides by March 9"')
        assert carried(md) == [], carried(md)
        edit_text(md, '"headline": "The board decides by March 9"', '"headline": "The board decides by March 19"')
        got = carried(md)
        assert any("never shows the date to answer by, 9 March" in m for _, m in got), got
        assert any("holds March 19" in m for _, m in got), got
    case("plan.carried: a month-first date ending a title is read though statements follow", month_first_title)

    def answer_by_earliest():
        _, md = plan_copy(work, "answer-by")
        edit_text(md, "**We need from you:** a yes by 9 March, and with it the treasurer's sign-off for $3.6K of the\n"
                      "grant; two of you at the tagging day on 14 March.",
                  "**We need from you:** two of you at the tagging day on 14 March, and before it a yes by 9 March\n"
                  "with the treasurer's sign-off for $3.6K of the grant.")
        assert [t for w, _, t in pl.plan_anchors(md.read_text(encoding="utf-8")) if w == "the date to answer by"] == ["9 March"]
        edit_text(md, '"A yes by 9 March"', '"A yes soon"')
        edit_text(md, '"headline": "The board decides by 9 March"', '"headline": "The board decides soon"')
        got = carried(md)
        assert len(got) == 1 and "the date to answer by, 9 March" in got[0][1], got
    case("plan.carried: the date to answer by is the need's earliest, wherever it sits", answer_by_earliest)

    def fence_only_pins():
        # a plan's admiral deck built from slides.json, not the fence: plan.carried never reads it, so
        # it still owes its pins entry
        root, md = plan_copy(work, "slides-json")
        text, slides = plan_fence(md)
        a, b = text.index("```deck\n"), text.rindex("```") + 3
        md.write_text(text[:a] + text[b:], encoding="utf-8")
        (root / f"{PLAN_STEM}-admiral-deck" / "slides.json").write_text(json.dumps(slides, indent=1), encoding="utf-8")
        set_config(root, "claims", {"admiral_must_appear": {}})
        assert "claims.table" in findings(root), findings(root)
    case("plan.carried: a plan's deck built from slides.json still owes its pins", fence_only_pins)

    def plan_tables():
        _, md = plan_copy(work, "second-table")
        edit_text(md, "**It costs:** $3.6K", "| Item | Cost |\n| --- | ---: |\n| Tags and printer | $1.2K |\n\n**It costs:** $3.6K")
        got = pl.review_problems(md.read_text(encoding="utf-8"), md.name, pl.find_config(md.parent).plan_from)
        assert got == [], got
    case("plan: a later table under the plan is not its steps", plan_tables)

    def money_cells():
        _, md = plan_copy(work, "money-cells")
        edit_text(md, "| 14 March | $1.2K |", "| 14 March | $0.8K tags + $0.4K printer |")
        got = pl.review_problems(md.read_text(encoding="utf-8"), md.name, pl.find_config(md.parent).plan_from)
        assert got == [], got
        edit_text(md, "| 14 March | $0.8K tags + $0.4K printer |", "| 14 March | €1.2K |")
        got = pl.review_problems(md.read_text(encoding="utf-8"), md.name, pl.find_config(md.parent).plan_from)
        assert [r for r, m in got] == ["plan.dated"] and "currencies" in got[0][1], got
        _, md = plan_copy(work, "nbsp-cell")
        edit_text(md, "| 14 March | $1.2K |", f"| 14{pl.NBSP}March | $1.2K |")
        got = pl.review_problems(md.read_text(encoding="utf-8"), md.name, pl.find_config(md.parent).plan_from)
        assert got == [], got
    case("plan: every money figure in a Cost cell counts, in one currency; a no-break space is a space", money_cells)

    def body_forms():
        # the body states a date it wraps, and a month-first date mid-sentence; feedback states nothing
        _, md = plan_copy(work, "body-forms")
        edit_text(md, "**If it fails:** the ledger runs beside the page all through the pilot, so on 27 April the board",
                  "**If it fails:** the ledger runs beside the page all through the pilot, from 4\nApril, and on "
                  "May 2 at the hall the board")
        edit_text(md, '"statements": ["Tagging starts on 14 March."]',
                  '"statements": ["Tagging starts on 14 March.", "The pilot opens 4 April", "The hall meets May 2"]')
        assert carried(md) == [], carried(md)
        edit_text(md, "Open feedback goes below this line.", "Open feedback goes below this line.\n\nCould we go live by 4 May?")
        edit_text(md, '"The hall meets May 2"', '"Live by 4 May"')
        got = carried(md)
        assert len(got) == 1 and "holds 4 May" in got[0][1], got
    case("plan.carried: a wrapped or mid-sentence date in the body is stated; the feedback below its line is not", body_forms)

    def broken_fence():
        root, md = plan_copy(work, "broken-fence")
        edit_text(md, "```deck\n[", "```deck\n[[")
        got = [(r, m) for r, m in pl.check_documents(root, pl.find_config(root)) if r == "plan.carried"]
        assert got == [], got
        set_config(root, "claims", {"admiral_must_appear": {}})
        assert "claims.table" in findings(root), findings(root)
    case("plan.carried: a deck fence that does not parse is the builder's to name, and excuses no pins", broken_fence)

    def cost_explained():
        for k, cell in enumerate(("$2.4K (30 hours at $60)", "$2.4K ($60/hour)", "$2.4K: $1.8K for 30 hours, $0.6K tablet",
                                  "Developer at $2.4K", "$2.4K, of which $0.6K tablet", "$1.2K + $0.8K + $0.4K",
                                  "$1.2K + $0.6K + $0.6K", "$2.4K: $800 a month for 3 months")):
            _, md = plan_copy(work, f"cost-{k}")
            edit_text(md, "| 28 March | $2.4K |", f"| 28 March | {cell} |")
            got = pl.review_problems(md.read_text(encoding="utf-8"), md.name, pl.find_config(md.parent).plan_from)
            assert got == [], (cell, got)
    case("plan: a Cost cell that explains its figure adds the figure alone", cost_explained)

    def currency_and_year():
        _, md = plan_copy(work, "currency-total")
        edit_text(md, "**It costs:** $3.6K of the $9K grant", "**It costs:** €3.6K of the $9K grant")
        got = pl.review_problems(md.read_text(encoding="utf-8"), md.name, pl.find_config(md.parent).plan_from)
        assert [r for r, _ in got] == ["plan.dated"] and "steps cost in $" in got[0][1], got
        _, md = plan_copy(work, "count-not-year")
        edit_text(md, "| 27 April | nothing |", "| 30 April, 2000 flyers | nothing |")
        got = pl.review_problems(md.read_text(encoding="utf-8"), md.name, pl.find_config(md.parent).plan_from)
        assert got == [], got
    case("plan: an `It costs` in another currency is a finding; a count after a date is no year", currency_and_year)

    def pins_not_review():
        # a document that is no review owes its pins unless its plan gives all four anchors
        root, md = plan_copy(work, "pins-proposal")
        edit_text(md, "(captain review, 2026-03-02)", "(proposal, 2026-03-02)")
        set_config(root, "claims", {"admiral_must_appear": {}})
        pins = lambda: rules(pl.check_claims(root, pl.find_config(root)))   # noqa: E731
        assert "claims.table" not in pins(), pins()
        edit_text(md, "**We will know by 27 April:**", "**We will know:**")
        assert "claims.table" in pins(), pins()
    case("plan.carried: a plan's anchors excuse a non-review's pins only when all four read", pins_not_review)

    def year_written():
        _, md = plan_copy(work, "year-written")
        edit_text(md, "| 25 April | 4 Saturdays |", "| 10 March 2027 | 4 Saturdays |")
        edit_text(md, "| 27 April | nothing |", "| 12 March 2027 | nothing |")
        got = pl.review_problems(md.read_text(encoding="utf-8"), md.name, pl.find_config(md.parent).plan_from)
        assert got == [], got
    case("plan: a step date with its year written out keeps that year", year_written)

    def no_plan_quiet():
        root, md = review_copy(work, "carried-no-plan")
        text = md.read_text(encoding="utf-8")
        assert pl.plan_anchors(text) == []
        assert pl.plan_carried(text, md.name, [{"id": "x", "headline": "It costs $99K", "statements": []}], ["admiral"]) == []
    case("plan.carried: a document with no `## The plan` is not read (R4)", no_plan_quiet)

    # --- the build review's round of 2026-11-21 ----------------------------------------------------
    def problems_of(md):
        return pl.review_problems(md.read_text(encoding="utf-8"), md.name, pl.find_config(md.parent).plan_from)

    def table_before():
        _, md = plan_copy(work, "table-before")
        edit_text(md, "| Who does what |", "| Item | Cost |\n| --- | ---: |\n| Tags | $1.2K |\n\n| Who does what |")
        assert problems_of(md) == [], problems_of(md)
        assert [t for w, _, t in pl.plan_anchors(md.read_text(encoding="utf-8")) if w == "the first step's date"] == ["14 March"]
    case("plan: a table before the steps is not the steps; the one headed as the template heads it is", table_before)

    def money_words():
        _, md = plan_copy(work, "money-words")
        edit_text(md, "| 14 March | $1.2K |", "| 14 March | $400K |")
        edit_text(md, "| 28 March | $2.4K |", "| 28 March | $800K |")
        edit_text(md, "**It costs:** $3.6K of the $9K grant", "**It costs:** $1.2 million of the $9M grant")
        assert problems_of(md) == [], problems_of(md)
        assert set(pl.plan_figures("$1.2 million")) == set(pl.plan_figures("$1.2M")) == {("$", 1200000.0)}
        edit_text(md, "**It costs:** $1.2 million", "**It costs:** $1.1 million")
        got = problems_of(md)
        assert len(got) == 1 and "adds up to 1,200,000," in got[0][1], got
    case("plan: `$1.2 million` is `$1.2M`, and a total is said as a reader writes it", money_words)

    def time_costs():
        _, md = plan_copy(work, "time-costs")
        edit_text(md, "| 14 March | $1.2K |", "| 14 March | two Saturdays |")
        edit_text(md, "| 28 March | $2.4K |", "| 28 March | a weekend |")
        edit_text(md, "| 25 April | 4 Saturdays |", "| 25 April | four Saturdays |")
        edit_text(md, "**It costs:** $3.6K of the $9K grant, once: $1.2K for tags and a label printer, $2.4K for the page\n"
                      "(30 paid hours at $60 and a $0.6K tablet); and 4 Saturdays of the desk volunteers' time.",
                  "**It costs:** six Saturdays and a weekend of volunteer time, and none of the $9K grant.")
        assert problems_of(md) == [], problems_of(md)
        assert "the total" not in [w for w, _, _ in pl.plan_anchors(md.read_text(encoding="utf-8"))]
        for k, words in enumerate(("six Saturdays and a weekend of volunteer time; no money.",
                                   "nothing from the grant, and four volunteer Saturdays.")):
            _, md2 = plan_copy(work, f"time-costs-{k}")
            md2.write_text(md.read_text(encoding="utf-8").replace(
                "six Saturdays and a weekend of volunteer time, and none of the $9K grant.", words), encoding="utf-8")
            assert problems_of(md2) == [], (words, problems_of(md2))
        for k, cell in enumerate(("four volunteer Saturdays", "twelve volunteer hours", "two paid days", "an afternoon",
                                  "a fortnight", "two on-call shifts")):
            _, md2 = plan_copy(work, f"time-cell-{k}")
            edit_text(md2, "| 25 April | 4 Saturdays |", f"| 25 April | {cell} |")
            assert problems_of(md2) == [], (cell, problems_of(md2))
        # steps that cost no money do not add up to money `It costs` spends
        edit_text(md, "and none of the $9K grant.", "and $3,600 of the grant.")
        got = problems_of(md)
        assert len(got) == 1 and "adds up to 0, and `It costs` says $3,600" in got[0][1], got
    case("plan: time in words is a cost, and steps that cost no money spend none", time_costs)

    def not_time():
        # the finish review (2026-11-23): a count then a preposition is no time spent, and a free word
        # that leads an unknown cost states none
        _, md = plan_copy(work, "not-time")
        edit_text(md, "| 25 April | 4 Saturdays |", "| 25 April | two quotes by Friday |")
        got = problems_of(md)
        assert len(got) == 1 and "names no cost" in got[0][1], got
        _, md = plan_copy(work, "free-unknown")
        for cell in ("$1.2K", "$2.4K", "4 Saturdays"):
            md.write_text(md.read_text(encoding="utf-8").replace(f"| {cell} |", "| nothing |", 1), encoding="utf-8")
        text = md.read_text(encoding="utf-8")
        start = text.index("**It costs:**")
        end = text.index("\n**", start + 1)
        for k, words in enumerate(("nothing known yet; the quote is TBD.", "nothing known yet.")):
            md.write_text(text[:start] + f"**It costs:** {words}" + text[end:], encoding="utf-8")
            got = problems_of(md)
            assert any("`It costs` names no figure" in w for _, w in got), (words, got)
        for words in ("nothing; the shelf is donated.", "nothing, the hall is lent.", "nothing at all.",
                      "two on-call weekends of volunteer time."):
            md.write_text(text[:start] + f"**It costs:** {words}" + text[end:], encoding="utf-8")
            assert not [w for _, w in problems_of(md) if "It costs" in w], (words, problems_of(md))
        # a count times a figure is one unit's price: the step names a rate, or its amount after `=`
        _, md = plan_copy(work, "times")
        edit_text(md, "| 14 March | $1.2K |", "| 14 March | 2 × $0.6K |")
        got = problems_of(md)
        assert any("'2 × $0.6K'" in w and "names a rate and no amount" in w for _, w in got), got
        edit_text(md, "| 14 March | 2 × $0.6K |", "| 14 March | 2 × $0.6K = $1.2K |")
        assert problems_of(md) == [], problems_of(md)
        # a part of the breakdown after the colon is no total: a stale total is refused
        _, md = plan_copy(work, "stale-total")
        edit_text(md, "| 14 March | $1.2K |", "| 14 March | 6 volunteer hours |")
        got = problems_of(md)
        assert any("adds up to 2,400" in w and "$3.6K" in w for _, w in got), got
    case("plan: two quotes by Friday names no cost, and an unknown cost is no free one", not_time)

    def untouched_money():
        # the last fix round (2026-11-21): with no step money, money `It costs` leaves alone, lends or values
        # is no total; money it opens with, or takes of or from, still is
        for k, words in enumerate((
                "six Saturdays of volunteer time, and none of the remaining $9K grant.",
                "six Saturdays of volunteer time; the $9K grant stays untouched.",
                "six Saturdays of volunteer time (the $9K grant is not touched).",
                "six Saturdays of volunteer time, and we keep the $9K grant whole.",
                "six Saturdays of volunteer time, without touching the $9K grant.",
                "six Saturdays of volunteer time; none of it from the $9K grant.",
                "nothing from us; the council lends the $400 tablet.",
                "six Saturdays of volunteer time, worth $840.")):
            _, md = plan_copy(work, f"untouched-{k}")
            edit_text(md, "| 14 March | $1.2K |", "| 14 March | 2 Saturdays |")
            edit_text(md, "| 28 March | $2.4K |", "| 28 March | 30 volunteer hours |")
            edit_text(md, "**It costs:** $3.6K of the $9K grant, once: $1.2K for tags and a label printer, $2.4K for the page\n"
                          "(30 paid hours at $60 and a $0.6K tablet); and 4 Saturdays of the desk volunteers' time.",
                      f"**It costs:** {words}")
            assert problems_of(md) == [], (words, problems_of(md))
            spent = words.split(";")[0].split(",")[0].split(" (")[0].rstrip(".") + "; $3,600 from the grant."
            edit_text(md, f"**It costs:** {words}", f"**It costs:** {spent}")
            got = problems_of(md)
            assert len(got) == 1 and "adds up to 0, and `It costs` says $3,600" in got[0][1], (spent, got)
    case("plan: with no step money, money `It costs` leaves alone, lends or values sums to nothing", untouched_money)

    def set_costs(md, words):
        text = md.read_text(encoding="utf-8")
        start = text.index("**It costs:**")
        end = text.index("\n**", start + 1)
        md.write_text(text[:start] + f"**It costs:** {words}" + text[end:], encoding="utf-8")

    def cost_says(md):
        return [w for _, w in problems_of(md) if "It costs" in w]

    def narrow_round():
        # the finish review's narrow round (2026-11-23), whose fixes the cap's road took with no case
        for k, cell in enumerate(("2x $0.6K", "$0.6K x2", "$0.6 thousand × 2")):
            _, md = plan_copy(work, f"narrow-rate-{k}")
            edit_text(md, "| 14 March | $1.2K |", f"| 14 March | {cell} |")
            got = problems_of(md)
            assert any(f"{cell!r}" in w and "names a rate and no amount" in w for _, w in got), (cell, got)
        for k, cell in enumerate(("$1.2K: 2 × $0.6K", "$1.2K = 2 × $0.6K")):
            _, md = plan_copy(work, f"narrow-amount-{k}")
            edit_text(md, "| 14 March | $1.2K |", f"| 14 March | {cell} |")
            assert problems_of(md) == [], (cell, problems_of(md))
        _, md = plan_copy(work, "narrow-free")
        for cell in ("$1.2K", "$2.4K", "4 Saturdays"):
            md.write_text(md.read_text(encoding="utf-8").replace(f"| {cell} |", "| nothing |", 1), encoding="utf-8")
        for words in ("nothing. The shelf is donated.", "nothing (the shelf is donated).", "nothing - the shelf is donated."):
            set_costs(md, words)
            assert not cost_says(md), (words, cost_says(md))
        # against a $2.4K step sum, a named total after a label is the total, and is refused
        for k, words in enumerate(("Two parts: $1.2K and $2.4K. Total: $3.6K.", "Two parts: $1.2K and $2.4K, $3.6K in all.")):
            _, md = plan_copy(work, f"narrow-named-{k}")
            edit_text(md, "| 14 March | $1.2K |", "| 14 March | nothing |")
            set_costs(md, words)
            got = cost_says(md)
            assert len(got) == 1 and "adds up to 2,400" in got[0] and "$3.6K" in got[0], (words, got)
        for k, words in enumerate(("Within the $9K grant: $3.6K.", "Our share of the $9K grant: $3.6K.")):
            _, md = plan_copy(work, f"narrow-pool-{k}")
            set_costs(md, words)
            assert problems_of(md) == [], (words, problems_of(md))
    case("plan: the narrow round's six: a count times a figure, a free word's reason, a named total, a pool", narrow_round)

    def total_forms():
        # the landing's fix round (2026-11-23): which figure in `It costs` is the total
        # a bare `of`, `from` or `in` before a figure is the spend's own, never a pool: the total before the colon
        for k, words in enumerate(("A spend of $3.6K: $1.2K for tags, $2.4K for the page.",
                                   "One payment of $3.6K: $1.2K for tags, $2.4K for the page.",
                                   "We put in $3.6K: $1.2K for tags, $2.4K for the page.",
                                   "A cost of $3.6K: $1.2K for tags, $2.4K for the page.")):
            _, md = plan_copy(work, f"bare-of-{k}")
            set_costs(md, words)
            assert problems_of(md) == [], (words, problems_of(md))
            edit_text(md, "| 14 March | $1.2K |", "| 14 March | nothing |")
            got = cost_says(md)
            assert len(got) == 1 and "adds up to 2,400, and `It costs` says $3.6K" in got[0], (words, got)
        # with no label colon, a pool's "total" is no named total: the spend the steps add up to stands
        for k, words in enumerate(("$3.6K, out of a total of $9K.", "Of the grant's total of $9K, $3.6K.",
                                   "$3.6K (40% of a total of $9K).", "$3.6K; the grant's total, $9K, stays.",
                                   "$3.6K of the $9K grant ($9K in all).")):
            _, md = plan_copy(work, f"pool-total-{k}")
            set_costs(md, words)
            assert problems_of(md) == [], (words, problems_of(md))
        # D1-A: a labelled pool's total reads as the total, and the plan is asked to say its spend plainly
        _, md = plan_copy(work, "grant-total-label")
        set_costs(md, "Grant total: $9K. We spend $3.6K.")
        got = cost_says(md)
        assert len(got) == 1 and "says $9K" in got[0], got
        # behind a label, the sum of the parts before it is the total: a stale one is refused, a true one passes
        for k, words in enumerate(("Two parts: $1.2K + $2.4K = $3.6K.", "Two parts: $1.2K and $2.4K; $3.6K altogether.",
                                   "Two parts: $1.2K and $2.4K; $3.6K all told.", "Two parts: $1.2K and $2.4K, so $3.6K.",
                                   "Two parts: $1.2K and $2.4K ($3.6K).")):
            _, md = plan_copy(work, f"label-sum-{k}")
            set_costs(md, words)
            assert problems_of(md) == [], (words, problems_of(md))
            edit_text(md, "| 14 March | $1.2K |", "| 14 March | nothing |")
            got = cost_says(md)
            assert len(got) == 1 and "adds up to 2,400, and `It costs` says $3.6K" in got[0], (words, got)
        # parts behind a label with no total stated: the first figure, refused by design
        _, md = plan_copy(work, "label-parts-only")
        set_costs(md, "Tags and page: $1.2K and $2.4K.")
        got = cost_says(md)
        assert len(got) == 1 and "says $1.2K" in got[0], got
        # a pool the steps happen to equal is never the total
        for k, words in enumerate(("Within the $9K grant: $3.6K.", "$3.6K of the $9K grant.", "Out of the $9K grant, $3.6K.")):
            _, md = plan_copy(work, f"pool-equal-{k}")
            edit_text(md, "| 14 March | $1.2K |", "| 14 March | $4.5K |")
            edit_text(md, "| 28 March | $2.4K |", "| 28 March | $4.5K |")
            set_costs(md, words)
            got = cost_says(md)
            assert len(got) == 1 and "adds up to 9,000, and `It costs` says $3.6K" in got[0], (words, got)
    case("plan: the total in `It costs` is a spend, never its pool; a label's total is named or the parts' sum", total_forms)

    def parts_first():
        # the landing's fix round, round 1: the parts, then their total, wherever a colon stands; and behind a
        # plain label, the figure a spend word names
        for k, words in enumerate(("$1.2K for tags and a label printer, $2.4K for the page. Total: $3.6K, from the grant.",
                                   "Tags and a printer $1.2K, the page $2.4K; in total: $3.6K of the $9K grant.",
                                   "$1.2K for tags and $2.4K for the page (total: $3.6K).",
                                   "Tags, $1.2K; page, $2.4K: $3.6K in all.", "Total: $1.2K + $2.4K = $3.6K.",
                                   "At $60 an hour: $1.2K for tags and $2.4K for the page, $3.6K in all.",
                                   "$1.2K for tags and $2.4K for the page, $3.6K in all.", "$1.2K + $2.4K = $3.6K.")):
            _, md = plan_copy(work, f"parts-first-{k}")
            set_costs(md, words)
            assert problems_of(md) == [], (words, problems_of(md))
            edit_text(md, "| 14 March | $1.2K |", "| 14 March | nothing |")
            got = cost_says(md)
            assert len(got) == 1 and "adds up to 2,400, and `It costs` says $3.6K" in got[0], (words, got)
        for k, words in enumerate(("The grant: $9K, of which we spend $3.6K.", "Grant: $9K; this plan spends $3.6K.",
                                   "Budget: $9K; we use $3.6K.", "From the grant: $9K available, $3.6K spent.")):
            _, md = plan_copy(work, f"spend-word-{k}")
            set_costs(md, words)
            assert problems_of(md) == [], (words, problems_of(md))
    case("plan: parts then their total read the total; behind a label, the figure spent is the total", parts_first)

    def total_round_two():
        # review round 2's forms, as `_plan_total` reads them since the D2 bound (2026-11-23) put it back to its
        # S2 finish review's form: a breakdown set apart by `=`, a parenthesis, `, of which` or a dash after its total passes
        # at the true sum (at a stale sum it is read as a part, issue [renders-s2-edges]); a pool split into its
        # spend and its remainder, a subtraction, `the remaining` spend and a sentence-initial `At` stay the spend
        for k, words in enumerate(("$3.6K = $1.2K for tags + $2.4K for the page.",
                                   "$3.6K ($1.2K for tags, $2.4K for the page).",
                                   "$3.6K, of which $1.2K for tags and $2.4K for the page.",
                                   "$3.6K — $1.2K for tags, $2.4K for the page.",
                                   "$9K budget ($3.6K spent, $5.4K left).",
                                   "We have a $9K grant, of which we spend $3.6K and $5.4K stays in reserve.",
                                   "Our $9K grant — $3.6K for this plan, $5.4K for the next.",
                                   "$4K quote - $0.4K member discount = $3.6K.", "$4K - $0.4K = $3.6K.",
                                   "Of the $9K grant, $5.4K went to the van last year; this plan uses the remaining $3.6K.",
                                   "At $3.6K, once: $1.2K for tags, $2.4K for the page.")):
            _, md = plan_copy(work, f"total-r2-{k}")
            set_costs(md, words)
            assert problems_of(md) == [], (words, problems_of(md))
        # a missing part is named as the template writes its label
        _, md = plan_copy(work, "know-label")
        edit_text(md, "**We will know by 27 April:**", "**We wont know by 27 April:**")
        assert any("no `**We will know by <date>:**` line" in w for _, w in problems_of(md)), problems_of(md)
    case("plan: round 2's totals: a breakdown after its total, a split pool, a subtraction, a missing label", total_round_two)

    def prose_marks():
        # the build fix round (2026-11-23): a breakdown's mark whose figures after it do not add up to the one
        # before it is prose, so a pool written before it is no total; the spend the steps add up to stands
        for k, words in enumerate(("We have a $9K grant, of which we spend $3.6K.", "The $9K grant, of which we spend $3.6K.",
                                   "A $9K grant — we spend $3.6K of it.", "Our $9K grant - we spend $3.6K.",
                                   "The $9K grant (we spend $3.6K).", "$9K budget ($3.6K spent).",
                                   "We have $9K, of which we spend $3.6K.", "The council grant is $9K - we use $3.6K.",
                                   "£2.9K ($3.6K).")):
            _, md = plan_copy(work, f"prose-mark-{k}")
            set_costs(md, words)
            assert problems_of(md) == [], (words, problems_of(md))
    case("plan: a dash, a parenthesis or `, of which` that sets no breakdown apart leaves the spend the total", prose_marks)

    def at_amount():
        # the last fix round (2026-11-21): money after `at` beside another digit is the step's amount, as before
        for k, cell in enumerate(("Phase 2 developer at $2.4K", "Developer at $2.4K for 30 hours")):
            _, md = plan_copy(work, f"at-amount-{k}")
            edit_text(md, "| 28 March | $2.4K |", f"| 28 March | {cell} |")
            assert problems_of(md) == [], (cell, problems_of(md))
            got = [t for w, _, t in pl.plan_anchors(md.read_text(encoding="utf-8")) if w == "the total"]
            assert got == ["$3.6K"], (cell, got)
    case("plan: money after `at` with no count before it is the step's amount, and the total stays", at_amount)

    def answer_after_review():
        # the round's review: a date before the review is what the need refers to, not when to answer
        _, md = plan_copy(work, "answer-after-review")
        edit_text(md, "a yes by 9 March, and with it", "a yes by 9 March on the grant awarded 2 February, and with it")
        got = [t for w, _, t in pl.plan_anchors(md.read_text(encoding="utf-8")) if w == "the date to answer by"]
        assert got == ["9 March"], got
    case("plan.carried: the date to answer by is the need's earliest from the review on", answer_after_review)

    def cost_parts():
        for k, cell in enumerate(("$1.8K page + $0.6K tablet = $2.4K", "$1.8K page, $0.6K tablet: $2.4K")):
            _, md = plan_copy(work, f"cost-parts-{k}")
            edit_text(md, "| 28 March | $2.4K |", f"| 28 March | {cell} |")
            assert problems_of(md) == [], (cell, problems_of(md))
        for k, cell in enumerate(("40 hours at $60", "$60/hour")):
            _, md = plan_copy(work, f"cost-rate-{k}")
            edit_text(md, "| 28 March | $2.4K |", f"| 28 March | {cell} |")
            got = problems_of(md)
            assert any("names a rate and no amount" in m for _, m in got), (cell, got)
    case("plan: parts then their total add the total alone; a rate alone is no amount", cost_parts)

    def proposal_plan():
        _, md = plan_copy(work, "proposal-plan")
        edit_text(md, "(captain review, 2026-03-02)", "(proposal, 2026-03-02)")
        edit_text(md, "**We need from you:** a yes by 9 March, and with it the treasurer's sign-off for $3.6K of the\n"
                      "grant; two of you at the tagging day on 14 March.",
                  "**We need from you:** two of you at the tagging day on 14 March, and before it a yes by 9 March.")
        anchors = lambda: {w: t for w, _, t in pl.plan_anchors(md.read_text(encoding="utf-8"))}   # noqa: E731
        assert anchors()["the date to answer by"] == "9 March", anchors()
        edit_text(md, "| Who does what | Done when | By | Cost |", "| Phase | Owner | Date | Budget |")
        assert "the first step's date" not in anchors() and "the total" not in anchors(), anchors()
    case("plan.carried: a non-review answers by its need's earliest date, and a table not headed as steps states none",
         proposal_plan)

    def malformed_slide():
        _, md = plan_copy(work, "malformed-slide")
        bad = [{"id": "x", "headline": "It costs $3.6K", "statements": 5, "detail": 3, "links": 7}]
        pl.plan_carried(md.read_text(encoding="utf-8"), md.name, bad, ["admiral", "commodore"])   # no crash
    case("plan.carried: a malformed slide is the builder's to refuse, never a crash", malformed_slide)

    def review_config():
        root, md = review_copy(work, "review-config")
        set_config(root, "review", {"plan_from": "2026-02-02"})     # the nearest: the review is plan first
        other = work / "review-config-other.json"
        other.write_text(json.dumps({"review": {"plan_from": "2026-02-03"}}), encoding="utf-8")
        assert run("review", md).returncode == 1
        r = run("review", md, "--config", other)
        assert r.returncode == 0, r.stdout + r.stderr
        r = run("review", md, "--config", work / "no-such.json")
        assert r.returncode == 2 and "--config" in r.stderr, (r.returncode, r.stderr)
    case("pitch review --config holds the review to that config's cutover, as pitch check --config does", review_config)

    # --- the plan's rules, on the plan-first document --------------------------------------------
    def variant(old, new, rule, words, count=1, src=PLAN, stem=PLAN_STEM):
        def run_it():
            root, md = plan_copy(work, f"pv-{len(os.listdir(work))}", src, stem)
            text = md.read_text(encoding="utf-8")
            assert text.count(old) >= count, old
            md.write_text(text.replace(old, new, count), encoding="utf-8")
            got = pl.review_problems(md.read_text(encoding="utf-8"), md.name, pl.find_config(root).plan_from)
            if rule is None:
                assert got == [], got
                return
            assert rules(got) == {rule} and any(words in m for _, m in got), got
        return run_it
    eight = "".join(f"| {k}. A volunteer does step {k} | it is done | 26 April | nothing |\n" for k in range(5, 9))
    for name, old, new, rule, words in (
            ("a month-first `By` cell, whole, is a date", "| 14 March |", "| March 14 |", None, ""),
            ("an ISO `By` cell is a date", "| 28 March |", "| 2026-03-28 |", None, ""),
            ("a date the calendar lacks", "| 25 April |", "| 31 April |", "plan.dated", "which is no date"),
            ("a cost that is a question", "| nothing |", "| TBD |", "plan.dated", "names no cost"),
            ("a free step written as a sentence", "| nothing |", "| Nothing. |", None, ""),
            ("no `Done when`", "| each has a printed code and a photo |", "| |", "plan.dated", "has no `Done when`"),
            ("no date to answer by", "a yes by 9 March, and with it the treasurer's sign-off for $3.6K of the\n"
             "grant; two of you at the tagging day on 14 March.", "a yes soon, and the treasurer's sign-off.",
             "plan.dated", "names no date to answer by"),
            ("no number to read on the date", "late returns under 10 in April (26 in February); matching the ledger\n"
             "to the shelves under 1 hour a week (6 today); 0 tools unaccounted for (14 since October).",
             "whether the board likes it.", "plan.dated", "names no number to read"),
            ("a later review whose plan heading is another", "## The plan", "## Our plan", "plan.block", "no `## The plan`"),
            ("a steps table headed otherwise", "| Who does what | Done when | By | Cost |",
             "| Step | Done when | By | Cost |", "plan.block", "headed Who does what"),
            ("an other way that is no bullet of its shape", "- **Change nothing:** it costs",
             "- Change nothing: it costs", "review.options", "an other way is a bullet")):
        case(f"plan: {name}", variant(old, new, rule, words))
    case("plan: more than seven steps", variant("| 4. The board decides:", eight.rstrip("\n").replace(
        "| 5.", "| 4.", 1) + "\n| 9. The board decides:", "plan.block", "a plan a reader can hold has one to seven"))
    case("plan: a free plan, `It costs: nothing.`, holds", variant(
        "**It costs:** 14 volunteer hours, and nothing from the grant.", "**It costs:** nothing.", None, "",
        src=FIXTURES / "pilot", stem="seed-shelf-2026-04-06"))
    case("plan: a day and month runs forward from the review: a December review's March steps are next year's", variant(
        "(captain review, 2026-03-02)", "(captain review, 2026-12-20)", None, ""))

    # --- the page (R7) ----------------------------------------------------------------------------
    def review_page_unchanged():
        page, unplaced = pl.memo_page(REVIEW / f"{REVIEW_STEM}.md", pl.find_config(REVIEW))
        assert not unplaced and page == (REVIEW / f"{REVIEW_STEM}-memo.html").read_text(encoding="utf-8")
        assert "table.plan" not in page and 'class="plan"' not in page
    case("memo: a page with no `## The plan` stays byte for byte the page main writes", review_page_unchanged)

    def plan_table_only():
        page, _ = pl.memo_page(PLAN / f"{PLAN_STEM}.md", pl.find_config(PLAN))
        assert page.count('<table class="plan">') == 1 and page.count("<table>") == 2, "the plan's table alone"
        assert pl.PLAN_CSS in page and page.index('<table class="plan">') > page.index("<h2>The plan</h2>")
        text = "# A plan with no table (captain review, 2026-03-02)\n\n## The plan\n\nWords.\n\n## Where\n\n| a | b |\n| - | - |\n| 1 | 2 |\n"
        page, _ = page_of(text, work, "notable")
        assert 'class="plan"' not in page and "table.plan" not in page, "a later section's table takes no class"
        text = ("# Notes (proposal, 2026-03-01)\n\n## The plan\n\n| Phase | Owner |\n| --- | --- |\n| 1 | Sam |\n\n"
                "| Who does what | Done when | By | Cost |\n| --- | --- | --- | --- |\n| a | b | 1 May | nothing |\n")
        page, _ = page_of(text, work, "othertable")
        assert page.count('<table class="plan">') == 1 and page.index("<th>Phase</th>") < page.index('class="plan"'), \
            "a table of another header under the heading takes no class; the steps table after it does"
        page, _ = page_of(text.split("\n\n| Who")[0] + "\n", work, "nosteps")
        assert 'class="plan"' not in page and "table.plan" not in page, "no steps table, no class and no CSS"
    case("memo: the plan's steps table alone takes the class, and its CSS is written only with it", plan_table_only)

    def review_bad_config():
        for name, body in (("unready", '{"face": {"glyphs": "glyphs.json"}}'), ("torn", '{"face":'),
                           ("badcut", '{"review": {"plan_from": "soon"}}'), ("list", "[]"),
                           ("extends", '{"extends": "nope.json"}'), ("typed", '{"admiral": 5}')):
            d = work / f"rc-{name}"
            d.mkdir()
            shutil.copy(REVIEW / f"{REVIEW_STEM}.md", d)
            (d / "pitch.json").write_text(body, encoding="utf-8")
            r = run("review", d / f"{REVIEW_STEM}.md")
            assert r.returncode == 0 and r.stdout.strip().endswith("0 finding(s)"), (name, r.returncode, r.stdout, r.stderr)
            assert name == "unready" or "does not read" in r.stderr, (name, r.stderr)
    case("review: a pitch.json that does not read, or is not calibrated, leaves review as it was (no config needed)", review_bad_config)

    def contrast_unreadable():
        root, _ = plan_copy(work, "contrast-int")
        set_config(root, "layout", {"muted": 5})
        got = [m for r, m in pl.check_root(root, pl.find_config(root)) if r == "captain.contrast"]
        assert got and all("cannot read" in m for m in got), got
    case("captain.contrast: a colour that is no text is a finding, never a crash", contrast_unreadable)

    def contrast_hand_page():
        root, _ = plan_copy(work, "contrast-hand")
        set_config(root, "memo", {"dark": dict(pl.DEFAULTS["memo"]["dark"], accent="#4A78C8")})
        page = root / f"{PLAN_STEM}-memo.html"
        page.write_text(page.read_text(encoding="utf-8").replace(pl.MEMO_MARK + "\n", ""), encoding="utf-8")
        assert "captain.contrast" not in findings(root), "a hand-written page paints its own colours"
    case("captain.contrast: a page written by hand is not judged by the config's colours", contrast_hand_page)

    def contrast_old_review():
        root, _ = review_copy(work, "contrast-old")
        set_config(root, "memo", {"dark": dict(pl.DEFAULTS["memo"]["dark"], accent="#4A78C8")})
        page, _ = pl.memo_page(root / f"{REVIEW_STEM}.md", pl.find_config(root))
        (root / f"{REVIEW_STEM}-memo.html").write_text(page, encoding="utf-8")
        assert "captain.contrast" not in findings(root), "an older review's page keeps today's verdict"
    case("captain.contrast: an older review's page is not read (R4)", contrast_old_review)

    # --- the answer form ([renders-s7] (e)) -------------------------------------------------------
    keel = HERE.parents[1] / "keel" / "bin" / "keel"

    def form_feedback():
        if not keel.exists():
            print("  skip the answer form: no keel beside sextant")
            return
        d = work / "form"
        d.mkdir()
        shutil.copy(template, d / "review.md")
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "REGATTA_UNATTENDED", "DISPATCH_"))}
        env["CLAUDE_HOOK_NO_SHEEP"] = "1"
        r = subprocess.run([sys.executable, str(keel), "build", "review.md", "-o", "form.html"], cwd=d, env=env,
                           capture_output=True, text=True, timeout=120)
        assert r.returncode == 0 and (d / "form.html").exists(), (r.returncode, r.stdout, r.stderr)
        page = (d / "form.html").read_text(encoding="utf-8")
        card = page.find('id="card-feedback"')
        words = json.loads(pl.deck_fences(template.read_text(encoding="utf-8"), pl.Config())[0][1])[0]["headline"]
        hits = [m.start() for m in re.finditer(re.escape(html_escape(words)), page)]
        assert card > 0 and hits and all(h < card for h in hits), (card, hits)
    template = HERE.parent / "skills" / "captain" / "TEMPLATE.md"
    case("form: keel's answer form from the template holds no deck words in its feedback card", form_feedback)


def html_escape(text):
    import html
    return html.escape(text, quote=False)


# ------------------------------------------------------------------------------------------------
# commodore: the sent deck (renders S6): its grammar, its links, its builds, its sidecar key
# ------------------------------------------------------------------------------------------------

def group_commodore(scratch):
    print("commodore — the sent deck: links, the widened rules, builds, the sidecar")
    work = scratch / "commodore"
    work.mkdir()
    doc = REVIEW / f"{REVIEW_STEM}.md"
    cfg = pl.find_config(REVIEW)
    com = cfg.commodore_view()
    ink, paper = cfg.layout["ink"], cfg.layout["paper"]
    H = '<h2 style="font-size:88px;line-height:1.05;font-weight:800;width:1560px">The grant pays for ten nights</h2>'
    LINK = '<p style="font-size:40px;line-height:1.3;width:1500px">{}</p>'

    def made(body):
        return pl.Slide(f'<section id="t" style="background:{paper};color:{ink};font-family:\'{cfg.face_family}\', Arial;'
                        f'padding:{cfg.margin}px;display:flex;flex-direction:column;gap:56px">{H}{body}<aside>n</aside></section>',
                        "made.html")

    def grammar():
        ok = made(LINK.format('Read <a href="https://example.com/r">the whole review</a> first'))
        assert pl.problems(ok, "k/t", com) == [], pl.problems(ok, "k/t", com)
        assert rules(pl.markup_problems(ok, cfg)) == {"admiral.markup"}, "the admiral took a link"
        for bad in ('<h2 style="font-size:88px"><a href="https://example.com/r">x</a></h2>',
                    LINK.format('<a href="https://example.com/r" style="font-size:20px">small</a>'),
                    LINK.format('<a href="https://example.com/r" target="_blank">x</a>'),
                    LINK.format('<a href="https://example.com/r"><b>bold</b></a>'),
                    LINK.format('<a>no target</a>'),
                    '<div style="display:flex"><a href="https://example.com/r">bare</a></div>'):
            assert rules(pl.markup_problems(made(bad), com)) == {"commodore.markup"}, bad
    case("grammar: the commodore's <p> holds an <a href> and nothing else does; the admiral refuses it", grammar)

    def hostile_url():
        html = pl.Look(com).link({"text": "x", "url": 'https://example.com/r" onclick="alert(1)'}, 40)
        s = made(html)
        a = next(n for n in s.nodes if n.tag == "a")
        assert set(a.attrs) == {"href"} and "onclick" in a.attrs["href"], a.attrs
        assert 'href="https://example.com/r&quot; onclick=&quot;alert(1)"' in html, html
        # The cut passes only the builder's plain spelling, so this one is still a URL for deck.external.
        assert pl.EXTERNAL_URL.search(pl._commodore_links_cut(html, cfg)), "an escaped quote passed the link cut"
    case("a link's URL holding a quote stays one href, and deck.external still sees it", hostile_url)

    def fit_inline():
        words = "How the network runs a session on a weekday evening, from the first bench to the last"
        plain, linked = made(LINK.format(words)), made(LINK.format(f'<a href="https://example.com/r">{words}</a>'))
        a, b = pl.fit(plain, com)[0].blocks, pl.fit(linked, com)[0].blocks
        assert a == b and a[-1][2] == 2, (a, b)
        assert len(linked.words) == len(plain.words), "link text is not counted as words"
        assert pl.contrast_problems(linked, com) == [], "the link's own text was not read in its paragraph's colour"
    case("the estimate reads an inline link as its paragraph's text: lines, words and contrast alike", fit_inline)

    def link_scheme():
        s = made(LINK.format('<a href="http://example.com/r">plain http</a>'))
        assert rules(pl.problems(s, "k/t", com)) == {"commodore.links"}
        narrow = copy_of(json.loads((REVIEW / "pitch.json").read_text(encoding="utf-8")))
        narrow["commodore"] = {"link_prefixes": ["https://example.org/"]}
        n = pl.Config(narrow, REVIEW).commodore_view()
        assert rules(pl.link_problems(made(LINK.format('<a href="https://example.com/r">x</a>')), n)) == {"commodore.links"}
    case("commodore.links: an http link, or one outside the configured prefixes, is refused on the slide", link_scheme)

    def external():
        root = work / "external"
        shutil.copytree(REVIEW, root)
        deck = root / f"{REVIEW_STEM}-commodore-deck" / "project"
        close = deck / "slides" / "close.html"
        assert not rules(pl.check_folder_deck(deck, pl.find_config(root))), "the passing commodore's link"
        text = close.read_text(encoding="utf-8")
        for bad in (text.replace('href="https://', 'href="http://'), text.replace('<a href="https://example.com/artifact/memo-0003">',
                    "<a href='https://example.com/artifact/memo-0003'>"),
                    text.replace("</aside>", " see https://example.com/x</aside>")):
            close.write_text(bad, encoding="utf-8")
            assert "deck.external" in rules(pl.check_folder_deck(deck, pl.find_config(root))), bad[-200:]
        close.write_text(text, encoding="utf-8")
        admiral = root / f"{REVIEW_STEM}-admiral-deck" / "project"
        a = admiral / "slides" / "close.html"
        a.write_text(a.read_text(encoding="utf-8").replace("</h2>", '</h2><p style="font-size:68px">'
                                                           '<a href="https://example.com/r">x</a></p>'), encoding="utf-8")
        assert "deck.external" in rules(pl.check_folder_deck(admiral, pl.find_config(root))), "an admiral link passed"
    case("deck.external: a commodore's own https link passes; http, another spelling, a URL in text, or a link "
         "on the admiral fail", external)

    def caption_at_32():
        # The fixture commodore.line-at-floor passes one line on three slides at 40 px; at 32 px the
        # same line is small print, and three of it is a running caption.
        slides = [made(LINK.format("Every figure here is in the review.").replace("40px", "32px")).html for _ in range(3)]
        texts = [pl.furniture_texts(h, cfg) for h in slides]
        assert all(("Every figure here is in the review.", True) in t for t in texts), texts[0]
        at_floor = pl.furniture_texts(made(LINK.format("Every figure here is in the review.")).html, cfg)
        assert ("Every figure here is in the review.", False) in at_floor, at_floor
    case("furniture: a line at 40 px is content; the same line at 32 px is small print", caption_at_32)

    def sources():
        def found(body, url):
            return bool(re.search(re.escape(url) + pl.URL_END, body))
        assert found("see https://x.example/a.", "https://x.example/a")
        assert found("[guide](https://x.example/a) and", "https://x.example/a")
        assert not found("see https://x.example/abc", "https://x.example/a"), "a prefix of a longer URL passed"
        assert not found("https://x.example/a.b", "https://x.example/a")
        body = pl.document_body(doc, cfg)
        assert "memo-0003" not in body and "The hall is free" not in body, "the fence's detail and links reach the body"
        assert "memo-0003" in doc.read_text(encoding="utf-8")
    case("link sources: a URL in the body is matched whole; the fence's detail and links are cut from the body", sources)

    # --- builds ----------------------------------------------------------------------------------
    def builds():
        r = run("build", doc, "--check")
        assert r.returncode == 0 and r.stdout.count("slides match") == 2, (r.stdout, r.stderr)
        r = run("build", REVIEW / f"{REVIEW_STEM}-commodore-deck", "--check")
        assert r.returncode == 0 and "6 slides match" in r.stdout, (r.stdout, r.stderr)
        r = run("build", doc, "--deck", "admiral", "--check")
        assert r.returncode == 0 and r.stdout.count("slides match") == 1 and "5 slides" in r.stdout, r.stdout
        r = run("build", REVIEW / f"{REVIEW_STEM}-commodore-deck", "--deck", "admiral", "--check")
        assert r.returncode == 2 and "is the commodore deck" in r.stderr, (r.returncode, r.stderr)
    case("build: a document builds both decks once the commodore exists; --deck picks one; a folder its own", builds)

    def first_commodore():
        root, md = review_copy(work, "firstcom")
        shutil.rmtree(root / f"{REVIEW_STEM}-commodore-deck")
        got = [m for r, m in pl.check_root(root, pl.find_config(root)) if r == "deck.generator-drift"]
        assert len(got) == 1 and "--deck commodore" in got[0], got
        assert run("build", md).returncode == 0 and not (root / f"{REVIEW_STEM}-commodore-deck").exists(), \
            "the default built a commodore nobody asked for"
        r = run("build", md, "--deck", "commodore")
        assert r.returncode == 0 and "a first" in r.stdout, (r.stdout, r.stderr)
        assert not pl.check_root(root, pl.find_config(root))
    case("build: a fence carrying commodore keys and no commodore deck is drift; --deck commodore makes it", first_commodore)

    def all_or_nothing():
        root, md = review_copy(work, "atomic")
        before = {p: p.read_text(encoding="utf-8") for p in root.rglob("slides/*.html")}
        edit_text(md, '"note": "They said so in January."},',
                  '"note": "They said so in January.", "statements": ["5 fixers ready for Thursdays and every one of them '
                  'has run a Saturday bench before", "3 for lamps and radios, 2 for bikes, and all of them '
                  'bring their own tools and their own spare parts from home"]},')
        edit_text(md, '"Recommended: open Thursdays"', '"Recommended: open Thursdays from the nineteenth"')
        r = run("build", md, "--deck", "all")
        assert r.returncode == 1 and "refused" in r.stderr, (r.returncode, r.stderr)
        after = {p: p.read_text(encoding="utf-8") for p in root.rglob("slides/*.html")}
        assert after == before, "a refused build of one deck wrote the other"
    case("build: when one deck refuses, neither is written", all_or_nothing)

    def shapes():
        def crew(change):
            def apply(slides):
                change(next(x for x in slides if x["id"] == "crew"))
            return apply
        for apply, words in ((crew(lambda x: x.update(detail="The hall is free on Thursdays until June.")), "detail is a list"),
                             (crew(lambda x: x.update(links=[{"url": "https://example.com/repair-cafe/guide"}])),
                              "each with its text"),
                             (crew(lambda x: x.update(admiral="no")), "admiral is true or false")):
            root, md = review_copy(work, f"shape-{len(list(work.iterdir()))}")
            text = md.read_text(encoding="utf-8")
            fence = text[text.index("```deck\n") + len("```deck\n"):text.rindex("```")]
            slides = json.loads(fence)
            apply(slides)
            md.write_text(text.replace(fence, json.dumps(slides, ensure_ascii=False) + "\n"), encoding="utf-8")
            r = run("build", md, "--deck", "all")
            assert r.returncode == 1 and words in r.stderr and "Traceback" not in r.stderr, (words, r.stderr)
        root = work / "slidesjson"
        shutil.copytree(PASSING, root)
        shutil.copy(FIXTURES / "pitch.json", root)
        r = run("build", root / f"{STEM}.md", "--deck", "commodore")
        assert r.returncode == 1 and "from the fence alone" in r.stderr, (r.returncode, r.stderr)
    case("build: a detail, a link or an admiral flag of the wrong shape is refused; slides.json builds no commodore", shapes)

    def admiral_flag():
        root, md = review_copy(work, "flag")
        built = pl.build_all(root / f"{REVIEW_STEM}-admiral-deck", pl.find_config(root))
        assert [b[0] for b in built] == ["cover", "queue", "crew", "money", "close"], [b[0] for b in built]
        text = md.read_text(encoding="utf-8")
        fence = text[text.index("```deck"):]
        md.write_text(text.replace(fence, fence.replace('{"id": "', '{"admiral": false, "id": "')), encoding="utf-8")
        try:
            pl.build_all(root / f"{REVIEW_STEM}-admiral-deck", pl.find_config(root))
            raise AssertionError("an admiral deck of no slides was built")
        except SystemExit as e:
            assert "has none" in str(e.code), e.code
        assert not [m for r, m in pl.check_documents(root, pl.find_config(root)) if "admiral deck" in m], \
            "a commodore-only fence was asked for an admiral deck"
        r = run("build", md, "--check")        # the default build asks no admiral deck of that fence either
        assert "has none" not in r.stderr + r.stdout, (r.returncode, r.stdout, r.stderr)
    case("admiral: false leaves a slide out of the admiral; a fence of the commodore's alone builds no admiral", admiral_flag)

    def interpreters():
        root = work / "interp"
        shutil.copytree(REVIEW, root)
        data = json.loads((root / "pitch.json").read_text(encoding="utf-8"))
        data["builder"] = {"extra_interpreters": [sys.executable]}
        (root / "pitch.json").write_text(json.dumps(data), encoding="utf-8")
        assert not pl.check_root(root, pl.find_config(root)), "the subprocess build of a clean root drifted"
        money = root / f"{REVIEW_STEM}-commodore-deck" / "project" / "slides" / "money.html"
        money.write_text(money.read_text(encoding="utf-8").replace("ten nights", "ten evenings"), encoding="utf-8")
        drift = [m for r, m in pl.check_root(root, pl.find_config(root)) if r == "deck.generator-drift"]
        assert len(drift) == 2 and all("money" in m for m in drift), drift
    case("deck.generator-drift: this interpreter in-process, each extra one as a subprocess, both reporting", interpreters)

    # --- config, claims, exemptions, the sidecar ---------------------------------------------------
    def config_refused():
        for section, word in ((None, "commodore is None"),
                              ({"max_words": "50"}, "commodore.max_words"), ({"min_font_px": 0}, "commodore.min_font_px"),
                              ({"link_prefixes": ["http://"]}, "commodore.link_prefixes"),
                              ({"link_prefixes": []}, "commodore.link_prefixes")):
            root = work / f"cfg-{len(list(work.iterdir()))}"
            shutil.copytree(REVIEW, root)
            data = json.loads((root / "pitch.json").read_text(encoding="utf-8"))
            data["commodore"] = section
            (root / "pitch.json").write_text(json.dumps(data), encoding="utf-8")
            r = run("check", root)
            assert r.returncode == 2 and word in r.stderr and "Traceback" not in r.stderr, (section, r.stderr[-300:])
    case("config: a commodore limit that is no whole number, or a link prefix that is not https, exits 2", config_refused)

    def old_suffixes():
        root = work / "oldlist"
        shutil.copytree(REVIEW, root)
        data = json.loads((root / "pitch.json").read_text(encoding="utf-8"))
        data["naming"] = {"folder_deck_suffixes": ["-deck", "-admiral-deck"]}
        (root / "pitch.json").write_text(json.dumps(data), encoding="utf-8")
        assert "commodore" in {k for _, _, k in pl.renders(root, pl.find_config(root))}
        c = root / f"{REVIEW_STEM}-commodore-deck" / "project" / "slides" / "crew.html"
        c.write_text(c.read_text(encoding="utf-8").replace("font-size:40px", "font-size:36px"), encoding="utf-8")
        assert "commodore.type-floor" in rules(pl.check_root(root, pl.find_config(root)))
    case("naming: an adopter's suffix list written before the commodore still has its deck checked", old_suffixes)

    def claims_table():
        root = work / "pins"
        shutil.copytree(REVIEW, root)
        data = json.loads((root / "pitch.json").read_text(encoding="utf-8"))
        del data["claims"]["commodore_must_appear"]
        (root / "pitch.json").write_text(json.dumps(data), encoding="utf-8")
        got = [m for r, m in pl.check_claims(root, pl.find_config(root)) if r == "claims.table"]
        assert len(got) == 1 and "no commodore_must_appear entry" in got[0], got
        shutil.rmtree(root / f"{REVIEW_STEM}-commodore-deck")
        data["claims"]["commodore_must_appear"] = {REVIEW_STEM: ["$6K"]}
        (root / "pitch.json").write_text(json.dumps(data), encoding="utf-8")
        got = [m for r, m in pl.check_claims(root, pl.find_config(root)) if r == "claims.table"]
        assert got == [f"commodore_must_appear names {REVIEW_STEM}, which has no commodore render"], got
    case("claims.table: a commodore with no pins, and pins with no commodore", claims_table)

    def exemption_kept():
        root = work / "exempt"
        shutil.copytree(REVIEW, root)
        data = json.loads((root / "pitch.json").read_text(encoding="utf-8"))
        data["admiral"] = {"headline_exempt": {f"{REVIEW_STEM}/options": "a slide only the sent deck carries"}}
        (root / "pitch.json").write_text(json.dumps(data), encoding="utf-8")
        assert pl.check_exemptions(root, pl.find_config(root)) == []
    case("admiral.exemption-stale: an exemption for a slide only the commodore carries is not stale", exemption_kept)

    def sidecar():
        good = json.loads((PASSING / f"{STEM}.pitch.json").read_text(encoding="utf-8"))
        deck = {"url": "https://example.com/artifact/deck-0004", "first_published": "2026-02-03",
                "type_url": "https://example.com/type/slides"}
        assert pl.sidecar_problems(dict(good, published=dict(good["published"], commodore_deck=deck)), f"{STEM}.md") == []
        bare = dict(deck)
        del bare["type_url"]
        got = pl.sidecar_problems({"published": {"commodore_deck": bare}}, f"{STEM}.md")
        assert got == ["published.commodore_deck lacks type_url"], got
        root = work / "stalecom"
        shutil.copytree(REVIEW, root)
        side = root / f"{REVIEW_STEM}.pitch.json"
        data = json.loads(side.read_text(encoding="utf-8"))
        data["published"]["commodore_deck"] = deck
        side.write_text(json.dumps(data), encoding="utf-8")
        assert pl.check_sidecars(root, pl.find_config(root)) == []
        r = run("renders", root / f"{REVIEW_STEM}.md")
        assert "deck-0004" in r.stdout and r.stdout.index("memo") < r.stdout.index("commodore deck"), r.stdout
        shutil.rmtree(root / f"{REVIEW_STEM}-commodore-deck")
        stale = [m for r, m in pl.check_sidecars(root, pl.find_config(root)) if r == "sidecar.stale"]
        assert len(stale) == 1 and "published.commodore_deck" in stale[0], stale
    case("sidecar: published.commodore_deck's shape, its URL in pitch renders, and a gone commodore is stale", sidecar)

    def calibrate_both():
        def measure(page, c, budget_ms=15000, shot=None):
            slides = {}
            for html in re.findall(r"<section\b.*?</section>\n", page, re.S):
                s = pl.Slide(html, "x.html")
                f, column, _, top = pl.fit(s, c)
                slides[s.section.attrs["id"]] = {"blocks": [{"tag": b[0], "text": b[1], "lines": b[2], "height": b[3],
                                                             "font": "Source Sans 3", "size": 0} for b in f.blocks],
                                                 "column": column, "top": top}
            measure.pages += 1
            return {"slides": slides}
        measure.pages = 0
        with canned(measure):
            r = run("calibrate", "render", REVIEW)
        assert r.returncode == 0 and measure.pages == 2 and f"{REVIEW_STEM}-commodore-deck: estimate" in r.stdout, \
            (r.returncode, r.stdout[-400:], r.stderr[-400:])
    case("calibrate render: the commodore's slides are laid out too", calibrate_both)


def group_fence_index(scratch):
    print("fence and index — chart evidence, unknown visuals, order merge, torn index, lone escapes")
    work = scratch / "fence-index"
    work.mkdir()
    cfg = pl.find_config(REVIEW)

    def fence_with(doc, change):
        text = doc.read_text(encoding="utf-8")
        fence = pl.deck_fences(text, cfg)[0][1]
        deck = json.loads(fence)
        change(deck)
        doc.write_text(text.replace(fence, json.dumps(deck, ensure_ascii=False)), encoding="utf-8")

    def written(root):
        return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if "-deck" in str(p) and p.is_file()}

    def charts():
        pair = {"kind": "bars", "table": "Month", "metric": "Saturday visits", "rows": [
            {"label": "November", "value": "112"}, {"label": "January", "value": "124"}]}
        n = 0
        for sid in ("crew", "options"):             # a slide both decks carry, and a sent-only one
            for chart in ({"kind": "bars"}, dict(pair, rows=5), dict(pair, rows=[
                    {"label": "November", "value": "124"}, {"label": "January", "value": "112"}])):
                for absent in (False, True):
                    n += 1
                    root, doc = review_copy(work, f"charts-{n}")
                    if absent:
                        for kind in ("admiral", "commodore"):
                            shutil.rmtree(root / f"{REVIEW_STEM}-{kind}-deck")
                    fence_with(doc, lambda deck: next(s for s in deck if s["id"] == sid).update(visual=chart))
                    before = written(root)
                    for args in ((), ("--deck", "admiral"), ("--deck", "commodore"), ("--deck", "all"), ("--check",)):
                        r = run("build", doc, *args)
                        assert r.returncode == 1 and f"commodore.evidence · {sid} · " in r.stderr, (args, r.stderr)
                        assert "visual is an object" not in r.stderr, r.stderr
                    assert written(root) == before, "a refused chart left something on disk"
                    for target in (doc, root):
                        r = run("check", target, "--json")
                        got = [f["message"] for f in json.loads(r.stdout) if f["rule"] == "commodore.evidence"]
                        assert r.returncode == 1 and len(got) == 1 and got[0].startswith(f"{doc.name}: {sid}: "), (absent, got)
    case("bars: malformed or uncited, on a spoken or a sent-only slide, in every build and check, "
         "with renders stale or absent, and nothing written", charts)

    def charts_content_file():
        root = work / "charts-json"
        shutil.copytree(PASSING, root)
        shutil.copy(FIXTURES / "pitch.json", root)
        words = root / f"{STEM}-admiral-deck" / "slides.json"
        deck = json.loads(words.read_text(encoding="utf-8"))
        deck[0]["visual"] = {"kind": "bars"}
        words.write_text(json.dumps(deck), encoding="utf-8")
        before = written(root)
        for chart in ({"kind": "bars"}, {"kind": "bars", "table": "Route", "metric": "Trips",
                       "rows": [{"label": "North", "value": "12"}, {"label": "South", "value": "7"}]}):
            deck[0].update(visual=chart, admiral=False)
            words.write_text(json.dumps(deck), encoding="utf-8")
            r = run("build", root / f"{STEM}-admiral-deck")
            assert r.returncode == 1 and pl.NO_CHARTS in r.stderr, (r.returncode, r.stderr)
        before[str(words.relative_to(root))] = words.read_bytes()
        assert written(root) == before
    case("bars: a content file's are refused by the same name, nothing written", charts_content_file)

    def unknown_and_nonstring():
        for kind in ("pie", ""):
            msg = pl._visual_shape({"kind": kind})
            assert msg and "not supported" in msg, (kind, msg)
        for kind in (["bars"], {"a": 1}, None, 3):
            msg = pl._visual_shape({"kind": kind})
            assert msg and "visual is an object" in msg, (kind, msg)
        for bad in (None, "bars", ["bars"], 42):
            msg = pl._visual_shape(bad)
            assert msg and "visual is an object" in msg, (bad, msg)
        for change, want in (
            (lambda deck: next(s for s in deck if s["id"] == "crew").update(visual={"kind": "pie", "src": "x.svg"}),
             "is not supported"),
            (lambda deck: next(s for s in deck if s["id"] == "crew").update(visual={"kind": ["bars"]}),
             "visual is an object"),
        ):
            root, doc = review_copy(work, f"pending-{len(list(work.iterdir()))}")
            fence_with(doc, change)
            before = written(root)
            r = run("build", doc)
            assert r.returncode == 1 and want in r.stderr and "Traceback" not in r.stderr, (want, r.stderr)
            assert written(root) == before
    case("unknown or non-string kinds are refused before any write", unknown_and_nonstring)

    def sent_only_first():
        root, doc = review_copy(work, "sentonly")
        for kind in ("admiral", "commodore"):
            shutil.rmtree(root / f"{REVIEW_STEM}-{kind}-deck")
        fence_with(doc, lambda deck: [s.update(admiral=False) for s in deck])
        r = run("build", doc, "--check")
        assert r.returncode == 1 and "is not built yet" in r.stderr, (r.returncode, r.stderr)
        assert not (root / f"{REVIEW_STEM}-commodore-deck").exists()
        r = run("build", doc)
        assert r.returncode == 0 and "6 slides written" in r.stdout, (r.returncode, r.stdout, r.stderr)
        assert not (root / f"{REVIEW_STEM}-admiral-deck").exists(), "a spoken deck of no slides"
        assert (root / f"{REVIEW_STEM}-commodore-deck" / "project" / "deck.json").exists()
        assert run("build", doc, "--check").returncode == 0
    case("build: a first plain build of a fence with no spoken slide writes the sent deck", sent_only_first)

    def order_merge():
        assert pl.merged_order(["a", "b", "c"], ["a", "b", "c", "d"]) == ["a", "b", "c", "d"]
        assert pl.merged_order(["c", "a", "b"], ["a", "x", "b", "c"]) == ["c", "a", "x", "b"]
        assert pl.merged_order(["a", "b", "c"], ["x", "a", "c"]) == ["x", "a", "c"]
        assert pl.merged_order(["a", "b", "a"], ["a", "b"]) == ["a", "b"]
        root, doc = review_copy(work, "order")
        index = root / f"{REVIEW_STEM}-commodore-deck" / "project" / "deck.json"
        data = json.loads(index.read_text(encoding="utf-8"))
        data["order"] = [data["order"][-1]] + data["order"][:-1]       # the person's own order: close first
        data["title"] = "Mine"
        data["lists"] = "css"
        index.write_text(json.dumps(data), encoding="utf-8")
        extra = {"id": "extra", "admiral": False, "headline": "Saturdays see 124 visits",
                 "statements": ["80 finished repairs"], "note": "Door tally."}
        fence_with(doc, lambda deck: deck.insert(len(deck) - 1, extra))
        r = run("build", doc)
        assert r.returncode == 0, r.stderr
        got = json.loads(index.read_text(encoding="utf-8"))
        assert got["title"] == "Mine" and got["lists"] == "css" and got["order"][0] == "close", got
        assert got["order"].index("extra") == got["order"].index("options") + 1, got["order"]
        assert not pl.check_root(root, pl.find_config(root))
        # drop the slide and its file on disk: order follows, metadata and hand order stay
        fence_with(doc, lambda deck: deck.remove(next(s for s in deck if s["id"] == "extra")))
        (root / f"{REVIEW_STEM}-commodore-deck" / "project" / "slides" / "extra.html").unlink()
        r = run("build", doc)
        assert r.returncode == 0, r.stderr
        got = json.loads(index.read_text(encoding="utf-8"))
        assert "extra" not in got["order"] and got["order"][0] == "close" and got["title"] == "Mine" and got["lists"] == "css", got
        assert not pl.check_root(root, pl.find_config(root))
        # duplicate id in order: check reports deck.index, build deduplicates it
        got["order"].append("cover")
        index.write_text(json.dumps(got), encoding="utf-8")
        assert "deck.index" in rules(pl.check_folder_deck(index.parent, cfg))
        r = run("build", doc, "--check")
        assert r.returncode == 1 and "deck.index" in r.stderr, (r.stdout, r.stderr)
        assert run("build", doc).returncode == 0
        assert run("build", doc, "--check").returncode == 0
        deduped = json.loads(index.read_text(encoding="utf-8"))["order"]
        assert len(deduped) == len(set(deduped)) and deduped[0] == "close", deduped
        assert not pl.check_root(root, pl.find_config(root))
    case("build: added, dropped and duplicate ids merge into deck.json, preserving hand order and metadata", order_merge)

    def index_kept_whole():
        root, doc = review_copy(work, "cut-short")
        index = root / f"{REVIEW_STEM}-commodore-deck" / "project" / "deck.json"
        data = json.loads(index.read_text(encoding="utf-8"))
        data["order"].remove("crew")
        index.write_text(json.dumps(data), encoding="utf-8")
        index.chmod(0o640)
        before, real = index.read_bytes(), Path.write_bytes

        def cut(path, raw):
            real(path, raw[:20])
            raise OSError("no space left")
        with mock.patch.object(Path, "write_bytes", cut):
            r = run("build", doc)
        assert r.returncode == 2 and "no space left" in r.stderr, (r.returncode, r.stderr)
        assert index.read_bytes() == before and not list(index.parent.glob("*.tmp")), "a failed write cut the index short"
        assert run("build", doc).returncode == 0
        assert "crew" in json.loads(index.read_text(encoding="utf-8"))["order"] and index.stat().st_mode & 0o777 == 0o640
        index.unlink()
        r = run("build", doc, "--check")
        assert r.returncode == 1 and "deck.index" in r.stderr, "a missing index passed --check"
    case("build: a write that fails partway leaves deck.json whole, its mode kept; --check names an index to write",
         index_kept_whole)

    def torn_index():
        root, doc = review_copy(work, "torn-index")
        index = root / f"{REVIEW_STEM}-commodore-deck" / "project" / "deck.json"
        good = index.read_text(encoding="utf-8")
        cases = ("{not json", "[]", '{"v": 4, "order": 5}', '{"v": 4, "order": [[1]]}', '{"v": 4, "order": []}',
                 '{"v": 3, "order": ["cover"]}', '{"v": true, "order": ["cover"]}', "[" * 200000,
                 '{"v": 4, "order": ["cover"], "sections": [1]}', '{"v": 4, "order": ["cover"], "faces": ["x"]}')
        for torn in cases:
            index.write_text(torn, encoding="utf-8")
            before = written(root)
            r = run("check", root)
            assert r.returncode == 1 and "deck.index" in r.stdout and "Traceback" not in r.stderr, (torn[:20], r.stdout[-200:], r.stderr[-200:])
            for args in ((), ("--check",)):
                r = run("build", doc, *args)
                assert r.returncode == 1 and "deck.index" in r.stderr and "delete it and rebuild" in r.stderr, (torn[:20], args, r.stderr[-300:])
                assert written(root) == before, f"build over torn index changed files: {torn[:20]}"
        # portable RecursionError at the decoder boundary (traps-portable)
        index.write_text(good, encoding="utf-8")
        before = written(root)
        with mock.patch.object(pl.json, "loads", side_effect=RecursionError("depth")):
            data, why = pl.read_deck_index(index, index.parent.parent.name, cfg)
            assert data is None and "does not read" in why, why
        assert written(root) == before
        # following the repair instruction: deleting a torn index lets the next build recreate it
        index.unlink()
        assert run("build", doc).returncode == 0 and index.exists()
        assert not pl.check_root(root, pl.find_config(root))
    case("torn or malformed deck.json: check reports deck.index, build exits 1 leaving files untouched until repaired",
         torn_index)

    def bad_second_deck():
        root, doc = review_copy(work, "bad-second")
        fence_with(doc, lambda deck: next(s for s in deck if s["id"] == "crew").update(
            statements=["5 fixers ready on Thursdays", "3 for lamps and radios, 2 for bikes"]))
        com_index = root / f"{REVIEW_STEM}-commodore-deck" / "project" / "deck.json"
        com_index.write_text("{not json", encoding="utf-8")
        before = written(root)
        for args in ((), ("--deck", "all")):
            r = run("build", doc, *args)
            assert r.returncode == 1 and "deck.index" in r.stderr and "delete it and rebuild" in r.stderr, (args, r.stderr)
            assert written(root) == before, "a bad second deck's index let the first deck write"
    case("build: a torn index on the second deck leaves the first deck's slides and index untouched", bad_second_deck)

    def odd_index():
        root, _ = review_copy(work, "odd-index")
        index = root / f"{REVIEW_STEM}-commodore-deck" / "project" / "deck.json"
        good = json.loads(index.read_text(encoding="utf-8"))
        for odd in ({"sections": []}, {"sections": [1]}, {"sections": {"a": "b"}}, {"sections": {"a": {}}},
                    {"sections": {"a": {"start": None}}}, {"sections": {"a": {"start": [1]}}},
                    {"sections": {"a": {"start": []}}}, {"sections": {"a": {"start": {}}}},
                    {"faces": []}, {"faces": ["x"]}, {"faces": {"a": "b"}}, {"faces": {"a": {"href": 5}}},
                    {"faces": {"a": {"src": 5}}}, {"order": good["order"] + ["cover"]}):
            index.write_text(json.dumps(dict(good, **odd)), encoding="utf-8")
            assert "deck.index" in rules(pl.check_folder_deck(index.parent, cfg)), odd
        index.write_text(json.dumps(dict(good, sections={"a": {"start": "cover", "title": "A"}},
                                         faces={"body": {"family": "Arial", "href": None}})), encoding="utf-8")
        assert not pl.check_folder_deck(index.parent, cfg)
    case("deck.index: odd sections, odd faces and duplicate ids are findings, never tracebacks; null href passes", odd_index)

    def half_escapes():
        root, doc = review_copy(work, "half-escape")
        text = doc.read_text(encoding="utf-8")
        old = '"The Thursday crew can start"'
        assert text.count(old) == 1
        doc.write_text(text.replace(old, '"The Thu\\ud83drday crew can start"'), encoding="utf-8")
        held = written(root)
        r = run("build", doc)
        assert r.returncode == 1 and "crew: holds half of a character's escape" in r.stderr, (r.stdout, r.stderr)
        assert held == written(root), "a refused build wrote a slide"
        # a real process: the in-process run prints to StringIO, which accepts what a UTF-8 stream refuses
        doc.write_text(text.replace('"id": "crew"', '"id": "cr\\ud83dew"'), encoding="utf-8")
        for extra in ([], ["--json"]):
            r = subprocess.run([sys.executable, str(PITCH), "check", str(root), *extra], capture_output=True, text=True,
                               stdin=subprocess.DEVNULL, env=dict(os.environ, PYTHONIOENCODING="utf-8"))
            assert r.returncode == 1 and "ud83d" in r.stdout and "Traceback" not in r.stderr, (extra, r.stderr[-400:])
    case("half of a character's escape is refused by slide with nothing written, and check prints it cleanly", half_escapes)

    def torn_title():
        root, doc = review_copy(work, "torn-title")
        index = root / f"{REVIEW_STEM}-commodore-deck" / "project" / "deck.json"
        for title, raw in (("x\ud83d", '"x\\ud83d"'), ("caf\u00e9", '"caf\u00e9"')):
            data = json.loads(index.read_text(encoding="utf-8"))
            data.update(title=title, order=[x for x in data["order"] if x != "money"])
            index.write_text(json.dumps(data), encoding="utf-8")
            r = run("build", doc)
            assert r.returncode == 0, r.stderr
            assert raw in index.read_text(encoding="utf-8"), index.read_text(encoding="utf-8")
            got = json.loads(index.read_text(encoding="utf-8"))
            assert got["title"] == title and "money" in got["order"], got
    case("build: an index whose title holds half an escape is merged, never emptied", torn_title)

    def defined_once():
        for path in (Path(pl.__file__), PITCH):
            names = [n.name for n in ast.parse(path.read_text(encoding="utf-8")).body
                     if isinstance(n, (ast.FunctionDef, ast.ClassDef))]
            assert len(names) == len(set(names)), (path.name, sorted({n for n in names if names.count(n) > 1}))
    case("pitchlib and pitch define each function once: a second one silently replaces the first", defined_once)

    def old_decks():
        for root, stem, kinds in ((PASSING, STEM, ("admiral",)), (REVIEW, REVIEW_STEM, ("admiral", "commodore")),
                                  (PLAN, PLAN_STEM, ("admiral",))):
            c = pl.find_config(root)
            for kind in kinds:
                deck_dir = root / f"{stem}-{kind}-deck"
                for sid, built_html, _ in pl.build_all(deck_dir, c):
                    assert (deck_dir / "project" / "slides" / f"{sid}.html").read_text(encoding="utf-8") == built_html, (
                        root.name, kind, sid)
    case("existing decks build byte for byte as before", old_decks)


ASSET = "https://assets.example.org/"
SHOT = {"kind": "image", "url": ASSET + "benches.png?w=2&h=1", "alt": 'The "Thursday" benches'}


def sent_visual_edits(root, **changes):
    """The review's fence with CHANGES made to slides by id, its asset host set; nothing built."""
    set_config(root, "publish", {"asset_host": "assets.example.org"})
    doc, cfg = root / f"{REVIEW_STEM}.md", pl.find_config(REVIEW)
    text = doc.read_text(encoding="utf-8")
    fence = pl.deck_fences(text, cfg)[0][1]
    deck = json.loads(fence)
    for s in deck:
        s.update(changes.get(s["id"], {}))
    doc.write_text(text.replace(fence, json.dumps(deck)), encoding="utf-8")
    return doc


def sent_deck(work, name, crew, body="", claims=None):
    """A copy of the review with its `crew` slide changed, BODY put above the fence and the claims set, both decks built."""
    root, doc = review_copy(work, name)
    sent_visual_edits(root, crew=crew)
    if body:
        edit_text(doc, "```deck", f"{body}\n\n```deck")
    if claims:
        set_config(root, "claims", claims)
    r = run("build", doc)
    assert r.returncode == 0, r.stderr
    return root, doc


def group_sent_visuals(scratch):
    print("sent visuals — the key callout and the hosted image: layout, shape, source, drift")
    work = scratch / "sent-visuals"
    work.mkdir()
    raw = copy_of(pl.find_config(REVIEW).raw)
    raw["publish"]["asset_host"] = "assets.example.org"
    com = pl.Config(raw, REVIEW).commodore_view()
    look = pl.Look(com)

    def drawn(index=1, **kw):
        s = dict({"id": "x", "headline": "Thursdays see more people", "statements": ["5 fixers ready", "31 turned away"],
                  "note": "n"}, **kw)
        assert pl._slide_shape(s) is None, pl._slide_shape(s)
        slide = pl.Slide(look.commodore_html(s, index, 5), "x.html")
        assert pl.problems(slide, "t/x", com) == [], pl.problems(slide, "t/x", com)
        img = next((n for n in slide.nodes if n.tag == "img"), None)
        return slide, img and (img.style["width"], img.style["height"])

    def layouts():
        assert drawn(key="Open on Thursdays")[1] is None
        assert drawn(visual=SHOT)[1] == drawn(visual=SHOT, key="Open on Thursdays")[1] == ("820px", "560px")
        assert drawn(visual=dict(SHOT, wide=True))[1][0] == drawn(visual=SHOT, statements=[])[1][0] == "1664px"
        assert drawn(visual=SHOT, statements=[], key="Open on Thursdays")[1][0] == "820px", "a key is text beside it"
        # a cover keeps its art in its own column, `wide` or not, its title in the text's
        for v in (SHOT, dict(SHOT, wide=True)):
            slide, size = drawn(0, headline="Thursdays are open", visual=v, statements=["For the group"])
            assert size == ("820px", "560px") and slide.headings[0].style["width"] == "780px"
        for index, kw in ((1, {}), (0, {"headline": "Thursdays are open"}), (1, {"statements": []})):
            plain, capped = (int(drawn(index, visual=dict(SHOT, **c), **kw)[1][1][:-2]) for c in (
                {}, {"caption": "A sample evening: benches set out, lamps lit, doors open, nobody pictured"}))
            assert 120 <= capped <= plain, (index, plain, capped)
        assert int(drawn(visual=dict(SHOT, caption="A sample evening", wide=True))[1][1][:-2]) < 560
        slide = drawn(visual=SHOT, detail=["Until June."], links=[{"text": "The guide", "url": "https://example.com/g"}])[0]
        assert "Until June." in slide.visible and [a for a in slide.nodes if a.tag == "a"] and slide.note == "n"
        assert next(n for n in slide.nodes if n.tag == "img").attrs["alt"] == SHOT["alt"]
        assert drawn(visual=dict(SHOT, alt="Q&amp;A at 5 &lt; 6"))[0].nodes and "Q&amp;A at 5 &lt; 6" in drawn(
            visual=dict(SHOT, alt="Q&amp;A at 5 &lt; 6"))[0].html, "an alt's entity is escaped once"
        try:
            look.commodore_html({"id": "x", "headline": "Thursdays see more people", "note": "", "visual": dict(SHOT, wide=True),
                                 "statements": ["A line that goes on for long enough to need a second row of its own"] * 3,
                                 "detail": ["More."] * 3}, 1, 5)
            raise AssertionError("an image with no room was drawn")
        except SystemExit as e:
            assert "for its image, under the 120px it needs: cut the text" in str(e), e
        for tall, fits in ((119, False), (120, True)):
            own = copy_of(raw)
            own["layout"]["commodore"]["visual_h"] = tall
            s = {"id": "x", "headline": "Thursdays see more people", "statements": ["s"], "note": "", "visual": SHOT}
            try:
                page = pl.Look(pl.Config(own, REVIEW).commodore_view()).commodore_html(s, 1, 5)
                assert fits and "height:120px" in page, tall
            except SystemExit as e:
                assert not fits and "visual_h is 119px, under the 120px" in str(e), e
    case("layout: a key alone and beside an image; cover, side, wide and an empty text column; caption room", layouts)

    def tints():
        for index, ground in ((1, "#F6F7F9"), (2, "#FFFFFF")):      # the slide ground the slide does not have
            assert f"background:{ground};padding:20px 32px" in drawn(index, key="Open on Thursdays")[0].html
        own = copy_of(raw)
        own["layout"]["commodore"]["tint"] = "#ABCDEF"
        view = pl.Config(own, REVIEW).commodore_view()
        s = {"id": "x", "headline": "Thursdays see more people", "statements": [], "key": "Open", "note": ""}
        got = pl.problems(pl.Slide(pl.Look(view).commodore_html(s, 1, 5), "x.html"), "t/x", view)
        assert rules(got) == {"commodore.palette"}, got
        faint = drawn(key="Open on Thursdays")[0].html.replace("12px solid #2F6FDB", "12px solid #C9CED8")
        assert "commodore.contrast" in rules(pl.problems(pl.Slide(faint, "x.html"), "t/x", com)), "a callout's edge"
        wide = drawn(key="Open on Thursdays")[0].html.replace("width:1424px", "width:1430px")
        assert "commodore.fit.width" in rules(pl.problems(pl.Slide(wide, "x.html"), "t/x", com)), "padding and edge count"
    case("callout: its ground differs from the slide's; palette, contrast and fit bind it", tints)

    def shapes():
        def says(**kw):
            return pl._slide_shape(dict({"id": "x", "headline": "h", "statements": ["s"]}, **kw)) or ""
        assert says(key=" ".join(["word"] * 14)) == "" and "15 words" in says(key=" ".join(["word"] * 15))
        assert says(key="<b>one</b> &amp; " + "w " * 12) == "", "a tag is no word"
        assert "19 words" in says(key="Stop when n < 5 and we have a lot more words than fourteen in here > 3 ok")
        for bad in ("", "  ", "&nbsp;", None, 7, ["a"]):
            assert "key is the slide's key point" in says(key=bad), bad
        graphic = {"kind": "track", "values": [1], "of": 2}
        assert "a key and a graphic do not share a slide" in says(key="Open", graphic=graphic)
        assert "a graphic or a visual, not both" in says(visual=SHOT, graphic=graphic)
        for change, want in (({"url": ""}, "has a url"), ({"alt": " "}, "has a url"), ({"alt": 3}, "has a url"),
                             ({"wide": "yes"}, "true or false"), ({"caption": ""}, "caption is a line"),
                             ({"src": "a.png"}, "takes no src")):
            assert want in says(visual=dict(SHOT, **change)), change
        shown = {"headline": "h", "statements": [], "key": "By 9 March", "visual": dict(SHOT, alt="14 March", caption="$3K")}
        assert pl._screen(shown, "commodore")[-2:] == ["By 9 March", "$3K"], "an alt states no anchor"
        said = " ".join(pl._screen(shown, "admiral"))
        assert "9 March" not in said and "$3K" not in said
    case("fence: 14 key words, never 15; a graphic conflicts; an image's keys; the caption and key are read, not the alt", shapes)

    def prose_limits():
        # a key's and a caption's words and blocks count as the slide's own do: 50 words, 6 blocks
        def fired(**kw):
            s = dict({"id": "x", "headline": "Thursdays see more people", "note": ""}, **kw)
            return rules(pl.problems(pl.Slide(look.commodore_html(s, 1, 5), "x.html"), "t/x", com))
        lines = ["one two three four five six seven eight nine ten eleven twelve"] * 3      # 36, and the title's 4
        ten, eleven = " ".join(["word"] * 10), " ".join(["word"] * 11)
        for shape in (lambda text: {"key": text}, lambda text: {"visual": dict(SHOT, caption=text)}):
            assert "commodore.words" not in fired(statements=lines, **shape(ten))
            assert "commodore.words" in fired(statements=lines, **shape(eleven))
            assert "commodore.statements" not in fired(statements=["one"] * 3, detail=["two"] * 2, **shape("Open"))
            assert "commodore.statements" in fired(statements=["one"] * 3, detail=["two"] * 3, **shape("Open"))
    case("density: a key and a caption count in the slide's 50 words and 6 blocks", prose_limits)

    def sources():
        bad = ["http://assets.example.org/a.png", "//assets.example.org/a.png", "a.png", "data:image/png;base64,AA",
               "https://media.example.org/a.png", "https://assets.example.org.evil.example/a.png",
               ASSET[:-1] + "@" + "evil.example/a.png", "https://assets.example.org:8443/a.png",
               "HTTPS://assets.example.org/a.png", " " + ASSET + "a.png", ASSET + "a b.png", ASSET + "a\tb.png",
               ASSET + "a\u00a0b.png", ASSET + "a.png\" onerror=\"x", ASSET + "a'b.png", ASSET + "<a>.png", ASSET + "\\a.png"]
        good = drawn(visual=SHOT)[0].html
        src = 'src="' + SHOT["url"].replace("&", "&amp;") + '"'
        none = pl.Config(dict(raw, publish=dict(raw["publish"], asset_host="")), REVIEW).commodore_view()
        assert src in good and "asset_host is not set" in pl.problems(pl.Slide(good, "x.html"), "t/x", none)[0][1]
        for amp in ("&amp;", "&#38;"):            # a URL written as HTML builds the source a plain `&` builds
            assert src in drawn(visual=dict(SHOT, url=SHOT["url"].replace("&", amp)))[0].html, amp
        bad.append(ASSET + "a.png&quot; onerror=&quot;x")
        for url in bad:
            built = pl.Slide(look.commodore_html({"id": "x", "headline": "Thursdays see more people", "statements": ["s"],
                                                  "note": "", "visual": dict(SHOT, url=url)}, 1, 5), "x.html")
            disk = pl.Slide(good.replace(src, 'src="' + url.replace('"', "&quot;") + '"'), "x.html")
            for slide in (built, disk):
                assert "commodore.image" in rules(pl.problems(slide, "t/x", com)), url
        for old, new in ((src, ""), (src, src + ' src="https://evil.example/a.png"'), (src, src + ' srcset="b.png 2x"'),
                         (' alt="The &quot;Thursday&quot; benches"', ""), ("height:560px;", ""), ("width:820px;", ""),
                         ("object-fit:cover", "object-fit:cover;opacity:0")):
            assert old in good
            assert "commodore.markup" in rules(pl.problems(pl.Slide(good.replace(old, new, 1), "x.html"), "t/x", com)), new
        # on the admiral neither shape exists, and SVG stays out of both decks
        spoken = pl.Config(raw, REVIEW)
        assert "admiral.markup" in rules(pl.problems(pl.Slide(good, "x.html"), "t/x", spoken))
        svg = good.replace("<aside>", '<svg width="9" height="9" viewBox="0 0 9 9"></svg><aside>')
        assert "commodore.markup" in rules(pl.problems(pl.Slide(svg, "x.html"), "t/x", com))
    case("image: https on the asset host alone, at build and on disk; lookalikes, spaces and quotes refused", sources)

    def build_and_drift():
        root, doc = review_copy(work, "built")
        admiral = {p.name: p.read_bytes() for p in (root / f"{REVIEW_STEM}-admiral-deck").rglob("*.html")}
        sent_visual_edits(root, crew={"key": "Thursdays start with 5 fixers"}, money={"visual": SHOT})
        r = run("build", doc)
        assert r.returncode == 0, r.stderr
        assert pl.check_root(root, pl.find_config(root)) == [], pl.check_root(root, pl.find_config(root))
        assert admiral == {p.name: p.read_bytes() for p in (root / f"{REVIEW_STEM}-admiral-deck").rglob("*.html")}
        set_config(root, "builder", {"require_content_file": False})
        slides = root / f"{REVIEW_STEM}-commodore-deck" / "project" / "slides"
        for sid, old, new in (("crew", "Thursdays start with", "Thursdays began with"), ("money", "benches.png", "hall.png")):
            before = (slides / f"{sid}.html").read_text(encoding="utf-8")
            edit_text(slides / f"{sid}.html", old, new)
            got = pl.check_root(root, pl.find_config(root))
            assert rules(got) == {"deck.generator-drift"}, (sid, got)
            (slides / f"{sid}.html").write_text(before, encoding="utf-8")
        text = doc.read_text(encoding="utf-8")
        doc.write_text(text.replace("benches.png", "hall.png"), encoding="utf-8")
        assert "deck.generator-drift" in rules(pl.check_root(root, pl.find_config(root))), "a changed source"
        # the fence gone: a deck holding either shape owes one, whatever the project requires; a plain deck does not
        whole = pl.deck_fences(text, pl.find_config(root))[0][1]
        doc.write_text(text.replace("```deck\n" + whole, "").rstrip("`\n") + "\n", encoding="utf-8")
        cfg, deck = pl.find_config(root), root / f"{REVIEW_STEM}-commodore-deck"
        assert not pl.deck_fences(doc.read_text(encoding="utf-8"), cfg)
        assert "deck.generator-drift" in rules(pl.check_builder(deck, cfg))
        (slides / "crew.html").unlink()
        assert "deck.generator-drift" in rules(pl.check_builder(deck, cfg)), "an image alone"
        (slides / "money.html").write_text("no section", encoding="utf-8")
        assert pl.check_builder(deck, cfg) == []
    case("a key and an image build, check clean and leave the admiral alone; edits, a new source, a lost fence are drift",
         build_and_drift)

    def visual_alone():
        # one spoken slide whose only sent-deck key is its visual (or its key) asks for the commodore by itself
        for name, change in (("visual", {"visual": SHOT}), ("key", {"key": "Thursdays start with 5 fixers"})):
            root, doc = review_copy(work, f"alone-{name}")
            sent_visual_edits(root, crew=change)
            text, cfg = doc.read_text(encoding="utf-8"), pl.find_config(root)
            fence = pl.deck_fences(text, cfg)[0][1]
            crew = [s for s in json.loads(fence) if s["id"] == "crew"]
            doc.write_text(text.replace(fence, json.dumps(crew)), encoding="utf-8")
            shutil.rmtree(root / f"{REVIEW_STEM}-commodore-deck")
            got = [m for r, m in pl.check_documents(root, cfg) if r == "deck.generator-drift"]
            assert any("commodore" in m for m in got), (name, got)
    case("a slide whose only sent-deck key is its visual or its key asks for the commodore", visual_alone)

    def refused_whole():
        for name, crew, want in (("host", {"visual": dict(SHOT, url="https://media.example.org/a.png")}, "alone"),
                                 ("key", {"key": "word " * 15}, "15 words"),
                                 *((f"half-{i}", c, "half of a character's escape") for i, c in enumerate((
                                     {"key": "Open \ud83d"}, {"visual": dict(SHOT, wide=True, alt="A \ud83d")},
                                     {"visual": dict(SHOT, wide=True, url=ASSET + "\ud83d.png")})))):
            root, doc = review_copy(work, f"refused-{name}")
            sent_visual_edits(root, crew=crew)
            decks = {p: p.read_bytes() for p in root.rglob("*-deck/**/*") if p.is_file()}
            r = run("build", doc)
            assert r.returncode == 1 and want in r.stderr and "Traceback" not in r.stderr, r.stderr
            assert decks == {p: p.read_bytes() for p in root.rglob("*-deck/**/*") if p.is_file()}
    case("a refused key or image, or half a character in one, writes neither deck", refused_whole)

    def alt_dates():
        # an alt shows no anchor, but a whole date or sum in it is held to the plan's body as a caption's is
        md = next(PLAN.glob("*.md"))
        text = md.read_text(encoding="utf-8")
        deck = json.loads(pl.deck_fences(text, pl.find_config(PLAN))[0][1])
        for words, bad in (("Tagging day, 14 April", True), ("Tagging day, 14 March", False), ("It costs $140", True)):
            for key in ("alt", "caption"):
                slides = copy_of(deck)
                slides[1]["visual"] = dict(SHOT, **{key: words})
                got = [m for _, m in pl.plan_carried(text, md.name, slides, ["commodore"]) if "does not state" in m]
                assert bool(got) == bad, (key, words, got)
                assert pl.plan_carried(text, md.name, slides, ["admiral"]) == [], "the admiral shows no visual"
        bare = [{"id": "a", "headline": "h", "statements": [], "visual": dict(SHOT, alt=f"{pl.plan_anchors(text)[1][2]}")}]
        assert sum("never shows" in m for _, m in pl.plan_carried(text, md.name, bare, ["commodore"])) == 4
    case("plan.carried: a date or a sum in an image's alt must be in the body, and is no anchor", alt_dates)

    def alts():
        # a claim pinned in the body and carried only by an image's alt is missing from the sent deck; a caption carries it
        pad = "x" * 130
        for name, seen in (("alt", False), ("caption", True)):
            extra = {name: "Rollback in one day"}
            root, doc = review_copy(work, f"pin-{name}")
            sent_visual_edits(root, crew={"visual": dict(SHOT, wide=True, url=f"{ASSET}{pad}.png", **extra)})
            edit_text(doc, "```deck", "Rollback in one day is ready.\n\n```deck")
            set_config(root, "claims", {"commodore_must_appear": {REVIEW_STEM: ["rollback in one day"]}})
            assert run("build", doc, "--deck", "commodore").returncode == 0
            pins = [m for r, m in pl.check_claims(root, pl.find_config(root)) if r == "claims.must-appear"]
            want = [] if seen else [f"'rollback in one day' missing from: {REVIEW_STEM}-commodore-deck"]
            assert pins == want, (name, pins)
        root, doc = review_copy(work, "alt-number")
        sent_visual_edits(root, crew={"visual": dict(SHOT, wide=True, alt="It shows 987 requests"), "key": "Thursdays cost $777"})
        assert run("build", doc, "--deck", "commodore").returncode == 0
        got = [m for r, m in pl.check_root(root, pl.find_config(root)) if r == "commodore.invented-number"]
        assert any("987" in m for m in got) and any("777" in m for m in got), got
    case("claims on built slides: an image's alt pins nothing, its caption does; alt and key numbers must be in the body", alts)


def group_sent_tiles(scratch):
    print("sent tiles — a stats visual: shape, widths, colours, limits, numbers across a tile, drift")
    work = scratch / "sent-tiles"
    work.mkdir()
    raw = copy_of(pl.find_config(REVIEW).raw)
    com = pl.Config(raw, REVIEW).commodore_view()
    two = [{"value": 40, "label": "minutes before"}, {"value": "12", "label": "minutes after", "key": True}]

    def view(section="layout", **change):
        own = copy_of(raw)
        own.setdefault(section, {}).setdefault("commodore", {}).update(change) if section == "layout" \
            else own.setdefault(section, {}).update(change)
        return pl.Config(own, REVIEW).commodore_view()

    def html_of(tiles=two, index=1, cfg=com, **kw):
        s = dict({"id": "x", "headline": "Thursdays see more people", "statements": ["5 fixers ready"], "note": "n",
                  "visual": dict({"kind": "stats", "tiles": tiles}, **kw.pop("visual", {}))}, **kw)
        assert pl._slide_shape(s) is None, pl._slide_shape(s)
        return pl.Look(cfg).commodore_html(s, index, 5)

    def found(page, cfg=com):
        return pl.problems(pl.Slide(page, "x.html"), "t/x", cfg)

    def refusal(call, *args, **kw):
        try:
            call(*args, **kw)
        except SystemExit as e:
            return str(e)
        return ""

    def layouts():
        for index, kw in ((1, {}), (2, {}), (4, {}), (1, {"statements": []}), (1, {"key": "Open on Thursdays"}),
                          (1, {"visual": {"arrow": True, "caption": "A sample week"}})):
            page = html_of(index=index, **kw)
            slide = pl.Slide(page, "x.html")
            assert found(page) == [], (index, kw, found(page))
            svg = next(n for n in slide.nodes if n.tag == "svg")
            assert svg.attrs["width"] == "1664" and svg.attrs["height"] == "204", svg.attrs     # its own, one label line
            assert next(n for n in slide.nodes if n.tag == "rect").attrs["fill"] == ("#F6F7F9" if index % 2 else "#FFFFFF")
            assert len([n for n in slide.nodes if n.tag == "polygon"]) == ("visual" in kw)
        # the estimate counts the drawing: its height stands in the column, and one too tall for the slide is named
        page = html_of()
        gone = re.sub(r"<svg.*</svg>", '<svg width="1664" height="0"></svg>', page)
        column = [pl.fit(pl.Slide(p, "x.html"), com)[1] for p in (page, gone)]
        assert column[0] - column[1] == 204, column
        assert "commodore.fit.overfull" in rules(found(page.replace('height="204"', 'height="804"').replace("1664 204", "1664 804")))
        assert "a cover takes an image, a figure or a flow as its visual, and no stats" in refusal(html_of, index=0, headline="Thursdays are open")
        lines = ["A line that goes on for long enough to need a second row of its own, on every screen"] * 3
        assert "needs: cut the text" in refusal(html_of, statements=lines, detail=["More."] * 3)
        tall = [{"value": "1", "label": "words that set over three lines"}] * 4
        assert "its tiles need 284px, and the slide leaves" in refusal(html_of, tall, statements=lines[:2], detail=["More."] * 2)
        assert "its tiles need 204px, and the slide leaves 200px" in refusal(html_of, cfg=view(visual_h=200))
    case("tiles: full width at their own height, beside no text; a key, a caption, an arrow; no cover, no squeeze", layouts)

    def shapes():
        def says(**kw):
            return pl._visual_shape(dict({"kind": "stats", "tiles": two}, **kw)) or ""
        tile = {"value": "1", "label": "a"}
        assert says() == says(tiles=[tile] * 4) == says(tiles=[dict(tile, value=4.5)] * 2) == says(arrow=True) == ""
        assert says(tiles=[dict(tile, value=10 ** 400)] * 2) == "", "a long whole number is refused by its width"
        for n in (0, 1, 5):
            assert "a list of 2 to 4" in says(tiles=[tile] * n), n
        for bad in (None, {}, "ab", 2):
            assert "a list of 2 to 4" in says(tiles=bad), bad
        for change in ({"value": ""}, {"value": " &nbsp;"}, {"value": None}, {"value": True}, {"value": float("nan")},
                       {"value": float("inf")}, {"value": ["1"]}, {"label": ""}, {"label": 7}, {"key": 1}, {"key": "yes"},
                       {"unit": "K"}):
            assert "each tile is" in says(tiles=[tile, dict(tile, **change)]), change
        assert "each tile is" in says(tiles=[tile, "12"]) and "each tile is" in says(tiles=[tile, {"value": 1}])
        assert "one tile at most" in says(tiles=[dict(tile, key=True)] * 2)
        assert "arrow is true or false" in says(arrow=1) and "takes exactly two" in says(arrow=True, tiles=[tile] * 3)
        assert "takes no wide" in says(wide=True) and "caption is a line" in says(caption="")
        assert "a graphic or a visual, not both" in pl._slide_shape(
            {"id": "x", "visual": {"kind": "stats", "tiles": two}, "graphic": {"kind": "track", "values": [1], "of": 2}})
        for key, bad in (("max_label_words", 0), ("max_label_words", True), ("label_px", "28"), ("label_px", -1)):
            try:
                view("commodore", **{key: bad})
                raise AssertionError((key, bad))
            except pl.ConfigError as e:
                assert f"commodore.{key} is" in str(e), e
    case("tiles: 2 to 4, each a value and a label, one stressed, an arrow between two; bad counts and types refused", shapes)

    def widths():
        look = pl.Look(com)

        def row(value, n):
            return refusal(look.draw_stats, "t", {"tiles": [{"value": value, "label": "score"}] * n}, 1664, 560, "#FFFFFF")
        for value, n in (("●●●○○", 4), ("■■■□□", 4), ("−4→−12", 4), ("★★★", 4), ("≈40 → ≈12", 3), ("★★★★★", 3), ("38%", 4)):
            assert row(value, n) == "", (value, n, row(value, n))
        for value in ("★★★★★", "①②③④⑤", "中文字中文", "⭐⭐⭐⭐", "🙂🙂🙂🙂", "ŒŒŒŒŒ", "WWWWW", "mmmmmm", "1" + "0" * 400, 10 ** 400):
            assert "tile's value" in row(value, 4) and "and has 320px: shorten it" in row(value, 4), value
        width, lines = pl.label_width, look._lines
        assert width("MEMORY", 32, com) == 144 and lines("t", "MEMORY", 144, 32) == ["MEMORY"]
        assert refusal(lines, "t", "MEMORY", 143, 32), "a hair too narrow is refused"
        for weight in (400, 700, 800):          # with no table a capital is as wide at every weight
            assert abs(width("PROCUREMENT", 37, com, weight) - 289.8) < 0.1
        for word in ("COMMITMENT", "DEPLOYMENT", "MANAGEMENT", "PROCUREMENT"):
            assert lines("t", word, 294, 37, 800) == [word]
        assert refusal(lines, "t", "W" * 10, 294, 37, 800)
        assert width("⭐⭐⭐", 100, com) == 420 and width("★★★", 100, com) == 300, "an emoji is wider than a drawn star"
        assert width("\U00020000", 100, com) == 100, "a rare Chinese character is one em, as any"
        # a wide letter past plain Latin at its own width, an accented one at its base letter's at least
        assert [round(width(c, 1000, com, 800)) for c in "ŴẂỚЩЮшΩ"] == [944, 944, 857, 1019, 1031, 833, 802]
        assert "tile's value" in row("ШШШШШ", 4) and row("МЛН", 4) == row("ÉCOLE", 4) == ""
        assert width("த", 100, com) == 100 and "tile's value" in row("ആളുകൾ", 4), "a letter of a script not measured is one em"
        # a table that measures some glyphs: its width wins, wider or narrower, at the nearest weight; the rest fall back
        part = pl.Config(copy_of(raw), REVIEW).commodore_view()
        part.glyphs = {400: {"M": 500, "l": 1000}, 800: {"M": 900, "l": 300}}
        assert width("MMMM", 100, part) == 230 and width("MMMM", 100, part, 700) == width("MMMM", 100, part, 800) == 414
        assert width("lll", 100, part) == 345 and width("MW", 100, part) == 144.4, "W has no measure of its own"
        assert width("MMMM", 100, part, 400, "Another Face") == width("MMMM", 100, com), "the table is one face's"
        # an ordinary space may break a line, a no-break space never does
        assert lines("t", "ten million rows", 270, 32) == ["ten million", "rows"]
        assert lines("t", "10\u00a0000 rows", 200, 32) == ["10\u00a0000", "rows"]
        assert "for “10\u00a0000\u00a0rows”" in refusal(lines, "t", "10\u00a0000\u00a0rows", 200, 32)
        assert "runs to 4 lines" in refusal(lines, "t", "aaaa bbbb cccc dddd", 100, 32)
    case("a label's width: narrow symbols, whole-em stars, capitals at every weight, a partial table, no-break spaces", widths)

    def decoded():
        tiles = [{"value": "&frac12;", "label": "R&amp;D  &lt;b&gt;"}, {"value": 2400000.0, "label": "a &amp;lt; b"},
                 {"value": "?a=9&region=eu", "label": "<i>typed</i>"}, {"value": 4.50, "label": "0.1 &nosuch;"}]
        slide = pl.Slide(html_of(tiles, cfg=view(value_px=32)), "x.html")
        got = [n.text() for n in slide.nodes if n.tag == "text"]
        assert got == [
            "½", "R&D <b>", "2400000", "a &lt; b", "?a=9&region=eu", "<i>typed</i>", "4.5", "0.1 &nosuch;"], got
        assert pl._fmt(0.1) == "0.1" and pl._fmt(1e22) == "1" + "0" * 22 and pl._fmt(7) == "7"
    case("a tile's text is decoded once and drawn as typed; a number prints whole", decoded)

    def altered():
        good = html_of(visual={"arrow": True})
        assert found(good) == []
        rect = re.findall(r"<rect[^>]*>", good)[0]
        for old, new, rule in (
                (' fill="#1F2430"', "", "markup"), ('fill="#1F2430"', 'fill="black"', "markup"),
                ('viewBox="0 0 1664 204"', 'viewBox="0 0 3328 408"', "markup"), ('viewBox="0 0 1664 204"', "", "markup"),
                ("<g>", '<g transform="scale(.5)">', "markup"), ("<g>", '<g opacity="0">', "markup"), ("<g>", "<g><g>", "markup"),
                ('font-size="32"', 'font-size="32" style="fill:#FFFFFF"', "markup"), ('font-size="32"', 'font-size="2em"', "markup"),
                ("minutes before", "minutes <tspan>before</tspan>", "markup"), ("minutes before", " ", "markup"),
                ("</svg>", "<image href=\"a.png\"></image></svg>", "markup"), ("</svg>", "<script>x</script></svg>", "markup"),
                ("</svg>", "stray</svg>", "markup"), ("<title>Key figures</title>", "", "markup"), (rect + "</rect>", "", "markup"),
                ("<svg ", '<svg onload="x" ', "markup"), ('fill="#1F2430"', 'fill="#1F2430" fill="#FFFFFF"', "markup"),
                ('fill="#1F2430"', 'fill="#000000"', "palette"), ('stroke="#5A6170"', 'stroke="#444444"', "palette"),
                ('font-size="32"', 'font-size="３２"', "markup"), ('font-size="32"', 'font-size="27"', "type-floor"), ('fill="#1F2430"', 'fill="#C9CED8"', "contrast"),
                (rect, rect.replace("#F6F7F9", "#C9CED8"), "contrast"), ('stroke="#5A6170"', 'stroke="#C9CED8"', "contrast"),
                ('x="36"', 'x="700"', "fit.width"), ('x="948"', 'x="36"', "fit.width"), ('y="158"', 'y="258"', "fit.width"),
                ('x="912"', 'x="1000"', "fit.width"), ('<line x1="784"', '<line x1="1784"', "fit.width"),
                ('width="1664" height="204" viewBox="0 0 1664 204"', 'width="1700" height="204" viewBox="0 0 1700 204"', "fit.width")):
            assert old in good, old
            assert f"commodore.{rule}" in rules(found(good.replace(old, new, 1))), (old, new, found(good.replace(old, new, 1)))
        svg = good[good.index("<svg"):good.index("</svg>") + 6]
        for page in (good.replace("<aside>n", "<aside>" + svg), good.replace("5 fixers ready</p>", svg + "</p>")):
            assert "commodore.markup" in rules(found(page)), page
        assert rules(found(good, pl.Config(raw, REVIEW))) == {"admiral.markup"}, "a spoken slide takes no drawing"
        assert found(good.replace('font-size="32"', 'font-size="28"')) == [], "the floor itself stands"
    case("a drawn tile altered on disk: its grammar, palette, floor, contrast and edges each name the change", altered)

    def colours():
        # the arrow is a mark at 3:1 and only where it is drawn; the stressed tile's fill is one too
        faint = view(quiet="#C9CED8")
        assert found(html_of(cfg=faint), faint) == []
        got = found(html_of(cfg=faint, visual={"arrow": True}), faint)
        assert rules(got) == {"commodore.contrast"} and [m.split(" in #c9ced8")[0] for _, m in got] == [
            "x.html: a drawn line", "x.html: a drawn arrow"], got
        assert 'stroke="#1F2430"' in html_of(cfg=view(quiet="#1F2430"), visual={"arrow": True})
        pale = copy_of(raw)
        pale["layout"]["accent"] = "#C9CED8"
        pale = pl.Config(pale, REVIEW).commodore_view()
        assert any("a drawn tile or card edge in" in m for _, m in found(html_of(cfg=pale), pale)), "a stressed tile no one can see"
        plain, tint, dark = [dict(t, key=False) for t in two], view(tint="#C9CED8"), view(tint="#5A6170")
        assert found(html_of(plain, cfg=tint), tint) == []      # a tile's own ground is no mark, however faint
        got = found(html_of(plain, cfg=dark), dark)
        assert rules(got) == {"commodore.contrast"} and [m.split("“")[1].split("”")[0] for _, m in got] == [
            "40", "minutes before", "12", "minutes after"], got
        off = view(tint="#ABCDEF")
        assert "commodore.palette" in rules(found(html_of(cfg=off), off))
        same = view(tint="#FFFFFF")             # a tint that is the slide's own ground gives way to the other ground
        assert 'fill="#F6F7F9"' in html_of(cfg=same) and found(html_of(cfg=same), same) == []
        named = view(quiet="grey")
        assert "commodore.markup" in rules(found(html_of(cfg=named, visual={"arrow": True}), named))
        # 4.5:1 for text under 44 px, 3:1 from it: one grey on white at 3.5:1, as a label and as a value
        mid = copy_of(raw)
        mid["palette"]["allowed"].append("#8A8A8A")
        mid = pl.Config(mid, REVIEW).commodore_view()
        page = html_of(index=2)
        for size, bad in (("32", True), ("43", True), ("44", False)):
            one = re.sub(r'font-size="32" font-weight="400" fill="#1F2430"', f'font-size="{size}" font-weight="400" fill="#8A8A8A"', page)
            assert ("commodore.contrast" in rules(found(one, mid))) == bad, size
    case("colours: an arrow and a stressed tile at 3:1, a label at 4.5:1 and 3:1 from 44 px, the tint, a named colour", colours)

    def density():
        def words_(n):              # four values, and the rest one-letter words over four labels
            return [{"value": "1", "label": " ".join("i" * k)} for k in (14, 14, 14, n - 46)]
        lines = [" ".join("i" * k) for k in (12, 12, 12, 10)]       # with the title's four, fifty
        small = view(label_px=28)
        assert found(html_of(words_(60), cfg=small, statements=lines[:1]), small) == [], "sixty"
        got = found(html_of(words_(61), cfg=small, statements=lines[:1]), small)
        assert rules(got) == {"commodore.words"} and "61 words in its visual (limit 60)" in got[0][1], got
        assert "commodore.words" not in rules(found(html_of(statements=lines))), "labels are not the slide's fifty words"
        assert "commodore.words" in rules(found(html_of(statements=lines[:3] + [lines[3] + " i"])))
        low, floor = view(label_px=27), view(label_px=28)
        assert "commodore.type-floor" in rules(found(html_of(cfg=low), low)) and found(html_of(cfg=floor), floor) == []
    case("density: sixty label words beside the slide's fifty, a label at 28 px or over", density)

    deck_with = functools.partial(sent_deck, work)

    def numbers_across():
        def invented(name, tiles, body, **crew):
            root, _ = deck_with(name, dict({"visual": {"kind": "stats", "tiles": tiles}}, **crew), body)
            return [m for r, m in pl.check_root(root, pl.find_config(root)) if r == "commodore.invented-number"]
        rows = [{"value": "250", "label": "million rows"}, {"value": "31", "label": "people turned away"}]
        apart = "It took 250 runs."
        table = "| Runs | What |\n| --- | --- |\n| {} |"
        for name, body, backed in (
                ("none", apart, False), ("row", table.format("**250** | Million rows"), True),
                ("turned", table.format("Million rows | 250"), True), ("said", "It read 250 million rows.", True),
                ("nextrow", table.format("250 | runs |\n| 7 | million rows"), False),
                ("between", "| A | B | C |\n| --- | --- | --- |\n| 250 | runs | million rows |", False),
                ("longer", table.format("250 | million rows a day"), False), ("onecell", table.format("250 runs, | million rows"), False),
                ("code", apart + "\n\n```\n" + table.format("250 | million rows") + "\n```", False),
                ("comment", apart + "\n\n<!--\n" + table.format("250 | million rows") + "\n-->", False),
                ("tight", "- Runs so far: 250\n  ### million rows is the goal", False),
                ("header", apart + "\n\n| 250 | million rows |\n| --- | --- |\n| a | b |", False)):
            got = invented(f"num-{name}", rows, body)
            assert [m for m in got if "“250” next to “million rows” reads as 250M" in m] == got and len(got) == (not backed), (name, got)
        for i, (value, label, read) in enumerate((
                ("250", "K rows read", "250K"), ("$250", "M saved", "250M"), ("250", "bn, saved", "250B"), ("250 +", "million rows", "250M"),
                ("250+", "million rows", "250M"),
                ("250&nbsp;", "million rows", "250M"), ("250", "&nbsp;million rows", "250M"), ("250", "&#8203;k rows", "250K"))):
            tiles = [{"value": value, "label": label}, rows[1]]
            got = invented(f"num-unit-{i}", tiles, apart)
            assert len(got) == 1 and f"reads as {read}" in got[0], (value, label, got)
            row = f"{value} | {label}".replace("&nbsp;", "").replace("&#8203;", "")     # a page prints an entity as typed
            assert (invented(f"num-unit-row-{i}", tiles, table.format(row)) == []) == ("8203" not in label), (value, label)
        assert invented("num-word", [{"value": "250", "label": "books"}, {"value": "31", "label": "meals"}], apart) == [], "no unit"
        # a letter that is no unit, and one that may be: the document's own words back the tile, and no others
        for i, (value, label) in enumerate((("4", "M&A deals"), ("12", "K-12 schools"), ("12", "K–12 schools"))):
            assert invented(f"num-letter-{i}", [{"value": value, "label": label}, rows[1]], f"We count {value}.") == [], label
        cable = [{"value": "250", "label": "m of cable"}, rows[1]]
        for i, body in enumerate(("We laid **250** m of cable.", "- We laid 250\n  m of cable.", "> _250_ m of cable", "## 250 m of cable")):
            assert invented(f"num-words-{i}", cable, body) == [], body
        for i, (label, body) in enumerate((
                ("m of cable", "We laid 250 yards, not m of cable."), ("m of cable", "It is 1,250 m of cable, and 250 is a run."),
                ("m of cable", "It is 1 250 m of cable."), ("m of cable", "250 m of cables"), ("m of cable", "It was 250\n\nm of cable."),
                ("million rows", "### Runs so far: 250\n\nMillion rows is the goal."), ("K rows", "- It was 250\n\n  K rows are the unit."),
                ("m of cable", "<!-- 250 m of cable -->\n\n250."), ("m of cable", "250.\n\n```\n250 m of cable\n```"),
                ("M of cable", "We laid 250 m of cable."), ("M", "We laid 250 M of cable."), ("K", "It is 250 K-12 schools."))):
            assert len(invented(f"num-other-{i}", [{"value": "250", "label": label}, rows[1]], body)) == 1, (label, body)
        # a row keeps the unit's letter case too, and one word of the document's own is words, where a unit alone is none
        for i, (value, label, body, backed) in enumerate((
                ("250", "m of cable", table.format("250 | m of cable"), True), ("250", "M of cable", table.format("250 | m of cable"), False),
                ("250", "K rows", table.format("250 | k rows"), True), ("250", "m of cable", "In 2026 250 m of cable went down.", True),
                ("250", "m of cable", "We laid 31 250 m of cable.", False), ("12", "m of rope", "On day 3 12 m of rope went.", True),
                ("250", "M Rows", table.format("250 | **M rows**"), True), ("250", "M", table.format("250 | m"), False),
                ("12", "m/s", "Wind of 12 m/s.", True), ("3", "B-roll", "We shot 3 B-roll.", True),
                ("250", "M .", "We laid 250 M .", False), ("250", "m -", "We laid 250 m - long.", False))):
            got = invented(f"num-case-{i}", [{"value": value, "label": label}, rows[1]], body)
            assert len(got) == (not backed), (value, label, body, got)
        # the row vouches for the split pair alone: not for a line that says the number, nor for one label holding it
        body = table.format("250 | million rows")
        got = invented("num-headline", rows, body, headline="We read 250 million rows")
        assert len(got) == 1 and "crew.html: 250M appears nowhere" in got[0], got
        got = invented("num-both", rows, apart, headline="We read 250 million rows")
        assert len(got) == 1 and "250M appears nowhere" in got[0], got
        got = invented("num-label", [{"value": "1", "label": "of 250 million rows read since the very first week"}, rows[1]], body + "\n\nOnly 1.")
        assert len(got) == 1 and "250M appears nowhere" in got[0], got
        got = invented("num-week", [{"value": "4", "label": "Million-row replay"}, rows[1]], table.format("4 | Million-row replay"),
                       note="It costs $4M.")
        assert len(got) == 1 and "4M appears nowhere" in got[0], got
        # neighbours are read apart: tiles, a caption, the line above
        slide = pl.Slide(html_of([{"value": "3", "label": "at week 4"}, {"value": "7", "label": "a"}], statements=["Teams: 12"],
                                 visual={"caption": "Million-row sample"}), "x.html")
        assert slide.figures == {"3", "4", "7", "12"} and slide.joined == [], (slide.figures, slide.joined)
    case("a value over its unit is one number: the document says it or one table row holds the two; no line borrows that",
         numbers_across)

    def anchors():
        v = {"kind": "stats", "caption": "$3K", "tiles": [{"value": 3, "label": "April"}, {"value": "14 March", "label": "opens"}]}
        s = {"headline": "h", "statements": [], "visual": v}
        assert pl.visual_text(v) == ["$3K", "3", "April", "14 March", "opens"] and pl.visual_text(dict(v, tiles=[])) == []
        said = set(pl._figures_shown(pl._screen(s, "commodore")).values())
        assert said == {"14 March", "$3K"}, said
        assert pl._screen(s, "admiral") == ["h"]
        # money split over a tile: a row holding the two or the whole sum in the body states it, and nothing else does
        text = (PLAN / f"{PLAN_STEM}.md").read_text(encoding="utf-8")
        plan = [dict(x) for x in pl.fence_slides(text, pl.find_config(PLAN))[0]]
        plan[1]["visual"] = {"kind": "stats", "tiles": [{"value": "$730", "label": "million raised"}, {"value": "5", "label": "a"}]}

        def unstated(body, **change):
            deck = [plan[0], dict(plan[1], **change), *plan[2:]]
            out = pl.plan_carried(text.replace("```deck", f"{body}\n\n```deck"), "d", deck, ["commodore"])
            return [m.split(" holds ")[1].split(",")[0] for _, m in out if " holds " in m]
        assert unstated("| Raised | What |\n| --- | --- |\n| $730 | million raised |") == []
        assert unstated("They raised $730 million.") == [] and unstated("Nothing yet.") == ["$730"]
        assert unstated("They raised $730 million.", note="We hold $730.") == ["$730"], "the note says another sum"
        plan[1]["visual"]["tiles"][0]["label"] = "million by 9 March"
        assert unstated("| Raised | What |\n| --- | --- |\n| $730 | million by 9 March |") == [], "beside a date the body has"
        assert unstated("They raised $730 million.") == [], "a wrong date in the label is no fault of the sum"

        def tile(value, label, body="Nothing yet.", **change):
            plan[1]["visual"]["tiles"][0] = {"value": value, "label": label}
            return unstated(body, **change)
        assert tile("$730", "million by 9 June", "They raised $730 million.") == ["9 June"]
        assert tile("March 29", "opening day") == ["March 29"] and tile("29 March", "opening day") == ["29 March"]
        assert tile("March 29", "for $40", "It is $40.") == ["March 29"], "a sum in the label hides no date"
        assert tile("$40", "-50% on last year", "It is $40.") == tile("$40", "–50% on last year", "It is $40.") == []
        assert tile("$2–3", "Million-row sample", "A tag is $2–3.") == [], "a range takes no unit from the next label"
        # prose: a sum that wraps inside its line is whole, one that ends its line takes nothing from the next
        assert tile("6", "a", "They raised $1.2 million.", note="They raised $1.2\nmillion.") == []
        assert tile("6", "a", "A tag is $2.", statements=["A tag is $2", "Million-row sample"]) == []
    case("plan.carried reads a tile's value and label apart: 3 over April is no date", anchors)

    def build_and_drift():
        crew = {"visual": {"kind": "stats", "tiles": [{"value": 31, "label": "turned away"}, {"value": "5", "label": "fixers"}]}}
        root, doc = deck_with("built", crew, claims={"commodore_must_appear": {REVIEW_STEM: ["31 turned away"]}})
        cfg, name = pl.find_config(root), f"{REVIEW_STEM}-commodore-deck"
        fresh = [p for p in REVIEW.rglob("*.html") if "admiral" in str(p.relative_to(REVIEW))]
        assert fresh and all((root / p.relative_to(REVIEW)).read_bytes() == p.read_bytes() for p in fresh), "the admiral"
        got = [m for r, m in pl.check_root(root, cfg)]
        assert got == ["'31 turned away' missing from: document"], got      # shown over two labels, said nowhere in the body
        set_config(root, "claims", {"commodore_must_appear": {REVIEW_STEM: ["Key figures"]}})
        edit_text(doc, "```deck", "Key figures.\n\n```deck")
        assert run("memo", doc).returncode == 0
        got = [m for r, m in pl.check_root(root, pl.find_config(root)) if r == "claims.must-appear"]
        assert got == [f"'Key figures' missing from: {name}"], got          # a title no one sees
        set_config(root, "claims", {"commodore_must_appear": {REVIEW_STEM: ["fixers"]}})
        set_config(root, "builder", {"require_content_file": False})
        assert pl.check_root(root, pl.find_config(root)) == []
        page = root / name / "project" / "slides" / "crew.html"
        before = page.read_text(encoding="utf-8")
        edit_text(page, ">31<", ">13<")
        assert "deck.generator-drift" in rules(pl.check_root(root, pl.find_config(root)))
        page.write_text(before, encoding="utf-8")
        text = doc.read_text(encoding="utf-8")
        assert '"value": 31' in text
        doc.write_text(text.replace('"value": 31', '"value": 5'), encoding="utf-8")
        assert "deck.generator-drift" in rules(pl.check_root(root, pl.find_config(root))), "a changed source"
        whole = pl.deck_fences(text, cfg)[0][1]
        doc.write_text(text.replace("```deck\n" + whole, "").rstrip("`\n") + "\n", encoding="utf-8")
        assert "deck.generator-drift" in rules(pl.check_builder(root / name, pl.find_config(root))), "a lost fence"
        # the tiles alone ask for the sent deck
        only = {"id": "crew", "headline": "h", "statements": [], **crew}
        assert pl.fence_slides("```deck\n" + json.dumps([only]) + "\n```", cfg)[1]["commodore"] is True
    case("tiles build, check clean and pin what they show; edits, a new source and a lost fence are drift", build_and_drift)

    def refused_whole():
        art = '</p><svg width="9" height="9" viewBox="0 0 9 9"></svg><p style="font-size:44px">b'
        img = f'</p><img src="{ASSET}a.png" alt="a" style="width:9px;height:9px"><p style="font-size:44px;line-height:1.25">b'
        good = {"kind": "stats", "tiles": two}
        for name, crew, want in (
                ("wide", {"visual": {"kind": "stats", "tiles": [{"value": "★" * 9, "label": "a"}] * 4}}, "tile's value"),
                ("shape", {"visual": {"kind": "stats", "tiles": two[:1]}}, "a list of 2 to 4"),
                ("half", {"visual": {"kind": "stats", "tiles": [{"value": "\ud83d", "label": "a"}] * 2}}, "half of a character"),
                ("svg", {"detail": ["a" + art]}, "holds one <title>"),
                ("img", {"detail": ["a" + img]}, "draws ['img'] from its text"),
                ("both", {"detail": ["a" + img], "visual": good}, "draws ['img', 'svg'] from its text"),
                ("nan", {"visual": {"kind": "stats", "tiles": [{"value": float("nan"), "label": "a"}] * 2}}, "each tile is")):
            root, doc = review_copy(work, f"refused-{name}")
            sent_visual_edits(root, crew=crew)
            decks = {p: p.read_bytes() for p in root.rglob("*-deck/**/*") if p.is_file()}
            r = run("build", doc)
            assert r.returncode == 1 and want in r.stderr and "Traceback" not in r.stderr, (name, r.stderr)
            assert decks == {p: p.read_bytes() for p in root.rglob("*-deck/**/*") if p.is_file()}, name
    case("a refused tile, or a drawing a line of text places, writes neither deck", refused_whole)

    def calibrated():
        root, _ = deck_with("calibrate", {"visual": {"kind": "stats", "tiles": two, "caption": "A sample week"}})

        def measure(page, cfg, budget_ms=15000, shot=None):
            slides = {}
            for deck in ("admiral", "commodore"):
                view_ = cfg.view(deck)
                for p in sorted((root / f"{REVIEW_STEM}-{deck}-deck").rglob("*.html")):
                    html_text = p.read_text(encoding="utf-8")
                    if html_text not in page:
                        continue
                    f, column, _, top = pl.fit(pl.Slide(html_text, p.name), view_)
                    # what MEASURE_JS selects: a tile's labels are no block of its
                    slides[p.stem] = {"column": column, "top": top, "blocks": [
                        {"tag": b[0], "text": b[1], "lines": b[2], "height": b[3], "font": "Source Sans 3", "size": 0} for b in f.blocks]}
            assert "'h1,h2,h3,p,li'" in page and all(b["tag"] in ("h1", "h2", "h3", "p", "li") for s in slides.values() for b in s["blocks"])
            return {"slides": slides}
        with canned(measure):
            r = run("calibrate", "render", root)
        assert r.returncode == 0 and "largest column difference: 0.0px" in r.stdout, r.stdout + r.stderr
    case("calibrate render: a slide with tiles is measured by its text blocks and its column", calibrated)


DRAWINGS = {
    "table": {"kind": "table", "columns": ["Night", "Visits", "Change"], "highlight": 1,
              "rows": [["Saturday", 124, "-5%"], ["Thursday", "31", "+12%"], ["Sunday", "", "—"]]},
    "timeline": {"kind": "timeline", "now": 1, "steps": [{"when": "9 February", "what": "The group decides on the second night"},
                                                         {"when": "May", "what": "The first Thursday"}, {"when": "June", "what": "x"}]},
    "options": {"kind": "options", "options": [
        {"name": "Open Thursdays", "lines": ["$2.4K of the grant, tea included, for the whole of the spring", "5 fixers"], "pick": True},
        {"name": "Longer Saturdays, same fixers", "lines": ["$1.2K"]}, {"name": "Booking ahead"}]},
    "flow": {"kind": "flow", "highlight": 1, "steps": [{"label": "Bring it", "body": "at the door by 13:00"},
                                                       {"label": "Repair it"}, {"label": "Take it home"}]}}


def group_sent_drawings(scratch):
    print("sent drawings — table, timeline, options, flow: shape, fit, marks, numbers across cells, drift")
    work = scratch / "sent-drawings"
    work.mkdir()
    raw = copy_of(pl.find_config(REVIEW).raw)
    com = pl.Config(raw, REVIEW).commodore_view()

    def view(**change):
        own = copy_of(raw)
        own.setdefault("layout", {}).setdefault("commodore", {}).update(change)
        return pl.Config(own, REVIEW).commodore_view()

    def html_of(v, index=1, cfg=com, **kw):
        s = dict({"id": "x", "headline": "Thursdays see more people", "statements": ["Go now"], "note": "n", "visual": v}, **kw)
        assert pl._slide_shape(s) is None, pl._slide_shape(s)
        return pl.Look(cfg).commodore_html(s, index, 5)

    def found(page, cfg=com):
        return pl.problems(pl.Slide(page, "x.html"), "t/x", cfg)

    def refusal(call, *args, **kw):
        try:
            call(*args, **kw)
        except SystemExit as e:
            return str(e)
        return ""

    def nodes(page, tag):
        return [n for n in pl.Slide(page, "x.html").nodes if n.tag == tag]

    def steps(*labels, **more):
        return {"kind": "flow", "steps": [{"label": x, **more} for x in labels]}

    def table(rows, columns=("Team", "Share"), **kw):
        return dict({"kind": "table", "columns": list(columns), "rows": rows}, **kw)

    def shapes():
        def says(kind, **kw):
            return pl._visual_shape(dict(DRAWINGS[kind], **kw)) or ""
        for kind, v in DRAWINGS.items():
            assert says(kind) == says(kind, caption="A sample") == "", kind
            assert "takes no wide" in says(kind, wide=True) and "caption is a line" in says(kind, caption=" ")
            assert "a graphic or a visual, not both" in pl._slide_shape(
                {"id": "x", "visual": v, "graphic": {"kind": "track", "values": [1], "of": 2}})
        step, flow, opt = {"when": "May", "what": "x"}, {"label": "a"}, {"name": "A", "lines": ["x"]}
        for kind, key, item, lo, hi in (("table", "rows", ["a", 1, 2.5], 1, 6), ("timeline", "steps", step, 2, 6),
                                        ("options", "options", opt, 2, 4), ("flow", "steps", flow, 2, 4)):
            loose = {"table": {"highlight": 0}, "timeline": {"now": 0}, "flow": {"highlight": 0}}.get(kind, {})
            for n in (lo, hi):
                assert says(kind, **{key: [item] * n}, **loose) == "", (kind, n)
            for bad in ([item] * (lo - 1), [item] * (hi + 1), None, "ab", {}, 3):
                assert f"{key} is a list of {lo} to {hi}" in says(kind, **{key: bad}), (kind, bad)
        assert says("table", columns=["a"] * 5, rows=[["b"] * 5], highlight=0) == ""
        for bad in (["a"], ["a"] * 6, ["a", ""], ["a", 7], "ab", None):
            assert "columns is a list of 2 to 5" in says("table", columns=bad), bad
        for row in (["a", "b"], ["a"] * 4, "abc", None, ["a", "b", None], ["a", "b", True], ["a", "b", float("nan")],
                    ["a", "b", ["c"]], ["", " ", "&nbsp;"]):
            assert "row 1 (from 0) is a list of 3 cells" in says("table", rows=[["a", "b", "c"], row], highlight=0), row
        for bad in ({"when": "May"}, dict(step, day=1), {"when": "", "what": "x"}, {"when": 5, "what": "x"}, "May", None):
            assert "each step is" in says("timeline", steps=[step, bad], now=0), bad
        for bad in ({}, dict(flow, extra=1), {"label": ""}, dict(flow, body=""), dict(flow, body=None), {"body": "b"}, "a"):
            assert "each step is" in says("flow", steps=[flow, bad], highlight=0), bad
        for bad in ({}, dict(opt, cost=1), {"name": ""}, dict(opt, lines="x"), dict(opt, lines=[""]), dict(opt, lines=["x"] * 5),
                    dict(opt, lines=[4]), dict(opt, pick=1), "A"):
            assert "each option is" in says("options", options=[opt, bad]), bad
        assert says("options", options=[dict(opt, lines=["x"] * 4), dict(opt, pick=True)]) == ""
        assert "picks one option at most" in says("options", options=[dict(opt, pick=True)] * 2)
        for kind, key in (("table", "highlight"), ("timeline", "now"), ("flow", "highlight")):
            assert says(kind, **{key: 2}) == "", kind
            for bad in (3, -1, True, "0", 1.0, None):
                assert f"{key} is a" in says(kind, **{key: bad}), (kind, bad)
    case("drawings: each kind's counts, keys and types; a row as wide as its columns, an index in range, one pick", shapes)

    def layouts():
        for kind, v in DRAWINGS.items():
            for index, kw in ((1, {}), (2, {}), (4, {}), (1, {"statements": []}), (1, {"key": "Open on Thursdays"}),
                              (2, {"visual": dict(v, caption="A sample week")})):
                page = html_of(**dict({"v": v}, index=index), **{k: x for k, x in kw.items() if k != "visual"}) \
                    if "visual" not in kw else html_of(kw["visual"], index)
                assert found(page) == [], (kind, index, kw, found(page))
                svg = nodes(page, "svg")[0]
                assert svg.attrs["width"] == "1664" and nodes(page, "title")[0].text() == pl.DRAWN_KINDS[kind]
                # every label of the fence is on the slide, whole, and no box covers another but the card it stands in
                shown = [x for card in pl.Slide(page, "x.html").cards for x in card if x and x != "Recommended"]
                assert shown == [pl._label(x) for card in pl.visual_cards(v) for x in card if x], (kind, shown)
                boxes = [[float(n.attrs[k]) for k in ("x", "y", "width", "height")] for n in nodes(page, "rect")]
                for i, (x, y, w, h) in enumerate(boxes):
                    for a, b, c, d in boxes[:i]:
                        apart = x >= a + c or a >= x + w or y >= b + d or b >= y + h
                        assert apart or a <= x and b <= y and x + w <= a + c and y + h <= b + d, (kind, boxes[i], (a, b, c, d))
            if kind != "flow":
                assert f"a cover takes an image, a figure or a flow as its visual, and no {kind}" in refusal(html_of, v, 0)
        # a flow is a cover's art: beside the title, in the visual's own column, and too narrow for four words
        page = html_of(steps("Ask", "Answer", body="by mail"), 0, headline="Thursdays are open")
        assert found(page) == [] and nodes(page, "svg")[0].attrs["width"] == "820" and "flex-direction:row" in page
        assert html_of(steps("Ask", "Answer"), 0).index("<h2") < html_of(steps("Ask", "Answer"), 0).index("<svg")
        assert "and has 83px: shorten it" in refusal(html_of, steps(*["PROCUREMENT"] * 4), 0)
        # one too tall for the room is refused by what it needs, never squeezed
        for kind, needs in (("table", "table needs 256"), ("timeline", "timeline needs 192"), ("options", "options need 388"),
                            ("flow", "flow needs 193")):
            says = refusal(html_of, dict(DRAWINGS[kind], caption="A sample"), cfg=view(visual_h=150))
            assert f"x: its {needs}px, and the slide leaves 150px" in says, says
        assert "the slide leaves" in refusal(html_of, table([["a", 1]] * 6), statements=["A line " * 12] * 3)
    case("drawings: full width on either ground, every label on its own box, a flow on a cover, no squeeze", layouts)

    def capitals():
        four, dates = ["COMMITMENT", "DEPLOYMENT", "MANAGEMENT", "PROCUREMENT"], [f"DECEMBER {d}" for d in range(10, 16)]
        assert [n.text() for n in nodes(html_of(steps(*four)), "text")] == four
        line = {"kind": "timeline", "steps": [{"when": d, "what": "Ship"} for d in dates]}
        assert [n.text() for n in nodes(html_of(line), "text")][::2] == dates and found(html_of(line)) == []
        late = {"kind": "timeline", "now": 2, "steps": [{"when": f"{d} September", "what": "Ship"} for d in range(14, 20)]}
        assert found(html_of(late)) == [] and nodes(html_of(late), "text")[0].text() == "14 September"
        assert "its step's label “WWWWWWWWWW”" in refusal(html_of, steps(*["W" * 10] * 4))
        wide = "審査委員会の承認を得る"
        assert "its step's what" in refusal(html_of, {"kind": "timeline", "steps": [{"when": "May", "what": wide}] * 6})
        assert "its step's when" in refusal(html_of, {"kind": "timeline", "steps": [{"when": "the 9 February", "what": "x"}] * 6})
        assert "its option's name" in refusal(html_of, {"kind": "options", "options": [{"name": "W" * 12}] * 4})
        cards = [{"name": x} for x in "abc"] + [{"name": "d", "pick": True}]
        says = refusal(html_of, {"kind": "options", "options": cards}, cfg=view(label_px=44))
        assert "the mark “Recommended” on its `pick`" in says and "fewer options, no `pick`" in says and "shorten it" not in says, says
        assert "its option's line “i" in refusal(html_of, {"kind": "options", "options": [{"name": "A", "lines": ["i" * 60]}] * 4})
        # a label is measured at the weight it is drawn: the step now, a highlighted row and a table's headings are bold
        part = pl.Config(copy_of(raw), REVIEW).commodore_view()
        part.glyphs = {400: {"n": 300}, 700: {"n": 900}, 800: {"n": 300}}
        word = "n" * 12
        line = {"kind": "timeline", "steps": [{"when": "May", "what": word}] * 6}
        assert found(html_of(line, cfg=part), part) == [] and "its step's what" in refusal(html_of, dict(line, now=3), cfg=part)
        cells = [[word * 2] * 5]
        assert found(html_of(table(cells, "abcde"), cfg=part), part) == []
        for kw in ({"highlight": 0}, {"columns": [word * 2] * 5}):
            assert "px across, and has 1664px: fewer columns" in refusal(html_of, dict(table(cells, "abcde"), **kw), cfg=part), kw
    case("drawings: four long words in capitals and six December dates fit, ten W's do not; bold is measured bold", capitals)

    def columns():
        def ends(cells, column="Share"):
            return html_of(table([["A", c] for c in cells], ["Team", column])).count('text-anchor="end"')
        for cells in (["38%", "12%"], ["180 ms", "9 h"], ["-5%", "+12%"], ["−$3", 3], [-5, 4.5], ["$3 bn", "€2.4K"], ["2,400", "≈40"],
                      ["10 000", "12 000 000"], ["5 days", "1 day"], ["US$3", "CHF 4"], ["(5)", "7"], ["$3K/month", "€ 5"],
                      ["$3 million", "$1.2 billion"], ["1 200 km", "2\u20133"], [2025, 2026],
                      ["4.5:1", "3:1"], ["8/10", "4.5/5"], ["10-12", "3-4"], ["1-2%", "$3K\u2013$5K"], ["40 m2", "1h30"], ["2025-26", "40+"],
                      ["$30/month", "$3K/quarter"], ["5 mins", "30 secs"], ["A$3", "HK$ 4"], ["R$ 3", "\u20a93,000"], ["JPY 300", "3 SEK"],
                      ["1 234,50", "1,234.50"], ["1.234.567", "1,00,000"],
                      ["$12", "$-3"], ["\u20ac -5", "\u20ac 3"]):
            assert ends(cells) == 3, cells
        for cells in (["14 May", "2 Jul"], ["38%", "soon"], ["—", "n/a"], ["●●●", "●●○"], ["...", "."], ["14 March", "4 May"],
                      ["3 Mai", "3 Okt"], ["14/03", "15/03"], ["10:30", "9:00"], ["5 fixers", "2 bikes"], ["2026-03-14", "2026-03-15"],
                      ["14.03.2026", "9.11.2026"], ["9 am", "10 p.m."], ["3 M\u00e4r", "4 Mrz"], ["2026-3-4", "2026-3-5"], ["14-16 May", "2-3 Jul"],
                      ["1.2.3", "1.2.4"], ["10:30-11:00", "9:00-9:30"], ["Q3", "Q4"],
                      ["03/2026", "04/2026"], ["12/2026", "01/2027"], ["2026-03", "2026-04"]):
            assert ends(cells) == 0, cells
        for gap, shown in (("—", 4), ("n/a", 4), ("−", 4), ("", 3), ("&nbsp;", 3)):
            page = html_of(table([["A", "38%"], ["B", gap], ["C", "12%"]]))
            assert page.count('text-anchor="end"') == shown and found(page) == [], gap
        # a wide first column beside three ratings: ten dots a cell fit, ten stars run over
        first = "What a reader of this asks first"
        def rated(mark):
            return table([[first, *[mark * 10] * 3]], ["What it is", "Cost", "Speed", "Risk"])
        assert found(html_of(rated("●"))) == [] and "px across, and has 1664px" in refusal(html_of, rated("★"))
        # the columns share the spare room, whole pixels edge to edge
        cells = [[float(n.attrs[k]) for k in ("x", "width")] for n in nodes(html_of(DRAWINGS["table"]), "rect")][:3]
        assert cells[0][0] == 0 and all(a + b == c for (a, b), (c, _) in zip(cells, cells[1:])) and sum(cells[-1]) == 1664, cells
    case("a table: figures, signed or with gaps, end at their column's edge, dates and ratings do not; dots fit, stars do not",
         columns)

    def altered():
        good = {kind: html_of(v) for kind, v in DRAWINGS.items()}
        good["dates"] = html_of({"kind": "timeline", "steps": [{"when": f"DECEMBER {d}", "what": "Ship"} for d in range(10, 16)]})
        for kind, old, new, rule in (
                ("table", ' text-anchor="end"', ' text-anchor="start"', "markup"), ("table", ' text-anchor="end"', ' dx="4"', "markup"),
                ("table", ' text-anchor="end"', "", "fit.width"), ("dates", ' text-anchor="middle"', ' text-anchor="end"', "fit.width"),
                ("dates", ' text-anchor="middle"', "", "fit.width"), ("timeline", ' r="20"', "", "markup"),
                ("timeline", ' r="20"', ' r="20" stroke="#1F2430"', "markup"), ("timeline", ' r="20"', ' r="2e1"', "markup"),
                ("timeline", ' r="20"', ' r="400"', "fit.width"), ("timeline", 'r="20" fill="#2F6FDB"', 'r="20" fill="#C9CED8"', "contrast"),
                ("timeline", 'r="20" fill="#2F6FDB"', 'r="20" fill="#000000"', "palette"),
                ("timeline", 'r="20" fill="#2F6FDB"', 'r="20" fill="#FFFFFF"', "contrast"),
                ("timeline", 'r="20" fill="#2F6FDB"', 'r="20" fill="#F6F7F9"', "contrast"),
                ("timeline", "<g><rect", '<circle cx="9" cy="9" r="5" fill="#1F2430"></circle><g><rect', "markup"),
                ("timeline", 'stroke="#5A6170"', 'stroke="#C9CED8"', "contrast"), ("table", 'stroke="#1F2430"', 'stroke="#C9CED8"', "contrast"),
                ("options", 'fill="#2F6FDB"', 'fill="#C9CED8"', "contrast"), ("options", ">Open Thursdays<", "> <", "markup"),
                ("options", ">5 fixers<", ">5 fixers ready for every Thursday of the year<", "fit.width"),
                ("table", ">Saturday<", ">Saturday, and every other night of the week we open the doors<", "fit.width"),
                ("flow", 'fill="#2F6FDB"', 'fill="#C9CED8"', "contrast"), ("flow", "<g><rect", "<g><circle", "markup"),
                ("flow", 'font-size="32"', 'font-size="27"', "type-floor")):
            assert old in good[kind], (kind, old)
            got = found(good[kind].replace(old, new, 1))
            assert f"commodore.{rule}" in rules(got), (kind, old, new, got)
        for page in good.values():
            assert rules(found(page, pl.Config(raw, REVIEW))) == {"admiral.markup"}, "a spoken slide takes no drawing"
        # a label is read on the last box before it: a row's tint under its first cell alone is no ground for the next
        dark = good["table"].replace('fill="#F6F7F9"', 'fill="#1F2430"', 1)
        got = [m for r, m in found(dark) if "label “" in m]
        assert len(got) == 1 and "label “Thursday”" in got[0], got
    case("a drawing altered on disk: anchors, dots, rules, a cell's box and a card's edge each name the change", altered)

    def colours():
        faint = view(quiet="#C9CED8")
        for kind, part in (("table", "line"), ("timeline", "dot"), ("options", "tile or card edge"), ("flow", "arrow")):
            got = found(html_of(DRAWINGS[kind], cfg=faint), faint)
            assert rules(got) == {"commodore.contrast"} and any(f"a drawn {part} in #c9ced8" in m for _, m in got), (kind, got)
            tint = view(tint="#C9CED8")
            assert found(html_of(DRAWINGS[kind], cfg=tint), tint) == [], (kind, "a tint is a ground, however faint")
            # an edge in the tint's or a slide ground's colour is an edge still, and one nobody sees
            for same in ({"quiet": "#C9CED8", "tint": "#C9CED8"}, {"quiet": "#F6F7F9"}, {"quiet": "#FFFFFF"}):
                for index in (1, 2):
                    got = found(html_of(DRAWINGS[kind], index, view(**same)), view(**same))
                    assert any(r == "commodore.contrast" and f"a drawn {part} in" in m for r, m in got), (kind, same, index, got)
    case("colours: a rule, a dot, a card's edge and an arrow at 3:1; a tint is a ground", colours)

    def decoded():
        page = html_of(table([["AT&amp;T &frac12;", "m&sup2; & more"], ["?id=9&region=eu", "&copy &nosuch; &hellip;"]], ["Firm", "R&amp;D"]))
        assert [n.text() for n in nodes(page, "text")] == [
            "Firm", "R&D", "AT&T ½", "m² & more", "?id=9&region=eu", "&copy &nosuch; …"]
        assert [n.text() for n in nodes(html_of(steps("a &amp;lt; b", "<i>x</i>")), "text")] == ["a &lt; b", "<i>x</i>"]
    case("a cell's and a step's text is decoded once and drawn as typed", decoded)

    def rows_apart():
        def read(v):
            slide = pl.Slide(html_of(v, statements=[]), "x.html")
            return slide.figures, [n for n, *_ in slide.joined]
        assert read(table([["Replay", "4"], ["Million-row run", "2"]], ["Work", "Weeks"])) == ({"4", "2"}, [])
        assert read(table([["Thousand Oaks", "12%"], ["Dallas", "9%"]], ["Market", "Share, 2027"])) == ({"2027", "12", "9"}, [])
        assert read(table([["a", 250, "", "million"]], "abcd"))[1] == [], "a gap between two cells"
        assert read(table([["a", 250, "million"]], "abc"))[1] == ["250M"]
        for v in ({"kind": "options", "options": [{"name": "Ready in week 4"}, {"name": "Million-user plan"}]},
                  steps("Pilot in week 4", "Million-row run"),
                  {"kind": "timeline", "steps": [{"when": "May", "what": "4"}, {"when": "Million-row run", "what": "x"}]}):
            assert read(v) == ({"4"}, []), v
        # inside one card the next label is read on: a wrapped line whole, two labels as a pair
        long = "Of the rows we keep, it reads all of 250 million"
        assert read({"kind": "options", "options": [{"name": "A", "lines": [long]}, {"name": "B"}, {"name": "C"}]}) == ({"250M"}, [])
        assert read({"kind": "timeline", "steps": [{"when": "Week 4", "what": "Million-row replay"}, {"when": "a", "what": "b"}]})[1] == ["4M"]
    case("a row, a card and a step are read apart; a wrapped line is one label, two neighbours in a card a pair", rows_apart)

    def magnitude_cells():
        def invented(name, v, body, **crew):
            root, _ = sent_deck(work, name, dict({"visual": v}, **crew), body)
            return [m.split(": ", 1)[1].split(",")[0] for r, m in pl.check_root(root, pl.find_config(root))
                    if r == "commodore.invented-number"]
        rows = [["Ops", "250", "million"], ["Ads", "90", "thousand"]]
        v, body = table(rows, ["Team", "Saved", "Unit"]), "\n| Team | Saved | Unit |\n| --- | --- | --- |\n| Ops | **250** | million |\n| Ads | 90 | thousand |"
        mine, ads = "“250” next to “million” reads as 250M", "“90” next to “thousand” reads as 90K"
        assert invented("cells-row", v, body) == []
        assert invented("cells-changed", v, body.replace("250", "25") + "\n\nIt is 250.") == [mine]
        assert invented("cells-prose", v, "Ops saved 250 thousand, Ads 90 thousand.") == [mine]
        assert invented("cells-next", v, body.replace("| million |\n| Ads | 90 |", "| runs |\n| million | 90 |")) == [mine]
        assert invented("cells-both", v, "Runs: 250 and 90.") == [mine, ads]
        # a drawn table's headings are backed by a heading row, a body row of it by none
        years = table([["North", 3, 4]], ["Line", "2026", "Million rides"])
        same = "| Line | 2026 | Million rides |\n| --- | --- | --- |\n| North | 3 | 4 |"
        assert invented("heads-same", years, same) == []
        assert len(invented("heads-body", years, "| a | b |\n| --- | --- |\n| 2026 | Million rides |\n\n3 and 4.")) == 1
        assert len(invented("heads-row", table([["2026", "Million rides"]], ["Year", "What"]), same)) == 1
        assert invented("cells-one", table([["Ops", "250 million"]]), body) == ["250M appears nowhere in " + REVIEW_STEM + ".md"]
        pair = {"kind": "timeline", "steps": [{"when": "Week 4", "what": "Million-row replay"}, {"when": "May", "what": "x"}]}
        row = "| When | What |\n| --- | --- |\n| {} | Million-row replay |"
        assert invented("cells-step", pair, row.format("Week 4")) == [] and len(invented("cells-week", pair, row.format("Week 5") + "\n\n4.")) == 1
        # the row that backs the pair vouches for no line that says the number, on either deck
        root, _ = sent_deck(work, "spoken", {"visual": pair, "headline": "The gate saves $4M"}, row.format("Week 4") + "\n\n4.")
        got = pl.check_root(root, pl.find_config(root))
        for deck in ("admiral", "commodore"):
            assert [m for r, m in got if r == f"{deck}.invented-number"] == [f"crew.html: 4M appears nowhere in {REVIEW_STEM}.md"], (deck, got)
    case("a number beside its unit's cell passes where a body row says the same, and only there; no line borrows it",
         magnitude_cells)

    def cells_apart():
        text = (PLAN / f"{PLAN_STEM}.md").read_text(encoding="utf-8")
        plan = pl.fence_slides(text, pl.find_config(PLAN))[0]

        def carried(v, body="Nothing yet."):
            s = {"id": "steps", "headline": "The steps", "statements": [], "visual": v}
            out = pl.plan_carried(text.replace("```deck", f"{body}\n\n```deck"), "d", [*plan, s], ["commodore"])
            return [m.split(" holds ")[1].split(",")[0] for _, m in out if " holds " in m]
        for v in (table([["Step 1", "March"], ["Step 2", "April"]], ["Step", "Month"]),
                  {"kind": "timeline", "steps": [{"when": "Step 1", "what": "March tagging"}, {"when": "Step 2", "what": "April pilot"}]},
                  steps("Step 1", "March tagging"), {"kind": "options", "options": [{"name": "Plan 1", "lines": ["March"]}, {"name": "B"}]}):
            assert carried(v) == [], v
        assert carried(table([["Step 1", "1 March"]])) == ["1 March"], "a date in one cell"
        for odd in (["bars"], {}, None, 5, "pie"):
            assert carried({"kind": odd}) == [], odd        # the builder's refusal, never a crash here
        for v in ({"kind": "timeline", "steps": [{"when": "1 March", "what": "a"}, {"when": "May", "what": "b"}]}, steps("a", "by 1 March"),
                  {"kind": "options", "options": [{"name": "A"}, {"name": "B", "lines": ["1 March"]}]}):
            assert carried(v) == ["1 March"], v
        # a sum split over two cells is the whole one, where the body states that
        split = table([["Raised", "$730", "million so far"]], "abc")
        assert carried(split) == ["$730"] and carried(split, "They raised $730 million.") == []
        # a date before a cost the body states is still a date
        for v in (table([["March 21", "$5K"]], "ab"), steps("March 21", "x", body="$5K"),
                  {"kind": "timeline", "steps": [{"when": "March 21", "what": "$5K paid"}, {"when": "May", "what": "b"}]},
                  {"kind": "options", "options": [{"name": "March 21", "lines": ["$5K"]}, {"name": "B"}]}):
            assert carried(v, "They paid $5K for 21 tags.") == ["March 21"], v
        # each cell shows its own anchor: the plan's, put in a drawing, is on the screen
        anchors = [w for _, _, w in pl.plan_anchors(text)]
        line = {"id": "a", "headline": "h", "statements": [], "visual": table([[w, "x"] for w in anchors])}
        assert len(anchors) == 4 and not [m for _, m in pl.plan_carried(text, "d", [line], ["commodore"]) if "never shows" in m]
        assert len([m for _, m in pl.plan_carried(text, "d", [line], ["admiral"]) if "never shows" in m]) == 4
    case("plan.carried reads each cell, step and line by itself: Step 1 beside March is no date, 1 March is one", cells_apart)

    def build_and_drift():
        body = "The crew works in May, June and week 12. Key figures."
        for kind, v in DRAWINGS.items():
            pin = {"table": "Saturday", "timeline": "first thursday", "options": "tea included, for the whole", "flow": "repair it"}[kind]
            root, doc = sent_deck(work, f"built-{kind}", {"visual": v}, f"{body} Say: The first Thursday, repair it, "
                                  "tea included, for the whole.", {"commodore_must_appear": {REVIEW_STEM: [pin]}})
            assert run("memo", doc).returncode == 0
            fresh = [p for p in REVIEW.rglob("*.html") if "admiral" in str(p.relative_to(REVIEW))]
            assert fresh and all((root / p.relative_to(REVIEW)).read_bytes() == p.read_bytes() for p in fresh), "the admiral"
            assert pl.check_root(root, pl.find_config(root)) == [], (kind, pl.check_root(root, pl.find_config(root)))
            set_config(root, "builder", {"require_content_file": False})
            name = f"{REVIEW_STEM}-commodore-deck"
            page = root / name / "project" / "slides" / "crew.html"
            before, text = page.read_text(encoding="utf-8"), doc.read_text(encoding="utf-8")
            page.write_text(re.sub(r"(<text[^>]*>)[^<]", r"\1Z", before, count=1), encoding="utf-8")
            assert page.read_text(encoding="utf-8") != before
            assert "deck.generator-drift" in rules(pl.check_root(root, pl.find_config(root))), kind
            page.write_text(before, encoding="utf-8")
            assert text.count(json.dumps(v)) == 1
            other = {k: x for k, x in v.items() if k not in ("highlight", "now")} if kind != "options" else \
                {"kind": kind, "options": [{k: x for k, x in o.items() if k != "pick"} for o in v["options"]]}
            doc.write_text(text.replace(json.dumps(v), json.dumps(other)), encoding="utf-8")
            assert "deck.generator-drift" in rules(pl.check_root(root, pl.find_config(root))), (kind, "a changed source")
            fence = pl.deck_fences(text, pl.find_config(root))[0][1]
            doc.write_text(text.replace("```deck\n" + fence, "").rstrip("`\n") + "\n", encoding="utf-8")
            assert "deck.generator-drift" in rules(pl.check_builder(root / name, pl.find_config(root))), (kind, "a lost fence")
            only = {"id": "crew", "headline": "h", "statements": [], "visual": v}
            assert pl.fence_slides("```deck\n" + json.dumps([only]) + "\n```", pl.find_config(root))[1]["commodore"] is True, kind
    case("each drawing builds, checks clean and pins what it shows; an edit, a new source and a lost fence are drift", build_and_drift)

    def refused_whole():
        for name, v, want in (("wide", steps(*["W" * 10] * 4), "its step's label"), ("row", table([["a"]]), "row 0 (from 0)"),
                              ("picks", {"kind": "options", "options": [{"name": "A", "pick": True}] * 2}, "picks one option at most"),
                              ("half", steps("\ud83d", "b"), "half of a character"), ("index", dict(DRAWINGS["timeline"], now=3), "now is a step's number"),
                              ("tall", table([["a", "b"]] * 6), "its table needs 448px")):
            root, doc = review_copy(work, f"refused-{name}")
            if name == "tall":
                set_config(root, "layout", {"commodore": {"visual_h": 400}})
            sent_visual_edits(root, crew={"visual": v})
            decks = {p: p.read_bytes() for p in root.rglob("*-deck/**/*") if p.is_file()}
            r = run("build", doc)
            assert r.returncode == 1 and want in r.stderr and "Traceback" not in r.stderr, (name, r.stderr)
            assert decks == {p: p.read_bytes() for p in root.rglob("*-deck/**/*") if p.is_file()}, name
    case("a refused table, timeline, options or flow writes neither deck", refused_whole)


def rich_copy(work, name):
    root = work / name
    shutil.copytree(RICH, root, copy_function=shutil.copyfile)
    return root, root / f"{RICH_STEM}.md"


RECORDED = f'"from": "{RICH_STEM}/check.txt"'


def group_sent_screens(scratch):
    print("sent screens — typed lines and a recording: shape, text, files, fit, claims, drift")
    work = scratch / "sent-screens"
    work.mkdir()
    raw = copy_of(pl.find_config(RICH).raw)
    com = pl.Config(raw, RICH).commodore_view()
    root, doc = rich_copy(work, "one")
    tape = root / RICH_STEM / "check.txt"
    clean, fence = tape.read_bytes(), doc.read_text(encoding="utf-8")

    def html_of(cfg=com, index=1, statements=("Go now",), **v):
        s = {"id": "x", "headline": "The replay blocked bad requests", "statements": list(statements), "note": "n",
             "visual": dict({"kind": "screen", "title": "run"}, **v)}
        assert pl._slide_shape(s) is None, pl._slide_shape(s)
        return pl.Look(cfg, doc).commodore_html(s, index, 5)

    def found(page, cfg=com):
        return pl.problems(pl.Slide(page, "x.html"), "t/x", cfg)

    def shown(page):
        return [n.text() for n in pl.Slide(page, "x.html").nodes if n.tag == "text"][1:]

    def refusal(**v):
        try:
            html_of(**v)
        except SystemExit as e:
            return str(e)
        return ""

    def taped(data, **v):
        tape.write_bytes(data if isinstance(data, bytes) else data.encode())
        try:
            says = refusal(**dict({"from": f"{RICH_STEM}/check.txt"}, **v))
            return says or [x.replace(pl.NBSP, " ") for x in shown(html_of(**dict({"from": f"{RICH_STEM}/check.txt"}, **v)))]
        finally:
            tape.write_bytes(clean)

    def shapes():
        def says(**kw):
            return pl._visual_shape(dict({"kind": "screen", "title": "run"}, **kw)) or ""
        for n in (1, 12):
            assert says(lines=["x"] * n) == "", n
        for bad in ([], ["x"] * 13, ["", " "], ["a", 1], "ab", None):
            assert "lines is a list of 1 to 12 texts" in says(lines=bad), bad
        assert says(lines=["", "x"], caption="A sample", wide=True) == "" and "caption is a line" in says(lines=["x"], caption="")
        for kw in ({}, {"lines": ["x"], "from": "a/b.txt"}):
            assert "one of the two" in says(**kw), kw
        for bad in ("", 5, None, ["a"]):
            assert "from is a transcript's path" in says(**{"from": bad}), bad
        for bad in ("", " ", 5, None):
            assert "has a title" in says(lines=["x"], title=bad), bad
        for good in ([1, 1], [2, 13]):
            assert says(**{"from": "a/b.txt", "range": good}) == "", good
        for bad in ([0, 1], [3, 2], [1], [1, 2, 3], [1.0, 2], [True, 2], "12", None):
            assert "range is the [first, last]" in says(**{"from": "a/b.txt", "range": bad}), bad
        assert "range is the [first, last]" in says(lines=["x"], range=[1, 1]) and "takes no" in says(lines=["x"], alt="y")
        only = {"id": "a", "headline": "h", "statements": [], "visual": {"kind": "screen", "title": "t", "lines": ["x"]}}
        assert pl.fence_slides("```deck\n" + json.dumps([only]) + "\n```", com)[1]["commodore"] is True, "a screen asks for the deck"
        assert "a cover takes an image, a figure or a flow" in refusal(lines=["x"], index=0)
    case("a screen: a title, 1 to 12 lines or a recording, a range of a recording alone; it asks for the sent deck", shapes)

    def texts():
        odd = "&lt;b&gt; &amp;&amp; <i> & done"
        assert taped(odd + "\n") == [odd], "a recording is text"
        assert shown(html_of(lines=["a &lt; b & c", "GET /v1?id=9&region=eu&copy=1"])) == [
            x.replace(" ", pl.NBSP) for x in ("a < b & c", "GET /v1?id=9&region=eu&copy=1")], "one typed is decoded once"
        assert taped(clean) == taped(b"\xef\xbb\xbf" + clean) == taped(clean.replace(b"\n", b"\r\n")) == clean.decode().split("\n")[:5]
        assert taped("abcde\t1\nabc\t2\n審査\t3\t\n") == ["abcde   1", "abc     2", "審査    3"], "a tab runs to the next stop"
        assert [x.index("|") for x in taped("\u26a0 jq\t|\n\u2714\ufe0e jq\t|\ncafe\u0301\t|\n\u26a0\ufe0f abcde\t|\n\u2705 abcde\t|\n")] == [
            8, 9, 9, 16, 15], "a mark takes no column, an emoji two"
        for one in ("\U0001f44d", "\U0001f44d\U0001f3fd", "\U0001f469\u200d\U0001f4bb", "\U0001f469\U0001f3fd\u200d\U0001f4bb",
                    "\u2764\ufe0f\u200d\U0001f525", "\uae00", "\u1100\u1173\u11af"):
            assert taped(one + "\t|\n") == [one + " " * 6 + "|"], f"{ascii(one)} is one glyph, two columns wide"
        assert pl.screen_width("\u1100\u1173\u11af" * 12, 32) == pl.screen_width("\uae00" * 12, 32)
        page = html_of(lines=["$ go", "", "  $ x"])
        kinds = [(n.attrs["font-weight"], n.text()) for n in pl.Slide(page, "x").nodes if n.tag == "text"][1:]
        assert kinds == [("700", f"${pl.NBSP}go"), ("400", f"{pl.NBSP * 2}${pl.NBSP}x")] and found(page) == [], "a blank line, a box alone"
        assert taped("x\t" * 30_000 + "\n").startswith("x: its screen's line"), "a wide file is refused, and at once"
        for code in ("\x1b[31m", "\x07", "\r", "\x85", "\u2028", "\u202e", "\u200b"):
            assert "line 3 holds a control or hidden character" in taped(clean.decode().replace("blocked", code + "blocked", 1)), repr(code)
        assert "line 1 holds a control or hidden character (U+000A)" in refusal(lines=["a&#10;b"])
        for code in ("\u200b", "\u200d", "\u034f", "\ufe0f", "\ufe0e", "\u3164", "\u17b5", "\u180b", "\U000e0100", "\u200c", "\u2065", "\U000e0002"):
            assert "hidden character" in refusal(lines=[f"9{code}0 blocked"]), "a reader sees 90, the checks 9 and 0"
            assert "title holds a control or hidden character" in refusal(lines=["x"], title=f"9{code}0 blocked"), repr(code)
        for split in ("\U0001f3f4\U000e0067\U000e0062", "\U0001f3f4\U000e0039\U000e007f", "tur\u200dbo", "$\u200d4", "\u2212\u200d4", "\u0669\u200d\u0660", "e\u0301\u200dt", "1\ufe0f\u200d0", "\u26a0\u202e9"):
            assert "hidden character" in refusal(lines=[split]), ascii(split)
        for seen in (*("\U0001f3f4" + "".join(chr(0xE0000 + ord(c)) for c in "gb" + r) + "\U000e007f ok" for r in ("eng", "sct", "wls")),
                     "\u26a0\ufe0f 9", "\U0001f469\U0001f3fd\u200d\U0001f4bb ok", "\U0001f3f3\ufe0f\u200d\U0001f308", "1\ufe0f\u20e3 go", "\u28ff\u2800\u28ff",
                     "\u2714\ufe0e Bottle jq", "\u203c\ufe0f 2 failed", "\u3030\ufe0f", "\u0dc1\u0dca\u200d\u0dbb\u0dd3", "\u0645\u06cc\u200c\u062e", "\u845b\U000e0100\u57ce"):
            assert taped(seen + "\n") == [seen] and refusal(lines=["x"], title=seen) == "", ascii(seen)
        for v in ({"title": "x", "lines": ["\u3164"]}, {"title": "\u3164", "lines": ["x"]}):
            assert pl._visual_shape(dict(v, kind="screen")), "a filler shows nothing"
        for nothing in ("", "\n\n\n", "  \n\t\n", "\u3164\n", "\u2800\u2800\n"):
            assert "lines hold nothing to read" in taped(nothing), repr(nothing)
        assert "hold nothing to read" in taped("a\n \nb\n", range=[2, 2]) and "does not read as UTF-8" in taped(b"caf\xe9\n")
        many = "".join(f"line {n}\n" for n in range(1, 15))
        assert "not 14: name the ones to show" in taped(many) and "not 13:" in taped(many, range=[1, 13])
        assert taped(many, range=[5, 14]) == [f"line {n}" for n in range(5, 15)] and len(taped(many, range=[14, 14])) == 1
        assert "ends at line 15, and it has 14" in taped(many, range=[14, 15])
        assert taped("a\nb\n\n\n", range=[1, 4]) == ["a", "b"] == taped("a\nb\n\n\n")
        assert "and it has 4" in taped("a\nb\n\n\n", range=[1, 5]), "a range counts the blank lines at the end"
    case("a recording is drawn as it reads: entities, BOM, CRLF, tabs; a control character, a blank or a bad range is refused", texts)

    def files():
        stem = RICH_STEM
        made = root / stem
        (made / "big.txt").write_bytes(b"x" * (pl.RECORDING_MAX + 1))
        (made / "edge.txt").write_bytes(b"x\n" + b"\n" * (pl.RECORDING_MAX - 2))
        (made / "linked.txt").symlink_to("check.txt")
        (made / "sub").symlink_to(".")
        (made / "dir.txt").mkdir()
        os.mkfifo(made / "pipe.txt")
        (root / "loose.txt").write_text("x\n", encoding="utf-8")
        try:
            for src, why in ((f"{stem}/check.txt", None), (f"./{stem}/check.txt", None), (f"{stem}/edge.txt", None),
                             ("loose.txt", "lives in"), (f"{stem}/../loose.txt", "lives in"), (str(tape), "lives in"),
                             (f"~/{stem}/check.txt", "lives in"), (f"{stem}/flow.svg", "is a .txt file"),
                             (f"{stem}/gone.txt", "no such file"), (f"{stem}/Check.txt", "no such file"), (f"{stem}/a\0b.txt", "no such file"),
                             (f"{stem}/{'a' * 300}.txt", "no such file"), (f"{stem}/linked.txt", "is a link"),
                             (f"{stem}/sub/check.txt", "is a link"), (f"{stem}/dir.txt", "no regular file"),
                             (f"{stem}/pipe.txt", "no regular file"), (f"{stem}/big.txt", "over 1000000"),
                             (f"{stem}/check.txt/x.txt", "does not read")):
                got = pl.file_problem(doc, src, ".txt", "transcript")
                assert got is None if why is None else got and why in got, (src, got)
                assert (refusal(**{"from": src}) == "") == (why is None), src
            # a check names the file by commodore.figure beside the drift; a build writes nothing
            before = {p: p.read_bytes() for p in root.rglob("*-deck/**/*") if p.is_file()}
            for bad in (f'"from": "{stem}/linked.txt"', f'{RECORDED}, "range": [4, 9]'):
                doc.write_text(fence.replace(RECORDED, bad), encoding="utf-8")
                got = pl.check_root(root, pl.find_config(root))
                assert rules(got) == {"commodore.figure", "deck.generator-drift"}, got
                r = run("build", doc)
                assert r.returncode == 1 and "Traceback" not in r.stderr, r.stderr
                assert before == {p: p.read_bytes() for p in before}
        finally:
            doc.write_text(fence, encoding="utf-8")
    case("a transcript is a small file of the document's own folder: no link, no way out, no other spelling", files)

    def fits():
        page = html_of(lines=["x"])
        assert found(page) == [] and 'width="820"' in page and "flex-direction:row" in page
        for kw in ({"wide": True}, {"statements": ()}):
            assert 'width="1664"' in html_of(lines=["x"], **kw) and found(html_of(lines=["x"], **kw)) == [], kw
        for glyph, most in (("m", 37), ("─", 37), ("審", 18), ("é", 37), ("🚢", 16)):
            assert found(html_of(lines=[glyph * most])) == [], glyph
            says = refusal(lines=["a", glyph * (most + 1)])
            assert "its screen's line" in says and "about 37 characters" in says and '"wide": true' in says, says
            assert found(html_of(lines=[glyph * (most + 1)], wide=True)) == [], glyph
            long = found(page.replace(">x</text>", f">{glyph * (most + 1)}</text>"))
            assert "commodore.fit.width" in rules(long), (glyph, long)
        assert '"wide": true' not in refusal(lines=["m" * 90], wide=True)
        bold = "$ " + "\u2501" * 34            # a command is bold, and a bold box line a whole em
        assert "its screen's line" in refusal(lines=[bold]) and refusal(lines=[bold[2:]]) == "" == refusal(lines=["$ " + "\u2501" * 22])
        stored = page.replace(">x</text>", f">{bold}</text>")
        assert found(stored) == [] and "commodore.fit.width" in rules(found(stored.replace('font-weight="400"', 'font-weight="700"')))
        assert "its screen's title" in refusal(lines=["x"], title="W" * 40)
        assert "its screen needs 644px" in refusal(lines=["x"] * 12), "twelve lines are too tall for the default height"
        small = pl.Config(dict(raw, layout=dict(raw["layout"], commodore={"visual_h": 700})), RICH).commodore_view()
        assert found(html_of(small, lines=["x"] * 12), small) == [], "the default colours are the ink and the paper"
        pale = pl.Config(dict(raw, layout=dict(raw["layout"], commodore={"screen": "#D5DEDB", "screen_ink": "#10222B"})), RICH)
        assert found(html_of(pale.commodore_view(), lines=["x"]), pale.commodore_view()) == [], "a screen's colour is a ground"
        page = html_of(lines=["one", "two"])
        for old, new, rule in ((' font-family="ui', ' font-family="Papyrus, ui', "markup"), ('fill="#F4F7F5" font', 'fill="#4C5F68" font', "contrast"),
                               ('font-size="32" font-weight="400"', 'font-size="20" font-weight="400"', "type-floor"),
                               ("<circle", '<image href="x"></image><circle', "markup")):
            assert old in page and f"commodore.{rule}" in rules(found(page.replace(old, new, 1))), (old, new)
        assert rules(found(page, pl.Config(raw, RICH))) == {"admiral.markup"}, "a spoken slide takes no screen"
    case("a screen beside the text or wide: a line that fits by its columns, on the builder's slide and on a stored one", fits)

    def carried():
        s = {"id": "s", "headline": "h", "statements": [], "visual": {"kind": "screen", "title": "Due 3 May", "lines": ["on 14 March", "$5K"]}}
        assert pl._screen(s, "commodore")[-3:] == ["Due 3 May", "on 14 March", "$5K"] and "$5K" not in pl._screen(s, "admiral")
        s["visual"] = {"kind": "screen", "title": "run", "from": f"{RICH_STEM}/check.txt"}
        assert pl._screen(s, "commodore")[-1] == "run", "a recording states no anchor"
        plan, md = plan_copy(work, "plan")
        text = md.read_text(encoding="utf-8")
        a, b = text.index("```deck\n") + len("```deck\n"), text.rindex("```")
        slides = json.loads(text[a:b])
        assert "9 April" not in text[:a]
        (md.parent / PLAN_STEM).mkdir(exist_ok=True)
        def says(line, body=text, **v):
            (md.parent / PLAN_STEM / "run.txt").write_text(line + "\n", encoding="utf-8")
            slides[-1]["visual"] = dict({"kind": "screen", "title": "run"}, **(v or {"from": f"{PLAN_STEM}/run.txt"}))
            return [m for _, m in pl.plan_carried(body, md.name, slides, ["commodore"], md=md)]
        clear = says("all done")
        for line, held in (("tagging done by 9 April", "9 April"), ("costs   $140 a week", "$140"), ("&lt;due 9 April>", "9 April"),
                           ("due April  9", "April 9"), ("DUE APRIL  9", "April 9"), ('<step due="9 April" n="1"/>', "9 April"),
                           ("Total   $    140", "$ 140"), ("tag\t$\t140", "$ 140"), ("tag   March 29   done", "March 29")):
            new = [m for m in says(line) if m not in clear]
            assert len(new) == 1 and held in new[0] and "does not state" in new[0], (line, new)
            assert new == [m for m in says("x", lines=[line]) if m not in clear], "recorded as typed"
        for line in ("February   26", "round 9    April", "March\xa0\xa0\xa026"):
            assert says(line) == clear == says("x", lines=[line]), (line, "two columns")
        for line in ("price &pound;140", "due 9&nbsp;April"):
            assert says(line) == clear, (line, "a recording's characters are drawn as they read")
        raised = text.replace("## The plan", "We raised $250 million.\n\n## The plan", 1)
        assert says("raised $250  million", raised) == clear == says("x", raised, lines=["raised $250  million"])
        assert any("9 April" in m for m in says("x", lines=["x"], title="<due 9 April>")), "a title is drawn as it reads"
        says("done by 9 April")
        md.write_text(text[:a] + json.dumps(slides) + "\n" + text[b:], encoding="utf-8")
        assert any(r == "plan.carried" and "9 April" in m for r, m in pl.check_documents(plan, pl.find_config(plan))), "the check names the file"
        assert says("done by 9 April", text.replace("## The plan", "Tagging ends on 9 April.\n\n## The plan", 1)) == clear
        assert says("\x1b[31m9 April") == clear, "commodore.figure reports it"
    case("plan.carried reads a screen's title and typed lines one by one; a recording states no anchor, and no date or sum the body lacks", carried)

    def claims():
        old, pin = root / "pitch.json", "id=9&region=eu"
        conf, page = json.loads(old.read_text(encoding="utf-8")), root / f"{RICH_STEM}-commodore-deck" / "project" / "slides" / "replay.html"
        def got():
            return pl.check_root(root, pl.find_config(root))
        try:
            tape.write_text(f"the old gate is\nclosed for good\nhttps://example.org/?{pin}\nfetch('x')\n", encoding="utf-8")
            doc.write_text(fence.replace("\nRead the guide", f"\nThe old gate is closed. Call `?{pin}`.\n\nRead the guide", 1), encoding="utf-8")
            conf["claims"].update(retired=[["£250K a year", "it is $4K"]], must_appear={RICH_STEM: [pin]},
                                  commodore_must_appear={RICH_STEM: [pin, "old gate is closed"]})
            old.write_text(json.dumps(conf), encoding="utf-8")
            assert run("build", doc).returncode == 0 and run("memo", doc, "--replace").returncode == 0
            assert got() == [], got()             # a recorded address and call are words on a slide
            conf["claims"]["retired"].append(["old gate is closed", "it was reopened"])
            old.write_text(json.dumps(conf), encoding="utf-8")
            assert any(r == "claims.retired" and "replay.html" in m for r, m in got()), got()
            conf["claims"]["retired"].pop()
            old.write_text(json.dumps(conf), encoding="utf-8")
            (root / "notes.html").write_text("<!doctype html><p>Saves &pound250K a year</p>", encoding="utf-8")
            assert [("notes.html" in m) for r, m in got() if r.startswith("claims.")] == [True], got()
            # out of its label the same address reaches outside
            text = page.read_text(encoding="utf-8")
            page.write_text(text.replace("<circle", '<circle fill="https://example.org/a"', 1), encoding="utf-8")
            assert "deck.external" in rules(got())
            page.write_text(text, encoding="utf-8")
            doc.write_text(fence.replace("\nRead the guide", "\nIt stored $250K.\n\nRead the guide", 1), encoding="utf-8")
            shutil.copyfile(RICH / "pitch.json", old)
            for lines, num in (("done in 977 s", "977"), ("stored 250  million", "250M"), ("stored 250\tmillion", "250M"),
                               ("$ git diff HEAD~9\nM\tREADME.md", None), ("stored 250\n\tmillion", None), ("250   M", None)):
                tape.write_text(lines + "\n", encoding="utf-8")
                assert run("build", doc).returncode == 0
                bad = [m for r, m in got() if r == "commodore.invented-number"]
                assert len(bad) == (num is not None) and all(f": {num} appears nowhere" in m for m in bad), (lines, bad)
        finally:
            (root / "notes.html").unlink(missing_ok=True)
            tape.write_bytes(clean)
            doc.write_text(fence, encoding="utf-8")
            shutil.copyfile(RICH / "pitch.json", old)
            assert run("build", doc).returncode == 0 and run("memo", doc, "--replace").returncode == 0
    case("a recording's words are the deck's: a phrase over two lines, a query, a number no body states; an address loads nothing",
         claims)

    def drift():
        assert pl.check_root(root, pl.find_config(root)) == [], pl.check_root(root, pl.find_config(root))
        set_config(root, "builder", {"require_content_file": False})
        def stale():
            return "deck.generator-drift" in rules(pl.check_root(root, pl.find_config(root)))
        page = root / f"{RICH_STEM}-commodore-deck" / "project" / "slides" / "replay.html"
        text = page.read_text(encoding="utf-8")
        for path, old, new in ((page, "passed", "missed"), (tape, "blocked", "stopped"), (doc, RECORDED, RECORDED + ', "range": [1, 4]'),
                               (doc, "```deck", "```json")):
            whole = path.read_text(encoding="utf-8")
            path.write_text(whole.replace(old, new, 1), encoding="utf-8")
            assert stale(), (path.name, new)
            path.write_text(whole, encoding="utf-8")
        assert not stale() and page.read_text(encoding="utf-8") == text
        tape.write_text(clean.decode().replace("blocked", "stopped", 1), encoding="utf-8")
        admiral = [p.read_bytes() for p in sorted(root.glob("*-admiral-deck/**/*.html"))]
        assert run("build", doc).returncode == 0 and pl.check_root(root, pl.find_config(root)) == []
        assert "stopped" in page.read_text(encoding="utf-8")
        assert admiral == [p.read_bytes() for p in sorted(RICH.glob("*-admiral-deck/**/*.html"))], "the spoken deck shows no screen"
    case("an edited slide, recording, range or a lost fence is drift until the deck is rebuilt; the spoken deck stays as it was", drift)


def group_sent_figures(scratch):
    print("sent figures — an author's SVG inlined: placement, grammar, labels, paint, ids, claims, drift, publish")
    work = scratch / "sent-figures"
    work.mkdir()
    raw = copy_of(pl.find_config(RICH).raw)
    com = pl.Config(raw, RICH).commodore_view()
    root, doc = rich_copy(work, "one")
    fig, src = root / RICH_STEM / "flow.svg", f"{RICH_STEM}/flow.svg"
    clean, fence, conf = fig.read_bytes(), doc.read_text(encoding="utf-8"), (root / "pitch.json").read_text(encoding="utf-8")
    line = next(x for x in fence.split("\n") if x.startswith("![") and "flow.svg" in x)
    ink = 'font-size="40" fill="#10222B"'

    def drawn(body, head='viewBox="0 0 800 400"', cfg=com, sid="x", alt="A request passes the gate", size=(820, 560)):
        """The figure a slide would hold, or why it holds none."""
        fig.write_bytes(body if isinstance(body, bytes) else f'<svg xmlns="http://www.w3.org/2000/svg" {head}>{body}</svg>'.encode())
        try:
            return pl.figure_svg(doc, {"src": src, "alt": alt}, sid, cfg, *size)
        except ValueError as e:
            return str(e)
        finally:
            fig.write_bytes(clean)

    def stored(svg, cfg=com):
        assert svg.startswith("<svg "), svg
        s = {"id": "x", "headline": "The gate is open", "statements": ["Go now"], "note": "n", "visual": {"kind": "figure", "src": src, "alt": "a"}}
        page = pl.Look(com, doc).commodore_html(s, 1, 5)
        return pl.problems(pl.Slide(re.sub(r"<svg .*</svg>", lambda _: svg, page, flags=re.S), "x.html"), "t/x", cfg)

    def labels(svg):
        assert svg.startswith("<svg "), svg
        return [n.text() for n in pl.Slide(f"<section>{svg}</section>").nodes if n.tag == "text"]

    @contextlib.contextmanager
    def restored():
        try:
            yield
        finally:
            fig.write_bytes(clean)
            doc.write_text(fence, encoding="utf-8")
            (root / "pitch.json").write_text(conf, encoding="utf-8")

    def got():
        return pl.check_root(root, pl.find_config(root))

    def shapes():
        good = {"kind": "figure", "src": src, "alt": "Flow"}
        assert pl._visual_shape(good) is None and pl._visual_shape(dict(good, wide=True)) is None
        for bad in ({"src": ""}, {"src": 5}, {"alt": " "}, {"alt": None}):
            assert "has a src, the path of an SVG file" in pl._visual_shape(dict(good, **bad)), bad
        assert "takes no" in pl._visual_shape(dict(good, url="x"))
        s = {"id": "x", "headline": "The gate is open", "statements": ["Go now"], "note": "n", "visual": good}
        look = pl.Look(com, doc)
        for index, kw, wide in ((0, {}, 820), (1, {}, 820), (1, {"visual": dict(good, wide=True)}, None), (1, {"statements": []}, None)):
            page = look.commodore_html(dict(s, **kw), index, 5)
            size = [float(x) for x in re.search(r'<svg id="x-figure" width="([\d.]+)" height="([\d.]+)"', page).groups()]
            assert abs(size[0] / size[1] - 2) < 0.01 and (size[0] == wide if wide else size[0] > 820), (index, size)
            assert pl.problems(pl.Slide(page, "x.html"), "t/x", com) == [], (index, kw)
    case("a figure has a file and an alt; it stands beside a cover's title or the text, or wide, in its own shape", shapes)

    def placement():
        text = fence.replace(line + "\n", "@@\n", 1)
        assert text != fence
        alt = line[2:line.index("]")]
        def shown(block):
            doc.write_text(text.replace("@@", block), encoding="utf-8")
            page = pl.memo_page(doc, pl.find_config(root))[0]
            ok = pl._placed(doc, src, com)
            assert page is None or ("<figure" in page) == ok, (block, ok)
            assert pl._placed(doc, "./" + src, com) == ok and ("no image line" in drawn("")) == (not ok), block
            return ok
        with restored():
            for ok in (line, f"![{alt}](<{src}>)", f'![{alt}]({src} "The flow")', f"![{alt}](./{src})", f"> {line}", f"- {line}",
                       f"The flow.\n\n{line}\n\nThe gate.", f"The flow.\n<!-- by hand -->\n{line}\n<!-- end -->\nThe gate.",
                       f"The flow.\n```\ncode\n```\n{line}\n```\ncode\n```\nThe gate."):
                assert shown(ok), ok
            for no in (f"The flow:\n{line}", f"{line}\nThe gate.", f"So: {line}", f"<!--\n{line}\n-->", f"```\n{line}\n```",
                       f"- ```\n  {line}\n  ```", f"`{line}`", "", line.replace("flow.svg", "other.svg"), line.replace(RICH_STEM, "other"),
                       f"[the flow]({src})"):
                assert not shown(no), no
            doc.write_text(text.replace("@@", f"The flow:\n{line}"), encoding="utf-8")
            assert rules(got()) >= {"commodore.figure", "deck.generator-drift"}, got()
            r = run("build", doc)
            assert r.returncode == 1 and "a blank line above and below" in r.stderr and "Traceback" not in r.stderr, r.stderr
    case("a figure stands on an image line the captain page inlines: its own line, in a quote or a list, never in prose, a comment or code",
         placement)

    def files():
        def refused(name):
            try:
                return pl.figure_svg(doc, {"src": name, "alt": "a"}, "x", com, 820, 560)[:0]
            except ValueError as e:
                return str(e)
        made = root / RICH_STEM
        for name in ("my flow.svg", "flow(1).svg"):
            (made / name).write_bytes(clean)
        (made / "linked.svg").symlink_to("flow.svg")
        for bad, why in ((f"{RICH_STEM}/gone.svg", "no such file"), (f"{RICH_STEM}/my flow.svg", "rename the file"),
                         (f"{RICH_STEM}/flow(1).svg", "rename the file"), (f"{RICH_STEM}/linked.svg", "is a link"), ("flow.svg", "lives in"),
                         (f"{RICH_STEM}/check.txt", "is a .svg file"), (f"{RICH_STEM}/../{src}", "lives in")):
            assert why in refused(bad), (bad, refused(bad))
        for name in ("linked.svg", "my flow.svg", "flow(1).svg"):
            (made / name).unlink()
        ns = 'xmlns="http://www.w3.org/2000/svg"'
        for data, why in ((b"", "does not read as an SVG"), (b"<svg", "does not read as an SVG"), (b"\xff\xfe<", "does not read as an SVG"),
                          (b'<svg viewBox="0 0 9 9"/>', "its root is no <svg xmlns="), (f"<g {ns}/>".encode(), "its root is no <svg"),
                          (f'<!DOCTYPE svg><svg {ns} viewBox="0 0 9 9"/>'.encode(), "<!DOCTYPE"),
                          (f'<?xml-stylesheet href="a.css"?><svg {ns} viewBox="0 0 9 9"/>'.encode(), "<?xml-stylesheet"),
                          (f'<svg {ns} viewBox="0 0 9 9">{"<g>" * 61}{"</g>" * 61}</svg>'.encode(), "nests more than 60 deep"),
                          (f'<svg {ns} viewBox="0 0 9 9">{"<g>" * 50_000}{"</g>" * 50_000}</svg>'.encode(), "nests more than 60 deep"),
                          (f'<svg {ns}/>'.encode(), "needs a viewBox"), (f'<svg {ns} width="100%" height="9"/>'.encode(), "needs a viewBox"),
                          (f'<svg {ns} viewBox="0 0 0 9"/>'.encode(), "needs a viewBox"), (f'<svg {ns} viewBox="0 0 nan 9"/>'.encode(), "needs a viewBox"),
                          (f'<svg {ns} viewBox="0 0 1e9 9"/>'.encode(), "needs a viewBox")):
            says = drawn(data)
            assert why in says and says.startswith(src), (data[:60], says)
        assert 'viewBox="0 0 80 40"' in drawn("", 'width="80px" height="40"'), "a size in px gives the box"
        assert 'viewBox="-5 0 80 40"' in drawn("", 'viewBox="-5, 0 80,40" width="9" height="999" preserveAspectRatio="none"')
        svg = drawn("<title>In the file</title><desc>250 million</desc>", alt="A &amp; <b> gate")
        assert svg.count("<title>") == 1 and "<title>A &amp; &lt;b&gt; gate</title>" in svg and "250" not in svg, svg
    case("a figure's file is an SVG of the document's own that reads as XML: no link, DOCTYPE, stylesheet, deep nest or missing box", files)

    def closed():
        box = 'width="9" height="9"'
        grad = '<defs><linearGradient id="g"><stop offset="0" stop-color="#0A6F66"/></linearGradient></defs>'
        for body in ("<script>x</script>", "<style>a{}</style>", "<foreignObject/>", "<svg/>", "<image href='data:image/svg+xml;base64,AA=='/>",
                     "<use href='#a'/>", "<mask/>", "<filter/>", "<a href='https://example.org'/>", "<symbol/>", "<animate/>", "<Rect/>",
                     '<x:rect xmlns:x="urn:x"/>'):
            assert "is outside what a figure may hold" in drawn(body), body
        for attr in ('onclick="x()"', 'opacity="0.5"', 'fill-opacity="0"', 'display="none"', 'visibility="hidden"', 'class="a"', 'mask="url(#a)"',
                     'filter="url(#a)"', 'href="#a"', 'xmlns:x="urn:x" x:href="#a"', 'style="opacity:0.5"', 'style="display:none"'):
            says = drawn(f'<rect {box} fill="#0A6F66" {attr}/>')
            assert "which a figure may not" in says and "<rect>" in says, (attr, says)
        for attr in ('fill="red"', 'fill="currentColor"', 'fill="rgb(1,2,3)"', 'fill=""', 'fill="url(https://example.org/a#g)"', r'fill="\75rl(#g)"',
                     'fill="var(--a)"', 'transform="scale(2)"', 'transform="matrix(1 0 0 1 0 0)"', 'x="nan"', 'x="1e9"', 'x="5%"', 'x="١"', 'x=""',
                     'style="fill:/**/#0A6F66"'):
            says = drawn(f'<rect {box} {attr}/>')
            assert "not a form a figure may use" in says, (attr, says)
        assert "twice or with a mark" in drawn(f'<rect {box} style="fill:#0A6F66;fill:#FFFFFF"/>')
        for body in (f'<rect {box} fill="url(#gone)"/>', f'{grad}<rect {box} clip-path="url(#g)"/>', f'{grad}<line x2="9" marker-end="url(#g)"/>'):
            assert "of that id" in drawn(body), body
        svg = drawn(f'<defs><clipPath id="24px"><rect {box}/></clipPath></defs><rect id="24" width="9px" height="9" fill="#0A6F66" clip-path="url(#24px)"/>')
        assert 'id="x-f-24px"' in svg and 'width="9"' in svg and stored(svg) == [], "an id that ends in px is a name"
        assert "carries xml:space," in drawn(f'<text x="9" y="99" {ink} xml:space="preserve">Gate</text>')
        assert "has an id another element has" in drawn(f'<rect id="a" {box}/><rect id="a" {box}/>')
        assert "[CDATA[" in drawn(f'<text x="9" y="99" {ink}><![CDATA[Gate 77]]></text>') and "outside a <text>" in drawn("Gate 77")
        svg = drawn(f'{grad}<rect id="figure" {box} style="fill: url( \'#g\' )"/><path d="M0,0 L9-9.5e0 z" style="fill:none;stroke:#0A6F66"/>'
                    '<g id="b" transform="translate(5 5) rotate(45, 4, 4)"><circle r="4" fill="#0A6F66"/></g>', sid="two words")
        assert stored(svg) == [] and 'fill="url(#two-words-f-g)"' in svg and "style=" not in svg, svg
        ids = re.findall(r' id="([^"]+)"', svg)
        assert ids == ["two-words-figure", "two-words-f-g", "two-words-f-figure", "two-words-f-b"], ids
        assert "<linearGradient" in svg and "marker-end=\"url(#cover-f-arrow)\"" in drawn(clean, sid="cover")
        # a stored slide is read by the same grammar
        for old, new in ((' fill="url', ' opacity="0" fill="url'), ("</title>", "</title><image href='x'></image>"), ("#two-words-f-g)", "#gone)"),
                         ('viewBox="0 0 800 400"', ""), ("<title>", "<desc>x</desc><title>"), (' width="820"', "")):
            assert old in svg and "commodore.markup" in rules(stored(svg.replace(old, new, 1))), (old, new)
        plain = svg.replace(' id="two-words-figure"', "", 1)
        assert "commodore.markup" in rules(stored(plain)), "with no id it is held to what the builder draws"
    case("a figure holds static shapes, checked paint and its own references, at the build and on a stored slide; nothing loads, fades or styles",
         closed)

    def whole_labels():
        at = f'x="9" y="99" {ink}'
        for body, want in ((f'<text {at}>3<tspan font-weight="700">8</tspan>%</text>', ["38%"]), (f"<text {at}>$<tspan>4</tspan>M</text>", ["$4M"]),
                           (f'<text {at}>\n  250 <tspan font-size="60">million</tspan>\n rows </text>', ["250 million rows"]),
                           (f'<text {at}>12</text><text x="9" y="150" {ink}>34</text>', ["12", "34"]),
                           (f"<g>{'<text ' + at + '>12</text>'}<text x='60' y='99' {ink}>34</text></g>", ["12", "34"])):
            svg = drawn(body)
            assert labels(svg) == want and stored(svg) == [], (body, svg)
        one = "one complete number with its unit in one label"
        for body in (f'<text {at}>3<tspan dx="0">8</tspan>%</text>', f'<text {at}>3<tspan dy="0.01">8</tspan>%</text>', f'<text {at} dx="0 1 2">38%</text>',
                     f'<text {at}>$4<tspan x="60">M</tspan></text>', f'<text {at}>12<tspan x="9" y="150">34</tspan></text>', f'<text {at} rotate="0">38%</text>',
                     f'<text x="9 30" y="99" {ink}>38</text>', f'<text {at} textLength="90">38%</text>', f'<text {at} letter-spacing="0">38%</text>'):
            says = drawn(body)
            assert says.startswith(f"{src}: ") and one in says and "“" in says, (body, says)
        for body in (f'<g transform="translate(5,5)"><text {at}>Gate</text></g>', f'<g transform="rotate(0)"><g><text {at}>Gate</text></g></g>',
                     f'<defs><clipPath id="c"><rect width="9" height="9"/></clipPath></defs><g clip-path="url(#c)"><text {at}>Gate</text></g>'):
            assert "take it out of that group and give it its own x and y" in drawn(body), body
        assert "carries transform" in drawn(f'<text {at} transform="translate(5,5)">Gate</text>')
        for body, why in ((f"<text {at}> </text>", "nothing to read"), (f"<text {at}>9\u200b0</text>", "U+200B"), ('<text x="9" y="99" fill="#10222B">Gate</text>', "no font-size"),
                          (f"<text {at}>Gate<title>x</title><desc>y</desc></text>", None), (f'<text {at}>Gate<a>x</a></text>', "outside what")):
            says = drawn(body)
            assert why in says if why else labels(says) == ["Gate"], (body, says)
    case("a label is whole at one x and y: spans that only style join, one that moves a digit or a unit is refused with the rewrite", whole_labels)

    def seen():
        for inner in ("Rollback in a day", '<tspan font-weight="700">Rollback in a day</tspan>'):
            def put(at, before="", after=""):
                return drawn(f"{before}<text {at} {ink}>{inner}</text>{after}")
            for body in (put('x="-9999" y="99"'), put('x="9" y="9000"'), put('x="700" y="99"'), put('x="9" y="9"'), put('x="9" y="399"'),
                         put('x="300" y="99" text-anchor="end"'), put('x="9" y="99" text-anchor="middle"'),
                         put('x="9" y="99"', '<g transform="translate(-9999,0)">', "</g>"), put('x="9" y="99"', "<rect>", "</rect>"),
                         put('x="9" y="99"', "<defs>", "</defs>"), put('x="9" y="99"', '<defs><clipPath id="c">', "</clipPath></defs>")):
                assert body.startswith(f"{src}: <text> “Rollback in a day"), body
            for at in ('x="9" y="99"', 'x="780" y="99" text-anchor="end"', 'x="400" y="99" text-anchor="middle"'):
                assert stored(put(at)) == [], at
        near = drawn(f'<text x="9" y="99" {ink}>Gate</text>')
        for old, new in (('x="9"', 'x="-9999"'), ('y="99"', 'y="9000"'), ("<text ", '<g transform="translate(-9999)"><text ')):
            bad = near.replace(old, new, 1).replace("</text>", "</text></g>" if "<g" in new else "</text>")
            assert "commodore.markup" in rules(stored(bad)), (old, new)
        # paint: a fill handed down is the label's, one of no plain colour or a stroke may hide it
        for paint in ('<g fill="none">', '<g fill="#10222B" stroke="#F4F7F5">'):
            assert "a viewer may not see it" in (says := drawn(f'{paint}<text x="9" y="99" font-size="40">Gate</text></g>')) or "takes a stroke" in says, says
        inside = drawn('<g fill="#10222B" font-size="40" text-anchor="middle"><text x="400" y="99">Gate</text></g>')
        assert stored(inside) == [], "size, anchor and fill come from the group"
        assert "past the edge" in drawn('<g fill="#10222B" font-size="40" text-anchor="end"><text x="9" y="99">Gate</text></g>')
        assert "a viewer may not see it" in drawn(f'<text x="9" y="99" {ink}>Ga<tspan fill="none">te</tspan></text>')
        assert stored(drawn('<text x="9" y="99" font-size="40" fill="none"><tspan fill="#10222B">Gate</tspan></text>')) == [], "the span has all the ink"
    case("every label is painted and inside the box, its own words or a span's: off the canvas, in a shape or in <defs> it is refused", seen)

    def paint():
        def says(body, cfg=com):
            return [m for r, m in stored(drawn(body, cfg=cfg), cfg) if r == "commodore.palette"]
        box = 'width="9" height="9"'
        for body, want in ((f'<rect {box} fill="#123456"/>', "#123456"), (f'<rect {box}/>', "filled in black"), (f'<g fill="#123456"><rect {box}/></g>', "#123456"),
                           ('<text x="9" y="99" font-size="40" fill="#123456"><tspan font-weight="700">Gate</tspan></text>', "#123456"),
                           ('<g fill="#123456"><text x="9" y="99" font-size="40"><tspan><tspan>Gate</tspan></tspan></text></g>', "#123456"),
                           ('<text x="9" y="99" font-size="40" fill="#123456"><tspan fill="#10222B">Gate</tspan></text>', None),
                           (f'<g fill="#000000" stroke="#123456"><rect {box} fill="#0A6F66" stroke="none"/></g>', None),
                           (f'<g stroke="#123456"><rect {box} fill="none"/></g>', "#123456"),
                           ('<path d="M0,9 L90,9" stroke="#0A6F66"/>', 'or fill="none"'), ('<path d="M0,9 L90,9" fill="none" stroke="#0A6F66"/>', None),
                           (f'<rect x="0.30000000000000004" {box} fill="#0A6F66"/>', None),
                           (f'<rect {box} fill="#123456" style="fill:#0A6F66"/>', None), (f'<rect {box} fill="#0A6F66" style="fill:#123456"/>', "#123456"),
                           ('<line x2="9" stroke="#123456"/>', "#123456"), (f'<g fill="#0A6F66"><rect {box}/></g>', None), (f'<rect {box} fill="none"/>', None),
                           ('<text x="9" y="99" font-size="40">Gate</text>', "filled in black"),
                           (f'<text x="9" y="99" {ink}>Ga<tspan fill="#123456">te</tspan></text>', "#123456"),
                           ('<defs><linearGradient id="g"><stop offset="0"/></linearGradient></defs>', "<stop> sets no stop-color"),
                           (f'<defs><clipPath id="c"><rect {box}/></clipPath></defs><rect {box} fill="#0A6F66" clip-path="url(#c)"/>', None)):
            found = says(body)
            assert len(found) == (want is not None) and (want is None or want in found[0]), (body, found)
        own = pl.Config(dict(raw, commodore=dict(raw["commodore"], check_figure_palette=False)), RICH).commodore_view()
        assert says(f'<rect {box} fill="#123456"/><rect {box}/>', own) == []
        small = f'<text x="9" y="99" fill="#10222B" font-size="{{}}">Gate</text>'
        for px, ok in ((27.4, True), (27.3, False)):       # drawn at 820 / 800
            found = rules(stored(drawn(small.format(px), cfg=own), own))
            assert found == (set() if ok else {"commodore.type-floor"}), (px, found)
        assert "commodore.type-floor" in rules(stored(drawn(f'<text x="9" y="99" {ink}>9<tspan font-size="20">M</tspan></text>')))
        # the switch is a figure's alone: a drawn visual keeps its palette and its contrast
        s = {"id": "x", "headline": "The gate is open", "statements": [], "note": "n", "visual": {"kind": "flow", "steps": [{"label": "Request"}, {"label": "Gate"}]}}
        page = pl.Look(own).commodore_html(s, 1, 5)
        ground = re.search(r'<rect [^<>]*fill="(#\w+)"', page)[1]
        assert pl.problems(pl.Slide(page, "x"), "t/x", own) == []
        assert "commodore.palette" in rules(pl.problems(pl.Slide(page.replace(f'fill="{ground}"', 'fill="#123456"', 1), "x"), "t/x", own))
        text = re.search(r'<text [^<>]*fill="(#\w+)"', page)[1]
        assert "commodore.contrast" in rules(pl.problems(pl.Slide(page.replace(f'fill="{text}"', f'fill="{ground}"'), "x"), "t/x", own))
        for bad in (1, "no", None):
            try:
                pl.Config(dict(raw, commodore=dict(raw["commodore"], check_figure_palette=bad)), RICH)
                raise AssertionError(bad)
            except pl.ConfigError as e:
                assert "check_figure_palette" in str(e), e
    case("a figure's colours are the palette's unless the project says otherwise, black where none is set; a label is at the floor as drawn",
         paint)

    def claims():
        def figured(body, line_="", **updates):
            c = json.loads(conf)
            c["claims"].update(updates)
            (root / "pitch.json").write_text(json.dumps(c), encoding="utf-8")
            fig.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 400">{body}</svg>', encoding="utf-8")
            doc.write_text(fence.replace("\nRead the guide", f"\n{line_}\n\nRead the guide", 1), encoding="utf-8")
            r = run("build", doc)
            assert r.returncode == 0 and run("memo", doc, "--replace").returncode == 0, r.stderr
            return [(r, m) for r, m in got() if r != "admiral.link"]

        def text(*rows):
            return "".join(f'<text x="9" y="{99 + 60 * n}" {ink}>{x}</text>' for n, x in enumerate(rows))
        with restored():
            for rows, body, num in ((("250", "million rows"), "| Rows |\n| --- |\n| 250 million |", None), (("250", "million rows"), "", "250"),
                                    (("250 million rows",), "It read 250 rows.", "250M"), (("250 million rows",), "It read 250 million rows.", None),
                                    (("$<tspan>4</tspan>M",), "It costs $4K.", "4M"), (("3<tspan>8</tspan>%",), "It is 38% done.", None),
                                    (("250", "million rows"), "| N | What |\n| --- | --- |\n| 250 | million rows |", None),
                                    (("Week 4", "Million-row replay"), "| When | What |\n| --- | --- |\n| Week 4 | Million-row replay |", None),
                                    (("Week 4", "Million-row replay"), "It ends in week 4.", "4M"), (("412&#160;&#160;million requests",), "", "412M"), (("412 &#160;million requests",), "", "412M"),
                                    (("12", "34"), "Then 12 and 34.", None),
                                    (("12", "34"), "Then 1234.", "34")):
                bad = [m for r, m in figured(text(*rows), body) if r == "commodore.invented-number"]
                assert bool(bad) == (num is not None) and (num is None or f" {num}" in bad[0] and "nowhere" in bad[0]), (rows, body, bad)
            pin = {"commodore_must_appear": {RICH_STEM: ["rollback in a day"]}}
            state = "Rollback in a day."
            missing = figured(f"<title>{state}</title>" + text("Gate"), state, **pin)
            assert "claims.must-appear" in rules(missing), "an alt or a title is no statement"
            assert figured(text("Rollback in a day"), state, **pin) == [] == figured(text("<tspan>Rollback</tspan> in a day"), state, **pin)
            assert rules(figured(text("The old gate is closed"), "The old gate is closed.", retired=[["old gate is closed", "it was reopened"]])) >= {"claims.retired"}
            assert figured(text("https://a.example <tspan>fetch(1)</tspan>"), "") == [], "a drawn address loads nothing"
            doc.write_text(fence.replace('"alt": "A request passes the gate"', '"alt": "A request passes 977 gates"', 1), encoding="utf-8")
            fig.write_bytes(clean)
            assert run("build", doc).returncode == 0 and "commodore.invented-number" in rules(got()), "an alt's numbers count"
    case("a figure's labels are the deck's words: each a claim and a number of its own, two in a row one sum the body states; an alt is no pin",
         claims)

    def plan():
        folder, md = plan_copy(work, "plan")
        text = md.read_text(encoding="utf-8")
        a, b = text.index("```deck\n") + len("```deck\n"), text.rindex("```")
        slides = json.loads(text[a:b])
        (folder / PLAN_STEM).mkdir(exist_ok=True)

        def says(*rows, body=text):
            (folder / PLAN_STEM / "f.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 400">'
                                                      + "".join(f'<text x="9" y="99" {ink}>{x}</text>' for x in rows) + "</svg>", encoding="utf-8")
            slides[-1]["visual"] = {"kind": "figure", "src": f"{PLAN_STEM}/f.svg", "alt": "The plan"}
            return [m for _, m in pl.plan_carried(body, md.name, slides, ["commodore"], md=md)]
        clear = says("all done")
        for rows, held in ((("tagging ends 9 April",), "9 April"), (("tagging ends <tspan>9</tspan> April",), "9 April"), (("&lt;due 9 April>",), "9 April"),
                           (("$140", "a week"), "$140"), (("<title>x</title>9 April",), "9 April"),
                           (("$14<tspan><title>x</title>0</tspan>",), "$140")):
            new = [m for m in says(*rows) if m not in clear]
            assert len(new) == 1 and held in new[0] and "does not state" in new[0], (rows, new)
        assert says("round 9", "April") == clear, "two labels are two"
        assert says("Gate<title>due 9 April</title><desc>$140</desc>") == clear, "a title in a label is not drawn"
        whole = text.replace("## The plan", "We raised $250 million.\n\n## The plan", 1)
        assert says("$250", "million", body=whole) == clear
        (folder / PLAN_STEM / "f.svg").write_text("<svg", encoding="utf-8")
        slides[-1]["visual"]["alt"] = "Due 9 April"
        assert any("9 April" in m for m in (m for _, m in pl.plan_carried(text, md.name, slides, ["commodore"], md=md)) if m not in clear), "an alt's date is held"
    case("plan.carried reads a figure's labels: no date or sum the body lacks, and none is an anchor", plan)

    def nine():
        deck = root / f"{RICH_STEM}-commodore-deck" / "project" / "slides"
        slides = json.loads(pl.deck_fences(fence, com)[0][1])
        kinds = [s["visual"]["kind"] for s in slides if "visual" in s]
        assert set(kinds) == set(pl.VISUAL_KINDS) and len(pl.VISUAL_KINDS) == 9, kinds
        before = {p.name: p.read_bytes() for p in (RICH / deck.relative_to(root)).glob("*.html")}
        with restored():
            r = run("build", doc)
            run("memo", doc, "--replace")
            assert r.returncode == 0 and before == {p.name: p.read_bytes() for p in deck.glob("*.html")}, r.stderr
            assert got() == [], got()
            fig.write_text(clean.decode().replace(">Gate<", ">Door<"), encoding="utf-8")
            assert "deck.generator-drift" in rules(got()), "the file moved on"
            fig.write_text(clean.decode().replace(">Gate<", ">The&#13;Gate<").replace("M0,0 L", "M0,0&#13;&#10;L"), encoding="utf-8")
            assert run("build", doc).returncode == 0 == run("memo", doc, "--replace").returncode and got() == [], "a carriage return is no drift"
            fig.write_text(clean.decode().replace(">Gate<", ">Door<"), encoding="utf-8")
            assert run("build", doc).returncode == 0 == run("memo", doc, "--replace").returncode and got() == [] and b">Door<" in (deck / "cover.html").read_bytes()
            fig.write_bytes(clean)
            assert run("build", doc).returncode == 0 == run("memo", doc, "--replace").returncode
            for name, art in (("cover.html", ">Gate<"), ("replay.html", "passed")):
                page = deck / name
                page.write_text(page.read_text(encoding="utf-8").replace(art, ">x<" if ">" in art else "x", 1), encoding="utf-8")
                assert "deck.generator-drift" in rules(got()), name
                page.write_bytes(before[name])
            # an SVG as an image, embedded or beside the slide, has no exception
            page, whole = deck / "cover.html", before["cover.html"].decode()
            size = "flex:none;width:820px;height:410px;border-radius:16px;object-fit:cover"
            for url in ("data:image/svg+xml;base64,PHN2Zy8+", src):
                page.write_text(whole.replace("<svg ", f'<img src="{url}" alt="a" style="{size}"><svg ', 1), encoding="utf-8")
                assert "commodore.image" in rules(got()) and ("deck.external" in rules(got())) == url.startswith("data:"), (url, got())
            page.write_bytes(before["cover.html"])
            # one published page holds every slide's ids
            for twin, clash in (("cover-figure", True), ("cover-f-arrow", True), ("cover-2", False)):
                doc.write_text(fence.replace('"id": "speed"', f'"id": "{twin}"', 1), encoding="utf-8")
                for old in deck.parent.parent.parent.glob("*-deck/project/slides/speed.html"):
                    old.unlink()
                r = run("build", doc)
                assert (r.returncode == 1 and "rename one of the two slides" in r.stderr) == clash, (twin, r.stderr)
    case("all nine kinds rebuild to the committed slides; an edited file or slide is drift; two slides share no id", nine)


def group_sent_bars(scratch):
    print("bars — exact body cells, source boundaries, numeric spelling, geometry and drift")
    work = scratch / "sent-bars"
    work.mkdir()
    cfg = pl.find_config(RICH)
    doc = work / "routes.md"
    pair = {"kind": "bars", "table": "Route", "metric": "Trips", "rows": [
        {"label": "North, East", "value": "12"}, {"label": "North", "value": "7"}]}

    def table(v=pair):
        return "| Route | Trips |\n| --- | --- |\n" + "".join(f"| {r['label']} | {r['value']} |\n" for r in v["rows"])

    def findings(body, v=pair):
        deck = [{"id": "routes", "headline": "North has more trips", "statements": [], "visual": v}]
        doc.write_text("# Routes\n\n" + body + "\n\n```deck\n" + json.dumps(deck) + "\n```\n", encoding="utf-8")
        return pl.evidence_problems(doc, cfg)

    def regressions():
        for a, b, x, y in (("Q3", "Q4", "4", "3"), ("Tier 1", "Tier 2", "2", "1"),
                           ("East", "North East", "6", "18"), ("North, East", "North", "12", "7"),
                           ("Payments_API", "Payments", "38", "20"), ("Payments API", "Payments", "38", "20"),
                           ("St. Louis", "Search, web", "38", "27"), ("İ", "i\u0307", "12", "7"),
                           ("IT", "HR", "38", "27"), ("A", "B", "4", "1")):
            v = dict(pair, rows=[{"label": a, "value": x}, {"label": b, "value": y}])
            for prose in (f"{a} {x}, {b} {y}.", f"1. **{a}** cut time\n   by {x}\n2. {b} by {y}",
                          f"> {a} by {x}\n> and {b} by {y}", f"{b} {y}; {a}\n{x}."):
                assert findings(prose, v), (prose, "prose alone")
                assert not findings(prose + "\n\n" + table(v), v), (a, findings(table(v), v))
                wrong = table(v).replace(f"| {a} | {x} |", f"| {a} | {y} |")
                assert findings(prose + "\n\n" + wrong, v), (a, "a label's own digit, or prose, supplied a value")
    case("bar regressions: digits, wraps, commas, underscores, nested and whole labels, case expansion: prose fails, cells pass, swaps fail", regressions)

    def sources():
        good = table()
        hidden = ["<!--\n" + good + "\n-->", "```text\n" + good + "```", "~~~\n" + good + "~~~",
                  "\n".join("> " + ln for ln in good.splitlines()), "- list\n" + "\n".join("  " + ln for ln in good.splitlines()),
                  "prose\n" + good, "<div>\n" + good + "</div>"]
        for body in hidden:
            assert findings(body), body
            assert not findings(body + "\n\n" + good), (body, findings(body + "\n\n" + good))
        for body in ("<!-- hidden -->\n" + good, "```text\nx\n```\n" + good, good + "<!-- hidden -->", "# Heading\n" + good):
            assert not findings(body), (body, findings(body))
        for duplicate in (good, good.replace("Route", "**Route**"), good.replace("Route", "`Route`").replace("Trips", "Other"),
                          *(good.replace("Route", odd) for odd in ("Route\u200b", "Ro\u00adute", "Route\u034f"))):
            got = findings(good + "\n\n" + duplicate)
            assert len(got) == 1 and "2 matching" in got[0][1] and "table lines:" in got[0][1], got
        spaced = good.replace("Route", "Team name")
        got = findings(spaced + "\n\n" + good.replace("Route", "Team\u00a0name"), dict(pair, table="Team name"))
        assert len(got) == 1 and "2 matching" in got[0][1], got
        got = findings(">" * 5000 + " deep\n\n" + good)
        assert len(got) == 1 and got[0][0] == "routes" and "nested too deep" in got[0][1], got
        rows = list(enumerate(("# Title\n\n" + good + "\n" + hidden[3]).split("\n"), 1))
        collected = []
        assert pl._blocks(rows, cfg, [], tables=collected) == pl._blocks(rows, cfg, [])
        assert len(collected) == 1 and collected[0][0] == (3, "| Route | Trips |", ["Route", "Trips"]), collected
        assert "write plain 'Route'" in findings(good.replace("Route", "**Route**"))[0][1]
    case("bar sources: page block boundaries, hidden and nested tables, rendered duplicate keys, raw lines and unchanged page HTML", sources)

    def shape_and_cells():
        for change in ({"rows": []}, {"rows": pair["rows"] * 5}, {"rows": pair["rows"][:1]},
                       {"rows": pair["rows"] * 2}, {"sort": 1}, {"highlight": "north"}, {"max": 12}, {"unit": "%"},
                       {"rows": [{"label": "North", "value": "7", "text": "12"}, pair["rows"][0]]},
                       {"rows": [{"label": "North", "value": "0"}, {"label": "South", "value": "0.000"}]}):
            assert findings(table(), dict(pair, **change)), change
        for bad in ("**North**", "North\\!", "North|East", "North<!-- note -->", "North  East", "North\u00a0East",
                    "North\tEast", "North\u200bEast", "North\u2066East", "R&amp;D", "R&#38;D", "&pound250K", "<b>North</b>",
                    "\u3164", "North\u034f", "North\ufe0f", "\u2800", "North\u2800East"):
            assert findings(table(), dict(pair, rows=[{"label": bad, "value": "12"}, pair["rows"][1]])), bad
            assert findings(table().replace("North, East", bad)), bad
        for cell in ("route", "North east", "i\u0307", "North,East", "North East"):
            assert findings(table().replace("North, East", cell)), cell
        for broken in (table().replace("Trips", "Trips | Trips"), table().replace("Trips", "Route"),
                       table().replace("Trips", "Distance (km)"), table().replace("North | 7", "North | 7 | extra"),
                       table().replace("| --- | --- |", "| --- |"), table().replace("North | 7", " | 7"),
                       table() + "| North | 7 |\n", table().replace(" |\n", "\n"), " " + table(),
                       "\n".join("    " + ln for ln in table().splitlines()),
                       table().replace("| Trips", "| **Trips**")):
            assert findings(broken), broken
        extended = "| Route | Ignored | Trips |\n| --- | --- | --- |\n| North | *anything* | 7 |\n| Extra | `x` | 0 |\n| North, East | [x](y) | 12 |"
        assert not findings(extended, dict(pair, sort=False, highlight="North")), findings(extended)
        # a row no bar shows keeps its label and shape rules, and its metric cell need be no number
        for cell in ("n/a", "\u2014", "", "1,234", "~40"):
            assert not findings(table() + f"| Total | {cell} |\n"), (cell, findings(table() + f"| Total | {cell} |\n"))
        assert "plain 'n/a'" in findings(table() + "| Total | *n/a* |\n")[0][1]
        assert not findings(table().replace(" |\n", " |  \n")), "a space after the last pipe shows to nobody"
        assert findings(table() + "| Total | n/a |\n| Total | n/a |\n"), "a label no bar shows still stands once"
        for body, said in ((table() + "| South | 3\n", "line 7: start"), (table() + "| South |\n", "line 7: every row"),
                           ("\n".join(table().splitlines()[:2]), "no data rows")):
            assert said in findings(body)[0][1], (said, findings(body))
        # no advice to write what is refused or already right
        for change in ({"table": ""}, {"rows": [{"label": "", "value": "7"}, pair["rows"][0]]},
                       {"rows": [{"label": "North", "value": "7", "text": "12"}, pair["rows"][0]]}):
            assert "write plain" not in findings(table(), dict(pair, **change))[0][1], change
        for value in ("1.2345%", "1234567890%"):
            assert "in the header" not in findings(table().replace("| 12 |", f"| {value} |"))[0][1], value
        # The rendered header is an exact string too, with no case folding or substring match.
        assert findings(table().replace("Route", "Routes")) and findings(table().replace("Route", "route"))
    case("bar shape: closed keys, 2 to 8 unique rows, exact plain headers and labels, whole rectangular table; selection ignores other cells", shape_and_cells)

    def tokens():
        for value in (12, 0, True, None, 1.2, "12K", "-1", "+1", "01", "1,000", "1e2", "1.", ".1", "1.0000",
                      "1000000000", " 12", "12 ", "1 2", "38%", "NaN", "Infinity", "1\n2", "12&#48;"):
            assert findings(table(), dict(pair, rows=[dict(pair["rows"][0], value=value), pair["rows"][1]])), value
            if isinstance(value, str) and value == value.strip():    # the page trims source-cell edges as _cells does
                assert findings(table().replace("| 12 |", f"| {value} |")), value
        for value in ("0", "0.000", "0.001", "1.200", "999999999.999"):
            v = dict(pair, rows=[dict(pair["rows"][0], value=value), pair["rows"][1]])
            assert not findings(table(v), v), (value, findings(table(v), v))
        for a, b in (("12", "12.0"), ("12K", "12"), ("12", "12K"), ("12.000", "12.00")):
            v = dict(pair, rows=[dict(pair["rows"][0], value=b), pair["rows"][1]])
            assert findings(table().replace("| 12 |", f"| {a} |"), v), (a, b)
        got = findings(table().replace("| 12 |", "| 38% |"))
        assert "write 38 and put % in the header" in got[0][1], got
        got = findings(table().replace("| 12 |", "| 7 |"))
        assert got == [("routes", "Route / Trips · North, East · line 5 shows 7, fence says 12. Correct the row or the bar and rebuild")], got
    case("bar values: exact bounded decimal strings, numeric types and magnitude suffixes refused, zero allowed, precision held, actionable lines", tokens)

    def paint():
        com = cfg.commodore_view()
        v = dict(pair, rows=[{"label": "Zero", "value": "0"}, {"label": "Tiny", "value": "0.001"},
                            {"label": "North", "value": "7"}, {"label": "East", "value": "12"}], highlight="East")
        def drawn(v=v, **kw):
            s = dict({"id": "x", "headline": "North has more trips", "statements": [], "visual": v}, **kw)
            return pl.Slide(pl.Look(com).commodore_html(s, 1, 5), "x.html")
        slide = drawn()
        assert not pl.problems(slide, "t/x", com), pl.problems(slide, "t/x", com)
        svg = next(n for n in slide.nodes if n.tag == "svg")
        assert "id" not in svg.attrs
        texts = [n.text() for n in slide.nodes if n.tag == "text"]
        assert texts == ["Trips", "East", "12", "North", "7", "Tiny", "0.001", "Zero", "0"], texts
        groups = [n for n in svg.children if isinstance(n, pl.Node) and n.tag == "g"][1:]
        widths = [float(g.children[-1].attrs["width"]) if g.children[-1].tag == "rect" else 0 for g in groups]
        assert abs(widths[1] - widths[0] * 7 / 12) <= 1 and widths[-2:] == [4, 0], widths
        assert [n.text() for n in drawn(dict(v, sort=False)).nodes if n.tag == "text"][1:3] == ["Zero", "0"]
        assert [n.text() for s in (slide, drawn(dict(v, sort=False))) for n in s.nodes if n.tag == "title"] == [
            "A ranked comparison", "A bar comparison"]
        px = com.layout["commodore"]["label_px"]
        for count in range(2, 9):               # every whole-pixel room from the least the rows need
            many = dict(pair, rows=[{"label": f"R{i}", "value": str(i + 1)} for i in range(count)])
            least = math.ceil(px * 1.5) + 2 * px * count
            for room in range(least, least + 60):
                assert pl.Look(com).draw_bars("x", many, 820, room, com.layout["paper"])[1] <= room, (count, room)
        assert pl.visual_text(pair) == ["Trips", "North, East", "12", "North", "7"]
        assert [x for c in slide.cards for x in c if x] == texts, slide.cards
        for wide, statements, width in ((False, ["One route gains most"], com.layout["commodore"]["side_w"]),
                                        (True, ["One route gains most"], com.canvas_w - 2 * com.margin)):
            art = drawn(dict(pair, wide=wide), statements=statements)
            assert next(n for n in art.nodes if n.tag == "svg").attrs["width"] == str(width)
        for colour in (com.layout["paper"], com.layout["raised"], com.layout["commodore"]["tint"]):
            # Change only the bar's last rect, including colours otherwise read as grounds.
            page = re.sub(r'(width="\d+" height="\d+" rx="6" fill=")[^"]+', lambda m: m[1] + colour, slide.html)
            assert "commodore.contrast" in rules(pl.problems(pl.Slide(page, "x.html"), "t/x", com)), colour
        for change in ({"metric": "W" * 100}, {"rows": [{"label": "W" * 50, "value": "12"}, pair["rows"][1]]}):
            try:
                drawn(dict(pair, **change))
            except SystemExit as e:
                assert "shorten" in str(e), e
            else:
                raise AssertionError(change)
    case("bar paint: visible metric and exact tokens, sorted or source order, proportional lengths within a pixel, zero and 4px floor, side/wide, contrast and fit", paint)

    def rebuilt():
        root = work / "rebuilt"
        shutil.copytree(RICH, root)
        md = root / f"{RICH_STEM}.md"
        def writes():
            return {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file() and "-deck" in str(p)}
        before = writes()
        for _ in range(2):
            assert run("build", md).returncode == 0 and writes() == before
        edit_text(md, "| Payments | 38 |", "| Payments | 37 |")
        r = run("build", md, "--deck", "all")
        assert r.returncode == 1 and "commodore.evidence" in r.stderr and writes() == before, r.stderr
        assert "commodore.evidence" in rules(pl.check_root(root, cfg))
        edit_text(md, '"label": "Payments", "value": "38"', '"label": "Payments", "value": "37"')
        assert not pl.evidence_problems(md, cfg)
        assert run("build", md, "--check").returncode == 1
        assert "deck.generator-drift" in rules(pl.check_root(root, cfg))
        assert run("build", md).returncode == 0 and run("build", md, "--check").returncode == 0
        assert run("memo", md, "--replace").returncode == 0 and not pl.check_root(root, cfg)
        page = root / f"{RICH_STEM}-commodore-deck/project/slides/teams.html"
        original = page.read_text(encoding="utf-8")
        page.write_text(original.replace(">37<", ">38<"), encoding="utf-8")
        assert "deck.generator-drift" in rules(pl.check_root(root, cfg))
        page.write_text(original, encoding="utf-8")
        text = md.read_text(encoding="utf-8")
        md.write_text(text[:text.index("```deck")], encoding="utf-8")
        own = copy_of(cfg.raw)
        own.setdefault("builder", {})["require_content_file"] = False
        assert "deck.generator-drift" in rules(pl.check_root(root, pl.Config(own, root)))
    case("bar builds: two byte-stable rebuilds, source-only refusal is atomic, both copies stale until rebuilt, edited slide and removed fence detected", rebuilt)


def group_sent_claims(scratch):
    print("sent slide claims — rich text, unseen alt/title/notes, legacy entities, split runs, long tags")
    work = scratch / "sent-claims"
    work.mkdir()
    deck_name = f"{REVIEW_STEM}-commodore-deck"

    def set_claims(root, **updates):
        conf = json.loads((root / "pitch.json").read_text(encoding="utf-8"))
        conf["claims"].update(updates)
        (root / "pitch.json").write_text(json.dumps(conf), encoding="utf-8")

    def add_body(doc, line):
        # Insert before the deck fence so document_body() keeps it while the fence stays untouched.
        text = doc.read_text(encoding="utf-8")
        doc.write_text(text.replace("```deck", f"{line}\n\n```deck", 1), encoding="utf-8")

    def slide_path(root, sid="crew"):
        return root / deck_name / "project" / "slides" / f"{sid}.html"

    def inject(root, snippet, sid="crew"):
        p = slide_path(root, sid)
        p.write_text(p.read_text(encoding="utf-8").replace("</aside>", "</aside>" + snippet, 1), encoding="utf-8")

    def inject_body(root, snippet, sid="crew"):
        p = slide_path(root, sid)
        p.write_text(p.read_text(encoding="utf-8").replace("<aside>", snippet + "\n<aside>", 1), encoding="utf-8")

    def unseen_pins():
        long_pad = "x" * 110
        cases = (
            ("short-img-alt", '<img src="https://assets.example.org/c.png" alt="Rollback in one day" '
                              'style="flex:none;width:820px;height:560px;border-radius:16px;object-fit:cover">', False),
            ("long-img-alt", f'<img src="https://assets.example.org/{long_pad}.png" alt="Rollback in one day" '
                             'style="flex:none;width:820px;height:560px;border-radius:16px;object-fit:cover">', False),
            ("svg-title", '<svg width="400" height="200" viewBox="0 0 400 200">'
                          '<title>Rollback in one day</title><text x="10" y="60">Gate</text></svg>', False),
            ("svg-desc", '<svg width="400" height="200" viewBox="0 0 400 200">'
                         '<desc>Rollback in one day</desc><text x="10" y="60">Gate</text></svg>', False),
            ("rich-note", '<svg width="400" height="200" viewBox="0 0 400 200"><text x="10" y="60">Gate</text></svg>'
                          '<script>var x = "Rollback in one day";</script>', False),
            ("svg-label", '<svg width="400" height="200" viewBox="0 0 400 200">'
                          '<text x="10" y="60">Rollback in one day</text></svg>', True),
            ("callout-text", '<div style="display:flex;flex-direction:column;background:#F6F7F9;padding:20px 32px;'
                             'border-left:12px solid #2F6FDB;width:1500px">'
                             '<p style="font-size:44px;line-height:1.25;font-weight:700;width:1424px">'
                             'Rollback in one day</p></div>', True),
        )
        for name, snippet, seen in cases:
            root, doc = review_copy(work, f"unseen-{name}")
            add_body(doc, "Rollback in one day is ready.")
            set_claims(root, commodore_must_appear={REVIEW_STEM: ["rollback in one day"]})
            inject_body(root, snippet)
            got = pl.check_root(root, pl.find_config(root))
            pins = [m for r, m in got if r == "claims.must-appear"]
            # none of these is an SVG as the builder draws one; an image and a callout are in the grammar, with no asset host set
            want = {"svg": "commodore.markup", "ric": "commodore.markup", "sho": "commodore.image",
                    "lon": "commodore.image", "cal": "deck.generator-drift"}[name[:3]]
            assert want in rules(got) and ("commodore.markup" in rules(got)) == (want == "commodore.markup"), (name, got)
            if seen:
                assert pins == [], (name, pins)
            else:
                assert pins == [f"'rollback in one day' missing from: {deck_name}"], (name, pins)
        # Mixed deck: rich slide omits its own <aside>, while a plain sibling's <aside> still keeps legacy pins.
        root, doc = review_copy(work, "unseen-mixed")
        add_body(doc, "They said so in January. Option B costs $1.2K.")
        set_claims(root, commodore_must_appear={REVIEW_STEM: ["They said so in January", "Option B costs $1.2K"]})
        inject_body(root, '<div style="display:flex;flex-direction:column;background:#F6F7F9;padding:20px 32px;'
                          'border-left:12px solid #2F6FDB;width:1500px"><p>Callout</p></div>', sid="crew")
        pins = [m for r, m in pl.check_root(root, pl.find_config(root)) if r == "claims.must-appear"]
        assert pins == [f"'They said so in January' missing from: {deck_name}"], pins
        # Alt numbers still count in commodore.invented-number (both <img alt> and <svg><title>).
        for name, snippet in (
            ("img-alt-num", '<img src="https://assets.example.org/c.png" alt="Shows 987 requests">'),
            ("svg-title-num", '<svg width="400" height="200" viewBox="0 0 400 200"><title>Shows 987 requests</title></svg>'),
        ):
            root, _ = review_copy(work, f"altnum-{name}")
            inject_body(root, snippet)
            inv = [m for r, m in pl.check_root(root, pl.find_config(root)) if r == "commodore.invented-number"]
            assert any("987" in m for m in inv), (name, inv)
        # Broken section (0 or 2 <section> elements) gives a deck.index finding and supplies no pin.
        for name, html_text in (
            ("zero-sec", "<div>Rollback in one day</div><p>opens every evening</p>\n"),
            ("two-sec", '<section id="crew"><p>One</p></section><section><p>Rollback in one day</p></section>\n'),
        ):
            root, doc = review_copy(work, f"broken-{name}")
            add_body(doc, "Rollback in one day.")
            set_claims(root, commodore_must_appear={REVIEW_STEM: ["rollback in one day"]})
            slide_path(root, "crew").write_text(html_text, encoding="utf-8")
            cfg = pl.find_config(root)
            for fn in (pl.check_claims, pl.check_root):
                got = fn(root, cfg)
                assert "deck.index" in rules(got), (name, fn.__name__, got)
                assert [m for r, m in got if r == "claims.must-appear"] == [
                    f"'rollback in one day' missing from: {deck_name}"], (name, fn.__name__, got)
            if name == "zero-sec":
                ret = [m for r, m in pl.check_claims(root, cfg) if r == "claims.retired"]
                assert any("crew.html" in m for m in ret), ret
    case("claims.must-appear: alt, SVG title/desc, rich notes and broken sections supply no pin; "
         "mixed decks keep plain slides alone and alt numbers still count", unseen_pins)

    def browser_entities():
        assert pl.decode("id=9&region=eu") == "id=9&region=eu"
        assert pl.decode("id=9&amp;region=eu") == "id=9&region=eu"
        assert pl.decode("id=9&amp;amp;region=eu") == "id=9&amp;region=eu"
        assert pl.decode("&pound250K") == "&pound250K"
        assert pl.decode("&pound;250K") == "£250K"
        assert pl.decode("&#163;250K &#xA3;250K") == "£250K £250K"
        assert pl.decode("&region;") == "&region;"
        # Retired "£250K a year" fires on raw &pound250K, terminated &pound;, decimal &#163;, hex &#xA3;
        # in both a statement and a hand-written page, and never on double-escaped &amp;pound;.
        for tag, form, should_fire in (
            ("raw-legacy", "&pound250K a year", True),
            ("named", "&pound;250K a year", True),
            ("decimal", "&#163;250K a year", True),
            ("hex", "&#xA3;250K a year", True),
            ("double", "&amp;pound;250K a year", False),
        ):
            root, doc = review_copy(work, f"ent-ret-{tag}")
            memo = root / f"{REVIEW_STEM}-memo.html"
            memo.write_text(f"<!doctype html><title>Hand</title><p>{form}</p>\n", encoding="utf-8")
            inject_body(root, f"<p>{form}</p>")
            set_claims(root, retired=[["£250K a year", "old budget"]])
            cfg = pl.find_config(root)
            ret = [m for r, m in pl.check_claims(root, cfg) if r == "claims.retired"]
            if should_fire:
                assert any(memo.name in m for m in ret) and any("crew.html" in m for m in ret), (tag, ret)
            else:
                assert ret == [], (tag, ret)
            # Positive pin "£250K a year" in body, hand-written page, and rich slide:
            add_body(doc, "Budget is £250K a year.")
            set_claims(root, retired=[], must_appear={REVIEW_STEM: ["£250K a year"]},
                       commodore_must_appear={REVIEW_STEM: ["£250K a year"]})
            inject_body(root, f'<svg width="400" height="120" viewBox="0 0 400 120"><text x="10" y="60">{form}</text></svg>')
            pins = [m for r, m in pl.check_root(root, pl.find_config(root)) if r == "claims.must-appear"]
            assert (pins == []) == should_fire, (tag, pins)
        # Literal query `id=9&region=eu`: survives in body, generated page and rich screen card;
        # raw `&region=eu` or double-escaped `&amp;amp;region=eu` fails on a rich slide, while
        # plain deck retains compatibility ambiguity; raw/escaped ampersands (`a&b` / `a&amp;b`) work too.
        root, doc = review_copy(work, "ent-query")
        add_body(doc, "Query `id=9&region=eu` and pair a&b.")
        assert run("memo", doc, "--replace").returncode == 0
        page = (root / f"{REVIEW_STEM}-memo.html").read_text(encoding="utf-8")
        assert "id=9&amp;region=eu" in page and "a&amp;b" in page, page
        set_claims(root, must_appear={REVIEW_STEM: ["id=9&region=eu", "a&b"]},
                   commodore_must_appear={REVIEW_STEM: ["id=9&region=eu", "a&b"]})
        orig_crew = slide_path(root).read_text(encoding="utf-8")
        for tag, svg_text, want_ok in (
            ("escaped", "id=9&amp;region=eu a&amp;b", True),
            ("raw-legacy", "id=9&region=eu a&amp;b", False),
            ("double-query", "id=9&amp;amp;region=eu a&amp;b", False),
            ("double-amp", "id=9&amp;region=eu a&amp;amp;b", False),
        ):
            slide_path(root).write_text(
                orig_crew.replace("<aside>", f'<svg width="400" height="120" viewBox="0 0 400 120">'
                                             f'<text x="10" y="60">{svg_text}</text></svg>\n<aside>', 1),
                encoding="utf-8")
            got = [m for r, m in pl.check_root(root, pl.find_config(root)) if r == "claims.must-appear"]
            assert (got == []) == want_ok, (tag, got)
        # Double-escaped query on page fails too.
        memo_path = root / f"{REVIEW_STEM}-memo.html"
        memo_path.write_text(page.replace("id=9&amp;region=eu", "id=9&amp;amp;region=eu"), encoding="utf-8")
        got = [m for r, m in pl.check_claims(root, pl.find_config(root)) if r == "claims.must-appear"]
        assert any(memo_path.name in m for m in got), got
        memo_path.write_text(page, encoding="utf-8")
        # Plain slide compatibility: raw id=9&region=eu still matches literal pin outside rich slides.
        slide_path(root).write_text(orig_crew.replace("<aside>", "<p>id=9&region=eu a&b</p>\n<aside>", 1),
                                    encoding="utf-8")
        assert [m for r, m in pl.check_claims(root, pl.find_config(root)) if r == "claims.must-appear"] == []
        # Retired literal query fires on body, escaped page and escaped screen card, never double escape.
        slide_path(root).write_text(
            orig_crew.replace("<aside>", '<svg width="400" height="120" viewBox="0 0 400 120">'
                                         '<text x="10" y="60">id=9&amp;region=eu</text></svg>\n<aside>', 1),
            encoding="utf-8")
        set_claims(root, retired=[["id=9&region=eu", "old endpoint"]])
        ret = [m for r, m in pl.check_claims(root, pl.find_config(root)) if r == "claims.retired"]
        assert any(doc.name in m for m in ret) and any(memo_path.name in m for m in ret) \
            and any("crew.html" in m for m in ret), ret
        slide_path(root).write_text(
            orig_crew.replace("<aside>", '<svg width="400" height="120" viewBox="0 0 400 120">'
                                         '<text x="10" y="60">id=9&amp;amp;region=eu</text></svg>\n<aside>', 1),
            encoding="utf-8")
        ret2 = [m for r, m in pl.check_claims(root, pl.find_config(root)) if r == "claims.retired"]
        assert not any("crew.html" in m for m in ret2), ret2
        # Fence-only pin still fails document check independently.
        root2, doc2 = review_copy(work, "ent-fence-only")
        edit_text(doc2, '"The Thursday crew can start"', '"The Thursday crew can start with id=9&region=eu"')
        set_claims(root2, commodore_must_appear={REVIEW_STEM: ["id=9&region=eu"]})
        inject_body(root2, '<svg width="400" height="120" viewBox="0 0 400 120">'
                           '<text x="10" y="60">id=9&amp;region=eu</text></svg>')
        got2 = [m for r, m in pl.check_claims(root2, pl.find_config(root2)) if r == "claims.must-appear"]
        assert got2 == ["'id=9&region=eu' missing from: document"], got2
    case("claims: browser and literal entity readings handle &pound250K, numeric refs, id=9&region=eu and double escapes",
         browser_entities)

    def split_claims():
        root, doc = review_copy(work, "split-claims")
        add_body(doc, "Rollback in one day when n < 50 and x > 0.5 for hello world.")
        assert run("memo", doc, "--replace").returncode == 0
        set_claims(root, must_appear={REVIEW_STEM: ["n < 50", "x > 0.5"]},
                   commodore_must_appear={REVIEW_STEM: ["rollback in one day", "hello world", "n < 50", "x > 0.5"]})
        inject_body(root,
                    '<svg width="600" height="200" viewBox="0 0 600 200">'
                    '<text x="10" y="40">Roll<tspan font-weight="700">back</tspan> in one day</text>'
                    '<text x="10" y="90">hello<tspan> world</tspan></text>'
                    '<text x="10" y="140">n &lt; 50 and x &gt; 0.5</text></svg>')
        got = pl.check_root(root, pl.find_config(root))
        assert [m for r, m in got if r == "claims.must-appear"] == [], got
        # HTML styled inline runs inside a callout preserve words too.
        add_body(doc, "Payments cut review time.")
        set_claims(root, commodore_must_appear={REVIEW_STEM: ["Payments cut review time"]})
        inject_body(root, '<div style="display:flex;flex-direction:column;background:#F6F7F9;padding:20px 32px;'
                          'border-left:12px solid #2F6FDB;width:1500px">'
                          '<p style="font-size:44px">Pay<strong>ments</strong> cut <span>review</span> time</p></div>',
                    sid="money")
        assert [m for r, m in pl.check_claims(root, pl.find_config(root)) if r == "claims.must-appear"] == []
        # Span-edge space is preserved so "helloworld" does not falsely match.
        set_claims(root, commodore_must_appear={REVIEW_STEM: ["helloworld"]})
        add_body(doc, "helloworld")
        pins = [m for r, m in pl.check_claims(root, pl.find_config(root)) if r == "claims.must-appear"]
        assert pins == [f"'helloworld' missing from: {deck_name}"], pins
        # Script text (with JS \u2014 escape), broken markup and unseen alt/title still trigger claims.retired.
        set_claims(root, retired=[["old—gate", "replaced"], ["broken tail claim", "retired"],
                                  ["hidden alt claim", "retired"]])
        inject(root, '<script>var s = "old\\u2014gate";</script>'
                     '<img src="https://assets.example.org/x.png" alt="hidden alt claim">'
                     '<p attr="unterminated>broken tail claim')
        ret = [m for r, m in pl.check_claims(root, pl.find_config(root)) if r == "claims.retired"]
        assert any("old—gate" in m and "crew.html" in m for m in ret), ret
        assert any("broken tail claim" in m and "crew.html" in m for m in ret), ret
        assert any("hidden alt claim" in m and "crew.html" in m for m in ret), ret
    case("claims: styled runs, span-edge spaces, comparison operators, script escapes and broken markup", split_claims)

    def long_tags():
        root, doc = review_copy(work, "long-tags")
        style = ('font-family="Source Sans 3, Helvetica Neue, Arial, sans-serif" font-style="normal" '
                 'font-weight="400" letter-spacing="0" dominant-baseline="middle"')
        assert len(style) > 120
        two = "".join(f'<text x="9" y="{y}" font-size="30" fill="#1F2430" {style}>{w}</text>'
                      for y, w in ((40, "The old gate is"), (90, "closed for good")))
        add_body(doc, "The old gate is closed for good.")
        set_claims(root, commodore_must_appear={REVIEW_STEM: ["old gate is closed"]},
                   retired=[["old gate is closed", "reopened"]])
        inject_body(root, f'<svg width="600" height="200" viewBox="0 0 600 200">{two}</svg>')
        got = pl.check_root(root, pl.find_config(root))
        assert [m for r, m in got if r == "claims.must-appear"] == [], got
        assert any("crew.html" in m and "old gate is closed" in m for r, m in got if r == "claims.retired"), got
        # A retired word split by a long inline span tag on a page is caught too.
        memo_path = root / f"{REVIEW_STEM}-memo.html"
        long_span = f'<span data-note="{"a" * 130}">closed</span>'
        memo_path.write_text(f"<!doctype html><title>P</title><p>The old gate is {long_span} for good</p>\n",
                             encoding="utf-8")
        ret = [m for r, m in pl.check_claims(root, pl.find_config(root)) if r == "claims.retired"]
        assert any(memo_path.name in m for m in ret), ret
    case("claims: phrases split across tags longer than 120 characters match pins and retired scans", long_tags)

    def transcript_claims():
        root, doc = review_copy(work, "transcript-claims")
        nb = pl.NBSP
        card = (
            '<svg width="820" height="220" viewBox="0 0 820 220"><title>A screen: check.txt</title>'
            '<g font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace">'
            f'<text x="36" y="70" font-size="32" fill="#FFFFFF">the{nb}old{nb}gate{nb}is</text>'
            f'<text x="36" y="120" font-size="32" fill="#FFFFFF">closed{nb}for{nb}good</text>'
            f'<text x="36" y="170" font-size="32" fill="#FFFFFF">GET{nb}/v1?id=9&amp;region=eu</text>'
            '</g></svg>'
        )
        add_body(doc, "The old gate is closed for good on /v1?id=9&region=eu.")
        set_claims(root, commodore_must_appear={REVIEW_STEM: ["old gate is closed", "id=9&region=eu"]},
                   retired=[["old gate is closed", "reopened"]])
        inject_body(root, card)
        got = pl.check_root(root, pl.find_config(root))
        assert [m for r, m in got if r == "claims.must-appear"] == [], got
        assert any("crew.html" in m and "old gate is closed" in m for r, m in got if r == "claims.retired"), got
        # A pin only in the screen card's SVG <title> is still missing.
        add_body(doc, "A screen: check.txt.")
        set_claims(root, commodore_must_appear={REVIEW_STEM: ["A screen: check.txt"]}, retired=[])
        pins = [m for r, m in pl.check_claims(root, pl.find_config(root)) if r == "claims.must-appear"]
        assert pins == [f"'A screen: check.txt' missing from: {deck_name}"], pins
    case("claims: phrases across NBSP transcript lines and escaped queries on screen cards are read whole",
         transcript_claims)

    def unclosed_tags():
        # Valid HTML may leave <td>, <p> and <li> open; the tree nests each in the one before.
        root, _ = review_copy(work, "unclosed-tags")
        (root / "notes").mkdir()
        page = root / "notes" / "export.html"
        page.write_text("<table>" + "<tr><td>x" * 1500 + "<td>The old <b>gate</b> is closed</table>", encoding="utf-8")
        for retired, hits in (([], 0), ([["old gate is closed", "reopened"]], 1)):
            set_claims(root, retired=retired)
            got = [m for r, m in pl.check_root(root, pl.find_config(root)) if r == "claims.retired"]
            assert len(got) == hits and all("export.html" in m for m in got), got
        tree = pl._Tree()
        tree.feed("<p>a<b>b</b><i>c<br>d</i></p><ul><li>e<li>f</ul>")
        tree.close()
        assert [n.tag for n in tree.root.iter()] == ["#root", "p", "b", "i", "br", "ul", "li", "li"]
        assert tree.root.text() == "abc d e f", tree.root.text()
    case("claims.retired: a page with thousands of unclosed tags is read whole, not a traceback", unclosed_tags)

    def odd_declarations():
        for raw in ("<p>one <![ foo> two</p>", "<p>one <![foo]]> two</p>", "<p>one <![1]> two</p>"):
            runs = pl._html_runs(raw)
            assert runs and "one" in runs[0] and "two" in runs[0], (raw, runs)
    case("claims.retired: `<![` before no known keyword is a comment on every Python", odd_declarations)

    def plain_slide_reading():
        # A plain sent slide keeps the one browser reading it had, the spoken deck's too.
        root, doc = review_copy(work, "plain-reading")
        add_body(doc, "Call id=9&region=eu or n < 50.")
        set_claims(root, commodore_must_appear={REVIEW_STEM: ["id=9&region=eu", "n < 50"]}, retired=[])
        inject_body(root, "<p>Call id=9&amp;region=eu or n &lt; 50.</p>")
        pins = [m for r, m in pl.check_claims(root, pl.find_config(root)) if r == "claims.must-appear"]
        assert pins == [f"'id=9&region=eu' missing from: {deck_name}"], pins
    case("claims: a plain sent slide keeps the browser reading alone", plain_slide_reading)

    def retired_html_entities():
        assert pl._retired_html_needles("id=9&region=eu costs &pound;250K") == [
            "id=9&region=eu costs &pound;250k",
            "id=9&region=eu costs £250k",
            "id=9®ion=eu costs £250k",
        ]
        assert pl._retired_html_needles(" old ") == [" old "]
        assert pl._retired_html_needles("rate<limit") == ["rate<limit"]
        assert pl._retired_html_needles("<alpha costs &pound;250K") == [
            "<alpha costs &pound;250k",
            "<alpha costs £250k",
        ]
        assert pl._retired_html_needles('use <img alt="ok"> now') == ['use <img alt="ok"> now']
        assert pl._retired_html_needles("a<b and c>d") == ["a<b and c>d"]
        assert pl._retired_html_needles("**") == []
        pad = "a" * 130
        cases = (
            ("short-img-alt", '<img src="https://assets.example.org/c.png" alt="GET /v1?id=9&region=eu">',
             "id=9&region=eu", True),
            ("short-img-mixed",
             '<img src="https://assets.example.org/c.png" alt="GET /v1?id=9&amp;region=eu costs &pound;250K">',
             "id=9&region=eu costs &pound;250K", True),
            ("short-img-mixed-double",
             '<img src="https://assets.example.org/c.png" alt="GET /v1?id=9&amp;amp;region=eu costs &pound;250K">',
             "id=9&region=eu costs &pound;250K", False),
            ("long-span-query", f'<p>GET <span data-note="{pad}">/v1?id=9&region=eu</span></p>',
             "GET /v1?id=9&region=eu", True),
            ("long-span-mixed",
             f'<p>GET /v1?id=9&amp;region=eu <span data-x="{pad}">costs &pound;250K</span></p>',
             "id=9&region=eu costs &pound;250K", True),
            ("long-span-pound-split", f'<p>&pound;250K <span data-x="{pad}">a year</span></p>',
             "&pound;250K a year", True),
            ("long-span-pound-prefix", f'<p>Budget <span data-note="{pad}">&pound;250K a year</span></p>',
             "Budget &pound;250K a year", True),
            ("long-span-double-pound", f'<p>&amp;pound;250K <span data-x="{pad}">a year</span></p>',
             "£250K a year", False),
            ("short-img-double-query", '<img src="https://assets.example.org/c.png" alt="GET /v1?id=9&amp;amp;region=eu">',
             "id=9&region=eu", False),
            ("long-span-lt-entity", f'<p>&lt;alpha <span data-x="{pad}">costs &pound;250K</span></p>',
             "<alpha costs &pound;250K", True),
            ("short-img-lt-entity",
             '<img src="https://assets.example.org/c.png" alt="&lt;alpha costs &pound;250K">',
             "<alpha costs &pound;250K", True),
            ("bare-lt-rate", "<p>The error rate dropped.</p>", "rate<limit", False),
            ("bare-lt-budget", "<p>The budget stayed flat.</p>", "budget <target", False),
            ("bare-lt-cost", "<p>The cost stayed flat.</p>", "cost<budget", False),
            ("bare-lt-xy", "<p>The x value grew.</p>", "x<y", False),
            ("bare-comment-claim", "<p>An old note.</p>", "old <!-- draft", False),
            ("html-img-claim", "<p>It looks fine.</p>", 'use <img alt="ok"> now', False),
            ("space-bound-old-clean", "<p>This is bold and holds steady.</p>", " old ", False),
            ("space-bound-old-hit", "<p>old</p>", " old ", True),
            ("space-bound-bar-clean", "<p>foobar</p>", " bar ", False),
            ("space-bound-bar-hit", "<p>foo bar baz</p>", " bar ", True),
        )
        for tag, snippet, phrase, should_fire in cases:
            root, _ = review_copy(work, f"ret-html-{tag}")
            memo_path = root / f"{REVIEW_STEM}-memo.html"
            memo_path.write_text(f"<!doctype html><title>Hand</title>{snippet}\n", encoding="utf-8")
            inject_body(root, snippet)
            set_claims(root, retired=[[phrase, "retired"]])
            ret = [m for r, m in pl.check_claims(root, pl.find_config(root)) if r == "claims.retired"]
            if should_fire:
                assert any(memo_path.name in m for m in ret) and any("crew.html" in m for m in ret), (tag, ret)
            else:
                assert ret == [], (tag, ret)
        # Unmodified review fixture (mentions Thursday): space-bounded ' day ' stays silent across every file.
        root_day, _ = review_copy(work, "ret-html-day-clean")
        set_claims(root_day, retired=[[" day ", "retired"]])
        assert [m for r, m in pl.check_claims(root_day, pl.find_config(root_day)) if r == "claims.retired"] == []
        # Inline-looking bare `<b ...>` claim never collapses to `'ad'` on HTML containing `adds`.
        root_ad, _ = review_copy(work, "ret-html-inline-lt")
        memo_ad = root_ad / f"{REVIEW_STEM}-memo.html"
        memo_ad.write_text("<!doctype html><title>Hand</title><p>It adds value.</p>\n", encoding="utf-8")
        inject_body(root_ad, "<p>It adds value.</p>")
        set_claims(root_ad, retired=[["a<b and c>d", "retired"]])
        ret_ad = [m for r, m in pl.check_claims(root_ad, pl.find_config(root_ad)) if r == "claims.retired"]
        assert not any(memo_ad.name in m or "crew.html" in m for m in ret_ad), ret_ad
        # Rendered visible runs (skip=RICH_SKIP) catch retired phrases across non-rendered SVG/HTML
        # elements while unfiltered runs still catch retired text inside those elements themselves.
        assert pl._html_runs("<p>The old gate is closed</p>") == [" the old gate is closed "]
        interrupted = (
            ("svg-title",
             '<p>The old gate is</p><svg width="400" height="120" viewBox="0 0 400 120">'
             '<title>A screen: check.txt</title><text x="10" y="60">closed for good</text></svg>'),
            ("svg-group-title",
             '<svg width="400" height="120" viewBox="0 0 400 120">'
             '<g><title>Step 1</title><text x="10" y="40">The old gate is</text></g>'
             '<g><title>Step 2</title><text x="10" y="90">closed for good</text></g></svg>'),
            ("svg-inline-title",
             '<svg width="400" height="120" viewBox="0 0 400 120">'
             '<text x="10" y="60">The old <title>tooltip</title>gate is closed</text></svg>'),
            ("svg-desc",
             '<p>The old gate is</p><svg width="400" height="120" viewBox="0 0 400 120">'
             '<desc>diagram note</desc><text x="10" y="60">closed for good</text></svg>'),
            ("callout-style",
             '<div style="border-left:12px solid #2F6FDB"><p>The old gate is</p>'
             '<style>.a{color:#111}</style><p>closed for good</p></div>'),
            ("callout-script",
             '<div style="border-left:12px solid #2F6FDB"><p>The old gate is</p>'
             '<script>var n = 1;</script><p>closed for good</p></div>'),
            ("callout-aside",
             '<div style="border-left:12px solid #2F6FDB"><p>The old gate is</p>'
             '<aside>speaker note</aside><p>closed for good</p></div>'),
        )
        for tag, snippet in interrupted:
            root_i, doc_i = review_copy(work, f"ret-skip-{tag}")
            add_body(doc_i, "The old gate is closed for good.")
            memo_i = root_i / f"{REVIEW_STEM}-memo.html"
            memo_i.write_text(memo_i.read_text(encoding="utf-8").replace("</body>", f"{snippet}\n</body>", 1),
                              encoding="utf-8")
            inject_body(root_i, snippet)
            set_claims(root_i, commodore_must_appear={REVIEW_STEM: ["old gate is closed"]},
                       retired=[["old gate is closed", "reopened"]])
            got_i = pl.check_claims(root_i, pl.find_config(root_i))
            assert [m for r, m in got_i if r == "claims.must-appear"] == [], (tag, got_i)
            ret_i = [m for r, m in got_i if r == "claims.retired"]
            assert any(memo_i.name in m for m in ret_i) and any("crew.html" in m for m in ret_i), (tag, ret_i)
        # Non-rendered elements themselves are still scanned (no visible-only filter on claims.retired).
        for tag, el in (("title", "title"), ("desc", "desc"), ("style", "style"),
                        ("script", "script"), ("aside", "aside")):
            root_h, _ = review_copy(work, f"ret-hidden-{tag}")
            snippet = f'<{el} data-x="{pad}">old gate is &pound;250K</{el}>'
            memo_h = root_h / f"{REVIEW_STEM}-memo.html"
            memo_h.write_text(f"<!doctype html><title>Hand</title>{snippet}\n", encoding="utf-8")
            inject_body(root_h, snippet)
            set_claims(root_h, retired=[["old gate is £250K", "reopened"]])
            ret_h = [m for r, m in pl.check_claims(root_h, pl.find_config(root_h)) if r == "claims.retired"]
            assert any(memo_h.name in m for m in ret_h) and any("crew.html" in m for m in ret_h), (tag, ret_h)
    case("claims.retired: HTML-parsed claim runs match mixed query/entity, bare-< and space-bounded claims without double-decoding",
         retired_html_entities)

    def positioned_tspan():
        root, doc = review_copy(work, "pos-tspan")
        pad = 'font-family="Source Sans 3, Helvetica Neue, Arial, sans-serif" font-style="normal" ' \
              'font-weight="400" letter-spacing="0" dominant-baseline="middle"'
        assert len(pad) > 120
        svg = (
            '<svg width="600" height="200" viewBox="0 0 600 200">'
            '<text x="10" y="40">12<tspan dy="36">34</tspan></text>'
            '<text x="10" y="70">67<tspan dx="36">89</tspan></text>'
            f'<text x="10" y="100" {pad}>The old gate is'
            f'<tspan dy="36" {pad}>closed for good</tspan></text>'
            '<text x="10" y="150">38<tspan font-weight="700">%</tspan> and 12<tspan dx="0">34</tspan></text>'
            '</svg>'
        )
        add_body(doc, "Counts 1234 and 6789 and 38% for The old gate is closed for good.")
        set_claims(root, commodore_must_appear={REVIEW_STEM: ["1234", "6789", "38%", "old gate is closed"]},
                   retired=[["old gate is closed", "reopened"]])
        inject_body(root, svg)
        memo_path = root / f"{REVIEW_STEM}-memo.html"
        memo_path.write_text(memo_path.read_text(encoding="utf-8").replace("</body>", f"{svg}\n</body>", 1),
                             encoding="utf-8")
        got = pl.check_root(root, pl.find_config(root))
        pins = [m for r, m in got if r == "claims.must-appear"]
        assert pins == [f"'1234' missing from: {deck_name}", f"'6789' missing from: {deck_name}"], pins
        inv = [m for r, m in got if r == "commodore.invented-number"]
        for num in ("12", "34", "67", "89"):
            assert any(f"crew.html: {num} " in m for m in inv), (num, inv)
        ret = [m for r, m in got if r == "claims.retired"]
        assert any("crew.html" in m for m in ret) and any(memo_path.name in m for m in ret), ret
    case("claims and numbers: SVG <tspan> with dx or dy separates runs while unpositioned <tspan> stays joined",
         positioned_tspan)

    def ordinary_fixtures():
        for folder in (PASSING, REVIEW, *PLAN_ROOTS):
            assert pl.check_root(folder, pl.find_config(folder)) == [], folder.name
        assert pl.check_root(REVIEW, pl.find_config(REVIEW), only=REVIEW_STEM) == []
    case("claims: ordinary fixtures retain main's clean verdicts", ordinary_fixtures)


def group_publish(scratch):
    # Policy and publish-count readers must see only this suite's fixture home and registry.
    fixture_home, config = scratch / "publisher-login", scratch / "publisher-config"
    fixture_home.mkdir()
    config.mkdir()
    with contextlib.ExitStack() as stack:
        stack.enter_context(mock.patch.dict(os.environ, {
            "HOME": str(fixture_home), "SHEEP_POLICY_HOME": str(fixture_home), "REGATTA_CONFIG": str(config),
            "CLAUDE_REPOS_JSON": str(scratch / "publisher-repos.json"),
            "REGATTA_SHEEP_DIR": str(scratch / "publisher-counts")}))
        # An earlier group imported the core, which bound CONFIG from the caller's environment then: point it here
        # too, so no publish case reads (or writes) the caller's config dir (the fix round of private-scope-sheep).
        if "common" in sys.modules:
            stack.enter_context(mock.patch.object(sys.modules["common"], "CONFIG", config))
        publish_cases(scratch)


def publish_cases(scratch):
    print("spacesheep — standalone pages, stable spaces, legacy records, dry runs and failed deploys")
    work = scratch / "publish"
    work.mkdir()
    run("--help")                       # load the same CLI used by every other group

    def fixture(name, source=PASSING):
        repo = work / name
        root = repo / "docs"
        # New files, not copy2's old dates: macOS's nightly sweep (03:35) unlinks a file in the user's temp dir born and
        # last read over 3 days ago, and a copy dated as a runner's days-old checkout went from under a case (2026-12-26).
        shutil.copytree(source, root, copy_function=shutil.copyfile)
        (root / "pitch.json").write_text(json.dumps(pl.find_config(source).raw), encoding="utf-8")
        subprocess.run(["git", "init", "-q", str(repo)], check=True, capture_output=True)
        registry.write_text(json.dumps({"repos": {str(repo.resolve()): {}}, "scopes": {}}), encoding="utf-8")
        stem = {REVIEW: REVIEW_STEM, RICH: RICH_STEM}.get(source, STEM)
        return repo, root / f"{stem}.md", root / f"{stem}.pitch.json"

    registry = scratch / "publisher-repos.json"

    def shape():
        new = {"published": {k: {"provider": "spacesheep", "space": f"space-{k}",
                                 "url": f"https://example.com/pages/{k}", "first_published": "2026-03-02"}
                             for k in pl.SIDECAR_RENDERS}}
        assert pl.sidecar_problems(new, "doc.md") == []
        for value in (None, "", "https://example.com/space", "has space", 42):
            bad = copy_of(new)
            bad["published"]["memo"]["space"] = value
            assert any("space" in m for m in pl.sidecar_problems(bad, "doc.md")), value
        bad = copy_of(new)
        del bad["published"]["memo"]["space"]
        assert pl.sidecar_problems(bad, "doc.md") == ["published.memo lacks space"]
        bad = copy_of(new)
        bad["published"]["memo"]["space"] = bad["published"]["admiral_deck"]["space"]
        assert any("a space per render" in m for m in pl.sidecar_problems(bad, "doc.md"))
        for value in (None, "", "latest", "abcd", 42, "x" * 64):
            bad = copy_of(new)
            bad["published"]["memo"]["base_sha"] = value
            assert any("base_sha" in m for m in pl.sidecar_problems(bad, "doc.md")), value
        new["published"]["memo"]["base_sha"] = "a" * 64
        assert pl.sidecar_problems(new, "doc.md") == []
    case("spacesheep sidecars: all renders need a valid separate space, no type_url", shape)

    def legacy():
        _, doc, side = fixture("legacy")
        before = side.read_bytes()
        r = pitch("check", doc, "--json")
        assert r.returncode == 0 and json.loads(r.stdout) == [], (r.stdout, r.stderr)
        assert r.stderr.count("legacy Artifact URL kept; republish") == 2, r.stderr
        assert side.read_bytes() == before
    case("legacy check: republish notes on stderr, clean JSON, no rewrite", legacy)

    real_run = subprocess.run

    @contextlib.contextmanager
    def deploys(doc, answer=None, env_check=None):
        calls, books = [], []

        def fake(cmd, **kw):
            if cmd[0] != "spacesheep":
                return real_run(cmd, **kw)
            stage = Path(cmd[2])
            assert kw["cwd"].resolve() == doc.parent.parent.resolve() and kw["stdin"] == subprocess.DEVNULL, kw
            assert sorted(p.name for p in stage.iterdir()) == ["index.html"]
            assert "--no-manifest" in cmd and "--title" in cmd and "--json" in cmd
            if env_check:
                env_check(kw["env"])
            calls.append((list(cmd), (stage / "index.html").read_text(encoding="utf-8")))
            space = cmd[cmd.index("--space") + 1] if "--space" in cmd else "new-" + stage.name
            res = {"uuid": space, "url": f"https://example.com/pages/{stage.name}", "sha": "a" * 64}
            return answer(cmd, res) if answer else subprocess.CompletedProcess(cmd, 0, json.dumps(res), "")

        with mock.patch.object(_CLI.subprocess, "run", side_effect=fake), \
                mock.patch.object(_CLI, "publish_book", side_effect=lambda *a, **kw: books.append(kw)):
            yield calls, books
        assert all(not Path(cmd[2]).exists() for cmd, _ in calls), "temporary stages leaked"

    def dry():
        repo, doc, side = fixture("dry")
        before = side.read_bytes()
        with deploys(doc) as (calls, books):
            r = run("publish", doc, "--dry-run")
        assert r.returncode == 0 and not calls and not books, (r.stdout, r.stderr)
        lines = [s for s in r.stdout.splitlines() if "spacesheep deploy" in s]
        assert len(lines) == 2 and all(shlex.split(s)[:5] == ["cd", str(repo.resolve()), "&&", "spacesheep", "deploy"] for s in lines), lines
        assert all("--new --visibility private" in s for s in lines)
        assert side.read_bytes() == before
        assert not side.with_name(side.name + ".lock").exists(), "a dry run creates no sidecar lock"
        assert not (repo / ".git" / "pitch-locks").exists(), "a dry run creates no sidecar lock"
    case("dry run: real fixture, doc checkout cwd, deploy lines, no CLI or sidecar write", dry)

    def sent_visuals():
        _, doc, side = fixture("visuals", REVIEW)
        data = json.loads(side.read_text(encoding="utf-8"))
        data["published"]["memo"].update(provider="spacesheep", space="space-memo", base_sha="b" * 64)
        side.write_text(json.dumps(data), encoding="utf-8")
        sent_visual_edits(doc.parent, crew={"key": "Thursdays start with 5 fixers"}, money={"visual": SHOT})
        slides = doc.with_name(f"{REVIEW_STEM}-commodore-deck") / "project" / "slides"
        before = side.read_bytes()

        def held(why):
            with deploys(doc) as (calls, _):
                r = run("publish", doc)
            assert r.returncode == 1 and not calls and why in r.stdout + r.stderr, (why, r.stdout, r.stderr)
            assert side.read_bytes() == before

        held("deck.generator-drift")            # the fence edited and nothing rebuilt
        assert run("build", doc).returncode == 0
        good = (slides / "money.html").read_text(encoding="utf-8")
        edit_text(slides / "money.html", ASSET, "https://media.example.org/")
        held("commodore.image")
        (slides / "money.html").write_text(good, encoding="utf-8")

        def answer(cmd, res):
            if Path(cmd[2]).name == "memo":     # its URL is the one the closing slide names
                res["url"] = data["published"]["memo"]["url"]
            return subprocess.CompletedProcess(cmd, 0, json.dumps(res), "")
        with deploys(doc, answer) as (calls, _):
            r = run("publish", doc)
        assert r.returncode == 0 and len(calls) == 3, (r.stdout, r.stderr)
        pages = {Path(cmd[2]).name: page for cmd, page in calls}
        sent, spoken = pages["commodore_deck"], pages["admiral_deck"]
        assert sent.count("<img") == 1 and ASSET + "benches.png?w=2&amp;h=1" in sent and "border-left:12px" in sent
        assert "<img" not in spoken and "Thursdays start with" not in spoken
    case("publish: a hosted image and a key go out in the sent deck alone; a stale deck or a foreign image holds every render",
         sent_visuals)

    def sent_tiles():
        _, doc, side = fixture("tiles", REVIEW)
        sent_visual_edits(doc.parent, crew={"visual": {"kind": "stats", "arrow": True, "tiles": [
            {"value": 31, "label": "turned away"}, {"value": "5", "label": "fixers", "key": True}]}})
        assert run("build", doc).returncode == 0
        slide = doc.with_name(f"{REVIEW_STEM}-commodore-deck") / "project" / "slides" / "crew.html"
        good, before = slide.read_text(encoding="utf-8"), side.read_bytes()
        for old, new, why in (('fill="#1F2430"', "", "commodore.markup"), ('fill="#1F2430"', 'fill="#000000"', "commodore.palette"),
                              (">31<", ">31M<", "deck.generator-drift")):
            slide.write_text(good.replace(old, new, 1), encoding="utf-8")
            # each publish loads the core anew: one alteration asks for every render, the others for all at once
            for render in ("all", "captain", "commodore", "admiral") if "palette" in why else ("all",):
                with deploys(doc) as (calls, _):
                    r = run("publish", doc, "--render", render)
                assert r.returncode == 1 and not calls and why in r.stdout + r.stderr, (render, why, r.stdout, r.stderr)
                assert side.read_bytes() == before, (render, why)
        slide.write_text(good, encoding="utf-8")
        data = json.loads(before)
        data["published"]["memo"].update(provider="spacesheep", space="space-memo", base_sha="b" * 64)
        side.write_text(json.dumps(data), encoding="utf-8")
        with deploys(doc) as (calls, _):
            r = run("publish", doc, "--render", "commodore")
        assert r.returncode == 0 and len(calls) == 1 and good in calls[0][1] and calls[0][1].count("<svg") == 1, (r.stdout, r.stderr)
    case("publish: a sent deck's tiles go out as built; one altered tile holds every render and the sidecar", sent_tiles)

    def sent_drawings():
        _, doc, side = fixture("drawings", REVIEW)
        at = dict(zip(("queue", "crew", "money", "options"), DRAWINGS.values()))
        sent_visual_edits(doc.parent, **{sid: {"visual": v} for sid, v in at.items()})
        edit_text(doc, "```deck", "The crew works in May, June and week 12.\n\n```deck")
        r = run("build", doc)
        assert r.returncode == 0 and run("memo", doc).returncode == 0, r.stderr
        data, slides = json.loads(side.read_text(encoding="utf-8")), doc.with_name(f"{REVIEW_STEM}-commodore-deck") / "project" / "slides"
        data["published"]["memo"].update(provider="spacesheep", space="space-memo", base_sha="b" * 64)
        side.write_text(json.dumps(data), encoding="utf-8")
        before, good = side.read_bytes(), {sid: (slides / f"{sid}.html").read_text(encoding="utf-8") for sid in at}
        for sid, page in good.items():          # all four altered at once: each is named, and none goes out
            (slides / f"{sid}.html").write_text(re.sub(r' font-weight="\d+"', "", page, count=1), encoding="utf-8")
        with deploys(doc) as (calls, _):
            r = run("publish", doc, "--render", "all")
        said = r.stdout + r.stderr
        assert r.returncode == 1 and not calls and side.read_bytes() == before, said
        assert all(f"{sid}.html: <text>" in said for sid in at) and "commodore.markup" in said, said
        for sid, page in good.items():
            (slides / f"{sid}.html").write_text(page, encoding="utf-8")
        with deploys(doc) as (calls, _):
            r = run("publish", doc, "--render", "commodore")
        assert r.returncode == 0 and len(calls) == 1 and all(page in calls[0][1] for page in good.values()), (r.stdout, r.stderr)
    case("publish: a table, a timeline, options and a flow go out as built; altered, they hold every render", sent_drawings)

    def first_and_update():
        _, doc, side = fixture("first")
        old = json.loads(side.read_text(encoding="utf-8"))["published"]["memo"]
        with deploys(doc) as (calls, books):
            r = run("publish", doc, "--render", "captain")
        assert r.returncode == 0 and len(calls) == len(books) == 1, (r.stdout, r.stderr)
        data = json.loads(side.read_text(encoding="utf-8"))
        entry = data["published"]["memo"]
        assert entry["space"] == "new-memo" and entry["previous_artifact"] == old and entry["base_sha"] == "a" * 64, entry
        assert pl.sidecar_problems(data, doc.name) == []
        # Move the complete document and its sidecar to another checkout: the id, not the path, wins.
        _, moved, moved_side = fixture("moved")
        moved_side.write_text(json.dumps(data), encoding="utf-8")
        with deploys(moved) as (calls, books):
            r = run("publish", moved, "--render", "captain")
        assert r.returncode == 0 and "--space" in calls[0][0] and "new-memo" in calls[0][0], (r.stdout, r.stderr)
        assert calls[0][0][calls[0][0].index("--base") + 1] == entry["base_sha"]
        again = json.loads(moved_side.read_text(encoding="utf-8"))["published"]["memo"]
        assert again["first_published"] == entry["first_published"] and again["previous_artifact"] == old
    case("publish: first space archives the Artifact; another checkout updates the same id and date", first_and_update)

    def decks():
        _, doc, side = fixture("decks", REVIEW)
        data = json.loads(side.read_text(encoding="utf-8"))
        data["published"]["memo"].update(provider="spacesheep", space="space-memo", base_sha="b" * 64)
        side.write_text(json.dumps(data), encoding="utf-8")

        def answer(cmd, res):
            # The memo update keeps its URL so both checked decks still name it.
            if Path(cmd[2]).name == "memo":
                res["url"] = data["published"]["memo"]["url"]
            return subprocess.CompletedProcess(cmd, 0, json.dumps(res), "")

        with deploys(doc, answer) as (calls, books):
            r = run("publish", doc)
        assert r.returncode == 0 and len(books) == 3, (r.stdout, r.stderr)
        assert [Path(cmd[2]).name for cmd, _ in calls] == ["memo", "commodore_deck", "admiral_deck"]
        saved = json.loads(side.read_text(encoding="utf-8"))
        assert pl.sidecar_problems(saved, doc.name) == []
        for cmd, page in calls[1:]:
            kind = Path(cmd[2]).name.replace("_deck", "")
            project = doc.with_name(doc.stem + f"-{kind}-deck") / "project"
            order = json.loads((project / "deck.json").read_text(encoding="utf-8"))["order"]
            assert re.findall(r'<section id="([^"]+)"', page) == order
            assert all((project / "slides" / f"{sid}.html").read_text(encoding="utf-8") in page for sid in order)
            assert "Speaker notes" in page and "@media print" in page and "ArrowRight" in page
            assert "aspect-ratio:1920/1080" in page and 'id="print"' in page
            assert "<script src=" not in page and ".pptx" not in page
    case("all renders: page first, separate deck spaces, exact slides/order, browser controls and notes", decks)

    def all_text():
        # a pitch.json written for the send gate that was withdrawn still loads, and changes nothing
        sent = []
        for i, share in enumerate((None, 0.5, 1, "half")):
            _, doc, side = fixture(f"alltext-{i}", REVIEW)
            data = json.loads(side.read_text(encoding="utf-8"))
            data["published"]["memo"].update(provider="spacesheep", space="space-memo", base_sha="b" * 64)
            side.write_text(json.dumps(data), encoding="utf-8")
            if share is not None:
                conf = doc.parent / "pitch.json"
                raw = json.loads(conf.read_text(encoding="utf-8"))
                assert "min_visual_share" not in raw.get("commodore", {})
                raw.setdefault("commodore", {})["min_visual_share"] = share
                conf.write_text(json.dumps(raw), encoding="utf-8")
            with deploys(doc) as (calls, books):
                r = run("publish", doc, "--render", "commodore")
            assert r.returncode == 0 and len(calls) == len(books) == 1, (share, r.stdout, r.stderr)
            sent.append(calls[0][1])
        assert len(set(sent)) == 1 and "<svg" not in sent[0]
    case("publish: a sent deck of text alone goes out, a min_visual_share left in pitch.json or not", all_text)

    def charts_unsent():
        for i, absent in enumerate((False, True)):
            _, doc, side = fixture(f"charts-{i}", REVIEW)
            if absent:
                for kind in ("admiral", "commodore"):
                    shutil.rmtree(doc.with_name(f"{REVIEW_STEM}-{kind}-deck"))
            edit_text(doc, '{"id": "crew",', '{"id": "crew", "visual": {"kind": "bars"},')
            before = side.read_bytes()
            for render in ("all", "captain", "commodore", "admiral"):
                with deploys(doc) as (calls, books):
                    r = run("publish", doc, "--render", render)
                assert r.returncode == 1 and "commodore.evidence" in r.stderr and "plain, nonempty headers" in r.stderr, (render, r.stderr)
                assert not calls and not books and side.read_bytes() == before, render
    case("publish: a fence holding bars sends no render, with an older deck on disk or none", charts_unsent)

    def bars_checked():
        _, doc, side = fixture("bars-checked", RICH)
        guide = "https://example.org/acme-gate/guide"
        side.write_text(json.dumps({"published": {"memo": {"provider": "spacesheep", "space": "space-memo",
                        "url": guide, "base_sha": "b" * 64, "first_published": "2026-12-29"}}}), encoding="utf-8")
        original = doc.read_text(encoding="utf-8")
        before = side.read_bytes()
        mutations = (lambda s: s.replace('"label": "Payments", "value": "38"', '"label": "Payments", "value": "27"'),
                     lambda s: s.replace("| Payments | 38 |", "| Payments | 27 |"),
                     lambda s: s.replace("| Team |", "| Other |"),
                     lambda s: s.replace("| Team | Review time saved (%) |", "| Team | Review time saved (%) |\n| --- | --- |\n| X | 1 |\n\n| Team | Review time saved (%) |"))
        for change in mutations:
            doc.write_text(change(original), encoding="utf-8")
            for render in ("all", "captain", "admiral", "commodore"):
                for flags in ((), ("--dry-run",)):
                    with deploys(doc) as (calls, books):
                        r = run("publish", doc, "--render", render, *flags)
                    assert r.returncode == 1 and "commodore.evidence" in r.stderr, (render, flags, r.stderr)
                    assert not calls and not books and side.read_bytes() == before
        doc.write_text(original, encoding="utf-8")
        with deploys(doc) as (calls, books):
            r = run("publish", doc, "--render", "all", "--dry-run")
        assert r.returncode == 0 and not calls and not books and side.read_bytes() == before, r.stderr
        def answer(cmd, res):
            if Path(cmd[2]).name == "memo":
                res["url"] = guide
            return subprocess.CompletedProcess(cmd, 0, json.dumps(res), "")
        with deploys(doc, answer) as (calls, books):
            r = run("publish", doc, "--render", "all")
        assert r.returncode == 0 and len(calls) == len(books) == 3, r.stderr
        sent = next(page for cmd, page in calls if Path(cmd[2]).name == "commodore_deck")
        assert "Review time saved (%)" in sent and ">Payments</text>" in sent and ">38</text>" in sent
    case("publish bars: swaps, wrong and ambiguous sources stop all renders and dry runs without sidecar writes; correction sends three checked pages", bars_checked)

    def failures():
        _, doc, side = fixture("failed")
        before = side.read_bytes()
        for code, body in ((3, '{"error":"refused"}'), (0, "not JSON"), (0, "[]")):
            with deploys(doc, lambda cmd, res: subprocess.CompletedProcess(cmd, code, body, "")) as (calls, _):
                r = run("publish", doc, "--render", "captain")
            assert r.returncode == 2 and len(calls) == 1 and side.read_bytes() == before, (r.stdout, r.stderr)
        data = json.loads(before)
        data["published"]["memo"].update(provider="spacesheep", space="pinned-memo", base_sha="b" * 64)
        side.write_text(json.dumps(data), encoding="utf-8")
        before = side.read_bytes()
        with deploys(doc, lambda cmd, res: subprocess.CompletedProcess(cmd, 0, json.dumps(dict(res, uuid="wrong")), "")):
            r = run("publish", doc, "--render", "captain")
        assert r.returncode == 2 and "another space id" in r.stderr and side.read_bytes() == before
    case("failed CLI, malformed answers and mismatched ids keep the sidecar; no automatic new space", failures)

    def partial():
        _, doc, side = fixture("partial")
        before = json.loads(side.read_text(encoding="utf-8"))

        def answer(cmd, res):
            return subprocess.CompletedProcess(cmd, 0 if Path(cmd[2]).name == "memo" else 3, json.dumps(res), "")

        with deploys(doc, answer) as (calls, _):
            r = run("publish", doc)
        data = json.loads(side.read_text(encoding="utf-8"))
        assert r.returncode == 2 and len(calls) == 2
        assert data["published"]["memo"]["space"] == "new-memo"
        assert data["published"]["admiral_deck"] == before["published"]["admiral_deck"]
    case("a later deck failure preserves the page's recorded success and the old deck", partial)

    def versioned_updates():
        _, doc, side = fixture("versions")
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": "session-first"}), deploys(doc) as (first, _):
            r = run("publish", doc, "--render", "captain")
        assert r.returncode == 0 and "--base" not in first[0][0], (r.stdout, r.stderr)
        page = doc.with_name(doc.stem + "-memo.html")
        page.write_text(page.read_text(encoding="utf-8").replace("</body>", "<p>Later session.</p></body>"), encoding="utf-8")

        def answer(expected, sha, merged=None):
            def reply(cmd, res):
                assert "--space" in cmd and cmd[cmd.index("--base") + 1] == expected, cmd
                res["sha"] = sha
                if merged is not None:
                    res["merged"] = merged
                return subprocess.CompletedProcess(cmd, 0, json.dumps(res), "")
            return reply

        with mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": "session-later"}), \
                deploys(doc, answer("a" * 64, "b" * 64)) as (later, _):
            r = run("publish", doc, "--render", "captain")
        assert r.returncode == 0 and later[0][1] != first[0][1], (r.stdout, r.stderr)
        assert later[0][0][2] != first[0][0][2], "a fresh stage must use the sidecar base"
        assert json.loads(side.read_text(encoding="utf-8"))["published"]["memo"]["base_sha"] == "b" * 64

        _, moved, moved_side = fixture("versions-moved")
        moved_side.write_bytes(side.read_bytes())
        moved_page = moved.with_name(moved.stem + "-memo.html")
        moved_page.write_text(page.read_text(encoding="utf-8").replace("Later session.", "Another checkout."), encoding="utf-8")
        # The server can merge against a different source base: preserve its reported base,
        # never the merged result's SHA, because the local page lacks the server's additions.
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": "session-moved"}), \
                deploys(moved, answer("b" * 64, "d" * 64, {"base_sha": "c" * 64})) as (merged, _):
            r = run("publish", moved, "--render", "captain")
        assert r.returncode == 0 and merged[0][1] != later[0][1], (r.stdout, r.stderr)
        assert json.loads(moved_side.read_text(encoding="utf-8"))["published"]["memo"]["base_sha"] == "c" * 64
        # Older merge responses omit base_sha; the explicitly supplied source base still holds.
        for merge in (True, {}):
            with deploys(moved, answer("c" * 64, "e" * 64, merge)):
                r = run("publish", moved, "--render", "captain")
            assert r.returncode == 0, (r.stdout, r.stderr)
            assert json.loads(moved_side.read_text(encoding="utf-8"))["published"]["memo"]["base_sha"] == "c" * 64
        with deploys(moved) as (calls, _):
            r = run("publish", moved, "--render", "captain", "--dry-run")
        assert r.returncode == 0 and not calls and "--base " + "c" * 64 in r.stdout, (r.stdout, r.stderr)
    case("changed pages in later sessions and checkouts use saved source versions, preserving merge bases", versioned_updates)

    def missing_versions():
        _, doc, side = fixture("missing-versions")
        data = json.loads(side.read_text(encoding="utf-8"))
        data["published"]["memo"].update(provider="spacesheep", space="space-memo")
        side.write_text(json.dumps(data), encoding="utf-8")
        before = side.read_bytes()
        with deploys(doc) as (calls, _):
            r = run("publish", doc, "--render", "captain")
        assert r.returncode == 2 and "no saved source version" in r.stderr and not calls and side.read_bytes() == before
        for i, extra in enumerate(({}, {"merged": True}, {"merged": {"base_sha": "latest"}})):
            _, doc, side = fixture(f"response-no-version-{i}")

            def no_version(cmd, res):
                res.pop("sha")
                res.update(extra)
                return subprocess.CompletedProcess(cmd, 0, json.dumps(res), "")

            with deploys(doc, no_version) as (calls, _):
                r = run("publish", doc, "--render", "captain")
            assert r.returncode == 2 and "no source version" in r.stderr and len(calls) == 1, (r.stdout, r.stderr)
            entry = json.loads(side.read_text(encoding="utf-8"))["published"]["memo"]
            assert entry["space"] == "new-memo" and "base_sha" not in entry
            with deploys(doc) as (calls, _):
                r = run("publish", doc, "--render", "captain")
            assert r.returncode == 2 and not calls, "an uncertain version must never cause a duplicate first publication"
    case("missing source versions refuse updates; successful links survive incomplete version responses", missing_versions)

    def preflight():
        _, doc, side = fixture("preflight", REVIEW)
        with deploys(doc) as (calls, _):
            r = run("publish", doc)
        assert r.returncode == 2 and "--render captain first" in r.stderr and not calls, (r.stdout, r.stderr)
        data = json.loads(side.read_text(encoding="utf-8"))
        data["published"]["memo"]["previous_url"] = data["published"]["memo"]["url"]
        data["published"]["memo"].update(provider="spacesheep", space="space-memo", url="https://example.com/new-page")
        side.write_text(json.dumps(data), encoding="utf-8")
        with deploys(doc) as (calls, _):
            r = run("publish", doc)
        assert r.returncode == 2 and "last slide must link" in r.stderr and not calls, (r.stdout, r.stderr)
        _, doc, _ = fixture("local-load")
        page = doc.with_name(doc.stem + "-memo.html")
        page.write_text(page.read_text(encoding="utf-8").replace("</body>", "<img src='local.png'></body>"), encoding="utf-8")
        with deploys(doc) as (calls, _):
            r = run("publish", doc, "--render", "captain")
        assert r.returncode == 2 and "local file" in r.stderr and not calls, (r.stdout, r.stderr)
    case("preflight: migrate/link the page first; local resources refuse before any deployment", preflight)

    def policy_refusals():
        repo, doc, side = fixture("scope-policy")
        before = side.read_bytes()
        common = _CLI.publish_core()
        # Register a fixture key beneath its own projects root. An absolute key under a session
        # worktree folder folds to the enclosing checkout, not this nested repository.
        cases = [
            ("{", "registry does not read"),
            ('{"repos":{},"scopes":{},"guarded":"closed"}', "guarded policy does not read"),
            (json.dumps({"repos": {repo.name: {}}, "scopes": {
                "qz-closed": {"confidential": True, "repos": [repo.name]}}}), "protected"),
            (json.dumps({"repos": {repo.name: {}}, "scopes": {
                "qz-closed": {"confidential": True, "repos": [repo.name],
                              "sheep": {"publish": "pages", "team": "qz-team"}}}}), "cannot verify Team"),
            (json.dumps({"repos": {repo.name: {}}, "scopes": {}, "guarded": [repo.name]}), "protected"),
            (json.dumps({"repos": {repo.name: {}}, "scopes": {
                "qz-closed": {"confidential": True, "repos": [repo.name],
                              "sheep": {"publish": "status", "team": "qz-team"}}}}), "protected"),
        ]
        for text, why in cases:
            registry.write_text(text, encoding="utf-8")
            with mock.patch.object(common, "PROJECTS", repo.parent), deploys(doc) as (calls, books):
                r = run("publish", doc, "--render", "captain")
            assert r.returncode == 2 and why in r.stderr and not calls and not books, (why, r.stdout, r.stderr)
            assert side.read_bytes() == before
        registry.write_text(json.dumps({"repos": {}, "scopes": {}}), encoding="utf-8")
        with mock.patch.object(common, "tool", return_value=None), deploys(doc) as (calls, _):
            r = run("publish", doc, "--render", "captain")
        assert r.returncode == 2 and "privacy policy is unavailable" in r.stderr and not calls
    case("shared policy: torn, confidential, guarded, status-only and unsupported Team destinations never deploy", policy_refusals)

    def policy_listed():
        repo, doc, side = fixture("listed-policy")
        before = side.read_bytes()
        common = _CLI.publish_core()
        config = scratch / "publisher-config"
        assert Path(common.CONFIG) == config, common.CONFIG   # group_publish's scratch dir, never the caller's
        key = config / "keel" / "never-mirrored"
        key.parent.mkdir(parents=True, exist_ok=True)
        registry.write_text(json.dumps({"repos": {repo.name: {}}, "scopes": {}}), encoding="utf-8")
        try:
            # the last: a checkout nested in the projects folder, whose registry key (publish/<name>) is not
            # keel's name for it (<name>, its git dir's): the line keel fences by fences pitch too
            for projects, text, why in ((repo.parent, repo.name + "\n", "is in keel/never-mirrored"),
                                        (repo.parent, "/abs/path\n", "keel/never-mirrored does not read"),
                                        (repo.parent.parent, repo.name + "/docs/\n", "is in keel/never-mirrored")):
                key.write_text(text, encoding="utf-8")
                with mock.patch.object(common, "PROJECTS", projects), deploys(doc) as (calls, books):
                    assert common.repo_key(repo) == repo.resolve().relative_to(projects.resolve()).as_posix()
                    r = run("publish", doc, "--render", "captain")
                assert r.returncode == 2 and why in r.stderr and not calls and not books, (why, r.stdout, r.stderr)
                assert side.read_bytes() == before
        finally:
            key.unlink(missing_ok=True)
    case("shared policy: a doc keel/never-mirrored lists (by keel's repo name), or a list that does not read, never deploys",
         policy_listed)

    def policy_listed_transcript():
        # a screen card prints its recording: the list holds the file back as it holds a figure
        repo, doc, side = fixture("listed-transcript", RICH)
        url = "https://example.com/pages/memo"
        edit_text(doc, "acme-gate/guide.\n", f"acme-gate/guide and {url}.\n")
        edit_text(doc, '"url": "https://example.org/acme-gate/guide"', f'"url": "{url}"')
        side.write_text(json.dumps({"document": doc.name, "published": {"memo": {
            "provider": "spacesheep", "space": "space-memo", "url": url, "first_published": "2026-12-18",
            "base_sha": "b" * 64}}}), encoding="utf-8")
        assert run("memo", doc, "--replace").returncode == 0 and run("build", doc).returncode == 0
        common = _CLI.publish_core()
        config = scratch / "publisher-config"
        assert Path(common.CONFIG) == config, common.CONFIG
        key = config / "keel" / "never-mirrored"
        key.parent.mkdir(parents=True, exist_ok=True)
        registry.write_text(json.dumps({"repos": {repo.name: {}}, "scopes": {}}), encoding="utf-8")
        before = side.read_bytes()
        try:
            for name, render, sent in (("check.txt", "commodore", False), ("other.txt", "commodore", True), ("check.txt", "admiral", True),
                                       ("flow.svg", "commodore", False)):
                key.write_text(f"{repo.name}/docs/{RICH_STEM}/{name}\n", encoding="utf-8")
                with mock.patch.object(common, "PROJECTS", repo.parent), deploys(doc) as (calls, books):
                    r = run("publish", doc, "--render", render)
                if sent:
                    assert r.returncode == 0 and len(calls) == 1, (name, render, r.stdout, r.stderr)
                    assert ("replaying" in calls[0][1]) == (render == "commodore"), (name, render)
                    assert ('<svg id="cover-figure"' in calls[0][1]) == (render == "commodore"), "a figure passes the preflight"
                    side.write_bytes(before)
                else:
                    assert r.returncode == 2 and ("is made of" if name == "check.txt" else "links") + " a listed" in r.stderr, (r.stdout, r.stderr)
                    assert not calls and not books and side.read_bytes() == before
        finally:
            key.unlink(missing_ok=True)
    case("shared policy: a sent deck that shows a listed transcript or figure never deploys; the spoken deck does",
         policy_listed_transcript)

    def policy_listed_figure():
        repo, doc, side = fixture("listed-figure")
        figs = doc.with_suffix("")
        (figs / "in" / "deep").mkdir(parents=True)
        svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 9 9"><text>%s</text></svg>'
        (figs / "free.svg").write_text(svg % "openword", encoding="utf-8")
        (figs / "in" / "listed.svg").write_text(svg % "sealedword", encoding="utf-8")
        for name in ("it's.svg", "fig[1].svg", "a|b`c.svg"):   # characters keel's image line takes in a path
            (figs / "in" / name).write_text(svg % "sealedword", encoding="utf-8")
        (figs / "x").symlink_to("in/deep")      # `x/..` is in/, never the figure folder
        common = _CLI.publish_core()
        config = scratch / "publisher-config"
        assert Path(common.CONFIG) == config, common.CONFIG
        key = config / "keel" / "never-mirrored"
        key.parent.mkdir(parents=True, exist_ok=True)
        registry.write_text(json.dumps({"repos": {repo.name: {}}, "scopes": {}}), encoding="utf-8")
        source, before = doc.read_text(encoding="utf-8"), side.read_bytes()
        # only a figure the captain page would inline counts: a fenced line and a commented one show nothing
        shown = "\n\n![one](%s/free.svg)\n\n```text\n![two](%s/in/listed.svg)\n```\n\n<!--\n![three](%s/in/listed.svg)\n-->\n"
        try:
            key.write_text(f"{repo.name}/docs/{doc.stem}/in/\n", encoding="utf-8")
            with mock.patch.object(common, "PROJECTS", repo.parent):
                for link, listed in ((None, False), ("in/listed.svg", True), ("x/../listed.svg", True), ("x/../../free.svg", False),
                                     ("in/it's.svg", True), ("in/fig[1].svg", True), ("in/a|b`c.svg", True)):
                    line = f"\n> ![four]({doc.stem}/{link})\n" if link else ""
                    doc.write_text(source.replace("\n\n", shown.replace("%s", doc.stem) + line + "\n", 1), encoding="utf-8")
                    r = run("memo", doc, "--replace")
                    assert r.returncode == 0, (link, r.stdout, r.stderr)
                    with deploys(doc) as (calls, books):
                        r = run("publish", doc, "--render", "captain")
                    if listed:
                        assert r.returncode == 2 and "links a listed figure" in r.stderr, (link, r.stdout, r.stderr)
                        name = "in/listed.svg" if link.startswith("x/") else link
                        assert f"{name} is in keel/never-mirrored" in r.stderr and not calls and not books, r.stderr
                        assert side.read_bytes() == before
                    else:
                        assert r.returncode == 0 and len(calls) == 1, (link, r.stdout, r.stderr)
                        side.write_bytes(before)
                # a hand-written captain page may show what the generator does not place, and a link says so
                page = doc.with_name(doc.stem + "-memo.html")
                handmade = page.read_text(encoding="utf-8").replace(pl.MEMO_MARK, "") if page.exists() else ""
                for shape in ("A caption\n![four](%s)", "| a | b |\n| --- | --- |\n| x | ![four](%s) |", "See ![four](%s) here.",
                              "![four][f]\n\n[f]: %s", '<img src="%s">', "<img src=%s>", "<!-- note --> ![four](%s)",
                              "![a [b] c](%s)", "![four](<%s>)", "![four](%s?a.svg)"):
                    doc.write_text(source + "\n\n" + shape % f"{doc.stem}/in/listed.svg" + "\n", encoding="utf-8")
                    page.write_text(handmade, encoding="utf-8")
                    assert f"{doc.stem}/in/listed.svg" in pl.figure_links(doc, pl.find_config(doc.parent)), shape
                    r = run("publish", doc, "--render", "captain", "--dry-run")
                    assert r.returncode == 2 and "links a listed figure" in r.stderr, (shape, r.stdout, r.stderr)
                assert {"in/my fig.svg", "in/a(b).svg", "in/c d.svg"} <= (
                    pl.svg_names("![x](<in/my fig.svg>)") | pl.svg_names("![x](in/a(b).svg)") | pl.svg_names("![x](in/c%20d.svg)"))
                for line, path in (("![x](d/in/it's.svg)", "d/in/it's.svg"), ("![x](bob's-plan/in/l.svg)", "bob's-plan/in/l.svg"),
                                   ("![x](a/in[1]/l.svg)", "a/in[1]/l.svg"), ("![x](d/in/l%2Esvg)", "d/in/l.svg"),
                                   ("![x](d/in/l&#46;svg)", "d/in/l.svg"), ("![x](d/in/my fig.svg)", "d/in/my fig.svg"),
                                   *((f % "d/in/l.svg", "d/in/l.svg") for f in ("**%s**", "*%s*", "_%s_", "~~%s~~", "“%s”", "‘%s’", "{%s}", "a;%s")), ('<img src="d/it\'s in/l.svg">', "d/it's in/l.svg")):
                    assert path in pl.svg_names(line), (line, pl.svg_names(line))
                # one unspaced line naming many figures: each is found, by a scan that grows with the line, not its square
                many = [f"d/in/f{i}.svg" for i in range(200)]
                for line in (json.dumps([{"src": x, "n": [1, 2]} for x in many], separators=(",", ":")),
                             "".join(f"![x]({x})" for x in many), "".join(f"<img/src='{x}'>" for x in many),
                             json.dumps([{"src": x + "?v=1"} for x in many], separators=(",", ":")),
                             json.dumps(json.dumps([{"src": x} for x in many], separators=(",", ":"))),
                             "".join(f"<img/src=&quot;{x}&quot;>" for x in many)):
                    names = pl.svg_names(line)
                    assert set(many) <= names and sum(map(len, names)) < 40 * len(line), (line[:60], len(names))
                # with no entry listed no figure is asked of, so none is looked for
                doc.write_text(source, encoding="utf-8")
                assert run("memo", doc, "--replace").returncode == 0
                key.unlink()
                with deploys(doc) as (calls, books), mock.patch.object(pl, "figure_links", side_effect=AssertionError("scanned")):
                    r = run("publish", doc, "--render", "captain")
                assert r.returncode == 0 and len(calls) == 1, (r.stdout, r.stderr)
                side.write_bytes(before)
                key.write_text(f"{repo.name}/docs/{doc.stem}/in/\n", encoding="utf-8")
                # a page `pitch memo` wrote shows only what it placed: an example in a quoted or listed fence is text
                for shape in ("> ```text\n> ![four](%s)\n> ```", "- one\n  - two\n\n    ```text\n    ![four](%s)\n    ```"):
                    doc.write_text(source + "\n\n" + shape % f"{doc.stem}/in/listed.svg" + "\n", encoding="utf-8")
                    r = run("memo", doc, "--replace")
                    assert r.returncode == 0 and "sealedword" not in page.read_text(encoding="utf-8"), (shape, r.stderr)
                    with deploys(doc) as (calls, books):
                        r = run("publish", doc, "--render", "captain")
                    assert r.returncode == 0 and len(calls) == 1, (shape, r.stdout, r.stderr)
                    side.write_bytes(before)
                # a listed link names what it leads to: the document's own folder, asked by its real path
                doc.write_text(source, encoding="utf-8")
                (repo / "alias").symlink_to("docs")
                key.write_text(f"{repo.name}/alias/\n", encoding="utf-8")
                with deploys(doc) as (calls, books):
                    r = run("publish", doc, "--render", "captain")
                assert r.returncode == 2 and "a link to it" in r.stderr and not calls and not books, (r.stdout, r.stderr)
                (repo / "alias").unlink()
                # an entry naming the built render and not its document, or the content file its deck was built from
                doc.write_text(source, encoding="utf-8")
                assert run("memo", doc, "--replace").returncode == 0
                deck = doc.with_name(doc.stem + "-admiral-deck")
                for entry, render in ((page.name, "captain"), (deck.name + "/", "admiral"),
                                      (deck.name + "/slides.json", "admiral"), ("other.html", "captain")):
                    key.write_text(f"{repo.name}/docs/{entry}\n", encoding="utf-8")
                    with deploys(doc) as (calls, books):
                        r = run("publish", doc, "--render", render)
                    if entry == "other.html":
                        assert r.returncode == 0 and len(calls) == 1, (r.stdout, r.stderr)
                    else:
                        assert r.returncode == 2 and "made of a listed file" in r.stderr and not calls, (entry, r.stdout, r.stderr)
        finally:
            key.unlink(missing_ok=True)
    case("shared policy: a doc whose captain page would inline a listed figure never deploys, a fenced or free one does; nor a listed render",
         policy_listed_figure)

    def policy_changes():
        _, doc, side = fixture("changing-policy")
        common = _CLI.publish_core()
        read = common.read_registry
        n = 0

        def changing():
            nonlocal n
            n += 1
            if n == 2:
                registry.write_text('{"repos":{},"scopes":{}}', encoding="utf-8")
            return read()

        with mock.patch.object(common, "read_registry", side_effect=changing), deploys(doc) as (calls, _):
            r = run("publish", doc, "--render", "captain")
        assert r.returncode == 2 and "registry changed" in r.stderr and not calls, (r.stdout, r.stderr)
    case("shared policy: a registry that changes between the gate and grant refuses", policy_changes)

    def fonts():
        _, doc, _ = fixture("index-fonts")
        cfg = doc.parent / "pitch.json"
        data = json.loads(cfg.read_text(encoding="utf-8"))
        original_href = data["face"]["href"]
        data["face"]["href"] = ""        # the index still declares the face used by the checked slides
        cfg.write_text(json.dumps(data), encoding="utf-8")
        with deploys(doc) as (calls, _):
            r = run("publish", doc, "--render", "admiral")
        assert r.returncode == 0 and len(calls) == 1, (r.stdout, r.stderr)
        tree = pl._Tree()
        tree.feed(calls[0][1])
        index = doc.with_name(doc.stem + "-admiral-deck") / "project" / "deck.json"
        declaration = json.loads(index.read_text(encoding="utf-8"))["faces"]["body"]
        assert declaration["href"] in [n.attrs.get("href") for n in tree.root.iter() if n.tag == "link"]
        data["face"]["href"] = original_href
        cfg.write_text(json.dumps(data), encoding="utf-8")
        data = json.loads(index.read_text(encoding="utf-8"))
        for faces in ({"body": {"family": "Arial", "href": None}}, {}):     # no link, as `pitch check` reads it
            data["faces"] = faces
            index.write_text(json.dumps(data), encoding="utf-8")
            with deploys(doc) as (calls, _):
                r = run("publish", doc, "--render", "admiral")
            assert r.returncode == 0 and len(calls) == 1, (faces, r.stdout, r.stderr)
        tree = pl._Tree()
        tree.feed(calls[0][1])
        assert original_href in [n.attrs.get("href") for n in tree.root.iter() if n.tag == "link"]
        for src in ("/_blob/font-001", "project/ds/font.woff2"):
            data = json.loads(index.read_text(encoding="utf-8"))
            data["faces"]["body"] = {"family": declaration["family"], "src": src}
            index.write_text(json.dumps(data), encoding="utf-8")
            with deploys(doc) as (calls, _):
                r = run("publish", doc, "--render", "admiral")
            assert r.returncode == 2 and "unsupported font resource" in r.stderr and not calls, (r.stdout, r.stderr)
    case("font resources: the index supplies the CSS when config has none; Slides-only font sources refuse", fonts)

    def srcsets():
        _, doc, _ = fixture("srcset")
        page = doc.with_name(doc.stem + "-memo.html")
        original = page.read_text(encoding="utf-8")
        for element in ('<img srcset="cover.webp 1x, cover-2.webp 2x">',
                        '<picture><source srcset="cover.webp"><img alt="cover"></picture>',
                        '<img srcset="https://example.com/remote.webp 1x, local.webp 2x">',
                        '<source srcset="data:image/svg+xml,%3Csvg%2F%3E 1x, local.webp 2x">'):
            page.write_text(original.replace("</body>", element + "</body>"), encoding="utf-8")
            with deploys(doc) as (calls, _):
                r = run("publish", doc, "--render", "captain", "--dry-run")
            assert r.returncode == 2 and "local file" in r.stderr and not calls, (element, r.stdout, r.stderr)
        for element in ('<img srcset="https://example.com/a,b.webp 1x, https://example.com/b.webp 2x">', '<img srcset><source srcset="">'):
            page.write_text(original.replace("</body>", element + "</body>"), encoding="utf-8")
            with deploys(doc) as (calls, _):
                r = run("publish", doc, "--render", "captain", "--dry-run")
            assert r.returncode == 0 and "spacesheep deploy" in r.stdout and not calls, (r.stdout, r.stderr)
    case("single-file resources: img/source srcset rejects local candidates, keeping URL commas distinct", srcsets)

    def svg_resources():
        _, doc, side = fixture("svg-resources")
        page = doc.with_name(doc.stem + "-memo.html")
        original, before = page.read_text(encoding="utf-8"), side.read_bytes()
        for tag in ("image", "use", "feImage"):
            opening, closing = ("<filter>", "</filter>") if tag == "feImage" else ("", "")
            for attr in ("href", "xlink:href"):
                for url in ("cover.png", "icons.svg#mark", "/icons.svg#mark"):
                    element = f'<svg>{opening}<{tag} {attr}="{url}"/>{closing}</svg>'
                    page.write_text(original.replace("</body>", element + "</body>"), encoding="utf-8")
                    assert pl.check_root(doc.parent, pl.find_config(doc.parent), doc.stem) == []
                    for flags in ((), ("--dry-run",)):
                        with deploys(doc) as (calls, books):
                            r = run("publish", doc, "--render", "captain", *flags)
                        assert r.returncode == 2 and "local file" in r.stderr and not calls and not books, (element, r.stdout, r.stderr)
                        assert side.read_bytes() == before
                for url in ("#mark", "https://example.com/icons.svg#mark"):
                    element = f'<svg>{opening}<{tag} {attr}="{url}"/>{closing}</svg>'
                    page.write_text(original.replace("</body>", element + "</body>"), encoding="utf-8")
                    with deploys(doc) as (calls, _):
                        r = run("publish", doc, "--render", "captain", "--dry-run")
                    assert r.returncode == 0 and "spacesheep deploy" in r.stdout and not calls, (element, r.stdout, r.stderr)
    case("SVG image/use/feImage href and xlink:href refuse unstaged local resources, retaining fragments and HTTPS", svg_resources)

    def stderr_cap():
        _, doc, side = fixture("stderr-cap")
        common = _CLI.publish_core()
        message = "daily publish cap reached; retry in 4321s"
        assert common.sheep_cap_refusal(message), "the fixture must match the shared classifier"
        before = side.read_bytes()
        for stdout in ("", "{}"):
            with deploys(doc, lambda cmd, res: subprocess.CompletedProcess(cmd, 1, stdout, message)) as (calls, books):
                r = run("publish", doc, "--render", "captain")
            assert r.returncode == 2 and message in r.stderr and side.read_bytes() == before, (r.stdout, r.stderr)
            assert books == [{"ok": False, "err": message}], books
            with mock.patch.object(common, "sheep_record") as record:
                _CLI.publish_book(doc, **books[0])
            assert record.call_args.kwargs["err"] == message and record.call_args.kwargs["ok"] is False
    case("stderr-only cap refusals: retain the diagnostic, shared classifier and retry-hold bookkeeping", stderr_cap)

    def project_auth():
        repo, doc, side = fixture("project-auth")
        dot = repo / ".env"
        parent = dict(os.environ)

        def authenticated(env, expected):
            # A child process sees the key, without a stored login or a dotenv reader of its own.
            result = real_run([sys.executable, "-I", "-c",
                               'import os, sys; sys.exit(0 if os.environ.get("SPACESHEEP_KEY") == sys.argv[1] else 3)',
                               expected], env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=10)
            assert result.returncode == 0, "the CLI child did not receive the project key"

        with mock.patch.dict(os.environ):
            os.environ.pop("SPACESHEEP_KEY", None)
            for line in ('SPACESHEEP_KEY=qz-dot', 'export SPACESHEEP_KEY = "qz-dot" # project',
                         "SPACESHEEP_KEY='qz-dot'"):
                dot.write_text(line + "\n", encoding="utf-8")
                with deploys(doc, env_check=lambda env: authenticated(env, "qz-dot")) as (calls, _):
                    r = run("publish", doc, "--render", "captain")
                assert r.returncode == 0 and len(calls) == 1, (r.stdout, r.stderr)
                assert "SPACESHEEP_KEY" not in os.environ and "qz-dot" not in r.stdout + r.stderr
            dot.write_text("SPACESHEEP_KEY='qz-bad\n", encoding="utf-8")
            before = side.read_bytes()
            with deploys(doc) as (calls, _):
                r = run("publish", doc, "--render", "captain")
            assert r.returncode == 2 and not calls and "qz-bad" not in r.stderr and side.read_bytes() == before
            os.environ["SPACESHEEP_KEY"] = "qz-env"
            with deploys(doc, env_check=lambda env: authenticated(env, "qz-env")) as (calls, _):
                r = run("publish", doc, "--render", "captain")
            assert r.returncode == 0 and len(calls) == 1 and "qz-env" not in r.stdout + r.stderr
            os.environ.pop("SPACESHEEP_KEY")
            dot.unlink()
            assert "SPACESHEEP_KEY" not in _CLI.publish_env(repo), "stored-login fallback must remain available"
        assert dict(os.environ) == parent
    case("project authentication: dotenv-only keys reach a real child; explicit environment wins without leaking", project_auth)

    def extra_resources():
        _, doc, side = fixture("extra-resources")
        page = doc.with_name(doc.stem + "-memo.html")
        original, before = page.read_text(encoding="utf-8"), side.read_bytes()
        elements = ['<object data="chart.svg"></object>', '<embed src="chart.svg">',
                    '<video><track src="captions.vtt"></video>',
                    '<input type="image" src="button.png">',
                    '<input type="image" src="./button.png">',
                    '<input type="image" src="/button.png">']
        for function in ("image-set", "-webkit-image-set", "IMAGE-SET"):
            for value in ('"cover.png" 1x', '"https://example.com/a.png" 1x, "cover.png" 2x',
                          '"cover(2).png" 1x type("image/png")'):
                elements.append(f"<div style='background-image:{function}({value})'></div>")
        for element in elements:
            page.write_text(original.replace("</body>", element + "</body>"), encoding="utf-8")
            assert pl.check_root(doc.parent, pl.find_config(doc.parent), doc.stem) == []
            for flags in ((), ("--dry-run",)):
                with deploys(doc) as (calls, books):
                    r = run("publish", doc, "--render", "captain", *flags)
                assert r.returncode == 2 and "local file" in r.stderr and not calls and not books, (element, r.stdout, r.stderr)
                assert side.read_bytes() == before
    case("single-file preflight: object, embed, track, image inputs and CSS image-set refuse unstaged local resources", extra_resources)

    def iframe_contents():
        _, doc, side = fixture("iframe-contents")
        page = doc.with_name(doc.stem + "-memo.html")
        original, before = page.read_text(encoding="utf-8"), side.read_bytes()
        for contents in ('<img src="chart.svg">', '<svg><rect filter="url(filters.svg#blur)"/></svg>',
                         '<p>A nested page without dependencies</p>'):
            element = f'<iframe srcdoc="{html.escape(contents, quote=True)}"></iframe>'
            page.write_text(original.replace("</body>", element + "</body>"), encoding="utf-8")
            assert pl.check_root(doc.parent, pl.find_config(doc.parent), doc.stem) == []
            for flags in ((), ("--dry-run",)):
                with deploys(doc) as (calls, books):
                    r = run("publish", doc, "--render", "captain", *flags)
                assert r.returncode == 2 and "srcdoc" in r.stderr and not calls and not books, (contents, r.stdout, r.stderr)
                assert side.read_bytes() == before
        for element in ('<iframe></iframe>', '<iframe srcdoc=""></iframe>', '<iframe srcdoc=" \n "></iframe>'):
            page.write_text(original.replace("</body>", element + "</body>"), encoding="utf-8")
            with deploys(doc) as (calls, _):
                r = run("publish", doc, "--render", "captain")
            assert r.returncode == 0 and len(calls) == 1, (element, r.stdout, r.stderr)
    case("iframe srcdoc: refuse nonempty embedded pages before live or dry-run publication; empty placeholders pass", iframe_contents)

    def svg_presentation():
        _, doc, side = fixture("svg-presentation")
        page = doc.with_name(doc.stem + "-memo.html")
        original, before = page.read_text(encoding="utf-8"), side.read_bytes()
        for attr in ("filter", "clip-path", "mask", "fill", "stroke", "marker", "marker-start",
                     "marker-mid", "marker-end", "cursor", "color-profile"):
            for value in ('url(filters.svg#blur)', 'url("./filters.svg#blur")', 'url(/filters.svg#blur)'):
                element = f'<svg><rect {attr}="{html.escape(value, quote=True)}"/></svg>'
                page.write_text(original.replace("</body>", element + "</body>"), encoding="utf-8")
                assert pl.check_root(doc.parent, pl.find_config(doc.parent), doc.stem) == []
                for flags in ((), ("--dry-run",)):
                    with deploys(doc) as (calls, books):
                        r = run("publish", doc, "--render", "captain", *flags)
                    assert r.returncode == 2 and "local file" in r.stderr and not calls and not books, (attr, value, r.stdout, r.stderr)
                    assert side.read_bytes() == before
            for value in ('url(#blur)', 'url("#blur")', 'none'):
                element = f'<svg><rect {attr}="{html.escape(value, quote=True)}"/></svg>'
                page.write_text(original.replace("</body>", element + "</body>"), encoding="utf-8")
                with deploys(doc) as (calls, _):
                    r = run("publish", doc, "--render", "captain", "--dry-run")
                assert r.returncode == 0 and "spacesheep deploy" in r.stdout and not calls, (attr, value, r.stdout, r.stderr)
    case("SVG presentation attributes: refuse local filter, clipping, mask, paint, marker, cursor and profile URLs; fragments pass", svg_presentation)

    def browser_reads_first():
        _, doc, side = fixture("browser-reads-first")
        page = doc.with_name(doc.stem + "-memo.html")
        original, before = page.read_text(encoding="utf-8"), side.read_bytes()
        # A browser keeps the first duplicate attribute; a check reading the last would pass these.
        refusals = [('<iframe srcdoc="&lt;img src=chart.svg&gt;" srcdoc=""></iframe>', "duplicate attribute srcdoc"),
                    ('<svg><rect filter="url(filters.svg#blur)" filter="url(#blur)"/></svg>', "duplicate attribute filter"),
                    ('<svg><image href="chart.png" href="#mark"/></svg>', "duplicate attribute href"),
                    # u, escape 72, l is url to a browser; escaped identifiers hide the load.
                    ('<svg><rect filter="u\\72l(filters.svg#blur)"/></svg>', "CSS escape"),
                    ('<svg><rect fill="\\75rl(paint.svg#p)"/></svg>', "CSS escape"),
                    ('<div style="background:u\\72l(cover.png)"></div>', "CSS escape")]
        for element, said in refusals:
            page.write_text(original.replace("</body>", element + "</body>"), encoding="utf-8")
            for flags in ((), ("--dry-run",)):
                with deploys(doc) as (calls, books):
                    r = run("publish", doc, "--render", "captain", *flags)
                assert r.returncode == 2 and said in r.stderr and not calls and not books, (element, r.stdout, r.stderr)
                assert side.read_bytes() == before
        for element in ('<svg><rect filter="url(#blur)"/></svg>', '<div style=\'content:"\\2014"\'></div>'):
            page.write_text(original.replace("</body>", element + "</body>"), encoding="utf-8")
            with deploys(doc) as (calls, _):
                r = run("publish", doc, "--render", "captain", "--dry-run")
            assert r.returncode == 0 and "spacesheep deploy" in r.stdout and not calls, (element, r.stdout, r.stderr)
    case("browser-read values: duplicate attributes and CSS escapes outside strings refuse before publication; escapes in strings pass", browser_reads_first)

    def css_one_pass():
        _, doc, side = fixture("css-one-pass")
        page = doc.with_name(doc.stem + "-memo.html")
        original, before = page.read_text(encoding="utf-8"), side.read_bytes()
        # Each one loads its file in Chrome: a comment or a string hides nothing a browser reads.
        elements = ['<style>p::before{content:"/*"}p{background:url(b01.png)}p::after{content:"*/"}</style>',
                    '<style>a{content:"\n}p{background:url(b02.png)}c{content:"x"}</style>',
                    '<div style=\'content:"x\'></div><div style="background:url(b03.png)"></div><div style=\'content:"y\'></div>',
                    '<div style="/*"></div><div style="background:url(b04.png)"></div><div style="*/"></div>',
                    '<table background="b08.png"></table>',
                    '<link rel="preload" as="image" imagesrcset="b09.png 1x">',
                    '<div style="background:url(b14.png"></div>']
        for element in elements:
            page.write_text(original.replace("</body>", element + "</body>"), encoding="utf-8")
            for flags in ((), ("--dry-run",)):
                with deploys(doc) as (calls, books):
                    r = run("publish", doc, "--render", "captain", *flags)
                assert r.returncode == 2 and "local file" in r.stderr and not calls and not books, (element, r.stdout, r.stderr)
                assert side.read_bytes() == before
        assert _CLI.css_scan('a{content:"/*"} b{background:url("#m")} /* url(x.png) */') == (["#m"], False)
        assert _CLI.css_scan('@media (min-width: 1px) { a { background: URL(x.png) } }') == (["x.png"], False)
    case("CSS preflight: one left-to-right pass per style text; an open url( and legacy background loads refuse", css_one_pass)

    def css_comments():
        _, doc, _ = fixture("css-comments")
        page = doc.with_name(doc.stem + "-memo.html")
        original = page.read_text(encoding="utf-8")
        comment = '/* old background:\n url(cover.png); image-set("cover.png" 1x) */'
        for rendered in (original.replace("</style>", comment + "</style>", 1),
                         original.replace("</body>", f'<div style=\'{comment}\'></div></body>')):
            page.write_text(rendered, encoding="utf-8")
            assert pl.check_root(doc.parent, pl.find_config(doc.parent), doc.stem) == []
            with deploys(doc) as (calls, _):
                r = run("publish", doc, "--render", "captain")
            assert r.returncode == 0 and len(calls) == 1, (r.stdout, r.stderr)
        urls = _CLI.css_resources('background: image-set("https://example.com/a.png" 1x type("image/png"), '
                                  'url("https://example.com/b.png") 2x); content: "url(fake.png)"; ' + comment)
        assert urls == ["https://example.com/a.png", "https://example.com/b.png"], urls
    case("CSS preflight: comments and non-resource strings do not load files; image-set type() is metadata", css_comments)

    def inline_modules():
        _, doc, side = fixture("inline-modules")
        page = doc.with_name(doc.stem + "-memo.html")
        original, before = page.read_text(encoding="utf-8"), side.read_bytes()
        for script in ('import "./chart.js";', 'import chart from "../chart.js";',
                       'import {chart} from "/chart.js";', 'export {chart} from "./chart.js";',
                       'export * from "./chart.js";', 'document.title = "A self-contained module";'):
            for kind in ("module", "MODULE"):
                element = f'<script type="{kind}">{script}</script>'
                page.write_text(original.replace("</body>", element + "</body>"), encoding="utf-8")
                assert pl.check_root(doc.parent, pl.find_config(doc.parent), doc.stem) == []
                for flags in ((), ("--dry-run",)):
                    with deploys(doc) as (calls, books):
                        r = run("publish", doc, "--render", "captain", *flags)
                    assert r.returncode == 2 and "inline module" in r.stderr and not calls and not books, (script, r.stdout, r.stderr)
                    assert side.read_bytes() == before
        for element in ('<script>document.title = "A bundled chart";</script>',
                        '<script>const help = \'import "./chart.js";\';</script>',
                        '<script type="module"> \n </script>'):
            page.write_text(original.replace("</body>", element + "</body>"), encoding="utf-8")
            with deploys(doc) as (calls, _):
                r = run("publish", doc, "--render", "captain")
            assert r.returncode == 0 and len(calls) == 1, (element, r.stdout, r.stderr)
    case("single-file modules: require classic inline bundles before live or dry-run publication", inline_modules)

    def overlapping():
        (work / "overlap-root").mkdir()
        (work / "overlap-alias").symlink_to(work / "overlap-root", target_is_directory=True)
        repo, doc, side = fixture("overlap-alias/overlapping")
        assert side != side.resolve(), "the overlap case must retain its symlinked fixture path"
        old = json.loads(side.read_text(encoding="utf-8"))
        saves, nested = [], []
        replace = Path.replace

        def recording(path, destination):
            if destination.resolve() == side.resolve():
                saves.append(path)
            return replace(path, destination)

        def interleave(cmd, response):
            # Reproduce a second render starting after the first publisher loaded the sidecar.
            nested.append(run("publish", doc, "--render", "admiral"))
            return subprocess.CompletedProcess(cmd, 0, json.dumps(response), "")

        with mock.patch.object(Path, "replace", new=recording):
            with deploys(doc, interleave) as (calls, _):
                r = run("publish", doc, "--render", "captain")
            assert r.returncode == 0 and len(calls) == 1, (r.stdout, r.stderr)
            assert len(nested) == 1 and nested[0].returncode == 2 and "another publish" in nested[0].stderr
            captain = json.loads(side.read_text(encoding="utf-8"))
            assert captain["published"]["admiral_deck"] == old["published"]["admiral_deck"]
            lock = _CLI.sidecar_lock(side, repo)
            inode = lock.stat().st_ino
            assert not side.with_name(side.name + ".lock").exists(), "the lock stays out of the document's folder"
            status = real_run(["git", "-C", str(repo), "status", "--porcelain", "--untracked-files=all"],
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10).stdout
            assert ".lock" not in status, f"a hook adding every file must not see the lock: {status}"
            with deploys(doc) as (calls, _):
                r = run("publish", doc, "--render", "admiral")
            assert r.returncode == 0 and len(calls) == 1, (r.stdout, r.stderr)
        data = json.loads(side.read_text(encoding="utf-8"))
        assert data["published"]["memo"] == captain["published"]["memo"]
        assert data["published"]["admiral_deck"]["space"] == "new-admiral_deck"
        assert lock.stat().st_ino == inode, "releasing the lock must retain its inode"
        assert len(saves) == len(set(saves)) == 2, f"expected two distinct atomic saves, recorded {len(saves)}"
        assert all(not path.exists() for path in saves), "an atomic save left its temporary file behind"
        assert all(path.name != side.name + ".tmp" for path in saves)
        with _CLI.publish_lock(lock):
            contender = real_run([sys.executable, "-I", "-c",
                                  'import fcntl, sys\nwith open(sys.argv[1], "a") as lock:\n'
                                  ' try: fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)\n'
                                  ' except BlockingIOError: sys.exit(0)\n'
                                  ' sys.exit(3)\n', str(lock)],
                                 stdin=subprocess.DEVNULL, capture_output=True, timeout=10)
            assert contender.returncode == 0, "a separate process must also see the held sidecar lock"
    case("overlapping publishers: refuse while locked, then reload and preserve both IDs with unique atomic saves", overlapping)

    def aliased_checkout():
        (work / "real-root").mkdir()
        (work / "alias-root").symlink_to(work / "real-root", target_is_directory=True)
        _, doc, _ = fixture("alias-root/repo")
        with deploys(doc) as (calls, _):
            r = run("publish", doc, "--render", "captain")
        assert r.returncode == 0 and len(calls) == 1, (r.stdout, r.stderr)
    case("a symlinked temporary root compares checkout identity by resolved path (macOS temp alias)", aliased_checkout)


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: pitch_cases.py <failing-dir>")
    failing_dir = Path(sys.argv[1]).resolve()
    started = time.monotonic()
    cfg = pl.find_config(PASSING)
    with tempfile.TemporaryDirectory() as scratch:
        for group, args in ((group_renders, ()), (group_fixtures, (failing_dir,)), (group_controls, (cfg,)),
                            (group_cli, (failing_dir, Path(scratch))), (group_sidecar, (failing_dir, Path(scratch))),
                            (group_calibrate, (Path(scratch),)), (group_document, (Path(scratch),)),
                            (group_commodore, (Path(scratch),)), (group_fence_index, (Path(scratch),)),
                            (group_sent_claims, (Path(scratch),)), (group_sent_visuals, (Path(scratch),)),
                            (group_sent_tiles, (Path(scratch),)), (group_sent_drawings, (Path(scratch),)),
                            (group_sent_screens, (Path(scratch),)), (group_sent_figures, (Path(scratch),)),
                            (group_sent_bars, (Path(scratch),)),
                            (group_plan, (Path(scratch),)),
                            (group_publish, (Path(scratch),))):
            t = time.monotonic()
            group(*args)
            print(f"  ({time.monotonic() - t:.1f}s)")
    took = time.monotonic() - started
    print(f"{len(FAILED)} of {len(RAN)} failed in {took:.1f}s" if FAILED else f"all {len(RAN)} passed in {took:.1f}s")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
