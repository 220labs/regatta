"""Headless Chrome for a sandboxed vendor turn, run outside its seatbelt (builder-render-env, 2026-11-07).

agy builds with `--sandbox` always, and headless Chrome will not start inside that seatbelt (its own sandbox
cannot issue extensions to its helpers, and its profile paths fall outside the write roots: two Argon render
steps stopped on it). The sandbox stays on. Instead the launcher runs a broker beside each builder turn: the turn's
`KEEL_CHROME` and `CHROME` name `chrome-relay`, which writes the Chrome call as a request into a folder the turn may
write (in the turn's own temp folder, its TMPDIR, which no other turn is handed: never the git dir, whose `--add-dir`
is the clone's whole common dir, so a sibling turn could drive the broker), and the broker, a thread of
the launcher as the same builder user, runs the real Chrome and answers.

What the broker runs is narrower than what the turn asked for:
  - flags from PLAIN and VALUED alone, `--headless` among them, and `--use-mock-keychain`, which every call gets
    anyway; any other flag refuses the whole call (`--renderer-cmd-prefix` would run any command);
  - one page, a `file://` URL or a path, that resolves under the roots (the worktree, the turn's own temp folder,
    which agybuild makes and hands the turn as TMPDIR: never the launcher's whole temp folder, where its agy home is);
  - `--screenshot` and `--print-to-pdf` written by Chrome into a folder of the broker's own, outside every root and
    outside anything the turn writes (the launcher's cache folder), then read only as a plain file and copied to the
    asked path by a walk from the root's descriptor that follows no link (a link swapped in mid-walk fails it);
  - always a fresh profile of the broker's own, in place of any `--user-data-dir` asked for, whose downloads land in
    the call's own folder: without one, a page's scripted download reached the builder's Downloads folder (2026-11-08);
  - the network off: every request through a dead proxy, loopback included, and no name resolves. A council arm's relay
    alone is handed ports (the arm's own, fence.claim_ports): its page may be `http://127.0.0.1:<one of them>/…`, Chrome
    goes straight to those, and the file wall's profile lets it connect to them and nowhere else on the machine;
  - on a Mac, a file wall around Chrome and its helpers (`sandbox-exec`, D2-A of the 2026-11-08 fix round): no data
    read under the builder's home or the launcher's temp folder, where the run's agy box keeps its sign-in token, but
    in the roots and the call's own folder. A worktree page read that token by XHR (`--allow-file-access-from-files`)
    and by an `<iframe>` (a `--screenshot`, without the flag) before it. Chrome's own sandbox cannot start inside
    another (rc 133), so the broker passes `--no-sandbox` under the wall: the renderer sandbox is traded for the file
    wall, the road a page actually takes; a renderer exploit would run as the builder, inside the read wall only
    (writes and the network are the builder's: the wall denies reads). Off a
    Mac there is no wall (a Linux builder's reads stay the builder user's, its box's sign-in token included: whether
    agy's own Linux sandbox already lets a turn read them is not known, docs/agy-linux-2026-11-07.md), and on Linux
    Chrome's own sandbox is off too (Ubuntu's AppArmor refuses it a user namespace, rc 133); a node's relay runs once
    node-up has installed the shell (node-chrome, 2026-11-10) and the owner has written `wharf-runs/linux-relay`
    (`on`, which builder-host make copies to the builder) after TODO.md [node-relay-wall]'s probe: until then broker_chrome() is None there and agy turns get no
    relay (relay_allowed). A Mac without `sandbox-exec` renders nothing.
The Chrome it runs is chrome-headless-shell where one is installed (builder-headless-shell, 2026-11-09): full Google
Chrome died as a builder login on a Mac with no display and a locked console (EXC_BAD_ACCESS in `-[NSWindow _close]`,
every flag tried), and its Crashpad reads its default profile under the builder's home, inside the wall's deny; the shell
draws no window and wrote every probe's PNG as a builder, walled or not. `builder-host make` (a Mac) and node-up (a yard
node) install the pinned build below into SHELLS through chromeshell.py, root's and read only; `chrome()` takes it before
full Chrome, which stays the pick where no shell is; on a Mac walled() then refuses it (it aborts under the wall).
A render ends when Chrome exits, when its output is complete (`</html>` for an HTML --dump-dom; a dump whose root is
no `<html>`, an SVG's or an XML page's, or one past what is relayed, once it stopped growing; a written file that stopped
growing: headless Chrome may write its page and never exit, keel.sh's chrome_dom, and with the broker's own profile it
does not exit on a Mac), at the timeout (what it wrote is
kept), when its caller is gone (the client's heartbeat stopped: a caller's own timeout kills it with SIGKILL), or when
the turn ends (nothing more is copied). No model, no network, stdlib only: the client runs inside the seatbelt.
Reads past the wall stay open: what a page loads (`file://` subresources, and with `--allow-file-access-from-files`
its scripts' fetches) outside the builder's home and the launcher's temp folder (system folders, another user's files
the builder may read) Chrome reads as the builder user, and the top-level page's check runs before Chrome opens it.

The folder's files: `<16 hex>.req` (the client's JSON: argv, cwd), `<id>.beat` (touched by the waiting client),
`<id>.res` (the broker's JSON: rc, stdout, stderr), `broker.alive` (touched every BEAT s while the broker lives). Every
broker file op goes through the folder's descriptor, opened once, so a folder renamed or replaced by a link is not
followed; a file it reads must be a plain one (a FIFO would block it).
"""
import argparse
import contextlib
import json
import os
import platform
import re
import secrets
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
from pathlib import Path
from urllib.parse import unquote, urlparse, urlsplit

HERE = Path(__file__).resolve().parent
CLIENT = HERE / "chrome-relay"
BEAT = 2              # s between the broker's heartbeats
STALE = 15            # s: a broker heartbeat older than this is a broker gone (the client's rule)
CLIENT_STALE = 5      # s: a client heartbeat older than this is a caller gone (the client touches it every second)
SETTLE = 1.0          # s an output must stop growing before it reads as complete
REQ_MAX = 64 * 1024   # bytes: a request larger is refused unread
OUT_MAX = 16 << 20    # bytes of stdout relayed (a --dump-dom page)
WORKERS = 3           # renders at once (crew-report renders in a pool)
ID_RE = re.compile(r"[0-9a-f]{16}")
MAC_CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
# chrome-headless-shell from Chrome for Testing, pinned: chromeshell.py's install (run by `builder-host make` on a Mac and
# by node-up on a yard node) downloads SHELL_URL, refuses any zip whose sha256 is not SHELL_SHA256's and unpacks it to
# SHELLS/<version>/chrome-headless-shell-<platform>/, root's and 0755, so no builder (nor a turn running as one) can swap
# the binary its broker runs. Outside every home: the wall denies data reads under the builder's, and a shell kept there
# could not load its own files. On a Mac that is the shared folder; on Linux /opt, root's own (node-chrome, 2026-11-10:
# no yard node had a headless Chrome, so a node's render pass held). A bump moves all three together (the stable
# channel's last-known-good-versions-with-downloads.json names the version and every URL); the hashes are the zips'
# own, read when pinned: the Macs' on 2026-11-09, linux64's and linux-arm64's on 2026-11-10, each zip streamed through
# sha256 and its md5 matched to the x-goog-hash Google's storage serves it with.
MAC_SHELLS = "/Users/Shared/regatta-chrome"
LINUX_SHELLS = "/opt/regatta-chrome"
SHELLS = LINUX_SHELLS if sys.platform.startswith("linux") else MAC_SHELLS
SHELL_VERSION = "157.0.8103.38"
SHELL_URL = "https://storage.googleapis.com/chrome-for-testing-public/{version}/{platform}/chrome-headless-shell-{platform}.zip"
SHELL_SHA256 = {"mac-arm64": "e6a6b13551aa12f951d0891d79282606b13742837c8fa0505e1272bae116ce82",
                "mac-x64": "79821745d0a72d2ba752d981284ed0a9e6fa320dad133596941a17dba6186de3",
                "linux64": "deafffa74660b34853a4119c361fd427ac8c9fcb62db51ddb8a797cd83a4ba2d",
                "linux-arm64": "b9b910a57b2a15eb3e55000a2339f93a973934a413ebfc6e585a50ec6c42fd6c"}
SHELL_NAME = "chrome-headless-shell"
VERSION_RE = re.compile(r"\d{1,4}(\.\d{1,6}){3}")
SANDBOX_EXEC = "/usr/bin/sandbox-exec"
NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
DIRECTORY = getattr(os, "O_DIRECTORY", 0)
NONBLOCK = getattr(os, "O_NONBLOCK", 0)

# a flag alone, or a flag whose value matches its pattern; the written-path flags are handled apart
PLAIN = {"--headless", "--disable-gpu", "--no-first-run", "--hide-scrollbars", "--allow-file-access-from-files",
         "--dump-dom", "--no-default-browser-check", "--disable-extensions", "--mute-audio", "--force-dark-mode",
         "--force-prefers-reduced-motion", "--run-all-compositor-stages-before-draw", "--no-pdf-header-footer",
         "--disable-dev-shm-usage", "--no-session-persistence", "--disable-software-rasterizer"}
VALUED = {"--headless": r"new|old|true", "--window-size": r"\d{1,5},\d{1,5}",
          "--force-device-scale-factor": r"\d{1,2}(\.\d{1,3})?", "--virtual-time-budget": r"\d{1,7}",
          "--timeout": r"\d{1,7}", "--default-background-color": r"[0-9a-fA-F]{6}([0-9a-fA-F]{2})?",
          "--lang": r"[A-Za-z]{2,3}([-_][A-Za-z0-9]{2,8})?",
          "--blink-settings": r"[A-Za-z]+=[A-Za-z0-9]+(,[A-Za-z]+=[A-Za-z0-9]+)*"}
WRITTEN = {"--screenshot": "screenshot.png", "--print-to-pdf": "output.pdf"}
# appended to every call: the turn has no network, and its renders get none either
NO_NET = ["--proxy-server=http://127.0.0.1:9", "--proxy-bypass-list=<-loopback>",
          "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
          "--force-webrtc-ip-handling-policy=disable_non_proxied_udp", "--disable-background-networking",
          "--disable-component-update", "--disable-sync", "--no-pings"]
# appended to every call too: a Mac Chrome under a HOME with no login keychain (a builder, a moved HOME) raises
# "Keychain Not Found" on the owner's screen when it first stores its cookie key; the mock keychain never asks (2026-11-21)
NO_KEYCHAIN = ["--use-mock-keychain"]


class Refused(ValueError):
    pass


def env_number(name, default):
    """A positive number from NAME, else DEFAULT (a typo never stops a turn)."""
    try:
        v = float(os.environ.get(name) or default)
        return v if v > 0 else default
    except ValueError:
        return default


def _is_relay_client(path: str) -> bool:
    """True if PATH is chrome-relay or a staged/copied relay wrapper (never run as a real Chrome)."""
    try:
        if os.path.realpath(path) == os.path.realpath(CLIENT):
            return True
    except OSError:
        return False
    try:
        if not os.path.isfile(path):
            return False
        with open(path, "rb") as f:
            head = f.read(1024)
    except OSError:
        return False
    return b"REGATTA_CHROME_RELAY" in head or (b"chrome-relay" in head and b"REGATTA_RENDER_DIR" in head)


def chrome(env=None, drop=()):
    """The real Chrome the broker runs: REGATTA_RENDER_CHROME, else KEEL_CHROME (never the relay itself), else an
    installed chrome-headless-shell (shell()), else Google Chrome on a Mac, else chromium / google-chrome on PATH, else
    None (then no broker: the suites skip their renders)."""
    src = os.environ if env is None else env
    drop_set = set(drop)
    for k in ("REGATTA_RENDER_CHROME", "KEEL_CHROME"):
        if k in drop_set:
            continue
        p = src.get(k)
        if p:
            if _is_relay_client(p):
                continue
            return p if os.access(p, os.X_OK) and os.path.isfile(p) else None
    s = shell()
    if s:
        return s
    if os.access(MAC_CHROME, os.X_OK):
        return MAC_CHROME
    for n in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
        p = shutil.which(n)
        if p:
            return p
    return None


LINUX_RELAY_KEY = "wharf-runs/linux-relay"


def _add_core():
    """Put the core's hooks/ folder on sys.path via core_path when installed."""
    import sys as _sys
    if (HERE.parent / "lib" / "core_path.py").is_file():
        lib = str(HERE.parent / "lib")
        if lib not in _sys.path:
            _sys.path.insert(0, lib)   # cq: path-load prepend wharf-runs lib core_path
        import core_path
        core_path.add()


def relay_allowed(first=None, system=None):
    """Whether a builder turn's broker may run Chrome here: always off Linux (a Mac walls its reads), and on Linux only
    where LINUX_RELAY_KEY's first line says `on`. A Linux relay has no file wall, so a page could read what the builder
    reads, its agy box's sign-in token included; the owner writes the key once TODO.md [node-relay-wall]'s probe shows
    agy's own Linux sandbox already lets a turn read the same (node-chrome's landing review: node-up installs the
    shell on every up, and nodes carry agy today); builder-host make copies it from the owner's config to the
    builder's, and check fails a builder copy the owner's lacks. FIRST: the key's first line as the caller read it
    (builder-host reads the builder's config dir); else common's read of this process's config; a reader that fails is no key.
    keel's own renders, the node user's, never ask this: they run no broker."""
    if not (system or sys.platform).startswith("linux"):
        return True
    if first is None:
        try:
            _add_core()
            import common
            first = (common.config_lines(LINUX_RELAY_KEY) or [""])[0] or ""
        except Exception:   # noqa: BLE001 - a reader that cannot be used is no key: no relay
            first = ""
    return first.strip() == "on"


def broker_chrome(env=None, drop=(), cli=None):
    """The Chrome a builder turn's broker runs: chrome() where relay_allowed(), else None (no broker, no relay).
    CLI `codex` gets none off a Mac whatever LINUX_RELAY_KEY says: that key's probe judged agy's Linux sandbox, while
    Codex's own fence denies the builder's home, which an unwalled Linux Chrome would read (S5's landing review)."""
    if cli == "codex" and not sys.platform.startswith("darwin"):
        return None
    if not relay_allowed():
        return None
    return chrome(env=env, drop=drop) if (env is not None or drop) else chrome()


def _unattended():
    return any(os.environ.get(k) for k in ("REGATTA_UNATTENDED", "CLAUDE_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED"))


def arm_chrome():
    """The Chrome an arm's broker runs: the pinned headless shell only on macOS (never full Chrome, never PATH,
    never KEEL_CHROME); REGATTA_RENDER_CHROME only for an attended caller (suites)."""
    if sys.platform != "darwin":
        return None
    if not _unattended():
        p = os.environ.get("REGATTA_RENDER_CHROME")
        if p:
            if not _is_relay_client(p) and os.access(p, os.X_OK) and os.path.isfile(p):
                return p
            return None
    return shell()


def shell_platform(machine=None, system=None):
    """Chrome for Testing's name for this machine's build (`mac-arm64`, `mac-x64`, `linux64`, `linux-arm64`), else
    None: SYSTEM is sys.platform's word (`darwin`, `linux`), MACHINE platform.machine()'s."""
    m = (machine or platform.machine()).lower()
    s = system or sys.platform
    arm, x86 = m in ("arm64", "aarch64"), m in ("x86_64", "amd64")
    if s == "darwin":
        return "mac-arm64" if arm else "mac-x64" if x86 else None
    if s.startswith("linux"):
        return "linux-arm64" if arm else "linux64" if x86 else None
    return None


def shells_root():
    """Where installed shells live: REGATTA_RENDER_SHELLS (the suites, builder-host's own SHARED), else SHELLS."""
    return os.environ.get("REGATTA_RENDER_SHELLS") or SHELLS


def shell_path(version=SHELL_VERSION, root=None, plat=None):
    """Where VERSION's shell binary sits under ROOT, installed or not (None: no build for this machine)."""
    plat = plat or shell_platform()
    return os.path.join(root or shells_root(), version, "%s-%s" % (SHELL_NAME, plat), SHELL_NAME) if plat else None


def own_ok(root):
    """Whether a shell under ROOT may be this user's own rather than root's: never under SHELLS (nor either platform's
    own root), the shared folder in a 1777 parent on a Mac, where a builder (or a turn running as one) could make the
    tree before root's make does and have its own broker run it (the build review, 2026-11-09); /opt on Linux, which
    only root writes, held to the same rule; yes under any other root named (the suites)."""
    real = os.path.realpath(root)
    return all(real != os.path.realpath(r) for r in (SHELLS, MAC_SHELLS, LINUX_SHELLS))


def trusted(path, own=True):
    """True when PATH is no link, is root's (or, with OWN, this user's), and no group or other may write it: what the
    broker runs, and the folders above it, must not be a file another login could swap."""
    try:
        st = os.lstat(path)
    except OSError:
        return False
    return not stat.S_ISLNK(st.st_mode) and st.st_uid in ((0, os.getuid()) if own else (0,)) \
        and not st.st_mode & 0o022


def shell(root=None):
    """The chrome-headless-shell the broker runs: the pinned version under ROOT (shells_root()), else the newest other
    installed one (a pin bumped before its host's remake), each only where it, its folders and ROOT are trusted()
    (root's alone under SHELLS: own_ok()); else None."""
    root = root or shells_root()
    plat, own = shell_platform(), own_ok(root)
    if not plat or not trusted(root, own):
        return None
    try:
        names = [n for n in os.listdir(root) if VERSION_RE.fullmatch(n)]
    except OSError:
        return None
    for v in sorted(names, key=lambda v: (v != SHELL_VERSION, [-int(x) for x in v.split(".")])):
        p = shell_path(v, root, plat)
        if all(trusted(x, own) for x in (os.path.dirname(os.path.dirname(p)), os.path.dirname(p), p)) \
                and os.path.isfile(p) and os.access(p, os.X_OK):
            return p
    return None


def private_root():
    """Where the broker's own folders go: REGATTA_RENDER_PRIVATE, else the launcher's cache folder (its real home's,
    which a vendor turn, run with a scratch HOME and a seatbelt, does not write), made 0700."""
    p = os.environ.get("REGATTA_RENDER_PRIVATE") or os.path.join(
        os.path.expanduser("~"), "Library/Caches" if sys.platform == "darwin" else ".cache", "regatta-render")
    os.makedirs(p, mode=0o700, exist_ok=True)
    return os.path.realpath(p)


def _root_of(path, roots):
    """(root, the parts below it) for a real PATH under one of ROOTS, else None."""
    for r in roots:
        if path == r:
            return r, []
        if path.startswith(r.rstrip(os.sep) + os.sep):
            return r, path[len(r.rstrip(os.sep)) + 1:].split(os.sep)
    return None


def _fold(path):
    """PATH as a filesystem blind to case and Unicode form sees it: the Macs' APFS opens `REGATTA-RENDER.X` and
    a decomposed `é` as the folder spelled `regatta-render.x` and `é`, and realpath() keeps the caller's spelling."""
    return unicodedata.normalize("NFC", unicodedata.normalize("NFC", path).casefold())


def _hidden(path, hidden):
    """True for a real PATH at or under one of HIDDEN: the broker's own request folder, inside a root (the turn's
    temp folder) yet never a page to read or a place to write (a call could forge another call's answer). Compared
    folded on every platform, as `_dest` compares `.git`: on a Mac an upper-case spelling of the folder passed and
    `_copy_out` wrote into it (builder-render-env's build review); on a case-sensitive disk the fold only refuses a
    sibling spelled like the broker's own folder (its name carries mkdtemp's random part). A name, not an identity: a
    folder the turn renames is not caught, as before the fold."""
    p = _fold(path)
    return any(p == f or p.startswith(f.rstrip(os.sep) + os.sep) for f in (_fold(h) for h in hidden))


def no_net(ports=()):
    """NO_NET, with PORTS (an arm's own) past the dead proxy: by address and by name, as a page may load either."""
    if not ports:
        return NO_NET
    direct = ";".join("%s:%d" % (h, p) for p in ports for h in ("127.0.0.1", "localhost"))
    return [f + ";" + direct if f.startswith("--proxy-bypass-list=")
            else f + ", EXCLUDE localhost" if f.startswith("--host-resolver-rules=") else f for f in NO_NET]


def _own_page(arg, ports):
    """ARG as a page of the arm's own server, built from its parts: http on loopback at one of PORTS, no user name."""
    try:
        u = urlsplit(arg)   # not urlparse, which takes a last `;params` off the path
        port = u.port
    except ValueError:
        return None
    if u.scheme != "http" or port not in ports or u.netloc not in ("127.0.0.1:%d" % port, "localhost:%d" % port):
        return None
    return "http://%s%s" % (u.netloc, u.path or "/") + ("?" + u.query if u.query else "") + (
        "#" + u.fragment if u.fragment else "")


def _page(arg, cwd, roots, hidden=(), ports=()):
    """The page's file:// URI, built from its real path, refused unless a file under the roots; a file:// URL (its
    query and fragment kept: a page may read its theme there) or a plain path. With PORTS, a page of the arm's own
    server too (_own_page)."""
    tail = ""
    own = _own_page(arg, ports) if ports else None
    if own:
        return own
    if "://" in arg or arg.startswith("file:"):
        u = urlparse(arg)
        if u.scheme != "file" or u.netloc not in ("", "localhost"):
            raise Refused("only a local file renders here (no network in a vendor turn)%s: %s" % (
                ", or http://127.0.0.1 at a port of this arm's own (%s)" % " ".join(str(p) for p in ports) if ports else "",
                arg[:200]))
        arg = unquote(u.path)
        tail = ("?" + u.query if u.query else "") + ("#" + u.fragment if u.fragment else "")
    p = os.path.realpath(os.path.join(cwd, arg))
    if not _root_of(p, roots) or _hidden(p, hidden):
        raise Refused("the page %s is outside the worktree and the turn's temp folder" % p)
    if not os.path.isfile(p):
        raise Refused("no file %s" % p)
    return Path(p).as_uri() + tail


def _dest(value, cwd, roots, hidden=()):
    """(root, parts, name) of where a written flag's file goes: its folder must resolve under the roots."""
    p = os.path.join(cwd, value)
    folder, name = os.path.split(os.path.abspath(p))
    got = _root_of(os.path.realpath(folder), roots)
    if not name or name in (".", "..") or not got or _hidden(os.path.join(os.path.realpath(folder), name), hidden):
        raise Refused("%s is outside the worktree and the turn's temp folder" % p)
    # what agy's seatbelt denies the turn's writes inside these roots stays denied here: the worktree's git dir or
    # gitfile (`--print-to-pdf=.git` replaced a linked worktree's gitfile, the build review), and agy's proxy cert
    # compared casefolded: the Macs' APFS is case-insensitive, so `.GIT` is the gitfile (the D2-A build review)
    if ".git" in [x.casefold() for x in got[1] + [name]] or name.casefold().startswith("exebox-cert-"):
        raise Refused("%s is a path the turn may not write" % p)
    return got[0], got[1], name


def plan(argv, cwd, roots, private, hidden=(), out_roots=None, ports=()):
    """(the argv to run, [(chrome's own output path, root, parts, name)], dump) for a client's ARGV; Refused names the
    first argument that may not run. PRIVATE is the broker's own folder for this call; HIDDEN the broker's request
    folder, under a root yet neither read nor written. ROOTS are the read roots (pages); OUT_ROOTS (ROOTS by default)
    are where written outputs may land. PORTS: an arm's own, a page of whose server may be named."""
    if not os.path.isabs(cwd):
        raise Refused("the caller's folder is not absolute")
    out_roots = roots if out_roots is None else out_roots
    out, copies, pages, headless = [], [], [], False
    for a in argv:
        if not a.startswith("-"):
            pages.append(a)
            continue
        flag, eq, val = a.partition("=")
        if flag in WRITTEN:
            if eq and not val:
                raise Refused("%s= names no file" % flag)
            root, parts, name = _dest(val or WRITTEN[flag], cwd, out_roots, hidden)
            mine = os.path.join(private, "%d-%s" % (len(copies), name))
            copies.append((mine, root, parts, name))
            out.append("%s=%s" % (flag, mine))
        elif flag == "--user-data-dir":
            if not val:
                raise Refused("--user-data-dir= names no folder")
            continue   # the asked folder is never written: the broker's own profile stands in (below)
        elif flag == "--use-mock-keychain" and not eq:
            continue   # NO_KEYCHAIN appends it to every call; keel's chrome_run and pitchlib send it too (2026-11-21)
        elif flag == "--no-sandbox":
            if not sys.platform.startswith("linux"):
                raise Refused("--no-sandbox is refused off Linux (on a Mac the broker sets it itself, under its file wall)")
            out.append(a)
        elif flag in VALUED and eq and re.fullmatch(VALUED[flag], val):
            out.append(a)
            headless = headless or flag == "--headless"
        elif flag in PLAIN and not eq:
            out.append(a)
            headless = headless or flag == "--headless"
        else:
            raise Refused("the flag %s is not one the relay runs" % (a if len(a) < 80 else a[:80] + "…"))
    if not headless:
        raise Refused("a headless call only (--headless): a windowed Chrome has no screen here")
    if len(pages) != 1:
        raise Refused("one page per call (%d given)" % len(pages))
    page = _page(pages[0], cwd, roots, hidden, ports)
    # Always the broker's own profile, asked for or not: without one, a page's
    # scripted `<a download>` click is saved into the builder's Downloads folder, outside every root (probed with Google
    # Chrome on a Mac, --headless=new, 2026-11-08). The profile's download folder is in the call's own, which goes with it.
    out.append("--user-data-dir=" + _profile(private))
    return out + no_net(ports) + NO_KEYCHAIN + [page], copies, "--dump-dom" in argv


def _profile(private):
    """A fresh profile in PRIVATE whose downloads land in PRIVATE/dl, never prompted for: its path."""
    prof, dl = os.path.join(private, "profile"), os.path.join(private, "dl")
    os.makedirs(os.path.join(prof, "Default"), mode=0o700, exist_ok=True)
    os.makedirs(dl, mode=0o700, exist_ok=True)
    prefs = {"download": {"default_directory": dl, "prompt_for_download": False, "directory_upgrade": True},
             "savefile": {"default_directory": dl}}
    with open(os.path.join(prof, "Default", "Preferences"), "w", encoding="utf-8") as f:
        json.dump(prefs, f)
    return prof


def _fence():
    """The core's fence.py (staged beside this file for an arm, else via wharf-runs' core_path)."""
    import sys as _sys
    if "fence" in _sys.modules:
        return _sys.modules["fence"]
    if (HERE / "fence.py").is_file():
        if str(HERE) not in _sys.path:
            _sys.path.insert(0, str(HERE))   # cq: path-load prepend staged dir for fence
    else:
        _add_core()
    import fence
    return fence


def _install_reads(binary):
    """What of BINARY's install the render profile opens for reading and exec: the shell's install folder for
    chrome-headless-shell (its dylibs and pak sit beside it), else the file alone (walled() refuses a Chrome.app)."""
    real = os.path.realpath(shutil.which(binary) or binary)
    if os.path.basename(real) == SHELL_NAME:
        return [os.path.dirname(real)]
    return [real]


def walled(binary, args, work, reads, ports=()):
    """The command that runs BINARY with ARGS: on a Mac under fence.profile(WORK, None, reads=READS + install, own=PORTS),
    with Chrome's own sandbox off (it cannot start inside another); on Linux with it off too (Ubuntu's AppArmor
    refuses it an unprivileged user namespace: the shell exits 133, "No usable sandbox", node-chrome's build review,
    reproduced on a node), as keel's chrome_run passes it; elsewhere as it is. Refused on a Mac with no fence or
    sandbox-exec, and for a full Chrome.app there: a render past the wall never runs."""
    if sys.platform.startswith("linux"):
        return [binary, "--no-sandbox"] + args
    if sys.platform != "darwin":
        return [binary] + args
    try:
        f = _fence()
    except ImportError as e:
        raise Refused("no fence.py here: the relay's file wall cannot stand, so nothing renders") from e
    if not f.available():
        raise Refused("no %s here: the relay's file wall cannot stand, so nothing renders" % SANDBOX_EXEC)
    if ".app/Contents/MacOS/" in os.path.realpath(shutil.which(binary) or binary):
        # it registers with LaunchServices at its start, which the wall closes (regatta-logbook#8492): it would abort and
        # leave a crash report per call. It rendered nothing here before either (exit 21, no ProcessSingleton)
        raise Refused("full Chrome does not run under the relay's file wall: install %s (`builder-host make`), "
                      "and unset REGATTA_RENDER_CHROME or KEEL_CHROME where one names the app" % SHELL_NAME)
    # an older core's profile takes no own ports, and its launcher hands an arm none
    prof = f.profile(os.path.realpath(work), None, reads=list(reads) + _install_reads(binary),
                     **({"own": tuple(ports)} if ports else {}))
    return [SANDBOX_EXEC, "-p", prof, binary, "--no-sandbox"] + args


def _chrome_env(work):
    """Scrubbed environment for Chrome: its own empty HOME and TMPDIR in WORK, stock PATH, the fence's tools_env() on a
    Mac (a script Chrome runs as is a python3 shim's, under the same wall), and test stub controls only when a stub is
    configured."""
    home = os.path.join(work, "home")
    os.makedirs(home, mode=0o700, exist_ok=True)
    env = {"HOME": home, "TMPDIR": work, "PATH": "/usr/bin:/bin"}
    if sys.platform == "darwin":
        env.update(_fence().tools_env())   # walled() ran first, and refused where there is no fence
    if (os.environ.get("CHROME_LOG") or os.environ.get("REGATTA_RENDER_CHROME")
            or (os.environ.get("REGATTA_RENDER_SHELLS") and not _unattended())):
        for k, v in os.environ.items():
            if k.startswith("CHROME_") or (k.startswith("STUB_") and not _unattended()):
                env[k] = v
    return env


def _plain(path, dir_fd=None):
    """A descriptor on PATH, opened only if it is a regular file with one link: never through a link, never a FIFO."""
    fd = os.open(path, os.O_RDONLY | NOFOLLOW | NONBLOCK, dir_fd=dir_fd)
    st = os.fstat(fd)
    if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
        os.close(fd)
        raise Refused("%s is not a plain file" % path)
    return fd


def _copy_out(src, root, parts, name, root_fd=None):
    """SRC's bytes into ROOT/PARTS/NAME: from ROOT_FD (the root opened once, when the broker started; else ROOT by
    path), each folder opened from the one before, never through a link (a link swapped in below the root fails the
    walk), and a link at the name removed, never written through."""
    sfd = fd = None
    try:
        sfd = _plain(src)
        fd = os.dup(root_fd) if root_fd is not None else os.open(root, os.O_RDONLY | DIRECTORY)
        for part in parts:
            if part in ("", ".", ".."):
                raise Refused("%s is no plain folder name" % part)
            nfd = os.open(part, os.O_RDONLY | DIRECTORY | NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = nfd
        try:
            os.unlink(name, dir_fd=fd)
        except FileNotFoundError:
            pass
        out = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | NOFOLLOW, 0o644, dir_fd=fd)
        i, sfd = os.fdopen(sfd, "rb"), None
        with i, os.fdopen(out, "wb") as o:
            shutil.copyfileobj(i, o)
    finally:
        for x in (fd, sfd):
            if x is not None:
                os.close(x)


def _size(path):
    try:
        st = os.lstat(path)
        return st.st_size if stat.S_ISREG(st.st_mode) else 0
    except OSError:
        return 0


def run_one(argv, cwd, roots, binary, timeout, spawn=None, quit=None, private=None, release=None, root_fds=None,
            hidden=(), out_roots=None, ports=()):
    """One call: {rc, stdout, stderr}, or None when nobody waits for it (QUIT() said so: the caller gone, the turn
    over). A refusal is rc 2 with the reason on stderr, Chrome never started. SPAWN(cmd, **kw) starts Chrome (None:
    the broker is stopping); RELEASE(p) once it is dead. ROOT_FDS: each root's descriptor, opened once. ROOTS: the read
    roots (pages); OUT_ROOTS: where written outputs may land (ROOTS by default). PORTS: an arm's own (no_net)."""
    spawn = spawn or (lambda cmd, **kw: subprocess.Popen(cmd, **kw))
    quit = quit or (lambda: False)
    release = release or (lambda p: None)
    work = os.path.realpath(tempfile.mkdtemp(prefix="render-", dir=private or private_root()))
    try:
        try:
            args, copies, dump = plan(argv, cwd, roots, work, hidden, out_roots=out_roots, ports=ports)
            cmd = walled(binary, args, work, roots, ports)
        except Refused as e:
            return {"rc": 2, "stdout": "", "stderr": "chrome-relay: refused: %s\n" % e}
        if quit():
            return None   # the caller is gone already (killed before the broker took its request): no Chrome for nobody
        try:
            # its own temp files in WORK too, which goes with the call (a killed Chrome leaves no profile behind); Chrome
            # on a Mac still leaves zero-byte `.com.google.Chrome.*` files in the per-user temp folder, whatever TMPDIR says
            p = spawn(cmd, cwd=work, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                      stderr=subprocess.PIPE, start_new_session=True, env=_chrome_env(work))
        except OSError as e:
            return {"rc": 127, "stdout": "", "stderr": "chrome-relay: %s did not start: %s\n" % (binary, e)}
        if p is None:
            return None
        out, err = bytearray(), bytearray()
        readers = [threading.Thread(target=_drain, args=(s, b), daemon=True) for s, b in ((p.stdout, out), (p.stderr, err))]
        for r in readers:
            r.start()
        end, how, seen, grown = time.monotonic() + timeout, None, None, None
        try:
            while p.poll() is None:
                if quit():
                    return None
                if time.monotonic() > end:
                    how = "timeout"
                    break
                # complete output with Chrome still up (it may never exit): ended here, as keel's chrome_dom does —
                # the DOM ending on `</html>` (never one inside a script), or a DOM with no `<html>` root (an SVG's,
                # an XML page's: no `</html>` ever comes) or past OUT_MAX that stopped growing, and every asked file
                # written and settled
                if dump and not out[-64:].rstrip().endswith(b"</html>"):
                    n = len(out)
                    if grown is None or grown[0] != n:
                        grown = (n, time.monotonic())
                    settled = time.monotonic() - grown[1] >= SETTLE
                    if not (n and settled and (n > OUT_MAX or not _html_root(out))):
                        seen = None
                        time.sleep(0.1)
                        continue
                if dump and not copies:
                    how = "complete"
                    break
                sizes = tuple(_size(c[0]) for c in copies)
                if copies and all(sizes):
                    if seen and seen[0] == sizes:
                        if time.monotonic() - seen[1] >= SETTLE:
                            how = "complete"
                            break
                    else:
                        seen = (sizes, time.monotonic())
                else:
                    seen = None
                time.sleep(0.1)
        finally:
            _kill(p)
            # a pipe whose reader still waits (a helper outside Chrome's group holds it) is left to that daemon
            # reader: close() would wait on its lock until the holder exits (agybuild's turn has the same rule)
            for r, f in zip(readers, (p.stdout, p.stderr)):
                r.join(timeout=5)
                if not r.is_alive():
                    try:
                        f.close()
                    except OSError:
                        pass
            release(p)
        if quit():
            return None
        note = "chrome-relay: Chrome did not finish in %d s; what it wrote is kept\n" % timeout if how == "timeout" else ""
        missing = False
        for mine, root, parts, name in copies:
            if os.path.lexists(mine):
                try:
                    _copy_out(mine, root, parts, name, (root_fds or {}).get(root))
                except (OSError, Refused) as e:
                    return {"rc": 1, "stdout": "", "stderr": "chrome-relay: %s not written: %s\n" % (name, e)}
            else:
                missing = True
                note += "chrome-relay: Chrome wrote no %s\n" % name
        # a Chrome killed by a signal answers as a shell would (128 + the signal: its FATAL exit is 133)
        rc = 0 if how == "complete" else 124 if how == "timeout" else p.returncode if p.returncode >= 0 \
            else 128 - p.returncode
        if rc == 0 and missing:
            rc = 1   # an asked file not written is no success
        got = bytes(out)   # one read: a reader a stray pipe holder kept alive may still be appending
        if len(got) > OUT_MAX:
            # a dump past OUT_MAX ends "complete" once it stops growing (above): the caller reads rc 0, so say the page
            # is cut, or a 16 MiB prefix passes for the whole DOM (builder-render-env's build review)
            note += "chrome-relay: stdout cut at %d bytes\n" % OUT_MAX
        return {"rc": rc, "stdout": got[:OUT_MAX].decode("utf-8", "replace"),
                "stderr": bytes(err).decode("utf-8", "replace")[-4000:] + note}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _html_root(out):
    """True when a dump's root element is `<html>` (its end is then `</html>`); an SVG's or an XML page's is not."""
    head = bytes(out[:512]).lstrip().lower()
    if head.startswith(b"<!doctype"):
        head = head[head.find(b">") + 1:].lstrip()
    return head.startswith(b"<html")


def _drain(stream, buf):
    try:
        for chunk in iter(lambda: stream.read1(65536), b""):
            if len(buf) < OUT_MAX + 1:
                buf.extend(chunk)
    except (OSError, ValueError):
        pass


def _kill(p):
    try:
        os.killpg(p.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass
    if p.poll() is None:
        try:
            p.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass


class Broker:
    """The launcher's side for one turn: `with Broker(folder, roots, binary) as b:` — b.env() is what the turn adds to
    its environment. The folder is the caller's to make and remove; the broker only uses it."""

    def __init__(self, folder, roots, binary, timeout=None, private=None, out_roots=None, client=None, ports=()):
        self.folder, self.binary, self.ports = str(folder), binary, tuple(ports)
        self.client = str(client or CLIENT)
        self.roots = [os.path.realpath(r) for r in roots]
        self.out_roots = self.roots if out_roots is None else [os.path.realpath(r) for r in out_roots]
        # Longer than every caller's own bound (keel's ui_frames waits 180 s): a caller's timeout must fire
        # first, so its own "did not finish" road (a SKIP in keel ui check) decides, not this one's rc 124.
        self.timeout = timeout or env_number("REGATTA_RENDER_TIMEOUT", 300)
        self.private = private
        self.stop = threading.Event()
        self.lock = threading.Lock()   # a Chrome starts only while the broker is not stopping
        self.slots = threading.BoundedSemaphore(WORKERS)
        self.fd = None
        self.thread = None
        self.serving = []
        self.procs = set()
        self.root_fds = {}

    def env(self):
        # the client outwaits one queued slot and its own render: REGATTA_RENDER_TIMEOUT moves both (the build review)
        return {"KEEL_CHROME": self.client, "CHROME": self.client, "REGATTA_RENDER_DIR": self.folder,
                "REGATTA_RENDER_WAIT": "%d" % (2 * self.timeout + 30)}

    def __enter__(self):
        self.private = self.private or private_root()
        # each root opened once: a root renamed and replaced by a link later is never followed by a copy
        try:
            for r in dict.fromkeys(self.roots + self.out_roots):
                self.root_fds[r] = os.open(r, os.O_RDONLY | DIRECTORY)
            self.fd = os.open(self.folder, os.O_RDONLY | DIRECTORY)
        except OSError:
            for fd in self.root_fds.values():
                os.close(fd)
            self.root_fds = {}
            raise
        self._beat()
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *exc):
        with self.lock:
            self.stop.set()
            for p in list(self.procs):   # the turn is over: a render still going has nobody to answer
                _kill(p)
        if self.thread:
            self.thread.join(timeout=10)
        for t in list(self.serving):
            t.join(timeout=15)   # each ends at its next poll: its Chrome is dead and quit() says so
        os.close(self.fd)
        for fd in self.root_fds.values():
            os.close(fd)
        return False

    def _spawn(self, cmd, **kw):
        with self.lock:
            if self.stop.is_set():
                return None
            p = subprocess.Popen(cmd, **kw)
            self.procs.add(p)
            return p

    def _release(self, p):
        with self.lock:
            self.procs.discard(p)   # dead and reaped: never killed again by its old pid

    def _beat(self):
        try:
            fd = os.open("broker.alive", os.O_WRONLY | os.O_CREAT | NOFOLLOW | NONBLOCK, 0o644, dir_fd=self.fd)
            os.close(fd)
            os.utime("broker.alive", dir_fd=self.fd, follow_symlinks=False)
        except OSError:
            pass

    def _gone(self, rid):
        """The client stopped waiting: its heartbeat is missing or stale."""
        try:
            st = os.stat(rid + ".beat", dir_fd=self.fd, follow_symlinks=False)
        except OSError:
            return True
        return time.time() - st.st_mtime > CLIENT_STALE

    def _loop(self):
        last = 0.0
        while not self.stop.wait(0.1):
            if time.monotonic() - last >= BEAT:
                self._beat()
                last = time.monotonic()
            self.serving = [t for t in self.serving if t.is_alive()]
            try:
                names = os.listdir(self.fd)
            except OSError:
                continue
            # in arrival order (the .req's mtime, its id breaking a tie): a random id's order would starve an early
            # call whenever more wait than WORKERS (the build review)
            for n in sorted(names, key=self._arrived):
                rid = n[:-4]
                if not (n.endswith(".req") and ID_RE.fullmatch(rid)):
                    continue
                # never block here: the heartbeat is this loop's, and a client reads a quiet one as a broker gone
                if not self.slots.acquire(blocking=False):
                    break
                try:
                    os.rename(n, rid + ".taken", src_dir_fd=self.fd, dst_dir_fd=self.fd)
                except OSError:
                    self.slots.release()
                    continue
                t = threading.Thread(target=self._serve, args=(rid,), daemon=True)
                self.serving.append(t)
                t.start()

    def _arrived(self, name):
        if not name.endswith(".req"):
            return (0, name)
        try:
            return (os.stat(name, dir_fd=self.fd, follow_symlinks=False).st_mtime_ns, name)
        except OSError:
            return (0, name)

    def _read(self, rid):
        fd = _plain(rid + ".taken", dir_fd=self.fd)
        with os.fdopen(fd, "rb") as f:
            raw = f.read(REQ_MAX + 1)
        os.unlink(rid + ".taken", dir_fd=self.fd)
        if len(raw) > REQ_MAX:
            raise Refused("the request is over %d bytes" % REQ_MAX)
        req = json.loads(raw)
        if not isinstance(req, dict):
            raise Refused("the request is not a JSON object")
        argv, cwd = req.get("argv"), req.get("cwd")
        if not (isinstance(argv, list) and all(isinstance(a, str) for a in argv) and isinstance(cwd, str)):
            raise Refused("the request is not an argv list and a folder")
        return argv, cwd

    def _serve(self, rid):
        try:
            try:
                argv, cwd = self._read(rid)
                res = run_one(argv, cwd, self.roots, self.binary, self.timeout, spawn=self._spawn,
                              quit=lambda: self.stop.is_set() or self._gone(rid), private=self.private,
                              release=self._release, root_fds=self.root_fds,
                              hidden=[os.path.realpath(self.folder)], out_roots=self.out_roots, ports=self.ports)
            except (OSError, ValueError) as e:
                res = {"rc": 2, "stdout": "", "stderr": "chrome-relay: refused: %s\n" % e}
            if res is not None and not self.stop.is_set():
                self._answer(rid, res)
        except Exception:  # cq: broad-silent a thread of the launcher: a render's failure never reaches the turn
            pass
        finally:
            for leftover in (rid + ".taken", rid + ".beat") if self.stop.is_set() or self._gone(rid) else ():
                try:
                    os.unlink(leftover, dir_fd=self.fd)
                except OSError:
                    pass
            self.slots.release()

    def _answer(self, rid, res):
        tmp = "%s.%s.part" % (rid, secrets.token_hex(4))
        try:
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | NOFOLLOW, 0o644, dir_fd=self.fd)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(res, f)
            os.rename(tmp, rid + ".res", src_dir_fd=self.fd, dst_dir_fd=self.fd)
        except OSError:
            pass   # the client times out on its own, naming the broker


def turn_roots(wt, tmp):
    """What a builder turn's renders may read and write: its worktree and its own temp folder (its TMPDIR)."""
    return [str(wt), str(tmp)]


def stage_client(folder):
    """Copy chrome-relay into FOLDER (inside the turn's scratch or an arm's box) and return its path."""
    dst = os.path.join(str(folder), "chrome-relay")
    shutil.copy2(str(CLIENT), dst)
    os.chmod(dst, 0o755)
    return dst


def _group_left(pgid):
    try:
        os.killpg(pgid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


class ArmBroker:
    """An arm's render broker: `chrome-relay` staged read-only in the box, `renderrelay serve` staged beside the
    arm dir and running as the arm's own macOS user outside the seatbelt, stopped and cleaned up on exit."""

    def __init__(self, root, arm, user, binary, fence, timeout=None):
        self.root = os.path.realpath(root)
        self.arm = os.path.abspath(arm)
        self.user = user
        self.binary = binary
        self.fence = fence
        self.timeout = timeout or env_number("REGATTA_RENDER_TIMEOUT", 300)
        self.folder = None
        self.client = None
        self.stage_dir = None
        self.proc = None
        self.ports = ()   # the arm's own, which vendorbox sets once the wall is raised, before it enters this

    def stage(self):
        """Prepare the request folder inside box/tmp and stage chrome-relay read-only inside box/.relay; a failure is
        the fence's refusal, as __enter__'s is (S5's landing review)."""
        try:
            return self._stage()
        except Refused as e:
            raise self._start_failed(str(e)) from e
        except OSError as e:
            raise self._start_failed("%s: %s" % (type(e).__name__, e)) from e

    def _stage(self):
        tmp = os.path.join(self.root, "tmp")
        os.makedirs(tmp, mode=0o700, exist_ok=True)
        self.folder = os.path.realpath(tempfile.mkdtemp(prefix="regatta-render.", dir=tmp))
        relay_dir = os.path.join(self.root, ".relay")
        os.makedirs(relay_dir, mode=0o755, exist_ok=True)
        self.client = stage_client(relay_dir)
        return [os.path.realpath(relay_dir) + "/"]

    def env(self):
        return {"KEEL_CHROME": self.client, "CHROME": self.client, "REGATTA_RENDER_DIR": self.folder,
                "REGATTA_RENDER_WAIT": "%d" % (2 * self.timeout + 30)}

    def _start_failed(self, why):
        """A broker that did not start, as the fence's own refusal: council's one_arm and harness research record a
        FenceError as the arm's named refusal, never a crash or a traceback (S5's landing review)."""
        err = getattr(self.fence, "FenceError", None)
        cls = err if isinstance(err, type) and issubclass(err, Exception) else Refused
        return cls("the render relay did not start: %s" % why)

    def __enter__(self):
        try:
            return self._enter()
        except Refused as e:
            raise self._start_failed(str(e)) from e
        except OSError as e:
            raise self._start_failed("%s: %s" % (type(e).__name__, e)) from e

    def _enter(self):
        fence_file = os.path.abspath(getattr(self.fence, "__file__", "") or "")
        files = [os.path.abspath(__file__)] + ([fence_file] if fence_file and os.path.isfile(fence_file) else [])
        self.stage_dir = self.fence.stage_render(self.arm, files, self.user)
        serve_env = {"HOME": os.path.join(self.stage_dir, "home"),
                     "TMPDIR": os.path.join(self.stage_dir, "tmp"),
                     "PATH": "/usr/bin:/bin",
                     "LANG": os.environ.get("LANG") or "en_US.UTF-8"}
        if (os.environ.get("CHROME_LOG") or os.environ.get("REGATTA_RENDER_CHROME")) and not _unattended():
            for k, v in os.environ.items():
                if k.startswith(("CHROME_", "STUB_")) or k == "REGATTA_RENDER_CHROME":
                    serve_env[k] = v
        argv = self.fence.sudo_as(self.user, [
            self.fence.hook_python(), "-I", os.path.join(self.stage_dir, "renderrelay.py"), "serve",
            "--folder", self.folder,
            "--read", os.path.join(self.root, "copy"),
            "--read", os.path.join(self.root, "tmp"),
            "--out", os.path.join(self.root, "copy"),
            "--out", os.path.join(self.root, "tmp"),
            "--private", os.path.join(self.stage_dir, "private"),
            "--binary", self.binary,
            "--timeout", str(int(self.timeout)),
        ] + [a for p in self.ports for a in ("--port", str(p))], env=serve_env)
        try:
            self.proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                         start_new_session=True, text=True)
            line_box = []
            t = threading.Thread(target=lambda: line_box.append(self.proc.stdout.readline()), daemon=True)
            t.start()
            t.join(20)
            if not line_box or line_box[0].strip() != "ready":
                err = ""
                if line_box:   # stdout EOF can precede process exit; collect stderr with a bound, not poll()
                    try:
                        _, err = self.proc.communicate(timeout=5)
                    except subprocess.TimeoutExpired:
                        pass
                err = (err or "").strip()[-300:]
                raise Refused("no ready line from its broker%s" % (": " + err if err else ""))
        except BaseException:   # cq: broad-except stop broker process before reraise
            self.__exit__(None, None, None)
            raise
        return self

    def __exit__(self, *exc):
        p = self.proc
        self.proc = None
        if p is not None:
            with contextlib.suppress(OSError):
                if p.stdin and not p.stdin.closed:
                    p.stdin.close()
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                with contextlib.suppress(OSError):
                    p.terminate()
                try:
                    p.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    if _group_left(p.pid):
                        self.fence.kill_as(self.user, p.pid)
                    with contextlib.suppress(ProcessLookupError, PermissionError, OSError):
                        os.killpg(p.pid, signal.SIGKILL)
                    with contextlib.suppress(OSError, subprocess.TimeoutExpired):
                        p.wait(timeout=5)
            if _group_left(p.pid):
                self.fence.kill_as(self.user, p.pid)
                with contextlib.suppress(ProcessLookupError, PermissionError, OSError):
                    os.killpg(p.pid, signal.SIGKILL)
            for s in (p.stdout, p.stderr):
                with contextlib.suppress(OSError):
                    if s and not s.closed:
                        s.close()
        if self.stage_dir is not None:
            self.stage_dir = None
            self.fence.unstage_render(self.arm, user=self.user)
        return False


def arm_broker(binary, timeout=None):
    """Factory for an arm's Box.seatbelt(): returns an ArmBroker for (root, arm, user, fence)."""
    return lambda root, arm, user, fence: ArmBroker(root, arm, user, binary, fence, timeout=timeout)


def serve(argv):
    """Run Broker in-process until stdin closes or SIGTERM/SIGINT/SIGHUP arrives; print `ready` once up."""
    ap = argparse.ArgumentParser(prog="renderrelay.py serve")
    ap.add_argument("--folder", required=True)
    ap.add_argument("--read", action="append", dest="reads", required=True)
    ap.add_argument("--out", action="append", dest="outs", default=[])
    ap.add_argument("--private", default=None)
    ap.add_argument("--binary", default=None)
    ap.add_argument("--timeout", type=float, default=None)
    ap.add_argument("--arm", action="store_true")
    ap.add_argument("--port", action="append", dest="ports", type=int, default=[])
    a = ap.parse_args(argv)
    binary = a.binary or (arm_chrome() if a.arm else broker_chrome())
    if not binary:
        sys.stderr.write("renderrelay serve: no Chrome binary available\n")
        return 2
    done = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sig, lambda *_a: done.set())

    def watch_stdin():
        try:
            while sys.stdin.read(1):
                pass
        except (OSError, ValueError):
            pass
        done.set()

    threading.Thread(target=watch_stdin, daemon=True).start()
    with Broker(a.folder, a.reads, binary, timeout=a.timeout, private=a.private,
                out_roots=a.outs or None, ports=a.ports):
        sys.stdout.write("ready\n")
        sys.stdout.flush()
        done.wait()
    return 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["serve"]:
        sys.exit(serve(sys.argv[2:]))
    sys.stderr.write("usage: renderrelay.py serve --folder DIR --read DIR ...\n")
    sys.exit(2)
