"""Vendor build turns. The launcher owns network steps and the dispatch record;
the CLI owns one conversation. Both vendors share the same launch/review loop.

No Claude process here. Every fire, including a typed model, meets the same
origin and scope gates; every turn and every review repeats them.
"""
import json
import contextlib
import os
import re
import shutil
import signal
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
import buildercoin
import holdcode
import agybuild
import renderrelay
import vendorbox   # the core's launcher: both builders' turns compose their box through it (one-sandbox S2)
from harness_adapters import codex

MESSAGE_CAP = agybuild.MESSAGE_CAP
MODEL = "gpt-6.1-sol"  # codex debug models --bundled, recorded with S8
CLIS = {"codex": "codex", "antigravity": "agy"}


def model_for(cli):
    return agybuild.MODEL if cli == "antigravity" else MODEL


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


class LoginRefused(Refused):
    """The selected login cannot start; an optional vendor pre-flight may fall back."""


class Held(Refused):
    """A stop no Claude retry may answer: the fence, an origin marker, a builder's own hold. A class, never a word
    in the text: git's stderr names the branch, and a branch may hold any word (the landing review, item 11)."""


class Tainted(Held):
    """A held turn after which the launcher must not run git in the worktree again (a push would run a planted
    pre-push hook, or carry a reviewer's commit): agybuild.Held."""


class LimitStop(Held):
    """A usage limit stopped the turn (account-drain S5, R16): Antigravity's limits gate where the login's own reading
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
    """The reviewer this host declared for a finished build is not ready HERE (a missing CLI, a signed-out login, a
    feature line the host no longer carries): a fault of the host, never of the build. It rides the limit road, so the
    run ends `limit`, the queue puts the build back with its work kept and this host skips it the hour while any other
    host takes it at once, instead of parking it for a person (the queue-root-cause-s3 stall, 2026-12-19). Only the
    words host_not_ready() accepts: a fence's `held`, the builder's own unknown limits and a refused same-login pick stay
    a plain Held a person reads, and the owner's unknowns are OwnerUnsure."""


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


def git(wt, *args):
    # fsmonitor off: a vendor turn may write the git dir, and this git runs outside its sandbox (agybuild.git_trust)
    r = subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(wt), *args], capture_output=True, text=True)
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


def fence(wt, cli, origin="", text=None, paths=False, text_limit=MESSAGE_CAP, snapshot=False):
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
    if any(Path(p).parent == Path("docs/handoff") and p.endswith(".review")
           and common.branch_topic(Path(p).stem) == topic for p in tracked):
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


def parked_stands(wt):
    """Why a vendor build may not take this branch now: only a validated A or no Cap park item lets it build.
    B, C and an open or unread answer keep the Claude road; this preflight records no taken answer."""
    r = subprocess.run([sys.executable, str(HERE / "build-review"), "parked", "--read", "--vendor", str(wt)],
                       capture_output=True, text=True)
    if r.returncode in (0, 3):   # answered A, or no Cap park item
        return None
    # exit 2 is an open item only with build-review's own line for it (PARKED_STANDS): where()'s "no git checkout"
    # and an argparse error exit 2 too, having judged nothing (the landing review)
    lines = r.stdout.splitlines()
    stands = r.returncode == 2 and PARKED_STANDS in lines
    if not stands:
        # a crash is no Cap park item: its own words, so dispatch's Claude-only match (run_vendor) leaves it an arm
        # fault while a draw stands, and a broken build-review trips the host's breaker instead of every draw going to Opus
        # stderr's last line alone: dispatch reads the verdict as one line (a traceback's head would replace it)
        return "build-review parked could not judge the branch (exit %d: %s): a Claude run judges it" % (
            r.returncode, (r.stderr.strip().splitlines() or [""])[-1][-200:])
    ask = next((l.strip() for l in lines if l.strip().startswith(("open for the owner: ", "answered by the owner: "))), "")
    detail = "build-review parked exit %d, %s" % (r.returncode, ask) if ask else "build-review parked exit %d" % r.returncode
    return "a Cap park item stands in the branch's brief (%s): a Claude run acts on it" % detail


def preflight(cli, model=None, effort="high", wt=None, review=False, check_feature=True):
    try:
        with login_env(cli, wt):
            return _preflight(cli, model, effort, wt, review, check_feature)
    except LoginRefused as ex:
        return str(ex)


def _preflight(cli, model=None, effort="high", wt=None, review=False, check_feature=True):
    """No model call. Only a configured builder user starts a vendor build.
    A missing login/catalog/model is a pre-flight fallback, never a vendor failure.
    node-up alone uses check_feature=False to discover the feature it is about to declare;
    build and review callers keep the declaration check.
    """
    model = model or model_for(cli)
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
        if cache.is_file():
            catalog = json.loads(cache.read_text())
        else:
            r = subprocess.run([exe, "debug", "models", "--bundled"], capture_output=True, text=True, timeout=30)
            if r.returncode:
                return "codex model catalog did not read"
            catalog = json.loads(r.stdout)
        models = catalog.get("models", [])
        match = next((m for m in models if m.get("slug") == model), None)
        if match is None:
            return "codex model %s is absent from its catalog" % model
        if effort not in [x.get("effort") for x in match.get("supported_reasoning_levels", [])]:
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


def reviewer_cli(builder):
    """Cross-vendor where declared; an unavailable second road holds the loop."""
    features = features_here()
    other = "antigravity" if builder == "codex" else "codex"
    return other if CLIS[other] in features else builder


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
    except agybuild.Error as ex:
        raise Refused(str(ex)) from ex


def limits_gate(cli, wt):
    """Enforce Antigravity spending ceilings before a turn; holds with judge()'s words or fail-closed on no reading
    (LimitStop: the queue puts the build back, account-drain S5)."""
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


def turn(cli, wt, prompt, *, model=None, effort="high", conversation=None,
         review=False, origin="", on_pid=None, on_thread=None, on_usage=None, timeout=7200, home=None,
         _identity=None):
    model = model or model_for(cli)
    # Repeat the path scan after the launcher's merge, and for reviews/fixes:
    # the tree may have gained a protected file since the first pre-flight.
    fence(wt, cli, origin, prompt, paths=True)
    if conversation and review:
        raise Refused("a reviewer always starts a fresh conversation")
    if cli == "antigravity":
        ident = _identity if _identity is not None else limits_gate(cli, wt)
        try:
            with vendor_home(cli, wt) if home is None else contextlib.nullcontext(home) as agy_home:
                return agybuild.turn(wt, prompt, model=model, effort=effort, conversation=conversation,
                                     home=agy_home, on_pid=on_pid, on_thread=on_thread, on_usage=on_usage, timeout=timeout,
                                     review=review, _identity=ident)
        except agybuild.LimitsSpent as ex:
            raise LimitStop(str(ex)) from ex
        except agybuild.LimitsHeld as ex:
            raise limits_held(ex) from ex
        except agybuild.Held as ex:
            raise Tainted(str(ex)) from ex
        except agybuild.Error as ex:
            if limit_words(ex):   # agy's own words for a spent plan (its turn's failure text): a limit, never a crash
                raise LimitStop(str(ex)) from ex
            raise Refused(str(ex)) from ex
    why = codex_guards()
    if why:
        raise Refused(why)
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
        env = box.environ(codex.child_env(scratch), drop=("CLAUDE_CODE_SESSION_ID", "CLAUDECODE"), worktree=wt)
        with tempfile.TemporaryFile(mode="w+") as err:
            # no group of its own, as a Codex build has always run: a stop reaches the CLI alone (TERM, 10 s, KILL)
            p = box.run(argv, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err, text=True)
            if on_pid:
                on_pid(p.pid)
            try:
                output, _ = p.communicate(prompt, timeout=timeout() if callable(timeout) else timeout)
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
        for line in output.splitlines():
            try:
                event = json.loads(line)
            except ValueError:
                continue
            kind = event.get("type")
            if kind == "thread.started":
                result["conversation"] = event.get("thread_id")
                if on_thread:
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
        if on_usage:
            on_usage(result["cost"])
        if failed or p.returncode or not completed or not result["conversation"] or not result["last_answer"]:
            # the vendor's own words: a plan's usage limit must not read as a crash (LimitStop, account-drain S5)
            detail = reason or stderr
            said = "codex turn ended without a successful result (exit %s)%s" % (
                p.returncode, ": " + detail[-300:] if detail else "")
            raise (LimitStop if limit_words(reason) or limit_words(stderr) else Refused)(said)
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


def merge_check(wt, files, seconds, out):
    """The launcher's own check of WT's staged merge (S14: the launcher, never the resolver, proves it): the suites of
    the conflicted files' modules (merge_suites), each through wharf-runs' check by --only, else the check's scoped
    local line; OUT, a folder for its logs. (passed, why, host): HOST where the check could not finish here (its
    time ran out, or none was left to start it), which is this host's and never the merge's word (fix round 2). A
    pass the tree already has in check's memory (the resolver's own run of the same tree) answers at once; a suite
    left unrun everywhere is no pass."""
    exe = os.environ.get("VENDOR_CHECK") or str(HERE / "check")
    suites = merge_suites(wt, files)
    # no module suite: the scoped local line, with its reason, as an attended caller in a repo declaring CI owes
    # check one (a staged merge has no CI of its own to ask)
    runs = [["--only", s] for s in suites] or [["--local-why", "merge check: the launcher's staged merge"]]
    end = time.time() + seconds
    env = {k: val for k, val in os.environ.items() if k not in common.LOGIN_TOKEN_VARS}
    for i, sel in enumerate(runs, 1):
        d = Path(out) / ("check-%d" % i)
        left = int(end - time.time())
        if left < 60:
            return False, "no time left for the launcher's check of %s" % (sel[1] if sel[0] == "--only" else "the line"), True
        p = subprocess.Popen([exe, str(wt), *sel, "--out", str(d)], env=env, cwd=str(wt), start_new_session=True,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            rc = p.wait(timeout=left)
        except BaseException as ex:  # cq: broad-except the time-out, or the launcher's stop: the check's group goes first
            with contextlib.suppress(ProcessLookupError):
                os.killpg(p.pid, signal.SIGTERM)
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(p.pid, signal.SIGKILL)
                p.wait()
            if isinstance(ex, subprocess.TimeoutExpired):
                return False, "the launcher's check did not end within %d s" % left, True
            raise
        summary = []
        with contextlib.suppress(OSError):
            summary = (d / "summary").read_text(errors="replace").splitlines()
        ran = [l for l in summary if re.match(r"(\S+ rc=0 |PASSED )", l)]
        # 3: all passed, a command left UNRUN (check_once reads it so too), but only where something passed here
        if rc == 0 or (rc == 3 and ran):
            continue
        last = (summary or ["exit %d, no summary" % rc])[-1]
        return False, "the launcher's check did not pass (exit %d: %s)" % (rc, last[-200:]), False
    return True, None, False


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
    resolver = cli if vendor_road else "claude"
    rmodel = (model or model_for(cli)) if vendor_road else merge_model
    for jcli, jmodel in judges.get(resolver, ()):
        jmodel = jmodel or model_for(jcli)
        if jmodel == rmodel:
            continue
        if vendor_road and resolver == jcli == "antigravity" and (
                re.sub(r"-(?:low|medium|high|xhigh)$", "", jmodel) ==
                re.sub(r"-(?:low|medium|high|xhigh)$", "", rmodel)):
            continue
        if vendor_road:
            if jcli == "claude":
                continue   # a builder row runs no Claude, ever
            if features is None:
                features = features_here()
            if CLIS[jcli] not in features:
                continue
        return jcli, jmodel, None
    return None, None, ("no model but the resolver's (%s, %s) may judge a merge on this row: the merge holds"
                        % (resolver, rmodel))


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
