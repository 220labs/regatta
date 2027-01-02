"""Core library for drive-rig: who holds a Drive file, sharing it with named people and taking it back.

The Google login is lighthouse's `drive-limits`' (its own OAuth client in the login Keychain first, else gcloud's):
one Drive login a macOS user, and no second sign-in here. The caller and berth rules are comms'. Nothing is logged.

`Drive` and `save` know no login and no scope: another rig in this process hands `Drive` its own caller's token.
"""
from __future__ import annotations

import fnmatch
import hashlib
import http.client
import json
import os
import re
import secrets
import shlex
import shutil
import signal
import subprocess
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from types import ModuleType
from typing import Any, Callable, Mapping, Sequence

REFUSED, NOT_PROVED, NO_LOGIN = 2, 3, 4
ROLES = {"viewer": "reader", "commenter": "commenter"}
WORDS = {"reader": "viewer", "commenter": "commenter", "writer": "editor", "fileOrganizer": "content manager",
         "organizer": "manager", "owner": "owner"}
RANK = {role: i for i, role in enumerate(WORDS)}
KINDS = {"user": "person", "group": "group", "domain": "domain", "anyone": "link"}
FOLDER = "application/vnd.google-apps.folder"
SHORTCUT = "application/vnd.google-apps.shortcut"
DOC = "application/vnd.google-apps.document"
NATIVE = "application/vnd.google-apps."
FILE_FIELDS = ("id,name,mimeType,trashed,driveId,parents,size,md5Checksum,modifiedTime,webViewLink,"
               "capabilities(canShare,canDownload),shortcutDetails(targetId)")
PERM_FIELDS = "id,type,role,emailAddress,domain,allowFileDiscovery,view,deleted,expirationTime,permissionDetails(inherited,role)"
ITEM_ID = "com.google.drivefs.item-id#S"
CLOSED_DIRS = {"_secrets", "_contacts"}   # secrets_guard closes both on the mount; this road past it does too
FILE_ID = re.compile(r"[A-Za-z0-9_-]{10,}")
ADDRESS = re.compile(r"[^\s@<>()\[\],;:\"\\]+@[^\s@<>()\[\],;:\"\\]+\.[^\s@<>()\[\],;:\"\\.]+")
XATTR_WAIT_S = 20.0
HTTP_WAIT_S = 60.0
NO_MAIL = "Google says it shared the file but could not send its mail"
READ_BACK_WAITS_S = (0.0, 1.0, 2.0)
FIND_MAX = 20
GCLOUD_LOGIN = "gcloud auth login --enable-gdrive-access"
# by its full path: the owner runs it in a terminal, whose PATH does not hold a plugin's bin/
LOGIN = shlex.quote(str(Path(__file__).resolve().parent.parent / "bin" / "drive-rig")) + " login"
FIRST_LOGIN = f"{LOGIN} --client <the OAuth client's JSON> (drive-rig's README, Sign in once)"
OWED = f"owed  its own client, which no Workspace sign-in ends. Run: {FIRST_LOGIN}"


class Refused(Exception):
    """An expected stop: 2 nothing changed, 3 changed in part or not proved, 4 no working login. STATUS is Drive's HTTP
    answer (0: none), REASON Google's own word for it, or one of `save`'s: exists, broke-off, mismatch, kind."""

    def __init__(self, message: str, *, code: int = REFUSED, status: int = 0, reason: str = "") -> None:
        super().__init__(message)
        self.code, self.status, self.reason = code, status, reason


class Closed(Refused):
    """This caller may not use the file, whatever Drive says."""


class NoAnswer(Refused):
    """The request may or may not have reached Drive."""


def load_peers() -> tuple[ModuleType, ModuleType, ModuleType]:
    """(the core, comms, lighthouse's drive-limits), each from beside this module or as installed."""
    import find_core   # here alone: a rig that loads this file by its path has no such module beside it
    sys.path.insert(0, find_core.hooks())  # cq: path-load loads the regatta core hooks dir
    import common  # type: ignore[import-not-found]
    found = []
    for module, name, rel in (("comms", "commslib", "lib/commslib.py"), ("lighthouse", "drive_limits", "bin/drive-limits")):
        root = common.module_path(module)
        if root is None or not (Path(root) / rel).is_file():
            raise Refused(f"the {module} module is not installed: drive-rig needs its {rel}")
        found.append(common.load_source(name, str(Path(root) / rel)))
    commslib, limits = found
    if getattr(commslib, "API", None) != 1:
        raise Refused("comms here has another API than 1: update the modules together")
    return common, commslib, limits


def shown(text: object) -> str:
    """A name from Drive as one line of data: no control, format or bidi character, and no line separator."""
    return "".join(c for c in str(text or "") if unicodedata.category(c)[0] != "C" and unicodedata.category(c) not in ("Zl", "Zp")).strip() or "(no name)"


def address_key(address: str) -> str:
    """How two spellings of one account compare: case, and Gmail's dots and +tag, mean nothing."""
    local, _, domain = address.strip().casefold().rpartition("@")
    if domain in ("gmail.com", "googlemail.com"):
        local, domain = local.split("+", 1)[0].replace(".", ""), "gmail.com"
    return f"{local}@{domain}"


def folded(name: str) -> str:
    return unicodedata.normalize("NFC", name).casefold()


def keeps_a_login() -> bool:
    """Whether drive-limits can keep an own client's login here: its Keychain is a Mac's (the file is its suites')."""
    return sys.platform == "darwin" or bool(os.environ.get("DRIVE_LIMITS_TOKEN_FILE"))


def people(given: Sequence[str]) -> list[str]:
    """The addresses, each once. A link, a domain or a bare word is refused: named people only."""
    out: dict[str, str] = {}
    for a in given:
        if not ADDRESS.fullmatch(a.strip()):
            raise Refused(f"{shown(a)}: not one person's address (a link, a whole domain and a bare name are by hand)")
        out.setdefault(address_key(a), a.strip())
    return list(out.values())


def is_path(ref: str) -> bool:
    """A path as typed, or one with a folder in it that is there. A slash alone is none (Meet names a recording by its
    date, 2026/12/28), nor is a bare name that happens to stand in this folder: that is a name to look for."""
    return ref.startswith(("/", "~", "./", "../")) or ("/" in ref and os.path.lexists(ref))


def names_a_path(ref: str) -> bool:
    """Whether `file_id` reads REF as a path: a file of that very name in this folder is one too, where an id is asked."""
    return not re.match(r"https?://", ref, re.I) and (is_path(ref) or os.path.lexists(ref))


def on_drive(path: str) -> bool:
    """Whether PATH really lies in Drive for Desktop's folder. `cp` takes the id along to a copy elsewhere, whose text
    may be cut or changed since: the id would name the original. Other providers' folders stand beside Google's."""
    real = os.path.realpath(os.path.expanduser(path))
    roots = os.environ.get("REGATTA_DRIVE_ROOTS")
    if roots:
        return any(real.startswith(os.path.realpath(os.path.expanduser(r)) + os.sep) for r in roots.split(":") if r)
    cloud = os.path.realpath(os.path.expanduser("~/Library/CloudStorage")) + os.sep
    return real.startswith(cloud) and re.match(r"GoogleDrive(-[^/]*)?/", real[len(cloud):]) is not None


def same_size(path: str, f: Mapping[str, Any]) -> bool:
    """Whether the file at PATH has the size Drive gives for F: a copy inside Drive's folder may carry the original's id
    until it is synced, and a cut one is no longer that file. A Doc's or a Sheet's local file is a small pointer, so its
    size says nothing."""
    try:
        return f.get("size") is None or str(f.get("mimeType")).startswith(NATIVE) or str(os.stat(os.path.expanduser(path)).st_size) == str(f["size"])
    except OSError:
        return False


def synced_id(path: str) -> str:
    """The id Drive for Desktop keeps on a synced file. A mount may never answer, so the wait is bounded
    and a reader that does not end is left behind, not waited for; the path is looked up only once it answered. It is
    handed on as typed: folding a `..` after a link would read another file's id than the one the path opens."""
    tool = os.environ.get("DRIVE_RIG_XATTR") or "/usr/bin/xattr"
    at = os.path.expanduser(path)
    if not os.path.isabs(at):   # an absolute one needs no working folder, which may be gone
        at = os.path.join(os.getcwd(), at)
    try:
        proc = subprocess.Popen([tool, "-p", ITEM_ID, at],
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except OSError:
        raise Refused("a synced path is read on a Mac with Drive for Desktop alone: give the file's id or link")
    try:
        out, _ = proc.communicate(timeout=XATTR_WAIT_S)
    except subprocess.TimeoutExpired:
        proc.kill()
        raise Refused(f"the Drive mount did not answer in {XATTR_WAIT_S:.0f} s: give the file's id or link")
    fid = out.decode("ascii", "replace").strip()
    if proc.returncode != 0 or not FILE_ID.fullmatch(fid) or fid.startswith("local-"):
        raise Refused("that path holds no Drive id: no synced file, or not synced yet (wait, or give its id or link)")
    if not on_drive(path):
        raise Refused("that path is a copy outside Drive's own folder, and its id would name the original: give the id or link")
    return fid


def file_id(ref: str) -> str:
    """The id behind an id, a Drive or Docs link, or a synced path."""
    ref = ref.strip()
    if re.match(r"https?://", ref, re.I):
        try:
            url = urllib.parse.urlsplit(ref)
            host = (url.hostname or "").lower()
            asked = urllib.parse.parse_qs(url.query).get("id") or [""]
        except ValueError:   # a stray bracket in the host
            raise Refused("that link names no Drive file")
        m = re.search(r"/(?:d|folders)/([A-Za-z0-9_-]{10,})(?:/|$)", url.path)
        fid = m.group(1) if m else asked[0]
        if host not in ("drive.google.com", "docs.google.com") or not FILE_ID.fullmatch(fid):
            raise Refused("that link names no Drive file")
        return fid
    if names_a_path(ref):
        return synced_id(ref)
    if FILE_ID.fullmatch(ref):
        return ref
    raise Refused("give the file's id, its Drive link or its synced path; `drive-rig find <name>` gives the id")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """The bearer header stays at the endpoint it was meant for."""

    def redirect_request(self, *_args: Any) -> None:
        return None


class Drive:
    """Drive v3 with one access token, which travels in a header only."""

    def __init__(self, base: str, token: str) -> None:
        url = urllib.parse.urlsplit(base)
        local = url.hostname in ("127.0.0.1", "localhost", "::1")
        if not local and (url.scheme, url.hostname) != ("https", "www.googleapis.com"):
            raise Refused("DRIVE_LIMITS_API is neither Google's nor this host's: no login is sent there")
        self.base, self.token = base, token
        self.opener = urllib.request.build_opener(_NoRedirect(), *([urllib.request.ProxyHandler({})] if local else []))
        self.folders: dict[str, dict[str, Any] | None] = {}
        self.drives: dict[str, str | None] = {}

    def open(self, method: str, path: str, body: Mapping[str, Any] | None = None, *,
             resource_keys: Mapping[str, str] | None = None, **query: Any) -> Any:
        """The open response. Raises Refused with Drive's own words, or NoAnswer. RESOURCE_KEYS ({file id: key}) opens a
        file shared by link alone, in the header Google names for it."""
        if path.startswith("/files") and not path.endswith("/export"):   # the calls Google documents it for
            query["supportsAllDrives"] = "true"
        url = f"{self.base}{path}?{urllib.parse.urlencode(query)}"
        headers = {"Authorization": f"Bearer {self.token}", "Accept": "*/*"}
        if resource_keys:
            headers["X-Goog-Drive-Resource-Keys"] = ",".join(f"{fid}/{key}" for fid, key in resource_keys.items())
        data = None
        if body is not None:
            data, headers["Content-Type"] = json.dumps(body).encode("utf-8"), "application/json"
        for last in (False, True):
            try:
                return self.opener.open(urllib.request.Request(url, data=data, method=method, headers=headers),
                                        timeout=HTTP_WAIT_S)
            except urllib.error.HTTPError as e:
                if method == "GET" and not last and (e.code == 429 or e.code >= 500):
                    e.close()
                    time.sleep(1)
                    continue
                raise self.refusal(e, method)
            except (OSError, ValueError, http.client.HTTPException) as e:
                raise NoAnswer(f"Drive did not answer ({type(e).__name__})", code=NOT_PROVED if method != "GET" else REFUSED)
        raise AssertionError("unreachable")

    @staticmethod
    def refusal(e: urllib.error.HTTPError, method: str) -> Refused:
        why: Any = []
        reason = ""
        try:
            doc = json.loads(e.read().decode("utf-8"))
            why = doc["error"].get("errors")
            said = shown(doc["error"]["message"])
            first = why[0] if isinstance(why, list) and why else None
            reason = str(first.get("reason") or "") if isinstance(first, dict) else ""
            if isinstance(first, dict) and isinstance(first.get("message"), str):
                said = shown(first["message"])   # the cause, where the outer message is a bare "Bad Request"
        except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError, http.client.HTTPException):
            said = "no reason given"
        # Google's one refusal of a change it made: "the items were successfully shared but emails could not be sent"
        if e.code == 400 and method == "POST" and "successfully shared" in f"{said} {json.dumps(why)}".lower():
            return NoAnswer(NO_MAIL, code=NOT_PROVED)
        if e.code == 401:
            return Refused("Drive refused the login: drive-rig check says what to run", code=NO_LOGIN, status=e.code, reason=reason)
        if e.code >= 500 and method != "GET":
            return NoAnswer(f"Drive answered HTTP {e.code}: {said}", code=NOT_PROVED)
        return Refused(f"Drive answered HTTP {e.code}: {said}", status=e.code, reason=reason)

    def call(self, method: str, path: str, body: Mapping[str, Any] | None = None, **query: Any) -> dict[str, Any]:
        with self.open(method, path, body, **query) as r:
            try:
                raw = r.read()
                doc = json.loads(raw.decode("utf-8")) if raw.strip() else {}
            except (OSError, ValueError, RecursionError, http.client.HTTPException):
                raise NoAnswer("Drive's answer did not read", code=NOT_PROVED if method != "GET" else REFUSED)
        return doc if isinstance(doc, dict) else {}

    def file(self, fid: str, fields: str = FILE_FIELDS, *, resource_key: str = "") -> dict[str, Any]:
        return self.call("GET", f"/files/{fid}", resource_keys={fid: resource_key} if resource_key else None, fields=fields)

    def files(self, q: str, fields: str = FILE_FIELDS, *, pages: int = 0, **query: Any) -> tuple[list[dict[str, Any]], bool]:
        """(the files Q matches, whether more match): every page of the list, or the first PAGES. A page that does not
        read ends the call: no part is handed on as the whole."""
        out: list[dict[str, Any]] = []
        seen: set[str] = set()
        token, cut, read = "", False, 0
        while True:
            page = self.call("GET", "/files", q=q, includeItemsFromAllDrives="true",
                             fields=f"nextPageToken,incompleteSearch,files({fields})", **query, **({"pageToken": token} if token else {}))
            if not isinstance(page.get("files"), list):
                raise Refused("Drive did not list the files")
            out += [f for f in page["files"] if isinstance(f, dict) and FILE_ID.fullmatch(str(f.get("id") or ""))]
            token, cut, read = str(page.get("nextPageToken") or ""), cut or bool(page.get("incompleteSearch")), read + 1
            if not token or read == pages:
                return out, cut or bool(token)
            if token in seen:
                raise Refused("Drive's list gives one page twice")
            seen.add(token)

    def permissions(self, fid: str) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        token = ""
        while True:
            page = self.call("GET", f"/files/{fid}/permissions", pageSize=100,
                             fields=f"nextPageToken,permissions({PERM_FIELDS})", **({"pageToken": token} if token else {}))
            if not isinstance(page.get("permissions"), list):
                raise Refused("Drive did not list who has the file")
            out += [p for p in page["permissions"] if isinstance(p, dict) and not p.get("deleted")]
            token = page.get("nextPageToken") or ""
            if not token:
                return out

    def drive_name(self, did: str) -> str | None:
        """A shared drive's name, or None where this login is no member of it."""
        if did not in self.drives:
            try:
                self.drives[did] = str(self.call("GET", f"/drives/{did}", fields="name").get("name") or "") or None
            except Refused as e:
                if isinstance(e, NoAnswer) or e.code == NO_LOGIN or "HTTP 404" not in str(e):
                    raise
                self.drives[did] = None
        return self.drives[did]

    def place(self, f: Mapping[str, Any]) -> tuple[str | None, list[str], bool]:
        """(the shared drive's name or None, the folders above the file that read, whether they reach the top)."""
        did = str(f.get("driveId") or "")
        name = self.drive_name(did) if did else None
        up: list[str] = []
        at = next(iter(f.get("parents") or []), None)
        for _ in range(100):
            if at == did or (at is None and not did):
                return name, up[::-1], True
            if at is None:   # a shared drive's folder with none above it named: the top was not reached
                break
            if at not in self.folders:
                try:
                    self.folders[at] = self.call("GET", f"/files/{at}", fields="id,name,parents")
                except Refused as e:
                    if isinstance(e, NoAnswer) or e.code == NO_LOGIN or "HTTP 404" not in str(e):
                        raise
                    self.folders[at] = None
            folder = self.folders[at]
            if folder is None:
                break
            up.append(str(folder.get("name") or ""))
            at = next(iter(folder.get("parents") or []), None)
        return name, up[::-1], False


def role_word(role: object) -> str:
    return WORDS.get(str(role), str(role))


def rank(p: Mapping[str, Any]) -> int:
    return RANK.get(str(p.get("role")), len(RANK))   # a role not known here counts as the biggest


def direct(p: Mapping[str, Any]) -> bool:
    """Whether some of P stands on the file itself (Drive saying nothing counts as itself)."""
    details = p.get("permissionDetails")
    return not details or any(not d.get("inherited") for d in details)


def inherited(p: Mapping[str, Any]) -> bool:
    return any(d.get("inherited") for d in p.get("permissionDetails") or [])


def own_role(p: Mapping[str, Any]) -> str:
    """The role P has on the file itself: `role` is the bigger of that and what comes from above."""
    return str(next((d["role"] for d in p.get("permissionDetails") or [] if not d.get("inherited") and d.get("role")), p.get("role") or ""))


def held_by(perms: Sequence[Mapping[str, Any]], address: str, pid: str = "") -> Mapping[str, Any] | None:
    """What ADDRESS (or the permission PID made for it) holds of the file's contents."""
    hits = [p for p in perms if not p.get("view") and
            ((pid and p.get("id") == pid) or address_key(str(p.get("emailAddress") or "@")) == address_key(address))]
    return max(hits, key=rank) if hits else None


def open_to(perms: Sequence[Mapping[str, Any]], address: str) -> Mapping[str, Any] | None:
    """The biggest role ADDRESS has with everybody else: through their whole domain, or a link."""
    at = address.rpartition("@")[2].casefold()
    hits = [p for p in perms if not p.get("view") and
            (p.get("type") == "anyone" or (p.get("type") == "domain" and str(p.get("domain")).casefold() == at))]
    return max(hits, key=rank) if hits else None


def wide_note(perms: Sequence[Mapping[str, Any]]) -> None:
    wide = [p for p in perms if p.get("type") != "user" and not p.get("view")]
    if wide:
        print(f"note: {len(wide)} group, domain or link opens the file too, to anybody in it: drive-rig access")


def line_of(p: Mapping[str, Any]) -> str:
    link = "anyone, found by search too" if p.get("allowFileDiscovery") else "anyone with the link"
    who = p.get("emailAddress") or p.get("domain") or (link if p.get("type") == "anyone" else "(no address)")
    notes = [n for n, on in (("inherited", inherited(p) and not direct(p)), ("inherited, and on the file itself", inherited(p) and direct(p)),
                             ("sees the name only", p.get("view") == "metadata"),
                             (f"until {p.get('expirationTime')}", p.get("expirationTime"))) if on]
    return f"{role_word(p.get('role')):<16}{KINDS.get(str(p.get('type')), str(p.get('type'))):<8}{shown(who)}" + \
        (f"  ({'; '.join(notes)})" if notes else "")


class Rig:
    """One call: the caller, the scopes, the login and Drive."""

    def __init__(self) -> None:
        self.common, self.comms, self.limits = load_peers()
        try:
            self.caller = self.comms.caller_scope()
        except self.comms.Refused as e:
            raise Refused(str(e))
        if self.caller.kind == "torn" or self.common.registry_malformed(self.caller.reg):
            raise Refused("the scope registry does not read: nothing judged")
        meant = self.common.repos_json() is not None or self.common.overlay_installed(dangling_too=True)
        if meant and not self.caller.reg:   # the read the scopes come from: a second one could find what that one missed
            raise Refused("no scope registry where one is meant to be: no file's scope can be judged")
        self.scopes: dict[str, Any] = self.common.confidential_scopes(reg=self.caller.reg)
        self._drive: Drive | None = None
        self.wrote = False   # whether a change was sent or a file saved, for the exit code of a later error
        self.stops: list[int] = []   # the signals that asked to stop since `hold`

    def hold(self) -> None:
        """From the first change to the command's end Ctrl-C, TERM and HUP are noted, not obeyed at once: the change in
        hand gets its answer, is undone where it was wrong, and is said; nobody after it is tried."""
        for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            if signal.getsignal(s) not in (signal.SIG_IGN, None):
                signal.signal(s, lambda num, _frame: self.stops.append(num))

    # ---- the login

    def login_source(self) -> tuple[str, str]:
        """("its own" or "gcloud's", an access token). Raises Refused naming the one command that mends it."""
        dl = self.limits
        own = None
        try:
            own = dl.token_load()
            return ("its own" if own else "gcloud's"), dl.access_token()
        except dl.NoLogin as e:
            why = str(e)
            if own:
                raise Refused(f"{why.split(': drive-limits login')[0]}. Run: {LOGIN}", code=NO_LOGIN)
            if "Keychain" in why:
                raise Refused(why, code=NO_LOGIN)
            if why.endswith(f": {GCLOUD_LOGIN}") and "active account" not in why and "did not run" not in why:
                raise Refused(f"{why.split(': ' + GCLOUD_LOGIN)[0]}. Run: {GCLOUD_LOGIN}", code=NO_LOGIN)
            if not keeps_a_login():
                raise Refused(f"no Drive login on this host. Run: {GCLOUD_LOGIN}", code=NO_LOGIN)
            raise Refused(f"no Drive login on this host. Run: {FIRST_LOGIN}", code=NO_LOGIN)
        except dl.Fail as e:
            raise Refused(str(e))

    @property
    def drive(self) -> Drive:
        if self._drive is None:
            self._drive = Drive(self.limits.API, self.login_source()[1])
        return self._drive

    # ---- the scope of a file

    def on_berth(self, scope: str) -> bool:
        return bool(self.comms.on_berth({"_file": scope}, self.caller.reg))

    def takes(self, entry: object, key: str) -> bool:
        """Whether a scope's ENTRY takes the folder KEY: the core's rule, and with case ignored, as a Mac's folders do."""
        if self.common.entry_takes(entry, key):
            return True
        if not isinstance(entry, str) or not entry:
            return False
        roots = [str(self.common.PROJECTS), os.path.realpath(self.common.PROJECTS)] if entry.startswith("/") else []
        return any(fnmatch.fnmatchcase(folded(k), folded(entry)) for k in ([f"{r}/{key}" for r in roots] or [key]))

    def scopes_of(self, share: str | None, folders: Sequence[str], f: Mapping[str, Any]) -> set[str]:
        """The confidential scopes whose repos take the file's place, in any shared drive: which of them are laid out like
        the projects folder is a config key a host may lack. `transcripts/<name>` belongs to the repos whose last part is
        NAME: a glob entry counts for the registry's repos it takes, never for a name it could take. Any other folder there
        could be anybody's, an open repo's name included, since a worktree's or a nested checkout's sessions are filed under
        its own last part: in the projects' own shares it is refused. With two confidential scopes one's name proves
        nothing against the other's worktree either, so there every folder is."""
        if share is None or not self.scopes:
            return set()
        parts = [*folders, str(f.get("name") or "")]
        keys = ["/".join(parts[:i]) for i in range(1, len(parts) + 1)]
        found = {n for n, sc in self.scopes.items() for m in sc.get("repos") or [] for k in keys if self.takes(m, k)}
        if folded(parts[0]) == "transcripts" and len(parts) > 1 and not found:
            entries = [(n, m) for n, sc in self.scopes.items() for m in sc.get("repos") or []]
            known = [k for k in self.caller.reg.get("repos") or {} if folded(k.rstrip("/").rpartition("/")[2]) == folded(parts[1])]
            found = {n for n, m in entries if any(self.takes(m, k) for k in known)
                     or (not self.common.is_glob(m) and folded(m.rstrip("/").rpartition("/")[2]) == folded(parts[1]))}
            a_folder = len(parts) > 2 or f.get("mimeType") == FOLDER   # a file straight in it is no repo's
            if (not found or len(self.scopes) > 1) and a_folder and self.in_shares(share):
                raise Closed("the file is in a transcripts folder, whose name does not prove its scope: it cannot be judged "
                             "(where that shared drive is not the projects', name those that are in lighthouse/shares)")
        return found

    def in_shares(self, share: str | None) -> bool:
        """Whether SHARE is one the projects are published to; where this host does not say which, any may be."""
        lines = dict(ln.split(":", 1) for ln in self.limits.config_lines("lighthouse/shares") if ":" in ln)
        return share is not None and (not lines or share in (lines.get("data", "data"), lines.get("vault", "vault")))

    def own_folder(self, folder: Path) -> bool:
        """Whether FOLDER is the session's own confidential scope's, by the caller's strict rule: an open repo's checkout
        inside the scope's, or a link to one, is not."""
        try:
            there = self.comms.caller_scope(cwd=os.path.realpath(folder), sid=None)
        except self.comms.Refused:
            return False
        return bool(there.confidential and there.scope == self.caller.scope)

    def judge(self, f: Mapping[str, Any], *, sending: bool = False) -> str:
        """Where the file is, once this caller may use it here; else Refused, never naming the file."""
        share, folders, whole = self.drive.place(f)
        if f.get("driveId") and (share is None or not whole):
            raise Closed("the file's shared drive or folder does not read with this login: its scope cannot be judged")
        if CLOSED_DIRS.intersection(folded(p) for p in [*folders, str(f.get("name"))]):
            raise Closed("the file is in a secrets or contacts folder: never through this tool")
        scopes = self.scopes_of(share, folders, f)
        mine = self.caller.scope if self.caller.confidential else None
        if scopes and scopes != {mine}:
            raise Closed("the file belongs to a confidential scope: run this inside that scope's own folder")
        if mine and not self.on_berth(mine):
            raise Closed("this host is no berth of the session's scope")
        if sending and self.caller.kind == "mixed":
            raise Refused("this session is in more than one scope: it may read, not share")
        if sending and mine and not scopes and self.in_shares(share):
            raise Refused("an open project's file is not shared from inside a confidential scope")
        above = [*([share] if share else []), *folders]   # My Drive's own top folder is named so by Drive
        return "/".join(shown(p) for p in above) or "shared with this login"

    def pick(self, ref: str, *, sending: bool = False, taking_back: bool = False) -> tuple[dict[str, Any], str]:
        f = self.drive.file(file_id(ref))
        if not FILE_ID.fullmatch(str(f.get("id") or "")):
            raise Refused("Drive's answer names no file")
        if names_a_path(ref.strip()) and not same_size(ref.strip(), f):
            raise Refused("the file at that path is not the one Drive holds under its id (a copy, or a change not synced yet): "
                          "wait, or give the id or link")
        where = self.judge(f, sending=sending)
        if f.get("mimeType") == SHORTCUT:   # it has a list of people of its own, which says nothing of the file's
            at = self.target(f)
            raise Refused("that is a shortcut: give the file it points at" + (f", {at}" if at else ""))
        if sending:
            if f.get("trashed") and not taking_back:   # whoever has it opens it there still
                raise Refused("the file is in the trash")
            if f.get("mimeType") == FOLDER:
                raise Refused("that is a folder: it would open all that is in it, now and later, so its access is by hand")
            if (f.get("capabilities") or {}).get("canShare") is False:
                raise Refused("this login may not change who has the file: ask its owner")
        return f, where

    def target(self, f: Mapping[str, Any]) -> str:
        """The id of the file a shortcut points at, or "" where this session may not see that file."""
        at = str((f.get("shortcutDetails") or {}).get("targetId") or "")
        try:
            if FILE_ID.fullmatch(at):
                self.judge(self.drive.file(at))
                return at
        except Refused:
            pass
        return ""

    def attended(self, what: str) -> None:
        # a run without background tasks is a launcher's, whatever its attended marker says (gmail-rig's rule)
        if not self.caller.attended or os.environ.get("CLAUDE_CODE_DISABLE_BACKGROUND_TASKS"):
            raise Refused(f"{what} needs the owner's word: an unattended run may only read and --dry-run")


# ---------------------------------------------------------------- the verbs


def cmd_find(rig: Rig, name: str) -> int:
    if is_path(name) or re.match(r"https?:", name, re.I):
        f, where = rig.pick(name)
        print(f"{f['id']}  {shown(f.get('name'))}  ({where})")
        return 0
    term = name.replace("\\", "\\\\").replace("'", "\\'")

    def listed(how: str) -> tuple[list[dict[str, Any]], bool]:
        return rig.drive.files(f"name {how} '{term}' and trashed = false", pages=1, corpora="allDrives", pageSize=100,
                               orderBy="modifiedTime desc")

    page, cut = listed("contains")
    rows = [*(listed("=")[0] if cut else []), *page]   # the exact name may be past the page
    files = list({str(f["id"]): f for f in rows}.values())
    files.sort(key=lambda f: str(f.get("modifiedTime") or ""), reverse=True)
    files.sort(key=lambda f: str(f.get("name")).casefold() != name.casefold())
    kept, hidden = [], 0
    for f in files:
        if len(kept) == FIND_MAX:
            break
        try:
            kept.append((f, rig.judge(f)))
        except Closed:   # Drive's own errors end the command: "may not see" would be untrue
            hidden += 1
    for f, where in kept:
        points = f", a shortcut to {rig.target(f) or 'another file'}" if f.get("mimeType") == SHORTCUT else ""
        print(f"{f['id']}  {shown(f.get('name'))}  ({where}, {str(f.get('modifiedTime') or '')[:10]}{points})")
    if hidden:
        print(f"{hidden} more not shown: this session may not see them")
    if cut or len(files) > len(kept) + hidden:
        print("more match: give more of the name")
    if not kept and cut:
        raise Refused("this session may see none of the newest that match: give more of the name")
    if not kept:
        raise Refused("no file this session may see has a word in its name that starts so")
    return 0


def cmd_access(rig: Rig, ref: str) -> int:
    f, where = rig.pick(ref)
    print(f"{shown(f.get('name'))}  ({where})")
    for p in sorted(rig.drive.permissions(f["id"]), key=lambda p: (-rank(p), str(p.get("emailAddress") or ""))):
        print(f"  {line_of(p)}")
    return 0


def read_back(rig: Rig, fid: str, settled: Any, asked: Sequence[str], made: Mapping[str, Any], failed: Mapping[str, str],
              sent: set[str], head: str) -> list[dict[str, Any]]:
    """Who has the file now, read again for a few seconds while SETTLED says Drive has not caught up. Where it does not
    read, each person's line, under HEAD, says how far their change came."""
    perms: list[dict[str, Any]] = []
    for wait in READ_BACK_WAITS_S:
        time.sleep(wait)
        try:
            perms = rig.drive.permissions(fid)
        except Refused as e:
            print(head)
            for a in asked:
                print(f"{'?    ' if a in made else 'FAIL '} {a}: " +
                      ("Drive took the change, not read back" if a in made else failed.get(a, "nothing sent, not read back")))
            raise Refused(f"not proved: who has the file did not read back ({e})", code=NOT_PROVED if sent else e.code)
        if settled(perms):
            break
    return perms


def write_each(rig: Rig, todo: Sequence[tuple[str, str, str, Mapping[str, Any] | None, dict[str, Any]]],
               each: Callable[[str, dict[str, Any]], None] | None = None) -> tuple[dict[str, dict[str, Any]], dict[str, str], set[str]]:
    """Each (person, method, path, body, query) in turn, since Drive takes one change of a file at a time. EACH is called
    with every answer before the next change goes out; after a signal to stop none does.
    → (Drive's answer for each change made, why each failed, whose change was made or may have been: its answer was lost)."""
    made: dict[str, dict[str, Any]] = {}
    failed: dict[str, str] = {}
    sent: set[str] = set()
    rig.hold()
    for who, method, path, body, query in todo:
        if rig.stops:
            failed[who] = "not tried: the command was stopped"
            continue
        try:
            rig.wrote = True
            made[who] = rig.drive.call(method, path, body, **query)
            sent.add(who)
        except Refused as e:
            failed[who] = str(e)
            if isinstance(e, NoAnswer):
                sent.add(who)
            if e.code == NO_LOGIN:
                break
        else:
            if each:
                each(who, made[who])
    return made, failed, sent


def settle(rig: Rig, fid: str, method: str, pid: str, body: Mapping[str, Any] | None, done: Any) -> str:
    """Send one change that undoes ours, and read it back. → "" once DONE says so of the permission's row, else why it is
    not proved. A refusal is never proved by the list, which may not show our own change yet; a lost answer only by its
    last read."""
    said, lost = "Drive kept it as it was", False
    try:
        rig.drive.call(method, f"/files/{fid}/permissions/{pid}", body)
    except NoAnswer as e:
        said, lost = str(e), True
    except Refused as e:
        return str(e)
    for wait in READ_BACK_WAITS_S:
        time.sleep(wait)
        try:
            rows = rig.drive.permissions(fid)
        except Refused as e:
            return f"not read back: {e}"
        if done(next((p for p in rows if p.get("id") == pid), None)) and (not lost or wait == READ_BACK_WAITS_S[-1]):
            return ""
    return said


def undo(rig: Rig, fid: str, role: str, rows: Mapping[str, Mapping[str, Any]], was: Mapping[str, Mapping[str, Any]]) -> tuple[dict[str, str], set[str]]:
    """Undo what this call did to somebody it was not meant for, by each address's row as Drive gave it: a group, which
    Drive tells only once it is on the file, or somebody listed by another address who had more than ROLE.
    → (why each such address failed, the permission ids taken off)."""
    out: dict[str, str] = {}
    gone: set[str] = set()
    for a, p in rows.items():
        pid = str(p.get("id") or "")
        old = was.get(pid)
        kind = str((p if p.get("type") else old or {}).get("type") or "user")
        if not pid or (kind == "user" and (old is None or rank(old) <= RANK[role])):
            continue
        no_person = f"that address is a {KINDS.get(kind, kind)}, not a person"
        if old is None:
            why = settle(rig, fid, "DELETE", pid, None, lambda q: q is None)
            out[a] = f"{no_person}: " + (f"NOT PROVED TO BE OFF THE FILE ({why}), unshare it" if why else "taken back (Google's mail may have gone out)")
            gone |= set() if why else {pid}
            continue
        had, now = own_role(old), own_role(p) or role
        out[a] = f"{no_person}, and was on the file before" if kind != "user" else f"is {shown(old.get('emailAddress'))}, who was {role_word(old.get('role'))} already"
        if not direct(old):   # theirs from above: what stands on the file itself is this call's, whatever its role
            why = settle(rig, fid, "DELETE", pid, None, lambda q: q is None or not direct(q))
            out[a] += " through the folder or drive above: what this share added is " + (f"NOT PROVED TO BE OFF ({why}), unshare it" if why else "taken off")
        elif had != now:
            why = settle(rig, fid, "PATCH", pid, {"role": had}, lambda q, had=had: q is not None and own_role(q) == had)
            out[a] += f": made {role_word(now)}, and the old role ({role_word(had)}) is " + (f"NOT PROVED TO BE BACK ({why}), give it by hand" if why else "given back") + \
                (f"; it was until {old['expirationTime']}: see that in Drive" if old.get("expirationTime") else "")
    return out, gone


def moved(left: Sequence[Mapping[str, Any]], was: Mapping[str, Mapping[str, Any]], known: set[str]) -> str:
    """Who else is new on the file, or has another role than before. After a lost answer that may be this call's doing to
    somebody listed by another address, or anybody's: it is said, never undone. A row may gain a part of its own beside
    a role from above that is as big."""
    def held(p: Mapping[str, Any]) -> tuple[Any, ...]:
        return p.get("role"), direct(p), own_role(p) if direct(p) else ""

    out = []
    for p in left:
        old = was.get(str(p.get("id")))
        if str(p.get("id")) not in known and (old is None or held(old) != held(p)):
            who = shown(p.get("emailAddress") or p.get("domain") or KINDS.get(str(p.get("type"))))
            if old and old.get("role") == p.get("role"):
                out.append(f"{who} is {role_word(own_role(p))} on the file itself now" if direct(p) else f"{who} has nothing on the file itself now")
                continue
            out.append(f"{who} is {role_word(p.get('role'))} now, " + (f"{role_word(old.get('role'))} before" if old else "and was not on the file before"))
    return f"; meanwhile {'; '.join(out)}: if that was this share, put it right by hand" if out else ""


def report(asked: Sequence[str], wrong: Mapping[str, str], good: Mapping[str, str], changed: bool) -> int:
    for a in asked:
        print(f"{'FAIL ' if a in wrong else 'OK   '} {a}: {wrong.get(a) or good[a]}")
    if not wrong:
        return 0
    print("drive-rig: " + ("done in part or not proved: read `drive-rig access` before another try" if changed
                           else "nothing changed"), file=sys.stderr)
    return NOT_PROVED if changed else REFUSED


def cmd_share(rig: Rig, ref: str, to: Sequence[str], role_name: str, *, quiet: bool, dry_run: bool) -> int:
    if role_name not in ROLES:
        raise Refused(f"--role {shown(role_name)}: viewer or commenter; a bigger role is given by hand")
    role, asked = ROLES[role_name], people(to)
    if not dry_run:
        rig.attended("a share")
    f, where = rig.pick(ref, sending=True)
    perms = rig.drive.permissions(f["id"])
    have = {a: held_by(perms, a) for a in asked}
    groups = [a for a, p in have.items() if p and p.get("type") != "user"]
    if groups:
        raise Refused(f"{', '.join(groups)}: a group, not a person; nothing shared")
    bigger = [f"{a} is already {role_word(p.get('role'))}" for a, p in have.items() if p and rank(p) > RANK[role]]
    if bigger:
        raise Refused(f"{'; '.join(bigger)}, more than {role_name}: nothing shared, nobody lowered")
    wider = [f"{a} is already {role_word(p.get('role'))} through {'a link' if p.get('type') == 'anyone' else 'their whole domain'}"
             for a in asked for p in [open_to(perms, a)] if p and rank(p) > RANK[role]]
    if wider:
        raise Refused(f"{'; '.join(wider)}, more than {role_name}: nothing shared")
    todo = []
    for a, p in have.items():
        if p and rank(p) == RANK[role]:
            continue
        path = f"/files/{f['id']}/permissions"
        if p and direct(p):
            todo.append((a, "PATCH", f"{path}/{p['id']}", {"role": role}, {"fields": PERM_FIELDS}))
        else:
            todo.append((a, "POST", path, {"type": "user", "role": role, "emailAddress": a},
                         {"fields": PERM_FIELDS, "sendNotificationEmail": "false" if quiet else "true"}))
    if dry_run:
        print(f"would share {shown(f.get('name'))}  ({where})")
        new = {t[0]: t[1] for t in todo}
        for a in asked:
            print(f"  {a} as {role_name}" + {"POST": "" if quiet else ", with Google's mail", "PATCH": " (viewer now), no mail"}
                  .get(new.get(a, ""), ": already so, nothing to do"))
        wide_note(perms)
        return 0
    head = f"{shown(f.get('name'))}  {f.get('webViewLink') or ''}".rstrip()
    was = {str(p.get("id")): p for p in perms}
    wrong: dict[str, str] = {}
    gone: set[str] = set()

    def put_right(a: str, row: dict[str, Any]) -> None:
        why, off = undo(rig, f["id"], role, {a: row}, was)
        wrong.update(why)
        gone.update(off)

    made, failed, sent = write_each(rig, todo, put_right)   # before the next change, the read-back or a line of output
    ours = {a: p for a, p in made.items() if a not in wrong}

    def now(ps: Sequence[Mapping[str, Any]]) -> dict[str, Mapping[str, Any] | None]:
        return {a: held_by(ps, a, str(ours.get(a, {}).get("id") or "")) for a in asked if a not in wrong}

    left = read_back(rig, f["id"], lambda ps: all(p and p.get("role") == role for a, p in now(ps).items() if a in sent),
                     asked, ours, {**failed, **wrong}, sent, head)
    after, good = now(left), {}
    late, off = undo(rig, f["id"], role, {a: p for a, p in after.items() if p and p.get("type") != "user" and a in sent}, was)
    wrong.update(late)   # a group whose answer was lost, or did not say what it is
    gone |= off
    print(head)
    known = {str(p.get("id")) for p in [*made.values(), *(p for p in after.values() if p)]}
    for a, p in after.items():
        if a in wrong:
            continue
        if p is None:
            wrong[a] = failed[a] + (moved(left, was, known) if a in sent else "") if a in failed else ("not on the file when read back" if a in ours else "not tried")
        elif p.get("type") != "user":
            wrong[a] = "that address is a group, not a person, put on the file by somebody else meanwhile"
        elif p.get("role") != role:
            wrong[a] = f"reads back as {role_word(p.get('role'))}, not {role_name}" + (f" ({failed[a]})" if a in failed else "")
        else:
            good[a] = f"{role_name}" + ("" if a in {t[0] for t in todo} else ", already") + \
                (f", until {p['expirationTime']}" if p.get("expirationTime") else "") + \
                (f"; {NO_MAIL}: tell them yourself" if failed.get(a) == NO_MAIL else "") + \
                (f" (Drive lists {shown(p.get('emailAddress'))})" if address_key(str(p.get("emailAddress") or a)) != address_key(a) else "")
    code = report(asked, wrong, good, bool(sent))
    wide_note([p for p in left if p.get("id") not in gone])
    return code


def cmd_unshare(rig: Rig, ref: str, people_from: Sequence[str], *, dry_run: bool) -> int:
    asked = people(people_from)
    if not dry_run:
        rig.attended("taking a share back")
    f, where = rig.pick(ref, sending=True, taking_back=True)
    perms = rig.drive.permissions(f["id"])
    have = {a: held_by(perms, a) for a in asked}
    unlisted = "not on the file by that address, and Drive may list the person by another: drive-rig access"
    stuck = [f"{a} is the owner" if p.get("role") == "owner" else f"{a} has it through the folder or drive above"
             for a, p in have.items() if p and (p.get("role") == "owner" or not direct(p))]
    if stuck:
        raise Refused(f"{'; '.join(stuck)}: that is not taken back on the file; nothing changed")
    if dry_run:
        print(f"would take back {shown(f.get('name'))}  ({where})")
        for a, p in have.items():
            print(f"  {a}: " + (f"{role_word(p.get('role'))} now" if p else unlisted))
        wide_note(perms)
        return 0
    todo = [(a, "DELETE", f"/files/{f['id']}/permissions/{p['id']}", None, {}) for a, p in have.items() if p]
    done, failed, sent = write_each(rig, todo)
    left = read_back(rig, f["id"], lambda ps: not any(held_by(ps, a) for a in sent), asked, done, failed, sent, shown(f.get("name")))
    print(shown(f.get("name")))
    wrong, good = {}, {}
    for a in asked:
        p = held_by(left, a)
        if p is None and have[a]:
            good[a] = "taken back"
        elif p is None:
            wrong[a] = unlisted
        else:
            wrong[a] = f"still {role_word(p.get('role'))}: " + (failed.get(a) or ("through the folder or drive above" if inherited(p) else "Drive kept it"))
    code = report(asked, wrong, good, bool(sent))
    wide_note(left)
    return code


def clear(box: Path) -> tuple[Path, str | None] | None:
    """Remove a download's folder, bytes first; return (folder, error) on failure without printing."""
    try:
        (box / "part").unlink(missing_ok=True)
        shutil.rmtree(box)
    except OSError as e:
        return box, e.strerror
    return None


def save(drive: Drive, f: Mapping[str, Any], dest: Path, *, resource_key: str = "",
         cleanup_errors: list[tuple[Path, str | None]] | None = None) -> int:
    """The checked download: the bytes of F, a file as Drive describes it, or a Google Doc's text, to the new file DEST.
    Written beside it first, never over one that stands; what is not the size and checksum F gives is not kept. → its size.
    Never prints. CLEANUP_ERRORS, when given, collects (folder, error) even when the download raises."""
    if os.path.lexists(dest):
        raise Refused("that path exists: give a new one", reason="exists")
    if not dest.parent.is_dir():
        raise Refused("that path's folder does not exist")
    kind = str(f.get("mimeType") or "")
    if kind.startswith(NATIVE) and kind != DOC:
        raise Refused("of Google's own kinds only a Doc is read, as text; export another by hand", reason="kind")
    # beside the target, since a scope's file stays in its folder, and closed to git from the first byte: a kill leaves it
    box = dest.with_name(f".drive-rig.{secrets.token_hex(4)}")
    part, unseen = box / "part", box / ".gitignore"
    size, digest = 0, hashlib.md5(usedforsecurity=False)
    query = {"mimeType": "text/plain"} if kind == DOC else {"alt": "media"}
    box.mkdir(mode=0o700)
    try:
        unseen.write_text("*\n", encoding="utf-8")
        with drive.open("GET", f"/files/{f['id']}" + ("/export" if kind == DOC else ""),
                        resource_keys={f["id"]: resource_key} if resource_key else None, **query) as r, \
                os.fdopen(os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as out:
            while True:
                try:
                    chunk = r.read(1 << 20)
                except (OSError, http.client.HTTPException) as e:
                    raise Refused(f"the download broke off ({type(e).__name__}): nothing kept", reason="broke-off")
                if not chunk:
                    break
                out.write(chunk)
                size += len(chunk)
                digest.update(chunk)
            told = r.headers.get("Content-Length")
        if told is not None and str(size) != told.strip():   # a read that ends early raises nothing
            raise Refused("the download broke off: nothing kept", reason="broke-off")
        if kind != DOC and (str(size) != str(f.get("size", size)) or digest.hexdigest() != f.get("md5Checksum", digest.hexdigest())):
            raise Refused("what came is not the file Drive describes (size or checksum): nothing kept", reason="mismatch")
        try:
            os.link(part, dest)   # never over a file that came meanwhile, as a rename would
        except OSError:
            if os.path.lexists(dest):
                raise Refused("that path exists now: nothing kept", reason="exists")
            os.rename(part, dest)   # a share or a Drive mount knows no hard link
    finally:
        rest = clear(box)
        if rest is not None and cleanup_errors is not None:
            cleanup_errors.append(rest)
    return size


def cmd_download(rig: Rig, ref: str, target: str) -> int:
    """The bytes, or a Google Doc's text, to a new file."""
    dest = Path(os.path.abspath(os.path.expanduser(target)))
    if os.path.lexists(dest):   # both before any request; `save` asks them again
        raise Refused("that path exists: give a new one")
    if not dest.parent.is_dir():
        raise Refused("that path's folder does not exist")
    f, _ = rig.pick(ref)
    share, folders, _ = rig.drive.place(f)
    if rig.scopes_of(share, folders, f) and not rig.own_folder(dest.parent):
        raise Refused("a confidential scope's file is saved inside that scope's own folder alone")
    cleanup_errors: list[tuple[Path, str | None]] = []
    try:
        size = save(rig.drive, f, dest, cleanup_errors=cleanup_errors)
        rig.wrote = True   # before the warning below, whose print may fail
    finally:
        for box, error in cleanup_errors:
            print(f"drive-rig: a download's rest could not be deleted ({error}): delete {box}", file=sys.stderr)
    print(f"saved {size} bytes: {dest}")
    return 0


def cmd_login(rig: Rig, client: str) -> int:
    """drive-limits' own sign-in, with the client's file, or with the client the last login kept."""
    rig.attended("a sign-in")
    if not keeps_a_login():
        raise Refused(f"this host keeps no login of its own (a Mac's Keychain does). Run: {GCLOUD_LOGIN}", code=NO_LOGIN)
    dl = rig.limits
    try:
        if client:
            dl.login(client)
        else:
            kept = dl.token_load()
            if not kept:
                raise Refused(f"no client is kept here yet. Run: {FIRST_LOGIN}", code=NO_LOGIN)
            fd_in, fd_out = os.pipe()
            doc = json.dumps({"installed": {k: kept.get(k) for k in ("client_id", "client_secret")}}).encode("utf-8")
            with os.fdopen(fd_out, "wb") as out:   # a few hundred bytes: a pipe holds them unread
                out.write(doc)
            try:
                dl.login(f"/dev/fd/{fd_in}")   # a pipe: the client's secret stands in no file and no argument
            finally:
                os.close(fd_in)
    except dl.Fail as e:
        raise Refused(str(e), code=NO_LOGIN)
    if client:
        print("the client is kept with the login: the JSON file can be deleted")
    return cmd_check(rig)


def cmd_check(rig: Rig) -> int:
    mend = ""
    try:
        source, token = rig.login_source()
        mend = f"Run: {LOGIN if source == 'its own' else GCLOUD_LOGIN}"
        user = Drive(rig.limits.API, token).call("GET", "/about", fields="user(emailAddress)").get("user") or {}
    except Refused as e:
        line = f"FAIL  login: {f'Drive refused it. {mend}' if mend and e.code == NO_LOGIN else e}"
        print(line)
        if GCLOUD_LOGIN in line and keeps_a_login():
            print(OWED)
        return 1
    who = shown(user.get("emailAddress"))
    if source == "its own":
        print(f"OK    login: {who}, by its own client; no end date (it ends when revoked, or unused for six months)")
        return 0
    print(f"OK    login: {who}, by gcloud; it ends whenever the Workspace asks gcloud to sign in again, a time Google does not give")
    if keeps_a_login():
        print(OWED)
    return 0
