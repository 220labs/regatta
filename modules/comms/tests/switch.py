"""The switch record and this host's memory of it, on scratch configs and checkouts; no live reads."""
from __future__ import annotations

import hashlib
import json
import multiprocessing
import os
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Callable
from unittest.mock import patch

import comms as suite

REC = {"book": {"v": 1, "source": "book", "applied": {"group:abcdef123456": 2}}, "legacy": {"v": 1, "source": "legacy"}}
OTHER: tuple[object, ...] = (
    None, "book", {}, {"v": 2, "source": "book"}, {"v": True, "source": "book"}, {"v": 1}, {"v": 1, "source": ["book"]},
    {"v": 1, "source": "Book"}, {"v": 1, "source": "book", "applied": []}, {"v": 1, "source": "book", "applied": {"k": 0}},
    {"v": 1, "source": "legacy", "applied": {"k": True}},
)
SCOPE = "sealed"


def remember(cfg: str, reg: dict[str, Any], rig: str, unit: str) -> None:
    import commslib as c
    os._exit(0 if c.rig_source(rig, unit, reg=reg, config_dir=cfg).answer == "book" else 3)


class Unit:
    """One rig's list on a host of its own: its config dir, its scope's checkout and its book file."""

    def __init__(self, c: Any, box: Path, rig: str, name: str) -> None:
        self.c, self.rig, self.name = c, rig, name
        self.cfg = box / "config"
        self.anchor = box / "anchor"
        for d in (self.cfg / "comms", self.anchor / ".regatta"):
            d.mkdir(parents=True, mode=0o700)
        self.reg = {"repos": {}, "scopes": {SCOPE: {"repos": [str(self.anchor)], "confidential": True}}}
        self.book = self.cfg / "comms/book.json" if name == "public" else self.anchor / ".regatta/comms.json"
        self.memory = self.cfg / "comms/on-book.json"

    def put(self, rec: object = None, *, switched: object = None) -> None:
        data: dict[str, Any] = {"v": 1, "accounts": [], "contacts": []}
        if self.name != "public":
            data["scope"] = SCOPE
        data["switched"] = switched if switched is not None else {self.rig: rec}
        self.raw(json.dumps(data))

    def raw(self, text: str) -> None:
        self.book.write_text(text, encoding="utf-8")
        self.book.chmod(0o600)

    def ask(self, **kw: Any) -> Any:
        return self.c.rig_source(self.rig, self.name, **{"reg": self.reg, "config_dir": self.cfg, **kw})

    def seen(self) -> bool:
        if not self.memory.exists():
            return False
        return self.c.comms_switch.memory_key(self.name) in json.loads(self.memory.read_text()).get(self.rig, [])

    def files(self) -> list[str]:
        return sorted(p.name for p in (self.cfg / "comms").iterdir())


def table(new: Callable[[], Unit], label: str) -> None:
    """Every row of the switch table, on a host that never saw the list on the book and on one that did."""
    apart: list[object] = []

    def ask(u: Unit) -> Any:
        """The answer, after a preview's: that one says the same (`lost` where a seen list has no record) and writes nothing."""
        kept = u.memory.read_bytes() if u.memory.exists() else None
        peek = u.ask(peek=True)
        wrote = kept != (u.memory.read_bytes() if u.memory.exists() else None)
        got = u.ask()
        lost = got.answer == "refuse" and (got.why or "").endswith("the book holds no record of it")
        if wrote or tuple(peek) != ("lost" if lost else got.answer, got.why):
            apart.append((peek, got, wrote))
        return got

    def no_file(u: Unit) -> None:
        u.book.unlink(missing_ok=True)

    def no_folder(u: Unit) -> None:
        no_file(u)
        if u.name != "public":  # the public one holds the memory too
            u.book.parent.rmdir()

    def dangling(u: Unit) -> None:
        no_file(u)
        u.book.symlink_to(u.cfg / "gone.json")

    def folder(u: Unit) -> None:
        no_file(u)
        u.book.mkdir()

    unread: dict[str, Callable[[Unit], None]] = {
        "torn": lambda u: u.raw("{"), "a wrong header": lambda u: u.raw('{"v": 2}'), "null": lambda u: u.raw("null"),
        "a dangling link": dangling, "a folder in its place": folder}
    rows: list[tuple[str, Callable[[Unit], None], bool]] = [
        ("no file", no_file, False), ("no folder", no_folder, False),
        ("no record", lambda u: u.put(switched={}), False),
        ("another rig's record", lambda u: u.put(switched={"whatsapp": REC["book"]}), False)]
    rows += [(what, act, True) for what, act in unread.items()]
    for what, act, owed in rows:
        u = new()
        act(u)
        got = ask(u)
        suite.check("%s: %s, never seen: old" % (label, what), (got.answer, got.why is not None), ("old", owed))
        suite.check("%s: %s, never seen: nothing written" % (label, what), [f for f in u.files() if "on-book" in f], [])
        u = new()
        u.put(REC["book"])
        ask(u)
        act(u)
        got = ask(u)
        suite.check("%s: %s, seen: refuse, still remembered" % (label, what),
                    (got.answer, bool(got.why), u.seen()), ("refuse", True, True))
    u = new()
    u.put(REC["legacy"])
    suite.check("%s: legacy, never seen: old, nothing written" % label, (tuple(ask(u)), u.memory.exists()),
                (("old", None), False))
    u.put(REC["book"])
    suite.check("%s: book: the memory is written" % label, (tuple(ask(u)), u.seen()), (("book", None), True))
    suite.check("%s: the memory is 0600" % label, u.memory.stat().st_mode & 0o777, 0o600)
    stamp = u.memory.stat().st_ino
    suite.check("%s: book again: no second write" % label, (ask(u).answer, u.memory.stat().st_ino), ("book", stamp))
    for rec in OTHER:
        u.put(rec)
        got = ask(u)
        suite.check("%s: record %s: refuse, seen" % (label, json.dumps(rec)), (got.answer, bool(got.why)), ("refuse", True))
    u.put(switched=[])
    suite.check("%s: a switched that is no object: refuse" % label, ask(u).answer, "refuse")
    u.put(REC["legacy"])
    suite.check("%s: legacy, seen: old, memory cleared" % label, (tuple(ask(u)), u.seen()), (("old", None), False))
    fresh = new()
    for rec in OTHER:
        fresh.put(rec)
        suite.check("%s: record %s: refuse, never seen" % (label, json.dumps(rec)), ask(fresh).answer, "refuse")
    suite.check("%s: another record writes nothing" % label, fresh.memory.exists(), False)
    suite.check("%s: a preview's look agrees on every row, and writes nothing" % label, apart, [])


def memory_faults(new: Callable[[], Unit], label: str) -> None:
    u = new()
    u.put(REC["book"])
    with patch.object(u.c.comms_state.os, "replace", side_effect=OSError(28, "No space left on device")):
        got = u.ask()
    suite.check("%s: a memory that cannot be written: refuse" % label, (got.answer, u.seen()), ("refuse", False))
    u.memory.symlink_to(u.cfg / "elsewhere")
    suite.check("%s: a linked memory: refuse" % label, u.ask().answer, "refuse")
    u.memory.unlink()
    for text in ("{", "[]", '{"v": 2}', '{"v": 1, "%s": "public"}' % u.rig, '{"v": 1, "%s": [1]}' % u.rig):
        u.memory.write_text(text)
        got = {}
        for what, act in (("book", lambda: u.put(REC["book"])), ("none", lambda: u.put(switched={})),
                          ("legacy", lambda: u.put(REC["legacy"]))):
            act()
            got[what] = u.ask().answer
        suite.check("%s: memory %s: only legacy answers old" % (label, text), got,
                    {"book": "refuse", "none": "refuse", "legacy": "old"})
        suite.check("%s: memory %s: left as it was" % (label, text), u.memory.read_text(), text)
    u.memory.write_text('{"v": 1, "later": ["public"], "%s": ["0123456789abcdef"]}' % u.rig)
    u.memory.chmod(0o644)
    u.put(REC["book"])
    suite.check("%s: another unit's row and a later rig's stay" % label,
                (u.ask().answer, u.seen(), "0123456789abcdef" in u.memory.read_text(), "later" in u.memory.read_text(),
                 u.memory.stat().st_mode & 0o777), ("book", True, True, True, 0o600))


def moved_records(new: Callable[[], Unit], label: str) -> None:
    """The record is read again under the lock; what either read saw counts."""
    for what, later, want in (
            ("torn", (None, "torn"), ("refuse", True)), ("gone", (None, None), ("refuse", True)),
            ("without a record", ({"v": 1}, None), ("refuse", True)), ("legacy", "legacy", ("old", False))):
        u = new()
        second = ({"switched": {u.rig: REC["legacy"]}}, None) if later == "legacy" else later
        reads = iter([({"switched": {u.rig: REC["book"]}}, None), second])
        got = u.c.comms_switch.source(u.cfg, u.rig, u.name, lambda reads=reads: next(reads))
        suite.check("%s: book, then %s under the lock" % (label, what), (got.answer, u.seen()), want)
    u = new()
    u.put(REC["book"])
    u.ask()
    u.put(REC["legacy"])
    write = u.c.comms_state.write_atomic_0600

    def back_on_the_book(*a: Any, **kw: Any) -> None:
        u.put(REC["book"])
        write(*a, **kw)

    with patch.object(u.c.comms_state, "write_atomic_0600", back_on_the_book):
        got = u.ask()
    suite.check("%s: applied again while the row is cleared: the book, still remembered" % label, (got.answer, u.seen()),
                ("book", True))
    reads = iter([({"switched": {u.rig: REC["legacy"]}}, None)] * 2 + [(None, "torn")])
    got = u.c.comms_switch.source(u.cfg, u.rig, u.name, lambda: next(reads))
    suite.check("%s: torn while the row is cleared: refuse, still remembered" % label, (got.answer, u.seen()), ("refuse", True))
    reads = iter([({"switched": {u.rig: REC[k]}}, None) for k in ("legacy", "book")])
    memory = [json.loads(u.memory.read_text()), u.c.Refused("comms/on-book.json does not read")]
    with patch.object(u.c.comms_switch, "_read_memory", side_effect=memory):
        got = u.c.comms_switch.source(u.cfg, u.rig, u.name, lambda: next(reads))
    suite.check("%s: legacy, then book under the lock and a torn memory: refuse" % label, tuple(got),
                ("refuse", "comms/on-book.json does not read"))
    for what, first in (("no record", ({}, None)), ("a torn file", (None, "torn"))):
        for later, want in (("book", ("book", None, True)), ("legacy", ("old", None, False))):
            u.put(REC["book"])
            u.ask()
            reads = iter([first] + [({"switched": {u.rig: REC[later]}}, None)] * 3)
            got = u.c.comms_switch.source(u.cfg, u.rig, u.name, lambda reads=reads: next(reads))
            suite.check("%s: %s, then %s once the memory holds it: %s" % (label, what, later, want[0]),
                        (*got, u.seen()), want)
    u.put(REC["book"])
    u.ask()
    u.put(REC["legacy"])
    with patch.object(u.c.comms_state.os, "replace", side_effect=OSError(28, "No space left on device")):
        got = u.ask()
    suite.check("%s: legacy whose row cannot be cleared: old, with why" % label, (got.answer, bool(got.why), u.seen()),
                ("old", True, True))


def lost_folder(new: Callable[[], Unit], label: str) -> None:
    """The folder that holds the memory is gone from under it: it may hold any list."""
    acts: list[tuple[str, Callable[[Path], object]]] = [
        ("a dangling link", lambda p: p.symlink_to(p.with_name("gone"))), ("a file", lambda p: p.write_text(""))]
    for what, act in acts:
        u = new()
        u.put(REC["book"])
        u.ask()
        u.put(switched={})
        folder = u.cfg / "comms"
        folder.rename(u.cfg / "moved")
        act(folder)
        got = u.ask()
        suite.check("%s: the config's comms folder is %s: refuse" % (label, what), (got.answer, bool(got.why)), ("refuse", True))


def scope_cases(new: Callable[[], Unit]) -> None:
    u = new()
    u.put(REC["book"])
    u.ask()
    suite.check("scope: the memory names no scope", SCOPE in u.memory.read_text(), False)
    with patch.object(u.c.common, "read_registry", return_value=(None, True)):
        suite.check("scope: a torn registry, seen: refuse", u.ask(reg=None).answer, "refuse")
    suite.check("scope: a torn registry, never seen: old, with why", [f(new().ask(reg=None, torn_reg=True)) for f in (lambda s: s.answer, lambda s: bool(s.why))], ["old", True])
    other = {"repos": [str(u.anchor)], "confidential": True}
    shared = {"repos": {}, "scopes": {**u.reg["scopes"], "second": other}}
    suite.check("scope: a checkout two scopes share: its own record still says", u.ask(reg=shared).answer, "book")
    got = u.c.rig_source("imessage", "second", reg=shared, config_dir=u.cfg)
    suite.check("scope: and the other scope's name is not on it", (got.answer, bool(got.why)), ("old", True))
    v = new()
    v.put(REC["book"])
    v.ask()
    looks = [v.c._ScopeFile(None), *[v.c._ScopeFile(v.anchor)] * 2]
    with patch.object(v.c, "_read_scope_file", side_effect=looks):
        suite.check("scope: a checkout that comes up between two looks, seen: refuse", v.ask().answer, "refuse")
    # The registry's usual shape, a key under the projects folder, found by argument and by environment.
    home = v.cfg.parent / "hm"
    (home / "projects").mkdir(parents=True)
    v.anchor.rename(home / "projects" / "key")
    keyed = {"repos": {"key": {}}, "scopes": {SCOPE: {"repos": ["key"], "confidential": True}}}
    v.memory.unlink()
    suite.check("scope: a keyed checkout, by projects_dir", v.ask(reg=keyed, projects_dir=home / "projects").answer, "book")
    suite.check("scope: remembered by 16 hex of its name's SHA-256", json.loads(v.memory.read_text())["imessage"],
                [hashlib.sha256(SCOPE.encode()).hexdigest()[:16]])
    v.memory.unlink()
    (v.cfg / "wharf").mkdir()
    (v.cfg / "wharf/repos.json").write_text(json.dumps(keyed))
    got = v.c.rig_source("imessage", SCOPE, env={"REGATTA_CONFIG": str(v.cfg), "HOME": str(home)})
    suite.check("scope: a keyed checkout and its registry, by env alone", (got.answer, v.seen()), ("book", True))
    away = u.anchor.with_name("away")
    u.anchor.rename(away)
    suite.check("scope: a checkout not on this host: main's rule, seen or not", (tuple(u.ask()), u.seen()),
                (("old", None), True))
    u.anchor.symlink_to(u.cfg / "gone")
    suite.check("scope: a dangling checkout link, seen: refuse", u.ask().answer, "refuse")
    u.anchor.unlink()
    away.rename(u.anchor)
    linked = u.anchor / "real"
    (u.anchor / ".regatta").rename(linked)
    (u.anchor / ".regatta").symlink_to(linked)
    suite.check("scope: a linked .regatta, seen: refuse", u.ask().answer, "refuse")
    open_reg = {"repos": {}, "scopes": {SCOPE: {"repos": [str(u.anchor)]}}}
    suite.check("scope: an open scope has no list of its own", tuple(u.ask(reg=open_reg)), ("old", None))
    if os.getuid():
        v = new()
        v.put(REC["book"])
        v.ask()
        (v.anchor / ".regatta").chmod(0)
        suite.check("scope: a refused folder, seen: refuse", v.ask().answer, "refuse")
        v.memory.unlink()
        got = v.ask()
        (v.anchor / ".regatta").chmod(0o700)
        suite.check("scope: a refused folder, never seen: old, with why", (got.answer, bool(got.why)), ("old", True))
        v.ask()
        above = v.anchor.with_name("above")
        above.mkdir()
        v.anchor.rename(above / "anchor")
        reg = {"repos": {}, "scopes": {SCOPE: {"repos": [str(above / "anchor")], "confidential": True}}}
        above.chmod(0)
        got = v.ask(reg=reg)
        above.chmod(0o700)
        suite.check("scope: a refused folder above the checkout, seen: refuse", (got.answer, bool(got.why)), ("refuse", True))


def run_tests(root: Path) -> None:
    suite.own_config.own(root, "modules/comms/tests/check.sh")
    top = root / "switch"
    top.mkdir()
    suite._prepare_standalone_env(top)
    suite.own_config.own(top, "modules/comms/tests/check.sh")
    sys.path.insert(0, str(suite.MOD / "lib"))
    import commslib as c
    count = iter(range(10 ** 6))

    def maker(rig: str, name: str) -> Callable[[], Unit]:
        return lambda: Unit(c, top / str(next(count)), rig, name)

    for rig, name in (("imessage", "public"), ("imessage", SCOPE), ("telegram", "public")):
        table(maker(rig, name), "%s %s" % (rig, name.replace(SCOPE, "scope")))
        for cases in (memory_faults, moved_records, lost_folder):
            cases(maker(rig, name), "%s %s" % (rig, name.replace(SCOPE, "scope")))
    scope_cases(maker("imessage", SCOPE))

    u = maker("telegram", "public")()
    with patch.object(c.common, "read_registry", side_effect=AssertionError("read")):
        u.put(REC["book"])
        suite.check("telegram: no registry is read", u.ask(reg=None).answer, "book")
        suite.check("imessage: its public list needs none either", c.rig_source("imessage", "public", config_dir=u.cfg).answer, "old")
        suite.check("telegram: a scope has no list there", c.rig_source("telegram", SCOPE, config_dir=u.cfg).answer, "refuse")
    u.put(switched={"imessage": "torn", "telegram": REC["book"]})
    suite.check("telegram: a broken iMessage record is not its own", u.ask().answer, "book")
    os.environ["REGATTA_STATE"] = str(top / "other-state")
    suite.check("a changed state folder changes nothing", (u.ask().answer, u.seen(), (top / "other-state").exists()),
                ("book", True, False))
    try:
        c.rig_source("whatsapp", "public", config_dir=u.cfg)
        suite.check("a rig without a switch is a caller's error", True, False)
    except ValueError:
        suite.check("a rig without a switch is a caller's error", True, True)

    u = maker("imessage", "public")()
    reads: list[int] = []

    def switched_since() -> tuple[object, None]:  # the first read finds no file; the switch lands before the memory is read
        reads.append(1)
        if len(reads) > 1:
            return json.loads(u.book.read_text()), None
        u.put(REC["book"])
        u.ask()
        return None, None

    suite.check("a preview racing a switch finds the list on the book",
                c.comms_switch.look(u.cfg, "imessage", "public", switched_since).answer, "book")
    u = maker("imessage", "public")()
    u.put(REC["book"])
    book = c.load_book(reg=u.reg, config_dir=u.cfg)
    who = c.Caller("open:", attended=True, terminal=True, reg=u.reg)
    c.add_contact(book, who, name="Sam Example", channel="whatsapp", handle="Sam Example", scope="public")
    suite.check("a contact edit keeps the record", json.loads(u.book.read_text())["switched"], {"imessage": REC["book"]})

    # Two units and two rigs first seen at once, each write held back: without the lock a row is lost.
    u = maker("imessage", "public")()
    u.put(switched={"imessage": REC["book"], "telegram": REC["book"]})
    s = Unit.__new__(Unit)
    s.__dict__.update(u.__dict__, name=SCOPE, book=u.anchor / ".regatta/comms.json")
    s.put(REC["book"])
    write = c.comms_state.write_atomic_0600

    def slow(*a: Any, **kw: Any) -> None:
        time.sleep(0.3)
        write(*a, **kw)

    ctx = multiprocessing.get_context("fork")
    with patch.object(c.comms_state, "write_atomic_0600", slow):
        procs = [ctx.Process(target=remember, args=(str(u.cfg), u.reg, r, n), daemon=True)
                 for r, n in (("imessage", "public"), ("imessage", SCOPE), ("telegram", "public"))]
        for p in procs:
            p.start()
    for p in procs:
        p.join(30)
    mem = json.loads(u.memory.read_text())
    suite.check("units seen at once are all remembered",
                ([p.exitcode for p in procs], len(mem.get("imessage", [])), mem.get("telegram")), ([0] * 3, 2, ["public"]))

    # A book behind a drive that does not answer, met under iMessage's lock: Telegram's own call goes on beside it.
    u.memory.unlink()
    stalled, let_go = threading.Event(), threading.Event()
    record = ({"switched": {"imessage": REC["book"], "telegram": REC["book"]}}, None)

    def drive() -> tuple[object, None]:
        if threading.current_thread() is not threading.main_thread() and reads.append(1) is None and len(reads) > 1:
            stalled.set()
            let_go.wait(30)
        return record

    reads.clear()
    got: list[object] = []
    held = threading.Thread(target=lambda: got.append(c.comms_switch.source(u.cfg, "imessage", "public", drive)), daemon=True)
    held.start()
    met = stalled.wait(30)
    beside = threading.Thread(target=lambda: got.append(c.comms_switch.source(u.cfg, "telegram", "public", lambda: record)), daemon=True)
    beside.start()
    beside.join(10)
    answered = list(got)
    let_go.set()
    held.join(30)
    suite.check("one rig's stalled call holds up no other's, and both are remembered",
                (met, [x.answer for x in answered], json.loads(u.memory.read_text())),
                (True, ["book"], {"v": 1, "telegram": ["public"], "imessage": ["public"]}))


def main() -> None:
    if len(sys.argv) > 1:
        return run_tests(Path(sys.argv[1]))
    with tempfile.TemporaryDirectory(prefix="comms-switch-") as made:
        root = Path(made).resolve()
        suite._prepare_standalone_env(root)
        run_tests(root)


if __name__ == "__main__":
    main()
    print("%d passed, %d failed" % (suite.passed, suite.failed))
    sys.exit(bool(suite.failed))
