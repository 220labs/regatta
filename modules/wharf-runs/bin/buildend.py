#!/usr/bin/env python3
"""The two ends of the one builder contract (pipeline S2, docs/bro/builder-pipeline-council-2026-11-15.md).

A build receives a seeded branch, its brief and a card; it hands back commits and a typed result (bin/build-result).
The machine owns both ends: the start (worktree, merge of main) and the end (leftovers, fast-forward, push, the
check, one fix turn on a red check, then `red`; stamp, relay, next, the record). run-vendor's Codex and Antigravity
starters call this module; S3 puts Claude Code's road on it too.

The shape, free or loop, is the branch name's hash against one fleet-wide share, `wharf-runs/free-share` (0 until S5
arms it: every build loops, as before S2). The queue writes it on an entry at its first claim (dispatch-queue's
claim), dispatch hands it to the run as DISPATCH_SHAPE, and the lander's fix round carries it from the build's run
record (autofinish-run's round_cmd), so a share changed meanwhile never re-draws a branch. The population is the
hash-assigned builds alone: a brief that chose `Review: finish only` runs free on its own word, and a completed diff on
a gated path (review-gate's classes 1 and 2: the lane's `judge`) runs the loop whatever its hash, as does a landing
review round (`Review: landing`) or a resumed split (`split`), which build nothing, and a build whose diverged loop the owner
answered B, continue (`answered`); each is reported apart (the record's `population`). Principal tiers never reach a vendor build (run-vendor refuses them).

    buildend.py share            # stdout: the share as the starters read it; exit 2 (and 0 on stdout) for a value
                                 # that does not read (the limit's trial read)
    buildend.py shape BRANCH     # stdout: free or loop, by the branch's hash against the share
"""
import contextlib
import errno
import hashlib
import json
import os
import re
import shutil
import stat
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))   # cq: path-load the module's core_path, as vendorlib's
import core_path  # noqa: E402 — the regatta core (C2)
core_path.require()
import common  # noqa: E402

RESULT = ".build-result.json"   # in the worktree, cleared before/after each turn and excluded from snapshots (never info/exclude)
RESULT_NAMES_RE = re.compile(r"\.build-result\.(?:json|[a-z0-9_]{8})")   # the file, and mkstemp's name beside it
RESULT_MAX = 32768   # over build-result's worst: two texts of 2,000 characters at 6 bytes each (JSON's \u00XX), and the doc
SHARE_KEY = "wharf-runs/free-share"
SHAPES = ("free", "loop")
POPULATIONS = ("hash", "finish-only", "gated", "landing")
# a free build's token ceiling, every model and turn summed (tokens(), each token counted once): a runaway's stop, judged
# before a turn starts, never a budget. Above every recorded vendor build that ended clean: of 36, reviews included, the
# largest took 168M and the Codex median was 10M (docs/review-vendors-2026-12-15/inputs/vendor-builds.jsonl)
CEILING = 200_000_000
INSIDE = {"openai": ("cached_input_tokens", "cache_write_input_tokens", "reasoning_output_tokens"),
          "google": ("thinking_tokens",)}   # the kinds a provider reports inside its input or output
OUTCOMES = ("done", "blocked")
ITEM_RE = re.compile(r"D\d+")


def result_path(wt):
    return Path(wt) / RESULT


def doc_in(wt, doc):
    """DOC, a path a result names, relative to WT with its links resolved; None for a missing one or one outside WT."""
    try:
        root = Path(wt).resolve(strict=True)
        path = (root / doc).resolve(strict=True)
        return path.relative_to(root).as_posix() if path.is_file() else None
    except (OSError, ValueError, RuntimeError):   # RuntimeError: a symlink loop before Python 3.13
        return None


def stage_tool(folder):
    """Copy build-result into FOLDER (the turn's scratch dir) so sandboxed builders on any repo can run it."""
    dst = os.path.join(str(folder), "build-result")
    shutil.copy2(str(HERE / "build-result"), dst)
    os.chmod(dst, 0o755)
    return dst


def is_result_name(name):
    """Whether NAME, a worktree-relative path, is the result file or the temp file build-result renames onto it."""
    return bool(RESULT_NAMES_RE.fullmatch(name))


def clear(wt):
    """The result file gone, and any temp file a build-result killed before its rename left."""
    for left in Path(wt).glob(".build-result.*"):
        if left.name != RESULT and is_result_name(left.name):
            with contextlib.suppress(OSError):
                left.unlink()
    p = result_path(wt)
    try:
        st = os.lstat(str(p))
    except FileNotFoundError:
        return
    with contextlib.suppress(FileNotFoundError):
        if stat.S_ISDIR(st.st_mode):
            shutil.rmtree(str(p))
        else:
            p.unlink()


def read(wt, head):
    """(result, why): the builder's typed result for this turn, or (None, why none reads). A result is bound to its
    tip: one written before a later commit is stale. The file is the builder's; nothing it holds is trusted beyond
    these fields."""
    p = result_path(wt)
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        fd = os.open(str(p), flags)
    except FileNotFoundError:
        return None, "no result"
    except OSError as ex:
        if ex.errno == errno.ELOOP:
            return None, "the result is a link"
        return None, "the result does not read (%s)" % type(ex).__name__
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            return None, "the result is no regular file"
        if st.st_size > RESULT_MAX:
            return None, "the result is over 32 KB"
        with os.fdopen(fd, "rb") as f:
            fd = -1
            raw_bytes = f.read(RESULT_MAX + 1)
    except OSError as ex:
        return None, "the result does not read (%s)" % type(ex).__name__
    finally:
        if fd >= 0:
            os.close(fd)
    if len(raw_bytes) > RESULT_MAX:
        return None, "the result is over 32 KB"
    try:
        raw = raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        return None, "the result does not read (UnicodeDecodeError)"
    try:
        d = json.loads(raw)
    except (ValueError, RecursionError):
        return None, "the result is no JSON"
    if not isinstance(d, dict) or d.get("outcome") not in OUTCOMES:
        return None, "the result names no outcome"
    if d.get("tip") != head:
        return None, "the result is stale (written at %s, the tip is %s)" % (str(d.get("tip"))[:9], head[:9])
    out = {"outcome": d["outcome"], "tip": head}
    for k in ("why", "note", "doc", "item"):
        if isinstance(d.get(k), str) and d[k].strip():
            out[k] = d[k].strip()[:2000]
    if out["outcome"] == "blocked" and not out.get("why"):
        return None, "blocked with no reason"
    if bool(out.get("doc")) != bool(out.get("item")) or (out.get("item") and not ITEM_RE.fullmatch(out["item"])):
        # a decision named badly: still blocked, relayed by no one
        out.pop("doc", None)
        out.pop("item", None)
    return out, None


def _share(lines):
    """(share, why): a number from 0 to 1; absent or written empty is 0. Uses the core's config_entries so leading
    comment/note lines drop and worded `<host>:<value>` lines are refused as no fleet share."""
    entries = common.config_entries(lines or [])
    scoped = [(w, v) for w, v in entries if w is not None]
    if scoped:
        return 0.0, "%s is no fleet share (%s:%s): 0" % (SHARE_KEY, scoped[0][0], scoped[0][1][:40])
    vals = [v for w, v in entries if w is None and v]
    if not vals:
        return 0.0, None
    if len(vals) > 1:
        body = " ".join(vals)
        return 0.0, "%s does not read (%r): 0" % (SHARE_KEY, body[:40])
    body = vals[0]
    try:
        x = float(body)
    except ValueError:
        return 0.0, "%s does not read (%r): 0" % (SHARE_KEY, body[:40])
    if not 0 <= x <= 1 or x != x:
        return 0.0, "%s is outside 0..1 (%s): 0" % (SHARE_KEY, body[:40])
    return x, None


def free_share():
    """(share, why) of the fleet limit SHARE_KEY: 0 where it is absent, unreadable or out of range (every build loops).
    A valid live layer stands over an unreadable base file, as config_read returns its lines beside the base's error."""
    lines, bad = common.config_read(SHARE_KEY)
    if lines:
        x, why = _share(lines)
        if not why:
            return x, None
        if not bad:
            return x, why
    if bad:
        return 0.0, "%s does not read (%s): 0" % (SHARE_KEY, bad)
    return _share(lines)


def hash_point(branch):
    """The branch's point in [0, 1): the first 8 hex digits of its name's SHA-256, stable on every host."""
    return int(hashlib.sha256(branch.encode("utf-8")).hexdigest()[:8], 16) / float(1 << 32)


def shape_of(branch, share=None):
    if share is None:
        share = free_share()[0]
    return "free" if hash_point(branch) < share else "loop"


def card(tool, path, lifetime_s, ceiling=None, free=True, subagents=None):
    """The card every build gets beside its brief: what to hand back, what is refused, its lifetime and token ceiling.
    About 1 KB; a loop build's card says the launcher reviews it, a free one's that /finish does."""
    hours = max(1, int(round(lifetime_s / 3600.0)))
    allow_subagents = free if subagents is None else bool(subagents)
    if free:
        agents_line = (
            ("You may use subagents. " if allow_subagents else "Start no other agents. ")
            + "The launcher runs the check once you are done and hands a red log back once; the review is /finish's."
        )
    else:
        agents_line = "Start no other agents. The launcher runs checks and review rounds and resumes you for fixes."
    return (
        "THE CARD. Commit on this branch if you can, then write a typed result as your last act.\n"
        "  python3 %s done [--note TEXT]\n"
        "  python3 %s blocked --why TEXT [--doc DOC --item D<n>]\n"
        "It writes %s (BUILD_RESULT), bound to HEAD. No result is a stall, never done.\n"
        "Run what you can. If the work is finished and the sandbox refuses a test or prevents a commit "
        "by denying writes to Git's index, "
        "leave uncommitted edits in the worktree for the launcher and end done. Use --note for what did not run "
        "and the intended commit message.\n"
        "Use blocked only for a decision or work you cannot finish here. For an owner decision, write a D-item "
        "in a doc, commit if possible and name both.\n"
        "Refused: fetch, merge, rebase, reset or amend of pushed work, push, pr, dispatch, /finish; the launcher does "
        "those. %s\n"
        "Lifetime %d h%s: past it the build stops.\n"
        % (tool, tool, path, agents_line, hours,
           "; token ceiling {:,}, every turn and model summed".format(ceiling) if ceiling else ""))


NUDGE = ("You ended without a typed result, or with one older than your last commit. Do not change the code now: "
         "write the result as your last act, `python3 %s done` or `python3 %s blocked --why TEXT "
         "[--doc DOC --item D<n>]`.")


def tokens(cost):
    """Every token the record's cost holds, each counted once (the ceiling's measure). Codex reports its cached and
    cache-write input inside `input_tokens` and its reasoning inside `output_tokens`; agy its thinking inside
    `output_tokens`, with a `total_tokens` beside them (INSIDE)."""
    n = 0
    for provider, usage in (cost or {}).items():
        if isinstance(usage, dict):
            inside = INSIDE.get(provider, ()) + ("total_tokens",)
            n += sum(x for k, x in usage.items() if k not in inside and isinstance(x, int) and not isinstance(x, bool))
    return n


def brief_steps(text, wt):
    """[(doc, step)] the brief's `Steps:` lines name, each doc a path in the repo at WT (prose `keel step` mentions are
    skipped), or [] when keel does not load. The path is read as written, never as keel's
    brief_step_pairs places it: a `~` or absolute one goes through keel's brief_doc_rel, which keeps this repo's
    checkouts, its sibling worktrees and another host's checkout of the same folder name; another repo's doc of the same name is dropped."""
    tool = common.tool("keel")
    if not tool:
        return []
    with contextlib.suppress(Exception):
        mod = common.load_source("buildend_keel", str(tool))
        out = []
        for m in mod.BRIEF_STEPS_RE.finditer(text):
            doc = os.path.expanduser(m.group("doc"))
            rel = None if doc.startswith("~") else mod.brief_doc_rel(str(wt), "HEAD", doc)[0]
            for sid in m.group("ids").split(",") if rel else ():
                if (rel, sid.strip()) not in out:
                    out.append((rel, sid.strip()))
        return out
    return []


def main(argv):
    if argv[:1] == ["share"]:
        share, why = free_share()
        print("%g" % share)
        if why:
            print(why, file=sys.stderr)
            return 2
        return 0
    if len(argv) == 2 and argv[0] == "shape":
        print(shape_of(argv[1]))
        return 0
    print(__doc__.split("\n\n")[-1], file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
