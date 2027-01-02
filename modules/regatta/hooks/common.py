#!/usr/bin/env python3
"""Shared by the user-wide hooks, bin/pr, bin/paste-paths and bin/session_status.py (pickup, bench/sessions): this machine's short host name and the weekly jobs' host rule (`weekly_host`), the GitHub
token git already holds, the repos cloned here, a thin GitHub REST client (with the CI and automerge settings bin/repos --github and bin/github-repo share), the worktree lock's reader and writer, the /move marker's reader, a repo's opt-in kept in repos.json, the fixed closing lines, the readers of autofinish's files, and the one formatter for money (`cost_text`: list and effective). Stdlib only — `gh` is not needed:
the token git already holds is enough. Where the core, its peers and the private config are found:
`tool()`, `repos_json()`, `CONFIG` (README).

Nothing here raises to a caller but write_owner: a missing token is None, a failed request is a status of 0.
Hooks must never cost a turn over GitHub being unreachable.
"""
import base64
import collections
import contextlib
import errno
import fcntl
import fnmatch
import glob
import hashlib
import json
import os
import posixpath
import re
import socket
import stat
import subprocess
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


# ---- where things are: the core, its peers, the private config (the design's C2, C3) ----------
# Public code names no host, login or person: what is private comes through the config directory,
# one file or symlink per item, written by whoever installs the modules (on the owner's Macs the
# overlay's bootstrap.sh). A file, not the environment: hooks, launchd jobs and launchers that
# whitelist their child's environment never see a variable a shell exported.
CONFIG = Path(os.environ.get("REGATTA_CONFIG") or Path.home() / ".config" / "regatta").expanduser()
MARKETPLACE = Path(".claude-plugin") / "marketplace.json"

# ---- the council's marker, one home ---------------------------------------------------------------
# Read by wharf's council and (the marker) keel's sheep_gate: a copy in each made a rename four edits, and a
# missed one reopened a fence with no case to see it (the council's third landing review, finding 24). Who is
# unattended is unattended_caller(), below, beside the vendor-neutral marker it extends.
COUNCIL_MARKER = ".council-run"   # in every council run dir (council's fence_root); a box sits two folders under

# ---- the gh gate's PATH entry and the no-token value (docs/vendor-github-parity-redo-2026-12-21.md S9: R4, R20) ----
# A launcher puts wharf's gate folder (`gate/`, its `gh` judging each call) first on a run's PATH and GH_TOKEN to
# GH_NO_TOKEN, which GitHub refuses (401): a gh the gate did not start is signed out, and the gate alone replaces the
# value. A module tool's own gh is not judged, as before: this core, at import, notes whether the first gh on PATH is
# the gate (GH_GATE_FIRST), then drops every gate folder from PATH and a GH_TOKEN holding GH_NO_TOKEN, so the tool's
# gh, git and token() see the host's login. A gate folder is a PATH entry named `gate` whose real folder sits in a
# module whose plugin.json names wharf: any checkout's or install's, never a path this core predicts. A launcher that
# imports the core and starts an agent, and a tool that runs a branch's or a caller's own commands, gives them
# gated_env(): the drop is this process's alone, and their gh is the gate's to judge.
GH_NO_TOKEN = "gh-gate"
_GH_GATE_TOOK = {}   # what the drop took: PATH, its gate entries; GH_TOKEN, the no-token value


def gh_gate_dir(path):
    """Whether PATH (a folder) is a gh gate's: named `gate`, in the wharf module."""
    if os.path.basename(path) != "gate":
        return False
    try:
        with open(os.path.join(os.path.dirname(path), ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
            return json.load(f).get("name") == "wharf"
    except (OSError, ValueError, AttributeError, RecursionError):   # a torn file, a list: no gate
        return False


def gh_gate_split(path_value):
    """(the first gh on PATH_VALUE is a gate's, PATH_VALUE without its gate folders). Only an entry named `gate` (what a
    launcher writes) is resolved; with none on PATH no entry is touched, so a stalled mount there never holds up an
    import. With one, the entries before the first gh are looked up, as a shell's lookup of gh does."""
    if not any(os.path.basename(entry.rstrip("/")) == "gate" for entry in path_value.split(os.pathsep)):
        return False, path_value
    first, kept = None, []
    for entry in path_value.split(os.pathsep):
        if first is None:
            gh = os.path.join(entry or ".", "gh")
            if os.path.isfile(gh) and os.access(gh, os.X_OK):
                first = gh_gate_dir(os.path.dirname(os.path.realpath(gh)))
        if not (os.path.basename(entry.rstrip("/")) == "gate" and gh_gate_dir(os.path.realpath(entry))):
            kept.append(entry)
    return bool(first), os.pathsep.join(kept)


def _gh_gate_drop(env):
    """GH_GATE_FIRST for ENV, which loses the gate's PATH entries and a GH_TOKEN holding GH_NO_TOKEN (R4)."""
    try:
        path = env.get("PATH", "")
        first, kept = gh_gate_split(path)
        if kept != path:
            left = kept.split(os.pathsep)
            _GH_GATE_TOOK["PATH"] = [entry for entry in path.split(os.pathsep) if entry not in left]
            env["PATH"] = kept
        if env.get("GH_TOKEN") == GH_NO_TOKEN:
            _GH_GATE_TOOK["GH_TOKEN"] = env.pop("GH_TOKEN")
        return first
    except Exception:  # cq: broad-except a hook's import never fails over this: the gate judges what is left
        return False


GH_GATE_FIRST = _gh_gate_drop(os.environ)


def gated_env() -> dict:
    """This process's environment with what the drop took put back, the gate's folder first: for a child that is an agent,
    or a branch's or a caller's own command. As it stands where the drop took nothing."""
    env = dict(os.environ)
    if _GH_GATE_TOOK.get("PATH"):
        env["PATH"] = os.pathsep.join(_GH_GATE_TOOK["PATH"] + ([env["PATH"]] if env.get("PATH") else []))
    if "GH_TOKEN" in _GH_GATE_TOOK:
        env.setdefault("GH_TOKEN", _GH_GATE_TOOK["GH_TOKEN"])
    return env


def _config_file(path):
    """(lines, why) for one file, as config_read describes them."""
    try:
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return None, None
    except UnicodeDecodeError:
        return None, "not UTF-8"
    except OSError as e:
        return None, e.strerror or type(e).__name__
    return [l.strip() for l in text.splitlines() if l.strip()], None


# The live layer (live-limits, 2026-11-01): `<config>/live/<name>`, which `regatta limit` writes and
# nothing else does, so the overlay's `--config` never overwrites it and a value changes on its next
# read, with no build and no landing. A layer line `<word>:<value>` (a host, a login, `*`) stands in
# front of the base file's lines, so a reader taking the first line for that word reads the layer's,
# and the base's entry for the same word, on whatever line, is dropped; a layer line with no `<word>:`
# replaces every base line with none (load-max's plain value). An unreadable layer is no layer: the base as ever.
LIVE = "live"
_WORD_RE = re.compile(r"^([^\s:#(]+):")


def live_merge(layer, base):
    """The lines a reader sees: `layer` over `base` (both lists of stripped lines, None for none)."""
    if not layer:
        return base
    words = {m.group(1).lower() for m in map(_WORD_RE.match, layer) if m}
    plain = any(not _WORD_RE.match(l) for l in layer)
    kept, owner = [], None
    for l in base or []:
        # an entry runs on across lines (the overlay writes one word per line: `buildbox:` then `5`), as
        # config_entries and dispatch's parse read it; a plain layer judges each line alone (round 5)
        k, owner = _merge_line(l, words, plain, None if plain else owner)
        if k:
            kept.append(k)
    return list(layer) + kept


def _split_note(l):
    """(tokens before a note, the note's tokens): a note starts at a token opening with `#` or `(`, as dispatch's
    run-cap parse reads it."""
    toks = l.split()
    cut = next((i for i, t in enumerate(toks) if t.startswith(("#", "("))), len(toks))
    return toks[:cut], toks[cut:]


def _merge_line(l, words, plain, owner=None):
    """One config line with the layer's words taken out, entry by entry: a word token and the value tokens after it
    up to the next word (a hand-written `a: 5 b: 6`, or `a:avail=10, rate=40`, which the readers accept). Kept: the
    other words' entries; a value no word stands before unless the layer is plain; the note only beside something
    kept (alone, headroom would read it as a line without `<host>:`; rounds 3 and 4 of the live-limits review).
    OWNER is the entry the line before ended in ("drop", "keep" or None); returned with the line, for the next."""
    head, note = _split_note(l)
    out = []
    for t in head:
        m = _WORD_RE.match(t)
        if m:
            owner = "drop" if m.group(1).lower() in words else "keep"
        if owner == "keep" or (owner is None and not plain):
            out.append(t)
    if out:
        out += note
    # a dropped entry runs on past a note: the overlay splits a note one word per line too (`host-a:`, `5`, `#`,
    # `was`, `4`), and config_entries reads the words after the `#` line as the entry's value (the landing review)
    return " ".join(out), (owner if owner == "drop" or not note else None)


def config_entries(lines):
    """[(word or None, value)] in the lines' order: `host:5`, `host: 5` and `host:avail=10, rate=40` each one entry;
    a value no word stands before is (None, value); notes dropped. What a reader of `<word>:<value>` keys takes."""
    out = []
    for l in lines or []:
        head, _ = _split_note(l)
        for t in head:
            m = _WORD_RE.match(t)
            if m:
                out.append([m.group(1).lower(), t[m.end():]])
            elif out and out[-1][0] is not None:
                out[-1][1] = (out[-1][1] + " " + t).strip()
            else:
                out.append([None, t])
    return [(w, v.strip()) for w, v in out]


def config_project_entries(lines):
    """config_entries for a project-shaped key: a run of bare tokens is one `*` value, as a plain reader joined it
    (`xhigh=400, one=50` on one line, or one word per line as the overlay writes it), never one `*` entry a token, of
    which a reader keeps the first (the S5 build review). A note ends the run: a plain reader stops at its `#`, so
    bare tokens after a note (its words, split one per line) are dropped until the next word's entry."""
    out, noted = [], False
    for l in lines or []:
        head, note = _split_note(l)
        for w, v in config_entries([" ".join(head)]) if head else []:
            if w is None and noted:
                continue
            if w is not None:
                noted = False
            if w is None and out:   # a bare run, or a worded entry's value going on, as config_entries reads it
                out[-1][1] = (out[-1][1] + " " + v).strip()
            else:
                out.append([w or "*", v])
        if note:
            noted = True
    return [(w, v) for w, v in out]


def config_dropped(lines):
    """The bare tokens config_project_entries drops from LINES: those after a note and before the next word's entry."""
    out, noted = [], False
    for l in lines or []:
        head, note = _split_note(l)
        for w, v in config_entries([" ".join(head)]) if head else []:
            noted = noted and w is None
            if noted:
                out += v.split()
        noted = noted or bool(note)
    return out


def config_read(name):
    """(lines, why) for `<config>/<name>`: its non-blank lines, stripped, a UTF-8 BOM dropped, and
    None; (None, None) when there is no such file (ENOENT, nothing else); (None, why) when it
    exists and cannot be read as UTF-8 text — no Full Disk Access, Drive not downloaded, a stray
    encoding. The one reader of the config dir: config_line, config_lines, bin/jev and the check
    below all go through it, so they never disagree on a file. The live layer (above) is merged
    in front: a key with a layer and an unreadable base reads as the layer's lines with the base's why, so a reader
    that refuses an unreadable file still does, and one that reads on takes the layer."""
    lines, why = _config_file(CONFIG / name)
    # a stat first: the declared keys are read only for a key that has a layer file; never `home`, which
    # live_keys' own root lookup reads
    try:
        has_layer = "/" in name and (CONFIG / LIVE / name).is_file()
    except OSError:   # a folder on the way it may not search: no layer, never a raise at the core's import
        has_layer = False
    if has_layer and name in live_keys():
        layer, lwhy = _config_file(CONFIG / LIVE / name)
        if layer and not lwhy:
            # the base's own trouble stays said (a Drive link not downloaded): a reader that raises on it still does
            return live_merge(layer, lines), why
    return lines, why


def config_read_project(name):
    """(entries, why) of a project-shaped key (regatta limit's `project` shape, overhead-roi S5): config_read's lines,
    each file's own entries taken first, a value no word stands before being `*` there (a line written while the key was
    plain), then the layer's over the base's, as the core's limit verb merges them (target_lines). Taken per file because
    merged lines would read a bare line after a project line as that entry's continuation. `why` as config_read gives
    it; entries [] where there is no value. Select with limit_values.project_value."""
    lines, why = config_read(name)
    if why or not lines:
        return [], why
    try:
        has_layer = "/" in name and (CONFIG / LIVE / name).is_file() and name in live_keys()
    except OSError:
        has_layer = False
    layer, lwhy = _config_file(CONFIG / LIVE / name) if has_layer else (None, None)
    base, _ = _config_file(CONFIG / name)

    def norm(ls):
        return ["%s:%s" % (w, v) for w, v in config_project_entries(ls)] if ls else ls
    merged = live_merge(norm(layer), norm(base)) if layer and not lwhy else norm(base) if base else norm(lines)
    return [(w, v) for w, v in config_entries(merged or [])], None


_LIVE_KEYS = None


def live_keys():
    """The keys the live layer may stand over: those a module's `limits` file declares (regatta limit's table),
    read once per process once live/ exists. Any other key ignores a file under live/, so a stray file there never replaces what
    the overlay owns (a deny list, a guarded set; the live-limits review). The live/ folder absent: none, one stat."""
    global _LIVE_KEYS
    if _LIVE_KEYS is None:
        try:
            there = (CONFIG / LIVE).is_dir()
        except OSError:
            there = False
        if not there:
            return frozenset()   # not kept: a layer written later in a long process is still seen
        keys, whole = set(), True
        # the modules beside this core first: it is read at import (config_problems), before regatta_root and
        # _installed_roots are defined, so those join only once they are, and a set read without them is not kept
        bases = list(Path(__file__).resolve().parent.parent.parent.glob("*"))
        try:
            bases += [p for p in ((regatta_root() or Path("/nonexistent")) / "modules").glob("*")]
            bases += [b for _, b in _installed_roots()]
        except NameError:
            whole = False
        except Exception:  # cq: broad-silent read at import: a root that will not read keeps the bases found so far
            pass
        for b in bases:
            try:
                text = (b / "limits").read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            # never the core's own private values (regatta/*: the deny lists, the guarded set), whatever a file declares
            keys |= {l.split()[0] for l in text.splitlines()
                     if l.strip() and not l.lstrip().startswith("#") and not l.split()[0].startswith("regatta/")}
        if not whole:
            return keys
        _LIVE_KEYS = keys
    return _LIVE_KEYS


def config_line(name):
    """The first non-blank line of `<config>/<name>`, or "" when there is none or it cannot be read."""
    return (config_read(name)[0] or [""])[0]


def config_lines(name):
    """`<config>/<name>`'s non-blank lines, or None when there is no such file or it cannot be
    read: a key written empty is an empty list, never the default."""
    return config_read(name)[0]


def launchd_domain(uid=None):
    """The launchd domain this user's jobs load into: `gui/<uid>`, a login's (every host but a builder's), or
    `user/<uid>` where DISPATCH_LAUNCHD_DOMAIN (else `wharf-runs/launchd-domain`) says `user`: a builder user
    has no login session and so no gui domain (the Argon arm's S2, docs/argon-builder-arm-2026-11-03.md,
    "launchd"). Any other word reads as `gui`, today's, so a typo never moves a login's jobs. The one seam
    dispatch, dispatch-queue, dispatch-rc and kicklib build a target from; systemd-launchctl takes both."""
    uid = os.getuid() if uid is None else uid
    word = (os.environ.get("DISPATCH_LAUNCHD_DOMAIN") or config_line("wharf-runs/launchd-domain") or "gui").strip()
    return "%s/%d" % ("user" if word == "user" else "gui", uid)


def launchd_session_keys(domain=None):
    """Extra plist keys for jobs without a GUI login session."""
    return {"LimitLoadToSessionType": "Background"} if (domain or launchd_domain()).startswith("user/") else {}


# ---- the core's private values (B2b; README, "Private values") --------------------------------
# Each is one file under <config>/regatta/, which the overlay writes; the core carries only a
# neutral default. Where the overlay is installed (the `regatta/overlay` marker), a key it
# must write and did not — or one that cannot be read — is an ImportError naming the keys: a
# guarded source sent unrefused, every closing line and relay missed would each be silent.
# `regatta/orca-deny` left the list with deny-drift (2026-11-03): read by nothing, as ORCA_ROW has no deny
# list; an overlay that still writes it is harmless, and `regatta check` notes it. Hooks already fail closed (the deny hooks) or quiet (the rest) on an
# import error of the core, the no-core path. Without the overlay (a stranger's install) an absent
# key is its default. A path key must be absolute after `~`: relative, it would resolve against
# whatever the cwd happens to be.
OVERLAY_KEYS = ("owner", "guarded", "log-dir", "projects")
PATH_KEYS = ("log-dir", "projects")


def overlay_installed(dangling_too=False):
    """An overlay is installed here: the config dir's `regatta/overlay` marker, which the overlay
    writes (since B14a, 2026-10-23). The only marker since B14b, which dropped the `legacy` file
    and `REGATTA_LEGACY` with the shims; every reader of "an overlay is installed" asks this. DANGLING_TOO
    takes a marker link whose target is gone as installed too: the guard list's reader (an overlay was meant
    here, so its guard list is required), never the import's config_problems()."""
    marker = CONFIG / "regatta" / "overlay"
    return os.path.lexists(marker) if dangling_too else marker.exists()


def config_problems():
    """One line per private-value key that is wrong: missing (where the overlay is installed),
    unreadable, or a relative path. [] when all is well. `regatta check` prints them."""
    overlay = overlay_installed()
    out = []
    for k in OVERLAY_KEYS:
        lines, why = config_read("regatta/" + k)
        if why:
            out.append("regatta/%s unreadable (%s)" % (k, why))
        elif lines is None:
            if overlay:
                out.append("regatta/%s missing" % k)
        elif k in PATH_KEYS and lines and not os.path.isabs(os.path.expanduser(lines[0])):
            out.append("regatta/%s is not an absolute path: %s" % (k, lines[0]))
    return out


# `regatta check` loads this module with _REGATTA_CHECK set, to report the problems instead of
# dying of them; no other caller has a way round the error, by design.
CONFIG_PROBLEMS = config_problems()
if CONFIG_PROBLEMS and not globals().get("_REGATTA_CHECK"):
    raise ImportError("regatta: config incomplete in %s: %s — run your overlay's bootstrap.sh --config"
                      % (CONFIG, "; ".join(CONFIG_PROBLEMS)))

# The owner the closing lines address and the start rules trust (`regatta/owner`, one line, as the
# owner writes it). Absent, the lines address no one and the override marker is `owner`'s. Not
# OWNER: the worktree lock's OWNER_FILE and write_owner are another owner.
OWNER_NAME = config_line("regatta/owner")


def _path_key(name, default):
    v = config_line("regatta/" + name)
    return Path(v).expanduser() if v and os.path.isabs(os.path.expanduser(v)) else default


# The projects folder repos are named under (bin/secrets, cloned_repos): `regatta/projects`, a
# leading `~` the home folder at load, else `projects` in the home folder.
PROJECTS = _path_key("projects", Path.home() / "projects")
# Where bin/jev's and bin/gate's usage logs go: `regatta/log-dir`, else .local/state/regatta.
LOG_DIR = _path_key("log-dir", Path.home() / ".local" / "state" / "regatta")


# ---- attribution: a session, or the sessions under a folder, counted to a project --------------
# Work done in one repo for another project (a session in a lean repo, because the other's context
# is heavy) belongs to the other in every reader of per-project time or cost. One file of JSON
# lines, `~/.local/state/regatta/attribution.jsonl` whatever `regatta/log-dir` says (an overlay may
# point that at usage data; `regatta/attribution` in the config dir moves the file, written empty it
# turns attribution off); append-only, never rewritten by code:
#   {"ts": ISO, "project": "<folder under projects>", "session": "<sessionId>" | "path": "<glob>", "why": "…"}
# `path` is a glob relative to the projects folder, a worktree's `.claude/worktrees/<topic>` part
# kept; it matches that folder and every folder under it. Resolution per (session, cwd): a session
# row wins, else a path row, else None (the reader's own project); among rows of one kind the
# newest `ts` wins, a row without a readable `ts` is the oldest, a later line breaks a tie.
# The key is optional and read only by reports, so it is checked here, when used, never in
# config_problems(): a bad value there would fail every hook's import. A relative or unreadable
# value turns attribution off with one line on stderr. Resolved once per process, as the rows are:
# a report asks for every prompt and cost row.
_ATTRIBUTION = {}
_ATTRIBUTION_FILE = []


def attribution_file():
    """The attribution file, or None when it is turned off."""
    if not _ATTRIBUTION_FILE:
        lines, why = config_read("regatta/attribution")
        f = Path.home() / ".local" / "state" / "regatta" / "attribution.jsonl"
        if why or (lines and not os.path.isabs(os.path.expanduser(lines[0]))):
            import sys
            print("regatta: regatta/attribution %s: attribution off"
                  % ("unreadable (%s)" % why if why else "is not an absolute path: " + lines[0]), file=sys.stderr)
            f = None
        elif lines is not None:
            f = Path(lines[0]).expanduser() if lines else None
        _ATTRIBUTION_FILE.append(f)
    return _ATTRIBUTION_FILE[0]


def under_projects(cwd, root=None):
    """`cwd` as a path under the projects folder (`root`, else PROJECTS), another home's prefix read
    as this one's (a path from the other Mac's transcripts); None outside it."""
    p = (str(cwd) if cwd else "").rstrip("/")
    root = str(Path(root).expanduser() if root else PROJECTS).rstrip("/")
    if p.startswith(root + "/"):
        return p
    rp, pp = Path(root).parts, Path(p).parts
    if len(rp) >= 3 and len(pp) > len(rp) and pp[len(rp) - 1] == rp[-1] and pp[:len(rp) - 2] == rp[:-2]:
        return root + "/" + "/".join(pp[len(rp):])
    return None


def projects_rel(cwd, root=None):
    """A folder relative to the projects folder, a worktree's part kept; None outside it."""
    p = under_projects(cwd, root)
    return p[len(str(Path(root).expanduser() if root else PROJECTS).rstrip("/")) + 1:] if p else None


def _attribution_ts(v):
    import datetime as dt
    try:
        t = dt.datetime.fromisoformat(str(v).strip().replace("Z", "+00:00"))
    except ValueError:
        return dt.datetime.min.replace(tzinfo=dt.timezone.utc)
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)


def attribution_rows():
    """The rows as the reader resolves them, read once per process: {"file", "rows", "session":
    {id: row}, "path": [rows, newest first]}; each row {n, ts, project, kind, key, why}. No file, or
    attribution off, is no rows. A line that is no row (not JSON, not an object, no `project`, not
    exactly one of `session` and `path`) is skipped with one warning on stderr."""
    f = attribution_file()
    if str(f) in _ATTRIBUTION:
        return _ATTRIBUTION[str(f)]
    out = {"file": f, "rows": [], "session": {}, "path": []}
    _ATTRIBUTION[str(f)] = out
    try:
        lines = f.read_text(encoding="utf-8", errors="replace").splitlines() if f else []
    except OSError:
        lines = []
    rows = []
    for n, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            d = json.loads(line)
        except ValueError:
            d = None
        d = d if isinstance(d, dict) else {}
        kinds = [k for k in ("session", "path") if d.get(k)]
        if not (isinstance(d.get("project"), str) and d["project"].strip("/ ") and len(kinds) == 1
                and isinstance(d[kinds[0]], str)):
            import sys
            print("regatta: %s line %d is not an attribution row: skipped" % (f, n), file=sys.stderr)
            continue
        rows.append({"n": n, "ts": d.get("ts") or "", "when": _attribution_ts(d.get("ts")),
                     "project": d["project"].strip("/ "), "kind": kinds[0], "key": d[kinds[0]],
                     "why": d.get("why") if isinstance(d.get("why"), str) else ""})
    out["rows"] = rows
    for r in sorted(rows, key=lambda r: (r["when"], r["n"]), reverse=True):
        if r["kind"] == "session":
            out["session"].setdefault(r["key"], r)
        else:
            out["path"].append(r)
    return out


def attribution_match(session=None, cwd=None, root=None):
    """The row that attributes (session, cwd): a session row, else the newest path row whose glob is
    the folder or a parent of it; None when nothing does. `root` is the projects folder the globs are
    relative to (default PROJECTS)."""
    idx = attribution_rows()
    r = idx["session"].get(session) if session else None
    if r:
        return r
    rel = projects_rel(cwd, root)
    if rel is not None:
        for r in idx["path"]:
            g = r["key"].strip("/")
            if g and (fnmatch.fnmatchcase(rel, g) or fnmatch.fnmatchcase(rel, g + "/*")):
                return r
    return None


def attribution(session=None, cwd=None, root=None):
    """The project a session is attributed to, or None: the one reader of the attribution file
    (`regatta attribution`'s rows), for every report of time or cost by project."""
    r = attribution_match(session, cwd, root)
    return r["project"] if r else None


def regatta_root():
    """The regatta checkout this core belongs to: the monorepo above this file when it runs from
    one (a source shim sets `__file__` to the core's own path, so through a shim this is the
    checkout the shim found), else `$REGATTA_HOME`, else the `home` file (C2's order: a plugin
    cache on a Mac with a clone named there finds the clone); None when none of these names one."""
    for p in Path(__file__).resolve().parents:
        if (p / MARKETPLACE).is_file() and (p / "modules").is_dir():
            return p
    for v in (os.environ.get("REGATTA_HOME"), config_line("home")):
        if v and (Path(v).expanduser() / "modules").is_dir():
            return Path(v).expanduser()
    return None


def _installed_roots():
    """installPath of each `<plugin>@regatta` row Claude Code recorded: user scope, plus project
    scope where the cwd is inside the row's projectPath — the registry read back, never a cache
    path predicted."""
    f = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude").expanduser() / "plugins" / "installed_plugins.json"
    try:
        plugins = json.loads(f.read_text(encoding="utf-8")).get("plugins") or {}
    except (OSError, ValueError, AttributeError):
        return []
    try:
        cwd = os.path.realpath(os.getcwd())
    except OSError:   # the cwd was removed under us (a worktree removed after its merge): user rows only
        cwd = None
    out = []
    # A registry of the wrong shape is no registry: tool() is read at a deny hook's import, where a
    # raise is exit 1 and an allow (B5 review: a list for "plugins", a number for a path).
    if not isinstance(plugins, dict):
        return []
    for key, rows in plugins.items():
        if not isinstance(key, str) or not key.endswith("@regatta") or not isinstance(rows, list):
            continue
        for row in rows:
            if not isinstance(row, dict) or not isinstance(row.get("installPath"), str) or not row["installPath"]:
                continue
            pp = row.get("projectPath")
            if row.get("scope") == "user" or (cwd and isinstance(pp, str) and pp
                                              and (cwd + os.sep).startswith(os.path.realpath(pp) + os.sep)):
                out.append((key.split("@")[0], Path(row["installPath"])))
    return out


def overlay_root():
    """The overlay's checkout, the path its `regatta/overlay` marker holds, or None. Since B14b
    (2026-10-23) no tool of a module is looked up there: it keeps only the shims a launcher names,
    its private files and its own scripts. A caller wants it for those, never for a module's tool."""
    v = config_line("regatta/overlay")
    return Path(v).expanduser() if v else None


legacy_root = overlay_root   # the old name (B1 to B14a), for a module copy older than B14b; read the marker

_C_TOKEN_RE = re.compile(r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|/\*.*?\*/|//[^\n]*', re.S)
_LAUNCHER_REPO_RE = re.compile(r'(?<![\w-])projects/([^/"\\\s%]+)/bin(?:/|["\s\\])')


def launcher_bin():
    """The folder the host launcher's allowlist names: `wharf-runs/launcher-bin`, else the overlay's `bin/`,
    or None. A Path to the bin folder itself, so flipping the overlay marker off the layer never moves the
    launchers' compiled path (docs/coding-scope-2026-12-05.md S2)."""
    v = config_line("wharf-runs/launcher-bin")
    if v:
        return Path(v).expanduser()
    ov = overlay_root()
    return ov / "bin" if ov else None


def launcher_repo(source=None):
    """The launcher repo's folder name, parsed from wharf-runs' copy of claude-host.c's compiled path
    (`projects/<name>/bin`), never from `wharf-runs/launcher-bin` or the overlay marker, so no config-table
    edit moves the gates (docs/coding-scope-2026-12-05.md S2). None when the source is absent or ambiguous."""
    if source:
        src = Path(source)
    else:
        mod = module_path("wharf-runs")
        src = (mod / "bin" / "claude-host.c") if mod else None
        if not (src and src.is_file()):
            src = tool("claude-host.c")
    if not src or not src.is_file():
        return None
    try:
        text = src.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    names = set()
    for tok in _C_TOKEN_RE.findall(text):
        if tok.startswith('"'):
            for m in _LAUNCHER_REPO_RE.finditer(tok):
                names.add(m.group(1))
    return next(iter(names)) if len(names) == 1 else None


TOOL_DIRS = ("bin", "libexec", "hooks")   # libexec: a tool reached as `regatta <name>`, kept off PATH (C1)


def tool(name):
    """The path of a peer's executable or script, or None — the one lookup for every optional
    edge, so a missing module is a fallback its caller names, never a stack trace."""
    if not name or "/" in name or name in (".", ".."):
        return None
    root = regatta_root()
    if root:
        for d in TOOL_DIRS:
            hits = sorted(p for p in (root / "modules").glob("*/%s/%s" % (d, glob.escape(name))) if p.is_file())
            if hits:
                return hits[0]
    for _plugin, base in _installed_roots():
        for d in TOOL_DIRS:
            if (base / d / name).is_file():
                return base / d / name
    return None   # the overlay's checkout is no fallback since B14b: its shims are gone


def module_path(name):
    """Where module `name` is: `<root>/modules/<name>` or its installPath, else None (`regatta has`)."""
    root = regatta_root()
    if root and (root / "modules" / name / ".claude-plugin" / "plugin.json").is_file():
        return root / "modules" / name
    for plugin, base in _installed_roots():
        if plugin == name and base.is_dir():
            return base
    return None


def load_source(name, path):
    """What `SourceFileLoader(name, path)`'s load_module() did, without load_module(), which Python 3.15 removed:
    the module is sys.modules[name]; a second load re-runs the file into the same object, re-bound to the new path; a
    failed first load leaves no entry behind (docs/code-quality-2026-11-09.md S4, its probe the 3.9/3.14/3.15 proof).
    The one loader of a peer's file; a file that runs without this core keeps a copy, `_load_source`, held equal to
    this by the core's check (tests/load_source.py)."""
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


def _lstat_there(path: "str | os.PathLike") -> bool:
    """True when PATH exists or is a link (dangling included); False when absent; raises OSError (e.g. PermissionError)
    when an ancestor cannot be searched (Python 3.14's Path.exists() stopped raising there; issue [registry-shut-314])."""
    try:
        os.lstat(path)
        return True
    except (FileNotFoundError, NotADirectoryError):
        return False


def repos_json():
    """The registry of repos: `CLAUDE_REPOS_JSON`, else `<config>/wharf/repos.json` (a dangling link
    to it or an unsearchable folder included: its read fails, never "no registry"), else None. The one reader every
    caller goes through (C3)."""
    v = os.environ.get("CLAUDE_REPOS_JSON")
    if v:
        return Path(v)
    p = CONFIG / "wharf" / "repos.json"
    try:
        return p if _lstat_there(p) else None   # a dangling link is a registry gone, not none
    except OSError:
        return p   # an unsearchable folder: read_registry() reads it as unreadable, never absent


def guarded_repos():
    """Names of the repos whose text never leaves the Mac: the registry's top-level `guarded`
    list, never a literal in public code; () when there is none (G32: its callers move in B6)."""
    p = repos_json()
    try:
        g = json.loads(p.read_text(encoding="utf-8")).get("guarded") if p else None
    except (OSError, ValueError, AttributeError):
        return ()
    return tuple(x for x in g if isinstance(x, str)) if isinstance(g, list) else ()


# Scopes — the groups of repos in the registry's `scopes` (wharf's bin/scopes writes their
# workspace files). A scope flagged `"confidential": true` is a node nothing outside it reads
# (knowledge-layers design D3, 2026-10-20), and its `login` is the account label its runs start
# on (`account pick --repo`); its `yard` is the host that drives its ships (skipper-resilience S2).
# These are the one reader of those keys: the fence, the passes, sheep_gate, wharf and bin/scopes
# all ask here, never repos.json themselves.

def scope_registry(path=None):
    """(repos, scopes) from the registry — `path`, else repos_json(); ({}, {}) when it cannot be
    read. Never raises."""
    p = Path(path) if path else repos_json()
    try:
        d = json.loads(p.read_text(encoding="utf-8")) if p else {}
        repos, scopes = d.get("repos") or {}, d.get("scopes") or {}
        return (repos, scopes) if isinstance(repos, dict) and isinstance(scopes, dict) else ({}, {})
    except (OSError, ValueError, AttributeError):
        return {}, {}


def read_registry(path=None):
    """(registry, unreadable) from one parse — `path`, else repos_json(): the registry as a dict, or
    None; unreadable is registry_unreadable's verdict. A caller that judges the tear and then reads a
    scope passes the dict on (scope_of_repo's `reg`), so the two never read two different files
    (helm's task_mode, the follow-ups' landing review). Never raises."""
    p = Path(path) if path else repos_json()
    try:
        if not p or not _lstat_there(p):
            return None, False   # a dangling link reads below and fails: unreadable (its target moved)
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return None, True
    ok = isinstance(d, dict) and isinstance(d.get("repos") or {}, dict) and isinstance(d.get("scopes") or {}, dict)
    # a confidential scope whose `repos` is no list reads as no members, which is open: torn, here, so every
    # fence that asks registry_unreadable() fails closed on it, not only S6's gates (the fifth landing review)
    return (d, False) if ok and not registry_malformed(d) else (None, True)


def registry_unreadable(path=None):
    """True when a registry file is there but its repos or scopes cannot be read — a torn write,
    conflict markers, a non-object, a confidential scope whose `repos` is no list. scope_registry() reads that as no scopes at all, which is open;
    a fence asks this first and fails closed on it. False with no registry file. Never raises."""
    return read_registry(path)[1]


def repo_host_policy(repo, reg, me=None):
    """(ordered hosts or None, deciding scope, clone hosts).

    Missing lists inherit; present lists only narrow, including []. Every matching scope
    counts, so an open umbrella cannot hide a confidential scope. None with no deciding scope
    is the whole fleet; None with a deciding scope is a confidential scope without berths,
    which never inherits the fleet: placement stays on the judging host alone (its node-local
    queue, as before berths existed) and nothing clones by inheritance. ME, the judging host
    (berth's placement), narrows that fallback by the open scopes' berths too: [me] where they
    admit it, [] where not; without ME the fallback stays None (clones judge no host here). The
    caller supplies one readable registry.
    """
    key = repo_key(repo)
    spec = (reg.get("repos") or {}).get(key) or {}
    hosts = spec.get("hosts") if isinstance(spec, dict) else None
    order, deciding, local = None, None, None
    secret, secret_by = None, None   # the order confidential scopes' berths alone give
    opened = None   # the hosts every open scope's berths allow (lower-cased), or None where none has berths
    for name, sc in (reg.get("scopes") or {}).items():
        if not isinstance(sc, dict) or scope_of_repo(repo, reg={"scopes": {name: sc}})[0] != name:
            continue
        if "berths" not in sc:
            if sc.get("confidential") is True and local is None:
                local = name
            continue
        values = sc.get("berths")
        values = [h for h in values if isinstance(h, str) and h.strip()] if isinstance(values, list) else []
        if order is None:
            order, deciding = values, name
        else:
            allowed = {h.lower() for h in values}
            order = [h for h in order if h.lower() in allowed]
        if sc.get("confidential") is True:
            secret, secret_by = (values, name) if secret is None else \
                ([h for h in secret if h.lower() in {v.lower() for v in values}], secret_by)
        else:
            mine = {h.lower() for h in values}
            opened = mine if opened is None else opened & mine
    if local is not None:
        # a confidential scope with no berths inherits no open scope's berths (an umbrella's included): another
        # confidential scope's give the order, else the judging host alone and nothing cloned by inheritance. An open
        # scope's berths still narrow what a list gives (present lists only narrow), the judging-host fallback (ME) too.
        order, deciding = (secret, secret_by) if secret is not None else (None, local)
        if order is not None and opened is not None:
            order = [h for h in order if h.lower() in opened]
    if isinstance(spec, dict) and "hosts" in spec:
        values = [h for h in hosts if isinstance(h, str)] if isinstance(hosts, list) else []
        allowed = {h.lower() for h in values}
        if order is None and local is not None and opened is not None:
            values = [h for h in values if h.lower() in opened]
        order = values if order is None else [h for h in order if h.lower() in allowed]
    if order is None and local is not None and opened is not None and me:
        # the judging-host fallback, narrowed as every present list is: an open scope's berths that leave ME out give
        # no host (main placed such a repo on those berths; the fallback must not widen past them)
        order = [me.lower()] if me.lower() in opened else []
    return order, deciding, hosts


def repo_clones_on(repo, reg, host):
    """Whether HOST clones REPO by registry REG (one readable parse): the repo's explicit `hosts` list as it stands
    (main's clone rule: the owner's word may name a clone host the scope's berths leave out; `[]` is GitHub-only),
    else repo_host_policy's order. With no order, a confidential scope without berths clones nothing by inheritance,
    and the fleet inherits only through a scope that takes the repo: a repo in no scope with no `hosts` clones nowhere.
    Host names compare lower-cased. wharf's `repos --clone`, rc-hosts and wharf's scopes check read clones here
    (scope-hosts-readers, 2026-12-02), so a registry that drops an open repo's `hosts` narrows none of them."""
    key = repo_key(repo)
    spec = (reg.get("repos") or {}).get(key)
    me = (host or "").lower()
    explicit = spec.get("hosts") if isinstance(spec, dict) else None
    if isinstance(explicit, list):
        return me in {h.lower() for h in explicit if isinstance(h, str)}
    order, deciding, _ = repo_host_policy(repo, reg)
    if order is None:
        return deciding is None and any(
            isinstance(sc, dict) and scope_of_repo(repo, reg={"scopes": {n: sc}})[0] == n
            for n, sc in (reg.get("scopes") or {}).items())
    return me in {h.lower() for h in order}


def owner_scopes(reg, projects_dir=None):
    """REG's scopes with each absolute entry under PROJECTS_DIR (the owner's projects folder; default this process's
    PROJECTS) rewritten to the key the owner's process makes of it, so scope_members, scope_of_repo and repo_clones_on
    read it as the owner's would; an entry outside that folder stays as written. For a root process judging the owner's
    registry (builder-host): root's projects folder is not the owner's."""
    base = os.path.normpath(str(projects_dir or PROJECTS))

    def rel(entry):
        if not (isinstance(entry, str) and entry.startswith("/")):
            return entry
        e = os.path.normpath(entry)
        if not e.startswith(base + "/"):
            return entry
        # a worktree's path is its checkout's key, folded as repo_key folds it (the build review)
        parts = os.path.relpath(e, base).split("/")
        for i in range(len(parts) - 1):
            if parts[i] == ".claude" and parts[i + 1] == "worktrees":
                return "/".join(parts[:i]) or entry
        return "/".join(parts)

    return {n: (dict(sc, repos=[rel(e) for e in sc["repos"]]) if isinstance(sc, dict) and isinstance(sc.get("repos"), list)
                else sc) for n, sc in (reg.get("scopes") or {}).items()}


def confidential_takes(reg, key, projects_dir=None):
    """True when a confidential scope of REG takes repo key KEY, each scope judged alone (an open umbrella hides none),
    its absolute entries read against PROJECTS_DIR (owner_scopes), and one outside that folder taking every key that is
    a tail of its path keeping a literal part (`nx/*`, `client-*`; never a bare `*`, `?` or `[…]` alone): fails closed
    whoever runs it. A
    confidential scope whose `repos` is no list raises TypeError (scope_of_repo)."""
    repos = reg.get("repos") or {}
    base = os.path.normpath(str(projects_dir or PROJECTS))
    bases = {base, os.path.realpath(base)}
    for s, c in owner_scopes(reg, projects_dir).items():
        if not (isinstance(c, dict) and c.get("confidential") is True):
            continue
        if scope_of_repo(key, reg={"scopes": {s: c}, "repos": repos})[0] == s:
            return True
        for e in c.get("repos") or []:
            if isinstance(e, str) and e.startswith("/"):
                # an absolute glob spanning the owner's projects folder (`/owner/*`): owner_scopes keeps it absolute,
                # and entry_takes matches it against this process's PROJECTS, not the owner's (the landing review)
                if is_glob(e) and any(fnmatch.fnmatchcase(os.path.join(b, key), e) for b in bases):
                    return True
                parts = [x for x in e.split("/") if x]
                # a part with any literal text counts (`client-*`, the build review): only a tail of bare patterns
                # (`*`, `?`, `[ab]`) would take every key
                if any(fnmatch.fnmatchcase(key, "/".join(parts[i:])) for i in range(len(parts))
                       if any(re.sub(r"\[[^]]*\]|[*?]", "", x) for x in parts[i:])):
                    return True
    return False


def open_scope_repos(reg, host, projects_dir=None, guarded=None):
    """The repo keys a builder host HOST (`<host>-gpt`, `<host>-agy`) takes, sorted: every registry key a scope
    not marked confidential lists (scope_members: listed keys, and globs over the registry's keys), bar a key any
    confidential scope takes (each judged alone by scope_of_repo, so an open umbrella hides none), one with no GitHub
    remote, one the guarded list names (GUARDED, case-folded names; default this process's guarded_names: the vendor
    fence refuses a vendor run on such a repo, fenced_scopes, so a builder never holds its text), and one repo_clones_on
    leaves HOST out of (a repo's own `hosts`, `[]` GitHub-only included, or its scopes' berths: the owner's lists narrow
    a builder as they narrow any host). The rule behind builder-host's queue-repos,
    its clones and its check (the owner, 2026-12-06: every open repo on every builder). REG: one readable parse; a
    confidential scope whose `repos` is no list raises TypeError (scope_of_repo), which a caller reads as unread.

    An absolute entry depends on whose projects folder reads it, and builder-host judges as root, whose folder is not
    the owner's (builder-open-repos' review): a confidential scope's absolute entry also takes every key that is a
    tail of its path where it is outside PROJECTS_DIR (fails closed, whoever runs it), and an entry inside PROJECTS_DIR
    (the owner's projects folder; default this process's PROJECTS) is the key the owner's process makes of it."""
    repos, scopes = reg.get("repos") or {}, reg.get("scopes") or {}
    if not isinstance(repos, dict) or not isinstance(scopes, dict):
        raise TypeError("the registry's repos or scopes is no object")
    scopes = owner_scopes(reg, projects_dir)
    reg = dict(reg, scopes=scopes)
    shut = {n for n, sc in scopes.items() if isinstance(sc, dict) and sc.get("confidential") is True}
    folded = guarded_names(reg) if guarded is None else {x.casefold() for x in guarded}
    out = set()
    for n, sc in scopes.items():
        if not isinstance(sc, dict) or n in shut:
            continue
        for key in scope_members(sc, repos):
            spec = repos.get(key)
            if not isinstance(spec, dict) or not isinstance(spec.get("github"), str) or not spec["github"].strip():
                continue
            if key.casefold() in folded or os.path.basename(key).casefold() in folded:
                continue   # fenced_scopes' own guarded match
            if confidential_takes(reg, key, projects_dir):
                continue
            if repo_clones_on(key, reg, host):
                out.add(key)
    return sorted(out)


def _tenant_entry(e):
    """A tenant's `repos` entry as a key (account's tenant_entry, yard-node's tenant_key): "/" and leading "./"
    stripped; None for a non-string, an empty one, an absolute one or one under `~`."""
    if not isinstance(e, str) or e.startswith(("/", "~")):
        return None
    while e.startswith("./"):
        e = e[2:]
    return e.strip("/") or None


def _confine_key(e):
    """A `confined` entry as lighthouse's account reads it (confine_entry): a relative key, "./" and "/" stripped;
    None for a non-string, an absolute or `~` entry, or one with a `.` or `..` segment."""
    e = _tenant_entry(e)
    return e if e and not any(s in (".", "..") for s in e.split("/")) else None


def antigravity_confinement(accounts, tenants):
    """The entries an Antigravity builder's repos are narrowed to by the owner's routing confinement, or None for none.

    A builder signs in to Antigravity on its own home, but its builds are judged at the start by the owner's published
    routing verdict for the owner's enabled antigravity rows (agybuild's _builder_fence_gate: dispatch-rc's
    _antigravity_fences, a repo allowed where one row's account fence allows it), and a refused repo is held for a
    person, never refused at the claim. So a builder whose rows the owner's tenancy confines (a tenants-file entry's
    `confined`, or its first-form `confine`) takes only what one of those rows may run (builder-open-repos' build
    review, 2026-12-06: the owner's agy row was confined to one of 46 open repos, and every other open repo's agy draw
    would have been claimed and held).

    ACCOUNTS: the owner's accounts registry object, or None where there is none; TENANTS: the owner's tenants object,
    or None. Narrowing only, so it fails closed: an enabled antigravity row no confinement names narrows nothing
    (None); with every row confined, the union of their entries; with no enabled row, [] (the owner publishes no
    verdict, so every build is held); with no accounts registry, the union of every label's confinement where any is
    written. A value that is no non-empty list of entries that read confines its label to nothing, a `confined` that is
    no object confines every row to nothing, and a label two tenants name to nothing. Raises ValueError where ACCOUNTS
    or TENANTS is no object, or ACCOUNTS has no `accounts` list."""
    per, broken = {}, False
    if tenants is not None:
        if not isinstance(tenants, dict):
            raise ValueError("the tenants file is no object")
        for t in tenants.values():
            if not isinstance(t, dict):
                continue
            for field in ("confined", "confine"):
                c = t.get(field)
                if c is None:
                    continue
                if not isinstance(c, dict):
                    broken = True
                    continue
                for label, v in c.items():
                    if not isinstance(label, str):
                        continue
                    keys = [_confine_key(x) for x in v] if isinstance(v, list) and v else [None]
                    keys = [] if None in keys else list(dict.fromkeys(keys))
                    if label in per and per[label] != keys:
                        keys = []   # two tenants (or both fields) name it otherwise: account's doctor case, to nothing
                    per[label] = keys
    if accounts is None:
        if broken:
            return []
        return sorted({k for v in per.values() for k in v}) if per else None
    rows = accounts.get("accounts") if isinstance(accounts, dict) else None
    if not isinstance(rows, list):
        raise ValueError("the accounts registry has no accounts list")
    labels = [r["label"] for r in rows if isinstance(r, dict) and r.get("provider") == "antigravity"
              and r.get("enabled", True) is not False and isinstance(r.get("label"), str) and r["label"].strip()]
    if broken:
        return []
    if any(l not in per for l in labels):
        return None
    return sorted({k for l in labels for k in per[l]})


def confinement_holds(key, entries):
    """KEY is covered by one of ENTRIES (antigravity_confinement's), as account's confine matches: equal, a glob over
    the key (its `*` spans `/`), or a literal entry that is a folder above it."""
    return any(key == e or fnmatch.fnmatchcase(key, e) or key.startswith(e + "/") for e in entries if e)


def _tenant_logins(t):
    logins = t.get("logins") if isinstance(t, dict) else None
    logins = [logins] if isinstance(logins, str) else logins
    return [l for l in logins if isinstance(l, str)] if isinstance(logins, list) else []


def _tenant_confined(t):
    c = t.get("confined") if isinstance(t, dict) else None
    if not isinstance(c, dict):
        return {}
    return {l: (list(dict.fromkeys(_confine_key(x) for x in v))
                if isinstance(v, list) and v and all(isinstance(x, str) and _confine_key(x) for x in v) else [])
            for l, v in c.items() if isinstance(l, str)}


def _tenant_members(t):
    """Every label a tenants-file entry makes the tenant's (account's tenant_members): `logins` then `confined`."""
    return list(dict.fromkeys(_tenant_logins(t) + list(_tenant_confined(t))))


def _node_routing_only(name, t, node_routing):
    """Node-up's routing-only `agy-routing` entry (no repos, no logins): never a tenant owning logins of its own."""
    return (node_routing and name == "agy-routing" and isinstance(t, dict)
            and t.get("repos") in (None, []) and t.get("logins") in (None, []))


def _tenant_label_confinement(t, label):
    """(is_confined, allowed_entries) for LABEL in tenant object T, matching account's tenant_closed + tenant_confined."""
    if not isinstance(t, dict):
        return False, []
    if ((t.get("confined") is not None and not isinstance(t.get("confined"), dict))
            or (t.get("confine") is not None and not isinstance(t.get("confine"), dict))):
        return True, []
    conf = _tenant_confined(t)
    first = _tenant_confined({"confined": t.get("confine")})
    if label not in conf and label not in first:
        return False, []
    return True, conf[label] if label in conf else []


def builder_tenancy_refusal(label, host, tenants, vault="", read_reg=None, projects_dir=None, guarded_lines=None,
                            node_routing=False, owner_tenant=None, tenants_unread=False):
    """Why LABEL's sign-in may not go to the builder user HOST (`<base>-<vendor>`), or None: the shared builder tenancy
    rule for account-tokens (delivery) and builder-host (reporting). No tenants written passes. A tenants file that
    does not read refuses. A login in no tenant is the owner's, bar node-up's routing-only `agy-routing` entry when
    NODE_ROUTING holds (never a Mac's confined-only entry). The owner tenant is the one tenant holding VAULT (or on a
    node, OWNER_TENANT); every other tenant's logins are refused. A confined login (`confined`, or #350's `confine`,
    which confines to nothing) passes only where an entry of its confinement holds one of HOST's open_scope_repos."""
    if tenants_unread or (tenants is not None and (not isinstance(tenants, dict) or "(tenancy unread)" in tenants)):
        return "the tenants file does not read"
    if tenants is None:
        return None
    mine = [n for n, t in tenants.items()
            if isinstance(t, dict) and not _node_routing_only(n, t, node_routing) and label in _tenant_members(t)]
    confined, allowed = False, []
    if mine:
        v = (vault or "").strip().strip("/")
        owners = [n for n, t in tenants.items() if v and isinstance(t, dict) and isinstance(t.get("repos"), list)
                  and confinement_holds(v, [e for e in (_tenant_entry(r) for r in t["repos"]) if e])]
        if node_routing and isinstance(owner_tenant, str) and re.fullmatch(r"tenant-[0-9a-f]{8}", owner_tenant.strip()):
            named = owner_tenant.strip()
            if isinstance(tenants.get(named), dict):
                owners = sorted(set(owners) | {named})
        if len(owners) != 1 or owners[0] == "agy-routing":
            return "the vault has no single owner tenant, so builder-host takes no tenant's repos as the owner's"
        if any(n != owners[0] for n in mine):
            return "it belongs to a tenant other than the vault's owner, whose repos builder-host keeps off every builder"
        confined, allowed = _tenant_label_confinement(tenants[owners[0]], label)
    if node_routing and _node_routing_only("agy-routing", tenants.get("agy-routing"), True):
        r_conf, r_allowed = _tenant_label_confinement(tenants["agy-routing"], label)
        if r_conf:
            if not confined:
                confined, allowed = True, r_allowed
            elif allowed != r_allowed:
                allowed = []
    if not confined:
        return None
    reg, torn = (read_reg or read_registry)()
    if torn:
        return "the scope registry does not read"
    if projects_dir is None and guarded_lines is None:
        keys = open_scope_repos(reg or {}, host)
    else:
        g = guarded_names(reg or {}, lines=guarded_lines) if guarded_lines is not None else None
        keys = open_scope_repos(reg or {}, host, projects_dir=projects_dir, guarded=g)
    if any(confinement_holds(k, allowed) for k in keys):
        return None
    return "its confinement holds no open-scope repo this builder takes"


def configured_hosts():
    """The host names this host's own config gives, lower-cased: `lighthouse/hosts`, `wharf/hosts`,
    `wharf-runs/dispatch-host`, and the host half of each `wharf-runs/ssh` and `wharf-runs/features` line (a line with
    no `:` continues the one before, as the overlay writes a value one word per line, so it names no host; a note after
    `#` or `(` is cut). No network and no hosts ref: a node registered only on the ref is not here (berth's fleet_hosts
    reads it). For a reader that must tell a known host from a typo once the registry stops listing every host on a
    repo's `hosts` (scope-hosts-readers). Never raises."""
    out = set()
    for key in ("lighthouse/hosts", "wharf/hosts", "wharf-runs/dispatch-host"):
        for ln in config_lines(key) or []:
            out.update(w.lower() for w in re.split(r"[\s,]+", re.split(r"[#(]", str(ln), maxsplit=1)[0]) if w)
    for key in ("wharf-runs/ssh", "wharf-runs/features"):
        for ln in config_lines(key) or []:
            head, sep, _ = re.split(r"[#(]", str(ln), maxsplit=1)[0].partition(":")
            if sep and head.strip():
                out.add(head.strip().lower())
    return out


def is_glob(m):
    return any(c in m for c in "*?[")


def scope_members(scope, repos):
    """The scope's repo keys, in its order: each listed key, then each key a glob matches (sorted)."""
    out = []
    ms = scope.get("repos") if isinstance(scope, dict) else None
    for m in ms if isinstance(ms, list) else []:
        if not isinstance(m, str):
            continue
        hits = sorted(k for k in repos if fnmatch.fnmatchcase(k, m)) if is_glob(m) else [m]
        out += [k for k in hits if k not in out]
    return out


def scope_of_key(key, path=None):
    """The name of the scope holding registry key `key`, or None."""
    repos, scopes = scope_registry(path)
    return next((n for n, s in scopes.items() if key and key in scope_members(s, repos)), None)


def confidential_scopes(path=None, reg=None):
    """{name: scope} for each scope flagged `"confidential": true` (only a real true counts). REG: a
    registry read_registry() parsed already, so a gate judges the tear and the scopes from one read."""
    scopes = (reg.get("scopes") or {}) if isinstance(reg, dict) else scope_registry(path)[1]
    return {n: s for n, s in scopes.items() if isinstance(s, dict) and s.get("confidential") is True} if isinstance(scopes, dict) else {}


def scope_fence(sc):
    """What keeps confidential scope SC's runs in: "logins" when its registry entry says `"fence": "logins"`, else
    "hosts" (an open scope too). Hosts, the default: its shared store (wharf-runs' `queue_repo`) is claimed by its
    berths alone. Logins (an owner's word of 2026-11-11, on a scope of their own: limited to its listed accounts, its
    infrastructure anywhere): a berth claims an entry of the scope's own repo only where lighthouse's `account tenancy`
    finds a login of the tenant holding that repo set up there, so the run's pick stays on those logins; and a shared
    yard node whose host the berths name may carry its repos (yard-node). The scope stays confidential to every text
    fence, its entries in its own store. Only the exact string widens: any other value reads "hosts", the narrower."""
    return "logins" if isinstance(sc, dict) and sc.get("confidential") is True and sc.get("fence") == "logins" else "hosts"


SHARED_BUILDERS_REFUSAL = "shared_builders refuses every builder on shared nodes for this scope."


def shared_builders_problem(sc):
    """Validate the opt-in placement key. The first slice supports `none`; other values fail closed."""
    if "shared_builders" not in sc:
        return None
    if sc.get("confidential") is not True:
        return "shared_builders requires a confidential scope"
    if sc["shared_builders"] != "none":
        return "shared_builders must be none (other values refuse every builder on shared nodes)"
    return None


def _glob_tokens(pattern):
    """fnmatch tokens; keep bracket classes whole and let fnmatch judge their characters."""
    out, i = [], 0
    while i < len(pattern):
        j = i + 1
        if pattern[i] == "[":
            j += j < len(pattern) and pattern[j] == "!"
            j += j < len(pattern) and pattern[j] == "]"
            end = pattern.find("]", j)
            j = end + 1 if end >= 0 else i + 1
        out.append(pattern[i:j])
        i = j
    return tuple(out)


def _glob_uncovered(pattern, excluded, prefixes=()):
    """Can PATTERN match a nonempty key outside the union EXCLUDED? Bounded, failing toward sharing.

    Walk the simultaneous glob states, including star epsilon edges. Character classes/ranges
    change only at a character written in a pattern or immediately after it; fnmatch itself
    judges each representative. This proves coverage by several restrictions without using a
    glob's own text as a repo key or guessing one unregistered member.
    """
    patterns = (pattern,) + tuple(dict.fromkeys([""] + list(excluded)))
    if sum(map(len, patterns)) > 4096:
        return True
    tokens = tuple(_glob_tokens(p) for p in patterns)
    atoms = tuple(sorted({t for ts in tokens for t in ts if t != "*"}))
    points = {0} | {n for p in patterns for c in p for n in (ord(c), ord(c) + 1) if n <= 0x10FFFF}
    if len(atoms) * len(points) > 100000:
        return True
    try:
        alphabet = sorted({tuple(fnmatch.fnmatchcase(chr(n), atom) for atom in atoms) for n in points})
    except re.error:   # a reversed range, `[b-a]`: Python 3.9's fnmatch raises where a newer one matches nothing
        return True
    atom_ids = {atom: i for i, atom in enumerate(atoms)}

    def closure(state):
        state = set(state)
        pending = list(state)
        while pending:
            i, j = pending.pop()
            if j < len(tokens[i]) and tokens[i][j] == "*" and (i, j + 1) not in state:
                state.add((i, j + 1))
                pending.append((i, j + 1))
        return frozenset(state)

    starts = set(closure((i, 0) for i in range(len(tokens))))
    # entry_takes also matches an absolute entry against PROJECTS/key (both spellings).
    for i, p in enumerate(patterns):
        if not p.startswith("/"):
            continue
        for prefix in prefixes:
            state = closure([(i, 0)])
            for c in prefix:
                state = closure((j, k if tokens[j][k] == "*" else k + 1) for j, k in state if k < len(tokens[j])
                                and (tokens[j][k] == "*" or fnmatch.fnmatchcase(c, tokens[j][k])))
            starts.update(state)
    start = frozenset(starts)
    pending, seen, work = [start], {start}, 0
    while pending:
        state = pending.pop()
        if (0, len(tokens[0])) in state and not any((i, len(ts)) in state for i, ts in enumerate(tokens) if i):
            return True
        for chars in alphabet:
            work += len(state)
            if work > 100000:
                return True
            nxt = closure((i, j if tokens[i][j] == "*" else j + 1) for i, j in state if j < len(tokens[i])
                          and (tokens[i][j] == "*" or chars[atom_ids[tokens[i][j]]]))
            if nxt not in seen and any(i == 0 for i, _ in nxt):
                seen.add(nxt)
                pending.append(nxt)
    return False


def _glob_shared(pattern, entries, keys, prefixes):
    """Whether PATTERN has a member outside the scopes' ENTRIES and the registered KEYS. The globs are asked alone
    first: a literal can only cover more, and a registry's many keys would spend the walk's bound on a berth the
    globs already close."""
    globs = [p for p in entries if is_glob(p)]
    if not _glob_uncovered(pattern, globs, prefixes):
        return False

    def meets(p):
        try:
            return p.startswith("/") or pattern.startswith("/") or fnmatch.fnmatchcase(p, pattern)
        except re.error:   # the pattern cannot be judged here: the walk below says so
            return True

    literals = [glob.escape(p) for p in list(keys) + [p for p in entries if not is_glob(p)] if meets(p)]
    return not literals or _glob_uncovered(pattern, globs + literals, prefixes)


def _shared_builders_other_scope(sc, reg, host, judged):
    """Whether scope SC can bring HOST work that is not the JUDGED scope's own: a repo both list is no other work."""
    own = set(scope_members(judged, reg.get("repos") or {}))
    for key in scope_members(sc, reg.get("repos") or {}):
        if key in own:
            continue
        # A confidential scope without lists can also place work locally on the judged host.
        order, _, _ = repo_host_policy(key, reg, me=host)
        if order is None or host in {split_builder_row(x.lower())[0] for x in (order or [])}:
            return True
    # Unregistered keys inherit every matching scope's berths, including intersecting globs.
    # Explicit registered keys were judged above; do not use their specs for absent members.
    members = sc.get("repos")
    patterns = [m for m in (members if isinstance(members, list) else []) if isinstance(m, str) and is_glob(m)]
    if not patterns:
        return False
    scopes = [s for s in (reg.get("scopes") or {}).values() if isinstance(s, dict)]
    prefixes = (str(PROJECTS) + "/", str(PROJECTS.resolve()) + "/") if any(
        isinstance(m, str) and m.startswith("/") for s in scopes if isinstance(s.get("repos"), list) for m in s["repos"]) else ()
    rows = {host} | {h.lower() for s in scopes if isinstance(s.get("berths"), list) for h in s["berths"]
                     if isinstance(h, str) and split_builder_row(h.lower())[0] == host}
    for row in rows:
        excluded = [m for m in judged.get("repos") or [] if isinstance(m, str)]
        for osc in scopes:
            if "berths" not in osc:
                continue
            berths = osc.get("berths")
            if isinstance(berths, list) and row in {h.lower() for h in berths if isinstance(h, str)}:
                continue
            ms = osc.get("repos")
            excluded.extend(m for m in (ms if isinstance(ms, list) else []) if isinstance(m, str))
        if any(_glob_shared(m, excluded, reg.get("repos") or {}, prefixes) for m in patterns):
            return True
    return False


def shared_builders_refusal(repo, host=None, reg=None):
    """Placement alone: no key preserves legacy behavior; a present key closes shared berths.

    Judge every matching confidential scope, including umbrellas and absolute members. A scope's
    own yard/dedicated node is excluded. A node with no scope, or a berth admitting another scope's
    repos, is shared. No account, checkout contents, transcript or memory is read by this rule.
    """
    if reg is None:
        reg, torn = read_registry()
        if torn:
            return "shared_builders cannot be judged because the scope registry does not read."
    scopes = (reg or {}).get("scopes") or {}
    mine = [(n, sc) for n, sc in scopes.items() if isinstance(sc, dict)
            and _fenced_flag(sc) and "shared_builders" in sc
            and scope_of_repo(repo, reg={"scopes": {n: sc}})[0]]
    if not mine:
        return None
    here = split_builder_row(host_name().lower())[0]
    h = split_builder_row((host or here).strip().lower())[0]
    peers, why, _, shared, scoped, held, errors = _nodes_snapshot(reg or {}, me=here)
    if why and not errors.get("node"):
        # A peer inventory failure does not erase this node's independently readable metadata.
        peers = errors.get("local_peers") or {}
        scoped = errors.get("local_scoped") or {}
    for name, sc in mine:
        yard = sc.get("yard")
        if ((isinstance(yard, str) and h == yard.strip().lower()) or scoped.get(h) == name
                or h == ("%s-%s" % (name, NODE_ROLE)).lower()):
            continue
        unowned_node = h in peers and peers[h] is None and h not in scoped
        if h in shared or unowned_node or h in held or (why and (h.endswith("-" + NODE_ROLE) or h == here and errors.get("node"))):
            return SHARED_BUILDERS_REFUSAL
        # Registry placement establishes sharing even without this host's node folders.
        for other, osc in scopes.items():
            if other == name or not isinstance(osc, dict):
                continue
            if _shared_builders_other_scope(osc, reg or {}, h, sc):
                return SHARED_BUILDERS_REFUSAL
    return None


SCOPE_MARK = "confidential:"


def scope_marker(name):
    """What text bound for an open repo says in place of confidential scope `name` (confidential-reach
    S5: a seed's Seeded-By line and its .review's origin): `confidential:<the first 8 hex of
    sha256(name)>`. It tells a reader that the seed came out of some confidential scope and lets this
    host's registry say which (scope_of_marker); it names nothing. Unkeyed: whoever guesses the name can
    confirm the guess against it, so it hides the name, not a name already suspected."""
    return SCOPE_MARK + hashlib.sha256(name.encode("utf-8")).hexdigest()[:8]


def scope_of_marker(marker, path=None, reg=None):
    """The confidential scope whose scope_marker() is `marker`, by this host's registry (or REG, one
    read_registry() parse) — or None: no such scope, an open one, two that share the 8 hex (refused
    rather than guessed). Never raises."""
    hits = [n for n in confidential_scopes(path, reg=reg) if isinstance(marker, str) and scope_marker(n) == marker]
    return hits[0] if len(hits) == 1 else None


# The host word (scope-host-names, 2026-12-23): a machine may be named after a confidential scope, and a branch name,
# a `… on <host>` line and a node's git address all carry its name. Whatever makes one of those for a repo asks here,
# never host_name(): in an open repo such a host is a neutral stand-in, in a confidential scope's own repo it is itself.
# What stays on this machine or in a private store (run records, queue rows, ssh) keeps host_name(): it routes by it.
HOST_STANDINS = ("node", "host")   # preferred words; numbered ones follow, where a scope is itself named so


class HostWordError(RuntimeError):
    """No host word can be told: the registry does not read, or every stand-in is refused. Nothing is to be made."""


def own_name_rx(name):
    """NAME, a confidential scope's, on non-alphanumeric edges, any case: pickup's review scan and the host word read a
    scope's name by it, and scope-pass's term_rx has the same edges."""
    return re.compile(r"(?<![A-Za-z0-9])" + re.escape(name) + r"(?![A-Za-z0-9])", re.I)


def names_scope(text, scopes):
    """True when TEXT holds the name of one of SCOPES, as written or as host_name() would fold it (`a_b` is `a-b` in a
    host's name)."""
    return any(own_name_rx(w).search(text) for n in scopes for w in {n, re.sub(r"[^A-Za-z0-9-]", "-", n).strip("-")} if w)


def neutral_word(scopes, refuses=None):
    """The first stand-in that names none of SCOPES, and that REFUSES(word) gives no reason against (pickup's scans of
    a reviewed seed). A name takes at most one numbered word, so the count covers the names; REFUSES may still use the
    words up, which raises with its last reason."""
    last = None
    for word in (*HOST_STANDINS, *("node%d" % (i + 1) for i in range(len(scopes) + 1))):
        if names_scope(word, scopes):
            continue
        why = refuses(word) if refuses else None
        if not why:
            return word
        last = "; the last, %s, %s" % (word, why)
    raise HostWordError("no outbound host stand-in is free of every confidential scope's names and scan%s" % (last or ""))


def _looped(entry: object) -> bool:
    """True when ENTRY, one of a scope's `repos`, is a literal absolute path through a symlink loop. A glob is matched by
    its text, so it is never looked up here."""
    if not (isinstance(entry, str) and entry.startswith("/")) or is_glob(entry):
        return False
    try:
        os.stat(entry)
    except OSError as e:
        return e.errno == errno.ELOOP
    except ValueError:   # a NUL: what judges the entry says so itself
        return False
    return False


def _outbound_scopes(repo, path=None):
    """The confidential scopes whose names may not leave in REPO's branches and commits, from one checked parse of the
    registry (PATH, else repos_json()): every one of them, or none where REPO is in a confidential scope by its git
    checkout. A folder and a checkout that disagree read as an open repo. HostWordError on a torn registry, and on one
    with an entry no call here can judge (a folder this login may not search, a NUL). An entry through a symlink
    loop (repo_key raises on one before Python 3.13) places no repo here, so a repo it alone would name reads open, which
    holds the names back: the safe side. Every fence still judges such an entry itself."""
    untold = "so whether this host's name may leave cannot be told (fails closed)"
    try:
        reg, torn = read_registry(path)
        if torn:
            raise HostWordError("the scope registry cannot be read, " + untold)
        scopes = confidential_scopes(reg=reg or {})
        if scopes:
            placed = {n: dict(sc, repos=[e for e in sc["repos"] if not _looped(e)]) if isinstance(sc.get("repos"), list) else sc
                      for n, sc in scopes.items()}
            mine, split = scope_resolver(dict(reg, scopes=placed)).target(str(repo))
            if mine and not split:
                return {}
        return scopes
    except HostWordError:
        raise
    except (OSError, RuntimeError, ValueError) as e:   # its words may name the entry: only its kind is said
        raise HostWordError("the scope registry holds an entry that cannot be judged (%s), %s" % (type(e).__name__, untold)) from None


def host_word(repo, host=None, path=None):
    """HOST (this one's name) as a branch, an attribution line or a pull request of REPO may carry it: itself, or where
    REPO is open and HOST names a confidential scope, a neutral stand-in. HostWordError where it cannot be told."""
    host = host or host_name()
    scopes = _outbound_scopes(repo, path)
    return neutral_word(scopes) if names_scope(host, scopes) else host


def own_word(repo, host=None, path=None):
    """host_word for a branch whose topic every host's own pass uses alike (a day's records, a report, the backlog): a
    stand-in carries a mark of HOST (`node-x1a2b3c4d`), so two hosts that share the word never share such a branch, and
    the one that made it knows it again. The mark is as scope_marker's: eight hex of a digest, unkeyed, so whoever
    guesses the host's name can confirm it."""
    return _own_word(host or host_name(), _outbound_scopes(repo, path))


def _own_word(host, scopes):
    if not names_scope(host, scopes):
        return host
    return "%s-%s" % (neutral_word(scopes), own_mark(host))


def own_mark(host):
    """The mark own_word puts behind its stand-in for HOST. A registry edit may change the word, never the mark."""
    return "x" + hashlib.sha256(("host:" + host.lower()).encode("utf-8")).hexdigest()[:8]


def host_words(repo, host=None, path=None):
    """The host words of a branch host_word named in REPO, for a reader that finds its own: HOST and its bare stand-in
    (a branch made before the rule, or before the registry named the scope, keeps the host's name). HOST alone where
    the word cannot be told. Two hosts named after scopes share a stand-in, so a match by it is no proof of the maker.
    The marked word of a branch own_word named is not among them: its reader asks own_word too."""
    host = host or host_name()
    try:
        return {host, host_word(repo, host, path)}
    except HostWordError:
        return {host}


def standin_hosts(repo, word, hosts, path=None):
    """Those of HOSTS a branch of REPO that carries WORD may be of: host_word or own_word gives it for them, all judged on
    one registry snapshot. Several hosts may share the bare word; a marked one is one host's. Under the bare word a
    builder's row is given as its machine, which that word cannot tell it from; under a builder's own mark it is the row
    itself, as its worktrees are not its machine's. HostWordError as theirs."""
    scopes = _outbound_scopes(repo, path)
    made = {}   # an ordered set
    for h in hosts:
        machine = split_builder_row(h)[0]
        if h != machine and names_scope(h, scopes) and word == _own_word(h, scopes):
            made[h] = None
        elif word == _own_word(machine, scopes) or \
                (names_scope(h, scopes) or names_scope(machine, scopes)) and word == neutral_word(scopes):
            made[machine] = None
    return list(made)


def may_stand_in(repo, word, path=None):
    """True when WORD on a branch of REPO may stand for a host named after a scope, though a machine be called WORD too:
    it is one of the stand-ins and REPO is open beside a confidential scope. HostWordError as host_word's."""
    return is_standin(word) and bool(_outbound_scopes(repo, path))


def is_standin(word):
    """True when WORD, a branch's host word, is one neutral_word gives, own_word's mark behind it or not: it names no
    machine."""
    return re.fullmatch(r"(?:node\d*|host)(?:-x[0-9a-f]{8})?", str(word or "")) is not None


# the names a tool commits by where the registry does not read (commit_names), and dispatch's `case` that puts one off
COMMIT_FALLBACKS = ("build-review", "check", "checkpoint", "dispatch", "pr-restack", "requeue", "vault-commit", "vendor-build")


def standin_identity(word):
    """The GIT_* names of a commit made as stand-in WORD: both address parts are the word, as a fixed domain could
    itself name a scope. Built, never written as one address: the publish gate reads this file."""
    return {"GIT_AUTHOR_NAME": word, "GIT_COMMITTER_NAME": word,
            "GIT_AUTHOR_EMAIL": word + "@" + word, "GIT_COMMITTER_EMAIL": word + "@" + word}


def commit_identity(repo, path=None):
    """What to add to the environment of a commit in REPO: {} to commit as git would, or a stand-in's identity where
    REPO is open and git's author or committer names a confidential scope (a node's address may be
    `<login>@<its tailnet name>`). Where git has none to give, {}: the commit refuses by itself, unless the host's own
    name is one that stands in. In a scope's own repo, git's own names where this process wears a stand-in from a run
    begun in an open one, so adding them puts it off; where git has none there, {} leaves the stand-in on and the work is
    saved under it (added settings cannot unset one; commit_env's can, and that commit refuses). HostWordError as
    host_word's."""
    scopes = _outbound_scopes(repo, path)
    return _identity(repo, scopes) if scopes else _own_identity(repo)


def _ident_env(env=None):
    """The git settings and identity of ENV (this process's), as a commit made in it will read them, never a hook's own repo."""
    return {k: v for k, v in (os.environ if env is None else env).items() if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE", "GIT_PREFIX")}


def _worn(env):
    """The four settings of the stand-in ENV commits as, a fallback's included, or {} where its names are the caller's own."""
    word = env.get("GIT_AUTHOR_NAME") or ""
    worn = standin_identity(word)
    return worn if (is_standin(word) or word in COMMIT_FALLBACKS) and all(env.get(k) == v for k, v in worn.items()) else {}


def _own_identity(repo, env=None):
    """The GIT_* names git itself has for a commit in REPO, where this process wears a stand-in; {} where it wears none,
    or git has no name to give. ENV as _ident_env's."""
    env = _ident_env(env)
    worn = _worn(env)
    if not worn:
        return {}
    env = {k: v for k, v in env.items() if k not in worn}
    names = {}
    for who in ("AUTHOR", "COMMITTER"):
        m = re.match(r"(.+) <(.+)> \d+ [+-]\d{4}$", _git_out(repo, "var", "GIT_%s_IDENT" % who, env=env) or "")
        if not m:
            return {}
        names.update({"GIT_%s_NAME" % who: m.group(1), "GIT_%s_EMAIL" % who: m.group(2)})
    return names


def _identity(repo, scopes, env=None):
    if not scopes:
        return {}
    env = _ident_env(env)
    # a fallback this process took while the registry did not read is no answer now that it does: git's names are judged
    held = _worn(env) if env.get("GIT_AUTHOR_NAME") in COMMIT_FALLBACKS else {}
    bare = {k: v for k, v in env.items() if k not in held}
    who = [_git_out(repo, "var", k, env=bare) for k in ("GIT_AUTHOR_IDENT", "GIT_COMMITTER_IDENT")]
    text = "\n".join(re.sub(r" \d+ [+-]\d{4}$", "", w or host_name()) for w in who)
    if names_scope(text, scopes):
        return standin_identity(neutral_word(scopes))
    return _own_identity(repo, env) if held else {}


def commit_env(repo, env=None):
    """The whole environment of a commit in REPO: ENV (this process's; a tool that commits in another hands that one, as
    git's settings there name the committer), with commit_identity's names. Where REPO needs no
    stand-in (a scope's own), one this process has from a run begun in an open repo is dropped, so git's own names serve.
    HostWordError as its."""
    scopes = _outbound_scopes(repo)
    env = dict(os.environ if env is None else env)
    env.update(_identity(repo, scopes, env))
    worn = {} if scopes else _worn(env)
    return {k: v for k, v in env.items() if k not in worn}


def commit_names(repo, fallback, wait=0):
    """commit_identity(REPO), or stand-in FALLBACK's where the registry does not read: for a tool whose commit must not
    be lost to a torn file. FALLBACK is a fixed word of the tool's (COMMIT_FALLBACKS), never a host's name. A tool that
    keeps the answer for a whole run asks again for WAIT seconds first: a registry caught mid-write reads a moment later."""
    end = time.monotonic() + wait
    while True:
        try:
            return commit_identity(repo)
        except HostWordError:
            if time.monotonic() >= end:
                return standin_identity(fallback)
            time.sleep(1)


def outbound_names(repo, own=False):
    """(host_word, or with OWN own_word, commit_identity, None) for a tool that names a branch of REPO and commits on it,
    or (None, {}, why) where they cannot be told."""
    try:
        return (own_word if own else host_word)(repo), commit_identity(repo), None
    except HostWordError as e:
        return None, {}, str(e)


# The spawn (confidential-reach S6): the one write out of a confidential scope is a seed whose brief
# `pickup seed --from` reviewed, with docs/handoff/<date>-<topic>.review beside it (S5). dispatch asks
# spawn_gate() before it writes anything, and again on the tree it launches; the queue asks it again at
# claim, on whichever host claims (docs/dispatch-queue-confidential-2026-10-26.md, item 3). Its refusals
# never use the cap's waiting words (ASK_EXEMPT_RE, helm's CAP_RE): a missing review is not fixed by
# waiting, and those words read as "queued" to stalls and to autofinish.
#
# Whose brief needs the review (the skipper's settlement of the landing review, 2026-10-28): what leaves
# a confidential scope is what a confidential session writes, and pickup's confined_refusal already
# refuses a plain `seed` or `brief` from one, so a spawned branch's later briefs come from open sessions
# (its own --next, a re-dispatch, the lander). So a caller inside a confidential scope needs the brief
# dispatch will hand the run reviewed — the newest, at the tree judged — and may send no --note or
# --start prompt with it (neither is reviewed); an open caller on a branch whose seed carries a review
# needs the seed's own brief reviewed: the blob the seed commit brought, judged against its .review,
# never the tip's file of that path (the spawned run's next brief overwrites it the same day).
#
# Which `.review` counts (the fourth landing review): its run's own — docs/handoff/<date>-<topic>.review,
# the topic its branch names (branch_topic) — for spawn_gate, the queue's has_review and pickup's
# branch_origin alike. A seed made beside a spawn (`pickup seed --beside`) carries its source's review under
# the source's topic: that review vouches for the source's brief, already in the open repo, while the new
# seed's own brief is its maker's, an open session (pickup refuses a plain seed from inside a node), so its
# run is an open run. Any topic would split the readers (the gate refused what the queue routed as a
# spawn), and a `.review` that reached main would make every branch of the repo a spawn.
#
# The `.review` is unsigned JSON: a guard against accidents, not intent — whoever can commit to the open
# branch can write one (the review left this for the owner, 2026-10-30; a signature by config agents
# cannot touch was S6b's; it waits for sessions run as their own user, and meanwhile every `override: owner`
# pass is named to the owner: override_notice below, override-intent D1-E).

REVIEW_DIR = "docs/handoff/"
BLUEPRINT_DIR = "docs/blueprints/"


def branch_topic(branch):
    """A run's topic from its branch name: the last part, its date dropped (dispatch's topic, the queue's
    topic_of), or None."""
    t = re.sub(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}-", "", str(branch or "").rsplit("/", 1)[-1])
    return t or None


def _git_clean_env():
    """The process's environment without GIT_*, so git judges the folder -C names rather than a hook's repo."""
    return {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


def _git_out(repo, *a, binary=False, env=None):
    """git's stdout in REPO (bytes with BINARY, else stripped text), or None on any failure. ENV: the
    process's environment by default. Never raises."""
    try:
        r = subprocess.run(["git", "-C", str(repo), *a], capture_output=True, timeout=30, env=env)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode:
        return None
    return r.stdout if binary else r.stdout.decode("utf-8", "replace").strip()


class GitUnread(Exception):
    """git could not answer a read the spawn gate needs, twice: it timed out, could not start, was killed, or
    exited with a code that is not its answer. The gate refuses for now on it, never for good and never open."""


def _git_req(repo, *a, binary=False, answers=(), tries=2):
    """_git_out for a judge that must not guess: git's stdout on exit 0, None on an exit code in ANSWERS (git's
    own no, as `rev-parse --verify --quiet`'s 1), and GitUnread once TRIES runs gave neither. _git_out reads
    every failure as None, which the spawn gate read as "no review here" or "not a review": a timeout on a
    loaded Mac refused a sound seed for good (cr-s2-node's claim, 2026-11-14), and an open caller's run of a
    confidential spawn would have gone out open (spawn-gate-lstree)."""
    last = ""
    for _ in range(max(1, tries)):
        try:
            r = subprocess.run(["git", "-C", str(repo), *a], capture_output=True, timeout=30)
        except subprocess.TimeoutExpired:
            last = "timed out"
            continue
        except (OSError, subprocess.SubprocessError) as x:
            last = "could not start (%s)" % x.__class__.__name__
            continue
        if r.returncode == 0:
            return r.stdout if binary else r.stdout.decode("utf-8", "replace").strip()
        if r.returncode in answers:
            return None
        last = "exit %d" % r.returncode
    raise GitUnread("git %s %s" % (a[0] if a else "", last))


def _handoff_re(topic, ext):
    """A handoff file's name pattern: <date>-<TOPIC>.<EXT> (the date optional for a review, as the queue's
    has_review reads it), or any <name>.<EXT> directly in REVIEW_DIR without TOPIC."""
    if not topic:
        return re.compile(r"%s[^/]+\.%s" % (re.escape(REVIEW_DIR), ext))
    date = r"[0-9]{4}-[0-9]{2}-[0-9]{2}-"
    return re.compile(r"%s%s%s\.%s" % (re.escape(REVIEW_DIR), date if ext == "md" else "(?:%s)?" % date, re.escape(topic), ext))


def spawn_reviews(repo, commit, topic=None, strict=False):
    """[path] of each REVIEW_DIR/*.review in COMMIT's tree (directly in it, as pickup writes them; TOPIC's
    alone when given), or None when COMMIT does not read as a commit in REPO. STRICT (the spawn gate's): a
    read git could not answer raises GitUnread, where it reads as no commit or no review otherwise."""
    if strict:
        sha = _git_req(repo, "rev-parse", "--verify", "--quiet", "%s^{commit}" % commit, answers=(1,)) if commit else None
    else:
        sha = _git_out(repo, "rev-parse", "--verify", "--quiet", "%s^{commit}" % commit) if commit else None
    if not sha:
        return None
    pat = _handoff_re(topic, "review")
    names = (_git_req if strict else _git_out)(repo, "ls-tree", "--full-tree", "--name-only", sha, "--", REVIEW_DIR) or ""
    return [n for n in names.splitlines() if pat.fullmatch(n)]


def newest_brief(repo, commit, topic=None, strict=False):
    """The brief dispatch hands a run of COMMIT: the last by name of REVIEW_DIR/<date>-<TOPIC>.md in its
    tree (dispatch's brief_re, `sort | tail -1`), or None. STRICT: as spawn_reviews'."""
    pat = _handoff_re(topic, "md") if topic else re.compile(r"%s[0-9]{4}-[0-9]{2}-[0-9]{2}-[^/]+\.md" % re.escape(REVIEW_DIR))
    names = (_git_req if strict else _git_out)(repo, "ls-tree", "--full-tree", "--name-only", commit, "--", REVIEW_DIR) or ""
    hits = sorted(n for n in names.splitlines() if pat.fullmatch(n))
    return hits[-1] if hits else None


def seed_commit(repo, commit, topic=None, strict=False):
    """The commit that brought the oldest of COMMIT's reviews (TOPIC's), by path and with no rename read as
    a carry: the seed whose brief was reviewed on its way out. None when COMMIT carries no review. STRICT: as
    spawn_reviews'."""
    revs = spawn_reviews(repo, commit, topic, strict=strict)
    if not revs:
        return None
    # `:(top)`: the listing is root-relative (--full-tree), and a log's pathspec resolves against the folder git
    # runs in, so a REPO named by a subfolder found no add and took the tip for the seed (the landing review)
    out = (_git_req if strict else _git_out)(repo, "log", "--no-renames", "--diff-filter=A", "--format=%H", "--reverse",
                                             commit, "--", *(":(top)" + r for r in revs))
    return (out or "").split("\n")[0] or None


def primary_branch(repo):
    """The repo's primary branch: its `.claude/workflow.json` "main" in its git checkout, as checkpoint and sync.py
    read it, else origin's HEAD, else `main`. Never raises."""
    try:
        top = git_checkout(repo) or str(repo)
        v = json.loads((Path(top) / ".claude" / "workflow.json").read_text(encoding="utf-8")).get("main")
        if isinstance(v, str) and re.fullmatch(r"[A-Za-z0-9._/-]+", v):
            return v
    except (OSError, ValueError, AttributeError, TypeError):
        pass
    h = _git_out(repo, "symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD")   # origin's default, else main
    return h.split("/", 1)[1] if h and "/" in h else "main"


def unpushed_beyond(repo, commit, topic, also=()):
    """The paths COMMIT brings that origin has not got (every commit of it no `origin/*` ref holds) other
    than its topic's own seed files — REVIEW_DIR/<date>-<TOPIC>.md and .review, BLUEPRINT_DIR/<date>-<TOPIC>.md,
    what `pickup seed --from` commits — sorted; None when git cannot say (no origin refs, a bad commit). A
    caller inside a node pushes its local branch with `--next`: anything else on it no review read (the
    fourth landing review, item 4). Never raises."""
    if not _git_out(repo, "for-each-ref", "--count=1", "--format=%(refname)", "refs/remotes/origin/"):
        return None
    # --cc: a merge lists only the paths that differ from every parent, so dispatch's after_merge of origin/main
    # (a local merge commit) brings nothing main already has, and an evil merge's own text is still listed
    # (the fifth landing review, item 11); every other unpushed commit lists its paths as before
    out = _git_out(repo, "log", "--format=", "--name-only", "--no-renames", "--cc", commit, "--not", "--remotes=origin", *also)
    if out is None:
        return None
    own = [_handoff_re(topic, "md"), _handoff_re(topic, "review"),
           re.compile(r"%s[0-9]{4}-[0-9]{2}-[0-9]{2}-%s\.md" % (re.escape(BLUEPRINT_DIR), re.escape(topic or "")))]
    return sorted({p for p in out.splitlines() if p and not (topic and any(r.fullmatch(p) for r in own))})


def _git_blob(repo, sha, path, tries=2):
    """(bytes, absent, why): PATH's blob in commit SHA. On a failed read, ABSENT says whether git answered that
    SHA's tree holds no blob at PATH (True) or could not answer at all (False), and WHY says what git did (timed
    out, could not start, an exit code: 128 for a listed blob this clone lacks). A read that fails is tried again
    once, TRIES in all. Why the split: on a loaded Mac a `cat-file` past _git_out's 30 s bound read as "no
    review", and a seed whose review was sound was refused for good (cr-s2-node's claim, 2026-11-14 21:41; the
    laptop's load average runs past 150). Never raises."""
    why = ""
    for _ in range(max(1, tries)):
        try:
            return _git_req(repo, "cat-file", "blob", "%s:%s" % (sha, path), binary=True, tries=1), False, ""
        except GitUnread as x:
            why = str(x)
        # the tree's own word on the path, read from its root as cat-file's `sha:path` is (--full-tree): listed
        # and a blob is a read that failed, never an absence
        try:
            listing = _git_req(repo, "ls-tree", "--full-tree", "-z", str(sha), "--", path, binary=True, tries=1)
        except GitUnread:
            continue
        ent = listing.split(b"\0")[0]
        if not ent or ent.split(b"\t", 1)[0].split(b" ")[1:2] != [b"blob"]:
            return None, True, ""
    return None, False, why


def _review_verdict(repo, sha, revs, origin, reg, here_only=False):
    """(ok, why, marker, final, override) for reviews REVS in commit SHA: each beside its brief (<same name>.md) with
    that brief's sha256, `scan` and `judge` clean, one confidential `origin` marker for all, equal to ORIGIN
    when given, read back by REG. FINAL: no wait fixes it — every refusal but a marker this host's registry
    does not know (another host's may), which is final too with HERE_ONLY: a host-local queue's entry no
    other host can claim (the fourth landing review), and a review or brief git could not read here (a
    timeout on a loaded host: _git_blob), which a later pass reads. OVERRIDE, on a pass: the code
    (override_code) of the first review saying `override: owner`, or None — every such pass is named to the
    owner by its caller (override_notice; override-intent S1, D1-E), as no wall stands behind the word; every such
    review's code, as a list, where a seed carries more than one."""
    marks, ov = set(), None
    for rp in revs:
        raw, absent, gwhy = _git_blob(repo, sha, rp)
        if raw is None and not absent:
            return False, "git could not read %s here (%s, twice), so its review cannot be judged yet" \
                          % (rp, gwhy), None, False, None
        try:
            rec = json.loads((raw or b"null").decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            rec = None
        if not isinstance(rec, dict):
            return False, "%s does not read as a review" % rp, None, True, None
        brief = rp[:-len(".review")] + ".md"
        body, absent, gwhy = _git_blob(repo, sha, brief)
        if body is None and not absent:
            return False, "git could not read %s here (%s, twice), so whether %s vouches for it cannot be " \
                          "judged yet" % (brief, gwhy, rp), None, False, None
        if body is None:
            return False, "%s vouches for %s, which the seed does not carry" % (rp, brief), None, True, None
        if rec.get("sha256") != hashlib.sha256(body).hexdigest():
            return False, ("%s is not the text %s reviewed (its sha256 differs): text appended since its review is "
                           "judged by `pickup restamp` from inside its scope; an edit of the reviewed text needs a new "
                           "seed" % (brief, rp)), None, True, None
        # the judge's leak passes beside `override: owner` alone, which pickup writes only on the owner's own word
        # that turn (scope-judge-override, 2026-11-19); the scan is never overruled. A restamp (park-wake-review) is
        # held to the same: each text appended since the seed was scanned and judged on its own
        rs = rec.get("restamps", [])
        if not isinstance(rs, list) or not all(isinstance(x, dict) for x in rs):
            return False, "%s does not read as a review (its restamps are no list of records)" % rp, None, True, None
        if not all(_review_clean(x) for x in [rec] + rs):
            return False, "%s does not say clean by both the scan and the judge (or the owner's override of the judge)" % rp, None, True, None
        if rs and rs[-1].get("sha256") != rec.get("sha256"):
            return False, "%s's last restamp does not vouch for the text it names" % rp, None, True, None
        codes = review_override_keys(rec, raw)
        if codes:
            ov = (ov or []) + codes
        m = rec.get("origin")
        if not (isinstance(m, str) and m.startswith(SCOPE_MARK)):
            return False, "%s names no confidential origin" % rp, None, True, None
        marks.add(m)
    if len(marks) != 1:
        return False, "its reviews name more than one origin", None, True, None
    m = marks.pop()
    if origin and origin != m:
        return False, "its review's origin %s is not the origin given (%s)" % (m, origin), None, True, None
    if not scope_of_marker(m, reg=reg):
        return False, "its origin %s names no confidential scope in this host's registry" % m, None, bool(here_only), None
    return True, "", m, False, ov


def _review_clean(rec):
    """True when review record REC (a `.review`, or one of its restamps) says `scan` clean and `judge` clean, or `leak`
    beside `override: owner`."""
    return rec.get("scan") == "clean" and (rec.get("judge") == "clean"
                                           or (rec.get("judge") == "leak" and rec.get("override") == "owner"))


def review_override_keys(rec, raw=b""):
    """[notice code] of each `override: owner` in review REC (its JSON; RAW its bytes): its own, then each restamp's
    (`pickup restamp`, park-wake-review), so the gate's pass and the daily read name every owner's word it rests on.
    Never raises."""
    out = [override_key(rec, raw)] if isinstance(rec, dict) and rec.get("override") == "owner" else []
    rs = rec.get("restamps") if isinstance(rec, dict) else None
    for x in rs if isinstance(rs, list) else []:
        if isinstance(x, dict) and x.get("override") == "owner":
            out.append(override_key(x))
    return out


def spawn_review_ok(seed_commit, repo=".", origin=None, path=None, reg=None, topic=None, strict=False):
    """(ok, why, marker): does SEED_COMMIT in REPO carry a review that vouches for the brief it carries?
    Every docs/handoff/*.review in its tree (TOPIC's alone when given) must: sit beside a brief (<same
    name>.md) whose sha256 is its `sha256`, say `scan` clean and `judge` clean (or `leak` with `override:
    owner`, the owner's word pickup records), and name an `origin` marker; one
    marker for all of them, equal to ORIGIN when given, which this host's registry reads back to a
    confidential scope. WHY says what failed (never a scope's name: a refusal is pushed with a fleet
    entry); MARKER is the origin on ok. The registry is read once (REG: a read_registry() parse already
    made); a torn one refuses. Never raises."""
    if reg is None:
        reg, torn = read_registry(path)
        if torn:
            return False, "the scope registry cannot be read here, so no origin can be read back (fails closed)", None
    return _spawn_review_full(seed_commit, repo, origin, reg, topic, strict)[:3]


def _spawn_review_full(seed_commit, repo, origin, reg, topic, strict):
    """spawn_review_ok's (ok, why, marker) with a FINAL and an OVERRIDE: _review_verdict's own where it judged, None for a
    refusal before it (the caller says how final). spawn_gate's no-seed road read every refusal as final, a
    review git could not read included (review-read's landing review)."""
    revs = spawn_reviews(repo, seed_commit, topic, strict=strict)
    if revs is None:
        return False, "no seed commit to judge here (%s)" % (seed_commit or "none named"), None, None, None
    if not revs:
        return False, "its seed carries no %s*.review of its own topic: the brief was never reviewed on its way out" % REVIEW_DIR, None, None, None
    sha = (_git_req if strict else _git_out)(repo, "rev-parse", "%s^{commit}" % seed_commit)
    return _review_verdict(repo, sha, revs, origin, reg)


def entry_takes(entry, key):
    """True when a scope's `repos` entry ENTRY — a key, or a glob — takes repo key KEY: the one rule of
    scope_members' globs, scope_of_repo and scope_resolver. An absolute entry takes the key by its real path
    too: a symlinked spelling is the same repo (the fourth landing review)."""
    if not (isinstance(entry, str) and bool(key)):
        return False
    if entry == key or (is_glob(entry) and fnmatch.fnmatchcase(key, entry)):
        return True
    if not entry.startswith("/"):
        return False
    if key.startswith("/"):
        return os.path.realpath(entry) == os.path.realpath(key)
    # an absolute entry under the projects folder names the repo whose key is relative (repo_key makes every path
    # there relative): without this a scope listing its repo by path read its own checkout as split from its
    # folder, and every run of it was refused for good (the sixth landing review)
    if is_glob(entry):
        return fnmatch.fnmatchcase(str(PROJECTS / key), entry) or fnmatch.fnmatchcase(str(PROJECTS.resolve() / key), entry)
    return repo_key(entry) == key


def registry_malformed(reg):
    """True when a confidential scope's `repos` in REG is there but not a list of strings: read as no
    entries it would fail open, so a gate reads it as torn (the fourth landing review: `"repos": 5`
    crashed the claim after its CAS). Never raises."""
    for sc in confidential_scopes(reg=reg if isinstance(reg, dict) else {}).values():
        ms = sc.get("repos")
        if ms is not None and not (isinstance(ms, list) and all(isinstance(m, str) for m in ms)):
            return True
    return False


def git_checkout(p, env=None):
    """The main checkout git names for path P — its common dir's folder: a worktree's is its repo's, a
    clone's its own — or None outside git or in a bare repo. ENV as _git_out's (GIT_* stripped by
    default, so a hook's GIT_DIR never names its own repo for another folder). Never raises."""
    g = _git_out(p, "rev-parse", "--path-format=absolute", "--git-common-dir",
                 env=_git_clean_env() if env is None else env)
    return str(Path(g).parent) if g and g.endswith("/.git") else None


def scope_resolver(reg, home=None):
    """p -> the confidential scope a path is in, by REG (one read_registry() parse), or None — the one
    resolver of spawn_gate and dispatch-queue's route() (S6's landing review). `scopes(p)` gives every
    such scope (a repo may be in two); `target(p)` judges a run's repo, by its git checkout.

    A caller's directory (the resolver, `scopes`) reaches far, the safe side: by the fence's paths
    (scope_match: the scope's registered checkouts and worktrees, a slug in any path part), by the path's
    repo key and by its git checkout's, as given and resolved, against every confidential scope's entries
    and globs — a repo the registry does not list that a confidential glob takes is in that scope. A run's
    repo is what its git names: `target(p)` is (scopes, why), the scopes of its checkout's key alone, and
    WHY when its folder places it in other scopes — a worktree or a clone of an open repo inside a
    confidential folder reads as the node's by its path while it pushes to the open repo (the third
    landing review), and the reverse; spawn_gate refuses that target. Every confidential scope is walked,
    so a scope listed before (an umbrella `*`) hides none (the fence trap). Never raises."""
    scopes = confidential_scopes(reg=reg)
    if not scopes:
        resolve = lambda p: None
        resolve.scopes, resolve.target = (lambda p: frozenset()), (lambda p: (frozenset(), None))
        return resolve
    matchers = [(n, scope_match(n, home=home, reg=reg)) for n in scopes]

    def norm(p):
        try:
            return os.path.normpath(os.path.expanduser(str(p))) if p else None
        except (TypeError, ValueError):
            return None

    def by_keys(*ps):
        ks = {repo_key(y) for x in ps if x for y in (x, os.path.realpath(x))} - {None}
        return frozenset(n for n, sc in scopes.items() for e in (sc.get("repos") if isinstance(sc.get("repos"), list) else [])
                         if any(entry_takes(e, k) for k in ks))

    def by_path(p):
        return frozenset(n for n, m in matchers if m(p)) | by_keys(p)

    def every(p):
        p = norm(p)
        return by_path(p) | by_keys(git_checkout(p)) if p else frozenset()

    def target(p):
        p = norm(p)
        top = git_checkout(p) if p else None
        if not top:
            return (by_path(p) if p else frozenset()), None   # no git here: the run's own fetch refuses it
        mine, here = by_keys(top), by_path(p)
        # split when the folder names a scope the checkout is not in (an open repo's worktree or clone inside a
        # node's folder). A checkout in more scopes than its folder shows (a glob's member the registry does not
        # list, its worktree outside the projects folder) is its checkout's: its scopes judge it, the stricter
        # side, and refusing it for good refused a scope's own Orca run (the sixth review, second pass)
        if here - mine:
            return mine, ("its folder and its git checkout are not in the same confidential scopes (a worktree or a "
                          "clone of one repo inside another's folder), so which repo the run pushes to cannot be told "
                          "by its path")
        return mine, None

    def resolve(p):
        s = every(p)
        return next((n for n in scopes if n in s), None)
    resolve.scopes, resolve.target = every, target
    return resolve


def _same_repo(cwd, repo):
    """True when CWD is no caller's directory (none, or launchd's `/`) or one of REPO's own checkouts (its
    git common dir). Never raises."""
    if not cwd or os.path.realpath(str(cwd)) == "/":
        return True
    a, b = git_checkout(cwd), git_checkout(repo)   # one rule of which checkout a path is (the fifth review)
    # both must be checkouts: realpath("") is the process's cwd, so a repo with none read as the caller's own
    # when the caller stood at its checkout's root (the sixth landing review)
    return bool(a) and bool(b) and os.path.realpath(a) == os.path.realpath(b)


def session_dirs(home=None):
    """Every sessions/ folder a Claude Code session's record may sit in, each once by its real path: each
    login dir's (login_dirs), then every Orca profile's own (a session registry is not one folder: AGENTS.md's
    trap). Never raises."""
    home = Path(home or Path.home())
    own = os.environ.get("CLAUDE_CONFIG_DIR")
    cands = [Path(own) / "sessions"] if own else []   # the caller's own login first, listed in accounts or not
    try:
        cands += [d / "sessions" for d in login_dirs(home)]
    except Exception:  # noqa: BLE001 — a broken accounts file costs only those dirs
        cands += [home / ".claude" / "sessions"]
    cands += [Path(p) for p in sorted(glob.glob(str(home / "Library" / "Application Support" / "orca" / "claude-profiles" / "*" / "home" / "sessions")))]
    out, seen = [], set()
    for d in cands:
        r = os.path.realpath(d)
        if r not in seen and d.is_dir():
            seen.add(r)
            out.append(d)
    return out


def session_dir(sid, home=None):
    """The folder session SID runs in by its newest record (`cwd`; `updatedAt`, as asklib.registry and
    rc-hosts pick: a session picked up again keeps its old record beside the new one) in any sessions/
    folder here, or None when no record names it — a headless run may keep none. Never raises."""
    if not sid:
        return None
    best, key = None, None
    for d in session_dirs(home):
        for f in sorted(d.glob("*.json")):
            try:
                rec = json.loads(f.read_text(encoding="utf-8"))
                k = (float(rec.get("updatedAt") or 0), f.stat().st_mtime)
            except (OSError, ValueError, TypeError, AttributeError):
                continue
            if isinstance(rec, dict) and rec.get("sessionId") == sid and isinstance(rec.get("cwd"), str) and rec["cwd"] \
                    and (key is None or k > key):
                best, key = rec["cwd"], k
    return best


def session_start_dirs(sid, home=None):
    """[dir] the folders session SID started in: each transcript of it — <login>/projects/<slug>/<SID>.jsonl,
    beside each sessions/ folder here (session_dirs), one per folder a resume began it in — read for its first
    entry's `cwd`, a real path. A `cd` does not move it: Claude Code writes a moved cwd into later entries (probed
    on a typed session, the sixth landing review) and may into the session's record. The slug folder itself is
    never judged: scope_match's slug prefix read an open `<name>-x` as confidential `<name>` (its first review
    pass). Never raises."""
    if not sid or "/" in str(sid):
        return []
    out = []
    for d in session_dirs(home):
        try:
            hits = sorted(glob.glob(str(d.parent / "projects" / "*" / ("%s.jsonl" % glob.escape(str(sid))))))
        except (OSError, ValueError, TypeError):
            continue
        for h in hits:
            try:
                with open(h, encoding="utf-8", errors="replace") as f:
                    for n, line in enumerate(f):
                        if n >= 200:
                            break
                        try:
                            c = json.loads(line).get("cwd")
                        except (ValueError, AttributeError):
                            continue
                        if isinstance(c, str) and c.startswith("/"):
                            if c not in out:
                                out.append(c)
                            break
            except OSError:
                continue
    return out


def caller_dirs(here, sid=None, home=None):
    """[dir] a caller asks from: HERE (its shell's), its session SID's own folder by record (session_dir), and
    the folder it started in by its transcript (session_start_dirs), each when it differs — a
    session inside a node that runs `cd <open repo> && …`, or that moved its cwd for good, is still inside it.
    One list for dispatch, pickup and harness (the fourth landing review, item 7). Never raises."""
    out = [here]
    for extra in (([session_dir(sid, home)] + session_start_dirs(sid, home)) if sid else ()):
        try:
            if extra and all(os.path.realpath(extra) != os.path.realpath(str(x)) for x in out if x):
                out.append(extra)
        except (TypeError, ValueError):
            continue
    return out


def caller_and_target(at, cwds, repo):
    """(cs, inside, rs, split) by resolver AT (scope_resolver): the confidential scopes the caller's
    directories CWDS are in, the first of them inside one, REPO's scopes by its git checkout, and why its
    folder and checkout disagree (or None). A caller in a scope REPO is not in sends a spawn: spawn_gate
    judges it, pickup's confined_refusal refuses its plain seed or brief — one rule (item 7). Never raises."""
    per = [(c, at.scopes(c)) for c in cwds if c]
    cs = frozenset().union(*(x for _, x in per)) if per else frozenset()
    inside = next((c for c, x in per if x), None)
    rs, split = at.target(repo)
    return cs, inside, rs, split


Spawn = collections.namedtuple("Spawn", "why mark scope final caller override", defaults=(None, None, None, False, None, None))
Spawn.__doc__ = """spawn_gate's verdict: (why, mark, scope, final, caller, override). WHY None lets the run start; MARK is the
origin it carries (None for an open run), SCOPE that origin's name by this host's registry (local state, never
pushed); FINAL says no wait fixes the refusal, so a queue drops the entry rather than retry it; CALLER, on a
start, the first caller's directory inside a confidential scope (None: an open caller), for the queue's route, and on
a final refusal past the split check the same, which dispatch names to a direct caller (no verdict reads it there);
OVERRIDE, on a start whose review says `override: owner`, {"code": override_code, "seed": the commit judged}, which
the start site hands override_notice (override-intent S1), else None."""


def spawn_gate(repo, commit, cwd, origin=None, path=None, topic=None, node=None, note=False, start=False, here_only=False):
    """_spawn_gate's verdict, its git reads strict: a read git could not answer twice (GitUnread: a timeout on a
    loaded host) refuses for now, never for good, and never as an open run where this host knows a confidential scope
    (with none, the open shortcut stands as main's and harness's do) (spawn-gate-lstree). Never raises."""
    try:
        return _spawn_gate(repo, commit, cwd, origin, path, topic, node, note, start, here_only)
    except GitUnread as x:
        return Spawn(_unread_why(x))


def _unread_why(x):
    return "git could not read the branch here (%s, twice), so whether it carries a review cannot be judged yet" % x


def _spawn_gate(repo, commit, cwd, origin=None, path=None, topic=None, node=None, note=False, start=False, here_only=False):
    """Spawn(why, mark, scope, final, caller, override): why a run of COMMIT in REPO, asked from CWD (the caller's directory,
    or several: a shell's and its session's start folder, any one inside a scope placing the caller there)
    or from the queue of confidential scope NODE (its folder's name), may not start — or None — and the
    origin it carries. A run is a spawn when ORIGIN (a marker) is given, when its tree carries a review
    (TOPIC's, the run's: the one rule of which review counts, above), or when its caller is in a
    confidential scope that REPO is not in: a spawn starts only in an open repo. REPO is judged by its git
    checkout (scope_resolver's target), and refused when its folder says other scopes. A caller inside a
    confidential scope needs the newest brief at COMMIT reviewed, out of that scope, nothing else on COMMIT
    that origin lacks (unpushed_beyond: its --next pushes it), and may send no NOTE or START prompt (neither
    was reviewed); an open caller needs the seed's own brief reviewed (seed_commit), and the newest brief
    the seed carries to be that one, whatever later briefs say. A confidential scope's own run (its caller
    in a scope REPO is in, no review, no origin) is no spawn. A target in a confidential scope refuses
    every spawn (no bridge waives it: S8's was removed). One read_registry() judges everything.
    A torn one — or a confidential scope whose `repos` is no list (registry_malformed) — refuses whatever
    may be a spawn: an ORIGIN, a review, a NODE, a CWD outside REPO's own checkouts; and lets a run asked
    from inside its own repo (or with no caller's directory: launchd's `/`) go on, as the mode's torn read
    does (dispatch's mode_unread). HERE_ONLY: the entry is a host-local queue's, so a marker this host does
    not know is final. Never raises."""
    cwds = [c for c in ((cwd,) if cwd is None or isinstance(cwd, (str, os.PathLike)) else cwd)
            if c and os.path.realpath(str(c)) != "/"]
    reg, torn = read_registry(path)   # torn includes a confidential scope whose `repos` is no list
    reg = reg or {}   # no registry file: judged as no scopes from this one read, never re-read (the fourth review)
    unread = None
    try:
        revs = spawn_reviews(repo, commit, topic, strict=True) if commit else None
    except GitUnread as x:   # no listing is no "no review": it may hold one (spawn-gate-lstree)
        revs, unread = None, _unread_why(x)
    if torn:
        if origin or revs or unread or node or not all(_same_repo(c, repo) for c in cwds):
            return Spawn("the scope registry cannot be read here, so whether this run leaves a confidential scope "
                         "cannot be told (fails closed)")
        return Spawn()
    scopes = confidential_scopes(reg=reg)
    if not scopes and not origin and not revs and not node:
        return Spawn()   # nothing confidential here, nothing claimed: an open run (a node queue's entry is judged below)
    if unread:
        return Spawn(unread)   # a review this host could not list may make it a spawn: judged again later
    at = scope_resolver(reg)
    cs, inside, rs, split = caller_and_target(at, cwds, repo)
    if not cs and node:
        # a node-local folder's name, or a shared store's marker (dispatch-queue's scope=<marker hex>, scope-queue)
        cs = frozenset(n for n in scopes if re.sub(r"[^A-Za-z0-9._-]", "_", n) == node or scope_marker(n) == node)
        if not cs:
            # a node queue's entry was asked from inside that scope; one this host's registry no longer names as
            # confidential (renamed, opened) cannot say which scope it left, and judged as an open caller it went
            # out unjudged. Its queue is this host's alone, so no wait fixes it (the sixth landing review)
            return Spawn("its node queue names no confidential scope in this host's registry (renamed or opened "
                         "since it was queued), so what it carries out cannot be judged", final=True)
    if split:   # judged for every run here, as the queue's route() judges it: an open run in such a folder too
        return Spawn(split, final=True)
    if not (origin or revs or (cs and not cs <= rs)):
        # an open run, or a scope's own: every scope its caller is in takes its repo. A caller in two scopes
        # (a repo they share, or a shell in one and its session folder in another) asking for a repo of only
        # one is a spawn out of the other, refused below as main's confined_refusal refused it (the fifth
        # landing review, item 2; AGENTS.md's narrowed-guard trap)
        return Spawn(caller=inside)
    sha = _git_req(repo, "rev-parse", "--verify", "--quiet", "%s^{commit}" % commit, answers=(1,)) if commit else None
    if rs:
        return Spawn("its repo is in a confidential scope: a spawn out of one goes to an open repo, and no bridge "
                     "waives that", final=True, caller=inside)
    if cs:
        # the caller is inside a node (rs is empty here): what it hands the run must all be reviewed
        if start:
            return Spawn("a --start from inside a confidential scope hands the run a prompt no review read", final=True, caller=inside)
        if note:
            return Spawn("a --note from inside a confidential scope rides with the run, and no review read it", final=True, caller=inside)
        here = spawn_reviews(repo, sha, topic, strict=True) if sha else None
        if here is None:   # a branch this host has not fetched yet: waited out, never final
            return Spawn("no seed commit to judge here (%s)" % (commit or "none named"))
        if not here:
            return Spawn("its seed carries no %s*.review of its own topic: the brief was never reviewed on its way out" % REVIEW_DIR, final=True, caller=inside)
        brief = newest_brief(repo, sha, topic, strict=True)
        if not brief:
            return Spawn("no brief of its own beside its review, for the review to vouch for", final=True, caller=inside)
        rev = brief[:-len(".md")] + ".review"
        if rev not in here:
            return Spawn("its newest brief %s carries no %s beside it: a brief written after the seed's review "
                         "was never reviewed on its way out" % (brief, rev.rsplit("/", 1)[-1]), final=True, caller=inside)
        ok, why, mark, final, ov = _review_verdict(repo, sha, [rev], origin, reg, here_only)
        if ok and {scope_of_marker(mark, reg=reg)} != set(cs):
            # a brief reviewed out of another scope: the run would record that scope as its origin. And a caller in
            # two scopes (a repo they share, a shell in one and its session folder in another) with a review out of
            # one: what it hands the run may hold the other's text, which no review read (the sixth landing review)
            return Spawn("its review names another confidential scope as its origin than the one it is asked from, "
                         "or the caller is in more than one confidential scope and the review vouches for one",
                         final=True, caller=inside)
        if ok and (inside or node):
            # what a push would send beyond the seed's own files: no review read it (item 4). A node queue's
            # claim too (the fifth landing review, item 5): its entry was asked from inside the node, and the
            # fired run reuses this host's local branch, which its checkpoint hook then pushes
            extra = unpushed_beyond(repo, sha, topic or branch_topic(brief[:-len(".md")]))
            if extra is None:
                return Spawn("what its branch would push to origin cannot be told here (no origin refs to judge against)")
            if extra:
                # all of it the repo's own local main, ahead of origin (sync.py leaves such a main alone; `pickup seed
                # --from` bases the seed on it): the refusal says so and what fixes it (the sixth review's first pass).
                # Final still: a main whose commits landed on origin under other shas (a rebase-merge) never matches,
                # so a refusal for now was handed back each hour for ever (its third pass); the card names the fix
                prim = "refs/heads/%s" % primary_branch(repo)
                mine = unpushed_beyond(repo, sha, topic or branch_topic(brief[:-len(".md")]), also=(prim,)) \
                    if _git_out(repo, "rev-parse", "--verify", "--quiet", prim) else extra
                mine = extra if mine is None else mine   # git could not say: never read as "all of it main's"
                return Spawn("its branch holds %d path(s) origin has not got beyond its seed's brief and review (%s): "
                             "a push from inside a confidential scope would carry them, and no review read them%s"
                             % (len(extra), ", ".join(extra[:3]) + (", …" if len(extra) > 3 else ""),
                                "" if mine else "; they are all this repo's local %s, ahead of origin: the owner pushes it, or resets it to "
                                "origin's, then dispatches it again" % prim[len("refs/heads/"):]), final=True, caller=inside)
    else:
        seed = seed_commit(repo, sha, topic, strict=True) if sha else None
        if not seed and sha and revs:
            # the tip carries the topic's review, yet no commit adds it by path (a merge brought it, which a
            # plain log does not show as an add): the tip is the seed, judged with the newest-brief rule
            # below, never the plain spawn_review_ok that skips it (the fifth landing review, item 8)
            seed = sha
        if not seed:
            # no review of its topic on it (or no commit here): spawn_review_ok says which, and never passes
            ok, why, mark, final, ov = _spawn_review_full(commit, repo, origin, reg, topic, True)
            final = bool(sha) if final is None else final
        else:
            sha = _git_req(repo, "rev-parse", "%s^{commit}" % seed)
            here = spawn_reviews(repo, sha, topic, strict=True)
            if not here:   # the seed log found its review, and this listing has none: no verdict to read (TypeError, or "more than one origin")
                return Spawn("its seed's review was not listed again here, so it cannot be judged yet")
            ok, why, mark, final, ov = _review_verdict(repo, sha, here, origin, reg, here_only)
            # the brief dispatch hands a run is the newest: the seed's must be the reviewed one (item 3)
            brief = newest_brief(repo, sha, topic, strict=True) if ok else None
            if brief and brief[:-len(".md")] + ".review" not in here:
                return Spawn("its seed carries %s, newer than the brief its review vouches for, which no review read: "
                             "dispatch would hand the run that one" % brief, final=True, caller=inside)
    if not ok:
        return Spawn(why, final=final, caller=inside)
    return Spawn(None, mark, scope_of_marker(mark, reg=reg), caller=inside,
                 override={"code": ov[0], "codes": ov, "seed": sha} if ov else None)


# The override notice (override-intent S1, the owner's D1-E, docs/override-intent-2026-11-20.md): an owner override
# of the brief judge rests on a typed word and files any session can write, so no wall stands behind it; instead every
# review saying `override: owner` reaches the owner once, as a logbook mention through helm's issue_open (label
# `override`), keyed by the code of the hash the judge read. Two roads file it, one helper for both: every start site
# whose spawn gate passed one (dispatch's direct road, the queue's claim, harness, wharf's council: Spawn.override),
# and lighthouse's daily health read of every open repo's refs, which names an override no gate saw. A notice is
# looked up before it is filed (the local record, then the logbook's open and closed issues), under one lock per host
# and one memo per process (council's arms judge at once), so a closed one is never filed again. It names the repo,
# the full branch and the code — regardless of guard list or policy availability (names-open S19) — never
# the judge's reason or the brief (R14), and drops the separate host line on confidential or uncertain notices (D2-A).
# A dry run files nothing. An agent that hides (a hand-written `judge: clean`, an edited gate, a ref deleted before the read)
# shows nothing: limit 4.
OVERRIDE_LABEL = "override"
OVERRIDE_PAGES = 5           # the lookup reads up to 500 of the logbook's override issues
OVERRIDE_READ_CALLS = 2000   # the daily read's API calls a run; refs not reached are read the next day
OVERRIDE_LOCK_WAIT = 60      # seconds a notice waits for another one being filed on this host
_HELM_ASK = []
_OV_MEMO, _OV_MEMO_LOCK = {}, threading.Lock()


def override_code(h):
    """The notice's key for a judged hash H: its first 8 hex as `7f3a-91c2`, or None for no hash."""
    h = str(h or "").lower()
    return "%s-%s" % (h[:4], h[4:8]) if re.fullmatch(r"[0-9a-f]{8,64}", h) else None


def override_key(rec, raw=b""):
    """REC's (a review's JSON) notice code: its judged hash's, else its brief's hash's, else one of the review's own
    bytes RAW, so two reviews whose hashes will not read never share one notice."""
    return (override_code(rec.get("judged_sha256")) or override_code(rec.get("sha256"))
            or override_code(hashlib.sha256(raw or json.dumps(rec, sort_keys=True).encode("utf-8")).hexdigest()))


def _helm_ask():
    """(helm's bin/ask as a module, None) or (None, why): the logbook road is its own (logbook, issue_open, gh_api),
    never a copy of its config keys here (a key copied into a peer goes stale)."""
    if _HELM_ASK:
        return _HELM_ASK[0], None
    path = tool("ask")
    if not path:
        return None, "helm's ask is not installed: no logbook road"
    from importlib.machinery import SourceFileLoader
    from importlib.util import module_from_spec, spec_from_loader
    try:
        loader = SourceFileLoader("ask_for_override", str(path))
        mod = module_from_spec(spec_from_loader(loader.name, loader))
        loader.exec_module(mod)
    except Exception as e:   # noqa: BLE001 — a broken peer is no road, said
        return None, "helm's ask did not load (%s)" % type(e).__name__
    _HELM_ASK.append(mod)
    return mod, None


def _override_record():
    return LOG_DIR / "override-notices.json"


def _ov_read_json(p):
    try:
        d = json.loads(Path(p).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _ov_write_json(p, d):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name("%s.%d.%d.tmp" % (p.name, os.getpid(), threading.get_ident()))
    tmp.write_text(json.dumps(d, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, p)


def override_notice(repo, override, branch=None, site="a start", dry=False, names=()):
    """One line saying what became of the notice for OVERRIDE (Spawn.override: {"code", "seed"}) of a run in REPO (a
    checkout, or an `owner/name`) on BRANCH, seen by SITE: named already, filed as a logbook issue, or not filed and
    owed (this host's owed list, which the daily read files again where it runs, lighthouse health's host; a start
    retries none: the branch may be gone by then, deleted on merge). NAMES: more names the scopes are asked about for the host (the daily read's registry keys for the
    slug). DRY: says what it would do, writes and sends nothing. One answer per code per process (the first caller's;
    council's arms judge in threads). Prints nothing, never raises: a start is never refused by its notice."""
    override = override or {}
    codes = [c for c in (override.get("codes") or [override.get("code")]) if c]
    if len(codes) > 1:   # a seed carrying more than one override review: a notice for each
        return "; ".join(override_notice(repo, dict(override, code=c, codes=[c]), branch, site, dry, names) for c in codes)
    code = codes[0] if codes else None
    try:
        if dry:
            return "override notice %s: a dry run files nothing (a real start names it to the owner once)" % code
        with _OV_MEMO_LOCK:   # one thread files, the others wait for its answer, a failure included: one try a run
            if code in _OV_MEMO:
                return _OV_MEMO[code]
            line = _override_notice(repo, override, branch, site, names)
            if code:
                _OV_MEMO[code] = line
            return line   # owed notices wait for the daily read: a start never waits on another code's notice
    except Exception as e:   # noqa: BLE001
        return "override notice %s: not filed (%s)" % (code, type(e).__name__)


def _ov_owed_path():
    return LOG_DIR / "override-owed.json"


def _ov_owe(code, slug, branch, names, line):
    """CODE's notice not filed: kept owed (its slug, branch and guard names, never a checkout path's text beyond the
    names) until a later call files or finds it; filed or found, dropped. Never raises."""
    try:
        p = _ov_owed_path()
        with _ov_lock(p.with_suffix(".lock"), 10) as held:   # a read-modify-write two processes may make at once
            if not held:
                return
            owed = _ov_read_json(p)
            if "not filed" in line:
                was = owed.get(code) if isinstance(owed.get(code), dict) else None
                if was:
                    was["branch"] = was.get("branch") or branch or ""
                    was["names"] = sorted(set(was.get("names") or []) | {str(n) for n in names if n})
                else:
                    owed[code] = {"repo": slug, "branch": branch or "", "names": [str(n) for n in names if n],
                                  "at": int(time.time())}
            elif code in owed:
                del owed[code]
            else:
                return
            _ov_write_json(p, owed)
    except (OSError, TypeError, ValueError):
        pass


def _ov_retry_owed(limit):
    """Lines: up to LIMIT owed notices (oldest first) filed again by their slug, whether or not their branch is left."""
    owed = _ov_read_json(_ov_owed_path())
    out = []
    def at(kv):
        try:
            return int(kv[1].get("at") or 0) if isinstance(kv[1], dict) else 0
        except (TypeError, ValueError):
            return 0
    for code, e in sorted(owed.items(), key=at):
        if not isinstance(e, dict):
            continue
        if len(out) >= limit:
            break
        r = str(e.get("repo") or "")
        if not (_ov_slugish(r) or (os.path.isabs(r) and os.path.isdir(r))):   # nothing a retry could ever file by
            _ov_owe(code, r, "", (), "dropped")
            out.append("override notice %s: owed by %r, no GitHub repo and no checkout here: dropped, never filable"
                       % (code, r))
            continue
        out.append(_override_notice(e.get("repo") or "", {"code": code}, e.get("branch") or None, "an owed notice",
                                    e.get("names") or ()))
    return out


@contextlib.contextmanager
def _ov_lock(p=None, wait=None):
    """This host's notice lock (P, by default the log dir's override-notices.lock, flock): yields True once held, False
    when another process held it WAIT seconds (OVERRIDE_LOCK_WAIT). The kernel lets go however the holder ends."""
    p = Path(p) if p else _override_record().with_suffix(".lock")
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a+") as f:
        end = time.time() + (OVERRIDE_LOCK_WAIT if wait is None else wait)
        while True:
            try:
                fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.time() > end:
                    yield False
                    return
                time.sleep(0.2)
        try:
            yield True
        finally:
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)


def _override_notice(repo, ov, branch, site, names=()):
    code, seed = ov.get("code"), ov.get("seed")
    if not code:
        return "override notice: no code to file"
    repo = str(repo or "")
    # a checkout (an absolute folder, or a relative one no `owner/name` reads as) or a GitHub slug; anything else names
    # nothing a notice or the guard list could read: `.` is the caller's folder, never a repo called "."
    slugish = _ov_slugish(repo)
    local = os.path.isdir(repo) and (os.path.isabs(repo) or not slugish)
    if local:
        repo = os.path.abspath(repo)
    elif not slugish:
        return "override notice %s: not filed (no repo to name)" % code
    slug = (repo_slug(_git_out(repo, "remote", "get-url", "origin") or "") if local else repo) \
        or os.path.basename(str(git_checkout(repo) or repo).rstrip("/"))
    if not branch and local and seed:   # the one branch holding the seed: its tip may have moved past it since
        heads = (_git_out(repo, "for-each-ref", "--contains", seed, "--format=%(refname:short)", "refs/heads") or "").split()
        heads = [h for h in heads if h != primary_branch(repo)]
        branch = heads[0] if len(heads) == 1 else ""
    names = tuple(names) + ((str(git_checkout(repo) or repo),) if local else ())
    try:
        line = _ov_file(repo, code, seed, slug, branch, site, names, local)
    except Exception as e:   # noqa: BLE001 — a notice that raised is owed like one the road refused
        line = "override notice %s: not filed (%s); owed, filed again later" % (code, type(e).__name__)
    # owed by what a retry can read back: the GitHub slug, else (a checkout with no GitHub origin) the checkout's path
    _ov_owe(code, slug if _ov_slugish(slug) or not local else repo, branch, names, line)
    return line


def confidential_host(host=None, reg=None, torn=False):
    """True when HOST (default host_name()) is a confidential node, or policy does not read (uncertain, D2-A).
    An ordinary host running a confidential job is False; a confidential scope's own node (local
    wharf-runs/node/{scope,clones} when HOST is this host, peer folders under wharf-runs/nodes/, or a
    hostname naming a confidential or malformed-flag scope, including builder rows) is True."""
    try:
        if torn:
            return True
        if reg is None:
            reg, torn = read_registry()
            if torn or (reg is None and (repos_json() is not None or overlay_installed(dangling_too=True))):
                return True
            if reg is None:
                reg = {}
        if not isinstance(reg, dict):
            return True
        raw_scopes = reg.get("scopes")
        if raw_scopes is not None and not isinstance(raw_scopes, dict):
            return True
        scopes = raw_scopes or {}
        if any(not isinstance(sc, dict) for sc in scopes.values()):
            return True
        # Fail closed on malformed non-boolean `confidential` flags (matching _fenced_flag).
        conf = {n: sc for n, sc in scopes.items() if _fenced_flag(sc)}
        h = (host if host is not None else host_name()).strip()
        if not h:
            return True
        hl = h.lower()
        base = split_builder_row(hl)[0]
        me_l = host_name().lower()
        me_base = split_builder_row(me_l)[0] or me_l
        cands = (hl, base) if base and base != hl else (hl,)
        if any(names_scope(c, conf) for c in cands):
            return True
        scoped = {}
        peers, why, _held = nodes_here(reg, confidential={n: True for n in conf}, me=me_base, scoped=scoped)
        if why:
            return True
        for c in cands:
            if peers.get(c) in conf:
                return True
            bound = scoped.get(c)
            if bound and (bound in conf or bound not in scopes):
                return True
        return False
    except Exception:   # noqa: BLE001 — uncertain fails closed for host disclosure
        return True


def _ov_scope_takes(reg, names):
    """True when a confidential scope of REG holds any of NAMES (a checkout, a key or a GitHub slug): by its key, by a
    path part that is a member's folder name, or by a member's `github`. The guard list is never asked."""
    repos = reg.get("repos") or {}
    held = [k for k in repos if confidential_takes(reg, k)]
    held += [e for sc in confidential_scopes(reg=reg).values() for e in sc.get("repos") or []
             if isinstance(e, str) and e and not is_glob(e)]
    folders = {os.path.basename(k.rstrip("/")).casefold() for k in held} - {""}
    slugs = {_guard_entry_slug(repos.get(k))[1] for k in held} - {()}
    for n in names:
        parts = tuple(p.casefold() for p in Path(n).parts)
        if folders & set(parts) or parts in slugs or confidential_takes(reg, repo_key(n)):
            return True
    return False


def _ov_confidential(ask, *names):
    """True when a confidential scope takes any of NAMES, this host is a confidential node, or policy does not read
    (D2-A). A repo the guard list alone holds keeps its host: the list decides no display (names-open S19)."""
    if confidential_host() or _read_guarded_config()[1]:
        return True
    hl = getattr(ask, "helmlib", None)
    if hl is None:
        return True
    try:
        reg, torn = read_registry()
        return bool(torn or hl.guard_unread(missing_ok=True)
                    or _ov_scope_takes(reg or {}, [str(n) for n in names if n]))
    except Exception:   # noqa: BLE001
        return True


def _ov_slugish(s):
    """True when S reads as a GitHub `owner/name` (no `.` or `..` part, which a relative path has)."""
    s = str(s or "")
    return bool(REPO_RE_SLUG.match(s)) and not any(part in (".", "..") for part in s.split("/"))


def _ov_file(repo, code, seed, slug, branch, site, names, local):
    with _ov_lock() as held:
        if not held:
            return "override notice %s: not filed (another notice held this host's lock); owed, filed again later" % code
        rec_path = _override_record()
        rec = _ov_read_json(rec_path)
        if code in rec:   # read before the keys: a code filed already is never owed again for a key gone since
            was = rec[code] if isinstance(rec[code], dict) else {}
            return "override notice %s: named already (%s)" % (code, was.get("issue") or "on record")
        ask, why = _helm_ask()
        if not ask:
            return "override notice %s: not filed (%s); owed, filed again later" % (code, why)
        lb, why = ask.logbook()
        if not lb:
            return "override notice %s: not filed (%s); owed, filed again later" % (code, why)
        if not ask.config_value(ask.MENTION_KEY):   # filed bare, it would push nothing and count as named for good
            return ("override notice %s: not filed (no %s value: a notice with no mention pushes nothing); owed, filed "
                    "again later" % (code, ask.MENTION_KEY))
        head = "override %s:" % code   # the title's start, which the 200-character cut never reaches
        for page in range(1, OVERRIDE_PAGES + 1):
            st, data, why = ask.gh_api("GET", "/repos/%s/issues?state=all&labels=%s&per_page=100&page=%d" % (lb, OVERRIDE_LABEL, page))
            if why or not isinstance(data, list):
                return "override notice %s: not filed, the lookup failed (%s); owed, filed again later" % (code, why or "no list")
            hit = next((i for i in data if isinstance(i, dict) and str(i.get("title") or "").startswith(head)), None)
            if hit:
                rec[code] = {"issue": "#%s" % hit.get("number"), "at": int(time.time())}
                _ov_write_json(rec_path, rec)
                return "override notice %s: named already (#%s)" % (code, hit.get("number"))
            if len(data) < 100:
                break
        when = _git_out(repo, "log", "-1", "--format=%cd", "--date=format-local:%Y-%m-%d %H:%M", seed,
                        env=dict(os.environ, TZ="UTC")) if local and seed else None
        seeded = ", seeded %s UTC" % when if when else ""
        seen_on = "" if _ov_confidential(ask, slug, *names) else " on %s" % host_name()
        title = "%s passed on the owner's word — %s %s" % (head, slug, branch or "(no branch)")
        body = ("override passed on your word — %s %s, code %s%s. Not yours: the branch is on origin."
                % (slug, branch or "(no branch)", code, seeded))
        body += ("\n\nSeen by %s%s. This notice names no reason and no brief (override-intent R14): the review on "
                 "the branch holds the judge's reason. One notice per code: closing it never brings it back."
                 % (site, seen_on))
        n, why = ask.issue_open(title, body, labels=(OVERRIDE_LABEL,))
        if not n:
            return "override notice %s: not filed (%s); owed, filed again later" % (code, why)
        try:
            rec[code] = {"issue": "#%d" % n, "at": int(time.time())}
            _ov_write_json(rec_path, rec)
        except OSError as e:
            return "override notice %s: filed, logbook issue #%d (its local record not written: %s)" % (code, n, type(e).__name__)
        return "override notice %s: filed, logbook issue #%d" % (code, n)


REPO_RE_SLUG = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


def open_slugs(reg):
    """Sorted `owner/name` of every registry repo no confidential scope takes (entry_takes, every scope walked): a
    slug any confidential key carries is left out whatever other key names it too."""
    conf = [s.get("repos") for s in confidential_scopes(reg=reg).values()]
    shut, out = set(), set()
    for key, entry in ((reg or {}).get("repos") or {}).items():
        slug = entry.get("github") if isinstance(entry, dict) else None
        if not (isinstance(slug, str) and REPO_RE_SLUG.match(slug)):
            continue
        if any(entry_takes(e, k) for k in {key, repo_key(key)} for rs in conf if isinstance(rs, list) for e in rs):
            shut.add(slug.lower())
        else:
            out.add(slug)
    return sorted(s for s in out if s.lower() not in shut)


def override_read():
    """The daily read (lighthouse's health): every branch of every open repo, by the GitHub API, its topic's
    REVIEW_DIR review read where the ref moved since the last read, and override_notice for each saying `override:
    owner`. Lines for the log, the last a summary starting `overrides:`; a ref whose read failed is read again
    next time. Never raises."""
    try:
        return _override_read()
    except Exception as e:   # noqa: BLE001
        return ["overrides: not read (%s)" % type(e).__name__]


def _override_read():
    ask, why = _helm_ask()
    if not ask:
        return ["overrides: not read (%s)" % why]
    reg, torn = read_registry()
    if torn:
        return ["overrides: not read (the scope registry is torn, so which repos are open cannot be told)"]
    state_p = LOG_DIR / "override-read.json"
    seen = _ov_read_json(state_p)
    lines, calls, refs, found, failed, cut = [], [0], 0, 0, 0, False
    slugs = open_slugs(reg)
    keys = {}   # slug → the registry keys naming it: the guard list names repos by key, not by GitHub name
    for key, entry in ((reg or {}).get("repos") or {}).items():
        if isinstance(entry, dict) and isinstance(entry.get("github"), str):
            keys.setdefault(entry["github"].lower(), []).append(key)
    with _OV_MEMO_LOCK:
        lines += _ov_retry_owed(OVERRIDE_PAGES * 20)

    def get(path):
        """(data, "ok" | "absent" | "failed"): a 404 is absent on either road (helm's ASK_GH_API program says it
        in its why, never as a status)."""
        calls[0] += 1
        st, data, why = ask.gh_api("GET", path)
        if st == 404 or re.search(r"HTTP 404|Not Found", str(why or "")):
            return None, "absent"
        return (None, "failed") if why else (data, "ok")

    for slug in slugs:
        if calls[0] >= OVERRIDE_READ_CALLS:
            cut = True
            break
        old = seen.get(slug) if isinstance(seen.get(slug), dict) else {}
        now = {}
        # one call: matching-refs answers every ref and reads no per_page or page (probed: page 2 repeats page 1)
        data, how = get("/repos/%s/git/matching-refs/heads" % slug)
        if how != "ok" or not isinstance(data, list):
            lines.append("overrides: %s's refs could not be listed (%s)" % (
                slug, "not found or not visible to the token" if how == "absent" else "no answer"))
            failed += 1
            continue
        heads = {}
        for h in data:
            if not isinstance(h, dict):
                continue
            obj = h.get("object") if isinstance(h.get("object"), dict) else {}
            name = str(h.get("ref") or "")[len("refs/heads/"):]
            sha = str(obj.get("sha") or "")
            if name and re.fullmatch(r"[0-9a-f]{40}", sha) and branch_topic(name):
                heads[name] = sha
        now = {n: s for n, s in heads.items() if old.get(n) == s}   # a cut drops only the moved refs it never read
        for name, sha in sorted(heads.items()):
            if old.get(name) == sha:
                continue
            if calls[0] >= OVERRIDE_READ_CALLS:
                cut = True
                break
            refs += 1
            listing, how = get("/repos/%s/contents/%s?ref=%s" % (slug, REVIEW_DIR.rstrip("/"), sha))
            pat, done = _handoff_re(branch_topic(name), "review"), how != "failed"
            for f in listing if how == "ok" and isinstance(listing, list) else []:
                p = str(f.get("path") or "") if isinstance(f, dict) else ""
                if not pat.fullmatch(p):
                    continue
                blob, bhow = get("/repos/%s/contents/%s?ref=%s" % (slug, urllib.parse.quote(p), sha))
                try:
                    raw = base64.b64decode(blob.get("content") or "") if bhow == "ok" and isinstance(blob, dict) else b""
                    r = json.loads(raw) if raw else None
                except (ValueError, TypeError):
                    r = None
                done = done and bhow == "ok"
                for code in review_override_keys(r, raw):   # a restamp's override too (park-wake-review)
                    found += 1
                    line = override_notice(slug, {"code": code, "seed": sha}, name, "the daily read",
                                           names=keys.get(slug.lower(), ()))
                    lines.append(line)
                    done = done and "not filed" not in line
            if done:
                now[name] = sha
            else:
                failed += 1
        seen[slug] = now
        if cut:
            break
    _ov_write_json(state_p, seen)
    lines.append("overrides: %d ref(s) read in %d open repo(s), %d override review(s) seen, %d read(s) failed%s"
                 % (refs, len(slugs), found, failed, "; the call cap stopped it, the rest tomorrow" if cut else ""))
    return lines


def override_notice_gaps():
    """What this host lacks to file a notice (`health --check`): helm's logbook key, its mention key, a token — []
    when it has all three, or the one line saying helm's ask is missing."""
    ask, why = _helm_ask()
    if not ask:
        return [why]
    lb, why = ask.logbook()   # helm's own judgement of the key: a value that is not owner/name files nothing
    gaps = ([ask.LOGBOOK_KEY if not ask.config_value(ask.LOGBOOK_KEY) else why] if not lb else []) \
        + ([ask.MENTION_KEY] if not ask.config_value(ask.MENTION_KEY) else [])
    if not (os.environ.get("ASK_GH_API") or token()):
        gaps.append("a GitHub token")
    return gaps


def _fold(s):
    """S normalized as a case-folding Unicode filesystem compares names (NFD, then casefold)."""
    return unicodedata.normalize("NFD", str(s)).casefold()


def guarded_raw(reg=None, lines=None):
    """[str] — the guarded names as written: the registry's `guarded` list, the config dir's
    `regatta/guarded` (LINES when the caller read it already) and the transcript archive. The union,
    wider than sheep_gate's PRIVATE_REPOS (no registry list) and helmlib's fallback (no transcripts)."""
    g = (reg or {}).get("guarded")
    names = [x for x in (g if isinstance(g, list) else []) if isinstance(x, str)]
    names += list((config_lines("regatta/guarded") if lines is None else lines) or []) + ["transcripts"]
    # Order kept, a name both lists hold once: scopes check printed its note twice (finish review, 2026-11-09).
    return list(dict.fromkeys(x.strip() for x in names if x.strip()))


def guarded_names(reg=None, lines=None):
    """{str} — guarded_raw's names, case-folded (APFS); fenced_scopes reads it."""
    return {x.casefold() for x in guarded_raw(reg, lines)}


def _norm_guard_rel(text: object) -> str:
    """Normalize a relative repo key or guard entry for folded matching."""
    s = str(text or "").strip().replace("\\", "/")
    while s.startswith("./"):
        s = s[2:]
    return s.rstrip("/") if s != "/" else s


def _guard_parts(rel: str) -> tuple:
    """Folded path segments of relative key/entry REL (collapsing internal ..)."""
    if not rel:
        return ()
    norm = os.path.normpath(rel).replace("\\", "/")
    if norm in ("", "."):
        return ()
    return tuple(_fold(p) for p in norm.split("/") if p and p != ".")


def _read_guarded_config() -> tuple:
    """(lines, unreadable) from `<config>/regatta/guarded` on every call (never cached at import).
    Unreadable: read error, dangling symlink, or missing on an overlay install. Explicitly empty
    (`[]`, False) and legitimately absent without an overlay (`None`, False) stay readable."""
    lines, why = config_read("regatta/guarded")
    try:
        gexists = os.path.lexists(CONFIG / "regatta" / "guarded")
        ov = overlay_installed(dangling_too=True)
    except OSError:
        return None, True
    if why or (lines is None and (ov or gexists)):
        return None, True
    return lines, False


def _unpack_guard_registry(parsed: object, path: object) -> tuple:
    """(reg, torn) for repo_action_guard from PARSED (None, (reg, torn), or dict) or PATH.
    A missing explicit PATH, missing configured CLAUDE_REPOS_JSON, or missing overlay wharf/repos.json
    fails closed; only a genuinely absent registry on a non-overlay install stays readable."""
    def where() -> tuple:
        # Resolved only for a snapshot that says "no registry": a parsed dict or (dict, False) is
        # judged as given, so an unreadable config dir cannot close a snapshot already in hand.
        try:
            return Path(path) if path else repos_json(), overlay_installed(dangling_too=True)
        except (OSError, TypeError, ValueError):
            return None, None

    if parsed is None:
        p, ov = where()
        if ov is None:
            return None, True
        reg, torn = read_registry(p) if p is not None else (None, False)
        if not torn and reg is None and (p is not None or ov):
            return None, True
    elif isinstance(parsed, tuple) and len(parsed) == 2:
        reg, torn = parsed[0], bool(parsed[1])
        if not torn and reg is not None and not isinstance(reg, dict):
            torn = True
        if not torn and reg is None:
            # A named path (explicit, CLAUDE_REPOS_JSON, or a present wharf/repos.json) with no
            # registry read from it is a registry gone, whatever the disk says now: closed.
            p, ov = where()
            if ov is None or ov or p is not None:
                return None, True
    elif isinstance(parsed, dict):
        reg, torn = parsed, False
    else:
        return None, True
    if torn or reg is None:
        return reg, torn
    repos, scopes, guarded = reg.get("repos"), reg.get("scopes"), reg.get("guarded")
    if ((repos is not None and not isinstance(repos, dict))
            or (scopes is not None and not isinstance(scopes, dict))
            or (guarded is not None and not (isinstance(guarded, list) and all(isinstance(x, str) for x in guarded)))
            or registry_malformed(reg)):
        return None, True
    return reg, False


def _safe_realpath(path: str) -> object:
    try:
        return os.path.realpath(path)
    except (OSError, RuntimeError, ValueError):
        return None


def _guard_repo_key(path: str) -> tuple:
    """(repo_key(PATH), failed): an absolute path through a symlink loop, or one repo_key cannot resolve, is a key
    the guard could not read, never a crash. repo_key answers for a loop from Python 3.13, so it is asked for here."""
    try:
        if str(path or "").startswith("/"):
            try:
                os.stat(path)
            except OSError as e:
                if e.errno == errno.ELOOP:
                    return None, True
        return repo_key(path), False
    except (OSError, RuntimeError, ValueError):
        return None, True


_GUARD_URLISH = re.compile(r"(?:[A-Za-z][A-Za-z0-9+.-]*://|[^/\s@]+@|github\.com[:/])", re.I)


# no scheme: a GitHub address, or a folder of a ghq layout under the projects folder; the guard judges it as both
_GUARD_BARE_HOST = re.compile(r"github\.com/", re.I)


def _guard_slug(raw: str) -> object:
    """RAW's `owner/name` when it is spelt as a GitHub address, else None: a folder path that only ends in
    `github.com/<owner>/<name>` (a vendored package, a ghq layout) is judged as the path it is."""
    if not _GUARD_URLISH.match(raw):
        return None
    return repo_slug(re.sub(r"github\.com", "github.com", raw, count=1, flags=re.I))   # a host's case names nothing


# a guard-list line that is an address: a scheme, `host:path` as git reads one, `user@host`, or github.com with no scheme
_GUARD_ADDRESS = re.compile(r"(?:[A-Za-z][A-Za-z0-9+.-]*://|[^/\s:]+:|[^/\s@]+@|(?:www\.)?github\.com/)", re.I)
_GUARD_GITHUB_HOST = re.compile(r"(?:[A-Za-z][A-Za-z0-9+.-]*://)?(?:[^/@\s]*@)?(?:www\.)?github\.com[:/]", re.I)


def _guard_entry_slug(spec: object) -> tuple:
    """(github as written, its folded parts) of a registry entry SPEC, ("", ()) where it gives none."""
    raw = spec.get("github").strip() if isinstance(spec, dict) and isinstance(spec.get("github"), str) else ""
    return raw, _guard_parts(_norm_guard_rel(_guard_slug(raw) or repo_slug(raw) or raw)) if raw else ()


def _guard_github_parts(raw: str) -> tuple:
    """The folded `owner/name` of RAW where its own host is github.com and _guard_slug, the guard's reader, reads it;
    else (): another host with `github.com/` in its path, a port, a doubled slash."""
    host = _GUARD_GITHUB_HOST.match(raw)
    slug = _guard_slug(raw) if host else None
    if not slug or not re.fullmatch(re.escape(slug) + r"(?:\.git)?/?", raw[host.end():], re.I):
        return ()
    return _guard_parts(_norm_guard_rel(slug))


def guard_kinds(reg: object = None, lines: object = None) -> dict:
    """{line: kind} for each of guarded_raw(REG, LINES) (names-open S14), read from the text and the registry alone:
      "key"      a registry key, a folder above one, or a bare `owner/name` some entry's `github` gives
      "tied"     an address of github.com that some entry's `github` gives: guarded actions refuse it, no content is
                 fenced (bar a clone's under that very path, where the line has no scheme)
      "untied"   any other address: nothing says which repo it means, so repo_action_guard refuses every target
      "unknown"  a path of two parts or more that is none of these: it reads as a folder, though it may be an `owner/name`
      "word"     one name, or a scope's label, `acme:legal` too"""
    home = _guard_parts(str(PROJECTS))

    def spot(text: str) -> tuple:
        """(TEXT's own parts, its parts from the root): a relative one stands under the projects folder, an absolute one
        elsewhere is no key spelt alike, and one that climbs out or folds to nothing stands nowhere."""
        exp = os.path.expanduser(text) if text.startswith("~") else text
        if os.path.isabs(exp):
            rel = projects_rel(exp)
            if not rel:
                ps = _guard_parts(_norm_guard_rel(exp))
                return ps, ps
            exp = rel
        ps = _guard_parts(_norm_guard_rel(exp))
        return ps, home + ps if ps and ps[0] != ".." else ()

    keys, slugs, ties = [], set(), set()
    scopes = (reg or {}).get("scopes")
    labels = {_guard_parts(k.strip()) for k in scopes if isinstance(k, str)} if isinstance(scopes, dict) else set()
    for k, spec in ((reg or {}).get("repos") or {}).items():
        if not isinstance(k, str) or not k.strip():
            continue
        keys.append(spot(k)[1])
        raw, slug = _guard_entry_slug(spec)
        slugs.add(slug)
        # an entry on another host gives no github.com address, though repo_slug finds one in its path; `www.` with no
        # scheme ties only as the entry's own reader reads it, or the line would open what the guard then misses
        own = _guard_github_parts(re.sub(r"^www\.(?=github\.com/)", "", raw, flags=re.I))
        ties.add((own if own == slug else ()) if _GUARD_ADDRESS.match(raw) or repo_slug(raw) else slug)

    def kind(raw: str) -> str:
        ps, full = spot(raw)
        if full and any(k[:len(full)] == full for k in keys):
            return "key"
        if ps and ps in labels:
            return "word"
        if _GUARD_ADDRESS.match(raw):
            own = _guard_github_parts(raw)
            return "tied" if own and own in ties else "untied"
        if len(ps) < 2:
            return "word"
        return "key" if ps in slugs and not os.path.isabs(raw) else "unknown"

    return {raw: kind(raw) for raw in guarded_raw(reg, lines)}


def _add_guard_entry(entry: object, parts_set: set, seqs_set: set, abs_set: set, exact: bool = False) -> None:
    """Register one guarded name, key, slug or path into the folded matcher sets."""
    if not isinstance(entry, str) or not entry.strip():
        return
    raw = entry.strip()
    slug = _guard_slug(raw)
    if slug:
        ps = _guard_parts(_norm_guard_rel(slug))
        if ps:
            seqs_set.add(ps)
        if not _GUARD_BARE_HOST.match(raw):
            return
    exp = os.path.expanduser(raw) if raw.startswith("~") else raw
    if os.path.isabs(exp):
        abs_set.add(_fold(os.path.normpath(exp)))
        rp = _safe_realpath(exp)
        if rp:
            abs_set.add(_fold(rp))
        k, _failed = _guard_repo_key(exp)
        rel_k = k if (k and not k.startswith("/")) else projects_rel(exp)
        if rel_k:
            ps = _guard_parts(_norm_guard_rel(_strip_wt_rel(rel_k)))
            if ps:
                seqs_set.add(ps)
        return
    rel = _norm_guard_rel(raw)
    ps = _guard_parts(rel)
    if not ps:
        return
    if len(ps) == 1 and not exact:
        parts_set.add(ps[0])
    else:
        seqs_set.add(ps)
    p = PROJECTS / rel
    abs_set.add(_fold(os.path.normpath(str(p))))
    rp = _safe_realpath(str(p))
    if rp:
        abs_set.add(_fold(rp))


def _abs_guard_hits(folded_path: str, abs_set: set) -> bool:
    return any(g == "/" or folded_path == g or folded_path.startswith(g.rstrip("/") + "/") for g in abs_set)


def _seq_in_parts(seq: tuple, parts: tuple) -> bool:
    n = len(seq)
    return n <= len(parts) and any(parts[i:i + n] == seq for i in range(len(parts) - n + 1))


def _strip_wt_rel(rel: str) -> str:
    parts = Path(_norm_guard_rel(rel)).parts
    if ".claude" in parts:
        wt = parts.index(".claude")
        if parts[wt + 1:wt + 2] == ("worktrees",):
            return "/".join(parts[:wt])
    return rel


def _rel_parts_hit(rel: str, parts_set: set, seqs_set: set) -> bool:
    ps = _guard_parts(_norm_guard_rel(rel))
    return bool(ps) and (any(p in parts_set for p in ps) or any(ps[:len(seq)] == seq for seq in seqs_set))


def _resolved_path_hits(candidate_path: str, parts_set: set, seqs_set: set, abs_set: set,
                        resolve_disk: bool = False) -> bool:
    if _abs_guard_hits(_fold(candidate_path), abs_set):
        return True
    k, failed = _guard_repo_key(candidate_path)
    if failed:
        return True
    ps = Path(candidate_path).parts   # repo_key folds a path below a worktree to its outer repo: judge what sits there
    wt = next((i for i in range(len(ps) - 1) if ps[i:i + 2] == (".claude", "worktrees")), None)
    if wt is not None and _rel_parts_hit("/".join(ps[wt + 3:]), parts_set, seqs_set):
        return True
    if k and not k.startswith("/"):
        return _rel_guard_hits(k, parts_set, seqs_set, abs_set, resolve_disk=resolve_disk)
    rel = projects_rel(candidate_path)
    if rel:
        rel_main = _strip_wt_rel(rel)
        if _rel_guard_hits(rel, parts_set, seqs_set, abs_set, resolve_disk=resolve_disk):
            return True
        if rel_main != rel and _rel_guard_hits(rel_main, parts_set, seqs_set, abs_set, resolve_disk=resolve_disk):
            return True
        return False
    ps = tuple(_fold(p) for p in Path(candidate_path).parts if p and p != "/")
    return any(p in parts_set for p in ps) or any(len(seq) >= 2 and _seq_in_parts(seq, ps) for seq in seqs_set)


def _rel_guard_hits(rel: str, parts_set: set, seqs_set: set, abs_set: set, resolve_disk: bool = True) -> bool:
    cleaned = _norm_guard_rel(rel)
    if _rel_parts_hit(cleaned, parts_set, seqs_set):
        return True
    if not resolve_disk:
        return False
    try:
        real = os.path.realpath(str(PROJECTS / cleaned))
    except (OSError, RuntimeError, ValueError):
        return True
    return _resolved_path_hits(real, parts_set, seqs_set, abs_set, resolve_disk=False)


def _guard_candidate_hits(cand: object, parts_set: set, seqs_set: set, abs_set: set) -> bool:
    if cand is None or cand == "":
        return False
    if not isinstance(cand, (str, bytes, os.PathLike)):
        return True
    raw = os.fsdecode(cand).strip()
    if not raw:
        return False
    slug = _guard_slug(raw)
    if slug:
        slug_ps = _guard_parts(_norm_guard_rel(slug))
        if bool(slug_ps) and (slug_ps in seqs_set or slug_ps[-1] in parts_set):
            return True
        if not _GUARD_BARE_HOST.match(raw):
            return False
    exp = os.path.expanduser(raw) if raw.startswith("~") else raw
    if not os.path.isabs(exp):
        return _rel_guard_hits(exp, parts_set, seqs_set, abs_set)
    norm = os.path.normpath(exp)
    if _abs_guard_hits(_fold(norm), abs_set):
        return True
    try:
        real = os.path.realpath(exp)
    except (OSError, RuntimeError, ValueError):
        return True
    if _abs_guard_hits(_fold(real), abs_set):
        return True
    for candidate_path in (norm, real):
        if _resolved_path_hits(candidate_path, parts_set, seqs_set, abs_set, resolve_disk=True):
            return True
    return False


def repo_action_guard(parsed: object = None, path: object = None) -> object:
    """Predicate `refuse(*targets) -> bool`: True when a guarded operation must refuse a repo key,
    slug or path (names-open S19; never called to decide display). Reads one checked registry
    snapshot (PARSED: None to read once, a `(reg, torn)` tuple from read_registry(), or a registry
    dict) and `<config>/regatta/guarded` fresh per call (never cached at import). Guard-listed
    targets (config `regatta/guarded`, registry `guarded`, `transcripts`, whole group/child keys
    and known registry aliases) are refused; confidential scope membership and scope labels alone
    are handled by the scope fences. Any unreadable, torn, malformed or required-missing policy fails
    closed (`refuse.unreadable` is True, every call returns True), and so does a guard list holding
    an address no registry entry's `github` gives (guard_kinds' "untied"; names-open S14)."""
    reg, torn = _unpack_guard_registry(parsed, path)
    glines, guard_bad = _read_guarded_config()
    if torn or guard_bad or "untied" in guard_kinds(reg, glines).values():
        def closed(*_names: object) -> bool:
            return True
        closed.unreadable = True
        return closed
    parts_set, seqs_set, abs_set = set(), set(), set()
    for entry in guarded_raw(reg, glines):
        _add_guard_entry(entry, parts_set, seqs_set, abs_set)
    entries = []
    for k, spec in ((reg or {}).get("repos") or {}).items():
        if not isinstance(k, str) or not k.strip():
            continue
        local_keys = [k]
        rk, _failed = _guard_repo_key(k)
        if rk and rk != k:
            local_keys.append(rk)
        entries.append((local_keys, _guard_entry_slug(spec)[1]))
    while True:
        added = False
        for local_keys, slug_ps in entries:
            hit = (any(_guard_candidate_hits(a, parts_set, seqs_set, abs_set) for a in local_keys)
                   or (bool(slug_ps) and (slug_ps in seqs_set or slug_ps[-1] in parts_set)))
            if not hit:
                continue
            before = (len(parts_set), len(seqs_set), len(abs_set))
            for a in local_keys:
                _add_guard_entry(a, parts_set, seqs_set, abs_set, exact=True)
            if slug_ps:
                seqs_set.add(slug_ps)
            added = added or (len(parts_set), len(seqs_set), len(abs_set)) != before
        if not added:
            break

    def refuse(*names: object) -> bool:
        return any(_guard_candidate_hits(n, parts_set, seqs_set, abs_set) for n in names)

    refuse.unreadable = False
    return refuse


# The council's allowlist (the owner, 2026-11-16, revising the principal tier's D2-B): a confidential scope's
# `council` key in the registry, {provider: login}, written by wharf's `scopes set SCOPE --council-arm P=LOGIN`,
# names the vendors whose council arm may read that scope's text and the one login each must run on (bin/jev's
# council_scope judges it for wharf's council and harness's research mode). Only these providers are named; the
# Claude arm is Anthropic, as the session is, and needs no entry.
COUNCIL_PROVIDERS = ("codex", "antigravity")


def council_key(scope):
    """{provider: login} of a scope's `council` key, or None when it is absent or does not read: a non-empty
    object whose keys are COUNCIL_PROVIDERS and whose values are labels (no space). It only widens, so a key that
    does not read widens nothing (AGENTS.md's narrowing trap, the other way round): the scope stays refused whole."""
    c = scope.get("council") if isinstance(scope, dict) else None
    if not isinstance(c, dict) or not c:
        return None
    if not all(p in COUNCIL_PROVIDERS and isinstance(l, str) and l and not any(x.isspace() for x in l)
               for p, l in c.items()):
        return None
    return dict(c)


def guarded_scope_problem(name, scope):
    """Why scope NAME may not be what it is, or None: a confidential scope named `guarded` reads as the guarded
    list's mark, the word fenced_scopes writes for a repo the guarded list names (and every reader of that list,
    harness's agy adapter among them, prints so), so the two could not be told apart. wharf's `scopes set` refuses
    the name and `scopes check` says it; while one stands, bin/jev's council_scope refuses a source the word meets, and
    vendor_refusal refuses a council arm (login=) on a path it meets (guarded_scope_named)."""
    if name == "guarded" and isinstance(scope, dict) and scope.get("confidential") is True:
        return ("a confidential scope may not be named guarded: the vendor fence writes that word for the guarded "
                "list, so the two would read as one; give the scope another name")
    return None


def guarded_scope_named(reg):
    """True when REG (one read_registry() parse) holds a confidential scope named `guarded` (guarded_scope_problem)."""
    return guarded_scope_problem("guarded", ((reg or {}).get("scopes") or {}).get("guarded")) is not None


def council_problem(scope):
    """Why a scope's `council` key is wrong, or None (absent, or it reads on a confidential scope): wharf's
    `scopes check` and `scopes set` say it; the readers only refuse (council_key)."""
    if not isinstance(scope, dict) or "council" not in scope:
        return None
    if council_key(scope) is None:
        return ("council is %r, not an object of %s naming a login each"
                % (scope.get("council"), " and ".join(COUNCIL_PROVIDERS)))
    if scope.get("confidential") is not True:
        return "council allowlists arms of a confidential scope, and this one is open (an open scope's arms need none)"
    return None


SHEEP_PUBLISH = ("pages", "status", "all")   # a scope's sheep.publish values (scope_sessions reads them)
SHEEP_TEAM_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")
SHEEP_FIELDS = frozenset(("publish", "team", "repo_teams"))
_SHEEP_PREFIX_RE = re.compile(r"^(?:[A-Za-z][A-Za-z0-9+.-]*://[^/]*/|gh:|[^/\s:]+:)")


def scope_sheep_problem(scope):
    """Why a scope's sheep block is invalid, or None (an absent block is valid: no Team, sessions send status)."""
    if not isinstance(scope, dict) or "sheep" not in scope:
        return None
    if scope.get("confidential") is not True:
        return "sheep requires a confidential scope"
    sheep = scope["sheep"]
    if not isinstance(sheep, dict):
        return "sheep must be an object with publish and team"
    if sheep.get("publish") not in SHEEP_PUBLISH:
        return "sheep.publish must be pages, status or all"
    team = sheep.get("team")
    if not isinstance(team, str) or not SHEEP_TEAM_RE.fullmatch(team):
        return "sheep.team must be a nonempty team slug"
    return None


def _sheep_takers(key: str, conf: dict) -> tuple:
    """(takers, unread): confidential scopes taking KEY; unread is True if any check could not be read."""
    if "\x00" in key:
        return frozenset(), True
    try:
        os.fsencode(key)
        if key.startswith("/") and not is_glob(key):
            try:
                os.stat(key)
            except OSError as e:
                if e.errno == errno.ELOOP:
                    return frozenset(), True
    except ValueError:
        return frozenset(), True
    out, unread = set(), False
    for n, sc in conf.items():
        ms = sc.get("repos")
        if ms is None:
            continue
        if not (isinstance(ms, list) and all(isinstance(m, str) for m in ms)):
            unread = True
            continue
        try:
            for m in ms:
                if "\x00" in m:
                    raise ValueError("nul")
                os.fsencode(m)
                if m.startswith("/") and not is_glob(m):
                    try:
                        os.stat(m)
                    except OSError as e:
                        if e.errno == errno.ELOOP:
                            raise
            if scope_of_repo(key, reg={"scopes": {n: sc}})[0]:
                out.add(n)
        except (OSError, RuntimeError, ValueError, re.error):
            unread = True
    return frozenset(out), unread


def _sheep_known(scope: dict, repos: dict) -> set:
    ms = scope.get("repos") if isinstance(scope.get("repos"), list) else ()
    lit = {e for e in ms if isinstance(e, str) and e and not is_glob(e)}
    return {k for k in set(repos) | lit if isinstance(k, str) and k and not is_glob(k)}


def _sheep_entry_faults(name: str, key: object, team: object, known: set, conf: dict,
                        reg_unread: bool = False) -> list:
    out = []
    if not isinstance(key, str) or not key.strip() or is_glob(key):
        out.append("sheep.repo_teams entry key must be an exact repo key, not empty or a glob")
    elif reg_unread:
        out.append("sheep.repo_teams entry could not be verified against confidential scope membership")
    else:
        tk, unread = _sheep_takers(key, conf) if key in known else (frozenset(), False)
        if unread:
            out.append("sheep.repo_teams entry could not be verified against confidential scope membership")
        elif name not in tk:
            out.append("sheep.repo_teams names a key that is not a registered member of this scope (a repository it still means gets no page; a key that means none leaves it on the scope's Team)")
        elif len(tk) != 1:
            out.append("sheep.repo_teams names a key taken by more than one confidential scope")
    if not isinstance(team, str) or not SHEEP_TEAM_RE.fullmatch(team):
        out.append("sheep.repo_teams team must be a nonempty team slug")
    return out


def sheep_repo_problems(name: str, scope: object, reg: object = None) -> list:
    """Page-only faults of confidential scope NAME's sheep block (unknown fields and repo_teams), judged
    apart from scope_sheep_problem so scope_sessions stays unchanged. Fixed diagnostics: no raw path or value."""
    if not isinstance(scope, dict) or scope.get("confidential") is not True or not isinstance(scope.get("sheep"), dict):
        return []
    sheep, out = scope["sheep"], []
    if any(k not in SHEEP_FIELDS for k in sheep):
        out.append("sheep has an unknown field (only publish, team and repo_teams are allowed)")
    if "repo_teams" not in sheep:
        return out
    rt = sheep["repo_teams"]
    if not isinstance(rt, dict) or not all(isinstance(k, str) for k in rt):
        return out + ["sheep.repo_teams must be an object mapping member repo keys to team slugs"]
    if not rt:
        return list(dict.fromkeys(out))
    if reg is None:
        reg_d, torn = read_registry()
        bad_reg = torn or not isinstance(reg_d, dict)
    else:
        reg_d, bad_reg = reg, not isinstance(reg, dict)
    if not bad_reg:
        sv, rv = reg_d.get("scopes"), reg_d.get("repos")
        bad_reg = (sv is not None and not isinstance(sv, dict)) or (rv is not None and not isinstance(rv, dict))
    repos = reg_d.get("repos") if not bad_reg and isinstance(reg_d.get("repos"), dict) else {}
    conf = dict(confidential_scopes(reg=reg_d)) if not bad_reg else {}
    conf[name] = scope
    bad_reg = bad_reg or registry_malformed({"scopes": conf})
    known = _sheep_known(scope, repos) if not bad_reg else set()
    for k, v in rt.items():
        out.extend(_sheep_entry_faults(name, k, v, known, conf, reg_unread=bad_reg))
    return list(dict.fromkeys(out))


def _repo_token(raw: str) -> str:
    s = raw.strip()
    s = _guard_slug(s) or repo_slug(s) or _SHEEP_PREFIX_RE.sub("", s)
    s = _norm_guard_rel(s)
    s = re.sub(r"(?:/\.git|\.git)$", "", s, flags=re.I)
    return _fold(s.rstrip("/"))


def _origin_name(url: str) -> str:
    """The configured origin as a name: an address whole, a local path by its last part (its parents name nothing)."""
    head = url.split("/", 1)[0]
    if url.lower().startswith("file://") or ("://" not in url and ":" not in head):   # git's own rule for a local path
        return os.path.basename(re.sub(r"/\.git$", "", url.rstrip("/"), flags=re.I).rstrip("/"))
    return url


def _repo_names(own: str, keys: set, repos: dict) -> tuple:
    """(full_names, base_names) identifying checkout OWN and its registry KEYS (folded)."""
    full, base = set(), set()
    rk = repo_key(own) or ""
    raws = [os.path.basename(own)] + ([rk] if rk and not rk.startswith("/") else [])
    raws += [os.path.basename(k.rstrip("/")) if k.startswith("/") else k for k in keys]
    # the configured origin: a registry entry may give no `github`, and a literal member has no entry at all
    try:
        origin = subprocess.run(["git", "-C", own, "config", "--get", "remote.origin.url"],
                                capture_output=True, stdin=subprocess.DEVNULL, timeout=30, env=_git_clean_env())
    except (OSError, subprocess.SubprocessError):
        raise ValueError("repository origin did not read") from None
    if origin.returncode not in (0, 1):
        raise ValueError("repository origin did not read")
    if origin.returncode == 0:
        raws.append(_origin_name(origin.stdout.decode("utf-8", "replace").strip()))
    for k in keys:
        spec = repos.get(k) if isinstance(repos, dict) else None
        if isinstance(spec, dict) and isinstance(spec.get("github"), str):
            raws.append(spec["github"])
    for r in raws:
        tok = _repo_token(r) if r else ""
        if tok:
            full.add(tok)
            base.add(tok.rsplit("/", 1)[-1])
    return full, base


def _key_abs_targets(keys: set, roots: set) -> list:
    p_real = os.path.realpath(str(PROJECTS))
    out = list(roots)
    for k in keys:
        if k.startswith("/"):
            kc = k.rstrip("/") or "/"
            out.append(k)
            if kc != "/":
                out.append(os.path.join(os.path.realpath(os.path.dirname(kc)), os.path.basename(kc)))
        else:
            raw_k = str(PROJECTS / k)
            kc = raw_k.rstrip("/")
            out.extend((raw_k, os.path.join(p_real, k),
                        os.path.join(os.path.realpath(os.path.dirname(kc)), os.path.basename(kc))))
    for r in roots:
        rk = repo_key(r)
        if rk and not rk.startswith("/"):
            out.extend((str(PROJECTS / rk), os.path.join(p_real, rk)))
    return out


def _means_checkout(entry: object, own: str, keys: set, names: tuple, all_named: object = (),
                    worktrees: object = None) -> bool:
    """True when a wrong sheep.repo_teams key ENTRY still means checkout OWN (keys KEYS)."""
    if not isinstance(entry, str):
        return False
    if "\x00" in entry or entry in keys:
        return True
    s = entry.strip()
    if not s:
        return False
    if s in keys:
        return True
    roots = set(worktrees) | {own} if worktrees else {own}
    abs_targets = None
    if is_glob(s):
        try:
            gs = os.path.expanduser(s) if s.startswith("~") else s
            if "\x00" in gs:
                return True
            os.fsencode(gs)
            fs = _fold(gs)
            cands = list(keys) + [rk for r in roots for rk in (repo_key(r),) if rk]
            if gs.startswith("/"):
                cut = min((gs.find(ch) for ch in "*?[" if ch in gs), default=len(gs))
                slash = gs.rfind("/", 0, cut)
                static = gs[:slash] if slash > 0 else "/"
                tail = gs[slash:] if slash > 0 else gs
                os.fsencode(static)
                try:
                    os.stat(static)
                except OSError as e:
                    if e.errno == errno.ELOOP:
                        return True
                real_gs = _glob_escape(os.path.realpath(static).rstrip("/")) + tail
                pats = (fs, _fold(real_gs))
                abs_targets = _key_abs_targets(keys, roots)
                if (any(entry_takes(g, k) for g in (gs, real_gs) for k in cands)
                        or any(fnmatch.fnmatchcase(_fold(k), p) for k in cands for p in pats)
                        or any(fnmatch.fnmatchcase(_fold(t), p) for t in abs_targets for p in pats)):
                    return True
            else:
                rel_cands = [k for k in cands if not k.startswith("/")]
                tokens = set(names[0]) | set(names[1])
                rel_targets = ({_fold(k) for k in rel_cands}
                               | {"/" + _fold(k) for k in rel_cands}
                               | tokens
                               | {"/" + t for t in tokens if not t.startswith("/")})
                if (any(entry_takes(gs, k) for k in rel_cands)
                        or any(fnmatch.fnmatchcase(t, fs) for t in rel_targets)):
                    return True
        except (OSError, RuntimeError, ValueError, re.error):
            return True   # Python 3.9 fnmatch reversed range or bad ~ / realpath: fail closed
    if entry in all_named:
        try:
            os.fsencode(entry)
            rp = os.path.realpath(entry if entry.startswith("/") else str(PROJECTS / entry))
            return any(_fold(rp) == _fold(root) for root in roots)
        except ValueError:
            return True   # a key that does not read means every checkout; Apple's 3.9.6 realpath lets it come this far
        except (OSError, RuntimeError):
            return False
    try:
        exp = os.path.expanduser(s) if s.startswith("~") else s
    except (OSError, ValueError):
        return True
    if abs_targets is None:
        abs_targets = _key_abs_targets(keys, roots)
    for cand in (exp, re.sub(r"(?:/\.git|\.git)$", "", exp.rstrip("/"), flags=re.I)):
        if not cand or "\x00" in cand:
            continue
        try:
            os.fsencode(cand)
            raw_p = cand if cand.startswith("/") else str(PROJECTS / cand)
            rp = os.path.realpath(raw_p)
            checks = (rp,) if ".." in raw_p.split("/") else (rp, raw_p.rstrip("/") or "/")
            if any(_under(p, target) for p in checks for target in abs_targets):
                return True
        except (OSError, RuntimeError, ValueError):
            return True
    tok = _repo_token(s)
    return bool(tok) and (tok in names[0] or tok.rsplit("/", 1)[-1] in names[1])


def _sheep_misplaced(entry: str, own: str, worktrees: object, p: str) -> bool:
    """True when registered key ENTRY, not one of checkout OWN's keys, still holds file P: its folder is one of the
    checkout's trees (a linked worktree, a second spelling on a case-folding disk), or a folder inside one that
    holds P, there or at the same place in P's own tree. A nested repository's files have another OWN."""
    folder, trees = entry if entry.startswith("/") else str(PROJECTS / entry), set(worktrees or ()) | {own}
    for tree in trees:
        try:
            if os.path.samefile(folder, tree):
                return True
        except (OSError, ValueError):
            continue   # not on this disk: no folder of this checkout
    real = os.path.realpath(folder)
    home = max((t for t in trees if _under(real, t)), key=len, default=None)
    top = max((t for t in trees if _under(p, t)), key=len, default=own)
    if home is None:
        return False
    rest = real.split("/")[len(home.rstrip("/").split("/")):]   # by parts: _under folds case, os.path.relpath does not
    return _under(p, real) or _under(p, "/".join([top.rstrip("/")] + rest))


def _sheep_repo_team(name: str, scope: dict, reg: dict, own: str, keys: set, mode: object,
                     worktrees: object = None, p: str = "") -> object:
    """Apply scope-wide, checkout-only and mode fences after scope_sheep's path/guarded/taker checks."""
    if scope_sheep_problem(scope) or not isinstance(scope.get("sheep"), dict):
        return None
    sheep = scope["sheep"]
    rt = sheep.get("repo_teams")
    if any(k not in SHEEP_FIELDS for k in sheep) or (
            "repo_teams" in sheep and (not isinstance(rt, dict) or not all(isinstance(k, str) for k in rt))):
        return None
    if mode == "scope":
        return {"publish": sheep["publish"], "team": sheep["team"]}
    if mode not in (None, "document"):
        return None
    repos = reg.get("repos") if isinstance(reg.get("repos"), dict) else {}
    conf = confidential_scopes(reg=reg)
    all_named = set(repos) | {e for sc in conf.values() for e in (sc.get("repos") or [])
                              if isinstance(e, str) and e and not is_glob(e)}
    names = None   # read only for a faulty entry: it asks git
    for sname, ssc in (reg.get("scopes") or {}).items():
        srt = ssc["sheep"].get("repo_teams") if isinstance(ssc, dict) and isinstance(ssc.get("sheep"), dict) else None
        if not isinstance(srt, dict):
            continue
        ok_sc = ssc.get("confidential") is True and not scope_sheep_problem(ssc)
        known = _sheep_known(ssc, repos) if ok_sc else set()
        for k, v in srt.items():
            if k not in keys and k in all_named and _sheep_misplaced(k, own, worktrees, p):
                return None   # asked before the faults: a second fault must not turn the hold into the scope's Team
            if ok_sc and not _sheep_entry_faults(sname, k, v, known, conf):
                continue
            names = names or _repo_names(own, keys, repos)
            if _means_checkout(k, own, keys, names, all_named, worktrees=worktrees):
                return None
    vals = [rt[k] for k in keys if k in rt] if isinstance(rt, dict) else []
    if any(not isinstance(v, str) or not SHEEP_TEAM_RE.fullmatch(v) for v in vals):
        return None
    chosen = set(vals)
    if len(chosen) > 1:
        return None
    team, from_entry = (next(iter(chosen)), True) if chosen else (sheep["team"], False)
    if mode is None:
        return None if from_entry else {"publish": sheep["publish"], "team": team}
    return {"publish": sheep["publish"], "team": team, "repo_team": from_entry}


def _under(p, folder):
    """True when real path P is FOLDER (a real path) or lies below it, compared as a case-folding Unicode
    disk compares names (_fold): realpath keeps a caller's case on APFS, so an exact compare let GFILMS/x
    past a guarded gfilms (the build review, 2026-11-08). On a case-sensitive disk it over-fences: the safe
    side. scope_sheep's guarded fences and wharf's `scopes check` share it."""
    p, folder = _fold(p), _fold(folder)
    return p == folder or p.startswith(folder.rstrip("/") + "/")


def scope_sheep(path, reg=None, *, mode=None):
    """The sheep block (publish, team) of the one confidential scope whose registered repository holds
    PATH, else None: no page is written to spacesheep, as before the block existed (sessions: scope_sessions).

    The owner's rule (2026-11-07): a Team is a value set by hand on a confidential scope (`scopes set
    <scope> --sheep-team …`); a session in a repository that is part of that scope may publish to it,
    and anything else does not write to spacesheep. So no Team is inferred from how a path is spelt on
    disk. Git names the main checkout of the file the OS opens; the registry's keys whose folder is that
    checkout are the repository; the core's one membership rule (entry_takes, every scope walked) judges
    those configured keys. No disk glob and no folder walk; membership compares realpaths exactly, and
    paths are folded (case, Unicode) only in the guarded compare, the safe side. What is left is
    configuration, which `scopes check` reads (docs/sheep-scope-rule-2026-11-07.md, its spec).

    None for: a torn or malformed registry (one read_registry snapshot; REG may supply it), a missing
    path, a guarded list that does not read (the registry's `guarded` no list of names included), a path outside git (a bare repo, a submodule), a checkout no
    key names, a guarded name in a key or a checkout or file at or under a guarded folder, a toplevel
    that is none of the checkout's worktrees (a `.git` link or `gitdir:` file elsewhere), a hard-linked
    file, keys the scopes place differently, no confidential taker or two, a taker of the checkout's own
    key or of the file's path as given that is not the grant's scope, and an invalid block. Never raises.

    MODE "document" gives the Team PATH's pages go to and `repo_team`, whether a `sheep.repo_teams` entry chose it;
    "scope" the scope's own; none, None on a mapped checkout. None too for an unknown MODE or `sheep` field, a map
    that is no object, a wrong or misplaced entry that means this checkout, and two of its entries that differ.
    """
    if reg is None:
        reg, torn = read_registry()
        if torn or reg is None:
            return None
    if (not isinstance(reg, dict)
            or (reg.get("scopes") is not None and not isinstance(reg.get("scopes"), dict))
            or (reg.get("repos") is not None and not isinstance(reg.get("repos"), dict))
            or (reg.get("guarded") is not None and not (isinstance(reg.get("guarded"), list)
                                                      and all(isinstance(x, str) for x in reg["guarded"])))
            or registry_malformed(reg)):
        return None   # a `guarded` that is no list of names narrows everything (build review round 2)
    if not path or not isinstance(path, (str, bytes, os.PathLike)):
        return None
    try:
        raw = os.fsdecode(path)
        if not raw:
            return None
        # the file the OS opens (keel publishes the resolved file); a relative spelling is the cwd's file
        given = os.path.abspath(raw)
        p = os.path.realpath(raw)
        if not os.path.exists(p):
            return None
        st = os.stat(p)
        if stat.S_ISREG(st.st_mode) and st.st_nlink > 1:
            return None   # 6c: a second name for a file is no proof whose content it is
        glines, gwhy = config_read("regatta/guarded")
        if gwhy or (glines is None and overlay_installed()):
            return None   # the guarded list does not read, or is gone on an overlay host (sheep_gate's PRIVATE_UNREAD)
        guarded = guarded_raw(reg, glines)
        gfolders = [os.path.realpath(PROJECTS / g) for g in guarded]
        if any(_under(p, g) for g in gfolders):
            return None   # 6a: the file itself lies in a guarded folder, whatever git calls its repo
        folder = p if os.path.isdir(p) else os.path.dirname(p)
        env = _git_clean_env()   # a hook's GIT_DIR names no repo for another folder
        # git's bytes as printed, only the last newline dropped: a strip ate a folder's trailing space, and a
        # path holding a newline must not split into two (the build review, 2026-11-08)
        out = _git_out(folder, "rev-parse", "--path-format=absolute", "--git-common-dir", "--show-toplevel",
                       binary=True, env=env)
        lines = os.fsdecode(out or b"\n")[:-1].split("\n")
        if len(lines) != 2 or not lines[0].endswith("/.git"):
            return None   # outside git, a bare repo, a submodule
        own, top = os.path.realpath(lines[0][:-len("/.git")]), os.path.realpath(lines[1])
        listed = os.fsdecode(_git_out(own, "worktree", "list", "--porcelain", "-z", binary=True, env=env) or b"")
        worktrees = {os.path.realpath(x[len("worktree "):]) for x in listed.split("\0") if x.startswith("worktree ")}
        if top not in worktrees:
            return None   # 6a: a .git link or gitdir: file to a member's .git makes no folder that member
        if any(_under(own, g) for g in gfolders):
            return None   # the checkout is, or lies in, a guarded folder (the list's spelling, resolved)
        conf = confidential_scopes(reg=reg)
        repos = reg.get("repos") or {}
        literal = {e for sc in conf.values() for e in (sc.get("repos") or []) if isinstance(e, str) and e and not is_glob(e)}
        keys = {k for k in set(repos) | literal if isinstance(k, str) and k
                and os.path.realpath(k if k.startswith("/") else str(PROJECTS / k)) == own}
        if not keys:
            return None   # a repository the registry does not name is nobody's
        fold = {_fold(g) for g in guarded}
        if any(_fold(part) in fold for k in keys for part in k.split("/") if part):
            return None   # a guarded name in a key

        def takers(key):
            return frozenset(n for n, sc in conf.items() if scope_of_repo(key, reg={"scopes": {n: sc}})[0])

        verdicts = {takers(k) for k in keys}
        if len(verdicts) != 1:
            return None   # two keys name one folder and the scopes place them differently
        mine = next(iter(verdicts))
        if len(mine) != 1:
            return None   # no confidential scope, or two
        # 6b: a scope that takes the checkout by its own key or the file's path as given (repo_key of the
        # file, not of a linked folder's name), though no registered key names it, fences; it never grants
        if any(takers(k) - mine for k in {repo_key(own), repo_key(given)} if k):
            return None
        name = next(iter(mine))
        return _sheep_repo_team(name, conf[name], reg, own, keys, mode, worktrees=worktrees, p=p)
    except (OSError, ValueError, TypeError, RuntimeError, re.error):
        return None   # an unreadable folder, a path that is no path: doubt reads None


def scope_login(name, path=None):
    """The account label scope `name` runs on (its `login`), or None."""
    s = scope_registry(path)[1].get(name) or {}
    v = s.get("login") if isinstance(s, dict) else None
    return v if isinstance(v, str) and v else None


def scope_yard(name, path=None):
    """The host scope `name`'s ships are driven from (its `yard`: the one Mac whose tick drives them
    and where `wharf apply --yard` lays them), or None — absent and `null` alike, so a scope with no
    yard keeps today's plain apply."""
    s = scope_registry(path)[1].get(name) or {}
    v = s.get("yard") if isinstance(s, dict) else None
    return (v.strip() or None) if isinstance(v, str) else None   # stripped, as the yard rule and the tick read it


def scope_yards(path=None):
    """{name: host} for each scope with a yard (scope_yard's rule); {} when none has one."""
    scopes = scope_registry(path)[1]
    out = {n: s.get("yard") for n, s in scopes.items() if isinstance(s, dict)}
    return {n: v.strip() for n, v in out.items() if isinstance(v, str) and v.strip()}


def pass_road(name, reg=None):
    """The one road a pass of scope `name` starts by (evolve-any-node S3): `queue` where the registry's `pass_road` line
    says so (the week's entry in the cycle store, whose claim is the start's), else `yard` (the yard rule below). None where
    it cannot be told, for the caller to refuse: a registry that does not read, or a line that is neither word."""
    if reg is None:
        reg, torn = read_registry()
        if torn:
            return None
    s = ((reg or {}).get("scopes") or {}).get(name)
    v = s.get("pass_road") if isinstance(s, dict) else None
    return "yard" if v is None else v if v in ("queue", "yard") else None


# One rule for a scope's yard (scope-yard-any-host, 2026-12-21): any host that has access to the scope
# may be its yard — confidential or not, Mac or node. Enforced in one function, scope_yard_allowed(), which
# `scopes set --yard`, `regatta check`, `helm send`, `wharf apply --yard` and the tick all call.
# What "has access to the scope" means:
#  * A node dedicated to another scope here (`wharf-runs/nodes/<folder>/scope` naming another scope, with or
#    without `ssh`; `wharf-runs/node/scope`; or, on the host named `<scope>-agent`, an older render's `node/clones` holding its
#    repo; a confidential scope's `<scope>-agent`, by its name whatever a folder says) never has access to this scope, even if listed in `lighthouse/hosts` or `berths`. A node folder here with no
#    `ssh` is never counted as a shared node and refuses as a yard.
#  * With explicit `berths` on the scope: any host in `berths` (case-blind; `[]` or malformed admits none).
#  * Without `berths` on a confidential scope (never inherits the fleet, repo_host_policy): its own dedicated
#    node told here, or a host in its anchor repo's explicit `hosts` list.
#  * Without `berths` on an open scope (inherits the fleet, scope-only-berths): any host not dedicated to
#    another scope (with require_known=True, a known fleet host so typos fail at write/check time).
#  * A builder row (`<host>-gpt`, `<host>-agy`, `<host>-cc`) is a vendor login on a host, never a host: no scope's yard, though
#    `berths` and `wharf-runs/features` list it.
# Anything that will not read — the registry, a confidential flag, a berths list, or (for a `-agent` peer or
# this host) a node folder or key — fails closed.
NODES_DIR, NODE_ROLE = "wharf-runs/nodes", "agent"   # orca-host's names: a node's peer is `<name>-agent`
NODE_KEY = "wharf-runs/node/"   # the shared node's keys on a Mac; a named node's payload on the node itself
NODE_GUEST_SSH = NODE_KEY + "agent-ssh"   # the shared node's `<name>-agent` guest's alias on a Mac (node/ssh is its host's)


def _node_key(key):
    """(lines, why) of a node config key, a link whose target moved unreadable (orca-host's rule)."""
    path = CONFIG / key
    if os.path.islink(path) and not os.path.exists(path):
        return None, "is a link whose target moved"
    return config_read(key)


def _guest_share():
    """nodes_here's word on the shared node a Mac drives: True where NODE_GUEST_SSH names its guest's alias, False
    where the key will not read (no share, and none for a folder of the same peer), None where it is absent
    (neutral: no reachable guest, yet no word against a folder that names one)."""
    guest, why = _node_key(NODE_GUEST_SSH)
    return False if why else (True if (guest or [""])[0].strip() else None)


def _read_node_folders(root, conf, tell, bind, held, held_p, whys):
    """Scan `wharf-runs/nodes/<name>/` folders into `tell`, `bind`, `held`, `held_p` and `whys`.
    Returns an unreadable-directory error string (aborting nodes_here) or None."""
    try:
        names = sorted(p.name for p in root.iterdir() if not p.name.startswith(".")) if os.path.lexists(root) else []
    except OSError as e:
        return "%s does not read (%s)" % (root, e.strerror or type(e).__name__)
    for name in names:
        try:   # os.stat, never Path.is_dir: from Python 3.13 that swallows EACCES and reads as "not a folder"
            folder = stat.S_ISDIR(os.stat(root / name).st_mode)
        except (FileNotFoundError, NotADirectoryError):
            folder = False
        except OSError as e:   # a folder it may list but not search; a link loop
            if e.errno == errno.ELOOP:
                folder = False
            else:
                return "%s does not read (%s)" % (root / name, e.strerror or type(e).__name__)
        if not folder:
            whys.append("%s is not a folder (a link whose target moved?)" % (root / name))
            continue
        got = {}
        for k in ("scope", "name", "ssh"):
            got[k], why = _node_key("%s/%s/%s" % (NODES_DIR, name, k))
            if why:
                whys.append("%s %s" % (root / name / k, why))
                break
        else:
            named = (got["scope"] or [None])[0]
            peer = ("%s-%s" % ((got["name"] or [name])[0], NODE_ROLE)).lower()
            ssh = (got["ssh"] or [""])[0].strip()
            owner = named if named in conf else None
            if named:
                bind(peer, named)
            if named and not ssh:
                msg = "%s names scope %s and no ssh (the Host alias this host reaches it by)" % (root / name, named)
                if owner:
                    held[owner] = msg
                    owner = None
                held_p[peer] = msg
            elif not named and not ssh:
                held_p[peer] = "%s names no ssh (the Host alias this host reaches it by)" % (root / name)
            tell(peer, owner, share=not named and bool(ssh))
    return None


def _read_local_node(flagged, conf, me, tell, bind, local_out, local_bound, local_whys, want_shared):
    """Read `wharf-runs/node/{name,scope,clones}` for this host into `tell`/`bind`, `local_out`/`local_bound`
    and `local_whys`. Returns None (errors are appended to `local_whys`)."""
    keys = {}
    for k in ("name", "scope", "clones"):
        keys[k], why = _node_key(NODE_KEY + k)
        if why:
            local_whys.append("%s %s" % (CONFIG / (NODE_KEY + k), why))
            return
    if keys["name"]:   # the shared node this Mac drives: no scope's (yard-node's fence)
        tell("%s-%s" % (keys["name"][0], NODE_ROLE), None, share=_guest_share() if want_shared else None)
    if keys["scope"] is not None:   # a named node, by its payload's own word: empty is a shared one
        owner = (keys["scope"] or [None])[0]
        if owner:
            bind(me, owner)
            local_bound[me] = owner
        own = owner if owner in conf else None
        local_out[me] = own
        tell(me, own, share=not owner)
    elif keys["clones"]:   # a named node rendered before the key: its clones, on the registry's own flags
        owners = set()
        for line in keys["clones"]:
            key = line.split()[0]
            for n, s in flagged.items():
                try:
                    if scope_of_repo(key, reg={"scopes": {n: s}})[0]:
                        owners.add(n)
                except TypeError:   # a confidential scope whose repos is no list: nothing is told
                    local_whys.append("scope %s's repos is no list" % n)
                    return
        if len(owners) > 1:
            local_whys.append("this node's %s clones repos of several confidential scopes (%s): no one scope's node" % (
                CONFIG / (NODE_KEY + "clones"), ", ".join(sorted(owners))))
            return
        owner = next(iter(owners), None)
        # only the host named `<scope>-agent` is that scope's node: a shared node may carry its repo too
        named = owner if owner and me == ("%s-%s" % (owner, NODE_ROLE)).lower() else None
        if named:
            bind(me, named)
            local_bound[me] = named
        own_here = named if named in conf else None
        local_out[me] = own_here
        tell(me, own_here)


def nodes_here(reg, confidential=None, me=None, shared=None, scoped=None, held_peers=None, errors=None):
    """({peer: scope or None}, why, held): every node this host can tell, its peer lower-cased, each with the
    confidential scope it is the own node of — None for a shared node, an open scope's, or a folder with no
    `ssh`, which helm send cannot reach (that confidential scope's reason goes in HELD, {scope: why}).
    Told by the node folders (`wharf-runs/nodes/<folder>/`), the shared node's `name`, and this host's own
    name (ME, else host_name()) on a named node (`wharf-runs/node/scope`, else an older render's `clones`).
    REG: a registry read_registry() parsed (never torn); CONFIDENTIAL: {scope: True|False} for a flag a write
    is about to change (never on the clones road). WHY: None, or why the nodes here cannot be told — then
    nothing is told (fails closed: a folder or key that will not read could be any scope's).
    SHARED: a set filled with peers positively told as a shared node, no scope's by its own word, that this
    host reaches. SCOPED: a dict filled with {peer: scope} for every node bound to a scope here — confidential,
    open or unsynced, with or without `ssh`. HELD_PEERS: a dict filled with {peer: why} for every node folder
    here that names no `ssh`. ERRORS: optional dict filled with `nodes` (`wharf-runs/nodes/*` error or None),
    `node` (`wharf-runs/node/*` error or None), and this host's own `local_scoped`/`local_peers` when `node`
    read cleanly. SHARED/SCOPED/HELD_PEERS are left empty when WHY. Never raises."""
    flagged = dict(confidential_scopes(reg=reg or {}))   # the registry's own flags
    conf = dict(flagged)
    for name, flag in (confidential or {}).items():
        sc = ((reg or {}).get("scopes") or {}).get(name)
        if flag is True and isinstance(sc, dict):
            conf[name] = sc
        elif flag is False:
            conf.pop(name, None)
    me_l = (me or host_name()).lower()
    out, folder_whys, local_whys, held, apart, nope = {}, [], [], {}, set(), set()
    bound, held_p, local_out, local_bound = {}, {}, {}, {}

    def _tell(peer, owner, share=False, target=None):
        peer = peer.lower()
        if peer in out and out[peer] != owner:
            msg = "two nodes here give the peer %s, of %s and %s" % (peer, out[peer] or "no scope", owner or "no scope")
            (local_whys if target is local_whys and peer == me_l else folder_whys).append(msg)
        out[peer] = owner
        if share is not None:
            (apart if share and owner is None else nope).add(peer)

    def _bind(peer, name_of_scope, target=None):
        peer = peer.lower()
        if peer in bound and bound[peer] != name_of_scope:
            msg = "two nodes here give the peer %s, of %s and %s" % (peer, bound[peer], name_of_scope)
            (local_whys if target is local_whys and peer == me_l else folder_whys).append(msg)
        bound[peer] = name_of_scope

    err = _read_node_folders(CONFIG / NODES_DIR, conf, _tell, _bind, held, held_p, folder_whys)
    if err:
        folder_whys.append(err)
    _read_local_node(flagged, conf, me_l,
                     lambda p, o, share=False: _tell(p, o, share=share, target=local_whys),
                     lambda p, n: _bind(p, n, target=local_whys),
                     local_out, local_bound, local_whys, shared is not None)
    nodes_err = "; ".join(folder_whys) or None
    node_err = "; ".join(local_whys) or None
    if errors is not None:
        errors.update({"nodes": nodes_err, "node": node_err,
                       "local_scoped": {} if node_err else dict(local_bound),
                       "local_peers": {} if node_err else dict(local_out)})
    all_whys = folder_whys + local_whys
    if all_whys:
        return {}, "; ".join(all_whys), {}
    if shared is not None:
        shared.update(p for p in apart - nope if out.get(p) is None and p not in bound)
    if scoped is not None:
        scoped.update(bound)
    if held_peers is not None:
        held_peers.update(held_p)
    return out, None, held


def _nodes_snapshot(reg, confidential=None, me=None):
    """One read of nodes_here() with its shared, scoped, held_peers and split error maps, for batch callers."""
    shared, scoped, held_peers, errors = set(), {}, {}, {}
    peers, why, held = nodes_here(reg or {}, confidential=confidential, me=me,
                                  shared=shared, scoped=scoped, held_peers=held_peers, errors=errors)
    return peers, why, held, shared, scoped, held_peers, errors


def _fenced_flag(sc):
    """Is scope block SC confidential, or its flag malformed (which fails closed as confidential)?"""
    return isinstance(sc, dict) and "confidential" in sc and sc["confidential"] is not False


def _named_node_of(host, scope, scopes):
    """The other scope whose own node HOST is by its name, `<name>-agent` of a confidential (or malformed-flag)
    scope beside SCOPE, or None: what the registry alone tells of a node, on every host alike."""
    h = host.lower()
    return next((n for n, sc in scopes.items()
                 if n != scope and _fenced_flag(sc) and h == ("%s-%s" % (n, NODE_ROLE)).lower()), None)


def _fleet_yard_hosts(reg, peers, scoped, open_scope=None):
    """Known fleet hosts (lower-cased) for an open berthless scope's typo check: configured hosts, shared nodes
    told here, and hosts listed on open scopes' berths or open repos' hosts — never another scope's dedicated
    node (`scoped`), and never a confidential scope or one whose `confidential` flag is non-boolean (bar
    OPEN_SCOPE, when a pending `--open` edit is opening it)."""
    known = set(configured_hosts())
    known |= {p for p in peers if p not in scoped}
    if isinstance(reg, dict):
        scopes = reg.get("scopes") if isinstance(reg.get("scopes"), dict) else {}
        repos = reg.get("repos") if isinstance(reg.get("repos"), dict) else {}
        fenced = {n: sc for n, sc in scopes.items() if n != open_scope and isinstance(sc, dict) and (
            sc.get("confidential") is True or ("confidential" in sc and not isinstance(sc["confidential"], bool)))}
        fenced_torn = any(sc.get("repos") is not None and not (
            isinstance(sc.get("repos"), list) and all(isinstance(e, str) for e in sc["repos"]))
                          for sc in fenced.values())
        fenced_entries = [e for sc in fenced.values()
                          for e in (sc.get("repos") if isinstance(sc.get("repos"), list) else []) if isinstance(e, str)]
        for n, sc in scopes.items():
            if not isinstance(sc, dict) or n in fenced:
                continue
            b = sc.get("berths")
            if isinstance(b, list):
                known.update(x.strip().lower() for x in b if isinstance(x, str) and x.strip())
        if not fenced_torn:
            for key, spec in repos.items():
                if not isinstance(spec, dict) or any(entry_takes(e, key) for e in fenced_entries):
                    continue
                hs = spec.get("hosts")
                if isinstance(hs, list):
                    known.update(x.strip().lower() for x in hs if isinstance(x, str) and x.strip())
        known -= {h for h in known if _named_node_of(h, open_scope, scopes)}
    return {h for h in known - set(scoped) if not split_builder_row(h)[1]}


def _key_yard_refusal(scope, host, key, reg, scopes, me_l, snap, remote_peer=False):
    """Cross-scope repo check for scope_yard_allowed(): HOST must also have access to every confidential scope
    (and fails closed on any scope with a malformed non-boolean `confidential` flag or non-list repos)
    taking KEY; open scopes and open umbrellas never restrict a confidential scope's own yard."""
    for cname, csc in scopes.items():
        if cname == scope:
            continue
        if not isinstance(csc, dict):
            continue   # it holds no repo, as every reader of the scopes has it
        bad_flag = "confidential" in csc and not isinstance(csc["confidential"], bool)
        if csc.get("confidential") is not True and not bad_flag:
            continue
        ms = csc.get("repos")
        if ms is not None and not (isinstance(ms, list) and all(isinstance(m, str) for m in ms)):
            return "repo %s cannot be judged against confidential scope %s (its repos is no list)" % (key, cname)
        if ms and scope_of_repo(key, reg={"scopes": {cname: csc}})[0]:
            if bad_flag:
                return "repo %s is held by scope %s, whose confidential is %r, not true or false" % (
                    key, cname, csc["confidential"])
            if not scope_yard_allowed(cname, host, reg=reg, me=me_l, nodes=snap, remote_peer=remote_peer)[0]:
                # its own reason would list that scope's berths and hosts to a caller from another scope
                return "repo %s is held by confidential scope %s, and %s has no access to it" % (key, cname, host)
    return None


def anchor_yard_hosts(sc, reg):
    """The explicit `hosts` list of scope block SC's anchor (its first entry, by key or by path), or None."""
    first = (sc.get("repos") or [None])[0] if isinstance(sc.get("repos"), list) else None
    repos = reg.get("repos") if isinstance(reg.get("repos"), dict) else {}
    spec = repos.get(repo_key(first)) if isinstance(first, str) and not is_glob(first) else None
    return spec["hosts"] if isinstance(spec, dict) and isinstance(spec.get("hosts"), list) else None


def untold_node_yard(name, yard, reg, confidential=None, nodes=None):
    """Is YARD a node's peer that nothing here tells, for berthless scope NAME (CONFIDENTIAL: a flag a write is
    about to set)? A confidential one has no anchor `hosts` to judge it by either; an open one may use any shared
    node, which `scopes set` accepts on the host with its folder. Then this host lacks that folder and only a host
    that has it can judge: a note, no refusal of the yard the scope already has. Never a node that is by its name
    another confidential scope's own, nor under a `confidential` that is not true or false."""
    scopes = reg.get("scopes") if isinstance(reg.get("scopes"), dict) else {}
    sc = scopes.get(name)
    if not isinstance(sc, dict) or not isinstance(yard, str) or "berths" in sc:
        return False
    flag = sc.get("confidential", False) if confidential is None else confidential
    if not isinstance(flag, bool):
        return False
    h = yard.strip().lower()
    peers, nwhy, _held, _shared, scoped, _held_peers, _errs = nodes if nodes is not None else _nodes_snapshot(reg)
    return (h.endswith("-" + NODE_ROLE) and not nwhy and h not in peers and h not in scoped
            and (not flag or anchor_yard_hosts(sc, reg) is None) and _named_node_of(h, name, scopes) is None)


def _conf_berthless_access(scope, host, h, sc, reg, eff_peers, remote_peer, is_agent):
    """(ok, why): access check for a confidential scope without `berths` — its own dedicated node told here
    (or, with REMOTE_PEER, any `-agent` peer: the registry's word, whatever a folder here says), or a host in
    its anchor repo's explicit `hosts`."""
    if eff_peers.get(h) == scope or (remote_peer and is_agent):
        return True, None
    explicit = anchor_yard_hosts(sc, reg)
    if explicit is not None and h in {x.strip().lower() for x in explicit if isinstance(x, str) and x.strip()}:
        return True, None
    anchor_hosts = [x.strip() for x in explicit if isinstance(x, str) and x.strip()] if explicit is not None else []
    own = sorted(p for p, s in eff_peers.items() if s == scope)
    has_list = anchor_hosts + [p for p in own if p not in {x.lower() for x in anchor_hosts}]
    if has_list:
        return False, "%s has no access to confidential scope %s (hosts with access: %s)" % (
            host, scope, ", ".join(has_list))
    return False, "%s has no access to confidential scope %s (no berths, no anchor hosts, and not its own node here)" % (
        host, scope)


def scope_yard_allowed(scope, host, reg=None, *, key=None, confidential=None, me=None, require_known=False,
                       nodes=None, remote_peer=False):
    """(ok, why): the one rule for a scope's yard — HOST may be SCOPE's yard iff HOST has access to SCOPE,
    confidential or not, Mac or node. Dedicated nodes bound to another scope are always refused; `-agent`
    peers fail closed on any `nodes_here()` error while non-`-agent` ME fails closed only on `wharf-runs/node/*`
    errors. Explicit `berths` govern when present; berthless confidential scopes admit only their own node or
    explicit anchor `hosts`; berthless open scopes inherit the fleet (checked against known fleet hosts when
    REQUIRE_KNOWN). With KEY, HOST must also have access to every confidential (or malformed-flag) scope taking
    KEY. REMOTE_PEER judges a yard that is another host by the registry alone (a confidential scope's own
    node by its name), never by this host's node folders.
    Never raises."""
    if reg is None:
        reg, torn = read_registry()
        if torn:
            return False, "the registry %s does not read: no scope's yard can be told" % repos_json()
        reg = reg or {}
    elif not isinstance(reg, dict) or registry_malformed(reg):
        return False, "the registry does not read: no scope's yard can be told"
    if not isinstance(host, str) or not host.strip():
        return False, "yard host %r is not a host name" % (host,)
    h = host.strip().lower()
    base, vendor = split_builder_row(host.strip())
    if vendor:
        return False, "%s is a builder login of %s, not a host" % (host, base)
    scopes = reg.get("scopes") if isinstance(reg.get("scopes"), dict) else {}
    sc = scopes.get(scope)
    if not isinstance(sc, dict):
        return False, "no scope %s in the registry" % scope
    if confidential is None and "confidential" in sc and not isinstance(sc["confidential"], bool):
        return False, "scope %s's confidential is %r, not true or false" % (scope, sc["confidential"])
    is_conf = bool(confidential) if confidential is not None else (sc.get("confidential") is True)
    me_l = (me or host_name()).lower()
    flag = {} if confidential is None else {scope: is_conf}
    snap = nodes if nodes is not None else _nodes_snapshot(reg, confidential=flag, me=me_l)
    peers, nwhy, _held, _shared, scoped, held_peers, errs = snap
    is_agent = h.endswith("-" + NODE_ROLE)
    node_why = errs.get("node")
    if is_agent and nwhy and not remote_peer:
        return False, "the nodes here cannot be told for %s: %s" % (host, nwhy)
    if not is_agent and h == me_l and node_why:
        return False, "the node config here cannot be told for %s: %s" % (host, node_why)
    eff_scoped = scoped if not nwhy else (errs.get("local_scoped") or {})
    eff_peers = peers if not nwhy else (errs.get("local_peers") or {})
    # the name first, whatever a folder or a node's payload says, so every host and `scopes check` (the registry alone)
    # answer alike and no yard is left to a tick that refuses it. A peer's node config is its own host's to judge: a
    # stale folder here never drops it
    owner = _named_node_of(h, scope, scopes) or (None if remote_peer else eff_scoped.get(h))
    if owner and owner != scope:
        return False, "%s is scope %s's own node, not %s's" % (host, owner, scope)
    if not remote_peer and h in held_peers:
        return False, held_peers[h]
    ok, why = False, None
    if "berths" in sc:
        raw = sc.get("berths")
        if not isinstance(raw, list) or not all(isinstance(x, str) and x.strip() for x in raw):
            return False, "scope %s's berths does not read (must be a list of host names)" % scope
        berths = [x.strip() for x in raw]
        if h in {x.lower() for x in berths}:
            ok = True
        else:
            why = "%s has no access to scope %s (not in %s's berths: %s)" % (
                host, scope, scope, ", ".join(berths) or "none")
    elif is_conf:
        ok, why = _conf_berthless_access(scope, host, h, sc, reg, eff_peers, remote_peer, is_agent)
    elif require_known and eff_scoped.get(h) != scope:
        known = _fleet_yard_hosts(reg, eff_peers, eff_scoped, open_scope=scope if confidential is False else None)
        if h in known:
            ok = True
        else:
            why = "%s is not a known fleet host here (%s)" % (host, ", ".join(sorted(known)) or "none listed")
    else:
        ok = True
    if not ok:
        return False, why
    if key:
        kwhy = _key_yard_refusal(scope, host, key, reg, scopes, me_l, snap, remote_peer=remote_peer)
        if kwhy:
            return False, kwhy
    return True, None


def allowed_yard_hosts(me=None, path=None):
    """(hosts, torn): the lower-cased hosts some scope's `yard` names that have access to that scope
    (scope_yard_allowed, the one yard rule), and whether that could not be told. torn is True, and
    hosts empty, when the registry is unreadable or unreadable local node config prevents judging ME
    itself. Remote peer yards use remote_peer=True so a peer yard is never dropped or marked torn
    solely because this host lacks its local nodes/ folder or ssh alias or has an unreadable entry
    under `wharf-runs/nodes/*`. Never raises."""
    reg, torn = read_registry(path)
    if torn:
        return set(), True
    if not reg:
        return set(), False
    me_name = me or host_name()
    me_l = str(me_name).lower()
    snap = _nodes_snapshot(reg, me=me_name)
    _peers, nwhy, _held, _shared, _scoped, _held_peers, errs = snap
    node_why = errs.get("node")
    out = set()
    for name, sc in (reg.get("scopes") or {}).items():
        if not isinstance(sc, dict):
            continue
        yard = sc.get("yard")
        if not (isinstance(yard, str) and yard.strip()):
            continue
        y_l = yard.strip().lower()
        is_agent = y_l.endswith("-" + NODE_ROLE)
        if y_l == me_l and (node_why or (is_agent and nwhy)):
            return set(), True
        if scope_yard_allowed(name, yard, reg=reg, me=me_name, nodes=snap, remote_peer=(y_l != me_l))[0]:
            out.add(y_l)
    return out, False


def yard_drives(scope, yard, reg, me=None):
    """Does YARD, SCOPE's by registry snapshot REG, pass the one yard rule as allowed_yard_hosts judges it (a peer by
    the registry alone)? For a reader that leaves work to that host's tick."""
    me_name = me or host_name()
    peer = str(yard).strip().lower() != str(me_name).lower()
    return scope_yard_allowed(scope, yard, reg=reg, me=me_name, remote_peer=peer)[0]


def open_berths(reg=None, path=None, me=None):
    """(hosts, why): sorted lower-cased known fleet hosts that scope_yard_allowed(scope, host, reg=...,
    require_known=True, nodes=snap) admits for at least one non-confidential scope, using one registry
    read and one node snapshot. Fails closed (empty list + why) on a torn registry, a missing
    registry beside an overlay or a `repos` pattern this Python refuses. Where a node folder or this
    host's node config does not read, WHY says so beside the hosts that can still be told: a host left
    out of such a list is unknown, not refused. Never raises."""
    if reg is None:
        reg, torn = read_registry(path)
        p = Path(path) if path else (repos_json() or (CONFIG / "wharf" / "repos.json"))
        if torn:
            return [], "the registry %s does not read: no open berths can be told" % p
        if reg is None:
            if overlay_installed(dangling_too=True):
                return [], "the registry %s is missing beside an overlay: no open berths can be told" % p
            return [], None
    elif (not isinstance(reg, dict) or not isinstance(reg.get("repos") or {}, dict)
          or not isinstance(reg.get("scopes") or {}, dict) or registry_malformed(reg)):
        return [], "the registry does not read: no open berths can be told"
    scopes = reg.get("scopes") if isinstance(reg.get("scopes"), dict) else {}
    open_scopes = [n for n, sc in scopes.items() if isinstance(sc, dict) and not _fenced_flag(sc)]
    if not open_scopes:
        return [], None
    me_name = me or host_name()
    try:   # Python 3.9's fnmatch raises on a reversed range in a scope's `repos` glob
        snap = _nodes_snapshot(reg, me=me_name)
        peers, nwhy, _held, _shared, scoped, _held_peers, errs = snap
        eff_scoped = scoped if not nwhy else (errs.get("local_scoped") or {})
        eff_peers = peers if not nwhy else (errs.get("local_peers") or {})
        candidates = set(_fleet_yard_hosts(reg, eff_peers, eff_scoped))
        candidates.update(h for h, owner in eff_scoped.items() if owner in open_scopes)
        admitted = [h for h in sorted(candidates)
                    if any(scope_yard_allowed(sc, h, reg=reg, me=me_name, require_known=True, nodes=snap)[0]
                           for sc in open_scopes)]
    except re.error as exc:
        return [], "a scope's repos pattern does not read (%s): no open berths can be told" % exc
    return admitted, ("the nodes here cannot all be told: %s" % nwhy) if nwhy else None


def refused_yards(me=None, path=None):
    """[(scope, why)]: the scopes whose `yard` names ME that the one yard rule refuses here, so ME's tick drives none
    of their ships. For the tick to say so: allowed_yard_hosts leaves such a yard out without a word. [] when the
    registry does not read (allowed_yard_hosts' torn). Never raises."""
    reg, torn = read_registry(path)
    if torn or not reg:
        return []
    me_name = me or host_name()
    me_l = str(me_name).lower()
    snap, out = None, []
    for name, sc in (reg.get("scopes") or {}).items():
        yard = sc.get("yard") if isinstance(sc, dict) else None
        if not isinstance(yard, str) or yard.strip().lower() != me_l:
            continue
        snap = snap if snap is not None else _nodes_snapshot(reg, me=me_name)
        ok, why = scope_yard_allowed(name, yard, reg=reg, me=me_name, nodes=snap)
        if not ok:
            out.append((name, why))
    return out


def shared_yard(name, sc, peers, shared):
    """Is confidential scope NAME's (SC) yard a shared node this host tells, its berths naming it:
    its yard not its own node's peer (`<name>-agent`), in SC's berths, and among SHARED (nodes_here's
    SHARED, a node of no scope's that this host reaches). For plumb's readers that fence every confidential
    `-agent` yard as that scope's own node: a shared node is no scope's private node, and fencing it would
    drop its open fleet rows. Positive evidence only: a yard this host cannot tell as shared (no scope-less
    folder, no guest alias, a dedicated node folder with or without ssh, another scope's node) is False."""
    if not isinstance(sc, dict) or sc.get("confidential") is not True or not isinstance(name, str):
        return False
    yard = sc.get("yard")
    if not isinstance(yard, str) or not yard.strip():
        return False
    yard = yard.strip().lower()
    b = sc.get("berths")
    berths = {x.strip().lower() for x in b if isinstance(x, str) and x.strip()} if isinstance(b, list) else set()
    return (yard != ("%s-%s" % (name, NODE_ROLE)).lower()
            and yard in berths
            and yard in (shared or set())
            and (peers or {}).get(yard) is None)


def scope_sessions(scope):
    """What a confidential scope's sessions send to spacesheep: "all" (a valid publish=all block), "status"
    (no block, or a valid pages or status block: tier-0 state, never a transcript; the owner, 2026-11-23:
    "spacesheep is secure enough that we can actually share the real value for these fields") or "none" (an
    invalid block: the policy does not read, so nothing leaves). keel's sheep_gate applies it."""
    if scope_sheep_problem(scope):
        return "none"
    publish = (scope.get("sheep") or {}).get("publish") if isinstance(scope, dict) else None
    return "all" if publish == "all" else "status"


def _sessions_open(scope, sessions):
    """True when a session reader at level SESSIONS passes SCOPE's repos: False (pages, the board) passes
    none; True (the sessions road: control folders, Talk, the gate's closed verdict) the "all" scopes;
    "dark" (the gate's full-drop verdict, forget-private, audit) the "status" ones too. A core before
    "dark" reads it as True, so an older core fences a status scope whole: the safe side."""
    if not sessions:
        return False
    kind = scope_sessions(scope)
    return kind == "all" or (sessions == "dark" and kind == "status")


def confidential_entries(path=None, *, sessions=False, reg=None):
    """The closed scopes' literal entries and globs, including entries for unregistered repos.
    SESSIONS omits the scopes a reader at that level passes (_sessions_open); REG is one read_registry snapshot."""
    if reg is None:
        repos, scopes = scope_registry(path)
        reg = {"repos": repos, "scopes": scopes}
    return [entry for s in confidential_scopes(reg=reg).values()
            if not _sessions_open(s, sessions)
            for entry in s.get("repos") or [] if isinstance(entry, str) and entry]


def confidential_roots(path=None, *, sessions=False, reg=None):
    """[Path] — the checkout of every repo in a confidential scope, under PROJECTS. A worktree sits
    inside its checkout, so a prefix test covers it; no git call, for hooks. SESSIONS omits the scopes
    a reader at that level passes (_sessions_open). A repo another closed scope takes stays fenced. REG lets
    a gate judge the policy and roots from one read_registry snapshot; pages keep the default."""
    if reg is None:
        repos, scopes = scope_registry(path)
        reg = {"repos": repos, "scopes": scopes}
    repos = reg.get("repos") or {}
    entries = confidential_entries(sessions=sessions, reg=reg)
    return [PROJECTS / k for k in repos if any(entry_takes(entry, k) for entry in entries)]


def login_dirs(home=None):
    """[Path] — every Claude config dir here: the home folder's .claude and each accounts.json row's dir that
    exists (an Orca one read back, account_home); lighthouse's registry, ACCOUNTS_FILE in tests."""
    home = home or Path.home()
    out = [home / ".claude"]
    try:
        f = Path(os.environ.get("ACCOUNTS_FILE") or CONFIG / "lighthouse" / "accounts.json")
        rows = json.loads(f.read_text(encoding="utf-8")).get("accounts") or []
    except (OSError, ValueError, AttributeError):
        rows = []
    for a in account_rows(rows, home):
        if a.get("provider", "claude") == "claude":
            d = account_home(a, home)
            if d and d not in out:
                out.append(d)
    return [d for d in out if d.is_dir()]


def project_slug(path):
    """Claude Code's folder name under <config>/projects for a start directory."""
    return re.sub(r"[^A-Za-z0-9]", "-", str(path))


def worktree_records(top: "str | os.PathLike") -> "list[str]":
    """What `git worktree list` names for TOP (the main checkout, then each linked one by path), read from git's own
    records and never by running git: for a fence, a git that gives no answer is not "no worktrees". [] outside a repo.
    Never raises. lighthouse's secrets_policy holds the guard's copy, as the guard imports no core (its hooks.sh
    proves the two and git agree)."""
    def read(*at):
        try:
            with open(os.path.join(*at), "rb") as f:
                return os.fsdecode(f.read().split(b"\0")[0].rstrip(b"\r\n"))   # as git: a path may end in a space
        except OSError:
            return ""
    top = os.path.realpath(top)
    for d in (top, *map(str, Path(top).parents)) if os.path.isdir(top) else ():   # as git climbs: TOP may be a repo's folder
        git = os.path.join(d, ".git")
        try:
            kind = os.stat(git).st_mode
        except (FileNotFoundError, NotADirectoryError):
            kind, git = 0, d   # maybe a bare repo
        except OSError:
            return []
        if stat.S_ISREG(kind):   # a linked worktree's or a submodule's: it names the folder
            named = read(git)
            git = os.path.join(d, named[len("gitdir: "):]) if named.startswith("gitdir: ") else git
        git = os.path.realpath(os.path.join(git, read(git, "commondir")))
        if all(os.path.lexists(os.path.join(git, n)) for n in ("HEAD", "objects", "refs")):
            break
        if kind and not stat.S_ISDIR(kind):   # git stops at a file that names no repo; a folder that is none it climbs past
            return []
    else:
        return []
    try:
        records = [os.path.join(git, "worktrees", n) for n in os.listdir(os.path.join(git, "worktrees"))]
    except OSError:   # no linked worktree
        records = []
    named = [(r, read(r, "gitdir")) for r in records]   # empty: half made, and git skips it too
    linked = sorted(os.path.normpath(os.path.join(r, at)) for r, at in named if at)   # may be relative to its record
    return [t[:-len("/.git")] if t.endswith("/.git") else t for t in [git] + linked]


def scope_paths(name, path=None, home=None, reg=None, worktrees=None):
    """[Path] — what a scope's sessions leave on this Mac, the paths the fence keeps out: per repo
    of the scope (its anchor, the knowledge repo, first) its checkout and every `git worktree list`
    entry, PROJECTS/transcripts/<repo>/, and each login dir's projects/<slug>/ for each of those
    checkouts — the transcripts and the memory both (week-digest reads the .jsonl files there). A
    worktree already removed left a folder whose slug starts with its checkout's slug and a `-`:
    a reader matches that prefix, as sheep_gate's transcript test does. A copy outside a
    registered repo is not found. [] for a scope the registry lacks. REG: one read_registry() parse, so a
    caller judging several scopes reads one file (the "a fence walks every scope" trap; S6's scope_resolver).
    WORKTREES optionally supplies (top -> checkouts including top), so a caller can share its
    per-call tree cache with another path reader. Otherwise Git is asked here, and where it gives no answer
    its records are read (worktree_records), so a slow git takes no worktree out of the fence. Never raises,
    bar what WORKTREES raises (a caller's budget among them)."""
    repos, scopes = scope_registry(path) if reg is None else (reg.get("repos") or {}, reg.get("scopes") or {})
    if name not in scopes:
        return []
    logins = login_dirs(home)
    out, seen = [], set()

    def add(p):   # git names a tree by its real path: one entry per folder, the first form kept
        r = os.path.realpath(p)
        if r not in seen:
            seen.add(r)
            out.append(p)
    for key in scope_members(scopes[name], repos):
        if key.startswith("/"):
            # a member named by its absolute path, as `repos` entries may be (entry_takes): its checkout as given,
            # when it is there, with its worktrees — without them a sibling worktree of such a repo read as split
            # from its checkout, and S6's gate refused the scope's own run (S6's fifth round, main's vendor fence)
            top = Path(key)
            if not top.is_dir():
                continue
        elif key not in repos:
            continue
        else:
            top = PROJECTS / key
        if worktrees is not None:
            trees = worktrees(top)
        else:
            trees, listed = [top], None
            try:
                # surrogateescape: a tree's path need not be UTF-8, and os.fsencode gives its bytes back
                r = subprocess.run(["git", "-C", str(top), "worktree", "list", "--porcelain"], capture_output=True,
                                   text=True, errors="surrogateescape", timeout=10, env=_git_clean_env())
                if r.returncode == 0:   # split("\n"): splitlines() also cuts a path at a U+2028
                    listed = [l[len("worktree "):] for l in r.stdout.split("\n") if l.startswith("worktree ")]
            except (OSError, subprocess.SubprocessError):
                pass
            trees += map(Path, worktree_records(top) if listed is None else listed)   # git out of time, or refused
        real = [os.path.realpath(t) for t in trees]   # once each: pairwise, a Mac's 527 worktrees took 34 s
        trees = [t for n, t in enumerate(trees) if real[n] not in real[:n]]
        for t in trees:
            add(t)
        add(PROJECTS / "transcripts" / key.rsplit("/", 1)[-1])
        for d in logins:
            for t in trees:
                add(d / "projects" / project_slug(t))
    return out


def scope_match(name, path=None, home=None, reg=None):
    """A test path -> bool: is it one of scope `name`'s (scope_paths)? Under one of its folders by
    the path as given or its real path, or any path part that is one of its slugs or starts with one
    and a `-`, whatever folder holds it — a login dir scope_paths did not list, a worktree already
    removed, a session's scratch folder (`<tmp>/claude-<uid>/<slug>/<session>/…`, whose parent is no
    `projects/`: 11 of a scope's rows were quoted for it, trim-cross-host D2,
    2026-10-28). The prefix over-reaches (a repo `<name>-x` beside `<name>`): for a fence that is the
    safe side. Never raises."""
    ps = scope_paths(name, path, home, reg)
    roots = {os.path.normpath(str(p)) for p in ps} | {os.path.realpath(p) for p in ps}
    slugs = {project_slug(r) for r in roots}

    def match(p):
        try:
            s = os.path.normpath(os.path.expanduser(str(p)))
            if any(c == r or c.startswith(r + os.sep) for c in {s, os.path.realpath(s)} for r in roots):
                return True
            return any(c == g or c.startswith(g + "-") for c in Path(s).parts for g in slugs)
        except (OSError, ValueError, TypeError):
            return False
    return match


def gather_fence(scope=None, path=None, home=None, reg=None):
    """What a Gather reader (week-digest, interruptions, knowledge-numbers, `repos --branches`) may do
    with an item, judged by the paths it came from (knowledge-layers S4: "nothing reads down into a
    confidential node; only generalised knowledge flows upstream"). Returns fence(*paths) ->
    "quote" (print it), "fenced" (a confidential scope's: name the repo and branch in full,
    never quote contents; names-open S19) or "outside"
    (not the scope asked for: leave it out). Without `scope` an item any path of which is a
    confidential scope's is fenced, the rest quoted. With `scope` an item of that scope is quoted —
    unless a path is also another confidential scope's (fenced) — and the rest is outside. An item
    with no path is fenced, or outside under `scope`: unknown is never quoted (quoted only where no
    scope is confidential). An unreadable
    registry fences everything (a fence fails closed, regatta AGENTS.md's Traps). ValueError: a
    scope the registry lacks, or any scope asked of a registry that cannot be read. REG: one
    read_registry() parse the caller judged already; the fence is then built from it alone, never
    from reads of its own, so a tear between them cannot leave a confidential scope without a
    matcher (trim-node-usage's landing: the export judged the tear on one read and fenced on others)."""
    if reg is None and registry_unreadable(path):
        if scope:
            raise ValueError("the registry %s cannot be read, so no scope can be" % (path or repos_json()))
        return lambda *paths: "fenced"
    if scope and scope not in (scope_registry(path)[1] if reg is None else (reg.get("scopes") or {})):
        raise ValueError("no scope %r in the registry" % scope)
    others = [scope_match(n, path, home, reg) for n in confidential_scopes(path, reg) if n != scope]
    own = scope_match(scope, path, home, reg) if scope else None

    def fence(*paths):
        ps = [p for p in paths if p]
        if not ps:  # unknown is never quoted — unless no scope is confidential at all
            return "outside" if scope else "fenced" if others else "quote"
        if any(m(p) for m in others for p in ps):
            return "fenced"
        if own and not any(own(p) for p in ps):
            return "outside"
        return "quote"
    return fence


# ---- the transcript mirror (transcript-mirror, embark 2026-11-02 D6) ----------------------------
# wharf's `tend --mirror` pulls each host `wharf/transcript-mirror` names into MIRROR_DIR/<host>/: that host's
# projects/transcripts/<repo>/*.jsonl and .claude*/projects/<slug>/*.jsonl, laid out as they are under its home;
# aurora's week-digest reads the folder as a second source, labelled by host; crew-report and `evolve conformance`
# read it through mirror_transcripts. A confidential scope's folders are
# never copied (mirror_filters) and never quoted if one is there anyway (mirror_fence): one rule, judged on a
# folder's name alone, since the other host's home is not this one's and scope_match's slugs are this host's. The
# rule assumes the other host keeps its checkouts in a folder named `projects`, as the approved text's archive
# folder does: a live folder whose name holds no `-projects-` is neither copied nor quoted. A checkout nested
# deeper there (`…-projects-fleet-<repo>`) is matched by its key's slug only, so that layout is not fenced.
MIRROR_DIR = CONFIG / "wharf" / "transcripts"
MIRROR_LIVE_AT = "-projects-"   # what a live folder's name must hold to be copied and read: <home slug>-projects-<key>


def _mirror_class(body, slug):
    """A `[…]` class's BODY for _mirror_glob, never narrower than fnmatch reads it (the fence's safe side): each
    ASCII letter in both cases, a range's own `-` kept. Only a leading `!` negates (fnmatch's rule; rsync's wildmatch
    also reads `^` so: a class led by either is `*`, as case-doubling its letters or moving the `^` would narrow it,
    a range from `^` included, and the one character it takes may be one the other host spells in two). A class
    holding a non-ASCII member is `*`: the other host may spell that member in more than one character (NFD, or a
    slug's surrogate pair). A range spanning a letter is `?`: doubling its ends alone misses the other case's middle. Under SLUG so is a class holding a member,
    or a range spanning a character, that is no letter or digit: the slug writes it `-`, which the class as written
    would not take."""
    if any(not c.isascii() for c in body) or body[:1] in ("!", "^"):
        return "*"
    rest = body
    for n, c in enumerate(rest):   # a range over letters, case-doubled at its ends alone, would miss the other case
        if c == "-" and 0 < n < len(rest) - 1 and any(chr(o).isascii() and chr(o).isalpha()
                                                      for o in range(ord(rest[n - 1]), ord(rest[n + 1]) + 1)):
            return "?"
    if slug:
        for n, c in enumerate(rest):
            if c == "-" and 0 < n < len(rest) - 1:
                lo, hi = rest[n - 1], rest[n + 1]
                if any(not (chr(o).isascii() and chr(o).isalnum()) for o in range(ord(lo), ord(hi) + 1)):
                    return "?"
            elif not (c.isascii() and c.isalnum()):
                return "?"
    out = []
    for c in rest:
        out.append(c.lower() + c.upper() if c.isascii() and c.isalpha() else c)
    return "[" + "".join(out) + "]"


def _mirror_glob(text, slug):
    """TEXT, a repo entry of a scope (or its last part), as a glob over one folder name: each ASCII letter both
    cases (a Mac's disk ignores case, and so may the spelling a session was started from), the entry's own `*` and
    `?` both `*`, a closed `[…]` kept as a glob (_mirror_class), a `\\` read as `?` (the wider side). SLUG: every other
    character that is no letter or digit as Claude Code's slug writes it, `-`, an unclosed `[` included; else as it
    is (a checkout folder's own name). A non-ASCII character is `*` either way, the wider side."""
    out, i = [], 0
    while i < len(text):
        c = text[i]
        if c == "[":
            j = i + 1   # the class closes where fnmatch closes it: a `]` right after `[` or `[!` is a member
            if text[j:j + 1] == "!":
                j += 1
            if text[j:j + 1] == "]":
                j += 1
            j = text.find("]", j)
            if j != -1:
                out.append(_mirror_class(text[i + 1:j], slug))
                i = j + 1
                continue
        if c in "*?":
            out.append("*")   # `?` too: the one character it takes may be one the other host spells in two (NFD)
        elif c == "\\":
            out.append("?")
        elif c == "[":
            out.append("-" if slug else "[[]")   # an unclosed `[`, a literal: the slug writes it `-`
        elif c.isascii() and c.isalpha():
            out.append("[%s%s]" % (c.lower(), c.upper()))
        elif c.isascii() and c.isdigit():
            out.append(c)
        elif not c.isascii():
            out.append("*")   # NFC or NFD, one slug `-` or two (UTF-16): any spelling the other host has
        else:
            out.append("-" if slug else c)
        i += 1
    return "".join(out)


def mirror_patterns(name, reg):
    """(archive, live): globs over a mirrored host's folder names that are scope NAME's, by REG (read_registry's
    dict). ARCHIVE over projects/transcripts/<folder>: each entry's last part, as scope_paths names an archive
    folder (a last part holding a wildcard, which may take a `/`: any name ending in its literal tail). LIVE over .claude*/projects/<folder>: an entry's slug after `-projects-`, alone or followed by `-`
    (a worktree, or a repo `<name>-x`, which over-reaches: for a fence that is the safe side, as scope_match's
    prefix is); an absolute entry's whole slug, alone or followed by `-`. Each entry as it is written, a glob
    included, so a glob over a key only the other host clones still matches; and beside it each registry key the
    entry takes (entry_takes, the core's one rule): a glob's nested key keeps its own archive folder (`clients*`
    takes `clients/acme`, archived as `acme`), and an absolute entry under the projects folder is its key on every
    host, whatever that host's home. [] for a scope REG lacks."""
    sc = ((reg or {}).get("scopes") or {}).get(name)
    ms = sc.get("repos") if isinstance(sc, dict) else None
    keys = [k for k in ((reg or {}).get("repos") or {}) if isinstance(k, str) and k]
    archive, live = [], []

    def add(entry, literal):
        e = _glob_escape(entry) if literal else entry
        s = _mirror_glob(e, True)
        last = e.rsplit("/", 1)[-1]
        w = max(last.rfind("*"), last.rfind("?"), last.rfind("]") if "[" in last else -1)
        # a wildcard in the last part may take a `/` (fnmatch's), so the archive folder, a key's last part, is any
        # name ending in the literal tail after the last wildcard (`clients*` takes clients/newco, archived `newco`)
        a = "*" + _mirror_glob(last[w + 1:], False) if w >= 0 else _mirror_glob(last, False)
        # a session started inside the repo's archive folder (<projects>/transcripts/<last part>), which
        # scope_paths fences on this host too, for an absolute entry as for a relative one
        t = MIRROR_LIVE_AT + "transcripts-" + _mirror_glob(e.rsplit("/", 1)[-1], True)
        if entry.startswith("/"):
            new = [s, s + "-*", "*" + t, "*" + t + "-*"]
        else:
            new = ["*" + MIRROR_LIVE_AT + s, "*" + MIRROR_LIVE_AT + s + "-*", "*" + t, "*" + t + "-*"]
        live.extend(p for p in new if p not in live)
        if a not in archive:
            archive.append(a)
    for m in ms if isinstance(ms, list) else []:
        if not isinstance(m, str) or not m.strip("/ "):
            continue
        m = m.strip().rstrip("/")
        add(m, False)
        for k in keys:   # every key the entry takes, itself included, as a literal: never re-read as a glob
            if entry_takes(m, k):
                add(k.rstrip("/"), True)
        if m.startswith("/"):
            # an absolute entry under the projects folder, a glob included, is a relative one on every host
            for base in {str(PROJECTS), str(PROJECTS.resolve())}:
                if m.startswith(base.rstrip("/") + "/") and m[len(base.rstrip("/")) + 1:]:
                    add(m[len(base.rstrip("/")) + 1:], False)
            if not is_glob(m):
                k = repo_key(m)
                if k and not k.startswith("/"):
                    add(k, True)
    return archive, live


def _glob_escape(text):
    """TEXT with fnmatch's and rsync's wildcard characters made literal (`[*]`), for a key read as a name."""
    return "".join("[%s]" % c if c in "*?[" else c for c in text)


def mirror_filters(reg):
    """rsync's filter arguments for one host's pull, relative to its home: every confidential scope's folders
    excluded first (rsync takes the first rule that matches), then only what week-digest reads —
    projects/transcripts/<repo>/*.jsonl and .claude*/projects/<…-projects-…>/*.jsonl — and nothing else. REG:
    read_registry's dict, its tear judged by the caller (a torn registry mirrors nothing)."""
    ex = []
    for n in confidential_scopes(reg=reg or {}):
        archive, live = mirror_patterns(n, reg)
        ex += ["--exclude=/projects/transcripts/%s/" % p for p in archive]
        ex += ["--exclude=/.claude*/projects/%s/" % p for p in live]
    return ex + ["--include=/projects/", "--include=/projects/transcripts/", "--include=/projects/transcripts/*/",
                 "--include=/projects/transcripts/*/*.jsonl", "--include=/.claude*/", "--include=/.claude*/projects/",
                 "--include=/.claude*/projects/*%s*/" % MIRROR_LIVE_AT,
                 "--include=/.claude*/projects/*%s*/*.jsonl" % MIRROR_LIVE_AT, "--exclude=*"]


def mirror_fence(scope=None, path=None, reg=None):
    """gather_fence's verdicts for a file of the mirror, judged by REL, its path under its host's folder
    (MIRROR_DIR/<host>/): fence(rel) -> "quote", "fenced" or "outside", the same rules — without `scope` a
    confidential scope's folder is fenced, the rest quoted; with `scope` that scope's is quoted unless another
    confidential scope's rule also takes it, the rest outside — or "unknown" for a path that is no
    <archive>/<repo>/<file> or <login>/projects/<…-projects-…>/<file>: never quoted, and no scope's to count
    (the pull never copies one; tend's prune removes one). Anything but "quote" is never read. Every
    confidential scope is walked; an unreadable registry fences everything (`scope` asked of it: ValueError, as a
    scope the registry lacks). REG: a read_registry() dict already judged untorn, so a caller that filtered the
    copy and judges it reads one registry."""
    if reg is None:
        reg, torn = read_registry(path)
        if torn:
            if scope:
                raise ValueError("the registry %s cannot be read, so no scope can be" % (path or repos_json()))
            return lambda rel: "fenced"
        reg = reg or {}
    if scope and scope not in (reg.get("scopes") or {}):
        raise ValueError("no scope %r in the registry" % scope)
    others = [n for n in confidential_scopes(reg=reg) if n != scope]
    pats = {n: mirror_patterns(n, reg) for n in others + ([scope] if scope else [])}

    def folder(rel):
        parts = Path(rel).parts
        if len(parts) == 4 and parts[:2] == ("projects", "transcripts"):
            return 0, parts[2]
        if len(parts) == 4 and parts[0].startswith(".claude") and parts[1] == "projects" and MIRROR_LIVE_AT in parts[2]:
            return 1, parts[2]
        return None, None

    def fence(rel):
        try:
            kind, name = folder(rel)
        except (TypeError, ValueError):
            kind = None
        if kind is None:
            return "unknown"
        taken = lambda n: any(fnmatch.fnmatchcase(name, p) for p in pats[n][kind])
        if any(taken(n) for n in others):
            return "fenced"
        if scope and not taken(scope):
            return "outside"
        return "quote"
    return fence


def _mirror_roots():
    """[(host, root)]: every mirrored host's login dirs' projects/, then every one's archive (whose folder may not tell
    two repos apart, so a reader that keeps the first copy of a call keeps a live one), hosts sorted in each. A link at any
    layer (MIRROR_DIR, the host's folder, projects/, transcripts/, .claude*/, its projects/) is never read through
    (a synced drive folder would hydrate); a host the hourly pull is rewriting gives what still lists."""
    out, archives = [], []
    try:
        hosts = [] if MIRROR_DIR.is_symlink() or not MIRROR_DIR.is_dir() else sorted(MIRROR_DIR.iterdir())
    except OSError:
        return out
    for h in hosts:
        try:
            if h.is_symlink() or not h.is_dir():
                continue
            for to, layers in ((out, [(d, d / "projects") for d in sorted(h.glob(".claude*"))]),
                               (archives, [(h / "projects", h / "projects" / "transcripts")])):
                to += [(h.name, root) for above, root in layers
                       if not above.is_symlink() and not root.is_symlink() and root.is_dir()]
        except OSError:
            continue
    return out + archives


# a live folder of a home's own projects/ (/Users/<x>, /home/<x>, /root): a scratch folder's or a login dir's name
# holds a checkout's whole slug too, after its own path, and its session is no repo's. A folder deeper in a home reads
# as its own projects/ does: `-Users-zed-scratch-projects-x` is the user zed-scratch's or zed's scratch/, by name alike
_MIRROR_HOME = re.compile(r"-(?:(?:Users|home)-[^-]+(?:-[^-]+)*?|root)" + re.escape(MIRROR_LIVE_AT) + r"(.+)")


def _mirror_repo_names(reg):
    """(archive, live, keys): {folder name: registry key} for a mirrored host's folders, by REG: an archive folder is a
    key's last part ("" where two keys share it: neither's), a live one the key's slug after `-projects-`, whichever of
    _MIRROR_HOME's homes stands before it; and every key."""
    archive, live, twice, keys = {}, {}, set(), set()
    for k in ((reg or {}).get("repos") or {}):
        rel = repo_key(k) if isinstance(k, str) else None
        if not rel or rel.startswith("/"):
            continue
        last = rel.rstrip("/").rsplit("/", 1)[-1]
        if archive.setdefault(last, rel) != rel:
            twice.add(last)
        live.setdefault(project_slug(rel.rstrip("/")), rel)
        keys.add(rel.rstrip("/"))
    return {n: "" if n in twice else k for n, k in archive.items()}, live, keys


def mirror_cwd_fence(reg):
    """cwd -> True when a mirrored transcript's CWD, as its host spells it, is a confidential scope's by REG: the live
    folder a session there has is judged (mirror_patterns), in whatever `projects` folder the checkout stood (an absolute entry
    outside this host's projects folder: at that path alone). None, a cwd that could not be read, is one while a confidential scope lists a repo."""
    closed = [p for n in confidential_scopes(reg=reg or {}) for p in mirror_patterns(n, reg)[1]]
    return lambda cwd: bool(closed) and (cwd is None or any(fnmatch.fnmatchcase(project_slug(cwd), p) for p in closed))


def _archive_repo(path, named, keys):
    """(repo, cwd) of an archived transcript, whose folder is named after its checkout's last part wherever that stood:
    its first cwd, and by it, in a home's projects/, the path down to the folder's name (a checkout inside another repo is
    its own; of two such paths the one in KEYS), else the nearest of KEYS at or above it, else that path; "" for a cwd
    outside a home's projects/. NAMED, the folder name's repo, where the file tells none: its cwd "" where it has none (so
    no prompt and no call either), None where the file, or a line with a cwd before the first that reads, could not be read."""
    torn = ""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:   # to its first cwd, wherever that stands: a file whose cwd was not seen would go by a name that hides its scope
                try:
                    cwd = json.loads(line).get("cwd") if '"cwd"' in line else None
                except (ValueError, AttributeError, RecursionError):
                    torn = None
                    continue
                if not isinstance(cwd, str) or not cwd:
                    continue
                if torn is None:   # it began in a folder that cannot be told: a later one may be another repo's
                    return named, None
                m = re.match(r"/(?:(?:Users|home)/[^/]+|root)/projects/(.+)", cwd)
                parts = m.group(1).strip("/").split("/") if m else [""]
                parts = parts[:parts.index(".claude")] if ".claude" in parts else parts   # a worktree is its checkout's
                ups = ["/".join(parts[:n]) for n in range(len(parts), 0, -1)]
                own = [u for u in ups if u.rsplit("/", 1)[-1] == path.parent.name]
                return next(iter([u for u in own if u in keys] + own + [u for u in ups if u in keys] + ups), ""), cwd
    except OSError:
        torn = None
    return named, torn


def mirror_transcripts(since=0.0, reg=None):
    """(files, fenced, hosts): the transcript mirror for a reader of whole transcripts (plumb's crew-report, aurora's
    `evolve conformance`). FILES: [(path, host, repo)] of each transcript last written at or after SINCE (epoch
    seconds) that mirror_fence quotes; REPO is the registry key its folder names, matched on the folder's name after
    `-projects-` for a home /Users/<anyone>, /home/<anyone> or /root (`-Users-<anyone>-projects-<repo>`, a worktree's
    as its checkout's), else that name itself, and "" for a folder of no such home's projects/ (a scratch folder's, or
    a home kept anywhere else: its slug cannot be told from a scratch path's). An archived file's repo is its first
    cwd's (_archive_repo: opened once the fence quoted its folder, then judged again by that cwd, mirror_cwd_fence, and by each folder named on it), its folder's name where it has none ("" for one two keys share). A live folder of a checkout in another `projects` folder deeper in a home reads as that repo (_MIRROR_HOME). FENCED: how many a confidential
    scope's rule took, an archived file whose cwd could not be read among them: counted, their paths never handed out, as a reader has no use for them. HOSTS:
    each host with a folder of transcripts here, read or not. No `scope`: a confidential scope's mirror is never
    read, its own pass included. An unreadable registry, or none beside an overlay, fences every file. REG: a read_registry() dict already
    judged untorn. Never raises."""
    if reg is None:
        reg, torn = read_registry()
        fence = (lambda rel: "fenced") if torn or (reg is None and overlay_installed()) else mirror_fence(reg=reg or {})
    else:
        fence = mirror_fence(reg=reg)
    archive, live, keys = _mirror_repo_names(reg)
    shut = mirror_cwd_fence(reg)
    files, fenced, hosts = [], 0, []
    for host, root in _mirror_roots():
        if host not in hosts:
            hosts.append(host)
        try:   # the pull may remove a folder mid-list
            folders = [d for d in sorted(root.iterdir()) if not d.is_symlink() and d.is_dir()]
        except OSError:
            continue
        for d in folders:
            if root.name == "transcripts":
                repo = archive.get(d.name, d.name)
            else:
                home = _MIRROR_HOME.fullmatch(d.name)
                tail = home.group(1).split("--claude-worktrees-", 1)[0] if home else ""
                repo = live.get(tail, tail)
            try:
                found = sorted(d.glob("*.jsonl"))
            except OSError:
                continue
            for f in found:
                try:
                    if f.is_symlink() or f.stat().st_mtime < since:
                        continue
                except OSError:   # the pull removed this one; the rest of the folder still counts
                    continue
                verdict, of = fence(str(f.relative_to(MIRROR_DIR / host))), repo
                if verdict == "quote" and root.name == "transcripts":
                    of, cwd = _archive_repo(f, repo, keys)   # a worktree's or a nested checkout's folder hides its scope
                    # and by each folder named on it, as its other archived sessions are filed: a checkout in no `projects` folder
                    # is told so alone; an open repo's subfolder of that name is fenced too, the safe side
                    names = re.sub(r"^/(?:(?:Users|home)/[^/]+|root)(?=/)", "", cwd or "").split("/.claude/", 1)[0].split("/")
                    if shut(cwd) or any(fence("projects/transcripts/%s/%s" % (n, f.name)) == "fenced" for n in names if n):
                        verdict = "fenced"
                if verdict == "quote":
                    files.append((f, host, of))
                elif verdict == "fenced":
                    fenced += 1
    return files, fenced, sorted(hosts)


def repo_key(repo):
    """REPO as a registry key: a path under PROJECTS made relative to it (a worktree's path is its
    main checkout's key), anything else as given; None for nothing."""
    if not repo:
        return None
    s = str(repo)
    if not s.startswith("/"):
        return s
    # as written first (a checkout linked into the projects folder keeps its key), then both resolved
    given = None
    for p, base in ((Path(os.path.normpath(s)), PROJECTS), (Path(s).resolve(), PROJECTS.resolve())):
        wt = p.parts.index(".claude") if ".claude" in p.parts else None
        if wt is not None and p.parts[wt + 1:wt + 2] == ("worktrees",):
            p = Path(*p.parts[:wt])
            given = given or p
        try:
            return str(p.relative_to(base))
        except ValueError:
            continue
    # outside the projects folder: as given, a worktree as its checkout — a scope that lists a repo by its
    # absolute path holds that repo's worktrees too (S6's fifth round: the launch judged one as split)
    return str(given) if given else s


def scope_of_repo(repo, path=None, reg=None):
    """(name, scope) of the registry's first scope whose `repos` list REPO — a key, or a path under
    PROJECTS — each entry a key or a glob, as `scopes` reads them; (None, {}) when none does or the
    registry does not read; a TypeError on a confidential scope whose `repos` is there but no list in a REG handed in
    (read from the file here, as an open scope's always, it is no member: a fence asks read_registry first). What a scope carries beyond its repos (`mode`, `berths`: skipper-modes
    S1, S6) is data, read here once for every module. REG: a registry read_registry() parsed already."""
    key = repo_key(repo)
    p = path or repos_json()
    try:
        if reg is not None:
            scopes = reg.get("scopes") if key else None
        else:
            scopes = json.loads(Path(p).read_text(encoding="utf-8")).get("scopes") if p and key else None
    except (OSError, ValueError, AttributeError):
        return None, {}
    for name, sc in (scopes or {}).items() if isinstance(scopes, dict) else ():
        ms = sc.get("repos") if isinstance(sc, dict) else None
        if ms is not None and not isinstance(ms, list):
            if reg is not None and isinstance(sc, dict) and sc.get("confidential") is True:
                # a string would iterate as characters and read as no member, which is open: raise, so a fence
                # that relies on the raise (autofinish-run's rotation fence) fails closed. Only with a REG handed in:
                # read from the file here, it is no member, as on main — read_registry calls such a file torn, and
                # a reader that read it so and passed reg=None (crew-report) crashed (the sixth review, second pass)
                raise TypeError("scope %r: `repos` is %s, not a list" % (name, type(ms).__name__))
            # an open scope's odd value is no member, as on main: raising crashed every reader that walks the
            # scopes (berth, usage-report, crew-report, ops) on a scope no fence depends on (the sixth landing review)
            continue
        if any(entry_takes(m, key) for m in ms or []):
            return name, sc
    return None, {}


def rotation_problem(name, sc):
    """What is wrong with scope NAME's `rotation` key, or None: absent, true and false read; anything else is a
    narrowing key that does not read, which fences (scope_rotates) and `regatta check` names (AGENTS.md's Traps)."""
    if not isinstance(sc, dict) or "rotation" not in sc or isinstance(sc["rotation"], bool):
        return None
    return "scope %s's rotation is %r, not true or false" % (name, sc["rotation"])


def scope_rotates(primary, reg):
    """(rotates, why, fields) for a build or a landing of PRIMARY on the coins (the builder rotation, the finisher's):
    one rule, which buildercoin.py's and autofinish-run's rotation_fence both ask. REG is read_registry()'s dict,
    the caller having judged the tear on the same parse (None: no registry, which fences). A repo rotates when
    some scope lists it and every scope that lists it — each walked and judged alone, by scope_of_repo with that
    scope only, so neither the first-listed nor an umbrella hides one — has no `rotation` key or `rotation: true`.
    `rotation: false` fences, and so does a key that is not a bool (rotation_problem). `confidential` alone no
    longer fences (the owner, 2026-11-04: one confidential scope opts out, the others draw). A scope whose
    `repos` is there but no list is a registry this cannot walk: fenced. FIELDS, when it rotates: {"scope": the first confidential scope that lists it, else the first scope, "confidential": bool},
    which each row carries so a reader can tell. Never raises."""
    if not isinstance(reg, dict):
        return False, "no scope registry", {}
    try:
        scopes = reg.get("scopes") or {}
        if not isinstance(scopes, dict):
            raise TypeError("`scopes` is no object")
        for n, sc in scopes.items():
            if isinstance(sc, dict) and sc.get("repos") is not None and not isinstance(sc.get("repos"), list):
                raise TypeError("scope %r: `repos` is no list" % n)
        mine = [(n, sc) for n, sc in scopes.items()
                if isinstance(sc, dict) and scope_of_repo(primary, reg={"scopes": {n: sc}})[0]]
    except Exception as e:  # noqa: BLE001 — a registry it cannot walk is never known open
        return False, "the scope registry does not walk (%s)" % type(e).__name__, {}
    if not mine:
        return False, "%s is in no scope" % os.path.basename(str(primary).rstrip("/")), {}
    for n, sc in mine:
        bad = rotation_problem(n, sc)
        if bad:
            return False, bad, {}
        if sc.get("rotation") is False:
            return False, "scope %s does not rotate (rotation: false)" % n, {}
    conf = [n for n, sc in mine if sc.get("confidential") is True]
    return True, "rotates", {"scope": (conf or [mine[0][0]])[0], "confidential": bool(conf)}


# ---- the unattended marker and the vendor fence (vendor-fence, docs/codex-agy-gaps-2026-10-29.md) ----
# One marker for every CLI's unattended run (the owner on that doc: "let's rename this to vendor-neutral"),
# staged: every launcher sets both names (unattended_env), every reader asks unattended(), which takes
# either, and the checkpoint's shed guard denies dropping either. Stage 2 (the doc's list of the readers
# left) drops the old name once the overlay and both Macs read only this helper.
UNATTENDED_NAMES = ("REGATTA_UNATTENDED", "CLAUDE_UNATTENDED")


def unattended(env=None):
    """The unattended marker's value — REGATTA_UNATTENDED, else the old CLAUDE_UNATTENDED — or None."""
    env = os.environ if env is None else env
    return next((env[n] for n in UNATTENDED_NAMES if env.get(n)), None)


def unattended_label(env=None):
    """`NAME=value` of the marker that is set (what a refusal quotes), or None."""
    env = os.environ if env is None else env
    return next(("%s=%s" % (n, env[n]) for n in UNATTENDED_NAMES if env.get(n)), None)


def unattended_caller(env=None):
    """`NAME=value` of what makes the caller an unattended run, or None: the marker (unattended_label), else
    AUTOFINISH_CALLER_UNATTENDED, which peer-start sets in a peer's job, whose environment holds only what its
    plist names, so an unattended caller on the sending Mac stays one there. A flag that stands for a person's
    yes refuses such a caller (AGENTS.md's trap); council, harness and autofinish-run read this one rule (the
    council's fourth landing review, finding 5: a second unattended() here, merged with no conflict, shadowed
    the marker's and dropped REGATTA_UNATTENDED)."""
    env = os.environ if env is None else env
    return unattended_label(env) or (
        "AUTOFINISH_CALLER_UNATTENDED=%s" % env["AUTOFINISH_CALLER_UNATTENDED"]
        if env.get("AUTOFINISH_CALLER_UNATTENDED") else None)


def unattended_env(value):
    """{name: VALUE} for both of the marker's names: what a launcher puts in its child's environment."""
    return {n: value for n in UNATTENDED_NAMES}


def _checkout_of(path):
    """The main checkout of the git tree at PATH (a worktree's, wherever it lies), or None: repo_key knows a
    worktree only in the folder the workflow makes them in, and a Codex thread's cwd can be any worktree.
    Wider than git_checkout on purpose: any common dir's parent, a bare layout's (`<repo>/.bare`) included,
    for the vendor fence names more forms, the safe side; the spawn gate's target needs a checkout git names
    exactly (the sixth review's first pass: one rule here dropped a bare-layout repo's checkout from the fence)."""
    try:
        r = subprocess.run(["git", "-C", str(path), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                           capture_output=True, text=True, timeout=10, env=_git_clean_env())
    except (OSError, subprocess.TimeoutExpired):
        return None
    return os.path.dirname(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip() else None


def fenced_scopes(repo, reg):
    """[name] of what fences REPO from a vendor its tenant holds no login of: every confidential scope that
    lists it — every scope walked, never scope_of_repo's first (AGENTS.md's fence trap) — and `guarded` when
    the registry's `guarded` list, the config dir's `regatta/guarded` or the transcript archive names it. REPO and, for a git tree, its main checkout are both judged.
    REG: one read_registry() parse."""
    main = _checkout_of(repo) if repo and os.path.isdir(str(repo)) else None
    forms = [repo] + ([main] if main and os.path.realpath(main) != os.path.realpath(str(repo)) else [])
    keys = {k for k in (repo_key(f) for f in forms) if k}
    out = []
    for n, sc in sorted(((reg or {}).get("scopes") or {}).items()):
        if isinstance(sc, dict) and sc.get("confidential") is True and any(
                scope_of_repo(f, reg={"scopes": {n: sc}})[0] for f in forms):
            out.append(n)
    folded = guarded_names(reg)
    if any(k.casefold() in folded or os.path.basename(k).casefold() in folded for k in keys):
        out.append("guarded")
    return out


def fenced_above(path, reg):
    """fenced_scopes of PATH and of every folder above it, up to the projects folder (that one asked too) or the root:
    each name once, the nearest first. entry_takes never takes a key below a literal entry, so a path in a nested repo or
    a plain group folder is held only by an ancestor's name, and two scopes may hold two different ancestors: a council's
    judges need them all, never the first alone (council-papers-walled, 2026-12-28)."""
    out, seen = list(fenced_scopes(path, reg)), set()
    tops = (str(PROJECTS), os.path.realpath(PROJECTS))
    at = os.path.realpath(str(path))
    while not os.path.isdir(at):
        at = os.path.dirname(at)
    # as written and resolved (a checkout linked into a group folder has the group above its link alone), and by the main
    # checkout, whose group folder a linked worktree kept elsewhere does not lie in
    for p in ((os.path.normpath(str(path)), os.path.realpath(str(path)), *(m + "/." for m in worktree_records(at)[:1]))
              if str(path).startswith("/") else ()):
        while p not in tops and p != os.path.dirname(p):
            p = os.path.dirname(p)
            if p not in seen:
                seen.add(p)
                out += [n for n in fenced_scopes(p, reg) if n not in out]
    return out


# ---- the council's wall (council-papers-walled, the owner's pick of 2026-12-28) ----
# A council run that reads a confidential scope (its allowlist: council_key) keeps its brief, papers, logs and state in
# <tmp>/claude-<uid>/<the scope repo's slug>/, a folder lighthouse's secrets_guard already closes to every session outside
# the scope (its _scratch), and takes no caller from outside. One rule for wharf's council, harness's records and
# sextant's principal. The root is /tmp whatever this process's CLAUDE_CODE_TMPDIR says: the guard judges by the reading
# session's, which is unset but in a sandbox. REGATTA_SCRATCH_ROOT names it in tests (the guard has its own), never
# from an unattended caller.

def scratch_root():
    """Claude Code's scratch root of this account, its folder resolved (a Mac's /tmp is a link), its own name not."""
    p = (None if unattended_caller() else os.environ.get("REGATTA_SCRATCH_ROOT")) or os.path.join("/tmp", "claude-%d" % os.getuid())
    return os.path.join(os.path.realpath(os.path.dirname(p)), os.path.basename(p))


def session_scratch(sid):
    """Session SID's own numbered folder in the scratch root (the CLI's layout since 2.1.339; lighthouse's scratch_allow.py
    computes it alike). Its number names no scope, so only SID's own is known to be its session's."""
    return os.path.join(scratch_root(), "s", "%012d" % (int(hashlib.sha256(sid.encode()).hexdigest()[:16], 16) % 10 ** 12))


def scope_scratch(name, reg):
    """[folder] the scratch folder of each repo scope NAME lists that the registry holds: the ones the guard walls for
    a main checkout. A member no `repos` key names (an absolute entry, a glob over an unlisted key) has none there."""
    repos = reg.get("repos") or {}
    return [os.path.join(scratch_root(), project_slug(os.path.realpath(PROJECTS / k)))
            for k in scope_members((reg.get("scopes") or {}).get(name), repos) if k in repos]


def council_wall(names, reg, home=None):
    """The one scratch folder closed to every session outside each of the scopes NAMES, HOME's own where it is one, or
    None: scopes that share no repo share no such folder."""
    each = [scope_scratch(n, reg) for n in names]
    both = [d for d in each[0] if all(d in e for e in each[1:])] if each else []
    own = os.path.join(scratch_root(), project_slug(os.path.realpath(home))) if home else None
    return own if own in both else both[0] if both else None


def walled_scopes(path, reg):
    """[name] the confidential scopes one of whose repos has the scratch folder PATH lies in, as the guard walls them: the
    main checkout's, each linked worktree's wherever it is kept, and one removed from the workflow's own folder. git names a
    worktree by its real path, a session by the folder it started in: one under a linked projects folder has both slugs."""
    rel = os.path.relpath(os.path.realpath(path), os.path.realpath(scratch_root())).split(os.sep)[0]
    repos, out, preal = reg.get("repos") or {}, [], os.path.realpath(PROJECTS)

    def forms(t):
        r = os.path.realpath(t)
        return (t, r) + ((str(PROJECTS) + r[len(preal):],) if r.startswith(preal + os.sep) else ())
    for n in confidential_scopes(reg=reg) if rel != ".." else ():
        for top in (str(PROJECTS / k) for k in scope_members((reg.get("scopes") or {}).get(n), repos) if k in repos):
            own = [project_slug(f) for f in forms(top)]   # a removed worktree's: under the first two alone, as the guard globs
            if rel in own or any(rel.startswith(s + "--claude-worktrees-") for s in own[:2]) or rel in {
                    project_slug(f) for t in worktree_records(top) for f in forms(t)}:
                out.append(n)
                break
    return out


def in_scope(name, path, reg):
    """True when PATH is scope NAME's own: under a path the scope's fence keeps out (scope_paths), or in a checkout it
    lists. It lifts a wall, so it is exact where scope_match over-reaches (an open `<name>-x` beside `<name>`)."""
    r = os.path.realpath(path)
    roots = [os.path.realpath(p) for p in scope_paths(name, reg=reg)]
    return any(r == d or r.startswith(d + os.sep) for d in roots) or name in fenced_scopes(r, reg)


COUNCIL_OUTSIDE = ("this council run holds a confidential scope's text, and this session is not inside that scope: only a "
                   "session started in the scope's own checkout, or a worktree of it, and still there starts, reads, resumes or "
                   "lists one; nothing was written")


def council_caller_why(names, reg):
    """Why this process's caller may not touch a council run that holds the text of the confidential scopes NAMES, or
    None: as the guard, each folder it asks from (its shell's, and its session's own: caller_dirs) is in each scope, its
    scratch folders or this session's own numbered one, and one is in the scope itself. A session whose folders do not read is outside. The words name no
    scope: the caller may not know which it met."""
    sid = os.environ.get("CLAUDE_CODE_SESSION_ID")
    dirs = caller_dirs(os.getcwd(), sid) if names else []
    if names and sid and not (session_dir(sid) or session_start_dirs(sid)):
        return COUNCIL_OUTSIDE + " (this session's own folder does not read)"
    pad = session_scratch(sid) + os.sep if names and sid else None
    dirs = [d for d in dirs if not (pad and (os.path.realpath(d) + os.sep).startswith(pad))]
    for n in names:
        own = [in_scope(n, d, reg) for d in dirs]
        if not any(own) or not all(o or n in walled_scopes(d, reg) for o, d in zip(own, dirs)):
            return COUNCIL_OUTSIDE
    return None


def council_run_why(path, names=()):
    """council_caller_why for a run dir, or a file in one, at PATH: the scopes its place names, and NAMES (what its record
    says it read) while they are confidential. A torn registry refuses only a run that may hold a scope's text."""
    reg, torn = read_registry()
    if torn:
        held = names or os.path.realpath(path).startswith(os.path.realpath(scratch_root()) + os.sep)
        return "the scope registry cannot be read: no council run of a confidential scope is touched until it does" if held else None
    now = confidential_scopes(reg=reg or {})
    return council_caller_why(list(dict.fromkeys(walled_scopes(path, reg or {}) + [n for n in names if n in now])), reg or {})


VENDORS_UNFENCED = ("claude",)   # the providers whose runs this check leaves to their own rules


def file_checkout(path):
    """The checkout a file sits in: the nearest folder above it holding .git (a worktree's own), or None."""
    p = os.path.dirname(os.path.realpath(str(path)))
    while p != os.path.dirname(p):
        if os.path.exists(os.path.join(p, ".git")):
            return p
        p = os.path.dirname(p)
    return None


def vendor_refusal(repo, provider, account=None, timeout=120, login=None, pin_unfenced=False):
    """Why a run of PROVIDER's CLI may not open REPO, or None: the start check every vendor's road asks
    (docs/codex-agy-gaps-2026-10-29.md, D2-A and "Differences that stay" 1). A confidential or guarded repo's
    text goes only to a login its tenant owns. `gate` states it as "every vendor but Anthropic", because the
    tenants hold a Claude seat and no other; stated per login it is one rule, and a tenant that adds its own
    login of another vendor gets that vendor. A Claude run's rule is unchanged: None here, as before.
    bin/account's `pick --provider P --repo R --json --cached` names the login the run would take and says
    whether it `owns` the repo (its scope's login, or a login of the tenant whose repos
    cover it). Fails closed: a torn registry refuses first, then a pick that does not read, names no
    login, or names one the repo's tenant does not own. ACCOUNT: bin/account's path (a suite's stand-in). LOGIN:
    the one login the run may take (a council arm's, from its scope's allowlist: bin/jev's council_scope); a pick
    that names another refuses, even one the tenant owns. With one, every folder above REPO is asked too (fenced_above)
    and pick is asked for REPO's own checkout. The pin holds on every path this fence names (a
    confidential scope's or the guarded list's); PIN_UNFENCED: on this path too where the fence names nothing,
    because the caller's own rule (bin/jev's council_scope: a repo held by its name, a brief by its repo) says an
    allowlisted scope holds it; its tenant must own the login there as well (a wharf from before
    council-papers-walled passes it for every home, an open one too, so the refusal there says to update it). A path
    neither names (a box, a brief in a temp folder) is judged as before."""
    if not provider or provider in VENDORS_UNFENCED:
        return None
    reg, torn = read_registry()
    if torn:
        return "the scope registry does not read: no %s run opens a repo until it does" % provider
    shown = repo
    try:
        fenced = fenced_scopes(repo, reg or {}) if login is None else fenced_above(repo, reg or {})
        if login is not None and (fenced or pin_unfenced) and not os.path.exists(os.path.join(str(repo), ".git")):
            # a file, a folder in a checkout, or one in none: pick judges the checkout that holds it, else the nearest
            # folder (a file is no --repo), so a nested repo is never answered for by the repo or group around it
            real = os.path.realpath(str(repo))
            repo = file_checkout(real) or (real if os.path.isdir(real) else os.path.dirname(real))
    except Exception as e:  # noqa: BLE001 — a registry it cannot walk is never known open
        return "the scope registry does not walk (%s): no %s run opens a repo until it does" % (type(e).__name__, provider)
    if not fenced and not (login is not None and pin_unfenced):
        return None
    scopes_ = (reg or {}).get("scopes") or {}
    where = "%s is %s" % (repo_key(shown), " and ".join("guarded" if n == "guarded" else "in confidential scope " + n
                                                        for n in fenced) or "held by its council allowlist's scope")
    if login is not None and "guarded" in fenced and guarded_scope_named(reg):
        # the mark and a scope of that name read alike: neither is judged for the other (guarded_scope_problem)
        return "%s, and %s; until it has, no council arm on %s reads it" % (
            where, guarded_scope_problem("guarded", scopes_.get("guarded")), login)
    exe = account or os.environ.get("REGATTA_ACCOUNT") or tool("account")
    if not exe:
        return "%s, and bin/account is not here to name a %s login its tenant owns" % (where, provider)
    try:
        r = subprocess.run([str(exe), "pick", "--provider", provider, "--repo", str(repo), "--json", "--cached"],
                           capture_output=True, text=True, timeout=timeout)
        d = json.loads(r.stdout) if r.stdout.strip() else None
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        return "%s, and account pick did not answer (%s)" % (where, type(e).__name__)
    if not isinstance(d, dict) or not d.get("account"):
        skipped = "; ".join("%s: %s" % tuple(x[:2]) for x in (d or {}).get("skipped") or [] if isinstance(x, list) and len(x) >= 2) \
            if isinstance(d, dict) else ""
        return "%s, and no %s login may run it (%s)" % (where, provider, skipped or (r.stderr or "").strip()[:200]
                                                         or "account pick exit %d" % r.returncode)
    if d.get("owns") is not True:   # past the return above: fenced, or held by an allowlisted scope (PIN_UNFENCED)
        return ("%s: its text goes only to a login its tenant owns, and the %s login account pick names, %s, is not "
                "one (a tenant gets %s by adding its own login: account tenant set)%s"
                % (where, provider, d["account"], provider, "" if fenced else
                   "; where no confidential scope holds it, the council asking is older than this core: update the wharf plugin"))
    if login is not None:
        # every confidential scope this fence names, from its own parse (entry_takes walks each, globs over unlisted keys
        # and absolute entries included), must allowlist PROVIDER on LOGIN: a caller's allowlist read from another scope
        # set (bin/jev's basename and listed-key rule) never stands for a scope only this fence sees (the build review)
        # A path fenced only by the guarded list, or not at all (PIN_UNFENCED), has no scope to ask: the pin below holds.
        for n in fenced:
            if n == "guarded":
                continue
            key = council_key(scopes_.get(n))
            named = (key or {}).get(provider)
            if named != login:
                said = ("names %s for %s" % (named, provider) if named else "names no %s arm" % provider) if key \
                    else "is not there or does not read"
                return "%s: scope %s's council allowlist %s, so a %s run on %s does not read it" % (where, n, said, provider, login)
        if d["account"] != login:
            return ("%s: its council allowlist names %s for %s, and account pick names %s, so this run would not be on the "
                    "login the owner named" % (where, login, provider, d["account"]))
    return None


API = "https://api.github.com"
_host = None


def account_home(a, home=None, orca=None):
    """A registry row's config dir, or None when it has none here — where bin/account's
    load_registry puts a placeholder path that is no dir. A `via: orca` row's dir is Orca's, read
    back per Mac into <home>/.claude/account-orca.json (docs/record/orca-accounts-2026-10-16.md); a row
    with no home never reads as the cwd. `~` is `home`. ORCA optionally supplies a checked
    read-back snapshot instead of reading the file again. Never raises."""
    home = home or Path.home()
    try:
        if a.get("via") == "orca":
            synced = json.loads(orca_file(home).read_text()) if orca is None else orca
            got = (synced.get(a.get("label")) or {}).get("home")
        else:
            got = a.get("home")
        if not isinstance(got, str) or not got:
            return None
        return (home / got[2:] if got.startswith("~/") else Path(got)).absolute()
    except Exception:
        return None


# A secondary seat's rules, as the registry's secondary rows carry them (free_below: the owner,
# 2026-10-30, "Under 70% we can run anything", set on every row; week_max 90: the owner,
# 2026-10-31, "bump the ceiling for not taking work to 90% for all accounts"), with no reserve that
# lifts it to 100 (the owner, 2026-11-04: every login's bar at 90% or lower; past it a job starts only
# by lighthouse's `account pick --overdraw`). No deny list since deny-drift (2026-11-03; the owner: "rely
# on confidential scopes only"): such a login is no tenant's, so lighthouse's tenancy keeps every tenant's
# repos off it, the vault's tenant's included, and a scope's `login` routes a confidential repo's runs to
# their own seat. `regatta/orca-deny` is read by nothing. `repos.deny` stays, always empty and read by
# nothing, while the overlay's suite still prints it from this checkout (AGENTS.md, the alias trap): drop
# it once that read is gone.
ORCA_ROW = {"rules": {"week_max": 90, "window_max": 50, "free_below": 70},
            "repos": {"deny": []}}


def orca_file(home=None):
    """This Mac's read-back of Orca's logins (bin/account orca-sync writes it); ACCOUNT_ORCA_FILE in tests."""
    return Path(os.environ.get("ACCOUNT_ORCA_FILE") or (home or Path.home()) / ".claude" / "account-orca.json")


def orca_row(label, enabled=True, provider="claude"):
    """The row of an Orca login no registry row names: a secondary seat (ORCA_ROW). `provider` is the
    entry's own (a Codex login Orca holds is never a Claude dir)."""
    return dict(json.loads(json.dumps(ORCA_ROW)), label=label, provider=provider, via="orca", implicit=True, enabled=enabled)


def node_tenancy_pending(reg=None, registry=None):
    """A node-up hold closes claims and accounts even while --config links the overlay's walk.
    Presence closes it, including an unreadable marker or recovery record; a fixture uses its own sibling.
    REG: the walk as the caller read it; None reads it here, so a claim sees the record account sees (a walk that is
    absent or does not read holds nothing by itself). Desired row enablement is independent of this suspension."""
    registry = Path(registry) if registry is not None else CONFIG / "lighthouse" / "accounts.json"
    if reg is None:
        try:
            reg = json.loads(registry.read_text(encoding="utf-8"))
        except (OSError, ValueError, RecursionError):
            pass
    if isinstance(reg, dict) and "node_up_pending_tenancy" in reg:
        return True
    try:
        registry.with_name("." + registry.name + ".pending-tenancy").lstat()
    except FileNotFoundError:
        return False
    except OSError:
        return True
    return True


def account_rows(accounts, home=None, orca=None):
    """The registry's rows, plus one row per Orca login orca-sync read back that no row names
    (the owner, 2026-10-16: "auto-picker gets all Orca accounts enabled by default, but there's a way to
    override during set up, or change it later at any point"). Such a row is `via: orca`, a
    secondary (ORCA_ROW's rules), placed just before the primary, and in the walk
    unless its entry in orca_file() says `"enabled": false` (`account orca off LABEL`; orca-sync
    writes it for a login it finds while `_default` is off, or with --off). `_default` is orca-sync's
    input only, so turning it off never moves a login already synced. An entry's `false` also turns
    a registry row of Orca's off on this Mac; it never turns on a row the registry parked. Copies;
    never raises, bar a non-dict ORCA. ORCA optionally supplies the same checked snapshot as
    account_home(), preserving the caller's read-failure decision without another file read: the
    caller checks its shape, since reading a bad one as `{}` would drop its logins unseen."""
    rows = [dict(a) for a in accounts or [] if isinstance(a, dict)]
    if orca is None:
        try:
            synced = json.loads(orca_file(home).read_text())
            synced = synced if isinstance(synced, dict) else {}
        except Exception:
            synced = {}
    else:
        synced = orca
    named = {a.get("label") for a in rows}
    for a in rows:
        e = synced.get(a.get("label"))
        if a.get("via") == "orca" and isinstance(e, dict) and e.get("enabled") is False:
            a["enabled"] = False
    extra = [orca_row(label, e.get("enabled") is not False, e.get("provider") if isinstance(e.get("provider"), str) else "claude")
             for label, e in synced.items() if not label.startswith("_") and label not in named and isinstance(e, dict)]
    at = next((n for n, a in enumerate(rows) if a.get("primary")), len(rows))
    return rows[:at] + extra + rows[at:]


# A `claude setup-token` login (lighthouse's token_secret rows) keeps its token in `<home>/.oauth-token`, written by
# lighthouse's account-tokens (0600, the mint as its mtime), and its home holds no other sign-in. A run on such a login
# gets CLAUDE_CODE_OAUTH_TOKEN from its launcher, but Claude Code hands it to no child: inside a token run the variable
# is absent from Bash and from hooks (CLI 2.1.332, a fake token and a stub Messages API, 2026-11-29), so a `claude -p`
# a script starts there would sign in from a home with no credential. token_login_env is the one rule every such start
# takes (the core's gate, the council's Claude arm through fence, and the scripts that start `claude -p` on a gate row,
# by gate.claude_env); lighthouse's account reads the file through oauth_token_state too.
OAUTH_FILE = ".oauth-token"
# a caller's own credential, which stands: a child started with one signs in by it, never by the home's file
LOGIN_TOKEN_VARS = ("CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")


def oauth_token_state(home):
    """→ (token, mint_ts, problem_or_None) for `<home>/.oauth-token`, in the one shape account-tokens writes: a regular
    file this uid owns, mode 0600, at most 16 KiB, the token on one line with no space or control character, its mint
    the file's mtime; the home no link, the file opened without following one. Never prints or logs the token; never
    raises."""
    h = Path(home)
    try:
        if h.is_symlink():
            return None, None, f"{h} is a symlink"
    except OSError as e:
        return None, None, f"{h}: {e.strerror or e}"
    p = h / OAUTH_FILE
    try:
        st = p.lstat()
    except FileNotFoundError:
        return None, None, f"{p} missing"
    except OSError as e:
        return None, None, f"{p}: {e.strerror or e}"
    if not stat.S_ISREG(st.st_mode):
        return None, None, f"{p} is not a regular file"
    if st.st_uid != os.getuid():
        return None, None, f"{p} is not owned by uid {os.getuid()}"
    if st.st_mode & 0o077:
        return None, None, f"{p} has mode {oct(st.st_mode & 0o777)}, expected 0600"
    if st.st_size <= 0 or st.st_size > 16384:
        return None, None, f"{p} is empty" if st.st_size <= 0 else f"{p} is too large"
    try:
        fd = os.open(p, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd, "r", encoding="utf-8") as fh:
            tok = fh.read().strip()
    except (OSError, UnicodeDecodeError) as e:
        return None, None, f"{p} cannot be read ({getattr(e, 'strerror', None) or type(e).__name__})"
    # a shell reader (account env's `$(tr -d '\r\n' < …)`) reads the same bytes
    if not tok or any(c.isspace() or ord(c) < 32 for c in tok):
        return None, None, f"{p} holds no valid token"
    return tok, st.st_mtime_ns / 1e9, None


def token_row_of_home(cfg, home=None):
    """The registry row (lighthouse's accounts.json, ACCOUNTS_FILE in tests) whose config dir is CFG and that is a token
    login (provider claude, a non-empty `token_secret`), else None: an OAuth row, a dir no row names, or a registry that
    does not read. A parked row (`enabled: false`) still counts: a run on it was started on its token. Never raises."""
    if not cfg:
        return None
    home = home or Path.home()
    try:
        want = os.path.realpath(os.path.expanduser(str(cfg)))
        f = Path(os.environ.get("ACCOUNTS_FILE") or CONFIG / "lighthouse" / "accounts.json")
        rows = json.loads(f.read_text(encoding="utf-8")).get("accounts") or []
    except (OSError, ValueError, AttributeError, TypeError):
        return None
    if not isinstance(rows, list):   # a registry of another shape reads as none, never a TypeError (round 1)
        return None
    # account_rows raises TypeError on a row whose label does not hash: a hand-broken registry reads as none
    try:
        for a in account_rows(rows, home):
            if a.get("provider", "claude") != "claude":
                continue
            d = account_home(a, home)
            try:
                same = d is not None and os.path.realpath(d) == want
            except ValueError:   # a home holding a NUL (realpath raises on Python 3.10 on, not 3.9): that row alone is skipped
                continue
            if same:
                sec = a.get("token_secret")
                return a if isinstance(sec, str) and sec.strip() else None
    except (TypeError, AttributeError):
        return None
    return None


def token_login_env(env=None, home=None):
    """{"CLAUDE_CODE_OAUTH_TOKEN": token} that a child `claude` started under ENV (default os.environ) needs, else {}:
    only when ENV holds no login credential of its own (LOGIN_TOKEN_VARS) and its CLAUDE_CONFIG_DIR (the home folder's
    .claude when unset) is a token row's home whose `.oauth-token` reads (oauth_token_state). An OAuth home with a stray
    `.oauth-token` gets nothing: its sign-in is the dir's. Held in memory for the caller's start alone: never printed,
    logged or written. Never raises."""
    env = os.environ if env is None else env
    if any(env.get(k) for k in LOGIN_TOKEN_VARS):
        return {}
    home = home or Path.home()
    cfg = env.get("CLAUDE_CONFIG_DIR") or str(Path(home) / ".claude")
    row = token_row_of_home(cfg, home)
    if row is None:
        return {}
    tok, _, prob = oauth_token_state(os.path.expanduser(cfg))
    return {"CLAUDE_CODE_OAUTH_TOKEN": tok} if tok and not prob else {}


def cloned_repos(coding=None):
    """[Path] — each repo in the registry cloned on this host, in PROJECTS/<name>
    (not coding.parent: from a worktree that is a folder inside the checkout). Shared by bin/repos --branches,
    bin/tend and weekly-run's dry run, which each enumerated it (aurora-sequence leftovers,
    2026-10-05); bin/autofinish and bin/pickup still build their own, with their suite
    overrides. The registry is `repos_json()`; `coding`, a checkout holding its own repos.json,
    is read instead while a caller still passes one (bin/repos until it moves, B6)."""
    path = Path(coding) / "repos.json" if coding else repos_json()
    projects = PROJECTS
    try:
        names = json.loads(path.read_text())["repos"]
    except (OSError, ValueError, KeyError, AttributeError):
        return []
    return [projects / name for name in names if (projects / name / ".git").exists()]


def _login_road():
    """login_road.py beside this file, under a private name: a caller's own `login_road` stays its own."""
    import importlib.util
    path = Path(__file__).with_name("login_road.py")
    spec = importlib.util.spec_from_file_location("regatta_login_road", str(path))
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)  # cq: path-load the core's login facts and builder row table, beside this file
    except OSError as e:   # a partial core is a missing one to every `except ImportError` guard
        raise ImportError("regatta core incomplete: %s does not read (%s)" % (path, e.strerror or e)) from None
    return mod


# the builder row table (`<host>-gpt`, `-agy`, `-cc`; the legacy `-codex`, `-antigravity` read too): login_road's, which
# imports no config, so account-tokens and node-up's bundle read the same table without this module
_ROAD = _login_road()
BUILDER_ROWS, BUILDER_SUFFIXES = _ROAD.BUILDER_ROWS, _ROAD.BUILDER_SUFFIXES
split_builder_row, builder_row = _ROAD.split_builder_row, _ROAD.builder_row


def host_name():
    """Lower-case short host name, `laptop` / `studio`. macOS's LocalHostName is the stable
    one (the DHCP-assigned name can change under a session); anything else falls back to the
    kernel's. Branch names carry it since 2026-09-22 (D7), so a reader can see where a branch
    came from without asking."""
    global _host
    if _host:
        return _host
    # a builder host's row (`<host>-gpt` / `<host>-agy` / `<host>-cc`, the Argon arm's S2): its config dir's `wharf-runs/host`, which
    # builder-host make writes, so a launchd job's run names the row its sweep claimed as. No key, the Mac's name.
    key = re.sub(r"[^a-z0-9-]", "-", (config_line("wharf-runs/host") or "").strip().lower()).strip("-")
    if key:
        _host = key
        return _host
    name = ""
    try:
        name = subprocess.run(["scutil", "--get", "LocalHostName"], capture_output=True,
                              text=True, timeout=5).stdout.strip()
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    name = name or socket.gethostname().split(".")[0]
    _host = re.sub(r"[^a-z0-9-]", "-", name.lower()).strip("-") or "host"
    return _host


def claude_host():
    """True when this process's responsible process — the one tccd charges a privacy request to — is
    claude-host, the launcher that holds the Drive grant (docs/orca-launcher-2026-10-24.md, S4). A reader
    a hook may run opens a Drive-backed file only then, and reads its local copy otherwise: an ungranted
    responsible process (Orca's app on the always-on Mac, 2026-10-24) blocks on a prompt nobody sees.
    Asked of the kernel through the same SPI claude-host uses (0.4 ms, probed 2026-10-25), never the
    process tree: a double fork keeps its responsible process and loses its ancestry. Off macOS, or on
    any error, False — the local copy, the safe side. REGATTA_CLAUDE_HOST=0|1 pins it for the suites,
    which may themselves run under claude-host in a dispatched session."""
    pinned = os.environ.get("REGATTA_CLAUDE_HOST")
    if pinned in ("0", "1"):
        return pinned == "1"
    try:
        import ctypes
        lib = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
        who = lib.responsibility_get_pid_responsible_for_pid
        who.argtypes, who.restype = [ctypes.c_int], ctypes.c_int
        pid = who(os.getpid())
        buf = ctypes.create_string_buffer(4096)
        if pid <= 0 or lib.proc_pidpath(pid, buf, 4096) <= 0:
            return False
        return os.path.basename(buf.value.decode("utf-8", "replace")) == "claude-host"
    except Exception:   # Linux (no libSystem), a sandbox refusing the SPI
        return False


def drive_roots():
    """The cloud drives' mounts, each as spelled and as resolved: REGATTA_DRIVE_ROOTS (':'-separated; the suites'
    stand-in drives), else macOS's own folder for File Provider drives."""
    roots = os.environ.get("REGATTA_DRIVE_ROOTS") or os.path.expanduser("~/Library/CloudStorage")
    return {x for r in filter(None, roots.split(":"))
            for x in (os.path.normpath(os.path.abspath(os.path.expanduser(r))), os.path.realpath(os.path.expanduser(r)))}


def drive_backed(p):
    """True when the config key p is a link whose own text points under a cloud drive's mount: the one
    kind of file an ungranted process blocks on opening (S4). Only such a key is read from its local copy
    outside claude-host; a plain file, or a link elsewhere, reads as it always did — nothing blocks on it,
    and a copy there would freeze tenancy on every host without claude-host (Linux, a public install;
    the S4 finish review, 2026-10-25). Judged from readlink's text, never a stat into the drive. The
    mounts: drive_roots()."""
    try:
        p = os.fspath(p)
        if not os.path.islink(p):
            return False
        roots = drive_roots()
        for _ in range(8):   # a link to a link (a worktree's .env → main's → the drive): each hop by its text
            parent = os.path.realpath(os.path.dirname(os.path.abspath(p)))
            p = os.path.normpath(os.path.join(parent, os.readlink(p)))
            if any(p == root or p.startswith(root + os.sep) for root in roots):
                return True
            if not os.path.islink(p):   # a hop outside every drive: lstat only, never into a drive
                return False
    except (OSError, TypeError, ValueError):
        return True   # a link that cannot be read is taken as the drive's: its copy, the side that never hangs
    return False


# The weekly jobs' host rule (aurora's night, /sextant, a scope's pass): which host runs one. Here,
# not in a module of its own, because it is made of the readers above (config_read, host_name,
# read_registry, overlay_installed) and every caller already imports this file; until 2026-10-24 it
# was two copies, weekly-run's HOST_RULE and sextant-run's host_rule, kept in step by two suites.
# `aurora/host` names the one host (as host_name() prints it, case-blind). An allow-list, never a
# deny-list: a host that gets the overlay later (another Mac, a yard node) runs no night by default.
# Under the old deny-list (`aurora/skip-hosts`, the hosts never to run on) an unlisted host ran it,
# and two hosts each writing dreams/<date>.md in place conflict on push (gap review item 6,
# 2026-10-02). One host: a second line is refused, never read as a list (that is what skip-hosts
# was). A scope's pass runs on that scope's yard (the registry's `yard`), else where aurora/host
# says. The registry is read once (read_registry: the tear and the yard from one parse), never
# registry_unreadable() then scope_yard(): a write between the two reads as no yard, and the pass
# would run where aurora/host says on the same night its yard runs it; a torn registry is `closed`
# (its yard unknown: reading that as "no yard" would run it on the wrong host). The transition,
# until every overlay writes aurora/host: no aurora/host but an aurora/skip-hosts keeps the old
# rule, with a note saying the key is deprecated; neither, where the overlay is installed, refuses —
# a guess either way is a lost or a doubled dream; neither and no overlay runs (an install on one
# machine). Each job's skip line names its own installer's verb: sextant's --remove takes the ideas
# intake and its signed launcher with it, so its weekly job is unloaded with --unschedule.
# Since the roles (below) a registry line for the job's role decides before aurora/host, and a registry that does not
# read closes the unscoped night too: which host it moved to is then unknown.
WEEKLY_UNSCHEDULE = {"aurora": "aurora install.sh --schedule refuses here, --remove unloads a job loaded before",
                     "sextant": "sextant install.sh --schedule refuses here, --unschedule removes a job loaded before"}


# The roles: a standing job or hub duty one host holds. The registry's top-level
# `roles` is {role: [host, ...]}, the home first and its standbys after it: every listed host keeps the role's jobs
# loaded, and only the home runs them, so a role moves by one registry line that each host's own fast-forward brings. An
# allow-list, as aurora/host is: a host on no list runs nothing. A line beats the key a job read before (aurora/host,
# lighthouse/ops-host, ...); a role with no line keeps that key, so an install with no `roles` reads as it did.
ROLE_NAMES = ("night", "intake", "rc", "desk", "publish")
WEEKLY_ROLES = {"backlog": "desk"}   # the backlog pass reads the desk's verdicts from its disk; any other weekly job is the night's


def booted_at():
    """Epoch seconds this host booted at, or None where it does not read. REGATTA_BOOTED_AT stands in (the suites)."""
    v = os.environ.get("REGATTA_BOOTED_AT")
    if v is not None:
        return int(v) if v.isdigit() else None
    try:
        with open("/proc/stat", encoding="ascii", errors="replace") as fh:
            m = re.search(r"^btime (\d+)$", fh.read(), re.M)
    except OSError:   # macOS has no /proc
        try:
            m = re.search(r"\bsec = (\d+)", subprocess.run(["/usr/sbin/sysctl", "-n", "kern.boottime"], capture_output=True,
                                                          text=True, timeout=5, stdin=subprocess.DEVNULL).stdout)
        except (OSError, ValueError, subprocess.SubprocessError):
            return None
    return int(m.group(1)) if m else None


def _heard_since(top, heard, boot):
    """HEARD, or the later time this boot kept for the checkout TOP. The first good fetch since BOOT is kept in the log
    dir, as FETCH_HEAD forgets it: the next fetch of another branch, or one that fails, writes that file anew."""
    kept = LOG_DIR / "registry-heard.json"
    try:
        said = json.loads(kept.read_text(encoding="utf-8"))
        old = float(said[top]) if isinstance(said, dict) and top in said else 0.0
    except (OSError, ValueError, TypeError, OverflowError, RecursionError):
        said, old = {}, 0.0
    if old > time.time():   # kept while the clock ran ahead: no more than HEARD may it vouch for the boots to come
        old = 0.0
    if heard >= boot > old:
        tmp = kept.with_name("%s.%d" % (kept.name, os.getpid()))
        try:
            kept.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_text(json.dumps(dict(said if isinstance(said, dict) else {}, **{top: heard})), encoding="utf-8")
            os.replace(tmp, kept)
        except OSError:   # unwritable: this read stands on its own, as the next one will
            pass
    return max(heard, old)


def _role_stale(role, line):
    """Why this host's registry may hold an old list for ROLE, or None. A host back from an outage has the lists of the
    day it went down, and its jobs start before its first sweep: so its checkout must have heard from origin since the
    boot (origin/main's reflog, or a FETCH_HEAD naming main's own tip: a failed fetch leaves neither), and origin's
    main must give ROLE the same LINE (a fetch whose fast-forward is still to come, or is blocked, does not). LINE None,
    no line here, is stale only where origin's main as last fetched has one: the old key must not run the job beside the
    new home. A registry no fetch brings (outside git, untracked, a repo with no origin) is this host's own: never stale."""
    p = os.path.realpath(str(repos_json()))
    if not any((d / ".git").exists() for d in Path(p).parents):
        return None
    env, unread = _git_clean_env(), "git does not answer in its checkout"
    top = _git_out(os.path.dirname(p), "rev-parse", "--show-toplevel", env=env)
    if not top:
        return unread if line else None
    rel = os.path.relpath(p, os.path.realpath(top))
    held, remotes = _git_out(top, "ls-files", "--", ":(literal)" + rel, env=env), _git_out(top, "remote", env=env)
    if held is None or remotes is None:
        return unread if line else None
    if not held or "origin" not in remotes.split():
        return None
    ref = _git_out(top, "symbolic-ref", "-q", "refs/remotes/origin/HEAD", env=env) or "refs/remotes/origin/main"
    tip, boot = _git_out(top, "rev-parse", "--verify", "-q", ref + "^{commit}", env=env), booted_at()
    try:
        theirs = json.loads(_git_out(top, "show", "%s:%s" % (tip, rel), env=env) or "")["roles"][role] if tip else None
    except (ValueError, KeyError, TypeError, RecursionError):
        theirs = None
    behind = None if theirs == line else "origin's main has another list for it, and this checkout is still to fast-forward"
    if line is None:
        return behind
    if not tip:
        return "its checkout never fetched origin's main"
    if boot is None:
        return "this host's boot time does not read"
    m = re.search(r"@\{(\d+)\}$", _git_out(top, "reflog", "-1", "--date=unix", "--format=%gd", ref, env=env) or "")
    now, heard = time.time(), int(m.group(1)) if m else 0
    if heard > now:   # dated ahead, by a clock since put right: it would outlive every boot to come
        heard = 0
    try:   # a fetch that moved nothing writes FETCH_HEAD alone
        head = Path(top) / (_git_out(top, "rev-parse", "--git-path", "FETCH_HEAD", env=env) or "FETCH_HEAD")
        at, lead = head.stat().st_mtime, "branch '%s' of " % ref.split("/", 3)[3]
        rows = (r.split("\t", 2) for r in head.read_text(encoding="utf-8", errors="replace").splitlines())
        if at <= now and any(len(r) == 3 and r[0] == tip and r[2].startswith(lead) for r in rows):
            heard = max(heard, at)
    except OSError:
        pass
    if _heard_since(top, heard, boot) < boot:
        return "this host has not fetched it since it booted"
    return behind


def _role_line(role):
    """(line, why): ROLE's list as this host's registry has it, old or not; (None, None) where no line names the role,
    (None, why) where the registry or the line does not read."""
    reg, torn = read_registry()
    if torn:
        return None, "the registry %s cannot be read" % repos_json()
    if "roles" not in (reg or {}):
        return None, None
    roles = reg["roles"]
    if not isinstance(roles, dict):
        return None, "the registry's roles is no table of host lists"
    if role not in roles:
        return None, None
    line = roles[role]
    if not isinstance(line, list) or not line or not all(isinstance(h, str) and re.fullmatch(r"[A-Za-z0-9-]+", h) for h in line):
        return None, "the registry's line for it is no list of host names"
    return line, None


def role_hosts(role):
    """(hosts, why): ROLE's hosts from the registry's `roles`, lower-case, the home first. (None, None) where no line
    names the role; (None, why) where the role is closed here: a registry or a line that does not read (which role it
    moved is then unknown, so every role closes), or one that may be an old one (_role_stale). Never raises."""
    line, why = _role_line(role)
    why = why or _role_stale(role, line)
    return (None, why) if why or line is None else ([h.lower() for h in line], None)


def closed_elsewhere(job):
    """Whether this host's own copy of the line, however old, gives weekly job JOB another home: a closed night is that
    host's to report, not a standby's."""
    line = _role_line(WEEKLY_ROLES.get(job, "night"))[0]
    return bool(line) and line[0].lower() != host_name()


def role_host(role):
    """(verdict, home, line): whether ROLE's jobs run on this host, by the registry's `roles` (above). `run`: this host
    is the home, line ""; `standby`: a later host of the list, its jobs loaded and skipping; `skip`: on no list;
    `closed`: no answer may be trusted here (role_hosts), home None. (None, None, "") where no line names the role: the
    caller's own key decides, as before the roles. Never raises."""
    hosts, why = role_hosts(role)
    if why:
        return "closed", None, "refused: role %s is closed on %s: %s" % (role, host_name(), why)
    if not hosts:
        return None, None, ""
    if hosts[0] == host_name():
        return "run", hosts[0], ""
    standby = host_name() in hosts
    return "standby" if standby else "skip", hosts[0], "skipped: role %s runs on %s, not on %s%s" % (
        role, hosts[0], host_name(), " (a standby: its jobs stay loaded)" if standby else "")


def role_host_heard(role, wait_s, poll_s=60, waiting=None):
    """role_host for a daily job, whose missed run a node's persistent timer starts at the boot: where ROLE is closed only
    as this host's registry may be an old one (_role_stale), its checkout is fetched and the role asked again, every POLL_S
    for at most WAIT_S (the network may come up late, and the fast-forward is the sweep's). A registry or a line that does
    not read is no wait's to mend: closed at once. WAITING is called once, with the role's line, as a wait begins."""
    end = time.monotonic() + wait_s
    while True:
        got = role_host(role)
        if got[0] != "closed" or _role_line(role)[1] or time.monotonic() >= end:
            return got
        if waiting:
            waiting(got[2])
            waiting = None
        env = dict(_git_clean_env(), GIT_TERMINAL_PROMPT="0")
        try:
            subprocess.run(["git", "-C", os.path.dirname(os.path.realpath(str(repos_json()))), "fetch", "-q", "origin"],
                           capture_output=True, stdin=subprocess.DEVNULL, timeout=120, env=env)
        except (OSError, subprocess.SubprocessError):
            pass   # asked again at the next turn, and said by the role's own line at the end
        got = role_host(role)
        if got[0] != "closed":
            return got
        time.sleep(max(0, min(poll_s, end - time.monotonic())))


def role_home(role, key):
    """(home, by, why): the one host ROLE runs on, lower-case, and what names it: the registry's line (`roles.<role>`),
    else config KEY, which names one host. (None, by, why) where neither can say. For a reader that needs the home's name."""
    verdict, home, line = role_host(role)
    if verdict:
        return home, "roles.%s" % role, None if home else line
    lines, why = config_read(key)
    if why or len(lines or []) != 1:
        return None, key, "%s cannot be read (%s)" % (key, why) if why else "%s names no host" % key if not lines else \
            "%s names one host, and it has %d lines" % (key, len(lines))
    return lines[0].lower(), key, None


def weekly_verdict(job, scope=None, claimed=False):
    """weekly_host, with `standby` told from `skip`: what an installer asks, as both a home and a standby load the job."""
    host = host_name()
    hint = WEEKLY_UNSCHEDULE.get(job)
    if scope:
        reg, torn = read_registry()
        if torn:
            return "closed", "refused: the registry %s cannot be read, so scope %s has no known yard (fails closed)" % (repos_json(), scope), []
        road = pass_road(scope, reg or {})
        if road is None:
            return "refuse", "refused: the registry's pass_road of scope %s is neither queue nor yard, so no road starts its pass" % scope, []
        if road == "queue":
            return ("run", "", []) if claimed else ("skip", "skipped: scope %s is on the queue road (the registry's pass_road): its "
                                                    "pass starts under a claim, never by the yard rule (by hand: WEEKLY_ANY_HOST=1)" % scope, [])
        if claimed:
            return "refuse", "refused: a claim was handed for scope %s, and the registry has it on the yard road" % scope, []
        s = ((reg or {}).get("scopes") or {}).get(scope)
        yard = s.get("yard") if isinstance(s, dict) else None
        if isinstance(yard, str) and yard:
            if yard.lower() == host:
                return "run", "", []
            return "skip", "skipped: scope %s runs on its yard %s, not on %s (the registry names it)" % (scope, yard, host), []
    role = WEEKLY_ROLES.get(job, "night")
    verdict, home, line = role_host(role)
    if verdict in ("standby", "skip"):
        tail = "this one a standby: its job stays loaded" if verdict == "standby" else hint
        return verdict, "skipped: %s does not run on %s (the registry's role %s names %s%s)" % (
            job, host, role, home, "; " + tail if tail else ""), []
    if verdict:
        return verdict, line, []
    lines, why = config_read("aurora/host")
    if lines is None and not why and (CONFIG / "aurora" / "host").is_symlink():
        # config_read reads a dangling link as no file, and with no overlay that runs every host:
        # a link into a synced folder not mounted tonight would double the dream (the landing review)
        why = "a link whose target is missing"
    if why:
        return "refuse", "refused: aurora/host cannot be read (%s)" % why, []
    if lines is not None:
        if not lines:
            return "refuse", "refused: aurora/host is empty: it names no host to run on", []
        if len(lines) > 1:
            return "refuse", "refused: aurora/host names one host, and it has %d lines" % len(lines), []
        if lines[0].lower() == host:
            return "run", "", []
        return "skip", "skipped: %s does not run on %s (aurora/host names %s%s)" % (job, host, lines[0], "; " + hint if hint else ""), []
    skips, why = config_read("aurora/skip-hosts")
    if skips is None and why is None:
        if overlay_installed():
            return "refuse", "refused: no %s (your overlay's bootstrap.sh --config writes it)" % (CONFIG / "aurora" / "host"), []
        return "run", "", []
    notes = ["note: aurora/skip-hosts is deprecated: write aurora/host, the one host the weekly jobs run on "
             "(your overlay's bootstrap.sh --config)"]
    if why:
        return "refuse", "refused: aurora/skip-hosts cannot be read (%s)" % why, notes
    if host in [l.lower() for l in skips]:
        return "skip", "skipped: %s does not run on %s (aurora/skip-hosts%s)" % (job, host, "; " + hint if hint else ""), notes
    return "run", "", notes


def weekly_host(job, scope=None, claimed=False):
    """(verdict, line, notes): whether weekly job `job` runs on this host. verdict is `run` (line
    ""), `skip` (another host runs it, this one a standby or not), `refuse` (a key is empty, unreadable, many-lined or
    missing: the runner posts it) or `closed` (the registry does not read, or its line for the job's role may be an old
    one); notes are lines said before it (the deprecation). A scope on the queue road (pass_road) runs where its start is
    CLAIMED, which weekly-run then asks the store, and nowhere else. Else the scope's yard decides first, then the job's role
    (WEEKLY_ROLES, role_host), then aurora/host. Never raises on a key's content."""
    verdict, line, notes = weekly_verdict(job, scope, claimed)
    return "skip" if verdict == "standby" else verdict, line, notes


def repo_slug(url):
    """`owner/name` from an origin URL, ssh or https, or None for a non-GitHub remote."""
    m = re.search(r"github\.com[:/]([^/\s]+/[^/\s]+?)(?:\.git)?/?$", url or "")
    return m.group(1) if m else None


REPOS_JSON = repos_json() or CONFIG / "wharf" / "repos.json"   # a Path always: a missing file reads as today
OVERLAY_MARK = "_from"  # the key that tells a written overlay from a repo's own workflow.json
UNREADABLE = "unreadable"  # workflow_overlay could not tell: keep whatever is there (review)


def workflow_overlay(repo, repos_json=None):
    """A repo's opt-in kept out of the repo: the `workflow` object of its entry in the
    registry (repos.json), or None. For a repo shared with people who don't run this workflow
    (a project shared with a friend, 2026-10-05): nothing lifecycle-shaped is committed there, and hooks/sync.py writes
    this into the clone as an untracked, git-excluded .claude/workflow.json, so every reader of
    that file works unchanged. The entry is matched by origin's GitHub slug, not the folder
    name: a clone re-pointed at another remote (a public twin, where prompt-quoting checkpoints
    must never go) drops off the workflow from its next session start.
    UNREADABLE when repos.json or the remote could not be read (a hand edit mid-save, a merge
    conflict): not the same as "not opted in", so callers keep what they had."""
    try:
        r = subprocess.run(["git", "-C", str(repo), "remote", "get-url", "origin"],
                           capture_output=True, text=True, timeout=10)
        repos = json.loads(Path(repos_json or REPOS_JSON).read_text()).get("repos")
        if r.returncode or not isinstance(repos, dict):
            return UNREADABLE
    except (OSError, ValueError, AttributeError, subprocess.SubprocessError):
        return UNREADABLE
    slug = (repo_slug(r.stdout.strip()) or "").lower()
    for entry in repos.values():
        if isinstance(entry, dict) and slug and str(entry.get("github", "")).lower() == slug:
            wf = entry.get("workflow")
            return dict(wf) if isinstance(wf, dict) and wf.get("checkpoint") is True else None
    return None


MERGE_THEIRS = "theirs"   # a repos.json entry's `merge`: another team merges there, no road of ours does
MERGE_SLUG_RE = re.compile(r"(?:^|[@/.])github\.com\.?(?::\d+/|:/?|/)([^/\s]+/[^/\s]+?)(?:\.git)?/?$", re.I)


def _merge_slug(named: str) -> str:
    """The `owner/name` of an address or a `[HOST/]owner/name`, its case kept."""
    m = MERGE_SLUG_RE.search(named.strip())
    return m.group(1) if m else "/".join(named.strip().rstrip("/").split("/")[-2:])


def merge_theirs_slugs(path: "str | os.PathLike | None" = None) -> tuple:
    """(the lower-case GitHub slugs of the registry's entries with `"merge": "theirs"`, whether or not an entry has a
    `workflow`; None). No registry file: none. (none, why, naming the file) where it is there and does not parse: a road
    that merges refuses with it. Another string is a later value's, no restriction here; a value that is no string holds
    its entry as "theirs" does, since the key only narrows."""
    p = Path(path) if path else repos_json()
    try:
        if not p or not (p.exists() or p.is_symlink()):
            return frozenset(), None
        repos = json.loads(p.read_text(encoding="utf-8")).get("repos", {})
        rows = [e for e in repos.values() if isinstance(e, dict) and isinstance(e.get("github"), str)]
    except (OSError, ValueError, AttributeError, RecursionError) as e:
        return frozenset(), f"the registry {p} does not parse ({type(e).__name__})"
    return frozenset(_merge_slug(e["github"]).lower() for e in rows if e.get("merge") is not None and (
        not isinstance(e["merge"], str) or e["merge"].strip().lower() == MERGE_THEIRS)), None


def origin_slugs(repo: "str | os.PathLike") -> "list | None":
    """The GitHub slugs REPO's origin names: its first configured address, which git and gh read, and the one git makes of
    it by the login's url rewrites; None where git answered for neither. Wider than repo_slug: another case, a port, `:/`."""
    found, answered = [], False
    for args in (("config", "--get-all", "remote.origin.url"), ("remote", "get-url", "origin")):
        try:
            r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, timeout=10)
        except (OSError, ValueError, subprocess.SubprocessError):
            continue
        answered = True
        m = MERGE_SLUG_RE.search(r.stdout.strip().partition("\n")[0].strip()) if r.returncode == 0 else None
        found += [m.group(1)] if m else []
    return found if answered else None


def merge_theirs(*slugs: "str | None", repo: "str | os.PathLike | None" = None) -> tuple:
    """(the first of SLUGS, then of REPO's origin, whose pull requests another team merges, or None; why that cannot be told,
    or None: the registry does not parse, or no slug is named and git does not answer for REPO's origin)."""
    guests, bad = merge_theirs_slugs()
    if bad or not guests:
        return None, bad
    named = [_merge_slug(s) for s in slugs if s]
    own = origin_slugs(repo) if repo is not None else []
    if own is None and not named:
        return None, f"git gives no answer for the origin of {repo}, so whose repo it is cannot be told"
    return next((s for s in named + (own or []) if s.lower() in guests), None), None


def merge_theirs_why(*slugs: "str | None", repo: "str | os.PathLike | None" = None) -> "str | None":
    """Why no road of ours merges a pull request of these (merge_theirs), or None where one may."""
    guest, bad = merge_theirs(*slugs, repo=repo)
    return bad or (f"{guest} is another team's repo: the PR stays open and merging is theirs" if guest else None)


# The forge: where a repo's branches and main go (github-optional S1, docs/github-optional-2026-10-24.md).
# `none` — no remote; `git` — any plain git remote, main pushed by /finish (A1, A2); `github` — pull
# requests, CI and REST, as before. One reader for every piece; nothing else asks the remote's URL
# to decide this.
FORGES = ("none", "git", "github")
_GITHUB_URL_RE = re.compile(r"(?:^|[@/.])github\.com\.?(?::|/|$)", re.I)   # ssh.github.com and `github.com.` too
_SSH_URL_RE = re.compile(r"^(?:(?:git\+)?ssh(?:\+git)?://(?:[^@/]+@)?(\[[^]]+\]|[^/:]+)|(?:[^@/:]+@)?([^/:]+):(?!//))")


def _origin_urls(repo):
    """Every fetch and push URL origin has, insteadOf applied (`remote get-url` expands it); [] with
    no origin; None when git could not tell (not a repo, git missing)."""
    def run(*a):
        return subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True, timeout=10)
    try:
        r = run("remote")
        if r.returncode:
            return None
        if "origin" not in r.stdout.split():
            return []
        urls = []
        for extra in ((), ("--push",)):
            u = run("remote", "get-url", "--all", *extra, "origin")
            if u.returncode:
                return None
            urls += [x.strip() for x in u.stdout.splitlines() if x.strip()]
        return urls
    except (OSError, subprocess.SubprocessError):
        return None


def _on_github(repo, url):
    """True when URL reaches github.com, None when it could not tell. An ssh URL's host may be an
    alias (`Host gh-work` in the ssh config): `ssh -G` resolves it offline, through the command git
    itself would run (GIT_SSH_COMMAND, else core.sshCommand, else GIT_SSH as one program, else ssh) —
    read as `git`, an alias would open A2's main push onto GitHub, where the owner's login bypasses
    branch protection."""
    if _GITHUB_URL_RE.search(url):
        return True
    m = _SSH_URL_RE.match(url)
    if not m:
        return False
    host = (m.group(1) or m.group(2)).strip("[]")
    import shlex
    try:
        cmd = os.environ.get("GIT_SSH_COMMAND") or subprocess.run(
            ["git", "-C", str(repo), "config", "core.sshCommand"], capture_output=True, text=True, timeout=10,
            stdin=subprocess.DEVNULL).stdout.strip()
        argv = shlex.split(cmd) or [os.environ.get("GIT_SSH") or "ssh"]   # git runs GIT_SSH unsplit, a program
        r = subprocess.run([*argv, "-G", host], capture_output=True, text=True, timeout=10,
                           stdin=subprocess.DEVNULL)   # the caller's may be a body it has yet to send
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    names = [l.split(None, 1)[1].strip() for l in r.stdout.splitlines() if l.lower().startswith("hostname ")]
    if r.returncode or not names:
        return None
    return bool(_GITHUB_URL_RE.search("@" + names[0] + ":"))


def forge_read(repo, main="main", path=None):
    """(forge, source) for REPO, a checkout or any of its worktrees. Sources, first that answers:
    `github-url` — an origin fetch or push URL on github.com, an ssh alias resolved (_on_github):
    `github` whatever a setting says (an explicit value never takes a GitHub repo off its guards); `workflow` — the `"forge"` key of
    .claude/workflow.json as MAIN's commit holds it (`git show`, never the working tree: a branch
    cannot grant itself main's push, A2); `registry` — the repos.json entry's `forge`, by repo_key;
    `detected` — no origin → `none`, any other → `git`. An unknown value is no answer.
    `unreadable` — the registry is torn (registry_unreadable) or main's copy does not parse before a
    value is found, or git could not list the remotes or ssh resolve a host: `github`, the strictest reading, so a guard
    keyed on `git` stays shut (the fence trap in AGENTS.md); no origin still reads `none` there, as
    nothing can be pushed. PATH: the registry file, as read_registry takes it. Never raises."""
    urls = _origin_urls(repo)
    if urls is None:
        return "github", "unreadable"
    hits = [_on_github(repo, u) for u in urls]
    if True in hits:
        return "github", "github-url"
    if None in hits:
        return "github", "unreadable"
    strict = "github" if urls else "none"   # what a tear reads as: nothing to push to is `none` anyway
    try:
        r = subprocess.run(["git", "-C", str(repo), "show", f"refs/heads/{main}:.claude/workflow.json"],
                           capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return strict, "unreadable"
    if not r.returncode:
        try:
            v = json.loads(r.stdout).get("forge")
        except (ValueError, AttributeError):
            return strict, "unreadable"
        if v in FORGES:
            return v, "workflow"
    reg, bad = read_registry(path)
    if bad:
        return strict, "unreadable"
    key = repo_key(_main_checkout(repo) or repo)
    entry = ((reg or {}).get("repos") or {}).get(key) if key else None
    v = entry.get("forge") if isinstance(entry, dict) else None
    if v in FORGES:
        return v, "registry"
    return ("git" if urls else "none"), "detected"


def _main_checkout(repo):
    """The main checkout a worktree belongs to (the common dir's parent), or None."""
    try:
        r = subprocess.run(["git", "-C", str(repo), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                           capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    d = r.stdout.strip()
    return str(Path(d).parent) if not r.returncode and d.endswith("/.git") else None


def forge(repo, main="main", path=None):
    """`none`, `git` or `github` for REPO: forge_read's value."""
    return forge_read(repo, main, path)[0]


def token():
    """The token git already has, so nothing new is provisioned: GH_TOKEN/GITHUB_TOKEN, then
    the credential file git's `store` helper reads (a machine account's lives there),
    then `gh auth token` (the laptop). None when there is nothing — the caller pushes the
    branch anyway and skips the pull request."""
    for var in ("GH_TOKEN", "GITHUB_TOKEN"):
        if os.environ.get(var):
            return os.environ[var]
    try:
        for line in (Path.home() / ".git-credentials").read_text().splitlines():
            m = re.match(r"https://[^:]+:([^@]+)@github\.com", line.strip())
            if m:
                return urllib.parse.unquote(m.group(1))
    except OSError:
        pass
    try:
        r = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, timeout=10)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return None


# machine-voice (the owner, 2026-12-14: "all automated replies go from the machine account — that
# differentiates it from my own replies"): a POST that speaks on GitHub — a new issue, a comment on an
# issue or pull request, a review, a review comment — goes out as the registry's `machine_account` where
# this host holds its login and may push to the repo (without push, GitHub drops a new issue's labels),
# whatever token() would pick. On a Mac whose gh is the owner's, token()
# answers the owner, and a lander's note or a logbook comment read as the owner's own words; the
# machine's login sits beside it as a second gh account (`gh auth token --user`). Everything else keeps
# token(): a repo setting, a runner's registration or a merge may need the owner's admin. A GH_TOKEN or
# GITHUB_TOKEN in the environment is the caller's choice (a suite's stand-in, a CI job) and is never
# overridden; a host without the machine's login posts with token(), as before. Off: no
# `machine_account` in the registry.
VOICE_PATH = re.compile(r"/repos/[^/]+/[^/]+/(issues|issues/\d+/comments|pulls/\d+/(reviews|comments))/?$")
_VOICE = {}


def voice_token():
    """The machine account's token for a POST that speaks, or None: GH_TOKEN/GITHUB_TOKEN set, no
    `machine_account` in a readable registry, or no such login in this host's git credentials or gh.
    Asked once per process."""
    if os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN"):
        return None
    if "tok" in _VOICE:
        return _VOICE["tok"]
    tok = None
    reg, _ = read_registry()
    who = (reg or {}).get("machine_account")
    if isinstance(who, str) and who.strip():
        who = who.strip()
        try:
            for line in (Path.home() / ".git-credentials").read_text().splitlines():
                m = re.match(r"https://([^:]+):([^@]+)@github\.com(?::\d+)?/?$", line.strip())
                if m and urllib.parse.unquote(m.group(1)).lower() == who.lower():
                    tok = urllib.parse.unquote(m.group(2))
                    break
        except OSError:
            pass
        if not tok:
            try:
                r = subprocess.run(["gh", "auth", "token", "--hostname", "github.com", "--user", who],
                                   capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL)
                tok = r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else None
            except (OSError, ValueError, subprocess.SubprocessError):
                tok = None
    _VOICE["tok"] = tok
    return tok


def _voice_can(slug, voice):
    """Whether the machine may push to `slug` (owner/repo), asked once per process with its own token: a
    login without push has a new issue's labels and assignees silently dropped (201), so such a repo
    keeps token()."""
    seen = _VOICE.setdefault("push", {})
    if slug not in seen:
        st, got = api("GET", "/repos/" + slug, tok=voice, _plain=True)
        perms = (got or {}).get("permissions") if st == 200 and isinstance(got, dict) else None
        seen[slug] = bool(isinstance(perms, dict) and (perms.get("push") or perms.get("maintain")
                                                       or perms.get("admin")))
    return seen[slug]


def _voice_route(method, path, tok):
    """The machine's token for a POST that speaks (VOICE_PATH) sent with no token or with token()'s own,
    in a repo the machine may push to, where it differs from the token the request would carry; else None."""
    m = VOICE_PATH.match(path.split("?", 1)[0]) if method == "POST" else None
    if not m:
        return None
    voice = voice_token()
    if not voice:
        return None
    usual = token()
    if tok is not None and tok != usual:
        return None   # a token the caller chose on purpose
    if voice == usual:
        return None   # this host's usual login is the machine already
    slug = "/".join(path.split("?", 1)[0].split("/")[2:4])
    return voice if _voice_can(slug, voice) else None


# One merge method for every repo (the owner, 2026-09-26: all PRs merge with the rebase option): a
# rebase merge keeps main linear and is what bin/pr merge asks for; delete-on-merge lets GitHub
# drop a merged PR's head, which sync.py's prune_gone follows. bin/repos --github checks it;
# bin/github-repo sets it on every repo it creates. pr merge follows a repo whose owner chose merge
# commits only (merge_method reads its settings at each merge); `repos --github --apply` still sets
# this policy on every registry repo bar a twin (issue [foreign-org-repos] (1)).
MERGE_POLICY = {"allow_merge_commit": False, "allow_squash_merge": False,
                "allow_rebase_merge": True, "delete_branch_on_merge": True}


# gh-etag (2026-12-10): GitHub answers a conditional GET whose resource has not changed with 304, and a 304
# is not counted against the 5,000-an-hour REST limit (probed that day: 40 cached GETs moved X-RateLimit-Used
# no more than the same time idle). One machine login's sweeps, claims and `pr stuck` re-read the same PRs,
# branches and check runs every few minutes and ran it dry, so a GET of an open registry repo keeps the body
# and ETag of its last 200 here, per user, and sends If-None-Match the next time. Best effort: a file that
# does not read or write is a plain GET, never an error. Keyed by the token's hash too, since two logins may
# see different answers. Off: the config key `regatta/gh-etag` reading `off`, or REGATTA_GH_ETAG=0 (suites).
# Only GitHub itself is cached by default: a suite's stand-in at another API base keeps plain GETs unless it
# sets REGATTA_GH_ETAG=1.
# A confidential scope's repo is never cached: its bodies on disk would be readable to every other scope's
# run on this Unix user, past run_gh's fence. Only repos `open_slugs` names count, and a torn registry
# caches nothing (traps-guards: a fence fails closed). The open set is read again whenever the registry file
# changes (a long-lived board serves for hours); a path no longer open has its kept file dropped at its next
# GET, and the rest a repo kept while open age out within ETAG_KEEP.
ETAG_KEEP = 2 * 86400   # a file not refreshed for this long is pruned now and then
_ETAG_OPEN = {}          # {"sig": the registry file's stat when read, "open": its open slugs, lower-cased}
_ETAG_TAG = re.compile(r'(?:W/)?"[\x21\x23-\x7e]*"')   # an entity-tag a header can carry; any other is no file


def _cache_base():
    """This user's cache folder on this machine: never the config dir, whose files a builder's check lists."""
    home = os.path.expanduser("~")
    xdg = os.environ.get("XDG_CACHE_HOME") or ""
    return (os.path.join(home, "Library", "Caches") if os.uname().sysname == "Darwin"
            else xdg if os.path.isabs(xdg) else os.path.join(home, ".cache"))   # a relative one is ignored (XDG)


def _etag_dir():
    on = os.environ.get("REGATTA_GH_ETAG", "")
    if on == "0" or (on != "1" and API != "https://api.github.com"):
        return None
    if config_line("regatta/gh-etag").strip().lower() == "off":
        return None
    return os.path.join(_cache_base(), "regatta", "gh-etag")


def _etag_open(path):
    """True when PATH reads an open registry repo (`/repos/<owner>/<name>/…`)."""
    m = re.match(r"/repos/([^/?]+/[^/?]+)(?:[/?]|$)", path)
    if not m:
        return False
    try:
        p = repos_json()
        st = os.stat(p) if p else None
        sig = (str(p), st.st_mtime_ns, st.st_ctime_ns, st.st_ino, st.st_size) if st else None
    except OSError:
        sig = ("unreadable",)
    if "open" not in _ETAG_OPEN or _ETAG_OPEN.get("sig") != sig:
        try:
            reg, torn = read_registry()
            got = set() if torn else {x.lower() for x in open_slugs(reg)}
        except Exception:  # noqa: BLE001  # cq: broad-except a registry that does not read caches nothing
            got = set()
        _ETAG_OPEN.update(sig=sig, open=got)
    return m.group(1).lower() in _ETAG_OPEN["open"]


def _etag_file(path, tok):
    d = _etag_dir()
    if not d:
        return None
    h = hashlib.sha256(("%s\0%s\0%s" % (API, path, hashlib.sha256(tok.encode()).hexdigest())).encode())
    f = os.path.join(d, h.hexdigest()[:40] + ".json")
    if _etag_open(path):
        return f
    if path.startswith("/repos/"):
        with contextlib.suppress(OSError):
            os.remove(f)   # kept while the repo was open: this path of a repo sealed since keeps nothing
    return None


def _etag_read(f):
    try:
        with open(f, encoding="utf-8") as fh:
            got = json.load(fh)
        ok = (isinstance(got, dict) and isinstance(got.get("etag"), str) and isinstance(got.get("body"), str)
              and bool(_ETAG_TAG.fullmatch(got["etag"])))
        return got if ok else None
    except (OSError, ValueError):
        return None


def _etag_write(f, etag, raw, link=None):
    tmp = None
    try:
        text = json.dumps({"etag": etag, "body": raw.decode("utf-8"), "link": link})
        d = os.path.dirname(f)
        os.makedirs(d, mode=0o700, exist_ok=True)   # private repos' bodies: this user's alone
        if stat.S_IMODE(os.stat(d).st_mode) & 0o077:
            os.chmod(d, 0o700)   # a folder made wider earlier is narrowed, never written open
        tmp = "%s.%d.%d.tmp" % (f, os.getpid(), threading.get_ident())   # a writer of its own per thread
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp, f)   # whole files only: many sweepers share one user's cache
        tmp = None
        if os.urandom(1)[0] == 0:   # about 1 write in 256 prunes
            cut = time.time() - ETAG_KEEP
            for old in glob.glob(os.path.join(d, "*")):
                with contextlib.suppress(OSError):
                    if os.stat(old).st_mtime < cut:
                        os.remove(old)
    except (OSError, UnicodeDecodeError, TypeError, ValueError):
        pass
    finally:
        if tmp:
            with contextlib.suppress(OSError):
                os.remove(tmp)


_GH_CALLS = None
_GH_CALLS_LOAD = threading.Lock()   # load_source takes none: a second thread would run the module again


def gh_calls_dir():
    """This Unix user's record on this machine. Named by the user alone: a machine's name can change under
    a Mac session, and asking for the stable one starts a program, which a reply must never wait on."""
    named = os.environ.get("REGATTA_GH_CALLS_DIR")
    return Path(named).expanduser() if named else Path(_cache_base()) / "regatta" / "gh-calls" / str(os.getuid())


def gh_call_limited(status, body, graphql=False):
    """Classify transient error JSON; a permission 403 can consume the final allowance. GraphQL
    refuses an exhausted limit with a 200 whose `errors` say so."""
    if status == 429:
        return True
    if status != 403 and not (graphql and status == 200):
        return False
    try:
        data = json.loads(body)
        if status == 200:
            errors = data.get("errors") if isinstance(data, dict) else None
            return any(isinstance(e, dict) and str(e.get("type")).startswith("RATE_LIMIT") for e in errors or ())
        return isinstance(data, dict) and "rate limit" in str(data.get("message") or "").lower()
    except (ValueError, TypeError, RecursionError):
        return False


def gh_call_record(status, path, headers, limited=False):
    global _GH_CALLS
    try:
        if _GH_CALLS is None:
            with _GH_CALLS_LOAD:
                if _GH_CALLS is None:
                    _GH_CALLS = load_source("regatta_gh_calls", Path(__file__).with_name("gh_calls.py"))
        _GH_CALLS.record(gh_calls_dir(), status, path, headers, limited=limited)
    except Exception:  # noqa: BLE001  # cq: broad-except a missing recorder must never cost an API answer
        pass


class _GhReplyObserver(urllib.request.BaseHandler):
    # Observe the raw reply before HTTPErrorProcessor follows redirects or raises HTTPError.
    handler_order = 0

    def http_response(self, request, response):
        limited = False
        graphql = urllib.parse.urlsplit(request.full_url).path == "/graphql"
        if (response.status == 403 or (graphql and response.status == 200)) \
                and response.headers.get("X-RateLimit-Remaining") == "0":
            # Classify once, in memory, and replay the same bytes to urllib's error handling and api().
            import io
            try:
                raw = response.read()
            except Exception:  # noqa: BLE001  # cq: broad-except optional classification cannot change the API status
                if response.status == 200:
                    raise  # as api()'s own read of the body would
                raw = None
            if raw is not None:
                buffered = urllib.response.addinfourl(io.BytesIO(raw), response.headers, request.full_url, response.status)
                buffered.msg = response.msg
                response.close()
                response = buffered
                limited = gh_call_limited(response.status, raw, graphql)
        if limited:
            gh_call_record(response.status, request.full_url, response.headers, limited=True)
        else:
            gh_call_record(response.status, request.full_url, response.headers)
        return response

    https_response = http_response


def _gh_urlopen(request, timeout):
    """Keep urlopen's configured handlers, with observation confined to this request and its redirects."""
    import copy
    base = urllib.request._opener
    if base is None:
        base = urllib.request.build_opener()
        urllib.request.install_opener(base)  # the same lazy default, including cached proxies, as urlopen
    opener = urllib.request.OpenerDirector()
    opener.addheaders = base.addheaders[:]
    for handler in base.handlers:
        if getattr(request, "repo_page", False) and isinstance(handler, urllib.request.HTTPRedirectHandler):
            continue  # a transferred repo's destination has not passed the caller's fence
        # Each handler's parent must be this opener for redirects; leave the shared opener untouched.
        opener.add_handler(copy.copy(handler))
    opener.add_handler(_GhReplyObserver())
    return opener.open(request, timeout=timeout)


def _page_link(headers, default=""):
    """Repeated Link fields form one list, including when a 304 updates the kept continuation."""
    values = headers.get_all("Link") if hasattr(headers, "get_all") else [headers.get("Link")]
    values = [v for v in values or [] if v is not None]
    return ", ".join(values) if values else default


def api_page(path, tok, timeout, deadline=None):
    """One repo GET without redirects, returning (status, body, Link), including on a cached 304."""
    page = {}
    status, body = api("GET", path, tok=tok, timeout=timeout, _page=page, _deadline=deadline)
    return status, body, page.get("link", "")


def api(method, path, body=None, tok=None, timeout=15, _plain=False, _page=None, _deadline=None):
    """One request. Returns (status, decoded JSON or None); status 0 means it never got an
    answer (no token, offline, timeout). A GET of an open repo is conditional on its last
    answer's ETag (gh-etag): a 304 comes back as 200 with the kept body, free of the rate limit. A POST
    that speaks goes out as the machine account where this host holds its login and the machine may push to the
    repo (machine-voice); one the machine is refused or rate-limited (401, 403, 404, 429: nothing was posted) goes out once more as it would have before."""
    if not _plain:
        voice = _voice_route(method, path, tok)
        if voice:
            st, got = api(method, path, body, voice, timeout, _plain=True, _deadline=_deadline)
            if st not in (401, 403, 404, 429):
                return st, got
    tok = tok or token()
    if not tok:
        return 0, None
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json",
               "Content-Type": "application/json", "User-Agent": "atlas-hooks"}
    f = _etag_file(path, tok) if method == "GET" and body is None else None
    kept = _etag_read(f) if f and not _plain else None   # _plain: no condition sent, the fresh 200 still kept
    if _page is not None and kept and not isinstance(kept.get("link"), str):
        kept = None  # older or ordinary GET: unknown continuation and redirect history
    if kept:
        headers["If-None-Match"] = kept["etag"]
    req = urllib.request.Request(API + path, data=data, method=method, headers=headers)
    req.repo_page = _page is not None
    try:
        if _deadline is not None:
            # Cache and registry lookups may outlive the caller's wait; retries share its original deadline.
            timeout = min(timeout, _deadline - time.monotonic())
            if timeout <= 0:
                return 0, None
        with _gh_urlopen(req, timeout) as r:
            if getattr(r, "url", req.full_url) != req.full_url:
                if _page is not None:
                    return 0, None
                f = None  # the destination cannot borrow the original repo's cache eligibility
            if _page is not None:
                _page["link"] = _page_link(r.headers)
            raw = r.read()
            got = json.loads(raw) if raw else None   # a body that does not parse is never kept
            etag = r.headers.get("ETag") if f and r.status == 200 and getattr(r, "headers", None) else None
            if etag and _ETAG_TAG.fullmatch(etag):
                _etag_write(f, etag, raw, _page["link"] if _page is not None else None)
            elif f and kept:
                with contextlib.suppress(OSError):
                    os.remove(f)   # an answer with no usable ETag leaves nothing to be conditional on
            return r.status, got
    except urllib.error.HTTPError as e:
        if e.code == 304 and kept:
            try:
                got = json.loads(kept["body"]) if kept["body"] else None
                if _page is not None:
                    _page["link"] = _page_link(e.headers, kept["link"]) if e.headers else kept["link"]
                    if _page["link"] != kept["link"]:
                        _etag_write(f, kept["etag"], kept["body"].encode("utf-8"), _page["link"])
                with contextlib.suppress(OSError):
                    os.utime(f)   # still current: the prune keeps it
                return 200, got
            except (ValueError, TypeError):
                pass
            # a kept body that does not parse: dropped, and asked once more with no cache at all, whether or not
            # the drop worked (a folder this caller cannot write would otherwise send the same ETag again)
            with contextlib.suppress(OSError):
                os.remove(f)
            return api(method, path, body, tok, timeout, _plain=True, _page=_page, _deadline=_deadline)
        try:
            return e.code, json.loads(e.read() or b"null")
        except Exception:
            return e.code, None
    except Exception:
        return 0, None


def find_pr(slug, branch, tok=None):
    """The open pull request for this head branch, or None."""
    owner = slug.split("/")[0]
    st, prs = api("GET", f"/repos/{slug}/pulls?state=open&per_page=5&head="
                         f"{owner}:{urllib.parse.quote(branch, safe='')}", tok=tok)
    return prs[0] if st == 200 and prs else None


def merged_pr(slug, branch, sha, tok=None):
    """The merged pull request whose head was this branch at exactly `sha`, or None: GitHub's
    word that this tip launched, whatever main has done to its files since — the proof sync.py's
    worktree pass falls back on when the files have moved on (D4, 2026-09-25)."""
    owner = slug.split("/")[0]
    st, prs = api("GET", f"/repos/{slug}/pulls?state=closed&per_page=10&head="
                         f"{owner}:{urllib.parse.quote(branch, safe='')}", tok=tok)
    if st != 200 or not isinstance(prs, list):
        return None
    return next((p for p in prs if p.get("merged_at") and (p.get("head") or {}).get("sha") == sha), None)


def landed_pr(slug, branch, tok=None, base=None, timeout=5):
    """The merged pull request from this head branch, at any sha, while none from it is open; else
    None, and None on any GitHub failure. merged_pr's sibling for a branch that may have moved on
    since: checkpoint.py's publish() asks it before pushing, because a session in a spent worktree
    pushed a landed branch's checkpoint history back and opened a stale WIP PR (regatta#171 after
    #169, 2026-10-25). An open PR wins: a branch someone reopened work on is live again. Only PRs
    whose head.ref is this branch count (as read_merged_pr checks), and with `base` only those
    into it: a PR merged into another claude/* branch never reached main. The short timeout keeps
    the Stop and SessionEnd hooks inside their budgets."""
    owner = slug.split("/")[0]
    st, prs = api("GET", f"/repos/{slug}/pulls?state=all&per_page=10&head="
                         f"{owner}:{urllib.parse.quote(branch, safe='')}", tok=tok, timeout=timeout)
    if st != 200 or not isinstance(prs, list):
        return None
    prs = [p for p in prs if isinstance(p, dict) and (p.get("head") or {}).get("ref") == branch]
    if any(p.get("state") == "open" for p in prs):
        return None
    return next((p for p in prs if p.get("merged_at")
                 and (base is None or (p.get("base") or {}).get("ref") == base)), None)


# The line open_pr puts in the body of a PR it had to open as a non-draft, and ready_pr's cue
# that the `hold` beside it is open_pr's own and not the owner's brake. Its "land" stays through
# the rename (the overlay's wharf-rename design): open PRs on GitHub carry this text and ready_pr
# and the overlay's `pr` find it as exact text inside the body, so a new word needs a reader of both first.
HOLD_NOTE = ("GitHub refused this pull request as a draft (HTTP 422), so it was opened ready and "
             "labelled `hold` instead: automerge must not land a branch nobody curated. "
             "`bin/pr ready` takes the label off.")
CI_HOLD_NOTE = ("Build CI labelled this pull request `hold` to keep automerge off. "
                "`bin/pr ready` takes this label off after curation.")
HOLD_NOTES = (HOLD_NOTE, CI_HOLD_NOTE)
# The keel's no on the PR itself (helm-board-ux S5): `pr ready` writes it for a launch the keel held (`merge: no`) and
# carries it through every later `pr ready`, so a board land from any worktree on any host reads it and refuses, where
# the launch's own record sits in one worktree's git dir. An HTML comment: GitHub shows the body without it.
KEEL_NO_NOTE = "<!-- regatta: the keel said merge: no; a board land never merges this PR -->"


def open_pr(slug, branch, base, title, body, tok=None, plain=False):
    """Open a pull request, as a draft where the plan allows it (it does on this one: the
    first hook-opened PR, on 2026-09-22, came back `draft: true`), falling back to
    a plain one on 422; the caller's `WIP:` title carries the meaning either way. Returns
    the PR dict or None.

    A non-draft PR from a `claude/*` branch is what automerge.yml arms in a repo that has it
    (docs/record/ci-automerge-rollout-2026-10-06.md), so the fallback labels it `hold`, says so in its
    body (HOLD_NOTE) and marks the dict `_held`: such a PR never launches itself, and ready_pr —
    the curation step — takes the label off again. The label is made first (POST
    /repos/{slug}/labels; 422 is "already exists"), not left to the issues endpoint. Best
    effort: a label that could not be added leaves the PR as GitHub made it. And it arrives a
    moment after `opened`, so the workflow may arm first and disarm on `labeled` — safe only
    while main requires a check, which holds the armed PR until that run has disarmed it.
    Another team's repo (merge_theirs) gets no `hold` of ours, so there a refused draft opens nothing: a checkpoint's
    `WIP:` branch would stand ready. PLAIN is `pr ready`'s word, which has read the branch, for the plain PR all the same."""
    guest = merge_theirs(slug)[0]
    for draft in (True, False):
        if not draft and guest and not plain:
            return None
        if not draft and not guest:
            api("POST", f"/repos/{slug}/labels", HOLD, tok=tok)  # 201 made, 422 already there
        st, pr = api("POST", f"/repos/{slug}/pulls", {"title": title, "head": branch, "base": base,
                                                     "body": body if draft or guest else f"{body}\n\n{HOLD_NOTE}",
                                                     "draft": draft}, tok=tok)
        if st == 201:
            if not draft and not guest and isinstance(pr, dict) and pr.get("number"):
                lst, _ = api("POST", f"/repos/{slug}/issues/{pr['number']}/labels",
                             {"labels": [HOLD["name"]]}, tok=tok)
                pr["_held"] = lst == 200
            return pr
        if st != 422:
            return None
    return None


def ready_pr(pr, tok=None):
    """Take a draft PR out of draft. REST has no field for it; this is the one GraphQL call.
    Returns True when the PR is no longer a draft. A PR held by open_pr or build CI (its
    `_held` mark, or a HOLD_NOTES entry in its body) loses that `hold` here, best effort: ready is the
    curated signal the draft would have given, and automerge arms on `unlabeled`. The mark is
    one-shot: the note leaves the body with the label, so a later ready — after the owner labelled
    the PR `hold` themselves — finds no mark and leaves their brake on."""
    slug = ((pr.get("base") or {}).get("repo") or {}).get("full_name")
    body = pr.get("body") or ""
    notes = [note for note in HOLD_NOTES if note in body]
    if slug and (pr.get("_held") or notes):
        st, _ = api("DELETE", f"/repos/{slug}/issues/{pr['number']}/labels/{HOLD['name']}", tok=tok)
        if st in (200, 404) and notes:  # 404: the label never stuck; the mark is spent
            for note in notes:
                body = body.replace(f"\n\n{note}", "").replace(note, "")
            edited = edit_pr(slug, pr["number"], tok, body=body)
            if edited:
                pr["body"] = edited.get("body")
        if st in (200, 404):  # a failed DELETE keeps the mark: the PR stays held, which is safe
            pr["_held"] = False
    if not pr.get("draft"):
        return True
    st, res = api("POST", "/graphql", {
        "query": "mutation($id: ID!) { markPullRequestReadyForReview(input: {pullRequestId: $id})"
                 " { pullRequest { isDraft } } }",
        "variables": {"id": pr["node_id"]}}, tok=tok)
    try:
        return st == 200 and res["data"]["markPullRequestReadyForReview"]["pullRequest"]["isDraft"] is False
    except (KeyError, TypeError):
        return False


def edit_pr(slug, number, tok=None, **fields):
    st, pr = api("PATCH", f"/repos/{slug}/pulls/{number}", fields, tok=tok)
    return pr if st == 200 else None


HEAD_MOVED = "the PR's head moved after the check"   # merge_pr's 409 line; bin/pr merge reads its start


def merge_method(slug, tok=None):
    """(method, None): the merge method merge_pr asks GitHub for, read from the repo's own settings; or
    (None, why) when the repo allows neither method pr merge uses.

    Rebase first, the one method MERGE_POLICY sets (D9), and the call is unchanged wherever rebase is
    allowed. A repo whose owner turned rebase off and merge commits on gets "merge": a squash there had
    cut every branch off main's grafted root (2026-11-26), and an unattended /finish stopped at
    "merge refused" on the rebase PUT. Squash is never chosen, whatever the repo allows, and no setting
    is changed. Settings that will not read (no token, a 404, a token GitHub hides the fields from:
    whether a token without admin sees them was not probed) read as rebase, the old call, so GitHub's
    own refusal still speaks; a rebase known off with merge commits not known on refuses here.

    REST may leave the fields out for a token without admin (a push-only collaborator: the machine account,
    an org repo the owner does not administer, issue [foreign-org-repos] (2); recollection, not probed), so
    a field REST leaves out is read from GraphQL's rebaseMergeAllowed / mergeCommitAllowed /
    squashMergeAllowed, which read access sees."""
    st, repo = api("GET", f"/repos/{slug}", tok=tok)
    repo = dict(repo) if st == 200 and isinstance(repo, dict) else {}
    keys = {"allow_rebase_merge": "rebaseMergeAllowed", "allow_merge_commit": "mergeCommitAllowed",
            "allow_squash_merge": "squashMergeAllowed"}
    if any(not isinstance(repo.get(k), bool) for k in keys):
        owner, _, name = slug.partition("/")
        gst, res = api("POST", "/graphql", {
            "query": "query($o: String!, $n: String!) { repository(owner: $o, name: $n)"
                     " { rebaseMergeAllowed mergeCommitAllowed squashMergeAllowed } }",
            "variables": {"o": owner, "n": name}}, tok=tok)
        try:
            gql = res["data"]["repository"] if gst == 200 else {}
        except (KeyError, TypeError):
            gql = {}
        for k, g in keys.items():
            if not isinstance(repo.get(k), bool) and isinstance((gql or {}).get(g), bool):
                repo[k] = gql[g]
    if repo.get("allow_rebase_merge") is not False:
        return "rebase", None
    if repo.get("allow_merge_commit") is True:
        return "merge", None
    names = (("allow_rebase_merge", "rebase"), ("allow_merge_commit", "merge commits"),
             ("allow_squash_merge", "squash"))
    allowed = [name for key, name in names if repo.get(key) is True]
    unread = [name for key, name in names if not isinstance(repo.get(key), bool)]
    says = "allows " + (", ".join(allowed) + " only" if allowed else "no merge method")
    if unread:
        says = "has rebase off" + (f", allows {', '.join(allowed)}" if allowed else "") + \
            f", {' and '.join(unread)} unreadable"
    return None, (f"{slug} {says}; pr merge rebases or makes a merge commit and never squashes "
                  f"— nothing merged, the repo's settings left as they are")


def merge_pr(slug, number, tok=None, sha=None, method=None):
    """Merge by `method`, or by merge_method's pick from the repo's settings when none is given
    (rebase wherever it is allowed, D9; merge commits where only they are). Returns (ok, message);
    a repo that allows neither is refused with merge_method's line, nothing PUT.

    With `sha` (the head the check judged) GitHub merges that head or nothing: a push after the
    check answers 409, returned as a HEAD_MOVED line that stops the landing, never a retry
    (docs/queue-no-eat-2026-11-16.md R11: a host back after losing its claim must not get its
    older head merged, nor a newer one merged unchecked)."""
    if why := merge_theirs_why(slug):
        return False, why
    if not method:
        method, why = merge_method(slug, tok)
        if not method:
            return False, why
    body = {"merge_method": method}
    if sha:
        body["sha"] = sha
    st, res = api("PUT", f"/repos/{slug}/pulls/{number}/merge", body, tok=tok)
    msg = (res if isinstance(res, dict) else {}).get("message", f"HTTP {st}")
    if st == 409 and sha:
        # A 409 is read back, never assumed: GitHub answers 409 for more than a moved head (a merge
        # already under way, a base modified meanwhile). Merged → merged; HEAD_MOVED only when the
        # PR's head is no longer `sha`; anything else is an ordinary refusal the caller reads back.
        gst, cur = api("GET", f"/repos/{slug}/pulls/{number}", tok=tok)
        cur = cur if gst == 200 and isinstance(cur, dict) else {}
        if cur.get("merged_at"):
            return True, f"merged (read back after HTTP 409: {msg})"
        now = (cur.get("head") or {}).get("sha")
        if now and now != sha:
            return False, (f"{HEAD_MOVED}: GitHub refused to merge {sha[:8]}, the head is now {now[:8]} "
                           f"(HTTP 409: {msg}); the landing stops here, nothing merged")
    return st == 200, msg


AUTOMERGE_WAIT = 180  # s: a `check` takes about a minute; three is a slow runner, not a stuck one
AUTOMERGE_GRACE = 60  # s: PR readied → automerge.yml's run has armed it (it starts in seconds)


def required_contexts(slug, base, tok=None):
    """The status contexts the base's protection requires (["check"] on a workflow repo); [] when none
    or unreadable (no protection, or a token the rule is hidden from)."""
    st, body = api("GET", f"/repos/{slug}/branches/{base}/protection/required_status_checks", tok=tok)
    if st != 200 or not isinstance(body, dict):
        return []
    return [c for c in body.get("contexts") or [] if isinstance(c, str)]


def check_state(slug, sha, contexts, tok=None):
    """("success" | "failure" | "pending", why) for the newest non-skipped check run of each required
    context on sha. A skipped run is a draft's (check.yml skips drafts, and GitHub counts it as passed:
    automerge.yml's comment); it answers nothing. No run or status yet is pending, but unreported rather
    than running. A context with no check run is read from the commit's statuses: check-linux on GitHub
    Actions posts the legacy protected name `ci/circleci: check-linux` through the Statuses API.
    The name is URL-encoded:
    the space in it made the request invalid, and an unreadable answer reads as pending forever."""
    for ctx in contexts:
        q = urllib.parse.quote(ctx, safe="")
        st, body = api("GET", f"/repos/{slug}/commits/{sha}/check-runs?check_name={q}&per_page=20", tok=tok)
        runs = (body.get("check_runs") if st == 200 and isinstance(body, dict) else None) or []
        run = next((r for r in runs if isinstance(r, dict) and r.get("conclusion") != "skipped"), None)
        if run is None:
            state = commit_status(slug, sha, ctx, tok)
            if state == "success":
                continue
            if state in ("failure", "error"):
                return "failure", f"the required check `{ctx}` ended {state} on {sha[:8]}"
            if state is None:
                share = "; check-linux (GitHub Actions) reports this protected context" if ctx == "ci/circleci: check-linux" else ""
                return "pending", f"the required check `{ctx}` has not been reported on {sha[:8]}{share}"
            return "pending", f"the required check `{ctx}` is still running on {sha[:8]}"
        if run.get("status") != "completed":
            return "pending", f"the required check `{ctx}` is still running on {sha[:8]}"
        if run.get("conclusion") not in ("success", "neutral"):
            return "failure", f"the required check `{ctx}` ended {run.get('conclusion')} on {sha[:8]}"
    return "success", ""


def commit_status(slug, sha, ctx, tok=None):
    """The newest state ("success" | "failure" | "error" | "pending") of status context `ctx` on sha, or
    None when it has reported nothing (or the answer is unreadable). The combined status lists the
    newest status per context."""
    st, body = api("GET", f"/repos/{slug}/commits/{sha}/status?per_page=100", tok=tok)
    statuses = (body.get("statuses") if st == 200 and isinstance(body, dict) else None) or []
    return next((s.get("state") for s in statuses if isinstance(s, dict) and s.get("context") == ctx), None)


def _refused_wait(slug, number, tok, refused, waited, wait, poll, sleep):
    """merge_pr_waiting's road for a repo that allows neither rebase nor merge commits: nothing is PUT,
    the PR is read until it merges (the owner's own method) or reads as not armed, up to `wait` s.

    Its own budget, as the PUT road's read-back has: a check that passed on the check loop's last poll
    leaves `waited` at `wait`, and an armed auto-merge needs a poll to land. Only a read that answered
    says "not armed"; a failed one (a timeout, a 5xx) polls again. Returns (ok, message)."""
    polled = 0
    while True:
        st, cur = api("GET", f"/repos/{slug}/pulls/{number}", tok=tok)
        read = st == 200 and isinstance(cur, dict)
        cur = cur if read else {}
        if cur.get("merged_at"):
            how = "by its auto-merge" if cur.get("auto_merge") or waited or polled else "(read back)"
            return True, f"merged {how}; {refused.split(';')[0]}"
        if (read and not cur.get("auto_merge")) or polled >= wait:
            return False, refused
        sleep(poll)
        polled += poll


# GitHub's words on a hosted job it never gave a runner. 2026-11-28 17:56 PT, every hosted job on the account:
# "The job was not started because recent account payments have failed or your spending limit needs to be increased".
NOT_STARTED_RE = re.compile(r"job was not started|account payments have failed|spending limit needs", re.I)
QUEUED = ("queued", "waiting", "pending", "requested")
HOSTED_LABEL_RE = re.compile(r"^(ubuntu|macos|windows)-[\w.-]+$", re.I)


def job_not_started(job, annotations=(), queue_bound=None, now=None):
    """Why an Actions job (the jobs API's object) never ran on a runner, or "" when it ran, runs, or may yet run.

    A completed `failure` with no steps is one GitHub never started when it has no runner or carries GitHub's
    not-started annotation: a billing stop concludes `failure`, so every reader of its check run saw a red no
    test made (hosted-ci-never-blocks, 2026-11-29). A job that ran has its "Set up job" step at least, so a red
    with steps stays red. With `queue_bound` (seconds), a job still queued that long, no runner on it, on labels
    that all name a GitHub-hosted image (`ubuntu-latest`), is one too: GitHub's hosted pool gives a job a runner in seconds, while a
    self-hosted queue is our own runners' capacity and is waited for."""
    if not isinstance(job, dict):
        return ""
    runner = job.get("runner_name") or job.get("runner_id")
    if job.get("status") == "completed":
        if job.get("conclusion") not in ("failure", "startup_failure") or job.get("steps"):
            return ""
        said = next((str(a.get("message") or "").strip() for a in annotations or ()
                     if isinstance(a, dict) and NOT_STARTED_RE.search(str(a.get("message") or ""))), "")
        if said:
            return said.splitlines()[0][:200]
        return "" if runner else "the job has no steps and no runner"
    if queue_bound is None or job.get("status") not in QUEUED or runner:
        return ""
    # hosted only when every label names a GitHub-hosted image, ci-provider's HOSTED_IMAGE: a label list without
    # `self-hosted` (`[macOS, box]`) is a runner Mac's lane there, and its queue is waited for (the finish review)
    labels = [str(x) for x in job.get("labels") or []]
    if not labels or not all(HOSTED_LABEL_RE.match(x) for x in labels):
        return ""
    import datetime
    try:
        made = datetime.datetime.fromisoformat(str(job.get("created_at")).replace("Z", "+00:00")).timestamp()
    except (TypeError, ValueError):
        return ""
    waited = (time.time() if now is None else now) - made
    if waited < queue_bound:
        return ""
    return "queued %d min with no runner taking it" % (waited // 60)


def _run_created_ts(run):
    import datetime
    try:
        return datetime.datetime.fromisoformat(str(run.get("created_at") or "").replace("Z", "+00:00")).timestamp()
    except (TypeError, ValueError):
        return 0.0


def _automerge_run_state(slug, number, head, branch, tok=None):
    """(state, detail) for the newest non-skipped automerge.yml run at HEAD:
    ('pending', status), ('completed', conclusion), ('none', ''), or ('unread', '')."""
    q = urllib.parse.urlencode({"head_sha": head, "per_page": 100})
    st, body = api("GET", f"/repos/{slug}/actions/workflows/automerge.yml/runs?{q}", tok=tok)
    if st != 200 or not isinstance(body, dict) or not isinstance(body.get("workflow_runs"), list):
        return "unread", ""
    runs = [
        r for r in body["workflow_runs"]
        if isinstance(r, dict)
        and (not r.get("head_sha") or r.get("head_sha") == head)
        and (not branch or not r.get("head_branch") or r.get("head_branch") == branch)
        and r.get("conclusion") != "skipped"
        and (not r.get("pull_requests") or not number
             or any(isinstance(x, dict) and x.get("number") == number for x in r["pull_requests"]))
    ]
    if not runs:
        return "none", ""

    def _rank(r):
        try:
            rid = int(r.get("id") or 0)
        except (TypeError, ValueError):
            rid = 0
        return _run_created_ts(r), rid

    run = max(runs, key=_rank)
    status = str(run.get("status") or "")
    if status != "completed":
        return "pending", status or "pending"
    return "completed", str(run.get("conclusion") or "completed")


def _pending_check_message(why, cur, waited, automerge=False, slug=None, number=None, head=None, tok=None, read=True):
    """A pending merge's next action, using the last PR read and automerge.yml's run state."""
    labels = {lbl.get("name") for lbl in cur.get("labels") or [] if isinstance(lbl, dict)}
    if "has not been reported" in why:
        if "`ci/circleci: check-linux`" in why and HOLD["name"] in labels and CI_ASKED["name"] not in labels:
            why += "; the Linux share skipped a held PR without `ci-asked`"
        return f"{why} after {waited} s; run `check <worktree> --ci --ci-full` to ask for the required checks"
    if cur.get("auto_merge"):
        return f"{why} after {waited} s; automerge (armed) lands it when the check passes"
    if not read:
        return f"{why} after {waited} s; auto-merge state unread"
    if not automerge:
        return f"{why} after {waited} s; auto-merge is not armed"
    if cur.get("draft"):
        return f"{why} after {waited} s; automerge is not armed (PR is a draft) and will not land it"
    held = next((n for n in (HOLD["name"], "lander-hold") if n in labels), None)
    if held:
        return f"{why} after {waited} s; automerge is not armed (PR carries `{held}`) and will not land it"
    if cur.get("mergeable") is False or cur.get("mergeable_state") == "dirty":
        # merge_pr_waiting's own loop reads these as "nothing will arm or merge it": GitHub lands no conflict
        return (f"{why} after {waited} s; automerge will not land it (the PR conflicts with its base); "
                "rebase, push and run `pr merge` again")
    branch = (cur.get("head") or {}).get("ref")
    state, detail = _automerge_run_state(slug, number, head, branch, tok=tok) if slug and head else ("unread", "")
    if state == "pending":
        # a run still going promises nothing: it may yet exit "not armed" (no check.yml run), so the line says so
        return (f"{why} after {waited} s; automerge.yml is {detail} and should arm or merge it when the check "
                "passes; if it does not, run `pr merge` again")
    if state == "completed" and detail == "success" and slug and number:
        # automerge.yml's success at an open, unheld PR is almost always "armed": the last PR read may have come
        # just before the arming, so read the PR once more before saying anything
        st, again = api("GET", f"/repos/{slug}/pulls/{number}", tok=tok)
        if st != 200 or not isinstance(again, dict):
            return f"{why} after {waited} s; automerge.yml's run concluded success; auto-merge state unread"
        if again.get("merged_at"):
            return f"{why} after {waited} s; the PR reads merged since: run `pr merge` again to settle it"
        if again.get("auto_merge"):
            return f"{why} after {waited} s; automerge (armed) lands it when the check passes"
        return (f"{why} after {waited} s; automerge.yml's run concluded success but auto-merge does not read as "
                "armed; run `pr merge` again once it passes")
    if state == "completed":
        # "concluded", never "ended ": pr's deferred road reads "ended " as a required check's failure
        return (f"{why} after {waited} s; automerge is not armed (automerge.yml's run concluded {detail}); "
                "run `pr merge` again once it passes")
    if state == "none":
        return (f"{why} after {waited} s; automerge is not armed (no automerge.yml run at this head); "
                "run `pr merge` again once it passes")
    return f"{why} after {waited} s; automerge is not armed yet (automerge.yml state unread)"


def merge_pr_waiting(slug, number, tok=None, automerge=False, wait=AUTOMERGE_WAIT, poll=10, sleep=None,
                     head=None, contexts=None, before_put=None):
    """merge_pr, with a refusal read back before it counts — bin/pr merge's and sparks'.

    With `head` (the PR's head sha) and `contexts` (required_contexts of the base), nothing is merged
    until every required check has passed on that head: an admin's token (the laptop's) is not refused
    by the protection, so without this the merge landed before CI ran (two PRs on 2026-10-23; the
    check-scope landing review). A failed check refuses at once; a pending one is polled every `poll`
    s up to `wait` s, a merge automerge made meanwhile counted, and then refused with "still running"
    and what automerge.yml is doing at that head (`_pending_check_message`: armed, a run that should arm
    it, not armed and why, a conflict, or unread), so the caller reports a landing only where that line
    promises one (the check takes 40–90 min on a loaded runner, past what a session's one call may wait).
    An unreported check stays pending too, but the refusal asks for CI, explaining a held PR's skipped Linux share without promising a merge.

    A repo with automerge.yml and a required `check`: a token that is no admin (a machine account's) is
    refused while the check runs, and automerge launches the PR when it passes, about a minute
    later (docs/record/ci-automerge-rollout-2026-10-06.md). So on a refusal this polls the PR every
    `poll` s, up to `wait` s, while GitHub says auto-merge is armed, and a merge it finds is the
    answer. With `automerge` (the caller read automerge.yml on the base) it also waits up to
    AUTOMERGE_GRACE for the arming itself: the caller has just readied the PR, and the
    workflow's run takes some seconds to start. A PR that is not armed first gets one retry
    after 5 s — GitHub computes mergeability lazily (sparks' old retry: verify, then retry
    once). A PR that is not armed and cannot be — a draft, `mergeable` False or
    `mergeable_state` "dirty" (a conflict), or labelled `hold` — ends the wait at the first
    read, retry and grace skipped; a `hold` that disarms an armed PR ends it too. With `head`, every
    merge PUT passes it as `sha`, so a push between the check and the merge is GitHub's 409, which
    ends the wait at once with merge_pr's HEAD_MOVED line (R11). Returns (ok, message), the message on
    a failure being the first refusal's. The merge method is merge_method's, read once before any wait.
    `before_put`, when given, is called once the wait ends, just before the PUT: a non-empty line it returns refuses
    the merge with that line (pr merge's local road re-reads the check runs its posted pass stands in for, which the
    wait cannot watch: hosted-ci-never-blocks' landing review, round 2).

    A repo that allows neither rebase nor merge commits is never PUT to: the PR lands only by its owner's own method, so a
    merge read back counts, an armed auto-merge is waited for as above (the owner's `--auto --squash`), and a PR neither
    merged nor armed is refused at once with merge_method's line. A failed read of the PR polls again, inside its wait."""
    if why := merge_theirs_why(slug):
        return False, why
    sleep = sleep or time.sleep
    method, refused = merge_method(slug, tok)
    waited = 0
    if head and contexts:
        while True:
            state, why = check_state(slug, head, contexts, tok)
            if state == "success":
                break
            if state == "failure":
                return False, why
            st, cur = api("GET", f"/repos/{slug}/pulls/{number}", tok=tok)
            read = st == 200 and isinstance(cur, dict)
            cur = cur if read else {}
            if cur.get("merged_at"):
                return True, "merged by automerge once its check passed"
            if refused and read and not cur.get("auto_merge"):
                return False, refused   # a failed read is no "not armed": poll again
            if waited >= wait:
                if refused and not read:
                    return False, refused   # the last read failed: never the line that promises automerge
                return False, _pending_check_message(why, cur, waited, automerge=automerge, slug=slug,
                                                     number=number, head=head, tok=tok, read=read)
            sleep(poll)
            waited += poll
    if refused:
        return _refused_wait(slug, number, tok, refused, waited, wait, poll, sleep)
    if before_put is not None:
        why = before_put()
        if why:
            return False, why
    ok, msg = merge_pr(slug, number, tok, sha=head, method=method)
    if ok or msg.startswith(HEAD_MOVED):
        return ok, msg   # a 409: the head the check judged is gone, so no read-back, no retry
    first, waited, retried, armed = msg, 0, False, False
    while True:
        st, cur = api("GET", f"/repos/{slug}/pulls/{number}", tok=tok)
        cur = cur if st == 200 and isinstance(cur, dict) else {}
        if cur.get("merged_at"):
            how = "by automerge once its check passed" if armed or cur.get("auto_merge") else "(read back)"
            return True, f"merged {how} (first refused: {first})"
        if cur.get("state") == "closed" or waited >= wait:
            break
        if cur.get("auto_merge"):
            armed = True
        else:
            # Nothing will arm or merge it: a draft, a conflict (mergeable is null while GitHub
            # still computes it, False once it knows), or a `hold` — stop now, not after the grace
            labels = {(l or {}).get("name") for l in cur.get("labels") or []}
            if cur.get("draft") or cur.get("mergeable") is False or cur.get("mergeable_state") == "dirty" \
                    or HOLD["name"] in labels:
                break
            if not retried:
                sleep(5)
                waited, retried = waited + 5, True
                ok, msg = merge_pr(slug, number, tok, sha=head, method=method)
                if ok or msg.startswith(HEAD_MOVED):
                    return ok, msg
                continue
            if armed or not automerge or waited >= AUTOMERGE_GRACE:
                break  # disarmed (a `hold`), or never armed: nothing is coming
        sleep(poll)
        waited += poll
    return False, first


# ---- CI and automerge settings on GitHub (docs/record/ci-automerge-rollout-2026-10-06.md, D4) --------------
#
# A repo carrying templates/code/.github on its main needs three things only the owner's token
# sets: allow_auto_merge (with the merge policy: .github/repo-settings.json), main protected with
# the `check` context required (.github/main-protection.json), and a `hold` label, automerge's
# brake. One helper, so bin/repos --github and bin/github-repo cannot drift apart.
CHECK_YML = ".github/workflows/check.yml"
AUTOMERGE_YML = ".github/workflows/automerge.yml"
# automerge.yml's two reads of `lander-hold` (stuck-ships S5): the payload's HOLD, and the live re-read before
# arming — regatta's jq form or the template's grep form — each matched by its own shape on a line that is no
# comment or echo. Shared by wharf-runs' autofinish-run and wharf's bin/repos and bin/github-repo (lander-hold-reads).
AUTOMERGE_READS = re.compile(r"contains\(\s*github\.event\.pull_request\.labels\.\*\.name\s*,\s*'lander-hold'\s*\)")
AUTOMERGE_LIVE_READS = re.compile(r"""\.name\?\s*==\s*"lander-hold"|grep\s+-qxE\s+'(?:hold\|lander-hold|lander-hold\|hold)'""")
CIRCLECI_CONFIG = ".circleci/config.yml"
CIRCLECI_PREFIX = "ci/circleci: "
REPO_SETTINGS = ".github/repo-settings.json"
MAIN_PROTECTION = ".github/main-protection.json"
HOLD = {"name": "hold", "color": "B60205", "description": "automerge stays off while set"}
CI_ASKED = {"name": "ci-asked", "color": "0E8A16", "description": "check asked for CI on a held PR"}


def reads_lander_hold(text):
    """True when automerge.yml's TEXT reads `lander-hold` in both of its reads."""
    code = "\n".join(l for l in (text or "").splitlines() if not re.match(r"\s*(?:#|echo\b)", l))
    return bool(AUTOMERGE_READS.search(code) and AUTOMERGE_LIVE_READS.search(code))


def contents_reader(slug, ref, tok=None):
    """read(path) -> the file's text on `ref` as GitHub has it, or None (absent or unreadable)."""
    def read(path):
        st, res = api("GET", f"/repos/{slug}/contents/{urllib.parse.quote(path)}"
                             f"?ref={urllib.parse.quote(ref, safe='')}", tok=tok)
        read.status = st  # writes_main_in_place tells an absent file (404) from an unreadable one
        if st != 200 or not isinstance(res, dict) or res.get("encoding") != "base64":
            return None
        try:
            return base64.b64decode(res.get("content") or "").decode()
        except (ValueError, UnicodeDecodeError):
            return None

    def tree(entry):
        """The files `ref` tracks at or under `entry`, from one recursive trees read, or None when it does not
        read (any status but 200, a truncated listing): in_place_ignored's judge of a .gitignore with a negation."""
        if "t" not in seen:
            st, res = api("GET", f"/repos/{slug}/git/trees/{urllib.parse.quote(ref, safe='')}?recursive=1", tok=tok)
            ok = st == 200 and isinstance(res, dict) and not res.get("truncated") and isinstance(res.get("tree"), list)
            seen["t"] = [t.get("path") for t in res["tree"] if isinstance(t, dict) and t.get("type") != "tree"
                         and isinstance(t.get("path"), str)] if ok else None
        e = entry.strip("/")
        return None if seen["t"] is None else [f for f in seen["t"] if f == e or f.startswith(e + "/")]
    seen = {}
    read.tree = tree
    return read


def _json_file(read, path):
    try:
        v = json.loads(read(path) or "null")
    except ValueError:
        return None
    return v if isinstance(v, dict) else None


def _contexts(prot):
    rsc = (prot or {}).get("required_status_checks") or {}
    names = list(rsc.get("contexts") or []) or [c.get("context") for c in rsc.get("checks") or []]
    return sorted(n for n in names if n)


def ci_settings(slug, read, tok=None, apply=False, knowledge=False, repo=None):
    """The three settings against the files on the repo's main; with `apply`, set what differs.
    `read(path)` gives a file on that main (contents_reader, or git on a just-pushed main);
    `repo` is GET /repos/{slug} when the caller has it. Returns (bad, text): how many things are
    off or failed, and one phrase for the caller's line ("" for a repo with no automerge.yml).
    A 403 or 404 is reported in the text, never raised.

    Refusals, whatever `apply` says:
      - a knowledge repo is never given automerge (D2: check only — its reviewed PR path keeps
        the review as the gate); one with automerge.yml or allow_auto_merge is reported;
      - no protection without check.yml on main, nor one naming a context no job in check.yml
        has (job key or `name:`): a required check nothing reports holds every PR forever;
      - no protection from a main-protection.json that is unreadable or requires no check, and
        no allow_auto_merge then: automerge with no required check launches a ready PR at once,
        unchecked (gh's isImmediatelyMergeable). The `hold` label, the brake, is still made;
      - allow_auto_merge only once protection reads back right;
      - main requiring no check while automerge.yml is there is its own HAZARD in the text, and
        `apply` turns allow_auto_merge off then (2026-10-07)."""
    if repo is None:
        st, repo = api("GET", f"/repos/{slug}", tok=tok)
        if st != 200 or not isinstance(repo, dict):
            return 1, f"ci settings unreadable (HTTP {st})"
    has_am = read(AUTOMERGE_YML) is not None
    if knowledge:
        found = [w for w, on in (("automerge.yml on main", has_am),
                                 ("allow_auto_merge on", repo.get("allow_auto_merge"))) if on]
        return (1, "ci: " + ", ".join(found) + " — knowledge repo, D2: check only; not applied") if found else (0, "")
    if not has_am:
        return 0, ""
    want_repo = _json_file(read, REPO_SETTINGS)
    want_prot = _json_file(read, MAIN_PROTECTION)
    has_check = read(CHECK_YML) is not None
    branch = repo.get("default_branch") or "main"
    prot_path = f"/repos/{slug}/branches/{urllib.parse.quote(branch, safe='')}/protection"
    off, failed, done = [], [], []
    if want_repo is None:
        failed.append(f"no readable {Path(REPO_SETTINGS).name} on main")

    st, _ = api("GET", f"/repos/{slug}/labels/{HOLD['name']}", tok=tok)
    if st == 404 and apply:
        st, _ = api("POST", f"/repos/{slug}/labels", HOLD, tok=tok)
        (done if st == 201 else failed).append("hold label" + ("" if st == 201 else f" (HTTP {st})"))
    elif st != 200:
        off.append("no hold label" if st == 404 else f"labels unreadable (HTTP {st})")

    pst, cur = api("GET", prot_path, tok=tok)
    have_ctx = _contexts(cur) if pst == 200 else None  # None: not known (unreadable)
    if pst == 404:
        have_ctx = []
    want_ctx = _contexts(want_prot)
    jobs = _job_names(read(CHECK_YML)) if has_check else set()
    # CircleCI reports a job as `ci/circleci: <job>` (the CI split's check-linux, 2026-10-27)
    circle = {f"{CIRCLECI_PREFIX}{j}" for j in _job_names(read(CIRCLECI_CONFIG))}
    unknown = [c for c in want_ctx if not _is_job(c, jobs) and c not in circle]
    prot_ok = bool(want_ctx) and have_ctx == want_ctx
    repo_off = {k: v for k, v in (want_repo or {}).items() if repo.get(k) != v}
    # Anything that makes the protection in the file unsafe to apply. Each would leave main
    # requiring a check nothing reports (every PR held forever) or requiring none (automerge
    # launches a ready PR unchecked), so neither protection nor allow_auto_merge goes on.
    block = ("no check.yml on main" if not has_check else
             f"no readable {Path(MAIN_PROTECTION).name}" if want_prot is None else
             f"{Path(MAIN_PROTECTION).name} requires no check" if not want_ctx else
             f"{Path(MAIN_PROTECTION).name} requires {unknown}, a name no job in check.yml has" if unknown else None)

    if block:
        failed.append(f"{block}: protection and allow_auto_merge not "
                      + ("applied" if apply else "applicable"))
        prot_ok = False  # even protection matching the file is no ground for allow_auto_merge
    elif not prot_ok:
        why = (f"{branch} unprotected" if pst == 404 else f"{branch} requires {have_ctx or 'no check'}"
               if pst == 200 else f"protection unreadable (HTTP {pst})")
        if apply and pst in (200, 404):
            st, res = api("PUT", prot_path, want_prot, tok=tok)
            if st == 200 and _contexts(res) == want_ctx:
                done.append(f"{branch} requires {want_ctx}")
                prot_ok, have_ctx = True, want_ctx
            else:
                failed.append(f"protection (HTTP {st})")
        else:
            (failed if apply else off).append(why)

    # The live hazard: automerge.yml on main and no required check — a ready claude/* PR launches at
    # once, unchecked. allow_auto_merge off narrows it (no armed auto-merge), but gh merges a
    # PR it finds already mergeable directly, so the real brakes are protection and `hold`.
    hazard = []
    if have_ctx == [] and not prot_ok:
        if repo.get("allow_auto_merge") and apply:
            st, res = api("PATCH", f"/repos/{slug}", {"allow_auto_merge": False}, tok=tok)
            if st == 200 and (res or {}).get("allow_auto_merge") is False:
                done.append("allow_auto_merge turned off (main requires no check)")
                repo = dict(repo, allow_auto_merge=False)
            else:
                failed.append(f"allow_auto_merge left on (HTTP {st})")
        hazard.append(f"{branch} requires no check while automerge.yml is on main"
                      + (" and allow_auto_merge is on" if repo.get("allow_auto_merge") else "")
                      + " — a ready claude/* PR launches unchecked; label open ones `hold`")
        repo_off = {k: v for k, v in (want_repo or {}).items() if repo.get(k) != v}
    if repo_off and apply and prot_ok and want_repo is not None:
        st, res = api("PATCH", f"/repos/{slug}", want_repo, tok=tok)
        still = [k for k, v in want_repo.items() if st != 200 or (res or {}).get(k) != v]
        if still:
            failed.append(f"settings (HTTP {st}): " + ", ".join(still))
        else:
            done.append(", ".join(f"{k}={v}" for k, v in repo_off.items()))
    elif repo_off and apply:
        failed.append("settings left off until protection holds: " + ", ".join(repo_off))
    elif repo_off:
        off.append(", ".join(f"{k}={repo.get(k)}" for k in repo_off))
    return len(hazard) + len(off) + len(failed), _ci_text(off, failed, done, hazard)


# What every repo's main gets when nothing else protects it (the owner, 2026-11-17: main protected
# by default, not only where automerge/CI is). A pull request is required but no review and no
# check, so a repo without CI can still land its own PRs; admins are not enforced (the owner's
# bypass stays, as everywhere); no force-push, no deletion.
BASELINE_PROTECTION = {
    "required_status_checks": None,
    "enforce_admins": False,
    "required_pull_request_reviews": {"required_approving_review_count": 0},
    "restrictions": None,
    "allow_force_pushes": False,
    "allow_deletions": False,
}


def _baseline_holds(prot):
    """A GET .../protection answer that has the baseline's three guards: a PR required, and
    force-push and deletion off (GitHub spells those two `{"enabled": false}`)."""
    if not isinstance(prot, dict) or not prot.get("required_pull_request_reviews"):
        return False
    return not any((prot.get(k) or {}).get("enabled") for k in ("allow_force_pushes", "allow_deletions"))


def in_place_verdict(conf):
    """Whether a workflow object (main's .claude/workflow.json, or a registry entry's `workflow`
    overlay) lists `in_place` paths, read as every other reader reads them (checkpoint's
    in_place_entries: a list of non-empty strings, "/" stripped). True or False, or None when the
    key is there but does not read: not a list, or a non-empty list of which nothing survives. A
    malformed opt-in is neither side's, so it is reported and fixed rather than guessed."""
    if not isinstance(conf, dict):
        return None
    if "in_place" not in conf:
        return False
    entries = conf["in_place"]
    if not isinstance(entries, list):
        return None
    kept = [e.strip("/") for e in entries
            if isinstance(e, str) and e.strip("/") and e.strip("/") not in (".", "..")]
    return True if kept else (False if not entries else None)


def writes_main_in_place(read):
    """Whether main's .claude/workflow.json lists `in_place` paths: a repo whose records are written
    and pushed on main itself (a knowledge repo's records, 2026-11-17), where a protected main would
    refuse the pushing account unless it is an admin. True or False, or None when it cannot be told:
    a read that failed (a reader's `status` other than 404, as contents_reader records it), a file
    that does not parse, or an `in_place` that does not read (in_place_verdict). A reader with no
    `status` is trusted that None means absent; github-repo's reader of the main it just pushed sets one.
    None never reads as False: it narrows what --apply may do, so it fails closed. Entries main's
    root .gitignore ignores do not count (in_place_ignored); a .gitignore that does not read is None."""
    return main_in_place(read)[0]


def main_in_place(read, overlay=None):
    """writes_main_in_place's verdict and where it came from: (verdict, "workflow.json") from main's
    tracked file, or (verdict, "repos.json") from the registry's `workflow` overlay, which sync.py
    writes into clones untracked (so GitHub's main never shows it) only where it applies it:
    `checkpoint: true`, no workflow.json tracked on main and no .claude/no-workflow there
    (sync.py's overlay_workflow). One read of each file, every failed one None (never False), and
    the overlay's entries judged against main's .gitignore as the tracked file's are."""
    src = "workflow.json"
    text = read(".claude/workflow.json")
    if text is None:
        if getattr(read, "status", 404) != 404:
            return None, src
        if not (isinstance(overlay, dict) and overlay.get("checkpoint") is True):
            return False, src
        src = "repos.json"
        if read(".claude/no-workflow") is not None:
            return False, src
        if getattr(read, "status", 404) != 404:
            return None, src
        conf = overlay
    else:
        try:
            conf = json.loads(text)
        except ValueError:
            return None, src
    return _in_place_judged(read, conf), src


def _in_place_judged(read, conf):
    verdict = in_place_verdict(conf)
    if verdict is not True:
        return verdict
    # An entry main's own root .gitignore ignores is never committed on main: a scope's knowledge
    # home keeps memory/ and dreams/ in place but ignored and runs the plain PR workflow (the owner,
    # 2026-10-31; `pr route` judges it the same way), so its main is protected like any other.
    ignore = read(".gitignore")
    if ignore is None and getattr(read, "status", 404) != 404:
        return None
    entries = [e.strip("/") for e in conf["in_place"]
               if isinstance(e, str) and e.strip("/") and e.strip("/") not in (".", "..")]
    return bool(entries) and not set(entries) <= in_place_ignored(ignore or "", entries,
                                                                  tree=getattr(read, "tree", None))


def in_place_ignored(gitignore, entries, tree=None):
    """The entries a root .gitignore's text ignores, judged by git in a scratch repo that holds
    only that file (never a checkout's info/exclude or a global excludes file), by paths under
    each entry as `pr`'s base_ignores judges an entry with nothing tracked. An entry counts as
    ignored only when every probe is (a file `x`, a dotted name, a nested file): a pattern that
    happens to match one probe's name (`x`, `?`, `*.md`) is no ignored entry. A .gitignore with a
    negation rule could keep a record committed on main that no probe names, so there the entry
    is judged against the tree as `pr`'s base_ignores judges it: `tree(entry)` (a reader's
    `tree`: the files main tracks under it, None when that does not read) must list only files
    the .gitignore ignores (220labs' `!.env.example`, evolve-in-place-followups 2026-11-29: it had
    read every such home as writing main in place). With a negation and no tree, or a tree that
    does not read, the entry is not ignored. Any failure of git ignores none."""
    if not gitignore.strip():
        return set()
    negated = any(ln.lstrip().startswith("!") for ln in gitignore.splitlines())
    if negated and tree is None:
        return set()
    listed = {}
    if negated:
        for e in entries:
            try:
                files = tree(e)
            except Exception:  # noqa: BLE001  # cq: broad-except a reader that fails lists nothing
                files = None
            if isinstance(files, list) and all(isinstance(f, str) and f for f in files):
                listed[e] = files
    import tempfile
    try:
        with tempfile.TemporaryDirectory() as d:
            subprocess.run(["git", "init", "-q", "--template=", d], capture_output=True, timeout=30, check=True)
            Path(d, ".gitignore").write_text(gitignore)
            paths = [e + p for e in entries for p in IN_PLACE_PROBES] + [f for fs in listed.values() for f in fs]
            got = set(subprocess.run(["git", "-C", d, "-c", "core.excludesFile=/dev/null", "check-ignore",
                                      "--no-index", "--stdin", "-z"], input="\0".join(paths) + "\0",
                                     capture_output=True, text=True, timeout=30).stdout.split("\0"))
    except (OSError, subprocess.SubprocessError):
        return set()
    return {e for e in entries if all(e + p in got for p in IN_PLACE_PROBES)
            and (not negated or (e in listed and all(f in got for f in listed[e])))}


# in_place_ignored's probe names under an entry: distinct enough that no one pattern for a file
# name matches them all, while an ignored folder (`memory/`, `memory`, `/memory/*`) ignores each
IN_PLACE_PROBES = ("/x", "/regatta-probe.md", "/regatta-probe/f.json")


def baseline_protection(slug, branch="main", tok=None, apply=False, knowledge=False, in_place=False,
                        in_place_from="workflow.json"):
    """Every repo's default branch protected, whatever CI it has. Returns (bad, text): 0 and "" for
    a branch that already has protection, else how it stands, for the caller's line.

    Never overwrites or loosens: protection that exists (HTTP 200) is left as it is, so the
    automerge path's required `check` (ci_settings, which runs first) survives. Only an
    unprotected branch (404) is touched, and only with `apply`:
      - a knowledge repo is reported, never applied, and not counted bad (D2, as ci_settings: a
        knowledge repo pushes its own main), whatever the protection read answered;
      - so is a repo that writes main in place (`in_place` in its workflow.json, writes_main_in_place);
        `in_place=None` (its workflow.json unreadable) is reported, never applied, and counted bad;
        `in_place_from` names the source the line says (main_in_place's: workflow.json or repos.json);
      - a 404 is checked against the branch itself: a token without admin rights gets 404 for a
        protected branch too, and so does a branch a repository ruleset alone protects (both read
        as protected, not counted bad, never applied), and so does a missing branch;
      - a 403 (an org's private repo on GitHub Free refuses protection, 2026-10-18) is reported
        in the text, not raised, and counts as bad: the pre-push guard is main's only protection;
      - the PUT is read back, and the text says what failed rather than that it was sent."""
    quoted = urllib.parse.quote(branch, safe='')
    path = f"/repos/{slug}/branches/{quoted}/protection"
    st, cur = api("GET", path, tok=tok)
    if st == 200:
        return 0, ""
    bst, bres = None, None
    if st == 404:
        # A 404 is also what a token without admin rights gets for a protected branch (ci-provider's
        # logbook #6), what a branch that does not exist gets, and what a branch protected by a
        # repository ruleset alone gets: the branch's own `protected` field, which any reader may
        # see, says which. A ruleset sets it, and leaves `protection.enabled` false (probed
        # unauthenticated 2026-11-25 on three large public repos: each read
        # `protected: true`, `protection.enabled: false`, and a `pull_request` rule in
        # /rules/branches/<default>), so such a main is left as it stands, never given classic
        # protection on top. Read before the exempt return, so an exempt repo is not called
        # unprotected from the 404 alone.
        bst, bres = api("GET", f"/repos/{slug}/branches/{quoted}", tok=tok)
        if bst == 200 and isinstance(bres, dict) and bres.get("protected"):
            if (bres.get("protection") or {}).get("enabled") is False:
                return 0, f"{branch} protected by a ruleset (no branch protection rule; the baseline adds none)"
            return 0, f"{branch} protected (its rules need an admin token to read)"
    branch_read = bst == 200 and isinstance(bres, dict)
    # The exempt repos are never written and never counted bad, whatever the read said.
    if knowledge or in_place:
        why = "knowledge repo, D2" if knowledge else f"writes main in place ({in_place_from} in_place)"
        state = ("unprotected" if branch_read else "not found on GitHub" if bst == 404 else
                 f"protection unread (HTTP {st})" if bst is None else
                 f"protection unread (HTTP 404; the branch reads HTTP {bst})")
        return 0, f"{branch} {state} — {why}: not applied"
    if st == 403:
        return 1, (f"{branch} protection refused (HTTP 403: " +
                   f"{(cur or {}).get('message') or 'plan does not allow it'}) — the pre-push guard is its only protection")
    if st != 404:
        return 1, f"{branch} protection unreadable (HTTP {st})"
    if bst == 404:
        return 1, f"{branch} not found on GitHub (HTTP 404) — nothing to protect"
    if not branch_read:
        return 1, f"{branch} protection unreadable (HTTP 404; the branch reads HTTP {bst})"
    if in_place is None:
        return 1, f"{branch} unprotected — {in_place_from} unreadable, in_place unknown: not applied"
    if not apply:
        return 1, f"{branch} unprotected — repos --github --apply"
    st, res = api("PUT", path, BASELINE_PROTECTION, tok=tok)
    if st not in (200, 201):
        return 1, f"{branch} NOT protected (HTTP {st}: {(res or {}).get('message') or 'refused'})"
    st, cur = api("GET", path, tok=tok)
    if st != 200 or not _baseline_holds(cur):
        back = ("still unprotected (HTTP 404)" if st == 404 else
                f"unreadable (HTTP {st})" if st != 200 else "without the baseline")
        return 1, f"{branch} NOT protected: PUT accepted but protection reads back {back}"
    return 0, f"{branch} protected (baseline: PR required, no force-push/deletion)"


def _job_names(text):
    """The job keys and job `name:` values in a workflow's text — what a required context can
    be. Stdlib only, so not a YAML parser: jobs at two spaces under a top-level `jobs:`, their
    `name:` at four, as templates/code/.github/workflows/check.yml and every copy writes them."""
    # A job with a literal `name:` reports under that name only, so its key is not a context then.
    jobs, in_jobs, key = {}, False, None
    for line in (text or "").splitlines():
        if line.lstrip().startswith("#"):
            continue  # a comment, even at column 0, neither opens nor closes a block
        if re.match(r"\S", line):
            in_jobs = line.split("#")[0].strip() == "jobs:"
            continue
        if not in_jobs:
            continue
        m = re.match(r"^  ([A-Za-z0-9_.-]+):\s*(#.*)?$", line)
        if m:
            key = m.group(1)
            jobs[key] = key
            continue
        m = re.match(r"""^    name:\s*(['"]?)(.+?)\1\s*(#.*)?$""", line)
        if m and key:
            jobs[key] = m.group(2)
    return {n for n in jobs.values() if "${{" not in n} | {k for k, n in jobs.items() if "${{" in n}


def _is_job(context, jobs):
    """A context GitHub reports for one of these jobs: its name, or a matrix leg `<name> (<value>)`."""
    return context in jobs or any(context.startswith(f"{j} (") for j in jobs)


def _ci_text(off, failed, done, hazard=()):
    lead = ["HAZARD: " + "; ".join(hazard)] if hazard else []
    if not off and not failed and not hazard:
        return ("ci settings set: " + ", ".join(done)) if done else "ci settings ok"
    parts = lead + (["set: " + ", ".join(done)] if done else []) + \
        (["NOT set: " + "; ".join(failed)] if failed else []) + \
        (["DIFFER: " + ", ".join(off) + " — repos --github --apply"] if off else [])
    return "ci settings " + " · ".join(parts)


# ---- the one-writer lock (rules/git-workflow.md, "One writer per worktree") ------------------------
#
# <git dir>/claude/owner.json, written here only, so its fields cannot drift between
# checkpoint.py (claim) and bin/pickup (next, open's take-over). Fields: session, branch, seen
# (epoch), and `handover` (epoch) once `pickup next` handed the worktree to a fresh tab.
# branches.py reads OWNER_TTL from here; sync.py keeps a copy (it imports this module lazily).
OWNER_FILE = "owner.json"
OWNER_HEAD_FILE = "owner-head.json"   # the last owner's HEAD before release, bound to its session and branch
OWNER_TTL = 2 * 3600  # an owner idle this long has gone; the next writer takes over


def read_owner(state):
    """The lock in this state dir as a dict, or None (no lock, or unreadable)."""
    try:
        lock = json.loads((Path(state) / OWNER_FILE).read_text())
    except (OSError, ValueError):
        return None
    return lock if isinstance(lock, dict) else None


@contextlib.contextmanager
def owner_locked(state):
    """Serialize claims, replacements and conditional removal on a file that survives changes of owner."""
    Path(state).mkdir(parents=True, exist_ok=True)
    with (Path(state) / "owner.lock").open("a") as guard:
        fcntl.flock(guard, fcntl.LOCK_EX)
        yield


def write_owner(state, session, branch, handover=None, seen=None, handover_by=None, *, locked=False):
    """Take the lock for `session`, seen now (or at `seen`); `handover` keeps or sets the hand-over mark, and
    `handover_by` who made it (`dispatch`: a typed dispatch handed the worktree to its run, which no prompt there
    takes back for OWNER_TTL from the hand-over: checkpoint).
    Through a temp file and a rename, so a reader never sees a half-written lock (read as none,
    that would let claim() overwrite it). The one helper here that raises: a lock that could not
    be written must not pass for taken."""
    import time
    lock = {"session": session, "branch": branch, "seen": time.time() if seen is None else seen}
    if handover:
        lock["handover"] = handover
        if handover_by:
            lock["handover_by"] = handover_by
    with contextlib.nullcontext() if locked else owner_locked(state):
        tmp = Path(state) / f".{OWNER_FILE}.{os.getpid()}"
        tmp.write_text(json.dumps(lock))
        os.replace(tmp, Path(state) / OWNER_FILE)
    return lock


def hand_over_lock(state, session, branch=None):
    """Mark the lock in STATE handed over when it names SESSION and carries no mark yet, as `pickup next`
    marks it for the tab it opens: a put of a branch whose worktree this session holds (dispatch's every road,
    helm's `ask answer`) hands it to the run that starts there, whose first write takes it (checkpoint's
    held_by_other). SESSION's own later writes keep the mark; a prompt typed there withdraws it (checkpoint's
    claim). A lock naming another session, one marked already, or none: untouched, None. Else the lock written.
    Its `seen` is kept, as take_back_lock keeps it: a mark and its undo leave a stale lock stale, so a refused put
    never turns a lock that held nobody out into a fresh one that holds every run out for OWNER_TTL (round 2's review).
    Raises as write_owner does: a mark that could not be written must not pass for made."""
    import time
    lock = read_owner(state) if session else None
    if not lock or lock.get("session") != session or lock.get("handover"):
        return None
    return write_owner(state, session, lock.get("branch") or branch, handover=time.time(), seen=lock.get("seen"))


def take_back_lock(state, session, branch=None):
    """Undo hand_over_lock after a put that was refused: no run comes, and the worktree stays SESSION's.
    Only a lock still naming SESSION with a mark is rewritten; one another session took meanwhile is left.
    True when it took it back. Never raises: a mark left on a refused put costs SESSION nothing, as its own
    writes keep the lock."""
    try:
        lock = read_owner(state) if session else None
        if lock and lock.get("session") == session and lock.get("handover"):
            write_owner(state, session, lock.get("branch") or branch, seen=lock.get("seen"))
            return True
    except OSError:
        pass
    return False


def save_owner_head(state, session, branch, head):
    """Keep HEAD while this session still owns the branch. A failed capture leaves no new proof."""
    owner = read_owner(state)
    if (not owner or owner.get("session") != session or owner.get("branch") != branch
            or not isinstance(head, str) or not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", head)):
        return False
    try:
        path = Path(state) / OWNER_HEAD_FILE
        tmp = path.with_name(".%s.%d" % (OWNER_HEAD_FILE, os.getpid()))
        tmp.write_text(json.dumps({"session": session, "branch": branch, "head": head}))
        os.replace(tmp, path)
        return True
    except OSError:
        return False


def read_owner_head(state, session, branch):
    """The HEAD captured under this session's ownership, else unknown. Never sample today's HEAD here."""
    try:
        row = json.loads((Path(state) / OWNER_HEAD_FILE).read_text())
    except (OSError, ValueError):
        return None
    if (isinstance(row, dict) and row.get("session") == session and row.get("branch") == branch
            and isinstance(row.get("head"), str) and re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", row["head"])):
        return row["head"]
    return None


# ---- the /move marker (docs/record/teleport-design-2026-10-02.md, E4) ----------------------------
#
# `teleported.json` in a worktree's state dir (.git/worktrees/<name>/claude/, beside the
# lock): this branch's conversation went on somewhere else, so the session left here must not
# keep writing. A file and not a record in the old transcript: appending to a running
# session's own transcript is what the auto-mode classifier refused on 2026-09-29. Written by
# `pickup move` (E2/E3); read by checkpoint.py (denies writes, never commits or pushes),
# sync.py (never commits or pushes what is left) and pickup list/show. Fields: to, session,
# from_session, at (epoch), branch, pending (true: committed and pushed for a move the target
# has not made yet).
MOVED_FILE = "teleported.json"


def moved(state):
    """The marker in this state dir as a dict, or None (no marker, or unreadable)."""
    try:
        m = json.loads((Path(state) / MOVED_FILE).read_text())
    except (OSError, ValueError):
        return None
    return m if isinstance(m, dict) else None


def _clock(at):
    """03:45 today, 2026-10-01 03:45 otherwise; '?' without a time."""
    import time
    try:
        t = time.localtime(float(at))
    except (TypeError, ValueError, OverflowError, OSError):  # OSError: an epoch in ns, say
        return "?"
    return time.strftime("%H:%M" if t[:3] == time.localtime()[:3] else "%Y-%m-%d %H:%M", t)


def moved_line(m, when=None):
    """`moved to studio (session 65046969, at 03:45)` / `waiting for laptop (prepared at
    03:45)` — `when` replaces the `at …` part (pickup passes its own `2 h ago`)."""
    to = m.get("to") or "?"
    when = when or f"at {_clock(m.get('at'))}"
    if m.get("pending"):
        return f"waiting for {to} (prepared {when})"
    sid = str(m.get("session") or "")[:8]
    return f"moved to {to} (" + (f"session {sid}, " if sid else "") + f"{when})"


# ssh runs laptop → the other Mac only (design D2): the laptop types every leg. Its host name is
# config (`REGATTA_LAPTOP`, else `<config>/regatta/laptop`), never a literal here.
LAPTOP = os.environ.get("REGATTA_LAPTOP") or config_line("regatta/laptop") or "laptop"


def _laptops():
    """Every laptop, lower-case, the primary first (docs/two-laptops-2026-11-19.md): `REGATTA_LAPTOPS`
    (comma-separated; empty reads as unset, as REGATTA_LAPTOP's), else `<config>/regatta/laptops`, one per
    line; LAPTOP is always one of them, last when the list lacks it. Without either, (LAPTOP,): one laptop,
    as before the key."""
    global LAPTOPS_UNREAD
    env = os.environ.get("REGATTA_LAPTOPS") or None
    if env is not None:
        names = env.split(",")
    else:
        lines, why = config_read("regatta/laptops")
        LAPTOPS_UNREAD = bool(why)   # there, but it does not read: primary_laptop() names nobody
        names = lines or []
    out = []
    for n in [*names, LAPTOP]:
        n = n.strip().lower()
        if n and n not in out:
            out.append(n)
    return tuple(out)


LAPTOPS_UNREAD = False
# `regatta/laptop` is this Mac's laptop (its own name on a laptop); LAPTOPS is the set another Mac asks
# "is that host a laptop?" of, and its first the one owner where only one laptop may act.
LAPTOPS = _laptops()


def is_laptop(host):
    """HOST is one of the owner's laptops (any case)."""
    return bool(host) and str(host).strip().lower() in LAPTOPS


def primary_laptop():
    """The laptop that acts where exactly one may (`pr stuck`'s owner of a repo in no yard). None when
    `regatta/laptops` is there but does not read: each laptop would name itself, so nobody acts (the
    narrowing-key trap: a key present but unread narrows to nothing)."""
    return LAPTOPS[0] if LAPTOPS and not LAPTOPS_UNREAD else None


def moved_reason(m, branch=None):
    """The one line a marked worktree answers every write and every prompt with. It names the
    way back (R7 of the design), typed where it can run: the laptop starts both directions
    between the Macs (D2), the cloud is pulled from wherever this is."""
    to = m.get("to") or "?"
    topic = re.sub(r"^claude/(?:[^/]+/)?(?:\d{4}-\d{2}-\d{2}-)?", "",
                   branch or str(m.get("branch") or "")) or "<topic>"
    when = _clock(m.get("at"))
    sid = str(m.get("session") or "")[:8]
    here = host_name()
    if m.get("pending"):
        step = (f"On {to}: /move --from-{here} '{topic}'" if is_laptop(to) and not is_laptop(here) else
                f"Once {to} answers: /move --to-{to} here")
        return f"⇢ this branch is waiting to move to {to}: committed and pushed at {when}. {step}. Writes here are refused."
    back = (f"or /move --from-{to} '{topic}' to bring it back" if to == "cloud" or is_laptop(here) else
            f"or on {to if is_laptop(to) else LAPTOP}: /move --to-home sends it back")
    return (f"⇢ this branch moved to {to} at {when}" + (f" (session {sid})" if sid else "")
            + f". Work there, {back}. Writes here are refused.")


# ---- a session's successful hand-off to another machine (the owner, 2026-10-08) ----------------
#
# One file per session that handed its work to another machine and saw it take: `pickup move --to
# HOST` once the session there is proved running, `dispatch --on HOST` once HOST scheduled the run.
# Keyed by the session left behind, which has nothing more to do — "they just sit around doing
# nothing. As long as it succeeded, I don't need to see it." dispatch-rc tidy closes its Terminal
# window, and a run's watcher ends it, once it has gone idle after the hand-off. Unlike the /move
# marker it is per session, not per worktree: a move from main writes no marker, and a dispatch
# --on hands off a run, not the branch. Fields: to, what (move|dispatch), target, at (epoch).
HANDOFFS = os.path.join(os.path.expanduser("~"), "Library", "Caches", "run-seed", "handoffs")


def handed_off(sid, to, what, target=""):
    """Record that session SID handed its work to TO. Never raises: a hand-off that succeeded is
    not undone by a cache it could not write — the window just stays, as before."""
    if not sid:
        return
    try:
        os.makedirs(HANDOFFS, exist_ok=True)
        tmp = os.path.join(HANDOFFS, f".{sid}.{os.getpid()}")
        with open(tmp, "w") as f:
            json.dump({"to": to, "what": what, "target": target, "at": int(time.time())}, f)
        os.replace(tmp, os.path.join(HANDOFFS, f"{sid}.json"))
        # a record older than a day can never match again (dispatch-rc HANDOFF_TURN is minutes): drop it
        for name in os.listdir(HANDOFFS):
            p = os.path.join(HANDOFFS, name)
            if time.time() - os.path.getmtime(p) > 86400:
                os.remove(p)
    except OSError:
        pass


def handoff(sid):
    """SID's hand-off record, or None — None too when its `at` is not a number."""
    try:
        with open(os.path.join(HANDOFFS, f"{sid}.json")) as f:
            h = json.load(f)
        if isinstance(h, dict):
            h["at"] = float(h.get("at") or 0)
            return h
    except (OSError, ValueError, TypeError):
        pass
    return None


# ---- closing lines (orchestration proposal A1/A2, 2026-10-04) --------------------------
# The fixed upper-case last lines that tell the owner — and code (bin/session_status.py for pickup and bench/sessions, the
# board) — how a session ended without anyone reading the reply. Each skill states its own
# line; this table is what `bin/paste-paths --stop-hook` holds a reply to (`ending`), so a new
# line goes here and in its skill in the same change. `done`: the session's job is over. `waiting`: only the owner can move
# it on, and the line says what (the house rules, "How to talk"). `pending`: the session waits on
# something it started or watches itself — a reviewer, the check, a PR it polls — and carries on
# by itself; the owner has nothing to do (the owner, 2026-10-20: the WAITING line said "nothing to do
# yet; the reviewers are running" and still read as an ask). An ask under it is blocked
# (keel's bin/paste-paths, two_waits_findings). `idle`: nothing goes on and nothing is owed — a plain
# answer, a look that changed nothing; the owner may close it or ask more (the owner, 2026-10-29, the
# second closing-line correction that day: an answer ended WAITING FOR YOU with nothing owed). Work
# that landed ends on its skill's done line instead.
# Each line opens by addressing the owner (OWNER_NAME upper-cased, then ", "), or on its first word
# with no owner configured; a skill states its line in the addressed form, so every pattern
# below starts with _TO.
# Before the address, one mark per state, so a panel of sessions reads at a glance (the owner,
# 2026-10-29): ✅ closeable — a done line or WAITING FOR NOTHING; ⏳ work goes on without the owner —
# WAITING FOR SOMETHING, the hand-over, the lander, RELAYED; 🛑 the owner owes the next move — WAITING FOR YOU.
# The constants and CLOSING stay unmarked: bare() drops a leading mark, so every reader compares as
# before, and keel's Stop lint (mark_findings) holds a reply to the mark its kind names. A producer
# that prints a line for a session to end on prints `marked(kind, line)`.
MARKS = {"done": "✅", "idle": "✅", "pending": "⏳", "handed": "⏳", "lander": "⏳", "relayed": "⏳", "waiting": "🛑"}
# Any leading pictograph run, and the space after it — not only MARKS, so a wrong mark is read as one, and
# a missing space still strips (the lint names it): without it the line read as no closing line at all.
_MARK_RE = re.compile("^([\u2190-\u2bff\U0001F000-\U0001FAFF\ufe0f\u200d]+)([*_`]*[ \t]*)")   # "**🛑** " too


def mark_for(line):
    """The mark a closing line opens with: its kind's, or 🛑 for a done line that leaves the owner a step."""
    kind = closing_kind(line)
    return MARKS["waiting"] if kind == "done" and _OWNER_STEP_RE.match(bare(line)) else MARKS.get(kind)


def marked(kind, line):
    """`line` with its kind's mark in front."""
    return f"{MARKS[kind]} {line}" if kind in MARKS else line
ADDRESS = OWNER_NAME.replace("’", "'").upper() + ", " if OWNER_NAME else ""   # straight apostrophes, as bare() reads a line
_TO = re.escape(ADDRESS)
FINISH_LINES = (ADDRESS + "IT'S FINE — THIS SESSION IS REALLY DONE. YOU HAVEN'T FORGOTTEN ANYTHING.",
                ADDRESS + "THIS SESSION IS DONE — BUT READ THE NOTE ABOVE BEFORE YOU CLOSE IT.")
WAITING_PREFIX = ADDRESS + "THIS SESSION IS WAITING FOR YOU — "
PENDING_PREFIX = ADDRESS + "THIS SESSION IS WAITING FOR SOMETHING — "
IDLE_PREFIX = ADDRESS + "THIS SESSION IS WAITING FOR NOTHING — "
# `handed`: a dispatched yolo or dnd run, or a `default` one started with the landing switch on (task-shape S3), hands its landing to dispatch's launch (wharf-runs' yolo_launch,
# autofinish-run) — a WAITING FOR SOMETHING line, since the work goes on without the owner, but its own
# kind, so that dispatch launches on it, dispatch-rc ends the run at once, and helm raises a launch that
# never started instead of retrying the build (yolo-launch review D1-B, 2026-10-25). Before it, two runs on
# 2026-10-24 (b14b-shrink, hookwatch-date) waited on dispatch while dispatch read them as waiting on their
# own work. HANDOVER_LINE is what dispatch's prompt names; HANDED_WHAT also takes the two free forms those
# runs wrote, anchored at the what's start, so a line waiting on something else first ("the reviewers,
# then dispatch's launch") stays pending.
HANDOVER_LINE = PENDING_PREFIX + "dispatch's launch (autofinish-run)"
HANDED_WHAT = (r"(?:[Dd]ispatch's (?:(?:yolo|dnd) )?launch\b|[Dd]ispatch to start the (?:(?:yolo|dnd) )?launch\b"
               r"|autofinish-run\b).*")
# A stopped finish's next move belongs to the lander, not to work this session watches.
# The finish uses this only after `autofinish-run lander armed` succeeds (stuck-ships S7).
# Anchor at the what's start, as handed does: "the reviewers, then the lander's ..." stays pending; and "road: " after
# it, so a plain wait on "the lander's suite, then the reviewers" stays pending too (S7's landing review).
LANDER_PREFIX = PENDING_PREFIX + "the lander's road: "
# /autofinish (autofinish design E6, D7): the session is done and the launcher takes the branch.
# Allowed only when the session's own dry run says `start` — checkpoint.py's Stop checks it
# (autofinish_at_stop) and blocks the reply once otherwise; bin/autofinish lets it skip rule C's
# 40 idle minutes.
# The rename (the overlay's wharf-rename design, M3): the line /autofinish says since its writer step
# (S4), first, beside the one it said before. Every reader takes both until the aliases are dropped
# — a session started before the switch still ends on the old line — and compares with
# `in DECLARED_LINES`, never `== DECLARED_LINE`. Both literals on one line: the rename's map script
# keeps a line holding both words, so a later map run cannot make it (new, new).
DECLARED_LINES = (ADDRESS + "THIS SESSION IS DONE — IT LAUNCHES BY ITSELF.", ADDRESS + "THIS SESSION IS DONE — IT LANDS BY ITSELF.")
DECLARED_LINE = DECLARED_LINES[0]   # the line the overlay's /autofinish skill states, and the fallback quote
CLOSING = (
    ("done", "|".join(re.escape(x) for x in FINISH_LINES)),                       # /finish, /evacuate
    ("done", "|".join(re.escape(x) for x in DECLARED_LINES)),                     # /autofinish
    ("done", _TO + r"THIS WAS ONLY THE PICKUP — CLOSE THIS SESSION\. THE WORK CONTINUES "
             r"(IN THE NEW TAB|IN TERMINAL|IN ITS RUNNING SESSION|IN \S+'S WINDOW)\."),  # /pickup
    ("done", _TO + r"THIS WAS ONLY THE MOVE — CLOSE THIS SESSION\. THE WORK CONTINUES "
             r"(IN THE NEW TAB|IN TERMINAL)\."),                                   # /move --from
    ("done", _TO + r"THIS SESSION MOVED TO \S+ — CLOSE THIS TAB\. THE WORK CONTINUES THERE"
             r"(\.| ONCE YOU START IT: .+)"),                                       # /move --to
    ("done", _TO + r"THIS SESSION IS READY TO MOVE TO \S+ — CLOSE THIS TAB\. .+"),  # /move --prepare
    ("done", _TO + r"THIS SESSION GOES TO THE CLOUD FROM THE NEW TERMINAL WINDOW — .+"),
    ("waiting", _TO + r"THIS SESSION WAITS TO MOVE TO \S+ — .+"),                   # /move, peer away
    ("waiting", re.escape(WAITING_PREFIX) + r"\S.*"),                               # A1: any ask
    ("handed", re.escape(PENDING_PREFIX) + HANDED_WHAT),                            # before pending: its landing is dispatch's
    ("lander", re.escape(LANDER_PREFIX) + r"\S.*"),                                # before pending: the tick owns the next move
    ("pending", re.escape(PENDING_PREFIX) + r"\S.*"),                               # no ask: it carries on by itself
    ("idle", re.escape(IDLE_PREFIX) + r"\S.*"),                                     # no ask, nothing going on: a plain answer
    # session-asks R4: a dispatched run that relayed its ask waits on its skipper, not on the owner
    ("relayed", r"RELAYED TO \S.* — \S.*"),
)
_CLOSING_RE = [(kind, re.compile(f"(?:{rx})$")) for kind, rx in CLOSING]
# A done line that still names a step for the owner elsewhere (a move not proved running, one prepared
# for the laptop, a teleport to answer) takes 🛑: closing the tab is safe, the work still waits on them
# (the landing review, 2026-10-29).
_OWNER_STEP_RE = re.compile(_TO + r"(?:THIS SESSION MOVED TO \S+ — CLOSE THIS TAB\. THE WORK CONTINUES THERE ONCE YOU START IT: "
                            r"|THIS SESSION IS READY TO MOVE TO |THIS SESSION GOES TO THE CLOUD FROM THE NEW TERMINAL WINDOW — )")
# Bold or backticks around the whole line only: one in a bullet or mid-sentence is *quoted*.
_MARKUP_RE = re.compile(r"^[\s*_`]+|[\s*_`]+$")
# What reads as an attempt at one — not any line that addresses the owner (a previewed
# notification is copy).
_OPENER_RE = re.compile(_TO + r"(?:THIS SESSION|THIS WAS|IT'S FINE)\b")
# Fenced code blocks — the one rule for checkpoint.py, branches.py, bin/keel and ending() below
# (memo-lint-fixes, 2026-10-05: three copies closed a ```` fence at an inner ```, and one closed
# a ``` fence at a ~~~). CommonMark's: an opener is three or more backticks or tildes (a backtick
# fence's info string holds no backtick); a closer is the same character, at least as many, and
# nothing after it but spaces, indented at most three spaces deeper than its opener. An opener
# may sit at any indent, unlike CommonMark's three spaces: the docs here nest fences inside list
# items. The closer's limit is relative for the same reason — and it is what keeps an example's
# own "    ```" inside a column-0 ```` ```markdown ```` block from closing it (aurora's dream.md,
# pipeline's generalize skill; review, 2026-10-05).
_FENCE_OPEN_RE = re.compile(r"^(\s*)(`{3,}(?=[^`]*$)|~{3,})")
_FENCE_CLOSE_RE = re.compile(r"^(\s*)(`{3,}|~{3,})\s*$")


def fence_opener(line):
    """The fence string (e.g. "````") when the line could open a fenced block, else None."""
    m = _FENCE_OPEN_RE.match(line)
    return m.group(2) if m else None


def fence_indent(line):
    return len(line) - len(line.lstrip())


def fence_closes(line, opener, indent=0):
    """Does this line close the block `opener` opened at `indent`?"""
    m = _FENCE_CLOSE_RE.match(line)
    return bool(m and m.group(2)[0] == opener[0] and len(m.group(2)) >= len(opener)
                and len(m.group(1)) <= indent + 3)


def fenced(lines):
    """For each line: inside a fenced block, its own fence lines included. A block left open
    runs to the end, as CommonMark has it."""
    out, opener, indent = [], None, 0
    for l in lines:
        if opener is None:
            opener, indent = fence_opener(l), fence_indent(l)
            out.append(opener is not None)
        else:
            out.append(True)
            if fence_closes(l, opener, indent):
                opener = None
    return out


# A closing line may be followed by links only: a reply asking about a doc ends with its edit
# link (the house rules, bin/keel), and that rule came first.
_LINK_RE = re.compile(r"https?://|\]\(")


def bare(line):
    """The line without the markup around it or its leading mark, its typographic apostrophes straight."""
    line = _MARKUP_RE.sub("", (line or "").replace("’", "'"))
    return _MARKUP_RE.sub("", _MARK_RE.sub("", line))


def mark_of(line):
    """The pictograph run that opens a line (markup around it skipped), without U+FE0F; "" for none.
    A run with no space after it comes back with a trailing "|", so it never equals a mark."""
    m = _MARK_RE.match(_MARKUP_RE.sub("", (line or "")))
    return (m.group(1).replace("\ufe0f", "") + ("" if m.group(2).strip("*_`") or m.group(2)[-1:].isspace() else "|")) if m else ""


def closing_kind(line):
    """'done', 'waiting', 'handed', 'lander', 'pending', 'idle', 'relayed' or None for one line of a reply. Markup around it doesn't change what
    it says, so it doesn't change the answer."""
    line = bare(line)
    for kind, rx in _CLOSING_RE:
        if rx.match(line):
            return kind
    return None


def ending(text):
    """How one message ends: (kind, line, problem). `kind` is a CLOSING kind or None for the
    closing line it ends on (link lines after it allowed), `line` that line, bare. `problem` is
    None, ('after', line) — something other than links follows a closing line, a code block
    included — or ('unknown', line): the last line reads as a closing line but is not one."""
    raws = (text or "").splitlines()
    lines = [(raw.strip(), inside) for raw, inside in zip(raws, fenced(raws)) if raw.strip()]
    at = [i for i, (l, inside) in enumerate(lines) if not inside and closing_kind(l)]
    if not at:
        last, inside = lines[-1] if lines else ("", True)
        if not inside and _OPENER_RE.match(bare(last)):
            return None, None, ("unknown", last)
        return None, None, None
    line = lines[at[-1]][0]
    if all(not inside and _LINK_RE.search(l) for l, inside in lines[at[-1] + 1:]):
        return closing_kind(line), bare(line), None
    return None, None, ("after", line)


def ending_mark(text):
    """(want, mark) for the closing line `text` ends on, as ending() reads it: the mark it should open with
    (mark_for) and the one it does (mark_of); (None, "") for none."""
    raws = (text or "").splitlines()
    lines = [raw.strip() for raw, inside in zip(raws, fenced(raws)) if raw.strip() and not inside]
    kind, line, problem = ending(text)
    if not kind:
        return None, ""
    raw = next((l for l in reversed(lines) if closing_kind(l) and bare(l) == line), "")
    return mark_for(line), mark_of(raw)


# session-asks R2 (docs/session-asks-2026-10-09.md): what a skippered run hands the owner past its
# skipper. Every WAITING line counts, bar dispatch's own refusals, which tell a run to end on one
# (bin/dispatch: the chain's depth, the run cap, an account with no room) and say a fact for the
# board, not an ask — and "nothing to do", which asks nothing. A first cut (finding 7 of the
# launch review) counted only lines naming a D-item or a manual step: against 1,015 real WAITING
# lines it caught 374 and let through "the worktree switch needs your approval", "pick option A
# or B", "say go to start the four fixes" (second review, 2026-10-11). So the default flipped;
# the regexes below stay as signals that beat an exemption ("nothing to do but approve D1").
ASK_EXEMPT_RE = re.compile(
    r"the next step waits for (?:a run to end|%s to start it)|weekly reset|\bnothing to do\b"
    % re.escape(OWNER_NAME or "the owner"), re.I)
ASK_DITEM_RE = re.compile(r"\bD\d+\b")
ASK_MANUAL_RE = re.compile(
    r"\b(?:do this now|paste|log(?:s|ged)? ?in(?:to)?|sign(?:s|ed)? ?in|press(?:es)? (?:enter|return)"
    r"|approv\w*|click|tap|run (?:this|these|the (?:line|command)s?)\b|in (?:a|your) terminal"
    r"|(?:to|in) the vault|type (?:in|`))", re.I)
# The heading form only — a line that is the heading, # or ** around it allowed — never a mention
# ("no Do-this-now block is owed") in prose.
DO_THIS_NOW_HEAD_RE = re.compile(r"^[ \t]*(?:#{1,6}[ \t]+|\*\*|__)?do this now\b[^\n]*$", re.I | re.M)


def do_this_now_block(text):
    """True when `text` holds a Do-this-now heading followed by a fenced block before the next
    heading: the paste block a run would hand the owner."""
    lines = (text or "").splitlines()
    inside = fenced(lines)
    for i, l in enumerate(lines):
        if inside[i] or not DO_THIS_NOW_HEAD_RE.match(l):
            continue
        for j in range(i + 1, len(lines)):
            if inside[j] and fence_opener(lines[j]):
                return True
            if not inside[j] and re.match(r"^[ \t]*#{1,6}[ \t]", lines[j]):
                break
    return False


def unrelayed_ask(reply, last=None):
    """What a reply hands the owner that a skippered run must relay instead: 'the WAITING line' when it
    ends on one — unless the line is one of dispatch's refusals or "nothing to do" and names no
    D-item or manual step; 'a Do-this-now step' for a Do-this-now heading with a fenced block
    under it; else None."""
    kind, line, _ = ending(reply if last is None else last)
    if kind == "waiting" and line:
        signal = ASK_DITEM_RE.search(line) or ASK_MANUAL_RE.search(line)
        if signal or not ASK_EXEMPT_RE.search(line):
            return "the WAITING line"
    if do_this_now_block(reply):
        return "a Do-this-now step"
    return None


# Does a reply ask the owner to answer D-items? (the owner, 2026-10-04: "hand me the docs EVERY SINGLE TIME
# you remind me of Dx answers"; 2026-10-07: the hand-over line "should apply to every single
# message that asks for Dx to be answered".) Asking = `➤ Answer:` in the prose (outside fences
# and code spans), or a WAITING closing line that names a D-item outside parentheses — "(D6,
# 2026-10-04)" cites a decided one, the house convention. A reminder in plain prose without a
# WAITING line is left out on purpose: prose cites D-numbers all the time. bin/paste-paths and
# checkpoint.py's answer_link_block both read it: the first owns a reply that asks, the second
# only a turn that wrote D-items without asking, so one Stop never blocks twice for one line.
_NAMES_D_RE = re.compile(r"\bD\d+\b")


def asks_answers(text):
    raws = (text or "").splitlines()
    prose = "\n".join(re.sub(r"`[^`]*`", "", r) for r, inside in zip(raws, fenced(raws)) if not inside)
    if "➤ Answer:" in prose:
        return True
    kind, line, problem = ending(text)
    if problem and problem[0] == "after" and closing_kind(problem[1]) == "waiting":
        kind, line = "waiting", bare(problem[1])  # not last: paste-paths' closing check says so too
    return kind == "waiting" and bool(_NAMES_D_RE.search(re.sub(r"\([^()]*\)", "", line or "")))


# ---- autofinish's files (docs/autofinish-design-2026-10-02.md; the contract: bin/autofinish's header) --
#
# The readers live here because three places say what they hold — checkpoint.py (the prompt
# note, the refused write), sync.py (the session-start line) and bin/repos (the groups) — and
# bin/autofinish writes the ones it owns through the same names. E1's runner writes the run
# record and the log line; nothing here writes either.
AUTOFINISH_RUN = "autofinish.json"   # per worktree, <git dir>/claude/: the run, written by E1
AUTOFINISH_OVERRIDE = "autofinish"   # per worktree, <git dir>/claude/: /autofinish's marker (rule C)
AUTOFINISHED = "autofinished"        # per repo, <common git dir>/claude/: one line per ended run


def autofinish_state_dir():
    """Where this Mac keeps autofinish's own state: `armed`, the tried tips, the sweep lock."""
    return Path(os.environ.get("AUTOFINISH_STATE_DIR") or Path.home() / ".local/state/autofinish")


def _json_object(path):
    try:
        d = json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return None
    return d if isinstance(d, dict) else None


def autofinish_armed():
    """{"by", "ts"} when this Mac's launcher may start runners, else None (disarmed: the default)."""
    return _json_object(autofinish_state_dir() / "armed")


def autofinish_landings():
    """{"by", "ts"} when this Mac's done `default` builds hand their landing to dispatch (the landing
    switch, `autofinish arm --landings`; task-shape S3), else None (off: the default). Apart from
    `armed`: the sweep's switch, which yolo and dnd launches still need."""
    return _json_object(autofinish_state_dir() / "landings")


# bin/autofinish-run's end line, one per ended run in the dated autofinish log, and the reader
# bin/autofinish's launch door counts with: one home for both, so neither re-parses the other's
# prose (widen review, 2026-10-07). Fields: iso, repo, branch, outcome, " gate=<g>" or "",
# " pr=#<n>" or "", session, tip, rule, by, the first line kept, "; <notes>" or "".
RUN_END = "%s run %s %s %s%s%s session=%s tip=%s rule=%s by=%s account=%s — %s%s"
# account= since the account pool (2026-10-08): optional, so the lines before it still count.
# `launched` since the overlay's launcher switched (rename S4), `landed` before; both forever: the
# launch door counts the week's old lines beside the new (the wharf-rename design, M8, risk R2).
RUN_LAUNCHED = re.compile(r"^(\S+) run (\S+) (\S+) (?:landed|launched)(?: gate=\S+)?(?: pr=#\S+)? session=(\S+) tip=\S+ rule=\S+ by=(\S+)(?: account=\S+)? —")
# The old name, for an overlay whose callers still say RUN_LANDED (not RUN_LAUNCHED): the core
# launches first (the overlay's main imports it before its reader step says RUN_LAUNCHED). It goes
# once no overlay caller says RUN_LANDED instead of RUN_LAUNCHED (S8).
RUN_LANDED = RUN_LAUNCHED
# An ended run's outcome that merged its branch (autofinish.json's `outcome`, the `autofinished`
# lines, RUN_END's): `launched` once the overlay's writers switch (S4), `landed` before; every reader
# takes both forever (M7).
LAUNCHED_OUTCOMES = ("launched", "landed")
# The runner's gate for a start refused before any session: nothing ran. `not-launched` until the
# start word changed (2026-10-17); read both forever — old run records and dated logs keep the old
# word. One home for the launcher, its runner and the stall reader.
REFUSED = "refused"
NOT_LAUNCHED = "not-launched"
REFUSED_GATES = (REFUSED, NOT_LAUNCHED)
# autofinish-run's origin-gate refusal (finish-stale-tip): nothing ran, and cold_prompt blocks on it
# rather than let a typed /finish run in its tab on a tip origin moved past.
ORIGIN_RC = 6


# Rule L (the owner, 2026-10-13: "If the code is deployed already, it should be landed ASAP"): a commit
# whose `Deployed:` line says something went live. The line is free text (`yes`, `no`, `<what>`),
# so the values that say nothing is live yet are read as not deployed — no, none, n/a, a dash, and
# the future ones (`on merge`, `after the merge`, `once …`, `when …`, `later`): those were all in
# the repos' history when L was built, and each would have started a launch (review at /finish).
# One home for bin/autofinish and checkpoint.py's Stop, so the two never disagree.
DEPLOYED_LINE = re.compile(r"^Deployed:[ \t]*(.*)$", re.M)
NOT_DEPLOYED = re.compile(r"^[`'\"*_( ]*(?:no|none|nothing|n/?a|not|never|pending|later|tbd|on merge|"
                          r"at merge|after|once|when|will|until)\b|^[`'\"*_ \-—–.]*$", re.I)
L_SINCE = 1791961200  # 2026-10-14 00:00 PDT: rule L launches deploys committed from here on


def deployed(message):
    """The first `Deployed:` value in a commit message that says something went live, or None."""
    for m in DEPLOYED_LINE.finditer(message or ""):
        value = m.group(1).strip()
        if value and not NOT_DEPLOYED.match(value):
            return value
    return None


# The `by` the owner's /autofinish writes into its marker: OWNER_NAME lower-cased, `owner` without one.
OVERRIDE_BY = (OWNER_NAME or "owner").lower()


def autofinish_override(state):
    """Rule C's marker, or None. Anything but a JSON object the owner's /autofinish wrote is no
    override: a stray file must not lift the start rules."""
    m = _json_object(Path(state) / AUTOFINISH_OVERRIDE)
    return m if m and m.get("by") == OVERRIDE_BY else None


def autofinish_run(state):
    """This worktree's run record (bin/autofinish's contract), or None."""
    return _json_object(Path(state) / AUTOFINISH_RUN)


def autofinish_running(state, owner):
    """The run record while its runner still holds this worktree's lock, else None. A record
    whose lock is gone without an `ended` is a runner that died: it is not said to be running."""
    rec = autofinish_run(state)
    if not rec or rec.get("ended") or not owner or not rec.get("session"):
        return None
    return rec if owner.get("session") == rec.get("session") else None


def autofinish_window(rec, branch=None):
    """The runner's name: the record's, else the session name dispatch gives it, `finish-<topic>`."""
    if rec.get("window"):
        return rec["window"]
    topic = re.sub(r"^claude/(?:[^/]+/)?(?:\d{4}-\d{2}-\d{2}-)?", "", branch or "") or "?"
    # the very call dispatch makes of autofinish-run's NAME, so a topic `finish-x` reads finish-x here too
    return session_name("work", f"finish · {topic}", lead=True)


# ---- records moved in from another repo (coding-scope S7; logbook issue moved-trailer-scope) -------
# A commit that moves records in from another repo says so in a trailer, because git cannot follow a move across
# repos: the commit is no birth of the files it adds, so crew-report counts none of them as added that week, the
# decisions corpus reads them undated, and keel dates them by their names. Its form, read here alone:
#
#     Records-moved-from: <source> [-- <path> ...]
#
# Without ` -- ` every file the commit adds moved in (the first form, kept). With it, only the files its paths cover:
# a path covers itself and everything under it (git's literal pathspec, so `docs/` and `docs` are one), and a path
# written `:!<path>` (or `:^<path>`, git's exclude shorthand) takes its files back out; excludes alone cover
# everything else. A curated commit carries a step's own new files beside an import (build-review prepare and
# /finish write one message per step), so the scope keeps those out: `-- docs/ :!docs/<step's own folder>/`.
# Decidable from the commit alone, never from the source repo (which may be emptied later). Several such lines
# cover the union. A scope that does not read (another pathspec magic, a glob character, an absolute path, a path out
# of the repo, an empty exclude) covers every file, as the first form does: a reader never counts an import as new
# on a typo. Only the message's trailer block counts (its last paragraph): a body that quotes the form is no move.
MOVED_TRAILER = "Records-moved-from:"
MOVED_GREP = "--grep=^Records-moved-from:"  # git log's filter for the commits that may carry one
_MOVED_LINE = re.compile(r"^Records-moved-from:(.*)$", re.M)


def _moved_scope(value):
    """(includes, excludes) of one trailer value, normalised; None where it covers every file."""
    _, sep, rest = value.partition(" -- ")
    if not sep:
        return None
    inc, exc = [], []
    for word in rest.split():
        neg = word.startswith((":!", ":^"))
        word = word[2:] if neg else word
        if not word or word.startswith((":", "/")) or any(c in word for c in "*?[\\"):
            return None
        word = posixpath.normpath(word)
        if word == ".." or word.startswith("../"):
            return None
        word = "" if word == "." else word
        (exc if neg else inc).append(word)
    return (inc, exc) if inc or exc else None


def moved_scope(message):
    """None when `message` carries no `Records-moved-from:` line; else a test, path -> whether the commit moved that
    added file in (the form: this section's head). `path` is repo-relative, as git prints it."""
    paragraphs = re.split(r"\n[ \t]*\n", (message or "").strip())
    scopes = [_moved_scope(m.group(1)) for m in _MOVED_LINE.finditer(paragraphs[-1])]
    if not scopes:
        return None

    def under(path, p):
        return p == "" or path == p or path.startswith(p + "/")

    def moved(path):
        for sc in scopes:
            if sc is None:
                return True
            inc, exc = sc
            if (not inc or any(under(path, p) for p in inc)) and not any(under(path, p) for p in exc):
                return True
        return False
    return moved


# ---- session names (the owner, 2026-11-01: "easy to follow") ----------------------------------
# A session a launcher starts is named `<verb>-<topic>`: the verb says which agent runs it or what it
# is for, the topic what it works on, so a list of runs reads as a list of jobs. Until then every
# dispatched run was `run-<topic>`, and every landing `run-finish` (dispatch cut "finish · <topic>"
# at its first ` · `), twelve alike in one repo's last sixty sessions. Fitted to `session_name_max()`, a
# soft target: whole words go from the end first, so the verb and the topic's head survive. A session the
# owner typed keeps `<repo>: <topic>` whole (checkpoint's Stop title, pickup): dispatch-rc's window_session
# ties a pickup window to its session by that name, so it must stay unique in its repo (landing review).
SESSION_VERBS = {
    "build": "a build step from a handoff brief: worker, sr-worker, principal-worker, main or no tier",
    "design": "a brief at an architect tier (architect, sr-architect, principal-architect): a design doc",
    "finish": "a landing: /finish of the branch its topic names",
    "steer": "a skipper keeping a scope's ships moving (helm)",
    "work": "a task sent with a prompt (harness run, helm send) whose name leads with no verb here",
    "probe": "dispatch --probe: a start that only proves a session can run",
    "see": "a read-only look: a review, a watch, an audit",
    "sound": "a sounding: an idea weighed before anything is built",
    "evolve": "the Evolve loop's pass over the owner's answers",
    "merge": "a vendor build's merge run: main merged into its branch where it conflicted (run-vendor's merge_run)",
    "fix": "a bug's fix: a brief with an Issue: line (the issue loop's S6), its topic bl-bug-<n>-<slug>",
}
# len("Regatta: arm yard remaining"), the owner's yardstick: about what a phone's session list and VS
# Code's panel show without cutting. <config>/regatta/session-name-max overrides it.
SESSION_NAME_MAX = 27
SESSION_NAME_MIN = 12  # below this a name is a verb and a stub; a smaller key reads as unset


SESSION_CALLER_IDS = (("codex", "CODEX_THREAD_ID"), ("codex", "CODEX_SESSION_ID"),
                      # antigravity: run-vendor's own name for its builder (AGY_SESSION_ID), then the id agy itself
                      # exports to its tools (ANTIGRAVITY_CONVERSATION_ID, sessionpipe's antigravity:<conversationId>)
                      ("antigravity", "AGY_SESSION_ID"), ("antigravity", "ANTIGRAVITY_CONVERSATION_ID"),
                      ("gemini-cli", "GEMINI_SESSION_ID"),
                      ("claude-code", "CLAUDE_CODE_SESSION_ID"))


# What an agent's shell carries, whichever agent: Claude Code, Codex, Antigravity, Gemini. A person's terminal and a
# launchd job carry none of them.
AGENT_MARKS = ("CLAUDECODE", "CLAUDE_CODE_SESSION_ATTENDED", "CLAUDE_CODE_SESSION_ID", "CODEX_SESSION_ID", "CODEX_THREAD_ID", "CODEX_CI", "AGY_SESSION_ID",
               "AGY_CLI", "ANTIGRAVITY_CONVERSATION_ID", "GEMINI_SESSION_ID", "GEMINI_CLI", "GEMINI_CLI_HOME")


def agent_mark(env=None):
    """The first mark in ENV (this process's) that an agent's session started it, or None."""
    env = os.environ if env is None else env
    return next((n for n in AGENT_MARKS if env.get(n)), None)


def session_launched_by(harness, sid, *, child_harness=None, child_id=None, subagent=False):
    """Sessionpipe's nearest launcher, never a subagent or the child itself (protocol §3)."""
    if subagent or not isinstance(harness, str) or not re.fullmatch(r"[a-z][a-z0-9-]{0,39}", harness):
        return ""
    if not isinstance(sid, str) or not re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", sid):
        return ""
    if harness == child_harness and sid == child_id:
        return ""
    return harness + ":" + sid


def session_launch_env(base, *, launcher=None, child_harness=None, child_id=None, subagent=False):
    """Copy BASE for a new session, resetting inherited lineage. LAUNCHER is an explicit
    `<harness>:<id>` carried by a launcher, empty for no launcher, or None to read the caller.
    Never infer the caller from SESSIONPIPE_LAUNCHED_BY: that names its own launcher."""
    drop = {k for _, k in SESSION_CALLER_IDS} | {"SESSIONPIPE_LAUNCHED_BY", "DISPATCH_LAUNCHED_BY"}
    env = {k: v for k, v in base.items() if k not in drop}
    if launcher is None:
        # Vendor builders also carry a synthetic Claude id for guards; prefer their native identity. One CLI run by
        # hand inside another leaves both ids too, and nothing here tells which is nearer: the vendor's stands.
        caller = next(((h, base[k]) for h, k in SESSION_CALLER_IDS if base.get(k)
                       and not (h == "claude-code" and base.get("REGATTA_BUILD_AGENT"))), None)
        launcher = ":".join(caller) if caller else ""
    harness, _, sid = launcher.partition(":")
    value = session_launched_by(harness, sid, child_harness=child_harness, child_id=child_id,
                                subagent=subagent)
    if value:
        env["SESSIONPIPE_LAUNCHED_BY"] = value
    return env


def scope_crossing(root, here, *sids):
    """Whether a caller at HERE, its sessions SIDS, stands in a confidential scope that ROOT is not in: "" (no), "torn"
    (the registry does not read, so it cannot be told), "out", or the words for why ROOT's folder and checkout disagree.
    The one rule for pickup's confined_refusal and every launcher: a scope's session id stays inside it."""
    reg, torn = read_registry()   # torn includes a confidential scope whose `repos` is no list
    if torn:
        return "torn"
    reg = reg or {}
    if not confidential_scopes(reg=reg):
        return ""
    cwds = [d for sid in (sids or (None,)) for d in caller_dirs(str(here), sid)]
    cs, _, rs, split = caller_and_target(scope_resolver(reg), cwds, str(root))
    if cs and split:
        return split
    # every scope the caller is in must take ROOT: a caller in two scopes (a repo they share, or a shell in
    # one and its session folder in another) writing a repo of only one sends it out of the other — main
    # refused that, and so does this (the fifth landing review, item 2)
    return "out" if cs and not cs <= rs else ""


def vendor_unplaced(root, launcher):
    """Whether LAUNCHER, read from this caller's own ids, is another vendor's session and some confidential scope does not
    hold ROOT: no record here says where that session started (caller_dirs reads Claude's alone), so its id stays here.
    Never asked of a launcher that was carried: its own start was judged when it was captured."""
    if not launcher or launcher.startswith("claude-code:"):
        return False
    reg, torn = read_registry()
    if torn:
        return True
    scopes = frozenset(confidential_scopes(reg=reg or {}))
    return bool(scopes) and not scopes <= scope_resolver(reg).target(str(root))[0]


def session_launch_env_into(root, base, here=None):
    """session_launch_env(BASE) for a session that starts in ROOT, asked for from HERE (default: this process's
    folder): no launcher where its id would leave a confidential scope (scope_crossing), or might (vendor_unplaced, or
    HERE is gone)."""
    env = session_launch_env(base)
    if env.get("SESSIONPIPE_LAUNCHED_BY"):
        try:
            crossing = scope_crossing(root, here or os.getcwd(), base.get("CLAUDE_CODE_SESSION_ID")) \
                or vendor_unplaced(root, env["SESSIONPIPE_LAUNCHED_BY"])
        except OSError:   # the caller's folder was removed: whose it was cannot be told
            crossing = "gone"
        if crossing:
            del env["SESSIONPIPE_LAUNCHED_BY"]
    return env


def session_name_max():
    """The soft cap on a session name: `regatta/session-name-max` when it reads as a whole number of
    at least SESSION_NAME_MIN, else SESSION_NAME_MAX. Optional: a bad value is one stderr line and the
    default, never an error (Traps: an optional key in config_problems() fails every hook)."""
    raw = config_line("regatta/session-name-max")
    if not raw:
        return SESSION_NAME_MAX
    try:
        n = int(raw)
    except ValueError:
        n = 0
    if n < SESSION_NAME_MIN:
        import sys
        print(f"regatta/session-name-max: {raw!r} is no whole number of at least {SESSION_NAME_MIN}; "
              f"using {SESSION_NAME_MAX}", file=sys.stderr)
        return SESSION_NAME_MAX
    return n


def _name_words(text):
    """A topic's words: a branch's `claude/<host>/<date>-` and any date dropped, split on what a
    topic, a slug or a window name separates words with."""
    text = re.sub(r"^claude/(?:[^/]+/)?", "", str(text or "").strip())
    text = re.sub(r"^\d{4}-\d{2}-\d{2}-?", "", text)
    return [w for w in re.split(r"[\s\-_/·:]+", text.lower()) if w]


def _fit(verb, words, cap):
    """`<verb>-<words>`, whole words dropped from the end until it fits `cap`. The verb and the first word
    always stay whole, past the cap if need be: the cap is soft, and a cut word names nothing."""
    words = list(words) or ["?"]
    while len(words) > 1 and len(verb + "-" + "-".join(words)) > cap:
        words.pop()
    return verb + "-" + "-".join(words)


def session_name(verb, topic, lead=False, cap=None):
    """The name a launcher gives a session: `<verb>-<topic>` (`build-queue-rank`, `finish-vendor-hooks`).
    With `lead`, a NAME of the form `<verb> · <topic>` whose verb is known keeps it (dispatch --start's
    NAME, "finish · <topic>"); `verb` is the fallback. Only that form: a slug that merely starts with a
    verb's word (`build-review`, `see-also-links`) is a topic. Fitted to `cap`, else session_name_max()."""
    cap = cap or session_name_max()
    m = re.match(r"\s*(\w+)\s+·\s", str(topic or "")) if lead else None
    words = _name_words(topic[m.end():] if m and m.group(1).lower() in SESSION_VERBS else topic)
    if m and m.group(1).lower() in SESSION_VERBS:
        verb = m.group(1).lower()
        # "finish · finish-stale-tip": a topic that repeats the verb says it once
        while words and words[0] == verb:
            words = words[1:]
    return _fit(verb, words, cap)


def iso_clock(iso):
    """`03:45` today, `2026-10-01 03:45` otherwise, from an ISO time; '?' when unreadable."""
    import datetime
    try:
        t = datetime.datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except ValueError:
        return "?"
    return _clock(t.timestamp())


def autofinish_outcome(rec):
    """What an ended run came to, in the words the prompt note uses, or None while it runs."""
    outcome = rec.get("outcome")
    if outcome in LAUNCHED_OUTCOMES:
        return f"this branch launched as #{rec.get('pr') or '?'}"
    if outcome == "stopped":
        return f"autofinish stopped here at {rec.get('gate') or '?'}"
    if outcome == "never-started":
        return "autofinish stopped here: its runner never started (bin/dispatch --status has the screen's last lines)"
    if outcome == "died":
        return ("autofinish's runner died here before an outcome (the Mac lost power or the process was "
                "killed; nothing merged) — the sweep judges the branch once more")
    return None


def autofinished(common_dir):
    """The repo's ended runs, oldest first: {"ts", "outcome", "branch", "detail", "raw"} per
    line of <common git dir>/claude/autofinished (`<iso> <outcome> <branch> <detail>`)."""
    try:
        text = (Path(common_dir) / "claude" / AUTOFINISHED).read_text(encoding="utf-8")
    except OSError:
        return []
    out = []
    for raw in text.splitlines():
        parts = raw.split(" ", 3)
        if len(parts) >= 3 and parts[1] in LAUNCHED_OUTCOMES + ("stopped", "never-started", "died"):
            out.append({"ts": parts[0], "outcome": parts[1], "branch": parts[2],
                        "detail": parts[3] if len(parts) > 3 else "", "raw": raw})
    return out


def autofinished_phrase(e):
    """One ended run as a line for the owner: `claude/x launched as #12` / `claude/y stopped at G4: …` /
    `claude/z died before an outcome at 1a2b3c4: …`."""
    if e["outcome"] in LAUNCHED_OUTCOMES:
        return f"{e['branch']} launched as {e['detail'] or '#?'}"
    if e["outcome"] == "stopped":
        return f"{e['branch']} stopped at {e['detail'] or '?'}"
    if e["outcome"] == "died":  # detail: `<tip7> <its dispatch log's last line>`
        tip, _, last = (e["detail"] or "?").partition(" ")
        return f"{e['branch']} died before an outcome at {tip}" + (f": {last}" if last else "")
    return f"{e['branch']} never started" + (f": {e['detail']}" if e["detail"] else "")


# ----------------------------------------------------------------------------- cost: list and effective

# The owner, 2026-10-05: never an API list price alone — "$1.33 ($0.03 effective)", list first. Effective is
# what the money really costs: the plan's price over the list-price spend it buys in an average week
# (the owner's method, 2026-10-04: $200 ÷ days-in-month × 7, over a week's list spend). `bin/usage-report
# ratio` recomputes it every week and commits it to the owner's private records (spend is personal; this
# repo goes public). A provider the file does not name is pay-per-use: effective = list.
# Resolved: usage-report commits it with git, which needs the real file inside its repo, not the
# config dir's link to it (the gate's `set` does the same for its table).
COST_RATIO = Path(os.environ.get("COST_RATIO") or CONFIG / "regatta" / "cost-ratio.json").resolve()


_PROVIDER_ALIASES = {"claude": "anthropic"}
_ratio_cache = {}


def _ratio_file():
    """The ratio file's providers, read once per version of the file (a report formats dozens of
    amounts; a write mid-render is a new version). {} when missing or of any other shape."""
    try:
        key = (str(COST_RATIO), COST_RATIO.stat().st_mtime_ns)
    except OSError:
        return {}
    if key not in _ratio_cache:
        try:
            p = json.loads(COST_RATIO.read_text(encoding="utf-8"))["providers"]
            _ratio_cache[key] = p if isinstance(p, dict) else {}
        except Exception:
            _ratio_cache[key] = {}
    return _ratio_cache[key]


def cost_ratio(provider="anthropic"):
    """(ratio, entry) for a provider: entry is its record in the ratio file (None when the provider
    is pay-per-use, ratio 1.0). (None, None) when the file has no usable entry for a provider that
    should have one, so a caller never shows a made-up effective number. Never raises: a hook
    calling this must not lose its turn over a file edited by hand."""
    provider = _PROVIDER_ALIASES.get(provider.lower(), provider.lower())
    try:
        entry = _ratio_file()[provider]
        if float(entry["ratio"]) > 0:
            return float(entry["ratio"]), entry
    except (LookupError, OverflowError, TypeError, ValueError):
        pass
    return (None, None) if provider == "anthropic" else (1.0, None)


def ratio_note():
    """The ratio in use, in one phrase: "Anthropic list × 0.0177, week ending 2026-10-04"."""
    r, e = cost_ratio()
    return (f"Anthropic list × {r:.4f}, week ending {e.get('week_ending', '?')}" if r
            else f"no usable ratio in {COST_RATIO}")


def usd(x):
    """$2,442 · $1.33 · $0.046 · $0.00067: whole dollars from $10, cents from 10¢, two significant
    digits below — an effective cost is often a fraction of a cent and "$0.00" says nothing."""
    sign, x = ("-", -x) if x < 0 else ("", x)
    if round(x) >= 10:
        return f"{sign}${x:,.0f}"
    if round(x, 2) >= 0.1 or x == 0:
        return f"{sign}${x:,.2f}"
    digits = 1
    while round(x * 10 ** digits, 1) < 10 and digits < 8:
        digits += 1
    return f"{sign}${x:.{digits}f}"


def cost_text(list_usd, provider="anthropic"):
    """The one way any script shows money spent on a model: "$1.33 ($0.03 effective)"."""
    ratio, _ = cost_ratio(provider)
    if ratio is None:
        return f"{usd(list_usd)} (effective unknown: no ratio)"
    return f"{usd(list_usd)} ({usd(list_usd * ratio)} effective)"


# Each vendor's host key: `in=<$/M> out=<$/M>` and an optional `cache=<$/M>`, one line or split lines. Absent, the
# default table in settings/prices.json prices it; present, it wins whole and has no date, and one that does not
# parse prices nothing, never the default (a host that wrote a price meant that price, not the table's).
# Each key is per model family (price_key): Argon, Carbon, Neon and Hydrogen each have their own, never standing in
# for each other. Google's default rows are per family and dated (`since`, `until`), as sextant's rate table keeps
# them, so tokens are priced at the rate of the day they were spent (Carbon and Argon double on 2026-12-01; Neon and
# Hydrogen keep one row); OpenAI's row prices the model it names alone, gpt-6.1-sol (the Codex arm), so a Codex run
# on another GPT model reads `tokens only` rather than a fifth of its list (GPT-6 Astra reads $10 / $50 in
# docs/principal-tier-2026-10-26.md).
PRICED = ("google", "openai")
PRICES = Path(__file__).resolve().parent.parent / "settings" / "prices.json"


def _price_number(x):
    """A count or a rate that reads: a finite non-negative number under 1e15, never a bool (a forged row's 10**400
    is no number, never a crash)."""
    import math
    if not isinstance(x, (int, float)) or isinstance(x, bool):
        return False
    try:
        return math.isfinite(x) and 0 <= x < 1e15
    except OverflowError:
        return False


GOOGLE_FAMILIES = ("argon", "carbon", "neon", "hydrogen")


def google_family(model):
    """The Gemini 4 family a Google model id belongs to ('gemini-4-neon-xhigh' → 'neon'), or None."""
    m = str(model or "").strip().lower()
    return next((f for f in GOOGLE_FAMILIES if m.startswith(("gemini-4-" + f, f))), None)


def google_price_key(model):
    """The config key pricing a Google model's tokens, or None: no two families share a key."""
    f = google_family(model)
    return f"wharf-runs/{f}-price" if f else None


def openai_price_key(model):
    """The config key pricing an OpenAI model's tokens, or None: the `openai` row and its key are gpt-6.1-sol's."""
    m = str(model or "").strip().lower()
    # the id itself, or with an effort suffix: never a variant id (a `-mini` would read the row's rate)
    return "wharf-runs/openai-price" if re.fullmatch(r"gpt-6\.1-sol(-(minimal|low|medium|high|xhigh))?", m) else None


def price_key(provider, model=None):
    """The host key that prices PROVIDER's MODEL's tokens, or None when nothing may price them."""
    provider = (provider or "").lower()
    return {"google": google_price_key, "openai": openai_price_key}.get(provider, lambda m: None)(model)


def price_ratio_key(provider):
    """The cost-ratio entry PROVIDER's priced tokens are bought through: its default row's `ratio` (OpenAI's tokens
    through the Codex plan, `codex`; Google's through Antigravity's Gemini bag, `agy-gemini`, as sextant's portfolio
    reads them), else the provider itself. A host key's price is the same tokens, so the same bag."""
    provider = (provider or "").lower()
    try:
        key = json.loads(PRICES.read_text(encoding="utf-8"))["providers"][provider]["ratio"]
        return key.lower() if isinstance(key, str) and key.strip() else provider
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return provider


def price_day(at=None):
    """AT as the ISO day ('2026-12-01') a dated price row is picked by: a date, a datetime (its UTC day when it
    carries a zone), or a string starting YYYY-MM-DD; today (UTC) for None; None for anything else, a datetime whose
    UTC day falls outside the calendar included."""
    import datetime as _dt
    if at is None:
        return _dt.datetime.now(_dt.timezone.utc).date().isoformat()
    if isinstance(at, _dt.datetime):
        try:   # a zone that moves the time past year 1 or 9999 (a malformed fleet row) is no day, never a crash
            return (at.astimezone(_dt.timezone.utc) if at.tzinfo else at).date().isoformat()
        except (OverflowError, ValueError):
            return None
    if isinstance(at, _dt.date):
        return at.isoformat()
    if isinstance(at, str) and re.match(r"\d{4}-\d{2}-\d{2}(?![\d])", at.strip()):
        try:
            return _dt.date.fromisoformat(at.strip()[:10]).isoformat()
        except ValueError:
            return None
    return None


def _dated_row(rows, day):
    """The row of ROWS (dicts with `since`, optional `until`, inclusive) covering DAY, or None."""
    if not isinstance(rows, list):
        return None
    for r in rows:
        if not isinstance(r, dict) or not isinstance(r.get("since"), str):
            continue
        until = r.get("until")
        if r["since"][:10] <= day and (until is None or (isinstance(until, str) and day <= until[:10])):
            return r
    return None


def token_rate(provider, model=None, at=None):
    """(rate, origin) for PROVIDER's MODEL's tokens spent on day AT (price_day: today when None): rate
    {"in", "out"[, "cache"]} in dollars per million, origin the host key's name or the default table's path;
    (None, why) when nothing prices it. Google's default rows are per family (Argon, Carbon, Neon, Hydrogen) and
    dated, so AT picks the row; a host key has no date and wins whole. Never invents a price: a model no row names,
    or a day no row covers, has none."""
    provider = (provider or "").lower()
    key = price_key(provider, model)
    if not key:
        return None, ({"google": "no Argon, Carbon, Neon or Hydrogen model named",
                       "openai": "no gpt-6.1-sol model named"}.get(provider)
                      or "no price key for " + (provider or "this provider"))
    lines, bad = config_read(key)
    if bad:
        return None, f"{key} does not read: {bad}"
    if lines is not None:
        fields = " ".join(lines).split()
        try:
            rates = dict(x.split("=", 1) for x in fields)
            rate = {k: float(v) for k, v in rates.items()}
        except ValueError:
            return None, f"{key} does not parse"
        origin = key
    else:
        try:
            row = json.loads(PRICES.read_text(encoding="utf-8"))["providers"][provider]
            if "models" in row:
                # only a dated row reads AT: an undated row (OpenAI's) prices whatever day is given
                day = price_day(at)
                if day is None:
                    return None, f"{at!r} is no day"
                family = "gemini-4-" + google_family(model) if provider == "google" else None
                row = _dated_row(row["models"].get(family), day)
                if row is None:
                    return None, f"no {family} row in {PRICES.name} covers {day}"
            fields = [k for k in row if k in ("in", "out", "cache")]
            rate = {k: row[k] for k in fields}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return None, f"no {key} and no default in {PRICES.name}"
        origin = str(PRICES)
    if len(fields) != len(rate) or not {"in", "out"} <= set(rate) <= {"in", "out", "cache"} \
            or not all(_price_number(v) for v in rate.values()):
        return None, f"{origin} does not parse"
    return rate, origin


# A Claude run is asked for by its family's alias (`opus`, `sonnet`, `haiku`, `fable`), so a new generation needs no
# edit; the id that served is read from the run's own output (`modelUsage`'s keys, or a transcript's `message.model`).
# These two are the only place an asked name meets a served id: compared as text they never match.
_MODEL_FAMILY_RE = re.compile(r"^(?:claude-)?(opus|sonnet|haiku|fable)(?=$|[-\[])")


def model_family(model):
    """The Claude family of an alias or a full id (`opus`, `claude-opus-5-6`, `claude-opus-5-6[1m]` → `opus`), or None
    for anything else: another vendor's model, `<synthetic>`, no text."""
    m = _MODEL_FAMILY_RE.match(model.strip().lower()) if isinstance(model, str) else None
    return m.group(1) if m else None


def same_family(asked, served):
    """Whether SERVED answers for ASKED: one Claude family, or the same text where either is no Claude model."""
    a, s = model_family(asked), model_family(served)
    return a == s if a and s else bool(asked) and asked == served


def served_models(result, asked=None):
    """The model ids a `claude -p --output-format json` RESULT names in `modelUsage`, sorted and as written; [] where it
    names none. With ASKED, the ones of its family alone where any is: the CLI's own helper calls run on Haiku."""
    usage = result.get("modelUsage") if isinstance(result, dict) else None
    ids = sorted(str(k) for k in usage) if isinstance(usage, dict) else []
    return [m for m in ids if same_family(asked, m)] or ids if asked else ids


def token_cost(usage, provider="google", model=None, at=None):
    """List dollars from a vendor end row, or None (tokens only). Never invent a price.

    Google and OpenAI (Codex) are priced per model (MODEL, else the usage's own `model`) by token_rate, at the rate
    of day AT (the day the tokens were spent; today when None): the host key, else the default table. Argon by
    wharf-runs/argon-price, Carbon by wharf-runs/carbon-price, Neon by wharf-runs/neon-price, Hydrogen by
    wharf-runs/hydrogen-price, no key standing in for another, and each by its family's dated rows in the table's
    `google` entry when its key is absent; gpt-6.1-sol by wharf-runs/openai-price, else the `openai` row; any other
    model reads None. Other
    providers can carry measured list_usd/cost_usd, as Jev does. Explicit zero tokens prove zero spend; an empty
    usage object proves nothing.
    """
    if not isinstance(usage, dict):
        return None
    for k in ("list_usd", "cost_usd"):
        if k in usage:
            return float(usage[k]) if _price_number(usage[k]) else None
    counts = [v for k, v in usage.items() if k.endswith("_tokens")]
    if not counts or not all(_price_number(x) for x in counts):
        return None
    if not any(counts):
        return 0.0
    provider = (provider or "").lower()
    if provider not in PRICED or not all(k in usage for k in ("input_tokens", "output_tokens")):
        return None
    if model is None:
        model = usage.get("model")
    rate, _ = token_rate(provider, model, at)
    if not rate:
        return None
    if provider == "google":
        # agy's usage counts thinking inside output_tokens (input + output = total), so thinking is
        # never added again; cache reads are counted apart from input (agy-p-result.json: cache_read
        # 13489 > input 12830), so they are priced at the cache rate, and with none the amount is
        # unknown rather than short.
        fresh, cached = usage["input_tokens"], usage.get("cache_read_tokens") or 0
    else:
        # Codex's turn.completed usage (`codex exec --json`, summed by codex._add_usage) counts cached input INSIDE
        # input_tokens: every recorded turn has cached_input_tokens <= input_tokens (34684 of which 30336 cached,
        # docs/principal-council-isolation-2026-10-29/probes/), so the cached share is priced in place, at the cache
        # rate, never on top. reasoning_output_tokens sit inside output_tokens the same way (59 of which 29), never
        # added again. cache_write_input_tokens has read 0 on every turn seen: a write we never saw priced is unknown.
        cached = usage.get("cached_input_tokens") or 0
        if cached > usage["input_tokens"] or usage.get("cache_write_input_tokens"):
            return None
        fresh = usage["input_tokens"] - cached
    if cached and "cache" not in rate:
        return None
    return (fresh * rate["in"] + usage["output_tokens"] * rate["out"] + cached * rate.get("cache", 0)) / 1e6


def extra_usage(xu):
    """A usage answer's `extra_usage` object (paid overage past the plan's windows) → the fields a
    reader keeps: {"enabled", "user_disabled", "spend_limit_reached", "used_credits", "monthly_limit",
    "utilization"}, each None when absent; None when xu is no dict (a reading without the field). One
    parse for both shapes that carry it, the /usage cache in .claude.json (`utilization.extra_usage`,
    plumb's usage-report) and the get_usage control answer (`rate_limits.extra_usage`, lighthouse's
    account; probed 2026-10-24, the same keys bar `user_disabled` and
    `spend_limit_reached`, which the control answer lacks: None there) — costs S8, docs/host-power-costs-2026-10-24.md."""
    if not isinstance(xu, dict):
        return None
    return {"enabled": xu.get("is_enabled"), "user_disabled": xu.get("user_disabled"),
            "spend_limit_reached": xu.get("spend_limit_reached"), "used_credits": xu.get("used_credits"),
            "monthly_limit": xu.get("monthly_limit"), "utilization": xu.get("utilization")}


# A zero amount ($0, $0.00) needs no effective figure: zero times any ratio is zero (the owner, 2026-10-18).
_DOLLAR_RE = re.compile(r"(?<![\w$])\$(?!0+(?:\.0+)?(?!\d)(?!\.\d))\d")
_AMT = r"\$\d[\d,]*(?:\.\d+)?\s*[kKmM]?"
# "$1.33 ($0.02 effective)", "$4 ($0.07 eff.)", "$0.07 effective": the dollars these cover are fine
_PAIRED_RE = re.compile(_AMT + r"[^$()]{0,40}?\(\s*" + _AMT + r"\s+eff(?:ective|\.)?\b[^)]*\)|" + _AMT + r"\s+effective\b", re.I)
_EFFECTIVE_RE = re.compile(r"\beffective\b|\beff\b", re.I)
_LIST_ONLY_RE = re.compile(r"list[- ]only", re.I)
_INLINE_CODE_RE = re.compile(r"`[^`]*`")


def bare_costs(text):
    """(line number, line) for each dollar amount in a Markdown doc shown without its effective
    cost: no "effective" on the line, nor in the header of the table it sits in. Fenced code is
    skipped. A line that is list on purpose (a vendor's invoice, a domain price) says `list-only`;
    a zero amount ($0, $0.00) needs no effective figure.
    The owner, 2026-10-05: every analysis or benchmark doc and deck shows effective costs and prices."""
    lines = text.splitlines()
    code = fenced(lines)
    out, header = [], None
    for i, raw in enumerate(lines):
        if code[i]:
            header = None
            continue
        l = raw.strip()
        s = l.lstrip("> ").strip() if l.startswith(">") else l  # a quoted table keeps its header
        if s.startswith("|"):
            if header is None:
                header = s
            if _EFFECTIVE_RE.search(header):
                continue
        else:
            header = None
        if _LIST_ONLY_RE.search(l):
            continue
        # A hard-wrapped "$1.33 ($0.02" + "effective)" pairs across the break: read on into the next line.
        nxt = lines[i + 1].strip() if i + 1 < len(lines) and not code[i + 1] else ""
        joined = l + " " + nxt
        masked = _INLINE_CODE_RE.sub(lambda m: " " * len(m.group()), joined)  # `$1` in a shell snippet is not money
        covered = [m.span() for m in _PAIRED_RE.finditer(joined)]
        if any(m.start() < len(l) and not any(a <= m.start() < b for a, b in covered)
               for m in _DOLLAR_RE.finditer(masked)):
            out.append((i + 1, l))
    return out


# The owner, 2026-10-18: "effective pricing should only apply to Claude prices (or other providers where
# claimed and real-life price is different)". So an effective figure on real money (cash, rent, a
# recurring bill) is wrong. The marker must touch the figure, not merely share its line: docs
# routinely put a Claude cost and a plan's monthly bill (list-only) on one line, and a line-wide match
# flagged 6 false lines of 7 across the owner's docs (review, 2026-10-18). Two shapes:
#   "$44 ($0.84 effective) a month" / "… /mo" / "… (list-only)": a cadence or list-only right after it;
#   "rent: $12 ($0.23 effective)" / "the domain is $12 (…)": rent, a subscription or a domain just before.
_FIG = _AMT + r"\s*\(\s*" + _AMT + r"\s+eff(?:ective|\.)?\b[^)]*\)"
_REAL_MONEY_RE = re.compile(
    _FIG + r"\s*(?:\(\s*)?(?:a\s+month|/mo(?:nth)?|per[- ]month|monthly|a\s+year|/yr|/year|per[- ]year"
    r"|yearly|annual(?:ly)?|a\s+user\s+a\s+month|list[- ]only)\b"
    r"|\b(?:rent|subscriptions?|domains?)\b[^$;.]{0,20}" + _FIG,
    re.I)


def real_money_effective(text):
    """(line number, line) for each line of a Markdown doc where an `($… effective)` figure is real
    money: a cadence or `list-only` right after it, or rent, a subscription or a domain just before
    (_REAL_MONEY_RE). Fenced code and inline code are skipped. One line at a time, and an Effective
    table column is not read: a figure wrapped across a break, or a table row, is not seen (a
    warning-grade check, so it errs towards quiet)."""
    lines = text.splitlines()
    code = fenced(lines)
    out = []
    for i, raw in enumerate(lines):
        if code[i]:
            continue
        l = raw.strip()
        masked = _INLINE_CODE_RE.sub(lambda m: " " * len(m.group()), l)
        if _REAL_MONEY_RE.search(masked):
            out.append((i + 1, l))
    return out


@contextlib.contextmanager
def finish_pick_env(env=None, target="account"):
    """One launcher's finish receipt, passed only to its next child with pass_fds. A bare --for or
    environment word grants nothing. The read end is consumed once and closed before any session or
    probe starts; a build therefore cannot inherit a finish's allowance. Like the command guards,
    this prevents accidental claims, not deliberate forgery by code running as the same user."""
    r, w = os.pipe()
    try:
        os.write(w, ("regatta-finish:" + target).encode())
    finally:
        os.close(w)
    child = dict(os.environ if env is None else env)
    child["REGATTA_FINISH_PICK_FD"] = str(r)
    try:
        yield child, (r,)
    finally:
        os.close(r)


def consume_finish_pick(target="account"):
    """Take the internal receipt, never a caller's purpose label. Missing, spent or unreadable
    receipts keep the build ceiling. Nonblocking and bounded: a stray fd must never hang a pick."""
    word = os.environ.pop("REGATTA_FINISH_PICK_FD", "")
    if len(word) > 9 or not word.isascii() or not word.isdigit() or int(word) < 3:
        return False
    fd = int(word)
    try:
        if not stat.S_ISFIFO(os.fstat(fd).st_mode):
            return False
        os.set_blocking(fd, False)
        return os.read(fd, 64) == ("regatta-finish:" + target).encode()
    except (OSError, ValueError, OverflowError):
        return False
    finally:
        try:
            os.close(fd)
        except OSError:
            pass


def run_group(cmd, timeout, env=None, pass_fds=()):
    """subprocess.run(capture_output, text) in its own process group; on the timeout the whole
    group is killed, not just `cmd`: bin/account's `claude -p` probe outlived a killed parent
    with no deadline of its own (review of the autofinish pool, 2026-10-08). Raises
    TimeoutExpired, as subprocess.run does."""
    import signal
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env,
                         start_new_session=True, pass_fds=pass_fds)
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            pass
        p.communicate()
        raise
    return subprocess.CompletedProcess(cmd, p.returncode, out, err)


# ---- spacesheep plans: what the account has, and its 24-hour publish budget ---------------------
# Regatta runs with no spacesheep, on its free plan, or on a paid one (the owner, 2026-10-24: adapt
# to Free or none; use Pro and Max to the full when paid). Facts, spacesheep.dev/plans and the CLI
# 1.31.0's source, read 2026-10-24: Free deploys pages with comments and versions, 400 publishes per
# 24 h; Pro adds session hooks, Talk and 2,000 publishes; Max adds Streams. `spacesheep talk status`
# (the MCP's talk_settings) is the one cheap read that says anything about the plan: `pro` (since
# CLI 1.38, `allowed`) and `enabled`; `whoami --json` carries no plan, and nothing tells Pro from Max, so Max reads as Pro.
#
# The count is per Mac, the cap per account: keel's pages and helm's board and ship pages append to
# this Mac's log, and nothing here sees another Mac's deploys, or one made from a browser or another
# tool. So the shares below divide the cap by the machines that publish from the account
# (`sheep/machines` in the config dir, else the hosts `lighthouse/hosts` lists, else 1: one fleet
# list, not a second count to keep in step): helm stops redeploying at SHEEP_HELM_SHARE of a
# Mac's part, keeping a quarter of the account's cap for keel's answer pages across every Mac, and
# keel (which never skips: an answer page is the owner's) warns at SHEEP_KEEL_WARN of it.
SHEEP_CAPS = {"free": 400, "pro": 2000}
SHEEP_PLAN_TTL = 3600     # s: the poll reads the plan once an hour, not every tick
SHEEP_HELM_SHARE = 0.75
SHEEP_KEEL_WARN = 0.9
SHEEP_PLAN_URL = "spacesheep.dev/plans"
SHEEP_KEEP = 25 * 3600    # s: the deploy log keeps the 24-hour window and an hour's margin
SHEEP_REFUSED_HOLD = 3600  # s: a cap refusal that named no retry holds helm this long
# A refusal for the publish cap: the server's code is unverified (the CLI prints `deploy refused —
# <error>: <message> (retry in Ns)` for any publish guard), so a limit word counts only with
# "publish" or the 24 hours beside it: a deploy's own limits ("too many files", "file size limit
# exceeded", "storage quota exceeded") and a bare rate_limited are other refusals (landing review).
_SHEEP_LIMIT_RE = re.compile(r"rate.?limit\w*|limit\w*|\bcap\b|quota|too many|daily", re.I)
_SHEEP_CAP_NEAR_RE = re.compile(r"publish|\b24\s*-?\s*h(?:ou)?r?s?\b|\bper 24\b", re.I)
_SHEEP_RETRY_RE = re.compile(r"retry in (\d+)\s*s", re.I)


def sheep_dir():
    """This Mac's spacesheep state: $REGATTA_SHEEP_DIR, else `sheep` in the core's LOG_DIR. None
    when MEMO_SHEEP_BIN names a stand-in CLI and no REGATTA_SHEEP_DIR goes with it: a suite's stub
    deploy must never count against the account, nor its stub plan stand for the real one."""
    d = os.environ.get("REGATTA_SHEEP_DIR")
    if d:
        return Path(d)
    if "MEMO_SHEEP_BIN" in os.environ:
        return None
    return LOG_DIR / "sheep"


def _sheep_plan_from(status):
    """talk status's JSON as {"pro", "talk"}: either None when the answer did not say. The CLI prints the
    server's answer as it comes: on 2026-10-24 (CLI 1.31) it said `pro`; on 2026-11-20 (CLI 1.38) it says
    `allowed` (whether the plan includes Talk) and no `pro`, which read as "unknown" and budgeted a Pro
    account as Free. Talk is a Pro feature (spacesheep.dev/plans), so `allowed` stands in for `pro` when
    `pro` is absent; Pro, Max and Team share the 2,000 cap, so reading Max as Pro costs nothing."""
    pro = status.get("pro") if isinstance(status.get("pro"), bool) else None
    if pro is None and isinstance(status.get("allowed"), bool):
        pro = status["allowed"]
    on = status.get("enabled") if isinstance(status.get("enabled"), bool) else None
    return {"pro": pro, "talk": None if pro is None else pro and on is not False}


def sheep_plan(cli=None, env=None, refresh=False, cached_only=False):
    """What this account's plan allows, as far as this Mac can tell:
        {"cli": bool, "pro": True|False|None, "talk": True|False|None, "talk_off": bool,
         "plan": "none"|"free"|"pro"|"unknown", "cap": int, "at": epoch s, "error": str|None}
    `cli` is the caller's spacesheep CLI (None: no spacesheep here, which is a plan, not an error);
    `env` its environment (the key). Cached in sheep_dir()/plan.json for SHEEP_PLAN_TTL; a failed
    read is cached too, so a Mac offline does not call the CLI every tick, and it keeps the plan the
    last good read found (only `at` and `error` change): one failed read must not drop Pro to Free's
    cap for an hour. `cached_only` (a hook, a page draw) never runs the CLI: no cache is None, and a
    cache of any age is returned (a caller that needs a fresh one judges `at`). $REGATTA_SHEEP_PLAN
    (none, free, pro, pro-off) stands in for the read in tests. A plan never read is budgeted as
    Free: the cap that is wrong only safely."""
    fake = os.environ.get("REGATTA_SHEEP_PLAN")
    if fake:
        pro = {"free": False, "pro": True, "pro-off": True}.get(fake)
        return _sheep_plan_row(fake != "none", pro, None if pro is None else fake == "pro", None, time.time())
    if not cli and not cached_only:
        return _sheep_plan_row(False, None, None, None, time.time())
    d = sheep_dir()
    path = d / "plan.json" if d else None
    old = None
    if path:
        try:
            old = json.loads(path.read_text())
            old = old if isinstance(old, dict) else None
        except (OSError, ValueError):
            old = None
        try:
            if old and not refresh and (cached_only or time.time() - float(old.get("at") or 0) < SHEEP_PLAN_TTL):
                return old
        except (ValueError, TypeError):
            pass
    if cached_only:
        return None
    try:
        r = subprocess.run([cli, "talk", "status"], capture_output=True, text=True, env=env, timeout=20)
        i = r.stdout.find("{")
        status = json.loads(r.stdout[i:]) if i >= 0 else {}
        err = None if r.returncode == 0 and isinstance(status, dict) and status else \
            ((r.stderr or r.stdout).strip().splitlines() or ["exit %d" % r.returncode])[-1][:200]
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        status, err = {}, str(e)[:200]
    p = _sheep_plan_from(status if isinstance(status, dict) and not err else {})
    if err and old and old.get("cli") and old.get("plan") in ("free", "pro"):
        row = dict(old, at=time.time(), error=err)   # the last good read's plan stands
    else:
        row = _sheep_plan_row(True, p["pro"], p["talk"], err, time.time())
    if path:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name("plan.json.%d.tmp" % os.getpid())
            tmp.write_text(json.dumps(row, sort_keys=True))
            tmp.replace(path)
        except OSError:
            pass
    return row


def _sheep_plan_row(cli, pro, talk, err, at):
    plan = "none" if not cli else {True: "pro", False: "free"}.get(pro, "unknown")
    return {"cli": cli, "pro": pro, "talk": talk, "talk_off": pro is True and talk is False, "plan": plan,
            "cap": SHEEP_CAPS["pro" if pro else "free"], "at": at, "error": err}


def sheep_plan_words(plan):
    """A budget's or a plan row's `plan` as a sentence says it: "Pro", "Free", or, for a plan never
    read, "Free, as far as this Mac knows" (the cap it is budgeted at; never "Unknown")."""
    name = plan if isinstance(plan, str) else (plan or {}).get("plan")
    return {"free": "Free", "pro": "Pro", "none": "none"}.get(name, "Free, as far as this Mac knows")


def sheep_talk_refusal(plan):
    """The one line a relay says when the account cannot carry Talk, or None when it can or the
    plan is not known (then Talk is tried as before, and its own refusal is the answer)."""
    if not plan or plan.get("talk") is not False:
        return None
    if plan.get("talk_off"):
        return "Talk is off for this account (spacesheep.dev/settings/talk) — the file backend still relays on this Mac"
    return "Talk needs spacesheep Pro (%s) — the file backend still relays on this Mac" % SHEEP_PLAN_URL


def sheep_record(by, ok=True, what="", err=""):
    """Append one deploy to this Mac's log (`by`: keel, helm-board, helm-ship); `ok=False` is a
    refusal for the publish cap, kept with the `until` its `retry in Ns` names (else an hour), which
    helm's redeploys hold for. Never raises: a deploy that happened must not fail on its bookkeeping.
    Writers take `deploys.lock`, never the log itself: the prune writes a new file and renames it
    over the log, so readers (no lock) see the old file or the new one, never a half. The prune
    runs when the oldest row is past twice SHEEP_KEEP, so about once a day, not on every append."""
    d = sheep_dir()
    if not d:
        return
    path = d / "deploys.jsonl"
    now = time.time()
    row = {"ts": round(now, 1), "by": by, "ok": bool(ok), "what": what[:80]}
    if not ok:
        m = _SHEEP_RETRY_RE.search(err or "")
        row["until"] = round(now + (int(m.group(1)) if m else SHEEP_REFUSED_HOLD), 1)
    try:
        import fcntl
        d.mkdir(parents=True, exist_ok=True)
        with open(d / "deploys.lock", "a") as lk:
            fcntl.flock(lk, fcntl.LOCK_EX)
            with open(path, "a+") as f:
                f.write(json.dumps(row) + "\n")
                f.seek(0)
                first = f.readline()
            if _sheep_ts(first) < now - 2 * SHEEP_KEEP:
                keep = [l for l in path.read_text().splitlines() if _sheep_ts(l) > now - SHEEP_KEEP]
                tmp = path.with_name("deploys.jsonl.%d.tmp" % os.getpid())
                tmp.write_text("".join(l + "\n" for l in keep))
                tmp.replace(path)
    except OSError:
        pass


def _sheep_ts(line):
    try:
        return float(json.loads(line).get("ts") or 0)
    except (ValueError, TypeError, AttributeError):
        return 0.0


def _sheep_rows(hours=24):
    d = sheep_dir()
    if not d:
        return []
    since = time.time() - hours * 3600
    try:
        lines = (d / "deploys.jsonl").read_text().splitlines()
    except OSError:
        return []
    rows = []
    for l in lines:
        try:
            row = json.loads(l)
            if isinstance(row, dict) and float(row.get("ts") or 0) >= since:
                rows.append(row)
        except (ValueError, TypeError):
            continue
    return rows


def sheep_count(hours=24):
    """This Mac's published deploys in the last `hours` (refusals not counted: they cost no publish)."""
    return sum(1 for r in _sheep_rows(hours) if r.get("ok"))


def sheep_refused_until():
    """The latest `until` of a cap refusal in the log's 24 hours (epoch s), else 0."""
    out = 0.0
    for r in _sheep_rows():
        if not r.get("ok"):
            try:
                out = max(out, float(r.get("until") or 0))
            except (ValueError, TypeError):
                pass
    return out


def sheep_machines():
    """The machines that publish from the account: `sheep/machines` in the config dir, else the
    hosts `lighthouse/hosts` lists, else 1."""
    try:
        n = int(config_line("sheep/machines") or 0)
    except ValueError:
        n = 0
    return max(1, n or len(config_lines("lighthouse/hosts") or []))


def sheep_budget(plan=None):
    """{"count", "cap", "plan", "machines", "helm_limit", "keel_warn", "refused_until"}: this Mac's
    24-hour count against its part of the account's cap (the comment above the caps says why a
    part), and the hold a cap refusal from the server set."""
    plan = plan or _sheep_plan_row(True, None, None, None, time.time())
    machines = sheep_machines()
    cap = int(plan.get("cap") or SHEEP_CAPS["free"])
    return {"count": sheep_count(), "cap": cap, "plan": plan.get("plan") or "unknown", "machines": machines,
            "helm_limit": int(cap * SHEEP_HELM_SHARE / machines), "keel_warn": int(cap * SHEEP_KEEL_WARN / machines),
            "refused_until": sheep_refused_until()}


def sheep_cap_refusal(text):
    """True when a deploy's error reads as the publish cap's refusal: a limit word with "publish"
    or the 24 hours within 40 characters of it."""
    for m in _SHEEP_LIMIT_RE.finditer(text or ""):
        if _SHEEP_CAP_NEAR_RE.search(text[max(0, m.start() - 40):m.end() + 40]):
            return True
    return False


def sheep_cap_line(budget):
    """The words a cap refusal is named with."""
    return ("refused for the account's 24-hour publish cap (%d on spacesheep %s, %s; this Mac %d in 24 h)"
            % (budget["cap"], sheep_plan_words(budget["plan"]), SHEEP_PLAN_URL, budget["count"]))


# ---- machine subject lines on logbook issues and notes (issue-loop S29) -------------------------
SUBJECT_VERSION = 1
SUBJECT_FIELDS = {
    "queue": ("store", "job_id", "qid", "repo", "branch", "tip"),
    "breaker": ("store", "breaker"),
    "step": ("repo", "branch", "tip", "job_id"),
    "landing": ("repo", "branch", "tip"),
    "ask": ("repo", "branch", "ask_head", "ref", "hash"),
}
# issue-loop S34: a note also names the WRITER whose word it is (note_writer) and that writer's STATE, on every kind
_SUBJECT_NOTE_FIELDS = ("writer", "state")
_SUBJECT_SAME = ("kind", "store", "qid", "repo", "branch", "breaker", "ref", "hash")   # what line_writer() compares
SUBJECT_STATES = ("open", "cleared")   # an absent state reads open
_SUBJECT_SHA_FIELDS = frozenset({"tip", "ask_head"})
_SUBJECT_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
_SUBJECT_CAND_RE = re.compile(r"<!--\s*regatta-subject\b")
_SUBJECT_LINE_RE = re.compile(r"^[ \t]*<!-- regatta-subject: (\{.*\}) -->[ \t]*$")


def unmark_subject(text: object) -> str:
    """TEXT with any quoted `<!-- regatta-subject` or `<!-- regatta-settle` broken so untrusted prose never reads as a
    subject line or as settle's marker."""
    if not isinstance(text, str) or not text:
        return ""
    return re.sub(r"<!--(\s*)regatta-(subject|settle)\b", "<!--\\1regatta-\u200b\\2", text)


def _subject_named(d: dict) -> bool:
    """Whether D names anything of its kind: a writer and a state alone name nothing, and a breaker needs both fields."""
    if d["kind"] == "breaker":
        return "store" in d and "breaker" in d
    return any(f in d for f in SUBJECT_FIELDS[d["kind"]])


def subject_mark(d: object) -> str:
    """One `<!-- regatta-subject: {json} -->` line for dict D (`kind` and its known fields), or "" when D is not valid.
    A field absent or empty on D is left out; `tip` (and `ask_head`) is written only when 40 lowercase hex;
    `writer` and `state` (SUBJECT_STATES) may stand on any kind. Never raises."""
    if not isinstance(d, dict):
        return ""
    if "v" in d and not (type(d.get("v")) is int and d.get("v") == SUBJECT_VERSION):
        return ""
    kind = d.get("kind")
    if not isinstance(kind, str) or kind not in SUBJECT_FIELDS:
        return ""
    allowed = SUBJECT_FIELDS[kind] + _SUBJECT_NOTE_FIELDS
    if any(k not in ("v", "kind") and k not in allowed for k in d) or (d.get("state") or "open") not in SUBJECT_STATES:
        return ""
    out = {"v": SUBJECT_VERSION, "kind": kind}
    for f in allowed:
        val = d.get(f)
        if val is None or val == "":
            continue
        if not isinstance(val, str) or any(c in val for c in "\r\n\x00"):
            return ""
        if f in _SUBJECT_SHA_FIELDS and not _SUBJECT_SHA_RE.fullmatch(val):
            continue
        out[f] = val
    if not _subject_named(out):
        return ""
    raw = json.dumps(out).replace("<", r"\u003c").replace(">", r"\u003e").replace("@", r"\u0040")
    return "<!-- regatta-subject: %s -->" % raw


def _subject_pairs(pairs: list) -> dict:
    d = {}
    for k, v in pairs:
        if k in d:
            raise ValueError("duplicate key")
        d[k] = v
    return d


def subject_of(text: object) -> object:
    """The validated subject dict from TEXT when TEXT holds exactly one well-formed `<!-- regatta-subject: {json} -->`
    line of a known version and kind; None otherwise (none, two, malformed JSON, unknown version or bad field). Never raises."""
    if not isinstance(text, str) or not text:
        return None
    if len(_SUBJECT_CAND_RE.findall(text)) != 1:
        return None
    hits = [m.group(1) for ln in re.split(r"\r?\n", text) if "\r" not in ln for m in (_SUBJECT_LINE_RE.match(ln),) if m]
    if len(hits) != 1 or "-->" in hits[0] or "--!>" in hits[0]:
        return None
    try:
        d = json.loads(hits[0], object_pairs_hook=_subject_pairs)
    except (ValueError, TypeError, RecursionError):
        return None
    if not isinstance(d, dict):
        return None
    v = d.get("v")
    if type(v) is not int or v != SUBJECT_VERSION:
        return None
    kind = d.get("kind")
    if not isinstance(kind, str) or kind not in SUBJECT_FIELDS:
        return None
    allowed = SUBJECT_FIELDS[kind] + _SUBJECT_NOTE_FIELDS
    for k, val in d.items():
        if k in ("v", "kind"):
            continue
        if k not in allowed or not isinstance(val, str) or not val or any(c in val for c in "\r\n\x00"):
            return None
        if k in _SUBJECT_SHA_FIELDS and not _SUBJECT_SHA_RE.fullmatch(val):
            return None
    return d if d.get("state", "open") in SUBJECT_STATES and _subject_named(d) else None


# ---- topic notes: one logbook issue several writers hold (issue-loop S34) ------------------------
# Nobody edits what another wrote: each writer appends its own note, a comment ending in its subject line with `writer`
# and `state`, and whether the issue is open is judged afresh from every writer's newest note. The protocol, the same
# for a join, a clear and a back: post the note, read the issue, do what settle() says, read again after a change of
# one's own, stop at the first read that says stand. The last to change the state reads after it, so it sees every note
# posted before that read (docs/issue-loop-2026-11-21.md, the table above S34).
#
# A close event carries no text and a laptop's token is the owner's, so settle() knows its own changes by a marker
# comment naming the event, posted after the change. A state event no marker names is a person's, and stands.
TOPIC_KINDS = ("step", "landing", "queue")
TOPIC_PAGES = 20    # 2,000 open stall issues; past it the listing reads unread, never "none"
TOPIC_SHARED = "topic-shared"   # the label of an issue a second writer joined (S36): added before its note, removed by no writer
NOTE_PAGES = 30     # 3,000 comments, or events, of one issue
NOTE_ROUNDS = 3
SETTLE_NEAR = 120   # s: a change that got no answer is only claimed when its event stands this near to when it was asked
_SETTLE_MARK = "<!-- regatta-settle: %s %d -->"
_SETTLE_RE = re.compile(r"^[ \t]*<!-- regatta-settle: (closed|open) (\d{1,18}) -->[ \t]*\r?$", re.M)
_OWED_KEYS = frozenset({"repo", "number", "subject", "text", "op", "posted", "mark"})
_MARK_KEYS = frozenset({"state", "after", "event", "by", "sure", "asked", "fresh"})


def _login(x: object) -> str:
    return x.strip().lstrip("@").strip().lower() if isinstance(x, str) else ""


def owner_login(line: "str | None" = None) -> "str | None":
    """The owner's GitHub login, lowercased: the first `@login` of `helm/mention` (the line the stall road leads an
    alarm with; LINE where the caller read it), or the line itself when it is a bare login; None when it reads neither (a
    team, `@org/team`, is no login)."""
    line = (config_line("helm/mention") if line is None else line).strip()
    m = re.search(r"@([A-Za-z0-9](?:[A-Za-z0-9-]{0,38}))\b(?![\w-]*/)", line) or re.fullmatch(r"([A-Za-z0-9](?:[A-Za-z0-9-]{0,38}))", line)
    return m.group(1).lower() if m else None


def note_logins() -> tuple:
    """(logins, None): whose notes count, the registry's machine account and the owner's login; (None, why) where
    either source is there and does not read, since a note wrongly ignored could close a live issue."""
    reg, torn = read_registry()
    lines, why = config_read("helm/mention")
    if torn or why:
        return None, "the registry does not read" if torn else "helm/mention does not read"
    me, owner = (reg or {}).get("machine_account"), owner_login(lines[0]) if lines else ""
    if owner is None or me is not None and not isinstance(me, str):
        return None, NO_MENTION_LOGIN if owner is None else "the registry's machine_account is no login"
    got = {_login(me), owner} - {""}
    return (got, None) if got else (None, NO_LOGINS)


NO_MENTION_LOGIN = "helm/mention names no login"
NO_LOGINS = "neither a machine account nor the owner's login is configured"


def note_writer(kind: str, *parts: object) -> str:
    """The writer's name in a note, or "" when a part is missing. A writer is one record that holds the issue: `helm`
    and its row's yard and ekey, `queue` and the card's qid and branch, `breaker` and its name, `ask` and its ref and
    question hash. Only the last part may hold a `|`, so two records never share a name."""
    if not parts or any(not isinstance(p, str) or not p for p in parts) or any("|" in p for p in parts[:-1]):
        return ""
    return "|".join((kind,) + parts)


def filing_writer(kind: str, *parts: object) -> str:
    """note_writer() for a subject line about to go out, or "" where this host's config names no login whose notes count:
    note() could never settle there, so an issue filed without a writer keeps closing by issue_state (issue-loop S35). A
    config that only did not read now still names its writer: a line without one would hold a shared issue for good."""
    return "" if note_logins()[1] in (NO_MENTION_LOGIN, NO_LOGINS) else note_writer(kind, *parts)


def notes_count(gh_api: object, repo: "str | None") -> tuple:
    """(True or False, None): whether this host's own notes count, its token's login being one of note_logins(); (None, why)
    while that does not read. A writer asks before it posts: a host that answers False could settle nothing, so it changes
    an issue as it did before S35. So does a token with no user of its own (an app's) that reads REPO, the logbook: GitHub
    refuses it /user with a 403 that says so in words. Any other 403 (a rate limit's, which may end before the next call) is
    no answer. (A comment sent as the machine account counts wherever the token's own login does.)"""
    logins, why = note_logins()
    if why:
        return (False, None) if why in (NO_MENTION_LOGIN, NO_LOGINS) else (None, why)
    _, me, unread = gh_api("GET", "/user")
    who = _login(me.get("login")) if isinstance(me, dict) else ""
    said = "%s %s" % (unread, me.get("message") if isinstance(me, dict) else "")
    if unread and repo and re.search(r"\bHTTP 403\b", unread) and "not accessible by integration" in said \
            and not gh_api("GET", "/repos/" + repo)[2]:
        return False, None
    return (None, "whose token this is: %s" % (unread or "no login")) if unread or not who else (who in logins, None)


def note_gone(gh_api: object, repo: str, why: object) -> bool:
    """Whether WHY, what a note() on an issue of REPO stopped at, says the issue is gone for good, so that what it owes can
    be dropped: an HTTP 410, or a 404 while the same token still reads REPO (a private one answers 404 once access is lost)."""
    hit = re.search(r"\bHTTP (404|410)\b", why) if isinstance(why, str) else None
    if not hit or hit.group(1) == "410":
        return bool(hit)
    status, _, unread = gh_api("GET", "/repos/" + repo)
    return status == 200 and not unread


def _gh_rows(gh_api: object, path: str, pages: int) -> tuple:
    """([row], None) of every page of PATH, or (None, why): a page that does not read, or more than PAGES full ones."""
    out = []
    for page in range(1, pages + 1):
        _, data, why = gh_api("GET", "%s%sper_page=100&page=%d" % (path, "&" if "?" in path else "?", page))
        if why or not isinstance(data, list) or not all(isinstance(x, dict) for x in data):
            return None, "page %d: %s" % (page, why or "no list")
        out += data
        if len(data) < 100:
            return out, None
    return None, "over %d pages" % pages


def _by(row: dict, key: str, logins: object) -> bool:
    who = row.get(key)
    return isinstance(who, dict) and _login(who.get("login")) in logins


def topic_of(subject: object) -> "tuple | None":
    """(repo, branch) of a step, landing or queue SUBJECT; None for any other kind, or where it lacks either."""
    if not isinstance(subject, dict) or subject.get("kind") not in TOPIC_KINDS:
        return None
    topic = (subject.get("repo"), subject.get("branch"))
    return topic if all(isinstance(x, str) and x for x in topic) else None


def topic_issue(gh_api: object, repo: str, topic: "tuple | None", seen: "dict | None" = None) -> tuple:
    """(number, None) of REPO's open `stall` issue whose body subject is on TOPIC (the newer of two), (None, None) when
    none is, (None, why) when the listing or whose notes count did not read: the caller opens as it would alone. An issue
    whose body names no writer (filed before S35) is no one's to join: its closer reads no notes. SEEN is
    a dict the caller keeps for one pass, so its first call lists and the rest read that; a caller that opens an issue
    in the pass says so (topic_opened). SEEN also holds each issue's title and whether it is shared (`info`). The list is GitHub's own, never its search, so no index lags. One of more
    than a page is read twice and both are matched: an issue closed between two page reads moves the next page's first
    row onto the page already read."""
    if not topic:
        return None, None
    seen = {} if seen is None else seen
    if "topics" not in seen:
        topics, info = {}, {}
        logins, why = note_logins()
        if not why:
            path = "/repos/%s/issues?state=open&labels=stall&sort=created&direction=desc" % repo
            rows, why = _gh_rows(gh_api, path, TOPIC_PAGES)
            if rows and len(rows) >= 100:
                again, why = _gh_rows(gh_api, path, TOPIC_PAGES)
                rows += again or []
            for it in rows or [] if not why else []:
                d, n = subject_of(it.get("body")), it.get("number")
                on = topic_of(d)
                if on and d.get("writer") and type(n) is int and "pull_request" not in it and _by(it, "user", logins):
                    topics[on] = max(n, topics.get(on, 0))
                    info[n] = {"title": str(it.get("title") or ""), "shared": issue_shared(it)}
        seen.update(topics=topics, info=info, why=why)
    n = seen["topics"].get(tuple(topic))
    return n, None if n else seen.get("why")


def topic_opened(seen: dict, subject: object, number: int, title: str) -> None:
    """Issue NUMBER, just filed under SUBJECT, put in SEEN, so that a second record of its topic joins it in the same pass."""
    topic = topic_of(subject)
    if topic and subject.get("writer") and "topics" in seen:
        seen["topics"][topic] = number
        seen["info"][number] = {"title": title, "shared": False}


def issue_shared(issue: object) -> bool:
    """Whether ISSUE, as GitHub lists it, carries TOPIC_SHARED: other writers' notes may hold it, so only note() closes it."""
    labels = issue.get("labels") if isinstance(issue, dict) else None
    return any((x.get("name") if isinstance(x, dict) else x) == TOPIC_SHARED for x in labels or [])


def topic_join(gh_api: object, repo: str, number: int, subject: dict, text: str, ask: object, owed: "dict | None" = None,
               again: bool = False, save: object = None) -> dict:
    """SUBJECT's writer joins issue NUMBER of REPO, another writer's (issue-loop S36): the TOPIC_SHARED label, then its `open`
    note() (AGAIN: OWED is that note already, finished and not posted anew). note()'s answer, with
      joined   True: the note holds the issue. False: it does not (the label or whose notes count did not go through, the note
               is not there, the issue is closed): the caller opens its own issue, and `owed` is the marker of an earlier
               change here at most. None: whether the note went out cannot
               be told: the caller opens nothing, keeps `owed` and asks once more with AGAIN, which never answers None."""
    counts, why = notes_count(gh_api, repo)
    if counts and not again:   # AGAIN: the label went on before that note was tried
        _, _, no = gh_api("POST", "/repos/%s/issues/%d/labels" % (repo, number), {"labels": [TOPIC_SHARED]})
        why = "the label: %s" % no if no else None
    if not counts or why:   # an issue no label marks would be closed over this writer's note
        return {"verdict": "refused", "state": None, "posted": False, "owed": owed, "joined": False,
                "why": why or "this host's notes do not count"}
    got = note_owed(gh_api, repo, number, owed, ask, save) if again else \
        note(gh_api, repo, number, dict(subject, state="open"), text, ask, owed=owed, save=save)
    if got["posted"] is False:
        return dict(got, joined=False, owed=got["owed"] if (got["owed"] or {}).get("mark") else None)
    if got["posted"] is None:
        return dict(got, joined=False if again else None)
    return dict(got, joined=got["verdict"] in ("stand", "owed") and got["state"] != "closed")


def line_writer(d: dict, filed: "dict | None") -> str:
    """The writer of the note D on an issue filed under subject FILED: the one it names, else FILED's where D is about the
    very thing FILED is (an `Again on` by a host that runs older code, or whose config names no login), else "". Only where
    the subject's fields make the writer (a queue card, a breaker, an ask): a step's line does not say which yard's row."""
    who, own = d.get("writer", ""), (filed or {}).get("writer", "")
    same = own.partition("|")[0] == d.get("kind") and all(d.get(f) == filed.get(f) for f in _SUBJECT_SAME)
    return own if same and not who else who


def notes_of(issue: dict, comments: list, logins: object) -> dict:
    """{writer: {"subject", "state", "at", "id"}}: each writer's newest note among ISSUE's body and COMMENTS by a login
    of LOGINS (note_logins), by creation time, then id (the body's is 0). A note that names no writer (filed before S34)
    is line_writer()'s, else the writer ""'s: it holds the issue until its own kind of note clears it. So does a
    body whose subject line no longer reads: a person's edit of it is no clear by the writer who opened the issue."""
    out, filed = {}, subject_of(issue.get("body")) if _by(issue, "user", logins) else None
    for row, rid in [(issue, 0)] + [(c, c.get("id")) for c in comments]:
        d = subject_of(row.get("body")) if type(rid) is int and _by(row, "user", logins) else None
        if d is None and (row is not issue or not _by(row, "user", logins)):
            continue
        d = d or {}
        note_ = {"subject": d, "state": d.get("state", "open"), "at": str(row.get("created_at") or ""), "id": rid}
        who = line_writer(d, filed)
        prev = out.get(who)
        if prev is None or (note_["at"], rid) > (prev["at"], prev["id"]):
            out[who] = note_
    return out


def state_events(rows: list, comments: list, logins: object) -> list:
    """[{"id", "event", "by", "at", "settled"}] of an issue's closes and reopens, oldest first. `by`: the login that did it;
    `settled`: a trusted comment's one settle marker names the event, whatever login the change went out as."""
    marks = set()
    for c in comments:
        hits = _SETTLE_RE.findall(c.get("body") or "") if _by(c, "user", logins) else []
        if len(hits) == 1:
            marks.add((hits[0][0], int(hits[0][1])))
    out = []
    for e in rows:
        if e.get("event") in ("closed", "reopened") and type(e.get("id")) is int:
            who = _login((e.get("actor") or {}).get("login"))
            out.append({"id": e["id"], "event": e["event"], "by": who, "at": e.get("created_at"),
                        "settled": ("closed" if e["event"] == "closed" else "open", e["id"]) in marks})
    return sorted(out, key=lambda e: e["id"])


def settle(notes: dict, state: str, events: list, writer: "str | None" = None) -> str:
    """What the writers' newest NOTES ask of an issue in STATE whose state_events are EVENTS: `close`, `reopen`,
    `closed-under-me` (closed by someone else while WRITER's own note reads open) or `stand`. The newest event decides
    whose the state is: a person's close is never reopened, nor a person's reopen closed, once it is among EVENTS (one
    that lands between a writer's read and its PATCH loses to that change, which is then marked)."""
    last = events[-1] if events else None
    live = any(n["state"] == "open" for n in notes.values())
    if state == "open":
        return "close" if notes and not live and (last is None or last["settled"]) else "stand"
    if live and last and last["event"] == "closed" and last["settled"]:
        return "reopen"
    mine = notes.get(writer) if writer else None
    return "closed-under-me" if mine and mine["state"] == "open" else "stand"


def _near(at: object, asked: object) -> bool:
    """Whether GitHub's stamp AT is within SETTLE_NEAR of the epoch ASKED; one that does not read is not."""
    import calendar
    try:
        return abs(calendar.timegm(time.strptime(at, "%Y-%m-%dT%H:%M:%SZ")) - asked) <= SETTLE_NEAR
    except (TypeError, ValueError, OverflowError):
        return False


def _settle_mark(gh_api: object, base: str, repo: str, number: int, mark: dict, logins: object, ask: object, ours: set) -> tuple:
    """(what is left of MARK, why): the marker comment of one change of ours. MARK is {"state", "after": the newest event
    known before the change, "event": its own once found, "by": the login the change went out as, "sure": the change was
    answered, "asked": when, an epoch, "fresh": it was made in this call}. Its event is one `by` made after `after`: the
    newest right after an answered change, since others may have closed and reopened in between, else the first, since a
    person may have acted since; and of a change that got no answer, only one made about when it was asked, as it may
    never have been made. Another login's is not ours to name. OURS gains the event: the run that made a change knows it
    whether or not a read lists its marker. (A person on the writer's own login cannot be told from it where the same
    change lands between settle's read and an answered PATCH, which GitHub then takes as no change, or within that time
    of one that got no answer, unless GitHub refused it or the read after it still shows the old state.)"""
    if mark["event"] is None:
        rows, why = _gh_rows(gh_api, base + "/events", NOTE_PAGES)
        if why:
            return mark, why
        new = [e for e in state_events(rows, [], logins) if e["id"] > mark["after"]]
        if not new:
            return dict(mark, fresh=False), "its event is not listed yet"
        kind = "closed" if mark["state"] == "closed" else "reopened"
        mine = [e for e in new if e["event"] == kind and e["by"] == mark["by"]] if mark["fresh"] else \
            [e for e in new[:1] if e["by"] == mark["by"] and (mark["sure"] or _near(e["at"], mark["asked"]))]
        if not mine:
            return None, None
        mark = dict(mark, event=mine[-1]["id"], fresh=False)
    ours.add(mark["event"])
    said = "Closed: every note here reads cleared." if mark["state"] == "closed" else "Reopened: a note here reads open."
    _, why = ask.issue_comment(repo, number, "%s\n\n%s" % (said, _SETTLE_MARK % (mark["state"], mark["event"])),
                               op="settle-%d" % mark["event"])
    return (mark, why) if why else (None, None)


def note(gh_api: object, repo: str, number: int, subject: dict, text: str, ask: object, owed: "dict | None" = None,
         once: bool = False, save: object = None) -> dict:
    """Post SUBJECT's writer's note (TEXT, any marker it quotes broken, and the subject line) on issue NUMBER of REPO and
    settle the issue. GH_API is helm's `ask.gh_api` and ASK that module, whose issue_comment posts under an operation
    marker, so a lost reply never posts twice. OWED is what the last call on this issue left. ONCE posts nothing where
    this writer's newest note here says that state already: the issue is only settled by it. SAVE(owed) is called with what
    a run killed from there on would owe: once the note is out, and before each change of the issue's state. Returns
      verdict  `stand`; `closed-under-me`: someone else closed the issue, this writer goes on alone, and its note here
               was cleared so that nothing waits on it; `owed`: it stopped, `why` says where; `refused`: SUBJECT names
               nothing or no writer, or OWED does not read or is another issue's, and nothing was posted;
      state    the issue's state as last read, or None;
      posted   True, False (a full read did not find it, or it went out as a login that does not count here: the caller
               may open an issue instead) or None (it cannot tell);
      owed     None, or a JSON-able dict the caller keeps and hands to note_owed next pass, whatever the verdict. It is
               this issue's alone: with another number it is refused, and nothing is posted;
      already  True where ONCE found the note there, so that nothing was posted.
    A host whose notes count for nothing (notes_count()) has no use for this call."""
    if not subject_mark(subject) or not subject.get("writer"):
        return {"verdict": "refused", "state": None, "posted": False, "why": "the subject names no writer", "owed": owed}
    if owed and not owed_reads(owed):
        return {"verdict": "refused", "state": None, "posted": False, "why": "what was owed does not read", "owed": None}
    if owed and (owed["repo"], owed["number"]) != (repo, number):
        return {"verdict": "refused", "state": None, "posted": None, "why": "what was owed is another issue's", "owed": owed}
    pend = _note_new(repo, number, subject, text, _stale((owed or {}).get("mark")))
    if once:
        pend["posted"], why = _note_there(gh_api, pend)
        if why:
            said = bool(owed and owed["posted"] and all(owed["subject"].get(f) == subject.get(f) for f in _SUBJECT_NOTE_FIELDS))
            return {"verdict": "owed", "state": None, "posted": said, "why": "settle owed on #%d: %s" % (number, why), "already": said,
                    "owed": dict(owed, mark=pend["mark"]) if said else pend}   # a note known to be out stays known
    already = bool(pend["posted"])
    return dict(_note_run(gh_api, pend, ask, save), already=already)


NOT_COUNTED = "its note went out as a login that does not count here"


def _note_there(gh_api: object, pend: dict) -> tuple:
    """(comment id, None) of the newest note of PEND's writer when it says PEND's state already, (None, None) when it says
    another, stands in the issue's body or is not there, (None, why) when the issue does not read."""
    base = "/repos/%s/issues/%d" % (pend["repo"], pend["number"])
    logins, why = note_logins()
    _, issue, why = gh_api("GET", base) if not why else (0, None, why)
    rows, why = _gh_rows(gh_api, base + "/comments", NOTE_PAGES) if not why else (None, why)
    if why or not isinstance(issue, dict):
        return None, why or "the issue does not read"
    mine = notes_of(issue, rows, logins).get(pend["subject"]["writer"])
    return (mine["id"], None) if mine and mine["id"] and mine["state"] == pend["subject"]["state"] else (None, None)


def note_owed(gh_api: object, repo: str, number: int, owed: dict, ask: object, save: object = None) -> dict:
    """Finish the note() that left OWED; the same answer. Nothing is posted twice. SAVE as note()'s."""
    if not owed_reads(owed):
        return {"verdict": "refused", "state": None, "posted": None, "why": "what was owed does not read", "owed": None}
    if (owed["repo"], owed["number"]) != (repo, number):
        return {"verdict": "refused", "state": None, "posted": None, "why": "what was owed is another issue's", "owed": owed}
    return _note_run(gh_api, dict(owed, mark=_stale(owed["mark"])), ask, save)


def note_later(repo: str, number: int, subject: dict, text: str, owed: "dict | None" = None) -> dict:
    """What a note() that could not start yet owes, for note_owed: nothing was posted. OWED as note()'s: its marker is kept."""
    return _note_new(repo, number, subject, text, _stale((owed or {}).get("mark")))


def owed_reads(owed: object) -> bool:
    """Whether OWED is what a note that stopped left: every key, a subject with its writer and state, a whole mark."""
    if not isinstance(owed, dict) or not _OWED_KEYS <= set(owed) or not subject_mark(owed["subject"]):
        return False
    d, mark, posted = owed["subject"], owed["mark"], owed["posted"]
    if not d.get("writer") or d.get("state") not in SUBJECT_STATES or type(owed["number"]) is not int \
            or not isinstance(owed["text"], str) or not isinstance(owed["op"], str) or not owed["op"] \
            or not (posted is None or type(posted) is int):
        return False
    return mark is None or isinstance(mark, dict) and _MARK_KEYS <= set(mark) and mark["state"] in ("closed", "open") \
        and type(mark["after"]) is int and type(mark["asked"]) is int and isinstance(mark["by"], str) \
        and (mark["event"] is None or type(mark["event"]) is int)


def _stale(mark: "dict | None") -> "dict | None":
    """MARK as a later call takes it up: no longer made just now, so its event is the first, not the newest."""
    return dict(mark, fresh=False) if mark else None


def _note_new(repo: str, number: int, subject: dict, text: str, mark: "dict | None") -> dict:
    import uuid
    subject = dict(subject, state=subject.get("state") or "open")
    return {"repo": repo, "number": number, "subject": subject, "text": unmark_subject(text),
            "op": "note-" + uuid.uuid4().hex, "posted": None, "mark": mark}


def _note_run(gh_api: object, pend: dict, ask: object, save: object = None) -> dict:
    """The protocol over PEND, the note under way (_note_new): what is left of it is what a stop hands back."""
    repo, number, writer, state = pend["repo"], pend["number"], pend["subject"]["writer"], None
    base = "/repos/%s/issues/%d" % (repo, number)

    def answer(verdict: str, why: "str | None" = None, owed: "dict | None" = None, posted: "bool | None" = True) -> dict:
        return {"verdict": verdict, "state": state, "posted": posted, "why": why, "owed": owed}

    def stop(why: str, posted: "bool | None" = True) -> dict:
        return answer("owed", "settle owed on #%d: %s" % (number, why), pend, posted)

    if not pend["posted"]:
        cid, why = ask.issue_comment(repo, number, "%s\n\n%s" % (pend["text"], subject_mark(pend["subject"])), op=pend["op"])
        if why:   # one more look: found is posted, a full read without it is not, no read cannot tell
            cid, unread = ask.comment_by_op(repo, number, pend["op"])
            if not cid:
                return stop("the note: %s" % why, None if unread else False)
        pend["posted"] = cid
        if save:
            save(dict(pend))
    logins, why = note_logins()
    if why:
        return stop(why)
    ours = set()
    for _ in range(NOTE_ROUNDS):
        why = "three rounds did not settle it"
        if pend["mark"]:
            pend["mark"] = _settle_mark(gh_api, base, repo, number, pend["mark"], logins, ask, ours)[0]
        # the comments last: a change in between shows as a state its events do not bear out, never as a missing marker
        rows, unread = _gh_rows(gh_api, base + "/events", NOTE_PAGES)
        _, issue, no = gh_api("GET", base) if not unread else (0, None, unread)
        comments, unread = _gh_rows(gh_api, base + "/comments", NOTE_PAGES) if not no else (None, no)
        if unread or not isinstance(issue, dict) or issue.get("state") not in ("open", "closed"):
            return stop(unread or "the issue does not read")
        state, notes, events = issue["state"], notes_of(issue, comments, logins), state_events(rows, comments, logins)
        if notes.get(writer, {"id": -1})["id"] < pend["posted"]:
            if any(c.get("id") == pend["posted"] for c in comments):
                return stop(NOT_COUNTED, False)
            _, _, gone = gh_api("GET", "/repos/%s/issues/comments/%d" % (repo, pend["posted"]))
            if gone and re.search(r"\bHTTP 4(?:04|10)\b", gone):
                pend["posted"] = None   # deleted: the next pass posts it again; one only not listed yet keeps its id
                return stop("its note was deleted", None)
            return stop("its note is not among the comments read")
        if (state == "closed") != bool(events and events[-1]["event"] == "closed"):
            why = "the issue's state and its events disagree"
            continue
        after = events[-1]["id"] if events else 0
        if pend["mark"] and pend["mark"]["event"] is None and after > pend["mark"]["after"]:
            why = "the event of its last change is not read"   # the newest may be ours: never judged as a person's
            continue
        unlisted = after in ours and not events[-1]["settled"]
        if unlisted:
            events[-1]["settled"] = True   # though its marker is not posted, listed or counted yet
        if pend["mark"] and not pend["mark"]["sure"] and after <= pend["mark"]["after"] and state != pend["mark"]["state"]:
            pend["mark"] = None   # the change that got no answer was not made
        # a comment list may lag behind the issue: another writer's live note could be the one it lacks
        if len(comments) < (issue.get("comments") or 0) and all(x["state"] != "open" for x in notes.values()):
            return stop("the comments read are fewer than the issue counts")
        verdict = settle(notes, state, events, writer)
        if verdict == "close" and unlisted:
            return stop("the marker of its last change is not among the comments read")
        if verdict == "closed-under-me" and pend["subject"]["state"] == "open":
            # a close in flight, its marker still to come, reads the same: a note left open here would have its
            # closer reopen an issue nobody then clears
            left = _note_run(gh_api, _note_new(repo, number, dict(pend["subject"], state="cleared"),
                                               "Closed here: this goes on without this issue.", pend["mark"]), ask, save)
            return dict(left, verdict=verdict, posted=True)
        if verdict not in ("close", "reopen"):
            return answer("stand", None if not pend["mark"] else "settle owed on #%d: its marker" % number,
                          pend if pend["mark"] else None)
        if pend["mark"]:
            return stop("the marker of its last change is not posted")
        want = "closed" if verdict == "close" else "open"
        # the change's own login, never the note's: a comment may go out as the machine account where a change goes
        # out as the owner (machine-voice, above)
        _, me, unread = gh_api("GET", "/user")
        by = _login(me.get("login")) if isinstance(me, dict) else ""
        if unread or not by:
            return stop("whose token this is: %s" % (unread or "no login"))
        asked = int(time.time())
        if save:   # as a change that got no answer: the next pass reads whether it was made
            save(dict(pend, mark={"state": want, "after": after, "event": None, "by": by, "asked": asked, "sure": False, "fresh": False}))
        status, _, failed = gh_api("PATCH", base, {"state": want})
        if failed:   # refused, or the issue still reads as it was: nothing changed, so nothing to mark
            refused = 400 <= status < 500 or re.search(r"\bHTTP 4\d\d\b", failed)
            _, now, unread = gh_api("GET", base) if not refused else (0, None, None)
            if refused or not unread and isinstance(now, dict) and now.get("state") == state:
                return stop("the %s: %s" % (want, failed))
        pend["mark"] = {"state": want, "after": after, "event": None, "by": by, "asked": asked, "sure": not failed,
                        "fresh": not failed}
        pend["mark"] = _settle_mark(gh_api, base, repo, number, pend["mark"], logins, ask, ours)[0]
        if failed:
            return stop("the %s: %s" % (want, failed))
    return stop(why)
