"""store_release — nightly store releases for helloworld: config parsing, public store API reads,
semver comparison, GitHub Actions workflow dispatch, bounded waiting and store read-back.

Publishing runs in the public twin's CI by Trusted Publishing (OIDC), never from a token on a Mac.
Stdlib only, Python 3.9+.
"""
from __future__ import annotations

from http.client import HTTPException
import json
import os
import re
import subprocess
import time
from typing import Any, Callable
import urllib.error
import urllib.parse
import urllib.request

STORES = ("vscode-marketplace", "open-vsx")
MARKETPLACE_API = "https://marketplace.visualstudio.com/_apis/public/gallery/extensionquery"
OPENVSX_API = "https://open-vsx.org/api"
HTTP_TIMEOUT = 20
# IncludeVersions (0x1) | IncludeVersionProperties (0x10) | ExcludeNonValidated (0x20) | IncludeLatestVersionOnly (0x200)
MARKETPLACE_FLAGS = 0x1 | 0x10 | 0x20 | 0x200
MAX_BODY_BYTES = 4 * 1024 * 1024
MAX_ERR_BYTES = 65536

WORKFLOW_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*\.ya?ml$")
MP_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*\.[A-Za-z0-9][A-Za-z0-9_-]*$")
OVSX_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*/[A-Za-z0-9][A-Za-z0-9._-]*$")
SEMVER_RE = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?$")
HEX_SHA_RE = re.compile(r"^[0-9a-fA-F]{40}(?:[0-9a-fA-F]{24})?$")
PRERELEASE_KEY = "Microsoft.VisualStudio.Code.PreRelease"


def marketplace_api_url() -> str:
    return os.environ.get("HELLOWORLD_MARKETPLACE_API") or MARKETPLACE_API


def openvsx_api_base() -> str:
    return (os.environ.get("HELLOWORLD_OPENVSX_API") or OPENVSX_API).rstrip("/")


def validate_version_path(path: str, where: str, confs: tuple[str, ...]) -> str | None:
    """Return a refusal message when `path` is not a clean repo-relative file path, else None."""
    if not path or path.startswith("/") or any(c.isspace() or ord(c) < 32 for c in path):
        return f"{where}: release-version {path!r} is not a repo-relative path"
    parts = path.split("/")
    if any(p in ("", ".", "..") for p in parts):
        return f"{where}: release-version {path!r} is not a clean repo-relative path"
    if any(path == c or path.startswith(c + "/") for c in confs):
        return f"{where}: release-version {path!r} names a gate file, never published on the twin"
    return None


def parse_release_line(value: str, where: str) -> tuple[dict[str, str] | None, str | None]:
    """Parse `<workflow> <store>:<id>` into a release dict or return an error message."""
    parts = value.split()
    if len(parts) != 2:
        return None, f"{where}: release {value!r} is not `<workflow> <store>:<id>`"
    workflow, target = parts
    if not WORKFLOW_RE.fullmatch(workflow):
        return None, f"{where}: release workflow {workflow!r} is not a workflow file name (*.yml or *.yaml)"
    store, sep, ext_id = target.partition(":")
    if not sep or store not in STORES:
        return None, f"{where}: release target {target!r} must use one of {', '.join(STORES)}"
    if store == "vscode-marketplace":
        if not MP_ID_RE.fullmatch(ext_id):
            return None, f"{where}: vscode-marketplace id {ext_id!r} is not `<publisher>.<name>`"
    else:
        ns, _, name = ext_id.partition("/")
        if not OVSX_ID_RE.fullmatch(ext_id) or ns in (".", "..") or name in (".", ".."):
            return None, f"{where}: open-vsx id {ext_id!r} is not `<namespace>/<name>`"
    return {"workflow": workflow, "store": store, "id": ext_id}, None


def parse_semver(text: str) -> tuple[int, int, int, tuple[tuple[int, int | str], ...]] | None:
    """Parse SemVer 2.0 `MAJOR.MINOR.PATCH[-prerelease][+build]` for ordering, or None."""
    m = SEMVER_RE.fullmatch(text.strip())
    if not m:
        return None
    pre_raw = m.group(4)
    pre: list[tuple[int, int | str]] = []
    if pre_raw is not None:
        for seg in pre_raw.split("."):
            if not seg:
                return None
            if seg.isdigit():
                if len(seg) > 1 and seg.startswith("0"):
                    return None
                pre.append((0, int(seg)))
            else:
                pre.append((1, seg))
    return int(m.group(1)), int(m.group(2)), int(m.group(3)), tuple(pre)


def compare_versions(left: str, right: str) -> int | None:
    """-1 if left < right, 0 if equal, 1 if left > right; None if either is not valid semver."""
    a, b = parse_semver(left), parse_semver(right)
    if a is None or b is None:
        return None
    if a[:3] != b[:3]:
        return -1 if a[:3] < b[:3] else 1
    pa, pb = a[3], b[3]
    if pa == pb:
        return 0
    if not pa:
        return 1
    if not pb:
        return -1
    return -1 if pa < pb else 1


def read_version_json(raw: bytes, label: str) -> tuple[str | None, str | None]:
    """Read and validate the top-level `version` string from a JSON file's bytes."""
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError) as e:
        return None, f"{label} is not valid UTF-8 JSON ({e})"
    if not isinstance(data, dict):
        return None, f"{label} is not a JSON object"
    ver = data.get("version")
    if not isinstance(ver, str) or parse_semver(ver) is None:
        return None, f"{label} has no valid semver `version` ({ver!r})"
    return ver.strip(), None


def _http_json(url: str, headers: dict[str, str], body: bytes | None = None) -> tuple[int, Any, str | None]:
    """Perform GET (body=None) or POST (body bytes) and parse JSON response."""
    req = urllib.request.Request(url, data=body, headers=headers, method="POST" if body is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as resp:
            status = getattr(resp, "status", 200)
            raw = resp.read(MAX_BODY_BYTES + 1)
    except urllib.error.HTTPError as e:
        try:
            err_raw = e.read(MAX_ERR_BYTES)
            parsed = json.loads(err_raw.decode("utf-8")) if err_raw else None
        except (OSError, HTTPException, UnicodeDecodeError, ValueError, RecursionError):
            parsed = None
        return e.code, parsed, f"HTTP {e.code}"
    except (urllib.error.URLError, OSError, HTTPException) as e:
        reason = getattr(e, "reason", e)
        return 0, None, str(reason) or type(e).__name__
    if len(raw) > MAX_BODY_BYTES:
        return status, None, "response too large"
    try:
        return status, json.loads(raw.decode("utf-8")), None
    except (UnicodeDecodeError, ValueError, RecursionError) as e:
        return status, None, f"invalid JSON: {e}"


def _is_prerelease_entry(entry: dict[str, Any]) -> bool:
    props = entry.get("properties")
    if not isinstance(props, list):
        return False
    for prop in props:
        if isinstance(prop, dict) and str(prop.get("key") or "") == PRERELEASE_KEY:
            if str(prop.get("value") or "").lower() == "true":
                return True
    return False


def _pick_marketplace_version(versions: list[Any]) -> tuple[str, str | None, str | None]:
    if not versions:
        return "absent", None, None
    best: str | None = None
    saw_prerelease = False
    for item in versions:
        if not isinstance(item, dict):
            return "unreadable", None, "gallery version entry is not an object"
        ver = item.get("version")
        if not isinstance(ver, str) or parse_semver(ver) is None:
            return "unreadable", None, f"gallery version {ver!r} is not valid semver"
        if _is_prerelease_entry(item):
            saw_prerelease = True
            continue
        ver = ver.strip()
        if best is None or (compare_versions(best, ver) or 0) < 0:
            best = ver
    if best is None:
        # The query asks for the latest version only (0x200), so a pre-release latest hides any stable one: never
        # read that as absent (which a night acts on as older), but as unreadable, which it waits on and holds.
        if saw_prerelease:
            return "unreadable", None, "the latest version is a pre-release; a latest-only answer hides any stable one"
        return "unreadable", None, "no usable gallery version"
    return "ok", best, None


def read_marketplace(ext_id: str) -> tuple[str, str | None, str | None]:
    """Query VS Code Marketplace gallery extensionquery for `<publisher>.<name>`."""
    payload = json.dumps({
        "filters": [{"criteria": [{"filterType": 7, "value": ext_id}], "pageNumber": 1, "pageSize": 1}],
        "assetTypes": [],
        "flags": MARKETPLACE_FLAGS,
    }).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json;api-version=3.0-preview.1",
        "User-Agent": "helloworld (stdlib)",
    }
    status, data, err = _http_json(marketplace_api_url(), headers, body=payload)
    if status != 200 or err or not isinstance(data, dict):
        return "unreadable", None, err or f"HTTP {status}"
    results = data.get("results")
    if not isinstance(results, list) or not results or not isinstance(results[0], dict):
        return "unreadable", None, "unexpected gallery response (no results)"
    exts = results[0].get("extensions")
    if not isinstance(exts, list):
        return "unreadable", None, "unexpected gallery response (no extensions list)"
    if not exts:
        return "absent", None, None
    matched = None
    for ext in exts:
        if not isinstance(ext, dict):
            continue
        pub = ext.get("publisher")
        pub_name = pub.get("publisherName") if isinstance(pub, dict) else ""
        ext_name = ext.get("extensionName") or ""
        if f"{pub_name}.{ext_name}".lower() == ext_id.lower():
            matched = ext
            break
    if matched is None:
        return "unreadable", None, f"gallery returned no entry matching {ext_id}"
    versions = matched.get("versions")
    if not isinstance(versions, list):
        return "unreadable", None, "gallery entry has no versions list"
    return _pick_marketplace_version(versions)


def read_openvsx(ext_id: str) -> tuple[str, str | None, str | None]:
    """Query Open VSX `/api/<namespace>/<name>` for the latest published version."""
    ns, _, name = ext_id.partition("/")
    url = f"{openvsx_api_base()}/{urllib.parse.quote(ns, safe='')}/{urllib.parse.quote(name, safe='')}"
    headers = {"Accept": "application/json", "User-Agent": "helloworld (stdlib)"}
    status, data, err = _http_json(url, headers)
    if status == 404:
        if isinstance(data, dict) and isinstance(data.get("error"), str) and "not found" in data["error"].lower():
            return "absent", None, None
        return "unreadable", None, "HTTP 404 (not an Open VSX not-found response)"
    if status != 200 or err or not isinstance(data, dict):
        return "unreadable", None, err or f"HTTP {status}"
    if data.get("error"):
        return "unreadable", None, str(data["error"])[:200]
    got_ns, got_name = data.get("namespace"), data.get("name")
    if got_ns is not None and str(got_ns).lower() != ns.lower():
        return "unreadable", None, f"Open VSX returned namespace {got_ns!r}, expected {ns!r}"
    if got_name is not None and str(got_name).lower() != name.lower():
        return "unreadable", None, f"Open VSX returned extension {got_name!r}, expected {name!r}"
    if data.get("preRelease") is True:
        # `/api/<ns>/<name>` answers the latest version; a pre-release there says nothing of a stable one.
        return "unreadable", None, "the latest version is a pre-release; it hides any stable one"
    ver = data.get("version")
    if not isinstance(ver, str) or parse_semver(ver) is None:
        return "unreadable", None, f"Open VSX version {ver!r} is not valid semver"
    return "ok", ver.strip(), None


def read_store(store: str, ext_id: str) -> tuple[str, str | None, str | None]:
    """Return `(status, version, err)` where status is 'ok', 'absent' or 'unreadable'."""
    if store == "vscode-marketplace":
        return read_marketplace(ext_id)
    if store == "open-vsx":
        return read_openvsx(ext_id)
    return "unreadable", None, f"unknown store {store!r}"


def _label(rel: dict[str, str]) -> str:
    return f"{rel['store']}:{rel['id']} ({rel['workflow']})"


def dry_run_releases(
    slug: str,
    mode: str,
    conf: dict[str, Any],
    origin_version: tuple[str | None, str | None],
    twin_version: str | None = None,
) -> int:
    """Print planned store releases for `--dry-run`, starting nothing. Returns 0 or 1 on bad version config."""
    rel_path = conf.get("release_version")
    releases = conf.get("releases") or []
    if not rel_path and not releases:
        return 0
    target_ver, ver_err = origin_version
    if ver_err or not target_ver:
        print(f"  release-version: {rel_path} — {ver_err or 'unreadable'}")
        return 1
    extra = f"; twin main at {twin_version}" if twin_version and twin_version != target_ver else ""
    print(f"  release target: {target_ver} (from {rel_path}{extra})")
    if not releases:
        print("  releases: none configured")
        return 0
    if mode != "on-green":
        print(f"  releases: mode {mode} starts none (runs only under mode on-green)")
        return 0
    for rel in releases:
        lbl, wf = _label(rel), rel["workflow"]
        st, ver, err = read_store(rel["store"], rel["id"])
        if st == "unreadable":
            print(f"  release {lbl}: store unreadable ({err}) — a real night waits and holds")
        elif st == "absent":
            print(f"  release {lbl}: would run {wf} on {slug} main (not on store yet -> {target_ver})")
        else:
            cmp = compare_versions(ver or "", target_ver)
            if cmp is None:
                print(f"  release {lbl}: store version {ver!r} unreadable — a real night waits and holds")
            elif cmp < 0:
                print(f"  release {lbl}: would run {wf} on {slug} main (store {ver} < {target_ver})")
            elif cmp == 0:
                print(f"  release {lbl}: up to date ({ver}); would skip")
            else:
                print(f"  release {lbl}: store is ahead ({ver} > {target_ver}); would skip")
    return 0


def read_twin_main_sha(
    repo: Any,
    remote: str,
    git_fn: Callable[..., Any],
) -> tuple[str | None, str | None]:
    """Read twin `refs/heads/main` commit SHA via `ls-remote`, without touching local refs or FETCH_HEAD."""
    ls = git_fn(repo, "ls-remote", remote, "refs/heads/main", check=False)
    if ls.returncode:
        return None, f"cannot reach twin main ({(ls.stderr or ls.stdout).strip()[:200]})"
    for line in ls.stdout.splitlines():
        sha, sep, name = line.partition("\t")
        if sep and name == "refs/heads/main" and HEX_SHA_RE.fullmatch(sha):
            return sha.lower(), None
    return None, "the public twin has no refs/heads/main commit"


def read_twin_main(
    repo: Any,
    remote: str,
    rel_path: str,
    git_fn: Callable[..., Any],
    blob_fn: Callable[..., bytes],
) -> tuple[str | None, str | None, str | None]:
    """Read twin `refs/heads/main` via `ls-remote` and a `--no-write-fetch-head` fetch.

    Returns `(main_sha, target_ver, err)` using the `ls-remote` SHA throughout, never `FETCH_HEAD`.
    """
    main_sha, err = read_twin_main_sha(repo, remote, git_fn)
    if err or not main_sha:
        return None, None, err or "the public twin has no refs/heads/main commit"
    fetch = git_fn(
        repo, "fetch", "-q", "--no-write-fetch-head", "--no-tags", "--refmap=", remote, "refs/heads/main",
        check=False,
    )
    if fetch.returncode:
        return None, None, f"cannot fetch twin main ({(fetch.stderr or fetch.stdout).strip()[:200]})"
    check_obj = git_fn(repo, "cat-file", "-e", f"{main_sha}^{{commit}}", check=False)
    if check_obj.returncode:
        return None, None, f"twin main commit {main_sha[:7]} is missing after fetch"
    ls = git_fn(repo, "--literal-pathspecs", "ls-tree", "-z", "--full-tree", main_sha, "--", rel_path, check=False)
    if ls.returncode:
        return None, None, f"cannot inspect {rel_path} on twin main ({main_sha[:7]})"
    recs = [r for r in ls.stdout.split("\0") if r]
    if len(recs) != 1:
        return None, None, f"{rel_path} is missing on twin main ({main_sha[:7]})"
    meta, sep, found_path = recs[0].partition("\t")
    parts = meta.split()
    if not sep or found_path != rel_path or len(parts) != 3:
        return None, None, f"{rel_path} could not be resolved on twin main ({main_sha[:7]})"
    mode, kind, sha = parts
    if kind != "blob" or mode not in ("100644", "100755"):
        return None, None, f"{rel_path} is not a plain file on twin main ({main_sha[:7]}: mode {mode}, {kind})"
    try:
        raw = blob_fn(repo, sha)
    except (subprocess.CalledProcessError, OSError) as e:
        return None, None, f"cannot read {rel_path} on twin main ({main_sha[:7]}): {e}"
    ver, err = read_version_json(raw, f"{rel_path} on twin main ({main_sha[:7]})")
    if err:
        return None, None, err
    return main_sha, ver, None


def _list_runs(gh_json_fn: Callable[..., Any], slug: str, wf: str) -> tuple[list[dict[str, Any]] | None, str | None]:
    data, err = gh_json_fn(
        "run", "list", "--repo", slug, "--workflow", wf, "--branch", "main",
        "--event", "workflow_dispatch", "--limit", "10",
        "--json", "databaseId,headSha,status,conclusion,url",
    )
    if err or not isinstance(data, list):
        return None, err or "no workflow runs list"
    return [r for r in data if isinstance(r, dict)], None


def _wait_existing_runs(
    gh_json_fn: Callable[..., Any],
    slug: str,
    wf: str,
    deadline: float,
    poll: float,
) -> tuple[set[Any] | None, str | None]:
    while True:
        runs, err = _list_runs(gh_json_fn, slug, wf)
        if runs is not None:
            return {r["databaseId"] for r in runs if "databaseId" in r}, None
        if time.time() >= deadline:
            return None, err
        time.sleep(poll)


def _wait_for_run(
    gh_json_fn: Callable[..., Any],
    slug: str,
    wf: str,
    main_sha: str,
    seen_ids: set[Any],
    deadline: float,
    poll: float,
    wait_min: float,
    lbl: str,
) -> tuple[str | None, str | None]:
    """Wait for the dispatched workflow run to appear and finish green. Returns `(run_url, hold_why)`."""
    found: dict[str, Any] | None = None
    last_err: str | None = None
    while found is None:
        runs, err = _list_runs(gh_json_fn, slug, wf)
        if runs is not None:
            last_err = None
            for item in runs:
                rid = item.get("databaseId")
                hsha = item.get("headSha")
                if rid is not None and rid not in seen_ids and hsha == main_sha:
                    found = item
                    break
        else:
            last_err = err
        if found is not None:
            break
        if time.time() >= deadline:
            extra = f" ({last_err})" if last_err else ""
            return None, f"release {lbl}: workflow run did not appear within {wait_min:g} min{extra}"
        time.sleep(poll)
    run_id = found["databaseId"]
    run_url = str(found.get("url") or f"run #{run_id}")
    view: dict[str, Any] | None = found
    while True:
        if view is not None:
            status = str(view.get("status") or "").lower()
            conclusion = str(view.get("conclusion") or "").lower()
            run_url = str(view.get("url") or run_url)
            if status == "completed":
                if conclusion == "success":
                    return run_url, None
                return None, f"release {lbl}: workflow {conclusion or 'failed'} ({run_url})"
            if time.time() >= deadline:
                return None, f"release {lbl}: workflow {run_url} did not finish within {wait_min:g} min (status {status or 'unknown'})"
        else:
            if time.time() >= deadline:
                return None, f"release {lbl}: workflow {run_url} unreadable within {wait_min:g} min ({last_err})"
        time.sleep(poll)
        data, err = gh_json_fn("run", "view", str(run_id), "--repo", slug, "--json", "status,conclusion,url")
        view, last_err = (data, None) if (not err and isinstance(data, dict)) else (None, err or "no answer")


def _wait_store_readable(
    store: str, ext_id: str, deadline: float, poll: float, wait_min: float, lbl: str
) -> tuple[str | None, str | None, str | None]:
    """Wait until store answers 'ok' or 'absent'. Returns `(state, ver, hold_why)`."""
    while True:
        st, ver, err = read_store(store, ext_id)
        if st != "unreadable":
            return st, ver, None
        if time.time() >= deadline:
            return None, None, f"release {lbl}: store unreadable within {wait_min:g} min ({err})"
        time.sleep(poll)


def _wait_store_readback(
    store: str, ext_id: str, target_ver: str, run_url: str, deadline: float, poll: float, wait_min: float, lbl: str
) -> tuple[str | None, str | None]:
    """Poll store until it reports `>= target_ver`. Returns `(seen_ver, hold_why)`."""
    while True:
        st, ver, err = read_store(store, ext_id)
        if st == "ok" and ver is not None:
            cmp = compare_versions(ver, target_ver)
            if cmp is not None and cmp >= 0:
                return ver, None
        if time.time() >= deadline:
            if st == "unreadable":
                return None, f"release {lbl}: store unreadable on read-back within {wait_min:g} min ({err})"
            got = ver if st == "ok" else "not on store"
            return None, (f"release {lbl}: workflow succeeded ({run_url}), but store still reads {got}, "
                          f"not {target_ver}, within {wait_min:g} min")
        time.sleep(poll)


def _wait_twin_main_sha(
    repo: Any,
    remote: str,
    git_fn: Callable[..., Any],
    deadline: float,
    poll: float,
) -> tuple[str | None, str | None]:
    while True:
        sha, err = read_twin_main_sha(repo, remote, git_fn)
        if sha is not None:
            return sha, None
        if time.time() >= deadline:
            return None, err
        time.sleep(poll)


def _release_one(
    rel: dict[str, str],
    repo: Any,
    remote: str,
    slug: str,
    target_ver: str,
    deadline: float,
    poll: float,
    wait_min: float,
    gh_fn: Callable[..., Any],
    gh_json_fn: Callable[..., Any],
    git_fn: Callable[..., Any],
) -> tuple[str | None, str | None]:
    """Execute one release line. Returns `(released_tag_or_None, hold_why_or_None)`."""
    wf, store, ext_id, lbl = rel["workflow"], rel["store"], rel["id"], _label(rel)
    st, ver, why = _wait_store_readable(store, ext_id, deadline, poll, wait_min, lbl)
    if why:
        return None, why
    if st == "ok" and ver is not None:
        cmp = compare_versions(ver, target_ver)
        if cmp == 0:
            print(f"  release {lbl}: already at {ver}")
            return None, None
        if cmp is not None and cmp > 0:
            print(f"  release {lbl}: store is ahead ({ver} > {target_ver}); skipped")
            return None, None
    prev = ver if st == "ok" else "not on store"
    print(f"  release {lbl}: {prev} -> {target_ver}; starting {wf} on {slug} main")
    seen_ids, err = _wait_existing_runs(gh_json_fn, slug, wf, deadline, poll)
    if seen_ids is None:
        return None, f"release {lbl}: existing workflow runs unreadable within {wait_min:g} min ({err})"
    dispatch_sha, err = _wait_twin_main_sha(repo, remote, git_fn, deadline, poll)
    if dispatch_sha is None:
        return None, f"release {lbl}: twin main unreadable before dispatch within {wait_min:g} min ({err})"
    # The waits above return at once on a good read, past the deadline too: a public publish started now would
    # run unwatched and never be read back, so hold without starting it.
    if time.time() >= deadline:
        return None, f"release {lbl}: no time left within {wait_min:g} min; {wf} not started"
    r = gh_fn("workflow", "run", wf, "--repo", slug, "--ref", "main")
    if r.returncode:
        msg = (r.stderr or r.stdout or f"exit {r.returncode}").strip()[:300]
        return None, f"release {lbl}: gh workflow run failed ({msg})"
    run_url, why = _wait_for_run(gh_json_fn, slug, wf, dispatch_sha, seen_ids, deadline, poll, wait_min, lbl)
    if why or not run_url:
        return None, why or f"release {lbl}: workflow run failed"
    seen_ver, why = _wait_store_readback(store, ext_id, target_ver, run_url, deadline, poll, wait_min, lbl)
    if why or not seen_ver:
        return None, why or f"release {lbl}: store read-back failed"
    print(f"  released {lbl}: {seen_ver} ({run_url}, read back)")
    return f"{store}:{ext_id}@{seen_ver}", None


def run_releases(
    repo: Any,
    remote: str,
    slug: str,
    conf: dict[str, Any],
    wait_min: float,
    poll: float,
    gh_fn: Callable[..., Any],
    gh_json_fn: Callable[..., Any],
    git_fn: Callable[..., Any],
    blob_fn: Callable[..., bytes],
) -> tuple[bool, str, list[str]]:
    """Run all configured `release:` lines in order. Returns `(ok, detail_or_version, released_list)`."""
    releases = conf.get("releases") or []
    rel_path = conf.get("release_version")
    if not releases:
        return True, "", []
    if not rel_path:
        return False, "release: configured without release-version", []
    main_sha, target_ver, err = read_twin_main(repo, remote, rel_path, git_fn, blob_fn)
    if err or not main_sha or not target_ver:
        return False, f"release version: {err or 'unreadable'}", []
    deadline = time.time() + wait_min * 60
    released: list[str] = []
    for rel in releases:
        tag, why = _release_one(
            rel, repo, remote, slug, target_ver, deadline, poll, wait_min, gh_fn, gh_json_fn, git_fn,
        )
        if why:
            return False, why, released
        if tag:
            released.append(tag)
    return True, target_ver, released
