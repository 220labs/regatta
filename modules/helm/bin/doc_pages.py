"""Where each doc's spacesheep page is (helm-course-links, 2026-12-12): keel's pins of this host and of every peer, so
a board link opens the doc's page wherever it was deployed, and GitHub only when no host deployed one.

keel pins a page on the host that deployed it, and the board read this host's pins alone: on 2026-12-12, 15 of the 52
docs with an open ask had their page pinned on another host and 14 under another branch of the same doc, and every one
of those links opened GitHub.

    poll(deadline)     the ask poll's read on the board host, at most every EVERY_S (HELM_DOC_PAGES_EVERY): each peer's
                       pins over ssh, all at once (asklib.peer_hosts(), ASK_SSH). A configured wharf-runs/ssh alias is
                       read whatever its scope (a discovered confidential yard is not), so the cache may hold a
                       confidential repo's pin keys; a card's guard drops them on the shared board.
                       A host that does not answer keeps the rows last read, for KEEP_S
    Pages(pins, peers) one render's index; find(repo, branch, rel) answers {"url", "space", "branch", "here"} or None
                       (`here`: this host's pin): the doc's own branch first, this host's pin before a peer's, then the
                       page last deployed from another branch of the same doc, whose `branch` then differs from the one
                       asked; a dated doc filed under docs/record/ since is the doc it was under docs/

A render reads the cache and never waits on ssh. Nothing here deploys, shares or deletes. The cache (ASK_CACHE_DIR's
doc-pages.json, mode 600) holds each pin's key (repo, branch and path), its
address, space and time, and no word of the doc; a card's guard masks them on the shared board as it masks this
host's own.
"""
from concurrent.futures import ThreadPoolExecutor
import datetime as dt
import json
import os
from pathlib import Path
import re
import time

EVERY_S = 600            # a page deployed on a peer is on the board within two polls
KEEP_S = 30 * 86400      # a host silent this long is gone, and its pages' addresses with it
READ_TIMEOUT_S = 20
URL_RE = re.compile(r"^https://[^\s\"'<>`\\]+$")

# runs on the peer under its own python3, stdlib only: the pins' addresses, never their comments or Saves
# keel writes `deployed` as the host's own clock with no offset, so each host turns its own into an epoch: two hosts'
# texts do not compare. A pin whose page moved to another doc keeps its address; it names no page of its own any more
PEER_READ = r"""
import datetime, json, os
from pathlib import Path
def epoch(v):
    try:
        return datetime.datetime.fromisoformat(v).timestamp()
    except (TypeError, ValueError):
        return 0
p = Path(os.environ.get("MEMO_SHEEP_STATE") or Path.home() / ".local/state/memo") / "sheep.json"
try:
    d = json.loads(p.read_text())
except FileNotFoundError:
    d = {}
print(json.dumps({k: {"url": v.get("url"), "space": v.get("space"), "deployed": epoch(v.get("deployed"))} for k, v in d.items()
                  if isinstance(v, dict) and (v.get("url") or v.get("space")) and not v.get("moved_to")}))
"""


def cache_path():
    root = os.environ.get("ASK_CACHE_DIR") or Path(os.environ.get("HOME") or Path.home()) / "Library/Caches/ask"
    return Path(root) / "doc-pages.json"


def read_cache():
    """{"tried_at", "hosts": {host: {"at", "pins"}}}; a missing or torn cache reads empty (the next poll rewrites it)."""
    try:
        d = json.loads(cache_path().read_text())
    except (OSError, ValueError):
        d = None
    hosts = d.get("hosts") if isinstance(d, dict) else None
    return {"tried_at": _num(d.get("tried_at")) if isinstance(d, dict) else 0,
            "hosts": {h: {"at": _num(r.get("at")), "pins": r["pins"]} for h, r in (hosts if isinstance(hosts, dict) else {}).items()
                      if isinstance(r, dict) and isinstance(r.get("pins"), dict)}}


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else 0


def peer_pins():
    """{host: {pin key: {"url", "space", "deployed"}}} as last read."""
    return {h: r["pins"] for h, r in read_cache()["hosts"].items()}


def _read(alias, timeout):
    """(pins, None) of one peer, or (None, why)."""
    import asklib
    out, why = asklib.peer_ssh(alias, [], PEER_READ, timeout=timeout)
    if out is None:
        return None, why
    try:
        pins = json.loads(out.strip().splitlines()[-1])   # the last line: a login's banner prints before it
    except (ValueError, IndexError):
        pins = None
    return (pins, None) if isinstance(pins, dict) else (None, "ssh %s: no pins in its answer" % alias)


def poll(deadline=None):
    """Read every peer's pins into the cache when due. Lines for the poll's log."""
    now, data = time.time(), read_cache()
    every = float(os.environ.get("HELM_DOC_PAGES_EVERY") or EVERY_S)
    if 0 <= now - data["tried_at"] < every:
        return []
    timeout = READ_TIMEOUT_S if deadline is None else min(READ_TIMEOUT_S, deadline - now - 30)
    if timeout < 5:
        return ["doc pages: no time left to read the peers"]
    import asklib
    peers = {} if os.environ.get("PLAN_NO_PEER") else asklib.peer_hosts()
    notes = []
    with ThreadPoolExecutor(max_workers=8) as pool:
        for host, (pins, why) in zip(sorted(peers), pool.map(lambda h: _read(peers[h], timeout), sorted(peers))):
            if pins is None:
                notes.append("doc pages: %s not read (%s)" % (host, why))
            else:
                data["hosts"][host] = {"at": now, "pins": pins}
    data["hosts"] = {h: r for h, r in data["hosts"].items() if now - r["at"] < KEEP_S}
    data["tried_at"] = now
    p = cache_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".%d.tmp" % os.getpid())
    with open(os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        json.dump(data, f, ensure_ascii=False)
    tmp.replace(p)
    return notes


class Pages:
    """The pages PINS (this host's, keel's pins()) and PEERS ({host: pins}) name, indexed for one render."""

    def __init__(self, pins, peers=None):
        self.exact, self.docs, urls = {}, {}, {}
        rows = [(k, v, d is pins) for d in [pins] + [(peers or {})[h] for h in sorted(peers or {})] if isinstance(d, dict)
                for k, v in d.items() if isinstance(k, str) and isinstance(v, dict)]
        for _, v, _ in rows:
            if _url(v) and v.get("space"):
                urls.setdefault(str(v["space"]), _url(v))
        for key, v, here in rows:
            # keel's Team twin of a page names its space and no address: another pin of that space has it
            url = _url(v) or urls.get(str(v.get("space") or ""))
            head, colon, rel = key.partition(":")
            repo, at, branch = head.partition("@")
            if not (url and colon and at) or v.get("moved_to"):
                continue
            row = {"url": url, "space": v.get("space"), "branch": branch, "here": here,
                   "deployed": _epoch(v.get("deployed"))}
            self.exact.setdefault(key, row)   # rows run this host first
            self.docs.setdefault((repo, _filed(rel)), []).append(row)

    def find(self, repo, branch, rel):
        if not (repo and branch and rel):
            return None
        own = self.exact.get("%s@%s:%s" % (repo, branch, rel))
        others = self.docs.get((repo, _filed(rel)))
        return own or (max(others, key=lambda r: r["deployed"]) if others else None)


def _filed(rel):
    """A dated doc's path as it was before it was filed (`docs/record/x-2026-10-19.md` → `docs/x-2026-10-19.md`): the
    one move a doc makes after its page is deployed. Any other folder is another doc, the same file name or not."""
    m = re.match(r"docs/record/([^/]*\d{4}-\d\d-\d\d[^/]*)$", str(rel))
    return "docs/" + m.group(1) if m else str(rel)


def _epoch(v):
    """A pin's deploy time: a peer's is an epoch already, this host's the text keel wrote on its own clock."""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    try:
        return dt.datetime.fromisoformat(v).timestamp()
    except (TypeError, ValueError):
        return 0.0


def _url(v):
    u = v.get("url")
    return u if isinstance(u, str) and URL_RE.match(u) else None
