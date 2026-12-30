"""S4's limit verbs on scratch config, with real trial processes and history writes.

Run by limit.sh, which owns HOME and REGATTA_CONFIG. No fleet or GitHub call.
"""
import contextlib
import datetime as dt
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

M, T = map(Path, sys.argv[1:3])
sys.path.insert(0, str(M / "tests"))
import own_config  # noqa: E402
own_config.own(T, "limit.sh")
sys.path.insert(0, str(M / "hooks"))
import common  # noqa: E402
import limit_values as values  # noqa: E402
loader = importlib.machinery.SourceFileLoader("limit", str(M / "libexec" / "limit"))
limit = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(limit)


class GroupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=T)
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.cfg, self.home = self.root / "config", self.root / "state"
        self.cfg.mkdir()
        self.home.mkdir()
        self.addCleanup(patch.stopall)
        patch.dict(os.environ, HOME=str(self.home), REGATTA_CONFIG=str(self.cfg),
                   CODEX_SESSION_ID="groups-a", LIMIT_HOST="host-a").start()
        patch.object(common, "CONFIG", self.cfg).start()
        patch.object(limit, "fleet", return_value={"host-a": None}).start()
        patch.object(limit, "overlay_commits", return_value=([], None)).start()
        self.reader = self.root / "reader.py"
        self.reader.write_text('''import os, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import common, limit_values
key, shape, word, default = sys.argv[2:]
c = Path(os.environ["REGATTA_CONFIG"])
def lines(p):
    return p.read_text().splitlines() if p.exists() else []
merged = common.live_merge(lines(c / "live" / key), lines(c / key)) or []
if shape == "project":
    value = limit_values.project_value(common.config_entries(merged), word, default)
elif shape == "host":
    value = next((v for w, v in common.config_entries(merged) if w == word), default)
else:
    value = " ".join(merged) or default
if "blocked" in value:
    sys.exit(2)
limit_values.band_values(value)
print(value)
''')
        self.tab = {}
        for key, value in limit.PRESETS["overhead"]["standard"].items():
            shape = "project" if key.endswith(("rounds", "road")) else "plain"
            default = "ge1000=3" if key.endswith("rounds") else "off"
            probe = " ".join(map(shlex.quote, (
                sys.executable, str(self.reader), str(M / "hooks"), key, shape)))
            probe += (" {project} " if shape == "project" else " {host} ") + shlex.quote(default)
            self.tab[key] = dict(shape=shape, default=default, probe=probe, module=self.root,
                                 name=key.split("/")[0], star=False, group="overhead", bounds="", alias=None)
        self.rounds = "wharf-runs/build-review-rounds"
        self.tab[self.rounds]["bounds"] = "0-5 per band"
        patch.object(limit, "table", return_value=self.tab).start()

    def cli(self, *args):
        # read_back probes as the module's own `limits` file declares each key (an older checkout reads
        # OLD/NOKEY), so the stand-in module declares the table as patched now: a case may change its probes.
        (self.root / "limits").write_text("".join(
            "%s %s %s %s\n" % (k, sp["shape"], sp["default"], sp["probe"]) for k, sp in self.tab.items()))
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = limit.main(list(args))
        return rc, out.getvalue() + err.getvalue()

    def write(self, key, text, live=False):
        path = self.cfg / ("live" if live else "") / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text + "\n")

    def rows(self):
        f = limit.log_file()
        return [json.loads(l) for l in f.read_text().splitlines()] if f.exists() else []

    def test_directives_are_scoped_to_next_key(self):
        path = self.root / "limits"
        path.write_text("# group: overhead\n# bounds: on|off\n# alias: x/y\nx/a plain off echo off\n"
                        "x/b plain off echo off\n# group: lost\n\nx/c project off echo off\n")
        with patch.object(limit, "module_dirs", return_value=[("x", self.root)]):
            got = ORIGINAL_TABLE()
        self.assertEqual(got["x/a"]["group"], "overhead")
        self.assertEqual(got["x/a"]["bounds"], "on|off")
        self.assertEqual(got["x/a"]["alias"], "x/y")
        self.assertIsNone(got["x/b"]["group"])
        self.assertIsNone(got["x/c"]["group"])
        self.assertEqual(got["x/c"]["shape"], "project")

    def test_bands_and_bounds(self):
        self.tab[self.rounds]["bounds"] += "; docs 0-1; any band holding code at least 1"
        self.assertEqual(values.band_value("lt300=2,ge1000=3", "lt100"), "2")
        self.assertEqual(values.band_value("lt300=2,ge1000=3", "lt1000"), "3")
        self.assertEqual(values.band_value("finish", "docs"), "finish")
        self.assertEqual(limit.canon("lt300=2,ge1000=3"),
                         limit.canon("docs=2,lt100=2,lt300=2,lt1000=3,ge1000=3"))
        # a scalar serves every band, so its banded spellings are the same value (the landing review)
        self.assertEqual(limit.canon("2"), limit.canon("ge1000=2"))
        self.assertEqual(limit.canon("yard"), limit.canon("docs=yard,lt100=yard,lt300=yard,lt1000=yard,ge1000=yard"))
        self.assertNotEqual(limit.canon("2"), limit.canon("lt300=2,ge1000=3"))
        for bad in ("lt100=1", "ge1000=2,ge1000=3", "lt300=,ge1000=3", "lt100=1,wat=2,ge1000=3"):
            with self.subTest(value=bad), self.assertRaises(ValueError):
                values.band_values(bad)
        for bad in ("docs=2,ge1000=3", "docs=0,ge1000=0", "ge1000=6", "ge1000=nan"):
            rc, out = self.cli("set", self.rounds, "shop:" + bad, "--on", "host-a", "--why", "invalid")
            self.assertEqual(rc, 2, out)
        self.assertFalse(self.rows())
        self.assertFalse((self.cfg / "live" / self.rounds).exists())

    def test_project_set_get_unset(self):
        self.write(self.rounds, "*:ge1000=2\nother:ge1000=4")
        rc, out = self.cli("set", self.rounds, "shop:lt300=1,ge1000=3", "--on", "host-a", "--why", "try bands")
        self.assertEqual(rc, 0, out)
        rc, out = self.cli("get", self.rounds, "--project", "shop", "--on", "host-a")
        self.assertEqual(rc, 0, out)
        self.assertIn("lt300=1,ge1000=3", out)
        self.assertEqual(self.rows()[-1]["old"], "ge1000=2")
        rc, out = self.cli("unset", self.rounds, "shop", "--on", "host-a", "--why", "restore")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.rows()[-1]["new"], "ge1000=2")
        self.assertIn("ge1000=4", self.cli("get", self.rounds, "--project", "other")[1])

    def test_project_fallback_and_default(self):
        self.write(self.rounds, "shop:ge1000=2\n*:ge1000=3")
        self.write(self.rounds, "*:ge1000=4", live=True)
        spec = self.tab[self.rounds]
        layer, base = limit.read_host("host-a", None, self.rounds)
        self.assertEqual(limit.value_for(spec, "host-a", "shop", layer, base), "ge1000=2")
        self.assertEqual(limit.value_for(spec, "host-a", "other", layer, base), "ge1000=4")
        self.assertEqual(limit.value_for(spec, "host-a", "other", [], []), "ge1000=3")

    def test_project_edits_preserve_other_entries_on_same_or_split_lines(self):
        self.write(self.rounds, "shop:ge1000=2 other:\nge1000=4", live=True)
        rc, out = self.cli("set", self.rounds, "shop:ge1000=3", "--on", "host-a", "--why", "edit one")
        self.assertEqual(rc, 0, out)
        layer, base = limit.read_host("host-a", None, self.rounds)
        self.assertEqual(limit.value_for(self.tab[self.rounds], "host-a", "other", layer, base), "ge1000=4")
        rc, out = self.cli("unset", self.rounds, "shop", "--on", "host-a", "--why", "remove one")
        self.assertEqual(rc, 0, out)
        self.assertEqual((self.cfg / "live" / self.rounds).read_text(), "other:ge1000=4\n")

    def test_project_input_and_reader_refusal(self):
        for args in (("shop:ge1000=2",), ("ge1000=2", "--all"),
                     ("shop:ge1000=2", "shop:ge1000=3", "--all"),
                     ("../bad:ge1000=2", "--all"), ("shop:blocked", "--all")):
            rc, out = self.cli("set", self.rounds, *args, "--why", "invalid")
            self.assertEqual(rc, 2, out)
        self.assertFalse(self.rows())

    def test_project_peer_trial_and_readback(self):
        peer = self.root / "peer-config"
        peer.mkdir()
        (peer / "home").write_text(str(self.root))
        module = self.root / "modules" / "wharf-runs"
        module.mkdir(parents=True)
        (module / "limits").write_text(self.rounds + " project 3 unused\n")
        def ssh(_alias, cmd, stdin=None, new_session=False):
            env = dict(os.environ, REGATTA_CONFIG=str(peer), HOME=str(self.root / "peer-state"))
            r = subprocess.run(["/bin/sh", "-c", cmd], input=stdin, capture_output=True,
                               text=True, env=env, timeout=10)
            if r.returncode:
                raise OSError(r.stderr)
            return r.stdout
        with patch.object(limit, "fleet", return_value={"host-a": None, "peer-b": "alias-b"}), \
                patch.object(limit, "run_ssh", side_effect=ssh):
            rc, out = self.cli("set", self.rounds, "*:ge1000=2", "--on", "peer-b", "--why", "peer default")
            self.assertEqual(rc, 0, out)
            rc, out = self.cli("get", self.rounds, "--project", "shop", "--on", "peer-b")
            self.assertEqual(rc, 0, out)
            self.assertIn("ge1000=2", out)
            rc, out = self.cli("unset", self.rounds, "*", "--on", "peer-b", "--why", "restore peer")
            self.assertEqual(rc, 0, out)
        self.assertFalse((peer / "live" / self.rounds).exists())

    def test_project_guard_inherits_wildcard(self):
        self.write(self.rounds, "*:ge1000=2", live=True)
        limit.log(dict(at=dt.datetime.now(dt.timezone.utc).isoformat(), by="host-a", host="host-a",
                       key=self.rounds, word="*", old="ge1000=3", new="ge1000=2", session="other", why="new cap"))
        rc, out = self.cli("set", self.rounds, "shop:ge1000=3", "--on", "host-a", "--why", "undo")
        self.assertEqual(rc, 2, out)
        self.assertIn("new cap", out)
        rc, out = self.cli("set", self.rounds, "shop:ge1000=3", "--on", "host-a", "--why", "override", "--over")
        self.assertEqual(rc, 0, out)
        self.assertTrue(self.rows()[-1]["over"])

    def test_group_list_bounds_drift_and_filter(self):
        self.tab["x/unrelated"] = dict(self.tab[self.rounds], group="other")
        # A second host's value comes from its actual row; no remote process is needed here.
        with patch.object(limit, "fleet", return_value={"host-a": None, "peer-b": None}), \
                patch.object(limit, "read_host_keys", side_effect=lambda h, a, ks, held=None: {
                    k: (None, ["*:ge1000=" + ("2" if h == "host-a" else "3")]) for k in ks}), \
                patch.object(limit, "reads", return_value={}):
            rc, out = self.cli("list", "--group", "overhead", "--project", "shop")
        self.assertEqual(rc, 0, out)
        self.assertIn("bounds: 0-5 per band", out)
        self.assertIn("DRIFT  " + self.rounds + ": host-a ge1000=2, peer-b ge1000=3", out)
        self.assertIn("ADVICE  trim:", out)
        self.assertNotIn("x/unrelated", out)
        # trim's standing advice, one ADVICE line each; a trim that fails or is absent is a line, never the exit
        stub = self.root / "trim-stub.py"
        stub.write_text("import sys\nif sys.argv[1:] != ['advise', '--standing']:\n    sys.exit(9)\n"
                        "print('trim: align `build-review-rounds` - reads 2 where the owner set it')\n")
        for env, want in ((str(stub), "ADVICE  trim: align `build-review-rounds` - reads 2 where the owner set it"),
                          ("none", "ADVICE  trim: plumb's trim is not installed here"),
                          (str(self.root / "missing.py"), "ADVICE  trim: its standing advice was not read (exit 2)")):
            with patch.object(limit, "fleet", return_value={"host-a": None}), patch.dict(os.environ, LIMIT_TRIM=env), \
                    patch.object(limit, "reads", return_value={}):
                rc, out = self.cli("list", "--group", "overhead")
            self.assertEqual(rc, 0, out)
            self.assertIn(want, out)
        self.assertEqual(self.cli("list", "--group", "unknown")[0], 2)
        def equivalent(h, _alias, keys, held=None):
            banded = "ge1000=3" if h == "host-a" else "docs=3,lt100=3,lt300=3,lt1000=3,ge1000=3"
            return {k: (None, ["*:" + banded]) if self.tab[k]["shape"] == "project" else (None, None) for k in keys}
        with patch.object(limit, "fleet", return_value={"host-a": None, "peer-b": None}), \
                patch.object(limit, "read_host_keys", side_effect=equivalent), \
                patch.object(limit, "reads", return_value={}):
            rc, out = self.cli("list", "--group", "overhead")
        self.assertEqual(rc, 0, out)
        self.assertIn("DRIFT  none among reached hosts", out)

    def test_all_names_missing_builder_logins(self):
        self.write("wharf-runs/features", "host-a:claude\nhost-a-codex:codex\nhost-a-antigravity:agy")
        rc, out = self.cli("get", self.rounds, "--all")
        self.assertEqual(rc, 0, out)
        self.assertIn("no road to host-a-codex, host-a-antigravity", out)
        # naming only: the repository guard and fleet_rows' notes still read lighthouse/hosts alone
        self.assertEqual(limit.roadless({"host-a": None}), [])
        self.assertEqual(limit.roadless({"host-a": None}, builders=True), ["host-a-codex", "host-a-antigravity"])

    def test_bounds_case_scalar_and_spacing(self):
        values.check_bounds("ON", "on|off")                      # the readers lower-case an enum word
        with self.assertRaises(ValueError) as e:
            values.check_bounds("maybe", "on|off")
        self.assertEqual(str(e.exception), "maybe outside bounds on|off")   # no band named for a scalar
        values.check_bounds("3", "1-20; docs 0-1")               # a docs clause judges a banded value only
        with self.assertRaises(ValueError):
            values.check_bounds("docs=3,ge1000=3", "1-20; docs 0-1")
        self.assertEqual(values.band_values("lt300 =1, ge1000= 3")["lt100"], "1")

    def test_trial_refuses_banded_spelling_a_scalar_reader_falls_back_from(self):
        spec = dict(shape="plain", bounds="finish|yard", module=self.root, default="finish",
                    probe="echo finish; echo 'holds a value not one of finish|yard' >&2")
        self.assertIn("does not read a banded value", limit.trial("x/road", spec, "host-a", "ge1000=finish"))
        self.assertIsNone(limit.trial("x/road", dict(spec, probe="echo finish"), "host-a", "finish"))

    def test_a_plain_past_upgrades_to_the_wildcard(self):
        """S5: a key that was plain takes the project shape; its one live value and its word-null history are `*`."""
        spec = dict(self.tab[self.rounds])
        self.assertEqual(limit.drift_value(spec, "2", None), limit.drift_value(spec, "*:2", None))
        self.assertEqual(values.project_value(common.config_entries(["2"]), "shop", "ge1000=3"), "2")
        self.assertEqual(values.project_value(common.config_entries(["2", "shop:ge1000=4"]), "shop"), "ge1000=4")
        self.write(self.rounds, "2", live=True)   # the owner's live cap, written while the key was plain
        layer, base = limit.read_host("host-a", None, self.rounds)
        self.assertEqual(limit.value_for(spec, "host-a", "shop", layer, base), "2")
        rc, out = self.cli("get", self.rounds, "--project", "shop", "--on", "host-a")
        self.assertEqual(rc, 0, out)
        self.assertIn("live", out)
        # its history row, word null, still guards a `*:` change the other way
        limit.log(dict(at=dt.datetime.now(dt.timezone.utc).isoformat(), by="host-a", host="host-a",
                       key=self.rounds, word=None, line="2", old="3", new="2", session="other", why="the owner's cap"))
        rc, out = self.cli("set", self.rounds, "*:ge1000=3", "--on", "host-a", "--why", "undo")
        self.assertEqual(rc, 2, out)
        self.assertIn("the owner's cap", out)
        # a set on another project keeps the legacy line serving the rest
        rc, out = self.cli("set", self.rounds, "shop:ge1000=1", "--on", "host-a", "--why", "one project", "--over")
        self.assertEqual(rc, 0, out)
        layer, base = limit.read_host("host-a", None, self.rounds)
        self.assertEqual(limit.value_for(spec, "host-a", "other", layer, base), "2")
        self.assertEqual(limit.value_for(spec, "host-a", "shop", layer, base), "ge1000=1")

    def test_a_plain_past_of_several_tokens_is_one_wildcard_value(self):
        """The S5 build review: a bare value of several tokens (on one line, or one word per line as the overlay
        writes it) is one `*:` value beside a project line, never one entry a token of which `*` keeps the first."""
        spec = dict(self.tab[self.rounds])
        for base in ("lt100=1, ge1000=3", "lt100=1,\nge1000=3"):
            with self.subTest(base=base):
                self.write(self.rounds, base)
                self.write(self.rounds, "shop:ge1000=4", live=True)
                entries, why = common.config_read_project(self.rounds)
                self.assertIsNone(why)
                self.assertEqual(values.project_value(entries, "other"), "lt100=1, ge1000=3")
                self.assertEqual(values.project_value(entries, "shop"), "ge1000=4")
                self.assertEqual(limit.target_lines(spec, base.split("\n")), ["*:lt100=1, ge1000=3"])
        self.assertEqual(common.config_project_entries(["a=1,", "b=2", "shop:c=3", "d=4"]),
                         [("*", "a=1, b=2"), ("shop", "c=3 d=4")])
        # a note ends the run, as a plain reader stops at its `#`: its words split one per line are no value
        self.assertEqual(common.config_project_entries(["3", "#", "the", "owner", "shop:4"]), [("*", "3"), ("shop", "4")])
        self.write(self.rounds, "3\n#\nthe\nowner")
        self.write(self.rounds, "shop:4", live=True)
        entries, _ = common.config_read_project(self.rounds)
        self.assertEqual(values.project_value(entries, "other"), "3")

    def test_unset_of_an_empty_project_is_refused(self):
        """The S5 build review: a typed "" is no `*` (only a plain past's row reads so), and writes nothing."""
        self.write(self.rounds, "*:4\nshop:3", live=True)
        before = (self.cfg / "live" / self.rounds).read_text()
        rc, out = self.cli("unset", "--why", "t", self.rounds, "", "--on", "host-a")
        self.assertEqual(rc, 2, out)
        self.assertIn("a project is a lower-case name or *", out)
        self.assertEqual((self.cfg / "live" / self.rounds).read_text(), before)

    def test_group_typo_with_repo_is_refused(self):
        rc, out = self.cli("list", "--group", "overhad", "--repo", ".")
        self.assertEqual(rc, 2, out)
        self.assertIn("no limits group", out)
        rc, out = self.cli("list", "--group", "overhead", "--repo", ".")
        self.assertEqual(rc, 2, out)
        self.assertIn("has no repository limits", out)

    def test_presets_write_flat_rows_and_do_not_mask_later_set(self):
        for name in ("lean", "standard", "thorough"):
            rc, out = self.cli("preset", "overhead", name, "--on", "host-a", "--why", "one reason")
            self.assertEqual(rc, 0, out)
            rows = self.rows()
            self.assertTrue(rows)
            self.assertTrue(all(r["why"] == "one reason" and r["preset"].startswith("overhead/") for r in rows))
            recipe = limit.PRESETS["overhead"][name]
            for key, value in recipe.items():
                layer, base = limit.read_host("host-a", None, key)
                self.assertEqual(limit.value_for(self.tab[key], "host-a", "shop", layer, base), value)
        rc, out = self.cli("set", self.rounds, "shop:ge1000=2", "--on", "host-a", "--why", "ordinary set")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.rows()[-1]["new"], "ge1000=2")
        self.assertNotIn("preset", self.rows()[-1])
        self.assertFalse((self.cfg / "live" / "overhead").exists())

    def test_preset_project_refuses_keys_that_reach_every_project(self):
        rc, out = self.cli("preset", "overhead", "lean", "--project", "shop", "--on", "host-a", "--why", "scoped")
        self.assertEqual(rc, 2, out)
        self.assertIn("not project-shaped", out)
        self.assertIn("nothing written", out)
        self.assertFalse(self.rows())
        for key in self.tab:
            self.tab[key]["shape"] = "project"
            self.tab[key]["probe"] = self.tab[key]["probe"].replace(" plain ", " project ").replace(" {host} ", " {project} ")
        rc, out = self.cli("preset", "overhead", "lean", "--project", "shop", "--on", "host-a", "--why", "scoped")
        self.assertEqual(rc, 0, out)
        self.assertTrue(self.rows())
        self.assertTrue(all(r["word"] == "shop" for r in self.rows()))
        # a project inheriting the value from `*:` still gets its own line: the preset pins it
        before = len(self.rows())
        self.write(self.rounds, "*:" + limit.PRESETS["overhead"]["lean"][self.rounds], live=True)
        rc, out = self.cli("preset", "overhead", "lean", "--project", "other", "--on", "host-a", "--why", "pin")
        self.assertEqual(rc, 0, out)
        self.assertIn(self.rounds, [r["key"] for r in self.rows()[before:] if r["word"] == "other"])

    def test_preset_keeps_matching_rows(self):
        args = ("preset", "overhead", "lean", "--all", "--why", "same")
        rc, out = self.cli(*args)
        self.assertEqual(rc, 0, out)
        rows = len(self.rows())
        rc, out = self.cli(*args)
        self.assertEqual(rc, 0, out)
        self.assertEqual(len(self.rows()), rows)
        self.assertIn("keep " + self.rounds, out)

    def test_preset_preflight_no_partial_write(self):
        for failure in ("missing", "refused", "guarded"):
            with self.subTest(failure=failure):
                key = "wharf/review-tiers"  # last recipe entry: earlier values have already passed their trials
                self.assertEqual(list(limit.PRESETS["overhead"]["lean"])[-1], key)
                if failure == "missing":
                    self.tab.pop(key)
                elif failure == "refused":
                    self.tab[key]["bounds"] = "on|off"
                else:
                    self.tab[key]["bounds"] = ""
                    limit.log(dict(at=dt.datetime.now(dt.timezone.utc).isoformat(), by="host-a", host="host-a",
                                   key=key, word=None, old="one=100,xhigh=1000", new="one=50,xhigh=1000",
                                   session="other", why="keep depth"))
                rc, out = self.cli("preset", "overhead", "lean", "--all", "--why", "preflight")
                self.assertEqual(rc, 2, out)
                self.assertFalse((self.cfg / "live" / self.rounds).exists())
                if failure == "missing":
                    self.tab[key] = dict(self.tab["wharf-runs/build-review-bar"], bounds="")

    def test_preset_overhead_writes_audit_before_landing_road(self):
        for name, recipe in limit.PRESETS["overhead"].items():
            keys = list(recipe)
            self.assertLess(keys.index("wharf-runs/landing-audit"), keys.index("wharf-runs/landing-road"), name)
            self.assertEqual(keys[-1], "wharf/review-tiers", name)

    def test_unattended_preset_is_refused(self):
        with patch.dict(os.environ, REGATTA_UNATTENDED="1"):
            rc, out = self.cli("preset", "overhead", "lean", "--all", "--why", "no", "--over")
        self.assertEqual(rc, 2, out)
        self.assertFalse(self.rows())

    def test_preset_unreachable_host_keeps_reachable_writes(self):
        original = limit.read_host
        def read(h, a, key):
            if h == "peer-b":
                raise OSError("unreachable fixture")
            return original(h, a, key)
        with patch.object(limit, "fleet", return_value={"host-a": None, "peer-b": "alias-b"}), \
                patch.object(limit, "read_host", side_effect=read), \
                patch.object(limit, "run_ssh", side_effect=OSError("unreachable fixture")):
            rc, out = self.cli("preset", "overhead", "lean", "--all", "--why", "partial fleet")
        self.assertEqual(rc, 3, out)
        self.assertIn("could not reach peer-b", out)
        self.assertTrue(self.rows())
        self.assertTrue(all(r["host"] == "host-a" for r in self.rows()))

    def test_unset_adapter_that_cannot_launch_writes_nothing(self):
        adapter = self.root / "ci-provider"
        adapter.write_text("#!/bin/sh\nexit 0\n")  # intentionally non-executable, not a mocked OSError
        spec = dict(probe="bin/ci-provider --check-timeout")
        a = type("Args", (), dict(verb="unset", repo="."))()
        with patch.object(common, "tool", return_value=adapter):
            with self.assertRaises(limit.Usage):
                limit.repository_call(a, spec, "get")
            a.verb = "get"
            with self.assertRaises(limit.Unknown):
                limit.repository_call(a, spec, "get")
        self.assertFalse(self.rows())


ORIGINAL_TABLE = limit.table
if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]], verbosity=2)
