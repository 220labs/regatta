"""ops_intake — extra intake sources (beacon sink, logbook, public twins), oldest-reconciled polling order,
`ops intake --check` (read-only reconcile age and unread check), and helm's records, which are no intake.

Moved out of bin/ops to keep it under quality's giant line.
"""

from concurrent.futures import Future, TimeoutError as FutureTimeout
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

RECONCILE_STALE_MULT = 2  # reconcile age past RECONCILE * N is flagged stale by `ops intake --check`
# helm's issues writer files a ship's, a step's and a job's record in the logbook (docs/queue-issues-2026-11-14.md):
# a record asks nobody anything, so it is no card and no classify row. The label alone is no proof: another repo may
# use the word `job` for its own bugs, so the issue holds the writer's marker too
RECORD_LABELS = ("ship", "step", "job", "jobs-day")
RECORD_MARKS = ("<!-- helm-issues ", "<!-- moves ")   # an issue's own (and a step's closing comment's), a job comment's
WRITERS = ("OWNER", "MEMBER", "COLLABORATOR")   # a stranger who types a marker hides nothing
RECORDS_KEPT = 2000  # the record numbers a repo's state remembers, the newest


def _machine_token(o: Any, left: float) -> str:
    """Only github.com's login can go to the core API. Leave other hosts to gh."""
    try:
        cp = subprocess.run(["gh", "auth", "token", "--hostname", "github.com"], env=o.child_env(),
                            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=min(10, left))
        return cp.stdout.strip() if cp.returncode == 0 else ""
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return ""


def _maybe_sink(common: Any, slug: str) -> bool:
    """Whether SLUG is beacon's `sink.repo`, or a config that is there but does not read leaves that open."""
    p = _beacon_config(common)
    try:
        d = json.loads(p.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return p.is_symlink()  # no beacon here, unless its link's target is gone
    except (OSError, ValueError, RecursionError):
        return True
    sink = (d.get("sink") or {}) if isinstance(d, dict) else None
    if not isinstance(sink, dict):
        return True
    repo = sink.get("repo")
    return repo is not None and (not isinstance(repo, str) or repo.count("/") != 1 or repo.lower() == slug.lower())


def repo_reader(o: Any, slug: str) -> Callable[..., List[dict]]:
    """One deadline per listing, including eligibility, authentication and every advertised page."""
    if os.environ.get("LIGHTHOUSE_OPS_GH") or os.environ.get("GH_HOST", "").lower() not in ("", "github.com"):
        return o.gh_lines
    try:
        from common import api_page
        if o.common.API != "https://api.github.com":
            return o.gh_lines
        if _maybe_sink(o.common, slug):
            return o.gh_lines  # strangers' words: the core's road would keep each page's body on disk
    except (ImportError, AttributeError):  # no core with conditional page reads
        return o.gh_lines
    tok = None

    def read(path: str, paginate: bool = True) -> List[dict]:
        end = time.monotonic() + o.GH_TIMEOUT
        number = 1
        result: Future = Future()

        # gh_lines' own words: a reason that differs from the last pass's writes a row, and which wait ends first is a race
        late = "gh took over %d s" % o.GH_TIMEOUT

        def remaining() -> float:
            left = end - time.monotonic()
            if left <= 0:
                raise o.Refused(late)
            return left

        def listing() -> List[dict]:
            nonlocal tok, number
            if tok is None:
                eligible = o.common._etag_dir() and o.common._etag_open("/repos/%s/" % slug)
                tok = _machine_token(o, remaining()) if eligible else ""
            if not tok:
                return o.gh_lines(path, paginate, timeout=remaining())
            rows: List[dict] = []
            url = "/" + path
            seen = set()
            while url:
                if url in seen:
                    raise o.Refused("GitHub repeated a page link")
                seen.add(url)
                status, page, link = api_page(url, tok=tok, timeout=remaining(), deadline=end)
                if status in (301, 302, 307, 308):  # a renamed repo: gh follows, and keeps nothing under the old name
                    return o.gh_lines(path, paginate, timeout=remaining())
                if not status:
                    remaining()  # the deadline's own refusal, where that is what cut the request
                if status != 200:
                    reason = page.get("message") if isinstance(page, dict) else None
                    why = "HTTP %d" % status if status else "no answer"
                    raise o.Refused("GitHub page %d: %s%s" % (number, why, ": " + str(reason)[:200] if reason else ""),
                                    status=status)
                if not isinstance(page, list) or not all(isinstance(row, dict) for row in page):
                    raise o.Refused("GitHub page %d: invalid list" % number)
                rows.extend(page)
                url = _next_page(o, url, link) if paginate else ""
                if paginate and not url and len(page) >= 100:
                    # A 304 may carry no Link, so a full last page cannot show that a further one has begun since.
                    return o.gh_lines(path, paginate, timeout=remaining())
                number += 1
            return rows

        def run() -> None:
            try:
                result.set_result(listing())
            except o.Refused as exc:
                result.set_exception(exc)
            except Exception as exc:  # noqa: BLE001  # cq: broad-except propagate worker failures without response text
                result.set_exception(o.Refused("GitHub page %d failed (%s)" % (number, type(exc).__name__)))

        # Neither filesystem lookups nor a slow response body have a socket timeout.
        threading.Thread(target=run, daemon=True).start()
        try:
            rows = result.result(timeout=remaining())
        except FutureTimeout:
            raise o.Refused(late) from None
        remaining()
        return rows

    return read


def _next_page(o: Any, url: str, link: str) -> str:
    """Keep the fenced slug even when GitHub spells the continuation with a numeric repository id."""
    token = r"[!#$%&'*+.^_`|~0-9A-Za-z-]+"
    param = r'\s*;\s*(' + token + r')(?:\s*=\s*("(?:[^"\\]|\\.)*"|' + token + r'))?'
    targets = []
    while link.strip():
        match = re.match(r'\s*<([^<>]+)>((?:' + param + r')*)\s*(?:,|$)', link)
        if not match:
            raise o.Refused("GitHub returned an invalid page link")
        relations = []
        for p in re.finditer(param, match[2]):
            if p[1].lower() == "rel":
                value = p[2] or ""
                if value.startswith('"'):
                    value = re.sub(r'\\(.)', r'\1', value[1:-1])
                relations.append(value.lower().split())
        if len(relations) > 1 or relations == [[]]:
            raise o.Refused("GitHub returned ambiguous page relations")
        if relations and "next" in relations[0]:
            targets.append(match[1])
        link = link[match.end():]
    if len(targets) > 1:
        raise o.Refused("GitHub returned ambiguous next page links")
    if not targets:
        return ""
    endpoint = url.partition("?")[0]
    target, _, query = targets[0].partition("?")
    target = target.removeprefix("https://api.github.com")
    if not query or (target != endpoint and not re.fullmatch(r"/repositories/[0-9]+/" + endpoint.split("/", 4)[4], target)):
        raise o.Refused("GitHub returned an invalid next page link")
    return endpoint + "?" + query


def is_record(labels: Any, body: Any) -> bool:
    """Whether an issue of LABELS (REST's rows or plain names) and BODY is a record: one of RECORD_LABELS, in any case,
    and the writer's marker."""
    names = [x.get("name") if isinstance(x, dict) else x for x in labels or []]
    return RECORD_MARKS[0] in str(body or "") and any(isinstance(n, str) and n.lower() in RECORD_LABELS for n in names)


def comment_issue(c: Dict[str, Any]) -> Optional[str]:
    """The number of the issue comment row C stands on, or None."""
    n = str(c.get("issue_url") or "").rstrip("/").rpartition("/")[2]
    return n if n.isdigit() else None


def dropped_row(
    base: Dict[str, Any], o: Dict[str, Any], state: Optional[str] = None, updated: Optional[int] = None
) -> Dict[str, Any]:
    """The row of card O, which leaves the open set though GitHub told no close of it: its metadata, kept."""
    kept = {k: o.get(k) for k in ("number", "kind", "label", "created", "author", "body_sha", "url")}
    return dict(base, event="dropped", state=state, updated=updated, **kept)


def says_record(c: Dict[str, Any]) -> bool:
    """Whether comment C is one the writer put on a record, by its marker: on a record opened since the issues' read, no
    number says so yet."""
    return c.get("author_association") in WRITERS and any(m in str(c.get("body") or "") for m in RECORD_MARKS)


def split_records(
    issues: List[Dict[str, Any]], comments: List[Dict[str, Any]], opened: Dict[str, Any], known: Any
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[str], List[Tuple[Dict[str, Any], Dict[str, Any]]]]:
    """(issues, comments, records, gone): one repo's read without helm's records. RECORDS is KNOWN, the numbers the
    repo's state remembers, with this read's: the writer comments on a record between the issues' read and the
    comments', and that comment is no row either. An issue read without its label or marker is a record no more. GONE holds each
    (issue, card) that was a card before its label came: it leaves OPENED here, and the caller says so."""
    records = {str(n) for n in known or () if str(n).isdigit()}
    keep, gone = [], []
    for i in issues:
        n = str(i.get("number"))
        if is_record(i.get("labels"), i.get("body")):
            records.add(n)
            if n in opened:
                gone.append((i, opened.pop(n)))
        else:
            records.discard(n)
            keep.append(i)
    cards = {*opened, *(str(i.get("number")) for i in keep)}   # no record: a comment there may quote a marker
    comments = [c for c in comments if comment_issue(c) not in records and (comment_issue(c) in cards or not says_record(c))]
    return keep, comments, sorted(records, key=int)[-RECORDS_KEPT:], gone


def _beacon_config(common: Any) -> Path:
    return Path(os.environ.get("BEACON_CONFIG") or common.CONFIG / "beacon" / "config.json").expanduser()


def beacon_sink(common: Any) -> Optional[str]:
    """beacon's `sink.repo` (owner/name) from its config (bin/beacon's path: $BEACON_CONFIG, else the config
    dir's beacon/config.json), or None: read for the slug alone, never validated here."""
    p = _beacon_config(common)
    try:
        d = json.loads(p.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, UnicodeDecodeError):
        return None
    r = (d.get("sink") or {}).get("repo") if isinstance(d, dict) and isinstance(d.get("sink"), dict) else None
    return r if isinstance(r, str) and r.count("/") == 1 else None


def twin_slug(repo_dir: Path, repo_slug_fn: Callable[[str], Optional[str]]) -> Optional[str]:
    """GitHub `owner/name` from `<repo_dir>/.helloworld/remote`, or None when absent, linked, or not GitHub."""
    hw = Path(repo_dir) / ".helloworld"
    remote = hw / "remote"
    try:
        if hw.is_symlink() or remote.is_symlink() or not remote.is_file():
            return None
        lines = remote.read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeDecodeError):
        return None
    line = next((ln.strip() for ln in lines if ln.strip() and not ln.strip().startswith("#")), "")
    slug = repo_slug_fn(line)
    return slug if isinstance(slug, str) and slug.count("/") == 1 else None


def repo_confidential(key: str, reg: Dict[str, Any], common: Any) -> bool:
    """True when any confidential scope in `reg` lists `key` (every scope checked, regardless of yard)."""
    for name, sc in sorted(((reg or {}).get("scopes") or {}).items()):
        if isinstance(sc, dict) and sc.get("confidential") is True:
            if common.scope_of_repo(key, reg={"scopes": {name: sc}, "repos": reg.get("repos")})[0]:
                return True
    return False


def _reserved_low(repos: Dict[str, Any], keys: bool = True) -> Set[str]:
    """Lowercased `github` slugs of `repos` and, with `keys`, its keys: what a twin may never be spelled like. The
    sink and the logbook are held to the slugs alone (`keys=False`)."""
    have = {
        e.get("github", "").lower()
        for e in (repos or {}).values()
        if isinstance(e, dict) and isinstance(e.get("github"), str)
    }
    return have | ({k.lower() for k in (repos or {}) if isinstance(k, str)} if keys else set())


def twin_repos(
    repos: Dict[str, Any],
    common: Any,
    repo_fenced_fn: Optional[Callable[[str, Dict[str, Any], str], Optional[str]]] = None,
    reg: Optional[Dict[str, Any]] = None,
    host: Optional[str] = None,
) -> Dict[str, Tuple[str, str]]:
    """{slug: (slug, 'other')} for each non-confidential registry repo's `.helloworld/remote` public twin.
    Read-only polling only: never passed to classify or land writes. `twin_sources()` says which rules apply."""
    return {slug: (slug, "other") for slug in twin_sources(repos, common, repo_fenced_fn, reg=reg, host=host)}


def twin_sources(
    repos: Dict[str, Any],
    common: Any,
    repo_fenced_fn: Optional[Callable[[str, Dict[str, Any], str], Optional[str]]] = None,
    reg: Optional[Dict[str, Any]] = None,
    host: Optional[str] = None,
) -> Dict[str, str]:
    """{twin slug: the registry key whose clone names it} for the twins `twin_repos()` polls. Skips repos in any
    confidential scope (regardless of yard) before their clone is read, fails closed on a torn registry when
    `reg` is None, and skips slugs matching any registry key, registry `github` slug, beacon's sink, or
    `helm/logbook-repo`."""
    if not repos:
        return {}
    if reg is None:
        reg, torn = common.read_registry()
        if torn:
            return {}
        reg = reg or {}
    seen = _reserved_low(repos)
    log = (common.config_lines("helm/logbook-repo") or [None])[0]
    for slug in (beacon_sink(common), log):
        if isinstance(slug, str) and slug.count("/") == 1:
            seen.add(slug.lower())
    h = host if host is not None else common.host_name()
    out: Dict[str, str] = {}
    for key in sorted(repos):
        if not isinstance(key, str) or not key or os.path.isabs(key) or ".." in Path(key).parts:
            continue
        if repo_confidential(key, reg, common):
            continue
        if repo_fenced_fn is not None and repo_fenced_fn(key, reg, h):
            continue
        slug = twin_slug(common.PROJECTS / key, common.repo_slug)
        if slug and slug.lower() not in seen:
            out[slug] = key
            seen.add(slug.lower())
    return out


def twin_listing_holds(
    slug: str,
    entry: Any,
    repos: Dict[str, Any],
    common: Any,
    repo_fenced_fn: Optional[Callable[[str, Dict[str, Any], str], Optional[str]]] = None,
    reg: Optional[Dict[str, Any]] = None,
    host: Optional[str] = None,
    now: float = 0,
    window: float = 0,
) -> bool:
    """True while a twin this pass did not list keeps its cursor and open set: its `twins_listed` entry
    (`{"at": <ts>, "from": <registry key>}`) is younger than `window`, its source key is still a registry repo,
    neither confidential nor fenced here, and its slug is no registry key or `github` slug. Judged from the entry
    and the registry alone: no clone is read, so a repo turned confidential is never opened to drop its twin."""
    if not isinstance(entry, dict):
        return False
    at, src = entry.get("at"), entry.get("from")
    if not isinstance(at, (int, float)) or isinstance(at, bool) or now - at >= window:
        return False
    if not isinstance(src, str) or src not in (repos or {}):
        return False
    if not isinstance(slug, str) or slug.lower() in _reserved_low(repos or {}):
        return False
    if repo_confidential(src, reg or {}, common):
        return False
    h = host if host is not None else common.host_name()
    return not (repo_fenced_fn is not None and repo_fenced_fn(src, reg or {}, h))


def is_public_twin(
    repo: Optional[str],
    slug: Optional[str],
    repos: Dict[str, Any],
    common: Any,
    repo_fenced_fn: Optional[Callable[[str, Dict[str, Any], str], Optional[str]]] = None,
    reg: Optional[Dict[str, Any]] = None,
    host: Optional[str] = None,
) -> bool:
    """True when `slug` (the repo a write goes to) or `repo` is a public twin: a `twin_of` registry entry or
    any registry repo's `.helloworld/remote` slug, read from its clone under this host's PROJECTS (a
    repo with no clone here protects its twin only as a `twin_of` entry). Read-only polling only: classify and land must never label,
    unlabel, comment on, or close its issues. The set is wider than `twin_repos()`, which polls: a twin whose
    repo is confidential or fenced, or whose slug is spelled like a registry key, is never polled and still
    never written. `beacon_sink`, `helm/logbook-repo` and the `github` slugs of non-`twin_of` entries are
    never twins. With `slug` given it decides (with a `twin_of` `repo`); `repo` alone decides only without one.
    A clone `repo_fenced_fn` fences on `host` (a confidential scope off its yard) is never opened: that scope's
    twins are protected there only as `twin_of` entries, and on its yard by their clones."""
    if reg is None:
        reg, torn = common.read_registry()
        if torn:
            return True
        reg = reg or {}
    repos_d = repos if isinstance(repos, dict) else {}
    twin_of = {k: e for k, e in repos_d.items() if isinstance(k, str) and isinstance(e, dict) and e.get("twin_of")}
    twin_of_keys = {k.lower() for k in twin_of}
    if isinstance(repo, str) and repo.lower() in twin_of_keys:
        return True
    owned = {
        e["github"].lower()
        for k, e in repos_d.items()
        if k not in twin_of and isinstance(e, dict) and isinstance(e.get("github"), str)
    }
    log = (common.config_lines("helm/logbook-repo") or [None])[0]
    for special in (beacon_sink(common), log):
        if isinstance(special, str) and special.count("/") == 1:
            owned.add(special.lower())
    protected = {k for k in twin_of_keys if "/" in k}
    protected |= {
        e["github"].lower() for e in twin_of.values() if isinstance(e.get("github"), str) and "/" in e["github"]
    }
    h = host if host is not None else common.host_name()
    for key in sorted(repos_d):
        if not isinstance(key, str) or not key or os.path.isabs(key) or ".." in Path(key).parts:
            continue
        if repo_fenced_fn is not None and repo_fenced_fn(key, reg, h):
            continue
        found = twin_slug(common.PROJECTS / key, common.repo_slug)
        if found and found.lower() not in owned:
            protected.add(found.lower())
    name = slug if isinstance(slug, str) and slug else repo
    return isinstance(name, str) and name.lower() in protected


def extra_repos(
    repos: Dict[str, Any],
    common: Any,
    repo_fenced_fn: Optional[Callable[[str, Dict[str, Any], str], Optional[str]]] = None,
    reg: Optional[Dict[str, Any]] = None,
    host: Optional[str] = None,
    include_twins: bool = True,
) -> Dict[str, Tuple[str, str]]:
    """{key: (slug, default kind)} for intake sources beside the registry: `helm/logbook-repo` (bugs, stalls,
    alarms), beacon's `sink.repo` (contacts only, so an issue there with no kind label is a contact), and when
    `include_twins` is True each non-confidential registry repo's `.helloworld/remote` public twin (kind `other`,
    read-only polling). None repeats a registry `github` slug, and no twin is spelled like a registry key. The sink
    and the logbook may be: an extra then wins its key wherever both are read, so an alarm source never goes unread."""
    out: Dict[str, Tuple[str, str]] = {}
    seen = _reserved_low(repos or {}, keys=False)
    log = (common.config_lines("helm/logbook-repo") or [None])[0]
    # the sink first: a slug it shares with the logbook or a twin stays a contact (strangers' words never reach a model)
    for slug, kind in ((beacon_sink(common), "contact"), (log, "other")):
        if isinstance(slug, str) and slug.count("/") == 1 and slug.lower() not in seen:
            out[slug] = (slug, kind)
            seen.add(slug.lower())
    if include_twins:
        for key, val in twin_repos(repos or {}, common, repo_fenced_fn=repo_fenced_fn, reg=reg, host=host).items():
            if key.lower() not in seen:
                out[key] = val
                seen.add(key.lower())
    return out


def fenced_skips(
    fenced: Dict[str, Set[str]], before: Set[str], base: Dict[str, Any]
) -> Tuple[List[Dict[str, Any]], str]:
    """(rows, words) for FENCED, {scope: its repos' registry keys}, none of them read: a skip row for each scope not in
    BEFORE with sorted unique `repos`, and the summary's `scope (repos)` for all."""
    rows = []
    for scope in sorted(set(fenced) - before):
        rows.append(dict(base, scope=scope, skipped="fenced", repos=sorted(set(fenced[scope]))))
    return rows, ", ".join("%s (%s)" % (s, ", ".join(sorted(set(k)))) for s, k in sorted(fenced.items()))


def poll_order_key(key: str, st_repos: Optional[Dict[str, Any]]) -> Tuple[int, float, str]:
    """Order key for submitting per-repo reads: never-read first, then oldest `reconciled` ascending, then key."""
    rs = st_repos.get(key) if isinstance(st_repos, dict) else None
    rec = rs.get("reconciled") if isinstance(rs, dict) else None
    if isinstance(rec, (int, float)) and not isinstance(rec, bool):
        return (1, float(rec), key)
    return (0, 0.0, key)


def fmt_age(age_s: int) -> str:
    """Human-readable reconcile age: days when >= 1 d, hours >= 2 h, else minutes."""
    s = max(0, int(age_s))
    if s >= 86400:
        return "%.1f d" % (s / 86400.0)
    m = s // 60
    return "%d min" % m if m < 120 else "%d h" % (m // 60)


def open_items(o: Any, now: Optional[float] = None) -> Tuple[List[Dict[str, Any]], Optional[str]]:
    """(cards, why) — the open issues of intake-state.json, each judged against the registry as it reads now: a
    torn registry gives none (the fence trap), a repo of a confidential scope is dropped."""
    reg, torn = o.common.read_registry()
    if torn:
        return [], "the registry cannot be read: no intake cards (a torn registry is no fence)"
    reg = reg or {}
    path = o.intake_state_file()
    try:
        st = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return [], "no intake yet at %s (the desk's job writes it: `ops ingest`)" % path
    except (OSError, ValueError, UnicodeDecodeError) as e:
        return [], "%s unreadable (%s)" % (path, type(e).__name__)
    host = o.common.host_name()
    repos = reg.get("repos") if isinstance(reg.get("repos"), dict) else {}
    extras = o.extra_repos(repos, reg=reg, host=host)
    out: List[Dict[str, Any]] = []
    for key, rs in sorted(((st.get("repos") or {}) if isinstance(st, dict) else {}).items()):
        if (key not in repos and key not in extras) or not isinstance(rs, dict):
            continue
        if key not in extras:
            name, _ = o.common.scope_of_repo(key, reg=reg)
            if repo_confidential(key, reg, o.common):
                continue   # its cards stand in its own folder (ops_scopes), wherever its yard is
            slug = (repos.get(key) or {}).get("github")
            if not isinstance(slug, str) or "/" not in slug:
                continue
        else:
            name, slug = None, extras[key][0]
        for n, item in sorted((rs.get("open") or {}).items(), key=lambda kv: int(kv[0]) if kv[0].isdigit() else 0):
            if isinstance(item, dict):
                out.append({
                    "repo": key, "slug": slug, "number": item.get("number"), "kind": item.get("kind") or "other",
                    "label": item.get("label"), "created": item.get("created"), "author": item.get("author"),
                    "url": item.get("url"), "scope": name,
                })
    order = {k: i for i, k in enumerate(o.KINDS + ("other",))}
    out.sort(key=lambda c: (order.get(c["kind"], 9), c["repo"], c["number"] or 0))
    return out, None


def intake_check(
    o: Any,
    now: Optional[float] = None,
    stale_mult: float = RECONCILE_STALE_MULT,
) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """Read-only check of intake-state.json: per-repo reconcile age for every active (unfenced) intake source,
    flagging repos whose reconcile age passes RECONCILE * stale_mult as stale and repos with `since: None` as
    unread, unless the last pass read them and found nothing (`empty`, which fails nothing). Fails closed on a torn registry and omits confidential scopes."""
    now = time.time() if now is None else now
    reg, torn = o.common.read_registry()
    if torn:
        return None, "the registry cannot be read: cannot check intake (a torn registry is no fence)"
    reg = reg or {}
    path = o.intake_state_file()
    try:
        st = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None, "no intake yet at %s (the desk's job writes it: `ops ingest`)" % path
    except (OSError, ValueError, UnicodeDecodeError) as e:
        return None, "%s unreadable (%s)" % (path, type(e).__name__)
    if not isinstance(st, dict):
        return None, "%s unreadable (not a JSON object)" % path
    host = o.common.host_name()
    repos = reg.get("repos") if isinstance(reg.get("repos"), dict) else {}
    sources: Dict[str, str] = {}
    for key, entry in sorted(repos.items()):
        slug = entry.get("github") if isinstance(entry, dict) else None
        if not isinstance(slug, str) or "/" not in slug:
            continue
        if repo_confidential(key, reg, o.common):
            continue
        sources[key] = slug
    for key, (slug, _) in sorted(o.extra_repos(repos, reg=reg, host=host).items()):
        sources[key] = slug
    st_repos = st.get("repos") if isinstance(st.get("repos"), dict) else {}
    threshold = int(o.RECONCILE * stale_mult)
    rows: List[Dict[str, Any]] = []
    for key in sorted(sources, key=lambda k: poll_order_key(k, st_repos)):
        rs = st_repos.get(key) if isinstance(st_repos.get(key), dict) else {}
        since = rs.get("since") if isinstance(rs.get("since"), str) and rs.get("since") else None
        rec = rs.get("reconciled")
        has_rec = isinstance(rec, (int, float)) and not isinstance(rec, bool)
        reconciled = int(rec) if has_rec else None
        age_s = max(0, int(now - rec)) if has_rec else None
        # read but empty: a read that finds no issue leaves no cursor, so `since` alone never says unread
        empty = since is None and has_rec and not rs.get("skip")
        unread = since is None and not empty
        stale = (age_s > threshold) if age_s is not None else (not unread)
        item: Dict[str, Any] = {
            "repo": key,
            "slug": sources[key],
            "since": since,
            "reconciled": reconciled,
            "age_s": age_s,
            "stale": stale,
            "unread": unread,
            "empty": empty,
        }
        if isinstance(rs.get("skip"), str) and rs["skip"]:
            item["skip"] = rs["skip"]
        rows.append(item)
    stale_list = [r["repo"] for r in rows if r["stale"]]
    unread_list = [r["repo"] for r in rows if r["unread"]]
    return {
        "as_of": int(now),
        "reconcile_s": o.RECONCILE,
        "stale_after_s": threshold,
        "repos": rows,
        "stale": stale_list,
        "unread": unread_list,
        "ok": not (stale_list or unread_list),
        "why": None,
    }, None


def item_fields(item: Dict[str, Any]) -> Dict[str, Any]:
    """{field name: value} of an item's single-select, number, date and iteration fields: no text field, which
    may carry anything (an issue's title is one)."""
    out: Dict[str, Any] = {}
    for v in ((item.get("fieldValues") or {}).get("nodes") or []):
        if not isinstance(v, dict) or not isinstance(v.get("field"), dict) or not v["field"].get("name"):
            continue
        val = next((v[k] for k in ("name", "number", "date", "title") if k in v), None)
        if val is not None:
            out[v["field"]["name"]] = val
    return out


def cmd_intake(o: Any, a: Any) -> int:
    if getattr(a, "check", False):
        return cmd_intake_check(o, a)
    cards, why = o.open_items()
    if a.json:
        sig = hashlib.sha256(json.dumps([[c[k] for k in ("repo", "number", "kind", "label")] for c in cards]).encode()).hexdigest()[:16]
        print(json.dumps({"open": cards, "why": why, "sig": sig}, sort_keys=True))
        return 0
    if why:
        print("ops intake: %s" % why, file=sys.stderr)
    for c in cards:
        print("%-8s %s#%s  %s, %s ago" % (c["kind"], c["repo"], c["number"], c.get("author") or "?",
                                         o.ago(time.time() - c["created"]) if o.num(c.get("created")) else "?"))
    if not cards and not why:
        print("ops intake: no open issue in the fleet's intake")
    return 0


def cmd_intake_check(o: Any, a: Any) -> int:
    """`ops intake --check [--json]`: exit 0 when every active repo is read and fresh, 1 when any is stale or
    unread, 3 when the registry or intake state cannot be read."""
    report, why = intake_check(o, stale_mult=getattr(o, "RECONCILE_STALE_MULT", RECONCILE_STALE_MULT))
    if why or report is None:
        if a.json:
            print(json.dumps({"ok": False, "why": why, "repos": [], "stale": [], "unread": []}, sort_keys=True))
        else:
            print("ops intake: %s" % why, file=sys.stderr)
        return 3
    if a.json:
        print(json.dumps(report, sort_keys=True))
        return 0 if report["ok"] else 1
    flagged = [r for r in report["repos"] if r["stale"] or r["unread"]]
    if not flagged:
        ages = [r["age_s"] for r in report["repos"] if r["age_s"] is not None]
        if ages:
            print("ops intake --check: ok (%d repos, max reconcile age %s)" % (len(report["repos"]), fmt_age(max(ages))))
        else:
            print("ops intake --check: ok (%d repos)" % len(report["repos"]))
        return 0
    for r in flagged:
        tags = ",".join(t for t, on in (("unread", r["unread"]), ("stale", r["stale"])) if on)
        name = r["repo"] if r["slug"] == r["repo"] else "%s (%s)" % (r["repo"], r["slug"])
        age = "reconciled never" if r["age_s"] is None else "reconciled %s ago" % fmt_age(r["age_s"])
        bits = ["%-12s %s  %s" % (tags, name, age)]
        if r["unread"]:
            bits.append("since: None")
        if r.get("skip"):
            bits.append("(%s)" % r["skip"])
        print("  ".join(bits))
    return 1


def pending_rows(o: Any, cst: Dict[str, Any], st: Dict[str, Any]) -> Tuple[Dict[str, Any], int]:
    """({key: {row, tries}}, offset): the state's queue with the open issue rows intake.jsonl gained past its offset
    merged in (the last row per issue; a new body or label starts its tries again), less what is classified at that
    body and label, and what intake-state.json no longer holds open. An issue over a pass's CLASSIFY_MAX stays queued."""
    path = o.intake_file()
    off = cst.get("offset") or 0
    chunk = b""
    try:
        if path.stat().st_size < off:
            off = 0   # the file was replaced or cut: read it again, `done` keeps what was classified
        with open(path, "rb") as fh:
            fh.seek(off)
            chunk = fh.read()
    except FileNotFoundError:
        off = 0
    end = chunk.rfind(b"\n") + 1   # a torn last line waits for the next pass
    queue = {k: q for k, q in (cst.get("pending") or {}).items() if isinstance(q, dict) and isinstance(q.get("row"), dict)}
    for line in chunk[:end].splitlines():
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if not isinstance(r, dict) or r.get("event") not in ("seen", "opened", "reopened", "edited") \
                or r.get("state") != "open" or not r.get("repo") or not isinstance(r.get("number"), int):
            continue
        key = "%s#%d" % (r["repo"], r["number"])
        old = (queue.get(key) or {}).get("row") or {}
        same = (old.get("body_sha"), old.get("label")) == (r.get("body_sha"), r.get("label"))
        q = queue.get(key) if same else None
        # `held` (judged under that label once) stays with the same words: the label's own row asks for no second reading
        queue[key] = dict({"row": r, "tries": q["tries"] if q else 0}, **{"held": True} if q and q.get("held") else {})
    done, aside = cst.get("done") or {}, cst.get("aside") or {}   # `aside`: what a held bug was judged at, while it is held
    out = {}
    for key, q in queue.items():
        r = q["row"]
        card = (((st.get("repos") or {}).get(r.get("repo")) or {}).get("open") or {}).get(str(r.get("number")))
        if card is None or card.get("latent"):
            continue   # closed or dropped since, or latent: live again, its row brings it back
        if [r.get("body_sha"), r.get("label")] in (done.get(key), aside.get(key) if card.get("held") else None):
            continue
        out[key] = q
    return out, off + end
