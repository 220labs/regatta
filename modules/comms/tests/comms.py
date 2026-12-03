#!/usr/bin/env python3
"""comms suite: real git checkouts, a registry and two confidential scopes' books under a scratch root."""
from __future__ import annotations

import csv
import json
import os
import shutil
import subprocess
import time
import sys
import tempfile
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
MOD = HERE.parent
ROOT = MOD.parent.parent
TOOL = MOD / "bin" / "comms"
AT = "@"
PH = "+1" + " 555 " + "000 0003"

sys.path.insert(0, str(ROOT / "modules" / "regatta" / "tests"))
import own_config  # noqa: E402

passed = 0
failed = 0
all_outputs: list[str] = []


def em(local: str, dom: str) -> str:
    return local + AT + dom


def fmt(s: str) -> str:
    return s.replace("{AT}", AT)


def check(label: str, got: object, want: object) -> None:
    global passed, failed
    if got == want:
        passed += 1
        print("ok    %s" % label)
    else:
        failed += 1
        print("FAIL  %s: expected [%s] got [%s]" % (label, want, got))


CASES: tuple[tuple[int, str, str, str, str, str, str, str], ...] = (
    (2, 'open:', 'no', 'send', 'me', 'Sam Example', '', 'send'),
    (3, 'open:', 'no', 'send', 'me', 'Jane Example', '', 'draft'),
    (4, 'open:', 'yes', 'send', 'me', 'Jane Example', '', 'draft'),
    (5, 'open:', 'yes', 'send', 'me', 'Jane Example', 'yes', 'refused: send takes no yes; send --draft #N attended, or Send in the mail app'),
    (6, 'open:', 'no', 'send', 'me', 'Jane Example', 'yes', 'refused: send takes no yes; send --draft #N attended, or Send in the mail app'),
    (7, 'open:', 'no', 'send', 'me', 'sam{AT}example.com', '', 'refused: a verb takes a name, never an address'),
    (8, 'open:', 'no', 'send', 'me', 'Nobody Known', '', 'no such contact'),
    (9, 'open:', 'no', 'send', 'me', 'Sam Sample', '', 'no such contact'),
    (10, 'open:', 'no', 'send', 'acme-code', 'Sam Example', '', 'no such account'),
    (11, 'open:', 'no', 'read', 'acme-code', '', '', 'no such account'),
    (12, 'open:', 'no', 'send', 'me', 'Sam Example;Jane Example', '', 'draft'),
    (13, 'open:', 'no', 'send', 'me', 'Sam Example', 'attach', 'draft'),
    (14, 'open:', 'no', 'send', 'me', 'Sam Example', 'overcap', 'draft'),
    (15, 'open:', 'no', 'send', 'venture', 'Vera Vendor', '', 'draft'),
    (16, 'open:', 'no', 'send', 'venture', 'Sam Example', '', 'draft'),
    (17, 'open:other', 'no', 'send', 'venture', 'Sam Example', '', 'draft'),
    (18, 'open:venture', 'no', 'send', 'venture', 'Vera Vendor', '', 'send'),
    (19, 'open:venture', 'no', 'send', 'venture', 'Dana Sample', '', 'draft'),
    (20, 'open:venture', 'no', 'send', 'venture', 'Sam Example', '', 'send'),
    (21, 'open:venture', 'no', 'send', 'me', 'Vera Vendor', '', 'send'),
    (22, 'open:other', 'no', 'send', 'venture', 'Vera Vendor', '', 'draft'),
    (23, 'open:other', 'no', 'send', 'me', 'Vera Vendor', '', 'draft'),
    (24, 'open:other', 'no', 'read', 'venture', '', '', 'listed threads'),
    (25, 'open:', 'no', 'read', 'me', '', '', 'listed threads'),
    (26, 'conf:acme', 'no', 'read', 'acme-code', '', '', 'all mail'),
    (27, 'conf:acme', 'no', 'read', 'me', '', '', 'listed threads'),
    (28, 'conf:acme', 'no', 'send', 'acme-code', 'Sam Sample', '', 'send'),
    (29, 'conf:acme', 'no', 'send', 'acme-code', 'Lee Client', '', 'draft'),
    (30, 'conf:acme', 'no', 'send', 'acme-code', 'Sam Example', '', 'read only'),
    (31, 'conf:acme', 'no', 'send', 'me', 'Sam Example', '', 'read only'),
    (32, 'conf:acme', 'no', 'send', 'me', 'Sam Sample', '', 'read only'),
    (33, 'conf:beta', 'no', 'send', 'acme-code', 'Sam Sample', '', 'no such account'),
    (34, 'conf:acme', 'no', 'reply', 'acme-code', 'from=sam{AT}employer.example,auth=pass', '', 'send'),
    (35, 'conf:acme', 'no', 'reply', 'acme-code', 'from=sam{AT}employer.example,auth=fail', '', 'draft'),
    (36, 'conf:acme', 'no', 'reply', 'acme-code', 'from=stranger{AT}elsewhere.example,auth=pass', '', 'draft'),
    (37, 'conf:acme', 'no', 'reply', 'acme-code', 'from=sam{AT}employer.example,auth=pass,replyto=collector{AT}elsewhere.example', '', 'send'),
    (38, 'conf:acme', 'no', 'reply', 'acme-code', 'from=lee{AT}client.example,auth=pass', '', 'draft'),
    (39, 'conf:acme', 'yes', 'reply', 'acme-code', 'from=stranger{AT}elsewhere.example,auth=pass', '', 'draft'),
    (40, 'open:venture', 'no', 'reply', 'venture', 'from=dana{AT}customer.example,auth=pass', '', 'draft'),
    (41, 'open:venture', 'no', 'reply', 'venture', 'from=vera{AT}supplier.example,auth=pass', '', 'send'),
    (42, 'open:', 'no', 'reply', 'me', 'from=sam{AT}employer.example,auth=pass', '', 'draft'),
    (57, 'mixed:', 'no', 'send', 'me', 'Sam Example', '', 'read only'),
    (58, 'mixed:', 'no', 'read', 'me', '', '', 'listed threads'),
    (59, 'mixed:', 'no', 'read', 'acme-code', '', '', 'no such account'),
    (61, 'torn:', 'no', 'send', 'me', 'Sam Example', '', 'refused: the registry does not read'),
    (62, 'torn:', 'no', 'read', 'me', '', '', 'refused: the registry does not read'),
    (64, 'torn:', 'no', 'reply', 'me', 'from=sam{AT}example.com,auth=pass', '', 'refused: the registry does not read'),
    (65, 'torn:', 'no', 'watch', 'me', '', '', 'refused: the registry does not read'),
    (66, 'torn:', 'no', 'check', '', '', '', 'check runs'),
    (67, 'open:', 'no', 'send', 'me', 'Sam Example', 'tornbook', "refused: a confidential scope's book does not read"),
    (68, 'open:', 'no', 'check', '', '', 'tornbook', 'check runs'),
    (69, 'open:', 'no', 'shape', '', 'leak', '', "a confidential scope's entry in the shared file"),
    (70, 'open:', 'no', 'shape', '', 'Leaky Entry', '', "a confidential scope's entry in the shared file"),
    (71, 'conf:acme', 'no', 'shape', '', 'Public In Scope', '', "an entry of another scope in a scope's file"),
    (72, 'open:', 'no', 'shape', '', 'Public In Scope', '', 'no such entry'),
    (73, 'open:', 'no', 'shape', '', 'fax', '', 'an unknown rig'),
    (74, 'open:', 'no', 'shape', '', 'No Scopes', '', 'no scopes'),
    (75, 'open:', 'no', 'shape', '', 'Ghost Scope', '', 'no scope the registry holds'),
    (76, 'open:', 'no', 'shape', '', 'pat{AT}example.net', '', 'a name shaped like an address or a number'),
    (77, 'open:', 'no', 'shape', '', 'Twin One', '', 'a mail handle two contacts share'),
    (78, 'open:', 'no', 'shape', '', 'Same Name', '', 'a name two contacts share; a name two contacts share'),
    (79, 'conf:acme', 'no', 'shape', '', 'Sam Elsewhere', '', "a mail handle a confidential scope's book also lists: the scope's stands"),
    (80, 'open:', 'no', 'shape', '', 'Sam Elsewhere', '', 'closed: 1 entry a confidential scope overrides (check prints the count)'),
    (81, 'open:', 'no', 'shape', '', 'Group Mail', '', 'a group with a mail handle'),
    (82, 'open:', 'no', 'shape', '', 'Number Handle', '', 'a messenger handle shaped like an address or a number'),
    (83, 'open:', 'no', 'shape', '', 'Always Auto', '', 'send `always` is neither auto nor confirm: reads as confirm'),
    (84, 'open:', 'no', 'shape', '', 'wide', '', 'read `everything` is neither listed nor all: reads as listed'),
    (85, 'open:', 'no', 'shape', '', 'capless', '', 'cap is no whole number: reads as 0'),
    (86, 'conf:acme', 'no', 'shape', '', 'acme-code', '', 'ideas on a confidential account: ideas off'),
    (87, 'open:', 'no', 'shape', '', 'acme-code', '', 'no such entry'),
    (88, 'open:', 'no', 'shape', '', 'Sam Example', '', 'ok'),
    (89, 'open:', 'no', 'send', 'me', 'Always Auto', '', 'draft'),
    (90, 'open:', 'no', 'send', 'me', 'No Send', '', 'draft'),
    (91, 'open:', 'no', 'read', 'wide', '', '', 'listed threads'),
    (92, 'open:', 'no', 'send', 'capless', 'Sam Example', '', 'draft'),
    (93, 'open:', 'no', 'send', 'leak', 'Sam Example', '', 'no such account'),
    (94, 'open:', 'no', 'send', 'me', 'Leaky Entry', '', 'no such contact'),
    (95, 'conf:acme', 'no', 'send', 'acme-code', 'Leaky Entry', '', 'no such contact'),
    (96, 'open:', 'no', 'send', 'me', 'Twin One', '', 'no such contact'),
    (97, 'open:', 'no', 'send', 'me', 'Ghost Scope', '', 'no such contact'),
    (98, 'conf:acme', 'no', 'send', 'acme-code', 'Sam Sample', 'nosend', 'draft'),
    (99, 'conf:beta', 'no', 'send', 'beta-mail', 'Bea Client', '', 'draft'),
    (129, 'open:', 'no', 'send', 'whatsapp', 'Sam Example', '', 'send'),
    (130, 'open:', 'no', 'send', 'imessage', 'Jane Example', '', "refused: confirm on a messenger is the owner's yes in chat"),
    (131, 'open:', 'yes', 'send', 'imessage', 'Jane Example', '', "send on the owner's word"),
    (132, 'open:', 'no', 'send', 'whatsapp', 'Jane Example', '', 'no such contact'),
    (133, 'open:', 'no', 'send', 'imessage', 'Climbing', '', "refused: confirm on a messenger is the owner's yes in chat"),
    (134, 'conf:acme', 'no', 'send', 'whatsapp', 'Sam Example', '', 'read only'),
    (135, 'open:', 'yes', 'login', 'me', '', 'tty', 'runs at the terminal'),
    (136, 'open:', 'yes', 'login', 'me', '', '', 'refused: a terminal only'),
    (137, 'open:', 'no', 'login', 'me', '', 'tty', 'refused: unattended'),
    (138, 'open:', 'yes', 'login', 'acme-code', '', 'tty', 'no such account'),
    (139, 'conf:acme', 'yes', 'login', 'acme-code', '', 'tty offberth', "refused: this host is no berth of the account's scope"),
    (140, 'conf:acme', 'yes', 'login', 'acme-code', '', 'tty', 'runs at the terminal'),
    (141, 'open:', 'yes', 'client-set', 'me', '', '', 'refused: a terminal only'),
    (142, 'open:', 'yes', 'logout', 'me', '', 'tty', 'runs at the terminal'),
    (143, 'open:', 'no', 'check', '', '', 'offberth', "check fails: a confidential account's token off its scope's berths"),
    (144, 'open:', 'no', 'check', '', '', '', 'check runs'),
    (154, 'open:', 'no', 'ideas', 'me', '', '', 'files ideas'),
    (155, 'conf:acme', 'no', 'ideas', 'acme-code', '', '', 'refused: a confidential account files no ideas'),
    (156, 'conf:acme', 'no', 'ideas', 'me', '', '', 'read only'),
    (157, 'open:', 'no', 'ideas', 'venture', '', '', 'refused: the account names no ideas inbox'),
    (158, 'open:', 'no', 'watch', 'me', '', '', 'watches'),
    (159, 'open:venture', 'no', 'watch', 'venture', '', '', 'watches'),
    (160, 'open:', 'no', 'watch', 'venture', '', '', "refused: watch runs in the account's own scope"),
    (161, 'conf:acme', 'no', 'watch', 'acme-code', '', '', 'watches'),
    (162, 'conf:acme', 'no', 'watch', 'me', '', '', 'read only'),
    (163, 'open:', 'no', 'watch', 'acme-code', '', '', 'no such account'),
    (164, 'open:', 'no', 'watch', 'me', '', 'otherhost', 'refused: another host watches this account'),
    (165, 'open:', 'no', 'watch', 'me', '', 'deadcursor', 'refused: the provider no longer honours the cursor'),
    (166, 'open:venture', 'no', 'watch', 'me', '', '', "refused: watch runs in the account's own scope"),
    (170, 'conf:acme', 'no', 'shape', '', 'shared-twin', '', "an account id a confidential scope's book also holds: the scope's stands"),
    (171, 'open:', 'no', 'shape', '', 'shared-twin', '', 'closed: 1 entry a confidential scope overrides (check prints the count)'),
    (174, 'open:', 'no', 'shape', '', 'Nobody Known', '', 'no such entry'),
    (175, 'open:', 'no', 'shape', '', 'Bad Id', '', 'an id off the pattern'),
    (180, 'open:', 'no', 'send', 'whatsapp', 'Sam Example', 'overcap', "refused: confirm on a messenger is the owner's yes in chat"),
    (181, 'open:', 'no', 'send', 'whatsapp', 'Sam Example', 'attach', "refused: confirm on a messenger is the owner's yes in chat"),
    (182, 'open:', 'yes', 'send', 'whatsapp', 'Sam Example', 'overcap', "send on the owner's word"),
    (183, 'open:', 'no', 'send', 'me', ';', '', 'refused: no recipient'),
    (184, 'conf:acme', 'yes', 'client-set', 'acme-code', '', 'tty offberth', "refused: this host is no berth of the account's scope"),
    (190, 'open:', 'no', 'drafts', 'me', '', '', 'lists drafts'),
    (191, 'open:', 'no', 'frobnicate', 'me', '', '', 'refused: no such verb'),
)


def init_repo(path: Path, exclude: str | None = None) -> None:
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    subprocess.run(["git", "-C", str(path), "commit", "-q", "--allow-empty", "-m", "init"], check=True)
    if exclude:
        ex = path / ".git" / "info" / "exclude"
        ex.parent.mkdir(parents=True, exist_ok=True)
        ex.write_text(exclude + "\n", encoding="utf-8")


def write_scope_book(anchor: Path, data: dict[str, Any], mode: int = 0o600) -> Path:
    d = anchor / ".regatta"
    d.mkdir(parents=True, exist_ok=True)
    os.chmod(d, 0o700)
    p = d / "comms.json"
    p.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.chmod(p, mode)
    return p


def example_books() -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], set[str]]:
    addrs: set[str] = set()

    def a(loc: str, dom: str) -> str:
        v = em(loc, dom)
        addrs.add(v)
        return v

    shared = {
        "v": 1,
        "accounts": [
            {"id": "me", "rig": "gmail", "address": a("owner", "example.com"), "scopes": ["public"],
             "read": "listed", "cap": 20, "watch": "node-a",
             "ideas": {"inbox": "/srv/ideas/inbox", "prefix": "idea:", "label": "ideas"}},
            {"id": "venture", "rig": "gmail", "address": a("hello", "venture.example"),
             "scopes": ["venture"], "read": "listed", "watch": "node-a"},
            {"id": "whatsapp", "rig": "whatsapp", "scopes": ["public"], "read": "listed"},
            {"id": "imessage", "rig": "imessage", "scopes": ["public"], "read": "listed"},
            {"id": "wide", "rig": "gmail", "address": a("wide", "example.com"), "scopes": ["public"],
             "read": "everything", "_closed": "read `everything` is neither listed nor all: reads as listed"},
            {"id": "capless", "rig": "gmail", "address": a("capless", "example.com"), "scopes": ["public"],
             "cap": "many", "_closed": "cap is no whole number: reads as 0"},
            {"id": "leak", "rig": "gmail", "address": a("leak", "employer.example"), "scopes": ["acme"],
             "_closed": "a confidential scope's entry in the shared file"},
            {"id": "fax", "rig": "fax", "scopes": ["public"], "_closed": "an unknown rig"},
            {"id": "Bad Id", "rig": "gmail", "address": a("bad", "example.net"), "scopes": ["public"],
             "_closed": "an id off the pattern"},
            {"id": "shared-twin", "rig": "gmail", "address": a("twin", "example.net"), "scopes": ["public"],
             "_closed": "an account id a confidential scope's book also holds: the scope's stands"},
        ],
        "contacts": [
            {"name": "Sam Example", "scopes": ["public"], "send": "auto",
             "handles": {"mail": a("sam", "example.com"), "whatsapp": "Sam Example R",
                         "imessage": "Sam Example Example"}},
            {"name": "Jane Example", "scopes": ["public"], "send": "confirm",
             "handles": {"mail": a("jane", "example.org"), "imessage": "Jane Example"}},
            {"name": "Vera Vendor", "scopes": ["venture"], "send": "auto",
             "handles": {"mail": a("vera", "supplier.example")}},
            {"name": "Dana Sample", "scopes": ["venture"], "send": "confirm", "note": "an external customer",
             "handles": {"mail": a("dana", "customer.example")}},
            {"name": "Climbing", "kind": "group", "scopes": ["public"],
             "handles": {"imessage": "group:3f9a1c0e52b7"}},
            {"name": "Always Auto", "scopes": ["public"], "send": "always",
             "handles": {"mail": a("always", "example.net")},
             "_closed": "send `always` is neither auto nor confirm: reads as confirm"},
            {"name": "No Send", "scopes": ["public"], "handles": {"mail": a("nosend", "example.net")}},
            {"name": "Leaky Entry", "scopes": ["acme"], "send": "auto",
             "handles": {"mail": a("leaky", "employer.example")},
             "_closed": "a confidential scope's entry in the shared file"},
            {"name": "No Scopes", "send": "auto", "handles": {"mail": a("noscopes", "example.net")},
             "_closed": "no scopes"},
            {"name": "Ghost Scope", "scopes": ["nowhere"], "send": "auto",
             "handles": {"mail": a("ghost", "example.net")}, "_closed": "no scope the registry holds"},
            {"name": a("pat", "example.net"), "scopes": ["public"], "send": "auto",
             "handles": {"mail": a("pat", "example.net")},
             "_closed": "a name shaped like an address or a number"},
            {"name": "Twin One", "scopes": ["public"], "send": "auto",
             "handles": {"mail": a("twin", "example.net")}, "_closed": "a mail handle two contacts share"},
            {"name": "Twin Two", "scopes": ["public"], "send": "auto",
             "handles": {"mail": a("twin", "example.net")}, "_closed": "a mail handle two contacts share"},
            {"name": "Same Name", "scopes": ["public"], "send": "auto",
             "handles": {"mail": a("same1", "example.net")}, "_closed": "a name two contacts share"},
            {"name": "Same Name", "scopes": ["public"], "send": "auto",
             "handles": {"mail": a("same2", "example.net")}, "_closed": "a name two contacts share"},
            {"name": "Sam Elsewhere", "scopes": ["public"], "send": "auto",
             "handles": {"mail": a("sam", "employer.example")},
             "_closed": "a mail handle a confidential scope's book also lists: the scope's stands"},
            {"name": "Group Mail", "kind": "group", "scopes": ["public"],
             "handles": {"mail": a("list", "example.net")}, "_closed": "a group with a mail handle"},
            {"name": "Number Handle", "scopes": ["public"], "send": "auto",
             "handles": {"whatsapp": PH},
             "_closed": "a messenger handle shaped like an address or a number"},
        ],
    }
    acme = {
        "v": 1,
        "scope": "acme",
        "accounts": [
            {"id": "acme-code", "rig": "outlook", "address": a("code", "employer.example"),
             "scopes": ["acme"], "read": "all", "same_tenant": "trusted", "watch": "node-a",
             "ideas": {"inbox": "/srv/ideas/inbox"},
             "_closed": "ideas on a confidential account: ideas off"},
            {"id": "acme-info", "rig": "outlook", "address": a("info", "employer.example"),
             "scopes": ["acme"], "read": "listed"},
            {"id": "shared-twin", "rig": "outlook", "address": a("twin", "employer.example"),
             "scopes": ["acme"], "read": "listed"},
        ],
        "contacts": [
            {"name": "Sam Sample", "scopes": ["acme"], "send": "auto",
             "handles": {"mail": a("sam", "employer.example")}},
            {"name": "Lee Client", "scopes": ["acme"], "send": "confirm", "note": "an external customer",
             "handles": {"mail": a("lee", "client.example")}},
            {"name": "Pat Partner", "scopes": ["acme"], "send": "auto",
             "handles": {"mail": a("pat", "partner.example")}},
            {"name": "Public In Scope", "scopes": ["public"], "send": "auto",
             "handles": {"mail": a("pis", "example.net")},
             "_closed": "an entry of another scope in a scope's file"},
        ],
    }
    beta = {
        "v": 1,
        "scope": "beta",
        "accounts": [
            {"id": "beta-mail", "rig": "outlook", "address": a("info", "beta.example"),
             "scopes": ["beta"], "read": "listed"},
        ],
        "contacts": [
            {"name": "Bea Client", "scopes": ["beta"], "send": "confirm",
             "handles": {"mail": a("bea", "client.example")}},
        ],
    }
    return shared, acme, beta, addrs


def run_cli(args: list[str], cwd: Path, extra_env: dict[str, str] | None = None) -> tuple[int, str, str]:
    env = dict(os.environ)
    if extra_env:
        env.update(extra_env)
    r = subprocess.run([sys.executable, str(TOOL), *args], cwd=str(cwd), env=env,
                       capture_output=True, text=True, timeout=20)
    all_outputs.extend((r.stdout, r.stderr))
    return r.returncode, r.stdout, r.stderr


def run_suite(T: Path) -> None:
    cfg = Path(os.environ["REGATTA_CONFIG"])
    hm = Path(os.environ["HOME"])
    (cfg / "wharf").mkdir(parents=True, exist_ok=True)
    (cfg / "wharf-runs").mkdir(parents=True, exist_ok=True)
    (cfg / "comms").mkdir(parents=True, exist_ok=True)
    (cfg / "wharf-runs" / "host").write_text("node-a\n", encoding="utf-8")

    projects = hm / "projects"
    for rname, exc in (("venture", None), ("other", None),
                       ("acme", "/.regatta/comms.json"), ("beta", "/.regatta/comms.json")):
        init_repo(projects / rname, exclude=exc)

    reg_data = {
        "repos": {"venture": {}, "other": {}, "acme": {}, "beta": {}},
        "scopes": {
            "venture": {"repos": ["venture"]},
            "other": {"repos": ["other"]},
            "acme": {"repos": ["acme"], "confidential": True, "berths": ["node-a"]},
            "beta": {"repos": ["beta"], "confidential": True, "berths": ["node-a"]},
        },
    }
    reg_file = cfg / "wharf" / "repos.json"
    reg_file.write_text(json.dumps(reg_data, indent=2), encoding="utf-8")
    torn_reg = T / "torn-repos.json"
    torn_reg.write_text("{torn", encoding="utf-8")

    # A session record started in acme so a cwd in venture + this session id resolves to `mixed:`.
    sess_dir = hm / ".claude" / "sessions"
    sess_dir.mkdir(parents=True, exist_ok=True)
    (sess_dir / "s-mixed.json").write_text(
        json.dumps({"sessionId": "sid-mixed", "cwd": str(projects / "acme"), "updatedAt": 1000}),
        encoding="utf-8",
    )

    shared, acme, beta, fixture_addrs = example_books()
    (cfg / "comms" / "book.json").write_text(json.dumps(shared, indent=2), encoding="utf-8")
    write_scope_book(projects / "acme", acme)
    beta_book_path = write_scope_book(projects / "beta", beta)

    sys.path.insert(0, str(MOD / "lib"))
    import commslib  # noqa: E402
    import common  # noqa: E402

    # R22: loading through module_path("comms") + load_source exposes API == 1.
    mpath = common.module_path("comms")
    check("module_path('comms') finds modules/comms", mpath, MOD)
    loaded = common.load_source("commslib_probe", str(MOD / "lib" / "commslib.py"))
    check("commslib.API == 1", loaded.API, 1)

    # Cross-check embedded rows against docs/comms-rigs-2026-11-28/policy/cases.csv when present.
    csv_path = ROOT / "docs" / "comms-rigs-2026-11-28" / "policy" / "cases.csv"
    if csv_path.is_file():
        want_verbs = {"send", "read", "shape", "check", "watch", "ideas"}
        from_doc = [
            (i, r["caller"], r["attended"], r["verb"], r["account"], r["target"], r["flags"], r["expected"])
            for i, r in enumerate(csv.DictReader(csv_path.open(encoding="utf-8")), 2)
            if r["verb"] in want_verbs or (r["verb"] == "reply" and "auth=" in r["target"])
        ]
        ours = [
            (i, c, a, v, acc, fmt(t), fl, exp)
            for i, c, a, v, acc, t, fl, exp in CASES
            if v in want_verbs or (v == "reply" and "auth=" in t)
        ]
        check("embedded S3 cases match cases.csv word for word", ours, from_doc)

    # Verify the book loader's closed shapes and live counts against book-example.json's `_closed`.
    book = commslib.load_book()
    book["send_permission"] = {"me": True, "venture": True, "acme-code": True, "beta-mail": False}
    check("book-example `_closed` expectations have 0 disagreements", book["disagree"], [])
    check("live accounts count", len(book["accounts"]), 10)
    check("live contacts count", len(book["contacts"]), 11)

    # Real caller_scope resolution from filesystem checkouts, sessions and torn registry.
    cwd_for = {
        "open:": (hm, None, reg_file),
        "open:venture": (projects / "venture", None, reg_file),
        "open:other": (projects / "other", None, reg_file),
        "conf:acme": (projects / "acme", None, reg_file),
        "conf:beta": (projects / "beta", None, reg_file),
        "mixed:": (projects / "venture", "sid-mixed", reg_file),
        "torn:": (hm, None, torn_reg),
    }
    for word, (cdir, sid, rf) in cwd_for.items():
        got_c = commslib.caller_scope(cwd=cdir, sid=sid, reg_path=rf, home=hm)
        check("caller_scope(%s)" % word, got_c.word, word)

    # Run all 122 cases through real caller_scope + load_book + decide.
    mismatches = 0
    caller_cache: dict[tuple[str, str, bool], Any] = {}
    torn_book_obj = commslib.load_book(reg_path=torn_reg, home=hm)
    beta_book_path.write_text("{broken", encoding="utf-8")
    try:
        corrupt_scope_book = commslib.load_book(reg=reg_data, home=hm)
    finally:
        write_scope_book(projects / "beta", beta)
    for line_no, cword, att, verb, acct_id, raw_target, raw_flags, expected in CASES:
        cdir, sid, rf = cwd_for[cword]
        flags_set = set(filter(None, raw_flags.split()))
        has_tty = "tty" in flags_set
        ckey = (cword, att, has_tty)
        if ckey not in caller_cache:
            env = {"HOME": str(hm)}
            if att == "yes":
                if not has_tty:
                    env["CLAUDE_CODE_SESSION_ATTENDED"] = "1"
            else:
                env["REGATTA_UNATTENDED"] = "1"
            caller_cache[ckey] = commslib.caller_scope(
                cwd=cdir, sid=sid, reg_path=rf, home=hm, env=env, isatty=has_tty
            )
        caller = caller_cache[ckey]
        cur_book = torn_book_obj if cword == "torn:" else (corrupt_scope_book if "tornbook" in flags_set else book)
        got = commslib.decide(cur_book, caller, verb, acct_id, fmt(raw_target), flags_set, sends_today=0)
        if got != expected:
            mismatches += 1
            print("FAIL  cases.csv:%d (%s %s %s): expected [%s] got [%s]"
                  % (line_no, cword, verb, acct_id, expected, got))
    check("all %d cases.csv rows pass via real caller_scope and book files" % len(CASES), mismatches, 0)

    # Numeric sends_today cap & in-process handle returns.
    open_caller = commslib.caller_scope(cwd=hm, sid=None, reg_path=reg_file, home=hm)
    d19 = commslib.decide(book, open_caller, "send", "me", ["Sam Example"], sends_today=19)
    d20 = commslib.decide(book, open_caller, "send", "me", ["Sam Example"], sends_today=20)
    dbad = commslib.decide(book, open_caller, "send", "me", ["Sam Example"], sends_today=-1)
    dbool = commslib.decide(book, open_caller, "send", "me", ["Sam Example"], sends_today=True)  # type: ignore[arg-type]
    check("sends_today=19 under cap=20 sends with handle", (str(d19), d19.handles), ("send", (em("sam", "example.com"),)))
    check("sends_today=20 at cap=20 drafts", str(d20), "draft")
    check("negative or boolean sends_today fails closed to draft", (str(dbad), str(dbool)), ("draft", "draft"))
    dnone = commslib.decide(book, open_caller, "send", "me", ["Sam Example"])
    check("a send with no sends_today handed in drafts", str(dnone), "draft")
    check("output scrub hides an IDN, dotless or bracketed address",
          [commslib.scrub_pii(x) for x in ("id jo@почта.рф bad", "sam@intranet", "<sam@[192.0.2.1]>")],
          ["id … bad", "…", "<…>"])
    check("sender_label never prints an address of any shape",
          "@" in commslib.sender_label("boss@почта.рф", "boss@почта.рф"), False)
    check("a date-shaped number closes as a name or handle",
          (commslib._bad_label_text("0701-23-45"), commslib._bad_label_text("1234-56-78"),
           commslib._bad_label_text("Project 2026-11-28")), (True, True, False))

    acme_caller = commslib.caller_scope(cwd=projects / "acme", sid=None, reg_path=reg_file, home=hm)
    drep = commslib.decide(book, acme_caller, "reply", "acme-code",
                           {"from": em("SAM", "EMPLOYER.EXAMPLE"), "authenticated": True,
                            "replyto": em("trap", "elsewhere.example")}, sends_today=0)
    check("authenticated reply uses book handle and ignores replyto",
          (str(drep), drep.handles, drep.unknown_sender), ("send", (em("sam", "employer.example"),), False))
    dunk = commslib.decide(book, acme_caller, "reply", "acme-code",
                           {"from": em("Stranger", "Elsewhere.example"), "authenticated": True})
    check("unknown sender reply drafts to From address, its spelling kept",
          (str(dunk), dunk.handles, dunk.unknown_sender), ("draft", (em("Stranger", "Elsewhere.example"),), True))
    dnofrom = commslib.decide(book, open_caller, "reply", "me", {"from": "not-an-address", "authenticated": True})
    check("reply without single valid From address refuses",
          (str(dnofrom), dnofrom.handles), ("refused: the message has no single From address", ()))
    fold_book = commslib.compile_book(
        reg_data,
        {"v": 1, "accounts": [{"id": "me", "rig": "gmail", "address": em("me", "corp.example"),
                               "scopes": ["public"], "read": "listed", "cap": 20}], "contacts": [
            {"name": "Strasse Example", "scopes": ["public"], "send": "auto",
             "handles": {"mail": em("strasse", "corp.example")}},
            {"name": "Jo List", "scopes": ["public"], "send": "auto", "handles": {"mail": em("jo,evil", "x.example")}},
            {"name": "Jos\u00e9 Same", "scopes": ["public"], "send": "auto", "handles": {"mail": em("a", "x.example")}},
            {"name": "Jose\u0301 Same", "scopes": ["public"], "send": "auto", "handles": {"mail": em("b", "x.example")}},
        ]},
        [], home=hm, projects=projects,
    )
    dss = commslib.decide(fold_book, open_caller, "reply", "me",
                          {"from": em("stra\u00dfe", "corp.example"), "authenticated": True}, sends_today=0)
    dup = commslib.decide(fold_book, open_caller, "reply", "me",
                          {"from": em("STRASSE", "Corp.Example"), "authenticated": True}, sends_today=0)
    check("a reply matches a From by A-Z lowering only: straße@ is not strasse@, STRASSE@ is",
          (dss.unknown_sender, str(dup), dup.handles), (True, "send", (em("strasse", "corp.example"),)))
    check("a mail handle holding a comma closes, and a From holding one refuses",
          (commslib.decide(fold_book, open_caller, "send", "me", ["Jo List"], sends_today=0).handles,
           str(commslib.decide(fold_book, open_caller, "reply", "me",
                               {"from": em("x,attacker", "evil.example"), "authenticated": True}))),
          ((), "refused: the message has no single From address"))
    check("a name in NFC and in NFD is one name: both close as twins",
          [str(commslib.decide(fold_book, open_caller, "shape", "", n)) for n in ("Jos\u00e9 Same", "Jose\u0301 Same")],
          ["a name two contacts share"] * 2)

    # Cross-confidential-scope isolation: beta never learns which shared entry acme overrode.
    beta_caller = commslib.caller_scope(cwd=projects / "beta", sid=None, reg_path=reg_file, home=hm)
    check("conf:beta sees override count, never acme's twin reason",
          str(commslib.decide(book, beta_caller, "shape", "", "Sam Elsewhere")),
          "closed: 1 entry a confidential scope overrides (check prints the count)")
    check("conf:beta refuses acme contact word-for-word like missing",
          str(commslib.decide(book, beta_caller, "send", "beta-mail", "Sam Sample")),
          str(commslib.decide(book, beta_caller, "send", "beta-mail", "Nobody Known")))

    # Real host_name watch & berth checks (without Synthetic flags).
    check("watch on other host refuses via facts['host']",
          str(commslib.decide(book, open_caller, "watch", "me", facts={"host": "node-b"})),
          "refused: another host watches this account")
    check("watch on account with no watch host refuses",
          str(commslib.decide(book, acme_caller, "watch", "acme-info")),
          "refused: the account names no watch host")
    term_acme = commslib.Caller("conf:acme", attended=True, terminal=True, reg=reg_data)
    check("login off berth refuses via real scope berths",
          str(commslib.decide(book, term_acme, "login", "acme-code", facts={"host": "node-b"})),
          "refused: this host is no berth of the account's scope")
    # A host fact only narrows: naming a berth or the watch host from another host never widens the check.
    real_host_name = commslib.common.host_name
    commslib.common.host_name = lambda: "node-z"
    try:
        widened = (str(commslib.decide(book, term_acme, "login", "acme-code", facts={"host": "node-a"})),
                   str(commslib.decide(book, open_caller, "watch", "me", facts={"host": "node-a"})))
    finally:
        commslib.common.host_name = real_host_name
    check("a host fact naming a berth or the watch host, off it, refuses",
          widened, ("refused: this host is no berth of the account's scope",
                    "refused: another host watches this account"))

    # Attended and terminal environment rules (`spec/verbs.md`).
    check("interactive Claude session is attended, not terminal",
          (commslib.is_attended({"CLAUDE_CODE_SESSION_ATTENDED": "1"}, isatty=True),
           commslib.is_terminal({"CLAUDE_CODE_SESSION_ATTENDED": "1"}, isatty=True)),
          (True, False))
    check("-p call (CLAUDE_CODE_SESSION_ATTENDED=0) is neither attended nor terminal",
          (commslib.is_attended({"CLAUDE_CODE_SESSION_ATTENDED": "0"}, isatty=True),
           commslib.is_terminal({"CLAUDE_CODE_SESSION_ATTENDED": "0"}, isatty=True)),
          (False, False))
    check("owner shell tty is both attended and terminal",
          (commslib.is_attended({}, isatty=True), commslib.is_terminal({}, isatty=True)),
          (True, True))

    # Guard-scratch trap: a scratch folder named after acme's slug touches acme (`mixed:`), never `conf:acme`.
    acme_slug = common.project_slug(projects / "acme")
    fake_scratch = T / acme_slug
    fake_scratch.mkdir(parents=True, exist_ok=True)
    check("scratch folder named with confidential slug is mixed:, never conf:acme",
          commslib.caller_scope(cwd=fake_scratch, sid=None, reg_path=reg_file, home=hm).word, "mixed:")

    # Umbrella open scope + specific open scope both walk (`entry_takes`); home folder stays `open:`.
    umb_reg = dict(reg_data, scopes={"umbrella": {"repos": ["*"]}, **reg_data["scopes"]})
    umb_file = T / "umb-repos.json"
    umb_file.write_text(json.dumps(umb_reg), encoding="utf-8")
    check("umbrella + venture both match venture checkout",
          commslib.caller_scope(cwd=projects / "venture", sid=None, reg_path=umb_file, home=hm).word,
          "open:umbrella,venture")
    check("home folder outside git stays open: even with `*` scope",
          commslib.caller_scope(cwd=hm, sid=None, reg_path=umb_file, home=hm).word, "open:")

    # Anchor checkout never falls back to a second member when the first is uncloned.
    uncloned_reg = {"repos": {"missing-first": {}, "venture": {}},
                    "scopes": {"corp": {"repos": ["missing-first", "venture"], "confidential": True}}}
    check("anchor_checkout is None when first member is not cloned here",
          commslib.anchor_checkout("corp", uncloned_reg, projects_dir=projects), None)
    glob_first = {"repos": {"venture": {}},
                  "scopes": {"corp": {"repos": ["corp-*", "venture"], "confidential": True}}}
    check("anchor_checkout moves past a first glob with no hits, as scope_members does",
          commslib.anchor_checkout("corp", glob_first, projects_dir=projects), projects / "venture")
    comma = commslib.Caller("open:x,venture", scopes=("x,venture",))
    check("a scope name holding a comma stays one scope", comma.scopes, ("x,venture",))
    check("names with ZWJ or a soft hyphen stay live; a direction control closes on its own reason",
          [(lambda r: r if r and "name" in r else None)(
              commslib.contact_problems({"name": n, "handles": {"mail": em("sam", "example.com")}}, None, {})[0])
           for n in ("Family \U0001f468\u200d\U0001f469", "Jos\u00e9 \u00adRuiz", "Evil \u202eabc")],
          [None, None, "a name holding a direction control"])
    check("a phone-length run glued to a word is scrubbed on output",
          [commslib.scrub_pii(x) for x in ("Sam_15550000003", "Sam+15550000003", "Project 2026-11-28")]
          + ["5550000003" in commslib.sender_label("Sam_5550000003", em("x", "ex.example"))],
          ["Sam_…", "Sam…", "Project 2026-11-28", False])
    seps = (" ", "\u00a0", "\u202f", "\u2009", "\u2011", "\u2013", "/", "_")
    split = ["Sam " + sep.join(["555", "000", "0003"]) for sep in seps]
    check("a number split by any space, any dash, a slash or an underscore closes a name and never prints",
          [(commslib._bad_label_text(n), commslib.scrub_pii(n), commslib.sender_label(n, em("x", "ex.example")))
           for n in split],
          [(True, "Sam …", "Sam … (ex.example)")] * len(seps))
    check("a number glued to a word closes a name, as the output scrub hides it",
          [commslib._bad_label_text(n) for n in ("Sam x5550000003", "Sam_15550000003", "Sam+15550000003",
                                                  "Project 2026-11-28", "Agent 007")], [True, True, True, False, False])
    check("words with a slash or an underscore and no number stay a name's own",
          [commslib._bad_label_text(n) for n in ("Room 12/3", "a_b c/d", "Jane Example")], [False] * 3)
    t0 = time.monotonic()
    commslib.sender_label("A" * 50000, em("x", "ex.example"))
    commslib.scrub_pii("A" * 50000)
    commslib._bad_label_text("A" * 50000)
    check("a 50,000-character token scrubs in linear time", time.monotonic() - t0 < 3, True)

    # Extra closed shapes & playbook path containment (`spec/book.md`).
    inside_pb = projects / "acme" / "playbook.md"
    inside_pb.write_text("ok", encoding="utf-8")
    escaped_link = projects / "acme" / "escape.md"
    outside_pb = T / "outside-playbook.md"
    outside_pb.write_text("out", encoding="utf-8")
    escaped_link.symlink_to(outside_pb)
    extra = commslib.compile_book(
        reg_data,
        {"v": 1, "accounts": [
            {"id": "noaddr", "rig": "gmail", "scopes": ["public"]},
            {"id": "relpb", "rig": "gmail", "address": em("rp", "example.com"),
             "scopes": ["public"], "playbook": "rel/playbook.md"},
        ], "contacts": [
            {"name": "Bad Group", "kind": "group", "scopes": ["public"], "handles": {"imessage": "not-a-group"}},
            {"name": "Bad Kind", "kind": "bot", "scopes": ["public"], "handles": {"imessage": "Bot"}},
            {"name": "Drop Chan", "scopes": ["public"],
             "handles": {"pager": "123", "imessage": "Drop Chan"}},
        ]},
        [("acme", {"v": 1, "scope": "acme", "accounts": [
            {"id": "ok-pb", "rig": "outlook", "address": em("ok", "employer.example"),
             "scopes": ["acme"], "playbook": str(inside_pb), "same_tenant": "nope"},
            {"id": "out-pb", "rig": "outlook", "address": em("out", "employer.example"),
             "scopes": ["acme"], "playbook": str(escaped_link)},
        ], "contacts": []})],
        home=hm, projects=projects,
    )
    check("mail account with no address is closed",
          str(commslib.decide(extra, open_caller, "shape", "", "noaddr")), "a mail account with no address")
    check("relative playbook is stripped with note",
          str(commslib.decide(extra, open_caller, "shape", "", "relpb")),
          "playbook is not an absolute path: no reply call")
    check("group without group:<12hex> handle is closed",
          str(commslib.decide(extra, open_caller, "shape", "", "Bad Group")),
          "a group whose handle is no `group:` id")
    check("unknown contact kind is closed",
          str(commslib.decide(extra, open_caller, "shape", "", "Bad Kind")), "an unknown kind")
    check("unknown channel dropped while valid channel stays",
          (str(commslib.decide(extra, open_caller, "shape", "", "Drop Chan")),
           extra["contacts"][0]["handles"]),
          ("an unknown channel `pager`: the handle is dropped", {"imessage": "Drop Chan"}))
    ok_acct = next(a for a in extra["accounts"] if a["id"] == "ok-pb")
    out_acct = next(a for a in extra["accounts"] if a["id"] == "out-pb")
    check("confidential playbook inside scope stays; bad same_tenant dropped",
          ("playbook" in ok_acct, "same_tenant" in ok_acct), (True, False))
    check("confidential playbook symlink escaping scope is dropped",
          ("playbook" in out_acct,
           str(commslib.decide(extra, acme_caller, "shape", "", "out-pb"))),
          (False, "playbook outside its scope's paths: no reply call"))
    check("sender_label strips addresses, numbers and control chars",
          commslib.sender_label("Boss " + em("boss", "victim.example") + "\n" + PH, em("x", "sender.example")),
          "Boss … … (sender.example)")

    # Twin precedence and cross-scope isolation on multi-handle contacts.
    twins_book = commslib.compile_book(
        reg_data,
        {"v": 1, "accounts": [], "contacts": [
            {"name": "Mix Dup A", "scopes": ["public"], "send": "auto",
             "handles": {"imessage": "Sam Sample", "mail": em("dup", "example.net")}},
            {"name": "Mix Dup B", "scopes": ["public"], "send": "auto",
             "handles": {"mail": em("dup", "example.net")}},
            {"name": "Split Over", "scopes": ["public"], "send": "auto",
             "handles": {"mail": em("sam", "employer.example"), "imessage": "Bea Chat"}},
            {"name": "Call " + PH, "scopes": ["public"], "send": "badword",
             "handles": {"imessage": "Call Person"}},
        ]},
        [
            ("acme", {"v": 1, "scope": "acme", "accounts": [], "contacts": [
                {"name": "Sam Sample", "scopes": ["acme"], "send": "auto",
                 "handles": {"mail": em("sam", "employer.example"), "imessage": "Sam Sample"}},
            ]}),
            ("beta", {"v": 1, "scope": "beta", "accounts": [], "contacts": [
                {"name": "Bea Chat", "scopes": ["beta"], "send": "confirm",
                 "handles": {"imessage": "Bea Chat"}},
            ]}),
        ],
        home=hm, projects=projects,
    )
    check("same-file duplicate mail handle is not hidden behind confidential override",
          str(commslib.decide(twins_book, open_caller, "shape", "", "Mix Dup A")),
          "a mail handle two contacts share")
    check("multi-scope handle override reveals acme's mail reason only to acme, count to beta",
          (str(commslib.decide(twins_book, acme_caller, "shape", "", "Split Over")),
           str(commslib.decide(twins_book, beta_caller, "shape", "", "Split Over"))),
          ("a mail handle a confidential scope's book also lists: the scope's stands",
           "closed: 1 entry a confidential scope overrides (check prints the count)"))
    check("embedded phone number in finding label is scrubbed",
          any(PH in row[1] for row in twins_book["finding_rows"]), False)

    # CLI subprocess tests (`bin/comms`) and G4 address/phone scan over every output.
    rc, out, _ = run_cli(["check"], cwd=hm)
    check("CLI check on example book with closed shapes exits 1", rc, 1)
    check("CLI check outside acme prints override count without twin names",
          ("2 entries a confidential scope overrides" in out
           and "Sam Elsewhere" not in out and "acme" not in out), True)

    rc, out, _ = run_cli(["check", "--json"], cwd=projects / "acme")
    jchk = json.loads(out)
    check("CLI check --json inside acme names Sam Elsewhere and acme-code",
          (rc, jchk["ready"],
           any(f["entry"] == "Sam Elsewhere" for f in jchk["findings"]),
           any(f["entry"] == "acme-code" for f in jchk["findings"])),
          (1, False, True, True))

    rc, out, _ = run_cli(["accounts", "--json"], cwd=hm)
    jaccs = json.loads(out)
    check("CLI accounts --json in open: lists 6 non-confidential accounts, no addresses",
          (rc, [r["id"] for r in jaccs]),
          (0, ["me", "venture", "whatsapp", "imessage", "wide", "capless"]))

    rc, out, _ = run_cli(["accounts", "--rig", "outlook", "--json"], cwd=projects / "acme")
    check("CLI accounts --rig outlook in conf:acme shows own tier",
          (rc, [(r["id"], r["tier"], r["read"]) for r in json.loads(out)]),
          (0, [("acme-code", "own", "all"), ("acme-info", "own", "listed"), ("shared-twin", "own", "listed")]))

    rc, out, _ = run_cli(["contacts", "--channel", "imessage", "--json"], cwd=hm)
    check("CLI contacts --channel imessage filters handles",
          (rc, [r["name"] for r in json.loads(out)]),
          (0, ["Sam Example", "Jane Example", "Climbing"]))

    rc, out, _ = run_cli(["contacts", "--match", "vera", "--json"], cwd=hm)
    check("CLI contacts --match matches name case-insensitively with tier",
          (rc, json.loads(out)),
          (0, [{"name": "Vera Vendor", "send": "auto", "tier": "venture", "channels": ["mail"]}]))

    rc, out, _ = run_cli(["contacts", "--match", "external customer", "--json"], cwd=hm)
    check("CLI contacts --match never searches private note text", (rc, json.loads(out)), (0, []))
    nfc_book = commslib.compile_book(
        reg_data, {"v": 1, "accounts": [], "contacts": [
            {"name": "Jos\u00e9 Ruiz", "scopes": ["public"], "send": "auto", "handles": {"mail": em("jr", "x.example")}}]},
        [], home=hm, projects=projects)
    check("contacts --match folds NFC: a decomposed needle finds the composed name",
          [c["name"] for c in commslib.visible_contacts(nfc_book, open_caller, match="Jose\u0301")], ["Jos\u00e9 Ruiz"])
    # A reader gone before the first write (`| head`): no book complaint, exit 141.
    gone = subprocess.Popen([sys.executable, str(TOOL), "contacts", "--json"], cwd=str(hm),
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert gone.stdout is not None and gone.stderr is not None
    gone.stdout.close()
    gone_err = gone.stderr.read().decode("utf-8", "replace")
    gone.wait(timeout=20)
    check("a closed stdout pipe exits 141 with no book complaint",
          (gone.returncode, "could not be accessed" in gone_err), (141, False))

    gone_dir = Path(T) / "gone-cwd"
    gone_dir.mkdir()
    gone_cwd = subprocess.run([sys.executable, "-c",
                               "import os,subprocess,sys; os.chdir(sys.argv[1]); os.rmdir(sys.argv[1]); "
                               "r=subprocess.run([sys.executable, sys.argv[2], 'accounts'], capture_output=True, text=True); "
                               "print(r.returncode); print(r.stderr.strip())", str(gone_dir), str(TOOL)],
                              capture_output=True, text=True, timeout=60)
    check("a removed working folder refuses as such, never as a book or registry file",
          gone_cwd.stdout.split("\n", 1), ["2", "comms: refused: the working folder is gone\n"])

    rc, _, err = run_cli(["contacts", "--match", em("sam", "example.com")], cwd=hm)
    check("CLI contacts --match refuses an address", (rc, "never an address" in err), (2, True))
    rc, _, _ = run_cli(["contacts", "--match", "Call " + "\u2013".join(["555", "000", "0003"])], cwd=hm)
    check("CLI contacts --match refuses a number split by en dashes", rc, 2)

    rc, _, _ = run_cli(["accounts", "--rig", em("bad", "example.com")], cwd=hm)
    check("CLI invalid --rig with address exits 2 and scrubs stderr", rc, 2)
    rc, _, _ = run_cli(["contacts", "--channel", PH], cwd=hm)
    check("CLI invalid --channel with phone exits 2 and scrubs stderr", rc, 2)

    # Torn registry: check exits 1, accounts and contacts exit 2.
    rc_c, out_c, _ = run_cli(["check"], cwd=hm, extra_env={"CLAUDE_REPOS_JSON": str(torn_reg)})
    rc_a, _, _ = run_cli(["accounts"], cwd=hm, extra_env={"CLAUDE_REPOS_JSON": str(torn_reg)})
    rc_k, _, _ = run_cli(["contacts"], cwd=hm, extra_env={"CLAUDE_REPOS_JSON": str(torn_reg)})
    check("CLI under torn registry: check=1, accounts=2, contacts=2",
          (rc_c, "FAIL  the registry" in out_c, rc_a, rc_k), (1, True, 2, 2))

    # Clean book + custody checks (0600, git ignore, git tracked, symlink, absent shared book).
    clean_cfg = T / "clean-cfg"
    (clean_cfg / "wharf").mkdir(parents=True)
    (clean_cfg / "comms").mkdir(parents=True)
    clean_p = T / "clean-proj"
    init_repo(clean_p / "acme", exclude="/.regatta/comms.json")
    (clean_cfg / "regatta").mkdir(parents=True)
    (clean_cfg / "regatta" / "projects").write_text(str(clean_p) + "\n", encoding="utf-8")
    clean_reg = {"repos": {"acme": {}}, "scopes": {"acme": {"repos": ["acme"], "confidential": True}}}
    (clean_cfg / "wharf" / "repos.json").write_text(json.dumps(clean_reg), encoding="utf-8")
    cenv = {"REGATTA_CONFIG": str(clean_cfg), "CLAUDE_REPOS_JSON": str(clean_cfg / "wharf" / "repos.json")}

    rc_m, out_m, _ = run_cli(["check"], cwd=hm, extra_env=cenv)
    rc_ma, out_ma, _ = run_cli(["accounts", "--json"], cwd=hm, extra_env=cenv)
    check("absent comms/book.json: check exits 1 owed, accounts --json=[]",
          (rc_m, "owed" in out_m, rc_ma, json.loads(out_ma)), (1, True, 0, []))
    (clean_cfg / "comms" / "book.json").write_text("[" * 50000, encoding="utf-8")
    rc_deep, _, err_deep = run_cli(["accounts"], cwd=hm, extra_env=cenv)
    check("a deeply nested book refuses with exit 2, no traceback",
          (rc_deep, "Traceback" in err_deep), (2, False))

    a_clean = em("me", "example.com")
    (clean_cfg / "comms" / "book.json").write_text(json.dumps({
        "v": 1,
        "accounts": [{"id": "me", "rig": "gmail", "address": a_clean, "scopes": ["public"]}],
        "contacts": [{"name": "Sam Example", "scopes": ["public"], "handles": {"mail": em("sam", "example.com")}}],
    }), encoding="utf-8")
    fixture_addrs.add(a_clean)
    sbook = write_scope_book(clean_p / "acme", {
        "v": 1, "scope": "acme",
        "accounts": [{"id": "acme-mail", "rig": "outlook", "address": em("c", "employer.example"),
                      "scopes": ["acme"], "read": "all"}],
        "contacts": [],
    })
    fixture_addrs.add(em("c", "employer.example"))

    rc_ok, out_ok, _ = run_cli(["check", "--json"], cwd=clean_p / "acme", extra_env=cenv)
    rep_ok = json.loads(out_ok)
    check("clean book passes check (exit 0) and counts absent-key defaults",
          (rc_ok, rep_ok["ready"], rep_ok["defaults"]), (0, True, {"read": 1, "send": 1}))

    os.chmod(sbook, 0o644)
    rc_perm, out_perm, _ = run_cli(["check"], cwd=hm, extra_env=cenv)
    check("looser mode 0644 on scope book fails check without naming scope",
          (rc_perm, "acme" not in out_perm and "FAIL" in out_perm), (1, True))
    os.chmod(sbook, 0o600)

    (clean_p / "acme" / ".git" / "info" / "exclude").write_text("", encoding="utf-8")
    rc_ig, out_ig, _ = run_cli(["check"], cwd=clean_p / "acme", extra_env=cenv)
    check("unignored scope book fails check", (rc_ig, "git does not ignore" in out_ig), (1, True))
    (clean_p / "acme" / ".git" / "info" / "exclude").write_text("/.regatta/comms.json\n", encoding="utf-8")

    subprocess.run(["git", "-C", str(clean_p / "acme"), "add", "-f", ".regatta/comms.json"], check=True)
    rc_tr, out_tr, _ = run_cli(["check"], cwd=clean_p / "acme", extra_env=cenv)
    check("git-tracked scope book fails check", (rc_tr, "git tracks" in out_tr), (1, True))
    subprocess.run(["git", "-C", str(clean_p / "acme"), "rm", "--cached", "-q", ".regatta/comms.json"], check=True)

    sbook.unlink()
    sbook.symlink_to(clean_cfg / "comms" / "book.json")
    rc_ln_c, _, _ = run_cli(["check"], cwd=hm, extra_env=cenv)
    rc_ln_a, _, _ = run_cli(["accounts"], cwd=hm, extra_env=cenv)
    check("symlinked scope book fails check (1) and refuses accounts (2)", (rc_ln_c, rc_ln_a), (1, 2))

    # Lonely copy with no core: exits 2 naming regatta.
    lonely = T / "lonely" / "modules" / "comms"
    shutil.copytree(MOD / "bin", lonely / "bin")
    shutil.copytree(MOD / "lib", lonely / "lib")
    r_lonely = subprocess.run(
        [sys.executable, str(lonely / "bin" / "comms"), "check"],
        cwd=str(T),
        env={"PATH": os.environ.get("PATH", ""), "HOME": str(T / "nohome"),
             "REGATTA_CONFIG": str(T / "nocfg"), "CLAUDE_CONFIG_DIR": str(T / "nocl"),
             "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPYCACHEPREFIX": str(T / "pycache")},
        capture_output=True, text=True, timeout=10,
    )
    check("core missing exits 2 with clear message",
          (r_lonely.returncode, "the regatta core is missing" in r_lonely.stderr), (2, True))

    # An overlay marker with no keys: the core's import refuses, and comms says so in one line, exit 2.
    half = T / "halfcfg"
    (half / "regatta").mkdir(parents=True)
    (half / "regatta" / "overlay").write_text("1\n", encoding="utf-8")
    r_half = subprocess.run(
        [sys.executable, str(MOD / "bin" / "comms"), "accounts"],
        cwd=str(T),
        env={"PATH": os.environ.get("PATH", ""), "HOME": str(T / "nohome"),
             "REGATTA_CONFIG": str(half), "CLAUDE_CONFIG_DIR": str(T / "nocl"),
             "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPYCACHEPREFIX": str(T / "pycache")},
        capture_output=True, text=True, timeout=10,
    )
    check("an incomplete overlay config exits 2 in one line, no traceback",
          (r_half.returncode, "Traceback" in r_half.stderr, r_half.stderr.count("\n") <= 1), (2, False, True))

    _run_review_regressions(T, hm, cfg, projects, reg_data, torn_reg, book, open_caller, acme, commslib)

    # G4: zero addresses, phone numbers or private contact notes in any CLI stdout/stderr.
    joined = "\n".join(all_outputs)
    leaked_re = commslib.ADDRESS.findall(joined)
    leaked_lit = [x for x in (*fixture_addrs, PH, "an external customer") if x in joined]
    check("G4: zero addresses, phone numbers or notes in any verb output", (leaked_re, leaked_lit), ([], []))


def _run_review_regressions(
    T: Path,
    hm: Path,
    cfg: Path,
    projects: Path,
    reg_data: dict[str, Any],
    torn_reg: Path,
    book: dict[str, Any],
    open_caller: Any,
    acme: dict[str, Any],
    commslib: Any,
) -> None:
    import find_core  # noqa: E402

    bad_rig = commslib.compile_book(
        reg_data,
        {"v": 1, "accounts": [
            {"id": "listrig", "rig": ["gmail"], "scopes": ["public"]},
            {"id": "dictrig", "rig": {"k": "v"}, "scopes": ["public"]},
        ], "contacts": []},
        (),
    )
    check("non-string rig list/dict closes as unknown rig without TypeError",
          (str(commslib.decide(bad_rig, open_caller, "shape", "", "listrig")),
           str(commslib.decide(bad_rig, open_caller, "shape", "", "dictrig"))),
          ("an unknown rig", "an unknown rig"))

    raw_meta = commslib.compile_book(
        reg_data,
        {"v": 1, "accounts": [
            {"id": "shared-twin", "rig": "gmail", "address": em("t", "example.net"),
             "scopes": ["public"], "_twin": ""},
            {"id": "int-twin", "rig": "gmail", "address": em("it", "example.net"),
             "scopes": ["public"], "_twin": 10, "_over": 99},
        ], "contacts": [
            {"name": "Sam Elsewhere", "scopes": ["public"], "send": "auto",
             "handles": {"mail": em("sam", "employer.example")}, "_twin": None},
        ]},
        [("acme", acme)],
        home=hm, projects=projects,
    )
    check("raw _twin/_over keys stripped before twin subtraction",
          (str(commslib.decide(raw_meta, open_caller, "send", "shared-twin", "Sam Elsewhere")),
           str(commslib.decide(raw_meta, open_caller, "shape", "", "Sam Elsewhere")),
           any(a["id"] == "int-twin" for a in raw_meta["accounts"])),
          ("no such account", "closed: 1 entry a confidential scope overrides (check prints the count)", True))

    bad_cl = T / "bad-claude"
    (bad_cl / "plugins").mkdir(parents=True, exist_ok=True)
    prev_cl = os.environ.get("CLAUDE_CONFIG_DIR")
    try:
        os.environ["CLAUDE_CONFIG_DIR"] = str(bad_cl)
        for payload in ({"plugins": {"regatta@regatta": 123}},
                        {"plugins": {"regatta@regatta": [{"installPath": 123}, {"installPath": ""}]}},
                        [1, 2]):
            (bad_cl / "plugins" / "installed_plugins.json").write_text(json.dumps(payload), encoding="utf-8")
            cands = find_core.candidates()
            assert isinstance(cands, list) and cands
        check("find_core.candidates tolerates non-list rows and non-string installPath", True, True)
    finally:
        if prev_cl is None:
            os.environ.pop("CLAUDE_CONFIG_DIR", None)
        else:
            os.environ["CLAUDE_CONFIG_DIR"] = prev_cl

    check("caller_scope honours env CLAUDE_REPOS_JSON and REGATTA_CONFIG",
          (commslib.caller_scope(cwd=hm, sid=None, home=hm,
                                 env={"CLAUDE_REPOS_JSON": str(torn_reg), "HOME": str(hm)}).word,
           commslib.caller_scope(cwd=projects / "acme", sid=None, home=hm,
                                 env={"REGATTA_CONFIG": str(cfg), "HOME": str(hm)}).word),
          ("torn:", "conf:acme"))

    drep_facts = commslib.decide(book, open_caller, "reply", "me",
                                 facts={"from": em("sam", "example.com"), "authenticated": True}, sends_today=0)
    drep_auth = commslib.decide(book, open_caller, "reply", "me",
                                facts={"from": em("sam", "example.com"), "auth": "pass"}, sends_today=0)
    check("reply with omitted target reads facts['from'] and authenticated/auth",
          (str(drep_facts), drep_facts.handles, str(drep_auth)),
          ("send", (em("sam", "example.com"),), "send"))

    edge_cfg = T / "edge-cfg"
    (edge_cfg / "wharf").mkdir(parents=True, exist_ok=True)
    (edge_cfg / "comms").mkdir(parents=True, exist_ok=True)
    (edge_cfg / "regatta").mkdir(parents=True, exist_ok=True)
    (edge_cfg / "regatta" / "projects").write_text(str(projects) + "\n", encoding="utf-8")
    edge_reg = {"repos": {"venture": {}}, "scopes": {"plan-2026-11": {"repos": ["venture"]}}}
    (edge_cfg / "wharf" / "repos.json").write_text(json.dumps(edge_reg), encoding="utf-8")
    (edge_cfg / "comms" / "book.json").write_text(json.dumps({
        "v": 1,
        "accounts": [
            {"id": "acct-2026-11", "rig": "gmail", "address": em("a", "example.com"), "scopes": ["plan-2026-11"]},
            {"id": AT + "example.com", "rig": "gmail", "scopes": ["public"]},
        ],
        "contacts": [
            {"name": "Project 2026-11", "scopes": ["plan-2026-11"], "handles": {"imessage": "Project 2026-11"}},
            {"name": "Project 2026-11-28", "scopes": ["public"], "handles": {"imessage": "Project 2026-11-28"}},
            {"name": "Sam\n" + AT + "example.com", "scopes": ["public"], "handles": {"imessage": "Sam"}},
            {"name": "sam\t" + AT + "example.com", "scopes": ["public"], "handles": {"imessage": "Sam2"}},
            {"name": "Call " + PH, "scopes": ["public"], "handles": {"imessage": "Caller"}},
            {"name": "Phone Handle", "scopes": ["public"], "handles": {"whatsapp": "Call " + PH}},
        ],
    }), encoding="utf-8")
    eenv = {"REGATTA_CONFIG": str(edge_cfg), "CLAUDE_REPOS_JSON": str(edge_cfg / "wharf" / "repos.json")}
    rc_ec, out_ec, _ = run_cli(["check", "--json"], cwd=hm, extra_env=eenv)
    rc_ea, out_ea, _ = run_cli(["accounts", "--json"], cwd=hm, extra_env=eenv)
    rc_ek, out_ek, _ = run_cli(["contacts", "--json"], cwd=hm, extra_env=eenv)
    rc_em, out_em, _ = run_cli(["contacts", "--match", "2026-11", "--json"], cwd=hm, extra_env=eenv)
    jec, jea, jek, jem = json.loads(out_ec), json.loads(out_ea), json.loads(out_ek), json.loads(out_em)
    check("JSON outputs stay valid on @domain/newline/tab inputs and reject @/ctrl/phone contacts",
          (rc_ec, isinstance(jec, dict), rc_ea, jea, rc_ek, [r["name"] for r in jek], rc_em, [r["name"] for r in jem]),
          (1, True, 0, [{"id": "acct-2026-11", "rig": "gmail", "tier": "plan-2026-11", "read": "listed"}],
           0, ["Project 2026-11", "Project 2026-11-28"],
           0, ["Project 2026-11", "Project 2026-11-28"]))
    _run_round2_regressions(T, hm, cfg, projects, reg_data, torn_reg, book, open_caller, commslib)


def _run_round2_regressions(
    T: Path,
    hm: Path,
    cfg: Path,
    projects: Path,
    reg_data: dict[str, Any],
    torn_reg: Path,
    book: dict[str, Any],
    open_caller: Any,
    commslib: Any,
) -> None:
    # Scope containment: unregistered repos, plain folders, nested open repos and `*` globs are `mixed:`.
    pj2 = T / "pj2"
    init_repo(pj2 / "acme-core")
    init_repo(pj2 / "acme-unlisted")
    (pj2 / "acme-scratch").mkdir(parents=True, exist_ok=True)
    init_repo(pj2 / "corp" / "secret")
    init_repo(pj2 / "corp" / "secret" / "open-sub")
    init_repo(pj2 / "acme")
    init_repo(pj2 / "acme" / "open-sub")
    glob_reg = T / "glob-repos.json"
    glob_reg.write_text(json.dumps({
        "repos": {"acme-core": {}, "corp/secret": {}, "acme": {}},
        "scopes": {
            "acme_g": {"repos": ["acme-*"], "confidential": True},
            "corp": {"repos": ["corp/*"], "confidential": True},
            "acme": {"repos": ["acme"], "confidential": True},
        },
    }), encoding="utf-8")
    seal_reg = T / "seal-repos.json"
    seal_reg.write_text(json.dumps({
        "repos": {"acme": {}},
        "scopes": {"sealed": {"repos": ["*"], "confidential": True}},
    }), encoding="utf-8")
    check("unregistered, non-git, nested open and wildcard-outside folders resolve to mixed:",
          (commslib.caller_scope(cwd=pj2 / "acme-core", sid=None, reg_path=glob_reg, home=hm, projects_dir=pj2).word,
           commslib.caller_scope(cwd=pj2 / "acme-unlisted", sid=None, reg_path=glob_reg, home=hm, projects_dir=pj2).word,
           commslib.caller_scope(cwd=pj2 / "acme-scratch", sid=None, reg_path=glob_reg, home=hm, projects_dir=pj2).word,
           commslib.caller_scope(cwd=pj2 / "corp" / "secret" / "open-sub", sid=None,
                                 reg_path=glob_reg, home=hm, projects_dir=pj2).word,
           commslib.caller_scope(cwd=pj2 / "acme" / "open-sub", sid=None,
                                 reg_path=glob_reg, home=hm, projects_dir=pj2).word,
           commslib.caller_scope(cwd=hm, sid=None, reg_path=seal_reg, home=hm, projects_dir=pj2).word),
          ("conf:acme_g", "mixed:", "mixed:", "mixed:", "mixed:", "mixed:"))

    # A git that cannot answer (dubious ownership) in a nested open repo never reads as inside.
    real_git = shutil.which("git") or "/usr/bin/git"
    stub_dir = T / "failgit"
    stub_dir.mkdir(exist_ok=True)
    stub = stub_dir / "git"
    stub.write_text(
        "#!/bin/sh\n"
        'if [ "$1" = "-C" ]; then case "$2" in *open-sub*|*link-docs*) echo "fatal: detected dubious ownership" >&2; exit 128;; esac; fi\n'
        'exec "%s" "$@"\n' % real_git, encoding="utf-8")
    stub.chmod(0o755)
    init_repo(pj2 / "open-repo")
    (pj2 / "open-repo" / "docs").mkdir(parents=True, exist_ok=True)
    (pj2 / "acme" / "link-docs").symlink_to(pj2 / "open-repo" / "docs")
    old_path = os.environ.get("PATH", "")
    os.environ["PATH"] = str(stub_dir) + os.pathsep + old_path
    try:
        got_fail = (commslib.caller_scope(cwd=pj2 / "acme" / "open-sub", sid=None,
                                          reg_path=glob_reg, home=hm, projects_dir=pj2).word,
                    commslib.caller_scope(cwd=pj2 / "acme", sid=None,
                                          reg_path=glob_reg, home=hm, projects_dir=pj2).word,
                    commslib.caller_scope(cwd=pj2 / "acme" / "link-docs", sid=None,
                                          reg_path=glob_reg, home=hm, projects_dir=pj2).word)
    finally:
        os.environ["PATH"] = old_path
    check("a nested open repo, or a link out to one, whose git fails is mixed:; the confidential parent still conf:acme",
          got_fail, ("mixed:", "conf:acme", "mixed:"))

    # Symlinked registered checkouts work both via symlink path and after `os.chdir`.
    outside = T / "outside-phys"
    init_repo(outside / "acme-phys")
    init_repo(outside / "venture-phys")
    sym_pj = T / "sym-pj"
    sym_pj.mkdir(parents=True, exist_ok=True)
    (sym_pj / "acme").symlink_to(outside / "acme-phys")
    (sym_pj / "venture").symlink_to(outside / "venture-phys")
    sym_reg = T / "sym-repos.json"
    sym_reg.write_text(json.dumps({
        "repos": {"acme": {}, "venture": {}},
        "scopes": {
            "acme": {"repos": ["acme"], "confidential": True},
            "venture": {"repos": ["venture"]},
        },
    }), encoding="utf-8")
    old_cwd = os.getcwd()
    try:
        os.chdir(sym_pj / "acme")
        chdir_acme = commslib.caller_scope(sid=None, reg_path=sym_reg, home=hm, projects_dir=sym_pj).word
        os.chdir(sym_pj / "venture")
        chdir_vent = commslib.caller_scope(sid=None, reg_path=sym_reg, home=hm, projects_dir=sym_pj).word
    finally:
        os.chdir(old_cwd)
    check("symlinked checkouts resolve to conf:acme and open:venture before and after chdir",
          (commslib.caller_scope(cwd=sym_pj / "acme", sid=None, reg_path=sym_reg, home=hm, projects_dir=sym_pj).word,
           chdir_acme,
           commslib.caller_scope(cwd=sym_pj / "venture", sid=None, reg_path=sym_reg, home=hm, projects_dir=sym_pj).word,
           chdir_vent),
          ("conf:acme", "conf:acme", "open:venture", "open:venture"))

    # NUL byte in playbook, `.regatta` symlink / 0755 mode / hardlink, and single symlink finding line.
    cust_cfg = T / "cust-cfg"
    (cust_cfg / "wharf").mkdir(parents=True, exist_ok=True)
    (cust_cfg / "comms").mkdir(parents=True, exist_ok=True)
    (cust_cfg / "regatta").mkdir(parents=True, exist_ok=True)
    cust_pj = T / "cust-pj"
    init_repo(cust_pj / "acme", exclude="/.regatta/comms.json")
    (cust_cfg / "regatta" / "projects").write_text(str(cust_pj) + "\n", encoding="utf-8")
    (cust_cfg / "wharf" / "repos.json").write_text(json.dumps({
        "repos": {"acme": {}},
        "scopes": {"acme": {"repos": ["acme"], "confidential": True}},
    }), encoding="utf-8")
    (cust_cfg / "comms" / "book.json").write_text(json.dumps({"v": 1, "accounts": [], "contacts": []}), encoding="utf-8")
    cenv2 = {"REGATTA_CONFIG": str(cust_cfg), "CLAUDE_REPOS_JSON": str(cust_cfg / "wharf" / "repos.json")}

    nul_book = write_scope_book(cust_pj / "acme", {
        "v": 1, "scope": "acme",
        "accounts": [{"id": "acme-nul", "rig": "outlook", "address": em("n", "employer.example"),
                      "scopes": ["acme"], "playbook": "/srv/pb\u0000bad"}],
        "contacts": [],
    })
    rc_nc, out_nc, _ = run_cli(["check"], cwd=cust_pj / "acme", extra_env=cenv2)
    rc_na, out_na, _ = run_cli(["accounts", "--json"], cwd=cust_pj / "acme", extra_env=cenv2)
    check("NUL byte in playbook drops playbook with note and never crashes CLI",
          (rc_nc, "playbook is not an absolute path" in out_nc, rc_na, len(json.loads(out_na))),
          (1, True, 0, 1))

    os.chmod(cust_pj / "acme" / ".regatta", 0o755)
    rc_d755, out_d755, _ = run_cli(["check"], cwd=cust_pj / "acme", extra_env=cenv2)
    os.chmod(cust_pj / "acme" / ".regatta", 0o700)
    hard_other = T / "hard-comms.json"
    nul_book.write_text(json.dumps({"v": 1, "scope": "acme", "accounts": [], "contacts": []}), encoding="utf-8")
    os.chmod(nul_book, 0o600)
    os.link(nul_book, hard_other)
    rc_hl_c, _, _ = run_cli(["check"], cwd=cust_pj / "acme", extra_env=cenv2)
    rc_hl_a, _, _ = run_cli(["accounts"], cwd=cust_pj / "acme", extra_env=cenv2)
    hard_other.unlink()
    nul_book.unlink()
    nul_book.symlink_to(cust_cfg / "comms" / "book.json")
    rc_sl1, out_sl1, _ = run_cli(["check"], cwd=cust_pj / "acme", extra_env=cenv2)
    shutil.rmtree(cust_pj / "acme" / ".regatta")
    ext_reg = T / "ext-regatta"
    ext_reg.mkdir(mode=0o700)
    (ext_reg / "comms.json").write_text(json.dumps({"v": 1, "scope": "acme", "accounts": [], "contacts": []}), encoding="utf-8")
    os.chmod(ext_reg / "comms.json", 0o600)
    (cust_pj / "acme" / ".regatta").symlink_to(ext_reg)
    rc_dr_c, _, _ = run_cli(["check"], cwd=cust_pj / "acme", extra_env=cenv2)
    rc_dr_a, _, _ = run_cli(["accounts"], cwd=cust_pj / "acme", extra_env=cenv2)
    check(".regatta 0755, hardlink, single symlink line and symlinked .regatta dir enforced",
          (rc_d755, "0700" in out_d755, rc_hl_c, rc_hl_a,
           rc_sl1, out_sl1.count("is a link, not a plain file"), rc_dr_c, rc_dr_a),
          (1, True, 1, 2, 1, 1, 1, 2))

    # Strict boolean `authenticated`/`can_send`, `#N` reply target, empty `host`, `HAND` empty account, `sender_label`, `PHONE_IN_TEXT`, `check_report`.
    term_acme = commslib.Caller("conf:acme", attended=True, terminal=True, reg=reg_data)
    check("non-boolean authenticated/can_send draft, #1 reply uses facts, empty host and empty HAND account refused",
          (str(commslib.decide(book, open_caller, "reply", "me", {"from": em("sam", "example.com"), "authenticated": "false"})),
           str(commslib.decide(book, open_caller, "reply", "me", facts={"from": em("sam", "example.com"), "authenticated": "fail"})),
           str(commslib.decide(book, open_caller, "send", "me", "Sam Example", facts={"can_send": "false"})),
           str(commslib.decide(book, open_caller, "reply", "me", "#1", facts={"from": em("sam", "example.com"), "authenticated": True}, sends_today=0)),
           str(commslib.decide(book, open_caller, "watch", "me", facts={"host": ""})),
           str(commslib.decide(book, term_acme, "login", "acme-code", facts={"host": ""})),
           str(commslib.decide(book, term_acme, "login", "", facts={"host": "node-b"})),
           str(commslib.decide(book, term_acme, "client-set", "", facts={"host": "node-b"})),
           str(commslib.decide(book, term_acme, "logout", "", facts={"host": "node-b"}))),
          ("draft", "draft", "draft", "send",
           "refused: another host watches this account",
           "refused: this host is no berth of the account's scope",
           "no such account", "no such account", "no such account"))

    ph_paren = "1-(800)-" + "555-0199"
    check("sender_label strips domain control chars and PHONE_IN_TEXT scrubs parenthesised hyphenated phones",
          (commslib.sender_label("Alice", "alice" + AT + "evil\x1b[31m.example"),
           commslib.sender_label("Alice", "alice" + AT + "evil\r\ninject.example"),
           commslib.scrub_pii("Call " + ph_paren),
           commslib._bad_label_text("Call +" + ph_paren)),
          ("Alice (evil[31m.example)", "Alice (evil inject.example)", "Call …", True))

    tb = commslib.load_book(reg_path=torn_reg, home=hm)
    rep_torn = commslib.check_report(commslib.Caller("open:"), reg_path=torn_reg, config_dir=cfg, home=hm)
    rep_valid = commslib.check_report(commslib.Caller("open:"), reg_path=cfg / "wharf" / "repos.json", config_dir=cfg, home=hm)
    check("load_book torn keys populated and check_report(caller) honours reg_path",
          (tb["shared_present"], tb["scope_errors"], rep_torn["ready"],
           any("4 scopes (2 confidential)" in ln for ln in rep_valid["checks"])),
          (False, {}, False, True))


def _prepare_standalone_env(made: Path) -> None:
    for k in list(os.environ):
        if k.startswith(("REGATTA", "CLAUDE", "DISPATCH_")) or k == "AUTOFINISH_CALLER_UNATTENDED":
            os.environ.pop(k, None)
    os.environ["HOME"] = str(made / "hm")
    os.environ["REGATTA_CONFIG"] = str(made / "config")
    os.environ["REGATTA_STATE"] = str(made / "state")
    os.environ["PYTHONPYCACHEPREFIX"] = str(made / "pycache")
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    (made / "hm").mkdir()
    (made / "config").mkdir()
    (made / "state").mkdir()
    gitcfg = made / "gitconfig"
    gitcfg.write_text(
        "[user]\n\tname = CI\n\temail = " + em("ci", "example.invalid") + "\n[init]\n\tdefaultBranch = main\n",
        encoding="utf-8",
    )
    os.environ["GIT_CONFIG_GLOBAL"] = str(gitcfg)


def main() -> int:
    made: Path | None = None
    if len(sys.argv) >= 2:
        root = Path(sys.argv[1])
        own_config.own(root, "modules/comms/tests/check.sh")
        T = root.resolve()
    else:
        made = Path(tempfile.mkdtemp(prefix="comms-test-")).resolve()
        _prepare_standalone_env(made)
        own_config.own(made, "modules/comms/tests/check.sh")
        T = made
    try:
        run_suite(T)
    finally:
        if made is not None:
            shutil.rmtree(made, ignore_errors=True)
    print("%d passed, %d failed" % (passed, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
