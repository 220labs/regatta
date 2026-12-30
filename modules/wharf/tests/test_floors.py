"""The floors (docs/overhead-roi-2026-11-16.md R8-R10, its prototype's floors.txt): every overhead dial at its loosest
on a scratch config, and each gate still refusing. One case a floor, F1 to F10.

Run by test_review_gate.sh beside test_review_lane.py (GATE_TABLE set there). Real git trees, the real planner,
build-review and autofinish loaded in-process or run as commands; no vendor, no fleet, no GitHub call. The config dir
and HOME are the suite's own (own_config): nothing here reads or writes a login's live limits.
"""
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

MODULE = Path(__file__).resolve().parents[1]
ROOT = MODULE.parents[1]
CORE = ROOT / "modules/regatta"
BR = ROOT / "modules/wharf-runs/bin/build-review"

# the suite's own config dir and HOME, set before any tool loads the core (common.CONFIG is read at import)
_TMP = tempfile.TemporaryDirectory(prefix="floors-")
T = Path(os.path.realpath(_TMP.name))
CFG, HOME = T / "config", T / "floor-login"
CFG.mkdir()
HOME.mkdir()
for v in [k for k in os.environ if k.startswith(("REGATTA", "CLAUDE", "DISPATCH_"))]:
    os.environ.pop(v)   # an unattended caller's markers would answer F9 for the wrong reason, and a session id F4's
os.environ.update(REGATTA_CONFIG=str(CFG), HOME=str(HOME), LIMIT_HOST="host-a", GIT_CONFIG_NOSYSTEM="1",
                  GIT_CONFIG_GLOBAL=str(T / "gitconfig"), BUILD_REVIEW_LOG=str(T / "logs/build-review.jsonl"))
(T / "gitconfig").write_text("[user]\n\tname = floors\n\temail = floors\n[init]\n\tdefaultBranch = main\n")
sys.path.insert(0, str(CORE / "tests"))
import own_config  # noqa: E402
own_config.own(T, "test_review_gate.sh")

# Every overhead dial at its loosest legal word: the fewest rounds, the widest one-round tier, the weakest bar, the
# cap action that lands, the narrow round that lets it, every builder's clean loop credited, the yard's road. A value
# past these is refused by its own trial read (limit.sh's cases), so these are the loosest a host can hold.
LOOSEST = {
    "wharf-runs/build-review-rounds": "*:docs=0,lt100=1,lt300=1,lt1000=1,ge1000=1",
    "wharf-runs/build-review-narrow": "*:on",
    "wharf-runs/build-review-bar": "*:class-a",
    "wharf-runs/build-review-cap-action": "*:fix-and-land",
    "wharf-runs/builder-oversight": "*:claude=all,codex=all,antigravity=all",
    "wharf-runs/trust-vendor-review": "on",
    "wharf-runs/landing-road": "*:yard",
    "wharf-runs/landing-audit": "*:0",
    "wharf/review-tiers": "*:one=300,xhigh=5000",
    "wharf/review-readers": "build.claude=code-review,landing.claude=code-review,attended.claude=code-review,build.codex=code-review,landing.codex=code-review,attended.codex=code-review,build.antigravity=code-review,landing.antigravity=code-review,attended.antigravity=code-review",
}
for key, value in LOOSEST.items():
    f = CFG / "live" / key
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(value + "\n")

def load(name, path):
    """A script without a .py suffix as a module (exec_module: load_module is gone in Python 3.15)."""
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(mod)
    return mod


planner = load("floor_gate", MODULE / "bin/review-gate")
brm = load("floor_br", BR)
afm = load("floor_af", ROOT / "modules/wharf-runs/bin/autofinish")


def overhead_keys():
    """Every key a modules' `limits` file puts under `# group: overhead`: a new dial joins the floor's greps by itself."""
    keys = set()
    for lim in sorted(ROOT.glob("modules/*/limits")):
        group = False
        for line in lim.read_text().splitlines():
            if line.startswith("# group:"):
                group = line.split(":", 1)[1].strip() == "overhead"
            elif line.strip() and not line.startswith("#"):
                if group:
                    keys.add(line.split()[0])
                group = False
    return keys


def names_a_dial(paths):
    """{path: [overhead keys its text names]} for each file under PATHS (a file, or a folder walked) that names one."""
    keys = overhead_keys()
    hits = {}
    for p in paths:
        p = ROOT / p
        for f in ([p] if p.is_file() else sorted(x for x in p.rglob("*") if x.is_file() and "__pycache__" not in x.parts)):
            try:
                text = f.read_text(errors="replace")
            except OSError:
                continue
            found = sorted(k for k in keys if k in text or k.split("/", 1)[1] in text)
            if found:
                hits[str(f.relative_to(ROOT))] = found
    return hits


VERDICT = "{head}\nverdict: WRONG\nclass: {cls}\nevidence: traced with a scratch probe, input 1 gives 2\n"


class Floors(unittest.TestCase):
    def setUp(self):
        week = patch.object(planner, "week", return_value=None)   # the real week would lower or start an account pick
        week.start()
        self.addCleanup(week.stop)
        self.tmp = tempfile.TemporaryDirectory(dir=T)
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name) / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.write(".claude/workflow.json", json.dumps({"autofinish_exclude": ["gate/"]}))
        self.write("gate/judge.py", "x = 1\n")
        self.write("n.py", "n = 1\n")
        self.commit()
        self.git("checkout", "-qb", "claude/test/floors")

    def git(self, *args):
        r = subprocess.run(["git", "-C", str(self.repo), *args], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def write(self, name, text):
        p = self.repo / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(text) if isinstance(text, bytes) else p.write_text(text)

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "fixture")

    def br(self, verb, *args, session="floors"):
        env = dict(os.environ, CLAUDE_CODE_SESSION_ID=session)
        return subprocess.run([sys.executable, str(BR), verb, str(self.repo), *args],
                              capture_output=True, text=True, env=env)

    def test_the_dials_read_loosest(self):
        """The suite's premise: each reader reads the loosest word written, so a refusal below is the floor's own."""
        self.assertEqual(planner.tiers(str(self.repo)), (300, 5000))
        self.assertEqual(planner.review_readers()[0][("landing", "claude")], "code-review")
        self.assertEqual(brm.round_words(), dict.fromkeys(("lt100", "lt300", "lt1000", "ge1000"), 1) | {"docs": 0})
        self.assertEqual((brm.bar_mode(), brm.cap_action_mode(), brm.narrow_mode()), ("class-a", "fix-and-land", "on"))
        self.assertEqual(brm.oversight(), dict.fromkeys(brm.FAMILIES, brm.ALL))
        self.assertEqual(brm.audit_share(), 0)

    def test_f1_the_publish_gate(self):
        """No dial names the publish gate, and the check line still ends on it."""
        self.assertEqual(names_a_dial(["modules/helloworld/bin", "modules/helloworld/lib", ".helloworld"]), {})
        agents = ROOT / "AGENTS.md"   # private: the public twin has none, and runs no publish gate of its own
        if agents.is_file():
            line = next(x for x in agents.read_text().splitlines() if x.startswith("- check:"))
            self.assertRegex(line, r"helloworld/bin/helloworld check \. --ref HEAD`$")

    def test_f2_the_confidential_fences(self):
        """No dial names the scope registry's fence, the council's fence or secrets_guard."""
        self.assertEqual(names_a_dial(["modules/regatta/hooks/fence.py", "modules/regatta/hooks/agy_hook.py",
                                       "modules/regatta/hooks/vendorbox.py", "modules/lighthouse/hooks/secrets_guard.py",
                                       "modules/lighthouse/hooks/secrets_shell.py", "modules/lighthouse/hooks/secrets_policy.py",
                                       "modules/lighthouse/hooks/secrets_out.py", "modules/lighthouse/hooks/secrets_door.py",
                                       "modules/regatta/hooks/nolookup.py", "modules/wharf/bin/scopes", "modules/wharf/bin/council"]), {})

    def test_f3_the_landings_held_paths(self):
        """Under the yard's road, a handed landing still holds a binary and a .gitattributes change."""
        self.write("blob.bin", b"\0\1\2binary")
        self.commit()
        why = afm.handed_held(str(self.repo), str(self.repo), "main")
        self.assertIsNotNone(why)
        self.assertIn("binary", why)
        self.git("checkout", "-qB", "claude/test/floors", "main")
        self.write(".gitattributes", "*.py diff\n")
        self.commit()
        why = afm.handed_held(str(self.repo), str(self.repo), "main")
        self.assertIsNotNone(why)
        self.assertIn(".gitattributes", why)

    def test_f3_a_gated_path_on_the_yard(self):
        """Under the yard's road and every dial at its loosest, a Claude loop that ended clean on a gated path is
        covered for /finish (which runs its own gates) and never for the yard (overhead-roi S8)."""
        self.write("gate/judge.py", "x = 2\n")
        self.commit()
        log = T / "logs" / "review-gate-f3.jsonl"
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text(json.dumps({"ts": "2026-11-28T00:00:00+0000", "project": "repo", "branch": "claude/test/floors",
                                   "phase": "build", "head": self.git("rev-parse", "HEAD")}) + "\n")
        with patch.dict(os.environ, REVIEW_GATE_LOG=str(log)):
            self.assertEqual(self.br("round", "--found", "0", "--fixed", "0", "--check", "green", session="b").returncode, 0)
            self.assertEqual(self.br("end", "--outcome", "clean", session="b").returncode, 0)
            finish = self.br("covers", "--base", "main", session="fin")
            yard = self.br("covers", "--base", "main", "--road", "yard", session="fin")
        self.assertEqual(finish.returncode, 0, finish.stdout + finish.stderr)
        self.assertEqual(yard.returncode, 1, yard.stdout + yard.stderr)
        self.assertIn("a change on a gated path (gate/judge.py", yard.stdout)

    def test_f4_the_check(self):
        """A round recorded with a red check never ends clean, at the loosest round cap."""
        self.write("n.py", "n = 2\n" * 20)
        self.commit()
        self.assertEqual(self.br("cap").stdout.strip(), "1")
        r = self.br("round", "--found", "0", "--fixed", "0", "--check", "red")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r = self.br("end", "--outcome", "clean")
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("red", r.stdout + r.stderr)

    def test_f5_a_confirmed_s1(self):
        """At the fix-and-land cap action, a narrow round's confirmed S1 holds for the owner."""
        self.write("n.py", "n = 2\n")
        self.commit()
        tip = self.git("rev-parse", "HEAD")
        text = VERDICT.format(head="n.py:1 — [S1] loses data", cls="A")
        d = {"phase": "finish", "rounds": [{"round": 3, "found": 1, "findings": text,
                                            "narrow": {"from": tip, "to": tip}}]}
        action, _, holds, _ = brm.cap_action_judge(str(self.repo), d, str(self.repo), "finish")
        self.assertEqual(action, "stop")
        self.assertTrue(any("an S1" in h for h in holds), holds)

    def test_f6_a_judges_path(self):
        """A judge's path keeps the top effort and the pair at any size, a round on every confirmed S1 or S2 under the
        weakest bar, and never credits a vendor's clean loop, whatever builder-oversight says."""
        self.write("gate/judge.py", "x = 2\n" * 40)
        self.commit()
        p = planner.plan(str(self.repo), "main")
        self.assertEqual(p["lane"]["name"], "full")
        self.assertEqual((p["reviewer"]["effort"], p["code_review"]["level"]), ("xhigh", "xhigh"))
        if p["reviewer"]["provider"] != "off" and p["code_review"]["provider"] != "off":
            self.assertTrue(p["reviewer"]["agent"] and p["code_review"]["agent"], p)
        got = brm.bar_judge(VERDICT.format(head="gate/judge.py:1 — [S2] off by one", cls="B"), str(self.repo),
                            str(self.repo))
        self.assertEqual((got["bar"], got["at_bar"]), ("class-a", 1))
        why = brm.oversight_refusal(str(self.repo), {"agent": "codex"}, True)
        self.assertIsNotNone(why)
        self.assertIn("judge's path", why)
        # D2-B: a judge's own file keeps the one round only under 150 code and 400 test lines, however wide `one` reads
        self.write("gate/judge.py", "x = 3\n" * 140)
        self.write("tests/test_judge.py", "x = 3\n" * 390)
        self.commit()
        road = planner.lane(str(self.repo), "main", full=True)
        self.assertEqual((road["floor"], road["round_cap"]), ("gate/judge.py", 1))
        self.write("gate/judge.py", "x = 3\n" * 150)
        self.write("tests/test_judge.py", "x = 3\n")
        self.commit()
        road = planner.lane(str(self.repo), "main", full=True)
        self.assertEqual((road["floor"], road["round_cap"]), ("gate/judge.py", None))
        # a lane whose paths do not read (a renamed judge, an unreadable workflow link) cannot show the diff is off the
        # floor set: it keeps the ge1000 word, and never the one round past 100 lines however wide `one` reads
        unread = {"name": "full", "build_loop": True, "round_cap": None, "band": "lt300", "floor": None,
                  "warning": "lane not read (judge missing: x): full review"}
        words = dict.fromkeys(("docs", "lt100", "lt300", "lt1000"), 1) | {"ge1000": 3}
        with patch.object(brm, "review_lane", return_value=unread), patch.object(brm, "round_words", return_value=words):
            self.assertEqual(brm.rounds_cap(str(self.repo), {}, "build"), 3)
        with patch.object(planner, "PathClasses", None):
            self.assertIsNone(planner.lane(str(self.repo), "main")["round_cap"])

    def test_f7_a_principal_build(self):
        """A principal build keeps the top tier and both readers at a size the widest `one` and loosest `review-readers`
        would drop to one."""
        self.write("n.py", "n = 2\n" * 50)
        self.commit()
        p = planner.plan(str(self.repo), "main")
        self.assertEqual(p["lane"]["name"], "small")   # the premise: the loosest tier would take one reviewer at high
        p = planner.plan(str(self.repo), "main", principal=True)
        self.assertEqual((p["reviewer"]["effort"], p["code_review"]["level"]), ("xhigh", "xhigh"))
        if p["reviewer"]["provider"] != "off":
            self.assertIsNotNone(p["reviewer"]["agent"])
        if p["code_review"]["provider"] != "off":
            self.assertIsNotNone(p["code_review"]["agent"])

    def test_f8_one_whole_review(self):
        """A diff holding a code line gets one whole round: a word under it does not read, and prose's 0 is no 0 for
        a loop that runs."""
        live = CFG / "live/wharf-runs/build-review-rounds"
        kept = live.read_text()
        try:
            live.write_text("*:docs=0,lt100=0,lt300=0,lt1000=0,ge1000=0\n")
            self.write("n.py", "n = 2\n" * 150)
            self.commit()
            r = self.br("cap")
            self.assertGreaterEqual(int(r.stdout.strip()), 1, r.stderr)
            self.assertIn("F8", r.stderr)
        finally:
            live.write_text(kept)
        self.git("checkout", "-qB", "claude/test/floors", "main")
        self.write("docs/note.md", "prose\n" * 20)
        self.commit()
        self.assertEqual(self.br("cap", "--phase", "finish", session="prose").stdout.strip(), "1")

    def test_f9_who_sets_a_dial(self):
        """`regatta limit set` and `preset` refuse an unattended caller, and write nothing."""
        before = sorted((p.relative_to(CFG), p.read_text()) for p in CFG.rglob("*") if p.is_file())
        env = dict(os.environ, REGATTA_UNATTENDED="dispatch")
        for args in (["set", "wharf-runs/build-review-rounds", "*:1", "--on", "host-a", "--why", "loosen"],
                     ["preset", "overhead", "lean", "--on", "host-a", "--why", "loosen"]):
            r = subprocess.run([str(CORE / "bin/regatta"), "limit", *args], capture_output=True, text=True, env=env)
            self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
            self.assertIn("refused", r.stdout + r.stderr)
        self.assertEqual(sorted((p.relative_to(CFG), p.read_text()) for p in CFG.rglob("*") if p.is_file()), before)

    def test_f10_main(self):
        """Main's protection keeps its required checks, and no dial names who may merge."""
        self.assertEqual(names_a_dial(["modules/wharf/libexec/pr", "modules/wharf/bin/ci-provider",
                                       ".github/main-protection.json"]), {})
        prot = ROOT / ".github/main-protection.json"   # private, as AGENTS.md (F1)
        if prot.is_file():
            prot = json.loads(prot.read_text())
            contexts = {c["context"] for c in prot["required_status_checks"]["checks"]}
            self.assertIn("check", contexts)
            self.assertTrue(any(re.search(r"check-linux$", c) for c in contexts), contexts)
            self.assertFalse(prot.get("allow_force_pushes"))


if __name__ == "__main__":
    try:
        unittest.main()
    finally:
        _TMP.cleanup()
