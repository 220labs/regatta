"""The desk's LaunchAgent, one shape for its two writers: install.sh --schedule and `burst arm` where no job stands.

LIGHTHOUSE_DESK=1 makes it the desk's job, the one reader of the owner's token (bin/ops' header). A job does not
inherit the installer's shell, so the config dir's override is carried. The PATH ends with the home folder's
.local/bin, Claude Code's native installer's home for `claude`, which the gate's claude rows run: without it every
classify read "claude -p did not answer" (the desk's first pass, 2026-10-29). /snap/bin is where a node's gcloud may
live, which the overflow tick's burst runs.
"""
import os
import sys


def job_path():
    return "/opt/homebrew/bin:/usr/local/bin:/snap/bin:/usr/bin:/bin:/usr/sbin:/sbin:%s/.local/bin" % os.path.expanduser("~")


def plist(module, label, verb, every, log, args=None, log_name=None, desk=True, env_extra=None, process_type=None):
    """The job's dict: MODULE the lighthouse folder it runs from, LOG the log folder (a Path)."""
    env = {"PATH": job_path()}
    if desk:
        env["LIGHTHOUSE_DESK"] = "1"
    if env_extra:
        env.update(env_extra)
    if os.environ.get("REGATTA_CONFIG"):
        env["REGATTA_CONFIG"] = os.environ["REGATTA_CONFIG"]
    out = str(log / (log_name or ("ops-%s.log" % verb)))
    argv = [sys.executable, os.path.join(str(module), "bin", "ops"), *(args if args is not None else [verb])]
    d = {"Label": label, "ProgramArguments": argv,
         "StartInterval": int(every), "RunAtLoad": True, "EnvironmentVariables": env,
         "StandardOutPath": out, "StandardErrorPath": out}
    if process_type:
        d["ProcessType"] = process_type
    return d
