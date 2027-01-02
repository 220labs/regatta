"""Launcher lineage with scratch environments and stand-in children; no live sessions."""
import ast
import contextlib
import io
import itertools
import json
import os
from pathlib import Path
import re
import shlex
import signal
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

SANDBOX = tempfile.TemporaryDirectory(prefix="launched-by-")
ENV = patch.dict(os.environ, {"REGATTA_CONFIG": SANDBOX.name, "HOME": SANDBOX.name})
ENV.start()

B = Path(__file__).resolve().parents[1] / "bin"
CORE = B.parents[1] / "regatta/hooks"
sys.path.insert(0, str(CORE))
sys.path.insert(0, str(B))
sys.path.insert(0, str(B.parent / "lib"))
sys.path.insert(0, str(B / "harness_adapters"))
import common  # noqa: E402
import codex  # noqa: E402
import agy  # noqa: E402
import session_lineage  # noqa: E402

KEY = "SESSIONPIPE_LAUNCHED_BY"


def functions(path, *names, **namespace):
    """Load pure launcher functions without starting their command-line tools."""
    tree = ast.parse(path.read_text())
    tree.body = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    assert len(tree.body) == len(names)
    namespace.setdefault("session_lineage", session_lineage)
    exec(compile(tree, str(path), "exec"), namespace)
    return SimpleNamespace(**namespace)


def nested_functions(path, *names, **namespace):
    tree = ast.parse(path.read_text())
    tree.body = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name in names]
    assert len(tree.body) == len(names)
    namespace.setdefault("session_lineage", session_lineage)
    exec(compile(tree, str(path), "exec"), namespace)
    return SimpleNamespace(**namespace)


@contextlib.contextmanager
def older_core():
    names = ("session_launch_env", "session_launch_env_into", "session_launched_by", "SESSION_CALLER_IDS", "scope_crossing", "vendor_unplaced")
    saved = {name: getattr(common, name) for name in names}
    try:
        for name in names:
            delattr(common, name)
        yield
    finally:
        for name, value in saved.items():
            setattr(common, name, value)


class LaunchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.queue = common.load_source("launch_test_queue", str(B / "dispatch-queue"))

    def test_older_core_shared_fallback_resets_identity_without_metadata(self):
        base = {key: "parent" for key in session_lineage.CALLER_KEYS}
        base.update(PATH="/bin", DISPATCH_LAUNCHED_BY="codex:parent", SESSIONPIPE_LAUNCHED_BY="codex:stale")
        for core in (None, SimpleNamespace()):
            with self.subTest(core=core):
                self.assertEqual(session_lineage.launch_env(core, base, launcher="codex:explicit"), {"PATH": "/bin"})
                self.assertEqual(session_lineage.launched_by(core, "codex", "parent"), "")
                self.assertEqual(session_lineage.caller_ids(core), ())
        self.assertEqual(base[KEY], "codex:stale")

    def test_older_core_vendor_adapters_still_build_child_environment(self):
        with older_core(), patch.object(codex, "_core", return_value=common), \
                patch.dict(os.environ, {KEY: "codex:stale", "DISPATCH_LAUNCHED_BY": "codex:parent",
                                        "CLAUDE_CODE_SESSION_ID": "caller", "PATH": "/bin"}, clear=True):
            for env in (codex.child_env(child_id="child"), agy._child_env(child_id="child")):
                self.assertNotIn(KEY, env)
                self.assertNotIn("DISPATCH_LAUNCHED_BY", env)
                self.assertNotIn("CLAUDE_CODE_SESSION_ID", env)
                self.assertEqual(env["PATH"], "/bin")

    def test_older_core_autofinish_and_pickup_still_prepare_children(self):
        class Captured(BaseException):
            pass

        start = functions(B / "autofinish-run", "start", common=common, os=os,
                          read_state=Mock(side_effect=Captured))
        transport = functions(B / "autofinish-run", "start_env", common=common, os=os,
                              KEEP_CLAUDE=(), DROP_DISPATCH=(), DROP_JOB=(), DROP_MARK=())
        calls = []
        pickup = functions(B / "pickup", "open_in_terminal", launcher_into=lambda cwd: None, common=common, os=os,
                           _open_in_terminal=lambda cwd, argv, env: calls.append((argv, env)))
        ship = functions(B / "wharf", "session_launcher", SESSION_ID=re.compile("x"), core=lambda: common, os=os,
                         skipper=lambda *a: "holder")
        with older_core(), patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": "parent", KEY: "codex:stale"}, clear=True):
            for sid in (None, "parent"):
                tree = SimpleNamespace()
                with self.assertRaises(Captured):
                    start.start(tree, SimpleNamespace(session=sid, launcher=None))
                self.assertEqual(tree.launched_by, "")
                tree.runlog = "log"
                env = transport.start_env(tree)
                self.assertNotIn(KEY, env)
                self.assertNotIn("CLAUDE_CODE_SESSION_ID", env)
                self.assertEqual(env["DISPATCH_LAUNCHED_BY"], "")
            pickup.open_in_terminal(".", ["claude", "--resume", "child"])
            self.assertEqual(calls[0][0], ["env", "-u", KEY, "claude", "--resume", "child"])
            self.assertEqual(ship.session_launcher({"meta": {}}, "ship", "."), "")

    def test_protocol_ids_and_self_links(self):
        for sid in ("a", "A.z_9:-", "x" * 128):
            self.assertEqual(common.session_launched_by("claude-code", sid), "claude-code:" + sid)
        for sid in ("", "x" * 129, "a b", "a/b", "a\n", "é", None):
            self.assertEqual(common.session_launched_by("claude-code", sid), "")
        self.assertEqual(common.session_launched_by("bad:name", "id"), "")
        for harness in ("9codex", "-", "Acode", "x" * 41):
            self.assertEqual(common.session_launched_by(harness, "id"), "")
        for harness in ("a", "a0-b", "x" * 40):
            self.assertEqual(common.session_launched_by(harness, "id"), harness + ":id")
        self.assertEqual(common.session_launched_by("codex", "id", child_harness="codex", child_id="id"), "")
        self.assertEqual(common.session_launched_by("codex", "id", subagent=True), "")
        self.assertEqual(common.session_launched_by("codex", "id", child_harness="claude-code", child_id="id"), "codex:id")

    def test_nearest_caller_and_no_caller(self):
        original = {KEY: "codex:grandparent", "PATH": "/bin"}
        self.assertNotIn(KEY, common.session_launch_env(original))
        self.assertEqual(original[KEY], "codex:grandparent")
        for var, harness in (("CLAUDE_CODE_SESSION_ID", "claude-code"), ("CODEX_THREAD_ID", "codex"),
                             ("AGY_SESSION_ID", "antigravity"),
                             ("ANTIGRAVITY_CONVERSATION_ID", "antigravity")):   # the id agy itself exports
            env = common.session_launch_env(dict(original, **{var: "parent"}))
            self.assertEqual(env[KEY], harness + ":parent")
            self.assertEqual(env["PATH"], "/bin")
        self.assertNotIn(KEY, common.session_launch_env({"REGATTA_BUILD_AGENT": "codex", "CLAUDE_CODE_SESSION_ID": "synthetic"}))
        self.assertNotIn(KEY, common.session_launch_env(original, launcher="bad"))
        self.assertNotIn(KEY, common.session_launch_env(original, launcher="codex:parent", subagent=True))
        self.assertNotIn("CODEX_THREAD_ID", common.session_launch_env({"CODEX_THREAD_ID": "parent"}))
        self.assertNotIn("ANTIGRAVITY_CONVERSATION_ID",
                         common.session_launch_env({"ANTIGRAVITY_CONVERSATION_ID": "parent"}))

    def test_dispatch_capture_before_transport(self):
        source = (B / "dispatch").read_text()
        capture = source[source.index('launch = launchsk = launchown = ""\nif common'):source.index('out["launchby"] = launch')]
        for env, expected in (({}, ""), ({KEY: "codex:old"}, ""),
                              ({"CLAUDE_CODE_SESSION_ID": "parent"}, "claude-code:parent"),
                              ({"DISPATCH_SKIPPER": "skipper"}, "claude-code:skipper"),
                              ({"DISPATCH_SKIPPER": "skipper", "DISPATCH_SKIPPER_HARNESS": "codex"}, "codex:skipper"),
                              ({"DISPATCH_LAUNCHED_BY": "codex:carried"}, "codex:carried"),
                              ({"DISPATCH_LAUNCHED_BY": "claude-code:explicit", "CODEX_THREAD_ID": "inherited"}, "claude-code:explicit"),
                              ({"DISPATCH_LAUNCHED_BY": "bad value"}, "")):
            ns = {"common": common, "os": os, "session_lineage": session_lineage}
            with patch.dict(os.environ, env, clear=True):
                exec(capture, ns)
            self.assertEqual(ns["launch"] or ns["launchsk"], expected)
        # an older core without the helper: no launcher, and the block still ends (dispatch prints its other keys)
        ns = {"common": SimpleNamespace(), "os": os, "session_lineage": session_lineage}
        exec(capture, ns)
        self.assertEqual(ns["launch"] or ns["launchsk"], "")

    def test_skipper_fallback_at_the_put_only(self):
        # a fire (its plist, a queue claim, the peer's end) reads what its put captured, an explicit "" included,
        # so the skipper its entry carries never stands in for a launcher the put said there was none of
        source = (B / "dispatch").read_text()
        start = source.index("launchfire=")
        lines = source[start:source.index("\n", source.index("\n", start) + 1)]
        for label, fromq, hop, expected in (("", "", "", "claude-code:skipper"), ("job", "", "", ""),
                                            ("", "q1", "", ""), ("", "", "peer", ""), ("", "", "lander", "claude-code:skipper")):
            script = "launchby=; launchsk=claude-code:skipper; fromq=%s; pin_hop=%s\n%s\nprintf '%%s' \"$launchby\"" % (
                shlex.quote(fromq), shlex.quote(hop), lines)
            env = {"PATH": os.environ["PATH"]}
            if label:
                env["DISPATCH_LABEL"] = label
            result = subprocess.run(["/bin/bash", "-c", script], capture_output=True, text=True, env=env, timeout=15)
            self.assertEqual(result.stdout, expected, (label, fromq, hop, result.stderr))

    def test_explicit_no_launcher_crosses_to_a_peer(self):
        source = (B / "dispatch").read_text()
        start = source.index('skenv=""; for v in $SKIPPER_ENV')
        block = source[start:source.index("# a host the caller typed", start)]
        for launcher, given, expected in (("", "DISPATCH_LAUNCHED_BY=; ", "DISPATCH_LAUNCHED_BY= "), ("", "", ""),
                                          ("codex:parent", "", "DISPATCH_LAUNCHED_BY=codex:parent ")):
            script = given + "launchby=%s; skipper=sk-1; SKIPPER_ENV='launchby:DISPATCH_LAUNCHED_BY skipper:DISPATCH_SKIPPER'\n%s\n" \
                "eval \"$skenv env\"" % (launcher, block)
            result = subprocess.run(["/bin/bash", "-c", script], capture_output=True, text=True, env={"PATH": os.environ["PATH"]}, timeout=15)
            peer = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
            self.assertEqual(peer["DISPATCH_SKIPPER"], "sk-1", result.stderr)
            self.assertEqual("".join("%s=%s " % kv for kv in peer.items() if kv[0] == "DISPATCH_LAUNCHED_BY"), expected)

    def test_dispatch_runner_child_and_queue_transport(self):
        source = (B / "dispatch").read_text()
        shell = "\n".join(re.search(r"^" + n + r"\(\).*?^}", source, re.M | re.S)[0]
                          for n in ("run_env", "runner_text", "queue_args"))
        for launcher, child, expected in (("codex:parent", "child", "codex:parent"), ("", "child", ""),
                                           ("claude-code:child", "child", ""), ("codex:bad/id", "child", "")):
            with tempfile.TemporaryDirectory() as tmp:
                script = shell + "\n" + "\n".join([
                    "here=" + shlex.quote(str(B.parent)), "core=" + shlex.quote(str(CORE)), "launchby=" + shlex.quote(launcher),
                    "sid=" + child, "start=0; bg=; chain=(); tools=(); denied=(); sargs=(); chrome=()",
                    "hpf_env() { :; }", "CL=(" + shlex.quote(sys.executable) + " -c 'import os; print(os.environ.get(\"" + KEY + "\", \"\"))')",
                    "run_env rc >/dev/null", "runner_text prompt " + shlex.quote(tmp) + " name " + shlex.quote(tmp + "/pid") + " > " + shlex.quote(tmp + "/runner"),
                    "/bin/bash " + shlex.quote(tmp + "/runner"),
                    'SKIPPER_ENV="launchby:DISPATCH_LAUNCHED_BY"; depth=1; prio=normal; qa=()',
                    'queue_args; printf "%s\\n" "${qa[@]}"',
                ])
                result = subprocess.run(["/bin/bash", "-c", script], capture_output=True, text=True,
                                        env=dict(os.environ, **{KEY: "claude-code:stale"}), timeout=15)
                self.assertEqual(result.returncode, 0, result.stderr)
                lines = result.stdout.splitlines()
                self.assertEqual(lines[0], expected)
                self.assertEqual("DISPATCH_LAUNCHED_BY=" + launcher in lines, bool(launcher))
                env = dict(line.split("=", 1) for line in lines[1:] if line.startswith("DISPATCH_"))
                entry = {"args": [], "env": env}
                if launcher == "codex:bad/id":
                    self.assertIn("DISPATCH_LAUNCHED_BY", self.queue.bad_args(entry))
                else:
                    self.assertIsNone(self.queue.bad_args(entry), "queue_args must emit an entry the queue accepts")

    def test_claude_runner_drops_vendor_marker_for_its_next_launch(self):
        source = (B / "dispatch").read_text()
        shell = "\n".join(re.search(r"^" + n + r"\(\).*?^}", source, re.M | re.S)[0]
                          for n in ("run_env", "runner_text"))
        with tempfile.TemporaryDirectory() as tmp:
            probe = ('import os,sys; sys.path.insert(0,sys.argv[1]); import common; '
                     'assert "REGATTA_BUILD_AGENT" not in os.environ; '
                     'os.environ["CLAUDE_CODE_SESSION_ID"]="real-claude"; '
                     'print(common.session_launch_env(os.environ)["SESSIONPIPE_LAUNCHED_BY"])')
            script = shell + "\n" + "\n".join([
                "here=" + shlex.quote(str(B.parent)), "core=" + shlex.quote(str(CORE)), "launchby=codex:parent; sid=child; start=0; bg=; model=test; effort=high",
                "chain=(DISPATCH_DEPTH=1); tools=(Read); denied=(Write); sargs=(--session-id child); chrome=(); hpf_env() { :; }",
                "CL=(" + shlex.join([sys.executable, "-c", probe, str(CORE)]) + ")",
                "run_env rc >/dev/null", "runner_text prompt " + shlex.quote(tmp) + " name " + shlex.quote(tmp + "/pid") + " > " + shlex.quote(tmp + "/runner"),
                "/bin/bash " + shlex.quote(tmp + "/runner"),
            ])
            result = subprocess.run(["/bin/bash", "-uc", script], capture_output=True, text=True, timeout=15,
                                    env=dict(os.environ, REGATTA_BUILD_AGENT="codex", CODEX_THREAD_ID="outer"))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), "claude-code:real-claude")

    def test_headless_probe_without_a_known_child_id(self):
        source = (B / "dispatch").read_text()
        setup = re.search(r"^run_env\(\).*?^}", source, re.M | re.S)[0]
        start = source.index('    if [ "$headless" = 1 ]; then', source.index('    probe_prompt="reply with the single word ok"'))
        body = source[source.index("\n", start) + 1:source.index("\n    fi", start)]
        probe = ('import os,json; print(json.dumps({"launcher":os.environ.get("SESSIONPIPE_LAUNCHED_BY"), '
                 '"vendor":os.environ.get("REGATTA_BUILD_AGENT")}))')
        for launcher in ("codex:parent", ""):
            with tempfile.TemporaryDirectory() as tmp:
                script = setup + "\n" + "\n".join([
                    "here=" + shlex.quote(str(B.parent)), "unset sid; core=" + shlex.quote(str(CORE)), "launchby=" + shlex.quote(launcher),
                    "repo=" + shlex.quote(tmp), "bg=; probe_prompt=ok; model=test; tools=(Read); denied=(Write); chrome=()",
                    "CL=(" + shlex.join([sys.executable, "-c", probe]) + ")", body,
                ])
                result = subprocess.run(["/bin/bash", "-uc", script], capture_output=True, text=True, timeout=15,
                                        env=dict(os.environ, REGATTA_BUILD_AGENT="codex", **{KEY: "codex:stale"}))
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertNotIn("unbound variable", result.stderr)
                child = json.loads(next(line for line in result.stdout.splitlines() if line.startswith("{")))
                self.assertEqual(child, {"launcher": launcher or None, "vendor": None})

    def test_supervisor_installs_only_its_own_native_identity(self):
        tree = ast.parse((B / "run-vendor").read_text())
        caller = next(n for n in ast.walk(tree) if isinstance(n, ast.Assign)
                      and any(isinstance(t, ast.Name) and t.id == "env" for t in n.targets)
                      and "session_lineage.caller_keys" in ast.unparse(n.value))
        statements = [n for n in ast.walk(tree) if isinstance(n, (ast.Assign, ast.Expr))
                      and caller.lineno <= n.lineno <= caller.lineno + 4]
        for (cli, key), modern in itertools.product((("codex", "CODEX_THREAD_ID"), ("antigravity", "AGY_SESSION_ID")), (True, False)):
            state = {"repo": "repo"}
            core = SimpleNamespace(host_name=lambda: "laptop")
            if modern:
                core.SESSION_CALLER_IDS = common.SESSION_CALLER_IDS
            ns = dict(os=os, v=SimpleNamespace(session_lineage=session_lineage, common=core),
                      a=SimpleNamespace(cli=cli), routing=set(), sid="synthetic", state=state)
            with patch.dict(os.environ, {"CODEX_THREAD_ID": "outer-codex", "AGY_SESSION_ID": "outer-agy"}, clear=True):
                exec(compile(ast.Module(body=statements, type_ignores=[]), "supervisor-env", "exec"), ns)
            self.assertNotIn(KEY, common.session_launch_env(ns["env"]))
            m = nested_functions(B / "run-vendor", "thread", state=state, env=ns["env"],
                                 a=ns["a"], state_lock=threading.Lock(), save_state=Mock(), turn_began=Mock())
            m.thread("native-builder")
            self.assertEqual(ns["env"][key], "native-builder")
            self.assertEqual(common.session_launch_env(ns["env"])[KEY], cli + ":native-builder")
            self.assertEqual([k for _, k in common.SESSION_CALLER_IDS if ns["env"].get(k) and k != "CLAUDE_CODE_SESSION_ID"], [key])

    def test_reviews_reformats_and_verifiers_name_the_builder(self):
        import vendorreview as vr
        import vendorlib as vendor

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            gate = root / "bin/review-gate"
            agents = root / "agents"
            agents.mkdir()
            for name in ("reviewer-high", "code-reviewer"):
                (agents / (name + ".md")).write_text("fixture review")
            captured = []
            replies = iter(("a prose report", "NO_FINDINGS", "a prose list", "[]", "verified"))
            role = {"site": "vendor.review", "provider": "antigravity", "model": "test", "effort": "high", "fallback": "other"}

            def rows(text):
                with contextlib.suppress(ValueError):
                    return json.loads(text)

            def turn(*args, **kwargs):
                captured.append(kwargs.get("launcher"))
                return {"last_answer": next(replies), "cost": {}, "effort": "high"}

            def run(argv, **kwargs):
                plan = {"reviewer": {"agent": "reviewer-high"}, "code_review": {"agent": "code-reviewer"}}
                return SimpleNamespace(returncode=0, stdout=json.dumps(plan) if "plan" in argv else "1. S2 · fixture finding\n")

            parser = SimpleNamespace(parse_reviewer=lambda text: ([], text == "NO_FINDINGS"), parse_code_review=rows)
            build = SimpleNamespace(verdicts=lambda text: (1, 0, 0), bar_judge=lambda *a: {"at_bar": 0, "wrong": 0},
                                    where=lambda *a: (None, None, "base"))
            with patch.object(vendor, "preflight", return_value=None), patch.object(vendor, "fence"), \
                    patch.object(vendor, "vendor_home", return_value=contextlib.nullcontext({})), \
                    patch.object(vendor, "turn", side_effect=turn), patch.object(vr, "turn_topic", return_value="fixture"), \
                    patch.object(common, "tool", return_value=gate), \
                    patch.object(common, "load_source", side_effect=lambda name, path: parser if name == "vendor_review_gate" else build), \
                    patch.object(vr.subprocess, "run", side_effect=run):
                vr.review(root, "antigravity", root / "review", role=role, launcher="codex:native-builder")
            # the reviewer and its reformat, the code reviewer and its reformat, the verifier
            self.assertEqual(captured, ["codex:native-builder"] * 5)
            tree = ast.parse((B / "run-vendor").read_text())
            launches = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                        and isinstance(n.func.value, ast.Name) and n.func.value.id == "vendorreview" and n.func.attr == "review"]
            self.assertEqual(len(launches), 1)   # read_round's: a whole round, a narrow one and a replacement's review all go through it
            for launch in launches:
                ns = dict(vendorreview=SimpleNamespace(review=lambda *a, **kw: kw, intent_source=lambda *a: {}), wt=root, cli="antigravity",
                          brief=root / "brief.md", env={}, sid="job",
                          record=root / "record", n=1, main="main", a=SimpleNamespace(cli="codex", origin=""),
                          at=root, name=".review-1", more={},
                          rmodel="test", review_pid=None, role=role, review_thread=None, usage=None, remaining=None, told_intent=lambda: "brief", grant={},
                          v=SimpleNamespace(common=common, session_lineage=session_lineage), state={"conversation": "native-builder"})
                result = eval(compile(ast.Expression(launch), "review-launch", "eval"), ns)
                self.assertEqual(result["launcher"], "codex:native-builder")

    def test_orca_ship_captures_its_skippers_launcher(self):
        class StartReached(BaseException):
            pass

        captured = []

        def start(ctx, req, *args, **kwargs):
            captured.append(req)
            raise StartReached()

        m = nested_functions(B / "wharf", "start_orca", "session_launcher", core=lambda: common, os=os,
                             skipper=lambda *a: "lease-holder", _cache={},
                             harness=lambda: SimpleNamespace(Ctx=lambda: None, Failed=RuntimeError),
                             orca=lambda: SimpleNamespace(_login=lambda *a: (None, {}), start=start), Refused=RuntimeError,
                             blueprintlib=SimpleNamespace(run_of=lambda s: (None, None), remote_host=lambda *a: None))
        ship = SimpleNamespace(bp={"name": "ship", "meta": {"skipper": "scope"}}, pid="ship", repo=Path(SANDBOX.name), here="laptop",
                               worktree=lambda st: (SANDBOX.name, "branch"), worktree_known=lambda *a: True,
                               intent=lambda *a, **kw: ({}, {}), ensure_trusted=Mock())
        with patch.dict(os.environ, {}, clear=True), self.assertRaises(StartReached):
            m.start_orca(ship, {"raw": {}, "id": "step"}, "task", "run", "coord")
        self.assertEqual(captured[0]["launcher"], "claude-code:lease-holder")

    def test_orca_claude_terminal_command_carries_and_resets_lineage(self):
        import orca as oa
        captured = []

        def must(ctx, argv, **kwargs):
            captured.append(shlex.split(argv[argv.index("--command") + 1]))
            return {"handle": "terminal"}

        for launcher, modern in itertools.product(("codex:parent", ""), (True, False)):
            for login in ({}, {"CLAUDE_CONFIG_DIR": "/picked"}, {"CLAUDE_CODE_OAUTH_TOKEN": "/t"}):
                with patch.dict(os.environ, {KEY: "codex:stale", "REGATTA_BUILD_AGENT": "codex"}, clear=True), \
                        patch.object(oa, "_must", side_effect=must), patch.object(oa, "_own"), \
                        patch.object(oa, "_account_tool", return_value="fixture-account"), \
                        (contextlib.nullcontext() if modern else older_core()):
                    oa._login_terminal(None, "path:fixture", "fixture", login, {"launcher": launcher}, label="acct-t")
                argv = captured[-1]
                end = argv.index(sys.executable) if "CLAUDE_CODE_OAUTH_TOKEN" in login else argv.index("claude")
                code = 'import os,json; print(json.dumps([os.environ.get("SESSIONPIPE_LAUNCHED_BY"),os.environ.get("REGATTA_BUILD_AGENT")]))'
                result = subprocess.run(argv[:end] + [sys.executable, "-c", code], capture_output=True, text=True, timeout=5,
                                        env=dict(os.environ, **{KEY: "codex:stale", "REGATTA_BUILD_AGENT": "codex"}))
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(json.loads(result.stdout), [launcher if modern and launcher else None, None])

    @staticmethod
    @contextlib.contextmanager
    def orca_home(caller="parent", **env):
        """A scratch HOME for the adapter's own files, with CALLER's session id in the environment."""
        with tempfile.TemporaryDirectory() as tmp, \
                patch.dict(os.environ, {"HOME": tmp, KEY: "codex:stale", "CLAUDE_CONFIG_DIR": "/callers-login",
                                        "HARNESS_ORCA_SETTINGS": tmp + "/orca-settings.json",
                                        **({"CLAUDE_CODE_SESSION_ID": caller} if caller else {}), **env}, clear=True):
            (Path(tmp) / "orca-settings.json").write_text("{}")
            yield tmp

    @staticmethod
    def orca_calls(state, calls):
        """Orca's CLI for the adapter: STATE its Claude logins, each argv kept in CALLS."""
        def call(ctx, argv, timeout=60):
            calls.append(argv)
            if argv == ["account", "list"]:
                return ({"claude": state}, None) if isinstance(state, dict) else (None, "account list: timed out")
            if argv[:2] == ["terminal", "create"]:
                return {"handle": "term_%d" % len(calls)}, None
            if argv[:2] == ["orchestration", "worker-start"]:
                return {"dispatch": {"id": "child-%d" % len(calls)}}, None
            return {}, None
        return call

    def terminal_env(self, calls):
        """(launcher, config dir, the words after claude) the last terminal of CALLS gives its claude."""
        argv = [c for c in calls if c[:2] == ["terminal", "create"]][-1]
        command = shlex.split(argv[argv.index("--command") + 1])
        at = command.index("claude")
        probe = 'import os,json; print(json.dumps([os.getenv("SESSIONPIPE_LAUNCHED_BY"),os.getenv("CLAUDE_CONFIG_DIR")]))'
        result = subprocess.run(command[:at] + [sys.executable, "-c", probe], capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout) + [command[at + 1:]]

    def test_orca_cli_without_account_captures_caller_and_keeps_selected_login(self):
        import orca as oa
        request = functions(B / "harness", "request", os=os, time=time, prompt_of=lambda args: args["prompt"]).request
        # Claude Code finds the default dir's login only with CLAUDE_CONFIG_DIR unset: System default sets nothing
        for selected, row, expected in ((None, {}, None), ("picked", {}, "/orca/selected login"),
                                        ("picked", {"runsOnSystemDefault": True}, None)):
            with self.subTest(selected=selected, row=row), self.orca_home() as tmp:
                state = {"activeAccountId": "stale", "activeAccountIdsByRuntime": {"host": selected},
                         "systemDefaultHome": tmp + "/.claude",
                         "accounts": [dict({"id": "picked", "home": "/orca/selected login"}, **row)]}
                calls = []
                with patch.object(oa, "_call", side_effect=self.orca_calls(state, calls)):
                    req = request({"prompt": "task", "repo": tmp})
                    self.assertNotIn("launcher", req)
                    login = oa._login(None, req, "claude")
                    self.assertEqual(login, (None, {}))
                    self.assertTrue(oa.start(None, req, "path:" + tmp, "run", "coord", login, title="task")[0])
                self.assertEqual(self.terminal_env(calls), ["claude-code:parent", expected, []])
                self.assertIn("--terminal", calls[-1])
                self.assertNotIn("--agent", calls[-1])

    def test_orca_login_that_does_not_read_starts_natively_without_a_launcher(self):
        import orca as oa
        for state in (None, {"activeAccountId": "gone", "accounts": []}):
            with self.subTest(state=state), self.orca_home():
                calls = []
                with patch.object(oa, "_call", side_effect=self.orca_calls(state, calls)), \
                        contextlib.redirect_stderr(io.StringIO()) as said:
                    did, _, own = oa.start(None, {"prompt": "task"}, "path:x", "run", "coord", (None, {}), title="task")
                self.assertEqual((bool(did), own, len(calls)), (True, None, 2))
                self.assertIn("--agent", calls[-1])
                self.assertIn("no launcher recorded", said.getvalue())
                self.assertIsNone(oa._lineage(did))

    def test_orca_terminal_that_fails_leaves_the_start_to_orca(self):
        import orca as oa
        state = {"activeAccountId": None, "accounts": []}
        for errors, native, closed in (({"create": oa.Refused("terminal create: no such shell (invalid_argument)")}, True, False),
                                       # the request never left: nothing is open there (a later try is not held either)
                                       ({"create": oa.Unsent("terminal create: Could not read Orca runtime metadata at x. "
                                                             "Start the Orca app first. (runtime_unavailable)")}, True, False),
                                       # a terminal may be open there, and its claude running: never Orca's own start beside it
                                       ({"create": "terminal create: timed out after 60 seconds"}, False, False),
                                       ({"create": "terminal create: exit 1: no output"}, False, False),
                                       ({"create": oa.Refused("terminal create: request timed out (runtime_timeout)")}, False, False),
                                       ({"create": None}, False, False),   # ok, and no handle
                                       ({"--terminal": "agent_unconfigured"}, True, True),
                                       ({"--terminal": "agent_unconfigured", "close": "no answer"}, False, True),
                                       ({"--terminal": "worker-start: timed out"}, False, True),
                                       ({"--terminal": "worker-start: timed out", "close": "no answer"}, False, True)):
            with self.subTest(errors=errors), self.orca_home(), patch.object(oa, "START_WAIT", 0):
                calls = []
                # `--terminal` is on worker-start and on the terminal's own read and close: only the first errs
                answer = self.orca_calls(state, calls)

                def call(ctx, argv, timeout=60):
                    res, err = answer(ctx, argv, timeout)
                    word = ("--terminal" if argv[1] == "worker-start" and "--terminal" in argv else argv[1])
                    return (None, errors[word]) if word in errors else (res, err)

                with patch.object(oa, "_call", side_effect=call), contextlib.redirect_stderr(io.StringIO()):
                    did, res, own = oa.start(None, {"prompt": "task", "model": "opus"}, "path:x", "run", "coord",
                                             (None, {}), title="task")
                starts = [c for c in calls if c[:2] == ["orchestration", "worker-start"]]
                self.assertEqual((bool(did), own, bool(starts) and "--agent" in starts[-1]), (native, None, native))
                self.assertEqual(any(c[:2] == ["terminal", "close"] for c in calls), closed)
                if "close" in errors:   # …nor a next try beside the terminal that did not close
                    self.assertIn("which did not close", res)
                    calls.clear()
                    with patch.object(oa, "_call", side_effect=answer):
                        self.assertIsNone(oa.start(None, {"prompt": "task"}, "path:x", "run", "coord", (None, {}), title="task")[0])
                    self.assertEqual(calls, [])
                if native:   # Orca's own start, with its model
                    self.assertEqual(starts[-1][-2:], ["--model", "opus"])
                    self.assertIsNone(oa._lineage(did))
                else:   # a Dispatch may exist, or a claude still may start there: never a second one
                    self.assertTrue(res)
                    if "create" in errors:   # the terminal nobody can name by handle is named by its title
                        self.assertEqual(starts, [])
                        self.assertIn("titled 'task' may be open in path:x", res)
                        calls.clear()   # …and the next try, Orca answering again, opens no second one until a person looked
                        with patch.object(oa, "_call", side_effect=answer):
                            args = (None, {"prompt": "task"}, "id:repo::x", "run", "coord", (None, {}))
                            self.assertEqual((oa.start(*args, title="task")[0], calls), (None, []))
                            os.unlink(res.rsplit("then delete ", 1)[1])
                            self.assertTrue(oa.start(*args, title="task")[0])

    def test_orca_refusal_that_quotes_the_worktree_is_still_a_refusal(self):
        import orca as oa
        state, name = {"activeAccountId": None, "accounts": []}, "reconnect-retry"
        for where in ("path:/srv/abort-handling/" + name, "id:repo::" + name):
            for said, native in (("no worktree matches %s (selector_not_found)" % where, True),
                                 ("no shell for %r in /srv/lost-claims/x (invalid_argument)" % name, True),
                                 ("no worktree matches %s: the runtime closed (runtime_error)" % where, False),
                                 ("%s: connection lost" % name, False)):
                with self.subTest(where=where, said=said), self.orca_home():
                    calls = []
                    answer = self.orca_calls(state, calls)

                    def call(ctx, argv, timeout=60):
                        res, err = answer(ctx, argv, timeout)
                        return (None, oa.Refused("orca terminal create: " + said)) if argv[:2] == ["terminal", "create"] else (res, err)

                    with patch.object(oa, "_call", side_effect=call), contextlib.redirect_stderr(io.StringIO()):
                        did = oa.start(None, {"prompt": "task"}, where, "run", "coord", (None, {}), title=name)[0]
                        self.assertEqual((bool(did), bool(oa._unseen(where))), (native, not native))
        # a title that could be one of Orca's own words is no reason to read its answer as a refusal
        self.assertTrue(oa._outcome_unknown("connection lost", "path:/srv/lost", "lost"))

    def test_orca_start_on_a_slow_orca_stays_inside_its_callers_time(self):
        import orca as oa
        state = {"activeAccountId": None, "accounts": []}
        for slow in (True, False):
            with self.subTest(slow=slow), self.orca_home():
                clock, calls, tries = [1000.0], [], []
                answer = self.orca_calls(state, calls)

                def call(ctx, argv, timeout=60):
                    clock[0] += timeout if slow else 1   # every answer as late as its caller waits, or prompt
                    res, err = answer(ctx, argv, timeout)
                    if argv[1] == "worker-start" and "--terminal" in argv:
                        tries.append(clock[0])
                        return None, oa.Refused("agent_unconfigured")
                    return res, err

                fake = SimpleNamespace(monotonic=lambda: clock[0], time=lambda: clock[0],
                                       sleep=lambda s: clock.__setitem__(0, clock[0] + s))
                with patch.object(oa, "_call", side_effect=call), patch.object(oa, "time", fake), \
                        contextlib.redirect_stderr(io.StringIO()):
                    self.assertTrue(oa.start(None, {"prompt": "task"}, "path:x", "run", "coord", (None, {}), title="task")[0])
                self.assertIn("--agent", calls[-1])
                self.assertLessEqual(clock[0] - 1000, oa.NATIVE_START)
                if not slow:   # a prompt Orca gives the claude its whole wait
                    self.assertGreaterEqual(tries[-1] - tries[0], oa.START_WAIT - 4)

    def test_orca_claude_launch_of_its_own_stays_orcas(self):
        import orca as oa
        state = {"activeAccountId": None, "accounts": []}
        for settings, native in (({"agentCmdOverrides": {"claude": "/x/orca-claude"}}, True),
                                 ({"agentDefaultArgs": {"claude": "--permission-mode acceptEdits"}}, True),
                                 ({"agentDefaultEnv": {"claude": {"A": "b"}}}, True),
                                 ({"nativeChatPermissionMode": "full-access"}, True), (None, True),
                                 ({"agentDefaultArgs": {"claude": "", "codex": "--yolo"}, "agentCmdOverrides": {}}, False)):
            with self.subTest(settings=settings), self.orca_home() as tmp:
                Path(tmp, "orca-settings.json").write_text("broken" if settings is None else json.dumps(settings))
                calls = []
                with patch.object(oa, "_call", side_effect=self.orca_calls(state, calls)), \
                        contextlib.redirect_stderr(io.StringIO()) as said:
                    did, _, own = oa.start(None, {"prompt": "task"}, "path:x", "run", "coord", (None, {}), title="task")
                self.assertEqual((bool(did), own is None, "--agent" in calls[-1]), (True, native, native))
                self.assertEqual("no launcher recorded" in said.getvalue(), native)

    def test_orca_stop_closes_the_terminal_its_own_row_names(self):
        import orca as oa
        state = {"activeAccountId": None, "accounts": []}
        with self.orca_home():
            calls = []
            with patch.object(oa, "_call", side_effect=self.orca_calls(state, calls)), patch.object(oa, "_one", return_value=None), \
                    patch.object(oa, "_last_text", return_value=None):
                did, _, own = oa.start(None, {"prompt": "task"}, "path:x", "run", "coord", (None, {}), title="task")
                oa._own(drop=own)   # a second start at once wrote the shared list over this handle
                oa.stop(None, {"session_id": did, "state": "completed", "native": {"terminal": own}})
            self.assertIn(["terminal", "close", "--terminal", own], calls)
            self.assertTrue(oa._lineage(did)["closed"])   # a retry after it asks Orca for no second close
            with patch.object(oa, "_call", side_effect=AssertionError):
                oa._retry_close(None, {"session_id": did, "native": {}}, oa._lineage(did))

    def test_orca_call_tells_a_refusal_from_an_unknown_outcome(self):
        import orca as oa
        with tempfile.TemporaryDirectory() as tmp:
            cli = Path(tmp) / "orca"
            for body, refused in (("""echo '{"ok": false, "error": {"code": "x", "message": "no"}}'; exit 1""", True),
                                  ("""echo '{"ok": false, "error": {"code": "runtime_unavailable", "message": "Could not connect to the running Orca app."}}'""", True),
                                  ("echo broken >&2; exit 1", False), ("exec sleep 5", False)):
                cli.write_text("#!/bin/sh\n" + body + "\n")
                cli.chmod(0o755)
                with self.subTest(body=body), patch.object(oa, "_bin", return_value=str(cli)):
                    # a second is the stalled one's alone: a loaded runner needs more than that to start the others
                    res, err = oa._call(None, ["terminal", "create"], timeout=1 if "sleep" in body else 30)
                    self.assertIsNone(res)
                    self.assertEqual((bool(err), isinstance(err, oa.Refused), isinstance(err, oa.Unsent)), (True, refused, False))
            for message in ("Could not read Orca runtime metadata at /x. Start the Orca app first.",
                            "Orca runtime metadata is incomplete at /x", "No compatible transport found in Orca runtime metadata."):
                cli.write_text("#!/bin/sh\necho '%s'\n" % json.dumps(
                    {"ok": False, "error": {"code": "runtime_unavailable", "message": message}}))
                with self.subTest(message=message), patch.object(oa, "_bin", return_value=str(cli)):
                    self.assertIsInstance(oa._call(None, ["terminal", "create"], timeout=5)[1], oa.Unsent)
            for gone in (str(cli) + "-gone", None):
                with self.subTest(gone=gone), patch.object(oa, "_bin", return_value=gone):
                    self.assertIsInstance(oa._call(None, ["terminal", "create"], timeout=1)[1], oa.Unsent)

    def test_orca_native_start_has_what_the_terminal_left(self):
        import orca as oa
        state = {"activeAccountId": None, "accounts": []}
        for spent, expected in ((0, 300), (120, 180), (290, 30)):   # helm's tick gives a retry one 330 s for both
            clock, seen, calls = [1000.0], [], []
            answer = self.orca_calls(state, calls)

            def call(ctx, argv, timeout=60, spent=spent, clock=clock, seen=seen, answer=answer):
                if argv[:2] == ["terminal", "create"]:
                    clock[0] += spent
                    return None, oa.Refused("terminal create: no such shell (invalid_argument)")
                if argv[:2] == ["orchestration", "worker-start"]:
                    seen.append(timeout)
                return answer(ctx, argv, timeout)

            with self.subTest(spent=spent), self.orca_home(), patch.object(oa, "_call", side_effect=call), \
                    patch.object(oa.time, "monotonic", side_effect=lambda clock=clock: clock[0]), \
                    contextlib.redirect_stderr(io.StringIO()):
                self.assertTrue(oa.start(None, {"prompt": "task"}, "path:x", "run", "coord", (None, {}), title="task")[0])
            self.assertEqual(seen, [expected])

    def test_orca_lineage_worker_is_retried_by_the_same_road(self):
        import orca as oa

        class Failed(Exception):
            pass

        def fail(why, code=1):
            raise Failed(why)

        ctx = SimpleNamespace(fail=fail, machine="host")
        state = {"activeAccountId": None, "accounts": []}
        for exited, closes in ((True, True), (True, False), (False, True), (False, False)):
            with self.subTest(exited=exited, closes=closes), self.orca_home() as tmp:
                calls = []
                answer = self.orca_calls(state, calls)
                with patch.object(oa, "_call", side_effect=answer), patch.object(oa, "_one", return_value=None):
                    did, _, own = oa.start(ctx, {"prompt": "task", "model": "opus", "effort": "high"}, "path:x", "run",
                                           "coord", (None, {}), title="task")
                row = {"dispatchId": did, "agentTerminalHandle": own, "runId": "run", "taskId": "task",
                       "dispatchStatus": "failed", "resource": {"ownershipState": "external", "worktreeId": "wt::" + tmp},
                       "projection": {"outcome": "failed", "stage": {"detail": "process_exited" if exited else "failed"}}}
                with patch.object(oa, "_call", side_effect=answer):
                    rec = oa._record(ctx, row)
                self.assertEqual((rec["state"], rec["native"]["lineage"]), ("failed", "claude-code:parent"))
                self.assertFalse(oa.foreign_terminal(rec["native"]))
                calls.clear()

                def retry_call(ctx, argv, timeout=60):
                    res, err = answer(ctx, argv, timeout)
                    return (res, err) if closes or argv[:2] != ["terminal", "close"] else (None, "no such terminal")

                # helm's tick asks for the retry from launchd, with no session of its own
                with patch.dict(os.environ), patch.object(oa, "_call", side_effect=retry_call), \
                        patch.object(oa, "_one", return_value=None), patch.object(oa, "coordinator", return_value="coord"), \
                        patch.object(oa, "tasks", return_value=[{"id": "task", "status": "ready"}]):
                    os.environ.pop("CLAUDE_CODE_SESSION_ID")
                    if not exited and not closes:   # its claude may still work there: never two in one worktree
                        with self.assertRaisesRegex(Failed, "not proven gone"):
                            oa.retry(ctx, rec, {})
                        self.assertFalse([c for c in calls if c[:2] == ["terminal", "create"]])
                        continue
                    out = oa.retry(ctx, rec, {})
                self.assertEqual(self.terminal_env(calls), ["claude-code:parent", None, ["--model", "opus", "--effort", "high"]])
                verbs = [c[:2] for c in calls]
                self.assertLess(verbs.index(["terminal", "close"]), verbs.index(["terminal", "create"]))
                self.assertIn("--terminal", calls[-1])
                self.assertNotIn("--agent", calls[-1])
                self.assertNotIn("--model", calls[-1])
                again = oa._lineage(out["session_id"])   # …so the next retry reads it too
                self.assertEqual(again["launcher"], "claude-code:parent")
                self.assertIn(["terminal", "close", "--terminal", own], calls)   # whatever _own() still lists
                self.assertNotEqual(again["terminal"], own)

    def test_orca_retry_that_failed_half_way(self):
        """The old terminal, closed once, never blocks the next retry; a create with no answer blocks every one."""
        import orca as oa

        class Failed(Exception):
            pass

        def fail(why, code=1):
            raise Failed(why)

        ctx = SimpleNamespace(fail=fail, machine="host")
        state = {"activeAccountId": None, "accounts": []}
        for create, again in ((None, True), ("orca terminal create: timed out after 60 seconds", False)):
            with self.subTest(create=create), self.orca_home():
                calls = []
                answer = self.orca_calls(state, calls)
                oa._lineage("d1", {"launcher": "claude-code:parent", "terminal": "term_old"})
                rec = {"session_id": "d1", "state": "failed", "title": "worker",
                       "native": {"task": "task", "run": "run", "worktree_id": "wt::/w", "agent": "claude", "lineage": "claude-code:parent"}}
                tries = []

                def call(ctx, argv, timeout=60):
                    res, err = answer(ctx, argv, timeout)
                    if argv[:2] == ["terminal", "close"] and calls.count(argv) > 1:
                        return None, oa.Refused("orca terminal close: gone (terminal_handle_stale)")
                    if len(tries) == 1 and create and argv[:2] == ["terminal", "create"]:
                        return None, create
                    if len(tries) == 1 and not create and argv[:2] == ["orchestration", "worker-start"]:
                        return None, "orca worker-start: failed"
                    return res, err

                with patch.object(oa, "_call", side_effect=call), patch.object(oa, "_one", return_value=None), \
                        patch.object(oa, "coordinator", return_value="coord"), \
                        patch.object(oa, "tasks", return_value=[{"id": "task", "status": "ready"}]):
                    tries.append(1)
                    with self.assertRaises(Failed):
                        oa.retry(ctx, rec, {})
                    tries.append(2)
                    if again:
                        new = oa.retry(ctx, rec, {})["session_id"]
                        self.assertFalse(oa._lineage(new)["closed"])
                    else:
                        with self.assertRaisesRegex(Failed, "may be open in id:wt::/w"):
                            oa.retry(ctx, rec, {})
                self.assertEqual(len([c for c in calls if c[:2] == ["terminal", "create"]]), 2 if again else 1)

    def test_orca_lineage_rows_never_drop_a_worker(self):
        import orca as oa
        with self.orca_home() as tmp:
            oa._lineage("first", {"launcher": "codex:a"})
            for i in range(250):
                oa._lineage("later-%d" % i, {"launcher": "codex:b"})
            self.assertEqual(oa._lineage("first"), {"launcher": "codex:a"})
            old = Path(tmp) / ".claude/harness-orca-lineage/later-1.json"
            os.utime(old, (1, 1))
            oa._lineage("last", {"launcher": "codex:c"})
            self.assertFalse(old.exists())
            self.assertIsNone(oa._lineage("later-1"))
            os.utime(Path(tmp) / ".claude/harness-orca-lineage/later-2.json", (1, 1))
            self.assertIsNone(oa._lineage("later-2"))   # no write needed
            with patch.object(oa.os, "unlink", side_effect=FileNotFoundError):   # another start cleared it first
                oa._lineage("raced", {"launcher": "codex:d"})
            self.assertEqual(oa._lineage("raced"), {"launcher": "codex:d"})
            self.assertIn("then delete", oa._unseen("path:/w", "worker"))
            os.utime(oa._lineage_file("unseen-" + oa.hashlib.sha1(b"/w").hexdigest()), (1, 1))
            self.assertIsNone(oa._unseen("path:/w"))
        with self.orca_home() as tmp:   # a mark that cannot be written is said, never `None`
            (Path(tmp) / ".claude").mkdir()
            (Path(tmp) / ".claude/harness-orca-lineage").write_text("")
            self.assertRegex(oa._unseen("path:/w", "worker"), "titled 'worker' may be open in path:/w.*could not be written")

    def test_orca_idle_lineage_worker_takes_a_hail(self):
        import orca as oa

        def row(did, **over):
            return {"dispatchId": did, "dispatchStatus": "dispatched", "agentTerminalHandle": "term_1",
                    "resource": {"ownershipState": "external"},
                    "projection": {"outcome": "in_progress", "liveness": {"verdict": "live"}}, **over}
        with self.orca_home():
            oa._lineage("ours", {"launcher": "claude-code:parent", "terminal": "term_1"})
            idle = {"state": "idle"}
            self.assertEqual(oa._state(row("ours"), {}, idle)[0], "idle")
            self.assertEqual(oa._state(row("picked"), {}, idle)[0], "working")   # a picked login's reads as before
            self.assertEqual(oa._state(row("ours", dispatchStatus="failed"), {}, idle)[0], "failed")
            gone = {"outcome": "in_progress", "liveness": {"verdict": "exited"}}
            self.assertEqual(oa._state(row("ours", projection=gone), {}, idle)[0], "failed")
            rec = {"session_id": "ours", "state": oa._state(row("ours"), {}, idle)[0], "native": {"terminal": "term_1"}}
            with patch.object(oa, "_call", return_value=({}, None)) as call, patch.object(oa, "_ledger", return_value=[]):
                self.assertEqual(oa.send(None, rec, {"frame": "hello"})["verdict"], "queued")
            self.assertEqual(call.call_args.args[1][:4], ["terminal", "send", "--terminal", "term_1"])

    def test_orca_lineage_row_that_does_not_hold_is_said(self):
        import orca as oa
        with self.orca_home() as tmp:
            (Path(tmp) / ".claude").mkdir()
            (Path(tmp) / ".claude/harness-orca-lineage").write_text("")   # a file where the folder goes
            with contextlib.redirect_stderr(io.StringIO()) as err:
                oa._keep_lineage("w1", {"launcher": "claude-code:parent"})
            self.assertRegex(err.getvalue(), "w1.json could not be written.*refuse worker w1")

    def test_vendor_caller_is_no_launcher_where_a_confidential_scope_may_hold_it(self):
        dispatch = (B / "dispatch").read_text()
        block = dispatch[dispatch.index('case "${launchown:-}:${launchby:-}" in'):]
        block = block[:block.index("\nesac") + 5]
        with tempfile.TemporaryDirectory() as tmp:
            projects = Path(tmp).resolve() / "projects"
            for name in ("closed", "open"):
                subprocess.run(["git", "init", "-q", str(projects / name)], check=True, timeout=30)
            scoped = {"repos": {"closed": {}, "open": {}}, "scopes": {"sec": {"repos": ["closed"], "confidential": True}}}
            m = functions(B / "pickup", "launcher_into", "confined_refusal", common=common, os=os, Path=Path, repo_root=lambda p: p)
            for key, own in (("CODEX_THREAD_ID", "codex:v"), ("ANTIGRAVITY_CONVERSATION_ID", "antigravity:v"),
                             ("CLAUDE_CODE_SESSION_ID", "claude-code:v")):
                claude = own.startswith("claude-code")
                for reg, target, kept in ((scoped, "open", claude), (scoped, "closed", True), ({"repos": {"open": {}}}, "open", True)):
                    root, caller = str(projects / target), {"HOME": tmp, key: "v"}
                    with self.subTest(key=key, target=target, scopes=bool(reg.get("scopes"))), \
                            patch.dict(os.environ, caller, clear=True), patch.object(common, "PROJECTS", projects), \
                            patch.object(common, "read_registry", return_value=(reg, False)), \
                            patch.object(os, "getcwd", return_value=str(projects / "open")):
                        self.assertEqual(common.session_launch_env_into(root, caller).get(KEY), own if kept else None)
                        self.assertEqual(m.launcher_into(Path(root)), None if kept else "")
                        with older_core():
                            self.assertEqual(session_lineage.vendor_unplaced(common, root, own), not claude)
                        os.environ["DISPATCH_LAUNCHED_BY"] = own   # carried: judged where it was captured
                        self.assertEqual(m.launcher_into(Path(root)), own)
            stub = Path(tmp) / "core"
            stub.mkdir()
            (stub / "common.py").write_text("def vendor_unplaced(root, launcher):\n    return root == '/open'\n")
            for own, by, root, kept in (("1", "codex:v", "/open", ""), ("1", "codex:v", "/closed", "codex:v"),
                                        ("", "codex:v", "/open", "codex:v"), ("1", "claude-code:v", "/open", "claude-code:v"),
                                        ("1", "", "/open", "")):
                r = subprocess.run(["bash", "-c", 'core=$1 here=$2 launchown=$3 launchby=$4 repo=$5\n%s\necho "$launchby"' % block,
                                    "-", str(stub), str(B.parent), own, by, root],   # dispatch's `here`: the module root
                                   capture_output=True, text=True, timeout=30)
                self.assertEqual((r.returncode, r.stdout.strip()), (0, kept), r.stderr)

    def test_a_dropped_vendor_caller_is_not_replaced_by_its_skipper(self):
        # dispatch's own check, then its own skipper_env and peer line: a vendor builder carries its build's skipper,
        # which never started this run, so it must not stand in for the id the check held back
        source = (B / "dispatch").read_text()

        def cut(start, end, after=0):
            at = source.index(start, after)
            return source[at:source.index(end, at) + len(end)]

        check = cut('case "${launchown:-}:${launchby:-}" in', "\nesac\n")
        names = cut('SKIPPER_ENV="', "\n")
        body = cut("skipper_env() {", "\n}\n")
        peer = cut('skenv=""; for v in $SKIPPER_ENV', 'skenv="$skenv DISPATCH_LAUNCHED_BY="\n')
        script = "\n".join(("core=$1 here=$2 repo=$3 launchown=$4 launchby=$5", check, names, body, "skipper_env", peer,
                            'printf "%s\\n" "$launchby" "$skipper"', 'eval "$skenv env" | grep "^DISPATCH_LAUNCHED_BY="'))
        with tempfile.TemporaryDirectory() as tmp:
            stub = Path(tmp) / "core"
            stub.mkdir()
            # the real id rules, with the scope verdict (and a check that cannot be made) picked by the repo's name
            (stub / "common.py").write_text(
                "import re\n" + ast.unparse(next(n for n in ast.parse((CORE / "common.py").read_text()).body
                                                 if isinstance(n, ast.FunctionDef) and n.name == "session_launched_by"))
                + "\ndef vendor_unplaced(root, launcher):\n    return {'/open': True, '/closed': False}[root]\n")
            for own, by, root, kept in (("1", "codex:v", "/open", ""), ("1", "antigravity:v", "/open", ""),
                                        ("1", "codex:v", "/unjudged", ""),   # the check itself failed: none, as a drop
                                        ("1", "codex:v", "/closed", "codex:v"),
                                        ("", "codex:v", "/open", "codex:v"),   # carried: judged where it was captured
                                        ("1", "claude-code:v", "/open", "claude-code:v"),
                                        ("", "", "/open", "claude-code:sk-1")):   # no caller known: the skipper still stands in
                with self.subTest(own=own, by=by, root=root):
                    r = subprocess.run(["/bin/bash", "-c", script, "-", str(stub), str(B.parent), root, own, by],
                                       env={"PATH": os.environ["PATH"], "HOME": tmp, "DISPATCH_SKIPPER": "sk-1"},
                                       capture_output=True, text=True, timeout=30)
                    self.assertEqual(r.stdout.split("\n"), [kept, "sk-1", "DISPATCH_LAUNCHED_BY=" + kept, ""], r.stderr)

    def test_direct_harness_and_ship_starts_drop_an_unplaced_vendor_caller(self):
        import orca
        source = (B / "harness").read_text()
        self.assertEqual(len(re.findall(r"why = spawn_refusal\(req, .*\n    if why:\n        fail\(why, 2\)\n"
                                        r"    drop_unplaced_launcher\(req, (?:repo|where)\)", source)), 2)
        h = functions(B / "harness", "drop_unplaced_launcher", common=common, os=os)
        ship = functions(B / "wharf", "session_launcher", core=lambda: common, os=os,
                         SESSION_ID=re.compile("holder"), skipper=lambda bp, pid: "holder")
        with tempfile.TemporaryDirectory() as tmp:
            projects = Path(tmp).resolve() / "projects"
            for name in ("closed", "open"):
                subprocess.run(["git", "init", "-q", str(projects / name)], check=True, timeout=30)
            scoped = {"repos": {"closed": {}, "open": {}}, "scopes": {"sec": {"repos": ["closed"], "confidential": True}}}
            for key, own in (("CODEX_THREAD_ID", "codex:v"), ("ANTIGRAVITY_CONVERSATION_ID", "antigravity:v"),
                             ("CLAUDE_CODE_SESSION_ID", "claude-code:v")):
                for reg, target, kept in ((scoped, "open", own.startswith("claude-code")), (scoped, "closed", True),
                                          ({"repos": {"open": {}}}, "open", True)):
                    root = str(projects / target)
                    with self.subTest(key=key, target=target, scopes=bool(reg.get("scopes"))), \
                            patch.dict(os.environ, {"HOME": tmp, key: "v"}, clear=True), \
                            patch.object(common, "PROJECTS", projects), \
                            patch.object(common, "read_registry", return_value=(reg, False)), \
                            patch.object(codex, "_core", return_value=common):
                        want = own if kept else ""
                        self.assertEqual(ship.session_launcher({"meta": {"skipper": "scope"}}, "ship", root), want)
                        req = {}
                        h.drop_unplaced_launcher(req, root)
                        self.assertEqual(orca._launcher(req), want)
                        self.assertEqual(codex.child_env(child_id="child").get(KEY, ""), want)
                        self.assertEqual(agy._child_env(child_id="child").get(KEY, ""), want)
                        # one already carried was judged where it was captured
                        os.environ["DISPATCH_LAUNCHED_BY"], req = "codex:builder", {"launcher": "codex:row"}
                        h.drop_unplaced_launcher(req, root)
                        self.assertEqual((os.environ["DISPATCH_LAUNCHED_BY"], req["launcher"]), ("codex:builder", "codex:row"))

    def test_confidential_spawn_sends_no_launcher(self):
        source = (B / "dispatch").read_text()
        early = source[source.index('if [ "${spawn_inside:-0}" = 1 ]; then\n  [ -z "$model_why" ]'):]
        early = early[:early.index("\nfi\n") + 4]   # a probe never reaches skipper_env
        r = subprocess.run(["bash", "-c", "model_why= account_why= size_why= spawn_inside=1 launchby=claude-code:inside\n"
                            + early + 'echo "[$launchby]"'], capture_output=True, text=True, timeout=10)
        self.assertEqual((r.returncode, r.stdout), (0, "[]\n"), r.stderr)
        env = source[source.index('SKIPPER_ENV="'):]
        env = env[:env.index("\n")]
        body = source[source.index("skipper_env() {"):]
        body = body[:body.index('skipper="${DISPATCH_SKIPPER:-')] + "}\n"
        script = env + "\n" + body + ("spawn_inside=1; launchby=claude-code:inside; skipper=inside\nskipper_env 2>/dev/null\n"
                                     'for p in $SKIPPER_ENV; do v="${p%%:*}"; [ -z "${!v:-}" ] || echo "${p#*:}=${!v}"; done\n')
        r = subprocess.run(["bash", "-c", script], capture_output=True, text=True, timeout=10)
        self.assertEqual((r.returncode, r.stdout), (0, ""), r.stderr)

    def test_fix_round_keeps_the_builds_launcher(self):
        m = functions(B / "autofinish-run", "round_cmd", os=os, HERE=str(B), ROUND_STRIP=("CLAUDE_CODE_SESSION_ID", "CLAUDECODE"),
                      round_harness=lambda t: None, round_arm=lambda record: (None, None))
        source = (B / "dispatch").read_text()
        capture = source[source.index('launch = launchsk = launchown = ""\nif common'):source.index('out["launchby"] = launch')]
        for record, expected in (({"launched_by": "claude-code:first"}, "claude-code:first"), ({}, ""), (None, "")):
            with patch.dict(os.environ, {"CODEX_THREAD_ID": "tick", "DISPATCH_LAUNCHED_BY": "codex:tick"}, clear=True):
                _, env = m.round_cmd(SimpleNamespace(branch="b", primary="/r"), record)
            ns = {"common": common, "os": SimpleNamespace(environ=env), "session_lineage": session_lineage,
                  "sys": SimpleNamespace(argv=["-"] + [""] * 40)}
            exec(capture, ns)
            self.assertEqual(ns["launch"], expected)

    def test_orca_picked_login_stays_foreign(self):
        import orca as oa
        with self.orca_home() as tmp:
            calls = []
            with patch.object(oa, "_call", side_effect=self.orca_calls({}, calls)):
                oa.start(None, {"prompt": "task"}, "path:x", "run", "coord", ("acct", {"CLAUDE_CONFIG_DIR": "/a"}), title="task")
            self.assertFalse((Path(tmp) / ".claude/harness-orca-lineage").exists())
            self.assertTrue(oa.foreign_terminal({"ownership": "external"}))

    def test_answered_record_without_a_launcher_never_names_the_relay(self):
        source = (B / "dispatch").read_text()
        code = source[source.index('import json, sys\nenv = dict({"DISPATCH_PARENT"'):]
        code = code[:code.index("' \"$rtmp\")")]
        capture = source[source.index('launch = launchsk = launchown = ""\nif common'):source.index('out["launchby"] = launch')]
        for kept, expected in (({}, ""), ({"DISPATCH_SKIPPER": "sk"}, ""),
                               ({"DISPATCH_LAUNCHED_BY": "claude-code:first"}, "claude-code:first")):
            with tempfile.TemporaryDirectory() as tmp:
                f = Path(tmp) / "r.json"
                f.write_text(json.dumps({"env": kept}))
                r = subprocess.run([sys.executable, "-c", code, str(f)], capture_output=True, text=True, timeout=10)
            env = dict(x.split("=", 1) for x in r.stdout.split("\0") if x)
            ns = {"common": common, "os": SimpleNamespace(environ=dict(env, CLAUDE_CODE_SESSION_ID="relay")),
                  "session_lineage": session_lineage, "sys": SimpleNamespace(argv=["-"] + [""] * 40)}
            exec(capture, ns)
            self.assertEqual(ns["launch"], expected)

    def test_lander_put_names_the_build_session(self):
        for e, expected in (({"land_end_session": "built"}, "claude-code:built"),
                            ({"history": [{"session": "older"}, {"session": "last"}]}, "claude-code:last"), ({}, "")):
            with patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": "sweeper", "DISPATCH_LAUNCHED_BY": "codex:stale"}), \
                    patch.object(self.queue, "worktree_of", return_value="/wt"), \
                    patch.object(self.queue, "lander_cmd", return_value=["lander"]), \
                    patch.object(self.queue.subprocess, "run",
                                 return_value=SimpleNamespace(returncode=0, stdout="queued: x", stderr="")) as run:
                self.queue.lander_put(dict(e, repo="r", branch="b"))
            self.assertEqual(run.call_args.kwargs["env"]["DISPATCH_LAUNCHED_BY"], expected)

    def test_peer_stop_keeps_the_finish_launcher(self):
        for finish, kept, expected in (({"launched_by": "claude-code:typer"}, {}, "claude-code:typer"),
                                       ({}, {"tip": "a" * 40, "launched_by": "codex:first"}, "codex:first"),
                                       ({}, {"tip": "b" * 40, "launched_by": "codex:other"}, None)):
            with tempfile.TemporaryDirectory() as tmp:
                state = Path(tmp) / "claude/autofinish.json"
                state.parent.mkdir()
                state.write_text(json.dumps(dict(kept, ended="2026-12-01T00:00:00Z") if kept else {}))
                with patch.object(self.queue, "worktree_of", return_value=tmp), \
                        patch.object(self.queue, "git_in", return_value=(0, tmp)):
                    self.queue.tomb_state({"repo": "r", "branch": "b", "tip": "a" * 40, "session": "ran", "outcome": "stopped",
                                           "ran_on": "peer", "finish": dict(finish, by="handed")},
                                          "2026-12-02T00:00:00Z stopped", "host")
                self.assertEqual(json.loads(state.read_text()).get("launched_by"), expected)

    def test_door_child_names_no_outside_launcher(self):
        door = common.load_source("launch_test_door", str(B / "door.py"))
        for key in session_lineage.CALLER_KEYS + ("DISPATCH_LAUNCHED_BY",):
            with patch.dict(os.environ, {key: "codex:outside" if key == "DISPATCH_LAUNCHED_BY" else "outside"}, clear=True):
                env = door.child_env("dispatch", "scope")
            self.assertNotIn(KEY, common.session_launch_env(env, launcher=env.get("DISPATCH_LAUNCHED_BY")))

    def test_yard_record_keeps_the_launcher(self):
        tree = ast.parse((B / "autofinish-run").read_text())
        records = [n for n in ast.walk(tree) if isinstance(n, ast.Dict)
                   and {"started", "tip", "by", "land_mode"} <= {getattr(k, "value", None) for k in n.keys}]
        self.assertEqual(len(records), 2)   # the yard's and start_here's: the lander's refinish reads either
        for node in records:
            value = next((v for k, v in zip(node.keys, node.values) if getattr(k, "value", None) == "launched_by"), None)
            self.assertIsNotNone(value, "a run record leaves its launcher out (line %d)" % node.lineno)
            got = eval(compile(ast.Expression(value), "record", "eval"), {"t": SimpleNamespace(launched_by="codex:builder")})
            self.assertEqual(got, "codex:builder")

    def test_landing_review_without_a_build_turn_keeps_the_carried_launcher(self):
        tree = ast.parse((B / "run-vendor").read_text())
        values = [k.value for n in ast.walk(tree) if isinstance(n, ast.Call) and ast.unparse(n.func) == "vendorreview.review"
                  for x in ast.walk(n) if isinstance(x, ast.Call) for k in x.keywords if k.arg == "launcher"]
        self.assertEqual(len(values), 1)
        v = SimpleNamespace(session_lineage=session_lineage, common=common)
        for value in values:
            for state, expected in (({}, "claude-code:asked"), ({"conversation": "thread"}, "codex:thread")):
                launcher = eval(compile(ast.Expression(value), "review", "eval"),
                                {"v": v, "a": SimpleNamespace(cli="codex"), "state": state})
                with patch.dict(os.environ, {"DISPATCH_LAUNCHED_BY": "claude-code:asked"}, clear=True):
                    carried = os.environ.get("DISPATCH_LAUNCHED_BY") if launcher is None else launcher
                    self.assertEqual(common.session_launch_env(os.environ, launcher=carried)[KEY], expected)

    def test_orca_without_launcher_keeps_native_login_selection(self):
        import orca as oa
        for environment, launcher in (({}, None), ({"CLAUDE_CODE_SESSION_ID": "parent"}, ""), ({}, "bad value")):
            with patch.dict(os.environ, environment, clear=True), \
                    patch.object(oa, "_call", return_value=({"dispatch": {"id": "child"}}, None)) as call, \
                    patch.object(oa, "_login_terminal") as terminal:
                oa.start(None, {"prompt": "task", "launcher": launcher}, "path:fixture", "run", "coord", (None, {}), title="task")
            terminal.assert_not_called()
            self.assertIn("--agent", call.call_args.args[1])

    def test_orca_codex_terminal_command_carries_and_resets_lineage(self):
        import orca as oa
        import vendorbox
        import login_road
        import ghgate

        captured, commands = [], []

        class Box:
            temp = SANDBOX.name

            def __enter__(self):
                self._stack = contextlib.ExitStack()
                return self

            def __exit__(self, *args):
                self._stack.close()
                return False

            def command(self, argv, **kwargs):
                commands.append((argv, kwargs))
                return "fixture-command"

            def disown(self):
                pass

        def must(ctx, argv, **kwargs):
            captured.append(shlex.split(argv[argv.index("--command") + 1]))
            return {"handle": "terminal"}

        for launcher, modern, missing in itertools.product(("claude-code:lease-holder", ""), (True, False),
                                                          ("", "gate", "lighthouse")):
            tool = SimpleNamespace(gate_dir=lambda: None)
            offline = patch.object(ghgate, "_tool_path", return_value=tool,
                                   side_effect=FileNotFoundError if missing == "lighthouse" else None)
            with patch.dict(os.environ, {KEY: "codex:stale", "CODEX_THREAD_ID": "starter"}, clear=True), \
                    patch.object(common, "tool", return_value=None), patch.object(common, "read_registry", return_value=({}, None)), \
                    patch.object(common, "fenced_scopes", return_value=[]), \
                    patch.object(login_road, "native_home", return_value=Path(SANDBOX.name)), \
                    patch.object(login_road, "using", return_value=contextlib.nullcontext()), \
                    patch.object(codex, "scratch_parent", return_value=SANDBOX.name), \
                    patch.object(codex, "caller_unattended", return_value=None), patch.object(codex, "_bin", return_value="fixture-codex"), \
                    patch.object(codex, "_build_flags", return_value=[]), \
                    patch.object(vendorbox, "Box", return_value=Box()), patch.object(oa, "_renderrelay", return_value=None), \
                    patch.object(oa, "_must", side_effect=must), patch.object(oa, "_own"), \
                    (offline if missing else contextlib.nullcontext()), contextlib.redirect_stderr(io.StringIO()) as err, \
                    (contextlib.nullcontext() if modern else older_core()):
                oa._codex_terminal(SimpleNamespace(adapter=lambda key: codex), "path:fixture", SANDBOX.name,
                                   "fixture", {"launcher": launcher})
            # the line starts from an empty environment, so what it names is all the worker has
            words = captured[-1]
            self.assertEqual(words[1], "-i")
            named = dict(w.split("=", 1) for w in words[2:words.index("fixture-command")] if not w.startswith("$"))
            self.assertEqual(named["PLAN_HARNESS"], "codex")
            self.assertEqual(named.get(KEY), launcher if modern and launcher else None)
            self.assertNotIn("CODEX_THREAD_ID", named)
            if missing:
                self.assertNotIn("REGATTA_GH_RELAY_DIR", named)
                self.assertIsNone(commands[-1][1]["relay"])
                self.assertNotIn("launch", commands[-1][0])
                self.assertEqual(err.getvalue().count("off for this turn, which gets no gh"), 1)
                self.assertEqual(len(err.getvalue().splitlines()), 1, err.getvalue())
            else:
                self.assertIn("REGATTA_GH_RELAY_DIR", named)
                self.assertIn("launch", commands[-1][0])

    def test_vendor_children_and_resumes(self):
        for env, expected in (({}, None), ({KEY: "codex:stale"}, None),
                              ({"CLAUDE_CODE_SESSION_ID": "caller"}, "claude-code:caller"),
                              ({"DISPATCH_LAUNCHED_BY": "codex:caller"}, "codex:caller")):
            with patch.dict(os.environ, env, clear=True):
                self.assertEqual(codex.child_env().get(KEY), expected)
                self.assertEqual(agy._child_env().get(KEY), expected)
        with patch.dict(os.environ, {"CODEX_THREAD_ID": "self"}, clear=True):
            self.assertNotIn(KEY, codex.child_env(child_id="self"))
        # an attended Claude caller with no terminal app and no tty (the VS Code panel): its session id is the sign of a
        # person, read before the lineage reset drops it, so the Codex child carries no unattended marker
        with patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": "caller"}, clear=True), \
                patch.object(codex, "_tty", lambda: False):
            child = codex.child_env()
            self.assertNotIn("REGATTA_UNATTENDED", child)
            self.assertNotIn("CLAUDE_UNATTENDED", child)
        with patch.dict(os.environ, {"AGY_SESSION_ID": "self"}, clear=True):
            self.assertNotIn(KEY, agy._child_env(child_id="self"))

    def test_standalone_adapter_without_core(self):
        code = ('import sys; sys.path.insert(0, sys.argv[1]); import codex, agy, orca; '
                'print(codex.child_env("/scratch", {"SESSIONPIPE_LAUNCHED_BY": "codex:old"}).get("SESSIONPIPE_LAUNCHED_BY")); '
                'print(agy._child_env().get("SESSIONPIPE_LAUNCHED_BY")); '
                'calls=[]; orca._must=lambda ctx,argv,**kw: (calls.append(argv) or {"handle":"fixture"}); '
                'orca._own=lambda **kw: None; orca._account_tool=lambda ctx: "fixture-account"; '
                'orca._login_terminal(None,"path:fixture","fixture",{"CLAUDE_CODE_OAUTH_TOKEN":"/t"},{},label="acct-t"); '
                'command=calls[0][calls[0].index("--command")+1]; '
                'assert "fixture-account run acct-t" in command and "-u SESSIONPIPE_LAUNCHED_BY" in command; '
                'assert "/t" not in command')
        result = subprocess.run([sys.executable, "-I", "-c", code, str(B / "harness_adapters")],
                                env=dict(os.environ, **{KEY: "codex:old"}), capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), ["None", "None"])

    def test_pickup_terminal_child(self):
        calls = []
        m = functions(B / "pickup", "open_in_terminal", "launcher_into", common=common, os=os, Path=Path,
                      confined_refusal=lambda root: None, repo_root=lambda p: p,
                      _open_in_terminal=lambda cwd, argv, env: calls.append((argv, env)))
        # the fourth: wharf's seed road under the tick (no caller id) carries the skipper it named, which a Terminal
        # fallback keeps
        for caller, child, expected, carried in (("parent", "child", "claude-code:parent", None), ("", "child", "", None),
                                                 ("child", "child", "", None),
                                                 ("", "child", "claude-code:skipper", "claude-code:skipper")):
            environment = {"CLAUDE_CODE_SESSION_ID": caller, KEY: "codex:stale"}
            if carried:
                environment["DISPATCH_LAUNCHED_BY"] = carried
            with patch.dict(os.environ, environment, clear=True):
                m.open_in_terminal(".", [sys.executable, "--resume", child], env={"LOGIN": "picked"})
            argv, env = calls[-1]
            probe = 'import os; print(os.environ.get("' + KEY + '", ""))'
            result = subprocess.run(argv[:argv.index(sys.executable)] + [sys.executable, "-c", probe],
                                    env=dict(os.environ, **env, **{KEY: "codex:stale"}), capture_output=True, text=True, timeout=5)
            self.assertEqual(result.stdout.strip(), expected)
            self.assertEqual(env["LOGIN"], "picked")

    def test_pickup_window_out_of_a_confidential_scope_names_no_launcher(self):
        with tempfile.TemporaryDirectory() as tmp:
            projects = Path(tmp).resolve() / "projects"
            for name in ("closed", "open"):
                subprocess.run(["git", "init", "-q", str(projects / name)], check=True, timeout=30)
            reg = {"repos": {"closed": {}, "open": {}}, "scopes": {"sec": {"repos": ["closed"], "confidential": True}}}
            m = functions(B / "pickup", "launcher_into", "confined_refusal", common=common, os=os, Path=Path, repo_root=lambda p: p)
            for here, target, carried, expected in (("closed", "open", None, ""), ("closed", "open", "codex:inside", ""),
                                                    ("closed", "closed", None, None), ("open", "open", None, None),
                                                    ("open", "closed", "codex:outside", "codex:outside")):
                env = {"HOME": tmp, "CLAUDE_CODE_SESSION_ID": "inside", **({"DISPATCH_LAUNCHED_BY": carried} if carried else {})}
                with self.subTest(here=here, target=target), patch.dict(os.environ, env, clear=True), \
                        patch.object(common, "read_registry", return_value=(reg, False)), patch.object(common, "PROJECTS", projects), \
                        patch.object(os, "getcwd", return_value=str(projects / here)):
                    if not carried:
                        os.environ.pop("DISPATCH_LAUNCHED_BY", None)
                    self.assertEqual(m.launcher_into(projects / target), expected)
        source = (B / "pickup").read_text()   # both windows ask it: Terminal's and the cloud copy's
        self.assertEqual((source.count("launcher=launcher_into("), source.count('launcher=os.environ.get("DISPATCH_LAUNCHED_BY")')), (2, 0))

    def test_autofinish_transport_env(self):
        m = functions(B / "autofinish-run", "start_env", common=common, os=os,
                      KEEP_CLAUDE=(), DROP_DISPATCH=(), DROP_JOB=(), DROP_MARK=())
        for launcher in ("", "claude-code:parent"):
            with patch.dict(os.environ, {KEY: "codex:stale", "CLAUDE_CODE_SESSION_ID": "caller"}, clear=True):
                env = m.start_env(SimpleNamespace(runlog="log", launched_by=launcher))
            self.assertNotIn(KEY, env)
            self.assertNotIn("CLAUDE_CODE_SESSION_ID", env)
            self.assertEqual(env["DISPATCH_LAUNCHED_BY"], launcher)

    def test_tick_relaunch_keeps_the_finish_launcher(self):
        # helm's stalls (--by chain) and the lander (--by lander) relaunch a finish from launchd, with no caller of
        # their own: the launcher the finish started with comes from its recorded state or kept stop
        tree = ast.parse((B / "autofinish-run").read_text())
        block = next(n for n in ast.walk(tree) if isinstance(n, ast.If)
                     and "args.by in ('chain', 'lander')" in ast.unparse(n.test))
        code = compile(ast.Module(body=[block], type_ignores=[]), "relaunch", "exec")
        for by, prev, stop, own, expected in (("chain", {"launched_by": "claude-code:typer"}, None, "", "claude-code:typer"),
                                              ("lander", {}, {"launched_by": "codex:builder"}, "", "codex:builder"),
                                              ("chain", {"launched_by": "bad value"}, None, "", ""),
                                              ("chain", {"launched_by": "claude-code:typer"}, None, "claude-code:own",
                                               "claude-code:own"),
                                              ("handed", {"launched_by": "claude-code:typer"}, None, "", "")):
            t = SimpleNamespace(launched_by=own, stop=stop)
            ns = {"t": t, "args": SimpleNamespace(by=by, launcher=None), "u_prev": prev, "common": common, "session_lineage": session_lineage}
            exec(code, ns)
            self.assertEqual(t.launched_by, expected, by)
        af = common.load_source("launch_test_autofinish", str(B / "autofinish-run"))
        self.assertIn("launched_by", af.STOP_KEYS)

    def test_ship_starts_name_caller_or_lease_holder(self):
        sid = "0d3997a4-c1e5-4119-9c32-063deda6f530"
        source = (B / "wharf").read_text()
        pattern = re.compile(re.search(r'^SESSION_ID = re\.compile\(r"(.+)", re\.I\)$', source, re.M).group(1), re.I)
        for caller, meta, holder, expected in (("", {"skipper": "scope"}, None, ""),
                                               ("", {"skipper": "scope"}, "holder", "claude-code:holder"),
                                               ("caller", {"skipper": "scope"}, "holder", "claude-code:caller"),
                                               ("", {"skipper": sid}, sid, "claude-code:" + sid),
                                               # a session's name is no id
                                               ("", {"skipper": "regatta"}, "regatta", ""),
                                               ("", {"manager": "regatta"}, "regatta", ""), ("", {}, None, "")):
            m = functions(B / "wharf", "session_launcher", core=lambda: common, os=os, SESSION_ID=pattern,
                          skipper=lambda bp, pid, holder=holder: holder)
            with self.subTest(caller=caller, meta=meta), \
                    patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": caller, KEY: "codex:old"}, clear=True):
                self.assertEqual(m.session_launcher({"meta": meta}, "ship", "."), expected)

    def test_autofinish_explicit_caller_and_claim(self):
        class Captured(BaseException):
            pass

        def stop(tree):
            raise Captured()

        m = functions(B / "autofinish-run", "start", common=common, os=os, read_state=stop)
        cases = [({}, "caller", None, "claude-code:caller"),
                 ({"CODEX_THREAD_ID": "caller"}, "caller", None, "codex:caller"),
                 ({"REGATTA_BUILD_AGENT": "codex"}, "synthetic", None, ""),
                 ({"REGATTA_BUILD_AGENT": "codex", "CLAUDE_CODE_SESSION_ID": "synthetic",
                   "CODEX_THREAD_ID": "native"}, "synthetic", None, "codex:native"),
                 ({"REGATTA_BUILD_AGENT": "codex", "CLAUDE_CODE_SESSION_ID": "synthetic",
                   "CODEX_THREAD_ID": "native"}, "native", None, "codex:native"),
                 ({"REGATTA_BUILD_AGENT": "antigravity", "CLAUDE_CODE_SESSION_ID": "synthetic",
                   "AGY_SESSION_ID": "native"}, "synthetic", None, "antigravity:native"),
                 ({"REGATTA_BUILD_AGENT": "codex", "CLAUDE_CODE_SESSION_ID": "synthetic"}, "synthetic", None, ""),
                 ({"CLAUDE_CODE_SESSION_ID": "other"}, None, "codex:putter", "codex:putter"),
                 ({}, None, None, ""),
                 # a Claude build's hand-over: dispatch's build_by names the build session that ended
                 ({"DISPATCH_LAUNCHED_BY": "claude-code:build"}, None, None, "claude-code:build"),
                 ({"DISPATCH_LAUNCHED_BY": ""}, None, None, "")]
        for env, sid, carried, expected in cases:
            tree = SimpleNamespace(path="/x")
            args = SimpleNamespace(session=sid, launcher=carried)
            with patch.dict(os.environ, env, clear=True), patch.object(common, "read_registry", return_value=({}, False)), \
                    self.assertRaises(Captured):
                m.start(tree, args)
            self.assertEqual(tree.launched_by, expected)

    def test_finish_out_of_a_confidential_scope_names_no_launcher(self):
        class Captured(BaseException):
            pass

        def stop(tree):
            raise Captured()

        m = functions(B / "autofinish-run", "start", common=common, os=os, read_state=stop)
        with tempfile.TemporaryDirectory() as tmp:
            projects = Path(tmp).resolve() / "projects"
            for name in ("closed", "open"):
                subprocess.run(["git", "init", "-q", str(projects / name)], check=True, timeout=30)
            reg = {"repos": {"closed": {}, "open": {}}, "scopes": {"sec": {"repos": ["closed"], "confidential": True}}}
            for here, target, torn, kept in (("closed", "open", False, False), ("closed", "closed", False, True),
                                             ("open", "open", False, True), ("open", "closed", False, True),
                                             ("open", "open", True, False)):
                for sid in (None, "inside"):   # the caller's own ids, and the door's --session
                    tree = SimpleNamespace(path=str(projects / target))
                    with self.subTest(here=here, target=target, torn=torn, sid=sid), \
                            patch.dict(os.environ, {"HOME": tmp, "CLAUDE_CODE_SESSION_ID": "inside"}, clear=True), \
                            patch.object(common, "read_registry", return_value=(reg, torn)), \
                            patch.object(common, "PROJECTS", projects), \
                            patch.object(os, "getcwd", return_value=str(projects / here)):
                        with self.assertRaises(Captured):
                            m.start(tree, SimpleNamespace(session=sid, launcher=None))
                        self.assertEqual(tree.launched_by, "claude-code:inside" if kept else "")

    def test_finish_from_a_removed_folder_goes_on_without_a_launcher(self):
        with patch.object(os, "getcwd", side_effect=FileNotFoundError):
            self.assertEqual(session_lineage.finish_crossing(common, "/r", "inside"), "gone")
            self.assertNotIn(KEY, common.session_launch_env_into("/r", {"CLAUDE_CODE_SESSION_ID": "inside"}))

    def test_typed_night_runs_out_of_a_confidential_scope_name_no_launcher(self):
        weekly = (B.parents[1] / "aurora/bin/weekly-run").read_text()
        snippet = weekly.split("LAUNCH_ENV='", 1)[1].split("\n'\n", 1)[0]
        with tempfile.TemporaryDirectory() as tmp:
            projects = Path(tmp).resolve() / "projects"
            for name in ("closed", "open"):
                subprocess.run(["git", "init", "-q", str(projects / name)], check=True, timeout=30)
            reg = {"repos": {"closed": {}, "open": {}}, "scopes": {"sec": {"repos": ["closed"], "confidential": True}}}
            for here, target, torn, kept in (("closed", "open", False, False), ("closed", "closed", False, True),
                                             ("open", "open", False, True), ("open", "open", True, False)):
                caller = {"HOME": tmp, "CLAUDE_CODE_SESSION_ID": "inside"}
                out = io.StringIO()
                with self.subTest(here=here, target=target, torn=torn), \
                        patch.dict(os.environ, caller, clear=True), \
                        patch.object(common, "read_registry", return_value=(reg, torn)), \
                        patch.object(common, "PROJECTS", projects):
                    with older_core():   # pickup's seeds keep the rule on a core without it
                        crossing = session_lineage.scope_crossing(common, str(projects / target), str(projects / here), "inside")
                    self.assertEqual(crossing, "" if kept else "torn" if torn else "out")
                    env = common.session_launch_env_into(str(projects / target), caller, str(projects / here))
                    self.assertEqual(env.get(KEY), "claude-code:inside" if kept else None)
                    with patch.object(os, "getcwd", return_value=str(projects / target)), \
                            patch.object(sys, "argv", ["-c", str(CORE), str(projects / here)]), \
                            patch.object(sys, "path", list(sys.path)), contextlib.redirect_stdout(out):
                        exec(snippet, {})
                    self.assertEqual(KEY + "=claude-code:inside" in out.getvalue(), kept)
                    self.assertIn("-u\nCLAUDE_CODE_SESSION_ID\n", out.getvalue())

    def test_gate_children_reset_lineage(self):
        core = SimpleNamespace(session_launch_env=common.session_launch_env, token_login_env=lambda e: {})
        m = functions(CORE.parent / "bin/gate", "claude_env", os=os,
                      _jev_module=lambda: SimpleNamespace(common=core))
        self.assertEqual(m.claude_env({"CLAUDE_CODE_SESSION_ID": "caller", KEY: "codex:old"})[KEY], "claude-code:caller")
        self.assertNotIn(KEY, m.claude_env({KEY: "codex:old"}))
        child = m.claude_env({"REGATTA_BUILD_AGENT": "codex", "CODEX_THREAD_ID": "parent"})
        self.assertEqual(child[KEY], "codex:parent")
        self.assertNotIn("REGATTA_BUILD_AGENT", child)
        child["CLAUDE_CODE_SESSION_ID"] = "real-claude"
        self.assertEqual(common.session_launch_env(child)[KEY], "claude-code:real-claude")

    @unittest.skipUnless((B / "remedy.py").exists(), "no merge judge in this tree (it is not published)")
    def test_merge_judge_names_the_carried_caller(self):
        import remedy

        class ChildReached(BaseException):
            pass

        for env, launcher, expected in (({"DISPATCH_LAUNCHED_BY": "codex:builder"}, None, "codex:builder"),
                                        ({"DISPATCH_LAUNCHED_BY": "claude-code:asked"}, "codex:builder", "codex:builder"),
                                        ({"CLAUDE_CODE_SESSION_ID": "caller"}, None, "claude-code:caller"),
                                        ({"DISPATCH_LAUNCHED_BY": "", "CLAUDE_CODE_SESSION_ID": "caller"}, None, None)):
            box = SimpleNamespace(temp=SANDBOX.name, run=Mock(side_effect=ChildReached), stop=Mock(),
                                  environ=lambda base, drop=(), add=None: dict({k: v for k, v in base.items() if k not in drop}, **add))
            with patch.dict(os.environ, {KEY: "codex:stale", **env}, clear=True), patch.object(remedy, "caches", return_value={}), \
                    patch.object(remedy, "box", return_value=contextlib.nullcontext(box)), self.assertRaises(ChildReached):
                remedy.claude_ask(launcher=launcher)("judge", 5, SANDBOX.name)
            child = box.run.call_args.kwargs["env"]
            self.assertEqual(child.get(KEY), expected)
            self.assertNotIn("CLAUDE_CODE_SESSION_ID", child)

    def test_queued_finish_validates_launcher(self):
        m = self.queue
        for launcher in ("codex:parent", "claude-code:Parent._:-9"):
            e = {"tip": "a" * 40, "finish": {"by": "typed", "rule": "C", "launched_by": launcher}}
            self.assertIsNone(m.finish_bad(e))
            for invalid in ("", "bad", "codex:a/b", "codex:" + "x" * 129, 7):
                e["finish"]["launched_by"] = invalid
                self.assertIn("launched_by", m.finish_bad(e))

    def test_build_queue_record_recovery_and_invalid_references(self):
        q = self.queue
        with tempfile.TemporaryDirectory() as tmp:
            record = {"repo": tmp, "branch": "claude/laptop/2026-12-14-lineage", "launched_by": "codex:parent"}
            with patch.object(q, "repo_word", side_effect=str):
                entry = q.entry_of_record(record, "laptop", 100)
            self.assertEqual(entry["env"]["DISPATCH_LAUNCHED_BY"], "codex:parent")
            self.assertIsNone(q.bad_args(entry))
            for invalid in ("", "codex:a/b", "9codex:parent", "-:parent", "x" * 41 + ":parent", 7):
                entry["env"]["DISPATCH_LAUNCHED_BY"] = invalid
                self.assertIn("DISPATCH_LAUNCHED_BY", q.bad_args(entry))

    def test_older_core_drops_optional_metadata_and_claims_both_queue_kinds(self):
        q = self.queue
        with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as stack:
            (Path(tmp) / ".git").mkdir()
            stack.enter_context(patch.object(q, "host_name", return_value="other-host"))
            stack.enter_context(patch.object(q, "repo_path", return_value=Path(tmp)))
            for name in ("eligibility", "floor_refusal", "prefer_wait", "logins_fence"):
                stack.enter_context(patch.object(q, name, return_value=None))
            stack.enter_context(patch.object(q, "refusal_active", return_value=False))
            for kind in (None, q.FINISH):
                entry = {"state": "queued", "repo": tmp, "branch": "claude/laptop/2026-12-18-lineage-queue"}
                if kind:
                    entry.update(kind=kind, tip="a" * 40,
                                 finish={"by": "typed", "rule": "C", "launched_by": "codex:parent"})
                    fields, key = entry["finish"], "launched_by"
                else:
                    entry["env"] = {"DISPATCH_LAUNCHED_BY": "codex:parent"}
                    fields, key = entry["env"], "DISPATCH_LAUNCHED_BY"
                self.assertIsNone(q.bad_args(entry))
                self.assertIsNone(q.claimable(entry, "laptop"))
                self.assertIn(key, fields)
                expected = json.loads(json.dumps(entry))
                expected["finish" if kind else "env"].pop(key)
                with older_core():
                    self.assertIsNone(q.claimable(entry, "laptop"))
                    self.assertIsNone(q.bad_args(entry))
                    if kind:
                        self.assertIsNone(q.finish_bad(entry))
                self.assertEqual(entry, expected)

    def test_recorded_builder_reaches_both_merge_roads(self):
        class ChildReached(BaseException):
            pass

        import vendorlib
        # known: the builder's conversation names the merge; not yet (a start merge before the first turn): the caller
        # dispatch carried stays, as an unset launcher on the builder's own turn, as the carried value on dispatch's
        for cli, native, known in itertools.product(("codex", "antigravity"), (False, True), (True, False)):
            with self.subTest(cli=cli, native=native, known=known), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                captured = []

                def capture(*args, **kwargs):
                    captured.append(kwargs.get("launcher") if native else kwargs["env"]["DISPATCH_LAUNCHED_BY"])
                    raise ChildReached()

                def git(*args):
                    if args[1:3] == ("status", "--porcelain"):
                        return ""
                    return str(root / "git") if "--git-common-dir" in args else "before"

                vendor = SimpleNamespace(common=common, session_lineage=session_lineage, CLIS={"codex": "codex", "antigravity": "agy"},
                                         HERE=B, git=git, Refused=RuntimeError, Held=RuntimeError,
                                         Tainted=ValueError, TurnSilent=vendorlib.TurnSilent,
                                         limits_gate=lambda *a: (None, None, None), turn=capture,
                                         preflight=lambda *a, **k: None, prompt_cap=lambda *a: 10 ** 6,
                                         lineage_into=vendorlib.lineage_into, on_ci=lambda *a: False)
                owner = {"session": "synthetic", "pause": threading.Event(), "lock": threading.Lock()}
                state = {"conversation": None, "topic": "lineage", "repo": str(root)}
                fake_subprocess = SimpleNamespace(run=lambda *a, **k: SimpleNamespace(returncode=1, stdout="", stderr=""),
                                                  Popen=capture, STDOUT=subprocess.STDOUT, TimeoutExpired=subprocess.TimeoutExpired)
                m = nested_functions(B / "run-vendor", "thread", "merge_main", "merge_run", "merge_turn", "merge_judge",
                    "_owner_guard", "_take_merge_owner", "_drop_merge_owner",
                    os=os, sys=sys, time=time, contextlib=contextlib, Path=Path, re=re, subprocess=fake_subprocess,
                    v=vendor, a=SimpleNamespace(cli=cli, model="test", effort="high", origin=""),
                    state=state, state_lock=threading.Lock(), env={}, save_state=Mock(), turn_began=Mock(),
                    merge_owner=owner, first_ask=lambda: True, wt=root, gd=root / "git", branch="branch", main="main", record=root / "record",
                    dispatch_mode="default", remaining=lambda: 1000, merge_mode=lambda *a: "default",
                    merge_left=lambda *a: None, fetch_main=lambda *a: None, git_id=Mock(side_effect=RuntimeError("conflict")),
                    unmerged=lambda *a: ["f"], planmerge=SimpleNamespace(settle=lambda *a: False),
                    MergeHeld=RuntimeError, MERGE_MODES=("default",), MERGE_FLOOR=0, MERGE_TIMEOUT=1000,
                    MERGE_MODEL="test", MERGE_EFFORT="high",
                    builder_rows=lambda: [vendor.CLIS[cli]] if native else [], merge_home=lambda *a: root / "merge/home",
                    ledger_locked=lambda *a: contextlib.nullcontext(), merge_ledger=lambda *a: [], merge_note=Mock(),
                    merge_prompt=lambda *a, session="": "merge", merge_suites=lambda *a: [],
                    conflict_snapshot=lambda *a: ({}, []), merge_marker_size=lambda *a: 0,
                    merge_turn_prompt=lambda *a: "merge", file_bound=lambda *a, **k: contextlib.nullcontext(),
                    identity_args=lambda *a: [], drop_scratch=lambda *a: None,
                    pid=Mock(), usage=Mock(), home={},
                    # main's cross-vendor judge and the merge turn's checkpoint pause, stood in (no spend, no watcher)
                    merge_judge_for=lambda *a, **k: ("judge", "test", None),
                    checkpoints=SimpleNamespace(during_turn=lambda **k: contextlib.nullcontext(), trusted=lambda: None),
                    remedy=SimpleNamespace(CLAUDE_CAP=10 ** 6, JUDGE_MIN=1, JUDGE_MAX=1, sized=lambda *a: (None, 1), too_large=lambda *a: None),
                    merge_cap=lambda *a: 10 ** 6,
                    MERGE_CHECK_MIN=1, MERGE_CHECK_MAX=1, proc_start=lambda *a: None, MERGE_LIVE="merge-run-live",
                    MERGE_JUDGE_LOSSES=3, MERGE_LEFT="merge-run-left", MERGE_WAITS=3,
                    MERGE_TRAILER="Merge-run: suites passed", MERGE_VERDICT="MERGED: suites passed",
                    ForNow=RuntimeError, MergeJudgeLost=RuntimeError, MergeWait=RuntimeError, signal=signal,
                    named=lambda files, cap=40: ", ".join(files), interrupted=lambda row: False,
                    clean_merge_scratch=lambda *a: None, child_ran=Mock(), merge_started=lambda *a, **k: False)
                environment = {} if native else {"VENDOR_MERGE_RUN": "fixture-dispatch"}
                environment["DISPATCH_LAUNCHED_BY"] = "claude-code:caller"
                with patch.dict(os.environ, environment, clear=True), patch.object(common, "write_owner"):
                    if known:
                        m.thread("native-builder")
                    self.assertNotIn("conversation", owner, "the lock owner is deliberately not conversation state")
                    with self.assertRaises(ChildReached):
                        m.merge_main()
                expected = cli + ":native-builder" if known else (None if native else "claude-code:caller")
                self.assertEqual(captured, [expected])

    def test_vendor_merge_turn_child_environments(self):
        import vendorlib as vendor

        class ChildReached(BaseException):
            pass

        for cli, modern in itertools.product(("codex", "antigravity"), (True, False)):
            with self.subTest(cli=cli, modern=modern), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                captured = []

                def run_child(*args, **kwargs):
                    captured.append(kwargs["env"])
                    raise ChildReached()

                class TurnBox:
                    temp = tmp
                    close = Mock()
                    stop = Mock()

                    def __init__(self):
                        self._stack = contextlib.ExitStack()

                    def __enter__(self):
                        return self

                    def __exit__(self, *args):
                        self._stack.close()
                        return False

                    environ = staticmethod(lambda env, **kw: env)
                    render = staticmethod(lambda **kw: {})
                    run = staticmethod(run_child)

                box = TurnBox()
                hooks = root / "config/hooks.json"
                hooks.parent.mkdir()
                hooks.write_text("{}")
                with contextlib.ExitStack() as stack:
                    if not modern:
                        stack.enter_context(older_core())
                    stack.enter_context(patch.object(vendor, "fence"))
                    stack.enter_context(patch.object(vendor, "codex_guards", return_value=None))
                    stack.enter_context(patch.object(vendor.renderrelay, "broker_chrome", return_value=None))
                    stack.enter_context(patch.object(vendor.renderrelay, "turn_roots", return_value=[]))
                    stack.enter_context(patch.object(vendor.codex, "_argv", return_value=["fixture-codex", "exec"]))
                    stack.enter_context(patch.object(vendor.codex, "scratch_parent", return_value=tmp))
                    stack.enter_context(patch.object(vendor.vendorbox, "Box", return_value=box))
                    stack.enter_context(patch.object(vendor.agybuild, "guards", return_value={}))
                    stack.enter_context(patch.object(vendor.agybuild, "git_trust", return_value={}))
                    stack.enter_context(patch.object(vendor.agybuild.agy, "git_dirs", return_value=[]))
                    stack.enter_context(patch.object(vendor.agybuild.agy, "_argv", return_value=["fixture-agy"]))
                    with self.assertRaises(ChildReached):
                        vendor.turn(cli, root, "merge", model="test", home={"GEMINI_CLI_HOME": tmp},
                                    _identity=(None, None, None), launcher=cli + ":native-builder")
                self.assertEqual(captured[0].get(KEY), cli + ":native-builder" if modern else None)

    def test_finish_serialization_then_landing_recovery(self):
        af = common.load_source("launch_test_finish", str(B / "autofinish-run"))
        q = self.queue
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo, wt, gd = root / "repo", root / "wt", root / "git"
            (repo / ".git").mkdir(parents=True)
            wt.mkdir()
            branch = "claude/laptop/2026-12-14-lineage"
            state = {"session": "child", "tip": "a" * 40, "by": "typed", "rule": "C", "launched_by": "codex:parent"}
            af.write_state(SimpleNamespace(state_dir=str(gd / "claude")), state)
            self.assertEqual(json.loads((gd / "claude" / af.STATE).read_text())["launched_by"], "codex:parent")
            folder = root / "queue-local" / q.OLD_LAND
            folder.mkdir(parents=True)
            (folder / "entry.json").write_text(json.dumps({"state": "queued", "repo": str(repo), "branch": branch}))
            captured = []

            def put(ops, message):
                captured.extend(op["entry"] for op in ops)
                return ["queued"]

            with patch.object(q, "cache", return_value=root), patch.object(q, "repo_path", side_effect=Path), \
                    patch.object(q, "repo_word", side_effect=str), patch.object(q, "worktree_of", return_value=wt), \
                    patch.object(q, "git_in", return_value=(0, str(gd))), patch.object(q, "event"), \
                    patch.object(q, "route", return_value=(SimpleNamespace(do=put), False)):
                q.drain_land("laptop")
            self.assertEqual(len(captured), 1)
            self.assertEqual(captured[0]["finish"]["launched_by"], "codex:parent")
            self.assertIsNone(q.bad_args(captured[0]))


if __name__ == "__main__":
    unittest.main()
