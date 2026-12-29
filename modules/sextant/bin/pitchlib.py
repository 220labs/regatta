"""pitch's library: the renders' rules, the checker that holds a docs root to them, and the builder
that writes the decks, in one place.

A document has renders: the captain page (`<stem>-memo.html`), read in full; the admiral deck
(`<stem>-admiral-deck/project/`), spoken: about twenty words a slide, at most three statements, no
type under 60 px, a title that states the message; and the commodore deck
(`<stem>-commodore-deck/project/`), sent and read alone: fifty words, six blocks, a 40 px floor, and
links (renders S6). The method (skills/pitch/method.md) gives every number and its source. Two things enforce the format: the builder (`pitch build`) refuses to write a slide that
breaks a rule, and the checker (`pitch check`) refuses one that arrived by any other route. Both are
this file, and neither keeps its own copy of a number: two copies of the rules drifting apart is the
stale-render trap in miniature (the method, section 6).

Everything that differs between adopters is a parameter in `pitch.json` (the config reference, skills/pitch/config.md): the
palette, the face and its measured glyph widths, the limits, the exemptions. The numbers below in
DEFAULTS are the method's own; an adopter overrides them knowingly.

Stdlib only, and Python 3.9, so it runs under a stock macOS `python3`. What the Slides runtime does
(its canvas, its margins, its element and note caps, its shrink-to-fit) is taken from that runtime's
own reference pages (`format.md`, `layout.md`, `styles.md`).

It sits in `bin/` beside `pitch`, not in `lib/`: a module's `lib/` counts as live code (the core's
classes.sh), and nothing runs this from a hook. The first four parts below were four files in the
export this came from (the rules, the checker, the builder, the calibrator); their order and their
comments are kept, so a change there reads as a change here. The fifth, the document (its deck
fence, its generated page, the captain review's shape), is this module's own.
"""
import base64
import copy
import datetime
import hashlib
import html
import html.entities
import json
import math
import os
import re
import subprocess
import sys
import unicodedata
import urllib.parse
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path

HERE = Path(__file__).resolve().parent


# ================================================================================================
# The rules
# ================================================================================================

# ------------------------------------------------------------------------------------------------
# The parameters
# ------------------------------------------------------------------------------------------------

DEFAULTS = {
    "admiral": {
        "max_words": 25,            # Khosla's undated SlideShare deck: "no more than 25"
        "target_words": 20,         # the five-second rule at 238 words a minute; advisory only
        "max_statements": 3,
        "max_lines": 2,             # per statement and per title: Doumont's visual limit
        "min_font_px": 60,          # Kawasaki's 30 pt, on a 1080 px canvas
        "max_slides": 12,           # Kawasaki's ten for twenty minutes, with slack
        "letter_spacing_px": [-8, 0],
        "text_contrast": 4.5,       # WCAG 2.1 SC 1.4.3
        "large_text_contrast": 3.0,
        "large_text_px": 44,        # the Slides type's threshold for "large", stricter than WCAG's 24 px
        "mark_contrast": 3.0,       # WCAG 2.1 SC 1.4.11, a painted mark that carries meaning
        "headline_exempt": {},      # "<document stem>/<slide id>": "the reason"
        "extra_verbs": [],          # base forms added to the title heuristic's lexicon
        "dangling_words": ["a", "an", "the", "of", "to", "in", "on", "at", "by", "for", "and", "or", "with"],
    },
    # The sent deck (renders S6): the admiral's rules under `commodore.*` ids, with these limits. Its
    # links are https, each URL also in the document's body or its sidecar.
    "commodore": {
        "max_words": 50,            # DocSend's sent decks (the method, section 1); link text counted
        "max_statements": 6,        # text blocks besides the title: statements, details, links, a key, a caption
        "max_lines": 3,
        "min_font_px": 40,          # the caption floor, so no body line reads as furniture
        "max_slides": 12,
        "link_prefixes": ["https://"],  # a link must start with one; narrow it to a host, never widen it
        # A drawn visual's labels are read at a glance, not as sentences: their own count and their own floor.
        "max_label_words": 60,
        "label_px": 28,
        "check_figure_palette": True,   # false lets an author's own figure keep its colours; a drawn visual never leaves them
    },
    "runtime": {                    # the Slides runtime's own numbers
        "canvas_px": [1920, 1080],
        "margin_px": 128,           # 1664 x 824 inside
        "max_note_chars": 4000,
        "max_elements": 200,
        "shrink_floor": 0.6,        # an over-full box sets its text down to 60% of its size
    },
    "palette": {"allowed": []},     # every hex colour an admiral slide may use
    "face": {
        "family": "",               # the first family in the slide's font stack that the glyph table describes
        "stack": "Arial, sans-serif",
        "href": "",                 # the Google Fonts css2 link, for deck.json and the calibrator
        "weights": [400, 600, 700, 800],
        "glyphs": "",               # a glyphs.json written by `pitch calibrate glyphs`, relative to the config
        "fallback_em": 0.6,         # the Slides type's own per-character figure, for any face not measured
        "wrap_margin": 0.005,       # the estimate wraps in a box this much narrower than the real one
    },
    "captain": {
        "min_font_px": 16,
        "allowed_load_hosts": ["https://cdnjs.cloudflare.com/", "https://fonts.googleapis.com/",
                               "https://fonts.gstatic.com/"],
    },
    "furniture": {"caption_floor_px": 40, "caption_min_slides": 3, "caption_max_chars": 120},
    "naming": {
        "documents_glob": "*.md",
        "admiral_suffix": "-admiral-deck",
        "commodore_suffix": "-commodore-deck",
        "folder_deck_suffixes": ["-deck", "-admiral-deck", "-commodore-deck"],
        "memo_suffix": "-memo.html",
        "single_deck_suffix": "-deck.html",
        "content_file": "slides.json",
        "deck_index_version": 4,
        "sidecar_suffix": ".pitch.json",    # <stem><suffix>: where each render was published
        "deck_fence": "deck",       # the info word of the fence at a document's end holding its slides
    },
    "claims": {
        "must_appear": {},          # "<document stem>": [phrases every render but a deck with its own list (the admiral's, the commodore's) and the document carry]
        "admiral_must_appear": {},  # "<document stem>": [phrases the admiral render and the document carry]
        "commodore_must_appear": {},    # the same for the commodore render
        "retired": [],              # [[phrase, why]]: corrected claims that must not come back anywhere
        "retired_scan": ["**/*.md", "**/*.html"],
        "require_pins": True,       # a render whose stem has no entry is a finding, not a silent pass
        "require_retired": False,   # opt-in (the owner, 2026-11-02): true makes an empty `retired` a finding
    },
    "builder": {"require_content_file": True, "extra_interpreters": []},
    "publish": {                    # spacesheep publishing; asset_host also changes the page check
        "design_system": "",        # a Design System artifact's https URL; it wins over `brand`
        "brand": "",                # the brand doc, relative to the config
        "images": "none",           # the image route: one of IMAGE_ROUTES
        "asset_host": "",           # optional HTTPS asset host; no Artifact upload is needed
    },
    "review": {                     # the captain review (renders-plan S1)
        # The cutover to the plan-first template: a review dated on or after it, or holding `## The plan`
        # at any date, is held to the five plan-first sections and the plan rules; an older one, or one
        # with no readable date, checks as before. By default a date after S1's landing (late November
        # 2026), so no review an adopter wrote in the older template before it lands turns red.
        "plan_from": "2026-12-01",
    },
    "memo": {                       # `pitch memo`'s page: light colours from `layout`, these for dark
        "dark": {"ink": "#F2F2F2", "muted": "#B4B4B4", "accent": "#8AB4F8", "paper": "#151515",
                 "raised": "#232323"},
    },
    "layout": {                     # the builder's own look; none of it is a rule
        "ink": "#000000", "muted": "#555555", "accent": "#0055cc", "paper": "#ffffff", "raised": "#f5f5f5",
        "head_px": 104, "cover_head_px": 150, "statement_px": 68, "lone_statement_px": 76,
        "cover_statement_px": 60, "leading": 1.25, "text_w": 1500, "head_w": 1560,
        "head_letter_spacing_px": -5, "statement_letter_spacing_px": -1,
        "head_gap_px": 72, "row_gap_px": 48, "transition": "fade",
        # The commodore's sizes: smaller than the admiral's, never under its 40 px floor.
        "commodore": {"head_px": 88, "cover_head_px": 120, "statement_px": 52, "cover_statement_px": 48,
                      "detail_px": 40, "link_px": 40, "head_letter_spacing_px": -4, "head_gap_px": 56,
                      "row_gap_px": 32,
                      # A slide with a visual or a key: its statements beside the visual, the key's callout, the
                      # visual's column and tallest height, a drawn visual's labels and big values. "" for the tint
                      # (the ground of a callout, a tile, a flow's box, a highlighted row, a picked option) means the
                      # other slide ground, "" for quiet (arrows, a table's rules, a timeline, card edges) `muted`, "" for
                      # a screen card's ground and its text `ink` and `paper`.
                      "visual_statement_px": 44, "key_px": 44, "side_w": 820, "visual_gap_px": 64, "visual_h": 560,
                      "label_px": 32, "value_px": 72, "tint": "", "quiet": "", "screen": "", "screen_ink": ""},
    },
}


# The routes `publish.images` may name, and an image in a sidecar may record (the skill says how each
# one runs). `none` is the default: the wordmark and drawn figures only.
IMAGE_ROUTES = ("none", "design", "agy", "flow", "imagen")


class ConfigError(ValueError):
    """A config that cannot be read as written: `pitch` exits 2 with the message, never a finding."""


def _merge(base, over):
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


class Config:
    """The merged parameters, read once. `extends` in a config file names another config, relative
    to it, that is loaded first, so a variant changes only what differs."""

    def __init__(self, data=None, base_dir=None, load_glyphs=True):
        d = _merge(DEFAULTS, data or {})
        self.raw, self.base_dir, self.path = d, Path(base_dir) if base_dir else None, None
        self.glyphs_from = None     # the config whose table this one inherits, set by load()
        a, r, f = d["admiral"], d["runtime"], d["face"]
        self.max_words, self.target_words = a["max_words"], a["target_words"]
        self.max_statements, self.max_lines = a["max_statements"], a["max_lines"]
        self.min_font_px, self.max_slides = a["min_font_px"], a["max_slides"]
        self.letter_spacing_px = tuple(a["letter_spacing_px"])
        self.text_contrast, self.large_text_contrast = a["text_contrast"], a["large_text_contrast"]
        self.large_text_px, self.mark_contrast = a["large_text_px"], a["mark_contrast"]
        self.headline_exempt = dict(a["headline_exempt"])
        # The rule ids' prefix and the links switch: commodore_view() changes both, with the limits.
        self.rid, self.links, self.a_slide = "admiral", False, "an admiral slide"
        self.commodore = _commodore(d["commodore"])
        self.dangling = {w.lower() for w in a["dangling_words"]}   # tokens are lower-cased
        self.canvas_w, self.canvas_h = r["canvas_px"]
        self.margin, self.max_note_chars, self.max_elements = r["margin_px"], r["max_note_chars"], r["max_elements"]
        self.shrink_floor = r["shrink_floor"]
        self.allowed_colours = {parse_colour(c) for c in d["palette"]["allowed"]} - {None}
        self.face_family, self.face_stack, self.face_href = f["family"], f["stack"], f["href"]
        self.face_weights, self.fallback_em, self.wrap_margin = f["weights"], f["fallback_em"], f["wrap_margin"]
        # The calibrator reads the config without the table it is about to write: the first
        # measurement has no file yet, and a face just changed has one for the old family.
        self.glyphs = self._load_glyphs(f["glyphs"]) if load_glyphs else {}
        self.captain, self.furniture, self.naming = d["captain"], d["furniture"], d["naming"]
        self.claims, self.builder, self.layout = _claims(d["claims"]), d["builder"], d["layout"]
        self.memo = d["memo"]
        self.plan_from = _plan_from(d["review"])
        self.publish = _publish(d["publish"])
        suffix = self.naming.get("sidecar_suffix")
        if not (isinstance(suffix, str) and suffix.endswith(".json") and len(suffix) > len(".json")):
            raise ConfigError(f"naming.sidecar_suffix is {suffix!r}: text ending .json, longer than .json")
        extra = {w.lower() for w in a["extra_verbs"]}
        # the plan verbs count in their base form only (renders-plan S2); a verb named in extra_verbs
        # gets its -s and past forms, as it always has
        self.extra_verbs = extra
        self.verbs = VERBS | PLAN_VERBS | extra
        self.finite = AUXILIARIES | _inflected(VERBS | extra)

    def commodore_view(self):
        """This config as the commodore's rules read it: its own limits and `commodore.*` rule ids,
        `<a href>` in a statement, a callout, an `<img>` and a drawn `<svg>` admitted, everything
        else (palette, face, contrast, runtime) shared."""
        view = copy.copy(self)
        c = self.commodore
        view.max_words, view.max_statements, view.max_lines = c["max_words"], c["max_statements"], c["max_lines"]
        view.min_font_px, view.max_slides = c["min_font_px"], c["max_slides"]
        view.link_prefixes = tuple(c["link_prefixes"])
        view.max_label_words, view.label_px = c["max_label_words"], c["label_px"]
        view.check_figure_palette = c["check_figure_palette"]
        view.rid, view.links, view.a_slide = "commodore", True, "a commodore slide"
        return view

    def view(self, kind):
        return self.commodore_view() if kind == "commodore" else self

    @property
    def deck_suffixes(self):
        """Every folder-deck suffix, the commodore's always among them: an adopter's own list, written
        before the commodore existed, would otherwise leave a built commodore deck seen by no check."""
        out = list(self.naming["folder_deck_suffixes"])
        return out + [s for s in (self.naming["admiral_suffix"], self.naming["commodore_suffix"]) if s not in out]

    def _load_glyphs(self, name):
        """{weight: {char: thousandths of an em}} for the configured face, or {} (the fallback)."""
        if not name:
            return {}
        path = Path(name) if self.base_dir is None else self.base_dir / name
        if not path.exists():
            raise ConfigError(f"{path}: no glyph table yet; `pitch calibrate glyphs` measures it")
        g = json.loads(path.read_text(encoding="utf-8"))
        if g.get("family") != self.face_family:
            raise ConfigError(f"{path} measures {g.get('family')!r}, the config's face is {self.face_family!r}")
        return {int(w): dict(zip(g["chars"], row)) for w, row in g["widths"].items()}

    @classmethod
    def load(cls, path, load_glyphs=True):
        path = Path(path).resolve()
        data = json.loads(path.read_text(encoding="utf-8"))
        parent = data.pop("extends", None)
        inherited = None
        if parent:
            base = cls.load(path.parent / parent, load_glyphs)
            # The parent's paths stay relative to the parent: its glyph table and its brand doc.
            if "glyphs" not in (data.get("face") or {}) and base.raw["face"]["glyphs"]:
                inherited = base.glyphs_from or base.path
                data = _merge({"face": {"glyphs": str(base.base_dir / base.raw["face"]["glyphs"])}}, data)
            if "brand" not in (data.get("publish") or {}) and (base.raw.get("publish") or {}).get("brand"):
                data = _merge({"publish": {"brand": str(base.base_dir / base.raw["publish"]["brand"])}}, data)
            data = _merge(base.raw, data)
        try:
            cfg = cls(data, path.parent, load_glyphs)
        except ConfigError as e:
            raise ConfigError(f"{path}: {e}") from None
        cfg.path, cfg.glyphs_from = path, inherited
        return cfg


def _claims(c):
    """The `claims` section: its two guard switches refused unless true or false, since a string such as
    "false" is truthy and would keep a guard on that its owner meant to turn off."""
    if not isinstance(c, dict):
        raise ConfigError(f"claims is {c!r}, not an object")
    bad = [k for k in ("require_pins", "require_retired") if not isinstance(c.get(k), bool)]
    if bad:
        raise ConfigError(f"claims: {', '.join(bad)} must be true or false")
    return c


def _publish(p):
    """The `publish` section, refused when a value could not mean what its key says."""
    if not isinstance(p, dict):
        raise ConfigError(f"publish is {p!r}, not an object")
    extra = sorted(set(p) - set(DEFAULTS["publish"]))
    if extra:
        raise ConfigError(f"publish: no key {', '.join(extra)} (it takes {', '.join(DEFAULTS['publish'])})")
    bad = [k for k in ("design_system", "brand", "images", "asset_host") if not isinstance(p.get(k), str)]
    if bad:
        raise ConfigError(f"publish: {', '.join(bad)} must be text")
    if p["images"] not in IMAGE_ROUTES:
        raise ConfigError(f"publish.images is {p['images']!r}, not one of {', '.join(IMAGE_ROUTES)}")
    if p["design_system"] and not p["design_system"].startswith("https://"):
        raise ConfigError(f"publish.design_system is {p['design_system']!r}, not an https URL")
    if p["asset_host"] and not re.fullmatch(r"[A-Za-z0-9.-]+(?::\d+)?", p["asset_host"]):
        raise ConfigError(f"publish.asset_host is {p['asset_host']!r}: a host name alone, no scheme or path")
    return p


def _plan_from(r):
    """`review.plan_from` as a date: an ISO date, refused otherwise, since a cutover that does not read
    would leave every review on one side of it without a word."""
    if not isinstance(r, dict):
        raise ConfigError(f"review is {r!r}, not an object")
    v = r.get("plan_from")
    try:
        if isinstance(v, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
            return datetime.date.fromisoformat(v)
    except ValueError:
        pass
    raise ConfigError(f"review.plan_from is {v!r}, not a date written yyyy-mm-dd")


def _commodore(c):
    """The `commodore` section, refused when a limit could not mean what its key says."""
    if not isinstance(c, dict):
        raise ConfigError(f"commodore is {c!r}, not an object")
    for k in ("max_words", "max_statements", "max_lines", "min_font_px", "max_slides", "max_label_words", "label_px"):
        if not (isinstance(c.get(k), int) and not isinstance(c.get(k), bool) and c[k] > 0):
            raise ConfigError(f"commodore.{k} is {c.get(k)!r}, not a whole number above 0")
    if not isinstance(c.get("check_figure_palette"), bool):
        raise ConfigError(f"commodore.check_figure_palette is {c.get('check_figure_palette')!r}, not true or false")
    prefixes = c.get("link_prefixes")
    if not (isinstance(prefixes, list) and prefixes
            and all(isinstance(x, str) and x.startswith("https://") for x in prefixes)):
        raise ConfigError(f"commodore.link_prefixes is {prefixes!r}: a list of https:// prefixes")
    return c


CONFIG_NAME = "pitch.json"


def find_config(start, explicit=None, load_glyphs=True):
    """An explicit path, else the nearest pitch.json at or above `start`."""
    if explicit:
        return Config.load(explicit, load_glyphs)
    p = Path(start).resolve()
    for d in [p] + list(p.parents):
        if (d / CONFIG_NAME).exists():
            return Config.load(d / CONFIG_NAME, load_glyphs)
    raise SystemExit(f"no {CONFIG_NAME} at or above {p}; pass --config")


def admiral_decks(root, cfg, only=None, kind="admiral"):
    """(document, project dir) for every admiral render under root (or every commodore render, by
    `kind`): the one definition the checker, the calibrator and the builder share."""
    out = []
    for md in sorted(Path(root).glob(cfg.naming["documents_glob"])):
        if only is not None and md.stem != only:
            continue
        project = md.with_name(md.stem + cfg.naming[f"{kind}_suffix"]) / "project"
        if (project / "deck.json").exists():
            out.append((md, project))
    return out


def deck_kind(deck_dir, cfg):
    """"admiral" or "commodore" for a built deck's folder by its suffix; None for any other folder."""
    name = Path(deck_dir).name
    for kind in ("commodore", "admiral"):
        suffix = cfg.naming[f"{kind}_suffix"]
        if name.endswith(suffix) and name != suffix:
            return kind
    return None


def stem_of(deck_dir, cfg):
    """The document stem of an admiral or commodore deck folder, for headline_exempt's keys."""
    kind = deck_kind(deck_dir, cfg) or "admiral"
    return Path(deck_dir).name[: -len(cfg.naming[f"{kind}_suffix"])]


# ------------------------------------------------------------------------------------------------
# Reading a slide
# ------------------------------------------------------------------------------------------------

# A bounded tag pattern: a greedy `<[^>]+>` eats whole sentences, and one literal `<` in a note
# (`n < 50`) once swallowed the rest of a slide, so a 60-word slide passed the cap and its figures
# escaped the number check. The admiral checks read a slide with the parser below, which treats a
# bare `<` as text; this pattern serves the furniture checks that scan every folder deck.
TAG = re.compile(r"</?[a-zA-Z][^<>]{0,400}>|<!--[^<>]{0,400}-->")


def strip_tags(html):
    return TAG.sub(" ", html)


VOID = {"br", "img", "hr", "x-icon", "x-shape", "x-connector"}
INLINE = {"b", "i", "u", "a", "span", "br"}
TEXT_TAGS = {"h1", "h2", "h3", "p", "li", "blockquote"}
# What counts towards the statement cap: every text-bearing block, summed. A first version took
# list items *or* paragraphs, so one list item hid six paragraphs.
STATEMENT_TAGS = ("li", "p", "h3", "blockquote")
# The runtime's tag defaults (format.md, "Text"): size px, weight, line-height.
TAG_DEFAULTS = {"h1": (96, 600, 1.1), "h2": (64, 600, 1.15), "h3": (44, 600, 1.2), "p": (32, 400, 1.4)}
NBSP = " "     # a space the line may not break at; words() still counts the two words it joins


def parse_style(style, faults=None):
    """Declarations as a dict. A property declared twice, or marked !important, is recorded in
    faults: CSS lets an earlier !important win where this dict keeps the last value, so the two
    would read different sizes and colours."""
    out = {}
    for part in style.split(";"):
        if ":" in part:
            k, v = part.split(":", 1)
            k, v = k.strip().lower(), v.strip()
            if faults is not None and (k in out or "!" in v):
                faults.append(f"{k}:{v}")
            out[k] = v
    return out


class Node:
    def __init__(self, tag, attrs, parent, closed=False):
        self.tag, self.attrs, self.parent = tag, dict(attrs), parent
        # Where this tree and a browser's could differ, it is recorded and refused rather than
        # guessed: a browser keeps the first of two duplicate attributes (dict keeps the last), and
        # a self-closed <div/> is an open <div> to a browser, not an empty one.
        names = [a for a, _ in attrs]
        self.faults = [f"duplicate attribute {a}" for a in sorted({a for a in names if names.count(a) > 1})]
        if closed and tag not in VOID:
            self.faults.append("self-closed, which a browser reads as left open")
        self.style = parse_style(self.attrs.get("style") or "", self.faults)
        self.children = []      # Node or str

    # Both walks keep their own stack: a page may leave a thousand <td> or <li> unclosed (valid HTML),
    # and this tree nests each in the one before, past Python's recursion limit.
    def iter(self):
        stack = [self]
        while stack:
            n = stack.pop()
            yield n
            stack.extend(c for c in reversed(n.children) if isinstance(c, Node))

    def text(self, skip=("aside",), inline=INLINE):
        """The text a viewer reads, block elements separated by a space and inline ones not."""
        # ASCII whitespace only: a no-break space is a decision about where a line may break, and
        # Python's \s would quietly turn it back into a break.
        return re.sub(r"[ \t\r\n\f]+", " ", self._joined(skip, inline)).strip(" \t\r\n\f")

    def _joined(self, skip, inline):
        parts, stack = [], self.children[::-1]
        while stack:
            c = stack.pop()
            if isinstance(c, str):
                parts.append(c)
                continue
            if c.tag in skip:
                continue
            if c.tag == "tspan":
                sep = " " if ({"x", "y", "dx", "dy"} & set(c.attrs)) else ""
            else:
                # A <br> breaks the line, so it separates words too; other inline tags do not.
                sep = "" if c.tag in inline and c.tag != "br" else " "
            parts.append(sep)
            stack.append(sep)
            stack.extend(reversed(c.children))
        return "".join(parts)

    def inherited(self, prop):
        n = self
        while n is not None:
            if prop in n.style:
                return n.style[prop]
            n = n.parent
        return None


class _Tree(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)     # entities become characters, as a reader sees them
        self.root = Node("#root", [], None)
        self.cur = self.root

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs, self.cur)
        self.cur.children.append(node)
        if tag not in VOID:
            self.cur = node

    def handle_startendtag(self, tag, attrs):
        self.cur.children.append(Node(tag, attrs, self.cur, closed=True))

    def handle_endtag(self, tag):
        n = self.cur
        while n is not self.root and n.tag != tag:
            n = n.parent
        if n is not self.root:
            self.cur = n.parent

    def handle_data(self, data):
        self.cur.children.append(data)

    def parse_html_declaration(self, i):
        # Python 3.9 (macOS's own) raises on `<![` before anything but a known keyword; a newer one
        # reads it as a comment, as a browser does.
        try:
            return super().parse_html_declaration(i)
        except (NotImplementedError, AssertionError):
            return self.parse_bogus_comment(i)


class Slide:
    """One `<section>` file, read the way the runtime and a viewer read it."""

    def __init__(self, html_text, name=""):
        self.name, self.html = name, html_text
        tree = _Tree()
        tree.feed(html_text)
        tree.close()
        sections = [n for n in tree.root.iter() if n.tag == "section"]
        if len(sections) != 1:
            raise ValueError(f"{name}: {len(sections)} <section> elements, the runtime wants one")
        self.section = sections[0]
        self.asides = [n for n in self.section.iter() if n.tag == "aside"]
        self.note = " ".join(a.text() for a in self.asides)
        self.nodes = [n for n in self.section.iter() if not _in_aside(n)]

    @property
    def visible(self):
        return self.section.text()

    @property
    def words(self):
        """The prose on screen: every word but a drawn visual's, which label_words counts apart."""
        return words(self.section.text(skip=("aside", "svg")))

    @property
    def label_words(self):
        """The words a drawn visual shows; its <title> is read out, not seen."""
        return [w for n in self.nodes if n.tag == "text" for w in words(n.text())]

    @property
    def headings(self):
        return [n for n in self.nodes if n.tag in ("h1", "h2", "h3")]

    @property
    def headline(self):
        return self.headings[0].text() if self.headings else ""

    @property
    def statements(self):
        """Every text block but the title. Graphics are painted `div`s with no text, so they never
        count; a labelled graphic would, which is the point."""
        return [n.text() for n in self.nodes if n.tag in STATEMENT_TAGS]

    @property
    def figures(self):
        """Every number a viewer sees or the speaker is handed: the slide's text and its note,
        each with its magnitude, so `$250M` is not taken for the document's `$250K`; and each image's alt, read out."""
        alts = [numbers(n.attrs.get("alt") or "") for n in self.nodes if n.tag == "img"]
        if not any(n.tag == "svg" for n in self.nodes):
            return numbers(self.visible + " " + self.note).union(*alts)
        # beside a drawing each line is read by itself: none lends its number to the label that follows it
        lines = [n.text() if n.tag in TEXT_TAGS else _own_text(n) for n in self.nodes
                 if n.tag in TEXT_TAGS or n.tag in ("section", "div", "title", "desc")]
        return set().union(numbers(self.note), *alts, *map(numbers, lines + [x for card in self.cards for x in card]))

    @property
    def cards(self):
        """The labels of each group a drawn visual holds (a tile, a table's row, a step, an option), in order. The lines
        of one size and weight on one <rect> are one label, so a wrapped line is whole and a value stands apart from the
        label under it; a <rect> with no text is an empty label, so what stands on either side of a gap is not
        neighbours; a label outside any group stands alone, and so does each line of a screen: a program's next line is
        no label of the last. A run of spaces is one, as a program's columns have it: `250  million` is 250M. An author's
        figure is one card, each <text> a label of its own, in the file's order: where they stand says nothing sure."""
        out = [[re.sub(r"\s{2,}", " ", t.text()) for t in svg.iter() if t.tag == "text"] for svg in self.nodes if svg.tag == "svg" and _in_figure(svg)]
        for g in (n for n in self.nodes if (n.tag == "g" or n.tag == "text" and n.parent.tag != "g") and not _in_figure(n)):
            labels, style = [], None
            for n in [g] if g.tag == "text" else (c for c in g.children if isinstance(c, Node)):
                if n.tag == "rect":
                    labels.append([])
                    style = None
                elif n.tag == "text":
                    now = (n.attrs.get("font-size"), n.attrs.get("font-weight"))
                    if not labels or style not in (None, now):
                        labels.append([])
                    labels[-1].append(n.text())
                    style = now
            card = [re.sub(r"\s{2,}", " ", " ".join(lines)) for lines in labels]
            screen = any("font-family" in n.attrs for n in g.children if isinstance(n, Node))
            out += [[x] for x in card] if screen else [card]
        return out

    @property
    def joined(self):
        """[(number, value, label, heading)] for each magnitude only two neighbouring labels of one card make together:
        `250` over `million rows`, or in the cell before it, is read as 250M, over `K rows` as 250K. HEADING says whether
        they are two headings of a drawn table."""
        table = any(n.tag == "title" and n.text() == DRAWN_KINDS["table"] and not _in_figure(n) for n in self.nodes)
        return [(n, a, b, table and not i) for i, card in enumerate(self.cards) for a, b in zip(card, card[1:])
                for n in sorted(numbers(_as_one(a, b)) - numbers(a) - numbers(b))]


def _as_one(value, label):
    """A value and the label after it as the one run of text a reader makes of them: a unit that opens the label stands
    where `numbers` and `plan_figures` look for it, on its number, and the value's `+` and any edge space are dropped."""
    edge = r"[\s\u200b\u2060\ufeff]*"
    value, label = re.sub(rf"{edge}\+?{edge}$", "", value), re.sub(rf"^{edge}", "", label)
    # `M&A deals` and `K-12 schools` open with no unit
    return value + ("" if re.match(r"(?:bn|[kmb])\b(?!&|[-\u2011\u2013]\d)", label, flags=re.I) else " ") + label


def _own_text(node):
    """The characters a node holds itself, not those of the elements inside it."""
    return "".join(c for c in node.children if isinstance(c, str)).strip()


def _svg_of(node):
    """The outermost <svg> a node sits in, itself included, or None."""
    found = None
    while node is not None:
        found = node if node.tag == "svg" else found
        node = node.parent
    return found


def _in_figure(node):
    """Whether a node is part of an author's figure, not of a drawn visual: its <svg> alone carries an id (SVG_SHAPES)."""
    svg = _svg_of(node)
    return svg is not None and "id" in svg.attrs


def _in_aside(node):
    n = node
    while n is not None:
        if n.tag == "aside":
            return True
        n = n.parent
    return False


def words(text):
    return [w for w in re.split(r"\s+", text.strip()) if w]


def numbers(text, with_bare=False):
    """Numeric tokens as a reader meets them: 12, 4.5, 2,400, 250K (from $250K). A K, M or B
    stays on its number, since that is the difference between a budget and a typo. with_bare also
    yields each number without its magnitude: the document side, so a slide's plain 250 still
    matches the document's 250K."""
    found = set()
    # The magnitude in any spelling a reader would take as one: 250K, 250k, 250 thousand, 3bn.
    pattern = r"(\d+(?:,\d{3})*(?:\.\d+)?)((?:bn|[kmb])(?![a-z])|\s(?:thousand|million|billion)\b)?"
    for num, mag in re.findall(pattern, text, flags=re.I):
        word = mag.strip().lower()
        found.add(num + {"": "", "k": "K", "thousand": "K", "m": "M", "million": "M",
                         "b": "B", "bn": "B", "billion": "B"}[word])
    if with_bare:
        found |= {re.sub(r"[KMB]$", "", t) for t in found}
    return found


def font_px(node):
    """The node's font size: its own, inherited into p and li, or the tag default. h1-h3 do not
    inherit a size in the Slides runtime (format.md, "Document")."""
    own = node.style.get("font-size")
    if own:
        return _px(own)
    if node.tag in ("h1", "h2", "h3"):
        return TAG_DEFAULTS[node.tag][0]
    inherited = node.parent.inherited("font-size") if node.parent else None
    return _px(inherited) if inherited else TAG_DEFAULTS["p"][0]


def _px(value, base=None):
    value = value.strip()
    m = re.fullmatch(r"(-?(?:\d+(?:\.\d+)?|\.\d+))(px|em)?", value)
    if not m:
        return None
    n = float(m.group(1))
    return n * base if (m.group(2) == "em" and base) else n


# Every problem below is (rule id, message). The rule ids are what the config reference and the method list and
# what the failing fixtures name; a caller that wants text alone takes the second element.

def type_problems(slide, cfg):
    """The floor, in px only, on the size each block actually renders at. `14.5px`, `1.5rem` and
    `24pt` all walked past an earlier whole-px scan, so a size in any other unit is refused rather
    than converted. And a declared size is not the only one: an unstyled <p> renders at the
    runtime's 32 px default, which a scan of declarations never sees."""
    out = []
    for n in slide.nodes:
        if "font-size" in n.style:
            value = n.style["font-size"]
            if not re.fullmatch(r"\d+(?:\.\d+)?px", value):
                out.append((f"{cfg.rid}.type-floor", f"{slide.name}: font-size {value!r} - {cfg.rid} slides size "
                                                     "type in px only"))
        if n.tag in TEXT_TAGS and n.text():
            px = font_px(n)
            if px is not None and px < cfg.min_font_px:
                out.append((f"{cfg.rid}.type-floor", f"{slide.name}: <{n.tag}> “{n.text()[:30]}” renders at {px:g}px "
                                                     f"(floor {cfg.min_font_px}px)"))
    return out


# The admiral render is a closed grammar, per tag, inside the runtime's own subset: the shapes the
# builder emits and the estimate in this file models, and nothing else. Reviews got slides past a
# single global list of allowed properties, because every property it allowed had to be modelled on
# every tag it could appear on, and was not: a sized <b> inside a statement, text in a <b> straight
# inside a <div>, a <p> nested in a <p> (a browser closes the first), a negative gap, a height or a
# border on a paragraph, a width wider than its column, letter-spacing of -40px, line-height 0, the
# `font:` shorthand, a gradient, a grid. So each tag has its own grammar, and a slide is exactly:
#   <section> holds one title, body <div>s and one <aside>, last;
#   a title (<h1> or <h2>) or a statement (<p>) holds text only, sizes its own type, and may set a
#     width no wider than its column, a colour, a weight, a line-height of 1 or more and a
#     letter-spacing inside the configured range;
#   a <div> holding text is layout only: flex, direction, gap, alignment;
#   a <div> holding no text is a mark (a dot, a bar, a week) and alone may be painted, sized,
#     bordered or rounded;
#   lengths are px and never negative, save letter-spacing.
# The commodore widens it by one shape (renders S6): a statement (<p>) may hold links, each an <a> with
# an href and no other attribute, holding text only. The runtime shows one underlined in its
# paragraph's colour (S5's probe), so it inherits everything the estimate and the contrast rule read:
# an inline run of the paragraph's own text, the same face, size and weight.
# Widen a grammar only together with the estimate, contrast_problems() and the controls in the suite.
HEX = r"#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?"
LEN = r"\d+(?:\.\d+)?px"
ALIGN = r"start|center|end|stretch|flex-start|flex-end"
SECTION_STYLE = {
    "background": HEX, "color": HEX, "font-family": r"[A-Za-z0-9 ,'\"-]+",
    "padding": rf"{LEN}(?: {LEN}){{0,3}}", "display": r"flex", "flex-direction": r"column",
    "justify-content": r"start|center|flex-start", "gap": LEN,
}
TEXT_STYLE = {
    "font-size": LEN, "font-weight": r"[1-9]00|bold|normal", "line-height": r"\d+(?:\.\d+)?",
    "letter-spacing": r"-?\d+(?:\.\d+)?px", "width": LEN, "color": HEX,
}
LAYOUT_STYLE = {"display": r"flex", "flex-direction": r"row|column", "gap": LEN, "align-items": ALIGN}
MARK_STYLE = dict(LAYOUT_STYLE, **{
    "flex": r"none", "width": LEN, "height": LEN, "background": HEX,
    "border": rf"\d+px solid {HEX}", "border-radius": r"\d+(?:px|%)", "overflow": r"hidden",
})
ATTRIBUTES = {"section": {"id", "style", "data-transition"}, "a": {"href"}, "img": {"src", "alt", "style"}}
# The commodore alone widens it by three more shapes, each modelled by the estimate:
#   a callout, the slide's key point: a <div> holding text may paint a ground, pad itself, rule its left edge and
#     set its width (the contrast rule reads its ground, the estimate its padding and its edge);
#   an image: an <img> with an alt and a set width and height, cropped to that box, its source on the configured
#     asset host (image_problems);
#   a drawn visual: an <svg> holding exactly what Look's draw_* emit (SVG_SHAPES), its labels measured by label_width,
#     a screen's lines by screen_width;
#   an author's figure: an <svg> with an id, in the form figure_svg() writes (FIGURE_SHAPES), judged by figure_faults().
CALLOUT_STYLE = dict(LAYOUT_STYLE, **{
    "background": HEX, "padding": rf"{LEN}(?: {LEN}){{0,3}}", "border-left": rf"\d+px solid {HEX}",
    "border-radius": r"\d+px", "width": LEN,
})
IMG_STYLE = {"flex": r"none", "width": LEN, "height": LEN, "border-radius": r"\d+px", "object-fit": r"cover"}
NUM = r"[0-9]+(?:\.[0-9]+)?"             # ASCII, as SVG reads a number
# A drawn visual's elements: the parents each may have, and the attributes it carries, all of them and no other but
# SVG_OPTIONAL's. So nothing in one is styled, scaled, moved, faded or left to SVG's default black, and the checks read
# what is drawn. Every label stands on a <rect>, the last one before it in its group: its ground and its box.
SVG_SHAPES = {
    "svg": (("section", "div"), {"width": NUM, "height": NUM, "viewbox": rf"0 0 {NUM} {NUM}"}),
    "title": (("svg",), {}),
    "g": (("svg",), {}),
    "rect": (("g",), {"x": NUM, "y": NUM, "width": NUM, "height": NUM, "rx": NUM, "fill": HEX}),
    "text": (("g",), {"x": NUM, "y": NUM, "font-size": NUM, "font-weight": r"[1-9]00", "fill": HEX}),
    "line": (("svg",), {"x1": NUM, "y1": NUM, "x2": NUM, "y2": NUM, "stroke": HEX, "stroke-width": NUM}),
    "polygon": (("svg",), {"points": rf"{NUM},{NUM}(?: {NUM},{NUM})+", "fill": HEX}),
    "circle": (("g",), {"cx": NUM, "cy": NUM, "r": NUM, "fill": HEX}),
}
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"      # a screen card's lines
# no anchor: the label starts at its x; no family: it is set in the slide's
SVG_OPTIONAL = {"text": {"text-anchor": r"middle|end", "font-family": re.escape(MONO)}}


# An author's figure, inlined from an SVG file of the document's own (figure_svg): static shapes, groups, labels, and what a
# mark refers to inside the file (an arrowhead, a gradient, a clip). The parents each element may have, and the attributes
# it may carry beside an id. Nothing here scales, fades, hides, styles or loads, and a label has one place and one
# reading, so the checks read the words a viewer sees.
SNUM = r"-?(?:[0-9]{1,7}(?:\.[0-9]{1,20})?|\.[0-9]{1,20})"      # bounded, so it is finite
UNUM = SNUM[2:]
FIGURE_REF = r"url\(#([\w.-]+)\)"
_FACE = r"(?:'[\w .-]+'|\"[\w .-]+\"|[A-Za-z][\w-]*(?: [A-Za-z][\w-]*)*)"
_TURN = rf"(?:translate\( *{SNUM}(?:[ ,]+{SNUM})? *\)|rotate\( *{SNUM}(?:[ ,]+{SNUM}[ ,]+{SNUM})? *\))"
_PAINT = {k: rf"{HEX}|none|{FIGURE_REF}" for k in ("fill", "stroke")}
_PEN = {"stroke-width": UNUM, "stroke-miterlimit": UNUM, "stroke-dashoffset": SNUM, "stroke-linecap": r"butt|round|square",
        "stroke-linejoin": r"miter|round|bevel", "stroke-dasharray": rf"none|{UNUM}(?:[ ,]+{UNUM})*",
        "fill-rule": r"nonzero|evenodd", "clip-rule": r"nonzero|evenodd"}
_TYPE = {"font-size": UNUM, "font-weight": r"[1-9]00|bold|normal", "font-style": r"normal|italic|oblique",
         "font-family": rf"{_FACE}(?: *, *{_FACE})*"}
_LABEL = {**_PAINT, **_TYPE}
_SET = {**_LABEL, **_PEN, "text-anchor": r"start|middle|end"}               # what a group hands down to what it holds
_MOVED = {"transform": rf"{_TURN}(?:[ ,]*{_TURN})*", "clip-path": FIGURE_REF}     # refused over a label (figure_faults)
_HEADS = {k: FIGURE_REF for k in ("marker-start", "marker-mid", "marker-end")}


def _figure_shapes():
    drawn, defs = ("svg", "g"), ("defs",)

    def numbers_(*names, form=SNUM):
        return {k: form for k in names}

    def shape(*names, **more):
        return ("svg", "g", "marker", "clippath"), {**_PAINT, **_PEN, **_MOVED, **numbers_(*names), **more}
    points = rf"{SNUM}(?:[ ,]+{SNUM})*"
    fade = {**numbers_("x1", "y1", "x2", "y2", "cx", "cy", "r", "fx", "fy", form=f"{SNUM}%?"),
            "gradientunits": r"userSpaceOnUse|objectBoundingBox"}
    return {
        "svg": (("section", "div"), {"width": NUM, "height": NUM, "viewbox": rf"{SNUM}(?: {SNUM}){{3}}", **_SET}),
        "title": (("svg",), {}), "defs": (drawn, {}), "g": (drawn, {**_SET, **_MOVED}),
        "rect": shape("x", "y", "width", "height", "rx", "ry"), "circle": shape("cx", "cy", "r"),
        "ellipse": shape("cx", "cy", "rx", "ry"), "line": shape("x1", "y1", "x2", "y2", **_HEADS),
        "polyline": shape(points=points, **_HEADS), "polygon": shape(points=points, **_HEADS),
        "path": shape(d=r"[Mm][MmZzLlHhVvCcSsQqTtAa0-9eE+., \t\r\n-]*", **_HEADS),
        "text": (drawn, {"x": SNUM, "y": SNUM, **_LABEL, "text-anchor": _SET["text-anchor"]}),
        "tspan": (("text", "tspan"), _LABEL),
        "marker": (defs, {**numbers_("markerwidth", "markerheight", "refx", "refy"), "viewbox": rf"{SNUM}(?:[ ,]+{SNUM}){{3}}",
                          "orient": rf"auto|auto-start-reverse|{SNUM}", "markerunits": r"strokeWidth|userSpaceOnUse", **_PAINT, **_PEN}),
        "clippath": (defs, {}), "lineargradient": (defs, fade), "radialgradient": (defs, fade),
        "stop": (("lineargradient", "radialgradient"), {"offset": f"{UNUM}%?", "stop-color": HEX}),
    }


FIGURE_SHAPES = _figure_shapes()
FIGURE_MARKS = ("rect", "circle", "ellipse", "line", "polyline", "polygon", "path")
# What each reference may name.
FIGURE_TARGETS = {**dict.fromkeys(_HEADS, ("marker",)), "clip-path": ("clippath",),
                  **dict.fromkeys(_PAINT, ("lineargradient", "radialgradient"))}
# An SVG file's names as the page writes them; HTMLParser lowers every one.
SVG_CASE = {k.lower(): k for k in ("viewBox", "clipPath", "linearGradient", "radialGradient", "gradientUnits", "markerWidth",
                                   "markerHeight", "markerUnits", "refX", "refY", "textLength", "lengthAdjust")}
PLACING = {"x", "y", "dx", "dy", "rotate", "textlength", "lengthadjust", "baseline-shift", "dominant-baseline", "alignment-baseline",
           "letter-spacing", "word-spacing", "writing-mode", "direction"}
ONE_LABEL = "write one complete number with its unit in one label at one x and y, and a <text> of its own for each separate line"


def _given(n, key):
    """What a figure's element has for KEY, its own or handed down inside its <svg>; None where nothing sets it."""
    while n is not None:
        if key in n.attrs:
            return n.attrs[key]
        n = None if n.tag == "svg" else n.parent
    return None


def _runs(label):
    """[(characters, the element that styles them)] of a figure's <text>, its spaces as SVG draws them: a run is one,
    none stands at either end, and none is added at a span's edge."""
    runs, stack = [], [(c, label) for c in reversed(label.children)]
    while stack:
        c, by = stack.pop()
        if isinstance(c, Node):
            stack += [(x, c) for x in reversed(c.children)]
            continue
        c = re.sub(r"[ \t\r\n\f]+", " ", c)
        c = c[1:] if c[:1] == " " and (not runs or runs[-1][0].endswith(" ")) else c
        if c:
            runs.append((c, by))
    if runs and runs[-1][0].endswith(" "):
        runs[-1] = (runs[-1][0][:-1], runs[-1][1])
    return [r for r in runs if r[0]]


def _above(n):
    while n.tag != "svg":
        n = n.parent
        yield n


def _figure_scale(svg):
    """Drawn px per unit of a figure's viewBox, the narrower of the two ways."""
    box = [float(x) for x in svg.attrs["viewbox"].split(" ")]
    return min(float(svg.attrs["width"]) / box[2], float(svg.attrs["height"]) / box[3])


def figure_faults(svg, cfg):
    """What is wrong with an author's figure as the slide holds it, as messages: its grammar (FIGURE_SHAPES), its
    references, and whether a viewer sees each label whole, where and as it is written. figure_svg() asks before a build
    and markup_problems() of a stored slide, so the two agree."""
    nodes, out, ids = list(svg.iter()), [], {}

    def no(n, why):
        label = next((m for m in (n, *_above(n)) if m.tag == "text"), None) if n is not svg else None
        says = f" “{label.text()[:30]}”" if label is not None else f" #{n.attrs['id']}" if n.attrs.get("id") and n is not svg else ""
        out.append(f"<{SVG_CASE.get(n.tag, n.tag)}>{says} {why}")
    for n in nodes:
        if "id" in n.attrs:
            if n.attrs["id"] in ids:
                no(n, "has an id another element has")
            ids.setdefault(n.attrs["id"], n)
    for n in nodes:
        if n.tag not in FIGURE_SHAPES:
            no(n, "is outside what a figure may hold: draw it with plain shapes and <text>")
            continue
        parents, forms = FIGURE_SHAPES[n.tag]
        if n.parent.tag not in parents:
            no(n, f"stands inside a <{SVG_CASE.get(n.parent.tag, n.parent.tag)}>, where it is not drawn as itself: it belongs in a "
                  f"<{'> or a <'.join(SVG_CASE.get(p, p) for p in parents)}>")
        for k, v in n.attrs.items():
            form, name, v = r"[\w.-]+" if k == "id" else forms.get(k), SVG_CASE.get(k, k), v or ""
            if form is None:
                no(n, f"carries {name}, " + (f"which moves part of a label: {ONE_LABEL}" if n.tag in ("text", "tspan") and k in PLACING
                                             else "which a figure may not"))
            elif not re.fullmatch(form, v):
                no(n, f"has {name}={v[:40]!r}, not a form a figure may use"
                   + (f": {ONE_LABEL}" if n.tag == "text" and k in ("x", "y") else ""))
            elif re.fullmatch(FIGURE_REF, v) and (ids.get(v[5:-1]) is None or ids[v[5:-1]].tag not in FIGURE_TARGETS[k]):
                no(n, f"has {name}={v[:40]!r}, and the file has no "
                      f"<{'> or <'.join(SVG_CASE.get(t, t) for t in FIGURE_TARGETS[k])}> of that id")
        if n.tag not in ("text", "tspan", "title") and _own_text(n):
            no(n, f"holds the text “{_own_text(n)[:30]}” outside a <text>")
    kids = [c.tag for c in svg.children if isinstance(c, Node)]
    if kids[:1] != ["title"] or kids.count("title") != 1 or _blank(svg.children[0].text() if isinstance(svg.children[0], Node) else ""):
        no(svg, "holds one <title>, first: what it shows")
    box = [float(x) for x in (svg.attrs.get("viewbox") or "").split(" ")] if not out and svg.attrs.get("viewbox") else [0, 0, 0, 0]
    if not out and min(*box[2:], *(float(svg.attrs.get(k) or 0) for k in ("width", "height"))) <= 0:
        no(svg, "needs a viewBox, a width and a height, each above 0")
    if out:
        return out                      # a label is judged only where every element and value reads
    for t in (n for n in nodes if n.tag == "text"):
        runs = _runs(t)
        label = "".join(words_ for words_, _ in runs)
        if _blank(label):
            no(t, "holds nothing to read: delete it")
            continue
        if _hidden(label):
            no(t, f"holds a control or hidden character (U+{ord(_hidden(label)):04X}): type it without")
        for g in _above(t):
            moved = " and ".join(k for k in _MOVED if k in g.attrs)
            if moved:
                no(t, f"stands in a <g> with a {moved}, so where it is drawn is not sure: take it out of that group and give it its own x and y")
        if any(not re.fullmatch(HEX, _given(by, "fill") or "#000000") for _, by in runs):
            no(t, "is not painted in one plain colour, so a viewer may not see it: give it a fill of its own")
        if any((_given(by, "stroke") or "none") != "none" for _, by in runs):
            no(t, 'takes a stroke, which can cover it: set stroke="none" on it, or the stroke on the shapes alone')
        sizes = [float(_given(by, "font-size") or 0) for _, by in runs]
        if min(sizes) <= 0:
            no(t, "sets no font-size above 0")
            continue
        wide = sum(label_width(words_, px, cfg, {"bold": 700, "normal": 400}.get(weight) or int(weight), family)
                   for (words_, px, weight, family) in
                   ((words_, px, _given(by, "font-weight") or "400", (_given(by, "font-family") or _family(svg)).split(",")[0].strip("'\" "))
                    for (words_, by), px in zip(runs, sizes)))
        x, y = float(t.attrs.get("x", 0)), float(t.attrs.get("y", 0))
        left = x - wide * {"middle": 0.5, "end": 1}.get(_given(t, "text-anchor"), 0)
        edge = 0.01 * max(sizes)
        if left < box[0] - edge or left + wide > box[0] + box[2] + edge or y - 0.75 * max(sizes) < box[1] - edge \
                or y + 0.22 * max(sizes) > box[1] + box[3] + edge:
            no(t, f"runs past the edge of the viewBox (it needs {wide:.0f} by {max(sizes):.0f} at {x:g}, {y:g}): move it in or shorten it")
    return out


def figure_problems(svg, slide, cfg):
    """An author's figure as it is drawn (figure_faults held its form first): each label at the label floor or over it at the
    figure's drawn scale, and each colour a shape, a gradient or a run of a label is painted in, its own or handed down, in
    the palette, unless commodore.check_figure_palette is false. Contrast on
    the figure's own artwork is its author's."""
    out, scale = [], _figure_scale(svg)
    for t in (n for n in svg.iter() if n.tag == "text"):
        px = min(float(_given(by, "font-size")) for _, by in _runs(t)) * scale
        if px < cfg.label_px - 0.01:
            out.append((f"{cfg.rid}.type-floor", f"{slide.name}: the figure's label “{t.text()[:30]}” renders at {px:.4g}px (the label floor "
                                                 f"is {cfg.label_px}px): set it larger in the file, or give the figure more room"))
    for n in svg.iter() if cfg.check_figure_palette else ():
        if any(m.tag == "clippath" for m in (n, *_above(n))):
            continue                    # a clip paints nothing
        fills = [_given(by, "fill") for _, by in _runs(n)] if n.tag == "text" else [n.attrs.get("stop-color")] if n.tag == "stop" else \
            [_given(n, "fill")] if n.tag in FIGURE_MARKS and n.tag != "line" else []
        name = f"<{n.tag}>" + (f" “{n.text()[:30]}”" if n.tag == "text" else "")
        for c in dict.fromkeys([*fills, *([_given(n, "stroke") or "none"] if n.tag in FIGURE_MARKS else [])]):
            hexed = parse_colour(c or "#000000")        # None for no paint and for a gradient, whose stops are read
            if hexed and hexed not in cfg.allowed_colours:
                what = f"in {c}" if c else f"sets no {'stop-color' if n.tag == 'stop' else 'fill'}, so it is filled in black"
                out.append((f"{cfg.rid}.palette", f"{slide.name}: the figure's {name} {what}, which is not in the palette"
                                                  + ("" if c else ": give it a palette colour" + (', or fill="none"' if n.tag in FIGURE_MARKS else ""))))
    return out


def _grammar(node, cfg):
    if node.tag == "a" and cfg.links and node.parent is not None and node.parent.tag == "p":
        return {}
    if node.tag == "section":
        return SECTION_STYLE
    if node.tag in ("h1", "h2", "p"):
        return TEXT_STYLE
    if node.tag == "div":
        return (CALLOUT_STYLE if cfg.links else LAYOUT_STYLE) if node.text() else MARK_STYLE
    if node.tag == "img" and cfg.links:
        return IMG_STYLE
    if node.tag == "aside":
        return {}
    return None


def _svg_markup(n):
    """What is wrong with one node of a drawn visual, as messages."""
    if n.tag not in SVG_SHAPES:
        return ["is outside what a drawn visual may hold"]
    (parents, attrs), extra = SVG_SHAPES[n.tag], SVG_OPTIONAL.get(n.tag, {})
    kids = [c.tag for c in n.children if isinstance(c, Node)]
    out = [] if n.parent.tag in parents else [f"inside a <{n.parent.tag}>: it belongs in a <{'> or a <'.join(parents)}>"]
    for k in sorted(set(attrs) ^ set(n.attrs) - set(extra)):
        out.append(f"carries {k}, which no drawn visual uses" if k in n.attrs
                   else f"sets no {k}, so a browser would guess it")
    out += [f"{k}={n.attrs[k]!r} is not a form a drawn visual uses" for k, form in {**attrs, **extra}.items()
            if k in n.attrs and not re.fullmatch(form, n.attrs[k] or "")]
    if n.tag == "svg" and not out and n.attrs["viewbox"] != f"0 0 {n.attrs['width']} {n.attrs['height']}":
        out.append(f"viewBox={n.attrs['viewbox']!r} scales a {n.attrs['width']} by {n.attrs['height']} drawing")
    if n.tag == "svg" and not (kids[:1] == ["title"] and kids.count("title") == 1 and "g" in kids):
        out.append("holds one <title>, first, and its groups")
    if n.tag == "g" and not (kids[:1] == ["rect"] and "text" in kids):
        out.append("is a tile, a row, a card or a step: a <rect> first, then the labels on it")
    if n.tag in ("title", "text"):
        if kids or not _own_text(n):
            out.append("holds text, and text only")
    elif _own_text(n):
        out.append(f"text “{_own_text(n)[:30]}” sits outside a label")
    return out


def markup_problems(slide, cfg):
    R = f"{cfg.rid}.markup"
    out = []
    for n in slide.section.iter():
        where = f"{slide.name}: <{n.tag}>"
        out += [(R, f"{where}: {f}") for f in n.faults]
        if n.tag != "aside" and _in_aside(n):
            out.append((R, f"{where} inside the note: a note is plain text"))
            continue
        if cfg.links and _in_figure(n):
            out += [(R, f"{slide.name}: {m}") for m in (figure_faults(n, cfg) if n is _svg_of(n) else ())]
            continue
        if cfg.links and _svg_of(n):
            out += [(R, f"{where} {m}") for m in _svg_markup(n)]
            continue
        grammar = _grammar(n, cfg)
        if grammar is None:
            out.append((R, f"{where} is outside what {cfg.a_slide} may use"))
            continue
        extra = set(n.attrs) - ATTRIBUTES.get(n.tag, {"style"})
        if extra:
            out.append((R, f"{where} carries {sorted(extra)}, which the estimate does not read"))
        for prop, value in n.style.items():
            pattern = grammar.get(prop)
            if pattern is None:
                out.append((R, f"{where}: {prop} is outside this tag's grammar"))
            elif not re.fullmatch(pattern, value):
                out.append((R, f"{where}: {prop}:{value} is not a form the estimate reads"))
        if n.tag == "img" and not ((n.attrs.get("src") or "").strip() and (n.attrs.get("alt") or "").strip()
                                   and "width" in n.style and "height" in n.style):
            out.append((R, f"{where} needs a src, an alt and a set width and height"))
        if n.tag == "a":
            if "href" not in n.attrs:
                out.append((R, f"{where} has no href"))
            kids = [c.tag for c in n.children if isinstance(c, Node)]
            if kids:
                out.append((R, f"{where} holds {kids}: a link holds text only"))
        if n.tag in ("h1", "h2", "p"):
            # A link is the one tag a statement may hold, and only where its grammar says (_grammar).
            kids = [c.tag for c in n.children if isinstance(c, Node) and not (c.tag == "a" and n.tag == "p" and cfg.links)]
            if kids:
                out.append((R, f"{where} holds {kids}: a title or statement holds text only"))
            if "font-size" not in n.style:
                out.append((R, f"{where} sets no size of its own, so its size would rest on inheritance"))
            ls = _px(n.style.get("letter-spacing", "0px")) or 0
            lo, hi = cfg.letter_spacing_px
            if not lo <= ls <= hi:
                out.append((R, f"{where}: letter-spacing {ls:g}px is outside {cfg.letter_spacing_px}"))
            lh = n.style.get("line-height", "1")
            if re.fullmatch(r"\d+(?:\.\d+)?", lh) and float(lh) < 1:
                out.append((R, f"{where}: line-height {lh} sets lines over each other"))
        elif n.tag in ("section", "div"):
            own = "".join(c for c in n.children if isinstance(c, str)).strip()
            if own:
                out.append((R, f"{where}: text “{own[:30]}” sits outside a paragraph or heading"))
    kids = [c for c in slide.section.children if isinstance(c, Node)]
    if slide.asides and kids and kids[-1].tag != "aside":
        out.append((R, f"{slide.name}: the <aside> is not the section's last child"))
    if len(slide.headings) != 1:
        out.append((R, f"{slide.name}: {len(slide.headings)} headings; {cfg.a_slide} has exactly one title"))
    if len(slide.asides) > 1:
        out.append((R, f"{slide.name}: {len(slide.asides)} notes; the runtime takes one <aside>"))
    if "background" not in slide.section.style:
        out.append((R, f"{slide.name}: the section paints no background"))
    pad = _box(slide.section.style, "padding")
    if min(pad) < cfg.margin:
        out.append((R, f"{slide.name}: section padding {pad} is under the {cfg.margin}px margin"))
    return out


def density_problems(slide, cfg):
    out = []
    if len(slide.words) > cfg.max_words:
        out.append((f"{cfg.rid}.words", f"{slide.name}: {len(slide.words)} words on screen (limit {cfg.max_words}) "
                                        "- cut it, or move it to the note"))
    if cfg.links and len(slide.label_words) > cfg.max_label_words:
        out.append((f"{cfg.rid}.words", f"{slide.name}: {len(slide.label_words)} words in its visual (limit "
                                        f"{cfg.max_label_words}) - fewer or shorter labels, or the detail on the page"))
    if len(slide.statements) > cfg.max_statements:
        out.append((f"{cfg.rid}.statements", f"{slide.name}: {len(slide.statements)} statements "
                                             f"(limit {cfg.max_statements})"))
    if len(slide.note) > cfg.max_note_chars:
        out.append((f"{cfg.rid}.runtime-limits", f"{slide.name}: a {len(slide.note)}-character note "
                                                 f"(the runtime's limit is {cfg.max_note_chars})"))
    elements = sum(1 for n in slide.section.iter() if n is not slide.section and not _in_aside(n))
    if elements > cfg.max_elements:
        out.append((f"{cfg.rid}.runtime-limits", f"{slide.name}: {elements} elements "
                                                 f"(the runtime's limit is {cfg.max_elements})"))
    return out


def link_problems(slide, cfg):
    """A commodore's links, as a slide alone can judge them: each starts with a configured prefix
    (https, by default). Whether its URL is the document's or the sidecar's is the checker's question
    (check_commodore), since a slide has neither around it."""
    if not cfg.links:
        return []
    return [(f"{cfg.rid}.links", f"{slide.name}: a link to {n.attrs.get('href')!r}, not one starting "
                                 f"{' or '.join(cfg.link_prefixes)}")
            for n in slide.nodes if n.tag == "a" and not (n.attrs.get("href") or "").startswith(cfg.link_prefixes)]


def image_src_problem(src, cfg):
    """Why an image's source cannot stand on a commodore slide, or None: https on `publish.asset_host`, and nothing
    in the URL that an attribute or a browser could read another way."""
    host = cfg.publish["asset_host"]
    if not host:
        return "publish.asset_host is not set, and an image loads from that host alone"
    if not src.startswith(f"https://{host}/"):
        return f"an image loads by https from publish.asset_host ({host}) alone"
    if re.search(r"[\s\"'`<>\\\x00-\x1f\x7f]", src):
        return "write a space, a quote, an angle bracket or a backslash in a URL as its % code"
    return None


def image_problems(slide, cfg):
    if not cfg.links:
        return []
    found = [(n.attrs.get("src") or "", image_src_problem(n.attrs.get("src") or "", cfg))
             for n in slide.nodes if n.tag == "img"]
    return [(f"{cfg.rid}.image", f"{slide.name}: an image from {src[:80]!r}: {why}") for src, why in found if why]


# What a painted part of a drawing is called where its colour is too faint.
DRAWN_PARTS = {"rect": "tile or card edge", "line": "line", "polygon": "arrow", "circle": "dot"}


def _is_edge(n):
    """Whether a box or a dot shows as the edge of the next one, drawn on it and inside it: a card's, a hollow dot's. A
    table's gap is followed by a box beside it."""
    kids = [c for c in n.parent.children if isinstance(c, Node)]
    inner = next(iter(kids[kids.index(n) + 1:]), None)
    if inner is None or inner.tag != n.tag or n.tag not in ("rect", "circle"):
        return False
    a, b = ({k: float(v) for k, v in m.attrs.items() if re.fullmatch(NUM, v)} for m in (n, inner))
    if n.tag == "circle":
        return (a["cx"], a["cy"]) == (b["cx"], b["cy"]) and b["r"] < a["r"]
    return (a["x"] < b["x"] and a["y"] < b["y"] and b["x"] + b["width"] < a["x"] + a["width"]
            and b["y"] + b["height"] < a["y"] + a["height"])


def visual_problems(slide, cfg):
    """A drawn visual's rules, read from the slide (markup_problems held its grammar first): every colour in the
    palette; a label at the label floor or over it, legible on its box and inside it (the last <rect> before it in its
    group: a tile, a cell, a line's own); a mark that carries meaning (an arrow, a rule, a dot, a card's edge, any other
    fill but a ground) at the mark contrast on the slide's ground; nothing past the drawing's edge.
    Parts moved onto each other, or a line thinned to nothing, are a hand's edit: deck.generator-drift's."""
    out = []
    sent = cfg.layout["commodore"]
    grounds = {parse_colour(c) for c in (cfg.layout["paper"], cfg.layout["raised"], sent["tint"], sent["screen"])}

    def outside(points, x, y, w, h):
        return any(not (x - 0.5 <= a <= x + w + 0.5 and y - 0.5 <= b <= y + h + 0.5) for a, b in points)
    for svg in (n for n in slide.nodes if n.tag == "svg") if cfg.links else ():
        if _in_figure(svg):
            out += figure_problems(svg, slide, cfg)
            continue
        width, height = float(svg.attrs["width"]), float(svg.attrs["height"])
        for n in svg.iter():
            paint = parse_colour(n.attrs.get("fill") or n.attrs.get("stroke"))
            if not paint:
                continue
            if paint not in cfg.allowed_colours:
                out.append((f"{cfg.rid}.palette", f"{slide.name}: <{n.tag}> in {paint}, which is not in the palette"))
            at = {k: float(v) for k, v in n.attrs.items() if re.fullmatch(NUM, v)}
            if n.tag == "text":
                words_, px = n.text(), at["font-size"]
                before = n.parent.children[:n.parent.children.index(n)]
                box = [c for c in before if isinstance(c, Node) and c.tag == "rect"][-1]
                x, y, w, h = (float(box.attrs[k]) for k in ("x", "y", "width", "height"))
                if px < cfg.label_px:
                    out.append((f"{cfg.rid}.type-floor", f"{slide.name}: label “{words_[:30]}” renders at {px:g}px (the "
                                                         f"label floor is {cfg.label_px}px)"))
                ground = parse_colour(box.attrs["fill"])
                need = cfg.large_text_contrast if px >= cfg.large_text_px else cfg.text_contrast
                if contrast(paint, ground) < need:
                    out.append((f"{cfg.rid}.contrast", f"{slide.name}: label “{words_[:30]}” in {paint} on {ground} is "
                                                       f"{contrast(paint, ground):.2f}:1 at {px:g}px (needs {need}:1)"))
                wide = screen_width(words_, px, int(n.attrs["font-weight"])) if "font-family" in n.attrs else \
                    label_width(words_, px, cfg, int(n.attrs["font-weight"]), _family(n))
                left = at["x"] - wide * {"middle": 0.5, "end": 1}.get(n.attrs.get("text-anchor"), 0)
                if outside([(left, at["y"] - px * 0.7), (left + wide, at["y"])], x, y, w, h):
                    out.append((f"{cfg.rid}.fit.width", f"{slide.name}: label “{words_[:30]}” runs past its box"))
                continue
            if n.tag == "rect":
                points = [(at["x"], at["y"]), (at["x"] + at["width"], at["y"] + at["height"])]
            elif n.tag == "line":
                points = [(at["x1"], at["y1"]), (at["x2"], at["y2"])]
            elif n.tag == "circle":
                points = [(at["cx"] - at["r"], at["cy"] - at["r"]), (at["cx"] + at["r"], at["cy"] + at["r"])]
            else:
                points = [tuple(map(float, p.split(","))) for p in n.attrs["points"].split(" ")]
            if outside(points, 0, 0, width, height):
                out.append((f"{cfg.rid}.fit.width", f"{slide.name}: a <{n.tag}> runs past its drawing's edge"))
            ground = _ground(svg)
            kids = [c for c in n.parent.children if isinstance(c, Node)]
            hole = n.tag == "circle" and kids.index(n) > 0 and _is_edge(kids[kids.index(n) - 1])
            # A bar is painted after its label/value boxes, to the left of the value. A table's trailing gap is to its right.
            bar = (n.tag == "rect" and len(kids) == 5 and kids[-1] is n and kids[-2].tag == "text"
                   and kids[-3].tag == "rect" and at["x"] < float(kids[-3].attrs["x"]))
            ground_only = paint in grounds and (n.tag == "rect" and not _is_edge(n) and not bar or hole)
            if not ground_only and contrast(paint, ground) < cfg.mark_contrast:
                part = "bar" if bar else DRAWN_PARTS[n.tag]
                out.append((f"{cfg.rid}.contrast", f"{slide.name}: a drawn {part} in {paint} "
                                                   f"on {ground} is {contrast(paint, ground):.2f}:1 (needs {cfg.mark_contrast}:1)"))
    return out


def slide_links(slide):
    """(text, href) of every link on a slide, in order."""
    return [(n.text(), n.attrs.get("href") or "") for n in slide.nodes if n.tag == "a"]


# ------------------------------------------------------------------------------------------------
# Is the headline a message or a topic?
# ------------------------------------------------------------------------------------------------
#
# Khosla, Alley and Doumont agree that a title states the slide's message. In the first deck this
# method was built for, most titles were topics, and nothing caught it. Telling a clause from a label exactly needs a parser, so this is a heuristic, and says
# so. It catches the two shapes a topic title takes in practice:
#   - a bare noun phrase, with no verb at all: "The budget", "Next week", "The shortfall";
#   - a wh-label, which holds a verb but asserts nothing: "Where things stand", "What members get".
# A headline passes when no wh-word comes before its verb (a question, ending "?", is allowed) and
# it holds a verb from the lexicon below where a verb can stand. An auxiliary counts anywhere. An
# -s or -ed form counts after a word, but not first ("Changes", "Measured results" are labels) and
# not after a determiner ("The costs"). A base form counts first only when an object follows, as in
# an imperative ("Fix the queue first", not "Test results"), and otherwise after a subject pronoun,
# a modal or a plural noun ("Members get three things", "Reviews matter"); after "the", "a" or "our" it
# is a noun ("The record"). An assertion whose verb is missing from the lexicon fails with a message
# saying so: add the verb (`extra_verbs` in the config). That false alarm is the price of having no
# dependency, and it fails loud, never silently.

WH = {"what", "where", "when", "why", "how", "who", "which", "whose"}
SUBJECTS = {"i", "we", "you", "they", "nobody", "everyone", "everybody", "nothing", "everything", "people"}
# a subject that is also a noun: `People review cycle` is a label, `People review the cycle` a message
NOUN_SUBJECTS = {"nobody", "everyone", "everybody", "nothing", "everything", "people"}
OBJECTS = {"it", "us", "them", "me", "him", "everything", "nothing", "what"}
DETERMINERS = {"the", "a", "an", "this", "that", "these", "those", "our", "your", "their", "its", "my",
               "his", "her", "one", "no", "each", "every", "any", "some"}
AUXILIARIES = {
    "is", "are", "was", "were", "be", "been", "am", "isn't", "aren't", "wasn't", "weren't",
    "has", "have", "had", "hasn't", "haven't", "hadn't",
    "does", "do", "did", "doesn't", "don't", "didn't",
    "can", "could", "will", "would", "shall", "should", "may", "might", "must",
    "can't", "cannot", "won't", "wouldn't", "shouldn't", "mustn't",
}
MODALS = {"can", "could", "will", "would", "shall", "should", "may", "might", "must", "do", "does",
          "did", "don't", "doesn't", "didn't", "can't", "cannot", "won't"}
CONJUNCTIONS = {"and", "or", "but", "nor"}
# A word ending in s that is singular, not a plural subject: "Status check" is a label.
NOT_PLURAL = ("ss", "us", "is")
# Content verbs, base form. Regular -s and -ed forms are derived; irregular ones are listed.
VERBS = {
    "add", "arrive", "ask", "beat", "become", "begin", "block", "build", "buy", "change", "check",
    "come", "cost", "cut", "decide", "deliver", "drop", "end", "fail", "find", "finish", "fit",
    "get", "give", "go", "grow", "guard", "hold", "keep", "know", "land", "last", "lead", "leave",
    "let", "lose", "make", "matter", "mean", "measure", "miss", "move", "need", "order",
    "pass", "pay", "prove", "put", "reach", "read", "record", "remain", "run", "save", "say", "see",
    "sell", "send", "ship", "show", "spend", "stand", "start", "stay", "stop", "take", "test", "tell",
    "think", "turn", "wait", "want", "win", "work", "wreck", "write",
}
IRREGULAR = {
    "beat": ["beaten"], "become": ["became"], "begin": ["began", "begun"], "build": ["built"],
    "buy": ["bought"], "come": ["came"], "find": ["found"], "get": ["got", "gotten"],
    "give": ["gave", "given"], "go": ["goes", "went", "gone"], "grow": ["grew", "grown"],
    "hold": ["held"], "keep": ["kept"], "know": ["knew", "known"], "lead": ["led"], "leave": ["left"],
    "lose": ["lost"], "make": ["made"], "mean": ["meant"], "pay": ["paid"], "run": ["ran"],
    "say": ["said"], "see": ["saw", "seen"], "sell": ["sold"], "send": ["sent"], "show": ["shown"],
    "spend": ["spent"], "stand": ["stood"], "take": ["took", "taken"], "tell": ["told"],
    "think": ["thought"], "win": ["won"], "write": ["wrote", "written"],
    # Past tense the same as the base form: no -ed form at all.
    "cost": [], "cut": [], "let": [], "put": [], "read": [],
}


def _inflected(verbs):
    """The -s form and the past of every verb. An irregular verb takes its listed forms only (a
    first version derived "seed" from see and "cuted" from cut); a short verb ending
    consonant-vowel-consonant doubles its last letter (drop, dropped)."""
    out = set()
    for v in verbs:
        out.add(v + ("es" if v.endswith(("s", "sh", "ch", "x", "o")) else "s"))
        if v in IRREGULAR:
            out.update(IRREGULAR[v])
        elif v.endswith("e"):
            out.add(v + "d")
        elif re.fullmatch(r"[^aeiou]*[aeiou][^aeiouwxy]", v):
            out.add(v + v[-1] + "ed")
        else:
            out.add(v + "ed")
    return out - verbs


# The plan verbs (renders-plan S2): a plan's steps open with them ("Book the hall", "Approve the cap").
# They count in their base form only. Their -s forms are as often plural nouns ("Budget totals by
# region", "Release notes"), and a label read as a message is the one mistake this rule may not make;
# a sentence that needs one ("The board approves $6,400") adds it through extra_verbs. Many are nouns
# too ("Sales review by region", "Q4 sales plan"), so after a plural word one counts only when an object
# follows it (`_object_of`): "Two steps close the gap" passes, "Next steps plan", "Ops plan for Q3" and
# "Sales review this week" stay labels.
PLAN_VERBS = {
    "align", "approve", "automate", "backfill", "book", "cap", "close", "complete", "confirm", "count",
    "cut", "deploy", "double", "eliminate", "enable", "enforce", "expand", "extract", "fix", "fund",
    "gate", "halve", "hire", "host", "implement", "install", "launch", "limit", "link", "lock", "lower",
    "merge", "migrate", "monitor", "open", "pair", "patch", "pause", "pin", "plan", "publish", "raise",
    "reduce", "release", "remove", "render", "rent", "replace", "replay", "restore", "retire", "retry",
    "review", "roll", "route", "schedule", "scope", "serve", "set", "settle", "shrink", "sign",
    "simplify", "slice", "split", "staff", "stage", "store", "switch", "target", "total", "track",
    "train", "trim", "unblock", "update", "upgrade", "validate", "verify", "wire",
} - VERBS
NUMBER_WORDS = {"two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
                "twenty", "thirty", "forty", "fifty", "hundred"}
# What may follow a verb read on a plan's shape, its object: a determiner or a pronoun ("close the gap");
# where a noun is as likely (a plan verb after a plural word: "Sales review by region"), nothing else.
# Otherwise also a number, a date or money, a short adverb, or a preposition that a determiner, a number
# or money follows ("ship by 14 March", never "cost by region"). A determiner before a time word opens a
# time phrase, not an object ("Sales review this week").
PREPOSITIONS = {"by", "on", "in", "at", "to", "for", "from", "under", "within", "before", "after", "across",
                "over", "with", "into"}
ADVERBS = {"first", "next", "together", "less", "more", "late", "early"}
TIME_DETERMINERS = {"this", "next", "last", "each", "every", "that"}
TIME_WORDS = {"week", "weeks", "month", "months", "quarter", "quarters", "year", "years", "day", "days", "weekend",
              "morning", "evening", "night", "sprint", "season", "spring", "summer", "autumn", "fall", "winter",
              "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"}
# a number ends on a digit: `May 12.` and `May 12, 2027` give `12`, never `12.` or `12,`
TITLE_TOKEN = re.compile(r"\d{4}-\d{2}(?:-\d{2})?\b|\$?\d(?:[\d,.]*\d)?[KMBkmb%]?|[A-Za-z][A-Za-z’'-]*")
MONEY_TOKEN = re.compile(r"\$.*|\d.*[KMBkmb]")
MONEY_WORD = "#money"                   # money stands as a word in a title, as main read `$3.6K`'s K
DAY = re.compile(r"(?:[1-9]|[12]\d|3[01])")
YEAR = re.compile(r"(?:19|20)\d\d")
KICKER_SEP = re.compile(r"\s*(?::|[—–]|(?<=\s)-(?=\s))\s*")   # what sets a kicker apart


def _is_number(raw):
    return raw[0] in "$0123456789" or raw.lower() in NUMBER_WORDS


# the words a date follows (`on 12 May`, `by 12 May`): a number after one is a day, never a label's number
DATE_WORDS = {"on", "by", "from", "until", "till", "before", "after", "since", "to", "through", "in", "for", "and", "or"}


def _month_may(raws, k, verbs=()):
    """Whether raws[k], a `May`, is the month: capitalised, after a day (`12 May`) or before one in a
    title's body (`from May 12`). `Step 3 may slip a week` keeps its auxiliary, and so does a Title Case
    `Step 3 May Slip a Week`: after a label's number (no date word before it), a `May` a verb or a
    capitalised word follows is the auxiliary; `Launch on 12 May Ahead of the Fair` keeps its month."""
    if raws[k] != "May":
        return False
    before = raws[k - 1] if k else ""
    after = raws[k + 1] if k + 1 < len(raws) else ""
    if DAY.fullmatch(before):
        label = k >= 2 and raws[k - 2].lower() not in DATE_WORDS
        return not (label and after and (after.lower() in verbs or after[:1].isupper()))
    return bool(k and DAY.fullmatch(after))


def _object_of(raws, k, strict=False):
    """Whether what follows raws[k] is the object a verb takes, not a noun after a noun (above)."""
    if k + 1 >= len(raws):
        return False
    nxt, after = raws[k + 1], (raws[k + 2] if k + 2 < len(raws) else "")
    low = nxt.lower()
    if low in DETERMINERS:
        return not (low in TIME_DETERMINERS and after.lower() in TIME_WORDS)
    if low in OBJECTS | SUBJECTS:
        return True
    if strict:
        return False
    rest = raws[k + 2:]
    # a closing year, a month with no day, and a time phrase are no object: `Phases 1 and 2 cost 2026`,
    # `Weeks 1 and 2 plan March 2027` and `Sprints 3 and 4 plan next week` are labels, as `… this week` is
    if re.fullmatch(r"(?:19|20)\d\d(?:-\d{2})?", nxt) and all(re.fullmatch(r"(?:19|20)\d\d(?:-\d{2})?", r) for r in rest):
        return False
    if nxt in MONTHS:
        return bool(DAY.fullmatch(after))
    if low in ADVERBS:
        return not (low in TIME_DETERMINERS and (not after or after.lower() in TIME_WORDS))
    if _is_number(nxt):
        return True
    if low in PREPOSITIONS and after:
        return (after[0] in "$0123456789"
                or (after in MONTHS and k + 3 < len(raws) and bool(DAY.fullmatch(raws[k + 3])))
                or (after.lower() in DETERMINERS and _object_of(raws, k + 1)))
    return False


def _numbered(raws, k, verbs):
    """Whether raws[k], a base verb, follows a plural head and its numbers (`Steps 1 and 2 ship`) and
    is followed by what a verb takes, not by a noun (`Phases 1 and 2 cost summary` is a label)."""
    if raws[k].lower() not in verbs or k < 2 or k + 1 >= len(raws):
        return False
    j, numbers = k - 1, 0
    while j >= 0 and (_is_number(raws[j]) or raws[j].lower() in CONJUNCTIONS):
        numbers += _is_number(raws[j])
        j -= 1
    head = raws[j].lower() if j >= 0 else ""
    if not (numbers and len(head) > 1 and head.endswith("s") and not head.endswith(NOT_PLURAL)
            and head not in DETERMINERS | AUXILIARIES):
        return False
    return _object_of(raws, k)


_DEFAULT_LEXICON = None
_PLAN_FORMS = None                      # the plan verbs' -s and past forms, for a kicker's head


def headline_problem(headline, cfg=None, _head=0):
    """None when the headline reads as a message; else why it reads as a topic."""
    global _DEFAULT_LEXICON
    if cfg is None:
        _DEFAULT_LEXICON = _DEFAULT_LEXICON or (VERBS | PLAN_VERBS, AUXILIARIES | _inflected(VERBS))
        verbs, finite = _DEFAULT_LEXICON
        nouny = PLAN_VERBS
    else:
        verbs, finite = cfg.verbs, cfg.finite
        nouny = PLAN_VERBS - getattr(cfg, "extra_verbs", set())   # a verb the config names is a verb
    # A hyphenated compound is one word: "to-do" and "must-have" are not "do" and "have". Numbers and
    # money are tokens of their own for the numbered subject and the month; the rules below read words.
    raws = [r.strip("-").replace("’", "'") for r in TITLE_TOKEN.findall(headline) if r.strip("-")]
    at = [k for k, r in enumerate(raws) if r[0].isalpha() or MONEY_TOKEN.fullmatch(r)]
    tokens = [raws[k].lower() if raws[k][0].isalpha() else MONEY_WORD for k in at]
    if not [t for t in tokens if t != MONEY_WORD]:
        return "no headline"
    # A short head before a colon is a kicker, not the sentence ("Plan: the next three months", "Plan A:
    # the booking page"): the title is judged by what follows it, which must state the message itself.
    # A colon or a dash, spaced or not ("Plan—the next three months"; a hyphen only between spaces, as
    # "to-do" is one word), sets it apart, unless a digit stands on both sides ("8:30" is a time, "Release
    # 1 - 2" a range). Only a head that names a plan word the config does not call a verb, and is no clause
    # of its own, a verb form after its subject: "Members left: 12 of 40", "Plan held: 3 of 4" and "Revenue
    # grew: $3.6K" are sentences, as on main, while "Costs review:" ends on its plan word and is a kicker.
    global _PLAN_FORMS
    _PLAN_FORMS = _PLAN_FORMS or _inflected(PLAN_VERBS)
    kicker = next((m for m in KICKER_SEP.finditer(headline) if headline[m.end():]
                   and not (headline[:m.start()][-1:].isdigit() and headline[m.end()].isdigit())), None)
    head, rest = (headline[:kicker.start()], headline[kicker.end():]) if kicker else (headline, "")
    head_list = [w.lower().replace("’", "'") for w in re.findall(r"[A-Za-z][A-Za-z’'-]*", head)]
    head_words = set(head_list)
    clause = len(head_list) == 2 and head_list[-1] in (finite | _PLAN_FORMS | AUXILIARIES) and head_list[-1] not in nouny
    clause = clause or bool(head_words & AUXILIARIES)       # `Can't launch: no hall until April`
    # a pronoun and its verb are a clause, a plan verb's base form included: `We launch — on 12 May`
    clause = clause or (len(head_list) == 2 and head_list[0] in SUBJECTS - NOUN_SUBJECTS)
    if kicker and len(head_words) <= 2 and head_words & nouny and not clause:
        why = headline_problem(rest.strip(), cfg, len(head_list))
        if why == "no headline":
            why = f"“{rest.strip()}” has no verb, so it names a topic: state the message"
        return why and why.replace(f"“{rest.strip()}”", f"“{headline}”", 1)
    question = headline.rstrip().endswith("?")
    # Two words with no auxiliary are a label however they parse: "Rent costs", "Test runs",
    # "Money left". A message title is a sentence, and a sentence that short needs its "is".
    short = len(tokens) + _head < 3
    known = None                        # the first verb the lexicon knows, for the refusal's message
    for i, t in enumerate(tokens):
        prev = tokens[i - 1] if i else None
        if prev == "may" and _month_may(raws, at[i - 1], verbs):
            prev = MONEY_WORD           # `12 May review`: the month is no modal before the noun
        nxt = tokens[i + 1] if i + 1 < len(tokens) else None
        # a closing figure is no end ("Late returns reached 26"), but a closing year is: "Venue costs 2026"
        # is a chart's label
        after = raws[at[i] + 1:]
        last = not after or all(re.fullmatch(r"(?:19|20)\d\d(?:-\d{2}){0,2}", r) for r in after)
        if t in WH and not question:
            return f"“{headline}” is a wh-label, a topic: say what is true about it"
        if t == "may" and _month_may(raws, at[i], verbs):
            continue                    # `12 May` is a date, not the auxiliary
        if t in AUXILIARIES:
            return None
        if (t in verbs or (t in finite and i)) and t not in AUXILIARIES and prev not in DETERMINERS:
            # after `the` it is a noun ("The plan slipped"), not a misplaced verb; an -s or -ed form
            # first is a noun too ("Costs rose $3,600"), so the refusal names no verb there
            known = known or (t, i)
        if short:
            continue
        # An -s or -ed form after a word, not after a determiner or "and", and not closing the
        # title, where it is a plural noun ("Risks and asks") or a participle ("money left").
        if t in finite and i and not last and prev not in DETERMINERS | CONJUNCTIONS:
            return None
        if t in verbs and (
            (i == 0 and (nxt in DETERMINERS or nxt in OBJECTS)
             and (t not in nouny or _object_of(raws, at[i], strict=True)))
            or (i and ((prev in SUBJECTS and (prev not in NOUN_SUBJECTS or t not in nouny
                                              or _object_of(raws, at[i], strict=True)))
                       or prev in MODALS
                       or (prev.endswith("s") and not prev.endswith(NOT_PLURAL)
                           and prev not in DETERMINERS | AUXILIARIES
                           and (t not in nouny or (len(prev) > 1 and _object_of(raws, at[i], strict=True))))))
            or _numbered(raws, at[i], verbs)
        ):
            return None
    if short:
        return (f"“{headline}” is a label: a title that short needs its verb and an “is” or a subject and "
                "an object; state the message as a sentence")
    if known:
        # renders S7 (a): the verb is known, so extra_verbs changes nothing; say where it must sit
        known, at_i = known
        if known in verbs and at_i == 0:
            return (f"“{headline}” names a topic: it opens with “{known}”, which reads as a label unless "
                    f"“the”, “a”, “our” or a pronoun follows it; say who does it (“We {known} …”), "
                    f"or write “{known.capitalize()} the …”"
                    + ("; or, if another word is the verb, add it to admiral.extra_verbs"
                       if known in nouny else ""))   # `Store sales rose 12%`: the noun reading stands
        example = f"“We {known} …”, " if known in verbs else ""
        before = raws[at[at_i] - 1].lower() if at[at_i] else ""
        j = at[at_i] - 1
        while j >= 0 and (_is_number(raws[j]) or raws[j].lower() in CONJUNCTIONS):
            j -= 1
        if j >= 0 and j < at[at_i] - 1 and len(raws[j]) == 1:
            return (f"“{headline}” names a topic: “{raws[j]}{raws[j + 1]}” names a step, not who does it; say who "
                    f"does it (“Step {raws[j + 1]} …”, “We {known} …”)")
        if (before and _is_number(before)) or (before.endswith("s") and not before.endswith(NOT_PLURAL)
                                  and before not in DETERMINERS | AUXILIARIES | CONJUNCTIONS):
            # a subject stands before it (`Steps 1 and 2 ship in March`): what follows is no object
            extra = (f"; or, if “{known}” is the verb here, add it to admiral.extra_verbs"
                     if known in nouny else "")
            what = "a pronoun, a number or a day and month" if _is_number(before) else "“our” or a pronoun"
            return (f"“{headline}” names a topic: what follows “{known}” does not read as what it acts on; "
                    f"follow it with “the”, “a”, {what} (“… {known} the …”){extra}")
        if at[at_i] == len(raws) - 1 and before and before not in DETERMINERS and known in finite:
            return (f"“{headline}” names a topic: “{known}” ends the title, where it reads as a plural noun or a "
                    f"participle; give it what follows (“{headline} at …”, “{headline} until …”)")
        return (f"“{headline}” names a topic: “{known}” is a verb this rule knows, with no subject before it; "
                f"say who does it ({example}“The board …”, “Steps 1 and 2 …”), or, if another word is the verb, "
                "add it to admiral.extra_verbs")
    return (f"“{headline}” has no verb, so it names a topic: state the message "
            "(if it does, add its verb to admiral.extra_verbs in the config)")


def title_problems(slide, key, cfg):
    """The headline rule, unless headline_exempt names this slide. key is "<stem>/<slide id>"."""
    if key in cfg.headline_exempt:
        return []
    why = headline_problem(slide.headline, cfg)
    return [(f"{cfg.rid}.title", f"{slide.name}: {why}")] if why else []


# ------------------------------------------------------------------------------------------------
# Contrast
# ------------------------------------------------------------------------------------------------

def parse_colour(value):
    """'#rgb', '#rrggbb' or 'rgb(r, g, b)' as '#rrggbb'; None for anything else."""
    if not value:
        return None
    value = value.strip().lower()
    m = re.fullmatch(r"#([0-9a-f]{3}|[0-9a-f]{6})", value)
    if m:
        h = m.group(1)
        return "#" + ("".join(c * 2 for c in h) if len(h) == 3 else h)
    m = re.fullmatch(r"rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)", value)
    if m:
        return "#" + "".join(f"{int(x):02x}" for x in m.groups())
    return None


def _channel(c):
    c /= 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def luminance(hexval):
    h = parse_colour(hexval)[1:]
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * _channel(r) + 0.7152 * _channel(g) + 0.0722 * _channel(b)


def contrast(a, b):
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def _paint(node):
    """The colour a node paints behind itself, if any."""
    return parse_colour(node.style.get("background", "").split()[0] if node.style.get("background") else None)


def _ground(node):
    """The colour behind a node: the nearest ancestor that paints one."""
    n = node.parent
    while n is not None:
        p = _paint(n)
        if p:
            return p
        n = n.parent
    return None


def _border_colour(style):
    for key in ("border", "border-top", "border-bottom", "border-left", "border-right"):
        if key in style:
            for part in style[key].split():
                c = parse_colour(part)
                if c:
                    return c
    return None


def _nearest_text_block(node):
    n = node.parent
    while n is not None:
        if n.tag in TEXT_TAGS:
            return n
        n = n.parent
    return None


def contrast_problems(slide, cfg):
    """Membership of the palette is not legibility: two allowed colours can pair at 1.5:1."""
    R = f"{cfg.rid}.contrast"
    out = []
    for n in slide.nodes:
        if _svg_of(n):
            continue                    # visual_problems reads a drawing on the ground its tile paints
        own_text = _own_text(n)
        if own_text and n.tag not in ("section", "div"):
            fg = parse_colour(n.inherited("color"))
            bg = _paint(n) or _ground(n)
            if fg is None or bg is None:
                out.append((R, f"{slide.name}: cannot read the colours of <{n.tag}> “{own_text[:30]}”"))
                continue
            block = n if n.tag in TEXT_TAGS else _nearest_text_block(n)
            px = font_px(block) if block else TAG_DEFAULTS["p"][0]
            need = cfg.large_text_contrast if px >= cfg.large_text_px else cfg.text_contrast
            ratio = contrast(fg, bg)
            if ratio < need:
                out.append((R, f"{slide.name}: {fg} text on {bg} is {ratio:.2f}:1 at {px:g}px (needs {need}:1)"))
        if n.tag == "div":                  # a mark, or a callout: its ground is only what its text is read on
            fill, ground = None if n.text() else _paint(n), _ground(n)
            if fill and ground and contrast(fill, ground) < cfg.mark_contrast:
                out.append((R, f"{slide.name}: a mark in {fill} on {ground} is {contrast(fill, ground):.2f}:1 "
                               f"(needs {cfg.mark_contrast}:1)"))
            edge = _border_colour(n.style)
            if edge and ground and contrast(edge, ground) < cfg.mark_contrast:
                out.append((R, f"{slide.name}: an outline in {edge} on {ground} is {contrast(edge, ground):.2f}:1 "
                               f"(needs {cfg.mark_contrast}:1)"))
    return out


def colour_problems(slide, cfg):
    """Membership of the palette, in hex only, read from the style values themselves. A colour
    function or a CSS name carries no hex, so a hex scan alone cannot see it: any word in a colour
    property but `solid` is refused, in any case. Scanning style values rather than the raw file
    also keeps `&#160;` from being read as a colour."""
    R = f"{cfg.rid}.palette"
    out = []
    for n in slide.nodes:
        for prop, value in n.style.items():
            out += [(R, f"{slide.name}: colour {h} is not in the palette")
                    for h in re.findall(r"#[0-9a-fA-F]{3,8}\b", value) if parse_colour(h) not in cfg.allowed_colours]
            if prop in ("color", "background", "border") or "color" in prop:
                out += [(R, f"{slide.name}: {prop}:{value} - {cfg.rid} slides name colours in hex only")
                        for word in re.findall(r"(?<![#\w])[A-Za-z][A-Za-z-]*", value)
                        if word.lower() not in ("solid", "px")][:1]
    return out


# ------------------------------------------------------------------------------------------------
# Does it fit?
# ------------------------------------------------------------------------------------------------
#
# Nothing scrolls on the Slides runtime. An over-full slide squeezes its boxes and each squeezed
# text box shrinks its own text, down to `shrink_floor` (60%) of its size (styles.md, "Rendering
# semantics"). So a slide that overflows does not spill where someone would see it: it quietly sets
# a 68 px statement at about 41 px, under the 60 px floor this format exists to hold. The estimate
# below catches that before the build writes the slide.
#
# Widths come from the face itself when it has been measured (`pitch calibrate glyphs` writes the
# table, in thousandths of an em, from canvas measureText at 1000 px in Chrome). The Slides type's
# own figure, 0.6 em a character, is its check for "the longest word fits"; for wrapping it
# overstates bold lower case by about 10% on the face first measured. Any face not measured falls
# back to it, which over-wraps: safe, never the reverse. Text wraps only at spaces (format.md).
#
# Summed glyph widths ignore kerning. Against Chrome's kerned widths for 400 strings of prose, the
# sums ran from 0.46% narrow to 1.49% wide (median 0.19% wide), so the estimate is held to a box
# `wrap_margin` (0.5%) narrower than the real one: it may wrap a line Chrome would not, never the
# reverse. Checked on 300 random lines at 60-150 px, weights 400-800, spacing 0 to -5 px: of the
# 273 with no over-long word, 248 broke exactly as Chrome did; the other 25 broke a word early
# somewhere, and 12 of those ran to one line more; none ran to fewer lines than Chrome's.
#
# A commodore's link is an <a> inside its statement with no style of its own (the grammar's
# widening for text): Node.text() joins an inline tag's text to its paragraph's with no separator, and the
# wrap reads the paragraph's face, size, weight and spacing, which the link inherits. So a link is
# measured as the run of text it is; its underline takes no width.


def _family(node):
    fam = node.inherited("font-family") or ""
    return fam.split(",")[0].strip().strip("'\"")


def _weight(node):
    own = node.style.get("font-weight")
    if own is None and node.tag in ("h1", "h2", "h3"):
        return TAG_DEFAULTS[node.tag][1]
    w = own or node.inherited("font-weight") or "400"
    return 700 if w == "bold" else 400 if w == "normal" else int(w)


def text_px(text, px, cfg, weight=400, family="", letter_spacing=0.0):
    """The advance width of a run of text, in px, as the browser would set it on one line."""
    table = None
    if cfg.glyphs and family == cfg.face_family:
        table = cfg.glyphs[min(cfg.glyphs, key=lambda w: abs(w - weight))]
    fallback = cfg.fallback_em * 1000
    total = 0.0
    for ch in text.replace(NBSP, " "):
        em = table.get(ch, fallback) if table else fallback
        total += em / 1000 * px + letter_spacing
    return total


# A drawn label is one line that never wraps and that its box would clip, so its width is estimated high. A measured
# glyph's width is the table's. Any other is the fallback's, but for the glyphs known to run wider in Arial, the wider
# of its bold and regular (Helvetica's metrics, and Liberation Sans's past Latin, which Arial's match); an accented
# letter is as wide as its base letter at least. A letter of a script with no capitals (Arabic, Tamil, Thai) takes a
# whole em: a guess, high for most and short for the widest, so such a slide wants a look. The symbols Arial draws at 0.27
# to 0.61 em take the fallback, and every other symbol and full-width character a whole em, but for an emoji: a colour
# font draws it wider than its size (Noto's at 1.245 em), so it takes 1.4.
LABEL_SLACK = 115                       # per cent
GLYPH_WIDTHS = {
    "A": 722, "B": 722, "C": 722, "D": 722, "E": 667, "F": 611, "G": 778, "H": 722, "I": 278, "J": 556, "K": 722,
    "L": 611, "M": 833, "N": 722, "O": 778, "P": 667, "Q": 778, "R": 722, "S": 667, "T": 611, "U": 722, "V": 667,
    "W": 944, "X": 667, "Y": 667, "Z": 611, "m": 889, "w": 778, "%": 889, "&": 722, "@": 1015,
    "Æ": 1000, "Œ": 1000, "æ": 889, "œ": 944, "¼": 834, "½": 834, "¾": 834, "©": 737, "®": 737,
    "Ơ": 857, "Ư": 854, "ơ": 711, "ư": 724, "ď": 719, "₩": 944, "₪": 884, "№": 1115,
    "Έ": 853, "Ή": 906, "Ό": 825, "Ύ": 927, "Ώ": 838, "Μ": 833, "Φ": 821, "Ψ": 835, "Ω": 802, "π": 766, "φ": 715, "ψ": 753, "ω": 845,
    "Ж": 923, "М": 833, "Ф": 854, "Ш": 1005, "Щ": 1019, "Ъ": 870, "Ы": 979, "Ю": 1031, "Љ": 1094, "Њ": 1062, "Ћ": 875,
    "Ђ": 885, "ж": 709, "м": 740, "ф": 875, "ш": 833, "щ": 844, "ъ": 729, "ы": 854, "ю": 854, "љ": 969, "њ": 906,
    "\u2014": 1000, "\u2015": 1000, "\u2026": 1000, "\u2030": 1000}
NARROW_SYMBOLS = ("\u2191\u2193\u2195\u2202\u2206\u2212\u221a\u222b\u2248\u2260\u2261\u2264\u2265"
                  "\u25a0\u25a1\u25aa\u25ab\u25ca\u25cb\u25cf\u25e6")


def _columns(text):
    """The columns a terminal gives a text: two for a full-width character (East Asian, most emoji)."""
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)


def label_width(text, px, cfg, weight=400, family=None):
    """The room one line of a drawn label takes, in px: the wider of its glyphs as known and the average with slack.
    Summed in thousandths of an em, so `MEMORY` at 32 px is 144 px and not a hair over it."""
    table = cfg.glyphs[min(cfg.glyphs, key=lambda w: abs(w - weight))] \
        if cfg.glyphs and family in (None, cfg.face_family) else {}
    average = round(cfg.fallback_em * 1000)

    def known(c):
        if c in GLYPH_WIDTHS:
            return GLYPH_WIDTHS[c]
        if 0x1f000 <= ord(c) < 0x20000 or ord(c) < 0x3000 and _columns(c) == 2:
            return 1400
        symbol = ord(c) >= 0x2100 and c not in NARROW_SYMBOLS and unicodedata.category(c) in ("So", "Sm", "No")
        accented = re.match(r"[0-9A-F]+", unicodedata.decomposition(c))
        base = chr(int(accented[0], 16)) if accented else ""        # one step, so Ớ is as wide as Ơ
        caseless = ord(c) >= 0x530 and unicodedata.category(c) in ("Lo", "Mc")
        return max(1000 if symbol or caseless or _columns(c) == 2 else 800 if c.isupper() else average,
                   table.get(base, known(base)) if base else 0)
    text = text.replace(NBSP, " ")
    return max(sum(table[c] if c in table else known(c) for c in text) * 100,
               sum(table.get(c, average) for c in text) * LABEL_SLACK) * px / 100000


def screen_width(text, px, weight=400):
    """The room a screen card's line takes, in px, estimated high: a monospace face sets 0.55 to 0.62 em a glyph, so 0.62
    for the letters, punctuation, arrows and box lines it holds. Any other glyph comes from a face of its own: two columns'
    worth for a full-width one, 1.4 em for an emoji (label_width's), a whole em for the rest, a box line in bold included
    (most have no bold of the face's own: a whole em in Chrome on a Mac, measured 2026-12-27)."""
    def em(c):
        n, wide = ord(c), _columns(c) == 2
        if 0x1f000 <= n < 0x20000 or wide and n < 0x3000:
            return 1400
        own = n < 0x530 or 0x1e00 <= n < 0x2100 or 0x2190 <= n < 0x2270 or (0x2500 if weight < 600 else 0x2580) <= n < 0x2600
        return 1240 if wide else 620 if own else max(1000, GLYPH_WIDTHS.get(c, 0))
    return sum(map(em, unicodedata.normalize("NFC", text))) * px / 1000    # decomposed Korean is as wide as composed


def wrap(text, width, px, cfg, weight=400, family="", letter_spacing=0.0):
    """Greedy wrap at ordinary spaces: (the lines, the widest unbreakable run in px)."""
    width = width * (1 - cfg.wrap_margin)
    space = text_px(" ", px, cfg, weight, family, letter_spacing)
    lines, used, widest = [[]], 0.0, 0.0
    for w in re.split(r"[ \t\r\n\f]+", text.strip()):
        if not w:
            continue
        ww = text_px(w, px, cfg, weight, family, letter_spacing)
        widest = max(widest, ww)
        if used and used + space + ww > width + 0.5:
            lines.append([w])
            used = ww
        else:
            lines[-1].append(w)
            used += (space if used else 0) + ww
    return [" ".join(line) for line in lines], widest


def _box(style, key):
    """padding as (top, right, bottom, left)."""
    vals = [(_px(v) or 0) for v in style.get(key, "0").split()]
    vals = (vals * 4)[:4] if len(vals) == 1 else vals
    if len(vals) == 2:
        vals = [vals[0], vals[1], vals[0], vals[1]]
    elif len(vals) == 3:
        vals = [vals[0], vals[1], vals[2], vals[1]]
    return vals


def _line_height(node, px):
    lh = node.style.get("line-height") or (node.inherited("line-height") if node.tag not in TAG_DEFAULTS else None)
    if lh:
        if lh.endswith("px"):
            return _px(lh)
        try:
            return float(lh) * px
        except ValueError:
            pass
    return TAG_DEFAULTS.get(node.tag, TAG_DEFAULTS["p"])[2] * px


class Fit:
    def __init__(self):
        self.blocks = []        # (tag, text, line count, height_px, width_px, [line texts])
        self.problems = []      # (rule id, message)


def _declared_w(node):
    """The width a node sets, in px: its style's, or a drawn visual's attribute; None when it sets none."""
    w = node.attrs.get("width") if node.tag == "svg" else node.style.get("width")
    return _px(w) if w else None


def _measure(node, avail_w, fit, cfg):
    """Estimated height of a node laid out in avail_w px, for the subset the builder emits:
    text blocks, flex rows and columns of divs, and painted divs of a set height."""
    # A declared width does not shrink to its column in these layouts: it runs past the edge. So a
    # width over the room is a problem, not something to clamp quietly.
    declared = _declared_w(node)
    if declared is not None and declared > avail_w + 0.5:
        fit.problems.append((f"{cfg.rid}.fit.width", f"<{node.tag}> is {declared:.0f}px wide in {avail_w:.0f}px of room"))
    if node.tag == "img":               # cropped to its set box: nothing in it wraps or grows
        return _px(node.style.get("height", "0")) or 0
    if node.tag == "svg":               # drawn at its set size: visual_problems measures its labels
        return _px(node.attrs.get("height") or "0") or 0
    if node.tag in TEXT_TAGS:
        px = font_px(node)
        pad = _box(node.style, "padding")
        width = min(declared, avail_w) if declared is not None else avail_w
        inner = width - pad[1] - pad[3]
        ls = _px(node.style.get("letter-spacing") or node.inherited("letter-spacing") or "0", px) or 0
        text = node.text()
        lines, widest = wrap(text, inner, px, cfg, _weight(node), _family(node), ls)
        if widest > inner + 0.5:
            fit.problems.append((f"{cfg.rid}.fit.width", f"“{text[:40]}”: a word {widest:.0f}px wide in a "
                                                      f"{inner:.0f}px box breaks mid-word"))
        if len(lines) > cfg.max_lines:
            fit.problems.append((f"{cfg.rid}.fit.lines", f"“{text[:40]}” runs to {len(lines)} lines "
                                                      f"(limit {cfg.max_lines}): shorten it"))
        for line in lines[:-1]:
            last = line.split(" ")[-1].lower()
            if last in cfg.dangling:
                fit.problems.append((f"{cfg.rid}.fit.dangling", f"“{line}” ends a line on “{last}”: join it to "
                                                             "the next word with a no-break space"))
        h = len(lines) * _line_height(node, px) + pad[0] + pad[2]
        fit.blocks.append((node.tag, text, len(lines), h, inner, lines))
        return h
    kids = [c for c in node.children if isinstance(c, Node) and c.tag != "aside"
            and c.style.get("position") != "absolute"]
    pad = _box(node.style, "padding")
    gap = _px(node.style.get("gap", "0")) or 0
    edge = _px(node.style.get("border-left", "0").split()[0]) or 0      # border-box: a callout's edge is inside its width
    inner_w = (_px(node.style["width"]) if node.style.get("width") else avail_w) - pad[1] - pad[3] - edge
    row = node.style.get("display") == "flex" and node.style.get("flex-direction", "row").startswith("row")
    if row:
        fixed = [_declared_w(k) if k.tag not in TEXT_TAGS else None for k in kids]
        declared = sum(_declared_w(k) or 0 for k in kids) + gap * max(len(kids) - 1, 0)
        if declared > inner_w + 0.5:
            fit.problems.append((f"{cfg.rid}.fit.width", f"a row of {declared:.0f}px declared width in "
                                                      f"{inner_w:.0f}px of room"))
        free = inner_w - sum(f for f in fixed if f) - gap * max(len(kids) - 1, 0)
        share = free / max(sum(1 for f in fixed if f is None), 1)
        heights = [_measure(k, f if f else share, fit, cfg) for k, f in zip(kids, fixed)]
        content = max(heights or [0])
    else:
        heights = [_measure(k, inner_w, fit, cfg) for k in kids]
        content = sum(heights) + gap * max(len(kids) - 1, 0)
    # A set height is a floor, not a lid: content taller than it still takes the room.
    return max(content + pad[0] + pad[2], _px(node.style.get("height", "0")) or 0)


def fit(slide, cfg):
    """(Fit, column height, room, heading top): the estimate of how the slide's column lays out."""
    f = Fit()
    sec = slide.section
    pad = _box(sec.style, "padding")
    room = cfg.canvas_h - pad[0] - pad[2]
    column = _measure(sec, cfg.canvas_w, f, cfg) - pad[0] - pad[2]
    centred = sec.style.get("justify-content") == "center"
    top = pad[0] + (max(room - column, 0) / 2 if centred else 0)
    if column > room + 0.5:
        shrink = round((1 - cfg.shrink_floor) * 100)
        f.problems.append((f"{cfg.rid}.fit.overfull", f"the column is {column:.0f}px in {room:.0f}px of room: the "
                                                   f"runtime would shrink its text by up to {shrink}%, under the "
                                                   f"{cfg.min_font_px}px floor - cut or split the slide"))
    return f, column, room, top


def geometry_problems(slide, cfg):
    f, *_ = fit(slide, cfg)
    return [(rule, f"{slide.name}: {msg}") for rule, msg in f.problems]


def problems(slide, key, cfg):
    """Every rule at once: the builder refuses on any of these, and the checker reports each with
    its rule id. Markup first, and alone when it fails: every later check reads the slide through
    the grammar, and on markup outside it would measure the wrong thing, or crash on a size in rem,
    rather than name the rule."""
    markup = markup_problems(slide, cfg)
    if markup:
        return markup
    return (density_problems(slide, cfg) + type_problems(slide, cfg) + colour_problems(slide, cfg)
            + contrast_problems(slide, cfg) + geometry_problems(slide, cfg) + title_problems(slide, key, cfg)
            + link_problems(slide, cfg) + image_problems(slide, cfg) + visual_problems(slide, cfg))


# ================================================================================================
# The checker
# ================================================================================================

# Every rule id a finding can carry. The method's section 5 explains each; the suite
# (tests/pitch.sh) builds one failing root per id and fails when an id has none.
RULES = (
    "admiral.words", "admiral.statements", "admiral.markup", "admiral.runtime-limits",
    "admiral.type-floor", "admiral.palette", "admiral.contrast", "admiral.fit.overfull",
    "admiral.fit.lines", "admiral.fit.dangling", "admiral.fit.width", "admiral.title",
    "admiral.slide-count", "admiral.invented-number", "admiral.exemption-stale",
    "deck.index", "deck.generator-drift", "deck.page-number", "deck.running-caption", "deck.external",
    "captain.type-floor", "captain.allowlist", "single.external", "single.authoring-marker",
    "claims.must-appear", "claims.retired", "claims.table", "root.orphan", "root.vacuous",
    "sidecar.shape", "sidecar.stale",
    # renders S3: the page contract, the generated page, the captain review's shape
    "captain.contract.title", "captain.contract.tokens", "captain.contract.dark-scheme",
    "captain.contract.dark-theme", "captain.contract.background", "captain.contract.script-version",
    "captain.contract.css-load", "captain.generator-drift", "captain.unplaced",
    "review.title", "review.sections", "review.options", "review.decisions",
    # renders S6: the commodore, the sent deck: the admiral's slide rules under its own limits, and links
    "commodore.words", "commodore.statements", "commodore.markup", "commodore.runtime-limits",
    "commodore.type-floor", "commodore.palette", "commodore.contrast", "commodore.fit.overfull",
    "commodore.fit.lines", "commodore.fit.dangling", "commodore.fit.width", "commodore.title",
    "commodore.slide-count", "commodore.invented-number", "commodore.links",
    # pitch-visuals-redo S2: each bar repeats one cell of one visible body table
    "commodore.evidence",
    # pitch-visuals-redo S5: an image comes from the project's own asset host
    "commodore.image",
    # pitch-visuals-redo S8 and S9: a file the fence names, a screen card's recording or a figure
    "commodore.figure",
    # renders-plan S1: the plan first, its dates and costs, and the captain page's colours
    "plan.block", "plan.dated", "captain.contrast",
    # renders-plan S2: the decks carry the plan
    "plan.carried",
)

# ------------------------------------------------------------------------------------------------
# Finding the renders
# ------------------------------------------------------------------------------------------------


def documents(root, cfg, only=None):
    """The documents under root; `only`, a stem, narrows them to one (`pitch check <doc>`)."""
    return [md for md in sorted(Path(root).glob(cfg.naming["documents_glob"])) if only is None or md.stem == only]


def folder_decks(root, cfg, only=None):
    """(document, suffix, project dir) for every folder deck, admiral or not."""
    out = []
    for md in documents(root, cfg, only):
        for suffix in cfg.deck_suffixes:
            project = md.with_name(md.stem + suffix) / "project"
            if (project / "deck.json").exists() or (project / "deck.json").is_symlink() or (project / "slides").is_dir():
                out.append((md, suffix, project))
    return out


def memos(root, cfg, only=None):
    return [(md, md.with_name(md.stem + cfg.naming["memo_suffix"])) for md in documents(root, cfg, only)
            if md.with_name(md.stem + cfg.naming["memo_suffix"]).exists()]


def single_decks(root, cfg, only=None):
    return [(md, md.with_name(md.stem + cfg.naming["single_deck_suffix"])) for md in documents(root, cfg, only)
            if md.with_name(md.stem + cfg.naming["single_deck_suffix"]).exists()]


DECK_KINDS = ("admiral", "commodore", "folder")       # the kinds of render that are a deck folder


def renders(root, cfg, only=None):
    """(document, render path, kind) for every render; kind is admiral, commodore, folder, memo or single."""
    kinds = {cfg.naming["admiral_suffix"]: "admiral", cfg.naming["commodore_suffix"]: "commodore"}
    out = [(md, p, kinds.get(s, "folder")) for md, s, p in folder_decks(root, cfg, only)]
    out += [(md, p, "memo") for md, p in memos(root, cfg, only)]
    out += [(md, p, "single") for md, p in single_decks(root, cfg, only)]
    return out


def slide_files(project):
    return sorted((project / "slides").glob("*.html"))


# ------------------------------------------------------------------------------------------------
# Normalised text, for the claim checks
# ------------------------------------------------------------------------------------------------

CLAIM_TAG = re.compile(r"</?[a-zA-Z][^<>]{0,120}>|<!--[^<>]{0,120}-->")
TERMINATED_ENTITY = re.compile(r"&(?:#(?:[0-9]+|[xX][0-9a-fA-F]+)|[A-Za-z][A-Za-z0-9]*);")
CLAIM_INLINE = INLINE | {"strong", "em", "code", "small", "sub", "sup", "mark"}
RICH_SKIP = ("aside", "title", "desc", "script", "style")
_CALLOUT_PROPS = frozenset({"background", "padding", "border-left", "border-radius", "width"})


def decode(text):
    """Decode only semicolon-terminated HTML character references, leaving unterminated legacy
    prefixes (`id=9&region=eu`) and unknown terminated names (`&region;`) intact."""
    def sub(m):
        tok = m.group(0)
        if tok[1] == "#":
            return html.unescape(tok)
        return html.entities.html5.get(tok[1:], tok)
    return TERMINATED_ENTITY.sub(sub, text)


def _fold(text, *, js_escapes=True):
    """Ordinary case, whitespace and punctuation rules without stripping tags or decoding entities."""
    text = text.replace("`", "").replace("**", "").replace("*", "")
    if js_escapes:
        text = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m[1], 16)), text)
    text = text.replace("’", "'").replace(NBSP, " ")
    return re.sub(r"\s+", " ", text).lower()


def normalise(text, *, literal=False):
    """Compare meaning, not markup: drop tags and backticks, collapse space, lower-case.

    The tag pattern is deliberately bounded. A greedy `<[^>]+>` eats whole sentences in Markdown
    that contains bare comparison operators (`x > 0.5`, `n < 50`); that once hid two phrases from
    this check. A single-file deck writes punctuation as JavaScript escapes (\\u2014), the document
    as the characters: both are decoded, or a phrase containing one never matches - a silent pass.
    With `literal=True`, only semicolon-terminated entities are decoded (`decode`).
    """
    text = CLAIM_TAG.sub(" ", text)
    # A page escapes `<`, `>` and `&` as entities, the document writes the characters: decode, or a
    # pin holding `n < 50` never matches the page `pitch memo` wrote from it.
    text = decode(text) if literal else html.unescape(text)
    return _fold(text)


def _is_rich_slide(slide):
    """Whether a sent slide holds an SVG visual, an image, or a callout box."""
    return any(
        n.tag in ("svg", "img")
        or (n.tag == "div" and ("border-left" in n.style
                                or (bool(n.text()) and bool(_CALLOUT_PROPS & set(n.style)))))
        for n in slide.nodes
    )


def _rich_slide_text(slide):
    """Visible text of a rich sent slide, parsed once: no markup, attributes, notes, SVG titles
    or descriptions, preserving words across inline runs and phrases across labels or lines."""
    return slide.section.text(skip=RICH_SKIP, inline=CLAIM_INLINE)


def _html_runs(raw):
    """Parsed HTML runs for retired-claim matching: no tag-length bound, both unfiltered and
    rendered (`skip=RICH_SKIP`) runs plus any `alt` attribute text, parsed once so entities
    are never decoded twice."""
    tree = _Tree()
    tree.feed(raw)
    tree.close()
    parts = [
        tree.root.text(skip=(), inline=CLAIM_INLINE),
        tree.root.text(skip=RICH_SKIP, inline=CLAIM_INLINE),
    ]
    parts += [n.attrs["alt"] for n in tree.root.iter() if n.attrs.get("alt")]
    runs = []
    for p in parts:
        if not p:
            continue
        run = f" {_fold(p, js_escapes=False)} "
        if run not in runs:
            runs.append(run)
    return runs


def _retired_html_needles(claim):
    """Needles for matching a retired phrase against `_html_runs(raw)`: deduplicated non-empty
    folded literal, terminated-only decoded, and browser-decoded readings, without HTML parsing
    or stripping boundary spaces."""
    needles = []
    for variant in (claim, decode(claim), html.unescape(claim)):
        folded = _fold(variant, js_escapes=False)
        if folded and folded not in needles:
            needles.append(folded)
    return needles


def _commodore_claim_slides(project, named):
    """Split a commodore deck's slides into (plain_raws, rich_texts, broken_findings)."""
    plain, rich, bad = [], [], []
    for p in slide_files(project):
        raw = p.read_text(encoding="utf-8")
        try:
            slide = Slide(raw, p.name)
        except ValueError as e:
            bad.append(("deck.index", f"{named}/slides/{p.name}: {e}"))
            continue
        if _is_rich_slide(slide):
            rich.append(_rich_slide_text(slide))
        else:
            plain.append(raw)
    return plain, rich, bad


def _paired_match(phrase, browser_text, literal_text):
    """Match a phrase under paired browser and literal (terminated-only) readings."""
    return normalise(phrase) in browser_text or normalise(phrase, literal=True) in literal_text


def render_text(path):
    if path.is_dir():
        return "\n".join(p.read_text(encoding="utf-8") for p in slide_files(path))
    return path.read_text(encoding="utf-8")


# ------------------------------------------------------------------------------------------------
# The admiral deck
# ------------------------------------------------------------------------------------------------

def admiral_slides(project, cfg):
    stem = stem_of(project.parent, cfg)
    return [(f"{stem}/{p.stem}", Slide(p.read_text(encoding="utf-8"), p.name)) for p in slide_files(project)]


def page_reading(text, cfg):
    """(pairs, heads, lines) of what the captain page draws from a document: every two cells side by side in one body row
    of a table, either way round, as _fold() reads them; the same of its headings; and each paragraph, list item, heading and cell by itself, as
    written. Read from the page's own blocks, so neither holds what stands in code or a comment."""
    tree = _Tree()
    try:
        tree.feed(_blocks(list(enumerate(text.split("\n"), 1)), cfg, [], _FigureLinks()))
        tree.close()
    except RecursionError:              # nested past reading: it vouches for nothing
        return set(), set(), []
    pairs, heads = set(), set()
    for tr in (n for n in tree.root.iter() if n.tag == "tr"):
        for tag, found in (("td", pairs), ("th", heads)):
            cells = [_label_key(c.text(inline=CLAIM_INLINE)) for c in tr.children if isinstance(c, Node) and c.tag == tag]
            found |= set(zip(cells, cells[1:])) | set(zip(cells[1:], cells))
    # a list item's nested blocks are lines of their own
    own = ("p", "ul", "ol", "pre", "table", "blockquote", "figure", "h1", "h2", "h3", "h4", "h5", "h6")
    lines = [_spaced(n.text(skip=own, inline=CLAIM_INLINE)) for n in tree.root.iter()
             if re.fullmatch(r"p|li|h[1-6]|t[dh]", n.tag)]
    return pairs, heads, lines


def _spaced(text):
    return re.sub(r"\s+", " ", text.replace("’", "'")).strip()


def _in_words(value, label, lines):
    """Whether a line of the page holds a value and its label as written, letter case too: `250 m of cable` backs that
    tile and not `250` over `M of cable`. A label that is a unit alone is no words: any longer phrase may open so."""
    # after `1 `, `250` is the end of a spaced thousand; after `2026 ` it is not
    alone = r"(?<!\b\d )(?<!\b\d\d )(?<!\b\d\d\d )" if re.match(r"\d{3}(?!\d)", value) else ""
    words_ = rf"(?<![\w.,$€£]){alone}{re.escape(_spaced(f'{value} {label}'))}(?!\w)"
    unit = re.fullmatch(r"\W*(?:bn|[kmb])\W*", label, flags=re.I)
    return not unit and any(re.search(words_, line) for line in lines)


def _label_key(text):
    """A cell or a label as the row rule compares them: letter case aside, but for an M that opens it as a unit, since a
    row of metres (`m of cable`) backs no `M of cable`."""
    key = _fold(text, js_escapes=False).strip()
    return f"M: {key}" if re.match(r"\W*M\b", text) else key


def check_admiral(md, project, cfg):
    """An admiral deck, or a commodore deck when cfg is the commodore's view: the same rules, each
    under its own deck's limits and rule ids."""
    R = cfg.rid
    out = []
    if R == "commodore":
        slides = []
        stem = stem_of(project.parent, cfg)
        files = slide_files(project)
        for p in files:
            try:
                slides.append((f"{stem}/{p.stem}", Slide(p.read_text(encoding="utf-8"), p.name)))
            except ValueError as e:
                out.append(("deck.index", f"{project.parent.name}/slides/{p.name}: {e}"))
        slide_count = len(files)
    else:
        slides = admiral_slides(project, cfg)
        slide_count = len(slides)
    if slide_count > cfg.max_slides:
        out.append((f"{R}.slide-count", f"{project.parent.name}: {slide_count} slides (limit {cfg.max_slides})"))
    for key, s in slides:
        out += problems(s, key, cfg)
    # Every figure on a slide, and in its presenter note, appears in the document. A twenty-word
    # slide is where a wrong number hides best: there is no sentence around it to contradict it,
    # and the pinned phrases cover only a handful of claims. The note counts because a figure the
    # speaker is handed is quoted aloud. The document's deck fence is cut first: it holds these
    # very slides, so read with the body it would vouch for every number they show. A commodore's
    # detail and link text are on screen, so they count; a link's URL is no figure a reader sees.
    body = document_body(md, cfg)
    doc_nums = numbers(body, with_bare=True)
    out += [(f"{R}.invented-number", f"{s.name}: {n} appears nowhere in {md.name}")
            for _, s in slides for n in sorted(s.figures - doc_nums)]
    if cfg.links:
        # A magnitude only a value and the label after it make together: the document says it, in these very words (`250 m of
        # cable`) or as that number, or holds the two as cells side by side in one body row of a table (two
        # headings, in its heading row). The words and the row
        # vouch for this pair alone, never for a line that says the number.
        split = [(s, *x) for _, s in slides for x in s.joined if x[0] not in doc_nums | s.figures]
        rows, heads, lines = page_reading(body, cfg) if split else (set(), set(), [])
        out += [(f"{R}.invented-number", f"{s.name}: “{a}” next to “{b}” reads as {n}, which appears nowhere in {md.name}: say "
                                         "that number or these very words there, letter case too, or give the two cells side by side in "
                                         f"{'the headings' if head else 'one body row'} of a table")
                for s, n, a, b, head in split if (_label_key(a), _label_key(b)) not in (heads if head else rows) and not _in_words(a, b, lines)]
        out += link_sources(md, slides, body, cfg) + recording_problems(md, cfg)
    out += check_builder(project.parent, cfg)
    return out


def _file_of(v):
    """The file a visual of the fence shows: a figure's drawing or a screen's recording; None for any other visual."""
    if not isinstance(v, dict) or _visual_shape(v) is not None:
        return None
    return v["src"] if v["kind"] == "figure" else v.get("from") if v["kind"] == "screen" else None


def _filed(md, cfg):
    """(slide, visual) for each visual of a document's fence that shows a file."""
    slides, _ = fence_slides(Path(md).read_text(encoding="utf-8"), cfg)
    return [(s, s["visual"]) for s in slides or [] if isinstance(s, dict) and _file_of(s.get("visual"))]


def recording_problems(md, cfg):
    """commodore.figure for each recording no screen card can print, and each figure no slide can hold: screen_lines() and
    figure_svg() say why, as at the build."""
    out = []
    for s, v in _filed(md, cfg):
        try:
            if v["kind"] == "figure":
                figure_svg(md, v, str(s.get("id")), cfg, cfg.layout["commodore"]["side_w"], cfg.layout["commodore"]["visual_h"])
            else:
                screen_lines(md, v)
        except ValueError as e:
            out.append((f"{cfg.rid}.figure", f"{s.get('id')}: {e}"))
    return out


def transcripts(deck_dir, cfg):
    """The figures and recordings a commodore's visuals show: files its page is made of, which the publish policy judges."""
    md = deck_dir.parent / (stem_of(deck_dir, cfg) + ".md")
    return [md.parent / src for src in dict.fromkeys(_file_of(v) for _, v in _filed(md, cfg))] if md.exists() else []


def check_commodore(md, project, cfg):
    return check_admiral(md, project, cfg.commodore_view())


# Where a URL found in the document's body ends: whitespace, a bracket or a quote, or a sentence's
# punctuation before whitespace. Without it a link to /a would pass on the body's /abc.
URL_END = r"(?=$|[\s<>()\[\]\"'`]|[.,;:!?](?:\s|$))"


def _strings(data):
    if isinstance(data, str):
        yield data
    elif isinstance(data, dict):
        for v in data.values():
            yield from _strings(v)
    elif isinstance(data, list):
        for v in data:
            yield from _strings(v)


def link_sources(md, slides, body, cfg):
    """Each commodore link's URL is also in the document's body (the fence cut) or in its sidecar: a
    link the document never names is a claim it cannot correct, and one to a page the sidecar never
    recorded is a link nothing updates (the memo's URL lives there once it is published)."""
    sidecar = md.with_name(md.stem + cfg.naming["sidecar_suffix"])
    try:
        recorded = set(_strings(json.loads(sidecar.read_text(encoding="utf-8"))))
    except (OSError, ValueError):
        recorded = set()
    out = []
    for _, s in slides:
        for text, url in slide_links(s):
            if url and url not in recorded and not re.search(re.escape(url) + URL_END, body):
                out.append((f"{cfg.rid}.links", f"{s.name}: “{text[:40]}” links {url}, which neither {md.name}'s "
                                                f"body nor {sidecar.name} names"))
    return out


def check_exemptions(root, cfg, only=None):
    """An exemption outliving its slide would wave through whatever later takes the id. Both decks
    read the same keys, so a slide only the commodore carries keeps its exemption alive."""
    slides = {f"{stem_of(project.parent, cfg)}/{p.stem}" for kind in ("admiral", "commodore")
              for _, project in admiral_decks(root, cfg, only, kind) for p in slide_files(project)}
    exempt = {k: why for k, why in cfg.headline_exempt.items() if only is None or k.startswith(only + "/")}
    out = [("admiral.exemption-stale", f"headline_exempt names a slide that does not exist: {k}")
           for k in sorted(set(exempt) - slides)]
    out += [("admiral.exemption-stale", f"headline_exempt entry without a reason: {k}")
            for k, why in sorted(exempt.items()) if len(why.split()) < 4]
    return out


def check_builder(deck_dir, cfg):
    """The words live once, in the content file. A figure corrected by hand in a slide file passes
    every other check and is silently reverted by the next build: a render corrected without its
    source, the stale-render trap with its two ends swapped. The builder's --check answers it."""
    content = deck_dir / cfg.naming["content_file"]
    md = deck_dir.parent / (stem_of(deck_dir, cfg) + ".md")
    if not content.exists() and not (md.exists() and deck_fences(md.read_text(encoding="utf-8"), cfg)):
        # A key and a visual are drawn from the fence alone, so their slide owes one whatever the project requires.
        if cfg.builder["require_content_file"] or _has_drawn_slide(deck_dir, cfg):
            return [("deck.generator-drift", f"{deck_dir.name}: no deck fence in {md.name} and no {content.name}, "
                                             "so nothing generates its slides")]
        return []
    # This interpreter's build runs here, on the rules already loaded: the same code `pitch build
    # --check` runs, without a second interpreter start per deck (a fifth of a second each on a loaded
    # Mac, and the suite's 65 failing roots hold 92 decks; renders S6 took the suite from 12 s to 20 s
    # with a subprocess for each). Each other interpreter named still runs it as a subprocess, as the
    # export did: whether the builder works under that Python is the question there.
    drift = _drift_here(deck_dir, cfg)
    out = [("deck.generator-drift", f"{deck_dir.name} under {sys.executable}: {drift[:600]}")] if drift else []
    builder = HERE / "pitch"
    for py in [p for p in cfg.builder["extra_interpreters"] if Path(p).exists()]:
        args = [py, "-I", str(builder), "build", str(deck_dir)]
        if cfg.base_dir:
            args += ["--config", str(_config_path(cfg))]
        run = subprocess.run(args + ["--check"], capture_output=True, text=True)
        if run.returncode:
            out.append(("deck.generator-drift", f"{deck_dir.name} under {py}: "
                                                f"{(run.stdout + run.stderr).strip()[:600]}"))
    return out


def _has_drawn_slide(deck_dir, cfg):
    """Whether a commodore deck on disk holds a slide with a visual or a key's callout."""
    if deck_kind(deck_dir, cfg) != "commodore":
        return False
    for p in slide_files(deck_dir / "project"):
        try:
            if _is_rich_slide(Slide(p.read_text(encoding="utf-8"), p.name)):
                return True
        except ValueError:              # no slide at all: deck.index names it
            continue
    return False


def _drift_here(deck_dir, cfg):
    """What `pitch build <deck> --check` would say, in this process; None when the slides match. A
    refusal and a crash are drift, as the subprocess's non-zero exit was: nothing generates the deck."""
    try:
        built = build_all(deck_dir, cfg)
    except SystemExit as e:
        return str(e.code)
    except Exception as e:              # the subprocess printed its traceback here; this is its last line
        return f"the builder crashed: {type(e).__name__}: {e}"
    slide_dir = deck_dir / "project" / "slides"
    drifted = [sid for sid, html, _ in built
               if not (slide_dir / f"{sid}.html").exists() or (slide_dir / f"{sid}.html").read_text(encoding="utf-8") != html]
    if drifted:
        return (f"{deck_dir.name}: slides on disk differ from what {deck_source(deck_dir, cfg)[0]} says: {drifted} "
                "— a render was edited by hand, which the next build would silently revert")
    return None


def _config_path(cfg):
    return getattr(cfg, "path", None) or cfg.base_dir / CONFIG_NAME


# ------------------------------------------------------------------------------------------------
# Every folder deck: the index, the furniture, nothing reaching outside
# ------------------------------------------------------------------------------------------------

# What makes a bare number a page number is not the number - decks are full of legitimate ones, a
# 96 px headline figure among them - but the furniture around it: it sits in a corner, or it is
# set in small print. So the pattern matches an element with its style, and only flags one that
# is positioned absolutely or set below the caption floor. Any tag, either quoting style, and the
# element's text with nested markup removed: ten near-identical page numbers passed a first
# version (`11 / 14`, `11.`, a `<div>` with no inline style, a single-quoted style, the digits
# wrapped in a `<span>`, `position:fixed`).
ELEMENT = re.compile(
    r"<(?P<tag>[a-zA-Z][\w-]*)\b(?P<attrs>[^>]*)>(?P<text>(?:(?!</?(?P=tag)\b)[\s\S]){0,400}?)</(?P=tag)>"
)
STYLE = re.compile(r"style\s*=\s*(\"[^\"]*\"|'[^']*')", re.I)
# A page number as a reader meets it: 11, 11., 11 / 14, 11 of 14, p 11, page 11.
PAGE_NUMBER = re.compile(r"^(?:p\.?|page)?\s*\d{1,3}\s*(?:[./]|of)?\s*\d{0,3}\s*[.)]?$", re.I)

# Network-capable constructs with no business in a deck. The URL scan is the real guard; these
# catch the call even when the URL is built at run time.
NETWORK_APIS = re.compile(
    r"\bfetch\s*\(|XMLHttpRequest|WebSocket|EventSource|sendBeacon|importScripts|@import|\bimport\s*\("
)
# Any `scheme://` or a protocol-relative `//host`. A JS comment is `// text`, with a space, and
# does not match; an unspaced `//comment` would, and should be respelled.
EXTERNAL_URL = re.compile(r"(?i)\b[a-z][a-z0-9+.-]*://|(?<![:/])//(?=[\w.-])")


def _style_of(attrs):
    m = STYLE.search(attrs)
    return (m.group(1)[1:-1] if m else "").replace(" ", "")


def _furniture(style, cfg):
    """Corner-anchored, or small print: the two ways a caption hides on a slide."""
    if "position:absolute" in style or "position:fixed" in style:
        return True
    sizes = [float(px) for px in re.findall(r"font-size:(\d+(?:\.\d+)?)px", style)]
    return any(px < cfg.furniture["caption_floor_px"] for px in sizes)


def furniture_texts(slide_text, cfg):
    """(text, is_furniture) for every element of a slide, notes excluded, markup stripped."""
    body = re.sub(r"<aside\b.*?</aside>", " ", slide_text, flags=re.S | re.I)
    out = []
    # Every element, nested ones included: the scan restarts one character after each match, not
    # after its end. With finditer, a <section> short enough to match whole (under 400 characters)
    # swallowed the page number inside it, and the check passed a numbered slide.
    pos = 0
    while True:
        m = ELEMENT.search(body, pos)
        if not m:
            break
        pos = m.start() + 1
        text = re.sub(r"\s+", " ", strip_tags(m.group("text"))).strip()
        if text:
            out.append((text, _furniture(_style_of(m.group("attrs")), cfg)))
    return out


def _commodore_links_cut(text, cfg):
    """A commodore slide's text with each of its own links' targets taken out: `<a href="https://…">`
    in the builder's spelling, starting with a configured prefix. That one shape is how the sent deck
    reaches its page (renders S6); any other URL, an http one or one in another attribute, stays in
    the text for deck.external to refuse. An image's source is taken out alike where image_src_problem() passes it.
    Its alt, a drawing's title and its labels (a URL a recorded screen shows) always are: those are words, which load nothing."""
    prefixes = tuple(cfg.commodore["link_prefixes"])
    text = re.sub(r"<(text|title)\b[^<>]*>(?:[^<]|</?tspan\b[^<>]*>)*</\1>", lambda m: re.sub(r">[^<]+<", "><", m[0]), text)
    text = re.sub(r'<a href="(https://[^"<>\s]*)">',
                  lambda m: "<a>" if html.unescape(m.group(1)).startswith(prefixes) else m.group(0), text)
    return re.sub(r'<img src="([^"<>\s]*)" alt="[^"]*"', lambda m: (
        f'<img src="{m.group(1)}"' if image_src_problem(html.unescape(m.group(1)), cfg) else "<img"), text)


def read_deck_index(index_path, label, cfg):
    """(data, problem): read and structurally validate an existing deck.json. Returns (dict, None) when
    its shape holds, or (None, message) naming the fault."""
    try:
        index = json.loads(index_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError) as e:
        return None, f"{label}: deck.json does not read: {e}"
    if not isinstance(index, dict):
        return None, f"{label}: deck.json is an object whose order is a list of slide ids"
    raw_order = index.get("order")
    if not (isinstance(raw_order, list) and all(isinstance(x, str) for x in raw_order)):
        return None, f"{label}: deck.json is an object whose order is a list of slide ids"
    for key in ("sections", "faces"):
        named = index.get(key)
        if named is None:
            continue
        if key == "sections":
            ok = isinstance(named, dict) and all(isinstance(x, dict) and isinstance(x.get("start"), str)
                                                 for x in named.values())
        else:
            ok = isinstance(named, dict) and all(
                isinstance(x, dict) and all(x.get(k) is None or isinstance(x.get(k), str) for k in ("href", "src"))
                for x in named.values())
        if not ok:
            return None, (f"{label}: deck.json's {key} is an object of objects, each value in it as the Slides "
                          "type writes it")
    return index, None


def check_folder_deck(project, cfg):
    out, label = [], project.parent.name
    commodore = deck_kind(project.parent, cfg) == "commodore"
    index_path = project / "deck.json"
    if not index_path.exists() and not index_path.is_symlink():
        return [("deck.index", f"{label}: slides/ without a deck.json, so no check reads it as a deck")]
    index, why = read_deck_index(index_path, label, cfg)
    if why:
        return [("deck.index", why)]
    files = {p.stem for p in slide_files(project)}
    v = index.get("v")
    if isinstance(v, bool) or v != cfg.naming["deck_index_version"] or not index["order"]:
        out.append(("deck.index", f"{label}: deck.json needs v {cfg.naming['deck_index_version']} and a non-empty order"))
    order = set(index["order"])
    if order != files:
        out.append(("deck.index", f"{label}: order and slide files differ: order-only {sorted(order - files)}, "
                                  f"file-only {sorted(files - order)}"))
    twice = sorted({x for x in order if index["order"].count(x) > 1})
    if twice:
        out.append(("deck.index", f"{label}: order lists {twice} more than once"))
    # A section pointing at a slide that no longer exists starts the outline nowhere, and comparing
    # only `order` with the file names cannot see it.
    starts = {s.get("start") for s in (index.get("sections") or {}).values()}
    if not starts <= order:
        out.append(("deck.index", f"{label}: sections start at slides the deck does not have: {sorted(starts - order, key=str)}"))
    # A face is the one place a deck may name a host: Google Fonts by `href`, or an uploaded or
    # installed file by `src`.
    for key, face in (index.get("faces") or {}).items():
        href = "" if face.get("href") is None else face.get("href")
        src = "" if face.get("src") is None else face.get("src")
        if href and not href.startswith("https://fonts.googleapis.com/css2?"):
            out.append(("deck.external", f"{label}: face {key!r} loads from {href!r}; only a Google Fonts css2 link"))
        if src and not src.startswith(("/_blob/", "project/ds/")):
            out.append(("deck.external", f"{label}: face {key!r} has src {src!r}; only an uploaded asset or an "
                                         "installed system file"))
    seen = {}
    for p in slide_files(project):
        text = p.read_text(encoding="utf-8")
        if text.count("<section ") != 1 or f'<section id="{p.stem}"' not in text:
            out.append(("deck.index", f"{label}/slides/{p.name} must hold exactly one <section id=\"{p.stem}\">"))
        # `/_blob/<id>` (an uploaded asset, served by the deck's own host) is root-relative and passes,
        # and so does a commodore's own link.
        scanned = _commodore_links_cut(text, cfg) if commodore else text
        urls = [m.group(0) for m in EXTERNAL_URL.finditer(scanned)] + re.findall(r"data:[a-z]+/", scanned)
        apis = [m.group(0) for m in NETWORK_APIS.finditer(scanned)]
        if urls or apis or "<script" in text:
            out.append(("deck.external", f"{label}/slides/{p.name} reaches outside the deck: URLs {urls}, APIs {apis}"))
        texts = furniture_texts(text, cfg)
        numbered = [t for t, furn in texts if furn and PAGE_NUMBER.fullmatch(t)]
        if numbered:
            out.append(("deck.page-number", f"{label}/slides/{p.name} carries what reads as a page number: {numbered}"))
        for t, furn in texts:
            if furn and len(t) <= cfg.furniture["caption_max_chars"]:
                seen.setdefault(t, set()).add(p.name)
    # A caption is what repeats, so the rule is structural rather than keyed to a brand word: a
    # first version matched one literal spelling and ten others stayed green. Any short line of
    # small or corner-anchored text on three or more slides of one deck is running furniture
    # whatever it says; a title slide's own line stands once and is content.
    for t, where in sorted(seen.items()):
        if len(where) >= cfg.furniture["caption_min_slides"]:
            out.append(("deck.running-caption", f"{label}: {t!r} repeats on {sorted(where)}"))
    return out


# ------------------------------------------------------------------------------------------------
# Captain renders: the memo page and the single-file deck
# ------------------------------------------------------------------------------------------------

# Read rather than spoken, so a captain render keeps its tables and its density, but not type
# nobody can read. While the rule was only a note, an 11 px declaration passed everything.
MEMO_LOAD = re.compile(r'<(script|link|img|iframe|video|audio|source)\b[^>]*?\b(?:src|href)="([^"]+)"', re.I)


def captain_floor(path, cfg):
    floor = cfg.captain["min_font_px"]
    small = []
    for value in re.findall(r"font-size:\s*([^;}\"']+)", path.read_text(encoding="utf-8")):
        value = value.strip()
        m = re.fullmatch(r"(\d+(?:\.\d+)?)px", value)
        if m and float(m.group(1)) < floor:
            small.append(value)
            continue
        # `clamp(min, preferred, max)` sets the floor with its first argument.
        c = re.match(r"clamp\(\s*(\d+(?:\.\d+)?)px", value)
        if c and float(c.group(1)) < floor:
            small.append(value)
        # An em or rem size is relative to a body size this check cannot see: refuse it, so the
        # floor cannot be dodged by changing units (`code { font-size: .9em }` was how it was).
        elif re.fullmatch(r"\.?\d*(?:\.\d+)?r?em", value):
            small.append(f"{value} (relative - size it in px)")
    return [("captain.type-floor", f"{path.name} sets type below the {floor}px floor: {small}")] if small else []


def _load_hosts(cfg):
    """The prefixes a page may load from: the allowlist, the asset store when it returns absolute
    URLs, and each https host's protocol-relative `//host` spelling."""
    hosts = tuple(cfg.captain["allowed_load_hosts"])
    if cfg.publish["asset_host"]:       # an adopter's optional HTTPS asset store
        hosts += (f"https://{cfg.publish['asset_host']}/",)
    return hosts + tuple(h[len("https:"):] for h in hosts if h.startswith("https://"))


def _code_of(text):
    """A page's scripts, styles and tags, without its prose: a memo about `fetch(` calls none."""
    parts = re.findall(r"<(script|style)\b[^>]*>(.*?)</\1\s*>", text, re.S | re.I)
    # A figure's alt is the document's prose (a caption may name WebSocket or fetch()) and its src
    # an inert SVG data URI: neither can call anything, so neither is read as code.
    tags = [FIGURE_ATTR.sub("", t) for t in re.findall(r"<[^>]+>", text)]
    return "\n".join([body for _, body in parts] + tags)


FIGURE_ATTR = re.compile(r'\s(?:alt="[^"]*"|src="data:image/svg\+xml;base64,[A-Za-z0-9+/=]*")(?=[\s/>])', re.I)


def captain_contrast(path, md, cfg):
    """`captain.contrast` (renders-plan S1): on the page of a review the cutover holds,
    the text pairs the generated page paints, ink, muted and accent on paper and ink on a code block's
    raised ground, at 4.5:1 (WCAG 2.1 SC 1.4.3) in both themes. An older review's page keeps today's
    verdict (R4)."""
    if MEMO_MARK not in path.read_text(encoding="utf-8"):
        return []                       # a page written by hand paints its own colours, not the config's
    text = md.read_text(encoding="utf-8")
    if not (is_review(text) and plan_first(text, cfg.plan_from)):
        return []
    out = []
    for theme, c in (("light", cfg.layout), ("dark", cfg.memo["dark"])):
        for fg, bg in (("ink", "paper"), ("muted", "paper"), ("accent", "paper"), ("ink", "raised")):
            a, b = (parse_colour(v) if isinstance(v, str) else None for v in (c.get(fg), c.get(bg)))
            if not (a and b):
                out.append(("captain.contrast", f"{path.name}: {fg} on {bg} in the {theme} theme, {c.get(fg)!r} on "
                                                f"{c.get(bg)!r}: a colour this check cannot read (#rgb, #rrggbb, rgb())"))
                continue
            ratio = contrast(a, b)
            if ratio < 4.5:
                out.append(("captain.contrast", f"{path.name}: {fg} on {bg} in the {theme} theme, {c.get(fg)} on "
                                                f"{c.get(bg)}, is {ratio:.2f}:1; text needs 4.5:1"))
    return out


def check_memo(path, cfg, md=None):
    out = captain_floor(path, cfg) + contract_problems(path, cfg)
    if md is not None:
        out += memo_drift(md, path, cfg) + captain_contrast(path, md, cfg)
    text = path.read_text(encoding="utf-8")
    hosts = _load_hosts(cfg)
    bad = [u for tag, u in MEMO_LOAD.findall(text)
           if u.startswith(("http://", "https://", "//", "data:")) and not u.startswith(hosts)
           and not (tag.lower() == "img" and u.startswith("data:image/svg+xml;base64,"))]
    apis = [m.group(0) for m in NETWORK_APIS.finditer(_code_of(text))]
    if bad or apis:
        out.append(("captain.allowlist", f"{path.name} loads from outside the allowlist: {bad}, APIs {apis}"))
    return out


def split_js(src):
    """Split JavaScript source into (template-literal texts, quoted-string contents), or None when
    the scan cannot pair the script's backticks, quotes and braces.

    Slide text reaches the reader from backtick templates and from quoted strings in the data.
    Naive `` `[^`]*` `` pairing breaks on nesting - `${rows.map(r=>`<tr>…</tr>`)}` - and then hands
    real template text to the data-string rules, which say the opposite about markers. So scan
    properly: a template's text excludes its `${…}` expressions, the expressions are scanned as
    code, and `//` and `/* */` comments in code are skipped. Regex literals are not understood.
    """
    templates, strings = [], []
    stack = [{"in": "code", "depth": 0}]
    i, n = 0, len(src)
    while i < n:
        top = stack[-1]
        if top["in"] == "template":
            if src[i] == "\\":
                top["buf"].append(src[i:i + 2])
                i += 2
            elif src[i] == "`":
                templates.append("".join(top["buf"]))
                stack.pop()
                i += 1
            elif src.startswith("${", i):
                stack.append({"in": "code", "depth": 0})
                i += 2
            else:
                top["buf"].append(src[i])
                i += 1
        elif src.startswith("//", i):
            end = src.find("\n", i)
            i = n if end < 0 else end
        elif src.startswith("/*", i):
            end = src.find("*/", i + 2)
            i = n if end < 0 else end + 2
        elif src[i] in "\"'":
            quote, j = src[i], i + 1
            while j < n and src[j] != quote:
                j += 2 if src[j] == "\\" else 1
            strings.append(src[i + 1:j])
            i = j + 1
        elif src[i] == "`":
            stack.append({"in": "template", "buf": []})
            i += 1
        elif src[i] == "{":
            top["depth"] += 1
            i += 1
        elif src[i] == "}":
            if top["depth"] == 0 and len(stack) > 1:
                stack.pop()  # the `${…}` ends; back into the template that opened it
            else:
                top["depth"] -= 1
            i += 1
        else:
            i += 1
    if len(stack) != 1 or stack[0]["depth"] != 0:
        return None
    return templates, strings


# A `//` comment as the first thing on a line, or set off by whitespace on both sides. The second
# form leaves out the `//` of a URL (`https://x`), which the external-request check owns.
SLASH_COMMENT = re.compile(r"(?m)^\s*//|\s//\s")


def check_single_deck(path, cfg):
    """A single-file deck: its slides are template literals assigned through innerHTML. A `//`
    comment is a real comment in the surrounding JavaScript but plain text inside a template
    literal, so a note placed there renders on the slide; an HTML comment is invisible there. In a
    data string (inserted as text) an HTML comment is printed verbatim, so that leaks too."""
    out = captain_floor(path, cfg)
    text = path.read_text(encoding="utf-8")
    urls = [text[m.start():m.start() + 60] for m in EXTERNAL_URL.finditer(text)]
    apis = [m.group(0) for m in NETWORK_APIS.finditer(text)]
    if urls or apis:
        out.append(("single.external", f"{path.name} would reach outside the machine: URLs {urls}, APIs {apis}"))
    scripts = re.findall(r"<script>(.*?)</script>", text, re.S)
    if not scripts:
        return out + [("single.authoring-marker", f"{path.name} has no inline <script>: its text cannot be checked")]
    split = split_js(scripts[-1])
    if split is None:
        return out + [("single.authoring-marker", f"{path.name}: could not pair the script's backticks, quotes "
                                                  "and braces - extend split_js rather than loosen the check")]
    templates, strings = split
    if not templates or not strings:
        return out + [("single.authoring-marker", f"{path.name}: no templates or no data strings - the scan is vacuous")]
    for kind, texts in (("a slide template", templates), ("a data string", strings)):
        for t in texts:
            for m in SLASH_COMMENT.finditer(t):
                out.append(("single.authoring-marker", f"{path.name}: '//' inside {kind}: "
                                                       f"...{t[max(0, m.start() - 40):m.start() + 20]!r}"))
    for t in strings:
        if "<!--" in t:
            out.append(("single.authoring-marker", f"{path.name}: an HTML comment inside a data string prints verbatim"))
    return out


# ------------------------------------------------------------------------------------------------
# Claims: every render carries the pinned phrases, no retired claim comes back
# ------------------------------------------------------------------------------------------------

def first_part(p, root):
    """P's first part under ROOT, read lexically; None when it lies outside."""
    try:
        return Path(os.path.normpath(os.path.abspath(p))).relative_to(root).parts[0]
    except ValueError:
        return None


def _check_pin_render(md, path, kind, phrases, cfg, report_broken):
    """Compare pinned phrases against a document body (deck fence cut) and one render."""
    out = []
    doc_raw = document_body(md, cfg)
    doc_browser, doc_literal = normalise(doc_raw), normalise(doc_raw, literal=True)
    named = path.parent.name if path.is_dir() else path.name        # a deck's folder, not its `project`
    if kind == "commodore":
        plain, rich, bad = _commodore_claim_slides(path, named)
        if report_broken:
            out += bad
        plain_raw = "\n".join(plain)
        plain_text = normalise(plain_raw)       # main's one reading: a plain slide keeps its matching
        rich_texts = [f" {_fold(t, js_escapes=False)} " for t in rich]
    else:
        ren_raw = render_text(path)
        ren_pair = (normalise(ren_raw), normalise(ren_raw, literal=True) if kind == "memo" else "")
    for phrase in phrases:
        in_doc = _paired_match(phrase, doc_browser, doc_literal)
        if kind == "commodore":
            in_plain = bool(plain) and normalise(phrase) in plain_text
            in_rich = any(_fold(phrase, js_escapes=False) in t for t in rich_texts)
            in_ren = in_plain or in_rich
        elif kind == "memo":
            in_ren = _paired_match(phrase, *ren_pair)
        else:
            in_ren = normalise(phrase) in ren_pair[0]
        missing = [w for w, ok in (("document", in_doc), (named, in_ren)) if not ok]
        if missing:
            out.append(("claims.must-appear", f"{phrase!r} missing from: {', '.join(missing)}"))
    return out


def check_claims(root, cfg, only=None, *, _report_broken=True):
    out = []
    # Each deck its own short list: a sent deck carries more than a spoken one, never the page's all.
    tables = {"admiral": "admiral_must_appear", "commodore": "commodore_must_appear"}
    pins = {name: dict(cfg.claims.get(name) or {}) for name in ("must_appear", *tables.values())}
    if only is not None:
        pins = {name: {s: v for s, v in t.items() if s == only} for name, t in pins.items()}
    by_stem = {}
    found = renders(root, cfg, only)
    for md, path, kind in found:
        by_stem.setdefault(md.stem, []).append(kind)
        name = tables.get(kind, "must_appear")
        phrases = pins[name].get(md.stem)
        if not phrases:
            # a plan's deck carries its four anchors, which plan.carried compares from the fence: they stand
            # as its pins, where the fence builds this deck (a deck from slides.json is read by nothing else)
            text = md.read_text(encoding="utf-8")
            fence, want = fence_slides(text, cfg)
            # a review's missing anchor is plan.dated's finding; any other document's plan excuses only whole
            anchors = plan_anchors(text)
            if kind in tables and fence is not None and want.get(kind) and anchors \
                    and (is_review(text) or len(anchors) == 4):
                continue
            if cfg.claims["require_pins"]:
                out.append(("claims.table", f"{path.name}: no {name} entry for {md.stem}, so nothing is compared"))
            continue
        # The deck fence is cut from the document's side: a pin it alone carries is no pin.
        out += _check_pin_render(md, path, kind, phrases, cfg, _report_broken)
    # A table entry whose renders are gone is a guard nothing reads.
    full = {s for s, kinds in by_stem.items() if any(k not in tables for k in kinds)}
    out += [("claims.table", f"must_appear names {s}, which has no render but a deck with its own list")
            for s in sorted(set(pins["must_appear"]) - full)]
    for kind, name in tables.items():
        have = {s for s, kinds in by_stem.items() if kind in kinds}
        out += [("claims.table", f"{name} names {s}, which has no {kind} render") for s in sorted(set(pins[name]) - have)]
    # Normalised (lexically, never through a link) before any filter: a glob that climbs (`../notes/*.md`)
    # yields `<root>/../notes/…`, whose first part as written is `..`, so the one-document filter below
    # dropped it and a planted retired claim passed `pitch check <doc>` while the root's check caught it.
    # resolve() would judge a link by its target's folder, and crash on a document linked from outside.
    root_n = Path(os.path.abspath(root))
    retired, scan = cfg.claims["retired"], cfg.claims["retired_scan"]
    # (normalised path, the path the glob gave): the first names and owns it, the second is the one read
    # (through a linked folder `shared/../x.md` normalises to a file that is not there). Keyed by both
    # names, one entry per (normalised name, real file): two files that normalise alike are both read,
    # and each spelling keeps its own owner, whatever the glob order
    real = {}
    for pattern in scan:
        for p in root_n.glob(pattern):
            if p.is_file():
                real.setdefault((Path(os.path.normpath(p)), os.path.realpath(p)), p)
    entries = sorted((norm, src) for (norm, _), src in real.items())
    if only is not None:
        # One document's files are every top-level entry under the root named from its stem (itself, its
        # renders, a deck folder with no project/ yet, a draft or an assets folder beside it), the longest
        # stem winning; a file outside the root, or under it but named from no document's stem, is no
        # document's, and every document's check reads it, as the root's check does.
        # A stem owns a name only up to a separator (`plan` never owns `planning-notes.md`), and this
        # document's own file and renders stay its own whatever longer stem shares their start.
        stems = sorted((md.stem for md in documents(root_n, cfg)), key=len, reverse=True)
        mine = {first_part(p, root_n) for p in documents(root_n, cfg, only)}
        mine |= {first_part(p, root_n) for _, p, _ in found}

        def owner(top):
            return next((st for st in stems if top == st or (top.startswith(st) and top[len(st)] in "-._")), None)

        def keep(p):
            top = first_part(p, root_n)
            return top is None or top in mine or owner(top) in (None, only)
        entries = [(p, src) for p, src in entries if keep(p)]
    # A guard that compares nothing is a finding, never a silent pass (as `claims.table` is for pins):
    # no retired claim at all, where `require_retired` is true (opt-in, the owner 2026-11-02: an adopter
    # that retired nothing stays green); claims to keep out but a scan that reads no file, always.
    if not retired:
        if cfg.claims["require_retired"]:
            out.append(("claims.retired", "the retired list is empty, so no corrected claim is kept out: "
                                          "retire one, or set require_retired false"))
    elif not entries:
        what = f"none of {only}'s files" if only is not None else "no file"
        out.append(("claims.retired", f"retired_scan {scan!r} reads {what}, so {len(retired)} retired "
                                      f"claim(s) are compared with nothing"))
    retired_needles = {claim: _retired_html_needles(claim) for claim, _ in retired}
    for path, src in entries:
        raw = render_text(src) if src.is_dir() else src.read_text(encoding="utf-8")
        browser_text, literal_text = normalise(raw), normalise(raw, literal=True)
        is_html = src.is_dir() or src.suffix.lower() in (".html", ".htm")
        html_runs = _html_runs(raw) if retired and is_html else ()
        for claim, why in retired:
            hit = _paired_match(claim, browser_text, literal_text)
            if not hit and html_runs:
                hit = any(needle in run for needle in retired_needles[claim] for run in html_runs)
            if hit:
                # the file read: through a linked folder its normalised name is another file
                name = (os.path.relpath(path, root_n) if os.path.realpath(path) == os.path.realpath(src)
                        else str(src.relative_to(root_n)))
                out.append(("claims.retired", f"{name}: {claim!r} - {why}"))
    return out


# ------------------------------------------------------------------------------------------------
# The sidecar: where each render was published
# ------------------------------------------------------------------------------------------------
#
# Each render has its own spacesheep space, carried across checkouts by its sidecar. Old Artifact
# entries still validate and retain their URLs; a note asks for an explicit republish, never a
# migration during a check. Other keys remain free-form notes (config.md, section 12).

# The keys each render's entry must carry, by its key under `published`.
SIDECAR_RENDERS = {
    "memo": ("url", "first_published"),
    "admiral_deck": ("url", "first_published", "type_url"),
    "commodore_deck": ("url", "first_published", "type_url"),
}
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
BLOB = re.compile(r"/_blob/[A-Za-z0-9_-]+")
SPACE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}")
SOURCE_SHA = re.compile(r"[0-9a-fA-F]{12,64}")


def source_sha(value):
    return isinstance(value, str) and bool(SOURCE_SHA.fullmatch(value))


def spacesheep_entry(entry):
    return isinstance(entry, dict) and (entry.get("provider") == "spacesheep" or "space" in entry)


def legacy_publish_notes(data):
    pub = data.get("published", {}) if isinstance(data, dict) else {}
    if not isinstance(pub, dict):
        return []
    return [f"published.{key}: legacy Artifact URL kept; republish this render to spacesheep"
            for key, entry in pub.items() if key in SIDECAR_RENDERS and isinstance(entry, dict)
            and not spacesheep_entry(entry)]


def _https(value):
    return isinstance(value, str) and value.startswith("https://") and len(value) > len("https://")


def _date(value):
    if not (isinstance(value, str) and DATE.fullmatch(value)):
        return False
    try:
        datetime.date.fromisoformat(value)
    except ValueError:
        return False
    return True


def sidecar_problems(data, md_name):
    """What is wrong with one sidecar's parsed JSON, as messages; [] when its shape holds."""
    if not isinstance(data, dict):
        return ["is not a JSON object"]
    out = []
    if "document" in data and data["document"] != md_name:
        out.append(f"document is {data['document']!r}, but the sidecar sits beside {md_name}")
    pub = data.get("published")
    if not isinstance(pub, dict) or not pub:
        out.append("has no published entry: a sidecar exists to carry each render's URL")
        pub = {}
    spaces = {}
    for key, entry in pub.items():
        if key not in SIDECAR_RENDERS:
            out.append(f"published.{key} is no render the sidecar records ({', '.join(SIDECAR_RENDERS)})")
            continue
        if not isinstance(entry, dict):
            out.append(f"published.{key} is not an object")
            continue
        required = ("url", "first_published", "space") if spacesheep_entry(entry) else SIDECAR_RENDERS[key]
        missing = [k for k in required if k not in entry]
        if missing:
            out.append(f"published.{key} lacks {', '.join(missing)}")
        out += [f"published.{key}.{k} is {entry[k]!r}, not an https URL"
                for k in ("url", "type_url") if k in entry and not _https(entry[k])]
        if "provider" in entry and entry["provider"] != "spacesheep":
            out.append(f"published.{key}.provider must be spacesheep")
        if "base_sha" in entry and not source_sha(entry["base_sha"]):
            out.append(f"published.{key}.base_sha is not a source version (12 to 64 hex characters)")
        if "space" in entry:
            space = entry["space"]
            if not isinstance(space, str) or not SPACE.fullmatch(space):
                out.append(f"published.{key}.space is not a space id")
            elif space in spaces:
                out.append(f"published.{key}.space also belongs to {spaces[space]}: a space per render")
            else:
                spaces[space] = key
        if "first_published" in entry and not _date(entry["first_published"]):
            out.append(f"published.{key}.first_published is {entry['first_published']!r}, not a YYYY-MM-DD date")
    assets = data.get("assets", {})
    # An upload's URL as the Artifact tool returns it: https, or the deck's own root-relative /_blob/<id>.
    if not isinstance(assets, dict) or not all(isinstance(k, str) and (_https(v) or (isinstance(v, str) and BLOB.fullmatch(v)))
                                               for k, v in assets.items()):
        out.append("assets is not {file: https URL or /_blob/<id>}")
    images = data.get("images", [])
    if not isinstance(images, list):
        out.append("images is not a list")
        images = []
    for i, img in enumerate(images):
        if not (isinstance(img, dict) and all(isinstance(img.get(k), str) and img.get(k) for k in ("file", "route", "prompt"))):
            out.append(f"images[{i}] lacks one of file, route, prompt")
        elif img["route"] not in IMAGE_ROUTES[1:]:
            out.append(f"images[{i}].route is {img['route']!r}, not one of {', '.join(IMAGE_ROUTES[1:])}")
    return out


def check_sidecars(root, cfg, only=None):
    """Every sidecar's shape, and, for the root, a sidecar whose document is gone."""
    suffix = cfg.naming["sidecar_suffix"]
    docs = documents(root, cfg, only)
    out = []
    for md in docs:
        path = md.with_name(md.stem + suffix)
        if not path.exists():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except ValueError as e:
            out.append(("sidecar.shape", f"{path.name}: not JSON ({e})"))
            continue
        out += [("sidecar.shape", f"{path.name}: {m}") for m in sidecar_problems(data, md.name)]
        for note in legacy_publish_notes(data):
            print(f"pitch: {path.name}: {note}", file=sys.stderr)
        out += [("sidecar.stale", f"{path.name}: {m}") for m in sidecar_stale(data, md, cfg)]
    if only is None:
        # A sidecar beside no document holds URLs nothing will update: the document was renamed
        # or deleted and its sidecar left behind.
        owned = {md.with_name(md.stem + suffix) for md in docs}
        for folder in sorted({Path(root)} | {md.parent for md in docs}):
            out += [("sidecar.shape", f"{p.name}: no document {p.name[: -len(suffix)]}.md beside it")
                    for p in sorted(folder.glob("*" + suffix))
                    if p not in owned and p.name != suffix and p != cfg.path
                    # a document the glob leaves out still owns its sidecar
                    and not p.with_name(p.name[: -len(suffix)] + ".md").exists()]
    return out


# ------------------------------------------------------------------------------------------------
# The root: nothing unpaired, something to check
# ------------------------------------------------------------------------------------------------

def check_root(root, cfg, only=None):
    """Every finding under root, as (rule id, message). `only`, a document's stem, narrows the check
    to that document and its renders; another document's orphans belong to the root's own check, and
    this document's own deck folder with no project/ is still an orphan here."""
    root = Path(root).resolve()
    out = []
    found = renders(root, cfg, only)
    if not found:
        what = f"{only} has no render" if only is not None else "no document has any render"
        out.append(("root.vacuous", f"{root}: {what}, so every check would pass by finding nothing"))
    if only is not None:
        # The document's own deck folders still count: one with no project/ is no render, and
        # would otherwise pass this check by never being seen.
        seen_dirs = {p.parent for _, p, k in found if k in DECK_KINDS}
        out += [("root.orphan", f"{d.name}: a deck folder no check sees (no project/)")
                for d in (root / (only + s) for s in cfg.deck_suffixes)
                if d.is_dir() and d not in seen_dirs]
        return (out + _check_renders(found, cfg) + check_exemptions(root, cfg, only)
                + check_claims(root, cfg, only, _report_broken=False)
                + check_sidecars(root, cfg, only) + check_documents(root, cfg, only))
    seen_files = {p for _, p, k in found if k in ("memo", "single")}
    orphans = [h.name for h in root.glob("*.html") if h not in seen_files]
    out += [("root.orphan", f"{n}: an HTML render with no document of its name, so nothing checks it") for n in orphans]
    seen_dirs = {p.parent for _, p, k in found if k in DECK_KINDS}
    suffixes = tuple(cfg.deck_suffixes)
    out += [("root.orphan", f"{d.name}: a deck folder no check sees (no document, or no project/)")
            for d in sorted(root.iterdir()) if d.is_dir() and d.name.endswith(suffixes) and d not in seen_dirs]
    out += _check_renders(found, cfg)
    out += check_exemptions(root, cfg)
    out += check_claims(root, cfg, _report_broken=False)
    out += check_sidecars(root, cfg)
    out += check_documents(root, cfg)
    return out


def _check_renders(found, cfg):
    out = []
    for md, path, kind in found:
        if kind in DECK_KINDS:
            out += check_folder_deck(path, cfg)
        if kind == "admiral":
            out += check_admiral(md, path, cfg)
        elif kind == "commodore":
            out += check_commodore(md, path, cfg)
        elif kind == "memo":
            out += check_memo(path, cfg, md)
        elif kind == "single":
            out += check_single_deck(path, cfg)
    return out


# ================================================================================================
# The builder
# ================================================================================================
#
# Why a builder and not hand-written slides: the commonest failure of a document with renders is a
# document corrected without its render, and its cause is that a deck duplicates prose by hand. Here
# the words live once, and the layout is a few functions. Where they live (D2-A, renders S3): a
# ```deck fence at the document's end, so a correction and its slides share one file and one commit;
# or, the export's form, the deck's content file (`slides.json` by default, in `<stem>-admiral-deck/`),
# which still builds so an adopter migrates without a red check. Never both (`deck_source`). Either
# holds a JSON list, one object per slide, in order:
#
#     {"id": "money", "headline": "The budget is enough",
#      "statements": ["$18K for the pilot", "..."],
#      "note": "what the speaker says; every number in it must be in the document",
#      "graphic": {"kind": "track", "values": [140, 0], "of": 420},      optional
#      "centred": true}                                                   optional
#
# The commodore deck, sent and read alone (renders S6), is built from the same list, with five keys
# only it reads:
#
#      "detail": ["a line the reader alone needs", "..."],                 optional, after the statements
#      "links": [{"text": "The whole review", "url": "https://..."}],       optional, after the detail
#      "admiral": false                                                     optional: the commodore's alone
#      "key": "the slide's point, 14 words at most",                        optional: a callout above the statements
#      "visual": {"kind": "image", "url": "https://<asset host>/a.png",     optional: beside the text, or under it
#                 "alt": "what it shows", "caption": "...", "wide": true}   with `wide` (caption and wide optional)
#      "visual": {"kind": "figure", "src": "<stem>/flow.svg",               optional: an SVG the page shows too, beside the
#                 "alt": "what it shows"}                                    text or a cover's title, or under it with `wide`
#      "visual": {"kind": "stats", "arrow": true, "caption": "...",         optional: 2 to 4 tiles, full width, under it;
#                 "tiles": [{"value": 40, "label": "minutes"},              `key` stresses one, `arrow` points from the
#                           {"value": "12", "label": "after", "key": true}]}  first of two to the second
#      "visual": {"kind": "table", "columns": ["Route", "Trips"],           optional: 2 to 5 columns, 1 to 6 rows, a cell
#                 "rows": [["North", 7], ["East", 12]], "highlight": 1}     text or a number; `highlight` counts from 0
#      "visual": {"kind": "timeline", "now": 0,                             optional: 2 to 6 steps; `now` counts from 0
#                 "steps": [{"when": "9 March", "what": "Pilot opens"}, ...]}
#      "visual": {"kind": "options", "options": [{"name": "Rent", "lines":  optional: 2 to 4 cards, up to 4 lines each;
#                 ["$3K a month"], "pick": true}, {"name": "Buy"}]}         `pick` marks one Recommended
#      "visual": {"kind": "flow", "highlight": 1,                           optional: 2 to 4 steps, `body` optional; the
#                 "steps": [{"label": "Ask", "body": "by mail"}, ...]}      one drawing here a cover takes, beside its title
#      "visual": {"kind": "screen", "title": "acme check",                  optional: beside the text, or under it with
#                 "from": "<stem>/check.txt", "range": [3, 9]}              `wide`; 1 to 12 lines of a recording, `range`
#                                                                           counts from 1; or "lines": ["$ go", ...] typed
#
# The admiral deck skips a slide marked `"admiral": false` and never shows `detail`, `links`, `key` or `visual`;
# the commodore shows every slide, its statements, its detail and its links, each a block of its own. Neither
# `key` nor `visual` shares a slide with a `graphic`.
#
# In each deck the first slide is the cover. `centred` defaults to true for the first and the last
# slide (they are statements), false for the rest, which hang from the top margin so the title does
# not hop between neighbouring slides. A `graphic` has one entry per statement: `track` fills an outlined
# bar in proportion to value/of (0 reads as an empty track, not a missing bar); `weeks` draws `of`
# slots and fills the span [first, last] given for each statement. Write NBSP ("a small") in a
# headline to keep the article with its noun.

# The markup stays inside the Slides runtime's subset: a statement is a `p`, its dot or its graphic
# painted `div`s. A styled `span` would be dropped on read (the runtime allows `span` for colour
# only, not size), and the slide would silently lose its text.

def _fmt(x):
    """A fence number as a slide prints it: 12, 4.5, 2400000, never 2.4e+06 (a number to print otherwise is text)."""
    if not isinstance(x, float):
        return str(x)
    exact = format(Decimal(repr(x)), "f")
    return exact.rstrip("0").rstrip(".") if "." in exact else exact


def _cell(x):
    return x if isinstance(x, str) else _fmt(x)


# A table's column of figures, set to its right edge: an amount (a sign, a currency, a number, a short unit or a count of
# time, a rate: `−$3`, `A$5`, `12 000 km`, `$30/month`, `5 days`), a range of two (`10-12`, `$3K–$5K`), a ratio (`4.5:1`) or
# a score (`8/10`), beside the gaps such a column has. A date (`14 May`, `14/03`, `03/2026`, `2026-03`, `14.03.2026`) and a
# time of day (`10:30`, `9 am`) are no figures. `14.03` alone cannot be told from a number, nor `3/14` from a score, and a
# short month is known in English and German only (`5 avr` reads as a unit).
_SIGN = r"[-+\u2212\u2013\u00b1~\u2248<>\u2264\u2265]?\s?"
_CURRENCY = (r"(?:(?:[a-z]{1,3})?[$\u00a2-\u00a5\u20a0-\u20cf]\s?|(?:USD|EUR|GBP|CHF|JPY|CNY|INR|AUD|CAD|NZD|SGD|HKD|SEK|NOK|DKK|PLN|CZK|"
             r"HUF|RON|TRY|ILS|RUB|UAH|KRW|BRL|MXN|ZAR|AED|THB)\s?)?")
_NUMBER = r"(?:\d{1,3}(?:(?:[\s.'\u2019]\d{3})+|(?:,\d{2,3})*,\d{3})(?:[.,]\d+)?|\d+(?:[.,]\d+)?|[.,]\d+)"
_NO_UNIT = r"(?!\s?(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|m\u00e4r|mrz|mai|okt|dez|[ap]\.?m\b))"
_UNIT = (r"(?:\s?(?:(?:thousand|million|billion|second|sec|minute|min|hour|hr|day|week|month|quarter|year)s?|h\d\d|"
         r"[^\s\d()/:.,\u2013-]{1,3}[23]?))?(?:\s?/\s?[^\W\d]{1,8})?")
_AMOUNT = _CURRENCY + _SIGN + _NUMBER + _NO_UNIT + _UNIT
_FIGURE = rf"{_SIGN}{_AMOUNT}(?:\s?[-\u2013]\s?{_AMOUNT}|:\d(?!\d))?"
FIGURE_CELL = re.compile(rf"{_FIGURE}|\({_FIGURE}\)", re.I)
MONTH_CELL = re.compile(r"\d{1,2}\s?/\s?(?:19|20)\d\d|(?:19|20)\d\d-(?:0[1-9]|1[0-2])")
SCORE_CELL = re.compile(r"(\d+(?:\.\d+)?)\s?/\s?([1-9]\d*)")


def _is_figure(cell):
    if MONTH_CELL.fullmatch(cell):
        return False
    score = SCORE_CELL.fullmatch(cell)
    return float(score[1]) <= int(score[2]) if score else bool(FIGURE_CELL.fullmatch(cell))


NO_FIGURE = ("", "-", "\u2212", "\u2013", "\u2014", "n/a")


def _label(x):
    """A drawn label's fence text as characters: its entities decoded, once, and its spacing as SVG draws it."""
    return re.sub(r"[ \t\r\n\f]+", " ", decode(_cell(x))).strip(" ")


RECORDING_MAX = 1_000_000               # bytes: a file a slide shows a few lines of
SCREEN_LINES = 12


def file_problem(md, src, end, what):
    """Why SRC, a file the deck fence of MD names, cannot be drawn, or None. A WHAT is a regular file ending in END in the
    document's own folder, <stem>/, named by its path there letter for letter: a link, or a spelling that only this disk
    takes for the file's (`Check.txt`), would pass by a list that holds the file by its name (keel/never-mirrored)."""
    md, parts = Path(md), Path(src).parts
    if ".." in parts or len(parts) < 2 or parts[0] != md.stem:
        return f"{src}: a {what} lives in the document's own folder, {md.stem}/"
    if not src.endswith(end):
        return f"{src}: a {what} is a {end} file"
    at = md.parent
    try:
        for part in parts:
            if part not in os.listdir(at):
                return f"{src}: no such file beside {md.name} (a name is matched letter for letter)"
            at = at / part
            if at.is_symlink():
                return f"{src}: {at.relative_to(md.parent)} is a link; a {what} and its folders are files of their own"
        if not at.is_file():
            return f"{src}: is no regular file"
        size = at.stat().st_size
    except OSError as e:
        return f"{src}: does not read: {e.strerror}"
    return f"{src}: {size} bytes, over {RECORDING_MAX}; a {what} is small" if size > RECORDING_MAX else None


# Characters that show nothing of themselves but change the one before: joiners, variation signs, fillers.
SIGNS = re.compile("[\u034f\u115f\u1160\u17b4\u17b5\u180b-\u180f\u200c\u200d\u3164\ufe00-\ufe0f\uffa0\U000e0100-\U000e01ef]")
UNSEEN = re.compile("[\u2065\ufff0-\ufff8\U000e0000-\U000e0fff]")          # no category says so of the unassigned ones
# The flags of England, Scotland and Wales: a black flag, their letters as tags, and the tag that ends them.
FLAGS = re.compile("\U0001f3f4\U000e0067\U000e0062(?:\U000e0065\U000e006e\U000e0067|\U000e0073\U000e0063\U000e0074|\U000e0077\U000e006c\U000e0073)\U000e007f")


def _blank(text):
    """Whether TEXT shows nothing: spaces, signs and a braille chart's empty cells (U+2800) alone."""
    return not re.sub(r"[\s\u2800]+", "", SIGNS.sub("", text))


def _hidden(text):
    """The first character of TEXT that hides something from a reader, or None: `9` and `0` with one between them read as
    90, and the checks read two numbers. A sign (SIGNS) belongs after an emoji, a symbol, a kanji or a letter of a script
    that joins, so it hides only after a character that takes none: a digit, a currency, a Latin, Greek or Cyrillic
    letter, plain punctuation. A keycap (`1`, U+FE0F, U+20E3) keeps its own; a braille chart's blank (U+2800) is a gap
    that shows; a region's flag (FLAGS) is one emoji, and any other tag hides. A joiner planted between letters of a
    script that does not join (kanji, Hebrew) is not caught."""
    text = FLAGS.sub("\U0001f3f4", text)
    base = "\u3000"                     # the last character that is no sign; a line's first sign hides nothing
    for i, c in enumerate(text):
        if SIGNS.match(c):
            takes_none = (base < "\u0530" or "\u1e00" <= base < "\u2100") and base not in "\u00a9\u00ae\u203c\u2049"
            takes_none = takes_none or base == "\u2212" or unicodedata.category(base) in ("Nd", "Sc")
            if takes_none and text[i + 1:i + 2] != "\u20e3":
                return c
        elif unicodedata.category(c) in ("Cc", "Cf", "Zl", "Zp") or UNSEEN.match(c):
            return c
        else:
            base = c
    return None


JOINED = re.compile("\u200d[\u2190-\u3000\U0001f000-\U0001faff]\ufe0f?")          # an emoji joined to the one before


def _tab_text(text):
    """TEXT as a tab stop counts it: a combining mark or a sign takes no column; an emoji drawn so by U+FE0F or a skin
    tone, with whatever is joined to it, takes the two of one full-width character."""
    text = JOINED.sub("", re.sub(".[\ufe0f\U0001f3fb-\U0001f3ff]", "\u3000", unicodedata.normalize("NFC", text)))
    return "".join(c for c in text if unicodedata.category(c) not in ("Mn", "Me", "Cf"))


def screen_lines(md, v):
    """The lines a screen card draws. Typed in the fence, an entity is its character; a recording (`from`, a UTF-8 .txt) is
    what a program printed, so `&lt;` in it is four characters. A tab runs to the terminal's next stop. ValueError says why
    the lines cannot be shown."""
    src, first = v.get("from"), 1
    if src is None:
        lines = [decode(x) for x in v["lines"]]
    else:
        why = file_problem(md, src, ".txt", "transcript")
        if why:
            raise ValueError(why)
        try:                            # bytes: read_text() would make lines of a progress bar's bare returns
            text = (Path(md).parent / src).read_bytes().decode("utf-8-sig")
        except (OSError, UnicodeDecodeError) as e:
            raise ValueError(f"{src}: does not read as UTF-8 text: {e}") from None
        text = text.replace("\r\n", "\n")     # a range counts the blank lines at the end, as an editor does
        lines = (text[:-1] if "range" in v and text.endswith("\n") else text.rstrip("\n")).split("\n")
        first, last = v.get("range", (1, len(lines)))
        if last > len(lines):
            raise ValueError(f"{src}: its range ends at line {last}, and it has {len(lines)}")
        if last - first >= SCREEN_LINES:
            raise ValueError(f"{src}: a screen shows 1 to {SCREEN_LINES} lines, not {last - first + 1}: name the ones to show, "
                             '"range": [first, last]')
        lines = lines[first - 1:last]
    named, out = f"{src}: " if src else "its screen's ", []
    for n, line in enumerate(lines, first):
        parts = line.rstrip(" \t").split("\t")
        row = "".join(x + " " * (8 - _columns(_tab_text(x)) % 8) for x in parts[:-1]) + parts[-1]     # each starts at a stop
        odd = _hidden(row)
        if odd:
            raise ValueError(f"{named}line {n} holds a control or hidden character (U+{ord(odd):04X}), such as a terminal's colour code "
                             "or a progress bar's return: record it without them")
        out.append(row)
    if all(map(_blank, out)):
        raise ValueError(f"{named}lines hold nothing to read")
    return out


# An image line as the captain page reads one: keel's IMAGE_LINE_RE, its shape copied, since the peer may be absent.
IMAGE_LINE = re.compile(r'!\[[^\]]*\]\(<?([^)\s>]+\.svg)>?(?:\s+"[^"]*")?\)', re.I)
SVG_NS = "{http://www.w3.org/2000/svg}"
# What a style="…" of the file may set: each becomes the attribute of its name, which is all a slide's figure carries.
STYLED = {*_SET, *_HEADS, "clip-path", "stop-color"}
FIGURE_DEPTH = 60


def _figure_root(md, src):
    """The root element of the SVG file a figure names, read as XML, as the captain page reads it. ValueError says why not."""
    import xml.etree.ElementTree as ET
    why = file_problem(md, src, ".svg", "figure")
    if why:
        raise ValueError(why)
    try:
        text = (Path(md).parent / src).read_bytes().decode("utf-8-sig")
        odd = re.search(r"<!\s*(?:DOCTYPE|ENTITY|\[CDATA\[)|<\?xml-stylesheet", text, re.I)
        if odd:
            raise ValueError(f"{src}: holds {odd[0]}, in a comment too: take it out, and write its text plainly")
        root = ET.fromstring(text)
    except (OSError, UnicodeDecodeError, ET.ParseError, RecursionError) as e:
        raise ValueError(f"{src}: does not read as an SVG: {e}") from None
    if root.tag != f"{SVG_NS}svg":
        raise ValueError(f'{src}: its root is no <svg xmlns="{SVG_NS[1:-1]}">')
    return root


def figure_labels(md, v):
    """The text of each label of a figure, from its file, for plan.carried: as the slide draws it, so with no word of a title
    or a description inside it. None where the file does not read (commodore.figure's)."""
    try:
        root = _figure_root(md, v["src"])
    except ValueError:
        return []
    out = []
    for label in root.iter(f"{SVG_NS}text"):
        said, stack = [], [label]
        while stack:
            x = stack.pop()
            if isinstance(x, str):
                said.append(x)
                continue
            for kid in reversed(x):
                stack += [kid.tail or ""] if kid.tag in (f"{SVG_NS}title", f"{SVG_NS}desc") else [kid.tail or "", kid]
            said.append(x.text or "")
        out.append(html.escape(" ".join("".join(said).split()), quote=False))
    return out


def _placed(md, src, cfg):
    """Whether the document's body shows a figure by an image line of its own, one the page's block reader inlines, in a
    quote or a list too: so whoever has the page has the figure the deck shows."""
    seen, want = _FigureLinks(), re.sub(r"^(?:\./)+", "", src)
    try:
        _blocks(list(enumerate(Path(md).read_text(encoding="utf-8").split("\n"), 1)), cfg, [], seen)
    except RecursionError:              # nested past reading: no page is made of it either
        return False
    return any(m and re.sub(r"^(?:\./)+", "", m[1]) == want for m in map(IMAGE_LINE.fullmatch, seen.lines))


def _figure_attrs(el, prefix):
    """An element's attributes as a slide's figure carries them: its style's declarations over them (CSS wins), `px`
    dropped, each id and each url(#id) under the slide's prefix. ValueError for what would read another way there."""
    given = {k: v.strip() for k, v in el.attrib.items() if k != "style"}
    faults = []
    for k, v in parse_style(el.attrib.get("style") or "", faults).items():
        if k not in STYLED:
            raise ValueError(f"styles {k}, which a figure may not")
        if k == "font-size" and not v.endswith("px"):
            raise ValueError(f"styles font-size:{v[:20]}: in a style a size is a number and px")
        given[k] = v
    if faults:
        raise ValueError(f"styles {faults[0][:40]} twice or with a mark: write it once, plainly")
    for k, v in given.items():
        name = k.lower()
        if k.startswith("{") or SVG_CASE.get(name, name) != k:
            k = k.replace("{http://www.w3.org/XML/1998/namespace}", "xml:").rpartition("}")[2]
            raise ValueError(f"carries {k}, which a figure may not")
        v = v[:-2] if k != "id" and re.fullmatch(f"{SNUM}px", v) else v
        v = re.sub(r"^url\(\s*(['\"]?)#([\w.-]+)\1\s*\)$", rf"url(#{prefix}f-\2)", v)
        given[k] = f"{prefix}f-{v}" if k == "id" else v
    return given


def figure_svg(md, v, sid, cfg, width, hmax):
    """An SVG file of the document's own as the markup of a slide's figure, at most WIDTH by HMAX px: its styles as attributes,
    its ids the slide's, its titles and descriptions replaced by the fence's alt. ValueError names the file, the
    element and the rewrite where figure_faults() finds that a viewer and a check could read it differently."""
    src = v["src"]
    root = _figure_root(md, src)
    if not IMAGE_LINE.fullmatch(f"![a]({src})"):
        raise ValueError(f"{src}: rename the file: the page's image line takes no space, `)` or `>` in a path")
    if not _placed(md, src, cfg):
        raise ValueError(f"{src}: no image line of {Path(md).name}'s body shows it, so the captain page would not carry the figure the deck "
                         f"shows: give it a line of its own, ![what it shows]({src}), a blank line above and below")
    # the file's ids take `f-`, so none is the figure's own; a slide id may hold a space, which no url(#id) can
    prefix = re.sub(r"[^\w.-]", "-", sid) + "-"
    parts, stack = [], [(root, 0)]
    while stack:
        el, depth = stack.pop()
        if isinstance(el, str):
            parts.append(el)
            continue
        for k in () if depth else ("{http://www.w3.org/XML/1998/namespace}space", "id", "version", "preserveAspectRatio", "x", "y"):
            el.attrib.pop(k, None)      # the box keeps the viewBox's own shape, so no fit of the two is left to choose
        name = el.tag[len(SVG_NS):] if el.tag.startswith(SVG_NS) else el.tag.rpartition("}")[2]
        tail = html.escape(el.tail or "", quote=False) if depth else ""
        if name in ("title", "desc"):
            parts.append(tail)
            continue
        try:
            if not el.tag.startswith(SVG_NS) or depth and name == "svg" or name.lower() not in FIGURE_SHAPES or SVG_CASE.get(name.lower(), name.lower()) != name:
                raise ValueError("is outside what a figure may hold: draw it with plain shapes and <text>")
            if depth > FIGURE_DEPTH:
                raise ValueError(f"nests more than {FIGURE_DEPTH} deep: ungroup it")
            attrs = _figure_attrs(el, prefix)
        except ValueError as e:
            raise ValueError(f"{src}: <{name}> {e}") from None
        head = ""
        if not depth:
            size = [attrs.pop(k, "") for k in ("width", "height")]
            box = re.split(r"[ ,]+", attrs.get("viewBox") or f"0 0 {' '.join(size)}")
            if len(box) != 4 or not all(re.fullmatch(SNUM, x) for x in box) or min(map(float, box[2:])) <= 0:
                raise ValueError(f"{src}: <svg> needs a viewBox of four numbers, or a width and a height in px, above 0")
            w, h = map(float, box[2:])
            scale = min(width / w, hmax / h)
            attrs = {"id": f"{prefix}figure", "width": _fmt(round(w * scale, 2)), "height": _fmt(round(h * scale, 2)), **attrs,
                     "viewBox": " ".join(box)}
            head = f"<title>{html.escape(_label(v['alt']), quote=False)}</title>"
        parts.append(f"<{name}" + "".join(f' {k}="{html.escape(x, quote=True)}"' for k, x in attrs.items()) + ">" + head
                     + html.escape(el.text or "", quote=False))
        stack.append((f"</{name}>{tail}", 0))
        stack += [(kid, depth + 1) for kid in reversed(el)]
    drawn = "".join(parts).replace("\r", "\n")        # a slide's file is read back with its line ends as \n
    slide = Slide(f"<section style=\"font-family:{Look(cfg).font}\">{drawn}</section>")
    bad = figure_faults(slide.section.children[0], cfg)
    if bad:
        raise ValueError(f"{src}: " + "; ".join(bad[:4]))
    return drawn


class Look:
    def __init__(self, cfg, doc=None):
        L = cfg.layout
        self.cfg, self.doc = cfg, doc           # the document: a recording and a figure are files beside it
        self.ink, self.muted, self.accent = L["ink"], L["muted"], L["accent"]
        self.paper, self.raised = L["paper"], L["raised"]
        self.font = (f"'{cfg.face_family}', {cfg.face_stack}" if cfg.face_family else cfg.face_stack)
        self.head_px, self.cover_head_px = L["head_px"], L["cover_head_px"]
        self.stmt_px, self.lone_stmt_px, self.cover_stmt_px = (L["statement_px"], L["lone_statement_px"],
                                                               L["cover_statement_px"])
        self.leading, self.text_w, self.head_w = L["leading"], L["text_w"], L["head_w"]
        self.head_ls, self.stmt_ls = L["head_letter_spacing_px"], L["statement_letter_spacing_px"]
        self.head_gap, self.row_gap, self.transition = L["head_gap_px"], L["row_gap_px"], L["transition"]

    def statement(self, text, px, cover=False, width=None):
        width = width or self.text_w
        if cover:
            return f'<p style="font-size:{px}px;line-height:1.3;color:{self.muted};width:{width}px">{text}</p>'
        return (f'<p style="font-size:{px}px;line-height:{self.leading};font-weight:700;'
                f'letter-spacing:{self.stmt_ls}px;width:{width}px">{text}</p>')

    def bullet_row(self, text, px, width=None):
        # The dot sits in a box one line tall, so it centres on the first line, not on a wrapped pair.
        line = round(px * self.leading)
        return ('<div style="display:flex;gap:40px;align-items:start">'
                f'<div style="flex:none;width:28px;height:{line}px;display:flex;align-items:center">'
                f'<div style="flex:none;width:28px;height:28px;border-radius:50%;background:{self.accent}"></div></div>'
                f'{self.statement(text, px, width=width)}</div>')

    def track(self, value, of):
        border = 3
        fill = round((self.text_w - 2 * border) * value / of)
        bar = f'<div style="flex:none;width:{fill}px;background:{self.accent}"></div>' if fill else ""
        return (f'<div style="display:flex;width:{self.text_w}px;height:32px;border:{border}px solid {self.muted};'
                f'border-radius:16px;overflow:hidden">{bar}</div>')

    def weeks(self, span, of):
        gap = 12
        slot = (self.text_w - gap * (of - 1)) // of
        cells = []
        for w in range(1, of + 1):
            paint = f"background:{self.accent}" if span[0] <= w <= span[1] else f"border:3px solid {self.muted}"
            cells.append(f'<div style="flex:none;width:{slot}px;height:32px;border-radius:8px;{paint}"></div>')
        return f'<div style="display:flex;gap:{gap}px">' + "".join(cells) + "</div>"

    def evidence_row(self, text, px, graphic, i):
        kind, items, of = graphic["kind"], graphic["values"], graphic["of"]
        if kind not in ("track", "weeks"):
            sys.exit(f"graphic kind {kind!r}: the builder draws 'track' and 'weeks'")
        drawn = self.track(items[i], of) if kind == "track" else self.weeks(items[i], of)
        return (f'<div style="display:flex;flex-direction:column;gap:20px">'
                f'{self.statement(text, px)}{drawn}</div>')

    def detail(self, text, px, width=None):
        return (f'<p style="font-size:{px}px;line-height:1.3;color:{self.muted};width:{width or self.text_w}px">'
                f"{text}</p>")

    def link(self, link, px, width=None):
        # The runtime underlines a link in its paragraph's colour (S5's probe): it needs no style.
        return (f'<p style="font-size:{px}px;line-height:1.3;width:{width or self.text_w}px">'
                f'<a href="{_href(link["url"])}">{link["text"]}</a></p>')

    def _tint(self, ground):
        """The ground of a callout, and of what a drawing tints, on a slide of this ground."""
        tint = self.cfg.layout["commodore"]["tint"]
        if tint and parse_colour(tint) != parse_colour(ground):
            return tint
        return self.paper if parse_colour(ground) == parse_colour(self.raised) else self.raised

    def callout(self, text, width, ground):
        """The key point on a tinted ground: the configured tint, or the other slide ground where the tint is unset
        or is this slide's own (_tint)."""
        tint = self._tint(ground)
        px = self.cfg.layout["commodore"]["key_px"]
        return (f'<div style="display:flex;flex-direction:column;background:{tint};padding:20px 32px;'
                f'border-left:12px solid {self.accent};width:{width}px">'
                f'<p style="font-size:{px}px;line-height:1.25;font-weight:700;width:{width - 76}px">{text}</p></div>')

    def image(self, v, width, height):
        return (f'<img src="{_href(decode(v["url"]))}" alt="{html.escape(decode(v["alt"]), quote=True)}" '
                f'style="flex:none;width:{width}px;height:{height}px;border-radius:16px;object-fit:cover">')

    def _lines(self, sid, text, width, px, weight=400, most=3, what="label"):
        """A drawn label (_label's text) set in lines of at most `width` px, broken at ordinary spaces; refused where a
        word is wider than that or the lines pass `most`: SVG text neither wraps nor shrinks, and the next box is painted over it."""
        lines = []
        for word in text.split(" "):
            if label_width(word, px, self.cfg, weight) > width:
                sys.exit(f"{sid}: its {what} “{text[:40]}” needs {label_width(word, px, self.cfg, weight):.0f}px for "
                         f"“{word[:40]}”, and has {width:.0f}px: shorten it" + ", or put a space where it may break" * (most > 1))
            if lines and label_width(f"{lines[-1]} {word}", px, self.cfg, weight) <= width:
                lines[-1] += f" {word}"
            else:
                lines.append(word)
        if len(lines) > most:
            sys.exit(f"{sid}: its {what} “{text[:40]}” runs to {len(lines)} lines in {width:.0f}px (limit {most}): shorten it")
        return lines

    @staticmethod
    def _t(x, y, text, px, fill, weight=400, anchor="", family=""):
        at = (f' text-anchor="{anchor}"' if anchor else "") + (f' font-family="{family}"' if family else "")
        return (f'<text x="{x:.0f}" y="{y:.0f}" font-size="{px}" font-weight="{weight}" fill="{fill}"{at}>'
                f"{html.escape(text, quote=False)}</text>")

    def _block(self, x, top, lines, px, fill, weight=400, lead=1.25, anchor=""):
        """Lines set down from top, each baseline three tenths of the type above its line's foot."""
        return "".join(self._t(x, top + px * lead * (i + 1) - px * 0.3, ln, px, fill, weight, anchor)
                       for i, ln in enumerate(lines))

    @staticmethod
    def _rect(x, y, w, h, fill, rx=0):
        return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}"></rect>'

    @property
    def quiet(self):
        """An arrow's, a rule's and a card's edge's colour: a mark, so the check holds it at 3:1 on the slide."""
        return self.cfg.layout["commodore"]["quiet"] or self.muted

    def _arrow(self, a, b, y):
        """An arrow from a to b at the height y."""
        return (f'<line x1="{a}" y1="{y}" x2="{b - 20}" y2="{y}" stroke="{self.quiet}" stroke-width="8"></line>'
                f'<polygon points="{b - 20},{y - 22} {b},{y} {b - 20},{y + 22}" fill="{self.quiet}"></polygon>')

    @staticmethod
    def _held(sid, what, h, hmax, cut):
        if h > hmax:
            sys.exit(f"{sid}: its {what} {h}px, and the slide leaves {hmax}px (at most layout.commodore.visual_h): {cut}")

    def draw_stats(self, sid, v, w, hmax, ground):
        """(svg, height) of two to four tiles, a big value over its label; the `key` one filled, an arrow between two."""
        C, tiles, arrow = self.cfg.layout["commodore"], v["tiles"], v.get("arrow", False)
        px, big, pad, gap = C["label_px"], C["value_px"], 36, 160 if arrow else 32
        tw = (w - gap * (len(tiles) - 1)) // len(tiles)
        # the value never breaks, so its spaces hold as a no-break space does
        laid = [(self._lines(sid, _label(t["value"]).replace(" ", NBSP), tw - 2 * pad, big, 800, 1, "tile's value")[0],
                 self._lines(sid, _label(t["label"]), tw - 2 * pad, px, 400, 3, "tile's label"), t.get("key", False))
                for t in tiles]
        top = pad + big * 1.1 + 12
        h = math.ceil(top + max(len(lines) for _, lines, _ in laid) * px * 1.25 + pad)
        self._held(sid, "tiles need", h, hmax, "shorten their labels, cut the text above them, or split the slide")
        out = []
        for i, (value, lines, key) in enumerate(laid):
            x = i * (tw + gap)
            fill, ink, num = (self.accent, self.paper, self.paper) if key else (self._tint(ground), self.ink, self.accent)
            out.append("<g>" + self._rect(x, 0, tw, h, fill, 16)
                       + self._t(x + pad, pad + big * 0.9, value, big, num, 800)
                       + self._block(x + pad, top, lines, px, ink) + "</g>")
        if arrow:
            out.append(self._arrow(tw + 32, tw + gap - 32, h // 2))
        return "".join(out), h

    def draw_bars(self, sid, v, w, hmax, ground):
        """A zero-based comparison, its exact tokens checked before geometry uses floats. Each label has its own
        box; a row's painted bar comes last, so it never becomes the labels' ground or pairs with a unit."""
        px = self.cfg.layout["commodore"]["label_px"]
        rows = [dict(r, value=float(Decimal(r["value"])), text=r["value"]) for r in v["rows"]]
        if v.get("sort", True):
            rows.sort(key=lambda r: -r["value"])
        top = max(r["value"] for r in rows)
        lw = math.ceil(max(label_width(r["label"], px, self.cfg, 700 if r["label"] == v.get("highlight") else 400) for r in rows))
        vw = math.ceil(max(label_width(r["text"], px, self.cfg, 700) for r in rows))
        if lw > w * 0.45:
            sys.exit(f"{sid}: a bar's label is {lw}px wide, over the {w * 0.45:.0f}px its column allows: shorten it")
        area = w - lw - 24 - vw - 20
        if area < w * 0.3:
            sys.exit(f"{sid}: its bars keep {area:.0f}px for the bars themselves: shorten the labels or the values")
        metric = self._lines(sid, v["metric"], w, px, 700, 1, "bars' metric")
        heading = math.ceil(px * 1.5)
        pitch = max(px * 2.0, min((hmax - heading) / len(rows), px * 3.2))
        h = math.ceil(round(heading + pitch * len(rows), 6))     # a seventh of the room times seven is a hair over it
        self._held(sid, "bars need", h, hmax, "fewer bars, cut the text above them, or split the slide")
        out = ["<g>" + self._rect(0, 0, w, heading, ground) + self._block(0, 0, metric, px, self.ink, 700) + "</g>"]
        for i, r in enumerate(rows):
            hot = r["label"] == v.get("highlight")
            y, bh = heading + i * pitch, pitch * 0.55
            bw = round(max(area * r["value"] / top, 4 if r["value"] else 0))
            mid, vx = y + pitch / 2 + px * 0.35, lw + 24 + bw + 20
            bar = self._rect(lw + 24, round(y + (pitch - bh) / 2), bw, round(bh), self.accent if hot else self.quiet, 6) if bw else ""
            out.append("<g>" + self._rect(0, y, lw, pitch, ground)
                       + self._t(lw, mid, r["label"], px, self.ink, 700 if hot else 400, "end")
                       + self._rect(vx, y, vw, pitch, ground) + self._t(vx, mid, r["text"], px, self.ink, 700) + bar + "</g>")
        return "".join(out), h

    def draw_table(self, sid, v, w, hmax, ground):
        """(svg, height) of a heading row and one to six rows, a line each: a column of figures set to its right edge,
        the `highlight` row bold on the tint. Each cell has a box of its own, so no cell runs into the next."""
        px, pad, hot = self.cfg.layout["commodore"]["label_px"], 24, v.get("highlight", -1) + 1
        rows = [[_label(c) if _shown_value(c) else "" for c in r] for r in (v["columns"], *v["rows"])]
        weights = [700 if i in (0, hot) else 400 for i in range(len(rows))]
        need = [max(math.ceil(label_width(c, px, self.cfg, weight)) for c, weight in zip(col, weights)) + 2 * pad
                for col in zip(*rows)]
        spare = w - sum(need)
        if spare < 0:
            sys.exit(f"{sid}: its table needs {sum(need)}px across, and has {w}px: fewer columns, or shorter cells")
        edges = [0]
        for n in need:
            edges.append(edges[-1] + n + spare * n // sum(need))
        edges[-1] = w
        told = [[c for c in col[1:] if c.lower() not in NO_FIGURE] for col in zip(*rows)]
        right = [bool(cells) and all(map(_is_figure, cells)) for cells in told]
        rh = px * 2
        h = rh * len(rows)
        self._held(sid, "table needs", h, hmax, "fewer rows, cut the text above it, or split the slide")
        out = []
        for i, (r, weight) in enumerate(zip(rows, weights)):
            ink, fill = self.ink if i else self.muted, self._tint(ground) if i and i == hot else ground
            cells = [self._rect(a, i * rh, b - a, rh, fill)
                     + (self._t(b - pad if end else a + pad, i * rh + px * 1.35, c, px, ink, weight, "end" if end else "")
                        if c else "") for c, a, b, end in zip(r, edges, edges[1:], right)]
            out.append("<g>" + "".join(cells) + "</g>")
        # the rules last, over the rows' grounds
        out += [f'<line x1="0" y1="{i * rh}" x2="{w}" y2="{i * rh}" stroke="{self.quiet if i > 1 else self.ink}" '
                f'stroke-width="{2 if i > 1 else 3}"></line>' for i in range(1, len(rows))]
        return "".join(out), h

    def draw_timeline(self, sid, v, w, hmax, ground):
        """(svg, height) of two to six steps on one line, each a dot with its `when` over it and its `what` under it; the
        step `now` bold, its dot larger and in the accent."""
        px, steps, now = self.cfg.layout["commodore"]["label_px"], v["steps"], v.get("now")
        slot = w // len(steps) // 2 * 2         # even, so a label's middle is a whole pixel
        room, wide = slot - 24, slot - 8        # a date is one line, so it has the wider box: `14 September` among six steps
        laid = [(self._lines(sid, _label(x["when"]), wide, px, 700, 1, "step's when"),
                 self._lines(sid, _label(x["what"]), room, px, 700 if i == now else 400, 3, "step's what"))
                for i, x in enumerate(steps)]
        over = math.ceil(px * 1.25)
        y, under = over + 36, over + 72
        deep = math.ceil(max(len(what) for _, what in laid) * px * 1.25)
        h = under + deep
        self._held(sid, "timeline needs", h, hmax, "shorten its steps, cut the text above it, or split the slide")
        first, last = slot // 2, slot * (len(steps) - 1) + slot // 2
        out = [f'<line x1="{first}" y1="{y}" x2="{last}" y2="{y}" stroke="{self.quiet}" stroke-width="6"></line>']
        for i, (when, what) in enumerate(laid):
            x, hot = i * slot + 12, i == now
            mid = first + i * slot
            dots = ((20, self.accent),) if hot else ((17, self.quiet), (11, ground))
            out.append("<g>" + self._rect(x - 8, 0, wide, over, ground)
                       + self._block(mid, 0, when, px, self.ink, 700, anchor="middle")
                       + "".join(f'<circle cx="{mid}" cy="{y}" r="{r}" fill="{c}"></circle>' for r, c in dots)
                       + self._rect(x, under, room, deep, ground)
                       + self._block(mid, under, what, px, self.ink, 700 if hot else 400, anchor="middle") + "</g>")
        return "".join(out), h

    def draw_options(self, sid, v, w, hmax, ground):
        """(svg, height) of two to four cards, a name over up to four lines; the `pick` on the tint, its edge in the
        accent, and marked Recommended. Each line has a box of its own, so a wrapped one reads as one line."""
        px, opts, gap, pad = self.cfg.layout["commodore"]["label_px"], v["options"], 32, 32
        head = round(px * 1.2)
        cw = (w - gap * (len(opts) - 1)) // len(opts)
        room = cw - 2 * pad
        laid = [(self._lines(sid, _label(o["name"]), room, head, 800, 2, "option's name"),
                 [self._lines(sid, _label(x), room, px, 400, 3, "option's line") for x in o.get("lines", [])],
                 o.get("pick", False)) for o in opts]
        tag, picked = "Recommended", any(pick for *_, pick in laid)
        if picked and label_width(tag, px, self.cfg, 800) > room:
            sys.exit(f"{sid}: the mark “{tag}” on its `pick` needs {label_width(tag, px, self.cfg, 800):.0f}px, and a card has "
                     f"{room:.0f}px: fewer options, no `pick`, or a smaller layout.commodore.label_px")
        named = pad + (math.ceil(px * 1.25) + 8 if picked else 0)
        top = named + math.ceil(max(len(name) for name, *_ in laid) * head * 1.2)
        h = top + max(sum(12 + math.ceil(len(b) * px * 1.25) for b in body) for _, body, _ in laid) + pad
        self._held(sid, "options need", h, hmax, "fewer or shorter lines, cut the text above them, or split the slide")
        out = []
        for i, (name, body, pick) in enumerate(laid):
            x, y = i * (cw + gap), top
            edge, line, fill = (6, self.accent, self._tint(ground)) if pick else (3, self.quiet, ground)
            card = [self._rect(x, 0, cw, h, line, 16), self._rect(x + edge, edge, cw - 2 * edge, h - 2 * edge, fill, 16 - edge)]
            if pick:
                card.append(self._block(x + pad, pad, [tag], px, self.ink, 800))
            card.append(self._block(x + pad, named, name, head, self.ink, 800, 1.2))
            for b in body:
                deep = math.ceil(len(b) * px * 1.25)
                card.append(self._rect(x + pad, y + 12, room, deep, fill) + self._block(x + pad, y + 12, b, px, self.ink))
                y += 12 + deep
            out.append("<g>" + "".join(card) + "</g>")
        return "".join(out), h

    def draw_flow(self, sid, v, w, hmax, ground):
        """(svg, height) of two to four boxes joined by arrows, a label over an optional body; the `highlight` one filled."""
        px, steps, hot, gap, pad = self.cfg.layout["commodore"]["label_px"], v["steps"], v.get("highlight"), 88, 28
        head = round(px * 1.15)
        bw = (w - gap * (len(steps) - 1)) // len(steps)
        room = bw - 2 * pad
        laid = [(self._lines(sid, _label(x["label"]), room, head, 800, 2, "step's label"),
                 self._lines(sid, _label(x["body"]), room, px, 400, 3, "step's body") if "body" in x else [])
                for x in steps]
        h = math.ceil(2 * pad + max(len(a) * head * 1.2 + (12 + len(b) * px * 1.25 if b else 0) for a, b in laid))
        self._held(sid, "flow needs", h, hmax, "shorten its steps, cut the text above it, or split the slide")
        out = []
        for i, (label, body) in enumerate(laid):
            x = i * (bw + gap)
            fill, ink = (self.accent, self.paper) if i == hot else (self._tint(ground), self.ink)
            out.append("<g>" + self._rect(x, 0, bw, h, fill, 16) + self._block(x + pad, pad, label, head, ink, 800, 1.2)
                       + self._block(x + pad, pad + len(label) * head * 1.2 + 12, body, px, ink) + "</g>")
            if i:
                out.append(self._arrow(x - gap + 14, x - 14, h // 2))
        return "".join(out), h

    def draw_screen(self, sid, v, w, hmax, ground):
        """(svg, height) of a terminal's window: a title over 1 to 12 lines, typed or recorded, in a monospace face, a
        command (`$ …`) bold. A line is never wrapped or cut, since what the program printed is the point; it stands on a
        box of its own, a blank one on an empty box. Its spaces are no-break ones: SVG runs plain ones together, and a
        transcript's columns are its spaces."""
        C, pad = self.cfg.layout["commodore"], 36
        px, card, ink = C["label_px"], C["screen"] or self.ink, C["screen_ink"] or self.paper
        try:
            lines = screen_lines(self.doc, v)
        except ValueError as e:
            sys.exit(f"{sid}: {e}")
        room, bar, step, left = w - 2 * pad, px * 2, round(px * 1.4), pad + 112
        weight = {ln: 700 if ln.startswith("$ ") else 400 for ln in lines}
        need, long = max((screen_width(ln, px, weight[ln]), ln) for ln in lines)
        if need > room:
            sys.exit(f"{sid}: its screen's line “{long[:40]}” needs {need:.0f}px, and has {room}px, about "
                     f"{int(room / px / 0.62)} characters: show other lines, or cut the text a line prints"
                     + ', or give the card the whole width, "wide": true' * (w == C["side_w"]))
        odd = _hidden(_label(v["title"]))
        if odd:
            sys.exit(f"{sid}: its screen's title holds a control or hidden character (U+{ord(odd):04X}): type it without")
        title = self._lines(sid, _label(v["title"]), w - left - pad, px, 700, 1, "screen's title")
        h = bar + 40 + step * len(lines)
        self._held(sid, "screen needs", h, hmax, "fewer lines, cut the text above it, or split the slide")
        out = [self._rect(0, 0, w, h, card, 16)]
        out += [f'<circle cx="{pad + 10 + 34 * i}" cy="{px}" r="10" fill="{self.quiet}"></circle>' for i in range(3)]
        out.append(self._rect(left, 0, w - left - pad, bar, card) + self._block(left, px * 0.375, title, px, ink, 700))
        for i, ln in enumerate(lines):
            top = bar + 20 + step * i
            out.append(self._rect(pad, top, room, step, card))
            if ln.strip():
                out.append(self._t(pad, top + step / 2 + px * 0.35, ln.replace(" ", NBSP), px, ink,
                                   weight[ln], family=MONO))
        return (f'<g>{"".join(out)}</g><line x1="0" y1="{bar}" x2="{w}" y2="{bar}" stroke="{self.quiet}" stroke-width="2">'
                "</line>"), h

    def drawing(self, sid, v, width, hmax, ground):
        """A drawn visual as inline SVG at its own height, hmax at most; with no room given, its empty box."""
        if not hmax:
            return f'<svg width="{width}" height="0"></svg>'
        inner, h = getattr(self, f"draw_{v['kind']}")(sid, v, width, hmax, ground)
        name = "A bar comparison" if v["kind"] == "bars" and not v.get("sort", True) else DRAWN_KINDS[v["kind"]]
        return (f'<svg width="{width}" height="{h}" viewBox="0 0 {width} {h}"><title>{name}</title>'
                f"{inner}</svg>")

    def figure(self, sid, v, width, hmax):
        """An author's figure as inline SVG, as large as the room takes at its own shape; with no room given, its empty box."""
        if not hmax:
            return f'<svg width="{width}" height="0"></svg>'
        try:
            return figure_svg(self.doc, v, sid, self.cfg, width, hmax)
        except ValueError as e:
            sys.exit(f"{sid}: {e}")

    def _column(self, parts, gap, width=None):
        w = f";width:{width}px" if width else ""
        return f'<div style="display:flex;flex-direction:column;gap:{gap}px{w}">\n' + "\n".join(parts) + "\n</div>"

    def _sent_title(self, s, index, width):
        C = self.cfg.layout["commodore"]
        return (f'<h2 style="font-size:{C["head_px"] if index else C["cover_head_px"]}px;line-height:1.05;'
                f'letter-spacing:{C["head_letter_spacing_px"]}px;font-weight:800;width:{width}px">{s["headline"]}</h2>')

    def _sent_section(self, s, index, count, body):
        bg = self.paper if index % 2 else self.raised
        centred = s.get("centred", index in (0, count - 1))
        centre = "justify-content:center;" if centred else ""
        return (
            f'<section id="{s["id"]}" data-transition="{self.transition}" style="background:{bg};color:{self.ink};'
            f'font-family:{self.font};padding:{self.cfg.margin}px;display:flex;flex-direction:column;'
            f'{centre}gap:{self.cfg.layout["commodore"]["head_gap_px"]}px">\n'
            f"{body}\n"
            f'<aside>{s.get("note", "")}</aside>\n'
            "</section>\n"
        )

    def commodore_html(self, s, index, count):
        """A sent slide: the admiral's layout at the commodore's sizes, then its detail and its links."""
        if s.get("key") or s.get("visual"):
            return self.rich_html(s, index, count)
        C = self.cfg.layout["commodore"]
        statements, graphic = s["statements"], s.get("graphic")
        if index == 0:
            rows = [self.statement(t, C["cover_statement_px"], cover=True) for t in statements]
        else:
            px = C["statement_px"]
            if graphic and len(graphic["values"]) != len(statements):
                sys.exit(f"{s['id']}: {len(graphic['values'])} graphic rows for {len(statements)} statements")
            rows = [self.evidence_row(t, px, graphic, i) if graphic else self.bullet_row(t, px)
                    for i, t in enumerate(statements)]
        rows += [self.detail(t, C["detail_px"]) for t in s.get("detail", [])]
        rows += [self.link(link, C["link_px"]) for link in s.get("links", [])]
        return self._sent_section(s, index, count, self._sent_title(s, index, self.head_w) + "\n"
                                  + self._column(rows, C["row_gap_px"]))

    def rich_html(self, s, index, count):
        """A sent slide with a key or a visual: the title, then the callout and the text, and an image, a figure, a screen or bars beside
        them, or full width under them where the fence says `wide` or no text stands beside it; any other drawing always is. A
        cover sets its title in the text's column, and takes an image, a figure or a flow beside it. The visual has the height the estimate
        leaves it: an image fills it, a figure keeps its shape inside it, a drawn one keeps its own and is refused past it, so no slide overflows quietly."""
        C, v, cover = self.cfg.layout["commodore"], s.get("visual"), index == 0
        full, ground = self.cfg.canvas_w - 2 * self.cfg.margin, self.paper if index % 2 else self.raised
        if cover and v and v["kind"] not in COVER_KINDS:
            sys.exit(f"{s['id']}: a cover takes an image, a figure or a flow as its visual, and no {v['kind']}: move it to a slide of its own")
        texts = s.get("key") or s["statements"] or s.get("detail") or s.get("links")
        side = bool(v) and (cover or (v["kind"] in SIDE_KINDS and bool(texts) and not v.get("wide")))
        col = full - C["visual_gap_px"] - C["side_w"] if side else self.text_w
        px = C["cover_statement_px"] if cover else C["visual_statement_px"] if v else C["statement_px"]
        rows = [self.callout(s["key"], col, ground)] if s.get("key") else []
        rows += [self.statement(t, px, cover=True, width=col) if cover else self.bullet_row(t, px, col - 68)
                 for t in s["statements"]]
        rows += [self.detail(t, C["detail_px"], col) for t in s.get("detail", [])]
        rows += [self.link(link, C["link_px"], col) for link in s.get("links", [])]
        title = self._sent_title(s, index, col if side and cover else self.head_w)
        text = [self._column(rows, C["row_gap_px"])] if rows else []
        if not v:
            return self._sent_section(s, index, count, "\n".join([title, *text]))
        width = C["side_w"] if side else full
        caption = [self.detail(v["caption"], C["detail_px"], width)] if v.get("caption") else []

        def art(height):
            drawn = self.image(v, width, height) if v["kind"] == "image" else self.figure(s["id"], v, width, height) \
                if v["kind"] == "figure" else self.drawing(s["id"], v, width, height, ground)
            return self._column([drawn, *caption], 16, width) if caption else drawn

        def body(height):
            if not side:
                return f"{title}\n" + self._column([*rows, art(height)], C["row_gap_px"])
            left = self._column([title, *text], C["head_gap_px"]) if cover else text[0]
            row = (f'<div style="display:flex;flex-direction:row;gap:{C["visual_gap_px"]}px;'
                   f'align-items:{"center" if cover else "start"}">\n{left}\n{art(height)}\n</div>')
            return row if cover else f"{title}\n{row}"
        # what stands above and below the visual in its own column, laid out with no visual at all
        around = body(0) if not side else art(0) if cover else f"{title}\n{art(0)}"
        taken = fit(Slide(self._sent_section(s, index, count, around), f"{s['id']}.html"), self.cfg)[1]
        room = self.cfg.canvas_h - 2 * self.cfg.margin - taken
        if C["visual_h"] < MIN_VISUAL_H:
            sys.exit(f"{s['id']}: layout.commodore.visual_h is {C['visual_h']}px, under the {MIN_VISUAL_H}px a visual needs: "
                     "raise it")
        if room < MIN_VISUAL_H:
            sys.exit(f"{s['id']}: the slide leaves {max(room, 0):.0f}px for its {v['kind']}, under the {MIN_VISUAL_H}px it "
                     "needs: cut the text, or split the slide")
        return self._sent_section(s, index, count, body(int(min(room, C["visual_h"]))))

    def slide_html(self, s, index, count):
        sid, headline, statements, note = s["id"], s["headline"], s["statements"], s.get("note", "")
        graphic = s.get("graphic")
        cover = index == 0
        bg = self.paper if index % 2 else self.raised
        if cover:
            head_px = self.cover_head_px
            body = "\n".join(self.statement(t, self.cover_stmt_px, cover=True) for t in statements)
        else:
            head_px = self.head_px
            # One statement gets the room of three: the scale is the point of the format.
            px = self.stmt_px if len(statements) > 1 else self.lone_stmt_px
            if graphic and len(graphic["values"]) != len(statements):
                sys.exit(f"{sid}: {len(graphic['values'])} graphic rows for {len(statements)} statements")
            rows = [self.evidence_row(t, px, graphic, i) if graphic else self.bullet_row(t, px)
                    for i, t in enumerate(statements)]
            body = (f'<div style="display:flex;flex-direction:column;gap:{self.row_gap}px">\n'
                    + "\n".join(rows) + "\n</div>")
        centred = s.get("centred", index in (0, count - 1))
        centre = "justify-content:center;" if centred else ""
        return (
            f'<section id="{sid}" data-transition="{self.transition}" style="background:{bg};color:{self.ink};'
            f'font-family:{self.font};padding:{self.cfg.margin}px;display:flex;flex-direction:column;'
            f'{centre}gap:{self.head_gap}px">\n'
            f'<h2 style="font-size:{head_px}px;line-height:1.05;letter-spacing:{self.head_ls}px;font-weight:800;'
            f'width:{self.head_w}px">{headline}</h2>\n'
            f"{body}\n"
            f"<aside>{note}</aside>\n"
            "</section>\n"
        )


def build_all(deck_dir, cfg):
    """Every slide of an admiral or a commodore deck, built and checked in memory. Nothing reaches
    disk until all of them pass.

    An earlier version checked inside the write loop, so a refusal mid-deck left the earlier
    slides rewritten and the later ones stale: a deck half one version and half another, with every check green on
    the mixture.
    """
    kind = deck_kind(deck_dir, cfg) or "admiral"
    doc = deck_dir.parent / (stem_of(deck_dir, cfg) + ".md")
    unproved = evidence_problems(doc, cfg)
    if unproved:
        sys.exit("refused, nothing written:\n  " + "\n  ".join(f"commodore.evidence · {sid} · {m}" for sid, m in unproved))
    source, slides = deck_source(deck_dir, cfg)
    cfg = cfg.view(kind)
    if not slides:
        sys.exit(f"{source}: every slide says \"admiral\": false, so the admiral deck has none")
    if len(slides) > cfg.max_slides:
        sys.exit(f"{len(slides)} slides, the limit is {cfg.max_slides}")
    look, stem = Look(cfg, doc), stem_of(deck_dir, cfg)
    write = look.commodore_html if kind == "commodore" else look.slide_html
    built, refused, ids = [], [], {s["id"]: s["id"] for s in slides}      # one published page holds every id
    for i, s in enumerate(slides):
        try:
            html = write(s, i, len(slides))
            slide = Slide(html, f"{s['id']}.html")
            refused += [msg for _, msg in problems(slide, f"{stem}/{s['id']}", cfg)]
            # a line of text that closes its own paragraph could place a drawing no shape rule of the fence has read
            art = [n.tag for n in slide.nodes if n.tag in ("img", "svg")]
            if cfg.links and len(art) != bool(s.get("visual")):
                refused.append(f"{s['id']}.html: draws {art} from its text; an image or a drawing is the slide's `visual`")
            for own in (n.attrs["id"] for n in slide.nodes if "id" in n.attrs):
                if ids.setdefault(own, s["id"]) != s["id"]:
                    refused.append(f"{s['id']}.html: the id {own} in its figure is slide {ids[own]}'s too: rename one of the two slides")
            _, column, room, _ = fit(slide, cfg)
            html.encode("utf-8")
        except UnicodeEncodeError:
            sys.exit(f"{s['id']}: holds half of a character's escape (a lone \\ud83d, say), which no file can keep: write "
                     "the character itself")
        built.append((s["id"], html, f"{s['id']} ({len(slide.words)} words, column {column:.0f} of {room:.0f}px)"))
    if refused:
        sys.exit("refused, nothing written:\n  " + "\n  ".join(refused))
    slide_dir = deck_dir / "project" / "slides"
    stale = {p.stem for p in slide_dir.glob("*.html")} - {b[0] for b in built}
    if stale:
        sys.exit(f"slides on disk that {source} no longer defines: {sorted(stale)} — delete them")
    return built


# ================================================================================================
# The calibrator
# ================================================================================================
#
# Holds the fit estimate's arithmetic to a real browser. Not part of the check: it needs Chrome and
# the network (the face comes from Google Fonts), and the check must run anywhere, offline. No suite
# calls Chrome either: tests/pitch_cases.py swaps `chrome` for a canned measurement, in-process.
#
# `pitch calibrate glyphs` measures every character in GLYPH_CHARS at each weight the config's face
# lists, with canvas measureText at 1000 px, and writes the table to the config's `face.glyphs` file.
# Run it when a deck's face or weights change; until then the estimate uses `face.fallback_em`,
# which over-wraps.
#
# `pitch calibrate render` lays out every admiral and commodore slide under the root in headless Chrome, with the
# Slides runtime's resets (no margins, border-box, the aside hidden, a 1920 x 1080 section), and
# compares each text block's line count and the column's height with the estimate. It exits 1 on any
# line-count difference. `--shots` also writes one PNG per slide.
#
# A plain browser stands in for the Slides runtime here, which lays out with real CSS flex and the
# browser's own text engine (its `styles.md`, "Rendering semantics"); the published deck is the
# final word. CHROME names the browser binary when it is not at the macOS default.

CHROME_DEFAULT = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
GLYPH_CHARS = (" !\"#$%&'()*+,-./0123456789:;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\]^_`abcdefghijklmnopqrstuvwxyz{|}~"
               "—–’‘“”…×→≥≤·•€£")


def reset(cfg):
    return (f"*{{margin:0;padding:0;box-sizing:border-box}}body{{width:{cfg.canvas_w}px}}"
            f"section{{width:{cfg.canvas_w}px;height:{cfg.canvas_h}px;overflow:hidden;position:relative}}"
            "aside{display:none}")


def chrome(page_html, cfg, budget_ms=15000, shot=None):
    """The page's `<pre id="out">` as JSON after headless Chrome ran its script, or None for a shot.
    CHROME is read per call, so a caller (or a test) can point it elsewhere."""
    import html as html_mod
    import os
    import tempfile
    binary = os.environ.get("CHROME", CHROME_DEFAULT)
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / "page.html"
        page.write_text(page_html, encoding="utf-8")
        args = [binary, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--use-mock-keychain",
                f"--virtual-time-budget={budget_ms}", f"--window-size={cfg.canvas_w},{cfg.canvas_h}"]
        args += [f"--screenshot={shot}"] if shot else ["--dump-dom"]
        # Headless Chrome occasionally hangs on exit; a hung run is retried once, never in a loop.
        for attempt in (1, 2):
            try:
                out = subprocess.run(args + [page.as_uri()], capture_output=True, text=True, timeout=90)
                break
            except FileNotFoundError:
                sys.exit(f"no Chrome at {binary}: set CHROME to the browser binary")
            except subprocess.TimeoutExpired:
                if attempt == 2:
                    sys.exit(f"Chrome hung twice on {'a screenshot' if shot else 'a measurement'}")
        if shot:
            return None
        m = re.search(r'<pre id="out">(.*?)</pre>', out.stdout, re.S)
        if not m:
            sys.exit("Chrome returned no measurement; is it installed and online?\n" + out.stderr[-800:])
        body = html_mod.unescape(m.group(1))
        if not body.startswith("{"):
            sys.exit("measurement failed: " + body[:400])
        return json.loads(body)


def glyph_table(cfg, got):
    """The table `face.glyphs` holds, from one measurement: {"loaded": [bool…], "widths": {weight: […]}}."""
    weights = sorted(cfg.face_weights)
    if not all(got["loaded"]):
        sys.exit(f"{cfg.face_family} did not load at every weight: {dict(zip(weights, got['loaded']))}")
    return {"family": cfg.face_family, "measured_with": "canvas measureText at 1000 px, headless Chrome",
            "chars": GLYPH_CHARS, "widths": {str(w): got["widths"][str(w)] for w in weights}}


def measure_glyphs(cfg):
    if not (cfg.face_family and cfg.face_href and cfg.raw["face"]["glyphs"]):
        sys.exit("the config needs face.family, face.href and face.glyphs (the file to write)")
    if cfg.glyphs_from:
        # Writing it would re-measure the parent's table for this face, and stop the parent's check.
        sys.exit(f"face.glyphs is inherited from {cfg.glyphs_from}; name this config's own table")
    fam, weights = cfg.face_family, sorted(cfg.face_weights)
    js = f"""
const chars = {json.dumps(GLYPH_CHARS, ensure_ascii=False)}, weights = {json.dumps(weights)}, fam = {json.dumps(fam)};
(async () => {{
  await Promise.all(weights.map(w => document.fonts.load(`${{w}} 100px "${{fam}}"`)));
  const cv = document.createElement('canvas').getContext('2d'), out = {{loaded: [], widths: {{}}}};
  for (const w of weights) {{
    out.loaded.push(document.fonts.check(`${{w}} 100px "${{fam}}"`));
    cv.font = `${{w}} 1000px "${{fam}}"`;
    out.widths[w] = [...chars].map(c => Math.round(cv.measureText(c).width));
  }}
  document.getElementById('out').textContent = JSON.stringify(out);
}})();"""
    page = (f'<!doctype html><meta charset="utf-8"><link rel="stylesheet" href="{cfg.face_href}">'
            f'<pre id="out">pending</pre><script>{js}</script>')
    table = glyph_table(cfg, chrome(page, cfg))
    target = cfg.base_dir / cfg.raw["face"]["glyphs"]
    new = json.dumps(table, ensure_ascii=False, indent=1)
    old = target.read_text(encoding="utf-8") if target.exists() else ""
    target.write_text(new + "\n", encoding="utf-8")
    print("glyph table unchanged" if old.strip() == new.strip() else f"wrote {target}")


MEASURE_JS = """
(async () => {
  await document.fonts.ready;
  for (const w of WEIGHTS) await document.fonts.load(`${w} 100px "FAMILY"`);
  const out = {slides: {}};
  for (const sec of document.querySelectorAll('section')) {
    const top0 = sec.getBoundingClientRect().top;
    const blocks = [...sec.querySelectorAll('h1,h2,h3,p,li')].filter(e => !e.closest('aside')).map(e => {
      const r = e.getBoundingClientRect(), cs = getComputedStyle(e);
      const range = document.createRange(); range.selectNodeContents(e);
      const tops = new Set([...range.getClientRects()].map(q => Math.round(q.top)));
      return {tag: e.tagName.toLowerCase(), text: e.textContent.trim(), height: r.height,
              lines: tops.size, font: cs.fontFamily, size: parseFloat(cs.fontSize)};
    });
    const flow = [...sec.children].filter(e => e.tagName !== 'ASIDE' && getComputedStyle(e).position !== 'absolute');
    const first = flow[0].getBoundingClientRect(), last = flow[flow.length - 1].getBoundingClientRect();
    out.slides[sec.id] = {blocks, column: last.bottom - first.top, top: first.top - top0};
  }
  document.getElementById('out').textContent = JSON.stringify(out);
})();"""


def calibrate_render(root, cfg, shots=None):
    """Every admiral and commodore slide under root, the estimate against Chrome: 0 when every line
    count agrees."""
    worst, status = 0, 0
    face = f'<link rel="stylesheet" href="{cfg.face_href}">' if cfg.face_href else ""
    js = MEASURE_JS.replace("WEIGHTS", json.dumps(cfg.face_weights)).replace("FAMILY", cfg.face_family or "sans-serif")
    decks = [(md, p, cfg) for md, p in admiral_decks(root, cfg)]
    decks += [(md, p, cfg.commodore_view()) for md, p in admiral_decks(root, cfg, kind="commodore")]
    if not decks:
        sys.exit(f"no admiral deck under {root}: nothing to lay out")
    for md, project, view in decks:
        order = json.loads((project / "deck.json").read_text(encoding="utf-8"))["order"]
        sections = {sid: (project / "slides" / f"{sid}.html").read_text(encoding="utf-8") for sid in order}
        page = (f'<!doctype html><meta charset="utf-8">{face}<style>{reset(cfg)}</style>'
                + "".join(sections.values()) + f'<pre id="out">pending</pre><script>{js}</script>')
        got = chrome(page, cfg)["slides"]
        print(f"{project.parent.name}: estimate against Chrome")
        print(f"  {'slide':10} {'column est':>10} {'chrome':>8} {'diff':>6}   {'top est':>7} {'chrome':>7}   lines (est/chrome)")
        for sid in order:
            slide = Slide(sections[sid], f"{sid}.html")
            if markup_problems(slide, view):
                sys.exit(f"{md.stem}: {sid}.html is outside the markup grammar; `pitch check` names what")
            if sid not in got:
                sys.exit(f"{md.stem}: {sid}.html has no <section id=\"{sid}\">, so Chrome's measure cannot be matched")
            f, column, room, top = fit(slide, view)
            m = got[sid]
            est_lines = [b[2] for b in f.blocks]
            real_lines = [b["lines"] for b in m["blocks"]]
            fonts = {b["font"].split(",")[0].strip("'\" ") for b in m["blocks"]}
            mismatch = est_lines != real_lines
            worst = max(worst, abs(column - m["column"]))
            print(f"  {sid:10} {column:10.1f} {m['column']:8.1f} {column - m['column']:6.1f}   {top:7.1f} {m['top']:7.1f}"
                  f"   {est_lines}/{real_lines}{'  <-- differs' if mismatch else ''}  [{', '.join(sorted(fonts))}]")
            if mismatch:
                print("    blocks:", [(b["text"][:30], b["lines"]) for b in m["blocks"]])
                status = 1
            if shots:
                Path(shots).mkdir(parents=True, exist_ok=True)
                one = f'<!doctype html><meta charset="utf-8">{face}<style>{reset(cfg)}</style>{sections[sid]}'
                deck = "" if view.rid == "admiral" else f"-{view.rid}"     # the admiral's names as before
                chrome(one, cfg, shot=str(Path(shots) / f"{md.stem}{deck}-{sid}.png"))
    print(f"largest column difference: {worst:.1f}px")
    return status


# ================================================================================================
# The document: its deck fence, its page, its captain review (renders S3)
# ================================================================================================
#
# D2-A put every render's words in the document. The admiral deck's slides sit in one fence at the
# document's end (```deck, holding the content file's JSON list); `pitch build` reads it, and every
# check that compares a render with its document reads the document with that fence cut out, or the
# fence would vouch for the very slides it holds. The captain page is generated whole from the
# document by `pitch memo`, a small converter that refuses a block it cannot place rather than drop
# it. A captain review (the document for the person who decides, /captain's template) is a document
# whose title says so; its shape is held by the `review.*` rules wherever `pitch check` reads it.

FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})\s*([^\s`]*)")


def _closes(line, mark):
    return re.fullmatch(r" {0,3}" + re.escape(mark[0]) + "{%d,}\\s*" % len(mark), line) is not None


def fences(lines):
    """(first index, last index, info word) of every fenced block in a list of lines; an unclosed
    fence runs to the end, as Markdown reads it."""
    out, i = [], 0
    while i < len(lines):
        m = FENCE.match(lines[i])
        if not m:
            i += 1
            continue
        j = i + 1
        while j < len(lines) and not _closes(lines[j], m.group(1)):
            j += 1
        out.append((i, min(j, len(lines) - 1), m.group(2).lower()))
        i = j + 1
    return out


def admiral_wanted(slides):
    """A fence builds the admiral unless every slide is the commodore's alone (`"admiral": false`)."""
    return not slides or any(not (isinstance(x, dict) and x.get("admiral") is False) for x in slides)


def deck_fences(text, cfg):
    """(first line number, JSON text) of each deck fence in a document."""
    lines = text.split("\n")
    return [(a + 1, "\n".join(lines[a + 1:b])) for a, b, info in fences(lines) if info == cfg.naming["deck_fence"]]


def document_body(md, cfg):
    """The document as the number and pin checks read it: the deck fence blanked, line count kept."""
    lines = Path(md).read_text(encoding="utf-8").split("\n")
    for a, b, info in fences(lines):
        if info == cfg.naming["deck_fence"]:
            lines[a:b + 1] = [""] * (b + 1 - a)
    return "\n".join(lines)


COMMODORE_KEYS = ("detail", "links", "admiral", "key", "visual")
KEY_WORDS = 14          # a key point is read at a glance: about three seconds of silent reading (method.md, section 2)
MIN_VISUAL_H = 120      # a visual shorter than this shows nothing
NO_CHARTS = "Bars need a document's deck fence and its body table; move the slides.json chart into that fence and rebuild."
# The visuals a commodore slide may carry, and the keys each takes beside `kind` and `caption`.
VISUAL_KINDS = {"image": ("url", "alt", "wide"), "figure": ("src", "alt", "wide"), "stats": ("tiles", "arrow"), "table": ("columns", "rows", "highlight"),
                "timeline": ("steps", "now"), "options": ("options",), "flow": ("steps", "highlight"),
                "screen": ("title", "lines", "from", "range", "wide"), "bars": ("table", "metric", "rows", "highlight", "sort", "wide")}
# The ones the builder draws, and the name each drawing is read out by.
DRAWN_KINDS = {"stats": "Key figures", "table": "A table", "timeline": "A timeline", "options": "The options",
               "flow": "A flow", "screen": "A screen", "bars": "A ranked comparison"}
COVER_KINDS = ("image", "figure", "flow")       # what may stand beside a cover's title
SIDE_KINDS = ("image", "figure", "screen", "bars")      # what stands beside a slide's text, unless `wide`; the rest run full width


def _is_chart(v):
    return isinstance(v, dict) and v.get("kind") == "bars"


def evidence_problems(md, cfg):
    """[(slide id, repair)] for every invalid chart, including sent-only slides and absent or stale renders.
    Both build_all and check_documents ask before choosing a deck; prose never supplies chart evidence."""
    text = Path(md).read_text(encoding="utf-8") if Path(md).exists() else ""
    slides, _ = fence_slides(text, cfg)
    charts = [(s.get("id") or f"slide {i}", s["visual"]) for i, s in enumerate(slides or [], 1)
              if isinstance(s, dict) and _is_chart(s.get("visual"))]
    if not charts:
        return []
    tables = []
    try:
        _blocks(list(enumerate(text.split("\n"), 1)), cfg, [], tables=tables)
    except RecursionError:              # nested past reading: it vouches for nothing
        return [(sid, "the document's quotes or lists are nested too deep to read: flatten them and rebuild") for sid, _ in charts]
    return [(sid, why) for sid, v in charts if (why := _visual_shape(v) or _bar_evidence(v, tables))]


BAR_VALUE = re.compile(r"(?:0|[1-9][0-9]{0,8})(?:[.][0-9]{1,3})?")


def _bar_plain(text):
    """Exact plain cells only: no alternate inline reading, changed entity, control, format, unseen sign or hidden spacing."""
    return (isinstance(text, str) and text == text.strip() and "  " not in text
            and not _blank(text) and not _hidden(text) and "\u2800" not in text
            and not any(unicodedata.category(c) in ("Cc", "Cf") or c.isspace() and c != " " for c in text)
            and not re.search(r"[\\|]|<!--|</?[A-Za-z][^>]*>", text) and html.unescape(text) == text
            and _inline(text) == _esc(text))


def _bar_repair(text):
    """`; write plain '…'` for diagnostics only, never to compare evidence; empty where TEXT is plain or shows nothing."""
    if not isinstance(text, str) or _bar_plain(text):
        return ""
    tree = _Tree()
    tree.feed(_inline(text))
    tree.close()
    plain = re.sub(r"<[^<>]*>|[\\|]", "", html.unescape(tree.root.text(inline=CLAIM_INLINE)))
    plain = _bar_seen(plain)
    return f"; write plain {plain!r}" if plain else ""


def _bar_seen(text):
    """TEXT as a reader sees it, spaces of any kind as one and what shows nothing dropped: two headers alike here are one."""
    text = UNSEEN.sub("", SIGNS.sub("", " ".join(text.replace("\u2800", " ").split())))
    return " ".join("".join(c for c in text if unicodedata.category(c) not in ("Cc", "Cf")).split())


def _bar_value_problem(value):
    if isinstance(value, str) and BAR_VALUE.fullmatch(value):
        return None
    suffix = re.fullmatch(r"((?:0|[1-9][0-9]*)(?:[.][0-9]+)?)\s*([^\d.\s]+)", value) if isinstance(value, str) else None
    fix = f"write {suffix[1]} and put {suffix[2]} in the header" if suffix and BAR_VALUE.fullmatch(suffix[1]) else (
        "write a string of 0 to 999999999, optionally a dot and 1 to 3 decimals, with no sign, grouping, suffix or exponent")
    return f"value {value!r}: {fix}{_bar_repair(value)}; use the same spelling in the cell and the fence"


def _bars_shape(v):
    if not all(_bar_plain(v.get(k)) for k in ("table", "metric")):
        bad = next((v.get(k) for k in ("table", "metric") if not _bar_plain(v.get(k))), None)
        return ("visual 'bars': table and metric name plain, nonempty headers exactly; remove markup, entities and unusual spaces"
                + _bar_repair(bad))
    rows = v.get("rows")
    if not (isinstance(rows, list) and 2 <= len(rows) <= 8):
        return "visual 'bars': rows is a list of 2 to 8 {label, value} objects"
    for r in rows:
        if not (isinstance(r, dict) and set(r) == {"label", "value"} and _bar_plain(r["label"])):
            return ("visual 'bars': each row has only label (plain nonempty text) and value (a numeric string); remove text or extra fields"
                    + (_bar_repair(r.get("label")) if isinstance(r, dict) else ""))
        wrong = _bar_value_problem(r["value"])
        if wrong:
            return f"{v['table']} / {v['metric']} · {r['label']} · {wrong}"
    labels = [r["label"] for r in rows]
    if len(set(labels)) != len(labels):
        return "visual 'bars': each selected label occurs once; remove the duplicate row"
    if not any(Decimal(r["value"]) > 0 for r in rows):
        return "visual 'bars': at least one value must be above zero; keep an all-zero series as a table"
    if "highlight" in v and v["highlight"] not in labels:
        return "visual 'bars': highlight is the exact label of one selected row"
    return None if isinstance(v.get("sort", True), bool) else "visual 'bars': sort is true or false"


def _bar_evidence(v, tables):
    """Resolve one outer table before inspecting shape, then one whole source row per selected label."""
    key, metric = v["table"], v["metric"]
    matches = []
    for table in tables:
        tree = _Tree()
        tree.feed(_inline(table[0][2][0]))
        tree.close()
        if _bar_seen(tree.root.text(inline=CLAIM_INLINE)) == _bar_seen(key):      # a look-alike is a second table to a reader
            matches.append(table)
    where = f"{key} / {metric}"
    if len(matches) != 1:
        lines = ", ".join(str(t[0][0]) for t in matches or tables) or "none"
        return f"{where} · found {len(matches)} matching body tables (table lines: {lines}). Give one top-level pipe table a unique first header"
    table = matches[0]
    head = table[0][2]
    at = f"{where} · line {table[0][0]}"
    open_edge = next((n for n, raw, _ in table if not raw.startswith("|") or not raw.rstrip().endswith("|")), None)
    if open_edge:
        return f"{where} · line {open_edge}: start every header, separator and data line with a pipe at column one and end it with one"
    if len(table) < 3:
        return f"{at}: the table has no data rows; add them"
    if not all(map(_bar_plain, head)) or len(head) != len(set(head)):
        bad = next((c for c in head if not _bar_plain(c)), None)
        return (f"{at}: write distinct nonempty plain headers; remove markup, escapes, entities and unusual spaces"
                + _bar_repair(bad))
    if head[0] != key:
        return f"{at}: the first header is {head[0]!r}, and the fence says {key!r}. Use one spelling and rebuild"
    ragged = next((n for n, _, cells in table[1:] if len(cells) != len(head)), None)
    if ragged:
        return f"{where} · line {ragged}: every row, including the separator, must have {len(head)} cells; repair the ragged table"
    if head[1:].count(metric) != 1:
        return f"{at}: name exactly one metric header after the first; available: {', '.join(head[1:])}"
    col, source, drawn = head.index(metric), {}, {r["label"] for r in v["rows"]}
    for n, _, cells in table[2:]:
        label, value = cells[0], cells[col]
        if not _bar_plain(label) or label in source:
            return (f"{where} · {label!r} · line {n}: write each nonempty plain row label once; remove markup, escapes, entities and unusual spaces"
                    + _bar_repair(label))
        source[label] = (n, value)
        if label not in drawn:          # a row no bar shows may hold `n/a` or nothing, in plain text all the same
            if value and not _bar_plain(value):
                return (f"{where} · {label} · line {n}: write the metric cell as plain text; remove markup, escapes, entities and unusual spaces"
                        + _bar_repair(value))
            continue
        wrong = _bar_value_problem(value)
        if wrong:
            return f"{where} · {label} · line {n}: {wrong}"
    for r in v["rows"]:
        label = r["label"]
        if label not in source:
            return f"{where} · {label} · table line {table[0][0]} has no exact row. Correct the label or add its row and rebuild"
        n, value = source[label]
        if value != r["value"] or Decimal(value) != Decimal(r["value"]):
            return f"{where} · {label} · line {n} shows {value}, fence says {r['value']}. Correct the row or the bar and rebuild"
    return None


def _shown_text(x):
    """Whether a fence value is text with something in it to read, its entities as characters."""
    return isinstance(x, str) and not _blank(html.unescape(x))


def _shown_value(x):
    """The same of a value a drawing shows, which may be a number too."""
    return _shown_text(x) or isinstance(x, int) and not isinstance(x, bool) or isinstance(x, float) and math.isfinite(x)


def _index_in(v, key, items):
    """Whether v[key], where given, counts one of items, from 0."""
    return key not in v or isinstance(v[key], int) and not isinstance(v[key], bool) and 0 <= v[key] < len(items)


def _visual_shape(v):
    """What is wrong with one slide's `visual`, or None. A bar's source is checked separately before drawing."""
    if not isinstance(v, dict) or not isinstance(v.get("kind"), str):
        return f"visual is an object whose kind is text, one of: {', '.join(VISUAL_KINDS)}"
    kind = v["kind"]
    if kind not in VISUAL_KINDS:
        return f"visual kind {kind!r} is not supported; it is one of: {', '.join(VISUAL_KINDS)}"
    extra = sorted(set(v) - {"kind", "caption", *VISUAL_KINDS[kind]})
    if extra:
        return f"visual {kind!r} takes no {', '.join(extra)} (it takes {', '.join(VISUAL_KINDS[kind])} and caption)"
    if not isinstance(v.get("wide", False), bool):
        return f"visual {kind!r}: wide is true or false"
    if "caption" in v and not _shown_text(v["caption"]):
        return f"visual {kind!r}: caption is a line of text, its scope or its source"
    if kind == "image" and not (_shown_text(v.get("url")) and _shown_text(v.get("alt"))):
        return f"visual {kind!r} has a url (https, on publish.asset_host) and an alt saying what it shows"
    if kind == "figure" and not (_shown_text(v.get("src")) and _shown_text(v.get("alt"))):
        return f"visual {kind!r} has a src, the path of an SVG file, <the document's name>/<file>.svg, and an alt saying what it shows"
    return DRAWN_SHAPES[kind](v) if kind in DRAWN_SHAPES else None


def _stats_shape(v):
    tiles = v.get("tiles")
    if not (isinstance(tiles, list) and 2 <= len(tiles) <= 4):
        return "visual 'stats': tiles is a list of 2 to 4"
    if not all(isinstance(t, dict) and set(t) <= {"value", "label", "key"} and _shown_value(t.get("value"))
               and _shown_text(t.get("label")) and isinstance(t.get("key", False), bool) for t in tiles):
        return ("visual 'stats': each tile is {\"value\": text or a number, \"label\": text}, and \"key\": true on the "
                "one to stress")
    if sum(t.get("key", False) for t in tiles) > 1:
        return "visual 'stats' stresses one tile at most: \"key\": true on one"
    if not isinstance(v.get("arrow", False), bool):
        return "visual 'stats': arrow is true or false"
    if v.get("arrow") and len(tiles) != 2:
        return "visual 'stats': an arrow points from the first of two tiles to the second, so it takes exactly two"
    return None


def _table_shape(v):
    cols, rows = v.get("columns"), v.get("rows")
    if not (isinstance(cols, list) and 2 <= len(cols) <= 5 and all(map(_shown_text, cols))):
        return "visual 'table': columns is a list of 2 to 5 headings, each a text"
    if not (isinstance(rows, list) and 1 <= len(rows) <= 6):
        return "visual 'table': rows is a list of 1 to 6"
    for i, r in enumerate(rows):
        if not (isinstance(r, list) and len(r) == len(cols) and all(isinstance(c, str) or _shown_value(c) for c in r)
                and any(map(_shown_value, r))):
            return (f"visual 'table': row {i} (from 0) is a list of {len(cols)} cells, one a column, each text or a number, "
                    "\"\" for a gap and not every one a gap")
    return None if _index_in(v, "highlight", rows) else "visual 'table': highlight is a row's number, from 0"


def _timeline_shape(v):
    steps = v.get("steps")
    if not (isinstance(steps, list) and 2 <= len(steps) <= 6):
        return "visual 'timeline': steps is a list of 2 to 6"
    if not all(isinstance(x, dict) and set(x) == {"when", "what"} and all(map(_shown_text, x.values())) for x in steps):
        return "visual 'timeline': each step is {\"when\": text, \"what\": text}"
    return None if _index_in(v, "now", steps) else "visual 'timeline': now is a step's number, from 0"


def _options_shape(v):
    opts = v.get("options")
    if not (isinstance(opts, list) and 2 <= len(opts) <= 4):
        return "visual 'options': options is a list of 2 to 4"
    if not all(isinstance(o, dict) and set(o) <= {"name", "lines", "pick"} and _shown_text(o.get("name"))
               and isinstance(o.get("lines", []), list) and len(o.get("lines", [])) <= 4
               and all(map(_shown_text, o.get("lines", []))) and isinstance(o.get("pick", False), bool) for o in opts):
        return ("visual 'options': each option is {\"name\": text, \"lines\": up to 4 texts}, and \"pick\": true on the "
                "recommended one")
    return "visual 'options' picks one option at most" if sum(o.get("pick", False) for o in opts) > 1 else None


def _flow_shape(v):
    steps = v.get("steps")
    if not (isinstance(steps, list) and 2 <= len(steps) <= 4):
        return "visual 'flow': steps is a list of 2 to 4"
    if not all(isinstance(x, dict) and {"label"} <= set(x) <= {"label", "body"} and all(map(_shown_text, x.values()))
               for x in steps):
        return "visual 'flow': each step is {\"label\": text}, and a \"body\" text under it where it needs one"
    return None if _index_in(v, "highlight", steps) else "visual 'flow': highlight is a step's number, from 0"


def _screen_shape(v):
    if not _shown_text(v.get("title")):
        return "visual 'screen' has a title: the command it ran, or the window it shows"
    if ("lines" in v) == ("from" in v):
        return ("visual 'screen' has its lines, or from: a recorded transcript, a .txt in the document's own folder; one of "
                "the two")
    if "lines" in v:
        lines = v["lines"]
        if not (isinstance(lines, list) and 1 <= len(lines) <= SCREEN_LINES and all(isinstance(x, str) for x in lines)
                and any(map(_shown_text, lines))):
            return f"visual 'screen': lines is a list of 1 to {SCREEN_LINES} texts, \"\" for a blank one"
    elif not _shown_text(v["from"]):
        return "visual 'screen': from is a transcript's path, <the document's name>/<file>.txt"
    if "range" in v:
        r = v["range"]
        if not ("from" in v and isinstance(r, list) and len(r) == 2 and all(isinstance(x, int) and not isinstance(x, bool) for x in r)
                and 1 <= r[0] <= r[1]):
            return "visual 'screen': range is the [first, last] line of its from to show, counted from 1"
    return None


DRAWN_SHAPES = {"stats": _stats_shape, "table": _table_shape, "timeline": _timeline_shape, "options": _options_shape,
                "flow": _flow_shape, "screen": _screen_shape, "bars": _bars_shape}


def visual_cards(v):
    """The texts of a drawn visual, from the fence, a list a card (a tile, a row, a step, an option, a screen's line) as Slide.cards
    reads them off the slide; none for a visual the builder does not draw or refuses. A recording's lines are the file's, not
    the fence's: they state no anchor of a plan, yet no date or sum its body lacks (plan_carried)."""
    if not isinstance(v, dict) or _visual_shape(v) is not None or v["kind"] not in DRAWN_KINDS:
        return []
    return {"stats": lambda: [[_cell(t["value"]), t["label"]] for t in v["tiles"]],
            "table": lambda: [[_cell(c) for c in r] for r in (v["columns"], *v["rows"])],
            "timeline": lambda: [[x["when"], x["what"]] for x in v["steps"]],
            "options": lambda: [[o["name"], *o.get("lines", [])] for o in v["options"]],
            "flow": lambda: [[x["label"], *([x["body"]] if "body" in x else [])] for x in v["steps"]],
            "screen": lambda: [[x] for x in (v["title"], *v.get("lines", []))],
            "bars": lambda: [[v["metric"]], *[[r["label"], r["value"]] for r in v["rows"]]]}[v["kind"]]()


def visual_text(v):
    """The text a visual shows, an entry each, for plan.carried: a value and its label, or two cells, are two, so `3` over
    `April` is no date. An image's alt is not on screen, so it states no anchor. A screen's are read as it draws them."""
    if not isinstance(v, dict) or _visual_shape(v) is not None:
        return []
    if v["kind"] == "screen":
        return [*([v["caption"]] if "caption" in v else []), html.escape(_label(v["title"]), quote=False),
                *(_drawn(None, v) if "lines" in v else [])]
    return ([v["caption"]] if "caption" in v else []) + [x for card in visual_cards(v) for x in card]


def _slide_shape(s):
    """What is wrong with one slide's commodore keys, or None."""
    if "detail" in s and not (isinstance(s["detail"], list) and all(isinstance(t, str) for t in s["detail"])):
        return f"{s['id']}: detail is a list of lines"
    if "links" in s and not (isinstance(s["links"], list) and all(
            isinstance(x, dict) and isinstance(x.get("text"), str) and x["text"].strip()
            and isinstance(x.get("url"), str) for x in s["links"])):
        return f"{s['id']}: links is a list of {{\"text\", \"url\"}}, each with its text"
    if "admiral" in s and not isinstance(s["admiral"], bool):
        return f"{s['id']}: admiral is true or false"
    if "visual" in s:
        wrong = _visual_shape(s["visual"])
        if wrong:
            return f"{s['id']}: {wrong}"
        if s.get("graphic"):
            return f"{s['id']}: a slide shows a graphic or a visual, not both"
    if "key" in s:
        if not _shown_text(s["key"]):
            return f"{s['id']}: key is the slide's key point, a line of text"
        if s.get("graphic"):
            return f"{s['id']}: a key and a graphic do not share a slide: keep one of the two"
        n = len(words(html.unescape(re.sub(r"</?[A-Za-z][^<>]*>", "", s["key"]))))
        if n > KEY_WORDS:
            return f"{s['id']}: its key runs to {n} words; a key point is at most {KEY_WORDS}"
    return None


def deck_source(deck_dir, cfg):
    """(where, slides): a deck's words, from the document's deck fence or the content file, never
    both; the admiral's without the slides marked `"admiral": false`, the commodore's all of them. The
    commodore is built from a fence only: the content file is the export's admiral deck, kept so an
    adopter migrates without a red check. A refusal is sys.exit(message): the builder's exit 1."""
    kind = deck_kind(deck_dir, cfg) or "admiral"
    md = deck_dir.parent / (stem_of(deck_dir, cfg) + ".md")
    content = (md.with_name(md.stem + cfg.naming["admiral_suffix"]) if kind == "commodore" else deck_dir) \
        / cfg.naming["content_file"]
    found = deck_fences(md.read_text(encoding="utf-8"), cfg) if md.exists() else []
    if len(found) > 1:
        sys.exit(f"{md.name} has {len(found)} deck fences (lines {', '.join(str(n) for n, _ in found)}); one holds the deck")
    if found and content.exists():
        # Two copies of the words is the root trap itself: say which to keep rather than pick one.
        sys.exit(f"two sources for {deck_dir.name}: the deck fence in {md.name} and {content.name}; "
                 f"keep the fence and delete {content.name}")
    if kind == "commodore" and not found:
        sys.exit(f"no deck fence in {md.name}: the commodore deck is built from the fence alone")
    if found:
        where, raw = f"{md.name}'s deck fence (line {found[0][0]})", found[0][1]
    elif content.exists():
        where, raw = content.name, content.read_text(encoding="utf-8")
    else:
        sys.exit(f"no deck fence in {md.name} and no {content.name} in {deck_dir}")
    try:
        slides = json.loads(raw)
    except (ValueError, RecursionError) as e:
        sys.exit(f"{where} is not JSON: {e}")
    if not (isinstance(slides, list) and slides and all(
            isinstance(s, dict) and isinstance(s.get("id"), str) and isinstance(s.get("headline"), str)
            and isinstance(s.get("statements"), list) for s in slides)):
        sys.exit(f"{where}: a list of slides, each with an id, a headline and its statements")
    ids = [s["id"] for s in slides]
    twice = sorted({i for i in ids if ids.count(i) > 1})
    if twice:                           # one slide file per id: the second would overwrite the first
        sys.exit(f"{where}: slide ids used twice: {twice}")
    if not found and any(_is_chart(s.get("visual")) for s in slides):
        sys.exit(f"{where}: {NO_CHARTS}")    # before sent-only slides are filtered, even when malformed
    wrong = [w for w in map(_slide_shape, slides) if w]
    if wrong:
        sys.exit(f"{where}: " + "; ".join(wrong))
    if kind == "admiral":
        slides = [s for s in slides if s.get("admiral") is not False]
    return where, slides


def merged_order(order, ids):
    """A deck index's order after the fence changed its slides: the slides still there in the person's order, each
    new one placed after the slide the fence puts before it (or first), each dropped one gone."""
    keep = []
    for i in order:
        if i in ids and i not in keep:
            keep.append(i)
    for k, sid in enumerate(ids):
        if sid in keep:
            continue
        prev = next((ids[j] for j in range(k - 1, -1, -1) if ids[j] in keep), None)
        keep.insert(keep.index(prev) + 1 if prev else 0, sid)
    return keep


def _encode_index(data):
    """JSON bytes for deck.json, encoded before opening the file so a lone surrogate stays an ASCII escape."""
    try:
        return (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    except UnicodeEncodeError:
        return (json.dumps(data, indent=2) + "\n").encode("ascii")


def prepare_deck_index(deck_dir, doc, ids, cfg):
    """Validate an existing deck.json or prepare a first one ahead of any write. Returns (path, bytes_or_None,
    message_or_None); exits 1 naming `deck.index` and how to repair it when an existing index is torn or malformed."""
    index = deck_dir / "project" / "deck.json"
    rel = index.relative_to(deck_dir.parent)
    if not index.exists() and not index.is_symlink():
        if not doc.exists():
            return index, None, None
        return index, _encode_index(deck_index(doc, ids, cfg)), (
            f"a first {rel}: its order is the deck's, and from now on it is yours")
    data, why = read_deck_index(index, deck_dir.name, cfg)
    if why is None:
        v = data.get("v")
        if isinstance(v, bool) or v != cfg.naming["deck_index_version"] or not data["order"]:
            why = f"{deck_dir.name}: deck.json needs v {cfg.naming['deck_index_version']} and a non-empty order"
    if why:
        sys.exit(f"refused, nothing written:\n  deck.index · {why} — fix {rel} or delete it and rebuild")
    order = data["order"]
    if set(order) != set(ids) or len(order) != len(set(order)):
        data["order"] = merged_order(order, ids)
        return index, _encode_index(data), f"{rel}: its order follows the fence's slides: {data['order']}"
    return index, None, None


def document_title(text):
    """The first `# ` line outside fences and comments, its Markdown dropped; "" when there is none."""
    for _, line in body_lines(text):
        if line.startswith("# "):
            return _plain(line[2:].strip())
    return ""


def deck_index(md, ids, cfg):
    """A first `deck.json` for a deck the fence builds: the Slides type's index, version, title,
    order and the configured face. After that it is the person's: the builder changes only its `order`,
    when slides are added or dropped, and `deck.index` holds it to the slide files."""
    index = {"v": cfg.naming["deck_index_version"], "title": document_title(md.read_text(encoding="utf-8")) or md.stem,
             "order": ids}
    if cfg.face_family and cfg.face_href:
        index["faces"] = {cfg.face_family.lower().replace(" ", "-"): {"family": cfg.face_family, "href": cfg.face_href}}
    return index


def fence_slides(text, cfg):
    """(slides, {kind: wanted}) of a document's deck fence; (None, {}) with no fence, and slides None
    with the kinds an empty fence wants when its JSON does not parse (the builder names that). A fence builds
    the admiral unless every slide is the commodore's alone, and the commodore once any slide carries
    what only it shows: words in the fence that no deck shows are the stale-render trap waiting for its
    first correction."""
    found = deck_fences(text, cfg)
    if not found:
        return None, {}
    try:
        slides = json.loads(found[0][1])
    except (ValueError, RecursionError):
        slides = None                   # the builder's own refusal names it, at `pitch build`
    shown = slides if isinstance(slides, list) else []
    return (shown if isinstance(slides, list) else None), {
        "admiral": admiral_wanted(shown),
        "commodore": any(isinstance(x, dict) and (x.get("detail") or x.get("links") or x.get("admiral") is False
                                                  or x.get("key") or x.get("visual"))
                         for x in shown)}


def check_documents(root, cfg, only=None):
    """What a document owes on its own: a captain review its template's shape, a deck fence a deck."""
    out = []
    for md in documents(root, cfg, only):
        text = md.read_text(encoding="utf-8")
        if is_review(text):
            out += review_problems(text, md.name, cfg.plan_from)
        slides, want = fence_slides(text, cfg)
        if not want:
            continue
        out += [("commodore.evidence", f"{md.name}: {sid}: {why}") for sid, why in evidence_problems(md, cfg)]
        if slides is not None:          # a fence that does not parse is the builder's refusal, not a plan's
            out += plan_carried(text, md.name, slides, [k for k, wanted in want.items() if wanted],
                                cfg.naming["deck_fence"], md)
        for kind, wanted in want.items():
            deck = md.with_name(md.stem + cfg.naming[f"{kind}_suffix"])
            if wanted and not (deck / "project" / "deck.json").exists():
                flag = "" if kind == "admiral" else " --deck commodore"
                out.append(("deck.generator-drift", f"{md.name}: a deck fence whose {kind} deck nothing has built; "
                                                    f"`pitch build {md.name}{flag}`"))
    return out


def sidecar_stale(data, md, cfg):
    """A render the sidecar records that is gone: its URL now updates nothing the document has."""
    if not isinstance(data, dict) or not isinstance(data.get("published"), dict):
        return []
    where = {"memo": md.with_name(md.stem + cfg.naming["memo_suffix"]),
             "admiral_deck": md.with_name(md.stem + cfg.naming["admiral_suffix"]) / "project" / "deck.json",
             "commodore_deck": md.with_name(md.stem + cfg.naming["commodore_suffix"]) / "project" / "deck.json"}
    return [f"published.{key} names {where[key].relative_to(md.parent).parts[0]}, which is gone: "
            "rebuild it; keep the published page and its record until its owner decides otherwise"
            for key in data["published"] if key in where and not where[key].exists()]


# ------------------------------------------------------------------------------------------------
# The page contract: portable page quality rules, also useful on spacesheep
# ------------------------------------------------------------------------------------------------
#
# A memo is a page with its own theme: colour tokens on :root, the dark set
# twice (the viewer's scheme, guarded by the light override, and the explicit dark override), a body
# background, a title. A page missing one renders, then reads wrongly in one theme: nothing errors.
# The explicit theme selector remains for adopters' theme controls. Optional external scripts stay
# pinned for reproducibility; no script is required. The load allowlist is the project's resource
# policy now, not an Artifact sandbox. CSS url() loads too, and is read here.

PINNED_VERSION = re.compile(r"[@/]v?\d+\.\d+\.\d+")


class _PageScan(HTMLParser):
    """A page's <style> text and inline styles, its <title>, and its script sources."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.css, self.title, self.scripts, self._in = [], "", [], None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("style", "title"):
            self._in = tag
        if tag == "script" and a.get("src"):
            self.scripts.append(a["src"])
        if a.get("style"):
            self.css.append(a["style"])

    def handle_endtag(self, tag):
        if tag == self._in:
            self._in = None

    def handle_data(self, data):
        if self._in == "style":
            self.css.append(data)
        elif self._in == "title":
            self.title += data


def _rule_bodies(css, selector):
    return [m.group(1) for m in re.finditer(selector + r"\s*\{([^{}]*)\}", css)]


def _media_bodies(css, condition):
    """The text inside each @media block whose condition matches, nested braces balanced."""
    out = []
    for m in re.finditer(r"@media[^{]*" + condition + r"[^{]*\{", css):
        i, depth = m.end(), 1
        while i < len(css) and depth:
            depth += {"{": 1, "}": -1}.get(css[i], 0)
            i += 1
        out.append(css[m.end():i - 1])
    return out


def contract_problems(path, cfg):
    scan = _PageScan()
    scan.feed(path.read_text(encoding="utf-8"))
    scan.close()
    css = re.sub(r"/\*.*?\*/", "", "\n".join(scan.css), flags=re.S)
    name, out = path.name, []
    if not scan.title.strip():
        out.append(("captain.contract.title", f"{name}: no <title>, so the browser tab has no name"))
    if not any("--" in b for b in _rule_bodies(css, r"(?<![\w-]):root")):
        out.append(("captain.contract.tokens", f"{name}: no colour tokens on :root"))
    if not any(re.search(r':root:not\(\[data-theme=["\']?light["\']?\]\)\s*\{[^}]*--', b)
               for b in _media_bodies(css, r"prefers-color-scheme\s*:\s*dark")):
        out.append(("captain.contract.dark-scheme", f"{name}: no dark tokens under @media (prefers-color-scheme: dark) "
                                                    "guarded by :root:not([data-theme=\"light\"])"))
    if not re.search(r':root\[data-theme=["\']?dark["\']?\]\s*\{[^}]*--', css):
        out.append(("captain.contract.dark-theme", f"{name}: no :root[data-theme=\"dark\"] block"))
    if not any(re.search(r"background(-color)?\s*:", b) for b in _rule_bodies(css, r"(?:^|[\s,}])body")):
        out.append(("captain.contract.background", f"{name}: body sets no background"))
    hosts = _load_hosts(cfg)
    # Only a script the allowlist lets through: one from elsewhere is `captain.allowlist`'s finding.
    unpinned = [u for u in scan.scripts if u.startswith(hosts) and not PINNED_VERSION.search(u)]
    if unpinned:
        out.append(("captain.contract.script-version", f"{name}: a script names no exact version: {unpinned}"))
    loads = [u for u in re.findall(r"url\(\s*['\"]?([^'\")\s]+)", css)
             if u.startswith(("http://", "https://", "//", "data:")) and not u.startswith(hosts)]
    if loads:
        out.append(("captain.contract.css-load", f"{name}: CSS loads from outside the allowlist: {loads}"))
    return out


# ------------------------------------------------------------------------------------------------
# `pitch memo`: the captain page, generated from the document
# ------------------------------------------------------------------------------------------------
#
# The shapes it places (the review fixture under tests/fixtures/pitch/review holds every one):
# headings, paragraphs, bulleted and numbered lists nested to any depth with continuation blocks in
# an item, pipe tables, block quotes, fenced code, rules, and inline bold, italic, code spans and
# links. A paragraph holding one local SVG image line becomes a figure with its alt as caption:
# keel's own folder/size reader and safe_svg sanitize it, and an img data URI isolates its markup.
# Mermaid fences use keel's build-time drawing when available, both themes, with no page script.
# An HTML comment is dropped, a block or inside a line (a template's guidance is never the reader's); the deck fence is
# cut (it is the decks' words). What it will not place is reported by line and nothing is written:
# a raw HTML block, a remote or non-SVG image, an image mixed with prose, in a heading or a table,
# a diagram fence keel cannot draw (or a kind other than mermaid), indented code, a heading underlined with = or -, a table
# whose rows lack their leading |, a reference-style link, text after a comment's -->. A link the reader can follow from a
# published page (https, mailto) stays a link; any other target, a path in the repo or on a disk,
# keeps only its text, since an artifact has no repo around it and a disk path would leak.

MEMO_MARK = '<meta name="generator" content="pitch memo">'
# A drawn Mermaid figure exactly as keel's mermaid_html writes it (MERMAID_THEMES' lt then dk), keyed by its
# fence's source, and what the checks compare in its place: the key keeps an edited fence a drift, and any
# other shape (a hand edit inside the figure) stays unmasked and drifts too.
MMD_IMG = r'<img class="%s" src="data:image/svg\+xml;base64,[A-Za-z0-9+/=]*" alt="Diagram">'
MMD_FIGURE = re.compile(r'<figure class="fig mmd" data-src="([0-9a-f]{16})">' + MMD_IMG % "lt" + MMD_IMG % "dk"
                        + "</figure>")


def mmd_key(source):
    return hashlib.sha256(source.encode("utf-8")).hexdigest()[:16]


def mmd_mask(key):
    return f'<figure class="fig mmd" data-src="{key}"></figure>'


def memo_masked(page):
    """A page with each drawn figure masked to its key: what a check compares, since drawing is the host's."""
    return MMD_FIGURE.sub(lambda m: mmd_mask(m.group(1)), page)
DIAGRAM_FENCES = {"mermaid", "dot", "graphviz", "plantuml", "d2", "svgbob"}
LIST_ITEM = re.compile(r"^( *)([-*+]|\d{1,9}[.)])( +|$)(.*)$")
TABLE_SEP = re.compile(r"^\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$")
RULE_LINE = re.compile(r"^ {0,3}([-*_])(?:\s*\1){2,}\s*$")
HEADING = re.compile(r"^ {0,3}(#{1,6})\s+(.*?)(?:\s+#+)?\s*$")
IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")


def _figure_keel():
    """The optional keel peer, through the core; absent, figure blocks stay unplaced."""
    lib = str(HERE.parent / "lib")
    if lib not in sys.path:
        sys.path.insert(0, lib)  # cq: path-load the core bootstrap locator itself
    import find_core
    if not find_core.add():
        return None
    import common
    peer = common.tool("keel")
    return common.load_source("pitch_keel", peer) if peer else None


class _MemoFigures:
    """One memo's optional figure reader, loaded only for figures, and one batch of diagrams."""

    def __init__(self, md, drawing=True):
        self.md, self.diagrams, self.drawing = md, [], drawing
        self.keel, self.loaded = None, False

    def peer(self):
        if not self.loaded:
            self.loaded = True
            self.keel = _figure_keel()
        return self.keel

    def image(self, text):
        k = self.peer()
        if k is None:
            return None, "keel is not installed"
        m = k.IMAGE_LINE_RE.fullmatch(text)
        if not m or "://" in m.group(2):
            return None, "use one local SVG image line in the doc's figure folder"
        try:
            svg, why = k.figure_check(k.figs_on_disk(self.md), m.group(2))
        except (OSError, RuntimeError, ValueError) as e:   # ValueError: a NUL in the target
            return None, str(e)
        if svg is None:
            return None, why
        src = "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode("ascii")
        alt = m.group(1)
        return (f'<figure class="fig"><img src="{src}" alt="{_href(alt)}">'
                f'<figcaption>{_esc(alt)}</figcaption></figure>'), None

    def diagram(self, n, source):
        mark = f"\x00pitch-diagram-{len(self.diagrams)}\x00"
        self.diagrams.append((n, source, mark))
        return mark

    def draw(self, body, unplaced):
        if not self.diagrams:
            return body
        if not self.drawing:
            # The drift check's road: drawing is the host's (Chrome, cache, fonts), so a check never
            # draws; each fence stands as its keyed mask, and the saved page's figures are masked alike.
            for _, source, mark in self.diagrams:
                body = body.replace(mark, mmd_mask(mmd_key(source)))
            return body
        k = self.peer()
        drawn = k.mermaid_svgs([s for _, s, _ in self.diagrams])[0] if k else {}
        for n, source, mark in self.diagrams:
            pair = drawn.get(k.mermaid_text(source)) if k else None
            if pair:
                body = body.replace(mark, k.mermaid_html(pair, f' data-src="{mmd_key(source)}"'))
            else:
                unplaced.append((n, "a mermaid fence: keel could not draw it; place a local SVG image line instead"))
        return body


class _FigureLinks:
    """_blocks' figure reader that only notes each image line a page would inline; it reads and places nothing."""

    def __init__(self):
        self.lines = []

    def image(self, text):
        self.lines.append(text)
        return None, "noted only"

    def diagram(self, n, source):
        return ""


def svg_names(line):
    """Every .svg path LINE may name, whatever the spelling: each word up to a .svg in it, with the tail after each mark
    that may open a target, an attribute, a definition or emphasis (a path may hold any of them, so the word whole counts
    too), and one with spaces in `<…>`, quotes or a link's `(…)`; from the line as written and with its escapes undone
    (backslash, entity, percent). A word's next path starts after the last one a closing mark ends, so a minified line
    naming hundreds is read once, never each path with all before it; a name holding `.svg,` or the like is not found."""
    names = set()
    for text in (line, urllib.parse.unquote(html.unescape(re.sub(r"\\(.)", r"\1", line)))):
        runs = [m.group(1) for shape in (r"<([^<>]*?\.svg)", r'"([^"]*?\.svg)', r"'([^']*?\.svg)", r"\]\(([^()]*?\.svg)")
                for m in re.finditer(shape, text, re.I)]
        for word in text.split():
            at = 0
            for m in re.finditer(r"\.svg", word, re.I):
                runs.append(word[at:m.end()])
                if word[m.end():m.end() + 1] in tuple(")>\"'`]|,?#&\\"):
                    at = m.end()
        names |= {run[k:] for run in runs for k in [0] + [m.end() for m in re.finditer(r"[(=:;,<>{}\"'`“‘*_~\[\]|]", run)]}
    names |= {urllib.parse.unquote(html.unescape(re.sub(r"\\(.)", r"\1", x))) for x in names}
    return {x for x in names if "://" not in x and not x.startswith("//") and "\0" not in x}


def figure_links(md, cfg, placed=None):
    """The local .svg files the document MD links, sorted: publish_policy judges each. PLACED, for a captain page
    `pitch memo` wrote, is keel's IMAGE_LINE_RE: the target of each image line its own block reader inlines (in a quote or
    a list too), read as the page reads it, and no others. Else, for a hand-written page or a deck, which may show what
    the generator would not place: every .svg path the document names, in any spelling, a fence or a comment included,
    since a scan that skipped one would let its figure go up."""
    lines = Path(md).read_text(encoding="utf-8").split("\n")
    if placed is None:
        return sorted(set().union(*map(svg_names, lines)))
    seen = _FigureLinks()
    _blocks(list(enumerate(lines, 1)), cfg, [], seen)
    return sorted({m.group(2) for x in seen.lines if (m := placed.fullmatch(x)) and "://" not in m.group(2)})


def _indent(line):
    return len(line) - len(line.lstrip(" "))


def _esc(text):
    """Escape for HTML text: &, < and > always. A bare & is not safe left raw: a browser decodes the
    old entity names without their `;` (`x&not y` reads `x¬ y`). normalise() decodes them again, so a
    pinned phrase holding one still matches."""
    return html.escape(text, quote=False)


def _href(url):
    return html.escape(url, quote=True)


def _plain(text):
    """A heading's text with its Markdown dropped, for <title>."""
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    return re.sub(r"[*_`]", "", text).strip()


def _emphasis(text):
    text = re.sub(r"\*\*(?=\S)(.+?)(?<=\S)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<![\w])__(?=\S)(.+?)(?<=\S)__(?![\w])", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<![\w*])\*(?=[^\s*])(.+?)(?<=[^\s*])\*(?![\w*])", r"<em>\1</em>", text)
    return re.sub(r"(?<![\w])_(?=[^\s_])(.+?)(?<=[^\s_])_(?![\w])", r"<em>\1</em>", text)


def _inline(text):
    """One block's text as HTML: code spans literal, links kept or reduced to their text, then
    escaping and emphasis; placeholders keep what is done out of what follows."""
    held = []

    def hold(fragment):
        held.append(fragment)
        return f"\x00{len(held) - 1}\x00"

    # A NUL of the document's own would never resolve as a placeholder; it is no character a page wants.
    text = text.replace("\x00", "\ufffd")
    text = re.sub(r"(`+)(.+?)(?<!`)\1(?!`)", lambda m: hold(f"<code>{_esc(m.group(2).strip())}</code>"), text)
    text = re.sub(r"\\([\\`*_\[\]()#+\-.!|>])", lambda m: hold(_esc(m.group(1))), text)
    text = re.sub(r"<!--.*?-->", "", text)         # a comment inside a line is guidance too
    text = re.sub(r"<(https://[^\s<>\"'\x00]+)>", lambda m: hold(f'<a href="{_href(m.group(1))}">{_esc(m.group(1))}</a>'), text)

    def link(m):
        label, url = _emphasis(_esc(m.group(1))), m.group(2).strip().split(" ")[0]
        # A target holding a placeholder (a code span, an escape) would put HTML inside the attribute.
        if url.startswith(("https://", "mailto:")) and "\x00" not in url:
            return hold(f'<a href="{_href(url)}">{label}</a>')
        return hold(label)
    text = re.sub(r"\[([^\]]+)\]\(((?:[^()]|\([^()]*\))*)\)", link, text)
    text = _emphasis(_esc(text))
    while re.search(r"\x00\d+\x00", text):
        text = re.sub(r"\x00(\d+)\x00", lambda m: held[int(m.group(1))], text)
    return text


def _cells(line):
    """A table row's cells: split on pipes outside code spans, the edge pipes dropped."""
    line = line.strip()
    line = line[1:] if line.startswith("|") else line
    line = line[:-1] if line.endswith("|") and not line.endswith("\\|") else line
    cells, cur, code = [], "", False
    for i, ch in enumerate(line):
        if ch == "`":
            code = not code
        if ch == "|" and not code and (i == 0 or line[i - 1] != "\\"):
            cells.append(cur.strip())
            cur = ""
        else:
            cur += ch
    return cells + [cur.strip()]


def _starts_block(line):
    """A line that ends a paragraph: a heading, a fence, a quote, a rule, a list item (a numbered
    one only from 1, as CommonMark has it, so a wrapped `2026.` stays text), a comment."""
    s = line.strip()
    m = LIST_ITEM.match(line)
    return bool(HEADING.match(line) or FENCE.match(line) or s.startswith((">", "<!--")) or RULE_LINE.match(line)
                or (m and m.group(4).strip() and (not m.group(2)[0].isdigit() or int(m.group(2)[:-1]) == 1)))


def _blocks(rows, cfg, unplaced, figures=None, tables=None):
    """HTML for a list of (line number, text) rows, recursively for quotes and list items."""
    out, i = [], 0
    section, planned = None, False      # the `## ` heading above, and whether the plan's table is placed
    while i < len(rows):
        n, line = rows[i]
        s = line.strip()
        if not s:
            i += 1
            continue
        if s.startswith("<!--"):
            while i < len(rows) and "-->" not in rows[i][1]:
                i += 1
            if i < len(rows) and rows[i][1].split("-->", 1)[1].strip():
                unplaced.append((rows[i][0], "text after a comment's `-->`: start it on its own line"))
            i += 1
            continue
        f = FENCE.match(line)
        if f:
            j = i + 1
            while j < len(rows) and not _closes(rows[j][1], f.group(1)):
                j += 1
            info = f.group(2).lower()
            if info == "mermaid" and figures is not None:
                out.append(figures.diagram(n, "\n".join(r[1] for r in rows[i + 1:j])))
            elif info in DIAGRAM_FENCES:
                unplaced.append((n, f"a {info} fence: a page draws no diagram from text; draw it as an image, or cut it"))
            elif info != cfg.naming["deck_fence"]:
                body = "\n".join(r[1] for r in rows[i + 1:j])
                out.append(f"<pre><code>{_esc(body)}</code></pre>")
            i = j + 1
            continue
        h = HEADING.match(line)
        if h:
            if IMAGE.search(line):
                unplaced.append((n, "an image in a heading: upload it and place it by hand"))
            level = len(h.group(1))
            section = h.group(2).strip() if level == 2 else section
            out.append(f"<h{level}>{_inline(h.group(2))}</h{level}>")
            i += 1
            continue
        if RULE_LINE.match(line):
            out.append("<hr>")
            i += 1
            continue
        if s.startswith("|") and i + 1 < len(rows) and TABLE_SEP.match(rows[i + 1][1].strip()):
            if IMAGE.search(line):
                unplaced.append((n, "an image in a table: upload it and place it by hand"))
            head = "".join(f"<th>{_inline(c)}</th>" for c in _cells(line))
            body, j = [], i + 2
            while j < len(rows) and rows[j][1].strip().startswith("|"):
                if IMAGE.search(rows[j][1]):
                    unplaced.append((rows[j][0], "an image in a table: upload it and place it by hand"))
                body.append("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in _cells(rows[j][1])) + "</tr>")
                j += 1
            if tables is not None:      # raw outer source boundaries only; never passed into list or quote recursion
                tables.append([(ln, raw, _cells(raw)) for ln, raw in rows[i:j]])
            # The steps table under `## The plan` takes the class PLAN_CSS styles, its labels the steps' own
            # (Done when, By); no other table does, a table of another header under that heading included.
            steps = [c.replace(NBSP, " ").lower() for c in _cells(line)] == PLAN_HEADER
            mark = ' class="plan"' if section == "The plan" and steps and not planned else ""
            planned = planned or bool(mark)
            out.append(f"<table{mark}>\n<thead><tr>{head}</tr></thead>\n<tbody>\n" + "\n".join(body) + "\n</tbody>\n</table>")
            i = j
            continue
        if s.startswith(">"):
            quoted, j = [], i
            while j < len(rows) and rows[j][1].strip().startswith(">"):
                q = rows[j][1].strip()[1:]
                quoted.append((rows[j][0], q[1:] if q.startswith(" ") else q))
                j += 1
            out.append("<blockquote>\n" + _blocks(quoted, cfg, unplaced, figures) + "\n</blockquote>")
            i = j
            continue
        if LIST_ITEM.match(line) and LIST_ITEM.match(line).group(4).strip():
            html, i = _list(rows, i, cfg, unplaced, figures)
            out.append(html)
            continue
        if re.match(r"^ {0,3}<(?!https://)[A-Za-z/!?]", line):
            unplaced.append((n, "a raw HTML block: write it as Markdown, or place it by hand"))
            i += 1
            while i < len(rows) and rows[i][1].strip():
                i += 1
            continue
        if line.startswith(("    ", "\t")):
            unplaced.append((n, "indented code: fence it with ```"))
            while i < len(rows) and rows[i][1].startswith(("    ", "\t")):
                i += 1
            continue
        para, j = [s], i + 1
        while j < len(rows) and rows[j][1].strip():
            # before _starts_block, which reads a `---` underline as a rule
            if re.fullmatch(r" {0,3}(=+|-+)\s*", rows[j][1]):
                unplaced.append((n, "a heading underlined with = or -: write it with #"))
                break
            if "|" in rows[j][1] and TABLE_SEP.match(rows[j][1].strip()):
                unplaced.append((n, "a table whose rows do not start with |, or one with no blank line above it"))
                break
            if _starts_block(rows[j][1]):
                break
            para.append(rows[j][1].strip())
            j += 1
        text = "\n".join(para)
        if IMAGE.search(text):
            placed, why = figures.image(text) if figures and len(para) == 1 else (None, "use one local SVG image line")
            if placed is not None:
                out.append(placed)
                i = j
                continue
            unplaced.append((n, f"an image: {why}"))
        if re.search(r"^ {0,3}\[[^\]]+\]:\s", text, re.M) or re.search(r"\[[^\]]+\]\[[^\]]*\]", text):
            # printed as it stands, a definition's target (a disk path, say) would reach the page
            unplaced.append((n, "a reference-style link: write it inline, [text](target)"))
        out.append(f"<p>{_inline(text)}</p>")
        i = j
    return "\n".join(out)


def _list(rows, i, cfg, unplaced, figures=None):
    """One list from rows[i]: each item's rows dedented to its content and read as blocks. An item
    of another marker (`*` after `-`, `1)` after `1.`) starts another list, as CommonMark has it; a
    blank line between or inside items makes the list loose, and its items keep their paragraphs."""
    first = LIST_ITEM.match(rows[i][1])
    indent, marker = len(first.group(1)), re.sub(r"\d", "", first.group(2))

    def same(m):
        return m and len(m.group(1)) == indent and re.sub(r"\d", "", m.group(2)) == marker and m.group(4).strip()
    items, loose = [], False
    while i < len(rows):
        m = LIST_ITEM.match(rows[i][1])
        if not same(m):
            break
        gap = len(m.group(3))
        content = indent + len(m.group(2)) + (gap if 0 < gap <= 4 else 1)
        item = [(rows[i][0], m.group(4))]
        i += 1
        while i < len(rows):
            n, line = rows[i]
            if not line.strip():
                k = i
                while k < len(rows) and not rows[k][1].strip():
                    k += 1
                if k < len(rows) and _indent(rows[k][1]) >= content:
                    item += [(r[0], "") for r in rows[i:k]]
                    loose, i = True, k
                    continue
                break
            sub = LIST_ITEM.match(line)
            if _indent(line) >= content or (sub and len(sub.group(1)) > indent):
                item.append((n, line[min(content, _indent(line)):]))
            elif not sub and not _starts_block(line):
                item.append((n, line.strip()))         # a lazy continuation of the item's paragraph
            else:
                break
            i += 1
        items.append(_blocks(item, cfg, unplaced, figures))
        k = i
        while k < len(rows) and not rows[k][1].strip():
            k += 1
        if k > i and k < len(rows) and same(LIST_ITEM.match(rows[k][1])):
            loose, i = True, k
    if not loose:
        items = [h.replace("<p>", "", 1).replace("</p>", "", 1) if h.startswith("<p>") else h for h in items]
    tag = "ol" if marker not in "-*+" else "ul"
    start = int(first.group(2)[:-1]) if tag == "ol" else 1
    attr = f' start="{start}"' if start != 1 else ""
    return f"<{tag}{attr}>\n" + "\n".join(f"<li>{h}</li>" for h in items) + f"\n</{tag}>", i


# The plan's steps table (renders-plan S1, R7): its date and cost columns never break, and under 560 px
# each step stacks as a block, so a phone reads a step whole: there a long cost wraps, the date never. Written only into a page whose document
# holds `## The plan`, so every other page stays byte for byte what it was.
PLAN_CSS = """table.plan th:nth-child(n+3), table.plan td:nth-child(n+3) { white-space: nowrap; }
@media (max-width: 560px) {
  table.plan, table.plan tbody { display: block; }
  table.plan thead { display: none; }
  table.plan tr { display: block; padding: 10px 0; border-bottom: 1px solid var(--muted); }
  table.plan td { display: inline; border: 0; padding: 0; }
  table.plan td:nth-child(1) { display: block; font-weight: 600; }
  table.plan td:nth-child(2) { display: block; color: var(--muted); }
  table.plan td:nth-child(2)::before { content: "Done when "; }
  table.plan td:nth-child(3)::before { content: "By "; }
  table.plan td:nth-child(4)::before { content: " \\00b7  "; }
  table.plan td:nth-child(4) { white-space: normal; }
}
"""


FIGURE_CSS = """figure.fig { margin: 24px 0; }
.fig img { max-width: 100%; height: auto; }
figcaption { color: var(--muted); margin-top: 8px; }
.fig.mmd .dk { display: none; }
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) .fig.mmd .lt { display: none; }
  :root:not([data-theme="light"]) .fig.mmd .dk { display: inline; }
}
:root[data-theme="dark"] .fig.mmd .lt { display: none; }
:root[data-theme="dark"] .fig.mmd .dk { display: inline; }
"""


def memo_page(md, cfg, drawing=True):
    """(html, unplaced): the captain page for a document, or the blocks it could not place, as
    [(line, what)]; the page is None when any block could not be placed. With drawing off, each
    Mermaid fence is its keyed mask in place of its drawn figure (the checks' comparison, memo_masked)."""
    text = Path(md).read_text(encoding="utf-8")
    rows = list(enumerate(text.split("\n"), 1))
    unplaced = []
    figures = _MemoFigures(Path(md), drawing)
    body = figures.draw(_blocks(rows, cfg, unplaced, figures), unplaced)
    title = document_title(text)
    if not title:
        unplaced.append((1, "no `# ` title: a page needs one, and its <title> is that line"))
    if unplaced:
        return None, sorted(unplaced)
    L, dark = cfg.layout, cfg.memo["dark"]

    def tokens(c):
        return " ".join(f"--{k}: {c[k]};" for k in ("ink", "muted", "accent", "paper", "raised"))
    font = f"'{cfg.face_family}', {cfg.face_stack}" if cfg.face_family else cfg.face_stack
    floor = cfg.captain["min_font_px"]

    def px(n):                          # a raised floor raises every size under it, or the page fails its own check
        return f"{max(n, floor)}px"
    face = f'<link rel="stylesheet" href="{cfg.face_href}">\n' if cfg.face_href else ""
    plan_css = PLAN_CSS if '<table class="plan">' in body else ""
    figure_css = FIGURE_CSS if '<figure class="fig' in body else ""
    page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
{MEMO_MARK}
<title>{_esc(title)}</title>
{face}<style>
:root {{ {tokens(L)} }}
@media (prefers-color-scheme: dark) {{
  :root:not([data-theme="light"]) {{ {tokens(dark)} }}
}}
:root[data-theme="dark"] {{ {tokens(dark)} }}
body {{ margin: 0; background: var(--paper); color: var(--ink); font-family: {font}; font-size: {px(18)}; line-height: 1.55; }}
main {{ max-width: 760px; margin: 0 auto; padding: 32px 16px 64px; overflow-wrap: break-word; }}
h1 {{ font-size: {px(34)}; line-height: 1.15; margin: 0 0 24px; }}
h2 {{ font-size: {px(24)}; line-height: 1.25; margin: 40px 0 12px; }}
h3 {{ font-size: {px(20)}; margin: 28px 0 8px; }}
h4, h5, h6 {{ font-size: {px(18)}; margin: 24px 0 8px; }}
a {{ color: var(--accent); }}
blockquote {{ margin: 16px 0; padding: 0 0 0 16px; border-left: 4px solid var(--accent); color: var(--muted); }}
table {{ display: block; overflow-x: auto; border-collapse: collapse; font-size: {px(16)}; margin: 16px 0; }}
th, td {{ text-align: left; vertical-align: top; padding: 8px; border-bottom: 1px solid var(--muted); }}
pre {{ background: var(--raised); padding: 12px 16px; overflow-x: auto; }}
code {{ font-family: ui-monospace, Menlo, monospace; font-size: {px(16)}; }}
hr {{ border: 0; border-top: 1px solid var(--muted); margin: 32px 0; }}
{plan_css}{figure_css}</style>
</head>
<body>
<main>
{body}
</main>
</body>
</html>
"""
    return page, []


def memo_drift(md, path, cfg):
    """A page `pitch memo` wrote must still be what it writes: the document corrected and the page
    left behind is the root trap, and a hand edit would be lost at the next run. A hand-written page
    (no generator mark) is the person's until a correction replaces it."""
    saved = path.read_text(encoding="utf-8")
    if MEMO_MARK not in saved:
        return []
    # Drawn figures are compared as masks: another host may lack Chrome or draw other bytes, and a
    # check never draws (it would start Chrome and may fetch mermaid.js). Each fence's source key, count
    # and place still have to match; its pictures are the writer's.
    page, unplaced = memo_page(md, cfg, drawing=False)
    if unplaced:
        return [("captain.unplaced", f"{md.name}:{n}: {what}") for n, what in unplaced]
    if page != memo_masked(saved):
        return [("captain.generator-drift", f"{path.name} differs from what `pitch memo` writes from {md.name}: "
                                            "the document changed without its page, or the page was edited by hand")]
    return []


# ------------------------------------------------------------------------------------------------
# The captain review: one document for the person who decides, in /captain's template
# ------------------------------------------------------------------------------------------------
#
# The template is skills/captain/TEMPLATE.md; its headings are the names below, word for word, so
# this check and the reader find the same parts. Checked, and why: the title names the kind and the
# date (the deck's cover reads it); a `For:` line names the reader, whom the plain-words test needs;
# the five sections in order, the answer first; a D-list in the repo's shape. Whether the words are
# plain is the reader's test, never a lint.
#
# Two templates, by the cutover (renders-plan S1, D1-A): a review dated on or after `review.plan_from`,
# or holding `## The plan` at any date, is plan first (PLAN_SECTIONS): its plan held by `plan.block` and
# `plan.dated`, each other way a bullet under `Why not another way`. An older review, or one whose title
# date does not read (`review.title` says so), checks as it always did (REVIEW_SECTIONS): each option's
# four lines, of which the one most often dropped asks something of the captain, and the best three,
# ranked. A landing must not turn an adopter's older review red; a date that does not read is never
# today's, so a check gives the same verdict on any day.

REVIEW_SECTIONS = ("The answer", "Where things stand", "The options", "The best three", "Decisions")
PLAN_SECTIONS = ("The answer", "The plan", "Where things stand", "Why not another way", "Decisions")
OPTION_LINES = ("You get at the end", "It costs", "It needs from you", "The one risk")
REVIEW_KIND = re.compile(r"\((?:captain|executive) review\b", re.I)
REVIEW_TITLE = re.compile(r"^# .*\((?:captain|executive) review,\s*(\d{4}-\d{2}-\d{2})\)\s*$", re.I)
D_ITEM = re.compile(r"^\s*(?:[-*]|\d+\.)?\s*\*\*(?P<id>D\d+)\s+[—–-]\s")


def body_lines(text):
    """(line number, line) outside fences and HTML comments."""
    lines = text.split("\n")
    hidden = set()
    for a, b, _ in fences(lines):
        hidden |= set(range(a, b + 1))
    out, comment = [], False
    for i, raw in enumerate(lines):
        if i in hidden:
            continue
        if comment:
            comment = "-->" not in raw
            continue
        if raw.lstrip().startswith("<!--"):
            comment = "-->" not in raw
            continue
        out.append((i + 1, raw))
    return out


def is_review(text):
    title = next((raw for _, raw in body_lines(text) if raw.startswith("# ")), "")
    return bool(REVIEW_KIND.search(title))


def _sections(lines):
    """({heading: [(line number, line)]}, [headings in order]) of a document's `## ` sections."""
    sections, order, cur = {}, [], None
    for n, raw in lines:
        h = HEADING.match(raw)
        if h and len(h.group(1)) == 2:  # as the memo's renderer reads it: `## The plan ##` is the plan
            cur = h.group(2).strip()
            order.append(cur)
            sections[cur] = []
        elif cur is not None:
            sections[cur].append((n, raw))
    return sections, order


def review_date(text):
    """The date a review's title names, or None when it names none the calendar has."""
    title = next((raw for _, raw in body_lines(text) if raw.startswith("# ")), "")
    m = REVIEW_TITLE.match(title)
    return datetime.date.fromisoformat(m.group(1)) if m and _date(m.group(1)) else None


def plan_first(text, plan_from=None):
    """Whether a review is held to the plan-first template: it holds `## The plan`, or its title's date
    is on or after the cutover. A date that does not read is before it."""
    _, order = _sections(body_lines(text))
    if "The plan" in order:
        return True
    at = review_date(text)
    return bool(at and at >= (plan_from or datetime.date.fromisoformat(DEFAULTS["review"]["plan_from"])))


def review_problems(text, name, plan_from=None):
    lines = body_lines(text)
    out = []
    title = next((raw for _, raw in lines if raw.startswith("# ")), "")
    m = REVIEW_TITLE.match(title)
    if not (m and _date(m.group(1))):
        out.append(("review.title", f"{name}: the title ends `(captain review, <yyyy-mm-dd>)` or "
                                    "`(executive review, <yyyy-mm-dd>)`"))
    if not any(re.match(r"^For:\s*\S", raw) for _, raw in lines):
        out.append(("review.title", f"{name}: no `For:` line naming the reader"))
    sections, order = _sections(lines)
    plan = plan_first(text, plan_from)
    want = PLAN_SECTIONS if plan else REVIEW_SECTIONS
    for s in want:
        if s not in sections and s != "The plan":   # a missing plan is plan.block's, with its reason
            out.append(("review.sections", f"{name}: no `## {s}`"))
    present = [h for h in order if h in want]
    if present != [s for s in want if s in present]:
        out.append(("review.sections", f"{name}: sections out of order: {', '.join(present)}"))
    if plan:
        out += [("review.options", f"{name}{msg}") for msg in _other_ways(sections.get("Why not another way"))]
        out += plan_problems(text, name, plan_from)
    else:
        out += _options(sections, name)
    if "Decisions" in sections:
        out += [("review.decisions", f"{name}: {msg}") for msg in _d_list(sections["Decisions"])]
    return out


def _options(sections, name):
    """The older template's options: each with its four lines, and the best three ranked."""
    out, options = [], []
    for n, raw in sections.get("The options", []):
        if raw.startswith("### "):
            options.append((raw[4:].strip(), n, []))
        elif options:
            options[-1][2].append(raw)
    if "The options" in sections and not options:
        out.append(("review.options", f"{name}: The options holds no option (`### A — …`)"))
    for opt, n, body in options:
        joined = "\n".join(body)
        for label in OPTION_LINES:
            if not re.search(r"^\s*[-*]\s*\*\*%s:\*\*\s*\S" % re.escape(label), joined, re.M):
                out.append(("review.options", f"{name}:{n}: option {opt!r} has no `**{label}:**` line"))
    if "The best three" in sections:
        ranked = [raw for _, raw in sections["The best three"] if re.match(r"^\d+\.\s+\S", raw)]
        want = min(3, len(options)) if options else 3
        if len(ranked) != want:
            out.append(("review.options", f"{name}: The best three holds {len(ranked)} numbered items, want {want}"))
    return out


OTHER_WAY = re.compile(r"^[-*+]\s+\*\*[^*]+:\*\*\s*\S")


def _other_ways(rows):
    """`Why not another way` (R5): each other way a top-level bullet, `- **<the way>:** <what it costs>`;
    a real choice among them is a D-item, not a ranking. Messages start after the document's name."""
    if rows is None:
        return []                       # the missing section is review.sections'
    bullets = [(n, raw) for n, raw in rows if re.match(r"^[-*+]\s", raw) and not RULE_LINE.match(raw)]
    if not bullets:
        return [": Why not another way holds no other way (`- **Change nothing:** <what it costs>`)"]
    return [f":{n}: an other way is a bullet `- **<the way>:** <what it costs>`, not {raw.strip()[:40]!r}"
            for n, raw in bullets if not OTHER_WAY.match(raw)]


# ------------------------------------------------------------------------------------------------
# The plan (renders-plan S1): its seven parts, and its dates and costs
# ------------------------------------------------------------------------------------------------
#
# Ported from the renders-plan design's scripts/plan_check.py, less its fallback to today's date: a
# review whose title date does not read gets `review.title`, and the plan rules that need a date to
# count from (a day and month as a date, the steps in order) wait for it. Standard library only (R14).

MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December")
PLAN_DATE = re.compile(r"\b(\d{1,2}) (%s)\b|\b(\d{4})-(\d{2})-(\d{2})\b" % "|".join(MONTHS))
# a step's `By` cell may also be `March 14` (groups 6-7), whole: in running prose a month then a number is as
# often a count ("26 in February, 14 since") as a date
# a month-first or ordinal date, which the plan's anchors do not read: `March 9`, `9th March`, `the 9th of March`;
# a month then a count is no date (`the April 12-hour shift`, `May 3 of you`)
PLAN_DATE_ODD = re.compile(r"\b(?:%s) \d{1,2}(?:st|nd|rd|th)?\b(?![-\w]|\s+of\b)|\b\d{1,2}(?:st|nd|rd|th)(?: of)? (?:%s)\b"
                           % ("|".join(MONTHS), "|".join(MONTHS)))
PLAN_BY_DATE = re.compile(PLAN_DATE.pattern + r"|^\s*(%s) (\d{1,2})\s*$" % "|".join(MONTHS))
# `$1.2M` and `$1.2 million` are one figure, as numbers() reads them
PLAN_MONEY = re.compile(r"([$€£])\s?(\d[\d,]*(?:\.\d+)?)(\s?(?:thousand|million|billion|bn)\b|[KMBkmb]?\b)", re.I)
PLAN_SCALE = {"": 1, "k": 1e3, "thousand": 1e3, "m": 1e6, "million": 1e6, "b": 1e9, "billion": 1e9, "bn": 1e9}
# a range of days or money, whose first end the plain patterns miss: `6–20 June`, `$1.3–1.7K`, `$1,300-$1,700`
PLAN_DATE_RANGE = re.compile(r"\b(\d{1,2})\s?[–-]\s?(\d{1,2}) (%s)\b" % "|".join(MONTHS))
PLAN_MONEY_RANGE = re.compile(r"([$€£])\s?(\d[\d,]*(?:\.\d+)?)\s?[–-]\s?[$€£]?\s?(\d[\d,]*(?:\.\d+)?)"
                              r"(\s?(?:thousand|million|billion|bn)\b|[KMBkmb]?\b)", re.I)
PLAN_NUMBER = re.compile(r"\b\d[\d,.]*\b")
PLAN_LABEL = re.compile(r"^\*\*(We build|It costs|We need from you|We will know[^:*]*|If it fails|Not in this plan):\*\*\s*(.*)$")
PLAN_PARTS = ("We build", "It costs", "We need from you", "We will know", "If it fails", "Not in this plan")
PLAN_HEADER = ["who does what", "done when", "by", "cost"]
PLAN_FREE = {"nothing", "none", "0", "$0", "free"}
PLAN_VAGUE = re.compile(r"\b(tbd|tbc|unknown)\b|\?", re.I)
# time written in words is a cost too: `four Saturdays`, `two evenings`, `a weekend`
# the words between a count and its time word describe it (`four volunteer Saturdays`); a preposition or
# a determiner there starts another phrase (`two quotes by Friday`, `an answer next month`), never time spent
PLAN_TIME_GAP = r"(?:(?!(?:by|next|this|per|until|before|after|in|on|at|of|for|from|to|a|an|the|every|each)\s)[a-z'-]+\s+)"
PLAN_TIME_WORDS = re.compile((r"\b(?:a|an|one|%s)\s+" + PLAN_TIME_GAP + r"{0,2}?"
                              r"(?:hours?|evenings?|weekends?|afternoons?|fortnights?|shifts?|%s)\b")
                             % ("|".join(sorted(NUMBER_WORDS)), "|".join(sorted(TIME_WORDS | {w + "s" for w in TIME_WORDS}))),
                             re.I)


def _amount(m):
    return float(m.group(2).replace(",", "")) * PLAN_SCALE[m.group(3).strip().lower()]


def _money_text(v):
    """An amount as a reader writes it: 1200000 is `1,200,000`, 2.5 is `2.5`."""
    return f"{v:,.2f}".rstrip("0").rstrip(".")


def _when(m, ref):
    """A matched date as a date: a day and month with no year is its first occurrence from a month before
    the review on (a plan runs forward from its review), so `20 May` in a review of 2 November is next May.
    Raises ValueError on a date the calendar lacks (`31 April`)."""
    if m.group(3):
        return datetime.date(int(m.group(3)), int(m.group(4)), int(m.group(5)))
    month, day = (m.group(6), m.group(7)) if m.re is PLAN_BY_DATE and m.group(6) else (m.group(2), m.group(1))
    year = re.match(r",?\s+(\d{4})\b", m.string[m.end():])   # `10 March 2027` says its year
    if year and ref.year - 1 <= int(year.group(1)) <= ref.year + 5:   # `20 December, 2000 visitors` does not
        return datetime.date(int(year.group(1)), MONTHS.index(month) + 1, int(day))
    floor = ref - datetime.timedelta(days=31)
    for year in (floor.year, floor.year + 1, floor.year + 2):   # two years on: 29 February
        try:
            d = datetime.date(year, MONTHS.index(month) + 1, int(day))
        except ValueError:
            if not (month == "February" and day == "29"):
                raise
            continue
        if d >= floor:
            return d
    raise ValueError(f"{m.group(0)} is no date")


def plan_parts(rows):
    """({part: (label as written, text)}, [step rows as cell lists], header cells) of a plan section's
    (line number, line) rows."""
    parts, tables, cur, table, sep = {}, [], None, None, False
    for _, raw in rows:
        raw = raw.replace(NBSP, " ")    # a no-break space in a cell or a label reads as a space
        m = PLAN_LABEL.match(raw.strip())
        if m:
            cur = next(p for p in PLAN_PARTS if m.group(1).startswith(p))
            parts[cur] = (m.group(1), m.group(2))
            continue
        if raw.lstrip().startswith("|"):
            cur = None
            cells = _cells(raw)         # an escaped pipe or one in a code span is no cell edge
            if table is None:
                table, sep = (cells, []), True
                tables.append(table)
            elif sep and TABLE_SEP.match(raw.strip()):
                sep = False             # the separator is the whole row after the header: a step
            else:                       # whose first cell is `-` (no owner yet) is still a step
                sep = False
                table[1].append(cells)
            continue
        table = None
        if not raw.strip():
            cur = None
        elif cur:
            parts[cur] = (parts[cur][0], parts[cur][1] + " " + raw.strip())
    # the steps are the table headed as the template heads it, as the memo's page reads them (another
    # table may stand before it); with none so headed, the first table, for plan.block to name
    header, steps = next((t for t in tables if [h.lower() for h in t[0]] == PLAN_HEADER),
                         tables[0] if tables else (None, []))
    return parts, steps, header


# what names a figure in `It costs` as money the plan leaves alone: `none of the $9K grant`
PLAN_UNTOUCHED = re.compile(r"\b(?:none|nothing|no part|no money|not)\s+(?:of|from|out of)(?:\s+(?:the|our|its))?\s*$", re.I)
PLAN_RATE_AFTER = re.compile(r"\s*(?:/|an? (?:hour|day|night|week|month|year)\b|per\b|each\b|a head)")
# a count right before `at`: `40 hours at $60`, `12 at $5`, `ten nights at £80`
PLAN_RATE_COUNT = re.compile(r"\b(?:\d[\d,.]*|%s)(?:\s+(?:hours?|days?|nights?|weeks?|months?|years?|evenings?|shifts?|sessions?))?\s+at\s*$"
                             % "|".join(sorted(NUMBER_WORDS)), re.I)


# a count times a figure (`2 × $1.2K`, `2x $600`, `$1.2K x 2`, `$1.2 million × 2`): the figure is one unit's
PLAN_TIMES = re.compile(r"(?:\d|\b(?:%s))\s*(?:×|\*|(?<![a-z])x(?![a-z]))\s*[$€£]"
                        r"|[$€£]\s?\d[\d,.]*(?:\s?(?:thousand|million|billion|bn)\b|[KMBkmb])?\s*(?:×|\*|(?<![a-z])x(?![a-z]))\s*\d"
                        % "|".join(sorted(NUMBER_WORDS)), re.I)


def _close(a, b):
    return abs(a - b) <= 0.005 * max(a, b, 1)


def _step_money(steps, rates=None):
    """{currency: the steps' money}: every figure in each Cost cell (`$0.8K tags + $0.4K printer`) but one that
    explains another (below). A cell that names only a rate (`40 hours at $60`, `$60/hour`) names no amount:
    its step goes to RATES, when a list is given, and adds nothing."""
    sums = {}
    for r in steps:
        # what explains the cost is not more of it: a figure in parentheses, a rate (`at $60`, `$60/hour`,
        # `$60 an hour`, `$60 each`) beside the amount, and the parts after a first figure set apart as their
        # total (`$2.4K: $1.8K …, $0.6K …`, `$1.2K, of which $0.8K …`); figures joined by `+` all count
        cell = re.sub(r"\([^)]*\)", " ", (r + [""] * 4)[3])
        every = list(PLAN_MONEY.finditer(cell))
        found = [m for m in every
                 if not re.search(r"\bat\s*$", cell[:m.start()]) and not PLAN_RATE_AFTER.match(cell[m.end():])]
        if every and PLAN_TIMES.search(cell):
            after_eq = [m for m in every if re.search(r"=\s*$", cell[:m.start()])]
            # the amount first, set apart before its product: `$1.2K: 2 × $0.6K`, `$1.2K = 2 × $0.6K`
            first = [m for m in every[:1] if re.match(r"\s*[:=—–]", cell[m.end():]) and PLAN_TIMES.search(cell[m.end():])]
            after_eq = after_eq or first
            if not after_eq:
                if rates is not None:
                    rates.append(r)
                continue
            found = after_eq[-1:]
        if every and not found:
            # `Developer at $2.4K` and `Phase 2 developer at $2.4K for 30 hours` are their amount; a rate is a
            # figure with its unit (`$60/hour`) or after a count (`40 hours at $60`), and never joined by `+`
            if "+" not in cell and any(PLAN_RATE_AFTER.match(cell[m.end():])
                                       or PLAN_RATE_COUNT.search(cell[:m.start()]) for m in every):
                if rates is not None:
                    rates.append(r)
                continue
            found = every
        # the parts, then their total set apart (`$1.8K page + $0.6K tablet = $2.4K`): the total alone
        if len(found) > 2 and all(x.group(1) == found[0].group(1) for x in found) \
                and re.search(r"[:=]\s*$", cell[found[-2].end():found[-1].start()]) \
                and _close(_amount(found[-1]), sum(_amount(x) for x in found[:-1])):
            found = found[-1:]
        if len(found) > 1 and "+" not in cell and all(x.group(1) == found[0].group(1) for x in found):
            apart = cell[found[0].end():]
            if re.match(r"\s*,?\s*of which\b", apart) or (
                    re.match(r"\s*(?:[:=—–]|-\s)", apart)
                    and _close(_amount(found[0]), sum(_amount(x) for x in found[1:]))):
                found = found[:1]
        for m in found:
            sums[m.group(1)] = sums.get(m.group(1), 0.0) + _amount(m)
    return sums


def _plan_total(costs_text, total, currency=None):
    """The money figure in `It costs` that is the total: of the figures spent (never what the money is
    drawn on), the one equal to the steps' sum (in their currency, when one is given), else the first
    (`$3.6K of the $9K grant` reads $3.6K); behind a label colon, the rules below. With steps that
    cost no money, the first figure not named as untouched: `14 volunteer hours, and none of the $9K grant`
    names no total, and `$3.6K of the $9K grant` names $3.6K, which the steps do not add up to."""
    found = list(PLAN_MONEY.finditer(costs_text))
    if not total:
        # with no step money, a figure is spent only where it opens `It costs` or is taken of or from
        # (`$3,600 of the grant`); not in parentheses, nor what time is worth or what someone lends
        bare = re.sub(r"\([^)]*\)", lambda x: " " * len(x.group(0)), costs_text)
        return next((m for m in found if not _amount(m) or (
            bare[m.start()] != " " and not PLAN_UNTOUCHED.search(costs_text[:m.start()])
            and not re.search(r"\b(?:worth|lends?|lent)\b(?:\s+(?:the|a|an|our|its|their))?\s*$", costs_text[:m.start()], re.I)
            and (not costs_text[:m.start()].strip() or re.match(r"\s+(?:of|from)\b", costs_text[m.end():], re.I)))), None)
    def equal(ms):
        return next((m for m in ms if (currency is None or m.group(1) == currency)
                     and abs(_amount(m) - total) <= 0.005 * max(_amount(m), 1)), None)
    # what the money is drawn on is no total: `Within the $9K grant: $3.6K`, `$3.6K of the $9K grant`; a bare
    # `of`, `from` or `in` is the spend's own (`A spend of $3.6K:`, `We put in $3.6K:`), so those need a
    # determiner before the pool, while `within` and `out of` need none; nor is a rate (`at $60`, `$60 an hour`)
    spent = [m for m in found if not re.search(
        r"\b(?:(?:within|out of)(?:\s+(?:the|our|its|a|an|their))?|(?:of|from|in)\s+(?:the|our|its|a|an|their))\s*$",
        costs_text[:m.start()], re.I)
        and not re.search(r"\bat\s*$", costs_text[:m.start()]) and not PLAN_RATE_AFTER.match(costs_text[m.end():])]
    # the parts, then their total (`$1.2K for tags, $2.4K for the page. Total: $3.6K`, `$1.2K + $2.4K = $3.6K`):
    # the total, wherever a colon stands
    if len(spent) > 2 and _close(_amount(spent[-1]), sum(_amount(x) for x in spent[:-1])):
        return spent[-1]
    head = re.search(r":\s", costs_text)
    after = [m for m in spent if head and m.start() > head.start()]
    # a figure labelled the total after the colon (`… for the page. Total: $3.6K`, `…: $3.6K in all`) is the
    # total; a pool's "total" behind a label (`Grant total: $9K. We spend $3.6K.`) reads as one, and is refused
    named = [m for m in after if re.search(r"\btotal\b\s*[:=,-]?\s*(?:of\s+)?$", costs_text[:m.start()], re.I)
             or re.match(r"\s+in all\b", costs_text[m.end():], re.I)]
    if named:
        return equal(named) or named[0]
    # the total stands before its breakdown (`$3.6K of the grant, once: $1.2K for tags, $2.4K for the page`):
    # a part after the first colon that happens to equal the steps' sum is no total
    before = [m for m in spent if head and m.start() < head.start()]
    if before:
        return equal(before) or before[0]
    if after:
        # a label first (`The grant: $9K, of which we spend $3.6K`): the figure a spend word names, else the
        # first, so parts behind a label with no total (`Tags and page: $1.2K and $2.4K`) are refused
        used = [m for m in after if re.search(r"\b(?:spend|spends|spending|use|uses|using|of which)\s*$",
                                              costs_text[:m.start()], re.I)
                or re.match(r"\s+(?:spent|used)\b", costs_text[m.end():], re.I)]
        return (used or after)[0]
    # never a pool the steps happen to equal: `$3.6K of the $9K grant` with steps at $9K says $3.6K
    return equal(spent) or (spent or found or [None])[0]


def plan_problems(text, name, plan_from=None):
    """plan.block and plan.dated for a captain review held to the plan-first template (`plan_first`)."""
    if not plan_first(text, plan_from):
        return []
    sections, order = _sections(body_lines(text))
    if "The plan" not in sections:
        return [("plan.block", f"{name}: no `## The plan`: the review says what to decide and never what is built, "
                               "in what order, by when, or how we will know")]
    out = []
    if "The answer" not in order or order.index("The plan") != order.index("The answer") + 1:
        out.append(("plan.block", f"{name}: `## The plan` does not sit straight after `## The answer`"))
    parts, steps, header = plan_parts(sections["The plan"])
    for p in PLAN_PARTS:
        if p not in parts or not parts[p][1].strip():
            label = "We will know by <date>" if p == "We will know" else p   # the template's label
            out.append(("plan.block", f"{name}: the plan has no `**{label}:**` line"))
    if [h.lower() for h in header or []] != PLAN_HEADER:
        out.append(("plan.block", f"{name}: the plan's steps are a table headed Who does what, Done when, By, Cost"))
        return out
    if not 1 <= len(steps) <= 7:
        out.append(("plan.block", f"{name}: {len(steps)} steps; a plan a reader can hold has one to seven"))
    ref = review_date(text)             # None: review.title's finding; no date to count a day and month from
    last = None
    for r in steps:
        r = (r + [""] * 4)[:4]
        if not r[1]:
            out.append(("plan.dated", f"{name}: step {r[0]!r} has no `Done when`"))
        d = PLAN_BY_DATE.search(r[2])
        if not d:
            out.append(("plan.dated", f"{name}: step {r[0]!r} has no date under `By` ({r[2]!r})"))
        elif ref:
            try:
                at = _when(d, ref)
            except ValueError:
                out.append(("plan.dated", f"{name}: step {r[0]!r} is done by {d.group(0)}, which is no date"))
                at = None
            if at and last and at < last:
                out.append(("plan.dated", f"{name}: step {r[0]!r} is done by {d.group(0)}, before the step above it"))
            last = at or last
        if not PLAN_MONEY.search(r[3]) and r[3].strip().rstrip(".").lower() not in PLAN_FREE and (
                PLAN_VAGUE.search(r[3]) or not (PLAN_NUMBER.search(r[3]) or PLAN_TIME_WORDS.search(r[3]))):
            out.append(("plan.dated", f"{name}: step {r[0]!r} names no cost ({r[3]!r}); write money, time, or `nothing`"))
    rates = []
    sums = _step_money(steps, rates)
    for r in rates:
        out.append(("plan.dated", f"{name}: step {r[0]!r}'s cost names a rate and no amount ({r[3]!r}); "
                                  "write what the step comes to"))
    if len(sums) > 1:
        out.append(("plan.dated", f"{name}: the steps cost in {len(sums)} currencies ({', '.join(sorted(sums))}); "
                                  "one plan adds up in one"))
    currency, total = next(iter(sums.items())) if len(sums) == 1 else (None, sum(sums.values()))
    costs_text = parts.get("It costs", ("", ""))[1]
    costs = _plan_total(costs_text, total, currency)
    # `It costs: nothing.`, `nothing from the grant, and …`, `six Saturdays and a weekend`: no money, stated
    words = costs_text.strip().rstrip(".").lower()
    # a leading free word stands alone, before `of`/`from`/`at all`, or before its reason after a comma, colon,
    # dash, full stop or parenthesis (`nothing; the shelf is donated`, `nothing. The shelf is donated`); `nothing known yet` says the cost is unknown
    lead = bool(re.match(r"(?:nothing|none|free|\$?0)(?:\s*[,;:—–(]|\.\s|\s+-\s|\s+(?:of|from)\b|\s+at all\b|$)", words))
    free = not total and not PLAN_VAGUE.search(costs_text) and (
        words in PLAN_FREE or lead or bool(PLAN_TIME_WORDS.search(costs_text)))
    if "It costs" in parts and not costs and not free and (total or not PLAN_NUMBER.search(costs_text)):
        out.append(("plan.dated", f"{name}: `It costs` names no figure"))
    elif costs and currency and costs.group(1) != currency:
        out.append(("plan.dated", f"{name}: `It costs` says {costs.group(0)}, and the steps cost in {currency}"))
    elif costs and len(sums) < 2 and abs(_amount(costs) - total) > 0.005 * max(_amount(costs), 1):
        out.append(("plan.dated", f"{name}: the steps' money adds up to {_money_text(total)}, and `It costs` says {costs.group(0)}"))
    need = parts.get("We need from you", ("", ""))[1]
    know_label, know_text = parts.get("We will know", ("", ""))
    # the anchors read day-first or ISO only: a month-first or ordinal date there would leave another
    # date as the anchor (`a yes by March 9` answered by the 14 March it also names), so it is refused
    for key, part, said in (("We need from you", "We need from you", need),
                            ("We will know", "We will know by <date>", know_label)):
        odd = PLAN_DATE_ODD.search(said) if key in parts else None
        if odd:
            out.append(("plan.dated", f"{name}: `{part}` writes {odd.group(0).strip()}; write the day first "
                                      "(`9 March`) or an ISO date, as the steps' dates are read"))
    if "We need from you" in parts and not PLAN_DATE.search(need) and not PLAN_DATE_ODD.search(need):
        out.append(("plan.dated", f"{name}: `We need from you` names no date to answer by"))
    if "We will know" in parts and not PLAN_DATE.search(know_label) and not PLAN_DATE_ODD.search(know_label):
        out.append(("plan.dated", f"{name}: `We will know by <date>` names no date"))
    if "We will know" in parts and not PLAN_NUMBER.search(PLAN_DATE_ODD.sub(" ", PLAN_DATE.sub(" ", know_text))):   # a day is no measure
        out.append(("plan.dated", f"{name}: `We will know` names no number to read on that date"))
    return out



# ------------------------------------------------------------------------------------------------
# The plan on the decks (renders-plan S2): its four anchors on screen, and no figure the body lacks
# ------------------------------------------------------------------------------------------------
#
# The number rules compare bare numbers, so `28 March` on a slide passes while the body says `4 April`
# and still holds a 28 somewhere. plan.carried compares whole figures: a date (`14 March`, ISO, or
# `March 14` where it ends its clause) and a money figure (`$3.6K`, read as its amount, so `$3,600` is
# the same figure). A deck of a document with `## The plan` shows the plan's four anchors on screen
# (the total, the first step's date, the date to answer by, the date we will know by), and no slide,
# its notes included, holds a whole date or money figure the document's body does not state. The
# anchors stand as the deck's pins: a plan's deck owes no `*_must_appear` entry (`claims.table`).

# a month-first date only where it ends its clause (`by March 14.`): `February 26 late returns` is a count
PLAN_MONTH_FIRST = re.compile(r"\b(%s) (\d{1,2})(?=\s*(?:[.,;:)!?|]|$|\s+\d{4}\b))" % "|".join(MONTHS), re.M)


def _figure_key(m):
    """A matched date or money figure as what it means: (day, month), an ISO date, or (currency, amount)."""
    if m.re is PLAN_MONEY:
        return (m.group(1), round(_amount(m), 2))
    if m.re is PLAN_MONTH_FIRST or m.re is PLAN_MONTH_FIRST_ANYWHERE:
        return (int(m.group(2)), m.group(1))
    if m.re is PLAN_BY_DATE and m.group(6):
        return (int(m.group(7)), m.group(6))
    if m.group(3):                      # ISO: the same day as `14 March`, which a slide may spell
        month = int(m.group(4))
        return (int(m.group(5)), MONTHS[month - 1]) if 1 <= month <= 12 else m.group(0)
    return (int(m.group(1)), m.group(2))


PLAN_ORDINAL = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)(?: of)? (%s)\b" % "|".join(MONTHS))
# a month written in capitals or lower case, read as written in the calendar's case; `May`/`may` stays as
# written, since in lower case or capitals it is as often the auxiliary (`STEP 4 MAY SLIP`)
MONTH_CASE = re.compile(r"\b(?!May\b)(?:%s)\b" % "|".join(m for m in MONTHS if m != "May"), re.I)
PLAN_MONTH_FIRST_ANYWHERE = re.compile(r"\b(%s) (\d{1,2})\b" % "|".join(MONTHS))


# the owner's feedback marker as keel reads it (keel's FEEDBACK_LEAD_RE and FEEDBACK_HEAD_RE, copied: a module
# loads no peer): the template's line, `Open feedback:`, a bare `Open feedback`, `**Open feedback.**`, a heading
_FB = r"open feedback(?: goes below this line)?"
FEEDBACK_LEAD = re.compile(r"^(?:(\*\*|__|\*|_)%s[.:]?\1[.:]?(?:\s|$)|%s(?:[.:]?\s*$|:\s))" % (_FB, _FB), re.I)
FEEDBACK_HEAD = re.compile(r"^ {0,3}#{1,6}\s+(?:\d+(?:\.\d+)*\.?\s+)?[*_]*open feedback\b", re.I)


def plan_figures(text, loose=False):
    """{meaning: as written} of every whole date and money figure in a text: `$40` is not found in
    `$400`, nor `2 April` in `12 April`. LOOSE reads the body, the side that states: a line break is a
    space (Markdown wraps), and a month-first date counts anywhere (`by March 12 at the hall`)."""
    # a tag is dropped, not spaced (`<b>21</b> March`), and a run of spaces is one: a date split by
    # either is still that date
    text = re.sub(r"<br\s*/?>", " ", text, flags=re.I)
    text = re.sub(r"[ \t\n]+" if loose else r"[ \t]+", " ", html.unescape(TAG.sub("", text)).replace(NBSP, " "))
    text = MONTH_CASE.sub(lambda m: m.group(0).capitalize(), text)
    found = {}
    for pattern in (PLAN_DATE, PLAN_MONTH_FIRST_ANYWHERE if loose else PLAN_MONTH_FIRST, PLAN_MONEY):
        for m in pattern.finditer(text):
            found.setdefault(_figure_key(m), m.group(0).strip())
    # the body may say `the 4th of April`, and the slide's `4 April` is stated; a slide's `29th March` is a date too
    for m in PLAN_ORDINAL.finditer(text):
        found.setdefault((int(m.group(1)), m.group(2)), m.group(0).strip())
    # a range states both its ends: `6–20 June` states 6 June, `$1.3–1.7K` $1.3K (the first end takes the
    # second's scale) and $1.7K
    for m in PLAN_DATE_RANGE.finditer(text):
        found.setdefault((int(m.group(1)), m.group(3)), f"{m.group(1)} {m.group(3)}")
    for m in PLAN_MONEY_RANGE.finditer(text):
        scale = PLAN_SCALE.get(m.group(4).strip().lower(), 1)
        for end in (m.group(2), m.group(3)):
            amount = float(end.replace(",", "")) * scale
            found.setdefault((m.group(1), round(amount, 2)), f"{m.group(1)}{end}{m.group(4)}")
    return found


def _answer_by(need, ref):
    """The date to answer by: the earliest date the need names (the yes comes before the work it asks
    for: `two of you on 14 March, and a yes by 9 March` answers by 9 March). With no review date to count a
    day and month from (a document that is no review), they count from an ISO date the need names, else
    from its first date. A date before the review is what the need refers to, never when to answer (`a yes
    by 9 March on the grant awarded 2 February` answers by 9 March), unless the need names no other."""
    found = list(PLAN_DATE.finditer(need))
    if len(found) < 2:
        return found[0] if found else None
    review = ref
    if not ref:
        iso = [m for m in found if m.group(3)]
        try:
            ref = (_when(iso[0], None) if iso
                   else datetime.date(2000, MONTHS.index(found[0].group(2)) + 1, int(found[0].group(1))))
        except ValueError:
            return found[0]
    dated = []
    for m in found:
        try:
            dated.append((_when(m, ref), m))
        except ValueError:
            pass
    dated = [d for d in dated if review and d[0] >= review] or dated
    return min(dated, key=lambda d: d[0])[1] if dated else found[0]


def plan_anchors(text):
    """[(what, meaning, as written)] of a document's plan: the total, the first step's date, the date
    to answer by, the date we will know by; [] when it holds no `## The plan`. An anchor the plan does
    not state is left out: plan.dated names it."""
    sections, _ = _sections(body_lines(text))
    if "The plan" not in sections:
        return []
    parts, steps, header = plan_parts(sections["The plan"])
    if [h.lower() for h in header or []] != PLAN_HEADER:
        steps = []                      # another table is no steps: a phase or budget table states no step
    sums = _step_money(steps)
    currency, total = next(iter(sums.items())) if len(sums) == 1 else (None, sum(sums.values()))
    # the total only where the steps carry money: with none, `It costs` has no sum to name (plan.dated says so)
    found = [("the total", _plan_total(parts.get("It costs", ("", ""))[1], total, currency) if sums else None),
             ("the first step's date", PLAN_BY_DATE.search((steps[0] + [""] * 3)[2]) if steps else None),
             ("the date to answer by", _answer_by(parts.get("We need from you", ("", ""))[1], review_date(text))),
             ("the date we will know by", PLAN_DATE.search(parts.get("We will know", ("", ""))[0]))]
    return [(what, _figure_key(m), m.group(0).strip()) for what, m in found if m]


def _screen(s, kind):
    """What a slide shows, an entry a line: its title and statements, and on the commodore its detail, link texts, key
    and what its visual says."""
    def listed(key):                    # a malformed slide is the builder's refusal, never a crash here
        v = s.get(key)
        return v if isinstance(v, list) else []
    shown = [s.get("headline", "")] + listed("statements")
    if kind == "commodore":
        shown += listed("detail") + [x.get("text", "") for x in listed("links") if isinstance(x, dict)]
        shown += [s.get("key"), *visual_text(s.get("visual"))]
    return [t for t in shown if isinstance(t, str)]


def _figures_shown(entries):
    """plan_figures of a slide's entries, each read by itself: a sum or a range that ends one takes nothing from the
    next, and a month-first date that ends a title (`by March 9`) still ends its clause."""
    return {k: written for t in reversed(entries) for k, written in plan_figures(t).items()}


def _whole_sums(entries, cards, body):
    """ENTRIES with a value read with the unit the label after it in its card opens with (`$730` over `million raised`),
    where BODY states that sum: the slide shows it, and no sum of $730."""
    for value, label in ((a, b) for card in cards for a, b in zip(card, card[1:])):
        whole = _as_one(_label(value), (_label(label).split() or [""])[0])
        alone, both = plan_figures(value), plan_figures(whole)
        sums = {k for k in both if k not in alone}
        # what the value loses by the joining is money too: a date before a cost (`March 21`, `$5K`) stays a date
        lost = {k for k in alone if k not in both}
        if sums and all(isinstance(k[0], str) for k in sums | lost) and sums <= set(body) and value in entries:
            entries[entries.index(value)] = whole
    return entries


# the wide gaps that stand inside one figure: a day padded to two places, a sum's sign or its unit in a column of its own
ONE_FIGURE = re.compile(r"(?<=[A-Za-z])  (?=\d\b)|(?<=[$€£]) +(?=\d)|(?<=\d) +(?=(?i:thousand|million|billion|bn)\b)")


def _drawn(md, v):
    """A screen's lines, typed or recorded, as plan_figures must read them: escaped, since `<due 9 April>` and a recording's
    `&pound;` are drawn as they read, and each column by itself, since `February   26` is a month and a count. A gap
    inside one figure parts nothing (`April  9`, `$    140`, `$250  million`). None for lines that do not draw."""
    try:
        lines = [x.replace(NBSP, " ") for x in screen_lines(md, v)]
    except ValueError:
        return []
    return [html.escape(p, quote=False) for x in lines for p in re.split(" {2,}", ONE_FIGURE.sub(" ", x))]


def _recording(md, v):
    """What a recorded screen or a figure shows, which its fence does not hold; none for another visual. One that does not
    draw is commodore.figure's."""
    if md is None or not _file_of(v):
        return []
    return figure_labels(md, v) if v["kind"] == "figure" else _drawn(md, v)


def plan_carried(text, name, slides, kinds, deck_fence="deck", md=None):
    """plan.carried for a document's deck fence: SLIDES as parsed, KINDS the decks it builds. The body
    is read as the number rule reads it (document_body): only the deck fence is blanked, so a figure
    stated in another fence (a quoted budget line) is stated; an HTML comment, which no reader sees,
    states nothing. MD, the document's path, finds the files its visuals show."""
    anchors = plan_anchors(text)
    if not anchors:
        return []
    slides = [x for x in slides if isinstance(x, dict) and isinstance(x.get("id"), str)]
    lines = text.split("\n")
    for a, b, info in fences(lines):
        if info == deck_fence:
            lines[a:b + 1] = [""] * (b + 1 - a)
    # the cut and the comments as body_lines reads them: an `Open feedback` line inside another fence is
    # no cut, and a comment, which no reader sees, states nothing; other fences' text stays stated
    shown = {n for n, _ in body_lines(text)}
    fenced = {i + 1 for a, b, _ in fences(text.split("\n")) for i in range(a, b + 1)}
    stated = []
    # the marker after the last D-item, as keel's feedback_section reads it: a marker-shaped prose line above
    # the decisions is no cut. A paraphrased lead (`Open feedback (…) goes below.`) after the last D-item is pitch's
    # own addition, which keel reads as no marker; with no D-item it is prose
    last_d = max((n for n, raw in body_lines(text) if D_ITEM.match(raw)), default=0)
    for n, raw in enumerate(lines, 1):
        if n not in shown and n not in fenced:
            continue                    # an HTML comment's line
        if n in shown and n >= last_d and (FEEDBACK_LEAD.match(raw) or FEEDBACK_HEAD.match(raw)
                                           or (last_d and re.match(r"Open feedback\b.*\bbelow\b", raw))):
            break                       # the owner's feedback below it states nothing of the plan; a wrapped
                                        # line that merely opens with the words (`Open feedback folder …`) is prose
        stated.append(raw)
    body = plan_figures("\n".join(stated), loose=True)
    out = []
    for kind in kinds:
        deck = slides if kind == "commodore" else [x for x in slides if x.get("admiral") is not False]
        shown = _figures_shown([t for x in deck for t in _screen(x, kind)])
        for what, key, written in anchors:
            if key not in shown:
                out.append(("plan.carried", f"{name}: the {kind} deck never shows {what}, {written}, on screen; "
                                            "a deck of a plan carries its total and its three dates"))
        for x in deck:
            note = x.get("note") if isinstance(x.get("note"), str) else ""
            v = x.get("visual") if kind == "commodore" else None     # an alt or a file shows no anchor, yet states no other date
            alt = v["alt"] if isinstance(v, dict) and isinstance(v.get("alt"), str) else ""
            drawn = _recording(md, v)
            cards = [drawn] if _file_of(v) and v["kind"] == "figure" else visual_cards(v)
            said = _figures_shown([*_whole_sums(_screen(x, kind) + drawn, cards, body), note, alt])
            for key in sorted(set(said) - set(body), key=str):
                out.append(("plan.carried", f"{name}: the {kind} deck's slide `{x['id']}` holds {said[key]}, which "
                                            "the document's body does not state"))
    return out

def _d_list(lines):
    """Each D-item's block runs to the next item or the open-feedback line."""
    items, cur = [], None
    for n, raw in lines:
        m = D_ITEM.match(raw)
        if m:
            cur = (m.group("id"), n, [])
            items.append(cur)
        elif raw.startswith("Open feedback"):
            cur = None
        elif cur is not None:
            cur[2].append(raw)
    if not items:
        return ["no D-item (`- **D1 — …**`): a captain review asks the captain something"]
    out, seen = [], set()
    for did, n, body in items:
        if did in seen:
            out.append(f"{did} (line {n}): the id is used twice")
        seen.add(did)
        rev = [b for b in body if re.match(r"^\s*Reversible:", b)]
        if len(rev) != 1:
            out.append(f"{did} (line {n}): {len(rev)} `Reversible:` lines, want one")
        elif not re.match(r"^\s*Reversible:\s*(yes|no)\b", rev[0]):
            out.append(f"{did} (line {n}): `Reversible:` is yes or no")
        for marker in ("➤ Recommended:", "➤ Answer:"):
            k = sum(1 for b in body if b.strip().startswith(marker))
            if k != 1:
                out.append(f"{did} (line {n}): {k} `{marker}` lines, want one")
    return out


def published_links(md, cfg):
    """(render label, path, url or None, recorded) for each render of a document: the URL its sidecar
    holds, and whether the sidecar records that kind of render at all (a folder deck that is not the
    admiral, and the older single-file deck, are not published by the skill, so it has no key)."""
    sidecar = md.with_name(md.stem + cfg.naming["sidecar_suffix"])
    try:
        published = json.loads(sidecar.read_text(encoding="utf-8")).get("published") or {}
    except (OSError, ValueError, AttributeError):
        published = {}
    keys = {"admiral": "admiral_deck", "commodore": "commodore_deck", "memo": "memo"}
    labels = {"memo": "memo", "admiral": "admiral deck", "commodore": "commodore deck", "folder": "deck",
              "single": "single deck"}
    out = []
    # The memo first, as the skill publishes it; a deck by its folder, which is what a person names.
    for _, path, kind in sorted(renders(md.parent, cfg, md.stem), key=lambda r: list(labels).index(r[2])):
        entry = published.get(keys.get(kind, ""))
        url = entry.get("url") if isinstance(entry, dict) and _https(entry.get("url")) else None
        out.append((labels[kind], path.parent if kind in DECK_KINDS else path, url, kind in keys))
    return out
