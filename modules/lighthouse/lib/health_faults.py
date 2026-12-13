"""Health's one-command repairs and its host-config veto (red-main-card, the 11-30 sitting's D3-A parts 2 and 3).

  health_faults.py <overlay> <check output file> <check rc file>

Part 3: a failure line of `bootstrap.sh --check` that advises `bootstrap.sh --hooks` is run once, then the check again;
only a green recheck prints `healed`. `--config` is named as a fault but never run here: from launchd it reads Drive as
EPERM and would drop every Drive-backed link, and it writes the config table's values, `wharf-runs/features` and the run
cap among them, so it stays sync.py's guarded config-on-move road (Drive present, claude-host, one run under a lock). No
other text is run, and consent (macOS's Local Network grant) or a privacy plugin's refusal has no recipe: the owner's.
Part 2: the check's verdict, after any repair, is written as health's veto in the core's log dir (dispatch-queue's
HEALTH_VETO): a red of a host-state fault class (a failure line advising `--hooks` or `--config`: this host's links,
hooks or config table) withholds `host-config`, which a repo whose check reads this host's config declares on main
(`- check-needs: host-config` in its AGENTS.md), so this host takes none of that repo's builds or landings while red,
and every other repo's as before; green empties it. A red with no such class (an over-budget rules/, a skill whose
frontmatter does not parse) is main's content, red on every host at that main: it withholds nothing, or the host would
refuse the very build that fixes main (the build review's round 3); that red stays the ordinary stop and the bulletin's. Nothing here writes the owner's `wharf-runs/features` line or a
live limit, so a recovery restores nothing the owner removed meanwhile.
"""
import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))  # cq: path-load standalone health helper resolves its module core
import find_core  # noqa: E402
sys.path.insert(0, find_core.hooks())  # cq: path-load standalone health helper imports the resolved core
import common  # noqa: E402


def verdict_lines(text):
    """The check's failure lines: a red with none reached no verdict (killed, crashed, never started)."""
    return [line for line in text.splitlines() if line.startswith(("⚠ ", "FAIL "))]


def repairs(text):
    """Only bootstrap's explicit advice on failure lines; never execute diagnostic text."""
    failed = "\n".join(verdict_lines(text))
    return [flag for flag in ("--hooks", "--config") if "bootstrap.sh " + flag in failed]


SAFE_REPAIRS = ("--hooks",)   # --config is sync.py's guarded road's, never launchd's (the docstring)


def heal(overlay, text, check):
    """One attempt per advised safe repair, then recheck. `healed` requires a passing check."""
    if not overlay:
        return None
    advised = [flag for flag in repairs(text) if flag in SAFE_REPAIRS]
    if not advised:
        return None
    for flag in advised:
        result = common.run_group([str(Path(overlay) / "bootstrap.sh"), flag], 120)
        print(result.stdout, end="")
        print(result.stderr, end="", file=sys.stderr)
        if result.returncode:
            print("health: repair %s failed" % flag)
            return None
    result = common.run_group(check, 600)
    if result.returncode == 0:
        print("health: healed (%s)" % ", ".join(advised))
    return result


HOST_CONFIG_NEED = "host-config"   # dispatch-queue's HOST_CONFIG_NEED
HEALTH_VETO = "health-features.json"   # dispatch-queue's HEALTH_VETO


def features(faults):
    """Health's veto, replaced whole under its lock: FAULTS red withhold host-config, none withholds nothing."""
    path = Path(common.LOG_DIR) / HEALTH_VETO
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = {"host": common.host_name(), "faults": sorted(set(faults)),
                "withheld": [HOST_CONFIG_NEED] if faults else []}
        tmp = path.with_suffix(".%d.tmp" % os.getpid())
        tmp.write_text(json.dumps(data) + "\n")
        tmp.replace(path)
    print("health features: %s" % ("withheld %s (%s)" % (HOST_CONFIG_NEED, ", ".join(data["faults"]))
                                   if faults else "%s restored" % HOST_CONFIG_NEED))


def main():
    overlay, output, rcfile = sys.argv[1:]
    path = Path(output)
    text, rc = path.read_text(), int(Path(rcfile).read_text())
    if rc and overlay and not os.environ.get("HEALTH_CHECK_CMD"):
        try:
            result = heal(overlay, text, [str(Path(overlay) / "bootstrap.sh"), "--check"])
            if result is not None:
                text, rc = result.stdout + result.stderr, result.returncode
        except (OSError, subprocess.SubprocessError) as e:
            print("health: repair could not finish (%s)" % type(e).__name__)
    # Only a host-state class withholds (the docstring): consent and plugin refusals have no advised repair and keep
    # their existing road, and a red of main's own content is every host's, which a veto here would only make unfixable.
    faults = [f.lstrip("-") for f in repairs(text)] if rc else []
    if rc and not verdict_lines(text):
        # a check killed, crashed or never started reached no verdict: the host's state is unknown, so the last
        # veto stands, never lifted as if green (the landing review)
        print("health features: check ended (exit %d) with no failure line: the last veto stands" % rc)
    else:
        if rc and not faults:
            print("health features: check red with no host-state fault class: %s withheld on none" % HOST_CONFIG_NEED)
        features(faults)
    path.write_text(text)
    Path(rcfile).write_text(str(rc))


if __name__ == "__main__":
    main()
