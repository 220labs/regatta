"""Migration on scratch configs and a synthetic WhatsApp store; no live writes."""
import json
import os
import sqlite3
import types
import sys
from pathlib import Path
from unittest.mock import patch

import comms as suite


def run_tests(root):
    suite.own_config.own(root, "modules/comms/tests/check.sh")
    box = root / "migration"
    box.mkdir()
    suite._prepare_standalone_env(box)
    suite.own_config.own(box, "modules/comms/tests/check.sh")
    sys.path.insert(0, str(suite.MOD / "lib"))
    import commslib as c
    import comms_migrate as m
    cfg = box / "config"
    pub = cfg / "comms/book.json"
    pub.parent.mkdir()
    empty = {"v": 1, "accounts": [], "contacts": []}
    pub.write_text(json.dumps(empty))
    anchor = box / "sealed"
    suite.init_repo(anchor)
    reg = {"repos": {}, "scopes": {"sealed": {"repos": [str(anchor)], "confidential": True}}}
    regpath = cfg / "wharf/repos.json"
    regpath.parent.mkdir()
    regpath.write_text(json.dumps(reg))
    os.environ["CLAUDE_REPOS_JSON"] = str(regpath)
    os.environ["WHATSAPP_RIG_WHATSAPP_DIR"] = str(box / "no-store")
    for rig in ("whatsapp", "imessage", "telegram"):
        (cfg / (rig + "-rig")).mkdir()
    person = {"name": "Sam Example", "kind": "person", "scope": "public"}
    group = {"name": "Harbour crew", "kind": "group", "scope": "public", "id": "abcdef123456"}
    owed = "owed  imessage: not on the book: comms migrate --rig imessage --check"
    legacy = cfg / "imessage-rig/config.json"
    legacy.write_text(json.dumps({"chats": [person, group], "ideas": {"prefix": "idea:"}}))
    (cfg / "whatsapp-rig/config.json").write_text('{"ideas": {"prefix": "idea:"}}')
    (cfg / "telegram-rig/bot.json").write_text('{}')
    caller = c.Caller("open:", attended=True, terminal=True, reg=reg)

    def migrate(apply=False, who=caller):
        return m.migrate(c.load_book(reg=reg), who, apply=apply)

    def snapshot():
        return {str(p.relative_to(box)): p.read_bytes() for p in box.rglob("*") if p.is_file()}

    before = snapshot()
    lines, rc = migrate()
    suite.check("M1 check owes all three rigs", (rc, sum(x.startswith("owed") for x in lines)), (1, 3))
    suite.check("M1 check writes nothing", snapshot(), before)
    suite.check("M1 no store explained", any("no store on this host" in x for x in lines), True)
    suite.check("M1 imessage is only pointed to its own preview", lines[-1], owed)
    for who in (c.Caller("open:", reg=reg), c.Caller("open:", attended=True, reg=reg)):
        try:
            migrate(True, who)
            suite.check("M2 apply requires the owner's terminal", True, False)
        except c.Refused:
            suite.check("M2 refused apply writes nothing", snapshot(), before)
    rc, out, err = suite.run_cli(["migrate", "--apply"], box, {"CLAUDE_CODE_SESSION_ATTENDED": "1"})
    suite.check("M2 CLI without terminal refuses", rc, 2)
    rc, out, err = suite._run_pty_cli(["migrate", "--apply"], box, dict(os.environ), [])
    data = json.loads(pub.read_text())
    suite.check("M3 apply makes WhatsApp's account alone, and moves neither messenger's list",
                (rc, [r["rig"] for r in data["accounts"]], data["contacts"], "switched" in data), (0, ["whatsapp"], [], False))
    suite.check("M3 and still owes iMessage", owed in out, True)
    suite.check("M3 source bytes kept", legacy.read_bytes(), before["config/imessage-rig/config.json"])
    suite.check("M3 shared book 0600", pub.stat().st_mode & 0o777, 0o600)
    saved = snapshot()
    suite.check("M3 repeat apply is idempotent", migrate(True)[1], 0)
    suite.check("M3 repeat changes no bytes", snapshot(), saved)
    telegram = "owed  telegram: on its old list, where it may stay: comms migrate --rig telegram --check"
    suite.check("M3 check owes the two lists alone", (migrate()[1], [x for x in migrate()[0] if x.startswith("owed")]), (1, [telegram, owed]))
    (cfg / "telegram-rig/bot.json").unlink()
    # An iMessage list that does not read is named, and holds back no other rig.
    legacy.write_text("{")
    pub.write_text(json.dumps(empty))
    lines, rc = migrate(True)
    suite.check("M4 a torn iMessage list fails, the other is applied",
                (rc, lines[-1][:15], len(json.loads(pub.read_text())["accounts"])), (1, "FAIL  imessage:", 1))
    legacy.write_text(json.dumps({"chats": "torn"}))
    suite.check("M4 so does one whose chats are no list", (migrate(True)[1], migrate()[0][-1][:15]), (1, "FAIL  imessage:"))
    legacy.unlink()
    suite.check("M4 with no iMessage config nothing is owed", (migrate()[1], migrate()[0][-1]), (0, "ok    imessage: nothing to move"))
    legacy.write_text(json.dumps({"chats": [person, group]}))
    saved = pub.read_bytes()
    data = json.loads(saved)
    data["switched"] = {"imessage": {"v": 1, "source": "book"}}
    pub.write_text(json.dumps(data))
    suite.check("M5 a list on a book with no account for it fails", (migrate()[1], migrate()[0][-1][:15]), (1, "FAIL  imessage:"))
    data["accounts"].append({"id": "messages", "rig": "imessage", "scopes": ["public"]})
    pub.write_text(json.dumps(data))
    suite.check("M5 a list on the book is done", (migrate()[1], migrate()[0][-1]), (0, "ok    imessage: this list is on the book"))
    suite.check("M5 and asking does not remember it", (cfg / "comms/on-book.json").exists(), False)
    c.rig_source("imessage", "public", config_dir=cfg)
    pub.write_bytes(saved)
    suite.check("M5 a lost one fails, and names the preview", (migrate()[1], "--rig imessage --check" in migrate()[0][-1]), (1, True))
    (cfg / "comms/on-book.json").unlink()
    # A scope's pass is about its own iMessage list, and writes nothing.
    old_scope = anchor / ".regatta/imessage-rig.json"
    old_scope.parent.mkdir()
    old_scope.write_text(json.dumps({"scope": "sealed", "chats": [dict(person, name="Sealed Person", scope="sealed")]}))
    conf = c.Caller("conf:sealed", attended=True, terminal=True, reg=reg)
    before = snapshot()
    suite.check("M6 a scope pass never calls the shared accounts ok", migrate(False, conf)[0],
                ["skip  whatsapp: judged from outside confidential scopes",
                 "skip  telegram: judged from outside confidential scopes", owed])
    suite.check("M6 and its apply writes nothing", (migrate(True, conf)[1], snapshot()), (0, before))
    # CLI failures stay exit 2 with no identifying entry values.
    pub.write_text("{")
    suite.check("M7 torn book refuses check", suite.run_cli(["migrate", "--check"], box)[0], 2)
    pub.write_bytes(saved)
    regpath.write_text("{")
    suite.check("M7 torn registry refuses check", suite.run_cli(["migrate", "--check"], box)[0], 2)
    regpath.write_text(json.dumps(reg))
    # Counts are measured over every store row, not the default chats listing limit.
    sys.path.insert(0, str(suite.ROOT / "modules/whatsapp-rig/tests"))
    import whatsapp as wa_tests
    store = box / "store"
    wa_tests.make_store(store, __import__("time").time())
    os.environ["WHATSAPP_RIG_WHATSAPP_DIR"] = str(store)
    data = json.loads(pub.read_text())
    data["accounts"] = [r for r in data["accounts"] if r["rig"] != "whatsapp"]
    pub.write_text(json.dumps(data))
    lines, rc = migrate()
    suite.check("M8 counts have no names", any("read reaches 7 chats today; 1 after" in x for x in lines), True)
    suite.check("M8 output hides source names", any("Sam Example" in x or "Harbour crew" in x for x in lines), False)
    suite.check("M8 applies with existing scope overrides", migrate(True)[1], 0)
    suite.check("M8 current counts after migration", any("read reaches 1 chats today; 1 after" in x for x in migrate()[0]), True)
    class Broken:
        def __init__(self, *_a):
            raise sqlite3.DatabaseError("database disk image is malformed")

    real = m.peer("whatsapp")
    stand = types.SimpleNamespace(container=real.container, Store=Broken, Refused=real.Refused,
                                  book_listing=real.book_listing)
    real_peer = m.peer
    with patch.object(m, "peer", side_effect=lambda rig: stand if rig == "whatsapp" else real_peer(rig)):
        lines, rc = migrate()
    suite.check("M8 a store that will not query is a FAIL line",
                (rc, any(x.startswith("FAIL  whatsapp: the WhatsApp store does not read") for x in lines)), (1, True))
    bare = c.load_book(reg=reg, config_dir=box / "bare-config")
    with patch.object(c.common, "module_path", return_value=None):
        suite.check("M9 absent rigs need no migration", m.migrate(bare, caller)[1], 0)
    suite.check("M9 mixed caller may preview", migrate(False, c.Caller("mixed:", reg=reg))[1], 1)
    mixed = m.imessage_line(c.load_book(reg=reg), c.Caller("mixed:", reg=reg))
    suite.check("M9 and is named no command that refuses it", ("owed  imessage" in mixed, "--rig imessage" in mixed), (True, False))


if __name__ == "__main__":
    run_tests(Path(sys.argv[1]))
    print("%d passed, %d failed" % (suite.passed, suite.failed))
    sys.exit(bool(suite.failed))
