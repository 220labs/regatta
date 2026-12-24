"""A suite's worker-count refusal, bounded from outside (ci-solid's fix-round review).

usage: python3 jobs_refusal.py <a module's tests/check.sh> <its *_CHECK_JOBS variable>
Runs the script with the variable at 00, 01 and twenty digits, each under a 60-s bound (no `timeout` on a Mac), and
prints `<rc>:<said the 1-to-9999 refusal>` per value: a leading zero or a count `[` cannot read once left its side loop
spinning, and a regression would run the suite's parts or spin, which the bound turns into `timeout`."""
import os
import subprocess
import sys

out = []
for v in ("00", "01", "9" * 20):
    try:
        r = subprocess.run(["bash", sys.argv[1]], env=dict(os.environ, **{sys.argv[2]: v}), capture_output=True,
                           text=True, timeout=60, restore_signals=False)
        out.append("%d:%s" % (r.returncode, "from 1 to 9999" in r.stdout))
    except subprocess.TimeoutExpired:
        out.append("timeout")
print(" ".join(out))
