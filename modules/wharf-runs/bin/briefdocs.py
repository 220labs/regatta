"""The Course docs a handoff brief names for its steps: one reader, so build-review (where a Redesign? item goes)
and pickup's seed (which base carries the doc) never read a brief differently. `brief_steps` reads the steps with
their docs, and `step_targets` resolves those against a committed tree (early-redesign S8): the one answer to "which
steps does this brief build" for a split, a stamp and an answered land.

A brief names its doc three ways: a `Steps: S2, S3 of <doc>` line, a `keel step <doc> S<n> …` command it asks the
build to run (keel's own `brief_steps` reads both, with its negation and quoted-thread rules), and a
`Task: Build S<n> of <doc>` line, which keel does not read: a bare `Steps: S<n>` names no doc, and 12 of 31 Steps
lines in the repo's briefs were bare (build-review's S2 build review, round 4). A doc written as a Markdown link,
in angle brackets or in quotes is read as its path (`[docs/x.md](../x.md)` is docs/x.md: a real brief of
2026-11-19, which the old pattern read as `[docs/x.md](../x.md`)."""
import os
import re
import subprocess

# the path: no whitespace, backtick, bracket, paren or quote; one opening mark of a link or quote may lead it
_DOC = r"""[`\[<"']?((?:\./)?[^\s`\[\]()<>"']+\.md)"""
STEPS_DOC_RE = re.compile(r"^Steps:.*?\b(?:of|in)\s+" + _DOC, re.M)
TASK_DOC_RE = re.compile(r"^Task:.*?\bS\d+\b[^\n]*?\b(?:of|in)\s+" + _DOC, re.M)
# the strict Task form a seed gates on: the brief's own step to build, never a doc the build will write
# ("Task: Write the S1 record in docs/record/new.md" names a file no branch has yet)
BUILD_TASK_RE = re.compile(r"^Task:\s*Build\s+S\d+(?:\s*(?:,|and)\s*S\d+)*\s+(?:of|in)\s+" + _DOC, re.M | re.I)
# work_steps' own spellings of a step to build; BUILD_TASK_RE stays strict, as pickup's seed gate needs it
_IDS = r"S\d+(?:\s*(?:,\s*and\b|,|&|and\b)\s*S\d+)*"
# what a step line says past the steps a pattern took: asides in parentheses and the words after a spaced dash name none
_ASIDE_RE = re.compile(r"\([^()]*\)|\s(?:\u2014|\u2013|-)\s+(?!\s|S\d).*")
RANGE_RE = re.compile(r"\bS\d+\s*(?:to|through|-|\u2013|\u2014|\.\.+)\s*S?\d+\b")
OTHER_DOC_RE = re.compile(r"\s*(?:of|in)\s+" + _DOC)   # doc first: the ids just read belong to a doc named after them
WORK_TASK_RE = re.compile(r"^Task:\s*(?:Build|Finish|Complete|Land)\s+(?:the\s+)?(?:steps?\s+)?" + _IDS + r"\s+(?:of|in)\s+" + _DOC, re.M | re.I)
WORK_DOC_FIRST_RE = re.compile(r"^(?:Steps|Ship):[ \t]*[`<]?" + _DOC + r"[`>]?(?:[ \t]+|#)(" + _IDS + r")\b", re.M)
MORE_RE = re.compile(r"""[`\])>"']*\s*(?:,|&|;|and\b)\s*(?:and\s+)?S\d+\b""")   # a Task line's second group of steps
BARE_STEPS_RE = re.compile(r"^Steps:([^\n]*)$", re.M)
BARE_IDS_RE = re.compile(r"[\s`*_]*(" + _IDS + r")\b(?!\s+(?!only\b)\w)")   # the ids a bare Steps line opens with, no prose's
STEP_OF_RE = re.compile(r"^Task:.*?\b(S\d+)\s+(?:of|in)\s+" + _DOC, re.M)   # whose doc speaks for a bare `Steps: S1`
KEEL_STEP_CMD_RE = re.compile(r"\bkeel\s+step\s+`?(?P<doc>[^\s`<>]+\.md)`?\s+(?P<id>S\d+)\b")


def shell_calls(text):
    """The `keel step` lines of TEXT's shell fences: commands the brief asks for, no example (own_text's rule)."""
    rows, shell = _unlisted((text or "").split(THREADS_HEAD, 1)[0].split("\n"))
    return "\n".join(x for x, sh in zip(rows, shell) if sh and _KEEL_CALL_RE.match(x))


def _no_asides(text):
    """TEXT without its parentheses, nested ones too."""
    cut = None
    while cut != text:
        cut, text = text, re.sub(r"\([^()]*\)", "", text)
    return text


def _elsewhere(rest, doc):
    """Whether REST, a step line past its first steps, names a step beside another doc than DOC."""
    return re.search(r"\bS\d+\b", rest) and any(d != doc for d in re.findall(_DOC, rest))


def work_steps(text, raw=""):
    """Identity references without an optional peer; command grammar follows keel.brief_steps.

    The caller removes fenced examples, and hands the whole brief as RAW for its shell fences' calls. Quoted threads
    and indented commands name no work, nor does a step the line negates (_task_ids).
    """
    text = text.split(THREADS_HEAD, 1)[0]
    text = "\n".join(line for line in (text + "\n" + shell_calls(raw)).splitlines()
                     if not re.match(r"^(?: {4}|\t|\s*>)", line))
    out, unread = [], []
    line = lambda at: text[at:text.find("\n", at) if "\n" in text[at:] else len(text)]
    for pattern in (STEPS_DOC_RE, WORK_TASK_RE):
        for m in pattern.finditer(text):
            if pattern is STEPS_DOC_RE and WORK_DOC_FIRST_RE.match(text, m.start()):
                continue   # one reading per line: the doc in front owns it
            head = text[m.start():m.start(1)]
            ids = _task_ids(head.upper() if pattern is WORK_TASK_RE else head)   # WORK_TASK_RE reads `s1` too
            out += [(m.group(1), sid) for sid in ids]
            if ids and pattern is STEPS_DOC_RE:
                rest = _ASIDE_RE.sub("", line(m.end(1)))
                unread.append((m.group(1), set(re.findall(r"\bS\d+\b", rest)),
                               RANGE_RE.search(_ASIDE_RE.sub("", head) + rest) or _elsewhere(rest, m.group(1))))
            elif ids and MORE_RE.match(_no_asides(text[m.end(1):])):
                unread.append((m.group(1), set(), True))   # prose after a Task's doc may name any step: a joined one alone counts
    for m in WORK_DOC_FIRST_RE.finditer(text):
        out += [(m.group(1), sid) for sid in re.findall(r"S\d+", m.group(2))]
        rest = _ASIDE_RE.sub("", line(m.end(2)))
        unread.append((m.group(1), set(re.findall(r"\bS\d+\b", rest)),
                       RANGE_RE.search(m.group(2).split()[-1] + rest) or OTHER_DOC_RE.match(rest) or _elsewhere(rest, m.group(1))))
    rows = [(m.group(1), _ASIDE_RE.sub("", m.group(1))) for m in BARE_STEPS_RE.finditer(text)]
    lines = [x for _, x in rows if not re.search(_DOC, x)]
    # an aside that names a doc may give an id another one: such a line's ids stay unread
    bare = [sid for raw, x in rows if not re.search(_DOC, raw) and BARE_IDS_RE.match(x)
            for sid in re.findall(r"S\d+", BARE_IDS_RE.match(x).group(1))]
    if not out:
        doc = next((m.group(2) for m in STEP_OF_RE.finditer(text)
                    if m.group(1) in bare and m.group(1) in _task_ids(text[m.start():m.start(2)])), None)
        out = [(doc, sid) for sid in bare] if doc else []
    # a call names the step only where no line did: a brief also asks for the stamp an earlier step still owes
    called = []
    for m in KEEL_STEP_CMD_RE.finditer(text) if not out else ():
        head = text[text.rfind("\n", 0, m.start()) + 1:m.start()]
        if not re.search(r"\b(?:not|never|don['’]?t|do not)\s+(?:run\s+|call\s+)?[`'\"]?\s*(?:python3?\s+)?(?:[^\s`'\"]*/)?$",
                         head, re.I):
            called.append((m.group("doc"), m.group("id")))
    said = {sid for x in lines for sid in _task_ids(x)}   # the called steps a Steps line names, else every call's
    out = out or [x for x in called if x[1] in said] or called
    if bare and len({os.path.normpath(doc) for doc, _ in out}) == 1:
        # the one doc named speaks for a bare Steps line's ids, which say themselves what the calls are about
        ours = [(out[0][0], sid) for sid in bare]
        out = ours if out is called else ours + out if out[0][1] in bare else out + ours   # the Steps line's order leads
    unread += [(out[0][0], set(_task_ids(x)), RANGE_RE.search(x)) for x in lines if out]
    named = {sid for _, sid in out}
    # steps this reader does not list, or another doc's whatever their number: no `more` row exists, so the sum is unknown
    out += [(doc, "more") for doc, ids, other in unread if other or ids - named]
    return list(dict.fromkeys(out))

THREADS_HEAD = "The threads, as the lookout read them:"
# a negation of the step itself ("do not build S1", "not S3", "except S4", "after S5"), at the end of the text before its
# id: only a building verb stands between, so "the not started S1" and "do not stop until S1" negate nothing, a
# negated leaving-out ("do not skip S1") builds, and "the run that did not finish S1" tells what happened
_NOT_RE = re.compile(
    r"(?:(?<!did )(?<!was )(?<!has )(?<!had )(?<!were )(?<!have )"
    r"\b(?:not|never|cannot|(?!(?:did|was|has|had|were|have)n)\w+n['’]t|no)\s+(?:yet\s+)?"
    r"(?:(?:re-?)?(?:build|run|do|start|finish|land|touch|mark|begin|implement|include|work)(?:ing)?\s+(?:on\s+)?)?"
    r"|(?<!not )(?<!never )(?<!n't )(?<!n’t )\b(?:nor|without|skip(?:ping)?|omit(?:ting)?|leav(?:e|ing)\s+out|except(?:\s+for)?"
    r"|exclud(?:e|ing)|all\s+but|instead\s+of|rather\s+than|after)\s+)"
    r"(?:the\s+)?(?:steps?\s+)?$", re.I)
_JOIN_RE = re.compile(r"[\s,]*(?:and|or|&|/)?[\s,]*(?:the\s+)?(?:steps?\s+)?", re.I)
_LIST_FENCE_RE = re.compile(r"^(\s*(?:[-*+]|\d+[.)])\s+)(?=`{3}|~{3})")
_FENCE_RE = re.compile(r"^( {0,3})(`{3,}(?=[^`]*$)|~{3,})\s*(\w*)")
_FENCE_END_RE = re.compile(r"^(\s*)(`{3,}|~{3,})\s*$")
_INDENTED_RE = re.compile(r"^(?: {4}|\t)")
_SHELLS = ("bash", "sh", "zsh", "shell", "console")
_KEEL_CALL_RE = re.compile(r"^(?!\s*(?:Task|Steps):).*\bkeel\s+step\s")
_TASK_CUT_RE = re.compile(r"^Task:.*\b(?:of|in)\s*$")   # a Task line wrapped before its doc


class TargetError(ValueError):
    """A step target that may not be judged: its path leaves the checkout, or its committed doc does not read."""


def _unlisted(lines):
    """(LINES as the fence rule should see them, for each whether it stands in a shell fence). A fence opened on a list
    marker's own line, and the item's lines after it, lose the item's indent (the rule knows no list marker, and would
    read the closing fence as an opener); an indented block's line outside a fence is blank, as the rule opens a fence
    at any indent (a traceback's `~~~^^^` hid every line after it)."""
    pad, out, shell = 0, [], []
    mark, room, sh = "", 0, False   # the open fence's own, inside which a list marker is only text
    for x in lines:
        m = None if mark else _LIST_FENCE_RE.match(x)
        if m:
            pad = len(m.group(1))
            x = x[pad:]
        elif x.strip():
            pad = pad if len(x) - len(x.lstrip(" ")) >= pad else 0
            x = x[pad:]
        f, end = _FENCE_RE.match(x), _FENCE_END_RE.match(x)
        shell.append(bool(mark) and sh)
        if not mark:
            if f:
                mark, room, sh = f.group(2), len(f.group(1)) + 3, f.group(3).lower() in _SHELLS
            elif _INDENTED_RE.match(x):
                x = ""
        elif end and end.group(2).startswith(mark) and len(end.group(1)) <= room:
            mark = ""
        out.append(x)
    return out, shell


def own_text(text, keel=None):
    """The brief's own words: no pasted thread, quote or indented block (keel's `brief_steps` rule; the doc a wrapped
    Task line goes on to is no block), and no fenced example (keel's `fenced`; left in where keel is unread). A `keel
    step` call in a shell fence is a command the brief asks for, no example."""
    lines = (text or "").split(THREADS_HEAD, 1)[0].split("\n")
    rows, shell = _unlisted(lines)
    inside = keel.fenced(rows) if keel is not None else [False] * len(lines)
    out = []
    for x, prev, fence, sh in zip(lines, [""] + lines, inside, shell):
        if fence and not (sh and _KEEL_CALL_RE.match(x)):
            continue
        if re.match(r"^\s*>", x) or _INDENTED_RE.match(x) and (fence or not _TASK_CUT_RE.match(prev)):
            continue
        out.append(x)
    return "\n".join(out)


def field_values(text, name, keel=None):
    """The values of a brief's `NAME:` lines among its own words (own_text: no fence, quote, pasted thread or indented
    block), in order: a line as dispatch reads `After:`, a `-` or `*` before the name and stars around it allowed. The value is
    the rest of the line whole, less Markdown marks and a full stop at its ends, "" for an empty one. None where such a
    line may stand in a fence: the brief has one and keel, which tells what is inside it, is unread."""
    field = re.compile(r"^[\s*-]*%s\**:\**(.*)$" % re.escape(name), re.I)
    found = [m.group(1).strip(" \t\r`*<>\"'.") for m in map(field.match, own_text(text, keel).split("\n")) if m]
    return None if found and keel is None and re.search(r"`{3}|~{3}", text) else found


def _task_ids(head):
    """The step ids of a Task line's text before its doc, in order, less those it negates. A negation holds for the
    bare list after it ("do not build S1, S2", "not S2 or S3"), up to a ", and" after one step left out, which goes
    back to the steps built ("S1, not S2, and S3"). An "after" leaves a step out beside another one alone: "Clean up
    after S2" is work on S2, while a line that opens with it ("After S1 of <doc> lands, …") names what it waits on."""
    out, at, off = [], 0, 0   # off: how many ids the standing negation holds
    late, no = [], bool(re.match(r"Task:\s*after\b", head, re.I))   # the ids an "after" holds; anything else left out
    for m in re.finditer(r"\bS\d+\b", head):
        gap = head[at:m.start()]
        neg = _NOT_RE.search(gap)
        if neg:
            off, after = 1, neg.group(0).lower().startswith("after")
        elif not (at and _JOIN_RE.fullmatch(gap)) or (out and off == 1 and re.match(r"\s*,\s*and\b", gap)):
            off = 0
        elif off:
            off += 1
        if not off:
            out.append(m.group(0))
        elif after:
            late.append(m.group(0))
        else:
            no = True
        at = m.end()
    return out if out or no else late


def brief_steps(text, keel):
    """[(doc, step id)] the brief builds, in order, no repeats: keel's own reading (its `Steps:` lines and the `keel
    step` calls it asks for), then each `Task: … S<n> … of <doc>` line's own steps, which speak for a bare `Steps: S1`
    beside it (that line names no doc, so its ids are not read). A doc is as written, a link's or quote's marks taken
    off and `~` expanded in every form, so two spellings of one path are one target."""
    text = own_text(text, keel)
    out = list(keel.brief_steps(text))
    for m in TASK_DOC_RE.finditer(text):
        out += [(m.group(1), sid) for sid in _task_ids(text[m.start():m.start(1)])]
    bare = [(re.match(_DOC, doc), doc, sid) for doc, sid in out]
    return list(dict.fromkeys((os.path.expanduser(m.group(1) if m else doc), sid.upper()) for m, doc, sid in bare))


def _git(top, *args):
    return subprocess.run(["git", "-C", str(top), *args], capture_output=True, timeout=60)


def _origin(repo):
    """The repo's origin as (host, path), one spelling for ssh, https, a login, a `.git` tail and letter case; a local
    path or none has no host."""
    url = os.fsdecode(_git(repo, "config", "--get", "remote.origin.url").stdout).strip()
    m = re.fullmatch(r"(?:\w+://)?(?:[^@/]+@)?([^:/]+)(?::\d+(?=/))?[:/]+(.+?)(?:\.git)?/*", url)
    return (m.group(1).lower(), m.group(2).lower()) if m else ("", url)


def _common_dir(repo):
    r = _git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if r.returncode:   # another login's checkout too ("dubious ownership"): whose it is, nobody can say
        raise TargetError("git does not answer in %s" % repo)
    return os.path.realpath(os.fsdecode(r.stdout).strip())


def _foreign(top, doc):
    """True when absolute path DOC is another repo's on this host, whatever its folder is called: keel's `brief_doc_rel`
    maps a path under any folder of this repo's name onto this checkout, as a brief written on another machine needs.
    A second clone (the same origin) is this repo; a path nothing here holds is left to brief_doc_rel. TargetError
    where a link takes the path out of a checkout of this repo, or git cannot say whose the checkout is."""
    doc = tree = os.path.normpath(doc)
    while not os.path.lexists(os.path.join(tree, ".git")):
        if tree == os.path.dirname(tree):
            return os.path.exists(doc)   # in no repo: a loose copy, or nothing here
        tree = os.path.dirname(tree)
    ours = _common_dir(top)
    (host, path), here = _origin(tree), _origin(top)
    if _common_dir(tree) != ours and (host, path or tree) != here:
        if host and here[0] and path == here[1]:   # an ssh alias of one host, or a mirror on another: git's config cannot say which
            raise TargetError("%s may be a clone of this repo: its origin names %s, this one's %s" % (tree, host, here[0]))
        # an absent path under this repo's own folder name is another machine's, though a folder above it is a repo
        # (a home folder kept in git)
        below = os.path.relpath(doc, tree).split(os.sep)[:-1]
        return os.path.exists(doc) or os.path.basename(os.path.dirname(ours)) not in below
    if not os.path.realpath(doc).startswith(os.path.realpath(tree).rstrip("/") + "/"):
        raise TargetError("%s leaves the checkout" % doc)
    return False


def doc_rel(doc, keel, root, ref="HEAD"):
    """DOC as a path of the repo at ROOT (keel's `brief_doc_rel`), None for another repo's or one that fits nowhere;
    TargetError as `_foreign` says."""
    return None if os.path.isabs(doc) and _foreign(root, doc) else keel.brief_doc_rel(root, ref, doc)[0]


def step_targets(text, keel, top, ref="HEAD"):
    """[(doc, step id)] the brief builds in the repo at TOP, each doc a path of the tree at REF (keel's `brief_doc_rel`:
    a path under any checkout of the repo keeps its folders), in order, no repeats. Left out: another repo's doc, a doc
    absent at REF, a step its doc does not list; a step's status is the caller's to judge. TargetError for a path that
    leaves the checkout, a committed doc that does not read and a git that does not answer: the caller acts on no part
    of the list then."""
    try:
        return _targets(brief_steps(text, keel), keel, os.path.realpath(str(top)), ref)
    except (OSError, subprocess.SubprocessError, keel.Stop) as err:
        raise TargetError("the step targets do not read: %s" % err) from err


def _targets(named, keel, root, ref):
    steps, out = {}, []
    for doc, sid in named:
        rel = doc_rel(doc, keel, root, ref)
        if not rel:
            continue
        real = os.path.realpath(os.path.join(root, rel))
        if not real.startswith(root.rstrip("/") + "/"):
            raise TargetError("%s leaves the checkout" % doc)
        rel = os.path.relpath(real, root)
        if rel not in steps:
            steps[rel] = _step_ids(keel, root, ref, rel)
        if sid in steps[rel] and (rel, sid) not in out:
            out.append((rel, sid))
    return out


def _step_ids(keel, root, ref, rel):
    """The step ids the doc at REF lists; none where REF has no such file."""
    r = _git(root, "--literal-pathspecs", "ls-tree", "-z", "--full-tree", ref, "--", rel)
    if r.returncode:
        raise TargetError("%s does not read at %s" % (rel, ref))
    if not r.stdout:
        return set()
    if not r.stdout.startswith(b"100"):   # a link's blob is its target's path, a folder has none
        raise TargetError("%s is no plain file at %s" % (rel, ref))
    r = _git(root, "cat-file", "blob", r.stdout.split(b"\t", 1)[0].split()[2].decode())
    try:
        if r.returncode:
            raise ValueError("git cat-file: exit %d" % r.returncode)
        return {s["id"].upper() for s in keel.keel_parse(r.stdout.decode("utf-8").split("\n"))["steps"]}
    except (ValueError, keel.Stop) as err:
        raise TargetError("%s could not be parsed at %s (%s)" % (rel, ref, err)) from err


def brief_docs(text, keel=None, strict=False):
    """The docs a brief names for its steps, in order, repeats kept: its `Steps: … of <doc>` line, then keel's own
    reading (`brief_steps`, where `keel` is keel's loaded module), then its `Task: … S<n> … of <doc>` — with `strict`
    (pickup's seed gate) only a `Task: Build S<n> of <doc>`. A doc is as written: relative to the repo, or an
    absolute path (`~` expanded by keel only)."""
    text = text or ""
    named = []
    if keel is not None:
        try:
            text = own_text(text, keel)
            named = [d for d, _ in keel.brief_steps(text)]
        except Exception:  # noqa: BLE001  # cq: broad-except keel unread, its own lines still name a doc
            pass
    out = [m.group(1) for m in STEPS_DOC_RE.finditer(text)] + named
    out += [m.group(1) for m in (BUILD_TASK_RE if strict else TASK_DOC_RE).finditer(text)
            if strict or _task_ids(text[m.start():m.start(1)])]
    return out
