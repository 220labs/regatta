"""Temporary questions at a finish stop; answers keep their existing provenance gates."""
import contextlib
import datetime as dt
import io
import json
import os
from pathlib import Path
import re
import subprocess


MARK = "Stop-Doc: yes"
SOURCE = re.compile(r"^Stop-Source: (D\d+) (.+)$", re.M)
TRAILER = "Stood-By: keel stop"
# The marker's dispatch-brief twin: a stop doc is always its own `-ask.md`, never the branch's brief (traps-keel).
ASK_SUFFIX = "-ask.md"
# The words after a feedback marker on its own line: every form keel's FEEDBACK_HEAD_RE or FEEDBACK_LEAD_RE takes
# (`**Open feedback:** fix X`, `## Open feedback: fix X`, `Open feedback goes below this line: fix X` too, review r3),
# bar the templates' own text (`**Open feedback.** Anything the decisions miss goes here.`, "goes below this line").
FEEDBACK_TEMPLATE_RE = re.compile(r"(?:goes below this line|anything the decisions miss goes here)\.?", re.I)


class Unready(Exception):
    """A fold that cannot be judged now (no provenance peer, a Save mid-write, a race, git failing to read): a wait that
    retries, never the owner's hold, which only a missing, non-letter or unproven answer is (review r2)."""


# build-review's provenance walk names a git failure in its reason rather than raising: `git log could not read …`, or a
# version that `does not read` / `does not parse` because git cat-file failed (keel's _blobs_at Stop, quoted in its
# parentheses). That is git failing, which nobody can answer: a wait, never the owner's hold, which autofinish-run reads
# as final (issue [stop-doc-edges]). A version keel itself cannot parse keeps its hold (S7: err to no permission). Matched
# from the reason's start: a refusal quotes the answering commit's subject, which its builder words.
GIT_READ_RE = re.compile(r"^git log could not read |^the version of .* does not (?:read|parse) \(git ")
# A rewritten relay's replaced history (build-review's relay_before_rewrite): a git read that failed here, and origin's
# record of it (forced_tips) unread on a failure that passes, are the wait too. Any
# other (no gh, no login, no such repository, origin not on GitHub, a tip origin no longer serves) keeps the hold, whose
# words tell the owner the way out, since no later read clears it. The sentence before the parenthesis is matched whole:
# it is longer than the parts of a commit's subject and trailer a refusal quotes, which its builder words.
RELAY_READ_RE = re.compile(
    r"; its owner's relay line is unbound: no history of \S+ a rewrite left behind holds it as a relay commit of this item "
    r"wrote it, here or on origin \((?:a replaced tip did not read here \(|"
    r"(?:GitHub's force pushes of \S+ did not read|its replaced tips did not read from origin) \(.*(?:timed? ?out|deadline exceeded|connection (?:refused|reset|closed)|"
    r"could not resolve host|no such host|temporary failure in name|network is unreachable|no route to host|"
    r"error connecting|check your internet connection|rate limit|(?:http|returned error:) (?:408|429|5\d\d)|"
    # git's over https (curl's), a transfer cut short, and a TLS handshake that failed (never a certificate refused)
    r"failed to connect to|couldn'?t connect to server|empty reply from server|(?:unexpected|early|:) eof\b|"
    r"transfer closed with|end of response with|unexpected disconnect|hung up unexpectedly|closed cleanly|framing layer|too slow|broken pipe|"
    r"closed by remote host|(?:host|network) is down|can'?t assign requested address|too many open files|"
    r"stream error|connection lost|resource temporarily unavailable|cannot allocate memory|could not resolve proxy|"
    r"no output\)|gnutls_handshake\(\) failed|gnutls recv error|ssl_error_syscall|"
    # this host's own, short of disk or memory as the pack arrives
    r"invalid index-pack output|index-pack died|no space left on device|disk quota exceeded|"
    r"unable to create temporary file|out of memory|"
    # gh's: a connection GitHub drops, an answer cut short or not JSON (Python's own words end `(char N)`), its query failing
    r"goaway|\(char \d+\)|unexpected end of json|looking for beginning of value|something went wrong while executing))", re.I)


def unread_now(why):
    """Whether build-review's reason WHY for no owner provenance is a read that failed and may yet answer."""
    if GIT_READ_RE.search(why):   # a partial clone's version origin has dropped, or one damaged here: no later read mends it
        return not re.search(r"not our ref|unadvertised object|is corrupt|unable to stream", why, re.I)
    return bool(RELAY_READ_RE.search(why))


def read_git(k, top, *args):
    """k.git for a read the fold is judged by: a failure (a lock, a timeout, a damaged object) is git failing, so a
    wait (Unready), never a Stop the landing would read as the owner's hold (issue [stop-doc-edges])."""
    r = k.git(top, *args, check=False)
    if r.returncode:
        raise Unready("stop doc: git %s: %s" % (" ".join(args), ((r.stderr or r.stdout) or "exit %d" % r.returncode).strip()))
    return r


def marked(k, text):
    """Whether a doc carries the Stop-Doc marker outside fenced code: a brief that quotes the marker in an
    example is no stop doc (review r2; traps-keel's fenced-example trap)."""
    lines = text.split("\n")
    mask = k.fenced(lines)
    return any(l == MARK and not mask[i] for i, l in enumerate(lines))


def live_parent(result, body):
    """Only the server's no-base refusal permits a retry; an ordinary conflict stays refused."""
    if not result.returncode:
        return None
    message = str(body.get("message") or body.get("error") or "") + "\n" + result.stderr
    if not ("no_base" in message or "this save names no parent" in message
            or re.search(r"\bthis folder has no version\b[^\n]*\bto build on\b", message)):
        return None
    match = re.search(r"\bThe live version \(([0-9a-f]{7,64})\) was published by another\b", message)
    return match.group(1) if match else None


def versions(k, cli, env, space, timeout):
    """The space's versions as list_versions lists them, newest first; [] for anything unread."""
    try:
        r = subprocess.run([cli, "call", "list_versions", "-", "--json"], input=json.dumps({"uuid": space}),
                           capture_output=True, text=True, env=env, timeout=timeout)
        body = deploy_reply(k, json.loads(r.stdout)) if not r.returncode else {}
    except (OSError, ValueError, subprocess.TimeoutExpired, k.Stop):
        return []
    rows = body.get("versions") if isinstance(body, dict) else None
    return [v for v in rows if isinstance(v, dict)] if isinstance(rows, list) else []


def shows_older(k, row, top, sha):
    """Whether the version ROW shows this commit or an ancestor of it. Keel names a whole version `<branch>@<sha7>`
    and an answers version `answers <branch>@<sha7>`; a name that does not end so (another writer's) refuses. The
    name is `version_name` or `name`, or `label` on the newer call (the CLI's own versionLine reads all three)."""
    row = row or {}
    name = str(row.get("version_name") or row.get("name") or row.get("label") or "")
    m = re.search(r"@([0-9a-f]{7,40})$", name)
    return bool(m) and k.git(top, "merge-base", "--is-ancestor", m.group(1), sha, check=False).returncode == 0


def live_is_older(k, cli, env, space, parent, top, sha, timeout):
    """Whether building on the live version keeps every commit it shows. The retry goes ahead only when that
    commit is this host's own or an ancestor of it, so a host on an older checkout never replaces a newer page
    another host deployed (review r1). Anything unreadable refuses."""
    row = next((v for v in versions(k, cli, env, space, timeout)
                if str(v.get("sha") or v.get("id") or "").startswith(parent)), None)
    return shows_older(k, row, top, sha)


def newest_own(k, cli, env, space, top, sha, timeout):
    """The space's newest version's id, when it shows this commit or an ancestor of it (live_is_older's rule), else
    None: the version a whole deploy may name as its --base and so lay this page over whole (keel-two-roads)."""
    rows = versions(k, cli, env, space, timeout)
    row = next((v for v in rows if v.get("latest")), rows[0] if rows else None)
    vid = str((row or {}).get("sha") or (row or {}).get("id") or "")
    return vid if vid and shows_older(k, row, top, sha) else None


# A page published by two roads (keel-two-roads; traps-keel's "files through MCP with no parent"): the whole page by
# the CLI's deploy, the answers by create_version's replacements. With no --base the CLI names as its base the version
# this folder published last (its own bases.json), so after an answers version it names an older one, and the server
# merges index.html line by line between the two: where a line changed on both sides (keel inlines its state as JSON
# lines) the deploy is refused as a clash, or it lands `merged` and the CLI keeps merging into it. So each publish
# records the version it made (the pin's `version`, saved_version) and the next whole deploy names it as --base.
# The CLI's words for a refused base (spacesheep's lib/deploy.js, 1.36.0 on; helm_render's BASE_REFUSED, copied: keel
# imports no peer module): a clash names the way over it, a --base it cannot place says "Nothing was deployed.".
BASE_REFUSED = re.compile(r"To publish yours over the live version|Nothing was deployed\.|(?:✗|refused —)\s*conflict\b")


def base_refused(result, body):
    """Whether a --base deploy's refusal is the server's (or the CLI's) refusal of that base, nothing deployed."""
    if not result.returncode:
        return False
    return bool(BASE_REFUSED.search("%s\n%s" % (body.get("message") or body.get("error") or "", result.stderr or "")))


def _js_true(v):
    """A JSON value as JavaScript's `if` reads it (the CLI's `if (result.merged)`): `{}` and `[]` are true."""
    return not (v is None or v is False or v == "" or (isinstance(v, (int, float)) and not isinstance(v, bool) and v == 0))


def publish_mixed(res):
    """Whether a publish came back merged, rebased or replayed (laid on a save that landed meanwhile)."""
    return isinstance(res, dict) and (_js_true(res.get("merged")) or res.get("outcome") not in (None, "saved"))


def saved_version(res):
    """The version id a publish made, when the server saved it as sent: a whole deploy's `sha`, create_version's
    `version.id`. None for a mixed one (publish_mixed): it holds another writer's part, so the caller drops its record
    and the next whole deploy takes the no-record road (newest_own) rather than build on that part without a word
    (helm_render's deploy_dir rule). The CLI's own record is no road for it: after a merge it keeps the version the
    merge was built on, or holds the folder (spacesheep's lib/bases.js)."""
    if not isinstance(res, dict) or publish_mixed(res):
        return None
    v = res.get("version")
    vid = res.get("sha") if isinstance(res.get("sha"), str) else (v.get("id") if isinstance(v, dict) else None)
    return vid if isinstance(vid, str) and vid else None


def deploy_reply(k, body, raises=True):
    """Folder deploy returns a plain object; `call <tool> --json` returns an MCP tool result, whose tool error stops
    here, or with RAISES off comes back as {"error": its words} for the caller's own failure branch (version_reply)."""
    if not isinstance(body, dict):
        return {}
    content = body.get("content")
    text = "\n".join(c["text"] for c in content if isinstance(c, dict) and c.get("type") == "text"
                     and isinstance(c.get("text"), str)) if isinstance(content, list) else ""
    if body.get("isError"):
        if not raises:
            return {"error": text or "MCP tool returned isError"}
        raise k.Stop("spacesheep deploy refused: %s" % (text[:200] or "MCP tool returned isError"))
    if "content" not in body:
        return body
    try:
        payload = json.loads(text)
    except ValueError:
        return {}
    return payload if isinstance(payload, dict) else {}


# create_version's words for a version that went up: as sent, or laid on a save that landed meanwhile (publish_mixed,
# which records no version for it). Any other word (`conflict`, one this list lacks) is no published page.
PUBLISHED = (None, "saved", "merged", "rebased", "replayed")


def version_reply(body, space, url):
    """create_version's answer (the second-host retry) in the folder deploy's shape the rest of `sheep` reads: the
    pinned space, its address and `is_update`. The tool names a version, not the page, so the space is the one the
    call named and the address the pin's (an update keeps it), else the one the answer names under its `space` (where
    helm's deploy_data finds it; a pin made from a `Routed:` line has none). A refusal (a tool error, `ok: false`, an
    `error`, an outcome not in PUBLISHED) comes back as its message alone, so sheep's one failure branch names it, books a publish
    cap's and moves no pin onto a version the server did not save (issue [keel-second-host-parent]). A mixed one is
    published, as on both other roads: the pin moves and saved_version records none."""
    if not isinstance(body, dict) or not body:
        return {}   # an answer that does not read is no saved version: sheep's "deploy failed", the pin unmoved
    outcome = body.get("outcome")
    if body.get("ok") is False or body.get("error") or outcome not in PUBLISHED:
        return {"message": str(body.get("error") or body.get("message") or "outcome %s" % (outcome or "ok: false"))}
    out = dict(body)
    out.update(uuid=space, is_update=True)
    at = body.get("space")
    # the page's own address first: a version's answer may name the version's at its top
    out["url"] = url or (at.get("url") if isinstance(at, dict) else None) or body.get("url")
    return out


def register(sub):
    p = sub.add_parser("stop", help="temporary owner questions: add, line or fold before landing")
    verbs = p.add_subparsers(dest="stop_verb", required=True)
    a = verbs.add_parser("add", help="append and commit an irreversible question; routine picks stay with the builder")
    a.add_argument("--repo", default=".")
    a.add_argument("--doc", help="add to this stop's existing docs/handoff/<date>-<topic>-ask.md (never the dispatch brief)")
    a.add_argument("--source", required=True, help="source doc#Dn or doc#Sn; TODO.md for a new TODO line")
    a.add_argument("--question", required=True)
    a.add_argument("--option", action="append", required=True, help="A=plain-language option (repeat)")
    a.add_argument("--recommend", required=True)
    a.add_argument("--why", required=True, help="why this decision requires the owner")
    for verb in ("line", "fold"):
        a = verbs.add_parser(verb)
        a.add_argument("doc")
        if verb == "line":
            a.add_argument("--deadline", type=float, help="epoch seconds: the page's calls end by then (autofinish-run's "
                           "handover passes its own bound, so a kill never lands between the deploy and its pin)")


def path_in(k, top, rel):
    p = top / rel
    if Path(rel).is_absolute() or ".." in Path(rel).parts or not rel:
        raise k.Stop("stop doc: a repository-relative path is required")
    if any(q.is_symlink() for q in (p, *p.parents) if q != top.parent):
        raise k.Stop("stop doc: linked paths are refused")
    if not p.resolve().is_relative_to(top.resolve()):
        raise k.Stop("stop doc: the path leaves its repository")
    return p


def single(k, value):
    if not value.strip() or any(c in value for c in "\n\r\x00"):
        raise k.Stop("stop doc: each question, option and reason must be one nonempty line")
    return value.strip()


def metadata(k, text):
    if not marked(k, text):
        raise k.Stop("stop doc: no Stop-Doc marker")
    # fence-aware, as `marked` is: a quoted example `Stop-Source:` line is no source (review r3)
    lines = text.split("\n")
    mask = k.fenced(lines)
    rows = [m.groups() for i, l in enumerate(lines) if not mask[i] for m in [SOURCE.match(l)] if m]
    if len({d for d, _ in rows}) != len(rows):
        raise k.Stop("stop doc: duplicate Stop-Source item")
    return dict(rows)


def source(k, top, value):
    rel, _, anchor = value.partition("#")
    p = path_in(k, top, rel)
    if tuple(x.lower() for x in p.relative_to(top).parts[:2]) == ("docs", "handoff") or p.suffix.lower() not in (".md", ".markdown"):
        raise k.Stop("stop doc: source must be a durable design doc or TODO.md")
    try:
        text = p.read_text(encoding="utf-8")
    except FileNotFoundError:
        if rel != "TODO.md" or anchor:
            raise k.Stop("stop doc: source %s is missing" % rel)
        text = "# TODO\n"
    except (OSError, UnicodeError):
        raise k.Stop("stop doc: source %s does not read" % rel)
    if rel == "TODO.md" and not anchor:
        return p, text, None
    if not re.fullmatch(r"[DS]\d+", anchor):
        raise k.Stop("stop doc: source must name a D-item or step, or TODO.md")
    entries = k.parse(text)[1] if anchor.startswith("D") else k.keel_parse(text.split("\n"))["steps"]
    hits = [x for x in entries if x["id"] == anchor]
    if len(hits) != 1:
        raise k.Stop("stop doc: source %s has no unique %s" % (rel, anchor))
    return p, text, hits[0]


def feedback_at(k, text):
    """keel's own feedback section: the first unfenced marker after the last D-item. The first marker anywhere
    took a reply-thread marker above the D-list, put new questions above it and held the fold for good (review r2).
    A doc keel cannot parse (a D-id twice, as a brief build-review park writes into can hold) falls back to the
    first unfenced marker, so the hold still reads instead of raising."""
    try:
        return k.parse(text)[2]
    except k.Stop:
        lines = text.split("\n")
        return next(iter(k.feedback_markers(lines, k.fenced(lines))), None)


def marker_words(k, line):
    """The owner's words on a feedback marker's own line, after the marker keel matched; '' for none or a template."""
    m = k.FEEDBACK_HEAD_RE.match(line) or k.FEEDBACK_LEAD_RE.match(line)
    if not m:
        return ""
    rest = re.sub(r"[\s*_]+$", "", re.sub(r"^[\s*_.:#\u2014\u2013-]+", "", line[m.end():]))
    return "" if not rest or FEEDBACK_TEMPLATE_RE.fullmatch(rest) else rest


def feedback_words(k, lines, at):
    """Whether the section at `at` holds owner words: any line below the marker, or words on the marker's own line."""
    if at is None:
        return False
    return bool(marker_words(k, lines[at])) or any(l.strip() for l in lines[at + 1:])


def insert(k, text, block):
    """Generated questions precede the first unfenced feedback marker, preserving every owner word."""
    lines, at = text.split("\n"), feedback_at(k, text)
    before = "\n".join(lines[:at]) if at is not None else text
    after = "\n".join(lines[at:]) if at is not None else ""
    return before.rstrip() + "\n\n" + block.strip("\n") + "\n" + ("\n" + after if after else "")


def commit(k, top, rel, subject, trailers, env=None):
    # --only leaves unrelated staged work alone; literal paths cannot broaden the commit.
    k.git(top, "--literal-pathspecs", "add", "--", rel)
    k.git(top, "--literal-pathspecs", "commit", "--only", "-m",
          subject + "\n\n" + "\n".join(trailers + [TRAILER]), "--", rel, env=env or k.commit_env(top))


def add(k, a):
    top = Path(k.git(Path(a.repo), "rev-parse", "--show-toplevel").stdout.strip()).resolve()
    branch = k.head_branch(top)
    if not branch or not branch.startswith("claude/"):
        raise k.Stop("stop doc: add requires an attached claude/* branch")
    a.source = single(k, a.source)
    source(k, top, a.source)
    topic = re.sub(r"^\d{4}-\d{2}-\d{2}-", "", branch.rsplit("/", 1)[-1])
    rel = a.doc or "docs/handoff/%s-%s%s" % (dt.date.today().isoformat(), topic, ASK_SUFFIX)
    # Only an -ask.md: the branch's dispatch brief, marked, makes the answer's own fix round refuse to prepare
    # (landingready removes the brief and refuses a marked one), so the owner's answer could never land (review r2).
    # The brief is docs/handoff/<date>-<topic>.md (landingready's _brief_on), so a topic that itself ends in -ask
    # (`…-paste-ask`) passes the suffix test: refuse that name too (review r3). An unmarked -ask.md under any other
    # name is an ask doc written another way, and takes a question.
    if (not rel.startswith("docs/handoff/") or not rel.endswith(ASK_SUFFIX)
            or re.fullmatch(r"docs/handoff/\d{4}-\d{2}-\d{2}-%s\.md" % re.escape(topic), rel)):
        raise k.Stop("stop doc: use docs/handoff/<date>-<topic>%s, never the branch's dispatch brief" % ASK_SUFFIX)
    p = path_in(k, top, rel)
    if k.git(top, "status", "--porcelain", "--", rel).stdout.strip():
        raise k.Stop("stop doc: commit the existing brief before adding a question")
    old = p.read_text(encoding="utf-8") if p.exists() else "# %s — stop questions\n" % topic
    options = []
    for raw in a.option:
        letter, sep, words = raw.partition("=")
        if not sep or not re.fullmatch("[A-Z]", letter) or letter in [x[0] for x in options]:
            raise k.Stop("stop doc: options use unique A=words letters")
        options.append((letter, single(k, words)))
    if len(options) < 2 or a.recommend not in [x[0] for x in options]:
        raise k.Stop("stop doc: supply two options and a listed recommendation")
    items = k.parse(old)[1]
    if items and not marked(k, old):
        # marking it would leave its earlier items with no Stop-Source, which fold and the landing refuse for good
        # (review r3): a doc already asking questions written another way keeps them; this question gets its own doc
        raise k.Stop("stop doc: %s already holds D-items with no Stop-Source; use another %s name" % (rel, ASK_SUFFIX))
    iid = "D%d" % (max([it["n"] for it in items] + [0]) + 1)
    header = "\n\n" + MARK + "\n" if not marked(k, old) else "\n\n"
    # the heading first: a line between the last item's `➤ Answer:` box and the next heading reads as that answer
    # (review r3: a second add gave D1 the answer `Stop-Source: D2 …`)
    body = insert(k, old, header + "## Stop question %s\n\nStop-Source: %s %s\n\n" % (iid, iid, a.source)
            + "Source: [%s](<%s>).\n\n" % (a.source, os.path.relpath(top / a.source.partition("#")[0], p.parent)
                                                      + ("#" + a.source.partition("#")[2] if "#" in a.source else ""))
            + "- **%s — %s**\n" % (iid, single(k, a.question))
            + "".join("  - %s — %s\n" % opt for opt in options)
            + "\n  Reversible: no\n\n  Why the owner: %s\n\n  ➤ Recommended: %s\n\n  ➤ Answer:\n" % (
                single(k, a.why), a.recommend))
    errors, _ = k.lint(body)
    if errors:
        raise k.Stop("stop doc: lint refused the question: %s" % errors)
    env = k.commit_env(top)   # its Stop, on a torn scope registry, before anything is written
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(body, encoding="utf-8")
    commit(k, top, rel, "keel: record a stop question", ["Ask: %s#%s" % (rel, iid)], env)
    print("stop doc: committed %s#%s" % (rel, iid))
    return 0


# Each git call's bound while a deadline holds the handover: the GitHub fetch the line's github link reads is the one
# network call among them, and keel's git has no bound of its own outside the hooks (GIT_TIMEOUT). autofinish-run's
# per-doc bound counts it once (STOP_LINE_TIMEOUT's sum).
GIT_BOUND = 20


def handover(k, doc, deadline=None):
    """Line plus named failure, including when line's own plan owes no Course part. `deadline` (epoch seconds) ends the
    page's calls by then (sheep's own deadline: the carry, the deploy and the second-host retry, which it skips when
    too little is left) and bounds each git call by GIT_BOUND, so the caller's kill never cuts a deploy from its pin."""
    out, err = io.StringIO(), io.StringIO()
    old = os.environ.get(k.UNATTENDED_ENV)
    os.environ[k.UNATTENDED_ENV] = old or "stop-doc"
    git_bound = k.GIT_TIMEOUT
    if deadline is not None:
        k.GIT_TIMEOUT = GIT_BOUND if git_bound is None else min(git_bound, GIT_BOUND)
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = k.line(doc, deadline=deadline) if deadline is not None else k.line(doc)
    except Exception as e:  # cq: broad-except a broken page still leaves a named handover failure
        rc = 1
        err.write(str(e) if isinstance(e, k.Stop) else type(e).__name__)
    finally:
        k.GIT_TIMEOUT = git_bound
        if old is None:
            os.environ.pop(k.UNATTENDED_ENV, None)
        else:
            os.environ[k.UNATTENDED_ENV] = old
    line = out.getvalue().strip()
    if "[course](" not in line:
        # Keep the diagnostic local: a gate's words may name a confidential scope. The shared
        # comment and card get a named failure, alongside only the links line itself handed over.
        line = (line + " | " if line else "") + "stop doc: no course — Course page unavailable; read keel line's diagnostics"
        rc = 1
    return rc, line, err.getvalue().strip()


def landing(k, top, briefs, startup=False):
    """A foldable question may start finish; no temporary question belongs on main. A doc not judged now is a wait
    (Stop) only where no other holds: the owner's hold is said first."""
    out, unread = [], None
    for rel, text in briefs:
        if not marked(k, text):
            continue
        why = "fold owner answers into their sources and remove it before landing"
        if startup:
            try:
                fold(k, str(top / rel), check_only=True, startup=True)
            except k.Stop as e:
                # the owner's hold, with its reason: an unanswered, free-text, agent-written or changed question
                why = re.sub(r"^stop doc: ", "", str(e))
            except FileNotFoundError:
                # removed (a preparation's saved intent still names it) before its answers were folded: held
                why = "removed before its owner answers were folded into their sources"
            except (Unready, OSError, ValueError) as e:
                # nothing the owner can answer: keel failing, which the lander and the sweep read as a wait (review r2)
                unread = unread or "stop doc %s not judged now: %s" % (rel, re.sub(r"^stop doc: ", "", str(e)))
                continue
            else:
                continue
        out.append("stop doc: %s — %s" % (rel, why))
    if unread and not out:
        raise k.Stop(unread)
    return out


def owner_pick(k, br, top, rel, branch, it):
    cls, pick = k.item_pick_of(it)
    if cls == "recommended":
        pick = k.rec_letter(it)
    if cls not in ("letter", "recommended") or not pick:
        raise k.Stop("stop doc: %s needs the owner's listed pick" % it["id"])
    hit = lambda xs: next((x for x in xs if x["id"] == it["id"]), None)
    try:
        why = br.answer_source(top, rel, branch, hit, it)
        if why and unread_now(why):
            raise Unready("stop doc: %s's answer provenance not read now — %s" % (it["id"], why))
        if why:
            raise k.Stop("stop doc: %s has no owner answer provenance — %s" % (it["id"], why))
        sha, _, _, iid, path = br.answer_writer(top, rel, branch, hit, br.fold(it.get("answer")))
        if sha is None:
            raise Unready("stop doc: question changed while folding")
        (_, blob), = k._blobs_at(top, ["%s:%s" % (sha, path)])
    except k.Stop as e:
        # keel's git and _blobs_at raise their failures as Stop, worded `git …`: git failing, a wait (issue [stop-doc-edges])
        if str(e).startswith("git "):
            raise Unready("stop doc: %s's answer provenance not read now — %s" % (it["id"], e)) from e
        raise
    original = next((x for x in k.parse(blob or "")[1] if x["id"] == iid), None)
    options = lambda x: [(o[0], o[1]) for o in x["options"]]
    if not original or options(original) != options(it) or (cls == "recommended" and k.rec_letter(original) != pick):
        raise k.Stop("stop doc: %s's options changed since the owner answered" % it["id"])
    return pick


def check_steps(k, top, rel, text):
    # The ordinary finish checks a brief before removing it; folding cannot erase that obligation.
    opened = [pair for pair in k.brief_step_pairs(text, top) if k.pair_open(top, *pair)]
    if opened or any(row[0] == rel for row in k.landing_open(top)):
        raise k.Stop("stop doc: the reused brief still names an open step")
    if any(row[0] == rel for row in k.landing_unmet(top)):
        raise k.Stop("stop doc: the reused brief names a must not met")


def fold_where(k, doc):
    """(path, top, rel, branch, HEAD) of the stop doc `fold` judges, its reads' failures a wait (read_git)."""
    # the folder resolved, the leaf kept (path_in still refuses a linked leaf): an absolute path spelled through a
    # link (/tmp on macOS) is inside the resolved top (review r3); a removed folder asks git from the nearest one left,
    # so the read below names the removal, not git's "cannot change to"
    p = Path(doc).absolute()
    p = p.parent.resolve() / p.name
    at = p.parent
    while not at.is_dir() and at != at.parent:
        at = at.parent
    top = Path(read_git(k, at, "rev-parse", "--show-toplevel").stdout.strip()).resolve()
    if not p.is_relative_to(top):
        raise k.Stop("stop doc: %s is not inside %s" % (doc, top))
    rel = p.relative_to(top).as_posix()
    p = path_in(k, top, rel)
    if not rel.startswith("docs/handoff/") or p.suffix != ".md":
        raise k.Stop("stop doc: fold requires a temporary docs/handoff/ markdown doc")
    head = read_git(k, top, "rev-parse", "HEAD").stdout.strip()
    r = k.git(top, "symbolic-ref", "-q", "--short", "HEAD", check=False)
    if r.returncode not in (0, 1):   # 1 is a detached HEAD, the hold below
        raise Unready("stop doc: git symbolic-ref: %s" % (r.stderr.strip() or "exit %d" % r.returncode))
    branch = r.stdout.strip()
    if not branch.startswith("claude/"):
        raise k.Stop("stop doc: fold requires an attached claude/* branch")
    return p, top, rel, branch, head


def fold(k, doc, *, check_only=False, startup=False):
    """Fold a stop doc's owner answers into their sources and remove it. `startup` judges whether finish
    may start: the owner's provenance still counts, but the Applied records and the open-step check are the
    started finish's own work (curate.md writes them), so requiring them here would hold it forever (review r1)."""
    p, top, rel, branch, head = fold_where(k, doc)
    if read_git(k, top, "status", "--porcelain", "--", rel).stdout.strip():
        raise Unready("stop doc: commit the answers and Applied records before folding")
    text = p.read_text(encoding="utf-8")
    sources = metadata(k, text)
    lines, items, _ = k.parse(text)
    # Settling Open feedback is the started finish's work (curate.md), so it holds the prune, never the start (review r2)
    if not startup and feedback_words(k, lines, feedback_at(k, text)):
        raise k.Stop("stop doc: fold open feedback into its source before pruning")
    if not items or set(sources) != {it["id"] for it in items}:
        raise k.Stop("stop doc: every item must name its Stop-Source before the brief can be removed")
    br_path = k._common().tool("build-review")
    if not br_path:
        raise Unready("stop doc: build-review is required to verify owner answer provenance")
    br = k._common().load_source("stop_answer_provenance", br_path)
    if not startup:
        check_steps(k, top, rel, text)
    changes, originals, unread = {}, {}, None
    for it in items:
        try:
            pick = owner_pick(k, br, top, rel, branch, it)
        except Unready as e:   # a later item may be the owner's hold whatever this one reads as: that is said first
            unread = unread or e
            continue
        replies = [l for l in k.replies_under(it, lines) if not (k.NOPICK_RE.match(l) or k.PICKED_RE.match(l))]
        record = k.BUILD_RECORD_RE.fullmatch(replies[-1]) if replies else None
        if startup:
            continue
        if not record or record.group(1) != pick:
            raise k.Stop("stop doc: %s needs > **Applied.** Built on %s. after acting on the answer" % (it["id"], pick))
        target, original, entry = source(k, top, sources[it["id"]])
        if target == p:
            raise k.Stop("stop doc: an answer must outlive this temporary document")
        originals.setdefault(target, original if target.exists() else None)
        current = changes.get(target, original)
        # Put the durable answer beside the source item/step, keeping its own Answer box intact.
        words = next(o[1] for o in it["options"] if o[0] == pick)
        # one quoted line: an answer box keeps every line typed, and a note on its own line fell out of the quote (review r2)
        note = "> **Stop answer (%s).** %s — %s. Applied: %s.\n" % (
            dt.date.today().isoformat(), it["title"], " ".join(it["answer"].split()), words)
        if entry is None:
            current = current.rstrip() + "\n\n" + note
        else:
            anchor = sources[it["id"]].partition("#")[2]
            # Reparse after each earlier insertion: displayed ids inside examples are not anchors.
            ls, decisions, _ = k.parse(current)
            steps = k.keel_parse(ls)["steps"]
            entries, pos = (decisions, "start") if anchor.startswith("D") else (steps, "line")
            at = next(x[pos] for x in entries if x["id"] == anchor)
            mask = k.fenced(ls)
            boundaries = {x["start"] for x in decisions} | {x["line"] for x in steps}
            # a heading, a feedback marker (a lead form too) or a thematic break ends the item: the note never lands
            # inside the owner's feedback section (review r2)
            boundaries.update(i for i, l in enumerate(ls) if not mask[i] and re.match(r"^#{1,6} |^ {0,3}(?:(?:-\s*){3,}|(?:\*\s*){3,}|(?:_\s*){3,})$", l))
            boundaries.update(k.feedback_markers(ls, mask))
            end = min((i for i in boundaries if i > at), default=len(ls))
            records = [i for i in range(at + 1, end) if not mask[i]
                       and (k.BUILD_RECORD_RE.fullmatch(ls[i]) or k.STAND_RECORD_RE.fullmatch(ls[i]))]
            if records:
                end = records[-1]   # preserve a source D-item's final stand/build record
            ls[end:end] = [note.rstrip(), ""]
            current = "\n".join(ls).rstrip() + "\n"
        changes[target] = current
    if unread:
        raise unread
    sidecars = [path_in(k, top, p.with_suffix(ext).relative_to(top).as_posix()) for ext in (".review", ".save")]
    if any(q.is_dir() for q in sidecars):
        raise k.Stop("stop doc: a sidecar is a directory, not a review or Save")
    # A Save arriving during the provenance walk must not be pruned with the older answers.
    if p.read_text(encoding="utf-8") != text or read_git(k, top, "rev-parse", "HEAD").stdout.strip() != head:
        raise Unready("stop doc: question changed while folding; read the new words first")
    if any((q.read_text(encoding="utf-8") if q.exists() else None) != old for q, old in originals.items()):
        raise Unready("stop doc: source changed while folding; read the new words first")
    if check_only:
        return 0
    # Validate every item before changing a source or deleting the ask.
    for target, body in changes.items():
        target.write_text(body, encoding="utf-8")
    p.unlink()
    for q in sidecars:
        if q.exists():
            q.unlink()
    print("stop doc: folded %s; removed %s — commit the sources and deletion together" % (", ".join(sources), rel))
    return 0


def run(k, a):
    if a.stop_verb == "add":
        return add(k, a)
    if a.stop_verb == "fold":
        try:
            return fold(k, a.doc)
        except Unready as e:
            raise k.Stop(str(e))
    rc, line, why = handover(k, a.doc, getattr(a, "deadline", None))
    print(line)
    if why:
        print(why, file=k.sys.stderr)
    return rc
