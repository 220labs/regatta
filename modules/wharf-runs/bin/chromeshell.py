#!/usr/bin/env python3
"""chrome-headless-shell, installed and proved: the one road `builder-host make` (a Mac's builders) and node-up (a yard
node, Linux) take to renderrelay's pinned build (node-chrome, 2026-11-10: no node had a headless Chrome, so a render pass
on one held, while the Macs' builders had theirs since builder-headless-shell, 2026-11-09).

    chromeshell.py install [--root R] [--dry-run] [--zip Z --sha S]
        as root: renderrelay's pinned build into R (renderrelay's SHELLS by default: the shared folder's regatta-chrome on a
        Mac, /opt/regatta-chrome on Linux), downloaded, refused unless its zip's sha256 is the pin's, unpacked root's
        and read only; on Linux the apt packages for each library `ldd` reads as not found, and a font where fontconfig
        lists none. Idempotent: a trusted pinned copy is `ok`. --zip names a local zip in place of the download, with
        --sha its hash (the suites; never the pin's own road). One line a step, `word text`; exit 1 on a FAIL.
    chromeshell.py probe [CHROME]
        one headless screenshot as the caller, keel's flags (chrome_run), through CHROME or renderrelay's shell():
        prints `PNG` when one was written, else why; exit 1 without a PNG. What node-up reads before it advertises the
        queue's `chrome-shell` feature, and builder-host's check runs (as PROBE) as the builder.

Standard library only. Its cases: tests/test_vendor.py's ShellInstallTests (and ShellPickTests' builder-host races).
"""
import argparse
import fcntl
import hashlib
import http.client
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:   # run with -I (no script folder on the path): renderrelay is this folder's
    sys.path.insert(0, str(HERE))
import renderrelay  # noqa: E402

# One headless-Chrome screenshot, keel's flags (chrome_run): what a check's render cases and a turn's relayed render
# run. argv: the command that runs Chrome (on a Mac builder-host passes the relay's file wall, sandbox-exec with Chrome's
# own sandbox off: a walled Chrome that will not start for a login with no session shows here, not in a turn); on Linux
# `--no-sandbox`, as keel's chrome_run passes there (Ubuntu's AppArmor refuses an unprivileged user namespace, which
# Chrome's own sandbox needs). Prints `PNG` when one was written, else Chrome's exit and its stderr's tail. Run as
# `python3 -I -c PROBE <argv>`: a builder cannot read the owner's checkout, so the text travels, not the file.
PROBE = r"""
import os, signal, subprocess, sys, tempfile
given = os.environ.get("BUILDER_PROBE_DIR")
d = given or tempfile.mkdtemp(prefix="builder-chrome.")
page, shot = os.path.join(d, "p.html"), os.path.join(d, "p.png")
open(page, "w").write("<!doctype html><p>builder-host</p>")
def png():
    return os.path.isfile(shot) and open(shot, "rb").read(8) == b"\x89PNG\r\n\x1a\n"
env = {k: v for k, v in os.environ.items() if k != "BUILDER_PROBE_DIR"}
env["TMPDIR"] = d
p = subprocess.Popen(sys.argv[1:] + ["--headless=new", "--disable-gpu", "--no-first-run", "--hide-scrollbars", "--use-mock-keychain",
                      "--window-size=320,200"] + (["--no-sandbox"] if sys.platform.startswith("linux") else [])
                     + ["--screenshot=" + shot, "file://" + page], stdout=subprocess.DEVNULL,
                     stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, cwd=d, start_new_session=True,
                     env=env)
try:
    _, err = p.communicate(timeout=90)
    print("PNG" if png() else "exit %d: %s" % (p.returncode, " ".join(err.decode("utf-8", "replace").split())[-300:]))
except subprocess.TimeoutExpired:
    # a Chrome may write its page and never exit (keel.sh's chrome_dom): the PNG is what counts
    print("PNG" if png() else "no answer in 90 s (no window server for this user?)")
finally:
    try:
        os.killpg(p.pid, signal.SIGKILL)   # the helpers too, never left running as the builder
    except OSError:
        pass
    p.wait()
    if not given:
        import shutil; shutil.rmtree(d, ignore_errors=True)
"""

# What a linux64 shell loads that a minimal cloud image may lack, by the name `ldd` prints as not found: each with the
# packages that ship it, newest naming first (Ubuntu 24.04's 64-bit-time renames end `t64`; 22.04 and Debian keep the
# old name). The first a `apt-cache show` knows is installed. Read from the shell's own `ldd` on a node (2026-11-10).
LIBS = {
    "libnss3.so": ("libnss3",), "libnssutil3.so": ("libnss3",), "libsmime3.so": ("libnss3",),
    "libnspr4.so": ("libnspr4",), "libplc4.so": ("libnspr4",), "libplds4.so": ("libnspr4",),
    "libatk-1.0.so.0": ("libatk1.0-0t64", "libatk1.0-0"),
    "libatk-bridge-2.0.so.0": ("libatk-bridge2.0-0t64", "libatk-bridge2.0-0"),
    "libatspi.so.0": ("libatspi2.0-0t64", "libatspi2.0-0"),
    "libcups.so.2": ("libcups2t64", "libcups2"),
    "libasound.so.2": ("libasound2t64", "libasound2"),
    "libglib-2.0.so.0": ("libglib2.0-0t64", "libglib2.0-0"), "libgobject-2.0.so.0": ("libglib2.0-0t64", "libglib2.0-0"),
    "libgio-2.0.so.0": ("libglib2.0-0t64", "libglib2.0-0"),
    "libdbus-1.so.3": ("libdbus-1-3",), "libexpat.so.1": ("libexpat1",), "libudev.so.1": ("libudev1",),
    "libdrm.so.2": ("libdrm2",), "libgbm.so.1": ("libgbm1",), "libxkbcommon.so.0": ("libxkbcommon0",),
    "libX11.so.6": ("libx11-6",), "libXext.so.6": ("libxext6",), "libxcb.so.1": ("libxcb1",),
    "libXcomposite.so.1": ("libxcomposite1",), "libXdamage.so.1": ("libxdamage1",), "libXfixes.so.3": ("libxfixes3",),
    "libXrandr.so.2": ("libxrandr2",), "libpango-1.0.so.0": ("libpango-1.0-0",), "libcairo.so.2": ("libcairo2",),
}
# a font for text, where fontconfig lists none (a page of boxes renders, and measures, wrong)
FONTS = ("fontconfig", "fonts-dejavu-core")
UPDATE_TRIES, UPDATE_PAUSE = 10, 30   # apt-get update while another apt holds the lists' lock: about 5 min at most


def _say(word, text):
    print("%-6s %s" % (word, text), flush=True)


def install(root=None, dry_run=False, zip_path=None, sha=None, say=_say, plat=None, apt=None):
    """The pinned shell into ROOT (renderrelay.shells_root()), each step said through SAY: `ok`, `would`, `made` or
    `FAIL`. A root that is a link, not root's (bar a suite's own, renderrelay.own_ok) or writable by others is refused
    untouched. ZIP_PATH and SHA: a local zip and its hash in place of the pin's download (the suites). APT False: no
    Linux libraries judged (libs), builder-host's Mac road (a Mac's shell ships its frameworks, and its suite runs that
    road on Linux CI too); otherwise libs reads the platform."""
    rr = renderrelay
    root = Path(root or rr.shells_root())
    plat = plat or rr.shell_platform()
    if not plat or plat not in rr.SHELL_SHA256:
        say("FAIL", "chrome-headless-shell: no pinned Chrome for Testing build for this machine (%s %s)"
            % (sys.platform, rr.platform.machine()))
        return
    want = rr.shell_path(rr.SHELL_VERSION, str(root), plat)
    what = "chrome-headless-shell %s (%s) in %s" % (rr.SHELL_VERSION, plat, root)
    try:
        st = os.lstat(root)
    except FileNotFoundError:
        st = None
    if st is not None and (not stat.S_ISDIR(st.st_mode) or not rr.trusted(str(root), rr.own_ok(str(root)))):
        say("FAIL", "%s: %s is a link, no folder, not root's, or writable by others: not touched; look at it, remove it, "
            "then make again" % (what, root))
        return
    url = rr.SHELL_URL.format(version=rr.SHELL_VERSION, platform=plat)
    sha = sha or rr.SHELL_SHA256[plat]
    if dry_run:
        if st is not None and rr.shell(str(root)) == want:
            say("ok", what)
            if apt is not False:
                libs(want, dry_run, say)
        else:
            say("would", "%s: download %s, sha256 %s, root's and read only" % (what, url, sha))
        return
    if st is None:
        try:
            os.mkdir(root, 0o755)
        except FileExistsError:   # made meanwhile (in a Mac's 1777 shared folder): taken only if it reads as root's own
            if not (os.path.isdir(root) and rr.trusted(str(root), rr.own_ok(str(root)))):
                say("FAIL", "%s: %s appeared during make: not touched" % (what, root))
                return
        except OSError as e:   # its parent missing or unwritable: said, never a traceback that skips the later steps
            say("FAIL", "%s: %s could not be made: %s" % (what, root, e))
            return
    try:
        lock = os.open(root, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0))
    except OSError as e:
        say("FAIL", "%s: %s does not open: %s" % (what, root, e))
        return
    try:
        # one make at a time in the shells' folder (two vendors' makes on one Mac): from the sweep to the rename, so a
        # second make never sweeps the first's live stage (the build review's probe: the first then FAILed mid-download)
        # and, once it holds the lock, finds the first one's copy and reads `ok`
        fcntl.flock(lock, fcntl.LOCK_EX)
        ok = _install_locked(rr, root, plat, want, what, url, sha, zip_path, say)
    finally:
        os.close(lock)
    if ok and apt is not False:
        libs(want, dry_run, say)


def _install_locked(rr, root, plat, want, what, url, sha, zip_path, say):
    """install's work under its lock: sweep what a killed make left, then download, unpack and rename into place. True
    when the pinned copy reads as the relay's afterwards."""
    os.chmod(root, 0o755)   # install judged it a folder of root's: no link to follow
    for n in os.listdir(root):   # what a make killed mid-download left (a partial zip), never a version
        if n.startswith((".stage-", ".old-")) and rr.trusted(os.path.join(root, n), rr.own_ok(str(root))):
            shutil.rmtree(os.path.join(root, n), ignore_errors=True)
    if rr.shell(str(root)) == want:   # in place already, or put there by a make this one waited for
        say("ok", what)
        return True
    stage = None
    try:
        stage = Path(tempfile.mkdtemp(prefix=".stage-", dir=str(root)))
        why = shell_fetch(stage / "shell.zip", url, sha, zip_path) or shell_unpack(stage / "shell.zip", stage, plat)
        if why:
            say("FAIL", "%s: %s; nothing installed" % (what, why))
            return False
        os.unlink(stage / "shell.zip")
        os.chmod(stage, 0o755)
        dest = Path(os.path.dirname(os.path.dirname(want)))
        if os.path.lexists(dest):   # a copy shell() did not trust (a partial unpack, a mode changed): replaced whole
            old = Path(tempfile.mkdtemp(prefix=".old-", dir=str(root)))
            os.rename(dest, old / "v")
            shutil.rmtree(old, ignore_errors=True)
        os.rename(stage, dest)
    except OSError as e:
        # what the lock does not cover (a make of an older builder-host, a hand install): a copy put in place meanwhile
        # stands when it reads as the relay's; anything else is said, never a traceback that skips the later steps
        if rr.shell(str(root)) != want:
            say("FAIL", "%s: %s; nothing installed" % (what, e))
            return False
    finally:
        if stage is not None:
            shutil.rmtree(stage, ignore_errors=True)
    ok = rr.shell(str(root)) == want
    say("made" if ok else "FAIL", what + ("" if ok else ": unpacked, but %s does not read as the relay's" % want))
    return ok


def shell_fetch(dest, url, sha, src_path=None):
    """The zip at URL (SRC_PATH, a local zip, in the suites) into DEST: None, or why not (its sha256 not SHA's)."""
    h = hashlib.sha256()
    try:
        src = open(src_path, "rb") if src_path else urllib.request.urlopen(url, timeout=120)
        with src, open(dest, "wb") as out:
            for chunk in iter(lambda: src.read(1 << 20), b""):
                h.update(chunk)
                out.write(chunk)
    except (OSError, ValueError, http.client.HTTPException) as e:
        return "download of %s failed: %s" % (url, e)
    return None if h.hexdigest() == sha else "%s's sha256 is %s, not the pinned %s" % (url, h.hexdigest(), sha)


def shell_unpack(zpath, into, plat):
    """ZPATH's members into INTO: only plain files and folders under chrome-headless-shell-PLAT/, no link and no `..`,
    folders 0755 and files 0644, or 0755 where the zip marks one executable. None, or why not."""
    top = "chrome-headless-shell-%s" % plat
    try:
        with zipfile.ZipFile(zpath) as z:
            for i in z.infolist():
                parts = i.filename.rstrip("/").split("/")
                mode = i.external_attr >> 16
                if parts[0] != top or any(x in ("", ".", "..") for x in parts) or i.filename.startswith("/") \
                        or "\\" in i.filename or stat.S_ISLNK(mode):
                    return "the zip holds %r, outside %s/ or not a plain file" % (i.filename[:120], top)
                path = into.joinpath(*parts)
                if i.is_dir():
                    path.mkdir(mode=0o755, parents=True, exist_ok=True)
                    continue
                path.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
                with z.open(i) as src, open(path, "xb") as out:
                    shutil.copyfileobj(src, out)
                os.chmod(path, 0o755 if mode & 0o111 else 0o644)
    except (OSError, zipfile.BadZipFile) as e:
        return "the zip did not unpack: %s" % e
    for d, dirs, _ in os.walk(into):
        for x in dirs:
            os.chmod(os.path.join(d, x), 0o755)
    return None


def run(argv, timeout=600, env=None):
    """ARGV's result, stdin closed; an OSError or a timeout is a result too (exit 127), never a traceback."""
    try:
        return subprocess.run(argv, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=timeout, env=env)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(argv, 127, "", "%s: no answer within %s s" % (argv[0], timeout))
    except OSError as e:
        return subprocess.CompletedProcess(argv, 127, "", "%s: %s" % (type(e).__name__, e))


def missing_libs(binary):
    """The library names `ldd BINARY` reads as not found, in its order; None when ldd did not run."""
    r = run(["ldd", binary], 60)
    if r.returncode == 127:
        return None
    return [l.split("=>")[0].strip() for l in (r.stdout or "").splitlines() if "not found" in l]


def no_fonts():
    """True where fontconfig is missing or lists no font."""
    r = run(["fc-list"], 60)
    return r.returncode != 0 or not (r.stdout or "").strip()


def apt_known(name):
    """Whether apt has a candidate for package NAME (`apt-cache show` prints its record)."""
    r = run(["apt-cache", "show", "--no-all-versions", name], 60)
    return r.returncode == 0 and "Package:" in (r.stdout or "")


def libs(binary, dry_run=False, say=_say):
    """Linux only: the apt packages for each library BINARY lacks, and a font where none is listed, installed, then
    `ldd` read again; each said. Off Linux nothing (a Mac's shell ships its frameworks)."""
    if not sys.platform.startswith("linux"):
        return
    gone = missing_libs(binary)
    if gone is None:
        say("FAIL", "chrome-headless-shell's libraries: ldd did not run")
        return
    def pick():
        pkgs, unknown = [], []
        for lib in gone:
            name = next((n for n in LIBS.get(lib, ()) if apt_known(n)), None)
            if name is None:
                unknown.append(lib)
            elif name not in pkgs:
                pkgs.append(name)
        return pkgs, unknown
    pkgs, unknown = pick()
    env = dict(os.environ, DEBIAN_FRONTEND="noninteractive")
    # a fresh node's apt-daily or unattended-upgrades may hold dpkg's lock for minutes: `install` waits for it rather
    # than fail; the option covers dpkg's lock only, so `update` (the lists' lock) goes through update()
    wait = ["-o", "DPkg::Lock::Timeout=300"]

    def update():
        """apt-get update, tried again while another apt holds the lists' lock (apt-daily's own update on a fresh
        node: it fails at once, "Could not get lock", whatever DPkg::Lock::Timeout says; the build review's probe),
        bounded: 10 tries 30 s apart."""
        for i in range(UPDATE_TRIES):
            r = run(["apt-get"] + wait + ["update", "-q"], 900, env=env)
            if r.returncode == 0 or "Could not get lock" not in (r.stderr or "") + (r.stdout or ""):
                return r
            if i + 1 < UPDATE_TRIES:
                time.sleep(UPDATE_PAUSE)
        return r
    if unknown and any(LIBS.get(lib) for lib in unknown):
        # a package LIBS names that apt does not know: empty or stale lists (the build review's probe), read once
        if dry_run:
            say("would", "apt-get update, then judge %s again (apt knows none of its packages)" % ", ".join(unknown))
            return
        u = update()
        pkgs, unknown = pick()
        if u.returncode and any(LIBS.get(lib) for lib in unknown):
            # the lists never read (no mirror, the lock never let go): say so, never blame LIBS (the build review)
            tail = " ".join(((u.stderr or "") + (u.stdout or "")).split())[-200:]
            say("FAIL", "chrome-headless-shell lacks %s: apt-get update exit %d, so apt knows none of its packages%s"
                % (", ".join(unknown), u.returncode, ": " + tail if tail else ""))
            return
    fonts = no_fonts()
    if fonts:
        pkgs += [p for p in FONTS if p not in pkgs]
    if not pkgs:
        if unknown:
            say("FAIL", "chrome-headless-shell lacks %s, which no package here is known to ship (chromeshell.py's LIBS)"
                % ", ".join(unknown))
        else:
            say("ok", "chrome-headless-shell's libraries and a font: all here (ldd, fc-list)")
        return
    if dry_run:
        say("would", "apt-get install %s (ldd: %s%s)" % (" ".join(pkgs), ", ".join(gone) or "nothing missing",
                                                        "; no font" if fonts else ""))
        return
    r = run(["apt-get"] + wait + ["install", "-y", "-q", "--no-install-recommends"] + pkgs, 900, env=env)
    if r.returncode:   # a stale package list: read it once and try again, never in a loop
        update()
        r = run(["apt-get"] + wait + ["install", "-y", "-q", "--no-install-recommends"] + pkgs, 900, env=env)
    still = missing_libs(binary)
    if still is None:   # an ldd that did not run re-checks nothing: never `made` on it
        say("FAIL", "chrome-headless-shell's libraries: apt-get install %s exit %d, then ldd did not run" % (
            " ".join(pkgs), r.returncode))
        return
    # judged by this ldd alone: a library LIBS does not map that an install pulled in is gone from it, and one still
    # missing is listed here once (the build review)
    fonts_after = no_fonts()   # read once: a second fc-list may disagree and leave the FAIL with no cause
    if r.returncode or still or fonts_after:
        tail = " ".join(((r.stderr or "") + (r.stdout or "")).split())[-200:]
        say("FAIL", "chrome-headless-shell's libraries: apt-get install %s exit %d%s%s%s" % (
            " ".join(pkgs), r.returncode, "; still missing " + ", ".join(still) if still else "",
            "; no font" if fonts_after else "", ": " + tail if r.returncode else ""))
    else:
        say("made", "chrome-headless-shell's libraries: apt-get install %s" % " ".join(pkgs))


def probe(chrome, python=None, timeout=120):
    """PROBE run with CHROME as this user: `PNG`, or why not."""
    r = run([python or sys.executable, "-I", "-c", PROBE, chrome], timeout)
    got = (r.stdout or "").strip().splitlines()[-1:] or [(r.stderr or "").strip()[-200:]]
    return got[0] or "exit %d" % r.returncode


def main(argv=None):
    p = argparse.ArgumentParser(prog="chromeshell", description="chrome-headless-shell: install it, prove it renders.")
    sub = p.add_subparsers(dest="verb", required=True)
    i = sub.add_parser("install")
    i.add_argument("--root", help="the shells' folder (renderrelay's SHELLS by default)")
    i.add_argument("--dry-run", action="store_true")
    i.add_argument("--zip", help="a local zip in place of the download (the suites)")
    i.add_argument("--sha", help="--zip's sha256")
    pr = sub.add_parser("probe")
    pr.add_argument("chrome", nargs="?", help="the Chrome to run (renderrelay's shell() by default)")
    a = p.parse_args(argv)
    if a.verb == "install":
        if bool(a.zip) != bool(a.sha):
            p.error("--zip and --sha go together: the pin's own download is checked against the pin")
        # as root (node-up's sudo, builder-host's make): the pin's own zip into renderrelay's SHELLS, nothing else. sudo
        # strips the environment but never argv, so a caller's choice of zip, hash or folder would otherwise ride
        # through it (node-chrome's build review: root then chmods and writes any root-owned folder named)
        root = a.root or renderrelay.shells_root()   # REGATTA_RENDER_SHELLS too, where a root environment carries it
        if os.geteuid() == 0 and (a.zip or a.sha or os.path.realpath(root) != os.path.realpath(renderrelay.SHELLS)):
            print("chromeshell: as root, only the pin's own download into %s: --zip, --sha and another --root are the "
                  "suites'" % renderrelay.SHELLS, file=sys.stderr)
            return 2
        failed = []
        install(a.root, a.dry_run, a.zip, a.sha, lambda w, t: (_say(w, t), failed.append(t) if w == "FAIL" else None))
        return 1 if failed else 0
    chrome = a.chrome or renderrelay.shell()
    if not chrome:
        print("no chrome-headless-shell installed in %s (chromeshell.py install, as root)" % renderrelay.shells_root())
        return 1
    got = probe(chrome)
    print(got)
    return 0 if got == "PNG" else 1


if __name__ == "__main__":
    sys.exit(main())
