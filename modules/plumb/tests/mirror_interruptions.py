"""interruptions over other hosts' mirrored transcripts: synthetic repos and hosts only, no network."""
import datetime as dt
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

MOD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MOD / "lib"))
import find_core  # noqa: E402
sys.path.insert(0, str(Path(find_core.hooks()).parent / "tests"))
import own_config  # noqa: E402

PEER = "/root/projects/"  # a peer's home, as its transcripts spell it
QXCI = os.sep + "home/qxci/projects/"  # another, whose user no host has


class MirrorInterruptions(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix="interruptions-mirror-")
        self.addCleanup(scratch.cleanup)
        self.T = Path(scratch.name).resolve()
        self.projects = self.T / "client/projects"
        self.own = self.projects / "transcripts/open/local.jsonl"
        self.top = self.T / "config/wharf/transcripts"
        self.live = self.top / "laptop/.claude/projects"
        self.archive = self.top / "laptop/projects/transcripts"
        self.peer = self.live / "-root-projects-open/peer.jsonl"
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("REGATTA", "CLAUDE", "INTERRUPTIONS_", "DISPATCH_", "GATHER_"))}
        self.env.update(HOME=str(self.T / "client"), REGATTA_CONFIG=str(self.T / "config"),
                        CLAUDE_REPOS_JSON=str(self.T / "repos.json"), ACCOUNTS_FILE=str(self.T / "accounts.json"),
                        INTERRUPTIONS_PROJECTS=str(self.projects), INTERRUPTIONS_SOURCES=str(self.projects / "transcripts"),
                        INTERRUPTIONS_LOGINS="", INTERRUPTIONS_RUNS=str(self.T / "runs"),
                        INTERRUPTIONS_OUTBOX=str(self.T / "outbox"), ATTENTION_LOG_DIR=str(self.T / "attention"),
                        PYTHONDONTWRITEBYTECODE="1", TMPDIR=str(self.T))
        with patch.dict(os.environ, self.env):
            own_config.own(self.T, "mirror_interruptions.py")
        for key, value in (("wharf-runs/host", "buildbox"), ("regatta/projects", str(self.projects))):
            (self.T / "config" / key).parent.mkdir(parents=True, exist_ok=True)
            (self.T / "config" / key).write_text(value + "\n")
        self.registry({"open": {}, "qz-sealed": {}}, pub={"repos": ["open"]})
        self.now = dt.datetime.now(dt.timezone.utc).isoformat()

    def registry(self, repos, **scopes):
        scopes["closed"] = {"repos": ["qz-sealed"], "confidential": True}
        (self.T / "repos.json").write_text(json.dumps({"repos": repos, "scopes": scopes}))

    def say(self, uuid, question="paste this", cwd=PEER + "open"):
        return {"type": "assistant", "uuid": uuid, "sessionId": "shared-session", "timestamp": self.now, "cwd": cwd,
                "message": {"content": [{"type": "text", "text":
                    "Do this now\n```sh\necho sample\n```\nWAITING FOR YOU — " + question}]}}

    def stop(self, uuid):
        return {"type": "user", "uuid": uuid, "isMeta": True, "sessionId": uuid, "timestamp": self.now, "cwd": PEER + "open",
                "message": {"content": "Stop hook feedback:\nresend it: a corrected line"}}

    def prompt(self, text):
        return {"type": "user", "uuid": "p-" + text[:9], "timestamp": self.now, "cwd": PEER + "open", "message": {"content": text}}

    def ask(self, cwd=PEER + "open"):
        return {"type": "assistant", "uuid": "question", "timestamp": self.now, "cwd": cwd,
                "message": {"content": [{"type": "tool_use", "id": "ask-a", "name": "AskUserQuestion", "input": {"questions": [
                    {"question": "Pick?", "options": [{"label": "blue (Recommended)"}, {"label": "green"}]}]}}]}}

    def answer(self, choice, cwd=PEER + "open"):
        return {"type": "user", "uuid": "answer-" + choice, "timestamp": self.now, "cwd": cwd,
                "toolUseResult": {"answers": {"Pick?": choice}},
                "message": {"content": [{"type": "tool_result", "tool_use_id": "ask-a"}]}}

    def put(self, path, *rows, days_old=0):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(r) + "\n" for r in rows))
        os.utime(path, (time.time() - days_old * 86400,) * 2)

    def run_tool(self, script, *args):
        r = subprocess.run([sys.executable, "-c", script, str(MOD / "bin/interruptions"), *args], env=self.env,
                           stdin=subprocess.DEVNULL, text=True, capture_output=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout

    def report(self, *args, guarded="", days="0", text=False):
        """The tool's JSON with every row (or its text), failing where it opens GUARDED."""
        out = self.run_tool("import builtins, runpy, sys\n"
                            "real, shut = builtins.open, sys.argv.pop()\n"
                            "def checked(path, *a, **k):\n"
                            "    if str(path) == shut:\n        raise AssertionError('a fenced transcript was opened')\n"
                            "    return real(path, *a, **k)\n"
                            "builtins.open = checked\n"
                            "sys.argv = sys.argv[1:]\n"
                            "runpy.run_path(sys.argv[0], run_name='__main__')\n",
                            "--no-memo", "--days", days, *([] if text else ["--json", "--list", "all"]), *args, str(guarded))
        return out if text else json.loads(out)

    def inside(self, body):
        """BODY's last printed line as JSON, run with bin/interruptions loaded as `m`."""
        return json.loads(self.run_tool(
            "import importlib.machinery, importlib.util, json, sys\n"
            "loader = importlib.machinery.SourceFileLoader('interruptions', sys.argv[1])\n"
            "m = importlib.util.module_from_spec(importlib.util.spec_from_loader('interruptions', loader))\n"
            "loader.exec_module(m)\n" + body).splitlines()[-1])

    def test_a_row_two_hosts_hold_counts_once_and_every_row_names_its_host(self):
        both = self.say("copied")
        self.put(self.own, both)
        self.put(self.peer, both, self.say("peer-only"))
        self.put(self.top / "laptop/.claude-acct-a/projects/-root-projects-open/fork.jsonl", both, self.say("peer-only"))
        with open(self.peer, "a", encoding="utf-8") as f:
            f.write('{"type": "assistant", "message": {"content": "WAITING FOR YOU, a line cut sho')
        got = self.report()
        self.assertEqual(sorted((r["host"], r["project"], r["kind"]) for r in got["rows"]),
                         [("buildbox", "open", "paste"), ("laptop", "open", "paste")])
        self.assertFalse([k for r in got["rows"] for k in r if k.startswith("_")])
        self.assertEqual(self.report("--timeout", "50"), got)
        text = self.report("--list", "all", text=True)
        self.assertEqual(sum("@laptop" in line for line in text.splitlines()), 1)
        self.assertIn("Mirrored hosts: laptop (no whole copy recorded, 2 sessions in 8 days). Permission and notice rows, relays, "
                      "gate corrections, memo items, trust and run records are buildbox's alone.", text)
        self.assertIn("Mirrored hosts: laptop", self.report(text=True))

    def test_an_empty_mirror_changes_nothing(self):
        self.put(self.own, self.say("own"), self.ask(), self.answer("green"))
        none = self.report()
        self.assertEqual(none["peers"], {})
        self.assertTrue(none["coverage"].startswith("No other host's transcripts read. "))
        self.top.mkdir(parents=True)
        self.assertEqual(self.report(), none)
        self.assertNotIn("No other host's", self.report("--list", "all", text=True))

    def test_an_answer_given_here_stands_and_a_copy_adds_a_missing_one(self):
        self.put(self.own, self.ask(), self.answer("blue (Recommended)"))
        self.put(self.peer, self.ask(), self.answer("green"))
        rows = self.report()["rows"]
        self.assertEqual([(r["host"], r["kind"], r["answer"]) for r in rows], [("buildbox", "recommended", "blue (Recommended)")])
        self.put(self.own, self.ask())
        rows = self.report()["rows"]
        self.assertEqual([(r["host"], r["kind"], r["answer"]) for r in rows], [("buildbox", "other-option", "green")])
        # under a scope the answer may stand on a line another confidential scope's folder holds
        self.own.unlink()
        self.put(self.peer, self.ask(), self.answer("green", cwd=PEER + "qz-sealed"))
        self.assertEqual([r["answer"] for r in self.report("--scope", "pub")["rows"]], ["green"])

    def test_a_mirrored_repeat_is_judged_by_its_sessions_first_prompt(self):
        brief = "You are an unattended session started by dispatch on laptop at noon."
        launched = "<command-message>finish</command-message>\n<command-name>/finish</command-name>\n<command-args>topic --unattended</command-args>"
        talk = {"type": "assistant", "uuid": "a", "timestamp": self.now, "cwd": PEER + "open", "message": {"content": []}}
        nudge = "dispatch-rc watcher: your last turn ended on an API error (x)"
        for name, rows in (("run", [self.prompt(brief), talk]), ("land", [self.prompt(launched)]), ("nudge", [self.prompt(nudge)]),
                           ("probed", [self.prompt("reply with the single word ok"), talk]),
                           ("typed", [self.prompt("fix the build"), talk]), ("hailed", [self.prompt("HAIL ask from skipper: x — y")]),
                           ("cut", [talk]), ("bare", []), ("late", [talk, self.prompt("and now this")])):
            self.put(self.peer.with_name(name + ".jsonl"), *rows, self.stop(name))
        got = self.report()
        self.assertEqual({r["session"]: r["kind"] for r in got["rows"]}, {
            "run": "unattended", "land": "unattended", "nudge": "unattended", "probed": "unattended", "typed": "whole", "hailed": "whole",
            "cut": "unknown", "bare": "unknown", "late": "unknown"})
        self.assertEqual((got["total"], got["channels"]["repeat"]["in_total"]), (2, 2))
        self.assertEqual(got["outside_total"], {"relay": 0, "gate": 0, "unattended": 4, "unknown": 3})
        self.assertIn(" 3 mirrored repeats whose session's first prompt was not copied are outside the total.", got["coverage"])
        # an image alone is a prompt too: a person's
        shown = dict(self.prompt("x"), message={"content": [{"type": "image", "source": {}}]})
        self.put(self.peer.with_name("cut.jsonl"), shown, talk, self.stop("cut"))
        self.assertEqual([r["kind"] for r in self.report()["rows"] if r["session"] == "cut"], ["whole"])
        # a row Claude Code wrote itself is none
        for said, kind in (({"isCompactSummary": True}, "unknown"), ({"origin": {"kind": "task-notification"}}, "unknown"),
                           ({"origin": {"kind": "human"}}, "whole")):
            self.put(self.peer.with_name("cut.jsonl"), dict(self.prompt("so far"), **said), talk, self.stop("cut"))
            self.assertEqual([r["kind"] for r in self.report()["rows"] if r["session"] == "cut"], [kind], said)
        # a person's fork of a launched run: the copied block is the run's, the one after the copy the person's
        def at(row, minutes):
            return dict(row, timestamp=(dt.datetime.fromisoformat(self.now) + dt.timedelta(minutes=minutes)).isoformat())
        mark = {"type": "forked-from", "from": {"sessionId": "run"}, "cutoff": at({}, -8)["timestamp"]}
        fork = self.peer.with_name("cut.jsonl")
        for first in ("/finish topic --unattended", launched, brief):
            copied = [at(self.prompt(first), -9), at(self.stop("source"), -8), mark]
            rows = [*copied, at(self.prompt("now with me"), -2), at(self.stop("after"), -1)]
            self.put(fork, *(dict(r, sessionId="fork") for r in rows))  # one id on every row, as a fork is written
            self.assertEqual(sorted(r["kind"] for r in self.report()["rows"] if r["session"] == "fork"), ["unattended", "whole"], first)
        self.put(fork, *copied, at(self.stop("after"), -1))
        self.assertEqual({r["session"]: r["kind"] for r in self.report()["rows"]}["after"], "unattended")
        # an unattended /finish typed later counts in the part of the fork it stands in, in a plain session for all of it
        later = [at(self.prompt("/finish topic --unattended"), -1), self.stop("later")]
        yours = [at(self.prompt("fix the build"), -9), at(self.stop("source"), -8)]
        for rows, kinds in (([*copied, at(self.prompt("now with me"), -3), *later], {"source": "unattended", "later": "unattended"}),
                            ([*yours, mark, *later], {"source": "whole", "later": "unattended"}),
                            ([*yours, *later], {"source": "unattended", "later": "unattended"})):
            self.put(fork, *rows)
            got = {r["session"]: r["kind"] for r in self.report()["rows"]}
            self.assertEqual({k: got[k] for k in kinds}, kinds, rows)
        # a fork of the fork copies the person's block too: the first fork's word stands, whichever is read first
        mine = [at(self.prompt("now with me"), -4), at(self.stop("mine"), -3)]
        again = [*copied[:2], *mine, dict(mark, cutoff=at({}, -3)["timestamp"]), at(self.prompt("go on"), -2)]
        for first, second in (("cut", "zz"), ("zz", "cut")):
            self.put(self.peer.with_name(first + ".jsonl"), *copied, *mine)
            self.put(self.peer.with_name(second + ".jsonl"), *again)
            self.assertEqual([r["kind"] for r in self.report()["rows"] if r["session"] == "mine"], ["whole"], first)
        self.peer.with_name("zz.jsonl").unlink()
        # this host's own, with the same rows, are judged as they were
        self.put(self.own, talk, self.stop("cut"))
        self.assertEqual({r["host"]: r["kind"] for r in self.report()["rows"] if r["session"] == "cut"}, {"buildbox": "whole"})
        # nor by what a copy of the same session holds
        self.put(self.peer, dict(self.prompt("/finish topic --unattended"), sessionId="cut"))
        self.assertEqual({r["host"]: r["kind"] for r in self.report()["rows"] if r["session"] == "cut"}, {"buildbox": "whole"})
        # a copy that holds a block before a reply this host holds takes nothing from this host's rows
        self.put(self.own, self.say("reply"))
        self.put(self.peer, self.stop("block"), self.say("reply"))
        self.assertIn(("buildbox", "handoff"), [(r["host"], r["channel"]) for r in self.report()["rows"]])

    def test_a_hand_off_after_an_unknown_repeat_is_counted_once(self):
        plain = dict(self.say("before"), message={"content": [{"type": "text", "text": "All done."}]})
        block, resend, first = self.stop("block"), self.say("resend"), self.prompt("fix the build")
        interim = dict(plain, uuid="interim", message={"content": [{"type": "text", "text": "Fixing the link."}]})
        for name, rows, channels, total in (
                ("no first prompt", [plain, block, resend], ["handoff", "repeat"], 1),
                ("handed off earlier too", [self.say("early"), self.prompt("go on"), plain, block, resend], ["handoff", "handoff", "repeat"], 2),
                ("a text before the resend", [self.say("before"), block, interim, resend], ["handoff", "repeat"], 1),
                ("handed off before the block too", [self.say("before"), block, resend], ["handoff", "repeat"], 1),
                ("a person's", [first, plain, block, resend], ["repeat"], 1),
                ("a launched run's", [self.prompt("/finish topic --unattended"), plain, block, resend], ["repeat"], 0)):
            self.put(self.peer, *rows)
            got = self.report()
            self.assertEqual((sorted(r["channel"] for r in got["rows"]), got["total"]), (channels, total), name)

    def test_an_odd_record_in_a_copy_costs_that_record_alone(self):
        odd = [dict(self.prompt("x"), message=m, isMeta=meta) for m in ("hello", ["x"], {"content": 5}) for meta in (False, True)]
        self.put(self.own, self.say("own"))
        odd += [dict(row, **{k: v}) for row in (self.say("o"), self.stop("o")) for k, v in
                (("timestamp", 5), ("timestamp", "0001-01-01T00:00:00+14:00"), ("timestamp", "9999-12-31T23:59:59-12:00"),
                 ("uuid", ["a"]), ("sessionId", 5), ("sessionId", ["a"]), ("cwd", [PEER + "qz-sealed"]))]
        odd.append(dict(self.say("t"), message={"content": [{"type": "text", "text": {"WAITING FOR YOU": 1}}]}))
        for asked in (5, ["a"], None, [{"question": ["a"]}], [{"question": "Pick?", "options": 5}],
                      [{"question": "Pick?", "options": ["a"]}], [{"question": "Pick?", "options": [{"label": 5}]}]):
            use = {"type": "tool_use", "id": "x", "name": "AskUserQuestion", "input": {"questions": asked}}
            odd.append(dict(self.ask(), uuid="q", message={"content": [use]}))
        odd.append(dict(self.say("m"), uuid=None, message=dict(self.say("m")["message"], id=["a"])))
        self.put(self.peer.with_name("asked.jsonl"), self.ask(), dict(self.answer("a"), toolUseResult={"answers": {"Pick?": 5}}),
                 dict(self.answer("b"), toolUseResult={"answers": {"Pick?": "green"}, "annotations": {"Pick?": 5}}),
                 dict(self.answer("c"), message={"content": [{"type": "tool_result", "tool_use_id": ["a"]}]}))
        self.put(self.peer, *odd, self.say("peer"), self.stop("peer"))
        with open(self.peer, "a", encoding="utf-8") as f:
            f.write('{"type": "assistant", "message": {"content": "WAITING FOR YOU"}, "x": %s1%s}\n' % ("[" * 200000, "]" * 200000))
        for args in ((), ("--scope", "pub")):
            got = self.report(*args)
            self.assertEqual(sorted((r["host"], r["kind"]) for r in got["rows"]),
                             [("buildbox", "paste"), ("laptop", "declined"), ("laptop", "paste"), ("laptop", "unknown")], args)

    def test_a_row_a_fork_on_another_host_copied_stays_the_sessions_it_happened_in(self):
        rows = [self.ask(), self.answer("green"), self.say("reply")]
        self.put(self.top / "studio/.claude/projects/-root-projects-open/source.jsonl", *(dict(r, sessionId="source") for r in rows))
        mark = {"type": "forked-from", "from": {"sessionId": "source"}, "cutoff": self.now}
        self.put(self.peer, *(dict(r, sessionId="fork") for r in [*rows, mark]))
        self.assertEqual(sorted((r["host"], r["session"], r["channel"]) for r in self.report()["rows"]),
                         [("studio", "source", "ask"), ("studio", "source", "handoff")])

    def test_half_an_emoji_in_a_copy_ends_no_list(self):
        self.put(self.own, self.say("own"))
        self.put(self.peer, self.say("peer", "half \ud83d"))
        self.assertIn("half \\ud83d", self.report("--list", "all", text=True))

    def test_a_confidential_folder_is_never_opened_and_a_scope_reads_its_own(self):
        shut = self.live / "-root-projects-qz-sealed/closed.jsonl"
        self.put(self.peer, self.say("open-message"))
        self.put(shut, self.say("closed-message", "PRIVATE-WORD", PEER + "qz-sealed"))
        for args in ((), ("--scope", "pub")):
            got = self.report(*args, guarded=shut)
            self.assertEqual([r["project"] for r in got["rows"]], ["open"], args)
        self.put(self.own, self.say("own"))
        got = self.report("--scope", "closed", guarded=shut)
        self.assertEqual((got["rows"], got["peers"], got.get("partial")), ([], {}, None))
        self.assertIn("No other host's transcripts read: a confidential scope's pass reads its own host alone.", got["coverage"])

    def test_a_mirrored_row_under_a_confidential_cwd_is_blank(self):
        self.put(self.peer, self.say("m1", "OPEN-WORD"), self.say("m2", "PRIVATE-WORD", PEER + "qz-sealed/notes"),
                 self.say("m3", "PRIVATE-WORD", "/srv/work/qz-sealed"), self.say("m4", "ODD-WORD", "/srv/elsewhere"),
                 self.say("m5", "PRIVATE-WORD", PEER + "fleet/projects/qz-sealed"))
        got = self.report()
        self.assertNotIn("PRIVATE-WORD", json.dumps(got))
        blank = [r for r in got["rows"] if r.get("fenced")]
        self.assertEqual([(r["project"], r["question"], r["session"], r["host"]) for r in blank], [("(confidential)", "", "", "laptop")] * 3)
        self.assertEqual(sorted(r["question"].split()[-1] for r in got["rows"] if not r.get("fenced")), ["ODD-WORD", "OPEN-WORD"])
        self.assertEqual(got["total"], 5)
        text = self.report("--list", "all", text=True)
        self.assertNotIn("PRIVATE-WORD", text)
        self.assertIn("(3 rows of a confidential scope: counted, not listed — its own pass on the host they are from reads them)", text)
        got = self.report("--scope", "pub")
        self.assertEqual(sorted(r["question"].split()[-1] for r in got["rows"]), ["ODD-WORD", "OPEN-WORD"])

    def test_an_open_scope_keeps_a_mirrored_transcript_by_its_repository(self):
        self.registry({"open": {}, "clients/open": {}, "open-extra": {}, "clients/acme": {}},
                      pub={"repos": ["open"]}, wild={"repos": ["clients/*"]}, far={"repos": ["/srv/work/tool", "/srv/lab-*"]},
                      other={"repos": ["open-extra"]}, bad={"repos": 5}, odd=["open"], both={"repos": ["open", "clients/open"]},
                      sub={"repos": ["open/sub"]}, whole={"repos": [QXCI + "loose", QXCI + "lab-*"]})
        for folder, cwd in (("-root-projects-open", "open"), ("-root-projects-open-docs", "open/docs"),
                            ("-root-projects-open-extra", "open-extra"), ("-root-projects-clients-acme", "clients/acme"),
                            ("-root-projects-clients-newco", "clients/newco/.claude/" + "worktrees/x")):
            self.put(self.live / folder / "x.jsonl", self.say(cwd, "IN:" + folder, PEER + cwd))
        self.put(self.archive / "open/2026-01-01-aaaaaaaa.jsonl", self.say("arch", "IN:archive", PEER + "open"))
        self.put(self.archive / "open/2026-01-01-bbbbbbbb.jsonl", self.say("twin", "IN:twin", PEER + "clients/open/docs"))
        for folder, cwd in (("tool", "/srv/work/tool/docs"), ("lab-a", "/srv/lab-a"), ("tools", "/srv/work/tools")):
            self.put(self.archive / folder / "2026-01-01-dddddddd.jsonl", self.say(cwd, "IN:" + cwd, cwd))
        for home, name in ((QXCI, "loose/docs"), (QXCI, "lab-b"), (QXCI, "looser"), (PEER, "loose")):
            self.put(self.live / (home + name).replace("/", "-") / "x.jsonl", self.say(home + name, "IN:" + home + name, home + name))
        def read(scope, days="0"):
            got = self.report("--scope", scope, days=days)
            return sorted(r["question"].split("IN:")[1] for r in got["rows"]), got.get("unavailable_sources")
        self.assertEqual(read("pub"), (["-root-projects-open", "-root-projects-open-docs", "archive"], None))
        self.assertEqual(read("wild"), (["-root-projects-clients-acme", "-root-projects-clients-newco", "twin"], None))
        self.assertEqual(read("far"), (["/srv/lab-a", "/srv/work/tool/docs"], None))
        self.assertEqual(read("whole"), ([QXCI + "lab-b", QXCI + "loose/docs"], None))  # by the path on that host, never another home's
        self.assertEqual((read("bad"), read("odd")), (([], None), ([], None)))
        nowhere = self.say("nowhere", "IN:nowhere")
        del nowhere["cwd"]
        self.put(self.archive / "open/2026-01-01-cccccccc.jsonl", nowhere, days_old=5)
        self.assertEqual(read("pub")[1], ["ambiguous mirrored transcript folder"])
        self.assertEqual((read("pub", days="1")[1], read("other")[1]), (None, None))  # out of the window; no repo of that name
        if os.getuid():  # two reasons are both said
            (self.top / "studio").mkdir(mode=0)
            self.assertEqual(read("pub")[1], ["ambiguous mirrored transcript folder", "transcript mirror"])
            (self.top / "studio").chmod(0o755)
        got = read("both")
        self.assertEqual((got[1], "nowhere" in got[0]), (None, True))  # each repo of that name is the scope's
        # a nested checkout another scope lists is that scope's, though `repos` lacks it
        self.put(self.live / "-root-projects-open-sub/x.jsonl", self.say("sub", "IN:sub", PEER + "open/sub"))
        self.assertNotIn("sub", read("pub")[0])
        self.assertEqual(read("sub"), (["sub"], None))
        # another open scope's entry that is a link loop costs this one nothing
        (self.T / "loop").symlink_to(self.T / "loop")
        self.registry({"open": {}}, pub={"repos": ["open"]}, far={"repos": [str(self.T / "loop/x")]})
        self.assertEqual((read("pub")[1], "archive" in read("pub")[0]), (None, True))
        # a registered absolute repo is a relative glob's too, a folder no repo names is not
        self.registry({"open": {}, "/srv/work/tool": {}}, all={"repos": ["*"]})
        got = read("all")[0]
        self.assertEqual([x for x in got if x.startswith("/srv")], ["/srv/work/tool/docs"])

    def test_peers_give_each_hosts_copy_age_and_its_sessions_of_eight_days(self):
        sid = "0a1b2c3d-1111-2222-3333-444455556666"
        self.put(self.live / "-root-projects-open" / (sid + ".jsonl"), self.say("one"))
        self.put(self.archive / "open/2026-01-01-0a1b2c3d.jsonl", self.say("one"))
        self.put(self.peer, self.say("five"), days_old=5)
        self.put(self.peer.with_name("old.jsonl"), self.say("ten"), days_old=10)
        self.put(self.top / "studio/.claude/projects/-root-projects-open/s.jsonl", self.say("gone"), days_old=20)
        (self.top / "laptop.at").write_text(str(int(time.time()) - 600) + "\n")
        for days in ("0", "1", "30"):
            peers = self.report(days=days)["peers"]
            self.assertEqual(peers["studio"], {"stamp_age_s": None, "sessions": 0}, days)
            self.assertEqual(peers["laptop"]["sessions"], 2, days)
            self.assertTrue(600 <= peers["laptop"]["stamp_age_s"] < 700, peers)
        self.assertIn("laptop (copied 10 min ago, 2 sessions in 8 days); studio (no whole copy recorded", self.report(text=True))
        # a host named after a confidential scope's repository is counted, never named; two share a row, its age their oldest
        self.put(self.own, self.say("own"))
        (self.T / "config/wharf-runs/host").write_text("qz-sealed\n")
        (self.top / "studio").rename(self.top / "qz-sealed-a")
        self.put(self.top / "qz-sealed-b/.claude/projects/-root-projects-open/b.jsonl", self.say("b"))
        for stamped, bare in ("ab", "ba"):
            (self.top / ("qz-sealed-%s.at" % stamped)).write_text(str(int(time.time()) - 600) + "\n")
            (self.top / ("qz-sealed-%s.at" % bare)).unlink(missing_ok=True)
            got = self.report()
            self.assertEqual(sorted(got["peers"]), ["(confidential)", "laptop"])
            self.assertEqual(got["peers"]["(confidential)"], {"stamp_age_s": None, "sessions": 1}, stamped)
        self.assertEqual({r["host"] for r in got["rows"]}, {"this host", "(confidential)", "laptop"})
        for out in (json.dumps(got), self.report(text=True), self.report("--list", "all", text=True)):
            self.assertNotIn("qz-sealed", out)
            self.assertIn("trust and run records are this host's alone.", out)
        self.assertEqual(self.report("--scope", "closed")["coverage"].split()[-2], "qz-sealed's")  # its own pass names it
        self.registry({"open": {}, "qz-sealed": {}, "vx-hidden": {}}, second={"repos": ["vx-hidden"], "confidential": True})
        (self.T / "config/wharf-runs/host").write_text("vx-hidden\n")
        self.assertNotIn("vx-hidden", json.dumps(self.report("--scope", "closed")))  # no other scope's does

    def test_a_mirror_that_cannot_be_judged_is_not_read_and_said(self):
        self.put(self.own, self.say("own"))
        self.put(self.peer, self.say("peer"))
        self.put(self.top / "studio/.claude/projects/-root-projects-open/s.jsonl", self.say("studio"))
        deep = self.top / "studio/.claude/projects"
        kept = self.top / "studio/projects/transcripts"
        kept.mkdir(parents=True)
        for shut, total in ((self.T / "config/wharf", 1), (self.top, 1), (self.top / "studio", 2), (deep.parent, 2), (deep, 2),
                            (deep / "-root-projects-open", 2), (kept, 3)) if os.getuid() else ():
            shut.chmod(0)
            got = self.report()
            shut.chmod(0o755)
            self.assertEqual((got["total"], got.get("unavailable_sources")), (total, ["transcript mirror"]), shut)
            self.assertIn("folder cannot be read", got["coverage"])
        (self.T / "repos.json").write_text("{ torn")
        got = self.report()
        self.assertEqual((got["total"], got["peers"], got["partial"], got["unavailable_sources"]), (1, {}, True, ["transcript mirror"]))
        self.assertIn("No other host's transcripts read: the registry cannot be read.", got["coverage"])
        self.assertEqual(self.inside(
            "def raises(*a, **k):\n    raise RuntimeError('Symlink loop')\n"
            "m.common.overlay_installed = lambda: True\n"
            "none = m.Mirror(0, None, (None, False))\n"
            "read, m.common.mirror_transcripts = m.common.mirror_transcripts, raises\n"
            "loop = m.Mirror(0, None, ({}, False))\n"
            "m.common.mirror_transcripts, m.common.mirror_cwd_fence = read, raises\n"
            "late = m.Mirror(0, None, ({}, False))\n"
            "del m.common.mirror_transcripts\n"
            "old = m.Mirror(0, None, ({}, False))\n"
            "print(json.dumps([[x.why, x.unread, len(x.files), x.peers] for x in (none, loop, late, old)]))\n"),
            [["the registry cannot be read", True, 0, {}], ["a scope's entry does not resolve", True, 0, {}],
             ["a scope's entry does not resolve", True, 0, {}], ["the core here is older than its reader", True, 0, {}]])


if __name__ == "__main__":
    unittest.main()
