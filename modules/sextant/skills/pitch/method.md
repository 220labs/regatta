# Three renders of one document: the captain, the commodore and the admiral

*A method for turning one source document into renders that are held to it by checks: a dense page
that is read (the captain render), a sparse deck that is spoken over (the admiral render), and
between them a deck that is sent and read alone (the commodore render). The captain and the admiral
were built and enforced for one project's decks first, and are written up without their content; the
commodore was added when sextant took the method in (renders S6, 2026-10-28). sextant's `pitch` implements every check named below (`bin/pitch`, its library
`bin/pitchlib.py`); [config.md](config.md), beside this file, lists what a project sets in its
`pitch.json`.*

Sections: 1 why three renders · 2 the admiral render, and the commodore · 3 the captain render · 4 rules
for every folder deck · 5 the checks, by rule id · 6 traps · 7 the deck format and publishing · 8 sources · 9 not
verified.

---

## 1. Why three renders

A document to be studied and a talk to be listened to are different genres: "readers are not
listeners" (Norman). The authorities that seem to disagree are answering different questions.
Khosla, Kawasaki, Alley, Duarte and Doumont write about the spoken slide, and all of them push it
towards one message and few words. Tufte writes about the document, and his remedy for a talk is
not a better slide but a paper handout that everyone holds. Amazon's six-page memos, read in
silence at the start of a meeting, make the same move.

So the method keeps both, adds the third genre the two leave open, and holds each to its own rules:

- **The admiral render is spoken**: about twenty words a slide, three statements, large type, a
  title that states the message, the detail in speaker notes. It is for the room, and on a captain
  review it walks the plan: the answer, the steps, the cost, what we need, how we will know.
- **The captain render is read**: the full document as a page, with its tables and figures, dense
  on purpose. It is handed to everyone in the room, and it is what a reader alone gets: on a captain
  review its first screen is the answer and the plan. The admiral deck is only honest because the
  captain page exists.
- **The commodore render is sent**: the deck for a reader who asks for something short and reads it
  alone, without a speaker. About fifty words a slide, six blocks, nothing under 40 px, the
  admiral's titles, and links: its last slide links the captain page, so the detail it leaves out is
  one click away. On a captain review it is re-cut to the plan by hand, slide by slide, never a pitch
  of the options (renders-plan D2-C).

Who gets which, by occasion: a reader alone gets the captain page; a reader who asks for something
short gets the commodore deck, re-cut to the plan, with the page's link on it; a room gets the
admiral, and where the room can read first, the captain page read in silence at the start, as Amazon
does, and the admiral after it.

Each deck of a document with a plan shows the plan's four anchors on screen, the total, the first
step's date, the date to answer by and the date we will know by, and holds no whole date or money
figure the body lacks (`plan.carried`, section 5). The first reader of a sent deck in the older
template called it slideware: the deck was faithful to a template that held options and no plan.

A deck sent on its own to be read is a third genre. DocSend's figures put typical sent decks near
50 words a slide, and Doumont warns that slides do not double as a document sent by e-mail. The
method first answered it by never sending a deck, only the captain page; but a reader who asks for
the deck gets one, so the commodore holds that deck to its own rules instead. Doumont's warning is
why it links the page rather than replacing it, and why the admiral is still never sent alone.

**The one rule over both: one source text, several renders, no prose typed twice.** The document
is the truth and the renders are views of it. A correction goes into the document first, then into
every render in the same change, then the check. The commonest failure (section 6, trap 1) is a
document corrected while its render is left behind. So the document holds every render's words: the
captain page is generated from it whole (`pitch memo`), and both decks' slides sit in one
```` ```deck ```` fence at its end (`pitch build`), in the same file and the same commit as the
correction they must follow. The commodore is not a second story: it is the admiral's slides with a
detail layer (`detail`, `links`, `key`, `visual`) and the slides only it carries (`"admiral": false`).

### Formats accumulate

The renders grow by readers, never by replacement (the owner, 2026-11-19, renders-plan D3):

- A format is built once a real reader finds it useful, not because a probe or a model reader prefers it.
- What one format teaches is carried into the others: the plan the commodore's first reader missed
  went into the template, the page and both decks at once.
- None is retired because a newer one exists. A project with several readers may need each; which
  works for which is learnt one reader at a time. The one page that holds only the plan
  (renders-plan S4) waits on the shelf until a reader asks for something shorter than the re-cut deck.

## 2. The admiral render: rules, numbers, sources; and the commodore

**On a captain review the admiral walks the plan**, about seven slides, each with a role: the answer
(what we build, by when, for how much), the working steps (two or three slides at most; the board's own
decision is a step's note), the cost, what we need from the captain and by when, how we will know (the
date and the number), the other ways in one slide, and the ask. `If it fails` and `Not in this plan` sit
in the notes, where the speaker says them. `/captain` gives each part its slide.

Several rows below come from people who hear pitches for money: Khosla and Paley are venture
investors, Kawasaki's 10/20/30 rule is for a pitch to investors, and DocSend's figures are startup decks
sent to investors. Their numbers fit a deck that asks; a plan's deck that informs and asks one yes
inherits them as house limits, not as findings about its genre. Those rows say so (*investor-sourced*).

| Rule | Value | Where it comes from |
| --- | --- | --- |
| Words on screen per slide | **25** hard cap; about **20** the target | *Investor-sourced.* Khosla's undated SlideShare deck says "no more than 25"; his dated 2019 deck says fewer than 50; Eric Paley, quoted inside it, says about 15. Twenty is Khosla's five-second rule ("flash slide for 5 secs; test takeaway?") at the measured adult silent-reading speed of about 238 words a minute (Brysbaert 2019). Doumont rejects word counts as arbitrary, so the cap is a house rule, held beside his visual limit |
| Statements per slide | at most **3** | the reader the method was first built for asked for three; one message per slide (Khosla, Doumont) is stricter still |
| Lines per statement and per title | at most **2** | Doumont's visual limit (2005, p. 69): at a large enough size, no item longer than two lines |
| Smallest type | **60 px** on a 1080 px canvas, i.e. 30 pt equivalent | *Investor-sourced.* Kawasaki's 10/20/30 rule: 30 pt minimum. Above every room rule found: a fiftieth of screen height is 22 px (the 8H rule); one secondary source's 24 pt is 48 px. The Slides runtime's own floor is 24 px and nothing checks it |
| Contrast | text **4.5:1**, or **3:1** from **44 px**; a painted mark **3:1** against what it sits on | the Slides type's own thresholds; WCAG 2.1 SC 1.4.3 (text) and SC 1.4.11 (non-text). The Slides type calls text "large" from 44 px, stricter than WCAG's 24 px |
| Colours | only the configured palette, in hex | membership keeps faint greys out; contrast catches two allowed colours that pair badly |
| The column fits the canvas | within **824 px** of vertical room (1080 minus two 128 px margins), estimated before writing | the runtime does not overflow, it shrinks an over-full box's text to as little as 60% of its size, so a 68 px statement can render near 41 px, under the floor, with nothing visibly wrong |
| Slide count | about 10, at most **12** | *Investor-sourced.* Kawasaki's ten slides for twenty minutes, with slack |
| Titles | the message as a short sentence with a verb, never a topic; on a plan, the step's sentence (`Steps 1 and 2 ship by 14 March`) | Khosla (2019 deck, p. 68; *investor-sourced*), Alley's assertion-evidence method, Doumont (p. 68–69: "a short sentence (thus including a verb)") |
| Where the title sits | at the top margin on every content slide; the cover and the closing line, which are statements, centred | the runtime's layout guide. A first build centred every column and its titles moved visibly between neighbours |
| No line ends on an article or a short preposition | "a", "an", "the", "of", "to", "in", "on", "at", "by", "for", "and", "or", "with" | "…for a / small fee" reads as a stumble; join with a no-break space |
| Graphics | only where a number is the message, drawn as painted shapes with no text, so the statement count still holds | the best slides in Garner and Alley 2013 carried a graphic every time (100% against 64%); in 105 medical-education lectures the share of slides with images predicted the rating where text density did not (p = 0.015 against 0.815); decoration costs recall (Rey 2012, g = −0.27 to −0.95) and Mayer's coherence principle (d = 0.86). Built, not tested: no check can tell evidence from decoration |
| A number that must be remembered | on the slide, not only in the notes; on a plan, its four anchors (`plan.carried`) | Garner et al. 2011: figures printed only on the denser slide set were recalled by **69%** of those who saw them against **39%** of those who only heard them. Judgement, not tested |
| Everything else | speaker notes (`<aside>`, at most 4,000 characters), which anyone who opens the deck can read, so they are published text | Khosla's appendix rule; the runtime |
| Every number on a slide or in its note | appears in the source document | a twenty-word slide is where an invented figure hides best, with no sentence around it to contradict it |
| Page numbers, footer captions, running headers | none | that first reader, explicitly; resolved over the Slides type's own pinned footer row (section 7) |

The evidence behind the format, briefly. Alley's assertion-evidence slides (a claim as the
headline, visual evidence beneath, no bullets) are the only format here with experiments behind
it. In Garner and Alley 2013 (110 students, same narration) they averaged 21.2 words against 41.5
and scored 9.39 against 6.73 out of 15 on an essay (d = 0.81), with fewer misconceptions
(d = 0.47) and a delayed-test effect of d = 0.89 ten days later. Immediate recall of facts did not
differ: the gain is on inference. The conditions differ in words, graphics and headline form at
once, so this is not a clean measurement of words per slide. Mayer's redundancy principle (do not
show on-screen text identical to the narration, d = 0.86) was measured with recorded narration and
weakens for experienced learners. Garner et al. 2011 cuts the other way, and is why the numbers
that must land stay on screen.

**The commodore render.** Every admiral rule above holds for the sent deck under a `commodore.*` rule
id, titles as messages included, with these limits instead (the `commodore` section of the config):

| Rule | admiral | commodore | Where it comes from |
| --- | --- | --- | --- |
| Words on screen per slide | 25 | **50**, link text counted | *Investor-sourced.* DocSend's typical sent deck (section 1); Khosla's dated 2019 deck says fewer than 50. Khosla's line limits are not adopted |
| Text blocks besides the title | 3 | **6**: statements, detail lines, links, a `key` and a caption | a house rule; no study behind it |
| Lines per block and per title | 2 | **3** | a house rule |
| Smallest type | 60 px | **40 px** | the caption floor (section 4): at 40 px no body line reads as furniture, while at 32 px one repeated on three slides is a running caption |
| Links | none | **https only**, each URL also in the document's body or its sidecar | a link the document never names is a claim it cannot correct; the sidecar is where the page's own URL lives once it is published |

Three rules written for the admiral widen for the commodore alone: `deck.external` passes a
commodore's own link (`<a href="https://…">`, in the builder's spelling), an image on
`publish.asset_host` and the words of a drawn label, which load nothing; the pins read the
commodore's own short list (`commodore_must_appear`), between the admiral's and the page's; and the
markup grammar admits an `<a href>` inside a statement, which the fit estimate reads as its
paragraph's own text. The palette, contrast, the runtime's limits and the fit estimate are shared.

**A key and a visual.** The first partner who read a sent deck found it dry: text alone, a couple of
sentences a slide. The owner, reading one with a visual on every slide (2026-12-23), found it too busy. So
the author decides slide by slide, and no check counts visuals. A visual shows a structure, a path, a
comparison, a location or the real screen when words alone fall short; one that repeats the slide's lines,
decorates a list or draws dates and numbers a line already conveys is left out, and two slides that say the
same thing are merged. Text alone is fine. Available today: the `key` callout, a hosted `image`, and
`stats` tiles, checked `bars`, a `table`, a `timeline`, `options`, a `flow` and a `screen`, which the builder draws as inline SVG,
and a local `figure` the page shows too; every
other kind is refused by name.

| Rule | commodore | Where it comes from |
| --- | --- | --- |
| Words in a `key` | **14** | a house rule: about three seconds at silent-reading speed, so the point is read at a glance |
| A key's and a caption's words | in the slide's 50 words and 6 blocks | they are read as prose is |
| An image's source | https on `publish.asset_host` alone | never a binary in git, and no load from a host the project does not name |
| An image's height | what the slide leaves it, up to `visual_h` (560 px); under 120 px the build refuses | a house rule: the text is never squeezed to fit a picture |
| Words in a drawn visual's labels | **60**, beside the slide's 50 | labels are looked up, not read through; past sixty the drawing is a page |
| A label's type | at `label_px` (28) or over; the builder sets 32 | a house rule: smaller than prose, since a label is a few words beside a big number |
| A screen's lines | **1 to 12**, none wrapped or cut; a recording is a UTF-8 `.txt` in `<stem>/`, under 1 MB, drawn byte for byte but for tabs and line ends | the point of a screen is what the program printed: a wrapped line shows a layout it never had, and a file linked in from elsewhere would pass by a list that holds it by name |
| A bar's source | **one exact cell** in one visible outer body table; 2 to 8 selected rows, at least one positive | a number elsewhere in the document does not prove which label owns it |
| A bar's scale and type | zero to the largest selected value; a nonzero bar at least **4 px**; exact string values with at most 9 integer and 3 decimal digits | no axis override, unit suffix, numeric coercion or alternative printed value can change the comparison |
| Two neighbouring labels of one tile, row, step or card | one number: in the body as that number or in those very words, or the two side by side in one body row of a table (two headings of a drawn table, in a heading row) | `250` over `million rows` says 250M, whatever each says alone; rows, cards, steps and a screen's lines are read apart |

A drawn label neither wraps nor shrinks: past its box the next one is painted over it, and past the drawing it is cut. So its
width is estimated high, against a box of its own (a tile, a table's cell, a step's words, an option's line) and at the
weight it is drawn, bold for a heading and the row or step stressed. A label that
only just fits is refused. A glyph measured in `face.glyphs` counts at its table width; with none, a capital counts at its
width in a bold sans at every weight, a wide Greek or Cyrillic letter at its own, an accented one at its base
letter's at least, a letter of a script with no capitals at a whole em (a guess: look at the slide), the arrows,
squares and circles a plain font draws narrow at the average, and a star or a full-width character at a whole em, an
emoji at 1.4. The whole line then keeps fifteen per cent of slack over its measured widths, the average standing for
a glyph not measured, so a fully measured label needs 1.15 times its width.

**Bar evidence.** The complete passing table and deck fence are in `SKILL.md`, “Checked bars”. Name `table`
(the first header), `metric` (one later header) and `rows` of exact `label` and string `value` pairs. Select and
reorder rows; `sort: false` preserves that order. The metric, including its unit, is drawn above the bars.
Matching is Unicode-exact, including case, punctuation and decimal precision. Count rendered first headers before
judging shape: `**Route**` beside `Route` is ambiguous. Then require distinct plain headers, equally wide rows and
unique plain labels. Headers, labels and the metric column reject markup, changed entities, escapes, embedded pipes,
controls, format characters and whitespace other than single ordinary spaces. Other data columns are ignored.
The number rule holds the charted rows alone: a row no bar shows may hold `n/a` or an empty metric cell. Headers that
look alike, a no-break space or an unseen character apart, count as one name.
Only tables consumed at the page reader's outer level can vouch for bars, with both edge pipes; preserve blanks
and source lines. Prose, quotes, lists, comments and code supply no evidence. Compare spelling and decimals before
the painter uses floats for lengths. Print unchanged tokens and measure every label at its drawn weight.
Metric, label and value are separate entries for `plan.carried`. The author still chooses whether bars help.

## 3. The captain render: rules

- It keeps its tables, its figures and its density: a document being studied is the genre Tufte is
  right about.
- **No type below 16 px**, including sizes written in `clamp()` (the first argument is the floor);
  a size in `em` or `rem` is refused, since it rests on a body size the check cannot see.
- It loads scripts and styles only from the project's resource allowlist (by default
  `cdnjs.cloudflare.com`, `fonts.googleapis.com`, `fonts.gstatic.com`) and calls no network API.
  Links a reader follows (`<a href>`) are fine.
- No footer caption, and no caption whose only content is provenance.
- It carries every phrase pinned for its document (section 5, `claims.must-appear`).
- It is handed out with the talk, not only linked.
- It keeps the portable page contract: a `<title>`; colour tokens on `:root`; the dark set twice,
  under `@media (prefers-color-scheme: dark)` guarded by `:root:not([data-theme="light"])` and again
  under `:root[data-theme="dark"]`; a `body` background; a script from the allowlist at an exact
  version; no CSS `url()` reaching outside the allowlist. A page missing one still renders, and reads
  wrongly in one theme. These checks remain useful on spacesheep: a title names the browser tab,
  tokens keep colours consistent, both dark selectors support OS preferences and explicit theme
  controls, a background keeps text readable, exact script versions make a render reproducible,
  and CSS loads obey the same resource policy as elements. No external script is required. The
  allowlist and `publish.asset_host` are adopter policy, no longer an Artifact sandbox restriction.
- On a plan-first review its colours hold 4.5:1 for text in both themes: ink, muted and accent on
  paper, and ink on a code block's raised ground (`captain.contrast`; WCAG 2.1 SC 1.4.3). An older
  review's page keeps the verdict it had.
- The plan's steps table keeps its date and cost columns on one line, and under 560 px each step stacks
  as a block. `pitch memo` gives the table under `## The plan` its class and writes that CSS only into
  a page whose document has one; every other page stays byte for byte what it was.
- It is generated: `pitch memo <document>` writes it from the document's Markdown, and the check
  refuses a generated page that differs from what it writes now. A block the converter cannot place
  (raw HTML, a remote or non-SVG image, an image mixed with prose or in a heading or table, a diagram
  keel cannot draw, indented code) is a finding by line, never dropped; a lone local SVG image line becomes a captioned
  figure, and a Mermaid fence keel can draw a figure. A page written by
  hand stays until a correction touches it; then `pitch memo --replace` takes over, once its words are
  all in the document.

A captain render may also be an older single-file deck (`<stem>-deck.html`), whose slides are
JavaScript template literals. It is held to the 16 px floor, to "fetches nothing", and to no
authoring marker reaching the reader (section 6, trap 2).

## 4. Rules for every folder deck, admiral or not

- **No page number**: an element positioned absolutely or set below 40 px whose text reads as one
  (`11`, `11.`, `11 / 14`, `11 of 14`, `p 11`, `page 11`).
- **No running caption**: a short line (up to 120 characters) of small or corner-anchored text
  standing on three or more slides of one deck. The rule is structural, not keyed to a brand word.
  A title slide's own line stands once and is content.
- A well-formed index: `deck.json` at version 4 with a non-empty `order` that equals the slide
  files, every section starting at a slide that exists, one `<section id="<file stem>">` per file.
- Nothing reaches outside the deck: no `scheme://`, no protocol-relative `//host`, no `data:` body,
  no network API, no `<script>`. The exceptions are a face (a Google Fonts css2 `href`, or a `src` to
  an uploaded asset, `/_blob/…`, or an installed file, `project/ds/…`) and, in a commodore deck alone,
  its own links: `<a href="https://…">`, starting with a configured link prefix, an image on
  `publish.asset_host`, and the words of a drawn label (an address a screen prints), which load nothing.

## 5. The checks, by rule id

`pitch check <root>` runs all of them (`pitch check <document.md>` one document and its renders;
`--json` for a machine), exit 1 on a finding and 2 when it could not run. sextant's suite,
`tests/pitch.sh`, holds every rule to a root built to fail it: its `make_failing.py` writes one per
rule id at run time, and the suite fails when a rule id has none. A project whose check is pytest
runs the same check through the template in [config.md](config.md), section 13.

| Rule id | What it refuses |
| --- | --- |
| `admiral.words` | more than `max_words` words on screen (notes excluded; a no-break space still separates two words) |
| `admiral.statements` | more than `max_statements` text blocks besides the title (`p`, `li`, `h3`, `blockquote`, summed) |
| `admiral.markup` | anything outside the per-tag grammar the estimate models (below) |
| `admiral.runtime-limits` | a note over 4,000 characters; more than 200 elements |
| `admiral.type-floor` | a block that renders under `min_font_px`, including an unstyled `<p>` at the runtime's 32 px default; a size in any unit but px |
| `admiral.palette` | a hex colour outside the palette; a colour named by word or function |
| `admiral.contrast` | text or a painted mark below its WCAG ratio against what is behind it |
| `admiral.fit.overfull` | an estimated column taller than the room (824 px by default) |
| `admiral.fit.lines` | a title or statement running to more than `max_lines` lines |
| `admiral.fit.dangling` | a line ending on one of the dangling words |
| `admiral.fit.width` | a declared width wider than its column; a word wider than its box |
| `admiral.title` | a title that names a topic instead of stating a message (heuristic, below), unless exempted with a reason |
| `admiral.slide-count` | more than `max_slides` slides |
| `admiral.invented-number` | a number on a slide or in its note that the document does not contain, magnitude included (`$250M` does not match `$250K`) |
| `admiral.exemption-stale` | a title exemption naming a slide that no longer exists in either deck, or one without a reason |
| `deck.index` | `deck.json` missing, torn, malformed (non-object, bad `order`, `sections` or `faces`, duplicate slide ids), out of step with the slide files, or a slide file without exactly one matching `<section>`. For an order out of step with the fence, or a duplicate id, run `pitch build`: it merges `order` and keeps yours. Fix a torn or malformed `deck.json`, or delete it and rebuild (your order and title are lost) |
| `deck.generator-drift` | slide files that differ from what the builder writes from the content file (a hand edit the next build would revert), or no content file |
| `deck.page-number` | a page number on any folder-deck slide |
| `deck.running-caption` | a caption repeating on three or more slides |
| `deck.external` | a slide reaching outside the deck; a face loading from anywhere but Google Fonts or an asset; on a commodore, any URL but its own links, an image on `publish.asset_host` and the words of a drawn label |
| `captain.type-floor` | type under 16 px in a memo or single-file deck |
| `captain.allowlist` | a memo loading from outside the allowlist, or calling a network API |
| `single.external` | a single-file deck with any absolute or protocol-relative URL or network API |
| `single.authoring-marker` | a `//` comment inside a slide template or data string; an HTML comment inside a data string; a script the scan cannot pair |
| `claims.must-appear` | a pinned phrase missing from the document (deck fence cut) or from one of its renders; each deck reads its own list. On a rich sent slide (SVG, image or callout) only visible parsed text counts — markup, attributes, notes, SVG titles and descriptions do not, HTML is parsed once (never decoded twice), styled runs keep words whole, and a broken section supplies no pin; body and page pins try both literal (terminated-only) and browser entity readings. Repair by placing the claim visibly in the body and on the slide, with literal ampersands escaped once |
| `claims.retired` | a retired claim reappearing in any file `retired_scan` reads (Markdown and HTML under the root by default), matched under browser-style entities, literal (terminated-only) entities and parsed HTML runs across long tags (no visible-only filter; a tag inside a `<script>` is still read only up to 120 characters); a scan that reads no file; an empty `retired` (only where `require_retired` is `true`, an opt-in). Repair by removing or rewriting the retired phrase wherever it appears |
| `claims.table` | a render whose document has no pinned phrases (when `require_pins`), or a pin entry whose renders are gone |
| `root.orphan` | an HTML file or a deck folder that no document pairs with, so nothing checks it |
| `root.vacuous` | a root where no document has any render, so every check would pass by finding nothing |
| `sidecar.shape` | a sidecar (`<stem>.pitch.json`) that is not the shape [config.md](config.md) section 12 gives, or one beside no document |
| `sidecar.stale` | a sidecar recording a render that is gone: its URL updates nothing the document has |
| `captain.contract.title` | a memo with no `<title>` |
| `captain.contract.tokens` | a memo with no colour tokens on `:root` |
| `captain.contract.dark-scheme` | a memo with no dark tokens under `@media (prefers-color-scheme: dark)` guarded by `:root:not([data-theme="light"])` |
| `captain.contract.dark-theme` | a memo with no `:root[data-theme="dark"]` block |
| `captain.contract.background` | a memo whose `body` sets no background |
| `captain.contract.script-version` | a memo loading an allowed script that names no exact version |
| `captain.contract.css-load` | a memo whose CSS `url()` loads from outside the allowlist, a `data:` URI included |
| `captain.generator-drift` | a page `pitch memo` wrote that differs from what it writes from the document now |
| `captain.unplaced` | a generated page whose document now holds a block the converter cannot place |
| `review.title` | a captain review whose title does not end `(captain review, <date>)`, or with no `For:` line |
| `review.sections` | a captain review missing a section of its template, or with them out of order: the plan-first five on or after the cutover (`review.plan_from`) or with `## The plan`, else the older five |
| `review.options` | plan first: `Why not another way` with no bullet, or a bullet not `- **<the way>:** <its cost>`; the older template: an option without its four lines, no option at all, or a best three of the wrong length |
| `review.decisions` | a captain review's D-list: no item, an id used twice, an item without exactly one `Reversible: yes\|no`, `➤ Recommended:` and `➤ Answer:` |
| `plan.block` | a plan-first review with no `## The plan`, one not straight after `## The answer`, one missing a part (`We build`, `It costs`, `We need from you`, `We will know by <date>`, `If it fails`, `Not in this plan`), or a steps table not headed Who does what, Done when, By, Cost, or of more than seven rows |
| `plan.dated` | a step with no done-when, no calendar date under `By` (`14 March`, ISO, or `March 14` as the whole cell), a date the calendar lacks, a date before the step above, or no cost (money, time in figures or words, `four volunteer Saturdays`, or `nothing`); a Cost cell that names a rate and no amount (`40 hours at $60`, `$60/hour`); steps' money (every figure in a Cost cell but one in parentheses, a rate beside the amount, the parts after a total set apart by `:`, `=`, a dash or `of which`, or the parts before their trailing total, `$1.8K page + $0.6K tablet = $2.4K`) that does not add up to `It costs`, steps that cost no money beside an `It costs` that spends some (a figure it opens with or takes `of` or `from`, unless untouched, lent, worth or in parentheses), steps costed in more than one currency, or an `It costs` in another; a need with no date; a test with no date or no number; a month-first or ordinal date in the need or the `We will know by` label (`March 9`, `the 9th of March`: write the day first, `9 March`, or ISO) |
| `captain.contrast` | on the page of a plan-first review, ink, muted or accent on paper, or ink on raised, under 4.5:1 in either theme |
| `plan.carried` | a deck of a document holding `## The plan` (admiral or commodore, read from its fence) whose screen never shows one of the plan's four anchors (the total, the first step's date, the date to answer by, which is the earliest date the need names from the review on, the date we will know by), or a slide, its notes, an image's alt, a recorded screen and a figure's labels included, holding a whole date or money figure the document's body does not state (`28 March` after the body moved to `4 April`; `$3,600` and `$3.6K` are one figure, as are `2026-03-14` and `14 March`). The anchors stand as the pins of a deck the fence builds: `claims.table` asks no entry of it (of a document that is no captain review, only when all four anchors read), while a deck built from `slides.json` still owes one |
| `commodore.words` | more than the commodore's `max_words` (50) words on screen, link text included; or more than `max_label_words` (60) in a drawn visual |
| `commodore.statements` | more than its `max_statements` (6) text blocks besides the title: statements, detail lines, links, a `key` and a caption |
| `commodore.markup` | anything outside the grammar, which for the commodore admits an `<a href>`, text only, inside a `p`, a callout `div` (a ground, padding, a left edge, a width), an `<img>` with a src, an alt and a set size, and an `<svg>` holding what the builder's drawings are made of, each with all its attributes and no other, or an author's figure in its own grammar (below) |
| `commodore.runtime-limits` | a note over 4,000 characters; more than 200 elements |
| `commodore.type-floor` | a block that renders under its `min_font_px` (40), or a drawn label under `label_px` (28); a size in any unit but px |
| `commodore.palette` | a hex colour outside the palette; a colour named by word or function |
| `commodore.contrast` | text or a painted mark below its WCAG ratio; a link is read in its paragraph's colour, a drawn label on its box; an arrow, a rule, a dot, a card's edge and a stressed tile are marks on the slide's ground |
| `commodore.fit.overfull` | an estimated column taller than the room |
| `commodore.fit.lines` | a title or block running to more than its `max_lines` (3) lines |
| `commodore.fit.dangling` | a line ending on one of the dangling words |
| `commodore.fit.width` | a declared width wider than its column; a word wider than its box; a drawn label past its box, or a shape past its drawing |
| `commodore.title` | a title that names a topic instead of stating a message, unless exempted with a reason |
| `commodore.slide-count` | more than its `max_slides` slides |
| `commodore.invented-number` | a number on a slide (its detail, link text and image `alt` included) or in its note that the document's body does not contain. Two neighbouring labels of one tile, row, step or card are also read together: that number is in the body, or those very words, or the two are neighbouring cells of one body row of a table on the page (two headings of a drawn table, of its heading row; one in code or a comment is not), and the words and the row back that pair alone |
| `commodore.links` | a link that does not start with a `link_prefixes` entry (https, by default), or whose URL neither the document's body nor its sidecar names |
| `commodore.evidence` | a `bars` visual whose shape or exact body-table evidence fails, on any fence slide, built or not. The slide id, table / metric, label and source line identify the repair (below). Every build and every render's publication stops before writing |
| `commodore.image` | an `<img>` not loaded by https from `publish.asset_host` (none set: every image), or whose URL holds a space, a quote, an angle bracket or a backslash. Put the file on that host, or set the host in `pitch.json`; write such a character as its % code; then rebuild |
| `commodore.figure` | a recording a `screen` prints that no card can show: outside the document's `<stem>/` folder, missing (its name is matched letter for letter), a link or behind one, no `.txt`, over 1,000,000 bytes, not UTF-8, blank, holding a control or hidden character (a terminal's colour code), with a `range` past its end, or with more than 12 lines to show. Record the run again without colour, put the file in that folder, or fix the `range`; then rebuild. Also a `figure` no slide can hold: its `.svg` fails the same path rules, is no plain SVG, stands on no image line of the document that the captain page inlines, or holds what the grammar below refuses. The message names the slide, the file, the element and the rewrite: write one complete number with its unit in one label, or separate `<text>` elements for separate lines |

| Bar refusal family | Example and repair |
| --- | --- |
| Missing or ambiguous source | `found 0 matching body tables` or `found 2`, with available table lines: give one outer table a unique first header |
| Unsupported headers or table shape | `write distinct nonempty plain headers` or `every row ... must have 2 cells`: remove markup, correct the metric header and repair the ragged or duplicate row |
| Unsupported label or value | `write each nonempty plain row label once`; `value '38%': write 38 and put % in the header`: use the same plain label and bounded decimal string in both copies |
| Missing or contradictory pair | `has no exact row` or `line 8 shows 7, fence says 12`: correct that row or bar and rebuild, keeping exact case and precision |
| Invalid fence or all-zero series | `rows is a list of 2 to 8`, `takes no unit`, `sort is true or false`, `at least one value must be above zero`: repair the visual's closed shape or keep the table alone |
| Export content file | `Bars need a document's deck fence and its body table`: move the chart out of `slides.json`, including one marked sent-only |

**The markup grammar.** Every check after markup reads the slide through the layout estimate, so a
slide may use only what the estimate models, per tag. A `<section>` holds one title, body `div`s
and one `<aside>`, last. A title (`h1`, `h2`) or a statement (`p`) holds text only, sizes its own
type in px, and may set a width, a colour, a weight, a line-height of 1 or more, and a
letter-spacing between −8 and 0 px. A `div` holding text is layout only (flex, direction, gap,
alignment). A `div` holding no text is a mark and alone may be painted, sized, bordered or rounded.
Lengths are px and never negative. Two reviews got about two dozen slides past a single global list
of allowed properties: a sized `<b>`, a nested `<p>`, a duplicate `style` attribute, an
`!important`, a negative gap, a gradient, a grid, `font:` shorthand, letter-spacing of −40 px,
line-height 0. Each is now a control the suite must refuse (the controls group in sextant's
`tests/pitch_cases.py`). The commodore's grammar adds five shapes: a `div`
holding text may be a callout (a ground, padding, a left edge and a width, all of which the estimate counts);
an `<img>` with a src, an alt and a set width and height; an `<svg>` drawn at its own scale, holding one `<title>`,
groups (a `<g>` that opens with a `<rect>`; each `<text>` stands on the last `<rect>` before it, its ground and its box,
a timeline's dot is a `<circle>`, and a screen's line names one monospace face), and lines and arrows (`<line>`, `<polygon>`), with no style, class,
transform or group in a group, since each could move, hide or resize what the checks read; an author's figure, an `<svg>`
that alone carries an id, in a grammar of its own (below); and a `p` may hold links, each an `<a>`
with an `href` and nothing else, holding text only. Unstyled, a link inherits its paragraph's face,
size, weight and colour, so the estimate measures it as the run of text it is and the contrast rule
reads its paragraph's colour, which is the colour the runtime shows it in (section 7).

A line of the fence may carry an inline tag, so one that closes its own paragraph could place a drawing the fence's
shape rules never read: the build refuses a slide that draws more or less than its `visual`.

**An author's figure** holds static shapes, groups, and arrowheads, gradients and clips the file itself defines, under a closed
list of attributes with one form each. The builder turns a `style` into those attributes, gives every id the slide's prefix
(two slides that end up with one id refuse the build) and replaces the file's titles and descriptions with the fence's `alt`.
Refused: anything that loads, runs, scales, fades, masks or animates, a nested `<svg>`, a stylesheet, CDATA and a CSS
escape. A label is one `<text>` at a single `x` and `y`, in no moved or clipped group. Its `<tspan>`s may style and never
place, so its characters join as written and a digit or a unit cannot stand apart. It is painted in one plain colour a run,
with no stroke, and its estimated box lies inside the viewBox. The same rules read the file at the build and the slide on
disk. `commodore.type-floor` measures a label at its drawn size and `commodore.palette` reads every colour a
shape or a label is painted in, handed down by a group too, black where no `fill` is set, unless `commodore.check_figure_palette` is false. Not judged: a label's contrast on the artwork or the slide (one in the ground's own colour is still
read as shown), a shape
drawn over it, letters drawn as paths or set in a symbol face, and the order independent labels are read in.

**The title heuristic.** Telling a clause from a label exactly needs a parser, so this is a
heuristic and says so. It fails the two shapes a topic title takes: a noun phrase with no verb
("The budget", "Test results", "Known risks") and a wh-label ("Where things stand", "What members get"). A
title passes when it holds an auxiliary, or a verb from a written lexicon in a position where a
verb can stand. A true statement whose verb is missing fails loudly with a message saying so, and
the verb is added (`extra_verbs`).

A plan's titles pass too (renders-plan S2): the lexicon holds the verbs a plan's steps open with
(`approve`, `open`, `book`, `migrate`, `verify` and some seventy more), in their base form
only, since their -s forms are as often plural nouns (`Budget totals by region` stays a label; `The
board approves …` needs `approve` in `extra_verbs`); a numbered plural subject counts (`Steps 1 and 2
ship by 14 March`), unless a noun follows its verb (`Phases 1 and 2 cost summary`); and `May` after a
day, or before one inside the title, is the month, never the auxiliary (`Open items from 12 May` is a
label; `Step 3 may slip a week` keeps its verb). Many plan verbs are nouns too, so after a plural word
one counts only before an object, never a preposition or a time phrase (`Two steps close the gap`
passes; `Sales review by region`, `Sales review this week` and `Q4 sales plan` stay labels); after a
numbered subject a preposition counts only before a date, day-first, month-first or ISO, a number or
money (`ship by 14 March` and `ship by March 14`, never `cost by region`), and a verb after one has no
object in a closing year, a month with no day or a time phrase (`Phases 1 and 2 cost 2026`, `Weeks 1 and 2
plan March 2027` and `Sprints 3 and 4 plan next week` are labels). A money figure stands as a word (`The
plan costs $3.6K`); a closing year ends the title (`Venue costs 2026` is a label). A head of one or two
words that names a plan word and is no clause of its own (a verb form after its subject: `Members left`,
`Plan held`), before a colon or a dash, spaced or not (a hyphen only between spaces), and with no digit on
both sides of it (`8:30` is a time, `Release 1 - 2` a range), is a kicker, and the title is judged by what
follows it (`Plan: the next three months`, `Plan—the next three months` and `Costs review: the numbers so
far` are labels; `Members left: 12 of 40` is a sentence). A refused title whose verb has a numbered or
plural subject before it is told that what follows the verb does not read as what it acts on. A refused title that opens with a verb the lexicon knows is
told where the verb must sit, with a subject before it (`We build …`) or before its object (`Build the
…`), not to add it to `extra_verbs`, which would change nothing; a known verb after `the` is read as a
noun, and that title keeps the `extra_verbs` advice. The design's held-out list of 70 topic labels is
refused whole, and the regatta repo's own suite holds it.

**The fit estimate.** Every text block is wrapped greedily at spaces, using advance widths
measured from the deck's own face in Chrome (canvas `measureText` at 1000 px, in thousandths of an
em). Summed widths ignore kerning: against Chrome's kerned widths for 400 strings they ran from
0.46% narrow to 1.49% wide, so the estimate wraps in a box 0.5% narrower than the real one. On 300
random lines (60 to 150 px, weights 400 to 800, letter-spacing 0 to −5 px), 248 of the 273 without
an over-long word broke exactly as Chrome did, and none came out with fewer lines. On the first
project's deck the estimate and Chrome agreed to the pixel on every slide, and so they did on the
suite's own five-slide deck once its face was measured (`pitch calibrate render`, 2026-10-27). A face
that has not been measured falls back to the Slides type's 0.6 em a character, which over-wraps
(safe, never the reverse): on that same deck it predicts a second line Chrome does not set on 2 of 5
slides.

**The builder.** `pitch build <document>` writes the slides from the document's deck fence (or, for
the admiral, from the export's content file, `slides.json`, beside the deck; never both), checks every
slide and validates every existing `deck.json` in memory, and writes nothing unless all pass.
`--deck commodore` (or `all`) builds the sent deck too, from the fence alone; once it exists, a plain
build rebuilds both, and where every slide is `"admiral": false`, a plain build writes the sent deck
from the start. When the fence adds or drops slides, `pitch build` merges `deck.json`'s `order` while
keeping the person's hand order and metadata (a dropped slide's file is deleted by hand first; the build
names it); a torn or malformed `deck.json` stops the build with
`deck.index` before any deck is written (fix `deck.json` or delete it and rebuild). No check counts
visuals, so an all-text sent deck builds and publishes as it is. Its `--check` mode
compares the files on disk, `deck.json` included, with what it would write; `deck.generator-drift` runs its slide comparison, and also refuses
a fence nothing has built, or one carrying the commodore's keys with no commodore deck.

**The deck fence.** One ```` ```deck ```` fence at the document's end (in a captain review, above its open-feedback line) holds the slides as a JSON list,
the content file's form; a slide may add `detail` (lines only the commodore shows), `links` (`{"text",
"url"}`, the commodore's), `key` and `visual` (section 2) and `"admiral": false` (a slide only the commodore
carries). A key or a visual by itself asks for the commodore deck. Every check that
compares a render with its document (the invented-number checks, the pin tables and the commodore's
link sources) reads the document with that fence cut out: read with the body, the fence
would vouch for the very slides it holds, and a number corrected in the body and left in the fence
would pass. The suite holds each: a stale number in the fence, a pin only the fence carries, a
commodore detail with a number the body lacks, and a link only the fence names.

**The captain review.** A document whose title ends `(captain review, <date>)` or `(executive
review, <date>)` is a captain review, written for the person who decides in the template beside
`/captain` (`skills/captain/TEMPLATE.md`). The `review.*` rules hold its shape wherever `pitch check`
reads it; `pitch review <document>` holds it before any render exists, with no config. The words
being plain is the reader's test, never a rule.

**The plan first** (renders-plan S1). The template puts the plan straight after the answer: what we
build, a table of steps (who does what, done when, by what date, at what cost; one to seven), the total,
what we need from the captain and by when, the date and number we will know by, what happens if it
fails, and what is not in the plan. The first reader who saw the older template's deck called it
slideware: the template held options and no plan, and every render was faithful to it. The test for a
line is whether the person who does step 1 could start from it tomorrow; what is not known yet is
planned as one capped step that finds it out. `plan.block` holds the parts and `plan.dated` the dates
and sums, from the document's text alone. The cutover is a date, `review.plan_from` (config.md,
section 16): a review dated before it, or whose title date does not read, keeps the older template's
rules, so a landing never turns an adopter's older review red; a review holding `## The plan` is plan
first at any date. A day and month with no year is its first occurrence from a month before the review
on. The deck fence sits after the decisions, behind a `---` rule and above the open-feedback line, so
keel's answer form shows the slides as part of the page, never as feedback.

**The calibrator.** `pitch calibrate glyphs` measures the face into the table `face.glyphs` names;
`pitch calibrate render` lays every admiral and commodore slide out in headless Chrome and compares line counts and
column height with the estimate (`--shots` writes a PNG per slide). It needs Chrome and the network,
so it is not part of the check; run it by hand once per face, and again when the face changes.

## 6. Traps

Each was paid for at least once. The first eleven are from the first project's own trap list,
rewritten without its content; the rest are from the code and from generalising it.

1. **A document corrected without its render.** Twice a document was fixed and its deck left
   behind, so the deck asked for things the corrected document had withdrawn, the second time after
   a test suite was added to prevent exactly that. Cause: the deck duplicated the document's prose
   instead of being generated from it, and the suite compared a short list of phrases, not the
   corrected state. Check: after any edit to a document's decisions or numbers, search every render
   for the same claim before committing; treat the pinned phrases as a floor, never as coverage.
2. **A `//` comment inside a JavaScript template literal renders as slide text.** In a single-file
   deck the slides are template literals, where `//` is content. Use `<!-- … -->` inside a template;
   `//` belongs only in code outside one. In a data string an HTML comment prints verbatim too.
3. **A link that resolves only where it was written breaks for everyone else.** A check that
   resolves `/Users/…` against the local disk is green on the machine that wrote it. Inside the repo,
   a document's links are relative, and a pointer outside the repo is named, not linked. A render
   published to spacesheep has no repo around it, so there the opposite holds: a link a reader can
   follow is absolute, `https://`. `pitch memo` keeps an https or `mailto:` link and reduces any other
   to its text; a commodore's links are https and each is also in the document or its sidecar
   (`commodore.links`).
4. **A guard can pin a claim that has since been retired.** A pinned phrase once forced both files
   to keep asserting a date the decision had removed, so fixing the content meant editing a test,
   which reads as weakening a check. When a decision retires a claim, retire its guard in the same
   commit and say so in the message.
5. **A republish without its space id creates another page.** The old Artifact road keyed a render
   by its source path, so two worktrees minted two URLs. Spacesheep publishing now always passes
   the sidecar's `published.<render>.space` as `--space`, independent of the checkout or stage path;
   every render has a space of its own. `--no-manifest` disables the CLI's folder pin. Legacy
   Artifact entries retain their URLs and print a note to republish; a check never migrates or
   deletes one. An explicit publish archives the old entry as `previous_artifact` ([config.md](config.md)
   section 12; `sidecar.shape` holds both shapes).
6. **A phrase guard cannot hold a twenty-word deck, so a different check does.** A dense render can
   carry many pinned figures; an admiral slide cannot state them all and stay one. Forcing it is trap 4
   again. So the admiral render is held to its own short list (`admiral_must_appear`), and everything
   else it says is checked the other way round: no number it shows is missing from the document.
   When you add a figure to an admiral slide, add it to the document with its source in the same
   commit.
7. **Footer furniture comes back by default.** Page numbers and a "<organisation> · <document> ·
   <date>" caption on every slide were added by an agent because a deck looks unfinished without
   them, and they were the specific thing the reader objected to. They are a check failure for every
   folder deck. Do not re-add one to make a deck feel complete.
8. **An over-full Slides slide does not overflow; it shrinks its text.** Nothing scrolls on that
   runtime, so a crowded slide squeezes its boxes and each squeezed box sets its text smaller, down
   to 60%: a 68 px statement can render near 41 px and still look deliberate. No file shows it, since
   the files keep the authored size. Check: the fit estimate against the 824 px of room, from glyph
   widths measured on the deck's own face; re-measure when the face changes.
9. **A headless Chrome window asked for a phone width lays the page out wider and crops it.** Every
   page looked clipped in such screenshots and none was: in a real emulated mobile viewport, none was
   wider than the screen. Check a memo's phone layout with device emulation that prints a number,
   never with `--window-size`.
10. **A guard that reads text the reader never sees is wrong, and gets fixed.** A link check read a
    link-shaped pattern inside a code span as a broken link; Markdown renders no link there. The
    narrow lesson is to fix such a guard. The wider one cuts the other way: the same day a
    retired-claim hit was exempted as "a quote" when it was the document's own replacement wording,
    and the fix was the wording. Before exempting anything from a guard, find the exact line it hit.
11. **The Slides type's own guidance contradicts the method in three places** (section 7): its
    footer row, its "titles introduce the topic", and its "never verify a published deck". The
    method wins each, on purpose.

From the code:

12. **A greedy tag pattern hides text.** `<[^>]+>` eats whole sentences when the text holds a bare
    `<` (`n < 50`): a 60-word slide once passed the cap and its figures escaped the number check. Tag
    patterns are bounded, and the admiral checks use a real HTML parser that treats a bare `<` as
    text.
13. **A check that never fires passes for one that works.** Every rule has a fixture built to fail
    it, and the suite fails when a rule has none. A first pairing suite was mutation-tested and
    found to skip everything, green, the moment a deck was renamed; so every check also refuses to
    be vacuous.
14. **A builder that checks inside its write loop leaves a half-written deck.** A refusal mid-deck
    left the earlier slides rewritten and the later ones stale, with every check green on the mixture. Build and
    check every slide in memory; write only when all pass.
15. **A render edited by hand is reverted by the next build.** The words live once, in the content
    file; `--check` compares the files with what the builder would write.
16. **Membership is not legibility.** Two allowed colours can pair at 1.5:1; contrast is computed on
    the pairs a slide actually uses.
17. **A browser and a parser can disagree on the same markup.** A browser keeps the first of two
    duplicate attributes where a dict keeps the last, and reads a self-closed `<div/>` as left open.
    Where they could differ the module refuses rather than guesses.

Found while generalising it:

18. **The furniture scan missed short slides.** The element pattern matched a whole `<section>`
    under 400 characters as one element, so a page number nested inside a short slide was never
    examined; the first project's decks passed only because their slides are long. The check scans
    every element, nested ones included, and a control holds it.

19. **A fence read with its document vouches for itself.** With the deck's words inside the document,
    a number corrected in the body and left in the fence was still "in the document", and a pin only
    the fence carried was still "pinned". Every compare reads the body with the fence cut out, and two
    fixtures fail if it is ever read whole.

## 7. The deck format and spacesheep publishing

**The format limit:** spacesheep publishes web pages. Both decks are now standalone HTML pages,
never claude.ai Artifacts. This loses the Slides type's native `.pptx` download; save the HTML or
use the deck's Print / Save PDF button for a file. Editable PowerPoint requires a separate,
explicitly requested conversion from the checked slide sources; it is no built-in export.

`pitch publish <document.md> --render captain --dry-run` prints the deploy line without deploying
or changing the sidecar. Omit `--dry-run` only when publication is authorized. It stages exactly one
`index.html` and runs `spacesheep deploy <dir> --title … --json --no-manifest` with cwd set to the
document's git checkout root. Pitch loads that checkout's `.env` `SPACESHEEP_KEY` into the child
environment; an explicit environment variable wins, and no credential is printed. A first deploy adds `--new
--visibility private`; later ones add `--space <id>`. The CLI must already be installed and signed
in, or have the project's key available; the skill does not install it or change credentials.

Updates also pass `--base <base_sha>` from the render's sidecar, so a fresh temporary stage in a
later session or checkout still knows its source version. An ordinary deploy saves its returned
`sha`; a server merge saves `merged.base_sha`, falling back to the base explicitly supplied, because
the local render lacks what the server merged in. A space entry without a known base refuses
updates until the version the files came from is recorded. A successful response lacking that
version still saves the space link, then stops for recovery rather than risking a duplicate or a
replacement of unseen changes.

The publisher first asks keel's shared registry and guarded-document policy and checks it again
before each deploy. A missing policy, unreadable or changing registry, or protected document
refuses publication. An authorized Team grant still refuses: this publisher cannot verify Team
publication, so confidential documents do not reach its CLI. A service failure retains its JSON
diagnostic, falling back to stderr; the same message reaches the shared publish-cap retry hold.

Publish the captain first and save its id and URL in `published.memo`. Put that URL in the deck
fence's closing commodore slide, rebuild and check. Then publish the commodore and admiral to their
own spaces with `--render commodore` and `--render admiral`. Once linked, the default publishes all
existing renders in that order. A missing captain URL or closing link stops the commodore before
any deploy. Each successful deploy is saved to the sidecar immediately and joins the shared daily
publish count used by keel and helm; a failed later deck cannot erase the earlier success. A failed
update never falls back to creating another space. Old Artifacts are never edited or deleted.
Live publishes lock the sidecar before checking or reading it and hold that lock through deployment
and each atomic save. An overlapping publisher refuses immediately, then reloads current IDs on a
later retry. The reusable lock lives in the checkout's git dir, never beside the document (a hook
that adds every file would commit it); never unlink it on release.
Each save owns a unique temporary filename. Dry runs create no sidecar lock and save nothing.

The HTML shell embeds the checked slides in `deck.json` order, the calibrator's reset CSS and
inline navigation/scaling code. It keeps the checked canvas aspect ratio at smaller widths, has
keyboard and button navigation, exposes speaker notes below each slide, and prints one slide per
page. No Slides service is loaded. The configured webfont may still load from its HTTPS service;
all slide content, styles and controls are in the HTML file. The deck index's `faces` supplies the
Google Fonts stylesheets even when the config's `face.href` is empty; unsupported font `src`
resources refuse before deployment. Memo resources must be inline SVG or on the project's
permitted HTTPS hosts: local paths, including `input` `src`, `img` and `source` `srcset` candidates
and SVG `image`/`use`/`feImage` `href` or `xlink:href` references, `object` data, `embed` and `track` sources, and
CSS `image-set` string candidates, refuse (an inline `#fragment` passes). CSS comments name no
loaded resource and are ignored;
resource URLs in SVG presentation attributes (including filter, clip, mask, paint, marker, cursor
and colour-profile values) undergo the same check. Internal `url(#id)` fragments still pass.
Nonempty iframe `srcdoc` pages must first be inlined into the parent page; empty placeholders pass.
A duplicate attribute, or a CSS escape outside a string, refuses: the browser keeps the first value
and decodes escaped names, so the check would read another page than the reader gets.
nonempty inline module scripts refuse until bundled into a classic inline script, since the
publisher does not resolve or stage module dependency graphs (including static imports and
re-exports). This requirement covers dependency-free modules too; empty placeholders still pass.
Artifact `/_blob/` resources and checkout contents are never uploaded. Temporary stages are removed
after a dry run or a deploy.

The source folders retain the Slides type's format. Canvas and margins still hold the fit estimate;
note and element caps remain source-complexity budgets. Its original instructions and reference pages
(`format.md`, `layout.md`, `styles.md`, `craft.md`) established the numbers and grammar we still check.
The shrink behavior below describes that former runtime; the HTML shell scales the entire canvas:

- one `<section id>` per slide file and nothing around it, on a 1920 × 1080 canvas with 128 px
  margins, 1664 × 824 inside; inline styles from a closed subset (px lengths, hex colours, flex and
  grid; no margin, no classes, no `em`, no `var()`); a `span` carries colour only, and one given a
  size is dropped on read with its text; at most 200 elements a slide; the only outside host is
  Google Fonts, named in `deck.json`;
- nothing scrolls, and an over-full slide shrinks its text box by box down to 60%;
- text wraps only at spaces, and a word wider than its box breaks mid-word;
- a runtime floor of 24 px, unchecked by its own build;
- `<aside>` speaker notes of at most 4,000 characters, readable by anyone who opens the deck;
- an inline `<a href>`, listed in its format among what a slide may hold: probed on a private slide
  (renders S5, 2026-10-28), it shows underlined in its paragraph's colour, with no blue of its own, and
  opens in a new tab from Present.

Three of that type's instructions contradicted the method, each resolved on purpose; these remain
historical reasons for the source-format rules, never instructions to publish through it:

1. **The footer band.** The type prescribes a pinned 24 px row for a page number, source or logo.
   The reader rejected exactly that. Resolved for the reader; the checks fail any folder deck that
   carries one.
2. **Titles.** The type's checklist says titles introduce the topic. Every source in section 2 says
   the title states the message. Resolved for the sources; `admiral.title` holds it.
3. **Never verify.** The type tells an agent never to render or look at a published deck unless
   asked. Verifying against ground truth wins over a third party's instruction: the slides are
   rendered and measured in Chrome (the calibrator), and a published deck is read back and compared
   with the build, file by file.

## 8. Sources

- Khosla Ventures, [Pitch the Way VCs think: Presenting with Emotion](https://www.khoslaventures.com/posts/pitch-the-way-vcs-think-presenting-with-emotion), 21 May 2019, 73 pages: fewer than 50 words, fewer than 10 a line, at most 4 lines a page, minimum 24 pt headings; quotes Eric Paley (p. 17), about 15 words at 28 pt.
- Khosla, [Pitch the way VCs think](https://www.slideshare.net/slideshow/pitch-the-way-vcs-think/49704153), SlideShare, 58 slides, undated: no more than 25 words; the five-second rule.
- Khosla's five-second rule as quoted by Jerry Weissman: [Indezine, 2023](https://blog.indezine.com/2023/10/vinod-khoslas-five-second-rule.html) (secondary).
- Brysbaert 2019 on reading speed, about 238 words a minute for non-fiction, 190 studies, 18,573 participants: [BPS Research Digest](https://www.bps.org.uk/research-digest/most-comprehensive-review-date-finds-average-persons-reading-speed-slower).
- Guy Kawasaki, [The 10/20/30 rule](http://web.archive.org/web/20150218155022/http://blog.guykawasaki.com/2005/12/the_102030_rule.html), 30 December 2005.
- Michael Alley, [assertion-evidence instruction set](https://bpb-us-e1.wpmucdn.com/sites.psu.edu/dist/7/13153/files/2008/10/Assertion-Evidence-Slides-Instruction_Set.pdf); [Garner and Alley 2013](https://writing.engr.psu.edu/ae_comprehension.pdf); [Garner et al. 2011](https://peer.asee.org/assertion-evidence-slides-appear-to-lead-to-better-comprehension-and-recall-of-more-complex-concepts.pdf) (the 69% against 39%, its Table 7); [Garner et al. 2009](https://peer.asee.org/5579.pdf) (33 words and 7.5 lines a slide across 1,381 engineering slides).
- [Farkas' critique of Alley](https://faculty.washington.edu/farkas/dfpubs/Farkas-Assessment%20Of%20Alleys%20Slide%20Design.pdf); [Root Kustritz 2014](https://experts.umn.edu/en/publications/effect-of-differing-powerpoint-slide-design-on-multiple-choice-te/).
- Richard Mayer, [principles for reducing extraneous processing](https://edtechuvic.ca/wp-content/uploads/sites/11/2022/09/principles-for-reducing-extraneous-processing-in-multimedia-learning-coherence-signaling-redundancy-spatial-contiguity-and-temporal-contiguity-principles.pdf); [Adesope and Nesbit 2012](https://rex.libraries.wsu.edu/esploro/outputs/journalArticle/Verbal-Redundancy-in-Multimedia-Learning-Environments/99900601157101842).
- Images and speaker ratings across 105 lectures: [PMC5226752](https://pmc.ncbi.nlm.nih.gov/articles/PMC5226752/). Seductive details: [Rey 2012 summary](https://inspire.acu.edu.au/articles/seductive-details); [Sundararajan and Adesope 2020](https://news.wsu.edu/2020/03/19/seductive-details-inhibit-learning/) (both secondary).
- Nancy Duarte, [the glance test](https://www.duarte.com/resources/guides-tools/the-glance-test/): three seconds or less.
- Jean-luc Doumont, [Technical Communication 52(1), 2005, pp. 64–70](https://web.mit.edu/5.95/readings/doumont-responds-to-tufte.pdf); [Effective oral presentations](https://principiae.be/pdfs/TM&Th-3.0-summary.pdf).
- Edward Tufte, [PowerPoint Is Evil](http://web.archive.org/web/20260921184752/https://www.wired.com/2003/09/ppt2/); [using poster techniques during a talk](https://www.edwardtufte.com/notebook/using-poster-techniques-during-a-talk/) (the handout); [PowerPoint Does Rocket Science](https://www.edwardtufte.com/notebook/powerpoint-does-rocket-science-and-better-techniques-for-technical-reports/).
- Don Norman, [In defense of PowerPoint](https://jnd.org/in-defense-of-powerpoint/).
- Amazon, [2017 letter to shareholders](https://www.aboutamazon.com/news/company-news/2017-letter-to-shareholders).
- DocSend: [TechCrunch, 2015](https://techcrunch.com/2015/06/08/lessons-from-a-study-of-perfect-pitch-decks-vcs-spend-an-average-of-3-minutes-44-seconds-on-them) (secondary); [DocSend pitch deck research](https://www.dropbox.com/resources/docsend-pitch-deck-research).
- WCAG 2.1 [SC 1.4.3](https://www.w3.org/WAI/WCAG21/Understanding/contrast-minimum) and SC 1.4.11; [the 8H rule](https://presentationguild.org/how-big-big-enough-the-8h-rule-reveals-all/).

## 9. Not verified

- Khosla is not on record, in anything found, for "twenty words", "three statements", or a ban on
  page numbers and captions. The method takes those from its first reader, which was sufficient
  authority there; a project elsewhere takes them as house rules.
- No study isolates words per slide while holding graphics and headline form constant, and the two
  experiments behind the table used recorded narration, not a live speaker.
- A published deck had not been seen in the Slides runtime itself when this method was written:
  its files were byte for byte what the builder writes, and Chrome laid them out as the estimate
  predicted.
- The commodore's link was probed on one private slide, opened by its owner (renders S5): not in the
  deck's PDF or PPTX export, and not clicked by another viewer. Its limits of six blocks and three
  lines are house rules with no study behind them, and the first real sent deck (S7) is the first
  reader to test them.
- The glyph-width accuracy figures (the 300 random lines) were measured on the first project's face
  only. A new face needs `pitch calibrate glyphs` and then `pitch calibrate render`; the suite's own
  face agreed on its five slides, which is a check of those slides, not of the face at large
  (section 5, "The fit estimate").
