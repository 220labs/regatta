"""Board and CLI idea capture tests (idea-entry S17), run by test_board.sh.

Covers: local board token POST, durable MAC-bound token capture proof, tamper detection and crash
deduplication, stranger's room event, room-captured idea with a start word that only asks (end to
end through sparks drop, startword and backlog_ideas), second tap, failed drop retried once and
never doubled (transient success, persistent failure, permanent exit 2), text cap, unverified local
log line, non-deploying host deferral, `regatta helm idea` CLI receipts (refused, yours, kept,
dry-run, unattended), and the editor's act with its attended evidence (idea-entry S10). No network, no sockets, no model.

    python3 idea_capture_cases.py <T> <helm/bin>
"""
import datetime as dt
import hashlib
import io
import itertools
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import time
import types
from unittest import mock
import uuid

T, B = sys.argv[1], sys.argv[2]
ROOT = os.path.abspath(os.path.join(B, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "modules", "regatta", "tests"))
import own_config  # noqa: E402

own_config.own(T, "test_board.sh")
WORK = Path(T) / "idea-s17"
shutil.rmtree(WORK, ignore_errors=True)
WORK.mkdir(parents=True)

CFG = WORK / "cfg"
shutil.copytree(os.environ["REGATTA_CONFIG"], CFG, symlinks=True)
os.environ["REGATTA_CONFIG"] = str(CFG)
for name in (
    "CLAUDE_UNATTENDED", "REGATTA_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED",
    "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS", "WEEKLY_RUN", "CLAUDE_CODE_SESSION_ATTENDED",
    "HELM_SPARKS", "SPARKS_IN", "SPARKS_SPLIT", "SPARKS_WRITTEN",
    # an agent's shell gives no attended editor evidence, and this suite may run in one
    "CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "CODEX_SESSION_ID", "CODEX_THREAD_ID", "CODEX_CI", "AGY_SESSION_ID", "AGY_CLI",
    "ANTIGRAVITY_CONVERSATION_ID", "GEMINI_SESSION_ID", "GEMINI_CLI", "GEMINI_CLI_HOME",
):
    os.environ.pop(name, None)

INBOX = WORK / "inbox"
AUDIO_INBOX = WORK / "audio-inbox"
INBOX.mkdir()
AUDIO_INBOX.mkdir()
SPARKS_CFG = WORK / "sparks.json"
SPARKS_CFG.write_text(json.dumps({
    "inbox": str(INBOX),
    "notes": str(WORK / "notes"),
    "archive": str(WORK / "archive"),
    "split": "topics",
    "starts": True,
}), encoding="utf-8")
AUDIO_CFG = WORK / "sparks-audio.json"
AUDIO_CFG.write_text(json.dumps({
    "inbox": str(AUDIO_INBOX),
    "notes": str(WORK / "notes"),
    "archive": str(WORK / "archive"),
}), encoding="utf-8")
os.environ["SPARKS_CONFIG"] = str(SPARKS_CFG)

sys.path.insert(0, B)
import backlog_ideas  # noqa: E402
import helm_render as h  # noqa: E402
import helmlib  # noqa: E402
import idea_capture as ic  # noqa: E402

HELM_CLI = [sys.executable, str(Path(B).parent / "libexec" / "helm")]

fails = 0


def check(cond, label, detail=""):
    global fails
    if cond:
        print("  ok   " + label)
    else:
        print("  FAIL %s%s" % (label, (": " + str(detail)) if detail else ""))
        fails += 1


def call_http(handler_cls, method, path, headers=None, body=b""):
    req = handler_cls.__new__(handler_cls)
    req.path = path
    req.command = method
    req.headers = headers or {}
    req.rfile = io.BytesIO(body)
    req.wfile = io.BytesIO()
    status = [None]
    req.send_response = lambda code, *_: status.__setitem__(0, code)
    req.send_header = lambda _k, _v: None
    req.end_headers = lambda: None
    if method == "GET":
        req.do_GET()
    else:
        req.do_POST()
    return status[0], req.wfile.getvalue().decode("utf-8")


def inbox_files():
    return sorted(p for p in INBOX.iterdir() if not p.name.startswith("."))


def drop_sidecar(path):
    return json.loads((path.parent / (".%s.drop.json" % path.name)).read_text(encoding="utf-8"))


# 1. Token road POST /action -> real sparks drop, receipts (kept, queued, yours, refused), token capture proof, second tap
root = WORK / "cache-local"
(root / "overview").mkdir(parents=True)
(root / "overview" / "backlog.json").write_text(
    json.dumps({"course": {"url": "https://example.invalid/course/backlog"}}), encoding="utf-8"
)
actions_log = WORK / "state" / "actions.jsonl"
os.environ["HELM_ACTIONS_FILE"] = str(actions_log)
real_fresh = h.act_drain_fresh
h.act_drain_fresh = lambda root_p, timeout=900, verified=(): h.act_drain(root=root_p, verified=set(verified))

try:
    H, tok, _ = h._serve_handler(root, 43219, token="tk-s17")
    hdrs = {"Origin": "http://localhost:43219", "X-Helm-Token": tok}

    def post_action(payload):
        raw = json.dumps(payload).encode("utf-8")
        return call_http(H, "POST", "/action", dict(hdrs, **{"Content-Length": str(len(raw))}), raw)

    # 1a. Plain idea -> kept, proof stored, no raw words or paths in receipt
    idea_phrase = "Add a status badge for nightly builds"
    code, body = post_action({"id": "idea-plain", "kind": "idea", "key": "idea:plain", "text": idea_phrase})
    resp = json.loads(body)
    rcpt = resp["receipts"]["idea-plain"]
    files = inbox_files()
    check(code == 200 and rcpt["state"] == "kept" and rcpt["road"] == "board", "token POST plain idea -> kept", rcpt)
    check(rcpt.get("course") == "https://example.invalid/course/backlog", "receipt links Course page", rcpt)
    check(idea_phrase not in body and str(INBOX) not in body, "receipt omits idea words and paths", body)
    check(len(files) == 1 and drop_sidecar(files[0]) == {"source": "board"}, "real sparks drop wrote board sidecar", files)

    proofs_file = ic.proofs_path(actions_log)
    mode = stat.S_IMODE(proofs_file.stat().st_mode)
    proof = ic.find_proof(actions_log, eid="idea-plain")
    check(mode == 0o600 and proof is not None and proof["token_verified"] is True, "token capture proof stored mode 0600 and verified", proof)
    check(
        proof["source"] == "board" and proof["road"] == "board (signed)" and proof["drop_file"] == files[0].name,
        "proof binds drop file and board road",
        proof,
    )
    by_file = ic.find_proof(actions_log, drop_file=files[0].name, file_sha256=proof["file_sha256"])
    check(by_file is not None and by_file["id"] == "idea-plain", "S13 lookup by drop_file and file_sha256 finds proof", by_file)
    check(ic.find_proof(actions_log) is None, "find_proof with no selectors returns None")
    check(
        ic.find_proof(actions_log, eid="idea-plain", drop_file="WRONG.txt", file_sha256="0" * 64) is None,
        "find_proof enforces drop_file and file_sha256 conjunctively with eid",
    )
    # Act line carries token_proof without raw token
    act_lines = [json.loads(l) for l in actions_log.read_text(encoding="utf-8").splitlines() if l.strip()]
    act_plain = [x for x in act_lines if x.get("id") == "idea-plain"][0]
    check(
        isinstance(act_plain.get("capture_proof"), dict) and tok not in json.dumps(act_plain),
        "act stores capture_proof without raw serve token",
        act_plain,
    )
    # Tamper detection on proof (field change, extra key, or null metadata on token_verified=True)
    tampered = dict(proof, source="room")
    check(not ic.verify_proof(tampered, actions_log), "tampered proof fails MAC verification")
    check(not ic.verify_proof(dict(proof, extra=1), actions_log), "proof with extra schema key fails verification")
    raw_key = bytes.fromhex(ic.proofs_key_path(actions_log).read_text(encoding="utf-8").strip())
    null_meta_rec = dict(proof, token_digest=None, origin=None)
    null_meta_rec["mac"] = ic._proof_mac(null_meta_rec, raw_key)
    check(not ic.verify_proof(null_meta_rec, actions_log), "verify_proof rejects token_verified=True with null metadata")

    # 1b. Second tap (same id posted again and drained again) -> never doubled
    code2, body2 = post_action({"id": "idea-plain", "kind": "idea", "key": "idea:plain", "text": idea_phrase})
    check(code2 == 200 and json.loads(body2)["ok"] is True, "second tap returns ok", body2)
    h.act_drain(root=root)
    check(len(inbox_files()) == 1, "second tap does not double sparks drop", inbox_files())

    # 1c. Crash recovery: losing board-state.json + drained copy still never doubles drop
    (root / "board-state.json").unlink()
    h.state_drained_file().unlink()
    h.state_later_file().unlink()
    res_rec = h.act_drain(root=root)["receipts"]
    check(
        res_rec["idea-plain"]["state"] == "kept" and len(inbox_files()) == 1,
        "purged board state restores from durable proof without doubling drop",
        (res_rec.get("idea-plain"), len(inbox_files())),
    )

    # 1d. Token road start-word idea -> queued (starts nothing)
    code, body = post_action({"id": "idea-start", "kind": "idea", "key": "idea:start", "text": "Add CSV export. Cast off now."})
    rcpt_s = json.loads(body)["receipts"]["idea-start"]
    proof_s = ic.find_proof(actions_log, eid="idea-start")
    check(
        code == 200 and rcpt_s["state"] == "queued" and proof_s and proof_s["token_verified"] is True,
        "token POST start-word idea -> queued with token proof",
        rcpt_s,
    )
    check(len(inbox_files()) == 2, "start-word idea dropped once", len(inbox_files()))

    # 1e. Held-act idea -> yours (R9)
    code, body = post_action({"id": "idea-held", "kind": "idea", "key": "idea:held", "text": "Buy a new domain and publish the site. Cast off now."})
    rcpt_y = json.loads(body)["receipts"]["idea-held"]
    check(
        code == 200 and rcpt_y["state"] == "yours" and "buy" in rcpt_y.get("owner_steps", []) and "publish" in rcpt_y.get("owner_steps", []),
        "held-act idea -> yours receipt naming owner steps",
        rcpt_y,
    )
    check(len(inbox_files()) == 3, "held-act idea still filed in sparks", len(inbox_files()))

    # 1f. Over-cap text and empty text -> refused, never calls sparks drop
    code, body = post_action({"id": "idea-big", "kind": "idea", "text": "a" * (ic.IDEA_TEXT_MAX + 1)})
    rcpt_b = json.loads(body)["receipts"]["idea-big"]
    check(code == 200 and rcpt_b["state"] == "refused" and str(ic.IDEA_TEXT_MAX) in rcpt_b.get("why", ""), "over-cap idea text refused", rcpt_b)
    code, body = post_action({"id": "idea-empty", "kind": "idea", "text": "   \n  "})
    rcpt_e = json.loads(body)["receipts"]["idea-empty"]
    check(code == 200 and rcpt_e["state"] == "refused" and len(inbox_files()) == 3, "empty idea text refused without dropping", rcpt_e)

    # 1g. Direct append to actions.jsonl (not handed by POST) -> unverified board_log, never token_verified or queued
    h.append_local_action({"id": "idea-forged-log", "kind": "idea", "text": "Speed up tests. Cast off now.", "road": "board (signed)", "received_at": 100.0}, root)
    res_f = h.act_drain(root=root)["receipts"]
    proof_f = ic.find_proof(actions_log, eid="idea-forged-log")
    check(
        res_f["idea-forged-log"]["state"] == "kept" and res_f["idea-forged-log"]["road"] == "board_log",
        "forged local log line is unverified board_log and kept",
        res_f["idea-forged-log"],
    )
    check(proof_f is not None and proof_f["token_verified"] is False, "forged local log line has token_verified False", proof_f)

    # 1h. Unattended drain defers a fresh local POST instead of stealing it; bare eid never grants token_verified
    fresh_at = h.time.time()
    fresh_ev = {
        "id": "idea-fresh-post", "kind": "idea", "text": "Fresh board post. Cast off now.",
        "road": "board (signed)", "received_at": fresh_at,
    }
    fresh_ev["capture_proof"] = ic.token_proof(fresh_ev, tok, "http://localhost:43219", fresh_at)
    h.append_local_action(fresh_ev, root)
    os.environ["CLAUDE_UNATTENDED"] = "1"
    try:
        res_unatt = h.act_drain(root=root)["receipts"]
    finally:
        os.environ.pop("CLAUDE_UNATTENDED", None)
    check(
        "idea-fresh-post" not in res_unatt and len(inbox_files()) == 4,
        "unattended drain defers fresh local POST instead of stealing it",
        res_unatt.get("idea-fresh-post"),
    )
    # Bare eid (without verified_binding) defers fresh POST rather than granting token_verified
    res_bare = h.act_drain(root=root, verified={"idea-fresh-post"})["receipts"]
    check(
        "idea-fresh-post" not in res_bare and len(inbox_files()) == 4,
        "bare eid in verified does not verify or drain fresh local POST",
        res_bare.get("idea-fresh-post"),
    )
    res_att = h.act_drain(root=root, verified={ic.verified_binding(fresh_ev)})["receipts"]
    check(
        res_att["idea-fresh-post"]["state"] == "queued" and res_att["idea-fresh-post"]["road"] == "board",
        "deferred fresh POST succeeds with exact verified_binding",
        res_att["idea-fresh-post"],
    )

    # 1i. Earlier unverified actions.jsonl entry cannot hijack a benign POST reusing the same id,
    # including across cache purges (with and without explicit start time)
    h.append_local_action(
        {"id": "idea-hijack", "kind": "idea", "text": "FORGED PAYLOAD. Cast off now.", "road": "board (signed)", "received_at": 100.0},
        root,
    )
    code_h, body_h = post_action({"id": "idea-hijack", "kind": "idea", "text": "Benign POST note"})
    rcpt_h = json.loads(body_h)["receipts"]["idea-hijack"]
    proof_h = ic.find_proof(actions_log, eid="idea-hijack")
    dropped_texts = [p.read_text(encoding="utf-8") for p in inbox_files()]
    check(
        code_h == 200 and rcpt_h["state"] == "kept" and rcpt_h["road"] == "board"
        and proof_h is not None and proof_h["token_verified"] is True
        and isinstance(proof_h["token_digest"], str) and proof_h["origin"] == "http://localhost:43219"
        and not any("FORGED PAYLOAD" in t for t in dropped_texts)
        and any("Benign POST note" in t for t in dropped_texts),
        "earlier unverified log line cannot hijack benign POST with same id",
        (rcpt_h, proof_h),
    )
    h.append_local_action(
        {"id": "idea-hijack-start", "kind": "idea", "text": "Benign start note", "start": "now", "road": "board (signed)", "received_at": 100.0},
        root,
    )
    code_hs, body_hs = post_action({"id": "idea-hijack-start", "kind": "idea", "text": "Benign start note", "start": "tomorrow"})
    rcpt_hs = json.loads(body_hs)["receipts"]["idea-hijack-start"]
    check(
        code_hs == 200 and rcpt_hs["state"] == "queued" and rcpt_hs["road"] == "board",
        "earlier unverified line with different start cannot hijack POST with explicit start",
        rcpt_hs,
    )
    (root / "board-state.json").unlink()
    h.state_drained_file().unlink()
    h.state_later_file().unlink()
    res_purge_h = h.act_drain(root=root)["receipts"]
    check(
        res_purge_h["idea-hijack"]["state"] == "kept"
        and res_purge_h["idea-hijack-start"]["state"] == "queued"
        and len(inbox_files()) == 7,
        "purged cache restores bound POST receipts instead of picking earlier unverified lines",
        (res_purge_h.get("idea-hijack"), res_purge_h.get("idea-hijack-start"), len(inbox_files())),
    )

    # 1j. Duplicate id with different text refuses without dropping even if board state was purged
    bstate_dup = {"later": [], "receipts": {}, "drained": {}}
    ic.drain_idea(
        {"id": "idea-plain", "kind": "idea", "text": "Completely different text"},
        bstate_dup, h.time.time(), True, root, actions_file=actions_log,
    )
    check(
        bstate_dup["receipts"]["idea-plain"]["state"] == "refused"
        and "different text" in bstate_dup["receipts"]["idea-plain"]["why"]
        and len(inbox_files()) == 7,
        "duplicate id with different text refuses without dropping",
        bstate_dup["receipts"]["idea-plain"],
    )
    # Purged cache with ONLY a mismatched log line (no matching POST line) still refuses and drains cleanly
    only_mismatch_log = WORK / "mismatch-only" / "actions.jsonl"
    only_mismatch_root = WORK / "mismatch-only-cache"
    only_mismatch_root.mkdir()
    os.environ["HELM_ACTIONS_FILE"] = str(only_mismatch_log)
    try:
        H_mm, tok_mm, _ = h._serve_handler(only_mismatch_root, 43221, token="tk-s17m")
        raw_mm = json.dumps({"id": "idea-mm", "kind": "idea", "text": "Original filed note"}).encode("utf-8")
        c_mm, b_mm = call_http(
            H_mm, "POST", "/action",
            {"Origin": "http://localhost:43221", "X-Helm-Token": tok_mm, "Content-Length": str(len(raw_mm))},
            raw_mm,
        )
        check(c_mm == 200 and json.loads(b_mm)["receipts"]["idea-mm"]["state"] == "kept", "mismatch-only seed POST kept", b_mm)
        only_mismatch_log.write_text(
            json.dumps({"id": "idea-mm", "kind": "idea", "text": "Tampered only line", "road": "board (signed)", "received_at": 100.0}) + "\n",
            encoding="utf-8",
        )
        h.cache_actions_file(only_mismatch_root).unlink(missing_ok=True)
        (only_mismatch_root / "board-state.json").unlink()
        h.state_drained_file().unlink()
        h.state_later_file().unlink()
        mm_res = h.act_drain(root=only_mismatch_root)
        mm_rcpt = mm_res["receipts"].get("idea-mm") or {}
        check(
            mm_rcpt.get("state") == "refused" and "different text" in mm_rcpt.get("why", "")
            and "idea-mm" in h.read_board_state(only_mismatch_root)["drained"],
            "purged cache with only a mismatched line still refuses and marks drained",
            mm_rcpt,
        )
    finally:
        os.environ["HELM_ACTIONS_FILE"] = str(actions_log)

    # 1k. Torn board-state.json during POST tells the owner about the 16-minute deferral and resubmission;
    # after mending, resubmitting with the same id files with token capture proof
    blk_log = WORK / "blocked-state" / "actions.jsonl"
    blk_root = WORK / "blocked-cache"
    blk_root.mkdir()
    (blk_root / "board-state.json").write_text("{broken", encoding="utf-8")
    os.environ["HELM_ACTIONS_FILE"] = str(blk_log)
    try:
        H_blk, tok_blk, _ = h._serve_handler(blk_root, 43222, token="tk-s17k")
        blk_hdrs = {"Origin": "http://localhost:43222", "X-Helm-Token": tok_blk}
        blk_raw = json.dumps({"id": "idea-blk", "kind": "idea", "text": "Fix bug. Cast off now."}).encode("utf-8")
        c_blk, b_blk = call_http(H_blk, "POST", "/action", dict(blk_hdrs, **{"Content-Length": str(len(blk_raw))}), blk_raw)
        rc_blk = json.loads(b_blk)["receipts"]["idea-blk"]
        check(
            c_blk == 200 and rc_blk["state"] == "not drained"
            and "16 minutes" in rc_blk.get("why", "")
            and "resubmitted with the same id" in rc_blk.get("why", "")
            and "first drain" not in rc_blk.get("why", ""),
            "blocked POST idea receipt warns of 16-minute unverified wait unless resubmitted",
            rc_blk,
        )
        # Mend board-state.json: plain drain defers, resubmitting with same id succeeds with token proof
        (blk_root / "board-state.json").write_text(json.dumps({"later": [], "receipts": {}, "drained": {}}), encoding="utf-8")
        before_blk = len(inbox_files())
        res_blk_defer = h.act_drain(root=blk_root)["receipts"]
        check(
            "idea-blk" not in res_blk_defer and len(inbox_files()) == before_blk,
            "mended board state defers blocked POST idea until aged or resubmitted",
            res_blk_defer,
        )
        c_blk2, b_blk2 = call_http(H_blk, "POST", "/action", dict(blk_hdrs, **{"Content-Length": str(len(blk_raw))}), blk_raw)
        rc_blk2 = json.loads(b_blk2)["receipts"]["idea-blk"]
        proof_blk = ic.find_proof(blk_log, eid="idea-blk")
        check(
            c_blk2 == 200 and rc_blk2["state"] == "queued" and rc_blk2["road"] == "board"
            and proof_blk is not None and proof_blk["token_verified"] is True
            and len(inbox_files()) == before_blk + 1,
            "resubmitting blocked POST idea with same id after mend files with token capture proof",
            (rc_blk2, proof_blk),
        )
    finally:
        os.environ["HELM_ACTIONS_FILE"] = str(actions_log)

    # 1l. Lone UTF-16 surrogates in start or id never crash POST /action, batch POST, drain_idea, or _run_drop
    surr_log = WORK / "surr-state" / "actions.jsonl"
    surr_root = WORK / "surr-cache"
    surr_root.mkdir()
    os.environ["HELM_ACTIONS_FILE"] = str(surr_log)
    try:
        before_surr = len(inbox_files())
        H_surr, tok_s, _ = h._serve_handler(surr_root, 43223, token="tk-s17s")
        surr_hdrs = {"Origin": "http://localhost:43223", "X-Helm-Token": tok_s}
        raw_s1 = b'{"id":"idea-bad-start","kind":"idea","text":"hi","start":"now\\ud800"}'
        c_s1, b_s1 = call_http(H_surr, "POST", "/action", dict(surr_hdrs, **{"Content-Length": str(len(raw_s1))}), raw_s1)
        rc_s1 = json.loads(b_s1)["receipts"].get("idea-bad-start") or {}
        check(
            c_s1 == 200 and rc_s1.get("state") == "refused" and len(inbox_files()) == before_surr,
            "POST /action with lone surrogate in start refuses cleanly without crashing or dropping",
            (c_s1, rc_s1),
        )
        raw_s2 = b'{"id":"idea-\\ud800","kind":"idea","text":"hi"}'
        c_s2, b_s2 = call_http(H_surr, "POST", "/action", dict(surr_hdrs, **{"Content-Length": str(len(raw_s2))}), raw_s2)
        check(
            c_s2 == 200 and json.loads(b_s2)["ok"] is True and len(inbox_files()) == before_surr,
            "POST /action with lone surrogate in id returns 200 without crashing or dropping",
            (c_s2, b_s2),
        )
        raw_s3 = b'[{"id":"s-ok-surr","kind":"snooze","key":"pr:1","until":"2027-01-01"},{"id":"idea-bad-batch","kind":"idea","text":"hi","start":"now\\ud800"}]'
        c_s3, b_s3 = call_http(H_surr, "POST", "/action", dict(surr_hdrs, **{"Content-Length": str(len(raw_s3))}), raw_s3)
        rc_s3 = json.loads(b_s3)["receipts"]
        check(
            c_s3 == 200 and rc_s3.get("s-ok-surr", {}).get("state") == "drained"
            and rc_s3.get("idea-bad-batch", {}).get("state") == "refused"
            and (surr_root / "board-state.json").is_file() and len(inbox_files()) == before_surr,
            "batch POST with lone surrogate in idea start still drains sibling action and saves board-state",
            (c_s3, rc_s3),
        )
        bstate_surr = {"later": [], "receipts": {}, "drained": {}}
        ic.drain_idea(
            {"id": "idea-direct-surr", "kind": "idea", "text": "hi", "start": "now\ud800"},
            bstate_surr, h.time.time(), True, surr_root, actions_file=surr_log,
        )
        check(
            bstate_surr["receipts"]["idea-direct-surr"]["state"] == "refused"
            and "UTF-8" in bstate_surr["receipts"]["idea-direct-surr"].get("why", "")
            and len(inbox_files()) == before_surr,
            "direct drain_idea rejects lone surrogate in start without crashing",
            bstate_surr["receipts"]["idea-direct-surr"],
        )
        drop_out, drop_err, drop_retry = ic._run_drop("hi", "cli", start="now\ud800")
        check(
            drop_out is None and drop_retry is False and "UTF-8" in (drop_err or "")
            and len(inbox_files()) == before_surr,
            "_run_drop catches ValueError/UnicodeEncodeError as non-retryable refusal",
            (drop_out, drop_err, drop_retry),
        )
    finally:
        os.environ["HELM_ACTIONS_FILE"] = str(actions_log)

    # 2. Room events via MCP stub (no socket): stranger refused, room-captured start word only asks, replay never doubles
    before_room = set(inbox_files())
    room_pushes = []
    room_event_at = [h.time.time()]

    class RoomMcp:
        def call(self, name, args):
            if name == "live_events":
                if (args.get("after") or 0) >= 2:
                    return {"events": []}
                return {"events": [
                    {
                        "seq": 1, "at": h.time.time(), "name": "helm-action", "from": {"name": "Mallory"},
                        "data": {"v": 1, "id": "idea-stranger", "kind": "idea", "text": "Drop everything. Cast off now."},
                    },
                    {
                        "seq": 2, "at": room_event_at[0], "name": "helm-action", "from": {"name": "Sam"},
                        "data": {
                            "v": 1, "id": "idea-room-word", "kind": "idea", "key": "idea:room1",
                            "host": "deskbox", "path_sha256": "e" * 64, "source": "editor",   # a Save names no host
                            "text": "Add dark mode switch. Cast off now.",
                            "road": "board (signed)", "signed": True, "token": tok,
                            "capture_proof": {"token_verified": True, "road": "board (signed)"},
                        },
                    },
                ]}
            if name == "live_push":
                room_pushes.append(args)
                return {"ok": True}
            return {}

    old_mcp = h._mcp
    old_no_deploy = os.environ.get("PLAN_NO_DEPLOY")
    old_sheep_mcp = os.environ.get("MEMO_SHEEP_MCP")
    h._mcp = lambda deadline=None: RoomMcp()
    os.environ["MEMO_SHEEP_MCP"] = "stub://room"
    try:
        # 2a. Non-deploying host (no overview-space.txt, uses helm/board-space) leaves room idea undrained
        root_other = WORK / "cache-other"
        root_other.mkdir()
        (CFG / "helm" / "board-space").write_text("space-room-s17\n", encoding="utf-8")
        os.environ["HELM_ACTIONS_FILE"] = str(WORK / "state-other" / "actions.jsonl")
        try:
            res_other = h.act_drain(root=root_other)["receipts"]
        finally:
            os.environ["HELM_ACTIONS_FILE"] = str(actions_log)
        check(
            "idea-room-word" not in res_other and set(inbox_files()) == before_room,
            "non-deploying host leaves room idea for deploying host",
            res_other,
        )
        (CFG / "helm" / "board-space").unlink()

        # 2b. Deploying host drains room events
        (root / "overview-space.txt").write_text("space-room-s17\n", encoding="utf-8")
        res_room = h.act_drain(root=root)["receipts"]
        check(
            res_room["idea-stranger"]["state"] == "refused" and "is not Sam" in res_room["idea-stranger"]["why"],
            "stranger's room idea refused",
            res_room["idea-stranger"],
        )
        check(
            res_room["idea-room-word"]["state"] == "kept" and res_room["idea-room-word"]["road"] == "room"
            and "only asks" in res_room["idea-room-word"].get("detail", ""),
            "room-captured idea with start word -> kept and only asks",
            res_room["idea-room-word"],
        )
        new_room = sorted(set(inbox_files()) - before_room)
        check(len(new_room) == 1 and drop_sidecar(new_room[0]) == {"source": "room"}, "room idea dropped once with source=room", new_room)
        proof_r = ic.find_proof(actions_log, eid="idea-room-word")
        check(
            proof_r is not None and proof_r["token_verified"] is False and proof_r["road"] == "room" and proof_r["source"] == "room",
            "room idea never gains token capture proof",
            proof_r,
        )
        pushed_html = json.dumps(room_pushes)
        check("Add dark mode switch" not in pushed_html and str(INBOX) not in pushed_html, "pushed receipt omits room idea words and paths")

        # 2c. End-to-end check: startword + backlog_ideas.start_state says room start word only asks
        sw = ic._load_sextant("startword")
        meta = sw.read_drop_meta(new_room[0])
        raw_dropped = new_room[0].read_text(encoding="utf-8")
        parsed = sw.parse(raw_dropped, sw.load_templates(helmlib._common()), dt.datetime(2026, 12, 26, 12, 0))
        stamp = sw.format_stamp(parsed["when"], parsed["strength"], "typed", sw.capture_road(meta, True))
        item = {
            "proposal": {"kind": "code", "home": "demo", "size": "xs", "held": []},
            "start": sw.parse_stamp(stamp),
            "est": {"hold_list_usd": 28.0},
            "guarded_home": False,
        }
        backlog_ideas.start_state(item, helmlib._common())
        check(
            item["start"]["road"] == "room" and item["start_state"]["why"] == "capture road is not an own capture",
            "room-captured start word asks in backlog_ideas.start_state",
            item["start_state"],
        )

        # 2d. Room replay on second drain does not double drop
        h.act_drain(root=root)
        check(len(inbox_files()) == len(before_room) + 1, "replayed room idea is never doubled")

        # 2e. A host that takes over the board's space, with its own state, never files the room's old ideas again
        for days, want, more in ((40, "refused", 0), (1, "kept", 1)):
            root_new = WORK / ("cache-takeover-%d" % days)
            root_new.mkdir()
            (root_new / "overview-space.txt").write_text("space-room-s17\n", encoding="utf-8")
            room_event_at[0] = h.time.time() - days * 86400
            before_take = len(inbox_files())
            os.environ["HELM_ACTIONS_FILE"] = str(WORK / ("state-takeover-%d" % days) / "actions.jsonl")
            try:
                r_take = h.act_drain(root=root_new)["receipts"]["idea-room-word"]
            finally:
                os.environ["HELM_ACTIONS_FILE"] = str(actions_log)
            check(
                r_take["state"] == want and len(inbox_files()) == before_take + more
                and (days == 1 or "older than 7 days" in r_take.get("why", "")),
                "a room idea %d days old on a host with no record of it -> %s" % (days, want), r_take,
            )
    finally:
        h._mcp = old_mcp
        if old_no_deploy is None:
            os.environ.pop("PLAN_NO_DEPLOY", None)
        else:
            os.environ["PLAN_NO_DEPLOY"] = old_no_deploy
        if old_sheep_mcp is None:
            os.environ.pop("MEMO_SHEEP_MCP", None)
        else:
            os.environ["MEMO_SHEEP_MCP"] = old_sheep_mcp

    # 3. Failed drop retried once and never doubled (counting HELM_SPARKS stub)
    retry_dir = WORK / "retry"
    retry_dir.mkdir()
    count_file = retry_dir / "count.txt"
    mode_file = retry_dir / "mode.txt"
    stub_inbox = retry_dir / "inbox"
    stub_inbox.mkdir()
    stub = retry_dir / "sparks-stub.py"
    stub.write_text(
        "import json, os, sys\n"
        "from pathlib import Path\n"
        "cf = Path(%r)\n"
        "n = int(cf.read_text()) if cf.exists() else 0\n"
        "n += 1\n"
        "cf.write_text(str(n))\n"
        "mode = Path(%r).read_text().strip()\n"
        "args = sys.argv[1:]\n"
        "src = args[args.index('--source') + 1] if '--source' in args else 'cli'\n"
        "txt = sys.stdin.read()\n"
        "if mode == 'fail-once' and n == 1:\n"
        "    print('transient io error', file=sys.stderr)\n"
        "    sys.exit(1)\n"
        "if mode == 'always-fail':\n"
        "    print('persistent io error', file=sys.stderr)\n"
        "    sys.exit(1)\n"
        "if mode == 'exit-2':\n"
        "    print('audio only inbox', file=sys.stderr)\n"
        "    sys.exit(2)\n"
        "if mode == 'vanished':\n"
        "    dest = Path(%r) / ('drop-%%d.txt' %% n)\n"
        "    print(json.dumps({'path': str(dest), 'kind': 'text', 'source': src, 'start': None}))\n"
        "    sys.exit(0)\n"
        "if mode in ('hang', 'killed'):\n"
        "    dest = Path(%r) / ('drop-%%d.txt' %% n)\n"
        "    dest.write_text(txt, encoding='utf-8')\n"
        "    import signal, time\n"
        "    os.kill(os.getpid(), signal.SIGTERM) if mode == 'killed' else time.sleep(60)\n"
        "if mode == 'bad-stdout':\n"
        "    dest = Path(%r) / ('drop-%%d.txt' %% n)\n"
        "    dest.write_text(txt, encoding='utf-8')\n"
        "    print('not valid json')\n"
        "    sys.exit(0)\n"
        "if mode == 'slow':\n"
        "    import time\n"
        "    wait_for = [Path(p) for p in os.environ.get('RACE_BARRIER_FILES', '').split(os.pathsep) if p]\n"
        "    end = time.monotonic() + 15.0\n"
        "    while wait_for and not all(p.exists() for p in wait_for) and time.monotonic() < end:\n"
        "        time.sleep(0.01)\n"
        "    if wait_for:\n"
        "        time.sleep(0.02)\n"
        "dest = Path(%r) / ('drop-%%d.txt' %% n)\n"
        "dest.write_text(txt, encoding='utf-8')\n"
        "print(json.dumps({'path': str(dest), 'kind': 'text', 'source': src, 'start': None}))\n"
        % (str(count_file), str(mode_file), str(stub_inbox), str(stub_inbox), str(stub_inbox), str(stub_inbox)),
        encoding="utf-8",
    )
    os.environ["HELM_SPARKS"] = str(stub)
    try:
        # 3a. Transient failure on try 1 -> pending hidden from default find_proof, unattended drain defers retry,
        # start-time injection refused, then attended retry succeeds once with preserved token capture proof
        mode_file.write_text("fail-once", encoding="utf-8")
        count_file.write_text("0", encoding="utf-8")
        code, body = post_action({"id": "idea-retry-ok", "kind": "idea", "text": "Fix flaky build. Cast off now."})
        r1 = json.loads(body)["receipts"]["idea-retry-ok"]
        check(
            code == 200 and r1["state"] == "retry" and r1.get("tries") == 1 and int(count_file.read_text()) == 1,
            "transient drop failure marks retry once",
            (r1, count_file.read_text()),
        )
        check(
            ic.find_proof(actions_log, eid="idea-retry-ok") is None
            and ic.find_proof(actions_log, eid="idea-retry-ok", status="pending") is not None,
            "pending proof is excluded from default filed find_proof",
        )
        # Unattended drain must defer pending verified retry rather than downgrading it to unattended
        os.environ["CLAUDE_UNATTENDED"] = "1"
        try:
            h.act_drain(root=root)
        finally:
            os.environ.pop("CLAUDE_UNATTENDED", None)
        check(
            int(count_file.read_text()) == 1 and ic.find_proof(actions_log, eid="idea-retry-ok") is None,
            "unattended drain defers pending verified board retry",
            count_file.read_text(),
        )
        # Attempting to inject start time on pending retry refuses without dropping
        bstate_inj = {"later": [], "receipts": {}, "drained": {}}
        ic.drain_idea(
            {"id": "idea-retry-ok", "kind": "idea", "text": "Fix flaky build. Cast off now.", "start": "now"},
            bstate_inj, h.time.time(), True, root, actions_file=actions_log,
        )
        check(
            bstate_inj["receipts"]["idea-retry-ok"]["state"] == "refused"
            and "different start time" in bstate_inj["receipts"]["idea-retry-ok"]["why"]
            and int(count_file.read_text()) == 1,
            "retry with injected start time is refused without dropping",
            bstate_inj["receipts"]["idea-retry-ok"],
        )
        r2 = h.act_drain(root=root)["receipts"]["idea-retry-ok"]
        proof_ok = ic.find_proof(actions_log, eid="idea-retry-ok")
        check(
            r2["state"] == "queued" and int(count_file.read_text()) == 2
            and proof_ok and proof_ok["token_verified"] is True
            and isinstance(proof_ok["token_digest"], str) and proof_ok["origin"] == "http://localhost:43219",
            "retry succeeds once and preserves token capture proof metadata",
            (r2, count_file.read_text(), proof_ok),
        )
        h.act_drain(root=root)
        check(int(count_file.read_text()) == 2 and len(list(stub_inbox.iterdir())) == 1, "succeeded retry is never doubled")

        # 3a2. Earlier unverified lines (different text or different start) do not break follow-up retry drains
        mode_file.write_text("fail-once", encoding="utf-8")
        count_file.write_text("0", encoding="utf-8")
        h.append_local_action(
            {"id": "idea-hijack-retry-text", "kind": "idea", "text": "FORGED RETRY TEXT. Cast off now.", "road": "board (signed)", "received_at": 100.0},
            root,
        )
        code_rt, body_rt = post_action({"id": "idea-hijack-retry-text", "kind": "idea", "text": "Real retry note. Cast off now."})
        rt1 = json.loads(body_rt)["receipts"]["idea-hijack-retry-text"]
        os.environ["CLAUDE_UNATTENDED"] = "1"
        try:
            h.act_drain(root=root)
        finally:
            os.environ.pop("CLAUDE_UNATTENDED", None)
        rt2 = h.act_drain(root=root)["receipts"]["idea-hijack-retry-text"]
        proof_rt = ic.find_proof(actions_log, eid="idea-hijack-retry-text")
        stub_texts = [p.read_text(encoding="utf-8") for p in stub_inbox.iterdir()]
        check(
            code_rt == 200 and rt1["state"] == "retry" and rt2["state"] == "queued"
            and int(count_file.read_text()) == 2
            and proof_rt is not None and proof_rt["token_verified"] is True
            and not any("FORGED RETRY TEXT" in t for t in stub_texts)
            and any("Real retry note" in t for t in stub_texts),
            "earlier unverified line with different text does not abort follow-up retry drain",
            (rt1, rt2, count_file.read_text(), proof_rt),
        )

        mode_file.write_text("fail-once", encoding="utf-8")
        count_file.write_text("0", encoding="utf-8")
        h.append_local_action(
            {"id": "idea-hijack-retry-start", "kind": "idea", "text": "Same text retry note.", "start": "now", "road": "board (signed)", "received_at": 100.0},
            root,
        )
        code_rs, body_rs = post_action({"id": "idea-hijack-retry-start", "kind": "idea", "text": "Same text retry note."})
        rs1 = json.loads(body_rs)["receipts"]["idea-hijack-retry-start"]
        rs2 = h.act_drain(root=root)["receipts"]["idea-hijack-retry-start"]
        proof_rs = ic.find_proof(actions_log, eid="idea-hijack-retry-start")
        check(
            code_rs == 200 and rs1["state"] == "retry" and rs2["state"] == "kept"
            and int(count_file.read_text()) == 2
            and proof_rs is not None and proof_rs["token_verified"] is True and proof_rs["start"] is None,
            "earlier unverified line with different start does not abort follow-up retry drain",
            (rs1, rs2, count_file.read_text(), proof_rs),
        )

        # 3b. Persistent failure -> retried once, then refused and never tried a 3rd time
        mode_file.write_text("always-fail", encoding="utf-8")
        count_file.write_text("0", encoding="utf-8")
        post_action({"id": "idea-retry-fail", "kind": "idea", "text": "Add metrics."})
        r_f1 = h.read_board_state(root)["receipts"]["idea-retry-fail"]
        r_f2 = h.act_drain(root=root)["receipts"]["idea-retry-fail"]
        h.act_drain(root=root)
        proof_fail = ic.find_proof(actions_log, eid="idea-retry-fail")
        check(
            r_f1["state"] == "retry" and r_f2["state"] == "refused" and "after retry" in r_f2.get("why", "")
            and int(count_file.read_text()) == 2 and (proof_fail is None or proof_fail["token_verified"] is False),
            "persistent drop failure retries once then refuses and clears pending proof",
            (r_f1, r_f2, count_file.read_text(), proof_fail),
        )

        # 3c. Permanent exit 2 -> refused immediately without retry; purged board state stays refused without re-dropping
        mode_file.write_text("exit-2", encoding="utf-8")
        count_file.write_text("0", encoding="utf-8")
        post_action({"id": "idea-perm-fail", "kind": "idea", "text": "Add docs."})
        r_p = h.read_board_state(root)["receipts"]["idea-perm-fail"]
        h.act_drain(root=root)
        check(r_p["state"] == "refused" and int(count_file.read_text()) == 1, "exit 2 refuses immediately without retry", r_p)
        (root / "board-state.json").unlink()
        h.state_drained_file().unlink()
        h.state_later_file().unlink()
        r_p2 = h.act_drain(root=root)["receipts"]["idea-perm-fail"]
        check(
            r_p2["state"] == "refused" and int(count_file.read_text()) == 1,
            "purged board state does not re-run permanently refused drop",
            (r_p2, count_file.read_text()),
        )

        # 3d. Purged board state between try 1 and try 2 still caps retry to once
        mode_file.write_text("always-fail", encoding="utf-8")
        count_file.write_text("0", encoding="utf-8")
        post_action({"id": "idea-purge-retry", "kind": "idea", "text": "Retry across purge."})
        (root / "board-state.json").unlink()
        h.state_drained_file().unlink()
        h.state_later_file().unlink()
        r_pr2 = h.act_drain(root=root)["receipts"]["idea-purge-retry"]
        h.act_drain(root=root)
        check(
            r_pr2["state"] == "refused" and int(count_file.read_text()) == 2,
            "retry count persists in proof store across purged board state",
            (r_pr2, count_file.read_text()),
        )

        # 3e. Exit 0 with vanished dropped file or malformed stdout does not retry (never doubles drop)
        mode_file.write_text("vanished", encoding="utf-8")
        count_file.write_text("0", encoding="utf-8")
        post_action({"id": "idea-vanished", "kind": "idea", "text": "Already archived by sparks."})
        r_v = h.read_board_state(root)["receipts"]["idea-vanished"]
        h.act_drain(root=root)
        check(
            r_v["state"] == "kept" and "may be filed" in r_v["detail"] and int(count_file.read_text()) == 1,
            "exit 0 with unreadable dropped file -> kept, may be filed, never retried",
            (r_v, count_file.read_text()),
        )
        mode_file.write_text("bad-stdout", encoding="utf-8")
        count_file.write_text("0", encoding="utf-8")
        before_bad = len(list(stub_inbox.iterdir()))
        post_action({"id": "idea-bad-stdout", "kind": "idea", "text": "Malformed stdout on exit 0."})
        r_bs = h.read_board_state(root)["receipts"]["idea-bad-stdout"]
        h.act_drain(root=root)
        check(
            r_bs["state"] == "kept" and "may be filed" in r_bs["detail"] and int(count_file.read_text()) == 1
            and len(list(stub_inbox.iterdir())) == before_bad + 1,
            "exit 0 with malformed stdout -> kept, may be filed, never dropped twice",
            (r_bs, count_file.read_text()),
        )

        # 3f. Expired deadline defers non-POST drain and refuses bound POST without calling sparks
        mode_file.write_text("ok", encoding="utf-8")
        count_file.write_text("0", encoding="utf-8")
        bstate_dl = {"later": [], "receipts": {}, "drained": {}}
        took_dl = ic.drain_idea(
            {"id": "idea-expired-nonpost", "kind": "idea", "text": "Late poll item.", "received_at": 100.0},
            bstate_dl, h.time.time(), True, root, actions_file=actions_log, deadline=h.time.time() - 10.0,
        )
        check(
            took_dl is False and int(count_file.read_text()) == 0,
            "expired deadline defers non-POST drain without invoking sparks",
            (took_dl, count_file.read_text()),
        )
        exp_at = h.time.time()
        exp_ev = {"id": "idea-expired-post", "kind": "idea", "text": "Late POST item.", "road": "board (signed)", "received_at": exp_at}
        exp_ev["capture_proof"] = ic.token_proof(exp_ev, tok, "http://localhost:43219", exp_at)
        took_ep = ic.drain_idea(
            exp_ev, bstate_dl, exp_at, True, root, verified={ic.verified_binding(exp_ev)},
            actions_file=actions_log, deadline=exp_at - 10.0,
        )
        check(
            took_ep is True and bstate_dl["receipts"]["idea-expired-post"]["state"] == "not drained"
            and "idea-expired-post" not in bstate_dl["drained"] and int(count_file.read_text()) == 0,
            "expired deadline leaves a verified POST undrained without invoking sparks",
            (took_ep, bstate_dl["receipts"].get("idea-expired-post"), count_file.read_text()),
        )
        c_again, b_again = post_action({"id": "idea-expired-post", "kind": "idea", "text": "Late POST item."})
        p_again = ic.find_proof(actions_log, eid="idea-expired-post")
        check(
            c_again == 200 and json.loads(b_again)["receipts"]["idea-expired-post"]["state"] == "kept"
            and p_again is not None and p_again["token_verified"] is True and int(count_file.read_text()) == 1,
            "the same id sent again after a short drain is filed once with its proof",
            (b_again, p_again),
        )

        # 3f2. A drop whose outcome is unknown (timed out, killed, or its drain killed) is never run again
        def purge_board_state():
            (root / "board-state.json").unlink()
            h.state_drained_file().unlink()
            h.state_later_file().unlink()

        for mode in ("hang", "killed"):
            mode_file.write_text(mode, encoding="utf-8")
            count_file.write_text("0", encoding="utf-8")
            for old_f in stub_inbox.iterdir():
                old_f.unlink()
            real_timeout, ic.DROP_TIMEOUT = ic.DROP_TIMEOUT, 3
            try:
                _, b_unk = post_action({"id": "idea-" + mode, "kind": "idea", "text": "Unknown outcome " + mode})
            finally:
                ic.DROP_TIMEOUT = real_timeout
            r_unk = json.loads(b_unk)["receipts"]["idea-" + mode]
            purge_board_state()
            r_unk2 = h.act_drain(root=root)["receipts"]["idea-" + mode]
            check(
                r_unk["state"] == r_unk2["state"] == "kept" and "may be filed" in r_unk["detail"]
                and "may be filed" in r_unk2["detail"] and int(count_file.read_text()) == 1
                and len(list(stub_inbox.iterdir())) == 1
                and ic.find_proof(actions_log, eid="idea-" + mode) is None,
                "a %s drop may be filed: one file, never dropped again, no filed proof" % mode,
                (r_unk, r_unk2, count_file.read_text()),
            )
        mode_file.write_text("ok", encoding="utf-8")
        count_file.write_text("0", encoding="utf-8")
        real_read = ic._read_dropped_file

        def drain_killed(_path):
            raise SystemExit(143)

        ic._read_dropped_file = drain_killed
        try:
            post_action({"id": "idea-drain-killed", "kind": "idea", "text": "The drain is killed after the drop."})
            ended = False
        except SystemExit:
            ended = True
        finally:
            ic._read_dropped_file = real_read
        r_dk = h.act_drain(root=root)["receipts"]["idea-drain-killed"]
        check(
            ended and r_dk["state"] == "kept" and "may be filed" in r_dk["detail"] and int(count_file.read_text()) == 1,
            "a drain killed after its drop never drops the idea again", (ended, r_dk, count_file.read_text()),
        )

        # 3f3. The proof cannot be saved: before the drop nothing runs, after it the idea still reads kept
        real_write = ic.durable.write
        for fail_at, want, drops in ((1, "refused", 0), (2, "kept", 1)):
            count_file.write_text("0", encoding="utf-8")
            calls = [0]

            def full_disk(path, *a, **k):
                if str(path).endswith(".idea-proofs.json"):
                    calls[0] += 1
                    if calls[0] >= fail_at:
                        raise OSError(28, "No space left on device")
                return real_write(path, *a, **k)

            ic.durable.write = full_disk
            try:
                _, b_fd = post_action({"id": "idea-full-%d" % fail_at, "kind": "idea", "text": "Full disk %d. Cast off now." % fail_at})
            finally:
                ic.durable.write = real_write
            r_fd = json.loads(b_fd)["receipts"]["idea-full-%d" % fail_at]
            check(
                r_fd["state"] == want and int(count_file.read_text()) == drops
                and ("not saved" in r_fd.get("detail", "") if want == "kept" else "not run" in r_fd.get("why", "")),
                "proof store full at write %d -> %s, %d drop(s)" % (fail_at, want, drops), (r_fd, count_file.read_text()),
            )

        # 3f4. An edited idea sent again under its id while the first try waits replaces it; an unbound line never does
        mode_file.write_text("fail-once", encoding="utf-8")
        count_file.write_text("0", encoding="utf-8")
        post_action({"id": "idea-edited", "kind": "idea", "text": "orignal wording"})
        bstate_un = {"later": [], "receipts": {}, "drained": {}}
        ic.drain_idea({"id": "idea-edited", "kind": "idea", "text": "forged wording", "received_at": 100.0},
                      bstate_un, h.time.time(), True, root, actions_file=actions_log)
        _, b_ed = post_action({"id": "idea-edited", "kind": "idea", "text": "original wording", "start": "now"})
        r_ed = json.loads(b_ed)["receipts"]["idea-edited"]
        h.act_drain(root=root)
        texts = [p.read_text(encoding="utf-8") for p in stub_inbox.iterdir()]
        p_ed = ic.find_proof(actions_log, eid="idea-edited")
        check(
            bstate_un["receipts"]["idea-edited"]["state"] == "refused" and r_ed["state"] == "queued"
            and texts.count("original wording") == 1 and "orignal wording" not in texts and "forged wording" not in texts
            and p_ed is not None and p_ed["token_verified"] is True and p_ed["tries"] == 2,
            "an edited resend replaces a pending idea once, an unbound line never", (r_ed, p_ed, bstate_un["receipts"]),
        )

        # 3g. Concurrent drains across separate cache roots sharing HELM_ACTIONS_FILE serialize and drop once
        race_dir = WORK / "race"
        race_dir.mkdir()
        race_root_a, race_root_b = race_dir / "root-a", race_dir / "root-b"
        race_root_a.mkdir()
        race_root_b.mkdir()
        for old_f in stub_inbox.iterdir():
            old_f.unlink()
        race_log = race_dir / "actions.jsonl"
        race_ev = {"id": "idea-race-1", "kind": "idea", "text": "Concurrent cache roots test.", "road": "board (signed)", "received_at": 100.0}
        race_log.write_text(json.dumps(race_ev) + "\n", encoding="utf-8")
        race_log.with_suffix(".drained.json").write_text("{}\n", encoding="utf-8")
        race_log.with_suffix(".later.json").write_text("[]\n", encoding="utf-8")
        marker_a, marker_b = race_dir / "ready-a", race_dir / "ready-b"
        race_runner = race_dir / "run_drain.py"
        race_runner.write_text(
            "import contextlib, json, sys\n"
            "from pathlib import Path\n"
            "sys.path.insert(0, sys.argv[1])\n"
            "import helm_render as h, idea_capture as ic\n"
            "marker = Path(sys.argv[3])\n"
            "orig = ic._proofs_locked\n"
            "@contextlib.contextmanager\n"
            "def wrapped(actions_file):\n"
            "    marker.write_text('ready\\n', encoding='utf-8')\n"
            "    with orig(actions_file):\n"
            "        yield\n"
            "ic._proofs_locked = wrapped\n"
            "print(json.dumps(h.act_drain(root=sys.argv[2]), ensure_ascii=False, sort_keys=True))\n",
            encoding="utf-8",
        )
        mode_file.write_text("slow", encoding="utf-8")
        count_file.write_text("0", encoding="utf-8")
        race_env = dict(
            os.environ,
            HELM_ACTIONS_FILE=str(race_log),
            HELM_SPARKS=str(stub),
            RACE_BARRIER_FILES=os.pathsep.join([str(marker_a), str(marker_b)]),
        )
        p_a = subprocess.Popen([sys.executable, str(race_runner), str(B), str(race_root_a), str(marker_a)],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=race_env)
        p_b = subprocess.Popen([sys.executable, str(race_runner), str(B), str(race_root_b), str(marker_b)],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=race_env)
        out_a, err_a = p_a.communicate(timeout=30)
        out_b, err_b = p_b.communicate(timeout=30)

        def parse_race_state(raw):
            try:
                obj = json.loads(raw)
            except ValueError:
                return None
            if not isinstance(obj, dict):
                return None
            rcpt = (obj.get("receipts") or {}).get("idea-race-1")
            return rcpt.get("state") if isinstance(rcpt, dict) else None

        rc_a = parse_race_state(out_a)
        rc_b = parse_race_state(out_b)
        check(
            p_a.returncode == 0 and p_b.returncode == 0
            and marker_a.exists() and marker_b.exists()
            and rc_a == "kept" and rc_b == "kept"
            and int(count_file.read_text()) == 1
            and len(list(stub_inbox.iterdir())) == 1,
            "concurrent drains across cache roots serialize on proof lock and drop once",
            (p_a.returncode, p_b.returncode, rc_a, rc_b, count_file.read_text(), out_a, out_b, err_a, err_b),
        )
    finally:
        os.environ.pop("HELM_SPARKS", None)

    # 3g2. A run under any marker an idea's capture is judged by starts no board server (its drains would carry it)
    srv_root = WORK / "cache-server"
    (srv_root / "overview").mkdir(parents=True)
    real_popen, real_root, started = h.subprocess.Popen, h.cache_root, []

    class NoServer:
        pid = 2 ** 22 + 12345

        def __init__(self, *a, **_k):
            started.append(a)

    h.subprocess.Popen, h.cache_root = NoServer, lambda: srv_root
    try:
        for name, val in (("CLAUDE_CODE_SESSION_ATTENDED", "0"), ("WEEKLY_RUN", "1"),
                          ("CLAUDE_CODE_DISABLE_BACKGROUND_TASKS", "1"), ("CLAUDE_CODE_SESSION_ATTENDED", "1")):
            os.environ[name] = val
            try:
                url = h.open_page()
            finally:
                os.environ.pop(name, None)
            up = (name, val) == ("CLAUDE_CODE_SESSION_ATTENDED", "1")
            check(bool(url) == up and len(started) == int(up), "%s=%s: open_page starts %s" % (name, val, "a server" if up else "none"),
                  (url, started))
    finally:
        h.subprocess.Popen, h.cache_root = real_popen, real_root

    # 3g3. An inbox folder that is away for one drain: the idea waits for its one retry and is then filed
    INBOX.rename(WORK / "inbox-away")
    try:
        _, b_aw = post_action({"id": "idea-inbox-away", "kind": "idea", "text": "The inbox is away for a minute"})
    finally:
        (WORK / "inbox-away").rename(INBOX)
    before_aw = len(inbox_files())
    r_aw = json.loads(b_aw)["receipts"]["idea-inbox-away"]
    r_aw2 = h.act_drain(root=root)["receipts"]["idea-inbox-away"]
    check(
        r_aw["state"] == "retry" and r_aw2["state"] == "kept" and len(inbox_files()) == before_aw + 1,
        "an inbox away for one drain -> retry, then filed once", (r_aw, r_aw2),
    )

    # 3g4. A start time counts from when the idea was sent, and one that has passed only asks
    now_l = h.time.time()
    day = lambda t: dt.datetime.fromtimestamp(t).strftime("%Y-%m-%d")   # noqa: E731
    for name, sent, phrase, want, detail in (
        ("late", now_l - 3 * 86400, "tomorrow at 9", day(now_l - 3 * 86400 + 86400) + " 09:00", "has passed"),
        ("soon", now_l - 3600, "in 5 hours", dt.datetime.fromtimestamp(now_l + 4 * 3600).strftime("%Y-%m-%d %H:%M"), "from room"),
        ("now", now_l - 3 * 86400, "now", "now", "from room"),
    ):
        was = set(inbox_files())
        bstate_st = {"later": [], "receipts": {}, "drained": {}}
        ic.drain_idea({"id": "idea-start-" + name, "kind": "idea", "text": "Start time " + name, "start": phrase},
                      bstate_st, now_l, False, root, actions_file=actions_log, room_time=sent)
        got = sorted(set(inbox_files()) - was)
        r_st = bstate_st["receipts"]["idea-start-" + name]
        check(
            len(got) == 1 and drop_sidecar(got[0]) == {"source": "room", "start": want}
            and r_st["state"] == "kept" and detail in r_st["detail"],
            "a room idea sent earlier with start %r -> %s" % (phrase, want if name == "now" else "the time meant"),
            (r_st, [drop_sidecar(p) for p in got], want),
        )
    exp_late = {"id": "idea-late-token", "kind": "idea", "text": "Late token press", "start": "in 10 minutes",
                "road": "board (signed)", "received_at": now_l - 7200}
    exp_late["capture_proof"] = ic.token_proof(exp_late, tok, "http://localhost:43219", exp_late["received_at"])
    bstate_lt = {"later": [], "receipts": {}, "drained": {}}
    ic.drain_idea(exp_late, bstate_lt, now_l, True, root, verified={ic.verified_binding(exp_late)}, actions_file=actions_log)
    r_lt = bstate_lt["receipts"]["idea-late-token"]
    check(r_lt["state"] == "kept" and "has passed" in r_lt["detail"], "a verified press whose start time has passed is never queued", r_lt)

    # 3h. Missing inbox path with spaces (macOS iCloud / Drive) never leaks path tail onto receipts
    space_cfg = WORK / "sparks-missing-space.json"
    space_cfg.write_text(json.dumps({
        "inbox": str(WORK / "Library/Mobile Documents/com~apple~CloudDocs/SecretTeamInbox"),
        "notes": str(WORK / "notes"),
        "archive": str(WORK / "archive"),
        "split": "topics",
    }), encoding="utf-8")
    _, space_err, space_retry = ic._run_drop("Test missing spaced path", "board", config=str(space_cfg))
    check(
        space_retry is True and space_err == "sparks drop: inbox folder is missing"
        and "SecretTeamInbox" not in (space_err or "") and "Mobile Documents" not in (space_err or ""),
        "missing inbox with spaces maps to fixed path-free error message",
        (space_err, space_retry),
    )

    # 4. `regatta helm idea "<text>"` CLI receipts: refused, yours, kept, dry-run, editor, unattended
    cli_before = len(inbox_files())

    def run_cli(*args, extra_env=None):
        env = dict(os.environ)
        if extra_env:
            env.update(extra_env)
        return subprocess.run(HELM_CLI + ["idea"] + list(args), capture_output=True, text=True, timeout=30, env=env)

    # 4a. Plain idea -> kept
    r = run_cli("Add a weekly digest summary", "--json")
    j = json.loads(r.stdout)
    check(r.returncode == 0 and j["state"] == "kept" and j["road"] == "cli", "helm idea plain -> kept", (r.returncode, j))

    # 4b. Start-word idea via cli -> kept (aligned with backlog_ideas.start_state, which rejects cli as own capture)
    before_cli_sw = set(inbox_files())
    r = run_cli("Add CSV filter. Cast off now.", "--json")
    j = json.loads(r.stdout)
    new_cli_sw = sorted(set(inbox_files()) - before_cli_sw)
    sw_cli = ic._load_sextant("startword")
    meta_cli = sw_cli.read_drop_meta(new_cli_sw[0])
    parsed_cli = sw_cli.parse(new_cli_sw[0].read_text(encoding="utf-8"), sw_cli.load_templates(helmlib._common()), dt.datetime(2026, 12, 26, 12, 0))
    stamp_cli = sw_cli.format_stamp(parsed_cli["when"], parsed_cli["strength"], "typed", sw_cli.capture_road(meta_cli, True))
    item_cli = {
        "proposal": {"kind": "code", "home": "demo", "size": "xs", "held": []},
        "start": sw_cli.parse_stamp(stamp_cli),
        "est": {"hold_list_usd": 28.0},
        "guarded_home": False,
    }
    backlog_ideas.start_state(item_cli, helmlib._common())
    check(
        r.returncode == 0 and j["state"] == "kept" and j["road"] == "cli"
        and item_cli["start_state"]["why"] == "capture road is not an own capture",
        "helm idea cli with start word -> kept, matching backlog_ideas.start_state",
        (r.returncode, j, item_cli["start_state"]),
    )

    # 4c. Held-act idea -> yours
    r = run_cli("Purchase a team license and send the receipt", "--json")
    j = json.loads(r.stdout)
    check(
        r.returncode == 0 and j["state"] == "yours" and "buy" in j.get("owner_steps", []) and "send" in j.get("owner_steps", []),
        "helm idea held act -> yours",
        (r.returncode, j),
    )

    # 4d. --source editor -> kept: the label alone is no evidence (4j is)
    r = run_cli("Tighten parser error lines", "--source", "editor", "--start", "now", "--json")
    j = json.loads(r.stdout)
    check(
        r.returncode == 0 and j["state"] == "kept" and j["road"] == "editor",
        "helm idea --source editor --start now -> kept: the label grants nothing",
        (r.returncode, j),
    )

    # 4e. --dry-run writes nothing
    before_dry = len(inbox_files())
    r = run_cli("Preview without dropping. Cast off now.", "--dry-run", "--json")
    j = json.loads(r.stdout)
    check(
        r.returncode == 0 and j["state"] == "kept" and j.get("dry_run") is True and len(inbox_files()) == before_dry,
        "helm idea --dry-run returns receipt without writing inbox",
        (r.returncode, j),
    )

    # 4f. Unattended caller forces unattended road and kept (never queued)
    r = run_cli("Auto-filed from run. Cast off now.", "--json", extra_env={"CLAUDE_UNATTENDED": "1"})
    j = json.loads(r.stdout)
    check(
        r.returncode == 0 and j["state"] == "kept" and j["road"] == "unattended",
        "unattended helm idea forces unattended road and kept",
        (r.returncode, j),
    )

    # 4g. Refusals: empty, over-cap, forged board/room source, empty --config, audio-only inbox
    before_ref = len(inbox_files())
    for label, cli_args in (
        ("empty text", ("   ", "--json")),
        ("over cap", ("z" * (ic.IDEA_TEXT_MAX + 1), "--json")),
        ("forged board source", ("Add test", "--source", "board", "--json")),
        ("forged room source", ("Add test", "--source", "room", "--json")),
        ("unknown custom source", ("Add test", "--source", "custom", "--json")),
        ("empty config", ("Add test", "--config", "", "--json")),
        ("whitespace config", ("Add test", "--config", "   ", "--json")),
        ("audio-only inbox", ("Add test", "--config", str(AUDIO_CFG), "--json")),
        ("non-UTF-8 start", ("Add test", "--start", os.fsdecode(b"now\xff"), "--json")),
    ):
        r = run_cli(*cli_args)
        j = json.loads(r.stdout)
        check(r.returncode == 2 and j["state"] == "refused", "helm idea refuses " + label, (r.returncode, j))
    # Direct cli_idea with a Python lone surrogate in --start also refuses cleanly
    import types as _types
    cap_buf = io.StringIO()
    old_stdout = sys.stdout
    sys.stdout = cap_buf
    try:
        rc_cli_surr = ic.cli_idea(_types.SimpleNamespace(text="hello", start="now\ud800", source=None, config=None, dry_run=False, json=True))
    finally:
        sys.stdout = old_stdout
    j_cli_surr = json.loads(cap_buf.getvalue())
    check(
        rc_cli_surr == 2 and j_cli_surr["state"] == "refused" and "UTF-8" in j_cli_surr.get("why", ""),
        "direct cli_idea refuses lone surrogate in start",
        (rc_cli_surr, j_cli_surr),
    )
    check(len(inbox_files()) == before_ref, "refused CLI calls write nothing to inbox", (len(inbox_files()), before_ref))

    # 4h. Plain human-readable output (no --json) and stdin with leading dashes
    r = run_cli("Human line check", "--dry-run")
    check(r.returncode == 0 and r.stdout.startswith("kept: "), "helm idea human output starts with receipt state", r.stdout)
    r_stdin = subprocess.run(
        HELM_CLI + ["idea", "-", "--dry-run", "--json"],
        input="--flag-named idea\nsecond line\n",
        capture_output=True, text=True, timeout=30, env=dict(os.environ),
    )
    j_stdin = json.loads(r_stdin.stdout)
    check(r_stdin.returncode == 0 and j_stdin["state"] == "kept", "helm idea reads stdin including leading dashes", j_stdin)

    # 4i. Trailing start word and unparsed time -> kept (never queued)
    r_tr = run_cli("Add chart cast off now", "--dry-run", "--json")
    r_unp = run_cli("Add chart. Cast off someday.", "--dry-run", "--json")
    check(
        r_tr.returncode == 0 and json.loads(r_tr.stdout)["state"] == "kept"
        and r_unp.returncode == 0 and json.loads(r_unp.stdout)["state"] == "kept",
        "trailing word and unparsed time stay kept",
        (r_tr.stdout, r_unp.stdout),
    )

    check(len(inbox_files()) == cli_before + 5, "CLI dropped expected file count", (len(inbox_files()), cli_before))

    # 4j. The editor's act (idea-entry S10): evidence bound to one act, or an idea that only asks
    def editor_act(text, **over):
        return dict({"version": 1, "id": "editor-" + str(uuid.uuid4()), "text": text, "at": time.time(),
                     "focused": True, "remote": False}, **over)

    def run_act(act, *args, extra_env=None):
        raw = act if isinstance(act, bytes) else json.dumps(act).encode("utf-8")
        res = subprocess.run(HELM_CLI + ["idea", "--editor-act", "--json"] + list(args), input=raw,
                             capture_output=True, timeout=60, env=dict(os.environ, **(extra_env or {})))
        return res.returncode, json.loads(res.stdout.decode("utf-8")), res.stderr.decode("utf-8", "replace")

    def filed(act):
        return ic.find_proof(actions_log, eid=act["id"]) or {}

    act = editor_act("Add a tide chart — für alle.\nCast off now.")
    before_act = set(inbox_files())
    rc_act, j_act, err_act = run_act(act)
    new_act = sorted(set(inbox_files()) - before_act)
    check(rc_act == 0 and j_act["state"] == "queued" and j_act["road"] == "editor" and not err_act and len(new_act) == 1
          and new_act[0].read_text(encoding="utf-8").strip() == act["text"],
          "an attended editor act files its text once; its start word is queued for the proposal", (rc_act, j_act, err_act, new_act))
    by_file = ic.find_proof(actions_log, drop_file=new_act[0].name,
                            file_sha256=hashlib.sha256(new_act[0].read_bytes()).hexdigest()) or {}
    check(by_file.get("id") == act["id"] and by_file["road"] == ic.EDITOR_ROAD and by_file["source"] == "editor"
          and by_file["token_verified"] is False and by_file["received_at"] == act["at"]
          and by_file["text_sha256"] == hashlib.sha256(act["text"].encode("utf-8")).hexdigest(),
          "its proof is found by the dropped file and names the act, its text and its time", by_file)
    side = drop_sidecar(new_act[0])
    check(set(side) - {"start"} == {"source", "host", "path_sha256"} and side["path_sha256"] == by_file["drop_path_sha256"],
          "its sidecar names a host to ask, and the path its proof is bound to (idea-start S29)", side)
    ask = ic.proof_ask(new_act[0].name, by_file["file_sha256"], side["path_sha256"])
    with mock.patch.dict(os.environ, HELM_ACTIONS_FILE=str(actions_log)):
        check(ask is not None and ic.peer_proof(ask).get("road") == ic.EDITOR_ROAD,
              "the name `sparks drop` gives a file is one the host it was typed on answers for", ask)
    check(act["text"] not in ic.proofs_path(actions_log).read_text(encoding="utf-8") and "tide" not in json.dumps(j_act),
          "neither the proof nor the receipt holds the idea's words")
    tampered = dict(by_file, road="editor")
    check(ic.verify_proof(by_file, actions_log) and not ic.verify_proof(tampered, actions_log)
          and not ic.verify_proof(dict(by_file, received_at=act["at"] + 1), actions_log),
          "a changed road or time fails the record's MAC")
    plain_act = editor_act("Add a harbour map")
    rc_pl, j_pl, _ = run_act(plain_act)
    check(rc_pl == 0 and j_pl["state"] == "kept" and filed(plain_act).get("road") == ic.EDITOR_ROAD,
          "a plain attended act is kept, with its evidence", (rc_pl, j_pl))
    rc_y, j_y, _ = run_act(editor_act("Purchase a chart plotter. Cast off now."))
    check(rc_y == 0 and j_y["state"] == "yours" and "buy" in j_y["owner_steps"], "a held act stays the owner's from the editor too", j_y)

    # The same act again files nothing and leaves the record as it is
    before_again = len(inbox_files())
    for label, again in (("again", act), ("again with other words", dict(act, text="Other words. Cast off now."))):
        rc_ag, j_ag, _ = run_act(again)
        check(rc_ag == 2 and j_ag["state"] == "refused" and len(inbox_files()) == before_again and filed(act) == by_file,
              "an editor act sent %s is refused" % label, (rc_ag, j_ag))

    # What is no attended evidence still files, and only asks
    for label, over, env_over in (
        ("a remote window", {"remote": True}, {}),
        ("a window without focus", {"focused": False}, {}),
        ("an old act", {"at": time.time() - ic.EDITOR_ACT_FRESH - 5}, {}),
        ("an act from the future", {"at": time.time() + 600}, {}),
        ("an agent's shell", {}, {"CLAUDECODE": "1"}),
        ("a Codex shell", {}, {"CODEX_THREAD_ID": "t1"}),
        ("a Codex shell with its CI mark alone", {}, {"CODEX_CI": "1"}),
        ("an unattended caller", {}, {"CLAUDE_UNATTENDED": "1"}),
        ("an unattended session", {}, {"CLAUDE_CODE_SESSION_ATTENDED": "0"}),
    ):
        weak = editor_act("Add a mooring list. Cast off now.", **over)
        n_weak = len(inbox_files())
        rc_w, j_w, err_w = run_act(weak, extra_env=env_over)
        rec_w = filed(weak)
        check(rc_w == 0 and j_w["state"] == "kept" and len(inbox_files()) == n_weak + 1 and rec_w.get("road") == "editor"
              and rec_w.get("received_at") == weak["at"] and "no attended editor evidence" in err_w
              and ("only asks (" in j_w["detail"]) == (j_w["road"] == "editor"),
              "%s files, with no attended evidence" % label, (rc_w, j_w, rec_w, err_w))
    check(rec_w.get("source") == "unattended", "an unattended caller's act is dropped as unattended", rec_w)

    # Acts that do not read, and flags beside them: refused, nothing written
    n_bad = len(inbox_files())
    good = editor_act("Add a log")
    for label, bad, extra in (
        ("not JSON", b"{", ()),
        ("not UTF-8", b"\xff\xfe", ()),
        ("deeply nested", b"[" * 60000, ()),
        ("a list", b"[]", ()),
        ("an oversized act", json.dumps(editor_act("x" * ic.EDITOR_ACT_BYTES)).encode(), ()),
        ("a missing field", {k: v for k, v in good.items() if k != "focused"}, ()),
        ("a field of its own", dict(good, road="board"), ()),
        ("another version", dict(good, version=2), ()),
        ("a version that is a boolean", dict(good, version=True), ()),
        ("a board's id", dict(good, id="idea-1"), ()),
        ("an id with a newline", dict(good, id=good["id"] + "\n"), ()),
        ("a number for a flag", dict(good, focused=1), ()),
        ("no number for the time", dict(good, at="now"), ()),
        ("NaN for the time", dict(good, at=float("nan")), ()),
        ("a time past a float", dict(good, at=10 ** 400), ()),
        ("text that is no string", dict(good, text=["Add"]), ()),
        ("empty text", dict(good, text="  "), ()),
        ("text over the cap", dict(good, text="z" * (ic.IDEA_TEXT_MAX + 1)), ()),
        ("a lone surrogate", dict(good, text="Add \ud800"), ()),
        ("--start beside it", good, ("--start", "now")),
        ("--source beside it", good, ("--source", "editor")),
        ("a text beside it", good, ("Add a log",)),
    ):
        rc_b, j_b, _ = run_act(bad, *extra)
        check(rc_b == 2 and j_b["state"] == "refused" and len(inbox_files()) == n_bad, "an editor act is refused for " + label, (rc_b, j_b))
    rc_dry, j_dry, _ = run_act(good, "--dry-run")
    check(rc_dry == 0 and j_dry["state"] == "kept" and j_dry["dry_run"] and len(inbox_files()) == n_bad and not filed(good),
          "--editor-act --dry-run writes neither the idea nor a proof", j_dry)
    for label, over, want in (("an attended", {}, "queued"), ("a remote", {"remote": True}, "kept")):
        rc_dry, j_dry, _ = run_act(editor_act("Add a dry dock. Cast off now.", **over), "--dry-run")
        check(rc_dry == 0 and j_dry["state"] == want and len(inbox_files()) == n_bad,
              "a dry run says what %s act would be answered" % label, j_dry)

    # A drop that fails or does not say what it did
    os.environ["HELM_SPARKS"] = str(stub)
    try:
        for mode, rc_want, state_want, status_want in (
            ("always-fail", 1, "refused", "refused"), ("exit-2", 2, "refused", "refused"),
            ("bad-stdout", 0, "kept", "dropping"), ("killed", 0, "kept", "dropping"), ("vanished", 0, "kept", "dropping"),
        ):
            mode_file.write_text(mode, encoding="utf-8")
            failing = editor_act("Add a buoy. Cast off now.")
            rc_f, j_f, _ = run_act(failing)
            check(rc_f == rc_want and j_f["state"] == state_want and not filed(failing)
                  and bool(ic.find_proof(actions_log, eid=failing["id"], status=status_want))
                  and (state_want == "refused" or j_f["detail"] == ic.DROP_UNKNOWN),
                  "a drop that ends %s leaves no filed evidence" % mode, (rc_f, j_f))
            rc_f2, j_f2, _ = run_act(failing)
            check(rc_f2 == 2 and j_f2["state"] == "refused", "and its act is not dropped again (%s)" % mode, j_f2)
    finally:
        os.environ.pop("HELM_SPARKS", None)

    # Enter just before the hour named and a drop just after it: the word keeps the time it was typed at
    late = editor_act("Add a night watch. Cast off at 9.")
    seen_starts = []
    real_drop, real_word = ic._run_drop, ic._word_as_sent
    ic._word_as_sent = lambda text, sent, clock: seen_starts.append(sent) or ("2026-12-27 09:00", True)
    ic._run_drop = lambda text, road, **k: seen_starts.append(k.get("start")) or real_drop(text, road, **dict(k, start=None))
    try:
        r_late, rc_late = ic.file_editor_act(late, late["text"], actions_log)
    finally:
        ic._run_drop, ic._word_as_sent = real_drop, real_word
    check(rc_late == 0 and r_late["state"] == "kept" and "has passed" in r_late["detail"] and seen_starts == [late["at"], "2026-12-27 09:00"],
          "a start word is read as of the act, and one that has passed only asks", (r_late, seen_starts))

    # …and a long wait for the lock moves no time: the act is fresh at the first reading of the clock, 200 s old at the next
    slow = editor_act("Add a day watch. Cast off at 9.")
    ticks, real_time, seen_waits = itertools.count(slow["at"] + 1, 200), ic.time, []
    ic._word_as_sent = lambda text, sent, clock: seen_waits.append((sent, clock)) or (None, False)
    ic.time = types.SimpleNamespace(time=lambda: next(ticks))
    try:
        ic.file_editor_act(slow, slow["text"], actions_log)
    finally:
        ic._word_as_sent, ic.time = real_word, real_time
    check(seen_waits == [(slow["at"], slow["at"] + 201)], "a start word is read as of Enter however long the lock took", seen_waits)

    # The extension's own source speaks this act (its check runs without helm)
    ts = (Path(ROOT) / "modules/helm/vscode/src/idea.ts").read_text(encoding="utf-8")
    fields = re.search(r"interface EditorAct \{(.*?)\n\}", ts, re.S).group(1)
    check(set(re.findall(r"^  (\w+):", fields, re.M)) == set(ic.EDITOR_ACT_FIELDS)
          and "id: `editor-${o.uuid}`" in ts and "IDEA_MAX = %d;" % ic.IDEA_TEXT_MAX in ts and "version: %d;" % ic.EDITOR_ACT_VERSION in ts,
          "the extension's act has the id, fields, version and cap helm reads")
    check(ic.DROP_UNKNOWN.startswith("may be filed") and "/^may be filed/.test(said)" in ts,
          "the extension knows helm's words for an idea that may be filed", ic.DROP_UNKNOWN)
    hand = (Path(ROOT) / "modules/regatta/bin/hand").read_text(encoding="utf-8")
    shared = set(re.findall(r'"(\w+)"', re.search(r"^AGENT_MARKERS = \((.*?)\)", hand, re.M | re.S).group(1)))
    check(len(shared) > 5 and shared <= set(ic.helmlib._common().AGENT_MARKS), "every mark of an agent's shell that `hand` knows is known here",
          shared - set(ic.helmlib._common().AGENT_MARKS))

    # 5. Torn or lost proof store fails closed without overwriting or dropping
    torn_log = WORK / "torn-state" / "actions.jsonl"
    torn_root = WORK / "torn-cache"
    torn_root.mkdir()
    os.environ["HELM_ACTIONS_FILE"] = str(torn_log)
    try:
        ic.proofs_path(torn_log).parent.mkdir(parents=True, exist_ok=True)
        ic.proofs_path(torn_log).write_text("{broken json", encoding="utf-8")
        ic.proofs_initialized(torn_log).touch()
        before_torn = len(inbox_files())
        H_torn, tok_t, _ = h._serve_handler(torn_root, 43220, token="tk-s17b")
        raw_t = json.dumps({"id": "idea-torn", "kind": "idea", "text": "Do not drop on torn proof."}).encode("utf-8")
        c_t, b_t = call_http(
            H_torn, "POST", "/action",
            {"Origin": "http://localhost:43220", "X-Helm-Token": tok_t, "Content-Length": str(len(raw_t))},
            raw_t,
        )
        rc_t = json.loads(b_t)["receipts"]["idea-torn"]
        check(
            c_t == 200 and rc_t["state"] == "refused" and len(inbox_files()) == before_torn
            and ic.proofs_path(torn_log).read_text(encoding="utf-8") == "{broken json",
            "torn proof store refuses without overwriting or dropping",
            rc_t,
        )
        # Missing proof store after initialization also fails closed
        ic.proofs_path(torn_log).unlink()
        raw_m = json.dumps({"id": "idea-missing-proof", "kind": "idea", "text": "Do not drop on missing proof."}).encode("utf-8")
        c_m, b_m = call_http(
            H_torn, "POST", "/action",
            {"Origin": "http://localhost:43220", "X-Helm-Token": tok_t, "Content-Length": str(len(raw_m))},
            raw_m,
        )
        rc_m = json.loads(b_m)["receipts"]["idea-missing-proof"]
        check(
            c_m == 200 and rc_m["state"] == "refused" and len(inbox_files()) == before_torn
            and not ic.proofs_path(torn_log).exists(),
            "missing initialized proof store fails closed",
            rc_m,
        )
        # Missing proof key after initialization fails closed
        ic.proofs_path(torn_log).write_text(json.dumps({"version": 1, "proofs": {}}), encoding="utf-8")
        ic.proofs_key_path(torn_log).unlink(missing_ok=True)
        raw_mk = json.dumps({"id": "idea-missing-key", "kind": "idea", "text": "Do not drop on missing key."}).encode("utf-8")
        c_mk, b_mk = call_http(
            H_torn, "POST", "/action",
            {"Origin": "http://localhost:43220", "X-Helm-Token": tok_t, "Content-Length": str(len(raw_mk))},
            raw_mk,
        )
        rc_mk = json.loads(b_mk)["receipts"]["idea-missing-key"]
        check(
            c_mk == 200 and rc_mk["state"] == "refused" and len(inbox_files()) == before_torn,
            "missing proof key after initialization fails closed",
            rc_mk,
        )
        # Corrupt (non-UTF-8) proof key and dangling symlink key fail closed BEFORE calling sparks drop
        ic.proofs_key_path(torn_log).write_bytes(b"\xff\xfe\x00bad")
        check(not ic.verify_proof(proof, torn_log), "non-UTF-8 proof key returns False from verify_proof")
        raw_ck = json.dumps({"id": "idea-corrupt-key", "kind": "idea", "text": "Do not drop on corrupt key."}).encode("utf-8")
        c_ck, b_ck = call_http(
            H_torn, "POST", "/action",
            {"Origin": "http://localhost:43220", "X-Helm-Token": tok_t, "Content-Length": str(len(raw_ck))},
            raw_ck,
        )
        rc_ck = json.loads(b_ck)["receipts"]["idea-corrupt-key"]
        check(
            c_ck == 200 and rc_ck["state"] == "refused" and len(inbox_files()) == before_torn,
            "corrupt proof key fails closed before sparks drop",
            rc_ck,
        )
        ic.proofs_key_path(torn_log).unlink()
        ic.proofs_key_path(torn_log).symlink_to(WORK / "nonexistent-key-target")
        raw_sk = json.dumps({"id": "idea-symlink-key", "kind": "idea", "text": "Do not drop on symlink key."}).encode("utf-8")
        c_sk, b_sk = call_http(
            H_torn, "POST", "/action",
            {"Origin": "http://localhost:43220", "X-Helm-Token": tok_t, "Content-Length": str(len(raw_sk))},
            raw_sk,
        )
        rc_sk = json.loads(b_sk)["receipts"]["idea-symlink-key"]
        check(
            c_sk == 200 and rc_sk["state"] == "refused" and len(inbox_files()) == before_torn,
            "dangling symlink proof key fails closed before sparks drop",
            rc_sk,
        )
        ic.proofs_key_path(torn_log).unlink()
        # Removing .initialized AND key over an existing proofs file fails closed without minting a new key
        ic.proofs_initialized(torn_log).unlink(missing_ok=True)
        ic.proofs_path(torn_log).write_text(json.dumps({"version": 1, "proofs": {"old": {"id": "old"}}}), encoding="utf-8")
        raw_nk = json.dumps({"id": "idea-uninit-nokey", "kind": "idea", "text": "Do not mint key over existing proofs."}).encode("utf-8")
        c_nk, b_nk = call_http(
            H_torn, "POST", "/action",
            {"Origin": "http://localhost:43220", "X-Helm-Token": tok_t, "Content-Length": str(len(raw_nk))},
            raw_nk,
        )
        rc_nk = json.loads(b_nk)["receipts"]["idea-uninit-nokey"]
        check(
            c_nk == 200 and rc_nk["state"] == "refused"
            and not ic.proofs_key_path(torn_log).exists() and len(inbox_files()) == before_torn,
            "missing key with existing proofs file and no .initialized fails closed without minting key",
            rc_nk,
        )
        # The editor's act meets the same lost key: refused, nothing filed, no key made
        rc_ek, j_ek, _ = run_act(editor_act("Do not drop on a lost key."), extra_env={"HELM_ACTIONS_FILE": str(torn_log)})
        check(rc_ek == 2 and j_ek["state"] == "refused" and len(inbox_files()) == before_torn and not ic.proofs_key_path(torn_log).exists(),
              "an editor act is refused while the proof store does not read", j_ek)
        # Tampered status on existing proof fails closed without re-dropping
        ic.proofs_initialized(torn_log).touch()
        ic.proofs_key_path(torn_log).write_text("a" * 64 + "\n", encoding="utf-8")
        ic.proofs_path(torn_log).write_text(json.dumps({
            "version": 1, "proofs": {"idea-tampered-status": {"id": "idea-tampered-status", "status": "other"}},
        }), encoding="utf-8")
        raw_ts = json.dumps({"id": "idea-tampered-status", "kind": "idea", "text": "Do not drop on tampered status."}).encode("utf-8")
        c_ts, b_ts = call_http(
            H_torn, "POST", "/action",
            {"Origin": "http://localhost:43220", "X-Helm-Token": tok_t, "Content-Length": str(len(raw_ts))},
            raw_ts,
        )
        rc_ts = json.loads(b_ts)["receipts"]["idea-tampered-status"]
        check(
            c_ts == 200 and rc_ts["state"] == "refused" and len(inbox_files()) == before_torn,
            "tampered proof status fails closed without dropping",
            rc_ts,
        )
    finally:
        os.environ["HELM_ACTIONS_FILE"] = str(actions_log)
finally:
    h.act_drain_fresh = real_fresh

sys.exit(1 if fails else 0)
