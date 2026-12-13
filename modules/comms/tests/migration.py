"""Migration on scratch configs and a synthetic WhatsApp store; no live writes."""
import json
import os
import sqlite3
import subprocess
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
    suite.check("M1 old imessage reach kept", any("0 chats stop reading" in x for x in lines), True)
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
    suite.check("M3 apply makes three accounts", (rc, [r["rig"] for r in data["accounts"]]),
                (0, ["whatsapp", "imessage", "telegram"]))
    suite.check("M3 group keeps identity", data["contacts"][1]["handles"], {"imessage": "group:abcdef123456"})
    suite.check("M3 imported contacts confirm", {r["send"] for r in data["contacts"]}, {"confirm"})
    suite.check("M3 source bytes kept", legacy.read_bytes(), before["config/imessage-rig/config.json"])
    suite.check("M3 shared book 0600", pub.stat().st_mode & 0o777, 0o600)
    saved = snapshot()
    suite.check("M3 repeat apply is idempotent", migrate(True)[1], 0)
    suite.check("M3 repeat changes no bytes", snapshot(), saved)
    suite.check("M3 check now ok", migrate()[1], 0)
    # Merging a channel preserves the existing policy and other handles.
    data["contacts"][0]["handles"] = {"whatsapp": "Sam Example"}
    data["contacts"][0]["send"] = "auto"
    pub.write_text(json.dumps(data))
    suite.check("M4 merge succeeds", migrate(True)[1], 0)
    suite.check("M4 existing send rule kept", json.loads(pub.read_text())["contacts"][0]["send"], "auto")
    saved = pub.read_bytes()
    for bad in ([dict(person, scope="other")], [dict(group, id="bad")], [person, person], [dict(person, name="1234567")]):
        legacy.write_text(json.dumps({"chats": bad}))
        lines, rc = migrate(True)
        suite.check("M5 invalid source refuses all writes", (rc, pub.read_bytes()), (1, saved))
        suite.check("M5 error names position only", any("entry" in x for x in lines), True)
    legacy.write_text(json.dumps({"chats": [person]}))
    data = json.loads(saved)
    data["contacts"][0]["scopes"] = ["other"]
    pub.write_text(json.dumps(data))
    suite.check("M5 other scopes need owner decision", migrate()[1], 1)
    # A handle comms reads as the same (case, spacing) is no conflict.
    data = json.loads(saved)
    data["contacts"][0]["handles"]["imessage"] = "sam  EXAMPLE"
    pub.write_text(json.dumps(data))
    suite.check("M5 same handle in another spelling merges", migrate()[1], 0)
    pub.write_bytes(saved)
    # An own-scope pass imports only its legacy list; no other scope is inspected or rewritten.
    old_scope = anchor / ".regatta/imessage-rig.json"
    old_scope.parent.mkdir()
    sealed_person = dict(person, name="Sealed Person", scope="sealed")
    old_scope.write_text(json.dumps({"scope": "sealed", "chats": [sealed_person]}))
    conf = c.Caller("conf:sealed", attended=True, terminal=True, reg=reg)
    lines, _rc = migrate(False, conf)
    suite.check("M6 a scope pass never calls the shared accounts ok",
                [x for x in lines if not x.startswith("owed") and "imessage" not in x],
                ["skip  whatsapp: judged from outside confidential scopes",
                 "skip  telegram: judged from outside confidential scopes"])
    scopebook = anchor / ".regatta/comms.json"
    saved = pub.read_bytes()
    suite.check("M6 outside does not migrate confidential entries", migrate()[1], 0)
    suite.check("M6 own-scope apply succeeds", migrate(True, conf)[1], 0)
    suite.check("M6 own-scope keeps shared book", pub.read_bytes(), saved)
    suite.check("M6 scope custody", (scopebook.stat().st_mode & 0o777,
                                    json.loads(scopebook.read_text())["contacts"][0]["scopes"]), (0o600, ["sealed"]))
    suite.check("M6 scope ignored", subprocess.run(["git", "-C", str(anchor), "check-ignore", "-q", ".regatta/comms.json"]).returncode, 0)
    # A scope's handle closes a shared contact that lists it: the owner decides, nothing is written.
    old_scope.write_text(json.dumps({"scope": "sealed", "chats": [sealed_person, dict(person, scope="sealed")]}))
    saved_scope = scopebook.read_bytes()
    lines, rc = migrate(True, conf)
    suite.check("M10 closing a shared contact fails", (rc, any("would close a contact" in x for x in lines)), (1, True))
    suite.check("M10 nothing written", (scopebook.read_bytes(), pub.read_bytes()), (saved_scope, saved))
    old_scope.write_text(json.dumps({"scope": "sealed", "chats": [sealed_person]}))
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
    suite.check("M9 mixed caller may preview", migrate(False, c.Caller("mixed:", reg=reg))[1], 0)


if __name__ == "__main__":
    run_tests(Path(sys.argv[1]))
    print("%d passed, %d failed" % (suite.passed, suite.failed))
    sys.exit(bool(suite.failed))
