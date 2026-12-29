#!/usr/bin/env python3
"""comms suite: real git checkouts, a registry and two confidential scopes' books under a scratch root."""
from __future__ import annotations

import csv
import datetime as dt
import fcntl
import json
import os
import pty
import select
import shutil
import subprocess
import time
import sys
import tempfile
import termios
import threading
from pathlib import Path
from collections.abc import Mapping, Sequence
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
    (43, 'open:', 'yes', 'send-draft', 'me', '#1', '', 'send'),
    (44, 'open:', 'no', 'send-draft', 'me', '#1', '', 'refused: unattended: the owner sends a draft, or says send in an attended session'),
    (45, 'open:', 'yes', 'send-draft', 'me', '#2', '', "refused: the draft's recipients or text changed since the rig made it"),
    (46, 'open:', 'yes', 'send-draft', 'me', '#9', '', 'no such draft'),
    (47, 'open:', 'yes', 'send-draft', 'me', '#3', '', 'no such draft'),
    (48, 'open:', 'yes', 'send-draft', 'me', '#6', '', "refused: a draft to someone the book does not hold is the mail app's to send"),
    (49, 'open:', 'yes', 'send-draft', 'me', '#7', '', "refused: the draft's recipients or text changed since the rig made it"),
    (50, 'open:', 'yes', 'send-draft', 'acme-code', '#3', '', 'no such account'),
    (51, 'conf:acme', 'yes', 'send-draft', 'acme-code', '#3', '', 'send'),
    (52, 'conf:acme', 'no', 'send-draft', 'acme-code', '#3', '', 'refused: unattended: the owner sends a draft, or says send in an attended session'),
    (53, 'conf:acme', 'yes', 'send-draft', 'me', '#1', '', 'read only'),
    (54, 'open:other', 'yes', 'send-draft', 'venture', '#4', '', 'send'),
    (55, 'conf:beta', 'yes', 'send-draft', 'beta-mail', '#5', '', 'refused: this account holds no send permission'),
    (56, 'mixed:', 'yes', 'send-draft', 'me', '#1', '', 'read only'),
    (57, 'mixed:', 'no', 'send', 'me', 'Sam Example', '', 'read only'),
    (58, 'mixed:', 'no', 'read', 'me', '', '', 'listed threads'),
    (59, 'mixed:', 'no', 'read', 'acme-code', '', '', 'no such account'),
    (60, 'mixed:', 'yes', 'contact-add', '', 'imessage:New Person', '', 'read only'),
    (61, 'torn:', 'no', 'send', 'me', 'Sam Example', '', 'refused: the registry does not read'),
    (62, 'torn:', 'no', 'read', 'me', '', '', 'refused: the registry does not read'),
    (63, 'torn:', 'yes', 'send-draft', 'me', '#1', '', 'refused: the registry does not read'),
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
    (100, 'open:', 'no', 'reply', 'me', 'hdr=g-pass', '', 'send'),
    (101, 'open:', 'no', 'reply', 'me', 'hdr=g-case', '', 'send'),
    (102, 'open:', 'no', 'reply', 'me', 'hdr=g-dmarc-fail', '', 'draft'),
    (103, 'open:', 'no', 'reply', 'me', 'hdr=g-none', '', 'draft'),
    (104, 'open:', 'no', 'reply', 'me', 'hdr=g-forged-below', '', 'draft'),
    (105, 'open:', 'no', 'reply', 'me', 'hdr=g-other-id', '', 'draft'),
    (106, 'open:', 'no', 'reply', 'me', 'hdr=g-id-suffix', '', 'draft'),
    (107, 'open:', 'no', 'reply', 'me', 'hdr=g-misaligned', '', 'draft'),
    (108, 'open:', 'no', 'reply', 'me', 'hdr=g-dkim-aligned', '', 'send'),
    (109, 'open:', 'no', 'reply', 'me', 'hdr=g-dkim-other', '', 'draft'),
    (110, 'open:', 'no', 'reply', 'me', 'hdr=g-comment-pass', '', 'draft'),
    (111, 'open:', 'no', 'reply', 'me', 'hdr=g-two-from', '', 'refused: the message has no single From address'),
    (112, 'open:', 'no', 'reply', 'me', 'hdr=g-from-twice', '', 'refused: the message has no single From address'),
    (113, 'open:', 'no', 'reply', 'me', 'hdr=g-replyto', '', 'send'),
    (114, 'conf:acme', 'no', 'reply', 'acme-code', 'hdr=o-pass', '', 'send'),
    (115, 'conf:acme', 'no', 'reply', 'acme-code', 'hdr=o-bestguess', '', 'send'),
    (116, 'conf:acme', 'no', 'reply', 'acme-code', 'hdr=o-fail', '', 'draft'),
    (117, 'conf:acme', 'no', 'reply', 'acme-code', 'hdr=o-with-id', '', 'draft'),
    (118, 'conf:acme', 'no', 'reply', 'acme-code', 'hdr=o-no-compauth', '', 'draft'),
    (119, 'conf:acme', 'no', 'reply', 'acme-code', 'hdr=o-softpass', '', 'draft'),
    (120, 'conf:acme', 'no', 'reply', 'acme-code', 'hdr=o-forged-below', '', 'draft'),
    (121, 'conf:acme', 'no', 'reply', 'acme-code', 'hdr=o-internal', '', 'send'),
    (122, 'conf:acme', 'no', 'reply', 'acme-code', 'hdr=o-internal-dmarc-none', '', 'send'),
    (123, 'conf:acme', 'no', 'reply', 'acme-code', 'hdr=o-internal-spoof', '', 'draft'),
    (124, 'conf:acme', 'no', 'reply', 'acme-code', 'hdr=o-internal-anonymous', '', 'draft'),
    (125, 'conf:acme', 'no', 'reply', 'acme-code', 'hdr=o-internal-twice', '', 'draft'),
    (126, 'conf:acme', 'no', 'reply', 'acme-code', 'hdr=o-internal-other-domain', '', 'draft'),
    (127, 'conf:acme', 'no', 'reply', 'acme-info', 'hdr=o-internal', '', 'draft'),
    (128, 'conf:beta', 'no', 'reply', 'beta-mail', 'hdr=o-internal-beta', '', 'draft'),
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
    (145, 'open:', 'yes', 'contact-add', '', 'mail:New Person', 'tty', 'adds confirm'),
    (146, 'open:', 'yes', 'contact-add', '', 'mail:New Person', '', 'refused: a terminal only: the owner types a mail handle'),
    (147, 'open:', 'yes', 'contact-add', '', 'imessage:New Person', '', 'adds confirm'),
    (148, 'open:', 'no', 'contact-add', '', 'imessage:New Person', '', 'refused: unattended: propose it'),
    (149, 'open:', 'no', 'contact-propose', '', 'mail:New Person', '', 'proposes: the owner accepts it at a terminal'),
    (150, 'open:', 'no', 'contact-accept', '', '', 'tty', 'refused: unattended'),
    (151, 'open:', 'yes', 'contact-accept', '', '', '', 'refused: a terminal only'),
    (152, 'open:', 'yes', 'contact-accept', '', '', 'tty', 'runs at the terminal'),
    (153, 'open:', 'yes', 'migrate-apply', '', '', '', 'refused: a terminal only'),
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
    (167, 'open:', 'no', 'contact-set', '', 'Jane Example', '', 'refused: unattended'),
    (168, 'open:', 'yes', 'contact-set', '', 'Jane Example', '', 'refused: a terminal only'),
    (169, 'open:', 'yes', 'contact-set', '', 'Jane Example', 'tty', 'runs at the terminal'),
    (170, 'conf:acme', 'no', 'shape', '', 'shared-twin', '', "an account id a confidential scope's book also holds: the scope's stands"),
    (171, 'open:', 'no', 'shape', '', 'shared-twin', '', 'closed: 1 entry a confidential scope overrides (check prints the count)'),
    (172, 'open:', 'no', 'reply', 'me', 'hdr=g-dmarc-fail-dkim-aligned', '', 'draft'),
    (173, 'open:', 'no', 'reply', 'me', 'hdr=g-comment-unbalanced', '', 'draft'),
    (174, 'open:', 'no', 'shape', '', 'Nobody Known', '', 'no such entry'),
    (175, 'open:', 'no', 'shape', '', 'Bad Id', '', 'an id off the pattern'),
    (176, 'open:', 'no', 'reply', 'me', 'hdr=g-quoted-local', '', 'draft'),
    (177, 'open:', 'no', 'reply', 'me', 'hdr=g-dkim-no-at', '', 'draft'),
    (178, 'conf:acme', 'no', 'reply', 'acme-code', 'hdr=o-internal-no-compauth', '', 'draft'),
    (179, 'open:', 'yes', 'send-draft', 'me', '#8', '', "refused: a draft to someone the book does not hold is the mail app's to send"),
    (180, 'open:', 'no', 'send', 'whatsapp', 'Sam Example', 'overcap', "refused: confirm on a messenger is the owner's yes in chat"),
    (181, 'open:', 'no', 'send', 'whatsapp', 'Sam Example', 'attach', "refused: confirm on a messenger is the owner's yes in chat"),
    (182, 'open:', 'yes', 'send', 'whatsapp', 'Sam Example', 'overcap', "send on the owner's word"),
    (183, 'open:', 'no', 'send', 'me', ';', '', 'refused: no recipient'),
    (184, 'conf:acme', 'yes', 'client-set', 'acme-code', '', 'tty offberth', "refused: this host is no berth of the account's scope"),
    (185, 'open:', 'no', 'contact-remove', '', 'Jane Example', '', 'refused: unattended'),
    (186, 'open:', 'yes', 'contact-remove', '', 'Jane Example', '', 'removes'),
    (187, 'open:', 'yes', 'contact-set', '', 'Sam Sample', 'tty', 'no such contact'),
    (188, 'mixed:', 'yes', 'contact-set', '', 'Jane Example', 'tty', 'read only'),
    (189, 'open:', 'no', 'migrate-apply', '', '', '', 'refused: unattended'),
    (190, 'open:', 'no', 'drafts', 'me', '', '', 'lists drafts'),
    (191, 'open:', 'no', 'frobnicate', 'me', '', '', 'refused: no such verb'),
)


def make_headers() -> dict[str, list[list[str]]]:
    ip_test = "192." + "0.2.1"
    ip_smtp = "192." + "0.2.7"
    ip_spoof = "198." + "51.100.9"
    return {
        "g-pass": [
            ["Received", "by 2002:a05:0:0:0:0:0:1 with SMTP id x1; Sat, 28 Nov 2026 10:00:00 -0800 (PST)"],
            ["Authentication-Results", "mx.google.com; dkim=pass header.i={AT}example.com header.s=k1 header.b=abc; spf=pass (google.com: domain of sam{AT}example.com designates " + ip_test + " as permitted sender) smtp.mailfrom=sam{AT}example.com; dmarc=pass (p=REJECT sp=REJECT dis=NONE) header.from=example.com"],
            ["From", "Sam Example <sam{AT}example.com>"],
        ],
        "g-case": [
            ["authentication-results", "MX.Google.com;\r\n  DMARC=PASS (p=NONE) header.from=Example.COM"],
            ["From", '"Example, Sam" <Sam{AT}Example.com>'],
        ],
        "g-dmarc-fail": [
            ["Authentication-Results", "mx.google.com; dkim=fail header.i={AT}example.com; spf=softfail smtp.mailfrom=bulk{AT}elsewhere.example; dmarc=fail (p=NONE) header.from=example.com"],
            ["From", "Sam Example <sam{AT}example.com>"],
        ],
        "g-none": [
            ["Received", "from mail.elsewhere.example by mx.google.com with ESMTPS id x2"],
            ["From", "Sam Example <sam{AT}example.com>"],
        ],
        "g-forged-below": [
            ["Authentication-Results", "mx.google.com; dkim=none; spf=fail smtp.mailfrom=x{AT}elsewhere.example; dmarc=fail (p=NONE) header.from=example.com"],
            ["Authentication-Results", "mx.google.com; dkim=pass header.i={AT}example.com; dmarc=pass (p=REJECT) header.from=example.com"],
            ["From", "Sam Example <sam{AT}example.com>"],
        ],
        "g-other-id": [
            ["Authentication-Results", "mail.elsewhere.example; dkim=pass header.i={AT}example.com; dmarc=pass header.from=example.com"],
            ["From", "Sam Example <sam{AT}example.com>"],
        ],
        "g-id-suffix": [
            ["Authentication-Results", "mx.google.com.elsewhere.example; dmarc=pass header.from=example.com"],
            ["From", "Sam Example <sam{AT}example.com>"],
        ],
        "g-misaligned": [
            ["Authentication-Results", "mx.google.com; dkim=pass header.i={AT}mailer.example; spf=pass smtp.mailfrom=bounce{AT}mailer.example; dmarc=pass (p=NONE) header.from=mailer.example"],
            ["From", "Sam Example <sam{AT}example.com>"],
        ],
        "g-dkim-aligned": [
            ["Authentication-Results", "mx.google.com; dkim=pass header.i={AT}example.com header.s=k1; spf=neutral smtp.mailfrom=sam{AT}example.com; dmarc=none header.from=example.com"],
            ["From", "Sam Example <sam{AT}example.com>"],
        ],
        "g-dkim-other": [
            ["Authentication-Results", "mx.google.com; dkim=pass header.i={AT}mailer.example header.s=k1; spf=pass smtp.mailfrom=bounce{AT}mailer.example"],
            ["From", "Sam Example <sam{AT}example.com>"],
        ],
        "g-two-from": [
            ["Authentication-Results", "mx.google.com; dkim=pass header.i={AT}example.com; dmarc=pass header.from=example.com"],
            ["From", "Sam Example <sam{AT}example.com>, Other <other{AT}elsewhere.example>"],
        ],
        "g-from-twice": [
            ["Authentication-Results", "mx.google.com; dkim=pass header.i={AT}example.com; dmarc=pass header.from=example.com"],
            ["From", "Sam Example <sam{AT}example.com>"],
            ["From", "Sam Example <sam{AT}example.com>"],
        ],
        "g-comment-unbalanced": [
            ["Authentication-Results", "mx.google.com; dmarc=pass header.from=example.com (an unclosed comment"],
            ["From", "Sam Example <sam{AT}example.com>"],
        ],
        "g-dmarc-fail-dkim-aligned": [
            ["Authentication-Results", "mx.google.com; dkim=pass header.i={AT}example.com header.s=k1; spf=fail smtp.mailfrom=sam{AT}example.com; dmarc=fail (p=REJECT) header.from=example.com"],
            ["From", "Sam Example <sam{AT}example.com>"],
        ],
        "g-quoted-local": [
            ["Authentication-Results", 'mx.google.com; spf=softfail smtp.mailfrom="a;dmarc=pass header.from=example.com z"{AT}evil.example'],
            ["From", "Sam Example <sam{AT}example.com>"],
        ],
        "g-dkim-no-at": [
            ["Authentication-Results", "mx.google.com; dkim=pass header.i=example.com header.s=k1; spf=neutral smtp.mailfrom=sam{AT}example.com"],
            ["From", "Sam Example <sam{AT}example.com>"],
        ],
        "o-internal-no-compauth": [
            ["Authentication-Results", "spf=fail smtp.mailfrom=employer.example; dkim=fail header.d=employer.example"],
            ["X-MS-Exchange-Organization-AuthAs", "Internal"],
            ["From", "Sam Sample <sam{AT}employer.example>"],
        ],
        "g-comment-pass": [
            ["Authentication-Results", "mx.google.com; dmarc=fail (dmarc=pass header.from=example.com) header.from=example.com"],
            ["From", "Sam Example <sam{AT}example.com>"],
        ],
        "g-replyto": [
            ["Authentication-Results", "mx.google.com; dkim=pass header.i={AT}example.com; dmarc=pass (p=REJECT) header.from=example.com"],
            ["From", "Sam Example <sam{AT}example.com>"],
            ["Reply-To", "collector{AT}elsewhere.example"],
        ],
        "o-pass": [
            ["Received", "from mail.partner.example (" + ip_smtp + ") by AB1CD2EF3456.mail.protection.outlook.example with Microsoft SMTP Server"],
            ["Authentication-Results", "spf=pass (sender IP is " + ip_smtp + ") smtp.mailfrom=partner.example; dkim=pass (signature was verified) header.d=partner.example;dmarc=pass action=none header.from=partner.example;compauth=pass reason=100"],
            ["From", "Pat Partner <pat{AT}partner.example>"],
        ],
        "o-bestguess": [
            ["Authentication-Results", "spf=pass (sender IP is " + ip_smtp + ") smtp.mailfrom=partner.example; dkim=none (message not signed) header.d=none;dmarc=bestguesspass action=none header.from=partner.example;compauth=pass reason=109"],
            ["From", "Pat Partner <pat{AT}partner.example>"],
        ],
        "o-fail": [
            ["Authentication-Results", "spf=fail (sender IP is " + ip_spoof + ") smtp.mailfrom=partner.example; dkim=none (message not signed) header.d=none;dmarc=fail action=oreject header.from=partner.example;compauth=fail reason=000"],
            ["From", "Pat Partner <pat{AT}partner.example>"],
        ],
        "o-with-id": [
            ["Authentication-Results", "mail.elsewhere.example; spf=pass smtp.mailfrom=partner.example; dmarc=pass action=none header.from=partner.example; compauth=pass reason=100"],
            ["From", "Pat Partner <pat{AT}partner.example>"],
        ],
        "o-no-compauth": [
            ["Authentication-Results", "spf=pass (sender IP is " + ip_smtp + ") smtp.mailfrom=partner.example; dmarc=pass action=none header.from=partner.example"],
            ["From", "Pat Partner <pat{AT}partner.example>"],
        ],
        "o-softpass": [
            ["Authentication-Results", "spf=none (sender IP is " + ip_smtp + ") smtp.mailfrom=partner.example; dkim=none (message not signed) header.d=none;dmarc=none action=none header.from=partner.example;compauth=softpass reason=202"],
            ["From", "Pat Partner <pat{AT}partner.example>"],
        ],
        "o-forged-below": [
            ["Authentication-Results", "spf=fail (sender IP is " + ip_spoof + ") smtp.mailfrom=partner.example; dkim=none (message not signed) header.d=none;dmarc=fail action=none header.from=partner.example;compauth=fail reason=001"],
            ["Authentication-Results", "spf=pass (sender IP is " + ip_smtp + ") smtp.mailfrom=partner.example; dmarc=pass action=none header.from=partner.example;compauth=pass reason=100"],
            ["From", "Pat Partner <pat{AT}partner.example>"],
        ],
        "o-internal": [
            ["X-MS-Exchange-Organization-AuthAs", "Internal"],
            ["From", "Sam Sample <sam{AT}employer.example>"],
        ],
        "o-internal-dmarc-none": [
            ["Authentication-Results", "dkim=none (message not signed) header.d=none;dmarc=none action=none header.from=employer.example;compauth=pass reason=115"],
            ["X-MS-Exchange-Organization-AuthAs", "Internal"],
            ["From", "Sam Sample <sam{AT}employer.example>"],
        ],
        "o-internal-spoof": [
            ["Authentication-Results", "spf=fail (sender IP is " + ip_spoof + ") smtp.mailfrom=employer.example; dkim=none (message not signed) header.d=none;dmarc=fail action=oreject header.from=employer.example;compauth=fail reason=601"],
            ["X-MS-Exchange-Organization-AuthAs", "Internal"],
            ["From", "Sam Sample <sam{AT}employer.example>"],
        ],
        "o-internal-anonymous": [
            ["X-MS-Exchange-Organization-AuthAs", "Anonymous"],
            ["From", "Sam Sample <sam{AT}employer.example>"],
        ],
        "o-internal-twice": [
            ["X-MS-Exchange-Organization-AuthAs", "Internal"],
            ["X-MS-Exchange-Organization-AuthAs", "Anonymous"],
            ["From", "Sam Sample <sam{AT}employer.example>"],
        ],
        "o-internal-other-domain": [
            ["X-MS-Exchange-Organization-AuthAs", "Internal"],
            ["From", "Pat Partner <pat{AT}partner.example>"],
        ],
        "o-internal-beta": [
            ["X-MS-Exchange-Organization-AuthAs", "Internal"],
            ["From", "Bea Colleague <bea{AT}beta.example>"],
        ],
    }


HEADERS_SPEC = make_headers()
HEADERS: dict[str, list[list[str]]] = {
    k: [[fmt(n), fmt(v)] for n, v in pairs]
    for k, pairs in HEADERS_SPEC.items()
}

SYNTHETIC_DRAFTS: tuple[dict[str, Any], ...] = (
    {"n": 1, "account": "me", "to": ["Jane Example"], "recipients_changed": False},
    {"n": 2, "account": "me", "to": ["Jane Example"], "recipients_changed": True},
    {"n": 3, "account": "acme-code", "to": ["Lee Client"], "recipients_changed": False},
    {"n": 4, "account": "venture", "to": ["Dana Sample"], "recipients_changed": False},
    {"n": 5, "account": "beta-mail", "to": ["Bea Client"], "recipients_changed": False},
    {"n": 6, "account": "me", "to": [], "unknown_sender": True, "recipients_changed": False},
    {"n": 7, "account": "me", "to": ["Jane Example"], "recipients_changed": False, "text_changed": True},
    {"n": 8, "account": "me", "to": ["Gone Person"], "recipients_changed": False},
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


def write_draft_ledgers(commslib: Any, book: Mapping[str, Any], drafts: Sequence[Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    """Write `drafts` as real ledger rows (their own numbers, hashed as a rig would) and return the facts
    a rig hands `send-draft` for each, keyed `<account>#<n>`: the mail app's draft as it stands now.
    `recipients_changed` and `text_changed` make the ledger's hash differ from what the app now holds."""
    hm, _cfg, st, _pj = commslib.comms_state.resolve_roots(book=book)
    by_id = {str(a["id"]): a for a in book["accounts"]}
    rows_by: dict[str, list[dict[str, Any]]] = {}
    facts: dict[str, dict[str, Any]] = {}
    for d in drafts:
        addrs = []
        for name in d.get("to") or ():
            c = next((c for c in book["contacts"] if c["name"] == name and "mail" in c["handles"]), None)
            addrs.append(c["handles"]["mail"] if c else em(str(name).split()[0].lower(), "gone.example"))
        text = "draft %d" % d["n"]
        led_addrs = addrs + [em("else", "other.example")] if d.get("recipients_changed") else addrs
        led_text = text + " before an edit" if d.get("text_changed") else text
        rows_by.setdefault(str(d["account"]), []).append({
            "v": 1, "n": d["n"], "account": str(d["account"]), "provider_id": "pd-%d" % d["n"], "thread_id": None,
            "created_at": commslib.comms_state.format_iso_utc(None),
            "recipients_hash": commslib.hash_recipients(led_addrs, (), (), state_dir=st, create=True, home=hm),
            "text_hash": commslib.hash_text(led_text, "", state_dir=st, create=True, home=hm),
            "to": [] if d.get("unknown_sender") else list(d.get("to") or ()),
            "unknown_sender": bool(d.get("unknown_sender")), "status": "waiting",
        })
        facts["%s#%d" % (d["account"], d["n"])] = {"to_addrs": addrs, "text": text}
    for aid, rows in rows_by.items():
        cdir = commslib.comms_state._account_comms_dir(by_id[aid], book=book, create=True)
        commslib.comms_state._write_drafts_rows(cdir, rows)
    return facts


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

    # Cross-check embedded rows against docs/comms-rigs-2026-11-28/policy/cases.csv and headers.json when present.
    csv_path = ROOT / "docs" / "comms-rigs-2026-11-28" / "policy" / "cases.csv"
    if csv_path.is_file():
        from_doc = [
            (i, r["caller"], r["attended"], r["verb"], r["account"], r["target"], r["flags"], r["expected"])
            for i, r in enumerate(csv.DictReader(csv_path.open(encoding="utf-8")), 2)
        ]
        ours = [
            (i, c, a, v, acc, fmt(t), fl, exp)
            for i, c, a, v, acc, t, fl, exp in CASES
        ]
        check("embedded S13 cases match all %d cases.csv rows word for word" % len(from_doc), ours, from_doc)
    hdr_path = ROOT / "docs" / "comms-rigs-2026-11-28" / "policy" / "headers.json"
    if hdr_path.is_file():
        doc_hdrs = {k: v for k, v in json.loads(hdr_path.read_text(encoding="utf-8")).items() if not k.startswith("_")}
        check("embedded 33 header fixtures match headers.json word for word", HEADERS, doc_hdrs)

    # Verify the book loader's closed shapes and live counts against book-example.json's `_closed`.
    book = commslib.load_book()
    book["state"]["send_permission"] = {"me": True, "venture": True, "acme-code": True, "beta-mail": False,
                                         "capless": True, "acme-info": True}
    # The ledgers get a state dir of their own: the suite's other books walk the shared one.
    draft_state = T / "draft-state"
    draft_state.mkdir(mode=0o700)
    book["_paths"] = dict(book["_paths"], state=draft_state)
    draft_facts = write_draft_ledgers(commslib, book, SYNTHETIC_DRAFTS)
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

    # Run all 190 cases through real caller_scope + load_book + decide.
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
        facts_in: Any = flags_set
        if verb == "send-draft":
            facts_in = {"flags": flags_set,
                        **draft_facts.get(acct_id + fmt(raw_target), {"to_addrs": [], "text": ""})}
        got = commslib.decide(cur_book, caller, verb, acct_id, fmt(raw_target), facts_in,
                              sends_today=0, headers=HEADERS)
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
    mem_book = commslib.compile_book(
        reg_data,
        {"v": 1, "accounts": [{"id": "me", "rig": "gmail", "address": em("me", "example.com"),
                               "scopes": ["public"], "read": "listed", "cap": 20}],
         "contacts": [{"name": "Sam Example", "scopes": ["public"], "send": "auto",
                       "handles": {"mail": em("sam", "example.com")}}]},
        [], home=hm, projects=projects,
    )
    dnone = commslib.decide(mem_book, open_caller, "send", "me", ["Sam Example"], facts={"can_send": True})
    check("a send with no sends_today handed in or on disk drafts", str(dnone), "draft")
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
    fold_book["send_permission"] = {"me": True}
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
          ["a name two contacts share; a name two contacts share"] * 2)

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
    # admin_yes on a group (discord-rig S8): a date reads; a value present that does not read closes the
    # entry; on a person it is dropped with a note.
    yes_book = commslib.compile_book(reg_data, {"v": 1, "accounts": [], "contacts": [
        {"name": "Yes Chan", "kind": "group", "scopes": ["public"], "admin_yes": "2026-12-10",
         "handles": {"discord": "group:0123456789ab"}},
        {"name": "Words Yes", "kind": "group", "scopes": ["public"], "admin_yes": "last tuesday",
         "handles": {"discord": "group:0123456789ac"}},
        {"name": "Feb Yes", "kind": "group", "scopes": ["public"], "admin_yes": "2026-02-30",
         "handles": {"discord": "group:0123456789ad"}},
        {"name": "Num Yes", "kind": "group", "scopes": ["public"], "admin_yes": 20261210,
         "handles": {"discord": "group:0123456789ae"}},
        {"name": "Empty Yes", "kind": "group", "scopes": ["public"], "admin_yes": "",
         "handles": {"discord": "group:0123456789af"}},
        {"name": "Person Yes", "scopes": ["public"], "admin_yes": "2026-12-10",
         "handles": {"discord": "Person Yes"}},
    ]}, [], home=hm, projects=projects)
    check("admin_yes: a date keeps the group, any other value closes it",
          [str(commslib.decide(yes_book, open_caller, "shape", "", n))
           for n in ("Yes Chan", "Words Yes", "Feb Yes", "Num Yes", "Empty Yes")],
          ["ok"] + ["an admin_yes that is no date"] * 4)
    check("admin_yes: only the dated group stays live, with its date",
          [(c["name"], c.get("admin_yes")) for c in yes_book["contacts"] if c.get("kind") == "group"],
          [("Yes Chan", "2026-12-10")])
    person_yes = next(c for c in yes_book["contacts"] if c["name"] == "Person Yes")
    check("admin_yes on a person is dropped with a note",
          (str(commslib.decide(yes_book, open_caller, "shape", "", "Person Yes")), "admin_yes" in person_yes),
          ("admin_yes on a person: dropped", False))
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
    _run_sender_and_mutate_tests(commslib, T, reg_data, shared, acme, beta, draft_facts)
    _run_s3_hardening_tests(commslib, T, hm, cfg, projects, reg_data, reg_file, run_cli)
    _run_s13_custody_and_ledgers(commslib, T, hm, run_cli)
    _run_self_cases(commslib, reg_data)
    _run_hidden_mail_cases(commslib, reg_data)
    _run_signature_cases(commslib, T)
    _run_book_file_cases(T, hm)

    # G4: zero @, addresses, phone numbers or private contact notes in any non-accept CLI stdout/stderr.
    joined = "\n".join(all_outputs)
    folded_joined = commslib._fold(joined)
    leaked_at = ["@" in joined, "@" in folded_joined, "\uff20" in joined, "\ufe6b" in joined]
    leaked_re = commslib.ADDRESS.findall(joined) + commslib.ADDRESS.findall(folded_joined)
    leaked_lit = [x for x in (*fixture_addrs, PH, "an external customer") if x in joined]
    check("G4: zero @, addresses, phone numbers or notes in any verb output",
          (leaked_at, leaked_re, leaked_lit), ([False, False, False, False], [], []))


def _run_self_cases(lib: Any, reg: dict[str, Any]) -> None:
    # No contact or provider identifier belongs in a self notice's decision.
    rows = (
        ("open", (), True, "dm", 0, "send"),
        ("open", (), False, "dm", 1, "send"),
        ("open", (), False, "dm", 2, "refused: confirm on a messenger is the owner's yes in chat"),
        ("open", (), True, "dm", 2, "send on the owner's word"),
        ("conf", ("acme",), False, "dm", 0, "read only"),
        ("conf", ("acme",), False, "own-dm", 0, "send"),
        ("mixed", ("acme",), False, "dm", 0, "read only"),
        ("torn", (), False, "dm", 0, "refused: the registry does not read"),
    )
    for rig in ("discord", "telegram", "imessage", "whatsapp"):
        shared = {"v": 1, "accounts": [{"id": "dm", "rig": rig, "scopes": ["public"], "cap": 2}],
                  "contacts": []}
        scoped = {"v": 1, "scope": "acme", "accounts": [
            {"id": "own-dm", "rig": rig, "scopes": ["acme"], "cap": 2}], "contacts": []}
        book = lib.compile_book(reg, shared, [("acme", scoped)])
        for i, (kind, scopes, attended, account, count, want) in enumerate(rows, 1):
            caller = lib.Caller(kind, scopes=scopes, attended=attended)
            got = lib.decide(book, caller, "send", account, "self", sends_today=count)
            check("%s self spec row %d: verdict and no recipients or handles" % (rig, i),
                  (str(got), got.recipients, got.handles), (want, (), ()))
        caller = lib.Caller("open", attended=False)
        book["state"] = {"send_permission": {}}
        check("%s self stays send with no can_send entry (future contact draft default exempt)" % rig,
              lib.decide(book, caller, "send", "dm", "self", sends_today=0), "send")
        for facts in ({}, {"can_send": False}, {"can_send": "true"}, {"flags": "nosend"}, {"attached": True}):
            # Missing permission permits self; explicit denial and attachments still need the owner's word.
            want = "send" if not facts else "refused: confirm on a messenger is the owner's yes in chat"
            got = lib.decide(book, caller, "send", "dm", "self", facts=facts, sends_today=0)
            check("%s self permission shape %r" % (rig, facts), str(got), want)
        check("%s self with unknown daily count refuses unattended" % rig,
              str(lib.decide(book, caller, "send", "dm", "self")),
              "refused: confirm on a messenger is the owner's yes in chat")
        book["state"]["send_permission"] = {"dm": False}
        check("%s explicit book send denial still applies to self" % rig,
              str(lib.decide(book, caller, "send", "dm", "self", sends_today=0)),
              "refused: confirm on a messenger is the owner's yes in chat")
    mail = lib.compile_book(reg, {"v": 1, "accounts": [
        {"id": "mail", "rig": "gmail", "address": em("me", "example.invalid"), "scopes": ["public"]}],
        "contacts": []}, [])
    check("mail self still resolves as an ordinary contact name",
          str(lib.decide(mail, lib.Caller("open"), "send", "mail", "self", sends_today=0)), "no such contact")


def _run_hidden_mail_cases(lib: Any, reg: dict[str, Any]) -> None:
    """Which mail is another scope's, on every caller: the rigs' suites hold what each verb then shows."""
    me, held, other = em("me", "example.invalid"), em("counsel", "firm.invalid"), em("sam", "example.invalid")
    scoped = {"v": 1, "scope": "acme", "accounts": [], "contacts": [
        {"name": "Counsel", "scopes": ["acme"], "handles": {"mail": held, "whatsapp": "Counsel Chat"}},
        {"name": "Me", "scopes": ["acme"], "handles": {"mail": me}},
        {"name": "Dot", "scopes": ["acme"], "handles": {"mail": em("john.", "docomo.invalid")}},
        {"name": "Umlaut", "scopes": ["acme"], "handles": {"mail": em("rat", "m\u00fcnchen.invalid")}},
        {"name": "Sharp", "scopes": ["acme"], "handles": {"mail": em("anna", "stra\u00dfe.invalid")}},
        {"name": "Spaced", "scopes": ["acme"], "handles": {"mail": "spaced %s firm.invalid" % AT}},
        {"name": "Garbled", "scopes": ["acme"], "handles": {"mail": "a;b"}},
        {"name": "Pasted", "scopes": ["acme"], "handles": {"mail": em("pasted", "firm.invalid\u200b")}},
        {"name": "Wrapped", "scopes": ["acme"], "handles": {"mail": "\u202a" + em("wrapped", "firm.invalid\u202c")}},
        {"name": "Accent", "scopes": ["acme"], "handles": {"mail": em("jose\u0301", "firm.invalid")}},
        {"name": "Wide", "scopes": ["acme"], "handles": {"mail": "wide\uff20firm.invalid"}},
        {"name": "Greek", "scopes": ["acme"], "handles": {"mail": em("a", "\u039f\u0394\u039f\u03a3.invalid")}},
        {"name": "Final", "scopes": ["acme"], "handles": {"mail": em("f", "\u03bf\u03b4\u03bf\u03c2.invalid")}},
        {"name": "Closed", "scopes": ["public"], "handles": {"mail": em("closed", "firm.invalid")}}]}
    acct = {"id": "mail", "rig": "gmail", "address": me, "scopes": ["public"]}
    second = {"id": "second", "rig": "gmail", "address": em("second", "example.invalid"), "scopes": ["public"]}
    # Three accounts the loader closes, each by another road: a mistyped rig, no scopes, an id the scope's book also holds.
    shut = [{**second, "id": "typo", "rig": "gmial", "address": em("typo", "example.invalid")},
            {"id": "bare", "rig": "gmail", "address": em("bare", "example.invalid")},
            {**second, "id": "twin", "address": em("twin", "example.invalid")}]
    scoped["accounts"] = [{**second, "id": "twin", "address": em("desk", "firm.invalid"), "scopes": ["acme"]}]
    book = lib.compile_book(reg, {"v": 1, "accounts": [acct, second, *shut], "contacts": []}, [("acme", scoped)])
    check("the three accounts are closed", sorted(a["id"] for a in book["accounts"]), ["mail", "second", "twin"])
    check("and the twin left is the scope's", [a["_file"] for a in book["accounts"] if a["id"] == "twin"], ["acme"])
    out, inside = lib.Caller("open"), lib.Caller("conf", scopes=("acme",))
    check("a scope's handles are foreign outside it, by channel", lib.foreign_handles(book, out, "whatsapp"), ["Counsel Chat"])
    check("and none inside it", lib.foreign_handles(book, inside, "mail"), [])
    at = held.index("firm") - 1
    rows = (
        ("its contact wrote it", ["C <%s>" % held.upper()], [me], False, True),
        ("a closed contact of it wrote it", [em("closed", "firm.invalid")], [me], False, True),
        ("a second From box", ["%s, %s" % (other, held)], [me], False, True),
        ("a comment inside the address", [held[:at] + "(x)" + held[at:]], [me], False, True),
        ("a From no parser reads", ["Counsel, Outside <%s> <" % held], [me], False, True),
        ("a name nested past the parser", ["(" * 5000 + " <%s>" % held], [me], False, True),
        ("a quoted local part", ['C <"counsel"%s>' % held[at:]], [me], False, True),
        ("a local part that must be quoted", ['J <"john."%s>' % em("", "docomo.invalid")], [me], False, True),
        ("its domain in ASCII form", ["R <%s>" % em("rat", "xn--mnchen-3ya.invalid")], [me], False, True),
        ("a sharp s in ASCII form", ["A <%s>" % em("anna", "xn--strae-oqa.invalid")], [me], False, True),
        ("a sharp s in capitals", ["A <%s>" % em("anna", "STRA\u1e9eE.invalid")], [me], False, True),
        ("the domain that spells it ss", ["A <%s>" % em("anna", "strasse.invalid")], [me], False, False),
        ("a handle typed with spaces wrote it", ["S <%s>" % em("spaced", "firm.invalid")], [me], False, True),
        ("a handle pasted with an unseen mark", ["P <%s>" % em("pasted", "firm.invalid")], [me], False, True),
        ("a handle an address card wrapped in marks", ["W <%s>" % em("wrapped", "firm.invalid")], [me], False, True),
        ("a handle whose accent is a mark of its own", ["J <%s>" % em("jos\u00e9", "firm.invalid")], [me], False, True),
        ("a handle typed with a full-width at sign", ["W <%s>" % em("wide", "firm.invalid")], [me], False, True),
        ("a domain in full-width letters", ["C <%s>" % em("counsel", "\uff46\uff49\uff52\uff4d.invalid")], [me], False, True),
        ("a Greek domain typed in capitals", ["G <%s>" % em("a", "xn--pxavbq.invalid")], [me], False, True),
        ("a final sigma typed as one", ["G <%s>" % em("f", "xn--pxavbm.invalid")], [me], False, True),
        ("a lone at sign in another's name", ['"Sam %s Acme" <%s>' % (AT, other)], [me], False, False),
        ("the owner wrote to it from another account", [second["address"]], [held, me], False, True),
        *(("the owner wrote to it from the closed account %s" % a["id"], [a["address"]], [held, me], False, True) for a in shut),
        ("the owner wrote to it", [me], ["%s, %s" % (other, held)], True, True),
        ("his copy that is not filed as sent", [me], [held], False, True),
        ("his alias wrote to it", [em("alias", "example.invalid")], [held], True, True),
        ("another person wrote to it", [other], [me, held], False, False),
        ("the owner wrote to another", [me], [other], True, False),
        ("an address that only holds it", ["x" + held, held + ".example"], [me], False, False),
        ("nobody", [], [], False, False),
    )
    for name, wrote, to, sent, want in rows:
        for who, caller, hides in (("outside", out, want), ("inside", inside, False),
                                   ("spanning scopes", lib.Caller("mixed", scopes=("acme",)), want)):
            check("hidden mail, %s: %s" % (who, name),
                  lib.mail_hidden(book, caller, acct, wrote=wrote, to=to, sent=sent), hides)


def _run_signature_cases(lib: Any, T: Path) -> None:
    """The robot's signature: signed by default, idempotent, unsigned for household and by the owner's config."""
    sig = "🤖 sent by an agent"
    handle_sig = "🤖 @acct-robot"
    cfg = T / "signature-config"
    (cfg / "comms").mkdir(parents=True)
    (cfg / "wharf").mkdir(parents=True)
    kw = {"config_dir": cfg}
    check("sig: no private defaults in code", (lib.DEFAULT_SIGNATURE, lib.DEFAULT_UNSIGNED_SCOPES, lib.KNOWN_SIGNOFFS),
          (sig, (), ()))
    check("sig: the default signature", lib.signature(None, **kw), sig)
    check("sig: signed by default, a blank line then the signature", lib.sign("hello", None, **kw), "hello\n\n" + sig)
    check("sig: trailing whitespace is cut before the blank line", lib.sign("hello \n\n", "venture", **kw),
          "hello\n\n" + sig)
    again = lib.sign("hello", "venture", **kw)
    check("sig: idempotent", lib.sign(again, "venture", **kw), again)
    check("sig: a text already ending in it is left alone", lib.sign("a\n\n" + sig + "\n", None, **kw),
          "a\n\n" + sig + "\n")
    check("sig: an empty text stays empty", lib.sign("", None, **kw), "")
    # household without comms/signature-unsigned: a registry scope holding the `household` repo is unsigned
    # (an umbrella `*` glob never makes every repo household)
    reg_house = {
        "repos": {"hearth": {}, "household": {}, "venture": {}},
        "scopes": {
            "hearth": {"confidential": False, "repos": ["hearth", "household"]},
            "venture": {"confidential": False, "repos": ["venture"]},
            "all-open": {"confidential": False, "repos": ["*"]},
        },
    }
    (cfg / "wharf" / "repos.json").write_text(json.dumps(reg_house), encoding="utf-8")
    check("sig: registry scope holding household is unsigned by default", lib.unsigned_scopes(**kw),
          frozenset({"hearth"}))
    check("sig: household by scope name is unsigned", lib.sign("bins", "hearth", **kw), "bins")
    check("sig: household folds case", lib.sign("bins", "Hearth", **kw), "bins")
    check("sig: household by Caller is unsigned", lib.sign("bins", lib.Caller("open:hearth", reg=reg_house), **kw),
          "bins")
    check("sig: household by Caller.reg without repos.json on disk is unsigned",
          lib.sign("bins", lib.Caller("open:fam", scopes=("fam",),
                                      reg={"repos": {}, "scopes": {"fam": {"repos": ["household"]}}}), **kw), "bins")
    check("sig: Caller.reg snapshot wins over ambient repos.json on disk",
          lib.sign("bins", lib.Caller("open:hearth", scopes=("hearth",),
                                      reg={"repos": {}, "scopes": {"hearth": {"repos": ["hearth"]}}}), **kw),
          "bins\n\n" + sig)
    check("sig: household by the account's scopes is unsigned",
          lib.sign("bins", (lib.Caller("open:"), {"id": "x", "scopes": ["hearth"]}), **kw), "bins")
    check("sig: household by the Decision's account is unsigned",
          lib.sign("bins", lib.Decision("send", account={"scopes": ["hearth"]}), **kw), "bins")
    check("sig: one household scope among several stays unsigned",
          lib.sign("bins", lib.Caller("open:venture,hearth", scopes=("venture", "hearth")), **kw), "bins")
    check("sig: an umbrella glob scope in repos.json still signs", lib.sign("hi", "all-open", **kw), "hi\n\n" + sig)
    check("sig: another scope signs", lib.sign("hi", lib.Caller("open:venture", scopes=("venture",)), **kw),
          "hi\n\n" + sig)
    check("sig: a public account signs", lib.sign("hi", {"scopes": ["public"]}, **kw), "hi\n\n" + sig)
    check("sig: a confidential or torn caller signs",
          (lib.sign("hi", lib.Caller("conf:acme", scopes=("acme",)), **kw), lib.sign("hi", lib.Caller("torn:"), **kw)),
          ("hi\n\n" + sig,) * 2)
    # another system's fixed sign-off is left alone via comms/signoffs: both one-line and bootstrap's one-word-per-line
    (cfg / "comms" / "signoffs").write_text("🎵\nbot-loop\n·\nAI\n|\nbot-loop\n·\nAI\n", encoding="utf-8")
    pr = "answer\n\n🎵 bot-loop · AI"
    check("sig: comms/signoffs survives bootstrap's one-word-per-line split", lib.sign(pr, None, **kw), pr)
    check("sig: second |-separated sign-off matches too", lib.sign("x bot-loop · AI", None, **kw), "x bot-loop · AI")
    check("sig: a sign-off elsewhere in the text does not stop it",
          lib.sign("🎵 bot-loop · AI said hi", None, **kw), "🎵 bot-loop · AI said hi\n\n" + sig)
    (cfg / "comms" / "signoffs").write_text("--\nBot\nBert\n", encoding="utf-8")
    check("sig: a single multi-word sign-off split one word per line joins whole",
          (lib.sign("hi\n-- Bot Bert", None, **kw), lib.sign("hi Bert", None, **kw)),
          ("hi\n-- Bot Bert", "hi Bert\n\n" + sig))
    (cfg / "comms" / "signoffs").write_text("-- Bot Bert\n-- Second Bot\n", encoding="utf-8")
    check("sig: hand-written multi-word sign-offs one per line both match",
          (lib.sign("hi\n-- Bot Bert", None, **kw), lib.sign("hi\n-- Second Bot", None, **kw)),
          ("hi\n-- Bot Bert", "hi\n-- Second Bot"))
    (cfg / "comms" / "signoffs").unlink()
    # configured handle signature (single-line and bootstrap's one-word-per-line) and mentions=False
    (cfg / "comms" / "signature").write_text("🤖\n@acct-robot\n", encoding="utf-8")
    check("sig: comms/signature joins lines written one word per line", lib.sign("hi", None, **kw),
          "hi\n\n" + handle_sig)
    check("sig: mentions=False drops the @", lib.sign("hi", None, mentions=False, **kw), "hi\n\n🤖 acct-robot")
    check("sig: mentions=False is idempotent",
          lib.sign("hi\n\n🤖 acct-robot", None, mentions=False, **kw), "hi\n\n🤖 acct-robot")
    check("sig: mentions=False rewrites an existing @-handle signature without double-signing",
          lib.sign("hi\n\n🤖 @acct-robot", None, mentions=False, **kw), "hi\n\n🤖 acct-robot")
    (cfg / "comms" / "signature").write_text("-- sent by a robot\n", encoding="utf-8")
    check("sig: comms/signature sets a single-line signature", lib.sign("hi", None, **kw), "hi\n\n-- sent by a robot")
    (cfg / "comms" / "signature").write_text("", encoding="utf-8")
    check("sig: an empty comms/signature turns it off", lib.sign("hi", None, **kw), "hi")
    (cfg / "comms" / "signature").write_text("bad\n\x07\nline\n", encoding="utf-8")
    check("sig: a signature with a control character falls back", lib.signature(None, **kw), sig)
    (cfg / "comms" / "signature").write_text("🧑‍💻\n@@acct-robot\n", encoding="utf-8")
    check("sig: ZWJ emoji kept and repeated/fullwidth @ dropped when mentions=False",
          (lib.sign("hi", None, **kw), lib.sign("hi", None, mentions=False, **kw)),
          ("hi\n\n🧑‍💻 @@acct-robot", "hi\n\n🧑‍💻 acct-robot"))
    (cfg / "comms" / "signature").write_text("sent by bot@relay\n", encoding="utf-8")
    check("sig: mentions=False keeps an @ inside a word (an e-mail address)",
          lib.sign("hi", None, mentions=False, **kw), "hi\n\nsent by bot@relay")
    (cfg / "comms" / "signature").unlink()
    # a torn caller never borrows the registry's default exemption through an account scope
    check("sig: a torn caller paired with an account still signs",
          lib.sign("hi", (lib.Caller("torn:"), {"scopes": ["hearth"]}), **kw), "hi\n\n" + sig)
    # comms/signature-unsigned overrides the registry's default (an empty, non-plain or broken file leaves no scope exempt)
    sig_fifo = T / "sig-fifo"
    os.mkfifo(sig_fifo)
    (cfg / "comms" / "signature-unsigned").symlink_to(sig_fifo)
    check("sig: a FIFO comms/signature-unsigned never blocks and fails toward signing",
          lib.sign("a", "hearth", **kw), "a\n\n" + sig)
    (cfg / "comms" / "signature-unsigned").unlink()
    dangling_cfg = T / "dangling-sig-cfg"
    (dangling_cfg / "wharf").mkdir(parents=True)
    (dangling_cfg / "wharf" / "repos.json").write_text(json.dumps(reg_house), encoding="utf-8")
    (dangling_cfg / "comms").symlink_to(T / "missing-comms-dir")
    check("sig: a dangling <config>/comms folder link fails toward signing",
          lib.sign("a", "hearth", config_dir=dangling_cfg), "a\n\n" + sig)
    (cfg / "comms" / "signature-unsigned").symlink_to(cfg / "comms" / "missing-target")
    check("sig: a dangling comms/signature-unsigned fails toward signing",
          lib.sign("a", "hearth", **kw), "a\n\n" + sig)
    (cfg / "comms" / "signature-unsigned").unlink()
    (cfg / "comms" / "signature-unsigned").write_bytes(b"\xff\xfe")
    check("sig: a non-UTF-8 comms/signature-unsigned fails toward signing",
          lib.sign("a", "hearth", **kw), "a\n\n" + sig)
    (cfg / "comms" / "signature-unsigned").write_text("", encoding="utf-8")
    check("sig: an empty comms/signature-unsigned leaves no scope exempt",
          lib.sign("a", "hearth", **kw), "a\n\n" + sig)
    (cfg / "comms" / "signature-unsigned").write_text("house\nfamily\n", encoding="utf-8")
    check("sig: comms/signature-unsigned names the household scopes",
          (lib.sign("a", "house", **kw), lib.sign("a", "hearth", **kw)), ("a", "a\n\n" + sig))
    check("sig: the environment's config dir is read too",
          lib.sign("a", "house", env={"REGATTA_CONFIG": str(cfg)}), "a")
    check("sig: a torn caller paired with a listed account scope still signs with comms/signature-unsigned",
          lib.sign("a", (lib.Caller("torn:"), {"scopes": ["house"]}), **kw), "a\n\n" + sig)
    (cfg / "comms" / "signature-unsigned").unlink()
    other_reg = T / "other-repos.json"
    other_reg.write_text(json.dumps({"repos": {}, "scopes": {}}), encoding="utf-8")
    old_env_reg = os.environ.get("CLAUDE_REPOS_JSON")
    os.environ["CLAUDE_REPOS_JSON"] = str(other_reg)
    try:
        check("sig: an explicit env without CLAUDE_REPOS_JSON ignores os.environ's",
              lib.sign("a", "hearth", env={"REGATTA_CONFIG": str(cfg)}), "a")
    finally:
        if old_env_reg is None:
            os.environ.pop("CLAUDE_REPOS_JSON", None)
        else:
            os.environ["CLAUDE_REPOS_JSON"] = old_env_reg


def _run_book_file_cases(T: Path, hm: Path) -> None:
    cfg = T / "discord-book-config"
    path = cfg / "comms/book.json"
    path.parent.mkdir(parents=True)
    data = {"v": 1, "accounts": [{"id": "dm", "rig": "discord", "scopes": ["public"]}], "contacts": []}
    regular = T / "regular-book.json"
    regular.write_text(json.dumps(data), encoding="utf-8")
    fifo = T / "book-fifo"
    os.mkfifo(fifo)
    directory = T / "book-directory"
    directory.mkdir()
    env = {"REGATTA_CONFIG": str(cfg), "CLAUDE_REPOS_JSON": str(T / "absent-registry")}
    path.symlink_to(regular)
    rc, out, _ = run_cli(["accounts", "--rig", "discord", "--json"], hm, env)
    check("CLI accepts --rig discord and shared link to a regular book",
          (rc, json.loads(out)), (0, [{"id": "dm", "rig": "discord", "tier": "public", "read": "listed"}]))
    path.unlink()
    for kind in ("directory", "fifo", "link-directory", "link-fifo", "dangling", "device"):
        if kind == "directory":
            path.mkdir()
        elif kind == "fifo":
            os.mkfifo(path)
        else:
            path.symlink_to({"link-directory": directory, "link-fifo": fifo,
                             "dangling": T / "absent-book", "device": Path("/dev/null")}[kind])
        for args, want in ((["check"], 1), (["accounts", "--rig", "discord"], 2), (["contacts"], 2)):
            rc, _, err = run_cli(args, hm, env)
            check("non-regular shared book %s: %s refuses without traceback" % (kind, args[0]),
                  (rc, "Traceback" in err), (want, False))
        if path.is_dir() and not path.is_symlink():
            path.rmdir()
        else:
            path.unlink()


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


MUTATIONS: tuple[tuple[str, str, str, str], ...] = (
    ("last Authentication-Results counts", "commslib.py", "authres(fields[0]) if fields else (None, [])", "authres(fields[-1]) if fields else (None, [])"),
    ("Gmail authserv matches by prefix", "commslib.py", 'serv != AUTHSERV["gmail"]', 'not (serv or "").startswith(AUTHSERV["gmail"])'),
    ("Outlook field with authserv counts", "commslib.py", "if serv is not None:", "if False:"),
    ("Outlook pass needs no compauth", "commslib.py", 'if comp == ["pass"] and', "if True and"),
    ("pass for any domain counts", "commslib.py", 'if r["props"].get("header.from") == domain]', "]"),
    ("Internal counts on every account", "commslib.py", '(acct or {}).get("same_tenant") == "trusted" and ', ""),
    ("one Internal among several counts", "commslib.py", 'marks == ["internal"]', '"internal" in marks'),
    ("Internal vouches for any domain", "commslib.py", "and shape_ok and domain == acct_dom)", "and shape_ok)"),
    ("unattended sends draft", "commslib.py", 'if not caller.attended:\n        return Decision("refused: unattended: the owner sends a draft', 'if False:\n        return Decision("refused: unattended: the owner sends a draft'),
    ("edited draft sent", "commslib.py", 'if r_hash != d.get("recipients_hash") or t_hash != d.get("text_hash"):', "if False:"),
    ("draft sent without send permission", "commslib.py", 'if not _account_can_send(book, acct, CHANNEL[acct["rig"]], flags, facts_map):\n        return Decision("refused: this account holds no send permission"', 'if False:\n        return Decision("refused: this account holds no send permission"'),
    ("every caller sees confidential entry", "comms_state.py", 'return bool(caller.confidential and caller.scope == entry["_file"])', "return True"),
    ("confidential sends from public account", "commslib.py", 'caller.kind == "mixed" or (caller.confidential and not is_conf(acct)):', 'caller.kind == "mixed":'),
    ("confidential sends to public contact", "commslib.py", "if caller.confidential and any(not is_conf(c) for c in recipients):", "if False:"),
    ("send takes an address", "commslib.py", 'if "@" in folded or ADDRESS.search(folded):', "if False:"),
    ("unknown sender answered", "commslib.py", "auto = not unknown and own(caller, acct)", "auto = own(caller, acct)"),
    ("other scope account sends auto", "commslib.py", "auto = not unknown and own(caller, acct) and ", "auto = not unknown and "),
    ("torn registry reads as open", "commslib.py", 'if caller.kind == "torn" or book.get("torn_registry"):', "if False:"),
    ("confidential scope in shared serves", "commslib.py", 'if any(s in reg_info["confidential"] for s in scopes):', "if False:"),
    ("unknown send word is auto", "commslib.py", '        c["send"] = "confirm"\n    c.setdefault', '        c["send"] = "auto"\n    c.setdefault'),
    ("invalid cap uses default", "commslib.py", '        cap = 0\n    a["cap"] = cap', '        cap = DEFAULT_CAP\n    a["cap"] = cap'),
    ("confidential account files ideas", "commslib.py", 'if is_conf(acct):\n            return Decision("refused: a confidential account files no ideas"', 'if False:\n            return Decision("refused: a confidential account files no ideas"'),
    ("login runs without terminal", "commslib.py", 'if not caller.terminal:\n        return Decision("refused: a terminal only", account=acct)', 'if False:\n        return Decision("refused: a terminal only", account=acct)'),
    ("unknown sender draft sent from chat", "commslib.py", 'if d.get("unknown_sender") or not isinstance(to_names, Sequence) or isinstance(to_names, str) or not to_names:', "if False:"),
    ("draft whose text changed is sent", "commslib.py", 'if r_hash != d.get("recipients_hash") or t_hash != d.get("text_hash"):', 'if r_hash != d.get("recipients_hash"):'),
    ("contact-set runs without terminal", "commslib.py", 'return Decision("runs at the terminal") if caller.terminal else Decision("refused: a terminal only")', 'return Decision("runs at the terminal")'),
    ("contact-set runs unattended", "commslib.py", 'if verb in ("contact-set", "contact-remove"):\n        if not caller.attended:', 'if verb in ("contact-set", "contact-remove"):\n        if False:'),
    ("contact-set reaches hidden contact", "commslib.py", 'c = find(book["contacts"], "name", str(target), caller)\n        if c is None:', "c = None\n        if False:"),
    ("quoted string in AR is read", "commslib.py", "if '\"' in text:\n        return \"?\", []", "if False:\n        return \"?\", []"),
    ("send-draft trusts ledger names", "commslib.py", 'if c is None or MAIL not in c["handles"]:', "if False:"),
    ("messenger send skips cap", "commslib.py", "if auto and can_send and under_cap and not attached:", "if auto:"),
    ("Internal counts beside first AR fail", "commslib.py", "and shape_ok and domain == acct_dom)", "and domain == acct_dom)"),
    ("shape shows scope notes to all", "commslib.py", "if file_scope is not None and not inside:\n                continue", "if False:\n                continue"),
    ("shape names confidential twin outside", "commslib.py", "if over and not (caller.confidential and caller.scope in over):\n                hidden += 1", "if False:\n                hidden += 1"),
    ("client-set runs off scope berths", "commslib.py", 'if verb in ("login", "client-set") and is_conf(acct):', 'if verb in ("login",) and is_conf(acct):'),
    ("send to nobody goes", "commslib.py", 'if not names:\n        return "refused: no recipient", [], ()', 'if False:\n        return "refused: no recipient", [], ()'),
    ("id off pattern serves", "commslib.py", 'if not (isinstance(a.get("id"), str) and ACCOUNT_ID.fullmatch(a["id"])):', 'if not isinstance(a.get("id"), str):'),
    ("unknown verb falls through to send", "commslib.py", 'if verb not in ("send", "reply", "send-draft", "ideas", "watch"):', "if False:"),
    ("public account watch runs in open scope", "commslib.py", "if not own(caller, acct) or (public_job and bool(caller.scopes)):", "if not own(caller, acct):"),
    ("shared account may share scope id", "commslib.py", 'a["_twin"] = "an account id a confidential', 'a["_untwin"] = "an account id a confidential'),
    ("unbalanced comment is read", "commslib.py", 'return "?", []   # an unbalanced comment', "pass   # an unbalanced comment"),
    ("dmarc=fail beside aligned DKIM counts", "commslib.py", 'if any(r["result"] == "fail" for r in by.get("dmarc", [])):\n            return False, addr\n        if "pass" in dmarc:', 'if "pass" in dmarc:'),
    ("messenger confirm goes out unattended", "commslib.py", 'verdict = ("send on the owner\'s word" if caller.attended', 'verdict = ("send on the owner\'s word" if True'),
)


_MUT_RUNNER = r"""
import json, sys, types
from pathlib import Path

box = Path(sys.argv[1])
hooks_dir = sys.argv[2]
data = json.loads((box / "data.json").read_text(encoding="utf-8"))
sys.path.insert(0, hooks_dir)
sys.path.insert(0, str(box))
orig_lib = (box / "commslib.py").read_text(encoding="utf-8")
orig_st = (box / "comms_state.py").read_text(encoding="utf-8")
import comms_state as base_st  # noqa: E402
import commslib as base_lib  # noqa: E402

def make_mod(name, src, path_str):
    mod = types.ModuleType(name)
    mod.__file__ = path_str
    exec(compile(src, path_str, "exec"), mod.__dict__)
    return mod

def run_cases(lib):
    callers = {
        ("open:", False, False): lib.Caller("open:", attended=False, terminal=False, reg=data["reg"]),
        ("open:", False, True): lib.Caller("open:", attended=False, terminal=True, reg=data["reg"]),
        ("open:", True, False): lib.Caller("open:", attended=True, terminal=False, reg=data["reg"]),
        ("open:", True, True): lib.Caller("open:", attended=True, terminal=True, reg=data["reg"]),
        ("open:venture", False, False): lib.Caller("open:venture", attended=False, terminal=False, reg=data["reg"]),
        ("open:other", False, False): lib.Caller("open:other", attended=False, terminal=False, reg=data["reg"]),
        ("open:other", True, False): lib.Caller("open:other", attended=True, terminal=False, reg=data["reg"]),
        ("conf:acme", False, False): lib.Caller("conf:acme", attended=False, terminal=False, reg=data["reg"]),
        ("conf:acme", True, False): lib.Caller("conf:acme", attended=True, terminal=False, reg=data["reg"]),
        ("conf:acme", True, True): lib.Caller("conf:acme", attended=True, terminal=True, reg=data["reg"]),
        ("conf:beta", False, False): lib.Caller("conf:beta", attended=False, terminal=False, reg=data["reg"]),
        ("conf:beta", True, False): lib.Caller("conf:beta", attended=True, terminal=False, reg=data["reg"]),
        ("mixed:", False, False): lib.Caller("mixed:", attended=False, terminal=False, reg=data["reg"]),
        ("mixed:", True, False): lib.Caller("mixed:", attended=True, terminal=False, reg=data["reg"]),
        ("mixed:", True, True): lib.Caller("mixed:", attended=True, terminal=True, reg=data["reg"]),
        ("torn:", False, False): lib.Caller("torn:", attended=False, terminal=False, reg=None),
        ("torn:", True, False): lib.Caller("torn:", attended=True, terminal=False, reg=None),
    }
    book = lib.compile_book(data["reg"], data["shared"], [("acme", data["acme"]), ("beta", data["beta"])])
    book["state"]["send_permission"] = {"me": True, "venture": True, "acme-code": True, "beta-mail": False,
                                         "capless": True, "acme-info": True}
    book["_paths"] = {"home": None, "config": None, "state": data["draft_state"], "projects": None}
    torn_book = lib.compile_book(None, None, ())
    torn_book["torn_registry"] = True
    corrupt_book = lib.compile_book(data["reg"], data["shared"], [("acme", data["acme"])])
    corrupt_book["scope_errors"] = {"beta": "does not parse"}
    lib.common.host_name = lambda: "node-a"
    mismatches = 0
    for cword, att, verb, acct_id, target, flags_str, expected in data["cases"]:
        fl = set(filter(None, flags_str.split()))
        caller = callers[(cword, att == "yes", "tty" in fl)]
        cur_b = torn_book if cword == "torn:" else (corrupt_book if "tornbook" in fl else book)
        try:
            facts_in = fl
            if verb == "send-draft":
                facts_in = {"flags": fl, **data["draft_facts"].get(acct_id + target, {"to_addrs": [], "text": ""})}
            got = str(lib.decide(cur_b, caller, verb, acct_id, target, facts_in, sends_today=0, headers=data["headers"]))
        except Exception:
            got = None
        if got != expected:
            mismatches += 1
    return mismatches

# The unmutated code must pass every case, or a mutation's mismatches would prove nothing.
baseline = run_cases(base_lib)
missed, stale = [], []
for why, fname, old, new in data["mutations"]:
    base_txt = orig_lib if fname == "commslib.py" else orig_st
    if base_txt.count(old) != 1:
        stale.append(why)
        continue
    mut_txt = base_txt.replace(old, new, 1)
    try:
        if fname == "comms_state.py":
            sys.modules["comms_state"] = make_mod("comms_state", mut_txt, str(box / "comms_state.py"))
            mlib = make_mod("commslib", orig_lib, str(box / "commslib.py"))
        else:
            sys.modules["comms_state"] = base_st
            mlib = make_mod("commslib", mut_txt, str(box / "commslib.py"))
        cnt = run_cases(mlib)
    except Exception:
        cnt = 1
    finally:
        sys.modules["comms_state"] = base_st
    if cnt == 0:
        missed.append(why)
print(json.dumps({"total": len(data["mutations"]), "baseline": baseline, "missed": missed, "stale": stale}))
"""


def _run_sender_and_mutate_tests(
    commslib: Any,
    T: Path,
    reg_data: dict[str, Any],
    shared: dict[str, Any],
    acme: dict[str, Any],
    beta: dict[str, Any],
    draft_facts: dict[str, dict[str, Any]],
) -> None:
    check("one_from rejects two mailboxes, two headers and invalid shape",
          [commslib.one_from(h) for h in (
              [["From", em("a", "x.com") + ", " + em("b", "x.com")]],
              [["From", em("a", "x.com")], ["From", em("b", "x.com")]],
              [["From", "not-an-address"]],
              [],
          )],
          [None, None, None, None])
    check("authres unfolds nested comments and rejects CR/LF or quotes",
          (commslib.authres("mx.google.com;\r\n  dmarc=pass (a (b) c) header.from=example.com")[0],
           commslib.authres("mx.google.com; dmarc=pass\nheader.from=x.com"),
           commslib.authres('mx.google.com; spf=pass smtp.mailfrom="a;b"@x.com')),
          ("mx.google.com", ("?", []), ("?", [])))
    acct_trusted = {"rig": "outlook", "address": em("code", "employer.example"), "same_tenant": "trusted"}
    all_hdr_res = {
        k: commslib.sender_ok("outlook" if k.startswith("o-") else "gmail", acct_trusted, v)[0]
        for k, v in HEADERS.items()
    }
    want_true = {"g-pass", "g-case", "g-dkim-aligned", "g-replyto", "o-pass", "o-bestguess", "o-internal", "o-internal-dmarc-none"}
    check("sender_ok returns exact verdict across all 33 headers.json fixtures",
          {k for k, v in all_hdr_res.items() if v}, want_true)
    acct_untrusted = {"rig": "outlook", "address": em("code", "employer.example")}
    check("the Internal mark counts only on an account marked same_tenant: trusted (R23)",
          commslib.sender_ok("outlook", acct_untrusted, HEADERS["o-internal"])[0], False)
    frm = ["From", em("sam", "example.com")]
    ar_fail = ["Authentication-Results", "mx.google.com; dmarc=fail header.from=example.com"]
    ar_forged = ["Authentication-Results", "mx.google.com; dmarc=pass header.from=example.com"]
    check("a header list with an entry that is no pair of strings fails whole, never promoting a lower field",
          (commslib.sender_ok("gmail", None, [frm, ar_fail, ar_forged])[0],
           commslib.sender_ok("gmail", None, [frm, ar_fail + ["x"], ar_forged])[0],
           commslib.sender_ok("gmail", None, [frm, [ar_fail[0], None], ar_forged])[0],
           commslib.one_from([["From", None], frm])),
          (False, False, False, None))

    box = T / "mut_box"
    box.mkdir(parents=True, exist_ok=True)
    shutil.copy2(MOD / "lib" / "commslib.py", box / "commslib.py")
    shutil.copy2(MOD / "lib" / "comms_state.py", box / "comms_state.py")
    shutil.copy2(MOD / "lib" / "comms_reply.py", box / "comms_reply.py")
    shutil.copy2(MOD / "lib" / "comms_switch.py", box / "comms_switch.py")
    shutil.copy2(MOD / "lib" / "find_core.py", box / "find_core.py")
    resolved_cases = [(c, a, v, acc, fmt(t), fl, exp) for _, c, a, v, acc, t, fl, exp in CASES]
    payload = {
        "reg": reg_data,
        "shared": shared,
        "acme": acme,
        "beta": beta,
        "headers": HEADERS,
        "draft_facts": draft_facts,
        "draft_state": str(T / "draft-state"),
        "cases": resolved_cases,
        "mutations": list(MUTATIONS),
    }
    (box / "data.json").write_text(json.dumps(payload), encoding="utf-8")
    runner = box / "run_mut.py"
    runner.write_text(_MUT_RUNNER, encoding="utf-8")
    res = subprocess.run(
        [sys.executable, str(runner), str(box), str(ROOT / "modules" / "regatta" / "hooks")],
        capture_output=True, text=True, timeout=60,
    )
    if res.returncode != 0:
        check("all 43 mutate.py mutations exit cleanly", res.stderr.strip(), "")
        return
    rep = json.loads(res.stdout)
    check("all 43 mutate.py mutations apply and are caught, the unmutated code passing every case",
          (rep["total"], rep["baseline"], rep["stale"], rep["missed"]), (43, 0, [], []))


def _run_s3_hardening_tests(
    commslib: Any,
    T: Path,
    hm: Path,
    cfg: Path,
    projects: Path,
    reg_data: dict[str, Any],
    reg_file: Path,
    run_cli: Any,
) -> None:
    open_c = commslib.Caller("open:", attended=True, terminal=False, reg=reg_data)
    term_c = commslib.Caller("open:", attended=True, terminal=True, reg=reg_data)
    acme_c = commslib.Caller("conf:acme", attended=False, terminal=False, reg=reg_data)
    b = commslib.compile_book(
        reg_data,
        {
            "v": 1,
            "accounts": [
                {"id": "123456", "rig": "gmail", "address": em("n", "example.com"), "scopes": ["public"]},
                {"id": "me", "rig": "gmail", "address": em("me", "example.com"),
                 "scopes": ["public"], "cap": 10, "playbook": str(projects / "acme" / "pb.md")},
            ],
            "contacts": [
                {"name": "  Trimmed Friend  ", "scopes": ["public"], "send": "auto",
                 "handles": {"mail": em("trim", "example.com")}},
                {"name": "First Winner", "scopes": ["public"], "send": "auto", "handles": {"mail": em("same", "x.com")}},
                {"name": "Second Loser", "scopes": ["public"], "send": "auto", "handles": {"mail": em("same", "x.com")}},
                {"name": "Over Scope", "scopes": ["public"], "send": "auto", "handles": {"mail": em("shared", "acme.example")}},
            ],
        },
        [("acme", {
            "v": 1, "scope": "acme", "accounts": [],
            "contacts": [
                {"name": "Closed Over", "scopes": ["public"], "handles": {"mail": em("shared", "acme.example")}},
            ],
        })],
        home=hm, projects=projects,
    )
    b["send_permission"] = {"me": True}
    no_perm = commslib.compile_book(
        reg_data,
        {"v": 1, "accounts": [{"id": "me", "rig": "gmail", "address": em("me", "x.com"), "scopes": ["public"], "cap": 5}],
         "contacts": [{"name": "Trimmed Friend", "scopes": ["public"], "send": "auto", "handles": {"mail": em("t", "x.com")}}]},
        [], home=hm, projects=projects,
    )
    check("hardening: tty flag ignored; can_send defaults False and ANDs with facts",
          (str(commslib.decide(b, open_c, "login", "me", {"flags": {"tty"}})),
           str(commslib.decide(b, term_c, "login", "me")),
           str(commslib.decide(no_perm, open_c, "send", "me", "Trimmed Friend", sends_today=0)),
           str(commslib.decide(b, open_c, "send", "me", "Trimmed Friend", facts={"can_send": False}, sends_today=0))),
          ("refused: a terminal only", "runs at the terminal", "draft", "draft"))
    d_dedupe = commslib.decide(b, open_c, "send", "me", "Trimmed Friend; Trimmed Friend", sends_today=0)
    check("hardening: max sends_today, recipient dedupe, duplicate reply key, shared playbook inside conf, closed conf closes twin",
          (str(commslib.decide(b, open_c, "send", "me", "Trimmed Friend", facts={"sends_today": 10}, sends_today=0)),
           len(d_dedupe.handles),
           str(commslib.decide(b, open_c, "reply", "me", "from=" + em("a", "x.com") + ",from=" + em("b", "x.com"))),
           str(commslib.decide(b, open_c, "shape", "", "me")),
           str(commslib.decide(b, acme_c, "shape", "", "Over Scope")),
           str(commslib.decide(b, open_c, "shape", "", "123456")),
           commslib.find(b["contacts"], "name", "Trimmed Friend", open_c)["name"]),  # type: ignore[index]
          ("draft", 1, "refused: duplicate key in reply target",
           "playbook inside a confidential scope's paths: no reply call",
           "a mail handle a confidential scope's book also lists: the scope's stands",
           "an id shaped like a number", "Trimmed Friend"))
    tie_names = [c["name"] for c in b["contacts"]]
    fifo_box = T / "fifo_cfg"
    (fifo_box / "comms").mkdir(parents=True, exist_ok=True)
    os.mkfifo(fifo_box / "comms" / "book.json")
    lb_fifo = commslib.load_book(config_dir=fifo_box, reg=reg_data, home=hm)
    check("hardening: named FIFO shared book refused without hanging; same-file mail twins both close; casefolded kind-keyed shape",
          (lb_fifo["shared_error"],
           "First Winner" not in tie_names and "Second Loser" not in tie_names,
           str(commslib.decide(b, open_c, "shape", "", "trimmed friend", facts={"kind": "contact"})),
           str(commslib.decide(b, open_c, "shape", "", "FIRST WINNER", facts={"kind": "account"}))),
          ("is not a plain file", True, "ok", "no such entry"))
    _run_s3_unicode_and_anchor_checks(commslib, T, hm, cfg, reg_data, reg_file, run_cli)


def _run_s3_unicode_and_anchor_checks(
    commslib: Any,
    T: Path,
    hm: Path,
    cfg: Path,
    reg_data: dict[str, Any],
    reg_file: Path,
    run_cli: Any,
) -> None:
    ph_cf = "+1\u200b 555\u200d 010\u00ad 2233"
    sep_samples = [
        "1  555  010  2233",
        "1\u2028555\u2028010\u20282233",
        "1\u2029555\u2029010\u20292233",
        "1\u2212555\u2212010\u22122233",
        "1\u00b7555\u00b7010\u00b72233",
        "1\uff0e555\uff0e010\uff0e2233",
        "1,555,010,2233",
    ]
    check("hardening: Cf-split phone, 7 separators, glued dotted phone, ISO datetime kept, fullwidth/small @ folded",
          (commslib._bad_label_text(ph_cf),
           commslib.scrub_pii("Call " + ph_cf),
           all(commslib._bad_label_text(s) and commslib.scrub_pii("Dial " + s) == "Dial …" for s in sep_samples),
           commslib.scrub_pii("dial:555.019.9988"),
           commslib.scrub_pii("At 2026-11-28T10:30:00Z ok"),
           commslib.scrub_pii("Hi a\uff20b.example and c\ufe6bd.example"),
           commslib._bad_label_text("user\uff20example"),
           commslib._bad_label_text("user@name")),
          (True, "Call …", True, "dial:…", "At 2026-11-28T10:30:00Z ok", "Hi … and …", True, True))
    reg_shared_a = {
        "repos": {"a1": {}, "a2": {}},
        "scopes": {
            "a1": {"repos": ["a1"], "confidential": True, "berths": ["node-a"]},
            "a2": {"repos": ["a1"], "confidential": True, "berths": ["node-a"]},
            "bad": {"repos": ["bad\u202e"], "confidential": True, "berths": ["node-a"]},
        },
    }
    sh_a = T / "shared_anchor_box"
    (sh_a / "cfg" / "wharf").mkdir(parents=True, exist_ok=True)
    (sh_a / "cfg" / "comms").mkdir(parents=True, exist_ok=True)
    (sh_a / "cfg" / "comms" / "book.json").write_text(json.dumps({"v": 1, "accounts": [], "contacts": []}), encoding="utf-8")
    (sh_a / "cfg" / "wharf" / "repos.json").write_text(json.dumps(reg_shared_a), encoding="utf-8")
    init_repo(sh_a / "pj" / "a1", exclude="/.regatta/comms.json")
    write_scope_book(sh_a / "pj" / "a1", {"v": 1, "scope": "a1", "accounts": [], "contacts": []})
    lb_sh = commslib.load_book(config_dir=sh_a / "cfg", projects_dir=sh_a / "pj", state_dir=sh_a / "st", home=hm)
    nfd_book = commslib.compile_book(
        reg_data,
        {"v": 1, "accounts": [], "contacts": [
            {"name": "Cf One", "scopes": ["public"], "handles": {"imessage": "Jos\u00e9\u200b  Friend"}},
            {"name": "Cf Two", "scopes": ["public"], "handles": {"imessage": "Jose\u0301 Friend"}},
            {"name": "Addr Case1", "scopes": ["public"], "handles": {"mail": em("Sam", "Example.COM")}},
            {"name": "Addr Case2", "scopes": ["public"], "handles": {"mail": em("sam", "example.com")}},
        ]},
        [("acme", {"v": 1, "scope": "acme", "accounts": [], "contacts": [
            {"name": "Acme Case", "scopes": ["acme"], "handles": {"mail": em("SAM", "example.com")}},
        ]})],
    )
    unatt_real = commslib.decide(
        commslib.load_book(home=hm), commslib.Caller("open:", attended=False, reg=reg_data),
        "send", "imessage", "Jane Example",
    )
    check("hardening: shared anchor & format-char anchor errors, NFC+Cf messenger twins, _addr_key twins, unattended confirm hides recipients",
          ("shared anchor checkout with another confidential scope" in lb_sh["scope_errors"].get("a1", ""),
           "control or format character" in lb_sh["scope_errors"].get("bad", ""),
           len(nfd_book["contacts"]),
           [p[1] for p in nfd_book["problems"].get(("contacts", "addr case1"), [])],
           len(unatt_real.recipients)),
          (True, True, 3, ["a mail handle two contacts share"], 0))
    rep_drop = commslib.check_report(commslib.Caller("open:"), reg_path=reg_file, config_dir=cfg, home=hm)
    drop_book = commslib.compile_book(
        reg_data,
        {"v": 1, "accounts": [], "contacts": [
            {"name": "Mixed Scopes", "scopes": ["public", "typo-scope"], "handles": {"imessage": "Mixed Scopes"}},
        ]},
        [],
    )
    rc_fw, _, _ = run_cli(["contacts", "--match", "sam\uff20example"], cwd=hm)
    offberth_reg = {
        **reg_data,
        "scopes": {**reg_data["scopes"], "acme": {"repos": ["acme"], "confidential": True, "berths": ["node-b"]}},
    }
    offberth_watch = commslib.decide(
        commslib.load_book(reg=offberth_reg, home=hm),
        commslib.Caller("conf:acme", reg=offberth_reg),
        "watch",
        "acme-code",
    )
    offberth_watch_fact = commslib.decide(
        commslib.load_book(home=hm),
        commslib.Caller("conf:acme", reg=reg_data),
        "watch",
        "acme-code",
        facts={"host": "node-b"},
    )
    check("hardening: check names dropped scope words, confidential watch off berth refuses, CLI rejects fullwidth @",
          (any("no scope the registry holds" in ln for ln in rep_drop["checks"]),
           [p[1] for p in drop_book["problems"].get(("contacts", "mixed scopes"), [])],
           str(offberth_watch),
           str(offberth_watch_fact),
           rc_fw),
          (True, ["unknown scope dropped: typo-scope"],
           "refused: this host is no berth of the account's scope",
           "refused: this host is no berth of the account's scope", 2))


def _run_pty_cli(args: list[str], cwd: Path, extra_env: dict[str, str], stdin_lines: list[str]) -> tuple[int, str, str]:
    master_fd, slave_fd = pty.openpty()
    env = dict(os.environ)
    env.update(extra_env)
    env.pop("CLAUDE_CODE_SESSION_ATTENDED", None)
    env.pop("REGATTA_UNATTENDED", None)

    def _setup_ctty() -> None:
        os.setsid()
        fcntl.ioctl(slave_fd, termios.TIOCSCTTY, 0)

    proc = subprocess.Popen(
        [sys.executable, str(TOOL), *args],
        cwd=str(cwd),
        env=env,
        stdin=slave_fd,
        stdout=slave_fd,
        stderr=slave_fd,
        preexec_fn=_setup_ctty,
        close_fds=True,
    )
    os.close(slave_fd)
    pending = list(stdin_lines)
    chunks: list[bytes] = []
    tail = b""
    deadline = time.monotonic() + 60.0  # ends early: only a stalled call, never a loaded runner, reaches it
    try:
        while time.monotonic() < deadline:
            rlist, _, _ = select.select([master_fd], [], [], 0.2)
            if master_fd in rlist:
                try:
                    data = os.read(master_fd, 4096)
                except OSError:
                    break
                if not data:
                    break
                chunks.append(data)
                tail = (tail + data)[-128:]
                if pending and (b"Handle: " in tail or b"[y/N]: " in tail):
                    line = pending.pop(0)
                    os.write(master_fd, (line + "\n").encode("utf-8"))
                    tail = b""
            elif proc.poll() is not None:
                break
        rc = proc.wait(timeout=60)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)
        os.close(master_fd)
    out = b"".join(chunks).decode("utf-8", "replace")
    return rc, out, ""


def _run_s13_custody_and_ledgers(
    commslib: Any,
    T: Path,
    hm: Path,
    run_cli: Any,
) -> None:
    box = T / "s13_live"
    lhm, lcfg, lst, lpj = box / "hm", box / "cfg", box / "st", box / "hm" / "projects"
    (lcfg / "wharf").mkdir(parents=True, exist_ok=True)
    (lcfg / "wharf-runs").mkdir(parents=True, exist_ok=True)
    (lcfg / "comms").mkdir(parents=True, exist_ok=True)
    (lcfg / "wharf-runs" / "host").write_text("node-a\n", encoding="utf-8")
    init_repo(lpj / "acme", exclude="/.regatta/comms.json\n/.regatta/comms-state/")
    init_repo(lpj / "venture")
    s_reg = {
        "repos": {"acme": {}, "venture": {}},
        "scopes": {
            "acme": {"repos": ["acme"], "confidential": True, "berths": ["node-a"]},
            "venture": {"repos": ["venture"]},
        },
    }
    reg_p = lcfg / "wharf" / "repos.json"
    reg_p.write_text(json.dumps(s_reg, indent=2), encoding="utf-8")
    sh_book = {
        "v": 1,
        "accounts": [
            {"id": "acct-pub", "rig": "gmail", "address": em("me", "pub.example"), "scopes": ["public"], "cap": 2},
            {"id": "acct-out", "rig": "outlook", "address": em("out", "pub.example"), "scopes": ["public"], "cap": 5},
            {"id": "whatsapp", "rig": "whatsapp", "scopes": ["public"], "cap": 5},
        ],
        "contacts": [
            {"name": "Auto Pal", "scopes": ["public"], "send": "auto", "handles": {"mail": em("pal", "pub.example")}},
            {"name": "Conf Pal", "scopes": ["public"], "send": "confirm", "handles": {"mail": em("cpal", "pub.example")}},
        ],
    }
    (lcfg / "comms" / "book.json").write_text(json.dumps(sh_book, indent=2), encoding="utf-8")
    write_scope_book(lpj / "acme", {
        "v": 1, "scope": "acme",
        "accounts": [{"id": "acct-acme", "rig": "gmail", "address": em("sec", "acme.example"), "scopes": ["acme"], "cap": 3}],
        "contacts": [{"name": "Acme Pal", "scopes": ["acme"], "send": "confirm", "handles": {"mail": em("ap", "acme.example")}}],
    })
    senv = {"HOME": str(lhm), "REGATTA_CONFIG": str(lcfg), "REGATTA_STATE": str(lst), "CLAUDE_REPOS_JSON": str(reg_p)}
    salt = commslib.ensure_salt(lst)
    check("ensure_salt creates 0600 32-byte key", (len(salt), (lst / "comms" / "salt").stat().st_mode & 0o777), (32, 0o600))
    b = commslib.load_book(config_dir=lcfg, state_dir=lst, projects_dir=lpj, home=lhm, reg_path=reg_p)
    acct_pub = next(a for a in b["accounts"] if a["id"] == "acct-pub")
    acct_out = next(a for a in b["accounts"] if a["id"] == "acct-out")
    acct_acme = next(a for a in b["accounts"] if a["id"] == "acct-acme")
    p_pub = commslib.account_paths(acct_pub, book=b, config_dir=lcfg, state_dir=lst, projects_dir=lpj, home=lhm, create=True)
    p_out = commslib.account_paths(acct_out, book=b, config_dir=lcfg, state_dir=lst, projects_dir=lpj, home=lhm, create=True)
    p_acme = commslib.account_paths(acct_acme, book=b, config_dir=lcfg, state_dir=lst, projects_dir=lpj, home=lhm, create=True)
    check("account_paths routes confidential under anchor/.regatta/comms-state and ignores it",
          (p_pub["is_conf"], p_acme["is_conf"],
           str(p_acme["rig_state_dir"]).startswith(str(lpj / "acme" / ".regatta" / "comms-state")),
           subprocess.run(["git", "-C", str(lpj / "acme"), "check-ignore", "-q", ".regatta/comms-state/"],
                          check=False, timeout=10).returncode),
          (False, True, True, 0))
    for dir_p, scopes in ((p_pub["rig_state_dir"], ["gmail.compose"]), (p_out["rig_state_dir"], ["Mail.Read"])):
        commslib.comms_state.ensure_dir_0700(dir_p)
        (dir_p / "token.json").write_text(json.dumps({"host": "node-a", "scopes": scopes}), encoding="utf-8")
        (dir_p / "token.json").chmod(0o600)
    now = dt.datetime.now(dt.timezone.utc)
    yday = now - dt.timedelta(days=1)
    open_c = commslib.caller_scope(cwd=lhm, reg_path=reg_p, config_dir=lcfg, home=lhm, env=senv)
    commslib.log_send(acct_pub, verb="send", road="auto", exit_code=0, seconds=1.2, caller=open_c, message_id="m-1", ts=now, book=b)
    commslib.log_send(acct_pub, verb="reply", road="auto", exit_code=3, seconds=20.0, caller=open_c, message_id="m-2", ts=now, book=b)
    commslib.log_send(acct_pub, verb="send", road="attended-draft", exit_code=0, seconds=1.0, caller=open_c, message_id="m-3", ts=now, book=b)
    commslib.log_send(acct_pub, verb="send", road="draft", exit_code=4, seconds=0.4, caller=open_c, message_id="", ts=yday, book=b)
    commslib.log_send(acct_pub, verb="reply-call", road="reply-call", exit_code=0, seconds=0.8, caller=open_c, cost_usd=0.015, ts=now, book=b)
    b2 = commslib.load_book(config_dir=lcfg, state_dir=lst, projects_dir=lpj, home=lhm, reg_path=reg_p)
    rc_sr, out_sr, _ = run_cli(["sends", "--report", "--days", "7", "--json"], cwd=lhm, extra_env=senv)
    rep_rows = {r["account"]: r for r in json.loads(out_sr)}
    check("token send_permission + sends.jsonl cap & sent_message_ids + sends --report",
          (b2["state"]["send_permission"]["/acct-pub"], b2["state"]["send_permission"]["/acct-out"],
           commslib.sends_today_count(acct_pub, now=now, book=b2),
           str(commslib.decide(b2, open_c, "send", "acct-pub", "Auto Pal")),
           sorted(commslib.sent_message_ids(acct_pub, book=b2)),
           rc_sr, rep_rows["acct-pub"]["tried"], rep_rows["acct-pub"]["sent"],
           rep_rows["acct-pub"]["not_proved"], rep_rows["acct-pub"]["attended_draft"],
           rep_rows["acct-pub"]["reply_calls"], round(rep_rows["acct-pub"]["cost_usd"], 3)),
          (True, False, 2, "draft", ["m-1", "m-2", "m-3"], 0, 4, 1, 1, 1, 1, 0.015))
    _run_s13_drafts_contacts_and_r10(commslib, s_reg, lhm, lcfg, lst, lpj, reg_p, senv, b2, acct_pub, p_pub, p_acme, open_c, now, run_cli)


def _run_s13_drafts_contacts_and_r10(
    commslib: Any,
    s_reg: dict[str, Any],
    lhm: Path,
    lcfg: Path,
    lst: Path,
    lpj: Path,
    reg_p: Path,
    senv: dict[str, str],
    b2: dict[str, Any],
    acct_pub: dict[str, Any],
    p_pub: dict[str, Any],
    p_acme: dict[str, Any],
    open_c: Any,
    now: dt.datetime,
    run_cli: Any,
) -> None:
    d1 = commslib.record_draft(acct_pub, provider_id="p-1", to_names=["Conf Pal"], recipients_addrs=[em("cpal", "pub.example")],
                              text="Hello draft", subject="Hi", created_at=now - dt.timedelta(minutes=5), book=b2)
    commslib.record_draft(acct_pub, provider_id="p-2", to_names=[], recipients_addrs=[em("stranger", "ext.example")],
                          text="Unknown", unknown_sender=True, created_at=now, book=b2)
    card_p = p_pub["comms_state_dir"] / "card.json"
    card_1 = json.loads(card_p.read_text(encoding="utf-8"))
    unatt_c = commslib.Caller("open:", attended=False, terminal=False, reg=s_reg)
    att_c = commslib.Caller("open:", attended=True, terminal=False, reg=s_reg)
    v_unatt = commslib.verify_draft(b2, unatt_c, "acct-pub", "#1", to_addrs=[em("cpal", "pub.example")], text="Hello draft", subject="Hi")
    v_ok = commslib.verify_draft(b2, att_c, "acct-pub", "#1", to_addrs=[em("cpal", "pub.example")], text="Hello draft", subject="Hi")
    v_text = commslib.verify_draft(b2, att_c, "acct-pub", "#1", to_addrs=[em("cpal", "pub.example")], text="Changed!", subject="Hi")
    v_rcpt = commslib.verify_draft(b2, att_c, "acct-pub", "#1", to_addrs=[em("evil", "pub.example")], text="Hello draft", subject="Hi")
    b2_stale = {**b2, "contacts": [
        ({**c, "handles": {**c["handles"], "mail": em("cpal-new", "pub.example")}} if c["name"] == "Conf Pal" else c)
        for c in b2["contacts"]
    ]}
    v_stale = commslib.verify_draft(b2_stale, att_c, "acct-pub", "#1", to_addrs=[em("cpal", "pub.example")], text="Hello draft", subject="Hi")
    v_unk = commslib.verify_draft(b2, att_c, "acct-pub", "#2", to_addrs=[em("stranger", "ext.example")], text="Unknown")
    rc_dr, out_dr, _ = run_cli(["drafts", "--json"], cwd=lhm, extra_env=senv)
    commslib.update_draft_status(acct_pub, d1["n"], "sent", book=b2)
    card_2 = json.loads(card_p.read_text(encoding="utf-8"))
    check("draft ledger + card.json + verify_draft 7 checks + comms drafts",
          (d1["n"], card_1["waiting_drafts"], str(v_unatt), str(v_ok), v_ok.handles,
           str(v_text), str(v_rcpt), str(v_stale), str(v_unk), rc_dr,
           next(x["waiting"] for x in json.loads(out_dr) if x["account"] == "acct-pub"),
           card_2["waiting_drafts"]),
          (1, 2, "refused: unattended: the owner sends a draft, or says send in an attended session",
           "send", (em("cpal", "pub.example"),),
           "refused: the draft's recipients or text changed since the rig made it",
           "refused: the draft's recipients or text changed since the rig made it",
           "refused: the draft's recipients or text changed since the rig made it",
           "refused: a draft to someone the book does not hold is the mail app's to send",
           0, 2, 1))
    unatt_env = {**senv, "REGATTA_UNATTENDED": "1"}
    att_env = {**senv, "CLAUDE_CODE_SESSION_ATTENDED": "1"}
    prop_mail = commslib.record_proposal(
        b2, unatt_c, name="New Lead", channel="mail", handle=em("lead", "partner.example"),
        display="New Lead", account_id="acct-pub",
    )
    rc_pr_m, _, _ = run_cli(["contact", "propose", "Msg Pal", "--channel", "telegram"], cwd=lhm, extra_env=unatt_env)
    _, out_props, _ = run_cli(["contacts", "--proposed", "--json"], cwd=lhm, extra_env=unatt_env)
    props_list = json.loads(out_props)
    rc_add_no_tty, _, _ = run_cli(["contact", "add", "Typed Mail", "--channel", "mail"], cwd=lhm, extra_env=att_env)
    rc_add_msg, _, _ = run_cli(["contact", "add", "Chat Friend", "--channel", "telegram"], cwd=lhm, extra_env=att_env)
    rc_set_no_tty, _, _ = run_cli(["contact", "set", "Chat Friend", "--send", "auto"], cwd=lhm, extra_env=att_env)
    rc_acc_no_tty, _, _ = run_cli(["contact", "accept", prop_mail["id"]], cwd=lhm, extra_env=att_env)
    rc_pty_add, _, _ = _run_pty_cli(["contact", "add", "Mail Friend", "--channel", "mail"], lhm, senv, [em("mf", "pub.example")])
    rc_pty_set, _, _ = _run_pty_cli(["contact", "set", "Mail Friend", "--send", "auto"], lhm, senv, [])
    rc_pty_conf_acc, out_pty_conf_acc, _ = _run_pty_cli(["contact", "accept", prop_mail["id"]], lpj / "acme", senv, [])
    rc_pty_acc, out_pty_acc, _ = _run_pty_cli(["contact", "accept", prop_mail["id"]], lhm, senv, ["y"])
    rc_rm_att, _, _ = run_cli(["contact", "remove", "Chat Friend"], cwd=lhm, extra_env=att_env)
    # Adding channel to contact omitting "send", existing "auto" contact (resets to confirm), and refusing group entry.
    sh_raw = json.loads((lcfg / "comms" / "book.json").read_text(encoding="utf-8"))
    sh_raw["contacts"].append({"name": "No Send Entry", "scopes": ["public"], "handles": {"mail": em("ns", "pub.example")}})
    sh_raw["contacts"].append({"name": "Group Entry", "kind": "group", "scopes": ["public"], "handles": {"imessage": "group:0123456789ab"}})
    (lcfg / "comms" / "book.json").write_text(json.dumps(sh_raw, indent=2), encoding="utf-8")
    rc_ns_add, out_ns_add, _ = run_cli(["contact", "add", "No Send Entry", "--channel", "telegram"], cwd=lhm, extra_env=att_env)
    rc_auto_add, out_auto_add, _ = run_cli(["contact", "add", "Auto Pal", "--channel", "telegram"], cwd=lhm, extra_env=att_env)
    rc_grp_add, _, _ = run_cli(["contact", "add", "Group Entry", "--channel", "whatsapp"], cwd=lhm, extra_env=att_env)
    b3 = commslib.load_book(config_dir=lcfg, state_dir=lst, projects_dir=lpj, home=lhm, reg_path=reg_p)
    mf = commslib.find(b3["contacts"], "name", "Mail Friend", open_c)
    nl = commslib.find(b3["contacts"], "name", "New Lead", open_c)
    cf = commslib.find(b3["contacts"], "name", "Chat Friend", open_c)
    ap = commslib.find(b3["contacts"], "name", "Auto Pal", open_c)
    ns = commslib.find(b3["contacts"], "name", "No Send Entry", open_c)
    check("contact propose/add/set/remove/accept + terminal/attended gates + address only on accept",
          (rc_pr_m, len(props_list), any("handle" in p for p in props_list),
           rc_add_no_tty, rc_add_msg, rc_set_no_tty, rc_acc_no_tty,
           rc_pty_add, rc_pty_set,
           rc_pty_conf_acc, em("lead", "partner.example") in out_pty_conf_acc,
           rc_pty_acc, em("lead", "partner.example") in out_pty_acc,
           rc_rm_att, rc_ns_add, "send=confirm" in out_ns_add, rc_auto_add, "send=confirm" in out_auto_add, rc_grp_add,
           mf["send"] if mf else None, nl["send"] if nl else None, cf is None,
           ap["send"] if ap else None, ns["send"] if ns else None),
          (0, 2, False, 2, 0, 2, 2, 0, 0, 2, False, 0, True, 0, 0, True, 0, True, 2, "auto", "confirm", True, "confirm", "confirm"))
    _run_group_proposal_cases(commslib, lhm, lcfg, lst, lpj, reg_p, senv, att_c, unatt_c, run_cli)
    rc_ac_propose, out_ac_pr, _ = run_cli(["contact", "propose", "Sec Chat", "--channel", "telegram"], cwd=lpj / "acme", extra_env=unatt_env)
    rc_ac_add, _, _ = run_cli(["contact", "add", "Sec Buddy", "--channel", "telegram"], cwd=lpj / "acme", extra_env=att_env)
    acme_raw = json.loads((lpj / "acme" / ".regatta" / "comms.json").read_text(encoding="utf-8"))
    check("confidential contact writes stay in scope book and out of shared book",
          (rc_ac_propose, rc_ac_add, "proposed " in out_ac_pr,
           any(c["name"] == "Sec Buddy" for c in acme_raw["contacts"])),
          (0, 0, True, True))
    rc_chk_ok, out_chk_ok, _ = run_cli(["check"], cwd=lhm, extra_env=senv)
    stray = lst / "gmail-rig" / "deadbeef00001111"
    stray.mkdir(parents=True, mode=0o700)
    (stray / "token.json").write_text("{}", encoding="utf-8")
    (stray / "token.json").chmod(0o600)
    rc_chk_stray, out_chk_stray, _ = run_cli(["check"], cwd=lhm, extra_env=senv)
    shutil.rmtree(stray)
    (lpj / "acme" / ".regatta" / "comms-state" / "comms" / "badfile").write_text("x", encoding="utf-8")
    (lpj / "acme" / ".regatta" / "comms-state" / "comms" / "badfile").chmod(0o644)
    rc_chk_loose, _, _ = run_cli(["check"], cwd=lhm, extra_env=senv)
    (lpj / "acme" / ".regatta" / "comms-state" / "comms" / "badfile").unlink()
    reg_off = dict(s_reg)
    reg_off["scopes"] = {**s_reg["scopes"], "acme": {"repos": ["acme"], "confidential": True, "berths": ["node-b"]}}
    reg_p.write_text(json.dumps(reg_off, indent=2), encoding="utf-8")
    commslib.comms_state.ensure_dir_0700(p_acme["rig_state_dir"])
    rc_chk_berth, out_chk_berth, _ = run_cli(["check"], cwd=lhm, extra_env=senv)
    reg_p.write_text(json.dumps(s_reg, indent=2), encoding="utf-8")
    (lpj / "acme" / ".git" / "info" / "exclude").write_text("/.regatta/comms.json\n", encoding="utf-8")
    rc_chk_unig, out_chk_unig, _ = run_cli(["check"], cwd=lhm, extra_env=senv)
    # Loose anchor/.regatta without .regatta/comms.json (comms-state present) + loose comms/salt + symlink ensure_dir_0700.
    (lpj / "acme" / ".git" / "info" / "exclude").write_text("/.regatta/comms.json\n/.regatta/comms-state/\n", encoding="utf-8")
    (lpj / "acme" / ".regatta" / "comms.json").unlink()
    (lpj / "acme" / ".regatta").chmod(0o755)
    rc_chk_rdir, _ = run_cli(["check"], cwd=lhm, extra_env=senv)[:2]
    (lpj / "acme" / ".regatta").chmod(0o700)
    (lst / "comms" / "salt").chmod(0o644)
    rc_prop_bad_salt, _, _ = run_cli(["contacts", "--proposed"], cwd=lhm, extra_env=senv)
    (lst / "comms" / "salt").chmod(0o600)
    sym_dir = lhm.parent / "sym_custody"
    sym_dir.symlink_to(lhm.parent / "missing_target")
    sym_refused = False
    try:
        commslib.comms_state.ensure_dir_0700(sym_dir)
    except commslib.Refused:
        sym_refused = True
    check("check R10 custody walk catches stray token, loose file, off-berth, unignored comms-state, loose .regatta, loose salt and symlink dir",
          (rc_chk_ok, "ok    custody:" in out_chk_ok,
           rc_chk_stray, "token folder with no account here" in out_chk_stray,
           rc_chk_loose,
           rc_chk_berth, "off scope berths" in out_chk_berth and "acme" not in out_chk_berth,
           rc_chk_unig, "custody" in out_chk_unig,
           rc_chk_rdir, rc_prop_bad_salt, sym_refused),
          (0, True, 1, True, 1, 1, True, 1, True, 1, 2, True))
    _run_s13_review2_regressions(commslib, lhm.parent, now)
    _run_s13_review3_regressions(commslib, lhm.parent, now, run_cli)
    _run_landing_review_regressions(commslib, lhm.parent, now, run_cli)


def _run_group_proposal_cases(commslib: Any, lhm: Path, lcfg: Path, lst: Path, lpj: Path, reg_p: Path,
                              senv: dict[str, str], att_c: Any, unatt_c: Any, run_cli: Any) -> None:
    """A rig proposes a `kind: group` contact in process; the owner accepts it at a terminal; no command line types one."""
    book_p = lcfg / "comms" / "book.json"
    was = book_p.read_text(encoding="utf-8")
    att_env = {**senv, "CLAUDE_CODE_SESSION_ATTENDED": "1"}
    handle = "group:0123456789ab"

    def load() -> Any:
        return commslib.load_book(config_dir=lcfg, state_dir=lst, projects_dir=lpj, home=lhm, reg_path=reg_p)

    def refused(call: Any, **kw: Any) -> str:
        try:
            call(**kw)
        except commslib.Refused as e:
            return str(e)
        return ""

    b = load()
    base = {"name": "Dock Crew", "channel": "whatsapp", "handle": handle, "kind": "group"}

    def propose(caller: Any, **kw: Any) -> str:
        return refused(lambda **k: commslib.record_proposal(b, caller, **k), **{**base, **kw})

    mixed = commslib.Caller("mixed:", attended=True, terminal=True, reg=att_c.reg)
    check("a group proposal: unattended, mixed, mail, a name handle and an unknown kind are refused",
          (propose(unatt_c), propose(mixed), propose(att_c, channel="mail"), propose(att_c, handle="Dock Crew"),
           propose(att_c, kind="robot"), propose(att_c, kind="person")),
          ("refused: unattended: a group is proposed on the owner's word", "read only",
           "refused: a group takes a messenger's `group:` handle", "refused: a group takes a messenger's `group:` handle",
           "refused: unknown kind `robot`", "refused: invalid messenger handle"))
    row = commslib.record_proposal(b, att_c, **base)
    again = commslib.record_proposal(b, att_c, **base)
    check("a group proposal keeps its kind, writes no book, and is one row however often made",
          (row["kind"], row["handle"], again["id"] == row["id"], book_p.read_text(encoding="utf-8") == was),
          ("group", handle, True, True))
    check("only a terminal adds a group", refused(lambda **k: commslib.add_contact(b, att_c, **k), **base),
          "refused: a terminal only: the owner accepts a proposed group")
    rc_typed, _, _ = run_cli(["contact", "propose", handle, "--channel", "whatsapp"], cwd=lhm, extra_env=att_env)
    rc_no_tty, _, _ = run_cli(["contact", "accept", row["id"]], cwd=lhm, extra_env=att_env)
    rc_acc, out_acc, _ = _run_pty_cli(["contact", "accept", row["id"]], lhm, senv, ["y"])
    got = commslib.find(load()["contacts"], "name", "Dock Crew", att_c)
    check("the owner accepts a proposed group at a terminal: a live confirm contact by its digest",
          (rc_typed, rc_no_tty, rc_acc, "kind:    group" in out_acc,
           (got["kind"], got["send"], got["handles"]) if got else None),
          (2, 2, 0, True, ("group", "confirm", {"whatsapp": handle})))
    # A same-named group on another channel gains the handle; a person of that name never turns into a group.
    raw = json.loads(was)
    raw["contacts"] += [{"name": "Two Channel", "kind": "group", "scopes": ["public"], "handles": {"imessage": handle}},
                        {"name": "One Person", "scopes": ["public"], "handles": {"imessage": "One Person"}}]
    book_p.write_text(json.dumps(raw, indent=2), encoding="utf-8")
    b = load()
    term = commslib.Caller("open:", attended=True, terminal=True, reg=att_c.reg)
    r_two = commslib.record_proposal(b, att_c, **{**base, "name": "Two Channel"})
    r_one = commslib.record_proposal(b, att_c, **{**base, "name": "One Person", "handle": "group:0123456789ac"})
    r_again = commslib.record_proposal(b, att_c, **{**base, "name": "Third Name"})
    two = commslib.accept_proposal(b, term, r_two["id"])
    check("an accepted group joins its namesake group and never a person",
          (two["handles"], refused(lambda **k: commslib.accept_proposal(load(), term, r_one["id"]))),
          ({"imessage": handle, "whatsapp": handle}, "refused: One Person is no group"))
    check("one group proposed under a second name is not accepted beside the first",
          (refused(lambda **k: commslib.accept_proposal(load(), term, r_again["id"])),
           commslib.find(load()["contacts"], "name", "Third Name", att_c)),
          ("refused: another contact already holds that group", None))
    old = commslib.record_proposal(load(), att_c, **{**base, "name": "Old Row", "handle": "group:0123456789ad"})
    for f in lst.glob("comms/*/proposals.json"):  # one recorded before iMessage was refused
        data = json.loads(f.read_text(encoding="utf-8"))
        for r in data["proposals"]:
            r["channel"] = "imessage" if r["id"] == old["id"] else r["channel"]
        f.write_text(json.dumps(data), encoding="utf-8")
    kept, said = book_p.read_text(encoding="utf-8"), []
    for args in (["add", "Kim Typed"], ["propose", "Kim Typed"]):
        said += [run_cli(["contact", *args, "--channel", "imessage"], cwd=lhm, extra_env=e) for e in (att_env, {**senv, "REGATTA_UNATTENDED": "1"})]
    said.append(_run_pty_cli(["contact", "accept", old["id"]], lhm, senv, ["y"]))
    st = commslib.comms_state
    folder = next(f.parent for f in lst.glob("comms/*/proposals.json") if old["id"] in f.read_text(encoding="utf-8"))
    rows = [r for r in st._proposals_in_dir(folder)[0] if r["status"] == "waiting"]
    shown = [r["id"] for r in st.list_proposals(load(), att_c)]
    card = st._refresh_card_locked(folder, {"id": "synthetic"}, cur=st.parse_iso_utc(old["created_at"]))
    (folder / "card.json").unlink()
    check("an iMessage proposal of before is neither listed nor counted as waiting",
          (len(rows) > 1, [r["id"] in shown for r in rows if r["channel"] == "imessage"],
           all(r["id"] in shown for r in rows if r["channel"] != "imessage"), card["waiting_proposals"]), (True, [False], True, len(rows) - 1))
    check("contact add, propose and accept refuse iMessage and name imessage-rig allow",
          ([(rc, "imessage-rig allow" in out + err, "handle:" in out) for rc, out, err in said], book_p.read_text(encoding="utf-8") == kept),
          ([(2, True, False)] * 5, True))
    # leave the book and the waiting list as the cases after this one expect them
    book_p.write_text(was, encoding="utf-8")
    for f in lst.glob("comms/*/proposals.json"):
        data = json.loads(f.read_text(encoding="utf-8"))
        data["proposals"] = [r for r in data["proposals"] if r.get("kind") != "group"]
        f.write_text(json.dumps(data), encoding="utf-8")


def _run_s13_review2_regressions(commslib: Any, box: Path, now: dt.datetime) -> None:
    # 1. Symlinked ancestor state root & symlinked confidential checkout without .regatta/ succeed, while symlinked .regatta fails.
    sym_box = box / "sym_ancestor"
    real_root = sym_box / "real_root"
    real_root.mkdir(parents=True)
    st_link = sym_box / "st_link"
    st_link.symlink_to(real_root)
    salt_sym = commslib.ensure_salt(st_link / "newbox" / "state")
    real_co = sym_box / "real_co"
    init_repo(real_co, exclude="/.regatta/comms.json\n/.regatta/comms-state/")
    pj_co = sym_box / "pj"
    pj_co.mkdir()
    (pj_co / "acme").symlink_to(real_co)
    sym_cfg = sym_box / "cfg"
    (sym_cfg / "wharf").mkdir(parents=True)
    (sym_cfg / "comms").mkdir(parents=True)
    (sym_cfg / "comms" / "book.json").write_text(json.dumps({"v": 1, "accounts": [], "contacts": []}), encoding="utf-8")
    s_reg = {"repos": {"acme": {}}, "scopes": {"acme": {"repos": ["acme"], "confidential": True, "berths": ["node-a"]}}}
    reg_p = sym_cfg / "wharf" / "repos.json"
    reg_p.write_text(json.dumps(s_reg), encoding="utf-8")
    sym_book = commslib.load_book(config_dir=sym_cfg, state_dir=st_link / "newbox" / "state", projects_dir=pj_co, reg_path=reg_p)
    conf_att = commslib.Caller("conf:acme", attended=True, terminal=False, reg=s_reg)
    added_sym = commslib.add_contact(sym_book, conf_att, name="Sym Buddy", channel="telegram", handle="Sym Buddy")
    # 2. _tally_send_rows counts road="draft" with exit 2/3 under refused/not_proved, only exit 0/4 as drafted.
    ts_iso = commslib.comms_state.format_iso_utc(now)
    tally = commslib.comms_state._tally_send_rows(
        {"id": "acct-x", "rig": "gmail", "scopes": ["public"]},
        [
            {"ts": ts_iso, "road": "draft", "exit": 2},
            {"ts": ts_iso, "road": "draft", "exit": 3},
            {"ts": ts_iso, "road": "draft", "exit": 4},
        ],
        now - dt.timedelta(days=1),
    )
    # 3. Open attended add_contact does not leak or block on confidential scope handles; overlap closes at load_book time.
    open_att = commslib.Caller("open:", attended=True, terminal=False, reg=s_reg)
    added_open = commslib.add_contact(sym_book, open_att, name="Guess Buddy", channel="telegram", handle="Sym Buddy")
    reloaded = commslib.load_book(config_dir=sym_cfg, state_dir=st_link / "newbox" / "state", projects_dir=pj_co, reg_path=reg_p)
    check("review2: symlinked ancestors allowed on custody creation, draft exit 2/3 not drafted, open add_contact has no conf oracle",
          (len(salt_sym), added_sym["name"],
           (tally["tried"], tally["drafted"], tally["refused"], tally["not_proved"]),
           added_open["name"],
           commslib.find(reloaded["contacts"], "name", "Guess Buddy", open_att) is None,
           commslib.find(reloaded["contacts"], "name", "Sym Buddy", conf_att) is not None),
          (32, "Sym Buddy", (3, 1, 1, 1), "Guess Buddy", True, True))


def _run_s13_review3_regressions(commslib: Any, box: Path, now: dt.datetime, run_cli: Any) -> None:
    r3 = box / "review3"
    rhm, rcfg, rst, rpj = r3 / "hm", r3 / "cfg", r3 / "st", r3 / "pj"
    rhm.mkdir(parents=True)
    rst.mkdir(parents=True)
    (rcfg / "wharf").mkdir(parents=True)
    (rcfg / "wharf-runs").mkdir(parents=True)
    (rcfg / "comms").mkdir(parents=True)
    (rcfg / "wharf-runs" / "host").write_text("node-a\n", encoding="utf-8")
    init_repo(rpj / "acme", exclude="/.regatta/comms.json\n/.regatta/comms-state/")
    s_reg = {"repos": {"acme": {}}, "scopes": {"acme": {"repos": ["acme"], "confidential": True, "berths": ["node-a"]}}}
    reg_p = rcfg / "wharf" / "repos.json"
    reg_p.write_text(json.dumps(s_reg), encoding="utf-8")
    (rcfg / "comms" / "book.json").write_text(json.dumps({
        "v": 1,
        "accounts": [{"id": "acct-pub", "rig": "gmail", "address": em("me", "pub.example"), "scopes": ["public"], "cap": 5}],
        "contacts": [
            {"name": "Peer Bad Handles", "scopes": ["public"], "handles": ["bad"]},
            {"name": "Target Bad Handles", "scopes": ["public"], "handles": ["bad"]},
            {"name": "Target Null Handles", "scopes": ["public"], "handles": None},
        ],
    }), encoding="utf-8")
    write_scope_book(rpj / "acme", {
        "v": 1, "scope": "acme",
        "accounts": [{"id": "acct-sec", "rig": "gmail", "address": em("sec", "acme.example"), "scopes": ["acme"]}],
        "contacts": [],
    })
    renv = {"HOME": str(rhm), "REGATTA_CONFIG": str(rcfg), "REGATTA_STATE": str(rst), "CLAUDE_REPOS_JSON": str(reg_p)}
    book = commslib.load_book(config_dir=rcfg, state_dir=rst, projects_dir=rpj, home=rhm, reg_path=reg_p)
    conf_c = commslib.Caller("conf:acme", attended=False, reg=s_reg)
    acct_sec = next(a for a in book["accounts"] if a["id"] == "acct-sec")
    srow = commslib.log_send(acct_sec, verb="send", road="auto", exit_code=0, caller=conf_c, ts=now, book=book)
    sends_txt = (rpj / "acme" / ".regatta" / "comms-state" / "comms"
                 / commslib.account_key(acct_sec, state_dir=rst, home=rhm) / "sends.jsonl").read_text(encoding="utf-8")

    # Cf format characters allowed on messenger handles; Cc control chars and mail Cf rejected.
    att_env = {**renv, "CLAUDE_CODE_SESSION_ATTENDED": "1"}
    open_term = commslib.Caller("open:", attended=True, terminal=True, reg=s_reg)
    rc_zwj, _, _ = run_cli(["contact", "add", "Family \U0001f468\u200d\U0001f469", "--channel", "telegram"], cwd=rhm, extra_env=att_env)
    rc_shy, _, _ = run_cli(["contact", "propose", "Al\xadice", "--channel", "whatsapp"], cwd=rhm, extra_env=renv)
    mail_cf_refused = False
    try:
        commslib.comms_state._validate_contact_input("Mail Cf", "mail", em("al\xadice", "pub.example"))
    except commslib.Refused:
        mail_cf_refused = True
    msg_cc_refused = False
    try:
        commslib.comms_state._validate_contact_input("Msg Cc", "imessage", "Al\nice")
    except commslib.Refused:
        msg_cc_refused = True

    # Non-dict handles in book.json never raise AttributeError/TypeError.
    added_mail = commslib.add_contact(book, open_term, name="Clean Mail", channel="mail", handle=em("clean", "pub.example"))
    added_null = commslib.add_contact(book, open_term, name="Target Null Handles", channel="telegram", handle="Target Null Handles")
    bad_target_refused = False
    try:
        commslib.add_contact(book, open_term, name="Target Bad Handles", channel="telegram", handle="Target Bad Handles")
    except commslib.Refused:
        bad_target_refused = True

    # Concurrent record_draft and update_draft_status keep card.json aligned with drafts.jsonl.
    acct_pub = next(a for a in book["accounts"] if a["id"] == "acct-pub")
    d_init = commslib.record_draft(acct_pub, provider_id="p-0", to_names=[], recipients_addrs=[em("u0", "pub.example")],
                                   text="zero", unknown_sender=True, book=book)
    errs: list[Exception] = []
    barrier = threading.Barrier(2)

    def _worker_add() -> None:
        try:
            barrier.wait(timeout=5)
            for idx in range(5):
                commslib.record_draft(acct_pub, provider_id="p-a-%d" % idx, to_names=[],
                                      recipients_addrs=[em("ua", "pub.example")], text="a%d" % idx,
                                      unknown_sender=True, book=book)
        except (commslib.Refused, OSError, ValueError, RuntimeError, threading.BrokenBarrierError) as exc:
            errs.append(exc)

    def _worker_upd() -> None:
        try:
            barrier.wait(timeout=5)
            commslib.update_draft_status(acct_pub, d_init["n"], "sent", book=book)
        except (commslib.Refused, OSError, ValueError, RuntimeError, threading.BrokenBarrierError) as exc:
            errs.append(exc)

    t1, t2 = threading.Thread(target=_worker_add), threading.Thread(target=_worker_upd)
    t1.start()
    t2.start()
    t1.join(timeout=10)
    t2.join(timeout=10)
    pub_cdir = commslib.account_paths(acct_pub, book=book)["comms_state_dir"]
    final_card = json.loads((pub_cdir / "card.json").read_text(encoding="utf-8"))
    actual_waiting = len(commslib.list_drafts(acct_pub, status="waiting", book=book))

    # Loose $REGATTA_STATE/comms directory is counted once, not twice.
    (rst / "comms").chmod(0o755)
    rep_loose = commslib.check_report(commslib.Caller("open:", reg=s_reg), reg_path=reg_p, config_dir=rcfg, home=rhm, env=renv)
    (rst / "comms").chmod(0o700)
    loose_lines = [ln for ln in rep_loose["checks"] if "custody:" in ln]

    check("review3: caller kind logged, Cf messenger handle allowed, malformed handles refused, locked card.json, single comms dir count",
          (srow["caller"], "acme" in sends_txt,
           rc_zwj, rc_shy, mail_cf_refused, msg_cc_refused,
           added_mail["name"], added_null["handles"]["telegram"], bad_target_refused,
           errs, final_card["waiting_drafts"], actual_waiting,
           loose_lines),
          ("conf", False,
           0, 0, True, True,
           "Clean Mail", "Target Null Handles", True,
           [], 5, 5,
           ["FAIL  custody: 1 path fail custody or git ignore"]))


def _run_landing_review_regressions(commslib: Any, box: Path, now: dt.datetime, run_cli: Any) -> None:
    """The S13 landing review's confirmed findings, each as the state that showed it."""
    lr = box / "landing-review"
    lhm, lcfg, lst, lpj = lr / "hm", lr / "cfg", lr / "st", lr / "hm" / "projects"
    for d in (lhm, lst, lcfg / "wharf", lcfg / "wharf-runs", lcfg / "comms"):
        d.mkdir(parents=True)
    (lcfg / "wharf-runs" / "host").write_text("node-a\n", encoding="utf-8")
    for r in ("acme", "beta", "gamma", "open1"):
        init_repo(lpj / r, exclude="/.regatta/comms.json\n/.regatta/comms-state/")
    reg = {"repos": {"acme": {}, "beta": {}, "gamma": {}, "open1": {}},
           "scopes": {"acme": {"repos": ["acme"], "confidential": True, "berths": ["node-a"]},
                      "beta": {"repos": ["beta"], "confidential": True, "berths": ["node-a"]},
                      "gamma": {"repos": ["gamma"], "confidential": True, "berths": ["elsewhere"]},
                      "open1": {"repos": ["open1"]}}}
    reg_p = lcfg / "wharf" / "repos.json"
    reg_p.write_text(json.dumps(reg), encoding="utf-8")
    # The shared book is a link into a folder comms did not make (the overlay's).
    ext = lr / "overlay-share"
    ext.mkdir()
    ext.chmod(0o755)
    (ext / "book.json").write_text(json.dumps({"v": 1, "accounts": [], "contacts": []}), encoding="utf-8")
    (lcfg / "comms" / "book.json").symlink_to(ext / "book.json")
    for sc in ("acme", "beta"):
        write_scope_book(lpj / sc, {
            "v": 1, "scope": sc,
            "accounts": [{"id": "work", "rig": "gmail", "address": em("me", sc + ".example"), "scopes": [sc], "cap": 1}],
            "contacts": [{"name": "Pal " + sc.title(), "scopes": [sc], "send": "auto",
                          "handles": {"mail": em("pal", sc + ".example")}}],
        })
    lenv = {"HOME": str(lhm), "REGATTA_CONFIG": str(lcfg), "REGATTA_STATE": str(lst), "CLAUDE_REPOS_JSON": str(reg_p)}
    kw: dict[str, Any] = {"config_dir": lcfg, "state_dir": lst, "projects_dir": lpj, "home": lhm, "reg_path": reg_p}
    commslib.ensure_salt(lst)
    book = commslib.load_book(**kw)
    work = {a["_file"]: a for a in book["accounts"] if a["id"] == "work"}
    acme_c = commslib.Caller("conf:acme", attended=False, reg=reg)
    acme_att = commslib.Caller("conf:acme", attended=True, reg=reg)

    # Two scopes' accounts of one id keep their own cap and permission: acme is at its cap with no
    # token, beta holds a send token and no sends.
    commslib.log_send(work["acme"], verb="send", road="auto", exit_code=0, caller=acme_c, ts=now, book=book)
    pb = commslib.account_paths(work["beta"], book=book, create=True)
    commslib.comms_state.ensure_dir_0700(pb["rig_state_dir"])
    (pb["rig_state_dir"] / "token.json").write_text(json.dumps({"host": "node-a", "scopes": ["gmail.compose"]}), encoding="utf-8")
    (pb["rig_state_dir"] / "token.json").chmod(0o600)
    book = commslib.load_book(**kw)
    twin = str(commslib.decide(book, acme_c, "send", "work", "Pal Acme"))

    # A draft list a caller keeps in the book is no road past the ledger's hashes.
    book["state"]["drafts"] = [{"n": 1, "account": "work", "to": ["Pal Acme"], "status": "waiting"}]
    kept = str(commslib.decide(book, acme_att, "send-draft", "work", "#1",
                               {"to_addrs": [em("pal", "acme.example")], "text": "edited"}))

    # A malformed header entry is a refusal, never a raise.
    bad_hdr = str(commslib.decide(book, acme_att, "reply", "work", "", {"headers": [["From", "x", "y"]]}))

    # A time stamp that does not read is refused at write, before it can blind the day's count.
    ts_refused = False
    try:
        commslib.log_send(work["acme"], verb="send", road="auto", exit_code=0, caller=acme_c, ts="today", book=book)
    except commslib.Refused:
        ts_refused = True

    # A proposal id the output scrub would hide (a run of digits) is drawn again.
    open_c = commslib.Caller("open:", attended=False, reg=reg)
    draws = iter(["12345678", "abcdef01"])
    rand = commslib.comms_state.secrets
    real_hex = rand.token_hex
    setattr(rand, real_hex.__name__, lambda _n=None: next(draws))
    try:
        prow = commslib.record_proposal(book, open_c, name="Kim Sample", channel="whatsapp", handle="Kim Sample")
    finally:
        setattr(rand, real_hex.__name__, real_hex)

    # A confidential scope's proposal is refused off its berths (R10), so check stays clean.
    rc_off, _, err_off = run_cli(["contact", "propose", "Kim Other", "--channel", "telegram"], cwd=lpj / "gamma", extra_env=lenv)

    # A huge --days is a refusal, not a traceback.
    rc_days, _, err_days = run_cli(["sends", "--report", "--days", "999999999"], cwd=lhm, extra_env=lenv)

    # Editing a linked shared book leaves the link's folder as it was.
    att_env = {**lenv, "CLAUDE_CODE_SESSION_ATTENDED": "1"}
    rc_link, _, _ = run_cli(["contact", "add", "Kim Link", "--channel", "whatsapp"], cwd=lhm, extra_env=att_env)

    # Two confidential scopes may share a checkout until comms keeps something there.
    reg2 = json.loads(json.dumps(reg))
    reg2["scopes"]["legal"] = {"repos": ["gamma"], "confidential": True, "berths": ["node-a"]}
    reg2_p = lcfg / "wharf" / "repos2.json"
    reg2_p.write_text(json.dumps(reg2), encoding="utf-8")
    rc_free, _, _ = run_cli(["accounts"], cwd=lpj / "open1", extra_env={**lenv, "CLAUDE_REPOS_JSON": str(reg2_p)})
    reg2["scopes"]["legal"]["repos"] = ["acme"]
    reg2_p.write_text(json.dumps(reg2), encoding="utf-8")
    rc_held, _, _ = run_cli(["accounts"], cwd=lpj / "open1", extra_env={**lenv, "CLAUDE_REPOS_JSON": str(reg2_p)})

    check("landing review: twin ids, kept draft list, header shape, stamp, proposal id, off-berth, --days, linked book, shared anchor",
          (twin, kept, bad_hdr, ts_refused, prow["id"],
           rc_off, "no berth" in err_off,
           rc_days, "Traceback" in err_days,
           rc_link, ext.stat().st_mode & 0o777, (lcfg / "comms" / "book.json").is_symlink(),
           rc_free, rc_held),
          ("draft", "no such draft", "refused: the message has no single From address", True, "p-abcdef01",
           2, True,
           2, False,
           0, 0o755, True,
           0, 2))

    # Round 2. A write under a checkout two confidential scopes share is refused before anything lands there.
    for r in ("shared", "a2", "b2"):
        init_repo(lpj / r, exclude="/.regatta/comms.json\n/.regatta/comms-state/")
    reg3 = json.loads(json.dumps(reg))
    reg3["repos"].update({"shared": {}, "a2": {}, "b2": {}})
    reg3["scopes"]["sa"] = {"repos": ["shared", "a2"], "confidential": True, "berths": ["node-a"]}
    reg3["scopes"]["sb"] = {"repos": ["shared", "b2"], "confidential": True, "berths": ["node-a"]}
    reg3_p = lcfg / "wharf" / "repos3.json"
    reg3_p.write_text(json.dumps(reg3), encoding="utf-8")
    rc_sh, _, err_sh = run_cli(["contact", "propose", "Kim Probe", "--channel", "whatsapp"], cwd=lpj / "a2",
                               extra_env={**lenv, "CLAUDE_REPOS_JSON": str(reg3_p)})
    sh_clean = not os.path.lexists(lpj / "shared" / ".regatta" / "comms-state")

    # An edit changes the live entry the book showed, never a closed one of the same name before it.
    (ext / "book.json").write_text(json.dumps({"v": 1, "accounts": [], "contacts": [
        {"name": "Sam Twin", "scopes": []},
        {"name": "Sam Twin", "scopes": ["public"], "handles": {"whatsapp": "Sam Twin"}},
    ]}), encoding="utf-8")
    term_c = commslib.Caller("open:", attended=True, terminal=True, reg=reg)
    set_row = commslib.set_contact_send(commslib.load_book(**kw), term_c, name="Sam Twin", send="auto")
    live_send = next(c["send"] for c in commslib.load_book(**kw)["contacts"] if c["name"] == "Sam Twin")
    commslib.remove_contact(commslib.load_book(**kw), term_c, name="Sam Twin")
    left = json.loads((ext / "book.json").read_text(encoding="utf-8"))["contacts"]
    add_closed = ""
    try:
        commslib.add_contact(commslib.load_book(**kw), term_c, name="Sam Twin", channel="telegram", handle="Sam Twin")
    except commslib.Refused as e:
        add_closed = str(e)

    # The proposals table scrubs each cell alone, so an id ending in digits beside a name starting with digits shows.
    draws2 = iter(["abcd1234"])
    setattr(rand, real_hex.__name__, lambda _n=None: next(draws2))
    try:
        commslib.record_proposal(book, open_c, name="567 Team", channel="whatsapp", handle="567 Team")
    finally:
        setattr(rand, real_hex.__name__, real_hex)
    _, out_prop, _ = run_cli(["contacts", "--proposed"], cwd=lhm, extra_env=lenv)

    # A time without a zone is refused, not read as local time.
    naive_refused = False
    try:
        commslib.log_send(work["acme"], verb="send", road="auto", exit_code=0, caller=acme_c,
                          ts=dt.datetime(2026, 12, 5, 23, 30), book=book)  # noqa: DTZ001 the naive time under test
    except commslib.Refused:
        naive_refused = True

    check("landing review round 2: shared anchor write, live entry edits, table cells, naive stamp",
          (rc_sh, sh_clean, set_row["scopes"], live_send, [c.get("scopes") for c in left],
           "other scopes" in add_closed, "p-abcd1234" in out_prop, naive_refused),
          (2, True, ["public"], "auto", [[]], True, True, True))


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
