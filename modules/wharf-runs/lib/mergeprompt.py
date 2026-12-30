"""The merge-run prompt, shared by the launcher and transcript-rule tests without launcher imports."""
import os

# A merge run's bound for one test file where the PR's CI runs the suites (merge-run-slow-files, 2026-12-22): `check --only`
# stops the file past it. run-vendor's file_bound puts it in FILE_MARK, in the worktree's git dir, while the run works.
FILE_BOUND_S = int(os.environ.get("VENDOR_MERGE_FILE_BOUND", "300"))
TEST_BUDGET_S = int(os.environ.get("VENDOR_MERGE_TEST_BUDGET", "900"))
FILE_MARK = "merge-run-file-bound"


def named(files, cap=40):
    """FILES for a prompt or a hold line, at most CAP of them named: a long list would pass the fence's message cap
    and refuse every fire before any turn."""
    text = ", ".join(files[:cap])
    return text + (" and %d more (`git diff --name-only --diff-filter=U` lists them)" % (len(files) - cap)
                   if len(files) > cap else "")


ONE_TEST = "<one test file, such as modules/<m>/tests/test_<x>.sh>"


def targeted(call, reach):
    """What a merge turn runs where the repo's whole suites run on CI alone (checks-ci-only, 2026-12-22): the test files
    of what it touched, one at a time through CALL. Its verdict's words stay the judge's fixed line."""
    return ("only the test files that cover %s, one at a time, each through %s. Run test files that had conflicts first. "
            "Allow %d s total for all test files together, starting with the first test. When that budget runs out, "
            "stop testing, name any files you did not run in your reply and write the verdict on what did run, in its "
            "fixed words. Leave skipped files to the PR's CI, which runs the suites on the committed tip. "
            "Never run a module's whole tests/check.sh or the check line here. If no test file covers the change, none "
            "is owed. The call stops a file still running after %d s. If a slow file offers a single case or a part "
            "through an environment variable its header names, run that alone from the start. If `check --only` refuses "
            "a suite because `this repo's checks run on CI`, leave it to CI just like `PENDING CI` (exit 75). "
            "Never write `HELD` for that refusal. A file left to CI (including when the budget runs out) is neither "
            "a pass nor a failing suite nor one you could not run, so never run it again, whole or in part. "
            "A failing case reported before the stop is a failing suite. Treat the tests you ran as the suites below"
            % (reach, call, TEST_BUDGET_S, FILE_BOUND_S))


def merge_prompt(name, cli, main, tip, branch, wt, files, suites, verdict, *, check, idle_prefix, ci=False, session=""):
    """A dispatched Claude session resolves this merge. CLI identifies the build it serves."""
    run = ("; ".join("`%s %s --only '%s'`" % (check, wt, s) for s in suites) if suites else
           "the project's check (AGENTS.md's check line) through `%s %s --only <script>`, scoped to what the "
           "conflicted files reach" % (check, wt))
    if ci:
        run = targeted("`%s %s --only %s`" % (check, wt, ONE_TEST), "the conflicted files")
    lead = "Dispatch's start merge" if cli == "claude" else "A vendor build's launcher (%s)" % cli
    tail = "dispatch reads the merge" if cli == "claude" else "the vendor launcher reads the merge"
    return ("%s\n\n"
            "%s could not merge origin/%s (%s) into %s, this worktree's branch: %s conflict. "
            "You are its merge run: unattended, so decide and never ask. Work only in this worktree. "
            "1. Run `git merge --no-edit %s` (that commit exactly: do not fetch). "
            "2. Resolve each conflict keeping both sides' intent, main's change and the branch's, with no conflict "
            "marker left, read the trap files AGENTS.md's Traps index names (`.claude/rules/traps-*.md`) for the files you touch, and `git add` each resolved file. "
            "3. Run %s, and fix what the merge broke (staged too). "
            "4. Leave the merge open: never commit it and never abort it; the launcher checks your resolution and "
            "commits the merge itself. "
            "5. Write the file %s, one line: `MERGED: suites passed` when every conflict is resolved and the suites "
            "pass, else `HELD: <why>` (a conflict you could not resolve with both intents kept, or a suite still "
            "failing). Delete nothing else and leave no other file behind. "
            "Never commit, rebase, reset, push, amend, run /finish, pr or dispatch, change nothing the merge does not "
            "need, and start no other agent. End your reply with exactly: %s"
            % (name, lead, main, tip[:12], branch, named(files),
               tip + (" -m merge-run-" + session if session else ""), run, verdict, idle_prefix + tail))
