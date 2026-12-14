#!/usr/bin/env python3
"""vendoruser.py — the one account maker for a vendor CLI's own macOS user (one-sandbox S7: council-arm-user and
builder-user each made a group, a user, deny entries and the same sudoers rule; both call this now). Run as root by
those two tools, never on its own; each step prints `ok` when it already holds, `made` when it did it and `FAIL` when
it did not, in the callers' format, and the process exits 1 when any step failed, 3 when a step refused to go on
(an account the caller did not make, a read whose tool did not answer, or a crash: the caller then writes nothing
more), 2 on a usage error.

    vendoruser.py account NAME --full TEXT [--hidden] [--own] [--check]
        a group NAME (an existing one taken only where --own finds its full name and a gid past the system's), a
        user NAME with that group as its primary one, made by sysadminctl with a random password never printed;
        --hidden hides it from the login window; it says whether the user reads as a member of staff
    vendoruser.py deny NAME --homes DIR [--check]
        on every other user's home in DIR, a deny entry for NAME (list, search and reads), then proves NAME cannot list it
    vendoruser.py sudoers NAME --runner USER --dir DIR [--check]
        DIR/council-arm-NAME: USER may run commands as NAME with no password and nothing else, checked with
        `visudo -c` before it is put in place, never edited in place, set 0440 root:wheel before that check, as the
        shell tools set it; then proves USER reaches NAME through sudo -n

--check reports and changes nothing. Every OS tool is found on PATH, as the callers' suites put stand-ins first
there (tests/test_council_arm_user.sh, wharf-runs' tests/test_builder_host.sh). Python 3.9, stdlib only.
"""
import os
import secrets
import string
import subprocess
import sys
import tempfile

ACL = "deny list,search,readattr,readextattr,readsecurity"
# one OS tool's bound: sysadminctl's -addUser takes seconds; a tool past this failed its step. VENDORUSER_TIMEOUT_S is
# the suites' seam (sudo resets the environment, so a real run under it keeps 300)
_T = os.environ.get("VENDORUSER_TIMEOUT_S", "")
TIMEOUT_S = int(_T) if _T.isdigit() and 0 < int(_T) <= 300 else 300
SKIP_HOMES = ("Shared", "Guest")


class Steps:
    def __init__(self):
        self.failed = False

    def say(self, word, text):
        print("%-6s %s" % (word, text), flush=True)
        if word == "FAIL":
            self.failed = True


def run(argv, show_errors=False):
    """ARGV from /, its output kept: (exit code, stdout). A missing tool answers 127, as a shell's "not found" did; one
    past TIMEOUT_S answers None, no answer at all, which a proof never reads as a verdict. SHOW_ERRORS lets the tool's
    stderr through, as the shell tools did for each write step; a read's stays quiet, as their 2>/dev/null kept it."""
    try:
        r = subprocess.run(argv, cwd="/", stdout=subprocess.PIPE, stderr=None if show_errors else subprocess.DEVNULL,
                           text=True, errors="replace", stdin=subprocess.DEVNULL, timeout=TIMEOUT_S)
    except subprocess.TimeoutExpired:
        return None, ""
    except OSError:
        return 127, ""
    return r.returncode, r.stdout


def ok(argv, show_errors=False):
    return run(argv, show_errors)[0] == 0


class NoAnswer(Exception):
    """A read whose tool did not answer in TIMEOUT_S: never read as "absent" (a home skipped, a guard passed), so the
    verb stops, FAIL and exit 3, and its caller writes nothing more."""


def exists(name):
    rc = run(["id", name])[0]
    if rc is None:
        raise NoAnswer("`id %s` did not answer in %d s" % (name, TIMEOUT_S))
    return rc == 0


def ds_value(path, key):
    """One attribute dscl prints, whether on the line after `Key:` (a value with spaces) or on the same line."""
    rc, out = run(["dscl", ".", "-read", path, key])
    if rc is None:
        raise NoAnswer("`dscl . -read %s %s` did not answer in %d s" % (path, key, TIMEOUT_S))
    if rc:
        return None
    # as the shell tools read it: the lines joined and the leading space gone; a full name keeps its trailing and inner
    # space, so an account the caller made must match it exactly (the shell's `sed 's/^[[:space:]]*//'`)
    text = (out.split(":", 1)[1] if ":" in out else "").replace("\n", "")
    return (text.lstrip() if key == "RealName" else text.strip()) or None


def account(name, full, hidden, own, check):
    st = Steps()
    gpath, upath = "/Groups/" + name, "/Users/" + name
    if ds_value(gpath, "PrimaryGroupID") is not None:
        if own:
            gid = ds_value(gpath, "PrimaryGroupID") or ""
            if ds_value(gpath, "RealName") != full or not (gid.isdigit() and int(gid) >= 501):
                st.say("FAIL", "a group %s already exists that this script did not make (gid %s): never the arm's "
                       "(pick another NAME)" % (name, gid or "?"))
                return 3
        st.say("ok", "group " + name)
    elif check:
        st.say("FAIL", "group %s missing" % name)
    elif ok(["dseditgroup", "-o", "create", "-r", full, name], True):
        st.say("made", "group " + name)
    else:
        st.say("FAIL", "group " + name)
    gid = ds_value(gpath, "PrimaryGroupID")

    if exists(name):
        st.say("ok", "user " + name)
    elif check:
        st.say("FAIL", "user %s missing" % name)
    else:
        alphabet = string.ascii_letters + string.digits
        pw = "".join(secrets.choice(alphabet) for _ in range(32))
        made = ok(["sysadminctl", "-addUser", name, "-fullName", full, "-password", pw])
        del pw
        st.say("made", "user %s (random password, unprinted)" % name) if made else st.say("FAIL", "user " + name)
    if not exists(name):
        return 1 if st.failed else 0
    if hidden:
        if ds_value(upath, "IsHidden") == "1":
            st.say("ok", "hidden")
        elif check:
            st.say("FAIL", "not hidden from the login window")
        elif ok(["dscl", ".", "-create", upath, "IsHidden", "1"], True):
            st.say("made", "hidden")
        else:
            st.say("FAIL", "hidden")
    if gid:
        cur = ds_value(upath, "PrimaryGroupID")
        if cur == gid:
            st.say("ok", "primary group " + gid)
        elif check:
            st.say("FAIL", "primary group %s, not %s" % (cur or "", gid))
        elif ok(["dscl", ".", "-create", upath, "PrimaryGroupID", gid], True) and ok(["dsmemberutil", "flushcache"], True):
            st.say("made", "primary group " + gid)
        else:
            st.say("FAIL", "primary group " + gid)
    if "not a member" in run(["dsmemberutil", "checkmembership", "-U", name, "-G", "staff"])[1]:
        st.say("ok", "out of staff")
    else:
        st.say("warn", "%s reads as a member of staff (the deny entries below are the wall)" % name)
    return 1 if st.failed else 0


def other_homes(homes, name):
    """Each home in HOMES of another user this Mac knows, in name order."""
    try:
        entries = sorted(os.listdir(homes))
    except OSError:
        return []
    return [os.path.join(homes, u) for u in entries
            if not u.startswith(".") and u not in SKIP_HOMES + (name,)
            and os.path.isdir(os.path.join(homes, u)) and exists(u)]


def deny(name, homes, check):
    st = Steps()
    entry = "user:%s %s" % (name, ACL)
    for h in other_homes(homes, name):
        if ("user:%s deny list,search" % name) in run(["ls", "-led", h])[1]:
            st.say("ok", "deny entry on " + h)
        elif check:
            st.say("FAIL", "no deny entry on " + h)
        elif ok(["chmod", "+a", entry, h], True):
            st.say("made", "deny entry on " + h)
        else:
            st.say("FAIL", "deny entry on " + h)
    if exists(name):
        for h in other_homes(homes, name):
            listed = run(["sudo", "-u", name, "/bin/ls", h])[0]
            if listed is None:
                st.say("FAIL", "could not tell whether %s can list %s: sudo did not answer in %d s" % (name, h, TIMEOUT_S))
            elif listed == 0:
                st.say("FAIL", "%s can list %s" % (name, h))
            else:
                st.say("ok", "%s cannot list %s" % (name, h))
    return 1 if st.failed else 0


def sudoers(name, runner, folder, check):
    st = Steps()
    rule = os.path.join(folder, "council-arm-" + name)
    want = "%s ALL=(%s) NOPASSWD: ALL" % (runner, name)
    if not exists(runner):
        st.say("FAIL", "no user %s on this Mac (--runner)" % runner)
        return 1
    if os.path.islink(rule) or (os.path.lexists(rule) and not os.path.isfile(rule)):
        st.say("FAIL", "%s is a link or no plain file: not touched" % rule)
    elif os.path.isfile(rule) and _read(rule) == want:
        st.say("ok", "sudoers rule " + rule)
    elif check:
        st.say("FAIL", "no sudoers rule %s (or another one)" % rule)
    else:
        try:
            fd, tmp = tempfile.mkstemp(prefix=".council-arm-", dir=folder)
        except OSError:
            st.say("FAIL", "a temp file in " + folder)
            tmp = None
        if tmp:
            try:
                with os.fdopen(fd, "w") as f:
                    f.write(want + "\n")
                put = (ok(["chmod", "0440", tmp], True) and ok(["chown", "root:wheel", tmp], True)
                       and ok(["visudo", "-cf", tmp]))
                if put:
                    os.replace(tmp, rule)
            except OSError as e:
                print("vendoruser.py: %s: %s" % (rule, e), file=sys.stderr)
                put = False
            if put:
                st.say("made", "sudoers rule %s: %s as %s, no password" % (rule, runner, name))
            else:
                try:
                    os.unlink(tmp)
                except OSError as e:
                    print("vendoruser.py: the temp file %s is left: %s" % (tmp, e), file=sys.stderr)
                st.say("FAIL", "sudoers rule %s (visudo -c refused it, or it could not be put in place)" % rule)
    if exists(name) and os.path.isfile(rule) and not os.path.islink(rule):
        if ok(["sudo", "-u", runner, "sudo", "-n", "-u", name, "/usr/bin/true"]):
            st.say("ok", "%s runs as %s with no password" % (runner, name))
        else:
            st.say("FAIL", "%s cannot run as %s with sudo -n" % (runner, name))
    return 1 if st.failed else 0


def _read(path):
    try:
        with open(path) as f:
            return f.read().rstrip("\n")
    except OSError:
        return None


def main(argv):
    if len(argv) < 2 or argv[0] not in ("account", "deny", "sudoers"):
        print("usage: vendoruser.py account|deny|sudoers NAME [options] (its header)", file=sys.stderr)
        return 2
    verb, name, rest = argv[0], argv[1], argv[2:]
    opts, flags = {}, set()
    i = 0
    while i < len(rest):
        a = rest[i]
        if a in ("--full", "--homes", "--runner", "--dir"):
            if i + 1 >= len(rest):
                print("vendoruser.py: %s takes a value" % a, file=sys.stderr)
                return 2
            opts[a] = rest[i + 1]
            i += 2
        elif a in ("--hidden", "--own", "--check"):
            flags.add(a)
            i += 1
        else:
            print("vendoruser.py: unknown argument %s" % a, file=sys.stderr)
            return 2
    try:
        return verb_of(verb, name, opts, flags)
    except Exception as e:   # cq: broad-except any crash stops the caller before it writes for an unvetted account
        why = str(e) if isinstance(e, NoAnswer) else "%s: %s" % (type(e).__name__, e)
        print("FAIL   %s %s stopped: %s" % (verb, name, why), flush=True)
        return 3


def verb_of(verb, name, opts, flags):
    check = "--check" in flags
    if verb == "account" and "--full" in opts:
        return account(name, opts["--full"], "--hidden" in flags, "--own" in flags, check)
    if verb == "deny" and "--homes" in opts:
        return deny(name, opts["--homes"], check)
    if verb == "sudoers" and "--runner" in opts and "--dir" in opts:
        return sudoers(name, opts["--runner"], opts["--dir"], check)
    print("vendoruser.py: %s needs its options (the header)" % verb, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
