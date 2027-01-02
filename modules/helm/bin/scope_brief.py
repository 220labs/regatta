#!/usr/bin/env python3
"""The summary of a confidential scope's daily report, written by a model on a login that scope may use.

    scope_brief.py run NAME [DATE]     from inside the scope: the summaries that are due (DATE: that day's alone)

day_brief's own loop, held to one scope: it reads the week scope_days left in the scope's day folder, judges the scope
again before every call, takes the login the walk picks for the scope's repos (the gate's _picked_dir, as day_brief
does; none with room, or a repo the registry does not list, leaves the counted summary), and keeps the words, its lock
and its log in that folder. The model gets the day by stdin and runs in the shared cache folder with no folder of the
scope in its environment, so no title, word or path of the scope is on a command line or in the login's own files. scope_doc.write starts it (kick), at most every 30
minutes a scope. Stdlib only, Python 3.9.
"""
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:] = [str(HERE)] + [p for p in sys.path if p and p != str(HERE)]
import day_brief  # noqa: E402
import helmlib  # noqa: E402
import scope_days  # noqa: E402
import scope_doc  # noqa: E402


def command(name, *day):
    return [sys.executable, str(HERE / "scope_brief.py"), "run", name, *day]


def kick(name, console):
    """Start the job for scope NAME in a session of its own, unless one began under day_brief.EVERY ago."""
    env = dict(os.environ)   # as it stood before private(): the job takes the folder it names for the neutral one
    try:
        with scope_days.private(console):
            return day_brief.kick(None, None, cmd=command(name), env=env)
    except (OSError, scope_doc.Refused):
        return False   # the document stands without it; the next pass tries again


def routes(name, c, reg):
    """{a checkout's folder name: its registry key} of the scope's own repos, how the login walk knows them. A name two
    of its keys end in is no route."""
    judge, out = scope_doc.membership(c, reg, name), {}
    for key in reg.get("repos") or {}:
        if isinstance(key, str) and judge({"_cwd": str(c.PROJECTS / key)}) == "mine":
            short = Path(key).name
            out[short] = None if short in out else key
    return out


# all the model's call gets of this process's environment: who and where the login is, the way out to the network, and the
# owner's opt-outs. ask() adds the picked login and the gate its token. A list of what to drop leaked a name a review.
KEPT_ENV = {"HOME", "USER", "LOGNAME", "SHELL", "PATH", "TMPDIR", "TZ", "TERM", "LANG", "LANGUAGE", "__CF_USER_TEXT_ENCODING", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS",
            "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "all_proxy", "no_proxy", "NODE_USE_ENV_PROXY",
            "SSL_CERT_FILE", "SSL_CERT_DIR", "NODE_EXTRA_CA_CERTS", "ANTHROPIC_BASE_URL",
            "DISABLE_TELEMETRY", "DISABLE_ERROR_REPORTING", "DISABLE_AUTOUPDATER", "DO_NOT_TRACK", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"}


def neutral_env(name, c, reg):
    """KEPT_ENV and the locale for the model's call, none of them naming a folder of scope NAME: PATH loses its entries
    there and any that is no absolute path, another variable goes whole."""
    judge = scope_doc.membership(c, reg, name)
    own = [os.getcwd()] + [str(c.PROJECTS / k) for k in reg.get("repos") or {} if isinstance(k, str) and judge({"_cwd": str(c.PROJECTS / k)})]
    own += [e for e in ((reg.get("scopes") or {}).get(name) or {}).get("repos") or () if isinstance(e, str) and e.startswith("/") and not c.is_glob(e)]
    own = {p.casefold() for e in own for p in (e.rstrip("/"), os.path.realpath(e)) if p.strip("/")}
    own |= {re.sub(r"[^a-z0-9]", "-", p) for p in own}   # as Claude Code spells a project's folder in its own paths

    def names(v):
        return any(o in v.casefold() for o in own)
    out = {k: v for k, v in os.environ.items() if (k in KEPT_ENV or k.startswith("LC_")) and k != "PATH" and not names(v)}
    return dict(out, PATH=os.pathsep.join(p for p in os.environ.get("PATH", os.defpath).split(os.pathsep) if p.startswith("/") and not names(p)))


def run(name, day=None):
    c, reg, _sc, console = scope_doc.judge(name)
    key = scope_days.fence_key(reg, c.confidential_scopes(reg=reg))
    calls_in = Path(day_brief._root())   # before private() moves it: a neutral folder, the shared job's own
    calls_in.mkdir(parents=True, exist_ok=True)
    calls_env = neutral_env(name, c, reg)

    def moved():
        try:
            c2, reg2, _, there = scope_doc.judge(name)
        except scope_doc.Refused:
            return True
        return there != console or scope_days.fence_key(reg2, c2.confidential_scopes(reg=reg2)) != key

    def job(root):
        kept = day_brief._json(root / scope_days.KEPT_DAYS) or {}
        if kept.get("fence") != key or not isinstance(kept.get("days"), list):
            print("the week was kept under another fence: the next pass writes it")
            return 0
        known = routes(name, c, reg)
        return day_brief.summaries(root, kept["days"], key, moved, lambda: scope_days.hides(scope_days.ScopeFence(c, reg, name)),
                                   route=known.get, cwd=calls_in, env=calls_env, only=day)
    with scope_days.private(console):
        return day_brief.run(None, key, job=job)


def main(argv):
    if argv[:1] != ["run"] or len(argv) not in (2, 3):
        print(__doc__.strip().split("\n\n")[1], file=sys.stderr)
        return 2
    try:
        return run(*argv[1:])
    except scope_doc.Refused as e:
        print("scope_brief: refused — %s" % e, file=sys.stderr)
        return scope_doc.REFUSED


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
