"""GitHub's folder relay. The staged gh.py is a stdlib client; only the launcher loads broker().

The launcher supplies the record over a private pipe, never from a request or the turn's disk.
Each request runs in a child: gh's lodge changes cwd and signal handlers, which a launcher's thread must not.
"""
import base64
import contextlib
import errno
import json
import os
import secrets
import select
import shutil
import signal
import stat
import subprocess
import sys
import time

RELAY = "REGATTA_GH_RELAY_DIR"
LIMIT = 24 << 20   # 16 MB of stdin and files together, base64-encoded, plus words
REPLY_LIMIT = 48 << 20   # two permitted 16 MB output streams, base64-encoded, plus metadata
RUN_LIMIT = 600   # s one gh call may run
WAIT = 2 * RUN_LIMIT + 30   # s a client waits: a full queue ahead of it, then its own call
# all the worker holds of the launcher's environment: gh hands its own to `--jq`, and the turn must not read the rest
KEEP = ("PATH", "TMPDIR", "LANG", "LC_ALL", "LC_CTYPE", "DBUS_SESSION_BUS_ADDRESS", "XDG_RUNTIME_DIR", "SSL_CERT_FILE", "SSL_CERT_DIR",
        "HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY", "ALL_PROXY", "https_proxy", "http_proxy", "no_proxy", "all_proxy")


class Unsure(Exception):
    """The request had reached the broker: GitHub may have done it, so it is never called refused."""


def plain(folder, name, create=False):
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOCTTY | (os.O_CREAT if create else 0)
    fd = os.open(name, flags, 0o600, dir_fd=folder)
    st = os.fstat(fd)
    if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
        os.close(fd)
        raise ValueError("the relay holds a link or a non-file")
    return fd


def read(folder, name, limit=LIMIT):
    with os.fdopen(plain(folder, name), "rb") as f:
        data = f.read(limit + 1)
    if len(data) > limit:
        raise ValueError("the relay file is too large")
    return json.loads(data)


def stdin_bytes():
    data = bytearray()
    while len(data) <= 16 << 20:
        try:
            part = os.read(0, 65536)
        except BlockingIOError:
            select.select([0], [], [])
            continue
        if not part:
            return bytes(data)
        data.extend(part)
    raise ValueError("stdin is over 16 MB")


def pour(fd, data):
    """All of DATA to FD, blocking or not: None, or the error that cut it. A reader gone is none: gh's own status stands."""
    left = memoryview(data)
    while left:
        try:
            left = left[os.write(fd, left):]
        except BlockingIOError:
            select.select([], [fd], [])
        except OSError as e:
            return None if e.errno in (errno.EPIPE, errno.EBADF) else e
    return None


def client_home(scratch):
    """Where the client of a turn with this SCRATCH folder stands: never in it, since the turn writes there, and so does the
    renderer's broker for it, outside the sandbox. On a Mac beside it. Elsewhere the scratch is in a temp root the fence
    denies whole, and Codex's Linux sandbox opens no read-only folder in one, so under HOME, which the fence walks."""
    real = os.path.realpath(scratch)
    if sys.platform == "darwin":
        return real + ".gh"
    return os.path.join(os.path.realpath(os.path.expanduser("~")), ".rcx", "gh", os.path.basename(real) + ".gh")


def alive(folder):
    try:
        fd = plain(folder, "broker.alive")
    except FileNotFoundError:
        raise ValueError("the GitHub broker did not start, so this turn has no GitHub") from None
    with os.fdopen(fd, "rb") as f:
        if time.time() - os.fstat(f.fileno()).st_mtime > 15:
            raise ValueError("the GitHub broker stopped")


def client(words):
    """Read files inside the sandbox, judge, then send bytes and file slots, never paths for the broker to open."""
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "hooks"))  # cq: path-load the staged policy
    import gh_policy
    verbs, aliases = gh_policy.table()
    path, n = gh_policy.verb(words, verbs, aliases) or ((), 0)
    got = gh_policy.read(words[n:], verbs[path], ("field", "raw-field", "header")) if path else ""
    given = {} if isinstance(got, str) else got[0]
    reads = any(given.get(f) == "-" and (f != "template" or verbs[path][f][1] == "f")
                for f in (*gh_policy.FILE_READS, "input"))
    reads |= path in (("api",), ("workflow", "run")) and any(v.partition("=")[2] == "@-" for v in given.get("field", []))
    reads |= path == ("workflow", "run") and "json" in given
    reads |= path == ("variable", "set") and not {"body", "env-file"} & given.keys() and not os.isatty(0)
    data = stdin_bytes() if reads and not given.get("help") else b""
    repo = os.environ.get("GH_REPO", "")
    files, sent, words, size = {}, [], list(words), len(data)
    for at, (i, a, b) in enumerate(gh_policy.file_words(words)):
        name = words[i][a:b]
        real = os.path.realpath(name)   # a link inside the roots is a file there; one that leaves them the broker refuses
        with os.fdopen(plain(None, real), "rb") as f:
            body = f.read((16 << 20) - size + 1)
        size += len(body)
        if size > 16 << 20:
            raise ValueError("stdin and files are over 16 MB")
        slot = "relay-file-%d" % at
        sent.append([os.path.join(os.path.dirname(real), os.path.basename(name)), base64.b64encode(body).decode()])
        words[i] = words[i][:a] + slot + words[i][b:]
        files[slot] = body
    verdict = gh_policy.judge(words, gh_policy.Context(unattended=False, fenced=False, remote_only=True, own_repo="-/own",
                                                     repo=repo or "relay/placeholder", files=frozenset(files)),
                              lambda name: data if name == "-" else files[name])
    if verdict.words is None and words[:1] not in (["help"], ["version"], ["--version"]):
        raise ValueError(verdict.why)
    with contextlib.ExitStack() as stack:
        folder = os.open(os.environ[RELAY], os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        stack.callback(os.close, folder)
        rid = secrets.token_hex(8)
        def remove(name):
            with contextlib.suppress(OSError):
                os.unlink(name, dir_fd=folder)
        for suffix in (".beat", ".part", ".req", ".res"):
            stack.callback(remove, rid + suffix)
        alive(folder)
        for suffix in (".beat", ".part"):
            fd = os.open(rid + suffix, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=folder)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                if suffix == ".part":
                    json.dump({"argv": words, "files": sent, "stdin": base64.b64encode(data).decode(), "repo": repo}, f)
        os.utime(rid + ".beat", dir_fd=folder, follow_symlinks=False)   # a large request took its time to write
        os.rename(rid + ".part", rid + ".req", src_dir_fd=folder, dst_dir_fd=folder)
        try:
            got = answer(folder, rid)
            out, err, rc = *(base64.b64decode(got[name], validate=True) for name in ("stdout", "stderr")), got["rc"]
        except Exception as e:  # cq: broad-except whatever failed, a sent call is reported as one that may have run
            try:
                os.unlink(rid + ".req", dir_fd=folder)
            except OSError:
                raise Unsure("%s; this call may have run" % e) from e
            raise   # the broker never took it
        rc = rc if type(rc) is int and 0 <= rc <= 255 else 1
        cut = pour(1, out)
        pour(2, err)
        if cut:
            pour(2, ("gh: its output was cut (%s); the call itself ended with %d\n" % (cut.strerror, rc)).encode())
        return rc or int(bool(cut))


def answer(folder, rid):
    end = time.monotonic() + WAIT
    while time.monotonic() < end:
        try:
            return read(folder, rid + ".res", REPLY_LIMIT)
        except FileNotFoundError:
            alive(folder)
        try:
            with os.fdopen(plain(folder, rid + ".beat"), "rb") as f:
                os.utime(f.fileno(), None)
        except FileNotFoundError:   # the broker takes it away as it gives a quiet caller up
            with contextlib.suppress(FileNotFoundError):   # after its answer, where it has one
                return read(folder, rid + ".res", REPLY_LIMIT)
            raise ValueError("the GitHub broker gave this call up while its caller was paused") from None
        time.sleep(0.1)
    raise ValueError("no answer from the GitHub broker")


def execute(record, req, gate):
    """One worker's trusted record and untrusted request. Reuse the gate's parts, never gate()'s ancestor read."""
    sys.path.insert(0, gate)  # cq: path-load the launcher's wharf gate, never a client path
    import gh as g
    caller = g.settle()
    caller["HOME"] = os.environ["HOME"]   # the login's, for help too, which lodges nowhere: gh with none writes where it stands
    g.HINT = "the GitHub broker could not connect; check the launcher's network before trying this call again"
    import gh_policy
    words, files = list(req["argv"]), []
    caller["GH_REPO"] = req["repo"]
    gh = g.next_gh()
    os.environ["PATH"] = os.path.dirname(gh) + os.pathsep + os.environ["PATH"]
    data = base64.b64decode(req["stdin"], validate=True)
    if len(data) > g.MAX_BYTES:
        raise ValueError("stdin is over 16 MB")
    spots = gh_policy.file_words(words)
    if len(spots) != len(req["files"]):
        raise ValueError("each file word needs client-supplied bytes")
    box = g.lodge(caller)
    try:
        if g.asks_help(words) and not spots:
            g.fence(record)   # even help refuses an unreadable registry; it still runs remote-only
            return g.away(gh, words, g.identity(caller, False, g.Call()))
        size = len(data)
        for at, (i, a, b) in enumerate(spots):
            name, encoded = req["files"][at]
            if words[i][a:b] != "relay-file-%d" % at or name != os.path.normpath(name) or not any(
                    name.startswith(t.rstrip("/") + "/") for t in record["roots"]) or ".git" in name.casefold().split("/"):
                raise ValueError("a file word is not a supplied slot under the run's roots")
            body = base64.b64decode(encoded, validate=True)
            size += len(body)
            if size > g.MAX_BYTES:
                raise ValueError("stdin and files are over 16 MB")
            copy = os.path.join(box.name, "files", str(at), os.path.basename(name))
            os.makedirs(os.path.dirname(copy))
            with open(copy, "xb") as f:
                f.write(body)
            words[i] = words[i][:a] + copy + words[i][b:]
            files.append(copy)
        call = g.parse(words, caller)
        verbs, aliases = gh_policy.table()
        path, n = gh_policy.verb(words, verbs, aliases) or ((), 0)
        got = gh_policy.read(words[n:], verbs[path], ("raw-field", "field", "header")) if path else ""   # parse() takes no flag twice
        if not isinstance(got, str) and gh_policy._reads_env(got[0]):   # on a read too: this environment is not the turn's own
            raise g.Refused(gh_policy.JQ_ENV)
        words, call = g.completed(words, call, record, caller)
        fenced, slugs = g.fence(record)
        if fenced:
            g.fenced_words(call, words, [caller["GH_REPO"], call.named], slugs)
        ctx = gh_policy.Context(unattended=record["unattended"] is not None, fenced=fenced, slugs=slugs,
                                remote_only=True, files=frozenset(files), repo=call.named)
        load = lambda name: data if name == "-" else g.take(name, box.name, [box.name])
        verdict = g.settled(words, ctx, record, load, caller, lambda: "",
                            lambda: g.asker(gh, g.identity(caller, True, call), True))
        if verdict.words is None:
            raise g.Refused(verdict.why)
        with g.tempfile.TemporaryFile(dir=box.name) as f:
            f.write(data if verdict.stdin is None else verdict.stdin)
            f.seek(0)
            os.dup2(f.fileno(), 0)
            return g.away(gh, verdict.words, g.identity(caller, verdict.write, call))
    finally:
        g.shutil.rmtree(box.name, ignore_errors=True)
        with contextlib.suppress(OSError):   # a child still writing must not replace gh's completed status
            box.cleanup()


def beyond(path, roots):
    """PATH less every entry in one of ROOTS, which the turn writes, or that is no absolute path."""
    tops = [os.path.realpath(r).rstrip("/") + "/" for r in roots]
    return os.pathsep.join(p for p in path.split(os.pathsep) if os.path.isabs(p) and not any(
        (os.path.realpath(p) + "/").startswith(t) for t in tops))


def broker(folder, record, gate):
    """A separate broker lifetime on box._stack, including on review turns (render's refusal rows do not apply)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # cq: path-load the broker's own transport
    import renderrelay as rr
    import threading
    record = {**record, "roots": {os.path.realpath(root): key for root, key in record["roots"].items()}}
    # the worker runs the next gh on its PATH outside the sandbox, with the machine's token: never one the turn could write
    kept = {k: os.environ[k] for k in KEEP if k in os.environ}
    kept["PATH"] = beyond(kept.get("PATH") or os.defpath, [*record["roots"], os.path.dirname(folder)])

    class Broker(rr.Broker):
        def __enter__(self):
            if os.path.islink(self.folder):
                raise ValueError("the GitHub relay folder is a link")
            return super().__enter__()

        def env(self):
            return {RELAY: self.folder}

        def _beat(self):
            # the first beat, before the thread, refuses a bad folder; a later one that fails is tried again in 2 s
            with contextlib.suppress(*((OSError, ValueError) if self.thread else ())):
                with os.fdopen(plain(self.fd, "broker.alive", create=True), "rb") as f:
                    os.utime(f.fileno(), None)

        def _gone(self, rid):
            try:
                with os.fdopen(plain(self.fd, rid + ".beat"), "rb") as f:
                    return time.time() - os.fstat(f.fileno()).st_mtime > rr.CLIENT_STALE
            except (OSError, ValueError):
                return True

        def _serve(self, rid):
            p, why = None, ""
            try:
                req = read(self.fd, rid + ".taken")
                if self._gone(rid):
                    raise ValueError("its caller was paused before it started; run it again")
                if set(req) != {"argv", "files", "stdin", "repo"} or not isinstance(req["argv"], list) or not all(
                        isinstance(w, str) for w in [*req["argv"], req["stdin"], req["repo"]]) or not isinstance(req["files"], list):
                    raise ValueError("the request is not words, files, stdin and a repository")
                cmd = [sys.executable, "-I", "-X", "utf8", __file__, "worker", gate]
                p = self._spawn(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True,
                                env=kept)
                if p is None:
                    return
                out, err = bytearray(), bytearray()
                readers = []
                for stream, buf in ((p.stdout, out), (p.stderr, err)):
                    t = threading.Thread(target=rr._drain, args=(stream, buf), daemon=True)
                    readers.append(t)
                    t.start()
                p.stdin.write(json.dumps([record, req]).encode())
                p.stdin.close()
                end = time.monotonic() + self.timeout
                while p.poll() is None:
                    why = ("the turn ended" if self.stop.wait(0.1) else "its caller was paused or gone" if self._gone(rid) else
                           "it ran past %d s" % self.timeout if time.monotonic() > end else
                           "its output passed 16 MB" if max(len(out), len(err)) > rr.OUT_MAX else "")
                    if why:
                        rr._kill(p)
                rr._kill(p)   # a child holding stdout must end before its reader is joined
                for t, stream in zip(readers, (p.stdout, p.stderr)):
                    t.join(timeout=5)
                    if not t.is_alive():   # a helper outside the killed group may still hold the pipe's writer
                        stream.close()
                note = ("\ngh: stopped by the GitHub broker: %s; this call may have run\n" % why if why and p.returncode < 0 else
                        "\ngh: output cut at 16 MB\n" if max(len(out), len(err)) > rr.OUT_MAX else "")
                res = dict(rc=p.returncode if p.returncode >= 0 else 128 - p.returncode,
                           stdout=base64.b64encode(out[:rr.OUT_MAX]).decode(),
                           stderr=base64.b64encode(err[:rr.OUT_MAX] + note.encode()).decode())
            except Exception as e:  # cq: broad-except a malformed request or failed worker is answered, never a launch
                said = "gh: refused by GitHub broker: %s\n" if p is None else "gh: the GitHub broker failed: %s; this call may have run\n"
                said %= str(e) or type(e).__name__
                res = dict(rc=1, stdout="", stderr=base64.b64encode(said.encode("utf-8", "replace")).decode())
            finally:
                if p is not None:
                    if p.returncode is None:   # a reaped worker's pid is no longer its own
                        rr._kill(p)
                    self._release(p)
                self.slots.release()
                with contextlib.suppress(OSError):
                    os.unlink(rid + ".taken", dir_fd=self.fd)
            gone = self._gone(rid)
            if not self.stop.is_set() and not (gone and p):   # one never started says so, to a caller that wakes
                self._answer(rid, res)
            if gone:
                with contextlib.suppress(OSError):
                    os.unlink(rid + ".beat", dir_fd=self.fd)

    return Broker(folder, list(record["roots"]), "", timeout=RUN_LIMIT, private=folder)


def host_env():
    """What serve() takes of this launcher's environment, for its command line: a proxy's address that holds a login stays
    off it, since the terminal shows it."""
    return {k: os.environ[k] for k in KEEP if k in os.environ and not (k.lower().endswith("_proxy") and "@" in os.environ[k])}


def serve(args, render, host):
    """Orca's terminal supervisor owns this process and its stdin, as it owns renderrelay serve. It starts it in the worker's
    environment, which RENDER, the renderer's command or None, is for; the GitHub broker takes HOST, its launcher's
    host_env(). One that does not start leaves the other, and the worker starts whatever came of them; the supervisor
    shows no stderr, so the worker reads why from its own gh. The client it staged goes at the end."""
    import threading
    done = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sig, lambda *_: done.set())
    threading.Thread(target=lambda: (sys.stdin.read(), done.set()), daemon=True).start()
    def rendering():
        p = stack.enter_context(subprocess.Popen(render, stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=worker))
        stack.callback(p.terminate)
        if p.stdout.readline() != b"ready\n":
            raise ValueError("it did not say it was ready")

    def github():
        for k in KEEP:
            os.environ.pop(k, None)
        os.environ.update(host)
        stack.enter_context(broker(*args))

    worker = dict(os.environ)
    with contextlib.ExitStack() as stack:
        for what, start in (("render", rendering if render else None), ("GitHub", github)):
            try:
                if start:
                    start()
            except Exception as e:  # cq: broad-except one broker's failure is never the other's
                pour(2, ("ghrelay: the %s broker did not start: %s\n" % (what, e)).encode("utf-8", "replace"))
        print("ready", flush=True)
        done.wait()
    shutil.rmtree(client_home(os.path.dirname(args[0])), ignore_errors=True)
    return 0


def imprint(run_context, pid, record, root=None):
    """RECORD, as strictest() gives it, stamped on PID; whether every stamp was written. Its `roots` alone go in by name,
    as a stamped folder is one the turn may read: where a record above held another repository, every scope is fenced."""
    keys = set(record["roots"].values())
    whole = record["fence_all"] or not record["roots"] or any(k not in keys for k in record["keys"])
    return all([run_context.stamp(pid, dict(folder=folder, key=record["roots"].get(folder), unattended=record["unattended"],
                                            own=pair, session=True, remote_only=True), root=root)
                for folder in [*record["roots"], *([None] if whole else [])]
                for pair in [*record["own"], *([None] if record["own_unknown"] or not record["own"] else [])]])


def launch(record, gate, argv):
    """Stamp Orca's worker before exec: its pid/start survive exec, and no tool can run before this record. One not written
    leaves its hooks the strictest context there is; the broker holds its own copy, so the worker starts all the same."""
    env = dict(os.environ)
    try:
        sys.path.insert(0, gate)  # cq: path-load the launcher's wharf gate
        import gh as g
        g.settle()
        import run_context
        done, why = imprint(run_context, os.getpid(), record, run_context.folder(reading=True)), "it was not written"
    except Exception as e:  # cq: broad-except the worker is not GitHub's to hold back
        done, why = False, "%s: %s" % (type(e).__name__, e)
    if not done:
        pour(2, ("ghrelay: the worker has no whole run record (%s), so its hooks fence every scope\n" % why).encode("utf-8", "replace"))
    os.execvpe(argv[0], argv, env)


if __name__ == "__main__":
    try:
        if os.path.basename(__file__) != "gh.py" and sys.argv[1:2] == ["worker"]:
            code = execute(*json.load(sys.stdin), sys.argv[2])
        elif os.path.basename(__file__) != "gh.py" and sys.argv[1:2] == ["serve"]:
            code = serve(*map(json.loads, sys.argv[2:5]))
        elif os.path.basename(__file__) != "gh.py" and sys.argv[1:2] == ["launch"]:
            code = launch(json.loads(sys.argv[2]), sys.argv[3], sys.argv[4:])
        else:
            code = client(sys.argv[1:])
    except Exception as e:  # cq: broad-except nothing was sent, or Unsure says that it was
        why = str(e)
        pour(2, ("%s%s\n" % ("" if why.startswith(("gh ", "gh:")) else "gh: " if isinstance(e, Unsure) else "gh: refused: ", why))
             .encode("utf-8", "replace"))
        code = 1
    sys.exit(code)
