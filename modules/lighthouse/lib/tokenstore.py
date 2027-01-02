"""tokenstore — named account tokens a tool may use, resolved from the vault's `_secrets` into an environment.

The store is the login registry (`lighthouse/accounts.json`, else $ACCOUNTS_FILE): Claude logins stay its
`accounts` rows (delivered by `account-tokens`), and every other token a tool may use is one entry of its
top-level `tokens` list, kept apart so no login reader (pick, limits, the guards) meets a row that is no login:

    "tokens": [{"name": "gh-org-read", "provider": "github", "token_secret": <file>:<KEY> as a string,
                "env": "GH_TOKEN", "scope": "read-only, one organization", "expires": "2027-06-01"}]

`name` (letters, digits, `.`, `_`, `-`) is what a tool asks for, `provider` a word of the same shape (any
other text is listed as `?`); `token_secret` is `<file>:<KEY>` inside
`_secrets` (`SECRETS_DIR`, else `<config>/regatta/secrets`), read by account-tokens' own parser (one parser);
`env` is the variable a bare name fills; `scope` a note; `expires` an ISO date the token works through
(absent: unknown); `"enabled": false` refuses it (any value but true or false is refused too). Nothing in the registry is secret: a value lives in
`_secrets` alone and goes in by the owner's hand. No host delivery: a tool resolves its token where it runs.

A tool in another repo puts `<checkout>/modules/lighthouse/lib` on its import path (`<checkout>`: the main
checkout the config dir's `home` file names), then:

    import tokenstore
    env = tokenstore.token_env(["gh-org-read:GH_TOKEN"])     # os.environ plus the named tokens
    subprocess.run(cmd, env=env)                              # never print, log or pass a value as an argument

`tokenstore.warnings(specs)` gives the lines for a token ending within SOON_DAYS, and for a GitHub one in a session
whose PATH starts with wharf's gh gate (a `gh` started by name there never gets it), for the caller's stderr (the
Python road prints nothing itself); `run-with` refuses such a token for `gh` itself. A tool may instead run `account run-with gh-org-read:GH_TOKEN -- <cmd …>`,
which execs the command with them in its environment (`cli_run_with`); `account tokens` lists the entries (`cli_tokens`). A missing, unreadable, disabled or expired
token raises `Refused`, whose text names the key and the `_secrets` file (a disabled one: the registry), never a value;
so does a registry or vault that cannot be read. Importing and resolving leave the caller's import path and module
names as they were. A child handed a token can print it: the command's own business, as with any environment.

`account run-login` (bin/account's header, "A login's token for one program") keeps its judge of the program and its
child's environment here too: `parse_grant`, `login_program`, `login_child_env`, `exec_login`. The login's token
itself never comes from this store: bin/account reads it from the row's home and hands it in.
Stdlib only, beside the core account-tokens loads.
"""
from __future__ import annotations

import datetime as dt
import functools
import json
import os
import pwd
import re
import shutil
import signal
import stat
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import ModuleType
from typing import Iterable, Mapping, Optional

BIN = Path(__file__).resolve().parent.parent / "bin"
NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
SAFE_FILE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]*$")
ENV_KEY = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
# the variables wharf's gh gate takes from every gh it judges (gate/gh.py's DROPPED, those that hold a token)
GH_GATE_DROPS = ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN")
# prefixes of pasted vendor tokens: a `<file>:<KEY>` half or `env` starting with one is refused and never echoed
TOKEN_PREFIX = re.compile(r"^(?:gh[pousr]_|github_pat_|ATATT|sk-)")
# a prefix anywhere a word starts, for free text a listing prints: `GH_TOKEN=ghp_…`, `key=ghp_…`, `token:ghp_…`,
# a leading space; `\W` is Unicode-aware on a str pattern, so `disk-`, `risk-` and `Gdańsk-` stay clear
TOKEN_INSIDE = re.compile(r"(?:^|[\W_])(?:gh[pousr]_|github_pat_|ATATT|sk-)")
SOON_DAYS = 14
# a command that only prints its environment or its arguments: refused, an accident's guard and never a wall
PRINTERS = frozenset({"env", "printenv", "echo", "printf", "set", "export", "declare"})
# a program that runs code its arguments or its input name: granted a login's token, it would be any program at all.
# Partial, a guard against a slip in the owner's own grant line like PRINTERS, never a wall.
CODE_RUNNERS = re.compile(r"^(?:(?:ba|rba|da|z|k|mk|c|tc|fi|a|pw|s|r)?sh|ksh93|busybox|toybox"
                          r"|(?:python|pypy|perl|ruby|lua|luajit|php|node|nodejs|tclsh)(?:[0-9][0-9.]*(?:[a-z]|-[\w.]+)?)?"
                          r"|deno|bun|osascript|[gmn]?awk|xargs|nohup|setsid|timeout|nice|sudo|doas|uvx?|npx|pipx)$")
GRANT_WORDS = ("login", "until", "program")
SYSTEM_PATH = ("/usr/local/bin", "/usr/bin", "/bin", "/usr/sbin", "/sbin")
LOGIN_CHILD_KEEPS = ("LANG", "LANGUAGE", "LC_ALL", "LC_CTYPE", "TERM", "TZ")   # no credential; TZ and LANGUAGE may name a file
LINK_HOPS = 40   # the kernel's own bound on one path's links
# variables a child reads as a path, a shell or a loader setting: a token put there comes back in its error text.
# Deliberately partial, an accident's guard like PRINTERS, never a wall.
RESERVED = frozenset({"HOME", "PATH", "PWD", "OLDPWD", "SHELL", "TMPDIR", "USER", "LOGNAME", "ENV", "BASH_ENV",
                      "CDPATH", "IFS", "PS4", "PROMPT_COMMAND", "SHELLOPTS", "TERM", "ZDOTDIR", "LANG",
                      "SSL_CERT_FILE", "CURL_CA_BUNDLE", "REQUESTS_CA_BUNDLE",
                      "GIT_SSL_KEY", "GIT_PROXY_SSL_KEY",   # git's two key paths, before TOKEN_SUFFIXES
                      # curl and git print a proxy they cannot reach, the JVM every option it picks up
                      "http_proxy", "https_proxy", "all_proxy", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY",
                      "JAVA_TOOL_OPTIONS", "_JAVA_OPTIONS", "JDK_JAVA_OPTIONS"})
# a prefixed name a tool reads its token from (NODE_AUTH_TOKEN): no path and no setting, so it passes
TOKEN_SUFFIXES = ("_TOKEN", "_KEY", "_SECRET", "_PASSWORD")
# what account-tokens reads its paths from at load: a change loads it afresh
PATH_VARS = ("REGATTA_CONFIG", "ACCOUNTS_FILE", "SECRETS_DIR", "HOME")
LOADED_NAMES = ("find_core", "login_road")   # the modules account-tokens' top level imports by name
READ_SECONDS = 20   # one secret's read, as `account` bounds its own Drive reads
STALL_SECONDS = 60   # after a read that never answered, how long the vault is not tried again
_LOADING = threading.Lock()
RESERVED_PREFIXES = ("GIT_", "LD_", "DYLD_", "PYTHON", "NODE_", "PERL", "RUBY", "LC_", "XDG_")
ISO_DAY = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")


def reserved(var: str) -> bool:
    # every `<scheme>_proxy` in any case: urllib (and requests) lower-cases the name, curl reads per-scheme ones
    return (var in RESERVED or var.lower().endswith("_proxy")
            or (var.startswith(RESERVED_PREFIXES) and not var.endswith(TOKEN_SUFFIXES)))


def _looks_like_token(s: str, split_path: bool = False) -> bool:
    parts = s.split("/") if split_path else (s,)
    return any(bool(TOKEN_PREFIX.match(p)) for p in parts)


def _texts(raw: object) -> list:
    """Every string inside a JSON value, keys too, walked without recursion (a deep list stays in bounds). Read
    as the strings themselves, never a repr: repr's `\\n` puts a letter before a prefix that follows a newline."""
    out, stack = [], [raw]
    while stack:
        v = stack.pop()
        if isinstance(v, str):
            out.append(v)
        elif isinstance(v, dict):
            stack.extend(v.keys())
            stack.extend(v.values())
        elif isinstance(v, list):
            stack.extend(v)
    return out


def _holds_token(raw: object) -> bool:
    """True when a printed field holds a vendor token's prefix anywhere a word starts (in any string inside it)."""
    return any(TOKEN_INSIDE.search(t) for t in _texts(raw))


def _word_pasted(raw: object) -> bool:
    """A name or provider: one NAME accepts is judged by its start, as `env` and token_secret are, so a real name
    such as `openai-sk-admin` stands; any other text by every word start (`GH_TOKEN=ghp_…`, a leading space)."""
    if isinstance(raw, str) and NAME.fullmatch(raw):
        return _looks_like_token(raw)
    return _holds_token(raw)


def _valid_source(file_: str, key: str) -> bool:
    return (bool(file_) and bool(SAFE_FILE.fullmatch(file_))
            and all(p not in ("", ".", "..") for p in file_.split("/"))
            and bool(ENV_KEY.fullmatch(key))
            and not _looks_like_token(file_, split_path=True) and not _looks_like_token(key))


def _valid_env(raw: object) -> bool:
    return isinstance(raw, str) and bool(ENV_KEY.fullmatch(raw)) and not _looks_like_token(raw)


class Refused(ValueError):
    """A token that cannot be handed out; its text names the key and the file, never a value."""


def _tokens_tool() -> ModuleType:
    """account-tokens as a module, loaded once per set of PATH_VARS: its paths are fixed at its load, and the fixture
    guard reads the environment as it is now, so the two must never be of different times. One thread loads at a
    time, as a load borrows sys.path and two module names; a caller's other thread importing during it may see them."""
    with _LOADING:
        return _load_tokens_tool(tuple(os.environ.get(k) for k in PATH_VARS))


@functools.lru_cache(maxsize=4)
def _load_tokens_tool(_paths: tuple) -> ModuleType:
    """account-tokens' registry and vault paths and its `token_secret` parser. Its top level puts lighthouse/lib and
    the core's hooks first on sys.path and imports find_core and login_road by those names: a caller's own modules of
    those names are set aside for the load and put back, and so is the path, whatever it held (the module holds its
    own references). Refused when the core is missing."""
    import importlib.machinery
    import importlib.util
    path = BIN / "account-tokens"
    loader = importlib.machinery.SourceFileLoader("tokenstore_account_tokens", str(path))
    spec = importlib.util.spec_from_file_location("tokenstore_account_tokens", str(path), loader=loader)
    mod = importlib.util.module_from_spec(spec)
    saved_path = sys.path[:]
    callers = {n: sys.modules.pop(n) for n in LOADED_NAMES if n in sys.modules}
    try:
        loader.exec_module(mod)  # cq: path-load one parser of token_secret, account-tokens' own
    except (ImportError, OSError) as e:
        raise Refused(f"account-tokens does not load here ({e}): the regatta core is missing") from None
    finally:
        sys.path[:] = saved_path
        for n in LOADED_NAMES:
            sys.modules.pop(n, None)
        sys.modules.update(callers)
    return mod


def registry_path() -> Path:
    return _tokens_tool().REGISTRY


def secrets_dir() -> Path:
    return _tokens_tool().SECRETS


def _today() -> dt.date:
    """Today as UTC sees it: a token works through its `expires` day in UTC."""
    raw = os.environ.get("ACCOUNT_NOW")   # the suites' fixed clock, as `account` reads it
    ts = float(raw) if raw else None
    return (dt.datetime.fromtimestamp(ts, dt.timezone.utc) if ts is not None
            else dt.datetime.now(dt.timezone.utc)).date()


def _expiry(raw: object) -> "dt.date | None | bool":
    """The date, None when absent, False when it is no `YYYY-MM-DD` string, an empty one included (the same verdict
    on every Python: 3.11+ fromisoformat alone would take `20270601` or a week date that 3.9 refuses)."""
    if raw is None:
        return None
    if not isinstance(raw, str) or not ISO_DAY.fullmatch(raw):
        return False
    try:
        return dt.date.fromisoformat(raw)
    except ValueError:
        return False


def tokens() -> list:
    """Every entry of the registry's `tokens` list, checked and normalised (no value read). Raises Refused on a
    registry that does not read; an entry that does not read carries its `problem`."""
    return _rows()[0]


def _rows() -> tuple:
    """tokens(), and beside it each row's raw `name` as the registry holds it (None where it is no string): only
    for matching a name a caller typed, never printed."""
    reg = registry_path()
    try:   # read, never asked first: Python 3.14's is_file() answers False where a folder may not be searched
        doc = json.loads(reg.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise Refused(f"no account registry at {reg} (ACCOUNTS_FILE, else the config dir's lighthouse/accounts.json)") from None
    except (OSError, UnicodeError, ValueError, RuntimeError) as e:
        raise Refused(f"{reg} does not read ({type(e).__name__}: {getattr(e, 'strerror', None) or e})") from None
    if not isinstance(doc, dict):
        raise Refused(f"{reg} does not read (not an object)")
    raw = doc.get("tokens", [])
    if not isinstance(raw, list):
        raise Refused(f"{reg}: `tokens` is not a list")
    out, raw_names = [], []
    for i, r in enumerate(raw):
        raw_names.append(r.get("name") if isinstance(r, dict) and isinstance(r.get("name"), str) else None)
        if not isinstance(r, dict):
            out.append({"name": f"#{i}", "provider": "?", "problem": "not an object", "enabled": False})
            continue
        name = r.get("name")
        enabled = r.get("enabled", True)
        raw_env = r.get("env")
        # a field a listing or a refusal prints: printed only once it validates, and one holding a vendor token's
        # prefix anywhere is a problem of its own (the second landing review, extending the token_secret rule)
        provider, scope, exp_raw = r.get("provider"), r.get("scope"), r.get("expires")
        name_pasted, provider_pasted = _word_pasted(name), _word_pasted(provider)
        scope_pasted, exp_pasted = _holds_token(scope), _holds_token(exp_raw)
        name_ok = isinstance(name, str) and bool(NAME.fullmatch(name)) and not name_pasted
        exp_day = _expiry(exp_raw)
        e = {"name": name if name_ok else f"#{i}",
             "provider": provider if (isinstance(provider, str) and NAME.fullmatch(provider)
                                      and not provider_pasted) else "?",
             "env": raw_env if (raw_env is None or _valid_env(raw_env)) else None,
             "scope": scope if (isinstance(scope, str) and not scope_pasted) else None,
             "expires": exp_raw if isinstance(exp_day, dt.date) else None,   # decided once: no problem order echoes it
             "enabled": enabled is True}
        spec = r.get("token_secret")
        file_, sep, key = spec.partition(":") if isinstance(spec, str) else ("", "", "")
        file_, key = file_.strip(), key.strip()
        pasted = _looks_like_token(file_, split_path=True) or _looks_like_token(key)
        src_ok = bool(sep) and _valid_source(file_, key)
        e["file"], e["key"] = (file_, key) if src_ok else ("", "")
        problem = None
        if name_pasted or provider_pasted or scope_pasted or exp_pasted:
            problem = "a field (name, provider, scope or expires) looks like a pasted token"
        elif not name_ok:
            problem = "its name is missing or not letters, digits, `.`, `_`, `-`"
        elif pasted:
            problem = "token_secret looks like a pasted token, not `<file>:<KEY>`"
        elif not src_ok:
            problem = "token_secret is not `<file>:<KEY>`"
        elif raw_env is not None and not (isinstance(raw_env, str) and ENV_KEY.fullmatch(raw_env)):
            problem = "env is no variable name"
        elif raw_env is not None and _looks_like_token(raw_env):
            problem = "env looks like a pasted token, not a variable name"
        elif raw_env is not None and reserved(raw_env):
            problem = f"env {raw_env} is a variable a command reads as a path or a setting"
        elif exp_day is False or ("expires" in r and exp_raw is None):   # only an absent key is unknown
            problem = "expires is no ISO date (YYYY-MM-DD)"   # its text never echoed: it may be a paste
        elif not isinstance(enabled, bool):   # a narrowing key that does not read narrows: refused, never on
            problem = "enabled is not true or false"
        if problem:
            e["problem"] = problem
        out.append(e)
    # every entry of a name given twice is refused, the first too: the listing and entry() then agree
    names = [x["name"] for x in out]
    for x in out:
        if names.count(x["name"]) > 1 and not x.get("problem") and not x["name"].startswith("#"):
            x["problem"] = f"{names.count(x['name'])} entries are named {x['name']!r}"
    return out, raw_names


def entry(name: str) -> dict:
    """The named entry, or Refused naming what is wrong (never a value)."""
    out, raw_names = _rows()
    hit = [e for e in out if e["name"] == name]
    if not hit:   # a row whose name does not validate is listed as `#i`: found by the text the caller typed
        hit = [e for e, n in zip(out, raw_names) if n == name]
    if not hit:
        raise Refused(f"no token {name!r} in {registry_path()}'s `tokens` list — the owner adds its entry "
                      "(name, provider, token_secret `<file>:<KEY>`, scope, expires)")
    e = hit[-1]
    if e.get("problem"):
        raise Refused(f"token {name!r} in {registry_path()}: {e['problem']}")
    if not e["enabled"]:
        raise Refused(f"token {name!r} is disabled in {registry_path()} (`\"enabled\": false`)")
    return e


def days_left(e: Mapping) -> Optional[int]:
    """Whole days until the entry's `expires` (0 on its last day, negative once past), or None when unknown."""
    d = _expiry(e.get("expires"))
    return (d - _today()).days if d else None


def where(e: Mapping) -> str:
    return f"{e['key']} in {secrets_dir() / e['file']}"


def owner_step(e: Mapping) -> str:
    return f"the owner adds {e['key']}=… to {secrets_dir() / e['file']} by hand (agents never read or write _secrets)"


def _fixture_on_live_vault() -> bool:
    """A registry other than the config dir's own (a suite's fixture, a hand-made file) read against the live vault:
    SECRETS_DIR unset. Refused, so a fixture never pulls a real value into a log (account_guard's fixture rule). It
    fails closed on purpose: a scratch REGATTA_CONFIG's own vault is refused too, and SECRETS_DIR naming it is the way."""
    if not os.environ.get("ACCOUNTS_FILE") or os.environ.get("SECRETS_DIR"):
        return False
    live = _tokens_tool().CONFIG / "lighthouse" / "accounts.json"
    try:
        return registry_path().resolve() != live.resolve()
    except (OSError, RuntimeError):
        return True


# the child's program: the value goes back on its stdout pipe alone, a refusal as account-tokens' own text; `adds`
# is true only where the vault reads and the file or key itself is missing or empty, so the owner's line helps
_READER = '''import json, os, stat, sys
sys.path.insert(0, sys.argv[1])  # cq: path-load the child finds this file by its folder
import tokenstore
try:
    tool = tokenstore._tokens_tool()
    answer = {"value": tool.resolve_secret(sys.argv[2], sys.argv[3])[0]}
except tokenstore.Refused as e:
    answer = {"why": str(e)}
except OSError as e:
    answer = {"why": e.strerror or str(e)}
except UnicodeError:   # its message quotes a byte of the file, maybe of another key's value: never passed on
    answer = {"why": f"{sys.argv[3].partition(':')[0]} is not UTF-8 text"}
except (ValueError, RuntimeError) as e:
    why = str(e)
    answer = {"why": why}
    if isinstance(e, ValueError) and why.endswith(" is missing or empty"):
        try:
            answer["adds"] = tool.SECRETS.is_dir()
        except OSError:
            pass
    elif isinstance(e, ValueError) and " is missing in " in why:
        rel = sys.argv[3].partition(":")[0]
        try:
            root = tool.SECRETS.resolve()
            try:
                st = os.stat(root / rel)
            except FileNotFoundError:
                cur, dangling = root, False
                for part in rel.split("/"):
                    cur = cur / part
                    if os.path.lexists(cur) and not os.path.exists(cur):
                        dangling = True
                        break
                if dangling:
                    answer["why"] = f"{rel} is a dangling symlink"
                else:
                    answer["adds"] = True
            else:
                if not stat.S_ISREG(st.st_mode):
                    answer["why"] = f"{rel} is not a regular file"
        except OSError as err:
            answer["why"] = f"{rel}: {err.strerror or err}"
sys.stdout.write(json.dumps(answer))
'''
_stalled: dict = {}   # vault -> when its read last never answered (time.monotonic)


def _read_secret(name: str, e: Mapping) -> str:
    """The value, read in a child this process stops waiting for: the vault may be a link into a synced drive, whose
    read blocks for ever, kill or not, where the calling app has no grant for it. Raises Refused (never the value)."""
    vault = str(secrets_dir())
    unread = f"{where(e)} could not be read"
    since = _stalled.get(vault)
    ago = time.monotonic() - since if since is not None else None
    if ago is not None and ago < STALL_SECONDS:
        raise Refused(f"token {name!r}: {vault} did not answer {ago:.0f} s ago, not tried again yet — {unread}")
    try:
        proc = subprocess.Popen([sys.executable, "-I", "-c", _READER, str(BIN.parent / "lib"), name,
                                 f"{e['file']}:{e['key']}"],
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except OSError as err:
        raise Refused(f"token {name!r}: its reader did not start ({err.strerror or err}) — {unread}") from None
    try:
        out, _ = proc.communicate(timeout=READ_SECONDS)
    except subprocess.TimeoutExpired:
        _stalled[vault] = time.monotonic()
        raise Refused(f"token {name!r}: {vault} did not answer in {READ_SECONDS} s (is the drive up, and may this "
                      f"app read it?) — {unread}") from None
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.stdout.close()   # no wait() after a timeout: the kernel may still hold the child
    _stalled.pop(vault, None)
    try:
        answer = json.loads(out)
    except ValueError:
        answer = None
    if not isinstance(answer, dict):
        answer = {"why": f"its reader failed (exit {proc.returncode})"}
    if "value" not in answer:
        raise Refused(f"token {name!r}: {answer.get('why')} — {owner_step(e) if answer.get('adds') else unread}")
    return answer["value"]


def _value(name: str) -> tuple:
    """(entry, value): the only place a value is held; a caller puts it in an environment and nowhere else."""
    e = entry(name)
    if _fixture_on_live_vault():
        raise Refused(f"token {name!r}: ACCOUNTS_FILE names {registry_path()}, not the config dir's registry, and "
                      "SECRETS_DIR is unset: a registry of its own names its own vault (SECRETS_DIR)")
    left = days_left(e)
    if left is not None and left < 0:
        raise Refused(f"token {name!r} expired on {e['expires']} — the owner mints a new one, puts it in "
                      f"{where(e)} by hand and moves `expires` in {registry_path()}")
    return e, _read_secret(name, e)


def pairs_of(specs: Iterable[str]) -> list:
    """`name:ENV` strings, or a bare `name` filled into its entry's `env` → [(name, ENV)]; Refused on a bad one."""
    if isinstance(specs, str):   # one `name:ENV` handed alone, never walked letter by letter
        specs = [specs]
    out, envs = [], set()
    for s in specs:
        if not isinstance(s, str):
            raise Refused(f"{s!r} is no `name:ENV`")
        name, sep, var = s.rpartition(":") if ":" in s else (s, "", "")
        if not sep:
            var = entry(name).get("env") or ""
            if not var:
                raise Refused(f"token {name!r} names no `env` in {registry_path()}: ask for it as `{name}:<ENV>`")
        if not NAME.fullmatch(name or "") or not ENV_KEY.fullmatch(var):
            raise Refused(f"{s!r} is no `name:ENV` (a token name, then a variable name)")
        if reserved(var):
            raise Refused(f"{var} is a variable a command reads as a path or a setting: name another")
        if var in envs:
            raise Refused(f"{var} is asked for twice")
        envs.add(var)
        out.append((name, var))
    if not out:
        raise Refused("no token asked for: `name:ENV`, one or more")
    return out


def token_env(specs: Iterable[str], base: Optional[Mapping] = None) -> dict:
    """A copy of `base` (else os.environ) with each named token in its variable. Raises Refused, all or nothing."""
    env = dict(os.environ if base is None else base)
    got = {}
    try:
        for name, var in pairs_of(specs):
            _e, got[var] = _value(name)
    except BaseException:  # cq: broad-except re-raised, the values read so far dropped first
        got.clear()   # a later refusal carries no earlier value in its frame (an error reporter captures locals)
        raise
    env.update(got)
    return env


def warnings(specs: Iterable[str]) -> list:
    """One line per asked token ending within SOON_DAYS, or that a gh the caller starts by name would not get (the gh
    gate drops it), for the caller's stderr (no value)."""
    lines = []
    for name, var in pairs_of(specs):
        if var in GH_GATE_DROPS and gated_gh("gh"):
            lines.append(f"token {name!r} in {var} reaches no gh started by name here: the gh gate on PATH drops it and "
                         "answers with the host's own login")
        e = entry(name)
        left = days_left(e)
        if left is not None and 0 <= left <= SOON_DAYS:
            lines.append(f"token {name!r} ends on {e['expires']} ({left} d left): the owner mints its next one")
    return lines


def check(name: str) -> tuple:
    """(ok, why) for one entry: its secret reads and it has not expired. Reads the value and drops it."""
    try:
        e, _ = _value(name)
    except Refused as err:
        return False, str(err)
    return True, f"{where(e)} reads"


def printer(cmd: list) -> bool:
    """True when the command would only print its environment or arguments (run-with refuses it)."""
    return bool(cmd) and os.path.basename(cmd[0]) in PRINTERS


def gated_gh(word: str) -> bool:
    """True when `word` starts wharf's gh gate here (its program's second line says so), which drops GH_GATE_DROPS."""
    path = shutil.which(word)
    try:
        with open(path or os.devnull, "rb") as f:
            return f.read(200).partition(b"\n")[2].startswith(b"# The gh gate ")
    except OSError:
        return False


def command_env(specs: Iterable[str], cmd: list) -> dict:
    """run-with's environment for `cmd`, every refusal judged before anything starts (Refused)."""
    specs = list(specs)
    if not cmd or not cmd[0]:
        raise Refused("no command after `--`")
    if printer(cmd):
        raise Refused(f"{os.path.basename(cmd[0])} would print the environment it is handed: run the tool itself")
    lost = [var for _name, var in pairs_of(specs) if var in GH_GATE_DROPS]
    if lost and os.path.basename(cmd[0]) == "gh" and gated_gh(cmd[0]):
        raise Refused(f"the gh gate on this session's PATH drops {lost[0]} and would answer with the host's own login: "
                      "run it from a shell without the gate")
    return token_env(specs)


def run_with(specs: Iterable[str], cmd: list) -> None:
    """exec `cmd` with the named tokens in its environment; returns only by raising: Refused before the exec,
    OSError from the exec itself (the command would not start), ValueError for an argument no exec takes (a NUL)."""
    env = command_env(specs, cmd)
    prev = _default_signals()
    try:
        os.execvpe(cmd[0], cmd, env)
    except (OSError, ValueError, TypeError):
        _restore_signals(prev)   # the caller carries on: its own handlers back
        env.clear()   # every frame of the failed exec shares this dict: an error reporter's locals hold no value
        raise


def parse_grant(text: str) -> dict:
    """{"login", "until", "program"} of one `lighthouse/login-grant` value, `login=L,until=YYYY-MM-DD,program=/path`
    (the words in any order, a comma or a space between them). Refused on anything else: a grant only widens, so one
    that does not read whole grants nothing."""
    out = {}
    for part in (p for p in re.split(r"[\s,]+", text) if p):
        word, eq, value = part.partition("=")
        if word not in GRANT_WORDS or not eq or not value or word in out:
            raise Refused(f"it takes {', '.join(w + '=' for w in GRANT_WORDS)} once each")
        out[word] = value
    missing = [w for w in GRANT_WORDS if w not in out]
    if missing:
        raise Refused(f"it names no {' and no '.join(missing)}")
    if not isinstance(_expiry(out["until"]), dt.date):
        raise Refused("its until is no date (YYYY-MM-DD)")
    path = out["program"]
    if not path.startswith("/") or path.startswith("//") or os.path.normpath(path) != path or os.pathsep in path:
        raise Refused("its program is no plain absolute path")   # a colon would split the child's PATH
    return out


def grant_over(grant: Mapping) -> bool:
    """True once the grant's last day is past. A grant works through its `until` day in UTC, as a token's `expires`
    does; the clock is the machine's own, never ACCOUNT_NOW, which a caller could set back."""
    return dt.datetime.now(dt.timezone.utc).date() > _expiry(grant["until"])


def _held_path(path: str) -> str:
    """PATH's real path, walked as the kernel walks it: Refused when it, a folder on the way, or a link's own folder
    is another user's (root's aside) or writable by its group or by others, since that user could put another program
    there. A sticky folder such as /tmp is refused too."""
    todo, at, hops = path.split("/")[::-1], "/", 0
    while todo:
        part = todo.pop()
        if part == "..":
            at = os.path.dirname(at)
            continue
        here = at if part in ("", ".") else os.path.join(at, part)
        try:
            st = os.lstat(here)
            target = os.readlink(here) if stat.S_ISLNK(st.st_mode) else None
        except (OSError, ValueError) as e:
            raise Refused(f"{here} does not read ({getattr(e, 'strerror', None) or type(e).__name__})") from None
        if target is not None:
            hops += 1
            if hops > LINK_HOPS:
                raise Refused(f"{path} goes through too many links")
            at = "/" if target.startswith("/") else at
            todo += target.split("/")[::-1]
            continue
        if st.st_uid not in (0, os.geteuid()):
            raise Refused(f"{here} belongs to another user")
        if st.st_mode & 0o022:
            raise Refused(f"{here} is writable by its group or by others")
        at = here
    return at


def held_system_path() -> tuple:
    """SYSTEM_PATH less each folder another user owns or could write, or that is not there: a command found by its bare
    name in one would be that user's program, with the token beside it."""
    held = []
    for d in SYSTEM_PATH:
        try:
            _held_path(d)
        except Refused:
            continue
        held.append(d)
    return tuple(held)


def _check_interpreters(path: str) -> None:
    """A script's `#!` line, and its interpreter's own if that is a script: each names its interpreter by an absolute
    path held as the program's is, never through `env`, which would look it up on a PATH."""
    for _ in range(5):   # the kernel's own bound on nested interpreters
        try:
            with open(path, "rb") as f:
                head = f.read(4096)
        except OSError as e:
            raise Refused(f"{path} does not read ({e.strerror or e})") from None
        if not head.startswith(b"#!"):
            return
        line = head[2:].split(b"\n", 1)[0]
        if any(c < 32 and c != 9 or c == 127 for c in line):   # the kernel splits on a space or a tab alone
            raise Refused(f"{path}'s #! line holds a control character (a CRLF line end?): the kernel would read it as part of a name")
        words = [w for w in line.replace(b"\t", b" ").split(b" ") if w]
        interpreter = os.fsdecode(words[0]) if words else ""
        if not interpreter.startswith("/"):
            raise Refused(f"{path}'s #! line names no absolute interpreter")
        real = _held_path(interpreter)
        if "env" in (os.path.basename(interpreter), os.path.basename(real)):
            raise Refused(f"{path}'s #! line looks its interpreter up through env: name the interpreter itself")
        if any(not w.startswith(b"-") or b"/" in w for w in words[1:]):
            raise Refused(f"{path}'s #! line names more than options for its interpreter: that code would run unjudged")
        path = real
    raise Refused(f"{path}: too many interpreters in a row")


def login_program(typed: str, granted: str) -> str:
    """The real path of TYPED, the program a caller asks to run on a login's token, once it is the one GRANTED names;
    else Refused, saying which part failed."""
    if not typed.startswith("/"):
        raise Refused(f"{typed!r} is no absolute path: name the program by the path the grant names")
    real = _held_path(typed)
    if real != granted:
        if os.path.realpath(granted) == real:
            raise Refused(f"the grant's program is a link: the grant must name the file itself, {real}")
        raise Refused(f"the program: the grant names {granted}, not {real}")
    if not os.path.isfile(real) or not os.access(real, os.X_OK):
        raise Refused(f"the program: {real} is no file this user may run")
    for name in {os.path.basename(typed), os.path.basename(real)}:
        if printer([name]) or CODE_RUNNERS.match(name):
            raise Refused(f"{name} runs any code it is handed, or prints its environment: no grant covers it")
    _check_interpreters(real)
    return real


def login_child_env(program: str, token: Mapping) -> dict:
    """The whole environment a granted program starts with: TOKEN, this user's own facts read from the system, a PATH
    of the program's folder and the system's held ones (held_system_path), and the caller's language and terminal.
    Built up, never cut down, so no other credential, loader or interpreter setting (LD_*, PYTHON*, BASH_ENV,
    DOCKER_HOST, a proxy) passes."""
    me = pwd.getpwuid(os.geteuid())
    env = {k: os.environ[k] for k in LOGIN_CHILD_KEEPS if k in os.environ}
    env.update(HOME=me.pw_dir, USER=me.pw_name, LOGNAME=me.pw_name, SHELL="/bin/sh",
               PATH=os.pathsep.join((os.path.dirname(program),) + held_system_path()))
    run = f"/run/user/{os.geteuid()}"   # systemd's folder for this user, which rootless containers need
    if os.path.isdir(run):
        env["XDG_RUNTIME_DIR"] = run
    env.update(token)
    return env


def exec_login(program: str, args: list, env: dict) -> str:
    """exec PROGRAM with ENV and nothing else; returns only when it would not start, with why (never a value)."""
    prev = _default_signals()
    try:
        os.execve(program, [program] + args, env)
    except (OSError, ValueError) as e:
        _restore_signals(prev)
        return getattr(e, "strerror", None) or str(e)
    finally:
        env.clear()   # as run_with: a failed exec leaves no value in a frame


def _default_signals() -> dict:
    """Python ignores SIGPIPE and SIGXFSZ, and an ignored signal survives exec: give the command the defaults, so
    `… | head -1` ends it quietly, as subprocess.run's restore_signals does on the Python road. Returns the handlers
    it replaced, for an exec that fails."""
    prev = {}
    if threading.current_thread() is not threading.main_thread():
        return prev   # signal.signal works in the main thread alone; a worker thread's exec keeps what it has
    for name in ("SIGPIPE", "SIGXFSZ"):
        if hasattr(signal, name):
            sig = getattr(signal, name)
            prev[sig] = signal.signal(sig, signal.SIG_DFL)
    return prev


def _restore_signals(prev: Mapping) -> None:
    for sig, handler in prev.items():
        signal.signal(sig, handler)


def _listed(e: Mapping, check_secret: bool) -> dict:
    item = {k: e.get(k) for k in ("name", "provider", "env", "scope", "expires", "enabled")}
    if item["env"] is not None and not _valid_env(item["env"]):
        item["env"] = None
    # a paste that does not read as `<file>:<KEY>`, or whose file or key starts with a known token prefix, is never echoed
    named = _valid_source(e.get("file") or "", e.get("key") or "")
    item["source"] = f"{e['file']}:{e['key']}" if named else None
    item["days_left"] = None if e.get("problem") else days_left(e)
    if e.get("problem"):
        item["ok"], item["why"] = False, e["problem"]
    elif not e["enabled"]:
        item["ok"], item["why"] = True, "disabled"
    elif item["days_left"] is not None and item["days_left"] < 0:
        item["ok"], item["why"] = False, f"expired on {e['expires']}"
    elif check_secret:
        item["ok"], item["why"] = check(e["name"])
    else:
        item["ok"], item["why"] = True, None
    return item


def cli_tokens(name: Optional[str] = None, check_secret: bool = False, as_json: bool = False) -> int:
    """`account tokens`: each entry, never its value; exit 1 when one does not read (with --check, its secret too)."""
    try:
        rows = tokens()
        if name is not None:
            rows = [e for e in rows if e["name"] == name]
            if not rows:
                entry(name)   # refused: no such token, named with the registry
    except Refused as e:
        print(f"account tokens: {e}", file=sys.stderr)
        return 1
    out = [_listed(e, check_secret) for e in rows]
    bad = any(not it["ok"] for it in out)
    if as_json:
        print(json.dumps({"ok": not bad, "registry": str(registry_path()), "tokens": out}, ensure_ascii=False))
        return 1 if bad else 0
    if not out:
        print(f"account tokens: no named tokens in {registry_path()} (Claude logins: account expiring)")
        return 0
    for it in out:
        mark = "!!" if not it["ok"] else ("--" if it["why"] == "disabled" else "ok")
        ends = "expiry unknown" if not it["expires"] else (
            f"ends {it['expires']}" + ("" if it["days_left"] is None else f" ({it['days_left']} d)"))
        bits = [it["provider"], ends] + ([f"env {it['env']}"] if it["env"] else []) + (
            [str(it["scope"])] if it["scope"] else []) + ([it["why"]] if it["why"] else [])
        print(f"{mark} {it['name']}: " + " · ".join(bits))
    return 1 if bad else 0


def cli_run_with(rest: list) -> int:
    """`account run-with NAME[:ENV]… -- CMD …`: exec CMD with the tokens in its environment; exit 2 on a refusal."""
    if "--" not in rest:
        print("account run-with: NAME[:ENV]… -- CMD [ARGS…] (the `--` is needed)", file=sys.stderr)
        return 2
    cut = rest.index("--")
    specs, cmd = rest[:cut], rest[cut + 1:]
    try:
        env = command_env(specs, cmd)
        for line in warnings(specs):
            print(f"account run-with: {line}", file=sys.stderr)
    except Refused as e:
        print(f"account run-with: {e}", file=sys.stderr)
        return 2
    prev = _default_signals()
    try:
        os.execvpe(cmd[0], cmd, env)
    except (OSError, ValueError) as e:
        _restore_signals(prev)   # the command itself would not start: its name, never the environment
        print(f"account run-with: {cmd[0]}: {getattr(e, 'strerror', None) or e}", file=sys.stderr)
        return 127
    return 0   # not reached: exec replaced this process
