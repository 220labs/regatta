"""Exclusive per-scope ownership (council-pass-redo S4, lib/scope_owner.py), run by scope-council.sh.

Exercises real flock contention across two OS processes across midnight and log changes, scratch reservation
before creation, token-bound transitions, torn/corrupt records, file and directory sync failures, FD_CLOEXEC
isolation, and refusal before any open. No vendor, model, login or network; any OS.
"""
import errno
import json
import os
import pwd
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

MODULE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(MODULE / "lib"), str(MODULE.parent / "regatta" / "hooks"), str(MODULE.parent / "regatta" / "tests")]
import own_config  # noqa: E402

if not os.environ.get("SCOPE_COUNCIL_T"):
    sys.exit("scope_owner_cases: run it through scope-council.sh, which makes its scratch home and config")
T = Path(os.environ["SCOPE_COUNCIL_T"]).resolve()
own_config.own(str(T), "scope-council.sh")
import scope_owner as so  # noqa: E402

def _birth(pid):
    return "birth-%d" % pid


class OwnerCases(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp(prefix="own-", dir=str(T))).resolve()
        self.addCleanup(shutil.rmtree, str(self.base), True)
        self.state = self.base / "state"
        self.anchor = self.base / "anchor"
        self.anchor.mkdir(mode=0o700)
        # Scratch parent sits under system tmp (/private/tmp or /tmp), outside both $HOME and login_home,
        # even on self-hosted runners whose RUNNER_TEMP/TMPDIR lies inside the runner login's home directory.
        # Restricted builders may supply another writable root, still outside both homes.
        sys_tmp = os.environ.get("TEST_SCOPE_OWNER_TMPDIR") or (
            "/private/tmp" if os.path.isdir("/private/tmp") else "/tmp")
        self.scratch_parent = Path(tempfile.mkdtemp(prefix="aurora-own-scr-", dir=sys_tmp)).resolve()
        self.addCleanup(shutil.rmtree, str(self.scratch_parent), True)

    def _claim(self, scope="alpha", day="2026-12-23", **kw):
        kw.setdefault("state", self.state)
        kw.setdefault("scratch_parent", self.scratch_parent)
        kw.setdefault("birth_fn", _birth)
        return so.claim(scope, self.anchor, day, **kw)

    def test_claim_fields_modes_and_readonly_peek(self):
        self.assertIsNone(so.read_record("alpha", state=self.state))
        self.assertFalse(self.state.exists())  # dry read creates nothing
        old_umask = os.umask(0o002)
        try:
            owner = self._claim(shell_pid=101, supervisor_pid=202)
        finally:
            os.umask(old_umask)
        self.addCleanup(owner.close)
        rec = owner.record
        self.assertEqual(rec["version"], so.SCHEMA_VERSION)
        self.assertEqual(rec["scope"], "alpha")
        self.assertEqual(rec["day"], "2026-12-23")
        self.assertEqual(rec["phase"], "claimed")
        self.assertRegex(rec["token"], r"^[0-9a-f]{32,}$")
        self.assertEqual(rec["shell"], {"pid": 101, "birth": "birth-101"})
        self.assertEqual(rec["supervisor"], {"pid": 202, "birth": "birth-202"})
        self.assertEqual(rec["anchor"]["path"], str(self.anchor))
        self.assertEqual(rec["scratch"]["state"], "reserved")
        self.assertEqual(rec["scratch"]["token"], rec["token"])
        self.assertFalse(os.path.lexists(owner.scratch_root))  # reserved BEFORE creation
        # umask 002 must never weaken private modes
        self.assertEqual(stat.S_IMODE(os.lstat(self.state).st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(os.lstat(owner.lock_path).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.lstat(owner.record_path).st_mode), 0o600)
        self.assertEqual(so.read_record("alpha", state=self.state)["token"], owner.token)
        # case-distinct scopes never collide on case-insensitive disks
        self.assertNotEqual(so.scope_key("Alpha"), so.scope_key("alpha"))
        for bad_scope in ("", "..", "../x", "a/b", "a b", ".dot", "alpha\n"):
            with self.assertRaises(so.OwnerError):
                so.canonical_scope(bad_scope)
        # Live flock contention raises ScopeBusy with record=None (read_record peeks separately)
        with self.assertRaises(so.ScopeBusy) as busy_ctx:
            self._claim(scope="alpha")
        self.assertIsNone(busy_ctx.exception.record)
        self.assertEqual(so.read_record("alpha", state=self.state)["token"], owner.token)

    def test_lock_inode_preserved_and_not_inherited_by_children(self):
        owner = self._claim()
        lock_path = owner.lock_path
        ino1 = (os.lstat(lock_path).st_dev, os.lstat(lock_path).st_ino)
        # Lock FD must have FD_CLOEXEC and not leak to a child process
        self.assertFalse(os.get_inheritable(owner.lock_fd))
        probe = subprocess.run(
            [sys.executable, "-c",
             "import os, sys; fd = int(sys.argv[1])\n"
             "try:\n  os.fstat(fd); sys.exit(9)\n"
             "except OSError:\n  sys.exit(0)\n", str(owner.lock_fd)],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(probe.returncode, 0, probe.stderr)
        owner.retire(owner.token)
        self.assertTrue(lock_path.exists())  # lock file is NEVER unlinked
        self.assertFalse(owner.record_path.exists())
        ino2 = (os.lstat(lock_path).st_dev, os.lstat(lock_path).st_ino)
        self.assertEqual(ino1, ino2)
        again = self._claim(day="2026-12-24")
        self.addCleanup(again.close)
        self.assertEqual((os.lstat(again.lock_path).st_dev, os.lstat(again.lock_path).st_ino), ino1)
        self.assertNotEqual(again.token, owner.token)
        again.retire(again.token)

    def test_reserve_scratch_before_creation_and_validate_confirmation(self):
        # Refuse existing scratch, scratch inside ~, scratch inside anchor, missing parent
        existing = self.scratch_parent / "exists"
        existing.mkdir()
        for bad in (str(existing), str(Path(os.environ["HOME"]) / "in-home"),
                    str(self.anchor / "inside"), str(self.base / "missing" / "run")):
            with self.assertRaises(so.OwnerError):
                self._claim(scratch_root=bad)
        # Symlink parent escaping into ~ is also refused
        home_link = self.scratch_parent / "to-home"
        home_link.symlink_to(os.environ["HOME"])
        with self.assertRaises(so.OwnerError):
            self._claim(scratch_root=str(home_link / "escape"))
        owner = self._claim()
        self.addCleanup(owner.close)
        tok = owner.token
        root = Path(owner.scratch_root)
        self.assertFalse(root.exists())
        # Loose permissions refused
        root.mkdir(mode=0o755)
        os.chmod(root, 0o755)
        with self.assertRaises(so.OwnerError):
            owner.register_scratch(tok)
        os.chmod(root, 0o700)
        # Symlink path and relative path pointing at real root refused
        alias = self.scratch_parent / "alias"
        alias.symlink_to(root)
        with self.assertRaises(so.OwnerError):
            owner.register_scratch(tok, path=alias)
        with self.assertRaises(so.OwnerError):
            owner.register_scratch(tok, path=root.name)
        # Real 0700 dir accepted, blocks retirement until removed and marked
        rec = owner.register_scratch(tok)
        self.assertEqual(rec["scratch"]["state"], "created")
        self.assertEqual(rec["scratch"]["ino"], os.lstat(root).st_ino)
        with self.assertRaises(so.OwnerError):
            owner.retire(tok)
        with self.assertRaises(so.OwnerError):
            owner.mark_scratch_removed(tok)
        root.rmdir()
        rec = owner.mark_scratch_removed(tok)
        self.assertEqual(rec["scratch"]["state"], "removed")
        owner.retire(tok)

    def test_default_scratch_parent_and_login_home_exclusion(self):
        ctmp = self.scratch_parent / "council-tmp"
        ctmp.mkdir(mode=0o700)
        in_home_tmp = Path(os.environ["HOME"]) / "tmp"
        in_home_tmp.mkdir(parents=True, exist_ok=True)
        # COUNCIL_TMP is honored even when TMPDIR lies inside HOME
        with mock.patch.dict(os.environ, {"COUNCIL_TMP": str(ctmp), "TMPDIR": str(in_home_tmp)}, clear=False):
            o1 = so.claim("alpha", self.anchor, "2026-12-23", state=self.state, birth_fn=_birth)
            self.addCleanup(o1.close)
            self.assertEqual(o1.record["scratch"]["parent"], str(ctmp.resolve()))
            o1.retire(o1.token)
        # Without COUNCIL_TMP, default uses /private/tmp or /tmp, never TMPDIR under HOME
        want_tmp = "/private/tmp" if os.path.isdir("/private/tmp") else "/tmp"
        with mock.patch.dict(os.environ, {"TMPDIR": str(in_home_tmp)}, clear=False):
            os.environ.pop("COUNCIL_TMP", None)
            o2 = so.claim("alpha", self.anchor, "2026-12-23", state=self.state, birth_fn=_birth)
            self.addCleanup(o2.close)
            self.assertEqual(o2.record["scratch"]["parent"], os.path.realpath(want_tmp))
            o2.retire(o2.token)
        # Real login home from passwd DB is refused even when HOME is moved elsewhere
        login_home = os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir)
        if os.path.isdir(login_home):
            with self.assertRaises(so.OwnerError):
                self._claim(scratch_root=os.path.join(login_home, "aurora-council-should-fail"))
        # Simulated login home (e.g. self-hosted runner whose TMPDIR sits under login_home): refused under it, allowed under sys tmp
        fake_pw = mock.Mock(pw_dir=str(self.base))
        with mock.patch.object(so.pwd, "getpwuid", return_value=fake_pw):
            with self.assertRaises(so.OwnerError):
                self._claim(scratch_root=str(self.base / "under-login-home"))
            o3 = self._claim()
            self.addCleanup(o3.close)
            o3.retire(o3.token)

    def test_unreadable_parent_and_reserved_scratch_on_disk_refuse_claim_and_retire(self):
        # 1. Reserved scratch already created on disk (e.g. failed register_scratch) blocks retire()
        o1 = self._claim()
        self.addCleanup(o1.close)
        root1 = Path(o1.scratch_root)
        root1.mkdir(mode=0o755)
        os.chmod(root1, 0o755)
        (root1 / "draft.txt").write_text("leftover", encoding="utf-8")
        with self.assertRaises(so.OwnerError):
            o1.register_scratch(o1.token)
        self.assertEqual(o1.record["scratch"]["state"], "reserved")
        with self.assertRaises(so.OwnerError):
            o1.retire(o1.token)
        self.assertIsNotNone(so.read_record("alpha", state=self.state))
        shutil.rmtree(root1)
        o1.retire(o1.token)
        # 2. Mode 0000 parent must not be treated as path absence in _reserve_scratch, mark_scratch_removed, or retire
        locked_parent = self.scratch_parent / "no-exec"
        locked_parent.mkdir(mode=0o700)
        self.addCleanup(lambda: os.chmod(locked_parent, 0o700) if locked_parent.exists() else None)
        o2 = self._claim(scratch_parent=locked_parent)
        self.addCleanup(o2.close)
        root2 = Path(o2.scratch_root)
        root2.mkdir(mode=0o700)
        (root2 / "secret.txt").write_text("keep", encoding="utf-8")
        o2.register_scratch(o2.token)
        os.chmod(locked_parent, 0o000)
        try:
            with self.assertRaises(so.OwnerError):
                o2.mark_scratch_removed(o2.token)
            with self.assertRaises(so.OwnerError):
                o2.retire(o2.token)
            # Also reserving an existing child under a 0000 parent must fail closed
            with self.assertRaises(so.OwnerError):
                self._claim(scope="beta", scratch_root=str(root2))
        finally:
            os.chmod(locked_parent, 0o700)
        shutil.rmtree(root2)
        o2.mark_scratch_removed(o2.token)
        o2.retire(o2.token)

    def test_serialized_lifecycle_intent_registration_debts_and_retirement(self):
        owner = self._claim()
        self.addCleanup(owner.close)
        tok = owner.token
        # Registration without prior intent is refused
        with self.assertRaises(so.OwnerError):
            owner.register_writer(tok, "open", 111)
        with self.assertRaises(so.OwnerError):
            owner.register_worker(tok, "1", 222)
        with self.assertRaises(so.OwnerError):
            owner.register_pen(tok, starter_pid=333, session_id="s1")
        # Full serialized lifecycle
        owner.set_phase(tok, "opening")
        owner.record_writer_intent(tok, "open", detail="evolve open")
        with self.assertRaises(so.OwnerError):
            owner.record_writer_intent(tok, "open")  # never clobber an active writer
        with self.assertRaises(so.OwnerError):
            owner.retire(tok)  # active writer intent
        owner.register_writer(tok, "open", 111, pgid=111)
        rec = owner.register_writer(tok, "open", 111)  # omitting pgid preserves persisted pgid
        self.assertEqual(rec["writers"]["open"]["pgid"], 111)
        owner.finish_writer(tok, "open", state="done")
        with self.assertRaises(so.OwnerError):
            owner.register_writer(tok, "open", 112)  # terminal writer cannot be reopened without new intent
        owner.set_phase(tok, "arms")
        box = self.scratch_parent / "box1"
        box.mkdir(mode=0o700)
        owner.record_worker_intent(tok, "1", harness="agy", model="m1", user="u1", box=box)  # Path accepted
        bad_box = self.scratch_parent / "box-link"
        bad_box.symlink_to(box)
        with self.assertRaises(so.OwnerError):
            owner.register_worker(tok, "1", 222, pgid=222, box=str(bad_box))
        with self.assertRaises(so.OwnerError):
            owner.register_worker(tok, "1", 222, pgid=222, box=str(bad_box) + "/")  # trailing-slash symlink refused
        rec = owner.register_worker(tok, "1", 222, pgid=222, detached_groups=[225, 223, 225])  # intent box validated
        self.assertEqual(rec["workers"]["1"]["detached_groups"], [223, 225])
        self.assertEqual(rec["workers"]["1"]["box_ino"], os.lstat(box).st_ino)
        rec = owner.register_worker(tok, "1", 222, detached_groups=[229])  # preserves pgid=222
        self.assertEqual(rec["workers"]["1"]["pgid"], 222)
        self.assertEqual(rec["workers"]["1"]["detached_groups"], [223, 225, 229])
        # Updating box to a nonexistent path clears stale box_dev/box_ino
        rec = owner.register_worker(tok, "1", 222, box=self.scratch_parent / "missing-box")
        self.assertIsNone(rec["workers"]["1"]["box_dev"])
        self.assertIsNone(rec["workers"]["1"]["box_ino"])
        # Intent-supplied symlink, ELOOP, and 0000 parent box are all refused on register_worker
        owner.record_worker_intent(tok, "2", box=bad_box)
        with self.assertRaises(so.OwnerError):
            owner.register_worker(tok, "2", 224)
        loop_a, loop_b = self.scratch_parent / "loop-a", self.scratch_parent / "loop-b"
        loop_a.symlink_to(loop_b)
        loop_b.symlink_to(loop_a)
        with self.assertRaises(so.OwnerError):
            owner.register_worker(tok, "2", 224, box=loop_a / "child")
        if os.geteuid() != 0:
            noexec = self.scratch_parent / "noexec-box"
            noexec.mkdir(mode=0o700)
            self.addCleanup(lambda: os.chmod(noexec, 0o700) if noexec.exists() else None)
            os.chmod(noexec, 0o000)
            try:
                with self.assertRaises(so.OwnerError):
                    owner.register_worker(tok, "2", 224, box=noexec / "sub")
            finally:
                os.chmod(noexec, 0o700)
        owner.finish_worker(tok, "2", state="done")
        with self.assertRaises(so.OwnerError):
            owner.record_worker_intent(tok, "1")  # never clobber an active worker
        with self.assertRaises(so.OwnerError):
            owner.retire(tok)  # active worker
        owner.finish_worker(tok, "1", state="done", outcome={"paper": "ok"})
        with self.assertRaises(so.OwnerError):
            owner.register_worker(tok, "1", 225)  # terminal worker cannot be reopened without new intent
        owner.set_phase(tok, "pen")
        owner.record_pen_intent(tok, "aurora-alpha-attempt-1", harness="agy", model="m1")
        with self.assertRaises(so.OwnerError):
            owner.record_pen_intent(tok, "aurora-alpha-attempt-2")  # never clobber an active pen
        owner.register_pen(tok, starter_pid=333, starter_pgid=333, state="starting")
        rec = owner.register_pen(tok, session_id="sess-1", pid=334, pgid=334, state="running")
        self.assertEqual(rec["pen"]["attempt_name"], "aurora-alpha-attempt-1")
        self.assertEqual(rec["pen"]["session_id"], "sess-1")
        with self.assertRaises(so.OwnerError):
            owner.retire(tok)  # active pen
        owner.finish_pen(tok, state="done", outcome={"rc": 0})
        with self.assertRaises(so.OwnerError):
            owner.register_pen(tok, pid=335)  # terminal pen cannot be reopened without new intent
        owner.record_debt(tok, "box-1", "box", str(box), reason="retry", dev=os.lstat(box).st_dev, ino=os.lstat(box).st_ino)
        with self.assertRaises(so.OwnerError):
            owner.retire(tok)  # debt remains
        owner.clear_debt(tok, "box-1")
        owner.set_phase(tok, "retiring")
        owner.retire(tok)
        self.assertIsNone(so.read_record("alpha", state=self.state))

    def test_uncertain_handles_cannot_be_reopened_or_retired(self):
        # Record all three intents before any becomes uncertain, then test blocking behavior
        owner = self._claim()
        self.addCleanup(owner.close)
        tok = owner.token
        owner.record_writer_intent(tok, "open")
        owner.register_writer(tok, "open", 101, pgid=101)
        owner.record_worker_intent(tok, "1")
        owner.register_worker(tok, "1", 202, pgid=202)
        owner.record_pen_intent(tok, "att-u")
        owner.register_pen(tok, starter_pid=303, state="starting")
        owner.finish_worker(tok, "1", state="uncertain")
        # Once any handle is uncertain, NO further starts (worker, pen, or writer) are permitted
        with self.assertRaises(so.OwnerError):
            owner.record_worker_intent(tok, "2")
        with self.assertRaises(so.OwnerError):
            owner.record_pen_intent(tok, "att-2")
        with self.assertRaises(so.OwnerError):
            owner.record_writer_intent(tok, "backstop")
        owner.finish_writer(tok, "open", state="uncertain")
        owner.finish_pen(tok, state="uncertain")
        # Uncertain handles cannot be re-registered or overwritten to done/stopped
        for call in (
            lambda: owner.register_writer(tok, "open", 109),
            lambda: owner.register_worker(tok, "1", 209),
            lambda: owner.register_pen(tok, pid=309),
            lambda: owner.finish_writer(tok, "open", state="done"),
            lambda: owner.finish_worker(tok, "1", state="done"),
            lambda: owner.finish_pen(tok, state="done"),
            lambda: owner.retire(tok),
        ):
            with self.assertRaises(so.OwnerError):
                call()
        # Terminal stopped/done handles also cannot be overwritten to done
        o2 = self._claim(scope="beta")
        self.addCleanup(o2.close)
        t2 = o2.token
        o2.record_worker_intent(t2, "1")
        o2.register_worker(t2, "1", 210)
        o2.finish_worker(t2, "1", state="stopped")
        with self.assertRaises(so.OwnerError):
            o2.finish_worker(t2, "1", state="done")
        o2.retire(t2)

    def test_follow_up_registration_preserves_birth_and_rejects_identity_replacement(self):
        births = {111: "b-writer-111", 222: "b-worker-222", 333: "b-starter-333", 334: "b-pen-334"}
        owner = self._claim(birth_fn=lambda p: births.get(p))
        self.addCleanup(owner.close)
        tok = owner.token
        box_real = self.scratch_parent / "box-real"
        box_real.mkdir(mode=0o700)
        orig_ino = os.lstat(box_real).st_ino
        owner.record_writer_intent(tok, "open")
        owner.register_writer(tok, "open", 111, pgid=111)
        owner.record_worker_intent(tok, "1", user="arm1", box=box_real)
        owner.register_worker(tok, "1", 222, pgid=222)
        owner.record_pen_intent(tok, "att-1")
        owner.register_pen(tok, starter_pid=333, starter_pgid=333, state="starting")
        owner.register_pen(tok, session_id="sess-1", pid=334, state="running")
        # Transient blank ps (birth_fn returning None) on follow-up must preserve persisted births
        births.clear()
        rec = owner.register_writer(tok, "open", 111, pgid=111)
        self.assertEqual(rec["writers"]["open"]["birth"], "b-writer-111")
        self.assertEqual(rec["writers"]["open"]["pgid"], 111)
        rec = owner.register_worker(tok, "1", 222, pgid=222, user="arm1", detached_groups=[250])
        self.assertEqual(rec["workers"]["1"]["birth"], "b-worker-222")
        self.assertEqual(rec["workers"]["1"]["pgid"], 222)
        self.assertEqual(rec["workers"]["1"]["user"], "arm1")
        self.assertEqual(rec["workers"]["1"]["box_ino"], orig_ino)
        rec = owner.register_pen(tok, starter_pid=333, starter_pgid=333, pid=334, pgid=334, state="running")
        self.assertEqual(rec["pen"]["starter_birth"], "b-starter-333")
        self.assertEqual(rec["pen"]["starter_pgid"], 333)
        self.assertEqual(rec["pen"]["birth"], "b-pen-334")
        self.assertEqual(rec["pen"]["pgid"], 334)
        # Idempotent repeat of pen pgid succeeds
        rec = owner.register_pen(tok, pid=334, pgid=334, state="running")
        self.assertEqual(rec["pen"]["pgid"], 334)
        # Replacing live pid / pgid / user / starter_pid / starter_pgid / session_id or regressing pen state is refused
        for call in (
            lambda: owner.register_writer(tok, "open", 199),
            lambda: owner.register_writer(tok, "open", 111, pgid=999),
            lambda: owner.register_worker(tok, "1", 299),
            lambda: owner.register_worker(tok, "1", 222, pgid=888),
            lambda: owner.register_worker(tok, "1", 222, user="arm2"),
            lambda: owner.register_pen(tok, starter_pid=399, state="running"),
            lambda: owner.register_pen(tok, starter_pgid=777, state="running"),
            lambda: owner.register_pen(tok, pid=398, state="running"),
            lambda: owner.register_pen(tok, pgid=666, state="running"),
            lambda: owner.register_pen(tok, session_id="sess-2", state="running"),
            lambda: owner.register_pen(tok, state="starting"),
        ):
            with self.assertRaises(so.OwnerError):
                call()
        self.assertEqual(owner.record["writers"]["open"]["pgid"], 111)
        self.assertEqual(owner.record["workers"]["1"]["pgid"], 222)
        self.assertEqual(owner.record["workers"]["1"]["user"], "arm1")
        self.assertEqual(owner.record["pen"]["starter_pgid"], 333)
        self.assertEqual(owner.record["pen"]["pgid"], 334)
        # Follow-up register_worker with box=None refuses swapped inode or vanished box
        box_moved = self.scratch_parent / "box-moved"
        box_real.rename(box_moved)
        with self.assertRaises(so.OwnerError):
            owner.register_worker(tok, "1", 222, detached_groups=[251])
        box_real.mkdir(mode=0o700)  # brand new inode at old path
        with self.assertRaises(so.OwnerError):
            owner.register_worker(tok, "1", 222, detached_groups=[252])
        self.assertEqual(owner.record["workers"]["1"]["box_ino"], orig_ino)
        # Pen active states require identity and reject orphaned/malformed births
        o2 = self._claim(scope="beta")
        self.addCleanup(o2.close)
        t2 = o2.token
        o2.record_pen_intent(t2, "att-bad")
        for call in (
            lambda: o2.register_pen(t2, state="starting"),
            lambda: o2.register_pen(t2, state="running"),
            lambda: o2.register_pen(t2, state="running", session_id="s1", birth="b1"),
            lambda: o2.register_pen(t2, state="running", session_id="s1", starter_birth=123),
            lambda: o2.register_pen(t2, state="running", pid=400, birth=""),
        ):
            with self.assertRaises(so.OwnerError):
                call()
        o2.finish_pen(t2, state="failed")
        o2.retire(t2)

    def test_swapped_scratch_parent_and_symlink_ancestor_refuse_lifecycle(self):
        # 1. Swapped scratch.parent must be refused by mark_scratch_removed and retire
        parent_holder = self.scratch_parent / "holder"
        parent_holder.mkdir(mode=0o700)
        real_parent = parent_holder / "real-p"
        real_parent.mkdir(mode=0o700)
        o1 = self._claim(scratch_parent=real_parent)
        self.addCleanup(o1.close)
        s1 = Path(o1.scratch_root)
        s1.mkdir(mode=0o700)
        (s1 / "secret.txt").write_text("keep", encoding="utf-8")
        o1.register_scratch(o1.token)
        moved_parent = parent_holder / "moved-p"
        real_parent.rename(moved_parent)
        real_parent.mkdir(mode=0o700)  # empty decoy at original path
        with self.assertRaises(so.OwnerError):
            o1.mark_scratch_removed(o1.token)
        with self.assertRaises(so.OwnerError):
            o1.retire(o1.token)
        real_parent.rmdir()
        moved_parent.rename(real_parent)
        shutil.rmtree(s1)
        o1.mark_scratch_removed(o1.token)
        o1.retire(o1.token)
        # 2. Replacing an ancestor of scratch.parent with a symlink is refused by register_scratch/retire
        anc = self.scratch_parent / "anc"
        sub = anc / "p"
        sub.mkdir(parents=True, mode=0o700)
        o2 = self._claim(scratch_parent=sub)
        self.addCleanup(o2.close)
        s2 = Path(o2.scratch_root)
        s2.mkdir(mode=0o700)
        anc_moved = self.scratch_parent / "anc-moved"
        anc.rename(anc_moved)
        anc.symlink_to(anc_moved)
        with self.assertRaises(so.OwnerError):
            o2.register_scratch(o2.token)
        with self.assertRaises(so.OwnerError):
            o2.retire(o2.token)
        anc.unlink()
        anc_moved.rename(anc)
        s2.rmdir()
        o2.retire(o2.token)

    def test_box_and_debt_path_traversal_symlink_ancestor_and_json_limits(self):
        owner = self._claim()
        self.addCleanup(owner.close)
        tok = owner.token
        sub = self.scratch_parent / "sub"
        sub.mkdir(mode=0o700)
        sym_parent = self.scratch_parent / "sym-parent"
        sym_parent.symlink_to(self.base)
        # Traversal, root, trailing-slash, symlinked ancestor, and home/anchor overlap boxes are refused
        home_wrap = self.scratch_parent / "home-wrap"
        nested_home = home_wrap / "myhome"
        nested_home.mkdir(parents=True, mode=0o700)
        for bad_box in (
            "/",
            str(sub) + "/",
            str(sub) + "/../sub",
            str(self.anchor),
            str(self.anchor / "in-anchor"),
            str(self.anchor.parent),
            str(Path(os.environ["HOME"]) / "in-home"),
        ):
            with self.assertRaises(so.OwnerError):
                owner.record_worker_intent(tok, "bad", box=bad_box)
        with mock.patch.dict(os.environ, {"HOME": str(nested_home)}, clear=False):
            with self.assertRaises(so.OwnerError):
                owner.record_worker_intent(tok, "bad-wrap", box=str(home_wrap))
        self.assertEqual(owner.record["workers"], {})
        self.assertEqual(so.read_record("alpha", state=self.state)["workers"], {})
        owner.record_worker_intent(tok, "1")
        for bad_box in (
            str(sym_parent / "anchor"),
            str(self.anchor / "in-anchor"),
            str(Path(os.environ["HOME"]) / "in-home"),
            str(sub) + "/../sub",
            "/",
        ):
            with self.assertRaises(so.OwnerError):
                owner.register_worker(tok, "1", 222, box=bad_box)
        # Enclosing ancestor of $HOME is refused on register_worker too
        with mock.patch.dict(os.environ, {"HOME": str(nested_home)}, clear=False):
            with self.assertRaises(so.OwnerError):
                owner.register_worker(tok, "1", 222, box=str(home_wrap))
        # Oversized payload, non-JSON values, NaN, cyclic/over-deep nesting, and dumps RecursionError
        # fail BEFORE replace and leave the live OwnerClaim and disk intact (even with created scratch)
        sroot = Path(owner.scratch_root)
        sroot.mkdir(mode=0o700)
        owner.register_scratch(tok)
        owner.register_worker(tok, "1", 222)
        deep = "leaf"
        for _ in range(so.MAX_JSON_DEPTH + 10):
            deep = [deep]
        mid_deep = "leaf"
        for _ in range(500):
            mid_deep = [mid_deep]
        cyc = []
        cyc.append(cyc)
        for bad_payload in ({"log": "x" * so.MAX_RECORD_BYTES}, deep, mid_deep, cyc):
            with self.assertRaises(so.OwnerError):
                owner.finish_worker(tok, "1", state="done", outcome=bad_payload)
        with mock.patch.object(so.json, "dumps", side_effect=RecursionError("deep")):
            with self.assertRaises(so.OwnerError):
                owner.finish_worker(tok, "1", state="done", outcome={"k": 1})
        with self.assertRaises(so.OwnerError):
            owner.record_writer_intent(tok, "w-bad", detail=Path("/tmp/x"))
        with self.assertRaises(so.OwnerError):
            owner.record_writer_intent(tok, "w-nan", detail=float("nan"))
        self.assertEqual(owner.record["workers"]["1"]["state"], "running")
        self.assertEqual(so.read_record("alpha", state=self.state)["workers"]["1"]["state"], "running")
        # detached_groups validates raw element types before deduplication/sorting (no bool/float/TypeError leaks)
        for bad_dg in ([1, True], [222, 222.0], [100, "200"], [1, "bad"], [[1]], None, 123, "123", b"123"):
            with self.assertRaises(so.OwnerError):
                owner.register_worker(tok, "1", 222, detached_groups=bad_dg)
            if bad_dg is not None:
                with self.assertRaises(so.OwnerError):
                    owner.finish_worker(tok, "1", state="done", detached_groups=bad_dg)
        # Debt path/parent/user/uid, anchor/home overlap, and no-link validation
        sym_anchor = self.scratch_parent / "sym-anchor"
        sym_anchor.symlink_to(self.anchor)
        dangling_sym = self.scratch_parent / "dangling-debt"
        dangling_sym.symlink_to(self.scratch_parent / "does-not-exist-target")
        for kw in (
            dict(path="/"),
            dict(path=str(sub) + "/"),
            dict(path=str(sub) + "/../sub"),
            dict(path=str(self.anchor)),
            dict(path=str(self.anchor / "dreams")),
            dict(path=str(self.anchor.parent)),
            dict(path=str(Path(os.environ["HOME"]))),
            dict(path=str(Path(os.environ["HOME"]) / "sub")),
            dict(path=str(sym_anchor)),
            dict(path=str(dangling_sym)),
            dict(path=str(sym_parent / "child")),
            dict(path=str(sub), parent="/etc"),
            dict(path=str(sub), parent=str(sub)),
            dict(path=str(sub), uid=-1),
            dict(path=str(sub), user=""),
            dict(path=str(sub), user=123),
        ):
            with self.assertRaises(so.OwnerError):
                owner.record_debt(tok, "d1", "box", **kw)
        with mock.patch.dict(os.environ, {"HOME": str(nested_home)}, clear=False):
            with self.assertRaises(so.OwnerError):
                owner.record_debt(tok, "d-wrap", "box", str(home_wrap))
        # Symlinked HOME: enclosing parent of symlinked HOME is refused for scratch, worker box, and debt
        sym_home_wrap = self.scratch_parent / "sym-home-wrap"
        sym_home_wrap.mkdir(mode=0o700)
        real_home_target = self.scratch_parent / "real-home-target"
        real_home_target.mkdir(mode=0o700)
        sym_home = sym_home_wrap / "myhome"
        sym_home.symlink_to(real_home_target)
        with mock.patch.dict(os.environ, {"HOME": str(sym_home)}, clear=False):
            with self.assertRaises(so.OwnerError):
                self._claim(scope="sym-home-scr", scratch_root=str(sym_home / "scr"))
            with self.assertRaises(so.OwnerError):
                owner.record_worker_intent(tok, "sym-h", box=str(sym_home_wrap))
            with self.assertRaises(so.OwnerError):
                owner.register_worker(tok, "1", 222, box=str(sym_home_wrap))
            with self.assertRaises(so.OwnerError):
                owner.record_debt(tok, "d-sym-h", "box", str(sym_home_wrap))
        future_home_wrap = self.scratch_parent / "future-home-wrap"
        with mock.patch.dict(os.environ, {"HOME": str(future_home_wrap / "myhome")}, clear=False):
            with self.assertRaises(so.OwnerError):
                self._claim(scope="future-home-scr", scratch_root=str(future_home_wrap))
        # Relative HOME does not falsely treat CWD as a home folder when state is explicit
        orig_cwd = os.getcwd()
        os.chdir(str(self.scratch_parent))
        try:
            with mock.patch.dict(os.environ, {"HOME": "."}, clear=False):
                rel_h_owner = self._claim(scope="rel-home-ok", scratch_parent=self.scratch_parent)
                self.addCleanup(rel_h_owner.close)
                rel_h_owner.retire(rel_h_owner.token)
        finally:
            os.chdir(orig_cwd)
        # External state_dir outside HOME, login_home, and anchor cannot overlap scratch, worker box, or debt
        ext_state_wrap = self.scratch_parent / "ext-state-wrap"
        ext_state = ext_state_wrap / "ext-state"
        ext_scr = self.scratch_parent / "ext-scr"
        ext_scr.mkdir(mode=0o700)
        ext_owner = self._claim(scope="ext-st", state=ext_state, scratch_parent=ext_scr)
        self.addCleanup(ext_owner.close)
        ext_tok = ext_owner.token
        with self.assertRaises(so.OwnerError):
            self._claim(scope="ext-st-2", state=ext_state, scratch_root=str(ext_state / "sub-scratch"))
        with self.assertRaises(so.OwnerError):
            self._claim(scope="ext-st-3", state=ext_state, scratch_parent=ext_state)
        for bad_st_path in (str(ext_state), str(ext_state / "sub"), str(ext_state_wrap)):
            with self.assertRaises(so.OwnerError):
                ext_owner.record_worker_intent(ext_tok, "bad-st", box=bad_st_path)
        ext_owner.record_worker_intent(ext_tok, "ok-st")
        for bad_st_path in (str(ext_state), str(ext_state / "sub"), str(ext_state_wrap)):
            with self.assertRaises(so.OwnerError):
                ext_owner.register_worker(ext_tok, "ok-st", 223, box=bad_st_path)
        for bad_debt_path in (str(ext_state), str(ext_state / "sub"), str(ext_state_wrap),
                              str(ext_owner.lock_path), str(ext_owner.record_path)):
            with self.assertRaises(so.OwnerError):
                ext_owner.record_debt(ext_tok, "d-st", "box", bad_debt_path)
        ext_owner.finish_worker(ext_tok, "ok-st", state="done")
        ext_owner.retire(ext_tok)
        if os.geteuid() != 0:
            noexec_debt = self.scratch_parent / "noexec-debt"
            noexec_debt.mkdir(mode=0o700)
            self.addCleanup(lambda: os.chmod(noexec_debt, 0o700) if noexec_debt.exists() else None)
            os.chmod(noexec_debt, 0o000)
            try:
                with self.assertRaises(so.OwnerError):
                    owner.record_debt(tok, "d-noexec", "box", str(noexec_debt / "sub"))
            finally:
                os.chmod(noexec_debt, 0o700)
        owner.record_debt(tok, "d-ok", "box", str(sub), parent=str(self.scratch_parent), user="u1")
        owner.clear_debt(tok, "d-ok")
        owner.finish_worker(tok, "1", state="done")
        sroot.rmdir()
        owner.mark_scratch_removed(tok)
        owner.retire(tok)

    def test_home_and_state_symlink_ancestors_and_dotdot_resolution(self):
        owner = self._claim()
        self.addCleanup(owner.close)
        tok = owner.token
        owner.record_worker_intent(tok, "1")
        # 1. HOME with '..' after a symlink resolves in kernel order (never lexical normpath)
        dir_a = self.scratch_parent / "dir-a"
        dir_b = self.scratch_parent / "dir-b"
        sub_b = dir_b / "sub"
        sub_b_child = sub_b / "child"
        sub_b_child.mkdir(parents=True, mode=0o700)
        real_home = dir_b / "myhome"
        real_home.mkdir(mode=0o700)
        dir_a.mkdir(mode=0o700)
        (dir_a / "link").symlink_to(sub_b)
        sib_a = dir_a / "sibling-a"
        sib_a.mkdir(mode=0o700)
        sib_b = dir_b / "sibling-b"
        sib_b.mkdir(mode=0o700)
        dotdot_home = os.path.join(str(dir_a), "link", "..", "myhome")
        with mock.patch.dict(os.environ, {"HOME": dotdot_home}, clear=False):
            with self.assertRaises(so.OwnerError):
                self._claim(scope="dd-scr", scratch_root=str(real_home / "evil-scr"))
            for bad_path in (str(real_home), str(real_home / "sub"), str(dir_b), str(sub_b), str(dir_a), str(dir_a / "link")):
                with self.assertRaises(so.OwnerError):
                    owner.record_worker_intent(tok, "dd-bad", box=bad_path)
                with self.assertRaises(so.OwnerError):
                    owner.register_worker(tok, "1", 222, box=bad_path)
                with self.assertRaises(so.OwnerError):
                    owner.record_debt(tok, "d-dd", "box", bad_path)
            # Siblings beside dir-a/link and real_home, plus children inside exited dir-b/sub, remain permitted
            for ok_path in (str(sib_a), str(sib_b), str(sub_b_child)):
                owner.record_debt(tok, "d-dd-ok", "box", ok_path)
                owner.clear_debt(tok, "d-dd-ok")
            owner.register_worker(tok, "1", 222, box=str(sub_b_child))
            # Default state_dir under dotdot HOME resolves to real_home, not dir-a/myhome
            os.environ.pop("AURORA_OWNER_STATE", None)
            os.environ.pop("REGATTA_STATE", None)
            dd_state = so.state_dir()
            self.assertEqual(os.path.realpath(str(dd_state)),
                             str(real_home / ".local" / "state" / "regatta" / "aurora" / "scope-owners"))
        # 2. Chained symlinks and /tmp prefix on HOME protect every traversed symlink without rejecting siblings
        real_root = self.scratch_parent / "real-root"
        real_root.mkdir(mode=0o700)
        link_root = self.scratch_parent / "link-root"
        link_root.symlink_to(real_root)
        home_wrap = real_root / "home-wrap"
        home_wrap.mkdir(mode=0o700)
        home_target = self.scratch_parent / "home-target"
        (home_target / "myhome").mkdir(parents=True, mode=0o700)
        (home_wrap / "midlink").symlink_to(home_target)
        chained_home = os.path.join(str(link_root), "home-wrap", "midlink", "myhome")
        root_sib = real_root / "sibling-box"
        root_sib.mkdir(mode=0o700)
        with mock.patch.dict(os.environ, {"HOME": chained_home}, clear=False):
            for bad_path in (str(home_wrap), str(home_wrap / "midlink"), str(link_root),
                             str(home_target), str(home_target / "myhome"), str(home_target / "myhome" / "sub")):
                with self.assertRaises(so.OwnerError):
                    owner.record_worker_intent(tok, "ch-bad", box=bad_path)
                with self.assertRaises(so.OwnerError):
                    owner.register_worker(tok, "1", 222, box=bad_path)
                with self.assertRaises(so.OwnerError):
                    owner.record_debt(tok, "d-ch", "box", bad_path)
            # Sibling under real_root (analogous to sibling under /private/tmp on macOS) is allowed
            owner.record_debt(tok, "d-ch-sib", "box", str(root_sib))
            owner.clear_debt(tok, "d-ch-sib")
        # Also test via /tmp prefix directly (on macOS /tmp -> /private/tmp is itself a leading symlink)
        tmp_rel = os.path.relpath(str(self.scratch_parent), os.path.realpath("/tmp"))
        if not tmp_rel.startswith(".."):
            tmp_home = os.path.join("/tmp", tmp_rel, "real-root", "home-wrap", "midlink", "myhome")
            with mock.patch.dict(os.environ, {"HOME": tmp_home}, clear=False):
                with self.assertRaises(so.OwnerError):
                    owner.record_worker_intent(tok, "tmp-h-bad", box=str(home_wrap))
                with self.assertRaises(so.OwnerError):
                    owner.register_worker(tok, "1", 222, box=str(home_wrap))
                with self.assertRaises(so.OwnerError):
                    owner.record_debt(tok, "d-tmp-h", "box", str(home_wrap))
                owner.record_debt(tok, "d-tmp-sib", "box", str(root_sib))
                owner.clear_debt(tok, "d-tmp-sib")
        # 3. Chained symlinks, /tmp prefix, and '..' after symlink on state_dir protect every traversed symlink
        st_wrap = real_root / "st-wrap"
        st_wrap.mkdir(mode=0o700)
        st_target = self.scratch_parent / "st-target"
        st_target.mkdir(mode=0o700)
        (st_wrap / "stlink").symlink_to(st_target)
        chained_state = os.path.join(str(link_root), "st-wrap", "stlink", "ext-state")
        st_scr = real_root / "st-scr"
        st_scr.mkdir(mode=0o700)
        st_owner = self._claim(scope="st-chain", state=chained_state, scratch_parent=st_scr)
        self.addCleanup(st_owner.close)
        st_tok = st_owner.token
        st_owner.record_worker_intent(st_tok, "1")
        for bad_path in (str(st_wrap), str(st_wrap / "stlink"), str(link_root),
                         str(st_target), str(st_target / "ext-state"), str(st_target / "ext-state" / "sub")):
            with self.assertRaises(so.OwnerError):
                st_owner.record_worker_intent(st_tok, "st-bad", box=bad_path)
            with self.assertRaises(so.OwnerError):
                st_owner.register_worker(st_tok, "1", 223, box=bad_path)
            with self.assertRaises(so.OwnerError):
                st_owner.record_debt(st_tok, "d-st-ch", "box", bad_path)
        # Sibling under real_root is still allowed
        st_owner.register_worker(st_tok, "1", 223, box=str(root_sib))
        st_owner.record_debt(st_tok, "d-st-sib", "box", str(root_sib))
        st_owner.clear_debt(st_tok, "d-st-sib")
        st_owner.finish_worker(st_tok, "1", state="done")
        st_owner.retire(st_tok)
        if not tmp_rel.startswith(".."):
            tmp_state = os.path.join("/tmp", tmp_rel, "real-root", "st-wrap", "stlink", "ext-state")
            tmp_st_owner = self._claim(scope="st-tmp", state=tmp_state, scratch_parent=st_scr)
            self.addCleanup(tmp_st_owner.close)
            t_tok = tmp_st_owner.token
            tmp_st_owner.record_worker_intent(t_tok, "1")
            for call in (
                lambda: tmp_st_owner.record_worker_intent(t_tok, "t-bad", box=str(st_wrap)),
                lambda: tmp_st_owner.register_worker(t_tok, "1", 224, box=str(st_wrap)),
                lambda: tmp_st_owner.record_debt(t_tok, "d-tmp-st", "box", str(st_wrap)),
            ):
                with self.assertRaises(so.OwnerError):
                    call()
            tmp_st_owner.record_debt(t_tok, "d-tmp-st-ok", "box", str(root_sib))
            tmp_st_owner.clear_debt(t_tok, "d-tmp-st-ok")
            tmp_st_owner.finish_worker(t_tok, "1", state="done")
            tmp_st_owner.retire(t_tok)
        dotdot_state = os.path.join(str(dir_a), "link", "..", "dd-state")
        dd_st_owner = self._claim(scope="st-dd", state=dotdot_state, scratch_parent=st_scr)
        self.addCleanup(dd_st_owner.close)
        dd_tok = dd_st_owner.token
        dd_st_owner.record_worker_intent(dd_tok, "1")
        for bad_path in (str(dir_b / "dd-state"), str(dir_b), str(sub_b), str(dir_a), str(dir_a / "link")):
            with self.assertRaises(so.OwnerError):
                dd_st_owner.record_worker_intent(dd_tok, "dd-st-bad", box=bad_path)
            with self.assertRaises(so.OwnerError):
                dd_st_owner.register_worker(dd_tok, "1", 225, box=bad_path)
            with self.assertRaises(so.OwnerError):
                dd_st_owner.record_debt(dd_tok, "d-dd-st", "box", bad_path)
        for ok_path in (str(sib_a), str(sib_b), str(sub_b_child)):
            dd_st_owner.record_debt(dd_tok, "d-dd-st-ok", "box", ok_path)
            dd_st_owner.clear_debt(dd_tok, "d-dd-st-ok")
        dd_st_owner.register_worker(dd_tok, "1", 225, box=str(sub_b_child))
        dd_st_owner.finish_worker(dd_tok, "1", state="done")
        dd_st_owner.retire(dd_tok)
        # Relative state="../my-state" retains '<cwd>/..' in lock.state_dir and must protect the exited cwd
        rel_wrap = self.scratch_parent / "rel-st-wrap"
        work_dir = rel_wrap / "work"
        work_child = work_dir / "child"
        work_child.mkdir(parents=True, mode=0o700)
        work_sib = rel_wrap / "work-sib"
        work_sib.mkdir(mode=0o700)
        orig_cwd = os.getcwd()
        os.chdir(str(work_dir))
        try:
            rel_dd_owner = self._claim(scope="st-rel-dd", state=os.path.join("..", "my-state"), scratch_parent=st_scr)
        finally:
            os.chdir(orig_cwd)
        self.addCleanup(rel_dd_owner.close)
        rel_tok = rel_dd_owner.token
        rel_dd_owner.record_worker_intent(rel_tok, "1")
        for bad_path in (str(work_dir), str(rel_wrap), str(rel_wrap / "my-state"), str(rel_wrap / "my-state" / "sub")):
            with self.assertRaises(so.OwnerError):
                rel_dd_owner.record_worker_intent(rel_tok, "rel-dd-bad", box=bad_path)
            with self.assertRaises(so.OwnerError):
                rel_dd_owner.register_worker(rel_tok, "1", 226, box=bad_path)
            with self.assertRaises(so.OwnerError):
                rel_dd_owner.record_debt(rel_tok, "d-rel-dd", "box", bad_path)
        for ok_path in (str(work_child), str(work_sib)):
            rel_dd_owner.record_debt(rel_tok, "d-rel-dd-ok", "box", ok_path)
            rel_dd_owner.clear_debt(rel_tok, "d-rel-dd-ok")
        rel_dd_owner.register_worker(rel_tok, "1", 226, box=str(work_child))
        rel_dd_owner.finish_worker(rel_tok, "1", state="done")
        rel_dd_owner.retire(rel_tok)
        # 4. Symlink loop in HOME terminates cleanly, blocks enclosing wrap/loop, and allows unrelated siblings
        loop_wrap = self.scratch_parent / "loop-home-wrap"
        loop_wrap.mkdir(mode=0o700)
        la, lb = loop_wrap / "la", loop_wrap / "lb"
        la.symlink_to(lb)
        lb.symlink_to(la)
        with mock.patch.dict(os.environ, {"HOME": str(la / "myhome")}, clear=False):
            for bad_path in (str(loop_wrap), str(la / "myhome"), str(lb / "myhome")):
                with self.assertRaises(so.OwnerError):
                    owner.record_worker_intent(tok, "loop-bad", box=bad_path)
                with self.assertRaises(so.OwnerError):
                    owner.record_debt(tok, "d-loop", "box", bad_path)
            owner.record_debt(tok, "d-loop-ok", "box", str(root_sib))
            owner.clear_debt(tok, "d-loop-ok")
        owner.finish_worker(tok, "1", state="done")
        owner.retire(tok)

    def test_unreadable_home_and_state_links_refuse_before_writing(self):
        wrap = self.scratch_parent / "guard-wrap"
        wrap.mkdir(mode=0o700)
        target = self.scratch_parent / "guard-target"
        guarded = target / "data"
        guarded.mkdir(parents=True, mode=0o700)
        link = wrap / "link"
        link.symlink_to(target)
        through_link = str(link / "data")
        candidate = str(guarded / "candidate")
        sibling = self.scratch_parent / "sibling"
        sibling.mkdir(mode=0o700)
        real_readlink = os.readlink

        for source in ("home", "state"):
            for failure in (errno.EACCES, errno.EIO, errno.ENOTDIR):
                with self.subTest(source=source, failure=failure):
                    state_root = self.state if source == "home" else through_link
                    env = {"HOME": through_link} if source == "home" else {}
                    scope = "read-%s-%d" % (source, failure)
                    with mock.patch.dict(os.environ, env):
                        owner = self._claim(scope=scope, state=state_root)
                        self.addCleanup(owner.close)
                        tok = owner.token
                        owner.record_worker_intent(tok, "1")
                        before = owner.record_path.read_bytes()
                        record = owner.record

                        def unreadable(path, *args, **kwargs):
                            if os.fspath(path) == str(link):
                                raise OSError(failure, "injected path inspection failure")
                            return real_readlink(path, *args, **kwargs)

                        with mock.patch.object(so.os, "readlink", side_effect=unreadable):
                            for operation in (
                                lambda: owner.record_worker_intent(tok, "bad", box=candidate),
                                lambda: owner.register_worker(tok, "1", 222, box=candidate),
                                lambda: owner.record_debt(tok, "bad-debt", "box", candidate),
                            ):
                                with self.assertRaisesRegex(so.OwnerError, "cannot inspect ownership path"):
                                    operation()
                                self.assertEqual(owner.record_path.read_bytes(), before)
                                self.assertEqual(owner.record, record)
                            with self.assertRaisesRegex(so.OwnerError, "cannot inspect ownership path"):
                                unexpected = self._claim(scope=scope + "-new", state=state_root,
                                                         scratch_root=candidate)
                                self.addCleanup(unexpected.close)
                            self.assertIsNone(so.read_record(scope + "-new", state=state_root))

                        # Once the lookup works, a sibling remains a valid disposable target.
                        owner.register_worker(tok, "1", 222, box=sibling)
                        owner.record_debt(tok, "ok-debt", "box", sibling)
                        owner.clear_debt(tok, "ok-debt")
                        owner.finish_worker(tok, "1", state="done")
                        owner.retire(tok)

    def test_case_aliases_of_protected_directories_refuse_before_writing(self):
        protected = {}
        for name in ("Home", "Anchor", "State"):
            protected[name] = self.scratch_parent / (name + "Wrap") / name
            protected[name].mkdir(parents=True, mode=0o700)
            (protected[name].parent / "sibling").mkdir(mode=0o700)
        real_stat, real_lstat = os.stat, os.lstat
        prefixes = [str(p) for p in protected.values()] + [str(p.parent) for p in protected.values()]

        def actual_case(path):
            if isinstance(path, (str, os.PathLike)):
                text = os.fspath(path)
                for prefix in prefixes:
                    if text.casefold() == prefix.casefold() or text.casefold().startswith(prefix.casefold() + os.sep):
                        return prefix + text[len(prefix):]
            return path

        # Model case-insensitive lookup, retaining realpath's original spelling and real inode identities.
        with mock.patch.dict(os.environ, {"HOME": str(protected["Home"])}):
            owner = so.claim("aliases", protected["Anchor"], "2026-12-23", state=protected["State"],
                             scratch_parent=self.scratch_parent, birth_fn=_birth)
            self.addCleanup(owner.close)
            tok = owner.token
            owner.record_worker_intent(tok, "1")
            before, record = owner.record_path.read_bytes(), owner.record
            with mock.patch.object(so.os, "stat", side_effect=lambda p, *a, **k: real_stat(actual_case(p), *a, **k)), \
                    mock.patch.object(so.os, "lstat", side_effect=lambda p, *a, **k: real_lstat(actual_case(p), *a, **k)):
                for name, path in protected.items():
                    reason = {"Home": "home folder", "Anchor": "anchor", "State": "owner state dir"}[name]
                    alias = path.with_name(path.name.swapcase())
                    enclosing = path.parent.with_name(path.parent.name.swapcase())
                    for candidate in (alias, alias / "future" / "child", enclosing):
                        with self.subTest(protected=name, candidate=str(candidate)):
                            for operation in (
                                lambda: owner.record_worker_intent(tok, "bad", box=candidate),
                                lambda: owner.register_worker(tok, "1", 222, box=candidate),
                                lambda: owner.record_debt(tok, "bad", "box", candidate),
                            ):
                                with self.assertRaisesRegex(so.OwnerError, reason):
                                    operation()
                                self.assertEqual(owner.record_path.read_bytes(), before)
                                self.assertEqual(owner.record, record)
                    with self.subTest(reservation=name):
                        with self.assertRaisesRegex(so.OwnerError, reason):
                            unexpected = so.claim("alias-" + name, protected["Anchor"], "2026-12-23",
                                                  state=protected["State"], scratch_root=alias / "reserved", birth_fn=_birth)
                            self.addCleanup(unexpected.close)
                        self.assertIsNone(so.read_record("alias-" + name, state=protected["State"]))
                # A future HOME still protects its existing ancestors, including their case aliases.
                with mock.patch.dict(os.environ, {"HOME": str(protected["Home"] / "future-home")}):
                    with self.assertRaisesRegex(so.OwnerError, "home folder"):
                        owner.record_worker_intent(tok, "future", box=protected["Home"].with_name("hOME"))
                for path in protected.values():
                    sibling = path.parent.with_name(path.parent.name.swapcase()) / "sibling"
                    owner.register_worker(tok, "1", 222, box=sibling)
                    owner.record_debt(tok, "ok", "box", sibling)
                    owner.clear_debt(tok, "ok")
            # On a case-sensitive filesystem a distinct directory differing only in case remains eligible.
            separate = protected["Home"].with_name("hOME")
            separate.mkdir(mode=0o700, exist_ok=True)
            if os.path.samefile(separate, protected["Home"]):
                with self.assertRaisesRegex(so.OwnerError, "home folder"):
                    owner.record_worker_intent(tok, "case-control", box=separate)
            else:
                owner.record_worker_intent(tok, "case-control", box=separate)

    def test_aliases_of_a_home_that_does_not_exist_yet_refuse_before_writing(self):
        parent = self.scratch_parent / "Parent"
        other = self.scratch_parent / "other"
        for made in (parent, parent / "sibling", other):
            made.mkdir(mode=0o700)
        alias = parent.with_name("pARENT")
        real_stat, real_lstat = os.stat, os.lstat
        entries = {}  # what the modelled volume finds at a spelling: a real directory, or None for nothing

        def looked_up(real):
            def lookup(path, *args, **kwargs):
                if isinstance(path, (str, os.PathLike)):
                    text = os.fspath(path)
                    for spelled, found in entries.items():
                        if text == str(spelled) or text.startswith(str(spelled) + os.sep):
                            if found is None:
                                raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), text)
                            path = str(found) + text[len(str(spelled)):]
                            break
                return real(path, *args, **kwargs)
            return lookup

        owner = self._claim()
        self.addCleanup(owner.close)
        tok = owner.token
        owner.record_worker_intent(tok, "1")

        def authorizations(scope, candidate):
            def reserve():
                made = self._claim(scope=scope, scratch_root=candidate)
                self.addCleanup(made.close)
                made.retire(made.token)
            return {
                "claim": reserve,
                "intent": lambda: owner.record_worker_intent(tok, "2", box=candidate),
                "register": lambda: owner.register_worker(tok, "1", 222, box=candidate),
                "debt": lambda: owner.record_debt(tok, "d", "box", candidate),
            }

        def refused(scope, candidate, claimable=True):
            before, record = owner.record_path.read_bytes(), owner.record
            for name, operation in authorizations(scope, candidate).items():
                if name == "claim" and not claimable:  # its parent does not exist, refused before any overlap check
                    continue
                with self.subTest(refused=str(candidate), operation=name):
                    with self.assertRaisesRegex(so.OwnerError, "overlaps a home folder"):
                        operation()
                    self.assertEqual(owner.record_path.read_bytes(), before)
                    self.assertEqual(owner.record, record)
                    self.assertIsNone(so.read_record(scope, state=self.state))

        def allowed(scope, candidate, claimable=True):
            for name, operation in authorizations(scope, candidate).items():
                if name == "claim" and not claimable:  # it exists, and a reservation is only for a path that does not
                    continue
                with self.subTest(allowed=str(candidate), operation=name):
                    operation()
            owner.clear_debt(tok, "d")
            owner.finish_worker(tok, "2", state="done")

        with mock.patch.object(so.os, "stat", side_effect=looked_up(real_stat)), \
                mock.patch.object(so.os, "lstat", side_effect=looked_up(real_lstat)):
            # One directory under both spellings of the parent, as a case-insensitive volume finds it. The home's own
            # name is composed, so its decomposed spelling is an alias too.
            entries.update({alias: parent})
            with mock.patch.dict(os.environ, {"HOME": str(parent / "Futur\u00e9")}):
                refused("both-cases", alias / "fUTUR\u00c9")
                refused("parent-case", alias / "Futur\u00e9")
                refused("leaf-case", parent / "fUTUR\u00c9")
                refused("leaf-form", parent / "Future\u0301")
                refused("inside", alias / "fUTUR\u00c9" / "box", claimable=False)
                allowed("sibling", alias / "Futur\u00e9-2")
                allowed("existing-sibling", alias / "sibling", claimable=False)
            with mock.patch.dict(os.environ, {"HOME": str(parent / "Future" / "Home")}):
                refused("encloses", alias / "fUTURE")
                allowed("beside", alias / "fUTURE" / "Other", claimable=False)
            # A case-sensitive volume: the other spelling of the parent, then of the leaf, is a directory of its own.
            entries.clear()
            entries.update({alias: other, parent / "Future": None, parent / "fUTURE": parent / "sibling"})
            with mock.patch.dict(os.environ, {"HOME": str(parent / "Future")}):
                allowed("other-parent", alias / "Future")
                allowed("other-leaf", parent / "fUTURE", claimable=False)
                refused("exact", parent / "Future")
        # The disk this runs on, whichever kind it is; a name of its own, as worker 1 holds the modelled box's inode.
        (parent / "lATER").mkdir(mode=0o700)
        with mock.patch.dict(os.environ, {"HOME": str(parent / "Later")}):
            on_disk = refused if os.path.lexists(parent / "Later") else allowed
            on_disk("on-disk", parent / "lATER", claimable=False)

    def test_passwd_read_errors_refuse_every_path_authorization(self):
        owner = self._claim()
        self.addCleanup(owner.close)
        tok = owner.token
        owner.record_worker_intent(tok, "1")
        before, record = owner.record_path.read_bytes(), owner.record
        candidate = self.scratch_parent / "future"
        for failure in (errno.EIO, errno.EACCES):
            with self.subTest(failure=failure), mock.patch.object(
                    so.pwd, "getpwuid", side_effect=OSError(failure, "injected passwd read failure")):
                for operation in (
                    lambda: owner.record_worker_intent(tok, "bad", box=candidate),
                    lambda: owner.register_worker(tok, "1", 222, box=candidate),
                    lambda: owner.record_debt(tok, "bad", "box", candidate),
                ):
                    with self.assertRaisesRegex(so.OwnerError, "cannot read login home"):
                        operation()
                    self.assertEqual(owner.record_path.read_bytes(), before)
                    self.assertEqual(owner.record, record)
                with self.assertRaisesRegex(so.OwnerError, "cannot read login home"):
                    unexpected = self._claim(scope="passwd-new", scratch_root=candidate)
                    self.addCleanup(unexpected.close)
                self.assertIsNone(so.read_record("passwd-new", state=self.state))
        # A UID with no passwd entry is still supported; a failed read is a separate case.
        with mock.patch.object(so.pwd, "getpwuid", side_effect=KeyError("no entry")):
            owner.record_worker_intent(tok, "no-entry", box=candidate)

    def test_stale_tokens_and_external_record_mismatch(self):
        owner = self._claim()
        self.addCleanup(owner.close)
        tok1 = owner.token
        wrong = "f" * 32
        if wrong == tok1:
            wrong = "e" * 32
        before = owner.record_path.read_text(encoding="utf-8")
        for call in (
            lambda: owner.set_phase(wrong, "opening"),
            lambda: owner.register_scratch(wrong),
            lambda: owner.mark_scratch_removed(wrong),
            lambda: owner.record_writer_intent(wrong, "open"),
            lambda: owner.record_worker_intent(wrong, "1"),
            lambda: owner.record_pen_intent(wrong, "att"),
            lambda: owner.record_debt(wrong, "d1", "scratch", "/tmp/x"),
            lambda: owner.retire(wrong),
        ):
            with self.assertRaises(so.StaleToken):
                call()
        self.assertEqual(owner.record_path.read_text(encoding="utf-8"), before)
        owner.retire(tok1)
        # After retirement, tok1 is stale on the old handle and on a fresh claim
        with self.assertRaises(so.StaleToken):
            owner.set_phase(tok1, "opening")
        owner2 = self._claim(day="2026-12-24")
        self.addCleanup(owner2.close)
        with self.assertRaises(so.StaleToken):
            owner2.set_phase(tok1, "opening")
        # Externally deleted record on disk is detected as stale without clobbering
        owner2.record_path.unlink()
        with self.assertRaises(so.StaleToken):
            owner2.set_phase(owner2.token, "opening")
        self.assertFalse(owner2.record_path.exists())

    def test_torn_writes_and_corrupt_records_refuse_before_open(self):
        _, _, rec_path = so.paths("alpha", state=self.state)
        self.state.mkdir(mode=0o700, parents=True)
        valid = self._claim()
        good_doc = valid.record
        valid.retire(valid.token)
        # Leftover temp file beside absent/valid record does not break claim
        (self.state / ".owner-leftover.tmp").write_text("{partial", encoding="utf-8")
        ok = self._claim()
        ok.retire(ok.token)
        pen_base = {"state": "intent", "attempt_name": "a1", "starter_pid": None, "starter_pgid": None,
                    "starter_birth": None, "session_id": None, "pid": None, "pgid": None, "birth": None}
        # Bad payloads all fail closed as CorruptRecord and never invoke open
        bad_payloads = [
            b"",
            b'{"version": 1, "scope":',
            b"\xff\xfe\x00bad",
            b"[]",
            json.dumps(dict(good_doc, version=2)).encode(),
            json.dumps(dict(good_doc, version=True)).encode(),
            json.dumps(dict(good_doc, scope="other")).encode(),
            json.dumps(dict(good_doc, token=("a" * 32) + "\n", scratch=dict(good_doc["scratch"], token=("a" * 32) + "\n"))).encode(),
            json.dumps(dict(good_doc, shell={"pid": 101})).encode(),
            json.dumps(dict(good_doc, supervisor={"pid": 202})).encode(),
            json.dumps(dict(good_doc, anchor=dict(good_doc["anchor"], path=str(self.base / "other" / ".." / "anchor")))).encode(),
            json.dumps(dict(good_doc, anchor=dict(good_doc["anchor"], path=str(self.anchor) + "/"))).encode(),
            json.dumps(dict(good_doc, anchor=dict(good_doc["anchor"], path="/"))).encode(),
            json.dumps(dict(good_doc, scratch=dict(good_doc["scratch"], token="0" * 32))).encode(),
            json.dumps(dict(good_doc, scratch=dict(good_doc["scratch"], root="/etc/passwd"))).encode(),
            json.dumps(dict(good_doc, scratch=dict(good_doc["scratch"], parent="/tmp/a/..", root="/tmp/a/../b"))).encode(),
            json.dumps(dict(good_doc, scratch=dict(good_doc["scratch"], dev=1, ino=None))).encode(),
            json.dumps(dict(good_doc, scratch={k: v for k, v in good_doc["scratch"].items() if k not in ("dev", "ino")})).encode(),
            json.dumps(dict(good_doc, scratch=dict(good_doc["scratch"], root=str(self.anchor), parent=str(self.anchor.parent)))).encode(),
            json.dumps(dict(good_doc, scratch=dict(good_doc["scratch"], root=str(self.anchor / "dreams"), parent=str(self.anchor)))).encode(),
            json.dumps(dict(good_doc, scratch=dict(good_doc["scratch"], root=str(self.anchor.parent), parent=str(self.anchor.parent.parent)))).encode(),
            json.dumps(dict(good_doc, writers={"": {"state": "intent", "pid": None, "birth": None, "pgid": None}})).encode(),
            json.dumps(dict(good_doc, writers={"open": "bad"})).encode(),
            json.dumps(dict(good_doc, writers={"open": {"state": "intent"}})).encode(),
            json.dumps(dict(good_doc, writers={"open": {"state": "intent", "pid": None, "pgid": None, "birth": "orphan"}})).encode(),
            json.dumps(dict(good_doc, writers={"open": {"state": "running", "pid": None, "birth": None, "pgid": None}})).encode(),
            json.dumps(dict(good_doc, writers={"open": {"state": "done", "pid": 1, "birth": "", "pgid": None}})).encode(),
            json.dumps(dict(good_doc, workers={"": {"state": "intent", "pid": None, "birth": None, "pgid": None, "detached_groups": []}})).encode(),
            json.dumps(dict(good_doc, workers={"1": {"state": "intent", "detached_groups": []}})).encode(),
            json.dumps(dict(good_doc, workers={"1": {"state": "intent", "pid": None, "pgid": None, "birth": "orphan", "detached_groups": []}})).encode(),
            json.dumps(dict(good_doc, workers={"1": {"state": "running", "pid": None, "birth": None, "pgid": None, "detached_groups": []}})).encode(),
            json.dumps(dict(good_doc, workers={"1": {"state": "done", "pid": 1, "birth": 999, "pgid": None, "detached_groups": []}})).encode(),
            json.dumps(dict(good_doc, workers={"1": {"state": "done", "pid": 1, "birth": None, "pgid": None, "detached_groups": [], "box": None, "box_dev": 1, "box_ino": 2}})).encode(),
            json.dumps(dict(good_doc, workers={"1": {"state": "done", "pid": 1, "birth": None, "pgid": None, "detached_groups": [], "box": "/tmp/x", "box_dev": 1, "box_ino": None}})).encode(),
            json.dumps(dict(good_doc, workers={"1": {"state": "done", "pid": 1, "birth": None, "pgid": None, "detached_groups": [], "box": "/"}})).encode(),
            json.dumps(dict(good_doc, workers={"1": {"state": "done", "pid": 1, "birth": None, "pgid": None, "detached_groups": [], "box": "/tmp/a/../b"}})).encode(),
            json.dumps(dict(good_doc, workers={"1": {"state": "done", "pid": 1, "birth": None, "pgid": None, "detached_groups": [], "box": "/tmp/x/"}})).encode(),
            json.dumps(dict(good_doc, workers={"1": {"state": "done", "pid": 1, "birth": None, "pgid": None, "detached_groups": [], "box": str(self.anchor)}})).encode(),
            json.dumps(dict(good_doc, workers={"1": {"state": "done", "pid": 1, "birth": None, "pgid": None, "detached_groups": [], "box": str(self.anchor / "dreams")}})).encode(),
            json.dumps(dict(good_doc, workers={"1": {"state": "done", "pid": 1, "birth": None, "pgid": None, "detached_groups": [], "box": str(self.anchor.parent)}})).encode(),
            json.dumps(dict(good_doc, pen={"state": "intent", "attempt_name": "a1"})).encode(),
            json.dumps(dict(good_doc, pen=dict(pen_base, starter_birth="orphan"))).encode(),
            json.dumps(dict(good_doc, pen=dict(pen_base, birth="orphan"))).encode(),
            json.dumps(dict(good_doc, pen=dict(pen_base, starter_pid=1, starter_birth=""))).encode(),
            json.dumps(dict(good_doc, pen=dict(pen_base, state="starting"))).encode(),
            json.dumps(dict(good_doc, pen=dict(pen_base, state="running"))).encode(),
            json.dumps(dict(good_doc, pen=dict(pen_base, state="running", session_id=""))).encode(),
            json.dumps(dict(good_doc, debts=["not-a-dict"])).encode(),
            json.dumps(dict(good_doc, debts=[{"id": "", "token": good_doc["token"], "kind": "box", "path": "/tmp/x", "uid": 0}])).encode(),
            json.dumps(dict(good_doc, debts=[{"id": "d1", "token": good_doc["token"], "kind": "box", "path": "rel/path", "uid": 0}])).encode(),
            json.dumps(dict(good_doc, debts=[{"id": "d1", "token": good_doc["token"], "kind": "box", "path": "/", "uid": 0}])).encode(),
            json.dumps(dict(good_doc, debts=[{"id": "d1", "token": good_doc["token"], "kind": "box", "path": "/tmp/a/../b", "uid": 0}])).encode(),
            json.dumps(dict(good_doc, debts=[{"id": "d1", "token": good_doc["token"], "kind": "box", "path": "/tmp/x/", "uid": 0}])).encode(),
            json.dumps(dict(good_doc, debts=[{"id": "d1", "token": good_doc["token"], "kind": "box", "path": str(self.anchor), "uid": 0}])).encode(),
            json.dumps(dict(good_doc, debts=[{"id": "d1", "token": good_doc["token"], "kind": "box", "path": str(self.anchor / "dreams"), "uid": 0}])).encode(),
            json.dumps(dict(good_doc, debts=[{"id": "d1", "token": good_doc["token"], "kind": "box", "path": str(self.anchor.parent), "uid": 0}])).encode(),
            json.dumps(dict(good_doc, debts=[{"id": "d1", "token": good_doc["token"], "kind": "box", "path": "/tmp/x", "uid": -1}])).encode(),
            json.dumps(dict(good_doc, debts=[{"id": "d1", "token": good_doc["token"], "kind": "box", "path": "/tmp/x", "uid": 0, "user": ""}])).encode(),
            json.dumps(dict(good_doc, debts=[{"id": "d1", "token": good_doc["token"], "kind": "box", "path": "/tmp/x", "uid": 0, "parent": "/etc"}])).encode(),
            json.dumps(dict(good_doc, debts=[{"id": "d1", "token": good_doc["token"], "kind": "box", "path": "/tmp/x", "uid": 0, "dev": 1, "ino": None}])).encode(),
            json.dumps(dict(good_doc, debts=[{"id": "d1", "token": good_doc["token"], "kind": "box", "path": "/tmp/x", "uid": 0, "parent": "rel"}])).encode(),
            json.dumps(dict(good_doc, debts=[{"id": "d1", "token": good_doc["token"]}])).encode(),
            # Non-standard JSON constants (NaN / Infinity / -Infinity) must fail closed as CorruptRecord
            json.dumps(dict(good_doc, writers={"open": {"state": "intent", "pid": None, "pgid": None, "birth": None, "detail": float("nan")}}), allow_nan=True).encode(),
            json.dumps(dict(good_doc, workers={"1": {"state": "done", "pid": 1, "pgid": None, "birth": None, "detached_groups": [], "outcome": float("inf")}}), allow_nan=True).encode(),
            json.dumps(dict(good_doc, debts=[{"id": "d1", "token": good_doc["token"], "kind": "box", "path": str(self.scratch_parent / "b"), "uid": 0, "reason": float("-inf")}]), allow_nan=True).encode(),
        ]
        for payload in bad_payloads:
            rec_path.write_bytes(payload)
            opened = []
            with self.assertRaises(so.CorruptRecord):
                so.read_record("alpha", state=self.state)
            with self.assertRaises(so.CorruptRecord):
                self._claim()
                opened.append("open")
            self.assertEqual(opened, [])
        rec_path.unlink()
        # Symlink, directory, and FIFO at record path all fail closed without hanging
        target = self.base / "target.json"
        target.write_text(json.dumps(good_doc), encoding="utf-8")
        rec_path.symlink_to(target)
        with self.assertRaises(so.CorruptRecord):
            self._claim()
        rec_path.unlink()
        rec_path.mkdir()
        with self.assertRaises(so.CorruptRecord):
            self._claim()
        rec_path.rmdir()
        os.mkfifo(str(rec_path))
        with self.assertRaises(so.CorruptRecord):
            self._claim()
        rec_path.unlink()
        # Decoder RecursionError and on-disk records exceeding MAX_JSON_DEPTH fail closed as CorruptRecord
        deep_outcome = "x"
        for _ in range(so.MAX_JSON_DEPTH + 5):
            deep_outcome = [deep_outcome]
        deep_doc = dict(good_doc, workers={"1": {
            "slot": "1", "state": "done", "harness": None, "model": None, "pid": 1, "birth": None,
            "pgid": None, "detached_groups": [], "user": None, "box": None, "box_dev": None, "box_ino": None,
            "outcome": deep_outcome,
        }})
        rec_path.write_text(json.dumps(deep_doc), encoding="utf-8")
        with self.assertRaises(so.CorruptRecord):
            so.read_record("alpha", state=self.state)
        rec_path.write_text(json.dumps(good_doc), encoding="utf-8")
        with mock.patch.object(so.json, "loads", side_effect=RecursionError("deep")):
            with self.assertRaises(so.CorruptRecord):
                so.read_record("alpha", state=self.state)

    def test_sync_failures_preserve_atomicity_and_refuse_before_open(self):
        # 1. File fsync failure on claim leaves no record, no tmp, no open
        opened = []
        with mock.patch.object(so, "_fsync_fd", side_effect=OSError(errno.EIO, "disk full")):
            with self.assertRaises(so.PersistError):
                self._claim()
                opened.append("open")
        self.assertEqual(opened, [])
        self.assertIsNone(so.read_record("alpha", state=self.state))
        self.assertEqual(list(self.state.glob(".owner-*.tmp")), [])
        # 2. Dir fsync failure on claim rolls back unconfirmed brand-new record and refuses before open
        with mock.patch.object(so, "_sync_dir", side_effect=OSError(errno.EIO, "dir sync fail")):
            with self.assertRaises(so.PersistError):
                self._claim()
                opened.append("open")
        self.assertEqual(opened, [])
        self.assertIsNone(so.read_record("alpha", state=self.state))
        # 3. File fsync failure on update leaves prior durable record untouched
        owner = self._claim()
        self.addCleanup(owner.close)
        before = owner.record_path.read_text(encoding="utf-8")
        with mock.patch.object(so, "_fsync_fd", side_effect=OSError(errno.EIO, "io")):
            with self.assertRaises(so.PersistError):
                owner.record_worker_intent(owner.token, "1", harness="agy", model="m1")
        self.assertEqual(owner.record_path.read_text(encoding="utf-8"), before)
        self.assertEqual(owner.record["workers"], {})
        self.assertEqual(list(self.state.glob(".owner-*.tmp")), [])
        # 4. Dir fsync failure on update raises PersistError(replaced=True), keeps self.record synced with disk, and sync() confirms durability
        with mock.patch.object(so, "_sync_dir", side_effect=OSError(errno.EIO, "dir io")):
            with self.assertRaises(so.PersistError) as ctx:
                owner.set_phase(owner.token, "opening")
        self.assertTrue(ctx.exception.replaced)
        self.assertEqual(owner.record["phase"], "opening")
        self.assertEqual(so.read_record("alpha", state=self.state)["phase"], "opening")
        synced = owner.sync(owner.token)
        self.assertEqual(synced["phase"], "opening")
        # Same for record_worker_intent: disk and memory stay consistent so caller sees intent on disk
        with mock.patch.object(so, "_sync_dir", side_effect=OSError(errno.EIO, "dir io")):
            with self.assertRaises(so.PersistError) as ctx2:
                owner.record_worker_intent(owner.token, "1", harness="agy", model="m1")
        self.assertTrue(ctx2.exception.replaced)
        self.assertEqual(owner.record["workers"]["1"]["state"], "intent")
        self.assertEqual(so.read_record("alpha", state=self.state)["workers"]["1"]["state"], "intent")
        owner.sync(owner.token)
        owner.finish_worker(owner.token, "1", state="done")
        # 5. Dir fsync failure on retire raises PersistError (no false settled), and retry completes cleanly
        with mock.patch.object(so, "_sync_dir", side_effect=OSError(errno.EIO, "retire dir io")):
            with self.assertRaises(so.PersistError):
                owner.retire(owner.token)
        self.assertIsNotNone(owner.lock_fd)
        with self.assertRaises(so.StaleToken):
            owner.set_phase(owner.token, "opening")
        owner.retire(owner.token)
        self.assertIsNone(owner.lock_fd)

    def test_state_dir_precedence_and_symlink_lock_refusal(self):
        with mock.patch.dict(os.environ, {"WEEKLY_LOG_DIR": "/tmp/logs-a", "AURORA_OWNER_STATE": str(self.base / "a")}, clear=False):
            p1 = so.state_dir()
        with mock.patch.dict(os.environ, {"WEEKLY_LOG_DIR": "/tmp/logs-b", "AURORA_OWNER_STATE": str(self.base / "a")}, clear=False):
            p2 = so.state_dir()
        self.assertEqual(p1, p2)
        self.assertEqual(p1, self.base / "a")
        with mock.patch.dict(os.environ, {"REGATTA_STATE": str(self.base / "rs")}, clear=False):
            os.environ.pop("AURORA_OWNER_STATE", None)
            self.assertEqual(so.state_dir(), self.base / "rs" / "aurora" / "scope-owners")
        # Empty state, bad tilde, NUL, and bytes-returning PathLike state paths raise OwnerError
        class _BytesPath:
            def __fspath__(self):
                return b"/tmp/bytes-state"
        for bad_state in ("", "~no_such_user_xyz_999/state", "/tmp/a\x00b", _BytesPath()):
            with self.assertRaises(so.OwnerError):
                so.state_dir(bad_state)
            with self.assertRaises(so.OwnerError):
                so.read_record("alpha", state=bad_state)
        # Empty, relative, or surrogate HOME fails closed on tilde state paths and default state_dir
        orig_cwd = os.getcwd()
        rel_parent = self.base / "rel-cwd"
        rel_parent.mkdir(mode=0o755)
        os.chmod(rel_parent, 0o755)
        os.chdir(str(rel_parent))
        try:
            with self.assertRaises(so.OwnerError):
                self._claim(scope="empty-st", state="")
            for bad_home in ("", "rel-home", "/tmp/bad\udc80"):
                with mock.patch.dict(os.environ, {"HOME": bad_home}, clear=False):
                    os.environ.pop("AURORA_OWNER_STATE", None)
                    os.environ.pop("REGATTA_STATE", None)
                    for target in (None, "~", os.path.join("~", "st")):
                        with self.assertRaises(so.OwnerError):
                            so.state_dir(target)
                        with self.assertRaises(so.OwnerError):
                            self._claim(scope="bad-home", state=target)
            # CWD was never chmodded or polluted with a lock file
            self.assertEqual(stat.S_IMODE(os.lstat(rel_parent).st_mode), 0o755)
            self.assertEqual(list(rel_parent.iterdir()), [])
            rel_owner = self._claim(scope="rel-st", state="rel-state")
            self.addCleanup(rel_owner.close)
            os.chdir(str(self.anchor))
            rel_owner.set_phase(rel_owner.token, "opening")
            rel_owner.retire(rel_owner.token)
            self.assertIsNone(so.read_record("rel-st", state=rel_parent / "rel-state"))
        finally:
            os.chdir(orig_cwd)
        # Symlink at lock path fails closed before any open
        _, lock_path, _ = so.paths("alpha", state=self.state)
        self.state.mkdir(mode=0o700, parents=True)
        real_f = self.base / "real-lock"
        real_f.write_text("", encoding="utf-8")
        lock_path.symlink_to(real_f)
        with self.assertRaises(so.PersistError):
            self._claim()
        lock_path.unlink()
        # OSErrors in open_lock's post-open steps wrap into PersistError/OwnerError (never raw OSError)
        real_lstat = os.lstat
        with mock.patch.object(so.os, "set_inheritable", side_effect=OSError(errno.EBADF, "bad fd")):
            with self.assertRaises(so.PersistError):
                so.open_lock("alpha", state=self.state)
        with mock.patch.object(so.os, "fstat", side_effect=OSError(errno.EIO, "fstat fail")):
            with self.assertRaises(so.PersistError):
                so.open_lock("alpha", state=self.state)
        with mock.patch.object(so.os, "fchmod", side_effect=PermissionError(errno.EPERM, "fchmod denied")):
            with self.assertRaises(so.PersistError):
                so.open_lock("alpha", state=self.state)
        def _lstat_gone(path, *a, **kw):
            if str(path) == str(lock_path):
                raise FileNotFoundError(errno.ENOENT, "gone", str(path))
            return real_lstat(path, *a, **kw)
        with mock.patch.object(so.os, "lstat", side_effect=_lstat_gone):
            with self.assertRaises(so.OwnerError):
                so.open_lock("alpha", state=self.state)
        def _lstat_eio(path, *a, **kw):
            if str(path) == str(lock_path):
                raise OSError(errno.EIO, "lstat io", str(path))
            return real_lstat(path, *a, **kw)
        with mock.patch.object(so.os, "lstat", side_effect=_lstat_eio):
            with self.assertRaises(so.PersistError):
                so.open_lock("alpha", state=self.state)

    def test_unsettled_record_after_owner_close_blocks_new_claim_before_open(self):
        owner = self._claim(day="2026-12-23")
        owner.record_worker_intent(owner.token, "1", harness="agy", model="m1")
        tok = owner.token
        owner.close()  # simulates crash/abort leaving durable record
        opened = []
        with self.assertRaises(so.ScopeBusy) as ctx:
            self._claim(day="2026-12-24")
            opened.append("open")
        self.assertEqual(opened, [])
        self.assertEqual(ctx.exception.record["token"], tok)
        self.assertEqual(ctx.exception.record["day"], "2026-12-23")

    def test_two_process_race_across_midnight_and_log_rotation(self):
        # Two OS processes race at a barrier for the same canonical scope across midnight + different WEEKLY_LOG_DIR
        ready_dir = self.base / "ready"
        ready_dir.mkdir()
        go_file = self.base / "go"
        busy_file = self.base / "busy"
        open_log = self.base / "opened.log"
        worker_script = self.base / "racer.py"
        worker_script.write_text(
            "import json, os, sys, time\n"
            "from pathlib import Path\n"
            "sys.path.insert(0, sys.argv[1])\n"
            "import scope_owner as so\n"
            "tag, state, anchor, scr, day, ready_f, go_f, busy_f, open_f = sys.argv[2:11]\n"
            "Path(ready_f).write_text(str(os.getpid()))\n"
            "end = time.monotonic() + 15\n"
            "while not os.path.exists(go_f) and time.monotonic() < end:\n"
            "    time.sleep(0.01)\n"
            "try:\n"
            "    o = so.claim('alpha', anchor, day, state=state, scratch_parent=scr, birth_fn=lambda p: 'b-%d' % p)\n"
            "except so.ScopeBusy as e:\n"
            "    Path(busy_f).write_text(tag)\n"
            "    print(json.dumps({'tag': tag, 'status': 'busy', 'day': day, 'log': os.environ.get('WEEKLY_LOG_DIR')}))\n"
            "    sys.exit(0)\n"
            "o.record_writer_intent(o.token, 'open', detail=day)\n"
            "o.register_writer(o.token, 'open', os.getpid(), pgid=os.getpgrp())\n"
            "with open(open_f, 'a') as fh:\n"
            "    fh.write('%s %s %s\\n' % (tag, day, os.environ.get('WEEKLY_LOG_DIR')))\n"
            "wait_end = time.monotonic() + 10\n"
            "while not os.path.exists(busy_f) and time.monotonic() < wait_end:\n"
            "    time.sleep(0.01)\n"
            "o.finish_writer(o.token, 'open', state='done')\n"
            "ino = os.lstat(o.lock_path).st_ino\n"
            "o.retire(o.token)\n"
            "print(json.dumps({'tag': tag, 'status': 'won', 'day': day, 'ino': ino, 'log': os.environ.get('WEEKLY_LOG_DIR')}))\n",
            encoding="utf-8",
        )
        procs = []
        for tag, day, ldir in (("before-midnight", "2026-12-23", str(self.base / "logs-day1")),
                               ("after-midnight", "2026-12-24", str(self.base / "logs-day2"))):
            env = dict(os.environ, WEEKLY_LOG_DIR=ldir, AURORA_OWNER_STATE=str(self.state))
            p = subprocess.Popen(
                [sys.executable, str(worker_script), str(MODULE / "lib"), tag, str(self.state),
                 str(self.anchor), str(self.scratch_parent), day, str(ready_dir / tag),
                 str(go_file), str(busy_file), str(open_log)],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env,
            )
            procs.append(p)
        deadline = 15.0
        end = time.monotonic() + deadline
        while len(list(ready_dir.iterdir())) < 2 and time.monotonic() < end:
            time.sleep(0.01)
        self.assertEqual(len(list(ready_dir.iterdir())), 2, "racers failed to reach barrier")
        go_file.write_text("go")
        results = []
        for p in procs:
            out, err = p.communicate(timeout=15)
            self.assertEqual(p.returncode, 0, err)
            results.append(json.loads(out.strip().splitlines()[-1]))
        winners = [r for r in results if r["status"] == "won"]
        losers = [r for r in results if r["status"] == "busy"]
        self.assertEqual(len(winners), 1, results)
        self.assertEqual(len(losers), 1, results)
        self.assertTrue(busy_file.exists())
        # Only the winner ran open
        self.assertEqual(len(open_log.read_text(encoding="utf-8").splitlines()), 1)
        # Lock inode stayed intact and a fresh run on the next day reuses it
        _, lock_path, rec_path = so.paths("alpha", state=self.state)
        self.assertTrue(lock_path.exists())
        self.assertFalse(rec_path.exists())
        self.assertEqual(os.lstat(lock_path).st_ino, winners[0]["ino"])
        after = self._claim(day="2026-12-25")
        self.addCleanup(after.close)
        self.assertEqual(os.lstat(after.lock_path).st_ino, winners[0]["ino"])
        after.retire(after.token)

    def test_read_birth_handles_ps_and_unreadable_answers(self):
        # Blank ps on a live pid returns None (never treats as gone or crashes)
        fake_blank = subprocess.CompletedProcess(["ps"], 0, stdout="", stderr="")
        with mock.patch.object(so.Path, "read_bytes", side_effect=OSError("no proc")), \
             mock.patch.object(so.subprocess, "run", return_value=fake_blank), \
             mock.patch.object(so.time, "sleep"):
            self.assertIsNone(so.read_birth(os.getpid()))
        # Non-zero ps exit and multi-line ps output are treated as unreadable (None), never as a birth string
        fake_err = subprocess.CompletedProcess(["ps"], 1, stdout="ps: illegal option\n", stderr="")
        fake_multi = subprocess.CompletedProcess(["ps"], 0, stdout="line1\nline2\n", stderr="")
        for fake in (fake_err, fake_multi):
            with mock.patch.object(so.Path, "read_bytes", side_effect=OSError("no proc")), \
                 mock.patch.object(so.subprocess, "run", return_value=fake), \
                 mock.patch.object(so.time, "sleep"):
                self.assertIsNone(so.read_birth(os.getpid()))
        # Out-of-range PID raises OwnerError instead of OverflowError
        with self.assertRaises(so.OwnerError):
            so.read_birth(1 << 40)
        # Readable ps answer returns trimmed timestamp
        fake_ok = subprocess.CompletedProcess(["ps"], 0, stdout="  Sat Dec 26 21:20:01 2026\n", stderr="")
        with mock.patch.object(so.Path, "read_bytes", side_effect=OSError("no proc")), \
             mock.patch.object(so.subprocess, "run", return_value=fake_ok):
            self.assertEqual(so.read_birth(os.getpid()), "Sat Dec 26 21:20:01 2026")
        # Linux /proc/<pid>/stat with parens and spaces in comm parses field 22 (starttime)
        stat_line = b"42 (my (weird) proc) S " + b" ".join(str(i).encode() for i in range(4, 22)) + b" 987654 100\n"
        with mock.patch.object(so.Path, "read_bytes", return_value=stat_line):
            self.assertEqual(so.read_birth(42), "proc:987654")


if __name__ == "__main__":
    unittest.main(verbosity=2)
