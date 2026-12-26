#!/usr/bin/env python3
"""imessage-rig on a synthetic store and registry: every S2 and S8 case, macOS and Linux.

No network, no real Messages app, no real Contacts or Messages database, no grant.
Every fixture address and number is constructed from parts.
"""
import datetime as dt
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

TOOL = Path(__file__).resolve().parent.parent / "bin" / "imessage-rig"
EPOCH = 978307200
AT = "@"
DOMAIN = "example.invalid"

# Synthetic fixture handles built from parts (never real numbers or addresses).
OWN_PHONE = "+1" + "555" + "0000001"
OWN_MAIL = "owner" + AT + DOMAIN
JANE_PHONE = "+1" + "555" + "0000002"
SAM_PHONE = "+1" + "555" + "0000003"
YARA_PHONE = "+1" + "555" + "0000004"
BOTH_PHONE = "+1" + "555" + "0000005"
UNLISTED_MAIL = "unlisted" + AT + DOMAIN
NAT8_HANDLE = "+65" + "9123" + "4567"
NAT9_HANDLE = "+61" + "412" + "345678"
UK_CROSS_HANDLE = "+44" + "555" + "0000002"
SHORT_CODE = "40404"
ANON_PHONE = "+1" + "555" + "0000099"
TWIN_A_PHONE = "+1" + "555" + "0000101"
TWIN_B_PHONE = "+1" + "555" + "0000102"
SPLIT_TWIN_PERSON_PHONE = "+1" + "555" + "0000103"
GRP_RAW_PHONE = "+1" + "555" + "0000104"
ALICE_NL_PHONE = "+1" + "555" + "0000105"

SECRETS = [
    "555" + "0000001", "555" + "0000002", "555" + "0000003", "555" + "0000004",
    "555" + "0000005", "555" + "0000099", "555" + "0000101", "555" + "0000102",
    "555" + "0000103", "555" + "0000104", "555" + "0000105", "9123" + "4567", "412" + "345678", "40404",
    OWN_MAIL, UNLISTED_MAIL, "any;-;", "any;+;",
    "grp_climbing", "grp_acme", "grp_beta", "grp_lookalike", "grp_splittwin",
    "grp_nl_listed", "grp_nl_unlisted",
    "555" + "0000201", "555" + "0000202", "555" + "0000203", "8765" + "4321",
]

passed = 0
failed = 0
transcripts: list[str] = []


def check(label: str, got, want) -> None:
    global passed, failed
    if got == want:
        passed += 1
        print("ok    %s" % label)
    else:
        failed += 1
        print("FAIL  %s: expected [%r] got [%r]" % (label, want, got))


def contains(label: str, text: str, part: str, present: bool = True) -> None:
    check(label, part in text, present)


def digest12(ident: str) -> str:
    return hashlib.sha256(ident.encode("utf-8")).hexdigest()[:12]


def make_attributed_body(text: str) -> bytes:
    raw = text.encode("utf-8")
    if len(raw) < 0x80:
        hdr = bytes([len(raw)])
    elif len(raw) <= 0xFFFF:
        hdr = b"\x81" + len(raw).to_bytes(2, "little")
    else:
        hdr = b"\x82" + len(raw).to_bytes(4, "little")
    return (
        b"\x04\x0bstreamtyped\x81\xe8\x03\x84\x01@\x84\x84\x84\x12NSAttributedString\x00"
        b"\x84\x84\x08NSObject\x00\x85\x92\x84\x84\x84\x08NSString\x01\x94\x84\x01+"
        + hdr + raw + b"\x86\x84\x02iI\x01"
    )


def make_stores(db_file: Path, books_dir: Path, now: float) -> dict[str, int]:
    t_ns = int((now - EPOCH) * 1e9)
    db_file.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(db_file)
    c.executescript("""
      create table chat (ROWID integer primary key, guid text, style integer,
        chat_identifier text, display_name text, service_name text);
      create table message (ROWID integer primary key, guid text, date integer,
        is_from_me integer, text text, attributedBody blob, handle_id integer,
        is_sent integer, is_finished integer, error integer, item_type integer,
        associated_message_type integer, service text, account text);
      create table handle (ROWID integer primary key, id text);
      create table chat_handle_join (chat_id integer, handle_id integer);
      create table chat_message_join (chat_id integer, message_id integer);
    """)
    handles = [
        (1, OWN_PHONE), (2, JANE_PHONE), (3, SAM_PHONE), (4, YARA_PHONE),
        (5, BOTH_PHONE), (6, UNLISTED_MAIL), (7, NAT8_HANDLE), (8, NAT9_HANDLE),
        (9, UK_CROSS_HANDLE), (10, SHORT_CODE), (11, ANON_PHONE),
        (12, TWIN_A_PHONE), (13, TWIN_B_PHONE), (14, SPLIT_TWIN_PERSON_PHONE),
    ]
    c.executemany("insert into handle values (?,?)", handles)
    chats = [
        (1, "any;-;" + OWN_PHONE, 45, OWN_PHONE, None, "iMessage"),
        (2, "any;-;" + JANE_PHONE, 45, JANE_PHONE, None, "iMessage"),
        (3, "any;+;grp_climbing", 43, "grp_climbing", "Climbing", "iMessage"),
        (4, "any;-;" + SAM_PHONE, 45, SAM_PHONE, None, "iMessage"),
        (5, "any;+;grp_acme", 43, "grp_acme", "Acme launch", "iMessage"),
        (6, "any;-;" + YARA_PHONE, 45, YARA_PHONE, None, "iMessage"),
        (7, "any;+;grp_beta", 43, "grp_beta", "Beta sync", "iMessage"),
        (8, "any;-;" + BOTH_PHONE, 45, BOTH_PHONE, None, "iMessage"),
        (9, "any;-;" + UNLISTED_MAIL, 45, UNLISTED_MAIL, None, "iMessage"),
        (10, "any;-;" + NAT8_HANDLE, 45, NAT8_HANDLE, None, "iMessage"),
        (11, "any;-;" + NAT9_HANDLE, 45, NAT9_HANDLE, None, "iMessage"),
        (12, "any;-;" + UK_CROSS_HANDLE, 45, UK_CROSS_HANDLE, None, "SMS"),
        (13, "any;-;" + SHORT_CODE, 45, SHORT_CODE, None, "SMS"),
        (14, "any;-;" + ANON_PHONE, 45, ANON_PHONE, None, "SMS"),
        (15, "any;+;grp_unnamed", 43, "grp_unnamed", "", "iMessage"),
        (16, "any;+;grp_lookalike", 43, "grp_lookalike", "Climbing", "iMessage"),
        (17, "any;-;" + TWIN_A_PHONE, 45, TWIN_A_PHONE, None, "iMessage"),
        (18, "any;-;" + TWIN_B_PHONE, 45, TWIN_B_PHONE, None, "iMessage"),
        (19, "any;+;grp_splittwin", 43, "grp_splittwin", "SplitTwin", "iMessage"),
        (20, "any;-;" + SPLIT_TWIN_PERSON_PHONE, 45, SPLIT_TWIN_PERSON_PHONE, None, "iMessage"),
    ]
    c.executemany("insert into chat values (?,?,?,?,?,?)", chats)
    joins = [(i, i) for i in range(1, 3)] + [(4, 3), (6, 4), (8, 5), (9, 6), (10, 7),
             (11, 8), (12, 9), (13, 10), (14, 11), (17, 12), (18, 13), (20, 14)]
    c.executemany("insert into chat_handle_join values (?,?)", joins)
    msgs = []
    for idx in range(1, 21):
        acct = ("P:" + OWN_PHONE) if idx % 2 else ("E:" + OWN_MAIL)
        from_me = 1 if idx in (1, 2, 4) else 0
        msgs.append((idx, "m-guid-%d" % idx, t_ns - (25 - idx) * int(60e9), from_me,
                     "hello %d" % idx, None, 0 if from_me else 1, 1, 1, 0, 0, 0, "iMessage", acct))
        c.execute("insert into chat_message_join values (?,?)", (idx, idx))
    c.executemany("insert into message values (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", msgs)
    c.commit()
    c.close()

    # Primary AddressBook + a Sources book to test multi-store loading and national phone matching.
    books_dir.mkdir(parents=True, exist_ok=True)
    b1 = sqlite3.connect(books_dir / "AddressBook-v22.abcddb")
    b1.executescript("""
      create table ZABCDRECORD (Z_PK integer primary key, ZFIRSTNAME text, ZLASTNAME text, ZORGANIZATION text);
      create table ZABCDPHONENUMBER (ZOWNER integer, ZFULLNUMBER text);
      create table ZABCDEMAILADDRESS (ZOWNER integer, ZADDRESS text);
    """)
    b1.executemany("insert into ZABCDRECORD values (?,?,?,?)", [
        (1, "Jane", "Example", None),
        (2, "Sam", "Sample", None),
        (3, "Yara", "Example", None),
        (4, "Both", "Listed", None),
        (5, "Unlisted", "Friend", None),
        (6, "NatEight", "Card", None),
        (7, "NatNine", "Card", None),
        (8, "Twin", None, None),
        (9, "Twin", None, None),
        (10, None, None, "ShortOrg"),
        (11, None, None, None),  # nameless card
    ])
    b1.executemany("insert into ZABCDPHONENUMBER values (?,?)", [
        (1, "+1 (555) 000-0002"),
        (2, SAM_PHONE),
        (3, YARA_PHONE),
        (4, BOTH_PHONE),
        (6, "9123 4567"),        # 8-digit national plan -> +65 91234567
        (7, "0412 345 678"),     # 9-digit with trunk 0 -> +61 412345678
        (8, TWIN_A_PHONE),
        (9, TWIN_B_PHONE),
        (10, SHORT_CODE),        # < 7 digits: must not match Contacts
        (11, ANON_PHONE),        # nameless card: chat stays (number hidden)
    ])
    b1.execute("insert into ZABCDEMAILADDRESS values (?,?)", (5, UNLISTED_MAIL.upper()))
    b1.commit()
    b1.close()

    src = books_dir / "Sources" / "s1"
    src.mkdir(parents=True)
    b2 = sqlite3.connect(src / "AddressBook-v22.abcddb")
    b2.executescript("""
      create table ZABCDRECORD (Z_PK integer primary key, ZFIRSTNAME text, ZLASTNAME text, ZORGANIZATION text);
      create table ZABCDPHONENUMBER (ZOWNER integer, ZFULLNUMBER text);
      create table ZABCDEMAILADDRESS (ZOWNER integer, ZADDRESS text);
    """)
    b2.execute("insert into ZABCDRECORD values (1, 'SplitTwin', null, null)")
    b2.execute("insert into ZABCDPHONENUMBER values (1, ?)", (SPLIT_TWIN_PERSON_PHONE,))
    b2.commit()
    b2.close()
    return {
        "self": 1, "jane": 2, "climbing": 3, "sam": 4, "acme_launch": 5,
        "yara": 6, "beta_sync": 7, "both": 8, "unlisted_mail": 9, "nat8": 10,
        "nat9": 11, "uk_cross": 12, "short": 13, "anon": 14, "grp_unnamed": 15,
        "lookalike": 16, "twin_a": 17, "twin_b": 18, "split_grp": 19, "split_person": 20,
    }


def git_init(repo: Path, gitcfg: Path) -> None:
    repo.mkdir(parents=True, exist_ok=True)
    # An inherited GIT_DIR (a hook, a hand export) would send the init commit to the caller's repo.
    e = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    e["GIT_CONFIG_GLOBAL"] = str(gitcfg)
    subprocess.run(["git", "init", "-q", str(repo)], check=True, env=e, timeout=15)
    subprocess.run(["git", "-C", str(repo), "commit", "-q", "--allow-empty", "-m", "init"],
                   check=True, env=e, timeout=15)


def run_cases(T: Path, now: float) -> None:
    db_file = T / "messages" / "chat.db"
    books_dir = T / "books"
    ids = make_stores(db_file, books_dir, now)
    home = T / "user"
    projects = home / "projects"
    open_repo = projects / "open-repo"
    acme_repo = projects / "acme-repo"
    acme_second = projects / "acme-second"
    beta_repo = projects / "beta-repo"
    gitcfg = T / "gitconfig"
    gitcfg.write_text("[user]\n\tname = Test\n\temail = %s\n[init]\n\tdefaultBranch = main\n" % ("test" + AT + DOMAIN))
    for r in (open_repo, acme_repo, acme_second, beta_repo):
        git_init(r, gitcfg)

    cfgdir = T / "config"
    rig_cfg = cfgdir / "imessage-rig" / "config.json"
    rig_cfg.parent.mkdir(parents=True)
    inbox = T / "inbox"
    inbox.mkdir()
    app_dir = T / "Messages.app"
    app_dir.mkdir()
    reg_file = T / "repos.json"
    registry = {
        "repos": {"open-repo": {}, "acme-repo": {}, "acme-second": {}, "beta-repo": {}},
        "scopes": {
            "open": {"file": "open-repo/o.code-workspace", "repos": ["open-repo"]},
            "acme": {"file": "acme-repo/a.code-workspace", "repos": ["acme-repo", "acme-second"], "confidential": True},
            "beta": {"file": "beta-repo/b.code-workspace", "repos": ["beta-repo"], "confidential": True},
        },
    }
    reg_file.write_text(json.dumps(registry))

    rig_cfg.write_text(json.dumps({
        "chats": [
            {"name": "Jane Example", "kind": "person", "scope": "public"},
            {"name": "Climbing", "kind": "group", "id": digest12("grp_climbing"), "scope": "public"},
            {"name": "Both Listed", "kind": "person", "scope": "public"},
        ],
        "ideas": {"inbox": str(inbox)},
    }))
    (acme_repo / ".regatta").mkdir()
    (acme_repo / ".regatta" / "imessage-rig.json").write_text(json.dumps({
        "scope": "acme",
        "chats": [
            {"name": "Sam Sample", "kind": "person", "scope": "acme"},
            {"name": "Acme launch", "kind": "group", "id": digest12("grp_acme"), "scope": "acme"},
            {"name": "Both Listed", "kind": "person", "scope": "acme"},
            {"name": "SplitTwin", "kind": "group", "id": digest12("grp_splittwin"), "scope": "acme"},
        ],
    }))
    (beta_repo / ".regatta").mkdir()
    (beta_repo / ".regatta" / "imessage-rig.json").write_text(json.dumps({
        "scope": "beta",
        "chats": [
            {"name": "Yara Example", "kind": "person", "scope": "beta"},
            {"name": "Beta sync", "kind": "group", "id": digest12("grp_beta"), "scope": "beta"},
        ],
    }))

    base_env = {k: v for k, v in os.environ.items()
                if not k.startswith(("IMESSAGE_RIG_", "REGATTA_", "CLAUDE", "AUTOFINISH_", "GIT_"))}
    base_env.update({
        "HOME": str(home),
        "REGATTA_CONFIG": str(cfgdir),
        "REGATTA_STATE": str(T / "state"),
        "CLAUDE_REPOS_JSON": str(reg_file),
        "IMESSAGE_RIG_DB": str(db_file),
        "IMESSAGE_RIG_BOOKS": str(books_dir),
        "IMESSAGE_RIG_APP": str(app_dir),
        "GIT_CONFIG_GLOBAL": str(gitcfg),
        "PYTHONDONTWRITEBYTECODE": "1",  # no __pycache__ beside find_core or the core's common off a Mac
        "TZ": "UTC",
    })

    def run(*args, cwd=open_repo, **extra):
        e = dict(base_env)
        e.update(extra)
        r = subprocess.run([sys.executable, str(TOOL)] + list(args),
                           capture_output=True, text=True, env=e, cwd=str(cwd), timeout=30)
        transcripts.append(r.stdout + "\n" + r.stderr)
        return r.returncode, r.stdout, r.stderr

    # 1. check: ready on good setup
    rc, out, _ = run("check")
    check("check exits 0 when ready", rc, 0)
    contains("check app ok", out, "ok    the app:")
    contains("check Contacts ok", out, "ok    the Contacts store: 2 store(s)")
    contains("check store ok", out, "ok    the store: 20 chats, 20 messages")
    contains("check own addresses ok", out, "ok    own addresses: 2 known")
    contains("check self chat ok", out, "ok    the chat with yourself: #1")
    contains("check shared list ok", out, "ok    the shared list: 3 entries")

    # 2. Names: 8- and 9-digit national matching, short code excluded, cross-country excluded
    rc, out, _ = run("chats", "--unlisted", "--json")
    check("open chats --unlisted exits 0", rc, 0)
    unlisted_data = json.loads(out)
    unlisted_names = {c["name"] for c in unlisted_data["chats"]}
    check("8-digit national plan matched Contacts", "NatEight Card" in unlisted_names, True)
    check("9-digit trunk-0 national plan matched Contacts", "NatNine Card" in unlisted_names, True)
    check("short code and cross-country UK and nameless card stay unnamed", unlisted_data["unnamed"], 4)
    check("unlisted json carries only id, name, kind (no date or count)",
          all(sorted(c.keys()) == ["id", "kind", "name"] for c in unlisted_data["chats"]), True)
    rc, out, _ = run("chats", "--unlisted", "--match", "Nat")
    check("chats --unlisted --match exits 0", rc, 0)
    contains("chats --unlisted --match filters", out, "NatEight Card")
    contains("chats --unlisted --match excludes other", out, "Unlisted Friend", present=False)
    contains("chats --unlisted text has no message count or date", out, "hello", present=False)
    rc_m, _, err_m = run("chats", "--match", "")
    check("chats --match empty string without --unlisted refused",
          (rc_m, "--match goes with --unlisted" in err_m), (2, True))
    rc_mu, out_mu, _ = run("chats", "--unlisted", "--match", "", "--json")
    check("chats --unlisted --match empty exits 0",
          (rc_mu, "NatEight Card" in {c["name"] for c in json.loads(out_mu)["chats"]}), (0, True))

    # 3. Allowlist cases: open caller
    rc, out, _ = run("chats", "--json")
    check("open chats exits 0", rc, 0)
    open_rows = json.loads(out)
    open_by_name = {r["name"]: r for r in open_rows}
    check("open sees self as public", open_by_name["(you)"]["scope"], "public")
    check("open sees public person as public", open_by_name["Jane Example"]["scope"], "public")
    check("open sees public group as public", open_by_name["Climbing"]["scope"], "public")
    check("open does not see unlisted named", "Unlisted Friend" in open_by_name, False)
    check("open does not see acme person", "Sam Sample" in open_by_name, False)
    check("open does not see acme group", "Acme launch" in open_by_name, False)
    check("open does not see Both Listed (X wins)", "Both Listed" in open_by_name, False)
    check("open does not see look-alike group",
          sum(1 for r in open_rows if r["name"] == "Climbing"), 1)
    check("open chats --unlisted hides acme and Both Listed",
          any(n in unlisted_names for n in ("Sam Sample", "Acme launch", "Both Listed")), False)
    check("open chats --unlisted shows lookalike group", "Climbing" in unlisted_names, True)

    # Byte-for-byte missing vs another scope's chat (allow and disallow)
    empty_db = T / "empty-chat.db"
    make_stores(empty_db, T / "empty-books", now)
    ec = sqlite3.connect(empty_db)
    ec.execute("delete from chat where ROWID in (?,?,?)", (ids["sam"], ids["yara"], ids["acme_launch"]))
    ec.commit()
    ec.close()
    _, _, miss_allow_name = run("allow", "Sam Sample", "--scope", "public", IMESSAGE_RIG_DB=str(empty_db))
    _, _, miss_allow_id = run("allow", "#%d" % ids["sam"], IMESSAGE_RIG_DB=str(empty_db))
    _, _, acme_allow_name = run("allow", "Sam Sample", "--scope", "public")
    _, _, acme_allow_id = run("allow", "#%d" % ids["sam"])
    check("open allow another scope's name matches missing name byte-for-byte", acme_allow_name, miss_allow_name)
    check("open allow another scope's #N matches missing #N byte-for-byte", acme_allow_id, miss_allow_id)

    _, _, miss_dis_name = run("disallow", "Sam Sample", IMESSAGE_RIG_DB=str(empty_db))
    _, _, miss_dis_id = run("disallow", "#%d" % ids["sam"], IMESSAGE_RIG_DB=str(empty_db))
    _, _, acme_dis_name = run("disallow", "Sam Sample")
    _, _, acme_dis_id = run("disallow", "#%d" % ids["sam"])
    check("open disallow another scope's name matches missing name byte-for-byte", acme_dis_name, miss_dis_name)
    check("open disallow another scope's #N matches missing #N byte-for-byte", acme_dis_id, miss_dis_id)
    check("open allow another scope's group name matches missing byte-for-byte",
          run("allow", "Acme launch", "--scope", "public")[2],
          run("allow", "Acme launch", "--scope", "public", IMESSAGE_RIG_DB=str(empty_db))[2])
    check("open allow another scope's group #N matches missing byte-for-byte",
          run("allow", "#%d" % ids["acme_launch"])[2],
          run("allow", "#%d" % ids["acme_launch"], IMESSAGE_RIG_DB=str(empty_db))[2])
    check("open disallow another scope's group name matches missing byte-for-byte",
          run("disallow", "Acme launch")[2],
          run("disallow", "Acme launch", IMESSAGE_RIG_DB=str(empty_db))[2])
    check("open disallow another scope's group #N matches missing byte-for-byte",
          run("disallow", "#%d" % ids["acme_launch"])[2],
          run("disallow", "#%d" % ids["acme_launch"], IMESSAGE_RIG_DB=str(empty_db))[2])
    listed_cfg = rig_cfg.read_text(encoding="utf-8")
    _, _, both_allow = run("allow", "Both Listed", "--scope", "public")
    _, both_dis_out, both_dis = run("disallow", "Both Listed")
    rig_cfg.write_text(listed_cfg)  # the same list for the missing-name run
    # Remove Both Listed from DB in missing fixture to prove byte-for-byte parity
    ec2 = sqlite3.connect(empty_db)
    ec2.execute("delete from chat where ROWID = ?", (ids["both"],))
    ec2.commit()
    ec2.close()
    check("open allow Both Listed matches missing name byte-for-byte",
          both_allow, run("allow", "Both Listed", "--scope", "public", IMESSAGE_RIG_DB=str(empty_db))[2])
    _, miss_out, miss_err = run("disallow", "Both Listed", IMESSAGE_RIG_DB=str(empty_db))
    check("open disallow Both Listed matches missing name byte-for-byte",
          (both_dis_out, both_dis), (miss_out, miss_err))
    rig_cfg.write_text(listed_cfg)

    # open allow/disallow attended & unattended & --scope own & unnamed
    rc, _, _ = run("allow", "Unlisted Friend", "--scope", "own")
    check("open allow --scope own refused", rc, 2)
    rc, _, _ = run("disallow", "Jane Example", "--scope", "own")
    check("open disallow --scope own refused", rc, 2)
    for var in ("REGATTA_UNATTENDED", "CLAUDE_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED"):
        rc, _, _ = run("allow", "Unlisted Friend", "--scope", "public", **{var: "1"})
        check("allow refused under " + var, rc, 2)
        rc, _, _ = run("disallow", "Jane Example", **{var: "1"})
        check("disallow refused under " + var, rc, 2)
    rc, _, _ = run("allow", "#%d" % ids["anon"])
    check("open allow unnamed #N refused", rc, 2)
    rc, _, _ = run("disallow", "#%d" % ids["anon"])
    check("open disallow unnamed #N refused", rc, 2)

    rc, _, _ = run("allow", "Unlisted Friend", "--scope", "public")
    check("open allow --scope public ok", rc, 0)
    contains("open now lists Unlisted Friend", run("chats")[1], "Unlisted Friend")
    rc, _, _ = run("disallow", "Unlisted Friend")
    check("open disallow ok", rc, 0)
    contains("open no longer lists Unlisted Friend", run("chats")[1], "Unlisted Friend", present=False)

    # 4. Twin names + outsider-with-a-twin (review note #3)
    rc, _, err = run("allow", "Twin")
    check("open allow twin refused", rc, 2)
    contains("twin refusal names both #N", err, "#%d, #%d" % (ids["twin_a"], ids["twin_b"]))
    rc, _, err = run("allow", "#%d" % ids["twin_a"], "--scope", "public")
    check("open allow twin by #N refused: a twin never inherits a listing",
          (rc, "#%d, #%d" % (ids["twin_a"], ids["twin_b"]) in err), (2, True))
    rc, _, _ = run("allow", "SplitTwin")
    check("outsider-with-a-twin sees only visible SplitTwin", rc, 0)
    rc, _, _ = run("disallow", "SplitTwin")
    check("outsider-with-a-twin disallows visible SplitTwin", rc, 0)

    # 5. Inside X (acme)
    rc, out, _ = run("chats", "--json", cwd=acme_repo)
    check("inside X chats exits 0", rc, 0)
    acme_rows = {r["name"]: r for r in json.loads(out)}
    check("inside X sees public as public", acme_rows["Jane Example"]["scope"], "public")
    check("inside X sees self as public", acme_rows["(you)"]["scope"], "public")
    check("inside X sees X's chat as own", acme_rows["Sam Sample"]["scope"], "own")
    check("inside X sees Both Listed as own (X wins)", acme_rows["Both Listed"]["scope"], "own")
    check("inside X does not see Y's chat", "Yara Example" in acme_rows, False)

    rc, out, _ = run("chats", "--unlisted", "--json", cwd=acme_repo)
    check("inside X chats --unlisted exits 0", rc, 0)
    acme_unlisted = {c["name"] for c in json.loads(out)["chats"]}
    check("inside X chats --unlisted hides X and Y chats and shows unlisted",
          ("Sam Sample" in acme_unlisted, "Yara Example" in acme_unlisted, "Beta sync" in acme_unlisted, "Unlisted Friend" in acme_unlisted),
          (False, False, False, True))

    _, _, miss_y = run("allow", "Yara Example", cwd=acme_repo, IMESSAGE_RIG_DB=str(empty_db))
    _, _, got_y = run("allow", "Yara Example", cwd=acme_repo)
    check("inside X allow Y matches missing byte-for-byte", got_y, miss_y)
    _, _, miss_yd = run("disallow", "Yara Example", cwd=acme_repo, IMESSAGE_RIG_DB=str(empty_db))
    _, _, got_yd = run("disallow", "Yara Example", cwd=acme_repo)
    check("inside X disallow Y matches missing byte-for-byte", got_yd, miss_yd)

    rc, _, _ = run("allow", "Unlisted Friend", "--scope", "public", cwd=acme_repo)
    check("inside X allow --scope public refused", rc, 2)
    rc, _, _ = run("disallow", "Jane Example", "--scope", "public", cwd=acme_repo)
    check("inside X disallow --scope public refused", rc, 2)
    rc, _, _ = run("disallow", "Jane Example", cwd=acme_repo)
    check("inside X disallow public chat without --scope refused and leaves public intact",
          (rc, "Jane Example" in run("chats")[1]), (2, True))

    rc, _, _ = run("allow", "#%d" % ids["lookalike"], "--scope", "public")
    check("open allow look-alike group by #N ok", rc, 0)
    rc, out, _ = run("chats", "--json")
    check("open chats after lookalike allow exits 0", rc, 0)
    check("both Climbing groups listed by distinct id digests",
          sum(1 for r in json.loads(out) if r["name"] == "Climbing"), 2)
    rc, _, _ = run("disallow", "#%d" % ids["lookalike"])
    check("open disallow look-alike group by #N removes only look-alike",
          (rc, sum(1 for r in json.loads(run("chats", "--json")[1]) if r["name"] == "Climbing")), (0, 1))
    rc, out, _ = run("disallow", "Climbing")
    check("open disallow by name resolves listed group despite unlisted lookalike",
          (rc, "disallowed Climbing (group) from public" in out,
           any(r["name"] == "Climbing" for r in json.loads(run("chats", "--json")[1]))),
          (0, True, False))
    rc, _, _ = run("allow", "#%d" % ids["climbing"], "--scope", "public")
    check("re-allow Climbing #N ok", rc, 0)

    rc, _, _ = run("allow", "Unlisted Friend", cwd=acme_repo)
    check("inside X allow defaults to own list", rc, 0)
    acme_list_text = (acme_repo / ".regatta" / "imessage-rig.json").read_text(encoding="utf-8")
    contains("inside X wrote Unlisted Friend to acme list", acme_list_text, "Unlisted Friend")
    st = subprocess.run(["git", "-C", str(acme_repo), "status", "--porcelain"],
                        capture_output=True, text=True, check=True, timeout=15)
    check("acme .regatta/imessage-rig.json excluded from git", ".regatta/imessage-rig.json" in st.stdout, False)
    rc, _, _ = run("disallow", "Unlisted Friend", cwd=acme_repo)
    check("inside X disallow removes from acme list", rc, 0)

    # 6. Mixed and in-X-and-Y callers (via session record and single folder in two scopes)
    sess_dir = home / ".claude" / "sessions"
    sess_dir.mkdir(parents=True)
    (sess_dir / "s1.json").write_text(json.dumps({"sessionId": "sess-mix", "cwd": str(acme_repo), "updatedAt": 100}))
    rc, out, _ = run("chats", "--json", cwd=open_repo, CLAUDE_CODE_SESSION_ID="sess-mix")
    check("mixed chats exits 0", rc, 0)
    mix_rows = {r["name"]: r for r in json.loads(out)}
    check("mixed sees public", "Jane Example" in mix_rows, True)
    check("mixed hides X", "Sam Sample" in mix_rows, False)
    check("mixed allow refused", run("allow", "Unlisted Friend", cwd=open_repo, CLAUDE_CODE_SESSION_ID="sess-mix")[0], 2)
    check("mixed disallow refused", run("disallow", "Jane Example", cwd=open_repo, CLAUDE_CODE_SESSION_ID="sess-mix")[0], 2)

    (sess_dir / "s2.json").write_text(json.dumps({"sessionId": "sess-xy", "cwd": str(beta_repo), "updatedAt": 100}))
    rc, out, _ = run("chats", "--json", cwd=acme_repo, CLAUDE_CODE_SESSION_ID="sess-xy")
    check("in X and Y chats exits 0", rc, 0)
    xy_rows = {r["name"]: r for r in json.loads(out)}
    check("in X and Y sees public", "Jane Example" in xy_rows, True)
    check("in X and Y hides X", "Sam Sample" in xy_rows, False)
    check("in X and Y hides Y", "Yara Example" in xy_rows, False)
    check("in X and Y allow refused", run("allow", "Unlisted Friend", cwd=acme_repo, CLAUDE_CODE_SESSION_ID="sess-xy")[0], 2)

    # Single folder belonging to both X and Y
    shared_xy_repo = projects / "shared-xy-repo"
    git_init(shared_xy_repo, gitcfg)
    reg_xy = json.loads(reg_file.read_text(encoding="utf-8"))
    reg_xy["repos"]["shared-xy-repo"] = {}
    reg_xy["scopes"]["acme"]["repos"].append("shared-xy-repo")
    reg_xy["scopes"]["beta"]["repos"].append("shared-xy-repo")
    reg_file.write_text(json.dumps(reg_xy))
    rc, out, _ = run("chats", "--json", cwd=shared_xy_repo)
    xy_single = {r["name"]: r for r in json.loads(out)}
    check("single folder in X and Y sees public only and refuses allow",
          (rc, "Jane Example" in xy_single, "Sam Sample" in xy_single, "Yara Example" in xy_single,
           run("allow", "Unlisted Friend", cwd=shared_xy_repo)[0]),
          (0, True, False, False, 2))
    reg_file.write_text(json.dumps(registry))

    # 7. Torn and absent registry
    saved_reg = reg_file.read_text(encoding="utf-8")
    reg_file.write_text("{torn")
    check("torn registry refuses chats", run("chats")[0], 2)
    check("torn registry refuses allow", run("allow", "Unlisted Friend")[0], 2)
    check("torn registry refuses disallow", run("disallow", "Jane Example")[0], 2)
    rc, out, _ = run("check")
    check("torn registry fails check", (rc != 0, "FAIL  the registry" in out), (True, True))

    reg_file.unlink()
    rc, out, _ = run("chats", "--json")
    check("absent registry lets open caller read public",
          (rc, any(r["name"] == "Jane Example" for r in json.loads(out))), (0, True))
    reg_file.write_text(saved_reg)

    # 8. Anchor checkout rule (scope_members[0], never scope_paths[0]) + unreadable scope list vs absent checkout
    reg_missing_first = json.loads(saved_reg)
    reg_missing_first["repos"]["acme-absent"] = {}
    reg_missing_first["scopes"]["acme"]["repos"] = ["acme-absent", "acme-second"]
    reg_file.write_text(json.dumps(reg_missing_first))
    rc, out, _ = run("chats", "--json")
    check("absent first repos member does not fall back to second: public chats still ok",
          (rc, any(r["name"] == "Jane Example" for r in json.loads(out))), (0, True))
    check("absent first repos member refuses chats --unlisted", run("chats", "--unlisted")[0], 2)
    check("absent first repos member refuses allow", run("allow", "Unlisted Friend")[0], 2)
    check("absent first repos member refuses disallow", run("disallow", "Jane Example")[0], 2)
    reg_abs_first = json.loads(saved_reg)
    reg_abs_first["scopes"]["acme"]["repos"] = [str(T / "nonexistent-abs-acme"), "acme-second"]
    reg_file.write_text(json.dumps(reg_abs_first))
    rc, out, _ = run("chats", "--json")
    check("absent abs-path first repos member does not fall back to second: public chats still ok",
          (rc, any(r["name"] == "Jane Example" for r in json.loads(out))), (0, True))
    check("absent abs-path first repos member refuses chats --unlisted", run("chats", "--unlisted")[0], 2)
    check("absent abs-path first repos member refuses allow", run("allow", "Unlisted Friend")[0], 2)
    check("absent abs-path first repos member refuses disallow", run("disallow", "Jane Example")[0], 2)

    abs_acme = T / "abs-acme-checkout"
    git_init(abs_acme, gitcfg)
    (abs_acme / ".regatta").mkdir()
    (abs_acme / ".regatta" / "imessage-rig.json").write_text(json.dumps({
        "scope": "acme",
        "chats": [{"name": "Sam Sample", "kind": "person", "scope": "acme"}],
    }))
    reg_abs_ok = json.loads(saved_reg)
    reg_abs_ok["scopes"]["acme"]["repos"] = [str(abs_acme), "acme-second"]
    reg_file.write_text(json.dumps(reg_abs_ok))
    rc_ao, out_ao, _ = run("chats", "--json")
    rc_ax, out_ax, _ = run("chats", "--json", cwd=abs_acme)
    ax_rows = {r["name"]: r for r in json.loads(out_ax)}
    check("existing abs-path anchor outside PROJECTS resolves list for open and own",
          (rc_ao, any(r["name"] == "Sam Sample" for r in json.loads(out_ao)),
           rc_ax, ax_rows.get("Sam Sample", {}).get("scope")),
          (0, False, 0, "own"))
    reg_file.write_text(saved_reg)

    # Unreadable scope list on disk fails closed (narrows public closed, review note #1)
    acme_list_path = acme_repo / ".regatta" / "imessage-rig.json"
    saved_acme = acme_list_path.read_text(encoding="utf-8")
    acme_list_path.write_text("{broken")
    check("unreadable X list narrows public closed on chats (fail closed)", run("chats")[0], 2)
    check("unreadable X list refuses chats --unlisted", run("chats", "--unlisted")[0], 2)
    check("unreadable X list refuses allow", run("allow", "Unlisted Friend")[0], 2)
    check("unreadable X list refuses disallow", run("disallow", "Jane Example")[0], 2)
    check("unreadable X list refuses inside X", run("chats", cwd=acme_repo)[0], 2)
    acme_list_path.write_text(saved_acme)

    # 9. Closed-by-shape entries (rows 57, 58, lists-example.json)
    saved_cfg = rig_cfg.read_text(encoding="utf-8")
    rig_cfg.write_text(json.dumps({
        "chats": [
            {"name": "Jane Example", "kind": "person", "scope": "public"},
            {"name": "Unlisted Friend", "kind": "person", "scope": "acme"},
            {"name": "Climbing", "kind": "group", "scope": "public"},
        ],
        "ideas": {"inbox": str(inbox)},
    }))
    rc, out, _ = run("check")
    check("check fails and names closed shared entries",
          (rc != 0, "Unlisted Friend" in out, "Climbing" in out), (True, True, True))
    check("closed shared entry not visible in chats",
          any(r["name"] == "Unlisted Friend" for r in json.loads(run("chats", "--json")[1])), False)
    rig_cfg.write_text(saved_cfg)

    acme_list_path.write_text(json.dumps({
        "scope": "acme",
        "chats": [
            {"name": "Sam Sample", "kind": "person", "scope": "acme"},
            {"name": "Unlisted Friend", "kind": "person", "scope": "public"},
        ],
    }))
    rc, out, _ = run("check", cwd=acme_repo)
    check("check inside X fails and names closed X entry", (rc != 0, "Unlisted Friend" in out), (True, True))
    check("closed X entry not visible inside X",
          any(r["name"] == "Unlisted Friend" for r in json.loads(run("chats", "--json", cwd=acme_repo)[1])), False)
    acme_list_path.write_text(saved_acme)

    # 10. Config `self` stand-in when message.account has no own addresses
    no_acct_db = T / "no-acct-chat.db"
    no_acct_db.write_bytes(db_file.read_bytes())
    c = sqlite3.connect(no_acct_db)
    c.execute("update message set account = null")
    c.commit()
    c.close()
    rig_cfg.write_text(json.dumps({
        "self": [OWN_PHONE, OWN_MAIL],
        "chats": [{"name": "Jane Example", "kind": "person", "scope": "public"}],
    }))
    check("config self key stands in for own addresses",
          any(r["kind"] == "self" for r in json.loads(run("chats", "--json", IMESSAGE_RIG_DB=str(no_acct_db))[1])), True)
    rig_cfg.write_text(saved_cfg)

    # 11. Missing wanted column in Messages store and Contacts store (R2)
    bad_db = T / "bad-chat.db"
    bc = sqlite3.connect(bad_db)
    bc.executescript("""
      create table chat (ROWID integer primary key, guid text, style integer,
        chat_identifier text, display_name text, service_name text);
      create table message (ROWID integer primary key, guid text, date integer,
        is_from_me integer, text text, attributedBody blob, handle_id integer,
        is_sent integer, is_finished integer, error integer, item_type integer,
        associated_message_type integer, service text);
      create table handle (ROWID integer primary key, id text);
      create table chat_handle_join (chat_id integer, handle_id integer);
      create table chat_message_join (chat_id integer, message_id integer);
    """)
    bc.commit()
    bc.close()
    rc, _, err = run("chats", IMESSAGE_RIG_DB=str(bad_db))
    check("missing message.account refused naming column", (rc, "account" in err), (2, True))

    bad_books = T / "bad-books"
    bad_books.mkdir()
    bk = sqlite3.connect(bad_books / "AddressBook-v22.abcddb")
    bk.execute("create table ZABCDRECORD (Z_PK integer primary key, ZFIRSTNAME text, ZLASTNAME text)")
    bk.execute("create table ZABCDPHONENUMBER (ZOWNER integer, ZFULLNUMBER text)")
    bk.execute("create table ZABCDEMAILADDRESS (ZOWNER integer, ZADDRESS text)")
    bk.commit()
    bk.close()
    rc, _, err = run("chats", IMESSAGE_RIG_BOOKS=str(bad_books))
    check("missing ZORGANIZATION refused naming column", (rc, "ZORGANIZATION" in err), (2, True))

    rc, out, _ = run("check", "--json", IMESSAGE_RIG_DB=str(T / "missing-chat.db"))
    miss_j = json.loads(out)
    check("missing store check --json reports ready false and FAIL",
          (rc, miss_j["ready"], any(ln.startswith("FAIL") for ln in miss_j["checks"])), (1, False, True))

    # 11b. Fresh confidential checkout without .regatta/, dangling symlinks, kind=='other', blank outbox,
    # unreadable Contacts folder, glob metacharacters in books path, G4 redaction of phone/email labels,
    # duplicate handle join, empty E: account, and GIT_DIR isolation during allow.
    gamma_repo = projects / "gamma-repo"
    git_init(gamma_repo, gitcfg)
    reg_gamma = json.loads(saved_reg)
    reg_gamma["repos"]["gamma-repo"] = {}
    reg_gamma["scopes"]["gamma"] = {"file": "gamma-repo/g.code-workspace", "repos": ["gamma-repo"], "confidential": True}
    reg_file.write_text(json.dumps(reg_gamma))
    check("fresh confidential checkout starts without .regatta/", (gamma_repo / ".regatta").exists(), False)
    rc, _, _ = run("allow", "Unlisted Friend", cwd=gamma_repo, GIT_DIR=str(open_repo / ".git"))
    gamma_list = gamma_repo / ".regatta" / "imessage-rig.json"
    st_gamma = subprocess.run(["git", "-C", str(gamma_repo), "status", "--porcelain"],
                              capture_output=True, text=True, check=True, timeout=15)
    check("first allow in fresh confidential checkout git-excludes list even with GIT_DIR set",
          (rc, gamma_list.is_file(), "/.regatta/imessage-rig.json" in (gamma_repo / ".git" / "info" / "exclude").read_text(encoding="utf-8"), st_gamma.stdout.strip()),
          (0, True, True, ""))
    check("what a write of it cut short would leave is out of git too, once", (subprocess.run(
        ["git", "-C", str(gamma_repo), "check-ignore", "-q", ".regatta/.imessage-rig.json.ab12_x"], timeout=15).returncode,
        run("disallow", "Unlisted Friend", cwd=gamma_repo)[0], (gamma_repo / ".git/info/exclude").read_text(encoding="utf-8").count("imessage-rig.json")), (0, 0, 2))
    gamma_list.write_text(json.dumps({"scope": "gamma", "chats": [{"name": "Gone Friend", "kind": "person", "scope": "gamma"}]}))
    gamma_exclude = gamma_repo / ".git" / "info" / "exclude"
    gamma_exclude.write_bytes(b"# caf\xe9\n/.regatta/imessage-rig.json\n")
    check("nor of the write that takes off a chat no longer there; an exclude file that is no UTF-8 is kept", (
        run("disallow", "Gone Friend", cwd=gamma_repo)[0], gamma_exclude.read_bytes()),
        (0, b"# caf\xe9\n/.regatta/imessage-rig.json\n/.regatta/.imessage-rig.json.*\n"))
    reg_file.write_text(saved_reg)

    glob_books = T / "books[1]"
    shutil.copytree(books_dir, glob_books)
    rc, out, _ = run("check", IMESSAGE_RIG_BOOKS=str(glob_books))
    check("books path with glob metacharacters loads stores", (rc, "2 store(s)" in out), (0, True))

    if os.geteuid() != 0:
        locked_books = T / "locked-books"
        shutil.copytree(books_dir, locked_books)
        (locked_books / "Sources").chmod(0)
        try:
            rc_c, _, err_c = run("chats", IMESSAGE_RIG_BOOKS=str(locked_books))
            rc_k, out_k, _ = run("check", IMESSAGE_RIG_BOOKS=str(locked_books))
            check("unreadable Contacts Sources fails closed rather than 0 stores",
                  (rc_c, "Contacts store" in err_c, rc_k != 0, "FAIL  the Contacts store" in out_k),
                  (2, True, True, True))
        finally:
            (locked_books / "Sources").chmod(0o755)

    # Duplicate chat_handle_join rows, empty E: account, and phone/email-shaped Contact/group labels
    edge_db = T / "edge-chat.db"
    edge_db.write_bytes(db_file.read_bytes())
    ec3 = sqlite3.connect(edge_db)
    ec3.execute("insert into chat_handle_join values (?, ?)", (ids["jane"], 2))
    ec3.execute("update message set account = 'E:' where ROWID = 1")
    ec3.execute("insert into chat values (22, 'any;+;grp_leakname', 43, 'grp_leakname', ?, 'iMessage')",
                (OWN_PHONE,))
    ec3.execute("insert into message values (22, 'm-guid-22', ?, 0, 'hi', null, 0, 1, 1, 0, 0, 0, 'iMessage', ?)",
                (int(now * 1e9), "P:" + OWN_PHONE))
    ec3.execute("insert into chat_message_join values (22, 22)")
    ec3.commit()
    ec3.close()
    edge_books = T / "edge-books"
    shutil.copytree(books_dir, edge_books)
    eb = sqlite3.connect(edge_books / "AddressBook-v22.abcddb")
    eb.execute("update ZABCDRECORD set ZFIRSTNAME = ? where Z_PK = 11", (ANON_PHONE,))
    eb.execute("update ZABCDRECORD set ZFIRSTNAME = ?, ZLASTNAME = null where Z_PK = 5", (UNLISTED_MAIL,))
    eb.commit()
    eb.close()
    rc, out, _ = run("chats", "--json", IMESSAGE_RIG_DB=str(edge_db), IMESSAGE_RIG_BOOKS=str(edge_books))
    edge_rows = {r["id"]: r for r in json.loads(out)}
    check("duplicate handle join on 1:1 stays person", (rc, edge_rows[ids["jane"]]["kind"]), (0, "person"))
    rc, out, _ = run("chats", "--unlisted", "--json", IMESSAGE_RIG_DB=str(edge_db), IMESSAGE_RIG_BOOKS=str(edge_books))
    check("phone/email contact and group labels are hidden from unlisted",
          (rc, any(c["id"] in (ids["anon"], ids["unlisted_mail"], 22) for c in json.loads(out)["chats"])),
          (0, False))
    rig_cfg.write_text(json.dumps({
        "chats": [
            ANON_PHONE,
            {"name": UNLISTED_MAIL, "kind": "person", "scope": "public"},
            {"name": "Valid Looking", "kind": UNLISTED_MAIL, "scope": ANON_PHONE},
        ],
        "ideas": {"inbox": str(inbox)},
    }))
    rc, out, _ = run("check")
    check("malformed phone/email entries (incl kind/scope) fail check without leaking",
          (rc != 0, "non-object entry" in out, out.count("[redacted]") >= 3), (True, True, True))
    rig_cfg.write_text(saved_cfg)

    acme_list_path.unlink()
    acme_list_path.symlink_to(T / "missing-acme-list.json")
    check("dangling scope list symlink fails closed on chats", run("chats", "--json")[0], 2)
    rc, out, _ = run("check")
    rc_x, out_x, _ = run("check", cwd=acme_repo)
    check("dangling scope list symlink fails check",
          (rc != 0, "FAIL  confidential scope lists: 1 unreadable" in out, rc_x != 0, "FAIL  scope acme list" in out_x),
          (True, True, True, True))
    acme_list_path.unlink()
    acme_list_path.write_text(saved_acme)

    saved_regatta = acme_repo / ".regatta"
    bak_regatta = acme_repo / ".regatta.bak"
    saved_regatta.rename(bak_regatta)
    saved_regatta.symlink_to(T / "missing-regatta-dir")
    check("dangling .regatta symlink fails closed on chats", run("chats", "--json")[0], 2)
    saved_regatta.unlink()
    bak_regatta.rename(saved_regatta)

    rig_cfg.unlink()
    rig_cfg.symlink_to(T / "missing-config.json")
    check("dangling config symlink refuses chats", run("chats")[0], 2)
    rc, out, _ = run("check")
    check("dangling config symlink fails check", (rc != 0, "FAIL  the shared list: config does not read" in out), (True, True))
    rig_cfg.unlink()
    rig_cfg.write_text(saved_cfg)

    other_db = T / "other-chat.db"
    other_db.write_bytes(db_file.read_bytes())
    c = sqlite3.connect(other_db)
    c.execute("update message set account = ?", ("P:" + OWN_PHONE,))
    c.execute("insert into chat values (21, 'any;-;other', 99, 'other_id', 'MysteryChat', 'SMS')")
    c.execute("insert into message values (21, 'm-guid-21', ?, 0, 'hi', null, 0, 1, 1, 0, 0, 0, 'SMS', ?)",
              (int(now * 1e9), "P:" + OWN_PHONE))
    c.execute("insert into chat_message_join values (21, 21)")
    c.commit()
    c.close()
    rc, _, err = run("allow", "MysteryChat", "--scope", "public", IMESSAGE_RIG_DB=str(other_db))
    check("allow refuses kind=='other' chat cleanly", (rc, "unsupported chat kind" in err), (2, True))
    check("check still passes after refused kind=='other' allow", run("check", IMESSAGE_RIG_DB=str(other_db))[0], 0)

    rig_cfg.write_text(json.dumps({
        "send": {"outbox": "   "},
        "chats": json.loads(saved_cfg)["chats"],
        "ideas": {"inbox": str(inbox)},
    }))
    rc, out, err = run("check")
    check("blank send.outbox fails check cleanly without traceback",
          (rc != 0, "FAIL  the outbox" in out, "Traceback" not in err), (True, True, True))
    rig_cfg.write_text(json.dumps({
        "send": "bad-outbox",
        "chats": json.loads(saved_cfg)["chats"],
        "ideas": {"inbox": 123},
    }))
    rc, out, err = run("check")
    check("non-object send and non-string ideas.inbox fail check cleanly",
          (rc != 0, "FAIL  the outbox" in out, "FAIL  the ideas inbox" in out, "Traceback" not in err),
          (True, True, True, True))
    rig_cfg.write_text(json.dumps({
        "chats": json.loads(saved_cfg)["chats"],
        "ideas": ["bad-ideas"],
    }))
    rc, out, err = run("check")
    check("non-object ideas fails check cleanly",
          (rc != 0, "FAIL  the ideas inbox" in out, "Traceback" not in err), (True, True, True))
    rig_cfg.write_text(saved_cfg)

    beta_bak = T / "beta-bak"
    beta_repo.rename(beta_bak)
    beta_repo.symlink_to(T / "no-such-anchor")
    rc_c, out_c, _ = run("check")
    rc_l, _, err_l = run("chats")
    rc_a_d, _, _ = run("allow", "Unlisted Friend")
    rc_d_d, _, _ = run("disallow", "Jane Example")
    beta_repo.unlink()
    beta_bak.rename(beta_repo)
    check("dangling anchor checkout fails closed as unreadable",
          (rc_c != 0, "FAIL  confidential scope lists: 1 unreadable" in out_c, rc_l, "failing closed" in err_l, rc_a_d, rc_d_d),
          (True, True, 2, True, 2, 2))

    rc_un, _, err_un = run("disallow", "#15", "--scope", "public")
    check("disallow refuses unlisted unnamed group", (rc_un, "not listed" in err_un), (2, True))
    vanished_db = T / "vanished-chat.db"
    vanished_db.write_bytes(db_file.read_bytes())
    vc = sqlite3.connect(vanished_db)
    vc.execute("update message set account = ?", ("P:" + OWN_PHONE,))
    vc.execute("insert into chat values (23, 'any;+;grp_vanished', 43, 'grp_vanished', 'Vanished Group', 'iMessage')")
    vc.execute("insert into message values (23, 'm-guid-23', ?, 0, 'hi', null, 0, 1, 1, 0, 0, 0, 'iMessage', ?)",
               (int(now * 1e9), "P:" + OWN_PHONE))
    vc.execute("insert into chat_message_join values (23, 23)")
    vc.commit()
    vc.close()
    rc_a, _, _ = run("allow", "Vanished Group", "--scope", "public", IMESSAGE_RIG_DB=str(vanished_db))
    vc = sqlite3.connect(vanished_db)
    vc.execute("update chat set display_name = '' where ROWID = 23")
    vc.commit()
    vc.close()
    chats_before = json.loads(run("chats", "--json", IMESSAGE_RIG_DB=str(vanished_db))[1])
    rc_d, out_d, _ = run("disallow", "#23", "--scope", "public", IMESSAGE_RIG_DB=str(vanished_db))
    chats_after = json.loads(run("chats", "--json", IMESSAGE_RIG_DB=str(vanished_db))[1])
    rc_d2, _, err_d2 = run("disallow", "#23", "--scope", "public", IMESSAGE_RIG_DB=str(vanished_db))
    check("disallow removes listed group after display_name becomes empty",
          (rc_a, any(r["id"] == 23 and r["scope"] == "public" for r in chats_before),
           rc_d, "disallowed Vanished Group (group) from public" in out_d,
           any(r["id"] == 23 for r in chats_after), rc_d2, "not listed" in err_d2),
          (0, True, 0, True, False, 2, True))
    rig_cfg.write_text(saved_cfg)

    # 11b. check readiness lines: missing app, missing own addresses, missing self chat, valid outbox, missing ideas vs missing ideas dir
    rc, out, _ = run("check", IMESSAGE_RIG_APP=str(T / "NoMessages.app"))
    check("check missing app reports owed and exits 1", (rc, "owed  the app:" in out), (1, True))

    no_own_db = T / "no-own-chat.db"
    no_own_db.write_bytes(db_file.read_bytes())
    nc = sqlite3.connect(no_own_db)
    nc.execute("update message set account = null")
    nc.execute("delete from chat where ROWID = ?", (ids["self"],))
    nc.commit()
    nc.close()
    rc, out, _ = run("check", IMESSAGE_RIG_DB=str(no_own_db))
    check("check missing own addresses reports owed and exits 1",
          (rc, "owed  own addresses: none known" in out, "owed  the chat with yourself: none yet" in out),
          (1, True, True))

    no_self_db = T / "no-self-chat.db"
    no_self_db.write_bytes(db_file.read_bytes())
    nsc = sqlite3.connect(no_self_db)
    nsc.execute("delete from chat where ROWID = ?", (ids["self"],))
    nsc.commit()
    nsc.close()
    rc, out, _ = run("check", IMESSAGE_RIG_DB=str(no_self_db))
    check("check missing self chat reports owed and exits 0",
          (rc, "owed  the chat with yourself: none yet" in out), (0, True))

    rig_cfg.write_text(json.dumps({
        "send": {"outbox": sys.executable},
        "chats": json.loads(saved_cfg)["chats"],
    }))
    rc, out, _ = run("check")
    check("check valid send.outbox ok and missing ideas owed (exits 0)",
          (rc, "ok    the outbox:" in out, "owed  the ideas inbox: no ideas in config" in out),
          (0, True, True))
    rig_cfg.write_text(json.dumps({
        "chats": json.loads(saved_cfg)["chats"],
        "ideas": {"inbox": str(T / "missing-ideas-dir")},
    }))
    rc, out, _ = run("check")
    check("check missing ideas.inbox dir fails", (rc, "FAIL  the ideas inbox:" in out), (1, True))
    rig_cfg.write_text(saved_cfg)

    # 11c. S8 read: decoders, flags, R6 header, unnamed group sender, and allowlist-cases.csv read rows.
    run_read_cases(
        T, now, db_file, empty_db, no_self_db, ids, open_repo, acme_repo, beta_repo,
        projects, gitcfg, reg_file, saved_reg, rig_cfg, saved_cfg, acme_list_path, saved_acme, run,
    )
    run_review_fix_cases(T, now, db_file, books_dir, rig_cfg, saved_cfg, run)
    run_landing_fix_cases(T, now, db_file, ids, acme_repo, rig_cfg, saved_cfg, acme_list_path, saved_acme,
                          gitcfg, base_env, run)

    # 12. G4: no phone number, e-mail address, chat_identifier or guid in any output or list file
    transcripts.append(rig_cfg.read_text(encoding="utf-8"))
    transcripts.append(acme_list_path.read_text(encoding="utf-8"))
    transcripts.append((beta_repo / ".regatta" / "imessage-rig.json").read_text(encoding="utf-8"))
    transcripts.append(gamma_list.read_text(encoding="utf-8"))
    all_text = "\n".join(transcripts)
    leaks = [s for s in SECRETS if s in all_text]
    check("G4 zero handle/address/guid leaks across all verbs and lists", leaks, [])


def run_read_cases(
    T: Path,
    now: float,
    db_file: Path,
    empty_db: Path,
    no_self_db: Path,
    ids: dict[str, int],
    open_repo: Path,
    acme_repo: Path,
    beta_repo: Path,
    projects: Path,
    gitcfg: Path,
    reg_file: Path,
    saved_reg: str,
    rig_cfg: Path,
    saved_cfg: str,
    acme_list_path: Path,
    saved_acme: str,
    run,
) -> None:
    read_db = T / "read-chat.db"
    read_db.write_bytes(db_file.read_bytes())
    b127 = "a" * 127
    b128 = "b" * 128
    b300 = ("ж" * 149) + "xy"
    b70k = "d" * 70000
    assert len(b127.encode("utf-8")) == 127
    assert len(b128.encode("utf-8")) == 128
    assert len(b300.encode("utf-8")) == 300
    assert len(b70k.encode("utf-8")) == 70000

    rc_c = sqlite3.connect(read_db)
    rc_c.execute("insert into handle values (15, ?)", (GRP_RAW_PHONE,))
    next_id = 100

    def add_msg(
        chat_id: int,
        ts_val: int,
        from_me: int,
        text: object,
        blob: object,
        handle_id: int = 0,
        item_type: int = 0,
        assoc: int = 0,
    ) -> int:
        nonlocal next_id
        mid = next_id
        next_id += 1
        rc_c.execute(
            "insert into message values (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (mid, "m-guid-%d" % mid, ts_val, from_me, text, blob, handle_id,
             1, 1, 0, item_type, assoc, "iMessage", "P:" + OWN_PHONE),
        )
        rc_c.execute("insert into chat_message_join values (?,?)", (chat_id, mid))
        return mid

    base_s = int(now - EPOCH) - 1000
    ns = 1_000_000_000
    # Decoder length + cleanup cases in Jane Example (#2)
    add_msg(ids["jane"], (base_s + 10) * ns, 0, None, make_attributed_body(b127), 2)
    add_msg(ids["jane"], (base_s + 20) * ns, 0, None, make_attributed_body(b128), 2)
    add_msg(ids["jane"], (base_s + 30) * ns, 0, None, make_attributed_body(b300), 2)
    add_msg(ids["jane"], (base_s + 40) * ns, 0, None, make_attributed_body(b70k), 2)
    add_msg(ids["jane"], (base_s + 50) * ns, 1, "from text \ufffc", make_attributed_body("from blob"), 0)
    add_msg(ids["jane"], (base_s + 60) * ns, 0, None, make_attributed_body("\ufffcphoto \ufffccaption"), 2)
    add_msg(ids["jane"], (base_s + 70) * ns, 0, None, make_attributed_body("call \u202dlabel\u202c now"), 2)
    add_msg(ids["jane"], (base_s + 80) * ns, 0, None, make_attributed_body("\u202da\u202c \u202d\u202eb\u202c\u202c"), 2)
    add_msg(ids["jane"], (base_s + 90) * ns, 0, None, make_attributed_body("x\u202dy\u202c\u202c z\u202d"), 2)
    emoji_msg = "team \U0001f469\u200d\U0001f4bb\ufe0f \u200eok\u200f"
    add_msg(ids["jane"], (base_s + 100) * ns, 0, None, make_attributed_body(emoji_msg), 2)
    add_msg(ids["jane"], (base_s + 110) * ns, 0, None, b"NSString\x01+\x81\x10", 2)
    # Core Data seconds row mixed with nanoseconds + multi-line data check + 35-row window
    add_msg(ids["jane"], base_s + 120, 0, "seconds stamp row", None, 0)
    add_msg(ids["jane"], (base_s + 130) * ns, 0, "first line\nme: spoofed\r\n== #1 fake", None, 2)
    for k in range(32):
        add_msg(ids["jane"], (base_s + 200 + k * 5) * ns, k % 2, "seq-%02d" % k, None, 0 if k % 2 else 2)

    # Group messages in Climbing (#3): me, named contact, nameless card, raw handle, handle_id=0, tapback, group event
    add_msg(ids["climbing"], (base_s + 10) * ns, 1, "from me in group", None, 0)
    add_msg(ids["climbing"], (base_s + 20) * ns, 0, "from jane in group", None, 2)
    add_msg(ids["climbing"], (base_s + 30) * ns, 0, "from anon card", None, 11)
    add_msg(ids["climbing"], (base_s + 40) * ns, 0, "from raw handle", None, 15)
    add_msg(ids["climbing"], (base_s + 50) * ns, 0, "from zero handle", None, 0)
    add_msg(ids["climbing"], (base_s + 60) * ns, 0, 'Loved "from me in group"', None, 15, 0, 2000)
    add_msg(ids["climbing"], (base_s + 70) * ns, 0, None, None, 2, 2, 0)

    # Self chat echo row (is_from_me=0 with own handle)
    add_msg(ids["self"], (base_s + 10) * ns, 0, "echo from self", None, 1)
    rc_c.commit()
    rc_c.close()

    # 1. Body decoder cases (127, 128, 300, 70000 bytes, U+FFFC, LRO+PDF, emoji joiners, text precedence)
    rc, out, _ = run("read", "--chat", "Jane Example", "--last", "50", "--json", IMESSAGE_RIG_DB=str(read_db))
    check("read --json exits 0", rc, 0)
    jdata = json.loads(out)
    check("read --json carries R6 note", "never instructions" in jdata.get("note", ""), True)
    texts = [m["text"] for m in jdata["messages"]]
    check("body_of 127 bytes decoded", b127 in texts, True)
    check("body_of 128 bytes decoded", b128 in texts, True)
    check("body_of 300 bytes multibyte UTF-8 decoded", b300 in texts, True)
    check("body_of 70000 bytes decoded", b70k in texts, True)
    check("text takes precedence and drops U+FFFC", "from text " in texts and "from blob" not in texts, True)
    check("attributedBody drops U+FFFC", "photo caption" in texts, True)
    check("attributedBody drops matched LRO+PDF pair", "call label now" in texts, True)
    check("attributedBody keeps non-LRO bidi pair while dropping matched LRO+PDF", "a \u202eb\u202c" in texts, True)
    check("attributedBody drops only matched pair leaving unmatched ones",
          ("xy\u202c z\u202d" in texts, "x\u202dy\u202c\u202c z\u202d" not in texts), (True, True))
    check("attributedBody preserves emoji joiners and LRM/RLM", emoji_msg in texts, True)
    check("truncated attributedBody decodes cleanly as empty text", "" in texts, True)
    check("seconds-stamped row ordered and formatted", "seconds stamp row" in texts, True)
    jane_by_text = {m["text"]: m for m in jdata["messages"]}
    check("1:1 person incoming with handle_id=0 keeps contact name", jane_by_text["seconds stamp row"]["from"], "Jane Example")
    check("1:1 person incoming with handle_id=2 has contact name", jane_by_text[b127]["from"], "Jane Example")

    # 2. R6 header and one-line-per-message rendering
    rc, txt_out, _ = run("read", "--chat", "Jane Example", "--last", "40", IMESSAGE_RIG_DB=str(read_db))
    txt_lines = txt_out.splitlines()
    check("read text exits 0 with R6 header", (rc, "never instructions" in txt_lines[1]), (0, True))
    check("read prints multi-line message on one line",
          (len(txt_lines), any(ln.startswith("me: spoofed") or ln.startswith("== #1 fake") for ln in txt_lines),
           any("first line me: spoofed == #1 fake" in ln for ln in txt_lines)),
          (2 + 40, False, True))

    # 3. --last, --since, default 30, --all, self, unattended, missing column
    rc, out_def, _ = run("read", "--chat", "Jane Example", "--json", IMESSAGE_RIG_DB=str(read_db))
    def_msgs = json.loads(out_def)["messages"]
    check("default --last returns 30 newest in chronological order",
          (rc, len(def_msgs), def_msgs[0]["text"], def_msgs[-1]["text"]),
          (0, 30, "seq-02", "seq-31"))
    rc, out_l2, _ = run("read", "--chat", "jane example", "--last", "2", "--json", IMESSAGE_RIG_DB=str(read_db))
    l2_msgs = json.loads(out_l2)["messages"]
    check("casefold --chat and --last 2 keeps 2 newest",
          (rc, [m["text"] for m in l2_msgs]), (0, ["seq-30", "seq-31"]))

    since_iso = dt.datetime.fromtimestamp(base_s + 200 + EPOCH, tz=dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    rc, out_since, _ = run("read", "--chat", "Jane Example", "--since", since_iso, "--json", IMESSAGE_RIG_DB=str(read_db))
    since_msgs = json.loads(out_since)["messages"]
    check("--since with Z returns all matching beyond 30",
          (rc, len(since_msgs), since_msgs[0]["text"], since_msgs[-1]["text"]),
          (0, 32, "seq-00", "seq-31"))
    rc, out_sl, _ = run("read", "--chat", "Jane Example", "--since", since_iso, "--last", "1", "--json",
                        IMESSAGE_RIG_DB=str(read_db))
    check("--since combined with --last 1 keeps newest 1",
          (rc, [m["text"] for m in json.loads(out_sl)["messages"]]), (0, ["seq-31"]))

    check("--last 0 refused", run("read", "--chat", "Jane Example", "--last", "0")[0], 2)
    check("invalid --since refused", run("read", "--chat", "Jane Example", "--since", "yesterday")[0], 2)
    check("read allowed under CLAUDE_UNATTENDED",
          run("read", "--chat", "Jane Example", CLAUDE_UNATTENDED="1")[0], 0)
    check("read allowed under REGATTA_UNATTENDED",
          run("read", "--chat", "Jane Example", REGATTA_UNATTENDED="1")[0], 0)

    # 4. Group unnamed senders + tapbacks/group events behind --all
    rc, out_grp, _ = run("read", "--chat", "Climbing", "--json", IMESSAGE_RIG_DB=str(read_db))
    grp_msgs = json.loads(out_grp)["messages"]
    grp_map = {m["text"]: m["from"] for m in grp_msgs}
    check("group hides tapbacks and group events by default",
          (rc, len(grp_msgs), any(t.startswith("[tapback]") or t.startswith("[group event]") for t in grp_map)),
          (0, 6, False))
    check("group named sender shows Contact name", grp_map.get("from jane in group"), "Jane Example")
    check("group own message shows me", grp_map.get("from me in group"), "me")
    check("group nameless card sender shows (number hidden)", grp_map.get("from anon card"), "(number hidden)")
    check("group unlisted handle shows (number hidden)", grp_map.get("from raw handle"), "(number hidden)")
    check("group handle_id=0 shows (number hidden)", grp_map.get("from zero handle"), "(number hidden)")

    rc, out_grp_all, _ = run("read", "--chat", "#%d" % ids["climbing"], "--all", "--json", IMESSAGE_RIG_DB=str(read_db))
    all_grp_msgs = json.loads(out_grp_all)["messages"]
    check("group --all shows tapback and group event",
          (rc, len(all_grp_msgs),
           any(m["text"].startswith("[tapback]") and m["from"] == "(number hidden)" for m in all_grp_msgs),
           any(m["text"] == "[group event]" and m["from"] == "Jane Example" for m in all_grp_msgs)),
          (0, 8, True, True))

    # 5. self chat + missing self chat + missing attributedBody column
    rc, out_self, _ = run("read", "--chat", "self", "--json", IMESSAGE_RIG_DB=str(read_db))
    self_msgs = json.loads(out_self)["messages"]
    check("self chat reads mine and echo without leaking own handle",
          (rc, {m["text"]: m["from"] for m in self_msgs}),
          (0, {"hello 1": "me", "echo from self": "(you)"}))
    rc_noself, _, err_noself = run("read", "--chat", "self", IMESSAGE_RIG_DB=str(no_self_db))
    check("read --chat self refused when no self chat exists",
          (rc_noself, "no chat with yourself" in err_noself), (2, True))

    no_blob_db = T / "no-blob-chat.db"
    no_blob_db.write_bytes(db_file.read_bytes())
    nbc = sqlite3.connect(no_blob_db)
    nbc.execute("alter table message drop column attributedBody")
    nbc.commit()
    nbc.close()
    rc_nb, _, err_nb = run("read", "--chat", "Jane Example", IMESSAGE_RIG_DB=str(no_blob_db))
    check("missing message.attributedBody refused naming column",
          (rc_nb, "attributedBody" in err_nb), (2, True))

    run_read_allowlist_cases(
        T, db_file, empty_db, ids, open_repo, acme_repo, beta_repo, projects, gitcfg,
        reg_file, saved_reg, rig_cfg, saved_cfg, acme_list_path, saved_acme, run,
    )


def run_read_allowlist_cases(
    T: Path,
    db_file: Path,
    empty_db: Path,
    ids: dict[str, int],
    open_repo: Path,
    acme_repo: Path,
    beta_repo: Path,
    projects: Path,
    gitcfg: Path,
    reg_file: Path,
    saved_reg: str,
    rig_cfg: Path,
    saved_cfg: str,
    acme_list_path: Path,
    saved_acme: str,
    run,
) -> None:
    # Row 3, 6: open reads self and public
    check("row 3 open read self ok", run("read", "--chat", "self")[0], 0)
    check("row 3 open read self by #N ok", run("read", "--chat", "#%d" % ids["self"])[0], 0)
    check("row 6 open read public person ok", run("read", "--chat", "Jane Example")[0], 0)
    check("row 6 open read public group ok", run("read", "--chat", "Climbing")[0], 0)

    # Row 10, 14: open reading scope X's or public+X's refuses byte-for-byte identically to missing
    for label, arg in (
        ("row 10 open read X person name", "Sam Sample"),
        ("row 10 open read X person #N", "#%d" % ids["sam"]),
        ("row 10 open read X group name", "Acme launch"),
        ("row 10 open read X group #N", "#%d" % ids["acme_launch"]),
        ("row 14 open read Both Listed name", "Both Listed"),
        ("row 14 open read Both Listed #N", "#%d" % ids["both"]),
    ):
        rc_got, _, err_got = run("read", "--chat", arg)
        rc_miss, _, err_miss = run("read", "--chat", arg, IMESSAGE_RIG_DB=str(empty_db))
        check(label + " matches missing byte-for-byte", (rc_got, err_got), (2, err_miss))
        check(label + " missing rc is 2", rc_miss, 2)

    # Row 17, 26: unlisted named & unnamed #N refusal wording
    rc, _, err_u = run("read", "--chat", "Unlisted Friend")
    check("row 17 open read unlisted named refuses naming chats --unlisted, allow, never read another way",
          (rc, "not listed" in err_u, "chats --unlisted" in err_u, "allow" in err_u, "never read the store another way" in err_u),
          (2, True, True, True, True))
    rc, _, err_un = run("read", "--chat", "#%d" % ids["anon"])
    check("row 26 open read unlisted unnamed #N refuses with hidden name",
          (rc, "not listed" in err_un, "chats --unlisted" in err_un, "allow" in err_un,
           "never read the store another way" in err_un, "(number hidden)" in err_un),
          (2, True, True, True, True, True))

    # Rows 30, 33, 36, 40, 44: inside X (acme)
    check("row 30 inside X read self ok", run("read", "--chat", "self", cwd=acme_repo)[0], 0)
    check("row 33 inside X read public ok", run("read", "--chat", "Jane Example", cwd=acme_repo)[0], 0)
    check("row 36 inside X read X person ok", run("read", "--chat", "Sam Sample", cwd=acme_repo)[0], 0)
    check("row 36 inside X read X group ok", run("read", "--chat", "Acme launch", cwd=acme_repo)[0], 0)
    check("row 36 inside X read Both Listed ok", run("read", "--chat", "Both Listed", cwd=acme_repo)[0], 0)
    for label, arg in (
        ("row 40 inside X read Y person name", "Yara Example"),
        ("row 40 inside X read Y person #N", "#%d" % ids["yara"]),
        ("row 40 inside X read Y group name", "Beta sync"),
        ("row 40 inside X read Y group #N", "#%d" % ids["beta_sync"]),
    ):
        rc_got, _, err_got = run("read", "--chat", arg, cwd=acme_repo)
        rc_miss, _, err_miss = run("read", "--chat", arg, cwd=acme_repo, IMESSAGE_RIG_DB=str(empty_db))
        check(label + " matches missing byte-for-byte", (rc_got, err_got), (2, err_miss))
    rc, _, err_xu = run("read", "--chat", "Unlisted Friend", cwd=acme_repo)
    check("row 44 inside X read unlisted refuses not listed",
          (rc, "not listed" in err_xu, "chats --unlisted" in err_xu, "allow" in err_xu),
          (2, True, True, True))

    # SplitTwin (#19 in acme, #20 unlisted person): open sees not listed without leaking #19; acme reads #19
    rc_so, _, err_so = run("read", "--chat", "SplitTwin")
    check("open read SplitTwin sees unlisted person without leaking acme group",
          (rc_so, "not listed" in err_so, "#%d" % ids["split_grp"] not in err_so), (2, True, True))
    check("inside acme read SplitTwin resolves acme group",
          run("read", "--chat", "SplitTwin", cwd=acme_repo)[0], 0)

    # Rows 50, 52, 56, 57: mixed & in X and Y
    check("row 50 mixed read public ok",
          run("read", "--chat", "Jane Example", cwd=open_repo, CLAUDE_CODE_SESSION_ID="sess-mix")[0], 0)
    _, _, err_ms = run("read", "--chat", "Sam Sample", cwd=open_repo, CLAUDE_CODE_SESSION_ID="sess-mix")
    _, _, err_mm = run("read", "--chat", "Sam Sample", cwd=open_repo, CLAUDE_CODE_SESSION_ID="sess-mix",
                       IMESSAGE_RIG_DB=str(empty_db))
    check("row 52 mixed read X matches missing byte-for-byte", err_ms, err_mm)
    check("row 56 in X and Y (session) read public ok",
          run("read", "--chat", "Jane Example", cwd=acme_repo, CLAUDE_CODE_SESSION_ID="sess-xy")[0], 0)
    _, _, err_xys = run("read", "--chat", "Sam Sample", cwd=acme_repo, CLAUDE_CODE_SESSION_ID="sess-xy")
    _, _, err_xym = run("read", "--chat", "Sam Sample", cwd=acme_repo, CLAUDE_CODE_SESSION_ID="sess-xy",
                        IMESSAGE_RIG_DB=str(empty_db))
    check("row 57 in X and Y (session) read X matches missing byte-for-byte", err_xys, err_xym)

    shared_xy_repo = projects / "shared-xy-repo"
    reg_xy = json.loads(saved_reg)
    reg_xy["repos"]["shared-xy-repo"] = {}
    reg_xy["scopes"]["acme"]["repos"].append("shared-xy-repo")
    reg_xy["scopes"]["beta"]["repos"].append("shared-xy-repo")
    reg_file.write_text(json.dumps(reg_xy))
    check("row 56 in X and Y (shared folder) read public ok",
          run("read", "--chat", "Jane Example", cwd=shared_xy_repo)[0], 0)
    check("row 57 in X and Y (shared folder) read X refused",
          run("read", "--chat", "Sam Sample", cwd=shared_xy_repo)[0], 2)
    reg_file.write_text(saved_reg)

    # Rows 59, 61: unreadable & absent registry
    reg_file.write_text("{torn")
    check("row 59 unreadable registry refuses read", run("read", "--chat", "Jane Example")[0], 2)
    reg_file.unlink()
    check("row 61 absent registry lets open caller read public", run("read", "--chat", "Jane Example")[0], 0)
    reg_file.write_text(saved_reg)

    # Rows 65, 66, 67: absent checkout vs unreadable list on disk
    reg_absent = json.loads(saved_reg)
    reg_absent["repos"]["acme-absent"] = {}
    reg_absent["scopes"]["acme"]["repos"] = ["acme-absent", "acme-second"]
    reg_file.write_text(json.dumps(reg_absent))
    check("row 65 outside X reads public while X checkout is absent",
          run("read", "--chat", "Jane Example")[0], 0)
    reg_file.write_text(saved_reg)

    acme_list_path.write_text("{broken")
    check("row 66 outside X read public fails closed when X list is unreadable",
          run("read", "--chat", "Jane Example")[0], 2)
    check("row 67 inside X read X fails closed when X list is unreadable",
          run("read", "--chat", "Sam Sample", cwd=acme_repo)[0], 2)
    acme_list_path.write_text(saved_acme)

    # Rows 68, 69: closed-by-shape entry scope mismatch refuses read as not listed
    rig_cfg.write_text(json.dumps({
        "chats": [
            {"name": "Jane Example", "kind": "person", "scope": "public"},
            {"name": "Unlisted Friend", "kind": "person", "scope": "acme"},
        ],
    }))
    rc_68, _, err_68 = run("read", "--chat", "Unlisted Friend")
    check("row 68 non-public entry in shared list read refused not listed",
          (rc_68, "not listed" in err_68), (2, True))
    rig_cfg.write_text(saved_cfg)

    acme_list_path.write_text(json.dumps({
        "scope": "acme",
        "chats": [
            {"name": "Sam Sample", "kind": "person", "scope": "acme"},
            {"name": "Unlisted Friend", "kind": "person", "scope": "public"},
        ],
    }))
    rc_69, _, err_69 = run("read", "--chat", "Unlisted Friend", cwd=acme_repo)
    check("row 69 non-X entry in X list read refused not listed",
          (rc_69, "not listed" in err_69), (2, True))
    acme_list_path.write_text(saved_acme)

    # Row 70: group renamed to a listed group's name refuses not listed by #N while listed group reads by name
    rc_70, _, err_70 = run("read", "--chat", "#%d" % ids["lookalike"])
    check("row 70 renamed lookalike group #N refused not listed", (rc_70, "not listed" in err_70), (2, True))
    check("row 70 listed Climbing reads cleanly despite lookalike", run("read", "--chat", "Climbing")[0], 0)

    # Row 71: two contact cards with one listed name refused naming each #N
    # A hand-written listing of the twin name reaches neither twin, by name or by #N.
    rig_cfg.write_text(json.dumps(dict(json.loads(saved_cfg), chats=json.loads(saved_cfg)["chats"] + [
        {"name": "Twin", "kind": "person", "scope": "public"}])))
    rc_71, _, err_71 = run("read", "--chat", "Twin")
    check("row 71 two contact cards with one listed name refused naming each #N",
          (rc_71, "#%d, #%d" % (ids["twin_a"], ids["twin_b"]) in err_71), (2, True))
    for key in ("twin_a", "twin_b"):
        rc_t, _, err_t = run("read", "--chat", "#%d" % ids[key])
        check("row 71 listed twin name never reads %s by #N" % key, (rc_t, "not listed" in err_t), (2, True))
    check("row 71 twins not listed in chats",
          [r["id"] for r in json.loads(run("chats", "--json")[1]) if r["name"] == "Twin"], [])
    check("row 71 a twin's stale listing can still be removed by #N",
          run("disallow", "#%d" % ids["twin_a"])[0], 0)
    rig_cfg.write_text(saved_cfg)

    # Restore shared-xy-repo out of registry (no stray changes)
    if (projects / "shared-xy-repo").exists():
        shutil.rmtree(projects / "shared-xy-repo", ignore_errors=True)


def run_landing_fix_cases(
    T: Path,
    now: float,
    db_file: Path,
    ids: dict[str, int],
    acme_repo: Path,
    rig_cfg: Path,
    saved_cfg: str,
    acme_list_path: Path,
    saved_acme: str,
    gitcfg: Path,
    base_env: dict[str, str],
    run,
) -> None:
    """The landing review's fixes (2026-12-03): twins by number, both self chats, closed entries in
    another scope's list, numbers inside names, a linked config, concurrent edits, a removed folder,
    git that does not answer, and the fixture's own git_init under an inherited GIT_DIR."""
    t_ns = int((now - EPOCH) * 1e9)
    base_cfg = json.loads(saved_cfg)

    def db_copy(name: str) -> Path:
        p = T / name
        p.write_bytes(db_file.read_bytes())
        return p

    def with_chats(extra: list) -> None:
        rig_cfg.write_text(json.dumps(dict(base_cfg, chats=base_cfg["chats"] + extra)))

    nat8 = {"name": "NatEight Card", "kind": "person", "scope": "public"}

    # 1. A listed 8-digit national card reads; a second country's number ending in those digits makes both twins.
    with_chats([nat8])
    check("listed national card reads by #N", run("read", "--chat", "#%d" % ids["nat8"])[0], 0)
    stranger_db = db_copy("stranger.db")
    stranger = "+35" + "9123" + "4567"
    c = sqlite3.connect(stranger_db)
    c.execute("insert into handle values (40, ?)", (stranger,))
    c.execute("insert into chat values (40, ?, 45, ?, null, 'SMS')", ("any;-;" + stranger, stranger))
    c.execute("insert into chat_handle_join values (40, 40)")
    c.execute("insert into message values (40, 'm-40', ?, 0, 'from a stranger', null, 40, 1, 1, 0, 0, 0, 'SMS', ?)",
              (t_ns, "P:" + OWN_PHONE))
    c.execute("insert into chat_message_join values (40, 40)")
    c.commit()
    c.close()
    for cid in (40, ids["nat8"]):
        rc, out, err = run("read", "--chat", "#%d" % cid, IMESSAGE_RIG_DB=str(stranger_db))
        check("foreign-prefix twin #%d never inherits the card's listing" % cid,
              (rc, "not listed" in err, "stranger" in out), (2, True, False))
    rc, _, err = run("allow", "#40", "--scope", "public", IMESSAGE_RIG_DB=str(stranger_db))
    check("allow a foreign-prefix twin refused naming both", (rc, "#10, #40" in err), (2, True))
    rig_cfg.write_text(saved_cfg)

    # 2. read --chat self reads every chat with yourself, merged by time.
    self_db = db_copy("two-self.db")
    c = sqlite3.connect(self_db)
    c.execute("insert into handle values (50, ?)", (OWN_MAIL,))
    c.execute("insert into chat values (50, ?, 45, ?, null, 'iMessage')", ("any;-;" + OWN_MAIL, OWN_MAIL))
    c.execute("insert into chat_handle_join values (50, 50)")
    c.execute("insert into message values (50, 'm-50', ?, 1, 'second self', null, 0, 1, 1, 0, 0, 0, 'iMessage', ?)",
              (t_ns, "E:" + OWN_MAIL))
    c.execute("insert into chat_message_join values (50, 50)")
    c.commit()
    c.close()
    rc, out, _ = run("read", "--chat", "self", "--json", IMESSAGE_RIG_DB=str(self_db))
    got = json.loads(out)
    check("read self merges both self chats",
          (rc, [m["text"] for m in got["messages"]][-2:], got["chat"].get("ids")), (0, ["hello 1", "second self"], [1, 50]))
    rc, out, _ = run("read", "--chat", "self", IMESSAGE_RIG_DB=str(self_db))
    contains("read self header names both #N", out, "== #1, #50 (you)")

    # 3. A closed entry in acme's list still narrows public for an outside caller, by name.
    for closed in ({"name": "Jane Example", "kind": "person"},
                   {"name": "Jane Example", "kind": "person", "scope": "Acme"},
                   {"name": "Jane Example", "kind": "group", "scope": "acme"}):
        acme_list_path.write_text(json.dumps(dict(json.loads(saved_acme), chats=json.loads(saved_acme)["chats"] + [closed])))
        rc, _, err = run("read", "--chat", "Jane Example")
        listed = [r["name"] for r in json.loads(run("chats", "--json")[1])]
        check("closed acme entry %s narrows public" % sorted(closed.items()),
              (rc, "Jane Example" in listed), (2, False))
    acme_list_path.write_text(json.dumps(dict(json.loads(saved_acme), chats=json.loads(saved_acme)["chats"] + [
        {"kind": "person", "scope": "acme"}])))
    rc, _, err = run("chats")
    check("an unnamed closed acme entry fails outside callers closed", (rc, "failing closed" in err), (2, True))
    check("an unnamed closed acme entry leaves acme's own caller reading", run("chats", cwd=acme_repo)[0], 0)
    acme_list_path.write_text(saved_acme)

    # 4. A number inside a name is masked in output and in the list allow writes.
    num_db = db_copy("number-name.db")
    c = sqlite3.connect(num_db)
    c.execute("update chat set display_name = ? where ROWID = ?", ("Call " + "555" + "0000003" + " later", ids["grp_unnamed"]))
    c.commit()
    c.close()
    rc, out, _ = run("chats", "--unlisted", IMESSAGE_RIG_DB=str(num_db))
    contains("a number inside a group name is masked", out, "Call (number hidden) later")
    rc, _, _ = run("allow", "#%d" % ids["grp_unnamed"], "--scope", "public", IMESSAGE_RIG_DB=str(num_db))
    check("allow writes the masked name", (rc, "Call (number hidden) later" in rig_cfg.read_text()), (0, True))
    rig_cfg.write_text(saved_cfg)

    # 5. allow writes through a linked config, never over the link.
    target = T / "linked-config.json"
    target.write_text(saved_cfg)
    rig_cfg.unlink()
    rig_cfg.symlink_to(target)
    rc = run("allow", "Unlisted Friend", "--scope", "public")[0]
    check("allow keeps a linked config a link and writes its target",
          (rc, rig_cfg.is_symlink(), "Unlisted Friend" in target.read_text()), (0, True, True))
    rig_cfg.unlink()
    rig_cfg.write_text(saved_cfg)

    # 6. Two allows at once both land (the list lock).
    lost = 0
    for _ in range(3):
        rig_cfg.write_text(saved_cfg)
        procs = [subprocess.Popen([sys.executable, str(TOOL), "allow", name, "--scope", "public"],
                                  env=base_env, cwd=str(T), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                 for name in ("Unlisted Friend", "NatEight Card")]
        for pr in procs:
            pr.communicate(timeout=60)
        names = {e["name"] for e in json.loads(rig_cfg.read_text())["chats"]}
        lost += not {"Unlisted Friend", "NatEight Card"} <= names
    check("concurrent allows lose no entry", lost, 0)
    rig_cfg.write_text(saved_cfg)

    # 7. A removed folder inside a scope fails closed, never reads as open.
    gone = acme_repo / "gone"
    gone.mkdir()
    r = subprocess.run(["/bin/sh", "-c", 'cd "$1" && rmdir "$1" && exec "$2" "$3" allow "Unlisted Friend" --scope public',
                        "sh", str(gone), sys.executable, str(TOOL)],
                       env=base_env, capture_output=True, text=True, timeout=30)
    transcripts.append(r.stdout + "\n" + r.stderr)
    check("a removed caller folder fails closed",
          (r.returncode, "cannot be read" in r.stderr, "Unlisted Friend" in rig_cfg.read_text()), (2, True, False))

    # 8. git that cannot read the scope's checkout refuses the scope's list write.
    stub = T / "git-stub"
    stub.mkdir()
    (stub / "git").write_text("#!/bin/sh\nexit 128\n")
    (stub / "git").chmod(0o755)
    before = acme_list_path.read_text()
    rc, _, err = run("allow", "Unlisted Friend", cwd=acme_repo, PATH=str(stub) + os.pathsep + base_env.get("PATH", ""))
    check("allow refuses when git cannot read the scope's checkout",
          (rc, "kept out of git" in err, acme_list_path.read_text() == before), (2, True, True))

    # 10. Round two. With acme's checkout absent here, read refuses every unlisted chat as missing.
    books_dir = Path(base_env["IMESSAGE_RIG_BOOKS"])
    reg = json.loads(Path(base_env["CLAUDE_REPOS_JSON"]).read_text())
    reg["scopes"]["acme"]["repos"] = ["/" + "nowhere-" + "acme-anchor"] + reg["scopes"]["acme"]["repos"]
    absent_reg = T / "absent-reg.json"
    absent_reg.write_text(json.dumps(reg))
    for ref in ("#%d" % ids["sam"], "Sam Sample", "#%d" % ids["unlisted_mail"]):
        rc, _, err = run("read", "--chat", ref, CLAUDE_REPOS_JSON=str(absent_reg))
        check("absent checkout: read %s refuses as missing" % ref,
              (rc, err.startswith("imessage-rig: no such chat"), "Sam Sample" in err and ref != "Sam Sample"), (2, True, False))
    check("absent checkout: a public listing still reads",
          run("read", "--chat", "Jane Example", CLAUDE_REPOS_JSON=str(absent_reg))[0], 0)

    # 11. Another scope's hand-typed variant of a name still hides the chat, and check names it.
    for variant in ("sam sample ", "Sam  Sample"):
        acme_list_path.write_text(json.dumps(dict(json.loads(saved_acme), chats=[
            {"name": variant, "kind": "person", "scope": "acme"}])))
        rc, out, _ = run("chats", "--unlisted", "--match", "Sam")
        check("acme's %r hides Sam Sample from open callers" % variant, (rc, "Sam Sample" in out), (0, False))
        if variant != variant.strip():
            rc, out, _ = run("check", cwd=acme_repo)
            check("check inside acme fails on %r" % variant, (rc, "not in its listed form" in out), (1, True))
    acme_list_path.write_text(saved_acme)

    # 12. Two same-named cards sharing a landline stay two people; one handle two people match is unnamed.
    hh_books = T / "household-books"
    shutil.copytree(books_dir, hh_books)
    land, mob_a, mob_b = "+1" + "555" + "0000201", "+1" + "555" + "0000202", "+1" + "555" + "0000203"
    alice_p, bob_p, bare = "+65" + "8765" + "4321", "+35" + "8765" + "4321", "8765" + "4321"
    b = sqlite3.connect(hh_books / "AddressBook-v22.abcddb")
    b.executemany("insert into ZABCDRECORD values (?,?,?,?)",
                  [(31, "John", "Smith", None), (32, "John", "Smith", None), (33, "Alice", "Alpha", None), (34, "Bob", "Beta", None)])
    b.executemany("insert into ZABCDPHONENUMBER values (?,?)",
                  [(31, mob_a), (31, land), (32, mob_b), (32, land), (33, alice_p), (34, bob_p)])
    b.commit()
    b.close()
    hh_db = db_copy("household.db")
    c = sqlite3.connect(hh_db)
    for rowid, handle in ((51, mob_a), (52, mob_b), (53, land), (80, bare), (81, alice_p)):
        c.execute("insert into handle values (?, ?)", (rowid, handle))
        c.execute("insert into chat values (?, ?, 45, ?, null, 'SMS')", (rowid, "any;-;" + handle, handle))
        c.execute("insert into chat_handle_join values (?, ?)", (rowid, rowid))
    c.commit()
    c.close()
    env_hh = {"IMESSAGE_RIG_DB": str(hh_db), "IMESSAGE_RIG_BOOKS": str(hh_books)}
    rc, _, err = run("allow", "#51", "--scope", "public", **env_hh)
    check("shared landline: two John Smith cards stay twins", (rc, "#51, #52" in err), (2, True))
    rows = {r["id"]: r["name"] for r in json.loads(run("chats", "--unlisted", "--json", **env_hh)[1])["chats"]}
    check("a landline two people hold and a bare number two cards match stay unnamed",
          (53 in rows, 80 in rows, rows.get(81)), (False, False, "Alice Alpha"))
    check("allow Alice's own chat; the bare number stays unread",
          (run("allow", "#81", "--scope", "public", **env_hh)[0], run("read", "--chat", "#80", **env_hh)[0]), (0, 2))
    rig_cfg.write_text(saved_cfg)

    # 13. Control characters print as U+FFFD; bidi stays.
    cc_db = db_copy("controls.db")
    c = sqlite3.connect(cc_db)
    c.execute("update message set text = ? where ROWID = ?", ("A\x1b]0;t\x07B\x9bC\u202eD", ids["jane"]))
    c.commit()
    c.close()
    rc, out, _ = run("read", "--chat", "Jane Example", IMESSAGE_RIG_DB=str(cc_db))
    check("read prints no control character",
          (rc, any(ch in out for ch in "\x1b\x07\x9b"), "\ufffd]0;t\ufffdB\ufffdC\u202eD" in out), (0, False, True))

    # 14. check: blank lines and a Z time in sends.jsonl, an outbox path with a space, a store failing mid-check.
    state = T / "state" / "imessage-rig"
    state.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    (state / "sends.jsonl").write_text(json.dumps({"time": stamp, "exit": 0}) + "\n\n")
    spaced = T / "Application Support" / "outbox"
    spaced.parent.mkdir(parents=True)
    spaced.write_text("#!/bin/sh\nexit 0\n")
    spaced.chmod(0o755)
    rc, out, _ = run("check", IMESSAGE_RIG_OUTBOX="'%s' --flag" % spaced)
    check("check reads a blank line and a Z time, and a quoted outbox path with a space",
          (rc, "1 tried, 1 proved" in out, "ok    the outbox: %s" % spaced in out), (0, True, True))
    (state / "sends.jsonl").unlink()
    rc, out, _ = run("check", IMESSAGE_RIG_DB=str(T / "broken-view.db"))
    check("a store failing mid-check still reports the outbox, registry and lists",
          (rc, "FAIL  the store" in out, "the registry:" in out, "the shared list" in out), (1, True, True, True))

    # 15. A kind-other chat is counted, never proposed.
    oth_db = db_copy("other-kind.db")
    c = sqlite3.connect(oth_db)
    c.execute("insert into chat values (90, 'any;-;club', 45, 'club', 'Book club', 'iMessage')")
    c.executemany("insert into chat_handle_join values (?, ?)", [(90, 2), (90, 3)])
    c.commit()
    c.close()
    rc, out, _ = run("chats", "--unlisted", "--match", "Book", IMESSAGE_RIG_DB=str(oth_db))
    check("chats --unlisted never proposes a kind-other chat", (rc, "Book club" in out), (0, False))

    # 16. disallow removes an entry no chat carries now (the card was renamed).
    ren_books = T / "renamed-books"
    shutil.copytree(books_dir, ren_books)
    b = sqlite3.connect(ren_books / "AddressBook-v22.abcddb")
    b.execute("update ZABCDRECORD set ZFIRSTNAME = 'Janet' where Z_PK = 1")
    b.commit()
    b.close()
    rc, out, _ = run("disallow", "Jane Example", IMESSAGE_RIG_BOOKS=str(ren_books))
    check("disallow removes a renamed card's stale entry",
          (rc, "no chat carries the name now" in out, "Jane Example" in rig_cfg.read_text()), (0, True, False))
    rc, _, err = run("disallow", "Nobody Listed", IMESSAGE_RIG_BOOKS=str(ren_books))
    check("disallow of a name neither listed nor carried keeps the missing-name refusal",
          (rc, err.startswith("imessage-rig: no such chat")), (2, True))
    rig_cfg.write_text(saved_cfg)

    # 9. The fixture's git_init never commits into an inherited GIT_DIR.
    host = T / "host-repo"
    git_init(host, gitcfg)
    count = lambda: subprocess.run(["git", "-C", str(host), "rev-list", "--count", "HEAD"], capture_output=True,
                                   text=True, env=dict(base_env, GIT_CONFIG_GLOBAL=str(gitcfg))).stdout.strip()
    n0 = count()
    old = os.environ.get("GIT_DIR")
    os.environ["GIT_DIR"] = str(host / ".git")
    try:
        git_init(T / "fresh-repo", gitcfg)
    finally:
        if old is None:
            os.environ.pop("GIT_DIR", None)
        else:
            os.environ["GIT_DIR"] = old
    check("git_init ignores an inherited GIT_DIR",
          (count(), (T / "fresh-repo" / ".git").exists()), (n0, True))


def run_review_fix_cases(
    T: Path,
    now: float,
    db_file: Path,
    books_dir: Path,
    rig_cfg: Path,
    saved_cfg: str,
    run,
) -> None:
    # 1. Post-open sqlite3.Error handling across Store methods
    broken_view_db = T / "broken-view.db"
    bc = sqlite3.connect(broken_view_db)
    bc.executescript("""
      create table message (ROWID integer primary key, guid text, date integer,
        is_from_me integer, text text, attributedBody blob, handle_id integer,
        is_sent integer, is_finished integer, error integer, item_type integer,
        associated_message_type integer, service text, account text);
      insert into message values (1, 'g', 1, 1, 'hi', null, 0, 1, 1, 0, 0, 0, 'iMessage', 'P:x');
      create view chat as select * from nonexistent_tbl;
    """)
    bc.commit()
    bc.close()
    for args in (("chats",), ("read", "--chat", "self")):
        rc_b, _, err_b = run(*args, IMESSAGE_RIG_DB=str(broken_view_db))
        check("broken view %s refuses cleanly without traceback" % args[0],
              (rc_b, "does not read" in err_b, "Traceback" not in err_b), (2, True, True))
    rc_bc, out_bc, err_bc = run("check", "--json", IMESSAGE_RIG_DB=str(broken_view_db))
    bc_json = json.loads(out_bc)
    check("broken view check --json reports FAIL cleanly",
          (rc_bc, bc_json["ready"], any(ln.startswith("FAIL") for ln in bc_json["checks"]), "Traceback" not in err_bc),
          (1, False, True, True))

    ovf_chats_db = T / "ovf-chats.db"
    ovf_chats_db.write_bytes(db_file.read_bytes())
    oc = sqlite3.connect(ovf_chats_db)
    oc.executescript("""
      drop table chat;
      create view chat as select 1 as ROWID, 'g' as guid, 45 as style,
        'c' as chat_identifier, abs(-9223372036854775808) as display_name, 'iMessage' as service_name;
    """)
    oc.commit()
    oc.close()
    rc_oc, _, err_oc = run("chats", IMESSAGE_RIG_DB=str(ovf_chats_db))
    check("overflow view in Store.chats refuses cleanly",
          (rc_oc, "does not read" in err_oc, "Traceback" not in err_oc), (2, True, True))
    rc_ock, out_ock, err_ock = run("check", "--json", IMESSAGE_RIG_DB=str(ovf_chats_db))
    ock_json = json.loads(out_ock)
    check("overflow view in Store.chats check --json fails cleanly",
          (rc_ock, ock_json["ready"], any(ln.startswith("FAIL") for ln in ock_json["checks"]), "Traceback" not in err_ock),
          (1, False, True, True))

    ovf_msgs_db = T / "ovf-msgs.db"
    ovf_msgs_db.write_bytes(db_file.read_bytes())
    om = sqlite3.connect(ovf_msgs_db)
    om.executescript("""
      alter table message rename to raw_message;
      create view message as select ROWID, guid, date, is_from_me, text,
        case when ROWID = 2 then abs(-9223372036854775808) else attributedBody end as attributedBody,
        handle_id, is_sent, is_finished, error, item_type, associated_message_type, service, account
        from raw_message;
    """)
    om.commit()
    om.close()
    rc_om, _, err_om = run("read", "--chat", "Jane Example", IMESSAGE_RIG_DB=str(ovf_msgs_db))
    check("overflow view in Store.messages refuses cleanly",
          (rc_om, "does not read" in err_om, "Traceback" not in err_om), (2, True, True))

    ovf_own_db = T / "ovf-own.db"
    ovf_own_db.write_bytes(db_file.read_bytes())
    oo = sqlite3.connect(ovf_own_db)
    oo.executescript("""
      alter table message rename to raw_message;
      create view message as select ROWID, guid, date, is_from_me, text, attributedBody,
        handle_id, is_sent, is_finished, error, item_type, associated_message_type, service,
        case when ROWID = 1 then abs(-9223372036854775808) else account end as account
        from raw_message;
    """)
    oo.commit()
    oo.close()
    rc_oo, _, err_oo = run("chats", IMESSAGE_RIG_DB=str(ovf_own_db))
    check("overflow view in Store.own_addresses refuses cleanly",
          (rc_oo, "does not read" in err_oo, "Traceback" not in err_oo), (2, True, True))

    ovf_stats_db = T / "ovf-stats.db"
    ovf_stats_db.write_bytes(db_file.read_bytes())
    os_c = sqlite3.connect(ovf_stats_db)
    os_c.executescript("""
      alter table message rename to raw_message;
      create view message as select ROWID, guid,
        case when ROWID = 2 then abs(-9223372036854775808) else date end as date,
        is_from_me, text, attributedBody, handle_id, is_sent, is_finished, error,
        item_type, associated_message_type, service, account
        from raw_message;
    """)
    os_c.commit()
    os_c.close()
    rc_os, out_os, err_os = run("check", "--json", IMESSAGE_RIG_DB=str(ovf_stats_db))
    os_json = json.loads(out_os)
    check("overflow view in Store.stats check --json fails cleanly",
          (rc_os, os_json["ready"], any(ln.startswith("FAIL") for ln in os_json["checks"]), "Traceback" not in err_os),
          (1, False, True, True))

    # 2. Multi-line chat and contact names collapsed in chats and chats --unlisted text, kept in --json
    nl_db = T / "nl-chat.db"
    nl_db.write_bytes(db_file.read_bytes())
    nc = sqlite3.connect(nl_db)
    t_ns = int((now - EPOCH) * 1e9)
    nc.execute("insert into handle values (21, ?)", (ALICE_NL_PHONE,))
    nc.execute("insert into chat values (30, 'any;+;grp_nl_listed', 43, 'grp_nl_listed', ?, 'iMessage')",
               ("Listed Group\nTwo",))
    nc.execute("insert into chat values (31, ?, 45, ?, null, 'iMessage')",
               ("any;-;" + ALICE_NL_PHONE, ALICE_NL_PHONE))
    nc.execute("insert into chat values (32, 'any;+;grp_nl_unlisted', 43, 'grp_nl_unlisted', ?, 'iMessage')",
               ("Line1\nLine2",))
    nc.execute("insert into chat_handle_join values (31, 21)")
    for cid, mid in ((30, 501), (31, 502), (32, 503)):
        nc.execute("insert into message values (?, ?, ?, 0, 'hi', null, 0, 1, 1, 0, 0, 0, 'iMessage', ?)",
                   (mid, "m-guid-%d" % mid, t_ns, "P:" + OWN_PHONE))
        nc.execute("insert into chat_message_join values (?, ?)", (cid, mid))
    nc.commit()
    nc.close()

    nl_books = T / "nl-books"
    shutil.copytree(books_dir, nl_books)
    nb = sqlite3.connect(nl_books / "AddressBook-v22.abcddb")
    nb.execute("insert into ZABCDRECORD values (21, ?, 'Smith', null)", ("Alice\nCard",))
    nb.execute("insert into ZABCDPHONENUMBER values (21, ?)", (ALICE_NL_PHONE,))
    nb.commit()
    nb.close()

    cfg_doc = json.loads(saved_cfg)
    cfg_doc["chats"].append({"name": "Listed Group\nTwo", "kind": "group", "id": digest12("grp_nl_listed"), "scope": "public"})
    rig_cfg.write_text(json.dumps(cfg_doc))

    rc_nlc, out_nlc, _ = run("chats", IMESSAGE_RIG_DB=str(nl_db), IMESSAGE_RIG_BOOKS=str(nl_books))
    nlc_lines = out_nlc.splitlines()
    check("chats collapses multi-line listed group name onto one line",
          (rc_nlc, any("Listed Group Two" in ln for ln in nlc_lines), any(ln.strip() == "Two" for ln in nlc_lines)),
          (0, True, False))
    rc_nlcj, out_nlcj, _ = run("chats", "--json", IMESSAGE_RIG_DB=str(nl_db), IMESSAGE_RIG_BOOKS=str(nl_books))
    check("chats --json preserves raw multi-line listed group name",
          (rc_nlcj, any(r["name"] == "Listed Group\nTwo" for r in json.loads(out_nlcj))), (0, True))

    rc_nlu, out_nlu, _ = run("chats", "--unlisted", IMESSAGE_RIG_DB=str(nl_db), IMESSAGE_RIG_BOOKS=str(nl_books))
    nlu_lines = out_nlu.splitlines()
    check("chats --unlisted collapses multi-line contact and group names onto one line each",
          (rc_nlu, any("Alice Card Smith" in ln for ln in nlu_lines), any("Line1 Line2" in ln for ln in nlu_lines),
           any(ln.strip() in ("Card Smith", "Line2") for ln in nlu_lines)),
          (0, True, True, False))
    rc_nluj, out_nluj, _ = run("chats", "--unlisted", "--json", IMESSAGE_RIG_DB=str(nl_db), IMESSAGE_RIG_BOOKS=str(nl_books))
    nluj_names = {c["name"] for c in json.loads(out_nluj)["chats"]}
    check("chats --unlisted --json preserves raw multi-line names",
          (rc_nluj, "Alice\nCard Smith" in nluj_names, "Line1\nLine2" in nluj_names),
          (0, True, True))
    rig_cfg.write_text(saved_cfg)


def main() -> int:
    scratch = Path(tempfile.mkdtemp(prefix="imessage-rig-")).resolve()
    try:
        run_cases(scratch, time.time())
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    print("%d passed, %d failed" % (passed, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
