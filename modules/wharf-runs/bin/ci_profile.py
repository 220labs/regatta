"""Audited workflow and setup profiles for the CI comparison (park-wakes-redo S45).

Verifies GitHub Actions `check-linux.yml` (PR `suite (<id>)`) and `check.yml` (scheduled `nightly-linux (<id>)`)
against a frozen table of audited Git blobs by path, file mode and SHA-256: no YAML or shell interpreter, no execution
of checked-out code, no network, and no trust from equality of unreviewed blobs.

Event-bound workflow provenance and checked-out setup inputs are verified independently:
- Scheduled `check.yml` runs bind both the workflow and the checkout to `run["head_sha"]` on `main`.
- Pull-request `check-linux.yml` runs execute the workflow from the event's merge commit, while `suite` checks out
  `run["head_sha"]`. S40's saved ended PR runs carry `pull_requests: []`, no Linux job's log prints a PR base or merge SHA, and
  GitHub mutates `pull_requests` with PR state. Provenance therefore always requires a captured 2-parent merge commit
  with ordered parents `(base, head)` whose commit timestamp does not postdate `run["created_at"]`. One head can have
  several such merges, so the caller also names `base_tip`, the base branch's tip read once the run existed: the base
  parent must be its ancestor, and an edit of the workflow between the two, dated up to the run, is Unknown.
- `run["pull_requests"]` holds the PR's present head and base SHA, not the run's, so neither is compared. A non-empty
  entry must name one PR, on `base_ref`. `pr_number` is compared only there: on an empty list it stays unproved.
- Both sides require the audited `actions/checkout@v4` revision observed in `Set up job` and pin the setup files that
  are the same for every id (`SETUP_PATHS`). A `.gitattributes` beside one of them, or a tracked name that Python would
  import in place of a module the setup uses, is refused. The `tests/check.sh --list-shards` scripts `share.sh linux`
  also runs are not read here: binding them is S46's.
- A job's labels and runner group say whether its runner is self-hosted, where both workflows export HOME, TMPDIR and
  GIT_CONFIG_GLOBAL; a pull request's seed step must agree. A pair whose two sides differ there is refused. The CPU
  architecture and the installed tool versions are not compared here: `ci_log` reads those from the job's log.

Production entry points (`verify_pr`, `verify_main`, `verify_pair`) are bound directly to immutable `PRODUCTION` and
never allow callers or fixtures to extend production trust.
"""
from __future__ import annotations

import contextlib
from dataclasses import dataclass
from datetime import datetime
import hashlib
import os
from pathlib import Path
import re
import subprocess
import time
from types import MappingProxyType
from typing import Mapping

PR_WORKFLOW, MAIN_WORKFLOW = ".github/workflows/check-linux.yml", ".github/workflows/check.yml"
SETUP_PATHS = (
    ".circleci/parts/check-linux.yml",
    ".gitattributes",
    ".github/ci/fetch-meter.sh",
    ".github/ci/linux-ids",
    ".github/ci/linux-tools.sh",
    ".github/ci/share.sh",
    ".github/workflows/check.yml",
    "modules/wharf/bin/quality",
    "modules/wharf/lib/qualitylib.py",
    "modules/wharf/settings/tools.json",
)
SETUP_DIRS = tuple(sorted({"/".join(p.split("/")[:n]) for p in SETUP_PATHS for n in range(1, p.count("/") + 1)}))
# Where the setup's Python looks before its standard library: the checkout's root (`python3 -c`, `python3 -`) and
# quality's own two folders. A tracked name there that is a standard module's (3.9 to 3.14), yaml's, websockets' or
# python_socks' (which websockets tries) would run instead. The rule is wider than that on purpose: any importable name
# that starts with `_` is refused (private modules differ by Python, and a tracked `__pycache__` can hold bytecode Python
# loads in place of the pinned source), and so is a listed name with no suffix, a plain file too.
IMPORT_DIRS = ("", "modules/wharf/bin", "modules/wharf/lib")
IMPORT_NAMES = frozenset("""
abc aifc annotationlib antigravity argparse array ast asynchat asyncio asyncore atexit audioop base64 bdb binascii
binhex bisect builtins bz2 cProfile calendar cgi cgitb chunk cmath cmd code codecs codeop collections colorsys
compileall compression concurrent configparser contextlib contextvars copy copyreg crypt csv ctypes curses dataclasses
datetime dbm decimal difflib dis distutils doctest email encodings ensurepip enum errno faulthandler fcntl filecmp
fileinput fnmatch formatter fractions ftplib functools gc genericpath getopt getpass gettext glob graphlib grp gzip
hashlib heapq hmac html http idlelib imaplib imghdr imp importlib inspect io ipaddress itertools json keyword lib2to3
linecache locale logging lzma mailbox mailcap marshal math mimetypes mmap modulefinder msilib msvcrt multiprocessing
netrc nis nntplib nt ntpath nturl2path numbers opcode operator optparse os ossaudiodev parser pathlib pdb pickle
pickletools pipes pkgutil platform plistlib poplib posix posixpath pprint profile pstats pty pwd py_compile pyclbr
pydoc pydoc_data pyexpat python_socks queue quopri random re readline reprlib resource rlcompleter runpy sched secrets select
selectors shelve shlex shutil signal site smtpd smtplib sndhdr socket socketserver spwd sqlite3 sre_compile
sre_constants sre_parse ssl stat statistics string stringprep struct subprocess sunau symbol symtable sys sysconfig
syslog tabnanny tarfile telnetlib tempfile termios textwrap this threading time timeit tkinter token tokenize tomllib
trace traceback tracemalloc tty turtle turtledemo types typing unicodedata unittest urllib uu uuid venv warnings wave
weakref webbrowser websockets winreg winsound wsgiref xdrlib xml xmlrpc yaml zipapp zipfile zipimport zlib zoneinfo
""".split())
IMPORT_SUFFIXES = (".py", ".pyc", ".so")
VALID_MODES = frozenset({"100644", "100755"})
CHECKOUT_ACTION, CHECKOUT_ACTION_SHA = "actions/checkout@v4", "11d5960a326750d5838078e36cf38b85af677262"
SHA40_RE, SHA256_RE = re.compile(r"^[0-9a-f]{40}$", re.ASCII), re.compile(r"^[0-9a-f]{64}$", re.ASCII)
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$", re.ASCII)
STAMP_RE = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$", re.ASCII)
GIT_TIMEOUT_S = 20


class Unknown(Exception):
    """Unproved or unreviewed CI workflow/setup state. Its text is a safe fixed reason."""


def _freeze(m: Mapping[str, str]) -> MappingProxyType:
    return MappingProxyType(dict(m))


def _pos_int(v: object) -> bool:
    return type(v) is int and v > 0


def _sha40(v: object, what: str) -> str:
    if isinstance(v, str) and SHA40_RE.fullmatch(v):
        return v
    raise Unknown("invalid %s SHA" % what)


def _utc_epoch(stamp: object) -> int:
    if isinstance(stamp, str) and STAMP_RE.fullmatch(stamp):
        with contextlib.suppress(ValueError, OverflowError):
            return int(datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%S%z").timestamp())
    raise Unknown("invalid run timestamp")


@dataclass(frozen=True)
class BlobPin:
    """One audited Git blob pinned by repo-relative path, regular file mode and SHA-256 of raw bytes."""

    path: str
    mode: str
    sha256: str

    def __post_init__(self) -> None:
        if not self.path or self.path.startswith("/") or ".." in self.path.split("/"):
            raise ValueError("invalid blob path: %r" % (self.path,))
        if self.mode not in VALID_MODES or not SHA256_RE.fullmatch(self.sha256):
            raise ValueError("invalid blob mode or digest")


@dataclass(frozen=True)
class WorkflowAudit:
    """Audited definition of one workflow side (`pr` or `main`)."""

    id: str
    side: str
    event: str
    workflow: BlobPin
    job_prefix: str
    checkout_action: str
    checkout_action_sha: str
    allow_seed: bool
    checkout_depth: int
    persist_credentials: bool
    checkout_step: str
    seed_step: str
    tools_step: str
    suite_step_fmt: str
    container: str
    working_directory: str
    shell_bookkeeping: tuple[str, ...]
    exports: Mapping[str, str]
    self_hosted_roots: Mapping[str, str]
    setup_group: str

    def __post_init__(self) -> None:
        if self.side not in ("pr", "main") or not SHA40_RE.fullmatch(self.checkout_action_sha):
            raise ValueError("invalid workflow side or action sha")
        if self.allow_seed != bool(self.seed_step):
            raise ValueError("seed_step must be set iff allow_seed is True")
        object.__setattr__(self, "exports", _freeze(self.exports))
        object.__setattr__(self, "self_hosted_roots", _freeze(self.self_hosted_roots))

    def suite_step(self, matrix_id: str) -> str:
        return self.suite_step_fmt.format(id=matrix_id)

    def effective_exports(self, matrix_id: str) -> MappingProxyType:
        return _freeze({k: v.format(id=matrix_id) for k, v in self.exports.items()})


@dataclass(frozen=True)
class SetupAudit:
    """Audited checked-out setup chain (`share.sh linux`, `linux-ids`, `linux-tools.sh`, `quality`, `tools.json`, `fetch-meter`)."""

    id: str
    group: str
    blobs: tuple[BlobPin, ...]
    tool_pins: Mapping[str, str]
    share_verb: str
    fetch_meter: bool

    def __post_init__(self) -> None:
        ordered = tuple(sorted(self.blobs, key=lambda b: b.path))
        if tuple(b.path for b in ordered) != SETUP_PATHS:
            raise ValueError("setup audit must pin exactly SETUP_PATHS")
        object.__setattr__(self, "blobs", ordered)
        object.__setattr__(self, "tool_pins", _freeze(self.tool_pins))


@dataclass(frozen=True)
class SideRecord:
    """Verified workflow provenance, setup blobs and job step identity for one side."""

    repository: str
    run_id: int
    run_number: int
    run_attempt: int
    job_id: int
    workflow: WorkflowAudit
    setup: SetupAudit
    workflow_rev: str
    provenance: str
    base_sha: str
    merge_sha: str
    checkout_rev: str
    job_name: str
    suite_step: str
    checkout_mode: str
    checkout_action_sha: str
    runner_lane: str
    exports: Mapping[str, str]


@dataclass(frozen=True)
class PairRecord:
    """Verified PR + scheduled main workflow pair and its exact workflow-level differences."""

    matrix_id: str
    pr: SideRecord
    main: SideRecord
    env_diffs: Mapping[str, tuple[str | None, str | None]]
    checkout_diffs: tuple[str, ...]


class GitRepo:
    """Read-only, network-disabled, replace-disabled Git object reader anchored to one local repository.

    `until`, a time.monotonic() time, bounds all its reads together; without it each has GIT_TIMEOUT_S alone. A git the
    kernel will not let go of outlasts either."""

    __slots__ = ("wt", "until", "_commits")   # no method can be replaced on an instance

    def __init__(self, wt: str | Path, until: float | None = None) -> None:
        if not isinstance(wt, (str, Path)):
            raise Unknown("not a local Git repository")
        raw = str(wt)
        if not raw or "\x00" in raw:
            raise Unknown("not a local Git repository")
        try:
            os.fsencode(raw)
            resolved = Path(wt).resolve(strict=True)
            dot = resolved / ".git"
            ok = dot.is_file() or (dot.is_dir() and (dot / "HEAD").is_file()) or (resolved / "HEAD").is_file()
        except (OSError, RuntimeError, ValueError):
            raise Unknown("not a local Git repository") from None
        if not ok:
            raise Unknown("not a local Git repository")
        self.wt, self.until = resolved, until
        self._commits: set[str] = set()

    def _git(self, *args: str, none_on: int | None = None) -> bytes | None:
        """git's stdout; None where it exits `none_on`, a code that is an answer to this read."""
        left = GIT_TIMEOUT_S if self.until is None else min(GIT_TIMEOUT_S, self.until - time.monotonic())
        if left <= 0:
            raise Unknown("out of time")
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="", GIT_NO_REPLACE_OBJECTS="1",
                   GIT_GRAFT_FILE=os.devnull,
                   GIT_CEILING_DIRECTORIES=str(self.wt.parent))
        try:
            p = subprocess.run(("git", "-C", str(self.wt), "--no-replace-objects", "--literal-pathspecs", *args),
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               timeout=left, env=env)
        except (OSError, subprocess.TimeoutExpired) as x:
            late = isinstance(x, subprocess.TimeoutExpired) and left < GIT_TIMEOUT_S
            raise Unknown("out of time" if late else "local Git read failed") from None
        if none_on is not None and p.returncode == none_on:
            return None
        if p.returncode:
            raise Unknown("local Git object missing or unreadable")
        return p.stdout

    def _ascii(self, *args: str) -> str:
        try:
            return self._git(*args).decode("ascii", "strict").strip()
        except UnicodeDecodeError:
            raise Unknown("local Git metadata did not decode") from None

    def _require_commit(self, rev: object, what: str = "commit") -> str:
        sha = _sha40(rev, what)
        if sha not in self._commits:
            if self._ascii("cat-file", "-t", sha) != "commit":
                raise Unknown("revision is not a commit")
            self._commits.add(sha)
        return sha

    def names(self, rev: str, folder: str) -> tuple[str, ...]:
        """The names tracked directly in `folder` ("" is the root) at `rev`; none where there is no such folder."""
        rev = self._require_commit(rev)
        out = self._git("ls-tree", "--full-tree", "--name-only", "-z", rev, *(("--", folder + "/") if folder else ()))
        return tuple(n.decode("utf-8", "replace").rsplit("/", 1)[-1] for n in out.split(b"\x00") if n)

    def read(self, rev: str, path: str) -> tuple[str, bytes]:
        """The mode and the bytes of the regular file `path` at `rev`."""
        rev = self._require_commit(rev)
        if not path or path.startswith("/") or ".." in path.split("/"):
            raise Unknown("invalid tree path")
        parts = [p for p in self._git("ls-tree", "--full-tree", "-z", rev, "--", path).split(b"\x00") if p]
        if len(parts) != 1 or b"\t" not in parts[0]:
            raise Unknown("required setup path missing in Git tree")
        meta, raw_path = parts[0].split(b"\t", 1)
        try:
            fields, got_path = meta.decode("ascii", "strict").split(" "), raw_path.decode("utf-8", "strict")
        except UnicodeDecodeError:
            raise Unknown("required setup path metadata did not decode") from None
        if len(fields) != 3 or fields[1] != "blob" or got_path != path:
            raise Unknown("required setup path is not a regular blob")
        mode, oid = fields[0], fields[2]
        if mode not in VALID_MODES or not SHA40_RE.fullmatch(oid):
            raise Unknown("required setup path has unreviewed mode")
        return mode, self._git("cat-file", "blob", oid)

    def blob(self, rev: str, path: str) -> tuple[str, str]:
        mode, raw = self.read(rev, path)
        return mode, hashlib.sha256(raw).hexdigest()

    def line(self, tip: str) -> tuple[str, ...]:
        """`tip` and its first parents, the newest first: the one line a branch moved along."""
        out = self._ascii("rev-list", "--first-parent", self._require_commit(tip, "tip")).split()
        if not out or out[0] != tip or not all(SHA40_RE.fullmatch(sha) for sha in out):
            raise Unknown("commit history did not read")
        return tuple(out)

    def parents(self, rev: str) -> tuple[str, ...]:
        rev = self._require_commit(rev)
        toks = self._ascii("rev-list", "--parents", "-n", "1", rev).split()
        if not toks or toks[0] != rev or not all(SHA40_RE.fullmatch(t) for t in toks):
            raise Unknown("commit parents did not read")
        return tuple(toks[1:])

    def merge_bases(self, a: str, b: str) -> tuple[str, ...]:
        a_sha, b_sha = self._require_commit(a, "base"), self._require_commit(b, "head")
        raw = self._git("merge-base", "--all", a_sha, b_sha, none_on=1)
        if raw is None:
            raise Unknown("commits have no merge base")
        out = raw.decode("ascii", "replace").split()
        if not out or not all(SHA40_RE.fullmatch(t) for t in out):
            raise Unknown("merge base did not read")
        return tuple(out)

    def edit_times(self, old: str, new: str, path: str) -> tuple[int, ...]:
        """The commit times of every edit of `path` in `old..new`, a side branch's too; `old` must be `new`'s ancestor."""
        old, new = self._require_commit(old, "base"), self._require_commit(new, "base tip")
        if self._git("merge-base", "--is-ancestor", old, new, none_on=1) is None:
            raise Unknown("merge commit base parent is not on the base branch")
        rows = [row.split() for row in
                self._ascii("rev-list", "--timestamp", "--full-history", old + ".." + new, "--", path).splitlines()]
        if not all(len(row) == 2 and row[0].isdigit() for row in rows):
            raise Unknown("base branch history did not read")
        return tuple(int(row[0]) for row in rows)

    def commit_time(self, rev: str) -> int:
        raw = self._ascii("show", "-s", "--no-show-signature", "--format=%ct", self._require_commit(rev))
        if not raw.isdigit():
            raise Unknown("commit timestamp did not read")
        return int(raw)


def _check_run(run: object, slug: str | None) -> tuple[str, str]:
    if not isinstance(run, dict) or not all(_pos_int(run.get(k)) for k in ("id", "run_number", "run_attempt")):
        raise Unknown("run metadata lacks valid id, run_number or run_attempt")
    repo = run["repository"].get("full_name") if isinstance(run.get("repository"), dict) else None
    head_repo = run["head_repository"].get("full_name") if isinstance(run.get("head_repository"), dict) else None
    if not isinstance(repo, str) or not repo or repo != head_repo:
        raise Unknown("run is from a fork or missing repository identity")
    if slug is not None and repo != slug:
        raise Unknown("run repository does not match expected slug")
    return repo, _sha40(run.get("head_sha"), "run head")


def _check_pr_metadata(run: dict, base_ref: str, pr_number: int | None) -> None:
    """Refuse non-empty `pull_requests` metadata that names another PR, several, or another base branch.

    Its head and base SHA are the PR's at the time of the read, not the run's, so the merge commit alone binds those."""
    prs = run.get("pull_requests")
    if prs is None:
        return
    if not isinstance(prs, list):
        raise Unknown("run pull_requests metadata is malformed")
    numbers: set[int] = set()
    for item in prs:
        if not isinstance(item, dict) or not _pos_int(item.get("number")):
            raise Unknown("run pull_requests entry is malformed")
        base = item["base"] if isinstance(item.get("base"), dict) else {}
        if base.get("ref") != base_ref:
            raise Unknown("run pull_requests entry does not match base ref")
        numbers.add(item["number"])
    if len(numbers) > 1:
        raise Unknown("run pull_requests metadata is ambiguous")
    if numbers and pr_number is not None and pr_number not in numbers:
        raise Unknown("run pull_requests does not match PR number")


def _runner_lane(job: dict) -> str:
    """`ci_log`'s rule for the labels and the runner group, in its words: they must tell the same story."""
    labels, group = job.get("labels"), job.get("runner_group_name")
    if not isinstance(labels, list) or not all(isinstance(x, str) for x in labels):
        raise Unknown("job runner labels did not read")
    own, hosted = any(x.lower() == "self-hosted" for x in labels), group == "GitHub Actions"
    if own == hosted or not isinstance(group, str):
        raise Unknown("job runner lane is not recognised")
    return "self-hosted" if own else "hosted"


def _reader(reader: object) -> GitRepo:
    """Only a real GitRepo reads for a table: any other object could answer with the pins themselves."""
    return reader if type(reader) is GitRepo else GitRepo(reader)  # type: ignore[arg-type]


def _step_ok(st: dict, name: str, conclusions: tuple[str, ...] = ("success",)) -> bool:
    return st.get("name") == name and st.get("status") == "completed" and st.get("conclusion") in conclusions


def _verify_job_steps(audit: WorkflowAudit, run: dict, job: object, matrix_id: str,
                      checkout_action_sha: str | None) -> tuple[str, str]:
    if not isinstance(job, dict) or job.get("name") != "%s%s)" % (audit.job_prefix, matrix_id):
        raise Unknown("job name does not match audited workflow")
    if job.get("status") != "completed" or job.get("conclusion") not in ("success", "failure"):
        raise Unknown("job did not reach a completed pass or failure")
    if job.get("head_sha") != run["head_sha"] or not _pos_int(job.get("id")) or job.get("run_id") != run["id"]:
        raise Unknown("job identity does not match run")
    if not _pos_int(job.get("run_attempt")) or job["run_attempt"] != run["run_attempt"]:
        raise Unknown("job attempt does not match run")
    steps = job.get("steps")
    if not isinstance(steps, list) or len(steps) < 5:
        raise Unknown("job steps are missing or incomplete")
    prev = 0
    for st in steps:
        if not isinstance(st, dict) or not _pos_int(st.get("number")) or st["number"] <= prev:
            raise Unknown("job step numbering is malformed")
        prev = st["number"]
    if not _step_ok(steps[0], "Set up job") or not _step_ok(steps[-1], "Complete job"):
        raise Unknown("job bookend step did not succeed")
    body, post_name, has_post = list(steps[1:-1]), "Post " + audit.checkout_step, False
    if body and body[-1].get("name") == post_name:
        if not _step_ok(body.pop(), post_name):
            raise Unknown("post-checkout step did not succeed")
        has_post = True
    want_suite = audit.suite_step(matrix_id)
    expected = ([audit.seed_step] if audit.allow_seed else []) + [audit.checkout_step, audit.tools_step, want_suite]
    if [s.get("name") for s in body] != expected:
        raise Unknown("job steps do not match audited step sequence")
    if audit.allow_seed:
        seed_st, co_st, tools_st, suite_st = body
        # The audited step runs `if: runner.environment == 'self-hosted'`, so its outcome names the lane too.
        if not _step_ok(seed_st, audit.seed_step, ("success" if _runner_lane(job) == "self-hosted" else "skipped",)):
            raise Unknown("seed step outcome does not match the runner lane")
        if _step_ok(seed_st, audit.seed_step) and _step_ok(co_st, audit.checkout_step, ("skipped",)) and not has_post:
            co_mode = "seed"
        elif _step_ok(co_st, audit.checkout_step) and has_post:
            co_mode = "action"
        else:
            raise Unknown("checkout step outcomes do not match audited workflow")
    else:
        co_st, tools_st, suite_st = body
        if not (_step_ok(co_st, audit.checkout_step) and has_post):
            raise Unknown("checkout step did not succeed")
        co_mode = "action"
    if not _step_ok(tools_st, audit.tools_step):
        raise Unknown("tools setup step did not succeed")
    if not _step_ok(suite_st, want_suite, (job["conclusion"],)):
        raise Unknown("suite step outcome does not match job conclusion")
    if not isinstance(checkout_action_sha, str) or checkout_action_sha != audit.checkout_action_sha:
        raise Unknown("checkout action revision is missing or not audited")
    return co_mode, checkout_action_sha


class ProfileTable:
    """Immutable audited table of workflow and setup profiles. Separate instances never extend PRODUCTION."""

    def __init__(self, workflows: tuple[WorkflowAudit, ...], setups: tuple[SetupAudit, ...]) -> None:
        wf_map: dict[tuple[str, str, str, str], WorkflowAudit] = {}
        for wf in workflows:
            key = (wf.side, wf.workflow.path, wf.workflow.mode, wf.workflow.sha256)
            if key in wf_map:
                raise ValueError("duplicate workflow pin: %r" % (key,))
            wf_map[key] = wf
        setup_map: dict[tuple[BlobPin, ...], SetupAudit] = {}
        for st in setups:
            if st.blobs in setup_map:
                raise ValueError("duplicate setup pin: %r" % (st.id,))
            setup_map[st.blobs] = st
        object.__setattr__(self, "_workflows", MappingProxyType(wf_map))
        object.__setattr__(self, "_setups", MappingProxyType(setup_map))

    def __setattr__(self, name: str, value: object) -> None:
        raise TypeError("ProfileTable is immutable")

    def __delattr__(self, name: str) -> None:
        raise TypeError("ProfileTable is immutable")

    def _verify_setup(self, reader: GitRepo, rev: str, want_group: str) -> SetupAudit:
        setup = self._setups.get(tuple(BlobPin(p, *reader.blob(rev, p)) for p in SETUP_PATHS))
        if setup is None:
            raise Unknown("checked-out setup inputs are not audited")
        if setup.group != want_group:
            raise Unknown("checked-out setup profile is incompatible with workflow")
        if any(".gitattributes" in reader.names(rev, d) for d in SETUP_DIRS):
            raise Unknown("checked-out setup has unaudited Git attributes")
        for d in IMPORT_DIRS:
            # A folder or an importable file; `qualitylib/` or `qualitylib.so` would win over the pinned qualitylib.py.
            stems = {n.split(".", 1)[0] for n in reader.names(rev, d)
                     if n != "qualitylib.py" and ("." not in n or n.endswith(IMPORT_SUFFIXES))}
            if any(stem in IMPORT_NAMES or stem == "qualitylib" or stem.startswith("_") for stem in stems):
                raise Unknown("a tracked name shadows a module the setup imports")
        return setup

    def verify_pr(self, reader: object, run: dict, job: dict, matrix_id: str, *, slug: str | None = None,
                  pr_number: int | None = None, base_ref: str = "main", captured_base: str | None = None,
                  captured_merge: str | None = None, base_tip: str | None = None,
                  checkout_action_sha: str | None = None) -> SideRecord:
        """Verify a PR `check-linux.yml` suite job: merge-commit workflow provenance, checkout setup and steps.

        `base_tip` is `base_ref`'s tip as the caller read it after the run was created; an older one hides later edits."""
        if not isinstance(matrix_id, str) or not ID_RE.fullmatch(matrix_id):
            raise Unknown("invalid matrix id")
        if pr_number is not None and not _pos_int(pr_number):
            raise Unknown("invalid PR number")
        repo, head_sha = _check_run(run, slug)
        if run.get("event") != "pull_request" or run.get("path") != PR_WORKFLOW:
            raise Unknown("PR run does not match audited check-linux workflow")
        r = _reader(reader)
        _check_pr_metadata(run, base_ref, pr_number)
        if captured_base is not None:
            captured_base = _sha40(captured_base, "captured base")
        if captured_merge is None:
            raise Unknown("PR workflow provenance requires a bound merge commit")
        if base_tip is None:
            raise Unknown("PR workflow provenance requires the base branch tip")
        captured_merge = _sha40(captured_merge, "captured merge")
        parents = r.parents(captured_merge)
        if len(parents) != 2 or parents[1] != head_sha:
            raise Unknown("merge commit parents do not bind run head")
        base_sha = parents[0]
        if captured_base is not None and base_sha != captured_base:
            raise Unknown("merge commit base parent conflicts with captured base")
        created = _utc_epoch(run.get("created_at"))
        if r.commit_time(captured_merge) > created:
            raise Unknown("merge commit postdates the run")
        if any(t <= created for t in r.edit_times(base_sha, base_tip, PR_WORKFLOW)):
            raise Unknown("the base branch edited the workflow between this merge and the run")
        mode, digest = r.blob(captured_merge, PR_WORKFLOW)
        audit = self._workflows.get(("pr", PR_WORKFLOW, mode, digest))
        if audit is None:
            raise Unknown("PR workflow at merge commit is not audited")
        setup = self._verify_setup(r, head_sha, audit.setup_group)
        co_mode, action_sha = _verify_job_steps(audit, run, job, matrix_id, checkout_action_sha)
        return SideRecord(repo, run["id"], run["run_number"], run["run_attempt"], job["id"], audit, setup,
                          captured_merge, "merge-commit", base_sha, captured_merge, head_sha,
                          job["name"], audit.suite_step(matrix_id), co_mode, action_sha,
                          _runner_lane(job), audit.effective_exports(matrix_id))

    def verify_main(self, reader: object, run: dict, job: dict, matrix_id: str, *, slug: str | None = None,
                    base_ref: str = "main", checkout_action_sha: str | None = None) -> SideRecord:
        """Verify a scheduled `check.yml` `nightly-linux` job: workflow, checkout setup and step identity."""
        if not isinstance(matrix_id, str) or not ID_RE.fullmatch(matrix_id):
            raise Unknown("invalid matrix id")
        repo, head_sha = _check_run(run, slug)
        if run.get("event") != "schedule" or run.get("path") != MAIN_WORKFLOW or run.get("head_branch") != base_ref:
            raise Unknown("main run does not match audited scheduled check workflow")
        r = _reader(reader)
        mode, digest = r.blob(head_sha, MAIN_WORKFLOW)
        audit = self._workflows.get(("main", MAIN_WORKFLOW, mode, digest))
        if audit is None:
            raise Unknown("main workflow is not audited")
        setup = self._verify_setup(r, head_sha, audit.setup_group)
        co_mode, action_sha = _verify_job_steps(audit, run, job, matrix_id, checkout_action_sha)
        return SideRecord(repo, run["id"], run["run_number"], run["run_attempt"], job["id"], audit, setup,
                          head_sha, "main-head", "", "", head_sha,
                          job["name"], audit.suite_step(matrix_id), co_mode, action_sha,
                          _runner_lane(job), audit.effective_exports(matrix_id))

    def verify_pair(self, reader: object, pr_run: dict, pr_job: dict, main_run: dict, main_job: dict, matrix_id: str, *,
                    slug: str | None = None, pr_number: int | None = None, base_ref: str = "main",
                    captured_base: str | None = None, captured_merge: str | None = None,
                    base_tip: str | None = None, pr_action_sha: str | None = None, main_action_sha: str | None = None) -> PairRecord:
        """Verify an audited PR + scheduled main job pair and report its exact workflow-level differences."""
        reader = _reader(reader)
        pr = self.verify_pr(reader, pr_run, pr_job, matrix_id, slug=slug, pr_number=pr_number, base_ref=base_ref,
                            captured_base=captured_base, captured_merge=captured_merge, base_tip=base_tip,
                            checkout_action_sha=pr_action_sha)
        main = self.verify_main(reader, main_run, main_job, matrix_id, slug=slug, base_ref=base_ref,
                                checkout_action_sha=main_action_sha)
        if pr.repository != main.repository:
            raise Unknown("PR and main runs are from different repositories")
        if pr.runner_lane != main.runner_lane:
            raise Unknown("PR and main runner lanes do not match")
        pw, mw, ps, ms = pr.workflow, main.workflow, pr.setup, main.setup
        if (pw.container != mw.container or pw.working_directory != mw.working_directory
                or dict(pw.self_hosted_roots) != dict(mw.self_hosted_roots)
                or pw.checkout_action != mw.checkout_action or pw.checkout_action_sha != mw.checkout_action_sha
                or ps.group != ms.group or ps.share_verb != ms.share_verb or ps.fetch_meter != ms.fetch_meter
                or dict(ps.tool_pins) != dict(ms.tool_pins)):
            raise Unknown("PR and main execution contexts do not match")
        keys = sorted(set(pr.exports) | set(main.exports))
        diffs = {k: (pr.exports.get(k), main.exports.get(k)) for k in keys if pr.exports.get(k) != main.exports.get(k)}
        co_diffs = tuple(name for name, differs in (
            ("checkout-depth", pw.checkout_depth != mw.checkout_depth),
            ("persist-credentials", pw.persist_credentials != mw.persist_credentials),
            ("seed-or-branch", pw.allow_seed != mw.allow_seed),
        ) if differs)
        return PairRecord(matrix_id=matrix_id, pr=pr, main=main, env_diffs=MappingProxyType(diffs),
                          checkout_diffs=co_diffs)


# --- Audited production table (real check-linux.yml + check.yml + setup chain, audited 2026-12-26) --------------------
_SELF_HOSTED_ROOTS = _freeze({"HOME": "runner-temp-home", "TMPDIR": "runner-temp-tmp",
                              "GIT_CONFIG_GLOBAL": "runner-temp-gitconfig", "PATH": "linux-path-file"})

PRODUCTION = ProfileTable(
    workflows=(
        WorkflowAudit(
            id="pr-check-linux-v1", side="pr", event="pull_request",
            workflow=BlobPin(PR_WORKFLOW, "100644", "73e936c1a0b62f0e3de3a62f4d671c2b23fc338eff4b51303a7caf5d301d69a7"),
            job_prefix="suite (", checkout_action=CHECKOUT_ACTION, checkout_action_sha=CHECKOUT_ACTION_SHA,
            allow_seed=True, checkout_depth=0, persist_credentials=False,
            checkout_step="Run actions/checkout@v4", seed_step="seed the checkout",
            tools_step="the twin's runner's tools", suite_step_fmt="the suite",
            container="", working_directory="", shell_bookkeeping=("rc=0;", "d=.github/ci"),
            exports={"LINUX_TOOLS": "1"}, self_hosted_roots=_SELF_HOSTED_ROOTS, setup_group="linux-setup-v1",
        ),
        WorkflowAudit(
            id="nightly-check-v1", side="main", event="schedule",
            workflow=BlobPin(MAIN_WORKFLOW, "100644", "a4b0b0df635bdf3b3229d7b7ba3a9613d24857bbe2094269847821d4407f00a6"),
            job_prefix="nightly-linux (", checkout_action=CHECKOUT_ACTION, checkout_action_sha=CHECKOUT_ACTION_SHA,
            allow_seed=False, checkout_depth=1, persist_credentials=True,
            checkout_step="Run actions/checkout@v4", seed_step="",
            tools_step="the runner's tools", suite_step_fmt="nightly {id}",
            container="", working_directory="", shell_bookkeeping=("rc=0;", "jh"),
            exports={"ID": "{id}"}, self_hosted_roots=_SELF_HOSTED_ROOTS, setup_group="linux-setup-v1",
        ),
    ),
    setups=(
        SetupAudit(
            id="linux-setup-v1", group="linux-setup-v1",
            blobs=(
                BlobPin(".circleci/parts/check-linux.yml", "100644", "ad7e54cac696f69bd63ed4d1c9dd9e994dc6279a1cc5f1449d37e401ac075259"),
                BlobPin(".gitattributes", "100644", "614165952b2a3c5d475f6ebd1233f2130b6ad72ad2ed5fba705f076da9409c00"),
                BlobPin(".github/ci/fetch-meter.sh", "100755", "3b0b7d72290a0877bb5120913ef354457a15d37095078eb31c1f981b5ec4537c"),
                BlobPin(".github/ci/linux-ids", "100644", "b7e059fd51e24ee82d32f6646faa3602bdcdc71ae26e201291abafa980645009"),
                BlobPin(".github/ci/linux-tools.sh", "100755", "41156058b0e7f06f4bf0babf3cbb07cdf1f54667992224a9f09655ce50120c12"),
                BlobPin(".github/ci/share.sh", "100755", "a3374b23af00b6d79007aec57d25adaad20370c1682a59797bfcbe17014a65f4"),
                BlobPin(".github/workflows/check.yml", "100644", "a4b0b0df635bdf3b3229d7b7ba3a9613d24857bbe2094269847821d4407f00a6"),
                BlobPin("modules/wharf/bin/quality", "100755", "f38c2084be2d1de1388a5a3879e1658372287c18dcd760403090365d4c97600c"),
                BlobPin("modules/wharf/lib/qualitylib.py", "100644", "614d44747439f6a6e4a525722c4a4f28eea624a6b6e7a88250077d85766e9dda"),
                BlobPin("modules/wharf/settings/tools.json", "100644", "f12712a01fa9af0caa3dd40acfacbe0db6de70f9a1a29c959d518dbe5cde518c"),
            ),
            tool_pins={"claude_cli": "2.1.302", "node_major": "22", "ruff": "0.17.3",
                       "shellcheck": "0.11.0", "websockets": "15.0.1"},
            share_verb="share.sh linux", fetch_meter=True,
        ),
    ),
)

verify_pr = PRODUCTION.verify_pr
verify_main = PRODUCTION.verify_main
verify_pair = PRODUCTION.verify_pair
