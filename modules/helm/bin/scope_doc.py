"""scope_doc — a confidential scope's own document: `helm board --scope NAME` (docs/scope-console-2026-11-14.md S1).

The shared board (helm_render.overview) strips every guarded card to a placeholder where its space has another reader
(helm/board-guarded), and every copy it keeps on this host whatever the key says (helm_render.local_view). A
scope's document keeps that scope's cards whole, so a tab inside the scope (S4, S5) and the scope's Team page (S7)
can show them; it is written inside the scope and never deployed by the shared pass, which never opens it.

- Refusals (exit 3, naming no path): a registry that does not read; a scope the registry lacks, or one not flagged
  confidential; a caller's folder outside the scope's own paths, or one another confidential scope also takes; no
  clone of the scope's anchor (its first `repos` entry) on this host, a plain folder git places inside another repo
  included; an anchor another confidential scope also takes (its sessions could read the document).
- Membership: a card is the scope's when its repo is, judged against that scope alone (an umbrella `*` listed
  first hides nothing), and no other confidential scope takes it by the wider reach; a card two take goes in
  neither document, counted in each (`split`). A session's or a run's card is judged by its folder (`_cwd`), a
  ship's by its private copy (`_ship`: the shared pass sees public()'s, whose repo reads `guarded`); a card that
  names no repo is in no document.
- Home: `console/` in the anchor's git common dir (inside the checkout, so the fences that wall it wall this; no
  commit carries it): state.json, figures.json (the daily report's pictures, by the key state.json names), engine.json,
  backlog.json and `key`, 32 hex, all mode 0600; `day/`; and report.html
  where `helm report --scope` was asked for (scope_page).
- Kept whole: what the board draws for an open repo's card, from the shared pass's own card list (one
  overview_state, its ties numbered as the shared page numbers them), plus `shared_key` on each guarded card: the
  placeholder's key, or its hash where the card has no key, made with this host's guard_salt by the shared strip's
  own rule (helm_render.guarded_digests) from the very card the shared pass strips. Not whole: a step of this scope's on
  another scope's ship, whose id and topic are a token in the card, its key and the queue (scope_days.without_foreign).
- Typed, never inline: a card's host (`host`: a stall's, a road's yard, a waiting session's and a prompt's, taken
  out of `by`; a lookout's out of its evidence line), its cost in list dollars (`cost`) and effective (`cost_eff`),
  and the header's host, login label, week figure and 5-hour figure, so S7's allowlist leaves each behind by name.
- Runs, queue and login windows: lighthouse's separately authorized `hosts --scope` reader (S2), never
  the public engine's redacted sample or this process's own login's week. Missing readers stay unread.
- Reports, weekly passes and backlog: scope_reports' bounded private readers (S3), never the shared cache. `days` is the
  whole daily report (scope_days, S9): `day/` beside the documents holds its kept summaries, their job's log and caches,
  0700, and scope_brief writes the summaries on a login the scope may use.
- Not yet: its pull requests and held cards (the shared readers skip every guarded repo before the take).
  Stdlib only."""
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

# The scope job's whole child ends at this epoch (scope_job.refresh sets it below its own kill): every bounded
# reader inside it gets only the time left, so slow readers go unread and the document is still written.
DEADLINE_ENV = "SCOPE_DOC_DEADLINE"


def time_left(cap):
    """CAP seconds, or less when the job's deadline is nearer (a few seconds kept for the write); 0: none left."""
    try:
        left = float(os.environ.get(DEADLINE_ENV) or "inf") - time.time() - 5
    except ValueError:
        left = float("inf")
    return max(0.0, min(float(cap), left))


def bounded(cmd, timeout, session=True, **kw):
    """subprocess.run's result for CMD, the leader of its own process group: past TIMEOUT the whole group is
    killed, its git, gh and ssh children with it (run() kills the one child), and TimeoutExpired raised.
    SESSION=False, for a call made inside a bounded child: CMD stays in that child's group, which its own
    bound's kill reaches; past TIMEOUT CMD alone is killed. After a kill the pipes are drained for a few seconds at
    most, then the child is left behind: a grandchild outside the group, or one stuck in the kernel (a hung mount),
    may hold them open, and the bound must still end (run() waits likewise, bpo-37424). Output is decoded with
    replacement: a stray non-UTF-8 byte from git, gh or ssh is never an exception here."""
    if timeout <= 0:
        raise subprocess.TimeoutExpired(cmd, 0)
    import signal
    p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         text=True, errors="replace", start_new_session=session, **kw)
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            if session:
                os.killpg(p.pid, signal.SIGKILL)
            else:
                p.kill()
        except OSError:
            pass
        try:
            p.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            pass   # a pipe held past the kill: abandoned, the bound kept
        raise
    return subprocess.CompletedProcess(cmd, p.returncode, out, err)
import helmlib  # noqa: E402

REFUSED = 3
FILES = ("figures.json", "state.json", "engine.json", "backlog.json")   # the pictures first: state names them
KEY_FILE = "key"
HOST_BY = ("waiting", "permission", "stall", "road")   # kinds whose `by` names a host or a yard, never a person


class Refused(Exception):
    """A fixed refusal that names no path."""


def _git_common(top):
    try:
        r = subprocess.run(["git", "-C", str(top), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                           capture_output=True, text=True, timeout=20,
                           env={k: v for k, v in os.environ.items() if not k.startswith("GIT_")})
    except (OSError, subprocess.SubprocessError):
        return None
    p = r.stdout.strip() if r.returncode == 0 else ""
    return Path(p) if p and Path(p).is_dir() else None


def judge(name, cwd=None, anchor_required=True):
    """(common, registry, scope, console folder) for scope NAME asked from CWD, or Refused. One registry read
    serves every judge here and the membership after it (AGENTS.md: a fence reads once and walks every scope).
    A facts-only reader may pass anchor_required=False; a document writer always needs its anchor."""
    try:
        c = helmlib._common()
    except ImportError:
        c = None
    if c is None:
        raise Refused("the core does not load here, so no scope can be judged")
    reg, torn = c.read_registry()
    if torn:
        raise Refused("the registry does not read here, so no scope can be judged")
    scopes = (reg or {}).get("scopes") or {}
    sc = scopes.get(name) if isinstance(name, str) else None
    if not isinstance(sc, dict):
        raise Refused("no such scope in this host's registry")
    if sc.get("confidential") is not True:
        raise Refused("the scope is not confidential: an open scope's work is on the shared board whole")
    here = Path(cwd or os.getcwd())
    cands = [str(here)]
    top = c.git_checkout(str(here))
    if top:
        t, h = Path(top).resolve(), here.resolve()
        if h == t or t in h.parents:
            cands.append(top)
    gate = helmlib._sheep_gate
    try:
        resolve = c.scope_resolver(reg)
        held = gate is not None and bool(gate.private_reason(cwd=str(here)))
        mine = any(c.scope_of_repo(p, reg={"scopes": {name: sc}})[0] for p in cands)
        others = resolve.scopes(str(here)) - {name}
    except Exception:  # noqa: BLE001 — a judge that cannot answer refuses
        resolve, held, mine, others = None, False, False, {None}
    if not (held and mine):
        raise Refused("a confidential scope's document is written only inside that scope")
    if others:
        raise Refused("this folder is in more than one confidential scope: no one scope's document is written from it")
    if not anchor_required:   # hosts reads facts inside a member clone; only a document writer needs its anchor
        return c, reg, sc, None
    anchor = (sc.get("repos") or [None])[0]
    if not isinstance(anchor, str) or c.is_glob(anchor):
        raise Refused("the scope names no anchor (its first repos entry is a glob or missing)")
    top = Path(anchor) if anchor.startswith("/") else c.PROJECTS / anchor
    own = c.git_checkout(str(top)) if top.is_dir() else None   # a plain folder answers for the repo around it
    gd = _git_common(top) if own and os.path.realpath(own) == os.path.realpath(str(top)) else None
    if gd is None:
        raise Refused("no clone of the scope's anchor on this host")
    try:
        shared = resolve.scopes(str(top)) - {name}
    except Exception:  # noqa: BLE001
        shared = {None}
    if shared:
        raise Refused("the scope's anchor is in another confidential scope too: no document is written where its sessions read")
    return c, reg, sc, gd / "console"


def card_cwd(cwd):
    """A card's folder as membership judges it: `~` expanded, and a relative key's worktree tail cut, as the core's
    repo_key cuts an absolute one (a worktree of app is app)."""
    if not isinstance(cwd, str) or not cwd:
        return ""
    if cwd.startswith("~"):
        cwd = os.path.expanduser(cwd)
    if not cwd.startswith("/"):
        parts = Path(cwd).parts
        cut = next((i for i in range(len(parts) - 1) if parts[i:i + 2] == (".claude", "worktrees")), None)
        if cut is not None:
            cwd = str(Path(*parts[:cut])) if cut else ""
    return cwd


def membership(c, reg, name):
    """card -> "mine" | "split" | None for scope NAME: "mine" when its repo is the scope's alone, "split" when this
    scope and another confidential one take it (in neither document), None when this scope does not. `exact`
    judges each scope alone by its own rule (scope_of_repo); `wide` reaches further, for the other scopes too: a
    folder a scope's paths name, a path part or a name one of its plain entries ends in, a key its globs take."""
    conf = c.confidential_scopes(reg=reg)
    repos = reg.get("repos") or {}
    resolve = c.scope_resolver(reg)
    entries = {n: [e for e in (sc.get("repos") or []) if isinstance(e, str)] for n, sc in conf.items()}

    def keys_of(repo):
        # A relative key is already an identity, including its parent folders. Expanding its last
        # name would confuse clients/app with app in another scope (D5).
        if "/" in repo:
            return [repo]
        f = repo.casefold()
        ks = [k for k in repos if k.casefold() == f or Path(k).name.casefold() == f]
        ks += [e for es in entries.values() for e in es if e.startswith("/") and not c.is_glob(e) and Path(e).name.casefold() == f]
        return list(dict.fromkeys(ks)) or [repo]

    def exact_of(ks):
        return {n for n in conf if any(c.scope_of_repo(k, reg={"scopes": {n: conf[n]}})[0] for k in ks)}

    def named(part):   # the scopes a path part or a repo's name names: a plain entry's last part, or a key one takes
        f = part.casefold()
        out = {n for n, es in entries.items() for e in es if not c.is_glob(e) and Path(e).name.casefold() == f}
        for k in keys_of(part):
            out |= {n for n, es in entries.items() for e in es if c.entry_takes(e, k)}
        return out

    def judge_card(card):
        cwd = card_cwd(card.get("_cwd"))
        if isinstance(cwd, str) and cwd.startswith("/"):
            # a session's or a run's folder: its own checkout here, else (a peer's) the names along its path
            top = c.git_checkout(cwd)
            along = set()
            for part in Path(cwd).parts[1:]:
                along |= named(part)
            # A peer's projects root need not be ours, and its repo need not be registered. Judge
            # every trailing key too: clients/app can belong to an unlisted clients/* glob.
            parts = Path(cwd).parts[1:]
            suffixes = [str(Path(*parts[i:])) for i in range(len(parts))]
            trailing = exact_of(suffixes)
            exact = exact_of([top]) if top else set(along) | trailing
            wide = set(exact) | along | trailing | resolve.scopes(cwd)
        else:
            repo = cwd if isinstance(cwd, str) and cwd else card.get("repo")
            if not isinstance(repo, str) or not repo or repo == "guarded":
                return None
            ks = keys_of(repo)
            exact = exact_of(ks)
            wide = set(exact) | named(repo)
            for q in [c.PROJECTS / repo] + [Path(k) if k.startswith("/") else c.PROJECTS / k for k in ks]:
                wide |= resolve.scopes(str(q))
            wt = card.get("worktree")
            if isinstance(wt, str) and wt:
                wide |= resolve.scopes(str(Path.home() / wt))
        if name not in exact and name not in wide:
            return None
        if exact == {name} and wide == {name}:
            return "mine"
        # taken by another scope too: split; this scope's by the wide reach alone and nobody else's: not judged its
        return "split" if (exact | wide) - {name} else None
    return judge_card


def typed(card, ratio):
    """A card's host and cost as fields of their own (S7's allowlist leaves them behind by name)."""
    if card.get("kind") in HOST_BY and card.get("by") and not card.get("host"):
        card["host"] = card.pop("by")
    h = card.get("host")
    ev = card.get("evidence")
    if card.get("kind") == "lookout" and h and isinstance(ev, str) and ev.startswith("%s: " % h):
        card["evidence"] = ev[len(h) + 2:]
    cost = card.get("cost")
    if isinstance(cost, (int, float)) and not isinstance(cost, bool):
        card["cost_eff"] = round(cost * ratio, 4) if isinstance(ratio, (int, float)) else None
    return card


def masked_blocker(b, sibs, judge_card):
    """A ship card's blocker `waits on <id>[ to land]`: kept when the sibling task it names is this scope's, else the id
    reads `guarded`, as the shared page masks it (a ship whose tasks sit in two confidential scopes)."""
    if not isinstance(b, str):
        return "guarded"
    for i in sorted(sibs, key=len, reverse=True):
        for tail in ("", " to land"):
            if b == "waits on %s%s" % (i, tail):
                r = sibs[i]
                probe = {"_cwd": r} if isinstance(r, str) and r.startswith("/") else {"repo": r}
                return b if judge_card(probe) == "mine" else "waits on guarded" + tail
    return b


def build(name, c, reg, sc):
    """The documents for scope NAME: (state, engine, backlog); write() adds the pictures state names."""
    import helm_render as hr
    import scope_reports
    from concurrent.futures import ThreadPoolExecutor
    # The hosts read and the report readers start first, beside the shared pass: their bounds count from
    # now, so a slow shared pass never starves them (and hosts keeps its own 150 s collect inside the 180 s wait).
    with ThreadPoolExecutor(max_workers=1 + len(scope_reports.READERS)) as ex:
        hosts_f, early = ex.submit(scoped_hosts, name), scope_reports.start(ex, name)
        return _build(name, c, reg, sc, hr, scope_reports, hosts_f, early)


def _build(name, c, reg, sc, hr, scope_reports, hosts_f, early):
    got = {}
    shared = hr.overview_state(scope_take=lambda cards, owner, private: got.update(cards=cards, owner=owner, private=private))
    cards, owner = got.get("cards") or [], got.get("owner") or helmlib.columns()[0]
    ships, tasks = (got.get("private") or {}).get("cards") or {}, (got.get("private") or {}).get("tasks") or []
    judge_card = membership(c, reg, name)
    mine, split, salt = [], 0, None
    for shown in cards:
        card = shown
        if shown.get("_ship") in ships:
            # a ship's card: judged and kept as its private copy; its key, ids and place are the shared pass's
            card = dict(ships[shown["_ship"]])
            for k in ("plan", "plan_id", "plan_ids", "key", "_hash_ids", "column"):
                card.pop(k, None)
                if k in shown:
                    card[k] = shown[k]
            # its ask names its doc and item as absorb_polled names an open ship's (the shown copy's ref reads
            # `guarded`; under strip the poll's own card for the item was dropped in the shared pass, guarded_pairs),
            # so decide_queue groups it under its doc
            ref = card.get("ref")
            if card.get("kind") == "ask" and isinstance(ref, str) and "#" in ref:
                rel, _, item = ref.rpartition("#")
                card.setdefault("rel", rel)
                card.setdefault("item", item)
        v = judge_card(card)
        if v == "mine" and card.get("blockers"):
            card["blockers"] = [masked_blocker(x, card.get("_sibs") or {}, judge_card) for x in card["blockers"]]
        if v == "split":
            split += 1
        if v != "mine":
            continue
        if shown.get("guarded"):   # stripped on every board; a Course-doc card the owner's board shows whole is unmarked
            salt = salt or hr.guard_salt()
            key, h = hr.guarded_digests(shown, salt)   # the placeholder's own input: the card the shared pass strips
            card["shared_key"] = key or h
            card["_shown_hash"] = h
        for k in hr.SCOPE_ONLY:
            card.pop(k, None)
        mine.append(card)
    ratio = (shared.get("header") or {}).get("ratio")
    for card in mine:
        typed(card, ratio)
        if card.get("column") == owner and not card.get("hash"):
            card["hash"] = hr.card_hash(card)
        card.pop("_hash_ids", None)
    # a snooze or done given on the shared page names the placeholder (its salted key and hash): it holds the card here
    # too, read as the card's own row; the rest of the rows as they are
    rows = hr.read_later()
    by_shared = {x["shared_key"]: x for x in mine if x.get("shared_key") and x.get("key")}
    rows = [dict(r, key=by_shared[r["key"]]["key"], hash=hr.card_hash(by_shared[r["key"]]))
            if r.get("key") in by_shared and r.get("hash") == by_shared[r["key"]].get("_shown_hash") else r for r in rows]
    for card in mine:
        card.pop("_shown_hash", None)
    # the scope's asks group under their docs as an open repo's do: decide_queue keeps a guarded ask out of its doc
    queue, later = hr.decide_queue([dict(x, guarded=None) for x in mine], rows)
    # last, for the queue, the hashes and `shared_key` are made from the ids the shared page has: from here on another
    # scope's ship with a step here is a token, as in this scope's report
    import scope_days
    mine, queue, later = scope_days.without_foreign([mine, queue, later], scope_days.foreign(tasks, judge_card))
    for card in mine:
        card.pop("summary", None)
        card.pop("doc_title", None)
    cols = [{"name": n, "cards": [x for x in mine if x["column"] == n]} for n in hr.board_columns()]
    # every task of the scope's ships updated today, as the shared header sums every ship's (a planned one has no card)
    today = round(sum(t["cost"] for t in tasks if isinstance(t.get("cost"), (int, float)) and not isinstance(t["cost"], bool)
                      and hr._today(t.get("updated")) and judge_card(
                          t if card_cwd(t.get("_cwd")).startswith("/") else {"repo": card_cwd(t.get("_cwd"))}) == "mine"), 4)
    now = time.time()
    hdr = shared.get("header") or {}
    state = {"kind": "scope", "scope": name, "as_of": now, "host": helmlib.host(), "tz": shared.get("tz"),
             "columns": cols, "queue": queue, "later": later,
             "header": {"needs_owner": len(cols[0]["cards"]) - len(later) if cols else 0, "owner": hdr.get("owner"),
                        "host": helmlib.host(),
                        # the scope's login by its label; its figures are S2's (this process's own week is another login's)
                        "login": {"label": sc.get("login") if isinstance(sc.get("login"), str) else None,
                                  "week": None, "five_hour": None},
                        "today_cost": today, "today_cost_eff": round(today * ratio, 4) if isinstance(ratio, (int, float)) else None,
                        "ratio": ratio, "split": split, "marker": c.scope_marker(name)}}
    engine = scope_engine(name, sc, state, now, hosts_f.result())
    backlog = scope_reports.attach(state, name, c, reg, sc, tasks, ratio, early=early)
    return state, engine, backlog


_READ = object()


def scope_engine(name, sc, state, now, hosts=_READ):
    """HOSTS: the scoped hosts read build() started early; omitted, it is read here (S2's callers)."""
    if hosts is _READ:
        hosts = scoped_hosts(name)
    sources = hosts.get("sources") if hosts else None
    readable = isinstance(sources, dict) and bool(sources) and all(
        isinstance(r, dict) and r.get("state") == "ok" for r in sources.values())
    engine = {"kind": "scope-engine", "at": now, "hosts": hosts,
              "sources": {"hosts": {"state": "ok" if readable else "unread",
                                    "at": hosts.get("at") if hosts is not None else None}}}
    if hosts:
        # the scope's own login's rows only, when it names one: a run's other login never stands in for it
        labels = [r for r in hosts.get("logins") or [] if not sc.get("login") or r.get("label") == sc["login"]]
        # A scope can run on several seats. Only an unambiguous row supplies the header's single login.
        preferred = str(sc.get("yard") or helmlib.host()).lower()   # hosts' rows carry lower-case hosts
        local = [r for r in labels if str(r.get("host") or "").lower() == preferred]
        row = local[0] if len(local) == 1 else (labels[0] if len(labels) == 1 else {})
        lim = row.get("limits") or {}
        state["header"]["login"] = {"label": row.get("label") or state["header"]["login"]["label"], "week": lim.get("seven_day"),
                                      "five_hour": lim.get("five_hour"), "sampled": row.get("sampled")}
    return engine


def scoped_hosts(name):
    """A separate authorized reader; never use the public engine's redacted hosts sample."""
    if os.environ.get("PLAN_NO_HOSTS"):
        return None
    tool = helmlib.peer("hosts")
    if not tool:
        return None
    try:
        r = bounded([sys.executable, str(tool), "--json", "--scope", name], time_left(180))
        d = json.loads(r.stdout) if r.returncode == 0 else None
        return d if isinstance(d, dict) and d.get("scope") == name else None
    except (OSError, ValueError, RecursionError, subprocess.TimeoutExpired):   # RecursionError: JSON nested too deep
        return None


def _write(p, text):
    # a fresh name made with O_EXCL (mkstemp): a link planted at a guessable temp name is never followed or renamed in
    fd, tmp = tempfile.mkstemp(dir=str(p.parent), prefix=".%s." % p.name, suffix=".tmp")
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp, str(p))
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass


def ensure_key(d):
    """The scope's key (32 hex, mode 0600), made once: S4's local routes answer only with it."""
    p = d / KEY_FILE
    try:
        k = p.read_text(encoding="utf-8").strip()
        if len(k) == 32 and all(ch in "0123456789abcdef" for ch in k):
            os.chmod(str(p), 0o600)
            return k
    except (OSError, ValueError):   # absent, unreadable or not text: made again
        pass
    k = os.urandom(16).hex()
    _write(p, k + "\n")
    return k


def no_link(d):
    if os.path.islink(str(d)) or os.path.islink(str(d / KEY_FILE)):
        raise Refused("the scope's console folder or its key is a link: this pass writes no document through one")


def write(name, cwd=None):
    """Judge, build and write scope NAME's document; the line to print. Refused as judge() refuses."""
    c, reg, sc, d = judge(name, cwd)
    no_link(d)
    state, engine, backlog = build(name, c, reg, sc)
    no_link(d)   # again after the pass, which takes a while: the folder or key may have changed meanwhile
    d.mkdir(mode=0o700, exist_ok=True)
    os.chmod(str(d), 0o700)
    ensure_key(d)
    import scope_days
    for fname, doc in zip(FILES, (scope_days.pictures(d, state.get("days")), state, engine, backlog)):
        _write(d / fname, json.dumps(doc, ensure_ascii=False, sort_keys=True))
    import scope_brief
    scope_brief.kick(name, d)   # the day's words, by a job of their own: the next pass shows them
    n = sum(len(col["cards"]) for col in state["columns"])
    h = state["header"]
    return "scope document %s: %d card%s, %d need %s%s (console/ in the anchor's git dir)" % (
        h["marker"], n, "" if n == 1 else "s", h["needs_owner"], h.get("owner") or "the owner",
        "; %d in another confidential scope too, in neither" % h["split"] if h["split"] else "")


def main(name, cwd=None):
    try:
        print(write(name, cwd))
    except Refused as e:
        print("helm board --scope: refused — %s" % e, file=sys.stderr)
        return REFUSED
    return 0
