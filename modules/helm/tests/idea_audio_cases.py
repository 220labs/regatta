"""The composer's recordings on the local server (idea-entry S9), run by test_board.sh.

The token-and-Origin route beside /action: no token, a wrong Origin, an oversized body, not a WAV, and a whole one through
the real `sparks drop --audio`, its proof bound to the upload and its road never a typed press's. No socket, no model.

    python3 idea_audio_cases.py <T> <helm/bin>
"""
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import time

T, B = sys.argv[1], sys.argv[2]
ROOT = os.path.abspath(os.path.join(B, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "modules", "regatta", "tests"))
import own_config  # noqa: E402

own_config.own(T, "test_board.sh")
WORK = Path(T) / "idea-s9"
shutil.rmtree(WORK, ignore_errors=True)
INBOX, root = WORK / "inbox", WORK / "cache"
INBOX.mkdir(parents=True)
(root / "overview").mkdir(parents=True)
for name in ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED", "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS",
             "WEEKLY_RUN", "CLAUDE_CODE_SESSION_ATTENDED", "HELM_SPARKS", "SPARKS_IN", "SPARKS_SPLIT", "SPARKS_WRITTEN"):
    os.environ.pop(name, None)
CFG = WORK / "sparks.json"
CFG.write_text(json.dumps({"inbox": str(INBOX), "notes": str(WORK / "notes"), "archive": str(WORK / "archive"),
                           "split": "topics", "starts": True}), encoding="utf-8")
os.environ.update(SPARKS_CONFIG=str(CFG), HELM_ACTIONS_FILE=str(WORK / "state" / "actions.jsonl"), TMPDIR=str(WORK))
LOG = WORK / "state" / "actions.jsonl"
sys.path.insert(0, B)
import helm_render as h  # noqa: E402
import idea_capture as ic  # noqa: E402

fails = 0


def check(cond, label, detail=""):
    global fails
    print("  ok   " + label if cond else "  FAIL %s: %s" % (label, detail))
    fails += 0 if cond else 1


def wav(n=1600, rate=16000, channels=1, bits=16, fill=b"\1\2"):
    data = fill * n
    return (b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVEfmt " + struct.pack(
        "<IHHIIHH", 16, 1, channels, rate, rate * channels * bits // 8, channels * bits // 8, bits)
        + b"data" + struct.pack("<I", len(data)) + data)


H, tok, _ = h._serve_handler(root, 43221, token="tk-s9")


def post(body, eid="rec-1", path="/idea-audio", **over):
    hd = {"Origin": "http://localhost:43221", "X-Helm-Token": tok, "X-Idea-Id": eid, "Content-Length": str(len(body))}
    hd.update({k.replace("_", "-"): v for k, v in over.items()})
    req = H.__new__(H)
    req.path, req.command, req.rfile, req.wfile = path, "POST", io.BytesIO(body), io.BytesIO()
    req.headers = {k: v for k, v in hd.items() if v is not None}
    code = []
    req.send_response = lambda c, *_: code.append(c)
    req.send_header = lambda *_: None
    req.end_headers = lambda: None
    req.do_POST()
    return code[0], json.loads(req.wfile.getvalue().decode("utf-8")), req.rfile.tell()


def dropped():
    return sorted(p for p in INBOX.iterdir() if not p.name.startswith("."))


W = wav()
CASES = [
    ("no token", 403, post(W, X_Helm_Token=None)),
    ("a wrong token", 403, post(W, X_Helm_Token="tk-s8")),
    ("a wrong Origin", 403, post(W, Origin="https://example.invalid")),
    ("no Origin", 403, post(W, Origin=None)),
    ("a token in the address alone", 403, post(W, path="/idea-audio?token=tk-s9", X_Helm_Token=None)),
    ("a length over the cap", 413, post(W, Content_Length=str(ic.IDEA_AUDIO_MAX + 1))),
    ("no length", 411, post(W, Content_Length=None)),
    ("a negative length", 411, post(W, Content_Length="-1")),
    ("a body cut short", 400, post(W[:-2], Content_Length=str(len(W)))),
    ("no idea id", 400, post(W, X_Idea_Id=None)),
    ("an id that is no id", 400, post(W, eid="a b")),
    ("words, not a WAV", 415, post(b"an idea in words, longer than a WAV's own header is")),
    ("an empty body", 415, post(b"")),
    ("a WAV with no sound in it", 415, post(wav(0))),
    ("a stereo WAV", 415, post(wav(channels=2))),
    ("a WAV whose data is cut", 415, post(W[:-2])),
    ("a WAV with more after its data", 415, post(W + b"more")),
]
for label, want, (code, body, _n) in CASES:
    check(code == want and body["ok"] is False and body["error"], "%s -> %d" % (label, want), (code, body))
check(not dropped() and not ic.proofs_path(LOG).exists() and not LOG.exists(), "a refused upload drops nothing and leaves no record", dropped())
check(post(W, Origin="https://example.invalid")[2] == 0, "another page's body is never read")
check(post(W, X_Helm_Token="old")[2] == len(W), "a body with an old token is read past, so the page reads the 403 and takes the new token")

code, body, _ = post(W)
rcpt, files = body["receipts"]["rec-1"], dropped()
check(code == 200 and rcpt["state"] == "kept" and rcpt["key"] == "idea:rec-1" and "whisper" in rcpt["detail"] and "nothing started" in rcpt["detail"],
      "a whole recording is kept: its words are unread, so it is never queued", rcpt)
check(len(files) == 1 and files[0].suffix == ".wav" and files[0].read_bytes() == W, "sparks drop took the sound byte for byte", files)
side = json.loads((INBOX / (".%s.drop.json" % files[0].name)).read_text(encoding="utf-8"))
check(side == {"source": "board"}, "its road is the board, with no start of its own", side)
check(str(WORK) not in json.dumps(body) and not list(WORK.glob("helm-idea-*")), "no path in the receipt and no copy left in the temp folder", body)
sha = hashlib.sha256(W).hexdigest()
proof = ic.find_proof(LOG, drop_file=files[0].name, file_sha256=sha)
check(proof and proof["road"] == ic.AUDIO_ROAD != "board (signed)" and proof["token_verified"] is True and proof["text_sha256"] == sha
      and proof["start"] is None and proof["origin"] == "http://localhost:43221" and tok not in json.dumps(proof),
      "S13 finds one proof by the dropped file, bound to the upload, on a road of its own", proof)
key = bytes.fromhex(ic.proofs_key_path(LOG).read_text(encoding="utf-8").strip())


def signed(**over):
    rec = dict(proof, **over)
    rec["mac"] = ic._proof_mac(rec, key)
    return ic.verify_proof(rec, LOG)


check(signed() and not signed(file_sha256="0" * 64) and not signed(start="now") and not signed(token_verified=False),
      "a record whose file is not its upload, that names a start, or with no token is no recording's proof")

# Sparks reads the drop as speech, so S15's wait holds on a signed board too
probe = subprocess.run([sys.executable, "-c", (
    "import sys, importlib.util, importlib.machinery, datetime as dt, pathlib\n"
    "sys.argv = ['sparks', '--help']\n"
    "l = importlib.machinery.SourceFileLoader('sparks_s9', %r)\n"
    "m = importlib.util.module_from_spec(importlib.util.spec_from_loader('sparks_s9', l)); l.exec_module(m)\n"
    "meta = m.startword.read_drop_meta(pathlib.Path(%r))\n"
    "print(m.extract_start('Add CSV export. Cast off now.', dt.datetime.now(), False, meta)[1])"
) % (os.path.join(ROOT, "modules", "sextant", "bin", "sparks"), str(files[0]))], capture_output=True, text=True, check=False)
stamp = json.loads((probe.stdout.strip().splitlines() or ["{}"])[-1] or "{}")
check(stamp.get("mode") == "spoken" and stamp.get("road") == "board", "a start word said into it is stamped spoken", (stamp, probe.stderr[-300:]))

now = int(time.time())
for i, (said, kept) in enumerate(((now - 420, True), (now + 3600, False), (now - 8 * 86400, False), ("soon", False), (None, False))):
    r, want = post(W, eid="said-%d" % i, X_Idea_At=None if said is None else str(said))[1]["receipts"]["said-%d" % i], said if kept else now
    p = INBOX / str((ic.find_proof(LOG, eid="said-%d" % i) or {}).get("drop_file"))
    check(r["state"] == "kept" and abs(p.stat().st_mtime - want) < (1 if kept else 60), "a recording said at %s is dated %s" % (
        "7 min ago" if kept else said and "a time that cannot be" or "no time", "then" if kept else "when it is filed"), (r, p.stat().st_mtime, want))
    p.unlink()
    (INBOX / (".%s.drop.json" % p.name)).unlink()
tempfile.tempdir = None   # this suite's own TMPDIR, whatever an import read before it was set
old, young, other = (WORK / n for n in ("helm-idea-old.wav", "helm-idea-young.wav", "else.wav"))
for p in (old, young, other):
    p.write_bytes(W)
os.utime(old, (now - 61, now - 61))
os.utime(other, (now - 999, now - 999))
check(ic.sweep_recordings() == 1 and not old.exists() and young.exists() and other.exists(), "a recording an ended server left is swept once no drop can still read it")
young.unlink()

again = post(W)[1]["receipts"]["rec-1"]
check(again["state"] == "kept" and again["detail"] == rcpt["detail"] and len(dropped()) == 1, "the same send again reads its first answer, and nothing is dropped twice", again)
other = post(wav(fill=b"\3\4"))[1]["receipts"]["rec-1"]
check(other["state"] == "refused" and "used before" in other["why"] and len(dropped()) == 1, "another recording under that id is refused", other)
h.append_local_action(ic.post_envelope({"id": "rec-1", "kind": "idea", "text": "Words under a recording's id"}, tok, "http://localhost:43221"), root, strict=True)
res = h.act_drain(root=root)["receipts"].get("rec-1") or {}
check(res.get("state") == "refused" and len(dropped()) == 1, "typed words under a recording's id are refused", res)

stub = WORK / "sparks-stub.py"
os.environ["HELM_SPARKS"] = str(stub)
stub.write_text("import sys\nprint('sparks drop: no inbox at /x/y', file=sys.stderr)\nsys.exit(2)\n", encoding="utf-8")
r = post(W, eid="rec-2")[1]["receipts"]["rec-2"]
check(r["state"] == "refused" and "inbox folder is missing" in r["why"] and "/x/y" not in r["why"], "a drop that filed nothing is refused, so the page may send it as a new idea", r)
check(post(W, eid="rec-2")[1]["receipts"]["rec-2"]["state"] == "refused", "and its id stays refused")
stub.write_text("print('no answer that reads')\n", encoding="utf-8")
r = post(W, eid="rec-3")[1]["receipts"]["rec-3"]
r2 = post(W, eid="rec-3")[1]["receipts"]["rec-3"]
check(r["state"] == r2["state"] == "kept" and r["detail"] == r2["detail"] == ic.DROP_UNKNOWN and ic.find_proof(LOG, eid="rec-3") is None,
      "a drop with no answer may be filed: it is never dropped again and has no proof", (r, r2))
os.environ.pop("HELM_SPARKS")
os.environ["WEEKLY_RUN"] = "1"
r, before = post(W, eid="rec-4")[1]["receipts"]["rec-4"], len(dropped())
rec = ic.find_proof(LOG, eid="rec-4")
check(r["state"] == "kept" and before == 2 and rec and rec["token_verified"] is False and rec["road"] == r["road"] == "unattended",
      "an unattended server's recording is filed with no capture proof", (r, rec))

print("idea audio cases: %s" % ("%d FAILED" % fails if fails else "all passed"))
sys.exit(1 if fails else 0)
