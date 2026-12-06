#!/usr/bin/env python3
"""discord-rig suite: strict loopback stand-in, custody, comms API 1, send proof, caps and G4 leak grep."""
from __future__ import annotations

import json
import os
import pty
import select
import shutil
import stat
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
MOD = HERE.parent
ROOT = MOD.parent.parent
TOOL = MOD / "bin" / "discord-rig"

sys.path.insert(0, str(ROOT / "modules" / "regatta" / "tests"))
sys.path.insert(0, str(HERE))
import own_config  # noqa: E402
import stub  # noqa: E402

BAD_CRED = "t-bad"
CANARY = "canary-phrase-seven"
passed = 0
failed = 0
all_outputs: list[str] = []


def check(label: str, got: Any, want: Any) -> None:
    global passed, failed
    if got == want:
        passed += 1
        print("ok    %s" % label)
    else:
        failed += 1
        print("FAIL  %s: expected [%s] got [%s]" % (label, want, got))


def has(label: str, text: str, needle: str, want: bool = True) -> None:
    check(label, needle in text, want)


def base_env(case_dir: Path, api_url: str, extra: dict[str, str] | None = None) -> dict[str, str]:
    drop = (
        "REGATTA", "CLAUDE", "DISPATCH_", "DISCORD_RIG_", "AUTOFINISH_CALLER_UNATTENDED",
        "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy",
    )
    env = {k: v for k, v in os.environ.items() if not k.startswith(drop)}
    env.update({
        "HOME": str(case_dir / "hm"),
        "REGATTA_CONFIG": str(case_dir / "config"),
        "REGATTA_STATE": str(case_dir / "state"),
        "DISCORD_RIG_API": api_url,
        "DISCORD_RIG_TIMEOUT": "5",
        "NO_PROXY": "127.0.0.1,localhost",
        "TZ": "UTC",
        "PYTHONDONTWRITEBYTECODE": "1",
    })
    for sub in ("hm", "config", "state"):
        (case_dir / sub).mkdir(parents=True, exist_ok=True)
    if extra:
        env.update(extra)
    return env


def run_cli(
    args: list[str],
    env: dict[str, str],
    *,
    tool: Path = TOOL,
    cwd: Path | None = None,
    stdin_text: str = "",
) -> tuple[int, str, str]:
    r = subprocess.run(
        [sys.executable, str(tool)] + args,
        input=stdin_text,
        capture_output=True,
        text=True,
        env=env,
        cwd=str(cwd) if cwd else str(ROOT),
        timeout=30,
    )
    all_outputs.append(r.stdout + "\n" + r.stderr)
    return r.returncode, r.stdout, r.stderr


def run_pty(
    args: list[str],
    env: dict[str, str],
    typed: str | None = None,
    *,
    tool: Path = TOOL,
    umask_val: int | None = None,
) -> tuple[int, str]:
    master, slave = pty.openpty()
    def _preexec() -> None:
        if umask_val is not None:
            os.umask(umask_val)

    p = subprocess.Popen(
        [sys.executable, str(tool)] + args,
        stdin=slave,
        stdout=slave,
        stderr=slave,
        env=env,
        cwd=str(ROOT),
        close_fds=True,
        preexec_fn=_preexec if umask_val is not None else None,
    )
    os.close(slave)
    chunks: list[bytes] = []
    sent = False
    deadline = time.time() + 15.0
    try:
        while time.time() < deadline:
            rlist, _, _ = select.select([master], [], [], 0.1)
            if rlist:
                try:
                    data = os.read(master, 4096)
                except OSError:
                    break
                if not data:
                    break
                chunks.append(data)
                if typed is not None and not sent and b":" in b"".join(chunks):
                    os.write(master, (typed + "\n").encode("utf-8"))
                    sent = True
            elif p.poll() is not None:
                break
        rc = p.wait(timeout=5)
    finally:
        os.close(master)
    out = b"".join(chunks).decode("utf-8", "replace")
    all_outputs.append(out)
    return rc, out


def write_bot(case_dir: Path, doc: dict[str, Any], mode: int = 0o600) -> Path:
    p = case_dir / "config" / "discord-rig" / "bot.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.exists() or p.is_symlink():
        p.unlink()
    p.write_text(json.dumps(doc) + "\n", encoding="utf-8")
    os.chmod(p, mode)
    return p


def write_host(case_dir: Path, name: str) -> None:
    p = case_dir / "config" / "wharf-runs" / "host"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(name + "\n", encoding="utf-8")


def write_book(
    case_dir: Path,
    accounts: list[dict[str, Any]],
    contacts: list[dict[str, Any]] | None = None,
) -> Path:
    p = case_dir / "config" / "comms" / "book.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    doc = {"v": 1, "accounts": accounts, "contacts": contacts or []}
    p.write_text(json.dumps(doc) + "\n", encoding="utf-8")
    return p


def paired_bot_doc(cred: str = stub.BOT_CRED) -> dict[str, Any]:
    return {
        "token": cred,
        "bot_id": stub.BOT_ID,
        "owner_id": stub.OWNER_ID,
        "dm_id": stub.DM_ID,
        "paired_at": "2026-12-05T00:00:00Z",
        "owner_explicit": False,
    }


def make_git_repo(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "-C", str(path), "init", "-q"], check=True, timeout=15)
    (path / "README.md").write_text("seed\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(path), "add", "README.md"], check=True, timeout=15)
    subprocess.run(["git", "-C", str(path), "commit", "-q", "-m", "init"], check=True, timeout=15)


def make_alt_tree(dst: Path, *, with_comms: bool = False, comms_api: int = 2) -> Path:
    (dst / ".claude-plugin").mkdir(parents=True, exist_ok=True)
    (dst / ".claude-plugin" / "marketplace.json").write_text('{"name":"regatta","plugins":[]}\n', encoding="utf-8")
    shutil.copytree(ROOT / "modules" / "regatta", dst / "modules" / "regatta", ignore=shutil.ignore_patterns("__pycache__", "tests"))
    shutil.copytree(MOD, dst / "modules" / "discord-rig", ignore=shutil.ignore_patterns("__pycache__", "tests"))
    if with_comms:
        cdir = dst / "modules" / "comms"
        (cdir / ".claude-plugin").mkdir(parents=True, exist_ok=True)
        (cdir / ".claude-plugin" / "plugin.json").write_text('{"name":"comms","version":"0.1.0"}\n', encoding="utf-8")
        (cdir / "lib").mkdir(parents=True, exist_ok=True)
        (cdir / "lib" / "commslib.py").write_text("API = %d\n" % comms_api, encoding="utf-8")
    return dst / "modules" / "discord-rig" / "bin" / "discord-rig"


def test_stub_strictness(srv: stub.StubServer) -> None:
    def raw(method: str, path: str, headers: dict[str, str], body: dict[str, Any] | None = None) -> int:
        data = None if body is None else json.dumps(body).encode("utf-8")
        req = urllib.request.Request(srv.base + path, data=data, method=method, headers=headers)
        op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with op.open(req, timeout=5) as r:
                return int(r.status)
        except urllib.error.HTTPError as e:
            return int(e.code)

    ua = {"User-Agent": "DiscordBot (https://example.invalid, 0.1)"}
    auth = dict(ua, Authorization="Bot " + stub.BOT_CRED)
    check("stub refuses missing User-Agent with 403", raw("GET", "/gateway", {}), 403)
    check("stub answers /gateway without auth", raw("GET", "/gateway", ua), 200)
    check("stub refuses missing Bot scheme with 401", raw("GET", "/users/@me", dict(ua, Authorization=stub.BOT_CRED)), 401)
    check("stub refuses unknown route with 404", raw("GET", "/users/@me/nope", auth), 404)
    check("stub refuses unknown query field with 400", raw("GET", "/channels/%s/messages?bogus=1" % stub.DM_ID, auth), 400)
    check("stub refuses unknown body field with 400", raw("POST", "/users/@me/channels", auth, {"recipient_id": stub.OWNER_ID, "extra": 1}), 400)


def test_bot_set_and_custody(T: Path, srv: stub.StubServer) -> None:
    c = T / "c_set"
    env = base_env(c, srv.base)
    rc, _, _ = run_cli(["bot", "set"], env, stdin_text=stub.BOT_CRED + "\n")
    check("bot set refuses non-tty", rc, 2)
    for var in ("REGATTA_UNATTENDED", "CLAUDE_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED", "CLAUDE_CODE_SESSION_ATTENDED"):
        rc_u, _ = run_pty(["bot", "set"], base_env(c, srv.base, {var: "1"}))
        check("bot set refuses under %s" % var, rc_u, 2)

    for bad_url in (
        "https://example.invalid/api/v10",
        "http://discord.com/api/v10",
        "https://discord.com/api/webhooks/1/tok#",
        "https://discord.com:444/api/v10",
        "https://u:p" + "@" + "discord.com/api/v10",
        "https://discord.com/api/v10?x=1",
        "http://127.0.0.1:badport/api/v10",
        "http://127.0.0.1:9999/api/v10#frag",
        "http://user@127.0.0.1:9999/api/v10",
    ):
        rc_b, _ = run_pty(["bot", "set"], base_env(c, bad_url))
        check("bot set refuses bad seam %s" % bad_url, rc_b, 2)

    # HTTP redirect is never followed (Authorization not forwarded)
    srv.state.reset()
    srv.state.redirect_to = srv.base + "/users/@me"
    rc_rd, _ = run_pty(["bot", "set"], env, stub.BOT_CRED)
    check("bot set refuses 302 redirect without following", (rc_rd, len(srv.state.calls)), (2, 1))
    srv.state.reset()

    # Real-length credential refused against loopback seam
    rc_long, out_long = run_pty(["bot", "set"], env, "x" * 35)
    check("bot set refuses long real-shaped credential on loopback", rc_long, 2)
    has("loopback refusal mentions test seam", out_long, "test seam")

    # Non-bot user credential refused (R3)
    rc_usr, out_usr = run_pty(["bot", "set"], env, stub.USR_CRED)
    check("bot set refuses non-bot user credential", rc_usr, 2)
    has("non-bot refusal says not a bot", out_usr, "not a bot")
    check("bot.json not written on non-bot refusal", (c / "config" / "discord-rig" / "bot.json").exists(), False)

    # 401 with credential echoed in Discord error message -> scrubbed
    srv.state.echo_cred_on_401 = True
    rc_401, out_401 = run_pty(["bot", "set"], env, BAD_CRED)
    srv.state.echo_cred_on_401 = False
    check("bot set refuses 401 credential", rc_401, 2)
    has("401 error scrubs credential", out_401, BAD_CRED, False)

    # Symlink bot.json refused
    target = c / "elsewhere.json"
    target.write_text("{}\n", encoding="utf-8")
    p_bot = c / "config" / "discord-rig" / "bot.json"
    p_bot.parent.mkdir(parents=True, exist_ok=True)
    os.symlink(target, p_bot)
    rc_sym, _ = run_pty(["bot", "set"], env, stub.BOT_CRED)
    check("bot set refuses symlink bot.json", rc_sym, 2)
    p_bot.unlink()

    # Good bot set under umask 002 -> mode 0600, no echo
    rc_ok, out_ok = run_pty(["bot", "set"], env, stub.BOT_CRED, umask_val=0o002)
    check("bot set succeeds on pty", rc_ok, 0)
    has("bot set does not echo credential", out_ok, stub.BOT_CRED, False)
    st = os.lstat(p_bot)
    check("bot.json mode is 0600 under umask 002", stat.S_IMODE(st.st_mode), 0o600)
    doc = json.loads(p_bot.read_text(encoding="utf-8"))
    check("bot.json stores bot_id", doc.get("bot_id"), stub.BOT_ID)

    # Re-running bot set for same bot preserves existing pairing
    write_bot(c, paired_bot_doc())
    # Mistyped 401 during bot set must NOT latch auth-failed.json against the existing valid bot.json
    rc_rot_401, _ = run_pty(["bot", "set"], env, BAD_CRED)
    check("bot set 401 during rotation exits 2", rc_rot_401, 2)
    check("bot set 401 does not latch auth-failed.json", (c / "state/discord-rig/auth-failed.json").exists(), False)
    _, out_after_rot, _ = run_cli(["check"], env)
    has("check still vouches for untouched bot.json after bot set 401", out_after_rot.splitlines()[1], "ok")

    rc_keep, out_keep = run_pty(["bot", "set"], env, stub.BOT_CRED)
    check("bot set same bot keeps pairing", rc_keep, 0)
    has("bot set says pairing kept", out_keep, "pairing kept")
    kept_doc = json.loads(p_bot.read_text(encoding="utf-8"))
    check("bot.json still holds owner_id and dm_id", (kept_doc.get("owner_id"), kept_doc.get("dm_id")), (stub.OWNER_ID, stub.DM_ID))

    # Symlink parent folder discord-rig/ refused
    c_pdir = T / "c_pdir"
    env_pd = base_env(c_pdir, srv.base)
    real_d = c_pdir / "real_dir"
    real_d.mkdir()
    os.symlink(real_d, c_pdir / "config" / "discord-rig")
    rc_pd, _ = run_pty(["bot", "set"], env_pd, stub.BOT_CRED)
    check("bot set refuses symlink discord-rig folder", rc_pd, 2)

    # Invalid DISCORD_RIG_TIMEOUT refused (exit 2)
    rc_to_bad, _, _ = run_cli(["check"], base_env(c, srv.base, {"DISCORD_RIG_TIMEOUT": "0"}))
    check("zero DISCORD_RIG_TIMEOUT refused", rc_to_bad, 2)
    rc_to_nan, _, _ = run_cli(["check"], base_env(c, srv.base, {"DISCORD_RIG_TIMEOUT": "nan"}))
    check("nan DISCORD_RIG_TIMEOUT refused", rc_to_nan, 2)


def test_bot_pair(T: Path, srv: stub.StubServer) -> None:
    c = T / "c_pair"
    env = base_env(c, srv.base)
    cred = stub.BOT_CRED
    write_bot(c, {"token": cred, "bot_id": stub.BOT_ID})

    rc_nt, _, _ = run_cli(["bot", "pair"], env)
    check("bot pair refuses non-tty", rc_nt, 2)
    rc_un, _ = run_pty(["bot", "pair"], base_env(c, srv.base, {"REGATTA_UNATTENDED": "1"}))
    check("bot pair refuses unattended", rc_un, 2)

    # 403/50007 at Create DM
    srv.state.reset()
    srv.state.no_dm = True
    rc_ndm, out_ndm = run_pty(["bot", "pair"], env)
    check("bot pair refuses 403/50007 at Create DM", rc_ndm, 2)
    has("50007 refusal names code 50007", out_ndm, "50007")
    check("bot.json stays unpaired after 50007", "owner_id" in json.loads((c / "config/discord-rig/bot.json").read_text()), False)

    # 429 at bot pair -> prints wait, never retries
    srv.state.reset()
    srv.state.force_429 = True
    rc_429, out_429 = run_pty(["bot", "pair"], env)
    check("bot pair stops on 429", rc_429, 2)
    has("429 prints wait", out_429, "1.5s")
    check("429 makes only one call", len(srv.state.calls), 1)

    # Solo app pairing succeeds
    srv.state.reset()
    rc_ok, _ = run_pty(["bot", "pair"], env)
    check("bot pair succeeds on solo app", rc_ok, 0)
    saved = json.loads((c / "config/discord-rig/bot.json").read_text(encoding="utf-8"))
    check("bot pair saves owner_id and dm_id", (saved.get("owner_id"), saved.get("dm_id")), (stub.OWNER_ID, stub.DM_ID))

    # Already paired without --replace refused
    rc_dup, _ = run_pty(["bot", "pair"], env)
    check("bot pair refuses without --replace when paired", rc_dup, 2)

    # Team app with pseudo-user owner: refused without --id, offers team.owner_user_id without printing digits
    srv.state.reset()
    srv.state.team = True
    rc_tm, out_tm = run_pty(["bot", "pair", "--replace"], env)
    check("bot pair refuses team pseudo-user without --id", rc_tm, 2)
    has("team refusal mentions --id", out_tm, "--id")
    has("team refusal offers team.owner_user_id", out_tm, "team.owner_user_id")
    has("team refusal never prints owner id", out_tm, stub.OWNER_ID, False)

    # Refuses pairing with pseudo-user id, bot id, or an id contradicting team.owner_user_id
    rc_ps, _ = run_pty(["bot", "pair", "--replace", "--id", stub.PSEUDO_ID], env)
    check("bot pair refuses explicit pseudo-user id", rc_ps, 2)
    rc_bt, _ = run_pty(["bot", "pair", "--replace", "--id", stub.BOT_ID], env)
    check("bot pair refuses pairing bot with itself", rc_bt, 2)
    rc_mm, _ = run_pty(["bot", "pair", "--replace", "--id", stub.OTHER_OWNER_ID], env)
    check("bot pair refuses --id contradicting team.owner_user_id", rc_mm, 2)

    # Team app with --id team-owner succeeds
    rc_to, _ = run_pty(["bot", "pair", "--replace", "--id", "team-owner"], env)
    check("bot pair --id team-owner succeeds on team app", rc_to, 0)

    # Team app with --id hidden prompt on pty succeeds without echo (and empty Enter uses team.owner_user_id)
    rc_pr, out_pr = run_pty(["bot", "pair", "--replace", "--id"], env, stub.OWNER_ID)
    check("bot pair --id hidden prompt succeeds", rc_pr, 0)
    has("bot pair --id does not echo owner id", out_pr, stub.OWNER_ID, False)
    rc_ent, out_ent = run_pty(["bot", "pair", "--replace", "--id"], env, "")
    check("bot pair --id Enter accepts team.owner_user_id", rc_ent, 0)
    has("bot pair --id Enter does not print owner id", out_ent, stub.OWNER_ID, False)

    # 401 latch stops bot pair without calling Discord
    write_bot(c, paired_bot_doc(BAD_CRED))
    srv.state.reset()
    run_cli(["check"], env)
    srv.state.calls.clear()
    rc_p401, _ = run_pty(["bot", "pair", "--replace"], env)
    check("401 latch stops bot pair with 0 calls", (rc_p401, len(srv.state.calls)), (2, 0))
    run_pty(["bot", "set"], env, stub.BOT_CRED)
    write_bot(c, {"token": cred, "bot_id": stub.BOT_ID})

    # Solo app omitting `owner`: --id pairs explicitly and `check` line 5 agrees (ok)
    srv.state.reset()
    srv.state.omit_owner = True
    rc_oo_no, _ = run_pty(["bot", "pair", "--replace"], env)
    check("solo app omitting owner refuses without --id", rc_oo_no, 2)
    rc_oo_ok, _ = run_pty(["bot", "pair", "--replace", "--id", stub.OWNER_ID], env)
    check("solo app omitting owner pairs with --id", rc_oo_ok, 0)
    _, out_oo_chk, _ = run_cli(["check"], env)
    has("check line 5 ok for solo app omitting owner with explicit pairing", out_oo_chk.splitlines()[4], "ok")


def test_check_eight_lines(T: Path, srv: stub.StubServer) -> None:
    c = T / "c_chk"
    write_host(c, "watchbox")
    env = base_env(c, srv.base)

    # 1. Missing bot.json + no book
    rc, out, _ = run_cli(["check"], env)
    check("check missing bot.json exits 1", rc, 1)
    check("check prints 8 lines", len(out.strip().splitlines()), 8)
    has("check line 1 FAIL absent", out.splitlines()[0], "FAIL")
    has("check line 7 owed not on the book", out.splitlines()[6], "owed  not on the book")

    # Loose mode 0644 and symlink bot.json
    p = write_bot(c, paired_bot_doc(), mode=0o644)
    rc_m, out_m, _ = run_cli(["check"], env)
    check("check refuses loose mode 0644", rc_m, 1)
    has("loose mode line 1 FAIL", out_m.splitlines()[0], "FAIL")
    t_real = c / "real_bot.json"
    t_real.write_text(json.dumps(paired_bot_doc()), encoding="utf-8")
    os.chmod(t_real, 0o600)
    p.unlink()
    os.symlink(t_real, p)
    rc_s, out_s, _ = run_cli(["check"], env)
    check("check refuses symlink bot.json", rc_s, 1)
    has("symlink line 1 FAIL", out_s.splitlines()[0], "FAIL")
    p.unlink()

    # 2. 401 stops immediately and latches until bot set
    write_bot(c, paired_bot_doc(BAD_CRED))
    srv.state.reset()
    rc_401, out_401, _ = run_cli(["check"], env)
    check("check 401 exits 1", rc_401, 1)
    has("check 401 line 2 FAIL", out_401.splitlines()[1], "FAIL")
    check("check 401 makes only 1 API call", len(srv.state.calls), 1)
    srv.state.calls.clear()
    rc_l, out_l, _ = run_cli(["check"], env)
    check("check 401 latch exits 1", rc_l, 1)
    check("check 401 latch makes 0 API calls", len(srv.state.calls), 0)
    has("check 401 latch explains prior 401", out_l.splitlines()[1], "401")
    # Fresh bot set clears the 401 latch
    rc_fix, _ = run_pty(["bot", "set"], env, stub.BOT_CRED)
    check("bot set after 401 clears latch and exits 0", rc_fix, 0)
    check("auth-failed.json removed after bot set", (c / "state/discord-rig/auth-failed.json").exists(), False)

    # 3-8. Full states with good bot and book
    write_bot(c, paired_bot_doc())
    write_book(c, [{"id": "discord", "rig": "discord", "scopes": ["public"], "watch": "watchbox"}])

    # bot_public true -> line 3 owed
    srv.state.reset()
    srv.state.bot_public = True
    rc_pub, out_pub, _ = run_cli(["check"], env)
    check("check bot_public true exits 1", rc_pub, 1)
    has("check line 3 owed when bot_public true", out_pub.splitlines()[2], "owed")

    # MC toggle on with no listed channel -> line 4 owed
    srv.state.reset()
    srv.state.mc_toggle = True
    rc_mc1, out_mc1, _ = run_cli(["check"], env)
    check("check mc on with no listed channel exits 1", rc_mc1, 1)
    has("check line 4 owed when mc on and no listed channel", out_mc1.splitlines()[3], "owed")

    # Listed discord channel in book: mc off -> line 4 FAIL; mc on -> line 4 ok
    write_book(
        c,
        [{"id": "discord", "rig": "discord", "scopes": ["public"], "watch": "watchbox"}],
        [{"name": "Chan One", "kind": "group", "scopes": ["public"], "handles": {"discord": "group:0123456789ab"}}],
    )
    srv.state.reset()
    rc_mc2, out_mc2, _ = run_cli(["check"], env)
    check("check mc off with listed channel exits 1", rc_mc2, 1)
    has("check line 4 FAIL when mc off with listed channel", out_mc2.splitlines()[3], "FAIL")
    srv.state.mc_toggle = True
    _, out_mc3, _ = run_cli(["check"], env)
    has("check line 4 ok when mc on with listed channel", out_mc3.splitlines()[3], "ok")

    # Reset to no listed channel, test owner mismatch (line 5 FAIL) and no_dm (line 6 FAIL)
    write_book(c, [{"id": "discord", "rig": "discord", "scopes": ["public"], "watch": "watchbox"}])
    srv.state.reset()
    srv.state.owner_changed = True
    _, out_ow, _ = run_cli(["check"], env)
    has("check line 5 FAIL when application owner changed", out_ow.splitlines()[4], "FAIL")

    srv.state.reset()
    srv.state.no_dm = True
    _, out_ndm, _ = run_cli(["check"], env)
    has("check line 6 FAIL when Create DM returns 50007", out_ndm.splitlines()[5], "FAIL")

    # Create DM 200, no send yet -> line 6 owed; after proved send -> line 6 ok
    srv.state.reset()
    rc_ns, out_ns, _ = run_cli(["check"], env)
    check("check on watch host with no send exits 1", rc_ns, 1)
    has("check line 6 owed before first send", out_ns.splitlines()[5], "owed")
    has("check line 8 owed on watch host (S4/S5)", out_ns.splitlines()[7], "owed")

    # Prove a send, then check on watch host (line 8 owed) vs non-watch host (all 8 ok -> exit 0!)
    rc_s0, _, _ = run_cli(["send", "--self", CANARY], env)
    check("send --self succeeds for check line 6", rc_s0, 0)
    rc_wh, out_wh, _ = run_cli(["check"], env)
    check("check on watch host still exits 1 while S4/S5 owed", rc_wh, 1)
    has("check line 6 ok after proved send", out_wh.splitlines()[5], "ok")
    has("check line 7 ok with discord account", out_wh.splitlines()[6], "ok")
    has("check line 8 owed on watch host", out_wh.splitlines()[7], "owed")

    write_host(c, "otherbox")
    rc_nw, out_nw, _ = run_cli(["check"], env)
    check("check on non-watch host exits 0 when all 8 lines ok", rc_nw, 0)
    check("all 8 check lines are ok", all(ln.startswith("ok ") for ln in out_nw.strip().splitlines()), True)

    # Sends logged before paired_at do NOT prove a newly paired DM (item 13)
    later_bot = paired_bot_doc()
    later_bot["paired_at"] = "2099-01-01T00:00:00Z"
    write_bot(c, later_bot)
    rc_old_s, out_old_s, _ = run_cli(["check"], env)
    check("check after re-pair before new send exits 1", rc_old_s, 1)
    has("check line 6 owed when only pre-pairing sends exist", out_old_s.splitlines()[5], "owed")

    # Partial bot.json missing bot_id or dm_id fails check (item 11)
    part_no_bid = paired_bot_doc()
    del part_no_bid["bot_id"]
    write_bot(c, part_no_bid)
    rc_p1, out_p1, _ = run_cli(["check"], env)
    check("check fails line 2 when bot_id missing", (rc_p1, "FAIL" in out_p1.splitlines()[1]), (1, True))
    part_no_dm = paired_bot_doc()
    del part_no_dm["dm_id"]
    write_bot(c, part_no_dm)
    rc_p2, out_p2, _ = run_cli(["check"], env)
    check("check fails line 6 when dm_id missing", (rc_p2, "FAIL" in out_p2.splitlines()[5]), (1, True))
    write_bot(c, paired_bot_doc())

    # Missing comms and wrong comms API
    no_comms_tool = make_alt_tree(T / "tree_no_comms", with_comms=False)
    rc_nc, out_nc, _ = run_cli(["check"], env, tool=no_comms_tool)
    check("check without comms exits 1", rc_nc, 1)
    has("check without comms reports owed not on the book", out_nc.splitlines()[6], "owed  not on the book")
    rc_nc_s, _, _ = run_cli(["send", "--self", "hi"], env, tool=no_comms_tool)
    check("send --self without comms refuses (exit 2)", rc_nc_s, 2)

    bad_api_tool = make_alt_tree(T / "tree_bad_api", with_comms=True, comms_api=2)
    rc_ba, out_ba, _ = run_cli(["check"], env, tool=bad_api_tool)
    check("check with comms API 2 exits 1", rc_ba, 1)
    has("check with comms API 2 reports owed not on the book", out_ba.splitlines()[6], "owed  not on the book")
    rc_ba_s, _, _ = run_cli(["send", "--self", "hi"], env, tool=bad_api_tool)
    check("send --self with comms API 2 refuses (exit 2)", rc_ba_s, 2)


def test_send_self(T: Path, srv: stub.StubServer) -> None:
    c = T / "c_send"
    write_host(c, "otherbox")
    write_bot(c, paired_bot_doc())
    env = base_env(c, srv.base)

    # Missing discord account in book -> refused, 0 calls
    srv.state.reset()
    rc_nb, _, _ = run_cli(["send", "--self", CANARY], env)
    check("send --self without book account refuses", rc_nb, 2)
    check("send --self without book makes 0 Discord calls", len(srv.state.calls), 0)

    # Add discord account with cap=2
    write_book(c, [{"id": "discord", "rig": "discord", "scopes": ["public"], "watch": "watchbox", "cap": 2}])

    # --to refused; blank refused; >2000 UTF-16 refused (ASCII and astral emoji); exact 2000 UTF-16 passes
    rc_to, _, _ = run_cli(["send", "--to", "Chan", "hello"], env)
    check("send --to refuses in S3", rc_to, 2)
    rc_bl, _, _ = run_cli(["send", "--self", "   "], env)
    check("send --self blank refuses", rc_bl, 2)
    rc_2001, _, _ = run_cli(["send", "--self", "a" * 2001], env)
    check("send --self 2001 ASCII refuses", rc_2001, 2)
    rc_em_over, _, _ = run_cli(["send", "--self", "\U0001F600" * 1001], env)
    check("send --self 1001 emoji (2002 UTF-16 units) refuses", rc_em_over, 2)
    check("refused validations make 0 Discord calls", len(srv.state.calls), 0)

    # --dry-run sends nothing and writes no sends.jsonl
    rc_dr, out_dr, _ = run_cli(["send", "--self", CANARY, "--dry-run"], env)
    check("send --self --dry-run exits 0", rc_dr, 0)
    has("dry-run prints count", out_dr, "19 characters")
    check("dry-run makes 0 Discord calls", len(srv.state.calls), 0)
    check("dry-run writes no sends.jsonl", (c / "state/discord-rig/sends.jsonl").exists(), False)

    # Unattended sends 1 (exact 2000 UTF-16 units) and 2 -> exit 0; send 3 hits cap -> exit 2
    u_env = base_env(c, srv.base, {"REGATTA_UNATTENDED": "1"})
    rc1, _, _ = run_cli(["send", "--self", "\U0001F600" * 1000], u_env)
    check("send --self 1000 emoji (2000 UTF-16 units) exits 0", rc1, 0)
    post_call = srv.state.calls[-1]
    body = post_call["body"]
    check("send body uses enforce_nonce true", body.get("enforce_nonce"), True)
    check("send body has nonce <= 25 chars", isinstance(body.get("nonce"), str) and 1 <= len(body["nonce"]) <= 25, True)
    check("send body disables mentions", body.get("allowed_mentions"), {"parse": []})
    check("send header uses DiscordBot User-Agent", post_call["ua"].startswith("DiscordBot ("), True)

    rc2, _, _ = run_cli(["send", "--self", CANARY], u_env)
    check("unattended send #2 under cap exits 0", rc2, 0)
    calls_before = len(srv.state.calls)
    rc3, _, err3 = run_cli(["send", "--self", CANARY], u_env)
    check("unattended send #3 at cap refuses (exit 2)", rc3, 2)
    has("cap refusal from comms", err3, "confirm on a messenger")
    check("cap refusal makes 0 Discord calls", len(srv.state.calls), calls_before)

    # Attended send at cap -> send on the owner's word -> exits 0
    a_env = base_env(c, srv.base, {"CLAUDE_CODE_SESSION_ATTENDED": "1"})
    rc4, _, _ = run_cli(["send", "--self", CANARY], a_env)
    check("attended send at cap succeeds on owner's word", rc4, 0)

    # Check sends.jsonl mode 0600
    sf = c / "state/discord-rig/sends.jsonl"
    check("sends.jsonl mode is 0600", stat.S_IMODE(os.lstat(sf).st_mode), 0o600)
    rows = [json.loads(x) for x in sf.read_text(encoding="utf-8").splitlines() if x.strip()]
    check("each send row records whether it was attended", [r.get("attended") for r in rows], [False, False, True])


def test_send_cap_counts(T: Path, srv: stub.StubServer) -> None:
    # The owner's attended sends never spend the unattended cap (comms counts auto sends only)
    c = T / "c_capatt"
    write_host(c, "otherbox")
    write_bot(c, paired_bot_doc())
    write_book(c, [{"id": "discord", "rig": "discord", "scopes": ["public"], "watch": "watchbox", "cap": 1}])
    srv.state.reset()
    a_env = base_env(c, srv.base, {"CLAUDE_CODE_SESSION_ATTENDED": "1"})
    u_env = base_env(c, srv.base, {"REGATTA_UNATTENDED": "1"})
    rc_a, _, _ = run_cli(["send", "--self", CANARY], a_env)
    check("attended send under cap 1 exits 0", rc_a, 0)
    rc_u, _, _ = run_cli(["send", "--self", CANARY], u_env)
    check("unattended send after an attended one still exits 0 at cap 1", rc_u, 0)
    rc_u2, _, _ = run_cli(["send", "--self", CANARY], u_env)
    check("second unattended send at cap 1 refuses", rc_u2, 2)

    # A send waits for another holding the send lock, then counts its row
    c2 = T / "c_caplock"
    write_host(c2, "otherbox")
    write_bot(c2, paired_bot_doc())
    write_book(c2, [{"id": "discord", "rig": "discord", "scopes": ["public"], "watch": "watchbox", "cap": 1}])
    sdir = c2 / "state/discord-rig"
    sdir.mkdir(parents=True, exist_ok=True)
    os.chmod(sdir, 0o700)
    import fcntl
    lfd = os.open(str(sdir / ".sends.lock"), os.O_WRONLY | os.O_CREAT, 0o600)
    fcntl.flock(lfd, fcntl.LOCK_EX)
    srv.state.reset()
    u2_env = base_env(c2, srv.base, {"REGATTA_UNATTENDED": "1"})
    p = subprocess.Popen([sys.executable, str(TOOL), "send", "--self", CANARY], env=u2_env,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=str(ROOT))
    time.sleep(1.5)
    waiting = p.poll() is None
    calls_held = len(srv.state.calls)
    # While it waits, a run that sent meanwhile leaves its row; the waiter must count it
    sf = sdir / "sends.jsonl"
    sf.write_text(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "caller": "open",
                              "attended": False, "verdict": "send", "length": 4, "exit": 0}) + "\n", encoding="utf-8")
    os.chmod(sf, 0o600)
    fcntl.flock(lfd, fcntl.LOCK_UN)
    os.close(lfd)
    out, err = p.communicate(timeout=30)
    all_outputs.append(out + "\n" + err)
    check("a send waits while the send lock is held", (waiting, calls_held), (True, 0))
    check("the waiter counts the row written meanwhile and refuses at cap", (p.returncode, len(srv.state.calls)), (2, 0))

    # A log that will not write after the call never turns a delivered send into a refusal
    c3 = T / "c_caplog"
    write_host(c3, "otherbox")
    write_bot(c3, paired_bot_doc())
    write_book(c3, [{"id": "discord", "rig": "discord", "scopes": ["public"], "watch": "watchbox", "cap": 10}])
    srv.state.reset()
    sf3 = c3 / "state/discord-rig/sends.jsonl"

    def spoil() -> None:
        sf3.parent.mkdir(parents=True, exist_ok=True)
        sf3.write_text("not json\n", encoding="utf-8")
        os.chmod(sf3, 0o600)

    srv.state.on_send = spoil
    rc_l, out_l, err_l = run_cli(["send", "--self", CANARY], base_env(c3, srv.base, {"REGATTA_UNATTENDED": "1"}))
    srv.state.on_send = None
    check("a delivered send whose log will not write still exits 0", rc_l, 0)
    rc_to0, _, _ = run_cli(["send", "--to", "", CANARY], base_env(c3, srv.base, {"REGATTA_UNATTENDED": "1"}))
    check("send --to with an empty name refuses and sends nothing", (rc_to0, len(srv.state.calls)), (2, 1))

    # A state folder that will not take the row refuses before any call, lock file or not
    c4 = T / "c_caplogro"
    write_host(c4, "otherbox")
    write_bot(c4, paired_bot_doc())
    write_book(c4, [{"id": "discord", "rig": "discord", "scopes": ["public"], "watch": "watchbox", "cap": 1}])
    sd4 = c4 / "state/discord-rig"
    sd4.mkdir(parents=True, exist_ok=True)
    (sd4 / ".sends.lock").write_text("", encoding="utf-8")
    os.chmod(sd4 / ".sends.lock", 0o600)
    (sd4 / "sends.jsonl").write_text("", encoding="utf-8")
    os.chmod(sd4 / "sends.jsonl", 0o600)
    os.chmod(sd4, 0o500)
    srv.state.reset()
    try:
        u4 = base_env(c4, srv.base, {"REGATTA_UNATTENDED": "1"})
        r4 = [run_cli(["send", "--self", CANARY], u4)[0] for _ in range(2)]
    finally:
        os.chmod(sd4, 0o700)
    check("an unwritable send log refuses every send with no Discord call", (r4, len(srv.state.calls)), ([2, 2], 0))
    has("it says it sent", out_l, "sent to yourself")
    has("it warns the log was not written", err_l, "send log was not written")


def test_scopes_and_send_failures(T: Path, srv: stub.StubServer) -> None:
    # Scope enforcement: confidential caller on public account -> read only; on own account -> send; torn -> refused
    c = T / "c_scope"
    proj = c / "projects"
    pub_repo = proj / "pubrepo"
    conf_repo = proj / "confrepo"
    mixed_repo = proj / "mixedrepo"
    make_git_repo(pub_repo)
    make_git_repo(conf_repo)
    make_git_repo(mixed_repo)
    reg = {
        "repos": {"pubrepo": {}, "confrepo": {}, "mixedrepo": {}},
        "scopes": {
            "qz-sealed": {"confidential": True, "repos": ["confrepo", "mixedrepo"]},
            "qz-sealed-two": {"confidential": True, "repos": ["mixedrepo"]},
        },
    }
    reg_p = c / "config/wharf/repos.json"
    reg_p.parent.mkdir(parents=True, exist_ok=True)
    reg_p.write_text(json.dumps(reg) + "\n", encoding="utf-8")
    write_host(c, "otherbox")
    write_bot(c, paired_bot_doc())
    write_book(c, [{"id": "discord", "rig": "discord", "scopes": ["public"], "watch": "watchbox", "cap": 10}])
    env = base_env(c, srv.base, {"CLAUDE_REPOS_JSON": str(reg_p)})
    (c / "config/regatta").mkdir(parents=True, exist_ok=True)
    (c / "config/regatta/projects").write_text(str(proj) + "\n", encoding="utf-8")

    srv.state.reset()
    rc_cf, _, err_cf = run_cli(["send", "--self", CANARY], env, cwd=conf_repo)
    check("confidential caller on public discord account refuses", rc_cf, 2)
    has("confidential refusal says read only", err_cf, "read only")
    check("confidential refusal makes 0 Discord calls", len(srv.state.calls), 0)
    check("confidential refusal writes no shared sends.jsonl", (c / "state/discord-rig/sends.jsonl").exists(), False)

    # Mixed caller (repo in two confidential scopes) refuses send as read only
    srv.state.reset()
    rc_mx, _, err_mx = run_cli(["send", "--self", CANARY], env, cwd=mixed_repo)
    check("mixed caller on public discord account refuses", rc_mx, 2)
    has("mixed refusal says read only", err_mx, "read only")
    check("mixed refusal makes 0 Discord calls", len(srv.state.calls), 0)
    check("mixed refusal writes no shared sends.jsonl", (c / "state/discord-rig/sends.jsonl").exists(), False)

    # Confidential scope's own discord account fails closed until per-scope custody is built
    (conf_repo / ".git/info/exclude").write_text(".regatta/\n", encoding="utf-8")
    sc_dir = conf_repo / ".regatta"
    sc_dir.mkdir(mode=0o700, exist_ok=True)
    os.chmod(sc_dir, 0o700)
    sc_book = sc_dir / "comms.json"
    sc_book.write_text(json.dumps({
        "v": 1, "scope": "qz-sealed",
        "accounts": [{"id": "sealed-dm", "rig": "discord", "scopes": ["qz-sealed"], "cap": 5}],
        "contacts": [],
    }) + "\n", encoding="utf-8")
    os.chmod(sc_book, 0o600)
    srv.state.reset()
    rc_cf_acc, _, err_cf_acc = run_cli(["send", "--self", CANARY], env, cwd=conf_repo)
    check("confidential discord account refuses send (exit 2)", rc_cf_acc, 2)
    has("confidential account refusal explains custody", err_cf_acc, "confidential")
    check("confidential account refusal makes 0 Discord calls", len(srv.state.calls), 0)
    check("confidential account refusal writes no shared sends.jsonl", (c / "state/discord-rig/sends.jsonl").exists(), False)
    rc_cf_chk, out_cf_chk, _ = run_cli(["check"], env, cwd=conf_repo)
    check("check fails line 7 on confidential discord account", (rc_cf_chk, "FAIL" in out_cf_chk.splitlines()[6]), (1, True))

    # Removed working directory catches comms.Refused cleanly (exit 2 on send, 8 lines + FAIL on check)
    gone_dir = c / "vanished"
    gone_dir.mkdir()
    p_send = subprocess.Popen(
        [sys.executable, "-c", "import os, subprocess, sys; os.chdir(sys.argv[1]); os.rmdir(sys.argv[1]); "
         "r = subprocess.run([sys.executable, sys.argv[2], 'send', '--self', 'hi'], capture_output=True, text=True); "
         "print(r.returncode); print(r.stderr.strip())", str(gone_dir), str(TOOL)],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env,
    )
    gs_out, _ = p_send.communicate(timeout=15)
    check("send in removed cwd exits 2 without traceback", gs_out.splitlines()[0] if gs_out else "", "2")
    gone_dir2 = c / "vanished2"
    gone_dir2.mkdir()
    p_chk = subprocess.Popen(
        [sys.executable, "-c", "import os, subprocess, sys; os.chdir(sys.argv[1]); os.rmdir(sys.argv[1]); "
         "r = subprocess.run([sys.executable, sys.argv[2], 'check'], capture_output=True, text=True); "
         "print(r.returncode); print(r.stdout)", str(gone_dir2), str(TOOL)],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env,
    )
    gc_out, _ = p_chk.communicate(timeout=15)
    gc_lines = gc_out.splitlines()
    check("check in removed cwd exits 1 with line 7 FAIL", (gc_lines[0], len(gc_lines[1:9]), "FAIL" in gc_lines[7]), ("1", 8, True))

    # Torn registry refuses
    reg_p.write_text("{broken json", encoding="utf-8")
    rc_torn, _, err_torn = run_cli(["send", "--self", CANARY], env, cwd=pub_repo)
    check("torn registry refuses send", rc_torn, 2)
    has("torn registry error names registry", err_torn, "registry")

    # Failure & proof modes on a fresh case dir
    f = T / "c_fail"
    write_host(f, "otherbox")
    write_bot(f, paired_bot_doc())
    write_book(f, [{"id": "discord", "rig": "discord", "scopes": ["public"], "watch": "watchbox", "cap": 10}])
    fenv = base_env(f, srv.base)

    # Altered text -> exit 3, 1 call
    srv.state.reset()
    srv.state.send_mode = "alter-text"
    rc_alt, out_alt, _ = run_cli(["send", "--self", CANARY], fenv)
    check("altered text exits 3 (not proved)", rc_alt, 3)
    has("altered text says does not match", out_alt, "does not match text, DM and bot author")
    check("altered text makes 1 call (no retry)", len(srv.state.calls), 1)

    # Wrong channel and wrong author -> exit 3
    for mode in ("wrong-channel", "wrong-author", "hang-up", "500"):
        srv.state.reset()
        srv.state.send_mode = mode
        rc_m, _, _ = run_cli(["send", "--self", CANARY], fenv)
        check("send_mode %s exits 3" % mode, rc_m, 3)
        check("send_mode %s makes 1 call" % mode, len(srv.state.calls), 1)

    # Stalled send -> times out, exit 3, 1 call
    srv.state.reset()
    srv.state.send_mode = "stall"
    srv.state.stall_sec = 3.0
    stall_env = dict(fenv, DISCORD_RIG_TIMEOUT="0.5")
    rc_st, out_st, _ = run_cli(["send", "--self", CANARY], stall_env)
    check("stalled send exits 3 (not proved)", rc_st, 3)
    has("stalled send says did not answer", out_st, "did not answer")
    check("stalled send makes 1 call", len(srv.state.calls), 1)

    # 429 at send -> prints wait, exit 2, 1 call; null retry_after falls back to header; injected retry_after scrubbed
    srv.state.reset()
    srv.state.force_429 = True
    rc_429, _, err_429 = run_cli(["send", "--self", CANARY], fenv)
    check("429 at send exits 2", rc_429, 2)
    has("429 at send prints wait", err_429, "1.5s")
    check("429 at send makes 1 call", len(srv.state.calls), 1)

    srv.state.reset()
    srv.state.force_429 = True
    srv.state.retry_after_429 = None
    srv.state.retry_after_hdr = "7"
    rc_429n, _, err_429n = run_cli(["send", "--self", CANARY], fenv)
    check("429 null retry_after falls back to Retry-After header", (rc_429n, "7s" in err_429n), (2, True))

    srv.state.reset()
    srv.state.force_429 = True
    srv.state.retry_after_429 = stub.BOT_CRED + "\ninjected"
    rc_429s, _, err_429s = run_cli(["send", "--self", CANARY], fenv)
    check("429 injected retry_after scrubbed and single-line", (rc_429s, stub.BOT_CRED not in err_429s, "\n" not in err_429s.strip()), (2, True, True))

    # DM opens 200, send refused 403/50007 -> exit 2, and check line 6 turns FAIL!
    srv.state.reset()
    srv.state.dm_no_send = True
    rc_50, _, err_50 = run_cli(["send", "--self", CANARY], fenv)
    check("403/50007 at send exits 2", rc_50, 2)
    has("50007 at send names code 50007", err_50, "50007")
    rc_chk_f, out_chk_f, _ = run_cli(["check"], fenv)
    check("check after failed send exits 1", rc_chk_f, 1)
    has("check line 6 FAIL after 403/50007 send", out_chk_f.splitlines()[5], "FAIL")

    # 401 at send -> exit 2, latches 401 so next send makes 0 calls
    write_bot(f, paired_bot_doc(BAD_CRED))
    srv.state.reset()
    rc_401, _, _ = run_cli(["send", "--self", CANARY], fenv)
    check("401 at send exits 2", rc_401, 2)
    srv.state.calls.clear()
    rc_401_2, _, _ = run_cli(["send", "--self", CANARY], fenv)
    check("401 latch stops second send", rc_401_2, 2)
    check("401 latch makes 0 Discord calls", len(srv.state.calls), 0)

    # Custody refusal on sends.jsonl (loose mode 0644, corrupt JSON, and symlink)
    write_bot(f, paired_bot_doc())
    sf = f / "state/discord-rig/sends.jsonl"
    os.chmod(sf, 0o644)
    srv.state.reset()
    rc_lm, _, _ = run_cli(["send", "--self", CANARY], fenv)
    check("loose mode sends.jsonl refuses send before calling Discord", (rc_lm, len(srv.state.calls)), (2, 0))
    os.chmod(sf, 0o600)
    sf.write_text("{not json\n", encoding="utf-8")
    rc_cj, _, _ = run_cli(["send", "--self", CANARY], fenv)
    check("corrupt sends.jsonl refuses send before calling Discord", (rc_cj, len(srv.state.calls)), (2, 0))
    alt_sf = f / "alt_sends.jsonl"
    alt_sf.write_text("", encoding="utf-8")
    os.chmod(alt_sf, 0o600)
    sf.unlink()
    os.symlink(alt_sf, sf)
    rc_sl, _, _ = run_cli(["send", "--self", CANARY], fenv)
    check("symlink sends.jsonl refuses send before calling Discord", (rc_sl, len(srv.state.calls)), (2, 0))
    sf.unlink()

    # Exit-3 (not proved) counts toward daily cap; yesterday's row does not
    cap_d = T / "c_cap3"
    write_host(cap_d, "otherbox")
    write_bot(cap_d, paired_bot_doc())
    write_book(cap_d, [{"id": "discord", "rig": "discord", "scopes": ["public"], "watch": "watchbox", "cap": 1}])
    cap_sf = cap_d / "state/discord-rig/sends.jsonl"
    cap_sf.parent.mkdir(parents=True, exist_ok=True)
    cap_sf.write_text(json.dumps({"ts": "2020-01-01T00:00:00Z", "caller": "open", "verdict": "send", "length": 4, "exit": 0}) + "\n", encoding="utf-8")
    os.chmod(cap_sf, 0o600)
    cap_env = base_env(cap_d, srv.base, {"REGATTA_UNATTENDED": "1"})
    srv.state.reset()
    srv.state.send_mode = "alter-text"
    rc_e3, _, _ = run_cli(["send", "--self", CANARY], cap_env)
    check("yesterday row does not block today's send (exit 3 on alter-text)", rc_e3, 3)
    srv.state.send_mode = "ok"
    calls_n = len(srv.state.calls)
    rc_e3_cap, _, _ = run_cli(["send", "--self", CANARY], cap_env)
    check("exit-3 send counts toward daily cap", (rc_e3_cap, len(srv.state.calls)), (2, calls_n))


def test_g4_no_leaks(T: Path) -> None:
    forbidden = [
        stub.BOT_CRED, stub.USR_CRED, BAD_CRED,
        "rigbot_ex", "owner_ex", "team-example",
        stub.OWNER_ID, stub.DM_ID, stub.PSEUDO_ID,
        CANARY, "watchbox", "otherbox", "qz-sealed", "qz-sealed-two",
    ]
    joined = "\n".join(all_outputs)
    for word in forbidden:
        check("G4 output holds no %s" % word, word in joined, False)
    # State files across every case dir must hold none of the forbidden values either
    state_blob = ""
    for p in T.rglob("*"):
        if p.is_file() and not p.is_symlink() and p.name in ("sends.jsonl", "auth-failed.json"):
            state_blob += "\n" + p.read_text(encoding="utf-8", errors="replace")
    for word in forbidden:
        check("G4 state holds no %s" % word, word in state_blob, False)


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: discord.py <temp-root>", file=sys.stderr)
        return 2
    T = Path(sys.argv[1]).resolve()
    own_config.own(T, "modules/discord-rig/tests/check.sh")
    with stub.StubServer() as srv:
        test_stub_strictness(srv)
        test_bot_set_and_custody(T, srv)
        test_bot_pair(T, srv)
        test_check_eight_lines(T, srv)
        test_send_self(T, srv)
        test_send_cap_counts(T, srv)
        test_scopes_and_send_failures(T, srv)
        test_g4_no_leaks(T)
    print("\ndiscord-rig: %d passed, %d failed" % (passed, failed))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
