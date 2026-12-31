#!/usr/bin/env python3
"""imessage-rig's whole list suite (tests/imessage.py) run again after a synthetic apply, scopes first.

imessage.py's cases run on the switched books, and where the book differs (the design,
docs/imessage-book-split-2026-12-22.md, and S4-S11's notes) the book's own case stands in for
the old list's. Who sees which chat in the rarer set-ups is tests/view.py's.
Synthetic stores, registry and checkouts under one scratch root; no network, no app, no real store.
"""
from __future__ import annotations

import fcntl
import json
import os
import pty
import re
import select
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import termios
import time
from pathlib import Path

import imessage as suite

MODULES = Path(__file__).resolve().parents[2]
COMMS = MODULES / "comms" / "bin" / "comms"


def pty_comms(args: list[str], cwd: Path, base_env: dict[str, str]) -> tuple[int, str]:
    """Run comms at a real pty (owner's terminal), draining the master on macOS and Linux."""
    master_fd, slave_fd = pty.openpty()
    env = dict(base_env)
    env.pop("CLAUDE_CODE_SESSION_ATTENDED", None)
    env.pop("REGATTA_UNATTENDED", None)

    def _ctty() -> None:
        os.setsid()
        fcntl.ioctl(slave_fd, termios.TIOCSCTTY, 0)

    proc = subprocess.Popen(
        [sys.executable, str(COMMS), *args],
        cwd=str(cwd),
        env=env,
        stdin=slave_fd,
        stdout=slave_fd,
        stderr=slave_fd,
        preexec_fn=_ctty,
        close_fds=True,
    )
    os.close(slave_fd)
    chunks: list[bytes] = []
    deadline = time.monotonic() + 60.0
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
            elif proc.poll() is not None:
                break
        try:
            proc.wait(timeout=60)  # its output has ended: let it exit by itself, so its own code is read
        except subprocess.TimeoutExpired:
            pass
        if proc.poll() is None:
            proc.kill()
    finally:
        os.close(master_fd)
    rc = proc.wait(timeout=60)
    out = b"".join(chunks).decode("utf-8", "replace").replace("\r\n", "\n")
    suite.transcripts.append(out)
    return rc, out


def _plan_token(out: str) -> str:
    found = re.findall(r"^plan  ([a-z]+)$", out, re.M)
    return found[0] if len(found) == 1 else "none"


def apply_unit(cwd: Path, env: dict[str, str], *answers: str) -> tuple[int, str]:
    _, preview = pty_comms(["migrate", "--rig", "imessage", "--check", *answers], cwd, env)
    token = _plan_token(preview)
    return pty_comms(["migrate", "--rig", "imessage", "--apply", "--plan", token, *answers], cwd, env)


def rollback_unit(cwd: Path, env: dict[str, str], *accept: str) -> tuple[int, str]:
    words = [x for w in accept for x in ("--accept", w)]
    _, preview = pty_comms(["migrate", "--rig", "imessage", "--rollback", "--check", *words], cwd, env)
    token = _plan_token(preview)
    return pty_comms(["migrate", "--rig", "imessage", "--rollback", "--apply", "--plan", token, *words], cwd, env)


def _snapshot(run, repos: dict[str, Path]) -> dict[str, tuple[object, object]]:
    out: dict[str, tuple[object, object]] = {}
    for name, cwd in repos.items():
        rc1, j1, _ = run("chats", "--json", "--limit", "99", cwd=cwd)
        rc2, j2, _ = run("chats", "--unlisted", "--json", cwd=cwd)
        out[name] = ((rc1, [(c["id"], c["name"], c["scope"]) for c in json.loads(j1)] if rc1 == 0 else j1),
                     (rc2, json.loads(j2) if rc2 == 0 else j2))
    return out


def switch_host(
    open_repo: Path,
    acme_repo: Path,
    beta_repo: Path,
    rig_cfg: Path,
    cfgdir: Path,
    env: dict[str, str],
    run,
) -> dict[str, Path]:
    """Switch every unit in imessage.py's host via real comms migrate --apply, scopes first."""
    repos = {"open": open_repo, "acme": acme_repo, "beta": beta_repo}
    old_files = {
        "public": rig_cfg,
        "acme": acme_repo / ".regatta" / "imessage-rig.json",
        "beta": beta_repo / ".regatta" / "imessage-rig.json",
    }
    before = _snapshot(run, repos)
    old_bytes = {k: p.read_bytes() for k, p in old_files.items()}

    rc_early, out_early = apply_unit(open_repo, env, "--drop", "3")
    suite.check("apply refuses public before scopes move",
                (rc_early, "move first" in out_early), (2, True))

    for name, cwd, answers in (
        ("acme", acme_repo, ()),
        ("beta", beta_repo, ()),
        ("public", open_repo, ("--drop", "3")),
    ):
        rc, out = apply_unit(cwd, env, *answers)
        suite.check("synthetic apply %s exits 0" % name, (rc, "on the book" in out), (0, True))

    suite.check("unedited switch keeps identical access for every caller", _snapshot(run, repos), before)
    suite.check("old lists stay untouched after apply", {k: p.read_bytes() for k, p in old_files.items()}, old_bytes)

    books = {
        "public": cfgdir / "comms" / "book.json",
        "acme": acme_repo / ".regatta" / "comms.json",
        "beta": beta_repo / ".regatta" / "comms.json",
        "memory": cfgdir / "comms" / "on-book.json",
    }
    for sname, repo in (("acme", acme_repo), ("beta", beta_repo)):
        mode = books[sname].stat().st_mode & 0o777
        ig = subprocess.run(["git", "-C", str(repo), "check-ignore", "-q", ".regatta/comms.json"],
                            env=env, stdin=subprocess.DEVNULL, timeout=15).returncode
        suite.check("%s book is 0600 and git-excluded" % sname, (mode, ig), (0o600, 0))
    mem = books["memory"].read_text(encoding="utf-8")
    suite.check("host memory records all 3 units without naming scopes",
                (len(json.loads(mem)["imessage"]), "acme" in mem, "beta" in mem), (3, False, False))
    return books


def extra_book_cases(
    T: Path,
    db_file: Path,
    books_dir: Path,
    open_repo: Path,
    acme_repo: Path,
    beta_repo: Path,
    books: dict[str, Path],
    saved_books: dict[str, str],
    base_env: dict[str, str],
    run,
) -> None:
    """Book differences from docs/imessage-book-split-2026-12-22.md and S4-S11's notes."""
    # S4 + design: a listed person's second address is unlisted inside, hidden outside by the card,
    # and shows outside as unlisted once no listed chat of that card is in the store.
    addr_db = T / "second-addr.db"
    addr_db.write_bytes(db_file.read_bytes())
    addr_books = T / "second-addr-books"
    shutil.copytree(books_dir, addr_books)
    sam_mail = "sam.extra" + suite.AT + suite.DOMAIN
    with sqlite3.connect(addr_books / "AddressBook-v22.abcddb") as b:
        b.execute("insert into ZABCDEMAILADDRESS values (2, ?)", (sam_mail,))
    b.close()
    with sqlite3.connect(addr_db) as c:
        c.execute("insert into handle values (61, ?)", (sam_mail,))
        c.execute("insert into chat values (61, 'any;-;61', 45, ?, null, 'iMessage')", (sam_mail,))
        c.execute("insert into chat_handle_join values (61, 61)")
    c.close()
    env_addr = {"IMESSAGE_RIG_DB": str(addr_db), "IMESSAGE_RIG_BOOKS": str(addr_books)}
    acme_listed = {r["id"] for r in json.loads(run("chats", "--json", cwd=acme_repo, **env_addr)[1])}
    acme_unlisted = {r["id"] for r in json.loads(run("chats", "--unlisted", "--json", cwd=acme_repo, **env_addr)[1])["chats"]}
    open_unlisted = {r["id"] for r in json.loads(run("chats", "--unlisted", "--json", **env_addr)[1])["chats"]}
    suite.check("S4: listed person's second address is unlisted inside and hidden outside by card",
                (61 in acme_listed, 61 in acme_unlisted, 61 in open_unlisted), (False, True, False))
    rc_a2, out_a2, _ = run("allow", "#61", cwd=acme_repo, **env_addr)
    suite.check("S4: second address needs its own allow and gets (2)",
                (rc_a2, "allowed Sam Sample (person) in acme as Sam Sample (2)" in out_a2), (0, True))
    books["acme"].write_text(saved_books["acme"])
    books["acme"].chmod(0o600)
    with sqlite3.connect(addr_db) as c:
        c.execute("delete from chat where ROWID = 4")
    c.close()
    open_after = {r["id"] for r in json.loads(run("chats", "--unlisted", "--json", **env_addr)[1])["chats"]}
    suite.check("design: second address shows outside once no listed chat of card is in store", 61 in open_after, True)
    rc_pub, _, _ = run("allow", "#61", "--scope", "public", **env_addr)
    open_pub = {r["id"]: r["scope"] for r in json.loads(run("chats", "--json", **env_addr)[1])}
    suite.check("design: or as public, if listed there", (rc_pub, open_pub.get(61)), (0, "public"))
    books["public"].write_text(saved_books["public"])
    books["public"].chmod(0o600)

    # S6: extra spaces in name/title refused on book; contact name in any case beats another chat's exact title;
    # disallow of a gone chat prints the same line as a present chat (no "no chat carries the name now").
    rc_sp, _, err_sp = run("disallow", " jane  example ")
    suite.check("S6: extra spaces in disallow name not found on book",
                (rc_sp, "no such chat" in err_sp), (2, True))

    case_db = T / "case-title.db"
    case_db.write_bytes(db_file.read_bytes())
    with sqlite3.connect(case_db) as c:
        c.execute("insert into chat values (71, 'any;+;grp_bc_1', 43, 'grp_bc_1', 'Book Club', 'iMessage')")
        c.execute("insert into chat values (72, 'any;+;grp_bc_2', 43, 'grp_bc_2', 'book club', 'iMessage')")
    c.close()
    env_case = {"IMESSAGE_RIG_DB": str(case_db)}
    suite.check("S6 setup: allow Book Club and book club",
                (run("allow", "#71", **env_case)[0], run("allow", "#72", **env_case)[0]), (0, 0))
    rc_d1, out_d1, _ = run("disallow", "book club", **env_case)
    rc_d2, out_d2, _ = run("disallow", "book club", **env_case)
    suite.check("S6: contact name in any case beats exact title, then second disallow takes remaining listed title",
                (rc_d1, "disallowed Book Club (group) from public" in out_d1,
                 rc_d2, "disallowed book club (2) (group) from public" in out_d2),
                (0, True, 0, True))

    gone_db = T / "gone-jane.db"
    gone_db.write_bytes(db_file.read_bytes())
    with sqlite3.connect(gone_db) as c:
        c.execute("delete from chat where ROWID = 2")
    c.close()
    rc_g, out_g, _ = run("disallow", "Jane Example", IMESSAGE_RIG_DB=str(gone_db))
    suite.check("S6: disallow of gone chat prints plain line without main's stale suffix",
                (rc_g, out_g.strip(), "no chat carries" in out_g),
                (0, "disallowed Jane Example (person) from public", False))
    books["public"].write_text(saved_books["public"])
    books["public"].chmod(0o600)

    # S11: full rollback (public first, then scopes) restores old lists and identical access.
    repos = {"open": open_repo, "acme": acme_repo, "beta": beta_repo}
    before_rb = _snapshot(run, repos)
    rc_early_rb, out_early_rb = rollback_unit(acme_repo, base_env)
    suite.check("S11: rollback refuses scope while public is on the book",
                (rc_early_rb, "goes back first" in out_early_rb), (2, True))
    for name, cwd, accept in (("public", open_repo, ("3",)), ("beta", beta_repo, ()), ("acme", acme_repo, ())):
        rc_rb, _ = rollback_unit(cwd, base_env, *accept)
        suite.check("S11: rollback %s exits 0" % name, rc_rb, 0)
    suite.check("S11: after rollback every caller sees identical chats", _snapshot(run, repos), before_rb)
    rc_chk, out_chk, _ = run("check")
    suite.check("S11: after rollback check reads old lists again",
                (rc_chk, "ok    the shared list: 3 entries" in out_chk), (0, True))
    for name, cwd, line in (("acme", acme_repo, "ok    scope acme list: 4 entries"),
                            ("beta", beta_repo, "ok    scope beta list: 2 entries")):
        suite.check("S11: after rollback %s reads its old list again" % name, line in run("check", cwd=cwd)[1], True)
    # Restore switched books for G4 leak scan at end of run_cases.
    for key, text in saved_books.items():
        books[key].write_text(text)
        books[key].chmod(0o600)


def main() -> int:
    scratch = Path(tempfile.mkdtemp(prefix="imessage-book-")).resolve()
    try:
        suite.run_cases(scratch, time.time(), on_book=True)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    print("%d passed, %d failed" % (suite.passed, suite.failed))
    return 1 if suite.failed else 0


if __name__ == "__main__":
    sys.exit(main())
