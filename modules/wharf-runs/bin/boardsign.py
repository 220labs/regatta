"""boardsign — a board "land" signed by the owner's passkey, and its verifier (helm-board-ux S5, D3-A).

    yes = boardsign.yes_for(facts, signed)        # the yes rebuilt from the PR as it stands, the signed id and time
    why = boardsign.judge(common, gitdir, facts, signed, at_start=True)   # None: a land the owner signed; else why not
    keys, why = boardsign.pinned(common)          # the pinned public keys: {credential id: SPKI DER}

What is signed (docs/helm-board-ux-2026-10-26/signed-road/README.md): canonical JSON of {v, kind, repo, branch, pr,
head, id, at} (`repo` the `owner/name` slug: a repo and its public twin share a bare name; `at` when the card showed
it), hashed into the WebAuthn challenge. The assertion signs the authenticator data and the hash of the client data,
which holds that challenge and the page's origin, so a moved head, another PR or another repo is another challenge.
The verifier rebuilds the yes from the PR as GitHub has it now, never from what the page or a log says, and checks:
the pinned key's ES256 signature (`openssl dgst -verify`, the one call outside the standard library), the user-verified
flag, the relying party `localhost`, an `http://localhost` origin outside any frame, and an id this repo never landed
nor started (the ledger, `<common git dir>/claude/board-lands`). At the start an `at` no older than MAX_AGE; at the
re-judge in `pr merge`, which the start runs at once and which refuses a check not yet green rather than wait on it, a
started row of this very head no older than REJUDGE_AGE, and no refusal recorded for the id: a land refused once is
pressed again, never replayed from its file.

Where the key is pinned: the core's `regatta/board-keys`, one `<credential id>.<SPKI, base64url>` word per enrolled
browser (no space: the overlay's values split on spaces), read as the overlay commits it — its `board-keys` file
(D3-B, from S3 on; never `values`) or, until S3, its `bootstrap.sh`'s config table (`config_table`, or `config_values`
in the older shape) on the overlay's `main`, through git — and refused when the config dir's copy differs, so a plain
file write (a fixture leaked into a live config dir) pins nothing. A key swapped in the overlay is a commit to its
`board-keys` (or `bootstrap.sh` before S3), which bin/autofinish's `board_keys_change` holds on every unattended road
(no road holds the rest of the launcher's gates since the owner's word of 2026-12-05). The overlay is the one the config dir's
`regatta/overlay` marker names: a process that rewrites the marker to a repo of its own making, or the overlay clone's
refs, has set out to defeat the gates (the design's second bar), as one holding the token has. Nothing here holds against a process that
sets out to defeat the gates (it holds the login's GitHub token); it holds against a run that reaches for a road it
can see — a label, an endpoint, a log line — which the token road S4 built did not (the design's bar).
Python 3.9, stdlib only.
"""
import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

KEY = "regatta/board-keys"
BOARD_KEYS_FILE = "board-keys"  # D3-B: the dedicated file holding the pinned passkeys (from S3 on; never `values`)
BOOTSTRAP = "bootstrap.sh"      # the older holder: config_table/config_values heredoc (read only before S3)
RP_ID = "localhost"             # an IP address is no relying party (WebAuthn L3, 5.1.3), so the page opens as localhost
ORIGIN_RE = re.compile(r"\Ahttp://localhost(?::\d{1,5})?\Z")
UP, UV = 0x01, 0x04
MAX_AGE = 300                   # seconds a signed yes stays good at the start: a land refused today is not replayed later
REJUDGE_AGE = MAX_AGE + 900     # at the re-judge: the start's window and `pr merge`'s own 600 s, so a start's file is no
                                # standing yes — the re-judge refuses rather than waits on CI, so it runs within it
LEDGER = "board-lands"          # <common git dir>/claude/: one JSON line per id judged at a start, and per landing
WORD_RE = re.compile(r"\A([A-Za-z0-9_-]{8,512})\.([A-Za-z0-9_-]{40,1024})\Z")
FIELDS = ("v", "kind", "repo", "branch", "pr", "head", "id", "at")
ID_RE = re.compile(r"\A[A-Za-z0-9-]{8,80}\Z")
HEAD_RE = re.compile(r"\A[0-9a-f]{40}\Z")


def b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def unb(s):
    s = str(s)
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def canonical(yes):
    """The bytes the challenge hashes: sorted keys, no spaces, UTF-8 — what the page's JSON.stringify of a sorted
    object gives for the same values."""
    return json.dumps({k: yes[k] for k in FIELDS}, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def challenge(yes):
    return b64u(hashlib.sha256(canonical(yes)).digest())


def yes_for(facts, signed):
    """The yes the owner must have signed for this PR as it stands: the repo, branch, PR and head from `facts`
    (GitHub's), the id and time from the signed envelope; None when the envelope's are not a land's."""
    y = (signed or {}).get("yes") if isinstance(signed, dict) else None
    if not isinstance(y, dict):
        return None
    eid, at = y.get("id"), y.get("at")
    if not isinstance(eid, str) or not ID_RE.match(eid) or isinstance(at, bool) or not isinstance(at, int):
        return None
    try:
        return {"v": 1, "kind": "land", "repo": str(facts["repo"]), "branch": str(facts["branch"]),
                "pr": int(facts["pr"]), "head": str(facts["head"]), "id": eid, "at": at}
    except (KeyError, TypeError, ValueError):
        return None


# ---- the pinned keys ------------------------------------------------------------------------------------------
_SHELL_TABLE_RE = re.compile(r"^\s*(?:\w+\s*\(\)\s*\{|cat\s+<<)|^#!", re.M)


def _heredoc_words(text, key=KEY):
    """The words after `key` in a bootstrap.sh's config table: the quoted heredoc inside `config_table() {` (the
    overlay's shape since 2026-11-26, which `config_values` filters) or, in the older shape, inside `config_values() {`;
    [] when the key is absent there. The heredoc must open before the function's closing `}`, so a function that only
    filters (today's `config_values`) reads nothing."""
    state = None                # None: outside; "fn": in a table function, before its heredoc; "doc": in the heredoc
    for raw in (text or "").split("\n"):
        line = raw.rstrip("\r")
        if state is None:
            if re.match(r"\s*(config_table|config_values)\s*\(\)\s*\{", line):
                state = "fn"
            continue
        if state == "fn":
            if re.match(r"\s*cat\s+<<-?\s*'EOF'\s*$", line):
                state = "doc"
            elif line.startswith("}"):
                state = None
            continue
        if line.strip() == "EOF" and not line.startswith(" "):
            return []
        words = line.split()
        if words and words[0] == key:
            return words[1:]
    return []


def _plain_words(text, key=KEY):
    """The words after `key` in the `board-keys` data file (comments and blank lines ignored; split on LF alone as
    bash's line reader does, never Python's vertical-tab splitlines; a later row for the same key replaces an earlier
    one, matching the installer's loop)."""
    out = []
    for raw in (text or "").split("\n"):
        s = raw.rstrip("\r").strip()
        if not s or s.startswith("#"):
            continue
        words = s.split()
        if words[0] == key:
            out = words[1:]
    return out


def committed_words(text, key=KEY, source=None):
    """The words after `key` in the overlay's committed `board-keys` file (D3-B, from S3 on) or, until S3,
    in `bootstrap.sh`'s config table heredoc; never `values`. When SOURCE is omitted, shell-script text is
    parsed as a bootstrap.sh heredoc and plain table text as `board-keys`."""
    if source == BOARD_KEYS_FILE:
        return _plain_words(text, key)
    if source == BOOTSTRAP or _SHELL_TABLE_RE.search(text or ""):
        return _heredoc_words(text, key)
    return _plain_words(text, key)


def _git_entry(overlay, path):
    """(mode, kind) of PATH on refs/heads/main, (None, None) when absent; raises ValueError on git failure."""
    r = subprocess.run(["git", "-C", str(overlay), "ls-tree", "refs/heads/main", "--", path],
                       capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL)
    if r.returncode:
        raise ValueError((r.stderr.strip().splitlines() or ["git ls-tree"])[-1][:120])
    line = r.stdout.strip()
    if not line:
        return None, None
    parts = line.split(None, 3)
    return (parts[0], parts[1]) if len(parts) >= 2 else ("", "")


def overlay_words(overlay, key=KEY):
    """(words, why): the key's words as the overlay's `main` commits them — `board-keys` where present
    (D3-B, never `values`), else `bootstrap.sh`'s old heredoc until S3 — read through git, never the working tree."""
    if not overlay:
        return None, "no overlay is named (regatta/overlay), so no passkey is pinned"
    try:
        # the branch by its full name: a tag called `main` would otherwise shadow it
        holder, cand = None, BOARD_KEYS_FILE
        for cand in (BOARD_KEYS_FILE, BOOTSTRAP):
            mode, kind = _git_entry(overlay, cand)
            if mode is not None:
                if mode not in ("100644", "100755") or kind != "blob":
                    return None, "the overlay's committed %s is not a plain file" % cand
                holder = cand
                break
        if holder is None:
            return None, "the overlay's committed %s or %s could not be read (neither on main)" % (BOARD_KEYS_FILE, BOOTSTRAP)
        r = subprocess.run(["git", "-C", str(overlay), "show", "refs/heads/main:" + holder],
                           capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, "the overlay's committed %s could not be read (%s)" % (holder or cand, type(e).__name__)
    except ValueError as e:
        return None, "the overlay's committed %s could not be read (%s)" % (holder or cand, e)
    if r.returncode:
        return None, "the overlay's committed %s could not be read (%s)" % (holder, (r.stderr.strip().splitlines() or ["git show"])[-1][:120])
    return committed_words(r.stdout, key, source=holder), None


def parse_words(words):
    """({credential id: SPKI DER}, why): every word must read, or nothing is pinned."""
    keys = {}
    for w in words:
        m = WORD_RE.match(w)
        if not m:
            return {}, "a %s word does not read as <credential id>.<public key> (%s…)" % (KEY, w[:12])
        try:
            keys[m.group(1)] = unb(m.group(2))
        except ValueError:
            return {}, "a %s word's public key is not base64url" % KEY
    return keys, None


def pinned(common, overlay=None):
    """({credential id: SPKI DER}, why): the overlay's committed line, refused when the config dir's copy differs or
    when either is missing — a key in the config dir alone pins nothing."""
    try:
        lines, why = common.config_read(KEY)
    except (AttributeError, OSError, ValueError) as e:   # an older core, a folder it may not read: nothing pinned, said
        return {}, "the config dir's %s could not be read (%s)" % (KEY, type(e).__name__)
    if why:
        return {}, "the config dir's %s does not read (%s)" % (KEY, why)
    here = [w for l in (lines or []) for w in l.split()]
    if overlay is None:
        try:
            overlay = common.overlay_root()
        except (AttributeError, OSError, ValueError):   # an older core, an unreadable marker: no overlay, so nothing pinned
            overlay = None
    words, why = overlay_words(overlay)
    if why:
        return {}, why
    if not words and not here:
        return {}, "no passkey is pinned (%s): enrol a browser at the board's /enrol and commit its line" % KEY
    if not words:
        return {}, "%s is in the config dir alone, not committed in the overlay: a key the overlay does not commit pins nothing" % KEY
    if sorted(words) != sorted(here):
        return {}, "the config dir's %s differs from the overlay's committed line: run the overlay's bootstrap.sh" % KEY
    return parse_words(words)


# ---- the verifier ---------------------------------------------------------------------------------------------
def _pem(der):
    b = base64.b64encode(der).decode()
    return "-----BEGIN PUBLIC KEY-----\n%s\n-----END PUBLIC KEY-----\n" % "\n".join(b[i:i + 64] for i in range(0, len(b), 64))


def verify(yes, assertion, keys, now=None, max_age=None):
    """None when `assertion` is a pinned key's user-verified signature over `yes`, made on the board's own origin; else
    why not. `max_age` (the start's) bounds how long ago the card showed it."""
    if not yes:
        return "no land to verify (the envelope names no id or time)"
    if not isinstance(assertion, dict):
        return "no passkey signature (a land needs the owner's touch, not the board's token)"
    try:
        auth, cdj, sig = (unb(assertion[k]) for k in ("authenticatorData", "clientDataJSON", "signature"))
        cd = json.loads(cdj)
        cred = str(assertion.get("id") or "")
    except (KeyError, ValueError, TypeError):
        return "an unreadable passkey signature"
    if not isinstance(cd, dict) or cd.get("type") != "webauthn.get":
        return "not a passkey assertion"
    if cd.get("challenge") != challenge(yes):
        return "signed for another land (the PR, its head or the repo moved since the touch): press land again"
    if cd.get("crossOrigin") or not ORIGIN_RE.match(str(cd.get("origin") or "")):
        return "signed on another origin (%s)" % str(cd.get("origin") or "none")[:60]
    if max_age is not None and abs((now if now is not None else time.time()) - yes["at"]) > max_age:
        return "stale: signed more than %d s ago — press land again" % max_age
    if len(auth) < 37 or auth[:32] != hashlib.sha256(RP_ID.encode()).digest():
        return "another relying party"
    if not auth[32] & UP or not auth[32] & UV:
        return "the device did not verify its user (UV unset)"
    der = keys.get(cred)
    if der is None:
        return "signed by a key that is not pinned (%s)" % (cred[:12] or "no credential id")
    one = Path(tempfile.mkdtemp(prefix="boardsign-"))
    try:
        (one / "pub.pem").write_text(_pem(der))
        (one / "sig").write_bytes(sig)
        (one / "msg").write_bytes(auth + hashlib.sha256(cdj).digest())
        r = subprocess.run(["openssl", "dgst", "-sha256", "-verify", str(one / "pub.pem"), "-signature", str(one / "sig"),
                            str(one / "msg")], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired) as e:
        return "the signature could not be checked (%s)" % type(e).__name__
    finally:
        shutil.rmtree(one, ignore_errors=True)
    return None if r.returncode == 0 and "Verified OK" in r.stdout else "bad signature"


# ---- the ledger: once per id ------------------------------------------------------------------------------------
def ledger_rows(gitdir):
    try:
        text = (Path(gitdir) / "claude" / LEDGER).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    out = []
    for l in text.splitlines():
        try:
            r = json.loads(l)
        except ValueError:
            continue
        if isinstance(r, dict):
            out.append(r)
    return out


def note(gitdir, eid, state, **kw):
    p = Path(gitdir) / "claude" / LEDGER
    p.parent.mkdir(parents=True, exist_ok=True)
    row = dict(kw, id=eid, state=state, t=int(time.time()))
    fd = os.open(str(p), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        os.write(fd, (json.dumps(row, sort_keys=True) + "\n").encode("utf-8"))
    finally:
        os.close(fd)


def claim(gitdir, eid, **kw):
    """Note the start of id EID, unless any row names it already: under an exclusive lock of the ledger, so two starts of
    one id never both pass. True when this call wrote the row."""
    import fcntl
    p = Path(gitdir) / "claude" / LEDGER
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(str(p) + ".lock", "a") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        if any(r.get("id") == eid for r in ledger_rows(gitdir)):
            return False
        note(gitdir, eid, "started", **kw)
        return True


def judge(common, gitdir, facts, signed, at_start, now=None, keys=None):
    """None when `signed` is the owner's passkey over this PR as it stands (`facts`: repo slug, branch, pr, head);
    else why not. At the start: younger than MAX_AGE and an id this repo never saw. At the re-judge: an id the
    start judged for this very head, and never landed."""
    if not isinstance(signed, dict) or signed.get("road") == "room":
        return "a room event never lands"
    yes = yes_for(facts, signed)
    if yes is None:
        return "no land to verify (the envelope names no id or time)"
    if not HEAD_RE.match(yes["head"]):
        return "the PR's head could not be read"
    if keys is None:
        keys, why = pinned(common)
        if why:
            return why
    now = time.time() if now is None else now
    why = verify(yes, signed.get("assertion"), keys, now=now, max_age=MAX_AGE if at_start else REJUDGE_AGE)
    if why:
        return why
    rows = [r for r in ledger_rows(gitdir) if r.get("id") == yes["id"]]
    if at_start:
        return "this land (%s) was judged here before: press land again" % yes["id"][:8] if rows else None
    if any(r.get("state") == "landed" for r in rows):
        return "this land (%s) landed already" % yes["id"][:8]
    if any(r.get("state") != "started" for r in rows):
        return "this land (%s) was refused once: press land again" % yes["id"][:8]
    if not any(r.get("head") == yes["head"] and r.get("pr") == yes["pr"] and isinstance(r.get("t"), int)
               and 0 <= now - r["t"] <= REJUDGE_AGE for r in rows):
        return "no board start judged this land (%s) for this head in the last %d s: press land again" % (yes["id"][:8], REJUDGE_AGE)
    return None
