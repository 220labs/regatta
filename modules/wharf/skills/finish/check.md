# The check, when it is not a plain pass

Part of the finish skill (`SKILL.md` beside this file). Read at step 1 (and again for 11.2's check, the Without-GitHub road's and a fix's) when the check's summary is anything but plain passes: a red (exit 1), a red CI line, no verdict (`PENDING`, `INTERRUPTED … by no room`), an `ABSENT` or `UNRUN` line, a `not run on this host` line, a killed script, a publish gate refusing `no private word list`, or a `REFUSED` line.

Whole suites run on the PR's CI, never here (checks-ci-only, 2026-12-22): to look at one failing case,
`check <this worktree> --only <its one test file, modules/<m>/tests/test_<x>.sh>`; a module's whole
`tests/check.sh`, `--local`, `--full` and `--fresh` are refused wherever CI is the road, and `--local-why` is a person's,
refused unattended. A local input that was killed (`rc=137`, `rc=143`, `INTERRUPTED`) is run again by the same check.
A repo with no CI road runs its scoped line here, `--full --fresh` the whole of it.

**A `REFUSED` line** (exit 2) names what waiting cannot change: uncommitted work (commit it first), a moved main under a
ready PR (rebase, as step 11.1), a launched PR (`pr hold` first), a missing gh. Do what it says once and start the same
check again; a second refusal is a stop that quotes it.

**A red CI line** (`rc=… CI <name>` red, or `FAILED` naming a CI context; landing-ci-reds, 2026-12-15: 69 landings
in two weeks stopped on a CI red the branch did not cause, a person's one rerun each time): before you call the check
failed or start a fix for a case this branch's change does not reach (a suite it never touches, a killed or timed-out
case), ask its one rerun: `pr rerun-red <this branch's PR number> --head <the full sha this check judged>`. Exit 0:
start the same check command again, with a new `--out` folder (unattended, as unattended.md's step 1 says), and take
its verdict in place of the red. Exit 2: wait five minutes, then ask once more; a second 2 is exit 1. Exit 3 (the
red run saw a base main has since moved past: a rerun would replay it): go back to step 11.1's rebase onto
`origin/main`, push as launch.md's 11.2 says (the lease on this landing's last push), and start the same check on the
new tip, once a landing; that tip's red is judged afresh, its own rerun-red included, and a second exit 3 is exit 1.
Exit 1 (each red run rerun once already, no Actions run behind it, the head not this tip): the red stands,
quote the verb's line. A red after the rerun is the branch's own when its change can reach the case: fix it, as
before. One it cannot reach is a stop that names the rerun and its run; never `ci-circleci … rerun` (credits) and
never `gh run rerun`: the verb is the one road, once a run, shared with `pr restack`.

A CI line that says `left no log (HTTP 404)` or `its log is empty` names no cause: it is a red like any other, never put
down to the runner. Ask the one rerun, then read the rerun's log: the first such red was the branch's own hang. A line
with `cut; …` says where to look: the last case each interrupted part printed (a part may have ended), or the commands
started and not seen to end, whose logs were never printed. A suite that runs parts at once prints each only once it
ended, so with no trap's word the hung part may be a later one than the case quoted.

**No verdict** (landing-ci-reds: a summary ending `PENDING …`, exit 4 or 75, CI gave none, and no local line stands in
for it; or `INTERRUPTED 0/0 by no room — …`, exit 75, a repo with no CI road on a host with no room): a wait, never a red and never a stop at once.
Wait ten minutes (polls under the Bash cap, unattended), then start the same check command again with a new `--out`
folder and `--ci-wait 10` (it joins the run CI already has); up to six times, two hours in all beside the first run's own
wait. Only a run still without a verdict after that is a stop, and its ⚠ line says `no check verdict after <n> hours of
waiting`, the time really waited, with each try's last summary line.

An `ABSENT` line is a script main added after this branch forked, and it is not a failure. At step 1's check,
step 11.1's rebase brings it. At step 11.2's check, main added it after that rebase. Under `--ci-no-merge` that check
starts behind main (landing-conflicts S1), so the script never runs on this patch before it lands: name it as unrun in
the report. An `UNRUN <command>` line (exit 3) is one only this branch's line has: run each
by its own Bash call — unattended, `nohup` and poll it as unattended.md's step 1 says when it runs long — and the check passed only
when each exits 0.
**Off a Mac** (the Linux node; node-lands, 2026-10-31) wharf-runs' and sextant's macOS-only suites print
`not run on this host (a macOS run of this line covers it; …)`: the check passing here, as a
`SKIP` is — the pull request's `check` on a macOS runner runs them, and `pr merge` waits for it. Name them in the report. A publish
gate that refuses with `no private word list` is a host missing its list (`wharf-runs/install.sh --check`
names it): a failed check, the owner's to fix — never a skipped gate.

**A red that main shares** (the finish-stops study's D2-B, the owner's pick of 2026-11-30): when the check ends
red (exit 1) with no `rc=… CI <name>` line red, or an UNRUN command run by hand (above) fails, run `check <this
worktree> --main-red <its --out folder>` before calling the check failed, never your own reading of main's red
(attended: the Bash tool's `run_in_background`; unattended, in one call: `rm -f <that folder>/main-red.json && nohup
<check's path> <this worktree> --main-red <that folder> > <that folder>.main-red.out 2>&1 & echo $! > <that
folder>.main-red.pid` — never the check's own nohup line, whose `--out` and CI options it refuses — then poll in
later calls until `<that folder>/main-red.json` exists or `kill -0 "$(cat <that folder>.main-red.pid)"` fails; an
exit with no JSON is a stop, `<that folder>.main-red.out` quoted). It runs that run's UNRUN
commands again under check's own rules (one only this branch's line has is refused there unattended: a stop; a run
with UNRUN lines needs `--hand-failed <command>` for each whose hand run failed, or `--hand-all-passed`, and one
named failed that passes on this rerun is a stop, as a failed hand run stays a failure), then
the red ones on main's tree at the branch's base on this host, and compares by case. Exit 0 (`MAIN-RED LAND`): the
check counts as passed; put
`<that folder>/main-red.md` verbatim at the top of the step 10 report (step 11.3 makes it the PR body), so a reviewer
sees why it landed. Exit 1 (`MAIN-RED STOP`): the check failed, as before, the reasons in that file quoted in the ⚠
block. A red CI line still red after its one rerun (above: the PR's required check binds the merge), a command CI's line covers, a branch that touches a failing suite, a new failing case, and a
command with no verdict all stop: never argue past one. A fix this run makes is a new tip: run the check again,
then `--main-red` on that run.
**A red main shares that cannot land** (red-main-card, the 11-30 sitting's D3-A): when `--main-red` stops, and no
fix of this run's is pending, run `python3 <regatta checkout>/modules/wharf-runs/bin/main_red.py compare --worktree
<this worktree> --out <that folder>`; it runs the red commands on main here again, up to two hours each. It is the
unattended landing's step alone (a typed `/finish` skips it and takes the ordinary stop: compare refuses any session but
the autofinish-run landing's own). Start it in one call: `rm -f <that folder>.compare.rc && nohup sh -c
'python3 <regatta checkout>/modules/wharf-runs/bin/main_red.py compare --worktree <this worktree> --out <that
folder> > <that folder>.compare.out 2>&1; echo $? > <that folder>.compare.rc' >/dev/null 2>&1 &` — then poll in
later calls until `<that folder>.compare.rc` exists, and read the exit from it and the ⏳ line from `<that
folder>.compare.out`). It asks the other question: is this red main's here, by `--main-red`'s rule that every
failing case fails the same way on main's run (never by its rule on touched files or CI)? Exit 75: end on the ⏳
line it printed, which names the helm card "main is red on <host>: <command>" (one card per host and command,
however many landings wait on it); health clears the card once the command passes on main here, and the lander's
`main-red` road re-puts this landing. Any other exit: the check failed, as before, the `main red:` reasons on its
output quoted in the ⚠ block. A red CI line, an UNRUN command or a run of part of the line is never main's red here.
