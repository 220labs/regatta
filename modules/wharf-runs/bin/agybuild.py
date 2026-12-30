"""Antigravity on the vendor launcher's road; the harness adapter owns its argv.

A private per-run home keeps the builder's conversation between turns, and
holds only its vendor sign-in, Regatta guards and, where sheep gate wrote them, its reporting
entries. No model call at pre-flight.
"""
import contextlib
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import queue
import stat
import subprocess
import sys
from sys import exc_info
import tempfile
import threading
import time
import uuid
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple, Union

from harness_adapters import agy, codex
import buildend
import common
import ghgate
import session_lineage
import login_road
import renderrelay
import vendorbox   # the core's launcher (its hooks/ folder, beside common): one box for every vendor turn

MODEL = "gemini-4-neon-high"   # the shipped default where no role row answers (vendorlib.preflight_model): Neon, where Claude's is Opus or Fable
MESSAGE_CAP = 64 * 1024
GH_START: Dict[str, Any] = {}   # {worktree: ghgate.start()'s facts}, one reading for all of this launcher's turns there
RESULT_GRACE = 10   # s: after the result event, how long the turn waits for agy's stdout to close
MODELS_TIMEOUT = 30   # s: how long pre-flight waits on `agy models`
# check_ci.LOCAL_BOUND allows 30 min of local check work; use that even without an open tool.
# An ACTIVE tool gets the adapter's full PASS_TIMEOUT_S (2 h): prefer waiting to cutting working checks.
SILENCE_LIMIT = 1800
TOOL_SILENCE_LIMIT = agy.PASS_TIMEOUT_S


class Error(RuntimeError):
    pass


class _NoInit(Error):
    """A start that sent nothing; closing checks may still replace it with a hold."""


class Silent(Error):
    """A dropped event stream; the existing failed-vendor retry owns its next try."""


class Held(Error):
    """A turn that changed what the launcher's own git trusts, or a reviewer that wrote: no retry answers it, and the
    launcher runs no more git in that worktree (vendorlib.Tainted: no push, no review record)."""


class LimitsHeld(Error):
    """Antigravity row is over its 5-hour or weekly ceiling, or has no fresh quota reading (fail-closed)."""
    login = ""   # the authorized login refused, its published id (identity_ref), where the gate knew it
    undated_at = None   # when the reading that refused it was taken (epoch), where that refusal names no reset
    owner = False   # refused on the owner's published word of the login, not on this home's own reading


# account's judge reasons a person settles, not a reset (its _judge: same login, limits unknown, a rule not a number)
PERSON_REFUSAL_RE = re.compile(r"(same login as |limits unknown|rules\.\w+ .* is not a number)")


class LimitsSpent(LimitsHeld):
    """The login is spent: lighthouse's judge() refused its own reading (its own bars included) on a ceiling, a lock or
    a cooldown, or the owner's reading of that login refused it (agy-two-logins S2) (never a
    sign-in, the login's end, paid overage or a rule that does not read: PERSON_REFUSAL_RE). The one LimitsHeld
    that is a usage limit (account-drain S5: vendorlib's LimitStop, the build back in the queue); every other one, a
    fence or a reading that is unknown, is a hold a person reads."""


PREFLIGHT_LIMIT = "usage limit: "   # preflight's words for LimitsSpent, which dispatch's pre-flight road reads


def _sheep():
    tool = common.tool("sheep")
    if not tool:
        raise Error("sheep is absent")
    return common.load_source("builder_sheep", str(tool))


def builder_hooks_ok(cli, cfg, guards):
    """Only our guards and, optionally, the exact entries keel's sheep gate writes.

    Loading the writer also resolves its installed gate and sessionpipe seed. No
    substring command match grants trust to a wrapper or another hook in a group.
    A missing or older keel keeps the guards-only road.
    """
    if cfg == guards:
        return True
    try:
        want = _sheep().builder_hooks(cli)
    except Exception:   # an absent API, unreadable seed or refused shape never widens trust
        return False
    if cli == "antigravity":
        return cfg == dict(guards, **want)
    own = guards["hooks"]["PreToolUse"]
    groups = want["hooks"]["PreToolUse"]
    # vendor-hooks apply and sheep gate may run in either order, each appending its own group.
    return any(cfg == {"hooks": dict(want["hooks"], PreToolUse=order)}
               for order in (own + groups, groups + own))


GUARD_RETRIES = (0.05, 0.1, 0.2, 0.4)   # s: a sweep's fast-forward and its vendor-hooks apply


def _guards_once():
    why = agy._guards_why()
    if why:
        raise Error(why)
    try:
        cfg = json.loads((Path(agy._gemini()) / "config/hooks.json").read_text())
    except (OSError, ValueError) as ex:
        raise Error("agy builder guards do not read (vendor-hooks apply)") from ex
    tool = common.tool("vendor-hooks")
    if not tool:
        raise Error("vendor-hooks is absent")
    vh = common.load_source("agy_builder_vendor_hooks", str(tool))
    if not builder_hooks_ok("antigravity", cfg, vh.plan_ag({})[0]):
        raise Error("agy builder needs regatta's guards alone or with sheep gate reporting (vendor-hooks apply, then sheep gate)")
    return cfg


def owner_of(name):
    """NAME's passwd entry (pw_uid, pw_dir); a test stands in for it."""
    return pwd.getpwnam(name)


def builder_wall(cli="agy"):
    """Linux: None where this uid is a builder user walled off from its owner, else why (the Argon design's D1,
    answered B for Linux nodes on 2026-11-07). An agy build never runs as a node's own user, which holds the owner's
    knowledge repos, the Claude logins, its .codex and the gh token: the wall is the kernel's, not a guard's word, so a
    builder that can list or search its owner's home is refused before any turn. The owner is the make receipt's
    (`wharf-runs/builder-source`, builder-host's; dispatch-rc's builder_state reads the same file). The rule is the
    harness adapter's (agy.builder_wall), which the harness road meets too: one wall for both agy roads. CLI names the
    vendor in the reasons: the vendor road's Codex pre-flight asks it as "codex" (vendorlib.preflight, since
    linux-builder-host); the Codex harness road does not ask it yet (TODO.md [agy-linux-host])."""
    return agy.builder_wall(owner_of=lambda name: owner_of(name),
                            linux=codex._fence().sys.platform.startswith("linux"), cli=cli)


def guards():
    for delay in (*GUARD_RETRIES, None):
        try:
            return _guards_once()
        except Error as ex:
            if delay is None or "vendor-hooks apply" not in str(ex):
                raise
            time.sleep(delay)


def _reporting(cfg):
    """Reporting must keep the builder's policy home, sink, outbox and lasting privacy denials,
    rather than resolving their HOME defaults inside the disposable login box."""
    if "sessionpipe" not in cfg:
        return {}
    sheep = None
    try:
        sheep = _sheep()
        return sheep.reporting_env()
    except Error:
        raise
    except Exception as ex:   # a link loop, a half-moved keel: a clean refusal, never a traceback
        if sheep is not None and isinstance(ex, sheep.Refused):
            raise Error(str(ex)) from ex
        raise Error("sheep gate reporting does not resolve: %s" % ex) from ex


PICKED_LOGINS = {}
ACTIVE_LOGINS = {}
SERVED_LOGINS = {}   # successful turns by login, scoped to the outer home (opening a home serves no turn)


@contextlib.contextmanager
def home(wt):
    cfg = guards()
    reporting = _reporting(cfg)
    f = codex._fence()
    picked = PICKED_LOGINS.get(str(wt))
    source = picked.get("home") if picked else None
    picked_file = source and login_road.signin_path("antigravity", source).is_file()
    # Never use agy_secret's fallback to the owner's login keychain. macOS: the builder's own sign-in file, else its
    # keychain. Linux reads only the builder user's own native file (builder_signin_read checks its ownership and
    # modes), and only behind the wall (builder_wall).
    # A fileless native pick can still fall back to agy_secret, so only a picked file bypasses this guard.
    if not picked_file and f.sys.platform == "darwin" and not f.builder_signin_file() and not (Path.home() / f.BUILDER_KC).is_file():
        raise Error("agy builder sign-in is absent: neither its own %s nor the builder keychain" % f.AGY_SIGNIN_FILE)
    why = builder_wall()
    if why:
        raise Error(why)
    try:
        # the home outlives one turn (the conversation between turns): vendorbox makes its folder and hands it to the
        # fence's drop_box at the end, the fence the codex adapter loads (a suite stands in for it there)
        with vendorbox.home("agy-build.", f.drop_box) as box:
            env, _, _ = f._home_agy(box, source_home=source) if source else f._home_agy(box)
            h = Path(env["HOME"])
            gemini = h / ".gemini"
            hooks_text = json.dumps(cfg)
            (gemini / "config/hooks.json").write_text(hooks_text)
            (gemini / "GEMINI.md").write_text("Read AGENTS.md, and the trap files its Traps index names (.claude/rules/traps-*.md) for the paths you touch, before editing.\n")
            # the guards inside the turn read the launcher's config dir and registry, never the box's empty HOME's
            env.update(reporting)
            # No PYTHONNOUSERSITE here: child_env passes every key to the turn, whose python3 needs the builder's user
            # site (PyYAML, turn()'s PYTHONUSERBASE). The gate's own interpreter is issue [sheep-builders] (3).
            env.update(GEMINI_CLI_HOME=str(gemini),
                       GIT_CONFIG_GLOBAL=os.environ.get("GIT_CONFIG_GLOBAL") or str(Path.home() / ".gitconfig"),
                       REGATTA_CONFIG=os.environ.get("REGATTA_CONFIG") or str(common.CONFIG),
                       _hooks_json=hooks_text, _login_wt=str(wt))   # _login_wt: the key this home's login is held by
            if os.environ.get("CLAUDE_REPOS_JSON"):
                env["CLAUDE_REPOS_JSON"] = os.environ["CLAUDE_REPOS_JSON"]
            previous = ACTIVE_LOGINS.get(str(wt))
            if picked:
                ACTIVE_LOGINS[str(wt)] = picked
            if previous is None:
                SERVED_LOGINS[str(wt)] = set()
            try:
                yield env
            finally:
                if previous is None:
                    ACTIVE_LOGINS.pop(str(wt), None)
                    SERVED_LOGINS.pop(str(wt), None)
                else:
                    ACTIVE_LOGINS[str(wt)] = previous
    except f.FenceError as ex:
        raise Error(str(ex)) from ex


def user_base():
    """The builder's own Python user base, read with its real HOME (the python3 its PATH runs first, as the turn's
    tools do; this launcher's own when none answers)."""
    try:
        r = subprocess.run(["python3", "-c", "import site; print(site.getuserbase())"], capture_output=True, text=True,
                           timeout=30, stdin=subprocess.DEVNULL)
        got = r.stdout.strip().splitlines()
        if r.returncode == 0 and got:
            return got[-1].strip()   # the last line, as builder-host reads it
    except (OSError, subprocess.TimeoutExpired):
        pass
    import site
    return site.getuserbase()


def child_env(home, *, child_id=None):
    # the depth _child_env just raised stays (vendorbox.turn_env keeps DEPTH_KEYS): harness and dispatch stop a chain
    # by it; the per-run home's own keys (no `_` ones: the launcher's) over the adapter's, then the unattended marker
    return vendorbox.turn_env(agy._child_env(child_id=child_id), drop=("CODEX_HOME",),
                              add={k: val for k, val in home.items() if not k.startswith("_")})


def session_env(prompt, conversation=None):
    """The turn's name for keel's sheep_gate: PLAN_SESSION_NAME, the `<verb>-<topic>` the launcher wrote on the prompt's
    first line, so the board shows from the first event what the transcript's first ask says at the turn's end, and
    PLAN_SESSION_LAUNCH, an id of this one start, so no other session under this environment takes the name. {} for a
    prompt that leads with none, and for a continued conversation, whose transcript has it."""
    first = str(prompt).partition("\n")[0]
    named = not conversation and re.fullmatch(r"[a-z]+-\S+", first) and first.partition("-")[0] in common.SESSION_VERBS
    return {"PLAN_SESSION_NAME": first, "PLAN_SESSION_LAUNCH": uuid.uuid4().hex} if named else {}


SLOT_BYTES = 64 << 10
SLOT_FRESH = 1200


def _slot_json(path, uid):
    import stat
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | os.O_NONBLOCK)
    try:
        fs = os.fstat(fd)
        if not stat.S_ISREG(fs.st_mode) or fs.st_uid != uid or fs.st_size > SLOT_BYTES:
            raise ValueError("slot-share file owner or type differs")
        data = json.loads(os.read(fd, SLOT_BYTES + 1).decode())
        if not isinstance(data, dict):
            raise ValueError("slot-share is no object")
        return data
    finally:
        os.close(fd)


def _builder_fence_gate(wt):
    """The owner's fresh routing permission, with each login's own bars and the owner's verdict on that login where
    its reading can say; never the owner's own lend bar or exhaustion records."""
    return _builder_fence(wt)[0]


def _builder_fence(wt: str) -> tuple:
    """_builder_fence_gate's read: (fresh refs, expired refs, the stale words, the oldest stamp this fence stands on, bar
    a carried ref's own `at`). An expired ref is a login the owner
    carried past a spent refresh budget and whose own `at` aged past SLOT_FRESH: never a grant, but no revocation
    either, so a caller meeting that login says the owner cannot say (OwnerUnsure), never that it is unauthorized."""
    import pwd
    import stat
    _, torn = common.read_registry()
    if torn:
        raise LimitsHeld("owner's fence: limits unknown (scope registry unreadable)")
    key = common.repo_key((common._checkout_of(wt) if wt else None) or wt)
    if not key:
        raise LimitsHeld("owner's fence: limits unknown (worktree repo key unknown)")
    try:
        marker = common.CONFIG / "wharf-runs/builder-source"
        if not os.path.lexists(marker):
            raise ValueError("no accounts registry here and no builder-source receipt")
        source = _slot_json(marker, marker.parent.stat().st_uid)
        share_raw = (common.config_line("wharf-runs/slot-share") or "").strip()
        share = os.path.expanduser(share_raw) if share_raw.startswith(("/", "~")) else None
        owner_name = source.get("owner")
        if not share or not isinstance(owner_name, str) or owner_name in ("", ".", "..") or "/" in owner_name:
            raise ValueError("invalid owner slot-share configuration")
        uid = pwd.getpwnam(owner_name).pw_uid
        st = os.lstat(os.path.join(share, owner_name))
        if not stat.S_ISDIR(st.st_mode) or st.st_uid != uid:
            raise ValueError("slot-share directory owner differs")
        owner = _slot_json(os.path.join(share, owner_name, "runs.json"), uid)
        if type(owner.get("at")) is not int or not (0 <= time.time() - owner["at"] <= SLOT_FRESH):
            raise ValueError("owner publication missing or stale")
        if type(owner.get("cap")) is not int or not (0 <= owner["cap"] <= 999):   # 0: a pause of new starts, which this running build is not
            raise ValueError("owner publication missing or stale")
    except Exception as ex:   # noqa: BLE001 — fail closed on missing/stale/torn builder state
        raise LimitsHeld("owner's fence: limits unknown (%s)" % ex) from ex
    return fence_verdict(owner, key, time.time())


def fence_verdict(owner: dict, key: str, now_t: float) -> tuple:
    """_builder_fence's answer for repo KEY from OWNER, an owner's runs.json as read, at NOW_T; LimitsHeld where it does not
    grant. The owner's own park pass judges its publication by it too (redrive's routing proof)."""
    import math
    ag = owner.get("antigravity")
    if not isinstance(ag, dict):
        raise LimitsHeld("owner's fence: limits unknown (no owner slot-share Antigravity publication)")
    at = ag.get("at")
    if isinstance(at, bool) or not isinstance(at, (int, float)) or not math.isfinite(at) or not (-60 <= now_t - at <= SLOT_FRESH):
        raise LimitsHeld("owner's fence: limits unknown (owner slot-share Antigravity publication is stale or missing timestamp)")
    fence = ag.get("fence")
    if not isinstance(fence, dict) and ag.get("eligible") is False and ag.get("repos") == {} and ag.get("why"):
        # The publisher's early returns (no enabled row, a torn registry, no account tool) carry their reason in
        # `why` and no fence: say that reason, never "stale". Nothing here grants; a legacy publication with
        # repo verdicts still holds below as missing.
        why = str(ag["why"])
        raise LimitsHeld("owner's fence: %s" % (why if why.startswith("limits unknown") else "limits unknown (%s)" % why))
    at = fence.get("at") if isinstance(fence, dict) else None
    if isinstance(at, bool) or not isinstance(at, (int, float)) or not math.isfinite(at) or not (-60 <= now_t - at <= SLOT_FRESH):
        raise LimitsHeld("owner's fence: limits unknown (routing verdict is stale or missing)")
    repos = fence.get("repos")
    rv = repos.get(key) if isinstance(repos, dict) else None
    if not isinstance(rv, dict):
        raise LimitsHeld("owner's fence: limits unknown (owner slot-share has no routing verdict for %s)" % key)
    stale = "owner's fence: limits unknown (routing verdict for %s is stale or missing)" % key
    bad_at = lambda v: (isinstance(v, bool) or not isinstance(v, (int, float))
                        or not (abs(v) <= 2 ** 53 if isinstance(v, int) else math.isfinite(v)) or now_t - v < -60)
    if "at" in rv and (bad_at(rv["at"]) or now_t - rv["at"] > SLOT_FRESH):
        raise LimitsHeld(stale)
    if rv.get("eligible") is not True:
        raise LimitsHeld("owner's fence: %s" % (rv.get("why") or "limits unknown (routing verdict refused)"))
    import login_road
    refs = rv.get("logins")
    # dispatch-rc publishes logins carried past a spent budget apart, each with its own `at` (an older builder reads
    # `logins` alone, so a carry never reaches it)
    kept = rv.get("carried", [])
    if (not isinstance(refs, list) or not isinstance(kept, list) or not (refs or kept)
            or not all(login_road.valid_identity(r) for r in refs + kept)):
        raise LimitsHeld("owner's fence: limits unknown (authorized login identity missing)")
    if not all("at" in r for r in kept):
        raise LimitsHeld(stale)
    refs = refs + kept
    # a carried login ahead of a fresh one in the owner's walk comes with `order`, the ids in the walk's order
    # (dispatch-rc's _antigravity_fences): _homes_in_walk tries homes in this list's order, and `logins` then `carried`
    # would put the walk's second login first while the first still has room. An `order` that does not read is none.
    order = rv.get("order")
    if isinstance(order, list) and all(isinstance(i, str) for i in order):
        refs.sort(key=lambda r: order.index(r["id"]) if r["id"] in order else len(order))
    # each login's own limits verdict and bars by the owner's rules (dispatch-rc's _antigravity_room): an absent room
    # is the owner unable to say, never a grant of more than the builder's own probe; whatever is present must read
    if not all(_login_verdict_reads(r) for r in refs):
        raise LimitsHeld("owner's fence: limits unknown (an authorized login's limits verdict does not read)")
    if any("at" in r and bad_at(r["at"]) for r in refs):
        raise LimitsHeld(stale)
    fresh_refs = [r for r in refs if "at" not in r or now_t - r["at"] <= SLOT_FRESH]
    if not fresh_refs:
        raise LimitsHeld(stale)
    return fresh_refs, [r for r in refs if r not in fresh_refs], stale, min(
        owner["at"], ag["at"], fence["at"], rv.get("at", fence["at"]))


BAR_KEYS = ("week_soft_max", "week_max", "week_hard_max", "window_soft_max", "window_max", "free_below",
            "window_hard_max", "pace_headroom")   # dispatch-rc's _AGY_BAR_KEYS, old aliases as written
# the owner's refusals that are a person's word (dispatch-rc's _AGY_PERSON_WHY, and paid overage): held, never requeued
OWNER_PERSON_WHY = ("extra usage", "a ceiling rule does not read", "antigravity row shares another row's login")


def _login_verdict_reads(ref):
    """A published login ref's `room`, `why` and `bars` read: room a bool where present, false with a reason; bars an
    object of BAR_KEYS, each a finite number (a carried `at` is _builder_fence's to judge: an int too large for a float
    must read as stale, never raise)."""
    import math
    if "room" in ref and (type(ref["room"]) is not bool or (ref["room"] is False and not isinstance(ref.get("why"), str))):
        return False
    bars = ref.get("bars", {})
    return isinstance(bars, dict) and all(k in BAR_KEYS and not isinstance(v, bool) and isinstance(v, (int, float))
                                          and math.isfinite(v) for k, v in bars.items())


class _StaleLogin(Exception):
    """A builder home signed in to a login the owner's verdict carried and let expire (_builder_fence's expired refs)."""


class _OtherLogin(ValueError):
    """A builder home signed in to a login the owner did not authorize for this repo: no home of the walk's."""


def _ahead_of_window_pace(acct, a, lim, at):
    """The words for a login whose 5-hour window would lock before it resets, judged at the reading's own time; ""
    for one that would not; None where the figures cannot tell. A preference only, never a refusal."""
    import math
    try:
        if acct.no_five_hour(a, lim):
            return ""
        used = lim.get("five_hour")
        if type(used) not in (int, float) or not 0 <= used <= 100:
            return None
        if used < 30:
            return ""   # whatever the reset: an idle window names none
        pace = acct.pace(lim, at)
        if type(pace) not in (int, float) or not math.isfinite(pace):
            return None
        return "5h %g%% ahead of pace %.1f%%; would lock before reset" % (used, pace) if used > pace else ""
    except (AttributeError, TypeError, ValueError, OverflowError):
        return None


def _builder_own_limits_gate(home=None, refs=None, stale=None, cached=False, running=False):
    """Probe a builder home, bind its email to the authorized row and judge its own limits.

    No synthetic accounts.json, owner row, Orca card or sign-in file read. agy alone
    reads the selected sign-in. A failed probe can use this home's reading for at most
    SLOT_FRESH, the same freshness bound as the owner's publication. STALE, (expired refs, words) from
    _builder_fence: a home signed in to one of those logins raises the words, the owner unable to say.
    CACHED reads the home's last reading alone, whatever its age, and starts no agy (builder_room, the claim's ask).
    RUNNING relaxes only the window pair's soft bar, an owner's typed soft refusal included, and only under the 5-hour
    hard ceiling the owner sends with the login's bars (`window_hard`): without that number the soft bar stands.
    """
    try:
        tool = common.tool("account")
        if not tool:
            raise ValueError("account tool missing")
        acct = common.load_source("agy_builder_account", str(tool))
        # The owner's publication grants routing for an identity, never a drain lift. The builder's own probe and
        # exhaustion, judged by the login's own bars where the owner publishes them, decide whether this home has room.
        a = {"label": "builder-agy", "provider": "antigravity", "home": Path(home) if home else acct.run_home("antigravity"),
             "rules": {"drain": False}}
        if not a["home"].is_dir():
            raise ValueError("builder agy home missing")
        c = acct.read_cache(a)
        # A re-login's log invalidates a cached reading of another login, even inside CACHE_S.
        email, email_at = acct.agy_email_at(a["home"])
        if (c and email and (email_at is None or email_at >= c["at"])
                and str(c["limits"].get("email") or "").lower() != email.lower()):
            c = None
        fresh = c and 0 <= acct.now() - c["at"] and (cached or acct.now() - c["at"] < acct.CACHE_S)
        lim, at = (acct.rolled(c["limits"]), c["at"]) if fresh else (None, None) if cached else acct.agy_read(a)
        if lim is None and c and 0 <= acct.now() - c["at"] <= SLOT_FRESH:
            lim, at = acct.rolled(c["limits"]), c["at"]
        if lim is None:
            raise ValueError("no own agy probe answered, none fresh cached")
        selected = owner_bar = None
        if refs:
            import login_road
            digest = login_road.email_digest(lim.get("email") or email)
            if not digest:
                raise ValueError("this home's sign-in names no address")   # it may be an authorized login's
            selected = next((r for r in refs if r["email_sha256"] == digest), None)
            if not selected and stale and any(r["email_sha256"] == digest for r in stale[0]):
                raise _StaleLogin(stale[1])
            if not selected:
                raise _OtherLogin("this home's sign-in is not an authorized login")
            # the login's own bars (a 70% week, say) on this home's own reading, which default rules would pass
            a["rules"].update(selected.get("bars") or {})
            if selected.get("room") is False:
                # the owner's reading of this very login refuses it: spent, so the next home is tried and the build
                # requeues if none (a person's refusal holds, below)
                owner_bar = "own login: owner's bar: %s" % selected["why"]
        # A fresh native probe vouches for its sign-in even when a previous run's log names an older one.
        a["email"] = lim.get("email") or email
        t = acct.now()
        running = running and hasattr(acct, "WindowSoftRefusal")   # an older lighthouse keeps the limits it knows
        if running and selected:
            # the bars alone may lack the ceiling the owner judges by (budgets.json, a live line): the lower one stops it
            hard = selected.get("window_hard") if selected.get("bars") else None
            running = isinstance(hard, (int, float)) and not isinstance(hard, bool)
            if running:
                a["rules"]["window_hard_max"] = min(hard, a["rules"].get("window_hard_max", hard))
        ok, why = acct.judge(a, lim, t, at=at, **({"window_soft": False} if running else {}))
        # a reading with no 5-hour window has no figure to hold under that ceiling: the owner's refusal stands
        if ok and running and selected and selected.get("window_soft") is True and lim.get("five_hour") is not None:
            owner_bar = None
        # a person's refusal (a sign-in, the login's end, paid overage, an unknown reading, a rule that does not read)
        # is no spent plan: only a ceiling, a lock or a cooldown on a reading requeues as a limit (S5's build review)
        person = not ok and bool(acct.login_refusal(a) or acct.login_end_refusal(a, t) or acct.overage_on(lim)
                                 or PERSON_REFUSAL_RE.match(str(why)))
    except _StaleLogin as ex:
        raise LimitsHeld(str(ex)) from ex
    except Exception as ex:   # noqa: BLE001 — a missing peer or unreadable builder state never grants a build
        raise LimitsHeld("own login: limits unknown (%s)" % ex) from ex
    refused = None
    if not ok:
        refused = (LimitsHeld if person else LimitsSpent)("own login: %s" % why)
        refused.undated_at = undated(why, lim, at)
    elif owner_bar:
        refused = (LimitsHeld if selected["why"].startswith(OWNER_PERSON_WHY) else LimitsSpent)(owner_bar)
        refused.owner = True
    if refused:
        refused.login = selected["id"] if selected else ""
        raise refused
    if selected:
        return {"account": selected["id"], "email": a["email"], "home": str(a["home"]), "builder": True,
                "ahead": _ahead_of_window_pace(acct, a, lim, at)}


def _homes_in_walk(homes: list, refs: list) -> list:
    """The builder's homes in the owner's walk order. The owner publishes its authorized logins in its registry's walk
    (dispatch-rc's _antigravity_fences), the preference among homes with room (a start may defer one ahead of its window's
    pace): the walk's first login ahead of its second (the owner, 2026-12-14). Folder order would put agy's own home first
    whichever login it holds, and on the Macs that home holds the walk's second. Each home is placed by its sign-in's address, never by folder
    name, and never by reading the sign-in file (agy alone reads it): agy's log, unless a cached reading is newer than
    the log, the rule _builder_own_limits_gate judges the home by (a probe logs to a file of its own and a delivered
    sign-in writes no log, so a home's log can name a login it no longer holds). A home whose address reads neither
    way goes first: a probe that answers teaches it, where last would starve a home never used. Ordering only, never
    a grant: each home is still judged in full, and any failure keeps the folder order."""
    try:
        import login_road
        tool = common.tool("account")
        if not tool or len(homes) < 2:
            return homes
        acct = common.load_source("agy_builder_account", str(tool))
        rank = {r["email_sha256"]: i for i, r in reversed(list(enumerate(refs)))}

        def place(home: Path) -> int:
            email, email_at = acct.agy_email_at(home)
            c = acct.read_cache({"home": home})
            cached = c and c["limits"].get("email")
            if cached and (not email or (email_at is not None and email_at < c["at"])):
                email = cached
            digest = login_road.email_digest(email) if isinstance(email, str) else None
            return -1 if digest is None else rank.get(digest, len(refs))
        return sorted(homes, key=place)   # stable: ties keep the folder order
    except Exception:   # noqa: BLE001  # cq: broad-except an order that does not read leaves the folder order, which every home still passes
        return homes


def _walk_homes(refs: list) -> list:
    """This builder's agy homes, its native one and each delivered login's, in the owner's walk order."""
    homes = [login_road.native_home("antigravity")]
    homes += sorted((Path.home() / ".regatta-logins").glob("*/" + login_road.facts("antigravity")["dir"]))
    return _homes_in_walk(homes, refs)


def _builder_limits_gate(wt):
    """Both halves of the builder pre-flight, with the owner's fence checked before an own-login probe."""
    refs, expired, stale, _ = _builder_fence(wt)
    active = ACTIVE_LOGINS.get(str(wt))
    if active:
        if any(r["id"] == active["account"] for r in expired) and all(r["id"] != active["account"] for r in refs):
            # the owner carried this login past a spent budget and its verdict aged out: unknown, never revoked
            raise LimitsHeld(stale)
        refs = [r for r in refs if r["id"] == active["account"]]
        if not refs:
            raise LimitsHeld("owner's fence: the running build's login is no longer authorized")
        homes = [Path(active["home"])]
    else:
        homes = _walk_homes(refs)
    last = unsure = None
    deferred = []
    for home in homes:
        try:
            # a running build's home is judged by its own login alone: an expired sibling it now holds is no unknown
            picked = _builder_own_limits_gate(home, refs, (expired, stale) if expired and not active else None,
                                             **({"running": True} if active and active["account"] in
                                                SERVED_LOGINS.get(str(wt), ()) else {}))
        except LimitsHeld as ex:
            if str(ex) == stale and not isinstance(ex, LimitsSpent):
                unsure = unsure or ex
            elif last is None or isinstance(ex, LimitsSpent):
                last = ex
            continue
        if active:
            break
        if any(d["account"] == picked["account"] for d in deferred):
            continue   # another home of a login already passed over, whatever its older reading says
        if picked["ahead"]:
            deferred.append(picked)
            continue
        if picked["ahead"] is None and deferred:
            continue   # a login whose window cannot be told displaces none
        break
    else:
        picked = deferred[0] if deferred else None
    if picked is not None:
        if deferred and picked is not deferred[0]:
            picked["spare"] = deferred[0]   # preflight's, should this login fail a later check
            for passed in deferred:
                # builder_room's opaque login label: the shared publication carries no labels or addresses.
                print("agy: passed over agy-%s: %s" % (passed["account"][:8], passed["ahead"]), file=sys.stderr)
        PICKED_LOGINS[str(wt)] = picked
        return picked
    # a spent fresh login waits as a limit; else a home on an expired carried login is the owner unable to say
    raise (last if isinstance(last, LimitsSpent) else unsure) or last or LimitsHeld("own login: no builder home matches an authorized login")


HOME_READ_S = 60   # s: about the longest one home's live read takes (account's probe_agy: two tries of PROBE_TIMEOUT)
HOME_TRIED = "room-read.tried"   # in a home, its mtime the last live read begun for the claim's ask (builder_room)
# s: how long a spent reading that names no reset may hold a claim. A home that answers is read again every hour of its
# hold, so an older one is a home that no longer does (signed out), and nothing else would end its hold
UNDATED_S = 2 * 3600
_DATED_RE = re.compile(r"(?:resets|cooling down until) [A-Z]")   # account's when(), "?" where the reading names no time


def undated(why: str, lim: Dict[str, Any], at: float) -> Optional[float]:
    """AT, when reading LIM was taken, where its refusal WHY (account's judge) names no reset, else None. A lock prints the
    week's reset where its own window has none, which is no end of that lock."""
    named = any(lim.get(w + "_resets") for w in lim.get("locked") or []) if str(why).startswith("locked by") \
        else _DATED_RE.search(str(why))
    return None if named else at


def _home_tried(home: Path) -> float:
    try:
        return (home / HOME_TRIED).stat().st_mtime
    except OSError:
        return 0.0


def builder_room(wt: str, live: bool = False, budget: float = 0) -> Optional[Tuple[int, Dict[str, Any]]]:
    """The fire's walk for WT (_builder_limits_gate) as the queue's claim asks it before it takes an agy build, in the
    shape of `account pick --json` (queue-root-cause S38): (0, {}) where a home has room; (3, {"skipped": [[login,
    why], …], "owner": [at, …]}) where every authorized home's reading is spent, "owner" beside each row when the owner's word
    that refused it was published (it stands SLOT_FRESH from then), None where the home's own reading did; None where the claim cannot tell and goes on: a fence that refuses or does not read, an authorized home
    with no reading or held for a person, no home at all. It reads each home's cached reading alone, whatever its age
    (UNDATED_S for one that names no reset); LIVE runs the fire's own reader on each home, which caches what it read, and
    starts none that BUDGET (s) could not hold: a home left unread is no answer. The home tried longest ago is read
    first, so one whose agy hangs costs the others one hour's read, not every hour's. It picks nothing (PICKED_LOGINS):
    the fire walks again. A login is named by the first digits of its published id, as the words go
    on the host's row, where the owner's label for it does not."""
    end = time.monotonic() + budget
    try:
        refs, expired, stale, said_at = _builder_fence(wt)
    except LimitsHeld:
        return None
    spent: List[List[str]] = []
    owner: List[Optional[float]] = []
    unsaid = False
    homes = [h for h in _walk_homes(refs) if h.is_dir()]   # a home with no folder: no login was ever here
    for home in sorted(homes, key=_home_tried) if live else homes:
        if live:
            if time.monotonic() + HOME_READ_S > end:
                unsaid = True
                break
            with contextlib.suppress(OSError):
                (home / HOME_TRIED).touch()
        try:
            _builder_own_limits_gate(home, refs, (expired, stale) if expired else None, cached=not live)
        except LimitsSpent as ex:
            if ex.undated_at is not None and time.time() - ex.undated_at > UNDATED_S:
                unsaid = True
                continue
            owner.append(min([said_at] + [r["at"] for r in refs if r["id"] == ex.login and "at" in r]) if ex.owner else None)
            spent.append(["agy-" + ex.login[:8], re.sub(r"^own login: (?:owner's bar: )?", "", str(ex))])
        except LimitsHeld as ex:
            unsaid = unsaid or not isinstance(ex.__cause__, _OtherLogin)
        else:
            return 0, {}
    return (3, {"skipped": spent, "owner": owner}) if spent and not unsaid else None


def identity(wt):
    """The Antigravity row's ceiling/ownership verdict and the domain/email agy must be signed in to.
    Judges 5-hour and weekly ceilings via `account pick --provider antigravity` where `accounts.json`
    exists. On a builder (exit 4 on an open repo), the owner's `slot-share` decides routing
    and the authorized builder home's probe/cache and exhaustion decide limits via `judge()`, by the login's own
    bars where the owner publishes them, and the owner's verdict on that login where its reading can say."""
    domain = "".join(agy._config_first("wharf-runs/agy-domain").split()).lower()
    if not domain:
        raise Error("wharf-runs/agy-domain is not set")
    fenced = agy._fenced_why(str(wt))
    class Context:
        def fail(self, why, code):
            raise Error(why)
    acct = agy._account_tool(Context())
    if not acct:
        if fenced:
            raise Error("bin/account is not here to name an Antigravity login: nothing started")
        picked = _builder_limits_gate(wt)
        return picked["account"], domain, picked["email"]
    active = ACTIVE_LOGINS.get(str(wt))
    if not active:
        PICKED_LOGINS.pop(str(wt), None)
    preferred = ["--prefer", active["account"]] if active else []
    try:
        r = subprocess.run([acct, "pick", "--provider", "antigravity", "--repo", str(wt), "--json"] + preferred,
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as ex:
        raise LimitsHeld("limits unknown (account pick --provider antigravity failed: %s)" % type(ex).__name__) from ex
    if r.returncode == 4 and not fenced:
        if active and not active.get("builder"):
            raise LimitsHeld("own login: the selected row's registry is no longer available")
        picked = _builder_limits_gate(wt)
        return picked["account"], domain, picked["email"]
    try:
        d = json.loads(r.stdout) if r.stdout.strip() else None
    except ValueError as ex:
        raise LimitsHeld("limits unknown (account pick --provider antigravity returned unreadable JSON)") from ex
    if r.returncode or not isinstance(d, dict) or not d.get("account"):
        skipped = (d or {}).get("skipped") if isinstance(d, dict) else None
        why = "; ".join("%s: %s" % tuple(x[:2]) for x in skipped or [] if isinstance(x, list) and len(x) >= 2) \
            or (r.stderr or "").strip()[:300] or ("limits unknown (account pick exit %d)" % r.returncode)
        raise LimitsHeld(why)
    if d.get("provider") not in (None, "antigravity"):
        raise Error("account pick gave %s, a %s login, not an Antigravity one" % (d["account"], d.get("provider")))
    if active and active["account"] != d["account"]:
        raise LimitsSpent("own login: the picked login no longer has room; a new run must choose another home")
    selected_home = d.get("home") or (d.get("env") or {}).get("GEMINI_CLI_HOME")
    if selected_home:
        if not Path(selected_home).is_absolute():
            raise LimitsHeld("picked login's home is not absolute")
        if active and Path(selected_home).resolve() != Path(active["home"]).resolve():
            raise LimitsHeld("own login: the selected row's home changed during the conversation")
        PICKED_LOGINS[str(wt)] = dict(d, home=selected_home)
    if fenced and d.get("owns") is not True:
        raise Error("%s: its text goes only to a login its tenant owns, and the live pick names %s, not one: nothing started"
                    % (fenced, d["account"]))
    raw_email = d.get("email") if isinstance(d.get("email"), str) else ""
    return d["account"], domain, raw_email.strip().lower() or None


def signed_in(who, domain, email=None):
    if not isinstance(who, str):
        return False
    w = who.strip().rstrip(".")
    return bool(w) and w.rpartition("@")[2].lower() == domain and (not email or w.lower() == email.strip().lower())


# The branch lines in the common config that git_trust leaves out (issue [agy-trust-config]): what `push -u` writes,
# `branch.<name>.remote` = origin and `.merge` = refs/heads/<name>, at those values only (another remote, URL or ref
# still moves it, as does `pushRemote` or `rebase`: an argless push or a pull would follow them). The turn's own branch
# too (2026-12-26): `dispatch --end` and the lifetime cap push it with -u while the turn still runs, then stop the run,
# whose after-turn check read the fleet's own two lines as the turn's. They name only the ref the launcher itself
# pushes; vendorcheckpoint's HARMLESS_BRANCH, judged before each push, leaves them out as well. On a sibling only,
# editors' notes git never reads, at any value (VS Code's merge base, the GitHub Pull Requests extension's and gh's PR
# keys): on the own branch no fleet push writes one, so one still holds.
PUSH_U = {b"remote": lambda name, value: value == b"origin",
          b"merge": lambda name, value: value == b"refs/heads/" + name}
EDITOR_NOTE_VARS = (b"vscode-merge-base", b"github-pr-owner-number", b"github-pr-base-branch", b"gh-merge-base")
HOOK_TEMPLATES_REL = (b"modules", b"wharf", b"templates", b"code", b"git-hooks")
HOOK_TEMPLATE_MAX = 1 << 20


def _real_b(b_path: bytes) -> Optional[bytes]:
    try:
        return os.path.realpath(b_path)
    except OSError:
        return None


def _inside_any(b_path: bytes, roots: Sequence[bytes]) -> bool:
    for r in roots:
        try:
            if os.path.commonpath([b_path, r]) == r:
                return True
        except ValueError:
            return True
    return False


def _untampered_root(raw: Union[str, Path], forbidden: Sequence[bytes]) -> Optional[Tuple[bytes, bytes]]:
    """(abspath, realpath) of RAW when neither it nor any prefix of it enters a folder the turn could write."""
    absp = os.fsencode(os.path.abspath(os.path.expanduser(str(raw))))
    rp = _real_b(absp)
    if rp is None or _inside_any(absp, forbidden) or _inside_any(rp, forbidden):
        return None
    cur = b"/"
    for part in [x for x in absp.split(b"/") if x]:
        cur = os.path.join(cur, part)
        rc = _real_b(cur)
        if rc is None or _inside_any(cur, forbidden) or _inside_any(rc, forbidden):
            return None
    return absp, rp


def _is_knowledge_repo(wt: Union[str, Path], common_dir: bytes, forbidden: Sequence[bytes]) -> bool:
    """Whether WT's clone gets wharf's knowledge hook templates (`pre-push-knowledge`, and `pre-commit` linked to
    `pre-commit-knowledge`): an untampered `repos.json` marks it `knowledge`, or `atlas/vault` names its primary."""
    if os.path.basename(common_dir) == b".git":
        real_primary: Optional[bytes] = os.path.dirname(common_dir)
    else:
        co = common._checkout_of(wt) if wt else None
        real_primary = _real_b(os.fsencode(str(co or wt)))
    if not real_primary:
        return False
    reg_path = common.repos_json()
    if reg_path and _untampered_root(reg_path, forbidden) is not None:
        reg, torn = common.read_registry(reg_path)
        if not torn and isinstance(reg, dict) and isinstance(reg.get("repos"), dict):
            keys = {k for k in (common.repo_key(os.fsdecode(real_primary)), common.repo_key(str(wt))) if k}
            for k, spec in reg["repos"].items():
                if not isinstance(spec, dict) or not spec.get("knowledge"):
                    continue
                if k in keys:
                    return True
                raw_p = spec.get("path")
                if isinstance(raw_p, str) and raw_p:
                    rp = _real_b(os.fsencode(os.path.expanduser(raw_p)))
                    if rp == real_primary:
                        return True
    if _untampered_root(common.CONFIG, forbidden) is not None:
        lines = common.config_lines("atlas/vault") or []
        raw_vault = (os.environ.get("ATLAS_VAULT")
                     or (os.environ.get(lines[2]) if len(lines) > 2 else None)
                     or (lines[1] if len(lines) > 1 else ""))
        if raw_vault and _real_b(os.fsencode(os.path.expanduser(raw_vault))) == real_primary:
            return True
    return False


def _template_source(forbidden: Sequence[bytes]) -> Optional[Tuple[bytes, bytes]]:
    """(abspath, realpath) of the untampered regatta checkout holding wharf's git-hook templates, never a tree the
    turn could write (FORBIDDEN)."""
    configured = os.environ.get("REGATTA_HOME") or common.config_line("home")
    if configured:
        seeds = [Path(configured).expanduser()]
    else:
        r = common.regatta_root()
        seeds = [r] if r else []
    cands: List[Path] = []
    for s in seeds:
        if s not in cands:
            cands.append(s)
        main = common._checkout_of(s)
        if main and Path(main) not in cands:
            cands.append(Path(main))
    for c in cands:
        pair = _untampered_root(c, forbidden)
        if pair and os.path.isdir(os.path.join(pair[1], *HOOK_TEMPLATES_REL)):
            return pair
    return None


def _read_untampered_template(rp: bytes, name: bytes) -> Optional[Tuple[int, bytes]]:
    """(mode_bits, bytes) of rp/modules/wharf/templates/code/git-hooks/<name> when every folder under rp is a real
    directory and the leaf is a plain file, else None."""
    cur = rp
    for part in HOOK_TEMPLATES_REL:
        cur = os.path.join(cur, part)
        try:
            st = os.lstat(cur)
        except OSError:
            return None
        if not stat.S_ISDIR(st.st_mode):
            return None
    leaf = os.path.join(cur, name)
    try:
        st = os.lstat(leaf)
        if not stat.S_ISREG(st.st_mode) or st.st_size > HOOK_TEMPLATE_MAX:
            return None
        fd = os.open(leaf, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
        try:
            fs = os.fstat(fd)
            if not stat.S_ISREG(fs.st_mode) or (fs.st_dev, fs.st_ino) != (st.st_dev, st.st_ino) or fs.st_size > HOOK_TEMPLATE_MAX:
                return None
            chunks = []
            total = 0
            while total <= HOOK_TEMPLATE_MAX:
                buf = os.read(fd, 65536)
                if not buf:
                    break
                chunks.append(buf)
                total += len(buf)
            return (fs.st_mode & 0o7777, b"".join(chunks)) if total <= HOOK_TEMPLATE_MAX else None
        finally:
            os.close(fd)
    except OSError:
        return None


def _fleet_hook_specs(knowledge: bool, forbidden: Sequence[bytes]) -> Dict[bytes, Tuple[Set[Tuple[bytes, int]], Set[bytes]]]:
    """{hook_name: ({(sha256_digest, size), ...} for 0o755 regular copies, {link_target, ...} for exact symlinks)}."""
    src = _template_source(forbidden)
    if not src:
        return {}
    absp, rp = src
    pp_tpl = b"pre-push-knowledge" if knowledge else b"pre-push"
    reg_ok: Set[Tuple[bytes, int]] = set()
    got = _read_untampered_template(rp, pp_tpl)
    if got is not None:
        reg_ok.add((hashlib.sha256(got[1]).digest(), len(got[1])))
    specs: Dict[bytes, Tuple[Set[Tuple[bytes, int]], Set[bytes]]] = {}
    if reg_ok:
        specs[b"pre-push"] = (reg_ok, set())
    if knowledge:
        pck = _read_untampered_template(rp, b"pre-commit-knowledge")
        if pck is not None and (pck[0] & 0o111) and not (pck[0] & 0o7002):
            links = {os.path.join(base, *HOOK_TEMPLATES_REL, b"pre-commit-knowledge") for base in (absp, rp)}
            specs[b"pre-commit"] = (set(), links)
    return specs


def _read_managed_hook(tag: bytes, b_path: bytes, h: Any) -> Optional[Tuple[Any, ...]]:
    """Hash one fleet-managed hook slot into H as add_entry does, reading it once without following a regular-file swap,
    and return its comparison tuple for git_trust_tainted."""
    h.update(tag + b"\0" + b_path + b"\0")
    try:
        st = os.lstat(b_path)
    except FileNotFoundError:
        h.update(b"-\0")
        return None
    mode = st.st_mode
    if stat.S_ISLNK(mode):
        target = os.readlink(b_path)
        h.update((b"L%o:%d:" % (mode & 0o7777, len(target))) + target + b"\0")
        return ("lnk", mode & 0o7777, target)
    if stat.S_ISREG(mode):
        fd = os.open(b_path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
        try:
            fs = os.fstat(fd)
            if not stat.S_ISREG(fs.st_mode):
                raise OSError("hook entry changed file type")
            chunks = []
            while True:
                buf = os.read(fd, 65536)
                if not buf:
                    break
                chunks.append(buf)
            data = b"".join(chunks)
        finally:
            os.close(fd)
        h.update((b"F%o:%d:" % (fs.st_mode & 0o7777, len(data))) + data + b"\0")
        return ("reg", fs.st_mode & 0o7777, fs.st_nlink, hashlib.sha256(data).digest(), len(data))
    if stat.S_ISDIR(mode):
        h.update(b"D%o\0" % (mode & 0o7777))
        return ("dir", mode & 0o7777)
    h.update(b"O%o\0" % mode)
    return ("other", mode)


class _Trust(str):
    """git_trust's full sha256 hex digest (a str, so callers comparing `git_trust(wt) == t0` still judge every byte),
    paired with the split between static state and the clone's fleet-managed hook slots (issue [agy-trust-hooks])."""
    rest: str
    hooks_dir: Optional[Tuple[str, Optional[int]]]
    hooks: Dict[bytes, Any]
    common_dir: bytes
    forbidden: Tuple[bytes, ...]
    knowledge: bool

    def __new__(cls, digest: str, *, rest: str = "", hooks_dir: Optional[Tuple[str, Optional[int]]] = None,
                hooks: Optional[Dict[bytes, Any]] = None, common_dir: bytes = b"",
                forbidden: Sequence[bytes] = (), knowledge: bool = False) -> "_Trust":
        obj = super().__new__(cls, digest)
        obj.rest = rest
        obj.hooks_dir = hooks_dir
        obj.hooks = dict(hooks or {})
        obj.common_dir = common_dir
        obj.forbidden = tuple(forbidden)
        obj.knowledge = knowledge
        return obj


def _matches_fleet_hook(name: bytes, entry: Any,
                        specs: Dict[bytes, Tuple[Set[Tuple[bytes, int]], Set[bytes]]]) -> bool:
    if entry is None or name not in specs:
        return False
    reg_ok, link_ok = specs[name]
    if entry[0] == "reg":
        return bool(entry[1] == 0o755 and entry[2] == 1 and (entry[3], entry[4]) in reg_ok)
    if entry[0] == "lnk":
        return bool(entry[2] in link_ok)
    return False


def git_trust_tainted(before: str, after: str) -> bool:
    """True when AFTER differs from BEFORE in anything other than a mid-turn refresh of a fleet-installed hook in
    common_dir/hooks to wharf's current template (exact kind, mode and untampered bytes or link target)."""
    if not isinstance(before, _Trust) or not isinstance(after, _Trust):
        return before != after
    if before == after:
        # Every byte, mode and link target is the same: only a managed hook that gained a hard link (nlink is
        # outside the digest) holds it; a lost link or a flip of the knowledge read changes nothing git runs.
        return any(b is not None and a is not None and b[0] == a[0] == "reg" and a[2] > b[2]
                   for b, a in ((before.hooks[n], after.hooks[n]) for n in set(before.hooks) & set(after.hooks)))
    if before.rest != after.rest or before.common_dir != after.common_dir or before.knowledge != after.knowledge:
        return True
    b_hd, a_hd = before.hooks_dir, after.hooks_dir
    if a_hd is None or a_hd[0] != "dir":
        return True
    if b_hd == ("absent", None):
        if a_hd[1] not in (0o755, 0o775):
            return True
    elif b_hd != a_hd:
        return True
    changed = [name for name in set(before.hooks) | set(after.hooks)
               if before.hooks.get(name) != after.hooks.get(name)]
    if not changed:
        return True
    forbidden = tuple(dict.fromkeys(before.forbidden + after.forbidden))
    specs = _fleet_hook_specs(before.knowledge, forbidden)
    return any(not _matches_fleet_hook(name, after.hooks.get(name), specs) for name in changed)


def git_trust(wt, review=False, *, forbidden=()):
    """What the launcher's unsandboxed git and check scope trust: static configs, hooks/, info/, objects/info
    alternates, and this worktree's own gitfile, gitdir/commondir links and HEAD symref target. Shared refs,
    packed-refs and pack/graph metadata move on normal commits, gc and host sweeps, so they are not hashed."""
    def rp(*args):
        return subprocess.run(["git", "-C", str(wt), "rev-parse", "--path-format=absolute", *args],
                              capture_output=True, text=True, check=True, timeout=30,
                              stdin=subprocess.DEVNULL).stdout.strip()
    try:
        common_dir = os.path.realpath(os.fsencode(rp("--git-common-dir")))
        own = os.path.realpath(os.fsencode(rp("--absolute-git-dir")))
        real_wt = os.path.realpath(os.fsencode(os.path.abspath(str(wt))))
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as ex:
        raise Error("the worktree's git dir does not read: %s" % ex) from ex
    closed = [real_wt, common_dir, own]
    for extra in forbidden:
        if not extra:
            continue
        ab = os.fsencode(os.path.abspath(str(extra)))
        for cand in (ab, _real_b(ab)):
            if cand and cand not in closed:
                closed.append(cand)
    knowledge = _is_knowledge_repo(wt, common_dir, closed)
    managed = (b"pre-push", b"pre-commit") if knowledge else (b"pre-push",)
    h = hashlib.sha256()
    h_rest = hashlib.sha256()
    hooks_dir: List[Optional[Tuple[str, Optional[int]]]] = [None]
    managed_hooks: Dict[bytes, Any] = {}

    def feed(chunk: bytes) -> None:
        h.update(chunk)
        h_rest.update(chunk)

    def add_entry(tag, b_path):
        feed(tag + b"\0" + b_path + b"\0")
        try:
            st = os.lstat(b_path)
        except FileNotFoundError:
            feed(b"-\0")
            return
        mode = st.st_mode
        if stat.S_ISLNK(mode):
            target = os.readlink(b_path)
            feed((b"L%o:%d:" % (mode & 0o7777, len(target))) + target + b"\0")
        elif stat.S_ISREG(mode):
            with open(b_path, "rb") as fh:
                data = fh.read()
            feed((b"F%o:%d:" % (mode & 0o7777, len(data))) + data + b"\0")
        elif stat.S_ISDIR(mode):
            feed(b"D%o\0" % (mode & 0o7777))
        else:
            feed(b"O%o\0" % mode)

    def add_head(tag, b_path):
        feed(tag + b"\0" + b_path + b"\0")
        try:
            st = os.lstat(b_path)
        except FileNotFoundError:
            feed(b"-\0")
            return
        mode = st.st_mode
        if stat.S_ISLNK(mode):
            target = os.readlink(b_path)
            feed((b"L%o:%d:" % (mode & 0o7777, len(target))) + target + b"\0")
        elif stat.S_ISREG(mode):
            with open(b_path, "rb") as fh:
                data = fh.read(1024)
            stripped = data.strip()
            if stripped.startswith(b"ref:"):
                ref = stripped[4:].strip()
                feed((b"S:%d:" % len(ref)) + ref + b"\0")
            else:
                feed((b"H:%d:" % len(stripped)) + stripped + b"\0")
        elif stat.S_ISDIR(mode):
            feed(b"D%o\0" % (mode & 0o7777))
        else:
            feed(b"O%o\0" % mode)

    def add_link_only(tag, b_path):
        feed(tag + b"\0" + b_path + b"\0")
        try:
            st = os.lstat(b_path)
        except FileNotFoundError:
            feed(b"-\0")
            return
        if stat.S_ISLNK(st.st_mode):
            target = os.readlink(b_path)
            feed((b"L%o:%d:" % (st.st_mode & 0o7777, len(target))) + target + b"\0")
        elif stat.S_ISDIR(st.st_mode):
            feed(b"-\0")
        else:
            feed(b"O%o\0" % st.st_mode)

    def add_tree(tag, root, skip_root_reg=(), fold_empty_dir=False, managed_root=()):
        if not managed_root:
            feed(b"T:" + tag + b"\0" + root + b"\0")
        else:
            h.update(b"T:" + tag + b"\0" + root + b"\0")
        try:
            st = os.lstat(root)
        except FileNotFoundError:
            if not managed_root:
                feed(b"-\0")
            else:
                h.update(b"-\0")
                hooks_dir[0] = ("absent", None)
                h_rest.update(b"T:" + tag + b"\0" + root + b"\0unmanaged:0\0")
            return
        if not stat.S_ISDIR(st.st_mode):
            if managed_root:
                hooks_dir[0] = ("non-dir", st.st_mode & 0o7777)
                h_rest.update(b"T:" + tag + b"\0" + root + b"\0non-dir\0")
            add_entry(b"T-leaf:" + tag, root)
            return

        def collect(cur, is_root):
            cst = os.lstat(cur)
            items = []
            for name in sorted(os.listdir(cur)):
                child = os.path.join(cur, name)
                try:
                    chst = os.lstat(child)
                except FileNotFoundError:
                    if name.endswith(b".lock"):
                        continue
                    raise
                if name.endswith(b".lock") and stat.S_ISREG(chst.st_mode):
                    continue
                if is_root and name in skip_root_reg and stat.S_ISREG(chst.st_mode):
                    continue
                if stat.S_ISDIR(chst.st_mode):
                    items.append((b"D", child, collect(child, False)))
                else:
                    items.append((b"E", child, None))
            return cst.st_mode & 0o7777, items

        root_mode, root_items = collect(root, True)
        if fold_empty_dir and not root_items:
            feed(b"-\0")
            return

        def emit(cur, mode_bits, items):
            feed(b"dir:" + cur + (b":%o:%d\0" % (mode_bits, len(items))))
            for kind, child, sub in items:
                if kind == b"D":
                    emit(child, sub[0], sub[1])
                else:
                    add_entry(b"tree:" + tag, child)

        if not managed_root:
            emit(root, root_mode, root_items)
            return
        hooks_dir[0] = ("dir", root_mode)
        unmanaged = sum(1 for kind, child, _ in root_items
                        if not (kind == b"E" and os.path.basename(child) in managed_root))
        h.update(b"dir:" + root + (b":%o:%d\0" % (root_mode, len(root_items))))
        h_rest.update(b"T:" + tag + b"\0" + root + (b"\0unmanaged:%d\0" % unmanaged))
        for kind, child, sub in root_items:
            if kind == b"D":
                emit(child, sub[0], sub[1])
            elif os.path.basename(child) in managed_root:
                managed_hooks[os.path.basename(child)] = _read_managed_hook(b"tree:" + tag, child, h)
            else:
                add_entry(b"tree:" + tag, child)

    def own_branch():
        """The turn's own branch (its HEAD's symref target under refs/heads/), or None on a detached HEAD."""
        try:
            with open(os.path.join(own, b"HEAD"), "rb") as fh:
                head = fh.read(1024).strip()
        except OSError:
            return None
        return head[len(b"ref: refs/heads/"):] if head.startswith(b"ref: refs/heads/") else None

    def add_config(tag, b_path):
        """The clone's common config, every row in file order but a branch's push -u lines and a sibling's
        editor notes (PUSH_U, EDITOR_NOTE_VARS; issue [agy-trust-config]): each run on the clone writes its
        branch's tracking lines at its `push -u` while this turn may still run (a node's 55-minute turn held on
        2026-12-15 by a sibling's push). Every other row stays in, the remotes, aliases and merge drivers among them
        (the launcher's merge runs a driver), and a row naming an include also hashes the file it names, as
        add_entry hashes it. A file git cannot parse, or one that is no plain file, is hashed as add_entry hashes it
        (a link by its target path), so a turn that breaks or links it still holds."""
        feed(tag + b"\0" + b_path + b"\0")
        try:
            st = os.lstat(b_path)
        except FileNotFoundError:
            feed(b"-\0")
            return
        if not stat.S_ISREG(st.st_mode):
            add_entry(tag + b"-whole", b_path)
            return
        # --file alone follows no include (git config's default for a named file), so each include row's file is
        # hashed below; cwd "/" reads no repo's config
        try:
            r = subprocess.run(["git", "config", "--file", os.fsdecode(b_path), "--list", "-z"], cwd="/",
                               capture_output=True, stdin=subprocess.DEVNULL, timeout=60)
        except (subprocess.TimeoutExpired, OSError) as ex:
            raise Error("the clone's common config does not read: %s" % ex) from ex
        if r.returncode:
            add_entry(tag + b"-whole", b_path)
            return
        mine = own_branch()
        feed(b"F%o\0" % (st.st_mode & 0o7777))
        for row in r.stdout.split(b"\0"):
            key, nl, value = row.partition(b"\n")
            section, _, rest = key.partition(b".")
            sub, dot, var = rest.rpartition(b".")
            section, var = section.lower(), var.lower()
            if section == b"branch" and dot and sub and nl:
                if (var in PUSH_U and PUSH_U[var](sub, value)) or (sub != mine and var in EDITOR_NOTE_VARS):
                    continue
            feed(b"row:" + row + b"\0")
            if nl and var == b"path" and (section == b"include" or (section == b"includeif" and dot and sub)):
                inc = os.path.expanduser(value) if value.startswith(b"~/") else value
                add_entry(tag + b"-include", os.path.join(os.path.dirname(b_path), inc))

    add_entry(b"wt-git", os.path.join(os.fsencode(os.path.abspath(str(wt))), b".git"))
    # a review turn leaves the common config's content out (a host sweep may write it while a reviewer reads); its
    # path, the gitfile and every other entry still hold a reviewer that redirects `wt/.git` (the landing review)
    if not review:
        add_config(b"common-config", os.path.join(common_dir, b"config"))
    add_head(b"own-head", os.path.join(own, b"HEAD"))
    for tag, name in ((b"own-config", b"config"), (b"own-config-wt", b"config.worktree"),
                      (b"own-commondir", b"commondir"), (b"own-gitdir", b"gitdir")):
        # a worktree that is the clone's main checkout has its config in common_dir: add_config's above, or a review
        # turn's exemption
        if own == common_dir and name == b"config":
            continue
        add_entry(tag, os.path.join(own, name))
    for prefix, base in (((b"common", common_dir),) + (((b"own", own),) if own != common_dir else ())):
        add_tree(prefix + b"-hooks", os.path.join(base, b"hooks"),
                 managed_root=managed if prefix == b"common" else ())
        add_tree(prefix + b"-info", os.path.join(base, b"info"), skip_root_reg=(b"refs",), fold_empty_dir=True)
        add_link_only(prefix + b"-objects", os.path.join(base, b"objects"))
        add_link_only(prefix + b"-obj-info", os.path.join(base, b"objects", b"info"))
        add_entry(prefix + b"-alt", os.path.join(base, b"objects", b"info", b"alternates"))
        add_entry(prefix + b"-http-alt", os.path.join(base, b"objects", b"info", b"http-alternates"))
    return _Trust(h.hexdigest(), rest=h_rest.hexdigest(), hooks_dir=hooks_dir[0], hooks=managed_hooks,
                  common_dir=common_dir, forbidden=closed, knowledge=knowledge)


def tree_state(wt):
    return [subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(wt), *a], capture_output=True,
                           text=True).stdout for a in (["rev-parse", "HEAD"], ["status", "--porcelain"])]


def _login_checks(wt, model, domain, email):
    """Why the login PICKED_LOGINS holds for WT cannot run MODEL (its sandbox, catalog and sign-in), or None."""
    try:
        with home(wt) as env, tempfile.TemporaryDirectory(prefix="agy-models.") as tmp:
            why = agy.sandbox_probe(child_env(env), cwd=wt)
            if why:
                return why
            log = str(Path(tmp) / "models.log")
            try:
                r = subprocess.run([agy.exe(), "--log-file", log, "models"], env=child_env(env),
                                   stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                   encoding="utf-8", errors="replace", timeout=MODELS_TIMEOUT)
            except subprocess.TimeoutExpired:
                return "agy models timed out after %gs" % MODELS_TIMEOUT
            if r.returncode:
                tail = next((s for l in reversed((r.stderr or "").splitlines())
                             for s in (re.sub(r"[\x00-\x1f\x7f]+", " ", l).strip(),) if s), "")
                return "agy models exited %d%s" % (r.returncode, ": " + tail[:200] if tail else "")
            # every id a turn on MODEL can send: on Neon or Hydrogen a planned xhigh sends the -xhigh id (agy.model_for),
            # so a catalog lacking it falls back here, never fails at that turn as a vendor failure (google-models S3)
            catalog = set(re.findall(r"[\w.-]+", r.stdout))
            missing = [m for m in dict.fromkeys((model, agy.model_for(model, "xhigh"))) if m not in catalog]
            if missing:
                return "agy catalog lacks %s" % ", ".join(missing)
            # refused on an address of another domain or seat; `models` writing no address at all is not on record
            # either way, so then the turn's init check (proven in print mode) decides, before anything is sent
            who = agy._who(log, 5)
            if who and not signed_in(who, domain, email):
                return ("agy native sign-in does not match wharf-runs/agy-domain"
                        if who.strip().rstrip(".").rpartition("@")[2].lower() != domain
                        else "agy native sign-in (%s) does not match picked login %s" % (who.strip().rstrip("."), email))
    except (Error, OSError, ValueError, subprocess.TimeoutExpired) as ex:
        return "agy pre-flight: %s" % ex
    return None


def preflight(wt, model):
    if not model.startswith("gemini-"):
        return "agy builder requires a Gemini model"
    try:
        why = builder_wall() or agy.sandbox_flag()
        if why:
            return why
        _, domain, email = identity(wt)
        why = _login_checks(wt, model, domain, email)
        spare = PICKED_LOGINS.get(str(wt), {}).get("spare")
        if why and spare:
            # passing a login over is a preference: the walk's own choice still decides whether the build starts
            print("agy: back to agy-%s, the login passed over: %s"
                  % (spare["account"][:8], re.sub(r"\S+@[^\s)]+", "an address", why)), file=sys.stderr)
            PICKED_LOGINS[str(wt)] = spare
            why = _login_checks(wt, model, domain, spare["email"])
        return why
    except LimitsSpent as ex:
        # the login's own reading says spent (account-drain S5): dispatch reads these words and skips this host the
        # hour, as a pick past its limits, or the only host it is pinned to re-claims it at every sweep until the reset
        return "agy pre-flight: %s%s" % (PREFLIGHT_LIMIT, ex)
    except (Error, OSError, ValueError, subprocess.TimeoutExpired) as ex:
        return "agy pre-flight: %s" % ex


def message_of(prompt):
    """The line agy is sent for PROMPT (its stream's user event), whose UTF-8 bytes MESSAGE_CAP bounds: JSON-escaped,
    so a prompt of many lines or quotes takes more than its own length (vendorlib.prompt_cap reads the same line)."""
    return json.dumps({"event": "user", "message": {"role": "user", "content": prompt}}, ensure_ascii=False) + "\n"


def turn(wt, prompt, *, timeout, before_retry=None, **kw):
    """One extra start for a missing init, after cleanup, within the same turn budget."""
    end = time.monotonic() + (timeout() if callable(timeout) else timeout)
    def left():
        remaining = end - time.monotonic()
        return min(remaining, timeout()) if callable(timeout) else remaining
    try:
        return _turn_once(wt, prompt, timeout=left, **kw)
    except _NoInit:
        if left() <= 0:
            raise
        if before_retry:
            before_retry()   # the owning checkpoint's watcher may hold a sticky taint despite recovered closing reads
            if left() <= 0:
                raise
        print("agy printed no init: nothing sent; making a second start", file=sys.stderr)
    return _turn_once(wt, prompt, timeout=left, **kw)


def _turn_once(wt, prompt, *, model, effort, conversation, home, on_pid, on_thread, on_usage, timeout, review=False,
         _identity=None, launcher=None):
    message = message_of(prompt)
    if len(message.encode("utf-8")) > MESSAGE_CAP:
        raise Error("agy message exceeds 64 KB: nothing sent")
    cfg = guards()  # repeated: the builder's hooks may have changed since pre-flight
    installed = Path(home["GEMINI_CLI_HOME"]) / "config/hooks.json"
    try:
        if installed.is_symlink():
            raise OSError("hooks.json is a symlink")
        installed_cfg = json.loads(installed.read_text())
        expected_cfg = json.loads(home["_hooks_json"]) if "_hooks_json" in home else cfg
    except (OSError, ValueError) as ex:
        raise Error("agy per-run guards changed: nothing sent") from ex
    if installed_cfg != expected_cfg:
        raise Error("agy per-run guards changed: nothing sent")
    if installed_cfg != cfg:
        # sheep gate may have run since home() was made guards-only: its entries need the reporting env too,
        # or the gate reads the box as its policy home and the rest of the build reports nothing.
        if "SHEEP_POLICY_HOME" not in home:
            home.update(_reporting(cfg))
        hooks_text = json.dumps(cfg)
        fd, tmp_hooks = tempfile.mkstemp(prefix=".hooks.", dir=str(installed.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(hooks_text)
            os.replace(tmp_hooks, installed)
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(tmp_hooks)
            raise
        home["_hooks_json"] = hooks_text
    else:
        home.setdefault("_hooks_json", json.dumps(cfg))
    if str(wt) not in GH_START:   # before this launcher's first turn there; none for a conversation another began
        GH_START[str(wt)] = {} if conversation else ghgate.start(str(wt))
    _, domain, email = _identity if _identity is not None else identity(wt)
    env = child_env(home, child_id=conversation)
    if launcher is not None:
        env = session_lineage.launch_env(common, env, launcher=launcher, child_harness="antigravity", child_id=conversation)
    env["REGATTA_WORKTREE"] = str(wt)
    env.update(session_env(prompt, conversation))
    env = ghgate.enter(env, str(wt))
    if review:
        for k in ("BUILD_RESULT", "BUILD_RESULT_TOOL", "BUILD_RESULT_WORKTREE"):
            env.pop(k, None)
    with tempfile.TemporaryDirectory(prefix="agy-turn.") as tmp:
        log = str(Path(tmp) / "agy.log")
        # a reviewer gets no git dir to write (the landing review): it reads the worktree, and a write it makes
        # anyway is held below; the builder's commits in a linked worktree need `--git-dir` and `--git-common-dir`
        add_dirs = [] if review else agy.git_dirs(str(wt))
        if not review and not add_dirs and (wt / ".git").is_file():
            raise Error("the worktree's git dir does not read")
        argv = agy._argv({"model": model, "effort": effort}, log, None, conversation, add_dirs=add_dirs)
        turn_forbidden = [p for p in (home.get("HOME"), home.get("GEMINI_CLI_HOME"), tmp) if p]
        trust = git_trust(wt, review, forbidden=turn_forbidden)
        before = tree_state(wt) if review else None
        # headless Chrome will not start inside the seatbelt: a builder turn's KEEL_CHROME and CHROME name the relay,
        # whose broker runs the real one outside it, narrowed (renderrelay's header). Its folder is in the turn's own
        # temp folder, which no other turn is handed: never under the git dir, whose --add-dir is the clone's whole
        # common dir, so a sibling turn of the same clone could drive this one's broker (the build review). The broker
        # refuses its own folder as a page or an output, though it sits in a root; a reviewer, which writes nothing,
        # gets none
        # A builder turn's temp folder is its own (TMPDIR), Chrome or not, and the relay's second root: never the
        # launcher's whole one, which holds this run's agy home and log (the build review). On a builder login (the
        # receipt builder-host make writes) its Python user site is the builder's real one (PYTHONUSERBASE), where
        # make installs PyYAML: the turn's HOME is the scratch box, and a user site follows HOME. Never the owner's:
        # a launcher run as the owner's login keeps the box's empty site (its .pth files, pip --user; the build review)
        binary = None if review else renderrelay.broker_chrome()   # None on Linux until wharf-runs/linux-relay
        # the turn's box (vendorbox): a reviewer's has no temp folder of its own and no relay; a builder's its own
        # TMPDIR (agy-tmp.) and, where a Chrome is here, the broker in a regatta-render. folder inside it
        box = vendorbox.Box(vendorbox.Spec(
            "agy", str(wt), review=review, temp=None if review else "agy-tmp.",
            broker=(lambda folder, roots: renderrelay.Broker(folder, roots, binary)) if binary else None))
        if not review:
            try:
                box.__enter__()
                env["TMPDIR"] = box.temp
                if box.temp:
                    turn_forbidden.append(box.temp)
                if os.environ.get("BUILD_RESULT"):
                    env["BUILD_RESULT_TOOL"] = buildend.stage_tool(box.temp)
                if agy._config_first("wharf-runs/builder-source"):
                    env["PYTHONUSERBASE"] = os.environ.get("PYTHONUSERBASE") or user_base()
                env.update(box.render(roots=renderrelay.turn_roots(wt, box.temp)))
            except (OSError, ValueError, subprocess.CalledProcessError) as ex:
                box.close()
                raise Error("the builder turn's temp folder or render relay did not start: %s" % ex) from ex
        with contextlib.closing(box), tempfile.TemporaryFile(mode="w+", encoding="utf-8", errors="replace") as err:
            p = box.run(argv, env=env, group=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err,
                        text=True, encoding="utf-8", errors="replace")
            try:
                ghgate.stamp(p.pid, str(wt), GH_START[str(wt)], env)
                if on_pid:
                    on_pid(p.pid)
                # Read init before sending bytes: authenticate the native login
                # before the first message, as the harness adapter does.
                events = queue.Queue()
                def read():
                    for line in p.stdout:
                        events.put(line)
                    events.put(None)
                reader = threading.Thread(target=read, daemon=True)
                reader.start()
                until = time.monotonic() + (timeout() if callable(timeout) else timeout)
                init_until = min(until, time.monotonic() + agy._init_wait())
                sent, thread, answer, result = False, None, "", None
                last_at, last_kind = None, "init"
                # vendor-foreground: each `tool` step's last state by its index; one still ACTIVE when the stream ends
                # (the result plus RESULT_GRACE) is a tool the turn left running (run-vendor's own_wait reads it first).
                # agy 1.4.2's step_update states (ACTIVE, DONE, ERROR: the adapter's probes); unproven on a background
                # command, which no recorded agy stream holds
                tools = {}
                while True:
                    now = time.monotonic()
                    left = (until if sent else init_until) - now
                    if left <= 0 and result is not None:
                        break   # the turn answered; a tool outside the group may hold stdout open (the finally kills)
                    if left <= 0:
                        raise (Error if sent else _NoInit)("agy turn timed out" if sent else "agy printed no init: nothing sent")
                    if sent and result is None:
                        limit = TOOL_SILENCE_LIMIT if any(state == "ACTIVE" for _, state in tools.values()) else SILENCE_LIMIT
                        quiet_left = last_at + limit - now
                        if quiet_left <= 0:
                            raise Silent("agy turn silent for %.0fs (last event: %s)" % (now - last_at, last_kind))
                        left = min(left, quiet_left)
                    try:
                        line = events.get(timeout=left)
                    except queue.Empty:
                        continue   # rejudge the build, init, result-grace and silence deadlines together
                    if line is None:
                        break
                    try:
                        event = json.loads(line)
                    except ValueError:
                        continue
                    if not isinstance(event, dict):
                        continue
                    if sent:
                        last_at, last_kind = time.monotonic(), str(event.get("event") or "unnamed")
                    if event.get("event") == "init" and not sent:
                        why = agy.sandbox_log_why(log, os.pread(err.fileno(), 65536, 0).decode("utf-8", "replace")) \
                            if agy.sys.platform.startswith("linux") else None
                        if why:
                            raise Error(why)
                        thread = event.get("conversation_id")
                        if not thread or (conversation and thread != conversation):
                            raise Error("agy conversation changed on resume")
                        who = agy._who(log, min(5, max(0, left)))
                        if not signed_in(who, domain, email):
                            why = ("wharf-runs/agy-domain"
                                   if not who or who.strip().rstrip(".").rpartition("@")[2].lower() != domain
                                   else "picked login %s (got %s)" % (email, who.strip().rstrip(".")))
                            raise Error("agy native sign-in does not match %s: nothing sent" % why)
                        if on_thread:
                            on_thread(thread)
                        p.stdin.write(message)
                        p.stdin.close()
                        sent = True
                        last_at = time.monotonic()
                    elif event.get("event") == "step_update" and isinstance(event.get("step_update"), dict):
                        step = event["step_update"]
                        if step.get("step_type") == "tool":
                            at = step.get("step_index")
                            tools[at if isinstance(at, int) else ("no index", str(step.get("tool_name")))] = (
                                str(step.get("tool_name") or "?"), step.get("state"))
                    elif event.get("event") == "result":
                        result = event.get("result") or {}
                        if not isinstance(result, dict):
                            raise Error("agy returned a malformed result")
                        answer = result.get("response") or ""
                        until = min(until, time.monotonic() + RESULT_GRACE)
                if not sent:
                    raise _NoInit("agy printed no init: nothing sent")
                # EOF can precede process exit: a closed stream must not restore the whole build's wait.
                wait_until = min(until, last_at + limit) if sent and result is None else until
                try:
                    p.wait(timeout=max(.01, wait_until - time.monotonic()))
                except subprocess.TimeoutExpired:
                    if result is None:
                        if wait_until < until:
                            raise Silent("agy turn silent for %.0fs (last event: %s)"
                                         % (time.monotonic() - last_at, last_kind))
                        raise Error("agy turn timed out")
                err.seek(0)
                stderr = err.read()[-300:].strip()
                cost = {"google": (result or {}).get("usage") or {},
                        "anthropic": {"input_tokens": 0, "output_tokens": 0}}
                if on_usage:
                    on_usage(cost)
                if (not sent or p.returncode or not result or result.get("status") != "SUCCESS" or not answer
                        or result.get("truncated") or result.get("input_truncated") or result.get("denied_actions")):
                    # the vendor's own words: a plan's usage limit must not read as a crash
                    detail = str((result or {}).get("error") or stderr).strip()
                    raise Error("agy turn ended without a successful result (exit %s)%s"
                                % (p.returncode, ": " + detail[-300:] if detail else ""))
                # the effort agy was sent (its adapter's _argv lowers one above the model name's level): a receipt
                # says the one run beside the one asked for, never the asked one alone
                return {"conversation": thread, "last_answer": answer, "cost": cost, "turns": 1,
                        "effort": agy.effort_for(model, effort),
                        "running": ["agy tool step still ACTIVE: " + name
                                    for name, state in tools.values() if state == "ACTIVE"]}
            finally:
                # the group TERMed, 10 s, KILLed, and KILLed once more: a tool may outlive an exited CLI and still
                # hold stdout open (vendorbox's Box.stop)
                box.stop(p)
                if p.stdin and not p.stdin.closed:
                    p.stdin.close()
                if 'reader' in locals():
                    reader.join(timeout=2)
                # a holder outside the group (setsid) keeps the reader in readline, and close() would wait on its
                # lock until that holder exits: then the daemon thread keeps the pipe (the landing review's probe)
                if 'reader' not in locals() or not reader.is_alive():
                    p.stdout.close()
                # the broker stopped, its renders killed and its folder gone before the git reads below: a late
                # copy-out would read as the builder's uncommitted work
                try:
                    box.close()
                except Exception:   # noqa: BLE001 — the git checks below run whatever the relay's end raised
                    pass
                # after the process group is gone and before any launcher git: a held turn overrides its own result
                try:
                    after = git_trust(wt, review, forbidden=turn_forbidden)
                except Exception as ex:
                    raise Held("held: the git dir's config or hooks became unreadable after an agy turn") from ex
                if git_trust_tainted(trust, after):
                    raise Held("held: an agy turn changed the git dir's config or hooks")
                if review and tree_state(wt) != before:
                    raise Held("held: an agy reviewer changed the worktree")
                failure = exc_info()[1]
                if isinstance(failure, _NoInit):
                    text = ""
                    with contextlib.suppress(OSError):
                        text = Path(log).read_text(errors="replace")
                    err.seek(0)
                    stderr = err.read()
                    if agy.sys.platform.startswith("linux") and "terminal sandbox unavailable" in (text + "\n" + stderr).lower():
                        raise Error(agy.sandbox_log_why(log, stderr))
                    tail = text[-300:].strip()
                    if tail:
                        failure.args = (str(failure) + ": " + tail,)
