"""The owner's letter and a condition: `B - <words>` picks B, its words a condition, once a judge says so.

The owner decided "letter-and-note: A" (2026-12-13): an answer like `B - but the confidential sessions should still
show up on the account …` picks B, the words its condition, instead of reopening the item. A word-list matcher was
built for it and pulled before landing: three review rounds each found refusals it read as picks ("B - but I'm against
the idea", "B - put it on hold", "B - the worst of the three") and real conditions it refused ("B - with no manual
steps"). A free-text matcher that grants a permission leaks one way per review round (traps-guards), so no list of
words here ever grants a pick. Two layers instead:

1. A closed shape, in code (`shape`): a listed capital, a spaced hyphen or en dash, then words, on one of the owner's
   own roads (the box, a chat tap's typed `Other —`, the owner's chat quote; never a skipper's relay, a yolo take or a
   `Pick: any` item). The shape only ever narrows: a question mark, another listed letter, a lone lowercase letter or
   an em dash (where the closed classifier's hundred refusal cases live: "B — god no", "B: against") reads as today.
2. A judge, the `keel.letter-condition` gate row (Jev, a version in TAKES), asked four plain questions about that one
   answer alone (QUESTIONS; one answer per Jev state, so a verdict never depends on the answers beside it), the
   probabilities combined here in code (`decide`): a pick only where the owner clearly goes ahead with the named option
   and the words neither turn it down, put it off nor mix in another option.

The verdict lives in git, not on a host (review round 1: a per-host store let two hosts read one commit two ways). An
intake road that has a yes writes intake's `> **Picked.** B, … (judged <grant>) …` line under the item (JUDGED_REPLY);
every reader (`pick_of` on any host, the Stop lint, `nopick_holds`' walk, the board) reads that line and nothing else.
The grant is a hash of the letter, the words and the options (`grant`), so a changed answer or option never inherits
it, and a line typed by hand grants only with the hash computed: an accident cannot, and an agent that computes it is
the same trust as one writing intake's other lines (keel's README: the hold stops a builder by mistake, not by intent).
The per-host store (STORE) is a cache only: a path whose sole registered key is its label never asks twice, any other path
asks again at each intake. Its key also holds the questions, the row's provider and model and the repo, so any change of
those asks again.

It fails closed. Only an intake road asks (`keel pull` and its fast-forward release, `sheep pull --write` and the
lookout's plumb of it, `keel light`, `merge --write`, `keel conditions <doc> --judge`); `keel held` and the lookout's
classification read only. Every answer intake could not judge yes is reopened as any none is (review round 2: a
pending answer with no line held nothing once a session's commit or /finish's curation took the owner's commit away),
and a later judged yes of the owner's own answer lifts it (keel's released_picks writes the judged line). `refusal`
says why an answer is not judged, and whether that is final here — the fence (a guarded or confidential repo, by its
name and its whole path), an off row, a row on a model outside TAKES: the reopen then says this repo's words go to no
judge, so the owner answers with the letter alone, the condition in a comment — or passing (no gate tool, a key the
process cannot read, a vendor error, a reply short of an item), where a later intake may judge. A verdict short of
either threshold is a judged no. `keel conditions bench` runs the corpus (bench/letter-conditions.jsonl) through the
live row (it spends).
"""
import concurrent.futures
import datetime as dt
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import time


SITE = "keel.letter-condition"
STORE = "letter-conditions.json"
# the Jev versions a verdict is taken from: the corpus was benched on these (the runs and their counts: keel's CHANGELOG,
# keel-letter-condition); another model's answer is no verdict, and a row set to one is not asked at all (review round 1)
TAKES = ("jev-1.14.0",)
VERSION = 3            # vetted labels replace leaf names; retire every pre-vet cache entry
GRANT_VERSION = 1      # the grant's shape: a change re-judges every answer and voids every line written before it
KEEP = 2000            # cached verdicts kept, newest first
RETRY_AFTER = 3600     # an unattended caller (the lookout's plumb) skips an answer whose judging erred within the hour
TIMEOUT = 60           # one call's bound, seconds; one attempt
WORDS_MAX = 800        # longer words are no condition this road reads: none, as today
WORKERS = 8
BENCH = Path(__file__).resolve().parent.parent / "bench" / "letter-conditions.jsonl"
# the letter, then a spaced hyphen or en dash (a typed " - " an editor may turn into " – "), then the words
SHAPE_RE = re.compile(r"^[*_]{0,2}([A-Z])[*_]{0,2}[ \t]+[-–][ \t]+(?=\S)(.+)$", re.S)
DASH_RE = re.compile(r"[ \t][-–][ \t]")   # the cheap test before the shape: the same separator SHAPE_RE takes
LOWER_LETTER_RE = re.compile(r"(?<![\w'’-])([a-z])(?![\w'’-])")
GRANT_RE = re.compile(r"\(judged ([0-9a-f]{16})\)")
# a key the process cannot read is no failure of the answer: never stored, so the next caller that can read it asks
KEY_ERROR_RE = re.compile(r"TYPESAFE_API_KEY|\.env(?:\.fallback)? unreadable", re.I)
# Nouls, one judgment each (the typesafe skill: the decision is code's, the judgments Jev's)
ACCEPT_MIN = 0.8       # P(the owner goes ahead with the named option) at least this
AGAINST_MAX = 0.3      # P(each of the three objections) at most this
CONTEXT = ("A project owner answers decisions in design documents. Each decision lists options by letter (A, B, C …). "
           "The owner answered one by typing the letter of an option, a hyphen and some words. Each item gives the "
           "decision's options, the owner's whole answer, the option the letter names, the other listed options and "
           "the words after the letter.")
QUESTIONS = {
    "accepts": ("Does the owner choose the named option?",
                {"yes": "The owner goes ahead with the named option; the words after the letter add a requirement, a "
                        "constraint, a step or a reason for how it is done.",
                 "no": "The owner turns the named option down, doubts it, puts the decision off, asks a question about "
                       "it, or wants a different option."}),
    "rejects": ("Do the words after the letter say the named option is a bad choice?",
                {"yes": "The words refuse the option, call it wrong, risky, too costly or the worst one, or say the owner "
                        "is against it or does not like it.",
                 "no": "The words accept the option and only say how it should be done or what it must include."}),
    "defers": ("Do the words after the letter put the decision off?",
               {"yes": "The words ask to wait, to hold it, to discuss it first or to decide later, or say it is "
                       "undecided.",
                "no": "The words decide now. A point in the work the option should wait for, such as another step "
                      "landing first, is part of how it is done, not putting the decision off."}),
    "mixes": ("Do the words after the letter bring in one of the other listed options, or a part of one?",
              {"yes": "The words prefer one of other_options, say the answer is one of them, or ask to take something "
                      "of one of them (its tool, its schedule, its approach) into the named option. They may name it by "
                      "its letter, by words from its text, or as the other one, the first or the last.",
               "no": "The words add requirements of their own to the named option and take nothing from other_options; "
                     "a thing they mention that none of other_options is about (other hosts, tests, a login) is no "
                     "other option."}),
}
# intake's line for a judged yes: a `Picked.` line (PICKED_RE), so reopened() and nopick_holds read it as a take-in
JUDGED_REPLY = ("> **Picked.** %s, the words after it its condition (judged %s) — %s's Answer, read by the %s row and "
                "taken in: no reopen holds the step after %s")
_CACHE = {}


def _words_of(k, answer):
    """The owner's typed words with a leading `Other —` or `D1:` stripped, as `_own_pick` strips them."""
    a = k.PICK_OTHER_RE.sub("", (answer or "").strip(), count=1)
    return k.PICK_ITEM_PREFIX_RE.sub("", a, count=1).strip()


def shape(k, answer, letters):
    """(letter, words) of an owner's answer in the closed shape (the module's layer 1), else None. Only narrows:
    anything outside it reads as it did before this rule."""
    m = SHAPE_RE.match(_words_of(k, answer))
    if not m or m.group(1) not in letters:
        return None
    letter, words = m.group(1), " ".join(m.group(2).split())
    if len(words) > WORDS_MAX or not re.search(r"[A-Za-z]{2}", words) or "?" in words:
        return None   # no words, a question ("B - why?"), or more than a condition
    if k._refs(words, letters, skip=letter):
        return None   # another listed letter named ("A - with C", "B - with A's cron"): never one option's pick
    lows = [x.upper() for x in LOWER_LETTER_RE.findall(words)
            if x.upper() in letters and x.upper() != letter and x not in ("a", "i")]
    if lows:
        return None   # "B - prefer c": a lowercase letter naming another option ("a" and "i" are words)
    return letter, words


def _opts(options):
    return [[str(x), " ".join(str(t or "").split())] for x, t in options]


def grant(letter, words, options):
    """The grant a judged line carries: a hash of what was judged, which every reader computes from the text alone."""
    raw = json.dumps([GRANT_VERSION, SITE, letter, words, _opts(options)], ensure_ascii=False)
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def candidate(k, answer, options):
    """(letter, words, grant) of an owner's answer in the closed shape, else None."""
    hit = shape(k, answer, [x for x, _ in options])
    return (hit[0], hit[1], grant(hit[0], hit[1], options)) if hit else None


def read(k, answer, options, letters, judged):
    """The letter an owner's answer picks by a judged line under its item (`judged`: the grants parse read there),
    else None. Text alone: no store, no network."""
    if not judged or not DASH_RE.search(answer or ""):
        return None
    c = candidate(k, answer, options)
    return c[0] if c and c[2] in judged else None


def cache_key(letter, words, options, source, row):
    """The cache's key: the grant's inputs and everything else that may change a verdict (the questions, the context, the
    thresholds, the row's provider and model, the repo), never their text in the file (a cache of a guarded repo's words
    would sit outside its fence: traps-guards)."""
    raw = json.dumps([VERSION, SITE, ACCEPT_MIN, AGAINST_MAX, CONTEXT, QUESTIONS, (row or {}).get("provider"),
                      (row or {}).get("model"), source, letter, words, _opts(options)], ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(raw.encode()).hexdigest()


def _path(k):
    return Path(k.state_dir()) / STORE


def _load(k):
    """The cache as {key: row}, read again only when the file changed; {} when it is absent or does not read."""
    p = _path(k)
    try:
        st = p.stat()
    except OSError:
        return {}
    sig = (str(p), st.st_mtime_ns, st.st_size)
    if _CACHE.get("sig") != sig:
        try:
            rows = json.loads(p.read_text())
        except (OSError, ValueError):
            rows = {}
        _CACHE.update(sig=sig, rows=rows if isinstance(rows, dict) else {})
    return _CACHE["rows"]


def _save(k, new):
    """Merge `new` rows into the cache under an exclusive lock (two intakes at once never drop each other's rows),
    newest KEEP kept."""
    p = _path(k)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(str(p) + ".lock", "a") as lk:
            fcntl.flock(lk.fileno(), fcntl.LOCK_EX)
            try:
                rows = json.loads(p.read_text())
                rows = rows if isinstance(rows, dict) else {}
            except (OSError, ValueError):
                rows = {}
            rows.update(new)
            if len(rows) > KEEP:
                rows = dict(sorted(rows.items(), key=lambda kv: str(kv[1].get("at") or ""), reverse=True)[:KEEP])
            tmp = p.with_name("%s.%d.tmp" % (p.name, os.getpid()))
            tmp.write_text(json.dumps(rows, indent=0, sort_keys=True))
            os.replace(str(tmp), str(p))
    except OSError as e:
        print("keel: the letter-condition cache was not written (%s)" % e, file=sys.stderr)
    _CACHE.clear()


def _item(letter, words, answer, options):
    """One answer's Jev state: named fields, the options by letter, the answer whole (typesafe: the state a person would
    read, nothing else)."""
    clean = lambda s: " ".join(str(s or "").split()).replace('"', "'")   # noqa: E731
    named = next((t for x, t in options if x == letter), "")
    # the other options by name (bench row 39, 2026-12-15: "B - with the other road's cron" read as a plain condition
    # while only `options` named them): the mixes question asks about this field
    return {"options": {x: clean(t) for x, t in options}, "answer": clean(answer),
            "named_option": "%s — %s" % (letter, clean(named)),
            "other_options": {x: clean(t) for x, t in options if x != letter}, "words_after_the_letter": clean(words)}


def decide(got):
    """The pick from one answer's four results ({question: {label, p}}), in code: the owner goes ahead with the named
    option (p at least ACCEPT_MIN) and no objection is likely (each p at most AGAINST_MAX). None (no verdict) where any
    result lacks a probability: a reply missing the item is a failure, never a no."""
    ps = {}
    for q in QUESTIONS:
        p = (got.get(q) or {}).get("p")
        if not isinstance(p, (int, float)) or p != p:
            return None
        ps[q] = float(p)
    return ps["accepts"] >= ACCEPT_MIN and all(ps[q] <= AGAINST_MAX for q in QUESTIONS if q != "accepts")


def _ask(gate, items, source, caller, prior):
    """{(id, question): classify's result or the exception}: one call per answer and question, one answer per Jev state,
    all at once."""
    def one(n, q):
        ask, labels = QUESTIONS[q]
        try:
            return gate.classify(SITE, {n: items[n]}, ask, labels, context=CONTEXT, source=source, caller=caller,
                                 timeout=TIMEOUT, attempts=1, prior=prior)
        except Exception as e:   # cq: broad-except any failure is no verdict (GateError, GateOff, a vendor down, no key): fail closed
            return e
    jobs = [(n, q) for n in items for q in QUESTIONS]
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(WORKERS, len(jobs))) as ex:
        futs = {j: ex.submit(one, *j) for j in jobs}
        return {j: f.result() for j, f in futs.items()}


def refusal(k, source, where=None):
    """(why, final, gate, row): why this repo's answers reach no judge here (None where the row is asked), and whether
    that is final — the fence on the repo's name `source` or the whole path `where` (a mirror inside a guarded
    checkout), an off row (an off row that fails too), a row on a model outside TAKES: no retry or later intake changes
    it until the owner changes the config, so the reopen says to answer with the letter alone (review round 2). A fence
    that does not read (keel's fence_stands), no gate tool or no core is passing: a later intake, another host, may judge.
    SOURCE is an old repo identity; memo paths belong in judge's separate raw_source. Asks no model."""
    if isinstance(source, os.PathLike) or (source and (source.startswith(("/", "./", "../", "~")) or source in (".", ".."))):
        return "not judged: a repo identity is required, not a memo path", False, None, None
    for name in (source, str(where) if where else None):
        fence = k.never_mirrored(name, "") if name else None
        if fence:
            return "not judged: %s" % fence[:160], k.fence_stands(fence), None, None
    try:
        gate = k._gate()
    except Exception as e:   # cq: broad-except no core, no gate tool: not judged here, a later intake may
        return "not judged: %s" % str(e)[:160], False, None, None
    try:
        row = gate.resolve(SITE)
    except Exception as e:   # cq: broad-except an off row that fails (GateOff) is final; a table that will not read passes
        return "not judged: %s" % str(e)[:160], type(e).__name__ == "GateOff", None, None
    if row is None:
        return "not judged: the %s row is off" % SITE, True, None, None
    if row.get("provider") != "jev" or row.get("model") not in TAKES:
        return ("not judged: the %s row answers on %s %s, not a benched version (%s)"
                % (SITE, row.get("provider"), row.get("model"), ", ".join(TAKES))), True, None, None
    return None, False, gate, row


def judge(k, pairs, source, where=None, caller="keel letter-condition", now=None, force=False, retry=True, call=True,
          raw_source=None):
    """The verdicts for every answer of `pairs` [(answer, options)] in the closed shape: from the cache, else from one
    round of the gate's calls (`call` False: the cache alone), each new verdict cached. Returns {"judged": n asked,
    "picked": n yes, "verdicts": {grant: bool}, "p": {grant: {question: p}}, "why": reason or None, "final": bool}, which
    an intake road hands mark_nopicks as `judged`: no verdict outlives its call (review round 2: a process-wide store
    carried an open repo's yes into a guarded repo's take-in). Asks nothing where `refusal` says so ("final" its
    word). A failure is cached only when it is no key error, and skipped within RETRY_AFTER only where `retry` is False
    (an unattended plumb); `force` asks whatever the cache holds. SOURCE keeps the previous veto; RAW_SOURCE is the
    unresolved memo or worktree. The shared vet runs before every cache read, read-only polls included; only paths
    with one key equal to their label cache verdicts. Other paths keep an opaque row for a failure alone, never for a
    verdict: a retry after one asks again."""
    now = now if now is not None else time.time()
    rep = {"judged": 0, "picked": 0, "verdicts": {}, "p": {}, "why": None, "final": False}
    todo = {}
    for answer, options in pairs:
        c = candidate(k, answer, options)
        if c:
            todo.setdefault(c[2], (c, answer, options))
    if not todo:
        return rep
    why, final, gate, row = refusal(k, source, where)
    if why:
        return dict(rep, why=why, final=final)
    src = k._abs_raw(raw_source) if raw_source is not None else source
    try:
        _, named = gate._vet(row, src, None, prior=source)
    except Exception as e:   # cq: broad-except missing modern vet or unread policy: no cache hit or send this pass
        refused = getattr(e, "refused", None)
        label = refused.named.label if refused is not None else None
        return dict(rep, why="not judged for %s: %s" % (label or "?", str(e)[:160]),
                    final=refused is not None and not refused.torn)
    label = named.label or "?"
    if raw_source is not None:
        try:
            target = Path(src).resolve()
            why, final, _, _ = k.condition_fence(target if target.is_dir() else target.parent)
        except (OSError, ValueError, RuntimeError) as e:
            why, final = "not judged for %s: %s" % (label, type(e).__name__), False
        if why:
            return dict(rep, why=why, final=final)
    cacheable = raw_source is None or named.keys == (named.label,)
    cache_source = label if cacheable else [label, hashlib.sha256(os.fsencode(os.path.realpath(named.checkout or src))).hexdigest()]
    store, ask = _load(k), {}
    for g, (c, answer, options) in todo.items():
        ck = cache_key(c[0], c[1], options, cache_source, row)
        hit = store.get(ck) if not force else None
        if cacheable and isinstance(hit, dict) and isinstance(hit.get("pick"), bool):
            rep["verdicts"][g] = hit["pick"]
        elif isinstance(hit, dict) and not retry and now - float(hit.get("failed") or 0) < RETRY_AFTER:
            continue
        else:
            ask[g] = (ck, _item(c[0], c[1], answer, options))
    if not ask or not call:
        return rep
    ids = {str(n): g for n, g in enumerate(ask, 1)}
    res = _ask(gate, {n: ask[g][1] for n, g in ids.items()}, src, caller, source)
    for r in res.values():
        refused = getattr(r, "refused", None)
        if refused is not None:   # a fresh policy refusal voids this pass, even beside an earlier vendor failure
            return dict(rep, verdicts={}, p={}, why="not judged for %s: %s" % (label, str(r)[:160]),
                        final=not refused.torn)
    at = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    out, why = {}, None
    for n, g in ids.items():
        got, bad = {}, None
        for q in QUESTIONS:
            r = res[(n, q)]
            if r is None:
                bad = "the %s row is off" % SITE
            elif isinstance(r, Exception):
                bad = "%s: %s" % (type(r).__name__, str(r)[:160])
            elif r.get("model") not in TAKES:
                bad = "answered by %s, not a benched version" % r.get("model")
            else:
                got[q] = (r.get("items") or {}).get(n) or {}
            if bad:
                break
        pick = None if bad else decide(got)
        if pick is None:
            why = why or bad or "a reply without the answer's probabilities"
            if not KEY_ERROR_RE.search(why) and "row is off" not in why:
                out[ask[g][0]] = {"failed": now, "at": at}
            continue
        rep["verdicts"][g] = pick
        rep["p"][g] = {q: got[q].get("p") for q in QUESTIONS}   # the bench's columns: what each question answered
        rep["judged"] += 1
        rep["picked"] += pick
        if cacheable:
            out[ask[g][0]] = {"pick": pick, "at": at, "p": rep["p"][g], "model": res[(n, "accepts")].get("model")}
        elif ask[g][0] in store:   # an earlier failure's hold ends with a verdict, which itself is not kept
            out[ask[g][0]] = {"failed": 0, "at": at}
    if out:
        _save(k, out)
    if why:
        rep["why"] = "not judged for %s: %s" % (label, why)
    return rep


def register(sub):
    p = sub.add_parser("conditions", help="the owner's `B - <words>` answers: each one's reading (picked, judged no, "
                                          "pending); --judge asks the keel.letter-condition row and takes a yes in "
                                          "(it spends); bench runs the corpus through it")
    p.add_argument("doc", help="a doc, or `bench`")
    p.add_argument("--judge", action="store_true", help="judge the doc's pending answers now and write intake's lines")
    p.add_argument("--json", action="store_true")


def _bench(k, as_json):
    """`keel conditions bench`: every corpus answer through the shape and the live row, each alone in its Jev state as
    intake asks it, in a cache of its own and with the cache's verdicts never reused; a false pick is the number that
    matters."""
    abc = [("A", "one road"), ("B", "another road"), ("C", "a third way")]
    rows = [json.loads(l) for l in BENCH.read_text().splitlines() if l.strip()]
    for r in rows:
        r["answer"] = r["answer"].replace("{owner}", k.OWNER)
        r["words"] = k.condition_words(r["answer"])
    with_store = os.environ.get("MEMO_STATE_DIR")
    import tempfile
    with tempfile.TemporaryDirectory() as d:   # a cache of its own: the bench never writes this host's verdicts
        os.environ["MEMO_STATE_DIR"] = d
        try:
            rep = judge(k, [(r["words"], abc) for r in rows if r["words"] is not None], "regatta",
                        caller="keel conditions bench", force=True)
        finally:
            if with_store is None:
                os.environ.pop("MEMO_STATE_DIR", None)
            else:
                os.environ["MEMO_STATE_DIR"] = with_store
    for r in rows:
        c = candidate(k, r["words"], abc) if r["words"] is not None else None
        v = rep["verdicts"].get(c[2]) if c else None
        r["state"] = "shape" if not c else ("unjudged" if v is None else "yes" if v else "no")
        r["p"] = rep["p"].get(c[2]) if c else None
        judged = {c[2]} if c and v else set()
        r["read"] = "letter" if k.pick_of(r["answer"], abc, judged=judged)[0] == "letter" else "none"
    false_pick = [r for r in rows if r["read"] == "letter" and r["intended"] == "none"]
    missed = [r for r in rows if r["read"] == "none" and r["intended"] == "letter"]
    if as_json:
        print(json.dumps({"rows": rows, "false_picks": len(false_pick), "missed": len(missed), "of": len(rows),
                          "why": rep["why"]}, ensure_ascii=False, indent=1))
        return 0
    for r in rows:
        print("%3s %-6s %-6s %-8s %s%s" % (r["n"], r["intended"], r["read"], r["state"], r["answer"][:70],
                                         "" if r["read"] == r["intended"] else "   <-"))
    print("bench: %d of %d as intended; false picks %d, conditions missed %d%s"
          % (len(rows) - len(false_pick) - len(missed), len(rows), len(false_pick), len(missed),
             "; " + rep["why"] if rep["why"] else ""))
    return 0


def run(k, a):
    if a.doc == "bench":
        return _bench(k, a.json)
    p, top, _branch, rel, _ = k.locate(a.doc, github=False)
    text = p.read_text()
    shaped = {it["id"] for it in k.parse(text)[1] if k.condition_state(it) is not None}
    # --judge takes in the owner's answers only (review round 2): an answer a session's commit, or an edit not yet
    # committed, gave last is read as today's none, its words never judged into a grant
    others = k.unowned_answers(top, rel, text)
    others = shaped if others is None else others
    rep = k.judge_conditions(top, k.condition_pairs(text, shaped - others if a.judge else None), call=a.judge,
                             raw_source=k._abs_raw(a.doc))
    if a.judge:   # an intake road: a yes takes its line in, else the reopen, as pull would (written, not committed)
        new, nopick, picked = k.mark_nopicks(text, shaped, others=others, judged=rep)
        if new != text:
            p.write_text(new)
            text = new
        for what, ids_ in (("picked", picked), ("reopened", nopick)):
            if ids_:
                print("%s: %s (written, not committed)" % (what, ", ".join(ids_)))
    verdicts, final = (rep or {}).get("verdicts") or {}, bool((rep or {}).get("final"))
    rows = []
    for it in k.parse(text)[1]:
        st = k.condition_state(it)
        if st is None:
            continue   # out of the shape, or a pick the closed shapes read alone
        cls, letter = k.item_pick_of(it)
        if cls == "letter":
            rows.append({"id": it["id"], "reading": "picked", "pick": letter})
            continue
        v = verdicts.get(st[2])
        # a session road's take-in is judged at take-in or not at all (review round 3): never "pending" for it
        rows.append({"id": it["id"], "pick": None, "reading": "none: a session's commit gave it, not judged"
                     if it["id"] in others else "judged yes" if v else "judged no" if v is False
                     else "none: no judge reads this repo here" if final else "pending"})
    if a.json:
        print(json.dumps({"doc": rel, "items": rows, "judge": rep}, indent=1))
        return 0
    for r in rows:
        print("  %s  %s%s" % (r["id"], r["reading"], " (%s)" % r["pick"] if r["pick"] else ""))
    if not rows:
        print("%s: no answer of the letter-and-condition shape" % rel)
    return 0   # a judge's refusal is on stderr already (judge_conditions)
