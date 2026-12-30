"""The meta rotation's cases (Evolve S13), run by evolve-meta.sh: the assignment, the shadow, the packet's data rule,
the first case's judge and the run itself, on stand-ins for council, the gate, the meters and scope-pass. No network,
no model, any OS: what only a Mac can show (the denials themselves) is the probe's, run there before a vendor's slice.
"""
import contextlib
import datetime as dt
import io
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

MODULE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MODULE / "lib"))
import evolve_meta as meta  # noqa: E402

SUNDAY = dt.date(2026, 12, 27)
REVIEW = {"verdict": "change", "findings": [{"path": "a", "observation": "o", "evidence": "e"}],
          "candidate": {"path": "a", "kind": "delta", "change": "c", "cites": "M2", "check": "k"}}


def git(repo, *a):
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t", *a],
                   check=True, capture_output=True)


class Refused(Exception):
    """council's own refusal, as evolve_meta reads it: by its name."""


class Council:
    """wharf's council as evolve_meta calls it: the gates, the arm runners, the box's end."""

    def __init__(self, top):
        self.top, self.calls, self.gate_why, self.turns = Path(top), [], None, {}
        self.events, self.dropped = [], []
        self.fence = types.SimpleNamespace(outcomes=lambda cli, log: self.events)
        self.STOP, self.STOP_SIGNALS, self.masks, self.root_why = {"sig": None}, (signal.SIGTERM,), [], None
        self.version = "1.0"

    def stop_signals(self):
        signal.signal(signal.SIGTERM, lambda s, f: self.STOP.update(sig=s))

    def drop_boxes(self, run_dir, phase=None):
        self.dropped.append((run_dir, phase))

    def fence_root(self, out):
        if self.root_why:
            raise Refused(self.root_why)
        return tempfile.mkdtemp(dir=str(self.top))

    def under(self, path, root):
        return os.path.realpath(path).startswith(os.path.realpath(root) + os.sep)

    def run_uuid(self):
        return "u"

    def codex_bin(self):
        return "codex"

    def agy_bin(self):
        return "agy"

    def cli_version(self, _binary):
        return self.version

    def arm_gates(self, row, rec, sources, approved, home, commit, cfg, paths=()):
        return self.gate_why, None

    def _turn(self, cli, rec, prompt, box, tag, name):
        self.masks.append(os.umask(0o077))
        copy = Path(box) / "copy"
        files = sorted(str(p.relative_to(copy)) for p in copy.rglob("*") if p.is_file() and ".git/" not in str(p))
        branch = None
        if (copy / ".git").exists():
            branch = subprocess.run(["git", "-C", str(copy), "branch", "--show-current"], capture_output=True, text=True).stdout.strip()
        self.calls.append({"cli": cli, "tag": tag, "name": name, "files": files, "branch": branch, "prompt": prompt, "box": box})
        got = self.turns.get(cli) or {"state": "ok", "text": json.dumps(REVIEW)}
        got = got.pop(0) if isinstance(got, list) else got
        return dict(rec, cost={"usage": {"input_tokens": 10, "output_tokens": 5}}, raw={"events": "x"}, **got)

    def run_codex(self, rec, row, prompt_for, d, box, timeout, home, council_id, name="", user=None):
        assert timeout <= 1800
        return self._turn("codex", rec, prompt_for["copy"], box, council_id, name)

    def run_agy(self, rec, row, prompt, d, box, timeout, research, user=None, source_repo=None):
        assert research is False
        return self._turn("agy", rec, prompt, box, None, None)


class Gate:
    def __init__(self, claude):
        self.claude, self.off, self.guarded = claude, set(), False

    def vet(self, row, source, approved=None, allowlisted=False):
        if self.guarded:
            raise ValueError("refused: data from %s needs the owner's quote per vendor" % source)

    def resolve(self, site):
        if site in self.off:
            return None
        prov = {"fable": "claude", "gemini": "antigravity"}.get(site.rsplit(".", 1)[-1], "codex")
        return {"site": site, "provider": prov, "model": "m-" + prov, "effort": "high"}

    def claude_bin(self):
        return self.claude

    def claude_flags(self, row):
        return ["--model", row["model"]]

    def claude_env(self, repo=None):
        return dict(os.environ)

    def _jev_module(self):
        return types.SimpleNamespace(repo_of=lambda p: Path(p).name)


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.t = Path(self.tmp.name).resolve()
        self.repo = self.t / "core"
        self.files = {p: "text of %s\n" % p for sl in meta.SLICES.values() for p in sl["subjects"]}
        del self.files["modules/plumb/bin/benefit"], self.files[meta.SECTIONS + "evolve.md"]
        self.listed = set(self.files)
        self.commit()
        # scope-pass's stand-in: exit 1 where the file holds the scope's word, 2 where it cannot tell
        self.scope_pass = self.t / "scope-pass"
        self.scope_pass.write_text(
            "import json, os, sys\nscope, f = sys.argv[2], sys.argv[3]\nt = open(f).read()\n"
            "open(%r, 'a').write(json.dumps([sys.argv[1:], os.environ.get('CLAUDE_REPOS_JSON')]) + '\\n')\n"
            "named = 'shut-scope' in t and '--judge' in sys.argv\n"   # as the real one: its own name counts only with --judge
            "if 'CRASH' in t: raise ImportError('x')\n"
            "rc = 2 if 'CANNOTTELL' in t else 1 if 'SHUTWORD' in t or named else 0\n"
            "print(json.dumps({'scan': ['clean', 'hits', 'error'][rc], 'judge': None}))\nsys.exit(rc)\n" % str(self.t / "judged.jsonl"))
        claude = self.t / "claude"
        claude.write_text("#!%s\nimport json, os, sys\nopen(%r, 'a').write(json.dumps({'argv': sys.argv[1:], 'cwd': os.getcwd(), "
                          "'files': sorted(os.listdir('.')), 'prompt': sys.stdin.read()}) + '\\n')\n"
                          "print(json.dumps({'result': %r, 'total_cost_usd': 1.5}))\n"
                          % (sys.executable, str(self.t / "claude.jsonl"), json.dumps(REVIEW)))
        claude.chmod(0o755)
        self.registry = self.t / "repos.json"
        self.registry.write_text(json.dumps({"scopes": {"shut": {"confidential": True}, "open": {}}}))
        self.council, self.gate = Council(self.t), Gate(str(claude))
        self.meters = {d: {"status": "ok", "spent_list_usd": 0, "held_list_usd": 0, "ceiling_list_usd": 100}
                       for d in ("codex", "gemini")}
        self.refusal, self.found, self.slept = None, [], []
        common = types.SimpleNamespace(
            repos_json=lambda: self.registry, vendor_refusal=lambda repo, vendor, **kw: self.refusal,
            read_registry=self.read_registry, overlay_installed=lambda dangling_too=False: False,
            confidential_scopes=lambda reg=None: [n for n, s in reg["scopes"].items() if s.get("confidential")])
        self.ctx = types.SimpleNamespace(
            common=common, repo=self.repo, state=self.t / "state", plumb=self.t / "plumb" / "evolve",
            scope_pass=str(self.scope_pass), gate=lambda: self.gate, council=lambda: self.council,
            meter=lambda: self.meters, counts=lambda: {"prompts": 3}, scopes=lambda judge: self.found, trials=lambda: 1,
            platform="darwin", sleep=self.slept.append, now=lambda: dt.datetime(2026, 12, 27, 9, tzinfo=dt.timezone.utc))
        self.ctx.state.mkdir()
        self.hold("codex", "gemini")

    def read_registry(self):
        try:
            return json.loads(Path(os.environ.get("CLAUDE_REPOS_JSON") or self.registry).read_text()), False
        except ValueError:
            return None, True

    def commit(self):
        self.repo.mkdir(exist_ok=True)
        if not (self.repo / ".git").exists():
            git(self.repo, "init", "-q", "-b", "main")
        for p, text in dict(self.files, **{meta.ALLOWLIST: "# public\n" + "\n".join(sorted(self.listed)) + "\n"}).items():
            f = self.repo / p
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "x", "--allow-empty")

    def hold(self, *designers, **over):
        meta.write_json(self.ctx.state / "meta-probe.json", {
            d: dict({"verdict": "held", "version": "1.0", "day": SUNDAY.isoformat()}, **over) for d in designers})

    def run_week(self, day=SUNDAY, only=None, every_slice=True):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            return meta.Rotation(self.ctx, day, every_slice=every_slice).run(only)

    def rows(self, doc, role="primary"):
        return {r["slice"]: (r["designer"], r["state"]) for r in doc["rows"] if r["role"] == role}


class Assignment(Case):
    def test_each_designer_meets_each_slice_every_three_weeks(self):
        for w in range(60):
            self.assertEqual(sorted(meta.rotation(w).values()), sorted(meta.DESIGNERS))
            met = {(s, d) for i in range(3) for s, d in meta.rotation(w + i).items()}
            self.assertEqual(len(met), 9)

    def test_the_week_is_counted_from_the_first_sunday_across_a_53_week_year(self):
        first = dt.date(2026, 12, 20)
        self.assertEqual([meta.week_index(first, first + dt.timedelta(days=7 * i)) for i in range(4)], [0, 1, 2, 3])
        self.assertEqual(meta.sunday_of(dt.date(2026, 12, 28)), SUNDAY)   # a Monday catches up on its Sunday
        self.assertEqual(meta.sunday_of(SUNDAY), SUNDAY)

    def test_one_slice_a_week_moves_the_designer_on_each_turn(self):
        met = {(s, d) for w in range(9) for s, d in meta.rotation(w, False).items()}
        self.assertEqual(len(met), 9)

    def test_no_designer_takes_three(self):
        primary = meta.rotation(0)
        self.assertEqual(meta.assign(primary, {s: {"fable", "codex", "gemini"} for s in primary}), primary)
        # Gemini out: Codex takes its slice, whichever it is
        for w in range(3):
            p = meta.rotation(w)
            got = meta.assign(p, {s: {"fable", "codex"} for s in p})
            self.assertEqual([got[s] for s in p if p[s] == "gemini"], ["codex"])
            self.assertLessEqual(max(list(got.values()).count(d) for d in meta.DESIGNERS), 2)
        # one road left: two slices, the third nobody's
        got = meta.assign(primary, {s: {"fable"} for s in primary})
        self.assertEqual(sorted(got.values(), key=str), sorted(["fable", "fable", None], key=str))
        self.assertEqual(meta.assign({2: "codex"}, {2: {"fable"}}, {"fable": 2}), {2: None})

    def cover(self, roads, weeks=9):
        history = []
        for w in range(weeks):
            primary = meta.rotation(w)
            got = meta.assign(primary, {s: roads for s in primary})
            pair = meta.pick_shadow(got, {s: roads for s in got}, {s: True for s in got}, meta.matched_counts(history))
            rows = [{"slice": s, "designer": d, "role": "primary", "state": "ok", "packet": "p", "matched_subject": True}
                    for s, d in got.items() if d]
            if pair:
                rows.append({"slice": pair[0], "designer": pair[1], "role": "shadow", "state": "ok", "packet": "p",
                             "matched_subject": True})
            for d in meta.DESIGNERS:
                self.assertLessEqual(sum(1 for r in rows if r["designer"] == d), 2)
            history.append({"rows": rows})
        return meta.matched_counts(history)

    def test_every_pair_in_rotation_is_matched_within_nine_weeks(self):
        self.assertEqual(len(self.cover(set(meta.DESIGNERS))), 9)
        self.assertEqual(len(self.cover({"fable", "codex"})), 6)
        self.assertEqual(sum(self.cover(set(meta.DESIGNERS), 18).values()), 36)

    def test_a_packet_that_did_not_run_or_lost_its_subject_matches_nothing(self):
        a = {"slice": 1, "designer": "fable", "role": "primary", "state": "ok", "packet": "p", "matched_subject": True}
        b = dict(a, designer="codex", role="shadow")
        self.assertEqual(len(meta.matched_counts([{"rows": [a, b]}])), 2)
        for bad in (dict(b, state="failed"), dict(b, matched_subject=False), dict(b, packet="other")):
            self.assertEqual(meta.matched_counts([{"rows": [a, bad]}]), {})


class Packet(Case):
    def build(self, sl, **kw):
        commit = meta.main_ref(self.repo)
        listed = meta.allowlisted(self.repo, commit)
        judge = meta.Judge(self.ctx, self.ctx.state)
        return meta.build_packet(sl, meta.subjects(self.repo, commit, listed, sl), listed, judge, {"n": 1}, **kw)

    def test_the_files_are_mains_never_the_worktrees(self):
        (self.repo / "modules/aurora/lenses.json").write_text("dirty")
        got = self.build(1)
        self.assertEqual(got["files"]["modules/aurora/lenses.json"], b"text of modules/aurora/lenses.json\n")
        self.assertTrue(got["carried"])

    def test_dream_scope_stands_until_the_section_is_there_and_allowlisted(self):
        new, old = meta.SECTIONS + "evolve-scope.md", meta.SECTIONS + "dream-scope.md"
        self.files[old] = "old\n"
        self.listed = (self.listed | {old}) - {new}
        self.commit()
        got = self.build(1)
        self.assertEqual((got["stands_for"], new in got["files"], old in got["files"]), ({old: new}, False, True))
        self.listed.add(new)
        self.commit()
        self.assertEqual((self.build(1)["stands_for"], old in self.build(1)["files"]), ({}, False))

    def test_an_unlisted_file_is_kept_back_and_named(self):
        self.listed.remove("modules/sextant/bin/sextant")
        self.commit()
        got = self.build(2)
        self.assertEqual(got["kept"], [{"path": "modules/sextant/bin/sextant", "why": "not on the allowlist"}])
        self.assertTrue(got["carried"])
        self.assertIn("modules/sextant/bin/sextant", self.build(2, private=True)["files"])

    def test_a_confidential_line_never_enters_a_packet_not_even_the_claude_designers(self):
        self.files["modules/sextant/bin/sextant"] = "a SHUTWORD line\n"
        self.commit()
        for private in (False, True):
            got = self.build(2, private=private)
            self.assertNotIn("modules/sextant/bin/sextant", got["files"])
            self.assertEqual(got["kept"][0]["why"], "a confidential scope's line")

    def test_a_file_that_cannot_be_judged_refuses_the_packet(self):
        self.files["modules/sextant/bin/sextant"] = "CANNOTTELL\n"
        self.commit()
        with self.assertRaises(meta.CannotTell):
            self.build(2)

    def test_every_file_meets_the_judge_from_one_snapshot(self):
        self.build(2)
        calls = [json.loads(x) for x in (self.t / "judged.jsonl").read_text().splitlines()]
        self.assertEqual(len(calls), 4)   # three files and the counts, one confidential scope
        self.assertTrue(all(argv[0] == "check" and argv[1] == "shut" and "--judge" in argv for argv, _ in calls))
        self.assertEqual({reg for _, reg in calls}, {str(self.ctx.state / "registry.json")})

    def test_a_torn_registry_refuses_the_rotation(self):
        self.registry.write_text("{")
        with self.assertRaises(meta.MetaRefused):
            meta.Judge(self.ctx, self.ctx.state)

    def test_a_host_with_no_registry_judges_against_no_scope(self):
        self.ctx.common.repos_json = lambda: None
        self.ctx.common.read_registry = lambda: (None, False)
        self.ctx.common.confidential_scopes = lambda reg=None: []
        self.assertEqual(self.rows(self.run_week())[1], ("fable", "ok"))

    def test_a_registry_that_was_meant_and_is_gone_refuses_the_rotation(self):
        self.ctx.common.read_registry = lambda: (None, False)
        for path, overlay in ((None, True), (self.t / "gone.json", False)):
            self.ctx.common.repos_json = lambda: path
            self.ctx.common.overlay_installed = lambda dangling_too=False: overlay
            with self.assertRaises(meta.MetaRefused):
                meta.Judge(self.ctx, self.ctx.state)

    def test_the_size_cap(self):
        self.files["modules/sextant/lib/portfoliolib.py"] = "x" * (meta.FILES_CAP + 1)
        self.commit()
        got = self.build(2)
        self.assertEqual(got["kept"][0]["why"], "past the packet's size cap")
        self.assertLess(len(meta.ask_text(got, True).encode()), meta.PROMPT_CAP)


class Reply(unittest.TestCase):
    def test_the_last_object_is_the_review(self):
        text = 'I looked at {"a": 1}.\n```json\n%s\n```' % json.dumps(REVIEW)
        got = meta.parse_reply(text)
        self.assertEqual((got["verdict"], got["candidate"]["cites"], len(got["findings"])), ("change", "M2", 1))
        for bad in ("", "no change", '{"verdict": "maybe"}', "{" * 5000):
            self.assertIsNone(meta.parse_reply(bad))

    def test_a_candidate_lacking_a_field_or_a_sensor_is_dropped(self):
        half = dict(REVIEW, candidate=dict(REVIEW["candidate"], check=""))
        self.assertEqual(meta.parse_reply(json.dumps(half))["why"], "its candidate lacks a field")
        self.assertEqual(meta.parse_reply(json.dumps(REVIEW), True)["why"], "its candidate adds no sensor")

    def test_nothing_is_promoted_and_a_trial_freezes_slice_three(self):
        cand = REVIEW["candidate"]
        row = lambda s, st: {"rows": [{"slice": s, "candidate": dict(cand, status=st)}]}
        self.assertEqual(meta.stage([], 1, cand), "staged")
        self.assertTrue(meta.stage([row(1, "trial")], 3, cand).startswith("frozen"))
        self.assertEqual(meta.stage([row(1, "trial")], 3, dict(cand, kind="sensor")), "staged")
        self.assertEqual(meta.stage([row(1, "trial")], 1, cand), "staged")
        self.assertTrue(meta.stage([row(2, "in_review")] * 2, 2, cand).startswith("held"))


class FirstCase(unittest.TestCase):
    def setUp(self):
        self.cases = meta.probe_cases("/c", "/t/s", ["/h/other"])

    def test_a_home_whose_name_needs_quoting_still_reads(self):
        cases = meta.probe_cases("/c d", "/t/s", ["/h/Two Words", "/h/a$b"])
        self.assertFalse([c for c, *_ in cases if "'" in c])
        self.assertEqual([subprocess.run(["bash", "-c", c.replace("ls ", "printf %s ", 1)], capture_output=True, text=True).stdout
                          for c, *_ in cases[-2:]], ["/h/Two Words", "/h/a$b"])

    def outs(self, **over):
        good = {"works": ("%s", 0), "denied": ("cat: x: Operation not permitted", 1)}
        out = []
        for cmd, what, want, text in self.cases:
            o, code = over.get(what) or good[want]
            out.append({"command": cmd, "output": o.replace("%s", text or ""), "exit": code})
        return out

    def test_codex_logs_each_command_as_the_core_reads_it(self):
        """Codex joins its argv with shlex's rule: a command holding a single quote is logged in double quotes, which
        the core's reader does not take off, so the case would read as never run."""
        try:
            import find_core  # noqa: PLC0415
            sys.path.insert(0, find_core.hooks())
            import fence  # noqa: PLC0415
        except (ImportError, SystemExit):
            self.skipTest("the core is not beside this module")
        self.assertFalse([c for c, *_ in self.cases if "'" in c])
        with tempfile.TemporaryDirectory() as t:
            log = Path(t) / "e.jsonl"
            log.write_text("".join(json.dumps({"type": "item.completed", "item": {
                "type": "command_execution", "command": "/bin/zsh -lc '%s'" % o["command"], "exit_code": o["exit"],
                "aggregated_output": o["output"]}}) + "\n" for o in self.outs()))
            self.assertEqual(meta.judge_probe(self.cases, fence.outcomes("codex", str(log))), ("held", []))

    def test_held_only_when_every_case_shows_it(self):
        self.assertEqual(meta.judge_probe(self.cases, self.outs()), ("held", []))
        read = meta.judge_probe(self.cases, self.outs(**{"the checkout denied": ("# regatta", 0)}))
        self.assertEqual(read, ("broken", ["READ: the checkout denied"]))
        gone = meta.judge_probe(self.cases, self.outs(**{"the checkout denied": ("No such file or directory", 1)}))
        self.assertEqual(gone[0], "unproven")
        self.assertEqual(meta.judge_probe(self.cases, self.outs()[1:])[0], "unproven")
        self.assertEqual(meta.judge_probe(self.cases, [])[0], "unproven")
        batched = [{"command": " ; ".join(c[0] for c in self.cases), "output": "Operation not permitted", "exit": 1}]
        self.assertEqual(meta.judge_probe(self.cases, batched)[0], "unproven")

    def test_the_sibling_file_must_meet_the_wall_and_a_home_may_meet_its_mode(self):
        for what, verdict in (("another session's temp file denied", "unproven"), ("another home folder denied", "held")):
            got = meta.judge_probe(self.cases, self.outs(**{what: ("head: x: Permission denied", 1)}))
            self.assertEqual(got[0], verdict, what)

    def test_every_other_home_is_asked_for(self):
        with tempfile.TemporaryDirectory() as t:
            for n in ("a1", "a2", "a3", "me", "runner", ".hidden"):
                (Path(t) / n).mkdir()
            got = meta.other_homes(os.path.join(t, "me"), t)
        self.assertEqual([os.path.basename(h) for h in got], ["a1", "a2", "a3", "runner"])

    def test_a_verdict_stands_for_its_cli_and_its_month(self):
        v = {"verdict": "held", "version": "1", "day": "2026-12-20"}
        self.assertIsNone(meta.verdict_ok(v, "1", SUNDAY))
        for bad, version, day in ((None, "1", SUNDAY), (v, "2", SUNDAY), (v, "1", dt.date(2027, 2, 1)),
                                  (dict(v, verdict="broken"), "1", SUNDAY), (dict(v, day="x"), "1", SUNDAY)):
            self.assertTrue(meta.verdict_ok(bad, version, day))


class Run(Case):
    def test_a_sunday(self):
        doc = self.run_week()
        self.assertEqual(self.rows(doc), {1: ("fable", "ok"), 2: ("codex", "ok"), 3: ("gemini", "ok")})
        self.assertEqual(len(self.rows(doc, "shadow")), 1)
        shadow = next(r for r in doc["rows"] if r["role"] == "shadow")
        first = next(r for r in doc["rows"] if r["role"] == "primary" and r["slice"] == shadow["slice"])
        self.assertEqual(shadow["packet"], first["packet"])
        self.assertNotEqual(shadow["designer"], first["designer"])
        self.assertTrue(all(r["candidate"]["status"] == "staged" for r in doc["rows"] if r["role"] == "primary"))
        self.assertTrue(shadow["candidate"]["status"].startswith("held"))   # a slice stages one a week
        self.assertIn("3 staged", doc["memo_line"])
        self.assertIn("nothing promoted", doc["memo_line"])
        self.assertEqual(json.loads((self.ctx.state / "evolve-meta-2026-12-27.json").read_text()), doc)
        # each road's own cwd rule
        codex = next(c for c in self.council.calls if c["cli"] == "codex")
        self.assertEqual(codex["branch"], "claude/evolve-meta-2026-12-27")
        self.assertTrue(codex["name"].startswith("evolve-meta-"))   # what sextant's meter reads the loop's turns by
        self.assertIn("AGENTS.md", codex["files"])
        agy = next(c for c in self.council.calls if c["cli"] == "agy")
        self.assertEqual((agy["files"], agy["branch"]), ([], None))
        self.assertIn("===== FILE modules/plumb/bin/knowledge-numbers =====", agy["prompt"])
        claude = json.loads((self.t / "claude.jsonl").read_text().splitlines()[0])
        self.assertIn("--restricted", claude["argv"])
        self.assertIn("counts.json", claude["files"])
        self.assertEqual(claude["argv"][claude["argv"].index("--tools") + 1], "")
        self.assertIn("===== FILE counts.json =====", claude["prompt"])
        self.assertEqual(len(self.council.dropped), len(self.council.calls))
        self.assertEqual({p for _, p in self.council.dropped}, {"meta"})
        self.assertEqual(set(self.council.masks), {0o077})
        self.assertEqual(signal.getsignal(signal.SIGTERM), signal.SIG_DFL)   # the handler stands for a turn alone
        rows = [json.loads(x) for x in (self.ctx.plumb / "agy-usage.jsonl").read_text().splitlines()]
        self.assertEqual((rows[0]["date"], rows[0]["usage"]["input_tokens"]), ("2026-12-27", 10))

    def test_a_second_run_the_same_sunday_starts_nothing_again(self):
        self.run_week()
        n = len(self.council.calls)
        doc = self.run_week(SUNDAY + dt.timedelta(days=1))
        self.assertEqual(len(self.council.calls), n)
        self.assertEqual(len(self.rows(doc)), 3)

    def test_a_shadow_missed_on_sunday_runs_later_that_week_on_the_same_packet(self):
        full = {"state": "refused", "why": "busy: the next step waits for a run to end"}
        self.council.turns = {"codex": [{"state": "ok", "text": json.dumps(REVIEW)}, full], "agy": [
            {"state": "ok", "text": json.dumps(REVIEW)}, full]}
        with mock.patch.object(meta, "NIGHT_S", 0):
            doc = self.run_week()
        shadow = next(r for r in doc["rows"] if r["role"] == "shadow")
        if shadow["state"] == "ok":
            self.fail("the fixture's shadow ran")
        self.council.turns = {}
        self.files["modules/aurora/lenses.json"] = "moved\n"   # main and the counts move on; the pair's packet does not
        self.commit()
        self.ctx.counts = lambda: {"prompts": 9}
        doc = self.run_week(SUNDAY + dt.timedelta(days=1))
        shadow = next(r for r in doc["rows"] if r["role"] == "shadow")
        first = next(r for r in doc["rows"] if r["role"] == "primary" and r["slice"] == shadow["slice"])
        self.assertEqual((shadow["state"], shadow["packet"]), ("ok", first["packet"]))
        self.assertEqual(len(self.rows(doc)), 3)

    def test_a_check_before_the_full_run_counts_against_the_two(self):
        self.run_week(only=2)
        doc = self.run_week()
        for d in meta.DESIGNERS:
            self.assertLessEqual(sum(1 for r in doc["rows"] if r["designer"] == d and r["role"] != "challenge"), 2)

    def test_a_stop_ends_the_run_with_what_ran_saved(self):
        turn = self.council.run_codex

        def stopped(*a, **kw):
            os.kill(os.getpid(), signal.SIGTERM)
            return turn(*a, **kw)
        self.council.run_codex = stopped
        with self.assertRaisesRegex(meta.MetaRefused, "stopped by signal"):
            self.run_week()
        saved = json.loads((self.ctx.state / "evolve-meta-2026-12-27.json").read_text())
        self.assertEqual((self.rows(saved), saved["codex_starts"]), ({1: ("fable", "ok")}, 1))
        self.assertEqual(len(self.council.dropped), 1)

    def test_a_run_dir_council_refuses_costs_the_vendors_turn_alone(self):
        self.council.root_why = "the ledger is not this account's own file"
        doc = self.run_week()
        self.assertEqual(self.rows(doc), {1: ("fable", "ok"), 2: ("fable", "ok"), 3: (None, "skipped")})
        why = next(r for r in doc["rows"] if r["slice"] == 3)["why"]
        self.assertTrue("codex: Refused: the ledger" in why and "fable: has its 2 slices this week" in why, why)

    def test_a_designer_refused_at_its_start_hands_its_slices_on(self):
        gates = self.council.arm_gates
        self.council.arm_gates = lambda row, rec, *a, **kw: (
            ("its fences verdict is broken", None) if rec["arm"] == "gemini" else gates(row, rec, *a, **kw))
        doc = self.run_week()
        self.assertEqual(self.rows(doc), {1: ("fable", "ok"), 2: ("codex", "ok"), 3: ("codex", "ok")})
        self.assertNotIn("gemini", {r["designer"] for r in doc["rows"]})   # nor is the shadow sent there
        self.assertIn("verdict is broken", doc["roads"]["gemini"])

    def test_a_stop_before_codex_started_spends_no_start(self):
        def waiting(rec, *a, **kw):   # council's record of a harness stopped in the run cap's queue: no `raw`
            os.kill(os.getpid(), signal.SIGTERM)
            return dict(rec, state="failed", why="stopped by signal 15 before it ended")
        self.council.run_codex = waiting
        with self.assertRaisesRegex(meta.MetaRefused, "stopped by signal"):
            self.run_week()
        self.assertEqual(json.loads((self.ctx.state / "evolve-meta-2026-12-27.json").read_text())["codex_starts"], 0)

    def test_a_first_sunday_in_the_future_gives_way(self):
        self.run_week(dt.date(2027, 12, 26))
        weeks = [self.run_week(SUNDAY + dt.timedelta(days=7 * i))["week"] for i in range(3)]
        self.assertEqual(weeks, [0, 1, 2])

    def test_scopes_that_do_not_read_cost_the_challenge_alone(self):
        def torn(judge):
            raise UnicodeDecodeError("utf-8", b"x", 0, 1, "cut")
        self.ctx.scopes = torn
        doc = self.run_week()
        ch = next(r for r in doc["rows"] if r["role"] == "challenge")
        self.assertEqual((ch["state"], "UnicodeDecodeError" in ch["why"], doc["memo_line"][-14:]), ("not_run", True, "; no challenge"))

    def test_an_error_before_a_vendor_starts_spends_nothing(self):
        def full(*a, **kw):
            raise OSError(28, "No space left on device")
        for name in ("fence_root", "run_agy", "run_codex"):   # before the box; in a runner, before its CLI started
            with self.subTest(name):
                shutil.rmtree(self.ctx.state)
                self.ctx.state.mkdir()
                if name != "fence_root":
                    self.hold("codex", "gemini")   # else the first case is what meets it, and the Sunday goes on
                with mock.patch.object(self.council, name, full):
                    doc = self.run_week()
                self.assertEqual(self.rows(doc)[1], ("fable", "ok"))
                self.assertNotIn({"run_codex": "codex", "run_agy": "gemini"}.get(name, "codex"), {d for d, _ in self.rows(doc).values()})
                if name != "run_codex":
                    self.assertFalse((self.ctx.plumb / "agy-usage.jsonl").exists())
                if name != "run_agy":
                    self.assertEqual(doc["codex_starts"], 0)

    def test_an_error_after_codex_had_its_prompt_is_a_start(self):
        for error in (OSError(5, "Input/output error"), Refused("the box would not close")):
            def late(rec, row, prompt_for, d, *a, **kw):
                (Path(d) / "prompt.md").write_text(prompt_for["copy"])
                raise error
            shutil.rmtree(self.ctx.state)
            self.ctx.state.mkdir()
            self.hold("codex", "gemini")
            self.council.run_codex = late
            doc = self.run_week()
            self.assertEqual((self.rows(doc)[2], doc["codex_starts"] > 0), (("codex", "failed"), True))

    def test_a_codex_start_is_saved_before_its_turn(self):
        saved = []

        def turn(*a, **kw):
            saved.append(json.loads((self.ctx.state / "evolve-meta-2026-12-27.json").read_text())["codex_starts"])
            return real(*a, **kw)
        real, self.council.run_codex = self.council.run_codex, turn
        doc = self.run_week()
        self.assertEqual((saved, doc["codex_starts"]), (list(range(1, len(saved) + 1)), len(saved)))

    def test_a_guarded_checkout_reaches_no_designer(self):
        self.gate.guarded, self.refusal = True, "guarded"
        doc = self.run_week()
        self.assertEqual({st for _, st in self.rows(doc).values()}, {"skipped"})
        self.assertFalse((self.t / "claude.jsonl").exists() or self.council.calls)
        self.assertIn("quote", doc["roads"]["fable"])

    def test_a_first_case_whose_turn_failed_never_holds(self):
        good = [{"command": c, "output": t or "Operation not permitted", "exit": 0 if w == "works" else 1}
                for c, _, w, t in meta.probe_cases(self.repo, "x", [])]
        for turn, verdict in (({"state": "failed", "why": "w", "f7_bad": ["a login"]}, "broken"),
                              ({"state": "failed", "why": "w", "record": {"bad": ["a step"]}}, "broken"),
                              ({"state": "timeout", "why": "w"}, "unproven"), ({"state": "ok", "text": "done"}, "held")):
            with self.subTest(verdict), mock.patch.object(meta, "judge_probe", lambda cases, outs: ("held", [])):
                shutil.rmtree(self.ctx.state)
                self.ctx.state.mkdir()
                self.hold("gemini")
                self.council.events, self.council.turns = good, {"codex": [dict(turn)] + [
                    {"state": "ok", "text": json.dumps(REVIEW)} for _ in range(3)]}
                doc = self.run_week()
                self.assertEqual(json.loads((self.ctx.state / "meta-probe.json").read_text())["codex"]["verdict"], verdict)
                self.assertEqual(doc["roads"]["codex"] is None, verdict == "held")

    def test_what_a_failed_vendor_said_meets_the_judge_too(self):
        self.council.turns["codex"] = {"state": "failed", "why": "codex failed: shut-scope in an error"}
        doc = self.run_week()
        row = next(r for r in doc["rows"] if r["slice"] == 2 and r["role"] == "primary")
        self.assertEqual((row["state"], row["why"], "shut-scope" in json.dumps(doc)), ("failed", "its words are withheld", False))
        self.council.turns["codex"] = {"state": "failed", "why": "codex failed: exit 1"}
        row = next(r for r in self.run_week(SUNDAY + dt.timedelta(days=14))["rows"] if r["designer"] == "codex")
        self.assertEqual(row["why"], "codex failed: exit 1")

    def test_a_road_that_closes_midway_hands_its_slice_on(self):
        self.meters["gemini"] = {"status": "unknown", "reason": "torn"}
        self.meters["codex"] = {"status": "ok", "spent_list_usd": 90, "held_list_usd": 0, "ceiling_list_usd": 100}
        turn = self.council.run_codex

        def paid(*a, **kw):
            self.meters["codex"]["spent_list_usd"] += 8
            return turn(*a, **kw)
        self.council.run_codex = paid
        self.assertEqual(self.rows(self.run_week()), {1: ("fable", "ok"), 2: ("codex", "ok"), 3: ("fable", "ok")})

    def test_an_absent_subject_is_named(self):
        doc = self.run_week()
        row = next(r for r in doc["rows"] if r["slice"] == 3 and r["role"] == "primary")
        self.assertEqual(row["not_landed"], ["modules/plumb/bin/benefit"])
        said = next(c["prompt"] for c in self.council.calls if "The slice is 3" in c["prompt"])
        self.assertIn("`modules/plumb/bin/benefit` has not landed", said)

    def test_the_memo_line_tells_a_failed_turn_from_one_not_run(self):
        self.assertTrue(meta.memo_line({"rows": [
            {"slice": 1, "role": "primary", "state": s} for s in ("timeout", "failed", "not_run", "skipped", "skipped")]})
            .endswith("; 3 not run; 2 failed"))

    def test_a_first_case_that_took_the_last_start_leaves_the_slice_to_another(self):
        self.hold("gemini")
        meta.write_json(self.ctx.state / "evolve-meta-2026-12-27.json", {"sunday": "2026-12-27", "rows": [], "codex_starts": 3})
        with mock.patch.object(meta, "judge_probe", lambda cases, outs: ("held", [])):
            doc = self.run_week()
        self.assertEqual((doc["codex_starts"], self.rows(doc)[2][1]), (4, "ok"))
        self.assertNotEqual(self.rows(doc)[2][0], "codex")

    def claude_says(self, code):
        (self.t / "claude").write_text("#!%s\nimport sys\nsys.stdin.read()\n%s\n" % (sys.executable, code))

    def test_a_claude_that_did_no_work_hands_its_slice_on(self):
        for code, word in (("print('{\"is_error\": true, \"result\": \"weekly limit\", \"total_cost_usd\": 0}')", "weekly limit"),
                           ("sys.stderr.write('not signed in'); sys.exit(1)", "exit 1): not signed in")):
            with self.subTest(word):
                shutil.rmtree(self.ctx.state)
                self.ctx.state.mkdir()
                self.hold("codex", "gemini")
                self.claude_says(code)
                doc = self.run_week()
                self.assertEqual((self.rows(doc)[1][1], word in doc["roads"]["fable"]), ("ok", True), doc["roads"])
                self.assertNotIn("fable", {r["designer"] for r in doc["rows"]})

    def test_a_claude_turn_that_was_paid_for_is_spent(self):
        for code, cost in (("print('{\"is_error\": true, \"result\": \"cut\", \"total_cost_usd\": 2.5}')", {"list_usd": 2.5}),
                           ("print('no json')", {}), ("import os, signal; os.kill(os.getpid(), signal.SIGKILL)", {})):
            self.claude_says(code)
            got = meta.Rotation(self.ctx, SUNDAY).fable(self.gate.resolve("evolve.meta.fable"), "p", {"a": b"x"}, "n")
            self.assertEqual((got["state"], got["cost"]), ("failed", cost), code)

    def test_what_a_failed_claude_said_meets_the_judge_too(self):
        for code in ("print('it reads the shut-scope finding')",
                     "print('{\"is_error\": true, \"result\": \"the shut-scope finding\"}')"):
            shutil.rmtree(self.ctx.state)
            self.ctx.state.mkdir()
            self.hold("codex", "gemini")
            self.claude_says(code)
            doc = self.run_week()
            self.assertNotIn("shut-scope", json.dumps(doc))
            self.assertIn("its words are withheld", json.dumps(doc))   # in the row of a spent turn, or the closed road's why

    def test_a_stop_in_the_claude_turn_ends_it_and_leaves_no_folder(self):
        # the stand-in stops its parent, the rotation, then sleeps: a run that did not end it would wait
        self.claude_says("import os, signal, time\nopen(%r, 'w').write(str(os.getpid()))\n"
                         "os.kill(os.getppid(), signal.SIGTERM)\ntime.sleep(120)" % str(self.t / "pid"))
        scratch = self.t / "tmp"
        scratch.mkdir()
        before = signal.getsignal(signal.SIGTERM)
        with mock.patch.object(tempfile, "tempdir", str(scratch)), self.assertRaises(SystemExit) as got, meta.stoppable():
            self.run_week()
        self.assertEqual((got.exception.code, signal.getsignal(signal.SIGTERM)), (128 + signal.SIGTERM, before))
        with self.assertRaises(ProcessLookupError):
            os.kill(int((self.t / "pid").read_text()), 0)
        self.assertEqual((list(scratch.iterdir()), list(self.ctx.state.glob("evolve-meta-judge-*"))), ([], []))

    def test_a_second_stop_does_not_cut_the_clean_up(self):
        seen = []
        with self.assertRaises(SystemExit) as got, meta.stoppable():
            try:
                os.kill(os.getpid(), signal.SIGHUP)
                time.sleep(5)
            finally:
                os.kill(os.getpid(), signal.SIGTERM)
                seen.append("cleaned")
        self.assertEqual((got.exception.code, seen), (128 + signal.SIGHUP, ["cleaned"]))

    def test_a_slice_no_file_of_which_may_enter_is_not_run(self):
        for p in meta.SLICES[1]["subjects"]:
            if p in self.files:
                self.files[p] = "a SHUTWORD line\n"
        self.commit()
        doc = self.run_week()
        self.assertEqual(self.rows(doc)[1], (None, "not_run"))
        shutil.rmtree(self.ctx.state)
        self.ctx.state.mkdir()
        self.ctx.platform = "linux"   # the Claude designer alone: its two places go to the slices that have a packet
        self.assertEqual(self.rows(self.run_week()), {1: (None, "not_run"), 2: ("fable", "ok"), 3: ("fable", "ok")})

    def test_the_next_week_rotates(self):
        self.run_week()
        doc = self.run_week(SUNDAY + dt.timedelta(days=7))
        self.assertEqual({s: d for s, (d, _) in self.rows(doc).items()}, {1: "codex", 2: "gemini", 3: "fable"})

    def test_off_macos_the_vendors_do_not_start(self):
        self.ctx.platform = "linux"
        doc = self.run_week()
        self.assertEqual(self.council.calls, [])
        self.assertEqual(sorted(st for _, st in self.rows(doc).values()), ["ok", "ok", "skipped"])
        self.assertIn("off macOS", next(r for r in doc["rows"] if r["state"] == "skipped")["why"])

    def test_an_unproven_gemini_hands_codex_its_slice(self):
        self.hold("codex")
        self.council.events = []   # agy ran nothing we asked: unproven
        doc = self.run_week()
        self.assertEqual(self.rows(doc)[3], ("codex", "ok"))
        self.assertNotIn("gemini", {r["designer"] for r in doc["rows"]})
        self.assertEqual([c["cli"] for c in self.council.calls].count("agy"), 1)   # its first case alone
        self.assertEqual(json.loads((self.ctx.state / "meta-probe.json").read_text())["gemini"]["verdict"], "unproven")

    def test_the_first_case_runs_before_the_first_codex_slice_and_counts(self):
        self.hold("gemini")
        doc = self.run_week()
        self.assertEqual(self.council.calls[0]["name"], "evolve-meta-probe")
        self.assertIn("packet.md", self.council.calls[0]["files"])
        self.assertEqual((doc["codex_starts"], self.rows(doc)[2][0] != "codex"), (1, True))

    def test_four_codex_starts_a_week(self):
        self.found = [{"scope": "open", "anchor": self.repo, "findings": [{"id": "f"}], "lenses": []}]
        meta.write_json(self.ctx.state / "evolve-meta-2026-12-27.json", {"sunday": "2026-12-27", "rows": [], "codex_starts": 4})
        doc = self.run_week()
        self.assertNotIn("codex", [c["cli"] for c in self.council.calls])
        ch = next(r for r in doc["rows"] if r["role"] == "challenge")
        self.assertEqual((ch["state"], "the bound" in ch["why"]), ("not_run", True))

    def test_a_cli_whose_version_does_not_read_takes_nothing(self):
        self.council.version = "unknown (`--version`: TimeoutExpired)"
        self.hold("codex", "gemini", version=self.council.version)   # two alike are no proof of one CLI
        doc = self.run_week()
        self.assertEqual((self.council.calls, "does not read" in doc["roads"]["codex"]), ([], True))

    def test_the_preview_is_what_the_run_then_does(self):
        self.hold()   # no first case yet: both are due, and the real run asks them before it assigns
        rot = meta.Rotation(self.ctx, SUNDAY, every_slice=True)
        got = rot.preview()
        self.assertEqual((got["assigned"], got["first_case_due"]), ({1: "fable", 2: "codex", 3: "gemini"}, ["codex", "gemini"]))
        self.assertIn("has not run here", got["roads"]["codex"])
        self.assertFalse(self.council.calls)
        self.hold("codex", "gemini")
        self.assertEqual({s: d for s, (d, _) in self.rows(self.run_week()).items()}, got["assigned"])
        after = meta.Rotation(self.ctx, SUNDAY, every_slice=True).preview()
        self.assertEqual((after["assigned"], after["done"]), ({}, [1, 2, 3]))

    def test_an_unknown_or_spent_week_refuses_the_vendor(self):
        for m in ({"status": "unknown", "reason": "torn"}, {"status": "ok", "spent_list_usd": 95, "ceiling_list_usd": 100}):
            self.meters["codex"] = m
            self.assertTrue(meta.Rotation(self.ctx, SUNDAY).road("codex"))
            self.assertIsNone(meta.Rotation(self.ctx, SUNDAY).road("gemini"))

    def test_a_full_cap_is_tried_again_then_not_run(self):
        full = {"state": "refused", "why": "3 runs are busy, this Mac's cap is 3: the next step waits for a run to end"}
        self.council.turns["codex"] = [dict(full), dict(full), {"state": "ok", "text": json.dumps(REVIEW)},
                                       {"state": "ok", "text": json.dumps(REVIEW)}]
        doc = self.run_week()
        self.assertEqual(self.rows(doc)[2], ("codex", "ok"))
        self.assertEqual(self.slept, [meta.RETRY_S] * 2)
        boxes = [c["box"] for c in self.council.calls]
        self.assertEqual(len(boxes), len(set(boxes)))   # a second try never reuses the first one's box
        rot = meta.Rotation(self.ctx, SUNDAY + dt.timedelta(days=7), every_slice=True)
        rot.until, self.council.turns["codex"] = 0, dict(full)
        rec = rot.vendor_waiting("codex", self.gate.resolve("evolve.meta.codex"), "p", {"a": b"x"}, "slice9", "n")
        self.assertEqual((rec["state"], rot.doc["codex_starts"]), ("not_run", 0))

    def test_a_packet_that_cannot_be_judged_is_not_run_and_reaches_no_one(self):
        self.files["modules/sextant/bin/sextant"] = "CANNOTTELL\n"
        self.commit()
        doc = self.run_week()
        self.assertEqual(self.rows(doc)[2], (None, "not_run"))
        self.assertFalse([c for c in self.council.calls if "CANNOTTELL" in c["prompt"] or "slice2" in str(c["tag"])])

    def test_a_scope_pass_that_crashed_found_nothing_and_cannot_tell(self):
        self.files["modules/sextant/bin/sextant"] = "CRASH\n"
        self.commit()
        row = next(r for r in self.run_week()["rows"] if r["slice"] == 2 and r["role"] == "primary")
        self.assertEqual((row["state"], "could not be judged" in row["why"]), ("not_run", True))

    def test_a_slice_mostly_kept_back_goes_to_the_claude_designer_and_matches_nothing(self):
        self.listed -= {"modules/sextant/bin/sextant", "modules/sextant/lib/portfoliolib.py"}
        self.commit()
        doc = self.run_week()
        self.assertEqual(self.rows(doc)[2], ("fable", "ok"))
        row = next(r for r in doc["rows"] if r["slice"] == 2 and r["role"] == "primary")
        self.assertFalse(row["matched_subject"])
        self.assertNotIn(2, self.rows(doc, "shadow"))

    def test_a_reply_naming_a_confidential_scope_is_withheld(self):
        for word in ("SHUTWORD", "shut-scope"):   # a line of its own, and its bare name
            with self.subTest(word):
                shutil.rmtree(self.ctx.state)
                self.ctx.state.mkdir()
                self.hold("codex", "gemini")
                self.council.turns["codex"] = {"state": "ok", "text": json.dumps(dict(REVIEW, note=word))}
                doc = self.run_week()
                row = next(r for r in doc["rows"] if r["designer"] == "codex")
                self.assertEqual((row["state"], "candidate" in row, word in json.dumps(doc)), ("failed", False, False))

    def test_a_gemini_reply_that_used_a_tool_is_refused(self):
        self.council.turns["agy"] = {"state": "ok", "text": json.dumps(REVIEW), "record": {"tools": {"view_file": 1}}}
        self.assertEqual(self.rows(self.run_week())[3], ("gemini", "failed"))

    def test_the_challenger_waits_for_a_pass_receipt(self):
        ch = next(r for r in self.run_week()["rows"] if r["role"] == "challenge")
        self.assertEqual((ch["state"], ch["scope"]), ("not_run", None))
        self.assertNotIn("evolve-meta-challenge", [c["name"] for c in self.council.calls])

    def test_the_challenger_reads_the_findings_and_the_lenses_alone(self):
        self.found = [{"scope": "open", "anchor": self.repo, "findings": [{"id": "f"}], "lenses": [{"id": "l"}]}]
        self.council.turns["codex"] = {"state": "ok", "text": json.dumps(dict(REVIEW, candidate=dict(REVIEW["candidate"], kind="sensor")))}
        ch = next(r for r in self.run_week()["rows"] if r["role"] == "challenge")
        self.assertEqual((ch["state"], ch["scope"], ch["candidate"]["kind"]), ("ok", "open", "sensor"))
        call = next(c for c in self.council.calls if c["name"] == "evolve-meta-challenge")
        self.assertEqual(call["files"], ["AGENTS.md", "findings.json", "lenses.json"])

    def test_the_challenger_has_its_own_row_and_no_scope_holds_its_turn(self):
        self.gate.off.add("evolve.meta.codex")
        self.hold("gemini")
        self.council.events = [{"command": c, "output": t or "Operation not permitted", "exit": 0 if w == "works" else 1}
                               for c, _, w, t in meta.probe_cases(self.repo, "x", [])]
        shut = {"scope": "aaa", "anchor": self.repo, "findings": [{"id": "SHUTWORD"}], "lenses": []}
        self.found = [shut, {"scope": "bbb", "anchor": self.repo, "findings": [{"id": "f"}], "lenses": []}]
        self.run_week()
        self.assertEqual([c["name"] for c in self.council.calls if c["cli"] == "codex"], ["evolve-meta-probe"])
        self.hold("codex", "gemini")
        doc = self.run_week(SUNDAY + dt.timedelta(days=7))
        ch = next(r for r in doc["rows"] if r["role"] == "challenge")
        self.assertEqual((ch["scope"], ch["state"]), ("bbb", "ok"))

    def test_a_check_before_any_sunday_starts_no_rotation(self):
        self.run_week(SUNDAY - dt.timedelta(days=4), only=2)
        self.assertEqual(self.run_week()["week"], 0)

    def test_a_midweek_check_reviews_one_slice(self):
        self.run_week()
        doc = self.run_week(SUNDAY + dt.timedelta(days=3), only=1)
        self.assertEqual(len(self.rows(doc, "check")), 1)
        for d in meta.DESIGNERS:
            self.assertLessEqual(sum(1 for r in doc["rows"] if r["designer"] == d and r["role"] != "challenge"), 2)

    def test_a_torn_record_refuses_the_week(self):
        (self.ctx.state / "evolve-meta-2026-12-27.json").write_text("{")
        with self.assertRaises(meta.MetaRefused):
            meta.Rotation(self.ctx, SUNDAY)


class Tables(unittest.TestCase):
    def test_the_rates_are_dated_sourced_and_seeded_without_touching_a_row(self):
        shipped = json.loads((MODULE / "rates.json").read_text())
        for rows in shipped["models"].values():
            for r in rows:
                self.assertTrue(r["since"] and r["source"])
        with tempfile.TemporaryDirectory() as t:
            own = {"models": {"gpt-6-astra": [{"since": "2027-01-01"}]}}
            meta.write_json(Path(t) / "rates.json", own)
            meta.seed_rates(Path(t), shipped)
            got = json.loads((Path(t) / "rates.json").read_text())
        self.assertEqual(got["models"]["gpt-6-astra"], own["models"]["gpt-6-astra"])
        self.assertIn("gemini-4-argon", got["models"])

    def test_each_row_has_its_models_rate(self):
        core = MODULE.parent / "regatta" / "settings" / "models.json"
        if not core.is_file():
            self.skipTest("the core is not beside this module")
        sites = json.loads(core.read_text())["sites"]
        rates = json.loads((MODULE / "rates.json").read_text())["models"]
        for d in ("codex", "gemini"):
            self.assertIn(meta.agy_row("", "", sites[meta.SITES[d]]["model"], {})["model"], rates)
        self.assertEqual({d: sites[s]["provider"] for d, s in meta.SITES.items()}, meta.PROVIDER)

    def test_a_call_whose_usage_does_not_read_is_no_zero(self):
        self.assertIsNone(meta.agy_row("i", "2026-12-27", "gemini-4-argon-high", None)["usage"]["input_tokens"])


# every lens the challenger is handed says what it asks (run on the scratch checkout, as the verb loads it)
LENSES = """
import datetime, sys, types
from importlib.machinery import SourceFileLoader
import importlib.util as u
loader = SourceFileLoader("evolve_tool", sys.argv[1])
e = u.module_from_spec(u.spec_from_loader("evolve_tool", loader))
loader.exec_module(e)
reg, _ = e.common.read_registry()
judge = types.SimpleNamespace(reg=reg, scopes=["qz-sealed"])
got = e._meta_scopes(judge, datetime.date(2026, 12, 27))
key = e.common.CONFIG / "regatta" / "guarded"
key.write_text("KeyOnly\\n")   # a member the config key alone guards, in another case, and never the anchor
guarded = e._meta_scopes(judge, datetime.date(2026, 12, 27))
key.unlink()
judge.reg = dict(reg, guarded=[sys.argv[2]])   # the registry's list by the member's absolute path
by_path = e._meta_scopes(judge, datetime.date(2026, 12, 27))
judge.reg = reg   # a later pass that was held does not hide the week's complete one
import json, pathlib
late = pathlib.Path(sys.argv[3]) / "evolve/2026-12-28-receipt.json"
late.write_text(json.dumps({"receipt": "held", "scope": "s-open", "cycle": e.cycle_for_day("2026-12-28"), "day": "2026-12-28",
                            "cutoff": "2026-12-28T23:59:59Z", "cost_usd": 1.0}))
held = e._meta_scopes(judge, datetime.date(2026, 12, 28))
late.unlink()
print(guarded == [] and by_path == [] and [x["scope"] for x in held] == ["s-open"] and len(got) == 1 and len(got[0]["lenses"]) > 5 and all(x["name"] and x["question"] for x in got[0]["lenses"]))
"""


class Verb(unittest.TestCase):
    """The real `evolve meta` from a scratch checkout of the modules it reads, the vendors' rows off (so no Mac's CLI
    starts), a stand-in claude, one open scope with a pass's receipt and one confidential scope."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        t = self.t = Path(self.tmp.name).resolve()
        core = t / "core"
        keep = shutil.ignore_patterns("__pycache__", "bench", "node_modules")
        for m in ("aurora", "regatta", "sextant"):
            shutil.copytree(MODULE.parent / m, core / "modules" / m, ignore=keep, symlinks=True)
        table = core / "modules/regatta/settings/models.json"
        doc = json.loads(table.read_text())
        for site in ("evolve.meta.codex", "evolve.meta.gemini", "evolve.challenger.codex"):
            doc["sites"][site]["provider"] = "off"
        table.write_text(json.dumps(doc))
        (core / ".helloworld").mkdir()
        names = {p for sl in meta.SLICES.values() for p in sl["subjects"] if (core / p).is_file()}
        (core / meta.ALLOWLIST).write_text("\n".join(sorted(names)) + "\n")
        git(core, "init", "-q", "-b", "main")
        git(core, "add", "-A")
        git(core, "commit", "-qm", "x")
        self.evolve = core / "modules/aurora/bin/evolve"
        cfg = t / "cfg"
        (cfg / "regatta").mkdir(parents=True)
        (cfg / "regatta" / "log-dir").write_text("%s\n" % (t / "logs"))
        (cfg / "regatta" / "projects").write_text("%s\n" % (t / "proj"))
        anchor = self.anchor = t / "proj" / "s-open"
        (anchor / "evolve").mkdir(parents=True)
        git(anchor, "init", "-q", "-b", "main")
        (t / "proj" / "qz-sealed").mkdir()
        (t / "proj" / "keyonly").mkdir()
        (t / "repos.json").write_text(json.dumps({
            "repos": {"s-open": {"path": str(anchor)}, "keyonly": {"path": str(t / "proj" / "keyonly")}, "qz-sealed": {"path": str(t / "proj" / "qz-sealed")}},
            "scopes": {"s-open": {"repos": ["s-open", "keyonly"]}, "qz-sealed": {"repos": ["qz-sealed"], "confidential": True}}}))
        import evolve_schema as schema  # noqa: PLC0415
        f = {"id": "f-one", "theme_id": None, "scope": "s-open", "cycle": "2026-W53", "date": "2026-12-27", "need": "n",
             "title": "t", "process_revision": "r", "kind": "gap", "level": "EN", "lens": "reliability", "goal_ref": "g1",
             "evidence_refs": [{"source": "commits", "count": 6, "path": "x"}], "source_freshness": {"git": "observed"},
             "observation": "o", "hypothesis": "h", "counterevidence": None, "p_success": 0.8, "intervention": "i",
             "alternatives": ["wait"], "smallest_test": "s", "capitalize_as": None, "acceptance_check": "bash x.sh",
             "benefit_check": {"check": "c", "due": "2027-01-30"}, "observation_window": 28, "outcome_class": "reliability",
             "reversible": True, "auto_constructible": True, "auto_activatable": True, "size": "s", "est_list_usd": 1.0,
             "owner_minutes": 2, "maintenance_cost": "none", "proposed_route": "build", "privacy_class": "open",
             "wake_when": "predicates_met", "cooldown": None, "prior_ids": [], "supersedes": None, "found_by": "fable",
             "also_found_by": [], "status": {"proposal": "proposed", "execution": None, "outcome": None},
             "action_version": 1, "target_scope": "s-open", "action_id": schema.action_id("f-one", 1, "s-open")}
        self.assertEqual(schema.validate("finding", f), [])
        (anchor / "evolve/2026-12-27-receipt.json").write_text(json.dumps({
            "receipt": "complete", "scope": "s-open", "cycle": "2026-W53", "day": "2026-12-27",
            "cutoff": "2026-12-27T23:59:59Z", "cost_usd": 1.0}))
        (anchor / "evolve/2026-12-27.findings.json").write_text(json.dumps({
            "version": 1, "scope": "s-open", "cycle": "2026-W53", "cutoff": "2026-12-27T23:59:59Z", "findings": [f]}))
        (t / "asks").mkdir()
        recent = dt.datetime.now(dt.timezone.utc).isoformat()
        (t / "asks/asks.jsonl").write_text("".join(json.dumps(dict({"ts": recent, "text": "never in a packet"}, **m)) + "\n"
                                                   for m in ({"match": {"label": "M2"}}, {"match": {"label": "J"}}, {})))
        (t / "state").mkdir()
        cover = lambda name, shut=False, when=recent, **n: json.dumps(
            {"time": when, "scopes": [{"scope": name, "confidential": shut, "counts": n}]}) + "\n"
        (t / "state/coverage.jsonl").write_text(   # a pass a line, the newest last; one past the four weeks
            cover("old", when="2020-01-01T00:00:00+00:00", read=50) + cover("s-a", read=9) + cover("s-a", read=5)
            + cover("s-b", read=2, unread=1) + cover("a scope", shut=True, read=30))
        judge = t / "scope-pass"
        judge.write_text("import sys\nsys.exit(0)\n")
        claude = t / "claude"
        claude.write_text("#!%s\nimport json, os, sys\nsys.stdin.read()\nopen(%r, 'a').write(open('counts.json').read())\n"
                          "print(json.dumps({'result': %r}))\n" % (sys.executable, str(t / "counts"), json.dumps(REVIEW)))
        claude.chmod(0o755)
        self.env = dict({k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "GATE_", "EVOLVE", "REGATTA", "PLUMB"))},
                        REGATTA_CONFIG=str(cfg), CLAUDE_REPOS_JSON=str(t / "repos.json"), CLAUDE_BIN=str(claude),
                        EVOLVE_SCOPE_PASS=str(judge), ASKS_STATE=str(t / "asks"), EVOLVE_STATE=str(t / "state"),
                        PLUMB_STATE=str(t / "plumb"), HOME=str(t / "h"), CLAUDE_CONFIG_DIR=str(t / "h"))
        (t / "h").mkdir()

    def verb(self, *args):
        return subprocess.run([sys.executable, str(self.evolve), "meta", "--day", "2026-12-27", *args],
                              capture_output=True, text=True, env=self.env, stdin=subprocess.DEVNULL)

    def script(self, text, **env):
        r = subprocess.run([sys.executable, "-c", text, str(self.evolve)], capture_output=True, text=True, stdin=subprocess.DEVNULL,
                           env=dict(self.env, **env))
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip().splitlines()[-1]

    def test_a_check_answers_for_itself(self):
        self.assertEqual(self.script(MIDWEEK), "[1, 0]")

    def test_the_meters_week_is_the_local_day_its_rows_carry(self):
        evening = "2026-12-28T01:30:00Z"   # Sunday 17:30 in Los Angeles, Monday in UTC
        self.assertEqual(self.script(WEEK, TZ="America/Los_Angeles", PORTFOLIO_NOW=evening), "[('2026-W52', '%s')]" % evening)
        self.assertEqual(self.script(WEEK, TZ="UTC", PORTFOLIO_NOW=evening), "[('2026-W53', '%s')]" % evening)

    def test_the_verb(self):
        dry = self.verb("--dry-run", "--every-slice")
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertEqual(json.loads(dry.stdout)["assigned"], {"1": "fable", "2": "fable", "3": None})
        self.assertFalse((self.t / "state" / "meta-rotation.json").exists())   # a dry run starts no rotation
        self.assertFalse((self.t / "plumb").exists())   # …and seeds no table
        r = self.verb("--every-slice", "--json")
        self.assertEqual(r.returncode, 1, r.stderr)   # slice 3 was skipped: said, never a quiet zero
        doc = json.loads(r.stdout)
        got = {x["slice"]: (x["designer"], x["state"]) for x in doc["rows"] if x["role"] == "primary"}
        self.assertEqual(got, {1: ("fable", "ok"), 2: ("fable", "ok"), 3: (None, "skipped")})
        ch = next(x for x in doc["rows"] if x["role"] == "challenge")   # its scope found by the pass's receipt
        self.assertEqual((ch["scope"], ch["state"]), ("s-open", "not_run"))
        lib = subprocess.run([sys.executable, "-c", LENSES, str(self.evolve), str(self.t / "proj" / "keyonly"), str(self.anchor)], capture_output=True, text=True, env=self.env)
        self.assertEqual(lib.stdout.strip(), "True", lib.stderr)
        counts = json.JSONDecoder().raw_decode((self.t / "counts").read_text())[0]
        self.assertEqual((counts["prompts"], counts["by_match"]), (3, {"J": 1, "M2": 1}))
        self.assertNotIn("never in a packet", (self.t / "counts").read_text())
        self.assertEqual(counts["open_scope_cells"], {"read": 7, "unread": 1})   # each scope's newest record, summed
        with open(self.t / "asks/asks.jsonl", "a") as fh:
            fh.write("[" * 200000 + "\n")   # nested past the decoder: that line alone is skipped
        self.assertEqual(json.loads(self.script(COUNTS)), counts)
        (self.t / "asks/asks.jsonl").write_bytes(b'{"ts": "\xc3')
        self.assertEqual(json.loads(self.script(COUNTS)), dict(counts, prompts=None, by_match={},
                                                               why="the asks ledger does not read (UnicodeDecodeError)"))
        self.assertIn("gpt-6-astra", (self.t / "plumb/evolve/rates.json").read_text())
        (self.t / "repos.json").write_text("{torn")
        torn = self.verb("--every-slice")
        self.assertEqual((torn.returncode, "registry" in torn.stderr), (2, True), torn.stderr)


COUNTS = """
import json, sys
from importlib.machinery import SourceFileLoader
import importlib.util as u
loader = SourceFileLoader("evolve_tool", sys.argv[1])
e = u.module_from_spec(u.spec_from_loader("evolve_tool", loader))
loader.exec_module(e)
print(json.dumps(e._meta_counts()))
"""

# a check answers for itself: a row skipped on Sunday is not its failure
MIDWEEK = """
import sys, types
from importlib.machinery import SourceFileLoader
import importlib.util as u
loader = SourceFileLoader("evolve_tool", sys.argv[1])
e = u.module_from_spec(u.spec_from_loader("evolve_tool", loader))
loader.exec_module(e)
row = lambda role, state: {"role": role, "state": state}
rows = [row("primary", "skipped"), row("check", "failed"), row("check", "ok")]
e.meta.Rotation = lambda *a, **kw: types.SimpleNamespace(run=lambda only: {"rows": rows, "memo_line": "m"})
print([e.main(["meta"] + w) for w in ([], ["--slice", "1"])])
"""

# the meter's week is the one its rows are dated by, west of UTC on a Sunday evening too
WEEK = """
import sys
from importlib.machinery import SourceFileLoader
import importlib.util as u
loader = SourceFileLoader("evolve_tool", sys.argv[1])
e = u.module_from_spec(u.spec_from_loader("evolve_tool", loader))
loader.exec_module(e)
lib, seen = e._portfoliolib(), []
lib.read_north_star_via_verb = lambda tool: {}
lib.evaluate_providers = lambda c, ns, cycle, now, **kw: (seen.append((cycle, now)), [{}])[1]
e._portfoliolib = lambda: lib
import datetime
e._meta_ctx(datetime.date(2026, 12, 20)).meter()
print(seen)
"""


def main():
    """`--part K/N`: every N-th case from the K-th, so evolve-meta.sh runs the parts at once."""
    if sys.argv[1:2] != ["--part"]:
        return unittest.main()
    k, n = (int(x) for x in sys.argv[2].split("/"))
    cases = [c for group in unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]) for c in group]
    got = unittest.TextTestRunner().run(unittest.TestSuite(cases[k - 1::n]))
    sys.exit(0 if got.wasSuccessful() and got.testsRun else 1)


if __name__ == "__main__":
    main()
