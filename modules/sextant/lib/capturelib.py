"""Private filing bindings for idea-start S13. An inbox road and model attribution grant nothing.

The import binding and independent Voice Memos library establish audio identity only.
Writable cache assertions cannot bind that audio to a note or its original clause: those memos ask.
An editor act goes out with its drop's binding: helm judges it by idea-entry S10's attended proof. Board token proof alone
is never owner evidence. The host an editor act names (S29) is a hint of where helm asks for that proof, never evidence.
"""
import datetime as dt
import hashlib
import json
import re
import shutil
import signal
import sqlite3
import tempfile
import unicodedata
from pathlib import Path

import startword


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def from_copy(path, read):
    """(READ's answer over a private read-only copy, the copy's digest): never a later read of the inbox name."""
    with tempfile.TemporaryDirectory(prefix="sparks-input-") as scratch:
        source = Path(scratch) / ("input" + path.suffix)
        shutil.copyfile(path, source)
        consumed = sha(source)
        source.chmod(0o400)
        result = read(source)
        if sha(source) != consumed:
            return (None, "the input changed as it was read"), None
        return result, consumed


def config_id(cfg):
    speaker = str(cfg.get("speaker") or "").strip().lower()
    people = cfg.get("people") if isinstance(cfg.get("people"), list) else []   # as load_config reads it: filing had its answer
    return [str(Path(cfg.get("in") or cfg.get("inbox")).expanduser()), speaker,
            sorted({str(p).strip().lower() for p in people} - {""} | {speaker} - {""}),
            cfg.get("starts") is True, cfg.get("source") or "voice memo"]


def list_mark(said):
    """True where SAID's last word may be a list's mark: it holds a digit, or is one letter or a small roman numeral, in
    any script and whatever stands around it (`3.`, `c)`, `1a.`, `#1.2.`, `a.hold b.`). "Raise the cap to 50." reads the
    same, and asks: telling the two apart let a label through each time it was tried, and a wrong ask costs one tap."""
    last = re.search(r"(\w+)\W*\Z", said)
    return bool(last) and (len(last[1]) == 1 or bool(re.search(r"\d", last[1])) or bool(re.fullmatch(r"[ivx]+", last[1], re.I)))


# words whose "." ends no sentence: a start word after one stands inside its sentence. One letter (`i.e.`) asks by list_mark.
ABBREVIATED = re.compile(r"(?<!\w)(?:vs|cf|etc|aka|incl|excl|resp|viz|approx|no|nos|nr|fig|figs|eq|sec|ch|vol|pp|ed|eds|al|ex|misc|max|min"
                         r"|dept|est|esp|ext|ref|refs|orig|prev|temp|dr|mr|mrs|ms|prof|st|jr|sr|inc|ltd|co|corp|eg|ie|ca)\s*\.\Z", re.I)


# a quote, a bracket or an emphasis mark, bar an apostrophe or an inch mark straight after its word or number, snake_case
# and 2*3
MARKED = re.compile(r"[`()\[\]{}\u201c\u201d\u201e\u2018\u201a\u00ab\u00bb\u2039\u203a\u300c-\u300f]|~~|(?<!\w)['\u2019]"
                    r"|(?<!\d)\"|(?<!\w)_|_(?!\w)|(?<!\d)\*|\*(?!\d)"
                    r"|[\u00b4\uff02\uff07]|(?<!\d)[\u2032\u2033]|(?<!\S)>(?=\s)|==")   # `> ` opens a pasted quote; 5 > 3 asks too
PLAIN = frozenset(".,!?;:-/%&+#@$<>~=_*'\"\u2019\u2032\u2033\u2010\u2011\u2013\u2014\u2026")   # MARKED still judges some by place


def marked(said):
    """True where SAID holds such a mark, or any character that is no letter, digit, space or PLAIN mark. What is allowed is
    listed, never what is refused: each list of quote marks missed one (Hebrew's, an ornament, a modifier letter)."""
    return bool(MARKED.search(said)) or any(
        not (c in PLAIN or c.isspace() or unicodedata.category(c)[0] in "LMN" and not "\u02b0" <= c <= "\u02ff") for c in said)


def own_clause(text, templates, when):
    """True for one start word that stands as the text's own last sentence. Any other place may be talk about the
    word (a label in a list, a question, a word taken back), and capture cuts it before anyone reads the note: ask."""
    hit = startword.parse(text, templates, when)
    if not hit["found"] or hit["strength"] != "clause" or hit["when"] == "unparsed":
        return False
    heads = [startword._template_head(t) for t in templates]   # its words alone, as the parser compares them
    matches = list(re.finditer(r"(?<![\w-])(?:" + "|".join(r"[\s\W]+".join(map(re.escape, h)) for h in heads if h)
                               + r")(?![\w-])", text, re.I))
    # A quoted button label after ':' parses as a clause too. Only a plain boundary qualifies.
    at = text.find(hit["raw"])
    prefix, after = text[:at].rstrip(" \t\r"), text[at + len(hit["raw"]):]
    broken = any(not startword._is_protected_break(hit["raw"], m.start())
                 for m in re.finditer(r"[!?\r\n]|\.(?!\d)", hit["raw"]))
    # A closing quote or bracket is no clause break, so it stays in RAW: the word is quoted, not said.
    quoted = (not hit["raw"][-1].isalnum() or re.search(r"[\"\u201c\u201d\u2018\u00ab\u00bb()\[\]{}`*]", hit["raw"])
              or marked(hit["raw"]))
    said = prefix.rstrip()   # the last of a list, a line a colon opens, or what a trailing-off sentence names is a label
    # A mark before the word asks, closed or not: which one closes which was guessed wrong each time it was tried.
    label = re.search(r"[:,;\-\u2013\u2014\u2026][\s.!?]*\Z", said) or re.search(r"(?:\.\s*\.|\u2026)\W*\Z", said) \
        or list_mark(said) or marked(said) or ABBREVIATED.search(said)
    return len(matches) == 1 and matches[0].start() == at and not broken and not quoted and not label \
        and (not prefix or prefix[-1] in ".!?\n" and text[at - 1].isspace()) and not after.strip(" \t\r\n.!;")


def meant(text, templates, when):
    """The times TEXT's start word may mean: read at the file's minute, or at the five before it. helm fixes a relative
    time to the moment Enter was pressed, and may take that long to drop the file (120 seconds to its own start, then a
    lock and the drop); a rewritten sidecar shifts it no further."""
    at = when.replace(second=0, microsecond=0)
    return {startword.parse(text, templates, at - dt.timedelta(minutes=k))["when"] for k in range(6)}


def remember(sp, path, outs, text, stamp, when, red, input_sha, drop_meta=None):
    """Bind one exact filed note to the bytes it was made from. Saved by Sparks with its ordinary processed record."""
    if len(outs) != 1:
        return None
    try:
        rec = dict(rel=sp.stable_rel(outs[0]), note_sha256=sha(outs[0]), file_sha256=input_sha,
                   drop_file=path.name, drop_path_sha256=hashlib.sha256(str(path.resolve()).encode("utf-8", "surrogatepass")).hexdigest(),
                   start=startword.parse_stamp(stamp), config=config_id(sp.CFG),
                   clean=not (red and red["ids"]) and own_clause(text, sp.start_word_templates(), when),
                   timed=(startword.parse_stamp(stamp) or {}).get("when") in meant(text, sp.start_word_templates(), when),
                   recording=None, host=(drop_meta or {}).get("host"), host_path_sha256=(drop_meta or {}).get("path_sha256"))
        imported = read_imports(sp.STATE)
        proof = imported.get(path.name, {})
        if proof.get("sha256") == rec["file_sha256"]:
            rec["recording"] = proof.get("recording")
        return rec
    except (OSError, ValueError, TypeError, AttributeError):
        return None  # no evidence never prevents filing


def read_imports(state):
    try:
        return json.loads(state.with_name(state.stem + ".voicememos.json").read_text())["_capture"]
    except (OSError, ValueError, KeyError, TypeError):
        return {}


class Slow(BaseException):
    """The library read passed its bound. No Exception, so that no reader under it takes it for its own failure."""


def in_library(sp, rec):
    """True where the library still holds REC's recording with the same audio. Bounded as Sparks' own import bounds it:
    helm's backlog asks this from a job that may lack the grant, and another app's container can raise a dialog.
    SIGALRM is let through for the read: a process inherits its parent's blocked signals, and a blocked alarm bounds nothing."""
    def late(signum, frame):
        raise Slow
    before = signal.signal(signal.SIGALRM, late)
    mask = signal.pthread_sigmask(signal.SIG_UNBLOCK, [signal.SIGALRM])
    signal.alarm(20)
    try:
        rows = [r for r in sp.vm_rows() if r[0] == rec["recording"]]
        audio = sp.VOICE_MEMOS / rows[0][4] if len(rows) == 1 else sp.VOICE_MEMOS
        audio.resolve().relative_to(sp.VOICE_MEMOS.resolve())
        return len(rows) == 1 and bool(rows[0][4]) and sha(audio) == rec["file_sha256"]
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, before)
        signal.pthread_sigmask(signal.SIG_SETMASK, mask)


def inspect(sp, path, cfg, raw=None):
    """Private keyed-read result, never a general acts field. Every failed predicate asks for Go."""
    out = dict(verified=False, why="capture evidence is missing")
    try:
        raw = path.read_text() if raw is None else raw
        matches = {}
        for candidate in cfg if isinstance(cfg, list) else [cfg]:
            state = Path(candidate.get("state") or sp.HOME / ".cache/sparks/processed.json").expanduser()
            try:
                records = json.loads(state.read_text()).items()
            except (OSError, ValueError):
                continue
            for key, entry in records:
                rec = entry.get("capture") if isinstance(entry, dict) else None
                if (isinstance(rec, dict) and rec.get("rel") == sp.stable_rel(path)
                        and rec.get("note_sha256") == hashlib.sha256(raw.encode("utf-8")).hexdigest()
                        and rec.get("config") == config_id(candidate)):
                    matches[(str(state.resolve()), key)] = (rec, candidate, state)
        if len(matches) != 1:
            return out
        rec, cfg, state = next(iter(matches.values()))
        fm, _ = sp.front(raw)
        stamp = startword.parse_stamp(fm.get("start"))
        if not stamp or rec["config"] != config_id(cfg) or rec["start"] != stamp:
            return dict(out, why="capture changed or its word is not one plain parsed clause")
        bound = dict(out, drop_file=rec["drop_file"], file_sha256=rec["file_sha256"], drop_path_sha256=rec["drop_path_sha256"])
        if stamp["road"] == "board":
            return dict(bound, why="board capture needs owner evidence")
        if rec["clean"] is not True:
            return dict(out, why="capture word is not one plain parsed clause")
        if rec.get("timed") is not True:
            return dict(out, why="start time is not the one the words give")
        if stamp["road"] == "editor":
            return dict(bound, clean=True, why="editor capture needs attended editor evidence",
                        host=rec.get("host"), host_path_sha256=rec.get("host_path_sha256"))   # None in an older note
        if stamp["road"] != "memo":
            return dict(out, why="capture road is not an own capture")
        if stamp["mode"] != "spoken":
            return dict(out, why="a typed note in a memo inbox has no attended proof")
        owner = (sp.common.config_line("regatta/owner") or "").strip().lower()
        speaker = str(cfg.get("speaker") or "").strip().lower()
        people = cfg.get("people", [])
        if (cfg.get("starts") is not True or not owner or speaker != owner or fm.get("by") != speaker
                or not isinstance(people, list) or any(str(p).strip().lower() != speaker for p in people)):
            return dict(out, why="memo inbox is not opted in for one matching owner speaker")
        imported = read_imports(state)
        if rec["drop_file"] not in imported:
            return dict(out, why="memo has no independent library entry; Shortcut audio only asks")
        if imported[rec["drop_file"]] != dict(recording=rec["recording"], sha256=rec["file_sha256"]):
            return dict(out, why="memo audio changed after it was imported")
        try:
            same = in_library(sp, rec)
        except (OSError, sqlite3.Error, Slow):
            return dict(out, why="the Voice Memos library does not read here; the memo asks")
        if not same:
            return dict(out, why="memo library entry is missing or its audio changed")
        # Neither this writable processed record nor its writable import record attests the
        # relationship of the audio, original clause and filed act. Audio identity alone never grants.
        return dict(out, why="memo audio has no trustworthy binding to the filed note and original clause")
    except Exception:  # cq: broad-except library, config and peer parser failures are no capture evidence
        return out
