"""telegram-rig's voice notes: audio already fetched, turned into words on this machine by macOS's afconvert and
whisper.cpp, the steps Sparks takes with a memo, and how a message holding one prints. Nothing here talks to Telegram
or to any network, and nothing here keeps or logs a transcript: it is the words of whoever spoke, handed to the caller.
"""
import array
import contextlib
import datetime as dt
import math
import os
import re
import resource
import shutil
import signal
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

# Voice notes. The size is the Bot API's own ceiling for getFile, kept on both roads; an idea has no length cap, since
# Sparks takes its time, while a `read` is waited for.
VOICE_BYTES = 20 * 1024 * 1024
VOICE_SECS = 15 * 60
VOICE_RUN = 10
WAV_BYTES = VOICE_SECS * 32000 + 65536  # that long at 16 kHz, 16 bits and one channel, and its header
TOO_LONG = "longer than %d minutes" % (VOICE_SECS // 60)
VOICE_EXT = {"audio/mpeg": ".mp3", "audio/mp3": ".mp3", "audio/mp4": ".m4a", "audio/m4a": ".m4a", "audio/x-m4a": ".m4a",
             "video/mp4": ".mp4"}  # what a client other than Telegram's own may send; its own voice notes are Ogg Opus
QUIET_PEAK = 100  # of 32,767: a recording that never gets louder holds no speech, and whisper answers it with "you"
WHISPER = os.environ.get("WHISPER_BIN") or "whisper-cli"
MODEL = Path(os.path.expanduser(os.environ.get("WHISPER_MODEL") or str(Path.home() / ".cache/whisper/ggml-large-v3-turbo.bin")))
NOT_WORDS = re.compile(r"(?:\s|\[[^\]]*\]|\([^)]*\)|\*[^*]*\*|[.\u2026\u266a-])*")  # whisper's [BLANK_AUDIO], (wind), *music*
CHILD = []  # the converter or whisper now running, for the signal that ends the rig


def voice_ext(mime: object) -> str:
    return VOICE_EXT.get(str(mime or "").split(";")[0].strip().lower(), ".ogg")


def length(secs: object) -> "float | None":
    """The length the sender's app wrote, or None where it is no length at all."""
    good = isinstance(secs, (int, float)) and not isinstance(secs, bool) and math.isfinite(secs) and secs >= 0
    return secs if good else None


def clock(secs: object) -> str:
    if length(secs) is None:
        return "of unknown length"
    n = int(secs)
    return "%d:%02d:%02d" % (n // 3600, n % 3600 // 60, n % 60) if n >= 3600 else "%d:%02d" % (n // 60, n % 60)


def stamp(epoch: "float | None") -> str:
    if epoch is None:
        return "-"
    return dt.datetime.fromtimestamp(float(epoch)).astimezone().strftime("%Y-%m-%d %H:%M")


def notes(n: int) -> str:
    return "%d voice note%s" % (n, "" if n == 1 else "s")


def held_words(n: int, why: str) -> str:
    return "%s held for the next run (%s)" % (notes(n), why)


def left_behind(road: str, n: int, oldest: float) -> str:
    """`check`'s line on the notes a road holds on this host that no run asks for."""
    by, what, where = (("", "host, road or pairing", "the chat with the bot") if road == "bot" else
                       (" by the %s road" % road, "host or road", road))
    return ("owed  %s held here%s that no run asks for, since the intake's %s changed, the oldest of %s: still in %s — record "
            "again, or change it back" % (notes(n), by, what, stamp(oldest), where))


def cannot_transcribe() -> str:
    """Why this host turns no speech into text, or ""."""
    if not shutil.which("afconvert"):
        return "no afconvert here, which is part of macOS"
    if not shutil.which(WHISPER):
        return "whisper-cli is not installed"
    return "" if os.path.isfile(MODEL) else "whisper's model is missing"


def check_voice() -> None:
    """`check`'s line on voice notes: never a failure, since every message still prints and Sparks keeps a recording."""
    why = cannot_transcribe()
    if not shutil.which("afconvert"):
        print("note  voice notes: %s — `read` prints them untranscribed; a Mac transcribes them" % why)
    elif why:
        print("owed  voice notes: %s — `read` prints them untranscribed, and a Sparks here keeps a voice idea waiting; it "
              "takes `brew install whisper-cpp` and the model at %s" % (why, MODEL))
    elif "Oggf" not in (output_of(["afconvert", "-hf"], 60, both=True)[0] or ""):
        print("owed  voice notes: this macOS's afconvert does not list Ogg, the format they come in: `read` may print them "
              "untranscribed, and a Sparks here keep a voice idea waiting")
    else:
        print("ok    voice notes: this host transcribes them (%s, %s)" % (WHISPER, MODEL.name))


def over_cap(voice: dict) -> str:
    """Why a note is not fetched. Its length is the sender's own word; `transcribe` holds the audio itself to the cap."""
    if voice.get("once"):
        return "its sender lets it be heard once only"
    if (voice.get("size") or 0) > VOICE_BYTES:
        return "over %d MB" % (VOICE_BYTES >> 20)
    return TOO_LONG if (length(voice.get("secs")) or 0) > VOICE_SECS else ""


@contextlib.contextmanager
def voice_folder(d: Path) -> Iterator:
    """The audio's folder, mode 0700, gone on every exit: a signal that ends the rig stops the program reading it and
    removes it first."""

    def ended(num: int, _frame: object) -> None:
        for p in CHILD:
            with contextlib.suppress(OSError):
                os.kill(p.pid, signal.SIGKILL)
        shutil.rmtree(str(d), ignore_errors=True)
        signal.signal(num, signal.SIG_DFL)
        os.kill(os.getpid(), num)
    was = {}
    try:
        for num in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            if signal.getsignal(num) not in (signal.SIG_IGN, None):
                was[num] = signal.signal(num, ended)
        d.mkdir(mode=0o700)
        yield d
    finally:
        shutil.rmtree(str(d), ignore_errors=True)
        for num, handler in was.items():
            signal.signal(num, handler)


def output_of(args: list, limit: int, file_cap: int = 0, both: bool = False) -> tuple:
    """(stdout, "") or (None, why): a local program, its own words on stderr never passed on (`both`: read
    with stdout, whatever it exits: afconvert prints its format list and exits 2).
    With `file_cap` the system ends it (SIGXFSZ) at a file of that many bytes: a converter's note was too long."""
    name = os.path.basename(args[0])
    hard = resource.getrlimit(resource.RLIMIT_FSIZE)[1]  # a cap above the host's own cannot be set
    file_cap = file_cap if hard == resource.RLIM_INFINITY else min(file_cap, hard)
    try:
        p = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT if both else subprocess.DEVNULL,
                             preexec_fn=(lambda: resource.setrlimit(resource.RLIMIT_FSIZE, (file_cap, file_cap))) if file_cap else None)
    except (OSError, subprocess.SubprocessError) as e:
        return None, "%s did not start (%s)" % (name, getattr(e, "strerror", None) or e)
    CHILD[:] = [p]
    try:
        out = p.communicate(timeout=limit)[0]
    except subprocess.TimeoutExpired:
        p.kill()
        p.communicate()
        return None, "%s ran past %d minutes" % (name, limit // 60)
    finally:
        CHILD.clear()
    if both:
        return out.decode("utf-8", "replace"), ""
    if p.returncode == -signal.SIGXFSZ:
        return None, TOO_LONG
    return (out.decode("utf-8", "replace"), "") if p.returncode == 0 else (None, "%s failed (exit %d)" % (name, p.returncode))


def samples(wav: Path) -> "array.array | None":
    """A 16-bit WAV's samples, or None. Read by hand: afconvert marks what it made from Ogg or mp4 as "extensible", which
    Python's `wave` refuses before 3.12."""
    try:
        data = wav.read_bytes()
    except OSError:
        return None
    at, bits = 12, 0
    while data[:4] == b"RIFF" and at + 8 <= len(data):
        kind, size = data[at:at + 4], int.from_bytes(data[at + 4:at + 8], "little")
        if kind == b"fmt ":
            bits = int.from_bytes(data[at + 22:at + 24], "little")
        elif kind == b"data" and bits == 16:
            body = data[at + 8:at + 8 + size]
            out = array.array("h", body[:len(body) // 2 * 2])
            if sys.byteorder == "big":
                out.byteswap()
            return out
        at += 8 + size + size % 2
    return None


def transcribe(folder: Path, sound: bytes, ext: str) -> tuple:
    """(the words, "") or (None, why), by the steps and flags Sparks takes with a memo; nothing leaves this machine."""
    src, wav = folder / ("note" + ext), folder / "note.wav"
    try:
        src.write_bytes(sound)
        _, why = output_of(["afconvert", "-f", "WAVE", "-d", "LEI16@16000", "-c", "1", str(src), str(wav)], 120,
                           file_cap=WAV_BYTES)
        if why:
            return None, why
        heard = samples(wav)
        if heard is None:
            return None, "its audio did not read once converted"
        if not heard or max(max(heard), -min(heard)) <= QUIET_PEAK:
            return None, "no speech in it"
        del heard
        vad = os.environ.get("WHISPER_VAD") or ""
        out, why = output_of([WHISPER, "-m", str(MODEL), "-l", "auto"] + (["--vad", "-vm", vad] if vad and os.path.isfile(vad)
                             else []) + ["-mc", "0", "-nt", "-np", str(wav)], VOICE_SECS)
        if why:
            return None, why
        words = " ".join(out.split())
        return (None, "no speech in it") if NOT_WORDS.fullmatch(words) else (words, "")
    finally:
        for p in (src, wav):
            with contextlib.suppress(OSError):
                p.unlink()


def hear(folder: Path, rows: list, sounds: dict) -> None:
    """Each downloaded note's words into its row, or why there are none; a failure is that row's alone."""
    if not sounds:
        return
    try:
        with voice_folder(folder) as d:
            for m in rows:
                if m["id"] in sounds:
                    m["voice"]["words"], m["voice"]["why"] = transcribe(d, sounds.pop(m["id"]), m["voice"]["ext"])
    except OSError as e:
        for m in rows:
            if m["id"] in sounds or m.get("voice") and not m["voice"].get("words") and not m["voice"]["why"]:
                m["voice"]["why"] = "its audio could not be written here (%s)" % (e.strerror or e)


def media_label(m: dict) -> str:
    """`[photo] `, `[voice 0:42] the words `, or `[voice 0:42, not transcribed: why] `; "" for text alone."""
    if not m.get("media"):
        return ""
    voice = m.get("voice")
    if not voice:
        return "[%s] " % m["media"]
    what = "%s %s" % (m["media"], clock(voice.get("secs")))
    return "[%s] %s " % (what, voice["words"]) if voice.get("words") else "[%s, not transcribed: %s] " % (what, voice["why"])


def as_json(m: dict) -> dict:
    """A message for --json: a voice note's words stand apart from the text its sender typed under it."""
    row = dict(m)
    if m.get("voice"):
        row["voice"] = {"seconds": length(m["voice"].get("secs")), "transcript": m["voice"].get("words"),
                        "not_transcribed": m["voice"]["why"] or None}
    return row
