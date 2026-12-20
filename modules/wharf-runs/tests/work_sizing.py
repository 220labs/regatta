"""Planning pair and advisory ceiling regressions; called by test_wharf.sh in its fixture."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

B, T = Path(sys.argv[1]), Path(sys.argv[2])
sys.argv = sys.argv[:1]
sys.path.insert(0, str(B))
sys.path.insert(0, str(B.parents[1] / "regatta/tests"))
import own_config  # noqa: E402
own_config.own(T, "test_wharf")
import blueprintlib as bp  # noqa: E402
size = bp.size_reader()
import limit_values  # noqa: E402


class WorkSizing(unittest.TestCase):
    def setUp(self):
        self.box = tempfile.TemporaryDirectory(dir=T)
        self.addCleanup(self.box.cleanup)
        self.root = Path(self.box.name)
        self.cfg = self.root / "config"
        (self.cfg / "wharf-runs").mkdir(parents=True)
        self.repo = self.root / "shop"
        self.repo.mkdir()
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        (self.repo / "docs").mkdir()
        self.doc = self.repo / "docs/plan.md"
        self.env = dict(os.environ, REGATTA_CONFIG=str(self.cfg))

    def cli(self, *args):
        return subprocess.run([sys.executable, str(B / "wharf"), *map(str, args)], env=self.env,
                              capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)

    def plan(self, fields):
        return ("# Example\n\n## Action plan\n\n"
                "- **S1 — build** · session `worker` | project `shop` · " + fields + " · status: not started\n")

    def read(self, fields, ceiling="shop:shadow"):
        self.doc.write_text(self.plan(fields))
        (self.cfg / "wharf-runs/bundle-units").write_text(ceiling)
        return self.cli("check", self.doc, "--json")

    def test_legacy_unknown_and_unchanged_warning(self):
        r = self.read("lines: 1200")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        d = json.loads(r.stdout)
        self.assertIn("past the step rule", d["warnings"][0])
        s = d["steps"][0]["sizing"]
        self.assertEqual((s["code"], s["tests"], s["units"]), (None, None, None))
        self.assertEqual(s["shadow"], dict.fromkeys(("1", "2", "3")))
        self.assertIsNone(size.estimate_pair({"lines": 0}))

    def test_pair_keeps_lines_and_docs_count_as_code(self):
        r = self.read("lines: 420 · test_lines: 240 · doc_lines: 30")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        row = json.loads(r.stdout)["steps"][0]
        self.assertEqual((row["lines"], row["test_lines"], row["doc_lines"]), (420, 240, 30))
        self.assertEqual((row["sizing"]["code"], row["sizing"]["tests"]), (210, 240))
        self.assertEqual(row["sizing"]["shadow"], {"1": "seek-cut", "2": "within", "3": "within"})
        self.assertIsNone(row["sizing"]["advice"])
        self.assertEqual(size.estimate_pair(dict(lines=0, test_lines=0, doc_lines=150)), (150, 0))
        self.assertEqual(size.estimate_pair(dict(lines=10, test_lines=10)), (0, 10))
        r = self.read("lines: 0 · test_lines: 0 · doc_lines: 150")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertEqual(json.loads(r.stdout)["steps"][0]["sizing"]["shadow"]["1"], "seek-cut")

    def test_strict_pairs(self):
        for fields in ("lines: 10 · test_lines: 11", "lines: 10 · doc_lines: 5",
                       "lines: 10 · test_lines: -1", "lines: -1 · test_lines: 0",
                       "lines: 10 · test_lines: 0 · doc_lines: -1", "lines: 10 · test_lines: 1.5",
                       "lines: 10 · test_lines: true", "lines: ~10 · test_lines: 0",
                       "lines: 10 · test_lines: 1 · test_lines: 2", "test_lines: 0",
                       "lines: 10 · test_lines: unknown", "lines: 10 · test_lines:"):
            with self.subTest(fields=fields):
                r = self.read(fields)
                self.assertEqual(r.returncode, 2, r.stderr + r.stdout)
                self.assertTrue(bp.plan_size_problems(self.plan(fields)))
        for field in ("lines", "test_lines", "doc_lines"):
            for value in (None, -1, True, 1.5, "10"):
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    size.estimate_pair(dict(dict(lines=10, test_lines=2, doc_lines=0), **{field: value}))

    def test_boundaries_each_axis_and_union(self):
        for n in (1, 2, 3):
            for code, tests, expected in ((150*n-1, 0, "within"), (150*n, 0, "seek-cut"),
                                          (150*n+1, 0, "seek-cut"), (0, 400*n-1, "within"),
                                          (0, 400*n, "seek-cut"), (0, 400*n+1, "seek-cut")):
                # At one unit the below-boundary advice is to look for one neighbour.
                expected = "seek-neighbour" if n == 1 and expected == "within" else expected
                self.assertEqual(size.bundle_advice((code, tests), "shadow")["shadow"][str(n)], expected)
                self.assertEqual(size.bundle_advice((code, tests), str(n))["advice"], expected)
        self.assertEqual(size.units(150, 400), 1)
        self.assertEqual(size.units(300, 100), 2)
        self.assertEqual(size.units(0, 1200), 3)
        self.assertEqual(size.bundle_advice((80+80, 10+10), "1")["advice"], "seek-cut")
        # Changing the shared scaling rule moves planning too; no private ratio copy.
        with patch.object(size, "CODE_RATIO", 2):
            self.assertEqual(size.units(150, 0), .75)
            self.assertEqual(size.bundle_advice((150, 0), "1")["advice"], "seek-neighbour")

    def test_limit_unknowns_precedence_live_and_probe(self):
        for value in ("", "4", "0", "2.0", "-1", "SHADOW", "docs=1,ge1000=2"):
            r = self.read("lines: 160 · test_lines: 0", "shop:" + value)
            self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
            self.assertIsNone(json.loads(r.stdout)["steps"][0]["sizing"]["ceiling"])
            self.assertEqual(self.cli("bundle-units", "--project", "shop").returncode, 2)
        r = self.read("lines: 160 · test_lines: 0", "*:3\nshop:shadow")
        self.assertEqual(json.loads(r.stdout)["steps"][0]["sizing"]["ceiling"], "shadow")
        self.assertEqual(self.cli("bundle-units", "--project", "other").stdout.strip(), "3")
        live = self.cfg / "live/wharf-runs"
        live.mkdir(parents=True)
        (live / "bundle-units").write_text("*:2")
        self.assertEqual(self.cli("bundle-units", "--project", "shop").stdout.strip(), "shadow")
        (live / "bundle-units").write_text("shop:1")
        self.assertEqual(self.cli("bundle-units", "--project", "shop").stdout.strip(), "1")
        (live / "bundle-units").unlink()
        (self.cfg / "wharf-runs/bundle-units").unlink()
        # Unset, the declared default serves, as the core's `limit get` shows it; shadow never acts.
        r = self.cli("bundle-units", "--project", "shop")
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "shadow"))
        r = self.cli("check", self.doc, "--json")
        s = json.loads(r.stdout)["steps"][0]["sizing"]
        self.assertEqual((s["ceiling"], s["advice"], sorted(s["shadow"])), ("shadow", None, ["1", "2", "3"]))
        spec = (B.parent / "limits").read_text()
        self.assertIn("# bounds: shadow|1|2|3", spec)
        for value in ("shadow", "1", "2", "3"):
            limit_values.check_bounds(value, "shadow|1|2|3")
        for value in ("4", "0", "1.5", "unknown"):
            with self.assertRaises(ValueError):
                limit_values.check_bounds(value, "shadow|1|2|3")

    def test_blueprint_uses_same_estimate(self):
        text = ("---\nship: pairs\nrepo: shop\ncreated: 2026-12-19\nsteps:\n"
                "  - id: probe\n    provider: shell\n    command: echo ok\n"
                "    lines: 420\n    test_lines: 240\n    doc_lines: 30\n---\n")
        (self.cfg / "wharf-runs/bundle-units").write_text("shop:shadow")
        for repo in ("shop", "team/shop", str(self.repo)):
            self.doc.write_text(text.replace("repo: shop", "repo: " + repo))
            r = self.cli("check", self.doc, "--json")
            self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
            row = json.loads(r.stdout)["steps"][0]
            self.assertEqual((row["sizing"]["code"], row["sizing"]["tests"]), (210, 240))
            self.assertEqual(row["sizing"]["ceiling"], "shadow")
            self.assertEqual(row["lines"], 420)
        for bad in ("true", "1.2", "-1", "421", "null", "'240'"):
            self.doc.write_text(text.replace("test_lines: 240", "test_lines: " + bad))
            self.assertNotEqual(self.cli("check", self.doc).returncode, 0, bad)

    def test_pinned_legacy_blueprint_uses_effective_repo(self):
        import common
        sender = "/sender-only/projects/shop"
        text = ("---\nship: pinned\nrepo: " + sender + "\ncreated: 2026-12-19\nsteps:\n"
                "  - id: probe\n    provider: shell\n    command: echo ok\n---\n")
        self.assertFalse((self.cfg / "wharf-runs/bundle-units").exists())
        real_resolve = Path.resolve

        def resolve(path, *args, **kwargs):
            if str(path) == sender:
                raise PermissionError("sender-side repo unavailable")
            return real_resolve(path, *args, **kwargs)

        with patch.object(common, "CONFIG", self.cfg), patch.object(Path, "resolve", resolve):
            with self.assertRaises(PermissionError):
                common.repo_key(sender)
            loaded = bp.load(self.doc, text=text, key="shop")
        self.assertEqual(loaded["meta"]["repo"], sender)
        sizing = loaded["steps"][0]["sizing"]
        self.assertEqual((sizing["code"], sizing["tests"], sizing["ceiling"]), (None, None, "shadow"))
        self.assertEqual(sizing["source"], "legacy")

    def test_status_note_and_legacy_duplicates_read_as_main(self):
        legacy = "### x\n\n## Action plan\n\n- **S1 — build** · session `worker` | project `shop` · "
        for tail in ("lines: 400 · status: done 2026-12-01 claude/x/y · test_lines: about 120",
                     "lines: 400 · status: done 2026-12-01 · test_lines: 500 landed",
                     "lines: 400 · status: not started · lines: 380 revised"):
            text = legacy + tail + "\n"
            self.assertEqual(bp.plan_size_problems(text, keyed=True), [], tail)
            self.assertEqual(bp.plan_sizing(text)[0]["sizing"]["source"], "legacy", tail)
        bad = bp.plan_size_problems(legacy + "lines: 4x0 · lines: 400 · status: not started\n", keyed=True)
        self.assertEqual(len(bad), 1)
        self.assertIn("(line 5): lines: '4x0' is no plain number", bad[0][1])
        bad = bp.plan_size_problems(legacy + "lines: 400 · test_lines: 9 · test_lines: 8 · status: x\n", keyed=True)
        self.assertIn("(line 5): duplicate test_lines", bad[0][1])
        pair = bp.plan_sizing(legacy + "lines: 400 · test_lines: 100 · status: done · doc_lines: about 9\n")
        self.assertEqual((pair[0]["sizing"]["code"], pair[0]["sizing"]["tests"]), (300, 100))

    def test_sibling_worktree_reads_primary_project(self):
        subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t",
                        "commit", "-q", "--allow-empty", "-m", "seed"], check=True)
        side = self.root / "shop-feature"
        subprocess.run(["git", "-C", str(self.repo), "worktree", "add", "-q", str(side)], check=True)
        (side / "docs").mkdir(exist_ok=True)
        (side / "docs/plan.md").write_text(self.plan("lines: 160 · test_lines: 0"))
        (self.cfg / "wharf-runs/bundle-units").write_text("shop:1\n*:3")
        r = self.cli("check", side / "docs/plan.md", "--json")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertEqual(json.loads(r.stdout)["steps"][0]["sizing"]["ceiling"], "1")

    def test_project_keeps_git_path_bytes(self):
        self.repo = self.repo.rename(self.root / "shop\r")
        self.doc = self.repo / "docs/plan.md"
        r = self.read("lines: 160 · test_lines: 0", "shop:1\n*:shadow")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertEqual(json.loads(r.stdout)["steps"][0]["sizing"]["ceiling"], "shadow")

    def test_project_unreadable_git_is_unknown(self):
        import common
        cli = common.load_source("sizing_wharf", B / "wharf")
        for error in (FileNotFoundError(), subprocess.TimeoutExpired("git", 10)):
            with patch.object(cli.subprocess, "run", side_effect=error):
                self.assertEqual(cli.check_project(self.doc), "*")
        for rc in (0, 128):
            with patch.object(cli.subprocess, "run", return_value=subprocess.CompletedProcess([], rc, b"")):
                self.assertEqual(cli.check_project(self.doc), "*")

    def test_instructions_follow_reader(self):
        paths = [B.parents[1] / "wharf/agents" / (name + ".md")
                 for name in ("architect", "sr-architect", "principal-architect")]
        paths.append(B.parents[1] / "sextant/agents/sounder.md")
        bodies = [p.read_bytes().split(b"<!-- shared:", 1)[1] for p in paths]
        self.assertTrue(all(body == bodies[0] for body in bodies))
        body = " ".join(bodies[0].decode().split())
        c, t = size.scaled_caps(size.UNIT_BASE)
        self.assertIn("%s code / %s tests" % (size.fmt_cap(c), size.fmt_cap(t)), body)
        self.assertIn("U = max(C/%s, T/%s)" % (size.fmt_cap(c), size.fmt_cap(t)), body)
        self.assertIn("C = lines - test_lines + doc_lines, T = test_lines", body)
        self.assertIn("shadow|1|2|3", body)
        self.assertIn("inside %d–%d expected code lines" % (bp.STEP_LINES[0], bp.STEP_LINES[1]-1), body)


if __name__ == "__main__":
    unittest.main()
