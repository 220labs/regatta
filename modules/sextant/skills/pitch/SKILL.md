---
name: pitch
description: 'Render one Markdown document — a proposal, a strategy, a captain review — for the people it is for, from that one text: the captain page, read in full, generated from the document (`pitch memo`); the commodore deck, sent and read alone, and the admiral deck, spoken over, both built from the deck fence at the document''s end (`pitch build`); all held to the document by `pitch check` and published to spacesheep, the page first, a space per render kept in a sidecar. Use for "make a memo of this", "turn this into a deck", "send them the deck", "pitch this to <reader>", or when a document changed and its renders must follow.'
argument-hint: <document.md> [captain|admiral|commodore|all]
effort: high
allowed-tools: Bash(pitch:*), Bash(*sextant/*bin/pitch *), Bash(realpath *)
---

Pitch it: $ARGUMENTS

If this project has its own `/pitch` (`.claude/skills/pitch` or `.claude/commands/pitch.md`), run
that instead and stop here: the project's version wins.

The tool is `pitch`: on the Bash PATH while the sextant plugin is enabled. Where this skill is
linked in by hand, the link's own path leads elsewhere. Print the module's real folder,
`realpath "<base directory>/../.."` (resolved as the allow rule's own path is; where `realpath` is
missing, as before macOS 13, `(cd -P "<base directory>/../.." && pwd)`), and then, in calls of their
own, type the printed path followed by `/bin/pitch`, bare: no `python3`, `~`, `..`, `cd` or `$(…)`
before it, since an allow rule names that one spelling. No `bin/pitch` there means the skill was
copied, not linked: stop and say so. The method behind every rule
is [method.md](method.md), beside this file; every key of the project's `pitch.json` is in
[config.md](config.md). The renders reach a reader only through spacesheep, never as claude.ai
Artifacts. **The format limit:** spacesheep serves pages, so both decks are published as standalone
HTML with inline slides, styles and controls. The former Slides artifact's native `.pptx` download
is lost. A reader needing a file keeps the HTML (Save Page) or prints it to PDF; an editable PowerPoint
file needs a separate, explicitly requested conversion from the checked slide sources. This skill
promises no PPTX export. A configured webfont still needs its HTTPS font service.

**The one rule: one document, several renders, no prose typed twice.** The document is the truth;
the renders are views of it. A correction goes into the document first, then every render is
generated again in the same change, then `pitch check`. Never edit a render: the page is written by
`pitch memo` and the slides by `pitch build`, and `pitch check` refuses a render that differs from
what they write.

The argument after the document picks the renders: `captain` the page, `admiral` the spoken deck,
`commodore` the sent deck (with the page, which it links), `all` every one (the default).

## 1. The document first

- Read the document whole, and the project's `AGENTS.md` / `CLAUDE.md` for a rule about its
  readers. Name the reader in one line: who, what they decide, what they already know.
- The reader's test, sentence by sentence: could this reader repeat it to their own boss or
  investor? Plain words, a concrete thing at the end of each item, every number kept. Jargon a reader
  would have to look up is rewritten in the document, not softened in a render.
- The first thing the reader meets answers their question. If the document opens with background,
  move the answer up in the document; the renders follow its order.
- **Fact-check it before any render.** Spawn the project's strictest reviewer (`reviewer-high`, else
  `reviewer`, else a fresh agent told to verify and never to edit) on the document alone: every number
  against where it came from, every claim about a product, a person or a date against its ground
  truth. Fix the document from its findings. Every render inherits the document's errors, so this is
  the one fact-check.

## 2. Which render, for which occasion

| The occasion | The render | What the reader gets |
| --- | --- | --- |
| a reader alone: sent, linked, handed over | **captain**: the page, read in full | the whole document, the answer and the plan on its first screen |
| a reader who asks for something short, or for the deck, reading it alone | **commodore**: the sent deck, re-cut to the plan, about fifty words a slide, with links | the plan slide by slide, its last slide linking the captain page |
| a room that can read first | **captain**, read in silence at the start, then **admiral** | the page in every hand for the first minutes, then the talk |
| a room, someone speaking | **admiral**: the deck, about twenty words a slide, walking the plan | the deck on the screen and the captain page in every hand |

The captain page is the default: a reader alone gets it unless they ask for something shorter. Offer
a room the silent read whenever the meeting allows a few minutes for it. The admiral deck is never
sent alone: without its speaker it says too little, and the page is what makes it honest (method.md,
section 1). When a reader asks for something short or for "the deck" to read by themselves, send the
commodore, re-cut to the plan (renders-plan D2-C: its slides are the plan's parts, written by hand from
the document, never a pitch of the options), and its link to the page. A deck of a document with a plan
shows the plan's total, the first step's date, the date to answer by and the date we will know by on
screen; `plan.carried` holds both decks to it. Formats accumulate (method.md, section 1, "Formats
accumulate"): an older commodore deck still builds and checks, and is re-cut when its document gets a
plan.

## 3. The brand

The renders take their look from the project's `pitch.json`, never from a page typed by hand: the
deck's colours from `layout` and `palette`, its face from `face`; the page's light colours from
`layout`, its dark ones from `memo.dark`. Where they come from, the first that exists:

1. a design-system reference named in `publish.design_system` (an older Artifact URL may be a source): read its README and tokens, and put
   them into `pitch.json`;
2. the brand doc in `publish.brand`, else the newest `docs/brand-<date>.md`: the tokens read from
   the project's live site (ink, paper, accent, muted, light and dark), the faces, the wordmark;
3. neither: say so in one line and ask whether to read the live site into a `docs/brand-<date>.md`
   first (an unattended run writes it and says so). Never invent a brand for a client.

A new face is measured once, by hand, with Chrome: `pitch calibrate glyphs`, then `pitch calibrate
render` on the deck (method.md, section 5, "The calibrator").

## 4. Build the renders, never type them

- **The captain page:** `pitch memo <document.md>` writes `<stem>-memo.html` beside the document. A
  lone local SVG image line in the doc's figure folder (`![alt](<stem>/x.svg)`) becomes a captioned
  figure, and a Mermaid fence too where keel can draw it. A block it cannot place (raw HTML, a remote or
  non-SVG image, an image mixed with prose or in a heading or table, a diagram keel cannot draw, indented
  code) is listed by line and nothing is written: rewrite that block in the document. A page someone
  wrote by hand is overwritten only with `--replace`, once its words are all in the document.
- **The decks:** their words go into one ```` ```deck ```` fence at the document's end (in a captain review after the decisions, behind a `---` rule and above
  the open-feedback line, as `/captain`'s template has it), a JSON list
  with one object per slide (`id`, `headline` stating the message, at most three `statements`, the
  `note` the speaker says, optionally a `graphic`); the builder's comment in `bin/pitchlib.py` gives
  every key. `pitch build <document.md>` writes the admiral's slides, and on its first run the deck
  folder and a `deck.json`; it refuses the whole deck, nothing written, when one slide breaks a rule,
  and says which. Fix the fence, never a slide file. Every number a slide or its note shows must be
  in the document's body: the fence itself does not count.
- **The commodore** is the same fence with a detail layer, five keys the admiral never shows: `key`
  and `visual` (next item), `detail` (lines for the reader alone), `links` (`{"text", "url"}`, each https and each URL also in
  the document's body or its sidecar) and `"admiral": false` on a slide only the sent deck carries.
  Its last slide links the captain page by the URL the sidecar records. `pitch build <document.md>
  --deck commodore` writes it the first time; after that a plain `pitch build` rebuilds both decks.
  Where every slide is `"admiral": false`, a plain build writes the sent deck from the start.
  Fifty words a slide, six blocks, three lines a block, nothing under 40 px: when a slide will not
  fit, the detail belongs on the page, and the link takes the reader there. A text-only sent deck
  builds and publishes as it is; no check counts visuals. A `bars` visual repeats exact cells of one body table
  (the example below); `commodore.evidence` refuses missing, ambiguous or mismatched evidence before any deck is written or
  any render published. When slides are added or dropped, `pitch build` merges
  `deck.json`'s order while keeping your hand order and metadata (delete a dropped slide's file first;
  the build names it); if an existing `deck.json` is torn
  or malformed, `pitch build` refuses before writing anything (`deck.index`) — fix or delete
  `deck.json` and rebuild.
- **A visual where it helps the reader.** Decide slide by slide. A slide may take a `key`, its point (14 words
  at most) in a tinted callout, and one `visual`: an image from the project's asset host, an SVG figure of the document's own, or a drawing: tiles of big
  numbers, checked bars, a table, a timeline, options side by side, a flow or a recorded screen. A visual earns its
  place when words alone fall short: a structure or a path, a comparison, where something sits, the product's
  real screen. Leave it out when it repeats the slide's lines, decorates a short list, or shows two or three
  dates or numbers a line already gives. Two slides that say the same thing become one. Text alone is fine.
  - The image: `"visual": {"kind": "image", "url": "https://<publish.asset_host>/…", "alt": "what it shows"}`,
    with an optional `caption` (its scope, its source, or that it is a sample; a
    source's URL goes in `links`) and `"wide": true`. It is cropped
    to its frame, beside the text; `wide`, or a slide with no text, sets it full width; a cover's sits beside
    its title, which then has 780 px: keep it to a few short words. Refused (`commodore.image`)? Put the file on that host by https and write a space or a quote in
    the URL as its % code. Refused for room? Cut the text or split the slide.
  - The figure: `"visual": {"kind": "figure", "src": "<stem>/flow.svg", "alt": "what it shows"}`, an SVG file the captain
    page shows too, by an image line of its own (`![…](<stem>/flow.svg)`, a blank line above and below). It is drawn into the slide in its own shape, beside
    the text or a cover's title; `wide`, or a slide with no text, gives it the full width (a cover never does: 820 px at most); an optional `caption`. Draw it with plain shapes,
    groups, arrowheads and gradients in the palette's hex colours. Give each label one `<text>` with one `x` and `y`, a
    `font-size` and a `fill`, straight on the canvas or in a plain group: a `<tspan>` may colour or embolden a word, never
    move it. Write one complete number with its unit in one label (`$4M`), and a `<text>` of its own for each separate line.
    `commodore.figure` names the file, the element and the rewrite. An export that carries a stylesheet, a mask or a scaled group is refused: redraw it, or leave the figure to
    the page. A label is at least 28 px as drawn, so a wide drawing beside the text needs larger type or, off the cover, `"wide": true`. A line drawn as a `<path>` takes `fill="none"`.
    Edit the file and both renders are out of date: rebuild. `pitch publish` holds it back as it does a recording.
  - The tiles: `"visual": {"kind": "stats", "tiles": [{"value": 40, "label": "minutes before"}, {"value": "12",
    "label": "minutes after", "key": true}], "arrow": true}`, with an optional `caption`. Two to four, full width under
    the text, never on a cover; `key` stresses one, and `arrow` points from the first of two to the second. Use them
    where the numbers are the slide's point, not to repeat a line. A value is one line and never breaks: refused as too
    wide, shorten it (`≈40 → ≈12` fits three tiles, not four) or use fewer tiles. A label takes three lines, and all the
    values and labels of a slide sixty words, beside the slide's fifty. Refused for height? Shorten the labels or cut the text above.
    Write a value as the document does: `2400` is not its `2,400`, so give that one as text. Write a date or the
    plan's total whole, in the value or in the label: `14` over `March` is read as no date, `$3.6` over `K` as no total.
  - The other drawings, full width under the text, each with an optional `caption`; an index counts from 0:
    - `{"kind": "table", "columns": ["Night", "Visits"], "rows": [["Saturday", 124], ["Thursday", "31"]], "highlight": 1}`:
      facts looked up across a row. Two to five columns, one to six rows, each row as many cells as columns, `""` for a
      gap; a cell is one line. A column of figures (`−5%`, `$3K`, `180 ms`, `5 days`, gaps aside) ends at its right edge; dates do not.
    - `{"kind": "timeline", "steps": [{"when": "9 February", "what": "The group decides"}, …], "now": 0}`: when things
      happen. Two to six steps, `when` on one line, `what` on three at most.
    - `{"kind": "options", "options": [{"name": "Open Thursdays", "lines": ["$2.4K", "5 fixers"], "pick": true}, …]}`:
      a choice. Two to four cards of up to four lines, one `pick` at most, which is marked Recommended.
    - `{"kind": "flow", "steps": [{"label": "Bring it", "body": "by 13:00"}, …], "highlight": 1}`: what leads to what.
      Two to four boxes, `body` optional. The one of these a cover takes, beside its title in 820 px, which holds two
      or three short steps.
    Refused as too wide or too tall? Shorten the text, drop a column or a step, or split the slide.
  - The screen: `"visual": {"kind": "screen", "title": "acme check", "from": "<stem>/check.txt", "range": [3, 9]}`, a
    terminal's window beside the text, or the full width with `"wide": true`; an optional `caption`. Use it to show what
    the product really printed. Record the run without colour into a `.txt` in the folder named after the document
    (`acme check > <stem>/check.txt`): UTF-8, a file of its own and no link. Show 1 to 12 of its lines, ten at the default
    height (about eight when `wide` under a line of text), and sixty words in all with the title's; `range` counts from 1. A few typed lines go in `"lines": ["$ acme check", "", "9 blocked"]` instead of `from`:
    never type output that no run printed. A line is never wrapped or cut: beside the text it holds about 37 characters, wide about 80. Edit
    the recording and the deck is out of date: rebuild. `commodore.figure` names a recording that is missing, linked or
    unreadable. `pitch publish` holds back a sent deck whose recording `keel/never-mirrored` lists.
  - Two neighbours in one tile, row, step or card (a value and the label under it, a cell and the next) are read as one
    number: `250` over `million rows` is 250M, over `K rows` 250K. Rows, cards, steps and a screen's lines are read apart.
    The document says that number, or those very words (`250 m of cable`), or holds the two as cells side by side in
    one body row of a table (two headings of a drawn table, in a heading row). An `M` is not an `m` in either, and a label that is a unit alone (`250` over `M`) takes the
    number or the row. The words and the row back that pair alone: a title, a note or a single label with
    `250 million` needs the document to say it.
  - A number in a key, a caption, a drawing or an alt must be in the document's body. An alt is not on the screen, so it
    pins no claim and states no plan date: say it in a line or the caption.
    A recording's lines are held to the body too, a plan's dates and sums whole (a shell's `$1` reads as money: show
    another line), and state no plan date: a typed line or the title does.
    So are a figure's labels: they are the slide's words, they state no plan date, and two that follow each other in the
    file are read as neighbours (`250`, then `million rows`). No check sees a label another shape covers, or letters drawn as paths: look at the slide.
  - A `graphic` shares a slide with neither.
- **The pins:** the claims that were wrong once and must never drift go into `pitch.json`'s
  `claims.must_appear` (the document and the page), `claims.admiral_must_appear` (the document and the
  spoken deck) and `claims.commodore_must_appear` (the document and the sent deck), keyed by the
  document's stem. A deck the fence of a document with a plan builds needs no entry: the plan's four
  anchors stand as its pins (`plan.carried`; for a document that is no captain review, only when all four
  read); add one only for a claim beyond them. A deck built from
  `slides.json` still owes its entry.
- `pitch check <document.md>` green before anything is published, every time.

**Checked bars.** Use a comparison where the pair matters. This complete example belongs in the document: the table
in its body, with a blank line above it, and the slide in its one deck fence. All counts here are invented.

| Route | Trips |
| --- | --- |
| North, East | 12 |
| North | 7 |

```deck
[
  {"id": "cover", "headline": "Routes have different trip counts", "statements": [], "admiral": false},
  {"id": "routes", "headline": "North, East has more trips", "statements": [], "admiral": false,
   "visual": {"kind": "bars", "table": "Route", "metric": "Trips",
              "rows": [{"label": "North, East", "value": "12"}, {"label": "North", "value": "7"}]}}
]
```

Name the first header and one later metric header exactly. Every line starts with `|` at column one and ends with `|`;
headers are distinct, rows equally wide, labels unique. Only outer tables count; comments, code, quotes and lists
supply none. Headers, labels and metric values are plain text: no markup, entities, escapes, controls or unusual
spaces. Case and punctuation matter. Keep values as strings of 0 to 999999999, optionally a dot and 1 to 3 decimal
digits; `12` differs from `12.0`. For `38%`, write `38` in both copies and `%` in its metric header.
A row no bar shows may hold any plain metric cell, `n/a` or an empty one included.
Select 2 to 8 rows; at least one value is positive. Zero has no bar; every nonzero bar is at least 4 px. Lengths run
from zero to the largest selected value. The metric is printed above them. Optional `highlight` names a selected
label, `sort` is true (largest first, the default) or false (fence order), `wide` gives the whole width, and `caption`
states scope. Otherwise bars stand beside text; a cover takes none. There is no `unit`, `max` or row `text` override.
For a missing or duplicate table, give one a unique first header; for a bad shape or cell, repair that table; for
“line 8 shows 7, fence says 12”, correct the row or bar and rebuild. A source edit or slide edit requires a rebuild.
Prose alone and `slides.json` cannot back bars. Never repair generated HTML. The method's evidence row lists the refusals.

## 5. Publish, the page first

The page goes first because the commodore links to it: its URL exists only once the page is
published.

`pitch publish` first applies the registry and guarded-document policy shared with keel. An
unreadable policy or missing keel peer refuses publication. Protected documents are refused,
including a confidential scope with an authorized Team: this publisher cannot verify the Team
publication lifecycle. Team publication is unavailable from `pitch publish`.

1. **Read the sidecar first**: `<stem>.pitch.json` beside the document (config.md, section 12).
   `published.<render>.space` is the stable spacesheep id; every republish passes it as `--space`,
   including from another worktree. `base_sha` records the render's source version and is passed as
   `--base` on updates, even in a new session. After a server merge it keeps `merged.base_sha`, not
   the merged version containing changes absent from the local render. A space record without a
   source version refuses updates until the version these files came from is recorded; never guess
   the live version. Each render has a space of its own. An old Artifact entry keeps
   its URL and gets a note to republish; never delete a published Artifact. An explicit publish to
   spacesheep records its old entry as `previous_artifact`.
2. **The captain page**: `pitch publish <document.md> --render captain --dry-run` first to inspect
   the deploy command, then `pitch publish <document.md> --render captain` when publishing is part
   of the task. It runs `spacesheep deploy <staging-dir> --title … --json --no-manifest` from the
   document's checkout root. Pitch passes that checkout's `.env` `SPACESHEEP_KEY` to the child;
   an explicit environment key takes precedence. Credentials never appear in the deploy command.
   The directory contains only `index.html`, never the source checkout. First publishes add `--new
   --visibility private`; updates add `--space <id>`. The sidecar is saved after each success with
   `provider: "spacesheep"`, `space`, `url` and `first_published`. CLI failures stop the pass; a missing
   space is never silently replaced. A response missing a source version saves the space link but
   stops further publishing until its base is recovered. The deploy counts with keel's and helm's daily publish log.
   A live publish locks the sidecar through checking, deployment and recording; an overlapping run
   refuses until it exits. The reusable lock file lives in the checkout's git dir (`pitch-locks/`),
   never beside the document, so a hook that adds every file never commits it.
3. **The commodore deck**, when wanted: put `published.memo.url` in the last slide's `links` in the
   fence, `pitch build <document.md> --deck commodore`, then `pitch check <document.md>`. Run
   `pitch publish <document.md> --render commodore`. It wraps the checked slides, in `deck.json`
   order, as one HTML page with navigation, readable speaker notes and print CSS, and saves
   `published.commodore_deck`. Publish the captain separately first when its URL does not exist yet.
4. **The admiral deck**: `pitch publish <document.md> --render admiral`, its own HTML page and
   `published.admiral_deck`. Once the page's URL is linked, `pitch publish <document.md>` publishes
   all existing renders in order: page, commodore, admiral. `--dry-run` never deploys or writes a
   sidecar, and its temporary stages are removed on return. Font stylesheets come from the deck
   index's validated Google Fonts declarations; Slides-only font asset paths are refused.
5. **Assets** (the wordmark, an image): use inline SVG or HTTPS URLs from the project's asset host,
   recorded in `assets` as `{"<file>": "<url>"}`. `publish.asset_host` permits that host in page checks;
   local resource paths, including `input` `src`, `img` and `source` `srcset` candidates and SVG
   `image`/`use`/`feImage` `href` or `xlink:href` values, plus `object`, `embed`, `track` and CSS `image-set` dependencies,
   are refused before
   deployment. SVG presentation attributes such as `filter` and `fill` join this check; internal
   `url(#id)` fragments pass. Inline nonempty iframe `srcdoc` contents in the parent page first.
   Nonempty inline module scripts must first be bundled into a classic inline script;
   the single-file publisher cannot resolve their dependency graphs. No Artifact asset upload is a publish road.
6. `pitch check <document.md>` again (it holds the sidecar's shape, and refuses one naming a render
   that is gone), then commit the document, its renders and its sidecar together.

## 6. Images

Only where one carries meaning: a cover, a section opener, a product in use. A deck with no images
and good structure is a fine deliverable. `publish.images` picks the route:

| `images` | How |
| --- | --- |
| `none` (default) | the wordmark and drawn figures only |
| `design` | the Design artifact type, for vector covers and openers; no model, no licence question |
| `agy` | an image-generating command-line agent on the project's own login, asked for the file, which comes back to disk |
| `flow` | an image model in a browser on the project's login, a person present |
| `imagen` | an image API on the project's billing account: real money, per image |

A sent deck's `image` visual takes its file from the project's asset host, never from git.

Whatever the route: export its file for inline use or the project's HTTPS asset host; its route and prompt are recorded in the
sidecar's `images`, and a generated image is never presented as a photograph of something real. A
route that is not set up says so in one line; the render goes on without the image.

## 7. Hand over, and keep it held

- `pitch renders <document.md> --links` prints the links as one line; it exits 1 when a render has
  no URL yet. Say once beside them: "New spaces are private until shared on spacesheep; save the HTML
  or use Print / Save PDF for a file. There is no native PPTX download." Name what was not verified: a layout at phone width you did
  not look at, an image route that was skipped.
- Wire the check where the project's own check runs, naming the module as config.md section 13 does,
  through `PITCH` with that section's home-folder default: in a shell check line, `"$PITCH" check
  <docs-root>` with `PITCH` defaulted the same way; a project whose check is pytest takes that
  section's template. Never one machine's absolute path, and never a bare `pitch`,
  which is on PATH only in a session's Bash.
- When the document changes later: correct the document, `pitch memo`, the fence, `pitch build` (both
  decks), `pitch check`, publish again to the sidecar's space ids, the page first, one commit.
