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


class Unread(NotPast):
    """Git or a tool could not say: no verdict on the commits."""


def _tool(name):
    if name not in _TOOLS:
        p = common.tool(name)
        if not p:
            raise Unread("%s is not installed here" % name)
        try:
            _TOOLS[name] = common.load_source("answerspast_" + name.split(".")[0], str(p))
        except (Exception, SystemExit) as x:   # cq: broad-except a tool that does not load judged no commit
            raise Unread("%s did not load (%s)" % (name, type(x).__name__)) from None
    return _TOOLS[name]


def _git(repo, *args, no=(), silent=False):
    """Git's stdout. NotPast on an exit in NO, git's own no; any other failure (a killed read, an object this clone lacks)
    says nothing of the commits: Unread, as the core's _git_req has it. SILENT: a no is one with nothing said, since an
    object git could not read may exit 1 too."""
    try:
        r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, stdin=subprocess.DEVNULL, timeout=GIT_S)
    except (OSError, subprocess.SubprocessError) as x:
        raise Unread("git did not answer (%s)" % type(x).__name__) from None
    if r.returncode:
        raise (NotPast if r.returncode in no and not (silent and r.stderr.strip()) else Unread)("git %s exit %d" % (args[0], r.returncode))
    return r.stdout


def _commits(repo, old, new, empty=False):
    """[(sha, parent, {rel: {Dn}})] of OLD..NEW, or NotPast: a merge, a commit with no trailer, too many of them. EMPTY:
    one with no trailer that changes no file (a warm session's summary, cold_prompt) is passed over."""
    out = _git(repo, "log", "--no-show-signature", "-n", str(MAX_COMMITS + 1), "--format=%H%x00%P%x00%(trailers:key=Ask-Answered,valueonly)%x01",
               "%s..%s" % (old, new)).decode("utf-8", "replace")
    got, recs = [], [r.strip("\n") for r in out.split("\x01") if r.strip("\n")]
    if len(recs) > MAX_COMMITS:   # before any is passed over: an older one was never listed
        raise NotPast("more than %d commits" % MAX_COMMITS)
    for rec in recs:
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
            if empty and not _touched(repo, sha, parents.strip()):
                continue
            raise NotPast("%s is no answer commit" % sha[:9])
        got.append((sha, parents.strip(), named))
    if not got and not empty:
        raise NotPast("no commit between them")
    return got


def _touched(repo, sha, parent):
    """{path: (old blob, new blob)} of one commit, or NotPast for anything but a plain file changed in place."""
    raw = _git(repo, "diff-tree", "-r", "--raw", "-z", "--no-renames", "--no-abbrev", "--no-commit-id",
               "--ignore-submodules=none", parent, sha)   # a committed `ignore = all` would hide a submodule's move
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
        at, end = it["answer_line"], it["answer_end"]
        found[i] = dict(it, box="\n".join([keel.split_answer(lines[at])[1], *lines[at + 1:end]]).strip())
        boxes.append((at, end))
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


# a relayed answer that says a pick and nothing of its own: the head `ask answer` writes with no free words in it, then the
# letters, and after them only the session, the recommendation's tail or (group 1) words the doc holds already; or the
# recommendation taken by its two fixed forms, nothing after them. `(signed)` is the board's own word (helm_render)
BARE_RE = re.compile(r"Relayed from [\w.-]{1,64} \((?:skipper|[\w.-]{1,64}(?:, (?:chat|board(?: \(signed\))?|form)|['\u2019]s (?:GitHub|form))), \d{4}-\d{2}-\d{2}\): "
                     r"(?:= recommended|as recommended|(?:[A-Z](?: \+ [A-Z])*|none)(?: \(recommended\))?(?:, as recommended|\.| — session [\w-]{1,64}| — ([^\n]+))?)")


def _bare(line, was):
    """Whether answer LINE is a pick alone, no word in it that doc text WAS lacks."""
    m = BARE_RE.fullmatch(line)
    return bool(m and (not m.group(1) or m.group(1).strip() in was))


def _judge(repo, sha, parent, named, bare=False):
    """NotPast unless commit SHA changes the answer boxes of the items it names and nothing else. BARE: and each answer is
    a pick alone (_bare)."""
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
            if bare and not _bare(it["box"], was):
                raise NotPast("%s answers %s of %s in words no review read" % (sha[:9], i, rel))
            said, had = _tool("asklib.py").said_by_owner, str(old[i].get("answer") or "").strip()
            if had and said(had) is not False and said(line) is not True:   # typed in the box, or relayed from the owner
                raise NotPast("%s puts other words over the owner's answer to %s of %s" % (sha[:9], i, rel))
            if "no" in (it.get("reversible"), old[i].get("reversible")) and said(line) is not True:
                raise NotPast("%s answers %s of %s, a Reversible: no item, in words not the owner's" % (sha[:9], i, rel))


def judge(repo, old, new, empty=False):
    """(why NEW is not OLD plus answer commits alone, or None when it is; whether that is a failed read, no verdict).
    EMPTY, an owed note's: commits that change no file may stand between them (_commits), and an OLD that is no commit
    here is a verdict, or the note would never be read. Anyone else hands that one back for a later fetch."""
    if not (SHA_RE.fullmatch(str(old or "")) and SHA_RE.fullmatch(str(new or ""))) or old == new:
        return "no move between two commits", False
    try:
        if empty:
            _git(repo, "cat-file", "-e", old, no=(1,), silent=True)
        _git(repo, "merge-base", "--is-ancestor", old, new, no=(1,), silent=True)
        for sha, parent, named in _commits(repo, old, new, empty):
            _judge(repo, sha, parent, named)
    except NotPast as x:
        return str(x), isinstance(x, Unread)
    except (Exception, SystemExit) as x:   # cq: broad-except a reader that fails proves nothing: not past
        return "%s: %s" % (type(x).__name__, x), True
    return None, False


def why_not(repo, old, new):
    """Why NEW is not OLD plus answer commits alone, or None when it is: a failed read is not past."""
    return judge(repo, old, new)[0]


def answers_past(repo, old, new):
    """Whether NEW is OLD plus answer commits alone."""
    return why_not(repo, old, new) is None


def answers_between(repo, old, new):
    """[[D<n>, rel], ...] the answers of OLD..NEW, oldest first, once judge() with `empty` passed the move. Raises NotPast."""
    return [[i, rel] for _, _, named in reversed(_commits(repo, old, new, True)) for rel in sorted(named) for i in sorted(named[rel])]


def answered(repo, sha, rel):
    """The items of doc REL that commit SHA answers and does nothing else, as proved above; empty for any other commit."""
    try:
        (sha, parent, named), = _commits(repo, "%s^" % sha, sha)
        _judge(repo, sha, parent, named)
    except (Exception, SystemExit):   # cq: broad-except what does not prove an answer is none
        return set()
    return named.get(rel, set())


def only_asks(repo, sha, rel, items):
    """Whether all that commit SHA does to doc REL is to add some of ITEMS, with headings and blank lines around them."""
    try:
        was, now = (_git(repo, "show", "%s:%s" % (at, rel)).decode("utf-8") for at in (sha + "^", sha))
        keel = _tool("keel")
        had, (lines, parsed, _) = {it["id"] for it in keel.parse(was)[1]}, keel.parse(now)
    except (Exception, SystemExit):   # cq: broad-except a doc that does not read shows no question
        return False
    new = [it for it in parsed if it["id"] not in had]
    inside = {n for it in new for n in range(it["start"], it["end"])}
    old = [ln for ln in was.splitlines() if ln.strip()]
    rest = [ln for n, ln in enumerate(lines) if n not in inside and ln.strip() and (ln in old or not ln.startswith("#"))]
    return bool(new) and {it["id"] for it in new} <= set(items) and rest == old


def _held(repo, sha):
    """Whether an `origin/*` ref holds commit SHA."""
    return not _git(repo, "rev-list", "-n", "1", sha, "--not", "--remotes=origin").strip()


def _gits_own(repo, sha, parents):
    """Whether merge SHA's tree is the one git makes of its two PARENTS, with no conflict: not a word typed into it."""
    if len(parents) != 2:
        return False
    try:   # 1 is a conflict, 129 a git older than 2.38, which proves nothing here
        made = _git(repo, "merge-tree", "--write-tree", "--no-messages", *parents, no=(1, 129))   # cq: git-floor an older git's 129 reads as not proved
    except Unread:
        raise
    except NotPast:
        return False
    return made.strip() == _git(repo, "rev-parse", "--verify", "%s^{tree}" % sha).strip()


def _mains_merge(repo, sha, parents, topic):
    """Whether merge SHA brings only what origin holds, by the core's own rule (unpushed_beyond: its other parents on an
    `origin/*` ref, no text of its own that origin lacks), and leaves TOPIC's briefs and reviews as they were."""
    if not all(_held(repo, p) for p in parents[1:]):
        return False
    # a file both sides changed differs from every parent after a clean merge too: on origin already, or git's own merge
    if (_git(repo, "diff-tree", "--cc", "--name-only", "--no-renames", "--no-commit-id", sha).strip()
            and not _held(repo, sha) and not _gits_own(repo, sha, parents)):
        return False
    own = [common._handoff_re(topic, "md"), common._handoff_re(topic, "review")]
    paths = _git(repo, "diff-tree", "-r", "--name-only", "-z", "--no-renames", "--no-commit-id", parents[0], sha,
                 "--", ":(top)" + common.REVIEW_DIR).decode("utf-8", "replace").split("\0")
    return not any(r.fullmatch(p) for p in paths for r in own)


def before(repo, tip, topic=None):
    """(the commit under the answer commits TIP ends on, the newest of those), each one proved as above and a pick alone
    (_bare), a merge of main among them stepped over; (None, None) where it ends on none. Unread where git or a tool
    could not say."""
    at, top = _git(repo, "rev-parse", "--verify", "--quiet", "%s^{commit}" % tip, no=(1,)).decode("ascii", "replace").strip(), None
    for _ in range(MAX_COMMITS):
        parents = _git(repo, "log", "-1", "--no-show-signature", "--format=%P", at).decode("ascii", "replace").split()
        if len(parents) == 1:
            try:
                for sha, parent, named in _commits(repo, parents[0], at):
                    _judge(repo, sha, parent, named, bare=True)
            except Unread:
                raise
            except (Exception, SystemExit):   # cq: broad-except what does not prove an answer ends the walk
                break
            top = top or at
        elif not parents or not _mains_merge(repo, at, parents, topic):
            break
        at = parents[0]
    return (at, top) if top else (None, None)


def _whatever_the_text(repo, ref, args, kw):
    """Whether the core refuses for good on the seed's own commit too, the text the review read: then no answer on top is
    why (a note, a start, a folder that says two scopes)."""
    try:
        seed = common.seed_commit(repo, ref, kw.get("topic"), strict=True)
    except common.GitUnread:
        return False
    if not seed:
        return True   # no review at all
    at = common.spawn_gate(repo, seed, *args, **kw)
    return bool(at.why and at.final)


def spawn_gate(repo, ref, *args, **kw):
    """The core's spawn_gate on REF, asked again under the answers REF ends on where it refused for good. A fire commits the
    owner's answer into the brief and may then hand its entry back, and the seed's review vouches for the brief without
    it (answer-road-redo S3). Only what is proved an answer is passed over, and only where origin holds it already, as it
    holds each one a fire applied. Any session can type an answer and its trailer, and the checkpoint hook sends it, so the
    answer must be a pick alone too (_bare): no unread word may leave a confidential scope with this run. A read git
    could not answer refuses for now, as the core's own do, bar where the core refuses the reviewed text itself."""
    v = common.spawn_gate(repo, ref, *args, **kw)
    if not (ref and v.why and v.final):
        return v
    try:
        was, top = before(repo, ref, kw.get("topic"))
        if was is None or not _held(repo, top):
            return v
    except Unread as x:
        if _whatever_the_text(repo, ref, args, kw):
            return v
        return v._replace(final=False, why="%s; whether only answers came since could not be read here (%s)" % (v.why, x))
    except NotPast:
        return v
    under = common.spawn_gate(repo, was, *args, **kw)
    return v if under.why and under.final else under
