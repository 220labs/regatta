"""A messenger send's place in today's count: `reserve_send` and `settle_send` on scratch books; no live reads."""
from __future__ import annotations

import datetime
import json
import multiprocessing
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Callable
from unittest.mock import patch

import comms as suite

NOON = datetime.datetime(2026, 12, 24, 12, tzinfo=datetime.timezone.utc)  # every send but one is of this moment
CONTACTS = [{"name": n, "scopes": ["public"], "send": w, "handles": {"discord": "group:%012x" % i}, "kind": "group"}
            for i, (n, w) in enumerate((("Harbour", "auto"), ("Pier", "confirm")))]


def refusal(c: Any, ask: Callable[[], object]) -> str:
    try:
        ask()
    except c.Refused as e:
        return str(e)
    return "no refusal"


def run_tests(root: Path) -> None:
    suite.own_config.own(root, "modules/comms/tests/check.sh")
    sys.path.insert(0, str(suite.MOD / "lib"))
    import commslib as c
    home, cfg, state, anchor = (root / "reserve" / n for n in ("home", "config", "state", "anchor"))
    for d in (home, cfg / "comms", state, anchor):
        d.mkdir(parents=True)
    suite.init_repo(anchor)
    reg = {"repos": {}, "scopes": {"sealed": {"repos": [str(anchor)], "confidential": True}}}
    (cfg / "comms/book.json").write_text(json.dumps({"v": 1, "contacts": CONTACTS, "accounts": [
        {"id": "dm", "rig": "discord", "scopes": ["public"], "cap": 2},
        {"id": "mute", "rig": "discord", "scopes": ["public"], "cap": "10"}]}))
    suite.write_scope_book(anchor, {"v": 1, "scope": "sealed", "contacts": [], "accounts": [
        {"id": "own-dm", "rig": "discord", "scopes": ["sealed"], "cap": 2}]})

    def load(**kw: Any) -> dict[str, Any]:
        return c.load_book(reg=reg, config_dir=cfg, state_dir=state, home=home, include_state=False, **kw)

    book = load()
    job, owner = c.Caller("open:"), c.Caller("open:", attended=True)
    sealed = c.Caller("conf:sealed", reg=reg)

    def reserve(who: Any, account: str = "dm", target: str = "self", **kw: Any) -> Any:
        return c.reserve_send(book, who, account, target, **{"now": NOON, **kw})

    def ledger() -> list[tuple[str, int, bool]]:
        return [(r["road"], r["exit"], r["attended"]) for p in (state / "comms").glob("*/sends.jsonl")
                for r in map(json.loads, p.read_text().splitlines())]

    for label, who, account, target, want in (
            ("a contact that asks for the owner's word", job, "dm", "Pier", "refused: confirm on a messenger is the owner's yes in chat"),
            ("no such contact", job, "dm", "Nobody", "no such contact"), ("no such account", job, "other", "self", "no such account"),
            ("a cap that is no number, read as 0", job, "mute", "self", "refused: this account's daily cap is 0: no unattended send goes"),
            ("a confidential session on a shared account", sealed, "dm", "self", "read only"),
            ("another scope's account", job, "own-dm", "self", "no such account")):
        suite.check("reserve: %s: refused by its cause" % label, refusal(c, lambda: reserve(who, account, target)), want)
    dry = reserve(job, dry_run=True)
    suite.check("reserve: refusals and a dry run make no folder", (str(dry.decision), list(state.iterdir())), ("send", []))

    held = reserve(job, "dm", "Harbour")
    suite.check("reserve: a listed contact comes with its handle, the row at 3",
                (str(held.decision), held.decision.handles, ledger()), ("send", ("group:%012x" % 0,), [("auto", 3, False)]))
    c.settle_send(held.ledger, json.loads(json.dumps(held.row)), exit_code=2, seconds=1.25)
    suite.check("reserve: settled to 2, it is not counted", (ledger(), c.sends_today_count(held.decision.account, book=book, now=NOON)),
                ([("auto", 2, False)], 0))
    suite.check("reserve: a settled row is not settled twice", refusal(c, lambda: c.settle_send(held.ledger, held.row, exit_code=0)),
                "refused: the send's row is not in the ledger")
    for code in (3, 1):
        try:
            c.settle_send(held.ledger, held.row, exit_code=code)
            got = "settled"
        except ValueError:
            got = "ValueError"
        suite.check("reserve: a send never settles to %d" % code, got, "ValueError")

    # Three at once for two places, each write held back: without the lock all three count too few.
    write = c.comms_state.write_atomic_0600

    def slow(*a: Any, **kw: Any) -> None:
        time.sleep(0.3)
        write(*a, **kw)

    def take() -> None:
        sys.exit(0 if refusal(c, lambda: reserve(job)) == "no refusal" else 3)

    ctx = multiprocessing.get_context("fork")
    with patch.object(c.comms_state, "write_atomic_0600", slow):
        procs = [ctx.Process(target=take, daemon=True) for _ in range(3)]
        for p in procs:
            p.start()
    for p in procs:
        p.join(30)
        if p.is_alive():
            p.kill()  # it may hold the lock the next case takes; its code, None till now, fails this one
            p.join(30)
    suite.check("reserve: three at once for two places", (sorted(str(p.exitcode) for p in procs), ledger()[1:]),
                (["0", "0", "3"], [("auto", 3, False)] * 2))
    suite.check("reserve: past the cap, told as the cap", refusal(c, lambda: reserve(job)),
                "refused: today's 2 unattended sends of this account are used")
    c.settle_send(held.ledger, json.loads((held.ledger / "sends.jsonl").read_text().splitlines()[-1]), exit_code=0)
    suite.check("reserve: of two equal rows one settles", sorted(r[1] for r in ledger()), [0, 2, 3])
    suite.check("reserve: past the cap an attended caller goes on the owner's word",
                (str(reserve(owner).decision), ledger()[-1]), ("send on the owner's word", ("confirm", 3, True)))
    clock, lock = [NOON.replace(hour=23, minute=59, second=59)], c.comms_state.file_lock

    class Clock(datetime.datetime):
        @classmethod
        def now(cls, tz: Any = None) -> datetime.datetime:
            return clock[0]

    def waited(path: Path) -> Any:
        clock[0] = NOON + datetime.timedelta(hours=12, seconds=1)  # midnight passes before the lock is had
        return lock(path)

    with patch.object(c.datetime, "datetime", Clock), patch.object(c.comms_state, "file_lock", waited):
        late = reserve(job, now=None)
    suite.check("reserve: a wait for the lock past midnight counts for the new day", late.row["ts"], "2026-12-25T00:00:01Z")
    (held.ledger / "sends.jsonl").write_text("{torn")
    suite.check("reserve: a ledger that does not read refuses both callers", [refusal(c, lambda: reserve(w, dry_run=d))
                for w in (job, owner) for d in (False, True)], ["refused: sends.jsonl does not read cleanly"] * 4)
    moved = held.ledger.rename(held.ledger.with_name("moved"))
    held.ledger.symlink_to(moved)
    suite.check("reserve: a ledger's folder that is a link refuses, dry run or not", [refusal(c, lambda: reserve(job, dry_run=d))
                for d in (True, False)], ["refused: custody dir is not a plain directory"] * 2)
    comms = state / "comms"
    comms.rename(state / "aside")
    comms.symlink_to(state / "aside")
    suite.check("reserve: and so does the folder above it", [refusal(c, lambda: reserve(job, dry_run=d)) for d in (True, False)],
                ["refused: custody dir is not a plain directory"] * 2)
    comms.unlink()
    (state / "aside").rename(comms)
    own = reserve(sealed, "own-dm")
    suite.check("reserve: a scope's own account counts in its own checkout", own.ledger.is_relative_to(anchor / ".regatta"), True)
    suite.check("reserve: and its dry run goes there", str(reserve(sealed, "own-dm", dry_run=True).decision), "send")
    base = anchor / ".regatta/comms-state"
    for at in (base / "discord-rig", base):
        aside = base.with_name("aside")
        at.rename(aside) if at.exists() else aside.mkdir()
        at.symlink_to(aside)
        suite.check("reserve: a link at a scope's %s refuses, dry run or not" % at.name, [refusal(c, lambda: reserve(
                    sealed, "own-dm", dry_run=d)) for d in (True, False)], ["refused: custody dir is not a plain directory"] * 2)
        at.unlink()
        aside.rename(at)
    state.rename(root / "reserve/was")
    gone, plain = "refused: custody dir ancestor is not a directory", "refused: custody dir is not a plain directory"
    state.symlink_to(root / "nowhere")
    suite.check("reserve: a state folder that is a dangling link refuses, dry run or not",
                [refusal(c, lambda: reserve(job, dry_run=d)) for d in (True, False)], [gone] * 2)
    state.unlink()
    state.mkdir()
    comms.symlink_to(root / "nowhere")
    suite.check("reserve: so does a dangling comms folder before any send",
                [refusal(c, lambda: reserve(job, dry_run=d)) for d in (True, False)], [plain] * 2)
    comms.unlink()
    comms.mkdir(mode=0o500)
    suite.check("reserve: a comms folder that lost its write permission gets it back, and its dry run says so",
                [str(reserve(job, dry_run=d).decision) for d in (True, False)], ["send"] * 2)
    shutil.rmtree(comms)
    state.chmod(0o500)
    if not os.access(state, os.W_OK):  # root writes anywhere
        suite.check("reserve: a state folder that takes no write refuses a dry run", refusal(c, lambda: reserve(job, dry_run=True)),
                    "refused: custody dir cannot be made: the folder above it is not writable")
    state.chmod(0o700)


def main() -> None:
    if len(sys.argv) > 1:
        return run_tests(Path(sys.argv[1]))
    with tempfile.TemporaryDirectory(prefix="comms-reserve-") as made:
        root = Path(made).resolve()
        suite._prepare_standalone_env(root)
        run_tests(root)


if __name__ == "__main__":
    main()
    print("%d passed, %d failed" % (suite.passed, suite.failed))
    sys.exit(bool(suite.failed))
