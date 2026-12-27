"""A module's references into the overlay's checkout, against an allow-list (coding-deps-test, 2026-11-11).

The owner said it three times, the last on 2026-10-27: a regatta module does not gain new dependencies
on the overlay (the private knowledge checkout a Mac's bootstrap installs). This lint counts each kind
of reference per file and fails on any count the allow-list does not hold, so a new one is a reviewed
change to overlay_refs.txt (on autofinish_exclude, so no branch widens the list unattended), never a quiet one.
It runs twice: as its own command on the check line, which wharf-runs' check runs on the Mac beside CI (its
LOCAL_COMMANDS, as the publish gate), and in the core's suite, whose CI run has no marker and so judges every
kind but the name.

Kinds, each counted per file tracked under modules/:
  name    the overlay checkout's folder name as a word (its path's `<name>/`, `projects/<name>` and the
          bare repo name alike). The name is a private word, so this file never spells it: when neither
          --name nor --marker is given, it is read from the config dir's `wharf-runs/launcher-bin` (its
          parent folder's name, so a flipped Mac whose overlay marker moved off the layer still judges
          the same word; coding-scope S2), else `regatta/overlay` (REGATTA_CONFIG, else .config/regatta
          in the home folder). Without either, the kind is skipped with one line on stderr. CI has neither
          (check.yml gives each job a fresh config dir), so this kind is judged by the check line's own
          run on a Mac, never by CI. Only in the private repo (a .helloworld/ beside the root): the
          allow-list holds this owner's overlay, so the public twin, whose user's overlay may have any
          name, skips the kind unless --name is given. Every file; a tracked link is judged by the path
          it holds, never by its target's text.
  root    any mention of the core's overlay_root (or legacy_root, its old name) — a call, a getattr's
          string, an alias — and a call of a module's own wrapper, `overlay(…)` or `_overlay(…)`, qualified
          or not (account's, sheep's, atlaslib's): each hands a module the overlay's path or says whether it
          is installed. Code only: not tests/, bench/, golden/ or a .md file; a line starting `#` is not
          counted, a docstring or a `//` line is.
  marker  the `regatta/overlay` marker spelt out (`regatta/overlay`, or "regatta" and "overlay" joined by
          `/` or as two arguments), which a module reads or tests for to find the overlay without the
          core. Code only, as root.
Out of scope: a config key that names the overlay's checkout by its role (atlas/layer), a path a module
is handed through a config link (the overlay's bootstrap.sh --check judges its settings/ links), the core's
overlay_installed() (the core's own marker test), and a reference split over lines or built from variables:
matching is per line, on the text. A count is per file, so a reference that replaces one removed from the same
file in the same change keeps the count: a review of the diff, not this lint, sees that swap.

An allow-list line is `<kind> <file> <count> — <reason>`; `#` starts a comment. A file that is absent is
skipped only where the root has no .helloworld/ (the public twin, which lacks the private files); in the
private repo its line is stale. A count above the list's is a new reference; one below it is a stale line,
to be lowered in the same change that removed the reference. Both fail.

    python3 overlay_refs.py <repo root> [--allow FILE] [--marker FILE | --name WORD]

Exit 0 clean, 3 on a finding, 2 when the allow-list or a marker that exists does not read; any other
non-zero is a crash, never a verdict.
"""
import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT_RE = re.compile(r"\b(?:overlay_root|legacy_root)\b|(?<!\w)_?overlay\((?!s\))")   # never prose's overlay(s)
MARKER_RE = re.compile(r"""regatta/overlay(?![\w-])|["']regatta["']\s*[/,]\s*["']overlay["']""")
FINDING, UNREAD = 3, 2


class Unread(Exception):
    """An input that exists and does not read: never a pass."""
DOC_DIRS = {"tests", "bench", "golden"}
LINE = re.compile(r"^(name|root|marker)\s+(\S+)\s+(\d+)\s+—\s+\S")


def tracked(root):
    """Files under modules/ git tracks or would (no caches, no node_modules); a plain walk where git cannot answer."""
    top = subprocess.run(["git", "-C", str(root), "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    if top.returncode == 0 and Path(top.stdout.strip()).resolve() == Path(root).resolve():
        r = subprocess.run(["git", "-C", str(root), "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--",
                            "modules"], capture_output=True, text=True)   # a file not yet added is judged too
        if r.returncode == 0:
            return [p for p in r.stdout.split("\0") if p]
    return sorted(str(p.relative_to(root)) for p in (root / "modules").rglob("*")
                  if (p.is_file() or p.is_symlink()) and "__pycache__" not in p.parts and "node_modules" not in p.parts)


def is_code(rel):
    parts = Path(rel).parts
    return not rel.endswith(".md") and not DOC_DIRS.intersection(parts[2:-1])


def counts(root, files, name):
    """{(kind, file): n}, each match counted, only where n > 0."""
    name_re = re.compile(r"(?<![\w-])%s(?![\w-])" % re.escape(name)) if name else None
    out = {}
    for rel in files:
        path = root / rel
        try:
            # a link is the path it holds (a link into the overlay is a reference, dangling or not); a
            # file that is not UTF-8 is still read, its odd bytes kept, never skipped whole
            text = os.readlink(path) if path.is_symlink() else path.read_text(encoding="utf-8", errors="surrogateescape")
        except OSError:
            continue   # a file gone between the listing and the read holds nothing
        code = is_code(rel)
        for line in text.splitlines():
            n = len(name_re.findall(line)) if name_re else 0
            if n:
                out[("name", rel)] = out.get(("name", rel), 0) + n
            if not code or line.lstrip().startswith("#"):
                continue
            for kind, pat in (("root", ROOT_RE), ("marker", MARKER_RE)):
                n = len(pat.findall(line))
                if n:
                    out[(kind, rel)] = out.get((kind, rel), 0) + n
    return out


def allowed(path):
    """{(kind, file): n} and the lines that do not read, as problems."""
    out, bad = {}, []
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise Unread("the allow-list %s does not read (%s)" % (path, e))
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = LINE.match(line)
        if not m:
            bad.append("%s:%d: not `<kind> <file> <count> — <reason>`" % (Path(path).name, n))
        elif (m.group(1), m.group(2)) in out:
            bad.append("%s:%d: %s %s listed twice" % (Path(path).name, n, m.group(1), m.group(2)))
        else:
            out[(m.group(1), m.group(2))] = int(m.group(3))
    return out, bad


def _read_path_line(path, label):
    """First non-blank line of PATH as a Path; None only where PATH does not exist. A file that is a
    directory, a dangling link, undecodable or blank raises Unread: read as absent, it would drop the
    name kind without a word."""
    p = Path(path)
    if not os.path.lexists(p):
        return None
    try:
        v = next((l.strip() for l in p.read_text(encoding="utf-8-sig").splitlines() if l.strip()), "")
    except (OSError, UnicodeDecodeError) as e:
        raise Unread("the %s %s does not read (%s)" % (label, path, e))
    if not Path(v).name:
        raise Unread("the %s %s names no path" % (label, path))
    return Path(v)


def marker_name(path):
    """The overlay checkout's folder name from the marker's first line; None only where there is no marker."""
    v = _read_path_line(path, "marker")
    return v.name if v is not None else None


def launcher_bin_name(path):
    """The launcher repo's folder name from `wharf-runs/launcher-bin` (its parent folder's basename, since
    the key holds `<repo>/bin`); None only where the key file is absent. Present and unreadable or lacking
    a parent folder name raises Unread rather than silently falling back to the overlay marker."""
    v = _read_path_line(path, "launcher-bin")
    if v is None:
        return None
    parent = Path(os.path.normpath(os.path.expanduser(str(v)))).parent.name
    if not parent or parent in (".", ".."):
        raise Unread("the launcher-bin %s names no repo" % path)
    return parent


def problems(root, allow_path, name):
    root = Path(root)
    have = counts(root, tracked(root), name)
    want, out = allowed(allow_path)
    twin = not (root / ".helloworld").is_dir()   # the gate's own lists are never published
    for key in sorted(set(have) | set(want)):
        kind, rel = key
        if kind == "name" and not name:
            continue
        if key not in have and not (root / rel).exists() and twin:
            continue   # a private file the twin does not carry
        h, w = have.get(key, 0), want.get(key, 0)
        if h > w:
            out.append("%s %s: %d found, %d allowed — a new reference into the overlay: remove it, or add the "
                       "reviewed line with its reason" % (kind, rel, h, w))
        elif h < w:
            out.append("%s %s: %d found, %d allowed — a stale line: lower its count" % (kind, rel, h, w))
    return out


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("root")
    ap.add_argument("--allow", default=str(HERE / "overlay_refs.txt"))
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--marker", help="the regatta/overlay marker whose path names the overlay (default: the config dir's)")
    g.add_argument("--name", help="the overlay checkout's folder name (a suite's stand-in)")
    a = ap.parse_args(argv)
    launcher_bin = None
    if not a.name and not (Path(a.root) / ".helloworld").is_dir():
        a.marker = None   # the public twin: the name kind is the private repo's (its allow-list is this owner's)
    elif not a.name and not a.marker:
        cfg = os.path.expanduser(os.environ["REGATTA_CONFIG"]) if os.environ.get("REGATTA_CONFIG") \
            else os.path.join(str(Path.home()), ".config", "regatta")   # the core's CONFIG, spelt apart for the gate
        launcher_bin = os.path.join(cfg, "wharf-runs", "launcher-bin")
        a.marker = os.path.join(cfg, "regatta", "overlay")
    try:
        name = (a.name or (launcher_bin_name(launcher_bin) if launcher_bin else None)
                or (marker_name(a.marker) if a.marker else None))
        if not name:
            print("overlay_refs: no overlay named here: the name kind is not checked", file=sys.stderr)
        out = problems(a.root, a.allow, name)
    except Unread as e:
        print("overlay_refs: %s — nothing judged" % e, file=sys.stderr)
        return UNREAD
    if out:
        print("\n".join(out))
    return FINDING if out else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
