"""Helm's renderings: a ship's page and the board (docs/session-asks-2026-10-09.md section 3;
B6 the page, the board and the deploy, B7 the timeline, B8 the Artifact line).

One static page for every target: index.html carries its script and a first snapshot of its state,
and reads `state.json` beside it every 30 s (one fetch, no reload: scroll and toggles survive) —
so the local server, a spacesheep deploy and an Artifact serve the same file (the owner: "html pages
with internal storage is a good path"). The script draws everything, the timeline's SVG included:
no library, no second renderer to keep in step.

Targets (settings/surfaces.json `helm.render`, `helm.live`; the `plan` row before rename S5, read too):
    local     ~/Library/Caches/plan/<id>/ — index.html, state.json, and tails.json (the raw log
              tail, never deployed); served on localhost (127.0.0.1 and [::1]) by `bin/helm open` (a stdlib static
              server of its own: memo's server is per form and shares nothing with a static root)
    sheep     the same two files (no tails) by the CLI's deploy, one space per plan, its uuid kept
              in plan.json `space` — the Talk address a run relays to (R4). Live: `stream` when a
              `spacesheep stream plans/<id>` process runs here; else `redeploy`, at most one deploy
              a minute, on each report
    artifact  a line for the skipper to act on, only where this login is known to have the tool
              (B0h's fact file, ~/Library/Caches/plan/artifact-<login>.json); absent = unknown = no
              line, nothing owed

What may leave the Mac is helmlib.public() — guarded repos' text gone, no tails (K6). Stdlib only,
Python 3.9, nothing of Claude's imported. PLAN_CACHE_DIR moves the files; PLAN_NO_DEPLOY,
PLAN_NO_GH, PLAN_NO_MEMO and PLAN_NO_PEER (no ssh to a peer for the stall cards) keep a test off the network
and the disk at large.
"""
import contextlib
import copy
import datetime as dt
import fcntl
import functools
import glob
import hashlib
import html
import inspect
import io
import json
import math
import os
import re
import shlex
import signal
import subprocess
import tempfile
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import board_drain  # noqa: E402  board inbox delivery and settlement (idea-start S25)
import board_inbox  # noqa: E402
import board_input  # noqa: E402
import board_seen  # noqa: E402  the owner's reading time of the board, for the daily report
import day_brief  # noqa: E402  the daily report's summary and resource numbers
import day_ships  # noqa: E402  a landing's ship and step (the daily report)
import dayview  # noqa: E402  the day report the board reads (S16)
import durable  # noqa: E402
import gh_prs  # noqa: E402  whose a pull request is
import helmlib  # noqa: E402
import idea_capture  # noqa: E402  board and CLI idea capture (idea-entry S17)
import surfaces  # noqa: E402

# The two people columns come first, the owner's and everyone else's (helmlib.columns(): the config
# dir's `regatta/owner` and `helm/people`); the page skips the second while it is empty. Intake holds the
# desk's open issues (lighthouse-ops S4), grouped by kind, until S5's classifier sends each where it goes;
# it is last because the page colours a card by its column's index (.c0-.c6).
OTHER_COLUMNS = ("Blocked", "Running", "Parked / Relayed", "Done today", "Intake")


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


def board_columns():
    return helmlib.columns() + OTHER_COLUMNS
DEPLOY_EVERY = 60  # seconds: a burst of reports is one deploy


def cache_root():
    return Path(os.environ.get("PLAN_CACHE_DIR") or Path(os.environ.get("HOME") or Path.home()) / "Library/Caches/plan")


def _write(p, text, sync=False):
    """P replaced whole; with SYNC on disk before this returns, for a file whose reader stops on a torn one."""
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".%d.tmp" % os.getpid())
    tmp.write_text(text)
    if sync:
        with tmp.open("rb+") as f:
            os.fsync(f.fileno())
    tmp.replace(p)
    if sync:
        durable.sync(p.parent)


def snapshot(state):
    """The state as a script block's JSON: every `<` as \\u003c, so neither `</script>` nor a `<!--` then `<script` in a
    card's text can end or swallow the block (a doc title holding both left the board blank: S3's round-1 review)."""
    return json.dumps(state, ensure_ascii=False, sort_keys=True).replace("<", "\\u003c")


def page(state, title):
    """The one page: its script, its first snapshot (for an Artifact or a file:// open)."""
    snap = snapshot(state)
    return PAGE.replace("{{TITLE}}", html.escape(title)).replace("{{STATE}}", snap)


# helm-board-ux S3: the board's shell is five files beside this one (board.html, board.css, board_voice.js, board_idea.js, board.js), read at every
# render, with keel's foundation (tokens, art, fx: helm-ui S10) inlined at {{FOUNDATION}}, so the page stays one file
# for the local server, a spacesheep deploy and an Artifact. One pass fills every slot: a file's own text is never
# scanned again, so a `{{STATE}}` inside board.js stays text. Without keel or a file that will not read, the board
# falls back to PAGE, said on stderr at every render, never a traceback: the tick deploys the board unattended.
BOARD_FILES = ("board.html", "board.css", "board_voice.js", "board_idea.js", "board.js")
# the Engine room (engine-room S3): its rules, its adapter and its view, inlined before board.js, which calls them
ENGINE_FILES = ("engine.css", "engine_adapter.js", "engine.js")
BOARD_SLOT = re.compile(r"\{\{(TITLE|FOUNDATION|DECISION_CSS|DECISION_JS|BOARD_CSS|BOARD_JS|STATE|ENGINE_CSS|ENGINE_JS|ENGINE|BACKLOG_CSS|BACKLOG_JS|BACKLOG|RECEIPT|FIGURES)\}\}")


def board_page(state, title, engine=None, backlog_doc=None, shell=False, receipts=None, figures=None):
    """The board: board.html with board.css, board_voice.js, board_idea.js, board.js, the Engine room's files, keel's foundation, the first snapshot
    and the Engine room's first document inlined (null when the caller has none: the page says unread). `shell`: the
    page with every snapshot left out, what overview() hashes to tell a new page from new data (BOARD_DATA). RECEIPTS: a page
    of another reader (scope_page) gives its own, {} for none; the shared board's never stand in for them. `figures`:
    the daily report's pictures ({key: image}), for a page with no figures.json beside it."""
    k = _keel()
    try:
        tpl, css, vjs, ijs, js = ((HERE / n).read_text(encoding="utf-8") for n in BOARD_FILES)
        head = k.foundation_head() if k and hasattr(k, "foundation_head") else None
        # S11: keel's decision component (S8's seams) draws and keys every question on Decide; a keel without it
        # draws the questions with no keys or picks (board.js finds no window.KDC): an old keel, before S8
        dcss, djs = (k.decision_css(), k.decision_js()) if head and hasattr(k, "decision_js") else ("", "")
    except Exception as e:   # noqa: BLE001 — keel's Stop is its own class; any miss is the old page
        print("helm: board shell unreadable (%s: %s): the plain page" % (type(e).__name__, str(e)[:120]), file=sys.stderr)
        return page(state, title)
    if not head:
        print("helm: keel's foundation not found: the plain page", file=sys.stderr)
        return page(state, title)
    try:   # the Engine room's own: without them the board stands, its ops line and Intake cards as before (board.js)
        ecss, eadapt, ejs = ((HERE / n).read_text(encoding="utf-8") for n in ENGINE_FILES)
    except Exception as e:  # noqa: BLE001 — any miss leaves the Engine room out, never the board
        print("helm: the Engine room's files unreadable (%s): the board without it" % type(e).__name__, file=sys.stderr)
        ecss = eadapt = ejs = ""
    try:
        bcss, bjs = ((HERE / n).read_text(encoding="utf-8") for n in ("backlog.css", "backlog.js"))
    except Exception as e:  # noqa: BLE001 — a bad byte too: the view goes, never the board
        print("helm: backlog view files unreadable (%s); view skipped" % type(e).__name__, file=sys.stderr)
        bcss = bjs = ""
    rcpt = receipts if receipts is not None else (state.get("receipts") if isinstance(state, dict) else None) or public_receipts(read_receipts())
    fill = {"TITLE": html.escape(title), "FOUNDATION": head, "DECISION_CSS": dcss, "DECISION_JS": djs,
            "BOARD_CSS": css.replace("</", "<\\/"),
            "BOARD_JS": (vjs + "\n" + ijs + "\n" + js).replace("</script", "<\\/script"),
            "ENGINE_CSS": ecss.replace("</", "<\\/"),
            "ENGINE_JS": (eadapt + "\n" + ejs).replace("</script", "<\\/script"),
            "ENGINE": snapshot(engine),
            "BACKLOG_CSS": bcss.replace("</", "<\\/"), "BACKLOG_JS": bjs.replace("</script", "<\\/script"),
            "BACKLOG": snapshot(backlog_doc),
            "FIGURES": snapshot(figures),
            "RECEIPT": html.escape(json.dumps(rcpt or {}, ensure_ascii=False, sort_keys=True), quote=True),
            "STATE": snapshot(state)}
    fill["BOARD_JS"] += "\n" + board_seen.script()   # "" where it does not read: the board goes on
    if shell:
        fill.update(ENGINE="", BACKLOG="", RECEIPT="", STATE="")
    return BOARD_SLOT.sub(lambda m: fill[m.group(1)], tpl)


# ---------------------------------------------------------------------------- the plan page

def render(pid, deploy=None):
    """Write the local files; deploy per the live backend (deploy=None), now (True) or never (False).
    Returns the lines to print."""
    if helmlib.adopted_fenced(helmlib.load_plan(pid)):
        # ships-default R7: a confidential scope's adopted ship has no page, local or deployed
        return ["local: none — a confidential scope's adopted ship renders no page (helm adopt)"]
    st = helmlib.state(pid)
    pub = dict(plan_view(st), kind="plan")
    d = cache_root() / pid
    _write(d / "state.json", json.dumps(pub, ensure_ascii=False, sort_keys=True))
    _write(d / "index.html", page(pub, "Helm · %s" % (st.get("topic") or pid)))
    tails = {t["id"]: helmlib.tail_lines(t["session"]) for t in st["tasks"] if t.get("session") and not t.get("guarded")}
    _write(d / "tails.json", json.dumps(tails, ensure_ascii=False))
    out = ["local: %s" % (d / "index.html")]
    rows = surfaces.load()["helm"]
    if "sheep" in rows["render"]:
        out.append(sheep_line(pid, st, d, deploy, rows))
    if "artifact" in rows["render"]:
        a = artifact_line(d)
        if a:
            out.append(a)
    return out


def stream_running(pid):
    """A `spacesheep stream plans/<id>` process runs here and the server takes its values. The CLI
    (1.31.0's lib/stream.js, read 2026-10-24) exits 3 only on a 401 or 403; any other refusal, such
    as Streams' `plan_required` for an account without Max (its HTTP status unverified), is logged
    and the process keeps running. So a process found is checked against the plan (no Pro, no Max)
    and the server's own list: a stream absent or silent for STREAM_STALE reads as not live, and the
    page falls back to redeploy. The verdict is kept STREAM_RECHECK, so a burst of reports asks once."""
    r = subprocess.run(["pgrep", "-f", "spacesheep stream plans/%s" % pid], capture_output=True, text=True)
    if r.returncode != 0:
        return False
    return stream_taken(pid)


STREAM_STALE = 120     # s: the hint's --every is 30 s; four missed values is a refused stream
STREAM_RECHECK = 300


def stream_taken(pid):
    import asklib
    plan = asklib.sheep_plan(cached_only=True) or {}
    if plan.get("pro") is False:
        return False
    memo = cache_root() / pid / ".stream-checked"
    try:
        at, ok = memo.read_text().split()
        if time.time() - float(at) < STREAM_RECHECK:
            return ok == "1"
    except (OSError, ValueError):
        pass
    cli = asklib.sheep_cli()
    ok = True   # the list could not be read (offline, no CLI, a timeout): trust the process, as before
    if cli:
        try:
            q = subprocess.run([cli, "streams", "plans/%s" % pid, "--json"], capture_output=True, text=True,
                               env=asklib.sheep_env(cli), timeout=20)
            # the CLI's list() throws the server's `body.error`, else `HTTP <status>`, and exits 1 (3 on
            # a refused key): any of those is a stream the server does not take. Only a fetch that never
            # reached the server ("fetch failed", Node's own words) leaves the process trusted.
            if q.returncode:
                ok = bool(re.search(r"fetch failed|could not reach", q.stderr + q.stdout, re.I))
            else:
                rows = json.loads(q.stdout or "[]")
                row = next((x for x in rows if isinstance(x, dict) and x.get("path") == "plans/%s" % pid), None)
                ok = bool(row and row.get("last_at") and time.time() - float(row["last_at"]) / 1000 < STREAM_STALE)
        except (OSError, ValueError, TypeError, subprocess.TimeoutExpired):
            pass
    _write(memo, "%d %d" % (time.time(), ok))
    return ok


def sheep_line(pid, st, d, deploy, rows):
    if os.environ.get("PLAN_NO_DEPLOY"):
        return "sheep: off (PLAN_NO_DEPLOY)"
    if deploy is False:
        return "sheep: not deployed (asked not to)"
    live = rows.get("live")
    if deploy is None:
        if live == "stream" and stream_running(pid):
            return "sheep: live by stream plans/%s" % pid
        if not st.get("space"):
            hint = ""
            if live == "stream":
                hint = "; live: spacesheep stream plans/%s --every 30s -- %s/libexec/helm render %s --json" % (pid, HERE.parent, pid)
            return "sheep: not deployed yet (bin/helm render --deploy)" + hint
        if (rows.get("live_fallback") or "redeploy") != "redeploy" and live != "redeploy":
            return "sheep: no live backend runs (helm.live %s)" % live
        try:
            last = float((d / ".deployed").read_text())
        except (OSError, ValueError):
            last = 0
        if time.time() - last < DEPLOY_EVERY:
            return "sheep: deployed %ds ago — the next report deploys" % (time.time() - last)
        held = budget_hold()
        if held:
            return "sheep: " + held
    return deploy_plan(pid, st, d)


class BaseRefused(RuntimeError):
    """deploy_dir's refusal of a deploy's base: the server could not lay the files on the version named (a clash,
    `no_base`), or --base named none of the space's versions. Nothing was deployed; --replace may go at once."""


# The CLI's words for a refused base (spacesheep's lib/deploy.js, 1.36.0 on): every clash it explains names the way to
# publish over it (last, or second in a no_base refusal from 1.38), a --base it cannot place says "Nothing was
# deployed.", and a refusal it cannot explain (no `code` on it) reaches stderr as the bare word, on its ✗ line or as
# refusalError's "refused — conflict". A cap, the network or a missing key say none of these, and a "conflict" inside
# other words (a staging clash) is no refused base. All of stderr is searched, never err's 200-character tail.
BASE_REFUSED = re.compile(r"To publish yours over the live version|Nothing was deployed\.|(?:✗|refused —)\s*conflict\b")
# --replace's own refusal when the space's newest version did not read (deploy.js newestVersion): nothing was deployed
NO_NEWEST = "--replace reads the space's newest version first"


class NoNewest(RuntimeError):
    """deploy_dir's --replace refused before deploying: the space's newest version did not read."""


# The CLI's words when a call to the server failed on the way, not by the server's choice (lib/mcp.js: a status that is
# no answer, a JSON-RPC reply that never came; Node's fetch: "fetch failed" and the socket's codes). Its --replace reads
# the space's newest version (list_versions) after the uploads and just before the deploy, and a read that fails so says
# nothing that tells it from the deploy's own call: either way the files are staged and a second try is cheap.
NET_FAILED = re.compile(r"^(?:fetch failed|server answered (?:5\d\d|429):|no response to )"
                        r"|\b(?:ECONNRESET|ECONNREFUSED|ETIMEDOUT|EAI_AGAIN|ENOTFOUND|socket hang up)\b")


class ReplaceLost(RuntimeError):
    """deploy_dir's --replace failed on the way to the server (NET_FAILED): its newest-version read, most often, or the
    deploy's own call. board_deploy goes again once while the pass has time (round 17's review left it a lost pass)."""


class NoDataRoad(RuntimeError):
    """board_deploy's data road refused before any create_version (no CLI, one too old, no version recorded): it took
    no time, so the whole page goes in the same pass whatever time is left (board_data_alone; round 16's review)."""


# the CLI's first release with --base and --replace: npm's 1.35.0 package has neither in lib/deploy.js, 1.36.0 both
SHEEP_PINS = (1, 36, 0)
_SHEEP_VERSION = {}
_SHEEP_READ = set()   # the CLIs whose --version this process really read (board_cli_seen keeps only those)


def sheep_pins(cli, env=None):
    """True when CLI takes --base and --replace (SHEEP_PINS or newer), False when it is older (as keel's CLI_FLOOR
    judges, though stricter: the first line's version, and a pre-release reads below its release), None when
    its --version did not read (a timeout on a loaded Mac is no older CLI). Read once per
    process, an unread answer too: the board's pass is a process of its own, so the next pass asks again and one pass
    never pays the 15 s timeout twice. ENV, the CLI's environment or a function making it, is built on a read only."""
    if cli not in _SHEEP_VERSION:
        try:
            r = subprocess.run([cli, "--version"], capture_output=True, text=True, stdin=subprocess.DEVNULL,
                               env=env() if callable(env) else env, timeout=15)
            # the first line's version (1.38.0, or "spacesheep 1.38.0"); a pre-release (1.36.0-beta.1) reads as below
            # its release, build metadata (+x) as the release
            m = re.search(r"(?<![\d.])(\d+)\.(\d+)\.(\d+)(-[0-9A-Za-z.-]+)?(?![\d.])",
                          (r.stdout or "").strip().split("\n")[0])
            _SHEEP_VERSION[cli] = (tuple(int(x) for x in m.groups()[:3]) + (0 if m.group(4) else 1,)
                                   if m and not r.returncode else None)
        except (OSError, subprocess.SubprocessError, ValueError):   # ValueError: a byte that is no UTF-8
            _SHEEP_VERSION[cli] = None
        if _SHEEP_VERSION[cli] is None:
            _SHEEP_READ.discard(cli)
        else:
            _SHEEP_READ.add(cli)
    v = _SHEEP_VERSION[cli]
    return None if v is None else v >= SHEEP_PINS + (1,)


def sheep_version_words(cli):
    """The version sheep_pins read for CLI, as the CLI prints it (a pre-release marked), or "unread"."""
    v = _SHEEP_VERSION.get(cli)
    return "unread" if v is None else ".".join(map(str, v[:3])) + ("" if v[3] else " pre-release")


def _js_true(v):
    """A JSON value as JavaScript's `if` reads it: false for null, false, 0 and "", true for anything else ({} and [])."""
    return not (v is None or v is False or v == "" or (isinstance(v, (int, float)) and not isinstance(v, bool) and v == 0))


def deploy_dir(src, files, space=None, title=None, message=None, by="helm", base=None, got=None, replace=False):
    """The CLI's deploy of `files` from `src` (a folder of its own: never the tails). Returns
    (uuid, url) or raises RuntimeError with the CLI's words, a cap refusal named as such; each
    publish goes in the core's deploy log as `by`. BASE, the version the files are built on, goes as
    the CLI's --base; REPLACE, with no base, as --replace (the CLI builds on the live version it reads);
    neither, the CLI takes what this folder published last. Both are for an existing SPACE only (the
    CLI refuses them on a new one), and for a CLI that has them (sheep_pins): an older one deploys with
    neither and names no version. A refused base raises BaseRefused. GOT, a dict, is given the new
    version's id as "version" when the server names it (`sha`; board_version's record), only for a
    version saved as sent: a merged one (`merged`) holds another writer's part, so the next deploy
    replaces on purpose rather than building on that part without a word (deploy_data alike, whose
    create_version also says rebased or replayed).
    A --replace whose newest-version read failed raises NoNewest (nothing deployed)."""
    sys.path.insert(0, str(HERE))
    import asklib
    if "index.html" not in files:
        return deploy_data(src, files, space, title=title, message=message, by=by, parent=base, got=got)
    cli = asklib.sheep_cli()
    if not cli:
        raise RuntimeError("no spacesheep CLI on this Mac")
    out = src / "deploy"
    out.mkdir(parents=True, exist_ok=True)
    for f in files:
        _write(out / f, (src / f).read_text())
    cmd = [cli, "deploy", str(out), "--no-manifest", "--json"]
    cmd += ["--space", space] if space else ["--title", title or src.name]
    if message:
        cmd += ["-m", message]
    # a version is named (GOT) and built on only with a CLI that takes --base and --replace: an older one's would turn
    # the data road on with nothing to build the whole page on after it
    env = asklib.sheep_env(cli)
    # an unread version with a recorded BASE still builds on it: only a CLI that read as new enough recorded one
    ok = sheep_pins(cli, env) if (space and (base or replace)) or got is not None else False
    pins = ok is True or (ok is None and bool(space and base))
    if pins and space and base:
        cmd += ["--base", base]
    elif pins and space and replace:
        cmd += ["--replace"]
    # errors="replace": a byte that is no UTF-8 in the CLI's words (a server's, a path's) reads, never a traceback
    r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", stdin=subprocess.DEVNULL, env=env,
                       timeout=120)
    try:
        res = json.loads(r.stdout)
    except ValueError:
        res = {}
    if not isinstance(res, dict):   # `null`, a list or a string: no answer read
        res = {}
    uuid = res.get("uuid") or res.get("id") or res.get("space_id")
    c = asklib._common()
    if r.returncode or not uuid:
        said = res.get("message") or res.get("error")
        # text, never a structured error (a dict would raise TypeError past the caller's except)
        err = str(said or r.stderr.strip()[-200:] or "exit %d" % r.returncode)
        if c and hasattr(c, "sheep_cap_refusal") and c.sheep_cap_refusal(err):
            # kept in the log with its retry, which pauses helm's redeploys (budget_hold) until then
            c.sheep_record(by, ok=False, what=title or space or src.name, err=err)
            err = "%s — %s" % (c.sheep_cap_line(c.sheep_budget(asklib.sheep_plan())), err)
        else:
            # the CLI's ✗ message, from its ✗ line to the blank line after it, names the cause where stderr's tail is cut
            # mid-word: a no_base refusal's way over and the clash's lines come after its first line (deploy.js's
            # clashWords), and a preflight refusal's first line is a header, its causes the "•" lines under it
            ls = (r.stderr or "").splitlines()
            i = next((k for k, x in enumerate(ls) if x.strip().startswith("✗")), None)
            blk = [] if i is None else [ls[i].strip()[1:].strip()]
            for x in ([] if i is None else ls[i + 1:]):
                if not x.strip():
                    break
                blk.append(x.strip())
            lead = " ".join(blk)
            if lead and not said:
                err = lead[:200]
            if pins and space and base and BASE_REFUSED.search("%s\n%s" % (r.stderr or "", err)):
                raise BaseRefused(err)
            if pins and space and replace and not base and NO_NEWEST in "%s\n%s" % (r.stderr or "", err):
                raise NoNewest(err)
            if pins and space and replace and not base and NET_FAILED.search(lead or err):
                raise ReplaceLost(err)
        raise RuntimeError(err)
    if c and hasattr(c, "sheep_record"):
        c.sheep_record(by, what=title or space or src.name)
    # The CLI's own words (spacesheep 1.38.0): `deploy --json` prints the server's deploy answer as it came (bin's
    # `if (opts.json) return out(r)`), with `replaced` added after a --replace that merged nothing, and keeps a folder's
    # base by two fields alone, `if (id && result.merged) {…} else if (id && result.sha) saveBase(after, result.sha)`
    # (lib/deploy.js). So `sha` is the version and `merged`, as JavaScript reads it (`{}` too), the mix. It knows no
    # `outcome`: that word is MCP create_version's (deploy_data), so one here is a server's newer word than this CLI's
    # and records nothing unless it is create_version's own "saved" (fail-safe: the next deploy replaces).
    mixed = _js_true(res.get("merged")) or res.get("outcome") not in (None, "saved")
    if pins and got is not None and not mixed and isinstance(res.get("sha"), str) and res["sha"]:
        got["version"] = res["sha"]
    return uuid, res.get("url")


def deploy_data(src, files, space, title=None, message=None, by="helm", parent=None, got=None):
    """The data files alone (deploy_dir's road for a list without index.html): one version of the pinned space that
    sends `files` and keeps every other file as it is (create_version's keep_others), as a background refresh. The
    page already up reads them beside it (the owner, 2026-12-13: answers and data "deployed without the full page
    redeploys"; the page still redeploys whole when it changes). (space, url or None), or RuntimeError.
    PARENT is the version the files build on. Without it spacesheep lays the files on this client's own
    last version: one never saved is refused as `conflict` (`no_base`) where the CLI published the live
    version (the whole board does), and an older one merged line by line, where one-line JSON both changed
    clashes. On one Mac, 2026-12-14, all 26 tries were refused, 18 as a clash and 8 as `no_base` (logbook
    issue [board-data-conflict]). GOT, a dict, is given the new version's id as "version"."""
    import asklib
    import board_publish
    if not space:
        raise RuntimeError("the data alone needs the page's space")
    # the files read and the key looked for before any call: either failing took no time, so it is NoDataRoad and the
    # whole page goes in the same pass, a late one too (board_data_alone; issue [board-late-line])
    try:
        sent = [{"path": f, "content": (src / f).read_text(encoding="utf-8")} for f in files]
    except (OSError, ValueError) as e:   # ValueError: a byte that is no UTF-8
        raise NoDataRoad("the data alone: a data file did not read (%s)" % str(e)[:160])
    try:
        # the client inside the try: Mcp's initialize raises keel's Stop on a 401 or the network, and the caller falls
        # back to the whole board on a RuntimeError alone (the landing review, item 14); a round trip, so no NoDataRoad
        mcp = _mcp(time.time() + 60)
    except Exception as e:  # noqa: BLE001  # cq: broad-except keel's Stop or the network: the caller deploys whole
        raise RuntimeError("the data alone: no client (%s)" % str(e)[:160])
    if mcp is None:
        raise NoDataRoad("no spacesheep key or keel on this Mac")
    try:
        args = {"space_id": space, "keep_others": True, "background": True,
                "label": ("data " + (message or ""))[:80].strip(), "files": sent}
        if parent:
            args["parent"] = parent
        res = mcp.call("create_version", args)
    except Exception as e:  # noqa: BLE001  # cq: broad-except keel's Stop or the network: the caller deploys whole
        board_publish.note_cap(board_publish.refusal_words(e), by, title or space)   # a shared board tries no whole page after it
        raise RuntimeError("the data alone: %s" % str(e)[:160])
    if isinstance(res, dict) and (res.get("ok") is False or res.get("error")):
        board_publish.note_cap(board_publish.refusal_words(res), by, title or space)
        raise RuntimeError("the data alone refused: %s" % str(res.get("error") or res.get("message") or "ok: false")[:160])
    c = asklib._common()
    if c and hasattr(c, "sheep_record"):
        c.sheep_record(by, what=title or space)
    ver = res.get("version") if isinstance(res, dict) else None
    # merged, rebased or replayed (laid again on a save that landed meanwhile): another writer's part, deploy_dir's rule
    merged = isinstance(res, dict) and (_js_true(res.get("merged")) or res.get("outcome") not in (None, "saved"))
    if got is not None and not merged and isinstance(ver, dict) and isinstance(ver.get("id"), str) and ver["id"]:
        got["version"] = ver["id"]
    # create_version names the page's link under its space (the landing review)
    sp = res.get("space") if isinstance(res, dict) else None
    url = (sp.get("url") if isinstance(sp, dict) else None) or (res.get("url") if isinstance(res, dict) else None)
    return space, url


# The publish budget (the core's sheep_budget(): this Mac's deploys in 24 h against its part of the
# account's cap). Free allows 400 a day and one active ship alone can redeploy 1,440 times, so above
# helm's share the board and the ship pages stop redeploying and leave the rest to keel's answer
# pages, which never skip. A cap refusal from the server (kept in the log with its retry) pauses them
# the same way. Crossing the line costs the board one last deploy that carries the note (its header),
# and the pause is said once in the poll's log; the page keeps updating locally (helm open).
PAUSED = "sheep-paused"


def budget_hold(st=None):
    """None when a redeploy may go; else the reason it may not. Only the board (`st`, its state)
    writes or clears the pause marker: its crossing deploy carries the note into the header (that one
    deploy goes, unless the server already refused one), and its resume clears it. A ship page (no
    `st`) only holds: a ship crossing first and writing the marker left the board's own crossing
    unseen, so the board never said the pause (landing review)."""
    import asklib
    c = asklib._common()
    if not c or not hasattr(c, "sheep_budget"):
        return None
    b = c.sheep_budget(asklib.sheep_plan())
    refused = float(b.get("refused_until") or 0) > time.time()
    mark = cache_root() / PAUSED
    if b["count"] < b["helm_limit"] and not refused:
        if st is not None:
            try:
                mark.unlink()
            except OSError:
                pass
            st.setdefault("header", {})["sheep"] = None   # drawn before this check cleared the pause
        return None
    note = budget_note(b, refused)
    if st is None:
        return note
    if not mark.exists():
        _write(mark, json.dumps({"at": time.time(), "count": b["count"], "limit": b["helm_limit"], "note": note}))
        st.setdefault("header", {})["sheep"] = note
        return note if refused else None   # refused: the server would refuse the note's deploy too
    return note


def paused_note():
    """The pause's note while it holds (the marker budget_hold writes), else None."""
    try:
        return json.loads((cache_root() / PAUSED).read_text()).get("note")
    except (OSError, ValueError, AttributeError):
        return None


def talk_note():
    """The relay's own line when the cached plan has no Talk (the core's sheep_talk_refusal), else None.
    Cache only: drawing the board never calls the CLI."""
    import asklib
    c = asklib._common()
    if not c or not hasattr(c, "sheep_talk_refusal"):
        return None
    return c.sheep_talk_refusal(asklib.sheep_plan(cached_only=True))


BOARD_URL_RE = re.compile(r'^https?://[^\s<>"\'`]+$')


def clean_board_url(raw):
    """A clean http(s) URL, or None: neither whitespace nor a quote or tag."""
    u = raw.strip() if isinstance(raw, str) else ""
    return u if BOARD_URL_RE.match(u) else None


def deployed_board_url():
    """The URL the last `helm board --deploy` recorded for its pinned space (`overview-url.txt`),
    or None when no space is pinned, the pin moved, or no deploy has recorded one yet."""
    try:
        space = (cache_root() / "overview-space.txt").read_text(encoding="utf-8").strip()
        if not space:
            return None
        rec = json.loads((cache_root() / "overview-url.txt").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(rec, dict) or rec.get("space") != space:
        return None
    return clean_board_url(rec.get("url"))


def board_url_recorded(space):
    """True when `overview-url.txt` holds a deploy's URL verdict (a clean URL or None) for `space`."""
    if not space:
        return False
    try:
        rec = json.loads((cache_root() / "overview-url.txt").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if not isinstance(rec, dict) or rec.get("space") != space or "url" not in rec:
        return False
    u = rec.get("url")
    return u is None or (isinstance(u, str) and clean_board_url(u) == u)


def board_url():
    """The shared pin's configured URL, else this host's deployed URL, else helm/board-url.
    A host's earlier private pin must never shadow the configured shared page."""
    try:
        c = helmlib._common()
        configured = clean_board_url(c.config_line("helm/board-url") if c else "")
        shared = c.config_line("helm/board-space") if c else None
    except Exception:   # noqa: BLE001 — no core or unreadable config: no link, never a broken board
        configured, shared = None, None
    if shared and configured:
        return configured   # a shared pin must not link to this host's earlier private page
    return deployed_board_url() or configured


def budget_note(b, refused=False):
    import asklib
    words = asklib._common().sheep_plan_words(b["plan"])
    if refused:
        return ("redeploys paused: spacesheep refused a publish for the account's 24-hour cap (%d a day on %s), "
                "until %s — the local board is current (regatta helm board)"
                % (b["cap"], words, time.strftime("%H:%M", time.localtime(float(b["refused_until"])))))
    return ("redeploys paused: %d of this Mac's %d publishes in 24 h (spacesheep %s caps the account at %d a day, "
            "shared by %d machines; keel's answer pages keep the rest) — the local board is current (regatta helm board)"
            % (b["count"], b["helm_limit"], words, b["cap"], b["machines"]))


def deploy_plan(pid, st, d):
    try:
        uuid, url = deploy_dir(d, ("index.html", "state.json"), space=st.get("space"),
                               title="Helm · %s" % (st.get("topic") or pid), message=time.strftime("%Y-%m-%d %H:%M"), by="helm-ship")
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as e:
        return "sheep: deploy failed — %s" % e
    _write(d / ".deployed", str(time.time()))
    if not st.get("space"):
        with helmlib.locked(pid):
            plan = helmlib.load_plan(pid)
            plan["space"] = uuid
            plan["space_url"] = url
            helmlib.save_plan(plan)
    return "sheep: %s" % (url or uuid)


def artifact_line(d):
    """B8: the skipper's own step — only where this login is known to have the Artifact tool (B0h)."""
    login = Path(os.environ.get("CLAUDE_CONFIG_DIR") or "~/.claude").name
    try:
        known = json.loads((cache_root() / ("artifact-%s.json" % login)).read_text()).get("artifact")
    except (OSError, ValueError):
        return None
    if not known:
        return None
    return ("artifact: update — publish %s (its snapshot is inside) to the plan's Artifact at your next turn; "
            "a model's step, so it lags to your turns (K8)" % (d / "index.html"))


# ---------------------------------------------------------------------------- the local server

def _take_port(old, root):
    """The recorded port, freed when its server is this file's own `serve` of ROOT (read from ps, never assumed from a pid
    that may be another process by now), else any free port."""
    import socket
    import signal
    port, pid = old.get("port"), old.get("pid")
    killed = False
    if isinstance(pid, int) and isinstance(port, int):
        try:
            r = subprocess.run(["ps", "-o", "command=", "-p", str(pid)], capture_output=True, text=True, timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            r = None
        cmd = r.stdout.strip() if r else ""
        if r and r.returncode == 0 and ("helm_render.py serve %s " % root) in cmd + " ":   # the root as a whole word: a sibling root that starts with it is no match
            try:
                os.kill(pid, signal.SIGTERM)
                killed = True
            except OSError:
                pass
    for i in range(30 if killed else (1 if isinstance(port, int) else 0)):
        # as the server binds (allow_reuse_address): a TIME_WAIT the board's polls left is no holder, and without the flag
        # the port read busy for about 30 s after the old server stopped (round 1's review). The flag lets a loopback bind
        # share a port a live wildcard listener holds on macOS (round 2), so a port anything answers on is never taken
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.3).close()
            if killed:
                time.sleep(0.1)
                continue
            break
        except OSError:
            pass
        sk = socket.socket()
        sk.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sk.bind(("127.0.0.1", port))
            if _v6_taken(port):
                raise OSError("[::1]:%d is held by another process" % port)
            return port
        except OSError:
            if killed:
                time.sleep(0.1)
        finally:
            sk.close()
    for _ in range(20):         # a fresh port the IPv6 loopback has free too (the page opens as localhost, which may be ::1)
        sk = socket.socket()
        sk.bind(("127.0.0.1", 0))
        port = sk.getsockname()[1]
        sk.close()
        if not _v6_taken(port):
            return port
    return port


def _v6_taken(port):
    """True when something already holds [::1]:port: `localhost` may resolve there first, so a board on 127.0.0.1 alone
    would let that process answer as the board's own origin, where the passkey signs (S5's landing review)."""
    import errno
    import socket
    try:
        sk = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
    except OSError:
        return False            # no IPv6 here: localhost cannot reach ::1, so nothing can squat it
    try:
        sk.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sk.bind(("::1", int(port)))
        return False
    except OSError as e:
        return e.errno != errno.EADDRNOTAVAIL   # no ::1 configured: nothing can listen there either
    finally:
        sk.close()


def _code_stamp(me):
    """The server's code: this file, and the helmlib and keel the /doc route runs (keel is loaded once per process) and
    the files that save a press (board_input, board_inbox, durable, idea_capture: do_POST appends in the server) or judge a receipt (board_publish), so a fix to any reaches a server the board's poll keeps alive (round 2's review)."""
    import board_publish
    h = hashlib.sha256()
    for p in (me, board_publish.__file__, getattr(helmlib, "__file__", None), helmlib.peer("keel"),
              board_drain.__file__, board_drain.backlog_board.__file__, board_input.__file__, board_input.inbox.__file__, durable.__file__, idea_capture.__file__):
        try:
            h.update(Path(p).resolve().read_bytes())
        except (OSError, TypeError):
            h.update(b"-")
    return h.hexdigest()[:16]


def _server_alive(pid):
    try:
        os.kill(int(pid), 0)
        return True
    except (OSError, ValueError, TypeError):
        return False


def _answers(port):
    import socket
    try:
        socket.create_connection(("127.0.0.1", int(port)), timeout=0.3).close()
        return True
    except (OSError, ValueError, TypeError):
        return False


def open_page(pid=None):
    """The local page's URL on a stdlib static server rooted at the cache (started once, detached;
    it ends after two idle hours). VS Code's Simple Browser takes a localhost link clicked in the
    panel; nothing opens that tab from a script (read from Simple Browser's package.json, VS Code
    2026-10-03: no vscode:// handler). `localhost`, never 127.0.0.1 (helm-board-ux S5): a passkey's relying
    party is a domain, never an IP address, so a land is signed only on this origin; the server binds 127.0.0.1
    and, where the host has it, [::1] on the same port (serve), so no other process answers as localhost. Drafts and modes kept under the old 127.0.0.1 origin stay there, once."""
    root = cache_root()
    pf = root / ".server.json"
    # the server's code stamp: one started from an older helm_render.py lacks its routes (S11's /doc), and the board's
    # 30 s poll keeps it from ever idling out, so a stamp that differs starts a new server on the same port (_take_port:
    # the old one stopped only when ps shows it is this file's serve of this root)
    # by content, never mtime: two checkouts of one commit differ in mtime and replaced each other's server (round 1's review)
    me = str(Path(__file__).resolve())
    stamp = _code_stamp(me)
    s = {}
    try:
        s = json.loads(pf.read_text())
        os.kill(int(s["pid"]), 0)
        # only this checkout's older server is replaced (an upgrade), or one whose script is gone: another checkout's
        # live server is reused as before S11, so a worktree's `helm open` never kills the main checkout's server on the
        # shared cache and serves its own code on the owner's origin (the landing's review). A record from before the
        # path was kept reads as this checkout's
        other = s.get("script")
        if s.get("code") != stamp and (not other or other == me or not Path(other).is_file()):
            raise ValueError("an older server")
        port = s["port"]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        # the page's drafts and modes live in localStorage, which is per origin, port included: the new server takes
        # the old port so this browser's picks stay with the board (S11's round-3 review)
        s = s if isinstance(s, dict) else {}
        who = _unattended() or idea_capture.unattended_marker()   # every marker an idea's capture is judged by
        if who:
            # the server would carry this run's marker into every drain it starts, and autofinish-run refuses each land
            # an unattended caller hands on: an unattended run neither starts nor replaces it (the landing's review)
            if _server_alive(s.get("pid")) and _answers(s.get("port")):
                return "http://localhost:%d/%s/index.html" % (int(s["port"]), pid or "overview")
            print("helm: no board server is up, and an unattended run (%s) starts none: run `helm open` from an "
                  "attended shell" % who, file=sys.stderr)
            return ""
        port = _take_port(s, root)
        if _server_alive(s.get("pid")) and _answers(s.get("port")):
            # the old server could not be stopped (ps refused, or not this file's serve): a second one on a new port would
            # strand this browser's picks on the old origin, and nothing would ever stop the first (round 2's review)
            print("helm: the board's server (pid %s) could not be replaced here; it keeps serving until it idles out" % s.get("pid"),
                  file=sys.stderr)
            _start_act_listen(root, me)
            return "http://localhost:%d/%s/index.html" % (int(s["port"]), pid or "overview")
        p = subprocess.Popen([sys.executable, me, "serve", str(root), str(port)],
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
        _write(pf, json.dumps({"pid": p.pid, "port": port, "code": stamp, "script": me}))
    _start_act_listen(root, me)
    return "http://localhost:%d/%s/index.html" % (port, pid or "overview")


def _unattended():
    """The core's unattended_caller() (a marker's name), or "" where the core cannot be read: open_page judges it."""
    try:
        return helmlib._common().unattended_caller() or ""
    except (ImportError, AttributeError, SystemExit):
        return ""


def _listen_off():
    """The config key `helm/listen` reads `off`, or will not read (it may hold an off): no listener starts, and a running
    one ends at its life's end instead of its next exec (the landing review, round 2)."""
    try:
        lines, why = helmlib._common().config_read("helm/listen")
    except (ImportError, AttributeError, OSError, ValueError, SystemExit):
        return True   # no core, or a key that will not read: the safe side, as keel's watchjob.auto_ok reads it
    return bool(why) or [w.lower() for w in (lines or [])][:1] == ["off"]


def _start_act_listen(root, me):
    """Start `helm act --listen` detached when the board has a pinned space and a key (helm-board-ux S4)."""
    import board_publish
    if os.environ.get("PLAN_NO_DEPLOY") or not board_publish.own_pin(root) or _listen_off():
        return
    lf = Path(root) / ".listen.json"
    try:
        s = json.loads(lf.read_text())
        if _server_alive(s.get("pid")):
            return
    except (OSError, ValueError, TypeError):
        pass
    import asklib
    if not asklib.sheep_key():
        return
    p = subprocess.Popen([sys.executable, me, "listen", str(root)],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
    _write(lf, json.dumps({"pid": p.pid, "script": me}))


# Step 2 of a decision on the local page (helm-board-ux D4, answered C): the server renders the whole doc's Course page
# from the doc on disk at a click, keel's build() over its text, and the board frames it in place. Only a doc the
# board's own state lists is served (its queue's docs, by key): the route reads no path a request names. The text is
# the worktree's file where this host has the branch checked out (what a session is writing), else the branch's
# blob in the poll's mirror (git show), with checkout refs as a fallback when no mirror has it. Diagrams stay their source (draw=False): a click must
# not wait on a browser; "Open alone" is the full Course page.
# The whole doc is read in place (D4-C); its answers are the board's. The board frames it sandboxed, with no scripts,
# so keel's form never keeps a pick under its own key on this origin, where the board, its Save and Copy never see it
# (round 2 of S11's render pass); the bar and the mode switch a page without scripts cannot work are hidden, and one
# line says where the answers go.
READ_ONLY_CSS = ("<style>body > .bar, .cmode { display: none !important; }"
                 " body::before { content: 'Read here; answer on the board. This frame saves nothing.'; display: block;"
                 " margin: 12px auto; max-width: 760px; padding: 8px 14px; border-radius: 12px; background: rgba(127, 127, 127, .16); color: inherit;"
                 " font: 14px/1.4 system-ui, sans-serif; }</style>")


def read_only(page, theme=None):   # keel's page leaves out its <head> and <body> tags: one style first, the note its body's ::before
    # A page with no scripts never runs keel's theme.js or adds its `embed` class, so both are set here, on an explicit
    # <html> start tag (keel's page has none, so its attributes land on the root): the board's theme, and the class that
    # hides the sky strip and contents a frame cannot work (round 1's review).
    # keel's build() has no doctype (only its served page adds one), and a frame without it lays out in quirks mode: added
    # here. Links leave the frame (<base target>): github.com refuses to be framed, and the sandbox has no top navigation.
    page = re.sub(r'<a\b(?![^>]*\btarget=)(?=[^>]*\bhref="#)', '<a target="_self"', page)   # an in-page link stays in the frame (a base target would open it in an unsandboxed tab)
    # night is keel's dark set with the night layer over it (tokens.css's data-night), as theme.js writes it
    attrs = ' data-theme="dark" data-night' if theme == "night" else ' data-theme="%s"' % theme if theme in ("light", "dark") else ""
    head = '<html class="embed"%s><base target="_blank">' % attrs
    m = re.match(r"\s*<!doctype[^>]*>", page, re.I)   # never ahead of a doctype, which would drop the page to quirks mode
    return page[:m.end()] + head + READ_ONLY_CSS + page[m.end():] if m else "<!doctype html>" + head + READ_ONLY_CSS + page


# keel's build sets a module-global link base and restores it after, and serve answers each request on its own thread:
# two /doc renders at once took each other's base (round 2's verifier, item 2; probed: 8 of 10 overlapping renders wrong)
_BUILD_LOCK = threading.Lock()


def _checkout_guarded(wt, repo=None, rel_wt=None):
    """True when the checkout a worktree belongs to is guarded, or cannot be named: a worktree may sit outside its
    checkout's folder (`git worktree add` anywhere), where its own path names no guarded part (the fix round's review).
    A folder that is not there is no read, so False: the worktree road then finds no file. Git names the checkout by its
    common dir only where that dir is inside a checkout's `.git` (a submodule's too: every part of the path is judged);
    a separate git dir or a bare repo names no checkout, so the poll's checkouts of REPO's name must claim REL_WT (the
    worktree relative to HOME, as branch_worktrees writes it), else it fails closed (the fix round's review, round 2)."""
    if not wt.is_dir():
        return False
    try:
        r = subprocess.run(["git", "-C", str(wt), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                           capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return True   # fails closed: the doc's own page still opens
    common = r.stdout.strip()
    if r.returncode != 0 or not common:
        return True
    if ".git" in Path(common).parts:
        return helmlib.guarded(str(Path(common).parent))
    tops = [t for t in helmlib.repo_tops().get(repo) or () if rel_wt and rel_wt in helmlib.branch_worktrees(t).values()]
    return not tops or any(helmlib.guarded(str(t)) for t in tops)


def doc_fragment(root, query):
    from urllib.parse import parse_qs
    key = (parse_qs(query).get("k") or [""])[0]
    theme = (parse_qs(query).get("theme") or [""])[0]
    try:
        st = json.loads((Path(root) / "overview" / "state.json").read_text())
    except (OSError, ValueError):
        return 404, "<p>helm: no board state here to find the doc in</p>"
    doc = next((d for d in (st.get("queue") or {}).get("docs") or [] if d.get("key") == key), None) or next(
        ({f: a.get(f) for f in ("repo", "branch", "rel", "worktree")}
         for k in st.get("skippers") or () if isinstance(k, dict)
         for a in k.get("asks") or () if isinstance(a, dict) and (a.get("doc") == key or a.get("key") == key)), None)
    if not doc or not doc.get("rel") or not doc.get("repo") or ".." in str(doc["rel"]).split("/") or str(doc["rel"]).startswith("/"):
        return 404, "<p>helm: that doc is not on the board</p>"
    # K6 fails closed here too: under guard_unread the poll kept the doc's words home, yet the doc stays listed, so its
    # whole text must not be framed from the mirror or a checkout; the repo is judged against this server's read of the
    # guard list, not the poll's (the landing's review, round 2)
    # this server answers any process or user on the host, with no credential on a GET (the page's token is in the page
    # it serves): a guarded repo's doc is never framed here, whatever helm/board-guarded says; the owner's whole board
    # opens it on the doc's own page (the confidential-cards review, round 2)
    if helmlib.guard_unread() or helmlib.guarded(doc["repo"]):
        return 404, "<p>helm: the guard list did not read here, or the doc's repo is guarded: open the doc's own page</p>"
    rel, text, src = doc["rel"], None, None
    home = Path(os.environ.get("HOME") or Path.home())
    # the worktree about to be read, by its path's every part, as the branch road judges each checkout: the poll judged
    # the repo by its name, and a guarded folder above the worktree names no repo (the landing's narrow round)
    if doc.get("worktree") and (helmlib.guarded(str(home / doc["worktree"])) or _checkout_guarded(home / doc["worktree"], doc["repo"], doc["worktree"])):
        return 404, "<p>helm: the doc's worktree is guarded: open the doc's own page</p>"
    if doc.get("worktree"):
        f = (home / doc["worktree"] / rel).resolve()
        if str(f).startswith(str((home / doc["worktree"]).resolve()) + os.sep) and f.is_file():
            text, src = f.read_text(encoding="utf-8", errors="replace"), f
    if text is None and doc.get("branch"):
        for top in helmlib.repo_tops().get(doc["repo"]) or ():
            if helmlib.guarded(str(top)):   # the checkout about to be read, by its path's every part
                continue
            # ask poll fetches its own mirror, never the shared checkout: another host's branch may be present
            # only there, or newer there. Read it first.
            mirror = helmlib.ask_mirror(top)
            for source in (mirror, Path(top)):
                if not source.is_dir():
                    continue
                # an old partial mirror read with lazy fetch off finds a later blob missing: the checkout reads it
                # instead, until the next real poll clones the mirror whole (the landing's review)
                if source == mirror and helmlib.mirror_partial(mirror):
                    continue
                cmd_base = ["git", "-C", str(source)] + (["--git-dir", "."] if source == mirror else [])
                env = dict(os.environ, GIT_NO_LAZY_FETCH="1") if source == mirror else None
                for ref in ("refs/heads/" + doc["branch"], "refs/remotes/origin/" + doc["branch"]):
                    try:
                        r = subprocess.run(cmd_base + ["show", "%s:%s" % (ref, rel)], capture_output=True, timeout=10, env=env)
                    except (OSError, subprocess.TimeoutExpired):   # a missing git is a miss, as a hung one is
                        continue
                    if r.returncode == 0:
                        text = r.stdout.decode("utf-8", errors="replace")   # as the worktree road reads
                        # keel resolves a doc's relative links from its file's place: the checkout's copy where it
                        # has one, though the text is the branch's (the landing's review: raw `[x](y.md)` otherwise)
                        src = Path(top) / rel if (Path(top) / rel).is_file() else None
                        break
                if text is not None:
                    break
            if text is not None:
                break
    if text is None:
        return 404, "<p>helm: %s is not on this host (no worktree, no branch %s)</p>" % (html.escape(rel), html.escape(doc.get("branch") or "?"))
    k = _keel()
    if not k or not hasattr(k, "build"):
        return 500, "<p>helm: keel is not installed here; the doc's Course page is its own link</p>"
    try:
        with _BUILD_LOCK:
            built = k.build(text, rel, draw=False, doc=str(src) if src else None)
        return 200, read_only(built, theme)
    except Exception as e:   # noqa: BLE001 — keel's Stop: said, never a traceback in the frame
        return 500, "<p>helm: keel could not render %s (%s)</p>" % (html.escape(rel), html.escape(str(e)[:200]))


def _serve_handler(root, port, token=None, last=None):
    import hmac
    import http.server
    last = last if isinstance(last, list) else [time.time()]
    root_p = Path(root).resolve()
    port_n = int(port)
    tok = token or os.urandom(16).hex()
    origins = {"http://127.0.0.1:%d" % port_n, "http://localhost:%d" % port_n}

    class H(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def end_headers(self):
            self.send_header("Cache-Control", "no-store")
            super().end_headers()

        def _send(self, code, text, ctype="text/html; charset=utf-8"):
            data = text.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            last[0] = time.time()
            p = self.path.split("?")[0]
            if p == "/doc":   # S11's step 2: the whole doc rendered from disk at a click
                code, body = doc_fragment(root, self.path.partition("?")[2])
                return self._send(code, body)
            if p.endswith("/index.html") or p.endswith("/"):
                rel = p.lstrip("/") + ("index.html" if p.endswith("/") else "")
                f = (root_p / rel).resolve() if rel else None
                if f and str(f).startswith(str(root_p) + os.sep) and f.is_file():
                    body = f.read_text(encoding="utf-8", errors="replace").replace("<head>", "<head>" + _page_meta(tok), 1)
                    return self._send(200, body)
            if p == "/enrol":   # S5: a browser's passkey made here; the owner commits the line it shows
                return self._send(200, ENROL_PAGE)
            return super().do_GET()

        def do_POST(self):
            last[0] = time.time()
            p = self.path.split("?")[0]
            if p == "/browser":   # S5: the page could not sign here (VS Code's Simple Browser frames it): the default browser
                return self._browser()
            if re.fullmatch(r"/(?:[^/]+/)?idea-audio", p):   # idea-entry S9: one recording, filed at once with no drain
                return self._send(*idea_capture.receive_recording(self.headers, self.rfile, tok, origins, state_actions_file(), root_p))
            if not re.fullmatch(r"/(?:[^/]+/)?action", p):
                return self._send(404, '{"ok":false,"error":"not found"}', "application/json")
            origin = (self.headers.get("Origin") or "").rstrip("/")
            if origin not in origins:
                return self._send(403, '{"ok":false,"error":"refused: invalid Origin"}', "application/json")
            try:
                n = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(min(max(0, n), 262144)).decode("utf-8", errors="replace")
                body = json.loads(raw or "{}")
            except (ValueError, OSError):
                return self._send(400, '{"ok":false,"error":"invalid JSON"}', "application/json")
            given = str(self.headers.get("X-Helm-Token") or (body.get("token") if isinstance(body, dict) else "") or "")
            if not (given and hmac.compare_digest(given.encode("utf-8"), tok.encode("utf-8"))):   # bytes: a non-ASCII str raises TypeError
                return self._send(403, '{"ok":false,"error":"refused: invalid or missing helm token"}', "application/json")
            envs = body if isinstance(body, list) else (body.get("actions") if isinstance(body, dict) and isinstance(body.get("actions"), list) else [body])
            # judged whole before the first append: a 200 never covers an entry that was dropped
            if not envs or not all(isinstance(e, dict) and str(e.get("id") or "").strip() and str(e.get("kind") or "").strip() for e in envs):
                return self._send(400, '{"ok":false,"error":"missing id or kind"}', "application/json")
            valid = []
            for e in envs:
                ev = idea_capture.post_envelope(e, tok, origin)
                try:
                    append_local_action(ev, root_p, strict=True)
                except OSError:
                    return self._send(500, '{"ok":false,"error":"could not persist action"}', "application/json")
                valid.append(ev)
            res = act_drain_fresh(root_p, verified=idea_capture.verified_args(valid))
            rcpts = public_receipts(post_receipts(valid, res))
            return self._send(200, json.dumps({"ok": True, "receipts": rcpts}, ensure_ascii=False), "application/json")

        def _browser(self):
            """Open this board's page in the default browser, at the path the page names (its own, and a card to land),
            for a page whose frame has no WebAuthn. The Origin and the token as an action's; the path one of the cache's
            pages, so a POST names no other address."""
            if (self.headers.get("Origin") or "").rstrip("/") not in origins:
                return self._send(403, '{"ok":false,"error":"refused: invalid Origin"}', "application/json")
            given = str(self.headers.get("X-Helm-Token") or "")
            if not (given and hmac.compare_digest(given.encode("utf-8"), tok.encode("utf-8"))):
                return self._send(403, '{"ok":false,"error":"refused: invalid or missing helm token"}', "application/json")
            try:
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(min(max(0, n), 4096)).decode("utf-8", errors="replace") or "{}")
            except (ValueError, OSError):
                body = {}
            path = str(body.get("path") or "") if isinstance(body, dict) else ""
            if not BROWSER_PATH_RE.fullmatch(path) or ".." in path:
                return self._send(400, '{"ok":false,"error":"refused: not a board page"}', "application/json")
            import webbrowser
            ok = webbrowser.open("http://localhost:%d%s" % (port_n, path))
            return self._send(200 if ok else 500, json.dumps({"ok": bool(ok)}), "application/json")

    return H, tok, last


BROWSER_PATH_RE = re.compile(r"/[A-Za-z0-9._-]+/index\.html(?:\?[A-Za-z0-9=&%._:~!'()*-]{0,600})?")   # encodeURIComponent leaves !'()* bare


def _board_pinned():
    """(ids, why): the pinned credential ids and, when there are none, boardsign's own reason (a key committed but the
    config dir not re-bootstrapped reads "differs", which an enrol prompt would only repeat: S5's landing review)."""
    found = helmlib.peer("boardsign.py")
    if not found:
        return [], "wharf-runs' boardsign.py is not installed here"
    try:
        bs = _load_source("boardsign", found)
        keys, why = bs.pinned(helmlib._common())
    except Exception as e:   # noqa: BLE001  # cq: broad-except no keys: the page then names why and asks nothing
        return [], "the pinned keys could not be read (%s)" % type(e).__name__
    return ([], str(why)) if why else (sorted(keys), "")


def _page_meta(tok):
    """The meta tags a locally served page carries: S4's per-serve token (the response only, never index.html on disk),
    and S5's pinned passkeys' credential ids, which the land's WebAuthn call names (public: ids, no key), with
    boardsign's reason when none is pinned, so the sheet never asks a bare "enrol" (S5's landing review). One read of
    the pinned keys per page."""
    meta = '<meta name="helm-token" id="helm-token" content="%s">' % html.escape(tok, quote=True)
    ids, why = _board_pinned()
    meta += '<meta name="helm-board-keys" id="helm-board-keys" content="%s">' % html.escape(",".join(ids), quote=True)
    if not ids:
        meta += '<meta name="helm-board-keys-why" id="helm-board-keys-why" content="%s">' % html.escape(why, quote=True)
    return meta


def board_key_ids():
    """The credential ids of the passkeys pinned for a board land (wharf-runs' boardsign: the overlay's committed
    `regatta/board-keys`, the config dir's copy the same), or [] when none is pinned or it cannot be read."""
    return _board_pinned()[0]


def board_keys_why():
    """Why no passkey is pinned (boardsign's words), or "" when one is."""
    return _board_pinned()[1]


ENROL_PAGE = r"""<!doctype html><meta charset="utf-8"><title>helm board — enrol a passkey</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>:root{color-scheme:light dark}body{font:16px/1.5 system-ui,sans-serif;max-width:44rem;margin:2rem auto;padding:0 16px}
button{font:inherit;padding:.6rem 1rem;border-radius:8px;border:1px solid #8888;background:transparent;color:inherit;cursor:pointer}
pre{white-space:pre-wrap;word-break:break-all;border-top:1px solid #8886;padding-top:.75rem}.bad{color:#c0392b}</style>
<h1>Enrol this browser to land from the board</h1>
<p>One touch makes a passkey for <code>localhost</code> in this browser (Touch ID, or the browser's own prompt). This page
then shows one line. A land from the board verifies only against a key the overlay commits: add the line's word to
the <code>regatta/board-keys</code> line in the overlay's <code>board-keys</code> file, commit it, and run the overlay's bootstrap. Nothing here
writes it for you, and nothing leaves this Mac.</p>
<p><button id="go">Enrol this browser</button></p><pre id="out"></pre>
<script>
const out = (s, bad) => { const e = document.createElement('div'); e.textContent = s; if (bad) e.className = 'bad'; document.getElementById('out').append(e); };
const b64u = b => btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
document.getElementById('go').onclick = async () => {
  if (location.hostname !== 'localhost') { out('Open this page as http://localhost:' + location.port + '/enrol — an IP address is no relying party.', 1); return; }
  if (!window.PublicKeyCredential || window.self !== window.top) { out('This browser offers no passkey here (a framed page, or no WebAuthn): open the address in your default browser.', 1); return; }
  try {
    const cred = await navigator.credentials.create({publicKey: {rp: {name: 'helm board', id: 'localhost'},
      user: {id: crypto.getRandomValues(new Uint8Array(16)), name: 'helm-board', displayName: 'helm board'},
      challenge: crypto.getRandomValues(new Uint8Array(32)), pubKeyCredParams: [{type: 'public-key', alg: -7}],
      authenticatorSelection: {userVerification: 'required', residentKey: 'discouraged'}, attestation: 'none', timeout: 120000}});
    const r = cred.response;
    if (typeof r.getPublicKey !== 'function' || r.getPublicKeyAlgorithm() !== -7 || !r.getPublicKey()) { out('This browser made a key that is not ES256, or would not hand its public key over.', 1); return; }
    out('The line for the overlay (' + navigator.userAgent.slice(0, 80) + '):');
    out('regatta/board-keys ' + cred.id + '.' + b64u(r.getPublicKey()));
    out('With a line already there, add the word after the others, one space apart.');
  } catch (e) { out('Not enrolled: ' + e.name + ': ' + e.message, 1); }
};
</script>
"""


def serve(root, port, idle=2 * 3600, token=None):
    import functools
    import http.server
    import errno
    import selectors
    import socket
    H, _, last = _serve_handler(root, port, token=token)
    handler = functools.partial(H, directory=str(root))
    srvs = [http.server.ThreadingHTTPServer(("127.0.0.1", int(port)), handler)]
    port = srvs[0].server_address[1]            # port 0 asks for any: [::1] takes the one 127.0.0.1 got

    class V6(type(srvs[0])):
        address_family = socket.AF_INET6
    # the page opens as `localhost`, which may resolve to ::1 first: the board holds [::1] on its port too, so no other
    # process (another login's) can listen there and be served as the origin the owner's passkey signs for (S5's
    # landing review). Taken by another: no board at all; no IPv6 or no ::1 here: localhost cannot reach it, 127.0.0.1 alone
    try:
        srvs.append(V6(("::1", int(port)), handler))
    except OSError as e:
        if e.errno not in (errno.EADDRNOTAVAIL, errno.EAFNOSUPPORT):
            srvs[0].server_close()
            print("helm: [::1]:%s is held by another process, so the board will not serve as localhost there (%s)" % (port, e), file=sys.stderr)
            return 1
    left = threading.Timer(2 * idea_capture.DROP_TIMEOUT, idea_capture.sweep_recordings)   # what the server this one replaced was filing has ended by then
    left.daemon = True
    left.start()
    sel = selectors.DefaultSelector()
    for sv in srvs:
        sv.timeout = 0          # the outer select waits; a readiness gone before accept must not block one listener
        sel.register(sv, selectors.EVENT_READ)
    while time.time() - last[0] < idle:
        for k, _ev in sel.select(timeout=60):
            k.fileobj.handle_request()


# ---------------------------------------------------------------------------- the overview

def _today(t, now=None):
    ref = dt.date.fromtimestamp(float(now)) if now is not None else dt.date.today()
    return bool(t) and dt.date.fromtimestamp(float(t)) == ref


def ask_label(title):
    """The label of an ask card whose item is a build's Redesign? question (rabbit-holes S2), else None: the board
    groups it on a lane of its own at the head of the owner's column."""
    return "redesign?" if re.match(r"\s*Redesign\?", str(title or "")) else None


def _card(kind, title, column, **kw):
    c = {"kind": kind, "title": title, "column": column}
    c.update({k: v for k, v in kw.items() if v not in (None, "", [])})
    return c


def local_main_red_cards(rows=None):
    """The host-local check incidents; absent peer is an optional board source."""
    peer = helmlib.peer("main_red.py")
    if not peer:
        return []
    merged, cards = {}, []
    try:
        merged.update(_load_source("main_red_board", peer).read()["cards"])
    except (OSError, ValueError, KeyError, TypeError):
        cards.append(_card("main-red", "main red: host card store unreadable", helmlib.columns()[0],
                           key="main-red:host-store"))
    merged.update({r["key"]: r for r in rows or () if isinstance(r, dict) and r.get("key")})   # peers' rows stand anyway
    for key, row in merged.items():
        try:
            fenced = helmlib.guarded(row["repo"]) or helmlib.guard_unread()
            if row.get("cleared") or (helmlib.board_strips() and fenced):
                continue
            cards.append(_card("main-red", "main is red on %s: %s" % (row["host"], row["suite"]),
                               helmlib.columns()[0], key="main-red:" + key, repo=repo_name(row["repo"]), fenced=fenced or None,
                               rule="Fix brief: " + row["brief"], by=row["host"],
                               # a red reopened under the same key is a new incident: its opening joins the hash, so a
                               # Done the owner gave an earlier one never files it under Later (the build review's round 3)
                               _hash_ids={"opened": row.get("opened")}))
        except (KeyError, TypeError, AttributeError):
            continue
    return cards


def repo_name(path):
    """A task's repo as the board names it: the folder's name, or its main checkout's when the path is a
    session's worktree, so its ask matches the poll's row (_repo_of_cwd's reading, one for both)."""
    return _repo_of_cwd(str(path or "").rstrip("/")) or ""


# The board's charterer and rung names (docs/charterer-2026-11-01.md S6, "On the board"): a ship's card names its
# charterers, a question's card the ladder's rungs that have fired for it. Both are read on this host only — the
# charterers from the private state before public() drops their sessions and Macs, the rungs from the stall road's
# escalations.jsonl (stalls_tick.read_escalations) — and neither for a guarded ship (K6: its ref is public()'s
# `guarded`, and its charterers are counted, never named).
RUNG_NAMES_MAX = 6


def fired_rungs(rows=None):
    """{(plan, ref): [name]}: each question's rungs that fired, in log order — a rung row that pushed (its `via`),
    and the issue machine's open rows (`github-issue #N`). Walked in order, so a withdrawn rung (its question
    answered) drops only what fired before it, each issue-machine row replaces its active issue numbers, and a rung row
    of a new asking (its `asking`) starts the rung names again: a question asked again names what fired for it since. Quiet ({}) on a host with no log (every host that is no yard)."""
    if rows is None:
        try:
            import stalls_tick
            rows = stalls_tick.read_escalations(rungs=True)
        except Exception:   # noqa: BLE001  # cq: broad-except the road's reader costs the names, never the board
            return {}
    out, asking = {}, {}
    for r in rows:
        k = r.get("key")
        if r.get("kind") != "ask" or r.get("guarded") or not isinstance(k, (list, tuple)) or len(k) < 3 \
                or not isinstance(k[2], str) or not r.get("plan"):
            continue
        names, state = out.setdefault((r["plan"], k[2]), []), r.get("state")
        if state == "withdrawn":
            names[:] = [n for n in names if n != r.get("via")]
        elif state in ("open", "class-changed", "unrouted", "closed"):
            # Each issue-machine row is its current inventory, including failed predecessor closes.
            # A later class-changed row drops was_open/also once those closes succeed.
            issues = (r.get("close_failed_issues") or []) if state == "closed" and r.get("close_failed") else []
            if state != "closed":
                issues = ([r["issue"]] if r.get("issue") else []) + \
                    ([r["was"]] if r.get("was_open") and r.get("was") else []) + list(r.get("also") or [])
            names[:] = [n for n in names if not n.startswith("github-issue #")]
            for issue in issues:
                name = "github-issue #%s" % issue
                if name not in names:
                    names.append(name)
        elif state == "rung" and r.get("pushed") and isinstance(r.get("via"), str) and r["via"]:
            # a rung row names its asking (the stall road's `first`): a new one is the question asked again, and a
            # channel that could not withdraw left no row to end the old names
            mark = r.get("asking")
            if mark is not None and asking.get((r["plan"], k[2]), mark) != mark:
                names[:] = [n for n in names if n.startswith("github-issue #")]
            if mark is not None:
                asking[(r["plan"], k[2])] = mark
            if r["via"] not in names:
                names.append(r["via"])
    return {k: v[:RUNG_NAMES_MAX] for k, v in out.items() if v}


def charter_names(st):
    """[`<session[:8]>@<Mac>`] of a ship's live charterers, from the private state; [] for a guarded one, whose
    count the board shows alone (`charterers`)."""
    import charterlib
    live = st.get("charterers") or []
    if not live or charterlib.fenced(st):
        return []
    return ["%s@%s" % (str(r.get("session") or "?")[:8], r.get("host") or "?") for r in live]


def plan_cards(st, fired=None, now=None):
    cards = []
    fired = {} if fired is None else fired
    plan = st.get("topic") or st["id"]
    owner_col = helmlib.columns()[0]
    for t in st["tasks"]:
        human = t.get("kind") == "human"
        by = helmlib.doer(t) or ""
        s = t["status"]
        if human and s not in helmlib.ENDED:
            col = (helmlib.column_for(by) if by.lower() in helmlib.people()
                   else "Running" if s == "running" else "Blocked")
            if t["blockers"] and col.startswith("Needs"):
                col = "Blocked"
        elif s in helmlib.DONE:
            col = "Done today" if _today(t.get("updated"), now=now) else None
        elif s in ("relayed", "parked"):
            col = "Parked / Relayed"
        elif s == "waiting":   # on questions of an ended branch alone, it waits on nobody; a step gated on a decision still does
            gated = str(t.get("progress") or "").startswith("gated on ")   # skipperlib.OWNER_PROGRESS
            moot = any(a.get("branch_over") for a in t["asks"]) and not t["blockers"] and not gated
            col = "Parked / Relayed" if moot else owner_col
        elif s in ("blocked", "failed") or (s == "planned" and t["blockers"]):
            col = "Blocked"
        elif s in ("running", "built"):
            col = "Running"
        else:
            col = None
        if not col:
            continue
        if not st.get("standing_asks"):
            cards.append(_card("human" if human else "task", t["title"], col, plan=plan, plan_id=st["id"], task=t.get("id"),
                               repo=repo_name(t.get("repo")), by=by or ((t.get("session") or "")[:8]),
                               status=s, eta=t.get("eta"), cost=t.get("cost"), est=t.get("est_to_go"),
                               blockers=t["blockers"], parked=t["parked"], updated=t.get("updated"),
                               overrun=t.get("overrun"), guarded=t.get("guarded"),
                               # a skipper's run is in no ship's lane, so Fleet's run cell reads these from the card
                               started=t.get("run_started") or t.get("started"), progress=t.get("progress"),
                               # the run-end digest's line (overhead S3): what the last run's end left, and who owes it
                               digest=None if t.get("guarded") else (t.get("digest") or {}).get("line")))
        for a in t["asks"]:
            if _ask_owed(a):   # over_asks: a branch that ended leaves its question settled or moot
                # a held dnd item and any ask in mode ask wait on the owner alone: no skipper answers them (S5)
                acol = owner_col if s == "waiting" or a.get("fallback") or a.get("mode") in ("ask", "dnd") else "Parked / Relayed"
                repo = repo_name(t.get("repo"))
                course, github = ask_links(repo, t.get("branch"), a["ref"].rpartition("#")[0])
                cards.append(_card("ask", a.get("summary") or a["ref"], acol, plan=plan, plan_id=st["id"], ref=a["ref"], task=t.get("id"),
                                   label=ask_label(a.get("summary")),
                                   repo=repo, reversible=a.get("reversible"),
                                   recommended=a.get("recommended"), updated=a.get("opened"), guarded=t.get("guarded"),
                                   mode=a.get("mode"), held="held for %s (dnd)" % helmlib.display(helmlib.people()[0]) if a.get("mode") == "dnd" else None,
                                   course=course, github=github, branch=t.get("branch"), hash=a.get("hash"),
                                   course_from=ask_page_from(repo, t.get("branch"), a["ref"].rpartition("#")[0]),
                                   _hash_ids={"course": ask_here(repo, t.get("branch"), a["ref"].rpartition("#")[0])},
                                   rungs=None if t.get("guarded") else fired.get((st["id"], a["ref"]))))
    return cards


# skipper-modes S5: every ask card carries `keel line`'s two links that cost no deploy — the doc's
# course page as its pin already holds it (keel's sheep pins: `keel line` deploys, the board never
# does) and GitHub's read view of the doc on its branch (keel's urls(), the repo's `github` in the
# registry). One that cannot be read is left out, never guessed.
_KEEL = []


def _keel():
    if not _KEEL:
        p = helmlib.peer("keel")
        try:
            _KEEL.append(helmlib._common().load_source("keel_board", str(p)) if p else None)
        except Exception:
            _KEEL.append(None)
    return _KEEL[0]


def _github_slug(repo):
    try:
        p = helmlib._common().repos_json()
        r = (json.loads(p.read_text()).get("repos") or {}).get(repo) if p else None
    except (OSError, ValueError, AttributeError):
        return None
    return r.get("github") if isinstance(r, dict) else None


_PINS = []   # [(read at, doc_pages.Pages)]: one read per render — sheep.json is megabytes (S2's review: ~0.3 s a read)


def _page(repo, branch, rel):
    """The doc's spacesheep page ({"url", "space", "branch"}; doc_pages.Pages.find), from this host's keel pins and
    the peers' as the poll last read them; {} when no host deployed one. Its `branch` is another than BRANCH when only
    a sibling branch's page exists."""
    if not _PINS or time.time() - _PINS[0][0] > 60:
        import doc_pages
        k = _keel()
        try:
            pins = k.pins() if k is not None else {}
        except Exception:   # cq: broad-except pins that will not read leave the peers' pages
            pins = {}
        _PINS[:] = [(time.time(), doc_pages.Pages(pins, doc_pages.peer_pins()))]
    return _PINS[0][1].find(repo, branch, rel) or {}


def ask_page_from(repo, branch, rel):
    """The branch whose page a doc's course link opens when its own branch has none, else None: the board says so on
    the link, since a Save there answers that branch's doc, not this one's."""
    page = _page(repo, branch, rel)
    return page["branch"] if page and page["branch"] != branch else None


def ask_here(repo, branch, rel):
    """The page this host pins for the doc's own branch, else None: what a card's hash reads (`_hash_ids`), so a peer's or
    a sibling branch's page, found or lost with a read, never wakes a card done or snoozed."""
    page = _page(repo, branch, rel)
    return page.get("url") if page.get("here") and page.get("branch") == branch else None


def ask_links(repo, branch, rel):
    """(course, github) for a doc on a branch, each None when it cannot be read."""
    if not (repo and branch and rel):
        return None, None
    k = _keel()
    course, github = _page(repo, branch, rel).get("url"), None
    if k is not None:
        slug = _github_slug(repo)
        if slug:
            try:
                github = k.urls(slug, branch, rel)[0]
            except Exception:
                github = None
    return course, github


# The whole doc in place (helm-board-ux S2, `queue`): the Course page from its content origin,
# `https://<space>.spacesheep.app/`, the space read from keel's pin, this host's or a peer's (doc_pages.py); a doc
# no host deployed carries none, and the card's GitHub link (keel's urls()) stands for the doc there.
# The frame case, read 2026-11-02 against a pinned Course page: anonymous, with the CLI's key as a Bearer
# header and as a cookie, the content origin answers 200 with no content-security-policy and no
# x-frame-options — a 4,354-byte shell, the same three ways, so no frame header refuses a frame. The shell
# is the catch: it renders only inside a frame (`window.parent===window` shows "Open this space at
# spacesheep.dev") and takes its sign-in ticket only from a parent at spacesheep.dev or *.spacesheep.dev
# (`trusted(o)`), then fetches /index.html with that ticket's token. The board's page runs on its own
# content origin (or 127.0.0.1), which the shell does not trust, so a private Course page framed by the
# board stays on its shell. D4 (docs/helm-board-ux-2026-10-26.md) is answered C, by surface: the local page
# renders the whole doc from the doc on disk at a click, the deployed board opens the Course page in its own
# tab, signed in there — the card's `course` URL, never `frame`, whose shell shows only "Open this space at
# spacesheep.dev" outside a frame. `frame` serves one road: the board framing the Course page while the board
# itself sits under a spacesheep.dev parent, the only parent the shell takes a sign-in from (S11).
CONTENT_ORIGIN = "https://%s.spacesheep.app/"


def ask_frame(repo, branch, rel):
    """The content-origin URL of the page the doc's own branch has, or None: the frame stands for this doc whole, so a
    sibling branch's page, whose text may differ, is a link alone."""
    page = _page(repo, branch, rel)
    space = page.get("space") if page.get("branch") == branch else None
    return CONTENT_ORIGIN % space if space and re.match(r"^[0-9a-f-]{8,64}$", str(space)) else None


# What an ask card carries from ask poll's row for the Decide feed (S2): the item's own section, its options,
# its first line and the worktree on this host (the VS Code link), the steps that wait on it, its content hash,
# the branch's tip and time, and the doc's title and Summary (moved onto the doc's group in `queue`).
ASK_FIELDS = ("section", "options", "line", "step_waits", "hash", "worktree", "sha", "summary", "doc_title", "reopened",
              "tier", "rec", "tradeoffs", "pick_mode", "stop_doc",   # keel's tier and recommended letter or set, as the poll read them
              "signed_only",   # helmlib.signed_only: the drain takes the owner's signed answer alone, so board.js offers no other
              "table_only")   # its options are only a table's rows: board.js says why the card has no buttons


def ask_key(repo, branch, rel, item):
    """The reconcile key the page keys a decision by (`queue`): repo@branch:rel#D3."""
    return "%s@%s:%s#%s" % (repo, branch, rel, item)


def poll_cards(states=None):
    """One card per open ask in ask poll's cache, as the board shows them (board-cleanup S1): a template's
    or a test's D-items are none, nor a branch whose PR is merged or closed (the cache may hold rows the
    poll's own filter did not see: carried rows, an older poll's), and one doc item on two branches is one
    card, the newest branch's. The cache keeps every row: keel's lookout watches it per branch."""
    p = Path(os.environ.get("ASK_CACHE_DIR") or Path(os.environ.get("HOME") or Path.home()) / "Library/Caches/ask") / "asks.json"
    try:
        d = json.loads(p.read_text())
    except (OSError, ValueError):
        return []
    rows = [a for a in d.get("asks") or [] if isinstance(a, dict) and not helmlib.not_an_ask(a.get("rel"))
            and not helmlib.branch_ended(states or {}, a.get("repo"), a.get("branch"), a.get("sha"), a.get("t"))]
    # a guarded repo's row holds its keys alone in the shared cache: its words come back from the checkout's own .git
    # (ask's fence_asks), the first-seen time staying the shared row's; a row the fenced file lacks stays bare
    whole = {}
    for i, a in enumerate(rows):
        if a.get("fenced"):
            src = str(a.get("src") or "")
            if src not in whole:
                whole[src] = helmlib.fenced_rows(src)
            w = whole[src].get(a.get("key"))
            if w:
                rows[i] = dict(w, asked=a.get("asked", w.get("asked")), fenced=True)
    out = []
    # a guard list that may be short (helmlib.guard_unread: no `regatta/guarded`, a torn registry) keeps every
    # row's doc words home, as ask poll's scan does; the card stays as main showed it, its title and links
    unread = helmlib.board_strips() and helmlib.guard_unread()   # a board that strips nothing has no words to keep home
    for a in helmlib.newest_per_item(rows):
        course, github = ask_links(a.get("repo"), a.get("branch"), a.get("rel"))
        frame, course_from = ask_frame(a.get("repo"), a.get("branch"), a.get("rel")), ask_page_from(a.get("repo"), a.get("branch"), a.get("rel"))
        if a.get("stop_doc") and course_from:
            # a temporary question needs its own answer form, never a sibling branch's page; its name and frame go
            # with the link, as absorb_polled drops them, or board.js's fallback labels GitHub as that page (review r2)
            course = frame = course_from = None
        out.append(_card("ask", a.get("title") or a.get("item"), helmlib.columns()[0], repo=a.get("repo"), ref="%s#%s" % (a.get("rel"), a.get("item")),
                         label=None if unread else ask_label(a.get("title")),
                         branch=a.get("branch"), reversible=a.get("reversible"), recommended=a.get("recommended"),
                         course=course, github=github, frame=frame, course_from=course_from,
                         _hash_ids={"course": ask_here(a.get("repo"), a.get("branch"), a.get("rel"))},
                         key=ask_key(a.get("repo"), a.get("branch"), a.get("rel"), a.get("item")), rel=a.get("rel"), item=a.get("item"),
                         # an epoch, as the page's ago() reads: when the poll first saw the item, else its branch tip's time
                         updated=next((x for x in (a.get("asked"), a.get("t")) if isinstance(x, (int, float))), None),
                         # K6 at render too: a row written while the registry read may name a repo it now guards;
                         # only a board that strips guarded cards marks one (helmlib.board_strips)
                         guarded=helmlib.board_guarded(a.get("repo")) or None,
                         # a guarded repo's card on the owner's whole board: kept off every copy on this host (local_view)
                         fenced=bool(a.get("fenced") or helmlib.guarded(a.get("repo"))) or None,
                         **{f: a.get(f) for f in ASK_FIELDS if not (unread and f in helmlib.DOC_TEXT)}))
    return out


def _memo_at(path):
    """(repo, branch, rel) of a doc by its path in a checkout this Mac has, (None, None, None) elsewhere."""
    for name, tops in helmlib.repo_tops().items():
        for top in tops:
            try:
                rel = Path(path).relative_to(top).as_posix()
            except ValueError:
                continue
            parts = rel.split("/")
            if parts[:2] == [".claude", "worktrees"] and len(parts) > 3:   # a worktree's doc is its own branch's
                top, rel = Path(top, *parts[:3]), "/".join(parts[3:])
            return name, _checkout_branch(top), rel
    return None, None, None


# overview's output lines from this pass's memo_cards, cleared at each overview and each memo_cards
_MEMO_NOTE = []


def memo_cards(skip_docs):
    _MEMO_NOTE.clear()
    if os.environ.get("PLAN_NO_MEMO"):
        return []
    try:
        keel = helmlib.peer("keel")   # keel's: the docs' cards; none without it
        if not keel:
            return []
        r = subprocess.run([sys.executable, str(keel), "list", "--root", str(Path.home() / "projects"), "--json"],
                           capture_output=True, text=True, timeout=120)
        if getattr(r, "returncode", 0) != 0:
            _MEMO_NOTE.append("memos: keel list unreadable (exit %d)" % r.returncode)
            print("helm: keel list unreadable (exit %d); memo cards skipped" % r.returncode, file=sys.stderr)
            return []
        rows = json.loads(r.stdout or "[]")
        if not isinstance(rows, list):
            raise ValueError("not a list")
    except subprocess.TimeoutExpired as e:
        _MEMO_NOTE.append("memos: keel list timed out (%gs)" % (e.timeout or 120))
        print("helm: keel list timed out (%gs); memo cards skipped" % (e.timeout or 120), file=sys.stderr)
        return []
    except (ValueError, RecursionError, OSError) as e:
        _MEMO_NOTE.append("memos: keel list unreadable (%s)" % type(e).__name__)
        print("helm: keel list unreadable (%s); memo cards skipped" % type(e).__name__, file=sys.stderr)
        return []
    out = []
    for r in memo_rows(rows):
        if not r.get("open") or Path(r["path"]).name in skip_docs:
            continue
        course = github = page_from = here = None
        label = (r.get("repo") or "").split("@")[0]
        named = bool(r.get("branch") and r.get("rel"))   # keel names them for a branch's memo alone; a checkout's is read off its path
        at = (label, r["branch"], r["rel"]) if named else _memo_at(r["path"])
        if all(at):
            course, github = ask_links(*at)
            page_from, here = ask_page_from(*at), ask_here(*at) if named else None
        out.append(_card("memo", r.get("title") or Path(r["path"]).name, helmlib.columns()[0], repo=(r.get("repo") or "").split("@")[0],
                         doc=r["path"], open=r["open"], review=r.get("review"), keel=keel_text(r.get("keel"), r.get("files")),
                         course=r.get("course") or course, github=github, course_from=None if r.get("course") else page_from,
                         _hash_ids={"course": r.get("course") or here, "github": github if named else None},
                         # the whole label too: a guarded repo a folder down (`group/repo`) is not named by its first part
                         guarded=any(helmlib.board_guarded(x) for x in {label, label.split("/")[0]}),
                         fenced=any(helmlib.guarded(x) for x in {label, label.split("/")[0]}) or None))
    return out


# The week's /embark sitting (the owner, 2026-10-24: "presented on helm dashboard as its course doc"):
# aurora's weekly-run writes docs/embark/embark-<date>.md in regatta after the sextant, and the newest
# open one leads the owner's column, labelled Embark — a memo card (this Mac's `keel list`) or a
# lookout card (`repo@branch:docs/embark/…`), this Mac's or a peer's: the Mac that runs the sextant
# writes it on its own branch, and the other Mac's board shows it once a lookout card exists for it
# (an answer event); until then only the writing Mac's board does.
EMBARK_RE = re.compile(r"(?:^|[/:])docs/embark/embark-(\d{4}-\d\d-\d\d(?:-late)?)\.md$")


def embark_first(cards):
    """`cards` with the newest embark memo's card first, titled and labelled Embark; unchanged when
    the owner's column holds none. Equal dates keep the first found: a memo card, read before the
    lookout's."""
    owner, best = helmlib.columns()[0], None
    for c in cards:
        m = EMBARK_RE.search(str(c.get("doc") or "")) if c.get("column") == owner and c.get("kind") in ("memo", "lookout") else None
        if m and (best is None or m.group(1) > best[0]):
            best = (m.group(1), c)
    if best is None:
        return cards
    c = best[1]
    c["label"] = "Embark"
    if not (c.get("course") or c.get("github")):
        doc = str(c.get("doc") or "")
        repo = branch = rel = None
        if "@" in doc and ":" in doc:   # a lookout card's repo@branch:path
            head, rel = doc.split(":", 1)
            repo, branch = head.split("@", 1)
        else:                           # a memo card's absolute path: the branch is its checkout's
            try:
                m = EMBARK_RE.search(doc)
                rel = "docs/embark/" + doc.rsplit("/", 1)[-1] if m else None
                branch = subprocess.run(["git", "-C", str(Path(doc).parent), "rev-parse", "--abbrev-ref", "HEAD"],
                                        capture_output=True, text=True, timeout=10).stdout.strip() or None
                repo = c.get("repo")
            except (OSError, subprocess.TimeoutExpired):
                pass
        course, github = ask_links(repo, branch, rel)
        if course:
            c["course"], c["course_from"] = course, ask_page_from(repo, branch, rel)
            c["_hash_ids"] = dict(c.get("_hash_ids") or {}, course=ask_here(repo, branch, rel))
        if github:
            c["github"] = github
    if not str(c.get("title") or "").startswith("Embark"):
        c["title"] = "Embark %s — %s" % (best[0], c.get("title") or "")
    return [c] + [x for x in cards if x is not c]


# Run on a peer over ssh (`python3 -`): find its core as lib/find_core.py does (its source is sent,
# as stalls sends its probe), then print that host's `keel lookout --status --json`. Exit 2 without
# a core, 3 without keel; either is no cards from it.
PEER_LOOKOUT_MAIN = """
sys.path.insert(0, hooks())
import common, subprocess
k = common.tool("keel")
if not k:
    sys.exit(3)
r = subprocess.run([sys.executable, str(k), "lookout", "--status", "--json"], capture_output=True, text=True, timeout=50)
sys.stdout.write(r.stdout)
sys.exit(r.returncode)
"""
# a lookout's card that only says another host's own lookout acts: once that host's cards are read,
# the board shows its card instead (S6 landing review, 19). Keel's wording, matched loosely; a
# rewording shows both cards again, never hides one.
# Since routed comments S3 the words are "that host's lookout acts" (the host rule names no branch's host).
OTHER_LOOKOUT_RE = re.compile(r"(?:\bits (?:own )?|\bthat host's )lookout (?:acts|starts the run)\b")


def peer_lookout_rows():
    """{host: {"cards": [card rows], "armed": bool}} of each peer's lookout (S6 landing review, 19):
    the build Mac's cards sit in its own lookout.jsonl. Read as stall_cards reads the peer — stalls.peers()
    (STALLS_PEERS), over STALLS_SSH, one ssh each, BatchMode — and only a host that answered is in the
    result. `armed` is the peer's own word: a disarmed lookout answers with no cards and acts on
    nothing (S11b finish review). PLAN_NO_PEER keeps a test off ssh."""
    if os.environ.get("PLAN_NO_PEER"):
        return {}
    try:
        import stalls
        hosts = stalls.peers()
        src = "__file__ = '/peer/probe/lib/find_core.py'\n" + (Path(__file__).resolve().parent.parent / "lib" / "find_core.py").read_text() + PEER_LOOKOUT_MAIN
    except Exception:
        return {}
    ssh = os.environ.get("STALLS_SSH") or "ssh"
    out = {}
    for h, alias in sorted(hosts.items()):
        try:
            r = subprocess.run([ssh, "-o", "BatchMode=yes", "-o", "ConnectTimeout=%d" % stalls.SSH_TIMEOUT, alias, "python3 -"],
                               input=src, capture_output=True, text=True, timeout=60)
            st = json.loads(r.stdout or "{}") if r.returncode == 0 else None
            rows = st.get("cards") if st is not None else None
        except (subprocess.TimeoutExpired, ValueError, OSError, AttributeError):
            continue
        if isinstance(rows, list):
            out[h] = {"cards": rows, "armed": st.get("armed") is True}
    return out


def branch_host(doc):
    """The host a lookout card's `repo@claude/<host>/…:path` doc names, or None."""
    parts = str(doc or "").partition("@")[2].partition(":")[0].split("/")
    return parts[1] if len(parts) > 2 and parts[0] == "claude" else None


def lookout_there(doc, armed):
    """Whether the lookout of the host DOC's branch names is one of ARMED. A stand-in there (the core's host_word) names
    no host: then that of each peer (stalls.peers) it may stand for, answered or not. A host this Mac has no road to is not seen."""
    word, common = branch_host(doc), helmlib._common()
    if not hasattr(common, "standin_hosts"):   # a core from before the rule: every word is a host's name
        return word in armed
    tops = helmlib.repo_tops().get(Path(str(doc or "").partition("@")[0]).name) if common.is_standin(word) else None
    try:
        if not tops or not common.may_stand_in(tops[0], word):
            return word in armed
        import stalls
        made = common.standin_hosts(tops[0], word, [*armed, *stalls.peers()])
    except common.HostWordError:
        return False
    return bool(made) and armed.issuperset(made)


_RETRYING = set()   # (repo, branch) of each page Save the lookout still retries, as lookout_cards read them this pass


def lookout_cards(states=None):
    """The lookout's open cards (crosstalk S6): a doc it could not hail or start a run for, a branch on
    another host — `keel lookout --status --json`, one card each in the owner's column (the lookout
    names no other). Its doc is `repo@branch:path`; the card text is the why. Each peer's cards too,
    read over ssh (S6 landing review, 19), their why led by the host; a peer read drops this Mac's
    cards that only say that host's own lookout acts. PLAN_KEEL is a test's stand-in; PLAN_NO_MEMO
    keeps a test off the real state. No keel, an old keel without the flag, a keel that fails, a peer
    that does not answer: no cards from it, never the board's failure. A card on a branch whose PR is
    merged or closed is no card (board-cleanup S1: 23 of 31 on one Mac, 2026-10-26); the lookout's own
    state keeps it."""
    _REFS.clear()   # this pass's refs (stall_cards clears it again for its own read)
    _RETRYING.clear()
    rows = []
    try:
        keel = os.environ.get("PLAN_KEEL") or (None if os.environ.get("PLAN_NO_MEMO") else helmlib.peer("keel"))
        if keel:
            r = subprocess.run([sys.executable, str(keel), "lookout", "--status", "--json"],
                               capture_output=True, text=True, timeout=60)
            rows = json.loads(r.stdout or "{}").get("cards") or []
    except (subprocess.TimeoutExpired, ValueError, OSError, AttributeError):
        rows = []
    rows = [(None, r) for r in (rows if isinstance(rows, list) else [])]
    peers = peer_lookout_rows()
    # a local "its own lookout acts" card gives way only to the lookout of the host its branch names
    # (claude/<host>/…), and only when that host answered armed: a disarmed peer acts on nothing, so its
    # empty answer replaces no card (S11b finish review). A peer's own such card is about another
    # host's branch — this Mac's, whose cards are already here — and is never shown.
    armed = {h for h, st in peers.items() if st["armed"]}
    rows = [(h, r) for h, r in rows if not (isinstance(r, dict) and OTHER_LOOKOUT_RE.search(str(r.get("card") or ""))
                                            and lookout_there(r.get("doc"), armed))]
    rows += [(h, r) for h, st in peers.items() for r in st["cards"]
             if not (isinstance(r, dict) and OTHER_LOOKOUT_RE.search(str(r.get("card") or "")))]
    out = []
    for h, r in rows:
        if not isinstance(r, dict) or not r.get("card"):
            continue
        doc = str(r.get("doc") or "")
        repo, _, rest = doc.partition("@")
        branch, _, rel = rest.partition(":")
        # the branch's tip, so a branch that moved on past its merged PR keeps its card (as stall_gone)
        tip = next((t for t in (_tip(top, branch) for top in helmlib.repo_tops().get(Path(repo).name, [])) if t[0]),
                   (None, None)) if rest else (None, None)
        retrying_answer = r.get("save_lost") or (
            r.get("answer_retry") and r.get("event") == "save" and r.get("action") == "gated")
        if rest and retrying_answer:
            _RETRYING.add((Path(repo).name, branch))
        elif rest and helmlib.branch_ended(states or {}, Path(repo).name, branch, *tip):
            continue
        items = r.get("items") if isinstance(r.get("items"), list) else []
        course, github = ask_links(Path(repo).name, branch, rel)
        # the guard fails closed: a doc not in repo@branch:path form is judged by its whole string
        # by: the owner, lower-case, as the human cards' doer field and lane (helmlib D3-A)
        out.append(_card("lookout", " ".join([rel or doc or "?"] + [str(i) for i in items]),
                         helmlib.columns()[0], repo=repo if rest else None, by=helmlib.people()[0], ref=branch, doc=r.get("doc"),
                         evidence=("%s: " % h if h else "") + str(r["card"]), updated=r.get("ts"), host=h,
                         course=course, github=github, course_from=ask_page_from(Path(repo).name, branch, rel),
                         # its links are no news: a done or a snooze taken before a page was found still holds it
                         _hash_ids={"course": None, "github": None},
                         # its key names the doc and its items, so it stays one card's whatever else is listed (S2)
                         key="lookout:%s#%s" % (doc or "?", ",".join(str(i) for i in items) or r.get("id") or ""),
                         guarded=helmlib.guarded(repo if rest else doc)))
    return out


def memo_rows(rows):
    """`keel list --json`'s rows with a nested set folded into its entry's row (shape section 3: one
    card per entry): the entry's `open` becomes the set's, and `files` its file count. A component
    whose entry is not in the rows stays a card of its own."""
    entries = {str(Path(r["path"]).resolve()): r for r in rows if not r.get("set")}
    out = []
    for r in rows:
        e = entries.get(r.get("set") or "")
        if r.get("set") and e is not None:
            e["open"] = (e.get("open") or 0) + (r.get("open") or 0)
            e["files"] = (e.get("files") or 1) + 1
            continue
        out.append(r)
    return out


def keel_text(k, files=None):
    """`building · 8 of 15 steps` (and `· 4 files` for a set): the Keel word and the plan's count."""
    if not k:
        return None
    s = k.get("word") or ""
    if k.get("steps"):
        s += " · %d of %d steps" % tuple(k["steps"])
    return s + (" · %d files" % files if files and files > 1 else "")


def _dispatch_rc():
    """wharf-runs' dispatch-rc as a module, for typed(): a run record's numbers may be strings on
    disk (B0). ImportError when it is not installed: the callers' own guards take it."""
    from importlib.machinery import SourceFileLoader
    from importlib.util import module_from_spec, spec_from_loader
    path = helmlib.peer("dispatch-rc")
    if not path:
        raise ImportError("dispatch-rc not installed (wharf-runs)")
    loader = SourceFileLoader("dispatch_rc", str(path))
    mod = module_from_spec(spec_from_loader("dispatch_rc", loader))
    loader.exec_module(mod)
    return mod


def _alive(same, st):
    """dispatch-rc's same(), where a record it cannot read (a pid past 2**31, a session file that is
    no object) is a run that is not running, never a traceback that takes the board down."""
    try:
        return same(st)
    except Exception:
        return False


def run_cards():
    """Orphan runs (no skipper — every autofinish run), runs the ask guard failed, and sessions at a
    permission prompt (`waitingFor` in the registry): the same unwatched ask by another door."""
    out = []
    runs = Path(os.environ.get("HOME") or Path.home()) / "Library/Logs/claude-weekly/run-seed-runs"
    cutoff = time.time() - 86400
    try:
        rc = _dispatch_rc()
        typed, same = rc.typed, rc.same
    except Exception:   # a broken dispatch-rc must not take the board with it: string starts drop off instead
        typed, same = (lambda st: st), (lambda st: True)
    for f in glob.glob(str(runs / "*.json")):
        try:
            st = typed(json.loads(Path(f).read_text()))
        except (OSError, ValueError):
            continue
        # no record, no start, or one that is no number even after typed(): not a run of the last day
        if not isinstance(st, dict) or not isinstance(st.get("started"), (int, float)) or isinstance(st["started"], bool) \
                or st["started"] < cutoff:
            continue
        repo = Path(st.get("repo") or "").name
        if st.get("ask_guard"):
            out.append(_card("run", "%s: %s" % (st.get("topic"), st["ask_guard"]), "Blocked", repo=repo, updated=st.get("ended"),
                             session=st.get("session"), guarded=helmlib.guarded(repo), _cwd=st.get("repo")))
        # no end recorded is not proof of a run: a crash or a reboot ends one without writing it
        elif not st.get("ended") and not st.get("manager") and _alive(same, st):
            out.append(_card("run", "%s (no skipper)" % st.get("topic"), "Running", repo=repo, by="dispatch",
                             updated=st.get("started"), guarded=helmlib.guarded(repo), _cwd=st.get("repo")))
    sys.path.insert(0, str(HERE))
    import asklib
    for f in glob.glob(str(asklib.sessions_dir() / "*.json")):
        try:
            d = json.loads(Path(f).read_text())
        except (OSError, ValueError):
            continue
        if d.get("status") == "waiting" and asklib.pid_alive(d.get("pid")):
            out.append(_card("permission", "%s waits: %s" % (d.get("name") or d.get("sessionId", "")[:8], d.get("waitingFor") or "input"),
                             helmlib.columns()[0], repo=Path(d.get("cwd") or "").name.split("/")[-1], updated=(d.get("updatedAt") or 0) / 1000,
                             session=d.get("sessionId"),
                             guarded=helmlib.guarded(d.get("cwd") or ""), _cwd=d.get("cwd")))
    return out


VSCODE_OPEN = "vscode://anthropic.claude-code/open?session=%s"   # pickup's reopen link (its SCHEME)


def waiting_cards(judged, here=None):
    """skipper-modes S5: one card per session on either Mac whose last reply ends on the WAITING line
    — the repo, "waiting on <owner>" and a link, never free text (session-asks K6: the board has other
    readers). The link opens a session of this Mac in VS Code; a peer's opens its branch on GitHub,
    since the laptop's VS Code cannot open a peer's session. And a peer's sessions at a permission
    prompt, which this Mac's registry read (run_cards) cannot see."""
    here = here or helmlib.host()
    out = []
    for w in judged.get("waiting") or []:
        repo = _repo_of_cwd(w.get("cwd"))
        if w.get("host") == here:
            url = VSCODE_OPEN % w.get("session_id")
        else:
            slug = _github_slug(repo)
            url = "https://github.com/%s/tree/%s" % (slug, w["branch"]) if slug and w.get("branch") else None
        out.append(_card("waiting", "%s · waiting on %s" % (session_topic(w), helmlib.display(helmlib.people()[0])), helmlib.columns()[0],
                         repo=repo, by=w.get("host"), url=url, branch=w.get("branch"),
                         session=w.get("session_id"), updated=w.get("since"), guarded=helmlib.guarded(w.get("cwd") or ""),
                         _cwd=w.get("cwd")))
    for x in judged.get("prompts") or []:
        out.append(_card("permission", "waits at a prompt", helmlib.columns()[0], repo=_repo_of_cwd(x.get("cwd")), by=x.get("host"),
                         session=x.get("session_id"), updated=x.get("updated"), guarded=helmlib.guarded(x.get("cwd") or ""),
                         _cwd=x.get("cwd")))
    return out


DATE_PREFIX = re.compile(r"^\d{4}-\d\d-\d\d-")


def session_topic(w):
    """What a waiting card names (board-cleanup S1: "waiting on <owner>" alone said nothing): the
    branch's topic (`claude/<host>/<date>-<topic>` → `<topic>`), else the worktree's folder, else the
    session's first 8 characters."""
    b = str(w.get("branch") or "")
    if b and b not in ("main", "master", "HEAD"):
        return DATE_PREFIX.sub("", b.rsplit("/", 1)[-1]) or b
    parts = Path(str(w.get("cwd") or "")).parts
    if "worktrees" in parts and parts.index("worktrees") + 1 < len(parts):
        return parts[parts.index("worktrees") + 1]
    return (w.get("session_id") or "?")[:8]


def _repo_of_cwd(cwd):
    """A session's repo as the board names one: its main checkout's folder, a worktree's too."""
    if not cwd:
        return None
    parts = Path(cwd).parts
    if ".claude" in parts and parts[parts.index(".claude") + 1:parts.index(".claude") + 2] == ("worktrees",):
        parts = parts[:parts.index(".claude")]
    return parts[-1] if parts else None


STALL_DAYS = 7   # a stall older than this is a header count with its age, no card (board-cleanup S1); HELM_STALL_DAYS overrides


def stall_days():
    try:
        return float(os.environ.get("HELM_STALL_DAYS") or STALL_DAYS)
    except ValueError:
        return STALL_DAYS


_BRANCHES = []


def _branches():
    """wharf's hooks/branches.py, for prove(); None without wharf: a stall with no PR then keeps its card."""
    if not _BRANCHES:
        try:
            p = helmlib.peer("branches.py")
            _BRANCHES.append(helmlib._common().load_source("wharf_branches", str(p)) if p else None)
        except Exception:   # noqa: BLE001 — a broken peer costs the content check, never the board
            _BRANCHES.append(None)
    return _BRANCHES[0]


_REFS = {}   # one for-each-ref a checkout a pass: (refs, main target, main's tip) by top; stall_cards clears it


def _refs(top):
    """{refname: (sha, commit time)} of a checkout's branches, local and origin's, read with one git call a pass
    (issue [board-pass-load]: five git calls a stall, 0.05 s each at load 70); {} when git will not read."""
    key = str(top)
    if key not in _REFS:
        try:
            r = subprocess.run(["git", "-C", key, "for-each-ref", "--format=%(refname) %(objectname) %(committerdate:unix)",
                                "refs/heads/", "refs/remotes/origin/"], stdin=subprocess.DEVNULL, capture_output=True,
                               text=True, timeout=30)
            rows = r.stdout.splitlines() if r.returncode == 0 else []
        except (OSError, subprocess.TimeoutExpired):
            rows = []
        refs = {}
        for line in rows:
            parts = line.rsplit(" ", 2)
            if len(parts) == 3:
                try:
                    refs[parts[0]] = (parts[1], float(parts[2] or 0))
                except ValueError:
                    continue
        _REFS[key] = refs
    return _REFS[key]


def _tip(top, branch):
    """(sha, commit time) of `branch` in a checkout, its local ref else origin's; (None, None)."""
    refs = _refs(top)
    return refs.get("refs/heads/" + branch) or refs.get("refs/remotes/origin/" + branch) or (None, None)


def _main_of(top, br):
    """(target ref, its tip) where landed work is measured in a checkout (branches.target), read once a pass."""
    key = ("main", str(top))
    if key not in _REFS:
        tgt = br.target(top, br.main_branch(top))
        _REFS[key] = (tgt, br.out(top, "rev-parse", "-q", "--verify", tgt + "^{commit}") if tgt else "")
    return _REFS[key]


def landed_on_main(top, branch):
    """wharf's branches.prove() of `branch` against origin's main, or None. Only "every changed file
    identical on main" counts: "no net change" is a branch with nothing to land, and "merged" (its tip on
    main) is also what a branch reset onto main reads (AGENTS.md, the vacuous proofs); a branch merged as
    it stood has a merged PR, which the caller reads first."""
    br = _branches()
    if br is None:
        return None
    try:
        b = br.Branch(branch)
        refs = _refs(top)
        mine = (refs.get("refs/heads/" + branch) or (None,))[0]
        setattr(b, "local", mine)   # the attribute's plain spelling reads as a LAN name to the publish gate
        b.remote = (refs.get("refs/remotes/origin/" + branch) or (None,))[0]
        tgt, main_at = _main_of(top, br)
        if not (b.tips and tgt):
            return None
        tip = "%s\0%s\0%s\0%s" % (top, branch, mine or "", b.remote or "")
        known = _landed_kept(tip, main_at)
        if known is not None:
            return known or None
        proof = br.prove(top, b, tgt)
    except Exception:   # noqa: BLE001
        return None
    proof = proof if proof and set(proof.split(" / ")) == {"every changed file identical on main"} else None
    _landed_keep(tip, main_at, proof)
    return proof


# landed_on_main's answers kept across board passes (issue [board-pass-load]: 98 proves a pass, 22 s of a 240 s
# budget, on 2026-12-13): a proof by the branch's tips for LANDED_YES_S (main reverting the change is rare, and a day
# bounds how long its stall stays hidden); a "not landed" by its tips for LANDED_NOT_S, one prove per stall an hour. A
# prove whose git read timed out answers "not landed" too: kept, it shows the stall's card for that hour, never hides one.
# The file holds only what the last pass asked, so it stays the size of the stalls it serves.
_LANDED = {}
LANDED_YES_S = 86400
LANDED_NOT_S = 3600   # a "not landed" stands an hour whatever main does: main moves every few minutes, and work landed
                      # through another branch (no PR of its own, the one case this proves) keeps its stall card an hour more


def _landed_file():
    return cache_root() / "landed-proofs.json"


def _landed_kept(tip, main_at):
    """The kept answer for these tips: the proof, "" for a "not landed" under its hour, None when unknown."""
    if "kept" not in _LANDED:
        try:
            raw = json.loads(_landed_file().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raw = {}
        _LANDED["kept"] = raw if isinstance(raw, dict) else {}
        _LANDED["used"] = {}
    row = _LANDED["kept"].get(tip)
    if not isinstance(row, dict):
        return None
    at = row.get("at")
    fresh = isinstance(at, (int, float)) and not isinstance(at, bool)
    if isinstance(row.get("proof"), str) and row["proof"]:
        if not (fresh and 0 <= time.time() - at < LANDED_YES_S):
            return None
        _LANDED["used"][tip] = row
        return row["proof"]
    if fresh and 0 <= time.time() - at < LANDED_NOT_S:
        _LANDED["used"][tip] = row
        return ""
    return None


def _landed_keep(tip, main_at, proof):
    if "used" not in _LANDED:
        _LANDED["used"], _LANDED["kept"] = {}, {}
    if proof:
        _LANDED["used"][tip] = {"proof": proof, "at": time.time()}
    elif main_at:
        _LANDED["used"][tip] = {"main": main_at, "at": time.time()}


def landed_save():
    """Write what this pass asked of landed_on_main; nothing when it asked nothing (a hand-run's stubbed pass)."""
    used = _LANDED.get("used")
    if used:
        try:
            _write(_landed_file(), json.dumps(used, sort_keys=True))
        except OSError:
            pass   # a kept answer saves time, never the board


def stall_gone(s, states):
    """Why a stall is no card: its `(repo, branch)`'s PR is merged or closed, or the branch's content is
    on main though it has no PR (work landed through another branch); None while it may matter."""
    repo, branch = s.get("repo"), s.get("branch")
    if not (repo and branch) or branch in ("main", "master"):
        return None
    tops = helmlib.repo_tops().get(repo, [])
    tip = (None, None)
    for top in tops:
        tip = _tip(top, branch)
        if tip[0]:
            break
    ended = helmlib.branch_ended(states, repo, branch, *tip)
    if ended:
        return "PR " + ended
    if any(helmlib.pr_state(states.get(str(t)), branch)[1] for t in tops):
        return None   # an open PR, or one the branch moved past: live work's claim
    for top in tops:
        proof = landed_on_main(top, branch)
        if proof:
            return proof
    return None


def _ask_branch_over(path: str, branch: str, states: dict, memo: dict) -> bool:
    """Whether an ask's branch ended: stall_gone's rule and, where no pull request of it is in STATES (they hold the newest
    helmlib.PR_RECENT), a landing proof this host keeps: an older merge with no proof that fits the local copy, and an older
    closed pull request, still read as live. A branch whose local or origin copy moved past its pull request is live,
    whichever of the two stall_gone reads, and so is one of a checkout whose refs did not read."""
    repo = repo_name(path)
    tops = helmlib.repo_tops().get(repo, [])
    found = False
    for top in tops:
        prs, refs = states.get(str(top)), _refs(top)
        if not refs:   # with no tip to compare, a pull request of the name would end a branch that moved on
            return False
        tips = [refs[r] for r in ("refs/heads/" + branch, "refs/remotes/origin/" + branch) if refs.get(r)]
        for state, pr in [helmlib.pr_state(prs, branch, *tip) for tip in tips or [(None, None)]]:
            if pr and not state:
                return False
            found = found or bool(pr)
    return bool(stall_gone({"repo": repo, "branch": branch}, states) or not found and helmlib.stall_branch_landed(
        memo.setdefault("landed", {}), memo.setdefault("reader", []), lambda _: helmlib._landed_mod(),
        path, repo, branch, helmlib.host(), top_cache=memo.setdefault("tops", {}), cheap=True))


def over_asks(st: dict, states: dict, waiting: set, memo: dict) -> None:
    """Mark (`branch_over`) each open ask of a ship's private state ST whose branch ended (_ask_branch_over): no card is
    made of it, and nothing on the ship waits on it (_ask_owed). Only this pass's copy says so: the record stays open and
    unanswered. A branch in WAITING holds a Save, whose question stays. MEMO: one pass's reads."""
    for task in st.get("tasks") or ():
        for a in task.get("asks") or ():
            path, branch = own = task.get("repo"), task.get("branch")
            # another branch's newer relay of the same item: only what a relay wrote, since a report stamps its own repo.
            # One that could not say its branch leaves the question owed, never judged by the task's (helmlib.state); a
            # standing record's one task holds that very branch (asklib.standing_id), and relays before 2026-12-08 named none
            if "to" in a or "ask_head" in a:
                path, branch = a.get("repo") or path, a.get("branch") or (branch if st.get("standing_asks") else None)
            if not (a.get("open") and path and branch):
                continue
            # a Save on the ship's own card is kept under the task's branch, one on the poll's under the relay's
            if any(p and (repo_name(p), b) in waiting for p, b in (own, (path, branch))):
                continue
            if (path, branch) not in memo:
                memo[path, branch] = _ask_branch_over(path, branch, states, memo)
            if memo[path, branch]:
                a["branch_over"] = True


def _ask_owed(a: dict) -> bool:
    return bool(a.get("open") and not a.get("branch_over"))


def stall_cards(states=None):
    """(cards, judged): one card per stall bin/stalls.py finds on both Macs (chain-manager E1) —
    titled `<topic> · S1 gone 40h`, Blocked for a class the tick acts on (A1/A2) or a raise to a
    live skipper, the owner's column for every other raise, with the evidence line and the rule that
    decided. A classifier that fails costs its cards, never the board: judged carries the error.
    Ended landed runs and expired S3 runs arrive in judged["skipped"]; any remaining stall whose work
    landed joins hidden["landed"] beside landed skipped stalls, and stalls older than STALL_DAYS join hidden["old"]."""
    _REFS.clear()   # this pass's refs: a branch moved since the last pass reads its new tip
    try:
        import stalls
        peer = not os.environ.get("PLAN_NO_PEER")
        # the ask poll's tick judged the fleet a minute ago in this same poll: its judgment, not a second one, under
        # the poll (issue [board-pass-load]); a hand-run judges now
        res = (stalls.kept_judged(peer) if os.environ.get("HELM_BOARD_POLL") else None) or \
            stalls.judge(peer=peer, orca_held=helmlib.brake_refusal())
    except Exception as e:
        return [], {"error": "stalls: %s: %s" % (e.__class__.__name__, str(e)[:200])}
    cards, now, days = [], time.time(), stall_days()
    landed_skipped = sum(1 for x in res.get("skipped") or () if isinstance(x, dict) and x.get("class", True) is not None
                         and (x.get("landed") or str(x.get("detail") or x.get("why") or "").startswith("branch landed")))
    hidden = {"landed": landed_skipped, "old": 0, "oldest": None, "aged": 0}
    for x in res.get("skipped") or ():
        # an unlanded S3 the tick skips for its age: no card, but a count of its own (stalls_aged), never lost
        if isinstance(x, dict) and x.get("class") == "S3" and not x.get("landed"):
            hidden["aged"] += 1
    import stucklib
    try:
        stuck = stucklib.cards()
    except Exception as e:   # noqa: BLE001  # cq: broad-except a failed stuck read costs its cards, never the board
        stuck, res = [], dict(res, error="stuck ships: %s: %s" % (e.__class__.__name__, str(e)[:200]))
    stuck_keys = {(e["repo"], e["branch"]) for e in stuck}
    # the main-red cards the board shows (stalls' views leave out guarded repos and cleared cards): a landing waiting on
    # one has no stall card of its own; one whose card is not shown (guarded, cleared, gone) keeps its stall card
    red_shown = {(os.path.basename(str(r.get("repo") or "")).lower(), str(r.get("host") or "").lower(), str(b))
                 for r in res.get("main_red") or () if isinstance(r, dict) for b in r.get("branches") or ()
                 } if not helmlib.guard_unread() else set()
    for s in res["stalls"]:
        if s.get("lander_road") == "main-red" and not s.get("guarded") and (
                os.path.basename(str(s.get("repo") or "")).lower(), str(s.get("host") or "").lower(),
                str(s.get("branch") or "")) in red_shown:
            continue
        if s.get("key_kind") in ("landing", "lander") and (s.get("repo"), s.get("branch")) in stuck_keys \
                and str(s.get("host") or "").lower() == str(helmlib.host()).lower():
            # the stuck card stands for this Mac's stop cards: a run's own stall on the branch, and a peer's stop
            # (the stuck store is this Mac's alone), keep their cards
            continue
        if stall_gone(s, states or {}):
            hidden["landed"] += 1
            continue
        since = s.get("since")
        if isinstance(since, (int, float)) and now - since > days * 86400:
            hidden["old"] += 1
            hidden["oldest"] = since if hidden["oldest"] is None else min(hidden["oldest"], since)
            continue
        cards.append(_card("stall", s["title"], s["column"], repo=s.get("repo"), by=s.get("host"),
                           updated=s.get("since"), evidence=stalls.evidence_line(s), stall=s["class"],
                           action=s["action"], rule=s["rule"], session=s.get("session"), run=s.get("run"),
                           orca_dispatch=s.get("orca_dispatch"), next_action=s.get("next_action"),
                           branch=s.get("branch"), guarded=s.get("guarded"),
                           _cwd=(s.get("dispatch") or {}).get("repo") or (s.get("dispatch") or {}).get("wt")))
    res["hidden"] = hidden
    for e in stuck:
        # The lander store survives the stop census's age window and a missing yard.
        cards.append(_card("stall", "stuck ship" if e["guarded"] else e["branch"] + " · stuck", helmlib.columns()[0],
                           repo=e["repo"], branch=e["branch"], guarded=e["guarded"], by=helmlib.host(),
                           rule=e.get("why") or "past the lander's caps: owner label drop or architect", action="raise", stall="S5"))
    return cards, res


def tag_re():
    """`@<person>` in a TODO line, for each of helmlib.people()."""
    return re.compile(r"@(%s)\b" % "|".join(re.escape(p) for p in helmlib.people()), re.I)


def waiting_answers() -> list:
    """[(event id, receipt, repo, branch, rel)] of each board answer a landed branch could not take, still kept for retry."""
    bstate = read_board_state()
    drained, out = bstate.get("drained") or {}, []
    for eid, rec in (bstate.get("receipts") or {}).items():
        if eid in drained or not isinstance(rec, dict) or not rec.get("answer_wait") or rec.get("id") != eid or rec.get("state") != "retry":
            continue
        repo, _, rest = str(rec.get("key") or "").partition("@")
        branch, _, rel = rest.partition(":")
        out.append((eid, rec, repo, branch, rel))
    return out


def answer_wait_cards():
    """An answer a landed branch cannot take stays visible after its old ask leaves the poll."""
    out = []
    unread = helmlib.guard_unread()
    strips = helmlib.board_strips()
    repo_tops = helmlib.repo_tops()
    for eid, rec, repo, branch, rel in waiting_answers():
        tops = repo_tops.get(repo) or ()
        fenced = bool(unread or helmlib.guarded(repo)
                      or any(helmlib.guarded(str(Path(t).resolve())) for t in tops))
        guarded = bool(strips and fenced)
        out.append(_card("road", "Answer waiting: %s — %s" % (rel, rec.get("why")), helmlib.columns()[0],
                         key="answer-wait-" + eid, repo=repo, branch=branch, updated=rec.get("at"),
                         guarded=guarded or None,
                         fenced=fenced or None))
    return out


def road_cards():
    """skipper-resilience S8: one card in the owner's column per escalation the stall road could not
    deliver or settle (stalls_tick.road_faults: an issue that never opened after its one retry, a
    followed issue or a cleared one left open, a ladder rung that failed twice, a notify seam that holds every
    phone rung) — what GitHub never got is on the board instead. Quiet
    with no escalations.jsonl (every host that is no yard)."""
    try:
        import stalls_tick
        faults = stalls_tick.road_faults()
    except Exception:   # noqa: BLE001 — the road's reader costs its cards, never the board
        return []
    out = []
    for r in faults:
        closed = r.get("state") == "closed"
        left = [n for n in ((r.get("close_failed_issues") or [r.get("issue")]) if closed else stalls_tick.followed(r)) if n]
        if r.get("state") == "held":
            what = "%s (`ask backends` names it)" % (r.get("why") or "?")   # the notify seam does not read (charterer S3)
        elif not closed and r.get("issue") is None:
            # its new issue never opened: that is the fault; the one it follows stays the stall's
            what = "not opened: %s%s" % (r.get("why") or "?", " (#%s still open)" % ", #".join(map(str, left)) if left else "")
        else:
            what = ("#%s left open" % ", #".join(map(str, left))) if left else "not opened: %s" % (r.get("why") or "?")
        out.append(_card("road", "stall road: %s — %s" % (r.get("title") or r.get("class") or "?", what), helmlib.columns()[0],
                         by=r.get("yard"), updated=r.get("t"), rule=r.get("class"), guarded=r.get("guarded")))
    return out


def doc_watch_cards():
    """confidential-doc-watch: one guarded card per confidential page open beyond its Team (bin/doc_watch.py's cache,
    which the ask poll fills); its reader costs its cards, never the board."""
    try:
        import doc_watch
        return doc_watch.cards()
    except Exception:   # cq: broad-except a reader that fails costs its cards, never the board
        return []


def trim_cards():
    """overhead-roi S9: one card in the owner's column for trim's standing advice — plumb's `trim advise --standing
    --json`, each tuned repo's newest night (a confidential scope's never: trim fences each at read, and a registry
    that does not read gives none). The card carries the first repo's owner line, the one the embark memo quotes;
    a night with no line to take is no card. Quiet where plumb is absent or the read fails. HELM_TRIM replaces the
    tool (the tests')."""
    stub = os.environ.get("HELM_TRIM")
    try:
        path = Path(stub) if stub else helmlib.peer("trim")
        if not path:
            return []
        p = subprocess.Popen([sys.executable, str(path), "advise", "--standing", "--json"], stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, text=True, stdin=subprocess.DEVNULL)
        try:
            out, _ = p.communicate(timeout=20)
        except subprocess.TimeoutExpired:
            p.kill()     # and no wait: a read stuck on a hung share may never reap (AGENTS.md's kernel-call trap)
            return []
        items = json.loads(out) if p.returncode == 0 else []
    except (ImportError, OSError, ValueError):
        return []
    items = [d for d in items if isinstance(d, dict) and d.get("lines") and isinstance(d.get("owner"), str)
             and isinstance(d.get("repo"), str)] if isinstance(items, list) else []
    if helmlib.guard_unread():
        items = items[:1]     # the guard list unread: the card below is marked guarded whatever it names
    else:
        items = [d for d in items if not helmlib.guarded(d["repo"])]     # a guarded repo never hides an open one's line
    if not items:
        return []
    d = items[0]
    repo = Path(d["repo"]).name
    others = len({x["repo"] for x in items} - {d["repo"]})     # an item a repo and vertical: count repos, not items
    more = (" (+%d more repo(s): `trim advise --standing`)" % others if others
            else " (+%d more vertical(s): `trim advise --standing`)" % (len(items) - 1) if len(items) > 1 else "")
    return [_card("trim", ("%s: %s" % (repo, d["owner"]))[:400] + more, helmlib.columns()[0], repo=repo,
                  label="advice", guarded=helmlib.guard_unread() or helmlib.guarded(d["repo"]))]


def draft_cards():
    """One count-only card per mail account; confidential identities go through strip_guarded."""
    src = helmlib.peer("comms")
    if src is None:
        print("helm: comms not installed; draft cards skipped", file=sys.stderr)
        return []
    try:
        comms = _load_source("commslib", Path(src).parent.parent / "lib/commslib.py")
        if comms.API != 1:
            raise ValueError("unsupported comms API")
        rows = comms.card_summaries(comms.load_book(include_state=False))
        blind = helmlib.guard_unread()
        return [_card("drafts", "%s / %s: %d draft%s, %d proposal%s waiting" % (
            r["rig"], r["account"], r["waiting"], "" if r["waiting"] == 1 else "s",
            r["waiting_proposals"], "" if r["waiting_proposals"] == 1 else "s"),
            helmlib.columns()[0], key="drafts:%s/%s" % (r["scope"] or "", r["account"]),
            updated=helmlib._iso_ts(r["updated_at"]), guarded=blind or r["scope"] is not None,
            _cwd=r["anchor"])
            for r in rows]
    except (Exception, SystemExit):  # cq: broad-except private input failures carry no exception text onto the board
        print("helm: draft cards unreadable; skipped", file=sys.stderr)
        return []


def todo_cards():
    out = []
    tag = tag_re()
    root = Path(os.environ.get("PLAN_PROJECTS_ROOT") or Path(os.environ.get("HOME") or Path.home()) / "projects")
    for f in glob.glob(str(root / "*" / "TODO.md")):
        repo = Path(f).parent.name
        try:
            lines = Path(f).read_text().splitlines()
        except OSError:
            continue
        for line in lines:
            m = tag.search(line)
            if not m or not re.match(r"^\s*(?:[-*]|\d+\.)\s", line):
                continue
            who = m.group(1).lower()
            # the item's id (`- [porch-bulb] …`, wharf's /todo since 2026-10-31) is the list's handle, not the card's words
            text = re.sub(r"^\s*(?:[-*]|\d+\.)\s+(?:\[[a-z0-9-]{2,}\]\s+)?", "", tag.sub("", line)).strip()
            out.append(_card("human", text[:140], helmlib.column_for(who), repo=repo, by=who,
                             guarded=helmlib.guarded(repo)))
    return out


def pr_cards(states, live=()):
    """(cards, idle): every open PR of every repo this Mac has cloned (board-cleanup S1: no cap — the
    board showed 10 of one repo's 102), from prefetch_prs()'s one read per repo. A ready PR waits on the
    owner; a WIP one (draft, or `WIP:`) is Running while a live session holds its `(repo, branch)`, and
    otherwise only counted: `idle`."""
    out, idle, carded, memo = [], set(), {}, {}   # by address: two clones of one GitHub repo list the same PR
    live = set(live)
    for name, tops in sorted(helmlib.repo_tops().items()):
        if helmlib.guarded(name):
            continue
        for top in tops:
            for p in states.get(str(top)) or []:
                if str(p.get("state") or "").upper() != "OPEN":
                    continue
                wip, pid = p.get("isDraft") or (p.get("title") or "").startswith("WIP:"), p.get("url") or (name, p.get("number"))
                if wip and (name, p.get("headRefName")) not in live:
                    idle.add(pid)
                    continue
                facts = land_facts(p, top, memo)
                if pid in carded:   # the clone whose worktree stands at the PR's head is the one that can land it
                    if facts.get("head") and not carded[pid].get("head"):
                        carded[pid].update(facts, repo=name)
                    continue
                out.append(_card("pr", "#%s %s" % (p["number"], p.get("title")), "Running" if wip else helmlib.columns()[0],
                                 repo=name, url=p.get("url"), branch=p.get("headRefName"), updated=helmlib._iso_ts(p.get("updatedAt")),
                                 **facts))
                carded[pid] = out[-1]
    return out, len(idle - set(carded))


def done_cards(states, root=None, now=None):
    """Done today (board-cleanup S1: the column was always empty): each PR merged today in a repo this
    Mac has cloned, and each `launched` line dated today in a repo's autofinished log whose PR is not
    carded already. A guarded repo's are left out, as held_cards leaves them. `now` is read once, so both sources
    judge the same day when a render crosses midnight (the board's render passes its own clock)."""
    if now is None:
        now = time.time()
    out, seen, still_open, urls = [], set(), set(), set()   # urls: two clones of one GitHub repo list the same PR under two names
    for name, tops in sorted(helmlib.repo_tops().items()):
        if helmlib.guarded(name):
            continue
        for top in tops:
            for p in states.get(str(top)) or []:
                if str(p.get("state") or "").upper() == "OPEN":
                    still_open.add((name, str(p["number"])))
                t = helmlib._iso_ts(p.get("mergedAt")) if str(p.get("state") or "").upper() == "MERGED" else None
                if t and _today(t, now=now):
                    seen.add((name, str(p["number"])))
                    if p.get("url") in urls:
                        continue
                    urls.update({p.get("url")} - {None})
                    out.append(_card("done", "#%s %s" % (p["number"], p.get("title")), "Done today", repo=name,
                                     url=p.get("url"), branch=p.get("headRefName"), updated=t))
    root = Path(root or Path.home() / "projects")
    for f in sorted(list(root.glob("*/.git/claude/autofinished")) + list(root.glob("*/*/.git/claude/autofinished"))):
        name = str(f.parent.parent.parent.relative_to(root))
        short = Path(name).name
        if helmlib.guarded(name):
            continue
        for e in helmlib._common().autofinished(f.parent.parent):
            if e["outcome"] not in ("launched", "landed"):
                continue
            try:
                ts = dt.datetime.fromisoformat(e["ts"]).timestamp()
            except ValueError:
                continue
            pr = re.search(r"#(\d+)\b", e["detail"] or "")
            # a PR readied for the owner's tap (the other Mac's launch) is not done while it is open
            if not _today(ts, now=now) or (pr and ((short, pr.group(1)) in seen or (short, pr.group(1)) in still_open)):
                continue
            if pr:
                seen.add((short, pr.group(1)))
            out.append(_card("done", helmlib._common().autofinished_phrase(e), "Done today", repo=short,
                             branch=e["branch"], updated=ts))
    return out


def _worktree_heads(top, memo=None):
    """{branch: its worktree's HEAD} for every worktree of the checkout `top` on this host, one `git worktree list` a
    top (memo: a dict the caller keeps for one render); {} when git cannot answer."""
    key = str(top)
    if memo is not None and key in memo:
        return memo[key]
    heads = {}
    try:
        r = subprocess.run(["git", "-C", key, "worktree", "list", "--porcelain"], capture_output=True, text=True, timeout=20)
        out = r.stdout if r.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        out = ""
    head, block = None, 0
    for l in out.splitlines():
        if l.startswith("worktree "):
            block += 1          # the first block is the primary checkout, which autofinish-run never lands from
        elif l.startswith("HEAD "):
            head = l[len("HEAD "):].strip()
        elif l.startswith("branch refs/heads/") and head and block > 1:
            heads[l[len("branch refs/heads/"):]] = head
        elif not l.strip():
            head = None
    if memo is not None:
        memo[key] = heads
    return heads


def land_facts(p, top=None, memo=None):
    """What a board land signs, from one PR row (gh's): the `owner/name` slug read from its URL, its number and head
    (helm-board-ux S5). {} when any of them is missing: the card then offers no land. With `top`, the checkout the
    card is drawn from, the head only where a worktree of the PR's branch here (never the primary checkout) stands at
    that very head: the drain lands only from such a worktree, so a PR built on another host is never offered a touch
    it would refuse, and a row older than a push (gh's list is cached for minutes) offers none until it reads the
    pushed head. The slug and number stay either way: Hold needs no worktree."""
    m = re.match(r"https://github\.com/([\w.-]+/[\w.-]+)/pull/(\d+)\b", str((p or {}).get("url") or ""))
    head = str((p or {}).get("headRefOid") or "")
    if not m or not re.fullmatch(r"[0-9a-f]{40}", head) or (p or {}).get("isDraft"):
        return {}
    facts = {"slug": m.group(1), "pr": int(m.group(2))}   # Hold's, the safe direction: from either road, no worktree
    # a `WIP:` title is a PR no `pr ready` curated (open_pr's 422 fallback opens it ready and held): no Land
    if str((p or {}).get("title") or "").startswith("WIP:"):
        return facts
    if top is None or _worktree_heads(top, memo).get(str((p or {}).get("headRefName") or "")) == head:
        facts["head"] = head                                  # Land's: the board's landable() needs it
    return facts


HELD_RE = re.compile(r"^held held \((?P<why>.*?)\): ?(?P<rest>.*)$")
HELD_DAYS = 14   # a held PR older than this left the board's reach: the PR list still shows it


def held_cards(root=None, prs=None):
    """skipper-modes S3b: one card per branch whose last autofinish run held its landing at a ready PR —
    autofinish-run's `stopped <branch> held held (<why>): …` line in <repo>/.git/claude/autofinished,
    under ~/projects (one level of nesting, as a folder of repos) — naming the class, with the PR's link
    when the line names it. A branch merged by the owner's tap is gone locally after the next session
    start (sync.py prunes it), and its card with it; a later run on the branch replaces the line."""
    root = Path(root or Path.home() / "projects")
    out, now, memo = [], time.time(), {}
    for f in sorted(list(root.glob("*/.git/claude/autofinished")) + list(root.glob("*/*/.git/claude/autofinished"))):
        top = f.parent.parent.parent
        name = str(top.relative_to(root))
        if helmlib.guarded(name):
            continue
        last = {}
        for e in helmlib._common().autofinished(f.parent.parent):
            last[e["branch"]] = e
        for branch, e in sorted(last.items()):
            m = HELD_RE.match(e["detail"]) if e["outcome"] == "stopped" else None
            if not m:
                continue
            try:
                ts = dt.datetime.fromisoformat(e["ts"]).timestamp()
            except ValueError:
                continue
            if now - ts > HELD_DAYS * 86400:
                continue
            if subprocess.run(["git", "-C", str(top), "rev-parse", "-q", "--verify", "refs/heads/" + branch],
                              capture_output=True).returncode:
                continue
            pr = re.search(r"#(\d+)\b", m.group("rest"))
            slug = _github_slug(name)
            url = ("https://github.com/%s/pull/%s" % (slug, pr.group(1))) if pr and slug else None
            # the PR as GitHub has it (the board's one read), for a land: its head is what the owner signs
            row = next((q for q in (prs or {}).get(str(top)) or [] if q.get("url") == url
                        and str(q.get("state") or "").upper() == "OPEN" and q.get("headRefName") == branch), None) if url else None
            out.append(_card("held", "held at a ready PR — %s" % branch, helmlib.columns()[0], repo=name, held=m.group("why"),
                             updated=ts, url=url, branch=branch, **land_facts(row, top, memo)))
    return out


def week_line():
    """The week's plan usage as the tier check shows it: tier_check.weekly() takes the parsed
    .claude.json of this login ($CLAUDE_CONFIG_DIR's, else ~/.claude.json — CLAUDE_JSON, as its own
    report() passes it) and returns (percent, sampled_ms, resets_at or None). None when unread."""
    try:
        tc = helmlib.peer("tier_check.py")   # plumb's (G26): absent → no week line
        if not tc:
            return None
        if str(tc.parent) not in sys.path:
            sys.path.insert(0, str(tc.parent))
        import tier_check
        w = tier_check.weekly(tier_check.load(tier_check.CLAUDE_JSON))
        if not w:
            return None
        pct, sampled, resets = w
        s = "week %s%% used" % pct
        if resets:
            s += " (pace %s%%)" % tier_check.week_pace(resets)
        return s + ", sampled %s" % tier_check.age(sampled)
    except Exception:
        return None


def _doc_git(d):
    """(toplevel, path relative to it) of the doc D's checkout, or (None, None) where git cannot say."""
    try:
        p = Path(d).resolve()
        # by its folder, never `-C`: a command line is read by every login, and a doc's folder may be named for its topic
        r = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=str(p.parent), capture_output=True, text=True)
        if r.returncode != 0 or not r.stdout.strip():
            return None, None
        top = Path(r.stdout.strip()).resolve()
        return top, p.relative_to(top).as_posix()
    except (OSError, ValueError):
        return None, None


def doc_decision_counts(docs):
    """(answered, all) D-items over a ship's docs, read with keel's parse (the hill's uphill, R2.13), or None
    when keel is absent or none of the docs reads here (a ship from another host, a doc moved)."""
    if not docs:
        return None
    k = _keel()
    if k is None:
        return None
    done = total = read = 0
    for d in docs:
        try:
            text = Path(d).read_text()
            lines, items, _ = k.parse(text)
        except Exception:  # cq: broad-silent keel's parser is a peer: a doc that will not read counts nothing
            continue
        read += 1
        if getattr(k, "record_banner", lambda _: False)(text):   # a Record's open items ask nobody, so none stands on the hill
            items = [i for i in items if k.answered(i, lines)]
            done, total = done + len(items), total + len(items)
            continue
        total += len(items)
        # a filled box counts, but not an intake-reopened no-pick (S5); an empty box counts where keel's answered()
        # reads a reply closing it, as the poll's doc_item_open does (board-reply-answered, which reverses the
        # landing review's 2026-11-08 "never keel's answered()": the Decide feed now drops such items)
        marked = getattr(k, "nopick_marked", lambda *_: False)
        replied = getattr(k, "answered", lambda *_: False)
        reopened = getattr(k, "reopened", lambda *_: False)
        # where the doc's checkout reads, the poll's own rule decides (helmlib.doc_item_open: a no-pick git holds
        # with no reopen written is open, a reopen git released is done), so the hill and the Decide feed agree;
        # the text rule only where git cannot say. git is asked only for a doc whose text shows a reopen or a
        # no-pick (the re-landing's review, rounds 2 and 3: a rev-parse per doc cost ~30 ms each render)
        pick = getattr(k, "item_pick", None)
        git_at = None
        hcache = {}
        for i in items:
            empty = not (i.get("answer") or "").strip()
            if empty and not replied(i, lines):
                continue
            text_reopen = marked(i, lines) and reopened(i, lines)
            # a reply-closed empty box asks git too: a no-pick hold git still keeps leaves it open on the feed
            if not (empty or text_reopen or (pick and pick(i) == "none")):
                done += 1
                continue
            if git_at is None:
                git_at = _doc_git(d)
            top, rel = git_at
            if top is None:
                done += 0 if text_reopen else 1
            else:
                done += 0 if helmlib.doc_item_open(k, top, rel, text, i, _cache=hcache) else 1
    return (done, total) if read else None


def plan_view(st, at=None, public=True):
    """public()'s copy of a ship with its ladder (S2): the hill's decisions read from the private copy's docs.
    public=False: the same copy before public(), no ladder — a scope document's ship cards (_ship_private)."""
    import asklib
    import leaselib
    # Judge before public() removes the relay's address and doc. The flag alone may leave;
    # no live-state mutation is needed for a typed skipper's ships to outlive its session.
    st = json.loads(json.dumps(st))
    try:
        standing = leaselib.read(st["id"]) is None
    except leaselib.Unreadable:
        standing = False   # an unread lease cannot hand its skipper's asks to the standing road
    for task in st["tasks"]:
        old_open = ["open ask %s" % a["ref"] for a in task["asks"] if a.get("open")]
        for a in task["asks"]:
            a.pop("fallback", None)
            if a.get("open"):
                if asklib.ask_answered(task, a) or asklib.ask_on_record(task, a):   # the row stays: public()'s copy pairs by place
                    a["open"] = False
                elif standing:
                    a["fallback"] = asklib.ask_fallback(st, a)
                if a.get("open") and not task.get("guarded") and not a.get("hash") and a.get("doc") and "#" in str(a.get("ref") or ""):
                    try:
                        k = _keel()
                        item = a["ref"].rpartition("#")[2]
                        if k and Path(a["doc"]).is_file():
                            _, its = helmlib.doc_decisions(k, Path(a["doc"]).read_text(encoding="utf-8", errors="replace"), {item})
                            if item in its and its[item].get("hash"):
                                a["hash"] = its[item]["hash"]
                    except Exception:  # cq: broad-silent keel's decision read is a peer: no hash leaves the card as it was
                        pass
        # state() appends one blocker per open ask. Remove those occurrences from the end,
        # preserving dependency and waiting_for blockers (even one with the same wording).
        blockers = list(reversed(task["blockers"]))
        for b in old_open:
            if b in blockers:
                blockers.remove(b)
        task["blockers"] = list(reversed(blockers)) + ["open ask %s" % a["ref"] for a in task["asks"] if _ask_owed(a)]
    st.setdefault("totals", {})["open_asks"] = sum(_ask_owed(a) for task in st["tasks"] for a in task["asks"])
    if not public:
        return st
    pub = helmlib.public(st)
    try:
        pub["ladder"] = helmlib.ladder(pub, at, doc_decision_counts(st.get("docs")))
    except Exception as e:   # noqa: BLE001 — a hand-edited due or cost that will not read: the ship without its ladder
        print("helm: %s's ladder skipped (%s: %s)" % (st.get("id"), type(e).__name__, str(e)[:120]), file=sys.stderr)
        pub["ladder"] = None
    return pub


def timeline(states, at=None):
    """A row per ship for the ship ladder (B7; S2 adds the ladder's data): each task a bar from its start to its
    end — a built step's first DONE (`built_at`), an open one's projected end along the dependency order
    (helmlib.task_ends; `projected` says how when it is not the skipper's own ETA) — and the ship's `ladder`."""
    at = time.time() if at is None else at
    rows = []
    for st in states:
        try:   # a value plan_view's ladder tolerated (a hand-edited plan.json) never takes the board down
            ends = helmlib.task_ends(st, at)[0]
        except Exception as e:   # noqa: BLE001
            print("helm: %s timeline ends skipped (%s: %s)" % (st.get("id"), type(e).__name__, str(e)[:120]), file=sys.stderr)
            ends = {}
        bars = []
        for t in st["tasks"]:
            start = t.get("started") or st.get("created")
            end, how = ends.get(t["id"]) or (t.get("eta") or t.get("updated") or at, None)
            if t["status"] in helmlib.BUILT:
                end, how = t.get("built_at") or t.get("updated") or end, "built"
            bars.append({"id": t["id"], "title": t["title"], "start": start, "end": end, "status": t["status"],
                         "projected": how if how in ("projected", "pushed", "overrun") else None,
                         "kind": t.get("kind"), "deps": t["deps"], "cost": t.get("cost"), "est": t.get("est_to_go"),
                         "parked_at": t.get("parked_at"), "overrun": t.get("overrun"),
                         "flags": [a["ref"].split("#")[-1] for a in t["asks"] if _ask_owed(a)], "blockers": t["blockers"],
                         # S12: a ship's page and Fleet's run cards say who has the step, its last report, when it began and changed
                         "by": t.get("by"), "progress": t.get("progress"), "updated": t.get("updated"), "started": t.get("started")})
        rows.append({"plan": st.get("topic") or st["id"], "id": st["id"], "bars": bars, "milestones": st["milestones"],
                     "totals": st["totals"], "ladder": st.get("ladder") if "ladder" in st else helmlib.ladder(st, at),
                     "repo": ship_repo(st), "mode": ship_mode(st), "skipper": skipper_on_watch(st, at),
                     # S6: who charters it — the names overview_state read from the private state, the count from the public copy
                     "charterers": len(st.get("charterers") or []), "charter_names": st.get("charter_names") or []})
    return rows


# doc-ships (2026-11-24): "a ship is a Course doc's whole plan" (the owner, queue-issues 2026-11-14). Builds dispatch
# from a doc's Action plan (`dispatch … --next`) and write no plan.json, so the ladder read only `wharf apply` and
# `helm send` ships and said "0 ships" while a fleet of docs was building. Each doc on a repo's checkout whose Keel
# Status is one of these and whose plan has a step not done is a ship here, read-only: no state is written, and a
# doc a plan.json ship already names stays that ship's.
DOC_SHIP_WORDS = ("building", "blocked")
DOC_SHIP_GLOBS = ("docs/*.md", "docs/*/*.md")
# keel's step words to helm's task statuses (helmlib.DONE ends a bar; superseded steps never ride the ladder)
DOC_STEP_STATUS = {"done": "done", "wip": "running", "blocked": "blocked", "not started": "planned"}
_DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")


def _day_epoch(text):
    m = _DATE_RE.search(str(text or ""))
    if not m:
        return None
    try:
        return dt.datetime.strptime(m.group(1), "%Y-%m-%d").timestamp()
    except ValueError:
        return None


def doc_ship_state(k, name, top, rel, text, at):
    """A plan-shaped dict (helmlib.state's keys timeline() and ladder() read) for one Course doc, or None when the doc
    is no ship: no Action plan, a Status word outside DOC_SHIP_WORDS, or every step done or superseded."""
    p = k.keel_parse(text.splitlines())
    word = (p.get("status") or {}).get("word")
    steps = [s for s in p.get("steps") or () if s.get("status") != "superseded"]
    if word not in DOC_SHIP_WORDS or not any(s.get("status") != "done" for s in steps):
        return None
    status = p["status"]
    created = _day_epoch(status.get("handed_over")) or _day_epoch(status.get("first_answer"))
    if created is None:
        try:
            created = (Path(top) / rel).stat().st_mtime
        except OSError:
            created = at
    ids = {s["id"] for s in steps}
    tasks, ends = [], {}
    for s in steps:
        st = DOC_STEP_STATUS.get(s.get("status"), "planned")
        deps = [d for d in s.get("after") or () if d in ids]
        start = built = None
        if st == "done":   # a dated step spans its stamp's day; an undated one sits where its dependencies ended, never at now
            stamp = _day_epoch(s.get("status_text"))
            if stamp is not None:
                start, built = stamp, max(stamp, min(stamp + 86400, at))
            else:
                start = built = max([ends[d] for d in deps if d in ends] or [created])
            ends[s["id"]] = built
        tasks.append({"id": s["id"], "title": re.sub(r"[*`]", "", s.get("what") or "").strip() or s["id"], "status": st, "kind": "session",
                      "repo": str(top), "deps": deps,
                      "started": start, "built_at": built, "updated": built,
                      "eta": None, "cost": None, "est_to_go": None, "parked_at": None, "overrun": None,
                      "asks": [], "blockers": [], "by": None, "progress": None})
    title = re.sub(r"\s+[—–(].*$", "", k.title_of(text, rel)).strip() or rel
    return {"id": "doc:%s:%s" % (name, rel), "topic": title, "created": created, "tasks": tasks,
            "milestones": [], "totals": {}, "docs": [str(Path(top) / rel)]}


def _covered_keys(covered):
    """(repo name, path in it) for each doc a plan.json ship names: `helm compile` records the path it was run on, a
    worktree's copy as often as the checkout's, and another host's where the ship came from there. A path git reads
    here folds onto its checkout's name (repo_name); one it cannot read is judged by its spelling: `<name>/<rel>`, or
    `<name>/.claude/worktrees/<w>/<rel>`, matched against each doc's suffix (_doc_covered)."""
    keys, spelt = set(), []
    for c in covered:
        top, rel = _doc_git(c)
        if top is not None:
            keys.add((repo_name(top), rel))
        else:
            spelt.append(Path(str(c)).as_posix())
    return keys, spelt


def _doc_covered(name, rel, keys, spelt):
    if (name, rel) in keys:
        return True
    plain = "/%s/%s" % (name, rel)
    tree = re.compile(r"/%s/\.claude/worktrees/[^/]+/%s$" % (re.escape(name), re.escape(rel)))
    return any(c.endswith(plain) or tree.search(c) for c in spelt)


def _checkout_branch(top):
    """The branch a checkout's working tree holds, the ref its docs were read at (keel's urls() takes one); main
    where git cannot say."""
    try:
        r = subprocess.run(["git", "-C", str(top), "symbolic-ref", "--short", "HEAD"], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return "main"
    return r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else "main"


def _doc_head_sails(k, f):
    """Whether doc F's Keel Status line, which keel reads in a doc's first KEEL_HEAD lines only, says one of
    DOC_SHIP_WORDS: a read of those lines alone, kept in this process, so the fence and the whole parse run on the few
    docs that may sail (the fence's walk of every folder above every doc took seconds a render)."""
    head_n, status_re = getattr(k, "KEEL_HEAD", 15), getattr(k, "KEEL_STATUS_RE", None)
    with open(f, encoding="utf-8", errors="replace") as fh:
        lines = [fh.readline().rstrip("\r\n") for _ in range(head_n)]
    fence = k.fenced(lines) if hasattr(k, "fenced") else [False] * len(lines)
    for line, inside in zip(lines, fence):   # keel_parse's first unfenced Status line: a fenced example is prose
        m = None if inside else status_re.match(line) if status_re else re.match(r"^Status:\s*(?P<word>\w+)", line)
        if m:
            return m.group("word") in DOC_SHIP_WORDS
    return False


def _doc_fence():
    """backlog's Fence, one registry read for the render: it judges each doc and every folder above it, its real path
    included, so a confidential folder inside an open repo, or a link into one, stays home (helm's backlog does the
    same: test_backlog's confidential document locations)."""
    import backlog
    fence = backlog.Fence(helmlib._common())
    judge, memo = fence.matches, {}

    def matches(location, name, sc):   # the docs share their folders: each (folder, scope) is judged once a render
        key = (str(location), name)
        if key not in memo:
            memo[key] = judge(location, name, sc)
        return memo[key]
    fence.matches = matches
    return fence


def doc_ships(covered=(), at=None, fence=None):
    """The timeline's rows for the Course docs sailing on this Mac's checkouts (doc-ships), K6 first: nothing when
    guarded() or the registry cannot be trusted, never a guarded repo or a doc the fence hides. COVERED: doc paths a
    plan.json ship names (a `wharf apply` or `helm send` ship names none, so it covers no doc)."""
    at = time.time() if at is None else at
    k = _keel()
    if k is None or not hasattr(k, "keel_parse") or helmlib.guard_unread():
        return []
    fence = _doc_fence() if fence is None else fence
    if fence.torn or fence.blind:
        return []
    keys, spelt = _covered_keys(covered)
    rows, seen = [], set()
    for name, tops in sorted(helmlib.repo_tops().items()):
        for top in tops:
            if helmlib.guarded(str(top)) or helmlib.guarded(name):
                continue
            slug, branch = _github_slug(name), None
            for pat in DOC_SHIP_GLOBS:
                for f in sorted(Path(top).glob(pat)):
                    rel = f.relative_to(top).as_posix()
                    if (name, rel) in seen or _doc_covered(name, rel, keys, spelt):
                        continue
                    seen.add((name, rel))
                    try:
                        if not _doc_head_sails(k, f):
                            continue
                    except OSError:   # a link to nowhere, a loop, a doc unreadable here: that doc alone
                        continue
                    if fence.source_hidden(f):   # a symlink loop reads as hidden: that path alone is skipped
                        if fence.torn:
                            return []
                        continue
                    try:
                        st = doc_ship_state(k, name, top, rel, f.read_text(encoding="utf-8", errors="replace"), at)
                        if st is None:
                            continue
                        row = timeline([st], at)[0]
                    except Exception as e:   # cq: broad-except a doc that will not parse costs itself
                        print("helm: doc ship %s:%s skipped (%s)" % (name, rel, type(e).__name__), file=sys.stderr)
                        continue
                    if slug and branch is None:
                        branch = _checkout_branch(top)
                    gh = None
                    if slug:
                        k_urls = getattr(k, "urls", None)
                        gh = k_urls(slug, branch, rel)[0] if k_urls else "https://github.com/%s/blob/%s/%s" % (slug, branch, rel)
                    row.update(mode=None, skipper=False, repo=name, doc=rel, github=gh,
                               course=_page(name, branch or _checkout_branch(top), rel).get("url"),
                               course_from=ask_page_from(name, branch or _checkout_branch(top), rel))
                    rows.append(_doc_row_scrub(fence, row))
    names = {}
    for r in rows:
        names[r.get("plan")] = names.get(r.get("plan"), 0) + 1
    for r in rows:   # two docs titled alike ("Engine room — …") stay two ships a reader can tell apart
        if names.get(r.get("plan"), 0) > 1:
            r["plan"] = "%s · %s" % (r.get("plan"), Path(r.get("doc") or "").stem)
    taken = {"id": set(), "plan": set()}
    for r in rows:   # two paths the scrub made one (`<scope>-plan` twice) keep apart: an ordinal, in glob order
        for key in ("id", "plan"):
            v, n = r.get(key), 1
            while r.get(key) in taken[key]:
                n += 1
                r[key] = "%s #%d" % (v, n)
            taken[key].add(r.get(key))
    return rows


DOC_ROW_TEXT = ("plan", "id", "doc", "github", "course", "course_from", "repo")   # a doc ship's free text; the rest is the board's vocabulary
DOC_BAR_TEXT = ("title", "progress")


def _doc_row_scrub(fence, row):
    """ROW with its free text through the fence's scope-word scrub, as backlog's public() scrubs these same Course-doc
    steps on the page it shares: a confidential scope's name in an open doc's title, steps or path never reaches the
    board. A status, kind or step id is vocabulary the views read, kept as it is (backlog's VOCAB_KEYS), and a link
    the scrub changed would be a broken one, so it goes."""
    def scrub(v):
        return fence.scrub(v) if isinstance(v, str) else v
    out = dict(row, **{k: scrub(row[k]) for k in DOC_ROW_TEXT if k in row})
    out["bars"] = [dict(b, **{k: scrub(b[k]) for k in DOC_BAR_TEXT if k in b}) if isinstance(b, dict) else b
                   for b in row.get("bars") or []]
    for k in ("github", "course"):
        if out.get(k) != row.get(k):
            out[k] = None
    return out


def _doc_ships_safe(documents, at):
    try:   # a doc ship that will not read costs the doc ships, never the board
        return doc_ships(documents, at)
    except Exception as e:   # cq: broad-except doc ships never cost the board
        print("helm board: doc ships did not read (%s)" % type(e).__name__, file=sys.stderr)
        return []


def ship_repo(st):
    """The repo a ship's row names (S12): the one most of its steps run in, read from the public copy, where a
    guarded step's repo is `guarded` already (public()); never the plan's own `repo` key, which public() keeps
    as it is. None for a ship with no step that names one."""
    n = {}
    for t in st.get("tasks") or ():
        r = "guarded" if t.get("guarded") else repo_name(t.get("repo"))
        if r:
            n[r] = n.get(r, 0) + 1
    return max(sorted(n), key=lambda r: n[r]) if n else None


def skipper_on_watch(st, at):
    """True while a skipper holds the ship's lease (S12's ship page): a holder that is not the yard, its lease not
    lapsed. The plan's `manager` is the session that made the ship, never cleared, so it says nothing of a live
    skipper. Only the bool leaves: the holder names a scope. No lease, or one that will not read: False."""
    try:
        import leaselib
        rec = leaselib.read(st.get("id"))
    except Exception:   # noqa: BLE001 — leaselib.Unreadable, a plan id it refuses: no skipper the page can vouch for
        return False
    # leaselib.lapsed credits the studio brake back, as the lease itself does (round 2)
    return bool(rec) and rec.get("holder") != leaselib.YARD and not leaselib.lapsed(st.get("id"), at, rec)


def ship_mode(st):
    """The skipper mode a ship's page shows (S12): the plan's own, or its scope's, as the skipper reads it
    (helmlib.task_mode), without where it was read (a scope's name may be a confidential repo's)."""
    try:   # the repo the skipper reads the scope by: its lease's anchor (skipperlib.ask_mode), else the plan's own
        import skipperlib
        return helmlib.task_mode(st.get("id"), None, skipperlib.anchor_of(st.get("id")))[0]
    except Exception:   # noqa: BLE001 — a plan that will not read: the page says nothing of a mode (a torn registry reads ask, as for the skipper)
        return None


# the file each ops verb's answer needs on this host: without it no desk runs here (no subprocess then, on every poll)
OPS_FILES = {"status": "ops.jsonl", "intake": "intake-state.json"}
OPS_OFF = "off"   # ops_json's answer for a host with no desk: no file, or no lighthouse


def ops_json(verb):
    """lighthouse's `ops <verb> --json` as a dict (status exits 3 with `row` null when no sample reads, still an
    answer); OPS_OFF where lighthouse is absent or this host has no desk's file for the verb; None when the read
    failed (a crash, a timeout, JSON that will not parse) — the Engine room says unread then, never zero.
    HELM_OPS replaces the tool (the tests')."""
    stub = os.environ.get("HELM_OPS")
    try:
        path = Path(stub) if stub else helmlib.peer("ops")
        if not path or not (stub or (helmlib._common().LOG_DIR / OPS_FILES[verb]).exists()):
            return OPS_OFF
        cp = subprocess.run([sys.executable, str(path), verb, "--json"], capture_output=True, text=True,
                            timeout=10, stdin=subprocess.DEVNULL)
        d = json.loads(cp.stdout) if cp.returncode in (0, 3) else None
    except ImportError:
        return OPS_OFF
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None
    return d if isinstance(d, dict) else None


_READ = object()   # ops_row's and intake_cards' default: read the verb now


def ops_row(doc=_READ):
    """The desk's ops row (lighthouse-ops S2): lighthouse's `ops status --json`, which owns the row's format —
    its one line, its staleness and its sig (the row without its clocks and gauges, for board_sig). None when
    lighthouse is absent, no sample was taken on this host, or the read fails. `doc` is that verb's answer
    when the caller read it already (overview_state reads each verb once)."""
    d = ops_json("status") if doc is _READ else doc
    if not isinstance(d, dict) or not isinstance(d.get("line"), str):
        return None
    return {"line": d["line"], "sig": d.get("sig"), "stale": bool(d.get("stale"))}


def intake_cards(doc=_READ):
    """One card per open issue the desk's intake holds (lighthouse-ops S4): lighthouse's `ops intake --json`,
    which judges each against the registry as it reads now (a torn one gives none, a fenced scope's are
    dropped). The card carries no title of the issue — a contact is a stranger's text — only its kind and
    number, and links to GitHub; `label` is the kind, the lane the page groups it by. Its `updated` (the
    issue's creation) is a clock board_sig never reads. [] when lighthouse is absent, this host has no intake,
    or the read fails. `doc` is that verb's answer when the caller read it already."""
    d = ops_json("intake") if doc is _READ else doc
    if not isinstance(d, dict):
        return []
    try:
        # on a confidential scope's own yard ops keeps its issues; the shared page guards them, as skipperlib does
        conf = set(helmlib._common().confidential_scopes())
        conf_unread = False
    except Exception:  # noqa: BLE001 — scopes that do not read guard every card
        conf, conf_unread = set(), True
    out = []
    for c in (d.get("open") if isinstance(d, dict) and isinstance(d.get("open"), list) else []):
        if not isinstance(c, dict) or not c.get("repo") or c.get("number") is None:
            continue
        kind = str(c.get("kind") or "other")
        out.append(_card("intake", "%s #%s" % (kind, c["number"]), "Intake", repo=c["repo"], label=kind,
                         ref="%s#%s" % (c.get("slug") or c["repo"], c["number"]), url=c.get("url"),
                         by=c.get("author"), updated=c.get("created"),
                         guarded=conf_unread or c.get("scope") in conf or helmlib.guarded(c["repo"])))
    return out


# helm-board-ux S2: the Decide feed's order and the Later shelf, carried in the board's JSON as keys into
# the owner's column (a card is written once, in its column; `queue` and `later` name it by `key`).
QUEUE_GROUPS = {"pr": "land", "held": "land", "stall": "unstick", "waiting": "unstick", "permission": "unstick",
                "road": "unstick", "lookout": "unstick", "run": "unstick", "memo": "memo", "trim": "memo",
                "main-red": "unstick", "drafts": "other"}
GUARDED_DROP = ("title", "recommended", "blockers", "by", "owner", "doc", "ref", "url", "evidence", "rule", "session", "run",
                "next_action", "orca_dispatch", "host", "course", "course_from", "github", "branch", "frame", "rel", "item",
                # what is pending says nothing of what: its Reversible and Redesign? flags go too (round 2's review)
                "reversible", "label", "fenced",
                # its ship's topic is the scope's words; `plan_id` stays, the lanes group by it (cr-s2-redo S6)
                "plan") + ASK_FIELDS


def card_key(c):
    """A card's reconcile key: an ask's repo@branch:rel#D3, else its kind and what names it; never its
    title's ages (AGE_RE), which move on every poll."""
    if c.get("key"):
        return c["key"]
    if c.get("plan_id"):   # a ship's card: its plan and task (a guarded task's id is public()'s salted token)
        ref = str(c.get("ref") or "")
        # an ask: its item; a guarded one's ref is public()'s "guarded", so its opening time tells its asks apart
        # (finish review: every ask of one guarded task shared a key, so a done on one hid the next)
        item = "#" + ref.rpartition("#")[2] if "#" in ref else "@%s" % c.get("updated") if c.get("updated") is not None else ""
        return "%s:%s/%s%s" % (c.get("kind"), c["plan_id"], c.get("task") or AGE_RE.sub("", str(c.get("title") or "")).strip(),
                               item if c.get("kind") == "ask" else "")
    what = c.get("url") or c.get("doc") or c.get("ref") or c.get("session") or c.get("run") or AGE_RE.sub("", str(c.get("title") or "")).strip()
    return "%s:%s%s" % (c.get("kind"), "%s/" % c["repo"] if c.get("repo") and not c.get("url") and not c.get("doc") else "", what)


def key_cards(cards):
    """Give each card its key, unique in `cards`: where two share one (a lookout card per answered item of
    one doc), each of those takes its title, ages left out, after a `|`; a tie left after that is numbered
    `~2`, `~3` in the order the board lists them. Every card is told apart, so no draft or snooze is shared."""
    base = [card_key(c) for c in cards]
    n = {}
    for k in base:
        n[k] = n.get(k, 0) + 1
    seen = {}
    for c, k in zip(cards, base):
        k = k if n[k] == 1 else "%s|%s" % (k, AGE_RE.sub("", str(c.get("title") or "")).strip())
        seen[k] = seen.get(k, 0) + 1
        c["key"] = k if seen[k] == 1 else "%s~%d" % (k, seen[k])


def guard_salt():
    """This host's salt for a guarded card's key and hash digests, kept beside board-state.json and never
    published: a reader of the board cannot check a guessed repo, branch and doc against a digest (as public()'s
    plan salt). Made once: written whole to a file of this process's own, then linked into place, which only
    the first render wins; a file that reads short (a torn write from before) is replaced the same way."""
    p = cache_root() / "guard-salt"
    for _ in range(3):
        try:
            s = p.read_text().strip()
            if len(s) >= 16:
                return s
            short = True
        except OSError:
            short = False
        s = os.urandom(16).hex()
        tmp = p.with_name("guard-salt.%d.tmp" % os.getpid())
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)   # never the umask's 0644
            with os.fdopen(fd, "w") as fh:
                fh.write(s)
            if short:
                os.replace(str(tmp), str(p))   # a torn salt never served a key: replacing it loses nothing
            else:
                try:
                    os.link(str(tmp), str(p))  # create-if-absent with its content: the first render's salt is everyone's
                except FileExistsError:
                    raise
                except OSError:                # no hard links here: an exclusive create, written in place
                    fd = os.open(str(p), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                    with os.fdopen(fd, "w") as fh:
                        fh.write(s)
            return s
        except FileExistsError:
            continue                           # another render won: read its salt
        except OSError:
            return s                           # no cache dir to keep it in: this render's own
        finally:
            try:
                tmp.unlink()
            except OSError:
                pass
    return s


def strip_guarded(cards):
    """K6: another person reads the board; a guarded card keeps its column and nothing else — S2's section,
    Summary, worktree and frame included, its repo read as "guarded" (as public() names a ship's), and its key
    and hash only as salted digests, enough to reconcile by (the hash taken before the strip, so a snooze still
    sees the item change). Every card a producer marks `guarded` (a run, a wait, a stall, a lookout, a ship's), as on
    main: the owner's own board shows a guarded repo's Course-doc cards whole by leaving them unmarked (poll_cards'
    and memo_cards' `guarded` is helmlib.board_guarded), never by skipping this (round 3's review)."""
    salt = None
    for c in cards:
        if c.get("guarded"):
            salt = salt or guard_salt()
            key, h = guarded_digests(c, salt)
            for k in GUARDED_DROP:
                c.pop(k, None)
            c["title"] = "guarded — open it"
            if c.get("repo"):
                c["repo"] = "guarded"
            c["hash"] = h
            if key:
                c["key"] = key
    return cards


def guarded_digests(c, salt):
    """(key, hash) the shared page shows for guarded card C, taken before the strip: its key salted (None when the
    card has none: key_cards keys the owner's column only) and its hash salted with its key. strip_guarded and a
    scope's document (scope_doc's `shared_key`, docs/scope-console-2026-11-14.md S1) both make them here, so the
    tab's card and the shared page's placeholder name one card by one rule."""
    ch = card_hash(c)
    # the digest's input keeps main's `c` form, so a placeholder row written before S6 still names its card
    pre = ("c" + ch[1:] if _CARD_DIGEST_RE.match(ch) else ch) + "\0" + str(c.get("key") or "")   # two asks of one guarded task differ by key alone
    h = "g" + hashlib.sha256((salt + "\0" + pre).encode()).hexdigest()[:15]
    key = "guarded:" + hashlib.sha256((salt + "\0" + c["key"]).encode()).hexdigest()[:12] if c.get("key") else None
    return key, h


_CARD_DIGEST_RE = re.compile(r"k[0-9a-f]{15}\Z")


def hash_holds(row_hash, ch):
    """Whether a Later row's hash is card hash CH: equal, or the row is main's form of the same card digest — before
    S6 a digest began `c`, which an item hash (16 hex) could not be told from, so S6 moved it to `k`; a row written
    before that still holds its unchanged card (S6's landing review)."""
    return row_hash == ch or (isinstance(row_hash, str) and bool(_CARD_DIGEST_RE.match(ch or "")) and row_hash == "c" + ch[1:])


def card_hash(c):
    """What a snooze "until it changes" and a done compare: an ask's item hash (S2), else a digest of what
    the card shows — its deploy-check fields and title without ages, its status, class, rule and evidence —
    so a stall that escalates or a PR whose checks turn comes back. S4's drainer writes the row with the
    hash the page showed, which is this."""
    if c.get("hash"):
        return c["hash"]
    # what moves on a card while it is held: a stall's class (`stall`), a memo's open count and keel line, a
    # review's state, a held PR's reason (finish review: `class` was read, which no card carries)
    keep = {k: c.get(k) for k in CARD_HASH_KEYS + ("status", "stall", "rule", "evidence", "label", "open", "keel", "review", "held")}
    keep.update(c.get("_hash_ids") or {})   # an unshipped skipper card hashes as it did in its lane (unship_standing)
    keep["title"] = AGE_RE.sub("", str(c.get("title") or ""))
    keep["evidence"] = AGE_RE.sub("", json.dumps(keep.get("evidence"), ensure_ascii=False, sort_keys=True, default=str))
    return "k" + hashlib.sha256(json.dumps(keep, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()[:15]


def board_state_file():
    return cache_root() / "board-state.json"


def read_later(now=None):
    """The owner's attention apart from the work's state (features: three states kept apart): the rows of
    this host's board-state.json, which S4's drainer writes from the page's snooze and done events —
    {"later": [{"key", "hash", "kind": "snooze" | "done", "until": "<iso>" | null, "at"}]}. A snooze's
    `until` null is "until it changes". A row that will not read is skipped; no file is no rows."""
    rows = read_board_state(board_state_file().parent)["later"]   # its copy beside the log when the cache is purged
    now = time.time() if now is None else now
    out = []
    for r in rows if isinstance(rows, list) else ():
        if not (isinstance(r, dict) and isinstance(r.get("key"), str) and r.get("kind") in ("snooze", "done")):
            continue
        until = helmlib._iso_ts(r["until"]) if r.get("until") else None
        if r["kind"] == "snooze" and r.get("until") and (until is None or until <= now):
            continue   # awake: back on the feed
        out.append(r)
    return out


def doc_mode(branch, repo, first=None):
    """The skipper mode a doc's branch runs under (helmlib.branch_mode), the page's starting switch (S11), or None
    when no task was ever sent on the branch or it will not read: the page then starts at ask, as nothing answers for it.
    An ended run's mode stands, as every reader of branch_mode takes it (keel's stand sweep, dispatch, autofinish).
    FIRST: the checkout the doc's ship was matched in (doc_ship_top), asked before the others, so a doc's ship and mode
    come from one plan where two checkouts share a folder name and a branch name (the fix round's review)."""
    m = None
    try:
        # a card's repo is its folder name; a task's is a path, which a nested repo's name never matches: ask each
        # checkout of that name, as branch_ended does (the landing's review, round 2)
        tops = list(helmlib.repo_tops().get(repo) or [repo])
        if first is not None:
            tops = [first] + [t for t in tops if str(t) != str(first)]
        for top in tops if branch else ():
            m = helmlib.branch_mode(branch, str(top))[0]
            if m:
                break
    except Exception:   # noqa: BLE001 — a torn modes file costs the switch its start, never the board
        return None
    m = "auto" if m == "default" else m   # helmlib's default mode is auto
    return m if m in ("ask", "auto", "dnd", "yolo") else None


def doc_ship(branch, repo):
    """(ship title, plan id) of the plan whose task names BRANCH in REPO (helmlib.branch_mode's walk), else (None, None):
    a doc's ship whatever card of it the poll holds."""
    return doc_ship_top(branch, repo)[:2]


def doc_ship_top(branch, repo, pid_only=None, repoless_ok=True):
    """doc_ship's (title, plan id) and the checkout of REPO's name its task matched (None when none did): doc_mode asks
    that checkout first. PID_ONLY: judge that plan alone (a card that names its ship already). REPOLESS_OK False: a task
    whose plan names no repo matches nothing, as absorb_polled's "never a guess between two" (decide_queue passes it
    when another repo's doc shares the branch name; the fix round's review, round 2)."""
    if not branch:
        return None, None, None
    try:
        tops = [str(t) for t in helmlib.repo_tops().get(repo) or [repo]]   # a nested repo's name never matches a path
        for pid in ([pid_only] if pid_only else helmlib.list_plans()):
            plan = helmlib.load_plan(pid) or {}
            if plan.get("standing_asks") or helmlib.adopted_fenced(plan):   # a relay's record is no ship, as branch_mode
                continue   # and unship_standing say; a confidential adopted ship lends no card its title (ships-default R7)
            for t in (plan.get("tasks") or {}).values():
                if not (isinstance(t, dict) and branch in (t.get("branch"), t.get("seeded_branch"))):
                    continue
                if not repoless_ok and not (t.get("repo") or plan.get("repo")):
                    continue
                top = next((x for x in tops if helmlib._same_repo(x, t.get("repo") or plan.get("repo"))), None)
                if top is not None:
                    sid = plan.get("id") or pid   # a ship card's plan_id, as plan_cards writes it
                    return plan.get("topic") or sid, sid, top
    except Exception:  # cq: broad-silent a torn plan costs the doc its ship, never the board
        pass
    return None, None, None


def _doc_ship(c, repoless_ok):
    """(ship, ship id, matched checkout) for a doc card: the card's own plan when it names one, else its branch's
    (doc_ship_top); a card link_compiled_asks joined carries plan_id and no plan, so the plan's own title."""
    ship, sid, top = doc_ship_top(c.get("branch"), c.get("repo"), pid_only=c.get("plan_id"), repoless_ok=repoless_ok)
    if c.get("plan_id"):   # the card names its ship: keep it, and ask its checkout first for the mode
        ship, sid = c.get("plan"), c.get("plan_id")
    if sid and not ship:
        try:
            ship = (helmlib.load_plan(sid) or {}).get("topic") or sid
        except Exception:   # noqa: BLE001 — a plan that will not read is named by its id
            ship = sid
    return ship, sid, top


def _base_key(k):
    """A card key stripped of key_cards()'s sibling disambiguation (`|title`, `~N`), so a snooze or done holds
    while a sibling with the same base key comes and goes (S2's finish review, built in S4)."""
    return re.sub(r"~\d+$", "", str(k or "")).split("|", 1)[0]


def decide_queue(cards, later_rows=()):
    """(queue, later) over the owner's column. `queue`: the docs whose decisions wait — each a group with its
    items' keys in the doc's order, in the queue component's order, the reason shown (docs an S-step waits
    on, then docs holding a `Reversible: no` item, then oldest first) — and after them the other cards'
    keys by what they need: memo, land, unstick, people, tasks, other. `later`: the cards a snooze or a done
    holds off the feed while their hash is the row's (an item that changed comes back)."""
    owner = helmlib.columns()[0]
    held, held_base = {}, {}
    for r in later_rows:
        held[r["key"]] = r
        rh = r.get("hash")
        held_base.setdefault((_base_key(r["key"]), rh), []).append(r)
        if isinstance(rh, str) and re.fullmatch(r"c[0-9a-f]{15}", rh):   # main's digest form: hash_holds
            held_base.setdefault((_base_key(r["key"]), "k" + rh[1:]), []).append(r)
    docs, rest, later, seen, used_rows = {}, {}, [], set(), set()
    # a row whose own card is on the board is that card's alone: the base-key fallback takes only a row whose key no card
    # in this render has (its card's key moved), or a sibling would hide while the card pressed stays (finish review, round 3)
    shown_keys = {c.get("key") or card_key(c) for c in cards if c.get("column") == owner}
    doc_branch_repos = {}   # branch → the repos whose docs on the owner's column name it: a repo-less task claims one alone
    for c in cards:
        if c.get("column") == owner and c.get("kind") == "ask" and c.get("rel") and not c.get("guarded"):
            doc_branch_repos.setdefault(c.get("branch"), set()).add(c.get("repo"))
    for c in cards:
        if c.get("column") != owner:
            continue
        k = c.get("key") or card_key(c)
        if k in seen:
            continue
        seen.add(k)
        ch = card_hash(c)
        r = held.get(k)
        if not (r and hash_holds(r.get("hash"), ch) and id(r) not in used_rows):
            r = next((x for x in held_base.get((_base_key(k), ch)) or ()
                      if id(x) not in used_rows and x.get("key") not in shown_keys), None)
        is_later = bool(r and hash_holds(r.get("hash"), ch))
        if is_later:
            used_rows.add(id(r))
            later.append({"key": k, "kind": r["kind"], "until": r.get("until"), "at": r.get("at"), "title": c.get("title"),
                          **({"repo": c["repo"]} if c.get("repo") else {})})
        if c.get("kind") == "ask" and c.get("rel") and not c.get("guarded"):
            dk = "%s@%s:%s" % (c.get("repo"), c.get("branch"), c.get("rel"))
            # a doc's ship from its branch, never its first card alone: a poll-only card has no plan, and the owner's
            # per-ship mode (`ship:<id>`) must not drop when the ship's own ask leaves (the landing's review); a later card
            # that names the ship fills a group its first card could not (the fix round's review, round 2)
            if dk not in docs:
                ship, sid, top = _doc_ship(c, len(doc_branch_repos.get(c.get("branch")) or ()) <= 1)
                docs[dk] = {"key": dk, "repo": c.get("repo"), "branch": c.get("branch"), "rel": c.get("rel"),
                            "title": c.get("doc_title") or c.get("rel"), "summary": c.get("summary"),
                            "ship": ship, "ship_id": sid, "mode": doc_mode(c.get("branch"), c.get("repo"), first=top),
                            "course": c.get("course"), "course_from": c.get("course_from"),
                            "github": c.get("github"), "frame": c.get("frame"), "stop_doc": c.get("stop_doc"),
                            "worktree": c.get("worktree"), "items": [], "open": 0, "waits": [], "oneway": 0, "oldest": None}
            elif c.get("plan_id") and not docs[dk].get("ship_id"):
                ship, sid, top = _doc_ship(c, True)
                docs[dk].update(ship=ship, ship_id=sid, mode=doc_mode(c.get("branch"), c.get("repo"), first=top))
            g = docs[dk]
            if c.get("course") and not g.get("course"):
                g["course_from"] = c.get("course_from")
            for mf in ("summary", "course", "github", "frame", "worktree", "stop_doc"):
                if c.get(mf) and not g.get(mf):
                    g[mf] = c[mf]
            if c.get("doc_title") and g.get("title") == g.get("rel"):
                g["title"] = c["doc_title"]
            it = str(c.get("item") or k.rpartition("#")[2])
            num = int(it[1:]) if it[1:].isdigit() else 0
            # the doc's order: by line, a card with none (a ship's ask no poll row matched) after them, by its number
            g["items"].append((c.get("line") is None, c.get("line") or 0, num, k))
            if not is_later:
                g["open"] += 1
                g["waits"] += ["%s waits on %s" % (s, c.get("item") or k.rpartition("#")[2]) for s in c.get("step_waits") or ()]
                g["oneway"] += c.get("reversible") == "no"
                u = c.get("updated")   # an epoch: a poll card's branch tip, a ship's ask its opening
                u = float(u) if isinstance(u, (int, float)) else helmlib._iso_ts(u) if u else None
                if u is not None and (g["oldest"] is None or u < g["oldest"]):
                    g["oldest"] = u
            continue
        if is_later:
            continue
        # a plan task waiting on the owner stays in Decide (R2.8): `tasks`; a TODO line's @name is People's
        grp = QUEUE_GROUPS.get(c.get("kind")) or ("tasks" if c.get("kind") in ("task", "human") and c.get("plan_id")
                                                   else "people" if c.get("kind") == "human" else "other")
        rest.setdefault(grp, []).append(k)
    out = []
    for g in docs.values():
        if not g["items"]:
            continue
        g["items"] = [x[-1] for x in sorted(g["items"])]
        g["why"] = ("↑ first: " + ", ".join(g["waits"])) if g["waits"] else (
            "holds %d irreversible" % g["oneway"]) if g["oneway"] else "oldest first"
        g["rank"] = 0 if g["waits"] else 1 if g["oneway"] else 2
        out.append({k: v for k, v in g.items() if v not in (None, "", [])})
    out.sort(key=lambda g: (g["rank"], g.get("oldest") if g.get("oldest") is not None else float("inf"), g["key"]))
    for g in out:
        g.pop("oneway", None)
        if g.get("oldest") is not None:
            g["oldest"] = helmlib.iso(g["oldest"])
    order = ("memo", "land", "unstick", "people", "tasks", "other")
    return {"docs": out, "groups": [[g, rest[g]] for g in order if rest.get(g)]}, later


def guarded_pairs(cards, polled, held):
    """(CARDS, POLLED) with one card per guarded ship's open ask that the poll also read. HELD: {(repo name, or "*" for
    a task naming none, rel, item): {(plan id, public() task id, opened)}} of each guarded ship's open asks. A board
    that strips drops the poll's card and keeps the ship's placeholder; the owner's whole board drops the ship's masked
    card ("an ask in a guarded session", no verbs, out of every doc group) and keeps the poll's whole one (the
    confidential-cards review, round 2)."""
    def held_by(c):
        return held.get((c.get("repo"), c.get("rel"), c.get("item"))) or held.get(("*", c.get("rel"), c.get("item")))
    if helmlib.board_strips():
        return cards, [c for c in polled if not held_by(c)]
    masked = set().union(*[held_by(c) or set() for c in polled])
    return [c for c in cards if not (c.get("kind") == "ask" and c.get("guarded") and
                                     (c.get("plan_id"), c.get("task"), c.get("updated")) in masked)], polled


def absorb_polled(cards, polled):
    """`cards` (a ship's) then `polled`, one card per decision: a ship's ask card that names the item the
    poll read takes the poll card's key, repo, branch, links and S2 fields, and that poll card is dropped.
    Matched on (repo, rel, item) — the branch too when the task recorded one; a task that names no repo
    matches only when one poll card in all repos holds that doc and item, never a guess between two."""
    by_key = {c["key"]: c for c in polled if c.get("key")}
    by_item = {}
    for c in polled:
        by_item.setdefault((c.get("repo"), c.get("rel"), c.get("item")), []).append(c)
    took = set()
    owner = helmlib.columns()[0]
    # a ship's ask relayed to its skipper (Parked / Relayed) leaves the owner's poll card in Decide, as before S2
    asks = [c for c in cards if c.get("kind") == "ask" and c.get("plan_id") and "#" in str(c.get("ref") or "")
            and c.get("column") == owner]
    for c in asks:
        rel, _, item = c["ref"].rpartition("#")
        c.setdefault("rel", rel)
        c.setdefault("item", item)

    def take(c, row):
        if row is None or id(row) in took:
            return
        took.add(id(row))
        c.update({f: row[f] for f in ASK_FIELDS + ("frame", "repo", "branch", "course", "github", "key")
                  if row.get(f) not in (None, "", [])})
        if row.get("stop_doc") and not row.get("course"):
            for field in ("course", "course_from", "frame"):
                c.pop(field, None)
        if row.get("course"):   # with its link, whose page it is: the poll's row may have its own where the task's had none
            c["course_from"] = row.get("course_from")
        if c.get("updated") is None:   # a ship's ask keeps when it was opened; the poll's is the branch tip's time
            c["updated"] = row.get("updated")
        c["guarded"] = c.get("guarded") or row.get("guarded")
        if row.get("fenced"):   # its words came from a guarded repo: off this host's copy (local_view)
            c["fenced"] = True
        c["_took"] = True

    for c in asks:   # first every ask on the poll's own branch, so an older branch never takes its card
        if c.get("repo") and c.get("branch"):
            take(c, by_key.get(ask_key(c["repo"], c["branch"], c["rel"], c["item"])))
    for c in asks:
        if c.pop("_took", False):
            continue
        rel, item = c["rel"], c["item"]
        got = by_item.get((c["repo"], rel, item)) if c.get("repo") else \
            [x for (_, r2, i2), xs in by_item.items() if (r2, i2) == (rel, item) for x in xs]
        # the poll keeps the newest branch's row of an item: the task's may be an older one
        take(c, got[0] if got and len(got) == 1 else None)
        if not c.pop("_took", False) and not got and c.get("repo") and c.get("branch") and not c.get("guarded"):
            # S4 (S2's finish review): when a card's poll row ages out of ASK_POLL_DAYS, fall back to the ship's
            # own key (repo@branch:rel#Dn) and item hash from its doc so a snooze or done keeps holding
            c.setdefault("key", ask_key(c["repo"], c["branch"], rel, item))
            c.setdefault("frame", ask_frame(c["repo"], c["branch"], rel))
            for f, v in _ship_doc_fields(c).items():
                if f in ASK_FIELDS and v not in (None, "", []):
                    c.setdefault(f, v)
    return cards + [c for c in polled if id(c) not in took]


def _ship_doc_fields(c):
    """For a ship's ask card whose poll row aged out (ASK_POLL_DAYS): the doc's item hash and fields from the
    ship's branch in its checkout or mirror, when it reads here; {} when it does not."""
    repo, branch, rel, item = c.get("repo"), c.get("branch"), c.get("rel"), c.get("item")
    k = _keel()
    if not (repo and branch and rel and item and k) or c.get("guarded") or helmlib.guard_unread():
        return {}
    text = None
    for top in helmlib.repo_tops().get(repo) or ():
        if helmlib.guarded(str(top)):
            continue
        mirror = helmlib.ask_mirror(top)
        for src in (mirror, Path(top)):
            if not src.is_dir():
                continue
            # the poll's bare mirror is read as doc_fragment reads it: a partial one is skipped, and no read lazily
            # fetches a blob from GitHub on a render (the landing review's S3)
            bare = src == mirror
            if bare and helmlib.mirror_partial(src):
                continue
            for ref in ("refs/heads/" + branch, "refs/remotes/origin/" + branch):
                try:
                    r = subprocess.run(["git", "-C", str(src)] + (["--git-dir", "."] if bare else []) + ["show", "%s:%s" % (ref, rel)],
                                       capture_output=True, timeout=10,
                                       env=dict(os.environ, GIT_NO_LAZY_FETCH="1") if bare else None)
                except (OSError, subprocess.TimeoutExpired):
                    continue
                if r.returncode == 0:
                    text = r.stdout.decode("utf-8", errors="replace")
                    break
            if text is not None:
                break
        if text is not None:
            break
    if not text:
        return {}
    try:
        doc_info, items = helmlib.doc_decisions(k, text, {item})
        row = items.get(item)
        if row and row["signed_only"]:   # {item} reads it open unjudged: a box filled with a pick settled it
            it = next(i for i in k.parse(text)[1] if i["id"] == item)
            # strict, as the drain asks: a no-pick git still holds stays locked, though a builder's edit put a letter in its box
            row["signed_only"] = helmlib.doc_item_open(k, src, rel, text, it, ref=ref, strict=True)
        return dict(row, doc_title=helmlib.clip(doc_info["title"], 160), summary=doc_info["summary"]) if row else {}
    except Exception:   # noqa: BLE001
        return {}


def link_compiled_asks(cards, documents):
    """Join a poll's local document to the ships compiled from it, before any task has asked.
    Only ids leave; absolute doc paths stay in this pass. One doc may serve several ships."""
    home = Path(os.environ.get("HOME") or Path.home())
    for c in cards:
        if c.get("kind") != "ask" or not c.get("worktree") or not c.get("rel") or c.get("guarded"):
            continue
        try:
            # branch_worktrees() records paths relative to HOME, independent of the board's cwd.
            ids = documents.get(str((home / c["worktree"] / c["rel"]).resolve()), [])
        except (OSError, RuntimeError, TypeError):   # a row that is no path costs itself, never the board
            continue
        if ids:
            c["plan_ids"] = sorted(set(ids) | ({c["plan_id"]} if c.get("plan_id") else set()))
            c.setdefault("plan_id", c["plan_ids"][0])


def silent_run(t, at):
    """A task still `running` with no word (updated, else started) for over stall_days(): a run that died unreported."""
    last = t.get("updated") or t.get("started")
    return (t.get("status") == "running" and isinstance(last, (int, float)) and not isinstance(last, bool)
            and at - last > stall_days() * 86400)


def old_runs(cards, skipper_ids, at):
    """(cards, count, oldest): a skipper's record keeps a run's card until the run reports an end, and a run that died
    first (its login's limit, a killed host, a lost Talk line) left its card `running` for good: 64 on 2026-12-13, 56 of
    them silent for over a week. A skipper record's task card still `running` with no word for over stall_days() is no
    card: the header counts it with its age, as it counts an old stall. A ship's own tasks keep their cards (its lane
    is where a stuck step shows); a younger silent run keeps its card, last in the Fleet's runs (board.js `silent`). Only a
    card still `running` is such a run: one waiting on the owner, blocked or parked keeps its card however old."""
    keep, n, oldest = [], 0, None
    for c in cards:
        ids = c.get("plan_ids") or ([c["plan_id"]] if c.get("plan_id") else [])
        last = c.get("updated") or c.get("started")
        if c.get("kind") == "task" and skipper_ids.intersection(ids) and silent_run(c, at):
            n += 1
            oldest = last if oldest is None else min(oldest, last)
            continue
        keep.append(c)
    return keep, n, oldest


def unship_standing(cards, standing_ids, keep_hash=frozenset()):
    """A standing asks record is no ship: its cards keep only a real ship's id that link_compiled_asks
    joined, else none, so the Fleet board lays them in the loose lane, never a lane named by the record's hash.
    A card of a `keep_hash` record (a skipper's own, a ship's lane until board-fixes) keeps the ids its hash was
    made from under `_hash_ids`, so a done or a snooze taken before the change still holds it (card_hash)."""
    for c in cards:
        ids = c.get("plan_ids") or ([c["plan_id"]] if c.get("plan_id") else [])
        if not standing_ids.intersection(ids):
            continue
        if keep_hash.intersection(ids):
            c["_hash_ids"] = dict(c.get("_hash_ids") or {}, **{k: c[k] for k in ("plan_id", "plan_ids") if k in c})
        real = [i for i in ids if i not in standing_ids]
        # the record's id was what told two guarded standing cards apart: keep the key it gave (key_cards
        # and strip_guarded salt from it), or a done on one would hide the other
        c.setdefault("key", card_key(c))
        for k in ("plan_id", "plan_ids", "plan"):
            c.pop(k, None)
        if real:
            c["plan_id"] = real[0]
            if len(real) > 1:
                c["plan_ids"] = real


# each ops verb's answer as overview_state read it, for overview()'s Engine room document (engine_state): one read
# of each serves the board and the Engine room. A module dict, not an argument: suites stub overview_state whole
OPS_READ = {}


def _ship_private(pub_cards, raw, at, into):
    """A scope document's ship cards (scope_doc): each of a ship's public cards tagged `_ship`, and INTO given the card
    plan_cards makes from the same ship before public(), under that tag. Paired by position, which public() keeps
    (it masks text, never drops a task or an ask); a ship whose two lists differ is left untagged."""
    try:
        priv = plan_cards(plan_view(raw, at, public=False), now=at)
    except Exception:  # noqa: BLE001 — a ship that will not read twice is left to its placeholders
        return pub_cards
    if len(priv) != len(pub_cards) or any(a.get("kind") != b.get("kind") for a, b in zip(pub_cards, priv)):
        return pub_cards
    paths = {t.get("id"): t.get("repo") for t in raw.get("tasks") or []}
    for i, (a, b) in enumerate(zip(pub_cards, priv)):
        a["_ship"] = "%s#%d" % (raw.get("id"), i)
        # judged by its task's folder, never the folder's last name alone (a same-named repo of another scope)
        cwd = paths.get(b.get("task")) or raw.get("repo")
        # a relative key too: clients/app is that key, never the `app` its card shows (D5-C)
        if isinstance(cwd, str) and cwd:
            b["_cwd"] = cwd
        # each sibling task's folder, so a blocker naming one another scope takes is masked in this scope's document
        b["_sibs"] = {i: (r or raw.get("repo")) for i, r in paths.items() if isinstance(i, str)}
        into[a["_ship"]] = b
    return pub_cards


# what a card carries for scope_doc alone, popped before anything else reads the cards
SCOPE_ONLY = ("_ship", "_cwd", "_sibs")


TASK_KEPT = ("id", "title", "status", "cost", "started", "built_at", "ended", "updated", "branch", "seeded_branch", "doc")


def _report_tasks(st):
    """Ship ST's tasks as a scope's private reports read them (scope_doc, scope_page), each with its folder and its ship,
    whose own folder says whose its topic is. A task's doc comes from the plan as written: state() names no guarded
    step's, and every step of a confidential scope is one."""
    if st.get("standing_asks"):
        return []
    held = (helmlib.load_plan(st.get("id")) or {}).get("tasks") or {}
    docs = {k: str(t["doc"]) for k, t in held.items() if isinstance(t, dict) and t.get("doc")}
    return [dict({k: t.get(k) for k in TASK_KEPT}, _cwd=t.get("repo") or st.get("repo"), repo=t.get("repo") or st.get("repo"), doc=docs.get(t.get("id")),
                 ship=st.get("id"), ship_repo=st.get("repo"), topic=st.get("topic"), skipper_record=bool(st.get("skipper_record")))
            for t in st["tasks"]]


def overview_state(scope_take=None):
    """The shared board's state. SCOPE_TAKE (scope_doc's, `helm board --scope`): called once with a deep copy of every
    card after key_cards and before strip_guarded, ties numbered as the shared page numbers them, the owner's column,
    and {"cards": each ship card's private copy by its `_ship` tag (_ship_private), "tasks": every ship's tasks as the
    header's today_cost sums them, each with its folder}; it changes nothing the shared pass writes: the SCOPE_ONLY
    fields are popped from every card right after, taken or not."""
    board_phase("ops")
    ops_doc, intake_doc = ops_json("status"), ops_json("intake")
    board_phase("prs")
    # one read of every cloned repo's pull requests serves the ships' asks, the stall, ask, PR and Done today cards
    prs = {} if os.environ.get("PLAN_NO_GH") else helmlib.prefetch_prs([t for ts in helmlib.repo_tops().values() for t in ts])
    board_phase("lookout")
    lookout = lookout_cards(prs)   # before the ships: a page Save it still retries keeps its ended branch's ask (over_asks)
    waiting, ended_memo = _RETRYING | {(repo, branch) for _, _, repo, branch, _ in waiting_answers()}, {}
    board_phase("ships")
    OPS_READ.clear()
    OPS_READ.update(ops=ops_doc, intake=intake_doc)
    states, standing, documents, standing_ids, skippers, skipper_ids = [], [], {}, set(), [], set()
    ship_docs = set()   # every listed plan's docs, a rolled-off one's too: none of them becomes a doc ship (doc-ships)
    guarded_held = {}   # (repo name or "*", rel, item) of each open ask a guarded ship holds → its ship cards' (plan, task, opened)
    ship_cards, private, report_tasks = [], {}, []
    at = time.time()   # one clock for every ship's ladder and the timeline's bars
    fired = fired_rungs()   # S6: the stall road's log read once for every ship's question cards
    for pid in helmlib.list_plans():
        try:   # every step's doc, a guarded one's too (state() counts those nowhere, K6), and a torn ship's, read
            raw_plan = helmlib.load_plan(pid) or {}   # before state() may refuse it: this set only excludes, locally,
            ship_docs.update(str(t["doc"]) for t in (raw_plan.get("tasks") or {}).values()   # and never leaves this Mac
                             if isinstance(t, dict) and t.get("doc"))
        except (AttributeError, TypeError, ValueError):
            raw_plan = {}
        try:
            # Private reports span seven windows, independently of shared-board fencing and retention.
            st = helmlib.state(pid, at) if scope_take is not None else None
            if st is not None:
                report_tasks.extend(_report_tasks(st))
            if helmlib.adopted_fenced(raw_plan):
                continue   # ships-default R7: confidential adopted ships stay off the shared board
            ended = (raw_plan.get("adopted") or {}).get("ended") if isinstance(raw_plan.get("adopted"), dict) else None
            if isinstance(ended, (int, float)) and not isinstance(ended, bool) and not _today(ended, now=at):
                continue   # an ended adoption rolls off the shared board the day after
            st = st if st is not None else helmlib.state(pid, at)
            ship_docs.update(st.get("docs") or [])
            if all(t["status"] in helmlib.ENDED and not _today(t.get("updated"), now=at) for t in st["tasks"]) and st["tasks"]:
                continue  # a finished plan rolls off the board the day after
        except (FileNotFoundError, ValueError):
            continue
        except Exception as e:   # noqa: BLE001 — a torn ship (an event time that is no number) costs itself, never the board
            print("helm: ship %s skipped (%s: %s)" % (pid, type(e).__name__, str(e)[:120]), file=sys.stderr)
            continue
        for doc in st.get("docs") or []:   # state() excludes every guarded step's document
            documents.setdefault(doc, []).append(st["id"])
        try:
            names = charter_names(st)   # S6: before public() drops the charterers' sessions and Macs
        except Exception:   # noqa: BLE001  # cq: broad-except the names cost themselves, never the board
            names = []
        raw = st
        try:
            over_asks(raw, prs, waiting, ended_memo)
        except Exception as e:   # noqa: BLE001  # cq: broad-except a branch that will not read keeps its asks' cards
            print("helm: %s's ended asks skipped (%s: %s)" % (pid, type(e).__name__, str(e)[:120]), file=sys.stderr)
        st = plan_view(st, at)
        # a guarded ship's ask leaves public() as "an ask in a guarded session" (its ref read `guarded`), which
        # absorb_polled cannot match to the poll's card for the same item, scanned since 2026-12-15: one card stays. A
        # board that strips keeps the ship's placeholder; the owner's whole board keeps the poll's whole card, with its
        # verbs and its doc group (the confidential-cards review, round 2). Read from public()'s copy, whose `open`
        # ask_answered has judged, paired with the private one by position (public() keeps every task and ask in order)
        for rt, pt in zip(raw.get("tasks") or (), st.get("tasks") or ()):
            if not rt.get("guarded"):
                continue
            name = Path(str(rt.get("repo") or raw.get("repo") or "")).name or "*"
            for ra, pa in zip(rt.get("asks") or (), pt.get("asks") or ()):
                rel, _, item = str(ra.get("ref") or "").rpartition("#")
                if _ask_owed(pa) and rel and item:
                    guarded_held.setdefault((name, rel, item), set()).add((st.get("id"), pt.get("id"), pa.get("opened")))
        if names:
            st["charter_names"] = names
        # S6's rung names ride on every ship's question cards (plan_cards' FIRED); _ship_private's private copy, read
        # for the scope's own document, is built without them
        ship = ((lambda st, raw=raw: _ship_private(plan_cards(st, fired, now=at), raw, at, private)) if scope_take is not None
                else (lambda st: plan_cards(st, fired, now=at)))
        if st.get("standing_asks"):
            standing += ship(st)
            standing_ids.add(st["id"])
            continue   # a standing asks record supplies cards, never a ship in the fleet
        if st.get("skipper_record"):
            # a skipper's own record (helmlib.skipper_record): its runs' cards stay on the board, in no ship's lane,
            # and it is never a ship on the ladder (board-fixes, 2026-11-14: Ships listed 67 `skipper <id>` rows)
            standing += ship(st)
            skipper_ids.add(st["id"])
            skippers.append(st)
            continue
        states.append(st)
        ship_cards.append(ship(st))
    cards = standing
    for sc in ship_cards:
        cards += sc
    cards, runs_old, runs_oldest = old_runs(cards, skipper_ids, at)
    board_phase("asks")
    cards, polled = guarded_pairs(cards, poll_cards(prs), guarded_held)
    cards = absorb_polled(cards, polled)   # it dedupes by plan_id, so a standing record's id stays until here
    link_compiled_asks(cards, documents)
    unship_standing(cards, standing_ids | skipper_ids, keep_hash=skipper_ids)
    board_phase("memos")
    cards += memo_cards({Path((c.get("ref") or "").split("#")[0]).name for c in polled})
    cards += lookout
    board_phase("stalls")
    stalled, judged = stall_cards(prs)
    landed_save()
    board_phase("runs")
    # a stall replaces the run's own card (ask guard, permission prompt), a landed, skipped or old stall's too
    covered = ({s.get("session") for s in (judged.get("stalls") or []) + (judged.get("skipped") or [])
                if isinstance(s, dict) and s.get("session")})
    cards += [c for c in run_cards() if not (c.get("session") and c["session"] in covered)]
    cards += stalled
    # a WAITING session a stall already cards (a run's S6) keeps the stall's card alone
    cards += [c for c in waiting_cards(judged) if not (c.get("session") and c["session"] in covered)]
    cards += road_cards()
    cards += answer_wait_cards()
    cards += trim_cards()
    board_phase("main")
    import main_check
    main_cards = main_check.cards()
    main_cards += local_main_red_cards(judged.get("main_red"))
    cards += main_cards
    board_phase("docs")
    cards += doc_watch_cards()
    cards += todo_cards()
    cards += draft_cards()
    board_phase("held")
    held = held_cards(prs=prs)
    cards += held
    # a held PR's card names its class; the plain PR card for the same link would only repeat it
    held_urls = {c["url"] for c in held if c.get("url")}
    # a session at work on a branch, either Mac's, or a running task's: its WIP PR is a Running card
    live = {(_repo_of_cwd(x.get("cwd")), x.get("branch")) for x in judged.get("live") or [] if x.get("branch")}
    # a skipper record's run old_runs counts as silent is no live run: its WIP PR is idle, as its card is gone
    live |= {(repo_name(t.get("repo")), t.get("branch")) for st in states for t in st["tasks"]
             if t["status"] == "running" and t.get("branch")}
    live |= {(repo_name(t.get("repo")), t.get("branch")) for st in skippers for t in st["tasks"]
             if t["status"] == "running" and t.get("branch") and not silent_run(t, at)}
    board_phase("pr cards")
    pr, wip_idle = pr_cards(prs, live)
    cards += [c for c in pr if c.get("url") not in held_urls]
    cards += done_cards(prs, now=at)
    # case-folded: an older row's link is built from the config's spelling, the intake's is GitHub's html_url
    main_issues = {c["github"].casefold() for c in main_cards if c.get("github")}
    cards += [c for c in intake_cards(intake_doc) if str(c.get("url") or "").casefold() not in main_issues]
    board_phase("queue")
    cards = embark_first(cards)
    owner = helmlib.columns()[0]
    key_cards([c for c in cards if c.get("column") == owner])
    if scope_take is not None:
        scope_take(copy.deepcopy(cards), owner, copy.deepcopy({"cards": private, "tasks": report_tasks}))
    for c in cards:
        for k in SCOPE_ONLY:
            c.pop(k, None)
    strip_guarded(cards)
    for c in cards:   # the hash a snooze or done names (S4's drainer writes the one the page showed): every owner card's
        if c.get("column") == owner and not c.get("hash"):
            c["hash"] = card_hash(c)
    for c in cards:
        c.pop("_hash_ids", None)
    queue, later = decide_queue(cards, read_later())
    rcpts = public_receipts(read_receipts())
    board_phase("skippers")
    try:   # a torn record costs the view, never the board (S6's landing review)
        sk_view = skippers_view(states, skippers, cards, polled, at)
    except Exception as e:   # noqa: BLE001
        print("helm board: the Skippers view did not read (%s)" % type(e).__name__, file=sys.stderr)
        sk_view = []
    board_phase("reports")
    days_view = reports_kept(prs, at, ship_docs)
    board_phase("day report")
    try:
        day_report = day_reports(_fence_state()[0])
    except Exception as e:   # noqa: BLE001  # cq: broad-except the view reads unread, never the board
        print("helm board: the day report did not read (%s)" % type(e).__name__, file=sys.stderr)
        day_report = {"state": "unread", "why": "the day report did not read here", "url": None, "days": []}
    for c in cards:   # the doc's title and Summary ride its group in `queue`, once per doc
        c.pop("summary", None)
        c.pop("doc_title", None)
    board_phase("header")
    cols = [{"name": n, "cards": [c for c in cards if c["column"] == n]} for n in board_columns()]
    today_cost = sum(t.get("cost") or 0 for st in states + skippers for t in st["tasks"] if _today(t.get("updated"), now=at))
    ops = ops_row(ops_doc)
    try:   # the board prints effective prices only ($0.07e, S3): the week's list-to-effective ratio, None when unread
        ratio = helmlib._common().cost_ratio()[0]
    except Exception:   # noqa: BLE001 — no core: the page says list prices as such
        ratio = None
    return {"kind": "overview", "as_of": time.time(), "host": helmlib.host(), "tz": board_tz(), "columns": cols,
            # needs_owner: a snoozed or done card (Later) needs no one now
            "header": {"needs_owner": len(cols[0]["cards"]) - len(later), "owner":helmlib.display(helmlib.people()[0]), "today_cost": round(_today_spend(days_view, today_cost), 4), "week": week_line(), "ratio": ratio,
                       "board_url": deployed_board_url(),
                       "stalled": None if "error" in judged else len(stalled),
                       "stalls_old": (judged.get("hidden") or {}).get("old") or 0,
                       "stalls_oldest": (judged.get("hidden") or {}).get("oldest"),
                       "stalls_landed": (judged.get("hidden") or {}).get("landed") or 0,
                       "runs_old": runs_old, "runs_oldest": runs_oldest,
                       "stalls_aged": (judged.get("hidden") or {}).get("aged") or 0,
                       "s3_max_age_h": helmlib.s3_max_age_h(),
                       "stall_days": (lambda d: int(d) if d == int(d) else d)(stall_days()),
                       "wip_idle": wip_idle,
                       "stalls_note": judged.get("error") or stalls_note(judged.get("notes")),
                       "stalls_error": judged.get("error") or None, "stalls_notes": stalls_notes(judged.get("notes")),
                       "sheep": paused_note(), "talk": talk_note(), "main_check_note": main_check.board_note(),
                       "ops": (ops or {}).get("line"), "ops_stale": (ops or {}).get("stale"), "ops_sig": (ops or {}).get("sig")},
            "timeline": timeline(states, at) + _doc_ships_safe(ship_docs, at), "queue": queue, "later": later,
            "skippers": sk_view, "days": days_view, "day_report": day_report,
            "idea": {"word": idea_capture.start_template()},   # S18: the composer's word button, as configured
            **({"receipts": rcpts} if rcpts else {})}


# stalls' notes that only report ("host-a: 617 records read", "queued: … ; not a stall", "skipped: … ; not a stall"):
# a debug line, never the header's (board-fixes, 2026-11-14: the amber banner printed every peer's read count)
READ_COUNT_NOTE = re.compile(r"^\S+: \d+ records? read$")
QUEUED_NOTE = re.compile(r"^(?:queued|skipped): .*\bnot a stall\b")


def stalls_notes(notes):
    """What the stall check could not read, one string a note, without its reports (read counts, queued runs)."""
    return [str(n).strip() for n in notes or () if n and not READ_COUNT_NOTE.match(str(n).strip()) and not QUEUED_NOTE.match(str(n).strip())]


def stalls_note(notes):
    """The header's stalls note as one line (`; `-joined, as before): None when nothing failed."""
    return "; ".join(stalls_notes(notes)) or None


# the zone every time on the board is shown in (board-fixes, 2026-11-14: the page read the browser's zone, and a
# headless or travelling browser showed UTC): the config dir's `helm/time-zone`, else this Mac's own zone; a host on
# UTC names none, and the page then uses the viewer's
UTC_NAMES = {"UTC", "UCT", "GMT", "GMT0", "GMT+0", "GMT-0", "ZULU", "UNIVERSAL", "GREENWICH"}


def _zone_name(z):
    """An IANA zone name from a config value, TZ or a zoneinfo path (`:/etc/localtime`, `posix/…`); None when it
    names no zone this Python's zone database knows, or names UTC under any alias (the page then uses the viewer's)."""
    z = str(z or "").strip().lstrip(":")
    if z.startswith("/"):
        try:
            z = os.path.realpath(z)
        except OSError:
            return None
        z = z.split("/zoneinfo/", 1)[1] if "/zoneinfo/" in z else ""
    for pre in ("posix/", "right/"):
        if z.startswith(pre):
            z = z[len(pre):]
    if not z or not re.match(r"^[A-Za-z0-9_+-]+(?:/[A-Za-z0-9_+-]+)*$", z):
        return None
    if (z[4:] if z.startswith("Etc/") else z).upper() in UTC_NAMES:
        return None
    try:
        import zoneinfo
        zoneinfo.ZoneInfo(z)
    except Exception:   # noqa: BLE001 — no zoneinfo, or a name it does not know: no zone
        return None
    return z


def board_tz():
    try:
        got = helmlib._common().config_lines("helm/time-zone") or []
    except Exception:   # noqa: BLE001 — no core, a key that will not read: this Mac's zone
        got = []
    for z in [str(got[0]) if got else "", os.environ.get("TZ", ""), "/etc/localtime"]:
        if z.strip():
            # a TZ set to a zone, even UTC, is this host's word: what it names, or none, never the file beneath it
            return _zone_name(z)
    return None


def _tz_info():
    z = board_tz()
    if z:
        try:
            import zoneinfo
            return zoneinfo.ZoneInfo(z)
        except (ImportError, LookupError, OSError, ValueError):
            pass
    # no zone name: None, naive local times, which follow the host's own clock changes (a fixed offset would shift the
    # 07:00 windows across one; S6's landing review)
    return None


def _hhmm(ts, tz):
    try:
        return dt.datetime.fromtimestamp(float(ts), tz).strftime("%H:%M")
    except (OSError, OverflowError, TypeError, ValueError):
        return "—"


def _stamp(ts, at, tz):
    """A list's time: the clock on `at`'s own day, the day (`Dec 10`) before it — a bare 17:18 over 23:13 reads as disorder."""
    try:
        t, n = dt.datetime.fromtimestamp(float(ts), tz), dt.datetime.fromtimestamp(float(at), tz)
    except (OSError, OverflowError, TypeError, ValueError):
        return "—"
    return t.strftime("%H:%M") if t.date() == n.date() else "%s %d" % (t.strftime("%b"), t.day)


def _fence_state():
    """(blind, common, reg, conf): blind is True when guarded() or confidential scopes cannot be trusted."""
    try:
        if helmlib.guard_unread():
            return True, None, None, {}
        common = helmlib._common()
        reg, torn = common.read_registry()
        return (True, common, None, {}) if torn else (False, common, reg, (common.confidential_scopes(reg=reg) if reg is not None else {}))
    except ImportError:
        return False, None, None, {}
    except Exception:   # noqa: BLE001
        return True, None, None, {}


def _repo_fenced(name, common, conf, path=None, reg=None):
    if not name or name in conf or helmlib.guarded(name) or (path and helmlib.guarded(str(path))):
        return True
    if not common:
        return bool(conf)
    try:
        cands = [str(name)] + ([str(path)] if path and str(path) != str(name) else [])
        if reg is not None and hasattr(common, "fenced_scopes") and any(common.fenced_scopes(c, reg) for c in cands
                                                                        if c == str(name) or str(c).startswith("/")):
            return True
        proj = Path(common.PROJECTS).expanduser() if getattr(common, "PROJECTS", None) else None
        # a relative key is judged under the projects folder alone, never the cwd (S6's landing review)
        roots = ([Path(path)] if path and str(path).startswith("/") else []) + ([proj / c for c in cands if not str(c).startswith("/")] if proj else [])
        locs = [str(loc) for p in roots for x in (p, p.resolve()) for loc in (x, *x.parents) if loc != loc.parent]
        if any(helmlib.guarded(lc) for lc in locs):
            return True
        full_repos = (reg or {}).get("repos") or {}
        return any(common.scope_of_repo(x, reg={"scopes": {n: sc}, "repos": full_repos})[0]
                   for n, sc in conf.items() for x in cands + locs)
    except Exception:   # noqa: BLE001 — symlink loop or torn read fails closed
        return True


def _fmt_model(m):
    s = re.sub(r"^claude-", "", str(m or "opus"))
    m2 = re.match(r"^([a-z]+)-(\d+)-(\d+)", s)
    return "%s %s.%s" % (m2.group(1).capitalize(), m2.group(2), m2.group(3)) if m2 else s.replace("-", " ").capitalize()


def _jsonl(p):
    try:
        lines = Path(p).read_text(encoding="utf-8", errors="replace").splitlines() if Path(p).is_file() else ()
    except OSError:
        lines = ()
    for ln in lines:
        try:
            v = json.loads(ln)
            if isinstance(v, dict):
                yield v
        except ValueError:
            pass


SKIPPER_ORDER = {"wontstart": 0, "deaf": 1, "context": 2, "quiet": 3, "live": 4}
SKIPPER_ASK_COPY = ("options", "tradeoffs", "recommended", "reversible", "tier", "rec", "pick_mode", "signed_only", "section",
                    "hash", "updated", "course", "course_from", "github", "worktree", "line")


def skippers_view(states, skippers, cards, polled, at):
    """helm-board-ux S6: every active or won't-start skipper here, fenced for K6 and confidential scopes."""
    blind, common, reg, conf = _fence_state()
    if blind:
        return []
    try:
        import leaselib, skipperlib
    except Exception:   # noqa: BLE001
        return []
    here, tz = helmlib.host(), _tz_info()
    try:
        wont = {sc: (fails, meta) for sc, fails, meta in skipperlib.wont_start_stalls(here)}
    except Exception as e:   # noqa: BLE001 — a torn ship costs the won't-start cards, never the view
        print("helm board: won't-start skippers did not read (%s)" % type(e).__name__, file=sys.stderr)
        wont = {}
    by_scope, seen_sess, seen_asks, out = {}, set(), set(), []
    for pid, lrec in leaselib.leases():
        if isinstance(lrec, dict) and lrec.get("scope"):
            by_scope.setdefault(lrec["scope"], []).append((pid, lrec))
    ship_by_id = {s["id"]: s for s in states if isinstance(s, dict) and s.get("id")}
    poll_by_key = {c["key"]: c for c in polled if c.get("key") and not c.get("guarded")}
    poll_by_item = {(c.get("repo"), c.get("rel"), c.get("item")): c for c in polled if not c.get("guarded")}
    own_cols = {helmlib.columns()[0], board_columns()[0]}
    ask_cols, card_asks = own_cols | {"Parked / Relayed"}, {}
    for c in cards:
        if c.get("kind") == "ask" and c.get("column") in ask_cols and not c.get("guarded"):
            if c.get("ref"):
                card_asks.setdefault((c.get("plan_id"), c["ref"]), c)
            if c.get("rel") and c.get("item"):
                card_asks.setdefault((c.get("plan_id"), "%s#%s" % (c["rel"], c["item"])), c)
    rot_k = int(skipperlib.ROTATE_CONTEXT // 1000)

    def _deaf_public(p, l):
        """skipperlib.deaf reads the private state: its ask ref is kept only where the public copy holds it as an
        open ask of an unguarded task, else the line says "a question" (K6; S6's landing review). A torn ship
        reads as not deaf, one stderr line."""
        try:
            w = skipperlib.deaf(p, l, at)
        except Exception as e:   # noqa: BLE001
            print("helm board: %s's deafness did not read (%s)" % (p, type(e).__name__), file=sys.stderr)
            return None
        if not w:
            return None
        pub = {str(a.get("ref")) for t in ((ship_by_id.get(p) or {}).get("tasks") or ()) if not t.get("guarded")
               for a in (t.get("asks") or ()) if a.get("open") and a.get("ref")}
        m = re.match(r"(\S+) (\S+) (unanswered .*)\Z", str(w))
        if not m or m.group(2) not in pub:
            return "%s a question %s" % (m.group(1), m.group(3)) if m else "%s a question unanswered" % p
        return w
    for scope in sorted(set(skipperlib.scopes_here()) | set(wont)):
        if scope in conf or helmlib.guarded(scope):
            continue
        anchor = scope
        if reg is not None:
            try:
                anchor, keys = skipperlib.scope_repos(scope)
                if any(_repo_fenced(k, common, conf, k, reg=reg) for k in keys):
                    continue
            except Exception:   # noqa: BLE001
                if scope not in wont:
                    continue
        ls = by_scope.get(scope) or []
        if any((ship_by_id.get(p) or {}).get("guarded") for p, _ in ls):
            continue
        rec = skipperlib.read_record(scope, here)
        alive, sess = skipperlib.record_alive(rec), (rec or {}).get("session")
        held_ls = [(p, l) for p, l in ls if l.get("holder") != leaselib.YARD and (not sess or l.get("session") == sess)]
        if not sess and held_ls:
            sess = held_ls[0][1].get("session")
            reg_h = skipperlib.registry_of(sess)
            alive = bool(reg_h and skipperlib.pid_alive(reg_h.get("pid")))
        if scope in wont and not (alive and held_ls):
            fails, meta = wont[scope]
            if meta.get("guarded"):
                continue
            health, why = "wontstart", scrub("%d failed starts in a row — %s" % (len(fails), _scalar((fails[0].get("why") if fails else None) or "refused")))
        elif not alive:
            continue
        else:
            deaf_w = next((w for w in (_deaf_public(p, l) for p, l in held_ls) if w), None)
            ctx_tok, reg_r = (skipperlib.context_of(sess) if sess else None), (skipperlib.registry_of(sess) if sess else None)
            idle_s = (at - float(reg_r.get("statusUpdatedAt") or reg_r.get("updatedAt") or 0) / 1000.0) if reg_r and reg_r.get("status") == "idle" else 0
            health, why = ("deaf", scrub(_scalar(deaf_w))) if deaf_w else (
                ("context", "%dk tokens — rotates at its first quiet pass" % (ctx_tok // 1000)) if ctx_tok is not None and ctx_tok >= skipperlib.ROTATE_CONTEXT else
                ("quiet", "idle %dm" % int(idle_s // 60)) if idle_s >= skipperlib.QUIET_FOR else ("live", ""))
        if sess:
            seen_sess.add(sess)
        ttl_m = max(1, int(leaselib.TTL // 60))
        if alive and held_ls:
            exp = max(float(l.get("until") or (float(l.get("renewed") or l.get("since") or at) + leaselib.TTL)) for _, l in held_ls)
            lease_v, gen = [max(0, min(ttl_m, int(round((exp - at) / 60.0)))), ttl_m], max(int(l.get("gen") or 0) for _, l in held_ls)
        else:
            lease_v, gen = None, max([int((rec or {}).get("gen") or 0)] + [int(l.get("gen") or 0) for _, l in ls])
        started = float(rec["started"]) if rec and isinstance(rec.get("started"), (int, float)) else None
        ctx_tok = skipperlib.context_of(sess) if alive and sess else None
        if alive and started:
            am = max(0, int((at - started) // 60))
            age_s = ("%dh %02dm" % (am // 60, am % 60)) if am >= 60 else ("%dm" % am)
            age_h, ctx_v = round(max(0.0, (at - started) / 3600.0), 2), [int(round((ctx_tok or 0) / 1000.0)), rot_k]
        else:
            age_s, age_h, ctx_v = "—", 0, None
        try:
            smode = helmlib.task_mode(ls[0][0] if ls else "", "", anchor)[0]
        except Exception:   # noqa: BLE001
            smode = "default"
        smode = "auto" if smode == "default" else (smode if smode in ("ask", "auto", "dnd", "yolo") else "auto")
        ships_out, asks_out, raw_upd = [], [], []
        for l_ln in skipperlib.starts(scope, here)[-8:]:
            ev_t, ev_n = l_ln.get("t"), l_ln.get("event")
            if isinstance(ev_t, (int, float)) and ev_n in ("launched", "took", "refused", "failed", "stopped"):
                raw_upd.append((float(ev_t), "%s%s" % (ev_n, (": " + str(l_ln["why"])) if l_ln.get("why") else "")))
        for pid, _ in ls:
            s = ship_by_id.get(pid)
            if not s or s.get("guarded"):
                continue
            bars = s.get("tasks") or []
            act = next((b for b in bars if b.get("status") in ("running", "blocked", "waiting", "relayed")), None)
            summ = ("%s %s · " % (act["id"], act["status"]) if act else "") + "%d/%d built" % (sum(1 for b in bars if b.get("status") in helmlib.BUILT), len(bars))
            ships_out.append([s["id"], _scalar(s.get("topic") or s["id"]), _scalar(summ)])
            for t in bars:
                for a in (() if t.get("status") in helmlib.ENDED else (t.get("asks") or ())):
                    ref = str(a.get("ref") or "") if a.get("open") else ""
                    base = card_asks.get((pid, ref)) if ref else None
                    rel, _, item = ref.rpartition("#")
                    repo = (base or {}).get("repo") or repo_name(s.get("repo")) or anchor
                    if not base or _repo_fenced(repo, common, conf, t.get("repo") or s.get("repo"), reg=reg):
                        continue
                    branch = base.get("branch") or t.get("branch") or ""
                    p_row = poll_by_key.get(ask_key(repo, branch, rel, item)) if branch else poll_by_item.get((repo, rel, item))
                    ac = dict(base, rel=rel, item=item, repo=repo, branch=branch or (p_row or {}).get("branch") or "")
                    for src in (p_row or {}, _ship_doc_fields(ac) if not p_row and ac["branch"] else {}):
                        ac.update({f: v for f, v in src.items() if v not in (None, "", []) and not ac.get(f)})
                    ac["key"] = ask_key(repo, ac["branch"], rel, item) if (ac["branch"] and rel and item) else (base.get("key") or card_key(base))
                    ac["doc"] = ("%s@%s:%s" % (repo, ac["branch"], rel)) if (ac["branch"] and rel and item) else (ac["key"].rpartition("#")[0] or ac["key"])
                    if ac["key"] in seen_asks:
                        continue
                    seen_asks.add(ac["key"])
                    esc_f = bool(a.get("escalated")) or base.get("column") in own_cols
                    asks_out.append({
                        "key": ac["key"], "doc": ac["doc"], "item": item or "D1", "repo": repo, "branch": ac["branch"], "rel": rel,
                        "answerable": bool(ACTION_KEY_RE.match(ac["key"])),
                        "doc_title": _scalar(ac.get("doc_title") or rel or ac.get("title") or item), "title": _scalar(ac.get("title") or item),
                        "ship_id": s["id"], "ship": _scalar(s.get("topic") or s["id"]), "task": str(t.get("id") or ""),
                        "status": "escalated to you" if esc_f else "relayed", "opened": a.get("relayed_at") or a.get("opened") or ac.get("updated"),
                        **{f: ac[f] for f in SKIPPER_ASK_COPY if ac.get(f) not in (None, "", [])}})
            # the raw log, read through the public copy: an event of a task the copy guarded (its id salted, so absent
            # here) or of a guarded or fenced repo never reaches the page (K6; S6's landing review)
            open_ids = {str(b.get("id")) for b in bars if b.get("id") and not b.get("guarded")}
            for ev in helmlib.events(pid)[-12:]:
                et = ev.get("t")
                if not isinstance(et, (int, float)) or ev.get("lease") == "renewed":
                    continue
                if ev.get("task") and str(ev["task"]) not in open_ids:
                    continue
                if ev.get("repo") and (helmlib.guarded(ev["repo"]) or _repo_fenced(repo_name(ev["repo"]), common, conf, ev["repo"], reg=reg)):
                    continue
                msg = ("%s %s" % (pid, ev["lease"])) if ev.get("lease") else ("answered %s %s" % (ev.get("task") or pid, ev["answered"])) if ev.get("answered") else \
                    ("escalated %s to you" % ev["ask"]) if (ev.get("escalated") and ev.get("ask")) else ("relayed %s (%s)" % (ev["ask"], ev.get("task") or pid)) if ev.get("ask") else \
                    ("%s %s: %s" % (pid, ev.get("task") or "", ev["progress"])) if ev.get("progress") else ""
                if msg:
                    raw_upd.append((float(et), msg))
        raw_upd.sort(key=lambda x: -x[0])
        acc = Path(str((rec or {}).get("account") or "")).name.lstrip(".") if (alive or rec) else ""
        out.append({"id": _scalar(scope), "scope": _scalar(scope), "host": _scalar((rec or {}).get("host") or here), "login": _scalar(acc or "—"),
                    "model": _fmt_model(skipperlib.MODEL), "mode": smode, "typed": False, "lease": lease_v, "gen": gen,
                    "health": health, "why": why, "ctx": ctx_v, "age": age_s, "age_h": age_h,
                    "session": sess if alive and sess else None, "ships": ships_out, "asks": asks_out,
                    "updates": [[_stamp(u_t, at, tz), scrub(_scalar(u_s))] for u_t, u_s in raw_upd[:10] if u_s]})
    for st in skippers:
        sid = (st.get("manager") or {}).get("session")
        if not sid or sid in seen_sess or st.get("guarded") or (st.get("repo") and _repo_fenced(repo_name(st["repo"]), common, conf, st["repo"], reg=reg)):
            continue
        reg_r = skipperlib.registry_of(sid)
        cwd_s, st_tasks = str((reg_r or {}).get("cwd") or ""), st.get("tasks") or []
        if not (reg_r and skipperlib.pid_alive(reg_r.get("pid"))) or (cwd_s and _repo_fenced(_repo_of_cwd(cwd_s) or Path(cwd_s).name, common, conf, cwd_s, reg=reg)):
            continue
        if any(t.get("guarded") or (t.get("repo") and _repo_fenced(repo_name(t["repo"]), common, conf, t["repo"], reg=reg)) for t in st_tasks):
            continue
        if conf and not (st.get("repo") or cwd_s or any(t.get("repo") for t in st_tasks)):
            continue
        seen_sess.add(sid)
        ctx_tok = skipperlib.context_of(sid)
        idle_s = (at - float(reg_r.get("statusUpdatedAt") or reg_r.get("updatedAt") or 0) / 1000.0) if reg_r.get("status") == "idle" else 0
        health = "context" if (ctx_tok or 0) >= skipperlib.ROTATE_CONTEXT else "quiet" if idle_s >= skipperlib.QUIET_FOR else "live"
        why = ("%dk tokens" % ((ctx_tok or 0) // 1000)) if health == "context" else ("idle %dm" % int(idle_s // 60) if health == "quiet" else "")
        # by each task's last word: the record keeps them in the order they were made
        upd = [[_stamp(t.get("updated") or at, at, tz), scrub(_scalar("%s: %s" % (t.get("title") or t["id"], t.get("progress") or t.get("status"))))]
               for t in sorted((t for t in st_tasks if not t.get("guarded")), key=lambda t: -float(t.get("updated") or 0))[:8]]
        out.append({"id": "typed:" + _scalar(sid), "scope": _scalar(reg_r.get("name") or st.get("topic") or sid[:8]), "host": here, "login": "—",
                    "model": _fmt_model(skipperlib.MODEL), "mode": "auto", "typed": True, "lease": None, "gen": 0,
                    "health": health, "why": why, "ctx": [int(round(ctx_tok / 1000.0)), rot_k] if ctx_tok is not None else None,
                    "age": "—", "age_h": 0, "session": sid, "ships": [], "asks": [], "updates": upd})
    out.sort(key=lambda k: (SKIPPER_ORDER.get(k["health"], 9), k["scope"], k.get("id") or ""))
    return out


# report-truth (2026-11-25): the Reports days read their own records only (the board's action log, plan.json ships), and
# work moved on: answers come from the Course page, GitHub, chat relays and the modes' takes, steps are dispatched from a
# doc's Action plan, and plan.json holds skipper records alone, so Decided read 1-8 a day, Finished and Spend 0 all week
# (the owner, 2026-11-25: "numbers in daily reports are not trustworthy"). Three readers of the records the work leaves
# wherever it ran: every answer written into a doc in git (any branch), every step a Course doc stamps done, and
# plumb's usage CSVs for spend. Each goes through the doc ships' fence, as K6 asks of anything on the board.
ANSWER_GLOB = "docs/*.md"   # git's pathspec: `*` crosses `/`, so docs/record/ and docs/<topic>/ are in
_TAKEN_YOLO = re.compile(r"^\s*Taken unattended \([^)]*'s yolo\b")
_TAKEN_DND = re.compile(r"^\s*Taken unattended \([^)]*'s dnd\b")
_TAKEN_ANY = re.compile(r"^\s*Taken unattended \(")
# a builder's own words on a plain letter: ask's RELAYED_PICK (`B — session <id>`) and a session's "taken by the session"
_SESSION_MARK = re.compile(r"— session \S+|\btaken by the session\b", re.I)
CONFIDENTIAL_LABEL = "(confidential"   # usage-report's fenced project labels: (confidential), (confidential host)
SPEND_HIDDEN = "confidential"          # the Reports' key for spend whose names stay home


# a commit's answers' cache key prefix: bumped whenever a cached row's fields mean something new (v8: marked sets read with pick_mode)
ANSWER_KEY = "v8:"


def _answers_cache():
    return Path(os.environ.get("PLAN_CACHE_DIR") or Path(os.environ.get("HOME") or Path.home()) / "Library/Caches/plan") / "answers.json"


def _answer_who(k, ans):
    """Who gave an answer, by keel's own shapes: a yolo or dnd take is that mode's, any other unattended take or a
    relay keel calls someone else's (taken_answer) is auto's, the rest the owner's (a tap, a chat relay, typed words)."""
    if _TAKEN_YOLO.match(ans):
        return "yolo"
    if _TAKEN_DND.match(ans):
        return "dnd"
    try:
        other = bool(_TAKEN_ANY.match(ans) or (hasattr(k, "taken_answer") and k.taken_answer(ans)))
    except Exception:   # cq: broad-except an unreadable source reads as the owner's
        other = False
    return "auto" if other else "you"


_CANON_PICK_RE = re.compile(r"^(?:none|[A-Z](?: \+ [A-Z])*)$")
_LEADING_PICK_RE = re.compile(r"^(none|[A-Z](?:\s*\+\s*[A-Z])*)(?:$|\s*[—:.(])")


def _canon_pick(x):
    """Whether x is a canonical letter or set pick ('A', 'A + C', 'none')."""
    s = str(x or "")
    if s == "none":
        return True
    if not _CANON_PICK_RE.fullmatch(s):
        return False
    parts = s.split(" + ")
    return len(parts) == len(set(parts))


def _leading_pick(text, fallback):
    """Extract a leading canonical letter or set ('A', 'A + C', 'none') from a board action or attention relay."""
    m = _LEADING_PICK_RE.match(text)
    if not m:
        return fallback
    head = m.group(1)
    if head == "none":
        return "none"
    parts = [p.strip() for p in head.split("+")]
    if len(parts) != len(set(parts)):
        return fallback
    return " + ".join(sorted(parts))


def _answer_pick(k, ans, options, shape=None, mode=None, judged=None):
    """The pick keel reads: the answer as written (never its squashed copy), the item's shape, pick_mode and judged grants
    (intake's judged line under an owner's `B - <words>`, keel-letter-condition), as keel's item_pick_of."""
    try:
        if not hasattr(k, "pick_of"):
            cls, val = None, None
        elif judged:   # only where parse found a judged line: a keel too old to write one is never handed the keyword
            cls, val = k.pick_of(ans, options, shape, mode, judged=judged)
        elif mode is not None:
            cls, val = k.pick_of(ans, options, shape, mode)
        else:
            cls, val = k.pick_of(ans, options, shape)
    except Exception:   # cq: broad-except an answer keel cannot read is words
        cls, val = None, None
    return val if cls in ("letter", "set") and val else "recommended" if cls == "recommended" else "words"


def _doc_answers(k, text):
    """{item id: (answer squashed, title, options, answer as written, shape, pick_mode, judged)} of a doc's answered items,
    keel's parse."""
    if not text:
        return {}
    try:
        _, items, _ = k.parse(text)
    except Exception:   # cq: broad-except a doc keel cannot parse answers nothing
        return {}
    return {it["id"]: (" ".join(str(it.get("answer") or "").split()), str(it.get("title") or ""), list(it.get("options") or ()),
                       str(it.get("answer") or ""), it.get("shape"), it.get("pick_mode"), it.get("judged"))
            for it in items if str(it.get("answer") or "").strip()}


def _counted_doc(rel):
    """Whether a doc's D-items are decisions the Reports count: never a template's or a test's (helmlib.not_an_ask), as
    the ask poll reads them; a brief under docs/handoff/ copies its doc's items, so only its own Redesign? item counts."""
    return not (hasattr(helmlib, "not_an_ask") and helmlib.not_an_ask(rel))


def _counted_item(rel, title):
    return not rel.startswith("docs/handoff/") or bool(re.match(r"\s*Redesign\?", str(title or "")))


def _doc_held(k, text):
    """[[item, answer squashed]] of a doc's answered items, keel's parse."""
    try:
        _, items, _ = k.parse(text) if text else (None, [], None)
    except Exception:   # cq: broad-except a doc keel cannot parse holds nothing
        return []
    return sorted([it["id"], " ".join(str(it.get("answer") or "").split())] for it in items if str(it.get("answer") or "").strip())


NO_BLOB = re.compile(r"^0+$")


def _blob_held(top, blob, k, cache, used):
    """A blob's answered items, cached by its id (a blob never changes); None when git would not say, never cached."""
    if NO_BLOB.match(blob):
        return []
    key = "b7:" + blob
    if key not in cache:
        try:
            r = subprocess.run(["git", "-C", str(top), "cat-file", "blob", blob], capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=20)
        except (OSError, subprocess.SubprocessError):
            return None
        if r.returncode != 0:
            return None
        cache[key] = _doc_held(k, r.stdout)
    used[key] = cache[key]
    return cache[key]


KEEP_S = 5   # how often a long parse of the answers is written down


class _AnswerWalk:
    """One git_answers pass's progress. keep(): the parses so far, written at most every KEEP_S (NOW: whatever the time), so
    a pass cut short goes on from there. unsure: each read git would not answer, for a caller that must know."""

    def __init__(self, cache, seen, unsure=None):
        self.cache, self.seen, self.unsure = cache, seen, [] if unsure is None else unsure
        self.n, self.at = len(cache), time.monotonic()

    def keep(self, now=False):
        if len(self.cache) == self.n or not (now or time.monotonic() - self.at >= KEEP_S):   # nothing new to keep, or too soon
            return
        try:
            _write(_answers_cache(), json.dumps(dict(self.cache, _seen=self.seen or [], _seen_v=SEEN_KEY)))
        except OSError:
            pass   # cq: silent-handler the next keep, or the pass's end, writes them
        self.n, self.at = len(self.cache), time.monotonic()


def _docs_first_held(top, rels, cache, used, walk):
    """{rel: {(item, answer squashed): ([author times of the commits that brought it in], [of those that took it out])}}
    over each doc's whole history on every ref, no --since, in one log per checkout: an answer a curated landing re-adds
    was made at its branch commit, before the landing. A commit brings an answer in where its parent's copy lacked it:
    a rebased commit keeps its old author time and only carries what its new base held, so holding alone dates nothing.
    Each path's own history only: `--follow` walks one lineage and guesses copies, so it missed a branch's commits and
    read other docs (a probe, 2026-11-26); a doc moved before the window keeps its window time. Each copy's items are
    cached by its blob id, never a read git would not answer. The paths go by stdin: a command line is read by every
    login of the host, and a confidential scope's report reads its docs here too. {} when git will not read."""
    try:
        r = subprocess.run(["git", "-C", str(top), "-c", "core.quotepath=off", "log", "--exclude=refs/stash", "--all",
                            "--no-renames", "--no-abbrev", "--format=%x01%at", "--raw", "--stdin"],
                           input="--\n" + "".join(x + "\n" for x in sorted(rels)),
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    except (OSError, subprocess.SubprocessError):
        walk.unsure.append("history")
        return {}
    if r.returncode:
        walk.unsure.append("history")
    k, out = _keel(), {}
    for block in r.stdout.split("\x01")[1:]:
        lines = [ln for ln in block.splitlines() if ln.strip()]
        try:
            ts = float(lines[0]) if lines else None
        except ValueError:
            continue
        for raw in lines[1:]:
            meta, _, path = raw.partition("\t")
            fields = meta.split()
            if len(fields) < 5 or path not in rels:
                continue
            old, new = _blob_held(top, fields[2], k, cache, used), _blob_held(top, fields[3], k, cache, used)
            walk.keep()
            if old is None or new is None:   # git would not say: this commit dates nothing this pass
                walk.unsure.append("blob")
                continue
            old, new = {tuple(x) for x in old}, {tuple(x) for x in new}
            for ia in new - old:
                out.setdefault(path, {}).setdefault(ia, ([], []))[0].append(ts)
            for ia in (old - new if not NO_BLOB.match(fields[3]) else ()):   # a doc moved or deleted takes nothing out
                out.setdefault(path, {}).setdefault(ia, ([], []))[1].append(ts)
    return out


def _new_answers(k, new, old):
    """[[item, answer, title, who, pick]] of a commit's answers that are decisions: an item the parent held no answer
    for, or whose pick changed. An edit that keeps the pick (a note under the box, a relay restated as its letter, a
    typo) is no new decision."""
    out = []
    for i, (a, t, o, raw, shape, *rest) in sorted(new.items()):
        mode, judged = (list(rest) + [None, None])[:2]
        pk = _answer_pick(k, raw, o, shape, mode, judged)
        if i in old and _answer_pick(k, old[i][3], old[i][2], old[i][4], old[i][5] if len(old[i]) > 5 else None,
                                     old[i][6] if len(old[i]) > 6 else None) == pk:
            continue
        out.append([i, a, t, _answer_who(k, a), pk])
    return out


def _window_answers(k, name, top, since, fence, cache, used, first, held_in, walk):
    """Fold one checkout's answers in the commits since SINCE into FIRST; False when the fence tore."""
    # no -G: keel's D10 shape types the answer below an unchanged `➤ Answer:` line, which a pickaxe never lists; the
    # per-commit cache keeps the cost to one parse pair per commit and doc. -M follows a doc's move, so a doc filed
    # into docs/record/ is diffed against its old path
    try:
        r = subprocess.run(["git", "-C", str(top), "-c", "core.quotepath=off", "log", "--exclude=refs/stash", "--all", "-M",
                            "--since=@%d" % int(since), "--format=%x01%H %at %P%x02%B%x03", "--name-status",
                            "--", ANSWER_GLOB], capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=60)
    except (OSError, subprocess.SubprocessError):
        walk.unsure.append("log")
        return True
    if r.returncode:
        walk.unsure.append("log")
    for block in r.stdout.split("\x01")[1:]:
        head, _, rest = block.partition("\x02")
        body, _, rest = rest.partition("\x03")
        lines = [ln for ln in rest.splitlines() if ln.strip()]
        sha, ts_s, *parents = head.split()
        if not lines or not sha:
            continue
        # auto only on a positive mark: a page Save another viewer made (keel's plumbed_by_other). An agent trailer
        # alone marks nothing: sessions commit the owner's Saves and chat answers under one, and /finish re-commits
        # every branch commit under its own. A merge lists no files in this log, so its own change is never read
        agent = bool(hasattr(k, "plumbed_by_other") and k.plumbed_by_other(body))
        for st_line in lines:
            parts = st_line.split("\t")
            status = parts[0][:1]
            # a doc added in this commit counts what it holds (a curated landing's one commit; an answer held earlier
            # on any ref keeps that time), a deleted one nothing
            if status not in ("M", "R", "A") or len(parts) < 2:
                continue
            rel, old_rel = parts[-1], (parts[1] if status != "A" else None)
            if fence.source_hidden(Path(top) / rel):
                if fence.torn:
                    return False
                continue
            if not _counted_doc(rel):
                continue
            key = ANSWER_KEY + "%s:%s:%s:%s" % (name, top, sha, rel)
            if key not in cache:
                new, old = _git_show(top, sha, rel), (_git_show(top, sha + "^", old_rel) if old_rel else "")
                if new is None or old is None:   # git would not say: no answers this pass, and none cached for good
                    walk.unsure.append("show")
                    continue
                cache[key] = [[i, a, t, "auto" if who == "you" and (agent or _SESSION_MARK.search(a)) else who, pk]
                              for i, a, t, who, pk in _new_answers(k, _doc_answers(k, new), _doc_answers(k, old))]
                walk.keep()
            used[key] = cache[key]
            for item, ans, title, who, pick in cache[key]:
                if not _counted_item(rel, title):
                    continue
                ts = float(ts_s or 0)
                k_a = (name, rel, item, ans)
                if k_a not in first or ts < first[k_a][0]:
                    first[k_a] = (ts, who, name, rel, item, title, pick, ans, str(top))
                    held_in.setdefault(name, set()).add(rel)
    return True


TOMB_S = 60 * 86400   # how long an answer made before the window is remembered: its branch may land weeks later
SEEN_KEY = "s2:"   # the remembered rows' shape and meaning: bumped with ANSWER_KEY's rules, a mismatch forgets them all


def _replay_seen(seen_before, since, fence, open_tops, first, gone):
    """Fold the answers a pass before saw, at their first time, into FIRST, and those before SINCE (TOMB_S back) into
    GONE {key: (its time, row)}: a curated landing re-adds them once their branch is pruned, when no ref holds the branch
    commit any more. A row is judged by the checkout it was read from: one since guarded, or no longer open, shows
    nothing, though a sibling of its name stays open. False when the fence tore."""
    for row in (seen_before if isinstance(seen_before, list) else ()):
        try:
            ts, who, name, rel, item, title, pick, ans, top = (list(row) + [None])[:9] if len(row) == 8 else row
            ts = float(ts)
        except (TypeError, ValueError):
            continue
        k_a = (name, rel, item, ans)
        if since - TOMB_S <= ts < since and ts < gone.get(k_a, (float("inf"),))[0]:
            gone[k_a] = (ts, (ts, who, name, rel, item, title, pick, ans, top))
        tops = [str(t) for t in open_tops.get(name) or ()]
        # a row from before the checkout was kept (8 fields) is trusted only where the name has one checkout
        home = top if top is not None else (tops[0] if len(tops) == 1 else None)
        if (ts < since or not _counted_doc(rel) or not _counted_item(rel, title) or home not in tops
                or fence.source_hidden(Path(home) / rel)):
            if fence.torn:
                return False
            continue
        if k_a not in first or ts < first[k_a][0]:
            first[k_a] = (ts, who, name, rel, item, title, pick, ans, home)
    return True


def _redate(since, open_tops, held_in, cache, used, first, gone, walk):
    """Date each answer by the first commit on any ref of any checkout of its name that brought it in after the newest
    that took it out; drop one so dated before SINCE, or one GONE holds (made before the window, seen by a pass before)
    that no commit took out since: a curated landing re-adds the branch's answers in one commit, and the window's log
    alone would date them at the landing, while an answer cleared and given again is the later one. Each answer dropped
    goes into GONE, so a landing seen after its branch is pruned stays a copy."""
    for name, rels in sorted(held_in.items()):
        moves = {}
        for top in open_tops.get(name) or ():
            for rel, got in _docs_first_held(top, rels, cache, used, walk).items():
                for ia, (ins, outs) in got.items():
                    m = moves.setdefault((rel, ia), ([], []))
                    m[0].extend(ins)
                    m[1].extend(outs)
        for k_a in [k_a for k_a in first if k_a[0] == name and k_a[1] in rels]:
            t = first[k_a][0]
            ins, outs = moves.get((k_a[1], (k_a[2], k_a[3])), ((), ()))
            cut = max([x for x in outs if x <= t], default=float("-inf"))   # a reopen in the re-give's second still cuts
            if k_a in gone and cut <= gone[k_a][0]:
                del first[k_a]
                continue
            ts0 = min([x for x in ins if cut < x < t], default=None)
            if ts0 is None:
                continue
            if ts0 < since:
                gone[k_a] = (ts0, (ts0,) + first[k_a][1:])
                del first[k_a]
            else:
                first[k_a] = (ts0,) + first[k_a][1:]


def _open_tops():
    """{repo name: [checkout]} of this Mac's unguarded checkouts: every checkout of a name, since a private repo and its
    twin can share one."""
    out = {}
    for name, tops in sorted(helmlib.repo_tops().items()):
        if helmlib.guarded(name):
            continue
        for top in tops:
            if not helmlib.guarded(str(top)):
                out.setdefault(name, []).append(top)
    return out


def git_answers(since, fence, tops=None, unsure=None):
    """[(ts, who, repo, rel, item, title, pick, answer)]: each answer written into a doc in the commits since SINCE on any
    branch of this Mac's unguarded checkouts, at the first time any ref held it, the earliest copy of an answer only (a
    rebase or a landing repeats it). A commit's answers are cached by its sha (a commit never changes), and the cache
    is written as it grows (_AnswerWalk), so a pass cut short keeps what it parsed; nothing when keel is absent or the fence
    cannot judge. An answer once seen is kept, at its earliest time, while that time is in the window: a branch whose
    commits left every ref would otherwise date it at the landing, or lose it. TOPS: _open_tops' shape, the checkouts a
    confidential scope's own reader judged its own (scope_reports), read in its folder under its fence. UNSURE: a list that
    gets a word for each read git would not answer; the rows are then what the rest held."""
    k = _keel()
    if k is None or not hasattr(k, "parse") or fence.torn or fence.blind:
        return []
    try:
        cache = json.loads(_answers_cache().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    seen_before = cache.pop("_seen", None) if isinstance(cache, dict) else None
    if isinstance(cache, dict) and cache.pop("_seen_v", SEEN_KEY) != SEEN_KEY:   # rows of an older rule: none replayed
        seen_before = None
    if not isinstance(cache, dict):
        cache = {}
    used, first, open_tops, held_in, gone = {}, {}, _open_tops() if tops is None else tops, {}, {}
    walk = _AnswerWalk(cache, seen_before, unsure)
    for name, held in sorted(open_tops.items()):
        for top in held:
            if not _window_answers(k, name, top, since, fence, cache, used, first, held_in, walk):
                return []
            walk.keep(now=True)   # a render the board's timeout cuts keeps every parse so far
    if not _replay_seen(seen_before, since, fence, open_tops, first, gone):
        return []
    _redate(since, open_tops, held_in, cache, used, first, gone, walk)
    kept = sorted(gone.values(), key=lambda g: (g[0], [str(x) for x in g[1]]))   # a kept row's checkout may be None
    used["_seen"] = [list(v) for v in sorted(first.values())] + [list(r) for _, r in kept if r[0] >= since - TOMB_S]
    used["_seen_v"] = SEEN_KEY
    try:   # only the keys this pass read, the answers in the window and TOMB_S's before it: never every answer ever made
        _write(_answers_cache(), json.dumps(used))
    except OSError:
        pass
    return [(ts, who, name, rel, item, fence.scrub(title), pick, fence.scrub(ans))
            for ts, who, name, rel, item, title, pick, ans, _top in sorted(first.values())]


def _git_show(top, rev, rel):
    """A file's text at REV: "" when the path is absent there, None when git would not say (a timeout, an error), which
    a caller never caches: a commit's sha keys its answers for good. REV and REL go by stdin (_docs_first_held)."""
    if "\n" in rel:
        return None
    try:
        r = subprocess.run(["git", "-C", str(top), "cat-file", "--batch"], input=("%s^{tree}\n%s:%s\n" % (rev, rev, rel)).encode("utf-8", "surrogateescape"),
                           capture_output=True, timeout=20)
        head, _, rest = r.stdout.partition(b"\n")
        if r.returncode or b" tree " not in head:   # absent at REV only when its tree reads
            return None
        said, _, body = rest[int(head.split()[-1]) + 1:].partition(b"\n")
        if said.endswith(b" missing"):
            return ""
        # as text mode reads it: any line end is one newline
        return body[:int(said.split()[-1])].decode("utf-8", "replace").replace("\r\n", "\n").replace("\r", "\n") if b" blob " in said else None
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return None


def doc_records(since, fence, covered=(), tops=None):
    """day_ships.doc_record of each Course doc with an Action plan on this Mac's unguarded checkouts whose file changed
    since SINCE; never a doc a plan.json ship names (COVERED, as doc_ships): that ship's own tasks count it. TOPS: as
    git_answers takes them."""
    k = _keel()
    if k is None or not hasattr(k, "keel_parse") or fence.torn or fence.blind:
        return []
    keys, spelt = _covered_keys(covered)
    out, seen = [], set()
    for name, held in sorted((_open_tops() if tops is None else tops).items()):
        for top in held:
            for pat in DOC_SHIP_GLOBS:
                for f in sorted(Path(top).glob(pat)):
                    rel = f.relative_to(top).as_posix()
                    try:
                        if (name, rel) in seen or _doc_covered(name, rel, keys, spelt) or f.stat().st_mtime < since:
                            continue
                    except OSError:
                        continue
                    seen.add((name, rel))
                    if fence.source_hidden(f):
                        if fence.torn:
                            return []
                        continue
                    try:
                        text = f.read_text(encoding="utf-8", errors="replace")
                        title = k.title_of(text, rel)
                        # doc_ships' scrubbed id and name: a scope word in a name or path stays home
                        rec = day_ships.doc_record(k.keel_parse(text.splitlines()), title, text, fence.scrub("doc:%s:%s" % (name, rel)),
                                                   fence.scrub(re.sub(r"\s+[—–(].*$", "", title).strip() or rel), name, rel, _board_noon, fence.scrub)
                    except Exception:   # cq: broad-except a doc that will not parse costs itself
                        continue
                    if rec:
                        out.append(rec)
    return out


def doc_steps_done(since, fence, covered=(), records=None):
    """([(ts, ship id, ship name, step id, title)], {ship id: (name, last done ts)} of the docs every step of which is
    done): the steps the Course docs stamp done (`status: done <date> …`) since SINCE, each at noon of its stamp's day (a
    stamp holds the date alone). RECORDS: doc_records' answer, where the caller holds it."""
    out, whole = [], {}
    for r in doc_records(since, fence, covered) if records is None else records:
        stamps = [s["stamp"] for s in r["steps"]]
        out += [(s["stamp"], r["sid"], r["name"], s["id"], s["title"]) for s in r["steps"] if s["stamp"] is not None and s["stamp"] >= since]
        if all(d is not None for d in stamps):
            whole[r["sid"]] = (r["name"], max(stamps))
    return out, whole


def _board_noon(text):
    """Noon, in the board's zone (the zone its windows are cut in), of the date a step's stamp holds (a stamp holds the
    date alone); None for no date."""
    m = _DATE_RE.search(str(text or ""))
    if not m:
        return None
    try:
        d = dt.datetime.strptime(m.group(1), "%Y-%m-%d")
    except ValueError:
        return None
    return d.replace(hour=12, tzinfo=_tz_info()).timestamp()


def usage_spend(first_day, last_day, fence, at=None, live_from=""):
    """([(ts, repo or None, branch, list cost)], the newest day collected) of plumb's usage rows (this Mac's, and every host that pushes its CSVs here) from
    FIRST_DAY to LAST_DAY, each at its last call's time; a confidential, guarded or fenced project's row with no repo
    or branch (None), its cost kept. usage-report collects a Mac's day after it ends; this Mac's days since are priced
    live (_usage_live), none before LIVE_FROM, so only a day neither holds is not yet counted. None
    when the usage data does not read (the Reports fall back to the ships' own costs)."""
    p = helmlib.peer("usage-report")
    if not p or fence.torn or fence.blind:
        return None
    try:
        import importlib.util
        from importlib.machinery import SourceFileLoader
        spec = importlib.util.spec_from_loader("usage_report_reports", SourceFileLoader("usage_report_reports", str(p)))
        ur = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ur)   # cq: path-load plumb's usage-report is a peer script, no package
        rows = ur.load_rows({"data": ur.data_dir()}, first_day, last_day)
        here = str(ur.this_host() or "").casefold()
    except (Exception, SystemExit):   # cq: broad-except no usage data is no spend reading (load_config may sys.exit)
        return None
    if not rows:   # a host that collects nothing (no plumb tick here): the ships' own costs, as before
        return None
    # judged per host: collect writes this Mac's CSV for today at its first tick after midnight, partial all day, and
    # a node pushes its today hourly. So this Mac's newest CSV day is priced live, inclusive, in place of its CSV rows,
    # and a day past what this Mac holds is pending: another host's newer file never stands for this Mac's day
    own = [str(r.get("day") or "") for r in rows if str(r.get("host") or "").casefold() == here]
    own_last = max(own, default="")
    start = max(own_last or first_day, live_from)   # a finished ship's weeks come from the CSVs alone: a live read of them outlasts the pass
    live = _usage_live(ur, start, at)
    if live is not None:   # this Mac's days from START, priced from its transcripts: counted so far
        # the CSV and the live read price the same transcripts, so per (day, session) the larger is never
        # an undercount: a render that reads fewer transcripts than collect did keeps the CSV's rows, never $0
        def mine(r):
            return str(r.get("host") or "").casefold() == here and str(r.get("day") or "") >= start

        def gkey(r):   # per session-day: a session's early calls move from branch "" to the claude/* branch it names later
            return tuple(str(r.get(f) or "") for f in ("day", "session"))
        csv_g, live_g = {}, {}
        for r in rows:
            if mine(r):
                csv_g.setdefault(gkey(r), []).append(r)
        for r in live[0]:
            live_g.setdefault(gkey(r), []).append(r)

        def cost(rs):
            return sum(float(r.get("cost") or 0) for r in rs)
        keep = []
        for g in sorted(set(csv_g) | set(live_g)):
            c, lv = csv_g.get(g, []), live_g.get(g, [])
            keep += lv if cost(lv) >= cost(c) else c
        rows = [r for r in rows if not mine(r)] + keep
        last_day = live[1]
    elif own_last:   # no live read: this Mac's newest CSV day may be partial, so only the days before it count as whole
        last_day = (dt.date.fromisoformat(own_last) - dt.timedelta(days=1)).isoformat()
    else:   # nothing of this Mac's and no live read: another host's newer file never stands for this Mac's day
        last_day = ""
    # another host's newest CSV day is partial too unless it collects hourly (a node's export, `.collected-hour`): a Mac
    # collects at its first tick after midnight, so its newest file holds minutes, and the 07:00 window of the day
    # before it needs that file's 00:00-07:00 tail. A host still collecting (its newest day today or yesterday) caps the
    # whole days two before its newest; a window past that reads pending, never a final undercount. A host that stopped
    # caps nothing. Each host is judged alone, its days by usage-report's own names (a Finder duplicate is no day).
    if last_day:
        today = dt.datetime.fromtimestamp(time.time() if at is None else at, _tz_info()).date()
        try:
            hdirs = list(Path(ur.data_dir()).iterdir())
        except OSError:   # an unreadable data folder judges this Mac's days alone, as before
            hdirs = []
        for hdir in hdirs:
            try:
                if hdir.name.casefold() == here or not hdir.is_dir() or (hdir / ".collected-hour").exists():
                    continue
                newest = max(ur.day_stems(hdir), default="")
                if newest and dt.date.fromisoformat(newest) >= today - dt.timedelta(days=1):
                    last_day = min(last_day, (dt.date.fromisoformat(newest) - dt.timedelta(days=2)).isoformat())
            except (OSError, ValueError):   # a host folder that will not read caps nothing
                continue
    out, tops = [], helmlib.repo_tops()
    for r in rows:
        proj = str(r.get("project") or "")
        path = ur.project_path(proj) if proj and not proj.startswith("(") else None
        # a worktree's row names its checkout's repo (repo_name folds .claude/worktrees/<w>), a session's scratch folder the checkout
        # its folder name encodes (_scratch_repo), never the topic folder
        name = (_scratch_repo(path) or _checkout_of(path, tops) or repo_name(path) or Path(path).name) if path else ""
        # judged on the row's own folder and on every checkout of the repo it is credited to (a scratch folder's included)
        hidden = proj.startswith(CONFIDENTIAL_LABEL) or bool(path and (helmlib.guarded(name) or helmlib.guarded(str(path))
                                                                         or fence.source_hidden(path)
                                                                         or any(fence.source_hidden(t) for t in tops.get(name) or ())))
        if fence.torn:
            return None
        try:
            ts = dt.datetime.fromisoformat(str(r.get("last") or r.get("first") or "").replace("Z", "+00:00")).timestamp()
        except ValueError:
            continue
        # a fenced row keeps its cost and loses its names, as plumb's push keeps it: the day still adds up; a folder that
        # is no checkout here (a suite's temp project, a probe's) is a loose run, never a repo line of its own
        if not hidden and name not in tops:
            name = ""
        out.append((ts, None if hidden else name, "" if hidden else str(r.get("branch") or ""), float(r.get("cost") or 0)))
    return out, last_day


def _checkout_of(path, tops):
    """The repo whose checkout holds PATH, by the longest checkout path that is PATH or a folder above it: a session in a
    subfolder (`regatta/modules/plumb`) is regatta's, never a repo named after the subfolder; None when none holds it."""
    best, blen = None, -1
    p = str(path).rstrip("/")
    for name, ts in tops.items():
        for t in ts or ():
            t = str(t).rstrip("/")
            if (p == t or p.startswith(t + "/")) and len(t) > blen:
                best, blen = name, len(t)
    return best


def _today_spend(days_view, ships_cost):
    """The header's today: the Reports' current window from the usage rows where they read (every session, the
    window's 07:00 start), else the ships' own costs as before (a skipper's tasks only)."""
    d = (days_view or [None])[-1]
    try:   # as the page's daySpend: the day job's read of every machine and vendor, turned back into a list price
        vendors = d["resources"]["tokens"]["vendors"]
        whole, ratio = sum(v["eff"] or 0 for v in vendors), helmlib._common().cost_ratio()[0]
        if ratio and any(v["vendor"] == "claude" and v["eff"] is not None for v in vendors) and whole / ratio >= sum(d["spend"].values()):
            return whole / ratio
    except (AttributeError, KeyError, TypeError):   # cq: silent-handler no such reading yet: this host's rows below
        pass
    if isinstance(d, dict) and d.get("spend_source") == "usage" and not d.get("spend_pending"):
        return sum(float(v or 0) for v in (d.get("spend") or {}).values())
    return ships_cost


LIVE_TTL = 900   # the live price of the days no CSV holds yet: read again at most every 15 minutes (a read took 15 s for one day, 108 s for seven, on a node; 2026-11-26)
LIVE_FIELDS = ("day", "session", "project", "branch", "first", "last", "cost")
LIVE_V = 2   # the live cache's shape: 2 carries each row's session


def _usage_live(ur, start, at=None):
    """(rows, the day they run to) of this Mac's usage on START and the days after it, priced from its transcripts by
    usage-report's own reader (read_cached, aggregate) and written nowhere but helm's cache, which serves it for
    LIVE_TTL; None when it cannot be read. Another host's days past its CSVs are not here: they come with its push."""
    at = time.time() if at is None else at
    try:
        start = dt.date.fromisoformat(start).isoformat()
    except ValueError:
        return None
    cache_f = _answers_cache().with_name("usage-live.json")
    try:
        got = json.loads(cache_f.read_text(encoding="utf-8"))
        if isinstance(got, dict) and got.get("v") == LIVE_V and got.get("since") == start and at - float(got.get("at") or 0) < LIVE_TTL:
            return got["rows"], got["to"]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    try:   # load_config sys.exits on a torn usage.json and prints a note where the overlay wrote none: neither reaches the board
        with contextlib.redirect_stderr(io.StringIO()):
            c = ur.load_config()
            cc, titles, agents, _ = ur.read_cached(c, start)
            cw = ur.read_cowork_local(c, start) if hasattr(ur, "read_cowork_local") else []   # as collect builds the CSV
            rows = [{f: r.get(f) for f in LIVE_FIELDS} for r in ur.aggregate(c, cc + cw, titles, agents) if str(r.get("day") or "") >= start]
    except (Exception, SystemExit):   # cq: broad-except no transcripts read is no live spend
        return None
    to = dt.datetime.fromtimestamp(at, _tz_info()).date().isoformat()   # the board's date of AT: the windows are cut in its zone
    try:   # _write's temp name carries the pid: two renders at once never share one
        _write(cache_f, json.dumps({"v": LIVE_V, "at": at, "since": start, "to": to, "rows": rows}))
    except OSError:
        pass
    return rows, to


_SCRATCH_RE = re.compile(r"/claude-\d+/(-[^/]+)/[0-9a-f-]{36}/scratchpad(?:/|$)")


def _scratch_repo(path):
    """The repo a Claude Code session's scratch folder belongs to (`…/claude-<uid>/<the session's cwd, every character
    but a letter or digit a dash>/<session>/<the folder>/…`), matched against this Mac's checkouts' encoded paths: the
    checkout itself or one of its worktrees, never a sibling folder whose name merely starts alike. Another host's folder
    (a node's `-home-<login>-projects-<repo>…`) matches no checkout path here: it is matched by its tail, a repo of this
    Mac's names as the folder's last `-projects-<name>` part; None for any other path."""
    m = _SCRATCH_RE.search(str(path or ""))
    if not m:
        return None
    enc = m.group(1)
    best = None
    tops_by = helmlib.repo_tops()
    for name, tops in tops_by.items():
        for t in tops:
            e = re.sub(r"[^A-Za-z0-9]", "-", str(t))   # Claude Code's own encoding: `_` and `-` read as dashes too
            if (enc == e or enc.startswith(e + "--claude-worktrees-")) and (best is None or len(e) > best[0]):
                best = (len(e), name)
    if best:
        return best[1]
    head = enc.split("--claude-worktrees-", 1)[0]   # the checkout's part: a worktree's topic never names the repo
    for name in tops_by:
        e = "-projects-" + re.sub(r"[^A-Za-z0-9]", "-", str(name))
        if head.endswith(e) and (best is None or len(e) > best[0]):
            best = (len(e), name)
    return best[1] if best else None


def _rel_in_repo(name, rel, tops):
    """REL as a path inside repo NAME: an absolute ref (a ship's `answered`, bin/ask's doc as the run named it) cut to
    its path under the repo's checkout or one of its worktrees, so it meets git's repo-relative path; as it is otherwise."""
    p = str(rel or "")
    if not p.startswith(("/", "~")):
        return p
    p = os.path.expanduser(p)
    for t in (tops or {}).get(name) or ():
        base = str(t).rstrip("/") + "/"
        if p.startswith(base):
            p = p[len(base):]
            return re.sub(r"^\.claude/worktrees/[^/]+/", "", p)
    m = re.search(r"/\.claude/worktrees/[^/]+/(.+)$", p)
    return m.group(1) if m else p


def _reader_safe(fn, default, *a):
    """One Reports reader's figures, or DEFAULT when it raises: a bad cell in one source never blanks the week."""
    try:
        return fn(*a)
    except Exception:   # cq: broad-except one reader's failure drops only its own figures
        return default


# ── a day's rows, as the shared Reports and a scope's own (scope_days) both write them; `_` keys go in _settle ──

def _event_row(ts, who, doc, url, item, q, pk, txt, tz):
    # a pick's cut fits a set of all 26 letters (`A + B + … + Z`, 101 characters): main's 16 cut a set mid-letter; a
    # prose pick (a ship event's recommendation, passed as pick and text) is cut like its text, so it shows once
    return {"_t": float(ts), "t": _hhmm(ts, tz), "who": who, "doc": doc, "url": url, "d": item.lstrip("Dd") or "1", "q": scrub(_scalar(q)),
            "pick": scrub(_scalar(pk[:104] if _canon_pick(pk) else pk[:80])), "text": scrub(_scalar(str(txt)[:80]))}


def _landed_pr(p, repo, at, ship, tz):
    """Pull request P (repo_prs' row), merged AT; SHIP: ship_of's (name, id, step to show, step ids)."""
    sname, sid, step, ids = ship
    return {"_branch": p.get("headRefName") or "", "_title": scrub(_scalar(helmlib.clip(p.get("title"), 110))), "_steps": ids, "_t": float(at), "ship": sid,
            "ship_name": sname, "repo": _scalar(repo), "kind": "pr", "what": "#%s" % p.get("number"), "url": p.get("url"),
            "step": scrub(_scalar(step or helmlib.clip(p.get("title"), 60))), "t": _hhmm(at, tz)}


def _sent_row(p, repo, at, tz):
    """Pull request P, opened AT and still open now: work sent out that waits for its merge."""
    return {"_t": float(at), "repo": _scalar(repo), "kind": "pr", "what": "#%s" % p.get("number"), "url": p.get("url"),
            "title": scrub(_scalar(helmlib.clip(p.get("title"), 110))), "t": _hhmm(at, tz)}


def _landed_line(e, repo, at, ship, tz, pr=None, slug=None):
    """E, a line of the lander's log (common.autofinished), PR its number where it names one, SLUG its GitHub repo."""
    sname, sid, step, ids = ship
    br = e.get("branch") or ""
    return {"_branch": br, "_title": scrub(_scalar(step or session_topic({"branch": br}).replace("-", " "))), "_steps": ids, "_t": float(at), "ship": sid,
            "ship_name": sname, "repo": _scalar(repo), "kind": "pr" if pr else "branch", "what": ("#%s" % pr) if pr else _scalar(session_topic({"branch": br})),
            "url": ("https://github.com/%s/pull/%s" % (slug, pr)) if (pr and slug) else None,
            "step": scrub(_scalar(step or helmlib.clip(helmlib._common().autofinished_phrase(e), 60))), "t": _hhmm(at, tz)}


def _stopped_row(at, branch, repo, why, url, words, tz):
    """A landing that stopped; WORDS: the fence's scrub."""
    why = re.sub(r"^.*?(?:⚠\s*)?step \d+ — ", "", day_ships.plain(why, 400))   # the gate's own number says nothing to a reader
    return {"_t": at, "url": url, "what": scrub(_scalar(session_topic({"branch": branch}))), "repo": _scalar(repo),
            "why": scrub(_scalar(helmlib.clip(words(why), 220))), "t": _hhmm(at, tz)}


def _settle(days):
    """Each list newest first, without the keys the sort alone read."""
    for d in days:
        for k_list in ("landed", "sent", "finished", "events", "stopped"):
            d[k_list].sort(key=lambda x: -x.get("_t", 0))
            for row in d[k_list]:
                for k_own in ("_t", "_branch", "_title", "_steps"):
                    row.pop(k_own, None)


def reports_view(prs, at, empty=False, covered=()):
    """helm-board-ux S6: 7 days of 07:00-to-07:00 windows in board_tz(), fenced for K6 and confidential scopes.
    EMPTY: the windows alone (the board's fallback when a source would not read)."""
    tz = _tz_info()
    now_dt = dt.datetime.fromtimestamp(at, tz)
    today_d = (now_dt.date() - dt.timedelta(days=1)) if now_dt.hour < 7 else now_dt.date()
    windows, days = [], []
    for i in range(-6, 1):
        d0, d1 = today_d + dt.timedelta(days=i), today_d + dt.timedelta(days=i + 1)
        t0 = dt.datetime(d0.year, d0.month, d0.day, 7, 0, 0, tzinfo=tz).timestamp()
        t1 = dt.datetime(d1.year, d1.month, d1.day, 7, 0, 0, tzinfo=tz).timestamp()
        lbl0, lbl1 = "%s %d %s" % (d0.strftime("%a"), d0.day, d0.strftime("%b")), "%s %d %s" % (d1.strftime("%a"), d1.day, d1.strftime("%b"))
        windows.append((t0, t1))
        days.append({"date": d0.isoformat(), "label": lbl0, "today": i == 0, "wd": d0.strftime("%A"),
                     "range": "%s, 07:00 → %s 07:00" % (lbl0, lbl1),
                     "landed": [], "finished": [], "ships_done": 0, "events": [], "spend": {}, "ship_names": {},
                     "ships": [], "groups": None, "fixes": [], "upkeep": [], "orphans": [], "stopped": [], "blocked": [],
                     "sent": [], "others": 0, "starts": t0, "ends": t1, "resources": None, "brief": {"state": "none"}})
    if empty:
        return days
    blind, common, reg, conf = _fence_state()
    if blind:
        return days

    def win_of(ts):
        return next((idx for idx, (a, b) in enumerate(windows) if a <= ts < b), None) \
            if isinstance(ts, (int, float)) and not isinstance(ts, bool) else None

    rtops = helmlib.repo_tops()
    branch_map, ask_titles, ship_evs, dec_seen = {}, {}, [], [set() for _ in range(7)]
    plan_ships, records, whole, ship_cost = {}, [], {}, {}   # the day's ships (day_ships): plan.json's, the Course docs', the whole ones, each one's cost
    dec_picks = [{} for _ in range(7)]   # per window, the picks each other source gave an item: git's copy is judged by them
    try:
        asks_p = Path(os.environ.get("ASK_CACHE_DIR") or (Path(os.environ.get("HOME") or Path.home()) / "Library/Caches/ask")) / "asks.json"
        ask_titles = {(repo_name(a["repo"]), a["rel"], a["item"]): str(a["title"])
                      for a in json.loads(asks_p.read_text(encoding="utf-8")).get("asks") or ()
                      if isinstance(a, dict) and not a.get("guarded") and a.get("repo") and a.get("rel") and a.get("item") and a.get("title")
                      and not _repo_fenced(repo_name(a["repo"]), common, conf, a["repo"], reg=reg)}
    except (OSError, ValueError):
        pass

    def add_ev(ts, who, rshort, rel, item, q, pk, txt, shown=None, judged=None):
        wi = win_of(ts)
        if wi is None or not item:
            return
        # JUDGED: the pick git's copy is compared with, where PK is not the answer itself (a ship event's recommended letter);
        # every source's letter is kept, the item's second in a window included, though only its first shows; a non-letter
        # (a relay's words, a take, a ship's "answered") judges only as the item's first pick in the window, since _copy
        # reads any non-letter as every letter's copy and would hide the owner's changed letter the next day
        pick_j, held = str((pk if judged is None else judged) or ""), dec_picks[wi].setdefault((rshort, rel, item), set())
        if not held or _canon_pick(pick_j):
            held.add(pick_j)
        if (rshort, rel, item) in dec_seen[wi]:
            return
        dec_seen[wi].add((rshort, rel, item))
        # SHOWN: the path as the board may print it (a git answer's, through the fence's scope-word scrub); REL keys the dedup
        doc_s = "…" if str(rel or "").lstrip().startswith(("/", "~/")) else scrub(_scalar(rel if shown is None else shown))
        days[wi]["events"].append(_event_row(ts, who, doc_s, _reader_safe(_answer_url, None, rshort, rel, rtops) if shown in (None, rel) and doc_s != "…" else None,
                                             item, q or ask_titles.get((rshort, rel, item)) or Path(doc_s).name, pk, txt, tz))

    for pid in helmlib.list_plans():
        try:
            raw = helmlib.state(pid, at)
        except Exception:  # cq: broad-silent a plan state that will not read: the plan is left off the view
            continue
        if raw.get("standing_asks") or raw.get("guarded") or (raw.get("repo") and _repo_fenced(repo_name(raw["repo"]), common, conf, raw["repo"], reg=reg)):
            continue
        is_sk, sid, sname = bool(raw.get("skipper_record")), raw["id"], _scalar(raw.get("topic") or raw["id"])
        all_tasks = raw.get("tasks") or []
        tasks = [t for t in all_tasks if not t.get("guarded") and (t.get("repo") or raw.get("repo"))
                 and not _repo_fenced(repo_name(t.get("repo") or raw.get("repo")), common, conf, t.get("repo") or raw.get("repo"), reg=reg)]
        ship_clean = bool(raw.get("repo") or tasks) and len(tasks) == len(all_tasks)
        for t in tasks:
            rshort = repo_name(t.get("repo") or raw.get("repo"))
            for br in (() if is_sk else (t.get("branch"), t.get("seeded_branch"))):
                if br and rshort:
                    branch_map[(rshort, br)] = (sname, sid, str(t.get("id") or ""))
            wi, cost = win_of(t.get("updated") or t.get("started")), t.get("cost")
            if wi is not None and isinstance(cost, (int, float)) and cost > 0:
                sk = "loose" if is_sk else sid
                days[wi]["spend"][sk] = round(days[wi]["spend"].get(sk, 0.0) + float(cost), 4)
                if not is_sk:
                    days[wi]["ship_names"][sid] = sname
            dt_done = (t.get("built_at") or t.get("ended") or t.get("updated")) if (not is_sk and t.get("status") in helmlib.BUILT) else None
            wi2 = win_of(dt_done)
            if wi2 is not None:
                days[wi2]["finished"].append({"_t": float(dt_done), "ship": sname, "ship_id": sid,
                                              "step": str(t.get("id") or ""), "title": scrub(_scalar(t.get("title") or "")), "t": _hhmm(dt_done, tz)})
                days[wi2]["ship_names"][sid] = sname
        n_built = sum(t.get("status") in helmlib.BUILT for t in tasks)
        if not is_sk:
            plan_ships[sid] = {"name": sname, "url": None, "repo": ship_repo({"tasks": tasks}), "clean": ship_clean, "done": n_built, "of": len(tasks)}
        if not is_sk and ship_clean and tasks and n_built == len(tasks):
            wi_end = win_of(max((float(t.get("built_at") or t.get("ended") or t.get("updated") or 0) for t in tasks), default=0))
            if wi_end is not None:
                days[wi_end]["ships_done"] += 1
                days[wi_end]["ships"].append(day_ships.plan_card(sid, plan_ships[sid], tasks, lambda t, raw=raw: repo_name(t.get("repo") or raw.get("repo")) or ""))
        if ship_clean:
            ship_evs.append((repo_name(raw.get("repo")) or (repo_name(tasks[0].get("repo")) if tasks else ""), pid))
    bstate, seen_act, act_rows, idx = read_board_state(), set(), [], 0
    for af in (state_actions_file(), cache_actions_file(), counted_actions_file()):
        for e in _jsonl(af):
            idx += 1
            eid = str(e.get("id") or "")
            rc = bstate["receipts"].get(eid) or {}
            m = ACTION_KEY_RE.match(str(e.get("key") or ""))
            if (not eid or eid in seen_act or eid not in bstate["drained"] or e.get("kind") not in ("answer", "take")
                    or (rc.get("state") or rc.get("status")) in ("refused", "retry") or not m
                    or any(_repo_fenced(m.group(1), common, conf, t, reg=reg) for t in (rtops.get(m.group(1)) or [None]))):
                continue
            seen_act.add(eid)
            act_rows.append((_at(e), idx, e, m))
    for ts_e, _, e, m in sorted(act_rows, key=lambda x: (x[0], x[1]), reverse=True):
        raw_txt = str(e.get("text") or "").strip() or ("= recommended" if e.get("kind") == "take" else "")
        pk = "recommended" if raw_txt == "= recommended" else _leading_pick(raw_txt, "words")   # "I think…" is words
        add_ev(ts_e, "you", m.group(1), m.group(3), m.group(4), None, pk, raw_txt)
    att_src = os.environ.get("ATTENTION_LOG_DIR") or ((common.LOG_DIR / "attention") if common else None)
    att_dir = Path(att_src) if att_src else None   # no core, no variable: no attention rows, never the cwd's
    att_rows = []
    for f in (sorted(att_dir.glob("*.jsonl"))[-2:] if att_dir and att_dir.is_dir() else ()):
        for r in _jsonl(f):
            idx += 1
            cwd = str(r.get("cwd") or "")
            # the checkout that holds the cwd, as git names it: a session in a subfolder is that checkout's, never the subfolder's
            rshort_a = (_checkout_of(cwd, rtops) or _repo_of_cwd(cwd) or Path(cwd).name) if cwd else ""
            hm = re.match(r"^(\S+?)#(D\d+)\s+—\s+(.*)$", str(r.get("detail") or "")) if r.get("event") == "Relay" else None
            if not hm or not cwd or _repo_fenced(rshort_a, common, conf, cwd, reg=reg):
                continue
            att_rows.append((helmlib._iso_ts(r.get("ts")) or 0.0, idx, r, rshort_a, hm.groups()))
    for ts_r, _, r, rshort_a, (rel, item, rest) in sorted(att_rows, key=lambda x: (x[0], x[1]), reverse=True):
        who = "you" if r.get("type") == "escalated" else ("yolo" if "yolo" in rest.lower() else "dnd" if "dnd" in rest.lower() else "auto")
        add_ev(ts_r or None, who, rshort_a, rel, item, None, _leading_pick(rest, "pick"), rest)   # "I think…" is words
    import asklib
    own_who = {asklib.owner().casefold(), helmlib.display(helmlib.people()[0]).casefold(), "owner", "you"}
    for ev_repo, pid in ship_evs:
        ask_ev, ans_rows = {}, []
        for ev in helmlib.events(pid):
            if ev.get("ask") and ev.get("summary"):
                ask_ev[ev["ask"]] = ev
            if ev.get("answered"):
                ans_rows.append((ev, dict(ask_ev.get(ev["answered"]) or {})))
        for ev, a0 in reversed(ans_rows):
            ref = str(ev["answered"])
            rel, _, item = ref.rpartition("#")
            frm_raw = str(ev.get("from") or "").strip()
            frm = frm_raw.casefold()
            who = "yolo" if "yolo" in frm else "dnd" if "dnd" in frm else (
                "you" if (frm in own_who or asklib.owner_source(frm_raw)) else "auto")
            rec_s = str(a0.get("recommended") or "answered")
            add_ev(ev.get("t"), who, ev_repo, rel or ref, item, a0.get("summary"), rec_s, rec_s, judged="answered")
    # report-truth: the records every road leaves. Answers written into docs in git, after the sources above (their
    # times are the moment of the answer, a commit's may come later), each item at most once a day and never one
    # those sources already gave; steps the Course docs stamp done; spend from plumb's usage rows
    try:
        fence = _doc_fence()
    except Exception:   # cq: broad-except no fence, no git-wide reading
        fence = None
    if fence is not None and not (fence.torn or fence.blind):
        t_from = windows[0][0]
        # an item another source gave stands for git's copy in its own window and the ones beside it (a drain's commit may
        # land past 07:00; a tick records a doc's answer at the pass that read it, past the commit), never all week: a
        # later, changed answer in the doc is its own decision
        given = [{} for _ in dec_picks]
        for w, s_p in enumerate(dec_picks):
            for (g_r, g_p, g_i), pks in s_p.items():
                given[w].setdefault((g_r, _rel_in_repo(g_r, g_p, rtops), g_i), set()).update(pks)

        def _copy(g_pick, pks):   # git's copy unless both name a canonical pick (letter/set) and they differ: a changed pick is its own
            return not (_canon_pick(g_pick) and pks and all(_canon_pick(x) for x in pks) and g_pick not in pks)
        # newest first, as the other sources feed add_ev: an item answered twice in a window shows the answer that stands
        for ts_g, who, g_repo, g_rel, g_item, g_title, g_pick, g_ans in reversed(_reader_safe(git_answers, [], t_from, fence)):
            wi_g = win_of(ts_g)
            # the same pick another source gave the item earlier in the week is git's copy whatever the gap: a branch
            # landed curated, or one run on another host, dates the doc's answer at its landing
            if wi_g is not None and _canon_pick(str(g_pick or "")) and any(
                    str(g_pick) in given[w].get((g_repo, g_rel, g_item), ()) for w in range(0, min(wi_g + 2, len(given)))):
                continue
            if wi_g is not None and any((g_repo, g_rel, g_item) in given[w] and _copy(str(g_pick or ""), given[w][(g_repo, g_rel, g_item)])
                                        for w in (wi_g - 1, wi_g, wi_g + 1) if 0 <= w < len(given)):
                continue
            add_ev(ts_g, who, g_repo, g_rel, g_item, g_title, g_pick, g_ans, shown=fence.scrub(g_rel))
        records = _reader_safe(doc_records, [], t_from, fence, covered)
        index = day_ships.Index(records)
        steps_done, whole = _reader_safe(doc_steps_done, ([], {}), t_from, fence, covered, records)
        for ts_s, sid, sname, step, title in steps_done:
            wi_s = win_of(ts_s)
            if wi_s is not None:
                days[wi_s]["finished"].append({"_t": float(ts_s), "ship": sname, "ship_id": sid, "step": step, "title": title,
                                               "t": dt.datetime.fromtimestamp(ts_s, tz).strftime("%b %d")})
                days[wi_s]["ship_names"][sid] = sname
        # from the oldest finished ship's start (SHIP_COST_DAYS at most): its card says what the whole ship cost
        t_cost = max(min([t_from] + [r["started"] for r in records if r["sid"] in whole and r["started"]]), t_from - SHIP_COST_DAYS * 86400)
        spent = _reader_safe(usage_spend, None, dt.datetime.fromtimestamp(t_cost, tz).date().isoformat(),
                             dt.datetime.fromtimestamp(windows[-1][1], tz).date().isoformat(), fence, at,
                             dt.datetime.fromtimestamp(t_from, tz).date().isoformat())
        if spent is not None:   # the usage rows are every session's spend: the ships' own costs are inside them
            spent, last_day = spent
            for d in days:
                d["spend"] = {}
                d["spend_source"] = "usage"
                if not last_day or d["date"] > last_day:   # a day no CSV holds yet (its morning past midnight may lag too)
                    d["spend_pending"] = True
            for ts_u, u_repo, u_branch, cost in spent:
                wi_u = win_of(ts_u)
                doc_r = index.find(u_repo, u_branch)[0] if u_repo and u_branch else None
                if doc_r and cost > 0:
                    ship_cost[doc_r["sid"]] = ship_cost.get(doc_r["sid"], 0.0) + cost
                if wi_u is None or cost <= 0 or days[wi_u].get("spend_pending"):   # a pending day lists no partial rows
                    continue
                sname, sid, _ = branch_map.get((u_repo, u_branch)) or ((doc_r["name"], doc_r["sid"], "") if doc_r else (None, None, "")) \
                    if u_repo else (None, None, "")
                key = sid or ("repo:" + fence.scrub(u_repo) if u_repo else SPEND_HIDDEN if u_repo is None else "loose")
                days[wi_u]["spend"][key] = round(days[wi_u]["spend"].get(key, 0.0) + cost, 4)
                if key not in ("loose", SPEND_HIDDEN):
                    days[wi_u]["ship_names"][key] = sname or fence.scrub(u_repo)
    index, step_at, ship_prs, ship_brs = day_ships.Index(records), {}, {}, {}   # STEP_AT: when each doc step's branch landed; SHIP_PRS, SHIP_BRS: each doc ship's PRs and their branches

    def ship_of(repo, branch):   # a landing's (name, id, step to show, the doc steps it built)
        if (repo, branch) in branch_map:
            sname_b, sid_b, step_b = branch_map[(repo, branch)]
            return sname_b, sid_b, step_b, [step_b] if step_b else []
        r, ids = index.find(repo, branch)
        return (r["name"], r["sid"], ", ".join(ids), ids) if r else (None, None, "", [])
    seen_pr, still_open, by_url = set(), set(), {}   # by_url: two clones of one GitHub repo count a PR once
    logins, sent, others, shared = gh_prs.accounts(reg), set(), set(), set()   # the week's merges by other people are counted, never listed
    merged_br, open_url = set(), {}   # OPEN_URL: where a landing that stopped still waits
    ended, whole_week = set(), {}   # the PRs GitHub dates outside a window, and the repos whose merges since t_from are all read: until when
    for name, tops in sorted(rtops.items()):
        if any(_repo_fenced(name, common, conf, t, reg=reg) for t in (tops or [None])) or any(helmlib.guarded(str(t)) for t in tops):
            continue
        pool = [p for top in tops for p in ((prs or {}).get(str(top)) or ())]
        for top in tops:
            more = day_ships.merged_since(top, (prs or {}).get(str(top)), windows[0][0])
            if more is not None:
                whole_week[name] = min(more[1], whole_week.get(name, more[1]))
                pool += more[0]
        for p in pool:
            st_u, num_s = str(p.get("state") or "").upper(), str(p.get("number"))
            if st_u == "OPEN":
                still_open.add((name, num_s))
                open_url[(name, p.get("headRefName") or "")] = p.get("url")
                at_s, key_s = helmlib._iso_ts(p.get("createdAt")), p.get("url") or (name, num_s)
                wi_s = win_of(at_s)
                if wi_s is not None and key_s not in sent and gh_prs.waits(p) and gh_prs.ours(p, logins):
                    sent.add(key_s)
                    days[wi_s]["sent"].append(_sent_row(p, name, at_s, tz))
            mt = helmlib._iso_ts(p.get("mergedAt")) if st_u == "MERGED" else None
            wi_m, br = win_of(mt), p.get("headRefName") or ""
            sname, sid, step, ids = ship_of(name, br) if mt is not None else (None, None, "", [])
            if mt is not None:
                merged_br.add((name, br))
                if not gh_prs.ours(p, logins):   # whatever ship its branch names; the lander's own line of it is no landing either
                    (ended if wi_m is None else seen_pr).add((name, num_s))
                    key_o = p.get("url") or (name, num_s)
                    if wi_m is not None and key_o not in others:
                        others.add(key_o)
                        shared.add(_scalar(name))
                        days[wi_m]["others"] += 1
                    continue
            if sid in index.ships:
                ship_prs.setdefault(sid, set()).add(p.get("url") or num_s)
                ship_brs.setdefault(sid, set()).add(br)
                for one in index.ends(name, br, ids, mt):
                    step_at[(sid, one)] = max(mt, step_at.get((sid, one), 0))
            if mt is not None and wi_m is None:
                ended.add((name, num_s))
            if wi_m is None or (name, num_s) in seen_pr:
                continue
            seen_pr.add((name, num_s))
            if sid:
                days[wi_m]["ship_names"][sid] = sname
            twin = by_url.get(p.get("url"))
            if twin:   # the ship may know the repo by either clone's name
                if sid and not twin["ship"]:
                    twin.update(ship=sid, ship_name=sname, repo=_scalar(name), _steps=ids, **({"step": scrub(_scalar(step))} if step else {}))
                continue
            days[wi_m]["landed"].append(_landed_pr(p, name, mt, (sname, sid, step, ids), tz))
            if p.get("url"):
                by_url[p["url"]] = days[wi_m]["landed"][-1]
    for d in days:   # a read that still has it open may be older than the one that saw it merge
        d["sent"] = [r for r in d["sent"] if r["url"] not in by_url and (r["repo"], r["what"][1:]) not in seen_pr]
    proj_root = Path(os.environ.get("PLAN_PROJECTS_ROOT") or (Path(os.environ.get("HOME") or Path.home()) / "projects"))
    for f in (sorted(list(proj_root.glob("*/.git/claude/autofinished")) + list(proj_root.glob("*/*/.git/claude/autofinished"))) if common else ()):
        rel_name = str(f.parent.parent.parent.relative_to(proj_root))
        short = Path(rel_name).name
        if _repo_fenced(rel_name, common, conf, f.parent.parent.parent, reg=reg) or _repo_fenced(short, common, conf, f.parent.parent.parent, reg=reg):
            continue
        ended_runs = common.autofinished(f.parent.parent)
        halted = day_ships.halted(ended_runs)
        for e in ended_runs:
            try:
                ts_a = dt.datetime.fromisoformat(e["ts"]).timestamp()
            except (KeyError, ValueError):
                continue
            if e.get("outcome") not in ("launched", "landed"):
                continue
            wi_l, pr_m = win_of(ts_a), re.search(r"#(\d+)\b", e.get("detail") or "")
            if wi_l is None or (pr_m and ((short, pr_m.group(1)) in seen_pr or (short, pr_m.group(1)) in still_open)):
                continue
            # a line logged days after its PR merged is no landing of this week: GitHub dates it elsewhere, or a repo whose
            # merges are all read has none by that number (four PRs of early December read as landed on 2026-12-28)
            if pr_m and ((short, pr_m.group(1)) in ended or ts_a < whole_week.get(short, 0) - 300):
                continue
            if pr_m:
                seen_pr.add((short, pr_m.group(1)))
            br = e.get("branch") or ""
            sname, sid, step, ids = ship_of(short, br)
            if sid:
                days[wi_l]["ship_names"][sid] = sname
            for one in index.ends(short, br, ids, ts_a) if sid in index.ships else ():
                step_at.setdefault((sid, one), ts_a)
            slug = _github_slug(rel_name) if pr_m else None
            days[wi_l]["landed"].append(_landed_line(e, short, ts_a, (sname, sid, step, ids), tz, pr_m.group(1) if pr_m else None, slug))
        for br, (ts_h, why) in halted.items():
            wi_h = win_of(ts_h)
            if wi_h is not None and (short, br) not in merged_br:
                days[wi_h]["stopped"].append(_stopped_row(ts_h, br, short, why, open_url.get((short, br)), fence.scrub if fence else lambda _v: "", tz))
    days[-1]["blocked"] = _blocked(records) if records else None   # None: the docs did not read
    if prs and not any(prs.values()):   # GitHub answered for no repo: the landings are the lander's log alone
        for d in days:
            d["prs_unread"] = d["sent_unread"] = True
    if prs:
        day_ships.mark_unread(days, {_scalar(n): day_ships.read_at(t) for n, ts in rtops.items() for t in ts if (prs or {}).get(str(t))}, at, shared)
    _day_ships_safe(days, index, plan_ships, whole, step_at, ship_prs, ship_brs, ship_cost, win_of, tz)
    _settle(days)
    try:
        day_brief.attach(days, _fence_key(reg, conf), lambda v: scrub(_scalar(fence.scrub(v) if fence else "")), lambda ts: _hhmm(ts, tz),
                         lambda: _blocked(_reader_safe(doc_records, [], t_from - 7 * 86400, fence, covered)), fence)
    except Exception as e:   # noqa: BLE001  # cq: broad-except a kept summary that will not read costs itself, never the landings
        print("helm board: the day summaries did not read (%s)" % type(e).__name__, file=sys.stderr)
    return days


def _fence_key(reg, conf):
    """The fence a kept summary was written under: the registry, the confidential scopes and the guarded repos."""
    return hashlib.sha256(json.dumps([reg, conf, sorted(helmlib.GUARDED)], sort_keys=True, default=str).encode()).hexdigest()[:24]


SHIP_COST_DAYS = 45   # how far back a finished ship's whole cost is read


def _answer_url(repo, rel, tops):
    """The page of the doc an answer went to, else its file on GitHub."""
    rel = _rel_in_repo(repo, rel, tops)
    return _doc_url({"repo": repo, "rel": rel, "sid": "doc:%s:%s" % (repo, rel)}) if repo and rel and not rel.startswith(("/", "~")) else None


def _day_ships_safe(days, *args):
    """_day_ships, its failure said and costing itself: a day left with no `groups` lists its landings as they came."""
    try:
        _day_ships(days, *args)
    except Exception as e:   # noqa: BLE001  # cq: broad-except one record that will not join keeps every landing on the page
        print("helm board: the landings did not sort by ship (%s)" % type(e).__name__, file=sys.stderr)
        for d in days:
            d.update(groups=None, fixes=[], upkeep=[], orphans=[])


def _day_ships(days, index, plan_ships, whole, step_at, ship_prs, ship_brs, ship_cost, win_of, tz):
    """Each window's finished ships and its landings by ship (day_ships). A Course doc's ship ends when its last step's
    branch landed; a step whose landing nobody saw counts at noon of its stamp's day."""
    for sid in {r.get("ship") for d in days for r in d["landed"]} | set(whole):
        r = index.ships.get(sid)
        if r and "url" not in r:
            r["url"] = _reader_safe(_doc_url, None, r)
    left = [[] for _ in days]
    for sid, r in index.ships.items():
        for s in r["steps"]:
            wi = win_of(s["stamp"]) if (sid, s["id"]) not in step_at else None
            if wi is not None:
                left[wi].append((s["stamp"], sid, s["id"], s["title"]))
        if sid in whole:
            end = max(step_at.get((sid, s["id"]), s["stamp"]) for s in r["steps"])
            wi = win_of(end)
            if wi is not None:
                prs = max(len(ship_prs.get(sid) or ()), len({s["branch"] for s in r["steps"] if s["branch"]}))
                days[wi]["ships"].append(day_ships.finished_card(r, end, prs, ship_cost.get(sid), ship_brs.get(sid) or (),
                                                                 day_ships.timeline(r, lambda s, sid=sid: step_at.get((sid, s["id"]), s["stamp"]))))
                days[wi]["ships_done"] += 1
                days[wi]["ship_names"][sid] = r["name"]
    for d, stamped in zip(days, left):
        d["ships"].sort(key=lambda c: -(c["steps"][1] or 0))
        d["groups"], d["fixes"], d["upkeep"], d["orphans"] = day_ships.sort_day(
            sorted(d["landed"], key=lambda x: -x["_t"]), index, plan_ships, stamped, lambda ts: dt.datetime.fromtimestamp(ts, tz).strftime("%b %d"))


_DOC_BRANCH = {}   # {checkout: (read at, its branch)}


def _blocked(records):
    """The blocked steps of RECORDS, each with its ship's page."""
    at = {r["sid"]: r for r in records}
    return [dict(b, url=_reader_safe(_doc_url, None, at[b["id"]])) for b in day_ships.blocked_rows(records)]


def _doc_url(r):
    """A Course doc's page, else its file on GitHub; none where the fence rewrote its path."""
    top = next(iter(helmlib.repo_tops().get(r["repo"]) or ()), None)
    if top is None or r["sid"] != "doc:%s:%s" % (r["repo"], r["rel"]):
        return None
    if top not in _DOC_BRANCH or time.time() - _DOC_BRANCH[top][0] > 60:   # a week's answers ask for a few hundred docs of a dozen checkouts
        _DOC_BRANCH[top] = (time.time(), _checkout_branch(top))
    branch, slug = _DOC_BRANCH[top][1], _github_slug(r["repo"])
    there = slug and (Path(top) / r["rel"]).is_file()   # a doc still on its own branch has no file on this one: no link, never a 404
    return _page(r["repo"], branch, r["rel"]).get("url") or ("https://github.com/%s/blob/%s/%s" % (slug, branch, r["rel"]) if there else None)


# Reports is a week of history and the board's dearest view (58 s of a 258 s pass at a load of 59, 2026-12-18: usage-report's
# transcript reads and git's answers), while the ask poll redraws the board every 5 minutes inside a 240 s kill (one pass
# in five killed there, every one at a load near 60). The poll keeps its last result (REPORTS_FILE, beside overview-*.txt)
# and serves it while it is under REPORTS_EVERY old. Older, a pass with room for the last build's time plus a whole
# deploy's (RETRY_LEFT) rebuilds it inline; one without starts a build in a child of its own (backlog_fresh's road: a
# supervisor in a session of its own, one at a time by its pid file, its whole group killed at its bound, REPORTS_CHILD_S
# to REPORTS_CHILD_MAX) and serves the kept copy meanwhile, so a loaded Mac's Reports still moves, a build a time, and no
# pass is killed inside one (review round 1: an inline rebuild forced past an age cap died with the pass and wrote
# nothing, pass after pass). While a child under this pass's key runs no pass builds inline, room or none: two builds of
# the same week would race for the copy and double the load that made the child (review round 2). The one child is always
# under the current key: its pid file names its key, and a pass that finds a live child under another (07:00's new
# window, another fence), whose result would be thrown away, kills its group before it builds or starts one
# (_reports_hold; review 23: left running it held Reports empty for 11 minutes; review 24: let run beside the new key's,
# children stacked and a key changed back raced two builds). The pid file's writes, the kill and a supervisor's removal
# of its own file go under one lock (_reports_lock). The child's bound follows the last poll or child build's time
# (REPORTS_CHILD_S at least, REPORTS_CHILD_X times it, REPORTS_CHILD_MAX at most), so a build that grew is not killed
# pass after pass and a hung one does not hold the slot for an hour after a slow hand-run (review 23); a copy served
# past REPORTS_OLD says its age in the board's output, which the poll's log keeps (review round 2: a copy no child could
# replace stood silently). A child that fails removes only its own key's copy, and keeps one only while its key stands.
# A hand-run always rebuilds inline. The copy is keyed by the fence it was built under, the week's first window and REPORTS_V
# (_reports_sig): under another key (07:00's new window, a repo made guarded or confidential) it is removed at once and
# never served; the pass rebuilds inline with room, else starts the child and serves the bare windows. It holds only what
# reports_view returns, which the shared state.json (overview/, outside every fence) already carries whole, and only a copy
# under the current fence stays on disk: a blind fence or a build that fails removes it (traps-guards, a cache copy).
REPORTS_FILE = "overview-reports.json"
REPORTS_EVERY = 900
REPORTS_CHILD_S = 600   # the child's whole build, its reads included, at least; it waits for no page
REPORTS_CHILD_X = 4     # ...and this many times the last build's took, where that is longer
REPORTS_CHILD_MAX = 3 * REPORTS_CHILD_S   # ...and never past this: a hung child holds the one slot no longer (review 23)
REPORTS_OLD = 7200      # a copy served past this age is named in the board's output
REPORTS_GUESS = 60      # a build's seconds where no kept copy says (its first, or after a torn copy)
REPORTS_KILL_GRACE = 2.0   # a stale-key child's group is given this long after SIGTERM, then SIGKILL
REPORTS_V = 5   # the kept copy's shape: bump it with any change to what reports_view returns, so no copy built by older code
                # is served after a landing (as LIVE_V for the usage cache)


def _reports_sig(at):
    """What a kept Reports copy must have been built under to stand for one built now: REPORTS_V, the fence (the
    registry, its confidential scopes, the guarded names), the board's zone and the week's first window. None when the
    fence is blind (reports_view then returns the bare windows, cheap) or does not read: nothing is kept or used."""
    blind, _common, reg, conf = _fence_state()
    if blind:
        return None
    try:
        first = reports_view([], at, empty=True)[0]["date"]
        return hashlib.sha256(json.dumps([REPORTS_V, first, board_tz(), reg, conf, sorted(helmlib.GUARDED)],
                                         sort_keys=True, default=str).encode()).hexdigest()
    except Exception:   # noqa: BLE001  # cq: broad-except a sig that does not build keeps nothing: Reports rebuilds
        return None


def _reports_files():
    root = cache_root()
    return root / REPORTS_FILE, root / "overview-reports.pid"


_REPORTS_LOCKED = [0]   # this process's depth inside _reports_lock: flock on a second descriptor would wait on itself


@contextlib.contextmanager
def _reports_lock(pidf=None):
    """The pid file's lock (overview-reports.lock beside it, never removed, so every holder locks one inode): around
    reports_child's check and write, the kill of a stale-key child and a supervisor's removal of its own pid file, so a
    supervisor ending never removes the file a newer child's pass just wrote (review 24). Reentrant in a process. A
    lock that will not open is no lock: the pass goes on, as before it existed."""
    if _REPORTS_LOCKED[0]:
        _REPORTS_LOCKED[0] += 1
        try:
            yield
        finally:
            _REPORTS_LOCKED[0] -= 1
        return
    fd = None
    try:
        lockf = Path(pidf or _reports_files()[1]).with_name("overview-reports.lock")
        lockf.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(lockf), os.O_RDWR | os.O_CREAT, 0o600)
        fcntl.flock(fd, fcntl.LOCK_EX)
    except OSError:   # cq: silent-handler an unlockable cache folder runs unlocked, the race review 24 named its cost
        if fd is not None:
            os.close(fd)
            fd = None
    _REPORTS_LOCKED[0] += 1
    try:
        yield
    finally:
        _REPORTS_LOCKED[0] -= 1
        if fd is not None:
            os.close(fd)   # closing the descriptor drops the flock


def _reports_forget():
    try:
        _reports_files()[0].unlink()
    except OSError:  # cq: silent-handler no copy to remove
        pass


def _reports_kept_read():
    """The kept copy as written ({"sig", "at", "took", "days"}), or None when it is missing, torn or malformed."""
    try:
        k = json.loads(_reports_files()[0].read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    ok = (isinstance(k, dict) and isinstance(k.get("sig"), str) and isinstance(k.get("days"), list) and len(k["days"]) == 7
          and all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)
                  for x in (k.get("at"), k.get("took"))))
    return k if ok else None


def _reports_build(prs, at, covered, sig, took=None, floor=0):
    """reports_view's week, kept under SIG (a hand-run's or an inline pass's build); a build that raises removes the
    copy and returns the bare windows. TOOK, where given, is kept in place of this build's own time (a hand-run's);
    else its own time is kept, FLOOR at least."""
    t0 = time.monotonic()
    try:
        days = reports_view(prs, at, covered=covered)
    except Exception as e:   # noqa: BLE001
        print("helm board: Reports did not read (%s)" % type(e).__name__, file=sys.stderr)
        _reports_forget()
        return reports_view([], at, empty=True)
    if sig:   # a blind fence (no SIG) keeps nothing outside it
        _reports_keep(sig, at, max(time.monotonic() - t0, floor) if took is None else took, days)
    return days


def _reports_keep(sig, at, took, days):
    try:
        _write(_reports_files()[0], json.dumps({"sig": sig, "at": at, "took": round(took, 1), "days": days},
                                               ensure_ascii=False, sort_keys=True))
    except (OSError, TypeError, ValueError):   # cq: silent-handler no copy kept: the next poll builds again
        pass


def reports_kept(prs, at, covered):
    """overview_state's Reports (REPORTS_FILE's comment): a hand-run builds it; the poll (HELM_BOARD_POLL) serves its
    kept copy while under REPORTS_EVERY old, else builds inline with room for it and a deploy, else starts the child and
    serves the copy, or the bare windows where none stands under this pass's key. While a child under this pass's key
    runs, no pass builds inline; one under another key is killed first (_reports_hold). A copy served past REPORTS_OLD
    leaves its age in _REPORTS_NOTE, for overview's output. A fault on the poll's road (a pid file that will not
    write, a torn copy past its reader's handlers) costs Reports alone: the kept copy under this key where one reads,
    else the bare windows, and one note naming the error's class (review 25)."""
    sig = _reports_sig(at)
    if not sig:
        _reports_forget()   # a blind fence: no copy outside it
        return _reports_build(prs, at, covered, None)   # guarded as any build: a reader that raises costs Reports alone
    if os.environ.get("HELM_BOARD_POLL"):
        try:
            return _reports_poll(prs, at, covered, sig)
        except Exception as e:   # noqa: BLE001  # cq: broad-except a Reports fault costs Reports alone, never the pass
            _REPORTS_NOTE.append("reports: its road failed (%s)" % type(e).__name__)
            try:
                k = _reports_kept_read()
            except Exception:   # noqa: BLE001  # cq: broad-except no copy that reads: the bare windows
                k = None
            return k["days"] if k is not None and k["sig"] == sig else reports_view([], at, empty=True)
    k = _reports_kept_read()
    # a hand-run (a loaded or sleeping laptop, a gh stall) keeps the last poll or child build's time where a copy
    # says one: the room check and the child's bound learn from the roads they bound (review 23). With none, its own
    # time, REPORTS_GUESS at least: a guess stamped over a slower build would send the poll inline past its kill
    # (review 24), and a hand-run's time errs long, the room check's safe side
    if k:
        return _reports_build(prs, at, covered, sig, took=k["took"])
    return _reports_build(prs, at, covered, sig, floor=REPORTS_GUESS)


def _reports_poll(prs, at, covered, sig):
    """reports_kept's poll road, under SIG: the kept copy, an inline build or the child (REPORTS_FILE's comment)."""
    k = _reports_kept_read()
    # the last build's time outlives its copy's key (a number of seconds, no fenced content): at 07:00's key change the
    # room check and the child's bound keep it, else a build that grew past REPORTS_GUESS's bound is killed all day
    took = k["took"] if k else REPORTS_GUESS
    if k is not None and k["sig"] != sig:
        _reports_forget()   # another fence or week: never served, and gone from the disk now
        k = None
    if k is not None:
        day_brief.kick(sig, _fence_key(*_fence_state()[2:]))   # the summaries and resource numbers, in a job of their own
    if k is not None and 0 <= at - k["at"] < REPORTS_EVERY:
        return k["days"]
    left = board_time_left()
    if (left is None or left >= took + RETRY_LEFT) and not _reports_hold(sig):   # a stale-key child is killed here
        return _reports_build(prs, at, covered, sig)
    reports_child(took, sig=sig)   # starts none while one runs under this key; kills one under another
    if k is None:
        _REPORTS_NOTE.append("reports: none kept, a rebuild runs")
        return reports_view([], at, empty=True)
    if at - k["at"] > REPORTS_OLD:
        _REPORTS_NOTE.append("reports: %dh old" % ((at - k["at"]) // 3600))
    return k["days"]


# overview's output lines from this pass's Reports (reports_kept), cleared at each overview
_REPORTS_NOTE = []


def _ship_docs():
    """Every ship's docs, as overview_state gathers them (covered: Reports leaves their steps to the ships): the
    child's own read, where no board pass hands it them. A ship that will not read adds none."""
    docs = set()
    for pid in helmlib.list_plans():
        try:
            raw = helmlib.load_plan(pid) or {}
            docs.update(str(t["doc"]) for t in (raw.get("tasks") or {}).values() if isinstance(t, dict) and t.get("doc"))
            docs.update(helmlib.state(pid).get("docs") or [])
        except Exception:   # noqa: BLE001  # cq: broad-except a torn ship costs its own docs, never the build
            continue
    return docs


def reports_rebuild(want=None):
    """The child's build (REPORTS_FILE's comment): its own reads of the PRs and the ships' docs, kept only while the
    fence and week it started under still stand when it ends (else the next pass judges again). WANT, the key its pid
    file names: a child that starts under another (07:00 passed between the pass and its start) builds nothing."""
    at = time.time()
    sig = _reports_sig(at)
    if not sig:
        _reports_forget()
        return
    if want and sig != want:
        return
    t0 = time.monotonic()
    try:
        prs = {} if os.environ.get("PLAN_NO_GH") else helmlib.prefetch_prs([t for ts in helmlib.repo_tops().values() for t in ts])
        days = reports_view(prs, at, covered=_ship_docs())
    except Exception:   # noqa: BLE001  # cq: broad-except a build that fails removes its key's copy: the next pass judges again
        k = _reports_kept_read()
        if k is not None and k["sig"] == sig:   # a copy under a newer key is not this build's to remove (review 24)
            _reports_forget()
        return
    if _reports_sig(time.time()) == sig:   # the fence and the week it was built under still stand
        _reports_keep(sig, at, time.monotonic() - t0, days)


def _reports_hold(sig):
    """True while the pid file ("<pid> <until> <sig>") names a live child built under SIG: no inline build, no second
    child. A live child under another key (yesterday's window, another fence) would throw its result away, so its whole
    group is killed (SIGTERM, then SIGKILL past REPORTS_KILL_GRACE) and its pid file removed, and the pass goes on
    (review 24: the one child is always under the current key). A pid file of the older "<pid> <until>" shape, or a SIG
    of None, holds every key, bounded by its own time."""
    pidf = _reports_files()[1]
    with _reports_lock():
        rest = _pidfile_rec(pidf)
        if rest is None:
            return False
        if not rest or sig is None or rest[0] == sig:
            return True
        try:
            pid = int(float(pidf.read_text(encoding="utf-8").split()[0]))
        except (OSError, ValueError, IndexError):
            return False
        _reports_kill(pid, pidf)
        with contextlib.suppress(OSError):
            pidf.unlink()
        return False


def _reports_supervisor(pid, pidf):
    """True when PID is a process group leader whose arguments name reports_supervise and PIDF, as the supervisor
    reports_child starts does; never this process's own group or pid 1. A record can outlive its supervisor (a signal
    that skips its finally, a failed import, a pass killed between the kill and the unlink), and a pid the kernel
    recycled to another group leader (a shell, a session, the board pass, which ask starts in a session of its own)
    would otherwise be killed (review 25; ask's reap_children met the same). A ps that fails reads as no."""
    if pid <= 1 or pid == os.getpgrp():
        return False
    try:
        if os.getpgid(pid) != pid:
            return False
        # -ww and no COLUMNS: a piped ps may cut args to an exported width (ask's reap_children, round 3)
        r = subprocess.run(["ps", "-ww", "-o", "args=", "-p", str(pid)], capture_output=True, text=True, timeout=5,
                           stdin=subprocess.DEVNULL, env={k: v for k, v in os.environ.items() if k != "COLUMNS"})
    except (OSError, ValueError, subprocess.SubprocessError):
        return False
    return r.returncode == 0 and "reports_supervise" in r.stdout and str(pidf) in r.stdout


def _reports_kill(pid, pidf):
    """Kill the process group PID leads, TERM then KILL, only while it is PIDF's supervisor (_reports_supervisor): a pid
    that is gone, leads no group, or was reused by another process is left alone, and its stale record goes."""
    def gone():
        with contextlib.suppress(ChildProcessError, OSError):
            os.waitpid(pid, os.WNOHANG)   # reaped where this process started it, so it does not linger as a zombie
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        except OSError:   # cq: silent-handler EPERM: alive, another user's
            return False
        return False
    if not _reports_supervisor(pid, pidf):
        return
    try:
        os.killpg(pid, signal.SIGTERM)
    except OSError:   # cq: silent-handler gone already, or a leader that exited unreaped (macOS EPERM): nothing to kill
        return
    end = time.monotonic() + REPORTS_KILL_GRACE
    while time.monotonic() < end:
        if gone():
            return
        time.sleep(0.05)
    with contextlib.suppress(OSError):
        os.killpg(pid, signal.SIGKILL)
    gone()


def reports_child(took=None, sig=None):
    """Start the Reports child unless one runs under SIG (_reports_hold, which kills one under another key first); its
    Popen, or None. TOOK, the last build's seconds, sets its bound (REPORTS_CHILD_S's comment), REPORTS_CHILD_MAX at
    most. The pid file names SIG, which the default build takes too; the check, the start and the write hold the lock."""
    with _reports_lock():
        return _reports_start(took, sig)


def _reports_start(took, sig):
    pidf = _reports_files()[1]
    limit = min(REPORTS_CHILD_MAX, max(REPORTS_CHILD_S, REPORTS_CHILD_X * (REPORTS_GUESS if took is None else took)))
    if _reports_hold(sig):
        return None
    cmd = shlex.split(os.environ.get("HELM_REPORTS_CMD") or "") or \
        [sys.executable, "-c", "import sys; sys.path[:] = [p for p in sys.path if p]; sys.path.insert(0, sys.argv[1]); "   # cq: path-load the build imports this module from its own folder
         "import helm_render; helm_render.reports_rebuild(*sys.argv[2:3])", str(HERE)] + ([sig] if sig else [])
    sup = [sys.executable, "-c", "import sys; sys.path[:] = [p for p in sys.path if p]; sys.path.insert(0, sys.argv[1]); import helm_render; "   # cq: path-load the supervisor imports this module from its own folder
           "helm_render.reports_supervise(sys.argv[2], float(sys.argv[3]), sys.argv[4:])",
           str(HERE), str(pidf), str(limit)] + cmd
    try:
        with open(pidf.with_name("overview-reports.log"), "w", encoding="utf-8") as log:
            proc = subprocess.Popen(sup, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=log,
                                    start_new_session=True)
    except OSError as e:
        print("helm: the Reports build did not start (%s)" % type(e).__name__, file=sys.stderr)
        return None
    try:
        _write(pidf, ("%d %d %s\n" % (proc.pid, time.time() + limit + 60, sig)) if sig else
               ("%d %d\n" % (proc.pid, time.time() + limit + 60)))
    except OSError:
        # unrecorded, it would hold no pass back and every pass would start one more: its group goes, the error on
        with contextlib.suppress(OSError):
            os.killpg(proc.pid, signal.SIGKILL)
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            proc.wait(timeout=5)
        raise
    return proc


def reports_supervise(pidf, deadline, cmd):
    """The Reports child's supervisor, the leader of its own process group: CMD (reports_rebuild) run niced, without
    the poll's variables; past DEADLINE the whole group is killed, its reads with it, never waited on."""
    pidf = Path(pidf)
    env = {k: v for k, v in os.environ.items() if k not in ("STALLS_DEADLINE", "HELM_BOARD_POLL", "HELM_BOARD_TRAIL")}
    try:
        os.nice(10)   # a background build gives way to the sessions and the board's own pass
    except OSError:
        pass
    try:
        p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
        p.wait(timeout=deadline)
    except subprocess.TimeoutExpired:
        _reports_unlink_own(pidf)
        os.killpg(os.getpgrp(), signal.SIGKILL)   # this process too: nothing of the build is left running
    except OSError:  # cq: silent-handler no build ran: the next pass starts another
        pass
    finally:
        _reports_unlink_own(pidf)


def _reports_unlink_own(pidf):
    """_backlog_unlink_own under the Reports lock: a pass writing a newer child's pid file between this supervisor's
    read and its unlink would lose that file, and a second build of the same key would start (review 24)."""
    with _reports_lock(pidf):
        _backlog_unlink_own(pidf)


# an age in a card's title ("gone 40h", "12 min"): it moves every poll, so the deploy check leaves it out
AGE_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:s|m|min|h|d|w)\b")   # `m`: stalls' _ago ("gone 37m")
BOARD_SIG_KEYS = ("column", "kind", "repo", "ref", "url", "doc", "session", "run", "course", "course_from", "github", "guarded",
                  "hash", "recommended", "reversible", "reopened", "plan_id", "plan_ids",   # S2: a new version; a ship gains or loses a polled decision
                  "tier", "rec", "pick_mode", "stop_doc", "table_only", "signed_only")   # keel's tier and answer shape can move without the hash
# card_hash's own keys: BOARD_SIG_KEYS before S11 widened it. A missing key still hashes as null, so S11's tier and rec in
# card_hash would move the digest of every card without its own hash (a stall, a PR, a memo) and bring every Later row
# stored before back at once (S11's fix round, the landing review)
CARD_HASH_KEYS = tuple(k for k in BOARD_SIG_KEYS if k not in ("tier", "rec", "course_from", "pick_mode", "stop_doc", "table_only", "signed_only"))


def board_sig(st, eng=None):
    """What the board shows that is worth a new version: each card's identity and its title without
    ages, and the owner's column's count — never the header's week line ("sampled N min ago"), the timeline's
    `now` or `as_of`, which move on every poll (re-review of landing review 10). The ops row counts by its
    `ops_sig` alone, never its line, which carries the sample's age and the gauges (lighthouse-ops S2). `eng`, the
    Engine room's document, counts by engine_sig(): no ages, no gauges, no `history` (engine-room S3)."""
    def card(c):
        if not isinstance(c, dict):
            return c
        keep = {k: c.get(k) for k in BOARD_SIG_KEYS}
        if c.get("digest"):   # a task's run-end digest (overhead S3): here, never in BOARD_SIG_KEYS, which card_hash reads
            keep["digest"] = c["digest"]
        keep["title"] = AGE_RE.sub("", str(c.get("title") or ""))
        # a skipper's run is in no ship (board-fixes): its report rides on its card, never a bar. Here only, not in
        # BOARD_SIG_KEYS, which card_hash reads: a snoozed card never wakes on a report
        keep["progress"] = c.get("progress")
        keep["rungs"] = c.get("rungs")   # S6: a rung that fires is a new version; here only, as `progress`
        return keep
    cols = [{"name": col.get("name"), "cards": [card(c) for c in col.get("cards") or []]} if isinstance(col, dict) else col
            for col in st.get("columns") or []]
    hdr = st.get("header") or {}
    # S12's ship facts and task reports can change with no card moving. Hash the sampled lease verdict,
    # progress and the ladder's set dates (`helm ship --due` moves no card), never the ticking
    # expiry or what moves with spend and the clock (eta, slip, est): a new report redeploys, not every poll.
    ships = [{"id": r.get("id"), "mode": r.get("mode"), "skipper": r.get("skipper"), "course": r.get("course"),
              "charterers": r.get("charterers"), "charter_names": r.get("charter_names"),   # S6: names, never a renewal's time
              "ladder": {k: (r.get("ladder") or {}).get(k) for k in ("due", "shipped")} if isinstance(r.get("ladder"), dict) else None,
              "bars": [{"id": b.get("id"), "progress": b.get("progress")}
                       for b in r.get("bars") or [] if isinstance(b, dict)]}
             for r in st.get("timeline") or [] if isinstance(r, dict)]
    return hashlib.sha256(json.dumps({"columns": cols, "needs_owner": hdr.get("needs_owner"), "stalled": hdr.get("stalled"),
                                       "stalls_old": hdr.get("stalls_old"), "wip_idle": hdr.get("wip_idle"),
                                       "ops": hdr.get("ops_sig"), "main_check_note": hdr.get("main_check_note"),
                                       "ships": ships,
                                       # the feed's order and reasons move with a step done or a Summary edited (no clock: `oldest`
                                       # is a branch tip's commit time)
                                       "queue": st.get("queue"),
                                       # a snooze or a done moves a card off the feed: a new version, as its keys say
                                       "later": sorted(str(r.get("key")) for r in st.get("later") or () if isinstance(r, dict)),
                                       # a drain's receipt (a refusal, a hail's verdict) may move no card, and live_push reaches
                                       # open tabs only: a page opened later reads it from a new version (the fix round, item 10)
                                       "receipts": sorted("%s %s" % (k, (v or {}).get("state") or (v or {}).get("status"))
                                                          for k, v in (st.get("receipts") or {}).items() if isinstance(v, dict) and not v.get("local_only")),
                                       "skippers": [{"id": k.get("id"), "scope": k.get("scope"), "health": k.get("health"), "gen": k.get("gen"),
                                                     "mode": k.get("mode"), "ships": k.get("ships"),
                                                     "asks": [a.get("key") for a in k.get("asks") or () if isinstance(a, dict)],
                                                     "updates": [AGE_RE.sub("", str(u[1])) for u in (k.get("updates") or ())[:4]
                                                                 if isinstance(u, (list, tuple)) and len(u) > 1]}
                                                    for k in st.get("skippers") or () if isinstance(k, dict)],
                                       "days": [{"date": d.get("date"), "landed": len(d.get("landed") or ()),
                                                 "finished": len(d.get("finished") or ()), "events": len(d.get("events") or ())}
                                                for d in st.get("days") or () if isinstance(d, dict)],
                                       # the day report holds no clock: `made` moves only when day-report writes (S16)
                                       "day_report": st.get("day_report"),
                                       "idea": st.get("idea"),
                                       "engine": engine_sig(eng)},
                                     ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()


BOARD_DEPLOYED = ("index.html", "state.json", "engine.json", "backlog.json", "figures.json")
# The board's data alone (the owner, 2026-12-13: "could we separate deployment of the page itself and the answers, so
# that answers can be deployed without the full page redeploys? the page should still redeploy fully on other
# changes"): while the page (board_page's shell, every snapshot left out) is the one last deployed whole, a change of
# cards, receipts or the Engine room sends these files alone and keeps index.html (deploy_data); the page reads them at
# load and every 30 s, but figures.json, the daily report's pictures, only when the state names one it lacks. A new shell, a new space, an unrecorded address, a whole deploy older than
# BOARD_SHELL_AGE (so its inlined first paint is never older than that) or no version of the space recorded on this
# Mac (board_deploy) sends the whole page.
BOARD_DATA = ("state.json", "engine.json", "backlog.json", "figures.json")
BOARD_SHELL_AGE = 86400


def board_version(space):
    """The board space's version this Mac published last (overview-version.txt, "<space> <version>"), or None. Both
    roads build on it: the data's create_version as its `parent`, the whole page's CLI deploy as its --base. Without
    it the CLI would build on its own last deploy and merge the data versions since line by line (one-line JSON both
    sides changed is a clash), and the data road meets `no_base` (deploy_data's docstring)."""
    try:
        sp, ver = (cache_root() / "overview-version.txt").read_text(encoding="utf-8").split()
    except (OSError, ValueError):
        return None
    return ver if sp == space else None


# A deploy goes again in the same pass only with this many seconds left before the pass's kill time (STALLS_DEADLINE,
# which the ask poll gives its board pass: BOARD_RESERVE's 240 s at most): the CLI's deploy runs 120 s at most
RETRY_LEFT = 125


def board_time_left():
    """Seconds before the pass is killed (STALLS_DEADLINE), or None for a run with no deadline (a hand-run; 0 or unset,
    as helmlib and the stall judge read it)."""
    try:
        dl = float(os.environ.get("STALLS_DEADLINE") or 0)
    except ValueError:
        dl = 0
    return dl - time.time() if dl else None


def board_may_retry():
    left = board_time_left()
    return left is None or left > RETRY_LEFT


# The pass's phase trail: the ask poll kills a board pass at its limit, which runs no `finally` and leaves no line, so the
# board writes where it is as it goes, to the file the poll names (HELM_BOARD_TRAIL, beside overview-*.txt), and the
# poll's timeout line says the phase it died in and the slowest ones before it. Unset (a hand-run, --scope), nothing is
# written. Names and seconds only: nothing a fence holds.
_TRAIL = {}


def board_phase(name):
    """Start the pass's phase NAME (None: the pass is done), closing the one before into the trail's `done`."""
    path = os.environ.get("HELM_BOARD_TRAIL")
    if not path:
        return
    now = time.time()
    if _TRAIL.get("phase"):
        _TRAIL.setdefault("done", []).append([_TRAIL["phase"], round(now - _TRAIL["since"], 1)])
    _TRAIL.update(phase=name, since=now)
    try:
        _write(Path(path), json.dumps(_TRAIL))
    except (OSError, ValueError):   # cq: silent-handler the trail only explains a kill: a pass never fails on it
        pass


def _figures_mark(d, space, write=False):
    """Whether D's figures.json is what SPACE holds already, as this Mac's last deploy of it recorded (WRITE records it).
    A data version keeps the files it is not sent, so pictures that did not change are not uploaded every pass."""
    f = cache_root() / "overview-figures.sha"
    try:
        now = "%s %s" % (space, hashlib.sha256((d / "figures.json").read_bytes()).hexdigest())
        if write:
            _write(f, now)
        return f.read_text(encoding="utf-8").strip() == now
    except (OSError, ValueError):
        return False


def board_data_alone(d, space, last, mark, out, role_mark=None, pass_role=""):
    """The pass's data alone (BOARD_DATA, board_deploy's data road), marking LAST with MARK once it went. True when the
    pass is done: the data went, or a create_version was tried and failed with too little time left for the whole page
    (board_may_retry: a whole deploy started this late would meet the pass's kill time mid-deploy; round 15's review),
    and the next pass, the record forgotten, goes whole at once (NoDataRoad). False when the whole page goes now,
    always after a refusal that took no time (NoDataRoad), else a late pass would wait on every pass while the shell
    mark stays fresh (round 16's review). Each outcome is a line in OUT."""
    try:
        board_deploy(d, tuple(f for f in BOARD_DATA if f != "figures.json" or not _figures_mark(d, space)), space, out)
        _write(last, mark)
        if role_mark:
            _write(role_mark, pass_role + "\n")
        _figures_mark(d, space, write=True)
        out.append("sheep: the board's data alone (%s)" % space)
        return True
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as e:
        import board_publish
        if board_publish.shared_space():
            out.append("sheep: shared board data held until the next poll: %s" % " ".join(str(e)[:160].split()))
            return True
        # folded: MCP's pretty-printed JSON carries newlines, each a piece of its own in the poll's joined line
        why, tried = " ".join(str(e)[:160].split()), not isinstance(e, NoDataRoad)
    # the outcome first and the cause last: the poll's log line is cut at 300 characters, and a cut cause still says
    # what happened (issue [board-late-line])
    if tried and not board_may_retry():
        out.append("sheep: the data alone did not go, the whole board next pass (too late): %s" % why)
        return True
    out.append("sheep: the data alone did not go, the whole board goes: %s" % why)
    return False


def board_cli_seen(cli, ok):
    """The version this Mac last read for CLI, kept across passes (overview-cli.txt): written on a read (OK not None),
    and on an unread one (a 15 s timeout on a loaded Mac) taken in its place when it names the same CLI, so a pass
    with no record still replaces (--replace) rather than deploy plain onto the CLI folder's own older base, which
    the data versions since have moved past (round 15's review). Returns OK, or what the kept read says."""
    f = cache_root() / "overview-cli.txt"
    try:
        if ok is not None:
            if cli in _SHEEP_READ and _SHEEP_VERSION.get(cli):   # a version read, never the record's stand-in
                _write(f, "%s %s\n" % (cli, ".".join(map(str, _SHEEP_VERSION[cli]))))
            return ok
        c, v = f.read_text(encoding="utf-8").rsplit(None, 1)
        t = tuple(int(x) for x in v.split("."))
        if c != cli or len(t) != 4:
            return ok
    except (OSError, ValueError):   # no kept read, or one that does not parse: the pass judges as unread
        return ok
    _SHEEP_VERSION[cli] = t
    return t >= SHEEP_PINS + (1,)


def board_deploy(d, files, space, out=None):
    """deploy_dir of the board's FILES, recording the version it made (board_version_keep). (uuid, url), or deploy_dir's
    exceptions. The data alone goes only on the version this Mac recorded (create_version's parent): with none it raises
    at once and the whole page goes. The whole page builds on the record (--base), else replaces the live version
    (--replace: the CLI reads the newest version itself, one list_versions inside its own timeout). A configured shared
    pin instead reads the server's live base on both roads, and a conflict waits for the next poll without replacement.
    The record is forgotten before each deploy and written again only once one returns, so a
    pass killed mid-deploy (the poll's board limit) or any failure leaves none, and the next deploy replaces. A whole
    deploy refused on its base (BaseRefused) goes again at once with --replace while the pass has time for it
    (board_may_retry; else the next pass replaces), never waiting a pass; any other failure (a
    cap, the network, no CLI) is raised as it came, so one pass makes one failed deploy (the landing review). A
    --replace whose newest-version read comes back empty (NoNewest) goes once with neither flag (time allowing), as
    before this record; one that fails on the way (ReplaceLost: the read or the deploy's call met the network or a
    server's 5xx) goes again once with --replace (time allowing), its uploads already staged. A CLI older than --base and --replace (sheep_pins) names no
    version and turns the data road off, a record or none. An unread version (a loaded Mac) takes the record as proof
    of a new enough CLI, else the version this Mac last read for it (board_cli_seen). OUT, the pass's log lines, is told
    when a refused base was replaced. Without a shared pin, two board runs at once (a hand-run beside the poll) can
    still cost one refused deploy and one --replace."""
    import board_publish
    shared = board_publish.shared_space()
    if board_publish.role() == "fallback" and not shared:
        raise board_publish.Unread("fallback needs helm/board-space for the existing page")
    if shared and shared != space:
        raise board_publish.Unread("the board pin differs from helm/board-space")
    data = "index.html" not in files
    base = board_publish.base_for_publish(space) if shared else board_version(space) if space else None
    import asklib
    cli = asklib.sheep_cli()
    if data and not cli:
        raise NoDataRoad("no spacesheep CLI on this Mac")
    if cli:
        ok = board_cli_seen(cli, sheep_pins(cli, lambda: asklib.sheep_env(cli)))
        if shared and ok is not True:
            raise board_publish.Unread("the shared board needs a CLI with --base support")
        # the data road needs a CLI whose whole deploys build on a version too: an older one's would go with no base
        # onto a live version the MCP client wrote, the refusal this record exists to end (the landing review)
        if data and ok is False:
            raise NoDataRoad("the data alone needs spacesheep %s or newer (%s)" % (
                ".".join(map(str, SHEEP_PINS)), sheep_version_words(cli)))
        if ok is None and base:
            # an unread version is no older CLI: a record was written only by one that read as new enough, so this
            # pass takes it as such, the --replace after a refused base or a failed data road included (else those
            # go plain, onto the CLI folder's own older base: the clash this record ends; round 13's review)
            _SHEEP_VERSION[cli] = SHEEP_PINS + (1,)
    if data and not base:
        raise NoDataRoad("no version of the space recorded on this Mac")
    if shared:
        note = board_publish.carry_actions(d, space, base)
        if note and out is not None:
            out.append(note)
    board_version_keep(space, {})
    got = {}

    def go(base, replace=True):
        return deploy_dir(d, files, space=space, title="Helm · board", message=time.strftime("%Y-%m-%d %H:%M"),
                          by="helm-board", base=base, got=got, replace=replace and not base)
    try:
        try:
            uuid, url = go(base)
        except BaseRefused:   # the data road never raises it: only a --base deploy does
            if shared:
                raise   # another publisher won: next poll reads its version and role again
            if not board_may_retry():
                raise
            uuid, url = go(None)
            if out is not None:   # whatever the live version held past the record is gone: the log says so, in
                # words true of every BaseRefused (a clash, no base, a short id), never that it moved (round 16's review)
                out.append("sheep: its recorded base was refused, so the whole board replaced the live version")
    except NoNewest:
        if not board_may_retry():
            raise
        uuid, url = go(None, replace=False)
    except ReplaceLost as e:
        if not board_may_retry():
            raise
        uuid, url = go(None)
        if out is not None:
            out.append("sheep: the whole board went at its second try: %s" % " ".join(str(e)[:80].split()))
    try:
        board_version_keep(str(uuid).strip(), got)
    except OSError:  # cq: silent-handler the deploy went; no record means the next deploy replaces, never a failed pass
        pass
    return uuid, url


def board_version_keep(space, got):
    """Record the version a deploy of the board's space made (GOT's "version"), or forget the last one when the
    server named none: a stale base would merge again, while none leaves the CLI its own."""
    f = cache_root() / "overview-version.txt"
    if space and got.get("version"):
        _write(f, "%s %s\n" % (space, got["version"]))
    else:
        try:
            f.unlink()
        except OSError:  # cq: silent-handler no record to forget
            pass


def backlog_empty(why):
    try:
        import backlog
        return backlog.empty(why)
    except Exception:  # noqa: BLE001 — a broken backlog module leaves the view empty, never the board
        return {"items": [], "projects": [], "sources": {"registry": why}, "fenced": {"repos": None, "items": None}}


def backlog_last(d):
    """The backlog the last pass wrote, judged again against today's registry and guards (one registry
    read, no subprocess), or an empty one: what the board shows until a fresh one is read. A repo made
    confidential or guarded since that pass leaves the page now, not when a fresh read next lands."""
    try:
        doc = json.loads((d / "backlog.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        doc = None
    if not isinstance(doc, dict):
        return backlog_empty("not read yet")
    try:
        import backlog
        return backlog.refence(doc, backlog.Fence(helmlib._common()))
    except (Exception, SystemExit):
        return backlog_empty("a required backlog input is unreadable")


def backlog_fresh(last=None):
    """The board's backlog: the starter's hourly pass where it ran here (backlog S4), else the board's own build.

    The build runs in a child of its own, never in the board's process (issue [backlog-s4-reads], [board-pass-load]):
    a supervisor in a session of its own runs `helm backlog --json` and kills its whole process group at its deadline,
    so a git or gh read the build started never outlives it. Under the ask poll (HELM_BOARD_POLL) the board never waits
    for it: it starts one when none runs and the last is over BACKLOG_EVERY old, and shows the last one finished while
    it is under _backlog_show_s() old and no older than LAST (the page's), else None (the last stays, judged again).
    A hand-run `helm board` waits for its build, or for the poll's when one runs (never a second beside it), up to
    HELM_BACKLOG_DEADLINE seconds (90), and returns None past it. On 2026-12-13 the poll's pass spent 39-90 s here of
    its 240 s, and every pass at load 20 timed out before it wrote the page."""
    if os.environ.get("PLAN_NO_BACKLOG"):
        return backlog_empty("reader disabled")
    try:   # the starter's hourly pass on this host wrote one: no build in the board's pass (backlog S4)
        import backlog
        doc = backlog.read_pass(backlog.Fence(helmlib._common()), time.time())
        if doc is not None:
            return doc
    except (Exception, SystemExit) as e:   # cq: broad-except a pass that will not read leaves the board's own build
        print("helm: the starter's backlog did not read (%s); the board builds its own" % type(e).__name__, file=sys.stderr)
    poll = bool(os.environ.get("HELM_BOARD_POLL"))
    deadline = _env_seconds("HELM_BACKLOG_DEADLINE", BACKLOG_CHILD_S if poll else 90.0)
    if poll:
        rec = _backlog_built()
        if (rec is None or time.time() - rec["at"] >= _env_seconds("HELM_BACKLOG_EVERY", BACKLOG_EVERY)) \
                and not _backlog_running():
            _backlog_start(deadline)
        # shown on every pass while young, not once: backlog_last's judging again drops the external rows (proposals,
        # evolve, tidy, bugs) a fresh build carries; never one older than the page's (a starter's pass gone stale)
        if rec is None or time.time() - rec["at"] >= _backlog_show_s(deadline) or _backlog_older(rec["doc"], last):
            return None
        return _backlog_judged(rec)
    before = _backlog_built()
    end = time.time() + deadline + 10   # a supervisor ends itself at its deadline; this only bounds a stuck one
    if _backlog_running():   # the poll's build: wait for it rather than start a second beside it
        while _backlog_running() and time.time() < end:
            time.sleep(0.5)
    else:
        proc = _backlog_start(deadline)
        if proc is None:
            return None
        try:
            proc.wait(timeout=deadline + 10)
        except subprocess.TimeoutExpired:
            pass
    rec = _backlog_built()
    if rec is None or (before is not None and rec["at"] == before["at"]):
        print("helm: the backlog missed its %gs deadline; the last one stays" % deadline, file=sys.stderr)
        return None
    return _backlog_judged(rec)


BACKLOG_EVERY = 900      # seconds between the poll's backlog builds (HELM_BACKLOG_EVERY): its reads were 2,000 git calls
BACKLOG_CHILD_S = 600    # the poll's child's deadline (HELM_BACKLOG_DEADLINE): it waits for no page, so it may take time


def _backlog_show_s(deadline):
    """How long the poll shows a finished build: two build intervals and a build's deadline, so one late or failed
    build never empties the page, and a build days old (the poll stopped) never comes back."""
    return 2 * _env_seconds("HELM_BACKLOG_EVERY", BACKLOG_EVERY) + deadline


def _backlog_older(doc, last):
    """True when the page's backlog (LAST) was built after DOC: both `as_of` are backlog's UTC isoformat, which sort.
    An empty page (backlog.empty: no fenced count, stamped when it was written) was built from nothing: never newer."""
    if not isinstance(last, dict) or not isinstance(last.get("fenced"), dict) or last["fenced"].get("items") is None:
        return False
    a, b = doc.get("as_of"), last.get("as_of")
    return isinstance(a, str) and isinstance(b, str) and a < b


def _env_seconds(name, default):
    try:
        v = float(os.environ.get(name) or default)
    except ValueError:
        return float(default)
    return v if 0 <= v < 3600 else float(default)   # nan, inf and a negative read as the default


def _backlog_files():
    root = cache_root()
    return root / "backlog-build.json", root / "backlog-build.pid"


def _backlog_built():
    """{"at", "doc"} the last child wrote, or None."""
    try:
        rec = json.loads(_backlog_files()[0].read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    ok = isinstance(rec, dict) and isinstance(rec.get("doc"), dict) and isinstance(rec.get("at"), (int, float)) \
        and not isinstance(rec["at"], bool)
    return rec if ok else None


def _backlog_judged(rec):
    """A child's build as the board shows it, as backlog.read_pass takes the starter's: whole (projected again) while the
    registry and guards read as they did when it started (its `sig`), else judged again by refence(), whose dropped
    external rows wait for the next build; a repo made confidential since leaves the page at once."""
    try:
        import backlog
        fence = backlog.Fence(helmlib._common())
        if rec.get("sig") and not (fence.torn or fence.blind) and rec["sig"] == backlog.pass_sig(fence):
            return backlog.shown(rec["doc"], fence)
        return backlog.refence(rec["doc"], fence)
    except (Exception, SystemExit):
        return backlog_empty("a required backlog input is unreadable")


def _backlog_unlink_own(pidf):
    """Remove the pid file only while it names this process: a hand run's or another pass's build keeps its own."""
    try:
        if int(float(pidf.read_text(encoding="utf-8").split()[0])) == os.getpid():
            pidf.unlink()
    except (OSError, ValueError, IndexError):
        pass


def _backlog_running():
    """True while a supervisor this host started lives: its pid file names a live process, younger than its deadline
    and a margin (a pid reused after a reboot is no build)."""
    return _pidfile_live(_backlog_files()[1])


def _pidfile_live(pidf):
    """True while PIDF ("<pid> <until>") names a live process and its time is not past (backlog's and Reports' child)."""
    return _pidfile_rec(pidf) is not None


def _pidfile_rec(pidf):
    """The words after "<pid> <until>" (Reports' child adds its key) while PIDF names a live process and its time is not
    past, else None."""
    try:
        words = pidf.read_text(encoding="utf-8").split()
        pid, until = float(words[0]), float(words[1])
        os.kill(int(pid), 0)
    except (OSError, ValueError, IndexError, OverflowError):
        return None
    return words[2:] if time.time() < until else None


def _backlog_start(deadline):
    """Start the supervisor in a session of its own; its Popen, or None when it would not start."""
    out, pidf = _backlog_files()
    cmd = shlex.split(os.environ.get("HELM_BACKLOG_CMD") or "") or \
        [sys.executable, str(HERE.parent / "libexec" / "helm"), "backlog", "--json"]
    # -c puts the working directory first on sys.path: dropped, so a hand run from a folder holding `html.py` imports
    # the standard library's, never that file
    sup = [sys.executable, "-c", "import sys; sys.path[:] = [p for p in sys.path if p]; sys.path.insert(0, sys.argv[1]); import helm_render; "   # cq: path-load the supervisor imports this module from its own folder
           "helm_render.backlog_supervise(sys.argv[2], float(sys.argv[3]), sys.argv[4], sys.argv[5:])",
           str(HERE), str(out), str(deadline), str(pidf)] + cmd
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        # the supervisor's own errors (an import that fails) go to a log beside the build, never the board's stderr;
        # the build's stderr stays captured in the supervisor, which may name a confidential path
        with open(out.with_name("backlog-build.log"), "w", encoding="utf-8") as log:
            proc = subprocess.Popen(sup, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=log,
                                    start_new_session=True)
    except OSError as e:
        print("helm: the backlog build did not start (%s)" % type(e).__name__, file=sys.stderr)
        return None
    _write(pidf, "%d %d\n" % (proc.pid, time.time() + deadline + 60))
    return proc


def backlog_supervise(out, deadline, pidf, cmd):
    """The backlog child's supervisor, the leader of its own process group: CMD's JSON doc into OUT as {"at", "doc"};
    a build that fails writes the fixed unreadable doc (the board's page says so, never the error's text); past
    DEADLINE the whole group is killed, the build's git and gh reads with it, and OUT is left as it was."""
    out, pidf = Path(out), Path(pidf)
    env = {k: v for k, v in os.environ.items() if k not in ("STALLS_DEADLINE", "HELM_BOARD_POLL")}
    def fence_sig():   # what the build's fencing depends on
        try:
            import backlog
            return backlog.pass_sig(backlog.Fence(helmlib._common()))
        except (Exception, SystemExit):   # cq: broad-except no signature: the board judges the build again
            return None
    sig = fence_sig()
    try:
        os.nice(10)   # a background build gives way to the sessions and the board's own pass
    except OSError:
        pass
    try:
        p = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=deadline, env=env)
        doc = json.loads(p.stdout) if p.returncode == 0 else None
    except subprocess.TimeoutExpired:
        _backlog_unlink_own(pidf)
        os.killpg(os.getpgrp(), signal.SIGKILL)   # this process too: nothing of the build is left running
        return
    except (OSError, ValueError):
        doc = None
    if not isinstance(doc, dict):
        doc = backlog_empty("a required backlog input is unreadable")
    # the registry or guards changed while it ran and have not changed back: no signature, judged again (a change and
    # a change back, both during the build, still match: the board takes the build whole)
    if sig != fence_sig():
        sig = None
    try:
        _write(out, json.dumps({"at": time.time(), "sig": sig, "doc": doc}, ensure_ascii=False, sort_keys=True))
    finally:
        _backlog_unlink_own(pidf)


def page_state(st):
    """ST as the deployed page has it: without the `local_only` waits, whose answers another host may save and say."""
    rcpts = {k: v for k, v in (st.get("receipts") or {}).items() if not (isinstance(v, dict) and v.get("local_only"))}
    return dict({f: v for f, v in st.items() if f != "receipts"}, **({"receipts": rcpts} if rcpts else {}))


def local_view(st):
    """ST, the owner's whole board (helm/board-guarded absent or `whole`), as this host keeps it: overview/state.json and
    index.html, which the VS Code extension and the local server read and any session on the host can, and `helm board
    --json`. Every `fenced` card (a guarded repo's poll, doc or main-red card) is stripped as strip_guarded strips one;
    a doc group naming one leaves `queue` (its keys go to the other cards'), a Later row naming one keeps its digest
    alone, a Skippers ask of a guarded repo goes, and the receipts are a stripped board's. The deployed page alone
    holds the whole cards (the confidential-cards review, round 2: the shared caches sit outside every scope's fence).
    A board that strips already returns ST unchanged."""
    if helmlib.board_strips():
        return st
    st = copy.deepcopy(st)
    salt, remap = None, {}
    for col in st.get("columns") or ():
        for c in col.get("cards") or ():
            if not c.get("fenced"):
                continue
            salt = salt or guard_salt()
            old = c.get("key")
            key, h = guarded_digests(c, salt)
            for k in GUARDED_DROP:
                c.pop(k, None)
            c["title"], c["guarded"], c["hash"] = "guarded — open it", True, h
            if c.get("repo"):
                c["repo"] = "guarded"
            if key:
                c["key"] = key
                if old:
                    remap[old] = key
    q = st.get("queue")
    if isinstance(q, dict) and remap:
        moved, docs = [], []
        for g in q.get("docs") or ():
            items = g.get("items") or []
            if any(k in remap for k in items):
                moved += [remap.get(k, k) for k in items]
            else:
                docs.append(g)
        q["docs"] = docs
        groups = [[n, [remap.get(k, k) for k in ks]] for n, ks in q.get("groups") or ()]
        if moved:
            other = next((g for g in groups if g[0] == "other"), None)
            if other is None:
                groups.append(["other", moved])
            else:
                other[1] += moved
        q["groups"] = groups
    for r in st.get("later") or ():
        if isinstance(r, dict) and r.get("key") in remap:
            r["key"], r["title"] = remap[r["key"]], "guarded — open it"
            if r.get("repo"):
                r["repo"] = "guarded"
    for k in st.get("skippers") or ():
        if isinstance(k, dict) and isinstance(k.get("asks"), list):
            k["asks"] = [a for a in k["asks"] if not (isinstance(a, dict) and (a.get("key") in remap or a.get("doc") in remap
                                                                               or helmlib.guarded(a.get("repo") or "")))]
    if st.get("receipts"):
        rc = public_receipts(st["receipts"], strip=True)
        if rc:
            st["receipts"] = rc
        else:
            st.pop("receipts", None)
    return st


# The deployed page's own folder: while helm/board-guarded leaves the owner's board whole its files hold every guarded
# card whole, so they exist only for the deploy and are removed after it (overview's `finally`); the shared overview/
# folder holds local_view's copy, with the `local_only` waits the deployed page leaves out. deploy_dir copies them into its `deploy/` beside them, removed alike.
BOARD_WHOLE_DIR = "overview-whole"


def board_whole_clear(w):
    for f in BOARD_DEPLOYED:
        for p in (w / f, w / "deploy" / f):
            try:
                p.unlink()
            except OSError:
                pass


def overview(deploy=False, as_json=False):
    if not deploy or as_json or os.environ.get("PLAN_NO_DEPLOY"):
        return _overview(deploy, as_json)
    import board_publish
    board_whole_clear(cache_root() / BOARD_WHOLE_DIR)   # an early standby/refusal clears a killed pass's files too
    held = None
    with contextlib.ExitStack() as stack:
        # the publisher's refusals alone are a hold; an error of the render itself fails the command
        try:
            publisher = board_publish.role()
            if publisher is None and (cache_root() / "overview-space.txt").is_file() and not board_publish.own_pin(cache_root()):
                raise board_publish.Unread("this host only reads the shared board; helm/board-publisher names a backup")
            if publisher == "fallback":
                space = board_publish.shared_space()
                if not space:
                    raise board_publish.Unread("fallback needs helm/board-space for the existing page")
                clock = board_publish.published()
                if not clock.get("configured") or not (board_publish.may_publish(clock, publisher) or (
                        clock.get("role") == "manual" and board_publish.own_manual(clock, publisher, board_publish.live_base(space), space))):
                    raise board_publish.Standby("the primary's published board is fresh; fallback stands by")
            stack.enter_context(board_publish.narrowed(publisher))
        except board_publish.Standby as e:
            held = "sheep: %s" % e
        except board_publish.Unread as e:
            held = "sheep: board publication held — %s" % e
        if held is None:
            try:
                return _overview(deploy, as_json)
            except (board_publish.Unread, board_publish.Standby) as e:
                return ["sheep: board publication held — %s" % e]
    return _overview(deploy=False) + [held]   # the local page an --open shows is written all the same


def _overview(deploy=False, as_json=False):
    OPS_READ.clear()
    _REPORTS_NOTE.clear()
    _MEMO_NOTE.clear()
    _TRAIL.clear()   # one pass's trail, a second overview in this process included
    board_phase("hosts")
    hp = None if as_json else hosts_start()   # hosts' reads run beside overview_state's, inside the poll's board budget
    st = overview_state()
    if as_json:   # printed to whoever asked, a session among them: this host's copy (local_view)
        return json.dumps(local_view(st), ensure_ascii=False, sort_keys=True)
    board_phase("engine")
    try:   # a stubbed overview_state leaves OPS_READ empty: engine_state reads ops itself
        eng = engine_state(dict(OPS_READ), hosts=hp)
    except Exception as e:  # noqa: BLE001 — the unattended board never ends in a traceback: the room reads unread
        print("helm: the Engine room's document failed (%s): every source unread" % type(e).__name__, file=sys.stderr)
        hosts_collect(hp)
        eng = {"at": time.time(), "sources": {k: {"state": "unread", "at": None} for k in ENGINE_SOURCES}}
    d = cache_root() / "overview"
    # a pass killed mid-deploy (the poll's board limit kills, running no `finally`) left the last whole files: gone first,
    # whatever the key says now (round 3's review)
    board_whole_clear(cache_root() / BOARD_WHOLE_DIR)
    deploy = deploy and not os.environ.get("PLAN_NO_DEPLOY")
    # the deploy's source: a folder of its own, gone after it. overview/ keeps this host's copy, `local_only` waits and all
    whole = not helmlib.board_strips()
    w = cache_root() / BOARD_WHOLE_DIR if deploy else d

    def deployed():
        pg = page_state(st)
        return pg if whole else local_view(pg)

    def put_state():
        _write(d / "state.json", json.dumps(local_view(st), ensure_ascii=False, sort_keys=True))
        if deploy:
            _write(w / "state.json", json.dumps(deployed(), ensure_ascii=False, sort_keys=True))

    def put_page():
        _write(d / "index.html", board_page(local_view(st), "Helm · board", eng, bl))
        if deploy:   # its receipts are named: left out, board_page reads this host's own, `local_only` waits among them
            pg = deployed()
            _write(w / "index.html", board_page(pg, "Helm · board", eng, bl, receipts=pg.get("receipts") or {}))

    def put_json(name, doc):
        for f in {d, w} if deploy else {d}:
            _write(f / name, json.dumps(doc, ensure_ascii=False, sort_keys=True))
    # The board's own files go first, with the last backlog: the backlog's reads (gh, ci-provider,
    # every claude/* ref) may outlast the ask poll's budget, which must never cost the asks and
    # stalls their page (backlog S1's landing review).
    board_phase("files")
    bl = backlog_last(d)
    put_state()
    put_json("engine.json", eng)
    put_json("backlog.json", bl)   # the deploy reads every BOARD_DEPLOYED file
    try:
        figs = day_brief.pictures(st.get("days"))
    except Exception as e:   # noqa: BLE001  # cq: broad-except pictures that will not read cost themselves, never the board
        print("helm board: the report's pictures did not read (%s)" % type(e).__name__, file=sys.stderr)
        figs = {}
    put_json("figures.json", figs)
    put_page()
    board_phase("backlog")
    fresh = backlog_fresh(bl)
    if fresh is not None:
        bl = fresh
        put_json("backlog.json", bl)
        put_page()
    out = ["overview: %s — %d need %s" % (d / "index.html", st["header"]["needs_owner"], st["header"]["owner"])]
    note = list(_MEMO_NOTE) + list(_REPORTS_NOTE)   # last, after the deploy's outcome, which the poll's 300-character cut must keep
    if not deploy:
        board_phase(None)
        return out + note
    board_phase("deploy")
    try:
        return board_pass(st, eng, bl, w, out, put_state, put_page) + note
    finally:
        board_phase(None)
        board_whole_clear(w)


def board_pass(st, eng, bl, w, out, put_state, put_page):
    """overview's deploy: ST, ENG and BL as written, W the deploy's source (BOARD_WHOLE_DIR)."""
    pin = cache_root() / "overview-space.txt"
    # ask poll deploys every 5 min: a board whose cards are what the pinned page shows already is
    # not deployed again (landing review 10: ~288 versions a day otherwise), but at least hourly, so
    # the ages and the week line the check leaves out never go stale for long
    sig = hashlib.sha256((board_sig(st, eng) + json.dumps({k: v for k, v in bl.items() if k != "as_of"}, sort_keys=True)).encode()).hexdigest()
    last = cache_root() / "overview-deployed.sha"
    try:
        space = pin.read_text(encoding="utf-8").strip() or None
    except (OSError, ValueError):
        space = None
    import board_publish
    shared = board_publish.shared_space()
    if shared:
        space = shared   # the configured shared pin wins over a host's old local space
        clock = board_publish.published()
        if not clock.get("configured"):
            raise board_publish.Unread("the shared board has no published clock")
        live = board_publish.live_base(space)
        mask = board_publish.publication_mask(board_publish.role())
    role_mark = cache_root() / "overview-role.txt"   # who made this host's last deploy: a poll's role, or `manual`
    pass_role = (board_publish.role() or "manual") if os.environ.get("HELM_BOARD_POLL") else "manual"
    try:
        same = bool(
            space
            and board_url_recorded(space)
            and last.read_text(encoding="utf-8").strip() == f"{space} {sig}"
            and time.time() - last.stat().st_mtime < 3600
        )
    except (OSError, ValueError):
        same = False
    if shared and (clock.get("role") != board_publish.role() or board_version(space) != live or clock.get("mask") != mask):
        same = False   # the primary resumes at once after a fallback publication
    try:
        if pass_role != "manual" and role_mark.read_text(encoding="utf-8").strip() == "manual":
            same = False   # a by-hand deploy left its stamp: the poll puts its own back at once
    except (OSError, ValueError):   # cq: silent-handler no record of who deployed last: the page stands as it is
        pass
    # the hold before the unchanged check: a resume must redeploy the page that still says
    # "paused" though no card moved (landing review: up to an hour of a stale note otherwise)
    before = st.get("header", {}).get("sheep")
    held = budget_hold(st) if space else None   # a board never deployed has no pin yet: it goes once
    now = st.get("header", {}).get("sheep")
    if now != before:   # the crossing (the deployed page says it, the log once) or the resume
        put_state()
        put_page()
    if held:
        # the poll's log says the pause once, at the crossing; a hand-run says why nothing deployed
        if now != before or not os.environ.get("HELM_BOARD_POLL"):
            out.append("sheep: " + held)
        return out
    if same and now == before:
        out.append("sheep: unchanged since the last deploy (%s)" % space)
        return out
    if now and now != before:
        out.append("sheep: " + now + " (after this deploy)")
    st["publication"] = {"at": time.time(), "guarded": "strip" if helmlib.board_strips() else "whole",
                         "role": pass_role}
    if shared:
        st["publication"]["mask"] = mask
    put_state()
    put_page()
    shell = hashlib.sha256(board_page(st, "Helm · board", eng, bl, True).encode()).hexdigest()
    shell_mark = cache_root() / "overview-shell.sha"
    try:
        data_only = bool(space and board_url_recorded(space) and now == before
                         and shell_mark.read_text(encoding="utf-8").strip() == f"{space} {shell}"
                         and time.time() - shell_mark.stat().st_mtime < BOARD_SHELL_AGE)
    except (OSError, ValueError):
        data_only = False
    if shared and board_version(space) != live:
        data_only = False   # another publisher's shell is not this host's kept shell
    if data_only and board_data_alone(w, space, last, f"{space} {sig}", out, role_mark, pass_role):
        return out
    try:
        uuid, url = board_deploy(w, BOARD_DEPLOYED, space, out)
        uuid = str(uuid).strip()
        _write(pin, uuid)
        clean_url = clean_board_url(url)
        _write(cache_root() / "overview-url.txt", json.dumps({"space": uuid, "url": clean_url}) + "\n")
        now_url = deployed_board_url()
        if st.get("header", {}).get("board_url") != now_url:
            st.setdefault("header", {})["board_url"] = now_url
            put_state()
            put_page()
        _write(last, f"{uuid} {sig}")
        _write(role_mark, pass_role + "\n")
        _write(shell_mark, f"{uuid} {shell}")
        _figures_mark(w, uuid, write=True)
        out.append("sheep: %s" % (url or uuid))
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as e:
        out.append("sheep: deploy failed — %s" % " ".join(str(e).split()))   # one line: the poll joins the lines it reads
    return out


# ---------------------------------------------------------------------------- the Engine room's document

# docs/engine-room-2026-11-02.md S3: the poll's five reads for the Engine room — lighthouse's `hosts --json`, `ops
# status --json` and `ops intake --json` (the last two the board's own reads, once each), the config dir's
# lighthouse/ci-budgets.json and the log dir's ci-budget-alarms.json — each through the page's own field allowlist
# (ENGINE_ALLOW, not helmlib.public(), which filters a ship's plan only), written as engine.json beside state.json.
# The page's adapter (engine_adapter.js) maps it onto what the view draws. Each source carries its own read state and
# `at` under `sources`: `ok`, `off` (no desk, no file on this host) or `unread` (the read failed), so the page says
# unread where a source did not read, never zero (the design's reviews.md, finding 10).
# What the allowlist keeps: names, numbers and the tools' own fixed words (a pin's `by` as a session's first 8, as
# S4's hosts cuts it). It drops a login's home, env, email and same_as; a run's session; a guarded repo's runs and
# entries (engine_guard: counted, never listed); an entry's args, env, note and caller (hosts drops those first); a budget's user, org and
# org_slug and every `why` the desk prints (a path under the home folder: reviews.md, finding 4); an intake card's url,
# slug, label and scope. Every string that passes is cut of anything that reads as a path or an address.
_V = True    # a scalar (a string, a number, a bool, null) or a list of scalars
_HIST = "history"   # a list of samples, each a list of numbers
ENGINE_ALLOW = {
    "hosts": {
        "at": _V, "here": _V,
        "hosts": {"*": {
            "host": _V, "os": _V, "role": _V, "at": _V, "no_sample": _V, "source": _V, "builder": _V, "ci": _V,
            "load": {"per_core_5m": _V}, "mem": {"avail": _V, "swap_gb": _V, "swap_total_gb": _V, "rate": _V},
            "headroom": {"room": _V, "reason": _V, "near": _V},
            "limits": {"cap": _V, "avail": _V, "swap": _V, "rate": _V, "battery": _V, "swapuse": _V, "disk": _V, "load_max": _V,
                       "segments": _V, "high_slot_below": _V},
            "slots": {"cap": _V, "busy": _V, "reserved": _V},
            "fence": {"confined": _V, "unreadable": _V, "runs_unread": _V},
            "runs": [{"topic": _V, "repo": _V, "login": _V, "state": _V, "prio": _V, "started": _V,
                      "confidential": _V}],   # names-open S10: engine_guard drops a marked one
            "records": {"stale": _V, "oldest_days": _V},
            "features": _V,   # S4's: absent until it lands
            "login_holds": {"*": _V},   # {entry: words}: what this host leaves unclaimed for login room
            "history": _HIST}},
        "queue": {"entries": [{"qid": _V, "topic": _V, "repo": _V, "state": _V, "priority": _V, "kind": _V, "host": _V,
                               "prefer": _V, "prefer_off": _V, "running_on": _V, "queued_at": _V, "ship_at": _V, "claimed_at": _V,
                               "claimed_by": _V, "attempts": _V, "needs": _V, "last_refusal": _V,
                               "start_hold": _V, "start_hold_on": _V, "finish_hold": _V, "wip_hold": _V,
                               "refused_by": {"*": _V}, "after": _V,
                               "pin_kind": _V, "pin_why": _V, "pinned_why": _V, "by": _V, "pin_login": _V,   # S4 + pin-why
                               "model_why": _V, "account_why": _V,
                               "ran_on": _V, "relayed_at": _V,   # a relayed entry's (ask-resume-road S1)
                               "park": _V, "uncertain": _V, "unseen_s": _V, "confidential": _V}],
                  "dropped": _V, "local_only": _V, "fence_unreadable": _V, "unreadable": _V, "guard_unread": _V, "relayed": _V,
                  "parked": _V, "built": _V},   # built: park-prevention S5's built work, counted apart
        "logins": [{"label": _V, "eligible": _V, "primary": _V, "parked": _V, "why": _V, "sampled": _V,
                    "limits": {"plan": _V, "five_hour": _V, "five_hour_resets": _V, "seven_day": _V,
                               "seven_day_resets": _V, "fable_week": _V}}],
        "records": {"stale": _V, "oldest_days": _V},
        "ref": {"unreadable": _V, "offline": _V}},
    "ops": {"row": {"host": _V, "as_of": _V, "partial": _V,
                    "budget": {"*": {"state": _V, "used": _V, "week_used": _V, "unit": _V, "net_amount": _V,
                                     "cap": _V, "share": _V}}},
            "age_s": _V, "stale": _V},
    "budgets": {"reserve": _V, "accounts": {"*": {"provider": _V, "reserve": _V, "month_credits": _V,
                                                  "month_minutes": _V, "margin": _V, "week_share": _V}}},
    "alarms": {"*": {"level": _V, "issue": _V, "since": _V}},
    "intake": {"open": [{"repo": _V, "number": _V, "kind": _V, "created": _V, "author": _V}], "guarded": {"*": _V}},
    # S5: the logins' burn from usage-report's plan samples, a series per login id (its 8-character prefix, as the
    # report names it) of [at, week %, five-hour %]
    "usage": {"days": _V, "logins": [{"id": _V, "plan": _V, "points": "series"}]},
}
# lighthouse's bin/hosts' scrub, in its order (URLISH, PATHISH, ADDRISH; PATHISH is dispatch-queue's, the gate's), and a
# path after any other punctuation: a second layer over what hosts cut already, never weaker than it
ENGINE_URLISH = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*://\S+|git@\S+")
ENGINE_PATHISH = re.compile(r"(?:^|(?<=[\s(\[\"'=,:`<|;>{}]))(?:~/|/[A-Za-z])[^\s,;)\]\"'`>|]*")
ENGINE_ADDRISH = re.compile(r"[^\s@()<>\"',;]+@[^\s@()<>\"',;]+")


def _scalar(v):
    if isinstance(v, str):
        return ENGINE_ADDRISH.sub("<address>", ENGINE_PATHISH.sub("<path>", ENGINE_URLISH.sub("<url>", v)))[:240]
    return v if v is None or isinstance(v, (bool, int, float)) else None


# S16 of the issue loop (docs/issue-loop-2026-11-21.md): what of a day-report's report.json the board's Day report may
# hold, as ENGINE_ALLOW does for the Engine room: another person reads the board. Kept: reasons, titles, repo, host and
# login names, times, the report's own cost strings (list and effective, R14), counts and a pull request's address.
# Dropped: session ids and branches as fields, raw costs, the fence and guard digests, and anything day-report adds
# later. An owner row's outcome may still say "on <branch>": the report's own words, as its page shows them.
_PR_URL = "pr-url"   # a GitHub pull request's address, the one URL a report's row may carry
PR_URL_RE = re.compile(r"^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/pull/\d+$")
_COUNTED = {"sessions": _V, "calls": _V, "cost_text": _V}
_LABELLED = {"count": _V, "labels": {"*": _V}}
DAY_ALLOW = {
    "day": _V, "weekday": _V, "tz": _V, "made": _V,
    "usage": {"state": _V, "not_read": _V},
    "sources": [{"name": _V, "state": _V, "detail": _V}],
    "counts": {"owner": _V, "dispatched": _V, "unstated": _V, "reason_unread": _V, "owner_unconfirmed": _V,
               "cost_pending": _V, "confidential_cost_pending": _V, "guarded_cost_pending": _V,
               "unread_held_cost_pending": _V, "tools": _V, "confidential": _V, "guarded": _V, "unread_held": _V,
               "needs": _V},
    "spend": {"all": _V, "owner": _V, "dispatched": _V, "list": {"all": _V, "owner": _V, "dispatched": _V}},
    "tools": _COUNTED, "confidential": _COUNTED, "guarded": _COUNTED, "unread_held": _COUNTED,
    "needs": [{"text": _V, "detail": _V, "pr_url": _PR_URL}],
    "owner": [{"name": _V, "repo": _V, "host": _V, "start": _V, "end": _V, "cost_text": _V, "state": _V,
               "outcome": _V, "started": _V, "pr_url": _PR_URL}],
    "dispatched": [{"id": _V, "name": _V, "reason": {"kind": _V, "ref": _V, "text": _V, "by": _V}, "repo": _V,
                    "host": _V, "login": _V, "start": _V, "end": _V, "cost_text": _V, "state": _V, "outcome": _V,
                    "pr": _V, "pr_url": _PR_URL}],
    "logbook": {"opened": _LABELLED, "closed": _LABELLED, "open": {"count": _V}},
    "fixed": {"headline": _V, "state": _V, "unattended": _V, "total": _V, "hidden": _V,
              "last_week": {"unattended": _V, "total": _V},
              "rows": [{"kind": _V, "ref": _V, "title": _V, "road": _V, "landing": _V, "pr_url": _PR_URL}]},
    "machine_open": {"state": _V, "count": _V, "confidential": _V, "guarded": _V, "unread_held": _V,
                     "rows": [{"ref": _V, "class": _V, "kind": _V, "title": _V, "opened": _V}]},
    "backlog": {"state": _V, "why": _V, "days": _V, "hidden": _V, "filer_state": _V, "filer_why": _V,
                "repos": [{"repo": _V, "line": _V, "state": _V, "armed": _V, "days": _V, "live": _V,
                           "bound": _V, "fixed": _V, "over": _V, "over_twice": _V, "latent": _V,
                           "held": _V, "unsorted": _V, "filed": _V, "forgotten": _V, "unread": _V,
                           "as_of": _V, "stale": _V,
                           "filer": {"state": _V, "line": _V,
                                     "not_here": {"host": _V, "landed": _V, "brief": _V},
                                     "own_diff_b": _V, "comment_left": _V, "refusals": _V,
                                     "unfixed_refusals": _V, "unread_refusals": _V}}]},
}


def _day_repo(p):
    """An owner row's repo as a label, before the path scrub: day-report writes usage-report's project label, which
    is a path outside a repo (`~/projects`, `/private/…`), and every path would read one `<path>` group."""
    if not isinstance(p, str):
        return p
    p = p.strip().rstrip("/")
    if "/projects/" in p:
        return p.split("/projects/", 1)[1].split("/", 1)[0] or "(projects folder)"
    if p == "~/projects" or p.endswith("/projects"):
        return "(projects folder)"
    return "(outside a repo)" if p.startswith(("~", "/")) else p


def _day_pick(rep):
    owner = rep.get("owner") if isinstance(rep, dict) else None
    if isinstance(owner, list):
        rep = dict(rep, owner=[dict(o, repo=_day_repo(o.get("repo"))) if isinstance(o, dict) else o for o in owner])
    return engine_pick(rep, DAY_ALLOW)


def day_reports(blind: bool) -> dict:
    """The board's `day_report`: the last days' report.json from day-report on this Mac, through DAY_ALLOW (dayview)."""
    return dayview.read(helmlib.peer("day-report"), _day_pick, blind)


def engine_pick(v, spec):
    """`v` kept to what `spec` names (ENGINE_ALLOW's shape): a dict keeps its listed keys (`*` stands for every key,
    a host's name or a budget's), a list each item by the one spec, a scalar as itself, cut of paths. A value of the
    wrong shape is dropped (None in a list, absent in a dict), never passed through."""
    if spec is _V:
        if isinstance(v, list):
            return [x for x in (_scalar(y) for y in v) if x is not None]
        return _scalar(v)
    if spec == "series":   # S5's usage points: the history's shape, a longer series, finite numbers only
        return [[x if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) else None for x in p]
                for p in v if isinstance(p, list)][-ENGINE_USAGE_POINTS:] if isinstance(v, list) else None
    if spec == _PR_URL:
        return v if isinstance(v, str) and PR_URL_RE.match(v) else None
    if spec == _HIST:
        return [[x if isinstance(x, (int, float)) and not isinstance(x, bool) else None for x in p]
                for p in v if isinstance(p, list)][-48:] if isinstance(v, list) else None
    if isinstance(spec, list):
        return [engine_pick(x, spec[0]) for x in v if isinstance(x, dict)] if isinstance(v, list) else None
    if not isinstance(v, dict):
        return None
    out = {}
    for k, x in v.items():
        sub = spec.get(k, spec.get("*")) if isinstance(k, str) else None
        if sub is None:
            continue
        kept = engine_pick(x, sub)
        if kept is not None or x is None:
            out[_scalar(k) if "*" in spec and k not in spec else k] = kept
    return out


ENGINE_SOURCES = ("hosts", "ops", "budgets", "alarms", "intake", "usage")
ENGINE_USAGE_DAYS = 7      # the logins chart's span
ENGINE_USAGE_STEP = 3600   # one point per login an hour: the newest sample of each hour
ENGINE_USAGE_POINTS = ENGINE_USAGE_DAYS * 24 + 1
ENGINE_USAGE_TAIL = 1 << 20   # bytes: the first window read from a sample file's end, doubled until it reaches the span
ENGINE_USAGE_TIMEOUT = 20   # s: the usage read's child, abandoned past it (engine_usage_bounded)


def _usage_tail(f, since):
    """The lines of sample file F from the first that may fall in the window: read from the file's end, the window
    doubled until its first line that reads is older than SINCE, or the file's start. usage-report appends each file
    in time order, so the history before the window is never parsed (it grows for good; 1069's item 8); a line out of
    order across that boundary is the one thing missed, and the hour's newest sample is all the chart keeps."""
    with open(f, "rb") as fh:
        size = fh.seek(0, os.SEEK_END)
        want = ENGINE_USAGE_TAIL
        while True:
            start = max(0, size - want)
            fh.seek(start)
            lines = fh.read(size - start).decode("utf-8", errors="replace").splitlines()
            if start == 0:
                return lines
            lines = lines[1:]   # the first is cut by the window: never parsed as a whole line
            for line in lines:
                try:
                    t = float(json.loads(line)["t"]) / 1000.0
                except (ValueError, KeyError, TypeError):
                    continue
                if math.isfinite(t):
                    if t < since:
                        return lines
                    break
            want *= 2


def engine_usage(now=None):
    """(doc, state, at) for the logins chart (S5): usage-report's plan samples (`<data>/*/limits.jsonl`, `usage-report
    sample`'s, every host's that reached this one) of the last ENGINE_USAGE_DAYS, a series per login id of [at, week %,
    five-hour %], the newest sample of each hour. `off` where plumb's usage-report is absent; `unread` where its data
    folder or every sample file will not read; a percent a sample lacks stays null, never 0. USAGE_DATA stands in for
    the folder (usage-report's own variable)."""
    now = time.time() if now is None else now
    try:
        d = os.environ.get("USAGE_DATA")
        if d:
            data = Path(d)
        else:
            p = helmlib.peer("usage-report")
            if not p:
                return None, "off", None
            data = Path(_load_source("usage_report", p).data_dir())
    except Exception:   # cq: broad-except its config will not read: unread, never none
        return None, "unread", None
    files = sorted(glob.glob(str(data / "*" / "limits.jsonl")))
    if not files:
        return None, "unread", None
    since, series, newest, read = now - ENGINE_USAGE_DAYS * 86400, {}, None, 0
    for f in files:
        try:
            lines = _usage_tail(f, since)
            read += 1
        except OSError:
            continue
        for line in lines:
            try:
                r = json.loads(line)
                t = float(r["t"]) / 1000.0
                if not math.isfinite(t):
                    continue   # a NaN or an infinity passes every window test and fails the hour's int()
            except (ValueError, KeyError, TypeError):
                continue
            acct = r.get("account")
            if r.get("src") not in ("cache", "exhaustion") or not isinstance(acct, str) or not acct or t < since or t > now + 600:
                continue
            lim = r.get("limits") if isinstance(r.get("limits"), dict) else {}

            def pct(k):
                v = (lim.get(k) or {}).get("percent") if isinstance(lim.get(k), dict) else None
                # a NaN would reach engine.json as a bare NaN, which the page's JSON.parse refuses
                return v if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None
            s = series.setdefault(acct[:8], {"plan": None, "plan_t": 0, "hours": {}})
            if r.get("plan") and isinstance(r["plan"], str) and t >= s["plan_t"]:
                s["plan"], s["plan_t"] = r["plan"], t   # the newest sample's plan, in any file order
            # each window's newest reading in the hour, whichever file held it: an exhaustion point carries one window,
            # and the hour keeps the other's (the build review's round 2: the files' order decided it)
            cell = s["hours"].setdefault(int(t // ENGINE_USAGE_STEP), {"t": t, "week": (-1, None), "five": (-1, None)})
            cell["t"] = max(cell["t"], t)
            newest = max(newest or 0, t)   # the source's time is its newest sample's, never a file's mtime (a sync moves those)
            for name, v in (("week", pct("weekly_all")), ("five", pct("session"))):
                if v is not None and t >= cell[name][0]:
                    cell[name] = (t, v)
    if not read:
        return None, "unread", None
    logins = [{"id": a, "plan": s["plan"],
               "points": [[c["t"], c["week"][1], c["five"][1]] for c in (s["hours"][h] for h in sorted(s["hours"]))]}
              for a, s in sorted(series.items())]
    return {"days": ENGINE_USAGE_DAYS, "logins": logins}, "ok", newest


def engine_usage_bounded(now=None):
    """engine_usage in a child the render abandons past ENGINE_USAGE_TIMEOUT, unread then. Its folder may be a network
    share (usage-report's data_dir: the NAS when mounted), whose stat or read may never return from the kernel, and an
    in-process read would hold every `helm board` and the ask poll's drains with it (traps-portable: a call stuck in
    the kernel is bounded from outside, the work in a child left behind; 1069's item 3). The child's group is killed
    and never waited for."""
    try:
        p = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "usage", repr(time.time() if now is None else float(now))],
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, text=True,
                             start_new_session=True)
    except OSError:
        return None, "unread", None
    try:
        out, _ = p.communicate(timeout=ENGINE_USAGE_TIMEOUT)
    except subprocess.TimeoutExpired:
        with contextlib.suppress(OSError):
            os.killpg(p.pid, signal.SIGKILL)
        with contextlib.suppress(OSError):
            p.stdout.close()
        return None, "unread", None   # never waited for: a child asleep in the kernel takes no SIGKILL until it wakes
    try:
        d = json.loads(out or "null")
    except ValueError:
        return None, "unread", None
    if p.returncode != 0 or not isinstance(d, list) or len(d) != 3 or d[1] not in ("ok", "off", "unread"):
        return None, "unread", None
    return d[0] if isinstance(d[0], dict) else None, d[1], d[2] if isinstance(d[2], (int, float)) else None
HOSTS_TIMEOUT = 60   # s; started before overview_state, so the board's own reads overlap it


def hosts_start():
    """lighthouse's `hosts --json` (S2), started: a Popen in its own process group, OPS_OFF where lighthouse is absent
    or PLAN_NO_HOSTS keeps a suite off it (it fetches the queue home) — off, never a failed read — None when it will not
    start. HELM_HOSTS replaces the tool (the tests')."""
    if os.environ.get("PLAN_NO_HOSTS"):
        return OPS_OFF
    stub = os.environ.get("HELM_HOSTS")
    try:
        path = Path(stub) if stub else helmlib.peer("hosts")
        if not path:
            return OPS_OFF
        return subprocess.Popen([sys.executable, str(path), "--json"], stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, text=True, start_new_session=True)
    except (ImportError, OSError):
        return None


def hosts_collect(p):
    """hosts_start()'s answer read: every host's row, the fleet queue, the logins and this host's records, fenced by
    `hosts` itself; OPS_OFF passed on; None when the read fails or outlasts HOSTS_TIMEOUT, whose whole group is
    killed then (its fetch included: an orphan every poll otherwise)."""
    if p is None or p == OPS_OFF:
        return p
    try:
        out, _ = p.communicate(timeout=HOSTS_TIMEOUT)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            pass
        p.communicate()
        return None
    try:
        d = json.loads(out) if p.returncode == 0 else None
    except ValueError:
        return None
    return d if isinstance(d, dict) else None


def hosts_json():
    return hosts_collect(hosts_start())


def _engine_file(path):
    """(doc, state, at) for one of the desk's JSON files: `off` when it is absent, `unread` when it will not read."""
    try:
        at = path.stat().st_mtime
        d = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return None, "off", None
    except (OSError, ValueError, UnicodeDecodeError):
        return None, "unread", None
    return (d, "ok", at) if isinstance(d, dict) else (None, "unread", at)


def engine_intake(d):
    """The intake's answer as the page may see it: the cards the board's own intake_cards() would list, never the desk's
    `why`. A confidential scope's or a guarded repo's card is counted by its kind under `guarded` (a fixed word: the page
    counts an alarm among the alarms), never listed, as the board keeps it as a guarded card; when the scopes do not
    read, every card is counted so and `torn` says it (the source then reads unread, never "no alarms")."""
    try:
        # one parse judges the tear and names the scopes (AGENTS.md: scope_registry() reads a torn file as no scopes)
        common = helmlib._common()
        reg, torn = common.read_registry()
        conf = common.confidential_scopes(reg=reg) if reg is not None else {}
    except Exception:  # noqa: BLE001 — scopes that do not read guard every card
        common, conf, torn = None, {}, True
    try:
        blind = bool(helmlib.guard_unread())   # guarded() cannot be trusted: every card counted, as engine_guard does
    except Exception:  # noqa: BLE001
        blind = True

    def confidential(c):
        if c.get("scope") in conf:
            return True
        for n, sc in conf.items():   # every scope that lists the repo, not ops' first (an umbrella "*" hides one)
            try:
                if common.scope_of_repo(c["repo"], reg={"scopes": {n: sc}})[0]:
                    return True
            except Exception:  # noqa: BLE001 — a scope that will not judge guards the card
                return True
        return False
    keep, hid = [], {}
    for c in d.get("open") if isinstance(d.get("open"), list) else []:
        if not isinstance(c, dict) or not c.get("repo") or c.get("number") is None:
            continue
        if torn or blind or not isinstance(c.get("scope"), (str, type(None))) or confidential(c) or helmlib.guarded(c["repo"]):
            k = re.sub(r"[^a-z]", "", str(c.get("kind") or "other").lower())[:16] or "other"
            hid[k] = hid.get(k, 0) + 1
        else:
            keep.append(c)
    return {"open": keep, "guarded": hid, "torn": torn}


def engine_guard(h):
    """The hosts document without a guarded repo's runs, entries and login holds (helmlib.guarded(), the board's K6: strip_guarded
    turns such cards into "guarded") and without the rows `hosts` marks `confidential` (names-open S10: it names a confidential
    scope's runs and entries, an open repo's among them, and the board lists none yet). Each dropped run counts in its row's
    fence.confined and each entry in the queue's `dropped`, so the page counts them and never lists them; every run and
    entry is dropped when guarded() cannot be trusted (guard_unread)."""
    if not isinstance(h, dict):
        return h
    try:
        torn = helmlib.guard_unread()
    except Exception:  # noqa: BLE001 — a guard that does not read guards everything
        torn = True
    def hid(x):
        return torn or bool(x.get("confidential")) or helmlib.guarded(x.get("repo"))
    for r in (h.get("hosts") or {}).values():
        if isinstance(r, dict) and isinstance(r.get("runs"), list):
            keep = [x for x in r["runs"] if isinstance(x, dict) and not hid(x)]
            gone = len(r["runs"]) - len(keep)
            if gone:
                r["runs"] = keep
                if not isinstance(r.get("fence"), dict):
                    r["fence"] = {}
                fn = r["fence"]
                fn["confined"] = (fn.get("confined") if isinstance(fn.get("confined"), int) else 0) + gone
    q = h.get("queue")
    if torn and isinstance(q, dict):
        q["guard_unread"] = True   # every entry hidden: the page says the queue is unknown, never empty
    if isinstance(q, dict) and isinstance(q.get("entries"), list):
        keep = [e for e in q["entries"] if isinstance(e, dict) and not hid(e)]
        gone = len(q["entries"]) - len(keep)
        if gone:
            q["entries"] = keep
            q["dropped"] = (q.get("dropped") if isinstance(q.get("dropped"), int) else 0) + gone
            # the counts by state follow the kept entries: a hidden one's park or relay moves no board signature
            built = sum(1 for e in keep if e.get("state") == "parked" and str(e.get("park") or "").startswith("built:"))
            for k, n in (("relayed", sum(1 for e in keep if e.get("state") == "relayed")), ("built", built),
                         ("parked", sum(1 for e in keep if e.get("state") == "parked") - built)):
                if k in q:
                    q[k] = n
    # a host's login holds are keyed by queue id, which names the repo and topic: only a listed entry's stays
    listed = {e.get("qid") for e in q["entries"] if isinstance(e, dict)} if isinstance(q, dict) and isinstance(q.get("entries"), list) else set()
    for r in (h.get("hosts") or {}).values():
        if isinstance(r, dict) and "login_holds" in r:
            held = r["login_holds"] if isinstance(r["login_holds"], dict) else {}
            r["login_holds"] = {k: w for k, w in held.items() if k in listed}
    return h


CI_HOSTS_DEFAULT = ("*runner*",)


def ci_globs():
    """The host names the Engine room groups as CI runners: the config dir's `helm/ci-hosts` (globs, one or more a
    line; written empty, none: the core's config_lines contract), else CI_HOSTS_DEFAULT."""
    try:
        lines = helmlib._common().config_lines("helm/ci-hosts")
    except Exception:   # noqa: BLE001 — no core, a key that will not read: the default
        lines = None
    if lines is None:
        return CI_HOSTS_DEFAULT
    return tuple(g for line in lines for g in str(line).split() if g)


def engine_hosts_mark(h):
    """Mark each host row a CI runner (`ci`) where its name matches ci_globs() and it is no builder (a builder user's
    row builds, whatever its machine is called), and drop a row the document's own retirement register names: the
    Engine room leads with the machines that build (board-fixes, 2026-11-14: CI runners and retired hosts led it)."""
    if not isinstance(h, dict) or not isinstance(h.get("hosts"), dict):
        return h
    import fnmatch
    globs = ci_globs()
    retired = h.get("retired") if isinstance(h.get("retired"), dict) else {}
    for name in list(h["hosts"]):
        if name in retired:
            del h["hosts"][name]
            continue
        r = h["hosts"][name]
        if isinstance(r, dict):
            r["ci"] = not r.get("builder") and any(fnmatch.fnmatchcase(name.lower(), g.lower()) for g in globs)
    return h


def queue_health_pick(d, audit, at):
    """Only the open fleet's counts and breaker states leave this host; never a trial key, ring or fault code."""
    fleet = (d.get("stores") or {}).get("fleet") if isinstance(d, dict) else None
    fleet = fleet if isinstance(fleet, dict) else {}
    picked = engine_pick(fleet, {"jobs": {k: _V for k in ("queued", "reserved", "running", "built", "landing", "parked", "done")},
                                 "activity": {k: _V for k in ("put", "done", "parked")},
                                 "breakers": [{k: _V for k in ("host", "kind", "state", "trips", "until", "canary")}]})
    a = engine_pick(audit, {"at": _V, "findings": _V, "legacy": _V}) if isinstance(audit, dict) else None
    if a is not None:
        stamp = a.get("at")
        a["uncertain"] = bool(audit.get("unread") or audit.get("cached") or not isinstance(stamp, (int, float))
                              or not 0 <= at - stamp <= 7200)
    return dict(picked, at=d.get("at") if isinstance(d, dict) else None, cached=bool(fleet.get("cached")),
                unread=not bool(fleet) or bool(d.get("unreadable")), audit=a)


def queue_health():
    """The board reads the queue clone hosts just refreshed and S6's audit file; no further fetch."""
    stub = os.environ.get("HELM_QUEUE_HEALTH")
    if not stub and (os.environ.get("PLAN_NO_HOSTS") or os.environ.get("HELM_HOSTS")):
        return None
    q = stub or helmlib.peer("dispatch-queue")
    if not q:
        return None
    try:
        p = subprocess.run([sys.executable, str(q), "health", "--json", "--store", "fleet", "--cached"],
                           capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)
        d = json.loads(p.stdout) if p.returncode == 0 else None
    except (OSError, ValueError, subprocess.TimeoutExpired):
        d = None
    # dispatch-queue's logdir(), where `regatta check` reads it too: never the core's LOG_DIR, another folder
    audit, _, _ = _engine_file(Path.home() / "Library" / "Logs" / "claude-weekly" / "queue-audit.json")
    return queue_health_pick(d, audit, time.time())


def engine_state(raw=None, at=None, hosts=_READ):
    """The Engine room's document (engine.json): the five sources through ENGINE_ALLOW, each with its state and `at`.
    `raw` holds overview_state's ops answers (`ops`, `intake`); without it they are read here."""
    raw = raw if isinstance(raw, dict) else {}
    at = time.time() if at is None else at
    srcs, out = {}, {"at": at}
    h = hosts_json() if hosts is _READ else hosts_collect(hosts)
    hoff = h == OPS_OFF
    h = None if hoff else h
    out["hosts"] = engine_guard(engine_pick(engine_hosts_mark(h), ENGINE_ALLOW["hosts"])) if h else None
    srcs["hosts"] = {"state": "ok" if h else "off" if hoff else "unread", "at": h.get("at") if h and isinstance(h.get("at"), (int, float)) else (at if h else None)}
    o = raw["ops"] if "ops" in raw else ops_json("status")
    if o == OPS_OFF:
        out["ops"], srcs["ops"] = None, {"state": "off", "at": None}
    elif isinstance(o, dict):
        row = o.get("row") if isinstance(o.get("row"), dict) else None
        out["ops"] = engine_pick(o, ENGINE_ALLOW["ops"])
        # ops_json answered OPS_OFF where no desk's file is: a file there with no row that reads is a failed read
        srcs["ops"] = {"state": "ok" if row else "unread", "at": row.get("as_of") if row else None}
    else:
        out["ops"], srcs["ops"] = None, {"state": "unread", "at": None}
    try:
        common = helmlib._common()
        files = {"budgets": common.CONFIG / "lighthouse" / "ci-budgets.json", "alarms": common.LOG_DIR / "ci-budget-alarms.json"}
    except ImportError:
        files = {}
    for k in ("budgets", "alarms"):
        d, st, t = _engine_file(files[k]) if k in files else (None, "unread", None)
        out[k] = engine_pick(d, ENGINE_ALLOW[k]) if d is not None else None
        srcs[k] = {"state": st, "at": t}
    i = raw["intake"] if "intake" in raw else ops_json("intake")
    if i == OPS_OFF:
        out["intake"], srcs["intake"] = None, {"state": "off", "at": None}
    elif isinstance(i, dict):
        try:
            t = (helmlib._common().LOG_DIR / OPS_FILES["intake"]).stat().st_mtime
        except (ImportError, OSError):
            t = None
        # ops_json answered OPS_OFF where no intake file is: a `why` here is a read that failed (a torn registry, a file
        # that will not read), which ops answers with no cards; unread then, never "no alarms"
        ei = engine_intake(i)
        bad = (bool(i.get("why")) and not i.get("open")) or ei["torn"]
        out["intake"] = None if bad else engine_pick(ei, ENGINE_ALLOW["intake"])
        srcs["intake"] = {"state": "unread" if bad else "ok", "at": None if bad else t}
    else:
        out["intake"], srcs["intake"] = None, {"state": "unread", "at": None}
    u, ust, uat = engine_usage_bounded(at)
    out["usage"] = engine_pick(u, ENGINE_ALLOW["usage"]) if u is not None else None
    srcs["usage"] = {"state": ust, "at": uat}
    for e in ((out.get("hosts") or {}).get("queue") or {}).get("entries") or []:
        if isinstance(e.get("by"), str):   # a session's first 8, as S4's hosts cuts it: never a whole id
            e["by"] = e["by"][:8]
    out["sources"] = srcs
    out["queue_health"] = queue_health() if h else None
    return out


# what moves on every sample of an unchanged fleet: clocks, gauges and the history, never worth a new version
ENGINE_SIG_DROP = {"at", "as_of", "age_s", "unseen_s", "sampled", "created", "queued_at", "claimed_at", "started", "since",
                   "five_hour_resets", "seven_day_resets", "history", "load", "mem", "five_hour", "seven_day",
                   "fable_week", "used", "week_used", "share", "net_amount", "oldest_days", "near", "activity",
                   "usage"}   # S5's chart: samples every quarter hour, a gauge
ENGINE_SIG_TEXT = {"reason", "why", "last_refusal", "no_sample"}   # a judge's line carries the gauges in digits
ENGINE_STALE_S = 30 * 60   # a row this old reads unread on the page: crossing it is a change
ENGINE_QUIET_S = 48 * 3600   # engine_adapter.js's QUIET: a row this old is folded under Gone quiet, a change too


def engine_sig(eng, now=None):
    """What the Engine room shows that is worth a new version: its document without ENGINE_SIG_DROP's clocks, gauges
    and `history`, its judges' lines without their digits, a released preference as a flag, and each host row only
    as fresh or past the page's 30 minutes (AGENTS.md: a change check over a rendered state never fires when it holds
    clocks)."""
    if not isinstance(eng, dict):
        return None
    hat = ((eng.get("sources") or {}).get("hosts") or {}).get("at")
    # the page's own time for a row (engine_adapter's docAt): the hosts source's at, else the document's
    now = hat if now is None and isinstance(hat, (int, float)) else eng.get("at") if now is None and isinstance(eng.get("at"), (int, float)) else (now or time.time())

    def walk(v, k=None):
        if isinstance(v, dict):
            o = {}
            for kk, x in v.items():
                if kk in ENGINE_SIG_DROP:
                    continue
                if kk == "refused_by" and isinstance(x, dict):
                    o[kk] = sorted(x)   # the page names the refusing hosts; their stamps are clocks
                else:
                    o[kk] = bool(x) if kk == "prefer_off" else walk(x, kk)
            return o
        if isinstance(v, list):
            return [walk(x) for x in v]
        if k in ENGINE_SIG_TEXT and isinstance(v, str):
            return re.sub(r"\d+(?:[.,]\d+)?", "#", v)
        return v
    d = walk(eng)
    rows = ((eng.get("hosts") or {}).get("hosts") or {}) if isinstance(eng.get("hosts"), dict) else {}
    for name, r in rows.items():
        if isinstance(r, dict) and isinstance(d["hosts"]["hosts"].get(name), dict):
            t = r.get("at")
            d["hosts"]["hosts"][name]["_old"] = not isinstance(t, (int, float)) or now - t > ENGINE_STALE_S
            # engine_adapter's QUIET: past it the row leaves the lead for the folded group (board-fixes)
            d["hosts"]["hosts"][name]["_quiet"] = isinstance(t, (int, float)) and now - t > ENGINE_QUIET_S
    d.pop("sources", None)
    d["states"] = {k: (v or {}).get("state") for k, v in (eng.get("sources") or {}).items()}
    return hashlib.sha256(json.dumps(d, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()


# ---------------------------------------------------------------------------- the page

PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{{TITLE}}</title>
<meta name="ss-streams" content="plans/*">
<style>
:root{--bg:#fbfaf7;--fg:#1d1d1b;--mute:#6b6a65;--line:#e4e1d8;--card:#fff;--owner:#c2410c;--peer:#7c3aed;--block:#b91c1c;--run:#1d4ed8;--park:#a16207;--done:#15803d;--amber:#d97706}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--bg:#161614;--fg:#ecebe6;--mute:#9b9a94;--line:#2c2b28;--card:#1f1e1c}}
:root[data-theme="dark"]{--bg:#161614;--fg:#ecebe6;--mute:#9b9a94;--line:#2c2b28;--card:#1f1e1c}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:14px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
header{padding:14px 16px;border-bottom:1px solid var(--line);display:flex;flex-wrap:wrap;gap:8px 18px;align-items:baseline}
h1{font-size:17px;margin:0;font-weight:600}.mute{color:var(--mute)}.pill{border:1px solid var(--line);border-radius:999px;padding:2px 10px;background:var(--card);cursor:pointer;font:inherit;color:inherit}
.pill[data-on=true]{background:var(--fg);color:var(--bg)}main{padding:12px 16px}
.board{display:grid;grid-template-columns:repeat(6,minmax(180px,1fr));gap:10px;overflow-x:auto}
@media (max-width:760px){.board{grid-template-columns:1fr}}
.col h2{font-size:12px;text-transform:uppercase;letter-spacing:.06em;margin:0 0 6px;color:var(--mute)}
.lane{font-size:11px;color:var(--mute);margin:8px 0 4px;border-top:1px dashed var(--line);padding-top:4px}
.card{background:var(--card);border:1px solid var(--line);border-left:3px solid var(--mute);border-radius:6px;padding:7px 9px;margin:0 0 7px}
.card .t{font-weight:550}.card .m{font-size:12px;color:var(--mute)}
.c0{border-left-color:var(--owner)}.c1{border-left-color:var(--peer)}.c2{border-left-color:var(--block)}.c3{border-left-color:var(--run)}.c4{border-left-color:var(--park)}.c5{border-left-color:var(--done)}.c6{border-left-color:var(--amber)}
.tl{overflow-x:auto}.tl svg{display:block}.tasks{display:grid;gap:8px}
table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid var(--line);padding:5px 6px;text-align:left;font-size:13px;vertical-align:top}
.hidden{display:none}.more{font-size:12px;margin:0 0 7px}
#ops{padding:5px 16px;border-bottom:1px solid var(--line);font-size:12px;color:var(--mute)}#ops.stale{color:var(--amber)}
</style></head><body>
<header><h1 id="title"></h1><span id="head" class="mute"></span>
<span><button class="pill" data-view="board">Board</button> <button class="pill" data-view="timeline">Timeline</button></span>
<span id="lanes"><button class="pill" data-lane="plan">by plan</button> <button class="pill" data-lane="repo">by repo</button> <button class="pill" data-lane="by">by whom</button></span></header>
<div id="ops" class="hidden"></div>
<main><div id="app"></div><p class="mute" id="foot"></p></main>
<script type="application/json" id="snapshot">{{STATE}}</script>
<script>
(function(){
var S=JSON.parse(document.getElementById('snapshot').textContent);
function get(k,d){try{return localStorage.getItem('plan.'+k)||d}catch(e){return d}}
function put(k,v){try{localStorage.setItem('plan.'+k,v)}catch(e){}}
var view=get('view','board'),lane=get('lane','plan');if(lane==='owner')lane='by';
function by(c){return c.by||c.owner}
function esc(s){return String(s==null?'':s).replace(/[&<>"]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
function money(x){return x==null?'':'$'+(x>=10?Math.round(x):x>=0.1?x.toFixed(2):x.toPrecision(2))}
function ago(t){if(!t)return'';var s=Date.now()/1000-t;return s<5400?Math.round(s/60)+'m':s<172800?Math.round(s/3600)+'h':Math.round(s/86400)+'d'}
function when(t){if(!t)return'—';var d=new Date(t*1000);return d.toLocaleString([], {month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'})}
function card(c,i){var m=[];if(c.plan)m.push(esc(c.plan));if(c.repo)m.push(esc(c.repo));if(by(c))m.push(esc(by(c)));
 if(c.updated)m.push(ago(c.updated)+' ago');var x=[];
 if(c.ref)x.push(esc(c.ref));if(c.reversible)x.push('Reversible: '+esc(c.reversible));if(c.recommended)x.push('Recommended: '+esc(c.recommended));
 if(c.eta)x.push('ETA '+when(c.eta)+(c.overrun?' (overrun)':''));if(c.cost!=null)x.push(money(c.cost)+(c.est?' → '+money(c.est):''));
 if(c.blockers&&c.blockers.length)x.push('blocked: '+esc(c.blockers.join('; ')));if(c.parked&&c.parked.length)x.push('parked: '+esc(c.parked.join(', ')));
 if(c.open)x.push(c.open+' open');if(c.keel)x.push(esc(c.keel));if(c.review)x.push(esc(c.review));if(c.evidence)x.push(esc(c.evidence));
 if(c.rule)x.push(esc(c.rule)+(c.action?' → '+esc(c.action):''));
 if(c.held)x.push(esc(c.held));
 var link=(c.course?' <a href="'+esc(c.course)+'"'+(c.course_from?' title="deployed from '+esc(c.course_from)+'">page':'>course')+'</a>':'')+(c.github&&!c.course?' <a href="'+esc(c.github)+'">github</a>':'')+(c.url?' <a href="'+esc(c.url)+'">open</a>':'');
 return '<div class="card c'+i+'"><div class="t">'+esc(c.kind==='ask'?'? ':c.kind==='human'?'◯ ':c.kind==='pr'?'⇡ ':c.kind==='permission'?'! ':c.kind==='stall'?'⚠ ':c.kind==='waiting'?'… ':c.kind==='held'?'⏸ ':c.kind==='done'?'✓ ':'')+esc(c.title)+link+'</div><div class="m">'+m.join(' · ')+'</div>'+(x.length?'<div class="m">'+x.join(' · ')+'</div>':'')+'</div>'}
// the owner's column groups by kind (board-cleanup S1: 130 cards in one list), five each, "+N more" to open
var KINDS=[['asks',['ask']],['stalls',['stall','road']],['sessions waiting',['waiting','permission','task']],['PRs',['pr','held']],['memos',['memo','lookout']]],SHOW=5,more={};
// Intake's lanes in ops' order (deadman first); any other label ranks after them, alphabetically
var IKINDS=['deadman','stall','budget','contact','override','bug','other'];
function kindOf(c){for(var j=0;j<KINDS.length;j++)if(KINDS[j][1].indexOf(c.kind)>=0)return j;return KINDS.length}
function lanes(col,i){var groups={},rank={};col.cards.forEach(function(c){var k,r;
  if(c.label){k=c.label;var j=IKINDS.indexOf(k);r=j<0?-1:j-IKINDS.length}else if(i===0){r=kindOf(c);k=r<KINDS.length?KINDS[r][0]:'other'}else{k=(lane==='by'?by(c):c[lane])||'—';r=0}
  (groups[k]=groups[k]||[]).push(c);rank[k]=r});
 return Object.keys(groups).sort(function(a,b){return rank[a]-rank[b]||(a<b?-1:a>b?1:0)}).map(function(k){return [k,groups[k]]})}
function board(cols){var h='<div class="board">';cols.forEach(function(col,i){if(i===1&&!col.cards.length)return;
 h+='<section class="col"><h2>'+esc(col.name)+' · '+col.cards.length+'</h2>';
 lanes(col,i).forEach(function(g){var key=i+'/'+g[0],cs=g[1],open=more[key];
  h+='<div class="lane">'+esc(g[0])+' · '+cs.length+'</div>'+(open?cs:cs.slice(0,SHOW)).map(function(c){return card(c,i)}).join('');
  if(cs.length>SHOW)h+='<button class="pill more" data-more="'+esc(key)+'">'+(open?'fewer':'+'+(cs.length-SHOW)+' more')+'</button>'});
 h+='</section>'});return h+'</div>'}
var FILL={running:'var(--run)',built:'var(--run)',relayed:'var(--park)',parked:'var(--park)',waiting:'var(--owner)',blocked:'var(--block)',failed:'var(--block)',done:'var(--done)',landed:'var(--done)',launched:'var(--done)',planned:'var(--mute)'};
function timeline(rows){if(!rows||!rows.length)return '<p class="mute">No ships with tasks.</p>';
 var now=Date.now()/1000,lo=now,hi=now;rows.forEach(function(r){r.bars.forEach(function(b){lo=Math.min(lo,b.start||now);hi=Math.max(hi,b.end||now)});(r.milestones||[]).forEach(function(m){hi=Math.max(hi,m.on)})});
 hi=Math.max(hi,lo+3600);var W=Math.max(640,Math.min(1600,window.innerWidth-40)),L=160,R=90,rowH=22,y=24,x=function(t){return L+(W-L-R)*(t-lo)/(hi-lo)};
 var parts=[],pos={};
 rows.forEach(function(r){parts.push('<text x="4" y="'+(y+14)+'" font-weight="600" fill="currentColor">'+esc(r.plan)+'</text>');
  parts.push('<text x="'+(W-R+6)+'" y="'+(y+14)+'" font-size="11" fill="currentColor">'+money(r.totals.cost)+(r.totals.est_to_go?' → '+money(r.totals.est_to_go):'')+(r.totals.open_asks?' · '+r.totals.open_asks+'?':'')+'</text>');y+=rowH;
  (r.milestones||[]).forEach(function(m){var mx=x(m.on);parts.push('<path d="M'+mx+' '+(y-16)+' l6 6 l-6 6 l-6 -6z" fill="currentColor"><title>'+esc(m.name)+'</title></path><text x="'+(mx+8)+'" y="'+(y-6)+'" font-size="11" fill="currentColor">'+esc(m.name)+' ('+m.open+')</text>')});
  r.bars.forEach(function(b){var x0=b.status==='blocked'||(b.blockers&&b.blockers.length&&b.status==='planned')?x(now):x(b.start||now),x1=Math.max(x0+4,x(b.end||now));pos[r.id+'/'+b.id]={x0:x0,x1:x1,y:y+8};
   var fill=FILL[b.status]||'var(--mute)',human=b.kind==='human',hollow=human||b.status==='blocked';
   parts.push('<text x="12" y="'+(y+12)+'" font-size="12" fill="currentColor">'+esc(b.title).slice(0,22)+'</text>');
   parts.push('<rect x="'+x0+'" y="'+(y+2)+'" width="'+(x1-x0)+'" height="13" rx="3" fill="'+(hollow?'none':fill)+'" stroke="'+(b.overrun?'var(--amber)':fill)+'" stroke-width="'+(b.overrun?2:1)+'"><title>'+esc(b.title+' — '+b.status+(b.blockers&&b.blockers.length?' — '+b.blockers.join('; '):''))+'</title></rect>');
   if(b.parked_at){var px=Math.max(x0,x(b.parked_at));parts.push('<rect x="'+px+'" y="'+(y+2)+'" width="'+Math.max(2,x1-px)+'" height="13" fill="url(#hatch)"/>')}
   if(b.cost!=null)parts.push('<text x="'+(x1+4)+'" y="'+(y+13)+'" font-size="10" fill="currentColor">'+money(b.cost)+(b.est?' → '+money(b.est):'')+'</text>');
   (b.flags||[]).forEach(function(f,k){parts.push('<text x="'+(x0+4+k*24)+'" y="'+(y)+'" font-size="10" fill="var(--owner)">⚑'+esc(f)+'</text>')});
   y+=rowH});
  r.bars.forEach(function(b){(b.deps||[]).forEach(function(d){var a=pos[r.id+'/'+d],c=pos[r.id+'/'+b.id];if(!a||!c)return;var bad=c.x0<a.x1-1;
   parts.push('<path d="M'+a.x1+' '+a.y+' C'+(a.x1+20)+' '+a.y+' '+(c.x0-20)+' '+c.y+' '+c.x0+' '+c.y+'" fill="none" stroke="'+(bad?'var(--block)':'var(--mute)')+'" stroke-width="1"/>')})});y+=8});
 var nx=x(now);parts.push('<line x1="'+nx+'" y1="10" x2="'+nx+'" y2="'+y+'" stroke="var(--owner)" stroke-dasharray="3 3"/><text x="'+(nx+3)+'" y="12" font-size="10" fill="var(--owner)">now</text>');
 return '<p class="mute">ETAs are guesses; a bar past its ETA turns amber.</p><div class="tl"><svg width="'+W+'" height="'+(y+10)+'" viewBox="0 0 '+W+' '+(y+10)+'" role="img"><title>timeline</title><defs><pattern id="hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="6" stroke="var(--park)" stroke-width="2"/></pattern></defs>'+parts.join('')+'</svg></div>'}
function planView(s){var h='<div class="tasks"><table><tr><th>Task</th><th>Status</th><th>By</th><th>Updated</th><th>ETA</th><th>Cost</th><th>Blockers · asks</th></tr>';
 s.tasks.forEach(function(t){h+='<tr><td>'+esc(t.title)+(t.progress?'<div class="mute">'+esc(t.progress)+'</div>':'')+'</td><td>'+esc(t.status)+'</td><td>'+esc(by(t)||(t.session||'').slice(0,8))+'</td><td>'+ago(t.updated)+'</td><td>'+when(t.eta)+(t.overrun?' ⚠':'')+'</td><td>'+money(t.cost)+(t.est_to_go?' → '+money(t.est_to_go)+' '+(t.est_kind==='manager'?'skipper':(t.est_kind||'')):'')+'</td><td>'+esc((t.blockers||[]).join('; '))+'</td></tr>'});
 return h+'</table></div>'}
function draw(){document.documentElement.dataset.view=view;var o=S.kind==='overview';
 document.getElementById('title').textContent=o?'Helm · board':'Helm · '+(S.topic||S.id);
 var hd=o?[S.header.needs_owner+' need '+(S.header.owner||'the owner'),S.header.stalled?S.header.stalled+' stalled':'',S.header.stalls_old?S.header.stalls_old+' stalls over '+(S.header.stall_days||7)+'d (oldest '+ago(S.header.stalls_oldest)+')':'',S.header.stalls_aged?S.header.stalls_aged+' S3 past '+(S.header.s3_max_age_h||48)+'h, not retried':'',S.header.wip_idle?S.header.wip_idle+' WIP PRs idle':'',S.header.today_cost?'today '+money(S.header.today_cost):'',S.header.week||'',S.header.talk||'',S.header.sheep||'',S.header.main_check_note||'']:['started '+(S.started?when(S.started):'none'),'due '+(S.due?when(S.due):'none'),S.cost!=null?money(S.totals.cost)+' of '+money(S.cost)+' est.':money(S.totals.cost)+' so far',S.totals.est_to_go?money(S.totals.est_to_go)+' to go':'',S.totals.open_asks+' open asks'];
 document.getElementById('head').textContent=hd.filter(Boolean).join(' · ');
 var op=document.getElementById('ops');if(o&&S.header.ops){op.textContent=S.header.ops;op.className=S.header.ops_stale?'stale':''}else op.className='hidden';
 document.getElementById('lanes').className=o&&view==='board'?'':'hidden';
 var rows=o?S.timeline:[{plan:S.topic||S.id,id:S.id,bars:S.tasks.map(function(t){return{id:t.id,title:t.title,start:t.started||S.created,end:t.eta||t.updated,status:t.status,kind:t.kind,deps:t.deps,cost:t.cost,est:t.est_to_go,parked_at:t.parked_at,overrun:t.overrun,flags:(t.asks||[]).filter(function(a){return a.open}).map(function(a){return a.ref.split('#').pop()}),blockers:t.blockers}}),milestones:S.milestones,totals:S.totals}];
 document.getElementById('app').innerHTML=view==='timeline'?timeline(rows):(o?board(S.columns):planView(S));
 document.querySelectorAll('[data-view]').forEach(function(b){b.setAttribute('data-on',b.dataset.view===view)});
 document.querySelectorAll('[data-lane]').forEach(function(b){b.setAttribute('data-on',b.dataset.lane===lane)});
 document.getElementById('foot').textContent='as of '+when(S.as_of)+' on '+(S.host||'?');}
document.addEventListener('click',function(e){var b=e.target.closest('[data-view],[data-lane],[data-more]');if(!b)return;if(b.dataset.more){more[b.dataset.more]=!more[b.dataset.more];draw();return}if(b.dataset.view){view=b.dataset.view;put('view',view)}else{lane=b.dataset.lane;put('lane',lane)}draw()});
function poll(){fetch('state.json',{cache:'no-store'}).then(function(r){return r.ok?r.json():null}).then(function(j){if(j&&j.as_of!==S.as_of){S=j;draw()}}).catch(function(){})}
draw();setInterval(poll,30000);
})();
</script></body></html>
"""


# ---------------------------------------------------------------------------- the action road (helm-board-ux S4)
#
# The Records probe (S4's first case), 2026-11-17: spacesheep's MCP server (CLI 1.36.2) lists 200 tools and none
# reads or writes a record (no `records_query`, nothing named record*); its room tools are live_events, list_live_events
# and live_push. So Records is no road yet: a room event (`helm-action` on live_events, the receipt by live_push on the
# `helm-receipt` anchor) is the room road, checked against `regatta/owner` by `from.name`, a name match and never an
# identity; only the local server's POST /action (its Origin and a per-serve token written into the locally served
# response, never into index.html on disk) carries `board (signed)`, and a room event never does.

ACTION_EVENT = "helm-action"
BOARD_TAKEN_BY = "Taken-By: helm act --drain (the board)"
DRAIN_GIT_TIMEOUT = 60   # keel's git calls have no bound in a CLI run; the drainer's fetch and push do (the ask poll's 5 min)
LOCK_WAIT = 20   # how long a drain with a deadline (the ask poll) waits for another drain before it leaves the pass
RECEIPT_ID = "helm-receipt"
EVENT_ID_RE = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")
# The rel is any path but `#`, a newline or NUL: a doc named with a space, a `+` or a non-ASCII letter is a doc too, and
# a refusal here is final to board.js, which deletes the draft (the landing review's round 2, its S3, pick A). The
# drain still refuses a `..` segment and a leading `/`, and the hail road passes `--about` only for a rel hail reads.
ACTION_KEY_RE = re.compile(r"^([A-Za-z0-9._-]+)@(claude/[A-Za-z0-9._/-]+):([^#\n\0]+)#(D\d+)$")
FEEDBACK_KEY_RE = re.compile(r"^([A-Za-z0-9._-]+)@(claude/[A-Za-z0-9._/-]+):([^#\n\0]+)$")


def state_actions_file():
    return board_inbox.actions_log()


def state_drained_file():
    """The drained ids beside the persistent action log: board-state.json lives in a cache a Mac may purge, and with it
    gone every signed line of the log would drain again, each hail sent again (the fix round's review, item 14)."""
    return state_actions_file().with_suffix(".drained.json")


def state_later_file():
    """The Later rows (snoozes, dones) beside the drained ids: with only the ids kept, a purged cache would drop every
    snooze for good, as the actions that made them read as drained (round 2's review, item 10)."""
    return state_actions_file().with_suffix(".later.json")


def cache_actions_file(root=None):
    return Path(root or cache_root()) / "actions.jsonl"


def counted_actions_file():
    """The shared board's backlog answers, once drained: read only to count them (`helm act --stats`, the day report). They
    are never in the action log, whose every line the board's inbox takes in: a copy there could come back as an answer."""
    return state_actions_file().with_suffix(".counted.jsonl")


def count_room_answer(env, now):
    """Keep a drained backlog answer from the room for the counts. A lost line costs a count, never the drain."""
    line = json.dumps(dict(env, road="room", drained_at=now), sort_keys=True) + "\n"
    try:
        board_input._append_file(counted_actions_file(), line.encode("utf-8"))
    except OSError as e:
        print("helm act: a room answer is left out of the counts (%s)" % e, file=sys.stderr)


def append_local_action(env, root=None, strict=False):
    """Whether a copy of ENV was written whole, in either log."""
    return board_input.append_action(env, state_actions_file(), cache_actions_file(root), strict=strict)


# A room answer's copy in the log carries these beside its own fields: `road`, then either `kept_at` and `kept_from` (its
# viewer), written before anything reads where the answer goes, or `drained_at`, once its drain was done. The newer of an
# id's two says whether it still waits. No room event brings them in (_room_actions), and none goes on to a drain.
LOG_MARKS = ("road", "signed", "drained_at", "kept_at", "kept_from")
_UNKEPT = set()   # the ids of this drain that no log took: their refusal promises no saved words


def _unkept_why(why):
    """WHY without its promise that the words are saved, for an answer this host could not write to its log."""
    return "%s; this host could not save the words: keep a copy and answer again" % re.sub(
        r"[;,] (?:your )?saved words wait(?: for retry| on the page)?", "", why)


def read_board_state(root=None):
    p = Path(root or cache_root()) / "board-state.json"
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    if not isinstance(d, dict):
        d = {}
    drained = dict(d["drained"]) if isinstance(d.get("drained"), dict) else {}
    try:
        kept = json.loads(state_drained_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        kept = {}
    if isinstance(kept, dict):
        for k_, v in kept.items():
            drained.setdefault(k_, v)
    later = d.get("later")
    if not isinstance(later, list):   # the cache's file gone or torn: the copy beside the log (never a union, which
        try:                          # would bring back a row a bringback removed)
            later = json.loads(state_later_file().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            later = []
        later = later if isinstance(later, list) else []
    return {"later": later,
            "receipts": d["receipts"] if isinstance(d.get("receipts"), dict) else {},
            "drained": drained}


class BoardUnread(Exception):
    """One of the board's own files stands and does not read, or one of a pair is lost: its name, for a drain's line."""


LATER_KINDS = ("snooze", "done", "bringback", "unsnooze")   # what each cache root applies to its own `later`


def drain_board_state(root, other=None):
    """The board's state for a drain, which writes these files and acts on what they lack: each read whole or BoardUnread
    raised, with nothing changed (idea-start S3). Drained ids read as none would send every hail and Engine verb in the
    log again. Only a cache's file that is gone is replaced, by both copies beside the log; read_board_state, which takes a
    torn file as empty, is for a page's display. OTHER, a set when given, gets the ids the copy alone holds, which another
    cache root drained. An answer this cache takes again (requeue_diverged) is not drained, whatever the copy says."""
    def part(p, ok):
        try:
            v = durable.read(p, finite=False)   # a page's NaN in a Later row is written as it came
            if v is None or ok(v):
                return v
        except durable.Unread:
            pass
        raise BoardUnread("%s does not read" % p.name)

    def ids(v):
        return isinstance(v, dict) and all(map(_num, v.values()))

    def rows(v):
        return isinstance(v, list) and all(isinstance(r, dict) and isinstance(r.get("key"), str) for r in v)
    cache = part(Path(root) / "board-state.json", lambda v: isinstance(v, dict) and ids(v.get("drained")) and rows(v.get("later"))
                 and isinstance(v.get("receipts"), dict)
                 and all(isinstance(r, dict) and (r.get("at") is None or _num(r["at"])) for r in v["receipts"].values()))
    kept, later = part(state_drained_file(), ids), part(state_later_file(), rows)
    if cache is None:
        if (kept is None) != (later is None):
            raise BoardUnread("board-state.json is gone, and %s too" % (state_drained_file() if kept is None else state_later_file()).name)
        cache = {"later": later or [], "receipts": {}, "drained": {}}
    else:
        kept = {k: v for k, v in (kept or {}).items() if k in cache["drained"] or not cache["receipts"].get(k, {}).get("requeued")}
        if other is not None:
            other |= set(kept) - set(cache["drained"])
    return {"later": cache["later"], "receipts": cache["receipts"], "drained": dict(kept or {}, **cache["drained"])}


def drained_copy_behind(root, bstate, other):
    """Whether the copy beside the log lacks an id this ROOT's own state holds as drained (OTHER: those the copy alone held)."""
    own = set(bstate["drained"]) - set(other)
    try:
        return bool(own - set(durable.read(state_drained_file(), finite=False) or {}))
    except durable.Unread:   # torn since drain_board_state read it: the write names it
        return True


def blocked_receipts(envs, why, mended="the file is mended"):
    """What the page is told of the presses ENVS it just sent while a board file does not read, or the lock fails: nothing ran
    before MENDED holds. Never saved. A
    verified Engine verb runs only in its own POST's drain, so it is refused; an idea waits 16 minutes and files unverified
    without token capture proof unless resubmitted with the same id; any other waits in the log."""
    out, now = {}, time.time()
    for e in envs:
        eid, kind = str(e["id"]), str(e["kind"]).strip()
        never = ENGINE_KINDS.get(kind) == "verified"
        if never:
            tail = "set it again once " + mended + (" (helm's README)" if "file" in mended else "")
        elif kind == "idea":
            tail = "once " + mended + " it waits 16 minutes and files unverified without token capture proof unless resubmitted with the same id"
        else:
            tail = "it runs at the first drain after " + mended
        out[eid] = {"id": eid, "kind": kind, "key": e.get("key"), "state": "refused" if never else "not drained",
                    "at": max(now, _at(e) + 0.01),   # past the page's own `sent`, whose rounded clock runs up to half a second ahead
                    "steps": ["sent", "refused"] if never else ["sent"],
                    "why": "%s: nothing ran; %s" % (why, tail)}
        out[eid]["status"] = out[eid]["state"]
    return out


def post_receipts(envs, res):
    """What a POST of ENVS answers after its drain's RES: the drain's receipts, or that nothing ran (a torn file, no lock)."""
    torn = board_drain.torn_state_reason(res)
    if torn:
        return blocked_receipts(envs, torn)
    if res.get("blocked") == ["drain lock failed"]:
        return blocked_receipts(envs, "the drain could not lock act.lock", mended="that lock works again")
    return res.get("receipts") or {}


RECEIPT_DAYS = 7   # a receipt the page shows; `drained` keeps every id, as actions.jsonl keeps every line


DIVERGED_WHY = "diverged: answer where the doc is"


def requeue_diverged(bstate, was=None):
    """Take again every answer an older drain refused because this host's branch had diverged from origin: keel's
    plumb_where now writes such an answer onto origin's tip, so the refusal no longer holds, and the answer is still in
    the log or the room. Each is taken once more (its receipt keeps `requeued`), so a doc that refuses it again for
    another reason is never looped (the owner, 2026-12-13: four board answers stayed refused "diverged" and never
    reached the doc). WAS, when given, gets each id's receipt and drained time as they were, for settle_requeued to
    put back. Returns the ids put back."""
    back = []
    for eid, r in list((bstate.get("receipts") or {}).items()):
        if not isinstance(r, dict) or r.get("id") != eid or r.get("requeued"):
            continue
        if (r.get("state") or r.get("status")) == "refused" and r.get("why") == DIVERGED_WHY:
            if was is not None:
                was[eid] = (dict(r), bstate.get("drained", {}).get(eid))
            r["requeued"] = True
            r["state"] = r["status"] = "sent"
            r["why"] = "taken again: the doc's branch had diverged here; now written onto origin's"
            r["steps"] = ["sent"]
            bstate.get("drained", {}).pop(eid, None)
            back.append(eid)
    return back


REQUEUE_GONE_WHY = "its event is no longer in the room — answer again"


def settle_requeued(bstate: dict, found: set, room_read: bool, was: dict, now: float) -> list:
    """After a drain pass read its envelopes (the local log, and the room when ROOM_READ): a requeued answer
    (requeue_diverged) whose envelope this pass did not find in FOUND can never drain, as the room keeps its events for
    a time nobody has probed. Read with the room, it is refused for good with an answer-again why, so the card shows
    the refusal at once rather than `sent` for RECEIPT_DAYS and then "not drained — run helm act --drain", which cannot
    help (issue [requeue-diverged-gone]); a receipt from before the words rode on it has no text to show, so the why
    asks for the answer again. With the room unread this pass (no client, a failed read), one requeued by this very
    pass (in WAS) goes back to its diverged refusal unchanged, to be taken again by a pass that reads the room. Returns
    the ids refused as gone."""
    gone = []
    for eid, r in list((bstate.get("receipts") or {}).items()):
        if not isinstance(r, dict) or r.get("id") != eid or not r.get("requeued") or eid in found:
            continue
        if (r.get("state") or r.get("status")) != "sent" or eid in bstate.get("drained", {}):
            continue
        if not room_read:
            if eid in was:
                old, at = was[eid]
                bstate["receipts"][eid] = old
                if at is not None:
                    bstate["drained"][eid] = at
            continue
        r.update(state="refused", status="refused", why=REQUEUE_GONE_WHY, steps=["sent", "drained", "refused"], at=now)
        bstate["drained"][eid] = now
        gone.append(eid)
    return gone


def write_board_state(d, root=None):
    cut = time.time() - RECEIPT_DAYS * 86400
    again = {k for k, v in (d.get("receipts") or {}).items() if isinstance(v, dict) and v.get("requeued")}   # before the cut
    if isinstance(d.get("receipts"), dict):
        ended = d.get("drained") or {}   # an answer taken again and still owed keeps its receipt, the one mark it is read by
        d["receipts"] = {k: v for k, v in d["receipts"].items()
                         if isinstance(v, dict) and ((v.get("at") or 0) >= cut or (v.get("requeued") and k not in ended))}
        for v in d["receipts"].values():
            lim = 400 if v.get("answer_retry") else 200
            for f in ("why", "detail"):
                if v.get(f):
                    v[f] = scrub(v[f], lim)
            if v.get("prior_why"):
                v["prior_why"] = scrub(v["prior_why"], 200)
    saved = True
    _write(Path(root or cache_root()) / "board-state.json", json.dumps(d, ensure_ascii=False, sort_keys=True), sync=True)
    others = {}
    if isinstance(d.get("drained"), dict):
        try:   # an empty set too, so the two copies stand together. An id the copy holds and D lacks is another cache
            # root's, drained since this pass read it, and stays, bar one a pass took back (requeue_diverged, whose mark
            # its receipt carries until it drains). No lock spans the roots: a save in the same instant can still be lost
            kept = durable.read(state_drained_file(), finite=False)
            if not isinstance(kept, (dict, type(None))):
                raise durable.Unread("no ids")
            others = {k: v for k, v in (kept or {}).items() if k not in again and k not in d["drained"]}
            _write(state_drained_file(), json.dumps(dict(others, **d["drained"]), ensure_ascii=False, sort_keys=True), sync=True)
        except (OSError, durable.Unread):   # a copy torn meanwhile is left for the next pass to name
            saved = False
    if isinstance(d.get("later"), list):
        try:   # with the rows of the ids kept above: this root applies those presses itself on its next pass (act_drain)
            kept, keys = durable.read(state_later_file(), finite=False), {r.get("key") for r in d["later"] if isinstance(r, dict)}
            if not isinstance(kept, (list, type(None))):
                raise durable.Unread("no rows")
            rows = [r for r in kept or [] if isinstance(r, dict) and str(r.get("id") or "") in others and r.get("key") not in keys]
            _write(state_later_file(), json.dumps(rows + d["later"], ensure_ascii=False, sort_keys=True), sync=True)
        except (OSError, durable.Unread):
            saved = False
    return saved


def _at(env):
    """An envelope's `at` as a number: a room event's is the viewer's word, and one that will not read is 0, never an
    error that fails its whole doc's pass (the S4 narrow round's S3)."""
    try:
        v = float((env or {}).get("at") or 0)
    except (TypeError, ValueError, OverflowError):   # a whole number past a double's reach overflows
        return 0.0
    return v if v == v and abs(v) != float("inf") else 0.0   # NaN and ±inf read as 0 (int() of inf raises)


def _said(env):
    """The words of answer ENV, as they go into the box."""
    return str(env.get("text") or "").strip() or ("= recommended" if env.get("kind") == "take" else "")


def _newest(accepted, eid, env, item_id, bstate, doc_key, now):
    """Two answers to one item in one drain (the room's and the local page's): the newest is taken, the other refused as
    superseded. True when `env` is the one kept; `accepted` holds (eid, env, item_id, ...) rows."""
    prior = next((x for x in accepted if x[2] == item_id), None)
    if prior is None:
        return True
    if prior[0] == eid:   # the same envelope twice (a Save resends a doc's every answer): one answer, nothing superseded,
        return False      # and its id never marked drained before its commit (round 2's review, item 2)
    why_sup = "superseded by a newer answer to %s" % item_id
    if _at(env) < _at(prior[1]):
        _refuse(bstate, eid, env.get("kind"), env.get("key"), doc_key, now, why_sup)
        return False
    accepted.remove(prior)
    _refuse(bstate, prior[0], prior[1].get("kind"), prior[1].get("key"), doc_key, now, why_sup)
    return True


def _one_answer(k, accepted, items, bstate, doc_key, now, text):
    """ACCEPTED on the backlog's Course doc with one answer to each question of ITEMS (idea-start S32). A room's time is its
    viewer's word, so the kind comes first: a signed stop, a room's stop, a signed yes, a room's yes; then the newer."""
    import backlog_course
    def rank(n):
        _, env, item_id, val, _, signed = accepted[n]
        with contextlib.suppress(k.Stop):   # what the box would hold: keel drops a line that starts with a Markdown mark
            val = backlog_course.boxed(k, text, item_id, val)
        return bool(val), bool(backlog_course.stops(k, items[item_id], val)), bool(signed), _at(env), n
    best = {}
    for n, a in enumerate(accepted):
        if a[1].get("kind") != "feedback" and (a[2] not in best or rank(n) > rank(best[a[2]])):
            best[a[2]] = n
    kept = [a for n, a in enumerate(accepted) if a[1].get("kind") == "feedback" or best[a[2]] == n]
    for eid, env, item_id, *_ in (a for a in accepted if a not in kept):
        _, stop, signed, *_ = rank(best[item_id])
        _refuse(bstate, eid, env.get("kind"), env.get("key"), doc_key, now,   # a first word board.js's FINAL_RE takes: its draft goes
                "superseded by %s %s to %s" % ("a signed" if signed else "a room's", "stop" if stop else "answer", item_id))
    return kept


def _is_backlog(rel, branch):
    """Whether REL, a board key's own path however it is spelled, is the backlog's Course doc on BRANCH, its Course branch: a
    file at that path on any other branch is a doc like the rest, whose session takes its answers."""
    return board_input.is_course(rel, branch)


def _carried(receipt, data):
    """Whether the backlog's page took the old answer DATA in: its RECEIPT says so, or origin's branch as last fetched."""
    if isinstance(receipt, dict) and receipt.get("state") in ("pushed", "committed"):
        return True
    return any(data["id"] in (_board_events_on(top, data["branch"], data["rel"], complete=True) or {})
               for top in helmlib.repo_tops().get(data["repo"]) or [])


def _drain_top(k, tops, branch):
    """The checkout a doc's answers go to: a name can name two (a private repo and its public twin share a folder name),
    so the one holding the branch, here or on its origin (fetched where neither holds it yet); else the first (the S4
    narrow round's S3: the drainer read the first alone)."""
    def has(t):
        return any(subprocess.run(["git", "-C", str(t), "rev-parse", "-q", "--verify", r + branch],
                                  capture_output=True).returncode == 0 for r in ("refs/heads/", "refs/remotes/origin/"))
    for t in tops:
        if has(t):
            return t
    if len(tops) > 1:
        for t in tops:
            try:
                k.fetch(t, branch)
            except Exception:  # cq: broad-silent that checkout's origin did not answer: the next is asked
                continue
            if has(t):
                return t
    return tops[0]


PRESSED_AGAIN = "it was pressed again on the local board while the publish cap held this one"


def _refuse(bstate, eid, kind, key, doc_key, now, why):
    rec = {"id": eid, "kind": kind, "key": key, "status": "refused", "state": "refused", "why": why,
           "steps": ["sent", "drained", "refused"], "at": now}
    if doc_key:
        rec["doc"] = doc_key
    bstate["receipts"][eid] = rec
    bstate["drained"][eid] = now
    return True


def board_space(root=None):
    """The board's room: the pin this host's deploy keeps (`overview-space.txt`), else `helm/board-space`, which a
    host that does not deploy the board names so its drainer reads the room too (the S4 line: drained on every host
    that has the repo; round 1's review, item 14). None: this host reads no room. On a shared board the configured pin
    goes first: this host's own may still name its earlier private page."""
    import board_publish
    try:
        shared = board_publish.shared_space()
    except board_publish.Unread:   # cq: silent-handler the claim refuses to act on an unread pin; the reader keeps its order
        shared = None
    if shared:
        return shared
    try:
        v = (Path(root or cache_root()) / "overview-space.txt").read_text(encoding="utf-8").strip()
        if v:
            return v
    except OSError:
        pass
    try:
        words, why = helmlib._common().config_read("helm/board-space")
    except Exception:   # noqa: BLE001 — no core: no configured room
        return None
    v = " ".join(words or []).strip() if not why else ""
    return v if re.fullmatch(r"[A-Za-z0-9-]{8,64}", v) else None


PATH_RE = re.compile(r"(?:[A-Za-z][A-Za-z0-9+.-]*://\S+|[\w.-]+@[\w-]+(?:\.[\w-]+)+:\S*|(?<![\w.~])~?/[^\s:;,'\")]+)")


def scrub(text, limit=200):
    """A receipt's why as it leaves this host (state.json, index.html, live_push): no path, URL or remote, which may
    name a login (keel's Stop texts and git's stderr carry them; round 1's review, item 4)."""
    return PATH_RE.sub("…", str(text or ""))[:limit]


def _word_runs(w, most=6):
    """Every run of up to `most` contiguous dot- or hyphen-separated parts of word `w`, separators kept and its ends
    trimmed: "the-acme-corp-side." gives "acme-corp" among the rest."""
    bits = re.split(r"([.-]+)", w.strip(".-"))
    parts = bits[0::2]
    return {"".join(bits[2 * i:2 * j + 1]) for i in range(len(parts)) for j in range(i, min(len(parts), i + most))} - {""}


def public_receipts(rcpts, strip=None, outgoing=False, space=None):
    """The receipts that may leave this host: none of a guarded repo's (its cards are salted, so its receipts would name
    what they hide; round 2's review), and none at all while the guard list will not read. STRIP None: as
    the effective shared-board policy says; True: as a stripped board (local_view's copy for this host), with no read of
    the page. OUTGOING: for a push to SPACE, which raises where that policy does not read, even for an empty payload."""
    if not rcpts and not outgoing:
        return {}
    rcpts = {k: v for k, v in (rcpts or {}).items() if not (outgoing and isinstance(v, dict) and v.get("local_only"))}
    rcpts = {k: {f: x for f, x in v.items() if f != "press"} if isinstance(v, dict) else v for k, v in rcpts.items()}
    if outgoing or not strip:
        import board_publish
        try:
            strip = board_publish.receipt_strip(outgoing=outgoing, space=space) or bool(strip)
        except (RuntimeError, OSError, ValueError):
            if outgoing:
                raise
            return {}
    if not strip:
        return dict(rcpts)
    blind, common, reg, conf = _fence_state()
    if blind:
        return {}
    tops, out = helmlib.repo_tops(), {}
    # a snooze's, a done's or a hail's key is a card's (`pr:<url>`, `run:<repo>/<session>`), never `repo@…`: a receipt
    # written before its repo was guarded names it there for RECEIPT_DAYS, so any word of the key, the doc or the why that
    # is a guarded checkout's name keeps the receipt here (the S4 narrow round's item 2)
    hidden = {n.casefold() for n, ts in tops.items()
              if any(helmlib.guarded(str(t)) for t in ts) or (conf and any(_repo_fenced(n, common, conf, t, reg=reg) for t in (ts or [None])))} | {n.casefold() for n in conf}
    for k, rv in rcpts.items():
        v = rv if isinstance(rv, dict) else {}
        name = str(v.get("key") or v.get("doc") or k).partition("@")
        if name[1] and any(helmlib.guarded(str(t)) for t in tops.get(name[0]) or ()):
            continue
        words = re.split(r"[^\w.-]+", " ".join(str(v.get(f) or "") for f in ("key", "doc", "why", "detail")) + " " + str(k))
        # and a repo guarded by name though this host has no checkout of it (one cloned on the peer alone): the guard
        # reads a bare name as a one-part path (the fix round's review, item 1)
        words = {w.removesuffix(".git") for w in words if w and w not in (".", "..")}
        if any(w.casefold() in hidden or helmlib.guarded(w) for w in words):
            continue
        # the owner's own words ride on a receipt (its `text`, shown on the card in every browser): words that name what
        # the fence hides stay here, the receipt goes without them (the landing review, item 1)
        said = {w.removesuffix(".git") for w in re.split(r"[^\w.-]+", str(v.get("text") or "")) if w and w not in (".", "..")}
        # guarded() stays the one judge, asked of every run of a word's dot- and hyphen-joined parts ("leave acme-corp.",
        # "the acme-corp-side job"), and the names this host knows are found as plain substrings ("the vault2 copy"): a
        # false hit costs only the words on a card, the receipt still goes (the landing review's rounds 2 to 4)
        said = {x for w in said for x in _word_runs(w)}
        low = str(v.get("text") or "").casefold()
        names = hidden | {str(g).casefold() for g in (getattr(helmlib, "GUARDED", ()) or ())}
        if any(w.casefold() in hidden or helmlib.guarded(w) for w in said) or any(n in low for n in names if n):
            rv = {f: x for f, x in v.items() if f != "text"}
        out[k] = rv
    return out


PAGE_SAVES = "page-saves.jsonl"   # keel's watch's note of each Save on a Course page (keel's page_saves_note)
PAGE_RUNG_HOURS = 6                # a page Save's rung shows that long; the board judges its own age too (board.js)


def page_saves_file():
    """keel's state_dir()/page-saves.jsonl, read by path alone: the listener reads it each second, never through keel."""
    return Path(os.environ.get("MEMO_STATE_DIR") or Path(os.environ.get("HOME") or Path.home()) / ".local/state/memo") / PAGE_SAVES


PEER_PAGE_SAVES_EVERY = 15   # the listener reads each peer's note this often: most handed-over docs are deployed elsewhere
# a peer's note, its last lines, read over ssh as doc_pages reads its pins (MEMO_STATE_DIR there is the peer's own)
PEER_PAGE_SAVES = r"""
import os
from pathlib import Path
p = Path(os.environ.get("MEMO_STATE_DIR") or Path.home() / ".local/state/memo") / "page-saves.jsonl"
try:
    print("\n".join(p.read_text(encoding="utf-8", errors="replace").splitlines()[-200:]))
except OSError:
    pass
"""


def peer_page_saves_path():
    return cache_root() / "page-saves-peers.json"


def read_peer_page_saves():
    """{host: [note lines]} the listener last read from each peer; {} when none was read."""
    try:
        d = json.loads(peer_page_saves_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {h: v for h, v in d.items() if isinstance(h, str) and isinstance(v, list)} if isinstance(d, dict) else {}


def poll_peer_page_saves(timeout=10):
    """Each peer's page-saves note read into the cache; True when any peer's lines changed. A peer that does not answer
    keeps its last lines (a page rung ages out on its own)."""
    import asklib
    peers = {} if os.environ.get("PLAN_NO_PEER") else asklib.peer_hosts()
    if not peers:
        return False
    old = read_peer_page_saves()
    new = dict(old)
    for host in sorted(peers):
        out, _ = asklib.peer_ssh(peers[host], [], PEER_PAGE_SAVES, timeout=timeout)
        if out is not None:
            new[host] = [l for l in out.splitlines() if l.startswith("{")][-200:]
    if new == old:
        return False
    p = peer_page_saves_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".%d.tmp" % os.getpid())
    # the peers' doc keys may name a confidential doc: owner-only, as doc_pages keeps its pins (the landing review, item 8)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(json.dumps(new, ensure_ascii=False))
    tmp.replace(p)
    return True


def page_rungs(now=None):
    """{"page:<doc>#Dn": rung} of the Saves keel's watch saw on Course pages in the last PAGE_RUNG_HOURS: the board shows
    those items answered on their page at once, long before the lookout's pass has them in git and the poll drops their
    cards (the owner, 2026-12-13: "they should be reflected nearly instantly, so I know which questions are yet to be
    answered"). The newest Save of an item wins. A rung is the page's word until the lookout's pass says what became of
    its Save (keel's page_saves_outcome, a line per Save seq in the same note): its state is then `taken`, `refused` or
    `held`, with the why, so a Save the pass set aside or could not write stops reading answered (issue
    [page-rung-outcome]). Each rung carries keel's verdict on its viewer (`owner`) and the item's hash at the commit the
    page showed (`hash`), which the board's doneMap requires (issue [donemap-hash]). When the pass keeps the doc's own
    answer, the card comes back once the rung is past its hours."""
    now = time.time() if now is None else now
    out = {}
    try:
        lines = page_saves_file().read_text(encoding="utf-8", errors="replace").splitlines()[-1000:]
    except OSError:
        lines = []
    for rows in read_peer_page_saves().values():   # the peers' watches' notes: a page deployed there is watched there
        lines += [l for l in rows if isinstance(l, str)]
    rows, fate = [], {}
    for line in lines:
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if isinstance(r, dict) and r.get("outcome") in PAGE_OUTCOMES and _num(r.get("seq")) and _num(r.get("at")):
            # by the page's first 8 (an event id's form) and the Save's seq; _fate_of picks among them per Save
            fate.setdefault((str(r.get("space") or "")[:8], r["seq"]), []).append(r)
        elif isinstance(r, dict):
            rows.append(r)
    for r in rows:
        if not isinstance(r.get("items"), dict) or not isinstance(r.get("keys"), list):
            continue
        at = r.get("at") if isinstance(r.get("at"), (int, float)) and not isinstance(r.get("at"), bool) else None
        if at is None or now - at > PAGE_RUNG_HOURS * 3600:
            continue
        o = _fate_of(fate.get((str(r.get("space") or "")[:8], r.get("seq"))) or [], at) if _num(r.get("seq")) else None
        state = o["outcome"] if o else "page"
        why = scrub(str(o.get("why") or ""), 400) if o else ""
        kept = o.get("kept") if o and isinstance(o.get("kept"), dict) else {}
        for doc in r["keys"]:
            if not (isinstance(doc, str) and "@" in doc and ":" in doc):
                continue
            for item, pick in r["items"].items():
                if not (isinstance(item, str) and re.fullmatch(r"D\d+", item)):
                    continue
                k_ = "page:%s#%s" % (doc, item)
                if k_ in out and out[k_]["at"] > at:
                    continue
                hs = r.get("hashes") if isinstance(r.get("hashes"), dict) else {}
                h_ = (hs.get(doc) if isinstance(hs.get(doc), dict) else {}).get(item)
                # an item the pass kept the doc's own answer for: this Save's word on it was not taken, for good
                st_, why_ = ("refused", scrub("kept the doc's answer: %s" % kept[item])[:200]) if item in kept else (state, why)
                out[k_] = dict({"id": k_, "kind": "page", "key": "%s#%s" % (doc, item), "doc": doc, "state": st_,
                                "status": st_, "pick": str(pick)[:40], "at": at,
                                # a note from a watch before this change says nothing of its viewer: no owner's, as the
                                # board reads a rung with no hash (issue [page-rung-outcome])
                                "owner": r.get("owner") is True}, **({"hash": h_} if isinstance(h_, str) and h_ else {}),
                               **({"why": why_} if why_ else {}))
    return out


PAGE_OUTCOMES = ("taken", "refused", "held")   # keel's page_saves_outcome: what the lookout's pass made of a Save


def _fate_of(rows: list, save_at: float):
    """The outcome of the Save noted at SAVE_AT among ROWS, the outcome lines sharing its page and seq (the review loop):
    only a line naming that Save's own time (`save_at`, within a second), or a line naming none (before save_at) written
    no earlier than the Save, so a seq a lost space (M19) or a restarted room used again never takes another Save's word.
    Of those the newest, bar that `taken` beats `held`: the run's host took the Save in, and another host's lookout,
    told under an overridden host rule, only left it on the page (keel's lookout_act)."""
    # a row naming its Save is matched by that time alone; the written-no-earlier test is for a row with none, since
    # it compares this host's clock with the room's (the review loop, round 2: a lagging host's own outcome dropped)
    ok = [o for o in rows if (abs(o["save_at"] - save_at) < 1 if _num(o.get("save_at")) else o["at"] >= save_at - 1)]
    if not ok:
        return None
    best = max(ok, key=lambda o: o["at"])
    if best["outcome"] == "held":
        took = [o for o in ok if o["outcome"] == "taken"]
        if took:
            return max(took, key=lambda o: o["at"])
    return best


def _num(v: object) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def read_receipts(root=None):
    """The board's receipts: the drainer's (board-state.json) and the page Saves keel's watch noted (page_rungs)."""
    return dict(page_rungs(), **read_board_state(root)["receipts"])


def board_receipt_html(receipts=None):
    return '<div id="%s" data-ss-id="%s" hidden data-receipt="%s"></div>' % (
        RECEIPT_ID, RECEIPT_ID, html.escape(json.dumps(receipts or {}, ensure_ascii=False, sort_keys=True), quote=True))


def _mcp(deadline=None):
    import asklib
    key = asklib.sheep_key()
    k = _keel()
    if not (key and k and hasattr(k, "Mcp")):
        return None
    if os.environ.get("MEMO_SHEEP_MCP"):
        k.SHEEP_MCP = os.environ["MEMO_SHEEP_MCP"]
    timeout = min(30, max(5, int(deadline - time.time()))) if deadline else 30
    return k.Mcp(key, timeout=timeout, ua="helm/1 (act)")


def _room_actions(mcp, space, hold=0, status=None):
    """All helm-action room events on `space`, read from seq 0 (a host with no clone leaves an event for one that
    has it, and each host tracks its own drained ids in board-state.json). Strips any `road` or `signed` field, and the
    log's other marks (LOG_MARKS), from the room payload so a room event can never carry `board (signed)`. STATUS, when given, gets `complete` True only
    when the room was read to its end (no answer in a shape this reader has not seen, no page cap): an event missing
    then is gone from the room (settle_requeued)."""
    after, got = 0, []
    for i in range(50):
        res = mcp.call("live_events", {"uuid": space, "after": after, "wait_seconds": hold if i == 0 else 0})
        if not isinstance(res, dict) or not isinstance(res.get("events"), list):
            break   # no `events` list: a shape this reader has not seen, never the room's end
        evs = [e for e in res["events"] if isinstance(e, dict)]
        for e in evs:
            if e.get("name") == ACTION_EVENT and isinstance(e.get("data"), dict):
                frm = e.get("from")
                viewer = str(frm.get("name") if isinstance(frm, dict) else frm if isinstance(frm, str) else "").strip()
                data = {k: v for k, v in e["data"].items() if k not in LOG_MARKS + ("token", "capture_proof")}
                # half an emoji is JSON but no UTF-8: the state it would be saved in could never be written
                viewer, data = json.loads(json.dumps([viewer, data], ensure_ascii=False).encode("utf-8", "replace"))
                got.append({"seq": e.get("seq"), "at": e.get("at"), "from": viewer, "data": data})
        top = max([after] + [e["seq"] for e in evs if isinstance(e.get("seq"), int)])
        if not evs:   # the room's end: an empty page answered in the known shape
            if status is not None:
                status["complete"] = True
            break
        if top <= after:   # events with no seq past the cursor: unread beyond them, so not complete
            break
        after = top
    return got, after


def _board_events_on(top, branch, rel=None, complete=False, timeout=15):
    """{event_id: (commit_sha, state)} of `Board-Event: <id>` trailers on the branch: origin's ref where the repo has
    an origin ("pushed": the once-per-id set every host shares), else the local branch ("committed"). A local commit
    whose push failed is not on origin, so it never reads as pushed (round 1's review, item 11)."""
    if timeout is not None and timeout <= 0:
        if complete:
            print("helm act: event history unreadable (budget exhausted); actions kept for retry", file=sys.stderr)
        return None if complete else {}
    try:
        remote = subprocess.run(["git", "-C", str(top), "remote", "get-url", "origin"],
                                stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout)
        if complete and remote.returncode not in (0, 2):   # 2: this repository has no origin
            print("helm act: feedback event history unreadable; actions kept for retry", file=sys.stderr)
            return None
        ref, state = (("refs/remotes/origin/" + branch, "pushed") if remote.returncode == 0
                      else ("refs/heads/" + branch, "committed"))
        probe = subprocess.run(["git", "-C", str(top), "rev-parse", "-q", "--verify", ref],
                               stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout)
        if probe.returncode:
            if complete and probe.returncode != 1:   # only a missing ref proves an empty event history
                print("helm act: feedback event history unreadable; actions kept for retry", file=sys.stderr)
                return None
            return {}
        # Feedback appends: its event cannot age out or disappear at a document rename. Limit the
        # complete branch walk to commits with event trailers, rather than limiting its history.
        cmd = ["git", "-C", str(top), "log", "--format=%H%x1f%B%x1e", ref]
        cmd += ["--fixed-strings", "--grep=Board-Event:"] if complete else ["-n", "200"]
        if rel and not complete:
            cmd += ["--", rel]
        r = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout)
    except (subprocess.TimeoutExpired, OSError):
        if complete:
            print("helm act: feedback event history unreadable; actions kept for retry", file=sys.stderr)
        return None if complete else {}
    if r.returncode:
        if complete:
            print("helm act: feedback event history unreadable; actions kept for retry", file=sys.stderr)
        return None if complete else {}
    out = {}
    for rec in (r.stdout or "").split("\x1e"):
        sha, sep, body = rec.strip().partition("\x1f")
        if not sep:
            continue
        for eid in re.findall(r"^Board-Event:[ \t]*(\S+)", body, re.M):
            if eid and eid not in out:
                out[eid] = (sha.strip(), state)
    return out


def _answered_by(top, ref, rel, it):
    """Who answered `it` in `rel` at `ref`, for a refusal receipt when an item is already answered: the name a `Relayed
    from` answer carries, else "" — the doc's last commit may be another item's, so its author is no answerer (the
    landing review's S3, pick A). `top` and `ref` are kept for the callers."""
    ans = str(it.get("answer") or "").strip()
    m = re.match(r"^Relayed from (.*?) \(", ans)
    return m.group(1).strip() if m and m.group(1).strip() else ""


def _answered_why(top, ref, rel, it):
    who = _answered_by(top, ref, rel, it)
    return "answered already by %s" % who if who else "answered already"


def _ask_mod():
    return _load_source("helm_ask_mod", str(HERE / "ask"))


def _expand_envelopes(raw_list):
    """Expand a doc-level `save` envelope (`items: {D1: ...}`) or single item envelopes into
    individual `(env, signed, viewer)` tuples."""
    out = []
    for env, signed, viewer in raw_list:
        if not isinstance(env, dict):
            continue
        if env.get("kind") == "save" and str(env.get("doc") or "").strip() and isinstance(env.get("items", {}), dict):
            base_id = str(env.get("id") or "").strip()
            doc_str = str(env["doc"]).strip()
            for it, val in sorted(env.get("items", {}).items()):
                row = val if isinstance(val, dict) else {"text": str(val)}
                txt = str(row.get("text") or "")
                rk = row.get("kind").strip() if isinstance(row.get("kind"), str) else ""
                sub = {"v": 1, "id": str(row.get("id") or ("%s-%s" % (base_id, it))),
                       "kind": "take" if rk == "take" or txt.strip() == "= recommended" else "answer",
                       "key": "%s#%s" % (doc_str, it), "hash": row.get("hash") or env.get("hash"),
                       "text": txt, "keys": row.get("keys", env.get("keys")),
                       "took_ms": row.get("took_ms", env.get("took_ms")), "at": env.get("at")}
                out.append((sub, signed, viewer))
            if isinstance(env.get("feedback"), str) and env["feedback"].strip():
                out.append(({"v": 1, "id": base_id + "-feedback", "kind": "feedback", "key": doc_str,
                             "text": env["feedback"], "at": env.get("at")}, signed, viewer))
        else:
            out.append((env, signed, viewer))
    return out


def _settle_replayed(k, top, branch, rel, refused=()):
    """True when this host's branch was ahead of origin only by board commits whose every `Board-Event` id origin holds
    already (this host's push failed, or two hosts drained one event and the other pushed first), and is now origin's
    again: those answers are on origin, so nothing is lost, and every later answer to the doc would otherwise be refused
    "diverged" (round 2's review, item 14). REFUSED names events that no push owes: signed choices the drain refused for
    their conflict. Never under a worktree that has the branch out, whose files would go stale."""
    git = ["git", "-C", str(top)]
    o_sha = subprocess.run(git + ["rev-parse", "-q", "--verify", "refs/remotes/origin/" + branch], capture_output=True, text=True).stdout.strip()
    l_sha = subprocess.run(git + ["rev-parse", "-q", "--verify", "refs/heads/" + branch], capture_output=True, text=True).stdout.strip()
    if not (o_sha and l_sha):
        return False
    r = subprocess.run(git + ["log", "--format=%H%x1f%B%x1e", "%s..%s" % (o_sha, l_sha)], capture_output=True, text=True)
    recs = [x.strip().partition("\x1f") for x in (r.stdout or "").split("\x1e") if x.strip()]
    if r.returncode or not recs:
        return False
    trees = k.worktrees(top)   # asked only where there is something to settle; an empty list did not read
    if not trees or any(b == branch for _, b in trees) or (hasattr(k, "_branch_wt") and k._branch_wt(top, branch)):
        return False   # _branch_wt: one in the middle of a rebase of it too
    # where a replayed event's original sits: in the commits origin holds and this branch lacks, any doc's (two hosts that
    # drained two docs at once replay both: D6's item 1), read whole, as a busy branch buries them past any count (the D6
    # round's review); and the doc's own newest, where the replay repeats a commit both already share
    have = set(_board_events_on(top, branch, rel)) | set(refused)
    r2 = subprocess.run(git + ["log", "--format=%B%x1e", "%s..%s" % (l_sha, o_sha)], capture_output=True, text=True)
    if r2.returncode:
        return False
    have.update(re.findall(r"^Board-Event:[ \t]*(\S+)", r2.stdout or "", re.M))
    for _, _, body in recs:
        ids = re.findall(r"^Board-Event:[ \t]*(\S+)", body, re.M)
        if not ids or not all(i in have for i in ids):
            return False
    return subprocess.run(git + ["update-ref", "refs/heads/" + branch, o_sha, l_sha], capture_output=True).returncode == 0


RETRY_MAX = 5   # passes a failed push is drained again before its commit is kept, "not pushed" (round 3)


def _drop_local_commit(k, top, branch, sha, ids):
    """Move this host's branch back to origin's after the drain's own commit `sha` failed to push: True when done (the
    branch's tip is that commit, every commit origin lacks carries Board-Event ids all in `ids`, this pass's own or
    origin's, so an earlier "not pushed" commit is never dropped with it (round 3), and no worktree has the branch out,
    whose files would go stale); False leaves the branch as it is."""
    if not sha or any(b == branch for _, b in k.worktrees(top)):
        return False
    git = ["git", "-C", str(top)]
    o_sha = subprocess.run(git + ["rev-parse", "-q", "--verify", "refs/remotes/origin/" + branch], capture_output=True, text=True).stdout.strip()
    l_sha = subprocess.run(git + ["rev-parse", "-q", "--verify", "refs/heads/" + branch], capture_output=True, text=True).stdout.strip()
    if not (o_sha and l_sha) or not l_sha.startswith(sha):
        return False
    r = subprocess.run(git + ["log", "--format=%B%x1e", "%s..%s" % (o_sha, l_sha)], capture_output=True, text=True)
    bodies = [b for b in (r.stdout or "").split("\x1e") if b.strip()]
    if r.returncode or not bodies:
        return False
    for b in bodies:
        got = re.findall(r"^Board-Event:[ \t]*(\S+)", b, re.M)
        if not got or not set(got) <= set(ids):
            return False
    return subprocess.run(git + ["update-ref", "refs/heads/" + branch, o_sha, l_sha], capture_output=True).returncode == 0


HAIL_ABOUT_RE = re.compile(r"^([^:\s]+):([^:\s]+):([^#\s]+)(?:#(D\d+))?$")   # hail's parse_about (charterlib's ABOUT_RE)
HAIL_ENV_DROP = ("CLAUDE_CODE_SESSION_ID", "CLAUDECODE", "HAIL_FROM")   # charterlib's ENV_DROP: a script's hail names no sender


def _hail_about(repo, branch, rel, item_id):
    """`--about`'s words for hail, or [] where hail's parse_about would exit on them (a rel with a space, a `..` segment,
    over 300 characters): the hail then goes as a pointer in its text (the landing review's S3)."""
    about = "%s:%s:%s" % (repo, branch, rel) + ("" if item_id == "feedback" else "#%s" % item_id)
    ok = HAIL_ABOUT_RE.match(about) and len(about) <= 300 and ".." not in str(rel).split("/")
    return ["--about", about] if ok else []


def _hail_env():
    """The environment a board hail runs in: the `helm open` server's or listener's own, less what would name the session
    that started it as the hail's sender (or refuse a hail on that session's own card as a self-hail)."""
    return {k: v for k, v in os.environ.items() if k not in HAIL_ENV_DROP}


def _hail_holder(hinfo, repo, branch, rel, item_id):
    """Hail the session holding a worktree that an answer waits in, with a pointer, never the answer's words. Returns
    the receipt's `detail`: hail's verdict and road, or why no hail went."""
    sid = str((hinfo or {}).get("session") or "").strip()
    if not EVENT_ID_RE.match(sid) or not sid[:1].isalnum():
        return "no session to hail"
    stub = os.environ.get("HELM_HAIL")
    exe = Path(stub) if stub else helmlib.peer("hail")
    if not (exe and Path(exe).is_file()):
        return "hail is not installed here"
    about = _hail_about(repo, branch, rel, item_id)
    text = ("feedback" if item_id == "feedback" else "an answer") + " from the helm board waits in your worktree: run bin/ask apply"
    if not about:
        text += " (%s#%s)" % (re.sub(r"[^A-Za-z0-9._/ -]", "", str(rel))[:160], item_id)
    cmd = ([str(exe)] if os.access(str(exe), os.X_OK) else [sys.executable, str(exe)]) + [
        sid, "--kind", "ask", "--when", "idle", "--text", text, "--json"] + about
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=60, env=_hail_env())
    except (OSError, subprocess.TimeoutExpired) as e:
        return "hail: %s" % str(e)[:120]
    try:
        got = json.loads(r.stdout or "{}")
    except ValueError:
        got = {}
    verdict = got.get("verdict") if isinstance(got, dict) else None
    if r.returncode == 0 and verdict:
        return "hailed: %s via %s" % (verdict, got.get("road") or "-")
    return "hail %s: exit %d" % (verdict or "failed", r.returncode)


def _cond_takes(tier):
    """course-priority: a `yours` tier whose `= recommended` the owner may take as written — a conditional with a
    Reversible line. keel's third field `unmarked` (no Reversible line) is refused as an unmarked plain pick is."""
    t = list(tier or [])
    return t[1:2] == ["conditional"] and (t[2:3] or [None])[0] not in (None, "unmarked")


def _yours_why(tier):
    """The class a refused `= recommended` names: an unmarked conditional reads `unmarked`."""
    t = list(tier or []) + [None, None, None]
    return "unmarked" if t[1] == "conditional" and t[2] in (None, "unmarked") else (t[1] or "yours")


def _drain_held_worktree(wt, hinfo, doc_key, items, bstate, now):
    """Where a live session holds a worktree on the branch on this host, write `ask answer`'s pending row for
    that worktree instead of committing under the session."""
    import asklib
    k = _keel()
    rel = items[0][5]
    doc_file = (Path(wt) / rel).resolve()
    if not str(doc_file).startswith(str(Path(wt).resolve()) + os.sep) or not doc_file.is_file():
        for env, _, _, _, _, _, _ in items:
            eid = str(env["id"])
            bstate["receipts"][eid] = {"id": eid, "kind": env.get("kind"), "key": env.get("key"), "doc": doc_key,
                                       "status": "refused", "state": "refused", "why": "%s is not in %s" % (rel, wt),
                                       "steps": ["sent", "drained", "refused"], "at": now}
            bstate["drained"][eid] = now
        return
    wtext = doc_file.read_text(encoding="utf-8", errors="replace")
    _, parsed, _ = k.parse(wtext)
    _, dec_fields = helmlib.doc_decisions(k, wtext, {r[6] for r in items})
    ask_mod = _ask_mod()
    today = dt.date.today().isoformat()
    sid = str(hinfo.get("session") or "?")[:8]
    # origin's copy too: an item another host's drain answered there is answered, as the plumb road judges it, or
    # ask apply would drop this row once that host's event reads as on origin (finish review, round 2)
    o_ref = "refs/remotes/origin/" + items[0][4]
    # judged only when origin holds commits the worktree lacks: a worktree ahead of origin may have re-asked an item origin
    # still shows answered (finish review, round 3); a copy that will not parse is no judgement, never a refusal
    o_text = ""
    try:
        behind = subprocess.run(["git", "-C", str(wt), "merge-base", "--is-ancestor", o_ref, "HEAD"],
                                capture_output=True, timeout=30).returncode == 1
        if behind:
            o_r = subprocess.run(["git", "-C", str(wt), "show", "%s:%s" % (o_ref, rel)], capture_output=True, text=True, timeout=30)
            o_text = o_r.stdout if o_r.returncode == 0 else ""
    except (subprocess.TimeoutExpired, OSError):
        o_text = ""
    try:
        o_parsed = k.parse(o_text)[1] if o_text else []
    except Exception:   # noqa: BLE001 — keel's Stop on a malformed copy
        o_parsed = []
    held = []
    # an id another host committed to origin first never reaches here (_drain_doc_saves takes it as pushed); one it commits
    # after this row is written, the row's `event` lets ask apply drop (the D6 round's review, round 2)
    for env, signed, viewer, repo, branch, rel, item_id in items:
        eid = str(env["id"])
        if env.get("kind") == "feedback":
            if not str(env.get("text") or "").strip():
                _refuse(bstate, eid, "feedback", doc_key, doc_key, now, "empty feedback")
                continue
            if not any(r[0] == eid for r in held):
                held.append((eid, env, item_id, signed, viewer))
            continue
        it = next((i for i in parsed if i["id"] == item_id), None)
        if not it:
            why = "%s is not in %s" % (item_id, rel)
        elif not helmlib.doc_item_open(k, Path(wt), rel, wtext, it, strict=True):
            why = _answered_why(wt, "HEAD", rel, it)
        elif any(o["id"] == item_id and not helmlib.doc_item_open(k, Path(wt), rel, o_text, o, ref=o_ref, strict=True) for o in o_parsed):
            o_it = next(o for o in o_parsed if o["id"] == item_id)
            why = _answered_why(wt, o_ref, rel, o_it)
        elif not env.get("hash") or re.fullmatch(r"k[0-9a-f]{15}", str(env.get("hash"))):
            why = "no item hash: open the doc and save again"
        elif (dec_fields.get(item_id) or {}).get("hash") and str(env["hash"]) != dec_fields[item_id]["hash"]:
            why = "changed — look again"
        elif not (str(env.get("text") or "").strip() or env.get("kind") == "take"):
            why = "empty answer"
        elif (str(env.get("text") or "").strip() or "= recommended") == "= recommended" and \
                ((dec_fields.get(item_id) or {}).get("tier") or [None])[0] == "yours" and \
                not _cond_takes((dec_fields.get(item_id) or {}).get("tier")):
            # a conditional pick is the owner's to take as written (the builder settles its condition); the rest of yours is not
            why = "changed to %s — choose it yourself" % _yours_why((dec_fields.get(item_id) or {}).get("tier"))
        elif helmlib.signed_only(it) and not signed:
            why = "reopened on a no-pick answer — only %s's signed road releases it" % asklib.owner()
        else:
            why = None
        if why:
            bstate["receipts"][eid] = {"id": eid, "kind": env.get("kind"), "key": env.get("key"), "doc": doc_key,
                                       "status": "refused", "state": "refused", "why": why,
                                       "steps": ["sent", "drained", "refused"], "at": now}
            bstate["drained"][eid] = now
            continue
        if not _newest(held, eid, env, item_id, bstate, doc_key, now):   # the newest of two, as the commit road takes
            continue
        held.append((eid, env, item_id, signed, viewer))
    woken = []
    for eid, env, item_id, signed, viewer in held:
        val = _said(env)
        # the viewer as keel's trailers write it (one line, no backtick), as the commit road names it (round 2's review)
        try:
            vname = _keel().viewer_name(viewer)
        except Exception:   # noqa: BLE001 — an older keel: the name on one line
            vname = " ".join(str(viewer or "").replace("`", "'").split())[:40]
        src = ("%s, board (signed)" % asklib.owner()) if signed else ("%s, board" % vname)
        line = "Relayed from %s (%s, %s): %s" % (vname, src, today, val)
        # the row's time is the answer's own, never this drain's: apply ranks rows by it, and an older board answer drained
        # late would read newer than a relay that came meanwhile (D6's item 5)
        try:
            if env.get("kind") == "feedback":
                # the branch the drain resolved, never the tree's checkout at write time (round 2's review); the
                # landing's marker is judged again under the intake lock, as a /finish may have touched it since the
                # check before this drain began: held, the event stays undrained, no receipt (the finish review's pick A)
                gd = k.tree_git_dir(wt) if hasattr(k, "tree_git_dir") else None
                hold = (Path(gd) / "claude" / "finishing") if gd is not None else None
                if ask_mod.add_pending(Path(wt), rel, item_id, val, viewer, t=int(_at(env)) or None, event=eid,
                                       kind="feedback", branch=branch, hold_if=hold) is None:
                    continue
            else:
                ask_mod.add_pending(Path(wt), rel, item_id, line, viewer, t=int(_at(env)) or None, event=eid, first=True)
        except ask_mod.PendingAnswered as e:
            _refuse(bstate, eid, env.get("kind"), env.get("key"), doc_key, now, str(e))
            continue
        except (Exception, SystemExit) as e:   # noqa: BLE001 — ask's git() exits on a worktree whose git dir will not read:
            # that id is refused, never an exit that ends the whole poll every pass (the D6 round's review, round 2); a
            # signal's exit (an int code: ask poll's _poll_term) goes through (round 3)
            if isinstance(e, SystemExit) and not isinstance(e.code, str):
                raise
            _refuse(bstate, eid, env.get("kind"), env.get("key"), doc_key, now,
                    "the worktree's git will not read (%s): answer where the doc is" % type(e).__name__)
            continue
        rec = {"id": eid, "kind": env.get("kind"), "key": env.get("key"), "doc": doc_key,
               "status": "pending", "state": "pending",
               "why": ("session %s holds the worktree; it takes feedback with bin/ask apply" if env.get("kind") == "feedback"
                       else "session %s holds the worktree; it takes the answer at its next start") % sid,
               "steps": ["sent", "drained", "pending"], "at": now}
        bstate["receipts"][eid] = rec
        bstate["receipts"][doc_key] = rec
        bstate["drained"][eid] = now
        woken.append((rec, item_id))
    if woken:   # the run is woken, as `ask answer`'s held road wakes it: a pointer only, once per worktree (finish review)
        detail = _hail_holder(hinfo, items[0][3], items[0][4], rel, woken[0][1])
        for rec, _ in woken:
            rec["detail"] = detail


BRANCH_NOWHERE_WHY = "the branch is gone from origin and every host for %d days: answer where the doc is now" % RECEIPT_DAYS


_DRAIN_DEADLINE = None
_DRAIN_WORK = None
_DRAIN_CONFLICTED = frozenset()   # signed choices refused for their conflict: a local commit of one is never pushed
_DRAIN_CUTOVER = frozenset()   # ids drained before this host had an inbox: a local commit of one goes out with the next push


def _drain_doc_saves(doc_key, items, bstate, now, deadline=None):
    """Drain answers, takes and feedback for `doc_key` (`repo@branch:rel`) in one commit per doc, on the backlog's Course
    doc in one per road: a signed yes and a room's never share a commit, and the second reads the branch afresh."""
    later = _drain_doc_road(doc_key, items, bstate, now, deadline)
    if later:
        try:
            _drain_doc_road(doc_key, later, bstate, now, deadline)
        except (Exception, SystemExit) as e:   # noqa: BLE001  # cq: broad-except its own rows alone are refused, as act_drain refuses a doc's
            if isinstance(e, SystemExit) and not isinstance(e.code, str):
                raise
            for env in (r[0] for r in later if str(r[0]["id"]) not in bstate["drained"]):
                _refuse(bstate, str(env["id"]), env.get("kind"), env.get("key"), doc_key, now,
                        "the drain failed (%s): answer where the doc is" % type(e).__name__)


def _plumb_where_kw(fn: object, deadline: object, item_ids: list) -> dict:
    """Keyword arguments for keel's plumb_where, keeping older unpinned keel compatible."""
    kw = {"deadline": deadline}
    try:
        params = inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return kw
    if "item_ids" in params or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()):
        kw["item_ids"] = item_ids
    return kw


def _drain_doc_road(doc_key, items, bstate, now, deadline=None):
    """One commit of _drain_doc_saves' through keel's `plumb_where` and `plumb_commit` (or `ask`'s pending row when a
    session holds the worktree). Returns the rows left for a commit of their own, those of the backlog's other road."""
    import asklib
    if deadline is None:
        deadline = _DRAIN_DEADLINE
    work_by_eid = _DRAIN_WORK
    k = _keel()
    if not k:
        return
    repo, branch, rel = items[0][3], items[0][4], items[0][5]
    complete = any(row[0].get("kind") == "feedback" for row in items)
    tops = helmlib.repo_tops().get(repo) or []
    if not tops:
        return   # a host with no clone of the repo drains nothing and leaves the event for one that has it
    if helmlib.guard_unread():   # a guard list that will not read now (a torn registry) may read next pass: left undrained,
        return                   # never refused for good (round 2's review, item 3), as a failed fetch is
    # a stripped guarded card shows nothing, so nothing is answered from it: every checkout of the name, as public_receipts
    # judges; the owner's own board shows it whole, and its Save is drained as any other (helmlib.board_strips)
    if helmlib.board_strips() and any(helmlib.guarded(str(Path(t).resolve())) for t in tops):
        for env in (r[0] for r in items):
            eid = str(env["id"])
            bstate["receipts"][eid] = {"id": eid, "kind": env.get("kind"), "key": env.get("key"), "doc": doc_key,
                                       "status": "refused", "state": "refused", "why": "guarded: answer where the doc is",
                                       "steps": ["sent", "drained", "refused"], "at": now}
            bstate["drained"][eid] = now
        return

    def _write_retry(rows, why, historical=False):
        merge_why = getattr(k, "_merge_prior_why", lambda w, _p: (w, None))
        for env in (r[0] for r in rows):
            eid = str(env["id"])
            prev = bstate["receipts"].get(eid)
            prior = prev.get("prior_why") or (prev.get("why") if isinstance(prev, dict) and prev.get("answer_retry") else None) if isinstance(prev, dict) else None
            merged_why, prior_why = merge_why(why, prior)
            if eid in _UNKEPT:
                merged_why = _unkept_why(merged_why)
            rec = {"id": eid, "kind": env.get("kind"), "key": env.get("key"), "doc": doc_key,
                   "status": "retry", "state": "retry", "why": merged_why,
                   "answer_wait": not historical, "answer_retry": True,
                   "steps": ["sent", "drained", "retry"], "at": now}
            if prior_why:
                rec["prior_why"] = prior_why
            for kept in ("requeued", "tries", "unread_since"):   # tries: a push origin keeps refusing still ends at RETRY_MAX
                if isinstance(prev, dict) and prev.get(kept):
                    rec[kept] = prev[kept]
            bstate["receipts"][eid] = rec
            bstate["receipts"][doc_key] = rec

    def _lock_read(rows):
        """This pass read the backlog worktree's lock: the days it did not read (`unread_since`) end."""
        for eid in (str(r[0]["id"]) for r in rows):
            (bstate["receipts"].get(eid) or {}).pop("unread_since", None)

    def _wait_over(rows, why):
        """The guard let these answers through and they wait on WHY now: an earlier refusal's card and reason end."""
        for r in rows:
            eid = str(r[0]["id"])
            prev = bstate["receipts"].get(eid)
            if isinstance(prev, dict) and prev.get("answer_retry"):
                rec = {f: v for f, v in prev.items() if f not in ("answer_wait", "answer_retry", "prior_why", "unread_since", "local_only")}
                bstate["receipts"][eid] = bstate["receipts"][doc_key] = dict(rec, why=why, at=now)
            elif _is_backlog(rel, branch) and eid not in bstate["drained"]:
                board_drain.defer_backlog(bstate, [r], doc_key, now, why)

    if not hasattr(k, "landed_answer_refusal"):   # plugins are unpinned: a keel from before the guard cannot say where they may go
        _write_retry(items, "keel needs updating before it can take this answer; saved words wait for retry")
        return
    top = Path(_drain_top(k, tops, branch)).resolve()
    read_refusal = None
    has_origin = False
    try:
        tmo = k._answer_net_timeout(deadline) if hasattr(k, "_answer_net_timeout") else 30
        if tmo <= 0:
            read_refusal = ("the branch fetch failed (timed out); saved words wait for retry", False)
        else:
            origin_r = subprocess.run(["git", "-C", str(top), "config", "--get", "remote.origin.url"],
                                      stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=tmo)
            if origin_r.returncode not in (0, 1):
                read_refusal = ("the repository origin config could not be read; saved words wait for retry", False)
            elif origin_r.returncode == 0 and origin_r.stdout.strip():
                has_origin = True
                net = k._answer_git_env(top, deadline=deadline) if hasattr(k, "_answer_git_env") else None
                tmo = k._answer_net_timeout(deadline) if hasattr(k, "_answer_net_timeout") else 60
                if tmo <= 0:
                    read_refusal = ("the branch fetch failed (timed out); saved words wait for retry", False)
                else:
                    k.fetch(top, branch, timeout=tmo, env=net)
    except (OSError, subprocess.TimeoutExpired, k.Stop):
        read_refusal = ("the branch fetch failed; saved words wait for retry", False)
    # Recover a lost successful receipt before refusing any still-outstanding answer's destination.
    # Use the complete read so history read failures differ from an empty history for every kind.
    hist_tmo = min(15.0, k._answer_net_timeout(deadline)) if hasattr(k, "_answer_net_timeout") else 15
    on_origin = {} if read_refusal else _board_events_on(top, branch, rel, complete=True, timeout=hist_tmo)
    if on_origin is None:
        read_refusal = ("the answer history could not be read; saved words wait for retry", False)
        on_origin = {}
    remaining = []
    for row in items:
        env = row[0]
        eid = str(env["id"])
        if eid in on_origin:
            o_sha, o_state = on_origin[eid]
            rec = {"id": eid, "kind": env.get("kind"), "key": env.get("key"), "doc": doc_key,
                   "status": o_state, "state": o_state, "sha": o_sha[:7],
                   "steps": ["sent", "drained", "committed"] + (["pushed"] if o_state == "pushed" else []), "at": now}
            bstate["receipts"][eid] = rec
            bstate["receipts"][doc_key] = rec
            bstate["drained"][eid] = now
        else:
            remaining.append(row)
    if not remaining:
        return
    items = remaining
    board_items = [r[6] for r in items if re.fullmatch(r"D\d+", str(r[6]))]
    refusal = read_refusal or k.landed_answer_refusal(top, branch, rel, board_items, deadline=deadline)
    if refusal:
        waiting = []
        for row in items:   # another host took these words in and they landed: this answer is delivered, as a page Save's is
            env = row[0]
            words = _said(env)
            data = {"feedback": words} if env.get("kind") == "feedback" else {"items": {row[6]: words}}
            if not words or k._is_temp_answer_why(refusal[0]) or not k.saves_on_main(
                    top, branch, rel, [{"data": data}], asked={row[6]: str(env.get("hash") or "")}, deadline=deadline):
                waiting.append(row)
                continue
            eid = str(env["id"])
            bstate["receipts"][eid] = bstate["receipts"][doc_key] = {
                "id": eid, "kind": env.get("kind"), "key": env.get("key"), "doc": doc_key, "status": "pushed", "state": "pushed",
                "why": "main holds these words already", "steps": ["sent", "drained", "committed", "pushed"], "at": now}
            bstate["drained"][eid] = now
        if waiting and len(waiting) < len(items) and not read_refusal:
            again = k.landed_answer_refusal(top, branch, rel,
                                            [r[6] for r in waiting if re.fullmatch(r"D\d+", str(r[6]))],
                                            deadline=deadline)
            if again:   # a passing failure keeps what the first verdict found
                merge_why = getattr(k, "_merge_prior_why", lambda w, _p: (w, None))
                refusal = (merge_why(again[0], refusal[0])[0], again[1])
        _write_retry(waiting, refusal[0], refusal[1])
        return
    if has_origin:
        if subprocess.run(["git", "-C", str(top), "rev-parse", "-q", "--verify", "refs/heads/" + branch],
                          stdin=subprocess.DEVNULL, capture_output=True).returncode != 0:
            o_sha = subprocess.run(["git", "-C", str(top), "rev-parse", "-q", "--verify", "refs/remotes/origin/" + branch],
                                   stdin=subprocess.DEVNULL, capture_output=True, text=True).stdout.strip()
            if o_sha:
                subprocess.run(["git", "-C", str(top), "update-ref", "refs/heads/" + branch, o_sha, ""],
                               stdin=subprocess.DEVNULL, capture_output=True)
                subprocess.run(["git", "-C", str(top), "config", "branch.%s.remote" % branch, "origin"],
                               stdin=subprocess.DEVNULL, capture_output=True)
                subprocess.run(["git", "-C", str(top), "config", "branch.%s.merge" % branch, "refs/heads/" + branch],
                               stdin=subprocess.DEVNULL, capture_output=True)
    orig_pin_row = k.pin_row
    orig_sid = os.environ.pop("CLAUDE_CODE_SESSION_ID", None)
    try:
        def _pin_row(key, pin):
            r = orig_pin_row(key, pin)
            if key == doc_key and not (pin or {}).get("repo_path"):
                r["repo"] = str(top)
                r["path"] = str(top / rel)
            return r
        k.pin_row = _pin_row
        if _is_backlog(rel, branch) and has_origin:   # past a branch left diverged keel writes onto origin and mends nothing
            _settle_replayed(k, top, branch, rel, _DRAIN_CONFLICTED)
        plumb_kw = _plumb_where_kw(k.plumb_where, deadline, board_items)
        try:
            loc = k.plumb_where(doc_key, **plumb_kw)
        except Exception as e1:   # noqa: BLE001 — a divergence of board commits origin holds already: settled, asked again (a keel before origin_only; today's writes past it)
            if not ("have diverged" in str(e1) and _settle_replayed(k, top, branch, rel)):
                raise
            loc = k.plumb_where(doc_key, **plumb_kw)
    except getattr(k, "AnswerGuardStop", ()) as e:
        _lock_read(remaining)   # past the worktree's lock and status, or a guard that failed just before them: that only waits longer
        _write_retry(remaining, str(e), getattr(e, "historical", False))
        return
    except Exception as e:   # noqa: BLE001 — keel's Stop when a worktree is held, diverged, or missing
        wt = k._branch_wt(top, branch) if hasattr(k, "_branch_wt") else next((w for w, b in k.worktrees(top) if b == branch), None)
        trees = k.worktrees(top)
        if _is_backlog(rel, branch) and "its session takes the Saves" in str(e) and not (wt and trees):
            # keel found the branch's worktree a moment ago, so a list without it did not read: the next pass asks again
            _write_retry(remaining, "the list of worktrees did not read; the answer goes in once it does", True)
            return
        if wt and not any(b == branch for _, b in trees):
            # found by its rebase record alone, HEAD detached: a commit now would move the ref the rebase is to end on, so
            # the Saves wait undrained, held or not; one older than RECEIPT_DAYS is refused, so a rebase nobody ends
            # does not hold the owner's words for good
            for env, _, _, _, _, _, _ in remaining:
                if _at(env) and now - _at(env) > RECEIPT_DAYS * 86400:
                    _refuse(bstate, str(env["id"]), env.get("kind"), env.get("key"), doc_key, now,
                            "sent over %d days ago, with an unfinished rebase in %s (worktree %s): end it there, then answer again"
                            % (RECEIPT_DAYS, wt, Path(wt).name))   # its name too: the board's scrub takes the path out
            _wait_over(remaining, "a rebase of the branch is unfinished; the answer goes in once it ends")
            return
        hinfo = k.holder(wt, me=False) if wt else None
        if wt and _is_backlog(rel, branch) and (hinfo or "its session takes the Saves" in str(e)):
            # the commit `ask apply` makes of a pending row names neither the answer's road nor its event and reads as a hand
            # edit, so a room's yes would grant there (idea-start S23): the answers wait undrained until the worktree is let go,
            # clean. One left with work unfinished holds them for RECEIPT_DAYS, as a rebase above does. One whose lock or status
            # does not read does so from the first pass that could not: a read that failed once ends no wait. The lock read
            # here is a second one and may answer where keel's own did not, so work is unfinished only where the Stop says so
            held = "unknown" not in hinfo if hinfo else "held by session" in str(e)
            lost = not held and (bool(hinfo) or not re.search(r": (uncommitted changes in |a git \S+ in progress)", str(e)))
            waiting = [r for r in remaining if r[0].get("kind") != "feedback"]
            since = {str(r[0]["id"]): (bstate["receipts"].get(str(r[0]["id"])) or {}).get("unread_since") or now if lost else _at(r[0]) for r in waiting}
            left = "the git of worktree %s has not read for %d days: mend" % (Path(wt).name, RECEIPT_DAYS) if lost else \
                "sent over %d days ago, with work unfinished in worktree %s: end" % (RECEIPT_DAYS, Path(wt).name)
            for env in (r[0] for r in waiting if not held and since[str(r[0]["id"])] and now - since[str(r[0]["id"])] > RECEIPT_DAYS * 86400):
                _refuse(bstate, str(env["id"]), env.get("kind"), env.get("key"), doc_key, now,
                        left + " it there, then answer again")
            waiting = [r for r in waiting if str(r[0]["id"]) not in bstate["drained"]]
            if not lost:
                _lock_read(waiting)
            _write_retry(waiting,
                         "a session holds the backlog's worktree; the answer goes in once it lets go" if held else
                         "the git of the backlog's worktree %s does not read; the answer goes in once it is mended" % Path(wt).name if lost else
                         "work is unfinished in the backlog's worktree %s; the answer goes in once it is committed" % Path(wt).name,
                         bool(held))   # a session's hold ends by itself: the owner has nothing to do, so no card asks it
            for eid in (str(r[0]["id"]) for r in waiting if lost):
                bstate["receipts"][eid]["unread_since"] = since[eid]
            remaining = [r for r in remaining if r[0].get("kind") == "feedback"]
            if not remaining:
                return
        if wt and hinfo:
            # a /finish landing the worktree (its `finishing` marker, step 6 on) read the intake at step 6 already, and its
            # ExitWorktree removes the git dir with the intake: feedback waits undrained (the Backlog doc's with a `retry` receipt), and the pass after
            # the landing ends refuses it as the branch's other Saves (this landing's review, pick A)
            gd = k.tree_git_dir(wt) if hasattr(k, "tree_git_dir") else None
            if gd is not None and (Path(gd) / "claude" / "finishing").exists():
                _wait_over([r for r in remaining if r[0].get("kind") == "feedback"],
                           "the branch is being landed; the feedback is read once that ends")
                remaining = [r for r in remaining if r[0].get("kind") != "feedback"]
                if not remaining:
                    return
            _drain_held_worktree(wt, hinfo, doc_key, remaining, bstate, now)
            return
        if "fetch failed" in str(e):   # the network, not the doc: left undrained for the next pass,
            if _is_backlog(rel, branch):
                board_drain.defer_backlog(bstate, remaining, doc_key, now, "the branch fetch failed; saved words wait for retry")
            return                                      # never refused for good (the S4 narrow round's S3)
        if not any(subprocess.run(["git", "-C", str(top), "rev-parse", "-q", "--verify", ref + branch],
                                  capture_output=True, timeout=30).returncode == 0
                   for ref in ("refs/heads/", "refs/remotes/origin/")):
            # a repo with no origin whose clone lacks the branch (with an origin, the guard above holds it as absent): another
            # host holds it, so the event is left for that host, as a host with no clone leaves it (finish review, round 1);
            # one older than RECEIPT_DAYS is refused, so a branch no host will ever push ends the wait (this landing's review)
            for env, _, _, _, _, _, _ in remaining:
                if _at(env) and now - _at(env) > RECEIPT_DAYS * 86400:
                    _refuse(bstate, str(env["id"]), env.get("kind"), env.get("key"), doc_key, now, BRANCH_NOWHERE_WHY)
            if _is_backlog(rel, branch):
                board_drain.defer_backlog(bstate, remaining, doc_key, now,
                                          "this host does not have the backlog branch yet; saved words wait for retry", local_only=True)
            return
        why = "diverged: answer where the doc is" if "have diverged" in str(e) else str(e)
        if _is_backlog(rel, branch) and not (isinstance(e, k.Stop) and (
                " is not on " in str(e) or "--plumb writes claude/* branches only" in str(e))):
            _write_retry(remaining, why)
            return
        for env, _, _, _, _, _, _ in remaining:
            eid = str(env["id"])
            bstate["receipts"][eid] = {"id": eid, "kind": env.get("kind"), "key": env.get("key"), "doc": doc_key,
                                       "status": "refused", "state": "refused", "why": why,
                                       "steps": ["sent", "drained", "refused"], "at": now}
            bstate["drained"][eid] = now
        return
    finally:
        k.pin_row = orig_pin_row
        if orig_sid is not None:
            os.environ["CLAUDE_CODE_SESSION_ID"] = orig_sid
    _lock_read(remaining)
    # a run of this branch still building on some host: a push onto origin's tip would make that run's next push
    # refused and leave its commits on its host, as ask's owner intake refuses (branch_run_going). The answers wait
    # undrained, and the pass after the run ends pushes them (the landing review's round 2, pick A). A queue that will
    # not read is going (fail closed, ask's rule).
    try:
        going = _ask_mod().branch_run_going(top, branch)
    except (Exception, SystemExit) as e:   # noqa: BLE001 — ask unreadable: unknown, so wait
        if isinstance(e, SystemExit) and not isinstance(e.code, str):
            raise
        going = "whether a run of %s is going is unknown" % branch
    if going:
        _wait_over(remaining, "a run of the branch may still be going; the answer goes in once it ends")
        return
    hist_tmo = min(15.0, k._answer_net_timeout(deadline)) if hasattr(k, "_answer_net_timeout") else 15
    on_origin = _board_events_on(top, branch, rel, complete=True, timeout=hist_tmo)
    if on_origin is None:
        _write_retry(remaining, "the answer history could not be read; saved words wait for retry", False)
        return
    ahead_local = {}
    if _is_backlog(rel, branch) and has_origin and not loc.get("origin_only"):
        ahead_local = board_drain.local_ahead_events(top, branch, timeout=hist_tmo)
        if ahead_local is None:
            _write_retry(remaining, "the local answer history could not be read; saved words wait for retry", False)
            return
    _, parsed, _ = k.parse(loc["text"])
    _, dec_fields = helmlib.doc_decisions(k, loc["text"], {r[6] for r in remaining})
    conflict_skip = set()
    if _is_backlog(rel, branch):
        by_it = {}
        for row in remaining:
            r_env, r_signed, _, _, _, _, r_item = row
            r_eid = str(r_env["id"])
            if not r_signed or r_env.get("kind") == "feedback" or r_eid in on_origin:
                continue
            if work_by_eid is not None and (work_by_eid.get(r_eid) or (None, {}))[1].get("narrowed") != "yes":
                continue
            by_it.setdefault(r_item, []).append(row)
        for c_item, grp in by_it.items():
            if len({str(r[0]["id"]) for r in grp}) < 2:
                continue
            c_it = next((i for i in parsed if i["id"] == c_item), None)
            if not c_it:
                continue
            choices = {c for c in (board_drain.choice_of(c_it, str(r[0].get("text") or "").strip()) for r in grp) if c is not None}
            if len(choices) > 1:
                neid = str(max(grp, key=lambda r: _at(r[0]))[0]["id"])
                recv = (work_by_eid.get(neid) or (None, {}))[1].get("received_at") if work_by_eid else None
                same_item = [r for r in remaining if r[6] == c_item and r[0].get("kind") != "feedback"
                             and str(r[0]["id"]) not in on_origin]   # another host's push meanwhile: pushed, below
                stopped = board_drain.stop_conflict(doc_key, c_item, neid, received_at=recv, deadline=deadline)
                if stopped:
                    for r in same_item:
                        reid = str(r[0]["id"])
                        if work_by_eid is not None and (work_by_eid.get(reid) or (None, {}))[1].get("narrowed") in board_drain.STOP_OUTCOMES:
                            continue
                        _refuse(bstate, reid, r[0].get("kind"), r[0].get("key"), doc_key, now,
                                board_drain.conflict_why(c_item, stopped))
                        conflict_skip.add(reid)
                else:
                    _write_retry(same_item, "conflicting signed answers to %s; waiting for backlog writer" % c_item)
                    conflict_skip.update(str(r[0]["id"]) for r in same_item)
    if ahead_local:
        auth_rem = {str(r[0]["id"]) for r in remaining if str(r[0]["id"]) not in conflict_skip and str(r[0]["id"]) not in on_origin}
        unauth_ahead = set(ahead_local) - auth_rem - _DRAIN_CUTOVER
        if unauth_ahead:
            remaining = [r for r in remaining if str(r[0]["id"]) not in conflict_skip]
            if not remaining:
                return
            o_loc = board_drain.origin_loc(top, branch, loc, timeout=hist_tmo)
            if o_loc is None:
                _write_retry(remaining, "unpushed local backlog commit awaits authorization; saved words wait for retry", False)
                return
            loc = o_loc
            _, parsed, _ = k.parse(loc["text"])
            _, dec_fields = helmlib.doc_decisions(k, loc["text"], {r[6] for r in remaining})
        else:
            push_only = [r for r in remaining if str(r[0]["id"]) in auth_rem and str(r[0]["id"]) in ahead_local]
            if push_only:
                ok_p, why_p = board_drain.push_local_branch(k, top, branch, tip_sha=loc["base"], origin_tip=loc.get("tip"), deadline=deadline)
                if ok_p:
                    loc = dict(loc, tip=loc["base"])   # origin's now, the lease of this pass's own push
                    for env, *_ in push_only:
                        eid = str(env["id"])
                        rec = {"id": eid, "kind": env.get("kind"), "key": env.get("key"), "doc": doc_key,
                               "status": "pushed", "state": "pushed", "sha": ahead_local[eid][:7],
                               "steps": ["sent", "drained", "committed", "pushed"], "at": now}
                        bstate["receipts"][eid] = rec
                        bstate["receipts"][doc_key] = rec
                        bstate["drained"][eid] = now
                else:
                    try:
                        k.fetch(top, branch)
                    except Exception:  # cq: broad-silent the network: origin's ref as it stands
                        pass
                    recheck = _board_events_on(top, branch, rel, complete=True, timeout=hist_tmo) or {}
                    still = []
                    for r in push_only:
                        env = r[0]
                        eid = str(env["id"])
                        if eid in recheck:
                            o_sha, o_state = recheck[eid]
                            rec = {"id": eid, "kind": env.get("kind"), "key": env.get("key"), "doc": doc_key,
                                   "status": o_state, "state": o_state, "sha": o_sha[:7],
                                   "steps": ["sent", "drained", "committed", o_state], "at": now}
                            bstate["receipts"][eid] = rec
                            bstate["receipts"][doc_key] = rec
                            bstate["drained"][eid] = now
                        else:
                            still.append(r)
                    if still:
                        _write_retry(still, "not pushed: %s" % (why_p or "push failed"), False)
                pushed_set = {str(r[0]["id"]) for r in push_only}
                remaining = [r for r in remaining if str(r[0]["id"]) not in pushed_set]
                if not remaining:
                    return
    accepted, accepted_map, accepted_viewers, others = [], {}, [], set()
    backlog, yields = _is_backlog(rel, branch), set()   # YIELDS: the (event, question) pairs that replace a room's answer on the backlog
    if backlog:
        import backlog_course
        boxes = {i["id"]: i for i in parsed}
        try:
            yields = {(str(r[0]["id"]), r[6]) for r in remaining if str(r[0]["id"]) not in on_origin and backlog_course.folded(boxes.get(r[6]))
                      and backlog_course.gives_way(k, top, loc["base"], boxes[r[6]], _said(r[0]), r[1])}
        except backlog_course.Unread:
            _write_retry(remaining, "the answer history could not be read; saved words wait for retry", False)
            return
    for env, signed, viewer, _, _, _, item_id in remaining:
        eid = str(env["id"])
        if eid in conflict_skip:
            continue
        if eid in on_origin:
            o_sha, o_state = on_origin[eid]
            rec = {"id": eid, "kind": env.get("kind"), "key": env.get("key"), "doc": doc_key,
                   "status": o_state, "state": o_state, "sha": o_sha[:7],
                   "steps": ["sent", "drained", "committed"] + (["pushed"] if o_state == "pushed" else []), "at": now}
            bstate["receipts"][eid] = rec
            bstate["receipts"][doc_key] = rec
            bstate["drained"][eid] = now
            continue
        it = next((i for i in parsed if i["id"] == item_id), None)
        val = _said(env)
        tier = ((dec_fields.get(item_id) or {}).get("tier") or [None])
        feedback = env.get("kind") == "feedback"
        if feedback:
            why = None if val else "empty feedback"
        elif not it:
            why = "%s is not in %s" % (item_id, rel)
        elif not helmlib.doc_item_open(k, top, rel, loc["text"], it, ref=loc["base"], strict=True) and (eid, item_id) not in yields:
            if (backlog and signed and work_by_eid is not None
                    and (work_by_eid.get(eid) or (None, {}))[1].get("narrowed") == "yes"):
                new_c, old_c = board_drain.choice_of(it, val), board_drain.choice_of(it, it.get("answer"))
                if new_c and old_c and new_c != old_c:
                    owner_box = board_drain.box_is_owner(k, top, loc["base"], item_id, it.get("answer"), timeout=hist_tmo)
                    if owner_box is None:
                        _write_retry([(env, signed, viewer, repo, branch, rel, item_id)],
                                     "the standing answer's provenance could not be read; saved words wait for retry")
                        continue
                    if owner_box:
                        recv = work_by_eid[eid][1].get("received_at")
                        stopped = board_drain.stop_conflict(doc_key, item_id, eid, received_at=recv, deadline=deadline)
                        if stopped:
                            _refuse(bstate, eid, env.get("kind"), env.get("key"), doc_key, now,
                                    board_drain.conflict_why(item_id, stopped))
                        else:
                            _write_retry([(env, signed, viewer, repo, branch, rel, item_id)],
                                         "conflicting signed answers to %s; waiting for backlog writer" % item_id)
                        continue
            why = _answered_why(top, loc["base"], rel, it)
        elif not env.get("hash") or re.fullmatch(r"k[0-9a-f]{15}", str(env.get("hash"))):
            why = "no item hash: open the doc and save again"
        elif (dec_fields.get(item_id) or {}).get("hash") and str(env["hash"]) != dec_fields[item_id]["hash"]:
            why = "changed — look again"
        elif not val:
            why = "empty answer"
        elif val == "= recommended" and tier[0] == "yours" and not _cond_takes(tier):   # a conditional is taken as written
            why = "changed to %s — choose it yourself" % _yours_why(tier)
        elif helmlib.signed_only(it) and not signed and (eid, item_id) not in yields:
            why = "reopened on a no-pick answer — only %s's signed road releases it" % asklib.owner()
        else:
            why = None
        if why:
            bstate["receipts"][eid] = {"id": eid, "kind": env.get("kind"), "key": env.get("key"), "doc": doc_key,
                                       "status": "refused", "state": "refused", "why": why,
                                       "steps": ["sent", "drained", "refused"], "at": now}
            bstate["drained"][eid] = now
            continue
        if any(a[0] == eid and (feedback or backlog and a[2] == item_id) for a in accepted):
            continue   # a doc Save and a single envelope can expand to the same feedback event
        if not feedback and not backlog and not _newest(accepted, eid, env, item_id, bstate, doc_key, now):
            continue
        accepted.append((eid, env, item_id, val, viewer, signed))
    later = []
    if backlog:
        accepted = _one_answer(k, accepted, boxes, bstate, doc_key, now, loc["text"])
    if backlog and len({bool(a[5]) for a in accepted}) > 1:
        rooms = {(a[0], a[2]) for a in accepted if not a[5]}
        later = [r for r in remaining if not r[1] and (str(r[0]["id"]), r[6]) in rooms]
        accepted = [a for a in accepted if a[5]]
    feedback_blocks = []
    for _, env, item_id, val, viewer, signed in accepted:   # after every supersede: a dropped answer leaves no value or viewer
        if env.get("kind") == "feedback":
            feedback_blocks.append(val)
        else:
            accepted_map[item_id] = val
        accepted_viewers.append(viewer)
        if not signed and not k.owner_viewer(viewer):
            others.add(item_id)
    if not accepted:
        return
    new_text, rep = k.merge(loc["text"], {"items": accepted_map, "feedback": "\n\n".join(feedback_blocks)},
                            today=dt.date.today().isoformat(), others=others)
    items_changed = list(dict.fromkeys(list(rep.get("changed") or []) + list(accepted_map.keys())))
    what = ", ".join(items_changed + (["feedback"] if feedback_blocks else []))
    eids = [a[0] for a in accepted]
    # keel's lookout files a commit holding its own `Taken-By:` or a `Saved-Items:` trailer as a page Save whose event
    # has acted already, and wakes nobody (keel's answer_events and not_owners_answer); a board answer raises no page
    # event, so its commit names helm's tool instead and leaves Saved-Items out: the lookout then reads it as the
    # owner's answer and wakes the run waiting on it (round 1's review, item 22). `Board-Event` is the once-per-id mark.
    orig_taken, ties = k.TAKEN_BY, ""
    if backlog:
        import backlog_road
        ties = backlog_road.trailers(accepted[0][5], [(a[2], a[0]) for a in accepted if a[1].get("kind") != "feedback"])
    try:
        k.TAKEN_BY = "".join("Board-Event: %s\n" % eid for eid in eids) + ties + BOARD_TAKEN_BY
        sha, push_res = k.plumb_commit(loc, new_text, what, saved_by=accepted_viewers)
    except getattr(k, "AnswerGuardStop", ()) as e:   # neither origin nor the branch here took it
        _write_retry([a[1:2] for a in accepted], str(e))
        return
    finally:
        k.TAKEN_BY = orig_taken
    pushed = push_res == "pushed"
    no_origin = push_res == "no origin"   # a local-only repo: the commit is the whole road (the D6 round's review, round 2)
    why_push = None if pushed or no_origin else (push_res[len("not pushed: "):] if push_res.startswith("not pushed: ") else push_res)
    st_word = "pushed" if pushed else "committed" if no_origin else "not pushed"
    on_after, retry = {}, False
    lost = push_res == getattr(k, "LEASE_LOST", None)   # origin's branch moved or went before the push: no try is spent
    if not (pushed or no_origin) and subprocess.run(["git", "-C", str(top), "remote", "get-url", "origin"], capture_output=True).returncode == 0:
        # a push that failed (a lost two-host race, the network): origin's word is read again, and an id it holds is pushed
        # there (the D6 round's review); the rest are drained again next pass onto origin's tip, from their envelopes, which
        # the log and the room keep: this host's commit goes back to origin's, where no worktree has the branch out, so a
        # failed push never strands an answer on one host's branch nor leaves it diverged (the D6 round's review, round 2)
        try:
            k.fetch(top, branch)
        except Exception:  # cq: broad-silent the network: origin's ref as it stands
            pass
        # the backlog's whole: a signed yes in the words a room's stood in changes no line. Unread, it is tried again all the
        # same, for the next pass reads it whole before it commits
        on_after = _board_events_on(top, branch, rel, complete=complete or backlog)
        history_read = on_after is not None or backlog
        on_after = on_after or {}
        # a push origin keeps refusing (a protected branch, a guard) is tried RETRY_MAX passes, then kept as the commit
        # it is, "not pushed", as before the retry road (round 3); a backlog answer is tried for as long as it is owed
        tries = {a[0]: int((bstate["receipts"].get(a[0]) or {}).get("tries") or 0) for a in accepted}
        if lost:   # keel moved no branch here: one behind origin's follows it, unless a worktree has it out
            with contextlib.suppress(OSError, subprocess.TimeoutExpired):   # the next pass's plumb_where does as much
                subprocess.run(["git", "-C", str(top), "fetch", "-q", ".", "refs/remotes/origin/%s:refs/heads/%s" % (branch, branch)],
                               stdin=subprocess.DEVNULL, capture_output=True, timeout=k.SERVE_NET_TIMEOUT)
        elif history_read and (_is_backlog(rel, branch) or max(tries.values() or [0]) < RETRY_MAX):
            # a commit made onto origin's tip past a diverged branch (keel's plumb_where) moved no local ref: nothing to drop
            retry = True if loc.get("origin_only") else _drop_local_commit(k, top, branch, sha, {a[0] for a in accepted} | set(on_after))
    for eid, env, *_ in accepted:
        if lost and eid not in on_after:
            _write_retry([(env,)], push_res + "; saved words wait for retry")
            continue
        if retry and eid not in on_after:
            again = (bstate["receipts"].get(eid) or {}).get("requeued")   # kept: write_board_state takes the id off by it
            bstate["receipts"][eid] = {"id": eid, "kind": env.get("kind"), "key": env.get("key"), "doc": doc_key,
                                       "status": "retry", "state": "retry", "why": why_push, "tries": tries[eid] + 1,
                                       "steps": ["sent", "drained", "committed", "retry"], "at": now,
                                       **({"requeued": True} if again else {})}
            bstate["receipts"][doc_key] = bstate["receipts"][eid]
            continue   # left undrained: the next pass takes it again
        if eid in on_after:
            o_sha, o_state = on_after[eid]
            rec = {"id": eid, "kind": env.get("kind"), "key": env.get("key"), "doc": doc_key,
                   "status": o_state, "state": o_state, "sha": o_sha[:7],
                   "steps": ["sent", "drained", "committed", o_state], "at": now}
            bstate["receipts"][eid] = rec
            bstate["receipts"][doc_key] = rec
            bstate["drained"][eid] = now
            continue
        if loc.get("origin_only") and not (pushed or no_origin):
            # past a diverged branch no branch holds the commit (keel keeps it under refs/keel/pending/): a "not pushed"
            # would read as taken while the doc never gets it, so it is refused, its words kept on the card (round 2)
            _refuse(bstate, eid, env.get("kind"), env.get("key"), doc_key, now,
                    "not pushed past this host's diverged branch (%s): answer again where the doc is" % (why_push or "")[:100])
            continue
        if _is_backlog(rel, branch) and not (pushed or no_origin):
            bstate["receipts"][eid] = {"id": eid, "kind": env.get("kind"), "key": env.get("key"), "doc": doc_key,
                                       "status": "retry", "state": "retry", "why": why_push or st_word, "sha": sha[:7],
                                       "steps": ["sent", "drained", "committed", "retry"], "at": now,
                                       **({"requeued": True} if (bstate["receipts"].get(eid) or {}).get("requeued") else {})}
            bstate["receipts"][doc_key] = bstate["receipts"][eid]
            continue
        rec = {"id": eid, "kind": env.get("kind"), "key": env.get("key"), "doc": doc_key,
               "status": st_word, "state": st_word, "sha": sha[:7],
               "steps": ["sent", "drained", "committed", st_word], "at": now}
        if why_push:
            rec["why"] = why_push
        bstate["receipts"][eid] = rec
        bstate["receipts"][doc_key] = rec
        bstate["drained"][eid] = now
    return later


HAIL_VERDICT = {"delivered": ("delivered", None), "queued": ("pending", "hail queued: the session reads it when idle"),
                "held": ("pending", "hail held: the session reads it when idle")}


def _drain_hail(env, bstate, now, signed=False, verified=None):
    """Run wharf-runs' `hail` with a pointer, never an answer: `--about REPO:BRANCH:DOC#Dn` (hail's own form) for
    an ask card's key; otherwise the card's key, or since S6 the owner's note from the Hail sheet (the prototype's
    400-character hail, framed by hail as data; a room event's note labelled unverified). The local road hails from this host
    (hail picks its road to any Mac); a room event only on the host that deploys the board (`signed` here), so
    several drainers never hail one session twice: a host that reads the room through `helm/board-space` leaves
    it (the fix round's review, item 17: it hailed a session its registry held live while the deploying host
    hailed it too). False: not this host's to drain (left for the one that is)."""
    eid = str(env["id"])
    key = str(env.get("key") or "").strip()
    sid = str(env.get("session") or env.get("run") or "").strip()
    is_ver = bool(signed) if verified is None else bool(verified)

    def done(state, why=None, detail=None):
        rec = {"id": eid, "kind": "hail", "key": key, "status": state, "state": state,
               "steps": ["sent", "drained", state], "at": now}
        if why:
            rec["why"] = why
        if detail:
            rec["detail"] = detail
        bstate["receipts"][eid] = rec
        bstate["drained"][eid] = now
        return True
    if not EVENT_ID_RE.match(sid) or not sid[:1].isalnum():   # a leading '-' would reach hail's argv as an option (finish review, round 2)
        return done("refused", "no session to hail on this card")
    stub = os.environ.get("HELM_HAIL")
    if not (stub or signed):
        return False
    exe = Path(stub) if stub else helmlib.peer("hail")
    if not (exe and Path(exe).is_file()):
        return done("refused", "hail is not installed here")
    m = ACTION_KEY_RE.match(key)
    about = _hail_about(*m.groups()) if m else []
    pointer = re.sub(r"[^A-Za-z0-9._:@/#~|-]", "", key)[:200]
    raw_note = " ".join(str(env.get("text") or "").split()) if not m else ""
    note = (raw_note[:400] if is_ver else ("(board room, unverified): " + raw_note[:370])) if raw_note else ""
    text = note if note else ("the owner hailed you from the helm board" + ("" if about else (": the card %s" % pointer if pointer else "")))
    cmd = ([str(exe)] if os.access(str(exe), os.X_OK) else [sys.executable, str(exe)]) + [
        sid, "--kind", "ask", "--when", "idle", "--text", text, "--json"] + about
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=60, env=_hail_env())
    except (OSError, subprocess.TimeoutExpired) as e:
        return done("refused", "hail: %s" % str(e)[:120])
    try:
        got = json.loads(r.stdout or "{}")
    except ValueError:
        got = {}
    verdict = got.get("verdict") if isinstance(got, dict) else None
    if r.returncode == 0 and verdict in HAIL_VERDICT:
        state, why = HAIL_VERDICT[verdict]
        return done(state, why, "%s via %s" % (verdict, got.get("road") or "-"))
    why = (got.get("why") if isinstance(got, dict) else None) or \
        ((r.stderr or r.stdout or "").strip().splitlines() or ["exit %d" % r.returncode])[-1]
    return done("refused", "hail %s: %s" % (verdict or "failed", str(why)[:120]))


VSCODE_APP_BIN = "/Applications/Visual Studio Code.app/Contents/Resources/app/bin/code"


LAND_TIMEOUT = 780   # autofinish-run --by board: its reads (about 70 s at their bounds), then `pr merge` in 600 s at most,
                     # so its own timeout road runs (the signed file removed, the ledger read) before this one kills it
LAND_BY_ENV = "HELM_LAND_BY"   # act_drain_fresh's child: the epoch past which its parent kills it, so no land outlives it
LAND_MARGIN = 30


def _drain_by():
    """act_drain_fresh's child: the epoch its parent kills it at (LAND_BY_ENV, the margin taken), else None. The Engine
    room's verbs take it as their deadline, so none runs past the kill with its receipt left provisional, and a verb
    that will not fit is said, not started (1069's item 1); the drain's lock wait and its docs keep no deadline."""
    try:
        by = float(os.environ.get(LAND_BY_ENV) or 0)
    except ValueError:
        return None
    return by if by > 0 and math.isfinite(by) else None


def _land_fits():
    """Whether a land started now ends inside the drain child's own bound (act_drain_fresh's timeout, the lock wait
    included): a land that would not is left undrained for the next pass, never started to be killed mid-merge with
    its receipt lost (the landing review). No bound named: it fits."""
    try:
        by = float(os.environ.get(LAND_BY_ENV) or 0)
    except ValueError:
        by = 0.0
    return not (by > 0) or time.time() + LAND_TIMEOUT <= by


def _branch_worktree(repo, branch):
    """The worktree of `branch` in a checkout of `repo` (the board's name) on this host, or None. A held card names a
    nested repo by its path under the projects folder (`group/repo`), while repo_tops() keys by the folder's name: such a
    name matches the checkouts of that name whose path ends in it."""
    tops = helmlib.repo_tops()
    found = tops.get(repo) or [t for t in tops.get(Path(repo).name) or () if "/" in repo and str(t).rstrip("/").endswith("/" + repo)]
    for top in found:
        try:
            r = subprocess.run(["git", "-C", str(top), "worktree", "list", "--porcelain"], capture_output=True, text=True, timeout=20)
        except (OSError, subprocess.TimeoutExpired):
            continue
        path, block = None, 0
        for l in r.stdout.splitlines():
            if l.startswith("worktree "):
                path = l[len("worktree "):]
                block += 1      # the first is the primary checkout: autofinish-run refuses it
            elif l == "branch refs/heads/" + branch and path and block > 1:
                return path
    return None


def _drain_land(env, bstate, now, signed):
    """A board `land` (helm-board-ux S5, D3-A): handed to `autofinish-run --by board`, which verifies the owner's
    passkey over the PR's head (landing()), and to `pr merge --board`, which verifies it again and merges that head.
    Nothing here judges the signature: a land from the room, or one with no assertion (the token road alone), is
    refused before anything runs, and every other refusal is autofinish-run's own, quoted on the receipt."""
    eid, key = str(env.get("id") or ""), str(env.get("key") or "")
    if not signed:
        return _refuse(bstate, eid, "land", key, None, now, "a room event never lands: land from the local board, with your passkey")
    if not isinstance(env.get("assertion"), dict):
        return _refuse(bstate, eid, "land", key, None, now, "a land needs your passkey's touch: the board's token alone lands nothing")
    repo, branch = str(env.get("repo") or ""), str(env.get("branch") or "")
    if not repo or not branch.startswith("claude/"):
        return _refuse(bstate, eid, "land", key, None, now, "invalid land: no repo or claude/* branch")
    if helmlib.guarded(repo):
        return _refuse(bstate, eid, "land", key, None, now, "guarded: the board never lands a guarded repo")
    wt = _branch_worktree(repo, branch)
    if not wt:
        return _refuse(bstate, eid, "land", key, None, now, "no worktree of %s on this host: land it where it is, or on GitHub" % branch)
    afr = helmlib.peer("autofinish-run")
    if not afr:
        return _refuse(bstate, eid, "land", key, None, now, "wharf-runs' autofinish-run is not installed here")
    if not _land_fits():
        return False   # undrained: the next pass, a fresh child with its whole bound, starts it
    fd, f = tempfile.mkstemp(prefix="board-land-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump({"yes": {"id": eid, "at": env.get("at")}, "assertion": env["assertion"], "road": "board (signed)"}, fh)
        try:
            r = subprocess.run([sys.executable, str(afr), wt, "--by", "board", "--signed", f], capture_output=True,
                               text=True, timeout=LAND_TIMEOUT, env={k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_SESSION_ID"})
            said = ((r.stdout or "").strip().splitlines() or (r.stderr or "").strip().splitlines() or ["no answer"])[-1]
            rc = r.returncode
        except (OSError, subprocess.TimeoutExpired) as e:
            said, rc = "autofinish-run did not answer (%s)" % type(e).__name__, 1
    finally:
        try:
            os.unlink(f)
        except OSError:
            pass
    if rc in (2, 3):   # autofinish-run's own refusal (3) or usage refusal (2): nothing merged
        return _refuse(bstate, eid, "land", key, None, now, re.sub(r"^refused: \S+ — ", "", said)[:300])
    if rc:
        # any other exit (a crash, a timeout) may come after the merge: never read as a refusal (AGENTS.md's trap: a
        # probe's refuse exit is never 1), the receipt says it could not tell
        bstate["receipts"][eid] = {"id": eid, "kind": "land", "key": key, "status": "unclear", "state": "unclear",
                                   "why": ("could not tell whether it landed (exit %s: %s): read the PR before pressing "
                                           "again" % (rc, said))[:300], "steps": ["sent", "drained", "unclear"], "at": now}
        bstate["drained"][eid] = now
        return True
    bstate["receipts"][eid] = {"id": eid, "kind": "land", "key": key, "status": "landed", "state": "landed",
                               "detail": said[:300], "steps": ["sent", "drained", "landed"], "at": now}
    bstate["drained"][eid] = now
    return True


ROOM_HOLD_AGE = 2 * 3600   # a room hold drained later than this is refused (S5's second landing review)


def _room_time(at, data):
    """A room event's time in epoch seconds: the room's own `at` (seconds, milliseconds or an ISO stamp), else the
    envelope's `at`, the viewer's word; 0 when neither reads, which a bound then reads as old."""
    if isinstance(at, (int, float)) and not isinstance(at, bool) and at == at and abs(at) != float("inf"):
        try:
            return float(at) / 1000.0 if at > 1e11 else float(at)
        except OverflowError:   # a whole number past a double's reach
            return _at(data)
    if isinstance(at, str) and at.strip():
        try:
            return dt.datetime.fromisoformat(at.strip().replace("Z", "+00:00")).timestamp()
        except (ValueError, OverflowError):
            pass
    return _at(data)


def _drain_hold(env, bstate, now, signed):
    """A board `hold`: the PR labelled `hold`, the owner's brake. A body that carries a tool's hold note (open_pr's, build
    CI's `pr hold`) makes the label the tool's, which the next `pr ready` takes off, so the notes come out of the body as
    `pr ready --hold` takes them out, and a body that will not be cleaned is refused. The safe direction needs no
    signature: from either road, the room's viewer check done already."""
    eid, key = str(env.get("id") or ""), str(env.get("key") or "")
    slug, n = str(env.get("slug") or ""), env.get("pr")
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", slug) or isinstance(n, bool) or not isinstance(n, int) or n <= 0:
        return _refuse(bstate, eid, "hold", key, None, now, "invalid hold: no repo slug or PR number")
    if helmlib.guarded(slug.split("/")[1]) or helmlib.guarded(str(env.get("repo") or "")):   # the slug's name, and the checkout's
        return _refuse(bstate, eid, "hold", key, None, now, "guarded: the board never acts on a guarded repo")
    c = helmlib._common()
    tok = c.token()
    if not tok:
        return _refuse(bstate, eid, "hold", key, None, now, "no GitHub token on this host")
    c.api("POST", "/repos/%s/labels" % slug, c.HOLD, tok=tok)   # 201 made, 422 already there
    st, _ = c.api("POST", "/repos/%s/issues/%d/labels" % (slug, n), {"labels": [c.HOLD["name"]]}, tok=tok)
    if st != 200:
        return _refuse(bstate, eid, "hold", key, None, now, "GitHub refused the label (HTTP %s)" % st)
    st, cur = c.api("GET", "/repos/%s/pulls/%d" % (slug, n), tok=tok)
    body = (cur or {}).get("body") or "" if st == 200 and isinstance(cur, dict) else None
    if body is None:
        return _refuse(bstate, eid, "hold", key, None, now, "labelled, but its body could not be read: a tool's hold note "
                       "there would let the next `pr ready` take the label off (HTTP %s)" % st)
    if any(note in body for note in c.HOLD_NOTES):
        clean = body
        for note in c.HOLD_NOTES:
            clean = clean.replace("\n\n" + note, "").replace(note, "")
        if not c.edit_pr(slug, n, tok, body=clean):
            return _refuse(bstate, eid, "hold", key, None, now, "labelled, but the tool's hold note stays in its body, so "
                           "the next `pr ready` would take the label off: hold it on GitHub")
    bstate["receipts"][eid] = {"id": eid, "kind": "hold", "key": key, "status": "held", "state": "held",
                               "detail": "%s#%d labelled hold" % (slug, n), "steps": ["sent", "drained", "held"], "at": now}
    bstate["drained"][eid] = now
    return True


def _open_vscode(root_p, env, bstate, now, signed):
    """helm-board-ux S6: run `code -n -g <path>:<line>` on the local server's signed POST, resolving `key`
    strictly from `overview/state.json` and never from client-supplied paths or commands."""
    eid, key = str(env["id"]), str(env.get("key") or "").strip()

    def done(state, why=None):
        bstate["receipts"][eid] = {"id": eid, "kind": "open", "key": key, "status": state, "state": state,
                                   "steps": ["sent", "drained", state], "at": now, **({"why": why} if why else {})}
        bstate["drained"][eid] = now

    if not signed:
        return done("refused", "open runs on the local board only")
    blind, common, reg, conf = _fence_state()
    if blind:
        return done("refused", "the guard list did not read here")
    try:
        st = json.loads((Path(root_p) / "overview" / "state.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return done("refused", "no board state here")
    doc_key, _, item = key.partition("#")
    docs = (st.get("queue") or {}).get("docs") or []
    cards = ((st.get("columns") or [{}])[0].get("cards") or []) + [
        a for k in (st.get("skippers") or []) if isinstance(k, dict) for a in (k.get("asks") or []) if isinstance(a, dict)]
    doc = next((d for d in docs if isinstance(d, dict) and d.get("key") == (doc_key if item else key)), None)
    card = next((c for c in cards if isinstance(c, dict) and (c.get("key") == key or (not item and c.get("doc") == key))), None)
    if not doc and card and card.get("rel") and card.get("repo"):
        doc = {f: card.get(f) for f in ("repo", "branch", "rel", "worktree")}
    if not doc or not doc.get("repo") or not doc.get("rel"):
        return done("refused", "that file is not on the board")
    repo, branch, rel = str(doc["repo"]), str(doc.get("branch") or ""), str(doc["rel"])
    wt_in = str(doc.get("worktree") or "")
    home, target = Path(os.environ.get("HOME") or Path.home()), None
    rtops = helmlib.repo_tops().get(repo) or ()
    if (".." in rel.split("/") or rel.startswith("/") or ".." in wt_in.split("/") or wt_in.startswith("/")
            or any(_repo_fenced(repo, common, conf, t, reg=reg) for t in (rtops or [home / wt_in if wt_in else None]))):
        return done("refused", "guarded or invalid path")
    candidates = [(home / wt_in, wt_in)] if wt_in else []
    for top in rtops:
        if not helmlib.guarded(str(top)):
            wt_rel = helmlib.branch_worktrees(top).get(branch) if branch else None
            if wt_rel:
                candidates.append((home / wt_rel, wt_rel))
            try:
                head_br = subprocess.run(["git", "-C", str(top), "symbolic-ref", "-q", "--short", "HEAD"],
                                         capture_output=True, text=True, timeout=5).stdout.strip() if branch else ""
            except (OSError, subprocess.SubprocessError):   # a stalled or missing git: not on the branch
                head_br = None
            if not branch or head_br == branch:
                candidates.append((Path(top), None))
    for base, rel_wt in candidates:
        if base.is_dir() and not helmlib.guarded(str(base)) and not (rel_wt and _checkout_guarded(base, repo, rel_wt)):
            f = (base / rel).resolve()
            if str(f).startswith(str(base.resolve()) + os.sep) and f.is_file():
                target = f
                break
    if target is None:
        return done("refused", "that file is not checked out on this host")
    import shutil
    exe = os.environ.get("HELM_CODE") or shutil.which("code") or VSCODE_APP_BIN
    if not (exe and Path(exe).is_file() and os.access(str(exe), os.X_OK)):
        return done("refused", "VS Code CLI is not installed here")
    line = card["line"] if item and card and isinstance(card.get("line"), int) and not isinstance(card["line"], bool) and card["line"] > 0 else None
    try:
        subprocess.Popen([str(exe), "-n", "-g", "%s:%d" % (target, line) if line else str(target)],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError as e:
        return done("refused", "could not launch VS Code (%s)" % type(e).__name__)
    return done("opened")


# ---------------------------------------------------------------------------- the Engine room's executor (engine-room S5)
#
# docs/engine-room-2026-11-02.md S5: a press on the Engine room's page is an envelope {kind, host, target} drained here by
# `helm act`, through S4's verbs and `regatta limit set`, with a receipt the page shows. Two roads (D2-A of
# docs/fleet-page-2026-11-01.md): the token road (the local server's POST, `board (signed)`) runs as the drain's own
# caller; the press road (a room event) runs every verb as an unattended caller, the markers exported, and only on the
# host its envelope names. A verified kind (Pin, Unpin, Cancel, Limits, Ceiling) is refused off the token road before
# any verb; on it, it runs only in the drain the POST itself starts, for the ids that POST received (`verified`), never
# for a line read back from the action log, which any process of the login may append (the build review's round 1: a
# line alone ran `limit set` unmarked); and never where the drain itself is an unattended caller. A flag that stands for
# a person's yes refuses an unattended caller (AGENTS.md). Kick and Settle run by any road. A refusal comes back in the
# verb's own words, scrubbed of paths.
# Where each runs: Kick, Pin, Unpin and Cancel act on the fleet store, one shared ref, so the draining host runs them
# (the press road only where the envelope names it; the page names the deploying host for Kick and Pin); Settle ends the
# peer records of the host it names, so the token road reaches another host over `regatta/fleet-ssh` (else
# `wharf-runs/ssh`), the road `regatta limit` takes; Limits and Ceiling run `regatta limit set … --on HOST` (`--all` for a
# login's ceiling, `lighthouse/week-hard-max`, which a login's own line judges by), which reaches each host itself.
# Limits reads first (the design's "a missing value may be the owner's newer word"): `regatta limit get KEY --on HOST`,
# and a live value that is not the one the page showed refuses the write, quoting it; `limit set` then judges the
# newest change of every host itself and refuses to reverse another session's within 24 h. The sheet sends only the
# values the owner changed: an empty field is never an unset.

ENGINE_KINDS = {"kick": "one", "settle": "one", "pin": "verified", "unpin": "verified", "cancel": "verified",
                "limits": "verified", "ceiling": "verified"}
ENGINE_UNBUILT = ("raise", "end", "park", "unpark", "watch")   # the page draws them; no verb of S5's runs them
ENGINE_PIN_WHY = "pinned from the board"   # engine.js's PIN_WHY
_ENGINE_NUM = r"\d{1,6}(?:\.\d{1,3})?"
# Keep headroom's other fields as before; segments retains the reader's precision, including a small value the sheet
# writes in scientific notation. Its percentage range is checked below, before the live-limit writer checks it again.
_ENGINE_RULE = r"(?:(?:avail|swap|rate|battery|swapuse|disk)=" + _ENGINE_NUM + r"|segments=\d{1,6}(?:\.\d+)?(?:[eE][+-]?\d+)?)"
ENGINE_LIMITS = {   # the sheet's keys: (the limit's whole name, the value's shape); `regatta limit`'s trial read judges the rest
    "run-cap": ("wharf-runs/run-cap", re.compile(r"\d{1,3}")),
    "headroom": ("wharf-runs/headroom", re.compile(_ENGINE_RULE + "(?:," + _ENGINE_RULE + "){0,6}")),
    "load-max": ("wharf-runs/load-max", re.compile(r"\d{1,3}(?:\.\d{1,3})?")),
}
# a login's own week ceiling: the pair key account judges by (account-limit-pairs); `week-max` is its old alias, which a
# login's own week-hard-max line stands over, so a write there could read done while another value judges
ENGINE_CEILING_KEY = "lighthouse/week-hard-max"
ENGINE_QID_RE = re.compile(r"fleet:[A-Za-z0-9._@/+=-]{1,160}")
ENGINE_HOST_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")
ENGINE_LOGIN_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
ENGINE_TIMEOUT = 300   # s per verb: a repin or cancel pushes the queue ref, a fleet-wide set reaches every host
ENGINE_MIN_BOUND = 30   # s: a verb is started only with this much of a caller's deadline left for each it runs
ACT_FRESH_TIMEOUT = 900   # s: act_drain_fresh's child, killed past it (the local server's POST and the listener)
# a verified line the POST received this long ago and no POST drain took is refused, not left: past its POST's own
# drain child's whole life, the lock wait included (that child waits on act.lock unbounded, behind a drain that may hold
# it up to ACT_FRESH_TIMEOUT), so only a line whose POST drain is gone is refused (the build review's 1069 round, item 4)
ENGINE_HANDED_S = ACT_FRESH_TIMEOUT + 60
ENGINE_PRESS_MARK = "helm act (a press from the board)"
ENGINE_PRESS_ENV = {"REGATTA_UNATTENDED": ENGINE_PRESS_MARK, "CLAUDE_UNATTENDED": "1",
                    "AUTOFINISH_CALLER_UNATTENDED": ENGINE_PRESS_MARK}
ENGINE_WHY_RE = re.compile(r"could not reach|refused|written, but|reads another|no road|predates", re.I)


def _engine_norm(h):
    return re.sub(r"[^a-z0-9-]", "-", str(h or "").lower()).strip("-")


def engine_here():
    """This host's name as the rows and `regatta limit` name it (HELM_ACT_HOST stands in for the tests)."""
    h = os.environ.get("HELM_ACT_HOST") or os.environ.get("DISPATCH_HOST")
    if not h:
        try:
            h = helmlib._common().host_name()
        except Exception:   # cq: broad-except no core here: the board's own reading of the name
            h = helmlib.host()
    return _engine_norm(h)


def _engine_tool(name):
    """A verb's executable: HELM_ACT_TOOLS/<name> in the tests, else the core's tool() (dispatch, dispatch-queue,
    dispatch-rc, limit)."""
    d = os.environ.get("HELM_ACT_TOOLS")
    if d:
        p = Path(d) / name
        return p if p.is_file() else None
    return helmlib.peer(name)


def _engine_alias(host):
    import asklib
    return asklib.fleet_alias(host)


def _engine_last(text):
    lines = [x.strip() for x in str(text or "").splitlines() if x.strip()]
    return lines[-1] if lines else ""


def _engine_why(err, out=""):
    """The line that says why: the first of `regatta limit`'s refusals or unreached hosts (its later notes, a login
    line's standing, are no reason), else the last line said."""
    lines = [x.strip() for x in str(err or "").splitlines() if x.strip() and "limits.jsonl on" not in x
             and not x.strip().startswith("regatta limit: --all is")]   # notes: the fleet's reads, the hosts reached
    for line in lines:
        if ENGINE_WHY_RE.search(line):
            return line
    return _engine_last(err) or _engine_last(out)


ENGINE_NO_ANSWER = "no answer in "   # the head of a timed-out verb's err: _engine_receipt reads its outcome as unknown


def _engine_run(argv, env, cwd, deadline=None):
    """(rc or None, stdout, stderr): None when the verb did not start or outlasted its bound — ENGINE_TIMEOUT, or what
    a caller's deadline leaves past DRAIN_MIN_LEFT (the ask poll's own jobs keep their turn). A verb past its bound is
    killed with its whole process group: a timeout that kills the direct child alone leaves a grandchild (limit's or
    settle's ssh) that may still land the write after the receipt said so (the build review's round 2)."""
    bound = ENGINE_TIMEOUT if deadline is None else max(5, min(ENGINE_TIMEOUT, int(deadline - time.time() - DRAIN_MIN_LEFT)))
    try:
        p = subprocess.Popen([str(a) for a in argv], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                             errors="replace", cwd=str(cwd), env=env, stdin=subprocess.DEVNULL, start_new_session=True)
    except OSError as e:
        return None, "", "it did not start (%s)" % type(e).__name__
    try:
        out, err = p.communicate(timeout=bound)
        return p.returncode, out, err
    except subprocess.TimeoutExpired:
        with contextlib.suppress(OSError):
            os.killpg(p.pid, signal.SIGKILL)
        with contextlib.suppress(Exception):   # cq: broad-except the group is gone; its pipes close
            p.communicate(timeout=5)
        return None, "", ENGINE_NO_ANSWER + "%d s" % bound


def _engine_kicked(d):
    """The peers a kick's road took: `kicked` is {peer: the road that took it, or None}."""
    k = d.get("kicked") if isinstance(d, dict) else None
    return sorted(p for p, road in k.items() if road) if isinstance(k, dict) else []


def _engine_state(family, rc, out, err, many=False):
    """A verb's exit read as its receipt's state. S4's cancel and repin: 3 nothing done, 4 a write in the outbox
    (pending) or a home that did not answer (failed). `regatta limit`: 3 a host not reached or reading another value,
    the rest done (partial) where it had others; on its one host, partial where it wrote and the read-back differs
    (`written, but`), else failed (not reached: nothing written there). Kick: its JSON's `kicked`, the peers a road
    took ({peer: road or None}); none taken is a refusal."""
    if rc is None:
        return "failed"
    if family == "queue" and rc == 4:
        return "pending" if "outbox" in (out + err) else "failed"
    if family == "limit" and rc == 3:
        written = re.search(r"^set \S+ on [\w.-]+: .+", out, re.MULTILINE)
        return "partial" if (many and written) or "written, but" in err else "failed"
    if family == "settle" and rc == 3:
        # `N stale peer record(s) ended, K kept, M not written`: some ended is part done, none ended is a failure
        m = re.search(r"\b(\d+) stale peer record\S* ended", out)
        return "partial" if m and int(m.group(1)) > 0 else "failed"
    if family == "kick" and rc == 0:
        try:
            return "done" if _engine_kicked(json.loads(_engine_last(out))) else "refused"
        except ValueError:
            return "refused"   # `kick: off`, `nothing to kick for`, no queue home: nothing kicked
    return {0: "done", 2: "refused", 3: "refused"}.get(rc, "failed")


def _engine_receipt(eid, env, road, here, verb, rc, out, err, family, many=False):
    st = _engine_state(family, rc, out, err, many)
    rec = {"id": eid, "kind": env.get("kind"), "key": env.get("key"), "host": env.get("host"), "target": env.get("target"),
           "ran_on": here, "road": road, "verb": verb, "status": st, "state": st, "steps": ["sent", "drained", st],
           "at": time.time()}
    if family == "kick" and rc == 0:
        try:
            d = json.loads(_engine_last(out))
            took, asked = _engine_kicked(d), sorted((d.get("kicked") or {}))
            said = ("kicked " + ", ".join(took)) if took else \
                ("no road reached %s: nothing kicked" % ", ".join(asked)) if asked else \
                "no peer to kick: none but this host may take it (a pin here, or no other eligible host)"
        except (ValueError, TypeError, AttributeError, KeyError):
            said = _engine_last(out) or _engine_last(err) or "nothing kicked"
    elif st in ("done", "partial"):
        said = _engine_last(out) or _engine_last(err) or "done"
    else:
        said = _engine_why(err, out) or ("exit %s" % rc if rc is not None else "no answer")
    if st == "done":
        rec["detail"] = scrub(said)
    elif st == "partial":
        rec["detail"], rec["why"] = scrub(_engine_last(out) or "the rest set"), scrub(_engine_why(err, out))
    else:
        rec["why"] = scrub(said)
    if rc is None and str(err or "").startswith(ENGINE_NO_ANSWER):
        # started, then killed past its bound: it may have written, so the outcome is unknown, never a failure a click
        # clears and presses again (the page reads `ended` as no longer running)
        rec.update({"provisional": True, "ended": True,
                    "why": scrub("%s: the outcome is unknown (dispatch --queue or regatta limit get says)" % err)})
    if rc is not None:
        rec["rc"] = rc
    return rec


def _engine_row(out, host):
    """get's row for HOST as (value, where, the row's tail), or None: `limit` prints its columns two spaces apart
    (`%-*s  %-*s  %-*s  %s · %s`), so a value holding one space (berth's log-only `1.5 log`) stays whole."""
    for line in str(out or "").splitlines():
        bits = re.split(r" {2,}", line.strip(), maxsplit=3)
        if len(bits) == 4 and _engine_norm(bits[1]) == host:
            return bits[2], bits[3].partition(" · ")[0], bits[3]
    return None


def _engine_limit_value(out, host):
    """HOST's value only when get's row confirms its reader answered, not merely that its file was read."""
    row = _engine_row(out, host)
    if not row:
        return None
    # show() may exit zero with a file value beside `not read back`, or an old checkout's note.
    # Accept only its answered forms, before the independent last-change history.
    answered = re.fullmatch(r"(?:live|config|default)(?: \(\*:\))?(?: \(as [a-z0-9-]+\))?(?:; its reader reads \S+(?: log)?)?", row[1])
    return row[0] if row[0] != "?" and answered else None


def _engine_same(a, b):
    """Two limit values alike: numbers by value (15 and 15.0), a headroom line by its rules in any order."""
    def norm(v):
        v = str(v or "").strip()
        if "=" in v:
            try:
                return tuple(sorted((k.strip(), float(x)) for k, _, x in (r.partition("=") for r in v.split(",") if r)))
            except ValueError:
                return v
        try:
            return float(v)
        except ValueError:
            return v
    return norm(a) == norm(b)


def _engine_queue(c):
    """Kick, Pin, Unpin, Cancel: the fleet store's verbs, run here. (receipt or refusal text)."""
    kind, target, host = c["kind"], c["target"], c["host"]
    if not ENGINE_QID_RE.fullmatch(target):
        return "invalid target: a fleet entry's queue id (fleet:…)"
    if kind == "kick":
        tool, args, verb, fam = "dispatch", ["--kick", target], "dispatch --kick %s" % target, "kick"
    elif kind == "cancel":
        tool, args, verb, fam = "dispatch-queue", ["cancel", target], "dispatch-queue cancel %s" % target, "queue"
    elif kind == "unpin":
        tool, args, verb, fam = "dispatch-queue", ["repin", target, "any"], "dispatch-queue repin %s any" % target, "queue"
    else:
        tool, args, verb, fam = ("dispatch-queue", ["repin", target, host, "--why", ENGINE_PIN_WHY],
                                 "dispatch-queue repin %s %s" % (target, host), "queue")
    p = _engine_tool(tool)
    if not p:
        return "not run: no %s on %s" % (tool, c["here"])
    rc, out, err = _engine_run([p] + args, c["run_env"], c["cwd"], c["deadline"])
    return _engine_receipt(c["eid"], c["env"], c["road"], c["here"], verb, rc, out, err, fam)


def _engine_settle(c):
    """Settle: `dispatch-rc settle --stale` on the host it names, here or over that host's ssh alias."""
    host, here = c["host"], c["here"]
    verb = "dispatch-rc settle --stale (on %s)" % host
    if host == here:
        p = _engine_tool("dispatch-rc")
        if not p:
            return "not run: no dispatch-rc on %s" % here
        rc, out, err = _engine_run([p, "settle", "--stale"], c["run_env"], c["cwd"], c["deadline"])
    else:
        alias = _engine_alias(host)
        if not alias:
            return "not run: no road from %s to %s (regatta/fleet-ssh, else wharf-runs/ssh, names none)" % (here, host)
        remote = ('c="${REGATTA_CONFIG:-$HOME/.config/regatta}"; r="$(head -n 1 "$c/home" 2>/dev/null)"; '
                  '[ -n "$r" ] || { echo "no regatta home on this host" >&2; exit 2; }; '
                  'exec "$r/modules/wharf-runs/bin/dispatch-rc" settle --stale')
        ssh = shlex.split(os.environ.get("REGATTA_SSH") or "ssh") + ["-o", "BatchMode=yes", "-o", "ConnectTimeout=10",
                                                                    "--", alias, remote]
        rc, out, err = _engine_run(ssh, c["run_env"], c["cwd"], c["deadline"])
        if rc == 255:
            rc, err = None, "could not reach %s: %s" % (host, _engine_last(err) or "ssh failed")
    return _engine_receipt(c["eid"], c["env"], c["road"], here, verb, rc, out, err, "settle")


def _engine_limit(c):
    """Limits (read first, then set on the host) and Ceiling (a login's own week ceiling on every host)."""
    env, kind, host, target, here = c["env"], c["kind"], c["host"], c["target"], c["here"]
    p = _engine_tool("limit")
    if not p:
        return "not run: no regatta limit on %s" % here
    why = "the Engine room's %s, by the token road on %s" % (kind.capitalize(), here)
    value = str(env.get("value") or "").strip()
    if kind == "ceiling":
        if not ENGINE_LOGIN_RE.fullmatch(target):
            return "invalid target: a login's label"
        if not re.fullmatch(r"\d{1,3}", value) or not 0 < int(value) <= 100:
            return "invalid value: a ceiling is a whole percent, 1 to 100"
        # read first: the login's own line as this host reads it (absent, budgets.json judges); `limit set` then
        # judges the newest change of every host itself (another session's under 24 h, the other way, refused)
        rc, out, err = _engine_run([p, "get", ENGINE_CEILING_KEY, "--on", here], c["run_env"], c["cwd"], c["deadline"])
        row = _engine_row(out, here)
        if rc != 0 or not row or row[0] == "?":
            return "refused: %s's week-hard-max did not read on %s before the write (%s)" % (
                target, here, scrub((row and row[2]) or _engine_why(err) or "no answer"))
        # limit reads a login word as word_of does: any case, spaces after the colon (an overlay's `acct-a: 85` is
        # merged as written), so the old value is matched alike, never missed as "none of its own" (1069's item 6)
        own = re.search(r"(?i)(?:^|[\s,])" + re.escape(target) + r":\s*(\d{1,3})\b", row[0])
        # no "already" refusal: the write is --all, and this host holding the value says nothing of a host the last
        # write did not reach (a part done retried with the same value must reach it; the build review's round 2)
        c["was"] = ("was %s %%" % own.group(1)) if own else "was none of its own (budgets.json judged)"
        args = ["set", ENGINE_CEILING_KEY, "%s:%s" % (target, value), "--all", "--why", why]
        verb, many = "regatta limit set week-hard-max %s:%s --all" % (target, value), True
    else:
        lim = ENGINE_LIMITS.get(str(env.get("limit") or ""))
        if not lim:
            return "invalid limit: the sheet sets %s" % ", ".join(ENGINE_LIMITS)
        name, shape = lim
        if not shape.fullmatch(value):
            return "invalid value for %s: %r" % (env.get("limit"), value[:40])
        if env.get("limit") == "headroom" and any(
                k == "segments" and not 0 <= float(x) <= 100
                for k, _, x in (r.partition("=") for r in value.split(","))):
            return "invalid value for headroom: segments is a percentage, 0 to 100"
        was = str(env.get("was") or "").strip()
        if not was:
            return "refused: the sheet sent no value it read; reload the page and set it again"
        # read first: the live value must be the one the page showed (a missing or newer one may be the owner's word)
        rc, out, err = _engine_run([p, "get", name, "--on", host], c["run_env"], c["cwd"], c["deadline"])
        live, row = _engine_limit_value(out, host), _engine_row(out, host)
        if rc != 0 or live is None:
            return "refused: %s's live %s did not read before the write (%s)" % (
                host, env.get("limit"), scrub((row and row[2]) or _engine_why(err) or "no answer"))
        if env.get("limit") == "load-max":
            # berth's log-only week: a load key ending `log`, or neither load key set. The sheet's bare number would
            # switch a log-only host to enforced, which no field on the page says; load-max unset beside a load-margin
            # of its own is enforced already (berth's rule), and the write changes no mode there
            if live.split()[1:] == ["log"]:
                return "refused: %s's load-max is log-only (%s), and the sheet writes an enforced number; set it " \
                       "with regatta limit by hand, which keeps the `log` word" % (host, scrub(row[2]))
            if row[1].startswith("default"):
                mrc, mout, merr = _engine_run([p, "get", "wharf-runs/load-margin", "--on", host], c["run_env"], c["cwd"],
                                              c["deadline"])
                mrow = _engine_row(mout, host)
                if mrc != 0 or not mrow or mrow[0] == "?":
                    return "refused: %s's load-margin did not read, so whether its load rule is log-only is unknown " \
                           "(%s)" % (host, scrub((mrow and mrow[2]) or _engine_why(merr) or "no answer"))
                if mrow[1].startswith("default"):
                    return "refused: neither load key is set on %s, which berth keeps as its log-only week, and the " \
                           "sheet writes an enforced number; set it with regatta limit by hand" % host
        if not _engine_same(live, was):
            return "refused: %s's %s is %s now, not the %s the page showed: %s" % (
                host, env.get("limit"), live, was, scrub(_engine_last(out)))
        if _engine_same(live, value):
            return "not run: %s's %s is %s already" % (host, env.get("limit"), live)
        args = ["set", name, value, "--on", host, "--why", why]
        verb, many = "regatta limit set %s %s --on %s" % (env.get("limit"), value, host), False
    rc, out, err = _engine_run([p] + args, c["run_env"], c["cwd"], c["deadline"])
    rec = _engine_receipt(c["eid"], env, c["road"], here, verb, rc, out, err, "limit", many)
    skipped = _engine_roadless(err) if kind == "ceiling" and rec.get("state") in ("done", "partial") else []
    if skipped:
        # `--all` writes only the hosts it has a road to and exits 0 past the rest, naming them in its header alone:
        # a Ceiling promised on every host is part done where a host lighthouse/hosts lists was never written (the
        # landing review, 2026-12-13)
        miss = "no road from %s to %s: not written there" % (here, ", ".join(skipped))
        rec.update({"status": "partial", "state": "partial", "steps": ["sent", "drained", "partial"],
                    "why": scrub(("%s; %s" % (rec["why"], miss)) if rec.get("why") else miss)})
    if c.get("was") and rec.get("detail"):
        rec["detail"] = "%s · %s" % (c["was"], rec["detail"])
    return rec


def _engine_roadless(err):
    """The hosts `regatta limit set … --all` named in its header as having no road from here, those lighthouse/hosts
    lists alone: the header also names builder logins, which hold no login's week ceiling."""
    m = re.search(r"^regatta limit: --all is .*?; no road to (.+?) \(", str(err or ""), re.MULTILINE)
    if not m:
        return []
    known = _engine_known_hosts()
    return [h for h in (_engine_norm(x) for x in m.group(1).split(",")) if h and h in known]


def _engine_known_hosts():
    """The hosts lighthouse/hosts lists, normalized; none where the core or the key does not read."""
    try:
        return {_engine_norm(x) for x in helmlib._common().config_lines("lighthouse/hosts") or []}
    except Exception:   # cq: broad-except no core or a key that will not read: no host to name
        return set()


def _engine_unattended():
    try:
        return helmlib._common().unattended_caller()
    except Exception:   # cq: broad-except an older core: the markers read here
        return next(("%s=%s" % (n, os.environ[n]) for n in ENGINE_PRESS_ENV if os.environ.get(n)), None)


def _engine_drain(env, bstate, now, signed, root_p, verified=None, deadline=None):
    """One Engine room envelope: True when drained (a receipt written), False when it is left for another drain (the
    press road runs only on the host it names; a verified kind's token-road line waits for the POST's own drain).
    `verified`: the ids the local server's POST handed this drain itself. The receipt goes in board-state's receipts
    under the envelope's id."""
    eid = str(env.get("id") or "").strip()
    kind = str(env.get("kind") or "").strip()
    host = str(env.get("host") or "").strip().lower()   # judged as sent: a normalized `a b;c` would pass as `a-b-c`
    target = str(env.get("target") or "").strip()
    road = "token" if signed else "press"
    here = engine_here()

    def refuse(why):
        _refuse(bstate, eid, kind, str(env.get("key") or "").strip(), None, time.time(), why)
        bstate["receipts"][eid].update({"host": host or None, "target": target or None, "road": road})
        return True
    if kind in ENGINE_UNBUILT:
        return refuse("not run: the executor runs Kick, Settle, Pin, Unpin, Cancel, Limits and Ceiling; %s has no verb here yet" % kind)
    if not ENGINE_HOST_RE.fullmatch(host):
        return refuse("invalid host: a host's name as its row gives it")
    if not signed and host != here:
        return False   # the press road runs on the host it names: that host's drain takes it
    if ENGINE_KINDS[kind] == "verified":
        if not signed:
            return refuse("refused: %s is a verified kind, and a press is an unattended caller; only the token road "
                          "(the page `helm open` serves) runs it" % kind.capitalize())
        # the POST hands the ids as sent and eid is judged stripped: both sides alike, or a padded id is left and
        # later refused as never handed on (1069's item 11)
        if eid not in {str(x).strip() for x in verified or ()}:
            got = env.get("received_at")
            if isinstance(got, (int, float)) and 0 <= now - got < ENGINE_HANDED_S:
                return False   # its POST's own drain takes it (this one is the poll's or the listener's)
            return refuse("refused: %s was read from the action log, and no drain the local server's POST started took "
                          "it (that drain ended first, or no POST sent it); a verified kind runs only there (any process "
                          "of the login may append that log); set it again from the page" % kind.capitalize())
        who = _engine_unattended()
        if who:
            return refuse("refused: this drain is an unattended caller (%s), and %s needs the owner's own: the page "
                          "`helm open` serves" % (who, kind.capitalize()))
    verbs = 3 if kind == "limits" else 2 if kind == "ceiling" else 1   # Limits: get, maybe load-margin's get, set
    if deadline is not None and deadline - time.time() - DRAIN_MIN_LEFT < verbs * ENGINE_MIN_BOUND:
        if ENGINE_KINDS[kind] == "verified":
            # only this drain was handed it: the next pass would refuse it as never handed on, so say why here
            return refuse("not run: the drain the local server's POST started had too little of its time left for %s's "
                          "verbs (a long drain ran ahead of it); nothing was written; set it again" % kind.capitalize())
        return False   # too little of the caller's deadline for its verbs: left for the next pass, never started to be killed
    # the page reads this receipt as running while its verbs may still answer: each verb's bound, capped by the deadline
    run_s = verbs * ENGINE_TIMEOUT + DRAIN_MIN_LEFT
    if deadline is not None:
        run_s = min(run_s, max(0, int(deadline - time.time())))
    c = {"env": env, "eid": eid, "kind": kind, "host": host, "target": target, "road": road, "here": here,
         # a signed press is the owner's own, though no terminal shows it: its queue move is a person's (queue-root-cause S14)
         "run_env": dict(os.environ, **(ENGINE_PRESS_ENV if not signed else {"REGATTA_QUEUE_ACTOR": "person"})), "deadline": deadline,
         "cwd": root_p}   # never a checkout: kick refuses a caller in a confidential scope's checkout
    bstate["receipts"][eid] = {"id": eid, "kind": kind, "key": env.get("key"), "host": host, "target": target, "road": road,
                               "ran_on": here, "state": "failed", "status": "failed", "provisional": True, "steps": ["sent", "drained", "failed"],
                               "why": "its drain ended before the verb answered: the outcome is unknown (dispatch --queue or "
                                      "regatta limit get says)",
                               # stamped when its verbs start, never at the pass's start: a later envelope in a long pass
                               # would read "outcome unknown" while its verb still runs (1069's item 5)
                               "at": time.time(), "run_s": run_s}
    bstate["drained"][eid] = now   # saved before the verb: act_drain_fresh's kill never runs it twice, nor refuses it later
    try:
        write_board_state(bstate, root_p)
    except OSError:
        return refuse("not run: could not save the action before starting its verb; retry when the board state is writable")
    rec = (_engine_queue if kind in ("kick", "pin", "unpin", "cancel") else _engine_settle if kind == "settle" else _engine_limit)(c)
    if isinstance(rec, str):
        return refuse(rec)
    bstate["receipts"][eid] = rec
    bstate["drained"][eid] = now
    return True


DRAIN_MIN_LEFT = 60   # ask's MIN_LEFT: no doc or hail is started with less of the poll's budget left (the D6 round's review)


DRAIN_SHARE = 3   # a drain with a deadline starts no doc past a third of what was left when it began (the landing review's S3)


DRAIN_ATTEMPT_ENV = "HELM_DRAIN_ATTEMPT"   # act_drain_fresh's child: binds the returned proof to this call


def act_drain(root=None, deadline=None, verified=None, attempt=None, *, backlog_only=False):
    """Drain pending board actions from local `actions.jsonl` (the verified local POST road, `board (signed)`)
    and from the board's room (`live_events` on `overview-space.txt`, never `board (signed)`). The Engine room's
    envelopes go to _engine_drain (engine-room S5: S4's verbs and `regatta limit`); `verified` names the ids the
    local server's POST handed this drain itself, the only ones a verified kind runs for. Returns
    `{"drained": int, "receipts": dict, "lines": [str], "complete": bool, "blocked": [str],
    "pending_stops": int | None, "proof": dict}` (idea-start S26)."""
    import fcntl
    import asklib
    bounded = deadline is not None
    attempt_id = board_drain.fresh_attempt(attempt)
    if attempt_id is None:
        return dict(board_drain.child_failure("drain attempt invalid"), lines=["drain attempt invalid"])
    if bounded and time.time() >= deadline:
        proof = board_drain.assemble_proof(attempt_id, lock_ok=False, lock_reason="", bounded=True,
                                           deadline_exhausted=True, state_ok=False, state_saved=False)
        return board_drain.drain_result(0, {}, ["drain deadline reached before lock"], proof,
                                        expected_attempt=attempt_id, pending_stops=None)
    root_p = Path(root or cache_root())
    lock_f = None
    try:
        root_p.mkdir(parents=True, exist_ok=True)
        lock_f = open(root_p / "act.lock", "a")
    except OSError:
        proof = board_drain.assemble_proof(attempt_id, lock_ok=False, lock_reason="drain lock failed",
                                           bounded=bounded, state_ok=False, state_saved=False)
        return board_drain.drain_result(0, {}, ["drain lock failed: board actions not drained"], proof,
                                        expected_attempt=attempt_id, pending_stops=None)
    # a caller with a deadline (the ask poll) waits LOCK_WAIT at most for a drain already running (the local POST's,
    # the listener's) and leaves the pass to it; a caller with none (the POST, the CLI) waits, its git bounded below
    end = None if deadline is None else time.time() + max(0.0, min(LOCK_WAIT, deadline - time.time()))
    while True:
        try:
            fcntl.flock(lock_f, fcntl.LOCK_EX | (fcntl.LOCK_NB if end is not None else 0))
            break
        except BlockingIOError:
            if time.time() >= end:
                lock_f.close()
                proof = board_drain.assemble_proof(attempt_id, lock_ok=False, lock_reason="drain busy",
                                                   bounded=bounded, state_ok=False, state_saved=False)
                return board_drain.drain_result(0, {}, ["busy: another drain holds the board's actions"], proof,
                                                expected_attempt=attempt_id, pending_stops=None)
            time.sleep(min(0.5, max(0.01, end - time.time())))
        except OSError:
            lock_f.close()
            proof = board_drain.assemble_proof(attempt_id, lock_ok=False, lock_reason="drain lock failed",
                                               bounded=bounded, state_ok=False, state_saved=False)
            return board_drain.drain_result(0, {}, ["drain lock failed: board actions not drained"], proof,
                                            expected_attempt=attempt_id, pending_stops=None)
    k = _keel()
    git_timeout = getattr(k, "GIT_TIMEOUT", None) if k else None
    if k:
        k.GIT_TIMEOUT = DRAIN_GIT_TIMEOUT
    bstate, before_drained, mcp, space, other = None, set(), None, None, set()

    def save_state():
        """The pass's state on disk. A backlog-only pass applies no snooze or done another cache root drained (OTHER), so it
        never saves one as this root's own: the next full pass would skip it for good."""
        mine = dict(bstate, drained={i: v for i, v in bstate["drained"].items() if i not in other}) if backlog_only else bstate
        saved = write_board_state(mine, root_p) is not False
        bstate["receipts"] = mine["receipts"]   # as the write pruned them
        return saved
    board_drain.DEFERRED.clear()
    state_saved = True
    try:
        if bounded and time.time() >= deadline:
            proof = board_drain.assemble_proof(attempt_id, lock_ok=True, bounded=True, deadline_exhausted=True,
                                               state_ok=False, state_saved=False, state_reason="drain deadline")
            return board_drain.drain_result(0, {}, ["drain deadline reached"], proof,
                                            expected_attempt=attempt_id, pending_stops=None)
        try:
            bstate = drain_board_state(root_p, other)
        except BoardUnread as e:   # before the first write or act; the finally below has no state to save either
            proof = board_drain.assemble_proof(attempt_id, lock_ok=True, bounded=bounded,
                                               state_ok=False, state_saved=False, state_reason=str(e))
            return board_drain.drain_result(0, {}, ["board state unread: %s; nothing drained" % e], proof,
                                            expected_attempt=attempt_id, pending_stops=None)
        if drained_copy_behind(root_p, bstate, other):   # an earlier pass could not write it: mended here, or the proof says so
            try:
                # without OTHER's ids: the pass applies those itself, and one that stops before must not hold them as its own
                state_saved = write_board_state(dict(bstate, drained={i: v for i, v in bstate["drained"].items() if i not in other}), root_p) is not False
            except OSError:
                state_saved = False
        own = asklib.owner()
        own_disp = helmlib.display(own)
        allowed_viewers = {own.casefold(), own_disp.casefold()}
        # the owner's own room name may be a short one that is neither (keel's owner_viewer: two on record): the names
        # keel/owner-viewers lists count too, only when it lists any, as unset means "anyone" to keel and never here
        # (the S4 fix round's review, item 16)
        names, names_key = None, getattr(k, "OWNER_VIEWERS_KEY", None) if k else "keel/owner-viewers"
        try:
            got_names = k._config_lines(names_key) if k and names_key else None
            listed = {k.viewer_name(n).casefold() for n in got_names or [] if n.strip()}
            names = got_names
        except Exception:   # noqa: BLE001 — an older keel: the owner's two spellings alone
            listed = set()

        def names_unread():
            """Whether a list of the owner's names stands and this pass has not read it (keel did not load, or the one read
            above failed), so who may answer is unknown, never a no. A keel that knows no such list has none."""
            cfg = Path(os.environ.get("REGATTA_CONFIG") or Path.home() / ".config" / "regatta").expanduser()
            try:
                return names is None and bool(names_key) and durable.stands(cfg / names_key)
            except (OSError, ValueError, durable.Unread):
                return True

        def owner_seen(v):
            v = (v or "").strip() if isinstance(v, str) else ""
            if not v:
                return False
            if v.casefold() in allowed_viewers:
                return True
            if listed and k.viewer_name(v).casefold() in listed:
                return True
            return None if names_unread() else False

        mcp_box = [None]

        def get_client():
            if os.environ.get("PLAN_NO_DEPLOY") and not os.environ.get("MEMO_SHEEP_MCP"):
                return None
            if mcp_box[0] is None:
                mcp_box[0] = _mcp(deadline)
            return mcp_box[0]

        state_log = state_actions_file()
        cache_log = cache_actions_file(root_p)
        distinct_cache = not board_input.same_path(state_log, cache_log)
        was_requeued = {}
        if not backlog_only:
            requeue_diverged(bstate, was_requeued)
        before_drained = set(bstate["drained"])
        capped = {k_: v.get("why") for k_, v in bstate["receipts"].items() if v.get("publisher_capped")}
        try:
            snap = board_drain.snapshot(state_log, cache_log, root_p, get_client,
                                        owner_seen=owner_seen, deadline=deadline, before_drained=bstate["drained"])
        except board_inbox.Unread as e:
            proof = board_drain.assemble_proof(attempt_id, lock_ok=True, bounded=bounded, state_ok=True,
                                               state_saved=state_saved, distinct_cache=distinct_cache, inbox_state=None)
            return board_drain.drain_result(0, {}, ["board inbox unread: %s; nothing drained" % e], proof,
                                            expected_attempt=attempt_id, pending_stops=None)
        mcp, space, inbox_state = mcp_box[0], snap["space"], snap["inbox"]
        old_work = {wid: w for wid, w in inbox_state["work"].items() if w.get("cutover") is True}
        # the deliveries take the drain's share of a caller's deadline, as its docs do below
        tell_by = _drain_by() if deadline is None else time.time() + max(0.0, deadline - time.time()) / DRAIN_SHARE
        inbox_state, told = board_drain.deliver_pending(state_log, inbox_state, deadline=tell_by, now=time.time())
        if backlog_only:
            inbox_state = board_drain.settle_forwarded(state_log, inbox_state, board_drain.clones_here(), tell_by)
        deadline_exhausted = "late" in (told.get("owed") or {}).values()
        notes, notified = [], []
        for wid in told["stopped"]:
            data = old_work[wid]["data"]
            eid = data["id"]
            if _carried(bstate["receipts"].get(eid), data):   # its own page Save said it: nothing new to tell
                continue
            notes.append("%s: a stop from before the board had its inbox holds it now; answer again if it should go on" % data["key"])
            if wid in told["delivered"]:
                _refuse(bstate, eid, data["kind"], data["key"], data["doc"], time.time(),
                        "a stop from before the upgrade holds this question; answer again if it should go on")
                board_drain.receipt_fields(bstate["receipts"][eid], data, signed=data["signed"], backlog=True, owner=own_disp)
                notified.append(eid)
        if notified:   # their rows are settled in the inbox, so no later pass would say it
            state_saved = save_state()   # each write is the whole state: the last one counts
        if not snap["logs"]["sources"]:
            notes.append("%s: backlog answers wait" % "; ".join(snap["logs"]["blocked"]))
        raw_envs = []
        seen_local, again_here, newest = set(), set(), {}
        waits, ended = {}, {}   # a room answer's copies in the log by id: the one that waits, and when one drained last
        idea_binds = idea_capture.parse_verified_bindings(verified)
        idea_proof = idea_capture.load_proof_lookup(state_log)
        idea_proof_fallback = {}
        for af, bound_end in ([] if backlog_only else snap["log_bounds"]):
            lines = board_drain.read_bounded_lines(af, bound_end)
            for l in lines:
                try:
                    e = json.loads(l)
                except ValueError:
                    continue
                if not isinstance(e, dict):
                    continue
                eid = str(e.get("id") or "")
                if eid in other and str(e.get("kind") or "").strip() in LATER_KINDS:
                    # `later` is each cache's own, so a snooze another root drained is applied here once too (idea-start S3)
                    other.discard(eid)
                    bstate["drained"].pop(eid, None)
                    before_drained.discard(eid)
                    again_here.add(eid)
                elif eid in bstate["drained"] and str(e.get("kind") or "").strip() in LATER_KINDS:
                    card = str(e.get("key") or "").strip()
                    newest[card] = max(newest.get(card, 0.0), _at(e))   # this root's own newest press on the card
                eid_s = eid.strip()
                if e.get("road") == "room":   # read before the skip below: a requeued id's older copy comes first
                    if _num(e.get("kept_at")) and e["kept_at"] >= _at({"at": (waits.get(eid_s) or {}).get("kept_at")}):
                        waits[eid_s] = e
                    ended[eid_s] = max(ended.get(eid_s, 0.0), _at({"at": e.get("drained_at")}))
                if not eid_s or eid in bstate["drained"] or eid_s in bstate["drained"] or eid in seen_local or eid_s in seen_local:
                    continue
                bind = idea_binds.get(eid_s)
                if bind is not None and not idea_capture.matches_binding(e, bind):
                    continue
                if e.get("road") == "room":
                    # a room event's copy, one that waits (`waits`, below) or one its drain wrote: read here only for an answer requeue_diverged
                    # put back, a failed push's retry of it too (issue [requeue-diverged-gone]), whose room event may be gone
                    # while this copy holds it whole, and for a snooze another root drained.
                    # It goes on as the room road would, never signed; its viewer passed owner_seen before this copy was
                    # written (every room copy is appended after that check), so it is the owner's display name
                    rq = bstate["receipts"].get(eid)
                    if eid not in again_here and not (isinstance(rq, dict) and rq.get("requeued")
                                                      and (rq.get("state") or rq.get("status")) in ("sent", "retry")):
                        continue
                    seen_local.add(eid_s)
                    raw_envs.append(({k_: v for k_, v in e.items() if k_ not in LOG_MARKS}, False, own_disp))
                    continue
                if bind is None:
                    proof = idea_proof(eid_s)
                    if proof is not None and not idea_capture.matches_proof(e, proof):
                        if str(e.get("kind") or "").strip() == "idea":
                            idea_proof_fallback.setdefault(eid_s, (e, e.get("road") == "board (signed)", own_disp))
                        continue
                seen_local.add(eid_s)
                raw_envs.append((e, e.get("road") == "board (signed)", own_disp))
        # an answer from the room that was never drained: taken again from its copy, the room holding it or not
        waits = {i: e for i, e in waits.items() if e["kept_at"] > ended[i] and i not in bstate["drained"]}
        for eid_s, e in waits.items():
            if eid_s not in seen_local:
                seen_local.add(eid_s)
                raw_envs.append(({k_: v for k_, v in e.items() if k_ not in LOG_MARKS}, False, str(e.get("kept_from") or "")))
        for e, *_ in raw_envs:   # another root's press older than one this root applied to the card already: settled, never applied
            eid = str(e.get("id") or "")
            if eid in again_here and _at(e) < newest.get(str(e.get("key") or "").strip(), 0.0):
                bstate["drained"][eid] = time.time()
                before_drained.add(eid)
        raw_envs = [t for t in raw_envs if str(t[0].get("id") or "") not in bstate["drained"]]
        room_at = {}   # a room event's id: the room's own time of it (S5's second landing review: a room hold's age)
        room_read = snap["room_read"]
        seen_stranger, stranger_envs, stranger_at = set(), [], {}
        for rev in ([] if backlog_only else snap["room_evs"]):
            d = rev["data"]
            eid = str(d.get("id") or "")
            eid_s = eid.strip()
            if not eid_s or eid in bstate["drained"] or eid_s in bstate["drained"] or eid in seen_local or eid_s in seen_local:
                continue
            rev_seen = owner_seen(rev["from"])
            if rev_seen is None:
                continue
            if not rev_seen:
                if eid_s not in seen_stranger:
                    seen_stranger.add(eid_s)
                    stranger_envs.append((d, False, rev["from"]))
                    stranger_at[eid_s] = _room_time(rev.get("at"), d)
                continue
            proof = idea_proof(eid_s)
            if proof is not None and not idea_capture.matches_proof(d, proof):
                if str(d.get("kind") or "").strip() == "idea":
                    idea_proof_fallback.setdefault(eid_s, (d, False, rev["from"]))
                continue
            seen_local.add(eid_s)   # the room may hold one id twice: once per pass (round 2's review, item 2)
            room_at[eid_s] = _room_time(rev.get("at"), d)
            raw_envs.append((d, False, rev["from"]))
        for item in stranger_envs:
            seid = str(item[0].get("id") or "").strip()
            if seid and seid not in seen_local and seid not in bstate["drained"]:
                raw_envs.append(item)
        if mcp and space and not backlog_only:
            board_seen.drain(mcp, space)   # it never raises
        if idea_proof_fallback:
            seen_stripped = {s.strip() for s in seen_local}
            for eid_s, item in idea_proof_fallback.items():
                if eid_s not in seen_stripped and eid_s not in bstate["drained"]:
                    seen_local.add(eid_s)
                    raw_envs.append(item)
        envs, once = _expand_envelopes(raw_envs), set()
        if backlog_only:
            envs = [t for t in envs if board_drain.is_backlog_env(t[0], str(t[0].get("kind") or "").strip())]
        # a Save still in the room expands to the answers the log holds one by one: the log's copy, which comes first,
        # stands, whatever key another row gives its id
        envs = [t for t in envs if (row := str(t[0].get("id") or "").strip()) not in once and not once.add(row)]
        # an answer the inbox could not take in this pass is not found by it: it goes back as it was, below
        found_ids = {str(e.get("id") or "") for e, *_ in envs if snap["logs"]["sources"]
                     or not board_drain.is_backlog_env(e, str(e.get("kind") or "").strip())} | {
            w["data"]["id"] for w in inbox_state["work"].values() if w["data"].get("type") == "backlog"} | {
            i[len("ev:"):] for i, d in inbox_state["done"].items() if i.startswith("ev:") and d["outcome"] in board_drain.ENDED}
        # a requeued answer is taken again only where this pass found its envelope (issue [requeue-diverged-gone])
        if not backlog_only:   # this pass did not discover unrelated envelopes, so cannot prove them gone
            settle_requeued(bstate, found_ids, bool(snap["logs"]["ok"]) and room_read, was_requeued, time.time())
        # Restored refusals alone are old drains; a recovered settlement below is new work to save this pass.
        before_drained |= {e_ for e_ in was_requeued if e_ in bstate["drained"] and not bstate["receipts"].get(e_, {}).get("requeued")}
        env_ids = {str(e.get("id") or "").strip() for e, *_ in envs}
        for eid, receipt in list(bstate["receipts"].items()):
            if not isinstance(receipt, dict) or receipt.get("id") != eid or not receipt.get("requeued") or eid in env_ids or eid in bstate["drained"]:
                continue
            # A saved receipt's `at` dates the drain; only `env_at` dates its answer.
            env = dict(receipt, at=receipt.get("env_at"))
            rec = board_drain.ended_receipt(inbox_state, env, time.time(), signed=bool(receipt.get("hash")), owner=own_disp)
            if rec:
                bstate["receipts"][eid], bstate["drained"][eid] = rec, time.time()
        # a snooze, done or bring-back applies in its own time's order, not the roads' (local first, then the room):
        # a room snooze older than a local bring-back in one pass never hides the card again (this landing's review)
        later_at = [i for i, t in enumerate(envs) if str(t[0].get("kind") or "").strip() in LATER_KINDS]
        for i, t in zip(later_at, sorted((envs[i] for i in later_at), key=lambda t: _at(t[0]))):
            envs[i] = t
        now = time.time()
        by_doc, strangers = {}, []   # STRANGERS: backlog answers refused to a viewer who is not the owner
        _UNKEPT.clear()

        began = time.time()

        def late():   # a caller with a deadline (the ask poll) keeps DRAIN_MIN_LEFT of it for its own jobs after the drain,
            # and the drain takes a share of it at most, so a backlog of slow docs leaves the scan and the board their turn
            if deadline is None:
                return False
            now = time.time()
            return deadline - now < DRAIN_MIN_LEFT or now - began > max(0.0, deadline - began) / DRAIN_SHARE
        for env, signed, viewer in envs:
            eid = str(env.get("id") or "").strip()
            kind = str(env.get("kind") or "").strip()
            key = str(env.get("key") or "").strip()
            if not EVENT_ID_RE.match(eid):
                continue
            if eid in bstate["drained"]:
                continue
            if board_drain.is_backlog_env(env, kind):
                receipt = bstate["receipts"].get(eid) or {}
                outcome = (inbox_state["done"].get("ev:" + eid) or {}).get("outcome")
                if receipt.get("requeued") and outcome is not None and outcome not in board_drain.ENDED:
                    _refuse(bstate, eid, kind, key, key.split("#")[0], now,
                            "taken before the upgrade by another board cache; answer again")
                ended_rec = board_drain.ended_receipt(inbox_state, env, now, signed=signed, owner=own_disp) if signed or owner_seen(viewer) else None
                if ended_rec:
                    bstate["receipts"][eid], bstate["drained"][eid] = ended_rec, now
                    if not signed:   # the pass that ended before its receipt may not have counted it; a second line is read once
                        count_room_answer(env, now)
                elif not signed and owner_seen(viewer) is False and eid not in bstate["receipts"] \
                        and now - stranger_at.get(eid, now) <= RECEIPT_DAYS * 86400 \
                        and not {"ev:" + eid} & (set(inbox_state["work"]) | set(inbox_state["done"])):
                    # said once and never marked drained: the owner's own answer may still come under this id
                    bstate["receipts"][eid] = {"id": eid, "kind": kind, "key": key, "doc": key.split("#")[0], "status": "refused",
                                               "state": "refused", "why": "viewer %r is not %s" % (viewer or "(none)", own_disp),
                                               "steps": ["sent", "drained", "refused"], "at": now}
                    strangers.append(eid)
                continue
            seen_v = True if signed else owner_seen(viewer)
            if seen_v is None:
                if eid in waits and not (bstate["receipts"].get(eid) or {}).get("answer_retry"):   # it passed as it was kept, and may no longer
                    bstate["receipts"][eid] = {"id": eid, "kind": kind, "key": key, "doc": key.split("#")[0], "status": "retry",
                                               "state": "retry", "why": "the list of the owner's names did not read; saved words wait for retry",
                                               "answer_wait": True, "answer_retry": True, "steps": ["sent", "drained", "retry"], "at": now}
                continue
            if not seen_v:
                bstate["receipts"][eid] = {"id": eid, "kind": kind, "key": key, "status": "refused", "state": "refused",
                                           "why": "viewer %r is not %s" % (viewer or "(none)", own_disp),
                                           "steps": ["sent", "drained", "refused"], "at": now}
                bstate["drained"][eid] = now
                continue
            if kind in LATER_KINDS:
                if not key or "\n" in key or "\0" in key:
                    bstate["receipts"][eid] = {"id": eid, "kind": kind, "key": key, "status": "refused", "state": "refused",
                                               "why": "invalid key", "steps": ["sent", "drained", "refused"], "at": now}
                else:
                    # a press replaces its own card's row only: a sibling with the same base key and hash keeps its
                    # own (finish review, round 3). A bring-back whose card's key moved since (a sibling came or went)
                    # finds no exact row, and clears the row its base key and hash name instead
                    rows = [r for r in bstate["later"] if isinstance(r, dict)]
                    exact = any(r.get("key") == key for r in rows)
                    bstate["later"] = [r for r in rows if r.get("key") != key
                                       and (exact or kind in ("snooze", "done")
                                            or not (_base_key(r.get("key")) == _base_key(key) and hash_holds(r.get("hash"), str(env.get("hash") or ""))))]
                    if kind in ("snooze", "done"):
                        until = env.get("until") if kind == "snooze" else None
                        bstate["later"].append({"key": key, "hash": str(env.get("hash") or ""), "kind": kind,
                                                # one that is no text reads as passed (read_later), as it did whole
                                                "until": until if isinstance(until, str) or not until else "unread",
                                                "at": _at(env) or now, "id": eid})
                    bstate["receipts"][eid] = {"id": eid, "kind": kind, "key": key, "status": "drained", "state": "drained",
                                               "steps": ["sent", "drained"], "at": now}
                bstate["drained"][eid] = now
                if not signed and eid not in again_here:   # its line is in the log
                    append_local_action(dict(env, road="room", drained_at=now), root_p)
            elif kind == "hail":
                if late():   # left for the next pass, as a doc is
                    continue
                import board_publish
                with board_publish.action(env, bstate, mcp, space) if not signed else contextlib.nullcontext(None) as owner:
                    if owner is False:
                        continue
                    try:
                        if owner and board_publish.pressed_since(env, bstate):
                            took = _refuse(bstate, eid, kind, key, None, now, PRESSED_AGAIN)
                        else:
                            took = _drain_hail(env, bstate, now, signed or owner is True or board_publish.own_pin(root_p), verified=signed)
                    except Exception as e:   # noqa: BLE001 — one action never costs the pass the rest
                        took = _refuse(bstate, eid, kind, key, None, now, "the drain failed (%s)" % type(e).__name__)
                if took and signed:
                    bstate["receipts"][eid]["press"] = board_publish.press(env, True)
                elif took:
                    append_local_action(dict(env, road="room", drained_at=now), root_p)
            elif kind in ("land", "hold"):
                if late():   # a land waits on GitHub: left for the next pass, as a doc is
                    continue
                import board_publish
                with board_publish.action(env, bstate, mcp, space, at=room_at.get(eid)) if kind == "hold" and not signed else contextlib.nullcontext(None) as owner:
                    if owner is False:
                        continue
                    if kind == "hold" and eid in room_at:
                        # Shared boards use their durable publisher claim; an unshared room keeps its local pin gate.
                        # Old holds are refused rather than replayed after the owner released them elsewhere.
                        if owner is not True and not board_publish.own_pin(root_p):
                            continue
                        if now - room_at[eid] > ROOM_HOLD_AGE:
                            _refuse(bstate, eid, kind, key, None, now, "this hold is older than %d hours: press hold again"
                                    % (ROOM_HOLD_AGE // 3600))
                            append_local_action(dict(env, road="room", drained_at=now), root_p)
                            continue
                    if owner and board_publish.pressed_since(env, bstate):
                        _refuse(bstate, eid, kind, key, None, now, PRESSED_AGAIN)
                        append_local_action(dict(env, road="room", drained_at=now), root_p)
                        continue
                    try:
                        (_drain_land if kind == "land" else _drain_hold)(env, bstate, now, signed)
                    except Exception as e:   # noqa: BLE001  # cq: broad-except one action never costs the pass the rest
                        _refuse(bstate, eid, kind, key, None, now, "the drain failed (%s)" % type(e).__name__)
                if signed and kind == "hold" and eid in bstate["receipts"]:
                    bstate["receipts"][eid]["press"] = board_publish.press(env, True)
                if not signed:
                    append_local_action(dict(env, road="room", drained_at=now), root_p)
            elif kind == "open":
                try:
                    _open_vscode(root_p, env, bstate, now, signed)
                except Exception as e:   # noqa: BLE001 — one action never costs the pass the rest
                    _refuse(bstate, eid, kind, key, None, now, "the drain failed (%s)" % type(e).__name__)
            elif kind == "idea":
                if late():
                    continue
                if idea_capture.waits(env, bstate, now, signed, root_p, verified, state_actions_file()):
                    continue   # the POST's own drain may be running: nothing is claimed for an idea not due yet
                import board_publish
                hold = functools.partial(idea_capture.keep_unclaimed, env, bstate, now, verified, state_actions_file()) if signed else None
                claim = {}
                with board_publish.action(env, bstate, mcp, space, signed=signed, held=hold, claim=claim) as owner:
                    if owner is False:
                        continue
                    try:
                        took = idea_capture.drain_idea(
                            env, bstate, now, signed, root_p, verified=verified,
                            actions_file=state_actions_file(), unattended=idea_capture.unattended_marker(),
                            deadline=deadline if deadline is not None else _drain_by(),
                            room_time=room_at.get(eid),
                            publisher_claim=claim.get("id"),
                        )
                    except Exception as e:   # noqa: BLE001  # cq: broad-except one action never costs the pass the rest
                        took = _refuse(bstate, eid, kind, key, None, now, "the drain failed (%s)" % type(e).__name__)
                if took:
                    try:
                        state_saved = save_state()
                    except OSError as exc:
                        state_saved = False
                        print("helm act: idea board state not saved (%s)" % type(exc).__name__, file=sys.stderr)
                if took and not signed and eid in bstate["drained"]:
                    append_local_action(dict(env, road="room", drained_at=now), root_p)
            elif kind in ENGINE_KINDS or kind in ENGINE_UNBUILT:   # the Engine room's envelopes (engine-room S5)
                if late():   # left for the next pass, as a hail is
                    continue
                try:
                    took = _engine_drain(env, bstate, now, signed, root_p, verified=verified,
                                         deadline=deadline if deadline is not None else _drain_by())
                except Exception as e:   # cq: broad-except one action never costs the pass
                    took = _refuse(bstate, eid, kind, key, None, now, "the drain failed (%s)" % type(e).__name__)
                if took:
                    # each verb's mark saved as it ends: a drain killed later (act_drain_fresh's bound) never runs it again
                    try:
                        state_saved = save_state()
                    except OSError:
                        state_saved = False
                if took and not signed:
                    append_local_action(dict(env, road="room", drained_at=now), root_p)
            elif kind in ("answer", "take", "feedback"):
                m = (FEEDBACK_KEY_RE if kind == "feedback" else ACTION_KEY_RE).fullmatch(key)
                if not m or ".." in m.group(3).split("/") or m.group(3).startswith("/"):
                    bstate["receipts"][eid] = {"id": eid, "kind": kind, "key": key, "status": "refused", "state": "refused",
                                               "why": "invalid key: must be repo@claude/branch:rel" + ("" if kind == "feedback" else "#Dn"),
                                               "steps": ["sent", "drained", "refused"], "at": now}
                    bstate["drained"][eid] = now
                    continue
                repo, branch, rel = m.groups()[:3]
                item_id = "feedback" if kind == "feedback" else m.group(4)
                doc_key = "%s@%s:%s" % (repo, branch, rel)
                # kept whole before anything reads where it goes, as the room may let it go first; only where the repo is
                # cloned, since a host without it leaves the answer to one that has it, and keeps none of its words
                if not signed and eid not in waits and helmlib.repo_tops().get(repo) and not append_local_action(
                        dict(env, road="room", kept_at=now, kept_from=viewer), root_p):
                    _UNKEPT.add(eid)
                by_doc.setdefault(doc_key, []).append((env, signed, viewer or own_disp, repo, branch, rel, item_id))
            else:
                bstate["receipts"][eid] = {"id": eid, "kind": kind, "key": key, "status": "refused", "state": "refused",
                                           "why": "unsupported action %r" % kind,
                                           "steps": ["sent", "drained", "refused"], "at": now}
                bstate["drained"][eid] = now
        bl_by_doc, bl_work_by_eid = board_drain.backlog_envelopes(
            inbox_state, snap["logs"]["ok"], snap["room"]["ok"], own_disp)
        owned = {w["data"]["id"] for w in inbox_state["work"].values() if w["data"].get("type") == "backlog"}
        cleared = False
        for eid in owned:   # a stranger's refusal under the id of an answer the owner gave since, waiting or not
            if eid not in bstate["drained"] and str((bstate["receipts"].get(eid) or {}).get("why") or "").startswith("viewer "):
                del bstate["receipts"][eid]
                cleared = True
        for b_doc, b_items in bl_by_doc.items():
            by_doc.setdefault(b_doc, []).extend(b_items)

        def checked(row):   # when a doc's answers were last refused; 0 where one was not, so no old wait holds up a new answer
            rcs = [bstate["receipts"].get(str(t[0]["id"])) for t in row[1]]
            return min(_at(r) if isinstance(r, dict) and r.get("answer_retry") else 0.0 for r in rcs)
        doc_skipped = False
        ordered_docs = sorted(by_doc.items(), key=checked)
        for idx, (doc_key, doc_items) in enumerate(ordered_docs):   # refused docs last, the longest unasked of them first
            if late():   # the poll's budget: the rest of the docs wait, undrained, for the next pass
                if any(str(r[0]["id"]) in bl_work_by_eid for _, rem_items in ordered_docs[idx:] for r in rem_items):
                    doc_skipped = True
                    deadline_exhausted = True
                break
            doc_bl_work = {str(r[0]["id"]): bl_work_by_eid[str(r[0]["id"])]
                           for r in doc_items if str(r[0]["id"]) in bl_work_by_eid}
            doc_bstate = (dict(bstate, drained={k_: v for k_, v in bstate["drained"].items() if k_ not in doc_bl_work},
                               receipts=dict(bstate["receipts"])) if doc_bl_work else bstate)
            global _DRAIN_DEADLINE, _DRAIN_WORK, _DRAIN_CUTOVER, _DRAIN_CONFLICTED
            prev_deadline, _DRAIN_DEADLINE = _DRAIN_DEADLINE, deadline
            prev_work, _DRAIN_WORK = _DRAIN_WORK, doc_bl_work or None
            prev_cut, _DRAIN_CUTOVER = _DRAIN_CUTOVER, frozenset(inbox_state.get("cutover") or ())
            prev_conf, _DRAIN_CONFLICTED = _DRAIN_CONFLICTED, frozenset(
                i[len("ev:"):] for i, d in inbox_state["done"].items() if d["outcome"] == "conflicted")
            try:
                _drain_doc_saves(doc_key, doc_items, doc_bstate, now)
            except (Exception, SystemExit) as e:   # noqa: BLE001 — a doc that will not read (a D-id twice) is refused, the rest drain
                if isinstance(e, SystemExit) and not isinstance(e.code, str):
                    raise   # a signal's exit (ask poll's _poll_term), never the doc's failure (round 3)
                for env in (r[0] for r in doc_items):
                    eid = str(env["id"])
                    if eid not in doc_bstate["drained"]:
                        _refuse(doc_bstate, eid, env.get("kind"), env.get("key"), doc_key, now,
                                "the drain failed (%s): answer where the doc is" % type(e).__name__)
            finally:
                _DRAIN_DEADLINE = prev_deadline
                _DRAIN_WORK, _DRAIN_CUTOVER, _DRAIN_CONFLICTED = prev_work, prev_cut, prev_conf
            if doc_bl_work:
                new_inbox, _ = board_drain.settle_backlog(state_log, doc_bl_work, doc_bstate, now)
                if new_inbox is not None:
                    inbox_state = new_inbox
                bstate["receipts"].update(doc_bstate["receipts"])
                for beid in doc_bl_work:
                    bstate["drained"].pop(beid, None)
                bstate["drained"].update(doc_bstate["drained"])
            for env, signed, _, _, d_branch, d_rel, _ in doc_items:
                rc = bstate["receipts"].get(str(env.get("id")))
                board_drain.receipt_fields(rc, env, signed=signed, backlog=_is_backlog(d_rel, d_branch), owner=own_disp)
                if not signed and str(env.get("id")) in bstate["drained"]:
                    if str(env.get("id")) in doc_bl_work:
                        count_room_answer(env, now)
                    else:
                        append_local_action(dict(env, road="room", drained_at=now), root_p)
        board_drain.waiting_receipts(inbox_state, bstate, told, snap, now, own_disp=own_disp, doc_skipped=doc_skipped,
                                     clones={name for name, tops in helmlib.repo_tops().items() if tops}, keel=bool(k))
        new_ids = [eid for eid in bstate["drained"] if eid not in before_drained]
        # a receipt this pass wrote for an id it left undrained (a retry) is saved, published and said too (round 3)
        retried = [k_ for k_, v in bstate["receipts"].items() if isinstance(v, dict) and v.get("id") == k_
                   and ((v.get("state") == "retry" and v.get("at") == now) or v.get("publisher_pending") is True
                        or (v.get("publisher_capped") and v.get("why") != capped.get(k_)))]
        if new_ids or retried or notified or strangers or cleared:
            state_saved = save_state()   # each write is the whole state: the last one counts
            before_drained = set(bstate["drained"])   # written: the finally below has nothing left to save
            told_page = [k_ for k_ in retried if k_ in bstate["receipts"] and not bstate["receipts"][k_].get("local_only")]   # the write prunes old ones
            if mcp and space and (new_ids or told_page or notified or strangers or cleared):
                try:
                    mcp.call("live_push", {"uuid": space, "edits": [
                        {"anchor": RECEIPT_ID, "op": "replace", "html": board_receipt_html(public_receipts(dict(page_rungs(), **bstate["receipts"]), outgoing=True, space=space))}]})
                except Exception as e:   # noqa: BLE001
                    print("helm act: live_push failed (%s)" % str(e)[:120], file=sys.stderr)
        lines = ["%s %s (%s): %s" % (eid, bstate["receipts"][eid].get("kind"), bstate["receipts"][eid].get("key"),
                                     bstate["receipts"][eid].get("status"))
                 for eid in new_ids + retried + strangers if eid in bstate["receipts"]]
        if bounded and time.time() >= deadline:
            deadline_exhausted = True
        try:
            final_inbox = board_inbox.load(state_log)
        except board_inbox.Unread:
            final_inbox = None
        proof = board_drain.assemble_proof(
            attempt_id, lock_ok=True, bounded=bounded, deadline_exhausted=deadline_exhausted,
            state_ok=True, state_saved=state_saved, distinct_cache=distinct_cache,
            snap=snap, inbox_state=final_inbox, owed=told.get("owed"),
        )
        pending_stops = len(final_inbox["work"]) if isinstance(final_inbox, dict) else None
        return board_drain.drain_result(len(new_ids), bstate["receipts"], lines + notes, proof,
                                        expected_attempt=attempt_id, pending_stops=pending_stops)
    finally:
        # an id marked drained (a hail sent) is written even when the pass ends in an error, so nothing is done twice
        if bstate is not None and set(bstate["drained"]) - before_drained:
            try:
                save_state()
            except OSError:
                pass
        if k:
            k.GIT_TIMEOUT = git_timeout
        try:
            lock_f.close()
        except OSError:
            pass


def act_drain_fresh(root_p, timeout=ACT_FRESH_TIMEOUT, verified=(), attempt=None, *, backlog_only=False):
    """`act_drain` in a child process, for the two long-lived drainers (the `helm open` server's POST, `act_listen`).
    keel's gate caches the confidential policy and `regatta/guarded` for its process's life, so a drain run inside a
    server up for hours would judge a repo made confidential since on the old policy and push its receipts to the
    board's space (S4's finish review, round 1, pick B). A child loads the gate afresh each pass. A child that dies,
    times out, outputs malformed data or fails proof verification returns `complete: False` (idea-start S26).
    `verified`: the ids a POST received, the only ones a verified Engine room kind runs for (engine-room S5)."""
    req_id = board_drain.fresh_attempt(attempt)
    if req_id is None:
        return board_drain.child_failure("drain attempt invalid")
    try:
        env = dict(os.environ, **{LAND_BY_ENV: "%.0f" % (time.time() + timeout - LAND_MARGIN),
                                  DRAIN_ATTEMPT_ENV: req_id, "HELM_DRAIN_BACKLOG_ONLY": "1" if backlog_only else ""})
        r = subprocess.run([sys.executable, str(Path(__file__).resolve()), "drain", str(root_p)] + [str(x) for x in verified or ()],
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout, env=env)
    except subprocess.TimeoutExpired:
        return board_drain.child_failure("drain child timed out")
    except OSError:
        return board_drain.child_failure("drain child failed")
    except ValueError:   # a byte that is no UTF-8: text=True decodes inside run
        return board_drain.child_failure("drain child output malformed")
    return board_drain.validate_child_result(r, expected_attempt=req_id)


POLICY_HOLD_WAIT = 300   # the ask poll's own pace


def push_page_rungs(root_p, space, mcp=None):
    """The board's receipts, page rungs included, pushed to the room's receipt anchor now (the listener's page watch).
    True when the push went, None while the masking policies hold it, else False."""
    import board_publish
    try:
        mcp = mcp or _mcp()
        if not (mcp and space):
            return False
        mcp.call("live_push", {"uuid": space, "edits": [
            {"anchor": RECEIPT_ID, "op": "replace", "html": board_receipt_html(public_receipts(read_receipts(root_p), outgoing=True, space=space))}]})
        return True
    except board_publish.PolicyHold as e:
        print("helm act: page rungs held (%s)" % str(e)[:120], file=sys.stderr)
        return None
    except Exception as e:   # noqa: BLE001  # cq: broad-except a push that fails waits for the next change or the render
        print("helm act: page rungs not pushed (%s)" % str(e)[:120], file=sys.stderr)
        return False


def _page_watch(root_p, end, stop):
    """The listener's second thread: keel's page-saves note checked each second, and on a change the receipts pushed, so
    a Save on a Course page shows on the shared board within seconds (the owner, 2026-12-13); the room's long-poll in
    the main thread could not see the file for up to its 25 s hold. Its own client: Mcp is not shared across threads."""
    import threading
    seen, mcp, peers_v = None, None, [0]

    def peers():
        # the peers' notes in a thread of their own: an ssh to a sleeping peer waits up to its timeout, and the local
        # note must never wait on it (the landing review, item 8)
        while time.time() < end and not stop.is_set():
            try:
                peers_v[0] += 1 if poll_peer_page_saves() else 0   # a peer's new lines push as a local note does
            except Exception as e:   # noqa: BLE001  # cq: broad-except a peer that will not read waits for the next round
                print("helm act: peers' page saves unread (%s)" % type(e).__name__, file=sys.stderr)
            stop.wait(PEER_PAGE_SAVES_EVERY)
    threading.Thread(target=peers, daemon=True).start()
    while time.time() < end and not stop.is_set():
        try:
            st = page_saves_file().stat()
            sig = (st.st_size, st.st_mtime_ns, peers_v[0])
        except OSError:
            sig = (None, None, peers_v[0])
        if sig != seen:
            space = board_space(root_p)
            if seen is not None and space:   # the first read is the baseline: the render already published those
                try:
                    # a client that will not start (a 401, the network) is retried, never the thread's end (item 16)
                    mcp = mcp or _mcp()
                except Exception as e:   # noqa: BLE001  # cq: broad-except keel's Stop or the network: the next change retries
                    print("helm act: no client for the page rungs (%s)" % type(e).__name__, file=sys.stderr)
                    mcp = None
                pushed = push_page_rungs(root_p, space, mcp) if mcp else False
                if pushed is None:   # a policy someone must align: asked again as the poll is, on the same client
                    stop.wait(POLICY_HOLD_WAIT)
                    continue
                if not pushed:
                    mcp = None
                    stop.wait(5)
                    continue
            seen = sig
        stop.wait(1)


def ensure_listener(root=None):
    """`helm act --listen` running on the host that deploys the board, so a Save on the board drains within seconds and
    a page Save shows there at once; the ask poll calls this each pass (the listener re-execs itself each LISTEN_LIFE,
    so a crash costs one poll interval at most). Without the board's space or a key it starts nothing."""
    if os.environ.get("HELM_NO_LISTEN"):
        return
    # a standing writer (each drain commits and pushes answers), so as open_page: an unattended caller starts none, and
    # the config key `helm/listen` set to `off` turns it off (the landing review, item 2; _start_act_listen reads it)
    if _unattended():
        return
    _start_act_listen(Path(root or cache_root()), str(Path(__file__).resolve()))


LISTEN_LIFE = 3600   # the standing listener's life before it re-execs itself on the code on disk now


def act_listen(root=None, idle=2 * 3600, once=False):
    """Long-poll `live_events` on the board's space (up to 25 s per call, as `keel sheep wait` does) and drain; beside
    it, a thread pushes the page rungs whenever keel's watch notes a Save on a Course page (_page_watch)."""
    import fcntl
    import threading
    root_p = Path(root or cache_root())
    root_p.mkdir(parents=True, exist_ok=True)
    lock_f = open(root_p / "act-listen.lock", "w")
    try:
        fcntl.flock(lock_f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return 0
    end = time.time() + float(idle)
    stop = threading.Event()
    if not once and board_space(root_p):
        threading.Thread(target=_page_watch, args=(root_p, end, stop), daemon=True).start()
    try:
        return _act_listen_loop(root_p, end, once)
    finally:
        stop.set()


def _act_listen_loop(root_p, end, once):
    after, fails, mcp, first = 0, 0, None, True
    while time.time() < end:
        space = board_space(root_p)
        if not space:
            break
        try:
            mcp = mcp or _mcp()
            if not mcp:
                break
            hold = max(0, min(25, int(end - time.time())))
            t0 = time.time()
            res = mcp.call("live_events", {"uuid": space, "after": after, "wait_seconds": hold if not once else 0})
            evs = (res.get("events") if isinstance(res, dict) else None) or []
            top = max([after] + [e.get("seq", 0) for e in evs if isinstance(e, dict) and isinstance(e.get("seq"), int)])
            # the first pass drains what waits; later only a new press does: an empty room's long-polls start no drain child
            # (the landing review's S3)
            if first or any(isinstance(e, dict) and e.get("name") == ACTION_EVENT for e in evs):
                act_drain_fresh(root_p)
            first = False
            after = top
            fails = 0
            if once:
                break
            if hold and time.time() - t0 < 1 and not evs:
                time.sleep(1)
        except Exception:   # noqa: BLE001
            fails += 1
            mcp = None
            if once or fails >= 5:
                return 1
            time.sleep(min(30, 5 * fails))
    else:
        _LIVED[0] = True   # the whole life ran: only then does `listen` exec its next one
    return 0


# set once a listener has lived to its end: a lost lock, no space or no client ends the process instead, so a second
# listener or a key that stopped reading never spins in an exec loop (the landing review, item 4)
_LIVED = [False]


def act_stats(root=None, as_json=False):
    """Compute G2 (keystrokes per decision), G3 (wait asked to answered), G4 (active seconds took_ms per
    decision) and G6 (corrections per 100 actions) over recorded board actions."""
    root_p = Path(root or cache_root())
    by_id = {}
    for af in (state_actions_file(), cache_actions_file(root_p), counted_actions_file()):
        if not af.is_file():
            continue
        try:
            for l in af.read_text(encoding="utf-8", errors="replace").splitlines():
                try:
                    e = json.loads(l)
                except ValueError:
                    continue
                if isinstance(e, dict) and e.get("id"):
                    by_id.setdefault(str(e["id"]), e)
        except OSError:
            pass
    asked_map = {}
    try:
        asks_p = Path(os.environ.get("ASK_CACHE_DIR") or (Path(os.environ.get("HOME") or Path.home()) / "Library/Caches/ask")) / "asks.json"
        for a in json.loads(asks_p.read_text(encoding="utf-8")).get("asks") or ():
            if isinstance(a, dict) and a.get("repo") and a.get("branch") and a.get("rel") and a.get("item"):
                t_ask = a.get("asked") or a.get("t")
                if isinstance(t_ask, (int, float)):
                    asked_map[ask_key(a["repo"], a["branch"], a["rel"], a["item"])] = float(t_ask)
    except (OSError, ValueError):
        pass
    evs = list(by_id.values())
    decs = [e for e in evs if e.get("kind") in ("answer", "take")]
    keys_all = sorted(float(e["keys"]) for e in decs if isinstance(e.get("keys"), (int, float)))
    keys_rec = sorted(float(e["keys"]) for e in decs if e.get("kind") == "take" and isinstance(e.get("keys"), (int, float)))
    took_s = sorted(float(e["took_ms"]) / 1000.0 for e in decs if isinstance(e.get("took_ms"), (int, float)))
    waits_d = []
    for e in decs:
        at = e.get("at") if isinstance(e.get("at"), (int, float)) else None
        asked = e.get("asked") if isinstance(e.get("asked"), (int, float)) else asked_map.get(str(e.get("key") or ""))
        if at and asked and at >= asked:
            waits_d.append((float(at) - float(asked)) / 86400.0)
    waits_d.sort()
    # G6 per item: the page's own count (cumulative on one draft, so its largest) or the times a resent answer's text
    # changed, whichever is more; never both added, and a resend of the same text (a refusal's new id) is no correction
    # (round 2's review, item 15)
    per_key, corr = {}, 0
    # in each answer's own time, the file's order breaking a tie: two logs (the state's and the cache's) and a late drain
    # append out of order, and A, B, A read in append order as A, A, B counts one change, not two (D6's item 6)
    for e in (x for _, x in sorted(enumerate(evs), key=lambda p: (_at(p[1]), p[0]))):
        c = e.get("corrections")
        c = int(c) if isinstance(c, (int, float)) and c > 0 else 0
        if e.get("kind") in ("answer", "take") and e.get("key"):
            text = str(e.get("text") or "").strip() or ("= recommended" if e.get("kind") == "take" else "")
            row = per_key.setdefault(str(e["key"]), {"page": 0, "changes": 0, "text": None})
            row["page"] = max(row["page"], c)
            if row["text"] is not None and text != row["text"]:
                row["changes"] += 1
            row["text"] = text
        else:
            corr += c
    corr += sum(max(r["page"], r["changes"]) for r in per_key.values())

    def pct(xs, q):
        if not xs:
            return None
        i = min(len(xs) - 1, max(0, int(round((len(xs) - 1) * q))))
        return round(xs[i], 2)

    g2_med = pct(keys_all, 0.5)
    g2_rec = pct(keys_rec, 0.5)
    g3_med = pct(waits_d, 0.5)
    g4_p50 = pct(took_s, 0.5)
    g4_p90 = pct(took_s, 0.9)
    g6_rate = round(corr * 100.0 / len(evs), 2) if evs else 0.0
    out = {"actions": len(evs), "decisions": len(decs),
           "G2": {"median_keys": g2_med, "recommended_keys": g2_rec},
           "G3": {"median_days": g3_med, "over_2d": sum(1 for w in waits_d if w > 2.0), "total": len(waits_d)},
           "G4": {"p50_s": g4_p50, "p90_s": g4_p90},
           "G6": {"corrections": corr, "per_100": g6_rate}}
    if as_json:
        return json.dumps(out, ensure_ascii=False, sort_keys=True)
    return "\n".join([
        "G2 keystrokes per decision: %s (recommended: %s, n=%d)" % (g2_med if g2_med is not None else "—", g2_rec if g2_rec is not None else "—", len(keys_all)),
        "G3 wait asked to answered: %s d median (%d of %d over 2 d)" % (g3_med if g3_med is not None else "—", out["G3"]["over_2d"], len(waits_d)),
        "G4 active seconds per decision: p50 %s s, p90 %s s (n=%d)" % (g4_p50 if g4_p50 is not None else "—", g4_p90 if g4_p90 is not None else "—", len(took_s)),
        "G6 corrections per 100 actions: %s (%d in %d)" % (g6_rate, corr, len(evs)),
    ])


def act_main(a):
    if getattr(a, "stats", False):
        print(act_stats(as_json=getattr(a, "json", False)))
        return 0
    if getattr(a, "listen", False):
        return act_listen(idle=getattr(a, "idle", 2 * 3600) or 2 * 3600, once=getattr(a, "once", False))
    res = act_drain()
    if getattr(a, "json", False):
        print(json.dumps(res, ensure_ascii=False, sort_keys=True))
    else:
        for l in res["lines"]:
            print(l)
    return 0


if __name__ == "__main__" and len(sys.argv) >= 3 and sys.argv[1] in ("serve", "listen", "drain", "usage"):
    if sys.argv[1] == "serve" and len(sys.argv) == 4:
        serve(sys.argv[2], sys.argv[3])
    elif sys.argv[1] == "listen":
        # the standing listener (ensure_listener, or a local `helm board --open`): a life of LISTEN_LIFE, then the code on
        # disk now, in place (an exec keeps the pid _start_act_listen recorded); a room that failed five times in a row,
        # a host with no board space, no client or another listener's lock ends it, and the next ask poll starts it again
        rc = act_listen(sys.argv[2], idle=LISTEN_LIFE)
        if rc == 0 and _LIVED[0] and board_space(Path(sys.argv[2])) and not os.environ.get("HELM_LISTEN_ONCE") \
                and not _listen_off():
            os.execv(sys.executable, [sys.executable, str(Path(__file__).resolve())] + sys.argv[1:])
        sys.exit(rc)
    elif sys.argv[1] == "usage":   # engine_usage_bounded's child: (doc, state, at) as JSON on stdout
        print(json.dumps(list(engine_usage(float(sys.argv[2]) if len(sys.argv) > 2 else None)), ensure_ascii=False))
    elif sys.argv[1] == "drain":   # act_drain_fresh's child: one pass, its result as JSON on stdout
        backlog_only = os.environ.get("HELM_DRAIN_BACKLOG_ONLY") == "1"
        res = act_drain(root=sys.argv[2], verified=set(sys.argv[3:]), attempt=os.environ.get(DRAIN_ATTEMPT_ENV) or None,
                        deadline=_drain_by() if backlog_only else None, backlog_only=backlog_only)
        if not os.environ.get(DRAIN_ATTEMPT_ENV):   # a server from before S26, still up: to it any `blocked` means nothing ran
            torn = board_drain.torn_state_reason(res)
            res = dict({f: v for f, v in res.items() if f != "blocked"}, **({"blocked": torn} if torn else {}))
        print(json.dumps(res, ensure_ascii=False, sort_keys=True))
