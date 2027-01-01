#!/usr/bin/env python3
"""Write <out>/<rule id>/: a copy of passing/ with one mutation that breaks exactly that rule, and
an expect.json naming the rule and anything that must fire beside it; and <out>/pitch.json, the
shared config each root finds above itself (a root that changes one setting extends it). The rules
that need a captain review, a generated page or a deck fence (renders S3) mutate a copy of review/
instead, which carries its own config, into <out>/<name>/; so do the commodore's (renders S6), whose
deck the review's fence builds beside its admiral deck. The plan's rules and the captain page's
contrast (renders-plan S1) mutate a copy of plan/, a plan-first review with its own config, and so do
the decks' plan rule's (renders-plan S2). A drawing's (pitch-visuals-redo S8) mutate a copy of rich/, whose
sent deck holds every kind of visual.

    python3 -I make_failing.py <out>          # tests/pitch.sh: <out> is a temp dir, never committed

`also` is honest about side effects, never a tolerance: a slide edited by hand is also a slide its
content file no longer generates, so a slide-level mutation lists `deck.generator-drift` beside its
own rule. tests/pitch_cases.py asserts each root fires exactly {rule} plus `also`; a rule of None is a
root built to pass, a near miss that must fire nothing.
"""
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parents[2] / "bin"))      # modules/sextant/bin
import pitchlib as rf  # noqa: E402

PASSING = HERE / "passing"
REVIEW = HERE / "review"
STEM = "evening-hours-2026-01-12"
REVIEW_STEM = "thursday-evenings-2026-02-02"
PLAN = HERE / "plan"
PLAN_STEM = "tool-library-2026-03-02"
RICH = HERE / "rich"
RICH_STEM = "acme-gate-2026-12-18"
DRIFT = ["deck.generator-drift"]
CFG = rf.Config.load(HERE / rf.CONFIG_NAME)


def deck(root):
    return root / f"{STEM}-admiral-deck"


def slide_path(root, sid):
    return deck(root) / "project" / "slides" / f"{sid}.html"


def content(root):
    return json.loads((deck(root) / "slides.json").read_text(encoding="utf-8"))


def rewrite_slide(root, sid, **changes):
    """Render one slide from changed content and write the slide file only, as a hand edit would."""
    slides = content(root)
    i = next(k for k, s in enumerate(slides) if s["id"] == sid)
    slides[i] = dict(slides[i], **changes)
    slide_path(root, sid).write_text(rf.Look(CFG).slide_html(slides[i], i, len(slides)), encoding="utf-8")


def edit(path, old, new, count=1):
    text = path.read_text(encoding="utf-8")
    assert old in text, f"{old!r} not in {path}"
    path.write_text(text.replace(old, new, count), encoding="utf-8")


def config(root, data):
    (root / rf.CONFIG_NAME).write_text(json.dumps(dict({"extends": "../" + rf.CONFIG_NAME}, **data), indent=2)
                                       + "\n", encoding="utf-8")


def plain_folder_deck(root, furniture):
    """A non-admiral folder deck carrying the document's pinned phrases, with furniture(i) on slide i."""
    project = root / f"{STEM}-deck" / "project"
    (project / "slides").mkdir(parents=True)
    bodies = ["<h2>Evening hours for 12 weeks</h2><p>Open three evenings a week on $18K.</p>",
              "<h2>Members asked</h2><p>140 of 420 members asked for evenings.</p>",
              "<h2>The hire</h2><p>One coordinator at 20 hours a week.</p>"]
    ids = ["one", "two", "three"]
    for i, (sid, body) in enumerate(zip(ids, bodies)):
        (project / "slides" / f"{sid}.html").write_text(
            f'<section id="{sid}" style="background:#FFFFFF;color:#1F2430;padding:128px">{body}'
            f'{furniture(i)}<aside>n</aside></section>\n', encoding="utf-8")
    (project / "deck.json").write_text(json.dumps({"v": 4, "title": "Evening Hours", "order": ids}) + "\n",
                                       encoding="utf-8")


MONEY = "Most of it pays the coordinator"


def m_words(r):
    rewrite_slide(r, "money", statements=["$18K covers every single cost it brings",
                                          "Most of it pays our coordinator, hour by hour",
                                          "The rest covers lighting, keys, printed rotas"])


def m_statements(r):
    rewrite_slide(r, "money", statements=["$18K for the pilot", "Mostly the coordinator",
                                          "Then lighting", "Then the rota"])


def m_markup(r):
    edit(slide_path(r, "money"), "</h2>", "</h2>\n<table><tr><td>cell</td></tr></table>")


def m_note(r):
    rewrite_slide(r, "money", note="more " * 820)


def m_type(r):
    edit(slide_path(r, "money"), "font-size:68px", "font-size:48px")


def m_palette(r):
    edit(slide_path(r, "money"), "font-weight:700;letter-spacing", "color:#1A2B3C;font-weight:700;letter-spacing")


def m_contrast(r):
    edit(slide_path(r, "money"), "font-weight:700;letter-spacing", "color:#C9CED8;font-weight:700;letter-spacing")


def m_overfull(r):
    edit(slide_path(r, "money"), "</h2>", '</h2>\n<div style="width:120px;height:700px;background:#2F6FDB"></div>')


def m_lines(r):
    rewrite_slide(r, "money", statements=["$18K for the pilot",
                                          "Most of it pays our coordinator; remaining money buys lighting, "
                                          "keyholders, signage"])


def m_dangling(r):
    rewrite_slide(r, "money", statements=["$18K for the pilot", "Most of the money pays for the coordinator"])


def m_width(r):
    edit(slide_path(r, "money"), "width:1500px", "width:1700px")


def m_title(r):
    rewrite_slide(r, "money", headline="The opening hours")


def m_slide_count(r):
    slides = content(r)
    base = next(s for s in slides if s["id"] == "money")
    extra = [dict(base, id=f"more{i}") for i in range(1, 9)]
    slides = slides[:-1] + extra + slides[-1:]
    (deck(r) / "slides.json").write_text(json.dumps(slides, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    look = rf.Look(CFG)
    for i, s in enumerate(slides):
        slide_path(r, s["id"]).write_text(look.slide_html(s, i, len(slides)), encoding="utf-8")
    index_path = deck(r) / "project" / "deck.json"
    index = json.loads(index_path.read_text(encoding="utf-8"))
    index["order"] = [s["id"] for s in slides]
    index_path.write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8")


def m_number(r):
    rewrite_slide(r, "money", note="About $15K pays the coordinator.")


def m_exemption(r):
    config(r, {"admiral": {"headline_exempt": {f"{STEM}/gone": "a slide that was cut, its exemption left behind"}}})


def m_index(r):
    index_path = deck(r) / "project" / "deck.json"
    index = json.loads(index_path.read_text(encoding="utf-8"))
    index["order"].append("ghost")
    index_path.write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8")


def m_drift(r):
    edit(slide_path(r, "money"), MONEY, "Most of it pays our coordinator")


def m_page_number(r):
    plain_folder_deck(r, lambda i: f'<p style="position:absolute;font-size:24px">{i + 1} / 3</p>')


def m_caption(r):
    plain_folder_deck(r, lambda i: '<p style="font-size:24px">Evening hours · pilot</p>')


def m_deck_external(r):
    index_path = deck(r) / "project" / "deck.json"
    index = json.loads(index_path.read_text(encoding="utf-8"))
    index["faces"]["body"]["href"] = "https://example.com/face.css"
    index_path.write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8")


def memo(r):
    return r / f"{STEM}-memo.html"


def single(r):
    return r / f"{STEM}-deck.html"


def m_captain_floor(r):
    edit(memo(r), ".muted { color: var(--muted); font-size: 16px; }", ".muted { color: var(--muted); font-size: 12px; }")


def m_allowlist(r):
    edit(memo(r), "</body>", '<script src="https://example.com/a.js"></script>\n</body>')


def m_single_external(r):
    edit(single(r), 'document.getElementById("deck")', 'fetch("facts.json");\ndocument.getElementById("deck")')


def m_marker(r):
    edit(single(r), "<!-- the cover: the answer first -->", "// the cover: the answer first")


def m_must_appear(r):
    edit(memo(r), "140 of 420", "a third of the", count=-1)


def m_retired(r):
    edit(r / f"{STEM}.md", "## Where things stand", "The library opens every evening from week 1.\n\n## Where things stand")


def m_retired_empty(r):
    # an empty list fires only where the project opted in (require_retired true; false by default)
    config(r, {"claims": {"retired": [], "require_retired": True}})


def m_retired_unscanned(r):
    config(r, {"claims": {"retired_scan": ["**/*.txt"]}})


def m_table(r):
    config(r, {"claims": {"must_appear": {"ghost-2026-01-01": ["a phrase nothing carries"]}}})


def m_orphan(r):
    (r / "stray-memo.html").write_text("<!doctype html><title>Stray</title><p>No document names me.</p>\n",
                                       encoding="utf-8")


def m_vacuous(r):
    for p in sorted(r.iterdir()):
        if p.suffix != ".md":
            shutil.rmtree(p) if p.is_dir() else p.unlink()
    # Its own config: the shared one pins phrases and an exemption for renders this root no longer has.
    # It has retired no claim: by default (require_retired false) an empty list is no finding.
    (r / rf.CONFIG_NAME).write_text(json.dumps({"palette": {"allowed": ["#FFFFFF", "#1F2430"]}})
                                    + "\n", encoding="utf-8")


def m_sidecar(r):
    # A deck recorded with no type_url and a date that is no date: the next publish could not find
    # the artifact to update. One setting, as every fixture here: the sidecar's shape.
    sidecar = r / f"{STEM}.pitch.json"
    data = json.loads(sidecar.read_text(encoding="utf-8"))
    del data["published"]["admiral_deck"]["type_url"]
    data["published"]["memo"]["first_published"] = "last Tuesday"
    sidecar.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")


def m_contract_title(r):
    edit(memo(r), "<title>Evening Hours Pilot</title>", "<title></title>")


def m_contract_tokens(r):
    edit(memo(r), ":root { --ink: #1F2430;", "html { --ink: #1F2430;")


def m_contract_dark_scheme(r):
    text = memo(r).read_text(encoding="utf-8")
    start = text.index("@media (prefers-color-scheme: dark)")
    end = text.index("}\n}\n", start) + 4
    memo(r).write_text(text[:start] + text[end:], encoding="utf-8")


def m_contract_dark_theme(r):
    text = memo(r).read_text(encoding="utf-8")
    line = next(ln for ln in text.split("\n") if ln.startswith(':root[data-theme="dark"]'))
    edit(memo(r), line + "\n", "")


def m_contract_background(r):
    edit(memo(r), "body { margin: 0; background: var(--paper); ", "body { margin: 0; ")


def m_contract_script(r):
    edit(memo(r), "</body>", '<script src="https://cdnjs.cloudflare.com/ajax/libs/d3/d3.min.js"></script>\n</body>')


def m_contract_css(r):
    edit(memo(r), ".answer { font-size: 20px;", ".answer { background: url(https://example.com/paper.png); font-size: 20px;")


def m_sidecar_stale(r):
    # The sidecar still records the page's URL; the page is gone. Its single-file deck stays, so the
    # memo's pinned phrases are still compared and nothing else changes.
    memo(r).unlink()


# --- on a copy of review/: a captain review, its generated page, its deck in a fence ------------

def review_doc(r):
    return r / f"{REVIEW_STEM}.md"


def regenerate(r):
    """`pitch memo` again after the mutation, as a careful person would: what is left is the one
    thing the mutation broke, never the page's drift."""
    page, unplaced = rf.memo_page(review_doc(r), rf.Config.load(r / rf.CONFIG_NAME))
    assert not unplaced, unplaced
    (r / f"{REVIEW_STEM}-memo.html").write_text(page, encoding="utf-8")


def m_memo_drift(r):
    edit(review_doc(r), "is the cheapest way to see them", "is the simplest way to see them")


def m_unplaced(r):
    edit(review_doc(r), "## The options", "<div>a box the page cannot place</div>\n\n## The options")


def m_review_title(r):
    edit(review_doc(r), "For: the café's", "Written for the café's")
    regenerate(r)


def m_review_sections(r):
    edit(review_doc(r), "## Where things stand", "## Background")
    regenerate(r)


def m_review_options(r):
    edit(review_doc(r), "- **It needs from you:** nothing.\n", "")
    regenerate(r)


def m_review_decisions(r):
    edit(review_doc(r), "  Reversible: yes\n\n", "")
    regenerate(r)


def m_fence_stale_number(r):
    # The body corrected, the page regenerated, the deck fence forgotten: its note still says 64 %.
    # Read with the body, the fence would vouch for its own stale figure.
    edit(review_doc(r), "- About 64 %", "- About 65 %")
    regenerate(r)


# --- the commodore, on a copy of review/: its deck is built from the same fence -------------------

def commodore_deck(r):
    return r / f"{REVIEW_STEM}-commodore-deck"


def c_slide(r, sid):
    return commodore_deck(r) / "project" / "slides" / f"{sid}.html"


def review_cfg(r):
    return rf.Config.load(r / rf.CONFIG_NAME)


def rewrite_commodore(r, sid, **changes):
    """One commodore slide from changed fence content, written to its slide file only: a hand edit."""
    slides = json.loads(rf.deck_fences(review_doc(r).read_text(encoding="utf-8"), CFG)[0][1])
    i = next(k for k, s in enumerate(slides) if s["id"] == sid)
    slides[i] = dict(slides[i], **changes)
    look = rf.Look(review_cfg(r).commodore_view())
    c_slide(r, sid).write_text(look.commodore_html(slides[i], i, len(slides)), encoding="utf-8")


def fence_rebuilt(r, old, new):
    """The fence edited and the commodore built again from it, as a careful person would: what is
    left is the one thing the edit broke, never the deck's drift."""
    edit(review_doc(r), old, new)
    cfg = review_cfg(r)
    for sid, html, _ in rf.build_all(commodore_deck(r), cfg):
        c_slide(r, sid).write_text(html, encoding="utf-8")


def review_config(r, section, data):
    path = r / rf.CONFIG_NAME
    cfg = json.loads(path.read_text(encoding="utf-8"))
    cfg.setdefault(section, {}).update(data)
    path.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")


HALL = "The hall is free on Thursdays until June."


def c_words(r):
    rewrite_commodore(r, "crew", detail=[HALL, "Every fixer who signed up has run Saturday benches since last spring.",
                                         "Each of them brings their own tools and knows where the hall keeps its fuses."])


def c_statements(r):
    rewrite_commodore(r, "crew", detail=[HALL, "Lamps.", "Radios.", "Kettles.", "Bikes."])


def c_markup(r):
    edit(c_slide(r, "crew"), "</h2>", "</h2>\n<table><tr><td>cell</td></tr></table>")


def c_note(r):
    rewrite_commodore(r, "crew", note="more " * 820)


def c_type(r):
    edit(c_slide(r, "crew"), "font-size:40px", "font-size:36px")


def c_palette(r):
    edit(c_slide(r, "crew"), "font-weight:700;letter-spacing", "color:#1A2B3C;font-weight:700;letter-spacing")


def c_contrast(r):
    edit(c_slide(r, "crew"), "font-weight:700;letter-spacing", "color:#C9CED8;font-weight:700;letter-spacing")


def c_overfull(r):
    edit(c_slide(r, "crew"), "</h2>", '</h2>\n<div style="width:120px;height:700px;background:#2F6FDB"></div>')


def c_lines(r):
    rewrite_commodore(r, "close", detail=[
        "Coordinating volunteers across neighbouring benches requires considerable forethought, deliberate "
        "scheduling, dependable communication, generous encouragement, sustained organisational commitment, "
        "comprehensive record-keeping, remarkably patient explanations."])


def c_dangling(r):
    # "…the spare benches in / the building": a line ends on "in".
    rewrite_commodore(r, "crew", detail=["The hall is free on Thursdays until June, and all five fixers who signed up "
                                         "already know where to find the spare benches in the building."])


def c_width(r):
    edit(c_slide(r, "crew"), "width:1500px", "width:1700px")


def c_title(r):
    rewrite_commodore(r, "crew", headline="The Thursday crew")


def c_slide_count(r):
    review_config(r, "commodore", {"max_slides": 5})


def c_number(r):
    rewrite_commodore(r, "money", note="Option B costs $1.5K; option C costs nothing in money.")


def c_links(r):
    review_config(r, "commodore", {"link_prefixes": ["https://example.org/"]})


def c_detail_number(r):
    # A number only the fence's detail carries: the body never said the queue reopened at 15:00.
    fence_rebuilt(r, "The queue closed at 13:00 every Saturday in January.", "The queue closed at 13:00 and reopened at 15:00.")


def c_link_unnamed(r):
    # A link to a page neither the body nor the sidecar names: the sidecar records memo-0003.
    fence_rebuilt(r, "https://example.com/artifact/memo-0003", "https://example.com/artifact/memo-0004")


def c_line_at_floor(r):
    # One line on three slides at the 40 px floor: content, not a running caption (at 32 px it would be one).
    line = "Every figure here is in the review."
    fence_rebuilt(r, '"detail": ["The queue closed', f'"detail": ["{line}", "The queue closed')
    fence_rebuilt(r, f'"detail": ["{HALL}"]', f'"detail": ["{HALL}", "{line}"]')
    fence_rebuilt(r, '"note": "Option B costs $1.2K;', f'"detail": ["{line}"],\n  "note": "Option B costs $1.2K;')


def c_only_pin(r):
    # The commodore's pinned phrase gone from the body and kept in the fence's detail.
    edit(review_doc(r), "The `hall` is free on Thursdays until June.", "The `hall` is free on Thursdays until May.")
    regenerate(r)


def c_evidence(r):
    # An uncited chart is refused even when an earlier deck remains on disk.
    edit(review_doc(r), '{"id": "crew",', '{"id": "crew", "visual": {"kind": "bars"},')


def c_image(r):
    # An image built from the project's asset host, which then moved: the slide still loads from the old one.
    review_config(r, "publish", {"asset_host": "assets.example.org"})
    shot = {"kind": "image", "wide": True, "alt": "The benches in the hall", "url": "https://assets.example.org/benches.png"}
    fence_rebuilt(r, '{"id": "crew",', '{"id": "crew", "visual": ' + json.dumps(shot) + ",")
    review_config(r, "publish", {"asset_host": "media.example.org"})


def m_fence_only_pin(r):
    # The admiral's pinned phrase gone from the body and kept in the fence (and so on the slide).
    edit(review_doc(r), "run by the Thursday crew of 5 fixers", "run by a crew of 5 fixers")
    regenerate(r)


# --- on a copy of plan/: a plan-first review, its page, its admiral deck in a fence -----------------

def plan_doc(r):
    return r / f"{PLAN_STEM}.md"


def plan_rebuilt(r):
    """The page and the admiral deck written again after the mutation, as a careful person would: what
    is left is the one thing the mutation broke."""
    cfg = rf.Config.load(r / rf.CONFIG_NAME)
    page, unplaced = rf.memo_page(plan_doc(r), cfg)
    assert not unplaced, unplaced
    (r / f"{PLAN_STEM}-memo.html").write_text(page, encoding="utf-8")
    deck_dir = r / f"{PLAN_STEM}-admiral-deck"
    for sid, html, _ in rf.build_all(deck_dir, cfg):
        (deck_dir / "project" / "slides" / f"{sid}.html").write_text(html, encoding="utf-8")


def p_no_stop(r):
    text = plan_doc(r).read_text(encoding="utf-8")
    stop = text[text.index("**If it fails:**"):text.index("**Not in this plan:**")]
    edit(plan_doc(r), stop, "")
    plan_rebuilt(r)


def p_undated(r):
    # one step's date vague, the total wrong, no date to know by: three plan.dated findings
    edit(plan_doc(r), "| 28 March | $2.4K |", "| end of March | $2.4K |")
    edit(plan_doc(r), "**It costs:** $3.6K of the $9K grant", "**It costs:** $3.4K of the $9K grant")
    edit(plan_doc(r), "**We will know by 27 April:**", "**We will know:**")
    plan_rebuilt(r)


def p_backwards(r):
    # the third step done before the second: the row and the deck's steps slide both move
    edit(plan_doc(r), "25 April", "20 March", count=2)
    plan_rebuilt(r)


# A pitch's fence under a plan's body: the deck argues the options and never walks the plan. Admiral
# slides alone, so the one deck the root builds is the one that fails.
PITCH_FENCE = [
    {"id": "cover", "headline": "Replace the paper ledger",
     "statements": ["A booking page for the 140 tools members borrow most."],
     "note": "The detail is in the review and its page, handed to the board."},
    {"id": "standing", "headline": "The ledger loses tools",
     "statements": ["26 late returns in February", "14 tools unaccounted for since October"],
     "note": "The ledger says out, the shelf says nothing."},
    {"id": "page", "headline": "A booking page ends both problems",
     "statements": ["140 tools tagged and bookable", "$3.6K of the $9K grant"],
     "note": "It needs a yes and two of you at the tagging day on 14 March."},
    {"id": "software", "headline": "Lending software costs every year",
     "statements": ["$1.9K a year, for all 412 tools", "Every member must make an account"],
     "note": "It works. It needs a signature on a yearly contract."},
    {"id": "close", "headline": "The board decides by 9 March",
     "statements": ["Recommended: build the booking page"],
     "note": "Recommended: A. It ends the late returns and costs the grant once."},
]


def p_mixed(r):
    # a plan in the body, a pitch on the slides: the first step's date and the date we will know by
    # are on no slide's screen (14 March is in a note only); the deck rebuilt from its new fence
    text = plan_doc(r).read_text(encoding="utf-8")
    a, b = text.index("```deck\n") + len("```deck\n"), text.rindex("```")
    plan_doc(r).write_text(text[:a] + json.dumps(PITCH_FENCE, indent=1, ensure_ascii=False) + "\n" + text[b:],
                           encoding="utf-8")
    deck_dir = r / f"{PLAN_STEM}-admiral-deck"
    for old in (deck_dir / "project" / "slides").glob("*.html"):
        old.unlink()
    index = deck_dir / "project" / "deck.json"
    data = json.loads(index.read_text(encoding="utf-8"))
    data["order"] = [s["id"] for s in PITCH_FENCE]
    index.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    plan_rebuilt(r)


def p_stale(r):
    # the second step moved from 28 March to 4 April in the body, the fence left as it was: the root trap
    text = plan_doc(r).read_text(encoding="utf-8")
    at = text.index("```deck\n")
    assert text[:at].count("28 March") == 2 and "28 March" in text[at:]
    plan_doc(r).write_text(text[:at].replace("28 March", "4 April") + text[at:], encoding="utf-8")
    plan_rebuilt(r)


def p_contrast(r):
    # the dark theme's accent just under 4.5:1 on its paper; the deck never reads `memo.dark`
    path = r / rf.CONFIG_NAME
    cfg = json.loads(path.read_text(encoding="utf-8"))
    cfg["memo"] = {"dark": dict(rf.DEFAULTS["memo"]["dark"], accent="#4A78C8")}
    path.write_text(json.dumps(cfg, indent=1) + "\n", encoding="utf-8")
    plan_rebuilt(r)


PLAN_CASES = [
    # named as the design's S1 and S2 name them (`no-stop`, `undated`, `backwards`)
    ("no-stop", "plan.block", p_no_stop, []),
    # the total `It costs` names moves to $3.4K, which no slide shows: plan.carried's anchor
    ("undated", "plan.dated", p_undated, ["plan.carried"]),
    ("backwards", "plan.dated", p_backwards, []),
    ("captain.contrast", "captain.contrast", p_contrast, []),
    ("mixed", "plan.carried", p_mixed, []),
    # the cover and steps slides still say 28, which today's number rule reads too
    ("stale", "plan.carried", p_stale, ["admiral.invented-number"]),
]


REVIEW_CASES = [
    ("captain.generator-drift", "captain.generator-drift", m_memo_drift, []),
    ("captain.unplaced", "captain.unplaced", m_unplaced, []),
    ("review.title", "review.title", m_review_title, []),
    ("review.sections", "review.sections", m_review_sections, []),
    ("review.options", "review.options", m_review_options, []),
    ("review.decisions", "review.decisions", m_review_decisions, []),
    # The note is both decks': the commodore shows the stale figure too.
    ("fence.stale-number", "admiral.invented-number", m_fence_stale_number, ["commodore.invented-number"]),
    ("fence.only-pin", "claims.must-appear", m_fence_only_pin, []),
    ("commodore.words", "commodore.words", c_words, DRIFT),
    ("commodore.statements", "commodore.statements", c_statements, DRIFT),
    ("commodore.markup", "commodore.markup", c_markup, DRIFT),
    ("commodore.runtime-limits", "commodore.runtime-limits", c_note, DRIFT),
    ("commodore.type-floor", "commodore.type-floor", c_type, DRIFT),
    ("commodore.palette", "commodore.palette", c_palette, DRIFT),
    ("commodore.contrast", "commodore.contrast", c_contrast, DRIFT),
    ("commodore.fit.overfull", "commodore.fit.overfull", c_overfull, DRIFT),
    ("commodore.fit.lines", "commodore.fit.lines", c_lines, DRIFT),
    ("commodore.fit.dangling", "commodore.fit.dangling", c_dangling, DRIFT),
    ("commodore.fit.width", "commodore.fit.width", c_width, DRIFT),
    ("commodore.title", "commodore.title", c_title, DRIFT),
    ("commodore.slide-count", "commodore.slide-count", c_slide_count, DRIFT),
    ("commodore.invented-number", "commodore.invented-number", c_number, DRIFT),
    # deck.external reads the same prefixes: a link outside them reaches outside the deck too.
    ("commodore.links", "commodore.links", c_links, ["deck.external", *DRIFT]),
    ("commodore.detail-number", "commodore.invented-number", c_detail_number, []),
    ("commodore.link-unnamed", "commodore.links", c_link_unnamed, []),
    ("commodore.line-at-floor", None, c_line_at_floor, []),
    ("commodore.evidence", "commodore.evidence", c_evidence, DRIFT),
    # deck.external passes an image on the asset host alone; the rebuild is refused, so the deck is drift too.
    ("commodore.image", "commodore.image", c_image, ["deck.external", *DRIFT]),
    ("fence.commodore-pin", "claims.must-appear", c_only_pin, []),
]


# --- on a copy of rich/: a sent deck whose slides carry visuals ---------------------------------------

def rich_tiles(r):
    return r / f"{RICH_STEM}-commodore-deck" / "project" / "slides" / "speed.html"


def rich_rebuilt(r):
    """The page and both decks written again after a valid mutation."""
    cfg = rf.Config.load(r / rf.CONFIG_NAME)
    doc = r / f"{RICH_STEM}.md"
    page, unplaced = rf.memo_page(doc, cfg)
    assert not unplaced, unplaced
    (r / f"{RICH_STEM}-memo.html").write_text(page, encoding="utf-8")
    for kind in ("admiral", "commodore"):
        deck_dir = r / f"{RICH_STEM}-{kind}-deck"
        for sid, markup, _ in rf.build_all(deck_dir, cfg):
            (deck_dir / "project" / "slides" / f"{sid}.html").write_text(markup, encoding="utf-8")


def r_evidence(r):
    # Every number remains in the body, but two bars now name the other team's value. A rebuild must refuse it.
    rich_rebuilt(r)
    edit(r / f"{RICH_STEM}.md", '{"label": "Payments", "value": "38"}, {"label": "Search", "value": "27"}',
         '{"label": "Payments", "value": "27"}, {"label": "Search", "value": "38"}')


def r_figure(r):
    # The body no longer shows the figure the cover draws, and its page was written again without it.
    doc = r / f"{RICH_STEM}.md"
    edit(doc, f"![How a request passes the gate]({RICH_STEM}/flow.svg)\n\n", "")
    (r / f"{RICH_STEM}-memo.html").write_text(rf.memo_page(doc, rf.Config.load(r / rf.CONFIG_NAME))[0], encoding="utf-8")


def r_transcript(r):
    # The recording a screen card prints is gone: nothing can draw the card, so its slides are no rebuild's.
    (r / RICH_STEM / "check.txt").unlink()


def r_svg_palette(r):
    # A tile's fill moved off the palette by hand.
    edit(rich_tiles(r), 'fill="#0A6F66"></rect>', 'fill="#1A2B3C"></rect>')


def r_svg_floor(r):
    # A tile's label set under the label floor (28px) by hand.
    edit(rich_tiles(r), 'font-size="32"', 'font-size="20"')


def r_svg_markup(r):
    # A shape the closed SVG grammar does not take.
    edit(rich_tiles(r), "</svg>", '<path d="M0 0h9"></path></svg>')


RICH_CASES = [
    ("commodore.evidence.swapped", "commodore.evidence", r_evidence, DRIFT),
    ("commodore.figure", "commodore.figure", r_figure, DRIFT),
    ("commodore.figure.recording", "commodore.figure", r_transcript, DRIFT),
    ("commodore.svg-palette", "commodore.palette", r_svg_palette, DRIFT),
    ("commodore.svg-floor", "commodore.type-floor", r_svg_floor, DRIFT),
    ("commodore.svg-markup", "commodore.markup", r_svg_markup, DRIFT),
]


# More roots for one rule, from passing/ like CASES: (folder, rule, mutation, also).
MORE_CASES = [
    ("claims.retired.empty", "claims.retired", m_retired_empty, []),
    ("claims.retired.unscanned", "claims.retired", m_retired_unscanned, []),
]


CASES = [
    ("admiral.words", m_words, DRIFT),
    ("admiral.statements", m_statements, DRIFT),
    ("admiral.markup", m_markup, DRIFT),
    ("admiral.runtime-limits", m_note, DRIFT),
    ("admiral.type-floor", m_type, DRIFT),
    ("admiral.palette", m_palette, DRIFT),
    ("admiral.contrast", m_contrast, DRIFT),
    ("admiral.fit.overfull", m_overfull, DRIFT),
    ("admiral.fit.lines", m_lines, DRIFT),
    ("admiral.fit.dangling", m_dangling, DRIFT),
    ("admiral.fit.width", m_width, DRIFT),
    ("admiral.title", m_title, DRIFT),
    ("admiral.slide-count", m_slide_count, DRIFT),
    ("admiral.invented-number", m_number, DRIFT),
    ("admiral.exemption-stale", m_exemption, []),
    ("deck.index", m_index, []),
    ("deck.generator-drift", m_drift, []),
    ("deck.page-number", m_page_number, []),
    ("deck.running-caption", m_caption, []),
    ("deck.external", m_deck_external, []),
    ("captain.type-floor", m_captain_floor, []),
    ("captain.allowlist", m_allowlist, []),
    ("single.external", m_single_external, []),
    ("single.authoring-marker", m_marker, []),
    ("claims.must-appear", m_must_appear, []),
    ("claims.retired", m_retired, []),
    ("claims.table", m_table, []),
    ("root.orphan", m_orphan, []),
    ("root.vacuous", m_vacuous, []),
    ("sidecar.shape", m_sidecar, []),
    ("sidecar.stale", m_sidecar_stale, []),
    ("captain.contract.title", m_contract_title, []),
    ("captain.contract.tokens", m_contract_tokens, []),
    ("captain.contract.dark-scheme", m_contract_dark_scheme, []),
    ("captain.contract.dark-theme", m_contract_dark_theme, []),
    ("captain.contract.background", m_contract_background, []),
    ("captain.contract.script-version", m_contract_script, []),
    ("captain.contract.css-load", m_contract_css, []),
]


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: make_failing.py <out>   (a new or empty folder outside the repo)")
    out = Path(sys.argv[1]).resolve()
    if out.exists() and any(out.iterdir()):
        sys.exit(f"{out} is not empty")
    out.mkdir(parents=True, exist_ok=True)
    shutil.copy(HERE / rf.CONFIG_NAME, out / rf.CONFIG_NAME)
    for rule, mutate, also in CASES:
        root = out / rule
        shutil.copytree(PASSING, root)
        mutate(root)
        (root / "expect.json").write_text(json.dumps({"rule": rule, "also": also}) + "\n", encoding="utf-8")
    for name, rule, mutate, also in MORE_CASES:
        root = out / name
        shutil.copytree(PASSING, root)
        mutate(root)
        (root / "expect.json").write_text(json.dumps({"rule": rule, "also": also}) + "\n", encoding="utf-8")
    for name, rule, mutate, also in REVIEW_CASES:
        root = out / name
        shutil.copytree(REVIEW, root)
        mutate(root)
        (root / "expect.json").write_text(json.dumps({"rule": rule, "also": also}) + "\n", encoding="utf-8")
    for name, rule, mutate, also in RICH_CASES:
        root = out / name
        shutil.copytree(RICH, root)
        mutate(root)
        (root / "expect.json").write_text(json.dumps({"rule": rule, "also": also}) + "\n", encoding="utf-8")
    for name, rule, mutate, also in PLAN_CASES:
        root = out / name
        shutil.copytree(PLAN, root)
        mutate(root)
        (root / "expect.json").write_text(json.dumps({"rule": rule, "also": also}) + "\n", encoding="utf-8")
    print(f"{len(CASES) + len(MORE_CASES) + len(REVIEW_CASES) + len(RICH_CASES) + len(PLAN_CASES)} failing fixtures written under {out}")


if __name__ == "__main__":
    main()
