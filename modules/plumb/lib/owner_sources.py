"""The owner's time that no transcript holds: pages, recordings, VS Code's focused time, and the hook's own log.

Each reader answers {"spans": [(start, end, kind, owner)], "state": "ok|partial|unread", "why": "", "misses": ""} for owner_clock. `why`
is what did not read this time and may at the next; `misses` what the source never holds (a log that began later, a page that
says nothing of its reader), which no later reading changes and makes no answer less than ok. One that holds nothing of the window
is `unread`, never a zero. SINCE and END bound what is laid on the clock, START and STOP the day that `why` and `misses` speak
for. Times, lengths and names of scopes only: no page's text, no note's body, no recording's words. What each covers and what not: docs/owner-time-2026-12-29.md.

  pages       keel's reads.jsonl, one row a minute while a Course page is visible and touched (its memo-read), and the Helm
              board's own spells (`<log dir>/owner-time/board-*.jsonl`, helm's board_seen.py)
  recordings  sparks' notes (crew-report's `notes`, `notes_by`, `audio_roots`): one recording per audio file, however many notes
  vscode      `<config>/state/helm/vscode-time/*.jsonl`, the regatta extension's focused-and-active spells, each with the digest
              of its checkout (checkout()), never a path
  logged()    `<log dir>/owner-time/prompts-*.jsonl`, hooks/attention.py's rows of a confidential scope's sessions, for the
              scopes no reader ran in: a scope's transcripts say more, and the two are never added up
"""
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

HEADER_S = 60        # seconds one recording's header may take: a cloud drive fetches the file for it
AGAIN_S = 6 * 3600   # a header that did not read is asked again after this long
DRAIN_S = 6 * 3600   # keel drains its pages' rooms at least this often


def folder(common):
    return Path(os.environ.get("OWNER_TIME_DIR") or common.LOG_DIR / "owner-time")


def rows(files):
    """(the JSON objects of FILES, how many files did not read)."""
    out, bad = [], 0
    for f in files:
        try:
            with open(f, encoding="utf-8", errors="replace") as source:
                for line in source:
                    try:
                        row = json.loads(line)
                    except (ValueError, RecursionError):   # a torn last line: its writer is at it
                        continue
                    if isinstance(row, dict):
                        out.append(row)
        except OSError:
            bad += 1
    return out, bad


def number(v):
    try:
        return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None
    except OverflowError:   # an integer past every float
        return None


def spells(files):
    """(FILES' {"start", "end"} rows as [(start, end, row)], how many files did not read)."""
    got, bad = rows(files)
    pairs = [(number(r.get("start")), number(r.get("end")), r) for r in got]
    return [(a, b, r) for a, b, r in pairs if a is not None and b is not None and 0 < b - a <= 86400], bad


def answer(spans, whys=(), misses=(), read=True):
    return {"spans": spans, "state": "unread" if not read else "partial" if any(whys) else "ok",
            "why": "; ".join(w for w in whys if w), "misses": "; ".join(m for m in misses if m)}


def checkout(folder):
    """(the digest of the checkout FOLDER is in, its worktree's name or None), as the extension writes them (spells.ts placeOf)."""
    parts = folder.split("/")
    cut = next((i for i in range(len(parts) - 2) if parts[i:i + 2] == [".claude", "worktrees"] and parts[i + 2]), None)
    top = folder if cut is None else "/".join(parts[:cut])
    return hashlib.sha256(top.encode("utf-8", "replace")).hexdigest()[:16], None if cut is None else parts[cut + 2]


class Whose:
    """Whom a folder, a branch or a name belongs to: a session where the branch says so, else a scope, else nobody."""

    def __init__(self, common, reg):
        self.common, self.reg, self.resolve, self.seen, self.tops = common, reg or {}, common.scope_resolver(reg or {}), {}, None
        self.names = {}
        for name, sc in (self.reg.get("scopes") or {}).items():
            repos = sc.get("repos") if isinstance(sc, dict) else None
            self.names[name] = {name} | {Path(r).name for r in repos if isinstance(r, str) and not common.is_glob(r)} if isinstance(repos, list) else {name}
        self.of({})

    def of(self, sessions):
        """Judge among SESSIONS from here on."""
        self.branch, self.worktree = {}, {}
        for session, about in sessions.items():
            place = checkout(str(about.get("cwd") or ""))
            if place[1]:
                self.worktree.setdefault(place, []).append(session)
            for branch, at in (about.get("branches") or {}).items():
                if branch.startswith("claude/") and at >= self.branch.get(branch, (0, None))[0]:
                    self.branch[branch] = at, session

    def scope(self, path):
        """The scope PATH is in, or None: a confidential one by the core's far-reaching judge, an open one by its repo."""
        if path not in self.seen:
            closed = sorted(self.resolve.scopes(path)) if path else ()
            self.seen[path] = closed[0] if closed else (self.common.scope_of_repo(path, reg=self.reg)[0] if path else None)
        return self.seen[path]

    def place(self, path, branch=None):
        if branch in self.branch and not self.resolve.scopes(path):
            return "session", self.branch[branch][1]
        return self._tree(checkout(path)) or ("overhead", self.scope(path))

    def _tree(self, place):
        """The one session that worked in the worktree PLACE, or None."""
        return ("session", self.worktree[place][0]) if len(self.worktree.get(place, ())) == 1 else None

    def digest(self, top, worktree):
        """Whose the checkout with the digest TOP is: one the registry or a scope lists (helm's repo list is the registry's
        clones). Any other is nobody's: a digest names no path."""
        if self.tops is None:
            listed = list(self.reg.get("repos") or ()) + [r for sc in (self.reg.get("scopes") or {}).values() if isinstance(sc, dict) for r in sc.get("repos") or ()]
            paths = [str(self.common.PROJECTS / os.path.expanduser(r)) for r in listed if isinstance(r, str) and not self.common.is_glob(r)]
            self.tops = {checkout(p)[0]: p for path in paths for p in (os.path.realpath(path), path)}
        path = self.tops.get(top)
        return self._tree((top, worktree)) or ("overhead", self.scope(path) if path else None)

    def named(self, text):
        """The scopes whose name, or a repo's of theirs, stands in TEXT as a word."""
        return [n for n, words in self.names.items() if any(re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(w), text, re.I) for w in words)]


def pages(crew, conf, common, whose, since, end, start, stop):
    """The minutes a page was on screen and touched. crew-report's rule: rows `read_gap_minutes` apart are one visit, from a
    minute before its first."""
    files, visits, whys, misses, spans = [f for f in crew.read_files(conf) if os.path.lexists(f)], {}, [], [], []
    got, bad = rows(files)
    if bad:
        whys.append("a Course page log did not read")
    if not files:
        misses.append("no Course page log on this Mac")
    elif bad < len(files):
        gap = conf["read_gap_minutes"] * 60
        for r in got:
            at = crew.utc(r.get("ts"))
            if at is not None and isinstance(r.get("repo"), str) and (not conf["viewer"] or r.get("who") == conf["viewer"]):
                visits.setdefault((r["repo"], str(r.get("doc")), r.get("branch")), []).append(at.timestamp())
        for (repo, _doc, branch), beats in visits.items():
            beats, owner = sorted(b for b in beats if since - gap <= b < end + gap), None
            for at in beats:
                if owner and at - spans[-1][1] <= gap:
                    spans[-1] = (spans[-1][0], at, "pages", owner)
                else:
                    owner = whose.place(repo, branch)
                    spans.append((at - 60, at, "pages", owner))
        drained = _drained(files[0].with_name("drain-at"))
        now = time.time()
        if drained is None or drained < min(stop, now - DRAIN_S):
            whys.append("Course pages read up to %s" % ("an unknown time" if drained is None else "%d h ago" % ((now - drained) // 3600)))
    board = sorted(folder(common).glob("board-*.jsonl"))
    seen, unread = spells(board)   # the owner's alone: helm's drain writes no other viewer's
    if unread:
        whys.append("a Helm board log did not read")
    first = min((a for a, _b, _r in seen), default=None)
    if first is None or first > start:
        misses.append("the Helm board's log starts later" if board else "no Helm board log yet")
    misses.append("decks and other published pages say nothing of who reads them")
    return answer(spans + [(a, b, "pages", ("overhead", None)) for a, b, _r in seen], whys, misses,
                  bool(files) and bad < len(files) or first is not None and first < stop)


def _drained(path):
    try:
        return float(path.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return None


def header(path, timeout):
    """(when a recording began or None, its seconds or None) from the audio file's own header."""
    probe = shutil.which("ffprobe") or next((p for p in ("/opt/homebrew/bin/ffprobe", "/usr/local/bin/ffprobe") if os.access(p, os.X_OK)), None)
    if not probe:
        return None, None
    try:
        r = subprocess.run([probe, "-v", "error", "-show_entries", "format=duration:format_tags=creation_time", "-of", "json", str(path)],
                           stdin=subprocess.DEVNULL, capture_output=True, timeout=min(HEADER_S, timeout))
        got = json.loads(r.stdout.decode("utf-8", "replace")).get("format") or {}
        return (got.get("tags") or {}).get("creation_time"), float(got["duration"])
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, AttributeError):
        return None, None


def recordings(crew, conf, whose, noted, since, end, start, stop, tz, cache=None, deadline=None):
    """Each recording once, where it was made. NOTED: [({a note named: when}, session or None, folder)], the sessions that name one.
    Past DEADLINE (time.monotonic) no more headers are read: a cloud drive that stalls costs a length, never the report.

    `recorded:` is when a recording began: Voice Memos dates one so, and its header's creation_time is the same instant (a
    42-minute one was filed 47 minutes after it). Only a file whose header names no beginning is laid to end there."""
    import datetime as dt
    root = Path(conf["notes"]).expanduser() if conf.get("notes") else None
    if root is None or not root.is_dir():
        return answer([], (), ["no ideas folder on this Mac"], False)
    errors, files = [], {}
    for where, _dirs, names in os.walk(root, onerror=errors.append):
        for name in sorted(n for n in names if n.lower().endswith(".md")):
            fm, _body = crew.front_matter(os.path.join(where, name), errors)   # the body is dropped unread
            if not fm.get("audio") or not fm.get("recorded") or not crew.is_recording(fm):
                continue
            try:
                at = dt.datetime.strptime(fm["recorded"][:16], "%Y-%m-%d %H:%M").replace(tzinfo=tz).timestamp()
            except ValueError:
                continue
            by = fm.get("by", "").lower()
            if since <= at < end and not (by and conf["notes_by"] and by not in conf["notes_by"]):
                files.setdefault(fm["audio"], {"at": at, "size": crew.size_bytes(fm.get("size")), "notes": {}})["notes"][Path(name).stem] = \
                    " ".join(fm.get(k, "") for k in ("tags", "from")) + " " + Path(name).stem.replace("-", " ") + " " + Path(name).stem
    kept, spans, guessed, unknown = _cached(cache), [], {True: 0, False: 0}, 0
    for raw, f in sorted(files.items(), key=lambda x: x[1]["at"]):
        key = "%s %d %d" % (crew.digest(raw), f["size"], f["at"])
        path = crew.audio_path(conf, raw)
        left = HEADER_S if deadline is None else deadline - time.monotonic()
        if len(kept.get(key, ())) < 2 and left > 0 and time.time() - (kept.get(key) or [0])[0] > AGAIN_S:   # one number: when it last failed
            began, seconds = header(path, left)
            began = crew.utc(began)
            if not seconds and left > HEADER_S * 2:   # crew-report's own readers take up to a minute
                seconds = crew.audio_seconds(path)
            kept[key] = [began.timestamp() if began and abs(began.timestamp() - f["at"]) < 86400 else None, seconds] if seconds else [time.time()]
        began, seconds = kept[key] if len(kept.get(key, ())) == 2 else (None, f["size"] * 8 / crew.BITRATE)
        a = began if began is not None else f["at"] + 60 - seconds   # `recorded:` is cut to its minute
        if a < stop and a + max(seconds, 1) > start:
            unknown += seconds <= 0
            if len(kept.get(key, ())) < 2 and seconds > 0:
                guessed[_stands(path)] += 1
        spans += _shared(a, a + seconds, _whose_notes(f["notes"], whose, noted))
    _cache(cache, kept)
    return answer(spans, ["%d idea notes or folders did not read" % len(errors) if errors else "",
                          "%d recordings' length guessed from their size" % guessed[True] if guessed[True] else ""],
                  ["%d recordings no longer here, their length guessed from their size" % guessed[False] if guessed[False] else "",
                   "%d recordings of unknown length" % unknown if unknown else ""])


def _stands(path):
    try:
        return path is not None and Path(path).is_file()
    except OSError:
        return True


def _whose_notes(notes, whose, noted):
    """The sessions that name one of NOTES (a session nobody sat at: its scope), else the scopes their titles and tags name."""
    out = [("session", s) if s else ("overhead", whose.scope(cwd)) for names, s, cwd in noted if set(names) & set(notes)]
    out = [o for o in out if o[1] is not None]
    return list(dict.fromkeys(out or [("overhead", n) for text in notes.values() for n in whose.named(text)])) or [("overhead", None)]


def _shared(a, b, owners):
    each = (b - a) / len(owners)
    return [(a + i * each, a + (i + 1) * each, "recordings", o) for i, o in enumerate(owners)]


def _cached(path):
    try:
        got = json.loads(path.read_text(encoding="utf-8")) if path else {}
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def _cache(path, kept):
    """Keep each header's two numbers: reading one again may fetch a whole file from its cloud drive."""
    if not path:
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name("%s.%d.tmp" % (path.name, os.getpid()))
        tmp.write_text(json.dumps(kept), encoding="utf-8")
        tmp.replace(path)
    except OSError:
        pass


def vscode(common, whose, since, end, start, stop):
    """VS Code's focused-and-active time. A window open on a worktree one session works in is that session's, one on a known
    checkout its scope's, any other nobody's. A row with a `folder` is an unreleased build's, which kept the path: not read."""
    files = sorted((common.CONFIG / "state" / "helm" / "vscode-time").glob("*.jsonl"))
    if not files:
        return answer([], (), ["no VS Code log on this Mac yet"], False)
    got, bad = spells(files)
    got = [x for x in got if "folder" not in x[2]]
    spans = [(a, b, "vscode", whose.digest(*(v if isinstance(v, str) else None for v in (r.get("top"), r.get("worktree"))))) for a, b, r in got if b > since and a < end]
    first = min((a for a, _b, _r in got), default=None)
    return answer(spans, ["a VS Code log did not read" if bad else ""], ["VS Code's log starts later" if first is None or first > start else ""],
                  first is not None and first < stop)


def logged(common, scopes):
    """(the hook's rows of the confidential SCOPES, whether a log did not read)."""
    got, bad = rows(sorted(folder(common).glob("prompts-*.jsonl")))
    return [r for r in got if number(r.get("at")) is not None and isinstance(r.get("session"), str) and isinstance(r.get("scope"), str) and r["scope"] in scopes], bool(bad)


def log_signs(got):
    """GOT's rows as (acts, replies), each session as "scope:digest". A turn sent round again by a Stop hook wrote a row each time:
    its last is the reply. A session is read from the reply the owner turned to on, the last before their first act in it."""
    acts, replies, last, theirs = [], [], {}, set()
    for r in sorted(got, key=lambda r: r["at"]):
        session = "%s:%s" % (r["scope"], r["session"])
        if r.get("event") == "reply":
            last[session] = [r["at"], session, number(r.get("words")) or 0.0]
            continue
        if r.get("typed"):
            theirs.add(session)
            acts.append([r["at"], "typed" if r.get("event") == "prompt" else "answered", session])
        if session in last and session in theirs:
            replies.append(last.pop(session))
    return acts, replies + [r for s, r in last.items() if s in theirs]
