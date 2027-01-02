#!/usr/bin/env python3
"""Provider-floor regressions, without launchd, ps, network or the caller's live config."""
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


class StartFloor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scratch = tempfile.TemporaryDirectory()
        cls.root = Path(__file__).resolve().parents[3]
        cls.config = Path(cls.scratch.name) / "config"
        cls.config.mkdir()
        os.environ.update(REGATTA_CONFIG=str(cls.config), HOME=cls.scratch.name, DISPATCH_HOST="laptop")
        (cls.config / "home").write_text(str(cls.root) + "\n")
        cls.bin = cls.root / "modules/wharf-runs/bin"
        loader = importlib.machinery.SourceFileLoader("floor_queue", str(cls.bin / "dispatch-queue"))
        cls.q = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(cls.q)
        cls.base = cls.config / cls.q.START_FLOOR_KEY
        cls.live = cls.config / "live" / cls.q.START_FLOOR_KEY
        cls.base.parent.mkdir(parents=True)
        cls.live.parent.mkdir(parents=True)

    @classmethod
    def tearDownClass(cls):
        cls.scratch.cleanup()

    def setUp(self):
        # Queue claims hold reservations under HOME; each case owns a different home and config.
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.config = Path(self.scratch.name) / "config"
        self.config.mkdir()
        (self.config / "home").write_text(str(self.root) + "\n")
        os.environ.update(REGATTA_CONFIG=str(self.config), HOME=self.scratch.name)
        self.q.common.CONFIG = self.config
        self.base = self.config / self.q.START_FLOOR_KEY
        self.live = self.config / "live" / self.q.START_FLOOR_KEY
        self.base.parent.mkdir(parents=True)
        self.live.parent.mkdir(parents=True)

    def held(self, provider, priority="normal", **entry):
        return self.q.start_floor_hold(dict(priority=priority, harness=provider, **entry))

    def test_each_provider_and_finish(self):
        self.base.write_text("claude:high\ncodex:high\nagy:high\n")
        for provider in ("claude", "codex", "agy"):
            with self.subTest(provider=provider):
                self.assertEqual(self.held(provider), "held: below the start floor (high)")
                self.assertIsNone(self.held(provider, "high"))
                # a build's typed finish-queue need is no finish: any caller can type it (the build review)
                self.assertEqual(self.held(provider, needs=["finish-queue"]), "held: below the start floor (high)")
                self.assertIsNone(self.held(provider, kind=self.q.FINISH))

    def test_claim_keeps_codex_build_queued_until_floor_drops(self):
        home = Path(self.scratch.name)
        repo, queue = home / "floorrepo", home / "queue.git"
        for args in (("init", repo), ("init", "--bare", queue)):
            subprocess.run(["git", *map(str, args)], check=True, capture_output=True)
        key = self.config / "wharf-runs/queue-repo"
        key.write_text(str(queue) + "\n")
        self.addCleanup(key.unlink)
        lc = home / "queue-launchctl"
        lc.write_text("#!/bin/sh\nexit 0\n")
        lc.chmod(0o755)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "DISPATCH", "REGATTA_UNATTENDED"))}
        env.update(DISPATCH_HOST="laptop", HEADROOM_SAMPLE="60 0 0")
        (self.config / "wharf-runs/hosts-sample").write_text("off\n")
        context = ["--host", "laptop", "--cap", "4", "--launchctl", str(lc),
                   "--prefix", "org.example.claude", "--jobbin", str(self.bin / "dispatch")]
        def cli(*args):
            r = subprocess.run(["python3", str(self.bin / "dispatch-queue"), *args, *context],
                               env=env, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            return r.stdout
        self.base.write_text("codex:high\n")
        # main's road (S8): a Codex entry carries its harness's need, and only a host whose feature line names it claims
        (self.config / "wharf-runs/features").write_text("laptop:codex,finish-queue\n")   # the line grants finish-queue, as on a capable host
        for topic, flags in (("normal", ["--needs", "codex"]), ("high", ["--priority", "high", "--needs", "codex"]),
                             ("finish", ["--needs", "codex,finish-queue"])):
            cli("enqueue", "--repo", str(repo), "--branch", "claude/laptop/2026-11-05-" + topic,
                "--arg=--harness", "--arg=codex", *flags)
        cli("claim")
        def rows():
            return {e["topic"]: e for e in json.loads(cli("list", "--json"))["entries"]}
        entries = rows()
        # the "finish" topic is a build with a typed finish-queue need: held like any build (a kind-finish entry passes,
        # test_priority.sh's fin cases)
        self.assertEqual([entries[k]["state"] for k in ("normal", "high", "finish")],
                         ["queued", "claimed", "queued"])
        self.assertEqual(entries["normal"]["start_hold"], "held: below the start floor (high)")
        self.assertEqual(entries["finish"]["start_hold"], "held: below the start floor (high)")
        self.base.write_text("codex:force\n")
        cli("claim")
        self.assertEqual(rows()["high"]["state"], "claimed")
        self.assertEqual(rows()["normal"]["start_hold"], "held: below the start floor (force)")
        self.base.write_text("codex:low\n")
        cli("claim")
        self.assertEqual(rows()["normal"]["state"], "claimed")

    def test_recorded_args_arms_needs_and_fallback(self):
        self.base.write_text("claude:high\ncodex:force\nantigravity:normal\n")
        for entry in ({"args": ["--harness", "codex"]}, {"needs": ["codex"], "arm_need": "codex"}):
            self.assertEqual(self.q.start_floor_hold(dict(priority="high", **entry)),
                             "held: below the start floor (force)")
        # a typed need is no vendor run: dispatch runs Claude on it, so Claude's floor judges it (the build review)
        self.assertEqual(self.q.start_floor_hold({"priority": "normal", "needs": ["codex"]}),
                         "held: below the start floor (high)")
        self.assertIsNone(self.q.start_floor_hold({"env": {"DISPATCH_ARM": "argon-high:2:2026-11-05:0"}}))
        # google-models S3: Neon and Hydrogen words are Antigravity's, judged by its floor (normal), never Claude's;
        # Hydrogen xhigh's too (hydrogen-xhigh)
        for word in ("neon-high:6:2026-11-05:0", "hydrogen-high:7:2026-11-05:0", "neon-xhigh:10:2026-12-01:0", "hydrogen-xhigh:8:2026-11-05:0"):
            self.assertIsNone(self.q.start_floor_hold({"env": {"DISPATCH_ARM": word}}))
        self.assertEqual(self.q.start_floor_hold({"env": {"DISPATCH_ARM": "opus-high:2:2026-11-05:0"}}),
                         "held: below the start floor (high)")
        # opus-xhigh is a Claude arm: Claude's floor judges it, never a vendor's (opus-xhigh)
        self.assertEqual(self.q.start_floor_hold({"env": {"DISPATCH_ARM": "opus-xhigh:9:2026-11-05:0"}}),
                         "held: below the start floor (high)")

    def test_a_misspelt_provider_narrows_every_provider(self):
        # `cladue:high` meant to narrow claude: the file reads as unreadable, never as claude at the default
        self.base.write_text("cladue:high\n")
        self.assertEqual(self.q.start_floor("claude"), "force")
        self.assertEqual(self.q.start_floor("codex"), "force")
        r = subprocess.run(["python3", str(self.bin / "dispatch-queue"), "start-floor", "--provider", "cladue"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)   # limit's trial read refuses the word

    def test_listing_holds_only_what_this_host_could_claim(self):
        self.base.write_text("codex:high\n")
        pinned = dict(state="queued", priority="normal", host="node1", needs=["codex"], args=["--harness", "codex"])
        self.assertIsNotNone(self.q.eligibility(pinned, self.q.host_name()))
        self.assertIsNotNone(self.q.start_floor_hold(pinned))   # the judge alone; the listing asks eligibility first
        self.assertIsNone(self.q.listed_hold(pinned))

    def test_listing_names_no_floor_where_only_refuses(self):
        # a builder host's `only` refuses the entry before the floor, as claimable does: no floor named (the landing review)
        self.base.write_text("*:high\n")
        e = self.claimable_entry()
        self.assertEqual(self.q.listed_hold(e), "held: below the start floor (high)")
        only = self.config / "wharf-runs/only"
        only.write_text("agy\n")
        self.assertIsNotNone(self.q.only_refusal(e))
        self.assertIsNone(self.q.listed_hold(e))

    def claimable_entry(self, **extra):
        # an entry this host could claim but for the floor: a claude/* branch, a clone here
        clone = Path(self.scratch.name) / "tide"
        (clone / ".git").mkdir(parents=True, exist_ok=True)
        return dict(state="queued", priority="normal", branch="claude/laptop/2026-11-09-tide", repo=str(clone), **extra)

    def test_listing_names_no_floor_where_another_refusal_stands(self):
        # claimable judges the floor last: a branch running elsewhere, or no clone here, keeps its own words in the
        # listing and names no floor (the start-floor re-landing's review)
        self.base.write_text("claude:high\n")
        e = self.claimable_entry()
        self.assertEqual(self.q.claimable(e, self.q.host_name()), "held: below the start floor (high)")
        self.assertEqual(self.q.listed_hold(e), "held: below the start floor (high)")
        elsewhere = self.claimable_entry(running_on="peer-b")
        self.assertEqual(self.q.claimable(elsewhere, self.q.host_name()), "its branch runs on peer-b")
        self.assertIsNone(self.q.listed_hold(elsewhere))
        noclone = dict(self.claimable_entry(), repo=str(Path(self.scratch.name) / "absent"))
        self.assertTrue(self.q.claimable(noclone, self.q.host_name()).startswith("no clone of"))
        self.assertIsNone(self.q.listed_hold(noclone))
        # a peer's verdict never reads this host's floor
        self.assertIsNone(self.q.claimable(e, "some-peer"))

    def test_a_comma_joined_value_narrows_every_provider(self):
        # `claude:high,codex:normal` on one line would narrow claude alone and leave codex at low: the file reads as
        # unreadable, as a misspelt label does
        self.base.write_text("claude:high,codex:normal\n")
        for provider in ("claude", "codex", "agy"):
            with self.subTest(provider=provider):
                self.assertEqual(self.q.start_floor(provider), "force")
        self.base.write_text("high,normal\n")
        self.assertEqual(self.q.start_floor("codex"), "force")

    def test_a_fire_time_floor_hold_lets_a_preferring_entry_go(self):
        # the floor is the holding host's own: an unpinned entry that prefers it is released at once (prefer_off)
        entries = {"k": dict(id="1", state="claimed", prefer="laptop", claimed_by="laptop", refused_by={"laptop": 5})}
        op = {"op": "refuse", "key": "k", "host": "laptop", "at": 100, "why": "held: below the start floor (high)",
              "cond": None, "start_hold": True, "skip": False}
        self.assertEqual(self.q.apply_op(entries, op), (True, "queued"))
        e = entries["k"]
        self.assertEqual((e["state"], e.get("prefer_off"), e["refused_by"]), ("queued", 100, {}))
        self.assertIn("start floor", e["prefer_why"])
        pinned = {"k": dict(id="1", state="claimed", host="laptop", prefer="laptop")}
        self.q.apply_op(pinned, dict(op))
        self.assertIsNone(pinned["k"].get("prefer_off"))   # a pinned entry has no peer to go to

    def test_listing_never_raises_on_a_malformed_entry(self):
        # a pin no host could write as a string: no crash in the polled listing, and eligibility reads it as elsewhere
        self.base.write_text("claude:high\n")
        bad = dict(state="queued", priority="normal", host=5)
        self.assertEqual(self.q.eligibility(bad, self.q.host_name()), "pinned to 5")
        self.assertIsNone(self.q.listed_hold(bad))
        # the put's hold judges the entry the store kept: a kept high rank passes a high floor
        self.assertIsNone(self.q.start_floor_hold(dict(state="queued", priority="high")))

    def test_wildcard_bare_and_layer(self):
        self.base.write_text("*:normal\ncodex:force\n")
        self.assertEqual(self.q.start_floor("claude"), "normal")
        self.assertEqual(self.q.start_floor("codex"), "force")
        self.live.write_text("codex:high\n")
        self.assertEqual(self.q.start_floor("codex"), "high")
        self.assertEqual(self.q.start_floor("agy"), "normal")
        self.base.write_text("force\n")
        self.assertEqual(self.q.start_floor("agy"), "force")
        self.assertEqual(self.q.start_floor("codex"), "high")
        self.live.write_text("low\n")
        self.assertEqual(self.q.start_floor("codex"), "low")
        self.base.write_text("codex:force\n")
        self.assertEqual(self.q.start_floor("codex"), "force")
        self.assertEqual(self.q.start_floor("claude"), "low")

    def test_malformed_narrows_only_its_provider(self):
        self.base.write_text("claude:high\ncodex:typo\nagy:low\n")
        self.assertEqual(self.q.start_floor("codex"), "force")
        self.assertEqual(self.q.start_floor("claude"), "high")
        self.assertEqual(self.q.start_floor("agy"), "low")
        self.assertIsNone(self.held("codex", "force"))
        self.live.write_bytes(b"\xff")
        self.assertEqual(self.q.start_floor("agy"), "force")
        self.assertIsNone(self.held("agy", kind=self.q.FINISH))

    def test_direct_gate_without_core_defaults_only_when_absent(self):
        # Exercise the dispatch gate itself without starting a run or needing ps. The judge
        # simulates a core import failure, as the full dispatch suite's broken-config fence case.
        source = (self.bin / "dispatch").read_text()
        gate = source.split("start_floor_gate() {", 1)[1].split("\n}\n", 1)[0]
        judge = Path(self.scratch.name) / "broken-judge"
        judge.write_text("raise ImportError('fixture core does not load')\n")
        env = dict(os.environ, QG=str(judge))
        script = '''
dry=0; prio=normal; landq=; finish_pick=0; needs=; harness=claude; arm_word=; fromq=
queue_ended() { :; }
drop_lock() { :; }
start_floor_gate() {''' + gate + '''
}
start_floor_gate
echo allowed
'''
        def check_gate(allowed):
            r = subprocess.run(["bash", "-c", script], env=env, text=True, capture_output=True)
            self.assertEqual(r.returncode, 0 if allowed else 1, r.stdout + r.stderr)
            self.assertIn("allowed" if allowed else "held: below the start floor (force)", r.stdout)
        check_gate(True)
        for path in (self.base, self.live):
            for shape in ("valid", "invalid", "dangling", "directory"):
                with self.subTest(layer=str(path), shape=shape):
                    if shape == "dangling":
                        path.symlink_to(path.parent / "missing-floor")
                    elif shape == "directory":
                        path.mkdir()
                    else:
                        path.write_text("high\n" if shape == "valid" else "typo\n")
                    check_gate(False)
                    path.rmdir() if shape == "directory" else path.unlink()
        # A parent that cannot be traversed is not an absent key.
        self.base.parent.rmdir()
        self.base.parent.write_text("not a directory\n")
        check_gate(False)

    def limit_cli(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "DISPATCH", "REGATTA_UNATTENDED"))}
        env["LIMIT_HOST"] = "laptop"
        regatta = self.root / "modules/regatta/bin/regatta"
        def limit(*args, session="floor-suite"):
            return subprocess.run([str(regatta), "limit", *args, "--on", "laptop"],
                                  env=dict(env, CODEX_SESSION_ID=session), capture_output=True, text=True)
        return limit

    def test_limit_table_roundtrip(self):
        limit = self.limit_cli()
        for value in ("claude:high", "codex:normal"):
            r = limit("set", "wharf-runs/start-floor", value, "--why", "test")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.q.start_floor("claude"), "high")
        self.assertEqual(self.q.start_floor("codex"), "normal")
        r = limit("get", "wharf-runs/start-floor")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("claude:high", r.stdout)
        self.assertIn("codex:normal", r.stdout)
        r = limit("set", "wharf-runs/start-floor", "codex:invalid", "--why", "test")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)

    def test_limit_aliases_replace_and_unset_one_provider(self):
        limit = self.limit_cli()
        self.base.write_text("agy:normal\n")
        for first, second in (("agy", "antigravity"), ("antigravity", "agy")):
            for unset in ("agy", "antigravity"):
                with self.subTest(first=first, second=second, unset=unset):
                    for provider, floor in ((first, "high"), (second, "low")):
                        r = limit("set", "start-floor", provider + ":" + floor, "--why", "test")
                        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                        self.assertEqual(self.q.start_floor("agy"), floor)
                        self.assertEqual(self.q.start_floor("antigravity"), floor)
                        self.assertEqual(self.live.read_text(), "antigravity:" + floor + "\n")
                        self.assertNotIn("week ceiling", r.stderr)
                    r = limit("unset", "start-floor", unset, "--why", "test")
                    self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                    self.assertFalse(self.live.exists())
                    self.assertEqual(self.q.start_floor("agy"), "normal")   # the base alias remains

    def test_limit_cleans_existing_duplicate_aliases(self):
        limit = self.limit_cli()
        for unset in ("agy", "antigravity"):
            for content in ("agy:high\nantigravity:normal\ncodex:force\n",
                            "agy:\nhigh\nantigravity:\nnormal\ncodex:\nforce\n",
                            "agy:high antigravity:normal codex:force\n"):
                with self.subTest(unset=unset, content=content):
                    self.live.write_text(content)
                    r = limit("set", "start-floor", "antigravity:low", "--why", "test")
                    self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                    self.assertEqual(self.live.read_text(), "codex:force\nantigravity:low\n")
                    self.assertEqual(self.q.start_floor("agy"), "low")
                    # Unset also cleans both spellings left by an earlier writer, preserving other providers.
                    self.live.write_text(content)
                    r = limit("unset", "start-floor", unset, "--why", "test")
                    self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                    self.assertEqual(self.live.read_text(), "codex:force\n")
                    self.assertEqual(self.q.start_floor("agy"), "low")
        r = limit("set", "start-floor", "agy:high", "antigravity:low", "--why", "test")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertEqual(self.live.read_text(), "codex:force\n")   # contradictory aliases never write

    def test_limit_aliases_share_the_history_guard(self):
        limit = self.limit_cli()
        r = limit("set", "start-floor", "agy:high", "--why", "reserve starts", session="first")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        # An older writer's history may have recorded the alias itself.
        history = Path(self.scratch.name) / ".local/state/regatta/limits.jsonl"
        row = json.loads(history.read_text())
        row.update(word="agy", line="agy:high")
        history.write_text(json.dumps(row) + "\n")
        for args in (("set", "start-floor", "antigravity:low"), ("unset", "start-floor", "antigravity")):
            r = limit(*args, "--why", "test", session="second")
            self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
            self.assertIn("would undo the change", r.stderr)
            self.assertEqual(self.q.start_floor("agy"), "high")
        r = limit("set", "start-floor", "antigravity:low", "--over", "--why", "answer reserve", session="second")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.q.start_floor("agy"), "low")

    def test_limit_reads_provider_layers_as_the_reader_does(self):
        # the history guard's old and new values: a bare value is `*:`, a provider named twice keeps its narrowest
        loader = importlib.machinery.SourceFileLoader("floor_limit", str(self.root / "modules/regatta/libexec/limit"))
        lim = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(lim)
        spec = lim.table()["wharf-runs/start-floor"]
        for layer, base, provider in (([], ["high"], "claude"), ([], ["antigravity:low", "agy:force"], "antigravity"),
                                      ([], ["agy:low", "antigravity:typo"], "antigravity"), ([], ["claude:high", "claude:hgih"], "claude"),
                                      (["claude:low"], ["high"], "codex"), (["claude:low"], ["high"], "claude")):
            with self.subTest(layer=layer, base=base, provider=provider):
                self.live.write_text("".join(x + "\n" for x in layer)) if layer else None
                self.base.write_text("".join(x + "\n" for x in base))
                got, reads = lim.value_for(spec, "laptop", provider, layer, base), self.q.start_floor(provider)
                # a token that is no rank is kept as written, and the reader holds it at force
                self.assertEqual(got if got in lim.PROVIDER_RANKS else "force", reads)
                self.live.unlink() if layer else None

    def test_a_rewrite_keeps_a_narrowing_it_cannot_read(self):
        loader = importlib.machinery.SourceFileLoader("floor_limit2", str(self.root / "modules/regatta/libexec/limit"))
        lim = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(lim)
        spec = lim.table()["wharf-runs/start-floor"]
        new = lim.edit_layer(["agy:low", "antigravity:typo"], [("codex", "codex:high")], spec=spec)
        self.live.write_text("".join(x + "\n" for x in new))
        self.assertEqual(self.q.start_floor("antigravity"), "force")   # setting codex never widens antigravity

    def test_login_names_are_not_provider_aliases(self):
        limit = self.limit_cli()
        r = limit("set", "week-max", "agy:75", "--why", "test")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        login_limit = self.config / "live/lighthouse/week-max"
        self.assertEqual(login_limit.read_text(), "agy:75\n")
        r = limit("unset", "week-max", "antigravity", "--why", "test")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(login_limit.read_text(), "agy:75\n")
        r = limit("unset", "week-max", "agy", "--why", "test")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(login_limit.exists())

    def test_landing_floor_and_start_floor_keep_their_words(self):
        # main's landing floor holds a finish below normal on every host; the start floor lets every finish pass and
        # holds builds. The two never judge the same entry, and their words differ (dispatch --queue, helm's board).
        self.base.write_text("claude:high\n")
        finish = dict(kind="finish", priority="low", needs=["finish-queue"])
        build = dict(kind="step", priority="low")
        self.assertIsNone(self.q.start_floor_hold(finish))
        self.assertIn("a finish below normal is held (priority low)", self.q.floor_refusal(finish))
        self.assertEqual(self.q.start_floor_hold(build), "held: below the start floor (high)")
        self.assertIsNone(self.q.floor_refusal(build))

    def vendor_dispatch(self, floor, preflight=0):
        """dispatch --harness codex fired on a copy of wharf-runs whose run-vendor is a stub: its pre-flight exits
        PREFLIGHT, its run writes the record's end. Returns (exit, output, the run records)."""
        import shutil
        home = Path(self.scratch.name)
        root = home / "tree"
        (root / "modules").mkdir(parents=True)
        for m in (self.root / "modules").iterdir():
            if m.name != "wharf-runs":
                (root / "modules" / m.name).symlink_to(m)
        wr = root / "modules/wharf-runs"
        shutil.copytree(self.root / "modules/wharf-runs", wr, symlinks=True,
                        ignore=shutil.ignore_patterns("__pycache__", "tests", "node_modules"))
        calls = home / "run-vendor.calls"
        (wr / "bin/run-vendor").write_text("""#!/usr/bin/env python3
import json, os, sys, time
a = sys.argv[1:]
open(%r, "a").write(" ".join(a) + "\\n")
if "--preflight" in a:
    if %d:
        print("fixture: the vendor arm is fenced", file=sys.stderr)
    sys.exit(%d)
if "--record" in a and "--handover" not in a:
    p = a[a.index("--record") + 1]
    s = json.load(open(p)); s.update(ended=int(time.time()), exit=0, outcome="clean"); json.dump(s, open(p, "w"))
sys.exit(0)
""" % (str(calls), preflight, preflight))
        (wr / "bin/run-vendor").chmod(0o755)
        repo, origin = home / "repo", home / "origin.git"
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "DISPATCH", "REGATTA_UNATTENDED"))}
        env.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
        def git(*args):
            subprocess.run(["git", *map(str, args)], env=env, check=True, capture_output=True)
        git("init", "--bare", origin)
        git("init", "-b", "main", repo)
        (repo / "AGENTS.md").write_text("- physical: none\n")
        git("-C", repo, "add", ".")
        git("-C", repo, "commit", "-m", "init")
        git("-C", repo, "remote", "add", "origin", origin)
        git("-C", repo, "push", "origin", "main")
        branch = "claude/laptop/2026-11-05-floor"
        git("-C", repo, "checkout", "-b", branch)
        brief = repo / "docs/handoff/2026-11-05-floor.md"
        brief.parent.mkdir(parents=True)
        brief.write_text("Task: fixture\nTier: sr-worker\n")
        git("-C", repo, "add", ".")
        git("-C", repo, "commit", "-m", "seed")
        git("-C", repo, "push", "origin", branch)
        git("-C", repo, "checkout", "main")
        launchctl = home / "launchctl"
        launchctl.write_text("#!/bin/sh\nexit 0\n")
        launchctl.chmod(0o755)
        self.base.write_text(floor)
        log = home / "codex-dispatch.log"
        env.update(DISPATCH_HOST="laptop", DISPATCH_DEFAULT_ON="", DISPATCH_LABEL="org.example.claude.dispatch.repo.floor",
                   DISPATCH_LAUNCHCTL=str(launchctl), DISPATCH_LOG=str(log), HEADROOM_SAMPLE="60 0 0")
        r = subprocess.run([str(wr / "bin/dispatch"), branch, "--repo", str(repo), "--harness", "codex"],
                           env=env, capture_output=True, text=True, timeout=60)
        output = r.stdout + r.stderr + (log.read_text() if log.exists() else "")
        output += "\n-- run-vendor calls:\n" + (calls.read_text() if calls.exists() else "(none)\n")
        records = [json.loads(p.read_text()) for p in (home / "Library/Logs/claude-weekly").glob("*-runs/*.json")]
        return r.returncode, output, records, calls

    def test_codex_build_on_the_vendor_road_meets_its_floor(self):
        # codex:low with Claude at force: the Codex build passes its own floor and runs on main's vendor road
        rc, out, records, calls = self.vendor_dispatch("claude:force\ncodex:low\n")
        self.assertNotIn("held: below the start floor", out)
        self.assertIn("--cli codex", calls.read_text(), out)
        self.assertEqual([(r.get("mode"), r.get("agent")) for r in records], [("vendor", "codex")], out)

    def test_codex_build_held_under_codex_high(self):
        rc, out, records, calls = self.vendor_dispatch("claude:low\ncodex:high\n")
        self.assertEqual(rc, 1, out)
        self.assertIn("held: below the start floor (high)", out)
        self.assertFalse(calls.exists(), out)   # held before run_vendor's pre-flight: no vendor turn, no record
        self.assertEqual(records, [], out)

    def test_vendor_fallback_meets_claudes_floor(self):
        # the fence cancels the arm at its pre-flight (exit 3): the Opus fallback meets Claude's floor before its login
        # the Opus fallback is the owner's override alone (buildercoin's OVERRIDE_KEY: a draw stands by default)
        (self.config / "wharf-runs").mkdir(parents=True, exist_ok=True)
        (self.config / "wharf-runs" / "draw-override").write_text("claude\n")
        rc, out, records, calls = self.vendor_dispatch("claude:force\ncodex:low\n", preflight=3)
        self.assertIn("fallback to Opus", out)
        self.assertIn("held: below the start floor (force)", out)
        self.assertNotIn("account pick", out.split("fallback to Opus", 1)[1].split("held: below", 1)[0])
        self.assertEqual(rc, 1, out)

    def test_vendor_preflight_failure_waits_by_default(self):
        # a draw stands (no draw-override): a failed pre-flight runs no Claude and meets no floor or login pick
        rc, out, records, calls = self.vendor_dispatch("claude:low\ncodex:low\n", preflight=3)
        self.assertNotIn("fallback to Opus", out)
        self.assertIn("the draw stands", out)
        self.assertNotIn("account pick", out)
        self.assertEqual(rc, 1, out)

    def test_landings_need_queues_when_off_and_claims_when_on(self):
        repo = Path(self.scratch.name) / "lrepo"
        origin = Path(self.scratch.name) / "lorigin.git"
        gcfg = Path(self.scratch.name) / "gitconfig"
        gcfg.write_text("[user]\nname = T\nemail = t@t\n[init]\ndefaultBranch = main\n")
        launchctl = Path(self.scratch.name) / "launchctl"
        launchctl.write_text("#!/bin/sh\nexit 0\n")
        launchctl.chmod(0o755)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "DISPATCH", "REGATTA_UNATTENDED"))}
        env.update(REGATTA_CONFIG=str(self.config), HOME=self.scratch.name, DISPATCH_HOST="laptop",
                   DISPATCH_LAUNCHCTL=str(launchctl), DISPATCH_MAX_RUNS="5",
                   BUILDERCOIN_PUBLISH="off", HEADROOM_SAMPLE="60 0 0",
                   GIT_CONFIG_GLOBAL=str(gcfg), GIT_CONFIG_SYSTEM=os.devnull,
                   AUTOFINISH_STATE_DIR=str(Path(self.scratch.name) / "af-state"))
        for args in (["init", "--bare", str(origin)], ["init", "-b", "main", str(repo)],
                     ["-C", str(repo), "commit", "--allow-empty", "-m", "i"],
                     ["-C", str(repo), "remote", "add", "origin", str(origin)],
                     ["-C", str(repo), "push", "origin", "main"],
                     ["-C", str(repo), "branch", "claude/laptop/2026-12-04-bl-bug-7-x"],
                     ["-C", str(repo), "push", "origin", "claude/laptop/2026-12-04-bl-bug-7-x"]):
            subprocess.run(["git", *args], env=env, check=True, capture_output=True)
        qrepo = Path(self.scratch.name) / "queue.git"
        subprocess.run(["git", "init", "--bare", str(qrepo)], env=env, check=True, capture_output=True)
        (self.config / "wharf-runs").mkdir(parents=True, exist_ok=True)
        (self.config / "wharf-runs/queue-repo").write_text(str(qrepo) + "\n")
        (self.config / "wharf-runs/hosts-sample").write_text("off\n")
        dq = str(self.root / "modules/wharf-runs/bin/dispatch-queue")
        # Landing switch off everywhere: still queues with --needs landings, never claimed, names the switch
        p = subprocess.run(["python3", dq, "enqueue", "--repo", str(repo),
                            "--branch", "claude/laptop/2026-12-04-bl-bug-7-x",
                            "--priority", "normal", "--needs", "landings", "--claim"],
                           env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        res = json.loads(p.stdout)
        self.assertEqual(res["result"], "queued", res)
        self.assertEqual(res["claimed"], [], res)
        self.assertIn("landing switch is off here", res.get("elig_hold") or "", res)
        # Cannot spoof `landings` through wharf-runs/features, and vendor_road bypasses `landings`
        feats = {"laptop": {"landings", "codex"}}
        with patch.dict(os.environ, env):
            self.assertFalse(self.q.builtin_met("landings", "laptop"))
            self.assertIn("landing switch is off here",
                          self.q.eligibility({"repo": "lrepo", "needs": ["landings"]}, "laptop", feats) or "")
            self.assertIsNone(self.q.eligibility({"repo": "lrepo", "needs": ["codex", "landings"], "arm_need": "codex"},
                                                 "laptop", feats))
        # Turning autofinish landings on lets the host claim it
        af = Path(env["AUTOFINISH_STATE_DIR"])
        af.mkdir(parents=True, exist_ok=True)
        (af / "landings").write_text('{"by":"tester","ts":"2026-12-04T00:00:00"}\n')
        c = subprocess.run(["python3", dq, "claim", "--launchctl", str(launchctl)],
                           env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(c.returncode, 0, c.stderr)
        self.assertIn("claimed fleet:lrepo--bl-bug-7-x", c.stdout, c.stdout + c.stderr)
        # Missing codex on a vendor+landings put must not blame the landing switch in elig_hold
        (self.config / "wharf-runs/features").write_text("laptop:\nbuilder:codex\n")
        pv = subprocess.run(["python3", dq, "enqueue", "--repo", str(repo),
                             "--branch", "claude/laptop/2026-12-04-bl-bug-7-v",
                             "--priority", "normal", "--needs", "codex,landings", "--arm-need", "codex", "--claim"],
                            env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(pv.returncode, 0, pv.stderr)
        vr = json.loads(pv.stdout)
        self.assertEqual(vr["claimed"], [], vr)
        self.assertIsNone(vr.get("elig_hold"), vr)


if __name__ == "__main__":
    unittest.main()
