"""pr_close — close a pull request shown obsolete, and never anything else.

Implements `pr close <N> --reason TEXT [--superseded-by M] [--dry-run]`, and the close of what a
verified landing says it supersedes or redid (`pr merge`, `pr carried --launched-via M`).

The obsolescence rule. #N is closed only when every guard and at least one proof hold.

Guards (each fails closed):
  - #N is an open pull request from a `claude/*` branch of this repository, never a fork's;
  - `--reason` holds text: it is posted as it stands, as the closing comment;
  - `origin/<base>` and #N's branch were fetched just now, and origin's branch stands at the head GitHub names, then
    and again right before the comment;
  - git's worktree listing reads, and in no worktree here that holds #N's branch (a bisect's too, and a detached one
    whose session lock names it, or names none where that branch is the last it left, by a checkout or a rebase, or it
    last went to origin's copy of it, or it stands on top of a head the base does not hold, or where nothing says which
    it left and it stands on #N's work) does another session hold a live lock, a rebase stand half done, or a file stay
    uncommitted;
  - the local copy of the branch, if any, and the head of such a detached worktree have no commit that neither #N's head nor
    `origin/<base>` holds, nor #M's head where P2 holds too;
  - #N, read again right before the comment, is still open at the same head on the same base.
Proofs:
  - P1, its work is on the base: the head is an ancestor of `origin/<base>`, `branches.prove()` holds
    (every file it changes, against each merge base, reads the same there), or both have one tree;
  - P2, a merged landing took it whole: #M (`--superseded-by M`), merged into #N's base, says
    `Supersedes #N`, `Replaces #N` or `Closes #N` on a line of its own (a colon and a final period
    allowed, LF or CRLF), in its body or a commit message, and #N's head is an ancestor of #M's. A
    commit #N gained after #M took it breaks the ancestry, so it stays open;
  - P3, a merged redo replaced it from the base: #M, merged into #N's base, names #N on a whole line
    `Redo of #N at <head sha>` (LF or CRLF) in #M's body/commits or under `Status:` of a design doc
    on `origin/<base>` that #M belongs to; that plan has a `done` step, and neither it nor any plan #M
    touched has an open one (keel's parser: anything but `done`/`superseded`); no open step of any live
    plan on `origin/<base>`, in a subfolder of `docs/` too, names #N or its branch; and #N's head still
    equals `<head sha>`. Unread fails closed.
A hint is no proof: a mention inside a sentence, a `Carries:` line, a branch name, an equal patch-id, a commit time.

Only the worktrees and locks of the caller's own clone are read; work in another clone, on this host or another,
shows by its pushes alone.
Nothing here merges, or deletes a branch or a worktree.

Exit codes: 0 closed (or would be, with --dry-run); 2 not now (usage, no token, no GitHub, a failed API
call, git that did not answer, a head that moved meanwhile); 3 refused: it stands until something
changes; 1 an uncaught error only.
"""
from __future__ import annotations

import json
import os
import posixpath
import re
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import branches
import common
from pr_rerun import ApiWait, GitStall, _api_list, _git_run_bytes, _read_comments, git_run, primary_checkout

CLOSE_WAIT_RC = 2
CLOSE_REFUSED_RC = 3
USAGE = "usage: pr close <N> --reason TEXT [--superseded-by M] [--dry-run]"
OPTIONS = ("--reason", "--superseded-by", "--dry-run")
SUPERSEDES_RE = re.compile(
    r"^[ \t]*(?:supersedes|replaces|closes):?[ \t]+#([0-9]{1,10})[ \t]*(?:\.[ \t]*)?\r?$", re.IGNORECASE | re.MULTILINE
)
REDO_RE = re.compile(
    r"^[ \t]*redo[ \t]+of[ \t]+#([0-9]{1,10})[ \t]+at[ \t]+([0-9a-f]{40})[ \t]*(?:\.[ \t]*)?\r?$",
    re.IGNORECASE | re.MULTILINE,
)
LIVE_DOC_DIRS = ("docs", "docs/record", "docs/embark", "docs/tidy", "docs/backlog", "")   # keel's REPO_DIRS
# folders under docs/ that hold drafts and copies of plans, never a plan being built
NOT_PLANS_RE = re.compile(r"^docs/(?:blueprints|(?:[^/]+/)*(?:council|papers|sources|bench)(?:-[^/]*)?)/")
_KEEL: Any = None
_KEEL_PATH = ""
Link = Callable[[str, dict], str]


class Refused(Exception):
    """A guard does not hold, or no proof does: the pull request stays open."""


def pr_ref(slug: str, n: int, what: str = "pull request") -> str:
    """#N as the link a reply may quote (libexec/pr's pr_link), where only its number is known."""
    return f"[{slug.split('/')[-1]}#{n} ({what})](https://github.com/{slug}/pull/{n})"


def superseded_numbers(text: str) -> set[int]:
    """The numbers TEXT supersedes, each said on a line of its own."""
    return {int(m.group(1)) for m in SUPERSEDES_RE.finditer(text)}


def redo_claims(text: str) -> dict[int, set[str]]:
    """{number: {head sha, ...}} named on whole `Redo of #N at <head sha>` lines in TEXT."""
    out: dict[int, set[str]] = {}
    for m in REDO_RE.finditer(text):
        if n := int(m.group(1)):
            out.setdefault(n, set()).add(m.group(2).lower())
    return out


def _keel() -> Any:
    """Load keel's parser once per path; raise GitStall where keel is absent or cannot load."""
    global _KEEL, _KEEL_PATH
    if not (tool := common.tool("keel")):
        raise GitStall("keel is not available to read plan steps")
    path = str(tool)
    if _KEEL is None or _KEEL_PATH != path:
        try:
            _KEEL, _KEEL_PATH = common.load_source("pr_close_keel", path), path
        except (OSError, ValueError, ImportError, SyntaxError, RuntimeError, AttributeError) as e:
            raise GitStall(f"keel did not load ({type(e).__name__})") from e
    return _KEEL


def _cached(cache: dict[str, Any] | None, key: tuple[Any, ...], fn: Callable[[], Any]) -> Any:
    """Compute FN once per CACHE key, storing and re-raising ApiWait/Refused so a landing asks GitHub once."""
    if cache is not None and key in cache:
        if isinstance(cache[key], BaseException):
            raise cache[key]
        return cache[key]
    try:
        val = fn()
    except (ApiWait, Refused) as e:
        if cache is not None:
            cache[key] = e
        raise
    if cache is not None:
        cache[key] = val
    return val


def _pull(slug: str, n: int, tok: str) -> dict[str, Any] | None:
    """Pull request N, or None where GitHub has none by that number (an issue's reads 404 too)."""
    st, body = common.api("GET", f"/repos/{slug}/pulls/{n}", tok=tok)
    if st == 404:
        return None
    if st != 200 or not isinstance(body, dict):
        raise ApiWait(f"{pr_ref(slug, n)} could not be read (HTTP {st})")
    return body


def _commit_messages(slug: str, m: dict[str, Any], n: int, tok: str, cache: dict[str, Any] | None = None) -> str:
    """The commit messages of pull request M, number N; Refused where GitHub lists only some (250 at most)."""
    def read() -> str:
        rows = _api_list(slug, f"pulls/{n}/commits", tok)
        if len(rows) < (m.get("commits") or 0):
            raise Refused(f"GitHub lists {len(rows)} of the {m['commits']} commits of {pr_ref(slug, n)}, so only its body can say it")
        return "\n".join(str((c.get("commit") or {}).get("message") or "") for c in rows)
    return str(_cached(cache, ("commits", n), read))


def _pr_files(slug: str, m: dict[str, Any], n: int, tok: str, cache: dict[str, Any] | None = None) -> list[tuple[str, str]]:
    """[(filename, status)] changed by pull request #N; Refused if GitHub's 3000-file cap cuts the list short."""
    def read() -> list[tuple[str, str]]:
        changed = int(m.get("changed_files") or 0)
        if changed > 3000:
            raise Refused(f"GitHub lists at most 3000 of the {changed} files of {pr_ref(slug, n)}")
        seen = 0
        def full(page_rows: list[dict[str, Any]]) -> bool:
            nonlocal seen
            seen += len(page_rows)
            return changed == 3000 and seen >= 3000
        rows = _api_list(slug, f"pulls/{n}/files", tok, max_pages=31, enough=full)
        if len(rows) < changed:
            raise Refused(f"GitHub lists {len(rows)} of the {changed} files of {pr_ref(slug, n)}")
        out = [(r.get("filename"), str(r.get("status") or "")) for r in rows]
        if any(not isinstance(fn, str) or not fn for fn, _ in out):
            raise ApiWait(f"pulls/{n}/files returned an unreadable filename")
        return [(str(fn), st) for fn, st in out]
    return _cached(cache, ("files", n), read)


def _shape(p: dict[str, Any]) -> tuple[Any, ...]:
    """What must not change between the judgement and the close."""
    head, base = p.get("head") or {}, p.get("base") or {}
    return p.get("state"), (head.get("repo") or {}).get("full_name"), head.get("ref"), head.get("sha"), base.get("ref")


def _eligible(slug: str, n: int, p: dict[str, Any]) -> tuple[str, str, str]:
    """(branch, head sha, base) of a pull request this verb may close at all."""
    state, repo, ref, sha, base = _shape(p)
    if state != "open":
        raise Refused(f"it is not open ({state})")
    if str(repo or "").lower() != slug.lower():   # the origin URL's letter case need not be GitHub's
        raise Refused(f"it comes from a fork, {repo or 'one that is gone'}, or {slug} was renamed since origin was set")
    if not str(ref or "").startswith("claude/"):
        raise Refused(f"its branch {ref} is not a claude/* branch")
    if not re.fullmatch(r"[0-9a-f]{40}", str(sha or "")) or not base:
        raise ApiWait("its head or base is unreadable")
    return str(ref), str(sha), str(base)


def _is_ancestor(primary: str, commit: str, of: str) -> bool:
    r = git_run(primary, "merge-base", "--is-ancestor", commit, of, timeout=60)
    if r.returncode not in (0, 1):
        raise GitStall(f"ancestry of {commit[:12]} did not read: {r.stderr.strip()[:200]}")
    return r.returncode == 0


def _fetch(primary: str, sha: str, *refspecs: str) -> None:
    """Fetch REFSPECS, moving no other tracking ref, and prove SHA (when given) is here."""
    # no maintenance: git 2.54 deletes a worktree record that does not read there, before _local_guard() asks for it
    f = git_run(primary, "fetch", "-q", "--no-auto-maintenance", "--no-tags", "--refmap=", "origin", *refspecs, timeout=180)
    if f.returncode:
        raise GitStall(f"the fetch failed: {(f.stderr or f.stdout).strip()[:200]}")
    if sha and git_run(primary, "cat-file", "-e", f"{sha}^{{commit}}", timeout=60).returncode:
        raise GitStall(f"head {sha[:12]} is not on origin yet")


def _at_origin(primary: str, ref: str, sha: str) -> None:
    """Raise ApiWait unless origin's REF stands at SHA: GitHub's API may name a head a push has just moved."""
    r = git_run(primary, "ls-remote", "origin", f"refs/heads/{ref}", timeout=60)
    if r.returncode:
        raise GitStall(f"origin's {ref} did not read: {r.stderr.strip()[:200]}")
    tip = next((row.split("\t")[0] for row in r.stdout.splitlines() if row.endswith(f"\trefs/heads/{ref}")), "")
    if tip != sha:
        raise ApiWait(f"origin's {ref} stands at {tip[:12] or 'nothing'}, and GitHub names {sha[:12]}")


def _tree(primary: str, commit: str) -> str:
    r = git_run(primary, "rev-parse", "--verify", "-q", f"{commit}^{{tree}}", timeout=60)
    if r.returncode or not r.stdout.strip():
        raise GitStall(f"the tree of {commit} did not read")
    return r.stdout.strip()


def _on_base(primary: str, ref: str, sha: str, tgt: str, base: str) -> str | None:
    """P1: why the head's work is on TGT, or None."""
    if _is_ancestor(primary, sha, tgt):
        return f"its head is on {base}"
    b = branches.Branch(ref)
    b.remote = sha
    proof = branches.prove(primary, b, tgt)
    if proof:   # its words name main, whatever branch it was asked about
        return re.sub(r"\b(on|against) main\b", lambda w: f"{w[1]} {base}", str(proof))
    # prove() answers None where git did not answer too: ask what it asked, so that is a wait and never a refusal
    fork = git_run(primary, "merge-base", "--all", tgt, sha, timeout=60)
    if fork.returncode not in (0, 1):
        raise GitStall(f"the fork point of {sha[:12]} did not read")
    if fork.returncode == 0:
        changed = [branches.changed_paths(primary, at, sha) for at in fork.stdout.split()]
        paths = None if None in changed else sorted(set().union(*changed))
        ours, theirs = (None if paths is None else branches.tree_entries(primary, t, paths) for t in (sha, tgt))
        if paths is None or ours is None or theirs is None:
            raise GitStall(f"the files {sha[:12]} changes did not read")
        if all(ours.get(f) == theirs.get(f) for f in paths):
            return f"every changed file identical on {base}"
    return f"its tree is {base}'s own" if _tree(primary, sha) == _tree(primary, tgt) else None


def _batch_blobs(primary: str, items: list[tuple[str, str]], base: str) -> dict[str, bytes]:
    """Read [(path, oid)] in one bounded git cat-file --batch call; fail closed on missing, wrong type or truncation."""
    if not items:
        return {}
    env = dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="")
    try:
        r = subprocess.run(["git", "--literal-pathspecs", "-C", primary, "cat-file", "--batch"],
                           input=("\n".join(oid for _, oid in items) + "\n").encode("ascii"),
                           capture_output=True, timeout=60, env=env)
    except (subprocess.TimeoutExpired, OSError) as e:
        raise GitStall(f"git cat-file stalled: {type(e).__name__}: {e}") from e
    if r.returncode != 0:
        raise GitStall(f"the docs on origin/{base} did not read")
    out, pos, blobs = r.stdout, 0, {}
    for path, _ in items:
        nl = out.find(b"\n", pos)
        hdr = out[pos:nl].decode("ascii", "replace").split() if nl >= 0 else []
        if len(hdr) != 3 or hdr[1] != "blob" or not hdr[2].isdigit():
            raise GitStall(f"origin/{base}:{path} blob did not read")
        sz, pos = int(hdr[2]), nl + 1
        if pos + sz + 1 > len(out) or out[pos + sz : pos + sz + 1] != b"\n":
            raise GitStall(f"origin/{base}:{path} blob was truncated")
        blobs[path], pos = out[pos : pos + sz], pos + sz + 1
    if pos != len(out):
        raise GitStall(f"the docs on origin/{base} returned trailing bytes")
    return blobs


def _tree_map(primary: str, ref: str, base: str) -> tuple[str, dict[str, tuple[str, str, str]]]:
    """(commit sha, {path: (mode, type, oid)}) of REF on origin/<base>."""
    chk = _git_run_bytes(primary, "rev-parse", "--verify", "-q", f"{ref}^{{commit}}", timeout=60)
    commit = chk.stdout.decode("ascii", "replace").strip() if chk.returncode == 0 else ""
    ls = _git_run_bytes(primary, "ls-tree", "-r", "-z", commit, timeout=60) if commit else None
    if not commit or ls is None or ls.returncode != 0:
        raise GitStall(f"the tree of origin/{base} did not read")
    entries: dict[str, tuple[str, str, str]] = {}
    for raw in (x for x in ls.stdout.split(b"\x00") if x):
        meta_b, sep, path_b = raw.partition(b"\t")
        meta = meta_b.decode("ascii", "replace").split() if sep else []
        if len(meta) != 3:
            raise GitStall(f"unreadable tree entry on origin/{base}")
        entries[path_b.decode("utf-8", "surrogateescape")] = (meta[0], meta[1], meta[2])
    return commit, entries


def _read_tree_texts(primary: str, base: str, entries: dict[str, tuple[str, str, str]], paths: list[str]) -> dict[str, str]:
    """Read UTF-8 blobs for regular files PATHS present in ENTRIES; fail closed on symlinks or bad UTF-8."""
    wanted = [(p, entries[p][2]) for p in paths if p in entries]
    for p, _ in wanted:
        if entries[p][0] == "120000" or entries[p][1] != "blob":
            raise GitStall(f"origin/{base}:{p} is not a regular file")
    blobs = _batch_blobs(primary, wanted, base)
    out: dict[str, str] = {}
    for p, _ in wanted:
        try:
            out[p] = blobs[p].decode("utf-8")
        except UnicodeDecodeError as e:
            raise GitStall(f"origin/{base}:{p} is not valid UTF-8") from e
    return out


def _record_dirs(primary: str, entries: dict[str, tuple[str, str, str]], base: str) -> tuple[str, ...]:
    """Configured `records` doc directories from origin/<base>:.claude/workflow.json (keel's record_dirs rule)."""
    if entries.get(".claude", ("",))[0] == "120000":
        raise GitStall(f"origin/{base}:.claude is a symlink")
    if ".claude/workflow.json" not in entries:
        return ()
    try:
        cfg = json.loads(_read_tree_texts(primary, base, entries, [".claude/workflow.json"])[".claude/workflow.json"])
    except (ValueError, RecursionError) as e:
        raise GitStall(f"origin/{base}:.claude/workflow.json did not read ({type(e).__name__})") from e
    recs = cfg.get("records") if isinstance(cfg, dict) else False
    if recs is False or (recs is not None and not isinstance(recs, list)):
        raise GitStall(f"origin/{base}:.claude/workflow.json has unreadable records")
    out: list[str] = []
    for entry in recs or ():
        if not isinstance(entry, str) or not entry.strip() or entry.startswith("/") or ".." in entry.split("/"):
            continue
        norm = posixpath.normpath(entry.strip())
        if norm in (".", "", "docs") or norm.startswith(".."):
            continue
        for i in range(len(parts := norm.split("/"))):
            if entries.get(anc := "/".join(parts[: i + 1]), ("",))[0] == "120000":
                raise GitStall(f"origin/{base}:{anc} is a symlink")
        if norm not in entries and norm not in out:   # skip file entries (like TODO.md)
            out.append(norm)
    return tuple(out)


def _is_live_doc(path: str, rec_dirs: tuple[str, ...]) -> bool:
    if not path.endswith(".md"):
        return False
    parent = path.rsplit("/", 1)[0] if "/" in path else ""
    return parent in LIVE_DOC_DIRS or any(
        parent == rec or (parent.startswith(rec + "/") and "/" not in parent[len(rec) + 1:]) for rec in rec_dirs
    )


def _is_deeper_plan(path: str, rec_dirs: tuple[str, ...]) -> bool:
    """May PATH be a plan in a subfolder of docs/ that _is_live_doc() leaves out? Its open steps count, a redo line in it does not."""
    return path.startswith("docs/") and path.endswith(".md") and not NOT_PLANS_RE.match(path) and not _is_live_doc(path, rec_dirs)


def _parse_doc(keel: Any, path: str, text: str, base: str) -> dict[str, Any]:
    """Parse one live doc with keel's own parser into its header redo lines, steps and open-step texts."""
    lines = text.replace("\r\n", "\n").split("\n")
    try:
        parsed = keel.keel_parse(lines)
        steps, status = parsed["steps"], parsed.get("status")
        open_steps = [
            (s["id"], "\n".join(lines[s["line"] : (keel.step_item(lines, s["line"], len(m.group(1)))["end"] if (m := keel.STEP_ITEM_RE.match(lines[s["line"]])) else s["line"] + 1)]))
            for s in steps if s["status"] not in ("done", "superseded")
        ]
        redo: dict[int, set[str]] = {}
        if status:
            fence = keel.fenced(lines)
            for i in range(int(status["line"]) + 1, len(lines)):
                if not fence[i] and (re.match(r"^#{1,6}\s", lines[i]) or keel.item_match(lines[i])):
                    break
                if not fence[i] and (m := REDO_RE.match(lines[i])) and (n := int(m.group(1))):
                    redo.setdefault(n, set()).add(m.group(2).lower())
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, RecursionError) as e:
        raise GitStall(f"origin/{base}:{path} did not parse ({type(e).__name__})") from e
    return {
        "redo": redo, "steps": steps, "open_steps": open_steps,
        "has_done": any(s["status"] == "done" for s in steps), "status_word": (status or {}).get("word"),
    }


def _live_paths(primary: str, base: str, entries: dict[str, tuple[str, str, str]], rec_dirs: tuple[str, ...],
                among: list[str]) -> list[str]:
    """The live docs AMONG these paths, less a link to another live doc of the tree, which is read under its own name."""
    live = [p for p in sorted(set(among)) if p in entries and _is_live_doc(p, rec_dirs)]
    links = _batch_blobs(primary, [(p, entries[p][2]) for p in live if entries[p][0] == "120000"], base)

    def stands_elsewhere(p: str) -> bool:
        text = links[p].decode("utf-8", "surrogateescape")
        if not re.fullmatch(r"(?:\.\./)*(?:(?!\.\./)[^/]+/)*[^/]+", text):   # absolute, or a `..` past a folder
            return False
        to = posixpath.normpath(posixpath.join(posixpath.dirname(p), text))
        return entries.get(to, ("",))[0].startswith("100") and _is_live_doc(to, rec_dirs)
    return [p for p in live if p not in links or not stands_elsewhere(p)]


def _deeper_open_steps(primary: str, base: str, tgt: str, cache: dict[str, Any] | None = None) -> list[tuple[str, str, str]]:
    """[(path, step id, text)] of each open step of a live plan in a subfolder of docs/ that _base_docs() does not read."""
    commit, entries = _tree_map(primary, tgt, base)
    if cache is not None and (key := ("deeper", primary, commit)) in cache:
        return cache[key]
    rec_dirs, keel = _record_dirs(primary, entries, base), _keel()
    wanted = [(p, e[2]) for p, e in sorted(entries.items()) if e[0].startswith("100") and _is_deeper_plan(p, rec_dirs)]
    out: list[tuple[str, str, str]] = []
    for p, blob in _batch_blobs(primary, wanted, base).items():
        if b"**S" not in blob:   # no step line in it
            continue
        info = _parse_doc(keel, p, blob.decode("utf-8", "replace"), base)   # an odd byte stops no close
        if info["status_word"] != "superseded":
            out += [(p, sid, text) for sid, text in info["open_steps"]]
    if cache is not None:
        cache[("deeper", primary, commit)] = out
    return out


def _deeper_claims(primary: str, base: str, tgt: str, paths: list[str]) -> list[tuple[str, int]]:
    """[(path, N)] of each redo line under the Status of a plan among PATHS that lies where no redo line is judged."""
    _, entries = _tree_map(primary, tgt, base)
    rec_dirs = _record_dirs(primary, entries, base)
    wanted = [(p, entries[p][2]) for p in sorted(set(paths))
              if entries.get(p, ("",))[0].startswith("100") and _is_deeper_plan(p, rec_dirs)]
    texts = {p: b.decode("utf-8", "replace") for p, b in _batch_blobs(primary, wanted, base).items()}
    return [(p, n) for p, t in texts.items() if REDO_RE.search(t) for n in sorted(_parse_doc(_keel(), p, t, base)["redo"])]


def _base_docs(primary: str, base: str, tgt: str, cache: dict[str, Any] | None = None) -> dict[str, dict[str, Any]]:
    """Every live doc on origin/<base>, parsed with keel, cached per (primary, base commit sha)."""
    commit, entries = _tree_map(primary, tgt, base)
    if cache is not None and (key := ("docs", primary, commit)) in cache:
        return cache[key]
    rec_dirs = _record_dirs(primary, entries, base)
    for d in (*LIVE_DOC_DIRS, *rec_dirs):
        if d and entries.get(d, ("",))[0] == "120000":
            raise GitStall(f"origin/{base}:{d} is a symlink")
    for p, ent in sorted(entries.items()):
        parent = p.rsplit("/", 1)[0] if "/" in p else ""
        if ent[0] == "120000" and parent in rec_dirs:
            raise GitStall(f"origin/{base}:{p} is a symlink")
    paths = _live_paths(primary, base, entries, rec_dirs, list(entries))
    texts, keel = _read_tree_texts(primary, base, entries, paths), _keel()
    docs = {p: _parse_doc(keel, p, texts[p], base) for p in paths}
    if cache is not None:
        cache[("docs", primary, commit)] = docs
    return docs


def _changed_md_may_redo(primary: str, base: str, tgt: str, paths: list[str]) -> bool:
    """Fast pre-check: true if any changed live doc on origin/<base> contains a `Redo of #N at <sha>` line."""
    _, entries = _tree_map(primary, tgt, base)
    rec_dirs = _record_dirs(primary, entries, base)
    live = _live_paths(primary, base, entries, rec_dirs, paths)
    return any(REDO_RE.search(t) for t in _read_tree_texts(primary, base, entries, live).values())


def _names_pr_or_branch(text: str, n: int, ref: str, slug: str) -> bool:
    """True when open-step TEXT names pull request #N or its branch REF."""
    repo = slug.split("/")[-1]
    pats = (
        (rf"(?<![0-9A-Za-z_])#{n}(?![0-9A-Za-z_])", 0),
        (rf"(?<![0-9A-Za-z_.-])(?:{re.escape(slug)}|{re.escape(repo)})#{n}(?![0-9A-Za-z_])", re.IGNORECASE),
        (rf"\b(?:PRs?|pull\s+requests?)[\s-]+(?:[#*`]*[0-9]+[*`]*(?:[\s,/&]|and\b|or\b)+)*[#*`]*{n}(?![0-9])", re.IGNORECASE),
        (rf"(?<![0-9A-Za-z_/.-])pull/{n}(?![0-9])", re.IGNORECASE),
        (rf"/{re.escape(slug)}/pull/{n}(?![0-9])", re.IGNORECASE),
        (rf"(?<![0-9A-Za-z._-]){re.escape(ref)}(?![0-9A-Za-z_-]|\.[0-9A-Za-z_-])", 0),   # a `/` after it is a path on it
    )
    return any(re.search(pat, text, flags) for pat, flags in pats)


def _holds_merge(primary: str, base: str, tgt: str, by: int, m: dict[str, Any]) -> None:
    """Raise ApiWait unless TGT holds #BY's merge: a base read from before it shows the plans as they were."""
    at = str(m.get("merge_commit_sha") or "")
    if not re.fullmatch(r"[0-9a-f]{40}", at):
        raise ApiWait(f"the merge commit of #{by} is unreadable")
    if git_run(primary, "cat-file", "-e", f"{at}^{{commit}}", timeout=60).returncode or not _is_ancestor(primary, at, tgt):
        raise ApiWait(f"origin/{base} does not hold the merge of #{by} yet")


def _is_retired(info: dict[str, Any]) -> bool:
    return not info["open_steps"] and info["status_word"] == "superseded"


def _check_plan_done(path: str, info: dict[str, Any]) -> None:
    if info["open_steps"]:
        raise Refused(f"{path} still has open step(s): {', '.join(sid for sid, _ in info['open_steps'])}")
    if not info["steps"] or info["status_word"] == "superseded" or not info["has_done"]:
        raise Refused(f"{path} has no done step" if info["steps"] else f"{path} has no action plan steps")


def _superseded_merged(
    slug: str, tok: str, primary: str, n: int, sha: str, base: str, by: int, m: dict[str, Any], it: str,
    cache: dict[str, Any] | None,
) -> tuple[str, str]:
    """P2 over already-verified merged #BY into BASE."""
    if n not in superseded_numbers(str(m.get("body") or "")) \
            and n not in superseded_numbers(_commit_messages(slug, m, by, tok, cache)):
        raise Refused(f"its work is not on {base}, and {it} has no line `Supersedes #{n}` of its own")
    m_sha = str((m.get("head") or {}).get("sha") or "")
    if not re.fullmatch(r"[0-9a-f]{40}", m_sha):
        raise ApiWait(f"the head of {it} is unreadable")
    _fetch(primary, m_sha, f"refs/pull/{by}/head")
    if not _is_ancestor(primary, sha, m_sha):
        raise Refused(f"{it} says it supersedes it but did not take its head {sha[:12]}")
    return f"superseded by merged {it}, which took its head", m_sha


def _redone(
    slug: str, tok: str, primary: str, n: int, ref: str, sha: str, tgt: str, base: str, by: int,
    m: dict[str, Any], it: str, cache: dict[str, Any] | None,
) -> str | None:
    """P3 over merged #BY into BASE: proof text, None if #BY makes no redo claim for #N, or Refused/ApiWait/GitStall."""
    pr_shas = set(redo_claims(str(m.get("body") or "")).get(n, set()))
    pr_shas |= redo_claims(_commit_messages(slug, m, by, tok, cache)).get(n, set())
    files = _pr_files(slug, m, by, tok, cache)
    changed_md = [f for f, st in files if st != "removed" and f.endswith(".md")]
    if not pr_shas and (not changed_md or not _changed_md_may_redo(primary, base, tgt, changed_md)):
        return None
    _holds_merge(primary, base, tgt, by, m)
    docs = _base_docs(primary, base, tgt, cache)
    touched = {f for f, st in files if st != "removed"}
    entries = _tree_map(primary, tgt, base)[1]
    rec_dirs = _record_dirs(primary, entries, base)
    gone = [p for p in sorted(touched - entries.keys()) if _is_live_doc(p, rec_dirs) or _is_deeper_plan(p, rec_dirs)]
    was = _tree_map(primary, str(m["merge_commit_sha"]), base)[1] if gone else {}   # the tree _holds_merge() proved present
    kept = _batch_blobs(primary, [(p, was[p][2]) for p in gone if was.get(p, ("",))[0].startswith("100")], base)
    for p in gone:   # a carry note or a guide that moved since had no steps to read
        if p not in kept or _parse_doc(_keel(), p, kept[p].decode("utf-8", "replace"), base)["steps"]:
            raise Refused(f"{p}, touched by {it}, is not on {base} any more, so its steps did not read")
    touched_redo = [(p, info) for p, info in sorted(docs.items()) if n in info["redo"] and p in touched]
    active_entries = [(p, info["redo"][n]) for p, info in touched_redo if not _is_retired(info)]
    retired_entries = [(p, info["redo"][n]) for p, info in touched_redo if _is_retired(info)]
    if not pr_shas and not active_entries and not retired_entries:
        return None
    doc_entries = active_entries if (pr_shas or active_entries) else retired_entries
    claimed_docs = {p for p, _ in doc_entries}
    for p, info in sorted(docs.items()):
        if p in claimed_docs or (n in info["redo"] and not _is_retired(info)):
            _check_plan_done(p, info)
        if p in touched and info["open_steps"]:
            raise Refused(f"{p}, touched by {it}, still has open step(s): {', '.join(sid for sid, _ in info['open_steps'])}")
    open_steps = [(p, sid, text) for p, info in sorted(docs.items()) for sid, text in info["open_steps"]]
    for p, sid, text in open_steps + _deeper_open_steps(primary, base, tgt, cache):
        if p in touched:
            raise Refused(f"{p}, touched by {it}, still has open step(s): {sid}")
        if _names_pr_or_branch(text, n, ref, slug):
            raise Refused(f"open step {sid} of {p} still names #{n} or {ref}")
    claimed = set(pr_shas).union(*(shas for _, shas in doc_entries))
    if len(claimed) > 1:
        raise Refused(f"conflicting redo heads for #{n}: {', '.join(sorted(x[:12] for x in claimed))}")
    if (expected := next(iter(claimed))) != sha:
        raise Refused(f"its head {sha[:12]} moved since the redo line's {expected[:12]}")
    return f"redone by merged {it}" + (f", via {doc_entries[0][0]}" if doc_entries else "")


def _by_proof(
    slug: str, tok: str, primary: str, n: int, ref: str, sha: str, tgt: str, base: str, by: int, link: Link,
    proof: str | None, allow_p2: bool, allow_p3: bool, cache: dict[str, Any] | None,
) -> tuple[str, str]:
    """Resolve P2 and/or P3 for #BY; preserves P1 when already proved (still fetching P2's head for _local_guard)."""
    if proof and not allow_p2:
        return proof, ""
    m = _cached(cache, ("pull", by), lambda: _pull(slug, by, tok)) if by != n else None
    it = link(slug, m) if m else pr_ref(slug, by)
    if proof:
        if m and m.get("merged_at") and (m.get("base") or {}).get("ref") == base:
            try:
                return proof, _superseded_merged(slug, tok, primary, n, sha, base, by, m, it, cache)[1]
            except Refused:
                return proof, ""
        return proof, ""
    if m is None or not m.get("merged_at"):
        raise Refused(f"its work is not on {base}, and {it} is not another, merged pull request")
    if (m.get("base") or {}).get("ref") != base:
        raise Refused(f"its work is not on {base}, and {it} did not merge into {base}")
    if allow_p2:
        try:
            return _superseded_merged(slug, tok, primary, n, sha, base, by, m, it, cache)
        except Refused as p2_err:
            if allow_p3 and (redo_proof := _redone(slug, tok, primary, n, ref, sha, tgt, base, by, m, it, cache)):
                return redo_proof, ""
            raise p2_err
    if allow_p3 and (redo_proof := _redone(slug, tok, primary, n, ref, sha, tgt, base, by, m, it, cache)):
        return redo_proof, ""
    raise Refused(f"its work is not on {base}, and {it} has no line `Redo of #{n} at <sha>` of its own")


def _lock(gitdir: Path, now: float) -> tuple[bool, str]:
    """(is another session's lock live in this worktree, the branch it names). A handed-over one is live, whoever's: its
    next session is due."""
    try:
        owner = json.loads((gitdir / "claude" / common.OWNER_FILE).read_text())
        handed = owner.get("handover")   # when it was, while `seen` keeps the time before it (common.hand_over_lock)
        fresh = now - max(float(owner.get("seen") or 0), float(handed or 0)) < common.OWNER_TTL
        session, branch = None if handed else owner.get("session"), str(owner.get("branch") or "")
    except FileNotFoundError:
        return False, ""
    except (OSError, ValueError, TypeError, AttributeError, RecursionError) as e:
        raise GitStall(f"the session lock in {gitdir} did not read ({type(e).__name__})") from e
    return fresh and (not session or session != os.environ.get("CLAUDE_CODE_SESSION_ID")), branch


def _rebased(gitdir: Path) -> set[str]:
    """The branches being rebased here. git lists that worktree as detached meanwhile."""
    found = set()
    for step in ("rebase-merge", "rebase-apply"):
        try:
            head = (gitdir / step / "head-name").read_text().strip()
        except (FileNotFoundError, NotADirectoryError):
            continue
        if head.startswith("refs/heads/"):   # else "detached HEAD"
            found.add(head[len("refs/heads/"):])
    return found


def _left(primary: str, gitdir: Path) -> tuple[str, str, set[str]]:
    """What git's record of a detached worktree's moves says: the branch it was on last or "", where its newest checkout
    went, and the commits it stood at then and before each rebase since that branch; where it never checked anything out,
    where it was made. A rebase of a detached HEAD, or one that was quit, writes no end, so none is told from another.
    Its session's next write leaves the lock naming none."""
    r = git_run(primary, f"--git-dir={gitdir}", "log", "-g", "--format=%H %gs", "HEAD", timeout=60)
    if r.returncode:
        raise GitStall(f"the moves of {gitdir} did not read: {r.stderr.strip()[:200]}")
    moves = [row.partition(" ")[::2] for row in r.stdout.splitlines()]   # newest first
    went, stood = "", set()
    for i, (at, why) in enumerate(moves):
        if re.match(r"(rebase|pull)\b[^(]*\(start\): ", why):
            stood.update(older for older, _ in moves[i + 1:i + 2])
        if m := re.match(r"checkout: moving from (\S+) to (\S+)", why):
            if not went:
                went = m[2]
                stood.add(at)
            if not re.fullmatch(r"[0-9a-f]{40,64}", m[1]):   # a full hash is no branch
                return m[1], went, stood
    if moves and not went:   # made detached: a rebase or an amend since would else leave no trace of what it was made at
        stood.add(moves[-1][0])
    return "", went, stood


def _head(primary: str, gitdir: Path, path: Path) -> str:
    at = git_run(primary, f"--git-dir={gitdir}", "rev-parse", "--verify", "-q", "HEAD", timeout=60).stdout.strip()
    if not at:
        raise GitStall(f"the head of {path} did not read")
    return at


def _elsewhere(primary: str, path: Path, gitdir: Path, held: str, ref: str, sha: str, local: str, tgt: str) -> bool:
    """Is this detached worktree some other branch's? HELD is the branch its lock names. Where nothing names one, it is
    #N's if it stands on #N's work: an unknown is never read as another branch's."""
    if _bisecting(gitdir, ref):
        return False
    named = held or next(iter(_rebased(gitdir)), "")
    if named:
        return named != ref
    left, went, stood = _left(primary, gitdir)
    at = _head(primary, gitdir, path)
    # before LEFT: it may have come here from another. Origin's copy counts by name, as origin may have moved past AT
    if left == ref or went in (ref, f"origin/{ref}") or at == sha or stood & {sha, local}:
        return False
    # work on top of a head the base lacks is #N's, however it got back there: a hash or HEAD~1 names no branch
    if _is_ancestor(primary, sha, at) and not _is_ancestor(primary, sha, tgt):
        return False
    if left:
        return True
    return _is_ancestor(primary, at, tgt) or not (_is_ancestor(primary, at, sha) or _is_ancestor(primary, sha, at))


def _bisecting(gitdir: Path, ref: str) -> bool:
    """Is REF the branch a bisect here returns to? git lists that worktree as detached meanwhile."""
    try:
        return (gitdir / "BISECT_START").read_text().strip() in (ref, f"refs/heads/{ref}")
    except FileNotFoundError:
        return False


def _local_guard(primary: str, ref: str, sha: str, tgt: str, took: str, now: float) -> None:
    """Raise Refused where this host holds work on REF that closing #N would leave behind. TOOK is the head of the merged
    #M that took #N, or "": what it holds is not left behind."""
    def kept(commit: str) -> bool:
        return any(_is_ancestor(primary, commit, of) for of in (sha, tgt, took) if of)

    r = git_run(primary, "for-each-ref", "--format=%(objectname) %(refname)", f"refs/heads/{ref}", timeout=60)
    if r.returncode or r.stderr.strip():   # git warns of a broken ref and exits 0
        raise GitStall(f"the local {ref} did not read: {r.stderr.strip()[:200]}")
    # the pattern also matches every branch below the name
    local = next((row.split(" ")[0] for row in r.stdout.splitlines() if row.endswith(f" refs/heads/{ref}")), "")
    for path, name, gitdir in branches.worktrees(primary, strict=True):
        if ref in _rebased(gitdir):
            raise Refused(f"a rebase of {ref} stands half done in {path}")
        if name not in (ref, None):
            continue
        foreign, held = _lock(gitdir, now)
        if name is None and _elsewhere(primary, path, gitdir, held, ref, sha, local, tgt):
            continue
        if foreign:
            raise Refused(f"another session holds its worktree {path}")
        dirt = branches.uncommitted(path)
        if path.is_dir():   # one that lost its .git file is read as the checkout around it, and clean
            at = git_run(str(path), "rev-parse", "--absolute-git-dir", timeout=60).stdout.strip()
            dirt = dirt if at and Path(at).resolve() == gitdir.resolve() else None
        if dirt is None:
            raise GitStall(f"the status of {path} did not read")
        if dirt:
            raise Refused(f"its worktree {path} holds {dirt} uncommitted path(s)")
        if name is None:
            at = _head(primary, gitdir, path)
            if not kept(at):
                raise Refused(f"its worktree {path}, off the branch, holds commits its head {sha[:12]} lacks")
    if local and not kept(local):
        raise Refused(f"the local {ref} ({local[:12]}) holds commits its head {sha[:12]} lacks")


def _judged_close(
    slug: str, tok: str, n: int, p: dict[str, Any], primary: str, reason: str, by: int | None, dry: bool, link: Link,
    allow_p1: bool = True, allow_p2: bool = True, allow_p3: bool = True, cache: dict[str, Any] | None = None,
) -> tuple[int, str]:
    ref, sha, base = _eligible(slug, n, p)
    tgt = f"refs/remotes/origin/{base}"
    _fetch(primary, sha, f"+refs/heads/{base}:{tgt}", f"refs/heads/{ref}")
    _at_origin(primary, ref, sha)
    proof, took = (_on_base(primary, ref, sha, tgt, base) if allow_p1 else None), ""
    if by is not None:
        proof, took = _by_proof(slug, tok, primary, n, ref, sha, tgt, base, by, link, proof, allow_p2, allow_p3, cache)
    if not proof:
        raise Refused(f"its work is not on {base}; a merged pull request that took it is named with --superseded-by M")
    _local_guard(primary, ref, sha, tgt, took, time.time())
    label = link(slug, p)
    if dry:
        return 0, f"{label} — would close ({proof}); {ref} stays"
    said = any(str(c.get("body") or "").strip() == reason.strip() for c in _read_comments(slug, n, tok))
    _at_origin(primary, ref, sha)
    again = _pull(slug, n, tok)   # last, with only the writes after it
    if again is None or _shape(again) != _shape(p):
        raise ApiWait("it changed while it was judged")
    if not said:   # else a try that failed left it
        st, _ = common.api("POST", f"/repos/{slug}/issues/{n}/comments", {"body": reason}, tok=tok)
        if st != 201:
            raise ApiWait(f"the closing comment could not be posted (HTTP {st})")
    st, done = common.api("PATCH", f"/repos/{slug}/pulls/{n}", {"state": "closed"}, tok=tok)
    if st != 200:   # GitHub may have closed it all the same
        try:
            done = _pull(slug, n, tok)
        except ApiWait:
            done = None
    if not isinstance(done, dict) or done.get("state") != "closed":
        raise ApiWait(f"the comment is posted but the close failed (HTTP {st})")
    return 0, f"{label} — closed ({proof}); {ref} stays" + ("; a comment with this text stood there already" if said else "")


def close_one(
    slug: str, tok: str, n: int, primary: str, reason: str, link: Link, by: int | None = None, dry: bool = False,
    allow_p1: bool = True, allow_p2: bool = True, allow_p3: bool = True, cache: dict[str, Any] | None = None,
) -> tuple[int, str]:
    """Judge #N by the rule above and, unless DRY, close it with REASON. (exit code, one line)."""
    label = pr_ref(slug, n)
    try:
        p = _pull(slug, n, tok)
        if p is None:
            raise Refused("no such pull request")
        label = link(slug, p)
        return _judged_close(slug, tok, n, p, primary, reason, by, dry, link, allow_p1, allow_p2, allow_p3, cache)
    except Refused as e:
        return CLOSE_REFUSED_RC, f"{label} — refused: {e}"
    except (ApiWait, GitStall, OSError, ValueError) as e:   # ValueError: a path or an answer git gave that does not decode
        return CLOSE_WAIT_RC, f"{label} — not now: {e}"


def _close_targets(
    slug: str, tok: str, by: int, link: Link, cwd: str, targets: list[int], reason_for: Callable[[int], str],
    closed: set[int] | None, cache: dict[str, Any] | None, allow_p1: bool, allow_p2: bool, allow_p3: bool,
    primary: str = "",
) -> list[str]:
    """Close each still-open pull request in TARGETS through close_one() and return its `Supersedes:` lines."""
    lines: list[str] = []
    for n in targets:
        try:
            p = _pull(slug, n, tok)
            if p is None or p.get("state") != "open":
                continue
            primary = primary or primary_checkout(cwd)
        except (ApiWait, GitStall) as e:
            lines.append(f"Supersedes: {pr_ref(slug, n)} — not now: {e}")
            continue
        code, line = close_one(slug, tok, n, primary, reason_for(n), link, by=by,
                               allow_p1=allow_p1, allow_p2=allow_p2, allow_p3=allow_p3, cache=cache)
        lines.append("Supersedes: " + line)
        if not code and closed is not None:
            closed.add(n)
    return lines


def close_superseded(slug: str, tok: str, merged: dict[str, Any], by: int, link: Link, cwd: str = ".",
                     closed: set[int] | None = None, cache: dict[str, Any] | None = None) -> list[str]:
    """After #BY's verified landing: close each pull request it says it supersedes, through every guard and P1/P2 proof
    of `pr close`. CLOSED gets the number of each it closed."""
    lines: list[str] = []
    said = superseded_numbers(str(merged.get("body") or ""))
    try:
        said |= superseded_numbers(_commit_messages(slug, merged, by, tok, cache))
    except (ApiWait, Refused) as e:
        lines.append(f"Supersedes: the commit messages of {pr_ref(slug, by, 'this landing')} did not read, its body alone was judged ({e})")
        if cache is not None:
            cache["commits_warned"] = True
    # starts with `Launched via #M` so lighthouse's bug desk follows a closed fix (ops_land.py's relink)
    reason = f"Launched via #{by}, which merged and says it supersedes this one. This close deletes no branch."
    return lines + _close_targets(slug, tok, by, link, cwd, sorted(said - {by}), lambda _: reason, closed, cache, True, True, False)


def close_redone(slug: str, tok: str, merged: dict[str, Any], by: int, link: Link, cwd: str = ".",
                 closed: set[int] | None = None, cache: dict[str, Any] | None = None) -> list[str]:
    """After #BY's verified landing: close each pull request it redid from the base (P3), named in #BY or under
    `Status:` of a design doc #BY touched. Never raises: every failure is a line."""
    lines, cache = [], {} if cache is None else cache
    cache[("pull", by)] = merged
    if not (base := str((merged.get("base") or {}).get("ref") or "")):
        return [f"Supersedes: the base of {pr_ref(slug, by, 'this landing')} is unreadable — no redo judged"]
    pr_claims = redo_claims(str(merged.get("body") or ""))
    try:
        for n, shas in redo_claims(_commit_messages(slug, merged, by, tok, cache)).items():
            pr_claims.setdefault(n, set()).update(shas)
    except (ApiWait, Refused) as e:
        if not cache.get("commits_warned"):
            lines.append(f"Supersedes: the commit messages of {pr_ref(slug, by, 'this landing')} did not read, its body alone was judged ({e})")
            cache["commits_warned"] = True
    try:
        files: list[tuple[str, str]] | None = _pr_files(slug, merged, by, tok, cache)
    except (ApiWait, Refused) as e:
        lines.append(f"Supersedes: the files of {pr_ref(slug, by, 'this landing')} did not read, no plan-level redo was judged ({e})")
        files = None
    changed_md = [f for f, st in (files or ()) if st != "removed" and f.endswith(".md")]
    if not pr_claims and not changed_md:
        return lines
    doc_targets: dict[int, str] = {}
    retired_targets: set[int] = set()
    primary = ""
    try:
        primary = primary_checkout(cwd)
        if changed_md:
            tgt = f"refs/remotes/origin/{base}"
            _fetch(primary, "", f"+refs/heads/{base}:{tgt}")
            _holds_merge(primary, base, tgt, by, merged)
            lines += [f"Supersedes: {pr_ref(slug, n)} — not judged: its redo line is in {p}, and only a plan in docs/ or "
                      "another home of design docs is read for one" for p, n in _deeper_claims(primary, base, tgt, changed_md)]
            if _changed_md_may_redo(primary, base, tgt, changed_md):
                touched = {f for f, st in (files or ()) if st != "removed"}
                for p, info in sorted(_base_docs(primary, base, tgt, cache).items()):
                    if p in touched:
                        if _is_retired(info):
                            retired_targets.update(info["redo"])
                        else:
                            for n in info["redo"]:
                                doc_targets.setdefault(n, p)
    except (ApiWait, GitStall, OSError, ValueError) as e:
        lines.append(f"Supersedes: the redo docs of {pr_ref(slug, by, 'this landing')} did not read ({e})")
        if not pr_claims:
            return lines
        primary = ""
    targets = sorted((set(pr_claims) | set(doc_targets) | retired_targets) - {by} - (closed or set()))
    def reason_for(n: int) -> str:
        if n in doc_targets:
            return f"Launched via #{by}, which merged with {doc_targets[n]} complete, the plan that redid this one from {base}. This close deletes no branch."
        return f"Launched via #{by}, which merged and redid this one from {base}. This close deletes no branch."
    return lines + _close_targets(slug, tok, by, link, cwd, targets, reason_for, closed, cache, False, False, True, primary)


def close_landing(slug: str, tok: str, merged: dict[str, Any], by: int, link: Link, cwd: str = ".",
                  closed: set[int] | None = None, redone: set[int] | None = None) -> list[str]:
    """After #BY's verified landing: run close_superseded() (P1/P2) then close_redone() (P3) sharing one read cache."""
    seen: set[int] = set() if closed is None else closed
    cache: dict[str, Any] = {}
    lines = close_superseded(slug, tok, merged, by, link, cwd=cwd, closed=seen, cache=cache)
    before = set(seen)
    lines += close_redone(slug, tok, merged, by, link, cwd=cwd, closed=seen, cache=cache)
    if redone is not None:
        redone.update(seen - before)
    return lines


def _number(text: str) -> int | None:
    m = re.fullmatch(r"#?([0-9]{1,10})", text)
    return int(m.group(1)) or None if m else None


def close_cli(args: list[str], slug: str, tok: str, link: Link, cwd: str = ".") -> int:
    """`pr close <N> --reason TEXT [--superseded-by M] [--dry-run]`."""
    reason, by, dry, pos, rest, bad = "", None, False, [], list(args[1:]), ""
    while rest and not bad:
        flag, eq, val = rest.pop(0).partition("=")
        if flag in ("--reason", "--superseded-by"):
            if not eq:
                val = rest.pop(0) if rest else ""
                if val.partition("=")[0] in OPTIONS:   # the text was left out; `--reason=TEXT` posts such a one
                    bad = f"{flag} needs a value, and the next word is {val.partition('=')[0]}"
                    break
            if flag == "--reason":
                reason = val
            else:
                by = _number(val)
                bad = "" if by else "--superseded-by needs a pull request's number"
        elif flag == "--dry-run" and not eq:
            dry = True
        elif flag.startswith("-"):
            bad = f"unknown option {flag}"
        else:
            pos.append(flag + eq + val)
    n = _number(pos[0]) if len(pos) == 1 else None
    if not bad and n and not reason.strip():
        bad = "--reason needs text: it is the closing comment"
    if bad or not n:
        print(f"pr close: {bad or 'one pull request number'}\n{USAGE}", file=sys.stderr)
        return CLOSE_WAIT_RC
    try:
        primary = primary_checkout(cwd)
    except GitStall as e:
        print(f"pr close: #{n} — not now: {e}", file=sys.stderr)
        return CLOSE_WAIT_RC
    code, line = close_one(slug, tok, n, primary, reason, link, by=by, dry=dry)
    print(f"pr close: {line}")
    return code
