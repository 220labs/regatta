#!/bin/sh
# keel's shell face. The plugin itself needs no install (its bin/ is on the Bash PATH while enabled); this
# script adds the one job that is not a plugin file, the lookout watch (docs/lookout-realtime-2026-11-20.md S5):
#   --check      whether the core is found, which optional peers are, and the watch's job
#   --plist      print the watch's launchd plist
#   --schedule   write it to the home folder's Library/LaunchAgents and load it: a standing job, written once, that runs
#                `keel lookout watch` only while the lookout is armed (`keel lookout --arm` and `--disarm` load
#                and unload it; on Linux wharf-runs' systemd-launchctl loads it as an enabled user unit)
#   --remove     unload it and delete the plist (on an armed host the next pass writes it again: disarm, or set the
#                config key keel/watch-auto to off)
# --schedule is no host's step since 2026-12-04: the watch follows the arm, so `keel lookout --arm` and each ask poll's
# pass write and load a missing job themselves (lib/watchjob.py's ensure); --schedule stays for a host set by hand.
# lib/watchjob.py holds the job, and its header the variables a suite stands in. The hooks are wired by the overlay's
# bootstrap.sh --hooks until the plugin carries hooks.json (the design's D3-B).
set -eu
here=$(cd "$(dirname "$0")" && pwd)
case "${1:-}" in
  --check)
    python3 - "$here" <<'PY'
import sys
sys.path.insert(0, sys.argv[1] + "/lib")
import find_core
sys.path.insert(0, find_core.hooks())
import common
print("core:  %s" % common.__file__)
for name, lost in (("asklib.py", "the relay check; a relayed answer reads as the owner's"),
                   ("surfaces.py", "the listener reminder"), ("ask", "the ask line names bin/ask bare"),
                   ("dispatch-rc", "no run told alive"), ("docs-index", "no record banner stamped"),
                   ("claude-settings", "sheep gate refuses to write settings"),
                   ("systemd-launchctl", "off a Mac, the watch's job is not loaded")):
    p = common.tool(name)
    print("peer:  %-17s %s" % (name, p or "absent — " + lost))
PY
    python3 -B "$here/lib/watchjob.py" check
    ;;
  --plist) python3 -B "$here/lib/watchjob.py" plist ;;
  --schedule) python3 -B "$here/lib/watchjob.py" schedule ;;
  --remove) python3 -B "$here/lib/watchjob.py" remove ;;
  "") echo "keel: the plugin needs no install; --schedule adds the lookout watch's job, --check says what is found" ;;
  *) echo "usage: install.sh [--check | --plist | --schedule | --remove]" >&2; exit 2 ;;
esac
