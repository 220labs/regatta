"""Telegram's list onto the shared book and back (`comms migrate --rig telegram`), through the CLI on scratch configs."""
from __future__ import annotations

import fcntl
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Callable
from unittest import mock

import comms as suite

ACCT = {"id": "telegram", "rig": "telegram", "scopes": ["public"], "read": "listed"}
MAIL = {"id": "me", "rig": "gmail", "address": suite.em("me", "example.invalid"), "scopes": ["public"], "x-kept": {"b": 1, "a": 2}}
PERSON = {"name": "Sam Example", "scopes": ["public"], "send": "confirm", "handles": {"whatsapp": "Sam Example"}}
BOOK, LEGACY = {"v": 1, "source": "book"}, {"v": 1, "source": "legacy"}
RIG = ["migrate", "--rig", "telegram"]
STOPS = "chats, read and send --to"
LOST = "owed  telegram: it was on the book, which holds no record of it now: every verb that sends or reads refuses"


class Host:
    """A host of its own with a confidential scope: its config, state, book and the rig's own files."""

    def __init__(self, box: Path) -> None:
        self.box, self.cfg, self.sealed = box, box / "config", box / "sealed"
        for d in ("config/comms", "config/telegram-rig", "config/imessage-rig", "config/wharf", "state", "open"):
            (box / d).mkdir(parents=True, mode=0o700)
        suite.init_repo(self.sealed)
        (self.cfg / "wharf/repos.json").write_text(json.dumps(
            {"repos": {}, "scopes": {"qz-sealed": {"repos": [str(self.sealed)], "confidential": True}}}))
        (self.cfg / "telegram-rig/bot.json").write_text('{"owner": 5}')
        (self.cfg / "imessage-rig/config.json").write_text("{torn")
        self.book, self.memory = self.cfg / "comms/book.json", self.cfg / "comms/on-book.json"
        self.env = {"REGATTA_CONFIG": str(self.cfg), "REGATTA_STATE": str(box / "state")}

    def put(self, *accounts: object, **top: object) -> None:
        self.book.write_text(json.dumps({"v": 1, "accounts": list(accounts), "contacts": [PERSON], **top}))

    def read(self) -> dict[str, Any]:
        return json.loads(self.book.read_text())

    def files(self) -> dict[str, bytes]:
        return {str(p.relative_to(self.box)): p.read_bytes() for d in ("config", "state") for p in (self.box / d).rglob("*")
                if p.is_file() and p.suffix != ".lock"}

    def tear_scope(self, *, mend: bool = False) -> None:
        """The confidential scope's own book, made so it does not read; or gone again."""
        own = self.sealed / ".regatta/comms.json"
        own.parent.mkdir(mode=0o700, exist_ok=True)
        own.write_text("{torn")
        if mend:
            own.unlink()

    def typed(self, *flags: str, cwd: Path | None = None) -> tuple[int, str]:
        """At the owner's terminal."""
        rc, out, _ = suite._run_pty_cli([*RIG, *flags], cwd or self.box / "open", self.env, [])
        return rc, out.replace("\r", "")

    def session(self, *flags: str, cwd: Path | None = None, args: list[str] | None = None) -> tuple[int, str]:
        rc, out, err = suite.run_cli([*(args or RIG), *flags], cwd or self.box / "open", {**self.env, "CLAUDE_CODE_SESSION_ATTENDED": "1"})
        return rc, out + err

    def token(self, *flags: str) -> str:
        found = re.search(r"^plan  ([a-z]{16})$", self.typed(*flags, "--check")[1], re.M)
        return found.group(1) if found else "none"

    def switch(self, *flags: str) -> tuple[int, str]:
        return self.typed(*flags, "--apply", "--plan", self.token(*flags))

    def seen(self) -> list[str]:
        return json.loads(self.memory.read_text()).get("telegram", []) if self.memory.exists() else []


def there_and_back(h: Host) -> None:
    other = {"imessage": {"v": 9, "source": ["torn"]}}
    h.put(MAIL, switched=other, later="kept")
    before, start = h.files(), h.read()
    rc, out = h.typed("--check")
    suite.check("T1 the preview: owed, the verbs that stop, the cap and the account",
                (rc, "stops: %s, on every host that shares this book" % STOPS in out, "cap: 10 unattended send --self a day" in out,
                 "adds `telegram`, public" in out, "--rollback --check" in out), (1, True, True, True, True))
    rc, out = h.session("--check")
    suite.check("T1 a session sees the same but the token", (rc, STOPS in out, "plan  " in out, "owner's terminal" in out), (1, True, False, True))
    suite.check("T1 a preview writes nothing", h.files(), before)
    token = h.token()
    for name, got in (("a session", h.session("--apply", "--plan", token)), ("no token", h.typed("--apply")),
                      ("another token", h.typed("--apply", "--plan", "b" * 16)), ("a check with a token", h.typed("--check", "--plan", token)),
                      ("a rollback's token", h.typed("--rollback", "--apply", "--plan", token)),
                      ("no rig", h.session("--check", "--rollback", args=["migrate"]))):
        suite.check("T2 apply, %s: nothing written" % name, (got[0], h.read()), (0 if "rollback's" in name else 2, start))
    h.put({**MAIL, "cap": 3}, switched=other, later="kept")
    suite.check("T2 the book moved since: refused", (h.typed("--apply", "--plan", token)[0], "telegram" in h.read()["switched"]), (2, False))
    h.put(MAIL, switched=other, later="kept")
    h.tear_scope()
    suite.check("T2 what the preview said moved since, the book not: refused",
                (h.typed("--apply", "--plan", token)[0], h.read()), (2, start))
    h.tear_scope(mend=True)
    rc, out = h.typed("--apply", "--plan", token)
    now = h.read()
    suite.check("T3 applied, and this host remembers", (rc, "ok    telegram: on the book" in out, h.seen()), (0, True, ["public"]))
    suite.check("T3 only the account and the record are new", now,
                {**start, "accounts": [MAIL, ACCT], "switched": {**other, "telegram": BOOK}})
    left = {k: v for k, v in h.files().items() if "comms/" not in k}
    suite.check("T3 the rigs' own files stay", left, {k: v for k, v in before.items() if "comms/" not in k})
    suite.check("T3 the book is 0600", h.book.stat().st_mode & 0o777, 0o600)
    held = h.files()
    suite.check("T4 again: nothing to do", (h.typed("--check"), h.typed("--apply", "--plan", token)[0], h.files()),
                ((0, "ok    telegram: on the book\n"), 0, held))
    rc, out = h.typed("--rollback", "--check")
    suite.check("T5 the way back is previewed", (rc, "opens: %s, on every host" % STOPS in out, h.files()), (1, True, held))
    suite.check("T5 the switch's token does not take it back", (h.typed("--rollback", "--apply", "--plan", token)[0], h.files()), (2, held))
    suite.check("T5 moved back, and forgotten", (h.switch("--rollback")[0], h.seen()), (0, []))
    suite.check("T5 the record alone changed", h.read(), {**now, "switched": {**other, "telegram": LEGACY}})
    suite.check("T5 back already: nothing to do", h.typed("--rollback", "--check"), (0, "ok    telegram: on its old list\n"))
    suite.check("T6 and there again", (h.switch()[0], h.read(), h.seen()), (0, now, ["public"]))


def accounts(h: Host) -> None:
    h.put({**ACCT, "id": "bot-a", "cap": 4, "note": "mine"})
    rc, out = h.typed("--check")
    suite.check("T7 a standing account keeps its name and cap", (rc, "cap: 4 unattended" in out, "`bot-a` stands" in out), (1, True, True))
    suite.check("T7 and is left as it is", (h.switch()[0], h.read()["accounts"]), (0, [{**ACCT, "id": "bot-a", "cap": 4, "note": "mine"}]))
    h.put(switched={"telegram": BOOK})
    suite.check("T7 on the book with no account: apply adds it", (h.switch()[0], h.read()["accounts"], h.read()["switched"]),
                (0, [ACCT], {"telegram": BOOK}))
    h.memory.unlink()
    for name, rows in (("two", (ACCT, {**ACCT, "id": "bot-a"})), ("a closed one", ({**ACCT, "id": "No Such Id"},)),
                       ("one nearly named", ({**ACCT, "rig": "Telegram "},)), ("one of an open scope", ({**ACCT, "scopes": ["hearth"]},)),
                       ("its id on another rig", ({**MAIL, "id": "telegram"},)),
                       ("its id on a closed row", ({"id": "telegram", "rig": "gmail", "scopes": ["public"]},))):
        h.put(*rows)
        held = h.files()
        rc, out = h.typed("--check")
        suite.check("T8 accounts, %s: a FAIL and no plan" % name, (rc, out.startswith("FAIL  telegram: "), "plan  " in out), (1, True, False))
        suite.check("T8 accounts, %s: an apply writes nothing" % name,
                    (h.typed("--apply", "--plan", "b" * 16)[0], h.files()), (1, held))


def faults(h: Host) -> None:
    h.put(switched={"telegram": {"v": 2, "source": "book"}})
    for flags in (("--check",), ("--rollback", "--check")):
        suite.check("T9 a record this comms does not read: %s fails" % flags[0], (h.typed(*flags)[0], h.typed(*flags)[1][:16]), (1, "FAIL  telegram: "))
    h.put()
    h.memory.write_text("{torn")
    h.memory.chmod(0o600)
    suite.check("T9 a memory that does not read: no plan", (h.typed("--check")[0], "on-book.json does not read" in h.typed("--check")[1]), (1, True))
    h.put(ACCT, switched={"telegram": BOOK})
    suite.check("T9 and the way back is open", (h.switch("--rollback")[0], h.read()["switched"]), (0, {"telegram": LEGACY}))
    rc, out = h.typed("--check")
    suite.check("T9 but not there again", (rc, "on-book.json does not read" in out, "plan  " in out), (1, True, False))
    h.memory.unlink()
    lock = h.cfg / "comms/.on-book.lock"
    lock.unlink(missing_ok=True)
    lock.mkdir()
    for record in (LEGACY, BOOK):  # before a switch, and once another host has made it
        h.put(ACCT, switched={"telegram": record})
        rc, out = h.typed("--check")
        suite.check("T9 a memory that cannot be written, record %s: no plan, and why" % record["source"],
                    (rc, "on-book.json cannot be written" in out, "plan  " in out), (1, True, False))
    lock.rmdir()
    h.put()
    h.switch()
    h.book.unlink()
    rc, out = h.typed("--check")
    suite.check("T10 the book lost: the preview says so, and that a new one holds this alone",
                (rc, LOST in out, "restoring the book file is the other way out" in out, "no shared book on this host" in out),
                (1, True, True, True))
    suite.check("T10 and so does a plain migrate", LOST in h.session("--check", args=["migrate"])[1], True)
    suite.check("T10 nothing to take back", h.typed("--rollback", "--check")[0], 1)
    suite.check("T10 applied again on a new book", (h.switch()[0], h.read()),
                (0, {"v": 1, "accounts": [ACCT], "contacts": [], "switched": {"telegram": BOOK}}))
    h.book.write_text("{torn")
    suite.check("T10 a torn book refuses", (h.typed("--check")[0], h.typed("--rollback", "--check")[0]), (2, 2))
    h.put()
    h.memory.unlink()
    inside = h.typed("--check", cwd=h.sealed)
    suite.check("T11 inside a confidential scope: refused, unnamed", (inside[0], "qz-sealed" in inside[1]), (2, False))
    h.tear_scope()
    rc, out = h.typed("--check")
    suite.check("T11 a scope's torn book is said and holds nothing",
                (rc, "1 confidential scope book(s) do not read" in out, "qz-sealed" in out, h.switch()[0]), (1, True, False, 0))


def between(h: Host) -> None:
    """What another caller does between two reads of this one, each read held at this host's memory lock or patched in."""
    h.put()
    token = h.token()
    h.memory.with_name(".on-book.lock").touch(mode=0o600)
    done: list[tuple[int, str]] = []
    run = threading.Thread(target=lambda: done.append(h.typed("--apply", "--plan", token)))
    with open(h.memory.with_name(".on-book.lock"), "r+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        run.start()
        end = time.monotonic() + 60
        while "switched" not in h.book.read_text() and time.monotonic() < end:
            time.sleep(0.05)
        h.book.write_text("{torn")
    run.join()
    suite.check("T14 torn after the write: a failure that says it was written, no refusal",
                (done[0][0], "FAIL  telegram: the book was written, and does not read back" in done[0][1], "refused" in done[0][1]),
                (1, True, False))
    h.put()
    h.memory.unlink(missing_ok=True)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
    import commslib as c  # noqa: E402 — from here on, with this suite's own config
    import comms_telegram  # noqa: E402
    real, calls = c.comms_switch._read_memory, []

    def switched_meanwhile(cfg: Path) -> dict[str, list[str]]:
        if not calls:
            h.switch()
        calls.append(1)
        return real(cfg)
    caller = c.Caller("open:", attended=True, reg={})
    with mock.patch.dict(os.environ, h.env), mock.patch.object(c.comms_switch, "_read_memory", switched_meanwhile):
        suite.check("T14 a switch between the two reads is no lost book", comms_telegram.preview(caller), (["ok    telegram: on the book"], 0))


def linked(h: Host) -> None:
    """The shared book as the overlay hands it: a link, here into a stand-in drive."""
    drive = h.box / "drive"
    drive.mkdir()
    h.put(MAIL)
    h.book.rename(drive / "book.json")
    h.book.symlink_to(drive / "book.json")
    h.env["REGATTA_DRIVE_ROOTS"] = str(drive)
    suite.check("T12 a book in a drive: the preview warns of the job", "link into a cloud drive" in h.typed("--check")[1], True)
    suite.check("T12 the target is written, the link stays", (h.switch()[0], h.book.is_symlink(), h.read()["switched"]), (0, True, {"telegram": BOOK}))
    suite.check("T12 the way back warns of it too", "link into a cloud drive" in h.typed("--rollback", "--check")[1], True)
    far = h.box / "far"
    h.switch("--rollback")
    (h.cfg / "comms").rename(far)
    (h.cfg / "comms").symlink_to(far)
    held = h.read()
    suite.check("T12 a comms folder that is a link: refused before a write",
                (h.typed("--check")[0], h.typed("--apply", "--plan", "b" * 16)[0], h.read()), (1, 1, held))


def plain(h: Host) -> None:
    """`comms migrate` without --rig: it says where the list is, and moves it never."""
    (h.cfg / "imessage-rig/config.json").unlink()
    h.put(MAIL)
    def said() -> tuple[int, list[str]]:
        rc, out = h.session("--check", args=["migrate"])
        return rc, [x for x in out.splitlines() if "telegram" in x]
    suite.check("T13 owed, and named", said(), (1, ["owed  telegram: on its old list, where it may stay: comms migrate --rig telegram --check"]))
    before = h.read()
    rc, out, _ = suite._run_pty_cli(["migrate", "--apply"], h.box / "open", h.env, [])
    suite.check("T13 a plain apply moves nothing of it", (rc, "owed  telegram" in out, h.read()), (0, True, before))
    (h.cfg / "comms").rename(h.box / "far")
    (h.cfg / "comms").symlink_to(h.box / "far")
    rc, out, _ = suite._run_pty_cli(["migrate", "--apply"], h.box / "open", h.env, [])
    suite.check("T13 what only a switch would meet is owed, and fails no apply",
                (rc, "owed  telegram: on its old list, where it may stay; a switch would first need: " in out, "FAIL" in out), (0, True, False))
    (h.cfg / "comms").unlink()
    (h.box / "far").rename(h.cfg / "comms")
    h.switch()
    suite.check("T13 on the book", said(), (0, ["ok    telegram: on the book"]))
    h.switch("--rollback")
    (h.cfg / "telegram-rig/bot.json").unlink()
    suite.check("T13 with no Telegram here nothing is owed", said(), (0, ["ok    telegram: nothing to move"]))
    h.put(MAIL, ACCT, {**ACCT, "id": "bot-a"})
    suite.check("T13 nor is what only a switch would meet a failure", said(), (0, ["ok    telegram: nothing to move"]))
    h.put(MAIL)
    (h.cfg / "telegram-rig/api.json").write_text("{}")
    suite.check("T13 the owner's own account alone is Telegram here", said()[0], 1)
    if os.geteuid():  # root reads it all the same
        (h.cfg / "telegram-rig").chmod(0)
        shut = said()
        (h.cfg / "telegram-rig").chmod(0o700)
        suite.check("T13 a folder that cannot be asked is not an absent one",
                    (shut[0], shut[1][0].startswith("FAIL  telegram: telegram-rig's own files")), (1, True))
    (h.cfg / "telegram-rig/api.json").unlink()
    h.put(MAIL, switched={"telegram": BOOK})
    suite.check("T13 nor is a list on the book another host's, where no Telegram is", said(), (0, ["ok    telegram: nothing to move"]))


GROUPS: dict[str, Callable[[Host], None]] = {f.__name__: f for f in (there_and_back, accounts, faults, between, linked, plain)}


def one_group(root: Path, name: str) -> int:
    suite.own_config.own(root, "modules/comms/tests/check.sh")
    os.environ["WHATSAPP_RIG_WHATSAPP_DIR"] = str(root / "no-store")
    GROUPS[name](Host(root / ("telegram-" + name)))
    print("telegram_switch %s: %d passed, %d failed" % (name, suite.passed, suite.failed))
    return int(bool(suite.failed or not suite.passed))


def every_group(root: Path) -> int:
    """Each on a host of its own, at the same time."""
    runs = [subprocess.Popen([sys.executable, __file__, str(root), name], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            for name in GROUPS]
    bad = 0
    for run in runs:
        sys.stdout.write(run.communicate()[0])
        bad |= run.returncode != 0
    return int(bad)


def main(argv: list[str]) -> int:
    if len(argv) > 1:
        return one_group(Path(argv[0]), argv[1])
    if argv:
        return every_group(Path(argv[0]))
    with tempfile.TemporaryDirectory(prefix="comms-telegram-") as made:
        suite._prepare_standalone_env(Path(made).resolve())
        return every_group(Path(made).resolve())


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
