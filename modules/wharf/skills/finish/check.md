# The check, when it is not a plain pass

Part of the finish skill (`SKILL.md` beside this file). Read at step 1 (and again for 11.2's check, the Without-GitHub road's and a fix's) when the check's summary is anything but plain passes: a red (exit 1), an `ABSENT` or `UNRUN` line, a `not run on this host` line, a killed script, a publish gate refusing `no private word list`, or a failure the local road reruns.

Local suites use the scoped line and pass memory
under `CHECK_SLOTS`; `--only <script>…` reruns named failures locally, and `--full --fresh`
reruns the whole line for changes outside what scope or memory can see. A killed script (`rc=137`, `rc=143`, `INTERRUPTED`) is rerun with `--only`.

An `ABSENT` line is a script main added after this branch forked; step 11.1's rebase brings it, and
it is not a failure. An `UNRUN <command>` line (exit 3) is one only this branch's line has: run each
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
block. A red CI line, a command CI's line covers, a branch that touches a failing suite, a new failing case, and a
command with no verdict all stop: never argue past one. A fix this run makes is a new tip: run the check again,
then `--main-red` on that run.
