"""evolve_people — who a scope's committed text says it waits on, and for how long (Evolve's lens 7).

Read-only, and no model is called: it reads the Markdown at each member repo's HEAD (never a working copy) and the
names in `helm/people`. An *item* is a list item, a paragraph, a table row or a heading. It is a wait when it says so of
a named person: "waits on Sam", "waiting for Sam", "awaiting Sam", "blocked by Sam", "owed by Sam", "Sam still owes", the
markers `Waiting-On: Sam` and `Owed-By: Sam`, or helm's `@Sam` in a TODO.md for a name on the list.

A name on the list counts however it is written. Any other counts by its shape, a capitalised word that is no day,
month or common tool, and is reported as `listed: false`: a guess the reader of the report settles.

The date is the one right after the name, else a `since <date>` that leads up to the verb, else the one in the words' own
clause, else one in the bracket the wait stands in, else the item's nearest, else the item above it's.
A date still ahead, or said to be due, or expected then, is a deadline and no start. The report prints the date beside the age, so a wrong pick can be seen.

What it does not read. These are patterns over set phrasings, no reader of English, and more patterns do not settle prose:
- a wait in words the list above lacks, or with other words between its verb and the name than a `since` or `asked` date,
  is neither listed nor counted; nor is "the wait since <date> on Sam" for a name not on the list;
- of several dates the start may be the wrong one: only the common words for a chase, a deadline or another thing's date
  are known, and only close to the date;
- a paragraph or a `status:` that closes an item leaves the item's earlier paragraphs and sub-items as they were;
- a tick that opens an item, or a done word with its date in one sentence after the wait, closes the item and what hangs under
  it, whatever else it says ("Landed 2026-12-10 for Sam to try");
- a tick is ✅, ☑ or ✔ alone, and a phrase wrapped onto a deeply indented line may be read as two.
Where a wait it did read may or may not be over, it errs towards listing it: a listed line prints its own words and its
place, and the pass opens it before it cites it. A phrasing none of our files holds is no reason for one more pattern."""
import datetime as dt
import os
import re
import subprocess

GIT_TIMEOUT = 60
MAX_BYTES = 2 * 1024 * 1024      # a larger Markdown file is data; it is reported as unread, never as no wait
MAX_ITEM = 100000                # characters, some seconds of waits at worst: reading an item takes the square of its length
MAX_HEAD = 1000                  # a longer heading is a line of text: it closes no section
MAX_WAITS = 200                  # of one item; one that tells more is a log, read so far and reported as unread
SKIP_NAMES = {"changelog.md"}
# the pass's own output, lens 8's notes, briefs, instructions, and what is kept as history: none holds an open item
SKIP_DIRS = {"dreams", "evolve", "meetings", "handoff", "memory", "rules", "record", "records", "archive", "node_modules", "vendor"}

NOT_PEOPLE = set("""
monday tuesday wednesday thursday friday saturday sunday january february march april may june july august september
october november december black christmas easter apple google amazon microsoft claude codex gemini anthropic openai
chrome safari firefox docker podman linux ubuntu windows python node git actions dispatch tailscale slack telegram
whatsapp discord gmail outlook cloudflare mac return enter go landing trust drive
screen approval approve step steps phase stage wave round part option section
the this that these those it its he she they we you i a an all any both each every one two three no none nothing
what which who when where why how if not and or but so then there here some another only
nobody everyone everybody someone somebody anyone anybody""".split())

NAME = r"[^\W\d_](?:[^\W\d_]|-(?=[^\W\d_])|['’](?=[A-Z]))+"   # Sam, Anne-Marie, O'Brien; "Sam's" ends at Sam
MID = r"(?:,?\s+\(?(?:since|asked)\s+[*_]*\d{4}-\d{2}-\d{2}(?:T\d\d:\d\d[\d:.]*(?:Z|[+-]\d\d:?\d\d)?)?[*_]*\)?,?)?"   # "waiting since 2026-12-01 on Sam"
VERB = (r"(?i:\b(?:waits|waiting|wait)" + MID + r"(?:\s*,)?\s+(?:only\s+|just\s+|still\s+)?(?:on|for)"
        r"|\b(?:has|have)\s+(?:(?!not\b|never\b)\w+\s+)?waited" + MID + r"\s+(?:on|for)|\bawait(?:s|ing)?|\bblocked" + MID + r"\s+(?:on|by)|\bowed" + MID + r"\s+(?:by|from)"
        r"|\b(?:waiting-on|owed-by)[*_]*\s*:)")
# "none waits on", "never waiting for": no wait is said to stand; "is not paid and waits on" is another verb's negation
JOIN = r"(?:\s+(?!(?:and|but|so|or|while|because|as|since)\b)\w+){0,2}\s*$"
DENIED = re.compile(r"(?i:(?:\b(?:none|not|never|nothing|nobody|neither|without|stop|stops|stopped|no\s+longer)|n['’]t)" + JOIN
                    + r"|\bno" + JOIN.replace("(?:and|", "(?:yet|and|") + ")")
# another field's value on the line above: its "not started" or "none" is no word on this wait
FIELD = re.compile(r"(?:^|\n)[\s*_]*[A-Z][\w -]{0,24}[*_]*:[*_]*(?:[ \t]+[\w-]+){1,2}[ \t]*\n\s*$")
WAS = re.compile(r"(?i:\b(?:was|were|had\s+been)\s+(?:(?:still|only|just|also|long|then|\w+ly)\s+)?)$")   # told as past: it stands no more
NOT_STATE = re.compile(r"(?i:(?:^|[.:;,(—–-]|\b(?:to|must|will|can|could|should|would|may|might|and|or|then|please))\s*[*_]*)$")

NOT_STATE_TODO = re.compile(r"(?i:(?:[.,]|\b(?:to|must|will|can|could|should|would|may|might|and|or|then|please))\s*[*_]*)$")   # past a title's dash or in its "(" it is the item's state
PLURAL = re.compile(r"(?i:(?:^|[.:;!?(]\s)(?!(?:[^.;!?]*\b)?(?:what|when|once|if|until|where)\b)[^.;!?]*\b(?:are|were|have)\b[^.;!?]*\band\s+[*_]*)$")   # "the two are built and wait for Sam"
NOUN = {"wait": re.compile(r"(?i:\b(?:the|an?|this|no|every|its|our|their|long|short)\s+)$"),   # "the wait for Sam is over"
        "waits": re.compile(r"(?i:\b(?:the|its|our|their)\s+)$")}
IDS = r"(?:(?:PR\s+)?#?(?!\d{4}-)[A-Za-z]{0,8}\d[\w-]{0,12}(?:\s*,\s*(?=#?[A-Z]{0,8}\d)|(?:\s*,)?\s+(?:and|or|&)\s+|\s?[/+]\s?)(?:(?:on|for|by)\s+)?){1,4}"   # "S4 and Sam"


class Names:
    """The wait patterns for one list of names: a name on it is tried first and whole (`Mary Ann`), then any by its shape."""

    def __init__(self, names):
        self.by_key = {self.key(n): n for n in names}
        listed = "|".join(r"\s+".join(map(re.escape, n.split())) for n in sorted(self.by_key, key=len, reverse=True))
        name = r"(?:(?i:%s)(?![\w-])|%s)" % (listed, NAME) if listed else NAME
        title = r"(?:Dr|Mr|Mrs|Ms|Prof)\.?\s+"   # no part of the name, unless the list has it so
        title = r"(?:(?=(?i:%s)(?![\w-]))|(?:%s)?)" % (listed, title) if listed else "(?:%s)?" % title
        one = r"(?:\[{1,2})?@?%s(%s)(?:\]{1,2})?" % (title, name)
        self.after = re.compile(VERB + r"(?:[\s*_]*:)?[\s*_]+(?:[a-z]+ing\s+|both\s+|either\s+)?(?P<ids>" + IDS + ")?" + one)
        self.owes = re.compile(r"(?<![\w-])@?(?<![\w-])(%s)[\]*_]*\s+(?:still\s+|also\s+)?owes\b"
                               r"(?!\s+(?:(?:us|me|them|you|him|her)\s+)?(?:nothing|no)\b)" % name)
        self.one = re.compile(one)
        self.tag = re.compile(r"(?<![\w.@])@(%s)" % name)

    @staticmethod
    def key(word):
        return " ".join(word.split()).casefold()

    def person(self, word):
        """(name, on the list) for a word that names a person, else None."""
        low = self.key(word)
        if low in self.by_key:
            return self.by_key[low], True
        if not word[0].isupper() or low in NOT_PEOPLE or any(p[1:] != p[1:].lower() for p in re.split("[-'’]", word)):
            return None                       # S3, CI and GitHub are no people
        return word, False

    def rest(self, text, end, verb=""):
        """[(start, end, name)] after the first of a list: `Sam, Rita and Kofi`, `Sam (2026-12-01) and on Rita`. VERB: the
        words before the first name, whose `on`, `for` or `by` a later name may repeat. A name that opens a clause of its own
        ends the list (`Sam, and Rita builds it`), and so do words of the first one's own (`Sam for the key and Rita`). One
        past a date, a bracket, a possessive or `, and`, or after another preposition, is taken only where a date or the end
        follows it; one after a bare comma, where it is on the list too or an `and` closes the run."""
        out, loose, own = [], [], PREP.search(verb)
        own = own and own.group().casefold()
        while True:
            gap = GAP.match(text, end)
            sep = SEP.match(text, gap.end())
            m = self.one.match(text, sep.end()) if sep else None
            if not m or STARTS.match(text, m.end()):
                return out
            joined, prep = sep.group(1) or sep.group(2), (sep.group(3) or "").strip().casefold()
            comma, dated = sep.group(1) and "," in sep.group(), OWN_DATE.match(text, m.end())
            if prep and not ((dated and joined) or (prep == own and (joined or dated or not gap.group(1)))):
                return out
            strict = comma or not joined or re.search(ISO, gap.group())   # past a plain `and` and a thing or a bracket, more may end it
            if not prep and (gap.group(1) or (comma and not (out or loose))) and not (dated or (END if strict else SOFT_END).match(text, m.end())):
                return out
            name = (m.start(), m.end(), m.group(1))
            if joined:
                out, loose = out + loose + [name], []
            elif prep or self.key(name[2]) in self.by_key:
                out.append(name)
            else:
                loose.append(name)
            end = m.end()


QUICK = re.compile(r"(?i:\b(?:a?wait(?:s|ing|ed)?\b|blocked\b|owed\b|owes\b))")   # text without one of these says no wait

CLOCK = r"(?:T\d\d:\d\d[\d:.]*(?:Z|[+-]\d\d:?\d\d)?)?"
ISO = r"\d{4}-\d{2}-\d{2}" + CLOCK
DATE = re.compile(r"(?<![^\W_])(?<![/.-])(?<!\w_)(\d{4}-\d{2}-\d{2})%s(?![^\W_]|_\w|/|-\w|\.\w)" % CLOCK)   # `_2026-12-01_`, never a_2026-12-01_b
THING = r"['’]s(?:\s+(?!(?:and|or|on|for|since)\b)[\w-]+){0,2}"   # what a person's own thing is: "'s signed quote"
SURNAME = r"(?:\s+[A-Z][a-z][\w'’-]*)?"
GAP = re.compile(SURNAME + r"[*_]*((?:%s)?[\s*_]*(?:since[\s*_`]+%s|(?:,\s*)?%s(?!\d)|\([^()]{0,80}\))|%s)?[*_]*"   # between two names of a list
                 % (THING, ISO, ISO, THING))
SEP = re.compile(r"(?:(?:\s*,)?\s+(and|or|&)\s+(?:also\s+)?|\s*([/+])\s*|\s*,\s*)((?:on|for|by|from)\s+)?[*_]*")
PREP = re.compile(r"(?i:\b(?:on|for|by|from)\b)")
OWN_DATE = re.compile(SURNAME + r"[*_]*(?:%s)?[*_]*(?:\s*,)?\s*(?:(?:\([^()]{0,80}\)\s*)?since\s|(?:\((?:[^()]{0,60}\s)?)?[*_]*%s)" % (THING, ISO))
SINCE_NEXT = re.compile(SURNAME + r"[*_]*(?:%s)?[*_]*,?\s*\(?since[\s*_`]+%s" % (THING, ISO))
END = re.compile(SURNAME + r"[*_]*(?:%s)?[*_]*\s*(?:[.;!?](?=\s|$)|$)" % THING)
SOFT_END = re.compile(SURNAME + r"[*_]*(?:%s)?[*_]*\s*(?:\([^()]{0,80}\)\s*)?(?:[.,:;!?(—–]|-\s|(?:for|to|about)\s|$)" % THING)
STARTS = re.compile(r"\s+(?:(?:is|was|has|had|will|can|may|must|should|would|then)\b|(?!(?:this|as|us|always|plus|perhaps)\b)[a-z]+(?<!s)s\b)")   # it builds
SINCE = re.compile(r"(?i:\bsince)[\s*_`]+$")
RIGHT_AFTER = re.compile(r"[\s*_`\](]*(?:since[\s*_`]+)?")   # between a name and the date that is its own
OPENS = re.compile(r"(?i:[\s*_]*since[\s*_`]+)")
CLAUSE = re.compile(r"[.;!?](?=\s)|" + QUICK.pattern)
DAY = r"(?:(?:mon|tue|wed|thu|fri|sat|sun|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?,?\s+)?"
DEADLINE = re.compile(r"(?i:\b(?:(?:due|deadline|eta|expected|expires|promised|(?:next|re)[\s-]{0,40}check|review\s+date|check(?:ing)?\s+back"
                      r"|no\s+later\s+than|target|scheduled|(?:is|are|be)\s+back)(?:\s+(?:on|date|is|was|for|by|at|in|back|the|about|around)\b){0,3}"
                      r"\s*:?[\s*_`(~]*|(?:by|until|till|before|reminder|review\s*:)\s*:?[\s*_`]*)" + DAY + ")$")
CHASE = r"(?:(?:asked\s+)?again|re-?asked|last\s+asked|chased|reminded|pinged|nudged|follow[\s-]{0,40}up)"   # a wait does not start anew at it
CHASED = re.compile(r"(?i:\b%s(?:\s+(?:on|again|him|her|them|once|twice))*\s*[:,]?[\s*_`(]*%s)$" % (CHASE, DAY))
AND_ALSO = re.compile(r"\s{0,9}(?:,|,?\s{0,9}(?:and|&|/|then))\s{0,9}(?:then\s{1,9})?(?:on\s{1,9})?")   # "chased 2026-12-10, 2026-12-20"
ASKED = re.compile(r"(?i:[\s*_`]{0,9}(?:first\s+)?(?:asked|sent)\b)")
CHASING = re.compile(r"(?i:[\s*_`:—–-]*\b%s\b)" % CHASE)
ASIDE = re.compile(r"(?i:\([^()]*\b(?:is|are|was|were)\b[^()]*\bsince[\s*_`]+)$")   # "(the certificates are on since …)": another thing's date
CODE = re.compile(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)", re.S)
STRUCK = re.compile(r"~~.+?~~", re.S)
LINK = re.compile(r"\]\([^)\n]*\)|https?://\S+")
COMMENT = re.compile(r"<!--[^\n]*?-->")

FENCE = re.compile(r"^\s*(?:(?:[-*+]|\d+[.)])\s+)?(`{3,}|~{3,})(.*)$")
QUOTE = re.compile(r"^(\s*)(?:>\s?)+")
HEAD = re.compile(r"^\s{0,3}(#{1,6})\s+(.*)$")
BULLET = re.compile(r"^(\s*(?:[-*+]|\d+[.)])\s+)(.*)$")
OVER = r"(?:done|closed|landed|shipped|dropped|resolved|superseded|cancelled|canceled|completed|killed|retired|archived?|finished|settled)"
OVER_WORD = OVER.replace("archived?", "archived")   # an item's own: one titled "Archive" is open
OVER_ALL = OVER[:-1] + "|built|measured|complete)"   # a doc's or a section's word; "**Built**, waits on Sam" is an open item
NUMBER = r"(?:(?:\d+(?:\.\d+)+[.)]?|\d+[.)]|(?:phase|step|stage|part)\s+\d+\s*[:.—–-]*|[a-z]\d+[a-z]?\s*[:.—–-]*)\s+)?"   # "7. Built", "S3 — done"
HEAD_LAST = re.compile(r"(?i:^(?!.*[?⏳🚧🔜⬜❌])(?!(?:[^()]|\([^()]*\))*[,;]).*(?:(?:\s[—–-]\s*|:\s*|\()%s(?:\s+%s)?|(?<!\ba )[✅☑✔])[\s*_.!)]*$)" % (OVER, ISO))   # not "The road — measured"
OVER_HEAD = re.compile(r"(?i:^(?!.*\?)[\W_]*" + NUMBER + r"[\W_]*%s(?:[\W_]*$|[\s*_:]*[—–-]*\s*(?:\d{4}-\d{2}|[(\[])))" % OVER_ALL)   # not "Landed — and what is still open"
OVER_ITEM = re.compile(r"^\s*(?:\[[xX]\]|(?:[*_]*\[[\w.-]+\][*_]*\s*)?[*_]*(?:[✅☑✔]|(?i:%s)\b(?=[\s*_]*(?:[:.,;(—–]|\d{4}-\d{2}|$)|[*_]*\s+-\s)))" % OVER_WORD)
# its own `status:`, at a line's start or past a stop, never "PR status: closed"
OVER_STATUS = re.compile(r"(?im:(?:^|[.·|;,(\[—–]|\s-\s|^\s*\[[\w.-]+\])[\s*_`]*status[*_]*:[\s*_`]*(?:(?:[✅☑✔][ *_]*)?(?=%s\b)|[✅☑✔][ *_]*$))" % OVER)
STATUS = re.compile(r"(?i:^[\s*_]*status[*_]*\s*:[\s*_`\"']*(?:[✅☑✔][\s*_]*(?P<tick>$)?)?(?=(?P<word>%s\b)?))" % OVER_ALL)
FINAL = re.compile(r"(?i:(?:superseded|dropped|cancell?ed|killed|retired)\b)")   # whatever else is said, nobody goes on with it
DROPPED = re.compile(FINAL.pattern + "$")   # the same as the last word of an item's own opening, behind its `[id]` too
STAMPED = re.compile(r"\w+[\s*_`]*(?:[(,\s]\s*%s|\s[—–-]|[—–])" % ISO)   # an item's "done 2026-12-10 …", "done — built, not deployed"
# words that say work is left, and what holds such a word and says none is
LEFT = re.compile(r"(?i:\b(?:not\s+(?:yet|(?:(?:been|fully|all)\s+)?(?:\w+ed|built|done|live|sent|run|shown|paid|set|written|proven))|except|but|open|in\s+(?:review|progress)|next(?=\s*(?:[:,;)]|\.(?!\w)|$))|to\s+(?:come|go)|follow-ups?|waits?|waiting|awaiting"
                  r"|blocked|remain(?:s|ing)?|left(?!\s+out\b)|owed|owes|pending)\b)")
NONE_LEFT = re.compile(r"(?i:\b(?:no|none|nothing|nobody|never)\b(?:\s+(?!(?:and|but|so|or)\b)[\w-]+){0,2}?\s+(?:open|left|pending|remain(?:s|ing)?"
                       r"|wait(?:s|ing)?|awaiting|blocked|owed|owes)\b|\bno\s+longer\s+\w+|\bnot\s+(?:needed|wanted|required|used)\b"
                       r"|\b(?:was|were|been)\s+(?:\w+\s+)?(?:open|left|pending|waiting|awaiting|blocked|owed)\b)")
# past the status's own line, only words that can mean nothing else; and where the next `Key:` line ends it
LEFT_LATER = re.compile(r"(?i:\bleft\s*:|\bstill\s+(?:open|to\s+\w+|owed)\b|\b(?:waits|waiting|awaiting|owes)\b|\bblocked\s+(?:on|by)\b"
                        r"|\bowed\s+(?:by|from)\b"
                        r"|\bnot\s+(?:(?:been|fully|yet)\s+)?(?:yet|deployed|built|done|live|landed|shipped|merged|pushed|sent|wired|tested|installed|released|published)\b)")
KEY_LINE = re.compile(r"\n[\s*_]*(?!(?i:left|still|open|wait|await|blocked|owed))[A-Z][\w -]{0,24}[*_]*:")
MODAL = re.compile(r"(?i:\b(?:should|could|would|must|might|may)\s+)$")
NEXT_KEY = re.compile(r"[ A-Za-z-]{0,24}[*_]*:")
BEEN = re.compile(r"(?i:\bbeen\s+(?:\w+\s+)?)$")
# where what an item says of itself as done ends: past a dash only for another subject ("Done - waits on Sam" is one breath)
STOP = re.compile(r"[.!?;][*_]*\s|,?\s+(?:but|except)\b|\s[—–-]\s+(?!\W{0,8}(?:(?:it|still|now|only)\s+)*(?i:a?wait|blocked|owed))")
# an item's last word on itself: at a sentence's or a line's start, or in the wait's own sentence past a comma, a dash or a "("
DONE_LAST = re.compile(r"(?P<stop>[.;!?]\s+|\n\s*(?=[*_]*[A-Z✅☑✔]))?(?(stop)|(?:,\s*|\s[—–-]\s*|(?P<box>\()|(?=\s[*_]*[✅☑✔])\s|(?P<next>:\s*|\s?(?:→|->)\s*|\s(?=[*_[]|[A-Z]{4}))))\[?[*_]*(?:[✅☑✔]|(?i:%s)\b)[*_]*\s*:?\s*"
                       r"(?:(?:on\s+)?(?P<day>%s)|[\s.*_)\]]*$)" % (OVER_WORD, ISO))
DATED = re.compile(r"%s[\s*_`)]*$" % ISO)
OTHER_WORDS = re.compile(r"[.;!?,](?=\s)|\n\s*[*_]*[A-Z]|[—–]|\s-\s")
# what still is the wait's own past its name: ", asked 2026-12-01", " (asked 2026-12-01, chased 2026-12-10)"
OWN_WORDS = re.compile(r"(?:['’]s(?:\s+[\w-]+){1,2})?(?:\s{0,40}[,—–-]?\s{0,40}(?:(?:asked|since|sent|chased|reminded|on)\s{1,40})?%s|\s{1,40}\([^()]{0,80}\))*" % ISO)
MARK = r"(?:[✅☑✔]|(?i:%s)\b)" % OVER
OVER_CELL = re.compile(r"[\s*_`]*%s(?:[\s*_`,:—–-]*(?:%s|\d{4}-\d{2}-\d{2}|\([^|)]*\)))*[\s*_`]*$" % (MARK, MARK))
OPEN_BOX = re.compile(r"\s*\[ \]")
CELL_WORD = re.compile(r"[\s*_`]*(?:[✅☑✔]|(?i:%s)(?![\w-]))" % OVER)
CELL = re.compile(r"(?<!\\)\|")
RULE = re.compile(r"^\s*\|?[\s:|-]*-[\s:|-]*$")
DUE = re.compile(r"(?i:^\W*(?:due|deadline|eta|target|expected|expires|promised|scheduled|follow[\s-]?up|(?:next|re)[\s-]?check|(?:next\s+)?review\s+date)(?:\s+(?:date|by|on|for|back))?[^\w(]*(?:\([^()]*\))?\W*$)")   # a column of dates a wait may end at
STATES = [re.compile(r"(?i:^\W*(?:%s)\W*$)" % w) for w in ("state|status|done", "result|outcome|verdict")]   # the first kind a table has
FRONT = re.compile(r"\A---\n(.*?\n)(?:---|\.\.\.)[ \t]*\n", re.S)


class Item:
    __slots__ = ("line", "indent", "inner", "kind", "parts", "parent", "over", "word", "past", "due", "dates")

    def __init__(self, line, indent, text, kind, parent=None, inner=0):   # KIND: a heading's level, else "-", "|" or ""
        self.line, self.indent, self.inner, self.kind, self.parts = line, indent, inner, kind, [text]
        self.parent, self.over, self.past, self.due, self.dates = parent, False, 0, (), None
        self.word = False   # WORD: over by its opening word alone, so what hangs under it may still be open; PAST: up to where its words tell of what is done

    def text(self):
        return "\n".join(self.parts)


def _blank(rx, text):
    """TEXT with each match of RX as spaces, its newlines kept: every position still names the same place."""
    return rx.sub(lambda m: re.sub(r"[^\n]", " ", m.group()), text)


def _uncommented(line, last, n):
    """(LINE up to a comment it opens, whether it opens one): mid-line only one that line LAST or an earlier one closes,
    at the line's start any, since it runs to the end of the file unclosed."""
    at = _blank(CODE, line).find("<!--") if n < last or line.lstrip().startswith("<!--") else -1
    return (line, False) if at < 0 else (line[:at], True)


def items(text, names, todo=False, today=dt.date.max):
    """TEXT's items in order, code and comments left out, each with whether it (or what it sits in) is over."""
    out, stack, cur, fence, comment = [], [], None, None, ""
    rows = _blank(COMMENT, text).split("\n")
    last = max([n for n, r in enumerate(rows, 1) if "-->" in r] or [0])
    m = FRONT.match(text)
    body = m.group().count("\n") + 1 if m else 0
    for n, raw in enumerate(rows, 1):
        raw = raw.expandtabs(4)
        if n == body:
            stack, cur = [], None         # no list or paragraph of the front matter goes on in the text
        line = QUOTE.sub(r"\1", raw)
        quoted, indent = line != raw, len(line) - len(line.lstrip())
        if comment and (line.strip() or comment == "block"):   # one opened mid-line ends with its paragraph too
            if "-->" in line:
                rest, was, comment = line.partition("-->")[2], comment, ""
                if was == "inline" and cur is not None:
                    cur.parts.append(rest)
            elif cur is not None:
                cur.parts.append("")       # its lines are still counted
            continue
        comment = ""
        if fence and ((fence[2] and not quoted) or (line.strip() and indent < fence[1])):
            fence = None                  # the list item or the quote that held the fence ended, and the fence with it
        m = FENCE.match(line)
        if fence:
            if m and m.group(1).startswith(fence[0]) and not m.group(2).strip() and not BULLET.match(line) \
                    and indent - fence[1] < 4 and quoted == fence[2]:
                fence = None
            continue
        if not line.strip():
            cur = None
            continue
        inner = max([i.inner for i in stack if i.inner <= indent] or [0])
        if cur is None and indent - inner >= 4:
            continue                      # an indented code block
        if m and indent - inner < 4 and not (m.group(1)[0] == "`" and "`" in m.group(2)):
            b = BULLET.match(line)
            fence, cur = (m.group(1), len(b.group(1)) if b else inner, quoted), None
            continue
        line, opened = _uncommented(line, last, n)
        if opened:
            comment = "inline" if line.strip() else "block"
            if comment == "block":
                cur = None
                continue
        m = HEAD.match(line)
        if m:
            stack, cur = [], None
            out.append(Item(n, 0, m.group(2), len(m.group(1))))
            continue
        m = BULLET.match(line)
        row = line.lstrip().startswith("|")
        if cur is not None and not m and not row:
            cur.parts.append(line)
            continue
        while stack and stack[-1].indent >= indent:
            stack.pop()
        cur = Item(n, indent, m.group(2) if m else line.strip(), "-" if m else "|" if row else "", stack[-1] if stack else None,
                   len(m.group(1)) if m else 0)
        out.append(cur)
        if m:
            stack.append(cur)
        elif row:
            cur = None
    _settle(out, names, todo, today)
    return out


def _settle(found, names, todo, today):
    """Mark what is over: an item by its own words, what hangs under it, and what a finished section holds."""
    section, state, due, prev, headed = None, [], [], None, False   # STATE, DUE: a table's columns that say how a row stands, and till when
    for it, after in zip(found, found[1:] + [None]):
        text = it.text()
        if it.kind == "|" and not (prev and prev.kind == "|" and prev.line == it.line - 1):
            heads = _cells(text) if after and after.kind == "|" and RULE.match(after.parts[0]) else []
            state = next(filter(None, ([k for k, c in enumerate(heads) if rx.match(c)] for rx in STATES)), [])
            due = [k for k, c in enumerate(heads) if DUE.match(c.strip()[:MAX_HEAD])]
            headed = bool(heads)
        if it.kind == "|" and due:
            ends = [m.start() for m in CELL.finditer(text, text.startswith("|"))] + [len(text)]
            it.due = [(ends[k - 1] if k else 0, ends[k]) for k in due if k < len(ends)]
        prev = it
        if it.kind and isinstance(it.kind, int):
            if section and it.kind <= section:
                section = None
            if not section and it.kind > 1 and len(text) <= MAX_HEAD and (_head_over(text) or (after and after.kind == "" and _status(after))):
                section = it.kind
        elif len(text) > MAX_ITEM:
            it.over = bool(it.parent and it.parent.over)
        else:
            by_word = it.kind != "|" and _said_over(it, text, names, todo)
            own = by_word or (_row_over(_cells(text), state, names, headed, todo) if it.kind == "|" else _item_status(text, names, todo) or _done_last(text, names, todo, today))
            up = it.parent and it.parent.over and not OPEN_BOX.match(text) and not (it.parent.word and _waits_still(text, names, 0, todo))
            it.over = bool(own or up or not re.search(r"\w", _blank(STRUCK, text)))
            it.word = bool((by_word == "word" and not _item_status(text, names, todo)) if own else up) and (not up or it.parent.word)
            if own and it.kind == "" and it.parent and it.parent.kind == "-" and not said(text, names, todo) and _ends_above(text, names, today):
                it.parent.word = it.parent.word or not it.parent.over   # what comes after it may be open, save under a tick
                it.parent.over = True
        it.over = it.over or section is not None


def _cells(row):
    row = row.strip()
    return CELL.split(row[row.startswith("|"):len(row) - (row.endswith("|") and not row.endswith("\\|"))])


def _row_over(cells, state, names, headed=False, todo=False):
    """Whether a table's row is over: by its state columns where the table heads any, else by any cell that says done; a bare
    tick, or under a header any stage's mark, ends no row whose later cell still says a wait (`| S1 | ✅ | ✅ | waits on Sam |`)."""
    if any(_item_status(c, names, todo) for c in cells):
        return True
    if state:   # its cell is read as a status is: "landed, PR 12" is over, "done, not sent" is not
        return any(k < len(cells) and (OVER_CELL.match(cells[k]) or (CELL_WORD.match(cells[k]) and _closes(cells[k].lstrip(" *_`✅☑✔"), names, tags=todo)))
                   for k in state)
    return any(OVER_CELL.match(c) and ((not headed and re.search(r"\w", c)) or not any(_waits_still(x, names, 0, todo) for x in cells[k:])) for k, c in enumerate(cells))


def _said_over(it, text, names, todo=False):
    """Whether an item opens by saying it is done: True by a tick or a word like "dropped", "word" by another alone. A tick ends it whole; a word not where,
    past its sentence, a `;` or a `but`, the text says somebody is waited on: what it says from there is open, and what stands before is not."""
    m = OVER_ITEM.match(text)
    if not m or m.group()[-1] in "]✅☑✔":
        return bool(m)
    stop = STOP.search(text, m.end())
    if not stop or not _waits_still(text, names, stop.end(), todo):
        return bool(DROPPED.search(m.group())) or "word"
    it.past = stop.end()
    return False


def _done_last(text, names, todo, today):
    """Whether, past the last wait it tells, an item says it is done: "waits on Sam since …. Done 2026-12-10: he sent it".
    Where other words lead up to the mark ("PR 12 merged ✅", "our half, done") it is theirs, not the item's."""
    if not DONE_LAST.search(text):
        return False
    last = max([end for _, end, *_ in said(text, names, todo)] or [0])
    own = OWN_WORDS.match(text, last).end() if last else 0
    for m in DONE_LAST.finditer(text, last):
        rest = text[m.end():m.end() + 401]     # past its date, the rest of that one sentence, where the item tells a wait at all
        if m.group("next") and (m.start() != own or m.group("next").strip()) and not DATED.search(text, max(0, m.start() - 40), m.start()):
            continue                           # "since 2026-12-01: done", never "to sign S3: done"
        if ("]" in m.group() and "[" not in m.group()) or len(rest) > 400 or (m.group("day") and not _day(m.group("day")[:10], today)):
            continue
        ends = not re.search(r"\w", rest) if m.group("box") or not last else not (re.search(r"[.;!?][*_]*\s+\S", rest) or _work_left(rest))
        if ends and (m.group("stop") or not OTHER_WORDS.search(text, own, m.start())):
            return True
    return False


def _ends_above(text, names, today):
    """Whether an item's later paragraph ends the item: by its own `status:`, or by a done word as its last line would
    ("**Done** 2026-12-10: he sent it"), never by one that goes on ("Landed 2026-12-10: the first half. The rest is his")."""
    m = DONE_LAST.match("\n" + text)
    rest = text[m.end() - 1:] if m else ""
    return _item_status(text, names) or bool(m and not (m.group("day") and not _day(m.group("day")[:10], today))
                                             and not re.search(r"[.;!?][*_]*\s+\S", rest) and not _work_left(rest))


def _head_over(text):
    return bool(OVER_HEAD.match(text) or HEAD_LAST.search(text)) and (bool(FINAL.match(text.lstrip(" *_"))) or not _work_left(text))


def _waits_still(text, names, start=0, tags=False):
    """Whether TEXT, from START on, says somebody is waited on now."""
    return any(at >= start and not BEEN.search(text[max(0, at - 40):at]) for at, *_ in said(text, names, tags))


def _work_left(text):
    """Whether a status's words, TEXT from its first on, name work that is left."""
    text = NONE_LEFT.sub(lambda m: "\n" if "\n" in m.group() else " ", text)
    line, br, later = text.partition("\n")
    key = KEY_LINE.search(br + later)
    return bool(LEFT.search(line) or LEFT_LATER.search((br + later)[:key.start()] if key else later))


def _closes(rest, names, waits=None, tags=False):
    """Whether an item's own status, REST from its done word on, ends it. The word with its date or a dash behind it is a
    plan step's stamp and settles it ("done 2026-12-10 — built, not deployed") unless somebody is still waited on."""
    return bool(FINAL.match(rest) or not _work_left(rest) or (STAMPED.match(rest) and not (_waits_still(rest, names, 0, tags) if waits is None else waits)))


def _item_status(text, names, tags=False):
    """Whether an item's (or a cell's) own `status:` says it is over; one quoted whole as code is another thing's."""
    if not OVER_STATUS.search(text):
        return False
    text = CODE.sub(lambda m: re.sub(r"[^\n]", " ", m.group()) if re.search(r"(?i:\bstatus[*_]*\s*:\s*\w)", m.group()) else m.group(), text)
    last = max([at for at, *_ in said(text, names, tags) if not BEEN.search(text[max(0, at - 40):at])] or [-1])   # a wait past it holds it open
    return any((last < m.end() or FINAL.match(text, m.end())) and _closes(text[m.end():m.end() + 1500], names, False)
               for m in OVER_STATUS.finditer(text))


def _status(it):
    """True or False as the `status:` line a paragraph holds says it is over, its words to the paragraph's end read: a
    status wraps, and one that names work left or a wait closes nothing. None where it holds none."""
    for n, line in enumerate(it.parts):
        m = STATUS.match(line)
        if m:
            rest = "\n".join([line[m.end():]] + it.parts[n + 1:])
            return bool((m.group("tick") is not None or m.group("word")) and (FINAL.match(rest) or not _work_left(rest)))
    return None


def doc_over(text, found):
    """Whether the document says of itself that it is over: its front matter's status, else the first `status:` line
    before its first section or list, never a step's own further down."""
    m = FRONT.match(text)
    for line in m.group(1).split("\n") if m else ():
        if STATUS.match(line) and line[:1].strip():
            return _status(Item(0, 0, line, ""))
    head = m.group().count("\n") if m else 0
    for it in found:
        if it.line <= head:
            continue
        if it.kind == "-" or (isinstance(it.kind, int) and it.kind > 1):
            return False
        if it.kind == "" and _status(it) is not None:
            return _status(it)
    return False


def _day(s, today):
    try:
        d = dt.date.fromisoformat(s)
    except ValueError:
        return None
    return d if d <= today else None


def _dates(item, today):
    """[(where, whether a `since` stands before it, whether it tells of a chase or an aside, the date)] of ITEM's dates a wait may run
    from, read once."""
    if item.dates is None:
        text, out, last, chase = _blank(LINK, _blank(STRUCK, item.text())), [], 0, False
        for m in DATE.finditer(text):
            lead = text[max(0, m.start() - 40):m.start()]
            carried = chase and AND_ALSO.fullmatch(text, last, m.start()) and not ASKED.match(text, m.end())
            chase = bool(CHASED.search(lead) or CHASING.match(text, m.end()) or carried)
            d, last = _day(m.group(1), today), m.end()
            if d and not DEADLINE.search(lead):
                out.append((m.start(), bool(SINCE.search(lead)), chase or bool(ASIDE.search(text[max(0, m.start() - 90):m.start()])), d))
        item.dates = text, out
    return item.dates


def since(item, at, end, verb, today):
    """The date the wait ITEM says from AT to END runs from, or None. VERB: where its verb stands, for a `since` before it."""
    text, found = _dates(item, today)
    # a due column's dates are no start, save where the wait itself is written in it
    found = [f for f in found if not any(a <= f[0] < b and not a <= at < b for a, b in item.due)]
    lead = None
    for k, own, chase, d in found:
        if k >= end and not chase and RIGHT_AFTER.fullmatch(text, end, k):
            return d
        if own and (k < verb or re.fullmatch(r"\w+,?\s+\(?since\s+[*_]*", text[verb:k])) and not CLAUSE.search(text, k, verb) and (not re.search(r"[|,)]", text[k:verb]) or OPENS.fullmatch(text, 0, k)):
            lead = d      # the nearest: they come in order
    stop = CLAUSE.search(text, end)
    clause = range(at, stop.start() if stop else len(text))
    if lead and not any(own and k in clause for k, own, _, _ in found):
        return lead
    a = text.rfind("(", 0, at)
    b = text.find(")", end) if a >= 0 and ")" not in text[a:at] else -1
    box = range(a, b)      # "(2026-12-01; waits on Sam) — … 2026-12-20": empty where the wait stands in no bracket
    # a chase comes last, and a `since` before the wait is another thing's
    got = [(chase, 0 if k in clause and (not box or k in box) else 1 if k in box else 2, 1 if not own else 0 if k > at else 2, abs(k - at), d) for k, own, chase, d in found]
    while not got and item.parent is not None:
        item = item.parent
        got = [(chase, int(not own), k, 0, d) for k, own, chase, d in _dates(item, today)[1]]
    return min(got)[4] if got else None


def _lead(text, at):
    return re.sub(r"[*_]", "", text[max(0, at - 60):at])   # "**no longer** waits on"


def _denied(text, at, verb, field=False):
    """Whether the words before the wait at AT say there is none, or tell of it as past. FIELD: it is a `Waiting-On:`, which
    no word of another line denies."""
    lead = _lead(text, at)
    if field:
        lead = lead.rpartition("\n")[2]
    elif FIELD.search(lead):
        return False
    m = DENIED.search(lead)
    return bool(m and not (verb in ("waits", "awaits", "owes") and re.match(r"(?i:not\b|n['’]t)", m.group()))) or bool(verb not in ("waits", "awaits", "owes") and WAS.search(lead))


def _told(text, m, tags):
    """Whether a bare `wait` is an instruction ("say so, wait for Sam"), not a state: a date of its own behind the name, or a
    plural before it, makes it one; so does a TODO.md, where it opens the item or stands past its title."""
    lead, opens = _lead(text, m.start()), not text[:m.start()].strip(" *_")
    dated = OWN_DATE.match(text, m.end()) or re.search(ISO, OWN_WORDS.match(text, m.end()).group())
    if re.search(ISO, text[m.start():m.start(2)]) or SINCE_NEXT.match(text, m.end()) or (dated and not opens) or PLURAL.search(text[max(0, m.start() - 300):m.start()]):
        return False
    return not opens and bool(NOT_STATE_TODO.search(lead)) if tags else bool(NOT_STATE.search(lead))


def said(text, names, tags=False):
    """[(start, end, its verb's start, the word that names somebody)] for each time TEXT says a wait, in order."""
    if not QUICK.search(text) and not (tags and "@" in text):
        return []
    text = CODE.sub(lambda m: " " * len(m.group(1)) + m.group(2) + " " * len(m.group(1)) if DATE.fullmatch(m.group(2).strip())
                    else re.sub(r"[^\n]", " ", m.group()), text)
    text = _blank(LINK, _blank(STRUCK, text))
    found = []
    for m in names.after.finditer(text):
        verb = m.group().split()[0].strip(",").casefold()
        field = ":" in text[m.start():m.start(2)]
        if _denied(text, m.start(), verb, field) or (verb == "wait" and _told(text, m, tags)):
            continue      # "Wait for Sam" opens an instruction in a doc, and an open wait in a TODO.md
        if field and "\n" in text[m.start():m.start(2)] and NEXT_KEY.match(text, m.end()) and names.key(m.group(2)) not in names.by_key:
            continue      # an empty `Waiting-On:`, and the next line's key
        if verb in NOUN and NOUN[verb].search(_lead(text, m.start())) and not (names.key(m.group(2)) in names.by_key
                                                                              and (SINCE_NEXT.match(text, m.end()) or re.search(ISO, text[m.start():m.start(2)]))):
            continue      # the noun: nobody is said to wait now, save on a listed name `since` a day
        if m.group("ids") and (STARTS.match(text, m.end()) or not (OWN_DATE.match(text, m.end()) or END.match(text, m.end()))):
            continue      # "waits on S4 and Sam builds it"
        if verb in ("has", "have") and (MODAL.search(_lead(text, m.start())) or re.match(r"\s+before\b", text[m.end():m.end() + 20])):
            continue      # "should have waited for Sam", "have waited on Sam before"
        found += [(a, b, m.start(), word) for a, b, word in
                  [(m.start(), m.end(), m.group(2))] + names.rest(text, m.end(), text[m.start():m.start(2)])]
    found += [(m.start(), m.end(), m.start(), m.group(1)) for m in names.owes.finditer(text)
              if not _denied(text, m.start(), "owes")]
    for m in names.tag.finditer(text) if tags else ():   # helm's own rule: a listed name alone, and once where words say it too
        if names.key(m.group(1)) in names.by_key and not any(a <= m.start() < b for a, b, _, _ in found):
            found.append((m.start(), m.end(), m.start(), m.group(1)))
    return [f for f in sorted(found) if names.person(f[3])]


def waits(item, names, tags=False):
    """[(start, end, its verb's start, name, on the list)] for each time ITEM says it waits on a person."""
    return [(at, end, verb) + names.person(word) for at, end, verb, word in said(item.text(), names, tags) if at >= item.past]


def read_text(text, names, today, todo=False, big=None):
    """(dated, undated): the open waits of one file; `dated` as dicts, `undated` a number. BIG: a list that takes the line of
    each item too long to be one, a log, whose waits are not read."""
    dated, undated = [], 0
    text = text.replace("\ufe0f", "")   # the sign that makes a tick an emoji
    if not (todo or QUICK.search(text)):
        return dated, undated
    found = items(text, names, todo, today)
    if not todo and doc_over(text, found):   # a to-do list is never over: a status in it is an item's
        return dated, undated
    for it in found:
        if it.over:
            continue
        if sum(map(len, it.parts)) > MAX_ITEM:
            if big is not None and QUICK.search(it.text()):
                big.append(it.line)
            continue
        seen = set()   # one line a person and date: an item may owe one person two things since two days
        found_here = waits(it, names, tags=todo)
        if big is not None and len(found_here) > MAX_WAITS:
            big.append(it.line)
        for at, end, verb, name, known in found_here[:MAX_WAITS]:
            d = since(it, at, end, verb, today)
            if (name.casefold(), d) in seen:
                continue
            seen.add((name.casefold(), d))
            if d is None:
                undated += 1
                continue
            body = it.text()
            dated.append({"who": name, "listed": known, "since": d.isoformat(), "days": (today - d).days,
                          "line": it.line + body.count("\n", 0, at), "text": excerpt(body, at),
                          "whole": " ".join(body.split())})   # for a screening: a cut line may hold half a name
    return dated, undated


def excerpt(body, at, width=160):
    start = max(0, body.rfind("\n\n", 0, at), at - width // 2)
    cut = " ".join(body[start:start + width].split())
    return ("…" if start else "") + cut + ("…" if start + width < len(body) else "")


def _git(repo, args, data=None):
    try:
        r = subprocess.run(["git", "-C", str(repo), "-c", "core.quotepath=off", *args], **({"stdin": subprocess.DEVNULL} if data is None else {"input": data}), capture_output=True,
                           timeout=GIT_TIMEOUT,   # no GIT_* of the caller's: its GIT_DIR would be read as REPO
                           env={**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")}, "GIT_TERMINAL_PROMPT": "0", "GIT_NO_LAZY_FETCH": "1",
                                "GIT_ALLOW_PROTOCOL": ""})
    except (OSError, subprocess.SubprocessError):
        return None, b""
    return r.returncode, r.stdout


def markdown(repo, shut, fenced):
    """([(path, blob, size)], [(link, blob, the tree's Markdown, what of it is looked at)], how many are closed, ok) for the Markdown at REPO's HEAD this lens reads. SHUT: the core's
    fence.leave_names, the paths the secrets guard closes. FENCED: whether a folder in a repo is another confidential
    scope's."""
    rc, up = _git(repo, ["rev-parse", "--show-cdup"])
    if rc != 0 or up.strip():     # a folder in another repo is not that repo: its files may be another scope's
        return [], [], 0, False
    rc, out = _git(repo, ["ls-tree", "-r", "-l", "-z", "--full-tree", "HEAD"])
    if rc != 0:
        return [], [], 0, False
    files, links, tree = [], [], set()
    for row in out.split(b"\0"):
        meta, _, raw = row.partition(b"\t")
        f = meta.split()
        path = os.fsdecode(raw)
        parts = path.casefold().split("/")
        if len(f) != 4 or not parts[-1].endswith(".md"):
            continue
        kept = parts[-1] not in SKIP_NAMES and not SKIP_DIRS & set(parts[:-1]) and not any(p.startswith(".") for p in parts[:-1])
        if f[0] == b"120000" and kept:
            links.append((path, f[2].decode()))
        elif f[0].startswith(b"100"):
            tree.add(path)
            if kept:
                files.append((path, f[2].decode(), int(f[3]) if f[3].isdigit() else MAX_BYTES + 1))
    closed = {p for p, _ in shut([f[0] for f in files])}
    folders = {d: fenced(repo, d) for d in {os.path.dirname(f[0]) for f in files}}
    closed |= {f[0] for f in files if folders[os.path.dirname(f[0])]}
    links = [k + (tree, {f[0] for f in files}) for k in links if not fenced(repo, os.path.dirname(k[0]))]
    return [f for f in files if f[0] not in closed], links, len(closed), True


def read_repo(repo, names, today, shut, fenced):
    """{read, files, unread_files, closed, dated, undated} of one repo; `read` False when git did not answer."""
    res = {"read": False, "files": 0, "unread_files": 0, "closed": 0, "dated": [], "undated": 0}
    files, links, closed, ok = markdown(repo, shut, fenced)
    small = [f for f in files if f[2] <= MAX_BYTES]
    asked = [f[:2] for f in small + links]
    rc, out = _git(repo, ["cat-file", "--batch"], "".join(b + "\n" for _, b in asked).encode()) if ok and asked else (0, b"")
    if not ok or rc != 0:
        return res
    res.update(read=True, closed=closed, unread_files=len(files) - len(small))
    at, bodies = 0, []
    for path, _ in asked:
        head, _, _ = out[at:at + 200].partition(b"\n")
        f = head.split()
        at += len(head) + 1
        if len(f) != 3 or not f[2].isdigit():   # `<sha> missing`: a partial clone without it
            bodies.append((path, None))
            continue
        bodies.append((path, out[at:at + int(f[2])]))
        at += int(f[2]) + 1
    todo = {path for path, _, _ in small if os.path.basename(path) == "TODO.md"}
    for (path, _, tree, seen), (_, body) in zip(links, bodies[len(small):]):   # a link to a Markdown file of the tree is that file
        to = os.path.normpath(os.path.join(os.path.dirname(path), os.fsdecode(body or b"/")))
        if to not in (seen if os.path.basename(path) == "TODO.md" else tree):   # a list that lies in a left-out folder is still the list
            res["unread_files"] += 1
        elif os.path.basename(path) == "TODO.md":
            todo.add(to)
    for path, body in bodies[:len(small)]:
        if body is None:
            res["unread_files"] += 1
            continue
        res["files"] += 1
        big = []
        dated, undated = read_text(body.decode("utf-8", "replace").replace("\r\n", "\n"), names, today, todo=path in todo, big=big)
        res["unread_files"] += bool(big)
        res["undated"] += undated
        res["dated"] += [dict(d, path=path) for d in dated]
    return res


def report(repos, people, owner, today, shut, fenced=lambda repo, folder: False):
    """The lens's report of one scope. REPOS: [(name, path, or None for a member not on this host)]; PEOPLE: the core's
    config_read of `helm/people`, (lines, why); SHUT and FENCED as `markdown` takes them. Nothing is written, and only the repos given are read."""
    held, why = people
    held = [n for n in held or [] if not n.startswith("#")]
    owner = owner or (held[0] if held else "")
    names = Names(held or ([owner] if owner else []))   # no list: the owner alone, as helm reads it
    out = {"state": "inaccessible", "repos_read": 0, "not_read": [], "dated": [], "undated": 0, "closed": 0,
           "helm_people": {"state": "unread" if why else "absent" if people[0] is None else "read", "names": held}}
    for name, path in repos:
        got = read_repo(path, names, today, shut, fenced) if path is not None else None
        if got is None or not got["read"]:
            out["not_read"].append("%s: %s" % (name, "not on this host" if got is None else "git did not read it"))
            continue
        out["repos_read"] += 1
        if got["unread_files"]:
            out["not_read"].append("%s: %d Markdown file%s" % (name, got["unread_files"], "" if got["unread_files"] == 1 else "s"))
        out["closed"] += got["closed"]
        out["undated"] += got["undated"]
        out["dated"] += [dict(d, repo=name, listed=d["listed"] and bool(held), owner=names.key(d["who"]) == names.key(owner)) for d in got["dated"]]
    if out["repos_read"]:
        out["state"] = "observed"
    out["dated"].sort(key=lambda d: (d["since"], d["repo"], d["path"], d["line"]))
    out["helm_people"]["waited_on"] = [n for n in held if any(d["who"] == n for d in out["dated"])]
    return out


def partial(res):
    """Whether something the report should rest on was not read."""
    return bool(res["not_read"] or res["state"] != "observed" or res["helm_people"]["state"] == "unread")


def line(d):
    note = " (the owner)" if d["owner"] else "" if d["listed"] else " (not in helm/people)"
    said_so = "  %4d d  since %s  %s%s  %s/%s:%d — %s" % (d["days"], d["since"], d["who"], note, d["repo"], d["path"], d["line"], d["text"])
    return said_so.encode("utf-8", "replace").decode("utf-8")   # a file's name may be no UTF-8, and would not print


def lines(res, label, limit):
    """RES as text, oldest first. What was not read is said, and never reads as nothing waiting."""
    if res["state"] != "observed":
        out = ["people %s: no repo of the scope could be read, so nothing is known of its waits" % label]
    else:
        out = ["people %s: %d dated wait%s on a named person, %d with no date (%d repo%s read)" % (
            label, len(res["dated"]), "" if len(res["dated"]) == 1 else "s", res["undated"],
            res["repos_read"], "" if res["repos_read"] == 1 else "s")]
    out += [line(d) for d in res["dated"][:limit]]
    if len(res["dated"]) > limit:
        out.append("  … %d more, newer (--limit, or --json for all)" % (len(res["dated"]) - limit))
    hp = res["helm_people"]
    out.append("  helm/people: %s" % (hp["state"] if hp["state"] != "read" else "%d name%s; a dated wait here on %s" % (
        len(hp["names"]), "" if len(hp["names"]) == 1 else "s", ", ".join(hp["waited_on"]) or "none of them")))
    if res["closed"]:
        out.append("  left out: %d Markdown file%s in a folder the secrets guard or a scope's fence closes" % (res["closed"], "" if res["closed"] == 1 else "s"))
    return out + ["  not read: %s" % w for w in res["not_read"]]
