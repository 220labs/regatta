# pitch.json: every parameter

*Every value that differs between projects, with its meaning, its default and a neutral example;
then the sidecar each document's publishes leave beside it, and a pytest template for a project whose
check is pytest. `pitch` reads one JSON file, `pitch.json`, found at or above the folder being
checked or named with `--config`. Anything left out takes the default in sextant's `bin/pitchlib.py`
(`DEFAULTS`). Why each rule is what it is: [method.md](method.md), beside this file.*

A config may start with `"extends": "<path to another config>"`, relative to itself: the other one
loads first and this one overrides it, dicts merged key by key, lists replaced whole. The failing
fixtures use it to change one setting each.

The worked example is sextant's `tests/fixtures/pitch/pitch.json`, with a passing document, its
renders and its sidecar in `tests/fixtures/pitch/passing/`; beside it, `tests/fixtures/pitch/review/`
holds an invented captain review with its own config, its generated page, its sidecar, and both decks
built from one fence; `plan/`, `pilot/` and `spike/` hold plan-first reviews, each with a config that
sets `review.plan_from`. A config `pitch` cannot read as written
(a `publish` value outside its set, a glyph table measuring another face) stops the check with
exit 2, never a finding.

## 1. `admiral`: the spoken render's rules

| Key | Default | Meaning | Neutral example |
| --- | --- | --- | --- |
| `max_words` | `25` | words on screen per slide, notes excluded; the refusal | `25` |
| `target_words` | `20` | the aim; advisory, no check reads it | `20` |
| `max_statements` | `3` | text blocks besides the title (`p`, `li`, `h3`, `blockquote`) | `3` |
| `max_lines` | `2` | lines a title or statement may run to | `2` |
| `min_font_px` | `60` | the smallest type any block may render at, in px on a 1080 px canvas | `60` |
| `max_slides` | `12` | slides in one admiral deck | `12` |
| `letter_spacing_px` | `[-8, 0]` | the range a title or statement may set | `[-8, 0]` |
| `text_contrast` | `4.5` | WCAG ratio for text | `4.5` |
| `large_text_contrast` | `3.0` | the ratio for text at `large_text_px` and above | `3.0` |
| `large_text_px` | `44` | where "large" starts (the Slides type's threshold) | `44` |
| `mark_contrast` | `3.0` | the ratio a painted mark needs against what it sits on | `3.0` |
| `headline_exempt` | `{}` | `"<document stem>/<slide id>": "<reason, four words or more>"`: slides whose title may name rather than assert | `{"spring-plan-2026-03-01/cover": "a cover names the deck it opens"}` |
| `extra_verbs` | `[]` | base-form verbs added to the title heuristic's lexicon, when a true message fails for want of its verb; each counts with its -s and past forms. The lexicon's plan verbs (`approve`, `open`, `book`, …) count in their base form alone, so a sentence that needs one's -s form (`The board approves …`) names it here | `["paint", "approve"]` |
| `dangling_words` | `["a", "an", "the", "of", "to", "in", "on", "at", "by", "for", "and", "or", "with"]` | words a wrapped line may not end on | as default |

## 2. `runtime`: the source deck format's numbers

These came from the former Slides runtime and remain the checked source format: canvas and margins
hold the fit estimate, and note/element caps bound source complexity. The spacesheep HTML shell
scales the whole canvas, without the old runtime's box-by-box shrink-to-fit. Change the source
format and estimate together, deliberately; publishing to spacesheep does not require a Slides service.

| Key | Default | Meaning |
| --- | --- | --- |
| `canvas_px` | `[1920, 1080]` | the slide canvas |
| `margin_px` | `128` | the standard margin; the section's padding may not be smaller. 1664 × 824 inside |
| `max_note_chars` | `4000` | one `<aside>` |
| `max_elements` | `200` | elements a slide, notes excluded |
| `shrink_floor` | `0.6` | how far an over-full box shrinks its text; used in the message only |

## 3. `palette`

| Key | Default | Meaning | Neutral example |
| --- | --- | --- | --- |
| `allowed` | `[]` | every hex colour an admiral slide may use: the brand's tokens plus any tints the decks add. Empty means every colour fails, on purpose | `["#1F2430", "#5A6170", "#2F6FDB", "#FFFFFF", "#F6F7F9", "#C9CED8"]` |

## 4. `face`: the type face and its measured widths

| Key | Default | Meaning | Neutral example |
| --- | --- | --- | --- |
| `family` | `""` | the face the slides name first in their stack; the glyph table must describe this family | `"Source Sans 3"` |
| `stack` | `"Arial, sans-serif"` | the fallbacks after it | `"Arial, sans-serif"` |
| `href` | `""` | its Google Fonts css2 link, for `deck.json` and the calibrator | `"https://fonts.googleapis.com/css2?family=Source+Sans+3:wght@400;600;700;800&display=swap"` |
| `weights` | `[400, 600, 700, 800]` | the weights to measure | as default |
| `glyphs` | `""` | the glyph table `pitch calibrate glyphs` writes, relative to the config. Empty: the estimate uses `fallback_em`. Named but absent, or measuring another family: the check stops (exit 2) until it is measured | `"glyphs-source-sans-3.json"` |
| `fallback_em` | `0.6` | width of one character, in em, for a face not measured (the Slides type's figure; it over-wraps) | `0.6` |
| `wrap_margin` | `0.005` | the estimate wraps in a box this much narrower than the real one, for kerning | `0.005` |

The glyph table's shape: `{"family": "<name>", "chars": "<every character measured>", "widths":
{"400": [<thousandths of an em, one per character>], "700": […]}}`. It is never written by hand:
run `pitch calibrate glyphs <docs-root>` (headless Chrome and the network; `CHROME` names the browser
when it is not at the macOS default), then `pitch calibrate render <docs-root>` to see the estimate
agree with Chrome slide by slide (exit 1 on a line-count difference; `--shots DIR` writes a PNG per
slide). Neither is part of any check.

## 5. `captain`: the read render

| Key | Default | Meaning | Neutral example |
| --- | --- | --- | --- |
| `min_font_px` | `16` | the floor for a memo page and a single-file deck | `16` |
| `allowed_load_hosts` | `["https://cdnjs.cloudflare.com/", "https://fonts.googleapis.com/", "https://fonts.gstatic.com/"]` | the project's resource policy: URL prefixes a memo may load scripts, styles and media from; retained for reproducible, bounded page dependencies on spacesheep. `publish.asset_host` joins them when set | as default |

## 6. `furniture`: page numbers and captions

| Key | Default | Meaning |
| --- | --- | --- |
| `caption_floor_px` | `40` | text below this size, or positioned absolutely, counts as furniture |
| `caption_min_slides` | `3` | a furniture line on this many slides of one deck is a running caption |
| `caption_max_chars` | `120` | longer furniture text is not treated as a caption |

## 7. `naming`: how renders pair with their document

| Key | Default | Meaning | Neutral example |
| --- | --- | --- | --- |
| `documents_glob` | `"*.md"` | the source documents, relative to the root | `"*.md"` |
| `admiral_suffix` | `"-admiral-deck"` | `<stem><suffix>/project/` is the admiral render | as default |
| `commodore_suffix` | `"-commodore-deck"` | `<stem><suffix>/project/` is the commodore render | as default |
| `folder_deck_suffixes` | `["-deck", "-admiral-deck", "-commodore-deck"]` | every folder-deck suffix; the furniture and index rules bind all of them. The admiral's and the commodore's suffixes are read as members whether the list names them or not, so a list written before the commodore never leaves its deck unseen | as default |
| `memo_suffix` | `"-memo.html"` | the captain page | as default |
| `single_deck_suffix` | `"-deck.html"` | the older single-file deck | as default |
| `content_file` | `"slides.json"` | the export's content file, in `<stem><admiral_suffix>/`; a document's deck fence replaces it, and the two together are refused | as default |
| `deck_index_version` | `4` | the `v` a Slides `deck.json` must carry | `4` |
| `sidecar_suffix` | `".pitch.json"` | `<stem><suffix>` beside the document is its sidecar (section 12) | as default |
| `deck_fence` | `"deck"` | the info word of the fence at the document's end that holds both decks' slides | as default |

## 8. `claims`: what every render must and must not say

| Key | Default | Meaning | Neutral example |
| --- | --- | --- | --- |
| `must_appear` | `{}` | `"<document stem>": [phrases]` that the document and every render but a deck with its own list (the admiral's, the commodore's) carry, matched on normalised text (tags, backticks and case dropped). The figures that were wrong once and had to be corrected in two places | `{"spring-plan-2026-03-01": ["$18K", "12 weeks"]}` |
| `admiral_must_appear` | `{}` | the same for the admiral render: the few claims that must survive simplification | `{"spring-plan-2026-03-01": ["$18K"]}` |
| `commodore_must_appear` | `{}` | the same for the commodore render, which `must_appear` no longer binds: the sent deck's own list, usually between the admiral's and the page's. On a rich sent slide (SVG, image or callout), only parsed visible text counts (omitting notes, attributes, SVG titles and descriptions), with HTML parsed once | `{"spring-plan-2026-03-01": ["$18K", "12 weeks"]}` |
| `retired` | `[]` | `[[phrase, why]]`: corrected claims that must not come back in any file the scan reads, matched under browser-style entities, literal (terminated-only) entities and parsed HTML runs across long tags with no visible-only filter (a tag inside a `<script>` is still read only up to 120 characters). When a decision retires a claim, retire its pinned phrase in the same change. Empty, it is a `claims.retired` finding only where `require_retired` is `true` | `[["opens every evening", "it opens three evenings a week"]]` |
| `retired_scan` | `["**/*.md", "**/*.html"]` | globs, relative to the root, that the retired check reads; one may climb out of it (`../notes/*.md`); `pitch check <document>` reads what it finds there, and any file under the root whose top-level name is no document's stem followed by `-`, `.` or `_`, as the root's check does. A scan that reads no file while `retired` holds claims is a `claims.retired` finding | as default |
| `require_pins` | `true` | a render whose document has no entry is a finding, rather than a render nothing compares | `true` |
| `require_retired` | `false` | opt-in: `true` makes an empty `retired` a finding, a guard that keeps nothing out; it turns on nothing else. This and `require_pins` take `true` or `false` only: anything else exits 2 | `true` |

## 9. `builder`

| Key | Default | Meaning | Neutral example |
| --- | --- | --- | --- |
| `require_content_file` | `true` | a deck with neither a fence nor a content file is a finding (nothing generates its slides). `false` lets a hand-kept one pass, never a sent deck holding a `key` or a `visual`, which only a fence draws | `true` |
| `extra_interpreters` | `[]` | other Pythons the builder's `--check` must also pass under, when people run it by hand with an older one; skipped where absent | `["/usr/bin/python3"]` |

## 10. `layout`: the builder's look

None of these is a rule; the rules above hold whatever they produce. Colours must be in the palette. On the
generated page of a plan-first captain review, `captain.contrast` holds `ink`, `muted` and `accent` on `paper`, and
`ink` on `raised`, at 4.5:1 (section 14 for the dark set).

| Key | Default | Meaning |
| --- | --- | --- |
| `ink`, `muted`, `accent`, `paper`, `raised` | black, grey, blue, white, light grey | text, secondary text and outlines, dots and bars, the background of even and odd slides |
| `head_px`, `cover_head_px` | `104`, `150` | title size on content slides and on the cover. A plan's step as a title runs long: at 104 px a 56-character title (`The desk volunteers run four pilot Saturdays to 25 April`) takes three lines, past the two-line limit, and `pitch build` refuses it; shorten the title first, and where a plan's titles are long as a set, lower `head_px` to about `84`, which sets it on two (renders-plan probe 17). Never below the smallest type (`min_font_px`) |
| `statement_px`, `lone_statement_px`, `cover_statement_px` | `68`, `76`, `60` | statement size; one statement alone gets more |
| `leading` | `1.25` | statement line-height |
| `text_w`, `head_w` | `1500`, `1560` | statement and title widths, px |
| `head_letter_spacing_px`, `statement_letter_spacing_px` | `-5`, `-1` | tracking |
| `head_gap_px`, `row_gap_px` | `72`, `48` | space under the title, and between statements |
| `transition` | `"fade"` | the slide's `data-transition` |
| `commodore` | `{"head_px": 88, "cover_head_px": 120, "statement_px": 52, "cover_statement_px": 48, "detail_px": 40, "link_px": 40, "head_letter_spacing_px": -4, "head_gap_px": 56, "row_gap_px": 32}` | the commodore's sizes and gaps; a value under `commodore.min_font_px` makes the builder refuse every slide it touches. Its widths, leading and colours are the admiral's above |
| `commodore`, on a slide with a `key` or a `visual` | `{"visual_statement_px": 44, "key_px": 44, "side_w": 820, "visual_gap_px": 64, "visual_h": 560, "label_px": 32, "value_px": 72, "tint": "", "quiet": "", "screen": "", "screen_ink": ""}` | a statement's size beside or above a visual, and the callout's; the width of a visual beside the text and the gap between them; a visual's tallest height (it takes less where the slide leaves less, and is refused under 120 px); a drawn visual's labels and a `stats` tile's value; the ground of a callout, a tile, a flow's box, a table's highlighted row and a picked option, a palette colour (empty, or the slide's own ground: the other of `paper` and `raised`; set it where those two are one colour); the colour of an arrow, a table's rules, a timeline's line, a card's edge, a screen's dots and title rule and every bar not highlighted (empty: `muted`), which needs 3:1 on the slide; a screen's ground (empty: `ink`) and its text (empty: `paper`), palette colours that need the text's contrast between them |

## 11. `publish`: how the renders reach a reader

Spacesheep is the one publish road: `pitch publish <document.md> [--render captain|commodore|admiral|all]`.
`--dry-run` prints the deploy commands, without a deploy or sidecar change. The command runs the CLI
from the document's git checkout root. Pitch loads its `.env` `SPACESHEEP_KEY` into the child
environment unless the caller already supplied that variable; credentials are never printed.
Each temporary directory contains
only the render's `index.html` and is removed afterwards. The captain goes first, then the commodore,
then the admiral. First publish the captain separately and link its URL in the commodore's closing
slide. Each deck is one HTML page; its source folders remain the checked build format. HTML and
Print / Save PDF replace the former Slides artifact's native `.pptx` download; editable PPTX needs
a separately requested conversion. Configured webfonts may still load over HTTPS.

Publication uses keel's shared registry and guarded-document policy; that peer must be available.
Protected documents, including those with authorized Team grants, are refused before any CLI call:
this publisher does not support the verified Team lifecycle. Deck font resources come from
`deck.json`'s `faces`, with Google Fonts css2 stylesheets supported and Slides-only `src` paths
refused; a configured `face.href` still loads as well. Local resource checks include `srcset` on
both `img` and `source`, `input` `src`, plus `href` and `xlink:href` on SVG `image`, `use` and
`feImage`. An inline SVG fragment such as `#mark` needs no external file and passes. `object` data, `embed` and `track`
sources and CSS `image-set` string candidates are also checked for local files. CSS comments
are ignored when extracting resource URLs.
SVG presentation attributes (filters, clipping, masks, paints, markers, cursors and colour profiles)
use the same local URL check; internal `url(#id)` fragments pass. Nonempty iframe `srcdoc` pages
are refused, so inline their contents into the parent page first; empty placeholders still pass.
A duplicate attribute, or a CSS escape outside a string in a style or SVG presentation value,
refuses too: a browser reads the first value and decodes escaped names, which the check does not.
Each style attribute and `<style>` body is read on its own, left to right, as CSS tokenizes it;
an unclosed `url(` still counts as a load, as do a table's `background` and a link's `imagesrcset`.
The preflight is a best-effort reader, not a browser: it catches the loads a render or a careful
hand edit makes, and a miss costs a broken image on a private page, never an upload.
Nonempty inline `type="module"` scripts are refused: the publisher does not resolve or stage their
dependency graphs. Bundle them into a classic inline script first. This conservative requirement
also applies to modules without imports; empty module placeholders need no dependency files.

The keys below supply brand and asset inputs. Only `asset_host` changes a check's verdict. Every key
is optional; none selects another publishing service.

| Key | Default | Meaning | Neutral example |
| --- | --- | --- | --- |
| `design_system` | `""` | a design-system reference's https URL (an older Artifact may still supply tokens); its tokens win over `brand`, and no render is published there | `"https://example.com/design-system"` |
| `brand` | `""` | the brand doc, relative to the config: ink, paper, accent, muted, the faces, the wordmark | `"docs/brand-2026-01-05.md"` |
| `images` | `"none"` | the image route: `none` (the wordmark and drawn figures only), `design` (the Design artifact type), `agy` (an image CLI on the project's own login), `flow` (an image model in a browser, a person present), `imagen` (a paid image API, real money per image) | `"design"` |
| `asset_host` | `""` | a host name alone, no scheme or path: a memo may also load from `https://<host>/`, for the project's own HTTPS assets, and a sent deck's `image` visual must come from it (empty: every image is refused). Publish refuses local resource paths; inline SVG needs no host | `"assets.example.com"` |

## 12. The sidecar: where each render was published

The sidecar `<stem>.pitch.json`, beside the document and committed with it, carries a separate
spacesheep space id, URL and source version per render. Every republish passes `--space <id>` and
`--base <base_sha>`, including from another session or
checkout; a first publish uses `--new --visibility private`. The CLI's folder manifest is disabled
with `--no-manifest`, so the sidecar alone selects the destination. `pitch publish` saves each
successful deploy before starting another render; `pitch check` holds its shape (`sidecar.shape`).
Live publishes hold a per-sidecar lock from checking and loading through deploying and recording.
An overlapping invocation refuses immediately; retry it after the active publisher exits. The
reusable lock file lives in the checkout's git dir (`pitch-locks/<sidecar path>.lock`, per
worktree), out of reach of a hook that commits every file; it is not removed on release, so its inode
continues to coordinate other processes. Successful saves use unique temporary files and atomic
replacement. A dry run neither creates a lock file nor saves the sidecar.

```json
{"document": "spring-plan-2026-03-01.md",
 "published": {
   "memo": {"provider": "spacesheep", "space": "space-memo-001", "url": "https://example.com/pages/memo",
            "first_published": "2026-03-02", "base_sha": "0123456789abcdef"},
   "commodore_deck": {"provider": "spacesheep", "space": "space-commodore-002", "url": "https://example.com/pages/sent-deck",
                      "first_published": "2026-03-03", "base_sha": "123456789abcdef0"},
   "admiral_deck": {"provider": "spacesheep", "space": "space-admiral-003", "url": "https://example.com/pages/spoken-deck",
                    "first_published": "2026-03-03", "base_sha": "23456789abcdef01", "slides": 9}},
 "assets": {"cover.png": "https://…"},
 "images": [{"file": "cover.png", "route": "design", "prompt": "…"}]}
```

| Key | Required | Holds |
| --- | --- | --- |
| `document` | no | the document's file name; when present it must be the one the sidecar sits beside |
| `published` | yes, one render or more | one entry per published render, keyed by the render: `memo` (the captain page), `commodore_deck` or `admiral_deck` |
| `published.<render>.provider` | written by the publisher | `"spacesheep"`; when present it must have that value |
| `published.<render>.space` | yes, for spacesheep | the space id from the CLI's `uuid`, `id` or `space_id`; text containing letters, digits, `_` or `-`, beginning with a letter or digit, at most 128 characters. No two renders may share it |
| `published.<render>.url` | yes | the space's https URL, the one every later publish updates |
| `published.<render>.base_sha` | for updates | the source version, 12–64 hex characters: the deploy response's `sha`, or after a merge its `merged.base_sha` (falling back to the base explicitly sent). Never the merged result's `sha`, since local sources lack its server changes |
| `published.<render>.first_published` | yes | the date of the first publish, `YYYY-MM-DD` |
| `published.<render>.type_url` | legacy decks only | the old Artifact type's https URL; never required for a spacesheep deck |
| `published.<render>.previous_artifact` | no | the complete old entry kept when an explicit publish moves that render to spacesheep; no remote Artifact is edited or deleted |
| `assets` | no | `{"<file>": "<url>"}`: HTTPS asset URLs; old `/_blob/<id>` records still validate, but must be replaced with portable resources before publishing |
| `images` | no | `[{"file", "route", "prompt"}]`: each generated image, its route (any `publish.images` route but `none`) and its prompt |

An old entry without `space` or `provider` keeps the Artifact shape: URL and first-publish date,
and `type_url` for a deck. Checks accept it and print a republish note on stderr, preserving JSON
stdout and every original byte on disk. Nothing rewrites a published Artifact; only an explicit
`pitch publish` creates its replacement on spacesheep and archives its old entry. No automatic
retry creates another space when a pinned space is missing or a deploy result cannot be read.

Older spacesheep records without `base_sha` still validate, but publishing an update refuses until
the version these local files were built on is recorded. Never substitute the current live version
without establishing that it matches the files. If a successful deploy returns no usable source
version, the publisher saves the space link and stops; later updates refuse until its base is
recovered. This prevents a retry from creating another space or overwriting unseen server changes.

Any other key, at the top or inside a render's entry (`file`, `folder`, `slides`, or a note
saying which working copy published it), is a free-form note and passes. `sidecar.shape` fires on a
sidecar that is not JSON, lacks a required key, names a render key it does not know, holds a URL that
is not https or a date that is not one, or sits beside no document (the document renamed and its
sidecar left behind: the root's finding, not a document's). `sidecar.stale` fires on one that records a
render that is gone: the page deleted, a deck folder removed. Every string in a sidecar also counts as a
place a commodore link's URL may be named (`commodore.links`): the page's own URL, once published. A folder deck that is not the admiral and
the older single-file deck have no key: the skill does not publish them.

## 13. A pytest template, for a project whose check is pytest

`pitch check` is the check; a project whose check is `pytest` runs it through one test per rule id,
so a finding fails the case that names its rule. Save as `tests/test_pitch.py`, point `ROOT` at the
docs root (where `pitch.json` is, or above it), and set `PITCH` when the module is not at the path
shown:

```python
# pitch's check as pytest cases, one per rule id (sextant's skills/pitch/config.md, section 13).
import json, os, subprocess, sys, pytest
from pathlib import Path
PITCH = Path(os.environ.get("PITCH", Path.home() / "projects/regatta/modules/sextant/bin/pitch"))
ROOT = Path(__file__).resolve().parents[1] / "docs"     # the docs root: its documents and their renders
sys.path.insert(0, str(PITCH.parent)); sys.dont_write_bytecode = True   # no __pycache__ in the module
from pitchlib import RULES  # noqa: E402

@pytest.fixture(scope="module")
def findings():
    r = subprocess.run([sys.executable, str(PITCH), "check", str(ROOT), "--json"], capture_output=True, text=True)
    assert r.returncode in (0, 1), r.stderr     # 2: the check could not run, which is no pass
    return json.loads(r.stdout)

@pytest.mark.parametrize("rule", RULES)
def test_rule(findings, rule):
    assert not [f["message"] for f in findings if f["rule"] == rule]
```

Exit 2 (no config, a render it cannot parse) fails every case at the fixture, never passes one. The
rule ids come from the library, so a rule added there is a case here at the next run.

## 14. `memo`: the generated page's dark colours

`pitch memo` takes the page's light colours from `layout` (`ink`, `muted`, `accent`, `paper`,
`raised`) and its face from `face`; these are the dark set, written under both dark selectors the page
contract asks for.

| Key | Default | Meaning |
| --- | --- | --- |
| `dark` | `{"ink": "#F2F2F2", "muted": "#B4B4B4", "accent": "#8AB4F8", "paper": "#151515", "raised": "#232323"}` | the five tokens in the dark theme |

## 15. `commodore`: the sent deck's rules

The deck that is sent and read alone ([method.md](method.md), sections 1 and 2) is held to every
admiral rule under a `commodore.*` rule id, with these limits instead. Its palette, face, contrast,
runtime and title lexicon are the admiral's; its sizes are `layout.commodore`.

| Key | Default | Meaning | Neutral example |
| --- | --- | --- | --- |
| `max_words` | `50` | words on screen per slide, link text counted, notes excluded | `50` |
| `max_statements` | `6` | text blocks besides the title: statements, `detail` lines, `links`, a `key` and a caption | `6` |
| `max_lines` | `3` | lines a title or block may run to | `3` |
| `min_font_px` | `40` | the smallest type any block may render at; the caption floor, so no body line is furniture | `40` |
| `max_slides` | `12` | slides in one commodore deck, the `"admiral": false` ones included | `12` |
| `max_label_words` | `60` | words in a drawn visual's labels, a tile's value and a table's cells included, counted apart from `max_words` | `60` |
| `label_px` | `28` | the smallest a drawn label may be; `layout.commodore.label_px` is the size the builder sets, and a figure's label is measured as it is drawn | `28` |
| `check_figure_palette` | `true` | `false` lets an author's own figure keep colours outside the palette (a brand's logo, a map); a drawn visual, and the label floor in both, are held as before | `false` |
| `link_prefixes` | `["https://"]` | what every link's URL must start with (`commodore.links`); each entry must itself start `https://`, so a project can narrow it to a host, never widen it to http | `["https://spacesheep.dev/"]` |

Not a parameter: each link's URL must also be in the document's body (the deck fence cut) or in its
sidecar. A link the document never names is a claim it cannot correct. No check counts visuals, so an
all-text sent deck builds and publishes as it is (a legacy `commodore.min_visual_share` key loads and
has no effect).

Bar evidence is an author contract, with no permissive switch. Use the complete table and fence in `SKILL.md`,
“Checked bars”: `visual` has `kind: "bars"`, `table`, `metric`, and 2 to 8 `rows` of `{label, value}`, where `value`
is an exact numeric string. Optional `highlight` names a selected label, `sort` is boolean (default true), `wide`
is boolean and `caption` is text. `unit`, `max` and row `text` are refused. Put the common unit in the metric;
all-zero series stay tables. The page's outer table reader supplies exact cells, never prose or `slides.json`.
Missing/ambiguous tables, ragged or duplicate rows, unsupported plain cells and mismatches fire
`commodore.evidence`; `method.md` section 5 gives each repair. Changing a table requires matching fence values and
a rebuild. Labels use `layout.commodore.label_px`; bars use `accent` for the highlight and `quiet` (or `muted`),
each at 3:1 on the slide even when its colour is otherwise a ground. The metric is shown at the label size.

## 16. `review`: the captain review's cutover to the plan first

| Key | Default | Meaning | Neutral example |
| --- | --- | --- | --- |
| `plan_from` | `"2026-12-01"` | the first title date held to the plan-first template (`plan.block`, `plan.dated`, `captain.contrast`, its five sections); an older review, or one whose title date does not read, keeps the older template's rules, and one holding `## The plan` is plan first at any date. The default is a date after the plan-first template landed, so no review written in the older template before then turns red. A value that is no `yyyy-mm-dd` date exits 2 | `"2027-01-01"` |

## What is deliberately not a parameter

- **The markup grammar** ([method.md](method.md) section 5): it is what the fit estimate models. Widening it
  without widening the estimate lets a slide past every later check.
- **The title heuristic's base lexicon and its rules**: extend with `extra_verbs`, never replace.
- **The contrast arithmetic**: WCAG 2.1's formula.
- **The page-number pattern**: what a page number looks like to a reader does not vary by brand.
