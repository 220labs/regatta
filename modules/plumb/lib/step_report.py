"""step_report — what `step-report` may read (queue-root-cause S20, R15, R16): the one reader its inputs pass through.

`Fence(common, scope)` reads the registry once and judges each input line, whatever its file: `queue.jsonl`'s events, the
moves log's lines, `attempts.jsonl`'s receipts, the entries `dispatch-queue list --json` prints. A line's owner is the
confidential scope its parts name, each read by the core's rules (`entry_takes`, `scope_resolver`, `scope_of_marker`):

  its store    the queue id before `:`, or `store`. `scope=<hex>` and `local=<folder>` are that scope's, a spawn into an
               open repo too; `local=_spawn` is its marker's (an entry's `--origin`; events and moves carry none, so are
               unowned). `fleet` and `direct` say open. A line with no store never reads as open: the queue logs some
               events of a scope's own store by the bare key
  its repo     `repo`, a registry key or a checkout's path on any host; else the repo word before `--` in its key,
               where the registry lists one repo of that name. An open store's word is taken there: a glob with a
               folder in it (`org/*`) could take a repo of any name, and is not weighed against a bare word. Where
               neither says one the registry knows, `placed`, which a capture's own host read it as (step_capture.py);
               a key's word that is a confidential scope's repo here, or that its glob takes, still speaks against another;
               where the word is two listed repos' and `placed` is one of them, it is that one

A line is counted and left out where its owner is not known (`unowned`), its key's word is two repos' (`ambiguous`), or
two confidential scopes own it, or its parts disagree (`conflict`). A scope's absolute entry outside this projects
folder takes every tail of its path as a key too, bar a bare `*` (the core's `confidential_takes`): `/x/app` an open repo `app` as
well, and a repo in a folder `app` is left out as `conflict`. Open (`*`) and an open scope, an umbrella included,
read no confidential scope's line; a confidential scope is read by its own name alone, and reads only its own.
A `direct` receipt says no more than its repo: attempts.py keeps no marker of a spawn that ran with no claim.
No refusal says a name, a path or a line's text.
"""
from __future__ import annotations

import json
import os
import re
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any, NamedTuple, Optional

OPEN = "*"
OPEN_STORES = ("fleet", "direct")   # attempts.py writes `direct` where no claim was held
SPAWN = "local=_spawn"
OTHER = ""   # among a word's repos: a checkout nothing lists
COUNTS = ("kept", "outside", "unowned", "ambiguous", "conflict", "torn")


class Refused(Exception):
    """The report cannot be made; `code` is the exit. Its words name nothing."""

    def __init__(self, why: str, code: int = 3) -> None:
        super().__init__(why)
        self.code = code


class LeftOut(Exception):
    """One line's owner does not resolve; the message is its word in COUNTS."""


class Row(NamedTuple):
    scope: Optional[str]   # the confidential scope that owns it, None for an open line
    store: str             # as the line says it, "" for none
    repo: Optional[str]    # its registry key, one spelling a repo; None: the line is known by its store alone
    key: str               # the queue key without its store, "" for none
    line: dict[str, Any]


class Slice(NamedTuple):
    rows: list[Row]
    counts: dict[str, int]


def word(name: str) -> str:
    """NAME as dispatch-queue spells it in a key or a folder, case folded (a Mac's disk folds it)."""
    return re.sub(r"[^A-Za-z0-9._-]", "_", name).casefold()


def key_words(bare: str) -> list[str]:
    """What the repo's name may be in the key BARE. It may hold `--`, or end in `-`, as a topic may: each place it could end."""
    return [bare[:m.start()].casefold() for m in re.finditer("(?=--)", bare)]


def markers(line: dict[str, Any]) -> list[Any]:
    """The spawn markers LINE carries: a field `origin`, and `--origin` among a queue entry's `args`. One that does not
    read is returned as it is, and names no scope."""
    args, out = line.get("args"), [line["origin"]] if line.get("origin") is not None else []
    if args is not None and not isinstance(args, list):
        return [*out, None]
    args = [str(a) for a in args or []]
    out += [b for a, b in zip(args, [*args[1:], None]) if a == "--origin"]
    return out + [a.partition("=")[2] for a in args if a.startswith("--origin=")]


def scope_reads(sc: Any) -> bool:
    """False for a scope entry the core would pass over as open: no object, or a `confidential` or `repos` mistyped."""
    if not isinstance(sc, dict) or not isinstance(sc.get("confidential", False), bool):
        return False
    repos = sc.get("repos")
    return repos is None or (isinstance(repos, list) and all(isinstance(r, str) for r in repos))


def above(names: Iterable[str]) -> set[str]:
    """Every folder over one of NAMES, keys or paths."""
    return {n[:m.start()] for n in names for m in re.finditer("/", n)} - {""}


class Fence:
    def __init__(self, common: Any, scope: str = OPEN) -> None:
        reg, torn = common.read_registry()
        if torn:
            raise Refused("the scope registry does not read")
        if reg is None:
            raise Refused("this host has no scope registry")
        scopes = reg.get("scopes", {})
        if not isinstance(scopes, dict) or not isinstance(reg.get("repos", {}), dict) or not all(scope_reads(sc) for sc in scopes.values()):
            raise Refused("the scope registry is malformed")
        if scope != OPEN and scope not in scopes:
            raise Refused("the scope asked for is not in this host's registry")
        # one spelling an entry, the core's readers of REG included: `hid/` and `org//hid` take no key as they stand
        self.entries: dict[str, list[str]] = {n: [re.sub("/+", "/", e).rstrip("/") or e for e in sc.get("repos") or []]
                                              for n, sc in scopes.items()}
        reg = {**reg, "scopes": {n: {**sc, "repos": self.entries[n]} for n, sc in scopes.items()}}
        self.common, self.scope, self.reg = common, scope, reg
        self.secret = common.confidential_scopes(reg=reg)
        self.resolver = common.scope_resolver(reg)
        # each confidential scope alone, for confidential_takes: its entries as this host reads them, and with their case folded
        own = common.owner_scopes(reg)
        self.alone = {n: {"scopes": {n: {**own[n], "repos": [x for e in own[n].get("repos") or [] for x in (e, e.casefold())]}}}
                      for n in self.secret}
        self._owned: dict[str, frozenset[str]] = {}
        literal = [e for es in self.entries.values() for e in es if not common.is_glob(e)]
        try:
            self.listed = {common.repo_key(x.rstrip("/")) for x in [*reg.get("repos", {}), *literal]} - {None}
            # the folder each leads to, which is not its own where the checkout is a link: the queue names a put by it
            self.folder = {k: common.repo_key(os.path.realpath(common.PROJECTS / k)) for k in self.listed}
            # the listed repos a key's first word may name: by their own name, and by that of the folder a link leads to
            self.words: dict[str, set[str]] = {}
            self.folders: dict[str, set[str]] = {}
            for k, real in self.folder.items():
                self._index(self.words, os.path.basename(k), k, "/" in k)
                if real not in self.listed:
                    self._index(self.folders, os.path.basename(real), k, True)
        except (OSError, RuntimeError, ValueError):   # a listed path that is a link to itself, or holds a NUL
            raise Refused("the scope registry is malformed") from None
        self._repos: dict[str, tuple[str, frozenset[str]] | str] = {}

    def _one(self, key: str) -> str:
        """The one spelling of a listed KEY: the folder's own key where the registry lists a link beside it."""
        return self.folder[key] if self.folder.get(key) in self.listed else key

    def _names(self, key: str) -> set[str]:
        """Every key the listed KEY's repo goes by: its own, its folder's, and any other link's to that folder."""
        real = self.folder.get(key, key)
        return {key, real, *(k for k, r in self.folder.items() if r == real)}

    def _index(self, table: dict[str, set[str]], name: str, key: str, look: bool) -> None:
        """File KEY under NAME, with a second hit where another repo's checkout stands (LOOK) at the top of the projects
        folder by that name: then the word is two repos'."""
        path, hits = self.common.PROJECTS / name, table.setdefault(word(name), set())
        hits.add(self._one(key))
        top = self.common.git_checkout(path) if look and path.exists() else None
        if top is not None and self.common.repo_key(top) not in self._names(key):
            hits.add(OTHER)

    def _takes(self, scope: str, key: str) -> bool:
        full = str(self.common.PROJECTS / key)   # what an absolute entry is matched with, its case folded here
        return any(self.common.entry_takes(e, key)
                   or self.common.entry_takes(e.casefold(), (full if e.startswith("/") else key).casefold())
                   for e in self.entries[scope])

    def _taken(self, keys: Iterable[str], scope: Optional[str] = None) -> bool:
        """True where a confidential scope's entry (SCOPE's alone, if named) takes one of KEYS as it stands here, not by a tail
        of a path elsewhere."""
        return any(self._takes(n, k) for k in keys for n in ([scope] if scope else self.secret))

    def holds(self, key: str) -> bool:
        """Whether the scope asked for lists the repo KEY here: a tail of its path elsewhere may be an open repo's name."""
        return self._taken(self._names(key), self.scope)

    def _owners(self, keys: Iterable[str]) -> frozenset[str]:
        out: set[str] = set()
        for key in keys:
            if key not in self._owned:
                # a path is no key: a glob's tail would match anywhere in it
                self._owned[key] = frozenset(n for n in self.secret if self._takes(n, key) or not key.startswith("/") and any(
                    self.common.confidential_takes(self.alone[n], k) for k in {key, key.casefold()}))
            out |= self._owned[key]
        return frozenset(out)

    def _hits(self, words: Iterable[str], *tables: dict[str, set[str]]) -> set[str]:
        return {k for t in tables for w in words for k in t.get(w, ())}

    def _listed(self, words: Iterable[str], *tables: dict[str, set[str]]) -> Optional[str]:
        """The one listed repo any of WORDS names in TABLES, None for none."""
        words = list(words)
        hits = self._hits(words, *tables)
        # a glob may take a repo of that name nobody lists: then the word is two repos'
        if len(hits) > 1 or (hits and self._owners(words) - self._owners(hits)):
            raise LeftOut("ambiguous")
        return next(iter(hits), None)

    def _key_owners(self, bare: str, placed: str) -> frozenset[str]:
        """The confidential scopes that own the repo the key BARE names, or take its word where nothing lists it; where the
        word is two repos' and PLACED, which says which, is one the registry lists, those that own either."""
        words = key_words(bare)
        try:
            key = self._listed(words, self.words, self.folders)
        except LeftOut:
            if placed not in self.listed:
                raise
            return self._owners([*words, *self._hits(words, self.words, self.folders)])
        return self._repo(key)[1] if key else self._owners(words)

    def _repo(self, repo: str) -> tuple[str, frozenset[str]]:
        """(registry key, the confidential scopes that own it) of REPO, a key or a path; judged once a spelling."""
        if repo not in self._repos:
            try:
                self._repos[repo] = self._judge_repo(repo)
            except LeftOut as x:
                self._repos[repo] = str(x)
            except (OSError, RuntimeError, ValueError):   # no path a file system gives: a NUL, a link to itself
                self._repos[repo] = "unowned"
        got = self._repos[repo]
        if isinstance(got, str):
            raise LeftOut(got)
        return got

    def _placed(self, key: str) -> bool:
        """True where the registry says something of KEY: it lists it, in any case, or a scope's entry other than `*` takes
        it. A path is placed by an absolute entry alone: a glob's `*` crosses `/`, so `*web*` takes any path with a web in it."""
        return key.casefold() in {k.casefold() for k in self.listed} or any(
            e.strip("*") and (e.startswith("/") or not key.startswith("/")) and self.common.entry_takes(e, key)
            for es in self.entries.values() for e in es)

    def _names_one(self, tail: str) -> bool:
        """True where TAIL is a listed repo, in any case, or it or a folder above it is a confidential scope's."""
        return tail.casefold() in {k.casefold() for k in self.listed} or bool(self._owners([tail, *above([tail])]))

    def _path_keys(self, path: str) -> list[str]:
        """What PATH may be here as a registry key, the one it is first: this host's checkout by git, else, for another
        host's path, what follows its projects folder, which is its key there and here."""
        key = self.common.repo_key(path)
        if key not in self.listed:   # a listed key stands: the checkout may be linked into the projects folder
            top = self.common.git_checkout(path)
            if top:
                here = self.common.repo_key(top)
                links = set() if here in self.listed else self._names(here) & self.listed
                if len(links) > 1:
                    raise LeftOut("ambiguous")
                here = next(iter(links), here)
                if here.startswith("/") and not self._placed(here):
                    raise LeftOut("unowned")   # git names it, so it is no other host's path
                return [here]
        parts = key.split("/") if key.startswith("/") and key not in self.listed else []
        tails = ["/".join(parts[i + 1:]) for i, x in enumerate(parts[:-1]) if x == self.common.PROJECTS.name]
        # an open `/srv/*` takes another host's path to a confidential repo too: what the tail names goes first
        if self._placed(key) and not any(self._names_one(t) for t in tails):
            keys = [key]
        else:
            keys = tails or [key]
            keys.sort(key=lambda k: k not in self.listed)
            if len(keys) > 1 and (keys[0] not in self.listed or keys[1] in self.listed):
                raise LeftOut("ambiguous")   # a folder above has the projects folder's name too
        if not self._placed(keys[0]) and not self._owners(keys):
            raise LeftOut("unowned")   # no checkout here, and nothing lists it: maybe a scope's own worktree, since gone
        return keys

    def _judge_repo(self, repo: str) -> tuple[str, frozenset[str]]:
        os.fsencode(repo)   # ValueError for a lone surrogate
        spelt, owners = re.sub("/+", "/", repo).rstrip("/"), frozenset()
        if not spelt or "\0" in spelt or spelt.startswith("~") or {".", ".."} & set(spelt.split("/")):
            raise LeftOut("unowned")
        path = spelt if spelt.startswith("/") else str(self.common.PROJECTS / spelt)
        place = self.common.repo_key(path)   # a worktree's is its checkout's, by its folder alone
        if path == spelt or self.common.git_checkout(path):   # a key of a checkout here answers as its path does
            owners, split = self.resolver.target(path)
            if split:
                raise LeftOut("conflict")
            names = self._path_keys(path)
        else:
            names = [place]
        if (place not in self.listed and not self._owners([place]) and self.common.worktree_records(path)
                and not self.common.git_checkout(path)):
            raise LeftOut("unowned")   # a checkout stands here and git does not answer for it: no other host's path
        key = names[0]
        names.append(spelt)
        if key not in self.listed:
            same = {k for k in self.listed if k.casefold() == key.casefold()}
            if len(same) > 1:
                raise LeftOut("ambiguous")
            # a bare name the registry lists only nested (`org/name`) is that repo's, where no scope takes the bare one
            key = next(iter(same), None) or ("/" not in key and not self._taken(names) and self._listed([word(key)], self.words)) or key
            names.append(key)
        key = self._one(key)
        names += self._names(key)
        owners |= self._owners(names)
        if self._owners(above([*names, place])) - owners:
            raise LeftOut("conflict")   # a checkout inside a confidential repo's folder, which the core refuses to run
        return key, owners

    def _store_scope(self, store: str, line: dict[str, Any]) -> Optional[str]:
        """The confidential scope the line's store and spawn marker name, None for an open store."""
        mark = self.common.SCOPE_MARK
        said = [self.common.scope_of_marker(m, reg=self.reg) for m in markers(line)]
        if store.startswith("scope="):
            said.append(self.common.scope_of_marker(mark + store[len("scope="):], reg=self.reg))
        elif store.startswith("local=") and store != SPAWN:
            hits = [n for n in self.secret if word(n) == word(store[len("local="):])]
            if len(hits) > 1:
                raise LeftOut("ambiguous")
            said += hits or [None]
        elif store not in ("", *OPEN_STORES, SPAWN):
            raise LeftOut("unowned")
        if None in said or (not said and (store == SPAWN or line.get("spawn") or line.get("confined"))):
            raise LeftOut("unowned")   # out of some confidential scope, and which is not known here
        if len(set(said)) > 1:
            raise LeftOut("conflict")
        return said[0] if said else None

    def row(self, line: dict[str, Any]) -> Row:
        """LINE with its owner, repo, store and key resolved; LeftOut where they do not."""
        # an entry `list --json` prints holds its bare `key` beside its `qid`, which alone names the store
        qid, key_, store, repo = (line.get(k) or "" for k in ("qid", "key", "store", "repo"))
        if not all(isinstance(x, str) for x in (qid, key_, store, repo)):
            raise LeftOut("unowned")
        ids = [x.rpartition(":") for x in (qid, key_) if x]
        stores, bares = {x[0] for x in ids} | {store}, {x[2] for x in ids}
        if len(stores - {""}) > 1 or len(bares) > 1:
            raise LeftOut("conflict")
        store, bare = max(stores), max(bares, default="")
        try:
            os.fsencode(bare)
        except ValueError:   # a lone surrogate
            raise LeftOut("unowned") from None
        if "\0" in bare:
            raise LeftOut("unowned")
        owner = self._store_scope(store, line)
        key, owners, theirs = None, frozenset(), frozenset()
        placed = line.get("placed")
        placed = placed if isinstance(placed, str) and not placed.startswith("/") else ""
        if repo:
            try:
                key, owners = self._repo(repo)
            except LeftOut as x:
                if str(x) != "unowned" or (owner is None and not placed):
                    raise   # else the store says whose it is: a scope's own run in a worktree since gone
                if bare and owner is None:
                    theirs = self._key_owners(bare, placed)
            heads = {word(os.path.basename(x)) + "--" for x in (key or placed, repo.rstrip("/")) if x}   # a put may name a worktree
            if bare and not bare.casefold().startswith(tuple(heads)):
                raise LeftOut("conflict")
        elif bare:
            words = key_words(bare)
            try:
                key = self._listed(words, self.words, self.folders)
            except LeftOut:
                hits = self._hits(words, self.words, self.folders)
                if not placed or placed not in hits:
                    raise
                key, theirs = placed, self._owners([*words, *hits])
            if key:
                key, owners = self._repo(key)
            elif placed and owner is None:
                theirs = self._key_owners(bare, placed)
        if placed and not owners and (key is None or not (key.startswith("/") or key in self.listed)):
            try:   # the line's own words say nothing here
                key, owners = self._repo(placed)
            except LeftOut:
                if owner is None:
                    raise
        if len(owners) > 1 or (owner and owners and owner not in owners) or theirs - owners - {owner}:
            raise LeftOut("conflict")
        owner = owner or next(iter(owners), None)
        if owner is None and (key is None or not store):
            raise LeftOut("unowned")
        return Row(owner, store, key, bare, line)

    def follows(self, row: Row) -> bool:
        """Whether a line that gives ROW's key and no repo, as its entry's later ones do, is kept here."""
        try:
            return self.reads(self.row({"key": "%s:%s" % (row.store, row.key)}))
        except (LeftOut, OSError, RuntimeError, ValueError):
            return False

    def doc_row(self, row: Row) -> Optional[Row]:
        """The repo ROW's `cohort` names its doc in, judged as the line's own `repo` is, in ROW's store: it may be another
        scope's. None where there is none or it does not resolve."""
        cohort = row.line.get("cohort")
        repo = cohort.get("repo") if isinstance(cohort, dict) else None
        if not isinstance(repo, str) or not repo or re.search(r"\s", repo):
            return None
        try:
            return self.row({"repo": repo, "store": row.store})
        except (LeftOut, OSError, RuntimeError, ValueError):
            return None

    def reads(self, row: Row) -> bool:
        """True when ROW is the scope's asked for."""
        if self.scope in self.secret:
            return row.scope == self.scope
        return row.scope is None and (self.scope == OPEN or (row.repo is not None and any(
            self._takes(self.scope, k) for k in self._names(row.repo) if k == row.repo or not k.startswith("/"))))

    def slice(self, lines: Iterable[Any]) -> Slice:
        """The rows of LINES this scope may read, and how many lines went where. A line that is no object is torn."""
        rows, counts = [], dict.fromkeys(COUNTS, 0)
        for line in lines:
            try:
                if not isinstance(line, dict):
                    raise LeftOut("torn")
                row = self.row(line)
                said = "kept" if self.reads(row) else "outside"
            except LeftOut as x:
                said = str(x)
            except (OSError, RuntimeError, ValueError):   # no name a file system gives
                said = "unowned"
            else:
                if said == "kept":
                    rows.append(row)
            counts[said] += 1
        return Slice(rows, counts)


def parsed(lines: Iterable[bytes]) -> Iterator[Any]:
    """Each of LINES as JSON, None for one that does not parse (a full disk cut it short, a byte is damaged)."""
    for raw in lines:
        if raw.strip():
            try:
                yield json.loads(raw.decode("utf-8"))
            except (ValueError, RecursionError):
                yield None


def json_lines(path: Path) -> Iterator[Any]:
    """Each line of a JSON-lines file, as `parsed` reads it."""
    try:
        with open(path, "rb") as f:
            yield from parsed(f)
    except (OSError, ValueError):
        raise Refused("an input does not read", 4) from None
