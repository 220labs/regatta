#!/usr/bin/env python3
"""The decision corpus: every D-item the owner was asked, with the recommendation and his answer.

Every memo, design doc and digest in the repos ends its D-items in an `➤ Answer:` line
pre-filled with the agent's recommendation (the owner's rules, How to talk). The owner
answers by editing that line or writing under it. So, walking a file's commits forward, the
first committed answer of a D-item is the model's recommendation and the HEAD answer is the owner's
decision; the commit that first changed it dates the answer. This script reads exactly what
`bin/memo` reads (it imports the parser), so a decision here is a decision there.

    corpus.py [--bench DIR]      writes DIR/corpus.jsonl and prints the breakdown

Labels per item (`kind`):
    accepted-done       answer unchanged and a `> **Done.**`-style reply follows: acted on as recommended
    accepted-silent     answer unchanged, no reply: pending, or accepted without a word (unknown)
    accepted+note       the owner kept the recommendation and added words ("Approved", a remark)
    accepted+question   the owner kept it and asked something
    overruled           the owner's answer differs in substance (another option, a no, a narrower scope)
`y_override` = overruled; `y_touched` = any of the three edited kinds; `known` = done or touched
(the item demonstrably reached the owner). Scoring uses `known` items only.

D10's shape (bin/memo's docstring; docs/record/jev-pipeline-2026-10-02.md) keeps the two apart: the
`➤ Recommended:` line is the agent's pick and the `➤ Answer:` block under it starts empty, so
whatever is in it is the owner's, even when it arrived in the doc's own commit (F12, the case the old
diff misread as the recommendation). A new-shape item is labelled on "the block is non-empty":
    empty               accepted-done / accepted-silent, as above
    accepted-answered   the owner answered and agreed: the recommended option's letter alone, the
                        recommendation's words, "= recommended" (the form's button), its bulk
                        form "= recommended (accept all)" (`bulk` = 1, docs/subagent-cache-2026-10-04.md
                        D5), "as recommended" / "take the recommendation"… or a bare
                        yes/ok/agree… (a yes to a negative pick reads as a no to it: overruled)
    accepted+note/+question, overruled   as above; with options, the letter decides (after
                        any "yes," or "as recommended,"), and free text with no letter overrules
    superseded          "superseded, no pick", a bare "superseded", or "superseded by …" naming no
                        option and making no choice: neither overruled nor known for scoring
    a relay or a take   `Relayed from <who> (…): <pick>`, `Taken unattended (…): <pick>`: the pick after the
                        head, labelled as above (pick_body)
Any answer but a superseded one is `y_touched` here — the bench's `touched` asks whether the owner writes anything, and in
this shape answering is writing. The recommendation is the first committed non-empty Recommended
line; the wait runs from the item's first commit to the first commit with a non-empty block. An
answer block that runs into prose below the list (no heading or `---` after it) is skipped,
counted as `answer-runs-on`.

Data stays outside git (--bench, default bench/decisions in the core's log dir): the corpus
quotes every repo's docs, guarded ones included. Python 3.9, stdlib only.
"""
import argparse
import collections
import datetime as dt
import importlib.machinery
import importlib.util
import json
import os
import re
import statistics
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import _regatta  # noqa: E402  keel through the core's tool() (G37); `memo` is the overlay's old name for it.
ROOT = os.environ.get("CORPUS_ROOT") or _regatta.projects()  # the env: test_corpus.sh's fixture repo
DEFAULT_BENCH = _regatta.data("decisions")
# the core's reader of the `Records-moved-from:` trailer and its path scope (coding-scope S7), loaded once
MOVED_SCOPE = _regatta.common().moved_scope
MEMO = _regatta.find("keel") or _regatta.find("memo")  # None: load_memo raises, and bin/interruptions,
# which imports this file, counts the other channels
# the repos read: every folder under ROOT (bin/interruptions sets its own); CORPUS_DIRS names them for a test
DIRS = tuple(os.environ["CORPUS_DIRS"].split(",")) if os.environ.get("CORPUS_DIRS") else tuple(sorted(
    d for d in (os.listdir(ROOT) if os.path.isdir(ROOT) else []) if not d.startswith(".") and os.path.isdir(os.path.join(ROOT, d))))
# folders whose `➤ Answer` lines describe the format rather than ask anything
EXCLUDE = ("/.claude/worktrees/", "/skills/", "/templates/", "/bin/", "/agents/", "/rules/",
           "/lessons/", "/hooks/", "/bench/", "-corpus-review-")  # the review sheet is about decisions, not one
TEMPLATE_RE = re.compile(r"\{\{|<the recommendation>|^\s*$|pre-filled with|line pre-filled")
OPTIONS_RE = re.compile(r"\((?:a|b|c|i|ii)\)|(?:^|\s)\(?[ABC]\)|\boption\b|\beither\b", re.I)
# a picked option in a D10 answer: `B`, `b`, `**B**`, `B — because…`, `B?`, `B (and…)`, or `B` with
# a note on the next line; a letter that starts a word ("A lot cheaper") is not a pick
LETTER_RE = re.compile(r"^\s*\**([A-Za-z])\**(?=\n|\s*(?:$|[—–\-:.,;?!(]))")
# the form's "take the recommendation" button writes exactly this (bin/memo); it agrees whatever the
# pick. "Accept all recommendations" writes it with "(accept all)", so a bulk click reads apart (`bulk`)
TAKE_RE = re.compile(r"^\s*=\s*recommended(?:\s*\(accept all\))?\s*$", re.I)
BULK_RE = re.compile(r"^\s*=\s*recommended\s*\(accept all\)\s*$", re.I)
AGREE_RE = re.compile(r"^\s*(?:yes|yeah|yep|yup|ok|okay|agree|agreed|approved|sure|fine|lgtm|sounds good|all good)\b"
                      r"[\s.!—–\-:,]*", re.I)
ITEM_LEAD_RE = re.compile(r"^\s*(?:Other\s*[—–:-]\s*)?(?:D\d+\s*[:.—–-]\s*)?", re.I)
REC_AGREE_RE = re.compile(
    r"^\s*(?:(?:yes|yeah|yep|yup|ok|okay|agree|agreed|approved|sure|fine)\b[\s.!—–\-:,]*)?"
    r"(?:(?:=|as|per)\s*(?:the\s+|your\s+)?recommend(?:ed|ation)(?:\s+(?:one|option|pick))?"
    r"|(?:(?:i|we)(?:['’]d|['’]ll|\s+would|\s+will)?\s+)?(?:go|agree|follow|take|stick|going)\s+(?:with\s+)?"
    r"(?:the\s+|your\s+)?recommend(?:ed|ation)(?:\s+(?:one|option|pick))?"
    r"|recommended(?=\s*(?:$|[.!—–\-:,;?(])))(?![\w'’])"
    r"[\s.!—–\-:,]*",
    re.I,
)
PAREN_LETTER_RE = re.compile(r"^(?:\(\s*(?:option\s+)?|option\s+)\**([A-Za-z])\**\s*\)?(?=\n|\s*(?:$|[—–\-:.,;?!(]))", re.I)
CONTRADICT_RE = re.compile(r"^(?:(?:actually\s+|wait[\s,]+|(?:but|except|however)[\s,]+)?(?:no|not|never|instead|rather)"
                           r"|(?:but|except|however)[\s,]+(?:scrap|drop|skip|cancel|wait|hold|change|switch))\b", re.I)
# "Recommended: Monday" names its own answer: the bare word agrees only when nothing follows it
BARE_REC_RE = re.compile(r"^\s*(?:(?:yes|yeah|yep|yup|ok|okay|agree|agreed|approved|sure|fine)\b[\s.!—–\-:,]*)?recommended\b", re.I)
# an option letter standing alone in a note ("but B", "**C** instead"); "A" or "I" before a lowercase word is English
STANDALONE_LETTER_RE = re.compile(r"(?<![\w'’])\**([A-Z])\**(?![\w'’])")
# a choice inside a "superseded by …" answer: a pick, not a supersession
CHOICE_RE = re.compile(r"\b(?:take|pick|picked|choose|chose|go\s+with|use|in\s+favou?r\s+of)\b", re.I)
# letters an item without listed options may still name (the old shape keeps its options in prose)
ANY_LETTERS = frozenset("ABCDEFGH")
SUPERSEDED_RE = re.compile(
    r"^\s*(?:"
    r"superseded(?:\s*(?:[,;:—–/-]\s*|\(\s*)no\s+pick\b[^?]*"
    r"|\s+(?:by|in)\s+[^?\n]+?(?:\s*(?:[,;:—–/-]\s*|\(\s*)no\s+pick\b[)]?)?"
    r")?"
    r"|no\s+pick\s*(?:[,;:—–/-]\s*|\(\s*)superseded\b[^?]*"
    r")\s*[.!]*$",
    re.I,
)
# a bare yes to a negative pick ("no, skip it") reads as a no to the pick; ok, agreed and the rest still agree
YES_RE = re.compile(r"^\s*(?:yes|yeah|yep|yup)\b", re.I)
NEGATIVE_RE = re.compile(r"^\s*(?:no|not|don't|do not|never|skip)\b", re.I)
DONE_RE = re.compile(r"^\s*>\s*\*\*(Done|Built|Designed|Applied|Fixed|Landed|Launched|Not built|Deferred|Shipped|Weekly)", re.I)
# A relayed or taken answer (`Relayed from <who> (<source>, <date>): A — …`, `Taken unattended (…): …`) is the pick
# after its head, judged as any answer: the head alone is free text with no letter, which read every relay as
# overruled (16 in the 2026-11-09 memo's week; embark 2026-11-02 D3-A, landing-rest). keel's own head pattern where
# keel has it, so the two read one shape; this copy of it otherwise.
TAKEN_HEAD_RE = re.compile(r"^\s*(?:Taken (?:unattended|in chat) \([^)]*\)|Relayed from [^:\n]{0,80}):\s*")


def pick_body(memo, final):
    """`final` without a relay's or a take's head: the pick it carries."""
    m = (getattr(memo, "PICK_TAKEN_RE", None) or TAKEN_HEAD_RE).match(final or "")
    return final[m.end():] if m and final[m.end():].strip() else final   # a head with no pick stays as written


def load_memo():
    if not MEMO:
        raise FileNotFoundError("memo (keel) not installed")
    loader = importlib.machinery.SourceFileLoader("memo", MEMO)
    spec = importlib.util.spec_from_loader("memo", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def sh(*args, cwd=None):
    # errors="replace": one non-UTF-8 byte in an old revision must not lose the whole channel
    return subprocess.run(args, capture_output=True, text=True, errors="replace", cwd=cwd).stdout


def file_history(repo: str, rel: str) -> list:
    """Oldest first, with the path each blob actually had. Lower similarity recovers edited moves.

    A delete/add of decision documents could be a re-file Git could not follow. That first
    snapshot, or a shallow boundary, cannot date an answer it holds; only earlier history can.
    A copy (`C`, which `--follow` reports beside renames) is the document's introduction: its
    source stays, so the source's history is another document's and is never read as this one's.
    A followed rename starts fresh too when its source is not a decision document, is excluded,
    or the whole commit pairs that source with another destination. A first commit carrying a
    `Records-moved-from:` trailer whose scope covers the file moved it in from another repo, so it cannot date it either.
    """
    log = sh("git", "-C", repo, "log", "--follow", "-M20%", "--format=%H %ct",
             "--name-status", "-z", "--", rel)
    parts, commits = iter(log.split("\0")), []
    sha, ts = None, None
    for part in parts:
        token = part.lstrip("\n")
        if re.fullmatch(r"[0-9a-f]{40,64} \d+", token):
            sha, ts = token.split()
        elif token and sha:
            old = next(parts, None)
            path = next(parts, None) if token.startswith(("R", "C")) else old
            if old is None or path is None:
                break  # a log cut mid-entry (git killed): keep the whole entries read so far
            commits.append((sha, int(ts), path, token, old))
    for i, (sha, ts, path, status, source) in enumerate(commits):
        if status.startswith("C") or (status.startswith("R") and not same_document_rename(repo, sha, source, path)):
            # Newest first: everything older belongs to another document or a template.
            commits = commits[:i] + [(sha, ts, path, "A", source)]
            break
    commits.reverse()
    if not commits:
        return []
    first_sha, _, first_path, status, _ = commits[0]
    raw = sh("git", "-C", repo, "cat-file", "commit", first_sha)
    header = raw.split("\n\n", 1)[0]
    parents = [l.split()[1] for l in header.splitlines() if l.startswith("parent ")]
    # a file a commit moved in from another repo (coding-scope S7) holds no answer's date: Git cannot follow a move
    # across repos, so it is the first snapshot of an older history. The trailer's path scope (the core's
    # moved_scope) keeps the same commit's own new docs dated.
    moved = MOVED_SCOPE(raw.partition("\n\n")[2])
    dated = status == "A" and bool(header) and not (moved and moved(first_path))
    if parents:
        visible = sh("git", "-C", repo, "show", "-s", "--format=%P", first_sha).split()
        dated = dated and len(parents) == 1 and visible == parents
        if dated:
            dated = sh("git", "-C", repo, "cat-file", "-t", parents[0]).strip() == "commit" and not refiled_from(
                repo, parents[0], first_sha)
    return [(sha, ts, path, i > 0 or dated, status.startswith(("R", "C")))
            for i, (sha, ts, path, status, _) in enumerate(commits)]


DATED_NAME = re.compile(r"(?<!\d)\d{4}-\d{2}-\d{2}(?!\d)")


def same_document_rename(repo: str, sha: str, source: str, path: str) -> bool:
    """Validate --follow's source against the whole commit and the parent's corpus scope.

    Path-limited rename detection can steal a source actually filed elsewhere in the commit.
    Keep the diff unrestricted so its stronger pairing wins, including non-Markdown destinations.
    A dated memo renamed to another date is a new memo written from its sibling's template.
    """
    if any(x in "/" + source for x in EXCLUDE):
        return False
    was, now = (set(DATED_NAME.findall(os.path.basename(p))) for p in (source, path))
    if was and now and not was & now:
        return False
    parts = iter(sh("git", "-C", repo, "diff-tree", "-r", "-M20%", "--diff-filter=R",
                    "--name-status", "-z", sha + "^", sha).split("\0"))
    for status in parts:
        if status:
            old, new = next(parts, None), next(parts, None)
            if old is None or new is None:
                return False  # a cut diff proves no pairing: start the document fresh
            if (old == source) != (new == path):  # either end paired elsewhere: another document
                return False
    return "➤ Answer" in sh("git", "-C", repo, "show", "%s^:%s" % (sha, source))


def refiled_from(repo: str, parent: str, sha: str) -> list:
    """Decision documents `sha` deleted: the corpus would have read each (a `➤ Answer` line in
    `parent`, no EXCLUDE part, unpaired by `-M20%`), so a document added beside one may be its
    unfollowed re-file; a decision document moved elsewhere in the commit is no candidate.
    Detect renames across the whole tree before filtering genuine deletions to Markdown sources.
    An unrelated deletion (a README, a brief) proves nothing either way and leaves the add dated."""
    gone = [p for p in sh("git", "-C", repo, "diff-tree", "-r", "-M20%", "--diff-filter=D",
                          "--name-only", "-z", parent, sha).split("\0")
            if p.endswith(".md") and not any(x in "/" + p for x in EXCLUDE)]
    if not gone:
        return []
    held = sh("git", "-C", repo, "grep", "-l", "-z", "--fixed-strings", "\u27a4 Answer", parent, "--",
              *(":(literal)" + p for p in gone))
    return [p.split(":", 1)[1] if ":" in p else p for p in held.split("\0") if p]


def norm(s):
    if s is None:
        return None
    return re.sub(r"\s+", " ", s).strip().rstrip(".").lower()


def names_letter(tail: str, letters, but: str = "") -> bool:
    """True when `tail` names one of `letters` (other than `but`) as a pick would: a capital standing
    alone ("but B", "**C** instead"), bar an "A" or "I" opening a sentence before a lowercase word
    ("A bit slower is fine"); or a lowercase letter after "option" (any), after but/take/pick, or ending
    the note (never "a" or "i" there: the article and the pronoun)."""
    tail = tail or ""
    but = (but or "").upper()
    for m in STANDALONE_LETTER_RE.finditer(tail):
        x = m.group(1)
        if x in ("A", "I") and re.match(r"\s+[a-z]", tail[m.end():]) \
                and re.search(r"(?:^|[.!?]\s+)\**$", tail[:m.start()]):
            continue
        if x in letters and x != but:
            return True
    for m in LOWER_LETTER_RE.finditer(tail):
        x = (m.group(1) or m.group(2) or m.group(3)).upper()
        if not m.group(1) and x in ("A", "I"):
            continue
        if x in letters and x != but:
            return True
    return False


# a lowercase option letter: after "option", after but/take/pick, or alone at the note's end
LOWER_LETTER_RE = re.compile(r"\boption\s+\**([a-z])\**(?![\w'’])"
                             r"|\b(?:but|take|pick)\s+\**([a-z])\**(?![\w'’])"
                             r"|(?<![\w'’.])\**([a-z])\**\s*[.!]*$")


def is_superseded(text: str, options: tuple = (), labels: tuple = ()) -> bool:
    """True when `text` closes the item as superseded without picking a listed option: "superseded,
    no pick" and a bare "superseded" always; "superseded by …" only while it names no option (a letter,
    bold or lowercase at the end, a label) and makes no choice ("in favour of", "take")."""
    b = ITEM_LEAD_RE.sub("", text or "", count=1).strip()
    if "?" in b or not SUPERSEDED_RE.match(b):
        return False
    if re.search(r"\bno\s+pick\b", b, re.I):
        return True
    rest = re.sub(r"^superseded\b", "", b, count=1, flags=re.I)
    if CHOICE_RE.search(rest):
        return False
    letters = {o[0].upper() for o in (options or ()) if o} or ANY_LETTERS
    m = re.match(r"^\s*(?:by|in)\s+(?:option\s+)?\**([A-Za-z])\**\s*[.!]*$", rest, re.I)
    if m and m.group(1).upper() in letters:
        return False
    if names_letter(rest, letters):
        return False
    for lab in labels or ():
        lab = REC_LABEL_RE.sub("", lab).strip()
        if len(lab) > 1 and re.search(r"(?<![\w'’])%s(?![\w'’])" % re.escape(lab), rest, re.I):
            return False
    return True


REC_LABEL_RE = re.compile(r"\(\s*recommended\s*\)", re.I)


def rec_agree(f: str):
    """REC_AGREE_RE's match on `f`, or None for a bare "Recommended" with words after it."""
    m = REC_AGREE_RE.match(f)
    if m and BARE_REC_RE.match(f) and f[m.end():].strip():
        return None
    return m


def kind_of(changed, done, rec, final):
    if not changed:
        return "accepted-done" if done else "accepted-silent"
    if is_superseded(final or ""):
        return "superseded"
    r, f = norm(rec), norm(final)
    if f.startswith(r):
        tail = f[len(r):].strip(" —-:,")
        return "accepted+question" if "?" in tail else "accepted+note"
    raw = ITEM_LEAD_RE.sub("", (final or "").strip(), count=1).strip()
    m = rec_agree(raw)
    if m:
        tail = raw[m.end():].strip()
        pick = LETTER_RE.match(rec or "")
        if not _rec_tail_refused(tail, rec, pick, ANY_LETTERS if pick else ()):
            return note_or_question(tail) if tail else "accepted-answered"
    return "overruled"


def note_or_question(tail):
    return "accepted+question" if "?" in tail else "accepted+note"


def _rec_tail_refused(tail: str, rec: str, pick: object, letters=()) -> bool:
    """True when the note after "as recommended" takes it back: a contradiction, a "not <the pick>",
    or another listed option named in it ("as recommended, but B")."""
    if tail and CONTRADICT_RE.match(tail) and not norm(tail).startswith(norm(rec)):
        return True
    if pick and names_letter(tail, letters, but=pick.group(1)):
        return True
    return bool(pick and re.search(r"\b(?:not|never|instead of|rather than)\s+" + re.escape(pick.group(1)) + r"\b", tail))


def ask_as_recommended(answer: str, labels: list, rec: set) -> bool:
    """True when an AskUserQuestion free-text answer agrees with the recommended label(s)."""
    f = ITEM_LEAD_RE.sub("", (answer or "").strip(), count=1).strip()
    if not rec or "?" in f:
        return False
    m = rec_agree(f)
    if not m:
        return False
    tail = f[m.end():].strip()
    if not tail:
        return True
    if CONTRADICT_RE.match(tail):
        return False
    for lab in labels:
        if lab in rec or not lab:
            continue
        # a label as a word of the note, never a substring ("B" in "brief", "No" in "now")
        if len(lab) > 1 and re.search(r"(?<![\w'’])%s(?![\w'’])" % re.escape(lab), tail, re.I):
            return False
        lm = re.match(r"^(?:option\s+)?([A-Za-z])(?=$|[\s—–\-:.,;()])", lab, re.I)
        if lm and re.match(r"^(?:\(\s*)?(?:option\s+)?\**%s\**\s*\)?(?=$|[\s—–\-:.,;)])" % re.escape(lm.group(1)), tail, re.I):
            return False
    # another option's letter anywhere in the note ("as recommended, but B"), as the memo channel reads it
    others = {lm.group(1).upper() for lab in labels if lab and lab not in rec
              for lm in [re.match(r"^(?:option\s+)?([A-Za-z])(?=$|[\s—–\-:.,;()])", lab, re.I)] if lm}
    return not names_letter(tail, others)


def kind_new(done, rec, final, options):
    """A D10 item's label: the Answer block is the owner's alone, so empty = not answered."""
    if not final.strip():
        return "accepted-done" if done else "accepted-silent"
    f = ITEM_LEAD_RE.sub("", final.strip(), count=1).strip()
    if not f:
        return "overruled"
    if TAKE_RE.match(f):
        return "accepted-answered"
    if is_superseded(f, options):
        return "superseded"
    rec_m = rec_agree(f)
    agree = rec_m or AGREE_RE.match(f)
    pick = LETTER_RE.match(rec) if options else None
    if pick:
        # "B", "Yes, B", "ok — A", "As recommended, B": the letter decides, after any word of agreement
        body = f[agree.end():] if agree else f
        mf = LETTER_RE.match(body) or PAREN_LETTER_RE.match(body)
        if mf:
            if mf.group(1).upper() != pick.group(1).upper():
                return "overruled"
            tail = body[mf.end():].strip(" —–-:.,;\n")
            return note_or_question(tail) if tail else "accepted-answered"
    if norm(f) == norm(rec):
        return "accepted-answered"
    if agree and (rec_m or not (NEGATIVE_RE.match(rec) and YES_RE.match(f))):
        tail = f[agree.end():].strip()
        letters = {o[0].upper() for o in (options or ()) if o}
        if rec_m and _rec_tail_refused(tail, rec, pick, letters):
            return "overruled"
        return note_or_question(tail) if tail else "accepted-answered"
    if not pick:
        r, nf = norm(rec), norm(f)
        if re.match(re.escape(r) + r"(?=$|[\s—–\-:.,;!?(])", nf):
            return note_or_question(nf[len(r):].strip(" —–-:,"))
    # free text on a choice with no letter in it, or words that are not the recommendation's
    return "overruled"


def row(it, repo, path, m, rec, final, kind, known, touched, wait, has_options, repo_path=None):
    """One corpus row; a D10 row also carries `shape: new` (questions.py words its state by it)."""
    rec_date = dt.datetime.utcfromtimestamp(rec[1]).strftime("%Y-%m-%d") if rec[1] is not None else None
    out = {
        "key": "%s:%s:%s" % (os.path.basename(repo), os.path.basename(path), it["id"]),
        "repo": os.path.basename(repo), "repo_path": repo_path or _regatta.abs_path(path), "file": os.path.relpath(path, ROOT),
        "doc_date": m.group(1) if m else rec_date, "id": it["id"], "title": it["title"],
        "body": it["body"], "recommendation": rec[0], "final": final, "rec_date": rec_date,
        "kind": kind, "y_override": int(kind == "overruled"), "y_touched": int(touched),
        "known": int(known), "bulk": int(bool(BULK_RE.match(final or ""))),
        "wait_hours": round((wait[0] - rec[1]) / 3600, 1) if wait and rec[1] is not None else None,
        "answered_ts": wait[0] if wait else None,  # bin/interruptions windows D-items on it
        "answered_commit": wait[1] if wait else None,
        "has_options": has_options,
        "state_chars": len((it["title"] or "") + (it["body"] or "") + rec[0]),
    }
    if it.get("shape") == "new":
        out["shape"] = "new"
    return out


def build(memo, files=None):
    if files is None:
        files = []
        for d in DIRS:
            out = sh("grep", "-rl", "➤ Answer", "--include=*.md", os.path.join(ROOT, d))
            files += [f for f in out.split("\n") if f]
    files = sorted(set(f for f in files if not any(x in f for x in EXCLUDE)))
    items, skipped = [], collections.Counter()
    for path in files:
        memo_path = _regatta.abs_path(path)
        repo = sh("git", "rev-parse", "--show-toplevel", cwd=os.path.dirname(memo_path)).strip()
        if not repo:
            skipped["no-repo"] += 1
            continue
        # both sides resolved: git names the toplevel by its real path, grep by the one it was given
        rel = os.path.relpath(os.path.realpath(memo_path), os.path.realpath(repo))
        commits = file_history(repo, rel)
        if not commits:
            skipped["uncommitted"] += 1
            continue
        first, changed_at = {}, {}
        new_first, answered_at = {}, {}  # D10's shape: first Recommended line, first non-empty block
        answered_seen = set()
        previous_answers, previous_titles = {}, {}
        for sha, ts, historic_path, dated, moved in commits:
            blob = sh("git", "-C", repo, "show", "%s:%s" % (sha, historic_path))
            if not blob:
                continue
            try:
                _, its, _ = memo.parse(blob)
            except Exception:  # cq: broad-silent memo's parser is a peer: a blob that will not parse is skipped
                continue
            # D-ids repeat in every memo: across a rename, an item whose title differs is
            # another document's, and its earlier state is dropped rather than carried.
            retitled = {it["id"] for it in its if moved and it["id"] in previous_titles
                        and norm(it["title"]) != previous_titles[it["id"]]}
            for key in retitled:
                for state in (first, changed_at, new_first, answered_at, previous_answers):
                    state.pop(key, None)
                answered_seen.discard(key)
            for it in its:
                proven = dated and it["id"] not in retitled  # a followed move dates what it first holds
                if it.get("shape") == "new":
                    if it["recommended"] and it["id"] not in new_first:
                        if moved and it["id"] in first:  # converted at a move: asked when the old box was
                            new_first[it["id"]] = (it["recommended"], first[it["id"]][1], first[it["id"]][2])
                        else:  # a pick filled in later counts from that commit
                            new_first[it["id"]] = (it["recommended"], ts if proven else None, sha)
                    if (it["answer"] or "").strip() and it["id"] not in answered_seen:
                        answered_seen.add(it["id"])
                        if moved and it["id"] in first:
                            # A conversion carries provenance only while its answer is unchanged.
                            if norm(it["answer"]) != norm(previous_answers.get(it["id"])):
                                if dated:
                                    answered_at[it["id"]] = (ts, sha)
                            elif it["id"] in changed_at:
                                answered_at[it["id"]] = changed_at[it["id"]]
                            elif first[it["id"]][1] is not None:  # the prefill stood: its own commit
                                answered_at[it["id"]] = first[it["id"]][1:]
                        elif proven:
                            answered_at[it["id"]] = (ts, sha)
                    continue
                a = it["answer"]
                if a is None:
                    continue
                if it["id"] not in first:
                    first[it["id"]] = (a, ts if proven else None, sha)
                elif it["id"] not in changed_at and norm(a) != norm(first[it["id"]][0]):
                    changed_at[it["id"]] = (ts, sha)
            previous_answers = {it["id"]: it["answer"] for it in its}
            previous_titles.update({it["id"]: norm(it["title"]) for it in its})  # the last title each id had
        try:
            with open(memo_path, encoding="utf-8", errors="replace") as source:
                lines, its, _ = memo.parse(source.read())
        except Exception:
            skipped["parse-error-head"] += 1
            continue
        m = re.search(r"(\d{4}-\d{2}-\d{2})", os.path.basename(memo_path))
        for k, it in enumerate(its):
            if it.get("shape") == "new":
                r = new_item(memo, it, k, its, lines, new_first, answered_at, memo_path, repo, m, skipped, repo_path=memo_path)
                if r:
                    items.append(r)
                continue
            rec = first.get(it["id"], (None, None, None))
            final = it["answer"]
            if final is None or rec[0] is None:
                continue
            if TEMPLATE_RE.search(rec[0]) or TEMPLATE_RE.search(final):
                continue
            nxt = its[k + 1]["start"] if k + 1 < len(its) else len(lines)
            tail = lines[(it["answer_end"] or it["end"]):nxt]
            done = any(DONE_RE.match(l) for l in tail)
            changed = norm(rec[0]) != norm(final)
            kind = kind_of(changed, done, rec[0], final)
            sup = kind == "superseded"
            items.append(row(it, repo, memo_path, m, rec, final, kind, (done or changed) and not sup,
                             kind in ("overruled", "accepted-answered", "accepted+note", "accepted+question"),
                             changed_at.get(it["id"]), bool(OPTIONS_RE.search(it["body"] or "")), repo_path=memo_path))
    return items, skipped


def new_item(memo, it, k, its, lines, new_first, answered_at, path, repo, m, skipped, repo_path=None):
    """One D10-shape item as a corpus row, or None: uncommitted, describing the format, or an answer
    block that runs into prose below the D-list (memo's own guard; the agent's text there would
    read as the owner overruling). `touched` is the bench's question as written — the owner wrote anything —
    which in this shape is any answer at all (bar a superseded item with no pick); `known` the same, or a
    reply that acted on it."""
    rec = new_first.get(it["id"])
    if not rec:
        return None
    if TEMPLATE_RE.search(rec[0]):
        return None
    if it["answer_line"] is not None:
        prefix = lines[it["answer_line"]].split(memo.ANSWER, 1)[0]
        try:
            memo.guard_block(it, lines, re.match(r"\s*", prefix).group(0))
        except memo.Stop:
            skipped["answer-runs-on"] += 1
            return None
    final = it["answer"] or ""
    answered = bool(final.strip())
    nxt = its[k + 1]["start"] if k + 1 < len(its) else len(lines)
    done = any(DONE_RE.match(l) for l in lines[(it["answer_end"] or it["end"]):nxt])
    kind = kind_new(done, rec[0], pick_body(memo, final), it.get("options"))
    sup = kind == "superseded"
    return row(it, repo, path, m, rec, final, kind, (done or answered) and not sup, answered and not sup,
               answered_at.get(it["id"]) if answered else None,
               bool(it.get("options")) or bool(OPTIONS_RE.search(it["body"] or "")), repo_path=repo_path)


def apply_chat(items, evidence, confirmed):
    """Answers the owner gave in chat, read from the transcripts (chat_evidence.py) and confirmed by
    him on the review sheet, become labels: an item he accepted in chat is known and untouched
    (he did not write on the doc, which is what `touched` measures), one he overruled in chat
    is known, touched and overruled. Items the chat never mentioned stay unknown unless the
    doc as a whole was approved."""
    ok = None if confirmed == "all" else set(x.strip() for x in confirmed.split(","))
    n = 0
    for it in items:
        if it["kind"] != "accepted-silent":
            continue
        ev = evidence.get(it["file"]) or {}
        r = ev.get("reading")
        base = os.path.basename(it["file"])
        if not r or (ok is not None and base not in ok):
            continue
        st = (r.get("items") or {}).get(it["id"], {}).get("status", "not_mentioned")
        if st == "not_mentioned" and (r.get("doc_level") or {}).get("status") == "approved":
            st = "accepted"
        if st == "accepted":
            it.update(kind="accepted-chat", known=1, y_touched=0, y_override=0)
        elif st == "overruled":
            it.update(kind="overruled-chat", known=1, y_touched=1, y_override=1)
        elif st == "question":
            it.update(kind="question-chat", known=1, y_touched=1, y_override=0)
        else:
            continue
        n += 1
    print("chat readings applied to %d items" % n)


def apply_review(items, review):
    """The owner's own answers to the review sheet (docs/jev-corpus-review-<date>.md), typed into
    JSON by the session that reads them. `applied` = he said go in some form: known, untouched;
    an item he names as overruled or questioned: known, touched (and overruled)."""
    n = 0
    for it in items:
        if it["kind"] != "accepted-silent":
            continue
        r = review.get(os.path.basename(it["file"]))
        if not r:
            continue
        st = (r.get("items") or {}).get(it["id"]) or r.get("default", "unknown")
        if st in ("applied", "accepted"):
            it.update(kind="accepted-review", known=1, y_touched=0, y_override=0)
        elif st == "overruled":
            it.update(kind="overruled-review", known=1, y_touched=1, y_override=1)
        elif st == "question":
            it.update(kind="question-review", known=1, y_touched=1, y_override=0)
        elif st == "mine":
            # The owner's words were in the first commit (edit and doc committed together), so the
            # diff read them as the recommendation: touched, not overruled
            it.update(kind="touched-review", known=1, y_touched=1, y_override=0)
        else:
            continue
        n += 1
    print("review answers applied to %d items" % n)


def summary(items, skipped):
    kinds = collections.Counter(i["kind"] for i in items)
    known = [i for i in items if i["known"]]
    print("items: %d in %d docs (skipped %s)" % (len(items), len(set(i["file"] for i in items)), dict(skipped) or "none"))
    print("kinds:", dict(kinds.most_common()))
    print("known (reached the owner): %d; overruled among known: %d (%.0f%%); touched among known: %d (%.0f%%)" % (
        len(known), sum(i["y_override"] for i in known), 100.0 * sum(i["y_override"] for i in known) / max(1, len(known)),
        sum(i["y_touched"] for i in known), 100.0 * sum(i["y_touched"] for i in known) / max(1, len(known))))
    print("per repo (all / known / overruled):")
    for repo in sorted(set(i["repo"] for i in items)):
        s = [i for i in items if i["repo"] == repo]
        print("  %-10s %3d / %3d / %2d" % (repo, len(s), sum(i["known"] for i in s), sum(i["y_override"] for i in s)))
    waits = [i["wait_hours"] for i in items if i["wait_hours"] is not None]
    if waits:
        print("hours from recommendation to the owner's edit: median %.1f, p75 %.1f, max %.1f (n=%d)" % (
            statistics.median(waits), sorted(waits)[int(0.75 * len(waits))], max(waits), len(waits)))
    chars = [i["state_chars"] for i in items]
    print("state chars: median %d, p90 %d, max %d; total %d (about %d tokens)" % (
        statistics.median(chars), sorted(chars)[int(0.9 * len(chars))], max(chars), sum(chars), sum(chars) // 4))
    print("items with enumerated options: %d" % sum(1 for i in items if i["has_options"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bench", default=os.environ.get("BENCH", DEFAULT_BENCH))
    ap.add_argument("--examples", type=int, default=0, help="print N overruled examples")
    ap.add_argument("--chat", help="chat-evidence.json from chat_evidence.py: apply its readings")
    ap.add_argument("--confirmed", default="all",
                    help="with --chat: comma-separated doc basenames whose reading the owner confirmed, or 'all'")
    ap.add_argument("--review", help="the owner's answers to the review sheet (review_sheet.py), as JSON: "
                    '{"<doc basename>": {"default": "applied|unknown", "items": {"D3": "overruled|question"}}}')
    a = ap.parse_args()
    memo = load_memo()
    items, skipped = build(memo)
    if a.chat:
        apply_chat(items, json.load(open(a.chat)), a.confirmed)
    if a.review:
        apply_review(items, json.load(open(a.review)))
    os.makedirs(a.bench, exist_ok=True)
    out = os.path.join(a.bench, "corpus.jsonl")
    with open(out, "w") as f:
        for i in items:
            f.write(json.dumps(i, ensure_ascii=False) + "\n")
    summary(items, skipped)
    print("wrote", out)
    for i in [i for i in items if i["kind"] == "overruled"][:a.examples]:
        print("- [%s] %s\n    rec:   %s\n    final: %s" % (i["key"], i["title"][:90], i["recommendation"][:110], i["final"][:160]))


if __name__ == "__main__":
    main()
