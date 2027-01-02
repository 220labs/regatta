"""Offline cases for lib/mirror_send.py: Candidate 3 text fence and single-read judge() (mirror-push-split S3/S22/S27, D2-C/D3-A).

Covers every verdict (`send`, `hold`, `withdraw`), `not snap.whole`, NFC/NFD and >U+FFFF paths and transcript slugs,
longest-slug `-projects-<slug>-` with `<conf>-x`/`.x`, tilde/home-env glob-hit spellings, recorded external
worktrees, a path only named in text (sends) against one in a tool call or an attached file (`opened`, S27), open-repo
worktrees under a confidential glob, D3-A passed-over rows (`auto_mode_rules` attachments and `api-request*` rows cut
unjudged bar their `cwd`, 0 kept `cwd` withdraws), lines without `cwd` dropped while `forked-from` and U+2028 are staged
byte for byte, concurrent appends (0 unjudged bytes), NUL/malformed/RecursionError beside an opening call, `0700`/`0600`
modes under umask `002` with preserved `mtime`, `merge()`, and 0 NAS lookups."""
from __future__ import annotations

import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import random
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

MOD = Path(__file__).resolve().parents[1]
_scratch = tempfile.TemporaryDirectory(prefix="Ms-")
T = Path(_scratch.name).resolve()
unittest.addModuleCleanup(_scratch.cleanup)
U, CFG, REAL, NAS, OUT = T / "u", T / "cfg", T / "real", T / "net", T / "Work"
P = U / "projects"
for _d in (U, CFG / "regatta", CFG / "wharf", CFG / "lighthouse", REAL, NAS, OUT):
    _d.mkdir(parents=True)
P.symlink_to(REAL)   # projects is a link under HOME, as on a Mac with a linked projects folder
(CFG / "lighthouse" / "nas").write_text(f"{NAS}\n")
(CFG / "regatta" / "guarded").write_text("tool\n")
# git 2.54's upkeep after a commit prunes a hand-made worktree record, in the background: off here
(T / "gitconfig").write_text("[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n"
                             "[maintenance]\n\tauto = false\n[gc]\n\tauto = 0\n")
ENV = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "REGATTA", "DISPATCH", "GIT_", "XDG_"))}
ENV.update(HOME=str(U), REGATTA_CONFIG=str(CFG), REGATTA_PROJECTS=str(P), GIT_CONFIG_GLOBAL=str(T / "gitconfig"))
os.environ.clear()
os.environ.update(ENV)
sys.path[:0] = [str(MOD / "lib"), str(MOD.parent / "regatta" / "hooks"), str(MOD.parent / "regatta" / "tests")]
import own_config  # noqa: E402
own_config.own(str(T), "test_mirror_send.py")
import common  # noqa: E402
import mirror_send  # noqa: E402
import nolookup  # noqa: E402
import openplace  # noqa: E402

common.PROJECTS = P
openplace.GIT_WAIT = 60
REGISTRY = CFG / "wharf" / "repos.json"
not_root = unittest.skipIf(os.geteuid() == 0, "root reads a mode-0 file or folder")


def git(at: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(at), *args], check=True, capture_output=True)


def repo(at: Path, commit: bool = False) -> Path:
    at.mkdir(parents=True, exist_ok=True)
    git(at, "init", "-q")
    if commit:
        git(at, "commit", "-q", "--allow-empty", "-m", "init")
    return at


def worktree(main: Path, at: Path) -> Path:
    git(main, "worktree", "add", "-q", "--detach", str(at))
    return at


def register(repos, conf=(), **more) -> openplace.Snapshot:
    repos = repos if isinstance(repos, dict) else dict.fromkeys(repos, {})
    REGISTRY.write_text(json.dumps({"repos": repos, "scopes": {"shut": {"confidential": True, "repos": list(conf)}}, **more}))
    return openplace.snapshot()


def write_raw(path: Path, lines: list[bytes]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"".join(lines))
    return path


def jline(obj: object, *, ensure_ascii: bool = False) -> bytes:
    return (json.dumps(obj, ensure_ascii=ensure_ascii) + "\n").encode("utf-8")


def call(given: str, cwd: str = "", *, ensure_ascii: bool = False) -> bytes:
    """An assistant row in CWD (the open repo by default) whose one tool call is given GIVEN."""
    block = {"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": given}}
    return jline({"type": "assistant", "cwd": cwd or str(P / "open"), "message": {"role": "assistant", "content": [block]}},
                 ensure_ascii=ensure_ascii)


class Case(unittest.TestCase):
    def setUp(self):
        for root in (REAL, NAS, OUT):
            for entry in list(root.iterdir()):
                if entry.is_symlink() or entry.is_file():
                    entry.unlink()
                else:
                    shutil.rmtree(entry)
        for entry in list(U.iterdir()):
            if entry.name == "projects":
                continue
            if entry.is_symlink() or entry.is_file():
                entry.unlink()
            else:
                shutil.rmtree(entry)
        self.run_dir = Path(tempfile.mkdtemp(dir=T))
        self.addCleanup(lambda: shutil.rmtree(self.run_dir, ignore_errors=True))
        self.open_repo = repo(REAL / "open", commit=True)
        self.sec_repo = repo(REAL / "sec", commit=True)

    def stage_path(self, name: str = "s.jsonl") -> Path:
        return self.run_dir / "stage" / ".claude" / "projects" / "slug" / name


class VerdictsAndStaging(Case):
    def test_deep_path_set_bounds_factoring(self):
        snap = register(["open"])
        base = str(P / "sealed")
        places = frozenset(base + "/" + "a/" * n + "leaf" for n in range(500))
        with mock.patch.object(mirror_send, "text_fence", return_value=(
                frozenset(), frozenset(), (str(P),), places)):
            fence = mirror_send.build_fence(snap)
        for n in (0, 31, 32, 250, 499):
            rel = "sealed/" + "a/" * n + "leaf"
            for text in (str(P / rel), "projects/" + rel, "-projects-" + common.project_slug(rel)):
                self.assertTrue(fence.hit_text(text + "/file"), text)
        self.assertFalse(fence.hit_text(str(P / "open" / "file")))
        # Nested terminal prefixes must keep choosing the longest slug after flattening.
        slugs = {"-projects-" + "a-" * n + "a" for n in range(500)}
        pattern = mirror_send._compile_alt(slugs, "", mirror_send._SLUG_END)
        longest = max(slugs, key=len)
        self.assertEqual(pattern.match(longest + "-child").group(), longest)

    def test_factored_literals_match_unfactored_oracle(self):
        rng = random.Random(4)
        roots = {"projects/sec", "projects/sec.x", "projects/sec-x", "~" + "/projects/sec"}
        paths = roots | {f"{p}/worktrees/topic-{i:03d}" for p in roots for i in range(150)}
        for suffix in (mirror_send._PATH_END, mirror_send._SLUG_END):
            literals = paths if suffix == mirror_send._PATH_END else {p.replace("/", "-") for p in paths}
            for prefix in ("", mirror_send._LEFT_BOUND):
                factored = mirror_send._compile_alt(literals, prefix, suffix)
                oracle = re.compile(prefix + "(?:" + "|".join(
                    re.escape(s) for s in sorted(literals, key=lambda s: (-len(s), s))) + ")" + suffix)
                self.assertLess(len(factored.pattern), len(oracle.pattern) // 3)
                choices = sorted(literals)
                for _ in range(2000):
                    text = rng.choice(("", "x", " ", "\\n", ".")) + rng.choice(choices)
                    text += rng.choice(("", "/x", "-x", ".x", "x", ".", " ", "-worktrees-topic-014"))
                    self.assertEqual(bool(factored.search(text)), bool(oracle.search(text)), text)
                    # Slug length decides whether a longer open key may excuse a confidential hit.
                    if suffix == mirror_send._SLUG_END:
                        a, b = factored.search(text), oracle.search(text)
                        self.assertEqual(a.span() if a else None, b.span() if b else None, text)

    def test_send_open_and_guarded_under_d2_c(self):
        guarded = repo(REAL / "oss" / "tool")
        snap = register(["open", "oss/tool", "sec"], ["sec"])
        src_open = write_raw(self.run_dir / "open.jsonl", [jline({"cwd": str(P / "open"), "text": "hello"})])
        dst_open = self.stage_path("open.jsonl")
        v_open = mirror_send.judge(src_open, snap, stage=dst_open)
        self.assertEqual((v_open.action, v_open.reason, v_open.open_seen, v_open.guarded), ("send", "open", True, False))
        self.assertEqual(dst_open.read_bytes(), src_open.read_bytes())

        # D2-C keeps guarded lines intact and sends them.
        src_g = write_raw(self.run_dir / "g.jsonl", [jline({"cwd": str(guarded), "text": "guarded work"})])
        dst_g = self.stage_path("g.jsonl")
        v_g = mirror_send.judge(src_g, snap, stage=dst_g)
        self.assertEqual((v_g.action, v_g.reason, v_g.guarded), ("send", "guarded", True))
        self.assertEqual(dst_g.read_bytes(), src_g.read_bytes())

        # stage=None (--counts road) writes no stage files and still reports post-filter counts.
        dst_none = self.run_dir / "never-made" / "x.jsonl"
        v_none = mirror_send.judge(src_open, snap, stage=None)
        self.assertEqual((v_none.action, v_none.lines_kept, v_none.bytes_out), ("send", 1, len(src_open.read_bytes())))
        self.assertFalse(dst_none.parent.exists())

    def test_lines_without_cwd_dropped_and_forked_from_plus_u2028_kept_byte_for_byte(self):
        snap = register(["open", "sec"], ["sec"])
        keep1 = ('{"cwd":"' + str(P / "open") + '","text":"a\u2028b"}\n').encode("utf-8")
        fork = jline({"type": "forked-from", "sessionId": "s2", "from": {"sessionId": "s1", "host": "h"}, "cutoff": "2026-12-25T00:00:00Z"})
        keep2 = jline({"cwd": str(P / "open"), "type": "assistant", "text": "ok"})
        drops = [
            jline({"type": "last-prompt", "lastPrompt": "latest"}),
            jline({"type": "custom-title", "customTitle": "my title"}),
            jline({"type": "ai-title", "title": "auto"}),
            jline({"type": "queue-operation", "operation": "enqueue"}),
            jline({"type": "api-request-start", "id": "r1"}),
            jline({"cwd": "", "type": "user", "text": "empty cwd"}),
            jline({"cwd": 42, "type": "user", "text": "non-string cwd"}),
        ]
        src = write_raw(self.run_dir / "mix.jsonl", [keep1, *drops, fork, keep2])
        dst = self.stage_path("mix.jsonl")
        v = mirror_send.judge(src, snap, stage=dst)
        self.assertEqual((v.action, v.lines_kept, v.lines_dropped), ("send", 3, len(drops)))
        staged = dst.read_bytes()
        self.assertEqual(staged, keep1 + fork + keep2)
        self.assertIn(b"\xe2\x80\xa8", staged)

    def test_passed_over_rows_cut_unjudged_and_absent_from_stage(self):
        snap = register(["open", "sec"], ["sec"])
        open_cwd = str(P / "open")
        user_line = jline({"type": "user", "cwd": open_cwd, "message": {"role": "user", "content": "clean"}})
        passed_rows = [
            ("auto_mode_rules-with-cwd", jline({
                "type": "attachment", "cwd": open_cwd,
                "attachment": {"type": "auto_mode_rules", "text": f"Read(//{P / 'sec'}/**)"},
            })),
            ("auto_mode_rules-no-cwd", jline({
                "type": "attachment",
                "attachment": {"type": "auto_mode_rules", "text": "projects/sec"},
            })),
            ("api-request-with-cwd", jline({"type": "api-request", "cwd": open_cwd, "params": str(P / "sec")})),
            ("api-request-blob-with-cwd", jline({"type": "api-request-blob", "cwd": open_cwd, "blob": "projects/sec"})),
            ("api-request-blob-no-cwd", jline({"type": "api-request-blob", "blob": "projects/sec"})),
            ("api-request-shape-with-cwd", jline({"type": "api-request-shape", "cwd": open_cwd, "shape": "projects/sec"})),
            ("api-request-start-with-cwd", jline({"type": "api-request-start", "cwd": open_cwd, "info": "projects/sec"})),
        ]
        for label, skipped in passed_rows:
            src = write_raw(self.run_dir / f"pass-{label}.jsonl", [skipped, user_line])
            dst = self.run_dir / f"st-pass-{label}" / "s.jsonl"
            v = mirror_send.judge(src, snap, stage=dst)
            self.assertEqual((v.action, v.reason, v.lines_kept, v.lines_dropped), ("send", "open", 1, 1), (label, v))
            self.assertEqual(dst.read_bytes(), user_line, label)

        # Both kinds together in one session still send with only the user line staged.
        both = write_raw(self.run_dir / "pass-both.jsonl", [passed_rows[0][1], passed_rows[3][1], user_line])
        dst_both = self.stage_path("pass-both.jsonl")
        v_both = mirror_send.judge(both, snap, stage=dst_both)
        self.assertEqual((v_both.action, v_both.lines_kept, v_both.lines_dropped), ("send", 1, 2))
        self.assertEqual(dst_both.read_bytes(), user_line)

    def test_a_confidential_path_only_named_in_text_sends(self):
        snap = register(["open", "sec"], ["sec"])
        fence = mirror_send.build_fence(snap)
        cwd, sec = str(P / "open"), str(P / "sec")

        def said(kind: str, content: object, **more) -> dict:
            return {"type": kind, "cwd": cwd, "message": {"role": kind, "content": content}, **more}

        def attached(**att) -> dict:
            return {"type": "attachment", "cwd": cwd, "attachment": att}

        answer = {"type": "tool_result", "tool_use_id": "t1", "content": f"found {sec}/a"}
        rows = {
            "person": said("user", f"look at {sec}/a.py"),
            "person-block": said("user", [{"type": "text", "text": "projects/sec"}]),
            "model": said("assistant", [{"type": "text", "text": f"{sec} is closed"}, {"type": "thinking", "thinking": sec}]),
            "answer": said("user", [answer], toolUseResult={"stdout": f"{sec}/a", "filePath": f"{sec}/a"}),
            "refusal": said("user", [{**answer, "is_error": True}], toolUseResult=f"Error: {sec} is fenced"),
            "call-id-and-name": said("assistant", [{"type": "tool_use", "id": sec, "name": "projects/sec", "input": {}}]),
            "call-in-words": said("user", json.dumps({"type": "tool_use", "input": {"file_path": sec}})),
            "title": {"type": "custom-title", "customTitle": "work in projects/sec"},
            "ai-title": {"type": "ai-title", "title": "projects/sec summary"},
            "last-prompt": {"type": "last-prompt", "lastPrompt": "checked projects/sec"},
            "snapshot": {"type": "file-history-snapshot", "snapshot": {"trackedFileBackups": {sec: {"path": sec}}}},
            "deny-rule": attached(type="auto_mode_rules", text=f"Read(/{sec}/**)"),
            "listing": attached(type="directory", path=str(P), displayPath="..", content="open\nsec\nprojects/sec"),
            "attached-text": attached(type="nested_memory", path=f"{cwd}/CLAUDE.md", content={"path": f"{cwd}/CLAUDE.md", "content": sec}),
            "hook": attached(type="hook_success", command=f"ls {sec}", stdout=sec),
            "attachment-not-a-dict": {"type": "attachment", "cwd": cwd, "attachment": sec},
            "attachment-key-on-a-prompt": said("user", "hi", attachment={"filename": sec}),
        }
        plain = jline(said("user", "clean"))
        for label, row in rows.items():
            line = jline(row)
            self.assertTrue(fence.hit_text(line.decode()), label)   # the row does name it
            src = write_raw(self.run_dir / f"named-{label}.jsonl", [plain, line])
            dst = self.run_dir / f"st-named-{label}" / "s.jsonl"
            v = mirror_send.judge(src, snap, fence=fence, stage=dst)
            self.assertEqual((v.action, v.reason), ("send", "open"), (label, v))
            left = line if "cwd" in row and label != "deny-rule" else b""   # what leaves is as before S27
            self.assertEqual(dst.read_bytes(), plain + left, label)

    def test_a_tool_call_or_attached_file_that_names_one_withdraws(self):
        snap = register(["open", "sec"], ["sec"])
        cwd, sec = str(P / "open"), str(P / "sec")
        plain = jline({"type": "user", "cwd": cwd, "message": {"role": "user", "content": "clean"}})

        def used(given: object, kind: str = "tool_use") -> dict:
            return {"type": "assistant", "cwd": cwd, "message": {"content": [
                {"type": "text", "text": "ok"}, {"type": kind, "id": "t1", "name": "X", "input": given}]}}

        def answered(**more) -> dict:
            return {"type": "user", "cwd": cwd, "message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "content": "", **more}]}}

        def attached(**att) -> dict:
            return {"type": "attachment", "attachment": att}

        read = used({"file_path": f"{sec}/a.py"})
        cases = {
            "no-answer": [read],
            "worked": [read, answered()],
            "failed": [read, answered(is_error=True)],
            "deep-value": [used({"edits": [{"at": [1, None, {"to": f"see {sec}/a"}]}]})],
            "deep-key": [used({"files": {f"{sec}/a": True}})],
            "bare-string-input": [used(f"cat {sec}/a")],
            "a-brief-for-an-agent": [used({"prompt": "read projects/sec"})],
            "second-line-of-a-script": [used({"command": "cd /\nls projects/sec"})],
            "server-tool": [used({"q": sec}, "server_tool_use")],
            "mcp-tool": [used({"q": sec}, "mcp_tool_use")],
            "inside-a-progress-row": [{"type": "progress", "data": {"message": read}}],
            "a-row-with-no-cwd": [{"type": "assistant", "message": read["message"]}],
            "file": [attached(type="file", filename=f"{sec}/a", displayPath="../sec/a", content={"file": {"content": "x"}})],
            "file-inside": [attached(type="file", content={"type": "text", "file": {"filePath": f"{sec}/a"}})],
            "folder": [attached(type="directory", path=sec, content="a")],
            "memory": [attached(type="nested_memory", path=f"{sec}/CLAUDE.md")],
            "instructions": [attached(type="instructions", files=[{"path": f"{cwd}/CLAUDE.md"}, {"path": f"{sec}/CLAUDE.md"}])],
            "resource": [attached(type="mcp_resource", uri=f"file://{sec}/a")],
        }
        for label, rows in cases.items():
            src = write_raw(self.run_dir / f"opened-{label}.jsonl", [plain, *map(jline, rows)])
            dst = self.run_dir / f"st-opened-{label}" / "s.jsonl"
            v = mirror_send.judge(src, snap, stage=dst)
            self.assertEqual((v.action, v.reason), ("withdraw", "opened"), (label, v))
            self.assertFalse(dst.parent.exists(), label)

        # A confidential cwd needs no tool call, and is the reason given where there is one too.
        for rows in ([], [read]):
            src = write_raw(self.run_dir / "conf-cwd.jsonl", [plain, jline({"type": "user", "cwd": sec}), *map(jline, rows)])
            v = mirror_send.judge(src, snap)
            self.assertEqual((v.action, v.reason), ("withdraw", "confidential"), v)

    def test_passed_over_cwd_still_judged_and_zero_kept_cwd_withdraws(self):
        guarded = repo(REAL / "oss" / "tool")
        snap = register(["open", "oss/tool", "sec"], ["sec"])
        open_cwd = str(P / "open")
        user_open = jline({"type": "user", "cwd": open_cwd, "text": "ok"})
        fork = jline({"type": "forked-from", "sessionId": "f"})

        # Confidential cwd on either passed-over kind still withdraws as confidential.
        for label, row in (
            ("auto_mode_rules-conf", jline({"type": "attachment", "cwd": str(P / "sec"), "attachment": {"type": "auto_mode_rules"}})),
            ("api-request-conf", jline({"type": "api-request-blob", "cwd": str(P / "sec")})),
        ):
            src = write_raw(self.run_dir / f"{label}.jsonl", [user_open, row])
            dst = self.run_dir / f"st-{label}" / "s.jsonl"
            v = mirror_send.judge(src, snap, stage=dst)
            self.assertEqual((v.action, v.reason), ("withdraw", "confidential"), (label, v))
            self.assertFalse(dst.parent.exists(), label)

        # Gone or guarded cwd on passed-over rows is judged like any other cwd.
        gone_att = jline({"type": "attachment", "cwd": str(P / "open" / "missing"), "attachment": {"type": "auto_mode_rules"}})
        v_gone = mirror_send.judge(write_raw(self.run_dir / "gone-att.jsonl", [user_open, gone_att]), snap)
        self.assertEqual((v_gone.action, v_gone.reason), ("hold", "gone"))
        guard_att = jline({"type": "attachment", "cwd": str(guarded), "attachment": {"type": "auto_mode_rules"}})
        dst_g = self.stage_path("guard-att.jsonl")
        v_guard = mirror_send.judge(write_raw(self.run_dir / "guard-att.jsonl", [user_open, guard_att]), snap, stage=dst_g)
        self.assertEqual((v_guard.action, v_guard.reason, v_guard.guarded, v_guard.lines_kept), ("send", "guarded", True, 1))
        self.assertEqual(dst_g.read_bytes(), user_open)

        # A session whose only cwd lines were cut withdraws (even beside forked-from), leaving 0 stage files.
        att_open = jline({"type": "attachment", "cwd": open_cwd, "attachment": {"type": "auto_mode_rules"}})
        api_open = jline({"type": "api-request-blob", "cwd": open_cwd})
        for label, lines in (
            ("att-only", [att_open]),
            ("att-and-fork", [att_open, fork]),
            ("api-only", [api_open]),
            ("both-only", [att_open, api_open, fork]),
        ):
            src = write_raw(self.run_dir / f"nok-{label}.jsonl", lines)
            dst = self.run_dir / f"st-nok-{label}" / "s.jsonl"
            v = mirror_send.judge(src, snap, stage=dst)
            self.assertEqual((v.action, v.reason, v.lines_kept, v.bytes_out), ("withdraw", "no kept cwd", 0, 0), (label, v))
            self.assertFalse(dst.parent.exists(), label)

        # Passed-over row without any cwd in the file still holds ("no cwd"), and malformed beside cut cwd holds ("malformed").
        att_no_cwd = jline({"type": "attachment", "attachment": {"type": "auto_mode_rules", "text": "projects/sec"}})
        v_nocwd = mirror_send.judge(write_raw(self.run_dir / "att-nocwd.jsonl", [att_no_cwd]), snap)
        self.assertEqual((v_nocwd.action, v_nocwd.reason), ("hold", "no cwd"))
        v_mal = mirror_send.judge(write_raw(self.run_dir / "att-mal.jsonl", [att_open, b"{bad\n"]), snap)
        self.assertEqual((v_mal.action, v_mal.reason), ("hold", "malformed"))
        v_mal_hit = mirror_send.judge(write_raw(self.run_dir / "att-mal-hit.jsonl", [att_open, b"{bad projects/sec\n"]), snap)
        self.assertEqual((v_mal_hit.action, v_mal_hit.reason), ("hold", "malformed"))
        v_call = mirror_send.judge(write_raw(self.run_dir / "att-call.jsonl", [att_open, call("ls projects/sec")]), snap)
        self.assertEqual((v_call.action, v_call.reason), ("withdraw", "opened"))

    def test_every_cwd_withdraw_verdict_leaves_zero_stage_files(self):
        nested = repo(self.open_repo / "nested")
        hollow = self.open_repo / "hollow"
        (hollow / ".git").mkdir(parents=True)
        outside = OUT / "scratch"
        outside.mkdir()
        snap = register(["open", "sec"], ["sec"])
        cases = [
            (str(P / "sec"), "confidential"),
            (str(P), "holds a confidential place"),
            (str(hollow), "nearer .git"),
            (str(nested), "another repository"),
            (str(outside), "no git answer"),
        ]
        for idx, (cwd, want_reason) in enumerate(cases):
            src = write_raw(self.run_dir / f"w{idx}.jsonl", [
                jline({"cwd": str(P / "open"), "text": "started open"}),
                jline({"cwd": cwd, "text": "moved"}),
            ])
            dst = self.run_dir / f"st-w{idx}" / "s.jsonl"
            v = mirror_send.judge(src, snap, stage=dst)
            self.assertEqual((v.action, v.reason), ("withdraw", want_reason), (cwd, v))
            self.assertFalse(dst.parent.exists())

    def test_hold_verdicts_and_zero_stage_files(self):
        snap = register(["open", "sec"], ["sec"])
        link = self.run_dir / "link.jsonl"
        real_open = write_raw(self.run_dir / "real.jsonl", [jline({"cwd": str(P / "open")})])
        link.symlink_to(real_open)
        fifo = self.run_dir / "pipe.jsonl"
        os.mkfifo(fifo)
        cases = [
            ("gone", write_raw(self.run_dir / "gone.jsonl", [jline({"cwd": str(P / "open" / "missing")})]), "gone"),
            ("empty", write_raw(self.run_dir / "empty.jsonl", []), "no cwd"),
            ("partial-only", write_raw(self.run_dir / "part.jsonl", [b'{"cwd":"' + str(P / "open").encode() + b'"}']), "no cwd"),
            ("fork-only", write_raw(self.run_dir / "fork.jsonl", [jline({"type": "forked-from", "sessionId": "f"})]), "no cwd"),
            ("no-cwd", write_raw(self.run_dir / "nocwd.jsonl", [jline({"type": "last-prompt", "lastPrompt": "hi"})]), "no cwd"),
            ("nul", write_raw(self.run_dir / "nul.jsonl", [jline({"cwd": str(P / "open")}), b'{"a":"\x00"}\n']), "malformed"),
            ("bad-json", write_raw(self.run_dir / "bad.jsonl", [jline({"cwd": str(P / "open")}), b"{bad\n"]), "malformed"),
            ("non-dict", write_raw(self.run_dir / "arr.jsonl", [jline({"cwd": str(P / "open")}), b"[1,2]\n"]), "malformed"),
            ("bad-utf8", write_raw(self.run_dir / "utf8.jsonl", [jline({"cwd": str(P / "open")}), b'{"a":"\xff"}\n']), "malformed"),
            ("symlink", link, "unreadable"),
            ("missing", self.run_dir / "absent.jsonl", "unreadable"),
            ("fifo", fifo, "not a regular file"),
            ("dir", self.run_dir, "not a regular file"),
        ]
        for label, src, want_reason in cases:
            dst = self.run_dir / f"st-h-{label}" / "s.jsonl"
            v = mirror_send.judge(src, snap, stage=dst)
            self.assertEqual((v.action, v.reason), ("hold", want_reason), (label, v))
            self.assertEqual(v.other_hold, want_reason != "gone", (label, v))
            self.assertFalse(dst.parent.exists())

        # RecursionError injected at the decoder boundary holds cleanly.
        with mock.patch.object(mirror_send.json, "loads", side_effect=RecursionError("deep")):
            dst = self.run_dir / "st-rec" / "s.jsonl"
            v = mirror_send.judge(real_open, snap, stage=dst)
            self.assertEqual((v.action, v.reason), ("hold", "malformed"))
            self.assertFalse(dst.parent.exists())

    @not_root
    def test_unreadable_file_and_unread_cwd_hold_and_not_whole_refuses(self):
        snap = register(["open", "sec"], ["sec"])
        no_read = write_raw(self.run_dir / "m0.jsonl", [jline({"cwd": str(P / "open")})])
        no_read.chmod(0)
        self.addCleanup(lambda: no_read.chmod(0o600))
        dst = self.run_dir / "st-m0" / "s.jsonl"
        v = mirror_send.judge(no_read, snap, stage=dst)
        self.assertEqual((v.action, v.reason), ("hold", "unreadable"))
        self.assertFalse(dst.parent.exists())

        locked = self.open_repo / "locked"
        locked.mkdir()
        locked.chmod(0)
        self.addCleanup(lambda: locked.chmod(0o700))
        src_u = write_raw(self.run_dir / "unread.jsonl", [jline({"cwd": str(locked / "sub")})])
        v_u = mirror_send.judge(src_u, snap, stage=self.run_dir / "st-u" / "s.jsonl")
        self.assertEqual((v_u.action, v_u.reason), ("hold", "unread"))

        # not snap.whole refuses before opening the transcript file.
        unwhole = snap._replace(whole=False)
        with mock.patch.object(os, "open", side_effect=AssertionError("must not open")):
            with self.assertRaises(openplace.Refused):
                mirror_send.text_fence(unwhole)
            with self.assertRaises(openplace.Refused):
                mirror_send.build_fence(unwhole)
            with self.assertRaises(openplace.Refused):
                mirror_send.judge(no_read, unwhole)

    def test_nul_malformed_and_gone_beside_an_opening_call_or_closing_cwd_withdraw(self):
        snap = register(["open", "sec"], ["sec"])
        ok, opens, gone = jline({"cwd": str(P / "open")}), call("cat projects/sec/a"), jline({"cwd": str(P / "open" / "gone")})
        # A line that does not read has no tool call to judge: the session holds, and never leaves.
        for label, bad in (("nul", b'{"x":"\x00 projects/sec"}\n'), ("torn-call", opens[:-3] + b"\n"), ("list", b"[" + opens[:-1] + b"]\n")):
            dst = self.run_dir / f"st-torn-{label}" / "s.jsonl"
            v = mirror_send.judge(write_raw(self.run_dir / f"torn-{label}.jsonl", [ok, bad]), snap, stage=dst)
            self.assertEqual((v.action, v.reason), ("hold", "malformed"), (label, v))
            self.assertFalse(dst.parent.exists(), label)
        cases = [
            ("nul+call", [ok, b'{"x":"\x00"}\n', opens], "opened"),
            ("bad-json+call", [ok, b"{broken\n", opens], "opened"),
            ("gone+call", [gone, opens], "opened"),
            ("nocwd+call", [jline({"type": "assistant", "message": json.loads(opens)["message"]})], "opened"),
            ("gone+conf", [gone, jline({"cwd": str(P / "sec")})], "confidential"),
        ]
        for label, lines, want in cases:
            src = write_raw(self.run_dir / f"wh-{label}.jsonl", lines)
            dst = self.run_dir / f"st-wh-{label}" / "s.jsonl"
            v = mirror_send.judge(src, snap, stage=dst)
            self.assertEqual((v.action, v.reason), ("withdraw", want), (label, v))
            self.assertFalse(dst.parent.exists())

    def test_concurrent_append_leaves_zero_unjudged_bytes(self):
        snap = register(["open", "sec"], ["sec"])
        line1 = jline({"cwd": str(P / "open"), "text": "judged"})
        partial = b'{"cwd":"' + str(P / "sec").encode() + b'","text":"in-flight'
        src = write_raw(self.run_dir / "live.jsonl", [line1, partial])
        dst = self.stage_path("live.jsonl")

        real_place = openplace.place
        appended = False

        def append_mid_judge(cwd: str, s: openplace.Snapshot):
            nonlocal appended
            if not appended:
                appended = True
                with open(src, "ab") as f:
                    f.write(b'"}\n' + jline({"cwd": str(P / "sec"), "text": "secret after read"}))
            return real_place(cwd, s)

        with mock.patch.object(openplace, "place", side_effect=append_mid_judge):
            v = mirror_send.judge(src, snap, stage=dst)
        self.assertTrue(appended)
        self.assertEqual(v.action, "send")
        self.assertEqual(dst.read_bytes(), line1)

        # Concurrent append arriving as the trailing partial line is yielded must stop at EOF, not read tail bytes.
        src2 = write_raw(self.run_dir / "eof-race.jsonl", [line1, partial])
        real_fdopen = os.fdopen

        class AppendingReader:
            def __init__(self, inner):
                self._inner = inner

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return self._inner.__exit__(*a)

            def __iter__(self):
                for chunk in self._inner:
                    if not chunk.endswith(b"\n"):
                        with open(src2, "ab") as writer:
                            writer.write(b'"}\n')
                    yield chunk

        with mock.patch.object(os, "fdopen", side_effect=lambda fd, mode: AppendingReader(real_fdopen(fd, mode))):
            v2 = mirror_send.judge(src2, snap)
        self.assertEqual((v2.action, v2.reason, v2.bytes_in, v2.bytes_out), ("send", "open", len(line1), len(line1)))

    def test_umask_002_modes_and_mtime_preserved(self):
        snap = register(["open", "sec"], ["sec"])
        src = write_raw(self.run_dir / "timed.jsonl", [jline({"cwd": str(P / "open"), "text": "hi"})])
        want_mtime_ns = 1_700_000_123_456_789_000
        os.utime(src, ns=(want_mtime_ns, want_mtime_ns))
        src_st = os.stat(src)
        stage_root = self.run_dir / "u002-stage"
        dst = stage_root / ".claude" / "projects" / "slug" / "timed.jsonl"
        old_umask = os.umask(0o002)
        try:
            v = mirror_send.judge(src, snap, stage=dst)
        finally:
            os.umask(old_umask)
        self.assertEqual(v.action, "send")
        for d in (stage_root, stage_root / ".claude", stage_root / ".claude" / "projects", dst.parent):
            self.assertEqual(stat.S_IMODE(os.lstat(d).st_mode), 0o700, d)
        dst_st = os.lstat(dst)
        self.assertEqual(stat.S_IMODE(dst_st.st_mode), 0o600)
        self.assertEqual(dst_st.st_mtime_ns, src_st.st_mtime_ns)


class Candidate3PathFence(Case):
    def test_spellings_boundaries_longest_slug_and_no_regex_globs(self):
        repo(REAL / "sec-x", commit=True)
        repo(REAL / "sec.x", commit=True)
        (REAL / "sec-x" / "secret").mkdir()
        (REAL / "clients-a").mkdir()
        # Open repo with a linked worktree taken by confidential glob: must not fence open repo!
        worktree(self.open_repo, REAL / "clients-wt")
        # Confidential repo's recorded external worktrees (outside projects/ and under user dir).
        ext_wt = worktree(self.sec_repo, OUT / "ext-wt")
        u_wt = worktree(self.sec_repo, U / "u-wt")
        tld, henv, hbr = "~" + "/", "$" + "HOME/", "${" + "HOME}/"

        snap = register(["open", "sec", "sec-x", "sec.x"], ["sec", "sec-x/secret", "clients-*"])
        fence = mirror_send.build_fence(snap)

        must_hit = [
            str(P / "sec"),
            str(REAL / "sec") + "/sub/file.py",
            f"{tld}projects/sec",
            f"{henv}projects/sec/a.py",
            f"{hbr}projects/sec",
            "projects/sec",
            "projects/sec.",
            "/other/acct/projects/sec/file.py",
            f"{tld}projects/clients-a",
            f"{tld}projects/clients-a/doc.md",
            "projects/clients-wt",
            "projects/transcripts/sec/abc.jsonl",
            "-Users-me-projects-transcripts-sec",
            "-Users-me-projects-sec",
            "-Users-me-projects-sec/abc.jsonl",
            "-Users-me-projects-sec-sub",
            "-Users-me-projects-sec--claude-worktrees-wt1",
            "-Users-me-projects-sec-xy",
            "-Users-me-projects-sec-x-secret",
            "-Users-me-projects-sec-x and -Users-me-projects-sec",
            str(ext_wt),
            common.project_slug(ext_wt),
            f"{tld}u-wt/file.txt",
            f"{henv}u-wt",
            common.project_slug(u_wt),
        ]
        for text in must_hit:
            src = write_raw(self.run_dir / "hit.jsonl", [call(text)])
            v = mirror_send.judge(src, snap, fence=fence)
            self.assertEqual((v.action, v.reason), ("withdraw", "opened"), text)

        must_send = [
            str(P / "open") + "/README.md",
            f"{tld}projects/open",
            str(P / "sec-x") + "/app.py",
            f"{tld}projects/sec-x",
            f"{henv}projects/sec-x",
            "projects/sec-x",
            str(P / "sec.x") + "/app.py",
            f"{tld}projects/sec.x",
            "projects/sec.x",
            "projects/sec_x",
            "projects/sec2",
            "myprojects/sec",
            "old-projects/sec",
            "-Users-me-projects-sec-x",
            "-Users-me-projects-sec-x/abc.jsonl",
            "-Users-me-projects-sec-x-sub",
            "-Users-me-projects-sec-x--claude-worktrees-wt",
            "-Users-me-projects-transcripts-sec-x",
            "-Users-me-projects-secx",
            f"{tld}projects/clients-a-open",
            f"{tld}projects/clients-a.bak",
            # Candidate 3 uses no glob-as-pattern regex: unstanding glob name does not match.
            f"{tld}projects/clients-ghost",
        ]
        for text in must_send:
            src = write_raw(self.run_dir / "ok.jsonl", [call(text)])
            v = mirror_send.judge(src, snap, fence=fence)
            self.assertEqual(v.action, "send", (text, v))

    def test_unicode_nfc_nfd_and_above_u_ffff(self):
        cafe = worktree(self.sec_repo, self.open_repo / "caf\u00e9")
        emoji_wt = worktree(self.sec_repo, self.open_repo / "w-\U0001f600")
        astral_wt = worktree(self.sec_repo, self.open_repo / "w-\U00010400")
        snap = register(["open", "sec"], ["sec"])
        fence = mirror_send.build_fence(snap)

        hits = [
            ("nfd-text", call(f"projects/open/cafe\u0301/x")),
            ("nfc-upper", call("projects/open/CAF\u00c9")),
            ("json-escape-nfc", call(str(cafe), ensure_ascii=True)),
            ("nfc-slug", call("-Users-me-projects-open-caf-")),
            ("nfd-slug", call("-Users-me-projects-open-cafe-")),
            ("emoji-raw", call(str(emoji_wt))),
            ("emoji-json-surrogate", call(str(emoji_wt), ensure_ascii=True)),
            ("emoji-py-slug", call("-Users-me-projects-open-w--/a.jsonl")),
            ("emoji-utf16-slug", call("-Users-me-projects-open-w---/a.jsonl")),
            ("astral-casefold", call(str(astral_wt).replace("\U00010400", "\U00010428"))),
            ("json-escaped-slash", call("projects/sec").replace(b"projects/sec", b"projects\\/sec")),
        ]
        for label, line in hits:
            src = write_raw(self.run_dir / f"u-{label}.jsonl", [line])
            v = mirror_send.judge(src, snap, fence=fence)
            self.assertEqual((v.action, v.reason), ("withdraw", "opened"), (label, v))

        clean = write_raw(self.run_dir / "u-clean.jsonl", [
            call("projects/open/w-plain -Users-me-projects-open-w-plain")
        ])
        self.assertEqual(mirror_send.judge(clean, snap, fence=fence).action, "send")

    def test_zero_nas_lookups_and_nas_path_still_fenced_by_text(self):
        # Record a NAS worktree inside sec's git dir, plus a NAS confidential entry.
        rec = self.sec_repo / ".git" / "worktrees" / "nas-wt"
        rec.mkdir(parents=True)
        (rec / "gitdir").write_text(f"{NAS}/remote-wt/.git\n")
        snap = register(["open", "sec"], ["sec", f"{NAS}/vault-x"])

        seen: list[tuple[str, str]] = []
        real_realpath = os.path.realpath

        def spy_wrap(name: str, follow: bool):
            real = getattr(os, name)

            class Call:
                def __call__(self, path=".", *a, **kw):
                    if not isinstance(path, int):
                        typed = os.fsdecode(path)
                        folder, last = os.path.split(typed)
                        led = real_realpath(typed) if follow else os.path.join(real_realpath(folder), last)
                        if any((x + "/").startswith(f"{NAS}/") for x in (typed, led)):
                            seen.append((name, typed))
                    return real(path, *a, **kw)
            return mock.patch.object(os, name, Call())

        patches = [spy_wrap(n, n not in ("lstat", "readlink")) for n in ("stat", "lstat", "listdir", "scandir", "readlink", "open")]
        for p in patches:
            p.start()
        try:
            fence = mirror_send.build_fence(snap)
            for nas_ref in (f"{NAS}/vault-x/note.md", f"{NAS}/remote-wt/file.py"):
                src = write_raw(self.run_dir / "nas-hit.jsonl", [call(nas_ref)])
                v = mirror_send.judge(src, snap, fence=fence)
                self.assertEqual((v.action, v.reason), ("withdraw", "opened"), nas_ref)
        finally:
            for p in reversed(patches):
                p.stop()
        self.assertEqual(seen, [])

    def test_merge_priority_and_empty_registry_fence(self):
        v_send = mirror_send.Verdict(action="send", reason="open", open_seen=True, lines_kept=2, bytes_out=40)
        v_guard = mirror_send.Verdict(action="send", reason="guarded", guarded=True, lines_kept=1, bytes_out=20)
        v_hold = mirror_send.Verdict(action="hold", reason="gone", gone_cwds=frozenset({"/p/x"}))
        v_mal = mirror_send.Verdict(action="hold", reason="malformed", other_hold=True)
        v_with = mirror_send.Verdict(action="withdraw", reason="opened", withdraw_reasons=frozenset({"opened"}))
        self.assertEqual(mirror_send.merge([]).action, "hold")
        m_sg = mirror_send.merge([v_send, v_guard])
        self.assertEqual((m_sg.action, m_sg.reason, m_sg.lines_kept, m_sg.bytes_out), ("send", "guarded", 3, 60))
        m_sh = mirror_send.merge([v_send, v_hold])
        self.assertEqual((m_sh.action, m_sh.reason, m_sh.lines_kept, m_sh.bytes_out), ("hold", "gone", 0, 0))
        self.assertEqual((mirror_send.merge([v_hold, v_mal]).action, mirror_send.merge([v_hold, v_mal]).reason), ("hold", "malformed"))
        m_sw = mirror_send.merge([v_send, v_hold, v_with])
        self.assertEqual((m_sw.action, m_sw.reason, m_sw.lines_kept, m_sw.bytes_out), ("withdraw", "opened", 0, 0))
        m_bare = mirror_send.merge([mirror_send.Verdict(action="send", reason="open")])
        self.assertEqual((m_bare.action, m_bare.reason, m_bare.other_hold, m_bare.lines_kept, m_bare.bytes_out), ("hold", "no cwd", True, 0, 0))

        # Empty confidential scope compiles cleanly and never matches everything.
        snap_open = register(["open"], [])
        src = write_raw(self.run_dir / "all-open.jsonl", [call("anything /projects/x")])
        self.assertEqual(mirror_send.judge(src, snap_open).action, "send")

    def test_symlinked_user_dir_and_case_nfd_projects_projection(self):
        # Symlinked user dir: external confidential worktree recorded by realpath still fences symlink spelling and slug.
        sym_u = self.run_dir / "sym-u"
        sym_u.symlink_to(U)
        u_wt = worktree(self.sec_repo, U / "ext-u-wt")
        snap = register(["open", "sec"], ["sec"])
        fence = mirror_send.build_fence(snap, home=sym_u)
        for text in (
            f"{u_wt}/secret.txt",
            common.project_slug(u_wt),
            f"{sym_u}/ext-u-wt/secret.txt",
            common.project_slug(f"{sym_u}/ext-u-wt"),
        ):
            src = write_raw(self.run_dir / "sym-u.jsonl", [call(text)])
            self.assertEqual(mirror_send.judge(src, snap, fence=fence).action, "withdraw", text)

        # Case and NFD differences between symlinked projects target and recorded worktree still project onto projects_norm.
        orig_projects = common.PROJECTS
        try:
            for tag, target_name, rec_name, link_name in (
                ("case", "RealCase", "realcase", "code"),
                ("nfd", "caf\u00e9", "cafe\u0301", "projects-cafe"),
            ):
                base = self.run_dir / f"proj-{tag}"
                real_dir = base / target_name
                real_dir.mkdir(parents=True)
                p_link = U / link_name
                if p_link.is_symlink() or p_link.exists():
                    p_link.unlink()
                p_link.symlink_to(real_dir)
                open_r = repo(real_dir / "open", commit=True)
                sec_r = repo(real_dir / "sec", commit=True)
                wt_rec = sec_r / ".git" / "worktrees" / "wt"
                wt_rec.mkdir(parents=True)
                (wt_rec / "gitdir").write_text(f"{base}/{rec_name}/wt-{tag}/.git\n")
                common.PROJECTS = p_link
                snap_p = register(["open", "sec"], ["sec"])
                fence_p = mirror_send.build_fence(snap_p)
                tld, henv = "~" + "/", "$" + "HOME/"
                for text in (
                    f"{tld}{link_name}/wt-{tag}/a.py",
                    f"{henv}{link_name}/wt-{tag}/a.py",
                    f"{p_link}/wt-{tag}/a.py",
                    common.project_slug(f"{p_link}/wt-{tag}"),
                ):
                    src = write_raw(self.run_dir / f"p-{tag}.jsonl", [call(text, str(open_r))])
                    self.assertEqual(mirror_send.judge(src, snap_p, fence=fence_p).action, "withdraw", (tag, text))
        finally:
            common.PROJECTS = orig_projects

    def test_confidential_transcripts_not_shadowed_by_open_repo_archive_slugs(self):
        # Confidential `transcripts` entry: open repo's synthesized `transcripts/<base>` slug must not shadow it.
        (REAL / "transcripts" / "open").mkdir(parents=True)
        snap_all = register(["open", "sec"], ["transcripts"])
        self.assertEqual(openplace.place(str(P / "transcripts" / "open"), snap_all), ("confidential", None))
        fence_all = mirror_send.build_fence(snap_all)
        for text in (
            "-Users-me-projects-transcripts-open",
            "-Users-me-projects-transcripts-open/abc.jsonl",
            common.project_slug(REAL / "transcripts" / "open"),
        ):
            src = write_raw(self.run_dir / "tr-all.jsonl", [call(text)])
            self.assertEqual(mirror_send.judge(src, snap_all, fence=fence_all).action, "withdraw", text)
        src_ok = write_raw(self.run_dir / "tr-open-ok.jsonl", [call("-Users-me-projects-open")])
        self.assertEqual(mirror_send.judge(src_ok, snap_all, fence=fence_all).action, "send")

        # Confidential `transcripts/sec*` glob with standing `transcripts/sec` only: `sec-x`'s archive slug must not shadow it.
        repo(REAL / "sec-x", commit=True)
        (REAL / "transcripts" / "sec").mkdir(parents=True)
        snap_glob = register(["open", "sec-x"], ["transcripts/sec*"])
        self.assertEqual(openplace.place(str(P / "transcripts" / "sec-x"), snap_glob), ("confidential", None))
        fence_glob = mirror_send.build_fence(snap_glob)
        for text in (
            "-Users-me-projects-transcripts-sec-x",
            common.project_slug(REAL / "transcripts" / "sec-x"),
        ):
            src = write_raw(self.run_dir / "tr-glob.jsonl", [call(text)])
            self.assertEqual(mirror_send.judge(src, snap_glob, fence=fence_glob).action, "withdraw", text)
        src_sx = write_raw(self.run_dir / "tr-sx-ok.jsonl", [call("-Users-me-projects-sec-x")])
        self.assertEqual(mirror_send.judge(src_sx, snap_glob, fence=fence_glob).action, "send")

        # Symlinked `transcripts/sec-x -> sec`: landed target is confidential, so archive slug must not shadow `transcripts/sec`.
        (REAL / "transcripts" / "sec-x").symlink_to(self.sec_repo)
        snap_lnk = register(["open", "sec", "sec-x"], ["sec"])
        fence_lnk = mirror_send.build_fence(snap_lnk)
        src_lnk = write_raw(self.run_dir / "tr-lnk.jsonl", [call("-Users-me-projects-transcripts-sec-x")])
        self.assertEqual(mirror_send.judge(src_lnk, snap_lnk, fence=fence_lnk).action, "withdraw")

    def test_standing_symlink_glob_hits_and_prefixes_fenced_with_zero_nas_lookups(self):
        far = OUT / "far"
        far.mkdir()
        grp = REAL / "grp"
        (grp / "listed").mkdir(parents=True)
        target_dir = REAL / "target-dir"
        target_dir.mkdir()
        realdir = REAL / "realdir"
        realdir.mkdir()
        out_dir = OUT / "dir"
        (out_dir / "clients-a").mkdir(parents=True)

        (REAL / "vip-1").symlink_to(far)
        (REAL / "up-1").symlink_to(grp)
        (REAL / "nets-1").symlink_to(NAS / "n1")
        (REAL / "clients-local").symlink_to(target_dir)
        (REAL / "clients-n").symlink_to(NAS / "share")
        (REAL / "linkdir").symlink_to(out_dir)
        (REAL / "inner-link").symlink_to(realdir)
        (REAL / "vip-gone").symlink_to(OUT / "no-such-target")
        (REAL / "a[1]").symlink_to(far)
        (REAL / "a[2]").symlink_to(NAS / "n2")
        (REAL / "a[3]").symlink_to(NAS / "n3")
        (realdir / "a[4]").symlink_to(NAS / "n4")
        (realdir / "a[5]").symlink_to(far)
        (out_dir / "a[6]").symlink_to(NAS / "n6")
        (out_dir / "a[7]").symlink_to(far)
        (REAL / "a[8]").symlink_to(OUT / "no-such-a8")
        (REAL / "a[9]").mkdir()
        (REAL / "a[10]").symlink_to(NAS / "n10")

        conf = [
            "sec", "vip-*", "up-*/listed", "nets-*", "clients-local*", "clients-n*/sub", "linkdir/clients-*",
            "a[1]", "a[2]/.", "a[3]/", "inner-link/a[4]", "inner-link/a[5]", "linkdir/a[6]/", "linkdir/a[7]",
            "a[8]/.", "x*/../a[9]", "a[10]/sub",
        ]
        tld = "~" + "/"
        seen: list[tuple[str, str]] = []
        real_realpath = os.path.realpath

        def spy_wrap(name: str, follow: bool):
            real = getattr(os, name)

            class Call:
                def __call__(self, path=".", *a, **kw):
                    if not isinstance(path, int):
                        typed = os.fsdecode(path)
                        folder, last = os.path.split(typed)
                        led = real_realpath(typed) if follow else os.path.join(real_realpath(folder), last)
                        if any((x + "/").startswith(f"{NAS}/") for x in (typed, led)):
                            seen.append((name, typed))
                    return real(path, *a, **kw)
            return mock.patch.object(os, name, Call())

        patches = [spy_wrap(n, n not in ("lstat", "readlink")) for n in ("stat", "lstat", "listdir", "scandir", "readlink", "open")]
        for p in patches:
            p.start()
        try:
            snap = register(["open", "sec"], conf)
            # Multi-segment NAS symlink glob closes the literal tail without closing the parent symlink as a root.
            self.assertEqual(openplace.place(str(P / "clients-n"), snap), ("no git answer", None))
            self.assertEqual(openplace.place(str(P / "clients-n" / "sub"), snap), ("confidential", None))
            fence = mirror_send.build_fence(snap)
            must_hit = [
                f"{tld}projects/vip-1/secret.txt",
                "projects/vip-1/secret.txt",
                "-Users-me-projects-vip-1",
                f"{tld}projects/up-1/listed/a.py",
                "-Users-me-projects-up-1-listed",
                f"{tld}projects/nets-1/a.py",
                "-Users-me-projects-nets-1",
                f"{tld}projects/clients-local/secret.txt",
                "-Users-me-projects-clients-local",
                f"{tld}projects/clients-n/sub/secret.txt",
                "projects/clients-n/sub/secret.txt",
                f"{P}/clients-n/sub/secret.txt",
                f"{NAS}/share/sub/secret.txt",
                "-Users-me-projects-clients-n-sub",
                common.project_slug(f"{NAS}/share/sub"),
                f"{tld}projects/linkdir/clients-a/a.py",
                "-Users-me-projects-linkdir-clients-a",
                f"{tld}projects/vip-gone/a.py",
                "-Users-me-projects-vip-gone",
                f"{tld}projects/a[1]/f.py",
                "-Users-me-projects-a-1-",
                f"{tld}projects/a[2]/f.py",
                "-Users-me-projects-a-2-",
                f"{tld}projects/a[3]/f.py",
                "-Users-me-projects-a-3-",
                f"{tld}projects/inner-link/a[4]/f.py",
                f"{tld}projects/realdir/a[4]/secret.txt",
                "projects/realdir/a[4]/secret.txt",
                f"{REAL}/realdir/a[4]/secret.txt",
                "-Users-me-projects-realdir-a-4-",
                f"{tld}projects/realdir/a[5]/secret.txt",
                "-Users-me-projects-realdir-a-5-",
                f"{tld}projects/linkdir/a[6]/f.py",
                "-Users-me-projects-linkdir-a-6-",
                f"{out_dir}/a[6]/secret.txt",
                common.project_slug(f"{out_dir}/a[6]"),
                f"{out_dir}/a[7]/secret.txt",
                common.project_slug(f"{out_dir}/a[7]"),
                f"{tld}projects/a[8]/f.py",
                "-Users-me-projects-a-8-",
                f"{tld}projects/a[9]/f.py",
                "-Users-me-projects-a-9-",
                f"{tld}projects/a[10]/sub/f.py",
                "-Users-me-projects-a-10--sub",
                f"{NAS}/n1/a.py",
                f"{NAS}/n2/a.py",
                f"{NAS}/n3/a.py",
                f"{NAS}/n4/a.py",
                f"{NAS}/n6/a.py",
                f"{NAS}/n10/sub/a.py",
            ]
            for text in must_hit:
                src = write_raw(self.run_dir / "sym-glob.jsonl", [call(text)])
                v = mirror_send.judge(src, snap, fence=fence)
                self.assertEqual((v.action, v.reason), ("withdraw", "opened"), (text, v))
        finally:
            for p in reversed(patches):
                p.stop()
        self.assertEqual(seen, [])

    def test_literal_wildcard_tail_entering_nas_root_zero_lookups_and_unmounted(self):
        # Multi-segment literal-wildcard entries reaching the NAS root itself must never lstat the NAS root,
        # and must still populate snap.closed when the NAS mountpoint is absent/unmounted.
        real_realpath = os.path.realpath

        def run_under_spy(nas_root: Path, fn):
            seen: list[tuple[str, str]] = []
            nas_prefix = f"{nas_root}/"

            def spy_wrap(name: str, follow: bool):
                real = getattr(os, name)

                class Call:
                    def __call__(self, path=".", *a, **kw):
                        if not isinstance(path, int):
                            typed = os.fsdecode(path)
                            folder, last = os.path.split(typed)
                            led = real_realpath(typed) if follow else os.path.join(real_realpath(folder), last)
                            if any((x + "/").startswith(nas_prefix) for x in (typed, led)):
                                seen.append((name, typed))
                        return real(path, *a, **kw)
                return mock.patch.object(os, name, Call())

            patches = [spy_wrap(n, n not in ("lstat", "readlink")) for n in ("stat", "lstat", "listdir", "scandir", "readlink", "open")]
            for p in patches:
                p.start()
            try:
                res = fn()
            finally:
                for p in reversed(patches):
                    p.stop()
            self.assertEqual(seen, [], f"unexpected NAS lookups for {nas_root}: {seen}")
            return res

        tld = "~" + "/"
        # (a) Local symlink a[p] -> T entering default NAS = T/net via "a[p]/net/sub"
        (REAL / "a[p]").symlink_to(T)
        snap_a, fence_a = run_under_spy(NAS, lambda: (s := register(["open", "sec"], ["a[p]/net/sub"]), mirror_send.build_fence(s)))
        self.assertEqual(openplace.place(str(P / "a[p]" / "net" / "sub"), snap_a), ("confidential", None))
        for text in (f"{tld}projects/a[p]/net/sub/f.py", "projects/a[p]/net/sub/f.py", f"{NAS}/sub/f.py", "-Users-me-projects-a-p--net-sub"):
            src = write_raw(self.run_dir / "nas-a.jsonl", [call(text)])
            self.assertEqual(mirror_send.judge(src, snap_a, fence=fence_a).action, "withdraw", text)

        # (a2) Same shape when the NAS root mountpoint itself is unmounted/absent
        mount_parent = self.run_dir / "mp"
        mount_parent.mkdir()
        unmounted_nas = mount_parent / "net"   # absent: unmounted
        (REAL / "a[u]").symlink_to(mount_parent)
        with mock.patch.multiple(nolookup, _ROOTS=[str(unmounted_nas)], _SPELLED=[str(unmounted_nas)]):
            snap_u, fence_u = run_under_spy(
                unmounted_nas, lambda: (s := register(["open", "sec"], ["a[u]/net/sub"]), mirror_send.build_fence(s))
            )
            self.assertIn(str(unmounted_nas / "sub"), snap_u.closed)
            self.assertEqual(openplace.place(str(P / "a[u]" / "net" / "sub"), snap_u), ("confidential", None))
            for text in (f"{tld}projects/a[u]/net/sub/f.py", f"{unmounted_nas}/sub/f.py"):
                src = write_raw(self.run_dir / "nas-u.jsonl", [call(text)])
                self.assertEqual(mirror_send.judge(src, snap_u, fence=fence_u).action, "withdraw", text)

        # (b) NAS root name itself contains a wildcard: net[1], both mounted and unmounted
        nas_b = self.run_dir / "net[1]"
        for mounted in (True, False):
            if mounted:
                nas_b.mkdir(exist_ok=True)
            elif nas_b.exists():
                nas_b.rmdir()
            with mock.patch.multiple(nolookup, _ROOTS=[str(nas_b)], _SPELLED=[str(nas_b)]):
                snap_b, fence_b = run_under_spy(
                    nas_b, lambda: (s := register(["open"], [f"{nas_b}/sec"]), mirror_send.build_fence(s))
                )
                self.assertIn(str(nas_b / "sec"), snap_b.closed, f"mounted={mounted}")
                self.assertEqual(openplace.place(str(nas_b / "sec"), snap_b), ("confidential", None))
                src = write_raw(self.run_dir / "nas-b.jsonl", [call(f"{nas_b}/sec/x.txt")])
                self.assertEqual(mirror_send.judge(src, snap_b, fence=fence_b).action, "withdraw", f"mounted={mounted}")

        # (c) Wildcard directory above NAS root: d[1]/net — standing parent (mounted & unmounted) vs non-dir/absent parent
        d1 = self.run_dir / "d[1]"
        nas_c = d1 / "net"
        d1.mkdir()
        for mounted in (True, False):
            if mounted:
                nas_c.mkdir(exist_ok=True)
            elif nas_c.exists():
                nas_c.rmdir()
            with mock.patch.multiple(nolookup, _ROOTS=[str(nas_c)], _SPELLED=[str(nas_c)]):
                snap_c, fence_c = run_under_spy(
                    nas_c, lambda: (s := register(["open"], [f"{nas_c}/sec"]), mirror_send.build_fence(s))
                )
                self.assertIn(str(nas_c / "sec"), snap_c.closed, f"mounted={mounted}")
                src = write_raw(self.run_dir / "nas-c.jsonl", [call(f"{nas_c}/sec/x.txt")])
                self.assertEqual(mirror_send.judge(src, snap_c, fence=fence_c).action, "withdraw", f"mounted={mounted}")

        # When d[1] is absent or a plain file (not a directory), snap.closed must not falsely populate it, still 0 NAS lookups.
        d1.rmdir()
        for make_file in (False, True):
            if make_file:
                d1.write_text("not a dir\n")
            with mock.patch.multiple(nolookup, _ROOTS=[str(nas_c)], _SPELLED=[str(nas_c)]):
                snap_no = run_under_spy(nas_c, lambda: register(["open"], [f"{nas_c}/sec"]))
                self.assertNotIn(str(nas_c / "sec"), snap_no.closed, f"make_file={make_file}")
        if d1.exists():
            d1.unlink()

    def test_projected_projects_aliases_probe_git_for_worktrees(self):
        orig_projects = common.PROJECTS
        tld = "~" + "/"
        try:
            cases = [
                ("case", "RealCase", "proj-case", lambda b, _l: f"{b}/realcase/sec"),
                ("nfd", "caf\u00e9", "proj-nfd", lambda b, _l: f"{b}/cafe\u0301/sec"),
                ("home-case", "RealCase2", "proj-case2", lambda _b, ln: f"{tld}{ln.upper()}/sec"),
                ("direct", "DirectReal", None, lambda b, _l: f"{b}/directreal/sec"),
            ]
            for tag, target_name, link_name, mk_entry in cases:
                base = self.run_dir / f"p1-{tag}"
                real_dir = base / target_name
                real_dir.mkdir(parents=True)
                if link_name is not None:
                    p_dir = U / link_name
                    if p_dir.is_symlink() or p_dir.exists():
                        p_dir.unlink()
                    p_dir.symlink_to(real_dir)
                else:
                    p_dir = real_dir
                open_r = repo(real_dir / "open", commit=True)
                sec_r = repo(real_dir / "sec", commit=True)
                ext_wt = worktree(sec_r, OUT / f"ext-wt-{tag}")
                in_wt = worktree(sec_r, real_dir / f"wt-{tag}")
                common.PROJECTS = p_dir
                snap = register(["open"], [mk_entry(base, link_name or "")])
                fence = mirror_send.build_fence(snap)
                self.assertIn(str(ext_wt), fence.places, tag)
                hits = [str(ext_wt), f"projects/wt-{tag}/a.py", str(in_wt / "a.py")]
                if link_name is not None:
                    hits.append(f"{tld}{link_name}/wt-{tag}/a.py")
                for text in hits:
                    src = write_raw(self.run_dir / f"p1-{tag}.jsonl", [call(text, str(open_r))])
                    self.assertEqual(mirror_send.judge(src, snap, fence=fence).action, "withdraw", (tag, text))
        finally:
            common.PROJECTS = orig_projects

    def test_glued_absolute_and_home_env_paths_withdraw(self):
        ext_wt = worktree(self.sec_repo, OUT / "ext-diff")
        worktree(self.sec_repo, U / "u-wt")
        (ext_wt / "a.txt").write_text("one\n")
        (ext_wt / "b.txt").write_text("two\n")
        diff = subprocess.run(
            ["git", "diff", "--no-index", str(ext_wt / "a.txt"), str(ext_wt / "b.txt")],
            capture_output=True, text=True,
        ).stdout
        self.assertIn(f"a{ext_wt}/a.txt", diff)
        diff_lines = [ln for ln in diff.splitlines() if ln.startswith(("diff --git ", "--- ", "+++ "))]
        self.assertEqual(len(diff_lines), 3)

        tld, henv, hbr = "~" + "/", "$" + "HOME/", "${" + "HOME}/"
        snap = register(["open", "sec"], ["sec"])
        fence = mirror_send.build_fence(snap)
        must_hit = [
            *diff_lines,
            f"git -C{ext_wt} status",
            f"git -C{henv}u-wt status",
            f"git -C{hbr}u-wt status",
            f"file://localhost{ext_wt}/f",
        ]
        for text in must_hit:
            src = write_raw(self.run_dir / "glued.jsonl", [call(text)])
            self.assertEqual(mirror_send.judge(src, snap, fence=fence).action, "withdraw", text)

        for text in ("myprojects/sec", "old-projects/sec", f"foo{tld}u-wt", f"{ext_wt}-open/a.txt"):
            src = write_raw(self.run_dir / "glued-ok.jsonl", [call(text)])
            self.assertEqual(mirror_send.judge(src, snap, fence=fence).action, "send", text)

    def test_folded_literal_wildcard_and_symlink_chain_closed(self):
        # Case- and NFD-variant literal-wildcard entries populate snap.closed and discover worktrees.
        b_repo = repo(REAL / "B[1]", commit=True)
        b_wt = worktree(b_repo, OUT / "b1-wt")
        (REAL / "cafe\u0301[1]").mkdir()

        # Multi-segment literal-wildcard symlink chain preserves intermediate symlink spellings with 0 NAS lookups.
        d1 = OUT / "d1"
        d2 = OUT / "d2"
        (d2 / "c").mkdir(parents=True)
        d1.mkdir()
        (REAL / "a[1]").symlink_to(d1)
        (d1 / "b").symlink_to(d2)
        (d2 / "n").symlink_to(NAS / "leaf")

        seen: list[tuple[str, str]] = []
        real_realpath = os.path.realpath

        def spy_wrap(name: str, follow: bool):
            real = getattr(os, name)

            class Call:
                def __call__(self, path=".", *a, **kw):
                    if not isinstance(path, int):
                        typed = os.fsdecode(path)
                        folder, last = os.path.split(typed)
                        led = real_realpath(typed) if follow else os.path.join(real_realpath(folder), last)
                        if any((x + "/").startswith(f"{NAS}/") for x in (typed, led)):
                            seen.append((name, typed))
                    return real(path, *a, **kw)
            return mock.patch.object(os, name, Call())

        patches = [spy_wrap(n, n not in ("lstat", "readlink")) for n in ("stat", "lstat", "listdir", "scandir", "readlink", "open")]
        for p in patches:
            p.start()
        try:
            snap = register(["open"], ["b[1]", "caf\u00e9[1]", "a[1]/b/c", "a[1]/b/n"])
            fence = mirror_send.build_fence(snap)
            self.assertIn(str(d1 / "b" / "c"), snap.closed)
            self.assertIn(str(d1 / "b" / "n"), snap.closed)
            for text in (
                "projects/B[1]/x",
                str(P / "B[1]" / "x"),
                str(b_wt),
                "projects/caf\u00e9[1]/x",
                "projects/cafe\u0301[1]/x",
                str(d1 / "b" / "c" / "s.txt"),
                common.project_slug(d1 / "b" / "c"),
                str(d1 / "b" / "n" / "s.txt"),
                common.project_slug(d1 / "b" / "n"),
                f"{NAS}/leaf/s.txt",
            ):
                src = write_raw(self.run_dir / "lit-chain.jsonl", [call(text)])
                self.assertEqual(mirror_send.judge(src, snap, fence=fence).action, "withdraw", text)
        finally:
            for p in reversed(patches):
                p.stop()
        self.assertEqual(seen, [])

    def test_registered_confidential_worktrees_not_promoted_to_open(self):
        sec_wt = worktree(self.sec_repo, REAL / "sec-wt")
        (REAL / "sec-wt-2").symlink_to(sec_wt)
        for repos in (["open", "sec", "sec-wt"], ["open", "sec", "sec-wt", "sec-wt-2"]):
            snap = register(repos, ["sec"])
            self.assertEqual(openplace.place(str(P / "sec-wt"), snap), ("confidential", None))
            fence = mirror_send.build_fence(snap)
            hits = [
                "-Users-me-projects-sec-wt",
                "-Users-me-projects-transcripts-sec-wt",
                common.project_slug(REAL / "transcripts" / "sec-wt"),
            ]
            if "sec-wt-2" in repos:
                self.assertEqual(openplace.place(str(P / "sec-wt-2"), snap), ("confidential", None))
                hits += [
                    "-Users-me-projects-sec-wt-2",
                    common.project_slug(REAL / "sec-wt-2"),
                    "-Users-me-projects-transcripts-sec-wt-2",
                ]
            for text in hits:
                src = write_raw(self.run_dir / "reg-wt.jsonl", [call(text)])
                self.assertEqual(mirror_send.judge(src, snap, fence=fence).action, "withdraw", (repos, text))
            src_open = write_raw(self.run_dir / "reg-open.jsonl", [call("-Users-me-projects-open")])
            self.assertEqual(mirror_send.judge(src_open, snap, fence=fence).action, "send", repos)

    def test_literal_wildcard_nas_brackets_dotdot_and_unmounted_glob_nas(self):
        real_realpath = os.path.realpath

        def run_under_spy(nas_root: Path, fn):
            seen: list[tuple[str, str]] = []
            nas_prefix = f"{nas_root}/"

            def spy_wrap(name: str, follow: bool):
                real = getattr(os, name)

                class Call:
                    def __call__(self, path=".", *a, **kw):
                        if not isinstance(path, int):
                            typed = os.fsdecode(path)
                            folder, last = os.path.split(typed)
                            led = real_realpath(typed) if follow else os.path.join(real_realpath(folder), last)
                            if any((x + "/").startswith(nas_prefix) for x in (typed, led)):
                                seen.append((name, typed))
                        return real(path, *a, **kw)
                return mock.patch.object(os, name, Call())

            patches = [spy_wrap(n, n not in ("lstat", "readlink")) for n in ("stat", "lstat", "listdir", "scandir", "readlink", "open")]
            for p in patches:
                p.start()
            try:
                res = fn()
            finally:
                for p in reversed(patches):
                    p.stop()
            self.assertEqual(seen, [], f"unexpected NAS lookups for {nas_root}: {seen}")
            return res

        # (1) Literal-wildcard NAS tails with another bracketed segment populate snap.closed without unescaped globs.
        (REAL / "a[1]").symlink_to(NAS / "x")
        (REAL / "a[p]").symlink_to(T)
        snap_br, fence_br = run_under_spy(
            NAS, lambda: (s := register(["open"], ["a[1]/b[2]", "a[p]/net/c[3]"]), mirror_send.build_fence(s))
        )
        self.assertEqual(openplace.place(str(NAS / "x" / "b[2]"), snap_br), ("confidential", None))
        self.assertEqual(openplace.place(str(NAS / "c[3]"), snap_br), ("confidential", None))
        self.assertEqual(openplace.place(str(NAS / "x" / "b2"), snap_br), ("no git answer", None))
        self.assertEqual(openplace.place(str(NAS / "c3"), snap_br), ("no git answer", None))
        for text in (
            f"{P}/a[1]/b[2]/s.txt", "projects/a[1]/b[2]/s.txt", f"{NAS}/x/b[2]/s.txt",
            f"{P}/a[p]/net/c[3]/s.txt", "projects/a[p]/net/c[3]/s.txt", f"{NAS}/c[3]/s.txt",
        ):
            src = write_raw(self.run_dir / "br.jsonl", [call(text)])
            self.assertEqual(mirror_send.judge(src, snap_br, fence=fence_br).action, "withdraw", text)

        nas_br = self.run_dir / "net[1]"
        with mock.patch.multiple(nolookup, _ROOTS=[str(nas_br)], _SPELLED=[str(nas_br)]):
            snap_nb, fence_nb = run_under_spy(
                nas_br, lambda: (s := register(["open"], [f"{nas_br}/b[2]"]), mirror_send.build_fence(s))
            )
            self.assertEqual(openplace.place(str(nas_br / "b[2]"), snap_nb), ("confidential", None))
            self.assertEqual(openplace.place(str(nas_br / "b2"), snap_nb), ("no git answer", None))
            src = write_raw(self.run_dir / "nb.jsonl", [call(f"{nas_br}/b[2]/s.txt")])
            self.assertEqual(mirror_send.judge(src, snap_nb, fence=fence_nb).action, "withdraw")

        # (2) Symlink-before-dotdot on literal-wildcard entries still resolves through the symlink.
        deep_sub = self.open_repo / "deep" / "sub"
        deep_sec = self.open_repo / "deep" / "sec"
        deep_sub.mkdir(parents=True)
        deep_sec.mkdir(parents=True)
        (REAL / "a[d]").mkdir()
        (REAL / "a[d]" / "b").symlink_to(deep_sub)
        for entry, target_dir in (("a[d]/b/../sec", deep_sec), ("a[d]/b/..", self.open_repo / "deep")):
            snap_dd = register(["open"], [entry])
            self.assertEqual(openplace.place(str(target_dir), snap_dd), ("confidential", None), entry)
            fence_dd = mirror_send.build_fence(snap_dd)
            src_cwd = write_raw(self.run_dir / "dd-cwd.jsonl", [call("hi", str(target_dir))])
            self.assertEqual(mirror_send.judge(src_cwd, snap_dd, fence=fence_dd).action, "withdraw", (entry, "cwd"))
            src_txt = write_raw(self.run_dir / "dd-txt.jsonl", [call(f"{target_dir}/secret.txt")])
            self.assertEqual(mirror_send.judge(src_txt, snap_dd, fence=fence_dd).action, "withdraw", (entry, "text"))

        # (3) Glob entry reaching an unmounted NAS root via a non-glob segment populates snap.closed with 0 NAS lookups.
        mp = self.run_dir / "mp-glob"
        mp.mkdir()
        unmounted = mp / "net"   # absent: unmounted
        (REAL / "a1").symlink_to(mp)
        with mock.patch.multiple(nolookup, _ROOTS=[str(unmounted)], _SPELLED=[str(unmounted)]):
            snap_g, fence_g = run_under_spy(
                unmounted, lambda: (s := register(["open"], ["a*/net/sub"]), mirror_send.build_fence(s))
            )
            self.assertIn(str(unmounted / "sub"), snap_g.closed)
            self.assertIn(str(P / "a1" / "net" / "sub"), snap_g.closed)
            for text in (
                f"{P}/a1/net/sub/f.py", "projects/a1/net/sub/f.py", f"{unmounted}/sub/f.py",
                "-Users-me-projects-a1-net-sub",
            ):
                src = write_raw(self.run_dir / "g-nas.jsonl", [call(text)])
                self.assertEqual(mirror_send.judge(src, snap_g, fence=fence_g).action, "withdraw", text)


# bin/tend signals itself: once while its stage is being removed, the only signal of an ordinary run.
SIGNAL_IN_CLEANUP = """import os, runpy, shutil, signal, sys
signal.signal(signal.SIGHUP, signal.SIG_DFL)
signal.signal(signal.SIGINT, signal.default_int_handler)
real, sig = shutil.rmtree, getattr(signal, sys.argv.pop(1))
def rmtree(path, *a, **kw):
    if "mirror-stage-" in str(path):
        os.kill(os.getpid(), sig)
        print("signalled", file=sys.stderr, flush=True)
    return real(path, *a, **kw)
shutil.rmtree = rmtree
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")"""


class TendWindow(Case):
    """bin/tend over this fixture (S4's landing fixes): the fence over a folder's name, and a signal in the cleanup."""
    TEND = MOD / "bin" / "tend"

    def session(self, folder: str, name: str) -> None:
        write_raw(U / ".claude" / "projects" / folder / name, [jline({"cwd": str(P / "open")})])

    def slug(self, path: object) -> str:
        return common.project_slug(str(path))

    def counts(self) -> str:
        r = subprocess.run([sys.executable, str(self.TEND), "--mirror", "--counts"], capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stderr), (0, ""), r)
        return r.stdout

    def name_fence(self, snap: openplace.Snapshot):
        loader = importlib.machinery.SourceFileLoader("tend_under_test", str(self.TEND))
        spec = importlib.util.spec_from_loader("tend_under_test", loader)
        tend = importlib.util.module_from_spec(spec)
        loader.exec_module(tend)
        seen: list[str] = []

        def spied(real):
            def call(path, *a, **kw):
                if isinstance(path, (str, os.PathLike)) and (str(path) + "/").startswith(f"{NAS}/"):
                    seen.append(str(path))
                return real(path, *a, **kw)
            return call
        with mock.patch.object(os, "stat", spied(os.stat)), mock.patch.object(os, "lstat", spied(os.lstat)), \
                mock.patch.object(os, "readlink", spied(os.readlink)), mock.patch.object(os, "scandir", spied(os.scandir)):
            fence = tend._name_fence(snap)
        self.assertEqual(seen, [])
        return fence

    def test_a_folder_is_fenced_by_name_with_no_nas_lookup(self):
        (REAL / "lnk-nas").symlink_to(NAS / "vault-l")
        (REAL / "loop1").symlink_to(REAL / "loop2")
        (REAL / "loop2").symlink_to(REAL / "loop1")
        (NAS / "vault-x").mkdir()
        named = ("-other-home-projects-sec", "-net-x-projects-sec-deep", self.slug(P / "wt-glob-gone"))
        nas_glob = self.slug(f"{NAS}/vault-gone/projects/x")
        relative = ["sec", "wt-glob-*"]
        absolute = [str(P / "sec"), str(P / "wt-glob-*"), f"{NAS}/vault-x", f"{NAS}/vault-g*", str(P / "lnk-nas"),
                    str(REAL / "loop1" / "repo")]
        for i, folder in enumerate((*named, nas_glob, self.slug(P / "open"))):
            self.session(folder, f"s{i}.jsonl")
        for conf, fenced in ((relative, named), (absolute, (*named, nas_glob))):
            fence = self.name_fence(register({"open": {}, "sec": {}, f"{NAS}/vault-k": {}}, conf))
            for folder in fenced:
                self.assertTrue(fence(folder), (conf, folder))
            for folder in (self.slug(P / "open"), "-other-home-projects-open", "-other-home-projects-section"):
                self.assertFalse(fence(folder), (conf, folder))
            out = self.counts()   # the whole road, a link loop in the registry included
            self.assertIn(f"(fenced={len(fenced)},", out)
            self.assertIn(f"share={100 * (5 - len(fenced)) / 5:.1f}%", out)

    def test_counts_pass_over_and_no_kept_cwd(self):
        register(["open", "sec"], ["sec"])
        open_cwd = str(P / "open")
        folder = self.slug(P / "open")
        write_raw(U / ".claude" / "projects" / folder / "s-send.jsonl", [
            jline({"type": "attachment", "cwd": open_cwd, "attachment": {"type": "auto_mode_rules", "text": "projects/sec"}}),
            jline({"type": "api-request-blob", "cwd": open_cwd, "blob": "projects/sec"}),
            jline({"type": "user", "cwd": open_cwd, "text": "hello"}),
        ])
        write_raw(U / ".claude" / "projects" / folder / "s-empty.jsonl", [
            jline({"type": "attachment", "cwd": open_cwd, "attachment": {"type": "auto_mode_rules", "text": "projects/sec"}}),
        ])
        out = self.counts()
        self.assertIn("share=50.0% (1/2, open-only=50.0% 1/2)", out)
        self.assertIn("opened=0, no kept cwd=1, D2=0", out)
        self.assertIn("lines: cut=2 kept=1 (D2=0; D2-C)", out)

    def test_one_signal_during_the_cleanup_leaves_no_stage(self):
        register(["open", "sec"], ["sec"])
        self.session(self.slug(P / "open"), "s.jsonl")
        key = CFG / "wharf" / "transcript-mirror-to"
        key.write_text("peer-a:./wharf/transcripts\n")
        self.addCleanup(key.unlink)
        logs = U / ".local" / "state" / "regatta"
        for name, rc in (("SIGTERM", 143), ("SIGHUP", 129), ("SIGINT", -2)):
            r = subprocess.run([sys.executable, "-c", SIGNAL_IN_CLEANUP, name, str(self.TEND), "--mirror", "--dry-run"],
                               capture_output=True, text=True)
            self.assertIn("signalled", r.stderr, r)
            self.assertEqual(r.returncode, rc, r)
            self.assertEqual([p.name for p in logs.iterdir()], ["mirror-stage.lock"], name)


if __name__ == "__main__":
    unittest.main(verbosity=2)
