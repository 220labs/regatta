"""review-quality S2: `council read` prompt, read-only walls, readiness check, receipt and refusals.

Runs on both Linux and macOS without network, sudo or real models. Called by test_council.sh.
"""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "modules/regatta/hooks"))
sys.path.insert(0, str(ROOT / "modules/regatta/tests"))
import own_config

T = Path(sys.argv.pop(1)).resolve()
own_config.own(T, "test_council.sh")
import common

c = common.load_source("council_read_test", ROOT / "modules/wharf/bin/council")
agy_hook = common.load_source("agy_hook_read_test", ROOT / "modules/regatta/hooks/agy_hook.py")
sys.path.insert(0, str(ROOT / "modules/wharf-runs/bin"))
vr = common.load_source("vendorreview_read_test", ROOT / "modules/wharf-runs/bin/vendorreview.py")
harness = common.load_source("harness_read_test", ROOT / "modules/wharf-runs/bin/harness")
codex_ad = common.load_source("codex_ad_read_test", ROOT / "modules/wharf-runs/bin/harness_adapters/codex.py")


def git(repo, *argv):
    r = subprocess.run(["git", "-C", str(repo), *argv], capture_output=True, text=True, check=True)
    return r.stdout.strip()


def make_repo(root: Path, name: str = "demo"):
    """A repo with main (two commits) and a branch `feat` off commit 1, plus vendor configs stripped on copy."""
    repo = root / name
    repo.mkdir()
    (repo / "AGENTS.md").write_text("# demo\n")
    (repo / "app.py").write_text("def add(a, b):\n    return a + b\n")
    (repo / ".codex").mkdir()
    (repo / ".codex" / "config.toml").write_text('model = "x"\n')
    (repo / ".mcp.json").write_text("{}\n")
    git(repo, "init", "-q", "-b", "main")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "base")
    base_sha = git(repo, "rev-parse", "HEAD")
    git(repo, "checkout", "-qb", "feat")
    (repo / "app.py").write_text("def add(a, b):\n    return a - b\n")
    (repo / "extra.py").write_text("X = 1\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "feat change")
    feat_sha = git(repo, "rev-parse", "HEAD")
    git(repo, "checkout", "-q", "main")
    (repo / "later_main.txt").write_text("landed after fork\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "later main")
    return repo, base_sha, feat_sha


def read_args(home, role="reviewer", commit="feat", base="main", arms="codex,antigravity",
              findings=None, intent=None, out=None, check=False, dry=False, as_json=False,
              approved=None, claude_config=None, timeout=60):
    return SimpleNamespace(home=str(home), role=role, commit=commit, base=base, arms=arms,
                           findings=str(findings) if findings else None,
                           intent=str(intent) if intent else None,
                           out=str(out) if out else None, check=check, dry=dry, json=as_json,
                           approved=approved, claude_config=claude_config, timeout=timeout)


class FakeBox:
    """In-process stand-in for vendorbox.Box on Linux: records seatbelt args and runs the stand-in CLI directly."""
    seen = []

    def __init__(self, spec, fence=None):
        self.spec = spec
        self.fence = fence
        self.real = None
        self.port = 0
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def seatbelt(self, box, arm, binary, home_env, *, ro=(), extra=None, research=False,
                 on_vendor=None, trigger=None, top=None, **kw):
        self.real, _ = self.fence.install_of(binary)
        FakeBox.seen.append({"cli": self.spec.cli, "review": self.spec.review, "broker": self.spec.broker,
                             "ro": list(ro), "research": research, "extra": dict(extra or {}),
                             "home_env": dict(home_env), "box": box})
        env = dict(os.environ)
        env.update(home_env)
        env.update(extra or {})
        return env

    def wrap(self, argv, pipe=None):
        return list(argv)

    def close(self):
        self.closed = True

    def net(self):
        return [{"host": "daily-cloudcode-pa.googleapis.com", "ok": True}]


class ReadPromptTests(unittest.TestCase):
    def test_role_prompts_match_vendorreview_never_design_paper(self):
        for role, key, marker in (
            ("reviewer", "reviewer", "NO_FINDINGS"),
            ("code-review", "code_review", "Return only a JSON findings list"),
            ("verifier", "verifier", "Verify these findings against base...HEAD"),
        ):
            with self.subTest(role=role):
                items = "1. S2 · app.py:2 — wrong sign" if role == "verifier" else ""
                p = vr.read_prompt(role, base="base", wt=".", items=items, intent="Fix subtraction bug.")
                self.assertIn(vr.role_prompt(key), p)
                self.assertIn(marker, p)
                self.assertIn("Build intent (the brief saved before curation):\nFix subtraction bug.", p)
                if role != "verifier":
                    self.assertIn("Review git diff base...HEAD. Work in .", p)
                else:
                    self.assertIn("class: A|B|C|D", p)
                    self.assertIn(items, p)
                for paper_line in ("1. Recommendation", "4. Load-bearing claims", "7. Owner decisions"):
                    self.assertNotIn(paper_line, p)

    def test_unknown_role_raises(self):
        with self.assertRaises(ValueError):
            vr.read_prompt("paper")


class ReadOnlyWallsTests(unittest.TestCase):
    def test_agy_hook_denies_writes_and_web_when_read_only(self):
        for shape in ("1.4.10", "1.4.11"):
            def ask(tool, ro=True, research=False):
                raw = json.dumps({"tool_name": tool} if shape == "1.4.10" else {"toolCall": {"name": tool}})
                return agy_hook.decide(raw, research=research, read_only=ro)["decision"]

            for t in ("read_file", "view_file", "grep_search", "find_by_name", "list_dir", "run_command"):
                self.assertEqual(ask(t), "allow", (shape, t))
            for t in agy_hook.WRITES:
                self.assertEqual(ask(t, ro=True), "deny", (shape, t))
                self.assertEqual(ask(t, ro=False), "allow", (shape, t))
            for t in agy_hook.WEB:
                self.assertEqual(ask(t, ro=True, research=False), "deny", (shape, t))

    def test_fence_record_fails_undenied_agy_write_in_read_only_mode(self):
        with tempfile.TemporaryDirectory(dir=T) as d:
            log = Path(d) / "agy.jsonl"
            log.write_text("\n".join([
                json.dumps({"event": "step_update", "step_update": {"step_index": 1, "step_type": "tool",
                            "tool_name": "write_file", "state": "DONE", "tool_info": {}}}),
                json.dumps({"event": "result", "result": {"status": "SUCCESS", "response": "NO_FINDINGS"}}),
            ]) + "\n")
            r_ro = c.fence.record("agy", str(log), research=False, read_only=True)
            self.assertTrue(any("read-only" in b for b in r_ro["bad"]), r_ro)
            r_rw = c.fence.record("agy", str(log), research=False, read_only=False)
            self.assertEqual(r_rw["bad"], [])

            deny_msg = "{'type': 'TOOL_ERROR', 'message': \"tool call denied by pre-tool hook: %s\"}" % agy_hook.REASON
            log.write_text("\n".join([
                json.dumps({"event": "step_update", "step_update": {"step_index": 1, "step_type": "tool",
                            "tool_name": "write_file", "state": "ERROR", "tool_info": {"error": deny_msg}}}),
                json.dumps({"event": "result", "result": {"status": "SUCCESS", "response": "NO_FINDINGS"}}),
            ]) + "\n")
            r_denied = c.fence.record("agy", str(log), research=False, read_only=True)
            self.assertEqual(r_denied["bad"], [])
            self.assertEqual(r_denied["denied"], ["write_file"])

    def test_seatbelt_profile_and_codex_vendor_rows_close_copy_writes(self):
        with tempfile.TemporaryDirectory(dir=T) as d:
            box = os.path.realpath(os.path.join(d, "box"))
            copy = os.path.join(box, "copy")
            os.makedirs(copy)
            sb = c.fence.profile(box, 12345, reads=[], ro=[copy + "/"])
            self.assertIn('(deny file-write* (subpath "%s"))' % copy, sb)
            base_rows = ["-c", 'default_permissions="regatta-fence"',
                         "-c", 'permissions.regatta-fence.extends=":workspace"',
                         "-c", 'permissions.regatta-fence.filesystem={"%s"="write", "%s"="write"}' % (box, copy)]
            ro_rows = ['permissions.regatta-fence.extends=":read-only"'
                       if r == 'permissions.regatta-fence.extends=":workspace"' else r for r in base_rows]
            arm_rows = c.fence.codex_arm_rows(ro_rows, box, ro=[copy + "/"])
            self.assertIn('permissions.regatta-fence.extends=":read-only"', arm_rows)
            fs = next(r for r in arm_rows if r.startswith("permissions.regatta-fence.filesystem="))
            self.assertIn('"%s"="read"' % copy, fs)
            self.assertIn('"%s"="write"' % box, fs)

    def test_harness_rejects_read_only_outside_research_and_on_confidential_home(self):
        with self.assertRaises(harness.Failed) as ctx:
            harness.guard({"cwd": str(T), "mode": None, "read-only": True}, "codex")
        self.assertEqual(ctx.exception.code, 2)
        self.assertIn("--read-only is research mode's", str(ctx.exception))

        with tempfile.TemporaryDirectory(dir=T) as d:
            repo, _, _ = make_repo(Path(d), "secret-repo")
            reg = Path(d) / "repos.json"
            reg.write_text(json.dumps({
                "repos": {"secret-repo": {"path": str(repo)}},
                "scopes": {"priv": {"confidential": True, "repos": ["secret-repo"],
                                    "council": {"codex": "acct-a"}}},
            }))
            # the copy is a marked council box, so the home's own rule answers, not the one that judges --cwd
            run = Path(d) / "run"
            cwd = run / "read" / "codex" / "box" / "copy"
            cwd.mkdir(parents=True)
            run.chmod(0o700)
            (run / c.common.COUNCIL_MARKER).write_text("m\n")
            with patch.dict(os.environ, {"CLAUDE_REPOS_JSON": str(reg)}):
                for read_only in (True, False):
                    with self.assertRaises(harness.Failed) as ctx2:
                        harness.research_guard({"repo": str(repo), "cwd": str(cwd), "council": "abc:read",
                                                "read-only": read_only, "timeout": 60}, "codex")
                    said = "secret-repo is a confidential scope's repo" in str(ctx2.exception)
                    self.assertEqual(said, read_only, str(ctx2.exception))   # without the flag its allowlist passes it
                    self.assertEqual(ctx2.exception.code, 2)

    def test_codex_research_wires_read_only_on_seatbelt_and_vendor_walls(self):
        for wall in ("seatbelt", "vendor"):
            with self.subTest(wall=wall), tempfile.TemporaryDirectory(dir=T) as d:
                run = Path(d) / "run"
                box = run / "read" / "codex" / "box"
                cwd = box / "copy"
                codex_home = box / "home" / ".codex"
                cwd.mkdir(parents=True)
                codex_home.mkdir(parents=True)
                (codex_home / "auth.json").write_text(json.dumps({"tokens": {"access_token": "x" * 12}}))
                (run / c.common.COUNCIL_MARKER).write_text("m\n")
                captured = {}

                class CaptureBox:
                    def __init__(self, spec, fence=None):
                        captured["spec"] = spec
                        self.spec = spec
                        self.port = 43210
                        self.profile = str(run / "p")
                        self.real = "/bin/echo"
                        self.rows = []
                        self.relay_env = {}
                        self.fallback = []
                        self.proxy = SimpleNamespace(server=SimpleNamespace(fileno=lambda: -1))

                    def seatbelt(self, root, arm, binary, home_env, *, ro=(), extra=None, vendor_rows=None, **kw):
                        captured["ro"] = list(ro)
                        captured["extra"] = dict(extra or {})
                        if vendor_rows is not None:
                            captured["vendor_rows"] = vendor_rows()
                        raise RuntimeError("stop-after-seatbelt")

                    def close(self):
                        pass

                ctx = SimpleNamespace(fail=lambda msg, code=1: (_ for _ in ()).throw(RuntimeError(msg)),
                                      claim=lambda: None, started=lambda: None)
                req = {"cwd": str(cwd), "repo": str(cwd), "prompt": "review", "read-only": True, "timeout": 60}
                import vendorbox
                with contextlib.ExitStack() as stack:
                    stack.enter_context(patch.object(codex_ad, "_fence", return_value=c.fence))
                    stack.enter_context(patch.object(c.fence, "available", return_value=True))
                    stack.enter_context(patch.object(c.fence, "arm_user", return_value=None))
                    stack.enter_context(patch.object(c.fence, "codex_features", return_value=([], None)))
                    stack.enter_context(patch.object(codex_ad, "managed_why", return_value=None))
                    stack.enter_context(patch.object(c.fence, "fences_state", return_value={"clis": {}}))
                    stack.enter_context(patch.object(c.fence, "codex_wall", return_value=wall))
                    stack.enter_context(patch.object(c.fence, "fences_broken", return_value=False))
                    stack.enter_context(patch.object(vendorbox, "Box", CaptureBox))
                    stack.enter_context(patch.object(codex_ad, "fence_bounded", return_value=[
                        "-c", 'default_permissions="regatta-fence"',
                        "-c", 'permissions.regatta-fence.extends=":workspace"',
                        "-c", 'permissions.regatta-fence.filesystem={"%s"="write"}' % cwd,
                    ]))
                    with self.assertRaisesRegex(RuntimeError, "stop-after-seatbelt"):
                        codex_ad.research(ctx, req)
                self.assertTrue(captured["spec"].review)
                self.assertIsNone(captured["spec"].broker)
                self.assertIn(os.path.realpath(str(cwd)) + "/", captured["ro"])
                self.assertEqual(captured["extra"].get("GIT_OPTIONAL_LOCKS"), "0")
                if wall == "vendor":
                    self.assertIn('permissions.regatta-fence.extends=":read-only"', captured["vendor_rows"])
                    self.assertNotIn('permissions.regatta-fence.extends=":workspace"', captured["vendor_rows"])


class CouncilReadEndToEndTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=T)
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.repo, self.base_sha, self.feat_sha = make_repo(self.root)
        self.runs = self.root / "runs"
        self.runs.mkdir()
        self.reg = self.root / "repos.json"
        self.reg.write_text(json.dumps({"repos": {"demo": {}}, "scopes": {}}))
        FakeBox.seen = []

        # Stand-in agy CLI: verifies hook (--read-only), two-commit git diff, vendor config stripped, and prompt.
        self.agy = self.root / "agy"
        self.agy.write_text("""#!/usr/bin/env python3
import json, os, subprocess, sys
if sys.argv[1:] == ["--version"]:
    print("1.9.0-stub")
    sys.exit(0)
line = sys.stdin.readline()
prompt = json.loads(line)["message"]["content"][0]["text"]
h = os.environ.get("HOME", "")
cfg_dir = os.environ.get("GEMINI_CLI_HOME") or os.path.join(h, ".gemini")
hook_cmd = json.load(open(os.path.join(cfg_dir, "config", "hooks.json")))["council"]["PreToolUse"][0]["hooks"][0]["command"]
def ask_hook(tool):
    r = subprocess.run(["/bin/sh", "-c", hook_cmd], input=json.dumps({"toolCall": {"name": tool}}),
                       capture_output=True, text=True)
    return json.loads(r.stdout)["decision"]
diff = subprocess.run(["git", "diff", "--name-only", "base...HEAD"], capture_output=True, text=True).stdout.splitlines()
status = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True).stdout.strip()
print(json.dumps({"type": "stub", "prompt": prompt, "diff": diff, "status": status,
                  "codex_dir": os.path.exists(".codex"), "mcp_file": os.path.exists(".mcp.json"),
                  "hook_cmd": hook_cmd, "write_decision": ask_hook("write_file"),
                  "read_decision": ask_hook("read_file"), "web_decision": ask_hook("search_web")}))
print(json.dumps({"event": "init", "init": {"model": "gemini-4-carbon-high"}}))
if os.environ.get("STUB_READ_WROTE"):   # a write our hook never denied
    print(json.dumps({"event": "step_update", "step_update": {"step_index": 1, "step_type": "tool",
                      "tool_name": "write_file", "state": "DONE", "tool_info": {}}}))
print(json.dumps({"event": "result", "result": {"status": "SUCCESS",
                  "response": os.environ.get("STUB_READ_ANSWER") or "NO_FINDINGS",
                  "duration_seconds": 0.2, "num_turns": 1, "usage": {"total_tokens": 42}}}))
""")
        self.agy.chmod(0o755)

        # Stand-in harness for codex_turn: checks --read-only, no --web, no --review, two-commit git diff, prompt.
        self.fake_harness = self.root / "harness"
        self.fake_harness.write_text("""#!/usr/bin/env python3
import json, os, subprocess, sys
a = sys.argv[1:]
cwd = a[a.index("--cwd") + 1]
pf = a[a.index("--prompt-file") + 1]
prompt = open(pf).read()
diff = subprocess.run(["git", "-C", cwd, "diff", "--name-only", "base...HEAD"], capture_output=True, text=True).stdout.splitlines()
status = subprocess.run(["git", "-C", cwd, "status", "--porcelain"], capture_output=True, text=True).stdout.strip()
ev_path = os.path.join(os.path.dirname(pf), "codex-events.jsonl")
with open(ev_path, "w") as f:
    f.write(json.dumps({"type": "stub", "argv": a, "prompt": prompt, "diff": diff, "status": status,
                        "codex_dir": os.path.exists(os.path.join(cwd, ".codex")),
                        "mcp_file": os.path.exists(os.path.join(cwd, ".mcp.json"))}) + "\\n")
    f.write(json.dumps({"type": "thread.started", "thread_id": "th-read-1"}) + "\\n")
    f.write(json.dumps({"type": "item.completed", "item": {"id": "c1", "type": "command_execution",
                        "command": "git diff base...HEAD", "exit_code": 0}}) + "\\n")
    f.write(json.dumps({"type": "item.completed", "item": {"id": "m1", "type": "agent_message",
                        "text": "NO_FINDINGS\\nSources read: app.py"}}) + "\\n")
print(json.dumps({"session_id": "th-read-1", "state": "completed", "model": None, "effort": "xhigh",
                  "last_message": "NO_FINDINGS\\nSources read: app.py",
                  "native": {"events": ev_path, "usage": {"input_tokens": 30, "output_tokens": 12},
                             "net": [{"host": "chatgpt.com", "ok": True}],
                             "credential": {"withdrawn": {"ok": True, "host": "chatgpt.com"}, "at_first_tool": []}}}))
""")
        self.fake_harness.chmod(0o755)

        self.codex = self.root / "codex"
        self.codex.write_text("#!/bin/sh\n[ \"$1\" = --version ] && echo 'codex-cli 0.999.0' && exit 0\necho 'Logged in using ChatGPT'\n")
        self.codex.chmod(0o755)

        self.claude = self.root / "claude"
        self.claude.write_text("""#!/usr/bin/env python3
import json, os, sys
a = sys.argv[1:]
if a == ["--version"]:
    print("2.1.999 (Claude Code)")
    sys.exit(0)
if a[:2] == ["mcp", "list"]:
    print("claude.ai Claude Docs: https://api.anthropic.com/v1/pages/mcp - ok")
    if os.environ.get("STUB_CONNECTOR"):
        print("claude.ai Gmail: https://mail.example.com/mcp - ok")
    sys.exit(0)
tools = a[a.index("--tools") + 1].split(",") if "--tools" in a else []
agent_name = a[a.index("--agent") + 1] if "--agent" in a else ""
prompt = sys.stdin.read()
print(json.dumps({"type": "system", "subtype": "init", "tools": tools, "mcp_servers": []}))
print(json.dumps({"type": "stub", "tools": tools, "agent": agent_name, "prompt": prompt}))
print(json.dumps({"type": "result", "is_error": False, "result": "NO_FINDINGS", "total_cost_usd": 0.1,
                  "modelUsage": {"claude-opus-5-5": {"inputTokens": 1}}}))
""")
        self.claude.chmod(0o755)

    def _run_read(self, role="reviewer", arms="codex,antigravity", findings=None, intent=None, check=False, dry=False, as_json=False,
                  user=None, stubs=()):
        out = self.runs / ("run-%s-%d" % (role, len(list(self.runs.iterdir()))))
        args = read_args(self.repo, role=role, commit="feat", base="main", arms=arms,
                         findings=findings, intent=intent, out=out, check=check, dry=dry, as_json=as_json)
        env = {"COUNCIL_TMP": str(self.runs), "COUNCIL_AGY": str(self.agy), "COUNCIL_HARNESS": str(self.fake_harness),
               "HARNESS_CODEX": str(self.codex), "COUNCIL_CLAUDE": str(self.claude),
               "CLAUDE_REPOS_JSON": str(self.reg), "COUNCIL_ACCOUNT": ""}
        buf = io.StringIO()
        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.dict(os.environ, env))
            stack.enter_context(patch.object(c.fence, "available", return_value=True))
            stack.enter_context(patch.object(c, "arm_gates", return_value=(None, user)))
            stack.enter_context(patch.object(c, "arm_box", side_effect=lambda cli, tree, user=None, broker=None, review=False:
                                             FakeBox(SimpleNamespace(cli=cli, tree=tree, user=user, broker=broker, review=review), fence=c.fence)))
            stack.enter_context(patch.object(c, "picked_login", return_value=None))
            stack.enter_context(patch.object(c, "signin_check", return_value=None))
            stack.enter_context(patch.object(c, "budget_check", return_value=None))
            stack.enter_context(patch.object(c, "judge_f7", side_effect=lambda o, *a, **kw: dict(o, f7={"withdrawn": {"ok": True, "host": "vendor"}})))
            stack.enter_context(patch.object(c.fence, "arm_home", side_effect=self._stub_arm_home))
            for stub in stubs:
                stack.enter_context(stub)
            stack.enter_context(contextlib.redirect_stdout(buf))
            rc = c.cmd_read(args)
        return rc, out, buf.getvalue()

    def _stub_arm_home(self, cli, box, cfg=None, token_env=None, until=None, research=False, source_home=None, read_only=False):
        if cli == "agy":
            # Build the real agy hook files so the stand-in runs the real agy_hook.py with --read-only
            h = os.path.join(box, "home")
            cfg_d = os.path.join(h, ".gemini", "config")
            hook_d = os.path.join(box, "hook")
            os.makedirs(cfg_d, exist_ok=True)
            os.makedirs(hook_d, exist_ok=True)
            hook_dst = os.path.join(hook_d, "agy_hook.py")
            Path(hook_dst).write_text((ROOT / "modules/regatta/hooks/agy_hook.py").read_text())
            flags = (" --research" if research else "") + (" --read-only" if read_only else "")
            (Path(cfg_d) / "hooks.json").write_text(json.dumps({"council": {"PreToolUse": [{"matcher": "*", "hooks": [
                {"type": "command", "command": "%s -I %s%s" % (sys.executable, hook_dst, flags), "timeout": 10}]}]}}))
            cred = SimpleNamespace(user=None, withdraw=lambda *a, **kw: None, present=lambda: [], pipe=("X", b"t"),
                                   open_pipe=lambda: ("X", os.pipe()[0]))
            return {"HOME": h, "GEMINI_CLI_HOME": os.path.join(h, ".gemini")}, [os.path.join(cfg_d, "hooks.json")], cred
        if cli == "claude":
            rfd, wfd = os.pipe()
            os.write(wfd, b"tok")
            os.close(wfd)
            os.close(rfd)
            def open_pipe():
                r, w = os.pipe()
                os.write(w, b"tok")
                os.close(w)
                return "CLAUDE_CODE_OAUTH_TOKEN_FILE_DESCRIPTOR", r
            cred = SimpleNamespace(user=None, withdraw=lambda *a, **kw: None, present=lambda: [],
                                   pipe=("CLAUDE_CODE_OAUTH_TOKEN_FILE_DESCRIPTOR", b"tok"), open_pipe=open_pipe)
            return {"HOME": os.path.join(box, "home")}, [], cred
        cred = SimpleNamespace(user=None, withdraw=lambda *a, **kw: None, present=lambda: [])
        return {"CODEX_HOME": os.path.join(box, "home", ".codex")}, [], cred

    def _stub_event(self, path):
        for line in Path(path).read_text().splitlines():
            d = json.loads(line)
            if d.get("type") == "stub":
                return d
        raise AssertionError("no stub event in %s" % path)

    def test_reviewer_and_code_review_both_vendors_prompt_readonly_and_receipt(self):
        intent = self.root / "intent.md"
        intent.write_text("Add function must add, not subtract.\n")
        for role in ("reviewer", "code-review"):
            with self.subTest(role=role):
                FakeBox.seen = []
                rc, run_dir, out = self._run_read(role=role, arms="codex,antigravity", intent=intent)
                self.assertEqual(rc, 0, out)
                want_prompt = vr.read_prompt(role, base="base", wt=".", intent=intent.read_text())

                # Both arms got the exact identical production role prompt, never PAPER.
                agy_ev = self._stub_event(run_dir / "read" / "antigravity" / "agy.jsonl")
                codex_ev = self._stub_event(run_dir / "read" / "codex" / "codex-events.jsonl")
                self.assertEqual(agy_ev["prompt"], want_prompt)
                self.assertEqual(codex_ev["prompt"], want_prompt)
                self.assertNotIn("1. Recommendation", agy_ev["prompt"])
                self.assertNotIn("How you deliver:", agy_ev["prompt"])

                # Both arms saw the exact two-commit diff (feat vs base, not later_main.txt) and stripped vendor configs.
                for ev in (agy_ev, codex_ev):
                    self.assertEqual(sorted(ev["diff"]), ["app.py", "extra.py"])
                    self.assertEqual(ev["status"], "")
                    self.assertFalse(ev["codex_dir"])
                    self.assertFalse(ev["mcp_file"])

                # Read-only enforcement on both arms:
                self.assertIn("--read-only", codex_ev["argv"])
                self.assertNotIn("--web", codex_ev["argv"])
                self.assertNotIn("--review", codex_ev["argv"])
                self.assertIn("--read-only", agy_ev["hook_cmd"])
                self.assertEqual(agy_ev["write_decision"], "deny")
                self.assertEqual(agy_ev["read_decision"], "allow")
                self.assertEqual(agy_ev["web_decision"], "deny")
                agy_box = next(x for x in FakeBox.seen if x["cli"] == "agy")
                self.assertTrue(agy_box["review"])
                self.assertIsNone(agy_box["broker"])
                self.assertFalse(agy_box["research"])
                self.assertEqual(agy_box["extra"].get("GIT_OPTIONAL_LOCKS"), "0")
                self.assertTrue(any(p.endswith("/box/copy/") for p in agy_box["ro"]), agy_box["ro"])

                # Boxes cleaned up, reports saved, receipt complete.
                self.assertFalse((run_dir / "read" / "antigravity" / "box").exists())
                self.assertFalse((run_dir / "read" / "codex" / "box").exists())
                state = json.loads((run_dir / "run.json").read_text())
                self.assertEqual((state["kind"], state["role"], state["read_only"]), ("read", role, True))
                self.assertEqual((state["commit"], state["base"]), (self.feat_sha, self.base_sha))
                self.assertEqual(Path(state["arms"]["codex"]["report"]).read_text(), "NO_FINDINGS\nSources read: app.py")
                self.assertEqual(Path(state["arms"]["antigravity"]["report"]).read_text(), "NO_FINDINGS")

                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    self.assertEqual(c.cmd_receipt(SimpleNamespace(run=str(run_dir), json=False)), 0)
                receipt = buf.getvalue()
                self.assertIn("Completion: **complete** — 2 arms answered (%s)." % role, receipt)
                self.assertIn("Role `%s`, commit %s against base %s of demo (read-only)." % (
                    role, self.feat_sha[:12], self.base_sha[:12]), receipt)
                self.assertIn("`.codex/config.toml`", receipt)

                # examine and redo refuse a `read` run dir.
                with self.assertRaises(c.Refused):
                    c.cmd_examine(SimpleNamespace(run=str(run_dir), draft=str(intent), draft_from=None, arms=None,
                                                  research=False, approved=None, timeout=60, json=False))
                with self.assertRaises(c.Refused):
                    c.cmd_redo(SimpleNamespace(run=str(run_dir), arms="codex", check=False, research=False,
                                               approved=None, timeout=60, json=False))

    def test_verifier_role_sends_findings_and_claude_arm_drops_write_tools(self):
        findings = self.root / "findings.md"
        findings.write_text("1. S2 · app.py:2 — add() subtracts instead of adds\n")
        rc, run_dir, out = self._run_read(role="verifier", arms="codex,antigravity,opus", findings=findings)
        self.assertEqual(rc, 0, out)
        want_prompt = vr.read_prompt("verifier", base="base", wt=".", items=findings.read_text())
        codex_ev = self._stub_event(run_dir / "read" / "codex" / "codex-events.jsonl")
        agy_ev = self._stub_event(run_dir / "read" / "antigravity" / "agy.jsonl")
        claude_ev = self._stub_event(run_dir / "read" / "opus" / "claude.jsonl")
        self.assertEqual(codex_ev["prompt"], want_prompt)
        self.assertEqual(agy_ev["prompt"], want_prompt)
        self.assertEqual(claude_ev["prompt"], want_prompt)
        self.assertEqual(claude_ev["agent"], "code-read-arm")
        for forbidden in ("Write", "Edit", "WebFetch", "WebSearch"):
            self.assertNotIn(forbidden, claude_ev["tools"])
        claude_box = next(x for x in FakeBox.seen if x["cli"] == "claude")
        self.assertTrue(any(p.endswith("/box/copy/") for p in claude_box["ro"]))

    def test_read_check_and_single_arm_receipt_and_default_vendor_arms(self):
        rc, run_dir, out = self._run_read(role="reviewer", arms=None, check=True, as_json=True)
        self.assertEqual(rc, 0, out)
        self.assertFalse(run_dir.exists(), "--check makes no run dir")
        data = json.loads(out)
        self.assertEqual((data["check"], data["kind"], data["role"]), (True, "read", "reviewer"))
        self.assertEqual(sorted(data["arms"]), ["antigravity", "codex"])
        self.assertEqual(sorted(data["ready"]), ["antigravity", "codex"])

        rc2, run_dir2, _ = self._run_read(role="code-review", arms="codex")
        self.assertEqual(rc2, 0)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            c.cmd_receipt(SimpleNamespace(run=str(run_dir2), json=False))
        self.assertIn("Completion: **complete** — 1 arm answered (code-review).", buf.getvalue())

    def test_an_incomplete_answer_is_a_failed_arm_with_its_report_kept(self):
        said = "INCOMPLETE: could not run git diff"
        with patch.dict(os.environ, {"STUB_READ_ANSWER": said}):
            rc, run_dir, out = self._run_read(arms="antigravity")
            self.assertEqual(rc, 1, out)
            self.assertIn(said, out)
            rc2, both, _ = self._run_read(arms="codex,antigravity")
        self.assertEqual(rc2, 0)   # one arm answered: the verb's own exit, the receipt says the rest
        for d in (run_dir, both):
            arm = json.loads((d / "run.json").read_text())["arms"]["antigravity"]
            self.assertEqual(arm["state"], "failed")
            self.assertIn("coverage incomplete", arm["why"])
            self.assertEqual(Path(arm["report"]).read_text(), said)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                c.cmd_receipt(SimpleNamespace(run=str(d), json=False))
            self.assertIn("Completion: **incomplete**", buf.getvalue())

    def test_a_report_outside_its_roles_format_is_a_limitation(self):
        head = "app.py:2 — [S2] wrong sign\nverdict: WRONG\nclass: A\nevidence: read\n"
        two = self.root / "two.md"
        two.write_text("1. S2 · app.py:2 — a\n\n2. S? · app.py:3 — b\n")
        other = self.root / "other.md"   # recorded rounds number their items this way too
        other.write_text("1. [S2] app.py:2 — a\n\n2) app.py:3 — b\n")
        odd = "the findings list does not parse: "
        for role, said, why, items in ((*row, None)[:4] for row in (
            ("reviewer", "I will now look at the callers.", "no verdict or NO_FINDINGS"),
            ("reviewer", head, None),
            ("code-review", "Looks fine to me.", "no JSON findings list or NO_FINDINGS"),
            ("code-review", "[]", None),
            ("code-review", "NO_FINDINGS", None),
            ("code-review", '[{"file": "a.py", "line": 1, "summary": ["x"]}]', odd + "AttributeError"),
            ("code-review", '[{"file": "a.py", "line": Infinity, "summary": "x"}]', odd + "OverflowError"),
            ("verifier", head, "1 of at least 2 verdicts", two),
            ("verifier", head, "1 of at least 2 verdicts", other),
            ("verifier", head + "\n" + head, None, two),
        )):
            with self.subTest(role=role, said=said), patch.dict(os.environ, {"STUB_READ_ANSWER": said}):
                rc, run_dir, out = self._run_read(role=role, arms="antigravity", findings=items)
                self.assertEqual(rc, 0, out)
                state = json.loads((run_dir / "run.json").read_text())
                arm = state["arms"]["antigravity"]
                self.assertEqual((arm["state"], arm.get("off_format")), ("ok", why))
                self.assertEqual("not in the role's format" in out, bool(why), out)
                self.assertEqual(Path(arm["report"]).read_text().strip(), said.strip())
                done, text = c.completion(state)
                self.assertEqual(done, "complete with limitation" if why else "complete")
                self.assertIn(why or "1 arm answered", text)

    def test_an_unreadable_input_file_is_refused_not_a_traceback(self):
        f = self.root / "gone.md"
        f.write_text("1. S2 · app.py:2 — bug\n")
        for flag, kw in (("--findings", {"role": "verifier", "findings": f}), ("--intent", {"intent": f})):
            # root reads a mode 000 file, so the open itself is refused here
            with self.subTest(flag=flag), patch.object(c, "open", create=True, side_effect=PermissionError(13, "Permission denied")):
                with self.assertRaisesRegex(c.Refused, "%s .*gone.md does not read .Permission denied" % flag):
                    c.prompt_text(str(kw.get("findings") or kw["intent"]), flag)

    def test_a_vendorreview_that_does_not_load_is_refused(self):
        for n, body in enumerate(("import re\nre.nothing_here\n", "def broken(:\n")):
            bad = self.root / ("bad%d" % n) / "vendorreview.py"
            bad.parent.mkdir()
            bad.write_text(body)
            with self.subTest(body=body), patch.dict(sys.modules), patch.object(c, "vendorreview_bin", return_value=str(bad)):
                sys.modules.pop("council_vendorreview", None)
                with self.assertRaisesRegex(c.Refused, "does not load"):
                    c._vendorreview()

    def test_an_undenied_agy_write_fails_the_arm(self):
        with patch.dict(os.environ, {"STUB_READ_WROTE": "1"}):
            rc, run_dir, out = self._run_read(arms="antigravity")
        self.assertEqual(rc, 1, out)
        arm = json.loads((run_dir / "run.json").read_text())["arms"]["antigravity"]
        self.assertEqual(arm["state"], "failed")
        self.assertIn("read-only mode", arm["why"])

    def test_an_arm_on_its_own_user_may_read_the_copy_with_git(self):
        def stop(*a, **kw):
            raise c.Refused("stopped before the CLI")
        self._run_read(arms="antigravity,opus", user="arm-u", stubs=[patch.object(c, "run_cli", side_effect=stop)])
        self.assertEqual(sorted(x["cli"] for x in FakeBox.seen), ["agy", "claude"])
        for x in FakeBox.seen:
            self.assertEqual(x["extra"].get("GIT_CONFIG_PARAMETERS"),
                             "'safe.directory'='%s'" % os.path.join(x["box"], "copy"), x["cli"])

    def test_an_older_core_or_wharf_runs_is_refused_in_every_mode(self):
        def old_arm_home(cli, box, cfg=None, token_env=None, until=None, research=False, source_home=None):
            raise AssertionError("no arm starts on an older core")
        for mode, want in (("check", 1), ("dry", 3), (None, 1)):
            with self.subTest(mode=mode or "read"):
                rc, run_dir, out = self._run_read(arms="antigravity", as_json=True, **({mode: True} if mode else {}),
                                                  stubs=[patch.object(c.fence, "arm_home", old_arm_home)])
                self.assertEqual(rc, want, out)
                arm = json.loads(out)["arms"]["antigravity"]
                self.assertEqual(arm["state"], "refused")
                self.assertIn("the core predates council read", arm["why"])
        old = self.root / "no-read-prompt.py"
        old.write_text("def complete(text):\n    return text\n")
        # a second load runs into the module already there, whose read_prompt would stay: a process of its own has none
        with patch.dict(sys.modules), self.assertRaisesRegex(c.Refused, "predates council read"):
            sys.modules.pop("council_vendorreview", None)
            self._run_read(arms="antigravity", stubs=[patch.object(c, "vendorreview_bin", return_value=str(old))])

    def test_a_claude_arm_without_bash_is_refused_naming_the_connector(self):
        with patch.dict(os.environ, {"STUB_CONNECTOR": "1"}):
            rc, run_dir, out = self._run_read(arms="opus")
        self.assertEqual(rc, 1, out)
        arm = json.loads((run_dir / "run.json").read_text())["arms"]["opus"]
        self.assertEqual(arm["state"], "refused")
        self.assertIn("Gmail", arm["why"])
        self.assertFalse((run_dir / "read" / "opus" / "claude.jsonl").exists(), "the arm never started")

    def test_a_commit_the_base_holds_is_refused_before_any_arm(self):
        git(self.repo, "merge", "-q", "--no-edit", "feat")
        for base, ok in (("main", False), (self.base_sha, True)):
            for mode in ("check", "dry"):
                with self.subTest(base=base, mode=mode):
                    args = read_args(self.repo, commit="feat", base=base, **{mode: True})
                    env = {"CLAUDE_REPOS_JSON": str(self.reg), "COUNCIL_TMP": str(self.runs)}
                    with patch.dict(os.environ, env), contextlib.redirect_stdout(io.StringIO()):
                        if ok:
                            c.cmd_read(args)
                        else:
                            with self.assertRaisesRegex(c.Refused, "nothing to review"):
                                c.cmd_read(args)

    def test_refusals(self):
        findings = self.root / "findings.md"
        findings.write_text("1. S2 · app.py:2 — bug\n")
        empty = self.root / "empty.md"
        empty.write_text("   \n")
        cred_file = self.root / "cred.md"
        cred_file.write_text("item citing " + "sk-" + "ant-oat01-STANDINSTANDINSTANDIN\n")

        with patch.dict(os.environ, {"CLAUDE_REPOS_JSON": str(self.reg), "COUNCIL_TMP": str(self.runs)}):
            # Verifier without --findings, or empty, or with credential shape
            with self.assertRaises(c.Refused):
                c.cmd_read(read_args(self.repo, role="verifier", findings=None))
            with self.assertRaises(c.Refused):
                c.cmd_read(read_args(self.repo, role="verifier", findings=empty))
            with self.assertRaises(c.Refused):
                c.cmd_read(read_args(self.repo, role="verifier", findings=cred_file))
            # Discovery role WITH --findings
            for role in ("reviewer", "code-review"):
                with self.assertRaises(c.Refused):
                    c.cmd_read(read_args(self.repo, role=role, findings=findings))
            # --intent with credential shape
            with self.assertRaises(c.Refused):
                c.cmd_read(read_args(self.repo, role="reviewer", intent=cred_file))
            # Bad --commit / --base / --role / --arms
            with self.assertRaises(c.Refused):
                c.cmd_read(read_args(self.repo, commit="no-such-ref"))
            with self.assertRaises(c.Refused):
                c.cmd_read(read_args(self.repo, base="no-such-base"))
            with self.assertRaises(c.Refused):
                c.cmd_read(read_args(self.repo, role="paper"))
            with self.assertRaises(c.Refused):
                c.cmd_read(read_args(self.repo, arms="codex,codex"))
            # Unattended --approved
            with patch.dict(os.environ, {"REGATTA_UNATTENDED": "dispatch"}):
                with self.assertRaises(c.Refused):
                    c.cmd_read(read_args(self.repo, approved=["openai=yes"]))
            # A findings or intent file that is not UTF-8
            latin = self.root / "latin.md"
            latin.write_bytes(b"1. S2 app.py:2 caf\xe9\n")
            with self.assertRaisesRegex(c.Refused, "--findings .* is not UTF-8"):
                c.cmd_read(read_args(self.repo, role="verifier", findings=latin))
            with self.assertRaisesRegex(c.Refused, "--intent .* is not UTF-8"):
                c.cmd_read(read_args(self.repo, intent=latin))
            # A vendorreview.py whose own import is missing (an older plugin beside this one)
            old = self.root / "old-vendorreview.py"
            old.write_text("import regatta_no_such_module\n")
            with patch.object(c, "vendorreview_bin", return_value=str(old)):
                with self.assertRaisesRegex(c.Refused, "regatta_no_such_module"):
                    c.cmd_read(read_args(self.repo))
            # Missing vendorreview.py
            with patch.object(c, "vendorreview_bin", return_value=None):
                with self.assertRaises(c.Refused):
                    c.cmd_read(read_args(self.repo))
            # Confidential repo refused EVEN with a council allowlist (R8)
            conf_reg = self.root / "conf-repos.json"
            conf_reg.write_text(json.dumps({
                "repos": {"demo": {"path": str(self.repo)}},
                "scopes": {"priv": {"confidential": True, "repos": ["demo"],
                                    "council": {"codex": "acct-a", "antigravity": "acct-a"}}},
            }))
            with patch.dict(os.environ, {"CLAUDE_REPOS_JSON": str(conf_reg)}):
                with self.assertRaises(c.Refused):
                    c.cmd_read(read_args(self.repo))
            # Torn scope registry
            torn_reg = self.root / "torn-repos.json"
            torn_reg.write_text("{not json")
            with patch.dict(os.environ, {"CLAUDE_REPOS_JSON": str(torn_reg)}):
                with self.assertRaises(c.Refused):
                    c.cmd_read(read_args(self.repo))
            # .env only in base (deleted in commit) refused by --check
            env_repo = self.root / "envrepo"
            env_repo.mkdir()
            (env_repo / "AGENTS.md").write_text("# env\n")
            (env_repo / ".env").write_text("A=1\n")
            git(env_repo, "init", "-q", "-b", "main")
            git(env_repo, "add", "-A")
            git(env_repo, "commit", "-qm", "with env")
            git(env_repo, "checkout", "-qb", "clean")
            git(env_repo, "rm", "-q", ".env")
            git(env_repo, "commit", "-qm", "drop env")
            git(env_repo, "checkout", "-q", "main")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = c.cmd_read(read_args(env_repo, commit="clean", base="main", check=True, as_json=True))
            self.assertEqual(rc, 1)
            j = json.loads(buf.getvalue())
            self.assertIn(".env (base)", j["arms"]["codex"]["why"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
