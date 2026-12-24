#!/usr/bin/env python3
"""whatsapp-rig on a synthetic store: the columns the tool reads, nothing real.

Every case runs the tool as a process against a scratch group container, config and state;
the send link and the keystroke are stand-ins, one of which plays WhatsApp by writing the sent
row into the store. No network, no app, no grant. Runs on macOS and Linux.
"""
import hashlib
import json
import os
import plistlib
import runpy
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

TOOL = Path(__file__).resolve().parent.parent / "bin" / "whatsapp-rig"
EPOCH = 978307200
NUM = "15550000003"      # the owner, a fictional number
FRIEND = "15550000004"   # a person by phone id
PAIRED = "15550000005"   # a private-id contact the contact store pairs with a number
AT = "@"
PHONE = "s.whatsapp.net"
J_OWN = NUM + AT + PHONE
J_FRIEND = FRIEND + AT + PHONE
J_LID = "900000000000001" + AT + "lid"
J_LID_PAIRED = "900000000000002" + AT + "lid"
J_GROUP = "120000000000000001" + AT + "g.us"
SIG = "🤖 sent by an agent"  # comms' default robot signature
KEYS = {"road": "keys"}  # the keystroke road, for the cases written before the intent road
# a caller nobody is at, as the rig reads one: the suite's own runs are attended unless a case says so
UNATTENDED = ("REGATTA_UNATTENDED", "CLAUDE_UNATTENDED", "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS")

failed = 0
passed = 0


def check(label, got, want):
    global failed, passed
    if got == want:
        passed += 1
        print("ok    %s" % label)
    else:
        failed += 1
        print("FAIL  %s: expected [%s] got [%s]" % (label, want, got))


def contains(label, text, part, present=True):
    check(label, part in text, present)


def make_store(base: Path, now: float):
    base.mkdir(parents=True)
    c = sqlite3.connect(base / "ChatStorage.sqlite")
    c.executescript("""
      create table ZWACHATSESSION (Z_PK integer primary key, ZCONTACTJID text, ZPARTNERNAME text,
        ZSESSIONTYPE integer, ZLASTMESSAGEDATE real, ZREMOVED integer);
      create table ZWAMESSAGE (Z_PK integer primary key, ZCHATSESSION integer, ZISFROMME integer,
        ZMESSAGEDATE real, ZMESSAGETYPE integer, ZTEXT text, ZFROMJID text, ZGROUPMEMBER integer,
        ZMEDIAITEM integer);
      create table ZWAGROUPMEMBER (Z_PK integer primary key, ZCONTACTNAME text, ZFIRSTNAME text,
        ZMEMBERJID text);
      create table ZWAMEDIAITEM (Z_PK integer primary key, ZTITLE text);
      create table ZWAPROFILEPUSHNAME (Z_PK integer primary key, ZJID text, ZPUSHNAME text);
    """)
    t = now - EPOCH
    chats = [(1, J_FRIEND, "Ada", 0, t - 50), (2, J_GROUP, "Harbour crew", 1, t - 40),
             (3, J_LID, "Grace", 0, t - 30), (4, J_LID_PAIRED, "Linus", 0, t - 20),
             (5, J_OWN, None, 0, t - 10), (6, "15550000006" + AT + PHONE, "Twin", 0, t - 60),
             (7, "15550000007" + AT + PHONE, "Twin", 0, t - 70)]
    c.executemany("insert into ZWACHATSESSION values (?,?,?,?,?,0)", chats)
    c.execute("insert into ZWAGROUPMEMBER values (1, 'Bo', 'Bo', ?)", ("15550000008" + AT + PHONE,))
    c.execute("insert into ZWAMEDIAITEM values (1, 'the dock at noon')")
    msgs = [
        (1, 1, 0, t - 3600, 0, "morning", J_FRIEND, None, None),
        (2, 1, 1, t - 3500, 0, "idea: a tide clock", None, None, None),
        (3, 2, 0, t - 3400, 0, "who has the keys", None, 1, None),
        (4, 2, 0, t - 3300, 6, None, None, None, None),
        (5, 2, 1, t - 3200, 1, None, None, None, 1),
        (6, 1, 0, t - 3100, 0, "idea: not yours to file", J_FRIEND, None, None),
        (7, 5, 1, t - 3000, 0, "a note to self", None, None, None),
    ]
    c.executemany("insert into ZWAMESSAGE values (?,?,?,?,?,?,?,?,?)", msgs)
    c.commit()
    c.close()
    prefs = base / "Library" / "Preferences"
    prefs.mkdir(parents=True)
    with open(prefs / "group.net.whatsapp.WhatsApp.shared.plist", "wb") as f:
        plistlib.dump({"OwnJabberID": J_OWN, "lid": "900000000000009" + AT + "lid"}, f)
    k = sqlite3.connect(base / "ContactsV2.sqlite")
    k.execute("create table ZWAADDRESSBOOKCONTACT (Z_PK integer primary key, ZLID text, ZWHATSAPPID text)")
    k.execute("insert into ZWAADDRESSBOOKCONTACT values (1, ?, ?)", (J_LID_PAIRED, PAIRED + AT + PHONE))
    k.commit()
    k.close()


def make_app(app: Path):
    """A stand-in WhatsApp.app: only the Intents extension's Info.plist the rig reads."""
    info = app / "Contents/PlugIns/Intents.appex/Contents/Info.plist"
    info.parent.mkdir(parents=True)
    with open(info, "wb") as f:
        plistlib.dump({"NSExtension": {"NSExtensionPointIdentifier": "com.apple.intents-service",
                                       "NSExtensionAttributes": {"IntentsSupported": ["INSendMessageIntent"]}}}, f)


def make_shortcuts_stub(path: Path):
    """A stand-in `shortcuts` that plays the app: `list` names the two shortcuts (SC_NAMES), `run`
    writes the owner's row into the store where WhatsApp's intent would (SC_PLAY=1), to the number
    the shortcut names or to SC_JID (a misroute). With SC_APP_MARK set it writes only while that file
    exists (the app running); otherwise it exits 0 and the message only queues, as S1 saw. SC_EXIT
    fails it after quoting its input on stderr, as a real error may; SC_SLEEP stalls it. SC_LATE_HOME
    writes the row in the chat asked for too, that many seconds after a misroute, from a fresh process."""
    path.write_text(
        "#!/usr/bin/env python3\n"
        "import json, os, plistlib, sqlite3, subprocess, sys, time\n"
        "from pathlib import Path\n"
        "args = sys.argv[1:]\n"
        "names = os.environ.get('SC_NAMES', 'whatsapp-rig self\\nwhatsapp-rig send').splitlines()\n"
        "if args == ['list']:\n"
        "    if os.environ.get('SC_LIST_FAIL'):\n"
        "        sys.exit(1)\n"
        "    print('\\n'.join(names))\n"
        "    sys.exit(0)\n"
        "assert args[0] == 'run' and args[2] == '-i' and len(args) == 4, args\n"
        "name, src = args[1], Path(args[3])\n"
        "assert name in names, name\n"
        "body = src.read_text(encoding='utf-8')\n"
        "if os.environ.get('SC_LOG'):\n"
        "    with open(os.environ['SC_LOG'], 'a') as f:\n"
        "        f.write(json.dumps({'name': name, 'input': body, 'path': str(src),\n"
        "                            'mode': src.stat().st_mode & 0o777, 'dir_mode': src.parent.stat().st_mode & 0o777}) + '\\n')\n"
        "if os.environ.get('SC_SLEEP'):\n"
        "    time.sleep(float(os.environ['SC_SLEEP']))\n"
        "if os.environ.get('SC_BADBYTES'):\n"
        "    sys.stderr.buffer.write(bytes([255, 254]) + b' not text')\n"
        "if os.environ.get('SC_EXIT'):\n"
        "    print('the action failed on: ' + body, file=sys.stderr)\n"
        "    sys.exit(int(os.environ['SC_EXIT']))\n"
        "mark = os.environ.get('SC_APP_MARK')\n"
        "if os.environ.get('SC_PLAY') != '1' or (mark and not Path(mark).exists()):\n"
        "    sys.exit(0)\n"
        "base = Path(os.environ['WHATSAPP_RIG_WHATSAPP_DIR'])\n"
        "if name == 'whatsapp-rig self':\n"
        "    with open(base / 'Library/Preferences/group.net.whatsapp.WhatsApp.shared.plist', 'rb') as f:\n"
        "        target, text = plistlib.load(f)['OwnJabberID'], body\n"
        "else:\n"
        "    d = json.loads(body)\n"
        "    assert d['to'].isdigit() or d['to'].endswith('@g.us'), 'recipient must be an address'\n"
        "    target, text = d['to'] if d['to'].endswith('@g.us') else d['to'] + '@s.whatsapp.net', d['text']\n"
        "home = target\n"
        "target = os.environ.get('SC_JID') or target\n"
        "c = sqlite3.connect(base / 'ChatStorage.sqlite')\n"
        "row = c.execute('select Z_PK from ZWACHATSESSION where ZCONTACTJID = ?', (target,)).fetchone()\n"
        "if not row:\n"
        "    c.execute('insert into ZWACHATSESSION (ZCONTACTJID, ZSESSIONTYPE, ZREMOVED) values (?, 0, 0)', (target,))\n"
        "    row = c.execute('select max(Z_PK) from ZWACHATSESSION').fetchone()\n"
        "unfiled = os.environ.get('SC_UNFILED')\n"
        "msg = c.execute('insert into ZWAMESSAGE (ZCHATSESSION, ZISFROMME, ZMESSAGEDATE, ZMESSAGETYPE, ZTEXT) '\n"
        "          'values (?,1,?,0,?)', (None if unfiled else row[0], time.time() - %d, text)).lastrowid\n"
        "if os.environ.get('SC_ALSO_JID'):\n"
        "    other = c.execute('select Z_PK from ZWACHATSESSION where ZCONTACTJID = ?', (os.environ['SC_ALSO_JID'],)).fetchone()\n"
        "    c.execute('insert into ZWAMESSAGE (ZCHATSESSION, ZISFROMME, ZMESSAGEDATE, ZMESSAGETYPE, ZTEXT) '\n"
        "              'values (?,1,?,0,?)', (other[0], time.time() - %d, text))\n"
        "c.commit()\n"
        "if unfiled and os.environ.get('SC_LATE_HOME'):\n"
        "    late = ('import sqlite3, sys, time; time.sleep(float(sys.argv[1])); '\n"
        "            'c = sqlite3.connect(sys.argv[2]); '\n"
        "            'c.execute(\"update ZWAMESSAGE set ZCHATSESSION = ? where Z_PK = ?\", (int(sys.argv[3]), int(sys.argv[4]))); '\n"
        "            'c.commit()')\n"
        "    subprocess.Popen([sys.executable, '-c', late, os.environ['SC_LATE_HOME'], str(base / 'ChatStorage.sqlite'),\n"
        "                      str(row[0]), str(msg)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,\n"
        "                      stderr=subprocess.DEVNULL, start_new_session=True)\n"
        "    sys.exit(0)\n"
        "if os.environ.get('SC_LATE_HOME'):\n"
        "    # a fresh interpreter, never os.fork(): a forked child died inside sqlite3.connect on macOS\n"
        "    late = ('import sqlite3, sys, time\\n'\n"
        "            'time.sleep(float(sys.argv[1]))\\n'\n"
        "            'c = sqlite3.connect(sys.argv[2])\\n'\n"
        "            'row = c.execute(\"select Z_PK from ZWACHATSESSION where ZCONTACTJID = ?\", (sys.argv[3],)).fetchone()\\n'\n"
        "            'c.execute(\"insert into ZWAMESSAGE (ZCHATSESSION, ZISFROMME, ZMESSAGEDATE, ZMESSAGETYPE, ZTEXT) \"\\n'\n"
        "            '          \"values (?,1,?,0,?)\", (row[0], time.time() - %d, sys.argv[4]))\\n'\n"
        "            'c.commit()\\n')\n"
        "    subprocess.Popen([sys.executable, '-c', late, os.environ['SC_LATE_HOME'], str(base / 'ChatStorage.sqlite'),\n"
        "                      home, text], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,\n"
        "                      stderr=subprocess.DEVNULL, start_new_session=True)\n"
        "sys.exit(int(os.environ.get('SC_EXIT_AFTER', '0')))\n" % (EPOCH, EPOCH, EPOCH))
    path.chmod(0o755)


def add_message(base: Path, chat: int, mine: int, text: str, mtype: int = 0, when=None):
    import time
    c = sqlite3.connect(base / "ChatStorage.sqlite")
    t = (when or time.time()) - EPOCH
    c.execute("insert into ZWAMESSAGE (ZCHATSESSION, ZISFROMME, ZMESSAGEDATE, ZMESSAGETYPE, ZTEXT) "
              "values (?,?,?,?,?)", (chat, mine, t, mtype, text))
    c.commit()
    c.close()


def main():
    import time
    # resolved: the tool saves resolved paths, and a Mac's TMPDIR is a link into /private
    scratch = Path(tempfile.mkdtemp(prefix="whatsapp-rig-")).resolve()
    try:
        run_cases(scratch, time.time())
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    print("%d passed, %d failed" % (passed, failed))
    return 1 if failed else 0


def run_cases(T: Path, now: float):
    base = T / "container"
    make_store(base, now)
    cfgdir = T / "config"
    (cfgdir / "whatsapp-rig").mkdir(parents=True)
    inbox = T / "inbox"
    inbox.mkdir()
    stubs = T / "stubs"
    stubs.mkdir()
    make_app(T / "app")
    make_shortcuts_stub(stubs / "shortcuts")
    pgrep = stubs / "pgrep"
    # the real pgrep is asked for this user's WhatsApp only: -x -u <uid> WhatsApp
    pgrep.write_text('#!/bin/sh\n[ "$1" = -x ] && [ "$2" = -u ] && [ "$3" = "%d" ] && [ "$4" = WhatsApp ] || exit 2\n'
                     'exit "${APP_EXIT:-0}"\n' % os.getuid())
    pgrep.chmod(0o755)
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("WHATSAPP_RIG_", "REGATTA_", "CLAUDE", "DISPATCH_", "AUTOFINISH_"))}
    env.update({"WHATSAPP_RIG_WHATSAPP_DIR": str(base), "REGATTA_CONFIG": str(cfgdir),
                "REGATTA_STATE": str(T / "state"), "WHATSAPP_RIG_WHATSAPP_APP": str(T / "app"),
                "HOME": str(T / "user"), "PATH": str(stubs) + os.pathsep + os.environ["PATH"],
                "WHATSAPP_RIG_OPEN_WAIT": "0", "WHATSAPP_RIG_SEND_WAIT": "3", "TZ": "UTC",
                "PYTHONDONTWRITEBYTECODE": "1"})

    def run(*args, cwd=None, **extra):
        e = dict(env)
        e.update(extra)
        r = subprocess.run([sys.executable, str(TOOL)] + list(args), capture_output=True, text=True, env=e, cwd=cwd)
        return r.returncode, r.stdout, r.stderr

    # W1 — check on a store with no config: the store, the owner's id, the self chat; the app owed
    rc, out, _ = run("check", WHATSAPP_RIG_WHATSAPP_APP=str(T / "no-app"))
    check("W1 check fails with the app missing", rc, 1)
    contains("W1 the store counted", out, "ok    the store: 7 chats, 7 messages")
    contains("W1 the self chat found", out, "the chat with yourself: #5")
    contains("W1 the app owed", out, "owed  the app")

    # W2 — chats: newest first, ids and names, never a number
    rc, out, _ = run("chats")
    lines = out.strip().splitlines()
    check("W2 chats exits 0", rc, 0)
    contains("W2 newest first: self", lines[0], "self")
    contains("W2 a group named", out, "Harbour crew")
    contains("W2 no number printed", out, "1555000000", present=False)
    rc, out, _ = run("chats", "--json")
    rows = json.loads(out)
    check("W2 json drops the jid", any("jid" in r for r in rows), False)
    check("W2 json kinds", sorted({r["kind"] for r in rows}),
          ["group", "person", "person (private id)", "self"])

    # W3 — read: by name, by #N, sender names, media and system rows
    rc, out, _ = run("read", "--chat", "ada")
    check("W3 read by name, any case", rc, 0)
    contains("W3 their line", out, "them: morning")
    contains("W3 my line", out, "me: idea: a tide clock")
    rc, out, _ = run("read", "--chat", "#2")
    contains("W3 a group member by name", out, "Bo: who has the keys")
    contains("W3 media with its caption", out, "me: [photo] the dock at noon")
    contains("W3 system rows hidden", out, "[type 6]", present=False)
    rc, out, _ = run("read", "--chat", "#2", "--all")
    contains("W3 --all shows them", out, "[type 6]")
    rc, out, _ = run("read", "--chat", "Ada", "--last", "1")
    check("W3 --last 1 keeps the newest", out.strip().splitlines()[-1].endswith("idea: not yours to file"), True)
    check("W3 --last 1 is one line", len(out.strip().splitlines()), 2)
    since = time_iso(now - 3150)
    rc, out, _ = run("read", "--chat", "Ada", "--since", since)
    check("W3 --since cuts older", len(out.strip().splitlines()), 2)
    rc, out, _ = run("read", "--chat", "self", "--json")
    check("W3 self by word", json.loads(out)["messages"][0]["text"], "a note to self")

    # W4 — refusals: unknown, ambiguous, a bad --since
    rc, _, err = run("read", "--chat", "Nobody")
    check("W4 unknown chat refused", rc, 2)
    rc, _, err = run("read", "--chat", "Twin")
    check("W4 two chats of one name refused", rc, 2)
    contains("W4 names both ids", err, "#6, #7")
    rc, _, err = run("read", "--chat", "Ada", "--since", "yesterday")
    check("W4 bad --since refused", rc, 2)

    # W5 — send, dry: who it reaches, never the number
    rc, out, _ = run("send", "--self", "hello", "--dry-run")
    check("W5 dry self", (rc, "yourself" in out, NUM in out), (0, True, False))
    rc, _, err = run("send", "--to", "Harbour crew", "hi", "--dry-run")
    check("W5 a group refused", (rc, "group" in err), (2, True))
    rc, _, err = run("send", "--to", "Grace", "hi", "--dry-run")
    check("W5 an unpaired private id refused", (rc, "private id" in err), (2, True))
    rc, out, _ = run("send", "--to", "Linus", "hi", "--dry-run")
    check("W5 a paired private id reachable", rc, 0)
    rc, _, err = run("send", "--self", "   ")
    check("W5 empty text refused", rc, 2)

    # W6 — send, live through stand-ins: the link opened, Return pressed, proved in the store
    log = T / "open.log"
    opener = stubs / "open"
    opener.write_text(
        "#!/usr/bin/env python3\n"
        "import sys, sqlite3, time, urllib.parse, os\n"
        "url = sys.argv[1]\n"
        "open(%r, 'a').write(url + '\\n')\n"
        "q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)\n"
        "if os.environ.get('PLAY_APP') == '1':\n"
        "    c = sqlite3.connect(%r)\n"
        "    target = os.environ.get('PLAY_JID') or q['phone'][0] + '@' + 's.whatsapp.net'\n"
        "    pk = c.execute('select Z_PK from ZWACHATSESSION where ZCONTACTJID = ?', (target,)).fetchone()\n"
        "    if not pk and os.environ.get('PLAY_JID'):\n"
        "        c.execute('insert into ZWACHATSESSION (ZCONTACTJID, ZPARTNERNAME, ZSESSIONTYPE) values (?, ?, 0)', (target, 'You'))\n"
        "        pk = (c.execute('select max(Z_PK) from ZWACHATSESSION').fetchone()[0],)\n"
        "    chat = pk[0] if pk else 4\n"
        "    c.execute('insert into ZWAMESSAGE (ZCHATSESSION, ZISFROMME, ZMESSAGEDATE, ZMESSAGETYPE, ZTEXT) values (?,1,?,0,?)', (chat, time.time() - %d, q['text'][0]))\n"
        "    c.commit()\n" % (str(log), str(base / "ChatStorage.sqlite"), EPOCH))
    opener.chmod(0o755)
    osa = stubs / "osascript"
    osa.write_text("#!/bin/sh\nprintf '%s\\n' sent\n")
    osa.chmod(0o755)
    osa_bad = stubs / "osascript-bad"
    osa_bad.write_text("#!/bin/sh\nprintf '%s\\n' 'System Events got an error: osascript is not allowed assistive access. (-1719)' >&2\nexit 1\n")
    osa_bad.chmod(0o755)
    seam = {"WHATSAPP_RIG_OPEN": str(opener), "WHATSAPP_RIG_OSASCRIPT": str(osa)}
    (cfgdir / "whatsapp-rig" / "config.json").write_text(json.dumps({"send": KEYS}))
    rc, out, _ = run("send", "--self", "tide & time?", PLAY_APP="1", **seam)
    check("W6 a played send is proved", (rc, "proved in the store" in out), (0, True))
    outcome = json.loads((T / "state/whatsapp-rig/sends.jsonl").read_text().splitlines()[-1])
    check("W6 proved send recorded once with its exit", (outcome["road"], outcome["exit"]), ("keys", 0))
    url = log.read_text().splitlines()[-1]
    contains("W6 the link carries the number", url, "phone=" + NUM)
    contains("W6 the text is encoded whole", url, "text=tide%20%26%20time%3F")
    contains("W6 stdout keeps the number out", out, NUM, present=False)
    rc, out, _ = run("send", "--to", "Linus", "via the pair", PLAY_APP="1", **seam)
    check("W6 a paired private id proved under its phone id", rc, 0)
    contains("W6 the paired number used", log.read_text().splitlines()[-1], "phone=" + PAIRED)
    rc, out, _ = run("send", "--to", "Ada", "never lands", PLAY_APP="0", **seam)
    check("W6 an unproved send exits 3", (rc, out.startswith("not proved")), (3, True))
    rc, _, err = run("send", "--self", "x", WHATSAPP_RIG_OPEN=str(opener),
                     WHATSAPP_RIG_OSASCRIPT=str(osa_bad))
    check("W6 a refused keystroke names Accessibility", (rc, "Accessibility" in err), (2, True))
    rc, out, _ = run("send", "--self", "under my private id", PLAY_APP="1",
                     PLAY_JID="900000000000009" + AT + "lid", **seam)
    check("W6 a self chat under the own private id is proved", (rc, "proved in the store" in out), (0, True))
    for said, name, words in (("away:Code", "another app in front", "another app kept the focus"),
                              ("nowindow", "no window", "no window open"),
                              ("box:12", "another draft in the box", "another draft"),
                              ("", "a silent script", "not proved typed")):
        osa_said = stubs / ("osascript-" + name.replace(" ", "-"))
        osa_said.write_text("#!/bin/sh\nprintf '%s\\n' '" + said + "'\n")
        osa_said.chmod(0o755)
        t0 = time.time()
        rc, _, err = run("send", "--self", "x", PLAY_APP="1", WHATSAPP_RIG_OPEN=str(opener),
                         WHATSAPP_RIG_OSASCRIPT=str(osa_said))
        check("W6 %s refuses, nothing typed" % name, (rc, words in err), (2, True))
        check("W6 %s spends no proof wait" % name, time.time() - t0 < 10, True)

    # W7 — ideas: own messages only, the cursor, the prefix, the inbox's dot-file rule
    rc, _, err = run("ideas")
    check("W7 no inbox configured refused", rc, 2)
    (cfgdir / "whatsapp-rig" / "config.json").write_text(json.dumps(
        {"send": KEYS, "ideas": {"inbox": str(inbox), "chats": ["self"], "prefix": "idea:"}}))
    rc, out, _ = run("ideas")
    check("W7 first run files nothing", (rc, out.startswith("first run"), list(inbox.iterdir())), (0, True, []))
    add_message(base, 5, 1, "self chat thought")
    add_message(base, 1, 1, "IDEA: prefixed elsewhere")
    add_message(base, 1, 0, "idea: their idea")
    add_message(base, 1, 1, "plain chatter")
    rc, out, _ = run("ideas", "--dry-run")
    check("W7 dry run counts two", (rc, "2 would file" in out, list(inbox.iterdir())), (0, True, []))
    rc, out, _ = run("ideas")
    texts = sorted(p.read_text().strip() for p in inbox.iterdir())
    check("W7 own ideas filed, prefix cut, theirs and chatter not", texts,
          ["prefixed elsewhere", "self chat thought"])
    check("W7 no dot-file left", [p.name for p in inbox.iterdir() if p.name.startswith(".")], [])
    rc, out, _ = run("ideas")
    check("W7 a second run files nothing new", (rc, "0 ideas filed" in out), (0, True))
    shutil.rmtree(T / "state")
    for p in inbox.iterdir():
        p.unlink()
    rc, out, _ = run("ideas", "--backfill", "1")
    check("W7 --backfill 1 files the newest", [p.read_text().strip() for p in inbox.iterdir()],
          ["prefixed elsewhere"])
    (cfgdir / "whatsapp-rig" / "config.json").write_text("{not json")
    rc, _, err = run("ideas")
    check("W7 a config that does not read refused", (rc, "does not read" in err), (2, True))
    (cfgdir / "whatsapp-rig" / "config.json").write_text(json.dumps(
        {"send": KEYS, "ideas": {"inbox": str(inbox), "chats": "self"}}))
    rc, _, err = run("ideas")
    check("W7 chats not a list refused", rc, 2)

    # W8 — the store changed shape, or is missing
    c = sqlite3.connect(base / "ChatStorage.sqlite")
    c.execute("alter table ZWAMESSAGE rename column ZTEXT to ZBODY")
    c.commit()
    c.close()
    rc, _, err = run("chats")
    check("W8 a dropped column named", (rc, "ZWAMESSAGE lacks ZTEXT" in err), (2, True))
    rc, out, _ = run("check", WHATSAPP_RIG_WHATSAPP_DIR=str(T / "nowhere"))
    check("W8 no store: check fails", (rc, "FAIL  the store" in out), (1, True))

    run_landing_cases(T, now, stubs, opener, osa, run)
    run_job_cases(T, now, stubs, run)
    run_intent_cases(T, now, stubs, run)
    run_book_cases(T, now, run)


def run_book_cases(T, now, run):
    """Book activation, legacy compatibility, scope subtraction and the actual send boundary."""
    base = T / "book-store"
    make_store(base, now)
    cfg = T / "book-config"
    (cfg / "comms").mkdir(parents=True)
    (cfg / "whatsapp-rig").mkdir()
    legacy = cfg / "whatsapp-rig/config.json"
    legacy.write_text(json.dumps({"send": {"road": "intent", "unattended_to": ["Twin"]}}))
    path = cfg / "comms/book.json"
    book = {"v": 1, "accounts": [], "contacts": []}
    env = {"REGATTA_CONFIG": str(cfg), "REGATTA_STATE": str(T / "book-state"),
           "WHATSAPP_RIG_WHATSAPP_DIR": str(base), "CLAUDE_REPOS_JSON": str(T / "book-registry")}
    regpath = Path(env["CLAUDE_REPOS_JSON"])
    regpath.write_text('{"repos": {}, "scopes": {}}')

    def w(*args, **extra):
        path.write_text(json.dumps(book))
        return run(*args, **dict(env, **extra))

    rc, out, err = w("chats", "--json")
    check("B1 empty book keeps all legacy chats", (rc, len(json.loads(out))), (0, 7))
    rc, out, err = w("check")
    contains("B1 check names migration", out, "owed  not on the book: comms migrate --check")
    rc, out, err = w("chats", "--unlisted")
    check("B1 unlisted before migration says why", (rc, "not on the book yet" in err), (2, True))
    # Before migration a fault outside the shared book changes nothing (the landing's promise).
    regpath.write_text("{")
    rc, out, err = w("chats", "--json")
    check("B0 torn registry keeps legacy reach", (rc, len(json.loads(out)) if rc == 0 else 0), (0, 7))
    other = T / "book-other"
    (other / ".regatta").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(other)], check=True)
    (T / "book-elsewhere.json").write_text('{"v": 1, "scope": "other", "accounts": [], "contacts": []}')
    (other / ".regatta" / "comms.json").symlink_to(T / "book-elsewhere.json")
    regpath.write_text(json.dumps({"repos": {}, "scopes": {"other": {"confidential": True, "repos": [str(other)]}}}))
    rc, out, err = w("chats", "--json")
    check("B0 another scope's bad book keeps legacy reach", (rc, len(json.loads(out)) if rc == 0 else 0), (0, 7))
    regpath.write_text('{"repos": {}, "scopes": {}}')
    book["accounts"] = [{"id": "whatsapp", "rig": "WhatsApp ", "scopes": ["public"], "read": "listed"}]
    check("B0 a near-miss rig never restores legacy reach", w("chats")[0], 2)
    account = {"id": "whatsapp", "rig": "whatsapp", "scopes": ["public"], "read": "listed"}
    contact = {"name": "Ada Example", "scopes": ["public"], "send": "confirm", "handles": {"whatsapp": "Ada"}}
    book.update(accounts=[account], contacts=[contact])
    rc, out, err = w("chats", "--json")
    check("B2 listed chats plus self", (rc, {r["id"] for r in json.loads(out)}), (0, {1, 5}))
    rc, out, err = w("chats", "--unlisted", "--match", "Twin", "--json")
    check("B2 unlisted discovery", (rc, {r["id"] for r in json.loads(out)}), (0, {6, 7}))
    for ref in ("Ada Example", "Ada", "#1"):
        check("B2 reads contact, stored name and id", w("read", "--chat", ref)[0], 0)
    for ref in ("#6", "Twin", "Missing"):
        rc, out, err = w("read", "--chat", ref)
        check("B2 unlisted or missing same refusal", (rc, "no such chat" in err), (2, True))
    # `self` and `#N` are the rig's own refs: a contact named after one never captures it.
    for name, ref in (("Self", "self"), ("#5", "#5")):
        book["contacts"] = [contact, dict(contact, name=name)]
        rc, out, err = w("send", "--to", ref, "hello", "--dry-run", CLAUDE_CODE_SESSION_ATTENDED="1")
        check("B2 %s stays yourself" % ref, (rc, "yourself" in out, "Ada" in out), (0, True, False))
    book["contacts"] = [contact]
    check("B3 attended confirm uses existing send road", w("send", "--to", "Ada Example", "hello", "--dry-run",
                                                           CLAUDE_CODE_SESSION_ATTENDED="1")[0], 0)
    check("B3 unattended confirm refused", w("send", "--to", "#1", "hello", "--dry-run", REGATTA_UNATTENDED="1")[0], 2)
    contact["send"] = "auto"
    check("B3 auto ignores legacy unattended list", w("send", "--to", "#1", "hello", "--dry-run", REGATTA_UNATTENDED="1")[0], 0)
    contact["send"] = "confirm"
    rc, out, err = w("send", "--to", "#1", "hello", "--dry-run", WHATSAPP_RIG_SCHEDULED="1")
    check("B3 scheduled marker also refuses confirm", (rc, "confirm on a messenger" in err), (2, True))
    contact["send"] = "auto"
    # A handle two store chats share lists neither: the contact is named by no single chat.
    book["contacts"] = [contact, {"name": "Twin", "scopes": ["public"], "send": "auto", "handles": {"whatsapp": "Twin"}}]
    rc, out, err = w("chats", "--json")
    check("B3 twins stay unlisted", (rc, {6, 7} & {r["id"] for r in json.loads(out)}), (0, set()))
    rc, out, err = w("send", "--to", "#7", "hello", "--dry-run", REGATTA_UNATTENDED="1")
    check("B3 twin never auto-sent", (rc, "no such chat" in err), (2, True))
    book["contacts"] = [contact]
    # B3g — a group send.groups names, under the book: listed only by a contact under its own name; check says owed
    saved_legacy = legacy.read_text()
    legacy.write_text(json.dumps({"send": {"road": "intent", "unattended_to": ["Twin"], "groups": ["Harbour crew"]}}))
    rc, out, err = w("check")
    contains("B3g check owes a named group the book does not list", out, "owed  #2 Harbour crew is not on the comms book")
    rc, out, err = w("send", "--to", "#2", "hello crew", "--dry-run", CLAUDE_CODE_SESSION_ATTENDED="1")
    check("B3g an unlisted named group is refused", (rc, "no such" in err), (2, True))
    crew = {"name": "Harbour crew", "scopes": ["public"], "send": "confirm", "handles": {"whatsapp": "Harbour crew"}}
    book["contacts"] = [contact, crew]
    rc, out, err = w("check")
    contains("B3g a contact under the group's name lists it", out, "is not on the comms book", present=False)
    rc, out, err = w("send", "--to", "Harbour crew", "hello crew", "--dry-run", CLAUDE_CODE_SESSION_ATTENDED="1")
    check("B3g an attended confirm group send passes its dry run", (rc, "(group)" in out), (0, True))
    rc, out, err = w("send", "--to", "#2", "hello crew", "--dry-run", REGATTA_UNATTENDED="1")
    check("B3g an unattended caller is refused a confirm group", (rc, "confirm on a messenger" in err), (2, True))
    crew["send"] = "auto"  # the book's gate is a person's: send.unattended_to (Twin) does not name the group
    rc, out, err = w("send", "--to", "#2", "hello crew", "--dry-run", REGATTA_UNATTENDED="1")
    check("B3g an auto group contact sends unattended", (rc, "(group)" in out), (0, True))
    crew["send"] = "confirm"
    run_book_group_cases(base, book, env, legacy, contact, crew, w)
    legacy.write_text(saved_legacy)
    book["contacts"] = [contact]
    account["read"] = "all"
    check("B4 read all", w("read", "--chat", "#6")[0], 0)
    check("B4 all never widens send", w("send", "--to", "#6", "hello", "--dry-run", CLAUDE_CODE_SESSION_ATTENDED="1")[0], 2)
    account["read"] = "typo"
    check("B4 bad read narrows to listed", w("read", "--chat", "#6")[0], 2)
    account["read"] = "all"
    account["cap"] = 0
    check("B4 auto cap holds", w("send", "--to", "#1", "hello", "--dry-run", REGATTA_UNATTENDED="1")[0], 2)
    account["cap"] = 1
    # A real stand-in send consumes the comms cap, including exit 3's uncertain delivery.
    rc, out, err = w("send", "--to", "#1", "book proof", REGATTA_UNATTENDED="1", SC_PLAY="1")
    check("B5 stand-in send proved", rc, 0)
    check("B5 next auto send meets disk cap", w("send", "--to", "#1", "again", "--dry-run", REGATTA_UNATTENDED="1")[0], 2)
    account["cap"] = 10
    # A confidential handle overrides the shared handle even on read=all.
    anchor = T / "book-sealed"
    anchor.mkdir()
    subprocess.run(["git", "init", "-q", str(anchor)], check=True)
    (anchor / ".regatta").mkdir()
    scopepath = anchor / ".regatta/comms.json"
    scopepath.write_text(json.dumps({"v": 1, "scope": "sealed", "accounts": [], "contacts": [
        {"name": "Private Person", "scopes": ["sealed"], "send": "confirm", "handles": {"whatsapp": "Ada"}}]}))
    scopepath.chmod(0o600)
    (anchor / ".git/info/exclude").write_text("/.regatta/comms.json\n")
    regpath.write_text(json.dumps({"repos": {}, "scopes": {"sealed": {"confidential": True, "repos": [str(anchor)]}}}))
    rc, out, err = w("chats", "--json")
    check("B6 hidden scope subtracted from all", (rc, 1 in {r["id"] for r in json.loads(out)}), (0, False))
    for ref in ("#1", "Missing"):
        rc, out, err = w("read", "--chat", ref)
        check("B6 hidden and missing same refusal", (rc, "no such chat" in err), (2, True))
    check("B6 confidential caller sends to none", w("send", "--self", "hello", "--dry-run", cwd=anchor)[0], 2)
    # A closed scope contact still hides its chat: an owner's typo must not open it.
    scopepath.write_text(json.dumps({"v": 1, "scope": "sealed", "accounts": [], "contacts": [
        {"name": "Private Person", "kind": "robot", "scopes": ["sealed"], "send": "confirm",
         "handles": {"whatsapp": "Ada"}}]}))
    rc, out, err = w("chats", "--json")
    check("B6 closed scope contact still hides", (rc, 1 in {r["id"] for r in json.loads(out)}), (0, False))
    # A scope's checkout reached through a link whose target moved is unreadable, never "not on
    # this host": its handles would drop out, and read=all would open its chats.
    sealed_link = T / "book-sealed-link"
    sealed_link.symlink_to(anchor)
    regpath.write_text(json.dumps({"repos": {}, "scopes": {"sealed": {"confidential": True, "repos": [str(sealed_link)]}}}))
    rc, out, err = w("chats", "--json")
    check("B6 linked scope checkout still hides", (rc, 1 in {r["id"] for r in json.loads(out)}), (0, False))
    anchor.rename(T / "book-sealed-aside")
    try:
        rc, out, err = w("chats", "--json")
    finally:
        (T / "book-sealed-aside").rename(anchor)
    check("B6 dangling scope checkout refuses", (rc, "does not read" in err, "Ada" in out), (2, True, False))
    regpath.write_text(json.dumps({"repos": {}, "scopes": {"sealed": {"confidential": True, "repos": [str(anchor)]}}}))
    # decide must judge the chat's own contact, never a same-named entry of the caller's scope.
    saved_accounts = book["accounts"]
    book["accounts"] = []
    scopepath.write_text(json.dumps({"v": 1, "scope": "sealed", "accounts": [
        {"id": "wa-sealed", "rig": "whatsapp", "scopes": ["sealed"]}], "contacts": [
        {"name": "Ada Example", "scopes": ["sealed"], "send": "auto", "handles": {"whatsapp": "Ada L"}}]}))
    rc, out, err = w("send", "--to", "#1", "hello", "--dry-run", REGATTA_UNATTENDED="1", cwd=anchor)
    check("B6 a namesake's policy never sends", (rc, "names another entry" in err), (2, True))
    book["accounts"] = saved_accounts
    scopepath.write_text(json.dumps({"v": 1, "scope": "sealed", "accounts": [], "contacts": []}))
    # B6g — a named group another scope's book holds reads as absent in check, as in chats, read and send
    saved_legacy = legacy.read_text()
    legacy.write_text(json.dumps({"send": {"road": "intent", "unattended_to": ["Twin"], "groups": ["#2"]}}))
    scopepath.write_text(json.dumps({"v": 1, "scope": "sealed", "accounts": [], "contacts": [
        {"name": "Harbour crew", "scopes": ["sealed"], "send": "confirm", "handles": {"whatsapp": "Harbour crew"}}]}))
    rc, out, err = w("check")
    check("B6g check outside the scope names no hidden group", "Harbour crew" in out + err, False)
    contains("B6g ... and reads its entry as a missing chat's", out, "owed  send.groups' '#2' does not resolve (no chat #2)")
    rc, out, err = w("send", "--to", "#2", "x", "--dry-run", CLAUDE_CODE_SESSION_ATTENDED="1")
    check("B6g a send to it is the missing chat's refusal", (rc, "no such chat" in err), (2, True))
    rc, out, err = w("check", cwd=anchor)
    contains("B6g inside the scope check names it", out, "ok    group sends: #2 Harbour crew")
    # the same by the group's id: renamed, it stays the scope's, and no caller outside proposes it
    scopepath.write_text(json.dumps({"v": 1, "scope": "sealed", "accounts": [], "contacts": [
        {"name": "Quiet crew", "kind": "group", "scopes": ["sealed"], "send": "confirm",
         "handles": {"whatsapp": "group:" + hashlib.sha256(J_GROUP.encode()).hexdigest()[:12]}}]}))
    rc, out, err = w("check")
    check("B8g a scope's group by id is hidden outside it", ("Harbour crew" in out + err, "no chat #2" in out), (False, True))
    errs = [w("propose", "--chat", ref, CLAUDE_CODE_SESSION_ATTENDED="1")[2] for ref in ("#2", "#99")]
    check("B8g ... and proposing it reads as a missing chat", (errs[0] == errs[1], "no such chat" in errs[0]), (True, True))
    contains("B8g ... while inside the scope check names it", w("check", cwd=anchor)[1], "ok    group sends: #2 Harbour crew")
    # a hidden chat of the same name neither blocks nor shows through a proposal by name
    twin = sqlite3.connect(base / "ChatStorage.sqlite")
    was_name = twin.execute("select ZPARTNERNAME from ZWACHATSESSION where Z_PK = 6").fetchone()[0]
    twin_jid = twin.execute("select ZCONTACTJID from ZWACHATSESSION where Z_PK = 6").fetchone()[0]
    twin.execute("update ZWACHATSESSION set ZPARTNERNAME = 'Harbour crew', ZCONTACTJID = '15550000990-1' || ? where Z_PK = 6", (AT + "g.us",))
    twin.commit()
    rc, out, err = w("propose", "--chat", "Harbour crew", CLAUDE_CODE_SESSION_ATTENDED="1")
    check("B8g ... nor shows through a visible group of its name", (rc, ": #6 as the contact Harbour crew" in out, err), (0, True, ""))
    twin.execute("update ZWACHATSESSION set ZPARTNERNAME = ?, ZCONTACTJID = ? where Z_PK = 6", (was_name, twin_jid))
    twin.commit()
    twin.close()
    shutil.rmtree(Path(env["REGATTA_STATE"]) / "comms", ignore_errors=True)
    scopepath.write_text(json.dumps({"v": 1, "scope": "sealed", "accounts": [], "contacts": []}))
    rc, out, err = w("propose", "--chat", "#2", cwd=anchor, CLAUDE_CODE_SESSION_ATTENDED="1")
    check("B8g a confidential caller proposes nothing to the public account", (rc, "read only" in err), (2, True))
    regpath.write_text(json.dumps({"repos": {}, "scopes": {
        "sealed": {"confidential": True, "repos": [str(anchor)]}, "other": {"confidential": True, "repos": [str(anchor)]}}}))
    scopepath.rename(T / "book-scope-aside")
    rc, out, err = w("propose", "--chat", "#2", cwd=anchor, CLAUDE_CODE_SESSION_ATTENDED="1")
    check("B8g a mixed caller proposes nothing", (rc, "read only" in err), (2, True))
    (T / "book-scope-aside").rename(scopepath)
    regpath.write_text(json.dumps({"repos": {}, "scopes": {"sealed": {"confidential": True, "repos": [str(anchor)]}}}))
    # a scope's own contact stands before a shared one, by name beside the id: its account still sends
    saved_accounts, book["accounts"] = book["accounts"], []
    book["contacts"] = [contact, {"name": "The crew", "kind": "group", "scopes": ["public"], "send": "confirm",
                                  "handles": {"whatsapp": "group:" + hashlib.sha256(J_GROUP.encode()).hexdigest()[:12]}}]
    scopepath.write_text(json.dumps({"v": 1, "scope": "sealed", "accounts": [
        {"id": "wa-sealed", "rig": "whatsapp", "scopes": ["sealed"]}], "contacts": [
        {"name": "Our crew", "scopes": ["sealed"], "send": "confirm", "handles": {"whatsapp": "Harbour crew"}}]}))
    for ref in ("Our crew", "#2"):
        rc, out, err = w("send", "--to", ref, "hello", "--dry-run", cwd=anchor, CLAUDE_CODE_SESSION_ATTENDED="1")
        check("B8g a scope's contact of the group stands before a shared one (%s)" % ref, (rc, "(group)" in out), (0, True))
    # its confirm contact keeps its confirm beside a shared contact of the same name
    shared_group = book["contacts"][1]
    book["contacts"] = [contact, {"name": "Harbour crew", "scopes": ["public"], "send": "auto",
                                  "handles": {"whatsapp": "Harbour skipper"}}]
    scopepath.write_text(json.dumps({"v": 1, "scope": "sealed", "accounts": [
        {"id": "wa-sealed", "rig": "whatsapp", "scopes": ["sealed"]}], "contacts": [
        {"name": "Harbour crew", "scopes": ["sealed"], "send": "confirm", "handles": {"whatsapp": "Harbour crew"}},
        dict(shared_group, name="Ours", scopes=["sealed"], send="auto")]}))
    rcs = [w("send", "--to", ref, "hello", "--dry-run", cwd=anchor, REGATTA_UNATTENDED="1")[0] for ref in ("Harbour crew", "Ours")]
    check("B8g ... and a shared namesake never lifts its confirm", rcs, [2, 0])
    book["contacts"] = [contact, shared_group]
    scopepath.write_text(json.dumps({"v": 1, "scope": "sealed", "accounts": [
        {"id": "wa-sealed", "rig": "whatsapp", "scopes": ["sealed"]}], "contacts": [
        {"name": "Our crew", "scopes": ["sealed"], "send": "confirm", "handles": {"whatsapp": "Harbour crew"}}]}))
    # a scope's proposals are kept on its berths alone, so this host is made one
    (cfg / "wharf-runs").mkdir()
    (cfg / "wharf-runs/host").write_text("mac-a\n")
    sealed_reg = regpath.read_text()
    regpath.write_text(json.dumps({"repos": {}, "scopes": {
        "sealed": {"confidential": True, "repos": [str(anchor)], "berths": ["mac-a"]}}}))
    rc, out, err = w("propose", "--chat", "#2", "--name", "Ours", cwd=anchor, CLAUDE_CODE_SESSION_ATTENDED="1")
    check("B8g ... and the scope proposes its own beside it", (rc, "proposed p-" in out, err), (0, True, ""))
    regpath.write_text(sealed_reg)
    shutil.rmtree(cfg / "wharf-runs")
    shutil.rmtree(anchor / ".regatta/comms-state", ignore_errors=True)
    book["accounts"], book["contacts"] = saved_accounts, [contact]
    scopepath.write_text(json.dumps({"v": 1, "scope": "sealed", "accounts": [], "contacts": []}))
    # a hidden person chat send.groups names reads as a missing one: neither its row nor its kind
    legacy.write_text(json.dumps({"send": {"road": "intent", "unattended_to": ["Twin"], "groups": ["#4"]}}))
    scopepath.write_text(json.dumps({"v": 1, "scope": "sealed", "accounts": [], "contacts": [
        {"name": "Linus Private", "scopes": ["sealed"], "send": "confirm", "handles": {"whatsapp": "Linus"}}]}))
    rc, out, err = w("check")
    check("B6g a hidden chat in send.groups is not named", ("person" in out + err, "no chat #4" in out), (False, True))
    # ... and holds no other group: a listed group still sends beside it, and the send names it as a missing one
    legacy.write_text(json.dumps({"send": {"road": "intent", "unattended_to": ["Twin"], "groups": ["#4", "Harbour crew", "#99"]}}))
    book["contacts"] = [contact, {"name": "Harbour crew", "scopes": ["public"], "send": "confirm",
                                  "handles": {"whatsapp": "Harbour crew"}}]
    rc, out, err = w("check")
    check("B6g a hidden entry's line is a missing entry's", ("owed  send.groups' '#4' does not resolve (no chat #4)" in out,
          "owed  send.groups' '#99' does not resolve (no chat #99)" in out, "ok    group sends: #2 Harbour crew" in out),
          (True, True, True))
    rc, out, err = w("send", "--to", "Harbour crew", "hello crew", "--dry-run", CLAUDE_CODE_SESSION_ATTENDED="1")
    check("B6g a listed group sends beside a hidden entry", (rc, "(group)" in out, "person" in out + err), (0, True, False))
    book["contacts"] = [contact]
    legacy.write_text(saved_legacy)
    scopepath.write_text(json.dumps({"v": 1, "scope": "sealed", "accounts": [], "contacts": []}))
    run_book_twin_cases(base, book, env, legacy, contact, scopepath, anchor, w)
    # A dry run of an auto send judges the cap and writes nothing, the ledger's folder included.
    dry_state = T / "book-drystate"
    dry_state.mkdir()
    rc, out, err = w("send", "--to", "#1", "dry proof", "--dry-run", REGATTA_UNATTENDED="1", REGATTA_STATE=str(dry_state))
    check("B5 auto dry run writes no state", (rc, sorted(os.listdir(dry_state))), (0, []))
    if os.geteuid() != 0:  # root writes through any mode
        # The cap is read from the ledger: an auto send waits until its row can be written,
        # and a ledger error after a send never replaces that send's exit code.
        ro = T / "book-rostate"
        ro.mkdir()
        ro.chmod(0o500)
        rc, out, err = w("send", "--to", "#1", "ledger proof", REGATTA_UNATTENDED="1", SC_PLAY="1", REGATTA_STATE=str(ro))
        check("B5 unwritable ledger holds an auto send", (rc, "cannot be written" in err), (2, True))
        rc, out, err = w("send", "--self", "ledger proof", REGATTA_UNATTENDED="1", SC_PLAY="1", REGATTA_STATE=str(ro))
        ro.chmod(0o700)
        check("B5 unwritable ledger keeps the send's code", (rc, "Traceback" in err, "never retry" in err), (0, False, True))
    # An invalid account closes the rig instead of bringing back legacy reads.
    account["scopes"] = []
    check("B7 closed account cannot fall back", w("chats")[0], 2)
    account["scopes"] = ["public"]
    # A shared book that is a link whose target is gone is unreadable, never "no book".
    path.unlink()
    path.symlink_to(T / "book-gone" / "book.json")
    rc, out, err = run("chats", **env)
    check("B7 dangling book link refuses", (rc, "does not read" in err), (2, True))
    # A book whose folder cannot be read, or is no folder, is unreadable, never "no book".
    if os.geteuid() != 0:  # root reads through any mode
        path.parent.chmod(0)
        try:
            rc, out, err = run("chats", **env)
        finally:
            path.parent.chmod(0o700)
        check("B7 unreadable book folder refuses", (rc, "does not read" in err), (2, True))
    folder = path.parent
    folder.rename(T / "book-comms-aside")
    folder.write_text("")
    try:
        rc, out, err = run("chats", **env)
    finally:
        folder.unlink()
        (T / "book-comms-aside").rename(folder)
    check("B7 a file where the book folder stands refuses", (rc, "does not read" in err), (2, True))
    path.unlink()
    # The config dir itself a link to an overlay folder that moved: the same refusal.
    path.write_text(json.dumps(book))
    cfg_link = T / "book-config-link"
    cfg_link.symlink_to(cfg)
    check("B7 linked config dir reads the book", run("chats", **dict(env, REGATTA_CONFIG=str(cfg_link)))[0], 0)
    moved = T / "book-config-moved"
    cfg.rename(moved)
    try:
        rc, out, err = run("chats", **dict(env, REGATTA_CONFIG=str(cfg_link)))
    finally:
        moved.rename(cfg)
    check("B7 dangling config dir link refuses", (rc, "does not read" in err), (2, True))
    path.write_text("{")
    check("B7 torn book refuses", run("chats", **env)[0], 2)
    rc, out, err = run("check", **env)
    check("B7 check reports torn book", (rc, "FAIL  the shared comms book does not read" in out), (1, True))
    regpath.write_text("{")
    check("B7 torn registry refuses", w("chats")[0], 2)


def run_book_twin_cases(base, book, env, legacy, contact, scopepath, anchor, w):
    """Two chats of one name under the digest listing: a contact reaches its own chat or none (B9 cases)."""
    digest = "group:" + hashlib.sha256(J_GROUP.encode()).hexdigest()[:12]
    account, was_read = book["accounts"][0], book["accounts"][0].get("read")
    saved, saved_send, saved_contacts = legacy.read_text(), contact["send"], book["contacts"]
    legacy.write_text(json.dumps({"send": {"road": "intent", "groups": ["#2"]}}))
    account["read"], contact["send"] = "listed", "auto"
    by_id = {"name": "The crew", "kind": "group", "scopes": ["public"], "send": "auto", "handles": {"whatsapp": digest}}
    db = sqlite3.connect(base / "ChatStorage.sqlite")
    was = db.execute("select ZPARTNERNAME, ZCONTACTJID, Z_PK from ZWACHATSESSION").fetchall()

    def name(row, text, jid=None):
        db.execute("update ZWACHATSESSION set ZPARTNERNAME = ?, ZCONTACTJID = coalesce(?, ZCONTACTJID) where Z_PK = ?", (text, jid, row))
        db.commit()

    def reset():
        db.executemany("update ZWACHATSESSION set ZPARTNERNAME = ?, ZCONTACTJID = ? where Z_PK = ?", was)
        db.commit()

    def send(ref, **extra):
        rc, out, err = w("send", "--to", ref, "private words", "--dry-run", REGATTA_UNATTENDED="1", **extra)
        return rc, "(group)" in out, "no such chat" in err

    refused = (2, False, True)
    # a person's contact never reaches a group spelled exactly like its handle
    for person in ("ada", "\u200eAda"):
        name(1, person)
        name(2, "Ada")
        book["contacts"] = [contact, by_id]
        check("B9 a person's name never sends to a group of it (%r)" % person, send("Ada Example"), refused)
        rc, out, _ = w("read", "--chat", "Ada Example")
        check("B9 ... nor reads it", (rc, "who has the keys" in out), (2, False))
        check("B9 ... nor does the bare chat name", send("Ada"), refused)
        check("B9 ... and the group is sent to by its own contact", send("The crew"), (0, True, False))
    reset()
    # a placeholder is no chat's name, whichever group shows it
    book["contacts"] = [contact, by_id]
    for text, shown in ((None, "(unnamed)"), ("+1 555 000 0000", "(number hidden)")):
        name(2, text)
        check("B9 %s names no chat to send to" % shown, send(shown), refused)
        check("B9 ... while its #N does", send("#2"), (0, True, False))
    reset()
    # a chat another scope hides by its id is no twin of a visible one
    twin_jid = "15550000990-1" + AT + "g.us"
    scopepath.write_text(json.dumps({"v": 1, "scope": "sealed", "accounts": [], "contacts": [
        {"name": "Quiet crew", "kind": "group", "scopes": ["sealed"], "send": "confirm", "handles": {"whatsapp": digest}}]}))
    book["contacts"] = [contact, {"name": "Harbour crew", "scopes": ["public"], "send": "auto",
                                  "handles": {"whatsapp": "Harbour crew"}}]
    name(6, "Harbour crew", twin_jid)
    legacy.write_text(json.dumps({"send": {"road": "intent", "groups": ["#6"]}}))
    ids = {r["id"] for r in json.loads(w("chats", "--json")[1])}
    check("B9 a visible group stays listed beside a hidden one of its name", (6 in ids, 2 in ids), (True, False))
    contains("B9 ... check owes nothing for it", w("check")[1], "is not on the comms book", present=False)
    check("B9 ... it reads", w("read", "--chat", "Harbour crew")[0], 0)
    check("B9 ... and sends, by name and by #N", (send("Harbour crew"), send("#6")), ((0, True, False), (0, True, False)))
    book["contacts"] = [contact, dict(by_id, handles={"whatsapp": "group:" + hashlib.sha256(twin_jid.encode()).hexdigest()[:12]})]
    check("B9 ... and by its bare name where its id lists it", send("Harbour crew"), (0, True, False))
    reset()
    name(2, "Ada")
    check("B9 a hidden group of a person's name leaves the person reached",
          (send("Ada Example"), w("read", "--chat", "Ada Example")[0]), ((0, False, False), 0))
    reset()
    # inside a scope, its contact that only shares the name leaves a group the shared book lists by id
    name(1, "Crew")
    name(2, "Crew")
    accounts, book["accounts"] = book["accounts"], []
    book["contacts"] = [by_id]
    scopepath.write_text(json.dumps({"v": 1, "scope": "sealed", "accounts": [
        {"id": "wa-sealed", "rig": "whatsapp", "scopes": ["sealed"]}], "contacts": [
        {"name": "Crew mate", "scopes": ["sealed"], "send": "confirm", "handles": {"whatsapp": "Crew"}}]}))
    for ref in ("The crew", "#2"):
        rc, out, err = w("read", "--chat", ref, cwd=anchor)
        check("B9 a scope's contact of the name alone unlists no group (%s)" % ref, (rc, "who has the keys" in out), (0, True))
    check("B9 ... and its own name, on two chats, reads neither", w("read", "--chat", "Crew mate", cwd=anchor)[0], 2)
    reset()
    db.close()
    book["accounts"], book["contacts"], contact["send"] = accounts, saved_contacts, saved_send
    if was_read is None:
        account.pop("read")
    else:
        account["read"] = was_read
    legacy.write_text(saved)
    scopepath.write_text(json.dumps({"v": 1, "scope": "sealed", "accounts": [], "contacts": []}))


def run_book_group_cases(base, book, env, legacy, contact, crew, w):
    """S2 of whatsapp-group-send: a group lists by its id's digest, proposed by the rig (B8 cases)."""
    digest = "group:" + hashlib.sha256(J_GROUP.encode()).hexdigest()[:12]
    by_id = {"name": "The crew", "kind": "group", "scopes": ["public"], "send": "confirm", "handles": {"whatsapp": digest}}
    att, unatt = {"CLAUDE_CODE_SESSION_ATTENDED": "1"}, {"REGATTA_UNATTENDED": "1"}
    legacy.write_text(json.dumps({"send": {"road": "intent", "groups": [J_GROUP]}}))
    props = Path(env["REGATTA_STATE"]) / "comms"
    db = sqlite3.connect(base / "ChatStorage.sqlite")

    def rename(name, pk=2):
        db.execute("update ZWACHATSESSION set ZPARTNERNAME = ? where Z_PK = ?", (name, pk))
        db.commit()

    def listed():
        return {r["id"] for r in json.loads(w("chats", "--json")[1])}

    def dry(ref, who):
        rc, out, err = w("send", "--to", ref, "hello crew", "--dry-run", **who)
        return rc, "(group)" in out, "Traceback" in err

    def proposals():
        return [r for f in sorted(props.glob("*/proposals.json")) for r in json.loads(f.read_text())["proposals"]]

    # listed by its id: under its name, a new one, a twin's, none, and one comms reads as a number
    book["contacts"] = [contact, by_id]
    for name in ("Harbour crew", "Dock crew", "Twin", "", "Season 2025/2026"):
        rename(name)
        check("B8 a group now named %r stays listed by its id" % name, (2 in listed(), dry("#2", att)), (True, (0, True, False)))
        check("B8 ... and its contact's name sends to it", dry("The crew", att), (0, True, False))
        contains("B8 ... and check owes nothing", w("check")[1], "is not on the comms book", present=False)
    rename("Harbour crew")
    check("B8 an unattended caller is refused a confirm group listed by id", dry("#2", unatt)[0], 2)
    by_id["send"] = "auto"
    check("B8 an auto group listed by id sends unattended", dry("#2", unatt), (0, True, False))
    # both a name's contact and the id's: the id's policy stands
    book["contacts"] = [contact, by_id, crew]
    check("B8 the id's contact wins over the name's: auto over confirm", dry("#2", unatt), (0, True, False))
    check("B8 ... but a send by the confirm contact's own name keeps its confirm",
          (dry("Harbour crew", unatt)[0], dry("Harbour crew", att)), (2, (0, True, False)))
    by_id["send"], crew["send"] = "confirm", "auto"
    check("B8 ... and confirm over auto, by either contact's name", (dry("#2", unatt)[0], dry("Harbour crew", unatt)[0]), (2, 2))
    # a contact comms closed is no road by its name, whoever else lists a chat called the same
    by_id["send"], crew["send"] = "auto", "confirm"
    for why, shut in (("a twin", [crew, dict(crew, handles={"whatsapp": "Other"})]), ("a bad scope", [dict(crew, scopes=["nope"])])):
        book["contacts"] = [contact, by_id] + shut
        check("B8 a contact closed by %s sends to nobody by its name; the group's own contact does" % why,
              (dry("Harbour crew", unatt)[0], dry("Harbour crew", att)[0], dry("The crew", unatt), dry("#2", unatt)),
              (2, 2, (0, True, False), (0, True, False)))
    # nor is one with no whatsapp handle, whichever other channel it holds
    for handles, kind in (({"telegram": "harbour"}, "person"), ({"imessage": "group:0123456789ab"}, "group")):
        book["contacts"] = [contact, by_id, dict(crew, kind=kind, handles=handles)]
        check("B8 a contact on another channel alone (%s) lends its name to no unattended send" % kind,
              (dry("Harbour crew", unatt)[0], dry("Harbour crew", att), dry("The crew", unatt)), (2, (0, True, False), (0, True, False)))
    # a name contact beside the id's still finds its chat where only comms' folding matches the two
    book["contacts"] = [contact, by_id, crew]
    for name in ("Harbour  crew", "\u200eHarbour crew"):
        rename(name)
        check("B8 a name contact beside the id's reaches a group stored as %r" % name,
              (dry("Harbour crew", att), w("read", "--chat", "Harbour crew")[0]), ((0, True, False), 0))
    rename("Harbour crew")
    # an auto contact of an open scope the caller is not in is confirm for this caller, as comms judges it
    reg = Path(env["CLAUDE_REPOS_JSON"])
    was_reg = reg.read_text()
    reg.write_text('{"repos": {}, "scopes": {"client-a": {"repos": ["client-repo"]}}}')
    by_id["send"] = "auto"
    book["contacts"] = [contact, by_id, dict(crew, send="auto", scopes=["client-a"])]
    check("B8 another scope's auto contact, named, is no auto send; the group's own contact is",
          (dry("Harbour crew", unatt)[0], dry("Harbour crew", att), dry("The crew", unatt)), (2, (0, True, False), (0, True, False)))
    reg.write_text(was_reg)
    by_id["send"] = crew["send"] = "confirm"
    book["contacts"] = [contact, crew]
    check("B8 a name contact alone still lists", (2 in listed(), dry("Harbour crew", att)), (True, (0, True, False)))
    # the digest is no name: a chat that takes the text for its name is not the group, nor stands in for it
    book["contacts"] = [contact, by_id]
    rename(digest, 6)
    check("B8 a chat named as the digest is not listed", listed() & {2, 6}, {2})
    db.execute("update ZWACHATSESSION set ZREMOVED = 1 where Z_PK = 2")
    db.commit()
    rc, out, err = w("send", "--to", "The crew", "hello", "--dry-run", **att)
    check("B8 ... nor reached once the group is gone", (rc, "no such chat" in err), (2, True))
    db.execute("update ZWACHATSESSION set ZREMOVED = 0 where Z_PK = 2")
    rename("Twin", 6)
    book["contacts"] = [contact, by_id, dict(by_id, name="Crew two")]
    rc, out, err = w("check")
    contains("B8 two contacts holding the id list nothing, and check says so", out, "2 contacts hold its id")

    # propose: check names the verb, the proposal holds the digest and never the id, the book stays as it was
    book["contacts"] = [contact]
    contains("B8 check names the verb", w("check")[1], "whatsapp-rig propose --chat '#2', then the owner accepts it")
    was = json.dumps(book)
    rc, out, err = w("propose", "--chat", "#2", **att)
    rows = proposals()
    check("B8 propose records the group", (rc, [(r["name"], r["kind"], r["channel"], r["handle"], r["status"]) for r in rows]),
          (0, [("Harbour crew", "group", "whatsapp", digest, "waiting")]))
    check("B8 ... names the owner's accept", "comms contact accept %s" % rows[0]["id"] in out, True)
    check("B8 ... prints and keeps no group id", J_GROUP in out + err + json.dumps(rows), False)
    check("B8 ... and writes no book", (Path(env["REGATTA_CONFIG"]) / "comms/book.json").read_text(), was)
    rc, out, err = w("propose", "--chat", "Harbour crew", **att)
    check("B8 proposing it again keeps the one waiting row", (rc, len(proposals())), (0, 1))
    for label, extra in (("unattended", unatt), ("scheduled", dict(att, WHATSAPP_RIG_SCHEDULED="1"))):
        rc, out, err = w("propose", "--chat", "#2", "--name", "Other", **extra)
        check("B8 %s caller proposes no group" % label, (rc, "unattended" in err, len(proposals())), (2, True, 1))
    for ref in ("#1", "#5", "self"):
        rc, out, err = w("propose", "--chat", ref, **att)
        check("B8 %s is no group to propose" % ref, (rc, "only a group" in err), (2, True))
    for ref in ("#99", "Twin", "Missing"):
        rc, out, err = w("propose", "--chat", ref, **att)
        check("B8 %s is no single chat to propose" % ref, (rc, "no such chat, or more than one" in err), (2, True))
    # a name no contact can hold, or one held already, takes --name
    for name, held, why in (("", [], "no name a contact can hold"), ("Season 2025/2026", [], "a number or an address"),
                            ("grace", [], "another chat has that name"), ("#1", [], "the rig's own references"),
                            ("self", [], "the rig's own references"),
                            ("Harbour crew", [dict(crew, scopes=["nope"])], "a closed comms contact holds that name"),
                            ("Harbour crew", [{"name": "Harbour crew", "kind": "group", "scopes": ["public", "gone"],
                                               "handles": {"imessage": "group:0123456789ab"}}], "holds that name"),
                            ("Harbour crew", [dict(crew, handles={"whatsapp": "Harbour skipper"})], "holds that name")):
        rename(name)
        book["contacts"] = [contact] + held
        out = w("check")[1]
        check("B8 check asks a name of its own for %r" % name, ("propose --chat '#2' --name NAME" in out, why in out), (True, True))
        rc, out, err = w("propose", "--chat", "#2", **att)
        check("B8 ... and propose refuses without one", (rc, why in err, "--name" in err), (2, True, True))
    rc, out, err = w("propose", "--chat", "#2", "--name", "Night crew", **att)
    check("B8 ... and takes one", (rc, proposals()[-1]["name"]), (0, "Night crew"))
    # a group contact with no WhatsApp handle yet takes this one beside its others
    book["contacts"] = [contact, {"name": "Harbour crew", "kind": "group", "scopes": ["public"], "send": "confirm",
                                  "handles": {"imessage": "group:0123456789ab"}}]
    contains("B8 a namesake group on another channel needs no other name", w("check")[1], "propose --chat '#2', then")
    book["contacts"] = [contact, by_id]
    rc, out, err = w("propose", "--chat", "#2", **att)
    check("B8 a group listed by its id already is said so", (rc, "already: The crew" in out, len(proposals())), (0, True, 2))
    for held, why in (([by_id, dict(by_id, name="B crew")], "2 contacts hold its id"),
                      ([dict(by_id, scopes=["gone"])], "a closed comms contact holds its id")):
        book["contacts"] = [contact] + held
        rc, out, err = w("propose", "--chat", "#2", "--name", "Other", **att)
        check("B8 no proposal where %s, and check says the same" % why,
              (rc, why in err, why in w("check")[1], len(proposals())), (2, True, True, 2))
    book["contacts"] = [contact]
    db.execute("update ZWACHATSESSION set ZCONTACTJID = ? where Z_PK = 2", ("odd" + AT + "g.us",))
    db.commit()
    rc, out, err = w("propose", "--chat", "#2", **att)
    check("B8 a malformed group id is not proposed", (rc, "malformed" in err, len(proposals())), (2, True, 2))
    db.execute("update ZWACHATSESSION set ZCONTACTJID = ? where Z_PK = 2", (J_GROUP,))
    db.commit()
    accounts, book["accounts"] = book["accounts"], []
    rc, out, err = w("propose", "--chat", "#2", **att)
    check("B8 off the book there is nothing to propose to", (rc, "not on the comms book yet" in err), (2, True))
    book["accounts"] = accounts
    db.close()


def run_landing_cases(T: Path, now: float, stubs: Path, opener: Path, osa: Path, run):
    """W9 — the landing review's fixes, on a fresh store of their own."""
    import time
    base = T / "c9"
    make_store(base, now)
    cfg = T / "config9"
    (cfg / "whatsapp-rig").mkdir(parents=True)
    (cfg / "whatsapp-rig" / "config.json").write_text(json.dumps({"send": KEYS}))
    inbox = T / "inbox9"
    inbox.mkdir()
    state = T / "state9"
    env9 = {"WHATSAPP_RIG_WHATSAPP_DIR": str(base), "REGATTA_CONFIG": str(cfg), "REGATTA_STATE": str(state)}

    def r9(*args, **extra):
        e = dict(env9)
        e.update(extra)
        return run(*args, **e)

    def sql(q, *args):
        c = sqlite3.connect(base / "ChatStorage.sqlite")
        c.execute(q, args)
        c.commit()
        c.close()

    # a bare number is a name, never a row: a contact saved as "1" is not chat #1
    sql("update ZWACHATSESSION set ZPARTNERNAME = '1' where Z_PK = 6")
    rc, out, _ = r9("send", "--to", "1", "hi", "--dry-run")
    check("W9 a digit name reaches its own chat", (rc, "#6 1" in out, "Ada" in out), (0, True, False))
    rc, out, _ = r9("send", "--to", "#1", "hi", "--dry-run")
    check("W9 #1 is the row", (rc, "#1 Ada" in out), (0, True))

    # the keys road reads the send wait before the link opens: a bad one refuses with nothing opened
    marker = T / "keys-wait-opened"
    wait_open = stubs / "open-wait"
    wait_open.write_text("#!/bin/sh\ntouch '%s'\nexit 0\n" % marker)
    wait_open.chmod(0o755)
    for value in ("nan", "inf", "-1"):
        rc, _, err = r9("send", "--self", "x", WHATSAPP_RIG_OPEN=str(wait_open), WHATSAPP_RIG_SEND_WAIT=value)
        check("W9 keys road: SEND_WAIT=%s refuses before the link" % value,
              (rc, "nothing sent" in err, marker.exists()), (2, True, False))
    # an unproved keys record never stops the intake, whatever the send wait reads (its own store)
    wbase, wcfg, wstate, winbox = (T / n for n in ("cw-store", "cw-config", "cw-state", "cw-inbox"))
    make_store(wbase, now)
    add_message(wbase, 5, 1, "a fresh thought")
    (wcfg / "whatsapp-rig").mkdir(parents=True)
    winbox.mkdir()
    (wcfg / "whatsapp-rig" / "config.json").write_text(
        json.dumps({"send": KEYS, "ideas": {"inbox": str(winbox), "chats": ["self"]}}))
    (wstate / "whatsapp-rig").mkdir(parents=True)
    (wstate / "whatsapp-rig" / "sent.json").write_text(
        json.dumps([{"text": "a stray", "start": time.time() - 30, "jids": []}]))
    rc, _, err = run("ideas", "--dry-run", "--backfill", "10", WHATSAPP_RIG_WHATSAPP_DIR=str(wbase), REGATTA_CONFIG=str(wcfg),
                     REGATTA_STATE=str(wstate), WHATSAPP_RIG_SEND_WAIT="nan")
    check("W9 ideas reads a bad send wait as the default", (rc, "Traceback" in err), (0, False))

    # --last below 1 is refused, never the whole chat
    rc, _, err = r9("read", "--chat", "Ada", "--last", "0")
    check("W9 --last 0 refused", rc, 2)

    # a failed link never prints the number or the text
    bad_open = stubs / "open-bad"
    bad_open.write_text("#!/bin/sh\nprintf 'No application knows how to open URL %s\\n' \"$1\" >&2\nexit 1\n")
    bad_open.chmod(0o755)
    rc, out, err = r9("send", "--self", "secret words", WHATSAPP_RIG_OPEN=str(bad_open),
                      WHATSAPP_RIG_OSASCRIPT=str(osa))
    check("W9 a failed link refused", rc, 2)
    contains("W9 no number in the refusal", out + err, NUM, present=False)
    contains("W9 no text in the refusal", out + err, "secret", present=False)

    # the chat with yourself keyed by your private id: a send landing there is proved
    own_lid = "900000000000009" + AT + "lid"
    sql("update ZWACHATSESSION set ZCONTACTJID = ? where Z_PK = 5", own_lid)
    lid_open = stubs / "open-lid"
    lid_open.write_text(
        "#!/usr/bin/env python3\n"
        "import sys, sqlite3, time, urllib.parse\n"
        "q = urllib.parse.parse_qs(urllib.parse.urlparse(sys.argv[1]).query)\n"
        "c = sqlite3.connect(%r)\n"
        "c.execute('insert into ZWAMESSAGE (ZCHATSESSION, ZISFROMME, ZMESSAGEDATE, ZMESSAGETYPE, ZTEXT) values (5,1,?,0,?)', (time.time() - %d, q['text'][0]))\n"
        "c.commit()\n" % (str(base / "ChatStorage.sqlite"), EPOCH))
    lid_open.chmod(0o755)
    rc, out, _ = r9("send", "--self", "lid keyed", WHATSAPP_RIG_OPEN=str(lid_open), WHATSAPP_RIG_OSASCRIPT=str(osa))
    check("W9 a self chat under your private id proves", (rc, "proved in the store" in out), (0, True))

    # a store that stops reading after Return is "not proved" (3), never "refused" (2)
    break_osa = stubs / "osascript-break"
    break_osa.write_text(
        "#!/usr/bin/env python3\n"
        "import sqlite3\n"
        "c = sqlite3.connect(%r)\n"
        "c.execute('alter table ZWAMESSAGE rename column ZFROMJID to ZFROMX')\n"
        "c.commit()\n"
        "print('sent')\n" % str(base / "ChatStorage.sqlite"))
    break_osa.chmod(0o755)
    rc, out, _ = r9("send", "--to", "Ada", "x", WHATSAPP_RIG_OPEN=str(opener), WHATSAPP_RIG_OSASCRIPT=str(break_osa),
                    WHATSAPP_RIG_SEND_WAIT="2")
    check("W9 a store broken after Return is not proved", (rc, out.startswith("not proved: the store did not read")),
          (3, True))
    sql("alter table ZWAMESSAGE rename column ZFROMX to ZFROMJID")

    # the shape guard covers media captions and the contact store
    sql("alter table ZWAMEDIAITEM rename column ZTITLE to ZTITLEX")
    rc, _, err = r9("read", "--chat", "#2")
    check("W9 a dropped caption column named", (rc, "ZWAMEDIAITEM lacks ZTITLE" in err), (2, True))
    sql("alter table ZWAMEDIAITEM rename column ZTITLEX to ZTITLE")
    k = sqlite3.connect(base / "ContactsV2.sqlite")
    k.execute("alter table ZWAADDRESSBOOKCONTACT rename column ZLID to ZLIDX")
    k.commit()
    k.close()
    rc, _, err = r9("send", "--to", "Linus", "hi", "--dry-run")
    check("W9 a contact store change named, not 'private id only'",
          (rc, "ZWAADDRESSBOOKCONTACT lacks ZLID" in err, "private id only" in err), (2, True, False))

    # ideas: the rig's own sends are skipped, notes keep the message's time
    (cfg / "whatsapp-rig" / "config.json").write_text(json.dumps(
        {"send": KEYS, "ideas": {"inbox": str(inbox), "chats": ["self"]}}))
    rc, out, _ = r9("ideas")
    check("W9 ideas first run", rc, 0)
    rc, out, _ = r9("send", "--self", "build done, PR merged", WHATSAPP_RIG_OPEN=str(lid_open),
                    WHATSAPP_RIG_OSASCRIPT=str(osa))
    check("W9 a notice sent to self", rc, 0)
    old = time.time() - 90 * 86400
    add_message(base, 5, 1, "an old thought", when=old)
    rc, out, _ = r9("ideas")
    names = sorted(p.name for p in inbox.iterdir())
    texts = [p.read_text().strip() for p in sorted(inbox.iterdir())]
    check("W9 the rig's own send is not an idea", texts, ["an old thought"])
    check("W9 a note keeps the message's time", abs(next(inbox.iterdir()).stat().st_mtime - old) < 2, True)

    # an ideas chat that does not resolve refuses and keeps the cursor
    cur = state / "whatsapp-rig" / "ideas.json"
    before = cur.read_text()
    (cfg / "whatsapp-rig" / "config.json").write_text(json.dumps(
        {"send": KEYS, "ideas": {"inbox": str(inbox), "chats": ["self", "Nobody"]}}))
    add_message(base, 5, 1, "kept for later")
    rc, _, err = r9("ideas")
    check("W9 an unresolved ideas chat refused", (rc, "does not resolve" in err), (2, True))
    check("W9 the cursor kept", cur.read_text(), before)

    # a cursor that does not read refuses, never a first run that drops ideas
    (cfg / "whatsapp-rig" / "config.json").write_text(json.dumps(
        {"send": KEYS, "ideas": {"inbox": str(inbox), "chats": ["self"]}}))
    cur.write_text('{"aft')
    rc, _, err = r9("ideas")
    check("W9 a torn cursor refused", (rc, "does not read" in err), (2, True))
    cur.write_text("[3]")
    rc, _, err = r9("ideas")
    check("W9 a cursor of the wrong shape refused", rc, 2)
    cur.write_text(before)
    rc, out, _ = r9("ideas")
    check("W9 the kept idea filed once the chat resolves", (rc, "1 idea filed" in out), (0, True))
    check("W9 no dot-file left in state", [p.name for p in cur.parent.iterdir() if p.name.startswith(".")], [])

    # the owner's pick (2026-11-15): a cursor past the store's newest message (a rebuilt store)
    # refuses, never files nothing
    cur.write_text(json.dumps({"after": 480000}))
    add_message(base, 5, 1, "after a re-link")
    rc, _, err = r9("ideas")
    check("W9 a cursor past the store refused", (rc, "past the store's newest message" in err), (2, True))
    cur.write_text(before)

    # a name that is the number itself never prints: a chat, a group sender
    shaped = "\u202a+1 (555) 000\u20110042\u202c"
    sql("update ZWACHATSESSION set ZPARTNERNAME = ? where Z_PK = 6", shaped)
    sql("update ZWAGROUPMEMBER set ZCONTACTNAME = ?, ZFIRSTNAME = ? where Z_PK = 1", "+1 555-000-0043", None)
    rc, out, _ = r9("chats", "--json")
    names = [c["name"] for c in json.loads(out)]
    check("W9 a phone-shaped chat name hidden", ("(number hidden)" in names, "0042" in out), (True, False))
    rc, out, _ = r9("chats")
    contains("W9 the chats table hides it too", out, "0042", present=False)
    rc, out, _ = r9("read", "--chat", "#2", "--json")
    check("W9 a phone-shaped sender hidden", ("(number hidden)" in out, "0043" in out), (True, False))
    rc, out, _ = r9("send", "--to", "#6", "x", "--dry-run")
    check("W9 a send label hides it", (rc, "0042" in out), (0, False))
    sql("update ZWACHATSESSION set ZPARTNERNAME = ? where Z_PK = 6", "Studio 54")
    rc, out, _ = r9("chats", "--json")
    check("W9 a name with a few digits stays", "Studio 54" in out, True)

    run_round2_cases(T, base, cfg, inbox, state, stubs, osa, lid_open, r9, sql)


def run_round2_cases(T, base, cfg, inbox, state, stubs, osa, lid_open, r9, sql):
    """W10 — the landing's second review round."""
    import time
    cur = state / "whatsapp-rig" / "ideas.json"
    sent = state / "whatsapp-rig" / "sent.json"
    for f in inbox.iterdir():
        f.unlink()
    (cfg / "whatsapp-rig" / "config.json").write_text(json.dumps(
        {"send": KEYS, "ideas": {"inbox": str(inbox), "chats": ["self"]}}))
    cur.unlink()
    rc, _, _ = r9("ideas")
    check("W10 a fresh first run", rc, 0)

    # the chat with yourself as two rows (your number and your private id): ideas reads both
    sql("insert into ZWACHATSESSION values (8, ?, NULL, 0, ?, 0)", J_OWN, time.time() - EPOCH - 5)
    add_message(base, 5, 1, "thought in the lid self chat")
    add_message(base, 8, 1, "thought in the phone-id self chat")
    rc, out, _ = r9("ideas")
    texts = sorted(p.read_text().strip() for p in inbox.iterdir())
    check("W10 an idea in each self chat filed",
          (rc, texts), (0, ["thought in the lid self chat", "thought in the phone-id self chat"]))
    rc, out, _ = r9("check")
    check("W10 check lists both self chats", ("#5" in out and "#8" in out), True)

    # --backfill below 0 is refused; with a cursor it says it is ignored
    rc, _, err = r9("ideas", "--backfill", "-1", "--dry-run")
    check("W10 --backfill -1 refused", (rc, "--backfill takes 0 or more" in err), (2, True))
    rc, out, _ = r9("ideas", "--backfill", "5", "--dry-run")
    check("W10 --backfill with a cursor said ignored", (rc, "is ignored" in out), (0, True))

    # --limit below 1 is refused
    rc, _, _ = r9("chats", "--limit", "-2")
    check("W10 chats --limit -2 refused", rc, 2)

    # a broadcast chat is refused as one, never as "a private id only"
    sql("insert into ZWACHATSESSION values (9, 'status@broadcast', 'Status', 0, 0, 0)")
    rc, _, err = r9("send", "--to", "#9", "hi", "--dry-run")
    check("W10 a broadcast refused by its kind", (rc, "of kind broadcast" in err, "private id" in err), (2, True, False))

    # a proved send matches by its row only: the owner's later message in the same words is theirs
    rc, out, _ = r9("send", "--self", "done", WHATSAPP_RIG_OPEN=str(lid_open), WHATSAPP_RIG_OSASCRIPT=str(osa))
    check("W10 a notice proved", (rc, "proved in the store" in out), (0, True))
    add_message(base, 5, 1, "done", when=time.time() + 3600)
    for f in inbox.iterdir():
        f.unlink()
    rc, out, _ = r9("ideas")
    texts = [p.read_text().strip() for p in inbox.iterdir()]
    check("W10 the notice skipped, the owner's own 'done' filed", (rc, texts), (0, ["done"]))

    # an unproved send's text matches only inside its window and its own chat
    t0 = time.time() - 7200
    sent.write_text(json.dumps([{"text": "far gone", "start": t0, "pk": None, "jids": [J_OWN]},
                                {"text": "elsewhere", "start": time.time(), "pk": None, "jids": [J_FRIEND]}]))
    add_message(base, 5, 1, "far gone")
    add_message(base, 5, 1, "elsewhere")
    for f in inbox.iterdir():
        f.unlink()
    rc, out, _ = r9("ideas")
    texts = sorted(p.read_text().strip() for p in inbox.iterdir())
    check("W10 an unproved record past its window or in another chat skips nothing", texts, ["elsewhere", "far gone"])

    # the record is pruned by the cursor (a count cap guards only the file's size): what the cursor
    # passed goes, the rest stays
    top = json.loads(cur.read_text())["after"]
    rows = [{"text": "n%d" % i, "start": time.time(), "pk": i % top + 1, "jids": [J_OWN]} for i in range(250)]
    rows.append({"text": "pending", "start": time.time(), "pk": None, "jids": [J_OWN]})
    rows.append({"text": "ahead", "start": time.time(), "pk": top + 1000, "jids": [J_OWN]})
    sent.write_text(json.dumps(rows))
    add_message(base, 5, 1, "nudge")
    rc, out, _ = r9("ideas")
    left = sorted(r["text"] for r in json.loads(sent.read_text()))
    check("W10 the record pruned by the cursor", (rc, left), (0, ["ahead", "pending"]))

    # the proof's wait counts from the Return: a slow keystroke step still gets its read
    slow = stubs / "osascript-slow"
    slow.write_text("#!/bin/sh\nsleep 3\nprintf '%s\\n' sent\n")
    slow.chmod(0o755)
    rc, out, _ = r9("send", "--self", "slow box", WHATSAPP_RIG_OPEN=str(lid_open), WHATSAPP_RIG_OSASCRIPT=str(slow),
                    WHATSAPP_RIG_SEND_WAIT="2")
    check("W10 a slow keystroke step still proved", (rc, "proved in the store" in out), (0, True))

    # a second send of the same words a moment later is never proved by the first one's row
    rc, out, _ = r9("send", "--self", "twice", WHATSAPP_RIG_OPEN=str(lid_open), WHATSAPP_RIG_OSASCRIPT=str(osa))
    check("W10 the first 'twice' proved", (rc, "proved in the store" in out), (0, True))
    quiet = stubs / "open-quiet"
    quiet.write_text("#!/bin/sh\nexit 0\n")
    quiet.chmod(0o755)
    rc, out, _ = r9("send", "--self", "twice", WHATSAPP_RIG_OPEN=str(quiet), WHATSAPP_RIG_OSASCRIPT=str(osa),
                    WHATSAPP_RIG_SEND_WAIT="1")
    check("W10 the second 'twice' never proved by the first's row", (rc, out.startswith("not proved")), (3, True))

    # --to the chat with yourself takes --self's road: proved under every own id
    rc, out, _ = r9("send", "--to", "self", "by name", WHATSAPP_RIG_OPEN=str(lid_open), WHATSAPP_RIG_OSASCRIPT=str(osa))
    check("W10 --to self proved like --self", (rc, "sent to yourself" in out), (0, True))

    # the prefix cut ends where the match ended
    (cfg / "whatsapp-rig" / "config.json").write_text(json.dumps(
        {"send": KEYS, "ideas": {"inbox": str(inbox), "chats": [], "prefix": "Stra\u00dfe:"}}))
    for f in inbox.iterdir():
        f.unlink()
    add_message(base, 1, 1, "STRASSE: no match")
    add_message(base, 1, 1, "stra\u00dfe: plant trees")
    rc, out, _ = r9("ideas")
    texts = [p.read_text().strip() for p in inbox.iterdir()]
    check("W10 a prefix cut where its match ends", (rc, texts), (0, ["plant trees"]))

    # check's own id is your number: the private id alone cannot send --self
    pl = base / "Library" / "Preferences" / "group.net.whatsapp.WhatsApp.shared.plist"
    kept = pl.read_bytes()
    with open(pl, "wb") as f:
        plistlib.dump({"lid": "900000000000009" + AT + "lid"}, f)
    rc, out, _ = r9("check")
    check("W10 a private id alone is no own number", (rc, "no number in the app's preferences" in out), (1, True))

    # W11 — a preferences file plistlib refuses (the app's holds a year-0 date) is read through plutil,
    # one key at a time; without plutil the own id stays unknown, never a crash
    pl.write_bytes(b"bplist00 not a whole plist")
    plutil = T / "plutil-stub"
    plutil.write_text("#!/bin/sh\ncase \"$2\" in\n  OwnJabberID) printf '%%s\\n' '%s' ;;\n"
                      "  lid) printf '%%s\\n' '900000000000009%slid' ;;\n  *) exit 1 ;;\nesac\n" % (J_OWN, AT))
    plutil.chmod(0o755)
    rc, out, _ = r9("check", WHATSAPP_RIG_PLUTIL=str(plutil))
    check("W11 plutil reads the own id plistlib cannot", "ok    your own id: known" in out, True)
    rc, out, _ = r9("check", WHATSAPP_RIG_PLUTIL=str(T / "no-plutil"))
    check("W11 no plutil: the own id stays unknown", (rc, "no number in the app's preferences" in out), (1, True))
    pl.write_bytes(kept)


def run_job_cases(T, now, stubs, run):
    """S2: every service call is a stand-in, every write stays in this fixture."""
    base, cfg, state, user = [T / name for name in ("job-store", "job-config", "job-state", "job-user")]
    make_store(base, now)
    (cfg / "whatsapp-rig").mkdir(parents=True)
    (cfg / "helm").mkdir()
    (cfg / "helm/logbook-repo").write_text("example/logbook\n")
    inbox = T / "job-inbox"
    inbox.mkdir()
    config_file = cfg / "whatsapp-rig/config.json"
    ideas = {"inbox": str(inbox), "chats": ["self"]}
    config_file.write_text(json.dumps({"send": KEYS, "ideas": ideas}))
    lc_log, loaded, issue = [T / name for name in ("launchctl.log", "loaded", "issue")]
    lc = stubs / "launchctl"
    import shlex
    lc.write_text(
        '#!/bin/sh\nexec %s -B - "$@" <<\'PY\'\nimport sys, os\nfrom pathlib import Path\n'
        'args = sys.argv[1:]\n'
        'with open(%r, "a") as f: f.write(" ".join(args) + "\\n")\n'
        'loaded = Path(%r)\n'
        'if args[0] == "print":\n'
        '    if os.environ.get("JOB_BUSY"): print("pid = 42")\n'
        '    sys.exit(0 if loaded.exists() else 1)\n'
        'if args[0] == "bootstrap":\n'
        '    if os.environ.get("BOOT_FAIL"): sys.exit(1)\n'
        '    loaded.touch()\n'
        'elif args[0] == "bootout": loaded.unlink()\n'
        'else: sys.exit(2)\nPY\n' % (shlex.quote(sys.executable), str(lc_log), str(loaded)))
    lc.chmod(0o755)
    gh = stubs / "gh"
    repo_denied, label_missing, gh_env, issues_disabled = [T / name for name in
                                                        ("repo-denied", "label-missing", "gh-env", "issues-disabled")]
    gh.write_text(
        '#!/bin/sh\nexec %s -B - "$@" <<\'PY\'\nimport sys, os, json\nfrom pathlib import Path\n'
        'issue = Path(%r)\nargs = sys.argv[1:]\n'
        'if args == ["auth", "status"] or args[:1] == ["api"]:\n'
        '    with open(%r, "a") as f: f.write(json.dumps(dict(os.environ)) + "\\n")\n'
        '    if args == ["api", "repos/example/logbook"]:\n'
        '        print(json.dumps({"has_issues": not Path(%r).exists()}))\n'
        '        sys.exit(1 if Path(%r).exists() else 0)\n'
        '    if args == ["api", "repos/example/logbook/labels/bug"]: sys.exit(1 if Path(%r).exists() else 0)\n'
        '    assert args == ["auth", "status"]\n'
        '    sys.exit(0)\n'
        'assert args[:2] in (["issue", "list"], ["issue", "create"])\n'
        'assert args[args.index("--repo") + 1] == "example/logbook"\n'
        'if os.environ.get("GH_FAIL"): print("private diagnostic", file=sys.stderr); sys.exit(1)\n'
        'if args[1] == "list": print(json.dumps([{"title": "WhatsApp ideas intake failed"}] if issue.exists() else []))\n'
        'else:\n'
        '    with issue.open("a") as f: f.write(json.dumps(args) + "\\n")\nPY\n'
        % (shlex.quote(sys.executable), str(issue), str(gh_env), str(issues_disabled), str(repo_denied), str(label_missing)))
    gh.chmod(0o755)
    env = {"WHATSAPP_RIG_WHATSAPP_DIR": str(base), "REGATTA_CONFIG": str(cfg),
           "REGATTA_STATE": str(state), "HOME": str(user), "WHATSAPP_RIG_LAUNCHCTL": str(lc),
           "WHATSAPP_RIG_JOB_PATH": str(stubs) + os.pathsep + os.environ["PATH"],
           "WHATSAPP_RIG_MAIN_TOOL": str(TOOL), "PYTHONDONTWRITEBYTECODE": "1"}

    def job(*args, **extra):
        return run(*args, **dict(env, **extra))

    config_file.write_text(json.dumps({"send": KEYS, "ideas": dict(ideas, inbox=inbox.name)}))
    for directory in (str(T), "/"):
        for flags in ((), ("--check",)):
            rc, out, _ = job("install", "--schedule", *flags, cwd=directory)
            check("S2 relative inbox refused regardless of working directory",
                  (rc, "ideas.inbox must be an absolute path" in out), (1, True))
            check("S2 relative inbox refusal writes nothing and calls no services",
                  (user.exists(), state.exists(), lc_log.exists(), gh_env.exists()), (False, False, False, False))
    config_file.write_text(json.dumps({"send": KEYS, "ideas": ideas}))
    rc, _, _ = job("ideas", "--dry-run", cwd="/")
    check("S2 absolute inbox works from another working directory", rc, 0)

    # A check is fully read-only, even before the first installation.
    rc, out, err = job("install", "--schedule", "--check")
    check("S2 missing job owed", (rc, "owed  standing agent" in out), (1, True))
    check("S2 check creates no home or state", (user.exists(), state.exists()), (False, False))
    check("S2 check only probes launchd", lc_log.read_text().split()[0], "print")
    for marker, reason in ((repo_denied, "repository access"), (label_missing, "bug label"),
                           (issues_disabled, "issues enabled")):
        marker.touch()
        for flags in ((), ("--check",)):
            rc, out, _ = job("install", "--schedule", *flags)
            check("S2 inaccessible logbook refuses installation or check",
                  (rc, reason in out, "ok    logbook reporting" in out), (1, True, False))
            check("S2 logbook refusal creates no job or cursor", (user.exists(), state.exists()), (False, False))
        marker.unlink()
    stale = T / "stale-main" / "whatsapp-rig"
    stale.parent.mkdir()
    stale.write_text(TOOL.read_text() + "# an older main\n")
    rc, out, _ = job("install", "--schedule", WHATSAPP_RIG_MAIN_TOOL=str(stale))
    check("S2 a main checkout behind this tool refuses installation",
          (rc, "differs from this one" in out, user.exists(), state.exists()), (1, True, False, False))
    rc, out, _ = job("install", "--schedule", "--check", WHATSAPP_RIG_MAIN_TOOL=str(stale))
    check("S2 a main checkout behind this tool is owed in check",
          (rc, "owed  the main checkout's tool is this one" in out, user.exists()), (1, True, False))
    rc, out, err = job("install", "--schedule", GH_TOKEN="fake")
    check("S2 schedule installed", (rc, "made  standing agent" in out), (0, True))
    plist = user / "Library/LaunchAgents/dev.regatta.whatsapp-rig.ideas.plist"
    content, stamp = plist.read_bytes(), plist.stat().st_mtime_ns
    data = plistlib.loads(content)
    checked_env = [json.loads(line) for line in gh_env.read_text().splitlines()[-3:]]
    saved = data["EnvironmentVariables"]
    check("S2 all logbook probes use saved job environment",
          all(all(row.get(k) == v for k, v in saved.items()) and "GH_TOKEN" not in row for row in checked_env), True)
    cursor = state / "whatsapp-rig/ideas.json"
    check("S2 install initializes cursor at current message", json.loads(cursor.read_text())["after"], 7)
    add_message(base, 5, 1, "arrived after installation")
    rc, out, _ = job("ideas")
    check("S2 first scheduled intake files messages since install",
          (rc, "1 idea filed" in out, len(list(inbox.iterdir()))), (0, True, 1))
    rc, out, _ = job("ideas")
    check("S2 installation gap idea is filed exactly once", (rc, "0 ideas filed" in out), (0, True))
    for note in inbox.iterdir():
        note.unlink()
    cursor_before, cursor_stamp = cursor.read_bytes(), cursor.stat().st_mtime_ns
    check("S2 daily calendar", data["StartCalendarInterval"], {"Hour": 9, "Minute": 0})
    check("S2 the job runs the main checkout's tool", data["ProgramArguments"][1], str(TOOL))
    check("S2 ideas command", data["ProgramArguments"][-1], "ideas")
    check("S2 reporting enabled", data["EnvironmentVariables"]["WHATSAPP_RIG_SCHEDULED"], "1")
    check("S2 explicit config and state",
          [data["EnvironmentVariables"][k] for k in ("REGATTA_CONFIG", "REGATTA_STATE")], [str(cfg), str(state)])
    check("S2 persistent logs", data["StandardErrorPath"], str(state / "whatsapp-rig/ideas-launchd.log"))
    rc, out, _ = job("install", "--schedule")
    check("S2 install idempotent", (rc, plist.read_bytes() == content, plist.stat().st_mtime_ns == stamp), (0, True, True))
    check("S2 reinstall keeps existing cursor", (cursor.read_bytes(), cursor.stat().st_mtime_ns), (cursor_before, cursor_stamp))
    check("S2 loaded only once", lc_log.read_text().count("bootstrap"), 1)
    rc, _, _ = job("install", "--schedule", "--check")
    check("S2 installed check passes", rc, 0)
    check("S2 installed check leaves cursor unchanged", (cursor.read_bytes(), cursor.stat().st_mtime_ns), (cursor_before, cursor_stamp))
    issues_disabled.touch()
    for flags in ((), ("--check",)):
        rc, out, _ = job("install", "--schedule", *flags)
        check("S2 installed job refuses disabled logbook issues",
              (rc, "issues enabled" in out, "ok    logbook reporting" in out), (1, True, False))
        check("S2 disabled issues preserve installed job and cursor",
              (plist.read_bytes(), cursor.read_bytes()), (content, cursor_before))
    issues_disabled.unlink()
    for flags in ((), ("--check",)):
        rc, _, _ = job("install", "--schedule", *flags, REGATTA_STATE=os.path.relpath(state))
        relative = plistlib.loads(plist.read_bytes())
        check("S2 relative state resolves both launchd log paths",
              (rc, relative["StandardOutPath"], relative["StandardErrorPath"]),
              (0, str(state / "whatsapp-rig/ideas-launchd.log"), str(state / "whatsapp-rig/ideas-launchd.log")))
        check("S2 relative state agrees with saved absolute state",
              relative["EnvironmentVariables"]["REGATTA_STATE"], str(state))
    loaded.unlink()
    rc, _, _ = job("install", "--schedule", "--check")
    check("S2 written but unloaded fails check", (rc, loaded.exists()), (1, False))
    rc, out, _ = job("install", "--schedule", BOOT_FAIL="1")
    check("S2 failed bootstrap named", (rc, "FAIL" in out, plist.exists()), (1, True, True))
    rc, _, _ = job("install", "--schedule")
    check("S2 retry loads existing plist", (rc, loaded.exists(), plist.stat().st_mtime_ns == stamp), (0, True, True))
    changed = dict(data, StartCalendarInterval={"Hour": 10, "Minute": 0})
    plist.write_bytes(plistlib.dumps(changed))
    rc, _, _ = job("install", "--schedule", JOB_BUSY="1")
    check("S2 running job never stopped for update", (rc, plistlib.loads(plist.read_bytes()) == changed), (1, True))
    rc, _, _ = job("install", "--schedule")
    check("S2 idle outdated job updated", (rc, plist.read_bytes() == content), (0, True))
    plist.write_bytes(content[: len(content) // 2])
    rc, out, _ = job("install", "--schedule", "--check")
    check("S2 damaged plist reads owed, no traceback", (rc, "owed  standing agent" in out), (1, True))
    rc, _, _ = job("install", "--schedule")
    check("S2 damaged plist replaced", (rc, plist.read_bytes() == content), (0, True))
    bare = T / "bare-path"
    bare.mkdir(exist_ok=True)
    rc, out, _ = job("install", "--schedule", "--check", WHATSAPP_RIG_JOB_PATH=str(bare))
    check("S2 a command off the job's PATH is named so, not as a timeout",
          (rc, "could not be started" in out, "within 30 seconds" in out), (1, True, False))
    if os.getuid() != 0:  # root reads a mode-000 folder
        walled = T / "walled"
        (walled / "inner").mkdir(parents=True, exist_ok=True)
        walled.chmod(0)
        try:
            rc, out, _ = job("check", "--json", WHATSAPP_RIG_WHATSAPP_DIR=str(walled / "inner"))
        finally:
            walled.chmod(0o755)
        try:
            shown = json.loads(out)
        except ValueError:
            shown = None
        check("S2 a refused store stat still prints the JSON, naming Full Disk Access",
              (rc, shown is not None, "Full Disk Access" in out), (1, True, True))

    # Intake failures keep the first-run cursor and inbox untouched, including dry runs.
    for args in (("ideas",), ("ideas", "--dry-run"), ("check",)):
        rc, out, err = job(*args, APP_EXIT="1")
        check("S2 stopped app fails " + " ".join(args), rc != 0 and "not running" in out + err, True)
    check("S2 failed intake keeps installed cursor", cursor.read_bytes(), cursor_before)
    rc, _, _ = job("ideas")
    check("S2 healthy first run", rc, 0)
    cursor = state / "whatsapp-rig/ideas.json"
    before = cursor.read_bytes()
    c = sqlite3.connect(base / "ChatStorage.sqlite")
    c.execute("update ZWAMESSAGE set ZMESSAGEDATE = ?", (now - EPOCH - 8 * 86400,))
    c.commit()
    for verb in ("ideas", "check"):
        rc, out, err = job(verb)
        check("S2 stale store fails " + verb, rc != 0 and "stale" in out + err, True)
    check("S2 failure keeps cursor and notes", (cursor.read_bytes() == before, list(inbox.iterdir())), (True, []))
    config_file.write_text(json.dumps({"send": KEYS, "ideas": dict(ideas, stale_days=9)}))
    rc, _, _ = job("ideas")
    check("S2 stale threshold configurable", rc, 0)
    for value in (0, -1, True, "7", float("inf")):
        config_file.write_text(json.dumps({"send": KEYS, "ideas": dict(ideas, stale_days=value)}))
        rc, _, err = job("ideas")
        check("S2 invalid freshness threshold refused", (rc, "stale_days" in err), (2, True))
    config_file.write_text(json.dumps({"send": KEYS, "ideas": ideas}))
    rc, _, _ = job("ideas", APP_EXIT="1", WHATSAPP_RIG_SCHEDULED="1")
    check("S2 scheduled failure files logbook issue", (rc, issue.exists()), (2, True))
    job("ideas", APP_EXIT="1", WHATSAPP_RIG_SCHEDULED="1")
    check("S2 repeated failure has one issue", len(issue.read_text().splitlines()), 1)
    rc, out, err = job("ideas", APP_EXIT="1", WHATSAPP_RIG_SCHEDULED="1", GH_FAIL="1")
    check("S2 failed reporting keeps failed exit", (rc, "could not report" in err, "private diagnostic" in out + err), (2, True, False))
    lc_before = lc_log.read_bytes()
    rc, out, _ = job("install", "--schedule", APP_EXIT="1")
    check("S2 failed intake prevents install", (rc, lc_log.read_bytes() == lc_before), (1, True))
    c.execute("delete from ZWAMESSAGE")
    c.commit()
    rc, _, err = job("ideas")
    check("S2 empty store refuses", (rc, "empty" in err), (2, True))
    c.close()

    # The ledger holds only outcome metadata; refusal and skipped proof count too.
    ledger = state / "whatsapp-rig/sends.jsonl"
    rc, _, _ = job("send", "--self", "", "--dry-run")
    check("S2 dry sends never logged", ledger.exists(), False)
    rc, _, _ = job("send", "--self", "")
    check("S2 preflight refusal logged", (rc, json.loads(ledger.read_text())["exit"]), (2, 2))
    quiet, osa = stubs / "job-open", stubs / "job-osa"
    quiet.write_text("#!/bin/sh\nexit 0\n")
    osa.write_text("#!/bin/sh\nprintf '%s\\n' sent\n")
    quiet.chmod(0o755)
    osa.chmod(0o755)
    rc, _, _ = job("send", "--self", "unverified payload", "--no-verify",
                   WHATSAPP_RIG_OPEN=str(quiet), WHATSAPP_RIG_OSASCRIPT=str(osa))
    check("S2 skipped proof is not success", rc, 3)
    rows = [json.loads(line) for line in ledger.read_text().splitlines()]
    check("S2 one metadata row per send", len(rows), 2)
    check("S2 ledger fields only", sorted(rows[0]), ["exit", "kind", "road", "seconds", "time"])
    check("S2 measured road and elapsed time", (rows[0]["road"], rows[0]["seconds"] >= 0), ("keys", True))
    check("S2 no message or number in ledger", "unverified payload" in ledger.read_text() or NUM in ledger.read_text(), False)
    for code, at in ((0, now), (3, now), (2, now - 31 * 86400), (0, now + 86400)):
        with ledger.open("a") as f:
            f.write(json.dumps(dict(rows[0], exit=code, time=time_iso(at))) + "\n")
    rc, out, _ = job("check", "--json")
    counts = json.loads(out)["sends"]
    check("S2 last 30 days only, including a failed check", (rc, counts),
          (1, {"days": 30, "total": 4, "proved": 1, "refused": 1, "not_proved": 2, "other": 0,
               "group": {"total": 0, "proved": 0, "refused": 0, "not_proved": 0, "other": 0}}))
    for invalid in ("{broken", json.dumps({"send": KEYS, "ideas": []})):
        config_file.write_text(invalid)
        rc, out, err = job("check", "--json")
        result = json.loads(out)
        check("S2 readiness refusal still renders JSON and send counts",
              (rc, result["ready"], result["sends"] == counts,
               any(line.startswith("FAIL") for line in result["checks"])), (1, False, True, True))
    config_file.write_text(json.dumps({"send": KEYS, "ideas": ideas}))
    # after the Return nothing reads as refused: a closed stdout under the send is not proved
    closed = subprocess.Popen([sys.executable, str(TOOL), "send", "--self", "closed pipe", "--no-verify"],
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              env=dict(env, WHATSAPP_RIG_OPEN=str(quiet), WHATSAPP_RIG_OSASCRIPT=str(osa),
                                       PYTHONUNBUFFERED="1"))
    closed.stdout.close()
    check("S2 a send past its Return never reads as refused",
          (closed.wait(timeout=60), json.loads(ledger.read_text().splitlines()[-1])["exit"]), (3, 3))
    ledger.write_text("{broken\n")
    rc, out, _ = job("check", "--json")
    check("S2 broken ledger is no zero count", (rc, json.loads(out)["sends"]), (1, None))
    for status in (0, 1):
        osa.write_text("#!/bin/sh\nprintf '%%s\\n' 'unverified payload'\nprintf '%%s\\n' 'unverified payload' >&2\nexit %d\n" % status)
        rc, out, err = job("send", "--self", "unverified payload",
                           WHATSAPP_RIG_OPEN=str(quiet), WHATSAPP_RIG_OSASCRIPT=str(osa))
        check("S2 command diagnostics never echo message text", (rc, "unverified payload" in out + err), (2, False))


def run_group_cases(base, config_file, state, i, runs, private):
    """G — a group the owner names in `send.groups` (the owner, 2026-12-13): by the intent road only,
    handed the group's id, proved under that id; every other group stays refused."""
    saved = config_file.read_text()
    conf = json.loads(saved)

    def groups(names, **send):
        config_file.write_text(json.dumps(dict(conf, send=dict(conf.get("send") or {}, groups=names, **send))))

    def group_rows(text):
        c = sqlite3.connect(base / "ChatStorage.sqlite")
        try:
            return c.execute("select count(*) from ZWAMESSAGE where ZCHATSESSION = 2 and ZISFROMME = 1 and ZTEXT = ?",
                             (text,)).fetchone()[0]
        finally:
            c.close()

    groups(["Harbour crew"])
    n = len(runs())
    # G1 — a dry run to a named group prints the road and the very text, signed; nothing runs
    rc, out, _ = i("send", "--to", "Harbour crew", "crew: the tide is at six", "--dry-run")
    check("G1 a named group's dry run passes", rc, 0)
    contains("G1 it names the group and the intent road", out,
             "would send to #2 Harbour crew (group), ")
    contains("G1 it names the shortcut", out, "'whatsapp-rig send', to the group's id")
    contains("G1 it prints the text the group would read", out, "crew: the tide is at six\n\n" + SIG)
    check("G1 no shortcut ran", len(runs()), n)
    for ref in ("#2", J_GROUP):
        groups([ref])
        rc, out, _ = i("send", "--to", "#2", "by ref", "--dry-run")
        check("G1 send.groups names it by %s" % ("#N" if ref == "#2" else "its jid"), rc, 0)

    # G2 — the synthetic send: the shortcut is handed the group's id; proved in the group's own chat
    groups(["Harbour crew"])
    rc, out, err = i("send", "--to", "Harbour crew", "crew: one line, a test")
    check("G2 a named group's send is proved", (rc, "sent to #2 Harbour crew (group): proved in the store" in out),
          (0, True))
    last = runs()[-1]
    check("G2 the send shortcut took the group's id",
          (last["name"], json.loads(last["input"])["to"]), ("whatsapp-rig send", J_GROUP))
    check("G2 the row is in the group's chat, signed", group_rows("crew: one line, a test\n\n" + SIG), 1)
    private("G2", out, err)

    # G3 — a row that lands in a person's chat instead is misrouted, never proved
    rc, out, _ = i("send", "--to", "Harbour crew", "crew: astray", SC_JID=J_FRIEND)
    check("G3 a group send landing with Ada is misrouted", (rc, out.startswith("not proved: misrouted"),
                                                           "#1 (person)" in out), (3, True, True))

    # G4 — the unattended gate holds for a named group; send.unattended_to opens it, as for a person
    n = len(runs())
    rc, _, err = i("send", "--to", "Harbour crew", "headless", CLAUDE_UNATTENDED="1")
    check("G4 an unattended caller is refused a named group", (rc, "unattended caller" in err), (2, True))
    groups(["Harbour crew"], unattended_to=["Harbour crew"])
    rc, out, _ = i("send", "--to", "Harbour crew", "headless", "--dry-run", CLAUDE_UNATTENDED="1")
    check("G4 a group send.unattended_to names too passes unattended", rc, 0)
    check("G4 no shortcut ran", len(runs()), n)

    # G5 — a list that does not read refuses a group send, and check fails it; a person send is untouched
    for bad, word in ((["No such crew"], "does not resolve"), (["Ada"], "not a group"),
                      (["99999" + AT + "g.us"], "does not resolve"), ("Harbour crew", "is a list")):
        groups(bad)
        rc, _, err = i("send", "--to", "Harbour crew", "x", "--dry-run")
        check("G5 send.groups %r refuses" % (bad,), (rc, word in err), (2, True))
    rc, out, _ = i("check")
    contains("G5 check fails the list", out, "FAIL  send.groups")
    groups(["No such crew", "Harbour crew"])
    rc, out, _ = i("send", "--to", "Harbour crew", "x", "--dry-run")
    check("G5 an entry that does not resolve holds no other group", rc, 0)
    rc, out, _ = i("check")
    contains("G5 check owes the entry that does not resolve", out, "owed  send.groups' 'No such crew' does not resolve")
    rc, _, _ = i("send", "--to", "Ada", "a person send is unchanged", "--dry-run")
    check("G5 a person send does not read send.groups", rc, 0)

    # G6 — the keys road reaches no group; shared names do not affect the intent's id recipient
    groups(["Harbour crew"], road="keys")
    rc, _, err = i("send", "--to", "Harbour crew", "x", "--dry-run")
    check("G6 the keys road refuses a named group", (rc, "keys road reaches no group" in err), (2, True))
    rc, out, _ = i("check")
    contains("G6 check fails a named group on the keys road", out, "FAIL  send.groups names a group")
    groups(["Harbour crew"])
    c = sqlite3.connect(base / "ChatStorage.sqlite")
    c.execute("insert into ZWACHATSESSION (Z_PK, ZCONTACTJID, ZPARTNERNAME, ZSESSIONTYPE, ZREMOVED) "
              "values (99, ?, 'harbour Crew', 0, 0)", ("15550000009" + AT + PHONE,))
    c.commit()
    rc, out, err = i("send", "--to", "#2", "shared name")
    check("G6 a group whose name a person shares sends by id",
          (rc, json.loads(runs()[-1]["input"])["to"], group_rows("shared name\n\n" + SIG)), (0, J_GROUP, 1))
    c.execute("update ZWACHATSESSION set ZCONTACTJID = ?, ZPARTNERNAME = 'Harbour crew' where Z_PK = 99",
              ("120000000000000099" + AT + "g.us",))
    c.commit()
    groups(["#2"])
    rc, _, _ = i("send", "--to", "#2", "twin groups")
    check("G6 identically named groups send only to the chosen id",
          (rc, json.loads(runs()[-1]["input"])["to"], group_rows("twin groups\n\n" + SIG)), (0, J_GROUP, 1))
    # ... and check still prints the other group's row and a missing entry's line
    c.execute("insert into ZWACHATSESSION (Z_PK, ZCONTACTJID, ZPARTNERNAME, ZSESSIONTYPE, ZREMOVED) "
              "values (98, ?, 'Dock team', 1, 0)", ("120000000000000098" + AT + "g.us",))
    c.commit()
    groups(["#2", "Dock team", "#77"])
    rc, out, _ = i("check")
    check("G6 check judges each named group on its own",
          (rc, "#2 Harbour crew" in out, "#98 Dock team" in out,
           "owed  send.groups' '#77' does not resolve (no chat #77)" in out), (0, True, True, True))
    c.execute("delete from ZWACHATSESSION where Z_PK = 98")
    c.commit()
    groups(["#2"])
    # the same name by comms' handle key: spaces, format marks and case aside
    for twin in ("Harbour crew ", "\u202aHarbour crew\u202c", "Harbour  CREW"):
        c.execute("update ZWACHATSESSION set ZPARTNERNAME = ? where Z_PK = 99", (twin,))
        c.commit()
        rc, _, _ = i("send", "--to", "#2", "x", "--dry-run")
        check("G6 a twin %r does not affect sending" % twin, rc, 0)
    c.execute("delete from ZWACHATSESSION where Z_PK = 99")
    # Number-shaped, blank and absent names all send by id, named by #N
    groups(["#2"])
    for digits in ("2024", "+1 555", "", None):
        c.execute("update ZWACHATSESSION set ZPARTNERNAME = ? where Z_PK = 2", (digits,))
        c.commit()
        rc, out, err = i("send", "--to", "#2", "name: %r" % digits)
        check("G6 a group named %r sends by id" % digits, (rc, json.loads(runs()[-1]["input"])["to"]), (0, J_GROUP))
        rc, out, _ = i("check")
        check("G6 check accepts the name %r" % digits, rc, 0)
    # the placeholder printed for such a group is no name: it authorizes nothing
    for name, shown in ((None, "(unnamed)"), ("+1 555 000 0000", "(number hidden)")):
        c.execute("update ZWACHATSESSION set ZPARTNERNAME = ? where Z_PK = 2", (name,))
        c.commit()
        groups([shown])
        for ref in ("#2", shown):
            rc, out, err = i("send", "--to", ref, "placeholder", "--dry-run")
            check("G6 the placeholder %r authorizes no group (--to %s)" % (shown, ref),
                  (rc, "would send" in out + err), (2, False))
        rc, out, _ = i("check")
        contains("G6 check owes the placeholder entry %r" % shown, out, "names no group: use #N")
    c.execute("update ZWACHATSESSION set ZPARTNERNAME = 'Harbour crew' where Z_PK = 2")
    c.commit()
    groups(["Harbour crew"])
    rc, out, _ = i("check")
    contains("G6 check names the group it may send to", out, "ok    group sends: #2 Harbour crew (send.groups")

    # G7 — old dashed ids work; every other address shape refuses before shortcuts runs
    groups(["#2"])
    dashed = FRIEND + "-1234567890" + AT + "g.us"
    c.execute("update ZWACHATSESSION set ZCONTACTJID = ? where Z_PK = 2", (dashed,))
    c.commit()
    rc, out, err = i("send", "--to", "#2", "older group")
    check("G7 a dashed id sends and proves", (rc, json.loads(runs()[-1]["input"])["to"]), (0, dashed))
    check("G7 no dashed id or creator number printed", dashed in out + err or FRIEND in out + err, False)
    n = len(runs())
    for bad in [local + AT + "g.us" for local in ("crew", "123-", "-123", "12-34-56", "１２３")] + ["123" + AT + "g.us\n"]:
        c.execute("update ZWACHATSESSION set ZCONTACTJID = ? where Z_PK = 2", (bad,))
        c.commit()
        rc, out, err = i("send", "--to", "#2", "bad id")
        check("G7 malformed group address refused", rc, 2)
        check("G7 malformed address never printed", bad in out + err, False)
    check("G7 malformed addresses never ran shortcuts", len(runs()), n)
    c.execute("update ZWACHATSESSION set ZCONTACTJID = ? where Z_PK = 2", (J_GROUP,))
    c.commit()

    # G8 — a row written before being filed is neither proof nor misroute
    inbox = Path(conf["ideas"]["inbox"])
    cursor = state / "whatsapp-rig/ideas.json"
    config_file.write_text(json.dumps(dict(conf, send={"groups": ["#2"]},
                                          ideas=dict(conf["ideas"], prefix="idea:"))))
    add_message(base, 5, 1, "an older owner's idea before the unfiled send")
    rc, _, _ = i("ideas")
    check("G8 intake initialized before the send", rc, 0)
    before = cursor.read_bytes()
    rc, out, _ = i("send", "--to", "#2", "idea: still unfiled", SC_UNFILED="1", WHATSAPP_RIG_SEND_WAIT="0")
    check("G8 an unfiled row is not proved or misrouted", (rc, "misrouted" in out), (3, False))
    pending = c.execute("select max(Z_PK) from ZWAMESSAGE").fetchone()[0]
    sent = state / "whatsapp-rig/sent.json"
    pending_send = next(r for r in json.loads(sent.read_text())
                        if r["text"] == json.loads(runs()[-1]["input"])["text"])
    add_message(base, 5, 1, "an owner's idea after the unfiled send")
    for args in (("ideas", "--dry-run"), ("ideas",)):
        rc, out, _ = i(*args)
        check("G8 intake waits for filing without exposing a rig idea",
              (rc, "would file whatsapp-" in out, list(inbox.iterdir())), (0, False, []))
        check("G8 intake neither passes the unfiled row nor prunes its send record",
              (cursor.read_bytes(), pending_send in json.loads(sent.read_text())), (before, True))
    cursor.unlink()
    sent_before = sent.read_bytes()
    for extra in (("--dry-run",), ()):
        rc, out, _ = i("ideas", "--backfill", "1", *extra)
        check("G8 first-run backfill defers instead of selecting older ideas",
              (rc, "backfill deferred" in out, "would file whatsapp-" in out,
               cursor.exists(), list(inbox.iterdir()), sent.read_bytes()),
              (0, True, False, False, [], sent_before))
    rc, _, _ = i("ideas")
    check("G8 a first-run cursor also waits before the unfiled row",
          (rc, json.loads(cursor.read_text())["after"]), (0, pending - 1))
    c.execute("update ZWAMESSAGE set ZCHATSESSION = 99999 where Z_PK = ?", (pending,))
    c.commit()
    rc, out, _ = i("ideas", "--dry-run")
    check("G8 a row awaiting its session also defers later ideas", (rc, "0 would file" in out), (0, True))
    cursor.unlink()
    for extra in (("--dry-run",), ()):
        rc, out, _ = i("ideas", "--backfill", "1", *extra)
        check("G8 backfill also defers when the referenced session is absent",
              (rc, "backfill deferred" in out, cursor.exists(), list(inbox.iterdir()), sent.read_bytes()),
              (0, True, False, [], sent_before))
    # a row never filed stops holding intake once it is old: the owner's later idea still files
    when = c.execute("select ZMESSAGEDATE from ZWAMESSAGE where Z_PK = ?", (pending,)).fetchone()[0]
    c.execute("update ZWAMESSAGE set ZMESSAGEDATE = ? where Z_PK = ?", (when - 2 * 3600, pending))
    c.commit()
    rc, out, _ = i("ideas", "--backfill", "1", "--dry-run")
    check("G8 an old row never filed does not hold intake",
          (rc, "backfill deferred" in out, "would file whatsapp-%d.md" % (pending + 1) in out), (0, False, True))
    c.execute("update ZWAMESSAGE set ZMESSAGEDATE = ? where Z_PK = ?", (when, pending))
    c.execute("update ZWAMESSAGE set ZCHATSESSION = 2 where Z_PK = ?", (pending,))
    c.commit()
    rc, out, _ = i("ideas", "--backfill", "1", "--dry-run")
    check("G8 filed history selects only the newest eligible idea on a dry run",
          (rc, out.count("would file whatsapp-"), "would file whatsapp-%d.md" % (pending + 1) in out,
           cursor.exists(), list(inbox.iterdir()), sent.read_bytes()), (0, 1, True, False, [], sent_before))
    rc, _, _ = i("ideas", "--backfill", "1")
    check("G8 retrying backfill skips the rig send and older ideas, then saves the cursor",
          (rc, [p.read_text().strip() for p in inbox.iterdir()], json.loads(cursor.read_text())["after"]),
          (0, ["an owner's idea after the unfiled send"], pending + 1))
    rc, out, _ = i("ideas")
    check("G8 the resumed owner idea is filed once", (rc, "0 ideas filed" in out), (0, True))
    for p in inbox.iterdir():
        p.unlink()
    cursor.unlink()
    rc, _, _ = i("ideas")
    check("G8 intake initialized before a late misroute", rc, 0)
    rc, out, _ = i("send", "--to", "#2", "idea: misrouted after expiry",
                    SC_UNFILED="1", WHATSAPP_RIG_SEND_WAIT="0")
    check("G8 an unfiled late misroute stays unproved", (rc, "misrouted" in out), (3, False))
    pending = c.execute("select max(Z_PK) from ZWAMESSAGE").fetchone()[0]
    check("G8 the unfiled candidate's identity is retained for intake",
          any(r.get("pk") == pending for r in json.loads(sent.read_text())), True)
    # File only after send has exited: no timing race can let the proof wait see the misroute.
    c.execute("update ZWAMESSAGE set ZCHATSESSION = 1 where Z_PK = ?", (pending,))
    c.commit()
    before = cursor.read_bytes()
    rc, out, _ = i("ideas", "--dry-run")
    check("G8 intake excludes a send filed elsewhere after verification expires",
          (rc, "0 would file" in out, cursor.read_bytes(), list(inbox.iterdir())), (0, True, before, []))
    rc, _, _ = i("ideas")
    check("G8 real intake skips the late misroute and advances its cursor",
          (rc, list(inbox.iterdir()), json.loads(cursor.read_text())["after"]), (0, [], pending))
    add_message(base, 1, 1, "idea: misrouted after expiry\n\n" + SIG)
    rc, out, _ = i("ideas")
    check("G8 the owner's same-text message in that chat remains an idea",
          (rc, [p.read_text().strip() for p in inbox.iterdir()]),
          (0, ["misrouted after expiry\n\n" + SIG]))
    for p in inbox.iterdir():
        p.unlink()
    cursor.unlink()
    groups(["#2"])
    rc, out, _ = i("send", "--to", "#2", "filed later", SC_UNFILED="1", SC_LATE_HOME="0.2")
    check("G8 a row filed later under the group proves", (rc, group_rows("filed later\n\n" + SIG)), (0, 1))
    rc, out, _ = i("send", "--to", "#2", "filed elsewhere", SC_UNFILED="1", SC_LATE_HOME="0.2", SC_JID=J_FRIEND)
    check("G8 a row filed later under a person is misrouted", (rc, "misrouted" in out, "#1 (person)" in out), (3, True, True))

    # G9 — unresolved config ids are opaque; sent state hashes both group and person addresses
    missing = FRIEND + "-9999999999" + AT + "g.us"
    groups([missing])
    opaque = "group:" + hashlib.sha256(missing.encode()).hexdigest()[:12]
    for args in (("check", "--json"), ("send", "--to", "#2", "not allowed", "--dry-run"),
                 ("send", "--to", missing, "bad selector", "--dry-run")):
        rc, out, err = i(*args)
        check("G9 unresolved id shown as a digest", (opaque in out + err, missing in out + err, FRIEND in out + err),
              (True, False, False))
    groups(["#2"], unattended_to=[missing])
    for args, env in ((("check",), {}), (("send", "--to", "#2", "x", "--dry-run"), {"CLAUDE_UNATTENDED": "1"})):
        rc, out, err = i(*args, **env)
        check("G9 an id in send.unattended_to shows as a digest", (opaque in out + err, FRIEND in out + err), (True, False))
    config_file.write_text(json.dumps(dict(conf, ideas=dict(conf["ideas"], chats=[missing]))))
    rc, out, err = i("ideas", "--dry-run")
    check("G9 an id in ideas.chats shows as a digest", (rc, opaque in out + err, FRIEND in out + err), (2, True, False))
    groups([J_GROUP])
    rc, out, _ = i("check")
    check("G9 resolved id never echoed", (rc, J_GROUP in out), (0, False))
    rc, _, _ = i("send", "--to", "Ada", "a person privacy record")
    check("G9 a person send is recorded after intake pruning", rc, 0)
    sent_text = (state / "whatsapp-rig/sent.json").read_text()
    check("G9 sent state contains no address or number", any(j in sent_text for j in (J_GROUP, J_FRIEND, dashed, FRIEND)), False)
    check("G9 group and person digests recorded", all(hashlib.sha256(j.encode()).hexdigest()[:12] in sent_text
          for j in (J_GROUP, J_FRIEND)), True)
    tool = runpy.run_path(str(TOOL))
    top = c.execute("select max(Z_PK) from ZWAMESSAGE").fetchone()[0]
    check("G9 with no unfiled row intake waits for nothing", tool["Store"](base).intake_top(), (top, False))
    add_message(base, 5, 1, "awaits its chat")
    c.execute("update ZWAMESSAGE set ZCHATSESSION = null where Z_PK = ?", (top + 1,))
    c.commit()
    check("G9 an unfiled row holds intake before it", tool["Store"](base).intake_top(), (top, True))
    c.execute("delete from ZWAMESSAGE where Z_PK = ?", (top + 1,))
    c.commit()
    own_send = tool["own_send"]
    start = time.time()
    for jid in (J_GROUP, J_FRIEND):
        for stored in (jid, hashlib.sha256(jid.encode()).hexdigest()[:12]):
            rows = [{"text": "pending", "start": start, "pk": None, "jids": [stored]}]
            check("G9 raw and hashed records skip their pending send", own_send(rows, 999, start - EPOCH, "pending", jid), True)
            check("G9 records never skip another chat", own_send(rows, 999, start - EPOCH, "pending", J_OWN), False)
            check("G9 records never skip a later owner message", own_send(rows, 999, start - EPOCH + 3600, "pending", jid), False)

    ledger = state / "whatsapp-rig/sends.jsonl"
    rows = [json.loads(line) for line in ledger.read_text().splitlines()]
    check("G10 ledger kinds distinguish supported targets and unsupported addresses", {r["kind"] for r in rows},
          {"self", "person", "group", "unknown"})
    check("G10 group outcomes include proved, refused and not proved", {r["exit"] for r in rows if r["kind"] == "group"}, {0, 2, 3})
    saved_ledger = ledger.read_text()
    sample = [{"time": time_iso(start), "exit": code, "kind": kind} for code, kind in
              ((0, "group"), (2, "group"), (3, "group"), (0, "self"), (0, "person"))]
    sample.extend(({"time": time_iso(start), "exit": 0},  # historical untyped row
                   {"time": time_iso(start - 31 * 86400), "exit": 0, "kind": "group"}))
    ledger.write_text("".join(json.dumps(r) + "\n" for r in sample))
    rc, out, _ = i("check", "--json")
    counts = json.loads(out)["sends"]
    check("G10 group counts exclude old, untyped and non-group sends", (rc, counts["total"], counts["proved"], counts["group"]),
          (0, 6, 4, {"total": 3, "proved": 1, "refused": 1, "not_proved": 1, "other": 0}))
    rc, out, _ = i("check")
    contains("G10 text check prints group counts", out, "group sends (last 30 days): 3 tried, 1 proved, 1 refused, 1 not proved")
    ledger.write_text(saved_ledger)
    c.close()
    config_file.write_text(saved)


def run_intent_cases(T, now, stubs, run):
    """S3 — the intent road: a stand-in `shortcuts` plays WhatsApp's intent by writing the row."""
    base, cfg, state, inbox = [T / name for name in ("i-store", "i-config", "i-state", "i-inbox")]
    make_store(base, now)
    (cfg / "whatsapp-rig").mkdir(parents=True)
    inbox.mkdir()
    app = T / "i-app"
    make_app(app)
    sclog = T / "shortcuts.log"
    config_file = cfg / "whatsapp-rig/config.json"
    ideas = {"inbox": str(inbox), "chats": ["self"]}
    config_file.write_text(json.dumps({"ideas": ideas}))
    env = {"WHATSAPP_RIG_WHATSAPP_DIR": str(base), "REGATTA_CONFIG": str(cfg), "REGATTA_STATE": str(state),
           "WHATSAPP_RIG_WHATSAPP_APP": str(app), "SC_PLAY": "1", "SC_LOG": str(sclog),
           "WHATSAPP_RIG_OPEN": str(T / "no-opener-expected")}
    ledger = state / "whatsapp-rig/sends.jsonl"

    def i(*args, **extra):
        return run(*args, **dict(env, **extra))

    def runs():
        return [json.loads(line) for line in sclog.read_text().splitlines()] if sclog.exists() else []

    def private(label, out, err):
        check("I %s prints no number" % label, any(n in out + err for n in (NUM, FRIEND, PAIRED)), False)

    # I1 — the default road is the intent; --self runs `whatsapp-rig self` on a private temp file
    rc, out, err = i("send", "--self", "the tide turns")
    check("I1 a self send by the intent is proved", (rc, "sent to yourself: proved in the store" in out), (0, True))
    first = runs()[-1]
    check("I1 the self shortcut took the text", (first["name"], first["input"]), ("whatsapp-rig self", "the tide turns"))
    check("I1 its input file is 0600 in a 0700 folder", (first["mode"], first["dir_mode"]), (0o600, 0o700))
    check("I1 its input file is removed", Path(first["path"]).parent.exists(), False)
    check("I1 the ledger names the intent road", json.loads(ledger.read_text().splitlines()[-1])["road"], "intent")
    private("I1", out, err)

    # I2 — a person by the run-time recipient: `whatsapp-rig send`, a JSON dictionary {to, text}
    rc, out, err = i("send", "--to", "Ada", "see you at the dock")
    check("I2 a person by the intent is proved", (rc, "proved in the store" in out), (0, True))
    got = runs()[-1]
    check("I2 the send shortcut took a dictionary", (got["name"], json.loads(got["input"])),
          ("whatsapp-rig send", {"to": FRIEND, "text": "see you at the dock\n\n" + SIG}))
    private("I2", out, err)

    # I2b — the robot's signature: on by default to a person, idempotent, never on a note to self, off for
    # household (by the registry's `household` repo and by `comms/signature-unsigned`); --unsigned is no flag
    rc, out, err = i("send", "--to", "Ada", "already signed\n\n" + SIG)
    check("I2b a text already ending in the signature is not signed twice",
          (rc, json.loads(runs()[-1]["input"])["text"]), (0, "already signed\n\n" + SIG))
    n_runs = len(runs())
    rc, out, err = i("send", "--to", "Ada", "no tag please", "--unsigned")
    check("I2b --unsigned is refused as an unknown flag, nothing sent", (rc, len(runs())), (2, n_runs))
    (cfg / "comms").mkdir(parents=True, exist_ok=True)
    (cfg / "comms" / "signoffs").write_text("🎵\nbot-loop\n·\nAI\n|\nbot-loop\n·\nAI\n", encoding="utf-8")
    rc, out, err = i("send", "--to", "Ada", "a bot's line\n\n🎵 bot-loop · AI")
    check("I2b another system's fixed sign-off is not signed over",
          (rc, json.loads(runs()[-1]["input"])["text"]), (0, "a bot's line\n\n🎵 bot-loop · AI"))
    (cfg / "comms" / "signoffs").unlink()
    rc, out, err = i("send", "--self", "a note to me")
    check("I2b --self stays unsigned", (rc, runs()[-1]["input"]), (0, "a note to me"))
    rc, out, err = i("send", "--to", "self", "also to me")
    check("I2b --to self stays unsigned", (rc, runs()[-1]["input"]), (0, "also to me"))
    house = T / "i-house"
    house.mkdir()
    subprocess.run(["git", "init", "-q", str(house)], check=True)
    registry = T / "i-registry.json"
    registry.write_text(json.dumps({"repos": {}, "scopes": {"hearth": {"confidential": False,
                                                                       "repos": [str(house), "household"]}}}))
    rc, out, err = i("send", "--to", "Ada", "bins out", CLAUDE_REPOS_JSON=str(registry), cwd=str(house))
    check("I2b a household caller sends unsigned by public registry rule",
          (rc, json.loads(runs()[-1]["input"])["text"]), (0, "bins out"))
    (cfg / "comms" / "signature").write_text("🤖\n@acct-robot\n", encoding="utf-8")
    (cfg / "comms" / "signature-unsigned").write_text("hearth\n", encoding="utf-8")
    rc, out, err = i("send", "--to", "Ada", "bins out", CLAUDE_REPOS_JSON=str(registry), cwd=str(house))
    check("I2b a household caller sends unsigned with overlay config in place",
          (rc, json.loads(runs()[-1]["input"])["text"]), (0, "bins out"))
    rc, out, err = i("send", "--to", "Ada", "elsewhere", CLAUDE_REPOS_JSON=str(registry), cwd=str(T))
    check("I2b the same registry, outside the house, signs with the configured handle",
          (rc, json.loads(runs()[-1]["input"])["text"]), (0, "elsewhere\n\n🤖 @acct-robot"))
    (cfg / "comms" / "signature").unlink()
    (cfg / "comms" / "signature-unsigned").unlink()
    rc, out, err = i("send", "--to", "Linus", "by the pair")
    check("I2 a paired private id sends to its paired number",
          (rc, json.loads(runs()[-1]["input"])["to"]), (0, PAIRED))
    rc, out, err = i("send", "--to", "self", "named self")
    check("I2 --to self takes the self shortcut", (rc, runs()[-1]["name"]), (0, "whatsapp-rig self"))
    n = len(runs())
    rc, out, _ = i("send", "--to", "Ada", "dry words", "--dry-run")
    check("I2 a dry run names the shortcut, runs nothing", (rc, "'whatsapp-rig send'" in out, len(runs())), (0, True, n))

    # I3 — a group and an unpaired private id stay refused, as S1 left them; nothing runs
    rc, _, err = i("send", "--to", "Harbour crew", "hi")
    check("I3 a group send.groups does not name is refused", (rc, "send.groups does not name" in err), (2, True))
    rc, _, err = i("send", "--to", "Harbour crew", "hi", "--dry-run")
    check("I3 its dry run is refused too", (rc, "send.groups does not name" in err), (2, True))
    rc, _, err = i("send", "--to", "Grace", "hi")
    check("I3 an unpaired private id refused", (rc, "private id" in err), (2, True))
    check("I3 no shortcut ran", len(runs()), n)

    run_group_cases(base, config_file, state, i, runs, private)

    # I4 — misrouted: the row lands in another chat; exit 3 with that word, on both roads
    rc, out, err = i("send", "--self", "went astray", SC_JID=J_FRIEND)
    check("I4 a row in another chat is misrouted", (rc, out.startswith("not proved: misrouted"), "#1 (person)" in out),
          (3, True, True))
    private("I4", out, err)
    config_file.write_text(json.dumps({"send": KEYS, "ideas": ideas}))
    osa = stubs / "osascript"
    astray = stubs / "open-astray"  # the link's text lands in Ada's chat, whoever it was meant for
    astray.write_text(
        "#!/usr/bin/env python3\n"
        "import sys, sqlite3, time, urllib.parse\n"
        "q = urllib.parse.parse_qs(urllib.parse.urlparse(sys.argv[1]).query)\n"
        "c = sqlite3.connect(%r)\n"
        "c.execute('insert into ZWAMESSAGE (ZCHATSESSION, ZISFROMME, ZMESSAGEDATE, ZMESSAGETYPE, ZTEXT) "
        "values (1,1,?,0,?)', (time.time() - %d, q['text'][0]))\n"
        "c.commit()\n" % (str(base / "ChatStorage.sqlite"), EPOCH))
    astray.chmod(0o755)
    rc, out, _ = i("send", "--self", "astray by keys", WHATSAPP_RIG_OPEN=str(astray), WHATSAPP_RIG_OSASCRIPT=str(osa))
    check("I4 the keystroke road reports a misroute too", (rc, out.startswith("not proved: misrouted")), (3, True))
    check("I4 the ledger names the keys road", json.loads(ledger.read_text().splitlines()[-1])["road"], "keys")
    config_file.write_text(json.dumps({"ideas": ideas}))

    # I5 — a failed or stalled shortcut is not proved, and its own words never print
    rc, out, err = i("send", "--to", "Ada", "a failing turn", SC_EXIT="1")
    check("I5 a failed shortcut is not proved", (rc, "exited 1" in out), (3, True))
    check("I5 its stderr never printed", "a failing turn" in out + err or FRIEND in out + err, False)
    t0 = time.time()
    rc, out, _ = i("send", "--self", "a sheet waits", SC_SLEEP="5", WHATSAPP_RIG_SHORTCUT_WAIT="1")
    check("I5 a stalled shortcut is bounded", (rc, "did not end within 1 seconds" in out, time.time() - t0 < 5),
          (3, True, True))
    rc, out, _ = i("send", "--self", "no proof asked", "--no-verify")
    check("I5 --no-verify is not proved", (rc, "not proved (--no-verify)" in out), (3, True))
    rc, out, _ = i("send", "--self", "queued away", SC_PLAY="0", WHATSAPP_RIG_SEND_WAIT="1")
    check("I5 exit 0 with no row is not proved", (rc, out.startswith("not proved: no own message")), (3, True))
    rc, out, _ = i("send", "--self", "failed but landed", SC_EXIT_AFTER="1")
    check("I5 a failed shortcut whose row is there is proved", (rc, "proved in the store" in out), (0, True))
    rc, out, _ = i("send", "--to", "Ada", "failed astray", SC_EXIT_AFTER="1", SC_JID=J_OWN)
    check("I5 a failed shortcut that misrouted says only that",
          (rc, out.startswith("not proved: misrouted"), "may have gone" in out), (3, True, False))
    rc, out, err = i("send", "--self", "odd bytes", SC_BADBYTES="1")
    check("I5 a shortcut's undecodable output is never read", (rc, "Traceback" in err), (0, False))
    n = len(runs())
    for seam, value in (("WHATSAPP_RIG_SHORTCUT_WAIT", "inf"), ("WHATSAPP_RIG_SHORTCUT_WAIT", "-1"),
                        ("WHATSAPP_RIG_APP_START_WAIT", "nan"), ("WHATSAPP_RIG_SEND_WAIT", "nan"),
                        ("WHATSAPP_RIG_SEND_WAIT", "inf"), ("WHATSAPP_RIG_SEND_WAIT", "-1")):
        rc, _, err = i("send", "--self", "x", **{seam: value})
        check("I5 %s=%s refuses before the run" % (seam, value), (rc, "nothing sent" in err, len(runs())), (2, True, n))
    rc, out, err = i("send", "--self", "café ✓")
    check("I5 non-ASCII text is written as UTF-8 and proved",
          (rc, "proved in the store" in out, runs()[-1]["input"]), (0, True, "café ✓"))
    n = len(runs())
    rc, _, err = i("send", "--self", os.fsdecode(b"caf\xe9 done"))
    check("I5 text that is not UTF-8 refuses before the run",
          (rc, "not valid UTF-8: nothing sent" in err, "Traceback" in err, len(runs())), (2, True, False, n))
    rc, _, err = i("send", "--self", "x", WHATSAPP_RIG_SEND_WAIT="3s")
    check("I5 a wait that does not parse refuses before the run", (rc, "nothing sent" in err, len(runs())), (2, True, n))
    for extra in ({"SC_EXIT": "1"}, {}):
        e = {k: v for k, v in os.environ.items()
             if not k.startswith(("WHATSAPP_RIG_", "REGATTA_")) and k not in UNATTENDED}
        e.update(env, PYTHONUNBUFFERED="1", PATH=str(stubs) + os.pathsep + os.environ["PATH"],
                 HOME=str(T / "user"), PYTHONDONTWRITEBYTECODE="1", **extra)
        closed = subprocess.Popen([sys.executable, str(TOOL), "send", "--self", "closed pipe", "--no-verify"],
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=e)
        closed.stdout.close()
        check("I5 past the run a closed stdout is not proved, never refused (%s)" % (extra or "--no-verify"),
              (closed.wait(timeout=90), json.loads(ledger.read_text().splitlines()[-1])["exit"]), (3, 3))

    # I6 — WhatsApp quit: the road starts it hidden first, then the queued message lands
    mark, olog = T / "i-running", T / "i-open.log"
    starter = stubs / "open-hidden"
    starter.write_text('#!/bin/sh\nprintf "%%s\\n" "$*" >> %s\n[ "${OPEN_EXIT:-0}" = 0 ] || exit 1\ntouch %s\n'
                       % (olog, mark))
    starter.chmod(0o755)
    rc, out, _ = i("send", "--self", "after a start", APP_EXIT="1", SC_APP_MARK=str(mark),
                   WHATSAPP_RIG_OPEN=str(starter), WHATSAPP_RIG_APP_START_WAIT="2")
    check("I6 a quit app is started hidden, then the send proved",
          (rc, olog.read_text().split(), "proved in the store" in out), (0, ["-g", "-j", "-a", "WhatsApp"], True))
    mark.unlink()
    n = len(runs())
    rc, _, err = i("send", "--self", "never started", APP_EXIT="1", SC_APP_MARK=str(mark),
                   WHATSAPP_RIG_OPEN=str(starter), OPEN_EXIT="1")
    check("I6 an app that will not start refuses, nothing sent", (rc, "nothing sent" in err, len(runs())), (2, True, n))
    rc, out, _ = i("send", "--self", "running already", SC_APP_MARK=str(mark), WHATSAPP_RIG_OPEN=str(starter),
                   WHATSAPP_RIG_SEND_WAIT="1")
    check("I6 a running app is never started again", len(olog.read_text().splitlines()), 2)

    # I7 — a missing extension or shortcut refuses by name, with no fall back to keys
    n = len(runs())
    rc, _, err = i("send", "--self", "x", WHATSAPP_RIG_WHATSAPP_APP=str(T / "no-app"))
    check("I7 a missing extension refuses, naming the keys road",
          (rc, "Intents extension" in err, "send.road: keys" in err, len(runs())), (2, True, True, n))
    rc, _, err = i("send", "--to", "Ada", "x", SC_NAMES="whatsapp-rig self")
    check("I7 a missing shortcut refuses, naming the maker",
          (rc, "'whatsapp-rig send'" in err, "whatsapp-rig install --shortcuts" in err, len(runs())), (2, True, True, n))
    rc, _, err = i("send", "--self", "x", SC_LIST_FAIL="1")
    check("I7 an unreadable shortcut list refuses", (rc, "shortcuts list" in err), (2, True))
    config_file.write_text(json.dumps({"send": {"road": "tap"}, "ideas": ideas}))
    rc, _, err = i("send", "--self", "x")
    check("I7 an unknown road refuses", (rc, "send.road must be one of intent, keys" in err), (2, True))
    config_file.write_text(json.dumps({"send": "intent", "ideas": ideas}))
    rc, _, err = i("send", "--self", "x")
    check("I7 a send that is not an object refuses", (rc, "does not read" in err), (2, True))
    config_file.write_text(json.dumps({"ideas": ideas}))

    # I8 — R6: an unattended caller sends to the owner, or to a chat send.unattended_to names
    for mark_name in ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED", "WHATSAPP_RIG_SCHEDULED",
                      "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS"):
        n = len(runs())
        rc, _, err = i("send", "--to", "Ada", "unasked", **{mark_name: "1"})
        check("I8 %s: a person refused" % mark_name, (rc, "unattended caller (%s)" % mark_name in err, len(runs())),
              (2, True, n))
    rc, out, _ = i("send", "--self", "a notice", CLAUDE_UNATTENDED="1")
    check("I8 unattended: yourself allowed", rc, 0)
    config_file.write_text(json.dumps({"send": {"unattended_to": ["Ada"]}, "ideas": ideas}))
    rc, out, _ = i("send", "--to", "#1", "a listed notice", CLAUDE_UNATTENDED="1")
    check("I8 unattended: a listed chat allowed", (rc, "proved in the store" in out), (0, True))
    rc, _, err = i("send", "--to", "Linus", "unlisted", CLAUDE_UNATTENDED="1")
    check("I8 unattended: an unlisted chat still refused", rc, 2)
    config_file.write_text(json.dumps({"send": dict(KEYS, unattended_to=[]), "ideas": ideas}))
    rc, _, err = i("send", "--to", "Ada", "x", "--dry-run", CLAUDE_UNATTENDED="1")
    check("I8 the rule holds on the keys road", (rc, "unattended caller" in err), (2, True))
    config_file.write_text(json.dumps({"send": {"unattended_to": ["Nobody"]}, "ideas": ideas}))
    rc, _, err = i("send", "--to", "Ada", "x", CLAUDE_UNATTENDED="1")
    check("I8 an unresolved unattended_to refuses", (rc, "does not resolve" in err), (2, True))
    config_file.write_text(json.dumps({"send": {"unattended_to": "Ada"}, "ideas": ideas}))
    rc, _, err = i("send", "--to", "Ada", "x", CLAUDE_UNATTENDED="1")
    check("I8 an unattended_to that is no list refuses", (rc, "is a list" in err), (2, True))
    rc, out, _ = i("send", "--to", "Ada", "attended", "--dry-run")
    check("I8 an attended caller is not held by the list", rc, 0)
    config_file.write_text(json.dumps({"ideas": ideas}))

    # I9 — the intake never files the rig's own intent sends, proved or not
    rc, _, _ = i("ideas")
    check("I9 ideas first run", rc, 0)
    rc, _, _ = i("send", "--self", "build done")
    rc2, _, _ = i("send", "--self", "landed late", SC_PLAY="0", WHATSAPP_RIG_SEND_WAIT="1")
    add_message(base, 5, 1, "landed late")
    add_message(base, 5, 1, "a real thought")
    rc3, out, _ = i("ideas")
    check("I9 own sends skipped, the owner's thought filed",
          (rc, rc2, rc3, sorted(p.read_text().strip() for p in inbox.iterdir())), (0, 3, 0, ["a real thought"]))
    # a row elsewhere ends nothing: the row in the chat asked for, landing later in the wait, proves the send
    rc, out, _ = i("send", "--self", "astray, then home in time", SC_JID=J_FRIEND, SC_LATE_HOME="1.5",
                   WHATSAPP_RIG_SEND_WAIT="6")
    check("I4 a row elsewhere first, then at home within the wait, is proved", (rc, "proved in the store" in out),
          (0, True))
    # past the old window (start + the send wait + 60 s): the intent road's record counts its run and start
    late_mark = T / "i-running-late"
    rc, _, _ = i("send", "--self", "deploy ok", SC_PLAY="0", APP_EXIT="1", SC_APP_MARK=str(late_mark),
                 WHATSAPP_RIG_OPEN=str(stubs / "open-hidden"), WHATSAPP_RIG_SEND_WAIT="1",
                 WHATSAPP_RIG_APP_START_WAIT="1")
    add_message(base, 5, 1, "deploy ok", when=time.time() + 70)
    # the rig's own send misrouted into the chat with yourself is its row, never an idea
    rc2, _, _ = i("send", "--to", "Ada", "misrouted home", SC_JID=J_OWN)
    rc3, out, _ = i("ideas")
    check("I9 a late landing and a misroute into self are not filed",
          (rc, rc2, rc3, "0 ideas filed" in out), (3, 3, 0, True))
    # a same-text own row in another chat never overrides the proof, and the rig's row is never an idea
    rc, out, _ = i("send", "--self", "build done twice", SC_ALSO_JID=J_FRIEND)
    check("I9 a row in the chat asked for proves, whatever lands elsewhere", (rc, "proved in the store" in out),
          (0, True))
    # a misroute keeps the send's own window: its row landing later in the chat asked for is not an idea
    rc2, out2, _ = i("send", "--self", "astray then home", SC_JID=J_FRIEND)
    add_message(base, 5, 1, "astray then home")
    rc3, out, _ = i("ideas")
    check("I9 a misrouted send's late row at home is not filed",
          (rc2, out2.startswith("not proved: misrouted"), rc3, "0 ideas filed" in out), (3, True, 0, True))

    # I10 — check: the road, the extension, the shortcuts, the unattended targets
    rc, out, _ = i("check")
    check("I10 check ready on the intent road", rc, 0)
    for row in ("ok    the send road: intent", "ok    WhatsApp's Intents extension: handles INSendMessageIntent",
                "ok    the shortcuts: both present", "ok    unattended sends: to yourself only"):
        contains("I10 %s" % row[6:].split(":")[0], out, row)
    rc, out, _ = i("check", WHATSAPP_RIG_WHATSAPP_APP=str(T / "no-app"))
    check("I10 no extension: owed, not ready", (rc, "owed  WhatsApp's Intents extension: missing" in out), (1, True))
    rc, out, _ = i("check", SC_NAMES="whatsapp-rig self")
    check("I10 a missing shortcut owed, naming the maker",
          (rc, "owed  the shortcuts: 'whatsapp-rig send' missing" in out, "whatsapp-rig install --shortcuts" in out),
          (1, True, True))
    rc, out, _ = i("check", WHATSAPP_RIG_SHORTCUTS=str(T / "no-shortcuts"))
    check("I10 no shortcuts command: owed", (rc, "owed  the shortcuts: not readable" in out), (1, True))
    config_file.write_text(json.dumps({"send": dict(KEYS, unattended_to=["Ada", "#4"]), "ideas": ideas}))
    rc, out, _ = i("check", SC_NAMES="")
    check("I10 the keys road needs no shortcut", (rc, "note  the shortcuts" in out), (0, True))
    rc, out, _ = i("check", WHATSAPP_RIG_WHATSAPP_APP=str(T / "no-app"))
    check("I10 the keys road notes a missing extension", "note  WhatsApp's Intents extension" in out, True)
    line = next((ln for ln in out.splitlines() if ln.startswith("ok    unattended sends")), "")
    check("I10 unattended targets named, never counted",
          ("#1 Ada (person)" in line, "#4 Linus (person (private id))" in line, "(send.unattended_to)" in line,
           PAIRED in line), (True, True, True, False))
    config_file.write_text(json.dumps({"send": {"road": "tap", "unattended_to": ["Nobody"]}, "ideas": ideas}))
    rc, out, _ = i("check")
    check("I10 a bad road and target fail check",
          (rc, "FAIL  send.road must be one of" in out, "FAIL  send.unattended_to's 'Nobody'" in out), (1, True, True))
    config_file.write_text(json.dumps({"ideas": ideas}))

    # I11 — install --shortcuts: the missing shortcuts, unsigned, into a fresh private folder; no number printed
    tmp = T / "i-tmp"
    tmp.mkdir()

    def made():
        return sorted(tmp.glob("whatsapp-rig-shortcuts-*"))

    rc, out, _ = i("install", "--shortcuts", "--check")
    check("I11 --check: both present", (rc, "ok    the shortcuts: both present" in out), (0, True))
    rc, out, _ = i("install", "--shortcuts", "--check", SC_NAMES="whatsapp-rig self", TMPDIR=str(tmp))
    check("I11 --check: one owed, nothing written",
          (rc, "owed  the shortcuts: 'whatsapp-rig send' missing" in out, made()), (1, True, []))
    rc, out, _ = i("install", "--shortcuts", "--check", SC_LIST_FAIL="1")
    check("I11 --check: an unreadable list is owed", (rc, "owed  the shortcuts: not readable" in out), (1, True))
    rc, out, _ = i("install", "--shortcuts", TMPDIR=str(tmp))
    check("I11 both present: nothing written", (rc, "nothing written" in out, made()), (0, True, []))
    rc, out, err = i("install", "--shortcuts", SC_NAMES="whatsapp-rig self", TMPDIR=str(tmp))
    folders = made()
    files = sorted(f.name for f in folders[0].iterdir()) if len(folders) == 1 else None
    check("I11 only the missing shortcut is written",
          (rc, files, "made  whatsapp-rig send" in out), (0, ["whatsapp-rig send.unsigned.shortcut"], True))
    check("I11 the folder is private", folders[0].stat().st_mode & 0o777, 0o700)
    private("11 one written", out, err)
    with open(folders[0] / "whatsapp-rig send.unsigned.shortcut", "rb") as f:
        doc = plistlib.load(f)
    acts = [x["WFWorkflowActionIdentifier"].rsplit(".", 1)[1] for x in doc["WFWorkflowActions"]]
    check("I11 the send shortcut: a dictionary in, to and text, Send Message",
          acts, ["dictionary", "getvalueforkey", "getvalueforkey", "sendmessage"])
    keys = [x["WFWorkflowActionParameters"].get("WFDictionaryKey") for x in doc["WFWorkflowActions"][1:3]]
    app = doc["WFWorkflowActions"][3]["WFWorkflowActionParameters"]["IntentAppDefinition"]["BundleIdentifier"]
    check("I11 its keys and app", (keys, app), (["to", "text"], "net.whatsapp.WhatsApp"))
    check("I11 the send shortcut alone claims no number", ("holds your number" in out, NUM in str(doc)), (False, False))
    cmds = [ln for ln in out.splitlines() if ln.startswith("shortcuts sign ")]
    check("I11 each sign command stands alone on its line, quoted",
          (len(cmds), cmds[0].endswith(".shortcut'") if cmds else None, "click Add" in "".join(cmds)), (1, True, False))
    shutil.rmtree(folders[0])
    rc, out, err = i("install", "--shortcuts", SC_LIST_FAIL="1", TMPDIR=str(tmp))
    folders = made()
    files = sorted(f.name for f in folders[0].iterdir()) if len(folders) == 1 else None
    check("I11 an unreadable list writes both, with a note",
          (rc, files, "note  the shortcuts could not be listed" in out),
          (0, ["whatsapp-rig self.unsigned.shortcut", "whatsapp-rig send.unsigned.shortcut"], True))
    private("11 both written", out, err)
    with open(folders[0] / "whatsapp-rig self.unsigned.shortcut", "rb") as f:
        doc = plistlib.load(f)
    params = [x["WFWorkflowActionParameters"] for x in doc["WFWorkflowActions"]]
    check("I11 the self shortcut holds the own number, then sends the input to it",
          (params[1].get("WFTextActionText"), params[2]["WFSendMessageActionRecipients"]["Value"]["OutputUUID"]),
          ("+" + NUM, params[1]["UUID"]))
    shutil.rmtree(folders[0])
    noown = T / "i-noown"
    make_store(noown, now)
    (noown / "Library/Preferences/group.net.whatsapp.WhatsApp.shared.plist").unlink()
    rc, _, err = i("install", "--shortcuts", SC_NAMES="", TMPDIR=str(tmp), WHATSAPP_RIG_WHATSAPP_DIR=str(noown))
    check("I11 no own number refuses, nothing written", (rc, "no own number" in err, made()), (2, True, []))
    rc, out, _ = i("install", "--shortcuts", SC_NAMES="whatsapp-rig self", TMPDIR=str(tmp),
                   WHATSAPP_RIG_WHATSAPP_DIR=str(noown))
    check("I11 the send shortcut needs no own number", (rc, len(made()), "made  whatsapp-rig send" in out), (0, 1, True))
    shutil.rmtree(made()[0])
    rc, _, _ = i("install")
    rc2, _, _ = i("install", "--schedule", "--shortcuts")
    check("I11 install takes exactly one of --schedule and --shortcuts", (rc, rc2), (2, 2))


def time_iso(ts):
    import datetime as dt
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).isoformat(timespec="seconds")


if __name__ == "__main__":
    sys.exit(main())
