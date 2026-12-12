"""main_push — may an agent's push move `main` on a plain git remote? (github-optional A2, 2026-10-24)

The owner's answer A2: on a repo without GitHub, `main` reaches its git remote through the pre-push
hook, which admits it per repo — not through GIT_PUSH_OK=1 in /finish, the recommendation it was
picked over. That widens what an agent can do, so the admission is as narrow as the answer allows
(docs/github-optional-2026-10-24.md, "A2's guard"). Every one of these must hold:

  * the forge is `git` as main's COMMITTED .claude/workflow.json says (`common.forge_read`'s source
    `workflow`): a branch cannot grant itself the push, and neither detection (any non-GitHub
    origin reads `git`) nor the registry admits it — the opt-in is the repo's own, on main;
  * the remote's main as it stands holds that opt-in too (the pushed line's remote sha; for the text
    check, the remote-tracking main): local main may already hold a branch's own commit adding it;
  * the remote's URL is not GitHub (an ssh alias resolved; one that cannot be told refuses): there
    the owner's login bypasses branch protection, and the guard stays exactly as it was;
  * what is pushed is local `main` itself onto `refs/heads/main`: no `claude/x:main`, no `HEAD:main`;
  * a fast-forward of a main the remote already has (`merge-base --is-ancestor`): never a deletion,
    never a rewrite, never the first `main` (that is the owner's);
  * wharf-runs' `check --verify` finds the whole check line passed for the pushed commit's tree
    (A3): the stand-in for the CI a GitHub merge waits for, here at the layer that decides, so a
    `git merge` on main by hand followed by a push is held to it as `pr merge` is.

Only `main` is named: a repo whose workflow.json renames its main gets no admission (narrow, and
which name is main would itself have to be read from main). Everything that cannot be read refuses.

  main_push.py <url>                  pre-push: the ref lines on stdin, cwd the repo pushing; exit 0
                                      with the one line `admit` on stdout admits (the hook admits on
                                      nothing less, so a judge that exits 0 without deciding, an empty
                                      or torn file, refuses); 3 refuses with one line on stderr; 4 refuses silently
                                      where the door does not apply (forge not `git` on main, or a
                                      GitHub URL), so such a repo's hook prints what it printed before;
                                      5 refuses with one line where the judge failed before it read
                                      the forge (the hook then prints its own words, never the door's)
  main_push.py --text <repo> <remote> checkpoint's command-text check: exit 0 when the forge and the
                                      remote's URL admit a main push at all (pre-push decides the rest)
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # cq: path-load core_path sits beside this file
import core_path  # noqa: E402

MAIN = "main"
ZERO_RE = re.compile(r"^0+$")
ADMIT = "admit"   # the one stdout line pre-push admits main on (prepush-judge-token)


def _git(repo, *args):
    try:
        return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None


def opted_in(repo, rev):
    """True when REV's committed .claude/workflow.json says `"forge": "git"`."""
    r = _git(repo, "show", f"{rev}:.claude/workflow.json")
    if r is None or r.returncode:
        return False
    try:
        return json.loads(r.stdout).get("forge") == "git"
    except (ValueError, AttributeError):
        return False


def tracking_main(repo, remote):
    """The remote-tracking ref of REMOTE's main (`refs/remotes/<remote>/main`) when REMOTE is a name and the
    ref exists, else None: a URL has no tracking ref, and then nothing says what the remote's main holds."""
    if not re.fullmatch(r"[\w.@-]+", remote or ""):
        return None
    ref = f"refs/remotes/{remote}/{MAIN}"
    r = _git(repo, "rev-parse", "-q", "--verify", ref)
    return ref if r is not None and not r.returncode and r.stdout.strip() else None


def door_applies(repo, url):
    """None when REPO's forge setting and URL let the A2 door be asked at all, else why not."""
    core_path.add()
    import common  # noqa: E402 — none found: the ImportError is the caller's refusal
    fg, src = common.forge_read(repo, MAIN)
    if src == "github-url":
        return "origin is GitHub, where main moves only through a pull request"
    if src == "unreadable":
        return "the forge could not be read"
    if (fg, src) != ("git", "workflow"):
        return (f"the forge reads `{fg}` ({src}); only `\"forge\": \"git\"` in main's committed "
                f".claude/workflow.json admits an agent's push of main")
    on = common._on_github(repo, url)
    if on is None:
        return f"could not tell whether {url} is GitHub"
    if on:
        return f"{url} is GitHub, where main moves only through a pull request"
    return None


def door_ready(repo):
    """None when REPO's pre-push carries the A2 door, is one git will run, and can find its judge as it
    looks for it ($REGATTA_HOME, else the config dir's `home` file), else why not: without it nothing
    holds the fast-forward and A3 at the push, and `pr merge` would move local main for a push that is
    then refused (the 2026-11-24 landing review)."""
    r = _git(repo, "rev-parse", "--path-format=absolute", "--git-path", "hooks/pre-push")
    hook = Path(r.stdout.strip()) if r is not None and not r.returncode and r.stdout.strip() else None
    try:
        carries = bool(hook) and "main_push.py" in hook.read_text(errors="replace") and os.access(hook, os.X_OK)
    except OSError:
        carries = False
    if not carries:
        return "the repo's pre-push does not carry the A2 door (`repos --hooks` installs it)"
    home = os.environ.get("REGATTA_HOME", "")
    if not home:
        cfg = Path(os.environ.get("REGATTA_CONFIG") or Path.home() / ".config" / "regatta")
        try:
            home = (cfg / "home").read_text().splitlines()[0].strip()
        except (OSError, IndexError):
            home = ""
    if not home or not (Path(home) / "modules" / "wharf" / "lib" / "main_push.py").is_file():
        return "the pre-push cannot find its judge ($REGATTA_HOME, or the config dir's `home` file)"
    return None


def forge_gate(repo, url, rev):
    """None when REPO's forge setting and URL admit an agent's push of main at all, else why not. REV is the
    remote's main as it stands (pre-push's remote sha, else the remote-tracking main): it must hold the opt-in
    too, so a branch whose own commit adds `"forge": "git"` cannot open the door for itself once it is merged
    into local main (the 2026-11-24 landing review)."""
    why = door_applies(repo, url)
    if why:
        return why
    if not rev or not opted_in(repo, rev):
        return (f"the remote's {MAIN} ({(rev or 'unknown')[:40]}) does not hold `\"forge\": \"git\"`: the opt-in "
                f"reaches the remote by the owner's push before an agent's push of main is admitted")
    return None


def remote_url(repo, remote):
    """The URL a push to REMOTE (a name or a URL) goes to, or None."""
    r = _git(repo, "remote", "get-url", "--push", remote)
    if r is not None and not r.returncode and r.stdout.strip():
        return r.stdout.strip().splitlines()[0]
    return remote if ("/" in remote or ":" in remote) else None


def judge(repo, url, lines):
    """None when every ref line (local ref, local sha, remote ref, remote sha) may be pushed, else why not."""
    if not lines:
        return "no ref to judge"
    for _, _, _, remote_sha in lines:
        here = None if ZERO_RE.match(remote_sha) else _git(repo, "cat-file", "-e", f"{remote_sha}^{{commit}}")
        if not ZERO_RE.match(remote_sha) and (here is None or here.returncode):
            return f"the remote's {MAIN} {remote_sha[:12]} is not here: not a fast-forward of it (fetch, and rebase onto it)"
        why = forge_gate(repo, url, None if ZERO_RE.match(remote_sha) else remote_sha)
        if why:
            return why
    r = _git(repo, "rev-parse", "-q", "--verify", f"refs/heads/{MAIN}")
    tip = r.stdout.strip() if r is not None and not r.returncode else ""
    for local_ref, local_sha, remote_ref, remote_sha in lines:
        if remote_ref != f"refs/heads/{MAIN}":
            return f"{remote_ref} is not main"
        if ZERO_RE.match(local_sha):
            return "a deletion of main"
        if local_ref != f"refs/heads/{MAIN}" or not tip or local_sha != tip:
            return f"only local {MAIN} itself is pushed onto main (got {local_ref})"
        if ZERO_RE.match(remote_sha):
            return f"the remote has no {MAIN} yet: the owner creates it"
        r = _git(repo, "merge-base", "--is-ancestor", remote_sha, local_sha)
        if r is None or r.returncode:
            return f"not a fast-forward of the remote's {MAIN} {remote_sha[:12]} (fetch, and rebase onto it)"
        core_path.add()
        import common  # noqa: E402
        check = common.tool("check")
        if not check:
            return "wharf-runs' check is not installed, so the whole line's pass (A3) cannot be read"
        try:
            v = subprocess.run([str(check), str(repo), "--verify", "--commit", local_sha, "--base", remote_sha],
                               capture_output=True, text=True, timeout=120)
        except (OSError, subprocess.SubprocessError) as e:
            return f"check --verify did not answer ({type(e).__name__})"
        if v.returncode:
            last = (v.stdout.strip().splitlines() or v.stderr.strip().splitlines() or ["no answer"])[-1]
            return f"no full check pass for {local_sha[:12]}'s tree: {last}"
    return None


def main(argv):
    door = len(argv) == 3   # --text: checkpoint's, which reads only the line; pre-push reads 3 as "the door's repo"
    try:
        if len(argv) == 3 and argv[0] == "--text":
            url = remote_url(argv[1], argv[2])
            why = forge_gate(argv[1], url, tracking_main(argv[1], argv[2])) if url else f"no URL for the remote {argv[2]}"
        elif len(argv) == 1:
            lines = [tuple(l.split()) for l in sys.stdin.read().splitlines() if l.strip()]
            if any(len(l) != 4 for l in lines):
                why = "a ref line that is not four fields"
            elif door_applies(".", argv[0]):
                return 4   # not this door's repo: the hook refuses and prints what it always printed
            else:
                door = True
                why = judge(".", argv[0], lines)
        else:
            print(__doc__.strip().split("\n\n")[-1], file=sys.stderr)
            return 2
    except Exception as e:  # noqa: BLE001  # cq: broad-except anything unread refuses
        why = f"the judge failed ({type(e).__name__}: {e})"
    if why:
        print(f"main push refused: {why}", file=sys.stderr)
        # 5: refused before the forge was read (a crash in door_applies), so whose repo this is was never known:
        # pre-push prints its GitHub words, never the door's (github-optional S4)
        return 3 if door else 5
    if len(argv) == 1:
        print(ADMIT)   # pre-push's positive word: its exit 0 alone admits nothing
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
