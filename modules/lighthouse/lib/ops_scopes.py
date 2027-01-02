"""ops_scopes: a confidential scope's issues leave nothing in the desk's shared log dir (docs/issue-desk-one-scope-2027-01-01.md,
S7). Loaded by bin/ops, whose `ingest` asks one Scopes a pass, made from the one registry that pass read.

  where   the intake's rows and state, the classifier's state and its verdicts of a scope's repos stand under the same four
          names in `.git/ops-desk` of one of the scope's own checkouts on this host, which the scope's fence closes to every
          other session. `scope` there names it: a checkout that holds another scope's words is never used. A repo two
          confidential scopes hold, and a scope with no checkout here, have no such folder: their issues are not read. Where
          the checkout leaves the scope or the registry, the whole folder goes on to one the scope still holds (`rehome`). Two
          scopes that trade their only checkouts here both stop, and the job's line says so: neither has a place to go first.
  move    `settle`, at the start of every ingest pass: what the shared files still hold of a scope goes into its folder, is read
          back and counted per repo, and only then leaves the shared file. A scope whose move fails is not read in that pass and
          keeps its shared rows, so the next pass finds them; a copy cut short is not written twice. A moved row's line is
          blanked where it stands, never cut out: the classifier and `ops issues` keep byte offsets into intake.jsonl, and other
          passes append to both files meanwhile.
  said    the shared log hears a scope's name, how many rows moved, and read or not, a folder started, and how many
          others stand that no pass reads; the counts per repo go to its desk.log.
"""
from collections import Counter
import json
import os
from pathlib import Path
import shutil
import stat
import time
from typing import Any, Dict, Iterable, List, Optional, Tuple

STATE = "intake-state.json"
CLASSIFIED = ("done", "aside", "pending", "cand")   # classify-state.json's parts keyed by `<repo>#<n>`
ODD = (OSError, ValueError)   # a file that does not read or take a word: that scope's own failure


def owed(c: Any) -> bool:
    """Whether the classifier's candidate C holds a label the desk put and must take back: classify does, then it is gone."""
    return isinstance(c, dict) and c.get("by") == "desk" and c.get("state") in ("labelled", "unlabel")


def marked(top: Path) -> str:
    """The scope whose words checkout TOP holds: "" for none, "?" where that does not read."""
    try:
        return (top / ".git" / "ops-desk" / "scope").read_text(encoding="utf-8").strip()
    except (FileNotFoundError, NotADirectoryError):
        return ""
    except ODD:
        return "?"


def mark_in(top: Path) -> Optional[str]:
    """`marked` for a checkout of a scope: None where no checkout stands at TOP, "?" too where it does not open."""
    try:
        return marked(top) if stat.S_ISDIR(os.stat(top / ".git").st_mode) else None
    except (FileNotFoundError, NotADirectoryError):
        return None
    except ODD:
        return "?"


def load(path: Path) -> Dict[str, Any]:
    """The JSON object at PATH, {} where there is none; ValueError for anything else: never taken for empty and written over."""
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except RecursionError:
        raise ValueError("%s is nested too deep" % path.name)
    if not isinstance(d, dict):
        raise ValueError("%s is not a JSON object" % path.name)
    return d


def save(path: Path, d: Dict[str, Any]) -> None:
    """D at PATH in one rename, as open to others as it was: a new file is this user's alone."""
    tmp, mode = path.with_name(path.name + ".tmp"), path.stat().st_mode & 0o777 if path.exists() else 0o600
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode), "w", encoding="utf-8") as f:
        f.write(json.dumps(d, indent=1, sort_keys=True) + "\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def lines_of(path: Path) -> List[bytes]:
    try:
        return path.read_bytes().split(b"\n")
    except FileNotFoundError:
        return [b""]


def within(src: Path, dst: Path) -> bool:
    """Whether every file under SRC stands under DST with the same bytes."""
    return all((dst / p.relative_to(src)).is_file() and (dst / p.relative_to(src)).read_bytes() == p.read_bytes()
               for p in src.rglob("*") if p.is_file())


def add_lines(path: Path, lines: List[bytes]) -> None:
    """LINES at PATH's end, on lines of their own after one cut short."""
    if lines:
        head = b"\n" if lines_of(path)[-1] else b""
        with open(os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600), "ab") as f:
            f.write(head + b"\n".join(lines) + b"\n")
            f.flush()
            os.fsync(f.fileno())


def open_rows(o: Any, rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The intake or verdict ROWS of no confidential scope, by the registry as it reads now: Refused on a torn one."""
    reg, torn = o.common.read_registry()
    if torn:
        raise o.Refused("the registry cannot be read (a torn registry is no fence)")
    reg = reg or {}
    shut = Scopes(o, reg, o.extra_repos(reg.get("repos") or {}, reg=reg, host=o.common.host_name()))
    return [r for r in rows if shut.of_row(r) is None]


class Scopes:
    """Whose each repo is, by registry REG. EXTRAS: the intake's sources beside it (the logbook, beacon's sink), always open."""

    def __init__(self, o: Any, reg: Dict[str, Any], extras: Iterable[str] = (), host: Optional[str] = None) -> None:
        self.o, self.reg, self.extras, self.host = o, reg, set(extras), host
        self.names = sorted(o.common.confidential_scopes(reg=reg))
        self.repos = reg.get("repos") if isinstance(reg.get("repos"), dict) else {}
        self.failed: Dict[str, str] = {}   # scope -> why this pass leaves it alone
        self.was: Dict[str, Optional[str]] = {}   # a repo the registry names no more -> the scope its rows say
        self.moved: Dict[str, int] = {}
        self.left: Dict[str, int] = {}     # scope -> what stays in the shared files, with no folder to take it
        self.begun: List[str] = []         # scopes whose folder this pass started
        self.more: Dict[str, int] = {}     # scope -> the folders marked for it beside the one in use
        self.stray = 0                     # folders marked for a scope the registry does not name
        self._held: Dict[str, List[str]] = {}
        self._home: Dict[str, Optional[Path]] = {}
        slugs = {e["github"].lower(): k for k, e in self.repos.items() if isinstance(e, dict) and isinstance(e.get("github"), str)}
        self.slugs, owners = slugs, {}
        for slug, k in slugs.items():
            owners.setdefault(slug.split("/")[0], set()).add(tuple(self.holders(k)))
        # an owner every listed repo of which is confidential: a repo of theirs the registry does not list is closed too
        self.owners = {w: sorted({n for h in hs for n in h}) for w, hs in owners.items() if all(hs)}

    def holders(self, key: str) -> List[str]:
        """Every confidential scope that holds registry key KEY."""
        if key not in self._held:
            self._held[key] = [] if key in self.extras else [n for n in self.names if self.o.common.scope_of_repo(
                key, reg={"scopes": {n: self.reg["scopes"][n]}, "repos": self.repos})[0]]
        return self._held[key]

    def of(self, repo: Any, slug: Any = None) -> Optional[str]:
        """The confidential scope a row of REPO (a registry key) or SLUG is of: None for an open one, "" for two scopes'."""
        if isinstance(repo, str) and repo in self.extras:
            return None
        held = self.holders(repo) if isinstance(repo, str) and repo else []
        if not held and isinstance(slug, str) and slug:
            key = self.slugs.get(slug.lower())
            held = self.holders(key) if key else self.owners.get(slug.lower().split("/")[0], ())
        return (held[0] if len(held) == 1 else "") if held else None

    def of_row(self, r: Dict[str, Any]) -> Optional[str]:
        """`of` for an intake or a verdict row: one of a repo the registry names no more is its own `scope`'s, and a Project's
        draft, which has no repo, its owner's."""
        repo, slug, project = r.get("repo"), r.get("slug"), r.get("project")
        if not repo and not slug and isinstance(project, str):
            slug = project.partition("/")[2]
        name = self.of(repo, slug)
        gone = name is None and isinstance(repo, str) and repo not in self.repos and repo not in self.extras
        return r["scope"] if gone and r.get("scope") in self.names else name

    def folder(self, name: str) -> Optional[Path]:
        """The folder of scope NAME's words: the one in use, else one in the first checkout here of a repo it alone holds that
        holds no other scope's. None too, with none in use, while one is marked for a scope the registry does not name: NAME
        under its old name, as far as this can tell, so its words are not started over."""
        if name not in self._home:
            found = {t: mark_in(t) for t in (self.o.common.PROJECTS / k for k in self.repos if self.holders(k) == [name])}
            tops = {t: m for t, m in found.items() if m is not None}
            top = next((t for t in tops if tops[t] == name), None)
            if top is None and "?" in tops.values():
                self.failed.setdefault(name, "a checkout of it, or the mark in it (.git/ops-desk/scope), does not read")
            elif top is None and set(tops.values()) - {"", *self.names}:
                self.failed.setdefault(name, "the mark in a checkout of it (.git/ops-desk/scope) is not its name")
            elif top is None:
                top = next((t for t in tops if not tops[t]), None)
            self._home[name] = top / ".git" / "ops-desk" if top else None
        return self._home[name]

    def made(self, name: str) -> Path:
        """That folder, there and marked before a word is written in it."""
        at = self.folder(name)
        if at is None:
            raise OSError("no checkout of the scope here")
        os.makedirs(at, mode=0o700, exist_ok=True)
        if not marked(at.parent.parent):
            (at / "scope").write_text(name + "\n", encoding="utf-8")
            self.begun.append(name)   # said: its folder may stand in a checkout that is away just now
        return at

    def read(self, name: Optional[str]) -> bool:
        """Whether this pass may read the issues of NAME, `of`'s answer: open, or a scope of this yard with a place here."""
        return name is None or self.placed(name) and not self.o.scope_fenced(name, self.reg["scopes"][name], self.host)

    def owes(self, name: Optional[str]) -> bool:
        """Whether a Project's item of NAME waits for a later pass: a scope of this yard that this one cannot read, for any
        reason. The Project's cursor moves past the item, where a repo's own stands still."""
        return bool(name) and not self.read(name) and not self.o.scope_fenced(name, self.reg["scopes"][name], self.host)

    def placed(self, name: str) -> bool:
        return bool(name) and name not in self.failed and self.folder(name) is not None

    def refuse(self, key: str) -> bool:
        """True, and a word for the summary, for a repo of this host's scopes whose words have no place here."""
        name = self.of(key)
        if self.read(name):
            return False
        self.failed.setdefault(name or " and ".join(self.holders(key)), "no checkout of it here keeps its words" if name else
                               "a repo of two confidential scopes")
        return True

    def fail(self, name: str, what: str, e: Exception) -> None:
        self.failed[name] = "%s (%s)" % (what, type(e).__name__)

    # ---- the move

    def settle(self) -> None:
        """Move what the four shared files hold of each scope. The classifier's lock is held: two of them are its own."""
        tops = self.tops()
        self.stray = sum(marked(t) not in ("", "?", *self.names) for t in tops)
        lock = self.o.classify_lock() if self.names else None
        if lock is None:
            self.failed = {n: "a classify pass is at work" for n in self.names}
            return
        try:
            self.rehome(tops)
            for path in (self.o.intake_file(), self.o.verdicts_file()):
                try:
                    self.settle_rows(path)
                except (OSError, RecursionError) as e:   # the open repos are read all the same
                    for name in self.names:
                        self.fail(name, "the shared %s does not read" % path.name, e)
            self.settle_state(self.o.intake_state_file(), ("repos",))
            self.settle_state(self.o.classify_state_file(), CLASSIFIED)
        finally:
            lock.close()

    def tops(self) -> Dict[Path, Optional[List[str]]]:
        """Each checkout here that may hold a scope's words -> the scopes that hold it now: every registry key's, and, with None,
        a marked one the registry does not name, one or two folders down. No link is looked through: it may lead to a share that hangs."""
        root = self.o.common.PROJECTS
        out: Dict[Path, Optional[List[str]]] = {root / k: self.holders(k) for k in self.repos}
        level = [str(root)]
        for _ in range(2):
            found: List[str] = []
            for d in level:
                try:
                    with os.scandir(d) as it:
                        found += [e.path for e in it if e.is_dir(follow_symlinks=False)]
                except OSError:
                    continue
            for p in found:
                if marked(Path(p)):
                    out.setdefault(Path(p), None)
            level = found
        return out

    def rehome(self, tops: Dict[Path, Optional[List[str]]]) -> None:
        """Move a folder whose checkout its scope no longer holds alone, whole, to one it does. The mark goes last: a pass
        that ends in between is taken up by the next."""
        for name in self.names:
            for top, held in tops.items():
                if marked(top) != name:
                    continue
                src, home = top / ".git" / "ops-desk", self.folder(name)
                try:
                    if home is not None and home.exists():
                        if os.path.samefile(src, home):
                            continue   # the one in use, by this name or another of its checkout
                        if held == [name] or held is None and marked(home.parent.parent) == name and not within(src, home):
                            self.more[name] = self.more.get(name, 0) + 1   # one started meanwhile, or a copy that differs: left
                            continue
                    if home is None:
                        raise OSError("no other checkout of the scope here")
                    if not home.exists():
                        tmp = home.with_name("ops-desk.tmp")
                        shutil.rmtree(tmp, ignore_errors=True)
                        shutil.copytree(src, tmp)
                        os.rename(tmp, home)
                    if not within(src, home):
                        raise ValueError("the copy does not read back")
                    for p in sorted(src.iterdir(), key=lambda p: p.name == "scope"):
                        shutil.rmtree(p) if p.is_dir() else p.unlink()
                    src.rmdir()
                except ODD as e:
                    self.fail(name, "its folder stands in a checkout it does not hold alone", e)
                self._home.clear()

    def settle_rows(self, path: Path) -> None:
        found: Dict[str, List[Tuple[int, bytes, str]]] = {}
        at = 0
        for line in lines_of(path)[:-1]:   # the last has no newline yet: a write cut short
            try:
                r = json.loads(line) if line.strip() else None
            except ValueError:
                r = None
            name = self.of_row(r) if isinstance(r, dict) else None
            if name is not None:
                found.setdefault(name, []).append((at, line, str(r.get("repo") or r.get("slug"))))
                if name and isinstance(r.get("repo"), str) and r["repo"] not in self.repos:
                    self.was[r["repo"]] = name
            at += len(line) + 1
        for name, rows in sorted(found.items()):
            if not self.placed(name):
                if name not in self.failed:
                    self.left[name] = self.left.get(name, 0) + len(rows)
                continue
            try:
                dst = self.made(name) / path.name
                need = Counter(line for _, line, _ in rows)
                short, lines = need - Counter(lines_of(dst)), []
                for _, line, _ in rows:
                    if short[line] > 0:
                        short[line] -= 1
                        lines.append(line)
                add_lines(dst, lines)
                back, have = Counter(lines_of(dst)), Counter()
                for line, repo in {line: repo for _, line, repo in rows}.items():
                    have[repo] += min(back[line], need[line])
                want = Counter(repo for _, _, repo in rows)
                if have != want:
                    raise ValueError("the copy does not read back")
                with open(path, "r+b") as f:
                    for off, line, _ in rows:
                        f.seek(off)
                        f.write(b" " * len(line))
                    f.flush()
                    os.fsync(f.fileno())
                self.tell(name, path.name, want)
            except ODD as e:
                self.fail(name, "its rows of %s were not moved" % path.name, e)

    def settle_state(self, path: Path, parts: Tuple[str, ...]) -> None:
        """The same for a state file: each of its PARTS a dict keyed by repo, or by `<repo>#<n>`."""
        try:
            d = load(path)
        except ODD:
            return   # its one writer starts it again, as it always did
        found: Dict[str, Dict[str, Dict[str, Any]]] = {}
        for part in parts:
            for key, v in (d.get(part) if isinstance(d.get(part), dict) else {}).items():
                repo, e = key.rsplit("#", 1)[0], v if isinstance(v, dict) else {}
                name = self.of_row(dict(e["row"] if isinstance(e.get("row"), dict) else {}, repo=repo, **({"slug": e["slug"]} if e.get("slug") else {})))
                if name is None and repo not in self.repos and repo not in self.extras:
                    name = self.gone(repo)
                if name is not None and not (part == "cand" and owed(v)):
                    found.setdefault(name, {}).setdefault(part, {})[key] = v
        for name, got in sorted(found.items()):
            if not self.placed(name):
                continue
            try:
                dst = self.made(name) / path.name
                mine = load(dst)
                for part, entries in got.items():   # the shared one is the newer: nothing writes it once it is moved
                    mine[part] = dict(mine.get(part) or {}, **entries)
                save(dst, mine)
                back = load(dst)
                if any(back[part].get(k) != v for part, entries in got.items() for k, v in entries.items()):
                    raise ValueError("the copy does not read back")
                for part, entries in got.items():
                    for k in entries:
                        del d[part][k]
                save(path, d)
                self.tell(name, path.name, Counter(k.rsplit("#", 1)[0] for entries in got.values() for k in entries))
            except ODD as e:
                self.fail(name, "its part of %s was not moved" % path.name, e)

    def gone(self, repo: str) -> Optional[str]:
        """The scope of REPO, which the registry names no more: by the rows this pass moved, else by those that stand in the
        scopes' own folders, where an earlier pass moved the rows and not the state."""
        if repo not in self.was:
            for name in filter(self.placed, self.names):
                for path in (self.o.intake_file(), self.o.verdicts_file()):
                    try:
                        rows = [json.loads(x) for x in lines_of(self.folder(name) / path.name)[:-1] if x.strip()]
                    except (*ODD, RecursionError):
                        continue
                    for r in rows:
                        if isinstance(r, dict) and isinstance(r.get("repo"), str) and r["repo"] not in self.repos:
                            self.was.setdefault(r["repo"], name)
            self.was.setdefault(repo, None)   # asked once a pass
        return self.was[repo]

    def tell(self, name: str, what: str, counts: Dict[str, int]) -> None:
        self.moved[name] = self.moved.get(name, 0) + sum(counts.values())
        with open(self.made(name) / "desk.log", "a", encoding="utf-8") as f:
            f.write("%s ops ingest: moved here from the shared %s, each read back: %s\n" % (
                time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), what, ", ".join("%s %d" % kv for kv in sorted(counts.items()))))

    # ---- a pass

    def state(self) -> Dict[str, Any]:
        """The intake state of each repo of the scopes this pass reads, for it to go on from."""
        out: Dict[str, Any] = {}
        for name in self.names:
            if not self.read(name):
                continue
            try:
                got = load(self.folder(name) / STATE).get("repos")
                out.update({k: v for k, v in (got if isinstance(got, dict) else {}).items() if self.of(k) == name})
            except ODD as e:
                self.fail(name, "its %s does not read" % STATE, e)
        return out

    def part(self, rows: List[Dict[str, Any]], repos: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        """(the open rows, {scope: (its rows, its repos' state)}) of a pass; REPOS, the pass's state, keeps the open ones."""
        theirs: Dict[str, Any] = {}
        for k in [k for k in repos if self.of(k) and self.read(self.of(k))]:
            theirs.setdefault(self.of(k), ([], {}))[1][k] = repos.pop(k)
        kept = []
        for r in rows:
            name = self.of_row(r)
            if name is None:
                kept.append(r)
            elif self.read(name):   # else a Project's item with no place to stand: in no file
                theirs.setdefault(name, ([], {}))[0].append(r)
        return kept, theirs

    def keep(self, theirs: Dict[str, Any], now: int) -> List[Dict[str, Any]]:
        """Write each scope's rows, then its state, as the shared ones are: a crash between repeats rows, and loses none. The
        rows of a scope whose write failed come back: its repos' cursors stand, a Project's is the caller's to hold."""
        lost: List[Dict[str, Any]] = []
        for name, (rows, repos) in sorted(theirs.items()):
            try:
                at = self.made(name)
                add_lines(at / "intake.jsonl", [json.dumps(r, sort_keys=True, separators=(",", ":")).encode() for r in rows])
                st = load(at / STATE)
                both = {k: v for k, v in (st.get("repos") or {}).items() if self.of(k) == ""}   # another scope lists it too, for now
                save(at / STATE, dict(st, repos=dict(both, **repos), as_of=now))
            except ODD as e:
                self.fail(name, "its rows were not written", e)
                lost += rows
        return lost

    def words(self, todo: Iterable[str], unread: Iterable[str]) -> str:
        """The pass's summary of the scopes it met: TODO the keys it read, UNREAD those whose read failed."""
        met: Dict[str, int] = {}
        for k in todo:
            if self.of(k):
                met[self.of(k)] = met.get(self.of(k), 0) + (k in unread)
        out = []
        for name in sorted({*met, *self.failed, *self.moved, *self.left, *self.more}):
            said = "not read: " + self.failed[name] if name in self.failed else "" if name not in met else \
                "%d repos unread" % met[name] if met[name] else "read"
            n = "%d entries moved into its own folder" % self.moved[name] if name in self.moved else ""
            stay = "%d rows still in the shared files, with no folder of its own to go to" % self.left[name] if name in self.left else ""
            new = "a new folder started" if name in self.begun else ""
            more = "%d more folders marked for it, not read" % self.more[name] if name in self.more else ""
            out.append("; confidential scope %s: %s" % (name or "of a repo two hold", ", ".join(x for x in (said, n, stay, new, more) if x)))
        if self.stray:
            out.append("; %d folders (.git/ops-desk) marked for a scope the registry does not name" % self.stray)
        return "".join(out)
