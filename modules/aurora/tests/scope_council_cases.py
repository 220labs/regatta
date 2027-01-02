"""The weekly council's roster (council-pass-redo S2), run by scope-council.sh: what the four keys ask for, and who
may run it. The gates are the peers' own; only the seatbelt's presence is patched, so the same cases run off a Mac."""
import json
import os
import subprocess
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

MODULE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(MODULE / "lib"), str(MODULE.parent / "regatta" / "hooks"), str(MODULE.parent / "regatta" / "tests")]
import own_config  # noqa: E402

if not os.environ.get("SCOPE_COUNCIL_T"):
    sys.exit("scope_council_cases: run it through scope-council.sh, which makes its scratch home and config")
T = Path(os.environ["SCOPE_COUNCIL_T"]).resolve()
own_config.own(str(T), "scope-council.sh")
import common  # noqa: E402
import scope_council as sc  # noqa: E402

PEERS = {n: common.load_source(n, str(common.tool(n))) for n in ("council", "harness")}
NEON, CARBON = "gemini-4-neon-xhigh", "gemini-4-carbon-high"


def reader(**keys):
    """The core's config_read over KEYS: a list is a file's lines, an Exception one that cannot be read."""
    def read(name):
        v = keys.get(name.rpartition("-")[2])
        return (None, str(v)) if isinstance(v, Exception) else (v, None)
    return read


class Keys(unittest.TestCase):
    def test_a_single_pass_reads_as_main_reads_it(self):
        m = "aurora/scope-pass-"
        for keys, want in (
                ({}, ["ok", "claude"]),
                ({"harness": ["claude"], "model": ["a,b"], "effort": ["x y"]}, ["ok", "claude"]),
                ({"harness": ["agy"]}, ["ok", "agy", "", "", ""]),
                ({"harness": ["codex"], "model": ["m"], "account": ["acct-g"]}, ["ok", "codex", "m", "", "acct-g"]),
                ({"harness": ["agy", "codex"]}, ["refuse", m + "harness holds 'agy codex', not one word"]),
                ({"harness": ["bogus"]}, ["refuse", m + "harness names 'bogus', not claude, agy or codex"]),
                ({"harness": ["agy"], "model": ["a, b"]}, ["refuse", m + "model holds 'a, b', not one word"]),
                ({"harness": ["agy"], "effort": OSError("no")}, ["refuse", m + "effort cannot be read (no)"])):
            with self.subTest(keys=keys):
                self.assertEqual(sc.pass_keys(reader(**keys)), want)

    def test_only_a_comma_on_a_vendor_asks_for_a_council(self):
        for keys in ({}, {"model": ["a,b"]}, {"harness": ["claude"], "model": ["a,b"]}, {"harness": ["agy"]},
                     {"harness": ["agy"], "model": []}, {"harness": ["agy"], "model": ["a", "b"]}, {"harness": ["agy"], "model": ["agy=a"]}):
            with self.subTest(keys=keys):
                self.assertIsNone(sc.request(reader(**keys)))

    def test_lists_that_read(self):
        for h, lines, want in (
                ("agy", ["a,b"], [("agy", "a"), ("agy", "b")]),
                ("agy", ["a,", "b", ",c"], [("agy", "a"), ("agy", "b"), ("agy", "c")]),
                ("agy", ["agy=a,", "codex=b"], [("agy", "a"), ("codex", "b")]),
                ("codex", ["codex=b,agy=a,agy=c"], [("codex", "b"), ("agy", "a"), ("agy", "c")])):
            with self.subTest(lines=lines):
                got = sc.request(reader(harness=[h], model=lines, effort=["high"]))
                self.assertEqual((got["entries"], got["effort"], got["account"]), (want, "high", None))

    def test_lists_that_refuse(self):
        for h, text, word in (
                ("agy", "a,", "no model id"), ("agy", ",", "no model id"), ("agy", "a,,b", "no model id"),
                ("agy", "a,b c", "no model id"), ("agy", "agy= a,agy=b", "no model id"), ("agy", "agy=a,agy=b=c", "no model id"),
                ("agy", "a,b,c,d", "2 or 3 models"), ("agy", "agy=a,b", "tag every entry"),
                ("agy", "agy=a,claude=b", "no vendor of this council"), ("agy", "codex=a,agy=b", "first entry"),
                ("codex", "a,b", "one Codex"), ("agy", "agy=a,codex=b,codex=c", "one Codex")):
            with self.subTest(text=text), self.assertRaisesRegex(sc.Refused, word):
                sc.request(reader(harness=[h], model=[text]))
        for keys in ({"effort": ["x y"]}, {"account": OSError("no")}):
            with self.subTest(keys=keys), self.assertRaises(sc.Refused):
                sc.request(reader(harness=["agy"], model=["a,b"], **keys))


class Plan(unittest.TestCase):
    def setUp(self):
        self.anchor, self.other = T / "anchor", T / "other"
        for r in (self.anchor, self.other):
            if not r.exists():
                (r / ".claude").mkdir(parents=True)
                (r / ".claude" / "workflow.json").write_text('{"checkpoint": true, "main": "main"}')
                for a in (["init", "-q", "-b", "main"], ["add", "."], ["commit", "-qm", "x"]):
                    subprocess.run(["git", "-C", str(r), *a], check=True)
        self.registry({"open": {"repos": ["anchor", "other"]}})
        # account pick: the preferred login when it is one of its rows, else the first
        self.stand_in("account", 'case "$*" in *--no-notes*) ;; *) echo noted >> "%s/noted";; esac\n' % T + 'p=$(echo "$*" | sed -n "s/.*--provider \\([a-z]*\\).*/\\1/p")\n'
                      'case "$*" in *acct-two*) a=acct-two;; *) a=acct-$p;; esac\n'
                      'printf \'{"account": "%s", "provider": "%s", "home": "' + str(T) + '/x/.gemini"}\\n\' "$a" "$p"')
        for n in ("agy", "codex"):
            self.stand_in(n, "echo started >> '%s/started'; exit 9" % T)
        self.patch(PEERS["council"].fence, "available", lambda: True)
        self.common = types.SimpleNamespace(**dict(vars(common), load_source=lambda n, p: PEERS[n]))

    def patch(self, obj, name, new):
        p = mock.patch.object(obj, name, new)
        p.start()
        self.addCleanup(p.stop)

    def stand_in(self, name, body):
        (T / name).write_text("#!/bin/sh\n%s\n" % body)
        (T / name).chmod(0o755)

    def registry(self, scopes):
        (T / "repos.json").write_text(json.dumps({"scopes": scopes, "repos": {"anchor": {}, "other": {}}}))

    def words(self):
        """(past its lend bar, kept off by its tenants): lighthouse's own words, never typed here."""
        real = common.load_source("account", str(common.tool("account")))
        row = {"label": "acct-codex", "provider": "codex", "tenant": "acme", "rules": {"lend_max": 60}}
        with mock.patch.object(real, "drain_mode", lambda: ("off", None)), mock.patch.object(
                real, "scope_login_of", lambda r: None), mock.patch.object(
                real, "route_of", lambda a, k: {"tenant": "acme", "logins": [], "codex": []}):
            return real.lend_bar({}, row, {"seven_day": 70}, "other"), real.off_reason(row, "anchor")

    def says(self, when, why, account, rc, mine, *more):
        """account's answer to a call matching WHEN: acct-codex skipped for WHY, ACCOUNT named, exit RC."""
        (T / "said.json").write_text(json.dumps({"account": account, "provider": "codex", "home": "/x",
                                                 "skipped": [["acct-codex", why], *more]}))
        self.stand_in("account", 'case "$*" in %s) cat "%s/said.json"; exit %d;; esac\n%s' % (when, T, rc, mine))

    def plan(self, model=NEON + "," + CARBON, harness="agy", conf="no", anchor=None, nested="", other=None, **keys):
        req = sc.request(reader(harness=[harness], model=[model], **{k: [v] for k, v in keys.items()}))
        return sc.plan(self.common, req, anchor or self.anchor, conf, other or [self.other], nested)

    def refused(self, word, **kw):
        with self.assertRaisesRegex(sc.Refused, word):
            self.plan(**kw)
        self.assertFalse((T / "started").exists(), "a vendor CLI was started")

    def test_each_model_on_its_own_row_and_nothing_written(self):
        files = lambda: sorted(p for r in (self.anchor, self.other) for p in r.rglob("*"))  # noqa: E731
        was, env = files(), dict(os.environ)
        p = self.plan(effort="low", account="acct-two")
        self.assertEqual([e["row"]["model"] for e in p["entries"]], [NEON, CARBON])
        self.assertEqual(p["entries"][1]["arm"], {"requested": {"model": CARBON, "effort": None, "account": None}, "why": None,
                                                  "effective": {"model": CARBON, "effort": "high", "account": "acct-antigravity"}})
        self.assertEqual(p["entries"][1]["pen"], {"requested": {"model": CARBON, "effort": "low", "account": "acct-two"}, "why": None,
                                                  "effective": {"model": CARBON, "effort": "high", "account": "acct-two"}})
        self.assertEqual((files(), dict(os.environ), (T / "started").exists(), (T / "noted").exists()), (was, env, False, False))
        self.assertEqual(PEERS["council"].arm_row("antigravity")[0]["model"], NEON, "the table's own row is untouched")

    def test_a_mixed_list_keeps_the_keys_to_the_configured_harness(self):
        a, c = self.plan("agy=%s,codex=gpt-x" % CARBON, effort="medium", account="acct-two")["entries"]
        self.assertEqual((a["pen"]["requested"]["effort"], a["pen"]["requested"]["account"]), ("medium", "acct-two"))
        self.assertEqual(c["pen"], {"requested": {"model": "gpt-x", "effort": None, "account": None}, "why": None,
                                    "effective": {"model": "gpt-x", "effort": None, "account": "acct-codex"}})
        self.assertEqual(c["arm"]["requested"]["effort"], PEERS["council"].arm_row("codex")[0]["effort"])
        self.assertIn("model 2 on codex: arm gpt-x, effort xhigh, login acct-codex; as the pen gpt-x, effort (its default)",
                      sc.lines({"entries": [a, c]})[1])

    def test_models_rows_and_settings_that_refuse(self):
        self.refused("no council arm", model="gpt-x," + NEON)
        self.refused("no council arm", model="agy=%s,codex=gemini-x" % NEON)
        self.refused("no council arm", model="gemini-4-neon-max," + NEON)
        self.refused("antigravity-claude is off", model=NEON + ",claude-x")
        self.refused("scope-pass-effort names 'loud'", effort="loud")
        for k, v in (("PROVIDER", "off"), ("PROVIDER", "codex"), ("EFFORT", "low")):
            with self.subTest(k=k, v=v), mock.patch.dict(os.environ, {"GATE_COUNCIL_ANTIGRAVITY_" + k: v}):
                self.refused("is off" if v == "off" else "not its table's own row")

    def test_callers_and_checkouts_that_refuse(self):
        self.refused("nested run", nested="aurora")
        for k in ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "REGATTA_UNATTENDED", "PLAN_HARNESS"):
            with self.subTest(k=k), mock.patch.dict(os.environ, {k: "1"}):
                self.refused("owner-side job")
        wt = T / "wt"
        subprocess.run(["git", "-C", str(self.anchor), "worktree", "add", "-q", "--detach", str(wt)], check=True)
        self.addCleanup(subprocess.run, ["git", "-C", str(self.anchor), "worktree", "remove", "--force", str(wt)], check=True)
        self.refused("no primary checkout", anchor=wt)
        (self.other / ".claude" / "no-workflow").write_text("x")
        self.addCleanup((self.other / ".claude" / "no-workflow").unlink)
        self.refused("no-workflow", anchor=self.other)
        self.patch(PEERS["harness"], "PUBLIC", ("anchor",))
        self.refused("is a public repo")

    def test_sources_that_refuse(self):
        for conf in ("yes", "", None):
            self.refused("not known to be open", conf=conf)
        council = {"antigravity": "acct-antigravity"}
        for scope in ({"repos": ["other"], "confidential": True}, {"repos": ["other"], "confidential": True, "council": council}):
            self.registry({"open": {"repos": ["anchor"]}, "shut": scope})
            self.refused("confidential scope")
        (T / "repos.json").write_text("{")
        self.refused("registry")
        self.registry({"open": {"repos": ["anchor", "other"]}})
        for bad in (None, "", "other", T / "gone"):
            self.refused("cannot be judged", other=[bad])
        wt = T / "elsewhere"   # a worktree under another name is its main checkout's text
        subprocess.run(["git", "-C", str(self.other), "worktree", "add", "-q", "--detach", str(wt)], check=True)
        self.addCleanup(subprocess.run, ["git", "-C", str(self.other), "worktree", "remove", "--force", str(wt)], check=True)
        with mock.patch.object(PEERS["council"].jev(), "GUARDED", ("other",)):
            self.refused("say-so")
            self.refused("say-so", other=[wt])
        config = self.other / ".git" / "config"   # git refuses in both, so nothing says whose text the worktree is
        was = config.read_text()
        self.addCleanup(config.write_text, was)
        config.write_text(was + "[core]\n\trepositoryformatversion = 1\n[extensions]\n\tnewer = true\n")
        self.refused("git does not answer", other=[wt])
        config.write_text(was)
        (T / "repos.json").write_text(json.dumps({"scopes": {}, "guarded": ["other"], "repos": {"anchor": {}, "other": {}}}))
        # its tenant owns the login, so only the plan's own reading of the registry's list stands in the way
        self.stand_in("account", (T / "account").read_text().replace('{"account"', '{"owns": true, "account"'))
        self.refused("a source is guarded")
        self.common.read_registry = lambda: (None, True)   # torn at this read alone
        self.refused("registry does not read")

    def test_a_login_another_repo_does_not_run_on_refuses(self):
        mine = (T / "account").read_text().split("\n", 1)[1]
        for theirs in ("a=acct-theirs", "exit 3"):
            self.stand_in("account", mine.replace("printf", 'case "$*" in *"--repo %s "*) %s;; esac\nprintf' % (self.other, theirs)))
            with self.subTest(theirs=theirs):
                self.refused("other does not run on acct-antigravity")
        # a bar that holds for the other repo alone is the week's word: that model waits, the roster stands
        for account, rc in ((None, 3), ("acct-else", 0)):
            self.says("*codex*'--repo %s '*" % self.other, self.words()[0], account, rc, mine)
            with self.subTest(account=account):
                a, c = self.plan("agy=%s,codex=gpt-x" % CARBON)["entries"]
                self.assertEqual((a["arm"]["why"], c["arm"]["effective"]["account"]), (None, None))
                self.assertIn("other: week 70% ≥ 60%", c["arm"]["why"])

    def test_a_login_no_tenant_lets_on_the_anchor_refuses(self):
        mine = (T / "account").read_text().split("\n", 1)[1]
        spent, routed = self.words()
        self.says("*codex*", routed, None, 3, mine)
        self.refused("no codex login runs on this anchor", model="agy=%s,codex=gpt-x" % CARBON)
        self.says("*codex*", routed, None, 3, mine, ["acct-more", spent])   # one login of two is only short of room
        self.assertIsNone(self.plan("agy=%s,codex=gpt-x" % CARBON)["entries"][1]["arm"]["effective"]["account"])

    def test_a_spent_login_costs_its_own_model_alone(self):
        mine = (T / "account").read_text().split("\n", 1)[1]
        self.stand_in("account", 'case "$*" in *codex*) echo \'{"skipped": [["acct-codex", "week 100%"]]}\'; exit 3;; esac\n' + mine)
        a, c = self.plan("agy=%s,codex=gpt-x" % CARBON)["entries"]
        self.assertEqual((a["arm"]["effective"]["account"], c["arm"]["effective"]["account"]), ("acct-antigravity", None))
        self.assertIn("week 100%", c["arm"]["why"])
        self.assertIn("login none now: codex login pick refused", sc.lines({"entries": [a, c]})[1])

    def test_walls_peers_and_logins_that_refuse(self):
        with mock.patch.object(PEERS["council"].fence, "available", lambda: False):
            self.refused("seatbelt")
        self.stand_in("account", "exit 4")
        self.refused("no agy login is named")
        for said in ("exit 3", "echo '{}'", "echo two; echo words"):
            self.stand_in("account", said)
            with self.subTest(said=said):
                self.refused("no model has a login with room")
        self.setUp()
        (T / "agy").unlink()
        self.refused("not installed")
        for gone in ("council", "harness"):
            self.common.tool = lambda n, gone=gone: None if n == gone else common.tool(n)
            self.refused(gone + " is not installed")
        self.setUp()
        with mock.patch.dict(os.environ):
            del os.environ["COUNCIL_ACCOUNT"]
            self.patch(PEERS["council"].common, "tool", lambda n: None)
            self.refused("account is not installed")


if __name__ == "__main__":
    unittest.main(verbosity=1, warnings="ignore")
