"""One reader command behind a person's click: the half of `Regatta Messages.app` that judges and reads.

The app (window.m, beside this) holds this text and the reader's own in its signed body, starts Apple's Python on it, and shows
what it is told to. Nothing is loaded from disk but Python's standard library: `only_the_bundle` refuses the rest. BUNDLE comes
before this text (bin/agy-kit's `program` writes it): the reader's files by name, the home folder the app was built for, the
kit's closed registry, and the build's number.

The arguments are one of COMMANDS, bounded here. One line of JSON goes to the app at a time:
    {"ask": question, "text": what it would do, "yes": the button}   answered `yes` or anything else; no store is open yet
    {"show": title, "text": the answer}                              the last word
    {"ready": true}                                                  to `--self-test`, which asks nothing and opens no store
The caller of the app gets none of it. Test: tests/window.py.
"""
import argparse
import contextlib
import datetime
import errno
import importlib.machinery
import importlib.util
import io
import json
import os
import pathlib
import re
import secrets
import signal
import stat
import sys
import types
import unicodedata
from typing import Any, Dict, Iterator, List, NoReturn, Optional, Tuple

BUNDLE: Dict[str, Any] = globals().get("BUNDLE", {})
NOWHERE = "/var/empty"   # where the files of the bundle say they are: a folder that holds nothing and that only root writes
MOST, NAME_MAX, TEXT_MAX, SECONDS = 50, 80, 200_000, 120
NO_OWN = "own addresses: none known"   # a row of the rig's check
HALF = re.compile(r"\.config\.json\.[0-9a-f]{16}")   # as write_own names one
USAGE = """imessage-rig check                             can it read this Mac's Messages and Contacts?
imessage-rig chats [--limit N]                 the chats on your list, 10 unless you say
imessage-rig chats --unlisted [--match TEXT] [--limit N]
                                               names that are not on it, 10 unless you say
imessage-rig read --chat NAME|#N|self [--last N]
                                               the last messages of a listed chat, 5 unless you say
imessage-rig allow NAME|#N                     put a chat on your list
imessage-rig disallow NAME|#N                  take it off
N is 50 at most. Each asks you first, in its own window, and answers there alone."""
GRANT = ("\n\nmacOS did not let Regatta Messages read here. That is yours to allow: System Settings > Privacy & Security > Full Disk "
         "Access, Regatta Messages alone, never Antigravity, a terminal or Python.")


DENIED = re.compile(r"(store|folder) (cannot be read|does not open|does not read) \((Operation not permitted|Permission denied|unable to open database file|authorization denied)\)")


FLAG = re.compile("(\U0001f3f4[\U000e0030-\U000e0039\U000e0061-\U000e007a]{3,6}\U000e007f)")   # England's, Scotland's: a black one and letters nobody sees


class Refused(Exception):
    """A plain refusal, for the person."""


class Held(importlib.machinery.SourceFileLoader):
    """A file of the bundle, whatever lies at its path."""
    def get_data(self, path: str) -> bytes:
        return BUNDLE["files"][os.path.basename(path)].encode()

    def get_code(self, fullname: str) -> Any:   # no bytecode is looked for beside it
        return compile(self.get_data(self.path), self.path, "exec", dont_inherit=True)


def only_the_bundle(name: str, location: Any = None, **_: Any) -> importlib.machinery.ModuleSpec:
    """What importlib.util.spec_from_file_location is in this process: a file of the bundle, or none."""
    path = str(location)
    if os.path.dirname(path) != NOWHERE or os.path.basename(path) not in BUNDLE["files"]:
        raise ImportError(f"{name} is not part of this app")
    return importlib.machinery.ModuleSpec(name, Held(name, path), origin=path)


def load(name: str, file: str) -> Any:
    mod = types.ModuleType(name)
    mod.__file__ = f"{NOWHERE}/{file}"
    sys.modules[name] = mod
    Held(name, mod.__file__).exec_module(mod)  # cq: path-load the app's own sealed text, no path on disk
    return mod


@contextlib.contextmanager
def own_folder(path: Any) -> Iterator[Tuple[int, str]]:
    """(the open folder of PATH, its name there). PATH lies two folders below `.config` or `.local/state`, where any program of the login can
    put a link, and this one reaches files those cannot: so below those two no link is followed, whenever it was put there. The two may
    be links themselves, as some people keep them: what is made there has the kit's own names, and nothing else there is opened."""
    top, kit, rig, name = os.fspath(path).rsplit("/", 3)
    os.makedirs(top, exist_ok=True)
    at = os.open(top, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in (kit, rig):
            with contextlib.suppress(FileExistsError):
                os.mkdir(part, 0o700, dir_fd=at)
            below = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=at)
            os.close(at)
            at = below
        yield at, name
    finally:
        os.close(at)


class Own(type(pathlib.Path())):   # type: ignore[misc]
    """A path in one of the reader's own folders, as the rig uses it."""
    def mkdir(self, *_: Any, **__: Any) -> None:
        with own_folder(self / "any"):   # which makes it
            pass

    def open(self, mode: str = "r", *args: Any, **how: Any) -> Any:   # the rig reads its list and its log, and appends to its lock
        flags = {"r": os.O_RDONLY, "a": os.O_WRONLY | os.O_APPEND | os.O_CREAT}[mode]
        with own_folder(self) as (at, name):
            try:
                fd = os.open(name, flags | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600, dir_fd=at)   # a pipe there holds nobody up
            except OSError as e:
                raise OSError(e.errno, "it is a link, which this app does not follow: put a plain file there") if e.errno == errno.ELOOP else e
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_nlink > 1:
            os.close(fd)
            raise OSError(errno.EINVAL, "it is no plain file with one name: put one there")
        return open(fd, mode, *args, **how)

    def read_text(self, *args: Any, **how: Any) -> str:
        with self.open("r", *args, **how) as f:
            return f.read()


def write_own(path: Any, text: str, errors: str = "strict") -> None:
    with own_folder(path) as (at, name):
        for old in os.listdir(at) if name == "config.json" else ():   # names of chats, left by a write that was killed: the rig's lock is held
            if HALF.fullmatch(old):   # this one's own names alone: an editor's beside them are the person's
                os.unlink(old, dir_fd=at)
        tmp, done = f".{name}.{secrets.token_hex(8)}", False
        try:
            with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=at), "w", encoding="utf-8", errors=errors) as f:
                f.write(text)
            os.replace(tmp, name, src_dir_fd=at, dst_dir_fd=at)
            done = True
        finally:
            if not done:
                with contextlib.suppress(OSError):
                    os.unlink(tmp, dir_fd=at)


def no_other_program(event: str, _: Any) -> None:
    """Whatever this one started would reach what it reaches."""
    if event.startswith(("subprocess.", "os.exec", "os.posix_spawn", "os.fork", "os.system", "os.spawn", "pty.", "ctypes.", "sqlite3.load_extension")):
        raise Refused(f"the reader starts no other program ({event})")


def reader(conf: str, state: str) -> Any:
    """The rig, on the core it was built with. It reads the registry sealed here and never the file, which can change after a look at it.
    Both look for their settings in an empty folder: CONF and STATE are for the list, its lock and the log, through Own alone."""
    os.environ.update(REGATTA_CONFIG=NOWHERE, REGATTA_STATE=NOWHERE)
    importlib.util.spec_from_file_location = only_the_bundle
    core = types.ModuleType("find_core")
    core.hooks = lambda: NOWHERE   # type: ignore[attr-defined]
    sys.modules["find_core"] = core
    common, closed = load("common", "common.py"), json.loads(BUNDLE["registry"])
    common.module_path = lambda _: None   # no other module is installed for this app
    common.repos_json = lambda: None
    common.read_registry = lambda path=None: (closed, False)
    common.scope_registry = lambda path=None: (closed["repos"], closed["scopes"])
    rig = load("imessage_rig", "imessage-rig")
    rig.config_path, rig.state_dir = lambda: Own(conf, "imessage-rig", "config.json"), lambda: Own(state, "imessage-rig")
    rig.open = lambda path, mode: path.open(mode)
    rig.write_atomic = write_own
    rig.check_outbox_and_ideas = lambda _: True   # this app has no use for either
    rig.config_self_addresses = lambda _: set()   # any program can write one there, and the question would call that chat your own
    sys.addaudithook(no_other_program)
    return rig


def shown(text: str) -> str:
    """A name somebody typed, for the question: nothing in it moves the words around it."""
    def plain(c: str) -> bool:   # no control, no change of direction, no line of its own; the two joiners of emoji and of Persian are no trick
        if "\U0001f000" <= c <= "\U0001faff":   # an emoji may be younger than Apple's Python
            return True
        return c in "\u200c\u200d" or unicodedata.category(c) not in ("Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp")
    parts = FLAG.split(text)   # every second one is a flag
    clean = "".join(p if i % 2 else "".join(c if plain(c) else "\ufffd" for c in p) for i, p in enumerate(parts))
    return clean if len(clean) <= NAME_MAX else clean[:NAME_MAX] + "… (cut here)"


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise Refused(f"{shown(message)}\n\n{USAGE}")


def bounded(text: str) -> int:
    if not text.isascii() or not text.isdigit() or not 1 <= int(text[:4]) <= MOST or len(text) > 4:
        raise argparse.ArgumentTypeError(f"a number from 1 to {MOST}")
    return int(text)


def parse(argv: List[str]) -> argparse.Namespace:
    p = Parser(prog="imessage-rig", add_help=False, allow_abbrev=False)
    sub = p.add_subparsers(dest="verb", required=True, parser_class=Parser)

    def verb(name: str) -> argparse.ArgumentParser:
        return sub.add_parser(name, add_help=False, allow_abbrev=False)
    verb("check")
    c = verb("chats")
    c.add_argument("--unlisted", action="store_true")
    c.add_argument("--match")
    c.add_argument("--limit", type=bounded, default=10)
    r = verb("read")
    r.add_argument("--chat", required=True)
    r.add_argument("--last", type=bounded, default=5)
    for name in ("allow", "disallow"):
        verb(name).add_argument("target")
    a = p.parse_args(argv)
    if a.verb == "chats" and a.match is not None and not a.unlisted:
        raise Refused(f"--match goes with --unlisted\n\n{USAGE}")
    return a


def chat_line(name: str) -> str:
    unknown = "\nIts name is not known before this is opened." if re.fullmatch(r"#\d+", name.strip()) else ""
    return f"\nChat: {shown(name)}{unknown}" if unknown else f'\nChat: "{shown(name)}"'


def request(a: argparse.Namespace) -> Tuple[List[str], Dict[str, str]]:
    """(the rig's own arguments, the question) of one command. `=` keeps a name that starts with a dash a name."""
    if a.verb == "check":
        return ["check"], {"ask": "Check Messages and Contacts?", "yes": "Check",
                           "text": "Opens both on this Mac and shows how much is there and how many chats are on your list. No message is shown."}
    if a.verb == "chats":   # one row more than asked for: answer() then knows of the rest
        rows = f"{a.limit} chat{'s' if a.limit > 1 else ''}"
        if not a.unlisted:
            return ["chats", f"--limit={a.limit + 1}"], {"ask": "Show your list?", "yes": "Show", "text": f"Up to {rows} on your list, with when "
                                                     "each was last used. No message is shown."}
        like = [] if a.match is None else [f"--match={a.match}"]
        return ["chats", "--unlisted", f"--limit={a.limit + 1}", *like], {
            "ask": "Show names from your chats?", "yes": "Show",
            "text": f"Up to {rows} that are not on your list, by name." + (f"\nNames with: {shown(a.match)}" if like else "")}
    if a.verb == "read":
        n = f"{a.last} messages" if a.last > 1 else "message"
        return ["read", f"--chat={a.chat}", f"--last={a.last}"], {
            "ask": "Show messages?", "yes": "Show",
            "text": f"The last {n}, in this window alone." + ("\nYour own chat with yourself" if a.chat.strip() == "self" else chat_line(a.chat))}
    on = a.verb == "allow"
    return [a.verb, "--", a.target], {
        "ask": "Put a chat on your list?" if on else "Take a chat off your list?", "yes": "Allow" if on else "Take Off",
        "text": ("The reader may show it from then on, when you say so each time." if on else "The reader shows it no more.")
        + chat_line(a.target)}


def registry_is_closed(conf: str) -> None:
    """The kit's registry is there as the kit wrote it. A missing one would open everything to the reader, an edited one says what it likes."""
    path = os.path.join(conf, "wharf", "repos.json")
    try:
        with open(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
            whole = stat.S_ISREG(os.fstat(f.fileno()).st_mode) and f.read(1 << 12) == BUNDLE["registry"].encode()
    except OSError:
        whole = False
    if not whole:
        raise Refused(f"The kit's own configuration is gone or was edited, so nothing was opened: run agy-kit, which says what to do.\n\n{path}")


def evidence(state: str, passed: bool) -> None:
    """The day `check` last passed with this build, for agy-kit's row. A check takes it back until it has PASSED."""
    path = os.path.join(state, "imessage-rig", "checked.json")
    if not passed:
        with contextlib.suppress(FileNotFoundError):
            with own_folder(path) as (at, name):
                os.unlink(name, dir_fd=at)
        return
    write_own(path, json.dumps({"build": BUNDLE["build"], "on": datetime.date.today().isoformat()}))


def cut(text: str, limit: int) -> str:
    """TEXT with the first LIMIT chats, and a word where there are more."""
    lines = text.splitlines()
    rows = [i for i, line in enumerate(lines) if line.startswith("#")]
    if len(rows) > limit:
        lines[rows[limit]] = f"(there are more: {'--limit takes up to 50' if limit < MOST else 'that is the most this shows'})"
    return "\n".join(lines)


def kits_words(verb: str, text: str) -> str:
    """The rig calls the one list this app has `public`, which a person would read as published. Only the rig's own form of a line changes."""
    for of, form, instead in (("allow", r"^(allowed .*\(\w+\)) in public$", r"\1 on your list"),
                              ("allow", r"^already listed in public: ", "already on your list: "),
                              ("disallow", r"^(disallowed .*\(\w+\)) from public(?= — |$)", r"\1 from your list"),
                              ("disallow", r" is not listed in public$", " is not on your list"),
                              ("read", r"^(== .*\(\w+), public\)$", r"\1)")):
        if verb == of:
            text = re.sub(form, instead, text, count=1, flags=re.M)
    return re.sub(r"(?m)^(#\d+ +.{16} +\d+  )public  ", r"\1", text) if verb == "chats" else text


def shorter(text: str, newest: bool) -> str:
    """TEXT cut to what a window takes. Messages come oldest first under two lines of heading, and the NEWEST are the ones asked for."""
    if len(text) <= TEXT_MAX:
        return text
    if not newest:
        return text[:TEXT_MAX] + "\n(cut here)"
    *head, rest = text.split("\n", 2)
    return "\n".join((*head, "(too much for this window: what came before is cut)", rest[-TEXT_MAX:]))


def answer(args: List[str], conf: str, state: str, limit: Optional[int] = None) -> str:
    """What the rig prints for ARGS, a list of chats LIMIT rows long."""
    out = io.StringIO()
    code: Optional[int] = None
    stuck = ""
    if args == ["check"]:
        try:
            evidence(state, False)
        except OSError as e:
            stuck = f"in {state}/imessage-rig ({e.strerror})"
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            code = reader(conf, state).main(args)
        except Exception as e:  # cq: broad-except its text may hold a number or an address, so the person gets the kind alone
            print(f"the reader stopped ({type(e).__name__})")
    text = kits_words(args[0], out.getvalue() if limit is None else cut(out.getvalue(), limit))
    if args == ["check"]:
        judged = os.environ.get("READER_IS", "unknown")   # the app's word: the process whose permissions count
        if code == 0 and judged == "itself":
            try:
                evidence(state, True)
            except OSError as e:
                text += (f"owed  the note that this passed could not be left in {state}/imessage-rig ({e.strerror}): "
                         "agy-kit asks for this check until it can\n")
        elif stuck:
            text += f"owed  an earlier check's note could not be taken back {stuck}: if there is one, agy-kit goes on naming its day\n"
        if code and NO_OWN in text:
            text += "owed  send yourself one message in Messages, then check again: that is how the reader knows which chat is your own\n"
        text += ("ok    macOS judges this by Regatta Messages alone\n" if judged == "itself" else
                 f"owed  macOS judges this by another program ({shown(judged)}): start it with the kit's own imessage-rig\n")
    if code and DENIED.search(text):
        text = text.rstrip() + GRANT
    return shorter(text.strip(), args[0] == "read") or "Nothing to show."


def main(argv: List[str]) -> None:
    app = os.fdopen(os.dup(1), "w", encoding="utf-8")

    def say(**frame: Any) -> None:
        app.write(json.dumps(frame) + "\n")
        app.flush()
    conf, state = (os.path.join(BUNDLE["home"], d, "regatta-agy") for d in (".config", ".local/state"))
    os.environ.update(HOME=BUNDLE["home"], CLAUDE_CONFIG_DIR=NOWHERE)
    os.umask(0o077)
    os.chdir("/")
    if sys.pycache_prefix != NOWHERE:   # else bytecode for Python's own library is read from the person's Library, where any program writes
        raise SystemExit("Python was not started as this app starts it")
    if argv == ["--self-test"]:
        reader(conf, state)
        return say(ready=True)
    try:
        if not argv:
            raise Refused(USAGE)
        a = parse(argv)
        args, question = request(a)
        registry_is_closed(conf)
        say(**question)
        if sys.stdin.readline() != "yes\n":
            return
        signal.alarm(SECONDS)   # from here on nobody is waited for
        registry_is_closed(conf)   # the window may have stood open for hours
        say(show=" ".join(("imessage-rig", argv[0])), text=answer(args, conf, state, a.limit if a.verb == "chats" else None))
    except Refused as e:
        say(show="Nothing was opened", text=str(e))


if __name__ == "__main__":
    main(sys.argv[1:])
