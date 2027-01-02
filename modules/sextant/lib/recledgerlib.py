"""The ledger of a recorded meeting: candidates from every source become one entry per action (meeting-recordings S5).

`sources_of` reads what one meeting has (each part's transcript and captions, navigator's lines, the notes a vendor
wrote) as blocks on one clock, seconds from the meeting's planned start. The caller finds the candidates in them
(S6's call and `promiselib.check`, or `promiselib.plain_promises`) and hands them back to `merge_state`, which keeps
`actions.json` beside the meeting's transcripts.

An action's key is minted once. No rule folds two utterances of one source; across sources `promiselib`'s identity rule
pairs them one to one. What may still be one action said in other words stays two entries, the newer one naming the
older in `waits`: no card for it until `same` or `apart` settles the pair. More than 45 seconds apart only shared words
make a pair wait, so the call that settles them sees every entry. Every field but `key`, `seen`, `was` and what
later steps add is worked out again at each merge, so a re-run changes nothing.

Privacy (R17, R20): the file is mode 0600 in the meeting's own folder, and nothing here prints or logs. Stdlib only,
Python 3.9 compatible.
"""
import collections
import contextlib
import copy
import difflib
import functools
import hashlib
import importlib
import itertools
import json
import re
import statistics
import sys
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple


def _sibling(name: str) -> Any:
    """A library beside this one. `navigate` loads each under a name of its own, and this one's siblings first."""
    mod = sys.modules.get("navigate_" + name) if __name__.startswith("navigate_") else importlib.import_module(name)
    if mod is None:
        raise ImportError(f"recledgerlib needs {name} loaded first")
    return mod


pl: Any = _sibling("promiselib")
same_person = pl.same_person
Block = Dict[str, Any]
Source = Dict[str, Any]
Doc = Dict[str, Any]
People = Dict[str, Any]

KINDS = ("recording", "navigator", "captions", "notes")     # whose words an entry shows first
SHIFT_LINES = 3             # fewer matching lines prove no clock
SHIFT_WIDTH_S = 8.0         # a line's words are timed by interpolation, a few seconds off
CAPTION_LAG_S = 5.0
REQUOTE_S = 10.0
SAME_PLACE_S = 1.0
SHORT_WORDS = 3             # an answer, or a caption that holds one alone
LINE_GAP_S = 2.0
CLOSE_NAME = 0.8
FIRST_PERSON = frozenset("i me we us я мы".split())
FAR_END = "the far end"     # the meeting app's own sound: a guest nobody has named yet, never the owner
NOBODY = pl.UNKNOWN_WHO | FIRST_PERSON
PRONOUNS = FIRST_PERSON | frozenset("you he him she her they them ты вы он она они".split())
_TITLE_RE = re.compile(r"(?:^|\W)(?:dr|mr|mrs|ms|st)\.$", re.I)
_DAY_NAMES = frozenset("""monday tuesday wednesday thursday friday saturday sunday january february march april may june july
august september october november december""".split())
_CLOSERS = "\"'\u2019\u201d\u00bb)]}"
_SENTENCE_RE = re.compile(r"\S.*?(?:[.!?\u2026]+[%s]*(?=\s|$)|$)" % re.escape(_CLOSERS))


class LedgerError(Exception):
    """The ledger on disk does not read: a new one would mint new keys, and so a second card for each action."""


def _words(text: Any) -> List[str]:
    return re.findall(r"[^\W_]+", str(text or "").lower())


# ---------------------------------------------------------------- one clock, and the captions' names

def _runs_of_three(blocks: Iterable[Block]) -> Dict[Tuple[str, ...], List[Tuple[float, int]]]:
    """Each three words in a row, as [(when, the line's index)]."""
    out: Dict[Tuple[str, ...], List[Tuple[float, int]]] = collections.defaultdict(list)
    for n, b in enumerate(blocks):
        words = _words(b["words"])
        step = (b["end"] - b["start"]) / max(len(words), 1)
        for i in range(len(words) - 2):
            out[tuple(words[i:i + 3])].append((b["start"] + i * step, n))
    return out


def clock_shift(lines: Sequence[Block], *parts: Sequence[Block]) -> Optional[float]:
    """Seconds to add to LINES' times to put them on the clock of the one of PARTS that holds most of them, or None
    where too few lines say the same words."""
    return max((_shift_onto(lines, p) for p in parts), default=(0, None), key=lambda got: got[0])[1]


def _shift_onto(lines: Sequence[Block], onto: Sequence[Block]) -> Tuple[int, Optional[float]]:
    """(how many lines agree, the shift), or (0, None)."""
    there, votes = _runs_of_three(onto), []
    for run, at in _runs_of_three(lines).items():
        if len(at) <= 3 and len(there.get(run, ())) <= 3:       # a phrase said all through the call tells no time
            votes += [(t - a, n) for a, n in at for t, _ in there.get(run, ())]
    votes.sort()
    groups, said, end = [], collections.Counter(), 0            # (how many lines agree, from which vote, up to which)
    for i, (first, n) in enumerate(votes):
        while end < len(votes) and votes[end][0] - first <= SHIFT_WIDTH_S:
            said[votes[end][1]] += 1
            end += 1
        groups.append((len(said), i, end))
        said[n] -= 1
        if not said[n]:
            del said[n]
    best, i, end = max(groups, default=(0, 0, 0), key=lambda g: g[0])
    rival = max((g[0] for g in groups if abs(votes[g[1]][0] - votes[i][0]) > SHIFT_WIDTH_S), default=0)
    if best < SHIFT_LINES or best < 2 * rival:       # lines that say other things agree by chance, here and there alike
        return 0, None
    return best, round(statistics.median(d for d, _ in votes[i:end]), 1)


def _covers(sentence: Block, captions: Sequence[Block]) -> List[str]:
    """Whose captions of a few words fill most of SENTENCE's time."""
    over: Dict[str, float] = collections.Counter()
    for c in captions:
        if len(_words(c["words"])) <= SHORT_WORDS:
            over[c["name"]] += max(0.0, min(c["end"], sentence["end"]) - max(c["start"], sentence["start"]))
    return [name for name, s in over.items() if s and s >= (sentence["end"] - sentence["start"]) * 2 / 3]


def _speaker(sentence: Block, captions: Sequence[Block]) -> str:
    """Whose SENTENCE is: the one whose captions near it hold its words, else who spoke for most of its time, else "".
    Where one word alone sets the two apart it is nobody's: who asked may say the promise too, and a caption mishears.

    Of an answer of one or two words the words say little, as who asked may say "okay" too: a short caption that covers it
    comes first, then a short one that holds it ("Sure.", in captions that lag), and where a longer one that comes later
    opens with it, time names nobody else."""
    said = _words(sentence["words"])
    words, short = set(said), len(said) <= 2
    held, spoke = collections.defaultdict(set), collections.Counter()
    answered, opened = set(), set()
    for c in captions:
        if c["start"] <= sentence["end"] + CAPTION_LAG_S and c["end"] >= sentence["start"] - CAPTION_LAG_S:
            there, over = _words(c["words"]), max(0.0, min(c["end"], sentence["end"]) - max(c["start"], sentence["start"]))
            held[c["name"]] |= words & set(there)
            spoke[c["name"]] += over
            if len(there) <= SHORT_WORDS:
                if words <= set(there):
                    answered.add(c["name"])
            elif there[:len(said)] == said and c["start"] >= sentence["start"] - SAME_PLACE_S:
                opened.add(c["name"])
    if short:
        covers = _covers(sentence, captions)
        if len(covers) == 1:
            return covers[0]
        if len(answered) == 1:
            return answered.pop()
    by_words = sorted(((len(w), name) for name, w in held.items()), reverse=True)
    name, most = spoke.most_common(1)[0] if spoke else ("", 0.0)
    in_time = name if most and most >= sum(spoke.values()) * 2 / 3 else ""
    if not short and by_words and by_words[0][0] >= 0.6 * len(words) and \
            (len(by_words) == 1 or by_words[1][0] < by_words[0][0]):
        most_words, name = by_words[0]
        return name if in_time in ("", name) or most_words - len(held[in_time]) > 1 else ""
    return "" if short and opened and name not in opened else in_time


def _goes_on(piece: str, after: str) -> bool:
    """True when AFTER goes on with the sentence PIECE began: a line's end and "2 p.m." end none."""
    piece = piece.rstrip(_CLOSERS) or piece
    first = after.split()[0].strip("\"'(,.!?;:\u2026").lower()
    open_end = piece[-1] != "." or piece.lower().endswith(".m.")
    return bool(_TITLE_RE.search(piece)) or \
        piece[-1] not in "!?\u2026" and (after[0].islower() or after[0].isdigit() or open_end and first in _DAY_NAMES)


def name_lines(lines: Sequence[Dict[str, Any]], captions: Sequence[Block]) -> List[Block]:
    """A transcript's LINES as blocks, one per sentence (a line may hold two speakers), named from CAPTIONS.

    A sentence may stand in pieces, cut at a line's end or an abbreviation. A piece of few words ("tomorrow.") takes the
    name of its sentence's longest, never that of who says the day after them, unless a short caption of its own covers it
    ("Sure." before "5 p.m. works")."""
    out: List[Block] = []
    for line in lines:
        text, start = line["text"], line["start_s"]
        step = (line["end_s"] - start) / max(len(text), 1)
        for m in _SENTENCE_RE.finditer(text):
            b = {"start": round(start + m.start() * step, 2), "end": round(start + m.end() * step, 2), "words": m.group()}
            out.append(dict(b, name=_speaker(b, captions)))
    first = 0
    for n, b in enumerate(out):
        after = out[n + 1] if n + 1 < len(out) else None
        if after and after["start"] - b["end"] <= LINE_GAP_S and _goes_on(b["words"], after["words"]):
            continue
        sentence, first = out[first:n + 1], n + 1
        if re.search(r"[.!?\u2026]$", b["words"].rstrip(_CLOSERS)):      # a transcript with no marks at all tells no sentence
            name = max(sentence, key=lambda p: len(_words(p["words"])))["name"]
            for piece in sentence:
                if len(_words(piece["words"])) <= SHORT_WORDS and len(_covers(piece, captions)) != 1:
                    piece["name"] = name
    return out


def navigator_blocks(events: Iterable[Dict[str, Any]], owner: str) -> Tuple[float, List[Block]]:
    """(the first line's epoch time, navigator's lines in seconds from it). The microphone's are OWNER's, as navigator
    itself takes them; the far end's are FAR_END's, a mark and no name."""
    said = [e for e in events if e.get("kind") == "transcript" and not e.get("dropped") and _words(e.get("text"))]
    base = float(said[0]["t"]) if said else 0.0
    # an event is written once its words were heard
    return base, [{"start": round(e["t"] - base - 0.4 * len(_words(e["text"])), 2), "end": round(e["t"] - base, 2),
                   "name": owner if e.get("who", "me") == "me" else FAR_END, "words": e["text"]} for e in said]


def sources_of(state_dir: Path, rec_id: str, captions: Callable[[str], List[Block]], transcript: Callable[..., Any],
               events: Iterable[Dict[str, Any]] = (), owner: str = "", notes: Sequence[Dict[str, str]] = ()
               ) -> List[Source]:
    """Every source of the owner's own meeting that reads now, as `{kind, part, version, offset, length, blocks}`.

    CAPTIONS is the rig's reader, TRANSCRIPT `rectranscribelib.read_transcript`, EVENTS navigator's, NOTES the rig's
    items. A block's time counts from its source's own start; `offset` puts it on the meeting's clock, None says it
    can't. A part not yet heard has no `recording` source: what an earlier version gave stands until it is."""
    cut = _sibling("reccutlib")
    rec = cut._rec()
    row = cut._load_own_row(state_dir, rec_id)[1]
    begins, out = rec.parse_rfc3339(row["start"]), []
    heard: List[List[Block]] = []
    for p in row.get("parts") or ():
        own = {"part": p["part_id"], "version": str(p["version"]), "length": p.get("duration_s"),
               "offset": (rec.parse_rfc3339(p["started"]) - begins).total_seconds()}
        named: List[Block] = []
        if p.get("captions_file"):
            with contextlib.suppress(FileNotFoundError):        # names are lost then, not the meeting
                path = cut.work_dir(state_dir, rec_id) / p["captions_file"]
                named = captions(path.read_text(encoding="utf-8", errors="replace"))
        doc = transcript(state_dir, rec_id, p["part_id"], p["version"])
        blocks = name_lines(doc["lines"], named) if doc else []
        if doc:
            out.append(dict(own, kind="recording", blocks=blocks))
        if named:
            out.append(dict(own, kind="captions", blocks=named))
        elif p.get("captions_error"):       # there, but unread: what an earlier version's gave stands
            out.append(dict(own, kind="captions", blocks=[], candidates=None))
        if blocks or named:     # the transcript's clock; until whisper is done, or where it heard nothing, the captions'
            heard.append([dict(b, start=b["start"] + own["offset"], end=b["end"] + own["offset"])
                          for b in blocks or named])
    base, lines = navigator_blocks(events, owner)
    if lines:
        known = read_ledger(state_dir, rec_id)["sources"]
        own_clock = base - begins.timestamp()
        if not heard and "navigator" in known and any(s["kind"] in ("recording", "captions") for s in known.values()):
            own_clock = known["navigator"]["offset"]        # a file saved again, not heard yet: the clock its last version gave
        out.append({"kind": "navigator", "part": "", "version": "1", "length": lines[-1]["end"], "blocks": lines,
                    "offset": clock_shift(lines, *heard) if heard else own_clock})
    if notes:
        text = "\0".join(n["text"] for n in notes)
        out.append({"kind": "notes", "part": "", "version": hashlib.sha256(text.encode("utf-8")).hexdigest()[:12],
                    "length": None, "offset": None,
                    "blocks": [{"start": None, "end": None, "name": "", "words": n["text"]} for n in notes]})
    return out


# ---------------------------------------------------------------- people

@functools.lru_cache(maxsize=4096)          # a merge compares the same few names and phrases over and over
def _name(name: Any) -> Tuple[str, ...]:
    return tuple(_words(str(name or "").split("@")[0]))


def _known(name: Any) -> str:
    return "" if " ".join(_name(name)) in NOBODY else str(name)


def _close(name: str, owner: str) -> bool:
    """True when NAME may hold OWNER's: a word of it is close to one of theirs, or the whole is."""
    def like(x: str, y: str) -> bool:
        if len(x) == len(y) in (3, 4) and sum(a != b for a, b in zip(x, y)) == 1:       # "Erik": a ratio of 0.75
            return True
        return difflib.SequenceMatcher(None, x, y).ratio() >= CLOSE_NAME
    wa, wb = _name(name), _name(owner)
    return like(" ".join(sorted(wa)), " ".join(sorted(wb))) or any(like(x, y) for x in wa for y in wb)


def person(name: str, people: People) -> Tuple[str, str]:
    """(`owner`, `guest` or `unassigned`, the name to show). PEOPLE holds the `owner`'s spellings, the invite's `guests`
    (None with no invite) and every name the `captions` gave.

    An unmapped name is a guest's, unless a word of it is close to one of the owner's ("Sam and Robin"), it holds a
    pronoun ("Sam and I", "he") or the owner stands in no caption at all."""
    def mapped(n: str, names: Iterable[str]) -> Optional[str]:
        return next((x for x in names if _name(x) and sorted(_name(x)) == sorted(_name(n))), None)

    owner, guests = list(people.get("owner") or ()), people.get("guests")
    if name == FAR_END:
        return "guest", ""
    if not _known(name):
        return "unassigned", ""
    if mapped(name, owner):
        return "owner", owner[0]
    guest = mapped(name, guests or ())
    if guest:
        return "guest", name if "@" in guest else guest         # an address is no name to show
    captions = people.get("captions") or ()
    pronoun = set(_name(name)) & PRONOUNS and not (len(_name(name)) > 1 and mapped(name, captions))    # "Ying He" is a name
    if pronoun or any(_close(name, o) for o in owner if _name(o)):
        return "unassigned", name
    seen = any(mapped(c, owner) for c in captions)
    return ("guest" if seen or guests is None else "unassigned"), name


def _may_be(a: str, b: str, people: People) -> bool:
    """True when A and B may be one person: one name, two of the owner's spellings, or one that may be the owner's."""
    (role, one), (other, two) = person(a, people), person(b, people)
    if same_person(one, two) or role == other == "unassigned":
        return True
    doubted = one if role == "unassigned" else two if other == "unassigned" else ""
    return bool(doubted) and ("guest" not in (role, other) or bool(set(_name(doubted)) & PRONOUNS))


# ---------------------------------------------------------------- one action, one entry

def _sid(s: Dict[str, Any]) -> str:
    return s["kind"] + (":" + s["part"] if s.get("part") else "")


def _timed(doc: Doc, s: Dict[str, Any], now: bool = False) -> Dict[str, Any]:
    """Sighting S for `match_rank`: on the meeting's clock, its source judged by `_one_source` instead. A stale one keeps
    the clock its version had; NOW puts it on the clock its source has now."""
    offset = s["offset"] if s.get("stale") and not now else doc["sources"][s["source"]]["offset"]
    who = _who(s)
    return dict(s, source="", who="" if who == FAR_END else who, time=None if offset is None or s["at"] is None else round(offset + s["at"], 1))


def _times(doc: Doc, sightings: Iterable[Dict[str, Any]]) -> List[float]:
    """When SIGHTINGS were said, a stale one on both its clocks."""
    at = [_timed(doc, s, now)["time"] for s in sightings for now in ((False, True) if s.get("stale") else (False,))]
    return [t for t in at if t is not None]


def _gap(a: Sequence[float], b: Sequence[float]) -> Optional[float]:
    """Seconds between the nearest of A's and B's times, None where one has none."""
    return min((abs(x - y) for x in a for y in b), default=None)


def _near(a: Sequence[float], b: Sequence[float]) -> bool:
    gap = _gap(a, b)
    return gap is None or gap <= pl.NEAR_SECONDS


def _one_source(doc: Doc, s: Dict[str, Any], t: Dict[str, Any]) -> bool:
    """True when S and T are two utterances of one source. Two parts of a kind are one, but where both were running."""
    a, b = doc["sources"][s["source"]], doc["sources"][t["source"]]
    if s["source"] == t["source"] or a["kind"] != b["kind"]:
        return s["source"] == t["source"]

    def runs(src: Source, at: Optional[float]) -> bool:
        return None not in (at, src["offset"], src["length"]) and 0 <= at - src["offset"] <= src["length"]
    return not (runs(a, _timed(doc, t)["time"]) or runs(b, _timed(doc, s)["time"]))


def _live(action: Dict[str, Any]) -> List[Dict[str, Any]]:
    return [s for s in action["seen"] if not s.get("stale")]


def _said_twice(doc: Doc, s: Dict[str, Any], t: Dict[str, Any]) -> bool:
    """True when S and T, of one entry, are two utterances. Two that one source's different readings or versions gave in
    one place are one, worded otherwise."""
    if s["source"] != t["source"] or set(s["reads"]) & set(t["reads"]):
        return _one_source(doc, s, t)
    gap = _gap(_times(doc, [s]), _times(doc, [t]))
    return gap is None or gap > REQUOTE_S


def _utterances(doc: Doc, a: Dict[str, Any]) -> List[List[Dict[str, Any]]]:
    """A's sightings, a list for each time it was said: one, but where `same` folded in what was said again."""
    if not a.get("was"):
        return [a["seen"]]
    out: List[List[Dict[str, Any]]] = []
    for s in a["seen"]:
        near = [(_gap(_times(doc, u), _times(doc, [s])) or 0.0, n) for n, u in enumerate(out)
                if _near(_times(doc, u), _times(doc, [s])) and not any(_said_twice(doc, x, s) for x in u)]
        if near:
            out[min(near)[1]].append(s)
        else:
            out.append([s])
    return out


def _offers(doc: Doc, said: List[List[Dict[str, Any]]], r: Dict[str, Any]) -> List[Tuple[int, List[Dict[str, Any]]]]:
    """Where row R may join an entry of the utterances SAID: [(which one, its sightings that R may be paired with)].

    Only its time says which one a row stands at, so it is the nearest. Where no time tells two apart they take one row of
    a source between them, whichever it repeats: a second one may be another action. What a replaced version said keeps
    its own place for a new row."""
    gaps = [_gap(_times(doc, u), _times(doc, [r])) for u in said]
    nearest = min((g for g in gaps if g is not None), default=None)
    if nearest is not None and nearest > pl.NEAR_SECONDS:       # a sighting with no time speaks for no other time
        return []
    alike = [n for n, g in enumerate(gaps) if g == nearest]
    there, out = [x for n in alike for x in said[n]], []
    for n in alike:
        mine = [x for x in said[n] if x["source"] == r["source"] and x.get("stale")]
        if mine or n == alike[0]:
            taken = any(_one_source(doc, x, r) for x in there
                        if (len(alike) > 1 or not x.get("stale")) and not any(x is m for m in mine))
            out.append((n, mine if taken else there))
    return out


def _again(doc: Doc, s: Dict[str, Any], r: Dict[str, Any]) -> Optional[Tuple[Any, ...]]:
    """How surely row R reads again the utterance S quotes, both of one source, smaller is surer; None when it does not.

    In an unchanged file an utterance stands where it stood, so two promises in one caption cue, the one's words holding
    the other's and each listed by another reading, are taken for one. One "Sure" may accept two requests: `what` tells
    them. What has no time is the same only in the same words."""
    apart = [abs(x - y) if None not in (x, y) else 0.0 if x is y and s["quote"] == r["quote"] else REQUOTE_S + 1
             for x, y in ((s["at"], r["at"]), (_timed(doc, s)["time"], _timed(doc, r)["time"]))]
    near, share = min(apart) if s.get("stale") else apart[0], pl.word_overlap(s["what"], r["what"])
    if near > (REQUOTE_S if s.get("stale") else 0.0) or \
            _known(s["speaker"]) and _known(r["speaker"]) and not same_person(s["speaker"], r["speaker"]):
        return None
    accepted = "accepted" in (s["strength"], r["strength"])
    a, b = pl.content_words(s["quote"]), pl.content_words(r["quote"])
    if pl._bare(s["quote"]) == pl._bare(r["quote"]) and near <= SAME_PLACE_S and not accepted:
        return 0, -share, near
    if s["quote"] != r["quote"] and not (a and b and (a <= b or b <= a)) or \
            _differ_in_what(s["what"], r["what"]) or accepted and share < pl.UNTIMED_SHARE:
        return None
    return 1, -share, near


def _retire(doc: Doc, sid: str) -> None:
    """Mark what source SID said as its replaced version's: a card may hold the entry, so it stays."""
    for s in (s for a in doc["actions"] for s in _live(a) if s["source"] == sid):
        s.update(stale=True, offset=doc["sources"][sid]["offset"])


def _otherwise(s: Dict[str, Any], r: Dict[str, Any]) -> List[Dict[str, str]]:
    """What the source said in S's place, in an earlier version or reading, that R, taking it, does not: another thing,
    day or person."""
    return [b for b in s.get("before", []) + [{"what": s["what"], "due": s["due"], "who": _who(s)}]
            if _unsaid(b["what"], r["what"]) or b["due"] and (not r["due"] or pl.due_differs(b["due"], r["due"]))
            or b["who"] and not (_who(r) and same_person(b["who"], _who(r)))]


def _take(doc: Doc, source: Source) -> None:
    """One source's candidates into DOC. What it said before keeps its entry, and what no row says again stays as it was.

    `reads` are the readings that listed a sighting: two that one reading listed are two. `before` is what the source's
    earlier versions and readings said in a sighting's place, where that was another thing, day or person."""
    sid = _sid(source)
    facts = doc["sources"][sid]
    left = [dict({k: c.get(k) for k in ("strength", "who", "what", "due", "quote", "speaker")}, source=sid, at=c.get("time"),
                 reads=[]) for c in source["candidates"]]
    mine, listed = [s for a in doc["actions"] for s in a["seen"] if s["source"] == sid], []

    def becomes(s: Dict[str, Any], r: Dict[str, Any]) -> None:
        reads, before = s["reads"], _otherwise(s, r)
        s.clear()
        s.update(r, reads=reads, **({"before": before} if before else {}))
        left[:] = [x for x in left if x is not r]
        mine[:] = [x for x in mine if x is not s]
        listed.append(s)

    for s in list(mine):
        r = next((r for r in left if all(s[k] == r[k] for k in ("at", "quote", "what"))), None)
        if r is not None:
            becomes(s, r)
    if not left and all(set(x["reads"]) & set(y["reads"]) for x, y in itertools.combinations(listed, 2)):
        return
    facts["reads"] += 1
    ranked = [(_again(doc, s, r), i, j) for i, s in enumerate(mine) for j, r in enumerate(left)]
    for s, r in [(mine[i], left[j]) for i, j in pl.one_to_one([x for x in ranked if x[0] is not None])]:
        becomes(s, r)
    # each utterance of an entry takes one row, in the place of what the source's replaced version said there
    said, here = [_utterances(doc, a) for a in doc["actions"]], [_timed(doc, r) for r in left]
    ranked = [(pl.match_rank(_timed(doc, x, now), here[j]), (i, n), j) for i, us in enumerate(said)
              for j, r in enumerate(left) for n, there in _offers(doc, us, r) for x in there
              for now in ((False, True) if x.get("stale") else (False,))]
    for (a, u), r in [((doc["actions"][i], said[i][n]), left[j])
                      for (i, n), j in pl.one_to_one([x for x in ranked if x[0] is not None])]:
        old = next((x for x in u if x["source"] == sid and x.get("stale")), None)
        if old is None:
            a["seen"].append(r)
            left = [x for x in left if x is not r]
            listed.append(r)
        else:
            becomes(old, r)
    for r in left:
        doc["actions"].append({"key": _mint(doc, r), "seen": [r]})
    for s in listed + left:
        s["reads"] = s["reads"] + [facts["reads"]]


def _mint(doc: Doc, s: Dict[str, Any]) -> str:
    used = {k for a in doc["actions"] for k in [a["key"]] + a.get("was", [])}
    at, what, n = _timed(doc, s)["time"], s["what"], 1
    key = pl.action_key(doc["id"], _who(s), what, at)
    while key in used:
        n += 1
        key = pl.action_key(doc["id"], _who(s), f"{what} #{n}", at)
    return key


# ---------------------------------------------------------------- what an entry says

def _who(s: Dict[str, Any]) -> str:
    """Who does it: the one the candidate names, in the speaker's fuller spelling; the speaker where it names nobody."""
    who, speaker = _known(s["who"]), _known(s.get("speaker"))
    if speaker == FAR_END and _name(who) == _name(FAR_END):
        return FAR_END
    return speaker if speaker and (not who or same_person(who, speaker) and len(speaker) > len(who)) else who


def _differ_in_what(a: str, b: str) -> bool:
    wa, wb = pl.content_words(a), pl.content_words(b)
    return bool(wa - wb and wb - wa)


def _unsaid(was: str, shown: str) -> bool:
    """True when SHOWN does not say all of WAS: another thing, or two words and more left out ("... and call Ann")."""
    return _differ_in_what(was, shown) or len(pl.content_words(was) - pl.content_words(shown)) > 1


def _describe(doc: Doc, a: Dict[str, Any], people: People) -> None:
    """Work out A's own fields from its sightings. The lead is the best source's that has a time: its quote stands there."""
    seen = sorted(_live(a) or a["seen"], key=lambda s: KINDS.index(doc["sources"][s["source"]]["kind"]))
    lead = next((s for s in seen if _timed(doc, s)["time"] is not None), seen[0])
    whos = [(s["source"], *person(_who(s), people)) for s in seen if _who(s)]
    past = [s for s in a["seen"] if s["source"] not in {x["source"] for x in seen}]     # its replaced version's word alone
    heard = [(s["source"], x) for s in seen + past for x in s.get("before", []) + [s]]
    named = [(src, *person(_who(x), people)) for src, x in heard if _who(x)]
    role, who = whos[0][1:] if whos else ("unassigned", "")
    if role == "unassigned":
        fuller = next((w for w in whos if w[1] != "unassigned" and same_person(w[2], who)), None)
        role, who = fuller[1:] if fuller and all(same_person(w[2], who) for w in whos) else (role, who)
    if role == "guest" and not who:         # the far end, where a source of a lower rank names the guest
        who = next((n for _src, r, n in whos if r == "guest" and n), "")
    # a promise one source gives the owner, or nobody we can place, is never lost to another's guest, nor one that only
    # a vendor's notes give a name
    misplaced = bool(whos) and lead["source"] != "notes" and all(src == "notes" for src, _r, _n in whos)
    if role == "guest" and (misplaced or any(r != "guest" for _src, r, _n in named)):
        role = "unassigned"
    # a day the lead did not hear is shown as the other's word; the notes alone may have made it up
    due = next((s["due"] for s in [lead] + seen if s["due"] and (s is lead or s["source"] != "notes")), "")
    said = {
        "who": [(src, n) for src, _r, n in named if n and (misplaced or not who or not same_person(n, who))],
        "speaker": [(s["source"], s["speaker"]) for s in seen
                    if _known(s["who"]) and _known(s["speaker"])
                    and not same_person(*(person(s[k], people)[1] for k in ("who", "speaker")))],
        "due": [(src, x["due"]) for src, x in heard if x["due"] and (not lead["due"] or pl.due_differs(x["due"], due))],
        "what": [(src, x["what"]) for src, x in heard if _unsaid(x["what"], lead["what"])],
    }
    a.update(whose=role, who=who, what=lead["what"], due=due, quote=lead["quote"], time=_timed(doc, lead)["time"],
             strength="soft" if any(s["strength"] == "soft" for s in seen) else lead["strength"],
             gone=not _live(a),
             disagree=[{"field": f, "source": src, "said": v} for f, rows in said.items() for src, v in rows])


def _repeats(doc: Doc, s: Dict[str, Any], t: Dict[str, Any], people: People) -> bool:
    """True when S may say T over again: neither day nor person differs, and one's words hold the other's, or half of
    them are the same said minutes apart. Near each other, half is one verb for two people ("to Sam", "to Robert")."""
    one_clock = s["source"] == t["source"] and not s.get("stale") and not t.get("stale")
    a, b = pl.content_words(s["what"]), pl.content_words(t["what"])
    x, y = (s["at"], t["at"]) if one_clock else (_timed(doc, s)["time"], _timed(doc, t)["time"])
    far = None not in (x, y) and abs(x - y) > pl.NEAR_SECONDS
    alike = pl._norm(s["what"]) == pl._norm(t["what"]) or bool(a and b) and (
        a <= b or b <= a or far and pl.word_overlap(s["what"], t["what"]) >= pl.UNTIMED_SHARE)
    who = (_who(s), _who(t))        # near in time a microphone on speakers hears the far end too, far apart it does not
    if far and FAR_END in who and "owner" in (person(w, people)[0] for w in who):
        return False
    return alike and not pl.due_differs(s["due"], t["due"], loosely=True) and \
        (not _who(s) or not _who(t) or _may_be(_who(s), _who(t), people))


def _may_be_one(doc: Doc, a: List[Dict[str, Any]], b: List[Dict[str, Any]], people: People) -> bool:
    """True when A and B, the sightings of two utterances, may be one action no rule could pair: a promise said again, or
    one that no single reading of a source gave as two. One source's likeness is enough: another may have misheard. So is
    one place where two sources say the same: a row a weaker match took may leave its like an entry of its own."""
    def one(s: Dict[str, Any], t: Dict[str, Any]) -> bool:
        gap = _gap(_times(doc, [s]), _times(doc, [t]))
        return s["source"] != t["source"] and gap is not None and gap <= REQUOTE_S and \
            pl.content_words(s["what"]) == pl.content_words(t["what"]) and not pl.due_differs(s["due"], t["due"], loosely=True)
    if any(one(s, t) for s in a for t in b):
        return True
    both = [(s, t) for s in a for t in b if (
        set(s["reads"]) & set(t["reads"]) if s["source"] == t["source"] else
        not s.get("stale") and not t.get("stale") and _one_source(doc, s, t))]
    return any(_repeats(doc, s, t, people) for s, t in both or itertools.product(a, b)) or \
        not both and _near(_times(doc, a), _times(doc, b))


def merge(doc: Doc, sources: Iterable[Source], people: People, same: Iterable[Tuple[str, str]] = (),
          apart: Iterable[Tuple[str, str]] = ()) -> Tuple[Doc, List[Tuple[str, str]]]:
    """(DOC with SOURCES merged and the pairs settled, the pairs refused: an end does not exist, or the two hold a pair that is APART).

    A source is `sources_of`'s with `candidates`, rows as `promiselib.check` keeps them; `candidates` absent or None
    says nobody read it again: only its clock moves. SAME folds the newer entry into the older; APART is remembered."""
    doc, refused = copy.deepcopy(doc), []
    sources = sorted(sources, key=lambda s: (KINDS.index(s["kind"]), s.get("part") or ""))
    read = [s for s in sources if s.get("candidates") is not None]
    for s in sources:           # every clock first: a recording's candidates meet navigator's lines on the one clock
        sid, old = _sid(s), doc["sources"].get(_sid(s), {})
        if s in read or old.get("version") == s["version"]:
            if old and old["version"] != s["version"]:
                _retire(doc, sid)
            doc["sources"][sid] = dict({k: s.get(k) for k in ("kind", "part", "version", "offset", "length")},
                                       reads=old.get("reads", 0))
    unread = {(_sid(s), s["version"]) for s in sources if s not in read}
    for s in read:              # a file saved again without its captions
        sid = f"captions:{s.get('part')}"
        beside = doc["sources"].get(sid)
        if s["kind"] == "recording" and beside and beside["version"] != s["version"] and (sid, s["version"]) not in unread:
            _retire(doc, _sid(beside))
    for s in read:
        _take(doc, s)
    for folds, pairs in ((False, apart), (True, same)):
        for x, y in pairs:
            ends = [[n for n, a in enumerate(doc["actions"]) if k in [a["key"]] + a.get("was", [])] for k in (x, y)]
            at = sorted({n for end in ends for n in end})
            if len(at) != 2:
                if not (folds and all(ends) and x != y):        # they are one already
                    refused.append((x, y))
                continue
            old, new = (doc["actions"][n] for n in at)
            mine, other = ({a["key"], *a.get("was", [])} for a in (old, new))
            if folds and any(p in mine and q in other or p in other and q in mine for p, q in doc["apart"]):
                refused.append((x, y))
            elif folds:
                doc["actions"].remove(new)
                old["seen"] += new["seen"]
                old["was"] = old.get("was", []) + [new["key"]] + new.get("was", [])
                for k, v in new.items():
                    old.setdefault(k, v)            # what a later step wrote on it, a card's state above all
            elif [old["key"], new["key"]] not in doc["apart"]:
                doc["apart"].append([old["key"], new["key"]])
    said = [_utterances(doc, a) for a in doc["actions"]]
    now = {k: a["key"] for a in doc["actions"] for k in [a["key"]] + a.get("was", [])}
    settled = {frozenset((now.get(x), now.get(y))) for x, y in doc["apart"]}
    for n, a in enumerate(doc["actions"]):
        _describe(doc, a, people)
        a["waits"] = [o["key"] for o, before in zip(doc["actions"][:n], said) if frozenset((o["key"], a["key"])) not in settled
                      and any(_may_be_one(doc, u, v, people) for u in before for v in said[n])]
    return doc, refused


# ---------------------------------------------------------------- the file

def ledger_path(state_dir: Path, rec_id: str) -> Path:
    return _sibling("reccutlib").work_dir(state_dir, rec_id) / "actions.json"


def read_ledger(state_dir: Path, rec_id: str) -> Doc:
    """The meeting's ledger, a new one where none was written."""
    try:
        doc = json.loads(ledger_path(state_dir, rec_id).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"id": rec_id, "sources": {}, "apart": [], "actions": []}
    except (OSError, ValueError, RecursionError):
        doc = None
    if not isinstance(doc, dict) or doc.get("id") != rec_id or not isinstance(doc.get("sources"), dict) or \
            not all(isinstance(doc.get(k), list) for k in ("apart", "actions")) or \
            not all(isinstance(a, dict) and isinstance(a.get("key"), str) and isinstance(a.get("seen"), list) and a["seen"]
                    and all(isinstance(s, dict) and s.get("source") in doc["sources"] for s in a["seen"])
                    for a in doc["actions"]):
        raise LedgerError(f"the ledger of {rec_id} cannot be read: nothing was merged")
    return doc


def merge_state(state_dir: Path, rec_id: str, sources: Iterable[Source], people: People,
                same: Iterable[Tuple[str, str]] = (), apart: Iterable[Tuple[str, str]] = ()
                ) -> Tuple[Doc, List[Tuple[str, str]]]:
    """`merge` on the ledger of the owner's own meeting, under the state lock; the file is replaced whole, and only
    where something changed. A source of a part saved again since it was read is left out: the next pass reads the new."""
    cut = _sibling("reccutlib")
    rec = cut._rec()
    with rec._locked(state_dir):
        row = cut._load_own_row(state_dir, rec_id)[1]
        versions = {p["part_id"]: str(p["version"]) for p in row.get("parts") or ()}
        sources = [s for s in sources if not s.get("part") or s["version"] == versions.get(s["part"])]
        before = read_ledger(state_dir, rec_id)
        doc, refused = merge(before, sources, people, same, apart)
        doc = json.loads(json.dumps(doc))
        if doc != before:
            rec.write_json_0600(ledger_path(state_dir, rec_id), doc)
    return doc, refused
