"""The doc watch (confidential-doc-watch, 2026-12-07): every confidential scope's page keel pins on this host, with
the audience spacesheep gives it now; a page open beyond its Team is one alert.

The owner opens a confidential scope's page on purpose ("assume I do it on purpose"), so nothing here or in keel
undoes it: the watch reads keel's `sheep watch --json` (get_space, and list_teams before a page reads gone) and never
deploys, shares or deletes. What it adds is sight: a page wider than its Team (public, open, signed in, listed; a
domain where get_space's answer names one) is a Decide card on the board, the notify ladder's lowest rung (the board
alone: no issue, no phone). The card is guarded: the shared board shows its placeholder, the scope's own document
(`helm board --scope`) the page.

    poll(deadline, peers) the ask poll's read, at most every WATCH_EVERY_S (HELM_DOC_WATCH_EVERY): keel's rows into
                          the cache, each wide page with the moment this audience was first read (`since`); with PEERS
                          (the board host's poll) each peer's own cache too, over ssh as the lookout's cards come
                          (stalls.peers(), STALLS_SSH), so a page pinned on another Mac or a yard is a card on the board
    cards()               one card per wide page not silenced or hidden, and per page whose audience has not read
                          for a day (silenced or hidden as "audience unknown" until it reads); one when a read failed a day
    silence(page, span)   no alert for SPAN seconds, or for good (None); hide(page): off the board and the list
    unsilence(page)       both lifted; list_rows(all)  what `regatta helm doc-watch` prints

Silences and hides are rows in the cache (ASK_CACHE_DIR's doc-watch.json, written under its lock), so they outlive
restarts; each keeps the audience it was given for and holds only while the page reads it: the first read of
another audience spends it (spend), so a page whose audience changed since is alerted again, and so is one that
returns to the old audience later. A peer's page is silenced where its card shows (the board host's cache), or on the
peer itself.
Stdlib, Python 3.9."""
import fcntl
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import helmlib

WATCH_EVERY_S = 30 * 60
READ_TIMEOUT_S = 120
FAULT_CARD_AFTER = 26 * 3600   # a day and a bit of failed reads: a new wide page would go unseen
UNLISTED_KEEP_S = 7 * 86400    # a peer the peer list stopped naming keeps its rows (and their silences) this long
SPAN_RE = re.compile(r"^(\d+)([mhdw])$")
SPAN_S = {"m": 60, "h": 3600, "d": 86400, "w": 7 * 86400}


def cache_path():
    return Path(os.environ.get("ASK_CACHE_DIR") or Path.home() / "Library/Caches/ask") / "doc-watch.json"


def read():
    """The cache: {pages: {space: row}, silence: {space: {audience, until, at}}, hide: {space: {audience, at}},
    read_at, error, error_since}. A torn cache raises ValueError: no write goes over the owner's silences."""
    try:
        data = json.loads(cache_path().read_text())
    except FileNotFoundError:
        return {"pages": {}, "silence": {}, "hide": {}}
    if not isinstance(data, dict) or any(not isinstance(data.get(k, {}), dict) for k in ("pages", "silence", "hide")):
        raise ValueError("the doc watch's cache is no table (%s)" % cache_path())
    for k in ("pages", "silence", "hide"):
        data.setdefault(k, {})
        if any(not isinstance(v, dict) for v in data[k].values()):
            raise ValueError("the doc watch's cache has an unreadable %s row (%s)" % (k, cache_path()))
    peers = data.setdefault("peers", {})
    if not isinstance(peers, dict) or any(
            not isinstance(pr, dict) or any(not isinstance(pr.get(k) or {}, dict) for k in ("pages", "silence", "hide"))
            or any(not isinstance(v, dict) for v in (pr.get("pages") or {}).values()) for pr in peers.values()):
        raise ValueError("the doc watch's cache has an unreadable peers row (%s)" % cache_path())
    return data


def board_host():
    """Whether this host deploys the board (the laptop, as bin/ask's poll judges): only its watch reads the peers.
    None when it cannot tell (scutil failed or timed out, the overlay's laptop unread): poll then keeps the peers'
    rows and the owner's silences of their pages as they are, neither read nor dropped."""
    try:
        import surfaces
        here, laptop = surfaces.host(), helmlib._common().LAPTOP
    except Exception:   # cq: broad-except a host that cannot tell neither reads nor drops a peer's rows
        return None
    if not here or here == "unknown" or not laptop:
        return None
    return here == laptop


def write(data):
    p = cache_path()
    tmp = p.with_name(p.name + ".%d.tmp" % os.getpid())
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True))
    tmp.replace(p)


class _Locked:
    """The cache's lock, held over a read-modify-write; WAIT False gives up at once (the poll's), True waits (a verb)."""
    def __init__(self, wait=True):
        self.wait = wait

    def __enter__(self):
        p = cache_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        self.f = p.with_suffix(".lock").open("a")
        fcntl.flock(self.f, fcntl.LOCK_EX | (0 if self.wait else fcntl.LOCK_NB))
        return self

    def __exit__(self, *a):
        self.f.close()


def keel_rows(timeout):
    """(rows, None) from keel's `sheep watch --json`, or (None, why). HELM_DOC_WATCH_KEEL replaces keel (the tests')."""
    stub = os.environ.get("HELM_DOC_WATCH_KEEL")
    path = Path(stub) if stub else helmlib.peer("keel")
    if not path:
        return None, "keel is not installed here"
    try:
        p = subprocess.Popen([sys.executable, str(path), "sheep", "watch", "--json"], stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, text=True)
    except OSError as e:
        return None, "keel did not start (%s)" % e
    try:
        out, _ = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        p.kill()   # no wait: a read stuck in the kernel may never reap (AGENTS.md's trap)
        return None, "keel's watch took over %ds" % timeout
    # the last line that reads as JSON: a warning printed first never costs the read (AGENTS.md's trap)
    doc = None
    for line in reversed(out.splitlines()):
        try:
            doc = json.loads(line)
            break
        except ValueError:
            continue
    if not isinstance(doc, dict):
        return None, "keel's watch printed no answer (exit %s)" % p.returncode
    if doc.get("error"):
        return None, str(doc["error"])[:200]
    rows = doc.get("rows")
    if not isinstance(rows, list) or any(not isinstance(r, dict) or not isinstance(r.get("space"), str) for r in rows):
        return None, "keel's watch answered rows of another shape"
    return rows, None


# a peer's cache, read over ssh: the file alone, no helm needed there; printed whole, a missing file as no pages
PEER_READ = r"""
import json, os, sys
from pathlib import Path
p = Path(os.environ.get("ASK_CACHE_DIR") or Path.home() / "Library/Caches/ask") / "doc-watch.json"
try:
    d = json.loads(p.read_text())
except FileNotFoundError:
    d = {"pages": {}}
except (OSError, ValueError) as e:
    print(json.dumps({"torn": str(e)[:160]})); sys.exit(0)
print(json.dumps({k: d.get(k) for k in ("pages", "silence", "hide", "read_at", "error", "error_since")}))
"""


def peer_hosts():
    """{host: ssh alias} of the peers whose caches the board host reads (stalls.peers(): STALLS_PEERS overrides);
    PLAN_NO_PEER, none."""
    if os.environ.get("PLAN_NO_PEER"):
        return {}
    import stalls
    return stalls.peers()


def read_peers(data, now, deadline):
    """Each peer's cache into DATA["peers"][host]: an answer replaces that host's pages, a host that did not answer
    keeps the pages last read (a wide page stays a card until a read says otherwise) with its `error`; a host no longer
    a peer leaves. Notes for stderr."""
    notes, have = [], data.setdefault("peers", {})
    try:
        hosts = peer_hosts()
    except Exception as e:   # cq: broad-except no peer list costs the peers' read, never this host's
        return ["doc watch: no peer list (%s)" % str(e)[:120]]
    # a peer the list no longer names goes after UNLISTED_KEEP_S: a list that did not read reads as no peers
    # (stalls.peers: an unreadable wharf-runs/ssh is []), and the owner's silences of its pages go with its row
    for h in [h for h in have if h not in hosts]:
        since = have[h].setdefault("unlisted_since", now)
        if now - float(since) > UNLISTED_KEEP_S:
            have.pop(h)
    for h in hosts:
        if h in have:
            have[h].pop("unlisted_since", None)
    ssh = os.environ.get("STALLS_SSH") or "ssh"
    for h, alias in sorted(hosts.items()):
        row = have.setdefault(h, {"pages": {}})
        left = (deadline - time.time()) if deadline else READ_TIMEOUT_S
        if left < 30:
            notes.append("doc watch: no time left to read %s" % h)
            continue
        try:
            r = subprocess.run([ssh, "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", alias, "python3 -"], input=PEER_READ,
                               capture_output=True, text=True, timeout=min(60, left - 15))
            got = json.loads((r.stdout or "").strip().splitlines()[-1]) if r.returncode == 0 and r.stdout.strip() else None
        except (subprocess.TimeoutExpired, OSError, ValueError, IndexError) as e:
            got, r = None, None
            why = "%s" % type(e).__name__
        else:
            why = "exit %s" % r.returncode
        if isinstance(got, dict) and got.get("torn"):
            why, got = "its cache does not read (%s)" % got["torn"], None
        if not isinstance(got, dict) or any(not isinstance(got.get(k) or {}, dict) for k in ("pages", "silence", "hide")):
            row.update(error="not read: %s" % why, tried_at=now)
            row.setdefault("error_since", now)
            notes.append("doc watch: %s not read (%s)" % (h, why))
            continue
        have[h] = {"pages": {s: v for s, v in (got.get("pages") or {}).items() if isinstance(v, dict)},
                   "silence": got.get("silence") or {}, "hide": got.get("hide") or {}, "read_at": now,
                   "own_read_at": _num(got.get("read_at")), "own_error": got.get("error"),
                   "own_error_since": _num(got.get("error_since"))}
    return notes


def _num(v):
    """V when it is a number (a peer's stamp), else None: a hand-edited or foreign cache never breaks a card."""
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def all_pages(data):
    """[(host or None, space, row)]: this host's pages, then each peer's not already here; a page two peers hold is
    taken from the peer still listed and read without error, the newest read first (a stale row never shadows it)."""
    out = [(None, s, p) for s, p in sorted(data["pages"].items())]
    best = {}
    for h, pr in sorted((data.get("peers") or {}).items()):
        rank = (not pr.get("unlisted_since"), not pr.get("error"), _num(pr.get("read_at")) or 0)
        for s, p in (pr.get("pages") or {}).items():
            if s not in data["pages"] and isinstance(p, dict) and (s not in best or rank > best[s][0]):
                best[s] = (rank, h, p)
    out += sorted(((h, s, p) for s, (_, h, p) in best.items()), key=lambda x: (x[0], x[1]))
    return out


def prune(data):
    """The silences and hides of a page no read holds any more (here or on a peer) go with it."""
    live = {s for _, s, _ in all_pages(data)}
    for k in ("silence", "hide"):
        for s in [s for s in data[k] if s not in live]:
            data[k].pop(s)


def spend(data):
    """This cache's silences and hides of a page that now reads another audience than the one each was given for are
    spent (a page held here or on a peer): a change raises the page again, and a later return to the old audience is
    a new widening, never still quiet. One given while the audience was unknown is spent by the first read; an unread
    page keeps them, its audience being the last one read."""
    for _, space, p in all_pages(data):
        if p.get("state") != "ok":
            continue
        aud = p.get("audience") or []
        for k in ("silence", "hide"):
            e = data[k].get(space)
            if isinstance(e, dict) and e.get("audience") != aud:
                data[k].pop(space)


def merge(data, rows, now):
    """Keel's ROWS into DATA's pages: a wide page keeps its `since` while its audience stays the one read before; a page
    that did not read keeps the audience last read (unread, never the Team's own); a gone page, or one no pin holds,
    leaves with its silence and hide."""
    pages, seen = data["pages"], set()
    for r in rows:
        space = r["space"]
        seen.add(space)
        if r.get("state") == "gone":
            continue
        prev = pages.get(space) or {}
        row = {k: r.get(k) for k in ("url", "repo", "doc", "team", "keys")}
        if r.get("state") == "ok":
            aud = [str(x) for x in r.get("audience") or []]
            row.update(state="ok", audience=aud, read=now,
                       since=(prev.get("since") if prev.get("audience") == aud and prev.get("since") else now) if aud else None)
        else:
            row.update(state="unread", audience=prev.get("audience") or [], since=prev.get("since"),
                       read=prev.get("read"), why=str(r.get("why") or "")[:160],
                       unread_since=prev.get("unread_since") if prev.get("state") == "unread" and prev.get("unread_since") else now)
        pages[space] = row
    for space in [s for s in pages if s not in seen or any(r["space"] == s and r.get("state") == "gone" for r in rows)]:
        pages.pop(space, None)
        data["silence"].pop(space, None)
        data["hide"].pop(space, None)
    return data


FAILED = "doc watch: not read"   # FORCE's last note when nothing was read: the verb exits 2 on it


def poll(deadline=None, force=False, peers=False):
    """The ask poll's read: at most every WATCH_EVERY_S unless FORCE (counted from the last try, a failed one
    included); with PEERS True each peer's cache too, False drops the peers' rows (no board host), None (board_host
    could not tell) leaves them. Notes for stderr; never raises."""
    try:
        every = float(os.environ.get("HELM_DOC_WATCH_EVERY") or WATCH_EVERY_S)
    except ValueError:
        every = WATCH_EVERY_S
    try:
        with _Locked(wait=False):
            data = read()
            now = int(time.time())
            if not force and now - max(_num(data.get("read_at")) or 0, _num(data.get("tried_at")) or 0) < every:
                return []
            left = (deadline - time.time()) if deadline else READ_TIMEOUT_S
            if left < 20:
                return ["doc watch: the poll's deadline is near"]
            data["tried_at"] = now
            rows, why = keel_rows(int(min(READ_TIMEOUT_S, left - 10)))
            notes = []
            if rows is None:
                data["error"] = why
                data.setdefault("error_since", now)
                notes.append("doc watch: %s" % why)
            else:
                merge(data, rows, now)
                data["read_at"] = now
                data.pop("error", None)
                data.pop("error_since", None)
            if peers:
                notes += read_peers(data, now, deadline)
            elif peers is False:   # only the board host keeps a peer's rows: anywhere else they would never be read again
                data.pop("peers", None)
            # None: the host did not read whether it is the board host, so the peers' rows (and the silences of their
            # pages, which prune keeps while a row holds the page) stay as they are until a poll that can tell
            spend(data)
            prune(data)
            write(data)
            wide = [p for _, _, p in all_pages(data) if p.get("audience")]
            if force and rows is not None:
                notes.append("doc watch: %d page(s) read, %d open beyond their Team" % (len(all_pages(data)), len(wide)))
            elif force:
                notes.append(FAILED)
            return notes
    except BlockingIOError:
        return ["doc watch: another poll is reading it"] + ([FAILED] if force else [])
    except (OSError, ValueError) as e:
        return ["doc watch: %s" % str(e)[:200]] + ([FAILED] if force else [])


def _match(data, space, aud, now, host=None):
    """(kind, where, entry) of what quiets page SPACE whose audience reads AUD: kind 'hidden' or 'silenced', WHERE None
    for this cache's word or HOST for a peer's page held by the peer's own; (None, None, None) when nothing does. A
    silence or hide given for another audience does not hold (the page changed since), nor a silence whose span is up."""
    srcs = [(None, data)] + ([(host, (data.get("peers") or {}).get(host) or {})] if host else [])
    for where, src in srcs:
        h = (src.get("hide") or {}).get(space)
        if isinstance(h, dict) and h.get("audience") == aud:
            return "hidden", where, h
    for where, src in srcs:
        s = (src.get("silence") or {}).get(space)
        try:
            if isinstance(s, dict) and s.get("audience") == aud and (s.get("until") is None or now < float(s["until"])):
                return "silenced", where, s
        except (TypeError, ValueError):
            continue
    return None, None, None


UNREAD = ["(audience unknown)"]   # what a silence or hide of a page whose audience never read holds: lapses on a read


def _quiet_aud(p):
    """The audience a silence or hide of page row P is given for: what it reads, or UNREAD for an unread page whose
    audience no read gave (its unread card)."""
    aud = p.get("audience") or []
    return UNREAD if not aud and p.get("state") == "unread" else aud


def _aud_words(aud):
    return "audience unknown" if aud == UNREAD else ", ".join(aud) or "the Team's own audience"


def _quiet(data, space, aud, now, host=None):
    """'hidden', 'silenced' or None for page SPACE whose audience reads AUD (_match)."""
    return _match(data, space, aud, now, host)[0]


def _late(since, now):
    try:
        return bool(since) and now - float(since) > FAULT_CARD_AFTER
    except (TypeError, ValueError):
        return False


def _when(ts):
    try:
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(float(ts))) if ts else "?"
    except (TypeError, ValueError, OverflowError, OSError):
        return "?"


def cards():
    """The board's doc-watch cards: one per page open beyond its Team, neither silenced nor hidden, in the owner's
    column, guarded (the shared board strips it to its placeholder); one card when the read has failed for a day.
    A cache that does not read is one card, never nothing."""
    owner = helmlib.columns()[0]
    try:
        data = read()
    except (OSError, ValueError) as e:
        return [{"kind": "doc-wide", "key": "doc-wide:cache", "column": owner, "title": "doc watch: cache unreadable",
                 "repo": "helm", "rule": str(e)[:160]}]
    out, now = [], time.time()
    for host, space, p in all_pages(data):
        aud = p.get("audience") or []
        doc = "%s:%s" % (p.get("repo") or "?", p.get("doc") or "?")
        if not aud and p.get("state") == "unread" and _late(p.get("unread_since"), now):
            # who may open it never read: no wide card can show, so the page is one card of its own
            if _quiet(data, space, UNREAD, now, host):
                continue
            out.append({"kind": "doc-wide", "key": "doc-wide:" + space, "column": owner, "guarded": True,
                        "title": "confidential page's audience unread for over a day: %s%s" % (
                            doc, " (pinned on %s)" % host if host else ""),
                        "repo": p.get("repo") or "", "url": p.get("url") or "",
                        "rule": "team %s; unread since %s: %s — `regatta helm doc-watch silence %s [--for 1d]` or `hide "
                                "%s`; the watch never changes the page" % (
                            p.get("team") or "?", _when(p.get("unread_since")), p.get("why") or "?", space, space)})
            continue
        if not aud or _quiet(data, space, aud, now, host):
            continue
        out.append({"kind": "doc-wide", "key": "doc-wide:" + space, "column": owner,
                    "title": "confidential page open beyond its Team: %s — %s%s" % (
                        doc, ", ".join(aud), " (pinned on %s)" % host if host else ""),
                    "repo": p.get("repo") or "", "url": p.get("url") or "", "guarded": True,
                    "rule": "team %s; this audience since %s%s — `regatta helm doc-watch silence %s [--for 1d]` or "
                            "`hide %s`; the watch never changes the page" % (
                                p.get("team") or "?", _when(p.get("since")),
                                " (unread since: %s)" % p.get("why") if p.get("state") == "unread" else "", space, space)})
    faults = [(None, data.get("error"), data.get("error_since"), now)]
    for h, pr in sorted((data.get("peers") or {}).items()):
        # the board host's ssh read of the peer, the peer's own keel read (each as of the last good ssh read: the
        # board host asleep, or a failed ssh read, is the ssh fault's alone), and a peer whose own poll stopped; a peer
        # the list stopped naming is asked nothing, so nothing new is judged of it
        if pr.get("unlisted_since"):
            continue
        seen_at = _num(pr.get("read_at"))
        faults.append((h, pr.get("error") and "this host could not read it: %s" % pr["error"], pr.get("error_since"), now))
        if seen_at is None:
            continue
        faults.append((h, pr.get("own_error"), _num(pr.get("own_error_since")), seen_at))
        own = _num(pr.get("own_read_at"))
        faults.append((h, own and "its own read stopped at %s" % _when(own), own, seen_at))
    seen = set()
    for h, err, since, at in faults:
        key = "doc-wide:unread" + (":" + h if h else "")
        if err and _late(since, at) and key not in seen:
            seen.add(key)
            out.append({"kind": "doc-wide", "key": key, "column": owner,
                        "title": "doc watch%s: unread for over a day" % (" on %s" % h if h else ""), "repo": "helm",
                        "rule": str(err)[:160]})
    return out


def _find(data, page):
    """The cached page PAGE names: its uuid, its address, or a doc (repo:path, or the path's end); ValueError otherwise,
    and on two."""
    page = page.strip().rstrip("/")
    every = [(s, p) for _, s, p in all_pages(data)]
    hits = [s for s, p in every
            if page == s or page == (p.get("url") or "").rstrip("/") or (p.get("url") or "").endswith("/" + page)]
    if not hits:
        hits = [s for s, p in every
                if page in ("%s:%s" % (p.get("repo"), p.get("doc")), p.get("doc")) or str(p.get("doc") or "").endswith("/" + page)]
    if not hits:
        raise ValueError("no watched page is %s (`regatta helm doc-watch --all` lists them; `doc-watch poll` reads now)" % page)
    if len(hits) > 1:
        raise ValueError("%s names %d pages: give its uuid (%s)" % (page, len(hits), ", ".join(sorted(hits))))
    return hits[0]


def span_seconds(span):
    """'90m', '2h', '3d', '1w' in seconds; None for good ('forever', or no span); ValueError otherwise."""
    if span in (None, "", "forever", "for-good"):
        return None
    m = SPAN_RE.match(str(span).strip())
    if not m or int(m.group(1)) <= 0:
        raise ValueError("a span is a number and m, h, d or w (90m, 2h, 3d, 1w), or forever: not %r" % span)
    return int(m.group(1)) * SPAN_S[m.group(2)]


def _set(page, fn):
    with _Locked(wait=True):
        data = read()
        space = _find(data, page)
        line = fn(data, space, next(p for _, s, p in all_pages(data) if s == space))
        write(data)
    return line


def silence(page, span=None):
    """No alert for PAGE for SPAN ('2h', '3d'…), or for good, while its audience stays the one read now."""
    secs = span_seconds(span)

    def fn(data, space, p):
        now = time.time()
        aud = _quiet_aud(p)
        data["silence"][space] = {"audience": aud, "until": None if secs is None else now + secs, "at": now}
        return "doc watch: %s silenced %s while it reads %s" % (
            p.get("url") or space, "for good" if secs is None else "until %s" % _when(now + secs), _aud_words(aud))
    return _set(page, fn)


def hide(page):
    """PAGE off the board and the list (`--all` shows it) while its audience stays the one read now."""
    def fn(data, space, p):
        aud = _quiet_aud(p)
        data["hide"][space] = {"audience": aud, "at": time.time()}
        return "doc watch: %s hidden while it reads %s" % (p.get("url") or space, _aud_words(aud))
    return _set(page, fn)


def unsilence(page):
    """Lifts this cache's silence and hide of PAGE; one its peer holds is named, for `unsilence` there."""
    def fn(data, space, p):
        gone = [k for k in ("silence", "hide") if data[k].pop(space, None) is not None]
        host = next((h for h, s, _ in all_pages(data) if s == space), None)
        kind, where, _ = _match(data, space, _quiet_aud(p), time.time(), host)
        said = "%s lifted" % " and ".join(gone) if gone else "neither silenced nor hidden here"
        if kind and where:
            said += "; still %s by %s's own word: `regatta helm doc-watch unsilence %s` there" % (kind, where, space)
        return "doc watch: %s — %s" % (p.get("url") or space, said)
    return _set(page, fn)


def list_rows(all_=False):
    """The watch's pages as `regatta helm doc-watch` prints them, with each one's quiet state; hidden pages with ALL."""
    data = read()
    now = time.time()
    out = []
    for host, space, p in all_pages(data):
        qa = _quiet_aud(p)
        q, where, entry = _match(data, space, qa, now, host) if qa else (None, None, None)
        if q == "hidden" and not all_:
            continue
        row = dict(p, space=space, quiet=q, host=host, quiet_on=where)
        if q == "silenced":
            row["until"] = entry.get("until")
        out.append(row)
    return out, data


def command(a):
    """`regatta helm doc-watch …`: list (default), poll, silence, hide, unsilence."""
    verb = a.verb or "list"
    try:
        if verb == "poll":
            notes = poll(force=True, peers=board_host())
            for line in notes or ["doc watch: read"]:
                print(line)
            return 2 if FAILED in notes else 0
        if verb in ("silence", "hide", "unsilence"):
            if not a.page:
                raise ValueError("usage: regatta helm doc-watch %s <page uuid, address or doc>%s"
                                 % (verb, " [--for 2h|3d|1w|forever]" if verb == "silence" else ""))
            if verb != "silence" and a.span:
                raise ValueError("--for is silence's alone")
            print(silence(a.page, a.span) if verb == "silence" else hide(a.page) if verb == "hide" else unsilence(a.page))
            return 0
        if verb != "list" or a.page or a.span:
            raise ValueError("usage: regatta helm doc-watch [list [--all] [--json] | poll | silence <page> [--for SPAN] | "
                             "hide <page> | unsilence <page>]")
        rows, data = list_rows(a.all)
    except (OSError, ValueError) as e:
        print("helm doc-watch: %s" % e, file=sys.stderr)
        return 2
    if a.json:
        print(json.dumps({"rows": rows, "read_at": data.get("read_at"), "error": data.get("error")}, ensure_ascii=False))
        return 0
    for r in rows:
        aud = r.get("audience") or []
        state = ("open beyond team %s: %s, since %s" % (r.get("team"), ", ".join(aud), _when(r.get("since")))
                 if aud else "audience unknown" if r.get("state") == "unread" else "the Team's own audience")
        if r.get("state") == "unread":
            state += " (unread now: %s)" % (r.get("why") or "?")
        if r.get("quiet") == "silenced":
            state += " — silenced %s" % ("for good" if r.get("until") is None else "until %s" % _when(r["until"]))
        elif r.get("quiet") == "hidden":
            state += " — hidden"
        print("%s %s — %s:%s, %s%s" % ("WIDE" if aud and not r.get("quiet") else "    ", r.get("url") or r["space"],
                                        r.get("repo"), r.get("doc"), state, " (pinned on %s)" % r["host"] if r.get("host") else ""))
    print("doc watch: %d page(s), read %s%s" % (len(rows), _when(data.get("read_at")),
                                                 "; the last read failed: %s" % data["error"] if data.get("error") else ""))
    for h, pr in sorted((data.get("peers") or {}).items()):
        if pr.get("error"):
            print("doc watch: %s — %s; its pages as read %s" % (h, pr["error"], _when(pr.get("read_at"))))
    return 0
