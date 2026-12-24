"""A landing's steps and their `Closes` lines (queue-issues S8): which plan steps a landing implements, read from its
brief's `Steps:` lines, and the `Closes <ships repo>#N` line for each step whose issue helm's issues writer opened.
wharf's `pr ready` writes them into the body it builds; the writer never edits a PR body. Kept out of libexec/pr,
already past the code-quality gate's 3,000 lines (TODO.md [pr-split]). `common` is the core's
module, the one object pr imports, so a suite's patch of `pr.common` reaches these calls too."""
import json
import posixpath
import re
from pathlib import Path

import branches
import common


# keel's BRIEF_STEPS_RE (dispatch-queue's STEPS_LINE): a brief's `Steps: S1, S3 of <doc>` line
STEPS_LINE = re.compile(r"^Steps:\s*(?P<ids>S\d+(?:\s*,\s*S\d+)*)\s+(?:of|in)\s+[`<]?(?P<doc>[^`>\s]+)[`>]?", re.M)


def landing_steps(up):
    """The step keys (`<repo>:<doc>#S<n>`) this landing implements: those the `Steps:` lines of its briefs name whose doc
    at HEAD marks them done and UP's does not: a step an earlier landing finished is not this one's, and a person may
    have opened its issue again. Its briefs are the branch's own topic's under docs/handoff/ the PR adds or changes (another
    topic's is a next step's seed), those /finish removed (removed_briefs) and those a preparation saved or published
    (prepared_briefs), each read whatever path another one shares. The doc's word is asked because a brief may be a next
    step's never built, and nothing opens a step its landing closed by mistake, while helm's writer closes one missed here
    from its doc. The doc's path is read as dispatch-queue's brief_step_names reads it for the moves log, never as keel's
    gate places it: the key must be the one helm's issues writer made the issue under. [] for a stepless landing."""
    branch, topic = branch_topic()
    texts = []
    if topic:
        for f in branches.out(".", "diff", "--no-renames", "--name-only", "--diff-filter=AM", f"{up}...HEAD", "--",
                              ":/docs/handoff/").splitlines():
            if own_brief(f, topic):
                texts.append(blob(f"HEAD:{f}"))
    texts += [t for _, t in removed_briefs(up)] + prepared_briefs(branch)
    key = common.repo_key(str(main_checkout()))   # a worktree may stand anywhere; the writer's key names the repo
    out, done = [], {}
    for mm in (m for t in texts for m in STEPS_LINE.finditer(t)):
        doc = mm.group("doc")
        if doc.startswith("/"):
            if "/docs/" not in doc:
                continue
            doc = doc[doc.index("/docs/") + 1:]
        if doc.startswith(("~", "..")) or "/../" in doc:
            continue
        # `./docs/x.md` and the archived docs/record/x.md are docs/x.md, as the writer's step_keys spells its key
        doc = re.sub(r"^docs/record/(?=[^/]+$)", "docs/", posixpath.normpath(doc))
        if doc not in done:
            done[doc] = done_steps(doc) - done_steps(doc, up)
        for sid in (x.strip() for x in mm.group("ids").split(",")):
            k = f"{key}:{doc}#{sid}"
            if sid in done[doc] and k not in out:
                out.append(k)
    return out[:20]


def main_checkout():
    """The checkout this worktree belongs to, wherever the worktree stands."""
    return branches.common_dir(".").parent


def blob(spec):
    """The text git holds at SPEC (`<ref>:<path>`), a byte that is not UTF-8 replaced, as dispatch-queue and helm's writer
    read the same files; "" where it does not read."""
    r = branches.git(".", "show", spec, text=False)
    return r.stdout.decode("utf-8", "replace").strip() if r.returncode == 0 else ""


def done_steps(doc, ref="HEAD"):
    """The ids of the steps DOC's Action plan at REF marks done, by keel's own parser; none where the doc or keel does
    not read. A doc archived since its brief was written reads under docs/record/. A superseded step is not one: helm's
    writer closes it, as not planned."""
    text = blob(f"{ref}:{doc}") or blob(f"{ref}:" + re.sub(r"^docs/(?=[^/]+$)", "docs/record/", doc))
    tool = common.tool("keel")
    if not text or not tool:
        return set()
    steps = common.load_source("landing_steps_keel", str(tool)).keel_parse(text.split("\n"))["steps"]
    words = {x["id"]: x["status"] for x in steps}   # an id written twice reads its last line, as keel's gate and the writer do
    return {sid for sid, word in words.items() if word == "done"}


def branch_topic():
    """(branch, topic) checked out here, the topic its last part without its date; ("", "") on a detached HEAD."""
    branch = branches.out(".", "rev-parse", "--abbrev-ref", "HEAD")
    if not branch or branch == "HEAD":
        return "", ""
    return branch, re.sub(r"^\d{4}-\d{2}-\d{2}-", "", branch.rsplit("/", 1)[-1])


def own_brief(path, topic):
    """True when PATH is a brief of TOPIC itself, never of a topic that only ends in it."""
    return bool(re.fullmatch(r"docs/handoff/\d{4}-\d{2}-\d{2}-%s\.md" % re.escape(topic), path))


def prepared_briefs(branch):
    """The texts of the briefs a build's preparation saved in this git dir (wharf-runs' landingready): its receipt's
    own `intent`, and the earlier ones it carries (`carried` and `older`, as keel's landing gate reads them). With no
    receipt of BRANCH here (the build was prepared in another worktree or on another host) they are published_briefs'.
    [] where none was saved or the receipt does not read. The loose `claude/landing-brief.md` counts only with no receipt
    (a hand preparation): a preparation with no brief leaves an earlier branch's file standing."""
    gd = branches.out(".", "rev-parse", "--absolute-git-dir")
    if not gd:
        return []
    saved = Path(gd) / "claude" / "landing-brief.md"
    try:
        receipt = json.loads((Path(gd) / "claude" / "landing-ready.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return ([saved.read_text(encoding="utf-8", errors="replace")] if saved.is_file() else []) + published_briefs(branch)
    except (OSError, ValueError, RecursionError):
        return []
    if not isinstance(receipt, dict):
        return []
    if receipt.get("branch") != branch:
        return published_briefs(branch)
    out = [receipt["intent"]] if isinstance(receipt.get("intent"), str) else []
    for key in ("carried", "older"):
        for x in receipt.get(key) if isinstance(receipt.get(key), list) else []:
            if isinstance(x, list) and len(x) == 2 and all(isinstance(y, str) for y in x) and x[0].endswith(".md"):
                out.append(x[1])
    return out


def published_briefs(branch):
    """The texts of the briefs BRANCH's preparation published for other hosts, off the refs this clone already holds:
    origin's copy as last fetched and this clone's own word, both read because either may be the older. A live intent and
    one its loop's end retired both count (landingready's obligations). No network: [] on a clone that never fetched one,
    and helm's writer then closes the step from its doc. A ref that does not read adds nothing, nor does a wharf-runs that
    is missing, older or does not load: the branch's own briefs still count."""
    tool, out = common.tool("landingready.py"), []
    if not branch or not tool:
        return out
    try:
        ready = common.load_source("landing_steps_ready", str(tool))
        for spec in [f"{ns}{branch}:{name}" for ns in (ready.INTENT_SEEN, ready.INTENT_NS)
                     for name in (ready.INTENT_FILE, ready.CARRIED_FILE)]:
            out += [t for t in intent_texts(ready, blob(spec), branch) if t not in out]
    except Exception:   # noqa: BLE001  # cq: broad-except a peer that does not load or lacks a name adds no brief
        return out
    return out


def intent_texts(ready, text, branch):
    """The brief texts TEXT holds, a file of BRANCH's published intent as READY (landingready) writes one: a live one's
    receipt, or a retired one's obligations. [] where it does not read or names another branch."""
    try:
        record = json.loads(text) if text else None
        if isinstance(record, dict) and "receipt" in record:
            record = record["receipt"]
        record = ready.siderefs.filled(record, branch)   # a host-free payload names its branch by a key
        if not isinstance(record, dict) or record.get("branch") != branch:
            return []
        return [t for _, t in ready.obligations(record)]
    except (ValueError, RecursionError):
        return []


def removed_briefs(up):
    """[(path, text)] of this branch's own briefs that /finish's step 5 removed before `pr ready`: each
    `docs/handoff/*-<topic>.md` a commit of HEAD's or its `<branch>-raw` backup's not on UP deleted, the newest first, read
    from the commit before it; [] when there is none."""
    branch, topic = branch_topic()
    if not topic:
        return []
    refs = ["HEAD"] + ([f"{branch}-raw"] if branches.out(".", "rev-parse", "-q", "--verify", f"refs/heads/{branch}-raw") else [])
    sha, out = "", []
    for row in branches.out(".", "log", "--no-renames", "--diff-filter=D", "--format=@%H", "--name-only", *refs, "--not", up,
                            "--", f":/docs/handoff/*-{topic}.md").splitlines():
        if row.startswith("@"):
            sha = row[1:]
        elif sha and own_brief(row.strip(), topic):   # the glob's `*` takes a longer topic's end too
            text = blob(f"{sha}^:{row.strip()}")
            if text:
                out.append((row.strip(), text))
    return out


def may_name(ships, slug, tok):
    """True when a PR body of SLUG may name the ships repo SHIPS, and its steps may be searched for: SLUG is SHIPS itself,
    or reads private on GitHub and no confidential scope or guard holds the checkout. What does not read is a no."""
    reg, unreadable = common.read_registry()
    top = branches.out(".", "rev-parse", "--show-toplevel")   # "" where git did not answer, which no scope or guard lists
    if unreadable or not top or common.fenced_scopes(top, reg):
        return False
    if slug.lower() == ships.lower():
        return True
    st, data = common.api("GET", f"/repos/{slug}", tok=tok)
    return st == 200 and isinstance(data, dict) and data.get("private") is True


def step_closes(up, tok, slug):
    """`Closes <ships repo>#N` for each step this landing implements whose issue helm's writer opened (one search
    each, matched by the issue's own marker), so GitHub closes the step when the PR merges where it takes the keyword
    (across repos, not from a merge by automerge's bot token: the step's doc closes that one); the writer never edits a
    PR body. [] with no `helm/ships-repo`, no step, no answer, or a landing repo SLUG whose PRs may not name the ships
    repo (may_name): a landing never waits on this."""
    try:
        import urllib.parse
        ships = [x.strip() for x in (common.config_lines("helm/ships-repo") or []) if x.strip()]
        if len(ships) != 1 or not re.fullmatch(r"[\w.-]+/[\w.-]+", ships[0]):
            return []
        keys, out = landing_steps(up), []
        if not keys or not may_name(ships[0], slug, tok):
            return []
        for k in keys:
            q = f'repo:{ships[0]} is:issue label:step in:body "{k}"'
            st, data = common.api("GET", "/search/issues?per_page=10&q=" + urllib.parse.quote(q), tok=tok)
            marker = "<!-- helm-issues step %s -->" % k.replace("%", "%25").replace("@", "%40").replace(">", "%3E")   # its key_line
            if st != 200 or not isinstance(data, dict):
                break   # GitHub does not answer: the other steps' searches would each wait as long
            for it in data.get("items") or []:
                if isinstance(it, dict) and marker in str(it.get("body") or "") and isinstance(it.get("number"), int):
                    out.append(f"Closes {ships[0]}#{it['number']}")
                    break
        return out
    except Exception:   # noqa: BLE001  # cq: broad-except a landing never stops on its step's issue
        return []


def with_closes(body, up, tok, slug):
    """BODY with a `Closes` line for each step this landing implements that it lacks (whole lines: `#4` is not
    `#41`), put in before the hold lifts so the keyword is in place before automerge."""
    have = set(body.splitlines())
    closes = [c for c in step_closes(up, tok, slug) if c not in have]
    return body + "\n\n" + "\n".join(closes) if closes else body
