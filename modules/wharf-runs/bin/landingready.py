"""Prepare a build's history before its last whole review. Never readies or merges a PR.

Called by build-review prepare, and by the vendor launcher (which owns git there).
The caller supplies the final commit message; the raw backup retains checkpoints.
"""
import base64
import binascii
import contextlib
import fcntl
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

try:   # lib/siderefs.py, found as blueprintlib finds topicname: lib/ appended, never first
    import siderefs
    import third_reader
except ImportError:
    sys.path.append(str(Path(__file__).resolve().parent.parent / "lib"))
    import siderefs
    import third_reader


def _load_source(name, path):
    """The core's common.load_source, copied for a file that runs without the core: load_module() without
    load_module(), which Python 3.15 removed. The core's check holds the two bodies equal (tests/load_source.py)."""
    import importlib.machinery
    import importlib.util
    import sys
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_file_location(name, str(path), loader=loader)
    mod = sys.modules.get(name)
    fresh = mod is None
    if fresh:
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
    else:
        mod.__spec__, mod.__file__, mod.__loader__ = spec, spec.origin, loader
        if spec.cached is not None:
            mod.__cached__ = spec.cached
    try:
        loader.exec_module(mod)  # cq: path-load the loader itself
    except BaseException:  # cq: broad-except re-raised, a fresh entry dropped first
        if fresh:
            sys.modules.pop(name, None)
        raise
    return sys.modules[name]


class Refused(Exception):
    pass


class Unanswered(ValueError):
    """Origin did not answer: no word on what it holds, so a caller asks again and never reads it as none."""


class Stopped(Refused):
    """A SIGTERM during prepare (build-review's handler sets STOP): raised once, after the git call it arrived in has
    ended, so no git child is killed holding its index.lock; every best-effort catch here re-raises it, so the
    rollback and the finally run and the refusal names the stop, never a conflict (round 2's verifier, item 1)."""


class GithubLimit(Refused):
    """GitHub's hourly limit still refuses the PR-hold read (build-review's preparation_hold): RESET is the epoch its
    headers name, 0 where they name none that reads. `prepare` exits 75 on it, and a vendor build's queue entry waits
    for the reset."""

    def __init__(self, why, reset):
        super().__init__(why)
        self.reset = reset


class GithubDown(Refused):
    """GitHub answered the PR-hold read with a 5xx to the last try. `prepare` prints TRANSIENT, holdcode's structured evidence
    of that service and read, which a vendor build's park keeps for the queue's own fresh read to prove (redrive.py)."""

    def __init__(self, why, status):
        super().__init__(why)
        self.transient = {"kind": "http", "service": "github", "op": "pulls", "status": status}


STOP = []   # build-review prepare's SIGTERM handler appends the signal; git() raises Stopped once and clears it
DEFER = []  # while non-empty (stops_deferred), git() leaves a pending stop for the block's owner to take


@contextlib.contextmanager
def stops_deferred():
    """A cleanup that must run whole once begun (prepare's rollback, a failed rebase's abort): git() raises no Stopped
    inside it, so a stop marked before or during it never skips the rest; the owner raises it after (take_stop). The
    narrow round's first two S2s, overhead-s7: a stop pending from a step other than git() (a scan killed by the group's
    SIGTERM, the direct `git diff --quiet`) made the rollback's first git() raise, leaving the curated tip."""
    DEFER.append(1)
    try:
        yield
    finally:
        DEFER.pop()


def take_stop():
    """The pending stop's signal, cleared, else None."""
    if not STOP:
        return None
    signum = STOP.pop()
    del STOP[:]
    return signum


def git(wt, *args, data=None, ok=(0,), strip=True, env=None):
    # a stop marked outside a git call (during the message scan) stops the next one before it starts: checked only after,
    # the push ran and published the rewrite after the stop (the D3-A round's build review, item 1)
    if STOP and not DEFER:
        raise Stopped("preparation stopped by signal %d" % take_stop())
    try:
        r = subprocess.run(["git", "-C", str(wt), *args], input=data, capture_output=True, text=True,
                           errors="surrogateescape", timeout=120, env=env)
    except subprocess.TimeoutExpired:
        raise Refused("git %s timed out during preparation" % args[0])
    if STOP and not DEFER:
        raise Stopped("preparation stopped by signal %d" % take_stop())
    if r.returncode not in ok:
        said = (r.stderr or r.stdout).strip()[-1000:]
        raise Refused("git %s: %s" % (args[0], said.encode("utf-8", "replace").decode("utf-8")))   # in any encoding
    r.stdout.encode("utf-8")   # an answer that is no UTF-8 is a ValueError still: a brief is never read with bytes lost
    return r.stdout.strip() if strip else r.stdout


def read_receipt(path):
    """Only a missing file means absent evidence; damage must keep gates closed."""
    path = Path(path)
    try:
        receipt = json.loads(path.read_text())
    except FileNotFoundError as ex:
        if path.is_symlink():
            raise ValueError("the preparation receipt does not read") from ex
        return None
    except (OSError, ValueError) as ex:
        raise ValueError("the preparation receipt does not read") from ex
    if (not isinstance(receipt, dict) or not isinstance(receipt.get("branch"), str)
            or not receipt["branch"] or not re.fullmatch(r"[0-9a-f]{40}", str(receipt.get("tip") or ""))
            or "brief_path" not in receipt or "intent" not in receipt):
        raise ValueError("the preparation receipt does not read")
    return receipt


def write_receipt(path, receipt):
    """Publish a complete receipt with one rename, retaining the old one on failure."""
    path = Path(path)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, prefix="landing-ready.", delete=False) as f:
        pending = Path(f.name)
        try:
            json.dump(receipt, f, sort_keys=True)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            pending.unlink(missing_ok=True)
            raise
    try:
        os.replace(pending, path)
    finally:
        pending.unlink(missing_ok=True)


def saved_intent(wt, receipt, branch=None):
    """Validate saved intent against its source commit, never a source-host path.

    None means absent or another branch's evidence. Unreadable matching evidence
    raises: a restriction must not disappear because its receipt is damaged.
    """
    if branch is None:
        branch = git(wt, "branch", "--show-current")
    if not branch or not isinstance(receipt, dict) or receipt.get("branch") != branch:
        return None
    rel, text = receipt.get("brief_path"), receipt.get("intent")
    if rel is None and text is None:
        return None
    topic = re.sub(r"^\d{4}-\d{2}-\d{2}-", "", branch.rsplit("/", 1)[-1])
    pin = receipt.get("brief_tip") or receipt.get("raw")
    tip = receipt.get("tip")
    if (not isinstance(rel, str) or not re.fullmatch(r"docs/handoff/\d{4}-\d{2}-\d{2}-%s\.md" % re.escape(topic), rel)
            or not isinstance(text, str) or not re.fullmatch(r"[0-9a-f]{40}", str(pin or ""))
            or not re.fullmatch(r"[0-9a-f]{40}", str(tip or ""))):
        raise ValueError("the prepared brief evidence does not read")
    try:
        git(wt, "cat-file", "-e", tip + "^{commit}")
        git(wt, "cat-file", "-e", pin + "^{commit}")
    except Stopped:
        raise
    except Refused as ex:
        # a commit only the preparing host holds (a shared log's record read on another host): restore-brief reads it
        # as for now (RESTORE_FOR_NOW), as that host may still push the restored brief; the gates still refuse it
        raise ValueError("the prepared brief's source commit is not on this host%s" % (
            " (%s)" % ex if "timed out" in str(ex) else "")) from ex
    try:
        original = git(wt, "show", pin + ":" + rel, strip=False)
    except Stopped:
        raise
    except Refused as ex:
        # a timeout says so, which restore-brief reads as for now (RESTORE_FOR_NOW), never the evidence's refusal
        raise ValueError("the prepared brief's source commit does not read%s" % (
            " (%s)" % ex if "timed out" in str(ex) else "")) from ex
    if original != text:
        raise ValueError("the prepared brief differs from its source commit")
    carried_briefs(receipt)   # a carried record that does not read keeps the gates closed too
    return rel, text


# overhead-s7 D1-B (the owner's Save, 2026-11-17): every local source pin (refs/build-intent/<sha> here, pr's
# refs/claude-accepted/<tip>) gets a dated line in the repo's common git dir, `claude/pins` beside sync's `archived`:
# `<date> <sha> <ref> <branch>`. wharf's branches.prune_pins (sync's prune_archive runs it) drops a pin ARCHIVE_TTL_DAYS
# after its line's date once nothing live names it (a receipt, the branch, its archive), and dates an unrecorded pin
# the day it first sees it, so a line this writer failed to make costs a week, never a pin kept for good. Both sides
# take the file's lock: the prune rewrites it.
PINS_NAME = "pins"
FINISHING_TTL = 2 * 3600   # == wharf's checkpoint.FINISHING_TTL: an older `finishing` marker is abandoned


def record_pin(wt, ref, sha, branch):
    """The pin's dated line, once per (ref, branch); best effort (an unrecorded pin is adopted by the prune)."""
    try:
        folder = Path(git(wt, "rev-parse", "--path-format=absolute", "--git-common-dir")) / "claude"
        folder.mkdir(exist_ok=True)
        branch = branch if isinstance(branch, str) and branch and not re.search(r"\s", branch) else "-"
        with open(folder / PINS_NAME, "a+") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            f.seek(0)
            if any(line.split()[2:4] == [ref, branch] for line in f.read().splitlines()):
                return
            f.write("%s %s %s %s\n" % (time.strftime("%Y-%m-%d"), sha, ref, branch))
    except Stopped:
        raise
    except (Refused, OSError):
        pass


def carried_briefs(receipt):
    """[(rel, text)] of every brief whose obligations ride with RECEIPT beside its own intent: `carried`, the briefs earlier
    preparations of the branch saved (a step chained on by --next prepares a new brief, and the one before is off the
    tree by then), and the `.md` entries of `older`, the topic's older briefs this one took. keel's landing gate and
    handover read their `Steps:` lines as main read both briefs on the branch (round 2's verifier, item 8). They only
    add obligations, so they are not source-validated as the intent is; a record that does not read raises."""
    if not isinstance(receipt, dict):
        return []
    out = []
    for key in ("carried", "older"):
        record = receipt.get(key)
        if record is None:
            continue
        if not isinstance(record, list) or not all(
                isinstance(x, list) and len(x) == 2 and all(isinstance(y, str) for y in x)
                and x[0].startswith("docs/handoff/") for x in record):
            raise ValueError("the briefs a preparation carried do not read")
        out += [(n, t) for n, t in record if n.endswith(".md") and (n, t) not in out]
    return out


# keel's BRIEF_STEPS_RE, the reader of a brief's obligations (its landing gate G4 and --mark): a carried text matters for
# the (doc, step) pairs its `Steps:` lines name and nothing else
BRIEF_STEPS_RE = re.compile(r"^Steps:\s*(?P<ids>S\d+(?:\s*,\s*S\d+)*)\s+(?:of|in)\s+[`<]?(?P<doc>[^`>\s]+)[`>]?", re.M)


def brief_steps(text, wt=None):
    """{(doc, step id)} TEXT's `Steps:` lines name, each doc read against WT by keel's own `_brief_step_doc`. Without
    a keel that has it, an absolute path is read from its `docs/` on."""
    try:
        read = getattr(_keel(), "_brief_step_doc", None)
    except Exception:  # cq: broad-except a keel that does not load at all, as step_open reads it
        read = None
    out = set()
    for m in BRIEF_STEPS_RE.finditer(text or ""):
        doc = m.group("doc")
        if read:
            doc = read(doc, wt)
        elif doc.startswith("/") and "/docs/" in doc:
            doc = doc[doc.index("/docs/") + 1:]
        out |= {(doc, x.strip()) for x in m.group("ids").split(",")}
    return out


_KEEL = []


def _keel():
    if not _KEEL:
        _KEEL.append(_load_source("keel_for_landingready", str(keel_path())))
    return _KEEL[0]


def keel_path():
    """keel's bin/keel as build-review's keel() finds it: through the core's tool() (each plugin's own install path),
    else beside this module in the monorepo. Beside alone, an install of each plugin in its own folder loaded no keel,
    and step_open read every step as open, a done one included (the D5-A round's build review)."""
    try:
        import sys
        lib = str(Path(__file__).resolve().parent.parent / "lib")
        if lib not in sys.path:
            sys.path.insert(0, lib)
        import core_path  # noqa: PLC0415
        core_path.add()
        import common  # noqa: PLC0415
        k = common.tool("keel")
        if k:
            return Path(k)
    except Exception:  # cq: broad-silent no core: the monorepo's sibling
        pass
    return Path(__file__).resolve().parents[2] / "keel" / "bin" / "keel"


def step_open(wt, doc, sid):
    """Whether step SID of DOC (relative to WT) is still owed, as keel's landing gate reads it: anything but a step its
    doc marks done or superseded, a doc, a step or a keel that does not read included (fail closed)."""
    try:
        k = _keel()
        lines = k._brief_doc_lines(wt, doc) if hasattr(k, "_brief_doc_lines") else (Path(wt) / doc).read_text().split("\n")
        steps = {x["id"]: x for x in k.keel_parse(lines)["steps"]}
        return (steps.get(sid) or {}).get("status") not in ("done", "superseded")
    except Exception:  # noqa: BLE001
        return True


def owes_more(text, kept, wt=None):
    """True when TEXT, a carried brief on a path that holds KEPT, names a (doc, step) KEPT does not and (given WT) its doc
    there does not mark done or superseded: then TEXT is an obligation of its own (a next step's brief written over the
    last one's path while the last step is open), never the same brief edited, nor a met step's brief (round 1 of the
    D4-A round's build review: a same-day --next over a done step's path refused every stopped end)."""
    extra = brief_steps(text, wt) - brief_steps(kept, wt)
    return any(wt is None or step_open(wt, doc, sid) for doc, sid in extra)


def _intent_pin(wt, pin, branch):
    """Retain source objects under a locally chosen ref, never a supplied ref."""
    ref = "refs/build-intent/" + pin
    current = git(wt, "rev-parse", "--verify", "--quiet", ref, ok=(0, 1))
    if current != pin:
        git(wt, "update-ref", ref, pin, "0" * 40)
    record_pin(wt, ref, pin, branch)
    return ref


def intent_bundle(wt, receipt):
    """Carry the removed brief's source, excluding history the prepared tip holds."""
    if not saved_intent(wt, receipt):
        return None
    pin = receipt.get("brief_tip") or receipt["raw"]
    ref = _intent_pin(wt, pin, receipt.get("branch"))
    fork = git(wt, "merge-base", pin, receipt["tip"])
    with tempfile.TemporaryDirectory(prefix="intent-bundle.") as folder:
        path = Path(folder) / "intent.bundle"
        git(wt, "bundle", "create", str(path), ref, "^" + fork)
        if path.stat().st_size > 2 * 1024 * 1024:
            raise ValueError("the prepared intent bundle exceeds the hand-over size cap")
        encoded = base64.b64encode(path.read_bytes()).decode("ascii")
        # import_intent caps the encoded length (BUNDLE_CAP), on every side: a raw bundle under the cap may still grow
        # past it once encoded, and vendorhandover's collect would hand over what no adopting host imports (the landing
        # review's S3)
        if len(encoded) > BUNDLE_CAP:
            raise ValueError("the prepared intent bundle exceeds the hand-over size cap once encoded")
        return {"source": pin, "bundle": encoded}


# overhead-s7 D2-C (the skipper's pick, 2026-11-15): a preparation's saved intent rides to every host on a per-branch
# ref on origin, so a re-dispatch put on another host (helm's limit road from another Mac's tick, a plain dispatch typed
# there) restores the brief at its fire as the receipt's own host does. One commit, no parent, whose tree holds
# INTENT_FILE: the receipt's PUBLISHED_KEYS and intent_bundle's source objects (the vendor hand-over's own payload and
# checks). Each preparation replaces it (forced: the newest preparation is the intent); the loop's `end` replaces it
# with a tree of its obligations and, where a landing may follow, its evidence (retire_intent, landing_evidence,
# CARRIED_FILE), so the brief restores from it only until then and another host's next preparation still carries what
# it owes (fetch_carried); sync's archive of the branch deletes it (wharf's branches.drop_intent). wharf's pre-push template allows refs/build-intent/claude/** for that.
# Local source pins stay refs/build-intent/<sha> (_intent_pin): a 40-hex name never collides with a claude/* one;
# each is dated in `claude/pins` and pruned after the archive's TTL (record_pin, D1-B).
# Its commits name no login, host or branch (node-identity-redo S11): INTENT_IDENTITY, a fixed subject, and the payload's
# branch through _named. The briefs in it stay as written, live and retired: another host adopts and carries them whole.
INTENT_NS = "refs/build-intent/"
INTENT_IDENTITY = ("regatta build intent", "build-intent" + "@regatta.invalid")   # split: the publish gate reads addresses
INTENT_SEEN = "refs/build-intent-origin/"   # origin's copy as last fetched: never under refs/remotes/, which a remote
# prune drops; `dispatch --ship` prunes this namespace itself, dropping only a ref origin deleted (shipqueue.plan)
INTENT_FILE = "intent.json"
CARRIED_FILE = "carried.json"   # a retired intent's tree: the ended preparation's obligations, for another host's next one
PUBLISHED_KEYS = ("branch", "tip", "raw", "brief_tip", "brief_path", "intent", "older", "older_tip", "base", "base_tip",
                  "carried")
OPTIONAL_KEYS = ("carried",)   # a payload published before the key (round 2's fix) still reads
BUNDLE_CAP = 2 * 1024 * 1024   # the encoded bundle's length, as import_intent reads it on every side


def net_env():
    """Built per call: a caller (a suite) may change the environment after import."""
    return dict(os.environ, GIT_TERMINAL_PROMPT="0")


def intent_ref(branch):
    """The branch's published-intent ref, or None off claude/* (the only namespace an agent may push)."""
    return INTENT_NS + branch if isinstance(branch, str) and branch.startswith("claude/") else None


def _net(wt, *args):
    """A git call that reaches origin: never a prompt, bounded. (returncode, its whole stderr): a refusing pre-push's
    words come before git's own last line ("failed to push some refs")."""
    try:
        r = subprocess.run(["git", "-C", str(wt), *args], capture_output=True, text=True, errors="replace", timeout=120,
                           env=net_env())
    except subprocess.TimeoutExpired:
        return 124, "git %s timed out" % args[0]
    return r.returncode, (r.stderr or r.stdout).strip()


def _origin_tip(wt, branch):
    """The commit origin's refs/heads/BRANCH holds, or None (none, or origin not answering): bounded, never a prompt."""
    try:
        r = subprocess.run(["git", "-C", str(wt), "ls-remote", "origin", "refs/heads/" + branch], capture_output=True,
                           text=True, errors="replace", timeout=120, env=net_env())
    except (subprocess.TimeoutExpired, OSError):
        return None
    words = r.stdout.split() if r.returncode == 0 else []
    return words[0] if words else None


def _last(text):
    lines = text.strip().splitlines()
    return lines[-1] if lines else ""


def _has_origin(wt):
    return git(wt, "remote", "get-url", "origin", ok=(0, 2, 128)) != ""


def _intent_commit(wt, tree, subject):
    """A parentless commit of TREE by INTENT_IDENTITY: through the environment, which outranks a caller's GIT_* names, and
    unsigned (a signature names its signer)."""
    name, email = INTENT_IDENTITY
    return git(wt, "commit-tree", "--no-gpg-sign", tree, data=subject + "\n", env=dict(
        os.environ, GIT_AUTHOR_NAME=name, GIT_AUTHOR_EMAIL=email, GIT_COMMITTER_NAME=name, GIT_COMMITTER_EMAIL=email))


def publish_intent(wt, receipt):
    """Push RECEIPT's saved intent to origin's per-branch ref. The commit origin now holds, or None when there is no
    intent to carry; raises Refused (git, the push) or ValueError (evidence, the bundle's size cap)."""
    ref = intent_ref(receipt.get("branch"))
    if not ref or not _has_origin(wt):
        return None
    bundle = intent_bundle(wt, receipt)
    if not bundle:
        return None
    if len(bundle["bundle"]) > BUNDLE_CAP:   # what every adopting host's import_intent refuses: keep the pin instead
        raise ValueError("the prepared intent bundle exceeds the hand-over size cap once encoded")
    payload = {"receipt": _named({k: receipt.get(k) for k in PUBLISHED_KEYS}, receipt["branch"]), "bundle": bundle}
    blob = git(wt, "hash-object", "-w", "--stdin", data=json.dumps(payload, sort_keys=True) + "\n")
    tree = git(wt, "mktree", data="100644 blob %s\t%s\n" % (blob, INTENT_FILE))
    commit = _intent_commit(wt, tree, "Build-intent: prepared")
    # this clone's word for what origin holds, written before the push: a push that landed but read as failed (a
    # timeout after the server applied it) is still retired by the loop's end and deleted by archive, whose leases
    # simply fail where it never landed
    git(wt, "update-ref", ref, commit)
    rc, err = _net(wt, "push", "--quiet", "origin", "+%s:%s" % (commit, ref))
    if rc:
        # origin answering that it holds something else: put this clone's word on what origin has (fetched), or drop
        # it where origin holds none, so a later retire's or archive's lease names origin's commit, never one it never
        # took (the D3-A round's build review, item 10, and round 2: `before` was restored whatever origin held, and
        # _net's stderr hid the sha). Origin not answering keeps the new word: the push may have landed
        try:
            there = _fetch_intent_ref(wt, receipt["branch"])
        except ValueError:
            there = commit
        if there != commit:
            if there:
                git(wt, "update-ref", ref, there, commit)
            else:
                git(wt, "update-ref", "-d", ref, commit)
        hint = ("; this clone's pre-push predates the intent ref: the owner's `repos --hooks` installs the new one"
                if "an agent may push only its own branches" in err else "")
        # git's line holds the origin's whole path: cap it, never the message, whose head and hint a person reads
        raise Refused("the prepared intent was not published to origin (%s%s)" % (_last(err)[-160:], hint))
    return commit


def _origin_intent(wt, branch, seconds=120):
    """The id origin's per-branch intent ref holds now, or None for none: one call to origin, bounded by SECONDS.
    Unanswered when origin does not answer."""
    ref = intent_ref(branch)
    if not ref:
        return None
    try:
        if not git(wt, "remote", "get-url", "origin", ok=(0, 2)):   # 2 is no such remote; any other failure says nothing
            return None
    except Stopped:
        raise
    except Refused as ex:
        raise Unanswered("this clone did not say whether it has an origin (%s)" % ex) from ex
    try:
        r = subprocess.run(["git", "-C", str(wt), "ls-remote", "origin", ref], capture_output=True, text=True,
                           errors="replace", timeout=seconds, env=net_env())
    except subprocess.TimeoutExpired:
        raise Unanswered("origin did not say whether it holds a published intent (timed out)")
    if r.returncode:
        raise Unanswered("origin did not say whether it holds a published intent (%s)" % (
            (r.stderr.strip().splitlines() or [""])[-1]))
    return r.stdout.split()[0] if r.stdout.split() else None


def _fetch_intent_ref(wt, branch):
    """The commit origin's per-branch intent ref holds, fetched to INTENT_SEEN, or None for none; Unanswered when
    origin does not answer, ValueError when the ref holds no commit."""
    if not _origin_intent(wt, branch):
        return None
    ref, seen = intent_ref(branch), INTENT_SEEN + branch
    rc, err = _net(wt, "fetch", "--quiet", "--no-tags", "origin", "+%s:%s" % (ref, seen))
    if rc:
        raise Unanswered("origin's published intent could not be fetched (%s)" % _last(err))
    commit, kind = _object(wt, seen + "^{commit}")
    if kind != "commit":
        raise ValueError("origin's published intent holds no commit")
    return commit


def _object(wt, name):
    """(id, type) of the object NAME (no whitespace in it) names here, the type `missing` for none. Refused where git
    cannot say, which `cat-file -t` and `rev-parse` exit alike for."""
    sha, kind = git(wt, "cat-file", "--batch-check=%(objectname) %(objecttype)", data=name + "\n").split()
    return sha, kind


def fetch_intent(wt, branch):
    """(commit, payload) origin's per-branch ref holds, (None, None) for none or a retired one; ValueError when origin
    does not answer or the ref does not read (a restriction never disappears because its carrier is damaged)."""
    commit = _fetch_intent_ref(wt, branch)
    if not commit:
        return None, None
    payload = _intent_payload(wt, commit, branch)
    return (commit, payload) if payload else (None, None)


def peek_intent(wt, branch):
    """The receipt of the intent origin's per-branch ref holds now, None for none or a retired one, with no ref of this
    clone moved and nothing imported (build-review's restoration_source). Raises as fetch_intent does."""
    commit = _origin_intent(wt, branch)
    if not commit:
        return None
    if _object(wt, commit)[1] == "missing":
        rc, err = _net(wt, "fetch", "--quiet", "--refmap=", "--no-tags", "--no-write-fetch-head", "origin", intent_ref(branch))
        if rc:
            raise Unanswered("origin's published intent could not be fetched (%s)" % _last(err))
    if _object(wt, commit)[1] != "commit":
        raise ValueError("origin's published intent holds no commit, or moved as it was read")
    payload = _intent_payload(wt, commit, branch)
    if payload and payload["receipt"].get("branch") != branch:
        raise ValueError("origin's published intent is not this branch's")
    return payload["receipt"] if payload else None


def _intent_payload(wt, commit, branch):
    """The payload of the intent COMMIT (fetched already, off BRANCH's ref), None for a retired one; ValueError when it
    does not read. A receipt that names its branch by `branch_key` is read with `branch` filled in (siderefs.filled).
    fetch_carried parses the commit it fetched rather than fetching again: a retire between two fetches refused a
    consistent origin (the D3-A round's build review, round 2)."""
    names = git(wt, "ls-tree", "--name-only", commit).splitlines()
    if not names or names == [CARRIED_FILE]:
        return None   # retired: the loop ended on that preparation (its obligations kept, fetch_carried)
    if names != [INTENT_FILE]:
        raise ValueError("origin's published intent does not read")
    try:
        payload = json.loads(git(wt, "show", "%s:%s" % (commit, INTENT_FILE), strip=False))
    except (ValueError, RecursionError) as ex:
        raise ValueError("origin's published intent does not read") from ex
    if isinstance(payload, dict) and isinstance(payload.get("receipt"), dict):
        payload["receipt"] = siderefs.filled(payload["receipt"], branch)
        if payload["receipt"] is None:
            raise ValueError("origin's published intent is not this branch's")
    if (not isinstance(payload, dict) or set(payload) != {"receipt", "bundle"}
            or not isinstance(payload["receipt"], dict)
            or not set(PUBLISHED_KEYS) - set(OPTIONAL_KEYS) <= set(payload["receipt"]) <= set(PUBLISHED_KEYS)):
        raise ValueError("origin's published intent does not read")
    return payload


def obligations(receipt):
    """[(rel, text)] of every brief whose obligations RECEIPT holds: its own intent, then carried_briefs'."""
    out = []
    if isinstance(receipt, dict) and isinstance(receipt.get("brief_path"), str) and isinstance(receipt.get("intent"), str):
        out.append((receipt["brief_path"], receipt["intent"]))
    return out + [x for x in carried_briefs(receipt) if x not in out]


def fetch_carried(wt, branch):
    """[(rel, text)] of the obligations the branch's last preparation left on origin: a retired intent's CARRIED_FILE (its
    loop ended), or a live intent's own (obligations). A preparation on a host with no receipt of the branch takes them
    as `carried`, so a chained step prepared on another host keeps the earlier step's brief, which the earlier preparation
    took off the branch (round 1's build review, item 7). [] for none; ValueError when origin does not answer or the ref
    does not read."""
    commit = _fetch_intent_ref(wt, branch)
    if not commit:
        return []
    names = git(wt, "ls-tree", "--name-only", commit).splitlines()
    if not names:
        return []
    if names == [CARRIED_FILE]:
        try:
            data = json.loads(git(wt, "show", "%s:%s" % (commit, CARRIED_FILE), strip=False))
        except (ValueError, RecursionError) as ex:
            raise ValueError("origin's ended preparation does not read") from ex
        data = siderefs.filled(data, branch)
        if not isinstance(data, dict) or data.get("branch") != branch:
            raise ValueError("origin's ended preparation does not read")
        return carried_briefs({"carried": data.get("carried")})
    payload = _intent_payload(wt, commit, branch)
    if not payload or payload["receipt"].get("branch") != branch:
        raise ValueError("origin's published intent is not this branch's")
    return obligations(payload["receipt"])


def _brief_on(wt, ref, branch):
    topic = re.sub(r"^\d{4}-\d{2}-\d{2}-", "", branch.rsplit("/", 1)[-1])
    names = git(wt, "ls-tree", "-r", "--name-only", ref, "--", "docs/handoff/").splitlines()
    return any(re.fullmatch(r"docs/handoff/\d{4}-\d{2}-\d{2}-%s\.md" % re.escape(topic), n) for n in names)


def _on_history(wt, tip):
    """Whether TIP is a commit in HEAD's history here (a missing object is not)."""
    return bool(re.fullmatch(r"[0-9a-f]{40}", str(tip or ""))) and subprocess.run(
        ["git", "-C", str(wt), "merge-base", "--is-ancestor", tip, "HEAD"], capture_output=True, timeout=120).returncode == 0


def intent_at(wt, branch, receipt, tip="HEAD"):
    """The prepared (rel, text) a planned-pair reader takes from RECEIPT at TIP (autofinish's and build-review's alike,
    work-sizing S4), or None: a matching brief on TIP's tree is the newer evidence (a seeded, restored or fix-round
    brief), and a receipt whose prepared tip is not in TIP's history is an older loop's. Never the gates' evidence
    (prepared_evidence keeps its own reading). Raises as saved_intent does."""
    if not branch or not isinstance(receipt, dict) or receipt.get("branch") != branch or _brief_on(wt, tip, branch):
        return None
    rtip = str(receipt.get("tip") or "")
    if not re.fullmatch(r"[0-9a-f]{40}", rtip) or subprocess.run(
            ["git", "-C", str(wt), "merge-base", "--is-ancestor", rtip, tip],
            capture_output=True, stdin=subprocess.DEVNULL, timeout=120).returncode != 0:
        return None
    return saved_intent(wt, receipt, branch=branch)


def adopt_intent(wt, replace_stale=False, pending_tip=None, recovery=None):
    """Another host's preparation, published on origin, as this worktree's receipt, so restore-brief restores its brief
    here (D2-C). The adopted receipt, or None when there is nothing to adopt: a brief on HEAD, this host's own receipt of
    the branch (it is the evidence), no published intent, or one for another history of the branch (its prepared tip not
    in HEAD: an older loop's, rebased since). ValueError when the published intent or this host's receipt does not read,
    or its objects do not verify: nothing is written then."""
    wt = Path(wt).resolve()
    branch = git(wt, "branch", "--show-current")
    # A checked step can leave a follow-up brief on HEAD. Only its exact prepared commit can
    # recover the previous step's receipt in that case, and the follow-up stays on the branch.
    if not intent_ref(branch) or (not pending_tip and _brief_on(wt, "HEAD", branch)):
        return None
    gd = Path(git(wt, "rev-parse", "--absolute-git-dir")) / "claude"
    local = read_receipt(gd / "landing-ready.json")
    if (pending_tip and isinstance(local, dict) and local.get("branch") == branch
            and local.get("tip") == pending_tip == git(wt, "rev-parse", "HEAD")):
        return local   # this host prepared that commit: its receipt names the raw backup, which a carried copy cannot
    if not pending_tip and isinstance(local, dict) and local.get("branch") == branch and not (replace_stale and not _on_history(wt, local["tip"])):
        return None   # REPLACE_STALE: a receipt of an older history of the branch (an earlier loop's) gives way
    if pending_tip and recovery:
        # The branch push succeeded but origin refused the separate intent ref. Import the queue's
        # bounded bundle with the same source checks, without claiming origin has the ref.
        commit, payload = None, recovery
        if (not isinstance(payload, dict) or not isinstance(payload.get("receipt"), dict)
                or set(payload["receipt"]) != set(PUBLISHED_KEYS) or not payload.get("bundle")):
            raise ValueError("invalid pending preparation")
    else:
        commit, payload = fetch_intent(wt, branch)
    if not payload:
        return None
    published = payload["receipt"]
    if pending_tip and not (pending_tip == published.get("tip") == git(wt, "rev-parse", "HEAD")):
        return None
    if published.get("branch") != branch or not re.fullmatch(r"[0-9a-f]{40}", str(published.get("tip") or "")):
        raise ValueError("origin's published intent is not this branch's")
    if git(wt, "cat-file", "-t", published["tip"], ok=(0, 1, 128)) != "commit" or not _on_history(wt, published["tip"]):
        return None
    rel, text = import_intent(wt, published, payload["bundle"])
    gd.mkdir(parents=True, exist_ok=True)
    (gd / "landing-brief.md").write_text(text)
    receipt = dict(published, phase="published", backup=None, remote_before="",
                   brief=str(gd / "landing-brief.md"), intent_ref=commit, adopted=True)
    write_receipt(gd / "landing-ready.json", receipt)
    if commit:
        git(wt, "update-ref", intent_ref(branch), commit)
    return receipt


def retire_intent(wt, branch, receipt=None, landing=None):
    """The loop ended: replace origin's published intent with a tree holding only RECEIPT's obligations (CARRIED_FILE;
    empty when it holds none), under a lease on the commit this clone published or adopted (on the ref's absence where it
    published none), so the brief no longer restores at a later fire while another host's next preparation still carries
    what it owes (fetch_carried). LANDING (landing_evidence's) rides beside them under a key none of those readers takes.
    None done (or nothing to retire), else the reason it was not, for stderr: best effort, the end stands. This clone's
    ref moves only once origin took the push."""
    ref = intent_ref(branch)
    if not ref or not _has_origin(wt):
        return None
    owed = obligations(receipt) if isinstance(receipt, dict) and receipt.get("branch") == branch else []
    old = git(wt, "rev-parse", "--verify", "--quiet", ref, ok=(0, 1))
    if not owed and old and git(wt, "ls-tree", "--name-only", old).splitlines() == [INTENT_FILE]:
        # an end with no receipt here (a fresh worktree whose preparation was refused) beside a live intent: the
        # tombstone keeps what that intent owes, or the earlier steps' obligations were lost for every later host's
        # fetch_carried (the D3-A round's build review, item 2); a payload that does not read is left as it is
        try:
            payload = json.loads(git(wt, "show", "%s:%s" % (old, INTENT_FILE), strip=False))
            live = siderefs.filled(payload["receipt"], branch) or {}
            owed = obligations(live) if live.get("branch") == branch else None
            carried_briefs(live)
        except (Refused, ValueError, KeyError, TypeError, AttributeError):
            owed = None
        if not owed:
            return None
    if owed:
        data = _named({"carried": [list(x) for x in owed]}, branch)
        if landing:
            data["landing"] = landing
        blob = git(wt, "hash-object", "-w", "--stdin", data=json.dumps(data, sort_keys=True) + "\n")
        tree = git(wt, "mktree", data="100644 blob %s\t%s\n" % (blob, CARRIED_FILE))
    else:
        tree = git(wt, "mktree", data="")
    if not old and not owed:
        return None
    if old and (git(wt, "rev-parse", old + "^{tree}") == tree
                or (not owed and git(wt, "ls-tree", "--name-only", old).splitlines() != [INTENT_FILE])):
        return None   # retired already, or an end with nothing to carry beside one: what it carries stays
    tomb = _intent_commit(wt, tree, "Build-intent: ended")
    rc, err = _net(wt, "push", "--quiet", "--force-with-lease=%s:%s" % (ref, old or ""), "origin", "%s:%s" % (tomb, ref))
    if rc:
        return "the published intent was not retired on origin (%s): it rides there until sync archives the branch" % _last(err)
    git(wt, "update-ref", ref, tomb, old or "0" * 40)
    return None


def retire_and_pin(wt, branch, receipt=None):
    """retire_intent for a loop's end, then pin_here. What was not done, for stderr, or None; the end stands either way."""
    try:
        why = retire_intent(wt, branch, receipt=receipt)
    except Stopped:
        raise
    except (Refused, OSError, ValueError, subprocess.TimeoutExpired) as ex:
        why = "the published intent was not retired on origin (%s)" % ex
    return pin_here(wt, branch, receipt) if why is None else why


def pin_here(wt, branch, receipt=None):
    """Once origin's intent is retired, `intent_ref` off RECEIPT and off this host's landing-ready.json: a receipt that
    still named it let the queue send the next step to a host that found no brief there (dispatch-queue's prepared_here),
    for good where the end recorded no ended loop to say it. Why it stayed on the file, for stderr, or None."""
    try:
        if receipt and receipt.get("branch") == branch:
            receipt.pop("intent_ref", None)
        path = Path(git(wt, "rev-parse", "--absolute-git-dir")) / "claude" / "landing-ready.json"
        saved = read_receipt(path)
        if saved and saved["branch"] == branch and saved.pop("intent_ref", None):
            write_receipt(path, saved)
        return None
    except Stopped:
        raise
    except (Refused, OSError, ValueError, subprocess.TimeoutExpired) as ex:
        return "the published intent is retired on origin, but this host's receipt still names it (%s)" % ex


def same_preparation(one, other):
    """Whether two receipts are of one preparation: `intent_ref`, which pin_here takes off, says where its intent stood on
    origin and nothing of the tip."""
    def bare(d):
        return {k: v for k, v in d.items() if k != "intent_ref"} if isinstance(d, dict) else d
    return bare(one) == bare(other)


def import_intent(wt, receipt, bundle):
    """Verify a bounded bundle, import objects only, then validate its saved text."""
    branch = git(wt, "branch", "--show-current")
    receipt = siderefs.filled(receipt, branch)
    if not isinstance(receipt, dict) or receipt.get("branch") != branch:
        raise ValueError("the prepared intent does not match this branch")
    pin = receipt.get("brief_tip") or receipt.get("raw")
    if (not re.fullmatch(r"[0-9a-f]{40}", str(pin or ""))
            or not isinstance(bundle, dict) or set(bundle) != {"source", "bundle"}
            or bundle["source"] != pin or not isinstance(bundle["bundle"], str)
            or len(bundle["bundle"]) > BUNDLE_CAP):
        raise ValueError("the prepared intent bundle does not match its source")
    try:
        raw = base64.b64decode(bundle["bundle"], validate=True)
    except (ValueError, binascii.Error) as ex:
        raise ValueError("the prepared intent bundle does not decode") from ex
    try:
        with tempfile.TemporaryDirectory(prefix="intent-import.") as folder:
            path = Path(folder) / "intent.bundle"
            path.write_bytes(raw)
            expected = pin + " refs/build-intent/" + pin
            if git(wt, "bundle", "list-heads", str(path)) != expected:
                raise ValueError("the prepared intent bundle advertises another source")
            git(wt, "bundle", "verify", str(path))
            git(wt, "bundle", "unbundle", str(path))
        intent = saved_intent(wt, receipt)
        if not intent:
            raise ValueError("the prepared intent bundle has no saved brief")
        _intent_pin(wt, pin, branch)
        return intent
    except Stopped:
        raise
    except Refused as ex:
        raise ValueError("the prepared intent bundle does not verify: %s" % ex) from ex


# finish-evidence-redo S1: what another host needs to land a prepared build as its build host would. The loop's end
# writes it into the retired intent's CARRIED_FILE under `landing`: the receipt and intent_bundle's source objects, the
# raw backup and the last reviewed commit where the prepared tip and the brief's source lack them (`more`), and the ended
# loop's record cut to the keys below: what `covers` reads, which loop it is and how it ended. Never a host's path, a
# finding's text or a note. fetch_landing (S2) reads it back on the claiming host, verified whole, and install_landing
# (S3) writes it there, both files marked with its commit (LANDING_MARK); aside_landing takes such a copy away again once
# origin holds another, and proved_landing says whether a put may name the commit (S4).
LANDING_KEYS = ("receipt", "bundle", "more", "record")
RECORD_KEYS = ("branch", "project", "session", "phase", "agent", "review", "started", "ended", "outcome", "reached_by",
               "tip")
EMIT_ROUND_KEYS = ("round", "tip", "at", "reviewed", "reviewers", "open_s1", "found", "fixed", "left", "check")
ROUND_KEYS = ("round", "tip", "at", "reviewed", "reviewers", "readers", "third_reader", "narrow",
              "open_s1", "found", "fixed", "left", "check")
_THIRD_ROLE_RE = re.compile(r"^third[-_]reader(?:$|[^a-z0-9])", re.I)


def _norm_reader_role(role: str) -> str:
    r = role.strip().lower()
    if r in ("code_review", "code-reviewer"):
        return "code-review"
    if _THIRD_ROLE_RE.match(r):
        return "third-reader"
    return r


def _needs_reader_keys(record: object) -> bool:
    """Whether RECORD must emit readers/third_reader/narrow to preserve R2 cross-host refusals."""
    if not isinstance(record, dict) or record.get("phase", "build") != "build":
        return False
    if record.get("agent") in ("codex", "antigravity") or record.get("outcome") != "clean":
        return False
    rounds = record.get("rounds") or []
    if not isinstance(rounds, list):
        return False
    cov = record.get("coverage")
    if isinstance(cov, dict) and cov.get("covered") is False \
            and re.search(r"third-reader|plan names two readers|plan keeps ", str(cov.get("why") or "")):
        return True
    # covers asks the reader guard before its audit draw, so a loop the audit alone refused has passed that guard; one
    # refused earlier (oversight, principal) has not, and a claimer with another setting must be able to ask it
    locally_covered = isinstance(cov, dict) and (
        cov.get("covered") is True or str(cov.get("why") or "").startswith("the audit share")) \
        and not cov.get("kept_reader")   # one reader by this host's wharf/review-readers: another host asks its own
    last_whole = max((i for i, r in enumerate(rounds) if isinstance(r, dict) and not r.get("narrow")), default=-1)
    for idx, r in enumerate(rounds):
        if not isinstance(r, dict):
            continue
        tr = r.get("third_reader")
        if isinstance(tr, dict) and tr.get("ran") is True:
            return True
        revs = [x for x in (r.get("reviewers") or ()) if isinstance(x, str) and x.strip()]
        if third_reader.split_labels(revs)[1]:
            return True
        rds = [rd for rd in (r.get("readers") or ())
               if isinstance(rd, dict) and isinstance(rd.get("role"), str) and rd["role"].strip()]
        if not rds:
            continue
        claude_roles = set()
        for rd in rds:
            role = _norm_reader_role(rd["role"])
            cli = rd.get("cli")
            if role == "third-reader" or cli not in (None, "claude"):
                return True
            if role in ("reviewer", "code-review"):
                claude_roles.add(role)
        if idx == last_whole and not locally_covered:
            if claude_roles != {"reviewer", "code-review"}:
                return True
            if revs and (not any(re.search(r"code[-_]review", x, re.I) for x in revs)
                         or not any(re.search(r"(?<![a-z0-9-])reviewer", x, re.I) for x in revs)):
                return True
    return False


def _named(record, branch):
    """RECORD, a side ref's payload, naming BRANCH as this host's switch says: by `branch_key`, or by `branch`."""
    rest = {k: v for k, v in record.items() if k != "branch"}
    return dict(rest, **({"branch_key": siderefs.branch_key(branch)} if siderefs.neutral() else {"branch": branch}))


def _within(wt, commit, tip):
    """Whether COMMIT is TIP or in its history here."""
    return subprocess.run(["git", "-C", str(wt), "merge-base", "--is-ancestor", commit, tip], capture_output=True,
                          stdin=subprocess.DEVNULL, timeout=120).returncode == 0


def _same_loop(loop: dict, published: dict) -> bool:
    """Whether PUBLISHED, origin's record, is LOOP's. One published before the reader keys were (third-reader-redo S1)
    carries none of them, and is compared without them."""
    keys = set(ROUND_KEYS) - set(EMIT_ROUND_KEYS)
    if any(keys & set(r) for r in published.get("rounds") or ()):
        return loop == published
    return dict(loop, rounds=[{k: v for k, v in r.items() if k not in keys} for r in loop.get("rounds") or ()]) == published


def _landing_round(r: dict, *, include_readers: bool = False) -> dict:
    out = {k: r[k] for k in EMIT_ROUND_KEYS if r.get(k) is not None}
    if not include_readers:
        return out
    if isinstance(r.get("readers"), list):
        rds = []
        for rd in r["readers"]:
            if isinstance(rd, dict) and isinstance(rd.get("role"), str):
                item = {"role": rd["role"]}
                cli = rd.get("cli")
                if isinstance(cli, str):
                    item["cli"] = cli
                elif cli is not None:
                    item["cli"] = ""
                rds.append(item)
        out["readers"] = rds
    if isinstance(r.get("third_reader"), dict):
        out["third_reader"] = {"ran": r["third_reader"].get("ran") is True}
    if r.get("narrow"):
        out["narrow"] = {"narrow": True}
    return out


def landing_record(record, *, include_readers: object = None):
    """An ended loop's RECORD as it travels: selective reader keys when needed for R2, else EMIT_ROUND_KEYS."""
    emit_readers = _needs_reader_keys(record) if include_readers is None else bool(include_readers)
    out = {k: record[k] for k in RECORD_KEYS if record.get(k) is not None}
    out["rounds"] = [_landing_round(r, include_readers=emit_readers) for r in record.get("rounds") or []]
    return out


def _more_sources(receipt, record):
    """The commits a landing reads beside the brief's source: the raw backup, then the last round's reviewed head."""
    pin = receipt.get("brief_tip") or receipt.get("raw")
    seen = (record["rounds"] or [{}])[-1].get("reviewed")
    return [x for x in dict.fromkeys((receipt.get("raw"), seen))
            if x != pin and re.fullmatch(r"[0-9a-f]{40}", str(x or ""))]


def _more_bundle(wt, receipt, record):
    """{"sources", "bundle"} of _more_sources' commits that the prepared tip and the brief's source do not hold, or None
    for none. Past the cap the reviewed head stays behind: the claimer's `covers` then says it is not in its checkout, and
    the landing is reviewed. A raw backup past it is a ValueError, no evidence at all: pr's strays gate refuses a
    preparation without its backup, so the claimer would stop where the build host lands."""
    pin = receipt.get("brief_tip") or receipt["raw"]
    want = [x for x in _more_sources(receipt, record)
            if git(wt, "cat-file", "-t", x, ok=(0, 1, 128)) == "commit"
            and not _within(wt, x, receipt["tip"]) and not _within(wt, x, pin)]
    while want:
        refs = [_intent_pin(wt, x, receipt.get("branch")) for x in want]
        with tempfile.TemporaryDirectory(prefix="landing-bundle.") as folder:
            path = Path(folder) / "more.bundle"
            git(wt, "bundle", "create", str(path), *refs, "^" + receipt["tip"], "^" + pin)
            if path.stat().st_size <= BUNDLE_CAP:
                encoded = base64.b64encode(path.read_bytes()).decode("ascii")
                if len(encoded) <= BUNDLE_CAP:
                    return {"sources": want, "bundle": encoded}
        if want[-1] == receipt.get("raw"):
            raise ValueError("the raw backup's bundle exceeds the hand-over size cap")
        want = want[:-1]
    return None


def landing_evidence(wt, receipt, record):
    """The `landing` value for RECEIPT and the ended loop's RECORD (landing_record's), or None where the preparation saved
    no brief. Raises as intent_bundle does, and for a preparation that never published (refused midway): its claimer would
    write it as a published one, and pass a gate this host refuses. A raw backup this clone lacks is refused too."""
    if receipt.get("phase") != "published":
        raise ValueError("the preparation never published")
    bundle = intent_bundle(wt, receipt)
    if not bundle:
        return None
    if git(wt, "cat-file", "-t", str(receipt.get("raw")), ok=(0, 1, 128)) != "commit":
        raise ValueError("the raw backup is not in this clone")
    branch = receipt["branch"]
    return {"receipt": _named({k: receipt.get(k) for k in PUBLISHED_KEYS}, branch), "bundle": bundle,
            "more": _more_bundle(wt, receipt, record), "record": _named(record, branch)}


def _landing_at(wt, commit, branch):
    """The landing evidence the intent COMMIT holds (fetched already, off BRANCH's ref), not yet verified past the branch
    it names, or None for none: a live intent's own payload (its loop never ended, so `record` is None), else the ended
    one's `landing`. A part naming its branch by `branch_key` is read with `branch` filled in. ValueError when it does
    not read."""
    names = git(wt, "ls-tree", "--name-only", commit).splitlines()
    if not names:
        return None
    live = names != [CARRIED_FILE]
    if live:
        got = dict(_intent_payload(wt, commit, branch), more=None, record=None)
    else:
        try:
            data = siderefs.filled(json.loads(git(wt, "show", "%s:%s" % (commit, CARRIED_FILE), strip=False)), branch)
        except (ValueError, RecursionError) as ex:
            raise ValueError("origin's ended preparation does not read") from ex
        if not isinstance(data, dict) or data.get("branch") != branch:
            raise ValueError("origin's ended preparation does not read")
        got = data.get("landing")
        if got is None:
            return None
        if not isinstance(got, dict) or set(got) != set(LANDING_KEYS):
            raise ValueError("origin's landing evidence does not read")
        got = dict(got, receipt=siderefs.filled(got["receipt"], branch), record=siderefs.filled(got["record"], branch))
    for part in (got["receipt"],) if live else (got["receipt"], got["record"]):
        if not isinstance(part, dict) or part.get("branch") != branch:
            raise ValueError("origin's landing evidence is not this branch's")
    return got


def _is_sha(x):
    return isinstance(x, str) and bool(re.fullmatch(r"[0-9a-f]{40}", x))


def _receipt_reads(receipt):
    """Whether a travelled receipt has the keys and types its readers take; saved_intent judges the brief's own."""
    return (set(PUBLISHED_KEYS) - set(OPTIONAL_KEYS) <= set(receipt) <= set(PUBLISHED_KEYS)
            and _is_sha(receipt["tip"]) and _is_sha(receipt["raw"]) and isinstance(receipt["base"], (str, type(None)))
            and all(receipt[k] is None or _is_sha(receipt[k]) for k in ("brief_tip", "older_tip", "base_tip")))


def _record_reads(record, project):
    """Whether a travelled loop record has the shape `covers` reads: landing_record's keys, for an ended build of PROJECT."""
    def typed(d, kinds, *keys):
        return all(k not in d or type(d[k]) in kinds for k in keys)
    def number(x):
        return type(x) in (int, float) and 0 <= x < float("inf")
    rounds = record.get("rounds")
    if (set(record) - set(RECORD_KEYS) - {"rounds"} or record.get("project") != project
            or record.get("phase", "build") != "build" or not isinstance(record.get("outcome"), str)
            or not number(record.get("ended")) or not record["ended"] or not number(record.get("started", 0))
            or not typed(record, (str,), "session", "agent", "review", "reached_by", "tip")
            or not isinstance(rounds, list)):
        return False
    def reader_ok(rd: object) -> bool:
        return (isinstance(rd, dict) and set(rd) <= {"role", "cli"}
                and isinstance(rd.get("role"), str)
                and ("cli" not in rd or isinstance(rd["cli"], str)))
    def third_ok(tr: object) -> bool:
        return isinstance(tr, dict) and set(tr) == {"ran"} and type(tr["ran"]) is bool
    def narrow_ok(nv: object) -> bool:
        return isinstance(nv, dict) and set(nv) == {"narrow"} and nv["narrow"] is True
    return all(isinstance(r, dict) and not set(r) - set(ROUND_KEYS)
               and typed(r, (int,), "round", "found", "fixed", "left", "open_s1")
               and number(r.get("at", 0)) and typed(r, (str,), "tip", "check") and typed(r, (list,), "reviewers")
               and all(isinstance(x, str) for x in r.get("reviewers", []))
               and ("readers" not in r or (isinstance(r["readers"], list) and all(reader_ok(rd) for rd in r["readers"])))
               and ("third_reader" not in r or third_ok(r["third_reader"]))
               and ("narrow" not in r or narrow_ok(r["narrow"]))
               and ("reviewed" not in r or _is_sha(r["reviewed"])) for r in rounds)


def fetch_landing(wt, branch, tip, project):
    """landing_for of what origin's ref of BRANCH holds now; Unanswered when origin did not answer."""
    return landing_for(wt, branch, origin_commit(wt, branch, tip), tip, project)


def origin_commit(wt, branch, tip):
    """The commit origin's intent ref of BRANCH holds, fetched, or None. Refused, and nothing asked, where the landing's
    TIP is no commit of this clone: no evidence could be judged for it."""
    if not _is_sha(tip) or _object(wt, tip)[1] != "commit":
        raise Refused("the landing's tip %s is no commit of this clone" % str(tip)[:7])
    return _fetch_intent_ref(wt, branch)


def landing_for(wt, branch, commit, tip, project):
    """(evidence, why): the evidence COMMIT, origin's (origin_commit), holds for landing BRANCH at TIP, verified whole, or
    (None, why) where it holds none for that tip: no ref, an end that wrote none, a preparation TIP's history does not
    hold (an older loop's, or a tip rewritten since), or a newer brief on TIP. It imports the bundles' objects under
    dated pins and writes nothing else. `record` is None where the intent is live still. ValueError when what it holds
    does not verify, and Refused when this host's git failed before it could judge that."""
    got = _landing_at(wt, commit, branch) if commit else None
    if not got:
        return None, "origin holds none"
    receipt, record, bundle, more = got["receipt"], got["record"], got["bundle"], got["more"]
    if not _receipt_reads(receipt):
        raise ValueError("origin's landing evidence holds a receipt that does not read")
    # an ancestor is the two commits' one merge base; exit 1 is none, any other failure Refused (_within reads it as no)
    if (_object(wt, receipt["tip"])[1] != "commit"
            or git(wt, "merge-base", receipt["tip"], tip, ok=(0, 1)) != receipt["tip"]):
        return None, "origin's is for another tip (%s)" % receipt["tip"][:7]
    if _brief_on(wt, tip, branch):
        return None, "the tip holds a newer brief"
    if record is not None and not _record_reads(record, project):
        raise ValueError("origin's landing evidence holds a loop record that does not read as one of %s's" % project)
    pin = receipt["brief_tip"] or receipt["raw"]
    if not isinstance(bundle, dict) or set(bundle) != {"source", "bundle"} or bundle["source"] != pin:
        raise ValueError("the prepared intent bundle does not match its source")
    if more is not None and (
            not isinstance(more, dict) or set(more) != {"sources", "bundle"} or not isinstance(more["sources"], list)
            or not more["sources"] or not all(x in _more_sources(receipt, record) for x in more["sources"])):
        raise ValueError("the landing evidence's commits do not match its receipt")
    _unpack(wt, branch, [pin], bundle["bundle"])
    try:
        intent = saved_intent(wt, receipt, branch=branch)
    except ValueError as ex:
        # its git call failed: the evidence's fault where the source holds no such file, else this host's
        if isinstance(ex.__cause__, Refused) and _object(wt, "%s:%s" % (pin, receipt["brief_path"]))[1] == "blob":
            raise Refused(str(ex)) from ex
        raise
    if not intent:
        raise ValueError("the landing evidence has no saved brief")
    if more is not None:
        _unpack(wt, branch, more["sources"], more["bundle"])
    if _object(wt, receipt["raw"])[1] != "commit":
        raise ValueError("the landing evidence's raw backup did not travel")
    _intent_pin(wt, receipt["raw"], branch)   # it may have been here in no ref: kept until the claimer's install names it
    return {"commit": commit, "receipt": receipt, "record": record, "intent": intent[1], "brief_path": intent[0]}, None


def _unpack(wt, branch, sources, encoded):
    """Import ENCODED, a landing's bundle, whose heads must be SOURCES under the pins intent_bundle and _more_bundle name,
    and pin each here. Its own bytes are judged first and without git (the header, the heads, the pack's checksum), then
    its prerequisites: what is wrong there is the evidence's, a ValueError. A git call that fails after that is this
    host's (a timeout, a full disk, a held ref lock), Refused."""
    if not isinstance(encoded, str) or len(encoded) > BUNDLE_CAP:
        raise ValueError("a bundle of the landing evidence does not read")
    try:
        raw = base64.b64decode(encoded, validate=True)
    except ValueError as ex:
        raise ValueError("a bundle of the landing evidence does not decode") from ex
    header, _, pack = raw.partition(b"\n\n")
    lines = header.split(b"\n")
    if lines[0] not in (b"# v2 git bundle", b"# v3 git bundle") or hashlib.sha1(pack[:-20]).digest() != pack[-20:]:
        raise ValueError("a bundle of the landing evidence is torn")
    if sorted(x for x in lines[1:] if x[:1] not in (b"-", b"@")) != sorted(
            ("%s %s%s" % (x, INTENT_NS, x)).encode() for x in sources):
        raise ValueError("a bundle of the landing evidence advertises other commits")
    for x in lines[1:]:
        if x[:1] == b"-" and _object(wt, x[1:41].decode("ascii"))[1] != "commit":
            raise ValueError("a bundle of the landing evidence builds on a commit that is not here")
    with tempfile.TemporaryDirectory(prefix="landing-import.") as folder:
        path = Path(folder) / "landing.bundle"
        path.write_bytes(raw)
        git(wt, "bundle", "unbundle", str(path))
    for x in sources:
        if _object(wt, x)[1] != "commit":
            raise ValueError("a bundle of the landing evidence lacks a commit it advertises")
        _intent_pin(wt, x, branch)


LANDING_MARK = "installed"   # an installed receipt and loop record name the intent commit they came from; a host's own never,
                             # nor a receipt a later loop ended on here (build-review's end, or its park's land road after
                             # a cap, takes the mark off)
LOOP_RECORD = "build-review.json"   # == build-review's RECORD
LOOP_ASIDE = "build-review.replaced.json"   # a loop here that never ended, in no log yet, when an install takes its place


def _loop_here(gd, branch):
    """The build loop's record of BRANCH in GD, {} for none, another branch's or one that does not read (build-review's
    load reads that as none too)."""
    try:
        record = json.loads((gd / LOOP_RECORD).read_text())
    except (OSError, ValueError, RecursionError):
        return {}
    return record if isinstance(record, dict) and record.get("branch") == branch else {}


def holds_landing(wt, branch, commit):
    """Whether this worktree holds exactly the landing evidence of the intent COMMIT: an install's copy, whose two files
    name it, or the build host's own, whose receipt is COMMIT's and whose loop is the one COMMIT's record says ended. Read
    from COMMIT's object here, whatever this clone's ref names now. What does not read here is no."""
    gd = Path(git(wt, "rev-parse", "--absolute-git-dir")) / "claude"
    try:
        receipt, record = read_receipt(gd / "landing-ready.json"), _loop_here(gd, branch)
        if not receipt or receipt["branch"] != branch or not record:
            return False
        marks = {receipt.get(LANDING_MARK), record.get(LANDING_MARK)}
        if marks != {None}:
            return marks == {commit}
        got = _landing_at(wt, commit, branch) if _object(wt, commit)[1] == "commit" else None
    except ValueError:
        return False
    return bool(got and got["record"]) and all(receipt.get(k) == got["receipt"].get(k) for k in PUBLISHED_KEYS) \
        and all(record.get(k) == got["record"].get(k) for k in ("session", "started", "ended"))


def holds_live(wt, evidence):
    """Whether this worktree's receipt is already EVIDENCE's, a live intent's (no loop to compare): its build host's own,
    which an install would mark, or an install's copy of that very commit."""
    try:
        receipt = read_receipt(Path(git(wt, "rev-parse", "--absolute-git-dir")) / "claude/landing-ready.json") or {}
    except ValueError:
        return False
    if receipt.get(LANDING_MARK):
        return receipt[LANDING_MARK] == evidence["commit"]
    return all(receipt.get(k) == evidence["receipt"].get(k) for k in PUBLISHED_KEYS)


def aside_landing(wt, branch, held):
    """Set an install's copy of BRANCH's evidence aside, each file as `<name>.aside`, where origin no longer holds the
    commit it is marked with (HELD, what its ref holds now, or None): the loop record, and the receipt with its brief
    (the intent refs the install and the fetch moved stay, and wharf's landing_steps goes on reading them). The raw backup the install made goes with the
    receipt, to `<branch>-stale-<head7>`: with no receipt to judge it, planned_pair_of would read that build's estimate
    from it. One moved since, or checked out here, stays. So do a host's own files, unmarked, and one that does not read.
    The names moved; the receipt goes last, so a killed one is finished by the next claim."""
    gd = Path(git(wt, "rev-parse", "--absolute-git-dir")) / "claude"
    try:
        receipt = read_receipt(gd / "landing-ready.json") or {}
    except ValueError:
        receipt = {}
    names = [LOOP_RECORD] if _loop_here(gd, branch).get(LANDING_MARK) not in (None, held) else []
    if receipt.get("branch") == branch and receipt.get(LANDING_MARK) not in (None, held):
        names += ["landing-brief.md", "landing-ready.json"]
        raw, backup = receipt.get("raw"), "refs/heads/%s-raw" % branch
        if raw and _ref_at(wt, backup) == raw and (
                "branch %s" % backup not in git(wt, "worktree", "list", "--porcelain").splitlines()):
            stale = "refs/heads/%s-stale-%s" % (branch, raw[:7])
            at = _ref_at(wt, stale)
            if not at:
                git(wt, "update-ref", stale, raw, "0" * 40)
            elif not _within(wt, raw, at):   # one built on the backup holds it already, and is a person's work
                raise Refused("backup branch %s already exists at %s" % (stale[11:], at[:7]))
            git(wt, "update-ref", "-d", backup, raw)
    names = [name for name in names if (gd / name).exists()]
    for name in names:
        os.replace(gd / name, gd / (name + ".aside"))
    return names


def proved_landing(wt, tip, receipt, loop, mark, seconds):
    """(commit, None) where a put of TIP may name the intent COMMIT its evidence is in, else (None, why): this clone's
    commit carries RECEIPT and LOOP (landing_record's), or an install marked both files with it (MARK is the loop
    record's), RECEIPT was prepared in TIP's history, and origin answers that commit now, within SECONDS. A tip with a
    newer brief is the caller's to refuse. Unanswered and ValueError are no proof; Refused is this host's failure."""
    branch = receipt["branch"]
    if receipt.get(LANDING_MARK) != mark:
        return None, "only a part of an installed copy is here"
    commit = mark or (intent_ref(branch) and _ref_at(wt, intent_ref(branch)))
    if not commit:
        return None, "this clone gave origin none"
    if not mark:
        got = _landing_at(wt, commit, branch)
        if not got or not got["record"]:
            return None, "its loop's end left none on origin"
        if any(receipt.get(k) != got["receipt"].get(k) for k in PUBLISHED_KEYS):
            return None, "origin was given another preparation's"
        if not _same_loop(loop, got["record"]):
            return None, "origin was given another review loop's"
    if _object(wt, receipt["tip"])[1] != "commit" or git(wt, "merge-base", receipt["tip"], tip, ok=(0, 1)) != receipt["tip"]:
        return None, "it is for another tip (%s)" % receipt["tip"][:7]
    there = _origin_intent(wt, branch, seconds)
    if there != commit:
        return None, "origin holds %s, not this clone's %s" % (there[:7] if there else "none", commit[:7])
    return commit, None


def _ref_at(wt, ref):
    return git(wt, "rev-parse", "--verify", "--quiet", ref, ok=(0, 1))


def loop_at(record):
    """When a loop record was last at work: its end, or the newest round of one that never ended or was logged `died`,
    whose `ended` is when it was replaced."""
    if record.get("ended") and record.get("outcome") != "died":
        return record["ended"]
    return max([record.get("started") or 0] + [r.get("at") or 0 for r in record.get("rounds") or [] if isinstance(r, dict)])


def _went_past(wt: "str | Path", loop: dict, tip: str, made: int) -> bool:
    """Whether the review LOOP read or ended at a commit made on top of TIP: a later one than the preparation of TIP, which
    squashes what its own loop had read. A loop from before that preparation has no such commit. One that names a commit
    this clone lacks (curated away and pruned, or another host's) cannot be placed so: it is later where it was last at
    work after MADE, when the evidence was written."""
    seen = [loop.get("tip")] + [r.get(k) for r in loop.get("rounds") or [] if isinstance(r, dict) for k in ("tip", "reviewed")]
    seen = [c for c in dict.fromkeys(seen) if isinstance(c, str) and c and c != tip]
    here = [c for c in seen if _object(wt, c)[1] == "commit"]
    return any(_within(wt, tip, c) for c in here) or (len(here) < len(seen) and loop_at(loop) > made)


def install_landing(wt, evidence, logged=0, replacing=None, loops=()):
    """Write fetch_landing's EVIDENCE as this worktree's own preparation and ended loop, over whatever is here, each file
    marked with its commit: `installed`, or `kept` where a newer loop of the branch stands here, in this worktree or in
    this host's log (LOGGED, its newest's loop_at), and then nothing is written. A live intent has no loop to compare
    times with: there a loop here, or of LOOPS, the log's, that went past the prepared tip is the newer one. The raw
    backup is made here too; another preparation's, which pr's strays gate would refuse this one for, stays as
    `<branch>-stale-<head7>`. Any failure raises with every file and ref back as it was; one that could not be put back is
    named in the Refused, with the folder that keeps the old copies. REPLACING is called once all is staged and before anything moves. A killed install leaves a copy
    that reads as not held, and the next one finishes it."""
    wt = Path(wt).resolve()
    commit, receipt, record = evidence["commit"], evidence["receipt"], evidence["record"]
    branch, raw = receipt["branch"], receipt["raw"]
    gd = Path(git(wt, "rev-parse", "--absolute-git-dir")) / "claude"
    gd.mkdir(parents=True, exist_ok=True)
    here = _loop_here(gd, branch)
    # an ended copy an install left is no loop of this host's
    own = {} if here.get("ended") and here.get(LANDING_MARK) else here
    if record:
        newer = max(loop_at(own), logged) > record["ended"]
    else:
        made = int(git(wt, "show", "-s", "--format=%ct", commit))
        newer = any(_went_past(wt, x, receipt["tip"], made) for x in (own, *loops))
    if newer:
        return "kept"
    installed = dict(receipt, phase="published", backup=branch + "-raw", remote_before="",
                     brief=str(gd / "landing-brief.md"), intent_ref=commit, **{LANDING_MARK: commit})
    files = {"landing-brief.md": evidence["intent"]}
    if record:
        if here.get("rounds") and not here.get("ended"):
            files[LOOP_ASIDE] = json.dumps(here, indent=2) + "\n"
        files[LOOP_RECORD] = json.dumps(dict(record, preparation=installed, **{LANDING_MARK: commit}), indent=2) + "\n"
    files["landing-ready.json"] = json.dumps(installed, sort_keys=True) + "\n"   # last: the two marks stand once all does
    backup, ours = "refs/heads/%s-raw" % branch, intent_ref(branch)
    old = _ref_at(wt, backup)
    refs = [(backup, raw, old), (ours, commit, _ref_at(wt, ours))]
    if old and old != raw and not _within(wt, old, raw):
        stale = "refs/heads/%s-stale-%s" % (branch, old[:7])
        at = _ref_at(wt, stale)
        if at not in ("", old):
            raise Refused("backup branch %s already exists at %s" % (stale[11:], at[:7]))
        refs.insert(0, (stale, old, at))
    refs = [x for x in refs if x[1] != x[2]]
    if old and old != raw and "branch %s" % backup in git(wt, "worktree", "list", "--porcelain").splitlines():
        raise Refused("a worktree here has the backup branch %s checked out" % backup[11:])   # as `git branch -f` does
    folder, keep = Path(tempfile.mkdtemp(prefix="landing-install.", dir=gd)), False
    try:
        for name, text in files.items():   # every byte, the undo's too, before anything moves: past here renames and refs alone
            (folder / name).write_text(text)
            if (gd / name).exists():
                (folder / (name + ".was")).write_bytes((gd / name).read_bytes())
        if replacing:
            replacing()
        try:
            for ref, new, was in refs:
                git(wt, "update-ref", ref, new, was or "0" * 40)
            for name in files:
                os.replace(folder / name, gd / name)
        except BaseException as ex:   # noqa: BLE001  # cq: broad-except whatever stops it, the undo runs, then it is raised again
            left = _put_back(wt, gd, folder, files, refs)
            keep = any((folder / (name + ".was")).exists() for name in left)
            if left:   # first: a caller cuts the text
                raise Refused("not put back: %s%s; %s" % (
                    ", ".join(left), " (old copies in %s)" % folder.name if keep else "", ex)) from ex
            raise
    finally:
        if not keep:   # a folder that takes no writes must not put its own error in place of the one above
            shutil.rmtree(folder, ignore_errors=True)
    return "installed"


def _put_back(wt, gd, folder, files, refs):
    """A failed install undone from FOLDER's copies: FILES, the receipt first, then each of REFS that holds what the install
    wrote. What could not be put back, by name."""
    left = []
    for name in reversed(list(files)):
        try:
            if (folder / (name + ".was")).exists():
                os.replace(folder / (name + ".was"), gd / name)
            else:
                (gd / name).unlink(missing_ok=True)
        except OSError:
            left.append(name)
    for ref, new, was in reversed(refs):
        try:
            if _ref_at(wt, ref) == new:
                git(wt, "update-ref", *((ref, was, new) if was else ("-d", ref, new)))
        except (Refused, OSError):   # an OSError: git itself could not be started
            left.append(ref)
    return left


SEED_MESSAGE = ("Docs: keep the spawn's reviewed brief and its .review for the spawn gate\n\n"
                "Preparation keeps a spawn's seed commit until /finish removes the .review (overhead-s7 D7-A).\n")


def seed_commit(wt, raw, fork, topic, cfg=()):
    """The spawn's seed commit, made again on FORK for the curated history (overhead-s7 D7-A), or None when RAW holds no
    `.review` of TOPIC or its seed is already in FORK's history. The core's spawn gate judges a spawn by the commit that
    added its topic's `.review` (common.seed_commit: the oldest add by path), whose brief must be the text the review
    vouches for and the newest of the topic there. Squashed into the change, that commit carried the review and no brief,
    and every road refused the spawn for good; so the seed's own topic reviews and the briefs beside them, as the seed
    held them, go in a commit of their own on FORK, and the change follows. Its message is SEED_MESSAGE, never the
    seed's own: that names the seeding host and the owner's prompt, which the final message scan refuses and a
    retained preparation would land on main."""
    review = re.compile(r"docs/handoff/(?:\d{4}-\d{2}-\d{2}-)?%s\.review" % re.escape(topic))
    revs = [n for n in git(wt, "ls-tree", "-r", "--name-only", raw, "--", "docs/handoff/").splitlines()
            if review.fullmatch(n)]
    if not topic or not revs:
        return None
    seed = git(wt, "log", "--no-renames", "--diff-filter=A", "--format=%H", "--reverse", raw, "--",
               *(":(top)" + r for r in revs)).split("\n")[0]
    if not seed or not subprocess.run(["git", "-C", str(wt), "merge-base", "--is-ancestor", seed, fork],
                                      capture_output=True, timeout=120).returncode:
        return None
    entries = []
    for line in git(wt, "ls-tree", seed, "--", "docs/handoff/").splitlines():
        meta, _, path = line.partition("\t")
        mode, kind, blob = meta.split()
        if kind != "blob" or not review.fullmatch(path):
            continue
        entries.append((mode, blob, path))
        brief = path[:-len(".review")] + ".md"
        entries += [(m, b, brief) for m, k, b in
                    [ln.partition("\t")[0].split() for ln in git(wt, "ls-tree", seed, "--", brief).splitlines()]
                    if k == "blob"]
    with tempfile.TemporaryDirectory(prefix="seed-index.") as folder:
        env = dict(os.environ, GIT_INDEX_FILE=str(Path(folder) / "index"))
        def g(*args, data=None):
            try:
                r = subprocess.run(["git", "-C", str(wt), *args], input=data, capture_output=True, text=True,
                                   env=env, timeout=120)
            except subprocess.TimeoutExpired:
                raise Refused("git %s timed out keeping the spawn's seed" % args[0])
            if r.returncode:
                raise Refused("git %s: %s" % (args[0], (r.stderr or r.stdout).strip()[-1000:]))
            return r.stdout.strip()
        g("read-tree", fork)
        for mode, blob, path in entries:
            g("update-index", "--add", "--cacheinfo", "%s,%s,%s" % (mode, blob, path))
        tree = g("write-tree")
    return git(wt, *cfg, "commit-tree", tree, "-p", fork, data=SEED_MESSAGE)


def stop_marked(text):
    """keel's stop_docs.marked, for a file that runs without keel: the `Stop-Doc: yes` line outside fenced code
    (CommonMark: a fence closes on its own character, at least as long, indented at most 3 more), so a brief that
    quotes the marker in an example is no stop doc that preparation then refuses for good (stop-docs review r2)."""
    opener, indent = None, 0
    for line in text.split("\n"):
        if opener is None:
            m = re.match(r"^(\s*)(`{3,}(?=[^`]*$)|~{3,})", line)
            if m:
                opener, indent = m.group(2), len(m.group(1))
            elif line == "Stop-Doc: yes":
                return True
        else:
            m = re.match(r"^(\s*)(`{3,}|~{3,})\s*$", line)
            if m and m.group(2)[0] == opener[0] and len(m.group(2)) >= len(opener) and len(m.group(1)) <= indent + 3:
                opener = None
    return False


def with_stands(wt, branch, fork, message):
    """MESSAGE with a `Stood-Item:` trailer for each item keel's stand closed on this branch, above its co-author lines:
    the stand's own commit is folded away here, and handover.stood on another host has only the curated one. A fault
    leaves the message as it was, and the item then reads open: the owner's, never answered by mistake."""
    try:
        handover = _load_source("handover_for_landingready", str(Path(__file__).resolve().parent / "handover.py"))
        lines = handover.stood_trailers(_keel(), wt, branch, fork)
    except Stopped:
        raise
    except Exception as ex:  # cq: broad-except no keel, or a doc that does not read: no proof, so the item stays open
        print("prepare: no stand carried (%s)" % type(ex).__name__, file=sys.stderr)
        return message
    if not lines:
        return message
    head, tail = message[:message.rindex("Co-Authored-By:")], message[message.rindex("Co-Authored-By:"):]
    return head + "\n".join(lines) + "\n" + tail


def prepare(wt, base, message, brief=None, identity=(), scan=None, hold=None, ask=None, keep_brief=False, vault=None):
    """Curate one change, prove the tree, rebase, publish with an exact lease.

    Any stop before the push (a conflict, a lost lease, a scan or its timeout) returns
    the branch to its raw tip and keeps the raw backup; the receipt stays preparing.

    keep_brief (the vendor launcher's road, D3-A): a brief at the receipt's path that differs
    from the saved intent is the next step's, rewritten in place, and stays on the branch;
    only the intent's own text is taken off. Without it an edited restored brief is the newer
    intent, taken off as a given brief is.
    """
    wt = Path(wt).resolve()
    branch = git(wt, "branch", "--show-current")
    if not branch.startswith("claude/"):
        raise Refused("preparation needs its claude/* branch")
    if git(wt, "status", "--porcelain"):
        raise Refused("commit the wrap-up before preparation: the worktree is dirty")
    if not message.strip() or "\n\n" not in message or "Co-Authored-By:" not in message:
        raise Refused("preparation needs a final subject, body and Co-Authored-By trailer")
    if not base.startswith("origin/") or not base[7:]:
        raise Refused("preparation needs the origin main ref")
    if keep_brief and brief is not None:
        raise Refused("a given brief leaves the branch: --keep-brief names none")
    primary = Path(git(wt, "rev-parse", "--path-format=absolute", "--git-common-dir")).parent
    def check_workflows():
        texts = [git(wt, "show", base + ":.claude/workflow.json", ok=(0, 128))]
        try:
            texts.append((primary / ".claude/workflow.json").read_text())
        except FileNotFoundError:
            pass
        # `vault(wt, base, entries)`: build-review's judge of whether in_place entries make the repo the vault (pr
        # route's, through review-gate's vault_route); a scope's knowledge home, its in_place git-ignored, is a plain PR
        # repo and prepares like one (evolve-in-place-followups, 2026-11-29). No judge, or one that fails: any in_place
        # keeps its own road, as before.
        entries = []
        for text in texts:
            if not text:
                continue
            try:
                wf = json.loads(text)
            except ValueError:
                raise Refused("the workflow does not read")
            if not isinstance(wf, dict):
                raise Refused("in_place keeps its own preparation and review road")
            v = wf.get("in_place")
            if not v:
                continue
            if not isinstance(v, list) or vault is None:
                raise Refused("in_place keeps its own preparation and review road")
            entries += [e for e in v if e not in entries]
        if entries:
            try:
                held = bool(vault(wt, base, entries))
            except (Exception, SystemExit):  # noqa: BLE001  # cq: broad-except a judge that fails keeps the vault's road
                held = True
            if held:
                raise Refused("in_place keeps its own preparation and review road")
    check_workflows()
    cfg = ["-c", "user.name=" + identity[0], "-c", "user.email=" + identity[1]] if identity else []
    gd = Path(git(wt, "rev-parse", "--absolute-git-dir")) / "claude"
    gd.mkdir(parents=True, exist_ok=True)
    try:
        prior = read_receipt(gd / "landing-ready.json") or {}
        saved_intent(wt, prior)
    except ValueError as ex:
        raise Refused(str(ex)) from ex
    brief_path = prior.get("brief_path") if isinstance(prior, dict) and prior.get("branch") == branch else None
    brief_tip = (prior.get("brief_tip") or prior.get("raw")) if brief_path else None
    intent = prior.get("intent") if brief_path else None
    # the older briefs the last preparation took, kept while this one takes none (a reopened loop's prepare with the
    # brief still off the branch), as brief_tip is
    older, older_tip = (prior.get("older"), prior.get("older_tip")) if brief_path else (None, None)
    carried = [list(x) for x in (prior.get("carried") or [])] if brief_path else []
    owed_origin = []   # origin's obligations (fetch_carried), merged after this host's own below
    marker = gd / "finishing"
    try:
        # a marker older than FINISHING_TTL is an abandoned /finish or a preparation killed past its finally (a SIGKILL):
        # checkpoint and sync read it so, and on the vendor road no Claude hook ever ages it out (round 1's verifier)
        if time.time() - marker.stat().st_mtime >= FINISHING_TTL:
            marker.unlink()
    except FileNotFoundError:
        pass
    try:
        marker.touch(exist_ok=False)
    except FileExistsError:
        raise Refused("another preparation or finish holds the finishing marker")
    try:
        # Fetch before rewriting: a remote edit absent from raw is a stop. The
        # exact lease also refuses an edit arriving after this read.
        git(wt, "fetch", "-q", "origin", "+refs/heads/%s:refs/remotes/%s" % (base[7:], base))
        remote = git(wt, "ls-remote", "--heads", "origin", "refs/heads/" + branch)
        expected = remote.split()[0] if remote else ""
        if expected:
            git(wt, "fetch", "-q", "origin", "+refs/heads/%s:refs/remotes/origin/%s" % (branch, branch))
            # Use the fetched ref for both containment and lease: it may be newer
            # than ls-remote's sample, but must still be contained by this build.
            expected = git(wt, "rev-parse", "refs/remotes/origin/" + branch)
            if subprocess.run(["git", "-C", str(wt), "merge-base", "--is-ancestor", expected, "HEAD"],
                              capture_output=True, timeout=120).returncode:
                raise Refused("origin's tip of %s is not in this build: take it in before preparation" % branch)
        check_workflows()   # fetch can introduce a restriction; the primary can change too
        if hold:
            hold(wt, branch)
        if brief is not None:
            # a chained step's preparation: the last ones may have run on other hosts (steps claimed through the fleet),
            # whose obligations only origin holds (fetch_carried; round 1's build review, item 7). Read even beside a
            # receipt here, which may be an older step's: the steps between ran elsewhere (round 2's, item 1)
            try:
                owed_origin = [[n, t] for n, t in fetch_carried(wt, branch)]
            except ValueError as ex:
                raise Refused("what an earlier preparation of the branch owes does not read on origin: %s" % ex) from ex
        fork = git(wt, "merge-base", base, "HEAD")
        raw = git(wt, "rev-parse", "HEAD")
        backup = branch + "-raw"
        if brief is not None:
            path = Path(brief).resolve()
            rel = path.relative_to(wt).as_posix()
            if not rel.startswith("docs/handoff/") or path.suffix != ".md":
                raise Refused("the build brief must be under docs/handoff")
            brief_path = rel
            brief_tip = raw
            intent = path.read_text()
        # The brief leaves the branch: given now, or restored by a held or capped
        # end and still the saved intent's own text (a reopened loop's prepare).
        remove = rel if brief is not None else None
        if remove is None and brief_path and intent is not None and git(wt, "ls-files", "--", brief_path):
            # restored and edited since (a Redesign? item or an answer written into it): the edit is the newer intent,
            # saved and taken off as a given brief is (round 2's build review, item 5); a spawn's seed rides on
            # seed_commit, never on this text (D7-A)
            # On the vendor road (keep_brief) a differing text is the launcher's rewritten next brief, which it keeps
            # by naming none: taken off, the next step's brief became this build's intent and its --next never ran
            # (the D2-A round's narrow review; D3-A), so only the intent's own text leaves there, the old rule
            now = git(wt, "show", "HEAD:" + brief_path, ok=(0, 128), strip=False)
            if now and (now == intent or not keep_brief):
                remove = brief_path
                if now != intent:
                    # the old intent rides as `carried`, as a given brief's prior intent does below; the keep filter drops
                    # it when the edit still names every open step it named (the D4-A round's build review, round 2)
                    if [brief_path, intent] not in carried:
                        carried.append([brief_path, intent])
                    intent, brief_tip = now, raw
        gone = []
        topic = re.sub(r"^\d{4}-\d{2}-\d{2}-", "", branch.rsplit("/", 1)[-1])
        if remove is not None:
            # every older brief of the topic leaves with the given one (saved as the intent): one left behind is what
            # the fire's newest-brief pick would read, skipping the restore and running the older task (round 1's
            # review). A newer one is a next step's brief the build wrote for its --next, and stays.
            # A `.review` never leaves (D7-A): a spawn's review stays on the branch until /finish, as on main, with
            # its seed commit kept below, so every host's put, claim, fire and vendor fence read the spawn as main does
            took = [n for n in git(wt, "ls-files", "--", "docs/handoff/").splitlines()
                    if n < remove and re.fullmatch(r"docs/handoff/\d{4}-\d{2}-\d{2}-%s\.md" % re.escape(topic), n)]
            for n in [remove] + took:
                gone += [side for side in (n, str(Path(n).with_suffix(".save")))
                         if side == n or git(wt, "ls-files", "--", side)]
            # what a restore brings back of them, as this HEAD holds them (the clean worktree's): an older brief edited
            # after an earlier restore comes back as edited, never as brief_tip, the first preparation's, held it
            # (the narrow round's third S2). The commit they are taken from is pinned with the record
            older = [[n, git(wt, "show", "HEAD:" + n, strip=False)] for n in gone
                     if Path(n).with_suffix(".md").as_posix() != remove]
            older_tip = raw
        # Saving intent preserves step obligations, but is not proof that owner answers were folded.
        # Refuse before recording preparation or removing any current/older stop brief.
        for n in gone:
            if n.endswith(".md") and stop_marked(git(wt, "show", "HEAD:" + n, strip=False)):
                raise Refused("stop doc: %s — fold owner answers into their sources before preparation" % n)
        if brief is not None and isinstance(prior, dict) and prior.get("branch") == branch and prior.get("brief_path"):
            # a new brief (the next step's, chained on): the last preparation's brief and the older ones it took leave
            # the receipt's intent, so their obligations ride on as `carried` (round 2's verifier, item 8)
            carried += [[n, t] for n, t in carried_briefs(prior) if [n, t] not in carried]
            if prior.get("intent") is not None and [prior["brief_path"], prior["intent"]] not in carried:
                carried.append([prior["brief_path"], prior["intent"]])
        # this host's copy of a brief comes first on a shared path: a restore takes the first by path, and origin's may be
        # the text before an edit here was taken off as the newer intent (the D2-A round's narrow review, an S3). Origin's
        # differing text still rides after it, so keel's and handover's Steps readers see both: this receipt may be an
        # older step's, origin's the newer (the D3-A round's build review, item 3)
        carried += [x for x in owed_origin if x not in carried]
        # kept by (path, text) pair: a text on the path of the intent or of an older brief this receipt holds leaves
        # only when that text names every step it does (the same brief, edited). Dropped by path, origin's second text on
        # a shared path went for good at the next no-brief preparation, and an open step only it named passed G4 (the
        # D3-A round's narrow review; D4-A). One that owes more rides on, and a restore refuses it (build-review's
        # prepared_restorable) rather than drop it
        kept = {n: t for n, t in (older or []) if n.endswith(".md")}
        if brief_path and intent is not None:
            kept[brief_path] = intent
        carried = [x for x in carried if x[0] not in kept or owes_more(x[1], kept[x[0]], wt)]
        result = dict(branch=branch, tip=raw, raw=raw, backup=backup,
                      base=base, base_tip=git(wt, "rev-parse", base), remote_before=expected,
                      brief_path=brief_path, brief_tip=brief_tip,
                      brief=str(gd / "landing-brief.md") if intent is not None else None,
                      intent=intent, older=older, older_tip=older_tip, carried=carried, phase="preparing")
        if intent is not None:
            saved_intent(wt, result)
            _intent_pin(wt, brief_tip, branch)
            (gd / "landing-brief.md").write_text(intent)
        if older_tip:
            _intent_pin(wt, older_tip, branch)
        # The receipt and its source objects must survive every later refusal,
        # including rebase, message scanning, publication and the final rename.
        write_receipt(gd / "landing-ready.json", result)
        # the backup moves once the receipt naming it is written: moved before, a refusal between left -raw on this raw
        # while the receipt still named the last one, and pr's stray gates refused (round 2's build review, item 3)
        git(wt, "branch", "-f", backup, raw)
        stopped = None   # a stop the push ended in, raised once the published receipt is written
        try:
            message = with_stands(wt, branch, fork, message)   # before the brief goes: an item in it may have stood
            if remove is not None:
                for n in gone:
                    git(wt, "rm", "-q", "--", n)
                git(wt, *cfg, "commit", "-qm", "Docs: remove the completed build brief")
            wrap = git(wt, "rev-parse", "HEAD")
            tree = git(wt, "rev-parse", wrap + "^{tree}")
            # commit-tree builds the replacement before moving the branch, so a
            # refused commit leaves the old history intact. Index/tree stay equal.
            # A spawn's seed commit comes first (D7-A), the change on it
            seed = seed_commit(wt, raw, fork, topic, cfg)
            curated = git(wt, *cfg, "commit-tree", tree, "-p", seed or fork, data=message)
            git(wt, "update-ref", "refs/heads/" + branch, curated, wrap)
            # --quiet: a differing tree is refused in these words, never as git's diff text (the file's content) in a log
            if subprocess.run(["git", "-C", str(wt), "diff", "--quiet", wrap, "HEAD"], capture_output=True,
                              timeout=120).returncode:
                raise Refused("curation changed the wrap-up tree")
            try:
                git(wt, "rebase", base)
            except Refused as ex:
                # the abort runs whatever stop arrives meanwhile: skipped, it would leave the rebase in progress and
                # the rollback's update-ref failing under it (the narrow round's second S2)
                with stops_deferred():
                    try:
                        conflicts = git(wt, "diff", "--name-only", "--diff-filter=U")
                    finally:
                        git(wt, "rebase", "--abort", ok=(0, 128))
                signum = take_stop()
                if isinstance(ex, Stopped):
                    raise
                if signum is not None:
                    raise Stopped("preparation stopped by signal %d" % signum) from ex
                raise Refused("preparation rebase needs resolution%s; raw backup %s" % (
                    ": " + conflicts.replace("\n", ", ") if conflicts else "", backup))
            if scan:
                scan(wt, base)
            if ask:
                ask(wt, branch)
            try:
                git(wt, "push", "--force-with-lease=refs/heads/%s:%s" % (branch, expected),
                    "origin", "HEAD:refs/heads/" + branch)
            except Refused as ex:
                # a push that read as failed (a timeout) may have landed: origin holding the curated HEAD is published,
                # and resetting to raw would leave this clone behind origin's tip (the landing review's S3). A stop
                # (Stopped, raised once the push ended) is kept, never swallowed: the published receipt is written
                # below, then the refusal names it (the D3-A round's build review, item 6)
                with stops_deferred():
                    landed = _origin_tip(wt, branch) == git(wt, "rev-parse", "HEAD")
                if not landed:
                    raise
                if isinstance(ex, Stopped):
                    stopped = ex
        except Exception as ex:
            # Any stop (a refusal, a scan's timeout, an OSError) before the push:
            # nothing was published: put the branch back on its raw backup, so
            # origin's tip stays inside it and a retry or a dispatch fire finds
            # the branch it left (the receipt stays "preparing"). Stops wait until
            # it is done (stops_deferred), then the refusal names the stop.
            try:
                with stops_deferred():
                    current = git(wt, "rev-parse", "HEAD")
                    if current != raw:
                        git(wt, "update-ref", "refs/heads/" + branch, raw, current)
                    git(wt, "read-tree", "-u", "--reset", "HEAD")
            finally:
                signum = take_stop()
            if signum is not None and not isinstance(ex, Stopped):
                raise Stopped("preparation stopped by signal %d" % signum) from ex
            raise
        # Published: what follows runs whole and records it (a stop arriving now waits, stops_deferred), then a stop
        # that came during the push or after it is raised, so the caller never reads a stopped preparation as done
        # (the D3-A round's build review, items 1 and 6: a stop in publish_intent was swallowed as unpublished)
        with stops_deferred():
            result.update(tip=git(wt, "rev-parse", "HEAD"), phase="published")
            # written before publish_intent's network calls (a push, ls-remote and a fetch): a SIGKILL there (launchd's
            # exit timeout, run_stoppable's kill) left a receipt on the raw tip, read as an earlier history's, and every
            # fire found no brief to restore (the D5-A round's build review). Rewritten below with intent_ref; until
            # then the receipt holds no intent_ref, so the queue pins the step here (prepared_here), which restores it
            write_receipt(gd / "landing-ready.json", result)
            # D2-C: the saved intent to origin's per-branch ref, so any host's fire restores the brief. Best effort: the
            # branch is published already, and a receipt without intent_ref keeps the queue's pin here (prepared_here)
            if intent is not None:
                try:
                    published = publish_intent(wt, result)
                    if published:
                        result["intent_ref"] = published
                except (Refused, ValueError, OSError) as ex:
                    result["intent_unpublished"] = str(ex)[:400]
            write_receipt(gd / "landing-ready.json", result)
        signum = take_stop()
        if stopped is not None:
            raise Stopped("%s once published" % stopped) from stopped
        if signum is not None:
            raise Stopped("preparation stopped by signal %d once published" % signum)
        return result
    finally:
        marker.unlink(missing_ok=True)   # removed meanwhile (a died run's cleanup): the preparation stands
