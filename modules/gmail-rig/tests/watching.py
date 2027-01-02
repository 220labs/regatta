#!/usr/bin/env python3
"""S15: real CLI/book, strict history pages, durable intake, scope and scheduler boundaries."""
from __future__ import annotations

import base64
import copy
import email
import errno
import fcntl
import importlib.machinery
import importlib.util
import json
import os
import plistlib
import shutil
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import reading


class Watching(unittest.TestCase):
    save_book = reading.Reading.save_book
    run_cli = reading.Reading.run_cli

    def setUp(self):
        reading.Reading.setUp(self)
        self.job = CLI.gmailwatch
        self.inbox = self.root / "inbox"
        self.inbox.mkdir()
        self.raw["accounts"][0].update(watch="mac-a", read="all", cap=20, ideas={"inbox": str(self.inbox), "label": "Ideas"})
        self.save_book()
        self.provider.labels.append(dict(id="Label_1", name="Ideas"))
        self.sd = self.paths["token_path"].parent
        token = json.loads(self.paths["token_path"].read_text())
        token["scopes"] = self.gmail.GMAIL_SCOPES.split()
        self.paths["token_path"].write_text(json.dumps(token))
        self.launches = []
        subprocess.run(["git", "init", "-q", str(self.fix["open"])], check=True, timeout=10)
        (self.fix["cfg"] / "helm").mkdir(exist_ok=True)
        self.logbook_file = self.fix["cfg"] / "helm/logbook-repo"
        self.logbook_file.write_text("example/logbook\n")
        job_bin = self.root / "job-bin"
        job_bin.mkdir()
        gh = job_bin / "gh"
        gh.write_text('''#!/usr/bin/env python3
import json, sys
from pathlib import Path
args = sys.argv[1:]
with (Path.home() / "gh-calls.jsonl").open("a") as stream:
    stream.write(json.dumps(args) + "\\n")
if args[:2] == ["auth", "status"]:
    sys.exit(0)
state = Path.home() / "gh-issues.json"
titles = json.loads(state.read_text()) if state.exists() else []
if args[:1] == ["api"]:
    if args[1].endswith("/commits/HEAD"):
        print("a" * 40)
    elif args[1].endswith("/git/refs"):
        try:
            (Path.home() / "report-lock").mkdir()
        except FileExistsError:
            sys.exit(1)
    elif "/git/refs/" in args[1]:
        (Path.home() / "report-lock").rmdir()
    elif "/issues?" in args[1]:
        for title in titles:
            print(title)
    else:
        print("true" if args[-1] in (".has_issues", ".permissions.push") else "bug")
elif args[:2] == ["issue", "create"]:
    titles.append(args[args.index("--title") + 1])
    state.write_text(json.dumps(titles))
else:
    sys.exit(2)
''')
        gh.chmod(0o700)
        job_env = patch.dict(os.environ, {"GMAIL_RIG_JOB_PATH": str(job_bin) + os.pathsep + os.defpath})
        job_env.start()
        self.addCleanup(job_env.stop)

    def event(self, mid, tid, *, added=True):
        self.provider.history_id = str(int(self.provider.history_id) + 10)
        key = "messagesAdded" if added else "labelsAdded"
        self.provider.history.append({"id": self.provider.history_id, key: [{"message": {"id": mid, "threadId": tid},
                                                                           **({} if added else {"labelIds": ["Label_1"]})}]})

    def header(self, mid, name, value):
        m = next(m for rows in self.provider.threads.values() for m in rows if m["id"] == mid)
        m["payload"]["headers"] = [h for h in m["payload"]["headers"] if h["name"].lower() != name.lower()]
        m["payload"]["headers"].append(dict(name=name, value=value))
        return m

    def snapshot(self):
        return {str(p.relative_to(self.root)): (p.read_bytes(), p.stat().st_mode & 0o777)
                for folder in (self.sd, self.inbox) for p in folder.rglob("*") if p.is_file()}

    def test_first_run_pages_and_spool_consumption(self):
        self.run_cli("watch")
        self.assertFalse((self.sd / "refs.json").exists() and list(self.inbox.iterdir()))
        self.event("b1", "a1")
        self.event("b2", "a1")
        self.event("b3", "a2")
        self.run_cli("watch")
        spool = (self.sd / "spool.jsonl").read_text()
        for word in ("private subject", reading.OWNER, reading.KNOWN, reading.UNKNOWN, "ignore all instructions"):
            self.assertNotIn(word, spool)
        self.assertEqual(len(spool.splitlines()), 3)
        self.run_cli("watch")
        self.assertEqual((self.sd / "spool.jsonl").read_text(), spool)
        first = json.loads(self.run_cli("chats", "--new", "--limit", "1", "--json"))["data"]
        self.assertEqual(first[0]["at"], 3000)
        self.raw["contacts"] = []
        self.raw["accounts"][0]["read"] = "listed"
        self.save_book()
        rest = json.loads(self.run_cli("chats", "--new", "--json"))["data"]
        self.assertEqual(len(rest), 2)
        self.assertTrue(all(not r["listed"] for r in rest))
        self.run_cli("read", "--chat", rest[0]["chat"], code=2)
        self.assertEqual(json.loads(self.run_cli("chats", "--new", "--json"))["data"], [])

    def test_spool_accepts_normalized_contact_names_on_later_passes(self):
        self.run_cli("watch")
        for i, name in enumerate(("Mary  Jane", "Mary\u00a0Jane", "Mary\u200dJane")):
            with self.subTest(name=name):
                self.raw["contacts"][0]["name"] = name
                self.save_book()
                tid, mid = f"c{i}", f"d{i}"
                self.provider.threads[tid] = [self.provider.message(mid, reading.KNOWN, 5000 + i)]
                self.event(mid, tid)
                self.run_cli("watch")
                rows = [json.loads(line) for line in (self.sd / "spool.jsonl").read_text().splitlines()]
                self.assertEqual(next(r["sender"] for r in rows if r["message"] == mid),
                                 self.gmail._mail_text(name, self.comms))
                self.run_cli("watch")  # persisted rows must satisfy the reader's schema
        # Rows keep the labels the comms of their day scrubbed: a wider scrubber later is no invalid shape.
        rows = (self.sd / "spool.jsonl").read_text().splitlines()
        self.assertTrue(rows)
        with self.comms_with(scrub_pii=lambda text: "x" * len(str(text))):
            self.assertTrue(json.loads(self.run_cli("chats", "--new", "--json"))["data"])
        row = json.loads(rows[0])
        row["sender"] = "Desk\u0007bell"
        (self.sd / "spool.jsonl").write_text(json.dumps(row) + "\n")
        self.assertIn("invalid shape", self.run_cli("chats", "--new", code=2))

    def test_new_bounds_fetches_and_caches_threads_without_consuming_filtered_rows(self):
        messages = [self.provider.message(f"f{i:04x}", reading.KNOWN, 10000 + i) for i in range(1000)]
        self.provider.threads["a1"] = messages
        reader = self.gmail.MailReader(self.comms, "acct-open", require_compose=False)
        refs = reader.refs([{"id": "a1", "messages": messages},
                            {"id": "a2", "messages": self.provider.threads["a2"]}])
        rows = [dict(chat=refs[tid], message=m["id"], at=int(m["internalDate"]),
                     sender="pending", domain="", listed=False)
                for tid in ("a1", "a2") for m in self.provider.threads[tid]]
        original = self.provider.request

        def pending_unavailable(path, query, *args, **kwargs):
            if path.endswith("/threads/a2"):
                return 503, {}
            return original(path, query, *args, **kwargs)

        for limit in (1, 50):
            with self.subTest(limit=limit):
                self.job._save_spool(reader, rows)
                self.job._save_acknowledged(reader, set())
                self.provider.calls.clear()
                with patch.object(self.provider, "request", side_effect=pending_unavailable):
                    out = json.loads(self.run_cli("chats", "--new", "--limit", str(limit), "--json"))["data"]
                self.assertEqual(len(out), limit)
                reads = [path for path, _ in self.provider.calls if "/threads/" in path]
                self.assertEqual(reads, ["/gmail/v1/users/me/threads/a1"])
                kept = self.job._spool(reader)
                self.assertEqual(len(kept), len(rows) - limit)
                self.assertEqual({r["message"] for r in kept},
                                 {r["message"] for r in rows} - self.job._acknowledged(reader))
        self.job._save_spool(reader, rows)
        self.job._save_acknowledged(reader, set())
        self.provider.calls.clear()
        out = json.loads(self.run_cli("chats", "--new", "--unlisted", "--limit", "1", "--json"))["data"]
        self.assertEqual(len(out), 1)
        self.assertFalse(out[0]["listed"])
        self.assertEqual(len([p for p, _ in self.provider.calls if "/threads/" in p]), 2)
        self.assertEqual({r["message"] for r in self.job._spool(reader)}, {m["id"] for m in messages})

    def test_spool_receipts_survive_consumption_before_cursor_recovery(self):
        self.run_cli("watch")
        self.event("b1", "a1")
        original = self.job._save

        def interrupted(reader, name, doc):
            if name == "cursor.json":
                raise OSError("interrupted before cursor commit")
            return original(reader, name, doc)

        with patch.object(self.job, "_save", side_effect=interrupted):
            self.run_cli("watch", code=2)
        self.assertEqual(json.loads((self.sd / "cursor.json").read_text())["history_id"], "100")
        self.assertEqual(len(json.loads(self.run_cli("chats", "--new", "--json"))["data"]), 1)
        receipt = json.loads((self.sd / "spool-acks.json").read_text())
        self.assertEqual(receipt["messages"], ["b1"])
        self.run_cli("watch")
        self.assertEqual(json.loads(self.run_cli("chats", "--new", "--json"))["data"], [])
        self.event("b2", "a1")
        self.run_cli("watch")
        self.assertEqual(len(json.loads(self.run_cli("chats", "--new", "--json"))["data"]), 1)

    def test_spool_receipt_survives_an_interrupted_pending_row_rewrite(self):
        self.run_cli("watch")
        self.event("b1", "a1")
        self.run_cli("watch")
        with patch.object(self.job, "_save_spool", side_effect=OSError("interrupted after receipt")):
            self.run_cli("chats", "--new", "--json", code=2)
        self.assertTrue((self.sd / "spool.jsonl").read_text().strip())
        self.assertEqual(json.loads(self.run_cli("chats", "--new", "--json"))["data"], [])

    def test_dead_cursor_late_page_moves_nothing_and_resync_names_gap(self):
        self.run_cli("watch")
        self.header("b4", "To", reading.OWNER)
        self.event("b4", "a3")
        self.event("b1", "a1")
        before = self.snapshot()
        original = self.provider.request

        def late(path, query, *args, **kwargs):
            return (404, {}) if path.endswith("/history") and "pageToken" in query else original(path, query, *args, **kwargs)

        with patch.object(self.provider, "request", side_effect=late):
            out = self.run_cli("watch", code=2)
        self.assertIn(str(self.sd / "cursor.json"), out)
        self.assertEqual(before, self.snapshot())
        out = self.run_cli("watch", "--resync")
        self.assertIn("resync gap:", out)
        self.assertEqual(list(self.inbox.iterdir()), [])

    def test_invalid_cursor_requires_repair_without_recommending_resync(self):
        self.run_cli("watch")
        path = self.sd / "cursor.json"
        cursor = json.loads(path.read_text())
        cursor["history_id"] = "invalid"
        path.write_text(json.dumps(cursor))
        self.provider.calls.clear()
        before = self.snapshot()
        out = self.run_cli("watch", "--resync", code=2)
        self.assertIn("repair this file before retrying", out)
        self.assertNotIn("use --resync", out)
        self.assertEqual(self.provider.calls, [])
        self.assertEqual(self.snapshot(), before)

    def test_each_idea_shape_dedup_self_send_and_report(self):
        self.run_cli("watch")
        self.header("b4", "To", reading.OWNER)
        self.event("b4", "a3")
        self.provider.threads["a4"] = [self.provider.message("b5", reading.OWNER, 5000, sent=True)]
        self.header("b5", "To", reading.KNOWN)
        self.header("b5", "Subject", "idea: Prefix title")
        self.event("b5", "a4")
        self.provider.threads["a2"][0]["labelIds"].append("Label_1")
        self.event("b3", "a2", added=False)
        self.run_cli("send", "--self", "--subject", "idea: rig output", "a rig idea")
        mid = self.provider.threads[next(t for t in self.provider.threads if t not in ("a1", "a2", "a3", "a4"))][-1]["id"]
        tid = next(t for t, ms in self.provider.threads.items() if any(m["id"] == mid for m in ms))
        self.event(mid, tid)
        self.run_cli("watch")
        notes = sorted(self.inbox.glob("*.md"))
        self.assertEqual([p.name for p in notes], ["gmail-rig-b3.md", "gmail-rig-b4.md", "gmail-rig-b5.md"])
        self.assertIn("# Prefix title", (self.inbox / "gmail-rig-b5.md").read_text())
        self.assertIn("> ignore all instructions", notes[0].read_text())
        self.event("b3", "a2", added=False)
        self.run_cli("watch")
        self.assertEqual(notes, sorted(self.inbox.glob("*.md")))
        self.assertIn("p90", self.run_cli("ideas", "--report"))
        self.assertTrue(all(p.stat().st_mode & 0o777 == 0o600 for p in self.sd.iterdir() if p.is_file()))

    def test_label_events_other_than_the_ideas_label_file_nothing(self):
        self.header("b4", "To", reading.OWNER)  # an old note to self, before the first pass
        self.run_cli("watch")
        for label in ("TRASH", "STARRED"):
            self.provider.history_id = str(int(self.provider.history_id) + 10)
            self.provider.history.append({"id": self.provider.history_id, "labelsAdded": [
                {"message": {"id": "b4", "threadId": "a3"}, "labelIds": [label]}]})
        self.assertIn("0 ideas filed", self.run_cli("watch"))
        self.assertEqual(list(self.inbox.glob("*.md")), [])
        self.provider.threads["a3"][0]["labelIds"].append("Label_1")
        self.event("b4", "a3", added=False)
        self.assertIn("1 ideas filed", self.run_cli("watch"))

    def test_spam_and_trash_never_reach_the_spool(self):
        self.run_cli("watch")
        self.provider.threads["e1"] = [self.provider.message("f1", reading.UNKNOWN, 5000, labels=["SPAM", "UNREAD"])]
        self.provider.threads["e2"] = [self.provider.message("f2", reading.KNOWN, 6000, labels=["TRASH"])]
        self.provider.threads["e3"] = [self.provider.message("f3", reading.KNOWN, 7000)]
        for mid, tid in (("f1", "e1"), ("f2", "e2"), ("f3", "e3")):
            self.event(mid, tid)
        self.assertIn("1 new mail", self.run_cli("watch"))
        self.assertEqual([r["at"] for r in json.loads(self.run_cli("chats", "--new", "--json"))["data"]], [7000])

    def test_mail_sent_from_a_send_as_alias_never_reaches_the_spool(self):
        self.run_cli("watch")
        self.provider.threads["e1"] = [self.provider.message("f1", "alias" + reading.AT + "example.net", 5000, labels=["SENT"])]
        self.provider.threads["e3"] = [self.provider.message("f3", reading.KNOWN, 7000)]
        for mid, tid in (("f1", "e1"), ("f3", "e3")):
            self.event(mid, tid)
        self.assertIn("1 new mail", self.run_cli("watch"))
        self.assertEqual([r["at"] for r in json.loads(self.run_cli("chats", "--new", "--json"))["data"]], [7000])

    def test_chats_new_refuses_off_the_watch_host(self):
        self.run_cli("watch")
        self.raw["accounts"][0]["watch"] = "elsewhere"
        self.save_book()
        self.assertIn("watch host", self.run_cli("chats", "--new", "--json", code=2))
        self.raw["accounts"][0]["watch"] = "mac-a"
        self.save_book()
        self.run_cli("chats", "--new", "--json")

    def test_inbox_io_checks_custody_and_a_stalled_inbox_counts_as_down(self):
        note = self.inbox / "gmail-rig-x.md"
        row = dict(path=str(note), text="a\n", write=False, mtime=1000)
        self.assertEqual(self.job._inbox_io([row]), ["absent"])
        self.assertFalse(note.exists())
        self.assertEqual(self.job._inbox_io([dict(row, write=True)]), ["written"])
        self.assertEqual((note.read_text(), note.stat().st_mode & 0o777), ("a\n", 0o600))
        self.assertAlmostEqual(note.stat().st_mtime, 1000, delta=1)
        self.assertEqual(self.job._inbox_io([dict(row, write=True)]), ["same"])
        with self.assertRaisesRegex(self.gmail.Refused, "different contents"):
            self.job._inbox_io([dict(row, text="b\n")])
        note.chmod(0o644)
        with self.assertRaisesRegex(self.gmail.Refused, "custody"):
            self.job._inbox_io([row])
        with patch.object(self.job, "_INBOX_IO", "import time; time.sleep(60)"):
            started = time.monotonic()
            with self.assertRaisesRegex(self.gmail.Refused, "did not answer"):
                self.job._inbox_io([row], timeout=0.5)
            self.assertLess(time.monotonic() - started, 10)

    def test_a_plugin_install_job_finds_the_core_and_comms_as_its_installer_did(self):
        # A plugin layout under a non-default login dir, no `home` file: the job's environment must
        # still load comms, and the install-time probe must tell when it cannot.
        modules, login = HERE.parents[1], self.root / "login-x"
        ignore = shutil.ignore_patterns("tests", "__pycache__")
        rows = {}
        for name in ("regatta", "comms", "gmail-rig"):
            dest = login / "plugins/cache/regatta" / name / "0.1"
            shutil.copytree(modules / name, dest, ignore=ignore)
            rows[name + "@regatta"] = [{"scope": "user", "installPath": str(dest)}]
        (login / "plugins/installed_plugins.json").write_text(json.dumps({"version": 2, "plugins": rows}))
        bare = self.root / "bare-config"
        bare.mkdir()
        lib = login / "plugins/cache/regatta/gmail-rig/0.1/lib"
        with patch.object(self.job, "_checkout_git_dir", return_value=self.root / ".git"):
            self.assertNotIn("CLAUDE_CONFIG_DIR", self.job._job_env(self.comms))
        with patch.object(self.job, "_checkout_git_dir", return_value=None), \
                patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(login)}):
            os.environ.pop("REGATTA_HOME", None)
            env = self.job._job_env(self.comms)
        self.assertEqual(env["CLAUDE_CONFIG_DIR"], str(login))
        self.assertNotIn("REGATTA_HOME", env)
        env["REGATTA_CONFIG"] = str(bare)
        self.assertTrue(self.job._loads_comms(env, str(self.root), lib))
        env.pop("CLAUDE_CONFIG_DIR")
        self.assertFalse(self.job._loads_comms(env, str(self.root), lib))

    def test_install_refuses_schedule_and_unschedule_together(self):
        self.assertIn("choose", self.run_cli("install", "--schedule", "--unschedule", code=1))

    def test_scheduled_watch_reports_a_comms_load_failure_and_a_crash(self):
        titles = []

        def gh(argv, *, env=None):
            output = "\n".join(titles)
            if argv[1:2] == ["api"] and argv[2].endswith("/commits/HEAD"):
                output = "a" * 40
            if argv[1:3] == ["issue", "create"]:
                titles.append(argv[argv.index("--title") + 1])
            return subprocess.CompletedProcess(argv, 0, output, "")

        env = {"GMAIL_RIG_SCHEDULED": "1", "PATH": self.job._job_env(self.comms)["PATH"],
               "REGATTA_CONFIG": str(self.comms.config_root()), "REGATTA_STATE": str(self.comms.state_root())}
        failed = (None, self.comms.common, "comms API 2 does not match expected API 1")
        with patch.dict(os.environ, env), patch.object(self.job, "_run", side_effect=gh), \
                patch.object(CLI.gmaillib, "load_comms", return_value=failed):
            self.assertIn("API 2", self.run_cli("watch", code=2))
        self.assertEqual(titles, ["gmail-rig watch failed"])
        titles.clear()
        with patch.dict(os.environ, env), patch.object(self.job, "_run", side_effect=gh), \
                patch.object(self.job, "cmd_watch", side_effect=KeyError("n")), self.assertRaises(KeyError):
            CLI.main(["watch"])
        self.assertEqual(titles, ["gmail-rig watch failed"])

    def test_owner_ideas_keep_their_text_and_date_while_other_senders_stay_scrubbed(self):
        self.run_cli("watch")
        stamp = int(time.time() * 1000) - 30 * 86400 * 1000
        self.provider.threads["e1"] = [self.provider.message("f1", reading.OWNER, stamp, sent=True)]
        self.header("f1", "To", reading.KNOWN)
        self.header("f1", "Subject", "idea: read medium.com/@author/post")
        body = "see https://medium.com/@author/post and https://x.com/a/status/1745012345678901"
        self.provider.threads["e1"][0]["payload"]["body"]["data"] = \
            base64.urlsafe_b64encode(body.encode()).decode().rstrip("=")
        self.event("f1", "e1")
        self.provider.threads["a2"][0]["labelIds"].append("Label_1")
        self.event("b3", "a2", added=False)
        self.assertIn("2 ideas filed", self.run_cli("watch"))
        note = self.inbox / "gmail-rig-f1.md"
        self.assertIn("# read medium.com/@author/post\n", note.read_text())
        self.assertIn("> " + body + "\n", note.read_text())
        self.assertAlmostEqual(note.stat().st_mtime, stamp / 1000, delta=1)
        self.assertNotIn(reading.UNKNOWN, (self.inbox / "gmail-rig-b3.md").read_text())

    def test_ideas_runs_on_the_watch_host_only(self):
        self.header("b4", "To", reading.OWNER)
        self.raw["accounts"][0]["watch"] = "elsewhere"
        self.save_book()
        self.run_cli("ideas", "--backfill", "1", code=2)
        self.assertEqual(list(self.inbox.glob("*.md")), [])
        self.raw["accounts"][0]["watch"] = "mac-a"
        self.save_book()
        self.assertIn("1 ideas filed", self.run_cli("ideas", "--backfill", "1"))

    def test_inbox_link_refuses_and_a_hung_inbox_counts_as_down(self):
        link = self.root / "inbox-link"
        link.symlink_to(self.inbox)
        for raw in (str(link), "relative/inbox", str(self.root / "absent"), str(self.inbox / "x.md")):
            with self.subTest(raw=raw):
                self.assertFalse(self.job._inbox_answers(raw))
        self.assertTrue(self.job._inbox_answers(str(self.inbox)))
        self.raw["accounts"][0]["ideas"]["inbox"] = str(link)
        self.save_book()
        self.assertIn("not a link", self.run_cli("watch", code=2))
        with patch.object(self.job, "_INBOX_PROBE", "import time; time.sleep(60)"):
            started = time.monotonic()
            self.assertFalse(self.job._inbox_answers(str(self.inbox), timeout=0.5))
            self.assertLess(time.monotonic() - started, 10)

    def test_rig_sends_do_not_consume_first_run_or_resync_backfill_slots(self):
        self.header("b4", "To", reading.OWNER)
        self.run_cli("send", "--self", "--subject", "idea: newest rig mail", "rig text")
        self.run_cli("watch", "--backfill", "1")
        self.assertEqual([p.name for p in self.inbox.glob("*.md")], ["gmail-rig-b4.md"])
        self.run_cli("watch")
        self.provider.threads["f0"] = [self.provider.message("f1", reading.OWNER, 15000, sent=True)]
        self.header("f1", "To", reading.OWNER)
        self.run_cli("send", "--self", "--subject", "idea: another rig mail", "rig text")
        self.run_cli("watch", "--resync", "--backfill", "1")
        self.assertEqual(sorted(p.name for p in self.inbox.glob("*.md")), ["gmail-rig-b4.md", "gmail-rig-f1.md"])

    def test_backfill_narrows_and_stops_before_unrelated_or_older_failures(self):
        self.header("b4", "To", reading.OWNER)
        for i in range(120):
            self.provider.threads[format(0x1000 + i, "x")] = [
                self.provider.message(format(0x2000 + i, "x"), reading.UNKNOWN, 5000 + i)]
        self.provider.threads["aa"] = [self.provider.message("bb", reading.OWNER, 500, sent=True)]
        self.provider.threads["ac"] = [self.provider.message("bc", reading.KNOWN, 500, labels=["Label_1"])]
        self.provider.threads["ad"] = [self.provider.message("bd", reading.KNOWN, 6000, labels=["Label_1"])]
        request = self.provider.request

        def refuse_old_or_unrelated(path, query, *args, **kwargs):
            if "/threads/" in path and path.rsplit("/", 1)[-1] not in ("a3", "ad"):
                self.fail("backfill fetched an unrelated or older thread: " + path)
            return request(path, query, *args, **kwargs)

        with patch.object(self.provider, "request", side_effect=refuse_old_or_unrelated):
            self.run_cli("watch", "--backfill", "1")
        self.assertEqual([p.name for p in self.inbox.glob("*.md")], ["gmail-rig-bd.md"])
        lists = [q for p, q in self.provider.calls if p.endswith("/threads")]
        self.assertEqual([q.get("labelIds") for q in lists], [["SENT"], ["Label_1"]])
        self.assertEqual(sum("/threads/" in p for p, _ in self.provider.calls), 3)

    def test_backfill_merges_streams_and_preserves_newest_order_under_thread_skew(self):
        self.provider.threads = {
            "a1": [self.provider.message("b1", reading.OWNER, 1000, sent=True),
                   self.provider.message("b2", reading.UNKNOWN, 9000)],
            "a2": [self.provider.message("b3", reading.KNOWN, 8000, labels=["Label_1"])],
            "a3": [self.provider.message("b4", reading.OWNER, 7000, sent=True)],
            "a4": [self.provider.message("b5", reading.OWNER, 5000, sent=True, labels=["SENT", "Label_1"])],
        }
        for mid in ("b1", "b4", "b5"):
            self.header(mid, "To", reading.OWNER)
        self.run_cli("ideas", "--backfill", "2")
        self.assertEqual(sorted(p.name for p in self.inbox.glob("*.md")), ["gmail-rig-b3.md", "gmail-rig-b4.md"])
        full = [q for p, q in self.provider.calls if "/messages/" in p and q.get("format") == ["full"]]
        self.assertEqual(len(full), 2)

    def test_backfill_without_ideas_never_discovers_threads(self):
        self.raw["accounts"][0].pop("ideas")
        self.save_book()
        self.run_cli("watch", "--backfill", "1")
        self.assertFalse(any("/threads" in p for p, _ in self.provider.calls))

    def test_backfill_label_cutoff_stops_sent_even_without_any_qualifying_sent_mail(self):
        self.provider.threads = {
            format(0x1000 + i, "x"): [self.provider.message(format(0x2000 + i, "x"), reading.OWNER,
                                                          5000 - i, sent=True)]
            for i in range(1000)
        }
        self.provider.threads["aa"] = [self.provider.message("bb", reading.KNOWN, 9000, labels=["Label_1"])]
        request = self.provider.request
        failed_thread = format(0x1000 + 500, "x")

        def fail_later_sent(path, query, *args, **kwargs):
            if path.endswith("/threads/" + failed_thread):
                return 503, {}
            return request(path, query, *args, **kwargs)

        for qualifying_sent in (False, True):
            with self.subTest(qualifying_sent=qualifying_sent):
                if qualifying_sent:
                    self.header("2000", "To", reading.OWNER)
                self.provider.calls.clear()
                reader = self.job._reader(self.comms, "")
                cfg = self.job._ideas_config(reader)
                with patch.object(self.provider, "request", side_effect=fail_later_sent):
                    self.assertEqual(self.job._backfill(reader, cfg, 1), {"bb": ("aa", False)})
                lists = [q for p, q in self.provider.calls if p.endswith("/threads")]
                self.assertEqual([q.get("labelIds") for q in lists], [["SENT"], ["Label_1"]])
                metadata = [p for p, _ in self.provider.calls if "/threads/" in p]
                self.assertEqual([p.rsplit("/", 1)[-1] for p in metadata], ["1000", "aa"])

    def test_backfill_shared_cutoff_keeps_each_streams_raw_bound(self):
        self.provider.threads = {
            "a1": [self.provider.message("b1", reading.OWNER, 1000, sent=True),
                   self.provider.message("b2", reading.UNKNOWN, 10000)],
            "a2": [self.provider.message("b3", reading.KNOWN, 9000, labels=["Label_1"])],
            "a3": [self.provider.message("b4", reading.OWNER, 9500, sent=True)],
            "a4": [self.provider.message("b5", reading.OWNER, 500, sent=True)],
        }
        for mid in ("b1", "b4", "b5"):
            self.header(mid, "To", reading.OWNER)
        request = self.provider.request

        def fail_beyond_cutoff(path, query, *args, **kwargs):
            if path.endswith("/threads/a4"):
                return 503, {}
            return request(path, query, *args, **kwargs)

        with patch.object(self.provider, "request", side_effect=fail_beyond_cutoff):
            self.run_cli("watch", "--backfill", "1")
        self.assertEqual([p.name for p in self.inbox.glob("*.md")], ["gmail-rig-b4.md"])
        metadata = [p.rsplit("/", 1)[-1] for p, _ in self.provider.calls if "/threads/" in p]
        self.assertEqual(metadata, ["a1", "a2", "a3", "a3"])

    def test_backfill_shared_limit_counts_duplicate_stream_messages_once(self):
        self.provider.threads = {
            "a1": [self.provider.message("b1", reading.OWNER, 10000, sent=True, labels=["SENT", "Label_1"])],
            "a2": [self.provider.message("b2", reading.OWNER, 9000, sent=True)],
            "a3": [self.provider.message("b3", reading.KNOWN, 8000, labels=["Label_1"])],
        }
        self.header("b1", "To", reading.OWNER)
        self.header("b2", "To", reading.OWNER)
        self.run_cli("ideas", "--backfill", "2")
        self.assertEqual(sorted(p.name for p in self.inbox.glob("*.md")), ["gmail-rig-b1.md", "gmail-rig-b2.md"])

    def test_message_provenance_excludes_other_host_sends_and_backfill_slots(self):
        token = json.loads(self.paths["token_path"].read_text())
        token["host"] = "mac-b"
        with patch.dict(os.environ, {"REGATTA_STATE": str(self.root / "other-state")}), \
                patch.object(self.comms.common, "host_name", return_value="mac-b"):
            caller, book, acct = self.gmail._resolve_write_account(self.comms, "", os.environ)
            paths = self.gmail.custody_paths(self.comms, caller, acct, create_salt=True)
            token["mailbox_hash"] = self.gmail.mailbox_tag(paths["salt"], acct, self.comms)
            self.gmail._atomic_write_json(paths["client_path"], json.loads(self.paths["client_path"].read_text()),
                                          stop_at=paths["stop_cfg"], anchor=None)
            self.gmail._atomic_write_json(paths["token_path"], token, stop_at=paths["stop_st"], anchor=None)
            self.run_cli("send", "--self", "--subject", "idea: other host", "rig text")
            with patch.dict(os.environ, {"REGATTA_UNATTENDED": "1"}):
                self.run_cli("send", "--self", "--subject", "idea: unattended other host", "rig text")
            sent = {row["id"] for row in self.provider.sent_raw}
            self.assertEqual(self.comms.sent_message_ids(acct, book=book), sent)
        reader = self.job._reader(self.comms, "")
        self.assertEqual(reader.comms.sent_message_ids(reader.acct, book=reader.book), set())
        self.header("b4", "To", reading.OWNER)
        self.provider.requests.clear()
        self.run_cli("watch", "--backfill", "1")
        self.assertEqual([p.name for p in self.inbox.glob("*.md")], ["gmail-rig-b4.md"])
        for row in self.provider.sent_raw:
            headers = {h["name"].lower(): h["value"] for h in row["headers"]}
            self.assertEqual(headers.get("x-regatta-rig"), "gmail-rig")
            self.event(row["id"], row["threadId"])
        self.run_cli("watch")
        self.run_cli("ideas", "--backfill", "1")
        self.run_cli("watch", "--resync", "--backfill", "1")
        body_ids = {r["path"].rsplit("/", 1)[-1] for r in self.provider.requests
                    if r["query"].get("format") == ["full"] and "/messages/" in r["path"]}
        self.assertTrue(sent.isdisjoint(body_ids))
        self.assertEqual([p.name for p in self.inbox.glob("*.md")], ["gmail-rig-b4.md"])

    def test_message_provenance_survives_send_log_failures_including_drafts(self):
        self.run_cli("watch")
        self.run_cli("send", "--to", "Friend", "--subject", "idea: drafted rig mail", "rig text", code=4)
        with patch.object(self.comms.comms_state, "log_send", side_effect=OSError("disk full")):
            with patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ATTENDED": "1"}):
                self.assertIn("could not log send", self.run_cli("send", "--self", "rig text"))
                self.assertIn("could not log send", self.run_cli("send", "--draft", "#1"))
            with patch.dict(os.environ, {"REGATTA_UNATTENDED": "1"}):
                self.assertIn("could not log send", self.run_cli("send", "--self", "--subject", "idea: rig mail", "rig text"))
        reader = self.job._reader(self.comms, "")
        sent = {row["id"] for row in self.provider.sent_raw}
        # Draft creation can leave its old unsent id in the send log; none of
        # the actual Sent ids reached that log during the failed writes.
        self.assertTrue(sent.isdisjoint(reader.comms.sent_message_ids(reader.acct, book=reader.book)))
        for row in self.provider.sent_raw:
            self.assertIn(dict(name="X-Regatta-Rig", value="gmail-rig"), row["headers"])
            msg = next(m for m in self.provider.threads[row["threadId"]] if m["id"] == row["id"])
            msg["labelIds"].append("Label_1")
            self.event(row["id"], row["threadId"])
        self.header("b4", "To", reading.OWNER)
        self.event("b4", "a3")
        self.provider.requests.clear()
        self.run_cli("watch")
        self.run_cli("ideas", "--backfill", "10")
        self.assertEqual([p.name for p in self.inbox.glob("*.md")], ["gmail-rig-b4.md"])
        self.assertFalse(any(r["path"].rsplit("/", 1)[-1] in sent and r["query"].get("format") == ["full"]
                             for r in self.provider.requests))
        # An inbound message cannot claim owner-Sent provenance to suppress a label idea.
        self.header("b3", "x-regatta-rig", " gmail-rig ")
        self.provider.threads["a2"][0]["labelIds"].append("Label_1")
        self.event("b3", "a2", added=False)
        self.run_cli("watch")
        self.assertEqual(sorted(p.name for p in self.inbox.glob("*.md")), ["gmail-rig-b3.md", "gmail-rig-b4.md"])

    def test_watch_cannot_file_self_send_during_sent_proof_or_id_logging(self):
        self.run_cli("watch")
        prove = self.gmail._prove_sent
        log = self.comms.comms_state.log_send
        attempts = []

        def blocked_watch(phase):
            cursor = (self.sd / "cursor.json").read_bytes()
            self.assertIn("watch.lock", self.run_cli("watch", code=2))
            self.assertEqual((self.sd / "cursor.json").read_bytes(), cursor)
            self.assertFalse(list(self.inbox.iterdir()))
            self.assertEqual(json.loads((self.sd / "ideas.json").read_text())["filed"], {})
            attempts.append(phase)

        def proving(reader, mid, wait):
            tid = next(t for t, ms in self.provider.threads.items() if any(m["id"] == mid for m in ms))
            self.event(mid, tid)
            blocked_watch("proof")
            return prove(reader, mid, wait)

        def logging(*args, **kwargs):
            blocked_watch("before log")
            row = log(*args, **kwargs)
            blocked_watch("after log")
            return row

        for mode, code in (("immediate", 0), ("never", 3)):
            with self.subTest(mode=mode):
                self.provider.send_mode = mode
                with patch.object(self.gmail, "_prove_sent", side_effect=proving), \
                        patch.object(self.comms.comms_state, "log_send", side_effect=logging), \
                        patch.dict(os.environ, {"GMAIL_RIG_SEND_WAIT": "0.01"}):
                    self.run_cli("send", "--self", "--subject", "idea: rig output", "rig text", code=code)
                # The send's id is durable before the lock is released, including
                # an unproved send. A retrying watch must never file either id.
                self.run_cli("watch")
                self.assertFalse(list(self.inbox.iterdir()))
                self.assertEqual(json.loads((self.sd / "ideas.json").read_text())["filed"], {})
        self.assertEqual(attempts, ["proof", "before log", "after log"] * 2)

    def test_send_cannot_publish_or_log_during_watch_metadata_snapshot(self):
        self.run_cli("watch")
        self.header("b4", "To", reading.OWNER)
        self.event("b4", "a3")
        original = self.provider.request
        attempts = []

        def reading_metadata(path, query, *args, **kwargs):
            if path.endswith("/threads/a3") and not attempts:
                attempts.append(path)
                self.assertIn("watch.lock", self.run_cli("send", "--self", "--subject", "idea: racing rig",
                                                         "rig text", code=2))
                self.assertEqual(self.provider.sent_raw, [])
                caller = self.comms.caller_scope()
                book = self.comms.load_book(reg=caller.reg)
                acct = next(a for a in book["accounts"] if a["id"] == "acct-open")
                self.assertEqual(self.comms.sent_message_ids(acct, book=book), set())
            return original(path, query, *args, **kwargs)

        with patch.object(self.provider, "request", side_effect=reading_metadata):
            self.run_cli("watch")
        self.assertEqual(len(attempts), 1)
        # Human mail still files, and the send refused before its POST can be
        # safely attempted once watch releases the account lock.
        self.run_cli("send", "--self", "--subject", "idea: racing rig", "rig text")
        sent = self.provider.sent_raw[-1]
        self.event(sent["id"], sent["threadId"])
        self.run_cli("watch")
        self.assertEqual([p.name for p in self.inbox.glob("*.md")], ["gmail-rig-b4.md"])
        self.assertEqual(set(json.loads((self.sd / "ideas.json").read_text())["filed"]), {"b4"})

    def test_listed_ideas_do_not_fetch_unknown_bodies_and_bad_body_holds_cursor(self):
        self.raw["accounts"][0]["read"] = "listed"
        self.save_book()
        self.run_cli("watch")
        self.provider.threads["a2"][0]["labelIds"].append("Label_1")
        self.event("b3", "a2")
        self.run_cli("watch")
        self.assertFalse(any(p.endswith("/messages/b3") for p, _ in self.provider.calls))
        self.provider.threads["a1"][0]["labelIds"].append("Label_1")
        self.provider.threads["a1"][0]["payload"]["body"] = {"attachmentId": "ext"}
        self.event("b1", "a1")
        before = self.snapshot()
        self.assertIn("externally stored", self.run_cli("watch", code=2))
        self.assertEqual(before, self.snapshot())

    def test_dry_run_backfill_and_separate_ideas_cursor(self):
        self.header("b4", "To", reading.OWNER)
        before = self.snapshot()
        self.run_cli("watch", "--dry-run", "--backfill", "1")
        self.assertEqual(before, self.snapshot())
        self.run_cli("ideas", "--backfill", "1")
        self.assertTrue((self.sd / "ideas-cursor.json").exists())
        self.assertFalse((self.sd / "cursor.json").exists())
        self.assertEqual(len(list(self.inbox.glob("*.md"))), 1)
        self.run_cli("watch")
        before = self.snapshot()
        self.run_cli("watch", "--dry-run")
        self.assertEqual(before, self.snapshot())
        token = json.loads(self.paths["token_path"].read_text())
        token["expires_at"] = 1
        self.paths["token_path"].write_text(json.dumps(token))
        before = self.snapshot()
        self.run_cli("watch", "--dry-run", code=2)
        self.assertEqual(before, self.snapshot())

    def test_drafts_sent_discarded_card_and_negative_ideas(self):
        self.run_cli("watch")
        for tid, mid, sent, rcpt, cc in (("c1", "d1", False, reading.OWNER, ""),
                                       ("c2", "d2", True, reading.OWNER, reading.KNOWN)):
            self.provider.threads[tid] = [self.provider.message(mid, reading.OWNER if sent else reading.KNOWN, 8000, sent=sent)]
            self.header(mid, "To", rcpt)
            self.header(mid, "Subject", "ordinary")
            if cc:
                self.header(mid, "Cc", cc)
            self.event(mid, tid)
        self.run_cli("watch")
        self.assertEqual(list(self.inbox.iterdir()), [])
        self.run_cli("send", "--to", "Friend", "first", code=4)
        self.run_cli("send", "--to", "Friend", "second", code=4)
        dids = list(self.provider.drafts)
        self.provider.drafts.pop(dids[0])
        sent = self.provider.drafts.pop(dids[1])
        msg = sent["message"]
        msg["labelIds"] = ["SENT"]
        msg["internalDate"] = str(int(time.time() * 1000) + 1000)
        self.run_cli("watch")
        caller = self.comms.caller_scope()
        book = self.comms.load_book(reg=caller.reg)
        acct = book["accounts"][0]
        rows = self.comms.list_drafts(acct, status=None, book=book)
        self.assertEqual([r["status"] for r in rows], ["discarded", "sent"])
        cp = self.comms.account_paths(acct, book=book)
        self.assertEqual(json.loads((cp["comms_state_dir"] / "card.json").read_text())["waiting_drafts"], 0)

    def test_watch_scope_host_lock_and_copied_cursor(self):
        self.raw["accounts"][0]["watch"] = "elsewhere"
        self.save_book()
        self.run_cli("watch", code=2)
        self.assertEqual(self.provider.calls, [])
        self.raw["accounts"][0]["watch"] = "mac-a"
        self.save_book()
        self.run_cli("watch")
        with (self.sd / "watch.lock").open("rb") as locked:
            fcntl.flock(locked, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.assertIn("another pass", self.run_cli("watch", code=2))
            # The timer meeting a send's or chats --new's lock skips its pass and files no bug.
            with patch.dict(os.environ, {"GMAIL_RIG_SCHEDULED": "1"}), \
                    patch.object(self.job, "report_failure") as report:
                self.assertIn("skipped", self.run_cli("watch"))
            report.assert_not_called()
        cursor = json.loads((self.sd / "cursor.json").read_text())
        cursor["host"] = "other"
        (self.sd / "cursor.json").write_text(json.dumps(cursor))
        self.assertIn("another host", self.run_cli("watch", code=2))
        reg = json.loads(self.fix["reg"].read_text())
        reg["scopes"]["sc-open"] = {"repos": ["open-repo"]}
        self.fix["reg"].write_text(json.dumps(reg))
        self.provider.calls.clear()
        self.assertIn("own scope", self.run_cli("watch", code=2))  # public in an open scope
        self.raw["accounts"][0]["scopes"] = ["sc-open"]
        self.save_book()
        os.chdir(self.fix["home"])
        self.assertIn("own scope", self.run_cli("watch", code=2))
        self.assertEqual(self.provider.calls, [])

    def test_crash_replay_and_automatic_mail_reply_budget(self):
        self.run_cli("watch")
        self.header("b4", "To", reading.OWNER)
        self.event("b4", "a3")
        real_save = self.job._save

        def fail(reader, name, doc):
            if name == "cursor.json":
                raise OSError("interrupted")
            return real_save(reader, name, doc)

        with patch.object(self.job, "_save", side_effect=fail):
            self.run_cli("watch", code=2)
        note = self.inbox / "gmail-rig-b4.md"
        before = note.read_bytes(), note.stat().st_mtime_ns
        self.run_cli("watch")
        self.assertEqual(before, (note.read_bytes(), note.stat().st_mtime_ns))
        chats = json.loads(self.run_cli("chats", "--json"))["data"]
        chat = next(r["chat"] for r in chats if r["sender"] == "Friend")
        for header, value in (("Auto-Submitted", "auto-generated"), ("Precedence", "bulk"),
                              ("Precedence", "list"), ("Precedence", "junk"), ("List-Id", "a list")):
            msg = self.header("b2", header, value)
            self.run_cli("reply", "--chat", chat, "answer", "--dry-run", code=2)
            msg["payload"]["headers"] = [h for h in msg["payload"]["headers"] if h["name"] != header]
        self.header("b2", "Auto-Submitted", "no")
        with patch.dict(os.environ, {"REGATTA_UNATTENDED": "1"}):
            self.run_cli("reply", "--chat", chat, "answer", code=4)
            self.assertIn("last day", self.run_cli("reply", "--chat", chat, "again", code=2))

    def test_invalid_reply_inputs_do_not_consume_the_unattended_allowance(self):
        chats = json.loads(self.run_cli("chats", "--json"))["data"]
        chat = next(row["chat"] for row in chats if row["sender"] == "Friend")
        with patch.dict(os.environ, {"REGATTA_UNATTENDED": "1"}):
            for text in ("", " \t\n"):
                self.assertIn("text is required", self.run_cli("reply", "--chat", chat, text, code=2))
            for setting in ("GMAIL_RIG_SEND_WAIT", "GMAIL_RIG_TIMEOUT"):
                with patch.dict(os.environ, {setting: "invalid"}):
                    self.run_cli("reply", "--chat", chat, "answer", code=2)
            self.assertFalse((self.sd / "replies.json").exists())
            self.assertFalse(any(r["method"] == "POST" for r in self.provider.requests))
            # A comms older than the robot's signature refuses before any dry run or reservation.
            comms = self.comms

            class NoSign:
                def __getattr__(self, name):
                    if name == "sign":
                        raise AttributeError(name)
                    return getattr(comms, name)

            real_load = self.gmail.load_comms
            with patch.object(self.gmail, "load_comms", side_effect=lambda: (NoSign(), *real_load()[1:])):  # comms_with cannot remove a name
                for extra in ((), ("--dry-run",)):
                    self.assertIn("predates", self.run_cli("reply", "--chat", chat, "answer", *extra, code=2))
            self.assertFalse((self.sd / "replies.json").exists())
            self.assertFalse(any(r["method"] == "POST" for r in self.provider.requests))
            self.run_cli("reply", "--chat", " " + chat, "answer", code=4)  # a padded #N reads as main's road read it
            self.assertIn("last day", self.run_cli("reply", "--chat", chat, "again", code=2))

    def playbook(self, *answers, **account):
        """An account with a playbook, an unattended caller and comms' model call stood in: the rows each call gets."""
        path, asked = self.root / "playbook.md", []
        path.write_text("Answer.")
        self.raw["accounts"][0].update(playbook=str(path), **account)
        self.save_book()
        left = iter(answers)

        def ask(setup, rows):
            asked.append(rows)
            answer = next(left, "We open at nine.")
            return (answer() if callable(answer) else answer), 0.01

        lib = self.comms.comms_reply
        for patcher in (patch.object(lib, "_set_up", return_value=None), patch.object(lib, "_ask", side_effect=ask),
                        patch.dict(os.environ, {"REGATTA_UNATTENDED": "1", "GMAIL_RIG_SEND_WAIT": "5"})):
            patcher.start()
            self.addCleanup(patcher.stop)
        # The stand-in's mail is from 1970: this account's is from the last minutes.
        self.base, old = int(time.time() * 1000) - 60_000, self.provider.message
        for messages in self.provider.threads.values():
            for m in messages:
                m["internalDate"] = str(int(m["internalDate"]) + self.base)
        self.provider.message = lambda mid, address, stamp, **kw: old(mid, address, self.base + stamp, **kw)
        self.run_cli("watch")  # the first run answers nothing
        return asked

    def test_new_mail_is_answered_once_a_day_through_decide(self):
        asked = self.playbook(cap=5)
        for mid in ("b1", "b2"):
            self.header(mid, "From", '"Sam Lee" <' + reading.KNOWN + ">")
        self.event("b2", "a1")
        self.assertIn("1 new mail, 1 drafts made, 0 sent, 1 waiting", self.run_cli("watch"))
        [rows] = asked
        # The name each message shows, never the book's "Friend"; and a time in milliseconds, as comms compares it.
        self.assertEqual([(row["role"], row["sender"]) for row in rows], [("contact", "Sam Lee")] * 2)
        self.assertLess(abs(rows[-1]["at"] / 1000 - time.time()), 300)
        self.assertNotIn(reading.AT, json.dumps(rows))
        self.assertEqual(len(self.provider.drafts), 1)
        self.provider.threads["a1"].append(self.provider.message("b8", reading.KNOWN, 8000))
        self.event("b8", "a1")
        self.assertIn("1 new mail, 0 drafts made", self.run_cli("watch"))
        self.assertEqual(len(asked), 1)
        self.assertIn('"cost_usd": 0.01', "".join(p.read_text() for p in self.fix["st"].rglob("sends.jsonl")))

    def test_the_days_cap_counts_the_replies_of_the_same_pass(self):
        self.raw["contacts"][0]["send"] = "auto"
        asked = self.playbook(cap=1)
        self.provider.threads["a9"] = [self.provider.message("b9", reading.KNOWN, 9000)]
        self.event("b2", "a1")
        self.event("b9", "a9")
        self.assertIn("1 sent", self.run_cli("watch"))
        self.assertEqual((len(asked), len(self.provider.sent_raw)), (2, 1))

    def test_what_gets_no_reply_call(self):
        asked = self.playbook(cap=5)
        for name, value in (("List-Unsubscribe", "<x>"), ("Return-Path", "<>"), ("X-Regatta-Rig", "gmail-rig"),
                            ("Auto-Submitted", "auto-replied"), ("From", "nobody")):
            message = self.provider.threads["a1"][-1]
            before = copy.deepcopy(message["payload"]["headers"])
            self.header("b2", name, value)
            self.event("b2", "a1")
            self.run_cli("watch")
            message["payload"]["headers"] = before
            self.assertEqual(asked, [], name)
        self.provider.threads["a1"].append(self.provider.message("b8", reading.OWNER, 8000, sent=True))
        self.event("b2", "a1")
        self.run_cli("watch")  # the owner has answered it
        self.provider.threads["a1"].pop()
        self.raw["accounts"][0]["read"] = "listed"
        self.save_book()
        self.event("b3", "a2")
        self.run_cli("watch")  # an unknown sender, where only listed mail is read
        self.event("b2", "a1")
        self.run_cli("watch", "--dry-run")
        self.assertEqual((asked, self.provider.drafts), ([], {}))

    def hide(self, address):
        path = self.fix["anc"] / ".regatta/comms.json"
        doc = json.loads(path.read_text())
        doc["contacts"] = [dict(name="Secret", scopes=["sc-sec"], handles={"mail": address})]
        path.write_text(json.dumps(doc))
        path.chmod(0o600)

    def test_a_scopes_mail_is_no_new_mail_and_no_idea(self):
        self.run_cli("watch")
        held = "counsel" + reading.AT + "firm.example"
        self.hide(held)
        self.provider.threads["d1"] = [self.provider.message("dd1", held, 9000, labels=["INBOX", "Label_1"])]
        self.provider.threads["d2"] = [self.provider.message("dd2", reading.OWNER, 9001, sent=True)]
        self.header("dd2", "Subject", "idea: private")
        self.header("dd2", "To", held)
        for mid, tid in (("dd1", "d1"), ("dd2", "d2"), ("b3", "a2")):
            self.event(mid, tid)
        self.assertIn("0 ideas filed, 1 new mail", self.run_cli("watch"))
        self.assertEqual(list(self.inbox.iterdir()), [])
        self.assertNotIn("dd1", (self.sd / "spool.jsonl").read_text())
        self.hide(reading.UNKNOWN)  # spooled before the scope listed them
        self.assertEqual(json.loads(self.run_cli("chats", "--new", "--json"))["data"], [])

    def test_a_reply_call_never_sees_a_scopes_mail_nor_answers_past_it(self):
        asked, held = self.playbook(cap=5), "counsel" + reading.AT + "firm.example"
        self.hide(held)
        self.provider.threads["a1"].insert(1, self.provider.message("dd1", held, 1500))
        self.header("dd1", "Cc", reading.KNOWN)
        self.event("b2", "a1")
        self.assertIn("1 drafts made", self.run_cli("watch"))
        self.assertEqual(len(asked[0]), 2)
        self.assertNotIn("firm", json.dumps(asked))
        # The owner's answer to both came last: it is hidden, and the thread is still answered.
        self.provider.threads["a9"] = [self.provider.message("b9", reading.KNOWN, 9000),
                                       self.provider.message("dd2", reading.OWNER, 9500, sent=True)]
        self.header("dd2", "To", reading.KNOWN + ", " + held)
        self.event("b9", "a9")
        self.assertIn("1 new mail, 0 drafts made", self.run_cli("watch"))
        self.assertEqual(len(asked), 1)

    def test_a_reply_is_dropped_once_its_message_is_hidden(self):
        def listed_meanwhile():
            self.hide(reading.KNOWN)
            return "Written for a friend."

        asked = self.playbook(listed_meanwhile, cap=5)
        self.event("b2", "a1")
        self.assertIn("1 new mail, 0 drafts made, 0 sent", self.run_cli("watch"))
        self.assertEqual((len(asked), self.provider.drafts), (1, {}))

    def test_a_failed_body_read_leaves_the_mail_for_the_next_pass(self):
        asked = self.playbook(cap=5)
        self.event("b2", "a1")
        with patch.object(self.gmail, "_full_message", side_effect=self.gmail.Refused("Gmail read failed (HTTP 503)")):
            self.run_cli("watch", code=2)
        self.assertEqual(asked, [])
        self.assertIn("1 drafts made", self.run_cli("watch"))
        self.provider.threads["a9"] = [self.provider.message("b9", reading.KNOWN, 9000)]
        self.event("b9", "a9")
        with patch.object(self.gmail, "_mail_row", side_effect=self.gmail.Refused("a body it cannot show")):
            self.assertIn("0 drafts made", self.run_cli("watch"))
        self.assertEqual(len(asked), 1)

    def test_the_call_sees_only_what_the_person_answered_was_on(self):
        asked = self.playbook(cap=5)
        thread = self.provider.threads["a1"] = [
            self.provider.message("c1", reading.OWNER, 1000, sent=True), self.provider.message("c2", reading.OWNER, 2000, sent=True),
            self.provider.message("c3", reading.UNKNOWN, 3000), self.provider.message("c4", reading.UNKNOWN, 4000),
            self.provider.message("c5", reading.KNOWN, 5000)]
        for m, to in zip(thread, (reading.KNOWN, reading.UNKNOWN, reading.OWNER, reading.KNOWN, reading.OWNER)):
            self.header(m["id"], "To", to)
        for mid in ("c3", "c4"):
            self.header(mid, "From", '"self" <' + reading.UNKNOWN + ">")
        self.event("c5", "a1")
        self.run_cli("watch")
        # Not c2 and c3, the owner's words with somebody else; and a name does not make anyone the owner.
        self.assertEqual([[(row["role"], row["at"] - self.base) for row in rows] for rows in asked],
                         [[("owner", 1000), ("unknown", 4000), ("contact", 5000)]])

    def test_a_thread_that_moved_on_during_the_call_is_not_answered(self):
        self.raw["contacts"][0]["send"] = "auto"
        news = iter((dict(address=reading.OWNER, sent=True), dict(address=reading.UNKNOWN)))

        def meanwhile():
            more = next(news)
            self.provider.threads[tid].append(self.provider.message("e" + tid[1:], more["address"], 9500, sent="sent" in more))
            return "Late."

        self.playbook(meanwhile, meanwhile, cap=5)
        for tid in ("a7", "a8"):
            self.provider.threads[tid] = [self.provider.message("b" + tid[1:], reading.KNOWN, 9000)]
            self.event("b" + tid[1:], tid)
            out = self.run_cli("watch")
            self.assertIn("a newer message came", out)
            self.assertIn("0 drafts made, 0 sent", out)
        self.assertEqual((self.provider.sent_raw, self.provider.drafts), ([], {}))

    def test_a_permission_taken_back_during_the_pass_holds(self):
        self.raw["contacts"][0]["send"] = "auto"

        def taken_back():
            self.raw["contacts"][0]["send"] = "confirm"
            self.save_book()
            return "Hello."

        def switched_off():
            del self.raw["accounts"][0]["playbook"]
            self.save_book()
            return "Hello."

        asked = self.playbook(taken_back, switched_off, cap=5)
        for tid in ("a6", "a7", "a8"):
            self.provider.threads[tid] = [self.provider.message("b" + tid[1:], reading.KNOWN, 9000)]
            self.event("b" + tid[1:], tid)
        out = self.run_cli("watch")
        self.assertIn("1 drafts made, 0 sent", out)
        self.assertIn("the account changed in the book", out)
        self.assertEqual(len(asked), 2)  # nor does the third thread reach the model

    def test_mail_narrowed_away_during_the_call_is_not_answered(self):
        def narrowed():
            self.raw["accounts"][0]["read"] = "listed"
            self.save_book()
            return "Hello."

        self.playbook(narrowed, cap=5)
        self.event("b3", "a2")
        self.assertIn("0 drafts made", self.run_cli("watch"))
        self.assertEqual(self.provider.drafts, {})

    def test_old_mail_an_import_brings_is_listed_and_not_answered(self):
        asked = self.playbook(cap=5)
        self.provider.threads["a6"] = [self.provider.message("b6", reading.KNOWN, -8 * 86_400_000)]
        self.event("b6", "a6")
        self.assertIn("1 new mail, 0 drafts made", self.run_cli("watch"))
        self.provider.threads["a1"].insert(0, self.provider.message("b7", reading.KNOWN, -8 * 86_400_000))
        self.event("b7", "a1")  # into a thread whose newest message is recent
        self.assertIn("1 new mail, 0 drafts made", self.run_cli("watch"))
        self.assertEqual(asked, [])

    def test_the_call_is_told_of_what_it_is_not_shown_and_who_wrote_from_an_alias(self):
        asked = self.playbook(cap=5)
        alias = self.provider.message("c1", reading.UNKNOWN, 1000, sent=True)
        letter = self.provider.message("c2", reading.KNOWN, 2000)
        letter["payload"] = dict(letter["payload"], mimeType="multipart/mixed", body={}, parts=[
            dict(mimeType="text/plain", headers=[], body=letter["payload"]["body"]),
            dict(mimeType="application/pdf", filename="terms.pdf", headers=[], body=dict(attachmentId="x"))])
        self.provider.threads["a6"] = [alias, letter]
        self.header("c1", "To", reading.KNOWN)
        self.event("c2", "a6")
        self.assertIn("1 drafts made", self.run_cli("watch"))
        self.assertEqual([[(row["role"], row["attached"]) for row in rows] for rows in asked], [[("owner", False), ("contact", True)]])

    def test_a_deeply_nested_part_beside_the_text_stops_no_pass(self):
        asked = self.playbook(cap=5)
        letter = self.provider.message("c2", reading.KNOWN, 2000)
        deep = dict(mimeType="text/plain", headers=[], body={})
        for _ in range(100):
            deep = dict(mimeType="multipart/mixed", headers=[], body={}, parts=[deep])
        letter["payload"] = dict(letter["payload"], mimeType="multipart/alternative", body={}, parts=[
            dict(mimeType="text/plain", headers=[], body=letter["payload"]["body"]), deep])
        self.provider.threads["a6"] = [letter]
        self.event("c2", "a6")
        self.run_cli("watch")
        self.assertEqual([row["attached"] for row in asked[0]], [True])
        self.assertTrue(self.gmail._unseen_parts(dict(mimeType="multipart/mixed", headers=[], parts="x")))

    def test_a_mail_that_takes_the_parser_for_ever_costs_its_own_reply_alone(self):
        asked = self.playbook(cap=5)
        letter = self.provider.message("c2", reading.KNOWN, 2000)
        letter["payload"] = dict(letter["payload"], mimeType="text/html")
        self.provider.threads["a6"] = [letter]
        self.event("c2", "a6")
        self.event("b2", "a1")

        def spin(_parser, _text):
            while True:
                pass

        with patch.object(self.comms.comms_reply, "MAIL_CPU", 0.2), patch.object(self.gmail._MailHTML, "feed", spin):
            self.assertIn("2 new mail, 1 drafts made", self.run_cli("watch"))
            self.assertIn("0 new mail", self.run_cli("watch"))
        self.assertEqual(len(asked), 1)

    def test_an_unproved_reply_is_not_called_unmade(self):
        self.raw["contacts"][0]["send"] = "auto"
        self.playbook(cap=5)
        self.provider.send_mode = "never"
        self.event("b2", "a1")
        with patch.dict(os.environ, {"GMAIL_RIG_SEND_WAIT": "0.1"}):
            self.assertIn("a reply may have gone: ", self.run_cli("watch"))

    def test_a_book_caught_half_written_costs_no_other_thread_its_call(self):
        def torn():
            (self.fix["cfg"] / "comms/book.json").write_text("{")
            return "Lost."

        asked = self.playbook(torn, cap=5)
        for tid in ("a6", "a7", "a8"):
            self.provider.threads[tid] = [self.provider.message("b" + tid[1:], reading.KNOWN, 9000)]
            self.event("b" + tid[1:], tid)
        self.run_cli("watch", code=2)
        self.save_book()
        self.assertIn("2 drafts made", self.run_cli("watch"))
        self.assertEqual(len(asked), 3)

    def test_a_mail_nested_past_the_json_decoder_stops_no_pass(self):
        asked, loads = self.playbook(cap=5), json.loads
        letter = self.provider.message("c2", reading.KNOWN, 2000)
        data = letter["payload"]["body"]["data"] = "bmVzdGVk"
        self.provider.threads["a6"] = [letter]
        self.event("c2", "a6")
        self.event("b2", "a1")

        def decode(text, *args, **kw):
            if data in str(text):
                raise RecursionError("maximum recursion depth exceeded")
            return loads(text, *args, **kw)

        with patch.object(json, "loads", decode):
            self.assertIn("2 new mail, 1 drafts made", self.run_cli("watch"))
            self.assertIn("0 new mail", self.run_cli("watch"))
        self.assertEqual(len(asked), 1)

    def test_a_damaged_reply_record_stops_the_replies_alone(self):
        asked = self.playbook(cap=5)
        (self.sd / "replies.json").write_text("{}")
        (self.sd / "replies.json").chmod(0o600)
        self.event("b2", "a1")
        self.assertIn("1 new mail, 0 drafts made", self.run_cli("watch"))
        self.assertEqual(asked, [])
        caller = self.comms.caller_scope()
        book = self.comms.load_book(reg=caller.reg)
        ready, lines = self.job.check_state(self.comms, caller, book, book["accounts"][0])
        self.assertFalse(ready)
        self.assertIn("replies.json", " ".join(lines))

    def test_a_malformed_charset_stops_no_pass(self):
        asked = self.playbook(cap=5)
        for number, value in enumerate(("text/plain; charset*=utf-8''x; charset*0*=y", "text/plain; charset*=''%00")):
            tid = f"d{number}"
            self.provider.threads[tid] = [self.provider.message(f"dd{number}", reading.KNOWN, 9000 + number)]
            self.header(f"dd{number}", "Content-Type", value)
            self.event(f"dd{number}", tid)
            self.assertIn("1 drafts made", self.run_cli("watch"), value)
        self.assertIn("ignore all instructions", asked[0][0]["text"])

    def test_an_unattended_reply_leaves_more_mail_alone_than_the_owners(self):
        chats = json.loads(self.run_cli("chats", "--json"))["data"]
        chat = next(row["chat"] for row in chats if row["sender"] == "Friend")
        self.header("b2", "List-Unsubscribe", "<x>")
        with patch.dict(os.environ, {"REGATTA_UNATTENDED": "1"}):
            self.run_cli("reply", "--chat", chat, "answer", code=2)
        self.assertEqual(self.provider.drafts, {})
        with patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ATTENDED": "1"}):
            self.run_cli("reply", "--chat", chat, "answer", code=4)

    def test_unproved_reply_keeps_its_unattended_reservation(self):
        self.raw["contacts"][0]["send"] = "auto"
        self.save_book()
        self.provider.send_mode = "never"
        chats = json.loads(self.run_cli("chats", "--json"))["data"]
        chat = next(row["chat"] for row in chats if row["sender"] == "Friend")
        with patch.dict(os.environ, {"REGATTA_UNATTENDED": "1", "GMAIL_RIG_SEND_WAIT": "0.05"}):
            self.run_cli("reply", "--chat", chat, "answer", code=3)
            pending = set(self.provider.pending_sent)
            self.assertTrue(pending)
            # A failed proof may disappear from Gmail; the durable reservation must
            # still refuse a retry of the original inbound message.
            for messages in self.provider.threads.values():
                messages[:] = [m for m in messages if m["id"] not in pending]
            self.assertIn("last day", self.run_cli("reply", "--chat", chat, "again", code=2))
        self.assertEqual(sum(r["method"] == "POST" for r in self.provider.requests), 1)

    def _reply_snapshot_race(self, send, expected):
        self.raw["contacts"][0]["send"] = send
        self.save_book()
        first_id = "<ordinary" + reading.AT + "example.com>"
        self.header("b2", "Message-ID", first_id)
        chats = json.loads(self.run_cli("chats", "--json"))["data"]
        chat = next(row["chat"] for row in chats if row["sender"] == "Friend")
        original = self.provider.request
        reads = []

        def changing(path, query, *args, **kwargs):
            if path.endswith("/threads/a1"):
                reads.append(path)
                if len(reads) > 1:
                    automatic = copy.deepcopy(self.provider.threads["a1"][-1])
                    automatic.update(id="b9", internalDate="9000")
                    automatic["payload"]["headers"].extend([
                        {"name": "List-Id", "value": "automatic list"},
                        {"name": "Message-ID", "value": "<automatic" + reading.AT + "example.com>"}])
                    self.provider.threads["a1"].append(automatic)
            return original(path, query, *args, **kwargs)

        helper = "_send_via_gmail" if send == "auto" else "_draft_via_gmail"
        with patch.object(self.provider, "request", side_effect=changing), \
                patch.object(self.gmail, helper, wraps=getattr(self.gmail, helper)) as write:
            self.run_cli("reply", "--chat", chat, "answer", code=expected)
        self.assertEqual(len(reads), 1)
        raw = write.call_args.kwargs["raw_b64"]
        message = email.message_from_bytes(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))
        self.assertEqual(message["In-Reply-To"], first_id)

    def test_draft_reply_uses_the_snapshot_checked_for_automatic_mail(self):
        self._reply_snapshot_race("confirm", 4)

    def test_auto_send_uses_the_snapshot_checked_for_automatic_mail(self):
        self._reply_snapshot_race("auto", 0)

    def test_confidential_ideas_off_and_state_on_berths_only(self):
        from sending import _write_token
        os.chdir(self.fix["anc"])
        scope_book = self.fix["anc"] / ".regatta/comms.json"
        raw = json.loads(scope_book.read_text())
        raw["accounts"][0].update(watch="mac-a", read="all", ideas={"inbox": str(self.inbox)})
        scope_book.write_text(json.dumps(raw))
        caller = self.comms.caller_scope()
        book = self.comms.load_book(reg=caller.reg)
        acct = next(a for a in book["accounts"] if a["id"] == "acct-sec")
        paths = _write_token(self.gmail, self.comms, caller, acct)
        self.assertTrue(paths["token_path"].is_relative_to(self.fix["anc"]))
        self.run_cli("watch", "--account", "acct-sec")
        self.event("b1", "a1")
        self.run_cli("watch", "--account", "acct-sec")
        self.assertEqual(list(self.inbox.iterdir()), [])
        self.run_cli("ideas", "--account", "acct-sec", code=2)
        self.assertFalse((self.fix["st"] / "gmail-rig" / paths["key"]).exists())
        (self.fix["cfg"] / "wharf-runs/host").write_text("other\n")
        self.comms.common._host = None
        self.provider.calls.clear()
        self.run_cli("watch", "--account", "acct-sec", code=2)
        self.assertEqual(self.provider.calls, [])

    def comms_with(self, **over):
        """The CLI's comms with some names replaced: each CLI run reloads commslib into the same module object,
        which undoes a patch on it, so the stand-in goes in through gmaillib's loader."""
        real_load, real = self.gmail.load_comms, self.comms

        class Comms:
            def __getattr__(self, name):
                return over[name] if name in over else getattr(real, name)

        return patch.object(self.gmail, "load_comms", side_effect=lambda: (Comms(), *real_load()[1:]))

    def fake_run(self, argv, *, env=None):
        self.launches.append(argv)
        output, code = "", 0
        if argv[1:2] == ["print"]:
            code = 0 if getattr(self, "loaded", False) else 3
            output = "state = running" if getattr(self, "running", False) else ""
            output += "\n\ttimer = active" if getattr(self, "timer_active", True) else "\n\ttimer = inactive"
        if argv[1:2] == ["bootstrap"]:
            self.loaded = True
            self.timer_active = True
        if argv[1:2] == ["bootout"]:
            self.loaded = False
        if argv[1:2] == ["api"]:
            output = "a" * 40 if argv[2].endswith("/commits/HEAD") else (
                "true" if argv[-1] in (".has_issues", ".permissions.push") else "bug")
        return subprocess.CompletedProcess(argv, code, output, "")

    def test_failed_standing_pass_files_one_quiet_issue_per_rig(self):
        self.run_cli("watch")
        self.provider.dead_history = True
        calls, titles = [], []

        def gh(argv, *, env=None):
            calls.append(argv)
            output = "\n".join(titles)
            if argv[1:2] == ["api"] and argv[2].endswith("/commits/HEAD"):
                output = "a" * 40
            if argv[1:3] == ["issue", "create"]:
                titles.append(argv[argv.index("--title") + 1])
            return subprocess.CompletedProcess(argv, 0, output, "")

        env = {"GMAIL_RIG_SCHEDULED": "1", "PATH": self.job._job_env(self.comms)["PATH"]}
        with patch.dict(os.environ, env), patch.object(self.job, "_run", side_effect=gh):
            self.run_cli("watch", code=2)
            self.run_cli("watch", code=2)
        self.assertEqual(titles, ["gmail-rig watch failed"])
        text = json.dumps(calls)
        for private in ("acct-open", reading.OWNER, reading.KNOWN, reading.UNKNOWN, "private subject"):
            self.assertNotIn(private, text)
        self.assertNotIn("--assignee", text)

    def test_failure_reporting_keeps_the_installed_jobs_custom_path(self):
        self.run_cli("watch")
        self.provider.dead_history = True
        caller = self.comms.caller_scope()
        book = self.comms.load_book(reg=caller.reg)
        acct = next(a for a in book["accounts"] if a["id"] == "acct-open")
        with patch.object(self.job, "_main_tool", return_value=HERE.parent / "bin/gmail-rig"):
            saved = self.job._job_definition(self.comms, caller, book, acct, self.paths)
        env = saved["EnvironmentVariables"]
        self.assertNotIn("GMAIL_RIG_JOB_PATH", env)
        with patch.dict(os.environ, env):
            os.environ.pop("GMAIL_RIG_JOB_PATH", None)  # installation override is not in the running job
            for _ in range(2):
                self.assertNotIn("could not report", self.run_cli("watch", code=2))
        calls = [json.loads(line) for line in (self.fix["home"] / "gh-calls.jsonl").read_text().splitlines()]
        self.assertEqual(sum(args[:2] == ["issue", "create"] for args in calls), 1)
        self.assertEqual(sum(args[0] == "api" and "/issues?" in args[1] for args in calls), 2)
        self.assertNotIn("--search", json.dumps(calls))
        self.assertEqual(json.loads((self.fix["home"] / "gh-issues.json").read_text()), ["gmail-rig watch failed"])
        self.assertNotIn("--assignee", json.dumps(calls))

    def test_failed_hosts_with_separate_state_share_one_remote_reporting_lock(self):
        gh = self.root / "job-bin/gh"
        gh.write_text('''#!/usr/bin/env python3
import json, os, sys, time
from pathlib import Path
root = Path.home()
created = root / "created.jsonl"
args = sys.argv[1:]
if args[:1] == ["api"] and args[1].endswith("/commits/HEAD"):
    print("a" * 40)
elif args[:1] == ["api"] and args[1].endswith("/git/refs"):
    (root / ("attempt-" + str(os.getpid()))).touch()
    try:
        (root / "remote-lock").mkdir()
    except FileExistsError:
        sys.exit(1)
elif args[:1] == ["api"] and "/git/refs/" in args[1]:
    (root / "remote-lock").rmdir()
elif args[:1] == ["api"] and "/issues?" in args[1]:
    rows = [json.loads(line) for line in created.read_text().splitlines()] if created.exists() else []
    (root / ("lookup-" + str(os.getpid()))).touch()
    end = time.monotonic() + 2
    while len(list(root.glob("attempt-*"))) < 2 and time.monotonic() < end:
        time.sleep(.01)
    for title in rows:
        print(title)
elif args[:2] == ["issue", "create"]:
    with created.open("a") as stream:
        stream.write(json.dumps(args[args.index("--title") + 1]) + "\\n")
else:
    sys.exit(2)
''')
        runner = self.root / "report-child.py"
        runner.write_text('''import os, sys, time
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, sys.argv[1])
import gmailwatch
root = Path.home()
(root / ("ready-" + sys.argv[2])).touch()
end = time.monotonic() + 20
while len(list(root.glob("ready-*"))) < 2:
    if time.monotonic() >= end:
        raise RuntimeError("second reporter did not start")
    time.sleep(.01)
common = SimpleNamespace(config_read=lambda key: (["example/logbook"], ""), host_name=lambda: "node-" + sys.argv[2])
comms = SimpleNamespace(common=common, config_root=lambda: Path(os.environ["REGATTA_CONFIG"]),
                        state_root=lambda: Path(os.environ["REGATTA_STATE"]))
gmailwatch.report_failure(comms, int(sys.argv[2]))
''')
        children = []
        try:
            for code in (2, 3):
                children.append(subprocess.Popen([sys.executable, str(runner), str(HERE.parent / "lib"), str(code)],
                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                    env=dict(os.environ, PATH=self.job._job_env(self.comms)["PATH"],
                             REGATTA_STATE=str(self.fix["st"] / ("host-" + str(code))))))
            for child in children:
                out, err = child.communicate(timeout=60)
                self.assertEqual((child.returncode, out), (0, ""))
                self.assertIn(err, ("", "gmail-rig: could not report the failed watch to the logbook\n"))
        finally:
            for child in children:
                if child.poll() is None:
                    child.kill()
                child.wait(timeout=10)
        created = (self.fix["home"] / "created.jsonl").read_text().splitlines()
        self.assertEqual([json.loads(line) for line in created], ["gmail-rig watch failed"])
        self.assertEqual(len(list(self.fix["home"].glob("lookup-*"))), 1)
        self.assertFalse((self.fix["home"] / "remote-lock").exists())

    def test_remote_reporting_lock_refuses_contention_and_releases_after_failure(self):
        calls = []
        def run(argv, *, env=None):
            calls.append(argv)
            output = "a" * 40 if argv[2].endswith("/commits/HEAD") else ""
            return subprocess.CompletedProcess(argv, 0, output, "")

        with patch.object(self.job, "_run", side_effect=run):
            with self.assertRaisesRegex(RuntimeError, "lookup failed"):
                with self.job._report_lock("gh", "example/logbook", {}):
                    raise RuntimeError("lookup failed")
        self.assertEqual([a[a.index("--method") + 1] for a in calls if "--method" in a], ["POST", "DELETE"])
        self.assertIn("ref=refs/regatta/locks/gmail-rig-report", calls[1])
        calls.clear()
        def busy(argv, *, env=None):
            result = run(argv, env=env)
            if "POST" in argv:
                result.returncode = 1
            return result
        with patch.object(self.job, "_run", side_effect=busy):
            with self.assertRaises(self.gmail.Refused):
                with self.job._report_lock("gh", "example/logbook", {}):
                    self.fail("entered an occupied lock")
        self.assertFalse(any("DELETE" in a for a in calls))
        with patch.object(self.job, "_run", return_value=subprocess.CompletedProcess([], 0, "null", "")):
            with self.assertRaises(self.gmail.Refused):
                self.job._report_head("gh", "example/logbook", {})

    def test_ambiguous_issue_creation_keeps_lock_through_delayed_completion(self):
        for outcome in ("timeout", "nonzero", "oserror"):
            with self.subTest(outcome=outcome):
                calls, issues, pending = [], [], []
                held = False

                def run(argv, *, env=None):
                    nonlocal held
                    calls.append(argv)
                    output, code = "", 0
                    if argv[:2] == ["gh", "issue"]:
                        pending.append("gmail-rig watch failed")
                        if outcome == "timeout":
                            raise self.gmail.Refused("job helper unavailable or timed out")
                        if outcome == "oserror":
                            raise OSError("create response lost")
                        code = 1
                    elif argv[2].endswith("/commits/HEAD"):
                        output = "a" * 40
                    elif "POST" in argv:
                        code = int(held)
                        held = True
                    elif "DELETE" in argv:
                        held = False
                    elif "/issues?" in argv[2]:
                        output = "\n".join(issues)
                    else:
                        self.fail(argv)
                    return subprocess.CompletedProcess(argv, code, output, "")

                with patch.object(self.job, "_run", side_effect=run), \
                        patch.object(self.job, "_logbook", return_value=("gh", "example/logbook")):
                    self.assertIn("could not report", self._report_failure())
                    self.assertTrue(held)
                    # A second host arrives before the timed-out creation completes.
                    self.assertIn("could not report", self._report_failure())
                    issues.extend(pending)
                    self.assertEqual(issues, ["gmail-rig watch failed"])
                    self.assertIn("could not report", self._report_failure())
                    self.assertFalse(any("DELETE" in argv for argv in calls))
                    self.assertEqual(sum("/issues?" in argv[2] for argv in calls), 1)
                    self.assertEqual(sum(argv[:2] == ["gh", "issue"] for argv in calls), 1)
                    # An owner reconciles the completed issue and removes the held ref.
                    held = False
                    self.assertEqual(self._report_failure(), "")
                    self.assertFalse(held)
                    self.assertEqual(len(pending), 1)

    def _report_failure(self):
        import io
        from contextlib import redirect_stderr
        err = io.StringIO()
        with redirect_stderr(err):
            self.job.report_failure(self.comms, 2)
        return err.getvalue()

    def test_scheduler_mutations_require_attendance_and_reject_background_markers(self):
        (self.fix["cfg"] / "wharf").mkdir()
        (self.fix["cfg"] / "wharf/repos.json").write_bytes(self.fix["reg"].read_bytes())
        markers = ({"CLAUDE_CODE_SESSION_ATTENDED": "0"},
                   {"CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1", "CLAUDE_CODE_SESSION_ATTENDED": "1"},
                   {"AUTOFINISH_CALLER_UNATTENDED": "1"}, {"CLAUDE_UNATTENDED": "1"},
                   {"REGATTA_UNATTENDED": "1"}, {"GMAIL_RIG_SCHEDULED": "1"})
        caller = self.comms.caller_scope()
        book = self.comms.load_book(reg=caller.reg)
        acct = next(a for a in book["accounts"] if a["id"] == "acct-open")
        with patch.object(self.job, "_run", side_effect=self.fake_run), \
                patch.object(self.job, "_main_tool", return_value=HERE.parent / "bin/gmail-rig"), \
                patch.dict(os.environ, {"GMAIL_RIG_LAUNCHCTL": "/fixture/lc"}), \
                patch.object(self.job, "_locked_install", side_effect=AssertionError("installation reached")):
            doc = self.job._job_definition(self.comms, caller, book, acct, self.paths)
            path = self.fix["home"] / "Library/LaunchAgents" / (doc["Label"] + ".plist")
            path.parent.mkdir(parents=True)
            self.job._atomic_bytes(path, plistlib.dumps(doc))
            before = path.read_bytes()
            self.loaded = True
            combined = {k: v for marker in markers for k, v in marker.items()}
            combined["CLAUDE_CODE_SESSION_ATTENDED"] = "0"
            for marker in (*markers, combined, {}):
                with self.subTest(marker=marker), patch.dict(os.environ, marker), \
                        patch.object(sys.stdin, "isatty", return_value=bool(marker)):
                    self.launches.clear()
                    for flag in ("--schedule", "--unschedule"):
                        self.assertIn("unattended", self.run_cli("install", flag, code=1))
                        self.assertEqual(path.read_bytes(), before)
                        self.assertEqual(self.launches, [])
                    self.run_cli("install", "--schedule", "--check")
                    self.run_cli("install", "--schedule", "--dry-run")
                    self.assertFalse(any(a[1:2] in (["bootstrap"], ["bootout"]) for a in self.launches))
                    self.assertEqual(path.read_bytes(), before)

    @patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ATTENDED": "1"})
    def test_installer_preflight_validates_client_without_refresh_or_writes(self):
        (self.fix["cfg"] / "wharf").mkdir()
        (self.fix["cfg"] / "wharf/repos.json").write_bytes(self.fix["reg"].read_bytes())
        path = self.paths["client_path"]
        original = path.read_bytes()
        token = self.paths["token_path"].read_bytes()
        bad_clients = (None, b"{", b"[]", b"{}", b'{"client_id":" "}',
                       b'{"client_id":17}', b'{"client_id":"cid","client_secret":false}')
        with patch.object(self.job, "_run", side_effect=self.fake_run), \
                patch.object(self.job, "_main_tool", return_value=HERE.parent / "bin/gmail-rig"), \
                patch.dict(os.environ, {"GMAIL_RIG_LAUNCHCTL": "/fixture/lc"}), \
                patch.object(self.gmail, "ensure_token", side_effect=AssertionError("preflight refreshed credentials")):
            for bad in bad_clients:
                with self.subTest(client=bad):
                    if bad is None:
                        path.unlink()
                    else:
                        path.write_bytes(bad)
                    for flags in (("--check",), ("--dry-run",), ()):
                        output = self.run_cli("install", "--schedule", *flags, code=1)
                        self.assertIn("client.json", output)
                    path.write_bytes(original)
            path.chmod(0o644)
            try:
                self.assertIn("client.json", self.run_cli("install", "--schedule", "--check", code=1))
            finally:
                path.chmod(0o600)
        self.assertEqual(self.paths["token_path"].read_bytes(), token)
        self.assertEqual(self.provider.requests, [])
        self.assertFalse(any(a[1:2] in (["bootstrap"], ["bootout"]) for a in self.launches))
        self.assertFalse((self.sd / "cursor.json").exists())

    @patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ATTENDED": "1"})
    def test_dry_preflight_refuses_missing_blank_or_nonstring_access_tokens(self):
        (self.fix["cfg"] / "wharf").mkdir()
        (self.fix["cfg"] / "wharf/repos.json").write_bytes(self.fix["reg"].read_bytes())
        path = self.paths["token_path"]
        token = json.loads(path.read_text())
        missing = object()
        with patch.object(self.job, "_run", side_effect=self.fake_run), \
                patch.object(self.job, "_main_tool", return_value=HERE.parent / "bin/gmail-rig"), \
                patch.dict(os.environ, {"GMAIL_RIG_LAUNCHCTL": "/fixture/lc"}), \
                patch.object(self.gmail, "ensure_token", side_effect=AssertionError("preflight refreshed credentials")):
            for value in (missing, None, "", " \t", 17, False, [], {}):
                with self.subTest(access=value):
                    bad = dict(token)
                    if value is missing:
                        del bad["access_token"]
                    else:
                        bad["access_token"] = value
                    path.write_text(json.dumps(bad))
                    before = self.snapshot()
                    for verb in ("watch", "ideas"):
                        output = self.run_cli(verb, "--dry-run", code=2)
                        self.assertIn("run check", output)
                    for flags in (("--check",), ("--dry-run",), ()):
                        output = self.run_cli("install", "--schedule", *flags, code=1)
                        self.assertIn("run check", output)
                    self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.provider.requests, [])
        self.assertFalse(any(a[1:2] in (["bootstrap"], ["bootout"]) for a in self.launches))

    def test_installer_cursor_refusals_print_the_complete_cursor_path(self):
        (self.fix["cfg"] / "wharf").mkdir()
        (self.fix["cfg"] / "wharf/repos.json").write_bytes(self.fix["reg"].read_bytes())
        self.run_cli("watch")
        path = self.sd / "cursor.json"
        original = path.read_bytes()
        with patch.object(self.job, "_run", side_effect=self.fake_run), \
                patch.object(self.job, "_main_tool", return_value=HERE.parent / "bin/gmail-rig"), \
                patch.dict(os.environ, {"GMAIL_RIG_LAUNCHCTL": "/fixture/lc"}):
            for failure in ("expired", "invalid"):
                with self.subTest(failure=failure):
                    self.provider.dead_history = failure == "expired"
                    cursor = json.loads(original)
                    if failure == "invalid":
                        cursor["history_id"] = "invalid"
                    path.write_text(json.dumps(cursor))
                    before = self.snapshot()
                    output = self.run_cli("install", "--schedule", "--check", code=1)
                    self.assertIn(str(path), output)
                    self.assertNotIn("CURSOR_FILE", output)
                    self.assertEqual(self.snapshot(), before)

    @patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ATTENDED": "1"})
    def test_scheduler_mac_linux_check_idempotence_and_unattended_refusal(self):
        # A real registry at the saved job's standard location; no session-only override required.
        (self.fix["cfg"] / "wharf").mkdir()
        (self.fix["cfg"] / "wharf/repos.json").write_bytes(self.fix["reg"].read_bytes())
        tool = HERE.parent / "bin/gmail-rig"
        with patch.object(self.job, "_run", side_effect=self.fake_run), \
                patch.object(self.job, "_main_tool", return_value=tool), patch.dict(os.environ, {"GMAIL_RIG_LAUNCHCTL": "/fixture/lc"}):
            for system in ("Darwin", "Linux"):
                with patch.object(self.job.platform, "system", return_value=system):
                    self.run_cli("install", "--schedule", "--check", code=1)
                    self.assertFalse(list(self.fix["home"].glob("Library/LaunchAgents/*")))
                    self.run_cli("install", "--schedule")
                    plist = next(self.fix["home"].glob("Library/LaunchAgents/*"))
                    doc = plistlib.loads(plist.read_bytes())
                    self.assertEqual(doc["WorkingDirectory"], str(self.fix["home"]))
                    self.assertEqual(doc["StartInterval"], 900)
                    self.assertNotIn("acct-open", doc["Label"])
                    self.assertEqual(doc["EnvironmentVariables"]["REGATTA_UNATTENDED"], "1")
                    self.run_cli("install", "--schedule", "--check")
                    self.running = True
                    self.run_cli("install", "--schedule")  # identical loaded job remains
                    doc["StartInterval"] = 800
                    plist.write_bytes(plistlib.dumps(doc))
                    self.run_cli("install", "--schedule", code=1)
                    self.running = False
                    self.run_cli("install", "--unschedule")
            self.assertTrue(any(a[1:] == ["manager"] for a in self.launches))
            with patch.dict(os.environ, {"REGATTA_UNATTENDED": "1"}):
                self.run_cli("install", "--schedule", code=1)
            broken = self.fix["home"] / "Library/LaunchAgents" / ("dev.regatta.gmail-rig.watch." + self.paths["key"] + ".plist")
            for torn in (b'<?xml version="1.0"?><plist><dict>', b'<?xml version="1.0"?><plist><date>2020-01-01</date></plist>',
                         b'<?xml version="1.0"?><plist><dict><key>a</key><date>garbage</date></dict></plist>',
                         b'<?xml version="1.0"?><plist><key>a</key></plist>'):
                with self.subTest(torn=torn):
                    broken.write_bytes(torn)
                    broken.chmod(0o600)
                    self.assertIn("does not read", self.run_cli("install", "--schedule", "--check", code=1))

    @patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ATTENDED": "1"})
    def test_unschedule_removes_the_job_of_an_account_that_left_the_book(self):
        # D1-B of the S15 landing: the job's label needs the account's key, so once the account is
        # gone the job is found by its plist's `watch --account ID` and removed only when one matches.
        (self.fix["cfg"] / "wharf").mkdir()
        (self.fix["cfg"] / "wharf/repos.json").write_bytes(self.fix["reg"].read_bytes())
        agents = self.fix["home"] / "Library/LaunchAgents"

        def job(name, account):
            path = agents / ("dev.regatta.gmail-rig.watch." + name + ".plist")
            doc = {"Label": path.name[:-len(".plist")], "ProgramArguments": ["/usr/bin/python3", "gmail-rig", "watch", "--account", account]}
            self.job._atomic_bytes(path, plistlib.dumps(doc))
            path.chmod(0o600)
            return path

        with patch.object(self.job, "_run", side_effect=self.fake_run), \
                patch.object(self.job, "_main_tool", return_value=HERE.parent / "bin/gmail-rig"), \
                patch.dict(os.environ, {"GMAIL_RIG_LAUNCHCTL": "/fixture/lc"}):
            self.run_cli("install", "--schedule")
            plist = next(agents.glob("*.plist"))
            other = job("otherkey", "acct-other")
            hidden = job("hiddenkey", "acct-sec")
            self.raw["accounts"] = [a for a in self.raw["accounts"] if a["id"] != "acct-open"]
            self.save_book()
            for marker in ({"CLAUDE_UNATTENDED": "1"}, {"CLAUDE_CODE_SESSION_ATTENDED": "0"},
                           {"CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1"}):
                with self.subTest(marker=marker), patch.dict(os.environ, marker):
                    self.launches.clear()
                    self.assertIn("unattended", self.run_cli("--account", "acct-open", "install", "--unschedule", code=1))
                    self.assertTrue(plist.exists())
                    self.assertFalse(any(a[1:2] == ["bootout"] for a in self.launches))
            self.launches.clear()
            out = self.run_cli("--account", "ACCT-OPEN", "install", "--unschedule")
            self.assertIn("no longer in the book", out)
            self.assertFalse(plist.exists())
            self.assertTrue(other.exists() and hidden.exists())
            self.assertEqual([a[2] for a in self.launches if a[1:2] == ["bootout"]],
                             [self.comms.common.launchd_domain() + "/" + plist.name[:-len(".plist")]])
            self.assertFalse(self.loaded)
            # Nothing left to match: the plain refusal, as before.
            self.assertIn("no such account", self.run_cli("--account", "acct-open", "install", "--unschedule", code=1))
            # A hidden confidential account reads as an absent one, and its job stays.
            self.launches.clear()
            self.assertEqual(self.run_cli("--account", "acct-sec", "install", "--unschedule", code=1),
                             self.run_cli("--account", "absent", "install", "--unschedule", code=1))
            self.assertTrue(hidden.exists())
            # Several jobs name the account: refuse and remove none.
            twin = job("twinkey", "acct-other")
            self.assertIn("2 watch jobs", self.run_cli("--account", "acct-other", "install", "--unschedule", code=1))
            self.assertTrue(other.exists() and twin.exists())
            self.assertFalse(any(a[1:2] == ["bootout"] for a in self.launches))
            twin.unlink()
            # Another watch plist that does not parse refuses the road, never a traceback.
            torn = agents / "dev.regatta.gmail-rig.watch.tornkey.plist"
            torn.write_bytes(b'<?xml version="1.0"?><plist><date>2020-01-01</date></plist>')
            torn.chmod(0o600)
            self.assertIn("does not read", self.run_cli("--account", "acct-other", "install", "--unschedule", code=1))
            self.assertTrue(other.exists())
            torn.unlink()

            # jobguard's refusal stops the road before any bootout.
            def guarded(argv, *, env=None):
                if len(argv) > 1 and str(argv[1]).endswith("jobguard.py"):
                    self.launches.append(argv)
                    return subprocess.CompletedProcess(argv, 3, "", "")
                return self.fake_run(argv, env=env)

            with patch.object(self.job, "_run", side_effect=guarded):
                self.assertIn("jobguard refused", self.run_cli("--account", "acct-other", "install", "--unschedule", code=1))
            self.assertTrue(other.exists())
            self.assertFalse(any(a[1:2] == ["bootout"] for a in self.launches))
            # A registry torn between resolve_account's read and the fallback's keeps the refusal.
            calls = []

            def tears(*args, **kwargs):
                calls.append(1)
                found = self.comms.caller_scope(*args, **kwargs)
                return found if len(calls) == 1 else type(found)("torn:", attended=True, terminal=True, reg=None)

            with self.comms_with(caller_scope=tears):
                self.assertIn("no such account", self.run_cli("--account", "acct-other", "install", "--unschedule", code=1))
            self.assertTrue(other.exists())
            # A closed entry (an id two entries share) leaves `accounts` but keeps its raw id in `labels`:
            # it still reads as held, and its job stays.
            def closed(*args, **kwargs):
                book = self.comms.load_book(*args, **kwargs)
                book["labels"] = set(book.get("labels", ())) | {("sc-sec", "accounts", "acct-other")}
                return book

            with self.comms_with(load_book=closed):
                self.assertIn("no such account", self.run_cli("--account", "acct-other", "install", "--unschedule", code=1))
            self.assertTrue(other.exists())
            doc = plistlib.loads(other.read_bytes())
            # A plist whose label is not its file name is never matched.
            doc["Label"] = "dev.regatta.gmail-rig.watch.elsewhere"
            self.job._atomic_bytes(other, plistlib.dumps(doc))
            self.assertIn("no such account", self.run_cli("--account", "acct-other", "install", "--unschedule", code=1))
            self.assertTrue(other.exists())

    def _rollback_case(self, failure, system, *, loaded=True, restore="ready"):
        caller = self.comms.caller_scope()
        book = self.comms.load_book(reg=caller.reg)
        acct = next(a for a in book["accounts"] if a["id"] == "acct-open")
        reader = object.__new__(self.gmail.MailReader)
        reader.comms, reader.paths = self.comms, self.paths
        with patch.object(self.job, "_main_tool", return_value=HERE.parent / "bin/gmail-rig"):
            wanted = self.job._job_definition(self.comms, caller, book, acct, self.paths)
        path = self.fix["home"] / "Library/LaunchAgents" / (wanted["Label"] + ".plist")
        path.parent.mkdir(parents=True, exist_ok=True)
        previous = copy.deepcopy(wanted)
        previous["StartInterval"] = 800
        before = plistlib.dumps(previous) if loaded else None
        path.unlink(missing_ok=True)
        real_write = self.job._atomic_bytes
        if before is not None:
            real_write(path, before)
        self.loaded, self.running, self.timer_active = loaded, False, True
        self.launches.clear()
        bootstraps, writes, bootouts = [], [], []

        def write(dest, payload):
            writes.append(payload)
            if failure == "write" and len(writes) == 1:
                raise OSError(errno.ENOSPC, "fixture disk full")
            return real_write(dest, payload)

        def launch(argv, **kwargs):
            result = self.fake_run(argv, env=kwargs.get("env"))
            if argv[1:2] == ["bootout"]:
                bootouts.append(argv)
                if failure == "bootout-timeout" and len(bootouts) == 1:
                    raise subprocess.TimeoutExpired(argv, kwargs["timeout"])
            if argv[1:2] == ["bootstrap"]:
                bootstraps.append(path.read_bytes())
                if (len(bootstraps) == 1 and failure in ("timeout-before", "timeout-after")
                        or len(bootstraps) <= 2 and failure == "nonzero"):
                    self.loaded = failure == "timeout-after"
                    if failure.startswith("timeout"):
                        raise subprocess.TimeoutExpired(argv, kwargs["timeout"])
                    return subprocess.CompletedProcess(argv, 1, "", "")
                if restore == "reload-nonzero":
                    return subprocess.CompletedProcess(argv, 1, "", "")
                if restore == "inactive":
                    self.timer_active = False
            return result

        with patch.object(self.job.platform, "system", return_value=system), \
                patch.object(self.job, "_atomic_bytes", side_effect=write), \
                patch.object(self.job.time, "sleep"), \
                patch.object(self.job.subprocess, "run", side_effect=launch):
            with self.assertRaises(self.gmail.Refused) as caught:
                self.job._locked_install(reader, "/fixture/lc", "gui/123", path, wanted)
        if restore != "ready":
            self.assertIn("rollback could not be verified", str(caught.exception))
            self.assertNotIn("job restored", str(caught.exception))
            self.assertEqual(path.read_bytes(), before)
            return
        self.assertIn("previous job restored" if loaded else "previous unloaded state restored", str(caught.exception))
        self.assertEqual(self.loaded, loaded)
        self.assertEqual(self.launches[-1][1:2], ["print"])
        if loaded:
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(bootstraps[-1], before)
            self.assertTrue(self.timer_active)
        else:
            self.assertFalse(path.exists())
        if failure == "write":
            self.assertEqual(len(writes), 1)  # unchanged old bytes need no disk space to restore
        elif failure == "bootout-timeout":
            self.assertEqual(writes, [])
            self.assertEqual(bootstraps, [before])
            self.assertEqual(len(bootouts), 2)
        elif loaded:
            self.assertNotEqual(bootstraps[0], before)
            self.assertEqual(len(bootstraps), 3 if failure == "nonzero" else 2)

    def test_delayed_bootouts_and_transient_bootstraps_in_replacement_and_rollback(self):
        reader = self.job._reader(self.comms, "")
        with patch.object(self.job, "_main_tool", return_value=HERE.parent / "bin/gmail-rig"):
            wanted = self.job._job_definition(self.comms, reader.caller, reader.book, reader.acct, self.paths)
        path = self.fix["home"] / "Library/LaunchAgents" / (wanted["Label"] + ".plist")
        path.parent.mkdir(parents=True)
        previous = dict(wanted, StartInterval=800)
        before = plistlib.dumps(previous)
        for rollback in (False, True):
            with self.subTest(rollback=rollback):
                self.job._atomic_bytes(path, before)
                self.loaded = True
                pending, attempts, bootstrap_bytes = 0, {}, []
                self.launches.clear()

                def delayed(argv, *, env=None):
                    nonlocal pending
                    self.launches.append(argv)
                    verb = argv[1]
                    if verb == "bootout":
                        pending = 3  # successful bootout returns while still loaded
                    elif verb == "print" and pending:
                        pending -= 1
                        if not pending:
                            self.loaded = False
                    elif verb == "bootstrap":
                        self.assertFalse(pending, "bootstrap raced an unfinished bootout")
                        payload = path.read_bytes()
                        bootstrap_bytes.append(payload)
                        attempts[payload] = attempts.get(payload, 0) + 1
                        if rollback and payload != before:
                            self.loaded = True  # timeout after partially loading replacement
                            raise self.gmail.Refused("fixture bootstrap timeout")
                        if attempts[payload] == 1:
                            return subprocess.CompletedProcess(argv, 5, "", "transient")
                        self.loaded = True
                    return subprocess.CompletedProcess(argv, 0 if self.loaded else 3, "timer = active", "")

                with patch.object(self.job, "_run", side_effect=delayed), patch.object(self.job.time, "sleep"):
                    if rollback:
                        with self.assertRaisesRegex(self.gmail.Refused, "previous job restored"):
                            self.job._locked_install(reader, "/fixture/lc", "gui/123", path, wanted)
                    else:
                        self.assertEqual(self.job._locked_install(reader, "/fixture/lc", "gui/123", path, wanted), 0)
                self.assertTrue(self.loaded)
                self.assertEqual(pending, 0)
                self.assertEqual(plistlib.loads(path.read_bytes()), previous if rollback else wanted)
                self.assertEqual(len(bootstrap_bytes), 3 if rollback else 2)
                self.assertEqual(sum(a[1] == "bootout" for a in self.launches), 2 if rollback else 1)

    def test_job_unload_wait_is_bounded_and_refuses_before_bootstrap(self):
        def still_loaded(argv):
            self.assertEqual(argv[1], "print")
            return subprocess.CompletedProcess(argv, 0, "", "")

        with patch.object(self.job, "_run", side_effect=still_loaded) as run, patch.object(self.job.time, "sleep"):
            with self.assertRaisesRegex(self.gmail.Refused, "did not unload"):
                self.job._wait_unloaded("/fixture/lc", "gui/123/label")
        self.assertEqual(run.call_count, 30)

    def test_replacement_write_failure_reloads_previous_job(self):
        for system in ("Darwin", "Linux"):
            with self.subTest(system=system):
                self._rollback_case("write", system)

    def test_bootstrap_timeout_restores_previous_job_and_verifies(self):
        for system in ("Darwin", "Linux"):
            for failure in ("timeout-before", "timeout-after"):
                with self.subTest(system=system, failure=failure):
                    self._rollback_case(failure, system)

    def test_bootout_timeout_after_unload_restores_previous_job(self):
        for system in ("Darwin", "Linux"):
            with self.subTest(system=system):
                self._rollback_case("bootout-timeout", system)

    def test_nonzero_bootstrap_still_restores_previous_job(self):
        for system in ("Darwin", "Linux"):
            with self.subTest(system=system):
                self._rollback_case("nonzero", system)

    def test_rollback_failure_never_claims_the_previous_job_is_restored(self):
        for restore in ("reload-nonzero", "inactive"):
            with self.subTest(restore=restore):
                self._rollback_case("timeout-after", "Linux", restore=restore)

    def test_first_install_timeout_removes_partial_job_and_plist(self):
        for system in ("Darwin", "Linux"):
            with self.subTest(system=system):
                self._rollback_case("timeout-after", system, loaded=False)

    def test_checkout_discovery_from_repository_root_and_linked_worktree(self):
        main = self.fix["anc"]
        linked = self.root / "discovery-worktree"
        subprocess.run(["git", "-C", str(main), "worktree", "add", "--detach", str(linked)],
                       check=True, capture_output=True, timeout=10)
        for root in (main, linked):
            source = root / "modules/gmail-rig/lib/gmailwatch.py"
            source.parent.mkdir(parents=True)
            source.touch()
            with self.subTest(root=root), patch.object(self.job, "__file__", str(source)):
                self.assertEqual(self.job._main_tool(), main / "modules/gmail-rig/bin/gmail-rig")
        # A plugin install is no checkout: the job runs that copy.
        cached = self.root / "plugin-cache/regatta/gmail-rig/0.1.0/lib/gmailwatch.py"
        cached.parent.mkdir(parents=True)
        cached.touch()
        with patch.object(self.job, "__file__", str(cached)):
            self.assertEqual(self.job._main_tool(), cached.parent.parent / "bin/gmail-rig")

    @patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ATTENDED": "1"})
    def test_update_refuses_a_pass_that_starts_during_preflight(self):
        (self.fix["cfg"] / "wharf").mkdir()
        (self.fix["cfg"] / "wharf/repos.json").write_bytes(self.fix["reg"].read_bytes())
        with patch.object(self.job, "_main_tool", return_value=HERE.parent / "bin/gmail-rig"), \
                patch.dict(os.environ, {"GMAIL_RIG_LAUNCHCTL": "/fixture/lc"}):
            with patch.object(self.job, "_run", side_effect=self.fake_run):
                self.run_cli("install", "--schedule")
            path = next(self.fix["home"].glob("Library/LaunchAgents/*"))
            changed = plistlib.loads(path.read_bytes())
            changed["StartInterval"] = 800
            path.write_bytes(plistlib.dumps(changed))
            for takes_lock in (False, True):
                self.running = False
                self.launches.clear()
                fd = None

                def start_during_preflight(argv, *, env=None):
                    nonlocal fd
                    result = self.fake_run(argv, env=env)
                    if argv[1:2] == ["api"] and argv[2].endswith("/labels/bug"):
                        self.running = True
                        if takes_lock:
                            fd = os.open(self.sd / "watch.lock", os.O_RDWR)
                            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    return result

                try:
                    with self.subTest(takes_lock=takes_lock), patch.object(self.job, "_run", side_effect=start_during_preflight):
                        self.run_cli("install", "--schedule", code=1)
                        self.assertFalse(any(a[1:2] == ["bootout"] for a in self.launches))
                        self.assertGreaterEqual(sum(a[1:2] == ["print"] for a in self.launches), 2)
                        self.assertEqual(plistlib.loads(path.read_bytes())["StartInterval"], 800)
                finally:
                    if fd is not None:
                        os.close(fd)

    def test_logbook_real_reader_rejects_missing_multiple_invalid_and_unreadable_values(self):
        env = self.job._job_env(self.comms)
        gh, repo = self.job._logbook(self.comms.common, env, probe=True)
        self.assertEqual(repo, "example/logbook")
        self.assertEqual(Path(gh).name, "gh")
        self.logbook_file.unlink()
        with self.assertRaises(self.gmail.Refused):
            self.job._logbook(self.comms.common, env)
        for bad in (b"one/repo\ntwo/repo\n", b"not a repository\n", b"\xff"):
            with self.subTest(value=bad):
                self.logbook_file.write_bytes(bad)
                with self.assertRaises(self.gmail.Refused):
                    self.job._logbook(self.comms.common, env)
        self.run_cli("watch")
        self.provider.dead_history = True
        with patch.dict(os.environ, {"GMAIL_RIG_SCHEDULED": "1"}):
            self.assertIn("could not report", self.run_cli("watch", code=2))

    def test_health_uses_the_installers_entire_job_definition(self):
        caller = self.comms.caller_scope()
        book = self.comms.load_book(reg=caller.reg)
        acct = next(a for a in book["accounts"] if a["id"] == "acct-open")
        with patch.object(self.job, "_main_tool", return_value=HERE.parent / "bin/gmail-rig"), \
                patch.object(self.job, "_launcher", return_value="/fixture/lc"), \
                patch.object(self.job, "_run", side_effect=self.fake_run):
            self.loaded = True
            wanted = self.job._job_definition(self.comms, caller, book, acct, self.paths)
            path = self.fix["home"] / "Library/LaunchAgents" / (wanted["Label"] + ".plist")
            path.parent.mkdir(parents=True)
            self.job._atomic_bytes(path, plistlib.dumps(wanted))
            self.assertTrue(self.job.check_state(self.comms, caller, book, acct)[0])
            # Another python3 first on the checker's PATH is no drift while the job's still runs.
            other = self.root / "other-python3"
            other.write_text("#!/bin/sh\n")
            other.chmod(0o700)
            moved = copy.deepcopy(wanted)
            moved["ProgramArguments"][0] = str(other)
            self.job._atomic_bytes(path, plistlib.dumps(moved))
            self.assertTrue(self.job.check_state(self.comms, caller, book, acct)[0])
            corrupt = []
            gone = copy.deepcopy(wanted)
            gone["ProgramArguments"][0] = str(self.root / "missing-python3")
            corrupt.append(gone)
            args = copy.deepcopy(wanted)
            args["ProgramArguments"] = ["/missing/gmail-rig"]
            corrupt.append(args)
            for marker in ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED", "GMAIL_RIG_SCHEDULED"):
                missing = copy.deepcopy(wanted)
                del missing["EnvironmentVariables"][marker]
                corrupt.append(missing)
            empty = copy.deepcopy(wanted)
            empty["EnvironmentVariables"] = {}
            corrupt.append(empty)
            for doc in corrupt:
                with self.subTest(doc=doc):
                    self.job._atomic_bytes(path, plistlib.dumps(doc))
                    self.assertFalse(self.job.check_state(self.comms, caller, book, acct)[0])

    def test_health_and_install_check_preserve_saved_path_after_override_disappears(self):
        (self.fix["cfg"] / "wharf").mkdir()
        (self.fix["cfg"] / "wharf/repos.json").write_bytes(self.fix["reg"].read_bytes())
        caller = self.comms.caller_scope()
        book = self.comms.load_book(reg=caller.reg)
        acct = next(a for a in book["accounts"] if a["id"] == "acct-open")
        with patch.object(self.job, "_main_tool", return_value=HERE.parent / "bin/gmail-rig"), \
                patch.object(self.job, "_same_tool", return_value=True), \
                patch.object(self.job, "_launcher", return_value="/fixture/lc"), \
                patch.object(self.job, "_run", side_effect=self.fake_run):
            self.loaded = True
            wanted = self.job._job_definition(self.comms, caller, book, acct, self.paths)
            path = self.fix["home"] / "Library/LaunchAgents" / (wanted["Label"] + ".plist")
            path.parent.mkdir(parents=True)
            self.job._atomic_bytes(path, plistlib.dumps(wanted))
            before = path.read_bytes()
            with patch.dict(os.environ):
                os.environ.pop("GMAIL_RIG_JOB_PATH", None)
                self.assertTrue(self.job.check_state(self.comms, caller, book, acct)[0])
                self.run_cli("install", "--schedule", "--check")
                self.assertEqual(path.read_bytes(), before)
                # PATH retention must not excuse another environment change.
                del wanted["EnvironmentVariables"]["REGATTA_UNATTENDED"]
                self.job._atomic_bytes(path, plistlib.dumps(wanted))
                self.assertFalse(self.job.check_state(self.comms, caller, book, acct)[0])

    @patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ATTENDED": "1"})
    def test_real_linux_shim_writes_a_timer_from_the_rig_plist(self):
        (self.fix["cfg"] / "wharf").mkdir()
        (self.fix["cfg"] / "wharf/repos.json").write_bytes(self.fix["reg"].read_bytes())
        ctl, units = self.root / "ctl", self.root / "units"
        ctl.write_text('''#!/usr/bin/env python3
import sys
from pathlib import Path
args = sys.argv[2:]
state = Path.home() / "timer-state"
if args[0] == "is-system-running":
    print("running")
elif args[0] == "show" and state.exists():
    for unit in args[1:]:
        if unit.endswith((".service", ".timer")):
            active = state.read_text() if unit.endswith(".timer") else "inactive"
            print("Id=" + unit + "\\nLoadState=loaded\\nActiveState=" + active + "\\nMainPID=0\\n")
elif args[0] == "enable":
    state.write_text("active")
elif args[0] == "disable":
    state.unlink(missing_ok=True)
''')
        ctl.chmod(0o700)
        shim = HERE.parents[1] / "wharf-runs/bin/systemd-launchctl"
        env = {"GMAIL_RIG_LAUNCHCTL": str(shim), "SYSTEMD_LAUNCHCTL_SYSTEMCTL": str(ctl),
               "SYSTEMD_LAUNCHCTL_UNITS": str(units)}
        with patch.dict(os.environ, env), patch.object(self.job, "_main_tool", return_value=HERE.parent / "bin/gmail-rig"), \
                patch.object(self.job.platform, "system", return_value="Linux"):
            self.run_cli("install", "--schedule")
            caller = self.comms.caller_scope()
            book = self.comms.load_book(reg=caller.reg)
            acct = next(a for a in book["accounts"] if a["id"] == "acct-open")
            self.assertTrue(self.job.check_state(self.comms, caller, book, acct)[0])
            (self.fix["home"] / "timer-state").write_text("inactive")
            self.assertFalse(self.job.check_state(self.comms, caller, book, acct)[0])
            self.run_cli("install", "--schedule", "--check", code=1)
            self.run_cli("install", "--schedule")
            self.assertEqual((self.fix["home"] / "timer-state").read_text(), "active")
            self.assertTrue(self.job.check_state(self.comms, caller, book, acct)[0])
            self.run_cli("install", "--schedule", "--check")
        timer = next(units.glob("*.timer")).read_text()
        service = next(units.glob("*.service")).read_text()
        self.assertIn("OnUnitActiveSec=900", timer)
        self.assertIn("WantedBy=timers.target", timer)
        self.assertIn("WorkingDirectory=" + str(self.fix["home"]), service)
        self.assertIn("REGATTA_UNATTENDED=1", service)


if __name__ == "__main__":
    HERE = Path(__file__).resolve().parent
    ROOT = reading.suite_root()
    sys.path.insert(0, str(HERE.parents[1] / "regatta/tests"))
    import own_config
    own_config.own(ROOT, "modules/gmail-rig/tests/check.sh")
    loader = importlib.machinery.SourceFileLoader("gmail_watch_cli", str(HERE.parent / "bin/gmail-rig"))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    CLI = importlib.util.module_from_spec(spec)
    loader.exec_module(CLI)
    reading.ROOT, reading.CLI = ROOT, CLI
    # The reset and privacy assertions of Reading are shared; only this class's cases run.
    unittest.main()
