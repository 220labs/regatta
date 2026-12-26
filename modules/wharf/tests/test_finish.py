"""Run finish's actual report template and preflight through the real Stop hook, offline."""
import json
import os
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SKILL = ROOT / "modules/wharf/skills/finish/SKILL.md"
PASTE = ROOT / "modules/keel/bin/paste-paths"
LAUNCHER = ROOT / "modules/wharf-runs/bin/autofinish-run"
SID = "finish-test"


# keel is an optional peer: skip only where the module is absent (the twin without it); keel present
# without the tool fails, never a quiet skip (AGENTS.md: a case guarded on a file's presence)
@unittest.skipUnless((ROOT / "modules/keel").is_dir(), "finish's Stop preflight needs the optional keel peer")
class FinishReport(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.worktree = self.root / "repo"
        self.report = self.root / "report.md"
        # where Claude Code keeps it: <config dir>/projects/<start cwd's slug>/<session id>.jsonl
        self.claude_dir = self.root / "claude-login"
        self.transcript = self.claude_dir / "projects" / "-repo" / (SID + ".jsonl")
        self.transcript.parent.mkdir(parents=True)
        account, config = self.root / "account", self.root / "config"
        account.mkdir()
        (config / "regatta").mkdir(parents=True)
        (config / "regatta/owner").write_text("Sam\n")
        (config / "home").write_text(str(ROOT) + "\n")
        gitconfig = self.root / "gitconfig"
        gitconfig.write_text("[init]\n defaultBranch = main\n")
        # Never inherit a launcher's session, skipper, git discovery or live config.
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("CLAUDE", "DISPATCH_", "REGATTA_", "GIT_", "ASK_", "MEMO_", "SPACESHEEP_"))}
        self.env.update(HOME=str(account), REGATTA_CONFIG=str(config), GIT_CONFIG_GLOBAL=str(gitconfig),
                        GIT_CONFIG_NOSYSTEM="1", GIT_TEMPLATE_DIR=str(self.root / "template"),
                        REGATTA_LAPTOP="another-terminal", CLAUDE_UNATTENDED="autofinish",
                        REGATTA_UNATTENDED="autofinish", CLAUDE_CODE_SESSION_ID=SID,
                        CLAUDE_CONFIG_DIR=str(self.claude_dir), PYTHONDONTWRITEBYTECODE="1")
        self.env.pop("BASH_ENV", None)
        Path(self.env["GIT_TEMPLATE_DIR"]).mkdir()
        self.run_command(["git", "init", "-q", str(self.worktree)], check=True)
        state = self.worktree / ".git/claude"
        state.mkdir()
        (state / "autofinish.json").write_text(json.dumps(dict(session=SID, by="typed", started=1)))
        self.entries = [
            dict(type="user", origin=dict(kind="human"), message=dict(content="/finish --unattended")),
            dict(type="assistant", message=dict(content=[dict(type="tool_use", name="Bash", id="1",
                 input=dict(command="touch .git/claude/finishing"))])),
            dict(type="user", message=dict(content=[dict(type="tool_result", tool_use_id="1", content="")]))]
        self.write_transcript()
        skill = SKILL.read_text()
        self.template = textwrap.dedent(re.search(
            r"<!-- finish-report-template -->\s*```markdown\n(.*?)\n\s*```", skill, re.S)[1])
        self.preflight_text = textwrap.dedent(re.search(
            r"<!-- finish-report-preflight -->\s*```bash\n(.*?)\n\s*```", skill, re.S)[1])

    def run_command(self, args, **kwargs):
        return subprocess.run(args, env=self.env, text=True, capture_output=True, timeout=30, **kwargs)

    def write_transcript(self):
        self.transcript.write_text("".join(json.dumps(row) + "\n" for row in self.entries))

    @property
    def preflight(self):
        """The skill's block as a finisher fills it: the bare tool name is the peer's path ("Where the
        tools are"), `<draft>` the draft's absolute path."""
        cmd = re.sub(r"^paste-paths ", str(PASTE) + " ", self.preflight_text, flags=re.M)
        return cmd.replace("<draft>", str(self.report))

    def render(self, shape):
        done = "✅ SAM, IT'S FINE — THIS SESSION IS REALLY DONE. YOU HAVEN'T FORGOTTEN ANYTHING."
        note = "✅ SAM, THIS SESSION IS DONE — BUT READ THE NOTE ABOVE BEFORE YOU CLOSE IT."
        values = dict(DO_THIS_NOW_BLOCK="", OUTCOME="Merged the closing report.",
                      repo="sample", N="42", summary="closing report", owner="example", SHIP_EMOJI="🛳️ ⛵ 🚢",
                      **{"merged | readied, automerge running": "merged"},
                      CHECK_RESULT="test: the module suite passed.", LEARNINGS="recorded in docs/review.md.",
                      OPEN_ITEMS="None.", CLOSING_LINE=done)
        if shape == "launched":
            values.update(OUTCOME="Readied; automerge is still running. The branch is not on main yet.",
                          CLOSING_LINE=note, **{"merged | readied, automerge running": "readied, automerge running"})
        elif shape == "stopped":
            values.update(OUTCOME="⚠ step 1 — review findings remain.",
                          OPEN_ITEMS="- Review findings (docs/review.md, Findings). next: watch — the lander's fix round "
                                     "checked: review report → one remains.",
                          CLOSING_LINE="⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — the lander's road: fix round 1 of 3")
        elif shape == "refused":
            launcher = ROOT / "modules/wharf-runs/bin/autofinish-run"
            values.update(DO_THIS_NOW_BLOCK=f"**Do this now**\n\n```bash\n{launcher} {self.worktree}\n```\n",
                          OUTCOME="⚠ step 4 — deployment held; the machine road is unavailable. Retry after the answer is committed.",
                          OPEN_ITEMS="- Deployment hold (docs/review.md, Owner action). next: owner — D1 in "
                                     "[review](/abs/docs/review.md#L1) not checked: needs the owner's decision",
                          CLOSING_LINE="🛑 SAM, THIS SESSION IS WAITING FOR YOU — settle the recorded deployment hold.")
        template = self.template
        if shape in ("stopped", "refused"):  # nothing launched: the Shipped line is omitted
            template = "\n".join(line for line in template.split("\n") if "**Shipped:**" not in line)
        for name, value in values.items():
            template = template.replace("<" + name + ">", value)
        self.assertNotRegex(template, r"<[A-Za-z_][^<>\n]*>", "a template field the case never filled")
        return template.strip() + "\n"

    def preflight_reply(self, reply):
        self.report.write_text(reply)
        return self.run_command(["bash", "-c", self.preflight], cwd=self.worktree)

    def stop(self, reply, active=False):
        data = dict(last_assistant_message=reply, transcript_path=str(self.transcript),
                    cwd=str(self.worktree), session_id=SID, stop_hook_active=active)
        return self.run_command([sys.executable, str(PASTE), "--stop-hook"], input=json.dumps(data), cwd=self.worktree)

    def assert_clean(self, reply):
        preview = self.preflight_reply(reply)
        self.assertEqual((preview.returncode, preview.stdout, preview.stderr), (0, "", ""))
        hook = self.stop(reply)
        self.assertEqual((hook.returncode, hook.stdout, hook.stderr), (0, "", ""))

    def assert_blocked(self, reply, finding):
        """The preflight exits 3 with the hook's own findings, worded for an unsent draft."""
        preview = self.preflight_reply(reply)
        self.assertEqual(preview.returncode, 3, preview.stderr)
        hook = self.stop(reply)
        self.assertEqual(hook.returncode, 0, hook.stderr)
        self.assertEqual(preview.stderr + hook.stderr, "")
        verdict, early = json.loads(hook.stdout), json.loads(preview.stdout)
        self.assertEqual((verdict["decision"], early["decision"]), ("block", "block"))
        self.assertIn(finding, verdict["reason"])
        head = "Preflight of a draft (paste-paths --check-reply): "
        self.assertTrue(early["reason"].startswith(head), early["reason"])
        self.assertNotIn("resend", early["reason"].split(": ", 1)[0])
        findings = early["reason"].split("fix the rest, then send it: ", 1)[1]
        self.assertTrue(verdict["reason"].endswith(findings), (verdict["reason"], findings))

    def test_unattended_merged_template_passes_first_stop(self):
        self.assert_clean(self.render("merged"))

    def test_launched_template_passes_first_stop(self):
        self.assert_clean(self.render("launched"))

    def test_stopped_template_passes_first_stop(self):
        self.assert_clean(self.render("stopped"))

    def test_refused_template_passes_first_stop(self):
        self.assert_clean(self.render("refused"))

    def test_current_payload_and_written_transcript_agree(self):
        reply = self.render("merged")
        self.entries.append(dict(type="assistant", message=dict(content=[dict(type="text", text=reply)])))
        self.write_transcript()
        before = self.transcript.read_bytes()
        self.assert_clean(reply)
        self.assertEqual(self.transcript.read_bytes(), before)

    def test_post_exit_report_uses_current_checkout_and_transcript(self):
        primary = self.root / "primary"
        self.worktree.rename(primary)
        self.worktree = primary
        moved = self.claude_dir / "projects" / "-primary" / (SID + ".jsonl")
        moved.parent.mkdir()
        self.transcript.rename(moved)
        self.transcript = moved
        self.assert_clean(self.render("merged"))

    def test_transcript_found_under_another_login(self):
        """CLAUDE_CONFIG_DIR unset (the default login): found under a `.claude*` login folder in the home folder."""
        moved = Path(self.env["HOME"]) / ".claude-x" / "projects" / "-repo" / (SID + ".jsonl")
        moved.parent.mkdir(parents=True)
        self.transcript.rename(moved)
        self.transcript = moved
        del self.env["CLAUDE_CONFIG_DIR"]
        self.assert_clean(self.render("merged"))

    def test_preflight_matches_the_landing_allow_rule(self):
        """An unattended landing may run only what autofinish-run allows: one rule per FINISH_TOOLS entry,
        `Bash(<root>/modules/<tool>*)`. A command through a variable (`python3 "$X" …`) matches none."""
        import fnmatch
        rules = re.findall(r'"([\w-]+/(?:bin|libexec|hooks)/[\w.-]+)[^"]*"', LAUNCHER.read_text().split("FINISH_TOOLS = (", 1)[1].split("\n\n", 1)[0])
        self.assertIn("keel/bin/paste-paths", rules)
        # the whole fenced block, as a finisher runs it: one line, no comment line before it, no variable
        block = self.preflight.strip()
        self.assertNotIn("\n", block)
        self.assertNotIn("$", block)
        self.assertTrue(fnmatch.fnmatchcase(block, f"{ROOT}/modules/keel/bin/paste-paths*"), block)

    def test_every_observed_pr_shape_is_refused(self):
        """The finish runs' first-Stop refusals, 2026-12-01 to 12-08: each shape, caught before sending."""
        merged = self.render("merged")
        for shape in ("Landed PR #1259.", "Landed regatta#1173.", "Filed #1720.",
                      "Landed [regatta#1191](https://github.com/example/regatta/pull/1191)."):
            with self.subTest(shape=shape):
                self.assert_blocked(merged.replace("Check:", shape + "\n\nCheck:"), "PR")

    def test_earlier_bare_pr_cannot_be_fixed_in_the_draft(self):
        """The gate reads the whole turn: a bare PR in an earlier message refuses every draft, so the skill
        puts the link rule on every message, and the preflight's wording says to send once the rest is fixed."""
        self.entries.append(dict(type="assistant", message=dict(content=[dict(
            type="text", text="Opened PR #1259; waiting for its CI.")])))
        self.write_transcript()
        self.assert_blocked(self.render("merged"), "PR #1259")
        self.assertIn("in every message of this run", SKILL.read_text())

    def test_a_crashed_check_is_no_findings(self):
        """A crash exits 2, never 3 (findings) nor 1 (Python's own crash code): here, an overlay marker
        without its keys makes the core's config raise at import."""
        (Path(self.env["REGATTA_CONFIG"]) / "regatta/overlay").write_text("x\n")
        result = self.preflight_reply(self.render("merged").replace("Check:", "Landed PR #1259.\n\nCheck:"))
        self.assertEqual((result.returncode, result.stdout), (2, ""), result.stderr)
        self.assertIn("check reply:", result.stderr)
        gone = self.root / "gone"
        gone.mkdir()
        result = self.run_command(["bash", "-c", f"cd {gone} && rmdir {gone} && {self.preflight}"])
        self.assertEqual(result.returncode, 2, result.stderr)

    def test_issue_link_with_summary_passes(self):
        merged = self.render("merged")
        issue = "Filed [sample-logbook#1720 (stale probe)](https://github.com/example/sample-logbook/issues/1720)."
        self.assert_clean(merged.replace("Check:", issue + "\n\nCheck:"))

    def test_each_owed_item_still_needs_its_check(self):
        reply = self.render("stopped").replace("checked: review report → one remains.", "")
        self.assert_blocked(reply, "owed or carried item(s) without a next: home")
        # Preflight always checks; the real hook keeps its original one-block limit.
        self.assertEqual(self.stop(reply, active=True).stdout, "")

    def test_a_carried_item_that_asks_is_refused(self):
        """backlog-flow S2 (docs/backlog-flow-2026-12-18.md R5-R6): the old `not checked: <why> — ask?` form blocks, and
        so does an item with its check and no next:; only an owner's item may go unchecked."""
        refused = self.render("refused")
        self.assert_blocked(refused.replace("needs the owner's decision", "needs the owner's decision — ask?"),
                            "do it, check it, or give it a home")
        self.assert_blocked(self.render("stopped").replace("next: watch — the lander's fix round ", ""),
                            "no next: - Review findings")
        self.assert_blocked(refused.replace("next: owner — D1 in [review](/abs/docs/review.md#L1)",
                                            "next: fleet — claude/host/2026-12-18-hold"), "may not go unchecked")

    def test_a_filing_off_repo_names_its_edges_outside_the_carried_list(self):
        """Where `todo-md route` says todo, a review edge left unfixed has no issue to cite: review.md names it under
        its own Not filed list, which the carried-item rule never judges, so the report passes (code review of round
        1); the same edge carried as `next: desk` with no filing is refused."""
        edge = "- review edge: the retry reads a stale row (modules/x.py:12), class B, below the bar."
        merged = self.render("merged")
        self.assert_clean(merged.replace("**Open items carried forward:**",
                                         "**Not filed (filing off here):**\n" + edge + "\n\n**Open items carried forward:**"))
        self.assert_blocked(merged.replace("**Open items carried forward:**\nNone.",
                                           "**Open items carried forward:**\n" + edge.replace(
                                               ", below the bar.", ". next: desk — below the bar checked: todo-md "
                                               "route → todo")), "next: desk names nothing that moves it")

    def test_an_unreadable_switch_is_said_never_could_not_check(self):
        """A `keel/owed-next` that reads as neither on nor off is the rule's default, on, said on stderr: the preflight
        still judges (exit 0 clean, 3 findings), never exit 2 (round 1's review of backlog-flow S2)."""
        (Path(self.env["REGATTA_CONFIG"]) / "keel").mkdir()
        (Path(self.env["REGATTA_CONFIG"]) / "keel/owed-next").write_text("maybe\n")
        clean = self.preflight_reply(self.render("stopped"))
        self.assertEqual((clean.returncode, clean.stdout), (0, ""), clean.stderr)
        self.assertIn("keel/owed-next reads 'maybe', neither on nor off: on, the default", clean.stderr)
        asks = self.preflight_reply(self.render("stopped").replace("one remains.", "one remains — ask?"))
        self.assertEqual(asks.returncode, 3, asks.stderr)
        self.assertIn("do it, check it, or give it a home", json.loads(asks.stdout)["reason"])

    def test_earlier_turn_message_is_still_owed(self):
        self.entries.append(dict(type="assistant", message=dict(content=[dict(
            type="text", text="**Still owed by you:**\n- Earlier item.")])))
        self.write_transcript()
        self.assert_blocked(self.render("merged"), "owed or carried item(s) without a next: home")

    def test_launched_report_still_needs_its_fixed_ending(self):
        self.assert_blocked(self.render("merged").rsplit("\n", 2)[0] + "\n", "ends with one of its closing lines")

    def test_ending_must_still_be_last(self):
        self.assert_blocked(self.render("merged") + "More prose.\n", "only links may follow it")

    def test_owner_stop_still_needs_external_finish(self):
        reply = self.render("refused").split("```\n", 1)[1]
        self.assert_blocked(reply, "finishes it from outside")

    def test_other_reply_rules_still_apply(self):
        self.assert_blocked(self.render("merged").replace("Check:", "Merged #42.\n\nCheck:"), "bare PR number")

    def test_missing_draft_or_transcript_is_no_pass(self):
        self.report.write_text(self.render("merged"))
        self.report.unlink()
        result = self.run_command(["bash", "-c", self.preflight])
        self.assertEqual(result.returncode, 2)
        self.assertIn("check reply:", result.stderr)
        self.report.write_text("A draft.")
        self.transcript.unlink()
        result = self.run_command(["bash", "-c", self.preflight])
        self.assertEqual(result.returncode, 2)
        self.assertIn("check reply:", result.stderr)

    def test_a_hand_off_stop_owes_no_finish_line(self):
        """agy-kit S12: `⚠ step N` makes the preflight ask for an autofinish-run line, and that run would take in the foreign push."""
        first = re.search(r"its first line `(⚠ [^`]*?) — <the refusal>`", (SKILL.parent / "handoff.md").read_text()).group(1)
        for head, owes in ((first, False), ("⚠ step 5", True)):
            with self.subTest(head=head):
                result = self.preflight_reply(f"{head} — origin has moved, so this landing stopped.\n\n🛑 SAM, THIS SESSION IS WAITING FOR YOU — say which copy stands\n")
                self.assertEqual("the line that finishes it from outside" in result.stdout + result.stderr, owes, result.stdout + result.stderr)
                self.assertEqual(result.returncode, 3 if owes else 0, result.stdout + result.stderr)

    def test_empty_draft_is_no_pass(self):
        result = self.preflight_reply("\n")
        self.assertEqual(result.returncode, 2)
        self.assertIn("draft reply is empty", result.stderr)

    def test_unreadable_context_is_no_pass(self):
        for text in ("", "not JSON\n", "[]\n"):
            with self.subTest(transcript=text):
                self.transcript.write_text(text)
                result = self.preflight_reply(self.render("merged"))
                self.assertEqual(result.returncode, 2)
                self.assertIn("transcript has no readable entries", result.stderr)

    def test_missing_session_or_transcript_is_no_pass(self):
        self.report.write_text(self.render("merged"))
        del self.env["CLAUDE_CODE_SESSION_ID"]
        result = self.run_command([sys.executable, str(PASTE), "--check-reply", str(self.report)], cwd=self.worktree)
        self.assertEqual(result.returncode, 2)
        self.assertIn("no session id", result.stderr)
        self.env["CLAUDE_CODE_SESSION_ID"] = "another-session"
        result = self.run_command([sys.executable, str(PASTE), "--check-reply", str(self.report)], cwd=self.worktree)
        self.assertEqual(result.returncode, 2)
        self.assertIn("no transcript for session another-session", result.stderr)


class FinishSpine(unittest.TestCase):
    """SKILL.md is a spine: after a compaction Claude Code attaches again only an invoked skill's
    first 5,000 tokens, so the whole spine must fit in that, and each step's text lives in a file
    beside it that the spine names (finish-spine-5k, 2026-12-11)."""

    def test_spine_fits_the_reattached_part(self):
        # 16,384 bytes of this prose is under 5,000 tokens; 16,376 since finish-read-late (the split left 15,991)
        self.assertLessEqual(len(SKILL.read_bytes()), 16384)

    def test_step_files_are_read_at_their_step(self):
        # "read it now" in the spine was taken as now: the first run on it opened eight step files by its
        # sixth turn, four of them twice, a `cat` of two being cut at the Bash cap (finish-read-late, 2026-12-12)
        spine = " ".join(SKILL.read_text().split())
        self.assertIn("Open a step's file when the run reaches that step, never ahead", spine)
        self.assertIn("one Read call per file", spine)
        # live.md's step 1 part and the vault's route are no check: they keep their time before step 2, and the
        # check's own time covers local.md's rebase (the landing review of finish-read-late)
        self.assertIn("Before step 2: a `live:` system, `live.md`'s step 1 part; "
                      "where `pr route` prints anything but a `route: pr` line, `vault.md`", spine)
        self.assertIn("after the road's rebase: 11.1 or `local.md`'s", spine)
        local = " ".join((SKILL.parent / "local.md").read_text().split())
        self.assertIn("step 1's check and review", local)
        self.assertIn("Beside it, step 1's review gate (`check-road.md`'s review part", local)
        for name in ("check-road", "review", "wrap-up", "curate", "report", "launch", "stops"):
            self.assertIn(f"`{name}.md`", spine)
            self.assertNotRegex(spine, rf"`{name}\.md`(; read it)? now\b")

    def test_a_hand_off_is_read_before_any_word_of_it_is_resolved(self):
        """agy-kit S12, R16: a malformed line must reach the check, never `pickup show` or a plain /finish."""
        spine = SKILL.read_text()
        args = spine[spine.index("**Arguments.**"):]
        self.assertLess(args.index("**`--handoff`** anywhere in them: `handoff.md` before all else"), args.index("A branch (flags aside"))
        self.assertIn("An `Agy-Handoff:` line: `handoff.md`, \"A later run\"", spine)
        page = (SKILL.parent / "handoff.md").read_text()
        steps = ["agy-handoff home", "agy-handoff check <line>", "--here --exact-tip <tip>", "`EnterWorktree` with", "agy-handoff check --here <line>",
                 "agy-handoff origin --pushed <known> <line>"]
        at = [page.index(s) for s in steps]
        self.assertEqual(at, sorted(at), "both proofs, and the pinned open between them, come before the phases")
        for tool, line in (("modules/wharf/bin/agy-handoff", ("check --here", "origin", "home")), ("modules/wharf-runs/bin/pickup", ("open",))):
            if (ROOT / tool).is_file():
                for verb in line:
                    said = subprocess.run([sys.executable, str(ROOT / tool), *verb.split()[:1], "--help"], capture_output=True, text=True, timeout=60)
                    self.assertEqual(said.returncode, 0, said.stderr)
                    if verb == "open":
                        self.assertIn("--exact-tip", said.stdout)

    def test_every_named_step_file_exists(self):
        folder = SKILL.parent
        named = set()
        for md in folder.glob("*.md"):
            named.update(re.findall(r"base directory>/([A-Za-z0-9_-]+\.md)", md.read_text()))
        self.assertTrue(named)
        self.assertEqual(sorted(n for n in named if not (folder / n).is_file()), [])


if __name__ == "__main__":
    unittest.main()
