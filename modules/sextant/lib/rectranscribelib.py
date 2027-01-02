"""Whisper over a cut recording for `navigate recordings transcribe` (S3): R5, R6.

Takes the sound S2 cut, one part version at a time, in windows of about five minutes that end at a pause and reach
OVERLAP_S past it on both sides, so a sentence across an edge stands whole in one of the two; the join drops what
both heard. Before every window it asks whether a meeting holds this Mac, and stops at the last whole window. Each
window is a checkpoint; the finished transcript is `transcript.json` beside the part's captions, then the sound goes.

Privacy (R17, R20): what is printed or logged is opaque ids, closed words and counts, never a line of the transcript
or what whisper wrote to stderr. Whisper runs on this Mac; nothing here opens a connection.
Stdlib only, Python 3.9 compatible.
"""
import array
import collections
import contextlib
import datetime
import difflib
import fcntl
import json
import os
import re
import secrets
import shutil
import signal
import sys
import time
import wave
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, NamedTuple, Optional, Set, Tuple

RATE = 16000
WINDOW_S = 300.0
PAUSE_SEARCH_S = 30.0       # the pause is looked for in a window's last seconds
OVERLAP_S = 8.0             # heard past the pause on each side of it
PAUSE_BLOCK_S = 0.05
PAUSE_BLOCKS = 10           # a pause is the quietest half second
JOIN_WORDS = 3              # fewer words in common prove no repeat
JOIN_APART_S = 5.0          # how far apart two windows may time one word
JOIN_DRIFT_S = 1.5          # how far that difference may move between consecutive matching words
WHISPER_TIMEOUT_S = 540.0   # less than the ten minutes a meeting is seen ahead (reclivelib.DUE_S)
CANCEL_GRACE_S = 1.0
REAP_WAIT_S = 0.5
CANCEL_SIGNALS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT)
STALE_STAGING_S = 86400.0   # its pid may be another program's by then
LINE_RE = re.compile(r"^\[(\d+):(\d\d):(\d\d)[.,](\d{3}) --> (\d+):(\d\d):(\d\d)[.,](\d{3})\]\s*(.*)$")
NOISE_RE = re.compile(r"(?:\s*[\[(][^\])]*[\])])+\s*")      # [BLANK_AUDIO], (music): a line that is tags alone
STAGING_RE = re.compile(r"^\.staging-(\d+)-[0-9a-f]+$")

Line = Dict[str, Any]


class Stopped(Exception):
    """A part cannot go on now; the text is a closed word."""


class Whisper(NamedTuple):
    exe: str
    model: str
    vad: str
    language: str = "auto"


class Part(NamedTuple):
    rec_id: str
    part_id: str
    version: int


def _cut() -> Any:
    """The loaded sibling reccutlib: navigate loads the lib folder under names of its own."""
    mod = sys.modules.get("navigate_reccutlib") if __name__.startswith("navigate_") else None
    if mod is None:
        import reccutlib as mod  # type: ignore[import-not-found,no-redef]
    return mod


def _rec() -> Any:
    return _cut()._rec()


def find_whisper() -> Whisper:
    """Sparks' binary, model and silence filter, by Sparks' own variables and defaults."""
    exe = shutil.which(os.environ.get("WHISPER_BIN") or "whisper-cli")
    default = Path.home() / ".cache" / "whisper" / "ggml-large-v3-turbo.bin"
    model = Path(os.environ.get("WHISPER_MODEL") or default).expanduser()
    if exe is None or not model.is_file():
        raise _cut().ToolMissing("whisper-cli or its model is missing: Sparks' README says how to install both")
    vad = os.environ.get("WHISPER_VAD") or ""
    # whole paths: whisper runs in a folder of its own, where a relative one names nothing
    return Whisper(os.path.abspath(exe), os.path.abspath(model), os.path.abspath(vad) if vad and Path(vad).is_file() else "")


# ---------------------------------------------------------------- the sound

class Sound:
    """The chunk files of one part version as one run of samples."""

    def __init__(self, files: List[Path]) -> None:
        self.files: List[Tuple[Path, int, int]] = []
        self.frames = 0
        for f in files:
            try:
                with wave.open(str(f), "rb") as w:
                    if (w.getnchannels(), w.getsampwidth(), w.getframerate()) != (1, 2, RATE):
                        raise Stopped("sound_unread")
                    n = w.getnframes()
            except FileNotFoundError:
                raise Stopped("no_sound") from None
            except (OSError, EOFError, wave.Error):
                raise Stopped("sound_unread") from None
            self.files.append((f, self.frames, n))
            self.frames += n

    def read(self, a: int, b: int) -> bytes:
        out = b""
        for f, first, n in self.files:
            lo, hi = max(a, first), min(b, first + n)
            if lo < hi:
                try:
                    with wave.open(str(f), "rb") as w:
                        w.setpos(lo - first)
                        out += w.readframes(hi - lo)
                except (OSError, EOFError, wave.Error):
                    raise Stopped("sound_unread") from None
        if len(out) != 2 * (b - a):
            raise Stopped("sound_unread")
        return out

    def next_edge(self, start: int) -> int:
        """Where the window from START ends: the quietest half second of its last PAUSE_SEARCH_S, or the sound's end."""
        target = start + int(WINDOW_S * RATE)
        if self.frames <= target + int(PAUSE_SEARCH_S * RATE):
            return self.frames
        lo, step = target - int(PAUSE_SEARCH_S * RATE), int(PAUSE_BLOCK_S * RATE)
        samples = array.array("h", self.read(lo, target))
        if sys.byteorder == "big":
            samples.byteswap()
        loud = [sum(map(abs, samples[i:i + step])) for i in range(0, len(samples), step)]
        runs = [sum(loud[i:i + PAUSE_BLOCKS]) for i in range(len(loud) - PAUSE_BLOCKS + 1)]
        return lo + (runs.index(min(runs)) + PAUSE_BLOCKS // 2) * step


def _seconds(h: str, m: str, s: str, ms: str) -> float:
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0


def parse_whisper(out: str, offset_s: float, end_s: float) -> List[Line]:
    """Whisper's timed lines on the part's own clock; output with words and no time is no answer."""
    lines: List[Line] = []
    for raw in out.splitlines():
        m = LINE_RE.match(raw.strip())
        if m is None:
            if raw.strip():
                raise Stopped("whisper_unread")
            continue
        text = " ".join(m.group(9).split())
        if not re.search(r"\w", text) or NOISE_RE.fullmatch(text):      # "..." or a note: no word, nothing to join by
            continue
        start = min(offset_s + _seconds(*m.group(1, 2, 3, 4)), end_s)
        stop = min(max(offset_s + _seconds(*m.group(5, 6, 7, 8)), start), end_s)
        lines.append({"start_s": round(start, 3), "end_s": round(stop, 3), "text": text})
    return lines


def _end_whisper(pid: int, reaped: bool) -> None:
    """Stop the owned group, including a worker still before setsid/exec; never wait indefinitely to reap."""
    def send(sig: int) -> bool:
        try:
            os.killpg(pid, sig)
            return True
        except (ProcessLookupError, PermissionError):
            if not reaped:
                with contextlib.suppress(ProcessLookupError, PermissionError):
                    os.kill(pid, sig)
                    return True
        return False

    send(signal.SIGTERM)
    deadline = time.monotonic() + CANCEL_GRACE_S
    while time.monotonic() < deadline:
        if not reaped:
            try:
                reaped = bool(os.waitpid(pid, os.WNOHANG)[0])
            except ChildProcessError:
                reaped = True
        if reaped:
            try:
                os.killpg(pid, 0)
            except (ProcessLookupError, PermissionError):
                return
        time.sleep(0.01)
    send(signal.SIGKILL)
    deadline = time.monotonic() + REAP_WAIT_S
    while not reaped and time.monotonic() < deadline:
        try:
            reaped = bool(os.waitpid(pid, os.WNOHANG)[0])
        except ChildProcessError:
            return
        time.sleep(0.01)


def _run_whisper(argv: List[str], folder: Path, held_fd: Optional[int]) -> bytes:
    """Supervise fork, exec and execution under one deadline. Signals record cancellation without interrupting
    PID assignment or bounded cleanup; the caller still owns its transcriber lock throughout both."""
    signals = tuple(s for s in CANCEL_SIGNALS if signal.getsignal(s) is not signal.SIG_IGN)
    cancelled: List[int] = []

    def on_signal(sig: int, _frame: Any) -> None:
        if not cancelled:
            cancelled.append(sig)

    output = folder / "whisper.out"
    with contextlib.suppress(FileNotFoundError):
        output.unlink()
    # Keep the source descriptors above stdio: a caller may have closed any of 0, 1 and 2.
    with contextlib.ExitStack() as files:
        fds = []
        for path, flags in ((output, os.O_WRONLY | os.O_CREAT | os.O_EXCL), (Path(os.devnull), os.O_RDWR)):
            fd = os.open(str(path), flags, 0o600)
            if fd < 3:
                old = fd
                fd = fcntl.fcntl(fd, fcntl.F_DUPFD, 3)
                os.set_inheritable(fd, False)
                os.close(old)
            files.callback(os.close, fd)
            fds.append(fd)
        mask = signal.pthread_sigmask(signal.SIG_BLOCK, signals)
        previous = {s: signal.signal(s, on_signal) for s in signals}
        chld = signal.signal(signal.SIGCHLD, signal.SIG_DFL)
        child, reaped = None, False
        deadline = time.monotonic() + WHISPER_TIMEOUT_S
        try:
            child = os.fork()
            if child == 0:
                try:
                    if held_fd is not None:
                        os.close(held_fd)
                    os.setsid()
                    for s in signals:
                        signal.signal(s, signal.SIG_DFL)
                    for target, source in ((0, fds[1]), (1, fds[0]), (2, fds[1])):
                        os.dup2(source, target)
                        os.set_inheritable(target, True)
                    for fd in fds:
                        os.close(fd)
                    signal.pthread_sigmask(signal.SIG_SETMASK, mask)
                    os.chdir(folder)
                    os.execv(argv[0], argv)
                finally:
                    os._exit(127)
            signal.pthread_sigmask(signal.SIG_SETMASK, mask)
            while True:
                if cancelled:
                    raise SystemExit(128 + cancelled[0])
                pid, status = os.waitpid(child, os.WNOHANG)
                if pid:
                    reaped = True
                    if os.waitstatus_to_exitcode(status) != 0:
                        raise Stopped("whisper_failed")
                    break
                if time.monotonic() >= deadline:
                    raise Stopped("whisper_timeout")
                time.sleep(0.01)
        finally:
            # Handlers keep recording signals during cleanup, so repeated termination cannot release the lock early.
            if child is not None:
                _end_whisper(child, reaped)
            signal.pthread_sigmask(signal.SIG_BLOCK, signals)
            for s, handler in previous.items():
                signal.signal(s, handler)
            signal.signal(signal.SIGCHLD, chld)
            signal.pthread_sigmask(signal.SIG_SETMASK, mask)
            if cancelled:
                raise SystemExit(128 + cancelled[0])
    return output.read_bytes()


def _hear(sound: Sound, a: int, b: int, folder: Path, whisper: Whisper, held_fd: Optional[int] = None) -> List[Line]:
    """One window through whisper. `-mc 0` as Sparks has it: a bad stretch never seeds the next."""
    wav = folder / "window.wav"
    with contextlib.suppress(FileNotFoundError):
        wav.unlink()
    fd = os.open(str(wav), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as fh, wave.open(fh, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(sound.read(a, b))
    vad = ["--vad", "-vm", whisper.vad] if whisper.vad else []
    try:
        out = _run_whisper([whisper.exe, "-m", whisper.model, "-l", whisper.language, *vad, "-mc", "0", "-np", str(wav)],
                           folder, held_fd)
    except OSError:
        raise Stopped("whisper_failed") from None
    return parse_whisper(out.decode("utf-8", errors="replace"), a / RATE, b / RATE)


# ---------------------------------------------------------------- the join

Word = Tuple[str, float, int, int]


def _norm(tok: str) -> str:
    return re.sub(r"\W+", "", tok.casefold())


def _words(lines: List[Line], lo: float, hi: float) -> List[Word]:
    """(the word as compared, about when, its line, its place there) for each word said between LO and HI."""
    out = []
    for i, ln in enumerate(lines):
        toks = ln["text"].split()
        for k, tok in enumerate(toks):
            at = ln["start_s"] + (ln["end_s"] - ln["start_s"]) * (k + 0.5) / len(toks)
            norm = _norm(tok)
            if norm and lo <= at <= hi:
                out.append((norm, at, i, k))
    return out


def _reserved_match(a: Tuple[int, int], b: Tuple[int, int], paired: Dict[Tuple[int, int], Tuple[int, int]]) -> bool:
    """A reserved word can match only its counterpart, in either direction."""
    return (a not in paired or paired[a] == b) and all(j != b or i == a for i, j in paired.items())


def _common_run(a: List[Word], b: List[Word], paired: Dict[Tuple[int, int], Tuple[int, int]]) -> Tuple[int, int, int]:
    """(where in A, where in B, how many) for the longest run of words both have at about the same time.

    The time keeps a phrase said twice from pairing with its other saying, which would cut out all between them.
    """
    best, best_gap = (0, 0, 0), 0.0
    runs: Dict[int, int] = {}
    for i, wa in enumerate(a):
        row: Dict[int, int] = {}
        for j, wb in enumerate(b):
            gap = abs(wa[1] - wb[1])
            if wa[0] != wb[0] or gap > JOIN_APART_S:
                continue
            # A separately heard sentence reserves its counterpart, including its opener. Clock drift alone
            # cannot stop a nearby missing sentence's "I" from stealing the next sentence's "I".
            if not _reserved_match((wa[2], wa[3]), (wb[2], wb[3]), paired):
                continue
            # A missing sentence can share its opener with the next one. Continue a run only while the clock
            # difference is steady, so it cannot jump from that missing sentence into the neighbour's opener.
            steady = i > 0 and j > 0 and abs((wa[1] - wb[1]) - (a[i - 1][1] - b[j - 1][1])) <= JOIN_DRIFT_S
            n = row[j] = (runs.get(j - 1, 0) if steady else 0) + 1
            if n > best[2] or (n == best[2] and gap < best_gap):
                best, best_gap = (i - n + 1, j - n + 1, n), gap
        runs = row
    return best


def _run_ends(before: List[Line], after: List[Line], a_last: Word, b_last: Word, a_first: Word, b_first: Word,
              paired: Dict[Tuple[int, int], Tuple[int, int]]
              ) -> Tuple[int, int, int, int]:
    """(line and place in BEFORE of the common run's last word, line and place in AFTER of its first).

    A line stamped over silence spreads its words over it, too far apart for `_common_run`: inside the two lines that
    hold an end of the run, the words alone say how far it goes.
    """
    x, y = before[a_last[2]]["text"].split(), after[b_last[2]]["text"].split()
    i, j = a_last[3], b_last[3]
    while i + 1 < len(x) and j + 1 < len(y) and _norm(x[i + 1]) == _norm(y[j + 1]) and \
            _reserved_match((a_last[2], i + 1), (b_last[2], j + 1), paired):
        i, j = i + 1, j + 1
    x, y = before[a_first[2]]["text"].split(), after[b_first[2]]["text"].split()
    k, n = a_first[3], b_first[3]
    while k and n and _norm(x[k - 1]) == _norm(y[n - 1]) and \
            _reserved_match((a_first[2], k - 1), (b_first[2], n - 1), paired):
        k, n = k - 1, n - 1
    return a_last[2], i, b_first[2], n


def _near(line: Line, others: List[Line]) -> List[str]:
    """The words, as compared, of the OTHERS said at LINE's time: two windows split one talk into lines otherwise."""
    return [w for o in others if line["start_s"] <= o["end_s"] + 1.0 and o["start_s"] <= line["end_s"] + 1.0
            for w in map(_norm, o["text"].split()) if w]


def _matching_words(line: Line, others: List[Line], used: Optional[Set[Tuple[int, int]]] = None
                    ) -> Optional[Set[Tuple[int, int]]]:
    """The counterpart words holding LINE at its time, or None. Consumed words break a matching run."""
    mine = _near(line, [line])
    if not mine:                # a checkpoint written before such lines were dropped may hold one
        return None
    close = [o for o in others if line["start_s"] <= o["end_s"] + 1.0 and o["start_s"] <= line["end_s"] + 1.0]
    words = _words(close, -float("inf"), float("inf"))
    keys = [(id(close[w[2]]), w[3]) for w in words]
    theirs = ["" if used and key in used else w[0] for w, key in zip(words, keys)]
    ends = {(w[2], w[3]) for w, after in zip(words, words[1:] + [None]) if after is None or after[2] != w[2]}
    for i in range(len(theirs) - len(mine) + 1):
        if theirs[i:i + len(mine)] == mine:
            first, last = words[i], words[i + len(mine) - 1]
            # A long line may say it again much later; only a line that is these words alone is taken by its own times.
            alone = (i == 0 or words[i - 1][2] != first[2]) and last[2:] in ends
            if alone or line["start_s"] - JOIN_APART_S <= last[1] and first[1] <= line["end_s"] + JOIN_APART_S:
                return set(keys[i:i + len(mine)])
    return None


def _stands_in(line: Line, others: List[Line], used: Optional[Set[Tuple[int, int]]] = None) -> bool:
    """True when the OTHERS said at the same time hold LINE's words in a row."""
    return _matching_words(line, others, used) is not None


def _line_pairs(before: List[Line], after: List[Line]) -> Dict[int, int]:
    """Reserve identical whole lines one to one, nearest clocks first. Another occurrence cannot reuse the match."""
    a = [_near(ln, [ln]) for ln in before]
    b = [_near(ln, [ln]) for ln in after]
    candidates = sorted((abs(x["start_s"] - y["start_s"]) + abs(x["end_s"] - y["end_s"]), i, j)
                        for i, x in enumerate(before) for j, y in enumerate(after)
                        if a[i] and a[i] == b[j] and x["start_s"] <= y["end_s"] + 1.0 and
                        y["start_s"] <= x["end_s"] + 1.0)
    paired: Dict[int, int] = {}
    used = set()
    for _, i, j in candidates:
        if i not in paired and j not in used:
            paired[i] = j
            used.add(j)
    return paired


def _sentences(lines: List[Line], words: List[Word]) -> Iterator[List[Word]]:
    """Punctuation-delimited spans, including sentences split across whisper segments."""
    start = 0
    for i, w in enumerate(words):
        if lines[w[2]]["text"].split()[w[3]].rstrip("\"'’”)]}").endswith((".", "!", "?")):
            yield words[start:i + 1]
            start = i + 1
    if start < len(words):
        yield words[start:]


def _inner_pairs(a: List[Word], b: List[Word], paired: Dict[Tuple[int, int], Tuple[int, int]],
                 opens: Set[Tuple[bool, int, int]]) -> Dict[Tuple[int, int], Tuple[int, int]]:
    """Align remaining words in order: most matches, most adjacent pairs, most runs that begin where a sentence does
    (OPENS, either window's), then least clock distance.

    What one window left out between two common stretches can slide by a word where both begin alike ("I will call
    Robin. I can pay"): only a sentence's start says which "I" went, as the clocks of two hearings differ.
    """
    positions = {(w[2], w[3]): j for j, w in enumerate(b)}
    anchors = [positions.get(paired.get((w[2], w[3])), -1) for w in a]
    lower, upper, bound = [], [len(b)] * len(a), 0
    for anchor in anchors:
        lower.append(bound)
        bound = max(bound, anchor + 1)
    bound = len(b)
    for i in range(len(a) - 1, -1, -1):
        upper[i] = bound
        if anchors[i] >= 0:
            bound = min(bound, anchors[i])
    occupied = set(paired.values())
    moves = [bytearray(len(b)) for _ in a]
    links = [bytearray(len(b)) for _ in a]
    scores = [(0, 0, 0, 0.0)] * (len(b) + 1)
    matched = [None] * (len(b) + 1)
    for i in range(len(a) - 1, -1, -1):
        row, matches = [(0, 0, 0, 0.0)] * (len(b) + 1), [None] * (len(b) + 1)
        x = a[i]
        for j in range(len(b) - 1, -1, -1):
            y = b[j]
            score, move = scores[j], 1
            if row[j + 1] > score:
                score, move = row[j + 1], 2
            apart = abs(x[1] - y[1])
            if lower[i] <= j < upper[i] and (x[2], x[3]) not in paired and (y[2], y[3]) not in occupied and \
                    x[0] == y[0] and apart <= JOIN_APART_S:
                # a run is counted where it begins; one that goes on takes back what the next word counted as a start
                begins = int((True, x[2], x[3]) in opens or (False, y[2], y[3]) in opens)
                following = scores[j + 1]
                match = (following[0] + 1, following[1], following[2] + begins, following[3] - apart)
                if matched[j + 1] is not None:
                    following = matched[j + 1]
                    x1, y1 = a[i + 1], b[j + 1]
                    again = int((True, x1[2], x1[3]) in opens or (False, y1[2], y1[3]) in opens)
                    adjacent = (following[0] + 1, following[1] + 1, following[2] + begins - again, following[3] - apart)
                    if adjacent > match:
                        match, links[i][j] = adjacent, 1
                matches[j] = match
                if match > score:
                    score, move = match, 3
            row[j], moves[i][j] = score, move
        scores, matched = row, matches
    result, i, j, linked = {}, 0, 0, False
    while i < len(a) and j < len(b):
        move = 3 if linked else moves[i][j]
        linked = move == 3 and bool(links[i][j])
        if move == 3:
            result[(a[i][2], a[i][3])] = (b[j][2], b[j][3])
        if move != 2:
            i += 1
        if move != 1:
            j += 1
    return result


def _span_pairs(before: List[Line], after: List[Line]) -> Dict[Tuple[int, int], Tuple[int, int]]:
    """Reserve whole lines and sentences, then align remaining words, one occurrence each.

    Fewer than JOIN_WORDS words in a row reserve nothing unless they are a whole sentence in both windows: "I", "the"
    or "I will" stands in half of all talk, and a reservation there would cut another sentence in two.
    """
    a, b = _words(before, -float("inf"), float("inf")), _words(after, -float("inf"), float("inf"))
    paired: Dict[Tuple[int, int], Tuple[int, int]] = {}
    for i, j in _line_pairs(before, after).items():
        paired.update({(x[2], x[3]): (y[2], y[3]) for x, y in zip(
            [w for w in a if w[2] == i], [w for w in b if w[2] == j])})
    said = {True: list(_sentences(before, a)), False: list(_sentences(after, b))}
    opens = {(side, words[0][2], words[0][3]) for side, rows in said.items() for words in rows}
    whole = {(side, words[0][2:], words[-1][2:]) for side, rows in said.items() for words in rows}
    candidates = []
    for left, right, lines, reverse in ((a, b, before, False), (b, a, after, True)):
        # Complete sentences reserve their words before partial segment matches. Otherwise common talk plus
        # an omitted sentence's "I" wins longest-first and steals the following payment's own opener.
        spans = [(1, words) for words in said[not reverse]]
        spans += [(2, [w for w in left if w[2] == i]) for i in range(len(lines))]
        for priority, words in spans:
            n = len(words)
            if not n:
                continue
            for j in range(len(right) - n + 1):
                span = right[j:j + n]
                if [w[0] for w in words] != [w[0] for w in span]:
                    continue
                gaps = [abs(x[1] - y[1]) for x, y in zip(words, span)]
                same = (reverse, span[0][2:], span[-1][2:]) in whole and (not reverse, words[0][2:], words[-1][2:]) in whole
                if max(gaps) <= JOIN_APART_S and (same or n >= JOIN_WORDS):
                    pairs = [((x[2], x[3]), (y[2], y[3])) for x, y in zip(words, span)]
                    candidates.append((0 if same else priority, sum(gaps) / n, -n, [(y, x) for x, y in pairs] if reverse else pairs))
    for _, _, _, pairs in sorted(candidates):
        if all(_reserved_match(x, y, paired) for x, y in pairs):
            paired.update(pairs)
    inner, run = _inner_pairs(a, b, paired, opens), []
    # Half of the shorter sentence or less is another sentence that opens alike ("I will send …").
    of = {(side, *w[2:]): (side, n) for side, rows in said.items() for n, words in enumerate(rows) for w in words}
    both = {x: (of[(True, *x)], of[(False, *y)]) for x, y in inner.items()}
    shared = collections.Counter(both.values())
    inner = {x: y for x, y in inner.items()
             if 2 * shared[both[x]] > min(len(said[side][n]) for side, n in both[x])}
    at, to = {w[2:]: i for i, w in enumerate(a)}, {w[2:]: j for j, w in enumerate(b)}
    for x, y in inner.items():
        if run and (at[x], to[y]) != (at[run[-1][0]] + 1, to[run[-1][1]] + 1):
            run = []
        run.append((x, y))
        if len(run) == JOIN_WORDS:
            paired.update(run)
        elif len(run) > JOIN_WORDS:
            paired[x] = y
    return paired


def _rest(line: Line, a: int, b: int) -> Line:
    """The words A to B of LINE as a line of their own, with their share of its time."""
    toks = line["text"].split()
    word = (line["end_s"] - line["start_s"]) / len(toks)
    return {"start_s": round(line["start_s"] + word * a, 3), "end_s": round(line["start_s"] + word * b, 3),
            "text": " ".join(toks[a:b])}


def _pieces(line: Line, a: int, b: int, matched: Set[int]) -> List[Line]:
    """Split a boundary fragment where reserved words begin/end, keeping each piece's original word times."""
    out, start = [], a
    for k in range(a + 1, b):
        if (k in matched) != (start in matched):
            out.append(_rest(line, start, k))
            start = k
    if start < b:
        out.append(_rest(line, start, b))
    return out


def _mend(rest: List[Line], cut: List[Line], line: Line) -> List[Line]:
    """REST, where a piece of LINE in CUT that nothing stood in for gets its sentence back.

    A sentence that lost no more than half its words, and no more than JOIN_WORDS, lost them to one that begins alike:
    it stands whole, a few words said twice at worst, since a quote with no "I" in front is no promise to S5.
    """
    out = [ln for ln in rest if not any(ln is p for p in cut)]
    left = [p for p in cut if any(ln is p for ln in rest)]
    for words in _sentences([line], _words([line], -float("inf"), float("inf"))):
        whole = _rest(line, words[0][3], words[-1][3] + 1)
        mine = [p for p in left if whole["start_s"] - 0.001 <= p["start_s"] and p["end_s"] <= whole["end_s"] + 0.001]
        lost = len(words) - sum(len(p["text"].split()) for p in mine)
        if mine and lost <= JOIN_WORDS and 2 * lost <= len(words):
            left = [p for p in left if not any(p is q for q in mine)] + [whole]
    return sorted(out + left, key=lambda ln: ln["start_s"])


def _lacks(line: Line, others: List[Line], used: Optional[Set[Tuple[int, int]]] = None) -> Optional[List[Line]]:
    """What the OTHERS lack of a LINE they have by more than half of its words in order, three at least: each stretch
    three words longer than what stands in its place there, or at least two words with none in their place.
    None where they do not have it so, or their window's end cut it."""
    mine = _words([line], line["start_s"], line["end_s"])
    # Consumed words break the comparison; removing them must not stitch unrelated remaining spans together.
    runs: List[List[Word]] = [[]]
    for w in _words(others, line["start_s"] - 1.0, line["end_s"] + 1.0):
        if used and (id(others[w[2]]), w[3]) in used:
            if runs[-1]:
                runs.append([])
        else:
            runs[-1].append(w)
    def matches(words: List[Word]) -> Any:
        return difflib.SequenceMatcher(None, [w[0] for w in words], [w[0] for w in mine], False).get_matching_blocks()
    nearby = max(runs, key=lambda words: sum(m.size for m in matches(words)))
    blocks = difflib.SequenceMatcher(None, [w[0] for w in nearby], [w[0] for w in mine], False).get_matching_blocks()
    same = sum(m.size for m in blocks)
    if same < JOIN_WORDS or 2 * same <= len(mine):
        return None
    if line["end_s"] > max(o["end_s"] for o in others) and blocks[-2].b + blocks[-2].size < len(mine):
        return None
    out, kept, i, j = [], set(), blocks[0].a, 0         # what precedes the common words can be other talk
    for m in blocks:
        theirs = m.a - i if m.size else 0               # and so is what follows the last
        if m.b - j - theirs >= JOIN_WORDS or (theirs == 0 and m.b - j >= 2):
            out.append(_rest(line, mine[j][3], mine[m.b - 1][3] + 1))
            kept.update(range(j, m.b))
        i, j = m.a + m.size, m.b + m.size
    if used is not None:
        # Include the replacement words for a forgiven prefix/suffix, but not a neighbouring sentence's rest.
        first, last = blocks[0], blocks[-2]
        a = max(0, first.a - sum(k not in kept for k in range(first.b)))
        b = min(len(nearby), last.a + last.size + sum(k not in kept for k in range(last.b + last.size, len(mine))))
        used.update((id(others[w[2]]), w[3]) for w in nearby[a:b])
    return out


def _alone(lines: List[Line], whole: List[Line], other: List[Line], used: Optional[Set[Tuple[int, int]]] = None) -> List[Line]:
    """What of LINES, one window's, OTHER, the other window's, does not have.

    It has a line where its own hold the same words in a row at that time, or most of it as `_lacks` says, or where it
    heard the same sound in other words: lines over all of that time with half as many words and, from JOIN_WORDS words
    on, half of its letters. A line that stands in WHOLE too, all this window heard, is no such other hearing, and past
    the other's last word its sound may have ended.
    """
    odd = [o for o in other if not _stands_in(o, whole) and not any(_stands_in(ln, [o]) for ln in whole)]
    last = max([o["end_s"] for o in other], default=0.0)
    used = used if used is not None else set()

    def heard(ln: Line) -> bool:
        long = ln["end_s"] - ln["start_s"]
        over = sum(max(0.0, min(ln["end_s"], o["end_s"]) - max(ln["start_s"], o["start_s"])) for o in odd)
        near = [w for w in _words(odd, ln["start_s"] - 1.0, ln["end_s"] + 1.0) if (id(odd[w[2]]), w[3]) not in used]
        words, mine = {(id(odd[w[2]]), w[3]) for w in near}, "".join(_near(ln, [ln]))
        # A mishearing keeps most of a sentence's letters; a sentence of other letters is one the other window missed.
        alike = sum(m.size for m in difflib.SequenceMatcher(None, mine, "".join(w[0] for w in near), False).get_matching_blocks())
        if len(ln["text"].split()) >= JOIN_WORDS and 2 * alike < len(mine):
            return False
        if ln["end_s"] <= last and over > 0 and over >= max(long / 2, long - 0.5) and \
                2 * len(words) >= len(ln["text"].split()):
            used.update(words)
            return True
        return False
    out: List[Line] = []
    reserved = {j: i for i, j in _line_pairs(whole, other).items()}
    # Exact counterparts go first, including short reserved replies beside a missing promise. Among competing
    # hearings, prefer a segment's own times over an interpolated fragment.
    for ln in sorted(lines, key=lambda ln: (_matching_words(ln, other, used) is None, not any(ln is w for w in whole))):
        origin = next((i for i, w in enumerate(whole) if w is ln), None)
        if origin is None:      # _rest produced a fragment: its original line may use its own reserved match
            origin = next((i for i, w in enumerate(whole) if w["start_s"] - 0.001 <= ln["start_s"] and
                           ln["end_s"] <= w["end_s"] + 0.001 and _stands_in(ln, [w])), None)
        # A longer line also heard separately by this window is another sentence, not this reply repeated in it.
        other_lines = [o for j, o in enumerate(other) if (j not in reserved or reserved[j] == origin) and
                       (len(o["text"].split()) <= len(ln["text"].split()) or
                        not _stands_in(o, [w for w in whole if w is not ln]))]
        match = _matching_words(ln, other_lines, used)
        if match is not None:
            used.update(match)       # one counterpart can remove only one explicit occurrence
        else:
            lacks = _lacks(ln, odd, used) if odd else None
            out += lacks if lacks is not None else [] if heard(ln) else [ln]
    return sorted(out, key=lambda ln: ln["start_s"])


def _join_by_clock(before: List[Line], after: List[Line]) -> List[Line]:
    """Both windows' lines where they share no run of words: a line goes only where the other window has it.

    Whisper may stamp a window's first line from the window's start over seconds of silence, so a start alone says
    nothing. What is in doubt stays, twice at worst.
    """
    new = _alone(after, after, before)
    # An earlier line that excused a later one must stay, even when its word occurs in another new sentence too.
    old = [ln for ln in before if not _stands_in(ln, new) or
           any(_stands_in(a, [ln]) or _stands_in(ln, [a]) for a in after if a not in new)]
    return sorted(old + new, key=lambda ln: ln["start_s"])


def join(before: List[Line], after: List[Line], edge_s: float) -> List[Line]:
    """The lines of two windows that both heard OVERLAP_S on each side of EDGE_S, with that stretch once.

    The longest run of words both have there says where one goes over into the other, inside a line if need be, so a
    sentence cut by either window's end is whole. What only one of them heard on the other's side of that place stays
    too, as a line. With no such run `_join_by_clock` decides.
    """
    lo, hi = edge_s - OVERLAP_S - 1.0, edge_s + OVERLAP_S + 1.0     # what both could hear, and a second for the clocks
    old = min([lo] + [ln["start_s"] - 1.0 for ln in after])         # nothing that ended before it is compared
    done, before = [ln for ln in before if ln["end_s"] < old], [ln for ln in before if ln["end_s"] >= old]
    a, b = _words(before, lo, hi), _words(after, lo, hi)
    paired = _span_pairs(before, after)
    in_a, in_b, size = _common_run(a, b, paired)
    if size < JOIN_WORDS:
        return sorted(done + _join_by_clock(before, after), key=lambda ln: ln["start_s"])
    n = min(range(size), key=lambda k: abs(a[in_a + k][1] - edge_s))
    _, _, ai, ak = a[in_a + n]
    _, _, bi, bk = b[in_b + n]
    a_line, b_line = before[ai], after[bi]
    # Similar promises at separate times may be two utterances with different days, not two hearings of one.
    if a_line["end_s"] < b_line["start_s"] or b_line["end_s"] < a_line["start_s"]:
        return sorted(done + _join_by_clock(before, after), key=lambda ln: ln["start_s"])
    a_toks, b_toks = a_line["text"].split(), b_line["text"].split()
    joined = {"start_s": a_line["start_s"], "end_s": max(a_line["start_s"], b_line["end_s"]),
              "text": " ".join(a_toks[:ak] + b_toks[bk:])}
    # the earlier window's words past the run, and the later one's before it
    a_last, a_end, b_first, b_start = _run_ends(before, after, a[in_a + size - 1], b[in_b + size - 1], a[in_a], b[in_b], paired)
    toks = before[a_last]["text"].split()
    a_cut = _pieces(before[a_last], a_end + 1, len(toks), {k for i, k in paired if i == a_last})
    b_cut = _pieces(after[b_first], 0, b_start, {k for i, k in paired.values() if i == b_first})
    # Words already joined cannot also excuse deleting an unmatched fragment, such as its missing due day.
    used_b = {(id(after[w[2]]), w[3]) for w in b[in_b:in_b + size]}
    used_a = {(id(before[w[2]]), w[3]) for w in a[in_a:in_a + size]}
    late = _mend(_alone(a_cut + before[a_last + 1:], before, after, used_b), a_cut, before[a_last])
    early = _mend(_alone(after[:b_first] + b_cut, after, before, used_a), b_cut, after[b_first])
    rest = [dict(ln, start_s=max(ln["start_s"], joined["start_s"]), end_s=max(ln["end_s"], joined["start_s"]))
            for ln in after[bi + 1:]]       # the two windows' clocks may differ: the lines stay in order of time
    return sorted(done + before[:ai] + early + [joined] + late + rest, key=lambda ln: ln["start_s"])


# ---------------------------------------------------------------- state

def _row_part(state_dir: Path, part: Part) -> Tuple[Path, Dict[str, Any], Dict[str, Any]]:
    """(row path, row, this version's entry): refuses a meeting that is not the owner's, stops at a newer version or a
    close."""
    path, row = _cut()._load_own_row(state_dir, part.rec_id)
    entry = _cut()._find_by_part(list(row.get("parts") or ()), part.part_id)
    if entry is None or entry.get("version") != part.version:
        raise Stopped("replaced")
    if entry.get("sound_dropped"):
        raise Stopped("closed")
    return path, row, entry


def part_dir(state_dir: Path, part: Part) -> Path:
    return _cut().work_dir(state_dir, part.rec_id) / "parts" / part.part_id / f"v{part.version}"


def read_transcript(state_dir: Path, rec_id: str, part_id: str, version: int) -> Optional[Dict[str, Any]]:
    """The finished transcript of one part version, or None; its lines count seconds from the part's `started`."""
    doc = _read_json(part_dir(state_dir, Part(rec_id, part_id, version)) / "transcript.json")
    return doc if doc is not None and isinstance(doc.get("lines"), list) else None


def _read_json(path: Path) -> Optional[Dict[str, Any]]:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return None
    return doc if isinstance(doc, dict) else None


def _checkpoint(folder: Path, frames: int) -> List[Dict[str, Any]]:
    """The windows already heard, or none where the file does not read as a run from the sound's start."""
    doc = _read_json(folder / "checkpoint.json") or {}
    at = 0
    windows = doc.get("windows") if doc.get("frames") == frames else None
    for w in windows if isinstance(windows, list) else ():
        if not isinstance(w, dict) or w.get("from") != at or not isinstance(w.get("to"), int) or \
                not at < w["to"] <= frames or not isinstance(w.get("lines"), list):
            return []
        at = w["to"]
    return windows if isinstance(windows, list) else []


def _drop_sound(folder: Path) -> None:
    for f in list(folder.glob("chunk-*.wav")) + [folder / "checkpoint.json"]:
        with contextlib.suppress(OSError):
            f.unlink()


def _finish(state_dir: Path, part: Part, windows: List[Dict[str, Any]], frames: int, now_iso: str) -> int:
    """Write the transcript, name it in the row, then let the sound go: a kill between any two is mended by `sweep`."""
    lines: List[Line] = []
    for w in windows:
        lines = join(lines, w["lines"], w["from"] / RATE) if w["from"] else list(w["lines"])
    rec = _rec()
    with rec._locked(state_dir):
        _row_part(state_dir, part)
        folder = part_dir(state_dir, part)
        rec.write_json_0600(folder / "transcript.json", {
            "part_id": part.part_id, "version": part.version, "duration_s": round(frames / RATE, 3),
            "transcribed": now_iso, "lines": lines,
        })
        _settle_locked(state_dir, part)
    return len(lines)


def _settle_locked(state_dir: Path, part: Part) -> None:
    """Under the state lock: name a finished transcript in its row and delete the sound it came from."""
    path, row, entry = _row_part(state_dir, part)
    doc = read_transcript(state_dir, *part)
    if doc is None:
        return
    folder = part_dir(state_dir, part)
    if not entry.get("transcript_file"):
        entry["transcript_file"] = str((folder / "transcript.json").relative_to(_cut().work_dir(state_dir, part.rec_id)))
        entry["transcribed"] = doc.get("transcribed")
        _rec().write_json_0600(path, row)
    _drop_sound(folder)


def _abandoned(staging: Path) -> bool:
    """True for a staging folder whose run is gone."""
    m = STAGING_RE.fullmatch(staging.name)
    if m is None:
        return False
    try:
        if time.time() - staging.stat().st_mtime > STALE_STAGING_S:
            return True
        os.kill(int(m.group(1)), 0)
    except ProcessLookupError:
        return True
    except (OSError, OverflowError):
        return False
    return False


def _close_locked(state_dir: Path, rec_id: str, path: Path, row: Dict[str, Any]) -> None:
    """Under the state lock: let a closed meeting's sound go, and mark each part that was never heard."""
    parts = [p for p in row.get("parts") or () if isinstance(p, dict)]
    for p in parts:
        if not p.get("transcript_file"):
            p["sound_dropped"] = True           # and no longer pending
    _rec().write_json_0600(path, row)
    for p in parts:
        _drop_sound(part_dir(state_dir, Part(rec_id, p["part_id"], p["version"])))


def sweep(state_dir: Path, rec_id: str, closed: bool = False) -> None:
    """Delete what a killed run left in one meeting's work folder, and at its close every sound file.

    Transcripts and captions stay. Of a meeting that is not the owner's own only dead staging folders go (S8 moves
    the rest), but the close of one `plan` has since skipped clears its sound too.
    """
    cut = _cut()
    root = cut.work_dir(state_dir, rec_id)
    with _rec()._locked(state_dir):
        for d in root.glob(".staging-*"):
            if _abandoned(d):
                shutil.rmtree(d, ignore_errors=True)
        try:
            row = cut._load_own_row(state_dir, rec_id)[1]
        except cut.CutRefused:
            path = state_dir / "meetings" / f"{rec_id}.json"
            row = _read_json(path) or {}
            if closed and row.get("owner") == "skipped":
                _close_locked(state_dir, rec_id, path, row)
            return
        named = {(p.get("part_id"), f"v{p.get('version')}"): p for p in row.get("parts") or () if isinstance(p, dict)}
        # `plan` set a row that did not read aside: the parts it names are not in the new one, and are nobody's leftovers
        aside = any((state_dir / "meetings").glob(f"{rec_id}.json.unread-*"))
        for d in root.glob("parts/p-*/v*"):
            p = named.get((d.parent.name, d.name))
            if p is None and aside and not any(d.parent.name == part_id for part_id, _ in named):
                continue
            if p is None:
                if cut.PART_ID_RE.fullmatch(d.parent.name) and cut.VERSION_DIR_RE.fullmatch(d.name):
                    shutil.rmtree(d, ignore_errors=True)
                continue
            for tmp in d.glob(".*.tmp"):        # a write cut short: every writer here holds this lock
                with contextlib.suppress(OSError):
                    tmp.unlink()
            if p.get("sound_dropped"):
                _drop_sound(d)
                continue
            _settle_locked(state_dir, Part(rec_id, p["part_id"], p["version"]))
        if closed:
            _close_locked(state_dir, rec_id, *cut._load_own_row(state_dir, rec_id))


# ---------------------------------------------------------------- the run

@contextlib.contextmanager
def _only_one(state_dir: Path) -> Iterator[Optional[int]]:
    """The held lock descriptor, or None when another transcriber runs; the fork worker closes its inherited copy."""
    _rec()._ensure_dir_0700(state_dir)
    fd = os.open(str(state_dir / ".transcribe.lock"), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield None
            return
        yield fd
    finally:
        os.close(fd)


def _transcribe_part(state_dir: Path, part: Part, hold: Callable[[], Optional[str]], whisper: Whisper, folder: Path,
                     log: Callable[[str], None], now_iso: Callable[[], str], held_fd: int) -> Dict[str, Any]:
    """Hear one part version to its end, or to the first window a meeting holds."""
    rec = _rec()
    entry = _row_part(state_dir, part)[2]
    root = _cut().work_dir(state_dir, part.rec_id)
    sound = Sound([root / c["file"] for c in entry.get("chunks") or ()])
    if not sound.frames:
        raise Stopped("no_sound")
    windows = _checkpoint(part_dir(state_dir, part), sound.frames)
    at = windows[-1]["to"] if windows else 0
    over = int(OVERLAP_S * RATE)
    while at < sound.frames:
        _row_part(state_dir, part)              # placed elsewhere or replaced since the last window
        why = hold()
        if why is not None:
            return {"status": "held", "reason": why, "heard_s": round(at / RATE), "windows": len(windows)}
        to, began = sound.next_edge(at), time.monotonic()
        lines = _hear(sound, max(0, at - over), min(sound.frames, to + over), folder, whisper, held_fd)
        windows.append({"from": at, "to": to, "lines": lines})
        with rec._locked(state_dir):
            _row_part(state_dir, part)
            rec.write_json_0600(part_dir(state_dir, part) / "checkpoint.json",
                                {"frames": sound.frames, "windows": windows})
        log(f"{part.rec_id} part={part.part_id} v={part.version} window={len(windows)} "
            f"sound={(to - at) / RATE:.0f}s took={time.monotonic() - began:.0f}s lines={len(lines)}")
        at = to
    n = _finish(state_dir, part, windows, sound.frames, now_iso())
    return {"status": "done", "heard_s": round(sound.frames / RATE), "windows": len(windows), "lines": n}


def _why_stopped(state_dir: Path, part: Part, e: Exception) -> str:
    """The closed word for a part that stopped; sound that went because the row moved on is not said to be missing."""
    cut = _cut()
    try:
        _row_part(state_dir, part)
    except cut.CutRefused:
        return "not_own"
    except Stopped as moved:
        return str(moved)
    return str(e)


def pending(state_dir: Path, rec_id: Optional[str] = None) -> List[Part]:
    """Part versions with no transcript yet, the meeting that ended first before the others; own meetings alone."""
    cut = _cut()
    rows = []
    if rec_id is not None:
        rows.append(cut._load_own_row(state_dir, rec_id)[1])
    else:
        for path in sorted((state_dir / "meetings").glob("rec-*.json")):
            with contextlib.suppress(cut.CutRefused):       # not the owner's own, or a row `plan` sets aside
                rows.append(cut._load_own_row(state_dir, path.stem)[1])
    rows.sort(key=lambda r: str(r.get("end") or ""))
    return [Part(r["id"], p["part_id"], p["version"]) for r in rows for p in r.get("parts") or ()
            if isinstance(p, dict) and not (p.get("transcript_file") or p.get("sound_dropped"))]


def transcribe(
    hold: Callable[[], Optional[str]],
    rec_id: Optional[str] = None,
    state_dir: Optional[Path] = None,
    log_path: Optional[Path] = None,
    whisper: Optional[Whisper] = None,
    now: Optional[Callable[[], datetime.datetime]] = None,
) -> Dict[str, Any]:
    """Transcribe what is cut and not yet heard, until done or until HOLD names a meeting; one run at a time.

    HOLD is asked before each window and answers one of reclivelib's words, or None. A part that fails is said and
    the next one goes on; its checkpoint stands for the next run.
    """
    cut, rec = _cut(), _rec()
    st_dir = Path(os.path.realpath(state_dir or rec.default_state_dir()))

    def log(line: str) -> None:
        rec.append_log_0600(log_path, "transcribe\t" + line)

    def now_iso() -> str:
        return rec.rfc3339(now() if now else datetime.datetime.now(datetime.timezone.utc))

    if rec_id is not None:
        cut._load_own_row(st_dir, rec_id)
    with _only_one(st_dir) as alone:
        if alone is None:
            return {"status": "busy", "parts": []}
        for d in sorted((st_dir / "work").glob("rec-*")):
            sweep(st_dir, d.name)
        todo = pending(st_dir, rec_id)
        done: List[Dict[str, Any]] = []
        status = "done"
        if todo:
            whisper = whisper or find_whisper()
        for part in todo:
            staging = cut._ensure_tree_0700(st_dir, "work", part.rec_id, f".staging-{os.getpid()}-{secrets.token_hex(6)}")
            try:
                res = _transcribe_part(st_dir, part, hold, whisper, staging, log, now_iso, alone)
            except (Stopped, cut.CutRefused) as e:
                res = {"status": "stopped", "reason": _why_stopped(st_dir, part, e)}
            finally:
                shutil.rmtree(staging, ignore_errors=True)
            res.update(id=part.rec_id, part_id=part.part_id, version=part.version)
            done.append(res)
            if res["status"] != "done":
                log(f"{part.rec_id} part={part.part_id} v={part.version} {res['status']} reason={res['reason']}")
            if res["status"] == "held":
                status = "held"
                break
        if status == "done" and any(r["status"] == "stopped" for r in done):
            status = "stopped"
        return {"status": status, "parts": done, "left": len(todo) - sum(r["status"] == "done" for r in done)}


def format_transcribe(res: Dict[str, Any], holds: Dict[str, str]) -> str:
    """One opaque line per part, then what is left."""
    if res["status"] == "busy":
        return "another transcriber is running"
    lines = []
    for r in res["parts"]:
        head = f"{r['id']}  {r['part_id']}  v{r['version']}  {r['status']}"
        if r["status"] == "done":
            lines.append(f"{head}  heard={r['heard_s']}s  windows={r['windows']}  lines={r['lines']}")
        else:
            more = f"  heard={r['heard_s']}s  {holds[r['reason']]}" if r["status"] == "held" else ""
            lines.append(f"{head}  {r['reason']}{more}")
    return "\n".join(lines + [f"parts left: {res['left']}"])
