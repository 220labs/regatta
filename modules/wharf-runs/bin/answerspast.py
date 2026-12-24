"""Whether a branch's tip moved by answer commits alone (answer-road-redo S8, its R6 and G3).

`answers_past(repo, old, new)` is one bounded git read shared by the queue's resume (dispatch-queue, which keeps a vendor
build's evidence past such a move) and a claimed finish's start (autofinish-run). An answer commit is the one helm's
`ask apply` makes: `git commit --only -- <rel>` with an `Ask-Answered: <rel>#D<n>` trailer. The trailer proves nothing by
itself: in a run's own worktree that commit also carries the doc's uncommitted edits, and any session can type one. So the
diff is judged: outside the answer boxes of the items the trailers name, not a line may differ but keel's own `Picked.`
one, and a `Reversible: no` item takes only the owner's line. Whatever does not read is not past (fail closed).
Python 3.9, stdlib only."""
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))  # cq: path-load standalone tool resolves its module core
import core_path  # noqa: E402

core_path.add()
import common  # noqa: E402

MAX_COMMITS = 20      # a relay's answers are a few commits; more is no answer round, and each one costs a few git reads
GIT_S = 20            # one git read
MAX_DOC = 4 << 20     # bytes of one version of a doc
SHA_RE = re.compile(r"[0-9a-f]{40}")
NAMED_RE = re.compile(r"(\S.*)#(D\d+)")
_TOOLS = {}


class NotPast(Exception):
    """Why the move is not answers alone."""


def _tool(name):
    if name not in _TOOLS:
        p = common.tool(name)
        if not p:
            raise NotPast("%s is not installed here" % name)
        _TOOLS[name] = common.load_source("answerspast_" + name.split(".")[0], str(p))
    return _TOOLS[name]


def _git(repo, *args):
    try:
        r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, stdin=subprocess.DEVNULL, timeout=GIT_S)
    except (OSError, subprocess.SubprocessError) as x:
        raise NotPast("git did not answer (%s)" % type(x).__name__) from None
    if r.returncode:
        raise NotPast("git %s exit %d" % (args[0], r.returncode))
    return r.stdout


def _commits(repo, old, new):
    """[(sha, parent, {rel: {Dn}})] of OLD..NEW, or NotPast: a merge, a commit with no trailer, too many of them."""
    out = _git(repo, "log", "-n", str(MAX_COMMITS + 1), "--format=%H%x00%P%x00%(trailers:key=Ask-Answered,valueonly)%x01",
               "%s..%s" % (old, new)).decode("utf-8", "replace")
    got = []
    for rec in [r.strip("\n") for r in out.split("\x01") if r.strip("\n")]:
        sha, parents, said = rec.split("\x00", 2)
        if len(parents.split()) != 1:
            raise NotPast("%s is a merge or a root commit" % sha[:9])
        named = {}
        for v in [v.strip() for v in said.splitlines() if v.strip()]:
            m = NAMED_RE.fullmatch(v)
            if not m:
                raise NotPast("%s: its Ask-Answered trailer names no item" % sha[:9])
            named.setdefault(m.group(1), set()).add(m.group(2))
        if not named:
            raise NotPast("%s is no answer commit" % sha[:9])
        got.append((sha, parents.strip(), named))
    if len(got) > MAX_COMMITS:
        raise NotPast("more than %d commits" % MAX_COMMITS)
    if not got:
        raise NotPast("no commit between them")
    return got


def _touched(repo, sha, parent):
    """{path: (old blob, new blob)} of one commit, or NotPast for anything but a plain file changed in place."""
    raw = _git(repo, "diff-tree", "-r", "--raw", "-z", "--no-renames", "--no-abbrev", "--no-commit-id", parent, sha)
    parts, out = raw.split(b"\0"), {}
    for head, path in zip(parts[0::2], parts[1::2]):
        w = head.decode("ascii", "replace").split()
        if len(w) != 5 or w[4] != "M" or w[0] != ":" + w[1] or w[1] not in ("100644", "100755"):
            raise NotPast("%s adds, removes or retypes a file" % sha[:9])
        try:
            out[path.decode("utf-8")] = (w[2], w[3])
        except UnicodeDecodeError:
            raise NotPast("%s touches a path that is not UTF-8" % sha[:9]) from None
    return out


def _doc(repo, blob):
    body = _git(repo, "cat-file", "blob", blob)
    if len(body) > MAX_DOC:
        raise NotPast("a doc past the size bound")
    try:
        return body.decode("utf-8")
    except UnicodeDecodeError:
        raise NotPast("a doc that is not UTF-8") from None


def _boxed(text, items):
    """(TEXT's lines with the answer box of each of ITEMS emptied, {Dn: its item}). A box is keel's own: the words after
    the item's `Answer:` marker and the lines keel reads as its answer, with the blank lines around their end (a write
    closes a new-shape box with one)."""
    keel = _tool("keel")
    try:
        lines, parsed, _ = keel.parse(text)
    except (Exception, SystemExit) as x:   # cq: broad-except a doc keel cannot parse shows no box
        raise NotPast("the doc does not parse (%s)" % type(x).__name__) from None
    by_id = {it["id"]: it for it in parsed}
    if len(by_id) != len(parsed):
        raise NotPast("the doc holds an item id twice")
    lines, found = list(lines), {}
    boxes = []
    for i in items:
        it = by_id.get(i)
        if not it or it.get("answer_line") is None:
            raise NotPast("the doc holds no answer box for %s" % i)
        found[i] = it
        boxes.append((it["answer_line"], it["answer_end"]))
    for at, end in sorted(boxes, reverse=True):
        head = keel.split_answer(lines[at])[0]
        while end < len(lines) and not lines[end].strip():
            end += 1
        lines[at:end] = [head + keel.ANSWER, ""]
    return lines, found


def _picked(was, now, new):
    """Whether doc text NOW is what keel's merge writes from WAS for the answers NEW holds, no item reopened by it: the
    answer to an item an earlier no-pick reopened adds keel's own `Picked.` line under the box."""
    text, rep = _tool("keel").merge(was, {"items": {i: str(it.get("answer") or "") for i, it in new.items()}})
    return text == now and not rep["reopened"]


def _judge(repo, sha, parent, named):
    """NotPast unless commit SHA changes the answer boxes of the items it names and nothing else."""
    touched = _touched(repo, sha, parent)
    if set(touched) != set(named):
        raise NotPast("%s touches other files than the docs it names" % sha[:9])
    for rel, (was, now) in touched.items():
        was, now = _doc(repo, was), _doc(repo, now)
        before, old = _boxed(was, named[rel])
        after, new = _boxed(now, named[rel])
        if before != after and not _picked(was, now, new):
            raise NotPast("%s edits %s outside the answers it names" % (sha[:9], rel))
        for i, it in new.items():
            line = str(it.get("answer") or "").strip()
            if not line or line == str(old[i].get("answer") or "").strip():
                raise NotPast("%s writes no answer to %s of %s" % (sha[:9], i, rel))
            said, had = _tool("asklib.py").said_by_owner, str(old[i].get("answer") or "").strip()
            if had and said(had) is not False and said(line) is not True:   # typed in the box, or relayed from the owner
                raise NotPast("%s puts other words over the owner's answer to %s of %s" % (sha[:9], i, rel))
            if "no" in (it.get("reversible"), old[i].get("reversible")) and said(line) is not True:
                raise NotPast("%s answers %s of %s, a Reversible: no item, in words not the owner's" % (sha[:9], i, rel))


def why_not(repo, old, new):
    """Why NEW is not OLD plus answer commits alone, or None when it is."""
    if not (SHA_RE.fullmatch(str(old or "")) and SHA_RE.fullmatch(str(new or ""))) or old == new:
        return "no move between two commits"
    try:
        _git(repo, "merge-base", "--is-ancestor", old, new)
        for sha, parent, named in _commits(repo, old, new):
            _judge(repo, sha, parent, named)
    except NotPast as x:
        return str(x)
    except (Exception, SystemExit) as x:   # cq: broad-except a reader that fails proves nothing: not past
        return "%s: %s" % (type(x).__name__, x)
    return None


def answers_past(repo, old, new):
    """Whether NEW is OLD plus answer commits alone."""
    return why_not(repo, old, new) is None
