#!/usr/bin/env python3
"""telegram-rig's voice notes: `read` prints a local transcript, `ideas` files the owner's own as audio.

The tool runs as a process on the stub Bot API of telegram.py and the fake user API; afconvert and whisper are
stand-ins first on PATH, which do what a note's own bytes tell them. Every note is made-up text, never a recording.
One case runs macOS's real afconvert on a tone made here. Loopback only; runs on macOS and Linux.
  voice.py          every group, each in a process of its own, at the same time
  voice.py GROUP    one of them
"""
import array
import json
import math
import os
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import threading
import time
import wave
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import telegram as rig
from telegram import check

STAND_IN = r'''#!%s
import json, os, signal, struct, sys, time
signal.signal(signal.SIGXFSZ, signal.SIG_DFL)  # Python ignores it, a plain program does not
me, args, log = os.path.basename(sys.argv[0]), sys.argv[1:], os.environ["VOICE_LOG"]
if args == ["-hf"]:
    sys.exit("no such format" if os.environ.get("VOICE_NO_OGG") else "    'Oggf' = Ogg (.opus, .ogg, .oga)")  # on stderr and a failed exit, as the real one
src = args[-2] if me == "afconvert" else args[-1]
folder = os.path.dirname(src)
word = open(src if me == "afconvert" else src + ".word").read()
with open(log, "a") as f:
    f.write(json.dumps({"me": me, "args": args, "mode": os.stat(folder).st_mode & 0o777, "pid": os.getpid()}) + "\n")
if word == "hang in " + me:
    time.sleep(120)
if word == "break in " + me:
    sys.stderr.write("stand-in: private words\n")
    sys.exit(3)
if me == "afconvert":
    n = 16000 * 60 * 60 if word == "an hour" else 1600
    with open(args[-1], "wb") as w:  # marked "extensible", as the real one marks what it made from Ogg
        w.write(b"RIFF" + struct.pack("<I", 2 * n + 60) + b"WAVEfmt " + struct.pack("<IHHIIHHHHI", 40, 0xFFFE, 1, 16000, 32000, 2, 16, 22, 16, 4)
                + b"\x01\0\0\0\0\0\x10\0\x80\0\0\xaa\0\x38\x9b\x71" + b"data" + struct.pack("<I", 2 * n))
        w.write((b"\0\0" if word == "silence" else b"\0\x20") * n if word != "garbled" else b"")
    if word == "garbled":
        open(args[-1], "wb").write(b"not a WAV")
    open(args[-1] + ".word", "w").write(word)
else:
    print({"nothing": "", "blank": " [BLANK_AUDIO]\n (wind)"}.get(word, "\n heard:\n  " + word))
''' % sys.executable


class Box:
    """A host of its own with stand-ins for both programs, a model, a bot, an app, a session and an inbox."""

    def __init__(self, T: Path, base: str) -> None:
        self.T, self.bin, self.log, self.fake = T, T / "bin", T / "programs.jsonl", T / "fake.json"
        for d in (self.bin, T / "home", T / "inbox"):
            d.mkdir()
        for name in ("afconvert", "whisper-cli"):
            (self.bin / name).write_text(STAND_IN)
            (self.bin / name).chmod(0o755)
        (T / "model.bin").write_text("a model\n")
        self.state = T / "state/telegram-rig"
        self.folder, self.cursor = self.state / "voice", self.state / "ideas-self.json"
        self.inbox = T / "inbox"
        self.env = rig.clean_env(T, base)
        for k in ("CLAUDE_CODE_DISABLE_BACKGROUND_TASKS", "CLAUDE_REPOS_JSON", "WHISPER_VAD", "WHISPER_BIN"):
            self.env.pop(k, None)
        self.env.update({"TELEGRAM_RIG_USER_FAKE": str(self.fake), "VOICE_LOG": str(self.log),
                         "PATH": "%s:/usr/bin:/bin" % self.bin, "WHISPER_MODEL": str(T / "model.bin")})
        rig.write_bot(T, {"token": rig.TK, "bot_id": rig.BOT_ID, "bot_username": "rig_bot", "owner": rig.OWNER})
        self.chats("bot")
        for p, body in ((T / "config/telegram-rig/api.json", json.dumps({"api_id": rig.API_ID, "api_hash": rig.API_HASH})),
                        (self.state / "user.session", "a fake session\n")):
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body)
            p.chmod(0o600)

    def chats(self, road: str) -> None:
        rig.write_config(self.T, {"ideas": {"inbox": str(self.inbox), "host": "alpha",
                                            **({"chats": ["self"]} if road == "self" else {})}})

    def talk(self, *msgs: dict, **over: object) -> None:
        """Saved Messages holding these; another chat holds a voice note no read here may fetch."""
        doc = rig.fake_doc(**over)
        doc["dialogs"][0]["messages"] = list(msgs)
        doc["dialogs"][1]["messages"] = [note(900, "another chat's")]
        self.fake.write_text(json.dumps(doc))
        self.log.unlink(missing_ok=True)

    def said(self, key: str) -> list:
        return json.loads(self.fake.read_text()).get(key, [])

    def programs(self) -> list:
        return [json.loads(ln) for ln in self.log.read_text().splitlines()] if self.log.exists() else []

    def start(self, *args: str, **extra: str) -> subprocess.Popen:
        return subprocess.Popen([sys.executable, str(rig.TOOL), *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, stdin=subprocess.DEVNULL, env={**self.env, **extra},
                                preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))  # a job run by `&` ignores it

    def run(self, *args: str, **extra: str) -> tuple:
        p = self.start(*args, **extra)
        out, err = p.communicate(timeout=60)
        return p.returncode, out, err

    def read(self, *args: str, **extra: str) -> tuple:
        return self.run("read", "--chat", "self", *args, **extra)

    def files(self) -> list:
        return sorted(p.name for p in self.inbox.iterdir())

    def empty(self) -> None:
        for p in self.inbox.iterdir():
            p.unlink()


def note(mid: int, sound: str, secs: object = 42, media: str = "voice", mine: bool = True, text: str = "", **more: object) -> dict:
    voice = {"secs": secs, "size": more.pop("size", len(sound)), "ext": ".mp4" if media == "video note" else ".ogg",
             "once": more.pop("once", False)}
    return {"id": mid, "at": time.time() - 3600 + mid, "mine": mine, "from": "me" if mine else "Mate", "text": text,
            "media": media, "voice": voice, "sound": sound, **more}


def text(mid: int, words: str) -> dict:
    return {"id": mid, "at": time.time() - 3600 + mid, "mine": True, "from": "me", "text": words, "media": None}


def lines(out: str) -> list:
    """What each printed message says, its time and sender cut."""
    return [ln.split(": ", 1)[1] for ln in out.splitlines()[1:]]


def read_cases(b: Box) -> None:
    b.talk(note(1, "older, not printed"), text(2, "typed"), note(3, "qz gate"), note(4, "a round one", 7.9, "video note"),
           {**text(5, ""), "media": "photo"}, note(6, "with a caption", 3700, size=9, text="typed under it"), note(7, "x", None))
    rc, out, err = b.read("--last", "6")
    check("V1 a voice and a round note print their words, their length before them; a note too long prints why", (rc, err, lines(out)),
          (0, "", ["typed", "[voice 0:42] heard: qz gate", "[video note 0:07] heard: a round one", "[photo]",
                   "[voice 1:01:40, not transcribed: longer than 15 minutes] typed under it", "[voice of unknown length] heard: x"]))
    check("V1 one download each for the notes printed, no other chat's, no photo", sorted(b.said("downloads")), [3, 4, 7])
    check("V1 the history and the downloads, and no other call", b.said("calls"),
          ["connect", "get_messages"] + ["download_media"] * 3 + ["disconnect"])
    ran = b.programs()
    check("V1 the audio lies in a folder of mode 0700", {p["mode"] for p in ran}, {0o700})
    check("V1 Sparks' own steps, in the folder", [[a.replace(str(b.folder) + "/", "") for a in p["args"]] for p in ran[:2]],
          [["-f", "WAVE", "-d", "LEI16@16000", "-c", "1", "note.ogg", "note.wav"],
           ["-m", str(b.T / "model.bin"), "-l", "auto", "-mc", "0", "-nt", "-np", "note.wav"]])
    check("V1 a round note's file keeps its kind", any("note.mp4" in a for p in ran for a in p["args"]), True)
    check("V1 the folder is gone", b.folder.exists(), False)
    b.talk(note(3, "qz gate", text="typed under it"))
    check("V1 typed words stand apart from spoken ones", lines(b.read()[1]), ["[voice 0:42] heard: qz gate [typed under it] typed under it"])
    b.talk(note(3, "qz gate", text="typed under it"), note(4, "y", 901), text(5, "typed"))
    rc, out, _ = b.read("--json")
    got = json.loads(out)["messages"]
    check("V1 --json: the words in a field of their own", (rc, got[0]["text"], got[0]["voice"]),
          (0, "typed under it", {"seconds": 42, "transcript": "heard: qz gate", "not_transcribed": None}))
    check("V1 --json: why there are none", got[1]["voice"],
          {"seconds": 901, "transcript": None, "not_transcribed": "longer than 15 minutes"})
    check("V1 --json: typed text has no such field, and no audio is printed", ("voice" in got[2], '"sound"' in out), (False, False))
    left = [str(p) for d in (b.state, b.T / "config", b.T / "home") for p in d.rglob("*")
            if p.is_file() and "qz gate" in p.read_text(errors="replace")]
    check("V1 the words are kept in no file and no log", left, [])


def cap_cases(b: Box) -> None:
    big = 20 * 1024 * 1024
    b.talk(note(1, "at both caps", 900, size=1), note(2, "x", size=big + 1), note(3, "x", 901), note(4, "x", once=True))
    rc, out, _ = b.read()
    check("V2 each cap, and a note at its edge", (rc, lines(out)), (0, [
        "[voice 15:00] heard: at both caps", "[voice 0:42, not transcribed: over 20 MB]",
        "[voice 15:01, not transcribed: longer than 15 minutes]",
        "[voice 0:42, not transcribed: its sender lets it be heard once only]"]))
    check("V2 nothing over a cap is downloaded", b.said("downloads"), [1])
    b.talk(*[note(i, "n%d" % i) for i in range(1, 13)], note(13, "x", 901))
    rc, out, _ = b.read()
    check("V2 one read takes the newest ten, and prints all", (rc, lines(out)[:3], len(lines(out)), len(b.said("downloads"))),
          (0, ["[voice 0:42, not transcribed: past the newest 10, all one read takes]"] * 2 + ["[voice 0:42] heard: n3"], 13, 10))
    mod = rig.load_tool()
    mod.VOICE_BYTES = 4
    check("V2 a file bigger than it said is dropped", mod.fetched(None, lambda: b"12345"), (None, "over 0 MB", ""))
    b.talk(note(1, "an hour", 5), note(2, "y", -3), note(3, "z", float("nan")), note(4, "w", float("inf")))
    rc, out, err = b.read()
    check("V2 a note longer than it claimed is stopped at the cap; a length that is none ends nothing", (rc, lines(out), "Traceback" in err),
          (0, ["[voice 0:05, not transcribed: longer than 15 minutes]"] + ["[voice of unknown length] heard: " + w for w in "yzw"], False))
    check("V2 and whisper never gets it", [p["me"] for p in b.programs()].count("whisper-cli"), 3)
    check("V2 --json has no length either", [m["voice"]["seconds"] for m in json.loads(b.read("--json")[1])["messages"]], [5, None, None, None])


def failure_cases(b: Box) -> None:
    def one(label: str, sound: str, why: str, fail: "dict | None" = None, downloads: int = 1, drop: str = "", **env: str) -> None:
        b.talk(text(1, "before"), note(2, sound), text(3, "after"), fail_download=fail or {})
        held = b.bin / drop
        if drop:
            held.rename(b.T / "held")
        rc, out, err = b.read(**env)
        if drop:
            (b.T / "held").rename(held)
        check("V3 %s: every message prints, and why" % label, (rc, lines(out), len(b.said("downloads")), b.folder.exists()),
              (0, ["before", "[voice 0:42, not transcribed: %s]" % why, "after"], downloads, False))
        check("V3 %s: no program's own words, no traceback" % label, ("private words" in out + err, "Traceback" in err), (False, False))
    one("whisper missing", "x", "whisper-cli is not installed", downloads=0, drop="whisper-cli")
    one("the model missing", "x", "whisper's model is missing", downloads=0, WHISPER_MODEL=str(b.T / "none.bin"))
    (b.T / "home/m.bin").write_text("a model\n")
    b.talk(note(1, "hi"))
    check("V3 a model named from ~ is read as Sparks reads it", lines(b.read(WHISPER_MODEL=os.path.join("~", "m.bin"))[1]), ["[voice 0:42] heard: hi"])
    shut = b.T / "shut"
    shut.mkdir(mode=0)
    if os.geteuid():
        one("a model in a folder this user cannot enter", "x", "whisper's model is missing", downloads=0, WHISPER_MODEL=str(shut / "m.bin"))
    shut.rmdir()
    b.talk(text(1, "before"), note(2, "x"))
    p = subprocess.run(["/bin/sh", "-c", 'ulimit -f 20000 && exec "$@"', "sh", sys.executable, str(rig.TOOL), "read", "--chat", "self"],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL, env=b.env, timeout=60)
    check("V3 a host's own limit on a file's size, under the converter's cap", (p.returncode, lines(p.stdout), "Traceback" in p.stderr),
          (0, ["before", "[voice 0:42] heard: x"], False))
    one("no afconvert, as on Linux", "x", "no afconvert here, which is part of macOS", downloads=0, drop="afconvert", PATH=str(b.bin))
    one("audio it cannot convert", "break in afconvert", "afconvert failed (exit 3)")
    one("audio that does not read once converted", "garbled", "its audio did not read once converted")
    one("whisper failing", "break in whisper-cli", "whisper-cli failed (exit 3)")
    for sound in ("nothing", "blank", "silence"):
        one("empty speech, %s" % sound, sound, "no speech in it")
    check("V3 silence never reaches whisper", [p["me"] for p in b.programs()], ["afconvert"])
    one("a refused download", "x", "Telegram refused the download (400: FAKE_REFUSED)", {"2": "said"})
    one("a lost line", "x", "the download failed (fake: no answer)", {"2": "unreached"})
    one("a wait", "x", "Telegram asks to wait 30s (FLOOD_WAIT)", {"2": "flood"})
    one("an empty file", "", "the download came back cut short")
    b.talk(note(1, "x", size=99), note(2, "y"))
    check("V3 a file shorter than it said, and the other still heard", lines(b.read()[1]),
          ["[voice 0:42, not transcribed: the download came back cut short]", "[voice 0:42] heard: y"])
    b.talk(note(1, "x"), note(2, "y"), fail_download={"2": "flood"})
    rc, out, _ = b.read()
    check("V3 after a wait no second download is asked", (rc, b.said("downloads"), out.count("FLOOD_WAIT")), (0, [2], 2))
    (b.T / "elsewhere").mkdir()
    b.folder.symlink_to(b.T / "elsewhere")
    b.talk(note(1, "x"), text(2, "typed"))
    rc, out, err = b.read()
    check("V3 a folder it cannot make its own: said, and every message prints",
          (rc, "its audio could not be written here" in out, lines(out)[1], "Traceback" in err, os.listdir(b.T / "elsewhere")),
          (0, True, "typed", False, []))
    b.folder.unlink()


def cleanup_cases(b: Box) -> None:
    for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        for where in ("afconvert", "whisper-cli"):
            b.talk(note(1, "hang in " + where))
            p = b.start("read", "--chat", "self")
            deadline = time.time() + 30
            while not any(r["me"] == where for r in b.programs()) and time.time() < deadline and p.poll() is None:
                time.sleep(0.05)
            there, child = b.folder.is_dir(), [r["pid"] for r in b.programs() if r["me"] == where][0]
            p.send_signal(sig)
            out, err = p.communicate(timeout=30)
            for _ in range(100):  # the kernel ends a killed child in its own time
                try:
                    os.kill(child, 0)
                except ProcessLookupError:
                    break
                time.sleep(0.05)
            else:
                child = None
            check("V4 %s while %s runs: the audio and the program are gone" % (sig.name, where),
                  (there, p.returncode, b.folder.exists(), child is not None, out, "Traceback" in err),
                  (True, -sig, False, True, "", False))
    b.folder.mkdir()
    (b.folder / "note.ogg").write_text("what a killed run left")
    b.talk(text(1, "typed"))
    rc, _, _ = b.run("chats")
    check("V4 the next user verb removes what a killed run left", (rc, b.folder.exists()), (0, False))
    mod = rig.load_tool()
    seen = []
    try:
        with mod.voicelib.voice_folder(b.folder) as d:
            seen.append(d.is_dir())
            raise RuntimeError("inside")
    except RuntimeError:
        seen.append(b.folder.exists())
    check("V4 an error inside it: the folder gone", seen, [True, False])


def gate_cases(b: Box) -> None:
    import fcntl
    b.talk(note(1, "x"))
    for marker in ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED"):
        rc, _, err = b.read(**{marker: "1"})
        check("V5 read refused under %s, nothing downloaded" % marker, (rc, marker in err, b.said("calls")), (2, True, []))
    with open(b.state / "user.lock", "w") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        rc, _, err = b.read()
    check("V5 the session's lock holds a download too", (rc, "another telegram-rig run" in err, b.said("calls")), (2, True, []))
    comms = b.T / "config/comms"
    comms.mkdir(mode=0o700)
    (comms / "book.json").write_text(json.dumps({"v": 1, "accounts": [{"id": "telegram", "rig": "telegram", "scopes": ["public"]}],
                                                 "contacts": [], "switched": {"telegram": {"v": 1, "source": "book"}}}))
    rc, _, _ = b.read()
    check("V5 on the comms book a read is refused before any download", (rc, b.said("calls")), (2, []))
    shutil.rmtree(comms)
    rc, out, _ = b.run("check")
    check("V5 check: ready", (rc, "ok    voice notes: this host transcribes them (whisper-cli, model.bin)" in out), (0, True))
    rc, out, _ = b.run("check", WHISPER_MODEL=str(b.T / "none.bin"))
    check("V5 check: a macOS whose afconvert lists no Ogg is owed", "owed  voice notes: this macOS" in b.run("check", VOICE_NO_OGG="1")[1], True)
    (b.bin / "afconvert").rename(b.T / "held")
    rc, out2, _ = b.run("check", PATH=str(b.bin))
    (b.T / "held").rename(b.bin / "afconvert")
    check("V5 check: no afconvert, as on Linux, is a note: nothing to install", ("note  voice notes: no afconvert" in out2, "brew" in out2), (True, False))
    check("V5 check: not ready is owed, never a failure", (rc, "owed  voice notes: whisper's model is missing" in out), (0, True))


def saved_cases(b: Box) -> None:
    b.chats("self")
    b.cursor.write_text(json.dumps({"last_id": 1, "scanned_id": 1}))

    def job(*args: str) -> tuple:
        rc, out, err = b.run("ideas", *args, CLAUDE_UNATTENDED="1")
        return rc, out + err, b.files(), json.loads(b.cursor.read_text())["scanned_id"]
    first = [note(2, "my idea"), note(3, "x", forward=True), note(4, "x", via_bot=True), note(5, "x", mine=False),
             note(6, "x", media="video note"), note(7, "x", size=20 * 1024 * 1024 + 1), note(8, "a long one", 7200, text="typed under it")]
    b.talk(*first)
    rc, out, files, at = job("--dry-run")
    check("V6 a dry run downloads nothing and names both", (rc, b.said("downloads"), files, at, out.count("would file telegram-self-")), (0, [], [], 1, 2))
    rc, out, files, at = job()
    check("V6 the owner's own voice notes are filed as audio, however long", (rc, files, at),
          (0, ["telegram-self-2.ogg", "telegram-self-8.md", "telegram-self-8.ogg"], 8))
    got = b.inbox / "telegram-self-2.ogg"
    check("V6 words typed under one file beside it", (b.inbox / "telegram-self-8.md").read_text(), "typed under it\n")
    check("V6 the bytes as Telegram gave them, at the message's time", (got.read_text(), int(got.stat().st_mtime)),
          ("my idea", int(first[0]["at"])))
    check("V6 nothing else is downloaded", b.said("downloads"), [2, 8])
    check("V6 no program runs: Sparks transcribes", b.programs(), [])
    entry = json.loads((b.state / "ideas-log.jsonl").read_text().splitlines()[-1])
    check("V6 the rest counted by kind", entry["skipped"], {"forward": 1, "via a bot": 1, "not the owner": 1, "not text": 1, "too big": 1})
    b.empty()  # Sparks took them
    check("V6 a second run files nothing", job()[2:], ([], 8))

    more = [note(9, "ninth"), text(10, "typed idea"), {**text(11, ""), "media": "photo"}, note(12, "twelfth")]
    b.talk(*first, *more, fail_download={"9": "said"})
    rc, out, files, at = job()
    check("V7 a failed download holds the cursor before its note, and is said; later ideas file",
          (rc, "1 voice note held for the next run (Telegram refused" in out, files, at), (2, True, ["telegram-self-10.md", "telegram-self-12.ogg"], 8))
    b.empty()
    b.talk(*first, *more, text(13, "newer"), fail_download={"9": "said"})
    rc, out, files, at = job()
    check("V7 still failing: only what is new files", (rc, files, at, b.said("downloads")), (2, ["telegram-self-13.md"], 8, [9]))
    b.empty()
    b.talk(*first, *more, text(13, "newer"))
    rc, out, files, at = job()
    check("V7 then the note files once, and nothing beside it", (rc, files, at, json.loads(b.cursor.read_text())["held"]),
          (0, ["telegram-self-9.ogg"], 13, []))
    b.empty()
    check("V7 and nothing files again", job()[2:], ([], 13))

    b.talk(note(14, "x"), text(15, "typed"), note(16, "y"), fail_download={"14": "flood"})
    rc, out, files, at = job()
    check("V8 check counts what is held", "owed  2 voice notes no run could download yet" in b.run("check", "--as-job")[1], True)
    check("V8 a wait: no second download, typed text still files", (rc, "2 voice notes held" in out, files, at, b.said("downloads")),
          (2, True, ["telegram-self-15.md"], 13, [14]))
    b.empty()
    b.talk(note(14, "x"), text(15, "typed"), note(16, "y"))
    (b.inbox / "telegram-self-14.ogg").write_text("x")  # a run cut between the note and its record
    rc, out, files, at = job()
    check("V8 a run cut after the note is no second one", (rc, "1 filed before" in out, files, at),
          (0, True, ["telegram-self-14.ogg", "telegram-self-16.ogg"], 16))
    b.empty()
    b.cursor.write_text(json.dumps({"last_id": 13, "scanned_id": 13, "held": ["x"]}))
    rc, out, _ = b.run("ideas")
    check("V8 a cursor whose list does not read refuses", (rc, b.files()), (2, []))

    b.cursor.write_text(json.dumps({"last_id": 13, "scanned_id": 13}))
    many = [note(14, "lost for good")] + [text(i, "idea %d" % i) for i in range(15, 265)]
    b.talk(*many, fail_download={"14": "said"})
    got = [len(job()[2]) for _ in range(2)]
    state = json.loads(b.cursor.read_text())
    check("V8 one note that never comes stops nothing behind it, however many", (got, state["scanned_id"], state["read_id"]), ([199, 250], 13, 264))
    b.empty()
    b.talk(*many[1:])
    rc, out, files, at = job()
    check("V8 the owner deleted it: given up, and counted", (rc, files, at, "1 left" in out), (0, [], 264, True))
    three = [note(300 + i, "v%d" % i) for i in range(5)]
    b.talk(*three, fail_download={"300": "unreached", "301": "unreached"})
    check("V8 two lost lines in a row end the downloads", (job()[2], b.said("downloads")), ([], [300, 301]))
    check("V8 and the next run starts with those not tried", (job()[2], b.said("downloads")[2:]),
          (["telegram-self-302.ogg", "telegram-self-303.ogg", "telegram-self-304.ogg"], [302, 303, 304, 300, 301]))
    b.empty()
    b.talk(*three)
    check("V8 then the two", job()[2:], (["telegram-self-300.ogg", "telegram-self-301.ogg"], 304))
    left_behind_cases(b)


def left_behind_cases(b: Box) -> None:
    """A note held on the Saved Messages road, and then a change after which no run here asks for it."""
    b.talk(note(310, "stuck"), fail_download={"310": "said"})
    check("V14 a note is held", (b.run("ideas", CLAUDE_UNATTENDED="1")[0], [h["id"] for h in json.loads(b.cursor.read_text())["held"]]), (2, [310]))
    left = "owed  1 voice note held here by the Saved Messages road that no run asks for"
    away = {"TELEGRAM_RIG_HOST": "beta"}

    def said(**env: str) -> tuple:
        rc, out, _ = b.run("check", **env)
        return rc, left in out, "each run asks again" in out
    check("V14 the road runs here: each run asks for it, and it is not left behind", said()[1:], (False, True))
    check("V14 the intake moved to another host: check here names it", said(**away), (0, True, False))
    b.chats("bot")
    check("V14 ideas.chats dropped: check names it, and is ready as before", said(), (0, True, False))
    check("V14 both changed: named once", b.run("check", **away)[1].count(left), 1)
    doc = json.loads(b.cursor.read_text())
    doc["held"][0]["at"] -= 30 * 86400
    b.cursor.write_text(json.dumps(doc))
    day = time.strftime("%Y-%m-%d", time.gmtime(doc["held"][0]["at"]))  # the tool runs with TZ=UTC here
    out = b.run("check")[1]
    check("V14 a month on it is still named, by its own date", (left in out, "the oldest of " + day in out), (True, True))
    b.cursor.write_text("{")
    torn = "owed  the Saved Messages road's state here, where a voice note may be held"
    check("V14 a torn state there is owed, never a failure, on either change",
          [(rc, torn in out) for rc, out, _ in (b.run("check"), b.run("check", **away))], [(0, True), (0, True)])
    b.cursor.write_text(json.dumps(dict(doc, held=[{"id": 310, "at": 1e300}])))
    rc, out, _ = b.run("check")
    check("V14 a held time that is no time is a torn state, not a traceback", (rc, torn in out), (0, True))
    b.cursor.write_text(json.dumps(doc))
    other = b.state / "ideas.json"
    other.write_text("{")
    out = b.run("check", **away)[1]
    check("V14 the bot road's torn state does not hide this road's note", (left in out, "owed  the bot road's state here" in out), (True, True))
    other.unlink()


def bot_road(b: Box) -> tuple:
    """The bot road on the stub: an update's maker, one unattended `ideas` run on some, the list held, the state and the clock's start."""
    now = int(time.time()) - 600

    def update(uid: int, mid: int, fid: str, sender: int = rig.OWNER, **more: object) -> dict:
        body = {"text": fid} if more.pop("typed", False) else {"voice": {
            "file_id": fid, "file_unique_id": "u", "duration": 5, "mime_type": "audio/ogg", "file_size": more.pop("size", 4)}}
        return {"update_id": uid, "message": {"message_id": mid, "date": now + mid, "chat": {"id": sender, "type": "private"},
                                              "from": {"id": sender, "is_bot": False, "first_name": "x"}, **body, **more}}

    def job(*updates: dict, **files: object) -> tuple:
        with rig.STUB.lock:
            rig.STUB.reset()
            rig.STUB.updates, rig.STUB.files = list(updates), files
        rc, out, err = b.run("ideas", CLAUDE_UNATTENDED="1")
        rig.seen_text.extend([out, err])
        return rc, out + err, b.files(), rig.STUB.dropped, [q["file_id"] for q in rig.STUB.of("GET file")]
    state = b.state / "ideas.json"

    def held() -> list:
        return [h["message"] for h in json.loads(state.read_text())["held"]]
    return update, job, held, state, now


def bot_cases(b: Box) -> None:
    b.chats("bot")
    b.empty()
    update, job, held, state, now = road = bot_road(b)
    batch = [update(1, 1, "mine"), update(2, 2, "theirs", rig.STRANGER), update(3, 3, "fwd", forward_origin={"type": "user"}),
             update(4, 4, "bots", via_bot={"id": 9}), update(5, 5, "huge", size=20 * 1024 * 1024 + 1)]
    rc, out, files, dropped, got = job(*batch, mine=b"abcd")
    check("V9 the bot road files the owner's own as audio, and fetches no other", (rc, files, dropped, got),
          (0, ["telegram-bot-1.ogg"], [1, 2, 3, 4, 5], ["mine"]))
    check("V9 its bytes, its time, its receipt", ((b.inbox / files[0]).read_bytes(), int((b.inbox / files[0]).stat().st_mtime),
          [q["message_id"] for q in rig.STUB.of("setMessageReaction")]), (b"abcd", now + 1, [1]))
    check("V9 the rest counted", [w in out for w in ("1 not the owner", "1 forward", "1 via a bot", "1 too big")], [True] * 4)
    b.empty()
    check("V9 a replay files nothing and fetches nothing", job(*batch, mine=b"abcd")[2::2], ([], []))
    batch = [update(10, 10, "before", typed=True), update(11, 11, "lost"), update(12, 12, "after", typed=True), update(13, 13, "last", caption="typed under it")]
    rc, out, files, dropped, got = job(*batch, lost=500, last=b"wxyz")
    check("V10 a failed download is held in the state and confirmed at Telegram; the later ideas file",
          (rc, "1 voice note held for the next run" in out, files, dropped, held()),
          (2, True, ["telegram-bot-10.md", "telegram-bot-12.md", "telegram-bot-13.md", "telegram-bot-13.ogg"], [10, 11, 12, 13], [11]))
    check("V10 check counts it", "owed  1 voice note no run could download yet" in b.run("check")[1], True)
    check("V10 words typed under one file beside it", (b.inbox / "telegram-bot-13.md").read_text(), "typed under it\n")
    check("V10 no receipt on the note not filed", [q["message_id"] for q in rig.STUB.of("setMessageReaction")], [10, 12, 13])
    b.empty()
    rc, out, files, dropped, got = job(lost=500)
    check("V10 still failing: asked for again, nothing filed and no receipt", (rc, files, got, rig.STUB.of("setMessageReaction")), (2, [], ["lost"], []))
    rc, out, files, _, got = job(batch[1], lost=500)
    check("V10 its update read again, by a run after one that did not confirm: one request, one place in the list", (rc, got, held()), (2, ["lost"], [11]))
    before = state.read_text()
    out = b.run("ideas", "--dry-run")[1]
    check("V10 a dry run names it and changes nothing", ("would file telegram-bot-11.ogg" in out, "1 would file" in out, state.read_text() == before), (True, True, True))
    cut = b.inbox / "telegram-bot-11.ogg"
    cut.write_bytes(b"efgh")  # a run cut between the note and its record
    out = b.run("ideas", "--dry-run")[1]
    check("V10 a dry run says a held note already written is recorded, not filed",
          ("would record telegram-bot-11.ogg" in out, "would file telegram" in out, "0 would file; left: 1 filed before" in out), (True, False, True))
    b.empty()
    rc, out, files, dropped, got = job(lost=b"efgh")
    check("V10 the next run files it once, at its message's time, with its receipt",
          (rc, files, got, held(), int((b.inbox / "telegram-bot-11.ogg").stat().st_mtime), [q["message_id"] for q in rig.STUB.of("setMessageReaction")]),
          (0, ["telegram-bot-11.ogg"], ["lost"], [], now + 11, [11]))
    b.empty()
    check("V10 and never again", job(lost=b"efgh")[2::2], ([], []))
    rc, _, files, _, _ = job(update(15, 15, "under", caption="qz typed words"), under=500)
    check("V10 words typed under a held note file at once, and are not in the state", (rc, files, "qz typed" in state.read_text()), (2, ["telegram-bot-15.md"], False))
    b.empty()
    check("V10 its audio follows alone", job(under=b"ijkl")[::2][:2], (0, ["telegram-bot-15.ogg"]))
    b.empty()
    rc, _, files, _, _ = job(update(100, 100, "stuck"), *[update(n, n, "idea %d" % n, typed=True) for n in range(101, 231)], stuck=500)
    first = len(files)
    rc, _, _ = b.run("ideas", CLAUDE_UNATTENDED="1")
    check("V10 130 ideas behind a note that keeps failing all file", (rc, first, len(b.files()), rig.STUB.updates, held()), (2, 99, 130, [], [100]))
    b.empty()
    job(stuck=b"mnop")
    b.empty()
    rig.STUB.cut = {"one", "two"}
    rc, out, files, _, got = job(update(240, 240, "one"), update(241, 241, "two"), update(242, 242, "three"), one=b"abcd", two=b"abcd", three=b"abcd")
    check("V10 two lost lines end a run's downloads, all three held", (rc, files, got, held()), (2, [], ["one", "two"], [242, 240, 241]))
    rc, out, files, _, got = job(one=b"abcd", two=b"abcd", three=b"abcd")
    check("V10 the next run starts with the one not tried", (rc, files, got[0], held()), (2, ["telegram-bot-242.ogg"], "three", [240, 241]))
    rig.STUB.cut = set()
    job(one=b"abcd", two=b"abcd")
    b.empty()
    unheard_cases(b, *road[:4])


def unheard_cases(b: Box, update: "callable", job: "callable", held: "callable", state: Path) -> None:
    """A note that never comes, one no run here asks for, and a state that does not read."""
    job(update(250, 250, "never"), never=500)
    doc = json.loads(state.read_text())
    doc["held"][0]["date"] -= 8 * 86400
    state.write_text(json.dumps(doc))
    rc, out, files, _, got = job(never=500)
    check("V10 one that never comes is asked for once more after 7 days, then given up aloud", (rc, "1 voice note given up" in out, got, held()), (2, True, ["never"], []))
    doc["held"][0].update(date=int(time.time()), bot=1)
    state.write_text(json.dumps(doc))
    rc, out, _, _, got = job(never=b"abcd")
    check("V10 another bot's note is not asked of this one", (rc, got, held()), (2, [], [250]))
    apart = "1 voice note held for another pairing, not asked for: record again, or pair back"
    check("V10 and the run says so, not that the next one takes it", (apart in out, "held for the next run" in out), (True, False))
    rc, out, _, _, got = job(update(251, 251, "ours"), ours=500)
    check("V10 beside one of this pairing's, each is counted for itself", (rc, got, apart in out, "1 voice note held for the next run (Telegram refused" in out),
          (2, ["ours"], True, True))
    state.write_text(json.dumps(doc))
    left = "owed  1 voice note held here that no run asks for"
    out = b.run("check")[1]
    check("V10 and check says no run asks for it, not that each does", (left in out, "each run asks again" in out), (True, False))
    check("V10 the dry run names it", "would not ask for telegram-bot-250.ogg" in b.run("ideas", "--dry-run")[1], True)
    doc["held"][0]["bot"] = rig.BOT_ID
    state.write_text(json.dumps(doc))
    b.chats("self")
    check("V10 Saved Messages chosen since: check names the note left behind", left in b.run("check")[1], True)
    b.chats("bot")
    away = {"TELEGRAM_RIG_HOST": "beta"}
    check("V10 the intake moved to another host: check here names it", left in b.run("check", **away)[1], True)
    doc["held"][0]["date"] -= 8 * 86400
    state.write_text(json.dumps(doc))
    check("V10 for 7 days, no longer", left in b.run("check", **away)[1], False)
    state.write_text("{")
    check("V10 a torn state there is said, never a failure of this host's", ("may be held" in b.run("check", **away)[1]), True)
    check("V10 the refusal of a torn state says what removing it costs", "is then not asked for again" in b.run("ideas")[2], True)
    state.write_text(json.dumps(dict(doc, held=[{"bot": 1}])))
    rc, out, _, _, _ = job()
    check("V10 a held list that does not read refuses", (rc, "held is not a list" in out), (2, True))
    state.write_text(json.dumps(dict(doc, held=[])))
    rc, out, files, dropped, _ = job(update(20, 20, "gone"), update(21, 21, "short", size=9), short=b"abcd")
    check("V10 a file Telegram does not know, and one cut short: both held", (rc, "2 voice notes held" in out, files, dropped),
          (2, True, [], [20, 21]))
    b.empty()
    state.write_text(json.dumps(dict(doc, held=[])))
    size = update(30, 30, "cut")
    del size["message"]["voice"]["file_size"]
    rig.STUB.cut = {"cut"}
    rc, out, files, dropped, _ = job(size, cut=b"abcd")
    rig.STUB.cut = set()
    check("V10 a file the connection cut, its size not told: held", (rc, "cut short" in out, files, dropped), (2, True, [], [30]))
    check("V10 the credential is in no output", any(rig.TK in t for t in rig.seen_text), False)


def source_cases(b: Box) -> None:
    import ast
    mod = rig.load_tool()
    tree = ast.parse(rig.TOOL.read_text(encoding="utf-8"))
    made = [n.func.attr for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
            and isinstance(n.func.value, ast.Attribute) and n.func.value.attr == "client"]
    before = {"connect", "disconnect", "get_me", "get_dialogs", "get_messages", "send_message", "send_code_request", "sign_in"}
    check("V11 exactly one new call, made in one place", ([m for m in made if m not in before]), ["download_media"])
    check("V11 and the suite admits no other", rig.ALLOWED_CALLS - before - {"session.get_input_entity"}, {"download_media"})
    names = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)} | {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    check("V11 no read receipt and no listened mark is named in the code", sorted(n for n in names if n.lower().startswith(
        ("readmessagecontents", "readhistory", "send_read_acknowledge", "mark_read"))), [])
    lib = Path(mod.voicelib.__file__).read_text(encoding="utf-8")
    check("V11 the library opens no connection", [w for w in ("import socket", "import urllib", "import http", "telethon") if w in lib], [])

    class Service:
        pass
    asked = []
    ad = object.__new__(mod.TelethonAdapter)
    ad.types, ad.run, ad.notes = SimpleNamespace(MessageService=Service, MessageMediaEmpty=Service,
                                                       MessageMediaWebPage=Service), (lambda x, **kw: x), {}
    ad.utils = SimpleNamespace(get_display_name=lambda s: "Mate")

    def message(mid: int, kind: str, ttl: object = None) -> SimpleNamespace:
        flags = {k: k == kind for k in ("photo", "voice", "video_note", "audio", "video", "sticker", "gif", "document", "contact",
                                        "geo", "poll", "game", "venue", "invoice", "dice", "web_preview")}
        return SimpleNamespace(id=mid, date=None, out=False, sender=None, message="", fwd_from=None, via_bot_id=None,
                               media=SimpleNamespace(ttl_seconds=ttl), file=SimpleNamespace(duration=3, size=4, mime_type="audio/ogg"), **flags)
    notes = [message(3, "photo"), message(2, "video_note", 2 ** 31 - 1), message(1, "voice")]
    ad.client = SimpleNamespace(get_messages=lambda *a, **kw: list(notes),
                                download_media=lambda m, file: asked.append((m.id, file)) or b"abcd")
    rows = ad.history("self", 3, None)["rows"]
    check("V12 the real adapter's row: length, size, kind, and a note to be heard once",
          [(r["id"], r["media"], r.get("voice")) for r in rows],
          [(1, "voice", {"secs": 3, "size": 4, "ext": ".ogg", "once": False}),
           (2, "video note", {"secs": 3, "size": 4, "ext": ".ogg", "once": True}), (3, "photo", None)])
    check("V12 its download is in memory, for a note of that history", (ad.download(1), asked), (b"abcd", [(1, bytes)]))
    waits = []
    ad.run = lambda x, budget=0, **kw: waits.append(budget) or x
    ad.notes[1].file.size = 20 * 1024 * 1024
    ad.download(1)
    check("V12 a big note gets the time a slow line needs", waits, [640.0])
    ad.run = lambda x, **kw: x
    try:
        ad.download(3)
        got = "fetched"
    except KeyError:
        got = "refused"
    check("V12 and for nothing else", got, "refused")


def ogg(packets: int) -> bytes:
    """A mono Ogg Opus file of that many 20 ms packets of silence, by hand: no tool of a plain macOS writes one."""
    def page(kind: int, granule: int, seq: int, body: list) -> bytes:
        whole = struct.pack("<4sBBqIII", b"OggS", 0, kind, granule, 1, seq, 0) + bytes([len(body)] + [len(p) for p in body]) + b"".join(body)
        reg = 0
        for byte in whole:
            reg ^= byte << 24
            for _ in range(8):
                reg = (reg << 1 ^ (0x04C11DB7 if reg & 0x80000000 else 0)) & 0xFFFFFFFF
        return whole[:22] + struct.pack("<I", reg) + whole[26:]
    out = page(2, 0, 0, [struct.pack("<8sBBHIhB", b"OpusHead", 1, 1, 312, 48000, 0, 0)])
    out += page(0, 0, 1, [struct.pack("<8sI4sI", b"OpusTags", 4, b"made", 0)])
    for at in range(0, packets, 250):
        n = min(250, packets - at)
        out += page(4 if at + n == packets else 0, 960 * (at + n), 2 + at // 250, [b"\xf8\xff\xfe"] * n)
    return out


def real_cases(b: Box) -> None:
    if sys.platform != "darwin" or "Oggf" not in subprocess.run(["/usr/bin/afconvert", "-hf"], capture_output=True, text=True).stderr:
        print("skip  V13 macOS's own afconvert reading Ogg: not on this machine")
        return
    mod = rig.load_tool()
    check("V13 macOS's own list of formats is read, whatever it exits",
          "Oggf" in (mod.voicelib.output_of(["/usr/bin/afconvert", "-hf"], 60, both=True)[0] or ""), True)
    code = """import sys; sys.path.insert(0, sys.argv[1]); import voicelib; from pathlib import Path
with voicelib.voice_folder(Path(sys.argv[2])) as d: print(voicelib.transcribe(d, Path(sys.argv[3]).read_bytes(), sys.argv[4])[1])"""
    tone = b.T / "tone.wav"
    with wave.open(str(tone), "wb") as w:
        w.setnchannels(2), w.setsampwidth(2), w.setframerate(48000)
        w.writeframes(array.array("h", [int(9000 * math.sin(i / 20)) for i in range(96000)]).tobytes())
    (b.T / "quiet.ogg").write_bytes(ogg(100))
    (b.T / "long.ogg").write_bytes(ogg(50 * 60 * 16))
    env = {**os.environ, "WHISPER_BIN": "/usr/bin/false"}  # reached only by a note with sound in it
    for name, ext, why in (("quiet.ogg", ".ogg", "no speech in it"), ("long.ogg", ".ogg", "longer than 15 minutes"),
                           ("tone.wav", ".wav", "false failed (exit 1)")):
        r = subprocess.run([sys.executable, "-c", code, str(rig.TOOL.parent.parent / "lib"), str(b.T / "v"), str(b.T / name), ext],
                           capture_output=True, text=True, env=env, timeout=200)
        check("V13 macOS's own afconvert on %s" % name, (r.stdout.strip(), r.stderr), (why, ""))


GROUPS = {"read": read_cases, "caps": cap_cases, "failures": failure_cases, "cleanup": cleanup_cases, "gates": gate_cases,
          "saved": saved_cases, "bot": bot_cases, "source": source_cases, "real": real_cases}


def main() -> int:
    """Every group at the same time, each a process with a stub and a host of its own; or the one named."""
    if len(sys.argv) < 2:
        runs = {g: subprocess.Popen([sys.executable, __file__, g], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
                for g in GROUPS}
        bad = 0
        for p in runs.values():
            print(p.communicate()[0], end="")
            bad += p.returncode != 0
        return 1 if bad else 0
    server = ThreadingHTTPServer(("127.0.0.1", 0), rig.Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    T = Path(tempfile.mkdtemp(prefix="telegram-voice-")).resolve()
    try:
        GROUPS[sys.argv[1]](Box(T, "http://127.0.0.1:%d" % server.server_address[1]))
    finally:
        server.shutdown()
        shutil.rmtree(T, ignore_errors=True)
    print("%s: %d passed, %d failed" % (sys.argv[1], rig.passed, rig.failed))
    return 1 if rig.failed else 0


if __name__ == "__main__":
    sys.exit(main())
