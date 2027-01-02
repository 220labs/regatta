"""Vendor build turns. The launcher owns network steps and the dispatch record;
the CLI owns one conversation. Both vendors share the same launch/review loop.

No Claude process here. Every fire, including a typed model, meets the same
origin and scope gates; every turn and every review repeats them.
"""
import json
import contextlib
import collections
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))
import core_path
core_path.require()
import common
import session_lineage
import shared_builders
import buildercoin
import holdcode
import agybuild
import briefdocs
import buildend
import renderrelay
import ghgate
import vendorbox   # the core's launcher: both builders' turns compose their box through it (one-sandbox S2)
from harness_adapters import codex

MESSAGE_CAP = agybuild.MESSAGE_CAP
MODEL = "gpt-6.1-sol"  # compatibility for old readers; model_for queries vendor.build
CLIS = {"codex": "codex", "antigravity": "agy"}


def _shared_builders_refusal(wt):
    return shared_builders.refusal(common, wt)


def model_for(cli):
    # A model query probes no login or limits; the turn's role selection does that once.
    return resolve_role("vendor.build", cli, inspect_only=True)["model"]


def resolve_role(site, builder_provider, wt=None, *, inspect_only=False, builder_shape=None):
    """The gate's ordering with this host's declared CLIs and live limits. Vendor builders stay
    Claude-free. A same-provider review/rebuild may retain the builder's actual selected shape.
    """
    if wt is None and not inspect_only:
        # a login pick, a scope fence and agy's identity read the worktree's repo: the launcher's cwd is none of them
        raise Refused("resolve_role(%s): a live resolve needs the worktree" % site)
    if not inspect_only and (why_shared := _shared_builders_refusal(wt)):
        raise HostNotReady(why_shared)
    gate = buildercoin.role_gate()
    features = set() if inspect_only else features_here()
    refused = {}
    def installed(provider):
        if inspect_only or provider == builder_provider:
            # the builder's own CLI is proven by its build's pre-flight; a feature line the host lost since is never
            # read again (vendorreview.ready's check_feature), or a finished build would meet a refusal it never met
            return provider == builder_provider
        if provider not in CLIS or CLIS[provider] not in features:
            return False
        binary = agybuild.agy.exe() if provider == "antigravity" else codex._bin()
        return bool(binary and shutil.which(binary))
    def eligible(provider):
        try:
            with login_env(provider, wt):
                limits_gate(provider, wt)
            return True
        except Refused as ex:
            refused[provider] = ex
            return False
    try:
        row = gate.resolve_role(site, builder_provider, table=gate.module_table("wharf-runs", HERE.parent),
                                installed=installed, limits=(lambda p: True) if inspect_only else eligible)
    except gate.GateError as ex:
        who = builder_provider
        if who not in refused:
            # the builder's own shape is off, so never judged: the other provider's refusal is judged in its place, a
            # wait first (a Codex limit comes as a LoginRefused, whose words the branches below read)
            who = next((p for p, r in refused.items() if isinstance(r, LimitStop)), next(iter(refused), None))
        own = refused.get(who)
        if isinstance(ex, gate.GateOff) and isinstance(own, LimitStop):
            # nothing else could take the role and the provider that would is spent, unsure or not ready here:
            # that wait (its class kept: the run ends `limit`, the build kept), never a hold for a person
            raise own
        if isinstance(ex, gate.GateOff) and own is not None:
            # that provider's plain refusal, judged as vendorreview.refuse judges a pre-flight's (main's road): the
            # owner's could-not-tell waits, a host fault waits for another host, the rest a person settles
            words = str(own)
            if owner_unsure(words):
                raise OwnerUnsure(words) from own
            if host_not_ready(words):
                raise HostNotReady("%s: %s not ready on this host: %s" % (site, who, words)) from own
            raise Held(words if words.startswith("held") else "held: %s: %s" % (site, words)) from own
        if not isinstance(ex, gate.GateOff) and not inspect_only:
            # a table that does not read here is this host's fault: another host takes the build, kept
            raise HostNotReady("%s: the role table does not read on this host: %s" % (site, ex)) from ex
        raise Held(str(ex)) from ex
    if row is None:
        raise Held("%s is off" % site)
    if row["fallback"] == "same" and builder_shape:
        row.update({k: builder_shape[k] for k in ("model", "effort") if k in builder_shape})
    return row


def review_role(cli, wt, builder_model, state, landing=False):
    """Resolve and record the same reviewer shape for a full or narrow round. A landing round's reviewer is the vendor
    wharf-runs/landing-reviewer named (CLI, its launcher's model): never another one, and its pre-flight judged its
    limits. It built nothing, so the role says no more of who wrote the change than a standalone review's does."""
    if landing:
        row = dict(resolve_role("vendor.review", cli, inspect_only=True), model=builder_model, fallback="unknown")
    else:
        # no BUILDER_MODEL: the review row's own model stands, on the builder's CLI too
        row = resolve_role("vendor.review", cli, wt, builder_shape={"model": builder_model} if builder_model else None)
    state["review_role"] = row
    if row["provider"] != cli:
        state["review_model"] = row["model"]
    return row


def role_prompt(row, prompt):
    role = row["site"].removeprefix("vendor.")
    if role not in ("build", "review", "redesign-judge", "rebuild", "design-pass"):
        raise Refused("unknown vendor role %s" % role)
    instructions = (HERE.parent / "prompts" / (role + ".md")).read_text()
    # judging roles alone: a prefer-same role (rebuild, build) on its own vendor is the preferred choice, never a fallback
    stranger = ("Same-vendor fallback: you did not write this; judge it as a stranger would.\n"
                if row["fallback"] == "same" and role in ("review", "redesign-judge", "design-pass") else "")
    # Keep the session's name on the first line (agy's conversation title).
    first, sep, rest = prompt.partition("\n")
    return first + "\n\n" + instructions + "\n" + stranger + "\n" + (rest if sep else "")


def role_receipt(row: dict, result: "dict | None", effort: str) -> dict:
    """Role metadata recorded for a role turn or its continuation (agy's sent model id and lowered effort)."""
    model = agybuild.agy.model_for(row["model"], effort) if row["provider"] == "antigravity" else row["model"]
    return dict(row, model=model, effort=(result or {}).get("effort") or effort)


def role_turn(row, wt, prompt, **kwargs):
    """One fresh CLI process per role turn. Never accepts a builder's conversation id."""
    if kwargs.get("conversation"):
        raise Refused("a role turn always starts a fresh conversation")
    kwargs.update(model=row["model"], conversation=None)
    kwargs.setdefault("effort", row["effort"])
    result = turn(row["provider"], wt, role_prompt(row, prompt), **kwargs)
    result["role"] = role_receipt(row, result, kwargs["effort"])
    return result


def lineage_into(env, cli, conversation):
    """A builder's merge run's launcher, put in ENV's DISPATCH_LAUNCHED_BY: its own CLI's CONVERSATION when known (the
    Claude merge road has none of its own), else the caller dispatch carried (this process's), else nothing set.
    Returns that conversation's launcher, or None, for which vendorlib.turn's child keeps the carried caller."""
    launcher = session_lineage.launched_by(common, cli, conversation) if conversation and cli != "claude" else None
    carried = os.environ.get("DISPATCH_LAUNCHED_BY") if launcher is None else launcher
    if carried is not None:
        env["DISPATCH_LAUNCHED_BY"] = carried
    return launcher


def prompt_cap(cli):
    """CLI's input cap as remedy.chars_cap's pair (LIMIT, fits): fence's text limit on a prompt's UTF-8 bytes (every
    vendor turn), and for agy its limit on the message the prompt is sent in (agybuild.message_of). An over-cap prompt
    is a turn that fails with nothing sent, so a merge judge's prompt is held to it before it is asked (queue-no-eat
    S14, fix round 2). LIMIT bounds a fitting prompt's characters: no character takes less than a byte."""
    def measure(prompt):
        raw = len(prompt.encode("utf-8"))
        return max(raw, len(agybuild.message_of(prompt).encode("utf-8"))) if cli == "antigravity" else raw

    def fits(prompt):
        return measure(prompt) <= MESSAGE_CAP
    fits.measure = measure   # remedy's refusal reports the same encoded size this cap judges
    return MESSAGE_CAP, fits


# A git conflict marker line: seven `<` or `>` then a space or the line's end. Never a bare `=======`, which a setext
# heading, an RST rule or unittest's separator also is (one Markdown file refused every vendor snapshot). The one
# definition: run-vendor's commit refusal and vendorcheckpoint's snapshot refusal both read it.
CONFLICT_RE = re.compile(rb"^(?:<{7}|>{7})(?: |\r?$)", re.M)


class Refused(RuntimeError):
    pass


class TurnSilent(Refused):
    """A silent Antigravity turn, retried by the ordinary failed-vendor road."""


class LoginRefused(Refused):
    """The selected login cannot start; an optional vendor pre-flight may fall back."""


class Held(Refused):
    """A stop no Claude retry may answer: the fence, an origin marker, a builder's own hold. A class, never a word
    in the text: git's stderr names the branch, and a branch may hold any word (the landing review, item 11)."""


class Lasting(Held):
    """A hold over what is committed on the branch: another start would meet it again, so no retry settles it."""


class Tainted(Held):
    """A held turn after which the launcher must not run git in the worktree again (a push would run a planted
    pre-push hook, or carry a reviewer's commit): agybuild.Held."""


class NoVendor(Held):
    """A Claude build's role turn that no vendor took: PROMPT is what its session asks a fresh Claude agent."""
    def __init__(self, why: object, prompt: str) -> None:
        super().__init__(str(why))
        self.prompt = prompt


class LimitStop(Held):
    """A usage limit stopped the turn (account-drain S5, R16): a Codex fire's own reading before its first turn
    (codex_limits), Antigravity's limits gate where the login's own reading
    says spent (agybuild.LimitsSpent: a ceiling or cooldown judge() refuses; the builder's own unknown reading, or the
    owner's fence refusing, stays a plain Held a person reads; the owner's fence unable to say is OwnerUnsure below) or the vendor's own words for a spent plan (LIMIT_RE).
    A Held, so every road that keeps a hold keeps it; run-vendor's end reads it as `limit`, and the queue puts the
    build back with its work kept (dispatch-queue's vendor_end_op), as a Claude build stopped on a limit is."""


class OwnerUnsure(LimitStop):
    """The owner's fence could not say whether this build may go on (agybuild.LimitsHeld whose words are the owner's
    unknowns: `owner's fence: ... limits unknown ...` or `owner routing verdict unavailable`), met after the pre-flight
    passed: a could-not-tell answer, never a refusal, and the same wait dispatch makes of the pre-flight's form
    (`wait:vendor-owner-unsure`). A LimitStop so every road that stops a build on a limit keeps its work: run-vendor's
    end reads it as `limit` and the queue puts the build back with a snapshot, the host skipping it the hour, instead
    of parking it for the owner as a plain Held (2026-12-19: a build parked `other` on the unavailable verdict)."""
    transient = {"kind": "routing", "service": "antigravity"}   # holdcode.transient_evidence


# agybuild.LimitsHeld's words of the owner's unknowns. The builder's own faults (`own login: limits unknown ...`) and the
# owner's refusals (a verdict's reason, `the running build's login is no longer authorized`) are no match, as dispatch's
# owner_unsure reads the pre-flight's form
OWNER_UNSURE_RE = re.compile(r"owner's fence: .*limits unknown|(?:^|: )owner routing verdict unavailable")


def owner_unsure(text):
    """True when TEXT, a LimitsHeld's words, is the owner's fence unable to say (OWNER_UNSURE_RE)."""
    return bool(OWNER_UNSURE_RE.search(str(text or "")))


def limits_held(ex):
    """The vendor-side stop for agybuild.LimitsHeld EX: OwnerUnsure where the owner could not say, else a plain Held a
    person reads."""
    return (OwnerUnsure if owner_unsure(ex) else Held)(str(ex))


class HostNotReady(LimitStop):
    """The reviewer selected for a finished build is not ready HERE (a signed-out login, a pre-flight that fails on
    this host; a missing CLI or feature line now falls back at selection, resolve_role): a fault of the host, never of
    the build. It rides the limit road, so the
    run ends `limit`, the queue puts the build back with its work kept and this host skips it the hour while any other
    host takes it at once, instead of parking it for a person (the queue-root-cause-s3 stall, 2026-12-19). Only the
    words host_not_ready() accepts: a fence's `held`, the builder's own unknown limits and a refused same-login pick stay
    a plain Held a person reads, and the owner's unknowns are OwnerUnsure."""


class GithubLimit(LimitStop):
    """GitHub's hourly limit refused `build-review prepare`'s read of the PR hold and its reset was not reached in time
    (exit 75; logbook #6223): no fault of the build or this host. It rides the limit road, but every host waits, since
    they share the account: until RESET, the epoch GitHub named (0: none that reads)."""

    def __init__(self, why, reset):
        super().__init__(why)
        self.reset = reset


def host_not_ready(why):
    """True when a reviewer pre-flight's refusal WHY is a host fault, so a requeue elsewhere answers it: any refusal
    but a hold's own words (`held…`: the vendor fence, an origin marker), anything the owner's fence says (its unknowns
    are OwnerUnsure, judged first by the caller; its refusals are a person's) and the account judge's reasons a person
    settles (agybuild.PERSON_REFUSAL_RE: the builder's own unknown limits, the same login as the owner's)."""
    why = why or ""
    return (bool(why) and not why.startswith("held") and "owner's fence" not in why
            and not agybuild.PERSON_REFUSAL_RE.search(why))


# The vendors' own words for a spent plan, as their CLIs print them in a failed turn (read from codex-rs's
# UsageLimitReachedError and its `usage_limit_reached` code, not seen in a live stop): a usage limit, never a crash.
# Plan-level words only: a per-minute RESOURCE_EXHAUSTED or 429, a disk's "quota exceeded" and a billing account out of
# credit (`insufficient_quota`) stay failures, which spend the one retry and reach a person. A word a model writes in
# its answer never reaches this: only a turn's failure text does. The quota words need "daily": an agy before its
# prepaid-wallet fix said "You have exhausted your quota on this model." for an empty wallet, which is billing (agy
# 1.5.25's changelog; S5's landing review).
LIMIT_RE = re.compile(r"you(?:'|’)ve hit your usage limit|usage[_ ]limit[_ ]reached|exhausted your daily quota", re.I)


def limit_words(text):
    """The vendor's limit words in TEXT (a failed turn's reason or stderr), or None."""
    m = LIMIT_RE.search(str(text or ""))
    return m.group(0) if m else None


def git(wt, *args, timeout=None, env=None):
    # fsmonitor off: a vendor turn may write the git dir, and this git runs outside its sandbox (agybuild.git_trust)
    r = subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(wt), *args], capture_output=True, text=True,
                       timeout=timeout, env=env)
    if r.returncode:
        raise Refused("git %s failed: %s" % (args[0], r.stderr.strip()[-800:]))
    return r.stdout.strip()


_HARNESS = []


def _harness():
    """bin/harness, loaded once per process: a reload re-runs its top level and repeats its once-only warnings."""
    if not _HARNESS:
        _HARNESS.append(common.load_source("vendor_harness", str(HERE / "harness")))
    h = _HARNESS[0]
    h.PUBLIC = tuple(h.config_lines("wharf-runs/public-repos"))
    return h


def main_name(wt):
    """The repo's main: the main checkout's workflow.json `main`, else `main` (dispatch's after_merge and
    build-review's base_ref read the same file; a branch's own copy, which a builder can write, never decides)."""
    try:
        primary = Path(git(wt, "rev-parse", "--path-format=absolute", "--git-common-dir")).parent
        m = json.loads((primary / ".claude" / "workflow.json").read_text()).get("main")
    except (Refused, OSError, ValueError, AttributeError):
        return "main"
    return m if isinstance(m, str) and m.strip() else "main"


# The verdict fence's scope-name rule, one copy: a park's sentence is scanned by it too (park-prevention S2, holdcode)
scope_named = holdcode.scope_named


def origin_reviewed(wt, topic, tracked=None):
    """Whether WT tracks a docs/handoff review of TOPIC's: the mark of a brief written from a confidential origin."""
    tracked = git(wt, "ls-files").splitlines() if tracked is None else tracked
    return any(Path(p).parent == Path("docs/handoff") and p.endswith(".review")
               and common.branch_topic(Path(p).stem) == topic for p in tracked)


def fence(wt, cli, origin="", text=None, paths=False, text_limit=MESSAGE_CAP, snapshot=False):
    if why_shared := _shared_builders_refusal(wt):
        raise HostNotReady(why_shared)
    primary = Path(git(wt, "rev-parse", "--path-format=absolute", "--git-common-dir")).parent
    if origin or os.environ.get("DISPATCH_ORIGIN_MARK"):
        raise Held("an origin marker: no vendor build")
    # A typed harness/model and a coin arm meet the same provider refusal.
    why = common.vendor_refusal(str(wt), cli)
    rotation_why, fields = buildercoin.rotation_gate(str(primary))
    why = why or rotation_why or ("a confidential scope never runs a vendor build" if fields.get("confidential") else None)
    if why:
        raise Held("vendor fence: %s" % why)
    harness = _harness()
    if harness.public_repo(str(primary)):
        raise Held("a public repo: no vendor build")
    tracked = git(wt, "ls-files").splitlines()
    topic = common.branch_topic(git(wt, "branch", "--show-current"))
    if not topic:
        raise Held("cannot read the vendor build's topic")
    if origin_reviewed(wt, topic, tracked):
        raise Held("an origin marker in a reviewed brief: no vendor build")
    # The hook-trust / permission bypass trusts only regatta's handler and optional sheep-gated reporting: a project's own .codex/ or
    # .gemini/ (hooks or config the builder could write in one turn and the next would load) never reaches a vendor turn.
    for dot in (() if snapshot else (".codex", ".gemini")):
        if git(wt, "ls-files", "--", dot) or git(wt, "status", "--porcelain", "--ignored", "--", dot):
            raise Held("vendor fence: the checkout holds a %s/ path" % dot)
    f = codex._fence()
    if paths and f.leave_paths(str(wt)):
        raise Held("vendor fence: checkout holds a protected path")
    if text is not None:
        if len(text.encode("utf-8")) > text_limit:
            raise Refused("vendor message exceeds %d KB" % (text_limit // 1024))   # the design's `failed`: nothing was sent, a retry may do better
        if f.leave_text(text):
            raise Held("vendor verdict holds a credential shape")
        reg, bad = common.read_registry()
        if bad:
            raise Held("scope registry does not read")
        for name, scope in ((reg or {}).get("scopes") or {}).items():
            if isinstance(scope, dict) and scope.get("confidential") is True and name and scope_named(name, text):
                raise Held("vendor verdict holds a confidential scope name")


@contextlib.contextmanager
def login_env(cli, wt):
    """Codex's selected per-host row. The CLI keeps its refresh file in this persistent home."""
    import login_road
    if wt is not None and (why_shared := _shared_builders_refusal(wt)):
        raise HostNotReady(why_shared)
    picked = None
    if cli == "codex" and wt is not None:
        tool = common.tool("account")
        if tool:
            try:
                picked = login_road.picked(cli, wt, tool)
            except ValueError as ex:
                raise LoginRefused(str(ex)) from ex
    if picked:
        # the live pick is the gate, as codex's _selected_start judges its own: the cached pick vendor_refusal
        # judged may have named another row (the build review's fix round)
        registry, bad = common.read_registry()
        if bad:
            raise LoginRefused("the scope registry does not read: nothing started")
        if common.fenced_scopes(str(wt), registry or {}) and picked.get("owns") is not True:
            raise LoginRefused("a protected repo's text goes only to a login its tenant owns: nothing started")
    with login_road.using(cli, picked["home"]) if picked else contextlib.nullcontext():
        yield


# build-review's PARKED_STANDS: the line `parked --read` adds to its exit 2 once it judged an item open (StandsPreflightTests
# holds the two equal)
PARKED_STANDS = "build-review: parked: a Cap park item stands"
# build-review's CAP_STOP: how `parked --vendor`'s order opens for an answered C (StandsPreflightTests holds the two equal)
CAP_STOP = "build-review: stop here ("
# build-review's PARK_UNJUDGED: how the line of `parked --vendor`'s exit 2 ends where a copy of the branch did not read
PARK_UNJUDGED = "no Cap park answer is judged"
# how parked_stands opens for a state the next fire's fetch settles: run-vendor's pre-flight waits (exit 4), and neither
# the builder's arm nor a Claude run in its place answers for it
PARK_WAITS = "the branch's Cap park answer waits: "
# the same wait for a Redesign? hit, its answer or a copy of the branch that did not read (run-vendor's redesign_stands,
# answer-road-redo S5)
HIT_WAITS = "the branch's redesign question waits: "   # never `Redesign?`, holdcode's word for an owner's ask
# build-review's HIT_UNJUDGED: how the line of `hit --vendor`'s exit 2 ends where a ref or a copy did not read
HIT_UNJUDGED = "no redesign answer is judged"


def parked_stands(wt):
    """Why a vendor build may not take this branch now: only a validated A or C, or no Cap park item, lets it start (C
    ends held before any turn: run-vendor's OwnerStop). An A on a newer copy than this worktree's, or a copy that does
    not read, waits (PARK_WAITS). B and an open or unread answer keep the Claude road; this preflight records no taken
    answer."""
    r = subprocess.run([sys.executable, str(HERE / "build-review"), "parked", "--read", "--vendor", str(wt)],
                       capture_output=True, text=True)
    if r.returncode in (0, 3):   # answered A or C, or no Cap park item
        return None
    # exit 2 is an open item only with build-review's own line for it (PARKED_STANDS): where()'s "no git checkout"
    # and an argparse error exit 2 too, having judged nothing (the landing review)
    lines = r.stdout.splitlines()
    stands = r.returncode == 2 and PARKED_STANDS in lines
    last = (r.stderr.strip().splitlines() or [""])[-1]
    if r.returncode == 4 or r.returncode == 2 and not stands and last.endswith(PARK_UNJUDGED):
        return PARK_WAITS + last[-300:]   # the owner's A is on a newer copy, or a copy did not read
    if not stands:
        # a crash is no Cap park item: its own words, so dispatch's Claude-only match (run_vendor) leaves it an arm
        # fault while a draw stands, and a broken build-review trips the host's breaker instead of every draw going to Opus
        # stderr's last line alone: dispatch reads the verdict as one line (a traceback's head would replace it)
        return "build-review parked could not judge the branch (exit %d: %s): a Claude run judges it" % (
            r.returncode, last[-200:])
    ask = next((l.strip() for l in lines if l.strip().startswith(("open for the owner: ", "answered by the owner: "))), "")
    detail = "build-review parked exit %d, %s" % (r.returncode, ask) if ask else "build-review parked exit %d" % r.returncode
    return "a Cap park item stands in the branch's brief (%s): a Claude run acts on it" % detail


def preflight(cli, model=None, effort="high", wt=None, review=False, check_feature=True):
    try:
        with login_env(cli, wt):
            return _preflight(cli, model, effort, wt, review, check_feature)
    except LoginRefused as ex:
        return str(ex)


CODEX_CACHE_TTL = 300   # seconds Codex serves its saved model list for without fetching (codex-cli 0.166.0)


def _catalog_models(text: str) -> list:
    """The model entries in a Codex catalog's JSON text; raises on another shape."""
    models = json.loads(text)["models"]
    if not isinstance(models, list) or not all(isinstance(m, dict) for m in models):
        raise TypeError("codex catalog models must be a list of objects")
    return models


def _catalog_slugs(models: list) -> set:
    """The slugs listed by a Codex catalog's model entries."""
    return {m.get("slug") for m in models}


def _catalog_model(text, model):
    """The model's entry in a Codex catalog's JSON text, None when it lists none; raises on another shape."""
    return next((m for m in _catalog_models(text) if m.get("slug") == model), None)


def _catalog_has_effort(entry: dict, effort: str) -> bool:
    """Whether a Codex catalog model entry lists EFFORT."""
    return effort in [x.get("effort") for x in entry.get("supported_reasoning_levels", [])]


def _preflight(cli, model=None, effort="high", wt=None, review=False, check_feature=True):
    """No model call. Only a configured builder user starts a vendor build.
    A missing login/catalog/model is a pre-flight fallback, never a vendor failure.
    node-up alone uses check_feature=False to discover the feature it is about to declare;
    build and review callers keep the declaration check.
    """
    try:
        model = model or preflight_model(cli)
    except Held as ex:
        return "the role table does not read here: %s" % ex
    only, bad = common.config_read("wharf-runs/only")
    feature = CLIS[cli]
    allowed = {x.strip() for l in (only or []) for x in l.split(",")}
    if bad or not (allowed.intersection(CLIS.values()) if review else feature in allowed):
        return "no %s builder user configured here (wharf-runs/only)" % cli
    if check_feature and feature not in features_here():
        return "no %s feature declared on this builder host" % feature
    if cli == "antigravity":
        return agybuild.preflight(wt, model)
    # Linux: Codex's builder walled off from the node user, as agy's (D1-B; linux-builder-host)
    why = agybuild.builder_wall("codex") or codex_guards()
    if why:
        return why
    exe = shutil.which(codex._bin())
    if not exe:
        return "codex is not installed"
    try:
        r = subprocess.run([exe, "login", "status"], capture_output=True, timeout=30)
        if r.returncode:
            return "codex is not signed in"
        cache = Path(codex._codex_home()) / "models_cache.json"
        unread = (OSError, ValueError, AttributeError, KeyError, TypeError, RecursionError,
                  subprocess.TimeoutExpired)
        try:
            match = _catalog_model(cache.read_text(), model)
            if match is not None and not _catalog_has_effort(match, effort):
                match = None
        except unread:   # no saved list, or a torn one: Codex fetches again over either
            match = None
        if match is None:
            # A new builder has no cache, and its bundled or saved list can predate the requested model or effort.
            # `codex debug models` exits 0 and prints the bundled list when its fetch fails: only a fresh saved
            # list whose slugs equal what Codex printed proves a refresh, and so absence. Any list it prints may
            # still confirm the model and effort.
            refreshed = False
            for bundled in (False, True):
                since = time.time() - CODEX_CACHE_TTL
                try:
                    r = subprocess.run([exe, "debug", "models"] + (["--bundled"] if bundled else []),
                                       capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)
                    if r.returncode:
                        continue
                    printed = _catalog_models(r.stdout)
                    match = next((m for m in printed if m.get("slug") == model), None)
                except unread:
                    continue
                if not bundled:
                    try:
                        with cache.open() as fh:
                            st = os.fstat(fh.fileno())
                            saved = _catalog_models(fh.read())   # a torn list proves nothing, however new
                        refreshed = (st.st_mtime >= since
                                     and _catalog_slugs(saved) == _catalog_slugs(printed))
                    except unread:
                        pass
                break
            if not refreshed and match is None:
                return "codex model catalog refresh failed; model %s could not be confirmed" % model
            if match is None:
                return "codex model %s is absent from its catalog" % model
            if not _catalog_has_effort(match, effort):
                if not refreshed:
                    return ("codex model catalog refresh failed; model %s could not be confirmed at effort %s"
                            % (model, effort))
                return "codex model %s does not list effort %s" % (model, effort)
    except (OSError, ValueError, AttributeError, TypeError, subprocess.TimeoutExpired):
        return "codex login or model catalog did not read"
    return None


def codex_guards():
    """Only the known regatta handler and sheep-gated reporting are trusted headlessly. A builder home
    with a missing, disabled, changed or foreign PreToolUse handler is not ready.
    """
    tool = common.tool("vendor-hooks")
    if not tool:
        return "vendor-hooks is absent"
    try:
        vh = common.load_source("builder_vendor_hooks", str(tool))
        if not vh.adapter_ok():
            return "codex guard adapter is absent or outdated"
        path = Path(codex._codex_home()) / "hooks.json"
        cfg = json.loads(path.read_text())
        want = [{"matcher": "", "hooks": [vh.handler("codex")]}]
        guards_only = {"hooks": {"PreToolUse": want}}
        if not agybuild.builder_hooks_ok("codex", {"hooks": cfg.get("hooks")}, guards_only):
            return "codex builder needs regatta's guards alone or with sheep gate reporting (vendor-hooks apply, then sheep gate)"
        # A sheep gate refused over an ungated notify still leaves its hooks.json written, which the check above
        # trusts: the notify itself is judged by keel's own reader, and a reporting home whose reader will not
        # load refuses (a guards-only home keeps main's road).
        try:
            notify = agybuild._sheep().codex_notify(path)
        except Exception:
            if {"hooks": cfg.get("hooks")} != guards_only:
                return "codex builder's reporting does not read (keel's sheep will not load)"
            notify = False
        if notify:
            return "codex builder's config.toml runs sessionpipe's notify ungated (remove it, then sheep gate)"
    except (OSError, ValueError, AttributeError, TypeError):
        return "codex builder guards do not read (vendor-hooks apply)"
    return None


def features_here():
    rows, bad = common.config_read("wharf-runs/features")
    if bad:
        raise Refused("the builder features file does not read")  # FOR_NOW's words: a wait, never for good
    host = os.environ.get("DISPATCH_HOST") or common.host_name()
    features, last = set(), None
    for line in rows or []:
        h, sep, names = line.partition(":")
        if sep:
            last = h.strip().lower()
        else:
            names = line  # bootstrap's one word per line continues the host
        if last == host.lower():
            features.update(n.strip().lower() for n in names.split(","))
    return features


def preflight_model(cli):
    """The model a pre-flight given none judges: CLI's review shape, else its build shape, else the shipped default. A
    pre-flight reads login, wall and catalog, never a switch, so a builder row's probe keeps its feature while the owner
    has that vendor off as builder, as reviewer or as both. Raises Held where the table does not read."""
    for site in ("vendor.review", "vendor.build"):
        try:
            return resolve_role(site, cli, inspect_only=True)["model"]
        except Held as ex:
            if not isinstance(ex.__cause__, buildercoin.role_gate().GateOff):
                raise
    return agybuild.MODEL if cli == "antigravity" else MODEL


def reviewer_cli(builder, wt):
    return resolve_role("vendor.review", builder, wt)["provider"]


@contextlib.contextmanager
def vendor_home(cli, wt):
    try:
        with login_env(cli, wt), agybuild.home(wt) if cli == "antigravity" else contextlib.nullcontext(None) as home:
            yield home
    except agybuild.LimitsSpent as ex:
        raise LimitStop(str(ex)) from ex
    except agybuild.LimitsHeld as ex:
        raise limits_held(ex) from ex
    except agybuild.Held as ex:
        raise Tainted(str(ex)) from ex
    except agybuild.Silent as ex:
        raise TurnSilent(str(ex)) from ex
    except agybuild.Error as ex:
        raise Refused(str(ex)) from ex


def codex_limits(cached: bool = False) -> "tuple[str, float | None] | None":
    """(judge()'s words of the builder's own Codex login where it is spent, "" where it has room; when a reading whose
    refusal names no reset was taken, else None), or None where nothing here can tell: a host that is no builder row, or
    has an accounts registry (login_env's live pick judged the row there), no home, no answer, a reading that names no
    window. The one reader of the claim's ask (codex_room) and the fire's (limits_gate): `account`'s probe_codex on the
    one home a codex builder has, judged by the default bars, as an agy home without bars of its own is. A probe that
    fails, or names no window, leaves a reading SLOT_FRESH old at most; one older than the home's sign-in file may be
    another login's, so it is none. Where a window is full, that window alone is the lock: the server's "limit reached"
    locks every window the plan has (parse_codex), and the week's reset is no end of a full 5-hour window. CACHED
    reads the last reading alone, whatever its age, and starts no codex. No exhaustion record is written: a Codex one
    stands until its window's reset, whatever the server says since."""
    receipt = common.CONFIG / "wharf-runs/builder-source"
    registry = Path(os.environ.get("ACCOUNTS_FILE") or common.CONFIG / "lighthouse/accounts.json")
    if not os.path.lexists(receipt) or registry.is_file():
        return None
    try:
        tool = common.tool("account")
        if not tool:
            return None
        acct = common.load_source("codex_builder_account", str(tool))
        a = {"label": "builder-codex", "provider": "codex", "home": acct.run_home("codex"), "rules": {"drain": False}}

        def full(lim):   # before rolled(), which would leave the week's lock behind at the 5-hour reset
            locks = [w for w in lim.get("locked") or [] if (lim.get(w) or 0) >= 100]
            return dict(lim, locked=locks) if locks else lim

        c, started = acct.read_cache(a), acct.now()
        with contextlib.suppress(OSError):
            if c and acct.login_road().signin_path("codex", a["home"]).stat().st_mtime > c["at"]:
                c = None
        age = started - c["at"] if c else -1
        lim, at = (acct.rolled(full(c["limits"])), c["at"]) if age >= 0 and (cached or age < acct.CACHE_S) else (None, None)
        if lim is None and not cached and a["home"].is_dir():
            lim, at = acct.probe_codex(a), acct.now()
            if lim and lim["kinds"]:
                acct._write_probe_cache(a, lim, at, started)
                lim = full(lim)
            else:
                lim, at = (acct.rolled(full(c["limits"])), c["at"]) if 0 <= age <= agybuild.SLOT_FRESH else (None, None)
        if lim is None:
            return None
        ok, why = acct.judge(a, lim, acct.now(), at=at)
        if not ok and agybuild.PERSON_REFUSAL_RE.match(str(why)):
            return None
        return ("", None) if ok else (str(why), agybuild.undated(why, lim, at))
    except Refused:
        raise   # the launcher's stop, raised by its signal handler while the probe ran: never an unread plan
    except Exception:  # cq: broad-except a peer or a reading that does not read is no verdict: the turn starts, as before
        return None


def codex_room(live: bool = False) -> "tuple[int, dict] | None":
    """The builder's own Codex home as the queue's claim asks it before it takes a codex build, in agybuild.builder_room's
    shape (queue-root-cause S39): (0, {}) room, (3, {"skipped": [["codex", why]]}) spent, None where it cannot tell and
    the claim goes on. Cached unless LIVE, which probes (about 36 s at most, inside the claim's ADMIT_LIVE_BUDGET). A
    spent reading that names no reset holds for UNDATED_S alone. The words go on the host's row, so no login is named."""
    got = codex_limits(cached=not live)
    if got is None or (got[1] is not None and time.time() - got[1] > agybuild.UNDATED_S):
        return None
    return (3, {"skipped": [["codex", got[0]]]}) if got[0] else (0, {})


def limits_gate(cli, wt, first=False):
    """Enforce Antigravity spending ceilings before a turn; holds with judge()'s words or fail-closed on no reading
    (LimitStop: the queue puts the build back, account-drain S5). On a builder's own home, a run whose first turn
    succeeded passes the 5-hour soft bar and pace, never a hard or weekly ceiling. A Codex build is asked before its fire's FIRST turn
    alone, and only a reading that says spent stops it: a wait, not a failed turn. Past that turn the server's own words
    stop it (LIMIT_RE), so a build near a ceiling still finishes."""
    if cli == "codex" and first:
        spent = codex_limits()
        if spent and spent[0]:
            raise LimitStop("codex login: " + spent[0])
    if cli == "antigravity":
        try:
            return agybuild.identity(wt)
        except agybuild.LimitsSpent as ex:
            raise LimitStop(str(ex)) from ex
        except agybuild.LimitsHeld as ex:
            raise limits_held(ex) from ex
        except agybuild.Error as ex:
            raise Refused(str(ex)) from ex
    return None


def review_read_only(argv, wt):
    """A Codex start's argv with the worktree read-only: its row `read`, keyed as fence_profile spells it (escaped
    where the path holds a glob character: an unescaped key matched nothing and the row stayed `write`, the
    reconcile's review), and the base profile `:read-only`, since `:workspace` grants the cwd whatever the entry
    says, and -C is the worktree (`codex sandbox`, 0.166.0, the landing review)."""
    key = codex._toml_str(codex._fence_key(os.path.realpath(wt)))
    argv = [arg.replace(key + '="write"', key + '="read"')
            if arg.startswith("permissions.regatta-fence.filesystem=") else arg for arg in argv]
    return ['permissions.regatta-fence.extends=":read-only"' if arg == 'permissions.regatta-fence.extends=":workspace"'
            else arg for arg in argv]


def _less_usage(total: dict, prior: "dict | None") -> dict:
    """TOTAL without PRIOR's figures, each numeric key floored at 0."""
    prior = prior or {}
    return {k: max(0, n - (prior.get(k) or 0)) if isinstance(n, (int, float)) and not isinstance(n, bool) else n
            for k, n in total.items()}


def turn(cli, wt, prompt, *, model=None, effort="high", conversation=None,
         review=False, origin="", on_pid=None, on_thread=None, on_usage=None, timeout=7200, home=None,
         _identity=None, launcher=None, continue_review=False, prior_usage=None, before_retry=None):
    # prior_usage: the cost of the turns this conversation already ran. A resumed Codex thread reports its running
    # total, so that much is taken off; agy's own figure is passed on as it comes
    model = model or model_for(cli)
    # Repeat the path scan after the launcher's merge, and for reviews/fixes:
    # the tree may have gained a protected file since the first pre-flight.
    fence(wt, cli, origin, prompt, paths=True)
    if conversation and review and not continue_review:
        raise Refused("a reviewer always starts a fresh conversation")
    if cli == "antigravity":
        ident = _identity if _identity is not None else limits_gate(cli, wt)
        left = timeout() if callable(timeout) else timeout
        if left is not None and left <= 0:
            ex = Refused("agy turn exceeded its time cap")
            ex.turn_cap = True
            raise ex
        try:
            with vendor_home(cli, wt) if home is None else contextlib.nullcontext(home) as agy_home:
                result = agybuild.turn(wt, prompt, model=model, effort=effort, conversation=conversation,
                                     home=agy_home, on_pid=on_pid, on_thread=on_thread, on_usage=on_usage, timeout=timeout,
                                     review=review, _identity=ident, before_retry=before_retry,
                                     **({"launcher": launcher} if launcher is not None else {}))
                # a review of a copy runs in the home opened for the build's worktree, the key every gate asks by
                key = agy_home.get("_login_wt", str(wt)) if isinstance(agy_home, dict) else str(wt)
                active = agybuild.ACTIVE_LOGINS.get(key)
                if active:
                    agybuild.SERVED_LOGINS.setdefault(key, set()).add(active["account"])
                return result
        except agybuild.LimitsSpent as ex:
            raise LimitStop(str(ex)) from ex
        except agybuild.LimitsHeld as ex:
            raise limits_held(ex) from ex
        except agybuild.Held as ex:
            raise Tainted(str(ex)) from ex
        except agybuild.Silent as ex:
            raise TurnSilent(str(ex)) from ex
        except agybuild.Error as ex:
            if limit_words(ex):   # agy's own words for a spent plan (its turn's failure text): a limit, never a crash
                raise LimitStop(str(ex)) from ex
            raise Refused(str(ex)) from ex
    why = codex_guards()
    if why:
        raise Refused(why)
    if str(wt) not in agybuild.GH_START:
        agybuild.GH_START[str(wt)] = {} if conversation else ghgate.start(str(wt), quiet=True)
    binary = None if review else renderrelay.broker_chrome(cli="codex")
    # the turn's box (vendorbox): its own temp folder (vendor-turn.), the Codex scratch and TMPDIR, removed at its end;
    # for a writing turn, chrome-relay is staged in the scratch (Codex's fence keeps scratch open while denying
    # the regatta checkout on other repos) and the broker runs beside it (one-sandbox S5)
    # its temp folder under HOME's walk, never a temp root the fence denies whole: there `mkdir -p` and git fail
    # (codex.scratch_parent)
    with vendorbox.Box(vendorbox.Spec(
        "codex", str(wt), review=review, temp_parent=codex.scratch_parent(str(wt)),
        broker=(lambda folder, roots: renderrelay.Broker(
            folder, roots, binary, client=renderrelay.stage_client(os.path.dirname(folder)))) if binary else None
    )) as box:
        scratch = box.temp
        if not review:
            try:
                box.render(roots=renderrelay.turn_roots(wt, scratch))
            except (OSError, ValueError, subprocess.CalledProcessError) as ex:
                raise Refused("the codex turn's render relay did not start: %s" % ex) from ex
        ghgate.prepare(box, detaches=False)   # before the fence, which gives the relay's client its read row
        # A review is a plain exec under the read-only rewrite below, never `codex exec review`: review mode ignores
        # the format it is given and writes its own "Review comment: - [P1] ..." text, which no parser here reads
        # (probed on codex-cli 0.166.0, the landing review, 2026-11-05).
        sub = ["resume", conversation] if conversation else []
        try:   # the fence's walk bounded, failing closed (codex.fence_bounded)
            # its flags named here: the fence and the network off (the launcher owns network steps), never
            # _launch's, whose own hook flags would repeat the insert below (Codex refuses a repeated flag)
            argv = codex._argv({"model": model, "effort": effort}, str(wt), sub, scratch=scratch,
                               flags=codex.fence_bounded(str(wt), scratch) + codex.network_args(False))
        except codex.FenceStalled as ex:
            raise Refused(str(ex)) from ex
        # The exact generated handler was vetted above. This flag trusts hooks,
        # while --approve-for-me and regatta-fence still govern tool permissions.
        argv[2:2] = ["--dangerously-bypass-hook-trust", "--enable", "hooks"]
        if review:
            argv = review_read_only(argv, wt)
        # A CLI must never inherit a fired job or a dispatch session identity: vendorbox.turn_env drops every
        # DISPATCH_ key but the depth child_env just raised (harness and dispatch stop a chain by it)
        extra_env = agybuild.session_env(prompt, conversation)
        drop_env = ("CLAUDE_CODE_SESSION_ID", "CLAUDECODE")
        if review:
            drop_env += ("BUILD_RESULT", "BUILD_RESULT_TOOL", "BUILD_RESULT_WORKTREE")
        elif os.environ.get("BUILD_RESULT"):
            extra_env["BUILD_RESULT_TOOL"] = buildend.stage_tool(scratch)
        env = box.environ(codex.child_env(scratch, child_id=conversation), drop=drop_env,
                          add=extra_env or None, worktree=wt)
        if launcher is not None:
            env = session_lineage.launch_env(common, env, launcher=launcher, child_harness="codex", child_id=conversation)
        try:
            env = ghgate.relay(box, env, str(wt), agybuild.GH_START[str(wt)])
            at = len(argv) - 1 - len(sub)
            argv[at:at] = ghgate.shell_args(env)
        except (OSError, ValueError) as ex:
            raise Refused("the codex turn's GitHub relay did not start: %s" % ex) from ex
        left = timeout() if callable(timeout) else timeout
        if left is not None and left <= 0:
            ex = Refused("codex turn exceeded its time cap")
            ex.turn_cap = True
            raise ex
        with tempfile.TemporaryFile(mode="w+") as err:
            # no group of its own, as a Codex build has always run: a stop reaches the CLI alone (TERM, 10 s, KILL)
            p = box.run(argv, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err, text=True)
            if env.get("REGATTA_GH_RELAY_DIR"):
                ghgate.stamp(p.pid, str(wt), agybuild.GH_START[str(wt)], env)
            if on_pid:
                on_pid(p.pid)
            try:
                output, _ = p.communicate(prompt, timeout=left)
            except BaseException:
                box.stop(p)
                raise
            err.seek(0)
            stderr = err.read()[-300:].strip()
        result = {"conversation": conversation, "last_answer": "", "cost": {"openai": {},
                  "anthropic": {"input_tokens": 0, "output_tokens": 0}}, "turns": 1,
                  "effort": codex.argv_effort(argv) or effort}   # what the argv sent: the ask, under codex-effort-max
        completed = failed = False
        reason = ""
        # vendor-foreground: a command_execution item started and not completed by the turn's end is a command the
        # turn left running (run-vendor's own_wait reads it first); an item.completed whose status is still
        # in_progress counts as open too. Read from codex's item events, never seen on a background run
        open_cmds = {}
        started_threads = []
        for line in output.splitlines():
            try:
                event = json.loads(line)
            except ValueError:
                continue
            kind = event.get("type")
            if kind == "thread.started":
                tid = event.get("thread_id")
                started_threads.append(tid)
                result["conversation"] = tid
                if on_thread and not (review and conversation and tid != conversation):
                    on_thread(result["conversation"])
            elif kind == "item.completed" and (event.get("item") or {}).get("type") == "agent_message":
                result["last_answer"] = event["item"].get("text", "")
            elif kind in ("item.started", "item.completed") and isinstance(event.get("item"), dict) \
                    and event["item"].get("type") == "command_execution":
                it = event["item"]
                key = str(it.get("id") or "")
                if kind == "item.started" or it.get("status") == "in_progress":
                    open_cmds[key] = str(it.get("command") or "")[:120]
                else:
                    open_cmds.pop(key, None)
            elif kind == "turn.completed":
                completed = True
                result["cost"]["openai"] = codex._add_usage(result["cost"]["openai"], event.get("usage") or {})
            elif kind in ("error", "turn.failed"):
                # an `error` alone is a blip Codex retries past ("Reconnecting... 1/2"): exhausted, it ends turn.failed
                failed = failed or kind == "turn.failed"
                inner = event.get("error")
                reason = (inner.get("message") if isinstance(inner, dict) else inner) or event.get("message") or reason
        result["running"] = ["codex command still open: " + c for c in open_cmds.values()]
        if prior_usage:
            result["cost"]["openai"] = _less_usage(result["cost"]["openai"], prior_usage.get("openai"))
        if on_usage:
            on_usage(result["cost"])
        if failed or p.returncode or not completed or not result["conversation"] or not result["last_answer"]:
            # the vendor's own words: a plan's usage limit must not read as a crash (LimitStop, account-drain S5)
            detail = reason or stderr
            said = "codex turn ended without a successful result (exit %s)%s" % (
                p.returncode, ": " + detail[-300:] if detail else "")
            raise (LimitStop if limit_words(reason) or limit_words(stderr) else Refused)(said)
        if review and conversation and (not started_threads or any(t != conversation for t in started_threads)):
            raise Refused("codex review resume did not confirm conversation %s" % conversation)
        return result


def add_cost(total, cost):
    for provider, usage in cost.items():
        total[provider] = codex._add_usage(total.get(provider, {}), usage)


def save(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".%d.tmp" % os.getpid())
    tmp.write_text(json.dumps(data, indent=2) + "\n")
    os.replace(tmp, path)


def merge_suites(wt, files):
    """The suites of the modules the conflicted files belong to: `bash modules/<m>/tests/check.sh` for each that has
    one (this repo's layout); [] where none does, and the prompt then names the project's own check."""
    out = []
    for f in files:
        parts = Path(f).parts
        if len(parts) > 2 and parts[0] == "modules":
            cmd = "bash modules/%s/tests/check.sh" % parts[1]
            if (Path(wt) / "modules" / parts[1] / "tests" / "check.sh").is_file() and cmd not in out:
                out.append(cmd)
    return out


def check_exe():
    """The installed `check`, or the suites' stand-in."""
    return os.environ.get("VENDOR_CHECK") or str(HERE / "check")


def on_ci(wt, exe=None):
    """Whether WT's whole suites run on CI and never here (`check --road`: checks-ci-only, 2026-12-22). Anything but its
    exact `ci` is no: that check then runs the line here, or refuses, by its own rules."""
    return ci_road(wt, exe) is True


def ci_road(wt, exe=None):
    """on_ci's answer, or None where `check --road` gave none (it did not start, ran out of time, or ended with no word of
    its own). `check`'s refusal of the project (exit 2, no command line for it to run) is a no, the same at every ask;
    its other exit 2s (share.sh said nothing, no such checkout) may pass, so they are no answer."""
    exe = exe or check_exe()
    try:
        r = subprocess.run([exe, str(wt), "--road"], capture_output=True, text=True, errors="replace", timeout=120,
                           stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    said = r.stdout.strip() if r.returncode == 0 else ""
    refused = r.returncode == 2 and r.stderr.startswith("check: ") and "no `- check:`" in r.stderr
    return True if said == "ci" else False if said.startswith("local") or refused else None


def _check_here(exe, wt, env, sel, out, end):
    """merge_check's run of `check` in the worktree itself: (its exit code, its summary's lines), TimeoutExpired past END,
    its group stopped first."""
    p = subprocess.Popen([exe, str(wt), *sel, "--out", str(out)], env=env, cwd=str(wt), start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        rc = p.wait(timeout=max(0, end - time.time()))
    except BaseException:  # cq: broad-except the time-out, or the launcher's stop: the check's group goes first, then raised again
        with contextlib.suppress(ProcessLookupError):
            os.killpg(p.pid, signal.SIGTERM)
        try:
            p.wait(timeout=10)
        except subprocess.TimeoutExpired:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(p.pid, signal.SIGKILL)
            p.wait()
        raise
    with contextlib.suppress(OSError):
        return rc, (out / "summary").read_text(errors="replace").splitlines()
    return rc, []


class HandoffNotReady(HostNotReady):
    """A merge turn's handed-off test this host could not read or start (sandbox_tests, merge_check)."""


def handoff_git(wt, *args, deadline=None, env=None):
    """Read actual handoff objects without replacement refs, bounded by the check's remaining time."""
    try:
        if deadline is not None and time.time() >= deadline:
            raise subprocess.TimeoutExpired("sandbox test validation", 0)
        return git(wt, "--no-replace-objects", *args,
                   timeout=max(0.001, deadline - time.time()) if deadline is not None else 120, env=env)
    except (Refused, OSError, subprocess.SubprocessError) as ex:
        if str(ex).startswith("launcher stopped by signal"):
            raise
        raise HandoffNotReady("sandbox test validation could not run: %s" % ex) from ex


def staged_test(wt, path, *, tree=None, deadline=None):
    """Compare working bytes with TREE (the judge's immutable tree), or the index during initial proof."""
    here = Path(wt)
    try:
        for part in path.split("/"):
            here /= part
            mode = here.lstat().st_mode
            if stat.S_ISLNK(mode):
                return False
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError as ex:
        raise HandoffNotReady("%s could not be read: %s" % (path, ex)) from ex
    entry = handoff_git(wt, "--literal-pathspecs", *(["ls-tree", "-z", tree] if tree else
                        ["ls-files", "--stage", "-z"]), "--", path, deadline=deadline)
    if not stat.S_ISREG(mode) or not entry.startswith(("100644 ", "100755 ")):
        return False
    blob = handoff_git(wt, "hash-object", "--no-filters", "--", path, deadline=deadline)
    return entry[7:] == (("blob %s\t%s\0" if tree else "%s 0\t%s\0") % (blob, path))


def judged_tree(wt, tree, *, deadline=None):
    """Whether WT's index and working files are still TREE's: an earlier test may have changed what this one loads. Its
    untracked leftovers go first (prove() found none). The files are read through an index made from TREE: a flag in the
    live one (assume-unchanged) hides an edit. Ignored files stay unread: the worktree's own .env link is one."""
    handoff_git(wt, "clean", "-ffdq", deadline=deadline)
    if (handoff_git(wt, "write-tree", deadline=deadline) != tree
            or handoff_git(wt, "ls-files", "--others", "--exclude-standard", deadline=deadline)):
        return False
    with tempfile.TemporaryDirectory(prefix="judged-tree.") as d:
        env = dict(os.environ, GIT_INDEX_FILE=os.path.join(d, "index"))
        handoff_git(wt, "read-tree", tree, deadline=deadline, env=env)
        return not handoff_git(wt, "diff", "--no-ext-diff", "--name-only", deadline=deadline, env=env)


def sandbox_tests(wt, line, tip, before, *, deadline=None):
    """Return literal test names from the two parents, or none if any request is invalid. Never follow a worktree link."""
    paths = [p for p in line.rstrip().split(" ") if p]   # stray spaces or a blank last line name no file
    if not 1 <= len(paths) <= 8:
        return []
    for path in paths:
        # tests/: any script. bench/ holds scorers and fixtures too, so there only a file named test_*
        if (not re.fullmatch(r"modules/[\w.-]+/(?:tests/(?:[\w.-]+/)*|bench/(?:[\w.-]+/)*test_)[\w.-]+\.(?:sh|py)",
                             path, re.ASCII)
                or path.endswith("/tests/check.sh") or {".", ".."}.intersection(path.split("/"))):
            return []
    for path in paths:
        if not staged_test(wt, path, deadline=deadline):
            return []
    # Pass check the names Git returned, in request order and only once per file.
    tracked = {}
    for ref in (tip, before):
        entries = handoff_git(wt, "--literal-pathspecs", "ls-tree", "-z", ref, "--", *paths, deadline=deadline)
        for entry in entries.split("\0"):
            if entry.startswith(("100644 blob ", "100755 blob ")):
                name = entry.partition("\t")[2]
                tracked[name] = name
    return [tracked[p] for p in dict.fromkeys(paths)] if all(p in tracked for p in paths) else []


def merge_check(wt, files, seconds, out, extra=(), *, tree=None, env=None, ci=None, run=None):
    """The launcher's own check of WT's staged merge (S14: the launcher, never the resolver, proves it). Where CI is the
    road only EXTRA, a vendor turn's sandbox stops, run here (a whole suite per module put one Mac at load 250): a
    staged merge has no CI of its own, and the merged tip is judged by the PR's CI in the build's own check, which no
    landing goes past red; the judge still reads the merge before it is committed. Elsewhere: the suites of
    the conflicted files' modules (merge_suites), each through wharf-runs' check by --only, else the check's scoped
    local line; OUT, a folder for its logs. (passed, why, host): HOST where the check could not finish here (its
    time ran out, or none was left to start it), which is this host's and never the merge's word (fix round 2). A
    pass the tree already has in check's memory (the resolver's own run of the same tree) answers at once; a suite
    left unrun everywhere is no pass. CI, True or False: the road, where the caller asked it already. RUN(selection, log
    folder, seconds) stands in for _check_here (remedy-wall S5: a private candidate's check runs in a walled copy)."""
    exe = check_exe()
    end = time.time() + seconds
    if extra and tree is None:
        tree = handoff_git(wt, "write-tree", deadline=end)
    ci = on_ci(wt, exe) if ci is None else ci
    runs = [["--only", path, "--literal-file"] for path in extra]
    if not ci:
        runs += [["--only", s] for s in merge_suites(wt, files)] or [
            ["--local-why", "merge check: the launcher's staged merge"]]
    # nor the build's typed-result variables: a suite of this repo's own would write or read the live build's. ENV is
    # the launcher's without the vendor's git names, which beat the ones a suite sets
    env = {k: val for k, val in (os.environ if env is None else env).items()
           if k not in common.LOGIN_TOKEN_VARS and not k.startswith("BUILD_RESULT")}
    for i, sel in enumerate(runs, 1):
        d = Path(out) / ("check-%d" % i)
        handed = i <= len(extra)
        if handed and not (judged_tree(wt, tree, deadline=end) and staged_test(wt, sel[1], tree=tree, deadline=end)):
            return False, "%s no longer matches the staged merge" % sel[1], False
        check_env = dict(env, CHECK_PASS_TTL="0") if handed else env
        left = int(end - time.time())
        if left < 60:
            return False, "no time left for the launcher's check of %s" % (sel[1] if sel[0] == "--only" else "the line"), True
        try:
            rc, summary = run(sel, d, left) if run else _check_here(exe, wt, check_env, sel, d, end)
        except subprocess.TimeoutExpired:
            return False, "the launcher's check did not end within %d s" % left, True
        ran = [l for l in summary if re.match(r"(\S+ rc=0 |PASSED )", l)]
        # 3: all passed, a command left UNRUN (check_once reads it so too), but only where something passed here
        if rc == 0 or (rc == 3 and ran):
            continue
        last = (summary or ["exit %d, no summary" % rc])[-1]
        if handed:
            if ci and rc == 75 and last.startswith("PENDING CI"):
                continue
            # check's refusal of the file or the repo is every host's; only a log or a start that failed is this one's
            host = (bool(re.match(r"REFUSED (could not open the log or start|cannot initialize|cannot make) ", last))
                    if last.startswith("REFUSED") else rc != 1 or last.startswith("INTERRUPTED")
                    or any(re.match(r"\S+ rc=(137|143) ", l) for l in summary))
            return False, "%s %s (exit %d: %s)" % (sel[1], "could not run" if host else "failed", rc, last[-200:]), host
        return False, "the launcher's check did not pass (exit %d: %s)" % (rc, last[-200:]), False
    return True, "left to the PR's CI" if ci else None, False


# queue-no-eat S14 on the owner's D2 (2026-12-15: "If we have a better way to merge, it should apply to all builders";
# moved from run-vendor, which crossed 3000 lines): every merge run is judged before its merge reaches the branch
# (D4-A, bin/remedy.py's judge), on every road and for every builder, by another model than the resolver's, on a CLI
# the row may run. A Claude row's resolver is run-vendor's MERGE_MODEL (Sonnet), judged by Opus; a builder row is
# walled off from the Claude logins (Argon D1-B, "vendor builders run Claude-free"), so its resolver, the build's own
# CLI, is judged by the other vendor's where this host declares it (`wharf-runs/features`), else another model on
# its own CLI. Where none may judge, the merge holds: never an unjudged merge.
def merge_judge_for(cli, model, vendor_road, judges, merge_model, features=None):
    """(judge CLI, judge model, None) for a merge run of CLI's MODEL, or (None, None, why none may judge it). JUDGES maps
    a resolver's CLI to its judges (run-vendor's MERGE_JUDGES; a None model is that CLI's own). Off the vendor road the
    resolver is a Claude merge run (MERGE_MODEL) whatever the build's CLI; on it, the build's own CLI and MODEL, and a
    judge must use a CLI this host declares (FEATURES, else features_here()), never Claude. A different Gemini
    effort suffix alone is still the resolver's model."""
    every, why = merge_judges_for(cli, model, vendor_road, judges, merge_model, features)
    return (*every[0], None) if every else (None, None, why)


def merge_judges_for(cli, model, vendor_road, judges, merge_model, features=None):
    """([(judge CLI, judge model)], why none): every judge merge_judge_for's rules let read a merge run of CLI's MODEL,
    in JUDGES' order, the first of them its judge. A merge too large for that one alone may be read in pieces by the
    next where one fits (remedy.plan, merge-judge-split), never by the resolver's model nor, on a builder row,
    Claude."""
    resolver = cli if vendor_road else "claude"
    rmodel = (model or model_for(cli)) if vendor_road else merge_model
    every = []
    for jcli, jmodel in judges.get(resolver, ()):
        if vendor_road:
            if jcli == "claude":
                continue   # a builder row runs no Claude, ever
            if features is None:
                features = features_here()
            if CLIS[jcli] not in features:
                continue
        if vendor_road:
            # a vendor provider's review shape: its switch skips it, and a judge with no model takes the shape's
            try:
                shape = resolve_role("vendor.review", jcli, inspect_only=True)
            except Held:
                continue   # an unavailable review provider cannot block the next candidate
            jmodel = jmodel or shape["model"]
        elif not jmodel:
            continue   # a Claude-road judge names its model (MERGE_JUDGES["claude"]); one without names none to run
        # off the vendor road a Claude merge run's judges name their models and read no role table (main's rule): an
        # off or missing vendor.review row never holds every Claude-road merge
        if jmodel == rmodel:
            continue
        if vendor_road and resolver == jcli == "antigravity" and (
                re.sub(r"-(?:low|medium|high|xhigh)$", "", jmodel) ==
                re.sub(r"-(?:low|medium|high|xhigh)$", "", rmodel)):
            continue
        if (jcli, jmodel) not in every:   # a None model may name the CLI's own, which the table named already
            every.append((jcli, jmodel))
    return every, "" if every else ("no model but the resolver's (%s, %s) may judge a merge on this row: the merge "
                                    "holds" % (resolver, rmodel))


def merge_login(msid, since, default):
    """(found, login) for merge session MSID: whether dispatch's --start wrote its run record since SINCE, and the
    login it picked there: the record's `config_dir`, or DEFAULT where it names none (dispatch writes
    the field only for a login other than the default). The Claude judge asks on the login the fleet picked for the
    merge it judges, never one of its own picking nor the one the launcher inherited (fix round 2: dispatch starts the
    launcher before its own login pick, so that is any login, the primary's included)."""
    runs = Path.home() / "Library/Logs/claude-weekly/run-seed-runs"
    for f in runs.glob("*.json") if runs.is_dir() else []:
        with contextlib.suppress(OSError, ValueError, AttributeError):
            if f.stat().st_mtime >= since - 5:
                rec = json.loads(f.read_text())
                if rec.get("session") == msid:
                    cfg = rec.get("config_dir")
                    return True, (cfg if isinstance(cfg, str) and cfg else default)
    return False, None



def merge_judge_stand_in(exe, cli, model):
    """The suites' stand-in judge (VENDOR_MERGE_JUDGE): EXE CLI MODEL reads the prompt and prints the answer, as
    remedy.judge's ASK returns it: (text, {"error": …}, failed)."""
    def ask(prompt, seconds, _scratch):
        try:
            r = subprocess.run([exe, cli, model], input=prompt, capture_output=True, text=True, timeout=seconds)
        except subprocess.TimeoutExpired:
            return "", {"error": "timed out after %d s" % seconds}, False
        return r.stdout, {"error": "" if not r.returncode else "exit %d" % r.returncode}, bool(r.returncode)
    return ask


# early-redesign S9: the step stamps a split (S12, S13) and an answered land (answer-road-redo) both owe before they
# publish. stamp_targets says which steps, stamp_steps marks the unfinished ones in one commit or leaves nothing.
KEEL_TIMEOUT_S = 120
STEP_OVER = ("done", "superseded")
LINT_LINE_RE = re.compile(r"\b(lines?) \d+(?:, \d+)*")   # keel lint's `line 12:`, `(line 12)`, `(lines 3, 9)`


def _keel():
    """(keel's path, keel loaded as a module); Held where this host has none (a module installs alone)."""
    exe = str(common.tool("keel") or HERE.parent.parent / "keel" / "bin" / "keel")
    if not os.path.isfile(exe):
        raise Held("keel is not here: no step can be stamped")
    return exe, common.load_source("vendor_keel_stamp", exe)


def _keel_run(exe, wt, env, *args):
    return subprocess.run([sys.executable, exe, *map(str, args)], cwd=str(wt), env=env, stdin=subprocess.DEVNULL,
                          capture_output=True, encoding="utf-8", errors="replace", timeout=KEEL_TIMEOUT_S)


def stamp_targets(wt, text):
    """[(doc, step id)] the brief TEXT builds in WT (briefdocs.step_targets), finished ones included; [] where it names
    none, or only another repo's. Held where a target does not read, or no step it names is in this tree: that is
    never "nothing to stamp"."""
    _, keel = _keel()
    root = os.path.realpath(str(wt))
    try:
        targets = briefdocs.step_targets(text, keel, root)
        missing = [] if targets else ["%s of %s" % (sid, doc) for doc, sid in briefdocs.brief_steps(text, keel)
                                      if not (os.path.isabs(doc) and briefdocs._foreign(root, doc))]
    except (OSError, ValueError, subprocess.SubprocessError, keel.Stop) as ex:
        raise Held("the brief's steps do not resolve: %s" % ex) from ex
    if missing:
        raise Lasting("the brief's steps are not in this tree: %s" % ", ".join(missing))
    return targets


def _step_rows(keel, raw):
    """[(step id, status word, its line)] of a doc's bytes, in order; the word is None for a status keel does not read and
    "" where the step has no status field, which keel adds."""
    lines = raw.decode("utf-8").split("\n")
    return [(s["id"].upper(), s["status"] if s["status"] or s["status_text"] else "", lines[s["line"]])
            for s in keel.keel_parse(lines)["steps"]]


def _lint_counts(exe, wt, env, args, files):
    """keel lint's errors on FILES as a Counter of (file, message with its item, line numbers dropped): a stamp moves
    lines and may leave an old complaint, never add one. Warnings fail no lint. Refused for a run that did not answer for
    every file."""
    try:
        r = _keel_run(exe, wt, env, "lint", *args)
    except subprocess.TimeoutExpired as ex:
        raise Refused("keel lint timed out after %d s" % KEEL_TIMEOUT_S) from ex
    except OSError as ex:
        raise Refused("keel lint did not start: %s" % ex) from ex
    names, seen, found = [str(f) for f in files], set(), collections.Counter()
    for line in r.stdout.splitlines():
        name = next((n for n in names if line.startswith(n + ": ")), "")
        said = line[len(name) + 2:] if name else line
        seen.add(name)
        if line.strip() and not (name and (said.startswith("warning: ") or said == "no findings")):
            found[name, LINT_LINE_RE.sub(r"\1 N", said)] += 1
    if r.returncode != (1 if found else 0) or not seen.issuperset(names):
        raise Refused("keel lint did not read (exit %d): %s" % (r.returncode, (r.stderr or r.stdout).strip()[-200:]))
    return found


def _stopped(ex):
    """True for the launcher's own stop (run-vendor's signal handler raises it wherever the main thread stands)."""
    return str(ex).startswith("launcher stopped by signal")


def _doc_set(keel, root, rel, what):
    """(REL's path, its Course set's files, keel lint's arguments for them); Held where one is no plain file of ROOT."""
    doc = root / rel
    s = keel.set_of(doc)
    files = [Path(q) for q in s["files"]] if s else [doc]
    if doc not in files:   # linked by its set's entry without a Status line, or not the path keel knows it by
        raise Lasting("%s is no part of its Course set: no %s" % (rel, what))
    for q in files:
        if not q.is_relative_to(root) or os.path.realpath(q) != str(q) or not q.is_file():
            raise Lasting("%s is no plain file of the worktree: no %s" % (q, what))
    return doc, files, ["--set", files[0]] if s else [doc]


def _undo_docs(wt, at, before, put, what):
    """Put the files of BEFORE ({path: bytes}) and their index entries back, where HEAD is still AT. (What stands in the
    way, else None; the stop that came meanwhile, else None): a stop starts the undo over once. A HEAD that moved is no
    longer this attempt's to undo, nor is a file holding neither BEFORE's bytes nor PUT's, the ones the attempt left
    ({} where other bytes may be its own)."""
    stop, begun = None, set()
    while True:
        try:
            if _head(wt) != at:
                return "HEAD moved, so nothing was put back", stop
            if any(not q.is_file() or q.read_bytes() not in (before[q], raw) for q, raw in put.items() if q not in begun):
                return "another edit came, so nothing was put back", stop
            for path, raw in before.items():
                if not path.is_file() or path.read_bytes() != raw:
                    begun.add(path)   # a stop inside the write leaves half of it
                    path.write_bytes(raw)
                    begun.discard(path)
            git(wt, "--literal-pathspecs", "reset", "-q", "HEAD", "--", *map(str, before))
            return "the worktree is not as it was" if git(wt, "status", "--porcelain") else None, stop
        except (Refused, OSError) as ex:
            if stop or not _stopped(ex):
                return "the %s could not be undone: %s" % (what, ex), stop
            stop = ex


def _head(wt):
    return git(wt, "rev-parse", "HEAD", "--symbolic-full-name", "HEAD")


def _commit_docs(root, at, before, write, check, message, identity, what):
    """WRITE() changes files of BEFORE ({path: bytes}) alone and CHECK(what it returned) judges them, their bytes read in
    between so that nobody's later edit passes for WRITE's; commit them on the HEAD read as AT. Refused with every file
    and index entry back where WRITE, CHECK or the commit refuses; Held, all left as it stands, where a file is no longer
    as BEFORE read it or as WRITE left it, that undo cannot be proved or the commit is not those files alone on AT. An edit
    made while WRITE or the commit's own hooks run cannot be told from theirs: a refusal undoes it with the rest. WHAT names
    the change in the words of each."""
    names = [q.relative_to(root).as_posix() for q in before]
    late = [n for n, (q, raw) in zip(names, before.items()) if not q.is_file() or q.read_bytes() != raw]
    if late:   # outside the try: WRITE and the undo put BEFORE's bytes back, which would erase that edit
        raise Held("%s changed before the %s could be written: nothing was written" % (", ".join(late), what))
    put = {}
    try:
        wrote = write()
        put = {q: q.read_bytes() for q in before}
        want = git(root, "hash-object", "--", *names)
        changed = {n for n, (q, raw) in zip(names, before.items()) if put[q] != raw}
        check(wrote)
        git(root, "--literal-pathspecs", "add", "-u", "--", *names)   # -u: a tracked doc may stand in an ignored folder
        if git(root, "ls-files", "-m", "-o", "--exclude-standard"):
            raise Refused("the %s left other files changed" % what)
        if _head(root) != at:
            raise Refused("another commit came during the %s" % what)
        who = identity()
        if not all(q.is_file() and q.read_bytes() == raw for q, raw in put.items()):
            raise Refused("a file changed after the %s was judged" % what)
        put = {}   # the commit's own hooks may rewrite the files and refuse: that is undone with the rest
        git(root, *who, "commit", "-m", message)
    except Exception as ex:  # cq: broad-except whatever stopped it, the half change is undone and the stop raised on
        left, stop = _undo_docs(root, at, before, put, what)
        stop = ex if _stopped(ex) else stop
        if stop:
            raise Refused("%s; %s" % (stop, left) if left else str(stop)) from ex
        if left:
            raise Held("%s; %s" % (ex, left)) from ex
        if isinstance(ex, Refused):
            raise
        raise Refused("the %s failed: %s" % (what, ex)) from ex
    try:   # a hook or another process may have put more in the commit, and a flagged file is left out of it
        alone = (git(root, "rev-parse", "HEAD^", "--symbolic-full-name", "HEAD") == at
                 and git(root, "rev-parse", *("HEAD:" + n for n in names)) == want
                 and set(git(root, "diff", "--name-only", "--no-renames", "-z", "HEAD^", "HEAD").split("\0")) - {""} == changed)
        left = git(root, "status", "--porcelain")
    except Refused as ex:
        if _stopped(ex):
            raise
        raise Held("the %s is committed, but it could not be read back: %s" % (what, ex)) from ex
    if not alone:
        raise Held("the commit made is not the %s alone on the HEAD it read" % what)
    if left:
        raise Held("the %s is committed, but its commit left other files changed" % what)


def stamp_steps(wt, branch, targets, cli, identity_args_fn, env=None):
    """Mark the unfinished steps of TARGETS ([(doc, step id)], stamp_targets' or a split record's) done for BRANCH, in
    one commit of the docs and their Course sets; the pairs it marked, [] where all are done or superseded already. No
    other step's line changes. Held before any write for a worktree that is not clean or a doc that is not its own;
    Refused with every file and index entry back where keel, its lint (a new complaint) or the commit refuses; Held,
    all left as it stands, where that undo cannot be proved or the commit is not the stamp alone on the HEAD it read. The
    launcher's stop stays a Refused opening with its own words, then what the undo left. The caller fences and pushes."""
    if not targets:
        return []
    exe, keel = _keel()
    root = Path(os.path.realpath(str(wt)))
    sets, wanted = {}, {}
    if git(root, "status", "--porcelain"):
        raise Held("a stamp needs a clean worktree: commit or keep its work first")
    at = _head(root)
    for rel, sid in targets:
        doc, files, args = _doc_set(keel, root, rel, "stamp")
        sets[files[0]] = (files, args)
        wanted.setdefault(doc, set()).add(sid.upper())
    before = {q: q.read_bytes() for files, _ in sets.values() for q in files}
    names = [q.relative_to(root).as_posix() for q in before]
    try:   # git's own word for clean can be told to skip a file (assume-unchanged)
        same = git(root, "hash-object", "--", *names) == git(root, "rev-parse", *("HEAD:" + n for n in names))
        rows = {q: _step_rows(keel, raw) for q, raw in before.items()}
    except (Refused, ValueError, keel.Stop) as ex:
        if _stopped(ex):
            raise
        raise Held("a doc to stamp does not read: %s" % ex) from ex
    if not same:
        raise Held("a doc to stamp is not as HEAD holds it")
    todo = []
    for doc, sids in wanted.items():
        have = {sid: word for sid, word, _ in reversed(rows[doc])}
        if not sids <= set(have):
            raise Lasting("%s lists no %s" % (doc.name, ", ".join(sorted(sids - set(have)))))
        unread = sorted(sid for sid in sids if have[sid] is None)   # `built …`, `done, see …`: a record keel would overwrite
        if unread:
            raise Lasting("%s: the status of %s does not read" % (doc.name, ", ".join(unread)))
        todo += [(doc, sid) for sid, word, _ in rows[doc] if sid in sids and word not in STEP_OVER]
    if not todo:
        return []

    lint = [_lint_counts(exe, root, env, args, files) for files, args in sets.values()]   # before _commit_docs' last look

    def mark():
        for doc, sid in todo:
            r = _keel_run(exe, root, env, "step", doc, sid, "done", "--branch", branch, "--stamp")
            if r.returncode:
                raise Refused("keel step %s done: exit %d, %s" % (sid, r.returncode, (r.stderr or r.stdout).strip()[-200:]))
        for q, was in rows.items():
            now = _step_rows(keel, q.read_bytes())
            if len(now) != len(was) or any(
                    n[:2] != (w[0], "done") if (q, w[0]) in todo else n != w for n, w in zip(now, was)):
                raise Refused("%s: the stamp changed more than its steps" % q.name)

    def judge(_):
        for (files, args), old in zip(sets.values(), lint):
            new = _lint_counts(exe, root, env, args, files) - old
            if new:
                raise Refused("keel lint complains of the stamp: %s" % "; ".join("%s: %s" % k for k in sorted(new))[-300:])
    by_doc = ["%s in %s" % (", ".join(sid for d, sid in todo if d == doc), doc.relative_to(root).as_posix())
              for doc in dict.fromkeys(d for d, _ in todo)]
    _commit_docs(root, at, before, mark, judge, "Docs: mark %s done\n\nStood-By: vendorlib stamp_steps" % "; ".join(by_doc),
                 lambda: identity_args_fn(root, cli), "stamp")
    return [(doc.relative_to(root).as_posix(), sid) for doc, sid in todo]


# A split step's design pass (early-redesign S12): `build-review split` writes S<m> and its section, a fresh read-only turn
# answers in the fields below, and the launcher alone writes keel's `> **Design pass.**` line that lets S<m> start.
PASS_FIELDS = ("APPROACH", "KEEPS", "EVIDENCE", "PROOF")
PASS_FIELD_CAP = 1500   # characters a field; the prompt asks for 1000
PASS_FIELD_RE = re.compile(r"(?:\*\*)?(APPROACH|KEEPS|EVIDENCE|PROOF|REPEAT)(?:\*\*)?:(?:\*\*)?\s*(.*)")
# no words, or words that say there are none, whatever markup they carry; matched on capped text alone (it backtracks)
PASS_BLANK_RE = re.compile(r"[\W_]*(?:none|nothing|n/?a|not applicable|tbd|todo|pending|unknown|<[^>]*>|)[\W_]*", re.I)
# judged by its form and the finding it names, never by its words: a list of ways to say no leaked one a round
PASS_REPEAT_RE = re.compile(r"[*_`]*(?:(new evidence)|(smaller cut))(?![^\W_])[*_`]*\s*[:—–-]*[*_`]*\s*(.+)", re.I)
PASS_CUT_RE = re.compile(r"[\s*_`]*leaves out(?![^\W_])", re.I)
PASS_CUT_DASH_RE = re.compile(r"\A[\s*_]*(?:[—–-]+\s*)+")   # a dash between `leaves out` and its first file
PASS_WHY_RE = re.compile(r"\s*—\s*|\s(?:–|--|-)\s")   # parts the files a cut names from its reason
PASS_APPROACH_RE = re.compile(r"^> \*\*Design pass\.\*\* \*\*Approach:\*\* (.*)", re.M)
PASS_CUT_LINE_RE = re.compile(r"^> \*\*Leaves out:\*\* (.*)", re.M)   # the files a cut left out, as the launcher records them
# what may stand round the files a cut names, their line numbers included
PASS_CUT_GAP_RE = re.compile(r"\[[^\]]*\]\(|#L\d+|\d+|\band\b|[\s*_`()\[\]<>:;,&+\"'—–-]", re.I)
CITED_RE = re.compile(r"[`*)\]]*(?::|#L)([0-9]{1,9})(?![0-9])")
HEAD_BARE_RE = re.compile(r"(?<![\w./+~@$-])([\w+-]+)[`*)\]]*(?::|#L)[0-9]")   # a file named with no slash or dot, and its line
PASS_ASK = """%(step)s of %(doc)s waits for its design pass. The build of %(src)s stopped at its review loop's trip: the branch
lands what passes, and a later build, %(step)s, takes the findings below. You design %(step)s; you build nothing.

Read the brief, `git diff origin/%(main)s...HEAD`, the findings and the code they name with your own tools. Edit no file: the
launcher writes your answer into the doc.

Answer with these fields alone, each starting a line of its own and nothing before the first: plain sentences, no
heading, list or code block, at most 1000 characters a field.

APPROACH: the assumption that failed, and the smallest design that settles every finding without it
KEEPS: what of the work that lands stands as it is and is built on
EVIDENCE: what in the findings and the code shows this, with at least one `path:line` of this tree
PROOF: the regression case that fails on the code as it lands and passes once %(step)s is built
%(repeat)s
%(section)s
"""
PASS_ASK_REPEAT = """REPEAT: `new evidence: <path:line> <what no earlier split below knew>`, a finding in a file no earlier split's findings stand in, or
`smaller cut: leaves out <path:line> — <what %(step)s now leaves to another step>`, a finding in a file no earlier smaller
cut leaves out; several stand before the dash, `<path:line>, <path:line> — `. Each is one of %(step)s's own findings, the last
section below, its path in full from the root of this tree, and never one in %(doc)s itself. Where neither is true, answer
`none`: the owner is then asked.

This work was split before, and the same design again is no answer. The earlier splits:

%(earlier)s

The split you design now:
"""


def _folded(text):
    return " ".join(re.sub(r"[\x00-\x1f\x7f-\x9f]", " ", str(text or "")).split())   # a NUL makes the doc binary to git


def _split_sections(keel, lines):
    """Every unfenced `## Split from … into S<m>` section of a doc's LINES, to the next heading, as keel reads them."""
    fence, out = keel.fenced(lines), []
    for k, line in enumerate(lines):
        m = None if fence[k] else keel.SPLIT_HEAD_RE.match(line)
        if m:
            end = next((j for j in range(k + 1, len(lines)) if not fence[j] and re.match(r"#{1,6}[ \t]", lines[j])), len(lines))
            out.append({"from": re.findall(r"S\d+", m.group(1)), "step": m.group(2), "at": k, "text": "\n".join(lines[k:end]),
                        "marks": [j for j in range(k + 1, end) if not fence[j] and keel.DESIGN_PASS_LINE_RE.match(lines[j])]})
    return out


def _earlier_splits(sections, mine):
    """The sections MINE repeats: another split of a step it came from, back through the splits those came from."""
    out, src = [], set(mine["from"])
    while True:
        more = [s for s in sections if s is not mine and s not in out and (s["step"] in src or src & set(s["from"]))]
        if not more:
            return out
        out += more
        src |= {x for s in more for x in s["from"]}


def _tracked(root):
    """The files git tracks in ROOT."""
    try:   # bytes: a name need not be UTF-8; fsmonitor off as in git() above
        r = subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(root), "ls-files", "-z"], capture_output=True, timeout=60)
    except subprocess.TimeoutExpired as ex:
        raise Refused("git ls-files timed out") from ex
    if r.returncode:
        raise Refused("git ls-files failed: %s" % r.stderr.decode("utf-8", "replace").strip()[-200:])
    return [os.fsdecode(p) for p in r.stdout.split(b"\0") if p]


def _named(root, text, elsewhere=False):
    """[(path, start, end)] of the tracked files of ROOT that TEXT names, in order, never one inside a longer one: a path
    spelled as git lists it, or from `./` or ROOT, or ELSEWHERE from any absolute folder (another checkout's), start to end."""
    out = []
    for path in sorted((p for p in _tracked(root) if p in text), key=len, reverse=True):
        for m in re.finditer(re.escape(path), text):
            before = text[:m.start()].removesuffix("%s/" % root).removesuffix("./")
            before = re.sub(r"(?<![\w./+~@$-])_+\Z", "", before)   # _emphasis_
            if elsewhere:
                before = re.sub(r"(?<![\w.+@$-])[/~][^\s`]*/\Z", "", before)
            # else the end or the start of a longer path, `../` too, or of a sibling's name (`check` in `check_ci.py`)
            if re.search(r"[\w./+~@$-]\Z", before) or re.match(r"_*[^\W_]|[/~@$+]|[.-]\w", text[m.end():]):
                continue
            if all(m.end() <= start or end <= m.start() for _, start, end in out):
                out.append((path, len(before), m.end()))
    return sorted(out, key=lambda x: x[1])


def _cites(root, text):
    """The `path:line`s in TEXT that stand in ROOT's tracked files, `path`:2, **path**:2 and [name](path):2 too."""
    out = set()
    for path, _, end in _named(root, text):
        m = CITED_RE.match(text, end)
        if m and (root / path).is_file() and 0 < int(m.group(1)) <= len((root / path).read_bytes().splitlines()):
            out.add("%s:%s" % (path, int(m.group(1))))
    return out


def _found_files(root, section, own=False):
    """The tracked files a split's SECTION has findings in: those the head of each names before its claim, with a line or
    not, the blocks and heads as build-review, which wrote them, reads them. A bare name or the end of a path is each file
    it may be, in the split's OWN section the one file it can be; a head that gives no file and names no line adds ""."""
    br = common.load_source("vendor_build_review", str(HERE / "build-review"))
    out, files = set(), _tracked(root)
    for head in br.fixed_heads("\n".join(re.findall(r"^    \| ?(.*)", section, re.M))):
        place = br.HEAD_LOC_RE.split(head, maxsplit=1)[0]
        got = full = {path for path, *_ in _named(root, place, elsewhere=True)}
        for x in br.head_paths(head) + HEAD_BARE_RE.findall(place):
            may = set() if any(("/" + x).endswith("/" + n) for n in full) else {p for p in files if p.endswith("/" + x)}
            got = got | (may if len(may) == 1 or not own else set())
        # a file gone since keeps its line's word for it, a bare name only where history had such a file: `localhost:80`
        bare = HEAD_BARE_RE.match(place.lstrip(" >#*`(["))
        file = CITED_RE.search(place) and (br.head_paths(head) or not got and bare and git(
            root, "log", "-1", "--format=%h", "HEAD", "--", ":(glob)**/" + bare.group(1)))
        out |= got or (set() if file else {""})
    return out


def _left_out(root, said):
    """The files a smaller cut SAID leaves out: the one right after `leaves out`, and the list it opens where nothing but
    the reason's dash or the end follows it. A comma alone cannot tell a list from a reason that opens with a file."""
    m = PASS_CUT_RE.match(said)
    if not m:
        return set()
    said, out, at = PASS_WHY_RE.split(PASS_CUT_DASH_RE.sub("", said[m.end():]), maxsplit=1)[0].rstrip(" ."), [], 0
    for path, start, end in _named(root, said):
        if PASS_CUT_GAP_RE.sub("", said[at:start]):
            break
        out.append(path)
        at = end
    return set(out[:1] if PASS_CUT_GAP_RE.sub("", said[at:]) else out)


def _repeats(root, said, mine, earlier, doc):
    """The lines a repeated split's REPEAT field SAID writes, [] where it brings nothing. It names a file one of the
    findings of MINE, the split's own section, stands in, never DOC: for new evidence one no EARLIER finding stands in, for
    a smaller cut one no earlier cut left out, which its own line records for the next. By file, since a finding's line
    number belongs to the tree its review read, which no section records: fixes and landings move it. A renamed file reads
    as a new one. All else asks the owner, a split with no finding too, and new evidence where an earlier one names no file."""
    m = PASS_REPEAT_RE.fullmatch(re.sub(r"\A`([^`]*)`\Z", r"\1", said))   # the whole answer quoted, as the prompt shows it
    if not m:
        return []
    own = _found_files(root, mine["text"], own=True) - {doc}
    if m.group(2):
        named = own & _left_out(root, m.group(3))
        spent = {x for s in earlier for line in PASS_CUT_LINE_RE.findall(s["text"]) for x in re.findall(r"`([^`]+)`", line)}
        lines = ["> **Smaller cut:** " + m.group(3), "> **Leaves out:** " + ", ".join("`%s`" % x for x in sorted(named))]
    else:
        named = own & {path for path, *_ in _named(root, m.group(3))}
        spent = {x for s in earlier for x in _found_files(root, s["text"])}
        lines = ["> **New evidence:** " + m.group(3)]
    return lines if named - spent and "" not in spent else []


def design_pass_lines(root, answer, mine=None, earlier=(), doc=""):
    """The lines a design turn's ANSWER writes in DOC for the section MINE. Refused where a field is missing, given twice,
    empty or too long, text stands before the first, the evidence names no line of the tree, or a repeated split (of the
    sections EARLIER) brings neither new evidence nor a smaller cut (_repeats)."""
    lines = (answer or "").strip().split("\n")
    if len(lines) > 1 and lines[0].startswith("```") and lines[-1].strip() == "```":
        lines = lines[1:-1]
    got, key = {}, None
    for line in lines:
        m = PASS_FIELD_RE.fullmatch(line.strip())
        if m:
            key = m.group(1)
            if key in got:
                raise Refused("the design pass gives %s twice" % key)
            got[key] = m.group(2)
        elif key:
            got[key] += " " + line
        elif line.strip():
            raise Refused("the design pass has text before its first field")
    # the turn sees this worktree's own path on this host: the doc takes paths from its root
    got = {k: re.sub(re.escape(str(root)) + r"(?![\w/-]|\.\w)", ".", _folded(x).replace("%s/" % root, "")) for k, x in got.items()}
    if any(len(x) > PASS_FIELD_CAP for x in got.values()):
        raise Refused("the design pass has a field over %d characters" % PASS_FIELD_CAP)
    want = PASS_FIELDS + (("REPEAT",) if earlier else ())
    bad = [k for k in want if k not in got or k != "REPEAT" and PASS_BLANK_RE.fullmatch(got[k])] + [k for k in got if k not in want]
    if bad:
        raise Refused("the design pass does not answer as asked: %s" % ", ".join(bad))
    if not _cites(root, got["EVIDENCE"]):
        raise Refused("the design pass's evidence names no line of this tree")
    out = ["> **Design pass.** **Approach:** " + got["APPROACH"]]
    out += ["> **%s:** %s" % (k.capitalize(), got[k]) for k in PASS_FIELDS[1:]]
    if earlier:
        if got["APPROACH"].lower() in {x.lower() for s in earlier for x in PASS_APPROACH_RE.findall(s["text"])}:
            raise Refused("a repeated split with an earlier split's own approach: the owner is asked")
        again = _repeats(root, got["REPEAT"], mine, earlier, doc)
        if not again:
            raise Refused("a repeated split with no new evidence and no smaller cut: the owner is asked")
        out += again
    return out


def design_pass(wt, branch, split, cli, identity_args_fn, *, intent="", intent_at=None, origin="", env=None, on_pid=None,
                on_thread=None, on_turn_end=None, on_usage=None, timeout=7200, answer=None):
    """Give the step SPLIT wrote (build-review's `split` record: `doc`, `step`, `from`, `hit`) its design pass and mark the
    steps it came from done, for the CLI that built BRANCH: one fresh read-only turn of the vendor.design-pass role, its
    answer committed as `Design-pass: <doc> S<m>`, then stamp_steps' commit. A pass the section holds already is kept
    and no turn runs. ON_PID gets the pid and the role's provider. ON_TURN_END clears what ON_PID recorded, however the turn ended.
    CLI `claude`: no launcher here runs one, so where no vendor's turn answers NoVendor carries the prompt, and ANSWER is
    what its session's fresh agent wrote.

    Refused: this call's half change is undone. A refused stamp leaves the pass committed, which a retry keeps where the
    step's own hold is gone, without proving again that no other went with it. Held: the evidence stands. The caller pushes, and undoes
    `split`'s own commit where it takes another road."""
    exe, keel = _keel()
    root = Path(os.path.realpath(str(wt)))
    rel, step, src = split["doc"], split["step"], list(split["from"])
    if cli != "claude":   # there the fence bars the vendor's turn alone
        fence(root, cli, origin, paths=True)
    if git(root, "status", "--porcelain"):
        raise Held("a design pass needs a clean worktree: commit or keep its work first")
    doc, files, lint_args = _doc_set(keel, root, rel, "design pass")
    at, raw = _head(root), doc.read_bytes()
    if git(root, "hash-object", "--", rel) != git(root, "rev-parse", "HEAD:" + rel):
        raise Held("%s is not as HEAD holds it" % rel)

    def held():
        """({(step, what holds it)}, the notes of steps keel could not judge, their commit dropped)."""
        found, notes = keel.held_steps(root, "HEAD", pairs)
        return ({(sid, item) for _, sid, item, _ in found},
                {re.sub(r"\b[0-9a-f]{12}\b", "", n) for n in notes if n.startswith(keel.UNJUDGED)})
    try:
        lines = raw.decode("utf-8").split("\n")
        steps = {s["id"]: s for s in keel.keel_parse(lines)["steps"]}
        words = {sid: word for sid, word, _ in reversed(_step_rows(keel, raw))}
        pairs = [(rel, sid) for sid in steps]
        sections, (before, unread) = _split_sections(keel, lines), held()
    except (OSError, ValueError, subprocess.SubprocessError, keel.Stop) as ex:
        raise Held("%s does not read: %s" % (rel, ex)) from ex
    mine = [s for s in sections if s["step"] == step]
    if len(mine) != 1 or mine[0]["from"] != src or "the trip at %s" % split["hit"][:9] not in lines[mine[0]["at"]]:
        raise Refused("%s holds no single section of this split into %s" % (rel, step))
    mine = mine[0]
    if step not in steps or not set(src) <= set(steps[step]["after"]):
        raise Refused("%s of %s does not wait on %s" % (step, rel, ", ".join(src)))
    if any(words.get(sid) is None for sid in src):   # the stamp would hold on it, once the turn is paid for
        raise Lasting("%s: the status of %s does not read" % (rel, ", ".join(sid for sid in src if words.get(sid) is None)))
    if any(re.search(r"\b%s\b" % step, n) for n in unread):
        raise Held("keel could not tell what holds %s of %s: %s" % (step, rel, "; ".join(sorted(unread))[-300:]))
    lint = _lint_counts(exe, root, env, lint_args, files)
    if any(name == str(doc) for name, _ in lint):
        raise Refused("keel lint complains of %s before its design pass" % rel)
    done = {"doc": rel, "step": step, "from": src, "reused": bool(mine["marks"]), "role": None}
    if mine["marks"]:
        said = keel.DESIGN_PASS_LINE_RE.sub("", lines[mine["marks"][0]])
        if len(mine["marks"]) > 1 or PASS_BLANK_RE.fullmatch(said[:PASS_FIELD_CAP]):
            raise Lasting("%s's section holds a design pass that does not read" % step)
        if (step, keel.SPLIT_ITEM) in before:
            raise Lasting("%s's section holds a design pass, and keel still holds %s for one" % (step, step))
    else:
        if (step, keel.SPLIT_ITEM) not in before:
            raise Refused("keel does not hold %s of %s for a design pass" % (step, rel))
        earlier = sorted(_earlier_splits(sections, mine), key=lambda s: s["at"])
        asked = (mine, rel, earlier, intent, intent_at, origin)
        try:
            result = _design_turn(root, cli, asked, dict(on_pid=on_pid, on_thread=on_thread, on_usage=on_usage, timeout=timeout),
                                  on_turn_end) if answer is None else {"last_answer": answer, "role": dict(CLAUDE_DESIGN)}
        except Refused as ex:
            if cli != "claude" or isinstance(ex, Tainted) or _stopped(ex):
                raise
            raise NoVendor(ex, role_prompt(CLAUDE_DESIGN, _design_ask(root, CLAUDE_DESIGN, *asked))) from ex
        # a lone surrogate, which JSON may carry, encodes nowhere below
        answer, done["role"] = (result["last_answer"] or "").encode("utf-8", "replace").decode("utf-8"), result["role"]
        if _head(root) != at or git(root, "status", "--porcelain") or doc.read_bytes() != raw:
            raise Held("the worktree changed during the read-only design turn: nothing was written")
        if done["role"]["provider"] != "claude":
            fence(root, done["role"]["provider"], origin, answer, paths=True)
        added = ["", *design_pass_lines(root, answer, mine, earlier, rel)]
        new = "\n".join(lines[:mine["at"] + 1] + added + lines[mine["at"] + 1:])

        def judge(_):
            found = _lint_counts(exe, root, env, lint_args, files) - lint
            if found:
                raise Refused("keel lint complains of the design pass: %s" % "; ".join(x for _, x in sorted(found))[-300:])
        _commit_docs(root, at, {doc: raw}, lambda: doc.write_bytes(new.encode("utf-8")), judge,
                     "Docs: design pass for %s in %s\n\nWritten by a fresh %s turn (%s).\n\n"
                     # keel reads a doc's commit with no agent trailer as the owner's own
                     "Design-pass: %s %s\nStood-By: vendorlib design_pass, %s"
                     % (step, rel, done["role"]["provider"], done["role"]["model"], rel, step, done["role"]["provider"]),
                     lambda: identity_args_fn(root, cli), "design pass")
        try:
            after, unread_now = held()
        except (OSError, ValueError, subprocess.SubprocessError, keel.Stop) as ex:
            raise Held("the design pass is committed, but keel's holds do not read: %s" % ex) from ex
        if unread_now - unread:
            raise Held("the design pass is committed, but keel could not tell what it cleared: %s"
                       % "; ".join(sorted(unread_now - unread))[-300:])
        if before - after != {(step, keel.SPLIT_ITEM)} or after - before:
            raise Held("the design pass is committed, but it did not clear %s's hold alone" % step)
    done["stamped"] = stamp_steps(root, branch, [(rel, sid) for sid in src], cli, identity_args_fn, env)
    return done


# a Claude build's own answer to the pass, its model the architect agent's
CLAUDE_DESIGN = {"site": "vendor.design-pass", "provider": "claude", "model": "architect", "effort": "", "fallback": "same"}


def _design_turn(root, cli, asked, turn_args, on_turn_end):
    """design_pass's one model turn on what is ASKED (_design_ask's): a review turn's pre-flight, home and box, on the
    design role's shape."""
    import vendorreview   # it imports this module
    role = resolve_role("vendor.design-pass", cli, root)
    provider, origin = role["provider"], asked[-1]
    if provider == "claude":   # no turn here runs one
        raise Held("no vendor is free for the design pass")
    why = vendorreview.ready(provider, role["model"], role["effort"], root, cli)
    if why:
        raise vendorreview.refuse(provider, why)
    prompt = _design_ask(root, role, *asked)
    on_pid = turn_args.get("on_pid")
    if on_pid:   # told here: a callback that asked again would pick a login between the CLI's start and its prompt
        turn_args = dict(turn_args, on_pid=lambda p: on_pid(p, provider))
    try:
        with vendor_home(provider, root) as home:
            result = role_turn(role, root, prompt, review=True, origin=origin, home=home, **turn_args)
    except BaseException as ex:  # cq: broad-except every stop clears the turn's pid, then goes on
        try:
            if on_turn_end:
                on_turn_end()
        except Exception as more:  # cq: broad-except a failed clean-up never replaces the turn's own stop, a taint above all
            if _stopped(more) and not isinstance(ex, Tainted):
                raise
        if isinstance(ex, subprocess.TimeoutExpired):   # Codex's; agy's is a Refused already
            raise Refused("the design turn passed its time cap") from ex
        raise
    if on_turn_end:
        on_turn_end()
    return result


def _design_ask(root, role, mine, rel, earlier, intent, intent_at, origin):
    """The design turn's prompt, what goes to a vendor scanned as it is written."""
    import vendorreview   # it imports this module
    provider = role["provider"]

    def scan(text):   # the turn fences what is sent alone, and the vendor is told where to read the rest
        if provider != "claude":
            fence(root, provider, origin, text, text_limit=len(text.encode("utf-8")))
    if intent:
        scan(intent)
    room, shown = MESSAGE_CAP // 2, {}   # the split itself first, then the newest; one that does not fit is named, never cut
    for s in [mine, *reversed(earlier)]:
        size = len(s["text"].encode("utf-8"))
        shown[s["at"]] = s["text"] if size <= room else "(long: read `%s` in %s)" % (s["text"].split("\n")[0], rel)
        if size <= room:
            room -= size
        else:
            scan(s["text"])
    words = {"step": mine["step"], "doc": rel, "src": ", ".join(mine["from"]), "main": main_name(root),
             "section": shown[mine["at"]]}
    words["repeat"] = PASS_ASK_REPEAT % dict(words, earlier="\n\n".join(shown[s["at"]] for s in earlier)) if earlier else ""
    return vendorreview.with_intent(vendorreview.turn_name(vendorreview.turn_topic(root), "design") + PASS_ASK % words, intent,
                                    provider, wrap=lambda p: role_prompt(role, p), at=intent_at, wt=root, who="design pass")
