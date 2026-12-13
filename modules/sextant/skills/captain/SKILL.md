---
name: captain
description: Write a captain review — one document for the person who decides (a founder, an owner, a client's executive), in plain words, the plan first (what we build, who does each step by when, what it costs, what we need from them, how we will know, what happens if it fails), then where things stand, why not another way and a D-list — then render it for them with /pitch, the page and the deck from that one text. Use for "a captain review of <topic>", "an executive review for <client>", "brief the founders on <topic>", or "turn this into something they can decide from".
argument-hint: <topic | document.md> [--for <reader>]
effort: high
allowed-tools: Bash(pitch:*), Bash(*sextant/*bin/pitch *), Bash(realpath *)
---

Captain review: $ARGUMENTS

If this project has its own `/captain` (`.claude/skills/captain` or `.claude/commands/captain.md`),
run that instead and stop here: the project's version wins.

A **captain review** is a document for the person who decides: the captain, in Regatta's words;
"executive review" in a client's. It is written first, in the template beside this file
([TEMPLATE.md](TEMPLATE.md)), and only then rendered, by `/pitch`, as the captain page and the
admiral deck. The tool is `pitch` (on the Bash PATH while the sextant plugin is enabled; where
this skill is linked in by hand, `<module>/bin/pitch` by its absolute path, bare, with no `python3`,
`~`, `..`, `cd` or `$(…)` before it, `<module>` printed first, in a call of its own, by
`realpath "<base directory>/../.."` (before macOS 13, `(cd -P "<base directory>/../.." && pwd)`), as
`/pitch` says; no `bin/pitch` there means the skill was copied, not linked: stop and say so):
`pitch review <document.md>`
holds the document to the template before any render exists, and `pitch check` holds the same
rules once there are renders.

**The writing rule.** Every term is replaced by ordinary words or explained in the same sentence. The
test for a line: could the person who does step 1 start from it tomorrow? That is a judgement, not a
lint: `pitch review` holds the shape, never the words; the fact-check pass and you hold the words.

**The plan first** (the owner, 2026-11-19). Every new review puts `## The plan` straight after the
answer, in seven parts: `We build`, a steps table (Who does what, Done when, By, Cost; one to seven
rows, each with a calendar date and a cost in money, time or `nothing`, the dates never going back),
`It costs` (the steps' money added up), `We need from you` (with a date), `We will know by <date>`
(with a number), `If it fails` and `Not in this plan`. Then `Where things stand`, `Why not another way`
(a bullet per other way with what it costs; a real choice among them is a D-item) and `Decisions`.
What is not known yet is planned as one capped step that finds it out. `plan.block` and `plan.dated`
hold the parts, the dates and the sums; a review dated before the cutover (`review.plan_from`) keeps
the older template's options and best three.

## 1. The document

- **A topic:** spawn the `architect` agent to write the document in the template: one file, in the
  project's `proposals/` if it has one, else `docs/`, named `<topic-slug>-<yyyy-mm-dd>.md`. Tell it:
  the reader (`--for`, else the project's owner as its `AGENTS.md` names them), the topic, "a captain
  review: the template at <this skill's base>/TEMPLATE.md, its headings word for word, the title
  ending `(captain review, <date>)`", the plan first and the writing rule above, and that every number
  carries where it came from. Where the reader is a client's (`--for` names someone outside the project's own team),
  the title's kind is `executive review`: that is the name on the deck's cover.
- **A document:** read it as it is. If it is not yet in the template's shape, rewrite it into the
  template in place, keeping every number and every claim, the plan first; say so in one line.
- Each D-item carries its trade-offs table under the options, a row per option with when its outcome shows
  (the template; the shape is wharf's `agents/architect.md`, which `keel lint` reads).
- `pitch review <document.md>` until clean.

## 2. The fact-check

Spawn `reviewer-high` (else `reviewer`) on the document alone, told to verify and never to edit:
every number against where it came from, every claim about a product, a person or a date against its
ground truth, and one pass for the writing rule (a term the captain would have to look up). Apply the
fixes to the document, then `pitch review` again. Every render inherits the document's errors, so
this is the only fact-check.

## 3. The renders

Run `/pitch <document.md> all`. On a plan-first review its deck fence walks the plan, about seven
slides, each with one role (renders-plan S2):

| Slide | Its role | From the review |
| --- | --- | --- |
| the cover | the answer: what we build, by when, for how much | `The answer` |
| the steps, one to three slides | who does what by when, each step's date on screen; the captain's own decision is a step's note | the steps table |
| the cost | the total and what it buys | `It costs` |
| the need | what we need from the captain, and the date to answer by | `We need from you` |
| the test | the date we will know by and the number read on it | `We will know by <date>` |
| the other ways | one slide, each other way with its cost | `Why not another way` |
| the ask | the decision and its date; the sent deck's last slide links the captain page | `Decisions` |

`If it fails` and `Not in this plan` go in the notes, where the speaker says them. Titles are the
plan's sentences (`Steps 1 and 2 ship by 14 March`, `The board decides by 9 March`), each with its
subject: a title that opens with a verb and no `the` after it reads as a label. The four anchors,
the total, the first step's date, the date to answer by and the date we will know by, stand on screen
in both decks, and no slide holds a date or money figure the body lacks (`plan.carried`). The commodore,
for a reader who asks for something short, is the same slides with their detail layer, re-cut to the
plan by hand, never the options argued (D2-C). A review in the older template keeps its old order: the
answer on the cover, the decisions as the last slide.

The fence sits after the decisions, behind a `---` rule and above the open-feedback line, as the
template has it, so the answer form never shows the slides as feedback. If the project has its own
test of the renders, run it.

## 4. The hand-over

- Commit the document, the renders and the sidecar together.
- Hand the document over the way the project hands over documents to answer (where it uses keel,
  `keel line <document.md>`), and beside it the line `pitch renders <document.md> --links` prints.
  Once: "the page and the deck are private until shared from their Share menu".
- When the captain answers, a pick that changes the text (an option dropped, a number corrected) goes
  into the document first; then `/pitch` renders it again, to the same links, and `pitch check`.
