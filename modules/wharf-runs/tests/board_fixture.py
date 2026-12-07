"""A stand-in passkey for the board land's suites (helm-board-ux S5): P-256 keys made by `openssl`, signing what a
WebAuthn authenticator signs (authenticatorData || SHA-256(clientDataJSON), ES256), and a scratch overlay whose
bootstrap.sh commits `regatta/board-keys`. No browser, no person: the browser's half was S13's probe on the owner's
Mac. Used by board_cases.py (test_autofinish_run.sh) and wharf's test_pr.sh. Every path is under the caller's
scratch folder; nothing here reads or writes a login's config dir.

    k = Key(scratch, "owner")                  # k.cred (credential id), k.word (the pinned line's word)
    a = k.sign(yes, flags=UP | UV, origin="http://localhost:8377")   # the assertion the page posts
    overlay(scratch / "overlay", [k.word])     # a git repo whose main commits the line
"""
import base64
import hashlib
import json
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "bin"))
import boardsign  # noqa: E402

UP, UV = boardsign.UP, boardsign.UV
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "init.defaultBranch=main"]


def b64u(b):
    return boardsign.b64u(b)


class Key:
    def __init__(self, scratch, name):
        self.key = Path(scratch) / ("%s.key" % name)
        subprocess.run(["openssl", "ecparam", "-genkey", "-name", "prime256v1", "-noout", "-out", str(self.key)], check=True)
        der = subprocess.run(["openssl", "ec", "-in", str(self.key), "-pubout", "-outform", "DER"], check=True,
                             capture_output=True).stdout
        self.cred = b64u(hashlib.sha256(("cred-" + name).encode()).digest()[:16])
        self.word = "%s.%s" % (self.cred, b64u(der))
        self.scratch = Path(scratch)

    def sign(self, yes, flags=UP | UV, origin="http://localhost:8377", cred=None, cross=False):
        auth = hashlib.sha256(boardsign.RP_ID.encode()).digest() + bytes([flags]) + struct.pack(">I", 1)
        cdj = json.dumps({"type": "webauthn.get", "challenge": boardsign.challenge(yes), "origin": origin,
                          "crossOrigin": cross}).encode()
        m = self.scratch / "msg.bin"
        m.write_bytes(auth + hashlib.sha256(cdj).digest())
        sig = subprocess.run(["openssl", "dgst", "-sha256", "-sign", str(self.key), str(m)], check=True,
                             capture_output=True).stdout
        return {"id": cred or self.cred, "authenticatorData": b64u(auth), "clientDataJSON": b64u(cdj), "signature": b64u(sig)}


def overlay(path, words):
    """A scratch overlay: its main's bootstrap.sh commits `regatta/board-keys <words>` (none: the key absent)."""
    path = Path(path)
    if not (path / ".git").is_dir():
        subprocess.run(GIT + ["init", "-q", "-b", "main", str(path)], check=True)
    line = ("regatta/board-keys " + " ".join(words) + "\n") if words else ""
    # the overlay's shape since 2026-11-26: the table in config_table's heredoc, config_values a filter over it
    (path / "bootstrap.sh").write_text("#!/bin/bash\nconfig_table() {\n  cat <<'EOF'\nregatta/owner Sam\n%sEOF\n}\n"
                                       "config_values() {\n  config_table | awk '{ print }'\n}\n" % line)
    subprocess.run(GIT + ["-C", str(path), "add", "bootstrap.sh"], check=True)
    subprocess.run(GIT + ["-C", str(path), "commit", "-q", "--allow-empty", "-m", "keys"], check=True)
    return path


def config(cfg, overlay_path, words):
    """The config dir's copy: `regatta/overlay` naming the scratch overlay, `regatta/board-keys` one word a line. The
    marker makes the core ask for every key an overlay writes, so those it lacks are written too, under CFG's own
    parent (a config dir of the caller's own, never a suite's shared one: the cases copy theirs first)."""
    cfg = Path(cfg)
    (cfg / "regatta").mkdir(parents=True, exist_ok=True)
    for k, v in (("owner", "Sam"), ("guarded", "a-guarded-repo"), ("log-dir", str(cfg.parent / "logs")),
                 ("projects", str(cfg.parent / "projects"))):
        if not (cfg / "regatta" / k).exists():
            (cfg / "regatta" / k).write_text(v + "\n")
    (cfg / "regatta" / "overlay").write_text("%s\n" % overlay_path)
    f = cfg / "regatta" / "board-keys"
    if words:
        f.write_text("".join(w + "\n" for w in words))
    elif f.exists():
        f.unlink()


def yes(facts, eid, at):
    return {"v": 1, "kind": "land", "repo": facts["repo"], "branch": facts["branch"], "pr": int(facts["pr"]),
            "head": facts["head"], "id": eid, "at": int(at)}


def signed(facts, eid, at, key, **kw):
    """The file a board land hands on: the yes's id and time, and the assertion over the yes for FACTS."""
    return {"yes": {"id": eid, "at": int(at)}, "assertion": key.sign(yes(facts, eid, at), **kw), "road": "board (signed)"}
