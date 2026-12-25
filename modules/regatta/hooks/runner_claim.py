"""runner_claim — take an idle self-hosted Linux runner out of service, never one that holds a job: the shell text
lighthouse's `burst` drain and wharf's `ci-provider --runner fit` both send to a runner host before they stop a unit.
Text only: it knows the runner's own files and processes, no host, repo or name. Stdlib, Python 3.9.
"""
import re

# A listener holds a job before its Worker runs: it reads the message, acquires the job (from then on GitHub counts it
# started, and fails it ten minutes after the runner is gone), renews it, and only then spawns Runner.Worker, a second or
# more in which GitHub's busy list and pgrep both read idle. Two jobs were stopped there on 2026-12-25. So the listener's
# own log is read too: it writes a line, flushed, before it acquires (CredentialManager's LoadCredentials and
# HostTraceListener, actions/runner v2.338.0), and an idle one is silent (none of 8 idle runners wrote a line in up to
# six minutes' watching, the same day). A line in the last LISTENER_QUIET_S means a job may be on its way: left for the
# next pass. Not much longer than that: a listener that cannot reach GitHub logs every 15 to 60 s, and would never drain.
# The look is repeated with the listener frozen (SIGSTOP), so nothing is acquired between it and the end, and the TERM is
# pending before the listener goes on: it cancels its poll and ends its session. A job GitHub has assigned but no runner
# has picked up in 60 s is queued again (GitHub's "Routing precedence for self-hosted runners"). What stays open: a
# message that reaches the frozen listener's socket and is acquired before the TERM's own thread cancels it, and an
# acquire or first renewal GitHub leaves unanswered for over LISTENER_QUIET_S, which logs nothing meanwhile.
# Anything unread (no listener, two, no log, not frozen) leaves the runner up. A pass first unfreezes what one killed
# inside its freeze left behind; no listener is frozen whose Worker is seen.
LISTENER_QUIET_S = 60   # s
CLAIM_IDLE = (
    'look() { pgrep -f "Runner.Worke[r]" >/dev/null; case $? in 0) echo busy; exit;; 1) ;; *) echo unread; exit;; esac; '
    '[ -n "$(find _diag -name "Runner_*.log")" ] || { echo unread; exit; }; '
    'n=$(find _diag -name "Runner_*.log" -newermt "' + str(LISTENER_QUIET_S) + ' seconds ago") && [ -z "$n" ] '
    '|| { echo busy; exit; }; }; '
    'p=$(pgrep -f "Runner.Listene[r]"); case $p in ""|*[!0-9]*) echo unread; exit;; esac; kill -CONT $p; look; '
    'trap "kill -CONT $p" EXIT; trap exit HUP INT PIPE TERM; kill -STOP $p; i=0; '
    'until ps -o stat= -p $p | grep -q "^T"; do i=$((i+1)); [ $i -lt 20 ] || { echo unread; exit; }; sleep 0.1; done; '
    'look; kill -TERM $p; kill -CONT $p; echo idle; i=0; '
    'while kill -0 $p && [ $i -lt 40 ]; do i=$((i+1)); sleep 0.2; done')

# On the host: $s is what CLAIM_IDLE, run in container @CTR@, said of its runner: `idle` (its listener ended, waited
# for), `busy`, `unread`, or nothing where podman failed. Where it says nothing, only a container podman says is not
# there (1; 125 is an error) holds no job, and is `idle` too. The caller stops the unit on `idle` alone, in the same
# remote command. @CTR@ stands outside the quoted script, so a shell variable may take its place.
CLAIM_SH = (
    's=$(podman exec @CTR@ sh -c "' + re.sub(r'(["$`\\])', r'\\\1', CLAIM_IDLE) + '" 2>/dev/null); '
    '[ -n "$s" ] || { podman container exists @CTR@; [ $? != 1 ] || s=idle; }')
