"""One launcher for every vendor turn: the box a turn runs in, composed in one place.

A *box* is the user, tree, home, temp folder and wall one vendor turn runs in. Callers judge their source as they
always have, then hand a `Spec`; a `Box` made from it holds the turn's temp folder, its environment, the render
relay's broker its caller passed, and the process it starts with `run()`, and takes all of them down at its end.
The caller's adapter still builds the CLI's argv and reads its stream: what is the vendor's stays the adapter's.

Lifted from the builders' turn code (wharf-runs' agybuild and vendorlib), which both compose through it with no
behaviour change (one-sandbox's S2), then the harness and Orca's terminal (S3), then council's arms (S4): the
Claude and agy arms from council and the Codex arm from harness's research mode, initially on the seatbelt
(`seatbelt()`: the box shared to the arm's user, its CLI staged, the proxy its one door, the profile written and
probed, the arm's environment) and started under it (`wrap()`). An arm's no-model CLI starts (a listing: `claude mcp
list`, `codex features list`, `codex login status`) go through `listing()`. S6 adds Codex's own wall for arms whose
host has a held vendor verdict; the proxy, scratch home and withdrawal stay the same on either wall.

The core imports nothing above it (regatta, then wharf, then wharf-runs): the relay is wharf-runs', so its caller
passes the broker as a factory, and a caller without one renders nothing. The core's fence (fence.py, beside this
file) stays the library a box is made from; a caller that holds its own instance of it passes it, so a suite that
stands in for the fence reaches the box too.

Stdlib, Python 3.9.
"""
import contextlib
import dataclasses
import json
import os
import re
import shutil
import shlex
import signal
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from typing import Any, Callable, List, Optional, Sequence, Tuple

CLIS = ("codex", "agy", "claude")
TREES = ("worktree", "copy", "clone")   # a worktree a build commits in; a git-made copy of one commit (a council
#                                         arm's); a throwaway clone with no remote (a remedy run's and its judge's)
WALLS = ("vendor", "seatbelt", "writes")   # the vendor's sandbox on its commands; ours over the whole CLI
#                                         (fence.profile); writes under the box's own folders alone (write_wall)
DOORS = (None, "proxy")             # no door (a command has no network); our proxy the one door (fence.Proxy)
LOGINS = ("kept", "withdrawn")      # the login kept for the turn; withdrawn at the CLI's first vendor request
RUNNER_ROAD = "-"                   # a user meaning "the runner's own road here" (fence.RUNNER_ROAD's word)
USER_NAME = re.compile(r"^[a-z_][a-z0-9_.-]{0,31}$")   # fence.USER_NAME's rule
DEPTH_KEYS = ("DISPATCH_DEPTH", "DISPATCH_MAX_DEPTH")   # the depth a turn keeps: harness and dispatch stop a chain by it
RELAY_KEYS = ("KEEL_CHROME", "CHROME", "REGATTA_RENDER_DIR", "REGATTA_RENDER_WAIT")
TURN_MARK = "vendor-build"          # REGATTA_UNATTENDED and CLAUDE_UNATTENDED for every builder turn
STOP_WAIT = 10                      # s a stopped turn's process has to end after TERM before KILL


def _load_source(name, path):
    """The core's common.load_source, copied for a file that runs without the core: load_module() without
    load_module(), which Python 3.15 removed. The core's check holds the two bodies equal (tests/load_source.py)."""
    import importlib.machinery
    import importlib.util
    import sys
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_file_location(name, str(path), loader=loader)
    mod = sys.modules.get(name)
    fresh = mod is None
    if fresh:
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
    else:
        mod.__spec__, mod.__file__, mod.__loader__ = spec, spec.origin, loader
        if spec.cached is not None:
            mod.__cached__ = spec.cached
    try:
        loader.exec_module(mod)  # cq: path-load the loader itself
    except BaseException:  # cq: broad-except re-raised, a fresh entry dropped first
        if fresh:
            sys.modules.pop(name, None)
        raise
    return sys.modules[name]


class Refused(RuntimeError):
    """A Spec the table refuses, or a part of a box not built here yet: nothing was started."""


@dataclass(frozen=True)
class Spec:
    """What one vendor turn's box is made of. The defaults are a build's (the builders' column of the doc's table):
    a worktree, the caller's own user, the vendor's wall, no door, the login kept.

    cli        codex, agy or claude.
    tree       the folder the turn runs in (its cwd).
    tree_kind  worktree, copy (a git-made copy of one commit), or clone (a throwaway clone with no remote,
               made `--no-hardlinks` or `--shared`: a plain local clone's objects are the source's own files, so the box
               refuses a clone holding a file with a second link).
    user       None: the caller's own user; a user name: that macOS user through sudo; RUNNER_ROAD: the runner's road.
    wall       vendor, seatbelt, or writes (a clone's: every process of the turn writes under TREE and the turn's
               temp folder alone; it bounds no read and no network).
    door       None, or proxy.
    login      kept, or withdrawn.
    review     a read-only turn: no relay (a review renders nothing) and, on agy's road, no temp folder of its own.
    broker     the render relay's broker as a factory, broker(folder, roots) -> a context manager whose value has
               env(): the variables that point the turn at the relay. FOLDER is the broker's own, made in the
               turn's temp folder; ROOTS, what it may read (render()'s). None renders nothing.
    temp       the prefix of the turn's own temp folder (its TMPDIR); None keeps the caller's.
    temp_parent the caller's scratch root, or None for the system's temp root.
    """
    cli: str
    tree: str
    tree_kind: str = "worktree"
    user: Optional[str] = None
    wall: str = "vendor"
    door: Optional[str] = None
    login: str = "kept"
    review: bool = False
    broker: Optional[Callable[[str, Any], Any]] = None
    temp: Optional[str] = "vendor-turn."
    temp_parent: Optional[str] = None


# The refusal table: each row a test of a Spec (and the platform) and why it refuses, read in order, the first that
# holds answers. Every caller meets the same table, so a launcher that would put a turn where no wall holds it is
# refused here, not in each caller's own words.
REFUSALS = (
    (lambda s, p: s.cli not in CLIS, "no CLI the box knows: %(cli)r"),
    (lambda s, p: s.tree_kind not in TREES, "no tree kind the box knows: %(tree_kind)r"),
    (lambda s, p: s.wall not in WALLS, "no wall the box knows: %(wall)r"),
    (lambda s, p: s.door not in DOORS, "no door the box knows: %(door)r"),
    (lambda s, p: s.login not in LOGINS, "no login road the box knows: %(login)r"),
    (lambda s, p: not isinstance(s.tree, str) or not s.tree, "a box needs the folder its turn runs in"),
    (lambda s, p: s.user is not None and s.user != RUNNER_ROAD and not USER_NAME.match(str(s.user)),
     "not a user name: %(user)r"),
    # Claude has no build: its turn runs on a copy of one commit, never in a worktree it could commit in
    (lambda s, p: s.cli == "claude" and s.tree_kind == "worktree", "a Claude turn never runs on a worktree"),
    # a Claude or agy arm (a copy tree) runs on the seatbelt: S1's live turns found neither CLI's own sandbox holds
    (lambda s, p: s.cli in ("claude", "agy") and s.tree_kind == "copy" and s.wall != "seatbelt",
     "a Claude or agy arm runs on the seatbelt (S1: its own wall did not hold)"),
    # any arm, Codex's included (S6's, on its own wall): the proxy its door and its login withdrawn, on either wall (R4)
    (lambda s, p: s.tree_kind == "copy" and (s.door != "proxy" or s.login != "withdrawn"),
     "an arm's door is the proxy and its login withdrawn, on either wall (R4)"),
    (lambda s, p: s.wall == "seatbelt" and p != "darwin", "the seatbelt is macOS's: no seatbelt on %(platform)s"),
    # queue-no-eat S11: a remedy run merges in a throwaway clone and may write nowhere else, whichever CLI it is
    (lambda s, p: (s.tree_kind == "clone") != (s.wall == "writes"), "a clone runs behind the writes wall, and nothing else does"),
    (lambda s, p: s.wall == "writes" and p != "darwin" and not p.startswith("linux"), "no writes wall on %(platform)s"),
    (lambda s, p: s.wall == "writes" and (s.user is not None or s.door is not None or s.broker is not None or not s.temp),
     "a clone's turn is the caller's own user, with a temp folder of its own, no door and no relay"),
    (lambda s, p: s.broker is not None and (s.user == RUNNER_ROAD or (s.tree_kind == "copy" and not s.user)),
     "no render relay on the runner's road"),
    (lambda s, p: s.broker is not None and s.review, "a review renders nothing: no relay"),
    (lambda s, p: s.broker is not None and s.wall != "seatbelt" and s.tree_kind != "copy" and not s.temp,
     "a relay needs the turn's own temp folder"),
    # the login is withdrawn at the proxy, on the CLI's first request through it: no door, nothing to withdraw at
    (lambda s, p: s.login == "withdrawn" and s.door != "proxy", "a login is withdrawn at the proxy: no door, no withdrawal"),
)

# What this file builds today. A row here is a part a later step brings into the box; until then a Spec that asks
# for it is refused, never run without it. Every part is built since S4 (the arms' copy, seatbelt, proxy and
# withdrawn login): the table stays for the next.
NOT_BUILT = ()


def refusal(spec, platform=None):
    """Why SPEC is refused, or None: the table's first row that holds (PLATFORM: sys.platform's word by default)."""
    p = sys.platform if platform is None else platform
    if not isinstance(spec, Spec):
        return "not a box's Spec: %r" % type(spec).__name__
    fields = dict(vars(spec), platform=p)
    for test, why in REFUSALS:
        if test(spec, p):
            return why % fields
    for test, part in NOT_BUILT:
        if test(spec):
            return "%s is not built into the box yet" % part
    return None


def _fence():
    """The core's fence beside this file, loaded as codex's adapter loads it (a module of its own per call)."""
    return _load_source("fence", os.path.join(os.path.dirname(os.path.abspath(__file__)), "fence.py"))


# The writes wall on Linux: Landlock, which a process puts on itself and no child can take off. Run as `python3 -I -c`
# ahead of the CLI. Every right that makes, changes, moves or removes a file is refused but under the folders given
# (and the null devices); a kernel without Landlock, or any call that fails, ends it before the CLI starts. Rights: bits
# 1 write, 4-12 remove and make, 13 refer (ABI 2: until then a move between folders is refused everywhere), 14 truncate
# (ABI 3, kernel 6.2: an older kernel would leave truncate(2) open, so it is refused as no wall).
_LANDLOCK = """\
import ctypes, json, os, struct, sys
roots, argv = json.loads(sys.argv[1]), sys.argv[2:]
libc = ctypes.CDLL(None, use_errno=True)
def call(n, *a):
    r = libc.syscall(ctypes.c_long(n), *a)
    if r < 0:
        sys.exit("writes wall: landlock call %d: %s" % (n, os.strerror(ctypes.get_errno())))
    return r
abi = call(444, None, ctypes.c_size_t(0), ctypes.c_uint32(1))
if abi < 3:
    sys.exit("writes wall: this kernel's landlock (ABI %d) does not hold a truncate" % abi)
on_file = 1 << 1 | 1 << 14
every = on_file | sum(1 << i for i in range(4, 14))
rules = call(444, ctypes.create_string_buffer(struct.pack("=Q", every)), ctypes.c_size_t(8), ctypes.c_uint32(0))
for r in roots + ["/dev/null", "/dev/zero", "/dev/tty", "/dev/random", "/dev/urandom", "/dev/shm", "/dev/ptmx", "/dev/pts"]:
    try:
        fd = os.open(r, os.O_PATH | os.O_CLOEXEC)
    except OSError as e:
        if r in roots:
            sys.exit("writes wall: %s: %s" % (r, e.strerror))
        continue
    rule = struct.pack("=Qi", every if os.path.isdir(r) else on_file, fd)
    call(445, ctypes.c_int(rules), ctypes.c_int(1), ctypes.create_string_buffer(rule), ctypes.c_uint32(0))
    os.close(fd)
if libc.prctl(38, 1, 0, 0, 0):
    sys.exit("writes wall: no_new_privs: " + os.strerror(ctypes.get_errno()))
call(446, ctypes.c_int(rules), ctypes.c_uint32(0))
os.close(rules)
os.execvp(argv[0], argv)
"""


def write_wall(argv: Sequence[str], roots: Sequence[str], platform: Optional[str] = None) -> List[str]:
    """ARGV behind the writes wall: it and every process it starts may make, change, move or remove files under ROOTS
    (real folders) and nowhere else by path, save the device nodes a shell writes to (`/dev/null`, a tty, `/dev/fd`, a
    pty: `/dev/ptmx` and the pty folder) and, on Linux, `/dev/shm`, the login's shared tmpfs, opened whole for POSIX
    semaphores: a file there with a second hard link outside is written outside too (Box refuses such a clone). Reads
    and the network are not bounded, nor on Linux a file's mode, owner, times and xattrs (Landlock handles none of
    them; macOS's file-write* bounds them, probed on 27.2.1), so a process outside the wall
    that answers on a socket may still write for it. Fails closed: where the wall cannot be raised the command exits non-zero and ARGV never starts (write_wall_why says so ahead)."""
    p = sys.platform if platform is None else platform
    real = [os.path.realpath(str(r)) for r in roots]
    if not real or any(r == "/" or not os.path.isdir(r) for r in real):
        raise Refused("vendorbox: the writes wall needs real folders, never the whole disk: %r" % (list(roots),))
    if p == "darwin":
        # of /dev the nodes fence.py's DEV_RULES opens (S14's second review: `>/dev/stderr`, `/dev/fd/N` and a pty
        # were refused, so a check writing that way held a correct merge); Linux adds /dev/shm (a semaphore's)
        under = " ".join("(subpath %s)" % json.dumps(r, ensure_ascii=False) for r in real)
        # /dev/fd/N (and /dev/stdout, /dev/stderr, which resolve to it) reopens a descriptor the process already
        # holds (fd(4)), so it grants no new file; without it `> /dev/stderr` and bash's >(…) fail inside the wall
        # (probed on macOS 27.2.1; a file opened read-only outside still cannot be reopened for write through it).
        return ["/usr/bin/sandbox-exec", "-p", "(version 1)(allow default)(deny file-write*)(allow file-write* %s "
                '(literal "/dev/null") (literal "/dev/zero") (literal "/dev/tty") (literal "/dev/dtracehelper") '
                '(literal "/dev/random") (literal "/dev/urandom") (literal "/dev/ptmx") (subpath "/dev/fd"))'
                '(allow file-write* (require-all (regex #"^/dev/ttys[0-9]+$") (extension "com.apple.sandbox.pty")))'
                % under, *argv]
    if p.startswith("linux"):
        return [sys.executable, "-I", "-c", _LANDLOCK, json.dumps(real), *argv]
    raise Refused("vendorbox: no writes wall on %s" % p)


def exec_deny(argv: Sequence[str], paths: Sequence[str], platform: Optional[str] = None) -> List[str]:
    """ARGV with the exec of each of PATHS (absolute paths to Mach-O binaries; macOS seatbelt's `process-exec`
    checks the executable image, not a `#!` script whose interpreter is exec'd) refused to it and every process it
    starts (EPERM at the exec); reads, writes and the network are not bounded. macOS's seatbelt only: elsewhere
    Refused. lighthouse's `account` runs a moved-HOME agy probe this way with /usr/bin/security denied: that HOME
    has no login keychain, so a token refresh through the security CLI would raise SecurityAgent on the owner's
    screen, and agy takes its file token store instead. Probed on macOS 27.2: the profile compiles and the exec
    fails "Operation not permitted"."""
    p = sys.platform if platform is None else platform
    if p != "darwin":
        raise Refused("vendorbox: no exec wall on %s" % p)
    if isinstance(paths, (str, bytes)):
        raise Refused("vendorbox: the exec wall needs a sequence of absolute paths: %r" % (paths,))
    try:
        items = iter(paths)
    except TypeError as e:
        raise Refused("vendorbox: the exec wall needs a sequence of absolute paths: %r" % (paths,)) from e
    real = []
    for x in items:
        if not isinstance(x, (str, os.PathLike)):
            raise Refused("vendorbox: the exec wall needs absolute paths: %r" % (x,))
        s = os.fspath(x)
        if isinstance(s, bytes) or not s or any(ord(c) < 32 or ord(c) == 127 for c in s) or not os.path.isabs(s):
            raise Refused("vendorbox: the exec wall needs absolute paths: %r" % (x,))
        try:
            r = os.path.realpath(s)
        except (OSError, ValueError) as e:
            raise Refused("vendorbox: the exec wall path does not resolve (%s): %r" % (e, s)) from e
        if r == "/" or any(ord(c) < 32 or ord(c) == 127 for c in r):
            raise Refused("vendorbox: the exec wall needs file paths, never / or control chars: %r" % (x,))
        if r not in real:
            real.append(r)
    if not real:
        raise Refused("vendorbox: the exec wall needs absolute paths: %r" % (real,))
    deny = " ".join("(literal %s)" % json.dumps(r, ensure_ascii=False) for r in real)
    return ["/usr/bin/sandbox-exec", "-p", "(version 1)(allow default)(deny process-exec %s)" % deny, *argv]


def _second_link(tree: str) -> Optional[str]:
    """The first file under TREE with a hard link outside it, or None: its link count past the names the walk found
    for its inode (S14: two names of one file inside the clone, as a resolver's own `ln` makes, are no way out, and a
    judge or check box entered after that turn must not refuse them). A folder that does not list raises OSError."""
    def stop(e: OSError) -> None:
        raise e
    seen: dict = {}   # (dev, inode) -> [its first path, its link count, the names found]
    for folder, _, names in os.walk(tree, onerror=stop):
        for n in names:
            p = os.path.join(folder, n)
            st = os.lstat(p)
            if st.st_nlink > 1:
                seen.setdefault((st.st_dev, st.st_ino), [p, st.st_nlink, 0])[2] += 1
    return next((p for p, links, found in seen.values() if links > found), None)


def write_wall_why() -> str:
    """Why the writes wall does not hold on this host, or "": a write inside it must land and one beside it must not."""
    with tempfile.TemporaryDirectory(prefix="writes-wall.") as t:
        box, out = os.path.join(t, "in"), os.path.join(t, "out")
        os.mkdir(box)
        try:
            r = subprocess.run(write_wall(["/bin/sh", "-c", 'echo x > "$1/f" || exit 7; echo x > "$2" 2>/dev/null; exit 0',
                                           "sh", box, out], [box]),
                               capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)
        except (OSError, subprocess.TimeoutExpired, Refused) as e:
            return "the writes wall did not start (%s)" % (str(e) or type(e).__name__)[:160]
        if r.returncode or not os.path.exists(os.path.join(box, "f")):
            return "the writes wall did not start (%s)" % ((r.stderr or "").strip()[-160:] or "exit %d" % r.returncode)
        return "the writes wall let a write out" if os.path.exists(out) else ""


def listing(argv: Sequence[str], env: Optional[dict], cwd: Optional[str] = None, timeout: float = 60,
            fds: Sequence[int] = (), both: bool = False) -> Tuple[Optional[str], Optional[str]]:
    """A vendor CLI's no-model listing (`claude mcp list`, `codex features list`, `codex login status`), started
    outside every arm with ENV, in CWD, with FDS passed (a login's pipe ENV names), stdin closed: (its stdout, None)
    when it exits 0 (BOTH: stdout, then stderr, for a CLI that answers on stderr), else (None, why), never raising.
    fence's own listing reads the same way (fence._listing), and a why says the same words."""
    try:
        r = subprocess.run(list(argv), capture_output=True, text=True, env=env, cwd=cwd, stdin=subprocess.DEVNULL,
                           timeout=timeout, pass_fds=tuple(fds))
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, "`%s` did not answer (%s)" % (" ".join(argv[-3:]), type(e).__name__)
    if r.returncode:
        tail = ((r.stderr or r.stdout) or "").strip().splitlines()
        return None, "`%s` exit %d%s" % (" ".join(argv[-3:]), r.returncode, ": %s" % tail[-1][:160] if tail else "")
    return ((r.stdout or "") + (r.stderr or "")) if both else r.stdout, None


def turn_env(base, *, drop=(), add=None, mark=TURN_MARK, worktree=None, keep_dispatch=False):
    """A turn's environment from BASE (the caller's): no fired job's or dispatch session's identity (every
    DISPATCH_ key but the depth), none of DROP; then ADD, the unattended marker under both names, and the worktree
    the turn's guards judge (REGATTA_WORKTREE), in that order, each over the one before. KEEP_DISPATCH preserves the
    harness's existing dispatch environment; its adapter still strips the keys its CLI must not inherit."""
    env = dict(base)
    for k in list(env):
        if (not keep_dispatch and k.startswith("DISPATCH_") and k not in DEPTH_KEYS) or k in drop or k in RELAY_KEYS:
            env.pop(k, None)
    env.update(add or {})
    if mark:
        env.update(REGATTA_UNATTENDED=mark, CLAUDE_UNATTENDED=mark)
    if worktree is not None:
        env["REGATTA_WORKTREE"] = str(worktree)
    return env


@contextlib.contextmanager
def home(prefix, drop, parent=None):
    """A folder for a home that outlives one turn (agy's builder keeps its conversation there between turns): made
    with PREFIX under PARENT (the caller's temp root by default), yielded, and handed to DROP at the end however the
    caller's work ends (fence.drop_box: a per-run keychain out of securityd's list, then the folder). The caller makes
    what goes in it, by its own CLI's rule."""
    box = tempfile.mkdtemp(prefix=prefix, dir=parent)
    try:
        yield box
    finally:
        drop(box)


def _rmtree(path):
    """PATH removed by rmtree's own walk, which works through open folder handles (where the platform has them) and
    follows no link; what will not go (a folder the turn made unreadable, a file it made immutable) is left, and
    nothing raises: a turn's end never hides its answer behind its temp folder's.

    Never a mode or a flag changed on the way. The folder is the turn's, and the launcher runs outside every wall: a
    chmod by path follows a hard link the turn left to a file outside (it is the same inode), and a path re-entered
    after a chmod follows a folder swapped for a link meanwhile by a process the turn left running (both shown in the
    build review, against a handler that made folders writable as tempfile's does). This is agy's old cleanup
    (`shutil.rmtree(ttmp, True)`) for every turn; a Codex turn's leftover of that kind now stays in the launcher's
    temp root where tempfile's cleanup forced it out (and could raise over the turn's answer)."""
    shutil.rmtree(path, ignore_errors=True)


class Box:
    """One vendor turn's box, from a Spec the table passes. Used as a context manager:

        with Box(spec) as box:
            env = box.environ(caller_env, worktree=wt)   # TMPDIR is box.temp, the relay's variables added
            p = box.run(argv, env=env, stdin=PIPE, ...)
            ...
            box.stop(p)

    Entering makes the turn's temp folder; render() starts the caller's broker in it; leaving stops the broker,
    then removes the folder (in that order: a render copied out late would land in a folder already gone). close()
    is the same end, callable early by a caller that must read the tree only once the broker is down."""

    def __init__(self, spec, fence=None, platform=None):
        why = refusal(spec, platform)
        if why:
            raise Refused("vendorbox: %s" % why)
        self.spec = spec
        self.temp = None
        self._fence = fence
        self._stack = contextlib.ExitStack()
        self._relay_env = {}
        self._broker = None
        # the seatbelt's parts, once seatbelt() raised them: the CLI's real path, the proxy (kept past close(), so its
        # decisions still read), its port, the profile's path, and the arm's environment
        self.real = self.proxy = self.port = self.profile = self.arm_env = None
        self.ports = ()   # the arm's own localhost ports (fence.claim_ports), on the seatbelt alone
        self._no_ports, self._ports_left = "Codex's own wall opens localhost whole or not at all", []
        self.rows = []
        self.fallback = []

    @property
    def relay_env(self) -> dict:
        """Render relay environment variables set for this box (empty when no relay runs)."""
        return dict(self._relay_env)

    @property
    def ports_env(self) -> dict:
        """What names the arm's own ports to it (fence.ports_env), for a CLI whose shell drops arm_env (Codex's)."""
        return self.fence.ports_env(self.ports)

    def ports_record(self) -> dict:
        """The arm's own ports as its record keeps them, read after close(): OWN; WHY it had none, else None; LEFT, those
        a server of the arm's may still answer on, as it could not be ended."""
        return {"own": list(self.ports), "why": None if self.ports else self._no_ports, "left": list(self._ports_left)}

    @property
    def fence(self):
        if self._fence is None:
            self._fence = _fence()
        return self._fence

    def __enter__(self):
        try:
            try:
                linked = _second_link(str(self.spec.tree)) if self.spec.tree_kind == "clone" else None
            except OSError as e:   # a folder the walk cannot list hides what it holds: no box over it
                raise Refused("vendorbox: the clone does not list whole (%s)" % (e.strerror or e)) from e
            if linked:
                raise Refused("vendorbox: a file of the clone has a second link, which the writes wall cannot keep in "
                              "(clone with --no-hardlinks): %s" % linked)
            if self.spec.temp:
                self.temp = tempfile.mkdtemp(prefix=self.spec.temp, dir=self.spec.temp_parent)
                self._stack.callback(_rmtree, self.temp)
        except BaseException:
            self.close()
            raise
        return self

    def __exit__(self, *exc):
        self.close()
        return False

    def render(self, prefix="regatta-render.", roots=None):
        """The caller's broker started in a folder of its own inside the turn's temp folder (never under the git
        dir, whose --add-dir is the clone's whole common dir, so a sibling turn of the same clone could drive this
        one's broker), and the variables that point the turn at it; {} where the Spec has no broker. ROOTS, the
        broker's second argument, a list of the folders it may read: [the turn's temp folder] by default. Raises
        what the broker raises."""
        if self.spec.broker is None:
            return {}
        if not self.temp:
            raise Refused("vendorbox: a relay needs the turn's own temp folder")
        folder = tempfile.mkdtemp(prefix=prefix, dir=self.temp)
        roots = [self.temp] if roots is None else list(roots)   # a list, never a path a broker would iterate by letter
        self._broker = self._stack.enter_context(self.spec.broker(folder, roots))
        self._relay_env = dict(self._broker.env())
        return dict(self._relay_env)

    def environ(self, base, *, drop=(), add=None, mark=TURN_MARK, worktree=None, keep_dispatch=False):
        """The turn's environment: turn_env over BASE, then TMPDIR (the box's own temp folder, where it has one)
        and the relay's variables (render() first)."""
        env = turn_env(base, drop=drop, add=add, mark=mark, worktree=worktree, keep_dispatch=keep_dispatch)
        if self.temp:
            env["TMPDIR"] = self.temp
        env.update(self._relay_env)
        return env

    def disown(self):
        """Give cleanup to a forked wrapper, or to a terminal after it accepted command(). The fork keeps its own
        copy of the stack; the terminal supervises its CLI and removes the scratch at exit. Before acceptance the
        caller still owns the box and closes it on failure. Never disown a broker: it lives in this process."""
        if self.spec.broker is not None:
            raise Refused("vendorbox: a running broker cannot be handed to another process")
        self._stack.pop_all()
        self.temp = None

    def command(self, argv, *, drop=(), add=None, relay=None):
        """A shell command for a terminal, whose supervisor waits for the CLI and removes the scratch at exit
        (normal, failed exec, HUP, INT or TERM). The caller closes on registration failure and disowns only after
        the terminal accepts it. Environment deltas, not the launcher's whole environment: the terminal keeps its
        own PATH, HOME and terminal identity. The adapter still supplies the vendor's argv and wall. RELAY, when
        given, is the `renderrelay serve` argv started in its own session before the CLI and stopped before cleanup.

        This road is the caller's own user, without an in-process broker; those lifetimes cannot be handed to a
        terminal. The runner is embedded so a terminal needs no later read of this checkout. Its command is one line."""
        self._bare_refused("a terminal")
        if self.spec.user not in (None, RUNNER_ROAD) or self.spec.broker is not None:
            raise Refused("vendorbox: a terminal needs the caller's user and no broker")
        if self.spec.temp and not self.temp:
            raise Refused("vendorbox: enter the box before making its terminal command")
        env = ["env"]
        for key in drop:
            env += ["-u", key]
        values = dict(add or {})
        if self.temp:
            values["TMPDIR"] = self.temp
        env += ["%s=%s" % kv for kv in values.items()]
        import json
        drop_relay = [] if relay else [k for k in RELAY_KEYS if k not in values]
        relay_arg = json.dumps(list(relay)) if relay else (json.dumps({"drop": drop_relay}) if drop_relay else "")
        cmd = env + [sys.executable, "-I", "-c", "exec(%r)" % _TERMINAL_RUNNER,
                     self.temp or "", self.spec.tree, relay_arg] + list(argv)
        return " ".join(shlex.quote(str(c)) for c in cmd)

    def _bare_refused(self, road):
        """Refuse ROAD (run() or a terminal), which starts its argv bare, for a Spec that asks for an arm's parts: the
        seatbelt, the proxy and a withdrawn login are raised by seatbelt() and put on the argv by wrap(), and the
        caller's own launcher starts it (council's run_cli, harness research's wrapper). Never run without them."""
        if self.spec.wall == "writes" and road != "run()":
            raise Refused("vendorbox: %s starts its argv bare: the writes wall goes through run()" % road)
        parts = [w for w, on in (("the seatbelt", self.spec.wall == "seatbelt"), ("the proxy", self.spec.door == "proxy"),
                                 ("a withdrawn login", self.spec.login == "withdrawn")) if on]
        if parts:
            raise Refused("vendorbox: %s starts its argv bare: %s go through seatbelt() and wrap(), never this road"
                          % (road, ", ".join(parts)))

    def _own_user(self) -> Optional[str]:
        """The macOS user the turn runs as, or None for the caller's own (the runner's road, `-`, included)."""
        return None if self.spec.user in (None, RUNNER_ROAD) else self.spec.user

    def _vendor_probe(self, root, arm, reads, ro, user, home_env, extra, research, vendor_rows):
        """The vendor wall's rows and its probe's road, composed before the probe: (bad, probe_kw, inside_from), BAD
        a list once the rows did not compose, else None for the probe to judge."""
        f, cli, bad, inside_from = self.fence, self.spec.cli, None, []
        net = "permissions.regatta-fence.network."
        domains = {"*": "allow"} if research else {host: "allow" for host in f.VENDOR_HOSTS["codex"]}
        network = ["--enable", "network_proxy", "-c", net + "enabled=true", "-c",
                      net + "domains=" + "{" + ", ".join('%s="allow"' % json.dumps(h) for h in domains) + "}",
                      "-c", net + "allow_upstream_proxy=true"]
        def prepare(closed):
            self.rows = f.codex_arm_rows(base_rows, root, reads=[reads], ro=ro, closed=closed) + network
            f.codex_policy(self.rows)   # the probe must pin the very policy the turn uses
            self.profile = f.write_profile(os.path.join(arm, "arm.rows.json"), json.dumps(self.rows))
            if user:
                f.let_read(self.profile, user)
        try:
            base_rows = vendor_rows()
            prepare([])
        except (OSError, f.FenceError) as e:
            # the builders' walk stalled (FenceStalled is an OSError) or the rows would not compose: the vendor
            # wall is unproven, as a failed probe line is, so seatbelt's fallback judges it (the build review's round 1)
            bad = ["the vendor rows: %s" % e]
        # the probe's own environment: self.arm_env is set only once a wall holds, so wrap() refuses after a refusal
        probe_env = f.arm_env(cli, root, self.port, home_env, extra=extra, path_first=reads, user=user)
        def command(argv, as_user, env):
            cmd = [self.real, "sandbox"] + self.rows + ["--"] + list(argv)
            return f.sudo_as(as_user, cmd, env) if as_user else cmd
        # Before authentication, F7 keeps research closed. A refused CONNECT checks the chain without a
        # vendor request or withdrawal; it proves the chain to our proxy only on research (seatbelt checks the
        # decision): off research, Codex's own allowlist answers the same 403 (S1 p8, case C). The monthly fences
        # turn verifies web 200 after authentication. curl reports a rejected tunnel as exit 56, http_connect
        # 403, http_code 000 (S1 p8).
        door = ('connect=$(curl -sS -m 8 -o /dev/null -w "%{http_connect}" https://example.com/); '
                'rc=$?; test "$rc" -eq 56 && test "$connect" = 403')
        probe_kw = dict(command=command, environment=probe_env, door=door, prepare=prepare,
                        before_inside=lambda: inside_from.append(len(self.proxy.decisions)))
        return bad, probe_kw, inside_from

    def _write_seatbelt(self, root, arm, reads, ro, user):
        """The seatbelt's profile over ROOT, readable to USER, with the arm's own ports claimed for the box's life. A
        review reads and answers, so it gets none; the vendor wall (Codex's own) cannot name one port of localhost, its
        one switch, `allow_local_binding`, opening them all (codex-cli 0.170.0's `(remote ip "localhost:*")`), so a turn
        there gets none either, and they are claimed here, where a turn that falls back from it arrives."""
        f = self.fence
        claims = [] if self.spec.review else f.claim_ports()
        for s in claims:
            self._stack.callback(s.close)
        self._no_ports = "a review or a read builds nothing" if self.spec.review else "every port of the pool was taken"
        self.ports = tuple(s.getsockname()[1] for s in claims)
        self.profile = f.write_profile(os.path.join(arm, "arm.sb"), f.profile(root, self.port, reads=[reads], ro=ro,
                                                                              own=self.ports))
        if claims:
            self._stack.callback(self._end_servers, user)   # after the claims' close, so it runs before them
        if user:
            f.let_read(self.profile, user)

    def _end_servers(self, user):
        """What the arm left listening on its own ports, ended while they are still claimed (fence.end_servers); only
        once the wall held, as until then no arm ran and a listener there is another service's. A port that could not be
        freed is said, and kept for the record."""
        if self.arm_env is None:
            return
        self._ports_left = list(self.fence.end_servers(self.ports, user))
        if self._ports_left:
            sys.stderr.write("vendorbox: a server the arm left on port %s could not be ended: it answers whoever holds "
                             "the port next\n" % ", ".join(str(p) for p in self._ports_left))

    def seatbelt(self, root: str, arm: str, binary: str, home_env: dict, *, ro: Sequence[str] = (),
                 extra: Optional[dict] = None, research: bool = False, on_vendor: Optional[Callable[..., Any]] = None,
                 trigger: Optional[Sequence[str]] = None, top: Optional[str] = None,
                 vendor_rows: Optional[Callable[..., List[str]]] = None, fallback: bool = False) -> dict:
        """An arm's wall over ROOT, the box its copy and scratch home sit in (the folder the profile writes under),
        raised in the order council's arms always ran it, and the arm's environment returned. ARM: the caller's arm
        dir beside the box, where the profile and the proxy's log are written (the caller's, never the arm's to
        write). BINARY: the CLI the arm starts. HOME_ENV, EXTRA: fence.arm_env's. RO: paths in the box the arm may not
        write. RESEARCH: the proxy admits any public host once the login is withdrawn. ON_VENDOR: called at the CLI's
        first allowed vendor connection (the login's withdrawal, F7); TRIGGER the hosts that count, None for every
        vendor host. TOP: the run dir, up to which the arm's user is opened a way (ARM by default).

        On the arm's own user (the Spec's), the box is shared to it by ACL and the CLI staged beside ARM
        (fence.share_box, fence.stage_install); else the CLI is read from its install. Then the proxy (stopped at the
        box's end, however it ends), the profile over ROOT with the CLI's install the one read added, made readable
        to the user, and the start probe on it (F4), which fails closed: a probe that does not hold raises
        fence.FenceError("the seatbelt does not hold: …"), its lines on the error's `probe`; any other failure raises
        what the fence raised. The proxy is up before anything the arm starts, so the withdrawal sees the CLI's first
        request whatever the caller runs first."""
        vendor = self.spec.wall == "vendor" and self.spec.cli == "codex" and vendor_rows is not None
        if (self.spec.wall != "seatbelt" and not vendor) or self.spec.door != "proxy":
            raise Refused("vendorbox: a seatbelt needs a Spec with the seatbelt wall and the proxy door")
        if self.proxy is not None:
            raise Refused("vendorbox: one seatbelt per box")
        f, cli, user = self.fence, self.spec.cli, self._own_user()
        if self.spec.broker is not None and not user:
            raise Refused("vendorbox: no render relay on the runner's road")
        broker_ctx = self.spec.broker(root, arm, user, f) if self.spec.broker is not None else None
        if broker_ctx is not None:
            ro = list(ro) + list(broker_ctx.stage())
        if user:
            f.share_box(root, user, ro, top=top or arm)
            self.real, reads = f.stage_install(binary, arm, user)
        else:
            self.real, reads = f.install_of(binary)
        self.proxy = f.Proxy(f.VENDOR_HOSTS[cli], research=research, log=os.path.join(arm, "proxy.jsonl"),
                             on_vendor=on_vendor, trigger=trigger)
        self.port = self.proxy.start()
        self._stack.callback(self.proxy.stop)
        probe_kw, inside_from, bad = {}, [], None
        if vendor:
            bad, probe_kw, inside_from = self._vendor_probe(root, arm, reads, ro, user, home_env, extra, research,
                                                            vendor_rows)
            if user and bad is None:
                f.let_read(self.profile, user)
        else:
            self._write_seatbelt(root, arm, reads, ro, user)
        if bad is None:
            bad = f.probe(self.profile, root, self.port, ro=ro, holders=f.stand_in_holders(binary, cli), user=user,
                          own=self.ports, **probe_kw)
        if vendor and research and (not inside_from or not any(x.get("host") == "example.com" and x.get("ok") is False
                                          and "research opens only once" in (x.get("why") or "")
                                          for x in self.proxy.decisions[inside_from[0]:])):
            bad = list(bad) + ["the research door did not reach the arm's upstream proxy"]
        if bad and vendor and fallback:
            # No CLI has run, nor has any sign-in host been asked. Keep the same shared files and staged broker;
            # probe the old wall before starting anything. A failed candidate fences turn never takes this road.
            self.fallback = list(bad)
            self.spec = dataclasses.replace(self.spec, wall="seatbelt")
            self.rows = []
            self._write_seatbelt(root, arm, reads, ro, user)
            bad = f.probe(self.profile, root, self.port, ro=ro, holders=f.stand_in_holders(binary, cli), user=user,
                          own=self.ports)
            vendor = False
        if bad:
            self.close()   # the door shut before the refusal reaches the caller, as Fenced shut it
            self.arm_env, self.rows = None, []   # wrap() refuses after a refusal, whichever wall failed
            told = list(bad) + (["the vendor wall before it: %s" % "; ".join(self.fallback)] if self.fallback else [])
            e = f.FenceError("the %s does not hold: %s" % ("vendor wall" if vendor else "seatbelt", "; ".join(told)[:400]))
            e.probe = told
            raise e
        merged_extra = dict(extra or {})
        if broker_ctx is not None:
            broker_ctx.ports = self.ports   # the relay's Chrome reaches these alone (ArmBroker); an older relay reads none
            self._broker = self._stack.enter_context(broker_ctx)
            self._relay_env = dict(self._broker.env())
            merged_extra.update(self._relay_env)
        self.arm_env = f.arm_env(cli, root, self.port, home_env, extra=merged_extra, path_first=reads, user=user,
                                 ports=self.ports)
        return dict(self.arm_env)

    def wrap(self, argv: Sequence[str], pipe: Optional[Tuple[str, bytes]] = None) -> List[str]:
        """ARGV (the CLI's whole command, its binary first) under the box's seatbelt: on the arm's own user through
        sudo from the arm's environment alone (fence.wrap_as), a login handed on a pipe going through fence.pipe_argv
        as sudo closes every inherited descriptor (PIPE: the CLI's variable and the login's bytes, which the caller
        writes to stdin ahead of the prompt); on the runner's road sandbox-exec over ARGV, the caller passing any pipe
        itself. The caller starts it in a session of its own (fence.wrap's rule)."""
        if self.arm_env is None:
            raise Refused("vendorbox: no seatbelt held here (never raised, or its probe refused it): nothing is wrapped")
        f, user = self.fence, self._own_user()
        argv = list(argv)
        if self.spec.wall == "vendor":
            f.codex_policy(argv)
            n = len(self.rows)
            if not n or not any(argv[i:i + n] == self.rows for i in range(len(argv) - n + 1)):
                raise Refused("vendorbox: the vendor wall's argv does not carry the rows its probe held")
            return f.sudo_as(user, argv, self.arm_env) if user else argv
        if user:
            if pipe:
                argv = f.pipe_argv(argv, pipe[0], pipe[1])
            return f.wrap_as(argv, self.profile, user, self.arm_env)
        return f.wrap(argv, self.profile)

    def net(self, cap: int = 100) -> List[dict]:
        """The proxy's decisions as the Receipt reads them (host, port, ok, why), the first CAP; [] with no door."""
        if self.proxy is None:
            return []
        return [{k: v for k, v in x.items() if k in ("host", "port", "ok", "why")} for x in self.proxy.decisions][:cap]

    def run(self, argv, *, env, cwd=None, user=None, group=False, **popen):
        """ARGV started in the box: in the Spec's tree (CWD to override), with ENV, as USER (the Spec's by default).
        GROUP: a process group of its own (start_new_session), stopped whole by stop(); without it stop() reaches
        the process alone, as a Codex build's turn has always been stopped. A USER of its own runs through sudo
        (fence.sudo_as, its environment from nothing but ENV, which then holds no secret: `ps` shows argv to every
        account) and always in a group of its own, which stop() kills as that user. The Popen, POPEN's other
        arguments passed on. A Spec on the seatbelt, the proxy or a withdrawn login is refused (_bare_refused)."""
        self._bare_refused("run()")
        if user is not None and user != self.spec.user:
            # a user given here is judged by the same table as the Spec's (a relay never on the runner's road)
            why = refusal(dataclasses.replace(self.spec, user=user))
            if why:
                raise Refused("vendorbox: %s" % why)
        user = self.spec.user if user is None else user
        if user == RUNNER_ROAD:
            user = None
        if user is not None and not USER_NAME.match(str(user)):
            raise Refused("vendorbox: not a user name: %r" % (user,))
        argv = list(argv)
        if self.spec.wall == "writes":
            if not self.temp:
                raise Refused("vendorbox: enter the box before starting a turn behind the writes wall")
            argv = write_wall(argv, [self.spec.tree, self.temp])
        if user:
            argv, env, group = self.fence.sudo_as(user, argv, env), None, True
        p = subprocess.Popen(argv, cwd=str(cwd if cwd is not None else self.spec.tree), env=env,
                             start_new_session=group, **popen)
        p._vendorbox = (group, user)
        return p

    def stop(self, p, wait=STOP_WAIT):
        """P (from run()) stopped and reaped, whatever is left of it; never raises. In a group: TERM to the group,
        WAIT seconds, then KILL to it, then KILL once more for a tool that outlived the CLI and still holds its
        stdout (as the user first where P runs as one: the runner's killpg reaches the group's sudo alone). Not in
        one: TERM to P while it runs, WAIT seconds, then KILL."""
        group, user = getattr(p, "_vendorbox", (False, None))
        if not group:
            if p.poll() is None:
                with contextlib.suppress(OSError):
                    p.terminate()
                try:
                    p.wait(timeout=wait)
                except subprocess.TimeoutExpired:
                    with contextlib.suppress(OSError):
                        p.kill()
                    p.wait()
            return
        self._killpg(p.pid, signal.SIGTERM, user)
        sent = False
        if p.poll() is None:
            try:
                p.wait(timeout=wait)
            except subprocess.TimeoutExpired:
                sent = self._killpg(p.pid, signal.SIGKILL, user)
                p.wait()
        # the user's KILL once per stop: a killed member not yet reaped still reads as the group's (a sudo saved)
        self._killpg(p.pid, signal.SIGKILL, None if sent else user)

    def _killpg(self, pgid, sig, user):
        """SIG to group PGID; a KILL as USER first while the group has a member. Whether it went as the user."""
        as_user = bool(user and sig == signal.SIGKILL and _group_left(pgid))
        if as_user:
            self.fence.kill_as(user, pgid)
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(pgid, sig)
        return as_user

    def close_fds(self) -> List[int]:
        """Parent sockets and broker pipes a forked research wrapper must close (never keep bound or hold EOF). Not the
        claims on the arm's own ports: the wrapper lives as long as the arm does, so a launcher that died leaves the
        ports held while the arm may still answer on them."""
        fds: List[int] = []
        if self.proxy is not None and getattr(self.proxy, "server", None) is not None:
            try:
                fd = self.proxy.server.fileno()
            except OSError:
                fd = -1
            if fd >= 0:
                fds.append(fd)
        proc = getattr(self._broker, "proc", None) if self._broker is not None else None
        if proc is not None:
            for stream in (proc.stdin, proc.stdout, proc.stderr):
                if stream is not None and not getattr(stream, "closed", True):
                    try:
                        fd = stream.fileno()
                    except OSError:
                        fd = -1
                    if fd >= 0:
                        fds.append(fd)
        return fds

    def close(self):
        """The broker stopped (its renders killed, its folder gone), what the arm left serving on its own ports ended and
        their claims let go, the proxy stopped, then the temp folder removed: what a probe that does not hold ends too.
        Idempotent."""
        stack, self._stack = self._stack, contextlib.ExitStack()
        self._relay_env = {}
        self._broker = None
        try:
            stack.close()
        finally:
            self.temp = None   # gone: never a TMPDIR again


def _group_left(pgid):
    """Whether process group PGID still has a member: signal 0 is ESRCH for an empty group, EPERM where only another
    user's processes are left."""
    try:
        os.killpg(pgid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


# The terminal's supervisor stays outside the vendor's command wall. Like _rmtree, it never changes a mode or
# follows a link to force cleanup. HUP and TERM are forwarded. A terminal's Ctrl-C reaches the whole foreground
# group already: forwarding INT again would send two interrupts to the CLI (often "cancel", then "exit"). A caught
# no-op, rather than SIG_IGN, leaves the child's exec with its normal INT disposition. Reap before removing scratch.
_TERMINAL_RUNNER = """\
import json, os, shutil, signal, subprocess, sys
p = broker = None
pending = []
def forward(sig, frame):
    if p is None:
        pending.append(sig)
    else:
        try:
            p.send_signal(sig)
        except ProcessLookupError:
            pass
signal.signal(signal.SIGINT, lambda *a: None)
for sig in (signal.SIGHUP, signal.SIGTERM):
    signal.signal(sig, forward)
try:
    cfg = json.loads(sys.argv[3]) if sys.argv[3] else None
    if isinstance(cfg, dict):
        for k in cfg.get('drop') or ():
            os.environ.pop(k, None)
    elif cfg:
        try:
            broker = subprocess.Popen(cfg, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=subprocess.DEVNULL, start_new_session=True, text=True)
            broker.stdout.readline()
            broker.stdout.close()
        except OSError:
            broker = None
    p = subprocess.Popen(sys.argv[4:], cwd=sys.argv[2])
    for sig in pending:
        forward(sig, None)
    code = p.wait()
except OSError as e:
    print('vendorbox: could not start terminal: %s' % e, file=sys.stderr)
    code = 127
finally:
    if broker is not None:
        if broker.stdin:
            try:
                broker.stdin.close()
            except OSError:
                pass
        if broker.poll() is None:
            try:
                broker.terminate()
                broker.wait(timeout=10)
            except (OSError, subprocess.TimeoutExpired):
                try:
                    broker.kill()
                    broker.wait(timeout=5)
                except (OSError, subprocess.TimeoutExpired):
                    pass
    if sys.argv[1]:
        shutil.rmtree(sys.argv[1], ignore_errors=True)
sys.exit(code if code >= 0 else 128 - code)
"""
